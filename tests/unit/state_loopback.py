"""FS1i (#1770): the console's and the bot's gestures on the local state, run in the test's process — a loopback.

In production the console and the bot deposit a signed request (eregion_core/state_queue.py) that the watch takes
at its next poll and writes (glorfindel/state_requests.py). A test of a route or a button wants what the gesture
did to the store, and what the page or the click says of it: the loopback runs the watch's very function, in line,
and answers what the page reads from the receipt (``api._queue_answer``: the result merged, or the refusal with
its reason) — the same words. The way through the queue itself (signature, deposit, the watch's poll, the receipt,
``_settled``) and the queue off (the suite's default, ``EREGION_ACTION_QUEUE=0``, which the loopback does not
read: it stands for a queue that works) are tested end to end in tests/unit/test_state_queue.py, under ``@pytest.mark.real_state_queue``.
"""
from __future__ import annotations

from types import SimpleNamespace


def _run(op: str, args: dict) -> tuple[str, dict | None, str]:
    from eregion_core import state_queue as sq
    from glorfindel import state_requests
    if op not in sq.OPS or (why := sq.args_refusal(op, dict(args))):
        return "error", None, f"not a request of the local state: {op!r}" if op not in sq.OPS else why
    return state_requests.run(SimpleNamespace(op=op, args=dict(args)))


async def console_ask(op: str, args: dict) -> dict:
    """What the route answered before FS1i — the result the receipt carries, or the store's refusal (the page reads
    both from the receipt, ``api._queue_answer``, its fields of the queue beside them)."""
    state, result, reason = _run(op, args)
    return result if state == "done" else {"error": reason}


async def bot_ask(op: str, args: dict, user, *, wait_s=None, later=None) -> tuple[dict | None, str]:
    """Done or refused at once: nothing is ever followed later here (``bot_state.later_in``: test_state_queue.py)."""
    state, result, reason = _run(op, args)
    return (result, "") if state == "done" else (None, f"✗ {reason}")
