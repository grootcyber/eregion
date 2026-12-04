"""IR1cm (#1611): the Discord card of an identity change shows the first 8 characters of the principal's object
id the operator types in ``make identity-act`` — from the proposal the watch signed, never from the store the
console writes (glorfindel/bot_identity.py). Fixed seeds, never a real key; no Discord reached."""
from __future__ import annotations

import ast
from datetime import datetime, timezone
from pathlib import Path

import pytest

pytest.importorskip("discord")

from eregion_core import identity_queue as iq  # noqa: E402
from eregion_core import watch_key  # noqa: E402
from glorfindel import bot, bot_identity  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
WATCH = watch_key.Signer(bytes(range(64, 96)))           # the watch's key, a fixed seed
STRANGER = watch_key.Signer(bytes(range(96, 128)))       # a key that is not the watch's (a console's)
NOW = datetime(2026, 12, 4, 22, 0, tzinfo=timezone.utc)
CARD = "card-1"
SP = "a1b2c3d4-0000-0000-0000-0000000000c2"              # placeholders, never a real id
OTHER = "e5f6a7b8-0000-0000-0000-0000000000c2"


def _proposal(target=SP, *, signer=WATCH, card=CARD, weight="heavy", name="app-target") -> dict:
    plan = {"tenant": "dir_tenant", "correlation_id": "c-1", "event_id": "c-1|x",
            "items": [{"n": 1, "verb": "entra_disable_principal", "by": "executor", "weight": weight,
                       "target": {"type": "servicePrincipal", "id": target, "name": name}}]}
    return iq.sign_proposal(iq.proposal_fields(card, plan, plan["items"][0]), signer, NOW)


def _card(*proposals, **kw) -> dict:
    return {"id": CARD, "escalation_type": "identity_change", "status": "pending", "action": "",
            "explanation": "a principal changed", "reason": "", "identity_proposals": list(proposals), **kw}


def _value(esc, key=WATCH.public) -> str:
    (title, value, inline), = bot_identity.confirm_fields(esc, key)
    assert title == bot_identity.TITLE and inline is False and len(value) <= 1024
    return value


def test_a_heavy_proposal_the_watch_signed_shows_its_8_characters():
    value = _value(_card(_proposal()))
    assert "type `a1b2c3d4`" in value and "app-target" in value and "entra_disable_principal" in value
    assert SP not in value                                  # the 8 characters, never the whole object id


def test_an_object_id_in_capitals_is_shown_in_lower_case():
    assert "type `a1b2c3d4`" in _value(_card(_proposal(SP.upper())))


def test_the_characters_come_from_the_proposal_never_from_the_card_the_console_writes():
    """The store says another target (its plan, its target, a field of its own): the proposal's are shown."""
    esc = _card(_proposal(), target={"kind": "identity", "object_id": OTHER},
                identity_plan={"items": [{"n": 1, "target": {"id": OTHER}}]}, target_prefix=OTHER[:8])
    value = _value(esc)
    assert "a1b2c3d4" in value and OTHER[:8] not in value


@pytest.mark.parametrize("proposal", [
    _proposal(signer=STRANGER),                             # signed by another key than the watch's
    _proposal(card="card-2"),                               # the watch's, for another card
    {**_proposal(), "target": {"type": "servicePrincipal", "id": OTHER, "name": "app-target"}},   # changed after
    {**_proposal(), "plane": "vm"},                         # another plane (its signature broken too)
])
def test_a_proposal_that_does_not_hold_is_said_not_shown_never_its_characters(proposal):
    value = _value(_card(proposal))
    assert bot_identity.NOT_SIGNED in value and "type `" not in value and OTHER[:8] not in value


def test_a_proposal_signed_by_the_watch_but_naming_no_object_id_shows_nothing():
    p = iq.sign_proposal({**iq.proposal_fields(CARD, *_plan_item()), "target": {"type": "x", "id": "nope"}},
                         WATCH, NOW)
    assert bot_identity.NOT_SIGNED in _value(_card(p))


def _plan_item():
    plan = {"tenant": "dir_tenant", "correlation_id": "c-1", "event_id": "c-1|x",
            "items": [{"n": 1, "verb": "entra_disable_principal", "by": "executor", "weight": "heavy",
                       "target": {"type": "servicePrincipal", "id": SP, "name": "app-target"}}]}
    return plan, plan["items"][0]


def test_no_key_pinned_shows_nothing_and_says_why(monkeypatch):
    monkeypatch.delenv(watch_key.KEY_ENV, raising=False)
    value = _value(_card(_proposal()), None)
    assert watch_key.KEY_ENV in value and "a1b2c3d4" not in value and "pins no watch key" in value


def test_a_key_mal_formed_is_said_not_a_key_never_absent_and_never_shown(monkeypatch):
    """IR1cm r1: parse_pin's reason, kept — a value that is no key is never said « no key », nor written out."""
    monkeypatch.setenv(watch_key.KEY_ENV, "ed25519:not-a-key-SECRETISH")
    value = _value(_card(_proposal()), None)
    assert f"{watch_key.KEY_ENV} is not a watch key" in value and "pins no watch key" not in value
    assert "SECRETISH" not in value and "a1b2c3d4" not in value and len(value) <= 1024


def test_the_key_read_is_the_one_the_bot_pins(monkeypatch):
    monkeypatch.setenv(watch_key.KEY_ENV, watch_key.public_text(WATCH.public))
    assert "type `a1b2c3d4`" in _value(_card(_proposal()), None)
    monkeypatch.setenv(watch_key.KEY_ENV, watch_key.public_text(STRANGER.public))
    assert bot_identity.NOT_SIGNED in _value(_card(_proposal()), None)


@pytest.mark.parametrize("esc", [
    _card(_proposal(weight="light")),                       # a light verb: one click, nothing typed
    _card(),                                                # no proposal
    {**_card(_proposal()), "escalation_type": "destructive_action"},   # not an identity card
    {**_card(), "identity_proposals": "a1b2c3d4"},
    None,
])
def test_no_field_where_nothing_is_typed(esc):
    assert bot_identity.confirm_fields(esc, WATCH.public) == []


def test_many_proposals_stay_in_one_field():
    value = _value(_card(*[_proposal(name=f"app-{n}" + "x" * 200) for n in range(9)]))
    assert value.count("type `a1b2c3d4`") == 4 and "5 more" in value


def test_a_name_from_outside_is_escaped():
    value = _value(_card(_proposal(name="@everyone `x` **bold**")))
    assert "@everyone" not in value and "**bold**" not in value


def test_the_card_s_type_and_field_are_the_queue_s_and_the_bot_never_imports_the_queue():
    assert (bot_identity.CARD_TYPE, bot_identity.CARD_FIELD) == (iq.CARD_TYPE, iq.CARD_FIELD)
    tree = ast.parse((ROOT / "glorfindel" / "bot_identity.py").read_text())
    names = {a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
    names |= {f"{n.module}.{a.name}" for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) for a in n.names}
    assert not any("identity_queue" in name for name in names)


def test_the_discord_embed_carries_the_field(monkeypatch):
    monkeypatch.setenv(watch_key.KEY_ENV, watch_key.public_text(WATCH.public))
    _, fields = bot._embed_body(_card(_proposal()))
    assert any(name == bot_identity.TITLE and "type `a1b2c3d4`" in value for name, value, _ in fields)
