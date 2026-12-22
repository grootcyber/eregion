"""WHO1 (#1976): who made an operation of the control plane — its caller, read once, said two ways.

`read` is the one reading of a row's caller (CPT1, CPT1b): its `Caller`, else the name, the object id,
the application drawn from `Claims` (or the `CallerName`, `CallerObjectId`, `CallerAppId` a rule
projects). `said` turns it into the card's phrase (`agent._caller_said`, unchanged); `of_card` into the
card's field `who`, written by the watch for the console (JUG8), which never reads the phrase back:

    name      what the phrase names: `Caller`, else the name `Claims` gives; "" when only ids are there
    read_in   "caller" (read in `Caller`) or "claims" (`Caller` empty); "" when nothing names the caller
    oid       the object id, lower case, or ""
    app       the application id, lower case, or ""
    ip        the address of the call (`CallerIpAddress`), or ""
    at        the time of the row (`TimeGenerated`), ISO 8601, or "" — also when its text does not begin
              with a date (CPT1c: « Exceptions »)
    status    the status read (`ActivityStatusValue`), or ""
    marks     among MARKS, in that order: the marks the decision computes already, WHO2's
              NOT_BY_INJECTOR and WSUB1's NOT_STRATUS (`with_window`)
    known     "glorfindel", "operator", "restore", "injector" or "": KNOWN_GLORFINDEL, KNOWN_OPERATOR,
              KNOWN_RESTORE (WHO6), KNOWN_INJECTOR
    injector  WHO5: which injector, when `known` is "injector" — its name on its line of INJECTORS
              (glorfindel/injector_identity.py: "Orodruin", "Stratus engine"), from the very reading that gave
              `known` (`_known`), never a second; else "" (several callers included)
    window    WHO2, only with the mark NOT_BY_INJECTOR: {"run", "why", "said"} — an exercise window covered
              the VM, and why the card is real all the same (WINDOW_WHY); WSUB1, only with the mark
              NOT_STRATUS: the same, for a window of the Stratus engine on its dedicated subscription

`known`: "glorfindel" when the row is marked as made under one of Glorfindel's identities (AL1's mark,
`GlorfindelIdentity`: its configured ids, its token's, its services' principals) or when one of the
caller's ids is one of Glorfindel's configured ids or its services' principals; else "operator" when the
object id is one of EREGION_OPERATOR_OBJECT_ID's (eregion_core/never_target.py); else "restore" (WHO6,
#2158) when its object id — never its application (SEC-H) — is one of GLORFINDEL_RESTORE_PRINCIPALS', read by
the neutralization's own reading (glorfindel/recovery_watch.py `restore_principals`): a principal that restores,
which of the pairs (the console's, the bot's, the workstation's) the watch does not know; else "injector" (WHO2,
#2021) when its object id — else its application — is one of an injector's (EREGION_INJECTOR_OBJECT_ID,
glorfindel/injector_identity.py); else "". Compared in lower case. Glorfindel's reading first, then the
operator's, then the restore's, then the injector's: the graver one wins, should an id be in two lists — and an
injector's label, the one that makes an exercise, is never given to an id another list names. Lines that name several
callers (`several_callers`): "" — the caller named is the last line's, perhaps not the one that succeeded;
its name and ids are kept, no badge on them.

WHO2: the card's phrase names a known caller (`named`): « Orodruin (injector host, <id>) », « Glorfindel
(its own identity, <id>) », « an operator (EREGION_OPERATOR_OBJECT_ID, <id>) », WHO6's « a principal that
restores (GLORFINDEL_RESTORE_PRINCIPALS, <id>) » — the id still readable.
And the source of a cycle of the control plane (`source`): an exercise only when its window covers the VM
**and** an injector made the operation (`refusal` empty); else real, and its card says why (`with_window`).
WSUB1 (#2052): the injector whose operation it must be is the window's — a VM window Orodruin's, a window on
the dedicated subscription the Stratus engine's (glorfindel/engine_exercise.py, `Source.injector`): another
injector's operation is real there (NOT_INJECTOR, NOT_ENGINE). « Stratus engine (dedicated-subscription
injector, <id>) » names the engine on the card.

Display only, but for `source` (WHO2): no mode, no guard, no action reads it; never part of a dedup (the RulePoller's identity of
an operation, the store's); nothing of it reaches the model. One exception, outside the watch: the T0's guard
of the measure (analysis/containment.py `by_injector`, T0I1) leaves a detection whose `known` is « injector »
(one caller) out of the first sight of the VM — never « restore »; the watch's path is unchanged. A card written
before WHO1 has no `who`; one written before WHO6 never says « restore ».
"""
from __future__ import annotations

from datetime import datetime

KNOWN_GLORFINDEL = "glorfindel"
KNOWN_OPERATOR = "operator"
KNOWN_INJECTOR = "injector"
KNOWN_RESTORE = "restore"       # WHO6: one of GLORFINDEL_RESTORE_PRINCIPALS, by its object id
READ_IN_CALLER = "caller"
READ_IN_CLAIMS = "claims"
# WHO2: a window covered the VM, and the injector did not make the operation (`with_window`).
NOT_BY_INJECTOR = "not_by_injector"
# WSUB1: a window of the Stratus engine named the row's subscription, and the row is real all the same.
NOT_STRATUS = "not_stratus_exercise"
MARKS = ("glorfindel_managed", "glorfindel_identity", "several_callers", "incomplete", NOT_BY_INJECTOR,
         NOT_STRATUS)
EXERCISE, REAL = "exercise", "real"
# WHO2: why a card of the control plane in an exercise window is real — its `window.why`, what it says.
NOT_INJECTOR, NO_CALLER, SEVERAL = "not_injector", "no_caller", "several_callers"
# WSUB1: in the Stratus engine's window, an operation of another caller.
NOT_ENGINE = "not_engine"
_ENGINE_WINDOW = "a window of the Stratus engine names this subscription, but"
WINDOW_WHY = {
    NOT_INJECTOR: "in an exercise window, not by the injector: real",
    NO_CALLER: "in an exercise window, but the row names no caller: real",
    SEVERAL: "in an exercise window, but its lines name several callers: real",
    "injector_unset": ("in an exercise window, but EREGION_INJECTOR_OBJECT_ID is not set: no caller is known "
                       "as the injector, real"),
    "injector_unreadable": ("in an exercise window, but EREGION_INJECTOR_OBJECT_ID holds what is no object id: "
                            "no caller is known as the injector, real"),
    # WSUB1 (#2052): a window of the Stratus engine on its dedicated subscription (glorfindel/engine_exercise.py).
    NOT_ENGINE: "in the Stratus engine's window on its subscription, not by the engine: real",
    "engine_unset": ("in the Stratus engine's window on its subscription, but neither EREGION_STRATUS_OBJECT_ID "
                     "nor EREGION_STRATUS_CLIENT_ID is set: no caller is known as the engine, real"),
    "engine_unreadable": ("in the Stratus engine's window on its subscription, but EREGION_STRATUS_OBJECT_ID or "
                          "EREGION_STRATUS_CLIENT_ID holds what is no object id: no caller is known as the engine, "
                          "real"),
    "stratus_subscription_unset": f"{_ENGINE_WINDOW} EREGION_STRATUS_SUBSCRIPTION is not set: real",
    "stratus_subscription_unreadable": f"{_ENGINE_WINDOW} EREGION_STRATUS_SUBSCRIPTION is no subscription id: real",
    "protected_subscriptions_unreadable": (f"{_ENGINE_WINDOW} AZURE_SUBSCRIPTION_ID or "
                                           "EREGION_PROTECTED_SUBSCRIPTIONS cannot be read: the forbidden "
                                           "subscriptions are not known, real"),
    "stratus_subscription_forbidden": (f"{_ENGINE_WINDOW} EREGION_STRATUS_SUBSCRIPTION is the bench's or a "
                                       "protected subscription: refused, real"),
    "not_the_dedicated_subscription": (f"{_ENGINE_WINDOW} it is not EREGION_STRATUS_SUBSCRIPTION, the dedicated "
                                       "one: real"),
    "window_not_stratus": ("a window names this subscription, but it is not the Stratus engine's (no confinement "
                           "stratus-subscription, another target, or no technique): real"),
    "window_refused_by_reader": (f"{_ENGINE_WINDOW} the reader refused it (windows chained past their bound): "
                                 "real"),
}
# How the phrase names a known caller: « <name> (<role>, <id>) » — an injector's, from its own line.
_KNOWN_SAID = {KNOWN_GLORFINDEL: ("Glorfindel", "its own identity"),
               KNOWN_OPERATOR: ("an operator", "EREGION_OPERATOR_OBJECT_ID"),
               KNOWN_RESTORE: ("a principal that restores", "GLORFINDEL_RESTORE_PRINCIPALS")}


def read(norm: dict, row: dict) -> dict:
    """The caller as the row names it, its values as written: `caller` (its `Caller`), else `name`, `oid`
    and `app` drawn from the columns a rule projects, else from `Claims` (CPT1b: `claimed_caller`)."""
    from glorfindel.detection_rules import claimed_caller
    claimed = claimed_caller(row)
    return {"caller": str(norm.get("caller") or row.get("Caller") or "").strip(),
            "name": str(row.get("CallerName") or "").strip() or claimed["name"],
            "oid": str(row.get("CallerObjectId") or "").strip() or claimed["oid"],
            "app": str(row.get("CallerAppId") or "").strip() or claimed["app"]}


def said(caller: dict) -> str:
    """The card's phrase for a caller `read` gave (CPT1, #930): its `Caller`, else its name, its object id,
    its application — each « read in Claims, Caller empty » —; « unknown caller » when none is there."""
    if caller["caller"]:
        return caller["caller"]
    if caller["name"]:
        return f"{caller['name']} (read in Claims, Caller empty)"
    if caller["oid"]:
        return f"the object identity {caller['oid']} (read in Claims, Caller empty)"
    if caller["app"]:
        return (f"the application {caller['app']} (read in Claims, Caller empty; under a user's token, "
                "it is the tool, not the user)")
    return "unknown caller"


def _identity(caller: dict) -> dict:
    """The identity fields of `who`, from a `read`: the name the phrase gives, where it was read, the ids
    lower case."""
    name = caller["caller"] or caller["name"]
    found = name or caller["oid"] or caller["app"]
    return {"name": name,
            "read_in": (READ_IN_CALLER if caller["caller"] else READ_IN_CLAIMS) if found else "",
            "oid": caller["oid"].lower(), "app": caller["app"].lower()}


def known(ids, glorfindel_mark: bool, *, oid: str = "", app: str = "") -> str:
    """KNOWN_GLORFINDEL, KNOWN_OPERATOR, KNOWN_RESTORE, KNOWN_INJECTOR or "" for a caller named by `ids` (its `Caller`,
    object id, application), compared in lower case; `glorfindel_mark`: AL1's mark on the row
    (`GlorfindelIdentity`); `oid`, `app`: the ids an injector is read by (its object id, else its app) — a
    principal that restores by `oid` alone."""
    return _known(ids, glorfindel_mark, oid=oid, app=app)[0]


def _known(ids, glorfindel_mark: bool, *, oid: str = "", app: str = "") -> tuple[str, tuple[str, str] | None]:
    """`known` and, when it is KNOWN_INJECTOR, the injector's (name, role) that one reading gave it (WHO5: the
    card's `injector`, the phrase's label) — None else: never a second reading that could differ."""
    from eregion_core.never_target import NeverTarget, service_principals
    from glorfindel.own_identity import configured_ids
    seen = {str(i).strip().lower() for i in ids if str(i or "").strip()}
    if glorfindel_mark or seen & (configured_ids() | service_principals()):
        return KNOWN_GLORFINDEL, None
    if seen & NeverTarget.from_env().operators:
        return KNOWN_OPERATOR, None
    if _restores(oid):
        return KNOWN_RESTORE, None
    made = _injector(oid, app)
    if made:
        return KNOWN_INJECTOR, made
    return "", None


def _restores(oid: str) -> bool:
    """WHO6 (#2158): the object id is one of GLORFINDEL_RESTORE_PRINCIPALS', as the neutralization reads them
    (`recovery_watch.restore_principals`, lower case) — never an application id (SEC-H)."""
    from glorfindel.recovery_watch import restore_principals
    key = str(oid or "").strip().lower()
    return bool(key) and key in restore_principals()


def _injector(oid: str, app: str):
    from glorfindel import injector_identity
    return injector_identity.from_env().of(oid, app)


def named(norm: dict, row: dict, *, several: bool = False) -> str:
    """WHO2 (#2021): the card's phrase (`said`), a known caller named before its id — « Orodruin (injector
    host, <id>) »; none on lines that name several callers (`several`), as `known`."""
    caller = read(norm, row)
    mark = bool(norm.get("glorfindel_identity") or row.get("GlorfindelIdentity"))
    k, made = ("", None) if several else _known((caller["caller"], caller["oid"], caller["app"]), mark,
                                                oid=caller["oid"], app=caller["app"])
    label = made if k == KNOWN_INJECTOR else _KNOWN_SAID.get(k)
    return f"{label[0]} ({label[1]}, {said(caller)})" if label else said(caller)


def refusal(who: dict, injector: str = "") -> str:
    """WHO2 (#2021): "" when the injector `injector` (the window's: Orodruin by default) made the operation
    `who` describes (`known` is KNOWN_INJECTOR, one caller named, its id on that injector's line); else why
    not, a key of WINDOW_WHY. The unknown is real (A0): no caller named, several, the injector's line unset or
    unreadable; another injector's operation (WSUB1): NOT_INJECTOR, NOT_ENGINE in the engine's window."""
    from glorfindel import injector_identity
    injector = injector or injector_identity.ORODRUIN
    if SEVERAL in (who.get("marks") or ()):
        return SEVERAL
    if not (who.get("name") or who.get("oid") or who.get("app")):
        return NO_CALLER
    read = injector_identity.from_env()
    unread = read.refusal_of(injector)
    if unread:
        return unread
    made = read.of(who.get("oid") or "", who.get("app") or "")
    if who.get("known") == KNOWN_INJECTOR and made is not None and made[0] == injector:
        return ""
    return NOT_ENGINE if injector == injector_identity.ENGINE else NOT_INJECTOR


def _injector_of(window) -> str:
    """The injector whose operation the window's mark needs (engine_exercise.Source; a plain tuple: Orodruin's)."""
    return str(getattr(window, "injector", "") or "")


def source(window: tuple[str, str], who: dict) -> tuple[str, str]:
    """WHO2 (#2021): the source of a cycle of the control plane — `window`, the source its window alone gives
    (B2, WSUB1), kept as `exercise` only if its injector made the operation; else `real`. Never an exercise
    the window did not give: it only tightens."""
    if window[0] == EXERCISE and not refusal(who, _injector_of(window)):
        return window
    return (REAL, "") if window[0] == EXERCISE else window


def with_window(who: dict, window: tuple[str, str]) -> dict:
    """WHO2 (#2021): the card's `who`, and when the window alone gave `exercise` but `source` says real, the
    mark NOT_BY_INJECTOR and `window` {run, why, said} — the card says why it is no exercise. WSUB1: on the
    engine's window, the mark NOT_STRATUS, and also when the window itself was refused (`window.why`)."""
    from glorfindel import injector_identity
    injector = _injector_of(window)
    why = refusal(who, injector) if window[0] == EXERCISE else str(getattr(window, "why", "") or "")
    if why not in WINDOW_WHY:
        return who
    mark = NOT_STRATUS if injector == injector_identity.ENGINE else NOT_BY_INJECTOR
    marks = [m for m in MARKS if m in who["marks"] or m == mark]
    run = window[1] or str(getattr(window, "run", "") or "")
    return {**who, "marks": marks, "window": {"run": run, "why": why, "said": WINDOW_WHY[why]}}


def _at(value) -> str:
    """The row's time, ISO 8601 (the SDK's `datetime`, or the text it was), or "" when the text does not
    begin with a date — a reply out of schema (CPT1c) puts a word there, « Exceptions »: never said a time."""
    if isinstance(value, datetime):
        return value.isoformat()
    text = str(value or "").strip()
    return text if text[:4].isdigit() else ""


def _key(caller: dict) -> str:
    """The stable key of a caller (the console's): its object id, else its application, else its name."""
    i = _identity(caller)
    return i["oid"] or i["app"] or i["name"].lower()


def _of_operations(omitted: list, norm: dict, marks: list[str]) -> dict:
    """A summary card (`OmittedOperations`, CPT1b): its caller when every operation names the same one
    (`_key`), else `several_callers` and its identity fields empty; the address and the status when every
    operation gives the same, else ""; the time of the newest."""
    ops = [o for o in omitted if isinstance(o, dict)]
    callers = [read({}, o) for o in ops]
    one = len({_key(c) for c in callers}) <= 1
    first = callers[0] if one and callers else {"caller": "", "name": "", "oid": "", "app": ""}
    ips = {str(o.get("CallerIpAddress") or "").strip() for o in ops}
    statuses = {str(o.get("ActivityStatusValue") or "").strip() for o in ops}
    if not one and "several_callers" not in marks:
        marks.append("several_callers")
    mark = one and bool(norm.get("glorfindel_identity"))
    k, made = _known((first["caller"], first["oid"], first["app"]), mark, oid=first["oid"],
                     app=first["app"]) if one else ("", None)
    return {**_identity(first),
            "ip": ips.pop() if len(ips) == 1 else "",
            "at": max((_at(o.get("TimeGenerated")) for o in ops), default=""),
            "status": statuses.pop() if len(statuses) == 1 else "",
            "known": k, "injector": _name(k, made)}


def _name(k: str, made) -> str:
    """WHO5: the card's `injector` — the name of the injector `_known` read, only when `known` is KNOWN_INJECTOR."""
    return made[0] if k == KNOWN_INJECTOR and made else ""


def of_card(norm: dict, row: dict, *, several: bool, incomplete: bool) -> dict:
    """The field `who` of a card of the control plane (WHO1): `norm` and `row` as the card reads them;
    `several`: its lines name several callers (AL1d); `incomplete`: the decision lowered it (CPT1, CPT1c)."""
    flags = {"glorfindel_managed": bool(norm.get("glorfindel_managed")),
             "glorfindel_identity": bool(norm.get("glorfindel_identity")),
             "several_callers": several, "incomplete": incomplete}
    marks = [m for m in MARKS if flags.get(m)]
    omitted = row.get("OmittedOperations")
    if isinstance(omitted, list) and omitted:
        fields = _of_operations(omitted, norm, marks)
    else:
        caller = read(norm, row)
        # Lines naming several callers (AL1d, a CorrelationId the client chooses): the one named is the
        # last line's, perhaps not the one that succeeded — no badge on it, its name and ids kept.
        k, made = ("", None) if several else _known((caller["caller"], caller["oid"], caller["app"]),
                                                    bool(norm.get("glorfindel_identity")),
                                                    oid=caller["oid"], app=caller["app"])
        fields = {**_identity(caller),
                  "ip": str(norm.get("caller_ip") or row.get("CallerIpAddress") or "").strip(),
                  "at": _at(row.get("TimeGenerated")),
                  "status": str(row.get("ActivityStatusValue") or "").strip(),
                  "known": k, "injector": _name(k, made)}
    return {**{k: fields[k] for k in ("name", "read_in", "oid", "app", "ip", "at", "status")},
            "marks": [m for m in MARKS if m in marks], "known": fields["known"], "injector": fields["injector"]}
