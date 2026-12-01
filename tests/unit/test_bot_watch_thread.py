"""WTH1 (#1401; Jonathan's first model breaker on Discord, 30/11): a card of the watch — about no resource, the
console's `_isWatchCard` — where the bot posts it.

Before: its thread named « unknown » (the name of no resource), « Action — » and « Resource ? » that said nothing,
« Model's breaker tripped (the day's budget, or the provider's limit) » for a title the console says « Model breaker
tripped », and Context saying the title again. Now: the thread « the watch » — its key still "", so a card posted
before is found and edited where it is, the old « 🔴 unknown » renamed at its next use —; no Action, no Resource; the
console's title, to the byte (two literals, one truth: this test reads glorfindel.js); Context without the title.
Nothing the model reads: the bot's words are never in a cycle's memory.
"""
from __future__ import annotations

import asyncio
import re
from pathlib import Path

import pytest

pytest.importorskip("discord")

from glorfindel import bot, escalations  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
JS = (ROOT / "eregion_console" / "static" / "glorfindel.js").read_text(encoding="utf-8")
BREAKER = {"id": "e08b4cc3-0000", "escalation_type": "model_budget_tripped", "resource_id": "", "action": "",
           "reason": "Model breaker tripped on 2026-11-30 (UTC): the share of VM vm-example-01: …", "status": "pending",
           "suggested_steps": ["Read today's cards the model did not see, in To judge."]}


def test_a_card_of_the_watch_has_its_thread_the_watch():
    """M8907: its thread named « unknown » — the name of no resource."""
    assert bot._thread_key(BREAKER) == "" and bot._thread_name(bot._thread_key(BREAKER)) == "the watch"
    assert bot._thread_name("   ") == "the watch"
    vm = "/subscriptions/x/resourceGroups/rg/providers/Microsoft.Compute/virtualMachines/vm-example-01"
    assert bot._thread_name(vm) == "vm-example-01"                                    # a VM's, as before


class _Thread:
    def __init__(self, name):
        self.id, self.name, self.archived, self.edits = 7, name, False, []

    async def edit(self, **kw):
        self.edits.append(kw)
        self.name = kw.get("name", self.name)


@pytest.mark.parametrize("name,renamed", [("🔴 unknown", True), ("🔴 the watch", False), ("watch — the team's", False)])
def test_the_old_unknown_thread_is_renamed_its_messages_kept_in_it(name, renamed):
    """M8908: the watch's thread opened before WTH1 kept « unknown ». Renamed at its next use — the same thread, its
    messages in it, its key "" —; a name the bot gave since, or an operator's, kept."""
    thread = _Thread(name)

    async def go():
        return await bot._renamed_if_it_names_a_subscription(thread, "", bot._thread_name(""))
    assert asyncio.run(go()) is renamed
    assert thread.edits == ([{"name": "🔴 the watch"}] if renamed else [])


def test_the_title_is_the_console_s_to_the_byte():
    """M8910: two literals, one truth — each title of a card of the watch the console's own (`_ESC_TITLES`)."""
    block = re.search(r"const _ESC_TITLES = \{(.*?)\n\};", JS, re.S).group(1)
    console = dict(re.findall(r"^\s*([a-z_]+):\s*'((?:[^'\\]|\\.)*)',", block, re.M))
    for etype, title in escalations.WATCH_TITLES.items():
        assert console.get(etype) == title, etype
    assert bot._embed_title(BREAKER) == "🚨 Model breaker tripped"
    loss = {**BREAKER, "escalation_type": escalations.ESSENTIAL_LOSS_TYPE}
    assert bot._embed_title(loss) == "🚨 Essential priority lost outside the queue"
    # Filed on a resource, a card of these types keeps its title as before (never the watch's).
    on_vm = {**BREAKER, "resource_id": "/subscriptions/x/resourceGroups/rg/providers/Microsoft.Compute/virtualMachines/v"}
    assert bot._embed_title(on_vm) != "🚨 Model breaker tripped"


def test_no_field_that_says_nothing_nor_the_title_again():
    """M8909: « Action — » and « Resource ? » on a card about no resource and no action; Context saying the title."""
    _, fields = bot._embed_body(BREAKER)
    names = [n for n, _, _ in fields]
    assert "Action" not in names and "Resource" not in names and "Context" not in names
    assert "Next steps" in " ".join(names) or any(n.lower().startswith("next") for n in names)
    # The action breaker's alert keeps its label for a title and in Context, its perimeter in both (DJA1b's contract).
    exercises = {**BREAKER, "escalation_type": "action_breaker_tripped", "source": "exercise", "severity": "critical"}
    fields = {n: v for n, v, _ in bot._embed_body(exercises)[1]}
    assert "the exercises" in bot._embed_title(exercises) and "the exercises" in fields["Context"]
    assert "Action" not in fields and "Resource" not in fields
    # A card on a VM keeps its fields.
    _, fields = bot._embed_body({**BREAKER, "resource_id": "/subscriptions/x/resourceGroups/rg/providers/"
                                 "Microsoft.Compute/virtualMachines/v", "action": "isolate_vm"})
    assert {"Action", "Resource"} <= {n for n, _, _ in fields}


def test_nothing_the_model_reads_comes_from_the_bot():
    """Driver's bound: the bot is never read by the model — no module of the cycle's memory or prompt imports it."""
    for rel in ("glorfindel/memory.py", "glorfindel/agent.py"):
        source = (ROOT / rel).read_text(encoding="utf-8")
        assert "glorfindel.bot" not in source and "from glorfindel import bot" not in source, rel
        assert "WATCH_TITLES" not in source, rel
