"""FS1i (#1770, docs/design/file-actions-signee.md §16): the console's and the bot's gestures on Glorfindel's local
state, asked through the signed queue — the console and the bot deposit, the watch verifies, replays the store's
guards and writes alone.

The guards of the lot, each with its test:
- a request of the local state is its own kind, under its own domain: signed for an action or a change of the
  configuration, it is never read as one (and the other way round);
- its operation comes from a closed list, its arguments exactly theirs; the bot asks its buttons' gestures only;
- the console's route deposits and writes nothing; the watch writes; the page reads what the route answered before,
  from the receipt — or the store's refusal, its words;
- the queue off: refused, said, nothing deposited, nothing written;
- the watch read-only still takes them (a verdict is the observation's point), never on Azure;
- the bot's click: done, refused with the watch's reason, or still on its way — never « done » before the receipt.

Every other test of a route or a button runs the watch's function in line (tests/unit/state_loopback.py); these
are marked ``real_state_queue``. Keys from fixed seeds or drawn in tmp, runs/ and the HOME in tmp, no Azure, no
model. Mutants M702–M709 (scripts/mutants/FS1i.py) are measured here.
"""
from __future__ import annotations

import asyncio
import json
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

import eregion_core.action_queue as aq
import eregion_core.state_queue as sq
import eregion_core.watch_key as watch_key
from glorfindel import escalations, queue_watch

pytestmark = pytest.mark.real_state_queue

WATCH = watch_key.Signer(bytes(range(32)))
CONSOLE = watch_key.Signer(bytes(range(40, 72)))
BOT = watch_key.Signer(bytes(range(80, 112)))
PINS = {"console": CONSOLE.public, "bot": BOT.public}
BY = {"via": "console-token", "session": "0a1b2c3d"}
VM = "/subscriptions/s/resourceGroups/rg/providers/Microsoft.Compute/virtualMachines/web"


@pytest.fixture
def world(tmp_path, monkeypatch):
    """runs/ in tmp, the queue on, the services' keys drawn in tmp (conftest) and pinned by the watch."""
    monkeypatch.setenv(aq.FLAG_ENV, "1")
    monkeypatch.delenv("GLORFINDEL_READ_ONLY", raising=False)
    monkeypatch.chdir(tmp_path)
    root = tmp_path / "runs"
    pins = {"console": aq.load_service_key("console").public, "bot": aq.load_service_key("bot").public}
    said: list[str] = []
    q = queue_watch.QueueWatch(WATCH, MagicMock(), root=root, pins=pins, say=said.append, inline=True,
                               environ={aq.FLAG_ENV: "1"}, read_only=False)
    return SimpleNamespace(root=root, q=q, said=said, tmp=tmp_path)


def _card(etype="mode_hold") -> str:
    return escalations.record(signal_id="watch-rule-1", resource_id=VM, action="isolate_vm", escalation_type=etype,
                              reason="held")


def _of(cid: str) -> dict:
    return next(e for e in escalations.all_escalations() if e["id"] == cid)


def _console(world, monkeypatch):
    pytest.importorskip("fastapi")
    from eregion_console import api
    from .console_client import console
    monkeypatch.setattr(api, "_RUNS", world.root)
    return console()


def _verify(doc, service="console", **kw):
    return sq.verify(json.dumps(doc), service=service, pins=kw.pop("pins", PINS), now=datetime.now(timezone.utc),
                     seen=aq.MemorySeen(), rate=aq.Rate())


ARGS = {"card": "c-1", "verdict": "right", "note": "", "cause": "", "ack": False}


# ── The kind of request: its fields, its domain, its operations ───────────────────────────────────────────

def test_a_request_of_the_local_state_is_its_own_kind_under_its_own_domain():
    doc = sq.new(CONSOLE, service="console", op="verdict", args=ARGS, by=BY)
    assert set(doc) == set(sq.FIELDS) and aq.kind_of(json.dumps(doc)) == aq.KIND_STATE
    assert sq.DOMAIN not in (aq.DOMAIN_REQUEST, aq.DOMAIN_CONFIG)
    req = _verify(doc)
    assert (req.op, req.args, req.verb, req.card_id) == ("verdict", ARGS, aq.KIND_STATE, "c-1")
    for domain in (aq.DOMAIN_REQUEST, aq.DOMAIN_CONFIG):        # signed for an action, a change: never read as one
        forged = {k: v for k, v in doc.items() if k != "sig"}
        forged["sig"] = CONSOLE.sign(domain, forged)
        with pytest.raises(aq.Refused) as r:
            _verify(forged)
        assert r.value.code == "bad_signature"
    with pytest.raises(aq.Refused) as r:                        # another service's key: never the console's
        _verify(sq.new(BOT, service="console", op="verdict", args=ARGS, by=BY))
    assert r.value.code == "wrong_service"
    with pytest.raises(aq.Refused) as r:                        # a field more
        _verify({**doc, "verb": "isolate_vm"})
    assert r.value.code == "malformed"


@pytest.mark.parametrize("service, signer, op, args, code", [
    ("console", CONSOLE, "write_jsonl", {"card": "c-1"}, "unknown_op"),
    ("bot", BOT, "approve_rule", {"proposal": "p-1"}, "op_not_allowed"),
    ("bot", BOT, "lesson", {"card": "c-1", "jours": 3, "note": ""}, "op_not_allowed"),
    ("console", CONSOLE, "verdict", {k: v for k, v in ARGS.items() if k != "cause"}, "malformed"),
    ("console", CONSOLE, "verdict", {**ARGS, "path": "../../x"}, "malformed"),
    ("console", CONSOLE, "verdict", {**ARGS, "ack": "yes"}, "malformed"),
    ("console", CONSOLE, "lesson", {"card": "c-1", "jours": True, "note": ""}, "malformed"),
    ("console", CONSOLE, "verdict", {**ARGS, "note": "x" * (sq.NOTE_MAX + 1)}, "malformed"),
    ("console", CONSOLE, "ack", {"card": "  "}, "malformed"),
])
def test_the_operations_are_a_closed_list_each_with_exactly_its_arguments(service, signer, op, args, code):
    with pytest.raises(aq.Refused) as r:
        _verify(sq.new(signer, service=service, op=op, args=args, by=BY), service=service)
    assert r.value.code == code


def test_the_bot_asks_its_buttons_gestures_and_the_console_them_all():
    assert sq.SERVICE_OPS["console"] == frozenset(sq.OPS)
    assert sq.SERVICE_OPS["bot"] == {"ack", "verdict", "confirm_proposed", "refuse_proposed", "skip", "hypothesis"}
    from glorfindel import state_requests
    assert set(state_requests.RUN) == set(sq.OPS)


# ── The console asks, the watch writes ────────────────────────────────────────────────────────────────────

def test_a_verdict_from_the_console_is_deposited_and_written_by_the_watch_alone(world, monkeypatch):
    """The route answers at once (``pending``); the card is untouched until the watch takes the request; the page
    then reads the route's former answer from the receipt, and the request is withdrawn."""
    client = _console(world, monkeypatch)
    cid = _card()
    out = client.post(f"/api/escalations/{cid}/verdict", json={"verdict": "right", "note": "seen"}).json()
    assert out["pending"] and out["op"] == "verdict" and out["follow"] == f"/api/queue/{out['request']}", out
    assert _of(cid).get("verdict") is None, "the console wrote the store"
    assert (aq.request_dir("console", world.root) / f"{out['request']}.json").exists()
    world.q.poll()
    got = client.get(out["follow"]).json()
    assert got["ok"] and got["verdict"] == "right" and got["state"] == "done" and got["verb"] == aq.KIND_STATE, got
    assert _of(cid)["verdict"] == "right" and _of(cid)["status"] == "pending"     # judged, not acknowledged
    assert not (aq.request_dir("console", world.root) / f"{out['request']}.json").exists(), "withdrawn"
    assert any("verdict of the local state → done" in s for s in world.said), world.said


def test_what_the_store_refuses_is_the_requests_refusal_with_its_words(world, monkeypatch):
    """A card gone: the watch refuses (``guard``), the page says the store's words, nothing written."""
    client = _console(world, monkeypatch)
    out = client.post("/api/escalations/no-such-card/verdict", json={"verdict": "right"}).json()
    world.q.poll()
    got = client.get(out["follow"]).json()
    assert not got.get("ok") and got["refused"] == "guard" and "no-such-card" in got["error"], got
    r = aq.read_receipt("console", out["request"], root=world.root, watch_public=WATCH.public)
    assert r["state"] == "refused" and r["code"] == "guard"


def test_a_skip_on_a_card_judged_already_is_refused_by_the_watch_with_its_reason(world, monkeypatch):
    """The store's guards replayed by the watch: a Skip on a card judged already, refused, its words."""
    client = _console(world, monkeypatch)
    cid = _card()
    client.post(f"/api/escalations/{cid}/verdict", json={"verdict": "right", "note": ""})
    world.q.poll()
    out = client.post(f"/api/escalations/{cid}/skip", json={"note": ""}).json()
    world.q.poll()
    got = client.get(out["follow"]).json()
    assert got["refused"] == "guard" and got["error"], got
    assert escalations.SKIPPED_FIELD not in _of(cid)


def test_the_ack_withdraws_the_cards_identity_requests_at_the_read_of_its_receipt(world, monkeypatch):
    """M9911 (IR1ce, re-anchored by FS1i): the card acknowledged by the watch — its identity requests withdrawn at
    the page's read of the receipt, before any read of the state."""
    from eregion_console import identity_requests
    client = _console(world, monkeypatch)
    cid = _card()
    settled: list = []
    monkeypatch.setattr(identity_requests, "settle", lambda pending, root: settled.append((pending, root)))
    out = client.post(f"/api/action/ack/{cid}", json={}).json()
    assert _of(cid)["status"] == "pending"
    world.q.poll()
    assert client.get(out["follow"]).json()["ok"]
    assert _of(cid)["status"] != "pending" and settled == [(None, world.root)]


def test_the_queue_off_a_gesture_is_refused_and_nothing_is_deposited_or_written(world, monkeypatch):
    client = _console(world, monkeypatch)
    monkeypatch.setenv(aq.FLAG_ENV, "0")
    cid = _card()
    out = client.post(f"/api/escalations/{cid}/verdict", json={"verdict": "right"}).json()
    assert out["error"] == aq.QUEUE_OFF and out["queue_off"] and not out.get("pending"), out
    assert _of(cid).get("verdict") is None
    assert not aq.request_dir("console", world.root).exists()


def test_the_watch_read_only_still_writes_its_own_store_never_azure(world, monkeypatch):
    world.q.read_only = True
    cid = _card()
    doc = sq.new(aq.load_service_key("console"), service="console", op="ack", args={"card": cid}, by=BY)
    aq.deposit(doc, world.root)
    world.q.poll()
    r = aq.read_receipt("console", doc["id"], root=world.root, watch_public=WATCH.public)
    assert r["state"] == "done" and r["verb"] == aq.KIND_STATE and _of(cid)["status"] != "pending"
    assert not world.q.connector.method_calls, "the watch called the connector for a request of its own store"


def test_a_request_replayed_is_refused_and_writes_nothing_twice(world):
    cid = _card()
    doc = sq.new(aq.load_service_key("console"), service="console", op="verdict",
                 args={**ARGS, "card": cid, "note": "first"}, by=BY)
    aq.deposit(doc, world.root)
    world.q.poll()
    first = _of(cid)
    assert first["verdict"] == "right"
    aq.receipt_path("console", doc["id"], world.root).unlink()
    world.q._judged.clear()                               # a watch restarted: its nonces' file holds it
    aq.deposit(doc, world.root)
    world.q.poll()
    r = aq.read_receipt("console", doc["id"], root=world.root, watch_public=WATCH.public)
    assert (r["state"], r["code"]) == ("refused", "replayed") and _of(cid) == first


# ── The bot asks, follows a moment, says ──────────────────────────────────────────────────────────────────

def _bot_ask(world, monkeypatch, op, args, *, poll=True, wait_s=None):
    from glorfindel import bot_state

    async def _pause(_s):
        if poll:
            world.q.poll()
        await asyncio.sleep(0)

    monkeypatch.setattr(bot_state, "_pause", _pause)
    user = SimpleNamespace(id=111, display_name="an operator")
    return asyncio.run(bot_state.ask(op, args, user, wait_s=wait_s))


def test_the_bots_click_is_done_once_the_watch_wrote_it(world, monkeypatch):
    cid = _card()
    result, said = _bot_ask(world, monkeypatch, "verdict", {**ARGS, "card": cid, "ack": True})
    assert (result, said) == ({"ok": True, "verdict": "right"}, "")
    assert _of(cid)["verdict"] == "right" and _of(cid)["status"] != "pending"      # judged and acknowledged
    assert not list(aq.request_dir("bot", world.root).glob("*.json")), "withdrawn"


def test_the_bots_click_refused_says_the_watchs_reason_never_done(world, monkeypatch):
    result, said = _bot_ask(world, monkeypatch, "skip", {"card": "no-such-card", "note": ""})
    assert result is None and said.startswith("✗ ") and "no-such-card" in said, said


def test_the_bot_may_not_ask_a_rule_its_click_never_offered(world, monkeypatch):
    result, said = _bot_ask(world, monkeypatch, "approve_rule", {"proposal": "p-1"})
    assert result is None and said.startswith("✗ ") and "may not ask approve_rule" in said, said


def test_the_bots_click_not_yet_taken_is_said_on_its_way_never_done(world, monkeypatch):
    cid = _card()
    result, said = _bot_ask(world, monkeypatch, "ack", {"card": cid}, poll=False, wait_s=0)
    assert result is None and said.startswith("⏳ asked to the watch") and "its receipt will say" in said, said
    assert _of(cid)["status"] == "pending"


def test_the_queue_off_the_bots_click_is_refused_with_its_way(world, monkeypatch):
    monkeypatch.setenv(aq.FLAG_ENV, "0")
    cid = _card()
    result, said = _bot_ask(world, monkeypatch, "ack", {"card": cid})
    assert result is None and said == f"✗ {aq.QUEUE_OFF}"
    assert _of(cid)["status"] == "pending"


# ── r1: the judgement acknowledged in its own request; the local state's own budget ──────────────────────────

def test_the_page_asks_the_ack_with_the_verdict_in_one_request(world, monkeypatch):
    """M719 (FS1i r1): the page's one click — ``ack: true`` — reaches the watch: judged and acknowledged by one
    request; anything but a JSON true is not asked (the card judged, still waiting)."""
    client = _console(world, monkeypatch)
    cid, other = _card(), _card("decision")
    out = client.post(f"/api/escalations/{cid}/verdict", json={"verdict": "right", "note": "", "ack": True}).json()
    loose = client.post(f"/api/escalations/{other}/verdict", json={"verdict": "right", "ack": "yes"}).json()
    world.q.poll()
    assert client.get(out["follow"]).json()["ok"] and client.get(loose["follow"]).json()["ok"]
    assert _of(cid)["verdict"] == "right" and _of(cid)["status"] != "pending"
    assert _of(other)["verdict"] == "right" and _of(other)["status"] == "pending"


def test_an_ack_that_fails_once_judged_is_said_apart_never_not_judged(world, monkeypatch):
    """The verdict is written: the acknowledgement's failure is said (``unacked``) on a request done — the page says
    « judged, not acknowledged », never « not judged » (JUG3, decision 4)."""
    client = _console(world, monkeypatch)
    cid = _card()

    def _broken(_card_id, note=""):
        raise OSError("disk full")

    monkeypatch.setattr(escalations, "resolve", _broken)
    out = client.post(f"/api/escalations/{cid}/verdict", json={"verdict": "wrong", "ack": True}).json()
    world.q.poll()
    got = client.get(out["follow"]).json()
    assert got["ok"] and got["state"] == "done" and got["unacked"] == "OSError: disk full", got
    assert _of(cid)["verdict"] == "wrong" and _of(cid)["status"] == "pending"


def test_a_skip_acknowledges_its_card_itself_never_a_second_ack_to_fail(world, monkeypatch):
    """M627 (FS1i r2): the Skip resolves its card in its own write (``escalations.skip``) — no ``ack`` asked of it,
    no second resolve after it: a failure of that second write never says « not acknowledged » on a card the Skip
    acknowledged already. The page's ``ack`` on a Skip is not passed on; the bot may not ask one (its args exact)."""
    client = _console(world, monkeypatch)
    cid = _card()

    def _broken(_card_id, note=""):
        raise OSError("disk full")

    monkeypatch.setattr(escalations, "resolve", _broken)
    out = client.post(f"/api/escalations/{cid}/skip", json={"note": "seen", "ack": True}).json()
    world.q.poll()
    got = client.get(out["follow"]).json()
    assert got["ok"] and got["state"] == "done" and "unacked" not in got, got
    assert _of(cid)["skipped"]["note"] == "seen" and _of(cid)["status"] == "resolved"
    assert sq.OPS["skip"] == {"card": str, "note": str}
    result, said = _bot_ask(world, monkeypatch, "skip", {"card": cid, "note": "", "ack": True})
    assert result is None and "args of skip are exactly card, note" in said, said


def _drain(world) -> None:
    """Poll until the queue is empty (``queue_watch.PER_POLL`` a service and a poll)."""
    while world.q.poll():
        pass


def test_a_batch_of_the_local_state_leaves_the_actions_budget_whole(world):
    """M712 (FS1i r1): as many verdicts as the actions' budget allows, then a request of the actions — never refused
    ``rate_limited``: the local state counts on its own (``state_rate``), never on the actions' counter."""
    key = aq.load_service_key("console")
    cards = [escalations.record(signal_id=f"watch-rule-{i}", resource_id=f"{VM}-{i}", action="isolate_vm",
                                escalation_type="mode_hold", reason="held") for i in range(aq.RATE_PER_MIN)]
    assert len(set(cards)) == aq.RATE_PER_MIN
    for cid in cards:
        aq.deposit(sq.new(key, service="console", op="verdict", args={**ARGS, "card": cid}, by=BY), world.root)
    _drain(world)
    assert all(_of(cid)["verdict"] == "right" for cid in cards)
    assert world.q.rate.take("console", datetime.now(timezone.utc)), "the actions' budget spent by the local state"


def test_the_local_state_is_bounded_on_its_own_its_refusal_said(world):
    """M717 (FS1i r1): past ``sq.RATE_PER_MIN`` a minute, a request of the local state is refused ``rate_limited``,
    saying which budget — a key taken floods the store no faster."""
    key = aq.load_service_key("console")
    docs = [sq.new(key, service="console", op="ack", args={"card": f"c-{i}"}, by=BY)
            for i in range(sq.RATE_PER_MIN + 1)]
    for doc in docs:
        aq.deposit(doc, world.root)
    _drain(world)
    got = [aq.read_receipt("console", d["id"], root=world.root, watch_public=WATCH.public) for d in docs]
    limited = [r for r in got if r.get("code") == "rate_limited"]
    assert len(limited) == 1, [r.get("code") for r in got]
    assert limited[0]["reason"] == f"more than {sq.RATE_PER_MIN} requests of the local state of this service in a minute"
    assert sq.RATE_PER_MIN > aq.RATE_PER_MIN


# ── r1: past the click's moment, the bot follows the receipt and says the watch's answer in the thread ────────

def _thread():
    discord = pytest.importorskip("discord")

    class _Thread(discord.Thread):
        """A Discord thread without Discord: what ``bot_state.later_in`` uses."""

        def __init__(self):
            self.sent, self.archived = [], ""

        async def send(self, text):
            self.sent.append(text)

        async def edit(self, archived, reason):
            self.archived = reason if archived else ""
    return _Thread()


def _follow(world, monkeypatch, op, args, esc, done_said, *, archive="", poll=True, take_s=None, stuck=False):
    """The click asked with ``later``, answered before the watch took it; then the watch polls (or not) and the
    background follow runs to its end, in the same loop."""
    from glorfindel import bot_state

    async def _pause(_s):
        await asyncio.sleep(0)

    monkeypatch.setattr(bot_state, "_pause", _pause)
    thread = _thread()
    user = SimpleNamespace(id=111, display_name="an operator")

    async def run():
        later = bot_state.later_in(thread, esc, done_said, archive=archive)
        out = await bot_state.ask(op, args, user, wait_s=0, later=later)
        assert not thread.sent, "said before the watch answered"
        if take_s is not None:
            monkeypatch.setattr(aq, "TAKE_S", take_s)
        if stuck:                           # a receipt that never turns final: the follow's own bound
            monkeypatch.setattr(aq, "follow", lambda *_a, **_k: {"state": "taken", "final": False})
        if poll:
            world.q.poll()
        await asyncio.gather(*bot_state._FOLLOWING)
        return out
    return (*asyncio.run(run()), thread)


def test_the_bots_click_past_its_moment_is_followed_said_in_its_thread_and_archived(world, monkeypatch):
    """Constat 3 (FS1i r1): « asked » is never the last word — the bot follows the receipt in the background, says
    the button's words once the watch wrote, and archives the VM's thread when nothing is left pending in it."""
    cid = _card()
    result, said, thread = _follow(world, monkeypatch, "verdict", {**ARGS, "card": cid, "ack": True}, _of(cid),
                                   lambda r: f"judged {r['verdict']}", archive="All escalations handled")
    assert result is None and said.startswith("⏳ asked to the watch") and "the bot follows its receipt" in said
    assert thread.sent == ["judged right"] and thread.archived == "All escalations handled", thread.sent
    assert _of(cid)["verdict"] == "right" and _of(cid)["status"] != "pending"
    assert not list(aq.request_dir("bot", world.root).glob("*.json")), "withdrawn"


def test_a_thread_with_a_card_still_pending_is_never_archived_by_the_follow(world, monkeypatch):
    cid = _card()
    escalations.record(signal_id="watch-rule-2", resource_id=VM, action="isolate_vm", escalation_type="decision",
                       reason="another")
    _, _, thread = _follow(world, monkeypatch, "ack", {"card": cid}, _of(cid), lambda _r: "acknowledged",
                           archive="All escalations acknowledged")
    assert thread.sent == ["acknowledged"] and thread.archived == "", "archived with a card still waiting in it"


def test_the_watchs_late_refusal_is_said_in_the_thread_with_its_reason(world, monkeypatch):
    cid = _card()
    esc = {**_of(cid), "id": "no-such-card"}
    _, _, thread = _follow(world, monkeypatch, "skip", {"card": "no-such-card", "note": ""}, esc,
                           lambda _r: "skipped", archive="All escalations handled")
    assert len(thread.sent) == 1 and thread.sent[0].startswith("✗ skip not written by the watch \\(")  # Discord's
    assert "no-such-card" in thread.sent[0] and "the card stays as it was" in thread.sent[0], thread.sent
    assert thread.archived == ""


def test_a_late_judgement_not_acknowledged_is_said_so_in_the_thread(world, monkeypatch):
    cid = _card()

    def _broken(_card_id, note=""):
        raise OSError("disk full")

    monkeypatch.setattr(escalations, "resolve", _broken)
    _, _, thread = _follow(world, monkeypatch, "verdict", {**ARGS, "card": cid, "ack": True}, _of(cid),
                           lambda _r: "judged", archive="All escalations handled")
    assert thread.sent == ["judged — ⚠ not acknowledged: OSError: disk full"], thread.sent
    assert thread.archived == "", "archived though its card still waits"


def test_a_request_never_taken_is_said_at_the_end_of_its_life_never_left_silent(world, monkeypatch):
    cid = _card()
    _, _, thread = _follow(world, monkeypatch, "ack", {"card": cid}, _of(cid), lambda _r: "acknowledged",
                           archive="All escalations acknowledged", poll=False, take_s=-1)
    assert len(thread.sent) == 1 and thread.sent[0].startswith("✗ ack not written by the watch")
    assert "did not take the request" in thread.sent[0], thread.sent
    assert thread.archived == "" and _of(cid)["status"] == "pending"


def test_a_receipt_that_never_turns_final_is_said_at_the_follows_bound(world, monkeypatch):
    cid = _card()
    _, _, thread = _follow(world, monkeypatch, "ack", {"card": cid}, _of(cid), lambda _r: "acknowledged",
                           archive="All escalations acknowledged", poll=False, take_s=-1, stuck=True)
    assert len(thread.sent) == 1 and thread.sent[0].startswith("⏳ ack \\(") and "its receipt will say" in thread.sent[0]
    assert thread.archived == "" and _of(cid)["status"] == "pending"


# ── r3 (the cross-review): what the watch says back, an Ack that touches nothing, a withdrawal that fails ─────

@pytest.mark.parametrize("op, args", [
    ("ack", {"card": "c-1\x1b[2J"}),
    ("verdict", {**ARGS, "cause": "\x1b]0;forged\x07"}),
    ("hypothesis", {"card": "c-1", "hypothese": "H1‮", "verdict": "right", "note": ""}),
    ("approve_rule", {"proposal": "p-1\nforged line"}),
])
def test_an_argument_that_is_not_printable_is_refused_never_quoted(op, args):
    """M628 (FS1i r3, XR): a card, a cause, a hypothesis, a proposal is said back in the watch's refusals — on its
    terminal (Rich lets ESC through) and in Discord. A console taken would write escape sequences there: such an
    argument is refused ``malformed`` at the verification, the character never quoted; the free note alone may hold
    a line break. The service never deposits one either (``deposit`` runs the same check)."""
    with pytest.raises(aq.Refused) as r:
        _verify(sq.new(CONSOLE, service="console", op=op, args=args, by=BY))
    assert r.value.code == "malformed" and "not printable" in str(r.value), r.value
    assert str(r.value).isprintable(), repr(str(r.value))
    assert _verify(sq.new(CONSOLE, service="console", op="verdict", args={**ARGS, "note": "seen\nthen left"}, by=BY))


def test_the_console_deposits_no_argument_that_is_not_printable(world, monkeypatch):
    client = _console(world, monkeypatch)
    out = client.post("/api/action/ack/c-1%1b%5b2J", json={}).json()
    assert not out.get("pending") and "not printable" in out.get("error", ""), out
    assert not list(aq.request_dir("console", world.root).glob("*.json")), "deposited"


def test_an_ack_of_a_card_the_store_does_not_know_is_refused_never_done(world, monkeypatch):
    """M646 (FS1i r3, XR): ``escalations.resolve`` does nothing, in silence, on a card it does not hold — the receipt
    said « done ». The watch refuses it (``guard``), its words said; a card resolved already stays a success (a second
    click)."""
    client = _console(world, monkeypatch)
    out = client.post("/api/action/ack/no-such-card", json={}).json()
    world.q.poll()
    got = client.get(out["follow"]).json()
    assert not got.get("ok") and got["refused"] == "guard" and "no-such-card not found" in got["error"], got
    cid = _card()
    for _ in range(2):
        out = client.post(f"/api/action/ack/{cid}", json={}).json()
        world.q.poll()
        assert client.get(out["follow"]).json()["ok"]
    assert _of(cid)["status"] == "resolved"


def test_a_judgement_asked_by_a_prefix_acknowledges_the_card_it_judged(world):
    """M647 (FS1i r3, XR): the store judges a card by a prefix of its id; its acknowledgement goes to that card's own
    id — never to the prefix, which resolves nothing (the card judged, left waiting, no « not acknowledged »)."""
    cid = _card()
    doc = sq.new(aq.load_service_key("console"), service="console", op="verdict",
                 args={**ARGS, "card": cid[:8], "ack": True}, by=BY)
    aq.deposit(doc, world.root)
    world.q.poll()
    r = aq.read_receipt("console", doc["id"], root=world.root, watch_public=WATCH.public)
    assert r["state"] == "done" and "unacked" not in r["result"], r
    assert _of(cid)["verdict"] == "right" and _of(cid)["status"] == "resolved"


def test_a_withdrawal_that_fails_never_hides_the_watchs_answer(world, monkeypatch, capsys):
    """M648 (FS1i r3, XR): the bot's request withdrawn once its receipt read is a cleaning apart — the directory
    unwritable, the click still says the watch's answer (and the follow past it, in the thread); its failure in
    the bot's log. The console's read of a receipt the same."""
    def _denied(*_a, **_k):
        raise PermissionError("read-only")

    monkeypatch.setattr(aq, "withdraw", _denied)
    cid = _card()
    assert _bot_ask(world, monkeypatch, "ack", {"card": cid}) == ({"ok": True}, "")
    result, said = _bot_ask(world, monkeypatch, "skip", {"card": "no-such-card", "note": ""})
    assert result is None and said.startswith("✗ ") and "no-such-card" in said, said
    assert "not withdrawn — PermissionError: read-only" in capsys.readouterr().out
    other = _card("decision")
    _, _, thread = _follow(world, monkeypatch, "verdict", {**ARGS, "card": other, "ack": True}, _of(other),
                           lambda r: f"judged {r['verdict']}")
    assert thread.sent == ["judged right"], thread.sent
    from eregion_console import action_requests
    monkeypatch.setattr(action_requests, "withdraw", _denied)
    client = _console(world, monkeypatch)
    last = _card("low_confidence")
    out = client.post(f"/api/escalations/{last}/verdict", json={"verdict": "right"}).json()
    world.q.poll()
    got = client.get(out["follow"])
    assert got.status_code == 200 and got.json()["ok"] and got.json()["verdict"] == "right", got.text
    assert "not withdrawn — PermissionError: read-only" in capsys.readouterr().out


def test_a_receipt_done_with_the_watchs_note_is_said_as_a_warning_never_done_alone():
    """FS1i r3 (XR): a receipt done with the watch's note (the page's ``receipt_note``) — the bot carries it in the
    result and says it beside the button's words, a warning; none on a receipt without it."""
    pytest.importorskip("discord")
    from glorfindel import bot_state
    result, said = bot_state._said({"final": True, "receipt": {"state": "done", "result": {"ok": True},
                                                                "reason": "the card was resolved already"}})
    assert said == "" and result == {"ok": True, bot_state.NOTE_FIELD: "the card was resolved already"}
    assert bot_state.unacked(result, {"id": "c-1"}) == " — ⚠ the watch says: the card was resolved already"
    plain, _ = bot_state._said({"final": True, "receipt": {"state": "done", "result": {"ok": True}, "reason": ""}})
    assert plain == {"ok": True} and bot_state.unacked(plain, {"id": "c-1"}) == ""
