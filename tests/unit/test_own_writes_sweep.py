"""ISO20 (#1720): the watch's own writes never escalated as another's — the removal of an orphan rule
(R-C14), and a block placed and lifted while a wait of `poll_alert` is under way (R-D19).

Two cards more, both on the prudent side (docs/design/registre-isolation.md):
  - R-C14. An orphan is a rule no state names (U1, A3): when the watch takes it off, the delete lands in the
    Activity Log under Glorfindel's identity on a rule no state records — kept, marked, critical:
    « NSG changed outside Glorfindel » for the watch's own gesture. The removal is now noted among this
    process's writes (OWN2, `state.written_states`, kind `removal`) before the call to Azure, and only that
    delete of that rule, by its identity, within the removal's window, is its own (own_removal.py).
  - R-D19. `AzureActivityDetector.poll_alert` read what Glorfindel wrote once, before its wait: a block placed
    and lifted during the wait (its state never on disk when that sample was taken, its note written after)
    left its rows in the replies — the first one returned as a detection. It is now read as each row of its
    identity is judged.

Never wider: another rule of the same NSG, a write of the rule just taken off, another caller, a row out of
the removal's window or past the exclusion's memory, a note that can't be read, a row without a time — each
still escalates as on main. The oracle is what is kept (the rows, the cards), drawn from the fake's journal of
the writes, never a marker of the code (A0). On the in-memory Azure (fake_azure.py): no Azure, no model.
Mutants M395–M399 (scripts/mutants/ISO20.py).
"""
from __future__ import annotations

import time
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

from glorfindel.detectors import AzureActivityDetector
from glorfindel.providers.azure import activity, monitor, own_removal
from glorfindel.providers.azure.monitor import AzureMonitorDetector
from glorfindel.response import state

from .test_action_queue_watch import make_world
from .test_orphan_sweep import WEB, _delete, _new_vm_at, _watch_pass, _world
from .test_own_writes_lifted import OUTSIDER, OWN, _OPS, _Token, _autonomous

DELETE, WRITE = _OPS["rule.delete"], _OPS["rule.write"]


def _iso(at: float) -> str:
    return datetime.fromtimestamp(at, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f0Z")   # LA's 7 digits


def _row(rid: str, op: str = DELETE, caller: str = OWN, at: float | None = None, n: int = 0) -> dict:
    """A row as the shipped rule `nsg-change-outside-glorfindel` projects it, its `_ResourceId` as Azure
    writes it (upper case)."""
    return {"TimeGenerated": _iso(time.time() if at is None else at), "OperationNameValue": op,
            "ActivityStatusValue": "Success", "Succeeded": 1, "Callers": 1, "Caller": caller,
            "CallerIpAddress": "198.51.100.4", "CallerAppId": "", "CallerObjectId": caller if caller == OWN else "",
            "_ResourceId": rid.upper(), "ResourceGroup": "RG-NET", "CorrelationId": f"c-{op[-6:]}-{n}"}


def _journal_rows(f, start: int, ops=("rule.delete",), caller: str = OWN) -> list[dict]:
    return [_row(f"{e['nsg']}/securityrules/{e['rule']}", _OPS[e["op"]], caller, n=i)
            for i, e in enumerate(f.journal[start:], start) if e.get("op") in ops]


@pytest.fixture
def law(monkeypatch):
    """The workspace played: each pass's query returns `law["rows"]`; the identity read from the token."""
    monkeypatch.delenv("AZURE_CLIENT_ID", raising=False)
    monkeypatch.delenv("GLORFINDEL_OWN_CALLERS", raising=False)
    box = {"rows": []}
    monkeypatch.setattr(AzureMonitorDetector, "run_query", lambda self, q, timespan=None: list(box["rows"]))
    box["det"] = AzureActivityDetector("ws-test", credential=_Token())
    return box


def _pass(law, rows) -> list[dict]:
    law["rows"] = rows
    return law["det"].run_query("AzureActivity")


# ── R-C14: the removal of an orphan ─────────────────────────────────────────────────────

@pytest.fixture
def orphan(monkeypatch):
    """`web` isolated by a watch before this one (its notes gone: a restart, or past the exclusion's memory),
    then deleted with its state; a new VM takes 10.0.0.4 behind the same subnet NSG — cut off by web's rules,
    orphans. This watch's pass takes them off (U1, A3): the fake's journal says which deletes it made."""
    f, c, subnet = _world(monkeypatch)
    assert c.isolate_vm(WEB)["status"] == "isolated"
    _delete(f, WEB)
    state._WRITTEN.clear()                           # another process, or long ago: nothing of it noted here
    _new_vm_at(f, subnet, "10.0.0.4")
    start = len(f.journal)
    _watch_pass(c)
    deletes = [e for e in f.journal[start:] if e.get("op") == "rule.delete"]
    assert len(deletes) == 2 and all(e["rule"].startswith("glorfindel-") for e in deletes), deletes
    return SimpleNamespace(f=f, c=c, start=start, deletes=deletes,
                           rule_ids=[f"{e['nsg']}/securityrules/{e['rule']}" for e in deletes])


def test_the_removal_of_an_orphan_by_the_watch_is_its_own(law, orphan):
    """The two deletes of its pass land under its identity: no row kept, no card."""
    assert _pass(law, _journal_rows(orphan.f, orphan.start)) == []


def test_through_the_rule_no_card_for_the_watchs_removal(law, orphan):
    from .test_activity_logs import _poller, _shipped
    rule = _shipped("nsg-change-outside-glorfindel")
    p, sent = _poller(law["det"], rule, WEB)
    law["rows"] = _journal_rows(orphan.f, orphan.start)
    p.poll_once(rule)
    assert sent == []


def test_without_its_note_the_removal_escalates_as_on_main(law, orphan):
    """The cause, shown whole: the same deletes, the removal's notes gone — two cards, critical, under
    Glorfindel's identity, on its own rules."""
    state._WRITTEN.clear()
    kept = _pass(law, _journal_rows(orphan.f, orphan.start))
    assert len(kept) == 2 and all(r["GlorfindelIdentity"] and r["GlorfindelManaged"] for r in kept)


def test_a_removal_whose_answer_is_lost_is_noted_still(law, monkeypatch):
    """Noted before the call: Azure took the rule off, its answer never came back (a cut between the write and
    the note never leaves a write of this process without its note) — its row is still the watch's own."""
    f, c, subnet = _world(monkeypatch)
    assert c.isolate_vm(WEB)["status"] == "isolated"
    _delete(f, WEB)
    state._WRITTEN.clear()
    _new_vm_at(f, subnet, "10.0.0.4")

    def lost(op, phase, write):
        if op == "rule.delete" and phase == "after":
            raise TimeoutError("the answer of Azure never came")
    f.chaos = lost
    start = len(f.journal)
    _watch_pass(c)
    rows = _journal_rows(f, start)
    assert rows, "Azure took the rules off"
    assert _pass(law, rows) == []


def test_another_rule_of_the_same_nsg_by_its_identity_stays_critical(law, orphan):
    nsg = orphan.deletes[0]["nsg"]
    for rule in ("allow-ssh", "glorfindel-iso-in-0000000000"):
        kept = _pass(law, [_row(f"{nsg}/securityrules/{rule}")])
        assert len(kept) == 1 and kept[0]["GlorfindelIdentity"] is True, rule


def test_a_write_of_the_rule_just_taken_off_by_its_identity_stays_critical(law, orphan):
    """The removal is a delete: its identity putting a rule back under that name is no removal."""
    kept = _pass(law, [_row(rid, WRITE, n=i) for i, rid in enumerate(orphan.rule_ids)])
    assert len(kept) == 2 and all(r["GlorfindelIdentity"] for r in kept)


def test_another_caller_deleting_the_orphan_is_the_gravest_case(law, orphan):
    kept = _pass(law, _journal_rows(orphan.f, orphan.start, caller=OUTSIDER))
    assert len(kept) == 2 and all(r["GlorfindelManaged"] and not r["GlorfindelIdentity"] for r in kept)


def test_a_row_out_of_the_removals_window_stays(law, orphan):
    """Before the removal (its clock's margin past), or long after it (a delete of a rule given that name
    again): the same identity, the same operation, the same rule — kept."""
    noted = min(at for at, kind, _ in state.written_states() if kind == own_removal.KIND)
    before = noted - own_removal.SKEW_S - 60
    after = noted + own_removal.LATE_S + 60
    for at in (before, after):
        kept = _pass(law, [_row(rid, at=at, n=i) for i, rid in enumerate(orphan.rule_ids)])
        assert len(kept) == 2, at


def test_past_the_exclusions_memory_the_removal_escalates(law, orphan, monkeypatch):
    rows = _journal_rows(orphan.f, orphan.start)
    later = time.time() + activity.RECORDED_TTL_S + 1
    monkeypatch.setattr(activity.time, "time", lambda: later)
    assert len(_pass(law, rows)) == 2


def test_a_row_without_a_time_stays(law, orphan):
    rows = [{**r, "TimeGenerated": None} for r in _journal_rows(orphan.f, orphan.start)]
    assert len(_pass(law, rows)) == 2


@pytest.mark.parametrize("note", [
    {"nsg_id": "not an id", "rule": "glorfindel-x"},
    {"nsg_id": None, "rule": None},
    ["not", "a", "note"],
])
def test_a_note_that_cannot_be_read_leaves_the_card(law, note):
    """A note of another shape: left out, the pass goes on — the delete of that rule escalates."""
    state._note_written(own_removal.KIND, note)
    rid = "/subscriptions/s/resourceGroups/rg-net/providers/Microsoft.Network/networkSecurityGroups/nsg-subnet"
    assert len(_pass(law, [_row(f"{rid}/securityRules/glorfindel-x")])) == 1


def test_a_removal_in_dry_run_notes_nothing(monkeypatch):
    from glorfindel.actions import AzureConnector
    c = AzureConnector(dry_run=True)
    assert c.remove_orphan_rule({"removable": True, "nsg_id": "x", "rule": "y"})["why"] == "dry_run"
    assert not [n for n in state.written_states() if n[1] == own_removal.KIND]


# ── R-D19: a block placed and lifted while poll_alert waits ───────────────────────────────

class _Reply:
    def __init__(self, rows):
        from azure.monitor.query import LogsQueryStatus
        cols = sorted({k for r in rows for k in r})
        self.status = LogsQueryStatus.SUCCESS
        self.tables = [SimpleNamespace(columns=cols, rows=[[r.get(k) for k in cols] for r in rows])]


@pytest.fixture
def wait(tmp_path, monkeypatch):
    """The queue's world (one NSG on web's NIC, one on its subnet) and the workspace's replies played: the
    first reply runs `during` (the block placed and lifted while the wait is under way) and has no row yet;
    every later one has `rows` — the replies of a `poll_alert` that waits for its row.

    The wait's clock is the test's (FLK10, #1799): `poll_alert` reads `time.time()` and `time.sleep()` of
    monitor.py, here a clock that moves only by the wait's own sleeps. However long `during` takes (a loaded
    runner took it past the 0.3 s of the wait: the loop ended on its delay with one reply), the second reply
    always comes, and the wait that ends with nothing still ends after its 0.3 s of sleeps — never longer.
    Everything else (the notes' times, the exclusion's memory) reads the real clock."""
    monkeypatch.delenv("AZURE_CLIENT_ID", raising=False)
    monkeypatch.delenv("GLORFINDEL_OWN_CALLERS", raising=False)
    w = make_world(tmp_path, monkeypatch)
    box = {"during": None, "rows": None, "replies": 0}

    def query_workspace(workspace_id, query, timespan):
        box["replies"] += 1
        if box["replies"] == 1:
            if box["during"]:
                box["during"]()
            return _Reply([])
        return _Reply(box["rows"](w["fake"].journal) if callable(box["rows"]) else box["rows"])
    client = SimpleNamespace(query_workspace=query_workspace)
    monkeypatch.setattr(AzureMonitorDetector, "_logs_client", lambda self: client)
    clock = [0.0]

    def sleep(seconds):
        clock[0] += seconds
    monkeypatch.setattr(monitor, "time", SimpleNamespace(time=lambda: clock[0], sleep=sleep))
    w["box"], w["det"] = box, AzureActivityDetector("ws-test", credential=_Token())
    return w


def _wait(w, during, rows):
    w["box"].update(during=during, rows=rows)
    return w["det"].poll_alert("AzureActivity", since=time.time() - 60, timeout_s=0.3, interval_s=0.01,
                               verbose=False)


def _block_rows(journal, caller=OWN, op=None):
    rows = [_row(f"{e['nsg']}/securityrules/{e['rule']}", op or _OPS[e["op"]], caller, n=i)
            for i, e in enumerate(journal) if e.get("op") in _OPS]
    assert len(rows) == 4, rows                    # two writes, two deletes
    return rows


def test_a_block_placed_and_lifted_during_the_wait_is_its_own(wait):
    """The wait's first reply has nothing; meanwhile the watch blocks and lifts; the next replies carry its
    four rows — none is a detection: the wait ends with nothing."""
    assert _wait(wait, lambda: _autonomous(wait), _block_rows) is None
    assert wait["box"]["replies"] >= 2 and not state.active_blocks()


def test_another_caller_on_those_rules_during_the_wait_is_detected(wait):
    elapsed_row = _wait(wait, lambda: _autonomous(wait), lambda j: _block_rows(j, caller=OUTSIDER))
    assert elapsed_row is not None
    row = elapsed_row[1]
    assert row["Caller"] == OUTSIDER and row["GlorfindelManaged"] is True and row["GlorfindelIdentity"] is False


def test_another_operation_on_those_rules_during_the_wait_is_detected(wait):
    op = "MICROSOFT.NETWORK/NETWORKSECURITYGROUPS/SECURITYRULES/ACTION"
    elapsed_row = _wait(wait, lambda: _autonomous(wait), lambda j: _block_rows(j, op=op))
    assert elapsed_row is not None and elapsed_row[1]["GlorfindelIdentity"] is True


def test_a_note_past_the_exclusions_memory_during_the_wait_is_detected(wait):
    """The block's notes dated past RECORDED_TTL_S from their write when the rows are judged: they take
    nothing — its row is a detection, as on main."""
    def during():
        _autonomous(wait)
        old = [(at - activity.RECORDED_TTL_S - 1, kind, text) for at, kind, text in state._WRITTEN]
        state._WRITTEN.clear()
        state._WRITTEN.extend(old)
    elapsed_row = _wait(wait, during, _block_rows)
    assert elapsed_row is not None and elapsed_row[1]["GlorfindelIdentity"] is True

