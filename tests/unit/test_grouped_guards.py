"""BLK2b2 (#1822): the grouped pair's guards and its reprises — behind its switch, off.

docs/design/blocage-groupe.md §16, Jonathan's decisions of 07/12, glorfindel/providers/azure/grouped_guards.py,
glorfindel/reassert_grouped.py, glorfindel/response/grouped_cards.py, glorfindel/grouped_host.py:
- off, nothing changes: the host's authority mark (`grouped_host`) touches no pair per address;
- BLK2-Q2: a pair someone turned into an allow is never written over by an addition — the address goes under
  the second name, alone, said (`turned`, M2573); the reassertion alone puts it back to a deny;
- BLK2-Q3: an address with no entry, kept (M2574), said on one card per set with both gestures; the sweep keeps
  the pair's other addresses (M2594);
- BLK2-Q5: on a host with no live watch, an address unknown here refuses the grouped gesture (M2575), said with
  the watch's command and `--merge-azure-list`; the lift and the reset keep it;
- BLK2-Q6: a member whose deny is not on Azure, judged again: refused, abandoned, its card (M2593);
- the pair's right is the pair's (M2589), said on the card; a placement cut off is taken up;
- a NIC now another VM's is never written (M2590); a half alone is never rewritten by a lift (M5566);
- the readiness judges at the pair's own number; the check reads the pair's content.

On the in-memory Azure (fake_azure.py); the oracle is the fake's rules, the state on disk and the cards. Documentation
addresses (RFC 5737). No Azure, no model.
"""
from __future__ import annotations

import copy
from datetime import datetime, timezone

import pytest

from glorfindel import escalations, readiness
from glorfindel.config import AutonomyConfig
from glorfindel.providers.azure import grouped_names
from glorfindel.providers.azure.grouped_guards import AwayFromTheWatch

from . import test_grouped_block as _g
from .fake_azure import Crash, key, nic_id
from .test_grouped_block import (A, B, C, NIC_IP, WEB, WEB_NIC, X, _c_of, _entries, _names, _pair, _put, _rule,
                                 _rules, _sides, _world)

home, grouped = _g.home, _g.grouped                # the fixtures: `home` autouse, the switch on
WHERE = "rg-app/web"
PRIVATE = "10.1.2.3"                               # a private range: refused by the protection (SEC2)
NOW = datetime.now(timezone.utc).isoformat()


def _turn(f, nsg, rule: dict | None = None) -> None:
    """Someone turns the pair's inbound rule into an allow."""
    (rule or _pair(f, nsg)[0])["access"] = "Allow"


def _cards(kind: str) -> list[dict]:
    return [e for e in escalations.pending() if e.get("escalation_type") == kind]


def _act():
    readiness.record_assessment(readiness._verdict("web", []), WEB)
    return AutonomyConfig(default="non_disruptive")


def _second():
    second = _names()[1]
    return _rules_of(second), _rules_of(f"{second}-out")


def _rules_of(name):
    return _FAKE["f"].nsgs[_FAKE["nsg"]]["rules"].get(name)


_FAKE: dict = {}


def _w():
    f, c, nsg, s_nsg, chaos = _world()
    _FAKE.update(f=f, nsg=key(nsg))
    return f, c, nsg, s_nsg, chaos


# ── Off: nothing changes ────────────────────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("host", ["", "away", "merge"])
def test_off_the_hosts_mark_changes_no_pair_per_address(host):
    f, c, nsg, _, _ = _w()
    c.grouped_host = host
    assert c.block_suspicious_ip(A, WEB)["status"] == "blocked"
    assert c.block_suspicious_ip(B, WEB)["status"] == "blocked"
    names = [n for n in _rules(f, nsg) if n.startswith("glorfindel-")]
    assert names and not any(grouped_names.is_grouped_name(n) for n in names), names
    assert c.unblock_ip(A, WEB)["status"] == "unblocked"
    assert c.sweep_vm_rules(WEB) is not None
    assert not [n for n in _rules(f, nsg) if n.startswith("glorfindel-")]


# ── BLK2-Q2: a pair turned, never written over by an addition ───────────────────────────────────────────

def test_a_turned_pair_is_passed_over_the_address_goes_under_the_second_name_alone(grouped):
    f, c, nsg, _, _ = _w()
    c.block_suspicious_ip(A, WEB)
    c.block_suspicious_ip(B, WEB)
    assert _sides(_pair(f, nsg)[0], "source") == {A, B}           # not turned: B enters the first pair
    _turn(f, nsg)
    out = c.block_suspicious_ip(C, WEB)
    assert out["status"] == "blocked", out
    inb, outb = _pair(f, nsg)
    assert inb["access"] == "Allow" and _sides(inb, "source") == {A, B} and outb["access"] == "Deny"
    s_in, s_out = _second()
    assert _sides(s_in, "source") == {C} and _sides(s_out, "destination") == {C}
    assert s_in["access"] == s_out["access"] == "Deny"
    assert out["turned"] == [{"nsg": "rg-app/nsg-web", "rule": _names()[0], "addresses": [A, B]}]
    assert "BLK2-Q2" in out["note"] and [p["rule"] for p in _entries()[C]["placements"]] == [_names()[1]]


def test_both_pairs_turned_nothing_is_written(grouped):
    f, c, nsg, _, _ = _w()
    c.block_suspicious_ip(A, WEB)
    _turn(f, nsg)
    c.block_suspicious_ip(B, WEB)
    _turn(f, nsg, _second()[0])
    before = copy.deepcopy(_rules(f, nsg))
    with pytest.raises(RuntimeError, match="BLK2-Q2"):
        c.block_suspicious_ip(C, WEB)
    assert _rules(f, nsg) == before and C not in _entries()


def test_the_reassertion_alone_puts_a_turned_pair_back(grouped):
    from glorfindel.response.block_intent import is_putting_back, putting_back
    f, c, nsg, _, _ = _w()
    c.block_suspicious_ip(A, WEB)
    c.block_suspicious_ip(B, WEB)
    _turn(f, nsg)
    assert not is_putting_back()
    with putting_back():
        assert is_putting_back()
        c.block_suspicious_ip(A, WEB)
    assert not is_putting_back()
    inb, _ = _pair(f, nsg)
    assert inb["access"] == "Deny" and _sides(inb, "source") == {A, B}
    assert _second() == (None, None)


def test_the_reassertion_of_a_turned_pair_end_to_end(grouped):
    from glorfindel.reassert import _reassert_block
    f, c, nsg, _, _ = _w()
    c.block_suspicious_ip(A, WEB)
    c.block_suspicious_ip(B, WEB)
    _turn(f, nsg)
    report: list[dict] = []
    _reassert_block(c, _act(), "web", A, report, ref=WEB)
    assert [r["outcome"] for r in report] == ["reapplied"], report
    inb, _ = _pair(f, nsg)
    assert inb["access"] == "Deny" and _sides(inb, "source") == {A, B}
    assert _second() == (None, None)


# ── BLK2-Q3: an address with no entry, kept, on its card ───────────────────────────────────────────────

def test_an_address_with_no_entry_is_kept_in_both_rules_and_said_on_one_card(grouped):
    f, c, nsg, _, _ = _w()
    c.block_suspicious_ip(A, WEB)
    _pair(f, nsg)[0]["source_address_prefixes"] = [A, X]
    out = c.block_suspicious_ip(B, WEB)
    assert _sides(_pair(f, nsg)[0], "source") == {A, B, X}
    assert _sides(_pair(f, nsg)[1], "destination") == {A, B, X}
    assert out["foreign"] == [X]
    cards = _cards("rule_left")
    assert len(cards) == 1 and cards[0]["signal_id"].startswith("grouped-foreign-")
    steps = cards[0]["suggested_steps"]
    assert f"Take it off: glorfindel unblock {X} {WHERE} --yes" in steps
    assert f"Adopt it: glorfindel block {X} {WHERE} --yes" in steps
    c.block_suspicious_ip(C, WEB)                                   # the same set: never a second card
    assert len(_cards("rule_left")) == 1


def test_a_lift_keeps_the_address_with_no_entry_and_says_it(grouped):
    f, c, nsg, _, _ = _w()
    c.block_suspicious_ip(A, WEB)
    _pair(f, nsg)[0]["source_address_prefixes"] = [A, X]
    c.block_suspicious_ip(B, WEB)
    out = c.unblock_ip(A, WEB)
    assert out["status"] == "unblocked" and out["foreign"] == [X], out
    assert _sides(_pair(f, nsg)[0], "source") == {B, X} and _sides(_pair(f, nsg)[1], "destination") == {B, X}
    assert len(_cards("rule_left")) == 1


def test_the_sweep_keeps_the_pairs_other_addresses(grouped):
    from glorfindel.response.state import _clear_block_state
    f, c, nsg, _, _ = _w()
    c.block_suspicious_ip(A, WEB)
    c.block_suspicious_ip(B, WEB)
    _clear_block_state(WEB, A)
    _clear_block_state(WEB, B)
    c.unblock_ip(A, WEB)
    assert _sides(_pair(f, nsg)[0], "source") == {B} and _sides(_pair(f, nsg)[1], "destination") == {B}


# ── BLK2-Q5: the watch is the authority ─────────────────────────────────────────────────────────────────

def test_away_an_address_unknown_here_refuses_the_grouped_block(grouped):
    from glorfindel.response.state import _clear_block_state
    f, c, nsg, _, _ = _w()
    c.block_suspicious_ip(A, WEB)
    _clear_block_state(WEB, A)                     # A is the watch's, elsewhere: this host's state doesn't know it
    before = copy.deepcopy(_rules(f, nsg))
    c.grouped_host = "away"
    with pytest.raises(AwayFromTheWatch) as exc:
        c.block_suspicious_ip(B, WEB)
    words = str(exc.value)
    assert A in words and "docker exec -it eregion-watch glorfindel" in words and "--merge-azure-list" in words
    assert _rules(f, nsg) == before and B not in _entries()


def test_merge_writes_the_union_and_says_it(grouped):
    from glorfindel.response.state import _clear_block_state
    f, c, nsg, _, _ = _w()
    c.block_suspicious_ip(A, WEB)
    _clear_block_state(WEB, A)
    c.grouped_host = "merge"
    out = c.block_suspicious_ip(B, WEB)
    assert out["status"] == "blocked" and out["merged"] == [A], out
    assert _sides(_pair(f, nsg)[0], "source") == {A, B} and "--merge-azure-list" in out["note"]


def test_away_an_unknown_address_in_the_second_names_outbound_alone_refuses_too(grouped):
    f, c, nsg, _, _ = _w()
    c.block_suspicious_ip(A, WEB)                  # known here
    _put(f, "rg-app", "nsg-web", f"{_names()[1]}-out", _rule(300, "Deny", NIC_IP, X, direction="Outbound"))
    c.grouped_host = "away"
    with pytest.raises(AwayFromTheWatch, match=X):
        c.block_suspicious_ip(B, WEB)


def test_away_a_host_that_knows_every_address_writes(grouped):
    f, c, nsg, _, _ = _w()
    c.block_suspicious_ip(A, WEB)
    c.grouped_host = "away"
    assert c.block_suspicious_ip(B, WEB)["status"] == "blocked"
    assert _sides(_pair(f, nsg)[0], "source") == {A, B}


def test_away_the_lift_keeps_an_address_unknown_here(grouped):
    from glorfindel.response.state import _clear_block_state
    f, c, nsg, _, _ = _w()
    c.block_suspicious_ip(A, WEB)
    c.block_suspicious_ip(B, WEB)
    _clear_block_state(WEB, B)
    c.grouped_host = "away"
    out = c.unblock_ip(A, WEB)
    assert out["status"] != "unblocked", out
    assert any("--merge-azure-list" in w and B in w for w in out["failed"]), out
    assert _sides(_pair(f, nsg)[0], "source") == {A, B}


def test_away_the_reset_keeps_a_pair_with_an_address_unknown_here(grouped):
    from glorfindel.response.state import _clear_block_state
    f, c, nsg, _, _ = _w()
    c.block_suspicious_ip(A, WEB)
    c.block_suspicious_ip(B, WEB)
    _clear_block_state(WEB, B)
    c.grouped_host = "away"
    out = c.sweep_vm_rules(WEB)
    assert _pair(f, nsg)[0] is not None and _pair(f, nsg)[1] is not None
    assert "BLK2-Q5" in str(out)
    c.grouped_host = ""                            # the watch's host: the reset takes it
    c.sweep_vm_rules(WEB)
    assert _pair(f, nsg) == (None, None)


def test_the_mark_of_the_host(monkeypatch):
    from types import SimpleNamespace

    from glorfindel import grouped_host
    monkeypatch.setattr(grouped_host, "watch_here", lambda: True)
    assert grouped_host.mark(SimpleNamespace(), merge=True).grouped_host == ""
    monkeypatch.setattr(grouped_host, "watch_here", lambda: False)
    assert grouped_host.mark(SimpleNamespace()).grouped_host == "away"
    assert grouped_host.mark(SimpleNamespace(), merge=True).grouped_host == "merge"
    assert grouped_host.mark(SimpleNamespace(), watched=True).grouped_host == ""


@pytest.mark.parametrize("command", ["block", "unblock"])
def test_the_cli_offers_the_union(command):
    from click.testing import CliRunner

    from glorfindel.cli import cli
    out = CliRunner().invoke(cli, [command, "--help"])
    assert out.exit_code == 0 and "--merge-azure-list" in out.output


# ── BLK2-Q6: judged again before it is written ─────────────────────────────────────────────────────────

def test_a_member_whose_deny_is_gone_and_now_refused_is_abandoned_with_its_card(grouped):
    from glorfindel.response.state import _save_block_state
    f, c, nsg, _, _ = _w()
    c.block_suspicious_ip(A, WEB)
    placed = [dict(p) for p in _entries()[A]["placements"]]
    _save_block_state("web", PRIVATE, WEB, nsg="rg-app/nsg-web", nsg_scope="nic", rule=_names()[0], scoped=True,
                      placements=placed)
    out = c.block_suspicious_ip(C, WEB)
    assert out["status"] == "blocked" and out["abandoned"] == [PRIVATE], out
    assert _sides(_pair(f, nsg)[0], "source") == {A, C} and _sides(_pair(f, nsg)[1], "destination") == {A, C}
    assert PRIVATE not in _entries()
    cards = _cards("protected_block")
    assert len(cards) == 1 and cards[0]["action_params"] == {"ip": PRIVATE} and "BLK2-Q6" in cards[0]["reason"]


# ── The pair's right is the pair's (§4) ────────────────────────────────────────────────────────────────

def _gone(f, nsg) -> None:
    for n in (_names()[0], f"{_names()[0]}-out"):
        _rules(f, nsg).pop(n, None)


@pytest.mark.parametrize("spent", [True, False], ids=["spent", "witness"])
def test_the_pairs_right_is_spent_by_another_address(grouped, spent):
    from glorfindel.reassert import _reassert_block
    from glorfindel.response.state import _update_block_entry
    f, c, nsg, _, _ = _w()
    c.block_suspicious_ip(A, WEB)
    c.block_suspicious_ip(B, WEB)
    if spent:
        _update_block_entry(WEB, A, reasserted_at=NOW)
    _gone(f, nsg)
    report: list[dict] = []
    _reassert_block(c, _act(), "web", B, report, ref=WEB)
    if spent:
        assert [r["outcome"] for r in report] == ["escalated"], report
        assert "put back once already" in report[0]["detail"] and A in report[0]["detail"]
        assert _pair(f, nsg) == (None, None)
    else:
        assert [r["outcome"] for r in report] == ["reapplied"], report
        assert _sides(_pair(f, nsg)[0], "source") == {A, B}


def test_the_card_of_a_grouped_address_names_its_pair(grouped):
    from glorfindel.reassert import _reassert_block
    f, c, nsg, _, _ = _w()
    c.block_suspicious_ip(A, WEB)
    c.block_suspicious_ip(B, WEB)
    _gone(f, nsg)
    report: list[dict] = []
    _reassert_block(c, None, "web", A, report, ref=WEB)
    assert [r["outcome"] for r in report] == ["escalated"], report
    assert f"Its grouped pair holds {A}, {B}: what is done to the pair reaches each of them" in report[0]["detail"]


# ── A placement cut off, taken up ──────────────────────────────────────────────────────────────────────

def _cut(c, chaos, ip=B) -> None:
    chaos.arm("rule.write", "after", chaos.seen.get(("rule.write", "after"), 0) + 1, Crash("cut"))
    with pytest.raises(Crash):
        c.block_suspicious_ip(ip, WEB)
    assert _entries()[ip].get("placing_at")


def test_a_placement_cut_off_is_finished_once(grouped):
    from glorfindel.reassert import _reassert_block
    f, c, nsg, _, chaos = _w()
    c.block_suspicious_ip(A, WEB)
    _cut(c, chaos)
    report: list[dict] = []
    _reassert_block(c, _act(), "web", B, report, ref=WEB)
    assert [r["outcome"] for r in report] == ["reapplied"], report
    e = _entries()[B]
    assert not e.get("placing_at") and e["reasserted_at"] and e["placements"]
    assert _sides(_pair(f, nsg)[1], "destination") == {A, B}


def test_a_placement_cut_off_in_human_only_is_said_once(grouped):
    from glorfindel.reassert import _reassert_block
    f, c, nsg, _, chaos = _w()
    c.block_suspicious_ip(A, WEB)
    _cut(c, chaos)
    first: list[dict] = []
    _reassert_block(c, None, "web", B, first, ref=WEB)
    again: list[dict] = []
    _reassert_block(c, None, "web", B, again, ref=WEB)
    assert [r["outcome"] for r in first] == ["escalated"] and again == [], (first, again)
    assert "cut off" in first[0]["detail"] and _entries()[B].get("placing_at")


def test_a_placement_cut_off_now_refused_is_abandoned(grouped, monkeypatch):
    from glorfindel import reassert_grouped
    from glorfindel.reassert import _reassert_block
    from glorfindel.response import policy
    f, c, nsg, _, chaos = _w()
    c.block_suspicious_ip(A, WEB)
    _cut(c, chaos)

    def refused(ip):
        raise ValueError(f"{ip} protected")
    monkeypatch.setattr(policy, "blockable_ip", refused)
    report: list[dict] = []
    _reassert_block(c, _act(), "web", B, report, ref=WEB)
    assert [r["outcome"] for r in report] == ["abandoned"], report
    assert B not in _entries() and len(_cards("protected_block")) == 1
    assert reassert_grouped.pair_spent(WEB, _entries()[A]) == []


# ── M2590: a NIC that now belongs to another VM; M5566: a half alone ───────────────────────────────────

def _moved(f) -> None:
    """web deleted, its NIC attached to batch since."""
    f.vms.pop(key(WEB))
    batch = next(v for k, v in f.vms.items() if k.endswith("/batch"))
    batch["nics"].append(WEB_NIC)


def test_the_lift_never_writes_a_pair_whose_nic_is_another_vms_now(grouped):
    f, c, nsg, _, _ = _w()
    c.block_suspicious_ip(A, WEB)
    c.block_suspicious_ip(B, WEB)
    _moved(f)
    out = c.unblock_ip(A, WEB)
    assert out["status"] == "unblock_partial", out
    assert any("now attached to batch" in w for w in out["failed"]), out
    assert _sides(_pair(f, nsg)[0], "source") == {A, B}


def test_the_reset_never_takes_a_pair_whose_nic_is_another_vms_now(grouped):
    """The NIC moved between the reset's read of the VM and its write: the pair is that VM's now."""
    f, c, nsg, _, _ = _w()
    c.block_suspicious_ip(A, WEB)
    c.block_suspicious_ip(B, WEB)
    targets = c._get_vm_nic_targets("rg-app", "web", allow_no_nsg=True)
    c._get_vm_nic_targets = lambda *a, **k: targets
    _moved(f)
    out = c.sweep_vm_rules(WEB)
    assert "now attached to batch" in str(out), out
    assert _sides(_pair(f, nsg)[0], "source") == {A, B}


def test_the_reset_never_takes_another_nics_grouped_pair_for_a_perimeter_block(grouped):
    """A grouped pair is never a perimeter block (the machine, BLK2b2): read in one NIC's pass, another NIC's
    pair was said `kept_perimeter` and marked seen — its own NIC's pass, on the same NSG, then skipped it, the
    pair left on Azure behind a reset said `swept`. Another NIC's pair is left for that NIC's pass, unsaid."""
    f, c, _, s_nsg, _ = _w()
    other = grouped_names.grouped_bases("batch", nic_id("rg-app", "batch-nic"))[0]
    _put(f, "rg-net", "nsg-subnet", other, _rule(300, "Deny", A, "10.0.0.5"))
    c.block_suspicious_ip(A, WEB)
    out = c.sweep_vm_rules(WEB)
    assert not any(other in k for k in out["kept_perimeter"]), out
    assert other in _rules(f, s_nsg)


def test_a_lift_never_rewrites_a_half_alone(grouped):
    f, c, nsg, _, _ = _w()
    c.block_suspicious_ip(A, WEB)
    c.block_suspicious_ip(B, WEB)
    _rules(f, nsg).pop(f"{_names()[0]}-out")
    out = c.unblock_ip(A, WEB)
    assert out["status"] == "unblock_partial" and any("missing" in w for w in out["failed"]), out
    assert _sides(_pair(f, nsg)[0], "source") == {A, B} and _pair(f, nsg)[1] is None


def test_a_half_alone_that_holds_only_the_address_is_deleted_by_its_lift(grouped):
    """A crash between the two halves of a first block leaves a half alone that holds the address and nothing
    else (the machine, BLK2b2): its lift deletes it — nothing else in it to take off — never kept for ever."""
    f, c, nsg, _, _ = _w()
    c.block_suspicious_ip(A, WEB)
    _rules(f, nsg).pop(f"{_names()[0]}-out")
    out = c.unblock_ip(A, WEB)
    assert out["status"] == "unblocked", out
    assert _pair(f, nsg) == (None, None)


def test_the_sweep_deletes_a_half_alone_that_holds_only_the_address(grouped):
    """The same half alone, its state lost: the unblock's sweep reads it by its content and deletes it."""
    f, c, nsg, _, _ = _w()
    c.block_suspicious_ip(A, WEB)
    from glorfindel.response.state import _clear_block_state
    _rules(f, nsg).pop(f"{_names()[0]}-out".lower())
    _clear_block_state(WEB, A)
    out = c.unblock_ip(A, WEB)
    assert out["status"] == "unblocked", out
    assert _pair(f, nsg) == (None, None)


# ── The readers: the pair's own number, its content ───────────────────────────────────────────────────

def test_the_readiness_reads_the_pairs_own_number(grouped):
    f, c, nsg, _, _ = _w()
    c.block_suspicious_ip(A, WEB)
    rules = list(f.network.security_rules.list("rg-app", "nsg-web"))
    t = {"nic_id": WEB_NIC}
    assert c._grouped_number(rules, t) == _pair(f, nsg)[0]["priority"]
    assert c._grouped_number(rules, {}) is None
    _turn(f, nsg)
    assert c._grouped_number(list(f.network.security_rules.list("rg-app", "nsg-web")), t) is None


def test_the_check_reads_the_pairs_content(grouped):
    f, c, nsg, _, _ = _w()
    c.block_suspicious_ip(A, WEB)
    c.block_suspicious_ip(B, WEB)
    first = _names()[0]
    inb, outb = _pair(f, nsg)
    c._put_grouped("rg-app", "nsg-web", first, "Inbound", inb["priority"], [B], [NIC_IP])
    c._put_grouped("rg-app", "nsg-web", f"{first}-out", "Outbound", outb["priority"], [NIC_IP], [B])
    assert c.verify_block_ip(A, WEB).get("verified") is not True
    assert c.verify_block_ip(B, WEB).get("verified") is True
    assert _c_of(f).verify_block_ip(B, WEB).get("verified") is True


# ── r1 of BLK2b2's review: the lift waits, the watch's authority on `respond`, the lift judges again ─────────

def test_a_failed_lift_is_never_undone_by_the_reprise_of_a_cut_placement(grouped):
    """BLK2-Q2 (« the lift waits », M5533): a placement of B cut off, then the operator's lift of B fails — the next
    pass of the reassertion never finishes the placement: nothing written, the lift's marks left as they are."""
    from glorfindel.reassert import _reassert_block
    from .fake_azure import throttled
    f, c, nsg, _, chaos = _w()
    c.block_suspicious_ip(A, WEB)
    _cut(c, chaos)
    chaos.arm("rule.write", "before", chaos.seen.get(("rule.write", "before"), 0) + 1, throttled("rule.write"))
    out = c.unblock_ip(B, WEB)
    assert out["status"] == "unblock_partial", out
    assert _entries()[B].get("unblock_failed") and _entries()[B].get("placing_at")
    before = copy.deepcopy(_rules(f, nsg))
    report: list[dict] = []
    _reassert_block(c, _act(), "web", B, report, ref=WEB)
    assert report == [] and _rules(f, nsg) == before, report
    assert not _entries()[B].get("reasserted_at")


def test_a_lift_running_holds_the_reprise_of_a_cut_placement_too(grouped):
    """The same, a lift still running (`unblocking_at`, fresh): the reprise waits for it."""
    from glorfindel.reassert import _reassert_block
    from glorfindel.response.state import _update_block_entry
    f, c, nsg, _, chaos = _w()
    c.block_suspicious_ip(A, WEB)
    _cut(c, chaos)
    _update_block_entry(WEB, B, unblocking_at=NOW)
    before = copy.deepcopy(_rules(f, nsg))
    report: list[dict] = []
    _reassert_block(c, _act(), "web", B, report, ref=WEB)
    assert report == [] and _rules(f, nsg) == before, report


@pytest.mark.parametrize("watched", [False, True], ids=["away", "the-watchs-host"])
def test_respond_marks_its_connector_as_the_cli_gestures(monkeypatch, tmp_path, watched):
    """BLK2-Q5 (M5587): `glorfindel respond` writes the pair through its agent's connector — marked as block,
    unblock and reset are: away from a live watch, `away` (refused before any write), never merged."""
    import json

    from click.testing import CliRunner

    from glorfindel import cli, grouped_host
    seen: list = []

    class _Agent:
        def __init__(self, **kw):
            seen.append(kw.get("connector"))

        def respond(self, data):
            return {"action": "none", "escalate": False, "confidence": 0.0, "outcome": {}}

    monkeypatch.setattr("glorfindel.agent.GlorfindelAgent", _Agent)
    monkeypatch.setattr(cli, "_render_decision", lambda *a, **k: None)
    monkeypatch.setattr(grouped_host, "watch_here", lambda: watched)
    path = tmp_path / "mine_signals.jsonl"
    path.write_text(json.dumps({"signal_id": "s1", "event": "detection", "timestamp": NOW, "provider": "azure",
                                "resource_type": "vm", "resource_id": WEB}) + "\n")
    result = CliRunner().invoke(cli.cli, ["respond", str(path), "--dry-run"])
    assert result.exit_code == 0, result.output
    assert len(seen) == 1 and seen[0] is not None and seen[0].grouped_host == ("" if watched else "away")


def test_the_lift_judges_the_members_again_before_it_writes(grouped):
    """BLK2-Q6 at a lift (M5599): a member whose deny Azure no longer holds, refused now by the guard at the write,
    is never written again by another address's lift — abandoned, its card, said; one Azure holds stays."""
    from glorfindel.response.state import _save_block_state
    f, c, nsg, _, _ = _w()
    c.block_suspicious_ip(A, WEB)
    c.block_suspicious_ip(C, WEB)
    placed = [dict(p) for p in _entries()[A]["placements"]]
    _save_block_state("web", PRIVATE, WEB, nsg="rg-app/nsg-web", nsg_scope="nic", rule=_names()[0], scoped=True,
                      placements=placed)
    out = c.unblock_ip(A, WEB)
    assert out["status"] == "unblocked" and out["abandoned"] == [PRIVATE], out
    assert _sides(_pair(f, nsg)[0], "source") == {C} and _sides(_pair(f, nsg)[1], "destination") == {C}
    assert PRIVATE not in _entries() and C in _entries()
    cards = _cards("protected_block")
    assert len(cards) == 1 and cards[0]["action_params"] == {"ip": PRIVATE} and "BLK2-Q6" in cards[0]["reason"]


def test_the_mirror_lift_never_writes_a_pair_whose_nic_is_another_vms_now(grouped):
    """Finding 4 of r1: the entry's mirror (`nsg`/`rule`) lifted alone, no placement naming it — its NIC read from
    a placement whose NIC bears the mirror's mark: a NIC now another VM's keeps the pair, said (M2590's guard)."""
    from glorfindel.providers.azure.unblock import _mirror_nic
    from glorfindel.response.state import _update_block_entry
    f, c, nsg, _, _ = _w()
    c.block_suspicious_ip(A, WEB)
    c.block_suspicious_ip(B, WEB)
    other = {"nic_id": WEB_NIC, "nsg_rg": "rg-net", "nsg_name": "nsg-subnet", "scope": "subnet",
             "rule": "glorfindel-block-elsewhere"}          # the NIC's placement elsewhere, per address, already gone
    _update_block_entry(WEB, A, placements=[other])
    assert _mirror_nic(_entries()[A]) == WEB_NIC
    _moved(f)
    out = c.unblock_ip(A, WEB)
    assert out["status"] == "unblock_partial", out
    assert any("now attached to batch" in w for w in out["failed"]), out
    assert _sides(_pair(f, nsg)[0], "source") == {A, B}


def test_the_put_back_of_a_turned_pair_says_what_it_does_not_carry(grouped):
    """BLK2-Q3 (« kept and said »), finding 5 of r1: a pair turned into an allow that names X with no entry, put
    back to a deny by the reassertion — X is not carried over, and its card and report say so."""
    from glorfindel.reassert import _reassert_block
    f, c, nsg, _, _ = _w()
    c.block_suspicious_ip(A, WEB)
    c.block_suspicious_ip(B, WEB)
    _turn(f, nsg)
    _pair(f, nsg)[0]["source_address_prefixes"] = [A, B, X]
    report: list[dict] = []
    _reassert_block(c, _act(), "web", A, report, ref=WEB)
    assert [r["outcome"] for r in report] == ["reapplied"], report
    inb, _ = _pair(f, nsg)
    assert inb["access"] == "Deny" and _sides(inb, "source") == {A, B}
    assert f"Not carried into the grouped deny put back: {X}" in report[0]["detail"]
    card = next(e for e in escalations.pending() if e.get("action") == "block_suspicious_ip")
    assert X in card["reason"]
