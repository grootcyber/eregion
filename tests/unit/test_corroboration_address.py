"""ISO9 (#1678, R-B05): an action that names an address has one proof of it, its flows (`flow_blobs`) — even on a
table a VM cannot write (`SAFE_TABLES`).

The register of the isolation path (docs/design/registre-isolation.md, R-B05): a query that reads only tables a
local user cannot write (`Perf`, `StorageBlobLogs`, `NTANetAnalytics`) is `not_required` — it proves what the VM
did, never where an address came from (the aggregated flows sum a source over 10 minutes, §3.10). A block decided
on such a line ran alone, its address proven by nothing. Now:

- a block on a verdict `not_required`, or `corroborated` by no flow source, is a card `corroboration_pending`,
  approvable in one click, its reason said (`corroboration.address_unproven`);
- the isolation on a table a VM cannot write runs alone as before (it names no address);
- the path of the 1.0 — a brute force read in `Syslog`, its block corroborated by `flow_blobs` — runs alone;
- the breaker's replay of a held block (`action_breaker._replay_one`) asks the same: its flows, about its address.
"""
from __future__ import annotations

import pytest

from eregion_core import action_queue
from glorfindel import corroboration

from .test_corroboration import (PEER, VM, _bf_row, _cards, _decide, _poll, _respond, _rule, _signal,  # noqa: F401
                                 hermetic, source)

# A rule of the client on the aggregated flows, and one on the counters: tables a VM cannot write, naming an address.
SAFE_QUERIES = {
    "NTANetAnalytics": ("NTANetAnalytics | where FlowStatus == \"Allowed\" "
                        "| summarize FailedAttempts = count() by SourceIP = SrcIp, _ResourceId"),
    "Perf": "Perf | where CounterName == \"Disk Write Bytes/sec\" | project SourceIP = Computer, _ResourceId",
}


@pytest.mark.parametrize("table", sorted(SAFE_QUERIES))
@pytest.mark.parametrize("flows_declared", [False, True])
def test_a_block_on_a_table_a_vm_cannot_write_is_a_card_without_its_flows(request, table, flows_declared):
    """M290: the dispensation of the safe table never stands for an address — the block held on a card a human
    approves in one click, its reason said in English; nothing written. A flow source declared changes nothing: a
    line that needs no proof reads none."""
    if flows_declared:
        request.getfixturevalue("source")
    [sig] = _poll(_rule("client-flows", "T1110", SAFE_QUERIES[table]), [_bf_row()])
    v = corroboration.carried(sig)
    assert v["status"] == "not_required" and v["ip"] == PEER
    final, writes = _respond(sig)
    assert writes == [] and final["escalate"] and final["held_by"] == corroboration.HELD_PENDING
    [card] = _cards(corroboration.PENDING_TYPE)
    assert card["action"] == "block_suspicious_ip"
    assert f"reads only {table}" in card["reason"]
    assert f"{PEER} is proven by its flows alone (flow_blobs), none read for it" in card["reason"]
    assert "An address is proven by its flows alone: 'block_suspicious_ip' held for a human." in card["reason"]
    assert "Syslog line" not in card["reason"]
    assert action_queue.proposed_verbs(card) == frozenset({"block_ip"})          # one click, a human's
    assert _cards(corroboration.REFUSED_TYPE) == []


def test_an_isolation_on_a_table_a_vm_cannot_write_runs_alone_as_before():
    """The isolation names no address: a disk's write rate isolates alone, as before (no source, no read)."""
    [sig] = _poll(_rule("ransomware-disk-write", "T1486"), [{"Computer": "vm-a3", "_ResourceId": VM,
                                                              "MaxWrite": 147000000}])
    assert corroboration.carried(sig)["status"] == "not_required"
    _final, writes = _respond(sig, "isolate_vm")
    assert writes == ["isolate_vm"]


@pytest.mark.usefixtures("source")
def test_the_path_of_the_1_0_a_brute_force_blocked_on_its_flows_runs_alone():
    """The path of the 1.0 (Jonathan, 01/12): the shipped brute force, read in `Syslog`, its block corroborated by
    `flow_blobs` for its very address — autonomous, its card says the proof."""
    [sig] = _poll(_rule(), [_bf_row()])
    assert corroboration.carried(sig)["status"] == "corroborated"
    assert corroboration.carried(sig)["source"] == "flow_blobs"
    final, writes = _respond(sig)
    assert writes == ["block_suspicious_ip"] and final["escalate"] is False


def _verdict(status, src):
    return corroboration.verdict(status, required=status != "not_required", resource_id=VM, ip=PEER, source=src,
                                 why="the query reads only NTANetAnalytics" if status == "not_required" else "w")


@pytest.mark.parametrize("status,src,held", [
    ("not_required", "none", True),
    ("corroborated", "audit", True),
    ("corroborated", "flow_blobs", False),
    ("corroborated", "flow_blobs+audit", False),
])
def test_a_block_passes_on_its_flows_alone(status, src, held):
    """The guard of `decide`: a verdict that passes stands for a block only when its flows prove the address."""
    state = {"signal": _signal(), "past_cycles": [], "incident": None, "dry_run": True, "telemetry_gaps": [],
             "corroboration": _verdict(status, src)}
    out = _decide(state)
    assert bool(out["escalate"]) is held
    if held:
        assert out["held_by"] == corroboration.HELD_PENDING
        assert "flows alone" in out["escalation_reason"]
    # The isolation of the same VM, on the same verdict: it names no address.
    assert _decide(state, "isolate_vm")["escalate"] is False


@pytest.mark.parametrize("status,src,ip,ok", [
    ("not_required", "none", PEER, False),
    ("corroborated", "audit", PEER, False),
    ("corroborated", "flow_blobs", "203.0.113.99", False),        # the proof is about another address
    ("corroborated", "flow_blobs", PEER, True),
    ("corroborated", "flow_blobs+audit", PEER, True),
    ("pending", "flow_blobs", PEER, False),
])
def test_passes_asks_a_block_for_its_flows_about_its_address(status, src, ip, ok):
    """`passes`, read by the breaker's replay (constat 5): for an address, its flows, about that address; for the
    isolation, the statuses that pass, as before."""
    v = _verdict(status, src)
    assert corroboration.passes("block_suspicious_ip", v, ip) is ok
    assert corroboration.passes("isolate_vm", v) is (status in corroboration.PASSES)
    assert corroboration.passes("block_suspicious_ip", None, PEER) is False


def test_a_card_folded_says_the_address_held_for_its_flows(request):
    """M331 (ISO9b, #1701, point 2): a detection on `Syslog`, no source — its block held, « no proof »; the same
    rule on `Perf` (its query changed), the same address, the same confidence and severity — held now because an
    address is proven by its flows alone. The card, folded (one card per address), says that reason, the first kept
    in `first_reason`; nothing written either time."""
    from .test_corroboration import _shipped
    syslog = _rule("client-detect", "T1110", _shipped("ssh-brute-force").query)
    [first] = _poll(syslog, [_bf_row()])
    assert corroboration.carried(first)["status"] == "unknown"
    _final, writes = _respond(first)
    [card] = _cards(corroboration.PENDING_TYPE)
    assert writes == [] and "Syslog line" in card["reason"]
    [again] = _poll(_rule("client-detect", "T1110", SAFE_QUERIES["Perf"]), [_bf_row()])
    assert corroboration.carried(again)["status"] == "not_required"
    final, writes = _respond(again)
    assert writes == [] and "flows alone" in final["escalation_reason"]
    [folded] = _cards(corroboration.PENDING_TYPE)
    assert folded["id"] == card["id"] and folded["occurrences"] == 2
    assert folded["corroboration"]["status"] == "not_required"
    assert "An address is proven by its flows alone: 'block_suspicious_ip' held for a human." in folded["reason"]
    assert folded["first_reason"] == card["reason"]
