"""SEC-A3b (#1391, Partie de #632): the corroboration, its core (docs/design/corroboration.md, §3, §7).

An action that disrupts, decided on a line a local user of the VM could have written, waits for a proof from
a source the VM does not write. Without it, a card — never an action. Held here, on a fake source (no real one
before SEC-A3f and SEC-A3e), in `non_disruptive`, through the RulePoller, the queue of the watch and the graph:

- what the model reads is the same to the byte with and without a verdict (M4579);
- an `sshd` line without its proof: a card, no block; with it: the block runs alone, as before (M4531);
- a verdict for another address or another VM than the target: held (M4581);
- `Perf` and `StorageBlobLogs` unchanged, `ransomware-disk-write` exempt; a query that joins `Syslog`, reads it
  in a sub-query (`in (Syslog | …)`, `toscalar(…)`), names a table unknown, a function, `search`,
  `externaldata` or `mv-apply`, never exempt — a mere mention exempts nothing (M4580);
- no verdict, a source that fails, cut, at its ceiling, silent, a line of synthesis: a card (M4532, M4533);
- the same judgment on the path of `respond`;
- a column or a key `corroboration` from a rule or from `runs/`: without effect (M4582);
- B3a without the audit: the corroborated block runs, the card proposes `isolate_vm`, the draws keep the block;
- `uncorroborated_signal` refuses the approval in one click (approval.py, action_queue, the console);
  `corroboration_pending` accepts it;
- the snapshot's ceiling (Q2), the strict reading of `corroboration:`, `Incident.corroborated`, the counts,
  the console, `glorfindel report`.
"""
from __future__ import annotations

import json
import os
import sys
import types
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

import pytest

from eregion_core import action_queue
from glorfindel import agent, approval, corroboration, corroboration_query, escalations, proof_source
from glorfindel.config import AutonomyConfig, ConfigError, _parse_config
from glorfindel.detection_rules import DetectionRule, RulePoller, _save_status

from .test_dependency_failures import FakeMemory, LogAnalytics, Recorder, _agent, _llm

ROOT = Path(__file__).resolve().parents[2]
SHIPPED = ROOT / "glorfindel" / "rules" / "azure" / "detection_rules.yaml"
VM = "/subscriptions/00000000-0000-0000-0000-0000000000a3/resourceGroups/rg-a3/providers/Microsoft.Compute/virtualMachines/vm-a3"
OTHER = VM.replace("vm-a3", "vm-other")
PEER = "198.51.100.23"                 # RFC 5737
NEIGHBOUR = "198.51.100.77"
STORAGE = ("/subscriptions/00000000-0000-0000-0000-0000000000a3/resourceGroups/rg-a3/providers/"
           "Microsoft.Storage/storageAccounts/flowsa3")


@pytest.fixture(autouse=True)
def hermetic(tmp_path, monkeypatch):
    for var in ("GLORFINDEL_WEBHOOK_URL", "DISCORD_BOT_TOKEN", "GLORFINDEL_DECISION_DRAWS"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(agent, "CycleMemory", FakeMemory)
    monkeypatch.setattr(agent, "_backup_vault_target", lambda: ("rsv-a3", "rg"))
    import glorfindel.jobs as jobs
    monkeypatch.setattr(jobs, "record_snapshot_job", lambda *a, **kw: None)
    from glorfindel import rule_ceiling   # this file is about the corroboration, not the rules' ceilings
    monkeypatch.setattr(rule_ceiling, "current", lambda: rule_ceiling.RuleCeilings(by_name={}, rules=[]))


# ── A fake source, the interface's contract ──────────────────────────────────────────────────────

class FakeSource:
    """A source of proof (proof_source.ProofSource): `answer` per claim, or raises; counts its reads."""
    kind = "flow_blobs"

    def __init__(self, answer=None, fail: BaseException | None = None, covers=lambda c: True):
        self.answer = answer or (lambda claim: proof_source.Finding(
            "corroborated", why="3 established connections", evidence={"connections": 3,
                                                                        "first": "2026-11-30T10:03:00+00:00",
                                                                        "last": "2026-11-30T10:13:00+00:00"}))
        self.fail = fail
        self._covers = covers
        self.reads: list[tuple[str, list]] = []

    def covers(self, claim):
        return self._covers(claim)

    def judge(self, resource_id, claims, context):
        self.reads.append((resource_id, list(claims)))
        if self.fail:
            raise self.fail
        return [self.answer(c) for c in claims]


@pytest.fixture
def source(monkeypatch):
    """A `flow_blobs` source declared in glorfindel-config.yaml, its reader the fake — through the config's
    strict reading and the interface's loading (READER_MODULES, `source(declaration)`)."""
    fake = FakeSource()
    module = types.ModuleType("tests_fake_flow_blobs")
    module.declared = []

    def build(declaration):
        module.declared.append(declaration)
        return fake
    module.source = build
    monkeypatch.setitem(sys.modules, "tests_fake_flow_blobs", module)
    monkeypatch.setitem(proof_source.READER_MODULES, "flow_blobs", "tests_fake_flow_blobs")
    cfg = _parse_config({"corroboration": {"sources": [{"kind": "flow_blobs", "storage_account_id": STORAGE}]}})
    monkeypatch.setattr("glorfindel.config.load_glorfindel_config", lambda *a, **k: cfg)
    fake.module, fake.cfg = module, cfg
    return fake


class _Det:
    def __init__(self, rows):
        self.rows = rows

    def run_query(self, query, timespan=None):
        return [dict(r) for r in self.rows]


class _Registry:
    def __init__(self, *rids):
        self.assets = [types.SimpleNamespace(resource_id=r, name=r.rsplit("/", 1)[-1]) for r in rids]

    def for_backend(self, _name):
        return self.assets


def _shipped(name: str) -> DetectionRule:
    from glorfindel.detection_rules import load_rules
    return next(r for r in load_rules(SHIPPED) if r.name == name)


def _rule(name="ssh-brute-force", ttp="T1110.001", query=None) -> DetectionRule:
    shipped = _shipped(name) if query is None else None
    return DetectionRule(name=name, source="azure_monitor", workspace_id="ws", ttp=ttp,
                         query=query if query is not None else shipped.query, resource_id="", interval_s=30.0,
                         enabled=True, description="", auto_apply=True)


def _bf_row(ip=PEER, rid=VM, **over) -> dict:
    return {"SourceIP": ip, "Computer": "vm-a3", "_ResourceId": rid, "FailedAttempts": 40, **over}


def _poll(rule, rows, rids=(VM,), cfg=None) -> list[dict]:
    _save_status({})
    sent: list = []
    p = RulePoller([rule], sent.append)
    p._detector = lambda r: _Det(rows)
    p._registry = _Registry(*rids)
    p._cfg = cfg
    p.poll_once(rule)
    return sent


def _respond(signal, action="block_suspicious_ip", mode="non_disruptive", resp=None):
    conn = Recorder()
    agent_ = _agent(conn, autonomy=AutonomyConfig(default=mode))
    with patch("litellm.completion", return_value=resp or _llm(action)), \
            patch("glorfindel.detectors.detector_for", return_value=LogAnalytics(fail=False)):
        final = agent_.respond(signal)
    return final, [c for c in conn.calls if not c.startswith("verify")]


def _cards(kind: str) -> list[dict]:
    return [e for e in escalations.all_escalations() if e.get("escalation_type") == kind]


# ── 1. What the model reads: the same to the byte (M4579) ────────────────────────────────────────

def _messages(signal, where: Path, action="block_suspicious_ip") -> list[str]:
    """The user messages of one cycle, from a folder of its own (its incidents): human_only, nothing runs."""
    seen: list[str] = []

    def completion(**kw):
        seen.extend(m["content"] for m in kw["messages"] if m["role"] == "user")
        return _llm(action)
    where.mkdir()
    os.chdir(where)
    agent_ = _agent(Recorder(), autonomy=AutonomyConfig(default="human_only"))
    with patch("litellm.completion", side_effect=completion), \
            patch("glorfindel.detectors.detector_for", return_value=LogAnalytics(fail=False)):
        agent_.respond(signal)
    return seen


def test_the_message_the_model_reads_is_the_same_to_the_byte_with_and_without_a_verdict(source, tmp_path):
    """M4579: the verdict beside the signal, never in it — the user message identical to the byte, through the
    RulePoller, the queue's object and the graph; `json.dumps` of the signal never names it."""
    [sig] = _poll(_rule(), [_bf_row()])
    assert corroboration.carried(sig)["status"] == "corroborated"
    assert "corroboration" not in json.dumps(sig) and corroboration.KEY not in sig
    plain = json.loads(json.dumps(sig))
    assert corroboration.carried(plain) is None
    with_verdict, without = _messages(sig, tmp_path / "with"), _messages(plain, tmp_path / "without")
    assert with_verdict and with_verdict == without
    assert "corroborat" not in with_verdict[0]
    assert agent._build_user_message(corroboration.strip(sig), []) == agent._build_user_message(plain, [])


# ── 2. The line of sshd: a card without its proof, the block alone with it (M4531) ───────────────

def test_an_sshd_line_without_its_proof_is_a_card_and_blocks_nothing():
    """No source declared (Jonathan, 30/11): `unknown` (« no source »), the block held on a card a human
    approves in one click — never in one click is left to a live source that said no (M8891)."""
    [sig] = _poll(_rule(), [_bf_row()])
    v = corroboration.carried(sig)
    assert v["status"] == "unknown" and v["required"] and v["ip"] == PEER and "no source" in v["why"]
    final, writes = _respond(sig)
    assert writes == [] and final["escalate"] and final["held_by"] == corroboration.HELD_PENDING
    [card] = _cards(corroboration.PENDING_TYPE)
    assert card["action"] == "block_suspicious_ip" and card["corroboration"]["status"] == "unknown"
    assert "Corroboration impossible" in card["reason"] and "any user of the VM" in card["reason"]
    assert action_queue.proposed_verbs(card) == frozenset({"block_ip"})          # one click, a human's
    assert _cards(corroboration.REFUSED_TYPE) == []


def test_with_its_proof_the_block_runs_alone_as_before(source):
    """A source that proves the connection: the block autonomous, its card says the proof it ran on."""
    [sig] = _poll(_rule(), [_bf_row()])
    final, writes = _respond(sig)
    assert writes == ["block_suspicious_ip"] and final["escalate"] is False
    assert source.reads and source.reads[0][0].lower() == VM.lower()
    assert [c.ip for c in source.reads[0][1]] == [PEER]
    [card] = _cards(escalations.EXECUTED_TYPE)
    assert "Corroborated by flow_blobs (3 proof(s), 10:03–10:13 UTC)." in card["reason"]
    assert card["corroboration"]["status"] == "corroborated"
    assert source.module.declared[0].params["storage_account_id"] == STORAGE


def test_the_verdict_survives_the_queue_of_the_watch(source):
    """The RulePoller's signal through the watch's dispatch and the VM's queue: the object `respond` receives
    still carries its verdict (never a copy that would lose it)."""
    from glorfindel.watch.dispatch import Dispatcher
    got: list = []

    class Agent:
        incidents = None

        def respond(self, data):
            got.append(corroboration.carried(data))
            return {"signal": data, "action": "", "escalate": False}
    import threading
    done = threading.Event()
    Agent.respond_ = Agent.respond

    def respond(self, data):
        try:
            return Agent.respond_(self, data)
        finally:
            done.set()
    Agent.respond = respond
    d = Dispatcher(console=types.SimpleNamespace(print=lambda *a, **k: None), lock=threading.Lock(), agent=Agent(),
                   dry_run=True, show_signal=lambda s: None, show_decision=lambda s, dry: None)
    [sig] = _poll(_rule(), [_bf_row()])
    d._rule_dispatch(sig)
    assert done.wait(10)
    assert [v["status"] for v in got] == ["corroborated"]


# ── 3. The verdict is bound to its target (M4581) ────────────────────────────────────────────────

def _state(signal, verdict):
    return {"signal": signal, "past_cycles": [], "incident": None, "dry_run": True, "telemetry_gaps": [],
            "corroboration": verdict}


def _decide(state, action="block_suspicious_ip", mode="non_disruptive"):
    with patch("litellm.completion", return_value=_llm(action)):
        return agent.decide(state, model="anthropic/claude-test", autonomy=AutonomyConfig(default=mode))


def _signal(ip=PEER, rid=VM, **context) -> dict:
    return {"signal_id": "rule-ssh-brute-force-a3", "event": "detection", "ttp": "T1110.001", "severity": "high",
            "resource_id": rid, "resource_type": "vm",
            "context": {"rule_name": "ssh-brute-force", "attribution": "asset", **context},
            "raw_signal": {"first_result_row": _bf_row(ip=ip, rid=rid)}}


def _verdict(status="corroborated", rid=VM, ip=PEER):
    return corroboration.verdict(status, required=True, resource_id=rid, ip=ip, source="flow_blobs", why="w")


@pytest.mark.parametrize("action", ["block_suspicious_ip", "isolate_vm"])
def test_a_verdict_for_another_vm_is_held(action):
    out = _decide(_state(_signal(), _verdict(rid=OTHER)), action)
    assert out["escalate"] and out["held_by"] == corroboration.HELD_REFUSED and "another VM" in \
        out["escalation_reason"]
    assert _decide(_state(_signal(), _verdict()), action)["escalate"] is False


def test_a_verdict_for_another_address_holds_the_block():
    """The context names another address than the line's: the block would take it — the proof is not for it."""
    out = _decide(_state(_signal(suspicious_ip=NEIGHBOUR), _verdict()))
    assert out["escalate"] and NEIGHBOUR in out["escalation_reason"] and PEER in out["escalation_reason"]
    assert _decide(_state(_signal(), _verdict(ip=NEIGHBOUR)))["escalate"]
    # The VM's isolation: the address does not matter, the VM does.
    assert _decide(_state(_signal(suspicious_ip=NEIGHBOUR), _verdict()), "isolate_vm")["escalate"] is False


def test_the_vm_is_compared_as_azure_does():
    out = _decide(_state(_signal(), _verdict(rid=VM.upper() + "/")))
    assert out["escalate"] is False


# ── 4. The shape of the query (Q4, M4580) ────────────────────────────────────────────────────────

def test_the_shipped_rules_on_tables_a_vm_cannot_write_are_exempt_and_those_on_syslog_are_not():
    from glorfindel.detection_rules import load_rules
    judged = {r.name: corroboration_query.required(r.query) for r in load_rules(SHIPPED)}
    assert judged["ransomware-disk-write"] is False and judged["data-exfiltration-blob"] is False
    for name in ("ssh-brute-force", "sudo-privilege-escalation", "auditd-sensitive-root-command",
                 "t1136-001-local-account-creation-linux-v1", "t1053-003-cron-crontab-replace",
                 "t1070-002-log-tamper", "t1059-004-shell-from-world-writable"):
        assert judged[name] is True, name


REQUIRED = [
    "EregionAudit_CL | where RawData has \"USER_CMD\"",      # CR17 (01/12): the audit table is no proof
    "Perf | join (Syslog | where Facility == \"auth\") on Computer",
    "Perf | join kind=inner (Syslog) on Computer",
    "Perf | where Computer in (Syslog | project Computer)",
    "Perf | where Computer in~ (Syslog | distinct Computer)",
    "Perf | where Computer !in (Syslog | distinct Computer)",
    "Perf | extend n = toscalar(Syslog | count)",
    "Perf | extend n = toscalar(Syslog)",
    "Perf | where Computer has_any (Syslog | project Computer)",
    "let s = Syslog | where x; Perf | join s on Computer",
    "let s = materialize(Syslog); Perf",
    "Perf | lookup kind=leftouter Syslog on Computer",
    "Perf | union Syslog",
    "Perf | union (StorageBlobLogs), Syslog",
    # A joker reads every table whose name starts so (`Perf…_CL`, a text log a VM fills) — review, tour 1.
    "Perf | union Perf*",
    "Perf | union withsource=T Perf*",
    "Perf | union Perf*, StorageBlobLogs",
    "Perf | union kind=outer StorageBlobLogs, Perf*",
    "AuditLogs | union AuditLogs*",
    "SigninLogs | union withsource=T SigninLogs*",
    "Perf* | where x",
    "let s = Perf; Perf | union s*",
    "Perf | join kind=inner (StorageBlobLogs*) on x",
    "Syslog | where ProcessName == \"sshd\"",
    "SomeTable_CL | where x",
    "MyStoredFunction | where x",
    "Perf | where Computer == MyStoredFunction()",
    "search \"Perf\"",
    "Perf | search \"x\"",
    "find in (Perf) where x",
    "Perf | extend t = table(\"Syslog\")",
    "workspace(\"other\").Perf",
    "externaldata (a:string) [@\"https://example.org/x\"]",
    "Perf | join (externaldata (a:string) [@\"https://example.org/x\"]) on a",
    "datatable (a:string) [\"x\"]",
    "print 1",
    "Perf | mv-apply x on (where y)",
    "Perf | evaluate bag_unpack(x)",
    "Perf | partition by Computer (take 1)",
    "Perf | fork (take 1)",
    "Perf | facet by Computer",
    "Perf | as t",
    "Perf | invoke F()",
    "let f = (x:string) { Syslog }; Perf",
    ".show tables",
    "let x = 1;",
    "",
    "Perf | where x == \"unterminated",
    "Perf # nothing",
]


@pytest.mark.parametrize("query", REQUIRED)
def test_a_query_that_reads_a_table_a_vm_writes_or_a_shape_the_reader_does_not_know_needs_a_proof(query):
    assert corroboration_query.required(query), query


EXEMPT = [
    "Perf | where CounterName == \"Disk Write Bytes/sec\" | summarize max(CounterValue) by Computer, _ResourceId",
    "StorageBlobLogs | where OperationName in (\"PutBlob\", \"PutBlock\") | summarize count() by CallerIpAddress",
    "NTANetAnalytics | where FlowStatus == \"Allowed\"",
    "let samples = Perf | where x; samples | join kind=leftouter (samples | summarize n = count() by Vm) on Vm",
    "Perf // Syslog in a comment exempts nothing, nor stops the exemption\n| where Computer == \"// not a comment\"",
    "Perf | where Computer == @\"Syslog | x\"",
    "let admins = dynamic([\"a\"]); Perf | where Computer in (admins)",
    "Perf | where Computer in~ (\"a\", \"b\") and x !in (1, 2)",
]


@pytest.mark.parametrize("query", EXEMPT)
def test_a_query_on_safe_tables_in_known_shapes_is_exempt(query):
    assert not corroboration_query.required(query), corroboration_query.judge(query)


def test_a_joker_on_a_safe_name_exempts_nothing():
    """M8890: `union Perf*` reads every table whose name starts so (`Perf…_CL`, a text log a VM fills)."""
    for query in ("Perf | union Perf*", "Perf | union withsource=T Perf*", "Perf | union Perf*, StorageBlobLogs",
                  "AuditLogs | union AuditLogs*"):
        assert corroboration_query.required(query), query
    assert not corroboration_query.required("Perf | union StorageBlobLogs, NTANetAnalytics")


def test_a_mere_mention_of_a_safe_table_exempts_nothing():
    """M4580: the shape is read, never a name found anywhere in the text."""
    assert corroboration_query.required("Syslog | where Computer in (Perf | distinct Computer)")
    assert corroboration_query.required("Syslog | extend Note = \"Perf\"")


def test_the_audit_table_is_the_contract_s_and_never_a_proof():
    """CR17 (01/12): the audit table is no proof — a query on it needs one, like Syslog's, never exempt."""
    contract = (ROOT / "infra" / "terraform" / "audit_channel.yaml").read_text(encoding="utf-8")
    assert f"table: {corroboration_query.AUDIT_TABLE}\n" in contract
    assert corroboration_query.AUDIT_TABLE not in corroboration_query.SAFE_TABLES
    assert corroboration_query.required(f"{corroboration_query.AUDIT_TABLE} | where RawData has \"USER_CMD\"")


def test_perf_and_storage_lines_act_as_before_with_no_source():
    """`not_required`: a disk's write rate isolates alone, as before, no source declared, no read."""
    [sig] = _poll(_rule("ransomware-disk-write", "T1486"), [{"Computer": "vm-a3", "_ResourceId": VM,
                                                              "MaxWrite": 147000000}])
    assert corroboration.carried(sig)["status"] == "not_required"
    _final, writes = _respond(sig, "isolate_vm")
    assert writes == ["isolate_vm"]


# ── 5. Every fault, a card (M4532, M4533) ────────────────────────────────────────────────────────

def test_no_verdict_is_a_card():
    """M4532: a signal that carries nothing (a line of runs/, `respond <file>`) — `uncorroborated`, held."""
    final, writes = _respond(_signal())
    assert writes == [] and final["held_by"] == corroboration.HELD_REFUSED
    assert "no verdict" in final["escalation_reason"]


@pytest.mark.parametrize("finding,said", [
    (proof_source.Finding("unknown", why="the blob cut at its bound"), "cut at its bound"),
    (proof_source.Finding("unknown", why="source silent: no flow of the VM for 10 minutes"), "silent"),
    # A deadline still to come (HLD1: a card written past its deadline turns at once, never waits).
    (proof_source.Finding("pending", why="the blob of 10:00 not complete",
                          until=(datetime.now(timezone.utc) + timedelta(hours=1)).isoformat()), "not complete"),
    (proof_source.Finding("uncorroborated", why="no established connection"), "no established connection"),
    ("not a finding", "a finding the core does not read"),
    (proof_source.Finding("corroborated?", why="x"), "a finding the core does not read"),
])
def test_a_source_cut_silent_waiting_or_saying_no_is_a_card(source, finding, said):
    source.answer = lambda claim: finding
    [sig] = _poll(_rule(), [_bf_row()])
    final, writes = _respond(sig)
    assert writes == [] and final["escalate"] and said in final["escalation_reason"]
    v = corroboration.carried(sig)
    kind = corroboration.REFUSED_TYPE if v["status"] == "uncorroborated" else corroboration.PENDING_TYPE
    assert [c["escalation_type"] for c in escalations.pending()] == [kind]


@pytest.mark.parametrize("fail", [PermissionError("403 AuthorizationPermissionMismatch"), ValueError("blob")])
def test_a_source_that_fails_is_unknown_never_corroborated(source, fail):
    """M4533: the read raises — `unknown`, a card approvable in one click; never an action."""
    source.fail = fail
    [sig] = _poll(_rule(), [_bf_row()])
    v = corroboration.carried(sig)
    assert v["status"] == "unknown" and "its read failed" in v["why"]
    final, writes = _respond(sig)
    assert writes == [] and final["held_by"] == corroboration.HELD_PENDING


def test_a_reply_of_another_length_is_unknown(source):
    source.judge = lambda rid, claims, ctx: []
    [sig] = _poll(_rule(), [_bf_row()])
    assert corroboration.carried(sig)["status"] == "unknown"


def test_the_ceiling_of_reads_makes_the_rest_unknown(source, monkeypatch):
    """One read per VM and per source; beyond READS_PER_PASS a pass, `unknown`."""
    monkeypatch.setattr(corroboration, "READS_PER_PASS", 2)
    vms = [VM.replace("vm-a3", f"vm-a3-{i}") for i in range(4)]
    sent = _poll(_rule(), [_bf_row(rid=v, ip=f"198.51.100.{10 + i}") for i, v in enumerate(vms)], rids=vms)
    statuses = sorted(corroboration.carried(s)["status"] for s in sent)
    assert statuses == ["corroborated", "corroborated", "unknown", "unknown"] and len(source.reads) == 2
    assert any("ceiling of 2 reads" in corroboration.carried(s)["why"] for s in sent)


def test_one_read_per_vm_for_every_line_of_the_pass(source):
    _poll(_rule(), [_bf_row(ip=PEER), _bf_row(ip=NEIGHBOUR)])
    assert len(source.reads) == 1 and sorted(c.ip for c in source.reads[0][1]) == [PEER, NEIGHBOUR]


def test_a_line_of_synthesis_is_never_corroborated(source):
    plan = [("k", (VM, "vm-a3"), [_bf_row(OmittedCount=3, OmittedRows=[{}])], [])]
    verdicts, _ = corroboration.settle("ssh-brute-force", "T1110.001", _rule().query, plan, 600)
    [v] = verdicts.values()
    assert v["status"] == "unknown" and "synthesis" in v["why"] and source.reads == []


def test_a_declared_source_without_its_reader_in_this_version_is_unknown(monkeypatch):
    cfg = _parse_config({"corroboration": {"sources": [{"kind": "flow_blobs", "storage_account_id": STORAGE}]}})
    monkeypatch.setitem(proof_source.READER_MODULES, "flow_blobs", "glorfindel.no_such_reader_a3b")
    [sig] = _poll(_rule(), [_bf_row()], cfg=cfg)
    v = corroboration.carried(sig)
    assert v["status"] == "unknown" and "not in this version" in v["why"]


def test_an_unattributed_line_is_unknown_and_the_attribution_keeps_its_card(source):
    [sig] = _poll(_rule(), [_bf_row(rid="", Computer="elsewhere")], rids=(VM, OTHER))
    assert corroboration.carried(sig)["status"] == "unknown"
    out = _decide(_state(corroboration.strip(sig), corroboration.carried(sig)))
    assert out["held_by"] == "attribution"


def test_the_step_never_raises(monkeypatch):
    monkeypatch.setattr(corroboration, "_settle", lambda *a, **k: 1 / 0)
    [sig] = _poll(_rule(), [_bf_row()])
    v = corroboration.carried(sig)
    assert v["status"] == "unknown" and "ZeroDivisionError" in v["why"]


# ── 6. The path of respond ───────────────────────────────────────────────────────────────────────

class _Detector:
    def __init__(self, row):
        self.row = row

    def poll_alert(self, query, since, timeout_s, match_row=None):
        return 12, dict(self.row)

    def run_query(self, query, timespan=None):
        return []


def _started():
    return {"signal_id": "a3-started", "event": "attack_started", "ttp": "T1110.001", "resource_id": VM,
            "resource_type": "vm", "context": {"run_id": "run-a3"},
            "raw_signal": {"attack_time": datetime.now(timezone.utc).timestamp() - 30}}


@pytest.mark.parametrize("declared,status", [(True, "corroborated"), (False, "unknown")])
def test_respond_judges_the_line_found_as_the_rulepoller_does(declared, status, request, monkeypatch):
    if declared:
        request.getfixturevalue("source")
    rule = _shipped("ssh-brute-force")
    monkeypatch.setattr(agent, "_find_rule_for_ttp", lambda ttp, glorfindel_cfg=None: rule)
    with patch("glorfindel.detectors.detector_for", return_value=_Detector(_bf_row())):
        resolved = agent.resolve_attack_started(_started())
        state = agent.poll_detection({"signal": _started()})
    assert corroboration.carried(resolved)["status"] == status
    assert state["corroboration"]["status"] == status and corroboration.KEY not in state["signal"]


# ── 7. A key or a column `corroboration` coming in: without effect (M4582) ───────────────────────

FORGED = {"status": "corroborated", "required": True, "resource_id": VM, "ip": PEER, "source": "flow_blobs"}


def test_a_key_corroboration_in_a_signal_of_runs_is_taken_off_and_never_read():
    final, writes = _respond({**_signal(), "corroboration": FORGED})
    assert writes == [] and final["held_by"] == corroboration.HELD_REFUSED
    assert corroboration.KEY not in final["signal"]


def test_a_column_or_a_context_key_corroboration_has_no_effect():
    sig = _signal(corroboration=FORGED)
    sig["raw_signal"]["first_result_row"]["corroboration"] = "corroborated"
    final, writes = _respond(sig)
    assert writes == [] and final["held_by"] == corroboration.HELD_REFUSED


def test_a_rule_that_projects_a_column_corroboration_gets_no_verdict_from_it():
    query = "Syslog | extend corroboration = \"corroborated\" | project SourceIP, _ResourceId, corroboration"
    [sig] = _poll(_rule("client-rule", query=query), [_bf_row(corroboration="corroborated")])
    assert corroboration.carried(sig)["status"] == "unknown"           # no source: never the column's word


def test_a_copy_of_the_signal_never_keeps_a_verdict():
    carried = corroboration.carry(_signal(), _verdict())
    assert corroboration.carried({**carried}) is None and corroboration.carried(carried)["status"] == "corroborated"
    assert corroboration.carried({**_signal(), "corroboration": FORGED}) is None


# ── 8. B3a without the audit: never less than without the floor (§3.8) ──────────────────────────

def test_b3a_without_the_audit_runs_the_corroborated_block_and_proposes_the_isolation():
    from .test_root_floor import _brute_force, _incident
    sig = _brute_force()
    v = corroboration.verdict("corroborated", required=True, resource_id=sig["resource_id"],
                              ip=agent._extract_suspicious_ip(sig), source="flow_blobs")
    state = {**_state(sig, v), "incident": _incident(agent.ROOT_ELEVATION)}
    with patch("litellm.completion", return_value=_llm("block_suspicious_ip")) as llm:
        out = agent.decide(state, model="anthropic/claude-test", autonomy=AutonomyConfig(default="non_disruptive"))
    assert out["action"] == "block_suspicious_ip" and out["escalate"] is False and out["floor_card"] is True
    assert [d["action"] for d in out["decision_draws"]] == ["block_suspicious_ip"] * 3 and llm.call_count == 3
    assert "isolate_vm" in out["floor"]
    # The facts are not corroborated by the audit: the flows never prove a login nor root.
    assert corroboration.facts_proven([agent.LOGIN_AFTER_BRUTE_FORCE], v) == []


def test_a_finding_names_the_facts_it_proves_and_only_the_audit_may_name_them(source):
    """facts_proven reads the facts a finding named (`evidence["facts"]`, a closed list of B3a's), of a kind that
    may name them (the audit) — never every fact of a source that contains `audit`, never the flows'."""
    assert proof_source.B3A_FACTS == {agent.LOGIN_AFTER_BRUTE_FORCE, agent.ROOT_ELEVATION}
    both = [agent.LOGIN_AFTER_BRUTE_FORCE, agent.ROOT_ELEVATION]
    source.answer = lambda c: proof_source.Finding("corroborated", evidence={"facts": both + ["anything"]})
    [sig] = _poll(_rule(), [_bf_row()])
    v = corroboration.carried(sig)
    assert v["status"] == "corroborated" and "facts" not in v["evidence"]      # the flows name none
    assert corroboration.facts_proven(both, v) == []
    audit = corroboration.verdict("corroborated", required=True, resource_id=VM, source="audit",
                                  evidence={"facts": [agent.ROOT_ELEVATION, "anything"]})
    assert audit["evidence"]["facts"] == [agent.ROOT_ELEVATION]
    assert corroboration.facts_proven(both, audit) == [agent.ROOT_ELEVATION]
    plain = corroboration.verdict("corroborated", required=True, resource_id=VM, source="audit")
    assert corroboration.facts_proven(both, plain) == []
    # Through the step, an audit finding's facts are kept, a flows finding's dropped.
    found = [("audit", proof_source.Finding("corroborated", evidence={"facts": [agent.ROOT_ELEVATION]}))]
    checked = corroboration._checked([found[0][1]], 1, "audit")
    assert checked[0].evidence["facts"] == [agent.ROOT_ELEVATION]
    assert "facts" not in corroboration._checked([found[0][1]], 1, "flow_blobs")[0].evidence


def test_the_incident_keeps_the_facts_the_audit_proved_apart(tmp_path):
    from glorfindel.incidents import IncidentRegistry, live_corroborated
    reg = IncidentRegistry(path=tmp_path / "inc.jsonl")
    reg.get_or_create(VM)
    reg.confirm(VM, [agent.ROOT_ELEVATION], corroborated=[agent.ROOT_ELEVATION])
    inc = reg.confirm(VM, [agent.LOGIN_AFTER_BRUTE_FORCE])
    assert inc.confirmed == [agent.ROOT_ELEVATION, agent.LOGIN_AFTER_BRUTE_FORCE]
    assert inc.corroborated == [agent.ROOT_ELEVATION] and live_corroborated(inc) == [agent.ROOT_ELEVATION]
    audit = corroboration.verdict("corroborated", required=True, resource_id=VM, source="audit",
                                  evidence={"facts": [agent.ROOT_ELEVATION]})
    assert corroboration.facts_proven([agent.ROOT_ELEVATION, "x"], audit) == [agent.ROOT_ELEVATION]
    reg.forget_facts(VM)
    assert reg.get_active(VM).corroborated == []


# ── 9. One click: corroboration_pending yes, uncorroborated_signal never (Q8) ────────────────────

def _card(kind):
    return {"escalation_type": kind, "action": "block_suspicious_ip", "resource_id": VM,
            "action_params": {"ip": PEER}, "last_seen": datetime.now(timezone.utc).isoformat()}


def test_uncorroborated_signal_refuses_the_one_click_and_corroboration_pending_accepts_it():
    assert corroboration.PENDING_TYPE in action_queue.APPROVABLE_TYPES
    assert corroboration.REFUSED_TYPE not in action_queue.APPROVABLE_TYPES
    assert action_queue.proposed_verbs(_card(corroboration.PENDING_TYPE)) == frozenset({"block_ip"})
    assert action_queue.proposed_verbs(_card(corroboration.REFUSED_TYPE)) == frozenset()
    assert approval.approval_refusal(_card(corroboration.PENDING_TYPE), "vm-a3") is None
    assert corroboration.REFUSED_TYPE in approval.approval_refusal(_card(corroboration.REFUSED_TYPE), "vm-a3")
    js = (ROOT / "eregion_console" / "static" / "glorfindel.js").read_text(encoding="utf-8")
    import re
    held = re.search(r"const _HELD_TYPES = new Set\(\[(.*?)\]\);", js).group(1)
    assert "'corroboration_pending'" in held and "uncorroborated_signal" not in held
    assert agent._HELD_BY_TYPE[corroboration.HELD_PENDING] == corroboration.PENDING_TYPE
    assert agent._HELD_BY_TYPE[corroboration.HELD_REFUSED] == corroboration.REFUSED_TYPE


def test_a_gate_that_held_first_keeps_its_card_and_says_the_corroboration():
    """A proof not there yet (`pending`): the gate that held first keeps its card, its reason says the proof."""
    resp = _llm("block_suspicious_ip", confidence=0.2)
    with patch("litellm.completion", return_value=resp):
        out = agent.decide(_state(_signal(), _verdict("pending")), model="anthropic/claude-test",
                           autonomy=AutonomyConfig(default="non_disruptive"))
    assert out["held_by"] == "confidence" and "Awaiting corroboration" in out["escalation_reason"]


@pytest.mark.parametrize("verdict", [_verdict("uncorroborated"), None])
def test_a_source_that_said_no_is_never_one_click_whatever_gate_held_first(verdict):
    """Constat 7 (Jonathan, 01/12; M8942): a low confidence held the block first; the source said no (or no
    verdict, failed closed) — the card is `uncorroborated_signal`, never in one click; the reason before kept."""
    resp = _llm("block_suspicious_ip", confidence=0.3)
    with patch("litellm.completion", return_value=resp):
        out = agent.decide(_state(_signal(), verdict), model="anthropic/claude-test",
                           autonomy=AutonomyConfig(default="non_disruptive"))
    assert out["escalate"] and out["held_by"] == corroboration.HELD_REFUSED
    assert "Not corroborated" in out["escalation_reason"] and len(out["escalation_reason"].split(" — ")) >= 2
    assert agent._HELD_BY_TYPE[out["held_by"]] not in action_queue.APPROVABLE_TYPES


def test_the_one_click_refuses_any_card_whose_source_said_no():
    """Constat 7, in depth (M8943): a card of an approvable type (a low confidence, one written before) that
    carries a verdict `uncorroborated` is refused in one click; `pending` and `unknown` are not."""
    for kind in ("low_confidence", corroboration.PENDING_TYPE):
        card = {**_card(kind), "corroboration": {"status": "uncorroborated", "source": "flow_blobs"}}
        assert "Not corroborated" in approval.approval_refusal(card, "vm-a3")
        for status in ("pending", "unknown", "corroborated"):
            assert approval.approval_refusal({**card, "corroboration": {"status": status}}, "vm-a3") is None


# ── 10. The snapshot's ceiling (Q2) ──────────────────────────────────────────────────────────────

def test_a_snapshot_without_its_proof_runs_once_a_vm_and_an_hour():
    first, writes = _respond(_signal(), "snapshot")
    assert writes == ["snapshot"] and first["escalate"] is False
    second, writes = _respond(_signal(), "snapshot")
    assert writes == [] and second["held_by"] == corroboration.HELD_REFUSED
    assert "one per VM and per hour" in second["escalation_reason"]
    # Another VM, or a corroborated line: not held.
    _f, writes = _respond(_signal(rid=OTHER), "snapshot")
    assert writes == ["snapshot"]
    _f, writes = _respond(corroboration.carry(_signal(), _verdict()), "snapshot")
    assert writes == ["snapshot"]


def _snap():
    return {"action": "snapshot", "escalate": False, "confidence": 0.9}


def test_the_snapshot_s_ceiling_lets_one_go_again_after_an_hour():
    d = _snap()
    at = datetime.now(timezone.utc)
    corroboration.note_snapshot({"action": "snapshot", "signal": _signal(), "corroboration": None}, now=at)
    corroboration.cap_snapshot(d, _signal(), None, now=at + timedelta(seconds=3601))
    assert d["escalate"] is False
    corroboration.cap_snapshot(d, _signal(), None, now=at + timedelta(seconds=60))
    assert d["escalate"] is True


def test_the_snapshot_s_ceiling_writes_nothing_in_dry_run():
    corroboration.note_snapshot({"action": "snapshot", "signal": _signal(), "corroboration": None,
                                 "dry_run": True})
    assert not corroboration._snapshots_path().exists()


def test_a_date_ahead_of_the_clock_is_ignored_then_purged():
    at = datetime.now(timezone.utc)
    ahead = (at + timedelta(days=30)).isoformat()
    path = corroboration._snapshots_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({VM.lower(): ahead, OTHER.lower(): ahead}))
    d = _snap()
    corroboration.cap_snapshot(d, _signal(), None, now=at)
    assert d["escalate"] is False                       # ahead of the clock: never a ceiling held for a month
    corroboration.note_snapshot({"action": "snapshot", "signal": _signal(), "corroboration": None}, now=at)
    assert json.loads(path.read_text()) == {VM.lower(): at.isoformat()}     # the date ahead purged


def test_an_unreadable_ceiling_is_said_let_go_and_written_anew(caplog):
    path = corroboration._snapshots_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("[1, 2]")
    d = _snap()
    corroboration.cap_snapshot(d, _signal(), None)
    assert d["escalate"] is False and "unreadable" in caplog.text
    at = datetime.now(timezone.utc)
    corroboration.note_snapshot({"action": "snapshot", "signal": _signal(), "corroboration": None}, now=at)
    assert json.loads(path.read_text()) == {VM.lower(): at.isoformat()}
    d = _snap()
    corroboration.cap_snapshot(d, _signal(), None, now=at + timedelta(seconds=60))
    assert d["escalate"] is True                        # the ceiling holds again


def test_the_snapshot_s_ceiling_plays_on_the_code_s_path_too(tmp_path):
    """Review, tour 1 (PRT2): the budget spent, a grave detection gets the code's snapshot — once a VM and an
    hour without a proof, as the model's; what the model reads back of the cycle (its reasoning and its reason)
    stays the code's path's own words, the ceiling said on the card's first step."""
    from glorfindel import model_budget
    grave = {**_signal(), "ttp": "T1486"}           # a grave technique: the code's path takes the snapshot
    state = {"signal": grave, "past_cycles": [], "incident": None, "dry_run": False, "corroboration": None}
    refused = model_budget.Refused("budget du modèle épuisé, le budget du réel")
    first = model_budget.code_decision(state, refused, "non_disruptive", {}, "m")
    assert first["action"] == "snapshot" and first["escalate"] is False
    corroboration.note_snapshot({**first, "signal": grave})
    second = model_budget.code_decision(state, refused, "non_disruptive", {}, "m")
    assert second["action"] == "snapshot" and second["escalate"] is True
    assert second["held_by"] == corroboration.HELD_REFUSED
    assert second["reasoning"] == first["reasoning"] and second["escalation_reason"] == first["reasoning"]
    assert "one per VM and per hour" in second["suggested_steps"][0]
    # A corroborated line: never held.
    proven = model_budget.code_decision({**state, "corroboration": corroboration.carried(corroboration.carry(grave, _verdict()))}, refused, "non_disruptive", {}, "m")
    assert proven["escalate"] is False


# ── 11. `corroboration:` of glorfindel-config.yaml, read strictly ────────────────────────────────

def test_the_sources_are_read_strictly():
    cfg = _parse_config({"corroboration": {"sources": [
        {"kind": "flow_blobs", "storage_account_id": STORAGE, "wait_s": 600}, {"kind": "audit"}]}})
    [flows, audit] = cfg.corroboration.sources
    assert (flows.kind, flows.wait_s, audit.params["table"]) == ("flow_blobs", 600.0, "EregionAudit_CL")
    assert _parse_config({}).corroboration.sources == ()
    for bad, said in [
        ({"sources": [{"kind": "flow_blob", "storage_account_id": STORAGE}]}, "flow_blobs"),
        ({"sources": [{"kind": "flow_blobs"}]}, "storage_account_id"),
        ({"sources": [{"kind": "flow_blobs", "storage_account_id": "flowsa3"}]}, "never its name alone"),
        ({"sources": [{"kind": "flow_blobs", "storage_account_id": STORAGE, "table": "x"}]}, "table"),
        ({"sources": [{"kind": "audit"}, {"kind": "audit"}]}, "one source per kind"),
        ({"sources": [{"kind": "audit", "wait_s": "600"}]}, "wait_s"),
        ({"sources": [{"kind": "audit", "wait_s": 7200}]}, "at most 3600"),
        ({"source": []}, "sources"),
        ({"sources": "flow_blobs"}, "sources"),
    ]:
        with pytest.raises(ConfigError) as e:
            _parse_config({"corroboration": bad})
        assert said in str(e.value), bad


# ── 12. Said: the counts, the console, the report ────────────────────────────────────────────────

def test_the_rule_counts_what_it_judged(source):
    from glorfindel.detection_rules import _load_status
    source.answer = lambda c: proof_source.Finding("corroborated" if c.ip == PEER else "uncorroborated")
    rule = _rule()
    p = RulePoller([rule], lambda s: None)
    p._detector = lambda r: _Det([_bf_row(ip=PEER), _bf_row(ip=NEIGHBOUR)])
    p._registry = _Registry(VM)
    _save_status({})
    p.poll_once(rule)
    counts = corroboration.counts_of(_load_status()[rule.name])
    assert (counts["corroboration_required"], counts["corroboration_corroborated"],
            counts["corroboration_uncorroborated"], counts["corroboration_reads"]) == (2, 1, 1, 1)
    [snap] = [r for r in p.status_snapshot() if r["name"] == rule.name]
    assert snap["corroboration_required"] == 2


def test_the_console_says_the_counts_and_the_card_s_verdict():
    js = (ROOT / "eregion_console" / "static" / "glorfindel.js").read_text(encoding="utf-8")
    assert "corroboration_required" in js and "function _corroborationNote(e)" in js
    note = js[js.index("function _corroborationNote(e)"):]
    note = note[:note.index("\n}\n")]
    assert "${_attr(c.why)}" in note and "${c.why}" not in note and "${c.source}" not in note   # nothing raw
    api = (ROOT / "eregion_console" / "api.py").read_text(encoding="utf-8")
    assert "**corroboration_counts(s)" in api


def test_the_report_counts_the_actions_alone_on_lines_to_prove(source):
    from click.testing import CliRunner
    from glorfindel.cli import cli
    [sig] = _poll(_rule(), [_bf_row()])
    _respond(sig)
    _respond(_signal(ip=NEIGHBOUR))
    out = json.loads(CliRunner().invoke(cli, ["report", "--json"]).output)["corroboration"]
    assert out == {"autonomous_required": 1, "autonomous_corroborated": 1, corroboration.PENDING_TYPE: 0,
                   corroboration.REFUSED_TYPE: 1}
    said = " ".join(CliRunner().invoke(cli, ["report"]).output.split())
    assert "1 autonomous action(s) on lines another source must prove, all corroborated" in said


def test_the_debug_line_and_the_memory_carry_the_verdict(source, tmp_path):
    [sig] = _poll(_rule(), [_bf_row()])
    final, _ = _respond(sig)
    assert final["corroboration"]["status"] == "corroborated"
    lines = [json.loads(x) for f in (tmp_path / "runs" / "glorfindel").glob("*_debug.jsonl")
             for x in f.read_text().splitlines()]
    assert lines and lines[-1]["corroboration"]["status"] == "corroborated"
    assert "corroboration" not in lines[-1]["signal"]
