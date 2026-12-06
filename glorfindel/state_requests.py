"""FS1i (#1770): the watch runs a request of the local state — the console and the bot asked, the watch writes.

docs/design/file-actions-signee.md §16. The request verified (eregion_core/state_queue.py: the signature, the
service, the time, the rate, the nonce, the operation and its exact arguments), the watch runs the very function
the console's route and the bot's button ran before FS1i, in its own process, on its own store — whose guards it
replays (a card gone or resolved, judged already, without a proposal, a hypothesis it does not hold, a lesson past
its deadline…): what they refuse is the request's refusal, with their words (``guard``), said on the console and in
Discord. Its ``result`` is what the route answered before, read back by the page (``_settled``) and the bot.

Never on Azure, never a model: the cards' store (``escalations.jsonl``), the proposals and the client's layer of the
rules (``proposed_rules``, ``client_rules.yaml``) — the watch's alone since FS1i.
"""
from __future__ import annotations

from eregion_core import state_queue as sq

IDENTITY_SAID = "asked to the watch: it reads Graph at its next pass (~10 s) and notes the result on the card"
DOOR_SAID = "asked to the watch: it reads the door at its next pass (~10 s) and notes it on the card"


class Refusal(Exception):
    """What the store refuses — said as the request's refusal (``guard``), with its words."""


def _said(exc: BaseException) -> str:
    return str(exc).strip("'")


def _ack_after(card: str, asked: bool) -> dict:
    """The judgement's acknowledgement in the same request (the page's and the bot's one click): the card resolved.
    FS1i r1: the judgement is written already — an acknowledgement that fails never makes it « not judged »: said
    apart (``unacked``, its error), the request done, the card still open."""
    if not asked:
        return {}
    from glorfindel import escalations
    try:
        escalations.resolve(card)
    except Exception as exc:                     # noqa: BLE001 — the judgement stands, the ack's failure is said
        return {"unacked": f"{type(exc).__name__}: {str(exc)[:200]}"}
    return {}


def _verdict(a: dict) -> dict:
    from glorfindel import escalations, verdict_cause
    e = escalations.set_verdict(a["card"], a["verdict"], a["note"], cause=a["cause"] or None)
    return {"ok": True, "verdict": e["verdict"], **({"cause": c} if (c := verdict_cause.of(e)) else {}),
            **_ack_after(e["id"], a["ack"])}


def _confirm(a: dict) -> dict:
    from glorfindel import escalations
    e = escalations.confirm_proposed(a["card"], a["note"])
    return {"ok": True, "verdict": e["verdict"], **_ack_after(e["id"], a["ack"])}


def _refuse(a: dict) -> dict:
    from glorfindel import escalations
    escalations.refuse_proposed(a["card"], a["note"])
    return {"ok": True}


def _skip(a: dict) -> dict:
    from glorfindel import escalations
    e = escalations.skip(a["card"], a["note"])
    # FS1i r2: never _ack_after — the Skip resolves the card itself (escalations.skip), no second write to fail.
    return {"ok": True, "skipped": e[escalations.SKIPPED_FIELD]["at"]}


def _exception(a: dict) -> dict:
    from glorfindel import escalations
    if a["answer"] not in ("accept", "refuse"):
        raise Refusal("answer must be accept or refuse")
    e = escalations.answer_exception(a["card"], a["answer"] == "accept", a["note"])
    return {"ok": True, "answer": e["gate_exception"]["answer"]}


def _hypothesis(a: dict) -> dict:
    from glorfindel import hypothesis_verdict
    e = hypothesis_verdict.set_hypothesis_verdict(a["card"], a["hypothese"], a["verdict"], a["note"])
    return {"ok": True, "hypothese": a["hypothese"], "verdict": hypothesis_verdict.of(e)[a["hypothese"]]["verdict"]}


def _lesson(a: dict) -> dict:
    from glorfindel import hypothesis_verdict
    e = hypothesis_verdict.accept_lesson(a["card"], a["jours"], a["note"])
    return {"ok": True, "echeance": e["lecon"]["acceptee"]["echeance"]}


def _threshold(a: dict) -> dict:
    from glorfindel import learned_threshold
    e = learned_threshold.accept(a["card"], a["note"])
    return {"ok": True, "action": e["threshold"]["action"], "vers": e["threshold"]["vers"]}


def _ack(a: dict) -> dict:
    """FS1i r3 (XR): a card the store does not know is refused — ``escalations.resolve`` does nothing on it, in
    silence, and the receipt said « done ». One resolved already stays a success (a second click, idempotent)."""
    from glorfindel import escalations
    if not any(e.get("id") == a["card"] for e in escalations.all_escalations()):
        raise Refusal(f"Escalation {a['card']} not found")
    escalations.resolve(a["card"])
    return {"ok": True}


def _check(a: dict, ask, said: str) -> dict:
    try:
        at = ask(a["card"])
    except KeyError:
        raise Refusal(f"Escalation {a['card']} not found or already resolved") from None
    return {"ok": True, "requested_at": at, "said": said}


def _identity(a: dict) -> dict:
    from glorfindel import escalations
    return _check(a, escalations.request_identity_check, IDENTITY_SAID)


def _door(a: dict) -> dict:
    from glorfindel import escalations
    return _check(a, escalations.request_door_check, DOOR_SAID)


def _approve(a: dict) -> dict:
    """The client's layer (P1, ~/.glorfindel/client_rules.yaml), the shipped base read to resolve its asset — as
    the CLI and the console's route before FS1i. Says where it went."""
    from glorfindel.cli import _find_rules_file
    from glorfindel.proposed_rules import approve
    rules_path = _find_rules_file()
    if not rules_path:
        raise Refusal("detection_rules.yaml not found")
    proposal = approve(a["proposal"], rules_path)
    return {"ok": True, "rule_name": proposal["rule_name"],
            **{k: proposal.get(k) for k in ("rules_file", "rule_write", "rule_bound", "rule_unbound_reason")}}


def _reject(a: dict) -> dict:
    from glorfindel.proposed_rules import reject
    return {"ok": True, "rule_name": reject(a["proposal"])["rule_name"]}


RUN = {"ack": _ack, "verdict": _verdict, "confirm_proposed": _confirm, "refuse_proposed": _refuse, "skip": _skip,
       "exception": _exception, "hypothesis": _hypothesis, "lesson": _lesson, "threshold": _threshold,
       "identity_check": _identity, "door_check": _door, "approve_rule": _approve, "reject_rule": _reject}
assert set(RUN) == set(sq.OPS), "each operation of the local state is run here, and only those"


def run(req: sq.StateRequest) -> tuple[str, dict | None, str]:
    """(state, result, reason): ``done`` and what the route answered before; ``refused`` with the store's words
    (a card gone, judged already…); ``failed`` with the error's. Never raises."""
    try:
        return "done", RUN[req.op](dict(req.args)), ""
    except (Refusal, KeyError, ValueError) as exc:
        return "refused", None, _said(exc)
    except Exception as exc:                     # noqa: BLE001 — a request never stops the queue
        return "failed", None, f"{type(exc).__name__}: {str(exc)[:300]}"
