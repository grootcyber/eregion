"""ISO23 (#1728): the card of a VM gone gives a gesture that works.

`reassert_gone.say_vm_gone` tells the operator « Lift it: `glorfindel release <rg>/<vm> --yes` » (or
`glorfindel unblock <ip> <rg>/<vm> --yes`), the card closing at the lift (`gone_released`). The release
asked first whether there was anything to release (`gestures.release_needed`): its check reads the VM's
NICs, the VM answers 404 — it raised, the CLI exited 1, the queue answered `failed`, before
`release_isolation`, the one that knows a VM gone (its rules searched on the subscription's NSGs, its
state cleared). The card stayed, its gesture failing.

Only a VM proven gone — its own GET answering 404 (`vm_gone`) — reaches the release this way: a 403, a
429, a VM created again under the same name take the main path, as before. The door of the lift (LEV5)
is unchanged: it refuses a `--yes` it refused. An isolation state unreadable stays (I3U). The block's
`unblock` never asked the check: it already lifts a VM gone (pinned here, never broken).

Oracles: what the gesture says (exit code, output, receipt), the local state, the cards, the rules left
on the in-memory Azure and its writes — never a marker of the code.
"""
from __future__ import annotations

from click.testing import CliRunner
from azure.core.exceptions import HttpResponseError

from glorfindel import cli, escalations, lift_door, reassert_gone
from glorfindel.response import state as st
from glorfindel.response.state import _load_block_entries, _load_isolation_state

from .fake_azure import _error, key, throttled
from .test_action_queue_watch import WEB, _ask, _receipt, _rules, make_world

ATTACKER = "198.51.100.7"


def _ours(w) -> list[str]:
    """Glorfindel's rules still on the in-memory Azure."""
    return sorted(n for n in _rules(w) if n.startswith("glorfindel-"))


def _cards(etype: str) -> list[dict]:
    return [e for e in escalations.pending() if e["escalation_type"] == etype]


def _delete_vm(w) -> None:
    """The VM deleted on Azure, its NICs with it — its NSGs, and Glorfindel's rules on them, left."""
    f = w["fake"]
    for n in f.vms.pop(key(WEB))["nics"]:
        f.nics.pop(key(n))


def _isolated_then_gone(tmp_path, monkeypatch) -> dict:
    w = make_world(tmp_path, monkeypatch)
    assert w["conn"].isolate_vm(WEB)["status"] == "isolated"
    assert _ours(w), "the isolation's rules are on the fake"
    _delete_vm(w)
    reassert_gone.say_vm_gone("web", WEB, [])
    assert [e["action"] for e in _cards(reassert_gone.GONE_TYPE)] == ["review_gone_vm"]
    w["writes"] = []
    w["fake"].chaos = lambda op, phase, write: w["writes"].append(op) if write and phase == "before" else None
    return w


def _fail_vm_get(w, exc) -> None:
    """The VM's GET answers `exc` — never a 404: a VM that may well be there."""
    writes = w["writes"]

    def chaos(op, phase, write):
        if op == "vm.get":
            raise exc
        if write and phase == "before":
            writes.append(op)
    w["fake"].chaos = chaos


def _release(w, *args):
    import glorfindel.actions as actions
    mp = w["mp"]
    mp.setattr(actions, "AzureConnector", lambda **_k: w["conn"])
    mp.setattr(cli, "_record_manual_action", lambda *a, **k: None)
    return CliRunner().invoke(cli.cli, ["release", WEB, "--yes", *args])


def _world(tmp_path, monkeypatch) -> dict:
    w = _isolated_then_gone(tmp_path, monkeypatch)
    w["mp"] = monkeypatch
    return w


# ── The case: the card's gesture, by the CLI and by the queue ────────────────────────────────────────

def test_the_cli_release_the_card_gives_lifts_a_vm_gone(tmp_path, monkeypatch):
    """`glorfindel release <vm> --yes`, as the card says: released — its rules gone from the NSG the
    deleted VM left, its state cleared, the card closed at the pass after the lift."""
    w = _world(tmp_path, monkeypatch)
    res = _release(w)
    assert res.exit_code == 0, (res.output, res.exception)
    assert "Isolation released" in res.output and "'status': 'released'" in res.output, res.output
    assert "ResourceNotFoundError" not in repr(res.exception)
    assert _load_isolation_state(WEB) is None, "its state cleared, as the release clears it"
    assert _ours(w) == [], "the rules the deleted VM left on its NSGs, removed"
    assert w["writes"] and set(w["writes"]) == {"rule.delete"}, (w["writes"], "its own rules deleted, nothing else")
    reassert_gone.gone_released()
    assert _cards(reassert_gone.GONE_TYPE) == [], "the card closes at the lift"


def test_the_queue_release_of_a_vm_gone_is_done_and_says_why_unverified(tmp_path, monkeypatch):
    """The console's (or the bot's) release: done, the state cleared, the card closed. Its check
    cannot read a VM that no longer exists: the receipt and the card it leaves say so — never a raw
    « (ResourceNotFound) » (and the card stays: an unverified lift is never silent)."""
    w = _world(tmp_path, monkeypatch)
    doc = _ask(w, "release_isolation")
    w["q"].poll()
    r = _receipt(w, doc)
    assert r["state"] == "done" and r["result"]["status"] == "released", r
    assert r["verification"]["vm_gone"] is True and r["verification"]["verified"] is None, r["verification"]
    assert _load_isolation_state(WEB) is None
    assert _ours(w) == []
    failed = _cards("verification_failed")
    assert len(failed) == 1 and "the VM no longer exists" in failed[0]["reason"], failed
    assert "ResourceNotFound" not in failed[0]["reason"], failed[0]["reason"]
    reassert_gone.gone_released()
    assert _cards(reassert_gone.GONE_TYPE) == []


# ── The guards: never gone on a guess, the main path ──────────────────────────────────────────────────

def test_a_vm_get_refused_403_is_not_gone_the_release_fails_state_kept(tmp_path, monkeypatch):
    """The VM's GET refused (403): maybe there — the main path: it fails and says it, nothing written,
    the state and the card kept."""
    w = _world(tmp_path, monkeypatch)
    _fail_vm_get(w, _error(HttpResponseError, 403, "(AuthorizationFailed) vm.get: no authorization"))
    res = _release(w)
    assert res.exit_code != 0 and "Isolation released" not in res.output, res.output
    assert "AuthorizationFailed" in repr(res.exception) or "AuthorizationFailed" in res.output
    assert _load_isolation_state(WEB) is not None, "the state kept"
    assert _ours(w) and w["writes"] == [], (w["writes"], "nothing written")
    reassert_gone.gone_released()
    assert [e["action"] for e in _cards(reassert_gone.GONE_TYPE)] == ["review_gone_vm"]


def test_a_vm_get_throttled_429_is_not_gone_the_queue_fails_state_kept(tmp_path, monkeypatch):
    """The VM's GET throttled (429), by the queue: failed, said, nothing written, the state kept."""
    w = _world(tmp_path, monkeypatch)
    _fail_vm_get(w, throttled("vm.get"))
    doc = _ask(w, "release_isolation")
    w["q"].poll()
    r = _receipt(w, doc)
    assert r["state"] != "done", r
    assert "TooManyRequests" in r["reason"] or "TooManyRequests" in str(r["result"]), r
    assert _load_isolation_state(WEB) is not None
    assert _ours(w) and w["writes"] == [], w["writes"]
    assert [e["action"] for e in _cards(reassert_gone.GONE_TYPE)] == ["review_gone_vm"]


def _isolated_nic_gone(tmp_path, monkeypatch) -> dict:
    """The VM there, isolated; one of its NICs deleted since (a 404 on the NIC, never on the VM)."""
    w = make_world(tmp_path, monkeypatch)
    assert w["conn"].isolate_vm(WEB)["status"] == "isolated"
    f = w["fake"]
    f.nics.pop(key(f.vms[key(WEB)]["nics"][0]))
    assert w["conn"].vm_gone(WEB) is False
    w["writes"], w["mp"] = [], monkeypatch
    f.chaos = lambda op, phase, write: w["writes"].append(op) if write and phase == "before" else None
    return w


def test_a_404_on_a_nic_of_a_vm_there_is_not_a_vm_gone_the_cli(tmp_path, monkeypatch):
    """The check answers 404 — on a NIC of the VM, not on the VM: the VM is there. Never read gone: the main
    path, which fails and says it, nothing written, the state kept (a release of a VM there, on a guess, never)."""
    w = _isolated_nic_gone(tmp_path, monkeypatch)
    res = _release(w)
    assert res.exit_code != 0 and "Isolation released" not in res.output, (res.output, res.exception)
    assert _load_isolation_state(WEB) is not None, "the state kept"
    assert w["writes"] == [], w["writes"]
    assert _ours(w), "the isolation's rules untouched"


def test_a_404_on_a_nic_of_a_vm_there_is_not_a_vm_gone_the_queue(tmp_path, monkeypatch):
    w = _isolated_nic_gone(tmp_path, monkeypatch)
    doc = _ask(w, "release_isolation")
    w["q"].poll()
    r = _receipt(w, doc)
    assert r["state"] == "failed", r
    assert _load_isolation_state(WEB) is not None and w["writes"] == [], w["writes"]
    assert _ours(w)


def test_a_vm_created_again_under_its_name_takes_the_main_path(tmp_path, monkeypatch):
    """Deleted, then created again under the same name (a new NIC, its own NSG): its GET reads it — not
    gone. The main path, as on main: the release reads the VM that is there, finds no rule of Glorfindel
    on its NICs, says it and clears the state — never the gone VM's search of the subscription's NSGs."""
    w = _world(tmp_path, monkeypatch)
    f = w["fake"]
    subnet = next(iter(f.subnets))
    f.add_vm("rg-app1", "web", [{"rg": "rg-app1", "name": "web-nic-2", "ips": ["10.0.0.5"],
                                 "subnet": f.subnets[subnet]["id"], "nsg": f.add_nsg("rg-app1", "nsg-web-nic-2")}])
    assert w["conn"].vm_gone(WEB) is False
    res = _release(w)
    assert "Isolation released" in res.output or "No active isolation" in res.output, (res.output, res.exception)
    assert res.exit_code == 0 and "No active isolation found" in res.output, (res.output, res.exception)
    assert w["writes"] == [], w["writes"]
    assert _ours(w), "the rules on the NSG of the NIC deleted with the first VM: left, as on main (known limit)"


def test_an_unreadable_isolation_state_stays_on_a_vm_gone(tmp_path, monkeypatch):
    """Its isolation state unreadable (I3U): the release of the VM gone is partial, said, the file kept —
    never cleared on an unknown; the card stays."""
    w = _world(tmp_path, monkeypatch)
    path = st._state_file(st._ISOLATION_STATE_DIR, WEB)
    path.write_text("{ not json")
    res = _release(w)
    assert res.exit_code == 2, (res.exit_code, res.output, res.exception)
    assert "partially released" in res.output and "State kept" in res.output, res.output
    assert path.exists() and path.read_text() == "{ not json", "the unreadable file kept as it was"
    reassert_gone.gone_released()
    assert [e["action"] for e in _cards(reassert_gone.GONE_TYPE)] == ["review_gone_vm"]


def test_the_door_that_holds_still_refuses_the_one_click_release_of_a_vm_gone(tmp_path, monkeypatch):
    """The door of the lift unreadable (a pending card `lift_door_open`, LEV5): `--yes` refused, nothing
    lifted, said — the VM gone never opens the door further."""
    w = _world(tmp_path, monkeypatch)
    escalations.record(signal_id="watch-door-1", resource_id=WEB, action="review_lift_door",
                       escalation_type=lift_door.CARD_TYPE, reason="the door is not proven closed")
    res = _release(w)
    assert res.exit_code != 0 and "Nothing lifted" in res.output + str(res.exception), (res.output, res.exception)
    assert "Isolation released" not in res.output
    assert _load_isolation_state(WEB) is not None and _ours(w) and w["writes"] == [], w["writes"]
    reassert_gone.gone_released()
    assert [e["action"] for e in _cards(reassert_gone.GONE_TYPE)] == ["review_gone_vm"]


# ── The block's gesture: already lifted, pinned ───────────────────────────────────────────────────────

def _blocked_then_gone(tmp_path, monkeypatch) -> dict:
    w = make_world(tmp_path, monkeypatch)
    assert w["conn"].block_suspicious_ip(ATTACKER, WEB, "vm", False, None)["status"] == "blocked"
    _delete_vm(w)
    reassert_gone.say_vm_gone("web", WEB, [], ip=ATTACKER)
    assert len(_cards(reassert_gone.GONE_TYPE)) == 1
    w["mp"] = monkeypatch
    return w


def test_the_cli_unblock_the_card_gives_lifts_a_vm_gone(tmp_path, monkeypatch):
    """`glorfindel unblock <ip> <vm> --yes`: never asked the VM's check — the block lifted, its entry gone,
    the card closed. Pinned: the release's fix never made it worse."""
    w = _blocked_then_gone(tmp_path, monkeypatch)
    import glorfindel.actions as actions
    monkeypatch.setattr(actions, "AzureConnector", lambda **_k: w["conn"])
    monkeypatch.setattr(cli, "_record_manual_action", lambda *a, **k: None)
    res = CliRunner().invoke(cli.cli, ["unblock", ATTACKER, WEB, "--yes"])
    assert res.exit_code == 0 and "Unblocked" in res.output, (res.output, res.exception)
    assert _load_block_entries(WEB) == [] and _ours(w) == []
    reassert_gone.gone_released()
    assert _cards(reassert_gone.GONE_TYPE) == []


def test_the_queue_unblock_of_a_vm_gone_is_done(tmp_path, monkeypatch):
    w = _blocked_then_gone(tmp_path, monkeypatch)
    doc = _ask(w, "unblock_ip", ip=ATTACKER)
    w["q"].poll()
    r = _receipt(w, doc)
    assert r["state"] == "done" and r["result"]["status"] == "unblocked", r
    assert _load_block_entries(WEB) == [] and _ours(w) == []
    reassert_gone.gone_released()
    assert _cards(reassert_gone.GONE_TYPE) == []
