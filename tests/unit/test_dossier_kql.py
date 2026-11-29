"""DOS5 (#1309; `docs/design/dossier-isolation.md` §3.2 F1e, §3.3 F2, §3.4 F3a and F3b, §3.5 F4a and F4b, §7, §11):
the dossier's facts of KQL — read on the fake Azure (tests/unit/fake_azure.py) for ARM and on a fake runner of
Log Analytics, never on Azure; no model.

The property of the lot, held at each fact: its query's window is absolute (two `datetime()` literals anchored
on the signal's hour, never an `ago()`), its values are checked literals (SEC4c), its query is on this VM alone;
a query that fails, answers in another shape, or is held by the budget it shares with the detection is
unreadable, said — never absent, never empty. F2 sets the guest's minute beside the host's minute after it
(DH5); F4a says « no `Accepted` line », never « nobody »; Syslog's facts are forgeable. Mutants M6990–M6994,
M8406–M8409 (`scripts/mutants/DOS5.py`). No query here runs against a workspace: the KQL is never executed, its
text is what is checked, and the rows are those the query writes, given by hand (DH8, DH9: to measure).
"""
from __future__ import annotations

import json
from datetime import timedelta

import pytest

from glorfindel import dossier, dossier_guest, dossier_pass, read_budget
from glorfindel.enquiry import catalog
from glorfindel.enquiry.guest import GUEST_READS, SSH_LOGINS

from .test_dossier_reads import OS_WRITE, T, World, _budget, _doc, _dossier, _facts, _fails, _state

VM_LIT = '_ResourceId =~ "/subscriptions/s/resourceGroups/rg-bench/providers/Microsoft.Compute/virtualMachines/vm-dos4"'


@pytest.fixture(autouse=True)
def _env(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    for var in ("GLORFINDEL_WEBHOOK_URL", "DISCORD_BOT_TOKEN", "EREGION_REF", "EREGION_REVISION",
                "GLORFINDEL_OWN_CALLERS", "GLORFINDEL_ARM_BUDGET_PER_MIN", "GLORFINDEL_LA_BUDGET_PER_MIN"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("AZURE_CLIENT_ID", "55555555-5555-5555-5555-555555555555")
    monkeypatch.setenv("GLORFINDEL_BACKUP_VAULT", "rsv-bench")


def _which(query: str) -> str:
    for marker, read_id in (("union (serie)", "perf_minute_series"), ("let ecritures", "perf_recurrence"),
                            ("datatable(Depart", "backup_writes"), ("let journal", "guest_context"),
                            ("let jour", "ssh_logins")):
        if marker in query:
            return read_id
    raise AssertionError(f"a query of no read: {query[:80]}")


BREE = {
    "perf_minute_series": [
        {"Minute": "2026-11-10T02:34:00Z", "InstanceName": "/", "Echantillons": 6, "MoyenneMBs": 11.1, "MaxMBs": 65.9,
         "PremierPic": "2026-11-10T02:33:50Z", "PasS": 10},
        {"Minute": "2026-11-10T02:35:00Z", "InstanceName": "/", "Echantillons": 6, "MoyenneMBs": 2.0, "MaxMBs": 2.4,
         "PremierPic": None, "PasS": 10},
        {"Minute": "2026-11-10T02:34:00Z", "InstanceName": "/mnt/testdata", "Echantillons": 6, "MoyenneMBs": 0.1,
         "MaxMBs": 0.2, "PremierPic": None, "PasS": 10},
        {"Minute": None, "InstanceName": None, "Horizon": "2026-11-10T02:50:00Z"}],
    "perf_recurrence": [
        {"Part": "pic", "Heure": "2026-11-10T02:00:00Z", "InstanceName": "/", "Fenetres": 1, "MaxMBs": 48.2, "PasS": 10},
        {"Part": "meme_heure", "Heure": "2026-11-09T00:00:00Z", "InstanceName": "/", "Fenetres": 0, "MaxMBs": 3.1},
        {"Part": "meme_heure", "Heure": "2026-11-10T00:00:00Z", "InstanceName": "/", "Fenetres": 1, "MaxMBs": 48.2},
        {"Part": "couverture", "Premier": "2026-10-31T02:36:00Z", "Dernier": "2026-11-10T02:35:50Z",
         "Echantillons": 86400}],
    "backup_writes": [
        {"Depart": "2026-11-09T02:33:19Z", "InstanceName": "/", "MaxMBs": 4.2, "Echantillons": 36},
        {"Depart": "2026-11-10T02:33:19Z", "InstanceName": "/", "MaxMBs": 65.9, "Echantillons": 36}],
    "guest_context": [
        {"Famille": "agent", "Lignes": 3, "Premiere": "2026-11-10T02:33:20Z", "Derniere": "2026-11-10T02:34:10Z",
         "Exemples": ["Started VMSnapshotLinux"]},
        {"Famille": "", "Facilites": ["auth", "daemon", "syslog"], "Total": 120}],
    "ssh_logins": [{"Acceptees": 0, "SourcesAcceptees": 0, "Comptes": [], "AdressesAcceptees": [],
                    "PremiereAcceptee": None, "DerniereAcceptee": None, "Echecs24h": 31, "Sources24h": 5,
                    "EchecsNj": 298, "SourcesNj": 41}],
}


class Kql:
    """A runner of Log Analytics that never reaches one: it answers each read with its rows, records what it was
    sent, and fails a read when asked to."""

    def __init__(self, answers=None, fails=(), shapes=()):
        self.answers = {**BREE, **(answers or {})}
        self.fails, self.shapes, self.sent = set(fails), set(shapes), []

    def __call__(self, query, span):
        read_id = _which(query)
        self.sent.append((read_id, query, span))
        if read_id in self.fails:
            raise RuntimeError("(429) Too many requests")
        if read_id in self.shapes:
            return {"tables": "not a list"}
        return [dict(r) for r in self.answers[read_id]]

    def query(self, read_id: str) -> str:
        return next(q for i, q, _ in self.sent if i == read_id)


def _la(cap: int = 120, clock=None) -> read_budget.ReadBudget:
    return read_budget.ReadBudget("Log Analytics", "GLORFINDEL_LA_BUDGET_PER_MIN", cap,
                                  **({"clock": clock} if clock else {}))


def _pass(w: World, kql, now=None, la=None, why=""):
    return dossier_pass.reads_pass(w.c, now=now or w.now, budget=_budget(), kql=kql, kql_why=why, la_budget=la or _la())


# ── Each fact, read whole on bree's night ───────────────────────────────────────────────────────────

def test_each_fact_read_whole_says_its_state_source_author_and_measure():
    w, kql = World().bree(), Kql()
    path = _dossier(w)
    assert [r["issue"] for r in _pass(w, kql)] == ["lu"]
    facts, doc = _facts(path), _doc(path)
    assert sorted(i for i, *_ in kql.sent) == sorted(GUEST_READS)
    assert doc["lectures"]["requetes"] == 5 and doc["lectures"]["appels"] == 7
    series = facts[("F2", "guest_series")]
    assert series["etat"] == "lu" and series["auteur"] == catalog.GUEST_PROVOCABLE and series["valeurs"]["nombre"] == 3
    rec = facts[("F3a", "recurrence")]
    assert rec["etat"] == "lu" and rec["valeurs"]["couvert"]["echantillons"] == 86400 and rec["mesure"] == "to measure (DH9)"
    assert "1 hour(s)" in rec["dit"] and rec["valeurs"]["heure_utc"] == 2
    vs = facts[("F3b", "recurrence_vs_backup")]
    assert vs["etat"] == "lu" and vs["valeurs"]["departs"] == 2 and vs["valeurs"]["liste"][-1]["max_mbs"] == 65.9
    ctx = facts[("F1e", "guest_context")]
    assert ctx["etat"] == "lu" and ctx["valeurs"]["familles"]["agent"]["lignes"] == 3
    # F1e never says « no update »: what it did not see is not collected, or wrote nothing; the facilities read said.
    assert "the package updates (apt, unattended-upgrades)" in ctx["valeurs"]["non_vues"]
    assert "never 'no update'" in ctx["dit"] and "cron" in ctx["valeurs"]["facilites_non_lues"]
    acc, failed = facts[("F4a", "ssh_accepted")], facts[("F4b", "ssh_failed")]
    assert acc["etat"] == "vide" and "not 'nobody logged in'" in acc["dit"]
    assert failed["etat"] == "lu" and failed["valeurs"]["nombre"] == 298 and failed["valeurs"]["sources"] == 41
    for f in (series, rec, vs, ctx, acc, failed):
        assert f["lecture_id"] in GUEST_READS and f["lu_a"] and f["mesure"].startswith("to measure")


def test_the_host_beside_the_guest_compares_the_minute_mean_on_the_shifted_minute():
    """M6990: the guest's series compared to its peak rather than to its minute — 65.9 against 9.4, a ratio that
    says the length of a burst, never the same quantity. M8406: the host's minute not shifted (DH5, 12/11): the
    host's 02:34 set beside the guest's 02:34, where the host says it at 02:35."""
    w = World().bree()
    path = _dossier(w)
    _pass(w, Kql())
    ratio = _facts(path)[("F2", "host_vs_guest")]
    assert ratio["etat"] == "lu" and ratio["auteur"] == "glorfindel" and ratio["valeurs"]["decalage_s"] == 60
    first = next(p for p in ratio["valeurs"]["minutes"] if p["minute_invite"].startswith("2026-11-10T02:34"))
    assert first["minute_hote"].startswith("2026-11-10T02:35") and first["moyenne_hote_mbs"] == 9.4
    assert first["moyenne_invite_mbs"] == 11.1 and first["rapport"] == 0.85
    assert first["rapport_meme_minute"] == 1.0                       # DH13: the same minute's kept, a shift shows
    assert "x0.85" in ratio["dit"] and "DH13" in ratio["mesure"]
    # A mount point ties to no disk of the host by itself (DH5): its series kept, never paired.
    assert ratio["valeurs"]["sans_lien"] == ["/mnt/testdata"] and "/mnt/testdata" in ratio["dit"]


def test_the_host_unreadable_the_ratio_says_it_never_a_ratio():
    w = World().bree()
    path = _dossier(w)
    host = dossier.fact("F2", "host_metric", etat="illisible", dit="non lu", source="s", lecture="l", lu_a="",
                        pourquoi="(403) Forbidden")
    guest = dossier.fact("F2", "guest_series", etat="lu", dit="d", source="s", lecture="l", lu_a="",
                         valeurs={"serie": [{"minute": "2026-11-10T02:34:00Z", "volume": "/", "moyenne_mbs": 11.1}]})
    got = dossier_guest.host_vs_guest(guest, host, w.now)
    assert got["etat"] == "illisible" and "host's series is not read: (403) Forbidden" in got["pourquoi"]
    assert dossier_guest.host_vs_guest(guest, None, w.now) is None and path.exists()


# ── The queries: absolute windows, checked literals, this VM alone ──────────────────────────────────

def test_each_query_reads_an_absolute_window_anchored_on_the_signal():
    """M8407: the windows anchored on the moment of the read — read two hours late, the recurrence and the
    logins would read past T, and the minutes that mattered would be gone from the guest's series."""
    late, kql = World(at=T + timedelta(hours=2)).bree(), Kql()
    _dossier(late)
    _pass(late, kql)
    for read_id, query, (start, end) in kql.sent:
        assert "ago(" not in query, read_id
    assert "let debut = datetime(2026-11-10T02:30:56Z);\nlet fin = datetime(2026-11-10T02:38:56Z);" in kql.query("perf_minute_series")
    assert "let debut = datetime(2026-10-31T02:35:56Z);\nlet fin = datetime(2026-11-10T02:35:56Z);" in kql.query("perf_recurrence")
    assert "hourofday(TimeGenerated) == 2" in kql.query("perf_recurrence")
    assert "let debut = datetime(2026-11-10T02:05:56Z);\nlet fin = datetime(2026-11-10T02:45:56Z);" in kql.query("guest_context")
    ssh = kql.query("ssh_logins")
    assert "let debut = datetime(2026-10-31T02:35:56Z);\nlet fin = datetime(2026-11-10T02:35:56Z);" in ssh
    assert "let jour = datetime(2026-11-09T02:35:56Z);" in ssh
    backup = kql.query("backup_writes")
    assert "[datetime(2026-11-09T02:33:19Z), datetime(2026-11-10T02:33:19Z)]" in backup
    assert "let debut = datetime(2026-11-09T02:32:19Z);\nlet fin = datetime(2026-11-10T02:39:19Z);" in backup
    span = next(s for i, _, s in kql.sent if i == "perf_recurrence")
    assert span == (T - timedelta(days=10, minutes=1), T + timedelta(minutes=1))


def test_a_window_still_open_ends_at_the_read_and_is_read_again():
    w, kql = World(at=T + timedelta(minutes=2)).bree(), Kql()
    path = _dossier(w)
    _pass(w, kql)
    assert "let fin = datetime(2026-11-10T02:37:56Z);" in kql.query("guest_context")
    assert "guest_context" in _doc(path)["lectures"]["a_relire"]
    assert "(window still open: read again)" in _facts(path)[("F1e", "guest_context")]["dit"]


def test_each_query_reads_this_vm_alone_its_id_a_checked_literal():
    """M6992: the VM's id written in the query out of its literal. M6993: the recurrence read on every VM of
    the workspace — another VM's nights counted as this one's."""
    w, kql = World().bree(), Kql()
    _dossier(w)
    _pass(w, kql)
    for read_id, query, _ in kql.sent:
        assert f"| where {VM_LIT}" in query, read_id
    with pytest.raises(Exception):
        dossier_guest.text("ssh_logins", w.vm + '" or true or "', T, w.now)


def test_the_vault_s_starts_enter_as_times_the_code_wrote_never_as_given():
    forged = ['2026-11-10T02:33:19Z") | union (Syslog', "2026-11-10T02:33:19+00:00", "not a time", None]
    starts = dossier_guest.starts_of(forged)
    assert [s.isoformat() for s in starts] == ["2026-11-10T02:33:19+00:00"]
    query, _ = dossier_guest.text("backup_writes", World().vm, T, T + timedelta(minutes=40), starts)
    assert "union (Syslog" not in query and "[datetime(2026-11-10T02:33:19Z)]" in query


def test_the_accepted_filter_is_sshd_s_own_wording_at_the_start_of_its_line():
    """M6991: the filter `startswith "Accepted "` relaxed — a user named « Accepted » in a failed line, or any
    line holding the word, counted as a login."""
    assert 'Accepte = Facility == "auth" and SyslogMessage startswith "Accepted ",' in SSH_LOGINS
    assert '| where ProcessName in ("sshd", "sshd-session")' in SSH_LOGINS
    assert 'SyslogMessage has "Failed password" or SyslogMessage has "Invalid user"' in SSH_LOGINS


def test_syslog_s_facts_are_forgeable_perf_s_provocable():
    """M6994: « forgeable » taken off Syslog — a line any local process writes read as a measure."""
    w = World().bree()
    path = _dossier(w)
    _pass(w, Kql())
    facts = _facts(path)
    for key in (("F1e", "guest_context"), ("F4a", "ssh_accepted"), ("F4b", "ssh_failed")):
        assert facts[key]["auteur"] == catalog.GUEST_FORGEABLE, key
    for key in (("F2", "guest_series"), ("F3a", "recurrence"), ("F3b", "recurrence_vs_backup")):
        assert facts[key]["auteur"] == catalog.GUEST_PROVOCABLE, key


# ── Unreadable, never empty, never absent ───────────────────────────────────────────────────────────

@pytest.mark.parametrize("read_id,keys", [("ssh_logins", [("F4a", "ssh_accepted"), ("F4b", "ssh_failed")]),
                                          ("perf_recurrence", [("F3a", "recurrence")]),
                                          ("perf_minute_series", [("F2", "guest_series"), ("F2", "host_vs_guest")]),
                                          ("guest_context", [("F1e", "guest_context")]),
                                          ("backup_writes", [("F3b", "recurrence_vs_backup")])])
def test_a_query_that_fails_is_unreadable_never_empty(read_id, keys):
    """M8408: a query that fails written as no row — « no `Accepted` line », « no recurrence » where nothing
    was read."""
    w = World().bree()
    path = _dossier(w)
    _pass(w, Kql(fails=[read_id]))
    for key in keys:
        f = _facts(path)[key]
        assert f["etat"] == "illisible" and f["pourquoi"], key
    assert "(429) Too many requests" in _facts(path)[keys[0]]["pourquoi"]
    assert _doc(path)["lectures"]["etats"][read_id] == "echec"


def test_an_answer_of_another_shape_is_unreadable():
    w = World().bree()
    path = _dossier(w)
    _pass(w, Kql(shapes=["ssh_logins"], answers={"perf_recurrence": [{"Part": "?"}]}))
    assert _facts(path)[("F4a", "ssh_accepted")]["pourquoi"] == dossier_guest.SHAPE
    rec = _facts(path)[("F3a", "recurrence")]
    assert rec["etat"] == "sans_objet" and "not collected" in rec["dit"]


def test_no_workspace_each_fact_of_kql_says_it_never_absent():
    w = World().bree()
    path = _dossier(w)
    _pass(w, None, why=dossier_guest.NO_WORKSPACE)
    facts = _facts(path)
    for key in (("F1e", "guest_context"), ("F2", "guest_series"), ("F3a", "recurrence"),
                ("F3b", "recurrence_vs_backup"), ("F4a", "ssh_accepted"), ("F4b", "ssh_failed")):
        assert facts[key]["etat"] == "illisible" and facts[key]["pourquoi"] == dossier_guest.NO_WORKSPACE, key
        assert facts[key]["lecture"].startswith("not run:")


def test_no_backup_job_in_ten_days_nothing_to_cross_and_no_query():
    w, kql = World(), Kql()
    for m, avg in ((-1, 11.1e6), (0, 9.4e6)):
        w.f.metric(w.vm, OS_WRITE, (T + timedelta(minutes=m)).replace(second=0), avg)
    path = _dossier(w)
    _pass(w, kql)
    vs = _facts(path)[("F3b", "recurrence_vs_backup")]
    assert vs["etat"] == "vide" and "nothing to cross" in vs["dit"]
    assert "backup_writes" not in [i for i, *_ in kql.sent]


def test_the_vault_unreadable_f3b_says_it():
    w, kql = World().bree(), Kql()
    _fails(w, "backup_jobs")             # the vault answers a 429
    path = _dossier(w)
    _pass(w, kql)
    vs = _facts(path)[("F3b", "recurrence_vs_backup")]
    assert vs["etat"] == "illisible" and vs["pourquoi"].startswith("the vault's jobs are not read")


def test_a_windows_vm_reads_no_syslog_sans_objet_and_no_query():
    kql = Kql()
    got, made = dossier_guest.run(list(GUEST_READS), World().vm, T, T + timedelta(minutes=40), kql_run=kql,
                                  budget=_la(), system="windows", starts=[T])
    assert got["guest_context"].etat == got["ssh_logins"].etat == catalog.SANS_OBJET
    assert {i for i, *_ in kql.sent} == {"perf_minute_series", "perf_recurrence", "backup_writes"} and made == 3


def test_a_syslog_with_no_line_waits_its_latency_then_is_empty_never_waiting_at_the_settling():
    w, kql = World(at=T + timedelta(minutes=2)).bree(), Kql(answers={"ssh_logins": []})
    path = _dossier(w)
    _pass(w, kql)
    assert _facts(path)[("F4a", "ssh_accepted")]["etat"] == "en_attente"
    assert "ssh_logins" in _doc(path)["lectures"]["a_relire"]
    _pass(w, kql, now=T + timedelta(minutes=36))                    # the last mark: its latency passed
    f = _facts(path)[("F4a", "ssh_accepted")]
    assert f["etat"] == "vide" and f["etat_lecture"] == "vide"
    assert [r["issue"] for r in _pass(w, kql, now=T + timedelta(minutes=37))] == ["regle"]
    doc = _doc(path)
    assert doc["lectures"]["etat"] == "reglees" and not [f for f in doc["faits"] if f["etat"] == "en_attente"]


# ── The budget, Log Analytics', shared with the detection ───────────────────────────────────────────

def test_the_budget_held_by_the_detection_the_facts_are_not_composed_said_and_read_again():
    """M8409: the dossier's queries past the budget — the dossier takes the minute the detection needs. The
    detection is never refused; the dossier keeps to half the minute, says « not composed » and reads again at
    the next mark."""
    tick = [0.0]
    la = _la(8, clock=lambda: tick[0])
    la.spend(4, read_budget.DETECTION)                      # the detection holds half the minute
    w, kql = World(at=T + timedelta(minutes=2)).bree(), Kql()
    path = _dossier(w)
    _pass(w, kql, la=la)
    assert kql.sent == [] and la.used() == {"detection": 4}
    f = _facts(path)[("F3a", "recurrence")]
    assert f["etat"] == "illisible" and f["pourquoi"].startswith("not composed: the Log Analytics budget")
    assert set(GUEST_READS) <= set(_doc(path)["lectures"]["a_relire"])
    la.spend(50, read_budget.DETECTION)                     # the detection past its cap: counted, never refused
    assert la.used()["detection"] == 54
    tick[0] = 120.0                                         # a new minute, and the mark of T + 5
    _pass(w, kql, now=T + timedelta(minutes=5, seconds=30), la=la)
    assert _facts(path)[("F3a", "recurrence")]["etat"] == "lu"
    assert la.used() == {"dossier": 4} and len(kql.sent) == 4     # half of 8: the fifth waits for the next mark


def test_a_budget_of_zero_on_log_analytics_is_no_threshold():
    la = _la(0)
    w, kql = World().bree(), Kql()
    _dossier(w)
    _pass(w, kql, la=la)
    assert len(kql.sent) == 5 and la.used() == {"dossier": 5}


# ── Apart ───────────────────────────────────────────────────────────────────────────────────────────

def test_a_detection_attributed_to_no_vm_reads_no_kql():
    w, kql = World().bree(), Kql()
    _dossier(w, attribution="unattributed")
    assert _pass(w, kql) == [] and kql.sent == []


def test_the_facts_of_kql_leave_the_message_to_the_model_unchanged_to_the_byte():
    import hashlib

    from glorfindel import agent
    from tests.unit.test_cycle_line import PAST, USER_SHA256, _bree
    w = World().bree()
    state = _state(w.vm)
    state["signal"] = {**_bree(), "resource_id": w.vm}
    before = json.dumps(state["signal"], sort_keys=True)
    dossier.at_cycle_end(state, True, "real", "", now=T.timestamp())
    _pass(w, Kql())
    assert json.dumps(state["signal"], sort_keys=True) == before
    signal = {**state["signal"], "resource_id": _bree()["resource_id"]}
    assert hashlib.sha256(agent._build_user_message(signal, PAST).encode()).hexdigest() == USER_SHA256


def test_the_reads_are_declared_in_the_catalogue_s_form_apart_until_measured():
    for read in GUEST_READS.values():
        assert read.kind == "kql" and read.params == ("vm",)
        assert "{debut}" in read.query and "{fin}" in read.query and "ago(" not in read.query
        assert (read.id in catalog.READS) == (read.id == "perf_minute_series")   # Q8: the enquiry asks the measured
        assert not catalog.kql.reserved_names(read.query)


def test_the_watch_gives_the_configured_workspace_never_one_a_line_names(monkeypatch):
    import threading

    from rich.console import Console

    from glorfindel import detectors, signal_origin
    from glorfindel.watch.housekeeping import Housekeeping
    hk = Housekeeping(Console(file=open("/dev/null", "w")), threading.Lock(), dry_run=False, mode_override=None,
                      runs_dir="runs", ttl_h=24, emit=lambda *_: None, say_channel=lambda *_: None)
    monkeypatch.setattr(signal_origin, "config_workspace", lambda named="": "")
    assert hk._dossier_kql() == (None, dossier_guest.NO_WORKSPACE)
    asked = []

    class Detector:
        def run_query(self, query, timespan=None):
            asked.append((query, timespan))
            return []
    monkeypatch.setattr(signal_origin, "config_workspace", lambda named="": "ws-guid")
    monkeypatch.setattr(detectors, "detector_for", lambda source, **kw: asked.append((source, kw)) or Detector())
    runner, why = hk._dossier_kql()
    assert why == "" and runner("Syslog | take 1", (T, T)) == []
    assert asked == [("azure_monitor", {"workspace_id": "ws-guid"}), ("Syslog | take 1", (T, T))]


def test_the_guest_s_series_is_the_enquiry_s_read_written_as_its_reader_writes_it():
    """Coded once (§11): F2's series is `perf_minute_series` of the catalogue, its text and timespan those of
    the loop's reader, to the byte — the dossier only does not import the loop (ENQ5b)."""
    from glorfindel.enquiry import lecteur
    vm, now, read = World().vm, T + timedelta(minutes=40), catalog.READS["perf_minute_series"]
    query, span = dossier_guest.text("perf_minute_series", vm, T, now)
    assert query == lecteur.texte(read, {"vm": vm}, T, now).strip() and span == lecteur.timespan(read, T, now)


def test_every_read_of_kql_is_complete_before_the_dossier_settles():
    """The settling comes when the last read of ARM is complete (DOS4, `SETTLE_S`, T + 35 min): every read of
    Log Analytics is complete before it — none is settled while its window is open or its latency runs."""
    from glorfindel.dossier_platform import SETTLE_S
    for read_id in GUEST_READS:
        assert dossier_guest.done_at(read_id, T) <= T + timedelta(seconds=SETTLE_S), read_id


def test_a_dossier_not_composed_says_each_fact_of_kql_never_absent():
    """The ARM budget held past the settling (DOS4): the step is not composed, and each fact of KQL, which
    rides with it, says so — never left out of the dossier."""
    w, kql = World().bree(), Kql()
    budget = _budget()
    budget.spend(60, read_budget.DOSSIER)
    path = _dossier(w)
    doc = _doc(path)
    doc["critique"] = False
    dossier._write(path, doc)
    assert [r["issue"] for r in dossier_pass.reads_pass(w.c, now=w.now, budget=budget, kql=kql, la_budget=_la())] \
        == ["non_compose"]
    facts = _facts(path)
    for key in (("F1e", "guest_context"), ("F2", "guest_series"), ("F3a", "recurrence"),
                ("F3b", "recurrence_vs_backup"), ("F4a", "ssh_accepted"), ("F4b", "ssh_failed")):
        assert facts[key]["etat"] == "illisible" and facts[key]["pourquoi"].startswith("not composed:"), key
    assert kql.sent == []
