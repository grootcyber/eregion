"""SEC-A3e (#1699): the audit channel's table shown on a card as a hint, never as a proof
(docs/design/corroboration.md, §3.9, §6.1 ter, §7; glorfindel/audit_source.py, glorfindel/audit_record.py).

CR17 (01/12): a local account without privilege makes a record arrive in `EregionAudit_CL` that no column tells
from a true one. So:

- a true sudo and a forged one give a card, never an action that runs alone, `full_auto` included; the verdict
  of the corroboration is the same with and without the record, with and without the source declared;
- the card says the hint (the console, escaped; the bot; the CLI), and that it proves nothing;
- the reading is strict: a field at its place, never a substring (M4537); the account compared (M4538); the
  instant at 2 s (M4539); the real uid compared — a setuid makes no hint (M4584); nothing read in the enriched
  part (M4585);
- no source, no workspace, a table unreadable, empty, at its bound, a record that matches nothing: no hint,
  the card byte for byte as before, one line in the log.

Every identifier is made up (repository public): documentation addresses (RFC 5737), 00000000-… GUIDs.
No Azure, no model: the queries go to a fake workspace, the model is patched.
"""
from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import pytest

from glorfindel import audit_record, audit_source, corroboration, escalations
from glorfindel.config import AutonomyConfig, _parse_config

from .test_dependency_failures import FakeMemory, Recorder, _agent, _llm

ROOT = Path(__file__).resolve().parents[2]
VM = ("/subscriptions/00000000-0000-0000-0000-0000000000e3/resourceGroups/rg-a3e/providers/"
      "Microsoft.Compute/virtualMachines/vm-a3e")
PEER = "198.51.100.23"                  # RFC 5737
OTHER_PEER = "203.0.113.9"
WHEN = "2026-12-05T10:00:00+00:00"
T = datetime(2026, 12, 5, 10, 0, 0, tzinfo=timezone.utc).timestamp()
NOW = datetime(2026, 12, 5, 10, 1, 0, tzinfo=timezone.utc)


@pytest.fixture(autouse=True)
def hermetic(tmp_path, monkeypatch):
    for var in ("GLORFINDEL_WEBHOOK_URL", "DISCORD_BOT_TOKEN", "GLORFINDEL_DECISION_DRAWS",
                "GLORFINDEL_CONFIDENCE_THRESHOLD", "GLORFINDEL_READ_ONLY"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.chdir(tmp_path)
    from glorfindel import agent, rule_ceiling
    monkeypatch.setattr(agent, "CycleMemory", FakeMemory)
    monkeypatch.setattr(rule_ceiling, "current", lambda: rule_ceiling.RuleCeilings(by_name={}, rules=[]))
    monkeypatch.setattr(escalations, "notify_action", lambda **kw: None)
    from glorfindel.actions import AzureConnector

    def no_azure(self):
        raise RuntimeError("no Azure client in tests (SEC-A3e)")
    monkeypatch.setattr(AzureConnector, "_ensure_clients", no_azure)


# ── Records, as auditd writes them ──────────────────────────────────────────────────────────────

def _hex(text: str) -> str:
    return text.encode().hex().upper()


def rec(rtype: str, at: float, outer: str, msg: str | None = None, enriched: str = "", serial: int = 812) -> str:
    line = f"type={rtype} msg=audit({at:.3f}:{serial}): {outer}"
    if msg is not None:
        line += f" msg='{msg}'"
    return line + (f"\x1d{enriched}" if enriched else "")


def user_cmd(at=T + 0.4, cmd="id -u", uid=1000, res="success", enriched='UID="alice" AUID="alice"'):
    return rec("USER_CMD", at, f"pid=4242 uid={uid} auid={uid} ses=3 subj=unconfined",
               f'cwd="/home/alice" cmd={_hex(cmd)} terminal=pts/0 res={res}', enriched)


def syscall(at=T + 0.4, exe="/usr/bin/id", uid=0, euid=0, auid=1000, key="root_command", success="yes",
            comm="id", enriched=""):
    return rec("SYSCALL", at, f"arch=c000003e syscall=59 success={success} exit=0 a0=55d1 a1=55d2 a2=55d3 a3=0 "
                              f"items=2 ppid=4241 pid=4243 auid={auid} uid={uid} gid=0 euid={euid} suid={euid} "
                              f'fsuid={euid} egid=0 sgid=0 fsgid=0 tty=pts0 ses=3 comm="{comm}" exe="{exe}" '
                              f'key="{key}"', None, enriched)


def add_user(at=T + 0.3, acct="bob", res="success"):
    return rec("ADD_USER", at, "pid=5150 uid=0 auid=1000 ses=3",
               f'op=adding user acct="{acct}" exe="/usr/sbin/useradd" hostname=? addr=? terminal=pts/0 res={res}')


def user_login(at=T + 0.5, acct="alice", addr=PEER, res="success"):
    return rec("USER_LOGIN", at, "pid=6001 uid=0 auid=1001 ses=7",
               f'op=login acct="{acct}" exe="/usr/sbin/sshd" hostname={addr} addr={addr} terminal=ssh res={res}')


def user_auth(at=T - 60, acct="root", addr=PEER, res="failed", serial=900):
    return rec("USER_AUTH", at, "pid=6000 uid=0 auid=4294967295 ses=4294967295",
               f'op=PAM:authentication grantors=? acct="{acct}" exe="/usr/sbin/sshd" hostname={addr} addr={addr} '
               f"terminal=ssh res={res}", serial=serial)


# ── Detections, as the RulePoller hands them ───────────────────────────────────────────────────

def _signal(ttp: str, rule: str, row: dict, **context) -> dict:
    return {"signal_id": f"rule-{rule}-a3e", "event": "detection", "ttp": ttp, "severity": "high",
            "resource_id": VM, "resource_type": "vm", "timestamp": WHEN,
            "context": {"rule_name": rule, "attribution": "asset", "workspace_id": "ws-a3e",
                        "run_id": f"watch-{rule}-20261205T100000Z", **context},
            "raw_signal": {"first_result_row": {"Computer": "vm-a3e", "_ResourceId": VM, **row}}}


def sudo(command="/usr/bin/id -u", account="alice"):
    return _signal("T1548.003", "sudo-privilege-escalation", {
        "TimeGenerated": WHEN, "ProcessName": "sudo",
        "SyslogMessage": f"{account} : TTY=pts/0 ; PWD=/home/{account} ; USER=root ; COMMAND={command}"})


def account_created(name="bob"):
    return _signal("T1136.001", "t1136-001-local-account-creation-linux-v1", {
        "TimeGenerated": WHEN, "ProcessName": "useradd",
        "SyslogMessage": f"new user: name={name}, UID=1001, GID=1001, home=/home/{name}, shell=/bin/bash, from=/dev/pts/0"})


def brute_force(ip=PEER, logins=None):
    row = {"SourceIP": ip, "FailedAttempts": 40}
    if logins is not None:
        row["Correlation"] = "ssh-login-after-brute-force"
        row["SuccessfulLogins"] = logins
    return _signal("T1110.001", "ssh-brute-force", row)


LOGIN = [{"account": "alice", "method": "password", "at": WHEN}]


class Workspace:
    """Log Analytics in place: the audit table's records for its query, nothing for any other."""

    def __init__(self, records=(), fail=False):
        self.records, self.fail, self.queries = list(records), fail, []

    def __call__(self, workspace_id, query):          # glorfindel.enquiry.fixed.run_query's form
        self.queries.append((workspace_id, query))
        if self.fail:
            return None
        return [{"RawData": r} for r in self.records] if "EregionAudit_CL" in query else []

    def run_query(self, query, timespan=None):        # a detector's form (detectors.detector_for)
        out = self("ws", query)
        if out is None:
            raise RuntimeError("PartialError: the table cannot be read (test)")
        return out


def cfg(**params):
    return _parse_config({"corroboration": {"sources": [{"kind": "audit", **params}]}})


def hint(signal, records=(), *, config=None, **kw):
    return audit_source.card_hint(signal, cfg=config or cfg(), run_query=Workspace(records, **kw), now=NOW)


# ── The record, read strictly ───────────────────────────────────────────────────────────────────

def test_a_record_is_read_by_its_fields_never_by_a_substring():
    r = audit_record.parse(user_auth(acct=f"addr={OTHER_PEER}", addr="?"))
    assert r.type == "USER_AUTH" and r.at == pytest.approx(T - 60)
    assert r.msg["addr"] == "?" and audit_record.untrusted(r.msg["acct"]) == f"addr={OTHER_PEER}"
    assert "addr" not in r.outer and r.outer["uid"] == "0"
    # an argument that imitates a field is a value: EXECVE's a1="key=identity" never a `key`
    e = audit_record.parse(rec("EXECVE", T, 'argc=2 a0="useradd" a1="key=identity"'))
    assert "key" not in e.outer and e.outer["a1"] == '"key=identity"'
    assert audit_record.untrusted(_hex("id -u")) == "id -u" and audit_record.untrusted("(null)") is None


@pytest.mark.parametrize("raw", [
    user_cmd(enriched="") + "\ntype=USER_CMD msg=audit(1.0:1): uid=0",  # two lines in one
    rec("USER_AUTH", T, "pid=1 uid=0 uid=0", "res=failed"),               # a field written twice
    rec("USER_AUTH", T, "pid=1 uid=0", 'acct="x res=failed'),             # an unclosed quote
    rec("USER_AUTH", T, "pid=1 uid=0", "res=failed").rstrip("'"),      # msg= without its quote closed
    rec("USER_AUTH", T, "pid=1 uid=0", "res=failed").replace("'", ""),   # msg= without its quotes
    "node=vm type=USER_AUTH msg=audit(1.0:1): pid=1",                     # not the type at the head
    "type=USER_AUTH msg=audit(x:1): pid=1",
    None, 42, "x" * (audit_record.RAW_MAX + 1),
], ids=["two-lines", "twice", "unclosed", "msg-unclosed", "msg-bare", "not-at-head", "no-instant", "none", "number", "long"])
def test_an_ambiguous_record_is_not_read(raw):
    assert audit_record.parse(raw) is None


@pytest.mark.parametrize("sep", ["\x1d", "#035"])
def test_the_enriched_part_is_never_read(sep):
    r = audit_record.parse(user_cmd(enriched="").replace("", "") + f'{sep}UID="alice" AUID="alice" acct="root"')
    assert "UID" not in r.outer and "AUID" not in r.outer and "acct" not in r.outer
    assert sep not in r.line and r.msg["res"] == "success"


# ── The hint, case by case ──────────────────────────────────────────────────────────────────────

def test_a_sudo_s_user_cmd_is_a_hint_that_proves_nothing():
    h = hint(sudo(), [user_cmd()])
    assert h["case"] == "sudo" and h["type"] == "USER_CMD" and h["uid"] == 1000 and h["records"] == 1
    assert h["said"].startswith("audit hint, not proof: ") and "it proves nothing" in h["said"]
    assert "the account not in the record" in h["said"] and len(h["said"]) <= audit_source.SAID_MAX
    assert "\n" not in h["said"] and h["at"] == "2026-12-05T10:00:00+00:00"


@pytest.mark.parametrize("record", [
    user_cmd(cmd="id -g"),                         # another command
    user_cmd(res="failed"),                        # a sudo refused
    user_cmd(at=T + 2.5),                          # beyond 2 s
    user_cmd(at=T - 3.0),
], ids=["other-command", "refused", "after-2s", "before-2s"])
def test_a_sudo_record_that_is_not_this_one_makes_no_hint(record):
    assert hint(sudo(), [record]) is None


def test_the_instant_is_compared_within_two_seconds():
    """M4539: a record 1.9 s away is this sudo's; 5 s away, another's."""
    assert hint(sudo(), [user_cmd(at=T + 1.9)]) is not None
    assert hint(sudo(), [user_cmd(at=T + 5.0)]) is None
    assert hint(brute_force(logins=LOGIN), [user_login(at=T + 5.0)]) is None


def test_a_setuid_by_an_account_without_privilege_makes_no_hint():
    """M4584: `passwd` run by alice is an execve at euid 0 under her auid — never sudo's uid = euid = 0."""
    declared = cfg(sudo_without_user_cmd=True)
    setuid = syscall(exe="/usr/bin/passwd", uid=1000, euid=0, comm="passwd")
    assert hint(sudo(command="/usr/bin/passwd"), [setuid], config=declared) is None
    root = syscall(exe="/usr/bin/passwd", uid=0, euid=0, comm="passwd")
    h = hint(sudo(command="/usr/bin/passwd"), [root], config=declared)
    assert h["type"] == "SYSCALL" and h["uid"] == 1000 and "uid=euid=0" in h["said"]


def test_the_execve_is_read_only_on_an_image_declared_without_user_cmd():
    """§3.9: never decided record by record — the absence of a USER_CMD would open the second path."""
    assert hint(sudo(), [syscall()]) is None
    assert hint(sudo(), [syscall()], config=cfg(sudo_without_user_cmd=True))["type"] == "SYSCALL"
    for bad in (syscall(auid=4294967295), syscall(auid=0), syscall(exe="/tmp/id"), syscall(key="identity"),
                syscall(success="no")):
        assert hint(sudo(), [bad], config=cfg(sudo_without_user_cmd=True)) is None


def test_an_account_created_is_matched_on_its_account():
    """M4538: the account of the record compared to the detection's."""
    h = hint(account_created("bob"), [add_user(acct="bob")])
    assert h["case"] == "account" and h["type"] == "ADD_USER" and h["account"] == "bob"
    assert "for 'bob'" in h["said"] and "it proves nothing" in h["said"]
    assert hint(account_created("bob"), [add_user(acct="mallory")]) is None
    assert hint(account_created("bob"), [add_user(acct="bob", res="failed")]) is None


def test_useradd_on_the_identity_files_is_a_hint_without_its_account():
    ident = syscall(exe="/usr/sbin/useradd", uid=0, euid=0, key="identity", comm="useradd")
    h = hint(account_created("bob"), [ident])
    assert h["type"] == "SYSCALL" and "the account not in the record" in h["said"]
    # a `comm` chosen is no exe: a program named useradd elsewhere makes none
    assert hint(account_created("bob"), [syscall(exe="/tmp/useradd", key="identity", comm="useradd")]) is None


def test_a_field_only_in_the_enriched_part_makes_no_hint():
    """M4585: `success=yes` written after the separator is auditd's interpretation, never the kernel's field."""
    raw = syscall(exe="/usr/sbin/useradd", key="identity", comm="useradd").replace(" success=yes", "")
    assert hint(account_created("bob"), [raw + "\x1dARCH=x86_64 SYSCALL=execve success=yes"]) is None
    assert hint(account_created("bob"), [raw.replace("syscall=59", "syscall=59 success=yes")
                                         + "\x1dARCH=x86_64 SYSCALL=execve"]) is not None


def test_b3a_s_login_is_matched_on_its_account_its_address_its_instant():
    h = hint(brute_force(logins=LOGIN), [user_login()])
    assert h["case"] == "login" and h["account"] == "alice" and PEER in h["said"]
    assert hint(brute_force(logins=LOGIN), [user_login(acct="bob")]) is None          # M4538
    assert hint(brute_force(logins=LOGIN), [user_login(addr=OTHER_PEER)]) is None
    assert hint(brute_force(logins=LOGIN), [user_login(res="failed")]) is None


def test_a_brute_force_s_failures_are_counted_by_their_address_field():
    """M4537: a failure for an account named `addr=<the address>` from nowhere is not this address's."""
    fails = [user_auth(serial=900 + i) for i in range(3)]
    h = hint(brute_force(), fails)
    assert h["case"] == "brute_force" and h["records"] == 3 and f"3 USER_AUTH res=failed from {PEER}" in h["said"]
    forged = [user_auth(acct=f"addr={PEER}", addr="?", serial=950 + i) for i in range(3)]
    assert hint(brute_force(), forged) is None
    assert hint(brute_force(), [user_auth(addr=OTHER_PEER)]) is None
    assert hint(brute_force(), [user_auth(res="success")]) is None


def test_what_the_table_writes_is_bounded_and_on_one_line():
    long = "x" * 200 + "\x1b[31m"
    h = hint(account_created(long[:60]), [add_user(acct=long[:60])])
    assert h["account"] == long[:60] and len(h["account"]) <= audit_source.VALUE_MAX
    weird = hint(brute_force(logins=[{"account": "ali‮ce", "at": WHEN}]),
                 [user_login(acct="ali‮ce")])
    assert "‮" not in weird["said"] and "‮" not in weird["account"]


# ── The query: one, bounded, on the VM of the registry ──────────────────────────────────────────

def test_one_bounded_query_per_card_on_the_registry_s_vm():
    ws = Workspace([user_cmd()])
    audit_source.card_hint(sudo(), cfg=cfg(table="Audit2_CL"), run_query=ws, now=NOW)
    [(workspace, q)] = ws.queries
    assert workspace == "ws-a3e" and q.startswith("Audit2_CL\n")
    assert f'_ResourceId =~ "{VM}"' in q and f"take {audit_source.TAKE}" in q
    assert 'Type in ("USER_CMD")' in q and f"At between ({T - 2:.3f} .. {T + 2:.3f})" in q


def test_the_types_read_are_the_channel_s_contract():
    import yaml
    contract = yaml.safe_load((ROOT / "infra" / "terraform" / "audit_channel.yaml").read_text())
    read = {t for types in audit_source.TYPES.values() for t in types}
    assert read <= set(contract["types"]) and contract["table"] == "EregionAudit_CL"
    assert contract["identity_key"] == "identity"


# ── No hint: the card as it was, a line in the log ─────────────────────────────────────────────

@pytest.mark.parametrize("why,call", [
    ("no audit source declared", lambda: audit_source.card_hint(sudo(), cfg=_parse_config({}),
                                                                run_query=Workspace([user_cmd()]), now=NOW)),
    ("could not be read", lambda: hint(sudo(), [user_cmd()], fail=True)),
    ("none matches", lambda: hint(sudo(), [])),
    ("the bound reached", lambda: hint(sudo(), [user_cmd()] * audit_source.TAKE)),
    ("not read", lambda: audit_source.card_hint(sudo(), cfg=cfg(), run_query=lambda *a: 1 / 0, now=NOW)),
    ("no workspace", lambda: audit_source.card_hint(
        {**sudo(), "context": {"attribution": "asset"}}, cfg=cfg(), run_query=Workspace([user_cmd()]), now=NOW)),
])
def test_no_hint_is_said_in_the_log_never_an_error(why, call, caplog):
    with caplog.at_level(logging.INFO, logger="glorfindel.audit_source"):
        assert call() is None
    assert any(why in r.getMessage() for r in caplog.records), [r.getMessage() for r in caplog.records]


def test_no_hint_for_what_the_audit_cannot_say():
    unattributed = {**sudo(), "context": {**sudo()["context"], "attribution": "unattributed"}}
    for s in (unattributed, {**sudo(), "event": "detection_timeout"}, _signal("T1486", "disk", {"MaxWrite": 9}),
              sudo(command=""), brute_force(ip="not-an-address"), "a string"):
        ws = Workspace([user_cmd()])
        assert audit_source.card_hint(s, cfg=cfg(), run_query=ws, now=NOW) is None and ws.queries == []


def test_the_reader_covers_no_line_and_its_config_is_strict():
    from glorfindel import proof_source
    from glorfindel.config import ConfigError
    [decl] = cfg(sudo_without_user_cmd=True).corroboration.sources
    reader = proof_source.load(decl)
    assert reader.covers(object()) is False and reader.judge(VM, [1, 2], None)[0].status == "unknown"
    assert decl.params["sudo_without_user_cmd"] is True and "sudo_without_user_cmd" not in cfg().corroboration \
        .sources[0].params
    with pytest.raises(ConfigError):
        cfg(sudo_without_user_cmd="yes")


# ── The verdict, the mode, the card: nothing moves ─────────────────────────────────────────────

def _graph(signal, records, *, declared=True, action="isolate_vm"):
    """The RulePoller's verdict, then the graph in full_auto, the model choosing `action`."""
    from glorfindel.detection_rules import load_rules
    shipped = ROOT / "glorfindel" / "rules" / "azure" / "detection_rules.yaml"
    rule = next(r for r in load_rules(shipped) if r.name == signal["context"]["rule_name"])
    ws = Workspace(records)
    config = cfg() if declared else _parse_config({})
    with patch("glorfindel.config.load_glorfindel_config", lambda *a, **k: config):
        verdict = corroboration.judge_signal(rule.query, signal, ws.run_query, cfg=config)
        conn = Recorder()
        with patch("litellm.completion", return_value=_llm(action)), \
                patch("glorfindel.detectors.detector_for", return_value=ws):
            final = _agent(conn, autonomy=AutonomyConfig(default="full_auto")).respond(
                corroboration.carry(signal, verdict))
    return verdict, final, conn, escalations.pending()


FORGED = user_cmd(enriched="")            # what a local account makes arrive: no column tells it apart (CR17)


@pytest.mark.parametrize("signal,records", [
    (sudo(), [user_cmd()]), (sudo(), [FORGED]),
    (account_created(), [add_user()]),
    (brute_force(logins=LOGIN), [user_login()]),
], ids=["true-sudo", "forged-sudo", "account", "b3a-login"])
def test_a_record_changes_neither_the_verdict_nor_what_runs(signal, records, tmp_path, monkeypatch):
    """A true sudo and a forged one: a card, never an action alone, full_auto included — the verdict, the
    writes, the card's type, action and key the same as without the record, and as without the source."""
    runs = {}
    for name, recs, declared in (("with", records, True), ("without", [], True), ("undeclared", records, False)):
        monkeypatch.chdir(tmp_path)
        (tmp_path / name).mkdir()
        monkeypatch.chdir(tmp_path / name)
        monkeypatch.setattr(escalations, "_STORE", tmp_path / name / "escalations.jsonl")
        runs[name] = _graph(signal, recs, declared=declared)
    with_v, with_final, with_conn, with_cards = runs["with"]
    for other in ("without", "undeclared"):
        v, final, conn, cards = runs[other]
        same = lambda d: {k: x for k, x in d.items() if k not in ("at", "window")}  # noqa: E731 — the clock
        assert same(v) == same(with_v)
        assert conn.writes() == with_conn.writes()
        assert final["outcome"].get("executed") == with_final["outcome"].get("executed")
        assert [(c["escalation_type"], c["action"], c.get("action_params")) for c in cards] == \
            [(c["escalation_type"], c["action"], c.get("action_params")) for c in with_cards]
        assert all("audit_hint" not in c for c in cards)
    if signal["ttp"] != "T1110.001":           # the sudo, the account: never an action alone on them
        assert with_conn.writes() == [] and with_final["outcome"].get("executed") is not True
    assert with_cards and any("audit_hint" in c for c in with_cards)
    assert with_v["status"] != "corroborated" or signal["ttp"] == "T1110.001"
    assert "audit" not in str(with_v.get("source") or "")


def test_the_hint_is_never_read_in_dry_run_nor_on_an_action_that_runs_alone():
    from glorfindel import agent
    seen = []
    with patch.object(audit_source, "card_hint", lambda s, **kw: seen.append(s) or None):
        agent.escalate_to_human({"signal": sudo(), "dry_run": True, "action": "isolate_vm",
                                 "escalation_reason": "r", "outcome": None})
    assert seen == []
    src = (ROOT / "glorfindel" / "agent.py").read_text(encoding="utf-8")
    assert src.count("audit_hint=_audit_hint(signal)") == 3     # the decision's card, the floor's, B3a's login
    for node in ("def decide(", "def investigate(", "def execute_action("):
        body = src[src.index(node):]
        body = body[:body.index("\ndef ", 1)]
        assert "_audit_hint" not in body and "audit_source" not in body


# ── The cards filed after an action that ran alone: the floor's, the compromise's ──────────────

def _floor_run(mode: str, answer: str, records) -> tuple[list, dict, list]:
    """The sudo to a root shell, then the brute force seen succeed (B3a's pair), on the VM, in `mode`, the
    model answering `answer` on the brute force; the audit's table holding `records`."""
    from . import corroborated
    ws, conn, config = Workspace(records), Recorder(), cfg()
    with patch("glorfindel.config.load_glorfindel_config", lambda *a, **k: config), \
            patch("glorfindel.detectors.detector_for", return_value=ws):
        agent_ = _agent(conn, autonomy=AutonomyConfig(default=mode))
        with patch("litellm.completion", return_value=_llm("no_action")):
            agent_.respond(corroborated.proven(sudo(command="/bin/bash")))
        with patch("litellm.completion", return_value=_llm(answer)):
            final = agent_.respond(corroborated.proven(brute_force(logins=LOGIN)))
    return conn.writes(), final, escalations.pending()


AFTER_ALONE = ("floor_proposal", "account_compromised")      # agent.FLOOR_TYPE, COR1's card


@pytest.mark.parametrize("mode", ["full_auto", "non_disruptive"])
@pytest.mark.parametrize("answer", ["block_suspicious_ip", "no_action"])
def test_the_floor_s_and_the_compromise_s_cards_say_the_hint_and_nothing_else_moves(mode, answer, tmp_path,
                                                                                   monkeypatch):
    """M345: the floor's card (store_cycle) and the compromise's (verify_action), filed after a block that ran
    alone, say the hint when the table holds B3a's login — and the floor's card of a decision that ran nothing
    too; with the record and without, the same writes, the same cards (type, action, parameters), never an
    isolation."""
    runs = {}
    for name, records in (("with", [user_login(), user_cmd(cmd="/bin/bash")]), ("without", [])):
        (tmp_path / name).mkdir()
        monkeypatch.chdir(tmp_path / name)
        monkeypatch.setattr(escalations, "_STORE", tmp_path / name / "escalations.jsonl")
        runs[name] = _floor_run(mode, answer, records)
    (w_writes, w_final, w_cards), (o_writes, o_final, o_cards) = runs["with"], runs["without"]
    # ISO6b: the brute force seen succeed — the block cuts that address's sessions too
    assert w_writes == o_writes == (["block_suspicious_ip", "drain_blocked_ip"] if answer == "block_suspicious_ip"
                                    else [])
    assert "isolate_vm" not in w_writes
    assert w_final["outcome"].get("executed") == o_final["outcome"].get("executed")
    shape = lambda cards: [(c["escalation_type"], c["action"], c.get("action_params")) for c in cards]  # noqa: E731
    assert shape(w_cards) == shape(o_cards)
    filed = {c["escalation_type"]: c for c in w_cards if c["escalation_type"] in AFTER_ALONE}
    # the block ran alone: the floor's card (store_cycle) and the compromise's (verify_action), each apart;
    # nothing ran: the decision's card is the floor's, the compromise said in it (escalate_to_human)
    ran = answer == "block_suspicious_ip"
    assert set(filed) == (set(AFTER_ALONE) if ran else {"floor_proposal"}), shape(w_cards)
    assert filed["floor_proposal"]["action"] == "isolate_vm"           # proposed to a human, never run
    for card in filed.values():
        h = card["audit_hint"]
        assert h["case"] == "login" and h["account"] == "alice" and PEER in h["said"]
        assert h["said"].startswith("audit hint, not proof: ") and "it proves nothing" in h["said"]
    assert all("audit_hint" not in c for c in o_cards)


def test_a_card_turned_uncorroborated_keeps_its_hint():
    """M346: the deadline past without a proof, the card turns `uncorroborated_signal` (corroboration_wait._turn)
    in the write that closes the old one — its hint kept; a card without one turns without one."""
    from glorfindel import corroboration_wait
    said = {"case": "brute_force", "type": "USER_AUTH", "records": 3, "at": WHEN,
            "said": f"audit hint, not proof: 3 USER_AUTH res=failed from {PEER} — it proves nothing"}
    for i, (ip, hint_) in enumerate(((PEER, said), (OTHER_PEER, None))):     # two addresses: two cards
        cid = escalations.record(signal_id=f"s-turn-{i}", resource_id=VM, action="block_suspicious_ip",
                                 escalation_type=corroboration.PENDING_TYPE, reason="waiting for the flows",
                                 ttp="T1110.001", action_params={"ip": ip}, audit_hint=hint_)
        corroboration_wait._turn({"cards": [cid], "source": "flow_blobs", "until": "2026-12-05T10:10:00+00:00",
                                  "last": "uncorroborated"})
        [card] = [c for c in escalations.pending() if c["signal_id"] == f"s-turn-{i}"]
        assert card["id"] != cid and card["escalation_type"] == corroboration.REFUSED_TYPE
        assert card["action"] == "block_suspicious_ip" and card["action_params"] == {"ip": ip}
        assert card.get("audit_hint") == hint_


# ── In the verdict, the audit covers nothing: beside the flows, the flows' verdict ─────────────

class _Flows:
    """A `flow_blobs` reader in place: `status` for every line it covers."""
    kind = "flow_blobs"

    def __init__(self, status: str):
        self.status, self.reads = status, 0

    def covers(self, claim):
        return True

    def judge(self, resource_id, claims, context):
        from glorfindel import proof_source
        self.reads += 1
        evidence = {"connections": 3} if self.status == "corroborated" else None
        return [proof_source.Finding(self.status, why=f"flows: {self.status} (test)", evidence=evidence)
                for _ in claims]


STORAGE = ("/subscriptions/00000000-0000-0000-0000-0000000000e3/resourceGroups/rg-a3e/providers/"
           "Microsoft.Storage/storageAccounts/flowsa3e")


def _flows_declared(monkeypatch, flows: _Flows) -> None:
    import sys
    import types
    from glorfindel import proof_source
    module = types.ModuleType("tests_fake_flows_a3e")
    module.source = lambda declaration: flows
    monkeypatch.setitem(sys.modules, "tests_fake_flows_a3e", module)
    monkeypatch.setitem(proof_source.READER_MODULES, "flow_blobs", "tests_fake_flows_a3e")


def test_the_audit_reader_covers_no_claim():
    from glorfindel import proof_source
    [decl] = cfg().corroboration.sources
    claim = proof_source.Claim(resource_id=VM, ip=PEER, rule="ssh-brute-force", ttp="T1110.001",
                               window=(NOW, NOW), row={"SourceIP": PEER})
    assert corroboration._covering(claim, [(decl, audit_source.AuditSource(decl), "")]) == []
    flows = (proof_source.Declaration(kind="flow_blobs"), _Flows("corroborated"), "")
    assert corroboration._covering(claim, [(decl, audit_source.AuditSource(decl), ""), flows]) == [flows]


@pytest.mark.parametrize("status", ["corroborated", "uncorroborated"])
def test_audit_declared_beside_the_flows_gives_the_flows_verdict(status, monkeypatch):
    """The one verdict that moves from before SEC-A3e, wanted: an `audit` source then had no reader, so the
    line was `unknown` (a card) even when the flows proved it. Now the flows' verdict stands, the same as
    with the flows alone, the table holding a record or not; the audit alone corroborates nothing."""
    from glorfindel.detection_rules import load_rules
    shipped = ROOT / "glorfindel" / "rules" / "azure" / "detection_rules.yaml"
    query = next(r for r in load_rules(shipped) if r.name == "ssh-brute-force").query
    flows = _Flows(status)
    _flows_declared(monkeypatch, flows)
    flow = {"kind": "flow_blobs", "storage_account_id": STORAGE}
    both = _parse_config({"corroboration": {"sources": [flow, {"kind": "audit"}]}})
    alone = _parse_config({"corroboration": {"sources": [flow]}})
    same = lambda v: {k: x for k, x in v.items() if k not in ("at", "window")}  # noqa: E731 — the clock
    signal = brute_force()
    verdicts = [corroboration.judge_signal(query, signal, Workspace(recs).run_query, cfg=c)
                for c, recs in ((both, [user_auth()]), (both, []), (alone, []))]
    assert verdicts[0]["status"] == status and verdicts[0]["source"] == "flow_blobs"
    assert same(verdicts[0]) == same(verdicts[1]) == same(verdicts[2])
    assert flows.reads == 3
    audit_only = corroboration.judge_signal(query, signal, Workspace([user_auth()]).run_query, cfg=cfg())
    assert audit_only["status"] == "unknown" and "no source corroborates" in audit_only["why"]


# ── Said on the card: console, bot, CLI ─────────────────────────────────────────────────────────

HOSTILE = {"case": "account", "type": "ADD_USER", "records": 1, "at": WHEN, "account": "<b>x",
           "said": "audit hint, not proof: ADD_USER res=success for '<img src=x onerror=alert(1)>' "
                   "[red]`@everyone` — it proves nothing"}


def _card(**kw) -> dict:
    escalations.record(signal_id="s-a3e", resource_id=VM, action="isolate_vm", escalation_type="uncorroborated_signal",
                       reason="held", ttp="T1136.001", **kw)
    [c] = escalations.pending()
    return c


def test_without_a_hint_the_card_is_byte_for_byte_as_before(tmp_path, monkeypatch):
    first = json.loads(escalations._STORE.read_text()) if escalations._STORE.exists() else None
    assert first is None
    a = _card()
    monkeypatch.setattr(escalations, "_STORE", tmp_path / "second.jsonl")
    b = _card(audit_hint=None)
    strip = lambda c: {k: v for k, v in c.items() if k not in ("id", "timestamp", "decided_at", "first_seen", "last_seen")}  # noqa: E731
    assert strip(a) == strip(b) and "audit_hint" not in b
    from glorfindel import bot
    assert bot._embed_body(a) == bot._embed_body(b)
    assert all(name != "Audit hint" for name, _v, _i in bot._embed_body(b)[1])


def test_the_hint_folds_with_its_card_never_into_its_key(tmp_path):
    first = _card(audit_hint={"said": "audit hint, not proof: one — it proves nothing"})
    escalations.record(signal_id="s-a3e", resource_id=VM, action="isolate_vm", escalation_type="uncorroborated_signal",
                       reason="held", ttp="T1136.001", audit_hint={"said": "audit hint, not proof: two"})
    [again] = escalations.pending()
    assert again["id"] == first["id"] and again["occurrences"] == 2 and again["audit_hint"]["said"].endswith("two")
    escalations.record(signal_id="s-a3e", resource_id=VM, action="isolate_vm", escalation_type="uncorroborated_signal",
                       reason="held", ttp="T1136.001")
    [kept] = escalations.pending()
    assert kept["audit_hint"]["said"].endswith("two")     # a repeat without a hint keeps the last one said


def test_the_bot_says_the_hint_escaped():
    from glorfindel import bot
    c = _card(audit_hint=HOSTILE)
    fields = {n: v for n, v, _ in bot._embed_body(c)[1]}
    said = fields["Audit hint"]
    assert said.startswith("audit hint, not proof") and "it proves nothing" in said
    assert "@everyone" not in said.replace("@​everyone", "")


def test_the_cli_says_the_hint_never_raw():
    from click.testing import CliRunner
    from glorfindel.cli import cli
    _card(audit_hint={**HOSTILE, "said": HOSTILE["said"] + " \x1b[2J"})
    out = CliRunner().invoke(cli, ["pending"]).output
    flat = " ".join(out.split())                       # the table wraps its cells
    assert "Audit hint" in out and "it proves nothing" in flat and "[red]`@everyone`" in flat   # markup not read
    assert "\x1b" not in out


def test_the_console_says_the_hint_through_its_escaping():
    js = (ROOT / "eregion_console" / "static" / "glorfindel.js").read_text(encoding="utf-8")
    note = js[js.index("function _auditHintNote(e)"):]
    note = note[:note.index("\n}\n")]
    assert "${_attr(String(h.said))}" in note and "${h.said}" not in note and "${h." not in note.replace(
        "${_attr(String(h.said))}", "")
    assert "${corro}${_auditHintNote(e)}${lift}" in js
    from . import js_engine
    run = js_engine.take(js, "_attr", "_auditHintNote")
    out = json.loads(js_engine.run(run + f"\nemit(JSON.stringify([_auditHintNote({json.dumps({'audit_hint': HOSTILE})}),"
                                   " _auditHintNote({}), _auditHintNote({audit_hint: null})]));"))
    assert "<img" not in out[0] and "&lt;img" in out[0] and "it proves nothing" in out[0]
    assert out[1] == "" and out[2] == ""
