"""ING2 (#2195): a rule that declares `late_s` selects on arrival and aggregates on `TimeGenerated`
(docs/design/mesure-en-retard.md, §3.4, §3.5, §4).

The workspace here delivers late: each line has its own time and the time it was written, both the test's; the
query runs as written over the lines that arrived, inside the API's window (tests/unit/kql_subset.py), and the real
RulePoller judges, sends and remembers. No Azure, no model; every identifier is made up (repository public).
Mutants M10077–M10092, M10133 (scripts/mutants/ING2.py).
"""
from __future__ import annotations

import copy
import fcntl
import hashlib
import json
import logging
import os
import re
import stat
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
import yaml

from glorfindel import agent, arrival, corroboration, signal_timing
from glorfindel import detection_rules as dr
from glorfindel.detection_rules import DetectionRule, RulePoller

from . import kql_subset

ROOT = Path(__file__).resolve().parents[2]
VM = "/subscriptions/s/resourceGroups/rg/providers/Microsoft.Compute/virtualMachines/vm-example-01"
PEER = "198.51.100.7"
T0 = datetime(2026, 12, 23, 12, 0, tzinfo=timezone.utc)
LATE = 7200

EVENTS = """
Syslog
// the rule's window and the delay it accepts
| where TimeGenerated > ago(130m)
| where ingestion_time() > ago(10m)
| where ProcessName == "useradd"
| project TimeGenerated, Computer, _ResourceId, SyslogMessage
"""
GATHERED = """
Syslog
| where TimeGenerated > ago(130m)
| summarize TimeGenerated = min(TimeGenerated), Arrived = max(ingestion_time()), Lines = count()
    by Computer, _ResourceId, AuditEvent
| where Arrived > ago(10m)
| project TimeGenerated, Computer, _ResourceId, AuditEvent, Lines
"""
AGGREGATE = """
Syslog
| where TimeGenerated > ago(130m) and ingestion_time() > ago(10m)
| where ProcessName == "sshd"
| summarize FailedAttempts = count(), IngFirstAt = min(TimeGenerated), IngLastAt = max(TimeGenerated)
    by SourceIP, Computer, _ResourceId
| where FailedAttempts >= 3
"""

# The forms of the design (§3.3), as ING3 will write the shipped rules.
WRITES = """
let samples = Perf
  | where TimeGenerated > ago(130m)                   // the window and the delay
  | where ObjectName == "Logical Disk" or ObjectName == "LogicalDisk"
  | where CounterName == "Disk Write Bytes/sec"
  | extend Arrived = ingestion_time()
  | project TimeGenerated, Arrived, Computer, _ResourceId, InstanceName, CounterValue
  | extend Vm = iff(isnotempty(_ResourceId), tolower(_ResourceId), Computer)
  | order by Vm asc, InstanceName asc, TimeGenerated asc
  | extend Same = prev(Vm) == Vm and prev(InstanceName) == InstanceName
  | extend Gap = iff(Same, TimeGenerated - prev(TimeGenerated), timespan(null)),
             PrevValue = iff(Same, prev(CounterValue), real(null)),
             PairArrived = iff(Same, max_of(Arrived, prev(Arrived)), Arrived);
samples
| join kind=leftouter (samples | summarize Step = minif(Gap, Gap >= 1s) by Vm, InstanceName)
    on Vm, InstanceName
| extend Fine = Step <= 30s, Rate = CounterValue
| extend Peak = iff(Fine, Rate, max_of(Rate, PrevValue))
| where PairArrived > ago(10m)
| where (Fine and Rate > 45000000) or (not(Fine) and Rate > 25000000)
| summarize MaxWrite = max(Peak), IngFirstAt = min(TimeGenerated), IngLastAt = max(TimeGenerated),
            IngMaxDelayS = max(datetime_diff('second', Arrived, TimeGenerated))
            by Computer, _ResourceId
"""
FAILURES = """
let failures = Syslog
  | where TimeGenerated > ago(130m)
  | extend Fresh = toint(ingestion_time() > ago(10m))
  | where Facility == "auth"
  | extend SourceIP = extract(@"from (\\S+) port", 1, SyslogMessage)
  | where isnotempty(SourceIP) and not(SourceIP matches regex @"^10\\.")
  | extend Key = strcat(SourceIP, "|", Computer, "|", _ResourceId)
  | order by Key asc, TimeGenerated asc
  | extend CumFresh = row_cumsum(Fresh, Key != prev(Key))
  | extend LastKey = next(Key, 9), Last = next(TimeGenerated, 9), LastCum = next(CumFresh, 9);
failures
| where LastKey == Key and Last - TimeGenerated <= 10m and LastCum - (CumFresh - Fresh) > 0
| summarize Start = min(TimeGenerated), End = max(Last) by Key, SourceIP, Computer, _ResourceId
| join kind=inner (failures | project Key, T = TimeGenerated) on Key
| where T between (Start .. End)
| summarize FailedAttempts = count(), IngFirstAt = min(Start), IngLastAt = max(End)
            by SourceIP, Computer, _ResourceId
"""


# ── what the guard of `late_s` recognizes, and what it refuses ───────────────────────────────────

@pytest.mark.parametrize("query", [
    EVENTS, GATHERED, AGGREGATE, WRITES, FAILURES,
    "Syslog | where TimeGenerated > ago(2h) and (ingestion_time() >= ago(600s))",
    "Syslog | extend A = ingestion_time() | where A > ago(10m) | project TimeGenerated, Computer",
    "let recent = Syslog | where ingestion_time() > ago(10m); recent | summarize n = count() by Computer",
    "Syslog | where ingestion_time() > ago(1h) | extend A = ingestion_time() | where A > ago(10m)",
    'Syslog | where SyslogMessage has "a or b; | c" | where ingestion_time() > ago(10min) // or not',
], ids=["events", "gathered", "aggregate", "writes", "failures", "brackets", "column", "let", "two", "text"])
def test_a_known_form_gives_its_arrival_window(query):
    assert arrival.selection_s(query) == 600


def _failures(old, new):
    assert FAILURES.count(old) == 1
    return FAILURES.replace(old, new)


@pytest.mark.parametrize("query", [
    "Syslog | where TimeGenerated > ago(130m)",
    "Syslog | extend Arrived = ingestion_time() | where TimeGenerated > ago(130m)",
    "Syslog | extend Fresh = toint(ingestion_time() > ago(10m)) | where Fresh >= 0",
    "Syslog | extend Fresh = toint(ingestion_time() > ago(10m)) | where Fresh == 1",
    "Syslog | where TimeGenerated > ago(130m) // | where ingestion_time() > ago(10m)",
    'Syslog | where SyslogMessage has "| where ingestion_time() > ago(10m)"',
    'Syslog | where ingestion_time() > ago(10m) or Facility == "auth"',
    'Syslog | where Facility == "x" and (ingestion_time() > ago(10m) or Facility == "auth")',
    "Syslog | where not(ingestion_time() > ago(10m))",
    "Syslog | where ingestion_time() < ago(10m)",
    "Syslog | where ingestion_time() > ago(10m) - 2h",
    "Syslog | where ingestion_time() > ago(10m) - (2h)",
    "Syslog | where ingestion_time() + 2h > ago(10m)",
    "Syslog | where ingestion_time() > TimeGenerated",
    "Syslog | project TimeGenerated, Computer | where ingestion_time() > ago(10m)",
    "Syslog | summarize A = min(ingestion_time()) by Computer | where A > ago(10m)",
    "Syslog | summarize n = countif(ingestion_time() > ago(10m)) by Computer | where n >= 0",
    "Syslog | extend A = ingestion_time() | extend A = now() | where A > ago(10m)",
    "Syslog | extend A = ingestion_time() | extend ['A'] = now() | where A > ago(10m)",
    "Syslog | extend A = ingestion_time() | extend A = now(), B = A | where B > ago(10m)",
    "Syslog | extend A = ingestion_time() | project A = now() | where A > ago(10m)",
    "Syslog | extend A = ingestion_time() | parse SyslogMessage with * 'x' A | where A > ago(10m)",
    "Syslog | join kind=rightouter (Perf) on Computer | where TimeGenerated > ago(10m)",
    "Syslog | where ingestion_time() > ago(10m) | join kind=fullouter (Syslog) on Computer",
    "Syslog | where ingestion_time() > ago(10m) | union Syslog",
    "union (Syslog | where ingestion_time() > ago(10m)), Syslog",
    "let ago = (t: timespan) { datetime(2020-01-01) }; Syslog | where ingestion_time() > ago(10m)",
    "let fresh = Syslog | where ingestion_time() > ago(10m); Syslog | where TimeGenerated > ago(130m)",
    "Syslog | where ingestion_time() > ago(10m); Syslog",
    "let t = Syslog | where ingestion_time() > ago(10m);",
    "Syslog | where ingestion_time() > ago(10m) | evaluate bag_unpack(x)",
    "Syslog | where (ingestion_time() > ago(10m)",
    "Syslog | where ingestion_time() > ago(10m) and Computer == `x`",
    "", None,
    # The brute force's own form, each of its ties undone: the key, the step, the order, the subtraction.
    _failures("LastKey == Key and ", ""),
    _failures("LastKey = next(Key, 9)", "LastKey = next(Key, 3)"),
    _failures("LastCum - (CumFresh - Fresh) > 0", "LastCum - (CumFresh - Fresh) >= 0"),
    _failures("LastCum - (CumFresh - Fresh) > 0", "LastCum > 0"),
    _failures("order by Key asc, ", "order by "),
    _failures("Key != prev(Key)", "false"),
    _failures("toint(ingestion_time() > ago(10m))", "toint(TimeGenerated > ago(10m))"),
    # The pair's: any other expression over the two arrivals.
    WRITES.replace("max_of(Arrived, prev(Arrived)), Arrived)", "max_of(Arrived, now()), Arrived)"),
    WRITES.replace("max_of(Arrived, prev(Arrived)), Arrived)", "Arrived, now())"),
    WRITES.replace("| where PairArrived > ago(10m)\n", ""),
])
def test_what_is_not_known_is_refused(query):
    assert arrival.selection_s(query) is None


@pytest.mark.parametrize("value, why", [
    (0, "not between"), (-60, "not between"), (21601, "not between"), (True, "not a whole number"),
    (60.0, "not a whole number"), ("7200", "not a whole number"), (None, "not a whole number"),
    (7800, "not under the query's longest ago()"), (7500, "more than its longest ago() less"),
])
def test_a_late_s_out_of_bounds_is_ignored_and_said(value, why):
    notes: list[str] = []
    assert arrival.late_of({"name": "r", "query": EVENTS, "late_s": value}, notes, dr._query_lookback_s) == 0
    assert len(notes) == 1 and "`late_s` ignored" in notes[0] and why in notes[0]
    assert arrival.late_of({"name": "r", "query": EVENTS, "late_s": LATE}, notes, dr._query_lookback_s) == LATE
    assert arrival.late_of({"name": "r", "query": EVENTS}, notes, dr._query_lookback_s) == 0 and len(notes) == 1


def test_the_variant_of_a_vm_in_probation_must_select_on_arrival_too():
    """It shares the rule's memory of what was sent: the same delay holds on both, or on none."""
    item = {"name": "r", "query": EVENTS, "late_s": LATE}
    for variant, why in ((EVENTS.replace("| where ingestion_time() > ago(10m)\n", ""), "does not filter on arrival"),
                         (EVENTS.replace("ago(130m)", "ago(140m)"), "its longest ago() is not the query's")):
        notes: list[str] = []
        assert arrival.late_of(item, notes, dr._query_lookback_s, variant) == 0
        assert "in `probation_query`, " in notes[0] and why in notes[0]
    assert arrival.late_of(item, [], dr._query_lookback_s, EVENTS.replace("useradd", "usermod")) == LATE


# ── at load: both layers ─────────────────────────────────────────────────────────────────────────

def _entry(name="late-rule", **over) -> dict:
    return {"name": name, "source": "azure_monitor", "workspace_id": "ws", "ttp": "T1136.001", "query": EVENTS,
            **over}


def _load(tmp_path, base=(), client=()):
    paths = []
    for name, rules in (("base.yaml", base), ("client.yaml", client)):
        (tmp_path / name).write_text(yaml.safe_dump({"rules": list(rules)}))
        paths.append(tmp_path / name)
    return dr.load_config(paths[0], client_layer=paths[1] if client else False)


@pytest.mark.parametrize("layer", ["base", "client"])
def test_late_s_is_read_and_checked_in_both_layers(tmp_path, layer):
    unfiltered = EVENTS.replace("| where ingestion_time() > ago(10m)\n", "| extend Arrived = ingestion_time()\n")
    base = [_entry("shipped", query="Syslog | where TimeGenerated > ago(10m) | project TimeGenerated, _ResourceId")]
    mine = [_entry("good", late_s=LATE), _entry("bad", late_s=LATE, query=unfiltered)]
    cfg = _load(tmp_path, base + mine) if layer == "base" else _load(tmp_path, base, mine)
    assert {r.name: r.late_s for r in cfg.rules} == {"shipped": 0, "good": LATE, "bad": 0}
    [note] = [n for n in cfg.notes if "late_s" in n]
    assert note.startswith("Rule “bad”: `late_s` ignored — the query does not filter on arrival")
    # What the rules judged on their own time alone never see, by window; the good one is not among them.
    # Nothing there says that « bad » declares no `late_s`: it does, and the note above says why it is ignored.
    said = "Judged on TimeGenerated only (no recognized filter on arrival) — a row that arrives more than "
    assert cfg.time_only == [said + "10 min after its time is never judged: shipped",
                             said + "130 min after its time is never judged: bad"]
    assert cfg.all_notes == [*cfg.notes, *cfg.time_only]


# What the guard cannot read at all: too deep for its recursion, a number too long for Python's int().
UNREADABLE = {
    "parentheses": EVENTS.replace('ProcessName == "useradd"', "(" * 1000 + 'ProcessName == "useradd"' + ")" * 1000),
    "digits": EVENTS.replace("| project ", f"| extend L = next(Computer, {'9' * 5000})\n| project "),
    "iff": EVENTS.replace("ingestion_time() >", "iff(true, 1, " * 1000 + "ingestion_time()" + ")" * 1000 + " >"),
}


@pytest.mark.parametrize("over", [{}, {"late_s": LATE}, {"late_s": LATE, "query": EVENTS}], ids=["none", "late_s", "probation"])
@pytest.mark.parametrize("shape", UNREADABLE)
def test_a_query_the_guard_cannot_read_never_takes_the_other_rules_away(tmp_path, shape, over):
    """The guard reads every rule of the data plane at load, those that ask nothing of it too. It refuses on what it
    cannot read; raising there, the watch would load no rule at all, the shipped ones included."""
    query = UNREADABLE[shape]
    assert arrival.selection_s(query) is None
    mine = _entry("mine", **{"query": query, **over, **({"probation_query": query} if "query" in over else {})})
    cfg = _load(tmp_path, [_entry("shipped", late_s=LATE)], [mine])
    assert {r.name: (r.late_s, r.enabled) for r in cfg.rules} == {"shipped": (LATE, True), "mine": (0, True)}
    refused = [n for n in cfg.notes if n.startswith("Rule “mine”: `late_s` ignored — ")]
    assert len(refused) == ("late_s" in over) and all("does not filter on arrival" in n for n in refused)


def test_a_late_s_too_long_to_write_is_refused_like_another(tmp_path):
    """YAML reads a hexadecimal number of any length; Python refuses to write its digits."""
    (tmp_path / "base.yaml").write_text(yaml.safe_dump({"rules": [_entry("shipped"), _entry("mine", late_s=77)]})
                                        .replace("77", "0x" + "f" * 5000))
    cfg = dr.load_config(tmp_path / "base.yaml", client_layer=False)
    assert {r.name: r.late_s for r in cfg.rules} == {"shipped": 0, "mine": 0}
    assert any("`late_s` ignored — not between 1 and 21600 s" in n for n in cfg.notes)


@pytest.mark.parametrize("over, said", [
    ({"late_s": LATE}, []),
    # Known 129 min while the query selects ten: a burst forty minutes after the first makes no card.
    ({"late_s": 60}, ["on 10 min of arrivals, but an aggregated row stays known for over 129 min — a second burst in "
                      "that time makes no card (`late_s: 7200` matches the query)"]),
    ({}, ["on 10 min of arrivals, but an aggregated row stays known for over 130 min — a second burst in that time "
          "makes no card (`late_s: 7200` matches the query)"]),
    ({"query": AGGREGATE.replace("130m", "1d")}, [
        "on 10 min of arrivals, but an aggregated row stays known for over 1440 min — a second burst in that time makes "
        "no card (its longest ago() is over the 21600 s `late_s` can cover)"]),
    # A line that arrived between two passes has left the window at the next one.
    ({"query": AGGREGATE.replace("ago(10m)", "ago(1m)"), "late_s": 7740, "interval_s": 300}, [
        "on 1 min of arrivals, no more than its interval (5 min) — a line that arrives between two passes may never be "
        "judged"]),
    # The same length does not cover it either: the wait starts once a pass is over, its query and its cards added.
    ({"query": AGGREGATE.replace("ago(10m)", "ago(1m)"), "late_s": 7740, "interval_s": 60}, [
        "on 1 min of arrivals, no more than its interval (1 min) — a line that arrives between two passes may never be "
        "judged"]),
    ({"query": AGGREGATE.replace("ago(10m)", "ago(1m)"), "late_s": 7740, "interval_s": 59}, []),
    # An event is known by itself: no burst of it to hide. The interval still counts for it.
    ({"query": EVENTS}, []),
    ({"query": GATHERED, "late_s": 60}, []),
    ({"query": EVENTS, "interval_s": 600}, [
        "on 10 min of arrivals, no more than its interval (10 min) — a line that arrives between two passes may never "
        "be judged"]),
], ids=["fits", "too small", "none", "too far", "between passes", "same length", "each pass", "events", "gathered",
        "events between passes"])
@pytest.mark.parametrize("layer", ["base", "client"])
def test_a_window_that_does_not_fit_is_said_with_the_other_notes(tmp_path, layer, over, said):
    """`late_s` holds all the same: neither is worse than without it. The rule only stops passing for right."""
    other, mine = _entry("other", query="Syslog | where TimeGenerated > ago(10m) | project TimeGenerated, _ResourceId"), \
        _entry("mine", **{"query": AGGREGATE, **over})
    cfg = _load(tmp_path, [other, mine]) if layer == "base" else _load(tmp_path, [other], [mine])
    assert next(r for r in cfg.rules if r.name == "mine").late_s == over.get("late_s", 0)
    assert [n for n in cfg.notes if "of arrivals" in n] == [f"Rule “mine”: the query selects {s}" for s in said]


def test_the_windows_of_the_variant_of_a_vm_in_probation_are_checked_too():
    rule = DetectionRule(name="r", source="azure_monitor", workspace_id="ws", query=AGGREGATE, ttp="T", resource_id="",
                         late_s=LATE, probation_query=AGGREGATE.replace("ago(10m)", "ago(5m)"))
    [note] = arrival.window_notes([rule], dr._query_lookback_s)
    assert note.startswith("Rule “r”: in `probation_query`, the query selects on 5 min of arrivals, but ")


_FRESH = "{} | where TimeGenerated > ago(130m) and ingestion_time() > ago(10m) | "


@pytest.mark.parametrize("rest, burst", [
    ("where Facility == 'auth'", False),
    ("project TimeGenerated, Computer", False),
    ("project Computer, SyslogMessage", True),
    ("project TimeGenerated = now(), Computer", False),
    ("project-away TimeGenerated, Facility", True),
    ("project-away Time*", True),
    ("project-away Facility", False),
    ("project-keep Time*, Computer", False),
    ("project-keep Computer", True),
    ("project-rename At = TimeGenerated", True),
    ("project-rename Host = Computer", False),
    ("distinct Computer", True),
    ("distinct TimeGenerated, Computer", False),
    ("summarize n = count() by Computer", True),
    ("summarize At = min(TimeGenerated) by Computer", True),
    ("summarize n = count() by Computer, bin(TimeGenerated, 5m)", False),
    ("summarize arg_max(TimeGenerated, *) by Computer", False),
    ("summarize n = count() by Computer | extend TimeGenerated = now()", False),
    ("summarize n = count() by Computer | join kind=inner (Heartbeat) on Computer | top 5 by n", True),
    # The other two events of `_row_identity`: an operation of the control plane, a finding of Entra ID.
    ("summarize n = count() by CorrelationId, OperationNameValue", False),
    ("summarize n = count() by CorrelationId", True),
    ("project EventId = Id, UserPrincipalName | extend EntraOperation = 'Add member'", False),
])
def test_a_second_burst_is_said_of_a_rule_of_measures_only(rest, burst):
    rule = DetectionRule(name="r", source="azure_monitor", workspace_id="ws", ttp="T", resource_id="",
                         query=_FRESH.format("AzureActivity" if "CorrelationId" in rest else "Syslog") + rest)
    assert arrival.selection_s(rule.query) == 600
    assert ["a second burst" in n for n in arrival.window_notes([rule], dr._query_lookback_s)] == [True] * burst


def _shipped():
    return dr.load_config(dr.shipped_rules_path(), client_layer=False, environ={},
                          glorfindel_cfg=SimpleNamespace(monitoring_backends=[SimpleNamespace(
                              name="law", type="azure_monitor", workspace_id="ws", endpoint="")]))


def test_the_limit_of_the_rules_as_shipped_is_said_once_and_is_no_alarm(caplog):
    """Until ING3 rewrites them: a line or two in the banner and in `glorfindel rules`, none per pass, never a
    warning; neither the control plane nor the identities."""
    dr._NOTES_LOGGED.clear()
    with caplog.at_level(logging.INFO, logger="glorfindel.detection_rules"):
        cfg = _shipped()
        _shipped()
    said = [r for r in caplog.records if "TimeGenerated only" in r.getMessage()]
    assert len(said) == len(cfg.time_only) == 2 and {r.levelno for r in said} == {logging.INFO}
    named = {n for line in cfg.time_only for n in line.split("never judged: ")[1].split(", ")}
    assert named == {r.name for r in cfg.rules if r.enabled and RulePoller._plane(r) == "data"} and len(named) == 9
    assert not any("TimeGenerated only" in n for n in cfg.notes)


def test_the_limit_is_printed_where_the_notes_are(capsys, monkeypatch):
    from rich.console import Console
    from glorfindel import rule_check
    from glorfindel.watch.rules import _say_layers
    cfg = _shipped()
    console = Console(width=400)
    _say_layers(console, cfg)
    assert capsys.readouterr().out.count("Judged on TimeGenerated only") == 2
    monkeypatch.setattr(dr, "load_config", lambda *a, **k: cfg)
    assert rule_check.load_rules("x")[1] == cfg.all_notes


# ── the shipped rules: nothing moves ─────────────────────────────────────────────────────────────

IDENTITIES = ("row:Computer=vm-example-01", "ts:2026-12-23T12:00:00Z|abc", "ts:2026-12-23T12:00:00Z|ev:1.2:3",
              "ts:2026-12-23T12:00:00Z", "op:c|o|r", "entra:e")


@pytest.mark.parametrize("name", [r["name"] for r in yaml.safe_load(dr.shipped_rules_path().read_text())["rules"]])
def test_a_shipped_rule_keeps_its_window_and_its_memory(name, monkeypatch):
    """The window asked of the API, and how long each form of identity stays known: the longest ago() and 300 s."""
    rule = next(r for r in _shipped().rules if r.name == name)
    assert rule.late_s == 0
    window = dr._query_lookback_s(rule.query) + 300
    now = time.time()
    dr._save_status({name: {"dispatched": {"vm": {**{i: now - window + 60 for i in IDENTITIES},
                                                 **{i + "~": now - window - 1 for i in IDENTITIES}}}}})
    monkeypatch.setattr(dr, "time", SimpleNamespace(time=lambda: now, sleep=time.sleep))
    asked = []
    poller = RulePoller([rule], dispatch=lambda s: None, ip_owners=dict)
    poller._detectors[name] = SimpleNamespace(run_query=lambda q, timespan: asked.append(timespan) or [])
    poller._targets = lambda r: [(VM, "vm-example-01")]
    poller.poll_once(rule)
    assert set(json.loads(dr._STATUS_FILE.read_text())[name]["dispatched"]["vm"]) == set(IDENTITIES)
    [(start, end)] = asked
    assert (end - start).total_seconds() == window + 60


# ── a workspace that delivers late ───────────────────────────────────────────────────────────────

class _Late:
    """Log Analytics as the watch meets it: a line exists once written, and the API's window cuts on its own time."""

    def __init__(self):
        self.now, self.lines = T0, []

    def add(self, at: datetime, arrived: datetime, **columns) -> None:
        self.lines.append({"TimeGenerated": at, kql_subset.ARRIVED: arrived, "Computer": "vm-example-01",
                           "_ResourceId": VM, **columns})

    def run_query(self, query, timespan):
        width = timespan[1] - timespan[0]
        end = self.now + timedelta(minutes=1)
        there = [r for r in self.lines if r[kql_subset.ARRIVED] <= self.now and end - width <= r["TimeGenerated"] <= end]
        return kql_subset.run(query, there, self.now)


class _Watch:
    def __init__(self, monkeypatch, query, *, late_s=LATE, name="late-rule", ttp="T1136.001"):
        self.logs, self.sent = _Late(), []
        self.rule = DetectionRule(name=name, source="azure_monitor", workspace_id="ws", query=query, ttp=ttp,
                                  resource_id=VM, asset_name="vm-example-01", late_s=late_s)
        monkeypatch.setattr(dr, "time", SimpleNamespace(time=lambda: self.logs.now.timestamp(), sleep=time.sleep))
        self.restart()

    def restart(self):
        self.poller = RulePoller([self.rule], dispatch=self.sent.append, ip_owners=dict)
        self.poller._detectors[self.rule.name] = self.logs

    def until(self, minutes: float, restart_at=()):
        """A pass a minute, up to `minutes` after T0."""
        while self.logs.now < T0 + timedelta(minutes=minutes):
            self.logs.now += timedelta(minutes=1)
            if (self.logs.now - T0) / timedelta(minutes=1) in restart_at:
                self.restart()
            self.poller.poll_once(self.rule)
        return self.sent


def _at(minutes: float) -> datetime:
    return T0 + timedelta(minutes=minutes)


def test_a_line_forty_minutes_late_is_judged_once_and_only_once(monkeypatch):
    """Late, then read at each of the next ten passes, across a restart of the watch: one card. The same line under
    the rule as it was before: never judged."""
    watch = _Watch(monkeypatch, EVENTS)
    watch.logs.add(_at(0), _at(40), ProcessName="useradd", SyslogMessage="new user: name=svc")
    assert watch.until(39) == []
    assert len(watch.until(180, restart_at=(43, 60))) == 1

    before = _Watch(monkeypatch, "Syslog | where TimeGenerated > ago(10m)", late_s=0, name="before")
    before.logs.add(_at(0), _at(40), ProcessName="useradd", SyslogMessage="new user: name=svc")
    assert before.until(180) == []


@pytest.mark.parametrize("second_after", [20, 100])
def test_an_event_read_again_when_its_last_record_arrives_is_the_same_event(monkeypatch, second_after):
    """An audit event gathered by its serial is selected again when another of its records is written, up to the
    delay the rule accepts: known for as long as the query can read it, not for the selection window alone."""
    watch = _Watch(monkeypatch, GATHERED)
    watch.logs.add(_at(0), _at(1), AuditEvent="1767000000.1:7")
    watch.logs.add(_at(0), _at(1 + second_after), AuditEvent="1767000000.1:7")
    assert len(watch.until(200, restart_at=(50,))) == 1


def test_a_second_burst_after_the_selection_window_is_a_second_card(monkeypatch):
    """An aggregated row is one detection for the ten minutes the rule selects and the five of margin — never for the
    two hours it reads back: the same address, the same VM, forty minutes later, is said again."""
    watch = _Watch(monkeypatch, AGGREGATE, ttp="T1110.001")
    for start in (0, 40):
        for i in range(4):
            watch.logs.add(_at(start + i / 10), _at(start + 1), ProcessName="sshd", SourceIP=PEER)
    assert len(watch.until(30)) == 1
    assert len(watch.until(200, restart_at=(45,))) == 2
    assert [s["raw_signal"]["first_result_row"]["FailedAttempts"] for s in watch.sent] == [4, 4]


def test_a_flood_of_events_kept_two_hours_stays_small(monkeypatch):
    """§5: what the longer memory of the events weighs — 5 000 lines of one VM, all known until the delay is over."""
    watch = _Watch(monkeypatch, EVENTS)
    for i in range(5000):
        watch.logs.add(_at(0) + timedelta(milliseconds=i), _at(1), ProcessName="useradd", SyslogMessage=f"line {i}")
    watch.until(2)
    known = json.loads(dr._STATUS_FILE.read_text())["late-rule"]["dispatched"]
    assert sum(map(len, known.values())) == 5000 and dr._STATUS_FILE.stat().st_size < 700_000
    watch.logs.now = _at(140)
    watch.poller.poll_once(watch.rule)
    assert not any(json.loads(dr._STATUS_FILE.read_text())["late-rule"]["dispatched"].values())


# ── the hours beside the signal, never in it ─────────────────────────────────────────────────────

ROW = {"SourceIP": PEER, "Computer": "vm-example-01", "_ResourceId": VM, "FailedAttempts": 34}
HOURS = {"IngFirstAt": _at(-40), "IngLastAt": "2026-12-23T11:25:00Z", "IngMaxDelayS": 2400}


def _poll(rows, *, late_s=0, ttp="T1110.001", query="Syslog | where TimeGenerated > ago(10m)", dry_run=False,
          source="azure_monitor", name="brute"):
    sent: list[dict] = []
    rule = DetectionRule(name=name, source=source, workspace_id="ws", query=query, ttp=ttp, resource_id=VM,
                         asset_name="vm-example-01", late_s=late_s)
    poller = RulePoller([rule], dispatch=sent.append, ip_owners=dict, dry_run=dry_run)
    poller._detectors[name] = SimpleNamespace(
        run_query=lambda q, timespan: copy.deepcopy(rows) if q == query else [])
    poller.poll_once(rule)
    return sent


def _plain(sig: dict) -> dict:
    """The signal without what changes at each one: its id, its hours."""
    sig = json.loads(json.dumps(corroboration.strip(sig), default=str))
    sig["signal_id"] = sig["timestamp"] = sig["context"]["run_id"] = "-"
    return sig


def test_the_message_the_model_reads_is_the_same_to_the_byte(monkeypatch):
    """With the three columns, without them: one text, frozen — not a byte of it moves for a rule of today."""
    messages = []
    for row in (ROW, {**ROW, **HOURS}):
        dr._save_status({})
        [sig] = _poll([row])
        messages.append(agent._build_user_message(_plain(sig), []))
    assert messages[0] == messages[1] and "Ing" not in messages[0] and "34" in messages[0]
    assert hashlib.sha256(messages[0].encode()).hexdigest() == \
        "786e235f6abe3e58ef63c9f846dc55a3c8d3e2fb83883e995c2c4dd1d2768380"


def test_the_row_is_routed_and_known_without_its_hours():
    """They change at each pass: in the identity, the same burst would be a new card each time."""
    assert len(_poll([{**ROW, **HOURS}])) == 1
    assert _poll([{**ROW, **HOURS, "IngLastAt": "2026-12-23T11:59:00Z"}]) == []
    [known] = json.loads(dr._STATUS_FILE.read_text())["brute"]["dispatched"].values()
    assert list(known) == [dr._row_identity(ROW)]


def test_an_announced_attacks_detection_carries_none_of_them():
    """`attack_started`: the row found by the rule's query goes straight to the model."""
    state = {"signal": {"event": "attack_started", "ttp": "T1110.001", "resource_id": VM, "signal_id": "s",
                        "raw_signal": {"detection_source": "azure_monitor", "detection_query": "Syslog | …",
                                       "detection_timeout_s": 300, "attack_time": time.time() - 60,
                                       "log_analytics_workspace_id": "ws"}}}
    detector = MagicMock()
    detector.poll_alert.return_value = (30.0, {**ROW, **HOURS})
    with patch("glorfindel.detectors.detector_for", return_value=detector):
        found = agent.poll_detection(state)["signal"]["raw_signal"]
    assert found["detected_data"] == ROW and "Ing" not in json.dumps(found, default=str)


def test_the_correlation_gets_the_hours_beside_the_rows(monkeypatch):
    seen = {}

    def settle(ttp, routed, judged, run_query, known, identity, window, **kw):
        [(_, rows)] = routed.values()
        seen.update(rows=rows, hours=kw["timing"][id(rows[0])], window=window)
        return {}
    monkeypatch.setattr(dr.correlation, "settle", settle)
    _poll([{**ROW, **HOURS}], query=AGGREGATE, late_s=LATE)
    assert seen == {"rows": [ROW], "hours": HOURS, "window": 130 * 60 + 300}


# ── signal_timing.jsonl ──────────────────────────────────────────────────────────────────────────

def test_one_line_per_signal_with_the_hours_of_its_query():
    [sig] = _poll([{**ROW, **HOURS}])
    [line] = signal_timing.entries()
    at = datetime.fromisoformat(line.pop("at"))
    assert abs((datetime.now(timezone.utc) - at).total_seconds()) < 60
    assert line == {"signal_id": sig["signal_id"], "rule": "brute", "vm": VM,
                    "IngFirstAt": "2026-12-23T11:20:00+00:00", "IngLastAt": "2026-12-23T11:25:00+00:00",
                    "IngMaxDelayS": 2400}
    assert stat.S_IMODE(signal_timing.path().stat().st_mode) == 0o600


def test_an_event_gives_its_own_hour_and_an_unread_one_nothing():
    _poll([{"Computer": "vm-example-01", "_ResourceId": VM, "TimeGenerated": _at(0), "SyslogMessage": "x"}], name="a")
    _poll([{**ROW, "IngFirstAt": "yesterday", "IngMaxDelayS": float("nan")}], name="b")
    first, second = signal_timing.entries()
    assert first["TimeGenerated"] == T0.isoformat() and not {*arrival.COLUMNS} & {*first}
    assert set(second) == {"signal_id", "at", "rule", "vm"}


def test_a_summary_says_the_hours_of_every_row_it_sums_up():
    """Past the cap of a pass, one card names the rows left without their own: the earliest, the latest, the longest."""
    rows = [{**ROW, "SourceIP": f"198.51.100.{i}", "FailedAttempts": 100 - i, "IngFirstAt": _at(-i),
             "IngLastAt": _at(i), "IngMaxDelayS": i} for i in range(1, 9)]
    sent = _poll(rows)
    assert len(sent) == 6 and "OmittedRows" in sent[-1]["raw_signal"]["first_result_row"]
    assert "Ing" not in json.dumps(sent, default=str)
    last = signal_timing.entries()[-1]
    assert (last["IngFirstAt"], last["IngLastAt"], last["IngMaxDelayS"]) == \
        (_at(-8).isoformat(), _at(8).isoformat(), 8)


def test_nothing_is_written_of_a_dry_run_nor_of_the_control_plane():
    _poll([{**ROW, **HOURS}], dry_run=True)
    assert signal_timing.entries() == [] and not signal_timing.path().exists()
    row = {"TimeGenerated": _at(0), "OperationNameValue": "MICROSOFT.COMPUTE/X/WRITE", "CorrelationId": "c",
           "Caller": "someone@example.org", "_ResourceId": VM, "ActivityStatusValue": "Success"}
    assert _poll([row], source="azure_activity", query="AzureActivity | where TimeGenerated > ago(1h)")
    assert signal_timing.entries() == []


def test_the_hours_are_kept_thirty_days_whatever_the_poller_forgets(monkeypatch):
    """The measure needs months of them (ING8): neither the pass nor the end of the rule's window takes them away."""
    _poll([{**ROW, **HOURS}])
    now = time.time()
    clock = {"now": now + 3 * 3600}
    monkeypatch.setattr(signal_timing, "time", SimpleNamespace(time=lambda: clock["now"]))
    signal_timing._PRUNED.clear()
    _poll([{**ROW, "SourceIP": "198.51.100.8"}])
    assert len(signal_timing.entries()) == 2
    clock["now"] = now + 29 * 86400
    _poll([{**ROW, "SourceIP": "198.51.100.9"}])
    assert len(signal_timing.entries()) == 3
    clock["now"] = now + 31 * 86400
    _poll([{**ROW, "SourceIP": "198.51.100.10"}])
    assert signal_timing.entries() == []           # the real clock wrote all four thirty-one days before this one
    assert stat.S_IMODE(signal_timing.path().stat().st_mode) == 0o600


def test_a_line_cut_short_by_a_crash_stays_alone():
    signal_timing.path().parent.mkdir(parents=True, exist_ok=True)
    signal_timing.path().write_text('{"signal_id": "ru')
    [sig] = _poll([{**ROW, **HOURS}])
    assert [e["signal_id"] for e in signal_timing.entries()] == [sig["signal_id"]]


@pytest.mark.skipif(os.geteuid() == 0, reason="root writes everywhere")
def test_a_write_that_fails_holds_no_signal_and_is_said(caplog):
    signal_timing.path().mkdir(parents=True)
    with caplog.at_level(logging.WARNING, logger="glorfindel.detection_rules"):
        assert len(_poll([{**ROW, **HOURS}, {**ROW, "SourceIP": "198.51.100.8"}])) == 2
    status = json.loads(dr._STATUS_FILE.read_text())["brute"]
    assert status["last_error"].startswith("signal_timing: ") and sum(map(len, status["dispatched"].values())) == 2
    assert sum("signal_timing" in r.getMessage() for r in caplog.records) == 1       # once a pass, not once a signal
    signal_timing.path().rmdir()                                  # writable again: said no longer
    _poll([{**ROW, "SourceIP": "198.51.100.9"}])
    assert "last_error" not in json.loads(dr._STATUS_FILE.read_text())["brute"] and len(signal_timing.entries()) == 1


def test_a_file_held_elsewhere_holds_neither_the_signals_nor_what_was_sent_nor_the_next_pass(monkeypatch):
    """Another process holds the lock and never lets go: every signal leaves, their identities are on disk before the
    hours are written, and the rule's thread gives up on the hours and goes on — said."""
    monkeypatch.setattr(signal_timing, "WAIT_S", 0.2)
    signal_timing.path().parent.mkdir(parents=True, exist_ok=True)
    rows = [{**ROW, **HOURS}, {**ROW, "SourceIP": "198.51.100.8"}]
    asked, write = [], signal_timing.record

    def record(rule, noted):
        known = json.loads(dr._STATUS_FILE.read_text())[rule]["dispatched"]
        asked.append((len(noted), sum(map(len, known.values()))))
        return write(rule, noted)
    monkeypatch.setattr(signal_timing, "record", record)
    sent: list[dict] = []
    with signal_timing.path().with_name("signal_timing.jsonl.lock").open("a") as held:
        fcntl.flock(held, fcntl.LOCK_EX)
        one_pass = threading.Thread(target=lambda: sent.extend(_poll(rows)), daemon=True)
        one_pass.start()
        one_pass.join(20)
        gave_up = not one_pass.is_alive()
    assert gave_up and len(sent) == 2 and asked == [(2, 2)]
    assert json.loads(dr._STATUS_FILE.read_text())["brute"]["last_error"].startswith("signal_timing: TimeoutError: ")


def test_one_line_that_cannot_be_written_leaves_the_others(caplog):
    """A delay no float can hold: its line is lost and said, the pass's other one is kept."""
    good, bad = _poll([{**ROW, **HOURS}, {**ROW, "SourceIP": "198.51.100.8", "IngMaxDelayS": 10 ** 400}])[:2]
    assert {e["signal_id"] for e in signal_timing.entries()} < {good["signal_id"], bad["signal_id"]}
    assert len(signal_timing.entries()) == 1
    assert json.loads(dr._STATUS_FILE.read_text())["brute"]["last_error"].startswith("signal_timing: OverflowError")


def test_no_path_of_the_message_reads_the_file(tmp_path):
    """The poller writes it; nothing of Glorfindel nor of the console reads it back — the measure will (ING8)."""
    named = {str(f.relative_to(ROOT)): f.read_text() for d in ("glorfindel", "eregion_console", "eregion_core")
             for f in (ROOT / d).rglob("*.py") if "signal_timing" in f.read_text()}
    # The measure of the rules names its fault (`last_error`), never the module nor its file.
    assert "signal_timing." not in named.pop("glorfindel/detection_reliability.py")
    assert set(named) == {"glorfindel/signal_timing.py", "glorfindel/detection_rules.py"}
    calls = re.findall(r"signal_timing\.(\w+)", named["glorfindel/detection_rules.py"].replace("signal_timing.py", ""))
    assert set(calls) == {"record"}
    # And with the file full, the same words.
    [sig] = _poll([ROW])
    before = agent._build_user_message(_plain(sig), [])
    with signal_timing.path().open("a") as f:
        f.write(json.dumps({"signal_id": sig["signal_id"], "at": T0.isoformat(), "rule": "MARKED"}) + "\n")
    assert agent._build_user_message(_plain(sig), []) == before
