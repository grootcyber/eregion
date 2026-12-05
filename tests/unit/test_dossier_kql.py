"""DOS5 (#1309; `docs/design/dossier-isolation.md` §3.2 F1e, §3.3 F2, §3.4 F3a and F3b, §3.5 F4a and F4b, §7, §11):
the dossier's facts of KQL — read on the fake Azure (tests/unit/fake_azure.py) for ARM and on a fake runner of
Log Analytics, never on Azure; no model.

The property of the lot, held at each fact: its query's window is absolute (two `datetime()` literals anchored
on the signal's hour, never an `ago()`), its values are checked literals (SEC4c), its query is on this VM alone;
a query that fails, answers in another shape, or is held by its own budget (the dossier's, apart from the
detection's: the maintainer's decision of 29/11) is unreadable, said — never absent, never empty — and a read
held is made again at the next pass with room. F2 sets the guest's minute beside the host's minute after it
(DH5); F4a says « no `Accepted` line », never « nobody »; Syslog's facts are forgeable. Mutants M6990–M6994,
M8406–M8409, M8423–M8427, M8452–M8453 (`scripts/mutants/DOS5.py`). No query here runs against a workspace: the KQL is never executed, its
text is what is checked, and the rows are those the query writes, given by hand (DH8, DH9: to measure).
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta
from types import SimpleNamespace

import pytest

from glorfindel import dossier, dossier_guest, dossier_pass, read_budget
from glorfindel.enquiry import catalog
from glorfindel.enquiry.guest import GUEST_READS, SSH_LOGINS

from . import sdk_logs
from .test_dossier_reads import OS_WRITE, T, World, _budget, _doc, _dossier, _facts, _fails, _state

VM_LIT = '_ResourceId =~ "/subscriptions/s/resourceGroups/rg-bench/providers/Microsoft.Compute/virtualMachines/vm-dos4"'


@pytest.fixture(autouse=True)
def _env(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    for var in ("GLORFINDEL_WEBHOOK_URL", "DISCORD_BOT_TOKEN", "EREGION_REF", "EREGION_REVISION",
                "GLORFINDEL_OWN_CALLERS", "GLORFINDEL_ARM_BUDGET_PER_MIN", "GLORFINDEL_LA_BUDGET_PER_MIN",
                "GLORFINDEL_DOSSIER_LA_BUDGET_PER_MIN"):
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

    def __init__(self, answers=None, fails=(), shapes=(), error=None):
        self.answers = {**BREE, **(answers or {})}
        self.fails, self.shapes, self.sent = set(fails), set(shapes), []
        self.error = error

    def __call__(self, query, span):
        read_id = _which(query)
        self.sent.append((read_id, query, span))
        if read_id in self.fails:
            raise self.error or RuntimeError("(429) Too many requests")
        if read_id in self.shapes:
            return {"tables": "not a list"}
        return [dict(r) for r in self.answers[read_id]]

    def query(self, read_id: str) -> str:
        return next(q for i, q, _ in self.sent if i == read_id)


def _la(cap: int = read_budget.MINIMUM_KQL, clock=None) -> read_budget.ReadBudget:
    """The dossier's own budget of Log Analytics, as `read_budget.DOSSIER_LA` is made — at one pass here unless
    the test says another cap: what the passes below spend is then exactly counted."""
    return read_budget.ReadBudget("Log Analytics (dossier)", "GLORFINDEL_DOSSIER_LA_BUDGET_PER_MIN", cap,
                                  floor=read_budget.MINIMUM_KQL, **({"clock": clock} if clock else {}))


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
    assert "guest_context" in _doc(path)["lectures"]["kql_a_relire"]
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


def test_an_answer_of_another_shape_is_unreadable_never_a_false_fact():
    """M8423: a recurrence answered without its row `couverture` said « the counter is not collected ». M8424: a
    context answered without its row `facilites` said empty — each is an answer the query does not write."""
    w = World().bree()
    path = _dossier(w)
    _pass(w, Kql(shapes=["ssh_logins"], answers={"perf_recurrence": [{"Part": "?"}],
                                                 "guest_context": [{"Famille": "cron", "Lignes": 2}]}))
    facts = _facts(path)
    for key in (("F4a", "ssh_accepted"), ("F3a", "recurrence"), ("F1e", "guest_context")):
        assert facts[key]["etat"] == "illisible" and facts[key]["pourquoi"] == dossier_guest.SHAPE, key
    assert _doc(path)["lectures"]["etats"]["perf_recurrence"] == "echec"


def test_a_recurrence_whose_cover_counts_no_sample_is_without_object():
    w = World().bree()
    path = _dossier(w)
    _pass(w, Kql(answers={"perf_recurrence": [{"Part": "couverture", "Premier": None, "Dernier": None,
                                                "Echantillons": 0}]}))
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
    assert "ssh_logins" in _doc(path)["lectures"]["kql_a_relire"]
    _pass(w, kql, now=T + timedelta(minutes=36))                    # the last mark: its latency passed
    f = _facts(path)[("F4a", "ssh_accepted")]
    assert f["etat"] == "vide" and f["etat_lecture"] == "vide"
    assert [r["issue"] for r in _pass(w, kql, now=T + timedelta(minutes=37))] == ["regle"]
    doc = _doc(path)
    assert doc["lectures"]["etat"] == "reglees" and not [f for f in doc["faits"] if f["etat"] == "en_attente"]


# ── The budget: the dossier's own on Log Analytics (29/11, « un budget à lui ») ───────────────────────

def test_the_dossier_s_queries_take_their_own_budget_never_the_detection_s(monkeypatch):
    """M8409: the dossier's queries taken on the detection's budget — a minute the detection fills leaves the
    dossier unread, and the dossier's queries count against the detection. Neither waits on the other."""
    detection, own = read_budget.ReadBudget("Log Analytics", "GLORFINDEL_LA_BUDGET_PER_MIN", 120), _la()
    monkeypatch.setattr(read_budget, "LOG_ANALYTICS", detection)
    monkeypatch.setattr(read_budget, "DOSSIER_LA", own)
    detection.spend(500, read_budget.DETECTION)                     # the detection past its cap: never refused
    w, kql = World().bree(), Kql()
    path = _dossier(w)
    dossier_pass.reads_pass(w.c, now=w.now, budget=_budget(), kql=kql)
    assert len(kql.sent) == 5 and _facts(path)[("F3a", "recurrence")]["etat"] == "lu"
    assert own.used() == {"dossier": 5} and detection.used() == {"detection": 500}
    read_budget.note_detection()                                      # the dossier's full minute holds nothing
    assert detection.used() == {"detection": 501}


def test_the_dossier_s_budget_held_the_facts_say_not_composed_its_variable_and_are_read_again():
    tick = [0.0]
    la = _la(clock=lambda: tick[0])
    la.spend(5, read_budget.DOSSIER)                                # the minute's pass taken by another dossier
    w, kql = World(at=T + timedelta(minutes=2)).bree(), Kql()
    path = _dossier(w)
    _pass(w, kql, la=la)
    assert kql.sent == []
    f = _facts(path)[("F3a", "recurrence")]
    assert f["etat"] == "illisible" and f["pourquoi"] == (
        "not composed: the dossier's Log Analytics budget of the minute is held (5 of 5 queries, "
        "GLORFINDEL_DOSSIER_LA_BUDGET_PER_MIN); read again at the next pass with room")
    assert set(GUEST_READS) <= set(_doc(path)["lectures"]["kql_tenues"])
    assert _pass(w, kql, now=T + timedelta(minutes=2, seconds=30), la=la) == []     # no room: nothing, no churn
    tick[0] = 120.0                                                   # a new minute, before any mark (T + 5)
    _pass(w, kql, now=T + timedelta(minutes=3), la=la)
    assert _facts(path)[("F3a", "recurrence")]["etat"] == "lu" and la.used() == {"dossier": 5}
    assert _doc(path)["lectures"]["kql_tenues"] == []


def test_the_dossier_s_budget_held_is_said_in_the_watch_s_log_once_an_episode(monkeypatch):
    """The watch's own `Pressure` (no budget given) reads the dossier's budget of Log Analytics too."""
    la = _la()
    for name in ("LOG_ANALYTICS", "ARM", "GRAPH", "PROMETHEUS"):
        monkeypatch.setattr(read_budget, name, read_budget.ReadBudget(name, "UNSET_" + name, 10))
    monkeypatch.setattr(read_budget, "DOSSIER_LA", la)
    la.take(5, read_budget.DOSSIER)
    assert not la.take(1, read_budget.DOSSIER)
    pressure = read_budget.Pressure()
    assert pressure.lines() == ["Log Analytics (dossier) read budget reached: 5 call(s) in the last minute "
                                "(dossier 5) out of 5 (GLORFINDEL_DOSSIER_LA_BUDGET_PER_MIN) — DH14"]
    assert pressure.lines() == []


def test_a_dossier_budget_of_zero_reads_nothing_of_log_analytics_and_says_it(monkeypatch):
    monkeypatch.setenv("GLORFINDEL_DOSSIER_LA_BUDGET_PER_MIN", "0")
    w, kql = World().bree(), Kql()
    path = _dossier(w)
    _pass(w, kql)
    assert kql.sent == []
    assert _facts(path)[("F4a", "ssh_accepted")]["pourquoi"] == (
        "not composed: the dossier's queries of Log Analytics are off (GLORFINDEL_DOSSIER_LA_BUDGET_PER_MIN=0)")


def test_a_dossier_budget_under_one_pass_is_raised_to_it_and_said_at_the_start(monkeypatch):
    monkeypatch.setenv("GLORFINDEL_DOSSIER_LA_BUDGET_PER_MIN", "2")
    assert read_budget.DOSSIER_LA.per_min() == 5
    assert ("GLORFINDEL_DOSSIER_LA_BUDGET_PER_MIN=2 set to 5 reads per minute (at least one dossier pass "
            "(5 calls))") in read_budget.notes()


def test_the_caps_on_log_analytics_past_the_prudent_sum_are_said_at_the_start(monkeypatch):
    """Every reader of Log Analytics runs under one identity (about 200 queries in 30 s): the caps must add up
    to at most 180 a minute, so a whole minute spent in one window of 30 s stays a tenth under the limit — as
    long as the detection stays under its threshold, which it is never held to."""
    assert read_budget.LA_SAFE_PER_MIN == 180 and read_budget.DOSSIER_LA.per_min() == 20
    assert read_budget.ceiling_note() == ""                                               # 120 + 20 by default
    monkeypatch.setenv("GLORFINDEL_LA_BUDGET_PER_MIN", "170")
    said = read_budget.ceiling_note()
    assert "170 (GLORFINDEL_LA_BUDGET_PER_MIN) + 20 (GLORFINDEL_DOSSIER_LA_BUDGET_PER_MIN) = 190" in said
    assert said in read_budget.notes()
    monkeypatch.setenv("GLORFINDEL_LA_BUDGET_PER_MIN", "0")
    assert "no threshold" in read_budget.ceiling_note()


# ── Its own steps: ARM's strict order never holds a read of KQL ─────────────────────────────────────

def test_the_reads_of_kql_never_wait_behind_arm_and_never_say_not_composed_for_it():
    """M8425: the reads of KQL held by the strict order of ARM — a minute without room on ARM leaves the
    guest's facts unread, though their own budget has room."""
    budget = _budget()
    budget.spend(60, read_budget.DOSSIER)                           # ARM's minute taken: step 1 waits
    w, kql = World().bree(), Kql()
    path = _dossier(w)
    report = dossier_pass.reads_pass(w.c, now=T + timedelta(minutes=2), budget=budget, kql=kql, la_budget=_la())
    assert [r["issue"] for r in report] == ["attente_budget"]
    assert len(kql.sent) == 4                                        # F3b: no start, ARM has not read the vault
    facts = _facts(path)
    assert facts[("F3a", "recurrence")]["etat"] == "lu" and facts[("F4b", "ssh_failed")]["etat"] == "lu"
    assert not [f for f in facts.values() if "not composed" in str(f.get("pourquoi"))]
    vs = facts[("F3b", "recurrence_vs_backup")]                    # the vault, ARM's: not read yet, waiting
    assert vs["etat"] == "en_attente"


def test_a_dossier_not_composed_on_arm_keeps_its_facts_of_kql_and_settles_what_waits():
    """M8427: the facts of KQL left waiting for good once ARM's steps are not composed — no pass reads them
    again, none settles them. F3b, whose vault ARM never read, says that."""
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
    for key in (("F1e", "guest_context"), ("F2", "guest_series"), ("F3a", "recurrence"), ("F4b", "ssh_failed")):
        assert facts[key]["etat"] == "lu", key
    vs = facts[("F3b", "recurrence_vs_backup")]
    assert vs["etat"] == "illisible" and vs["pourquoi"] == dossier_pass.NO_VAULT_YET
    assert not [f for f in facts.values() if f["etat"] == "en_attente"]
    assert dossier_pass.reads_pass(w.c, now=w.now + timedelta(hours=1), budget=_budget(), kql=kql) == []


def test_a_step_of_kql_alone_reports_itself():
    w, kql = World(at=T + timedelta(minutes=2)).bree(), Kql()
    path = _dossier(w)
    _pass(w, kql)
    doc = _doc(path)
    doc["lectures"]["a_relire"] = []                                 # ARM has nothing to read again
    dossier._write(path, doc)
    report = _pass(w, kql, now=T + timedelta(minutes=5, seconds=30))
    assert report == [{"vm": "vm-dos4", "dossier": path.name, "etape": "kql", "issue": "lu"}]


# ── The VM's system not read ────────────────────────────────────────────────────────────────────────

def test_the_vm_s_system_not_read_keeps_syslog_s_rows_and_never_says_its_absence_empty():
    """M8426: the system not read, an absence in Syslog said empty — a Windows VM, whose Syslog says nothing,
    would read « no `Accepted` line ». Rows are rows whatever the system (`catalog.outcome`): kept, and said."""
    w, kql = World().bree(), Kql()
    _fails(w, "instance_view")                                       # its model unread: the system unknown
    path = _dossier(w)
    _pass(w, kql)
    facts = _facts(path)
    acc, failed = facts[("F4a", "ssh_accepted")], facts[("F4b", "ssh_failed")]
    assert acc["etat"] == "sans_objet" and acc["etat_lecture"] == "sans_objet"
    assert dossier_guest.UNKNOWN_SYSTEM in acc["dit"]
    assert failed["etat"] == "lu" and failed["dit"].endswith("(the VM's system not read)")
    assert len(kql.sent) == 5                                         # the reads are made: never hidden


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


# ── Several dossiers at once, and F1's summary (the review's third round) ─────────────────────────────

def _dossiers(w: World, n: int) -> list:
    """`n` dossiers of the same VM and the same T: an incident whose cycles come together."""
    paths = []
    for k in range(n):
        state = _state(w.vm)
        state["signal"]["signal_id"] += f"-{k}"
        paths.append(dossier.DOSSIER_DIR / dossier.at_cycle_end(state, True, "real", "", now=T.timestamp() + 60))
    return paths


def test_dossiers_arriving_together_each_reads_whole_as_its_budget_has_room():
    """M8452: a read held by its budget left for the next mark — four dossiers of one incident on a budget of
    one pass a minute: one reads at T + 1, the next at the mark of T + 5, two stay « not composed ». Read again
    at each pass with room, the four read whole by T + 4: the budget bounds the load, the settling the time."""
    tick = [0.0]
    la, kql = _la(clock=lambda: tick[0]), Kql()
    w = World(at=T + timedelta(minutes=1)).bree()
    paths = _dossiers(w, 4)
    for minute in range(1, 5):                                       # a pass a minute, a new minute each time
        tick[0] = 61.0 * minute
        _pass(w, kql, now=T + timedelta(minutes=minute), la=la)
    for path in paths:
        held = [f for f in _doc(path)["faits"] if str(f.get("pourquoi") or "").startswith("not composed")]
        assert held == [], path.name
        assert _facts(path)[("F3a", "recurrence")]["etat"] == "lu"
    assert len(kql.sent) == 20


def test_dossiers_arriving_together_on_the_default_budget_read_whole_in_their_first_minute(monkeypatch):
    own = read_budget.ReadBudget("Log Analytics (dossier)", "GLORFINDEL_DOSSIER_LA_BUDGET_PER_MIN",
                                 read_budget.DOSSIER_LA_DEFAULT, floor=read_budget.MINIMUM_KQL)
    monkeypatch.setattr(read_budget, "DOSSIER_LA", own)
    w, kql = World().bree(), Kql()
    paths = _dossiers(w, 4)
    dossier_pass.reads_pass(w.c, now=w.now, budget=_budget(), kql=kql)
    assert len(kql.sent) == 20 and own.used() == {"dossier": 20}
    assert all(_facts(p)[("F4b", "ssh_failed")]["etat"] == "lu" for p in paths)


def test_f1_s_summary_says_the_queries_and_the_states_of_kql_of_its_pass():
    """M8453: F1's summary written before the reads of KQL — « 0 requête(s) KQL », their states absent, where
    five were made."""
    w, kql = World().bree(), Kql(fails=["ssh_logins"])
    path = _dossier(w)
    _pass(w, kql)
    summary = _facts(path)[("F1", "platform_reads")]
    assert "7 ARM call(s), 5 KQL query(ies)" in summary["dit"] and "ssh_logins" in summary["dit"]
    etats = summary["valeurs"]["etats"]
    assert etats["ssh_logins"] == "echec" and etats["perf_recurrence"] == "lignes" and etats["backup_jobs"] == "lignes"


# ── DOS9 (#1485): F1e refused at step 1 — the cause, the wait, the author apart ─────────────────────────

# The refusal of Log Analytics as its API writes one (its body: code, message, inner error) and the pinned SDK
# raises it (tests/unit/sdk_logs.py): the first line names the family, the inner error the fault.
REFUSED = sdk_logs.failure(400, "BadArgumentError", "The request had some invalid properties", {
    "code": "SemanticError", "message": "A semantic error occurred.",
    "innererror": {"code": "SEM0100", "message": "'union' operator: Failed to resolve table expression named 'x'",
                   "line": 12, "pos": 6}})
ISSUE_LINE = "(BadArgumentError) The request had some invalid properties"     # the reason #1485 saw, whole
POLL_AHEAD = timedelta(minutes=1)     # the detection's poll ends its timespan a minute past now, every 10 s


def _span(timespan: str) -> tuple:
    start, end = timespan.split("/")
    return datetime.fromisoformat(start), datetime.fromisoformat(end)


def _api(refuse):
    """The workspace behind the real SDK: refuses (`REFUSED`) a query when `refuse(read_id, span)` says so, else
    answers it with bree's rows; and the runner as the watch builds it (`glorfindel/watch/dossier_tasks.py`)."""
    def answer(query, timespan):
        read_id = _which(query)
        return REFUSED if refuse(read_id, _span(timespan)) else sdk_logs.body_of([dict(r) for r in BREE[read_id]])
    ws = sdk_logs.Workspace(answer)
    det = ws.detector()
    return ws, (lambda query, span: det.run_query(query, timespan=span))


def test_the_hypothesis_a_window_ending_in_the_future_is_not_the_cause_through_the_sdk():
    """#1485's hypothesis: at step 1 the query of F1e goes before its window closes, its end in the future, and the
    API refuses it. Through the pinned SDK, a workspace that refuses any timespan of F1e ending later than the
    detection's own poll does (a minute past now, sent every 10 s and answered in production): F1e at T + 2 min
    is read — its `fin` the moment of the read, its timespan's end a minute past it, never T + 10 min."""
    w = World(at=T + timedelta(minutes=2)).bree()
    path = _dossier(w)
    ws, run = _api(lambda read_id, span: read_id == "guest_context" and span[1] > w.now + POLL_AHEAD)
    _pass(w, run)
    sent = next(s for s in ws.requests if "let journal" in s["query"])
    assert "let fin = datetime(2026-11-10T02:37:56Z);" in sent["query"]              # T + 2 min: now, never T + 10
    assert _span(sent["timespan"])[1] == w.now + dossier_guest.MARGIN <= w.now + POLL_AHEAD
    f = _facts(path)[("F1e", "guest_context")]
    assert f["etat"] == "lu" and "(window still open: read again)" in f["dit"]


def test_a_refusal_of_the_api_names_its_fault_never_only_its_family_through_the_sdk():
    """M9776: the reason the first line of the SDK's message alone — #1485's, « (BadArgumentError) The request
    had some invalid properties », which names no fault; the service's inner error (its codes, its message,
    its line) is what says which."""
    w = World().bree()
    path = _dossier(w)
    ws, run = _api(lambda read_id, _span: read_id == "guest_context")
    _pass(w, run)
    f = _facts(path)[("F1e", "guest_context")]
    assert f["etat"] == "illisible" and f["pourquoi"].startswith(f"the query did not complete: {ISSUE_LINE}")
    assert ("the service says: SemanticError > SEM0100: 'union' operator: Failed to resolve table expression "
            "named 'x' (line 12, pos 6)") in f["pourquoi"]
    assert len(f["pourquoi"]) <= 300 and _doc(path)["lectures"]["etats"]["guest_context"] == "echec"
    assert len([r for r in ws.requests if "let journal" in r["query"]]) == 1


def test_a_failure_with_no_inner_error_says_its_first_line_alone():
    assert dossier_guest._failure(RuntimeError("(429) Too many requests\nmore")) == "(429) Too many requests"
    assert dossier_guest._failure(RuntimeError("")) == "RuntimeError"


def test_a_query_that_fails_while_its_window_is_open_waits_and_is_read_again_at_the_next_mark():
    """M9777: a failure over a window still open said unreadable at once — F1e at step 1 of bree (#1485), where
    its neighbours of ARM said waiting. It waits, its why apart from what it says, read again at the next mark;
    then read."""
    w = World(at=T + timedelta(minutes=2)).bree()
    path = _dossier(w)
    _pass(w, Kql(fails={"guest_context"}))
    f = _facts(path)[("F1e", "guest_context")]
    assert f["etat"] == "en_attente" and f["etat_lecture"] == "en_attente"
    assert f["dit"].startswith("Syslog (the guest): not read yet - its query failed while its window is open")
    assert f["pourquoi"] == "the query did not complete: (429) Too many requests"
    assert "guest_context" in _doc(path)["lectures"]["kql_a_relire"]
    kql = Kql()
    _pass(w, kql, now=T + timedelta(minutes=5, seconds=30))                         # the mark of T + 5 min
    assert "guest_context" in [i for i, *_ in kql.sent]
    f = _facts(path)[("F1e", "guest_context")]
    assert f["etat"] == "lu" and "pourquoi" not in f


def test_a_query_that_fails_once_its_window_closed_is_unreadable_with_its_reason():
    """M9778: every failure made a wait — a query that fails over a closed window would wait for a mark that
    changes nothing: unreadable comes from that failure, at once, with its reason."""
    w = World(at=T + timedelta(minutes=2)).bree()
    path = _dossier(w)
    _pass(w, Kql(fails={"guest_context"}))
    _pass(w, Kql(fails={"guest_context"}), now=T + timedelta(minutes=36))         # the last mark: closed
    f = _facts(path)[("F1e", "guest_context")]
    assert f["etat"] == "illisible" and f["pourquoi"] == "the query did not complete: (429) Too many requests"
    assert _doc(path)["lectures"]["etats"]["guest_context"] == "echec"


def test_a_fact_whose_query_failed_still_waiting_at_the_settling_keeps_its_failure():
    w = World(at=T + timedelta(minutes=2)).bree()
    path = _dossier(w)
    _pass(w, Kql(fails={"guest_context"}))
    waiting = _facts(path)[("F1e", "guest_context")]
    settled = dossier_pass._settled(_doc(path), T + timedelta(minutes=40))
    f = next(f for f in settled["faits"] if f["id"] == "guest_context")
    assert f["etat"] == "illisible"
    assert f["pourquoi"].startswith("its window was not closed at its last reading, whose query failed")
    assert f["pourquoi"].endswith(" - (429) Too many requests") and "did not complete" not in f["pourquoi"]
    # A fact the catalog found waiting, with no failure, keeps the reason it had.
    assert dossier_pass._why_waiting({**waiting, "pourquoi": ""}, T) == dossier_pass.NOT_READ_AGAIN


class Refusal(Exception):
    """A failure of the shape azure-core's `HttpResponseError` has (`status_code`, `error.innererror`), raised
    by hand where the SDK itself would retry it (a 429, a 5xx: its retry policy waits)."""

    def __init__(self, status, first="(ServiceError) The service could not run the query", inner=None):
        super().__init__(first)
        self.status_code, self.error = status, SimpleNamespace(innererror=inner)


def test_a_refusal_of_the_api_while_its_window_is_open_is_unreadable_at_once_its_fault_named():
    """M9798: a 400 « BadArgumentError » fails the same at every mark — made a wait, it would be said waiting
    35 minutes and sent four times for nothing. Over a window still open, through the pinned SDK: unreadable at
    once, its fault named, never in the reads to make again."""
    w = World(at=T + timedelta(minutes=2)).bree()
    path = _dossier(w)
    ws, run = _api(lambda read_id, _span: read_id == "guest_context")
    _pass(w, run)
    f = _facts(path)[("F1e", "guest_context")]
    assert f["etat"] == "illisible" and f["pourquoi"].startswith(f"the query did not complete: {ISSUE_LINE}")
    assert "SEM0100: 'union' operator" in f["pourquoi"] and f["pourquoi"].endswith("(line 12, pos 6)")
    doc = _doc(path)
    assert doc["lectures"]["etats"]["guest_context"] == "echec"
    assert "guest_context" not in doc["lectures"]["kql_a_relire"]
    kql = Kql()
    _pass(w, kql, now=T + timedelta(minutes=5, seconds=30))                         # the mark of T + 5 min
    assert "guest_context" not in [i for i, *_ in kql.sent]


@pytest.mark.parametrize("error", [Refusal(429, "(TooManyRequests) Too many requests"),
                                   Refusal(503, "(ServiceUnavailable) The service is unavailable"),
                                   TimeoutError("the read timed out")],
                         ids=["429", "503", "timeout"])
def test_a_passing_failure_while_its_window_is_open_waits_for_the_next_mark(error):
    """A 429, a 5xx, or no status at all (a timeout, the network cut) may pass: over a window still open, the
    read waits, its why apart, and is read again at the next mark."""
    w = World(at=T + timedelta(minutes=2)).bree()
    path = _dossier(w)
    _pass(w, Kql(fails={"guest_context"}, error=error))
    f = _facts(path)[("F1e", "guest_context")]
    assert f["etat"] == "en_attente" and f["pourquoi"] == f"the query did not complete: {error}"
    assert "guest_context" in _doc(path)["lectures"]["kql_a_relire"]


def test_passing_reads_the_status_by_its_shape():
    assert dossier_guest.passing(Refusal(429)) and dossier_guest.passing(Refusal(500))
    assert dossier_guest.passing(TimeoutError()) and dossier_guest.passing(RuntimeError("cut"))
    assert not dossier_guest.passing(Refusal(400)) and not dossier_guest.passing(Refusal(403))
    response = SimpleNamespace(status_code=404)
    assert not dossier_guest.passing(type("E", (Exception,), {"response": response})())


LONG_FIRST = ("(ServiceUnavailable) The service could not complete the query against the workspace in the time "
              "it was given, please try again later")
LONG_INNER = {"code": "ServiceError", "message": "The service failed.", "innererror": {
    "code": "SEM0100", "line": 12, "pos": 6,
    "message": "'union' operator: Failed to resolve table expression named 'SyslogMessagesOfTheGuestWithALongName'; "
               "check that the table exists in the workspace and that the identity of the query can read it, "
               "then run the query again over the same window of time"}}


def test_a_long_fault_still_waiting_at_the_settling_keeps_its_message_its_line_and_its_position():
    """M9799: the lead of the settling written before a why of 299 characters, then the whole cut at 300 — the
    service's message and « (line, pos) », what DOS9 keeps, cut away. The lead is cut, never the fault."""
    w = World(at=T + timedelta(minutes=2)).bree()
    path = _dossier(w)
    _pass(w, Kql(fails={"guest_context"}, error=Refusal(503, LONG_FIRST, LONG_INNER)))
    waiting = _facts(path)[("F1e", "guest_context")]
    assert waiting["etat"] == "en_attente" and len(waiting["pourquoi"]) >= 299
    assert waiting["pourquoi"].endswith("(line 12, pos 6)")
    fault = waiting["pourquoi"][len(dossier_guest.FAILED_LEAD):]
    settled = dossier_pass._settled(_doc(path), T + timedelta(minutes=40))
    f = next(f for f in settled["faits"] if f["id"] == "guest_context")
    assert f["etat"] == "illisible" and len(f["pourquoi"]) <= 300
    assert f["pourquoi"].endswith(" - " + fault) and f["pourquoi"].startswith("its window was not closed")
    assert "the service says: ServiceError > SEM0100: 'union' operator" in f["pourquoi"]


def test_the_codes_and_the_place_of_an_inner_error_are_on_one_line_with_no_control_character():
    """M9801: the codes (and the line, the position) kept as the service wrote them — a line break, an escape in
    a why that must hold on one line."""
    error = Refusal(400, "(BadArgumentError) The request had some invalid properties", {
        "code": "Semantic\nError", "innererror": {"code": "SEM\x1b[31m0100\n", "message": "a\nb",
                                                  "line": "12\r\n", "pos": "\x076"}})
    said = dossier_guest._failure(error)
    assert said.endswith("the service says: Semantic Error > SEM [31m0100: a b (line 12, pos 6)")
    assert all(c.isprintable() for c in said)


def test_an_inner_error_with_no_code_has_no_orphan_colon():
    error = Refusal(400, "(BadArgumentError) x", {"message": "only the message"})
    assert dossier_guest._failure(error) == "(BadArgumentError) x - the service says: only the message"
    assert dossier_guest._failure(Refusal(400, "(BadArgumentError) x", {"line": 3})) == (
        "(BadArgumentError) x - the service says: (line 3)")
