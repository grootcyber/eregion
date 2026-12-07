"""IR1d (#1651; docs/design/reponse-identite.md §9.17): a write of Entra ID made under the identity of
``identity`` (the identity executor, IR1cf) with no receipt of its own opens a critical card — decided by the
code, never by the model.

``identity`` disables a principal (``entra_disable_principal``: ``accountEnabled`` false) and enables it again
(``entra_enable_principal``), in the test tenant, and nothing else (§9.10). Each verb it runs, it signs a receipt
of (``runs/identity/<service>-<id>.json``, ``eregion_core/identity_receipts.py``, its own key, its own domain).
The rule ``entra-identity-write-dir-tenant`` (the bench's layer, the ``dir_tenant`` backend) reads the test
tenant's audit log: each successful write an application made, its target, and the properties it set
(``ModifiedProperties``, where ``enabled_set`` reads ``AccountEnabled``'s new value). The RulePoller hands its
rows here (``judge``) before any routing:

- a row whose actor names no application id (``ActorAppId`` empty — Entra may say the actor by its
  principal's object id alone, ``ActorId``): whose write this is cannot be said — it stays, marked, a card
  (r1: the rule keeps a row of an application whose ``appId`` OR ``servicePrincipalId`` is said);
- a row whose actor is another application (``ActorAppId`` ≠ ``EREGION_IDENTITY_EXECUTOR_CLIENT_ID``,
  without case) is set aside, counted: the other rules of the test tenant read the others' writes — unless a
  receipt identity signed would account for it (its principal, its verb, done, in its window): then the
  client id configured is likely not identity's (an object id put for the app id), and the row stays, a card;
- a row of identity's, matched to **one** receipt it believes — signed by identity's key
  (``EREGION_IDENTITY_KEY``, ``identity_receipts.refusal``: never a second verification), ``done``, its
  ``target`` the row's ``TargetId``, its ``verb`` the one ``AccountEnabled``'s new value says (false: disable,
  true: enable), the write logged at most ``BEFORE_S`` before the receipt was signed and at most ``AFTER_S``
  after (two clocks), and that receipt bound to no other write — is no card: a write with its right receipt
  says nothing. The binding is kept in the rule's status (``bound``): a receipt accounts for one write, once;
- every other row of identity's stays, marked (``MARK``: why, in words): its card is critical (the
  RulePoller's ``_grave``), its text says why (``entra.describe``), its plan holds no verb (``KIND``, a kind
  ``entra_plan`` knows nothing of). In doubt, the card opens: no receipt, a receipt unreadable, badly
  signed, of another verb, of another principal, out of its window, not ``done``, already bound; a write
  of identity's that is not ``AccountEnabled``; its time unreadable; identity's key not pinned here.

Without identity's application configured (unset, or no GUID), whose write a row is cannot be said: every row
stays a critical card, and the watch says why — in the rule's status at each pass, in its log once. Counted
in the rule's status (``STATUS``): the writes matched, the cards, the rows set aside.

D1: identity's receipts are read through the shared core (``eregion_core.identity_receipts``); nothing of the
executor's code is imported here.
"""
from __future__ import annotations

import json
import os
import re
from datetime import datetime, timedelta, timezone

from eregion_core import action_queue as aq
from eregion_core import identity_receipts as ir

RULE = "entra-identity-write-dir-tenant"
VARIABLE = "EREGION_IDENTITY_EXECUTOR_CLIENT_ID"
MARK = "GlorfindelUnreceipted"     # the reason a write of identity's has no receipt — a critical card
KIND = "executor_write"             # the rule's EntraKind: a plan with no verb (entra_plan knows nothing of it)
STATUS = "executor_receipts"        # the rule's status: counts, the configuration's problem, the bindings
VERB_OF = {"false": "entra_disable_principal", "true": "entra_enable_principal"}
# The write is logged before the receipt is signed: the Graph write, its read again, the signature (Graph's
# timeouts bound each step). At most this long before; at most AFTER_S after — two clocks, Entra's and Imladris's.
BEFORE_S = 300
AFTER_S = 120
# A binding outlives the rule's window (1 h, the ingestion margin). A receipt may outlive it (``done``: 30 days,
# IR1cq): past its own window (BEFORE_S, AFTER_S), it binds no write logged later all the same.
BOUND_KEEP_S = 6 * 3600
PROPERTIES_MAX = 16 * 1024           # the longest ModifiedProperties read: past it, the write stays a card
SEEN_MAX = 1000                     # the rows remembered as counted (the newest): past it, one counted again
MAX_RECEIPTS = ir.READ_MAX           # past it, none is read: every write of identity's a card (in doubt)
_GUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
_NAME = re.compile(rf"({'|'.join(aq.SERVICES)})-({aq._ID.pattern})\.json")
_FRACTION = re.compile(r"(\.\d{6})\d+")


def reads(rule_name) -> bool:
    """The rule whose rows are judged here, by its name."""
    return rule_name == RULE


def client_id(environ=None) -> tuple[str, str]:
    """(identity's application id, lowercase, or ""; the problem: "" | "unset" | "malformed"). Never raises."""
    environ = os.environ if environ is None else environ
    try:
        value = str(environ.get(VARIABLE) or "").strip().lower()
    except Exception:
        return "", "unset"
    if not value:
        return "", "unset"
    return (value, "") if _GUID.fullmatch(value) else ("", "malformed")


def account_enabled(value) -> str:
    """``AccountEnabled``'s new value as Entra writes it (``[false]``, ``false``, ``"False"``, ``["true"]``):
    "true" or "false" — "" when it is neither (absent, empty, several values, something else)."""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, list):
        return account_enabled(value[0]) if len(value) == 1 else ""
    text = str(value if value is not None else "").strip()
    while len(text) >= 2 and (text[0], text[-1]) in (("[", "]"), ('"', '"'), ("'", "'")):
        text = text[1:-1].strip()
    text = text.lower()
    return text if text in VERB_OF else ""


def enabled_set(row: dict) -> str:
    """The new value of ``AccountEnabled`` the write set, read in its ``ModifiedProperties`` (the JSON text of
    Entra's ``modifiedProperties``: ``{displayName, oldValue, newValue}``): "true" or "false" — "" when the
    write did not set it, set it twice, or the text is unreadable. The other properties are not read."""
    text = row.get("ModifiedProperties")
    if not isinstance(text, str) or len(text) > PROPERTIES_MAX:
        return ""
    try:
        props = json.loads(text)
    except (ValueError, RecursionError):
        return ""
    if not isinstance(props, list):
        return ""
    values = [p.get("newValue") for p in props
              if isinstance(p, dict) and str(p.get("displayName") or "").strip().lower() == "accountenabled"]
    return account_enabled(values[0]) if len(values) == 1 else ""


def when(value) -> datetime | None:
    """A time of a row or of a receipt, aware — None when unreadable."""
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    try:
        text = _FRACTION.sub(r"\1", str(value).strip().replace("Z", "+00:00"))
        at = datetime.fromisoformat(text)
    except (TypeError, ValueError):
        return None
    return at if at.tzinfo else at.replace(tzinfo=timezone.utc)


def receipts(public: bytes, root=None) -> tuple[list[dict], list[str]]:
    """(the receipts identity signed that are there, the reasons of those there and not believed). The
    directory absent: none. Each read by ``identity_receipts.said`` — the executor's own verification."""
    try:
        with os.scandir(ir.receipts_dir(root)) as it:
            names = sorted(e.name for e in it if _NAME.fullmatch(e.name))
    except FileNotFoundError:
        return [], []
    if len(names) > MAX_RECEIPTS:
        return [], [f"{len(names)} receipts, more than {MAX_RECEIPTS}: none read"]
    believed, refused = [], []
    for name in names:
        service, request = _NAME.fullmatch(name).groups()
        doc, why = ir.said(service, request, public=public, root=root)
        if doc is not None:
            believed.append(doc)
        elif why:
            refused.append(why)
    return believed, refused


def _key(doc: dict) -> str:
    return f"{doc.get('service')}-{doc.get('request')}"


def _miss(row_verb: str, target: str, at: datetime, docs: list[dict]) -> str:
    """Why no receipt accounts for this write: the nearest one's reason, else that there is none."""
    mine = [d for d in docs if str(d.get("target") or "").strip().lower() == target]
    if not mine:
        return "no receipt of identity for this principal"
    timed = [(d, when(d.get("at"))) for d in mine]
    near = [d for d, t in timed if t is not None and t - timedelta(seconds=BEFORE_S) <= at <= t + timedelta(seconds=AFTER_S)]
    if not near:
        return "the receipts of identity for this principal are out of the write's window"
    same = [d for d in near if d.get("verb") == row_verb]
    if not same:
        return f"the receipt of identity for this principal is of another verb ({str(near[0].get('verb'))[:40]})"
    done = [d for d in same if d.get("state") == "done"]
    if not done:
        return f"the receipt of identity for this write says {str(same[0].get('state'))[:20]}, not done"
    return "its receipt already accounts for another write"


def judge(rows: list[dict], *, bound: dict, row_identity, now: datetime, seen: dict | None = None,
          environ=None, root=None) -> tuple[list[dict], dict]:
    """(the rows left — identity's writes without their receipt marked ``MARK`` —, what was judged: counts,
    the configuration's problem, the bindings now, the rows judged now). Never raises on the receipts: a
    directory that cannot be listed leaves every write of identity's a card, its reason said.

    The rule reads an hour back at each pass: a row is judged again at each one (its card is sent once, the
    RulePoller's dedup), counted once — ``seen`` (row → when it was first judged) keeps what was counted."""
    environ = os.environ if environ is None else environ
    app, config = client_id(environ)
    key_text = str(environ.get(ir.KEY_ENV) or "").strip()
    public = ir.pinned_key(environ)
    key = "" if public is not None else ("unset" if not key_text else "malformed")
    cut = now - timedelta(seconds=BOUND_KEEP_S)
    bound = {k: v for k, v in (bound or {}).items()
             if isinstance(v, dict) and (when(v.get("at")) or cut) > cut}
    seen = {k: v for k, v in (seen or {}).items() if (when(v) or cut) > cut}
    docs, refused, blind = [], [], ""
    if key:
        blind = (f"identity's key is not pinned here ({ir.KEY_ENV} {'unset' if key == 'unset' else 'not a key'}): "
                 "no receipt of it can be believed")
    elif not config:
        try:
            docs, refused = receipts(public, root)
        except Exception as exc:     # in doubt, the card opens
            blind = f"identity's receipts could not be read ({type(exc).__name__})"
    out, judged = [], {"matched": 0, "cards": 0, "aside": 0, "config": config, "key": key}
    for row in rows:
        rid = row_identity(row)
        first = rid not in seen
        actor = str(row.get("ActorAppId") or "").strip().lower()
        if config:
            why = (f"identity's application is not configured here ({VARIABLE} "
                   f"{'unset' if config == 'unset' else 'not a GUID'}): whose write this is cannot be said")
        elif not actor:
            why = ("the write names no application id, only its principal "
                   f"({str(row.get('ActorId') or 'none')[:40]}): whose write this is cannot be said")
        elif actor != app:
            why = _echo(row, docs)
            if not why:
                judged["aside"] += first
                seen.setdefault(rid, now.isoformat())
                continue
        else:
            why = blind or _why(row, docs, bound, rid, now, refused)
        if why:
            out.append({**row, MARK: why, "AccountEnabled": enabled_set(row) or "not set"})
            judged["cards"] += first
        else:
            judged["matched"] += first
        seen.setdefault(rid, now.isoformat())
    judged["bound"], judged["seen"] = bound, dict(sorted(seen.items(), key=lambda kv: kv[1])[-SEEN_MAX:])
    return out, judged


def _covers(d: dict, target: str, verb: str, at: datetime) -> bool:
    """The receipt is of this principal, of this verb, done, signed in the write's window."""
    signed = when(d.get("at"))
    return (str(d.get("target") or "").strip().lower() == target and bool(target) and d.get("verb") == verb
            and d.get("state") == "done"
            and signed is not None
            and signed - timedelta(seconds=BEFORE_S) <= at <= signed + timedelta(seconds=AFTER_S))


def _echo(row: dict, docs: list[dict]) -> str:
    """Another application's write that a receipt of identity's would account for: "" when none — else why
    the row stays a card (the client id configured is likely not identity's application id)."""
    verb, at = VERB_OF.get(enabled_set(row), ""), when(row.get("TimeGenerated"))
    target = str(row.get("TargetId") or "").strip().lower()
    if not verb or at is None or not any(_covers(d, target, verb, at) for d in docs):
        return ""
    return (f"a write of another application ({str(row.get('ActorAppId'))[:40]}) that a receipt of identity "
            f"accounts for: {VARIABLE} is likely not identity's application id")


def _why(row: dict, docs: list[dict], bound: dict, rid: str, now: datetime, refused: list[str]) -> str:
    """"" when the write is matched to its receipt (bound to it now); else why not, in words."""
    verb = VERB_OF.get(enabled_set(row), "")
    if not verb:
        return "a write of identity that is not a principal disabled or enabled (AccountEnabled)"
    at = when(row.get("TimeGenerated"))
    if at is None:
        return "the write's time is unreadable"
    target = str(row.get("TargetId") or "").strip().lower()
    for d in docs:
        owner = (bound.get(_key(d)) or {}).get("row")
        if _covers(d, target, verb, at) and owner in (None, rid):
            bound[_key(d)] = {"row": rid, "at": now.isoformat()}
            return ""
    why = _miss(verb, target, at, docs)
    if refused:
        why += f"; {len(refused)} receipt(s) there not believed: {refused[0][:120]}"
    return why
