"""ISO30 (#1741, R-C06): the older names of a VM's OTHER NIC, on an NSG the sweep reads for one NIC and that no
longer governs the other one, said at the gesture — never taken off.

INV1 (#1459) and INV2 (#1466) take off, on an NSG the release or `reset --from-azure` lists for one NIC, the pairs
named with another NIC's 128-bit mark (`_mates_iso_rules`). Under that NIC's older names — before SEC-H (6 or 8 hex of
SHA-1, `_older_rule_bases`) and before L24 (its NIC's name, `_legacy_rule_base`) — a rule proves nothing about whose
it is (two NICs met there): it stays, by decision (« Rien n'est retiré », 23/11). It stayed unsaid: `released` or
`swept`, nothing in the result, nothing in the log. It is said now — the NSG, the rule, the NIC it is named for, why
it stays and the gesture by hand —, in the result (`older_left`) and once in the log, the verdict unchanged
(`released`, `swept`): saying it as `failed`, as a NIC's own older names are, would turn the verdict partial and keep
the state (the question is put to the maintainer, ISO30's report). On the in-memory Azure (fake_azure.py): no Azure
call.
"""
from __future__ import annotations

import logging

from glorfindel.actions import AzureConnector

from .fake_azure import FakeAzure, key, nic_id, vm_id
from .test_invariants import _rule

DB = vm_id("rg-app1", "db")
NIC_A = nic_id("rg-app1", "db-nic-a")
NIC_B = nic_id("rg-app1", "db-nic-b")
NIC_C = nic_id("rg-app1", "db-nic-c")
_LOG = "glorfindel.providers.azure.older_names"


def _world(monkeypatch, b_governed: bool = False, b_bare: bool = False, third: bool = False):
    """db, two NICs (three with `third`): db-nic-a (and db-nic-c) on the app subnet, governed by its NSG nsg-subnet;
    db-nic-b on the data subnet, with an NSG of its own (nsg-b) — none with `b_bare` —, the data subnet without an
    NSG (it once had nsg-subnet: the customer took it off), or still with it (`b_governed`). Isolation by rules; no
    state (lost)."""
    monkeypatch.setenv("GLORFINDEL_QUARANTINE_NSG", "0")
    f = FakeAzure()
    s_nsg = f.add_nsg("rg-net", "nsg-subnet")
    b_nsg = None if b_bare else f.add_nsg("rg-app1", "nsg-b")
    app = f.add_subnet("rg-net", "vnet-hub", "app", s_nsg)
    data = f.add_subnet("rg-net", "vnet-hub", "data", s_nsg if b_governed else None)
    nics = [{"rg": "rg-app1", "name": "db-nic-a", "ips": ["10.0.0.4"], "subnet": app, "nsg": None},
            {"rg": "rg-app1", "name": "db-nic-b", "ips": ["10.0.1.4"], "subnet": data, "nsg": b_nsg}]
    if third:
        nics.append({"rg": "rg-app1", "name": "db-nic-c", "ips": ["10.0.0.6"], "subnet": app, "nsg": None})
    f.add_vm("rg-app1", "db", nics)
    c = AzureConnector(dry_run=False, read_only=False)
    c._network, c._compute = f.network, f.compute
    c._subscription_id = "s"
    c.recent_changes = lambda *a, **k: []
    return f, c, s_nsg


def _record(name, access, direction, src, dst, priority: int = 100) -> dict:
    from .fake_azure import _rule_record
    return _rule_record(_rule(name, priority, dict(access=access, direction=direction, source_address_prefix=src,
                                               destination_address_prefix=dst, destination_port_range="*")))


def _pair(f, nsg: str, base: str, priority: int = 100, ip: str = "10.0.1.4") -> list[str]:
    """A deny pair under `base` on `nsg`, aimed at `ip` (db-nic-b's)."""
    f._put_rule(f.nsgs[key(nsg)], _record(base, "Deny", "Inbound", "*", ip, priority))
    f._put_rule(f.nsgs[key(nsg)], _record(f"{base}-out", "Deny", "Outbound", ip, "*", priority))
    return [base, f"{base}-out"]


def _older_b() -> str:
    return AzureConnector()._older_rule_bases("glorfindel-iso", "db", "db-nic-b", NIC_B)[0]


def _legacy_b() -> str:
    return AzureConnector()._legacy_rule_base("glorfindel-iso", "db", "db-nic-b", NIC_B)


def _hashed_b() -> str:
    return AzureConnector()._placement_rule_bases("glorfindel-iso", "db", "db-nic-b", NIC_B)[0]


def _said(out: dict, name: str) -> list[str]:
    return [s for s in out.get("older_left") or [] if f"/{name} " in s]


def _logged(caplog, name: str) -> list[str]:
    return [r.getMessage() for r in caplog.records if r.name == _LOG and f"/{name} " in r.getMessage()]


# ── the release ────────────────────────────────────────────────────────────────────────────────

def test_the_release_says_an_older_name_of_another_nic_on_an_nsg_that_no_longer_governs_it(monkeypatch, caplog):
    """db-nic-b's pair under its name before SEC-H on nsg-subnet, read for db-nic-a, which no longer governs
    db-nic-b: on main, `released`, the pair left, nothing said. Said now, the verdict unchanged, the pair left."""
    caplog.set_level(logging.WARNING, logger=_LOG)
    f, c, s_nsg = _world(monkeypatch)
    names = _pair(f, s_nsg, _older_b())
    out = c.release_isolation(DB)
    assert out["status"] == "released", out
    for name in names:
        assert name in f.nsgs[key(s_nsg)]["rules"], "an older name is never taken off on its name alone"
        said = _said(out, name)
        assert len(said) == 1, out
        assert "db-nic-b" in said[0] and "nsg-subnet" in said[0] and "not proven" in said[0], said
        assert f"az network nsg rule delete -g rg-net --nsg-name nsg-subnet -n {name}" in said[0], said
        assert len(_logged(caplog, name)) == 1, caplog.records


def test_the_release_says_a_name_from_before_l24_of_another_nic(monkeypatch, caplog):
    """Its name before the NIC's hash (L24: the NIC's own name), the same: left, said once."""
    caplog.set_level(logging.WARNING, logger=_LOG)
    f, c, s_nsg = _world(monkeypatch)
    names = _pair(f, s_nsg, _legacy_b())
    out = c.release_isolation(DB)
    assert out["status"] == "released", out
    for name in names:
        assert name in f.nsgs[key(s_nsg)]["rules"]
        assert len(_said(out, name)) == 1, out
        assert len(_logged(caplog, name)) == 1


def test_the_release_still_takes_off_another_nics_pair_under_its_mark_and_never_says_it(monkeypatch):
    """INV1 unchanged: under db-nic-b's 128-bit mark, the pair is taken off — never said « left »."""
    f, c, s_nsg = _world(monkeypatch)
    names = _pair(f, s_nsg, _hashed_b())
    out = c.release_isolation(DB)
    assert out["status"] == "released", out
    for name in names:
        assert name not in f.nsgs[key(s_nsg)]["rules"]
        assert not _said(out, name), out


def test_an_nsg_that_still_governs_the_other_nic_is_left_to_its_own_pass(monkeypatch):
    """nsg-subnet still on db-nic-b's subnet: its older names there are db-nic-b's own pass's — judged and said
    there (`failed`, as before), never said a second time from db-nic-a's reading."""
    f, c, s_nsg = _world(monkeypatch, b_governed=True)
    names = _pair(f, s_nsg, _older_b())
    out = c.release_isolation(DB)
    assert out["status"] == "release_partial", out
    for name in names:
        assert name in f.nsgs[key(s_nsg)]["rules"]
        assert not _said(out, name), out
        assert sum(f"/{name} " in s for s in out["failed"]) == 1, out


def test_an_older_name_of_a_bare_nic_is_said_by_its_search_away_never_twice(monkeypatch):
    """db-nic-b bare (no NSG of its own, none on its subnet): its search away from it (D80, `_away_split`) judges
    its names before SEC-H on every NSG — said there, once; the one before L24, that search doesn't know, said here."""
    f, c, s_nsg = _world(monkeypatch, b_bare=True)
    older = _pair(f, s_nsg, _older_b())
    legacy = _pair(f, s_nsg, _legacy_b(), 101)
    out = c.release_isolation(DB)
    for name in older:
        assert name in f.nsgs[key(s_nsg)]["rules"]
        assert not _said(out, name), out
        assert sum(f"/{name} " in s for s in out["failed"]) == 1, out
    for name in legacy:
        assert name in f.nsgs[key(s_nsg)]["rules"]
        assert len(_said(out, name)) == 1, out


def test_an_nsg_read_for_two_nics_says_the_rule_once(monkeypatch, caplog):
    """nsg-subnet read for db-nic-a and for db-nic-c: db-nic-b's older name there, said once by the gesture."""
    caplog.set_level(logging.WARNING, logger=_LOG)
    f, c, s_nsg = _world(monkeypatch, third=True)
    names = _pair(f, s_nsg, _older_b())
    out = c.release_isolation(DB)
    assert out["status"] == "released", out
    for name in names:
        assert len(_said(out, name)) == 1, out
        assert len(_logged(caplog, name)) == 1


def test_a_release_with_nothing_of_the_kind_says_nothing(monkeypatch, caplog):
    caplog.set_level(logging.WARNING, logger=_LOG)
    f, c, s_nsg = _world(monkeypatch)
    out = c.release_isolation(DB)
    assert out == {"status": "released", "resource_id": DB}
    assert not [r for r in caplog.records if r.name == _LOG]


# ── reset --from-azure ─────────────────────────────────────────────────────────────────────────

def test_the_reset_says_an_older_name_of_another_nic_and_still_says_swept(monkeypatch, caplog):
    """The reset (INV2's share, `_mates_swept`) had the same silence: `swept`, the pair left. Said now, once,
    `swept` kept; its dry run (the preview) names it too, the log only at the gesture."""
    caplog.set_level(logging.WARNING, logger=_LOG)
    f, c, s_nsg = _world(monkeypatch)
    names = _pair(f, s_nsg, _older_b()) + _pair(f, s_nsg, _legacy_b(), 101)
    preview = c.sweep_vm_rules(DB, dry_run=True)
    assert all(len(_said(preview, n)) == 1 for n in names), preview
    assert not [r for r in caplog.records if r.name == _LOG], "a preview is no gesture"
    out = c.sweep_vm_rules(DB)
    assert out["status"] == "swept", out
    for name in names:
        assert name in f.nsgs[key(s_nsg)]["rules"]
        said = _said(out, name)
        assert len(said) == 1 and "db-nic-b" in said[0], out
        assert len(_logged(caplog, name)) == 1


def test_the_reset_still_takes_off_another_nics_pair_under_its_mark(monkeypatch):
    f, c, s_nsg = _world(monkeypatch)
    names = _pair(f, s_nsg, _hashed_b())
    out = c.sweep_vm_rules(DB)
    assert out["status"] == "swept", out
    for name in names:
        assert name not in f.nsgs[key(s_nsg)]["rules"]
        assert not _said(out, name), out


def test_the_reset_leaves_an_nsg_that_still_governs_the_other_nic_to_its_own_pass(monkeypatch):
    f, c, s_nsg = _world(monkeypatch, b_governed=True)
    names = _pair(f, s_nsg, _older_b())
    out = c.sweep_vm_rules(DB)
    assert out["status"] == "swept_partial", out
    for name in names:
        assert name in f.nsgs[key(s_nsg)]["rules"]
        assert not _said(out, name), out
        assert sum(f"/{name} " in s for s in out["failed"]) == 1, out


def test_the_reset_says_once_a_rule_on_an_nsg_read_for_two_nics(monkeypatch):
    f, c, s_nsg = _world(monkeypatch, third=True)
    names = _pair(f, s_nsg, _older_b())
    out = c.sweep_vm_rules(DB)
    assert out["status"] == "swept", out
    assert all(len(_said(out, n)) == 1 for n in names), out


# ── the CLI ────────────────────────────────────────────────────────────────────────────────────

def test_the_reset_preview_on_the_cli_shows_what_it_says(monkeypatch):
    """`glorfindel reset --from-azure` shows its preview: another NIC's older name shown « kept », like a perimeter
    block; nothing else to take off, nothing written, exit 0."""
    from click.testing import CliRunner

    from glorfindel import cli
    f, c, s_nsg = _world(monkeypatch)
    names = _pair(f, s_nsg, _older_b())
    monkeypatch.setattr("glorfindel.actions.AzureConnector", lambda **_k: c)
    result = CliRunner().invoke(cli.cli, ["reset", DB, "--from-azure", "--yes"])
    assert result.exit_code == 0, result.output
    for name in names:
        assert f"• kept rg-net/nsg-subnet/{name} left in place" in result.output, result.output
        assert name in f.nsgs[key(s_nsg)]["rules"]


def test_the_cli_release_with_nothing_else_to_lift_says_it_once(monkeypatch):
    """Review r1, 2: only db-nic-b's older pair on nsg-subnet, nothing of the VM's to lift: `glorfindel release`
    stops at « No active isolation » (`release_needed`) — on e10d886c, without a word of the pair. Said once now."""
    from click.testing import CliRunner

    from glorfindel import cli
    f, c, s_nsg = _world(monkeypatch)
    names = _pair(f, s_nsg, _older_b())
    monkeypatch.setattr("glorfindel.actions.AzureConnector", lambda **_k: c)
    result = CliRunner().invoke(cli.cli, ["release", DB, "--yes", "--door", "open"])
    assert result.exit_code == 0, result.output
    assert "No active isolation found on NSG" in result.output, result.output
    for name in names:
        assert result.output.count(f"• kept rg-net/nsg-subnet/{name} left in place") == 1, result.output
        assert name in f.nsgs[key(s_nsg)]["rules"]


# ── review r1 ──────────────────────────────────────────────────────────────────────────────────

def _namesakes(monkeypatch, ip: str = "10.0.0.6"):
    """db, three NICs: db-nic-a and rg-app1's db-nic on the app subnet (nsg-subnet), rg-x's db-nic on the data
    subnet (no NSG there, nsg-b of its own): two NICs of one short name in two groups — one name before L24."""
    monkeypatch.setenv("GLORFINDEL_QUARANTINE_NSG", "0")
    f = FakeAzure()
    s_nsg = f.add_nsg("rg-net", "nsg-subnet")
    app = f.add_subnet("rg-net", "vnet-hub", "app", s_nsg)
    data = f.add_subnet("rg-net", "vnet-hub", "data", None)
    f.add_vm("rg-app1", "db", [
        {"rg": "rg-app1", "name": "db-nic-a", "ips": ["10.0.0.4"], "subnet": app, "nsg": None},
        {"rg": "rg-x", "name": "db-nic", "ips": ["10.0.1.4"], "subnet": data, "nsg": f.add_nsg("rg-x", "nsg-b")},
        {"rg": "rg-app1", "name": "db-nic", "ips": ["10.0.0.6"], "subnet": app, "nsg": None}])
    c = AzureConnector(dry_run=False, read_only=False)
    c._network, c._compute = f.network, f.compute
    c._subscription_id = "s"
    c.recent_changes = lambda *a, **k: []
    base = AzureConnector()._legacy_rule_base("glorfindel-iso", "db", "db-nic", nic_id("rg-app1", "db-nic"))
    return f, c, s_nsg, _pair(f, s_nsg, base, ip=ip)


def test_the_release_never_says_left_a_rule_another_view_just_took_off(monkeypatch, caplog):
    """Review r1, 1: rg-app1's db-nic's pair before L24 on nsg-subnet — its own NSG, its own pass takes it off — is
    also rg-x's db-nic's older name there, read for db-nic-a. On e10d886c: taken off, yet said « left in place »
    with the command that would delete it. Now: taken off, never said."""
    caplog.set_level(logging.WARNING, logger=_LOG)
    f, c, s_nsg, names = _namesakes(monkeypatch)
    out = c.release_isolation(DB)
    assert out["status"] == "released", out
    for name in names:
        assert name not in f.nsgs[key(s_nsg)]["rules"], out
        assert not _said(out, name), out
        assert not _logged(caplog, name)


def test_the_reset_never_says_left_a_rule_another_view_just_took_off(monkeypatch):
    """The same world, `reset --from-azure` (its views' keys judged already, `seen`): taken off, never said."""
    f, c, s_nsg, names = _namesakes(monkeypatch)
    preview = c.sweep_vm_rules(DB, dry_run=True)
    out = c.sweep_vm_rules(DB)
    assert out["status"] == "swept", out
    for name in names:
        assert name not in f.nsgs[key(s_nsg)]["rules"], out
        assert not _said(preview, name) and not _said(out, name), (preview, out)


def test_the_verification_says_it_and_release_needed_says_it_once(monkeypatch, caplog):
    """Review r1, 2: the same pair alone. `verify_release` read nsg-subnet already: it says the pair (`older_left`),
    still verified, never in the log (a verification is no gesture: it also follows each release). `release_needed`
    — the CLI's and the queue's — says it once, in the log and to its caller; the pair stays."""
    from glorfindel.gestures import release_needed
    caplog.set_level(logging.WARNING)
    f, c, s_nsg = _world(monkeypatch)
    names = _pair(f, s_nsg, _older_b())
    verification = c.verify_release(DB)
    assert verification["verified"] is True, verification
    assert all(len(_said(verification, n)) == 1 for n in names), verification
    assert not [r for r in caplog.records if any(n in r.getMessage() for n in names)], "no gesture yet"
    said: list = []
    assert release_needed(c, DB, said=said) is False
    assert all(sum(f"/{n} " in s for s in said) == 1 for n in names), said
    assert all(sum(f"/{n} " in r.getMessage() for r in caplog.records) == 1 for n in names), caplog.records
    assert all(n in f.nsgs[key(s_nsg)]["rules"] for n in names)


def test_the_queue_release_with_nothing_else_to_lift_says_it_on_its_receipt(monkeypatch):
    """The queue (FS1b: the console's request) asks `release_needed` too: its receipt carries what it says."""
    from types import SimpleNamespace

    from glorfindel.queue_watch import QueueWatch
    f, c, s_nsg = _world(monkeypatch)
    names = _pair(f, s_nsg, _older_b())
    fake = SimpleNamespace(connector=c, _settle=lambda *a, **k: None)
    verdict, receipt, _, _ = QueueWatch._do_release_isolation(
        fake, SimpleNamespace(resource_id=DB, service="console", door="open"), None, {})
    assert verdict == "done" and receipt["status"] == "nothing_to_release", receipt
    assert all(len(_said(receipt, n)) == 1 for n in names), receipt


def test_a_nic_out_of_the_quarantine_has_its_older_name_said_once(monkeypatch):
    """Review r1, 3: app's two NICs in one quarantine; app-nic2's own NSG deleted, it stays there; app-nic1 goes
    back to its NSG. app-nic1's pair before SEC-H on the quarantine, not proven its own: judged by its way out
    (`failed`), never said a second time (`older_left`). Green on e10d886c too: a NIC in quarantine has no view
    (`_nic_nsg_views`: no `nsg_name`), the release's views never read the quarantine — only the way out does. The
    keys that way judges are now None in `found` (never said) all the same: this test holds it if views change."""
    from .test_reset_left_quarantine import _app_in_quarantine, _put
    f, c, app, one, two, q, _, own = _app_in_quarantine(monkeypatch)
    base = AzureConnector()._older_rule_bases("glorfindel-iso", "app", "app-nic1", one)[0]
    _put(f, q, base, 120, "Deny", "Inbound", "*", "10.0.0.11")
    _put(f, q, f"{base}-out", 120, "Deny", "Outbound", "10.0.0.11", "*")
    f.nsgs.pop(key(own[two]))
    out = c.release_isolation(app)
    assert out["status"] == "release_partial", out
    assert key(f.nics[key(one)]["nsg"]) == key(own[one]) and "quarantine" in f.nics[key(two)]["nsg"]
    for name in (base, f"{base}-out"):
        assert name in f.nsgs[key(q)]["rules"]
        assert sum(f"/{name} " in s for s in out["failed"] + out.get("older_left", [])) == 1, out


# ── review r2 ──────────────────────────────────────────────────────────────────────────────────

def test_a_name_before_l24_on_an_nsg_that_still_governs_the_other_nic_is_never_said(monkeypatch, caplog):
    """Review r2, 1: nsg-subnet still on db-nic-b's subnet; db-nic-b's pair before L24 there, aimed at an address
    foreign to it — neither its own (its pass), nor unproven (names before SEC-H only): no view marks it judged.
    Read for db-nic-a, that NSG still governs db-nic-b: never said « on an NSG that no longer governs it » — not by
    the release, not by its verification, not by the reset, nor in the log; the pair stays (M480)."""
    caplog.set_level(logging.DEBUG)
    f, c, s_nsg = _world(monkeypatch, b_governed=True)
    names = _pair(f, s_nsg, _legacy_b(), ip="10.0.9.9")
    outs = [c.verify_release(DB), c.release_isolation(DB), c.sweep_vm_rules(DB, dry_run=True), c.sweep_vm_rules(DB)]
    for name in names:
        assert name in f.nsgs[key(s_nsg)]["rules"], outs
        assert not any(_said(out, name) for out in outs), outs
        assert not [r for r in caplog.records if "no longer governs" in r.getMessage()], caplog.records


def test_namesakes_a_pair_aimed_elsewhere_is_said_once_never_taken(monkeypatch):
    """Review r2, note 2: the name before L24 that rg-x's db-nic and rg-app1's db-nic share, aimed at an address of
    neither, on nsg-subnet (which governs rg-app1's, not rg-x's): whose it is, nothing proves. It stays, said once
    as rg-x's « not proven to be this VM's » — never silenced: rg-app1's db-nic's own pass says nothing of a name
    before L24 aimed elsewhere (R-C06, « Reste »)."""
    f, c, s_nsg, names = _namesakes(monkeypatch, ip="10.0.9.9")
    out = c.release_isolation(DB)
    assert out["status"] == "released", out
    for name in names:
        assert name in f.nsgs[key(s_nsg)]["rules"], out
        said = _said(out, name)
        assert len(said) == 1 and "not proven" in said[0], out
