"""CON-K (#498): a VM's blocks in the console — each acted on by its own IP, all of them said.

« Extend to subnet » promoted the VM's FIRST block whatever row it sat on, and said « the whole
subnet » whatever the promotion left out; « Unblock » ran a reset (every block and the
isolation). Now a row's buttons name its IP, the route matches it against the VM's blocks, the
promotion's outcome says what the subnet rule leaves out (`said`, `whole`), and an unblock takes
off that IP alone. The card says several blocks in one line, the list in its window (decision A
of 03/11). FS1e (#1599): both gestures are requests of the queue — the route deposits its verb and its
row's IP, the watch runs it, and the answer read from its receipt (``_queue_answer``) says what the
promotion leaves out, or an unblock that found no rule. No Azure: the deposit is stubbed, the receipts
are written here; the block state is the conftest's tmp.
"""
from __future__ import annotations

import re
from pathlib import Path

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")

import eregion_console.api as api  # noqa: E402

from .console_client import console  # noqa: E402

WEB = "/subscriptions/s/resourceGroups/rg-app/providers/Microsoft.Compute/virtualMachines/web"
DB = "/subscriptions/s/resourceGroups/rg-app/providers/Microsoft.Compute/virtualMachines/db"
OLD, NEW, OTHER = "203.0.113.7", "198.51.100.9", "192.0.2.44"
JS = (Path(api.__file__).parent / "static" / "glorfindel.js").read_text()


@pytest.fixture()
def client(monkeypatch):
    monkeypatch.delenv("GLORFINDEL_WARROOM_TOKEN", raising=False)
    return console()


@pytest.fixture()
def blocks():
    """web blocked for OLD then NEW (VM-scoped), db for OTHER."""
    from glorfindel.actions import _save_block_state
    for ip in (OLD, NEW):
        _save_block_state("web", ip, WEB, nsg="rg-app/nsg-web", nsg_scope="nic", rule=f"r-{ip}")
    _save_block_state("db", OTHER, DB, nsg="rg-app/nsg-db", nsg_scope="nic", rule=f"r-{OTHER}")


@pytest.fixture()
def deposited(monkeypatch):
    """The queue on, the console's deposit recorded: (verb, resource id, ip, scope) — nothing runs here."""
    from eregion_console import action_requests
    monkeypatch.setenv("EREGION_ACTION_QUEUE", "1")
    out = []

    def _deposit(verb, resource_id, *, ip="", scope="", **_):
        out.append((verb, resource_id, ip, scope))
        return {"request": f"r{len(out)}"}
    monkeypatch.setattr(action_requests, "deposit", _deposit)
    return out


def _answer(verb: str, result: dict, *, ip: str = NEW, state: str = "done", reason: str = "") -> dict:
    """The route's answer once the watch has run the request (``_queue_answer``), from its receipt."""
    return api._queue_answer({"request": "r1", "state": state, "receipt": {
        "state": state, "verb": verb, "resource_id": WEB, "ip": ip, "result": result, "reason": reason}})


def _promoted(outcome: dict, ip: str = NEW) -> dict:
    """A promotion's answer: the connector's outcome (``_do_promote_block``) as the watch's receipt carries it."""
    return _answer("promote_block", {"status": "blocked", "ip": ip, "scoped": False, **outcome}, ip=ip)


def _promote(client, vm="web", **params):
    return client.post(f"/api/action/block-promote/{vm}", json={}, params=params).json()


# ── Extend to subnet: the row's IP, never the VM's first block ─────────────────────────────

@pytest.mark.parametrize("ip", [OLD, NEW])
def test_extend_promotes_the_rows_ip_never_the_vms_first_block(client, blocks, deposited, ip):
    d = _promote(client, ip=ip)
    assert deposited == [("promote_block", WEB, ip, "vm")], d
    assert d["pending"] and d["ip"] == ip and d["scope"] == "subnet", d
    done = _promoted({}, ip=ip)
    assert done["ok"] and done["ip"] == ip and done["whole"] is True and done["said"] == [], done


@pytest.mark.parametrize("ip, why", [("", "Which IP?"), ("203.0.113.99", "not blocked on web"),
                                     (OTHER, "not blocked on web")])
def test_extend_without_the_rows_ip_or_with_one_not_blocked_on_the_vm_is_refused(client, blocks, deposited, ip, why):
    """No IP: refused, never the first block taken in its place. An IP blocked on another VM
    (db's) is not web's to promote."""
    d = _promote(client, ip=ip)
    assert why in d["error"] and deposited == [], d


def test_extend_of_a_block_already_subnet_wide_is_refused(client, deposited):
    from glorfindel.actions import _save_block_state
    _save_block_state("web", OLD, WEB, nsg="rg-net/nsg-subnet", nsg_scope="subnet", rule="r", scoped=False)
    d = _promote(client, ip=OLD)
    assert "already blocked for the whole subnet" in d["error"] and deposited == [], d


# ── What the promotion leaves out is said, never « the whole subnet » ───────────────────────

KEPT = "rg-net/nsg-tier/glorfindel-block-x gardée : retournée en autorisation, elle ouvre 10.0.0.4 (batch-nic)"
BYPASS = "Blocage de 198.51.100.9 contourné : 'allow-ssh-any' (priorité 100, Inbound, ports 22) passe avant le deny de Glorfindel."
EXPOSURE = "Port de la menace bloqué ; 198.51.100.9 atteint encore d'autres ports : 'allow-web' (priorité 110, Inbound, ports 443)."


@pytest.mark.parametrize("outcome, named", [
    ({"status": "blocked_partial", "uncovered_nics": ["web-nic2"]}, ["web-nic2", "still reaches"]),
    ({"status": "blocked_partial", "nics_unread": "403 Forbidden"}, ["403 Forbidden", "unverified"]),
    ({"kept_rules": [KEPT]}, [KEPT]),
    ({"bypass": BYPASS}, [BYPASS]),
    ({"exposure": EXPOSURE}, [EXPOSURE]),
    ({"status": "blocked_partial"}, ["blocked_partial"]),
], ids=["nic-on-another-subnet", "nics-unread", "rule-kept", "bypass", "exposure", "partial-unsaid"])
def test_a_promotion_short_of_the_whole_subnet_says_what_it_leaves_out(outcome, named):
    """Each outcome the connector reports (blocks.py, _block_ip_subnet; nsg.py, the shadowing), carried by the
    watch's receipt: `whole` false, the NIC, the rule, the allow named as the connector names it."""
    d = _promoted(outcome)
    said = " ".join(d["said"])
    assert d["ok"] and d["whole"] is False and all(n in said for n in named), d


def test_a_promotion_says_the_open_nics_and_the_unread_ones_each_apart():
    """I3Q (#771): the connector says both, a NIC proven open and one it couldn't read. Each its own
    line: the open one « still reaches », the unread one unverified, never in the line that says reached."""
    d = _promoted({"status": "blocked_partial", "uncovered_nics": ["web-nic2"],
                   "nics_unread": "web-nic3 (périmètre illisible)"})
    reached = [x for x in d["said"] if "still reaches" in x]
    unread = [x for x in d["said"] if "web-nic3 (périmètre illisible)" in x]
    assert d["ok"] and d["whole"] is False, d
    assert len(reached) == 1 and "web-nic2" in reached[0] and "web-nic3" not in reached[0], d
    assert len(unread) == 1 and "unverified" in unread[0] and "reaches" not in unread[0], d


def test_a_promotion_says_its_pair_gone_beside_a_nic_uncovered():
    """I3W (#778): the pair read gone at the check, a NIC uncovered beside it, and a NIC with no rule of the
    block. The window said the uncovered NIC alone: the pair gone went unsaid. Each its own line now."""
    pair = ["glorfindel-block-203-0-113-7", "glorfindel-block-203-0-113-7-out"]
    d = _promoted({"status": "blocked_partial", "uncovered_nics": ["web-nic2"], "missing_rules": pair,
                   "missing_nics": ["web-nic0"]})
    assert d["ok"] and d["whole"] is False, d
    gone = [x for x in d["said"] if pair[0] in x]
    assert len(gone) == 1 and pair[1] in gone[0] and "Missing or altered on Azure" in gone[0], d
    assert any("web-nic0" in x and "No rule of the block" in x for x in d["said"]), d
    assert any("web-nic2" in x and "still reaches" in x for x in d["said"]), d


def test_a_promotion_says_its_pair_unread():
    """I3W's review (round 2): the pair's listing a 429 at the check, NICs unread beside it. The window said
    the unread NICs alone, never that the subnet rule itself was unread: its own line now, never « whole »."""
    pair = ["glorfindel-block-203-0-113-7", "glorfindel-block-203-0-113-7-out"]
    d = _promoted({"status": "blocked_partial", "pair_unread": pair,
                   "nics_unread": "blocage non vérifiable : règles illisibles"})
    assert d["ok"] and d["whole"] is False, d
    line = [x for x in d["said"] if pair[0] in x]
    assert len(line) == 1 and pair[1] in line[0] and "The subnet rule unread at its check" in line[0], d
    assert "is unverified" in line[0] and "Missing" not in line[0], d


def test_the_page_says_the_whole_subnet_only_when_the_outcome_holds_it_whole():
    """The toast « whole subnet » is the `whole === true` branch alone; anything else opens the
    window that names what is left out, each line escaped."""
    body = JS[JS.index("async function doBlockPromote"):JS.index("\n}\n", JS.index("async function doBlockPromote"))]
    assert "if (d.whole === true) toast(`✓ Block of ${d.ip} extended to the whole subnet`);" in body
    assert "else _showPromotionSaid(vmName, d);" in body
    assert JS.count("extended to the whole subnet") == 1, "said once, on the whole branch"
    assert JS.count("not the whole subnet") == 0, "other ports reachable leave the subnet covered"
    said = JS[JS.index("function _showPromotionSaid"):JS.index("\n}\n", JS.index("function _showPromotionSaid"))]
    assert "said.map(x => `<div style=\"color:var(--orange);margin:4px 0 4px 8px\">• ${_attr(x)}</div>`)" in said
    assert "?${new URLSearchParams({ ip })}" in body, "the row's IP sent"


# ── Unblock: the row's IP alone ──────────────────────────────────────────────────────────────

def test_unblock_takes_off_the_rows_ip_alone_never_a_reset(client, blocks, deposited):
    d = client.post("/api/action/unblock/web", json={}, params={"ip": NEW}).json()
    assert d["pending"] and d["ip"] == NEW, d
    assert deposited == [("unblock_ip", WEB, NEW, "")], deposited


@pytest.mark.parametrize("ip", ["", "203.0.113.99", OTHER])
def test_unblock_of_an_ip_not_blocked_on_the_vm_runs_nothing(client, blocks, deposited, ip):
    d = client.post("/api/action/unblock/web", json={}, params={"ip": ip}).json()
    assert d["error"] and deposited == [], d


def test_unblock_takes_off_a_subnet_wide_block_by_its_ip(client, deposited):
    """The PROTECT card's row (a block promoted to the subnet): its IP too, never a reset."""
    from glorfindel.actions import _save_block_state
    _save_block_state("web", OLD, WEB, nsg="rg-net/nsg-subnet", nsg_scope="subnet", rule="r", scoped=False)
    assert client.post("/api/action/unblock/web", json={}, params={"ip": OLD}).json()["pending"]
    assert deposited == [("unblock_ip", WEB, OLD, "")], deposited


def test_an_unblock_that_finds_no_rule_is_said_so_never_unblocked():
    """The watch's unblock finds no rule of the IP (`not_found`, its receipt done): the console says
    « already removed? », never « ✓ unblocked » (the review of 90078a78)."""
    d = _answer("unblock_ip", {"status": "not_found", "deleted_rules": []}, ip=OLD,
                reason="no block rule found (already removed?)")
    assert d["ok"] and d["not_found"] is True and d["ip"] == OLD, d
    assert "not_found" not in _answer("unblock_ip", {"status": "unblocked", "deleted_rules": ["r"]}, ip=OLD)
    body = _fn("doUnblockIp")
    assert body.index("if (d.ok && d.not_found)") < body.index("else if (d.ok) toast(`✓"), body


def test_a_partial_unblock_is_not_ok():
    """The watch's unblock leaves rules in place (its receipt `failed`): the console says it failed."""
    d = _answer("unblock_ip", {"status": "unblock_partial"}, ip=OLD, state="failed",
                reason="unblocked in part: rules still in place")
    assert not d.get("ok") and "rules still in place" in d["error"], d


@pytest.mark.parametrize("route", ["unblock", "block-promote"])
def test_an_ambiguous_vm_name_is_refused(client, deposited, route):
    """Two VMs named web: the IP does not choose between them — refused (T1)."""
    from glorfindel.actions import _save_block_state
    _save_block_state("web", OLD, WEB, nsg="n", nsg_scope="nic", rule="r")
    _save_block_state("web", OLD, WEB.replace("rg-app", "rg-b"), nsg="n", nsg_scope="nic", rule="r")
    r = client.post(f"/api/action/{route}/web", json={}, params={"ip": OLD})
    assert r.status_code == 409 and "2 VMs" in r.json()["error"] and deposited == []


@pytest.mark.parametrize("status", ["ok", "not_found"])
def test_the_cli_reads_the_routes_argv(monkeypatch, status):
    """`unblock --yes -- <ip> <rid>`, the command the confirmation shows — the way left by the watch's CLI
    when the queue is off (FS1e): the IP and the VM, in that order; its `not_found` said, only then."""
    from click.testing import CliRunner

    from glorfindel.cli import cli
    seen = []

    class _C:
        def __init__(self, **_):
            pass

        def unblock_ip(self, ip, rid):
            seen.append((ip, rid))
            return {"status": status, "deleted_rules": []}
    monkeypatch.setattr("glorfindel.actions.AzureConnector", _C)
    monkeypatch.setattr("glorfindel.cli._record_manual_action", lambda *a, **k: None)
    r = CliRunner().invoke(cli, ["unblock", "--yes", "--", OLD, WEB])
    assert r.exit_code == 0 and seen == [(OLD, WEB)], r.output
    assert ("already removed?" in r.output) == (status == "not_found"), r.output


# ── The card: several blocks in one line, the list in its window ─────────────────────────────

def _fn(name: str) -> str:
    i = JS.index(f"function {name}(")
    return JS[i:JS.index("\n}\n", i)]


def test_the_card_says_several_blocks_in_one_line_never_one_badge_each():
    """Collapsed and expanded: two blocks or more → one summary (×N, newest, oldest) and the
    window; one block → its badge and its buttons. The first block alone, attached to the
    decision row, hid the others (CON-K)."""
    card = _fn("_renderAssetNode")
    assert "const blocks = _blocksOf(states);" in card
    assert "states.find(s => s.type === 'blocked')" not in card, "a block chosen for the row hides the others"
    assert "...(blocks.length > 1 ? [_blocksSummary(blocks, resource_id)] : blocks.map(s =>" in card
    assert "badge   = blocks.length > 1 ? _blocksSummary(blocks, resource_id) : _blockBadge(blocks[0], vm_name);" in card
    assert "corrBtn = blocks.length > 1 ? _manageBtn(blocks, resource_id) : _blockBtns(blocks[0], vm_name);" in card
    assert "${blocks.length > 1 ? _blocksSummary(blocks, resource_id) + _manageBtn(blocks, resource_id)" in card
    assert "BLOCKED ×${n} IPs · newest ${_ageShort(bs[0].since)} · oldest ${_ageShort(bs[n - 1].since)}" in _fn("_blocksSummary")
    order = _fn("_blocksOf")
    assert "sort((a, b) => t(b) - t(a))" in order and "s.scoped !== false" in order


def test_each_row_acts_on_its_own_ip():
    """The window lists every block with its buttons; each button names its row's IP."""
    assert "_on('click', 'confirmExtendSubnet', vmName, s.ip)" in _fn("_extendBtn")
    assert "_on('click', 'confirmUnblockIp', vmName, s.ip, s.scoped === false, s.nsg || '')" in _fn("_blockBtns")
    # The window finds its VM by its resource id (two VMs of one name: never the other's blocks).
    assert "_on('click', 'showBlocks', resourceId)" in _fn("_blocksSummary") + _fn("_manageBtn")
    win = _fn("showBlocks")
    assert "find(x => String(x.resource_id || '').toLowerCase() === want)" in win
    assert "x.vm_name ===" not in win
    assert "_blocksOf(r?.states)" in win and "${_blockBtns(s, vmName)}" in win
    # The command shown is the argv the route runs.
    assert "`glorfindel unblock --yes -- ${ip} ${vmName}`" in _fn("confirmUnblockIp")
    assert "_on('input', 'filterBlocks')" in win and "_applyReadOnlyGuards(body);" in win
    assert "/api/action/unblock/${_seg(vmName)}?${new URLSearchParams({ ip })}" in _fn("doUnblockIp")
    assert "confirmUnblock(" not in JS and "doRevert(vmName, ip)" not in JS, "no row runs a reset"
    actions = JS[JS.index("const ACTIONS = {"):JS.index("\n};", JS.index("const ACTIONS = {"))]
    assert all(re.search(rf"\b{n}\b", actions) for n in ("showBlocks", "filterBlocks", "confirmUnblockIp"))
    assert "input: 'input'" in JS[JS.index("const _EVENTS = {"):JS.index("};", JS.index("const _EVENTS = {"))]


def test_the_subnet_wide_row_unblocks_its_ip():
    """The PROTECT card's subnet-wide row: its IP, never a reset of its VM — and its confirmation
    says its reach: the subnet's NSG, every VM there reachable from the IP again, never « on this
    VM » (the review of 90078a78)."""
    assert "_on('click', 'confirmUnblockIp', b.vm_name, b.ip, true, b.nsg)" in JS
    confirm = _fn("confirmUnblockIp")
    assert ("wide ? `Remove the subnet-wide block of ${ip} (NSG ${nsg || '?'}): every VM on the subnet "
            "is reachable from ${ip} again.`") in confirm
    assert ": `Remove the block of ${ip} on this VM." in confirm


# ── ISO4b (#1582): an allow by tag before the deny — « precedence unknown », never bypassed nor the whole subnet ──

from .fake_azure import ATTACKER as TAGGED  # noqa: E402 -- public, in the fake's `AzureCloud` (OLD is private)


def _tag_world(monkeypatch, nic_rules=(), subnet_rules=None):
    """web (10.0.0.4) on the in-memory Azure: its NIC's NSG holding `nic_rules`, its subnet's `subnet_rules` (None:
    no NSG on the subnet). The connector is the real one on the fake; no cloud call."""
    from glorfindel.actions import AzureConnector

    from .fake_azure import FakeAzure
    monkeypatch.setenv("GLORFINDEL_QUARANTINE_NSG", "0")
    f = FakeAzure()
    s_nsg = None if subnet_rules is None else f.add_nsg("rg-net", "nsg-subnet", list(subnet_rules))
    subnet = f.add_subnet("rg-net", "vnet-hub", "app", s_nsg)
    f.add_vm("rg-app", "web", [{"rg": "rg-app", "name": "web-nic", "ips": ["10.0.0.4"], "subnet": subnet,
                                "nsg": f.add_nsg("rg-app", "nsg-web", list(nic_rules))}])
    c = AzureConnector(dry_run=False, read_only=False)
    c._network, c._compute, c._subscription_id = f.network, f.compute, "s"
    c.recent_changes = lambda *a, **k: []
    c.drain_connections = lambda rid: {"status": "unsupported"}
    return c


def _azurecloud(priority=150):
    """The customer's allow from `AzureCloud` on the threat's port (22): the tag's membership never read."""
    from .test_invariants import _rule
    return _rule("allow-azurecloud-in", priority, dict(access="Allow", direction="Inbound",
                                                       source_address_prefix="AzureCloud",
                                                       destination_address_prefix="*", destination_port_range="22"))


def test_a_promotion_behind_an_allow_by_tag_says_its_precedence_unknown(monkeypatch):
    """The review of ISO4b (finding 1): an allow of `AzureCloud` on the threat's port before the subnet rule. The
    block said `bypass` before ISO4b, the console said it; it now says `precedence_unknown` + `precedence`, which
    `_promotion_said` did not read — `whole` true, « the whole subnet » while the code can't tell whether the
    attacker passes. Read from the real connector's outcome, on the fake, as the watch runs the promotion
    (``_do_promote_block``) and its receipt carries it (FS1e)."""
    c = _tag_world(monkeypatch, subnet_rules=[_azurecloud()])
    assert c.block_suspicious_ip(TAGGED, WEB, scope="vm", threat_port=22)["status"] == "blocked"
    d = _answer("promote_block", c.block_suspicious_ip(TAGGED, WEB, "subnet", True), ip=TAGGED)
    assert d["ok"] and d["result"]["precedence_unknown"] == ["allow-azurecloud-in"], d
    assert d["whole"] is False and not d["result"].get("bypass"), d
    [line] = [x for x in d["said"] if x.startswith("Precedence unknown")]
    assert "allow-azurecloud-in" in line and "is unverified" in line and "contourné" not in line, d
    assert "denied for ALL" not in d["result"]["note"] and "precedence unknown" in d["result"]["note"], d


def test_the_tile_and_list_say_a_block_of_unknown_precedence_never_bypassed(client, monkeypatch):
    """The same finding on the VM's own block (its NIC's NSG): the tile's flags and `glorfindel list` read only
    `shadowed_by` — `maybe_shadowed_by` went unread, both said nothing (they said « bypassed » before ISO4b). Now
    « precedence unknown », the rule named; never ⚠ bypassed. The reassertion's card neither: no « contourné »."""
    from glorfindel.actions import _load_block_entries
    from glorfindel.cli import _state_warnings
    from glorfindel.reassert_cards import _bypassing
    c = _tag_world(monkeypatch, nic_rules=[_azurecloud()])
    out = c.block_suspicious_ip(TAGGED, WEB, scope="vm", threat_port=22)
    assert out["status"] == "blocked" and out["precedence_unknown"] == ["allow-azurecloud-in"], out
    r = client.get("/api/state")
    web = next(x for x in r.json()["resources"] if x["resource_id"].lower() == WEB.lower())
    [s] = [s for s in web["states"] if s["type"] == "blocked"]
    assert [x["rule"] for x in s["precedence_unknown"]] == ["allow-azurecloud-in"] and s["shadowed"] == [], s
    chip = _fn("_healthNote")
    assert "s.precedence_unknown.map(" in chip and "⚠ precedence unknown</span>" in chip
    assert chip.index("s.precedence_unknown") > chip.index("⚠ bypassed")            # its own chip, escaped
    assert 'title="${_attr(why)}">⚠ precedence unknown' in chip
    [entry] = _load_block_entries(WEB)
    said = _state_warnings(entry, "unblock_failed")
    assert any(w.startswith("precedence unknown: allow-azurecloud-in (priority 150)") for w in said), said
    assert not any(w.startswith("bypassed") for w in said), said
    assert _bypassing(c.verify_block_ip(TAGGED, WEB), TAGGED) is None
