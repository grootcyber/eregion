"""DOS7 (#1321; `docs/design/dossier-isolation.md` §4.3, Q5): the dossier of an isolation in its VM's thread — a
notice at each settled step (0, 1, 2, the settling), once per key (the dossier and its step), the line at a
glance and the unreadable first, within one Discord message.

On the fake Azure (tests/unit/fake_azure.py) and the fake runner of Log Analytics of DOS5, a fake webhook
(`requests.post` caught) and a fake Discord thread: no cloud call, no model call, nothing sent. Mutants
M6998–M6999 (`scripts/mutants/DOS7.py`).
"""
from __future__ import annotations

import asyncio
from datetime import timedelta

import pytest

from glorfindel import dossier, dossier_notice, dossier_pass, escalations, vm_notices

from . import test_judge_card as _jug1
from .test_dossier_kql import Kql, _pass
from .test_dossier_reads import OS_WRITE, T, World, _budget, _doc, _dossier, _facts, _state

HOOK = "https://hooks.example.invalid/eregion"
SUB = "12345678-1234-1234-1234-123456789abc"


@pytest.fixture(autouse=True)
def _env(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    for var in ("GLORFINDEL_WEBHOOK_URL", "DISCORD_BOT_TOKEN", "GLORFINDEL_DISCORD_BOT", "DISCORD_CHANNEL_ID",
                "EREGION_REF", "EREGION_REVISION", "GLORFINDEL_OWN_CALLERS", "GLORFINDEL_ARM_BUDGET_PER_MIN",
                "GLORFINDEL_LA_BUDGET_PER_MIN", "GLORFINDEL_DOSSIER_LA_BUDGET_PER_MIN"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("AZURE_CLIENT_ID", "55555555-5555-5555-5555-555555555555")
    monkeypatch.setenv("GLORFINDEL_BACKUP_VAULT", "rsv-bench")


class _Took:
    status_code = 200
    headers: dict = {}


@pytest.fixture
def posts(monkeypatch):
    """The webhook set, the bot not: every POST caught, none sent."""
    import requests
    monkeypatch.setenv("GLORFINDEL_WEBHOOK_URL", HOOK)
    sent: list[dict] = []

    def post(url, json=None, timeout=None):
        sent.append({"url": url, **json})
        return _Took()
    monkeypatch.setattr(requests, "post", post)
    return sent


@pytest.fixture
def bot_on(monkeypatch, posts):
    """The bot configured and alive: the webhook keeps quiet for the notices."""
    from glorfindel import bot_beat
    monkeypatch.setenv("GLORFINDEL_DISCORD_BOT", "1")
    monkeypatch.setenv("DISCORD_CHANNEL_ID", "1")
    bot_beat.write()
    return posts


def _said() -> list[dict]:
    return [n for n in vm_notices._read() if n.get("kind") == dossier_notice.KIND]


def _steps() -> list[str]:
    return [n["detail"]["etape"] for n in _said()]


def _notice(step: str) -> dict:
    return next(n for n in _said() if n["detail"]["etape"] == step)


# ── Once per key: the dossier and its step ──────────────────────────────────────────────────────────

def test_each_settled_step_is_said_once_its_own_key_never_twice():
    w, kql = World().bree(), Kql()
    path = _dossier(w)
    assert _steps() == ["0"]                                           # step 0, at the end of the cycle
    assert [r["etape"] for r in _pass(w, kql)] == ["1"]
    assert _steps() == ["0", "1"]
    w.now += timedelta(minutes=1)
    assert [r["issue"] for r in _pass(w, kql)] == ["regle"]
    assert _steps() == ["0", "1", "settled"]
    assert _pass(w, kql, now=w.now + timedelta(hours=1)) == []
    keys = [n["key"] for n in _said()]
    assert len(set(keys)) == 3 and all(k.startswith(f"dossier:{path.name}:") for k in keys)
    assert {n["resource_id"] for n in _said()} == {w.vm}                 # the VM's own thread
    # Said again — a pass that would say it twice, a restart of the watch: the key is taken, nothing said.
    for step in ("0", "1", "settled"):
        assert dossier_notice.say(path, _doc(path), step, w.now.isoformat()) == "already"
    assert len(_said()) == 3


def test_step_2_is_said_once_the_cut_is_settled():
    from glorfindel.response import state as st
    w = World(at=T + timedelta(minutes=3)).bree()
    state = _state(w.vm)
    state.update(action="isolate_vm", escalate=False, mode_hold=False,
                 outcome={"status": "isolated", "executed": True, "verified": True, "drain": {"status": "pending"}})
    st._save_isolation_state(w.vm, {"resource_id": w.vm, "isolated_at": (T + timedelta(seconds=20)).isoformat(),
                                    "placements": [], "drain": {"status": "pending"},
                                    "drains_at": [(T + timedelta(seconds=26)).isoformat()]})
    dossier.at_cycle_end(state, True, "real", "", now=T.timestamp() + 60)
    dossier_pass.reads_pass(w.c, now=w.now, budget=_budget())
    w.now = T + timedelta(minutes=8)
    st._save_isolation_state(w.vm, {**st._load_isolation_state(w.vm), "drain": {"status": "drained"},
                                    "drain_ended_at": (T + timedelta(seconds=460)).isoformat()})
    assert [r["etape"] for r in dossier_pass.reads_pass(w.c, now=w.now, budget=_budget())] == ["2"]
    assert _steps() == ["0", "1", "2"]
    two = _notice("2")
    assert two["title"] == "Dossier of the isolation · step 2, the cut settled"
    assert "F5b drain" in two["text"]                                   # what step 2 read again


def test_a_reading_again_says_nothing_of_its_own_the_settling_says_it():
    w = World(at=T + timedelta(minutes=2))
    w.f.metric(w.vm, OS_WRITE, T.replace(second=0), 9.4e6, delay_s=240)       # the host, four minutes late
    path, kql = _dossier(w), Kql()
    _pass(w, kql)
    host = _notice("1")["text"].split("\n")[0].split(" · Host: ")[1]
    assert "waiting" in host.split(" · ")[0]                            # the host late: pending, never empty
    w.now = T + timedelta(minutes=5, seconds=30)
    assert [r["etape"] for r in _pass(w, kql)] == ["1 bis"]
    assert _facts(path)[("F2", "host_metric")]["etat"] == "lu"
    assert _steps() == ["0", "1"]
    for minutes in (36, 37):
        w.now = T + timedelta(minutes=minutes)
        _pass(w, kql)
    assert _steps() == ["0", "1", "settled"]
    settled = _notice("settled")
    assert settled["title"] == "Dossier of the proposal · settled"
    # What « 1 bis » read again is said at the settling, with what the settling wrote.
    assert "read · F2 host_metric" in settled["text"] or "more fact(s)" in settled["text"]
    assert "waiting" not in settled["text"].split("\n")[0]


def test_a_dossier_not_composed_says_its_settling_once():
    w = World().bree()
    budget = _budget()
    budget.take(budget.per_min())                                       # the minute held
    path = _dossier(w)
    doc = _doc(path)
    doc["critique"] = False
    dossier._write(path, doc)
    assert [r["issue"] for r in dossier_pass.reads_pass(w.c, now=w.now, budget=budget)] == ["non_compose"]
    assert _steps() == ["0", "settled"]
    settled = _notice("settled")
    assert settled["title"] == "Dossier of the proposal · settled, its reads of Azure not composed"
    assert "not composed: ceiling reached · F1 platform_reads" in _all_lines("settled")   # its reads of Azure, held
    assert dossier_pass.reads_pass(w.c, now=w.now + timedelta(hours=1), budget=_budget()) == []
    assert _steps() == ["0", "settled"]


def test_a_detection_attributed_to_no_vm_says_its_step_0_marked():
    w = World()
    name = dossier.at_cycle_end(_state(w.vm, attribution="unattributed"), True, "exercise", "run-1",
                                now=T.timestamp() + 60)
    assert name and _steps() == ["0"]
    zero = _notice("0")
    assert zero["title"] == "Dossier of the proposal (exercise, unattributed) · step 0, what the cycle knows"
    assert zero["text"].startswith("Platform: not applicable · ")       # « no read of Azure, no VM attributed »


# ── What it says: the glance line, the unreadable first ─────────────────────────────────────────────

def test_the_notice_says_the_glance_line_then_the_unreadable_first_then_what_its_step_read():
    w = World().bree()
    _dossier(w)
    _pass(w, Kql(fails={"ssh_logins"}))
    lines = _notice("1")["text"].split("\n")
    glance = lines[0]
    assert glance.startswith("Platform: ") and "Logins: unreadable (2 of 3)" in glance and " · Host: " in glance
    facts = lines[1:-1]
    assert len(facts) == dossier_notice.FACTS_SAID and lines[-1].endswith("more fact(s) on the console's card")
    states = [ln.split(" · ")[0] for ln in facts]
    assert states[:2] == ["unreadable", "unreadable"] and "F4a ssh_accepted" in facts[0]
    assert "why: the query did not complete" in facts[0] and "[guest, forgeable]" in facts[0]
    assert "(to measure)" in facts[0]
    # M9779 (DOS9, #1485): the author beside the code, apart from the why — after it, it read as the refusal's.
    assert "F4a ssh_accepted [guest, forgeable] — " in facts[0]
    assert facts[0].index("[guest, forgeable]") < facts[0].index(" — why: ")
    words = ["unreadable", "not composed", "waiting", "read", "empty", "not applicable"]
    ranks = [next(i for i, w_ in enumerate(words) if s.startswith(w_)) for s in states]
    assert ranks == sorted(ranks)                     # unreadable, not composed, waiting, read, empty, not applicable


def test_a_query_its_budget_off_or_held_is_said_not_composed_never_empty():
    from .test_dossier_kql import _la
    w = World().bree()
    _dossier(w)
    _pass(w, Kql(), la=_la(0))                                          # the dossier's queries of KQL off
    lines = _notice("1")["text"].split("\n")
    assert "Logins: not composed: off" in lines[0] and "Recurrence: not composed: off" in lines[0]
    off = [ln for ln in _all_lines("1").split("\n") if ln.startswith("not composed: off · ")]
    assert len(off) >= 4 and all("why: not composed" in ln for ln in off)
    # Its cap reached, not off: « ceiling reached », as the console says it (DOS6).
    f = {"code": "F4a", "id": "ssh_accepted", "etat": "illisible",
         "pourquoi": "not composed: the dossier's Log Analytics budget of the minute is held (5 of 5 queries)"}
    assert dossier_notice.fact_line(f).startswith("not composed: ceiling reached · F4a")


def test_each_state_is_said_as_it_is_an_unknown_one_unreadable_never_shown_empty():
    doc = {"faits": [{"code": "F1a", "id": "backup_job", "etat": "forged", "dit": "x"},
                     {"code": "F1b", "id": "extensions_log", "etat": "illisible", "dit": "y", "pourquoi": "403"},
                     {"code": "F4a", "id": "ssh_accepted", "etat": "vide", "dit": "no line"},
                     {"code": "F6d", "id": "model", "etat": "sans_objet", "dit": "z"},
                     {"code": "X9", "id": "loose", "etat": "lu", "dit": "a code of no family"}]}
    assert dossier_notice.glance(doc) == ("Platform: unreadable (2 of 2) · Logins: empty · Decision: not applicable"
                                          " · Other: a code of no family")
    lines, left = dossier_notice.facts_said("x.json", doc, "settled", "2026-01-01T00:00:00+00:00")
    assert lines[0] == "unreadable · F1a backup_job — x — why: unknown state 'forged'" and left == 1
    assert lines[1] == "unreadable · F1b extensions_log — y — why: 403"
    assert lines[2:] == ["read · X9 loose — a code of no family", "empty · F4a ssh_accepted — no line"]
    # With a step said before it, a step says what was written since; one of a state unknown, always.
    doc["compose_a"], doc["etapes"] = "2026-01-01T00:00:00+00:00", {"0": "2026-01-01T00:00:00+00:00"}
    dossier_notice.say(dossier.DOSSIER_DIR / "x.json", doc, "0", doc["compose_a"])
    lines, _ = dossier_notice.facts_said("x.json", doc, "1", "2026-01-01T00:01:00+00:00")
    assert lines == ["unreadable · F1a backup_job — x — why: unknown state 'forged'"]
    assert dossier_notice.glance({"faits": "not a list"}) == "Facts: unreadable (the dossier holds no list of facts)"
    assert dossier_notice.glance({"faits": []}) == "Facts: none in the dossier"


# ── Every fact said once: since the last step said ──────────────────────────────────────────────────

def test_what_a_pass_of_kql_alone_wrote_before_step_1_is_said_at_step_1():
    """The review's probe: a critical dossier waits for ARM's budget while its queries of KQL run alone; F4a,
    unreadable then, is said at step 1, first."""
    from .test_dossier_kql import _la
    w, kql = World().bree(), Kql(fails={"ssh_logins"})
    _dossier(w)
    held = _budget()
    held.take(held.per_min())
    assert [r["issue"] for r in dossier_pass.reads_pass(w.c, now=w.now, budget=held, kql=kql, la_budget=_la())] \
        == ["attente_budget"]
    assert _steps() == ["0"]                                           # a pass of KQL alone: no notice
    w.now += timedelta(seconds=30)
    _pass(w, kql)
    assert _steps() == ["0", "1"]
    assert _notice("1")["text"].split("\n")[1].startswith("unreadable · F4a ssh_accepted")


def test_what_1_bis_read_again_before_step_2_is_said_at_step_2():
    from glorfindel.response import state as st
    w = World(at=T + timedelta(minutes=2))
    w.f.metric(w.vm, OS_WRITE, T.replace(second=0), 9.4e6, delay_s=240)       # the host, four minutes late
    state = _state(w.vm)
    state.update(action="isolate_vm", escalate=False, mode_hold=False,
                 outcome={"status": "isolated", "executed": True, "verified": True, "drain": {"status": "pending"}})
    st._save_isolation_state(w.vm, {"resource_id": w.vm, "isolated_at": (T + timedelta(seconds=20)).isoformat(),
                                    "placements": [], "drain": {"status": "pending"},
                                    "drains_at": [(T + timedelta(seconds=26)).isoformat()]})
    dossier.at_cycle_end(state, True, "real", "", now=T.timestamp() + 60)
    kql = Kql()
    _pass(w, kql)
    w.now = T + timedelta(minutes=5, seconds=30)
    assert [r["etape"] for r in _pass(w, kql)] == ["1 bis"]            # the host read again
    w.now = T + timedelta(minutes=8)
    st._save_isolation_state(w.vm, {**st._load_isolation_state(w.vm), "drain": {"status": "drained"},
                                    "drain_ended_at": (T + timedelta(seconds=460)).isoformat()})
    assert [r["etape"] for r in _pass(w, kql)] == ["2"]
    two = _notice("2")["text"]
    assert two.count("\n") >= 2 and ("F2 host_metric" in two or "more fact(s)" in two)
    assert "F2 host_metric" in _all_lines("2")


def _all_lines(step: str) -> str:
    """Every fact a step's notice would say, its cap of four aside."""
    n = _notice(step)
    path = dossier.DOSSIER_DIR / n["detail"]["dossier"]
    doc = _doc(path)
    saved, dossier_notice.FACTS_SAID = dossier_notice.FACTS_SAID, 100
    try:
        lines, _ = dossier_notice.facts_said(path.name, doc, step, n["at"])
    finally:
        dossier_notice.FACTS_SAID = saved
    return "\n".join(lines)


def test_a_notice_lost_has_its_facts_said_by_the_next_step(monkeypatch):
    """The store refused step 1's notice (a full disk): it is not a step said — its facts are said at the
    settling, F4a among them."""
    w, kql = World().bree(), Kql(fails={"ssh_logins"})
    _dossier(w)
    real = vm_notices._record

    def refused(notice):
        if notice["key"].endswith(":1"):
            raise OSError("No space left on device")
        return real(notice)
    monkeypatch.setattr(vm_notices, "_record", refused)
    _pass(w, kql)
    assert _steps() == ["0"]                                            # lost, said in the log
    monkeypatch.setattr(vm_notices, "_record", real)
    w.now += timedelta(minutes=1)
    _pass(w, kql)
    assert _steps() == ["0", "settled"]
    assert _notice("settled")["text"].split("\n")[1].startswith("unreadable · F4a ssh_accepted")


def test_the_bot_mute_a_dossier_s_notice_is_never_relayed_by_the_webhook(posts, monkeypatch):
    """The bot configured and mute (no heartbeat), a webhook set: the notices wait for the bot (they are not in
    `RELAY_KINDS`), the webhook carries none of them; the console's card holds the dossier."""
    from glorfindel import bot_beat
    monkeypatch.setenv("GLORFINDEL_DISCORD_BOT", "1")
    monkeypatch.setenv("DISCORD_CHANNEL_ID", "1")
    bot_beat.clear()
    w, kql = World().bree(), Kql()
    _dossier(w)
    _pass(w, kql)
    for _ in range(2):
        vm_notices.relay_pass()
    assert posts == [] and [n["via"] for n in _said()] == ["bot", "bot"]


def test_a_store_written_by_another_hand_keeps_four_facts_counting_the_rest():
    lines = ["glance"] + [f"fact {i}" for i in range(9)] + ["+3 more fact(s) on the console's card"]
    kept, left = dossier_notice._split({"text": "\n".join(lines)})
    assert kept == ["glance", "fact 0", "fact 1", "fact 2", "fact 3"] and left == 3 + 5


# ── At its post: inert, masked, within one Discord message ──────────────────────────────────────────

def _heavy(n: int = 30) -> dict:
    """A dossier whose facts say, in the guest's words, all Discord reads as Markdown: each escaped, twice
    its length."""
    marks = "*_`|~" * 120
    return {"resource_id": "/subscriptions/s/resourceGroups/rg-bench/providers/Microsoft.Compute/virtualMachines/vm-x",
            "compose_a": "2026-11-10T02:36:56+00:00", "perimetre": "isolation",
            "faits": [{"code": f"F{1 + i % 6}x", "id": f"fact{i}", "etat": "illisible" if i % 2 else "lu",
                       "dit": marks, "pourquoi": marks, "auteur": "invité, forgeable",
                       "lu_a": "2026-11-10T02:36:56+00:00"} for i in range(n)]}


def test_the_message_never_passes_discord_s_limit_and_counts_what_it_drops(bot_on):
    doc = _heavy()
    path = dossier.DOSSIER_DIR / "vm-x-00000000-00000000.json"
    assert dossier_notice.say(path, doc, "1", doc["compose_a"]) == "bot"
    [notice] = vm_notices.for_bot()
    msg = vm_notices.bot_message(notice)
    assert len(msg) <= dossier_notice.DISCORD_MAX
    lines = msg.split("\n")
    assert lines[0] == "📋 **Dossier of the isolation · step 1, the reads of Azure** · `vm-x`"
    assert lines[1].startswith("> Platform: ")                          # the glance line, kept first
    shown = [ln for ln in lines[2:-1]]
    assert lines[-1] == f"> \\+{30 - len(shown)} more fact\\(s\\) on the console's card"
    assert all(ln.startswith("> unreadable") for ln in shown)
    hook = vm_notices.webhook_payload(notice)["text"]
    assert len(hook) <= dossier_notice.DISCORD_MAX and "more fact(s) on the console's card" in hook


def test_a_glance_line_alone_too_long_is_cut_never_past_the_limit():
    from glorfindel.chat_text import discord_text
    msg = dossier_notice._fit("head", ["*" * 5000, "fact"], 3, discord_text, 200)
    assert len(msg) <= 200 and msg.startswith("head\n> \\*")
    assert msg.endswith("…\n> \\+4 more fact\\(s\\) on the console's card")       # the fact dropped, counted
    assert len(dossier_notice._fit("head", ["*" * 5000], 0, discord_text, 200)) >= 198      # the cut, at its longest


def test_nothing_from_outside_is_written_raw_nor_a_subscription_s_id(bot_on):
    rid = f"/subscriptions/{SUB}/resourceGroups/rg-bench/providers/Microsoft.Compute/virtualMachines/vm-y"
    doc = {"resource_id": rid, "compose_a": "2026-11-10T02:36:56+00:00", "perimetre": "isolation",
           "faits": [{"code": "F4a", "id": "ssh_accepted", "etat": "lu", "auteur": "invité, forgeable",
                      "dit": f"@everyone [support](https://evil.example) **root** from {rid}",
                      "lu_a": "2026-11-10T02:36:56+00:00"}]}
    dossier_notice.say(dossier.DOSSIER_DIR / "vm-y.json", doc, "0", doc["compose_a"])
    [notice] = vm_notices.for_bot()
    assert "@everyone" in notice["text"]                                # the store keeps the text as written
    msg = vm_notices.bot_message(notice)
    assert "@​everyone" in msg and "\\[support\\]\\(https://evil.example\\)" in msg and "\\*\\*root" in msg
    assert SUB not in msg and "vm-y \\(groupe rg-bench\\)" in msg
    hook = vm_notices.webhook_payload(notice)["text"]
    assert "](https" not in hook and SUB not in hook and "@​everyone" in hook


def test_the_bot_posts_it_in_the_vm_s_thread_once_its_lines_kept(bot_on):
    from .test_drain_closure import _bot
    w = World().bree()
    _dossier(w)
    threads: dict = {}
    b, opened = _bot(threads)
    assert asyncio.run(b._post_notices(None)) == 1
    assert opened == [(w.vm, False)]                                    # its VM's thread, the role not pinged
    [msg] = threads[w.vm].sent
    assert msg.startswith("📋 **Dossier of the proposal · step 0, what the cycle knows** · `vm-dos4`\n> ")
    assert len(msg.split("\n")) >= 3 and len(msg) <= dossier_notice.DISCORD_MAX
    assert asyncio.run(b._post_notices(None)) == 0
    assert bot_on == []                                                 # the webhook said nothing


def test_without_the_bot_the_webhook_says_it_never_waited_for_by_the_dossier_s_thread(posts):
    w, kql = World().bree(), Kql()
    _dossier(w)                                                         # step 0: the cycle's thread, posted
    assert [p["text"].split("\n")[0] for p in posts] == [
        ":clipboard: *Dossier of the proposal · step 0, what the cycle knows*  |  `vm-dos4`"]
    _pass(w, kql)                                                       # step 1: queued, never waited for
    assert len(posts) == 1 and _notice("1")["via"] == vm_notices.OUTBOX
    vm_notices.relay_pass()
    assert len(posts) == 2 and "step 1, the reads of Azure" in posts[1]["text"]
    assert len(posts[1]["text"]) <= dossier_notice.DISCORD_MAX
    vm_notices.relay_pass()
    assert len(posts) == 2


# ── The announcement of an autonomous isolation names its dossier ───────────────────────────────────

azure = _jug1.azure          # web on its own NSG, the real connector on the fake Azure (JUG1)


def test_an_autonomous_isolation_its_card_its_announcement_then_its_dossier_one_thread_one_ping(
        azure, bot_on, monkeypatch):
    """The whole cycle, as the watch runs it: the card, the announcement naming its dossier, then the
    dossier's step 0 — all in the VM's thread, the role pinged once, by the card (JUG1); the card's embed as
    it was, its dossier never a field of it (Q5)."""
    import glorfindel.agent as agent
    pytest.importorskip("discord")
    monkeypatch.setattr(agent, "CycleMemory", _jug1.FakeMemory)
    _f, c = azure
    _jug1._respond(c, _jug1._ransomware(), "isolate_vm")
    [card] = _jug1._cards()
    assert [n["kind"] for n in vm_notices.for_bot()] == [escalations.EXECUTED_TYPE, dossier_notice.KIND]
    threads: dict = {}
    b = _jug1._bot(threads)

    async def turn():
        await b._post_escalation(None, card)
        return await b._post_notices(None)
    assert asyncio.run(turn()) == 2
    assert list(threads) == [_jug1.WEB.lower()]                          # one thread, the VM's
    embed, announced, said = threads[_jug1.WEB.lower()].sent
    assert "Dossier" not in str(embed["embed"].to_dict())                # never a field of the card
    assert escalations.DOSSIER_IN_THREAD in announced["content"]
    assert said["content"].startswith("📋 **Dossier of the isolation · step 0, what the cycle knows** · `web`")
    assert sum(f"<@&{_jug1.ROLE}>" in str(m.get("content") or "") for m in (announced, said)) == 0
    assert bot_on == []                                                  # nothing in the channel

def test_the_announcement_of_an_isolation_says_where_its_dossier_is():
    rid = "/subscriptions/s/resourceGroups/rg/providers/Microsoft.Compute/virtualMachines/vm-z"
    _, text, _, payload = escalations._action_words("isolate_vm", rid, "run-1", 0.9, "why", True, "T1486",
                                                    "high", "", "abcdef1234", "full_auto")
    assert escalations.DOSSIER_IN_THREAD in text and escalations.DOSSIER_BY_WEBHOOK in payload["text"]
    assert text.index(escalations.DOSSIER_IN_THREAD) < text.index("why")       # never lost to a cut
    _, text, _, payload = escalations._action_words("block_suspicious_ip", rid, "run-1", 0.9, "why", True, "",
                                                    "", "", "", "")
    assert "Dossier" not in text and "Dossier" not in payload["text"]   # a block alone has no dossier


# ── ENG1m: what a dossier filed before ENG1m wrote in French, read back in either language ─────────────────

@pytest.mark.parametrize("measure", ["to measure (DH2)", "à mesurer (DH2)", "to measure (DH5 measured 12/11; DH13)"])
def test_a_fact_to_measure_is_said_so_whether_its_dossier_was_filed_in_french_or_in_english(measure):
    """DOS4 wrote « à mesurer (DH…) » until ENG1m, « to measure (DH…) » since; a dossier is kept 30 days after
    its lift, so the notice reads both (`TO_MEASURE_FILED`): never a fact to measure said measured."""
    f = {"code": "F1a", "id": "backup_job", "etat": "lu", "dit": "x", "mesure": measure}
    assert dossier_notice.fact_line(f).endswith("(to measure)")
    assert not dossier_notice.fact_line({**f, "mesure": "local"}).endswith("(to measure)")
    assert dossier_notice.TO_MEASURE_FILED in dossier_notice.TO_MEASURE


@pytest.mark.parametrize("why", ["the dossier's reads of Azure off (GLORFINDEL_ARM_BUDGET_PER_MIN=0)",
                                 "lectures d'Azure du dossier éteintes (GLORFINDEL_ARM_BUDGET_PER_MIN=0)"])
def test_the_reads_of_azure_turned_off_are_said_off_in_either_language(why):
    """The reason `dossier_pass._budget_why` writes when the dossier's ARM budget is 0, in English since ENG1m,
    in French before: « off » both ways (its variable at 0), here and on the console's card."""
    from eregion_console import dossier_view
    assert dossier_notice._not_composed(why) == dossier_notice.OFF
    assert dossier_view._not_composed(why) == dossier_view.OFF
    held = why.replace("=0", "=60").replace(" off ", " held ").replace(" éteintes ", " tenues ")
    assert dossier_notice._not_composed(held) == dossier_notice.CEILING


def test_the_budget_s_reason_said_off_or_held_is_read_so():
    """What `_budget_why` writes is read back by the notice and the console: off at 0, its ceiling else."""
    class _B:
        env, service = "GLORFINDEL_ARM_BUDGET_PER_MIN", "ARM"

        def __init__(self, cap):
            self.cap = cap

        def per_min(self):
            return self.cap

        def used(self):
            return {"dossier": self.cap}
    assert dossier_notice._not_composed(dossier_pass._budget_why(_B(0))) == dossier_notice.OFF
    assert dossier_notice._not_composed(dossier_pass._budget_why(_B(60))) == dossier_notice.CEILING
