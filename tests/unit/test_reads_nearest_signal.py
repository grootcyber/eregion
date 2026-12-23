"""ORD1 (#2193): the four reads that list events show first the row nearest the signal, and a query cut at its limit
says so.

The model reads ten rows of a read. The vault's log and its jobs came the oldest first, and the two Syslog reads of
`investigate` end on a `limit` with no order before it. Here: the order (`catalog.par_proximite`) — a distance to T,
to an instant or to a job's interval; the loop's own text of the two queries (`catalog.ANCREES`), run on lines by the
suite's KQL evaluator (tests/unit/kql_subset.py, never Log Analytics itself); the cut (`Lu.coupee`) said to the loop,
to `decide` and through a capture; and what the code computes, the same whatever the order. No call to Azure nor to
a model. Mutants M10070–M10076 (scripts/mutants/ORD1.py).
"""
from __future__ import annotations

import importlib.util
import json
import random
from datetime import timedelta
from pathlib import Path

import pytest

from glorfindel import kql
from glorfindel.enquiry import catalog, lecteur, loop, message, predicats
from tests.unit import kql_subset
from tests.unit.test_enquiry_production import (
    AT, LATER, M1, VM, _decide, _enquete, _response, _signal, _state,
)
from tests.unit.test_series_by_peak import ATTACKED, HIGH, SERIE, Ecoute, _eleven, _lu, _rapport

ROOT = Path(__file__).resolve().parents[2]
JOBS, ACTIVITE, SUDO, SSH = "vault_jobs", "vault_activity", "root_commands", "successful_auth_from_ip"
IP = "198.51.100.7"
NEAR = "nearest"                                          # what the row nearest the signal carries


def _iso(seconds):
    return (AT + timedelta(seconds=seconds)).isoformat()


def _event(seconds, mark):
    return {"at": _iso(seconds), "submitted": _iso(seconds + 60), "operation": mark, "status": "Succeeded",
            "category": "Administrative", "resource": "vault-01", "operation_id": mark, "ids": []}


def _job(start, end, mark):
    """`start`, `end` in seconds from T; an `end` of None: the job still runs."""
    return {"name": mark, "operation": "Backup", "status": "InProgress" if end is None else "Completed",
            "start": _iso(start) if start is not None else "", "end": _iso(end) if end is not None else "",
            "duration_s": None}


def _syslog(seconds, mark):
    return {"TimeGenerated": _iso(seconds), "SyslogMessage": mark}


def _fourteen(read_id):
    """Fourteen rows a minute apart, the nearest the signal neither the first nor among the last ten by age."""
    if read_id == JOBS:
        return [_job(-1700 + 60 * i, -1690 + 60 * i, f"old-{i:02d}") for i in range(13)] + [_job(-900, None, NEAR)]
    row = _event if read_id == ACTIVITE else _syslog
    return [row(-550 + 30 * i, f"old-{i:02d}") for i in range(13)] + [row(20, NEAR)]


def _mark(row):
    return row.get("name") or row.get("operation") or row["SyslogMessage"]


def _shuffled(rows, seed):
    return random.Random(seed).sample(rows, len(rows))


def _outcome(read_id, rows, **kw):
    return catalog.outcome(catalog.READS[read_id], rows, system="linux", at=AT, now=LATER, **kw)


# ── 1. The order ─────────────────────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("read_id", [ACTIVITE, SUDO, SSH])
def test_an_instant_is_ordered_by_its_distance_to_the_signal_before_or_after_it(read_id):
    """M10070: the rows as the read gave them. After T counts as before it; at the same distance, the earliest."""
    row = _event if read_id == ACTIVITE else _syslog
    rows = [row(-300, "e"), row(-40, "d"), row(-30, "b"), row(30, "c"), row(5, "a")]
    for seed in range(12):
        assert [_mark(r) for r in _outcome(read_id, _shuffled(rows, seed)).rows] == ["a", "b", "c", "d", "e"]


def test_a_job_is_ordered_by_the_distance_from_the_signal_to_its_interval():
    """M10072: a job ordered on its start alone — the one that ran at the signal behind one long finished."""
    rows = [_job(-1500, 10, "running at T, ended since"), _job(-1600, None, "still running, started before"),
            _job(-300, -290, "ended 290 s before"), _job(-1700, -20, "ended 20 s before"), _job(40, None, "started 40 s after")]
    want = ["running at T, ended since", "still running, started before", "ended 20 s before", "started 40 s after",
            "ended 290 s before"]
    for seed in range(12):
        assert [r["name"] for r in _outcome(JOBS, _shuffled(rows, seed)).rows] == want


@pytest.mark.parametrize("rien", [None, "", "hier", 12, True, [1], float("nan")])
@pytest.mark.parametrize("read_id", sorted(catalog.PAR_PROXIMITE))
def test_a_row_without_an_hour_comes_last_and_breaks_nothing(read_id, rien):
    """M10071: a row without an hour before the nearest one."""
    debut = catalog.PAR_PROXIMITE[read_id][0]
    rows = [{**_fourteen(read_id)[0], debut: rien}, "not a row", None, {}, {1: "a", "b": 2}, *_fourteen(read_id)]
    for seed in range(5):
        got = _outcome(read_id, _shuffled(rows, seed)).rows
        assert _mark(got[0]) == NEAR and len(got) == 19
        assert all(isinstance(r, dict) and catalog._when(r.get(debut)) for r in got[:14])


@pytest.mark.parametrize("read_id", sorted(catalog.PAR_PROXIMITE))
def test_the_same_rows_in_any_order_give_the_same_list(read_id):
    twins = [{**r, "category": "Policy", "duration_s": 3, "SyslogMessage": "twin"} for r in _fourteen(read_id)[:4]]
    rows = _fourteen(read_id) + twins
    want = json.dumps(_outcome(read_id, rows).rows)
    assert {json.dumps(_outcome(read_id, _shuffled(rows, seed)).rows) for seed in range(20)} == {want}


def test_an_hour_written_otherwise_is_the_same_hour():
    rows = [_syslog(-60, "far"), {"TimeGenerated": AT.replace(tzinfo=None), "SyslogMessage": NEAR},
            {"TimeGenerated": "2026-11-10T03:34:15+01:00", "SyslogMessage": "five seconds"},
            {"TimeGenerated": "2026-11-10T02:34:20Z", "SyslogMessage": "ten seconds"}]
    assert [_mark(r) for r in _outcome(SUDO, rows).rows] == [NEAR, "five seconds", "ten seconds", "far"]


def test_without_the_signal_s_hour_and_on_every_other_read_the_order_is_kept():
    """`investigate` (ENQ2) gives no hour: its message to the model stays the one held to the byte."""
    for read in catalog.READS.values():
        rows = _fourteen(read.id if read.id in catalog.PAR_PROXIMITE else SUDO)
        assert catalog.outcome(read, list(rows), system="linux").rows == rows or read.id == SERIE
        if read.id not in catalog.PAR_PROXIMITE and read.id != SERIE:
            assert catalog.outcome(read, list(rows), system="linux", at=AT, now=LATER).rows == rows
    assert set(catalog.PAR_PROXIMITE) == {JOBS, ACTIVITE, SUDO, SSH}


# ── 2. What the model reads ──────────────────────────────────────────────────────────────────────

def _cycle(read_id, rows):
    """One enquiry then one decision with `rows` for `read_id`: the loop's last message, decide's, the state."""
    answers = _lu(_eleven()) | {read_id: rows}
    state = None
    if read_id == SSH:
        state = _state(_signal(ttp="T1110.001", rule="ssh-brute-force", row={
            "Computer": "vm-linux-01", "_ResourceId": VM, "FailedAttempts": 40, "SourceIP": IP,
            "TimeGenerated": AT.isoformat()}))
    model, calls = Ecoute({"geste": "lire", "id": read_id}), []
    out = _enquete(state, rows=answers, modele=model)
    _decide(out, _response("snapshot"), calls=calls)
    return model.textes[-1][1], calls[-1]["messages"][1]["content"], out


def _block(text, start):
    return text.split(start, 1)[1].split("\n>>>", 1)[0].splitlines()


@pytest.mark.parametrize("read_id", [JOBS, ACTIVITE, SUDO, SSH])
def test_past_ten_rows_the_nearest_the_signal_is_the_first_the_loop_and_decide_read(read_id):
    """M10070: ten rows shown, the nearest the signal hidden behind older ones."""
    rows = _fourteen(read_id)
    said, decided, out = _cycle(read_id, rows)
    loop_, decide_ = _block(said, f"<<< read {read_id} "), _block(decided, f"<<< lecture {read_id} ")
    assert loop_[1].startswith("[1] ") and f'"{NEAR}"' in loop_[1]
    assert decide_[1].startswith("[1] ") and f'"{NEAR}"' in decide_[1]
    assert "(+4 more, not shown)" in loop_ and "14 ligne(s)" in decide_[0]
    assert not any("old-00" in line for line in loop_ + decide_)               # the oldest is the one left out
    kept = next(x for x in out["enquete"]["lectures"] if x["id"] == read_id)
    assert kept["n"] == 14 and len(kept["lignes"]) == 10 and _mark(kept["lignes"][0]) == NEAR
    # A citation names the row the model read under that number.
    ok, ko = loop._preuves([{"lecture": read_id, "ligne": 1}], {read_id: _outcome(read_id, rows)}, {read_id})
    assert ko == [] and NEAR in ok[0].texte


@pytest.mark.parametrize("read_id", [JOBS, ACTIVITE, SUDO, SSH])
def test_the_verdicts_the_gaps_and_the_messages_are_the_same_in_any_order(read_id):
    seen = set()
    for seed in range(6):
        said, decided, out = _cycle(read_id, _shuffled(_fourteen(read_id), seed))
        e = out["enquete"]
        seen.add(json.dumps([said, decided, e["verdicts_code"], e["lectures"],
                             out["telemetry_gaps"], e.get("hypotheses")], sort_keys=True, default=str))
    assert len(seen) == 1


def test_the_predicates_read_the_jobs_in_any_order():
    serie = [r for r in _eleven() if r["InstanceName"] == ATTACKED]
    jobs = [_job(-1500, -1200, "before"), _job((M1 - AT).total_seconds() + 5, None, "at the peak"), _job(None, None, "no hour")]
    seen = set()
    for seed in range(12):
        for rows in (_shuffled(jobs, seed), _outcome(JOBS, _shuffled(jobs, seed)).rows):
            lectures = {SERIE: catalog.Reading(SERIE, catalog.LIGNES, rows=serie, ingere=LATER.isoformat()),
                        JOBS: catalog.Reading(JOBS, catalog.LIGNES, rows=rows)}
            seen.add((predicats.h1(lectures, AT, LATER), predicats.h2(lectures, AT, LATER)))
    assert len(seen) == 1


# ── 3. The two queries: an order before the limit, and the cut said ──────────────────────────────

VALEURS = {SUDO: {"vm": VM}, SSH: {"vm": VM, "ip": IP}}


def _source(read_id, seconds, mark="", **over):
    """A line of Syslog the read keeps."""
    if read_id == SUDO:
        row = {"Facility": "authpriv", "ProcessName": "sudo", "SyslogMessage": f"alice : USER=root ; COMMAND=/bin/{mark}"}
    else:
        row = {"Facility": "auth", "ProcessName": "sshd", "SyslogMessage": f"Accepted publickey for {mark} from {IP} port 4"}
    return {"Type": "Syslog", "TimeGenerated": AT + timedelta(seconds=seconds), "_ResourceId": VM, **row, **over}


def _lire(read_id, source, now=LATER):
    """The read as the watch makes it, its query run on the lines of `source`."""
    def run(query, span):
        return kql_subset.run(query, source, now=now)
    return lecteur.Lecteur(AT, kql=run, now=lambda: now)(catalog.READS[read_id], VALEURS[read_id])


@pytest.mark.parametrize("read_id", [SUDO, SSH])
def test_the_loop_s_query_is_investigate_s_anchored_ordered_and_one_row_longer(read_id):
    read, n = catalog.READS[read_id], catalog.LIMITES[read_id]
    q = lecteur.texte(read, VALEURS[read_id], AT, LATER)
    debut, fin = catalog.window(read, AT)
    assert "ago(" not in q and "{" not in q and f"_ResourceId =~ {kql.literal(VM)}" in q
    assert f"TimeGenerated between (datetime({lecteur._iso(debut)}) .. datetime({lecteur._iso(fin)}))" in q
    assert "abs(TimeGenerated - datetime(2026-11-10T02:34:10.000000Z))" in q
    assert q.index("| order by Ecart asc") < q.index(f"| limit {n + 1}\n") and q.count("limit") == 1
    # Every filter of investigate's text is in the loop's, and that text has not moved (its sha256: ENQ2).
    kept = [line for line in read.query.splitlines() if line.startswith("| where") and "ago(" not in line]
    assert len(kept) >= 3 and all(line in catalog.ANCREES[read_id] for line in kept)
    assert read.query.count("ago(") == 1 and read.query.endswith(f"| limit {n}\n") and "order by" not in read.query


@pytest.mark.parametrize("read_id", [SUDO, SSH])
def test_past_its_limit_the_query_returns_the_rows_nearest_the_signal(read_id):
    """M10073: no order before the `limit` — the first lines the table holds, the nearest one not read."""
    n = catalog.LIMITES[read_id]
    source = [_source(read_id, -290 + 10 * i, f"old{i:02d}") for i in range(20)] + [_source(read_id, -2, NEAR)]
    for seed in range(6):
        lu = _lire(read_id, _shuffled(source, seed))
        assert isinstance(lu, catalog.Lu) and lu.coupee and len(lu.rows) == n
        assert NEAR in lu.rows[0]["SyslogMessage"]
        assert [r["TimeGenerated"] for r in lu.rows[1:]] == [AT + timedelta(seconds=-100 - 10 * i) for i in range(n - 1)]


@pytest.mark.parametrize("read_id", [SUDO, SSH])
def test_the_cut_is_said_only_when_there_were_more_rows(read_id):
    """M10074: the row past the limit dropped, nothing said."""
    n = catalog.LIMITES[read_id]
    for count, cut in ((0, False), (1, False), (n, False), (n + 1, True), (n + 9, True)):
        lu = _lire(read_id, [_source(read_id, -5 * i, f"c{i:02d}") for i in range(count)])
        rows = lu.rows if isinstance(lu, catalog.Lu) else lu
        assert len(rows) == min(count, n)
        assert (isinstance(lu, catalog.Lu) and lu.coupee) is cut


def test_a_line_after_the_signal_is_read_in_the_window_of_root_commands_and_ordered_with_the_others():
    source = [_source(SUDO, s, f"c{s}") for s in (-200, -20, 10, 280, 400)]
    assert [r["TimeGenerated"] for r in _lire(SUDO, source)] == [AT + timedelta(seconds=s) for s in (10, -20, -200, 280)]
    # Never past the moment it runs.
    early = _lire(SUDO, source, now=AT + timedelta(seconds=30))
    assert [r["TimeGenerated"] for r in early] == [AT + timedelta(seconds=s) for s in (10, -20, -200)]


def test_the_loop_s_text_keeps_what_investigate_s_filters_keep():
    forged = [_source(SUDO, -1, "forged", ProcessName="root"), _source(SUDO, -1, "other", _ResourceId=VM + "-b"),
              _source(SUDO, -1, "daemon", Facility="daemon")]
    assert [r["SyslogMessage"] for r in _lire(SUDO, [*forged, _source(SUDO, -30, "id")])] == [
        "alice : USER=root ; COMMAND=/bin/id"]
    lines = [_source(SSH, -1, "x", ProcessName="root"), _source(SSH, -1, SyslogMessage=f"Invalid user Accepted from {IP}"),
             _source(SSH, -1, SyslogMessage="Accepted password for a from 203.0.113.5 port 4")]
    assert [r["SyslogMessage"] for r in _lire(SSH, [*lines, _source(SSH, -30, "alice")])] == [
        f"Accepted publickey for alice from {IP} port 4"]


@pytest.mark.parametrize("read_id", [SUDO, SSH])
def test_the_loop_decide_and_the_card_s_state_say_the_cut_and_nothing_else_changes(read_id):
    """M10075: the cut known by the reader, lost by the loop."""
    lu = _lire(read_id, [_source(read_id, -5 * i, f"c{i:02d}") for i in range(catalog.LIMITES[read_id] + 1)])
    rows = [{**r, "TimeGenerated": r["TimeGenerated"].isoformat()} for r in lu.rows]
    said, decided, out = _cycle(read_id, catalog.Lu(rows, coupee=True))
    whole_said, whole_decided, whole = _cycle(read_id, rows)
    assert f"why: {catalog.COUPE_DITE}" in _block(said, f"<<< read {read_id} ")
    assert f"pourquoi : {catalog.COUPE_DITE}" in _block(decided, f"<<< lecture {read_id} ")
    assert len(catalog.COUPE_DITE) < message.VALEUR_MAX
    assert catalog.COUPE_DITE not in whole_said + whole_decided
    mine, theirs = (next(x for x in o["enquete"]["lectures"] if x["id"] == read_id) for o in (out, whole))
    assert mine["why"] == catalog.COUPE_DITE and {**mine, "why": ""} == theirs and mine["etat"] == catalog.LIGNES
    assert out["enquete"]["verdicts_code"] == whole["enquete"]["verdicts_code"]
    assert out["telemetry_gaps"] == whole["telemetry_gaps"]


def test_a_capture_and_its_replay_keep_the_cut():
    """A cut captured at the bench is said again by the harness; a capture of before reads as it did."""
    def load(name):
        spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod
    capture, harness = load("capture_enquete"), load("harness_enquete")
    rows = [_syslog(-5, "a"), _syslog(-9, "b")]
    kept = json.loads(json.dumps(capture._entree(catalog.Lu(rows, coupee=True))))
    assert kept["coupee"] is True and harness.au_moment(kept, LATER).coupee is True
    before = capture._entree(catalog.Lu(rows, LATER, True))
    assert "coupee" not in before and harness.au_moment(before, LATER).coupee is False
    assert capture._entree(rows) == rows and harness.au_moment(rows, LATER) == rows


# ── 4. A dossier written before PIC1 ─────────────────────────────────────────────────────────────

def test_a_record_without_its_volumes_names_the_ones_of_its_minutes():
    """M10076: a record kept before PIC1 has no `volumes`: the volumes tied to no disk are read on its minutes."""
    from glorfindel import dossier_guest
    guest, whole = _rapport([r for r in _eleven() if r["InstanceName"] in (ATTACKED, "/data01")])
    valeurs = {k: v for k, v in guest["valeurs"].items() if k != "volumes"}
    assert "volumes" in guest["valeurs"] and HIGH in [s["max_mbs"] for s in valeurs["serie"]]
    host = {"etat": "lu", "valeurs": {"serie": []}}
    old = dossier_guest.host_vs_guest({**guest, "valeurs": valeurs}, host, LATER)
    assert old["valeurs"]["sans_lien"] == ["/data01", ATTACKED] == whole["valeurs"]["sans_lien"]
    assert "tied to no disk of the host" in old["dit"]
