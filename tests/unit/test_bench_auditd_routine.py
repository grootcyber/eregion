"""WL2 (#1370): bree's journalctl routine set aside from `auditd-sensitive-root-command`, in the
client's layer of the bench — and nothing else.

`infra/terraform/scripts/workload.sh` puts `/etc/cron.d/eregion-workload` on bree:
`sudo -n journalctl --vacuum-time=14d` every six hours, as `celebrimbor` (auid 1000), no terminal —
the benign noise of Imladris's pre-observation (WL1). auditd writes two execs for it, each its own
event: sudo itself (setuid: uid 1000, euid 0, key `user_emulation`), then journalctl, run by sudo
(uid = euid = 0, key `root_command`). Both are sensitive to ADM1 (« logs ») and the shipped rule made
a card of them at each pass, judged « False alarm ». The rule of the bench's layer is the shipped
one, copied, plus one exclusion: these two execs exactly, under that auid, without a terminal, on
bree alone. Any other exec still makes a card.

The rules run as written (`tests/unit/kql_subset.py`) on records in the kernel's form (AUD1's
hypotheses A4–A7, `docs/operations.md`), then through the RulePoller and its reading of auditd
(`glorfindel/auditd.py`). Every identifier is the bench's own (`vm-celebrimbor-bree`,
`rg-celebrimbor`, `celebrimbor`, already in the repository) or made up: 00000000-… GUIDs. No Azure,
no model. Mutants M8745–M8750 (`scripts/mutants/WL2.py`).
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
import yaml

from glorfindel.detection_rules import (
    DetectionRule,
    RulePoller,
    base_rule_sha256,
    load_config,
    shipped_rules_path,
)

from . import kql_subset

ROOT = Path(__file__).resolve().parents[2]
BENCH = ROOT / "infra" / "glorfindel-host" / "client_rules.bench.yaml"
NAME = "auditd-sensitive-root-command"
SHIPPED = {r["name"]: r for r in yaml.safe_load(shipped_rules_path().read_text())["rules"]}
CLIENT = {r["name"]: r for r in yaml.safe_load(BENCH.read_text())["rules"]}
SUB = "00000000-0000-0000-0000-0000000000bb"
BREE = "vm-celebrimbor-bree"
GONDOLIN = "vm-celebrimbor-gondolin"
GS = "\x1d"          # the separator auditd writes before the ENRICHED fields
NOW = datetime.now(timezone.utc)
ENV = {"EREGION_RULE_CANARY_APPID": "00000000-0000-0000-0000-00000000ca17"}


@pytest.fixture(autouse=True)
def _now_when_the_test_starts():
    global NOW
    NOW = datetime.now(timezone.utc)


def _rid(vm: str, rg: str = "rg-celebrimbor") -> str:
    # As Azure writes it (mixed case); the rule compares without case, as KQL's endswith does.
    return f"/subscriptions/{SUB}/resourceGroups/{rg}/providers/Microsoft.Compute/virtualMachines/{vm}"


BREE_ID = _rid(BREE)


def _arg(text: str) -> str:
    """An argument as the kernel writes it: in quotes, or in hex (audit_log_untrustedstring)."""
    if any(c in text for c in ' "') or any(ord(c) < 0x21 or ord(c) > 0x7e for c in text):
        return text.encode().hex().upper()
    return f'"{text}"'


def _stamp(serial: int) -> str:
    return f"msg=audit(1764460000.{serial % 1000:03d}:{serial}):"


def syscall(serial: int, *, exe: str, key: str, uid: int, auid: int = 1000, euid: int = 0,
            tty: str = "(none)", name: str = "celebrimbor", sep: str = GS) -> str:
    """A SYSCALL record of an execve (x86_64), raw fields then the ENRICHED ones (`sep=None`: none)."""
    comm = exe.rsplit("/", 1)[-1][:15]
    text = (f"type=SYSCALL {_stamp(serial)} arch=c000003e syscall=59 success=yes exit=0 "
            f"a0=55d0c1a2b3c0 a1=55d0c1a2b400 a2=55d0c1a2b420 a3=0 items=2 ppid=2001 pid={3000 + serial} "
            f"auid={auid} uid={uid} gid=0 euid={euid} suid=0 fsuid=0 egid=0 sgid=0 fsgid=0 tty={tty} ses=7 "
            f"comm={_arg(comm)} exe={_arg(exe)} subj=unconfined key=\"{key}\"")
    if sep is not None:
        text += (f'{sep}ARCH=x86_64 SYSCALL=execve AUID="{name}" UID="root" GID="root" EUID="root" '
                 'SUID="root" FSUID="root" EGID="root" SGID="root" FSGID="root"')
    return text


def execve(serial: int, *argv: str) -> str:
    return f"type=EXECVE {_stamp(serial)} argc={len(argv)} " + " ".join(
        f"a{i}={_arg(a)}" for i, a in enumerate(argv))


def _line(message: str, computer: str = BREE, rid: str = BREE_ID) -> dict:
    return {"Type": "Syslog", "TimeGenerated": NOW - timedelta(minutes=1), "Facility": "local6",
            "ProcessName": "audisp-syslog", "SyslogMessage": message, "Computer": computer, "_ResourceId": rid}


def _event(serial: int, sc: str, ex: str, computer: str = BREE, rid: str = BREE_ID) -> list[dict]:
    return [_line(sc, computer, rid), _line(ex, computer, rid),
            _line(f'type=CWD {_stamp(serial)} cwd="/home/celebrimbor"', computer, rid)]


# The cron line's two execs, as auditd writes them.
def sudo_exec(serial: int = 41, *, argv=("sudo", "-n", "journalctl", "--vacuum-time=14d"), **sc) -> tuple[str, str]:
    sc = {"exe": "/usr/bin/sudo", "key": "user_emulation", "uid": 1000, **sc}
    return syscall(serial, **sc), execve(serial, *argv)


def journalctl_exec(serial: int = 42, *, argv=("journalctl", "--vacuum-time=14d"), **sc) -> tuple[str, str]:
    sc = {"exe": "/usr/bin/journalctl", "key": "root_command", "uid": 0, **sc}
    return syscall(serial, **sc), execve(serial, *argv)


def _cron(computer: str = BREE, rid: str = BREE_ID, **sc) -> list[dict]:
    return (_event(41, *sudo_exec(**sc), computer=computer, rid=rid)
            + _event(42, *journalctl_exec(**sc), computer=computer, rid=rid))


def _bench(lines):
    return kql_subset.run(CLIENT[NAME]["query"], lines, now=NOW)


def _base(lines):
    return kql_subset.run(SHIPPED[NAME]["query"], lines, now=NOW)


# ── The copy: the base, plus the exclusion block, nothing else ──────────────────────

_BLOCK_START = "// WL2 (#1370)"


def _without_block(query: str) -> str:
    lines = query.splitlines(keepends=True)
    start = next(i for i, line in enumerate(lines) if line.strip().startswith(_BLOCK_START))
    end = next(i for i in range(start, len(lines)) if lines[i].rstrip().endswith("$')))"))
    return "".join(lines[:start] + lines[end + 1:])


def test_the_bench_rule_is_the_shipped_query_plus_the_exclusion_block_alone():
    """Drift, read in the repository: the base changed and the copy did not → this fails, in the
    pull request that changes the base. Redo the copy (the base's query, then the block)."""
    client, base = CLIENT[NAME], SHIPPED[NAME]
    assert _without_block(client["query"]) == base["query"]
    assert client["base_sha256"] == base_rule_sha256(base)
    for key in ("ttp", "assets", "interval_s", "expected_latency_s", "enabled"):
        assert client[key] == base[key], key
    # The shipped description, said in English (the product's output, ENG1), and why it differs.
    assert "T1059.004" in client["description"] and client["description"].rstrip().endswith(
        "(bench: without bree's journalctl routine, WL2)")
    assert set(client) - set(base) == {"base_sha256"}
    # The block sits after the rows are gathered by event, before `project`.
    query = client["query"]
    assert query.index("| where Humans > 0") < query.index(_BLOCK_START) < query.index("| project")


def test_the_shipped_rule_does_not_change():
    text = shipped_rules_path().read_text()
    assert "celebrimbor" not in text and "WL2" not in text and "vacuum-time=14d" not in text


def test_the_bench_layer_loads_the_copy_said_and_without_drift():
    cfg = load_config(shipped_rules_path(), client_layer=BENCH, environ=ENV)
    [rule] = [r for r in cfg.rules if r.name == NAME]
    assert rule.layer == "client" and rule.replaces_base and rule.query == CLIENT[NAME]["query"]
    assert NAME in cfg.overrides and cfg.drifted == [] and cfg.disabled_base == []
    assert f"règle de base « {NAME} » remplacée par celle de la couche du client" in cfg.notes


def test_a_shipped_rule_changed_since_the_copy_sets_the_copy_aside(tmp_path):
    data = yaml.safe_load(shipped_rules_path().read_text())
    rule = next(r for r in data["rules"] if r["name"] == NAME)
    rule["query"] = rule["query"].replace("ago(10m)", "ago(15m)")
    base = tmp_path / "base.yaml"
    base.write_text(yaml.safe_dump(data, sort_keys=False, allow_unicode=True))
    layer = tmp_path / "client_rules.yaml"
    layer.write_text(yaml.safe_dump({"rules": [CLIENT[NAME]]}, sort_keys=False, allow_unicode=True))
    cfg = load_config(base, client_layer=layer)
    assert cfg.drifted == [NAME]
    loaded = next(r for r in cfg.rules if r.name == NAME)
    assert loaded.layer == "base" and loaded.query == rule["query"]


# ── The cron passes; the shipped rule still sees it ─────────────────────────────────

def test_the_cron_s_two_execs_are_two_sensitive_rows_of_the_shipped_rule():
    assert sorted(r["AuditEvent"] for r in _base(_cron())) == ["1764460000.041:41", "1764460000.042:42"]
    assert len(_poll(_cron(), rule=SHIPPED[NAME])) == 1


def test_the_journalctl_routine_of_bree_makes_no_row_and_no_signal():
    assert _bench(_cron()) == []
    assert _poll(_cron()) == []


@pytest.mark.parametrize("sep", [GS, "#035", None])
def test_the_routine_passes_whatever_the_enriched_fields(sep):
    # A6, A7: the separator as is, escaped by rsyslog, or no ENRICHED fields at all.
    assert _bench(_cron(sep=sep)) == []


@pytest.mark.parametrize("which", ["sudo", "journalctl"])
def test_argv0_by_its_path_passes_too(which):
    # argv[0] is the caller's to write; the program is the kernel's exe.
    if which == "sudo":
        lines = _event(41, *sudo_exec(argv=("/usr/bin/sudo", "-n", "journalctl", "--vacuum-time=14d")))
    else:
        lines = _event(42, *journalctl_exec(argv=("/usr/bin/journalctl", "--vacuum-time=14d")))
    assert _bench(lines) == []


def test_bree_s_resource_id_is_read_without_case():
    assert _bench(_cron(rid=BREE_ID.lower())) == []


# ── Anything else is a card ─────────────────────────────────────────────────────────

def _one_card(lines, poll: bool = True) -> None:
    """One row of the bench's rule, and — on a VM of the registry — one signal."""
    rows = _bench(lines)
    assert len(rows) == 1, rows
    assert not poll or len(_poll(lines)) == 1


@pytest.mark.parametrize("argv", [
    ("journalctl", "--vacuum-time=1s"),
    ("journalctl", "--vacuum-time=14d", "--rotate"),
    ("journalctl", "--vacuum-time=14d", ""),
    ("journalctl", "--vacuum-time=14days"),
    ("journalctl", "--vacuum-time=14d "),
    ("journalctl", "--vacuum-size=1K"),
    ("journalctl", "--rotate", "--vacuum-time=14d"),
    ("journalctl", "--vacuum-time", "14d"),
    ("/tmp/journalctl", "--vacuum-time=14d"),
])
def test_journalctl_with_other_arguments_is_a_card(argv):
    _one_card(_event(42, *journalctl_exec(argv=argv)))


@pytest.mark.parametrize("argv", [
    ("sudo", "-n", "journalctl", "--vacuum-time=1s"),
    ("sudo", "-n", "journalctl", "--vacuum-time=14d", "--rotate"),
    ("sudo", "journalctl", "--vacuum-time=14d"),
    ("sudo", "-n", "-u", "root", "journalctl", "--vacuum-time=14d"),
    ("sudo", "-n", "/tmp/journalctl", "--vacuum-time=14d"),
    ("sudo", "-n", "sh", "-c", "journalctl --vacuum-time=14d; id"),
])
def test_sudo_with_other_arguments_is_a_card(argv):
    _one_card(_event(41, *sudo_exec(argv=argv)))


def test_an_execve_record_with_more_after_its_arguments_is_a_card():
    sc, ex = journalctl_exec()
    _one_card(_event(42, sc, ex + ' a2="x"'))
    _one_card(_event(42, sc, ex.replace("argc=2", "argc=3")))


@pytest.mark.parametrize("auid,name", [(1001, "alice"), (1100, "celebrimbor"), (10000, "celebrimbor")])
def test_another_account_is_a_card(auid, name):
    _one_card(_event(42, *journalctl_exec(auid=auid, name=name)))
    _one_card(_event(41, *sudo_exec(auid=auid, name=name)))


@pytest.mark.parametrize("tty", ["pts0", "pts1", "tty1"])
def test_a_terminal_is_a_card(tty):
    _one_card(_event(42, *journalctl_exec(tty=tty)))
    _one_card(_event(41, *sudo_exec(tty=tty)))


@pytest.mark.parametrize("computer,rid", [
    (GONDOLIN, _rid(GONDOLIN)),                     # another VM of the bench
    (BREE, _rid(GONDOLIN)),                         # bree's host name, another resource
    (GONDOLIN, BREE_ID),                            # bree's resource, another host name
    (BREE, _rid(BREE, rg="rg-other")),              # a VM named bree in another group
    (BREE, _rid("xvm-celebrimbor-bree")),
    ("VM-CELEBRIMBOR-BREE", BREE_ID),
])
def test_another_vm_is_a_card(computer, rid):
    # A resource outside the poller's registry makes no signal there, whatever the rule: its row.
    poll = rid in (_rid(BREE), _rid(GONDOLIN))
    _one_card(_event(42, *journalctl_exec(), computer=computer, rid=rid), poll)
    _one_card(_event(41, *sudo_exec(), computer=computer, rid=rid), poll)


@pytest.mark.parametrize("argv,exe", [
    (("cat", "/etc/shadow"), "/usr/bin/cat"),
    (("journalctl", "--vacuum-time=14d"), "/usr/bin/cat"),           # another program, journalctl's argv
    (("rm", "-rf", "/var/log/journal"), "/usr/bin/rm"),
    (("useradd", "x"), "/usr/sbin/useradd"),
])
def test_another_sensitive_command_of_the_account_is_a_card(argv, exe):
    _one_card(_event(42, *journalctl_exec(argv=argv, exe=exe)))


@pytest.mark.parametrize("change", [
    {"key": "user_emulation"},                      # journalctl run setuid, not by sudo
    {"uid": 1000},
])
def test_journalctl_under_another_key_or_uid_is_a_card(change):
    _one_card(_event(42, *journalctl_exec(**change)))


@pytest.mark.parametrize("change", [{"key": "root_command"}, {"uid": 0}, {"exe": "/tmp/sudo"}])
def test_sudo_under_another_key_uid_or_path_is_a_card(change):
    _one_card(_event(41, *sudo_exec(**change)))


def test_two_records_at_one_serial_are_a_card():
    """A line written at the routine's serial (an intruder root, `logger`): never chosen."""
    sc, ex = journalctl_exec()
    _one_card(_event(42, sc, ex) + [_line(execve(42, "cat", "/etc/shadow"))])
    _one_card(_event(42, sc, ex) + [_line(sc.replace("ses=7", "ses=8"))])


def test_an_intruder_exec_among_the_routine_still_makes_a_card():
    lines = _cron() + _event(43, *journalctl_exec(43, argv=("cat", "/etc/shadow"), exe="/usr/bin/cat"))
    rows = _bench(lines)
    assert [r["AuditEvent"] for r in rows] == ["1764460000.043:43"]
    [signal] = _poll(lines)
    assert "/etc/shadow" in str(signal)


def test_a_record_of_another_form_is_a_card():
    sc, ex = journalctl_exec()
    _one_card(_event(42, "node=bree " + sc, ex))
    _one_card(_event(42, sc, "node=bree " + ex))


# ── Through the poller ──────────────────────────────────────────────────────────────

class _Registry:
    def __init__(self):
        self.assets = [type("A", (), {"name": vm, "resource_id": _rid(vm)})() for vm in (BREE, GONDOLIN)]

    def for_backend(self, _name):
        return self.assets


class _Kql:
    def __init__(self, lines):
        self.lines = lines

    def run_query(self, query, timespan=None):
        return kql_subset.run(query, self.lines, now=NOW)


def _poll(lines, rule=None):
    r = rule or CLIENT[NAME]
    rule = DetectionRule(name=r["name"], source="azure_monitor", workspace_id="ws", query=r["query"],
                         ttp=r["ttp"], resource_id="", interval_s=60, auto_apply=True,
                         monitoring_backend_name="law")
    sent: list = []
    p = RulePoller([rule], sent.append)
    p._detector = lambda _r: _Kql(lines)
    p._registry = _Registry()
    p.poll_once(rule)
    return sent
