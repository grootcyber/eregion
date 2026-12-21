"""QPR1 (#2153; measured on the bench on 21/12/2026, the maintainer's decision of the same day): our quarantine NSG
laid out in Azure's range of priorities, 100-4096 — Azure refused a rule at 90, « Allowed range 100-4096 ».

The layout decided: inbound, the denies one isolation withholds (ISO10b) at 100-119, the forensic allow at 120,
deny everything at 130; outbound unchanged, deny everything at 100, Azure's DNS at 110, IMDS at 111. A quarantine
laid out before (deny-all in at 100, no forensic rule: Azure always refused it) reads intact, the forensic sources
cut there, and is rewritten in place at its next application.

The isolations run on the in-memory Azure (tests/unit/fake_azure.py), which spares no rule its range any more and
refuses an NSG written whole with a rule out of it: no cloud call, no model call. Every assertion reads what the
world lets through, what was written or what is said — never a marker of the code (A0).
"""
from __future__ import annotations

import logging

import pytest

from glorfindel import config
from glorfindel.actions import AzureConnector
from glorfindel.providers.azure import quarantine_layout
from glorfindel.providers.azure.forensic_withhold import WITHHELD_PRIORITIES
from glorfindel.providers.azure.quarantine_layout import (
    _opens_quarantine, QUARANTINE_FORENSIC_PRIORITY, QUARANTINE_IN_PRIORITY, QUARANTINE_OUT_PRIORITY,
    QUARANTINE_PLATFORM_RULES,
)

from .fake_azure import PRIORITY_MAX, PRIORITY_MIN, FakeAzure, _nsg_allows, vm_id

WEB, DB = vm_id("rg-app", "web"), vm_id("rg-app", "db")
WEB_IP, DB_IP = "10.0.0.4", "10.0.0.5"
FORENSIC = "198.51.100.7"            # within the declared 198.51.100.0/28
OTHER = "198.51.100.3"               # another forensic host of the same prefix
STRANGER = "203.0.113.9"
DECLARED = ("isolation:\n  quarantine_nsg: true\n  forensic_sources: [\"198.51.100.0/28\"]\n"
            "  forensic_ports: [22]\n")
UNDECLARED = "isolation:\n  quarantine_nsg: true\n"
DENY_IN, FORENSIC_RULE = "glorfindel-quarantine-deny-in", "glorfindel-quarantine-forensic-in"


@pytest.fixture
def world(tmp_path, monkeypatch):
    """web and db on one subnet, no NSG of their own: an isolation puts them in the region's quarantine. The
    configuration declares the forensic sources; `declare(False)` takes them off, `declare(True)` puts them back."""
    monkeypatch.delenv("GLORFINDEL_QUARANTINE_NSG", raising=False)
    cfg = tmp_path / "glorfindel-config.yaml"
    cfg.write_text(DECLARED)
    monkeypatch.setattr(config, "_DEFAULT_PATHS", [cfg])
    monkeypatch.setattr(quarantine_layout, "_LEGACY_SAID", set())
    f = FakeAzure()
    subnet = f.add_subnet("rg-net", "vnet-hub", "app", None)
    for name, ip in (("web", WEB_IP), ("db", DB_IP)):
        f.add_vm("rg-app", name, [{"rg": "rg-app", "name": f"{name}-nic", "ips": [ip], "subnet": subnet,
                                   "nsg": None}])
    c = AzureConnector(dry_run=False, read_only=False)
    c._network, c._compute = f.network, f.compute
    c._subscription_id = "s"
    c.recent_changes = lambda *a, **k: []

    def declare(on: bool) -> None:
        cfg.write_text(DECLARED if on else UNDECLARED)
    return f, c, declare


def _quarantine(f) -> dict:
    [q] = [n for n in f.nsgs.values() if n["id"].rsplit("/", 1)[-1].startswith("nsg-glorfindel-quarantine")]
    return q


def _in(f, src: str, dst: str, port: int = 22) -> bool:
    """Does the quarantine let `src` reach `dst` on `port`, as Azure evaluates it."""
    return _nsg_allows(_quarantine(f), "in", src, dst, port)


def _target(c, vm: str) -> dict:
    (t,) = c._get_vm_nic_targets("rg-app", vm, allow_no_nsg=True)
    return t


def _lay_out_before_qpr1(f) -> None:
    """What a Glorfindel before QPR1 left: its deny-all in at 100, no forensic rule (Azure refused it at 90)."""
    rules = _quarantine(f)["rules"]
    rules.pop(FORENSIC_RULE, None)
    rules[DENY_IN]["priority"] = 100


def _writes(f, since: int) -> list[tuple[str, str]]:
    """The writes on the quarantine NSG since `since` in the fake's journal: (op, rule)."""
    q = _quarantine(f)["id"].lower()
    return [(e["op"], e.get("rule", "")) for e in f.journal[since:]
            if e.get("nsg") == q and e["op"] in ("rule.write", "rule.delete", "nsg.write")]


# ── the layout ────────────────────────────────────────────────────────────────────────────────────────────────


def test_the_layout_holds_in_azures_range_each_priority_once_per_direction():
    """Every priority of the quarantine in 100-4096 (measured, M4); in each direction no two rules at one priority
    (Azure refuses the second, SecurityRuleConflict). The withheld denies come before the forensic allow, which
    comes before the deny-all in."""
    inbound = [*WITHHELD_PRIORITIES, QUARANTINE_FORENSIC_PRIORITY, QUARANTINE_IN_PRIORITY]
    outbound = [QUARANTINE_OUT_PRIORITY, *(p for _, p, _ in QUARANTINE_PLATFORM_RULES)]
    for side in (inbound, outbound):
        assert all(PRIORITY_MIN <= p <= PRIORITY_MAX for p in side), side
        assert len(set(side)) == len(side), side
    assert max(WITHHELD_PRIORITIES) < QUARANTINE_FORENSIC_PRIORITY < QUARANTINE_IN_PRIORITY
    assert len(WITHHELD_PRIORITIES) == 20


def test_the_written_quarantine_follows_the_decided_layout(world):
    """The rules the isolation writes, read on the NSG: inbound 100-119 (withheld), 120 (forensic), 130 (deny-all);
    outbound 100 (deny-all), 110 (DNS), 111 (IMDS) — the maintainer's decision of 21/12."""
    f, c, _ = world
    assert c.isolate_withholding(WEB, [FORENSIC])["status"] == "isolated"
    rules = _quarantine(f)["rules"].values()
    by_dir = {d: sorted(r["priority"] for r in rules if r["direction"].lower() == d) for d in ("inbound", "outbound")}
    [withheld] = [p for p in by_dir["inbound"] if p < 120]
    assert 100 <= withheld <= 119
    assert [p for p in by_dir["inbound"] if p >= 120] == [120, 130]
    assert by_dir["outbound"] == [100, 110, 111]


# ── an isolation with forensic sources, on the fake that spares nothing ──────────────────────────────────────────


def test_a_new_quarantine_with_forensic_sources_isolates(world):
    """The quarantine NSG made with its rules (a new one, written whole): Azure takes it — no rule out of range.
    The forensic source reaches its port, not another; any other address is cut."""
    f, c, _ = world
    out = c.isolate_vm(WEB)
    assert out["status"] == "isolated", out
    assert _target(c, "web").get("quarantine")
    assert _in(f, FORENSIC, WEB_IP) and _in(f, OTHER, WEB_IP)
    assert not _in(f, FORENSIC, WEB_IP, 80)                  # its ports only
    assert not _in(f, STRANGER, WEB_IP) and not _in(f, STRANGER, WEB_IP, 80)
    assert c.verify_isolation(WEB)["verified"]


def test_an_existing_quarantine_takes_the_forensic_rule(world):
    """The quarantine made without forensic sources, then the configuration declares them: the next isolation
    writes the forensic rule into the existing NSG (a rule written alone, judged by its range)."""
    f, c, declare = world
    declare(False)
    assert c.isolate_vm(WEB)["status"] == "isolated"
    assert not _in(f, FORENSIC, WEB_IP)
    declare(True)
    since = len(f.journal)
    assert c.isolate_vm(DB)["status"] == "isolated"
    assert ("rule.write", FORENSIC_RULE) in _writes(f, since)
    assert _in(f, FORENSIC, WEB_IP) and _in(f, FORENSIC, DB_IP)
    assert not _in(f, STRANGER, DB_IP)


def test_a_withheld_source_is_cut_its_deny_between_100_and_119(world):
    """ISO10b on the new layout: the signal's forensic address withdrawn from web's isolation, its deny in 100-119,
    before the forensic allow — cut from web, still let in to db, the other forensic host still let in to web."""
    f, c, _ = world
    out = c.isolate_withholding(WEB, [FORENSIC])
    c.isolate_vm(DB)
    assert out["status"] == "isolated" and not out["forensic_withheld"]["not_withdrawn"]
    [deny] = [r for n, r in _quarantine(f)["rules"].items() if n.startswith("glorfindel-quarantine-withheld-")]
    assert 100 <= deny["priority"] <= 119
    assert not _in(f, FORENSIC, WEB_IP)
    assert _in(f, OTHER, WEB_IP) and _in(f, FORENSIC, DB_IP)


# ── what opens the quarantine, by direction ───────────────────────────────────────────────────────────────────


def _rule(direction: str, priority, access: str = "Allow"):
    return type("R", (), {"direction": direction, "priority": priority, "access": access})()


@pytest.mark.parametrize("direction, priority, opens", [
    ("Inbound", 125, True),      # between the forensic allow and the deny-all in: evaluated before it
    ("Inbound", 130, True),
    ("Inbound", 131, False),
    ("Outbound", 111, True),     # before the deny of IMDS
    ("Outbound", 112, False),    # after every outbound deny of ours
    ("Outbound", 125, False),
    ("Inbound", None, True),     # a priority that does not read opens
    ("Outbound", "x", True),
])
def test_an_allow_opens_by_its_direction(direction, priority, opens):
    assert _opens_quarantine(_rule(direction, priority)) is opens
    assert _opens_quarantine(_rule(direction, priority, "Deny")) is False


def test_an_inbound_allow_before_the_deny_all_reads_altered_and_goes(world):
    """An inbound allow added by hand at 125, after our forensic allow and before our deny-all in: it lets its
    source in. Read « altered », taken off at the next application; the source cut again."""
    f, c, _ = world
    c.isolate_vm(WEB)
    f._put_rule(_quarantine(f), {"name": "hand-allow", "priority": 125, "direction": "Inbound", "access": "Allow",
                                 "protocol": "*", "source_address_prefix": STRANGER, "destination_address_prefix": "*",
                                 "source_port_range": "*", "destination_port_range": "*"})
    assert _in(f, STRANGER, WEB_IP)
    t = _target(c, "web")
    status, diff = c._quarantine_state(t["quarantine"], {})
    assert status == "altered" and "hand-allow" in diff
    c.isolate_vm(DB)
    assert "hand-allow" not in _quarantine(f)["rules"] and not _in(f, STRANGER, WEB_IP)


def test_an_outbound_allow_after_our_denies_stays(world):
    """An outbound allow at 125 comes after every outbound deny of ours (100, 110, 111): it lets nothing out.
    Read intact, left alone by the next application."""
    f, c, _ = world
    c.isolate_vm(WEB)
    f._put_rule(_quarantine(f), {"name": "policy-allow-out", "priority": 125, "direction": "Outbound",
                                 "access": "Allow", "protocol": "*", "source_address_prefix": "*",
                                 "destination_address_prefix": STRANGER, "source_port_range": "*",
                                 "destination_port_range": "*"})
    assert c._quarantine_state(_target(c, "web")["quarantine"], {}) == ("ok", [])
    c.isolate_vm(DB)
    assert "policy-allow-out" in _quarantine(f)["rules"]


# ── a quarantine laid out before QPR1 ─────────────────────────────────────────────────────────────────────────


def test_a_quarantine_laid_out_before_reads_intact_the_forensic_sources_cut(world, caplog):
    """Its deny-all in at 100 comes before everything: intact, no false alert — the verification, the read of
    every quarantine (the reassertion's), the block check all say it holds, the forensic sources cut there.
    Said once, a note in the log, never a warning."""
    f, c, _ = world
    c.isolate_vm(WEB)
    _lay_out_before_qpr1(f)
    assert not _in(f, FORENSIC, WEB_IP) and not _in(f, STRANGER, WEB_IP)
    t = _target(c, "web")
    with caplog.at_level(logging.INFO):
        assert c._quarantine_state(t["quarantine"], {}) == ("ok", [])
        assert c.verify_isolation(WEB)["verified"]
        [read] = c.find_altered_quarantines()
    assert read["status"] == "ok" and not read["diff"]
    assert c._quarantine_blocks(t["quarantine"], FORENSIC, {}, t, WEB) == "blocks"
    notes = [r for r in caplog.records if "before QPR1" in r.getMessage()]
    assert len(notes) == 1 and notes[0].levelno == logging.INFO


def test_a_quarantine_laid_out_before_is_rewritten_in_place(world):
    """Its next application rewrites it to the new layout, by the same names: the deny-all in moved to 130, the
    forensic rule written — nothing else written, nothing taken off. Then the forensic source reaches its port,
    any other address stays cut."""
    f, c, _ = world
    c.isolate_vm(WEB)
    _lay_out_before_qpr1(f)
    since = len(f.journal)
    assert c.isolate_vm(DB)["status"] == "isolated"
    assert sorted(_writes(f, since)) == [("rule.write", DENY_IN), ("rule.write", FORENSIC_RULE)]
    rules = _quarantine(f)["rules"]
    assert rules[DENY_IN]["priority"] == 130 and rules[FORENSIC_RULE]["priority"] == 120
    assert _in(f, FORENSIC, WEB_IP) and _in(f, FORENSIC, DB_IP)
    assert not _in(f, STRANGER, WEB_IP) and not _in(f, STRANGER, DB_IP)
    assert c._quarantine_state(_target(c, "web")["quarantine"], {}) == ("ok", [])


def test_a_quarantine_laid_out_before_with_a_hand_allow_reads_altered(world):
    """An allow added by hand at 115, behind the old deny-all in at 100: it lets nothing in today, but the
    rewrite to 130 would put it first. Read « altered » by caution (a written limit); the next application takes
    it off before it moves the deny."""
    f, c, _ = world
    c.isolate_vm(WEB)
    _lay_out_before_qpr1(f)
    f._put_rule(_quarantine(f), {"name": "hand-allow", "priority": 115, "direction": "Inbound", "access": "Allow",
                                 "protocol": "*", "source_address_prefix": STRANGER, "destination_address_prefix": "*",
                                 "source_port_range": "*", "destination_port_range": "*"})
    status, diff = c._quarantine_state(_target(c, "web")["quarantine"], {})
    assert status == "altered" and diff == ["hand-allow"]
    since = len(f.journal)
    c.isolate_vm(DB)
    assert _writes(f, since)[0] == ("rule.delete", "hand-allow")
    assert not _in(f, STRANGER, WEB_IP)
