"""The plan of an identity card (IR1a, docs/design/reponse-identite.md §3.2): what to do about
one finding of C2, written by the code from the row of the log — never by the model —, its
parameters read on Microsoft Graph, read only (glorfindel/providers/azure/graph.py).

        finding                 verbs (the identity executor's, IR1c)    steps for a human
        credential added        entra_remove_credential (that one)       the other credentials, if
                                                                         the author is not expected
        consent                 entra_disable_principal (the CLIENT,     remove the grant or the
                                never the resource's principal)          assignment; revoke the
                                                                         sessions of who consented
        privileged role         —  (a user's verb waits for IDI1b)       remove the assignment;
                                                                         revoke the sessions
        unusual sign-in         entra_remove_credential (the one used,   the other credentials
                                if the row names it), else
                                entra_disable_principal
        Glorfindel's identity   none                                     renew its credentials

Each item says what, on which object, with its exact parameters, the complete command a human
types today (no executor exists before IR1c: every item is done by hand, with the operator's own
account), its side effect, its way back, and what the check reads afterwards (entra_check.py).

What is never done:
  - **a value invented**: a parameter neither in the row nor read on Graph is marked « not read »,
    with why, and the command that needs it says so (`complete: False`);
  - **a value of the log put in a command unchecked**: a command holds only ids that are ids — an
    object id (a GUID), a grant's or an assignment's id (letters, digits, `-`, `_`), a scope of a
    role (`/`, `/administrativeUnits/<GUID>`), a permission's words. A name never: an attacker
    chooses the name of an application; the card shows it as text, escaped (the console's `_attr`,
    the bot's markdown);
  - **a verb of the executor on Glorfindel's identity**, actor or target (§3.5): its plan is
    the renewal of its credentials, and every step a human's;
  - **a verb on a user**: a user is enrolled only by IDI1b (§3.6), not built — its revocation and
    its disabling stay steps.

`never_target` (IDI1, #546, eregion_core/never_target.py): `build` takes a `protected` predicate
(`never_target_protected`, the watch's) which turns an item aimed at one of its ids into a human's
step, its reason said — the first of the three locks of §3.5 —, a human's own verb too (its
reason first). The list unreadable (no operator named), every id is covered: every item a
human's. Its whole rule on an identity read from Graph (`NeverTarget.why`: another tenant's
application, a resource's principal) is the executor's (IR1c), which reads the identity whole
before acting.

An identity of the defense (IR1f, #828, the bench of 14/11): never cut off by default.
  - **Glorfindel's** (its marks: actor, target, or the client of a consent — `ClientId`,
    `entra.target_ids`): never disabled; a consent given to it begins with what to check (that
    the gesture is the operator's: the watch's reads of Graph, docs/operations.md), every other
    step conditional (« Si ce n'est pas le geste de l'opérateur », optional, never counted by
    Verify); its credential or its sign-in, with the renewal of its credentials;
  - **one never_target lists** (read, `protected.listed`), that a step would disable or whose
    sessions it would revoke: the same check first, every step conditional, its reason said;
  - **an author never_target lists** (an operator, of a credential, a consent, a role): said
    protected, and nothing cuts it off — never its disabling nor a revocation of its sessions;
    what was added to it (its own credential: the persistence of a stolen one) is still removed,
    a human's step, never_target's reason said;
  - the plan says it (`defense`: "glorfindel", "listed" or False; `protected`), on the card, in
    the console and in Discord — « Identité de la défense » for Glorfindel alone, « Identité
    protégée » for any other.
The hour of the event (`event_at`) is read as azure-monitor-query gives it (a datetime, or its
`str()`); absent or illegible, the plan says it (`event_at_why`) and Verify never says « held ».

A card of the test tenant (IR1ca, #1491, §9 of the design): the plan says its `tenant`, reads only
that tenant's Graph (`graph.reader_for`: the watch's reader of the test tenant, IR1cg) and its never_target beside the real
tenant's; a credential added there disables the principal (`entra_tenant`), the removal a human's
step. Each executor's verb says its weight (`policy.identity_weight`: heavy, the operator's key; light,
one click). The steps' text is plain outside its commands (`_plain`): a name never draws a command.
"""
from __future__ import annotations

from datetime import datetime, timezone

from glorfindel.providers.azure import entra_tenant
from glorfindel.providers.azure.entra_grants import _consent_items, _role_items
from glorfindel.providers.azure.entra_items import (
    PLAN_VERSION, _GLORFINDEL, _NO_EXECUTOR, _Reads, _credential_items, _item, _signin_items, guid, placeholder,
    when,
)


# ── The plan ───────────────────────────────────────────────────────────────────────────────

_LISTED = ("an identity never targeted (never_target: Glorfindel, Orodruin, Annatar, an operator, "
           "an identity listed)")


def never_target_protected(env=None, *, tenant: str = ""):
    """`protected` from the process's never_target list (IDI1): an id it covers → why. The list
    unreadable, every id is covered, and its reason is the one said. `protected.listed(id)` (IR1f):
    the id is IN the list, the list read — never true of an unreadable list, which names no one:
    there every step stays, a human's, its reason said. `tenant` (IR1ca): the card's — the test
    tenant's list beside the real tenant's (`never_target.of_tenant`)."""
    from eregion_core.never_target import of_tenant
    never = of_tenant(tenant, env)

    def protected(object_id: str) -> str:
        if not never.covers(object_id):
            return ""
        return ("never_target unreadable, no identity is a target: " + never.refusal()
                if never.refusal() else _LISTED)

    def listed(object_id: str) -> bool:
        return not never.refusal() and bool(guid(object_id)) and never.covers(object_id)

    protected.listed = listed
    # CRD1 (review): the list unreadable, an item whose target's id is not read is a human's too.
    protected.unreadable = bool(never.refusal())
    return protected


def _glorfindels(row: dict) -> bool:
    return row.get("GlorfindelIdentity") is True or row.get("GlorfindelManaged") is True


# What cuts an identity off: never a default step on an identity of the defense (IR1f, E-1).
_CUTS = ("entra_disable_principal", "entra_disable_user", "entra_revoke_sessions")
# CRD1 (review): on a sign-in, the removal of the one credential it used cuts its subject off as
# surely as a disabling — its target is the application, an id never_target does not list.
_SIGNIN_CUTS = _CUTS + ("entra_remove_credential",)
# The kinds whose actor is an author (an audit log's InitiatedBy); a sign-in's actor is its subject.
_AUTHORED = ("credential", "consent", "role")
_IF_NOT_OPERATOR = "If it is not the operator's gesture: "
_ASK = "Graph cannot check it: whether it is the operator's gesture, only the operator says"


def _conditional(i: dict) -> dict:
    """An item of a plan on an identity of the defense: done only if the gesture is not the
    operator's — never a default step, never counted in Verify's verdict."""
    if not i["what"].startswith(_IF_NOT_OPERATOR):
        i["what"] = _IF_NOT_OPERATOR + i["what"][:1].lower() + i["what"][1:]
    if i["by"] == "executor":         # after the check the human makes first: never ahead of it
        i.update(by="human", why_human=i["why_human"] or _NO_EXECUTOR)
    i["optional"] = True
    return i


def _ask_the_operator(who: str, why: str, *, glorfindel: bool) -> dict:
    """The first step of a plan on an identity of the defense: what to check, and why. The example
    of the watch's reads of Graph only for a consent given to Glorfindel."""
    if glorfindel:
        return _item(f"Check with the operator that this gesture is theirs (for example the reads of Microsoft "
                     f"Graph given to the watch, docs/operations.md): {who}. Never disabled nor stripped of "
                     "its rights by default: an attacker must never be able to have Eregion cut off the defense "
                     "(§3.5)", why_human=why, unchecked=_ASK)
    return _item(f"Check with the operator that this finding is expected: {who}. Never disabled nor its "
                 "sessions revoked by default: an attacker must never be able to have Eregion cut off an "
                 "identity never_target protects (§3.5)", why_human=why, unchecked=_ASK)


def _authors(row: dict) -> set[str]:
    """The author's ids: its object id, an application's client id."""
    return {guid(row.get("ActorId")), guid(row.get("ActorAppId"))} - {""}


def _subject(row: dict, kind: str) -> list[str]:
    """CRD1 (review): a sign-in's subject — the principal's object id, its application's client id —,
    what every verb of its plan is aimed at, whatever object it names (the removal of a credential
    names the application)."""
    return sorted(_authors(row)) if kind == "signin" else []


def _application_ids(i: dict) -> list[str]:
    """The application whose principal an item disables (IR1ca): never_target names an application by its
    object id or its client id, never by its principal's."""
    t = i["target"]
    return [x for x in (t.get("application", ""), t.get("app_id", "")) if x]


def _cuts(i: dict, kind: str, subject: list[str], listed) -> bool:
    """An item that cuts off an identity never_target lists: its target, or a sign-in's subject."""
    if kind == "signin":
        return i["verb"] in _SIGNIN_CUTS and any(listed(x) for x in [i["target"].get("id", "")] + subject)
    return i["verb"] in _CUTS and any(listed(x) for x in [i["target"].get("id", "")] + _application_ids(i))


def _defend(row: dict, kind: str, items: list[dict], protected, said: list[str]) -> tuple[list[dict], str | bool]:
    """E-2 then E-1 (IR1f): nothing cuts off an author never_target lists; an identity of the
    defense — Glorfindel's (its marks), or one never_target lists that a step would cut off — is
    never cut off by default: its plan says what to check first, and every other step is
    conditional. The plan says who is protected, and why (`said`); `defense`: "glorfindel",
    "listed" or False. A predicate without `listed` lists no one (only never_target's says who is IN
    its list): its reasons said, nothing dropped."""
    listed = getattr(protected, "listed", None) or (lambda oid: False)
    held = {a for a in _authors(row) if listed(a)} if kind in _AUTHORED else set()
    if held:
        # Only what cuts it off: what was added to it (its own credential, the classic persistence
        # of a stolen one) is still removed — a human's step, never_target's reason said.
        items = [i for i in items if not (i["verb"] in _CUTS and i["target"].get("id") in held)]
        said.append(f"The author, {str(row.get('ActorName') or '').strip()[:200] or ', '.join(sorted(held))}, "
                    f"is protected ({protected(sorted(held)[0])}): no step cuts it off (neither a disabling nor a "
                    "revocation of its sessions); what was added to it is still removed, by hand. Check "
                    "that this gesture is its own (an operator: with them); otherwise its account or its credentials "
                    "are in other hands, and the answer is a human's of its level, outside this plan.")
    subject = _subject(row, kind)
    cut = [i for i in items if _cuts(i, kind, subject, listed)]
    glorfindel = _glorfindels(row)
    if glorfindel:
        # A sign-in of Glorfindel's: the credential it used is renewed with the others, never removed alone
        # (the watch would stop with it).
        dropped = ("entra_disable_principal", "entra_disable_user") + (
            ("entra_remove_credential",) if kind == "signin" else ())
        items = [i for i in items if i["verb"] not in dropped]
        for i in items:
            i.update(by="human", why_human=_GLORFINDEL)
    if glorfindel and not (kind == "consent" and row.get("GlorfindelIdentity") is not True):
        items.insert(0, _item("Renew Glorfindel's credentials, then review what they have done "
                              "(the operator's gesture)", why_human=_GLORFINDEL,
                              unchecked="Graph cannot check it: the renewal of Glorfindel's credentials is the operator's to say"))
        said.append("The defense's identity: Glorfindel's identity, "
                    + ("the actor." if row.get("GlorfindelIdentity") is True else "the target."))
    elif glorfindel or cut:
        who = ("the client application is Glorfindel's identity, an identity of the defense" if glorfindel else
               "; ".join(sorted({str(i["target"].get("name") or i["target"].get("id")
                                      or str(row.get("ActorName") or "").strip()[:200] or ", ".join(subject) or "?")
                                  for i in cut}))
               + f": {_LISTED}")
        items = [_ask_the_operator(who, _GLORFINDEL if glorfindel else _LISTED, glorfindel=glorfindel)] + \
            [_conditional(i) for i in items]
        title = "The defense's identity" if glorfindel else "Protected identity"
        said.append(f"{title}: {who}.")
    return items, "glorfindel" if glorfindel else "listed" if cut else False


def _hold(i: dict, why: str) -> None:
    """A human's step, never_target's reason said (as `build` does for an item's own target)."""
    i.update(by="human", protected=why,
             why_human=why if i["by"] == "executor" or i["why_human"] in ("", why, _NO_EXECUTOR)
             else f"{why}; {i['why_human']}")


def _said_weights(items: list[dict]) -> list[dict]:
    """IR1ca: each item's weight, in words, kept on it for every rendering (`_weight`)."""
    for i in items:
        i["weight_said"] = _weight(i)
    return items


def _ordered(items: list[dict]) -> list[dict]:
    """The executor's verbs first, in their order, then the steps for a human; numbered."""
    out = [i for i in items if i["by"] == "executor"] + [i for i in items if i["by"] != "executor"]
    for n, i in enumerate(out, 1):
        i["n"] = n
    return out


def build(row: dict, reader=None, *, protected=None, now: datetime | None = None, tenant: str = "") -> dict:
    """The plan of one finding (its row, as `entra.prepare_rows` marked it). `reader`: Graph,
    read only (None: nothing read, each parameter the log does not give marked « not read »).
    `protected(object_id) -> why`: a list of identities never a target (never_target, IDI1).
    `tenant` (IR1ca): the card's — "" the watch's own; `dir_tenant`, the test tenant, whose plan of a
    credential added disables the principal (`entra_tenant`). The plan says it (`tenant`)."""
    now = now or datetime.now(timezone.utc)
    kind = str(row.get("EntraKind") or "").strip().lower()
    event_at = when(row.get("TimeGenerated"))
    reads = _Reads(reader)
    note = ""
    items: list[dict] = []
    if row.get("OmittedOperations"):
        note = "a summary card: each operation has its plan on its own card, once polled"
    elif kind == "credential":
        items = entra_tenant.credential_items(row, reads) if tenant else _credential_items(row, reads)
    elif kind == "consent":
        items = _consent_items(row, reads, event_at)
    elif kind == "role":
        items = _role_items(row, reads, event_at)
    elif kind == "signin":
        items = _signin_items(row, reads)
    else:
        note = "a finding of another kind: no plan written by the code, check in Entra ID's logs"
    if tenant:      # IR1ca: on the test tenant, a principal's verbs alone, each fully read (§9.2, §3.5)
        entra_tenant.confine(items)
    said: list[str] = []
    items, defense = _defend(row, kind, items, protected, said)
    subject = _subject(row, kind)
    for i in items:       # CRD1 (review): what the target's own id does not hold
        if protected and i["verb"] and not (i["target"].get("id") and protected(i["target"]["id"])):
            # a sign-in's subject, whatever object the verb names; the list unreadable, a target whose id
            # is not read is covered too (it names nothing that can be judged)
            extra = next((w for w in (protected(x) for x in subject) if w), "")
            if not extra and not i["target"].get("id") and getattr(protected, "unreadable", False):
                extra = protected("")
            if extra:
                _hold(i, extra)
    for i in items:       # IR1ca: a principal disabled for its application, judged on the application's ids too
        of_app = next((w for w in map(protected, _application_ids(i)) if w), "") if protected else ""
        if of_app:
            _hold(i, of_app)
    for i in items:       # every item aimed at an identity (only a verb has a target): the executor's and a human's
        held = protected(i["target"].get("id", "")) if protected and i["target"].get("id") else ""
        if held:          # never a verb of the executor on it: a human's step (§3.5, the first lock), its reason said
            i.update(by="human", protected=held,
                     why_human=held if i["by"] == "executor" or i["why_human"] in ("", held, _NO_EXECUTOR)
                     else f"{held}; {i['why_human']}")
        elif i["by"] == "executor":
            i["why_human"] = _NO_EXECUTOR
    corr = str(row.get("CorrelationId") or "").strip()[:120]
    sessions = any((i.get("check") or {}).get("kind") == "sessions_revoked" or i["verb"] == "entra_revoke_sessions"
                   for i in items)
    return {
        "version": PLAN_VERSION, "kind": kind, "built_at": now.isoformat(), "event_at": event_at,
        "tenant": tenant,                   # IR1ca: the card's tenant, "" the watch's own
        # E-3 (IR1f): an hour absent or illegible is said — Verify then says « unreadable », never « held ».
        "event_at_why": "" if event_at or not sessions else (
            "the event's time is not read (TimeGenerated absent or unreadable): the revocation of the "
            "sessions cannot be compared with it, and “Verify” will say unreadable, never held"),
        # E-1, E-2 (IR1f): an identity of the defense in the finding, and who is protected, and why.
        "defense": defense, "protected": said,
        "correlation_id": corr,
        # IR1cd: the finding's EventId (its CorrelationId and target), the evidence a proposal of the watch says
        "event_id": str(row.get("EventId") or "").strip()[:240],
        "graph": {"read": reader is not None and not reads.why and reads.done > 0,
                  "why": reads.why or ("" if reads.done else "nothing to read")},
        "confirm": ("Check first with the author or the owner that it is not intended"
                    + (f" (CorrelationId {corr})" if corr else "") + ": legitimate (a known pipeline), "
                    "exclude it in the client's layer, and remove nothing."),
        "items": _said_weights(_ordered(items)), "note": note,
        # IR1ca: where every command of a test tenant's plan is typed — said by every rendering
        "window": entra_tenant.WINDOW_B + "." if tenant else "",
    }


# IR1ca (§6, the review of IR1a): what a text of the steps holds that is no command — a name an attacker
# chose (an application's, an author's), a reason — never draws a command block nor a line of its own:
# its backticks become quotes, its line breaks and other controls spaces.
_BREAKS = [*range(32), 127, 0x85, 0x2028, 0x2029]
_UNFENCED = str.maketrans({"`": "'", **{chr(c): " " for c in _BREAKS}})


def _plain(text) -> str:
    """A text of the steps outside a command: no backtick, no line break, no control character."""
    return str(text if text is not None else "").translate(_UNFENCED)


def _weight(i: dict) -> str:
    """IR1ca (§3.2): how a human will approve the verb once the identity executor exists — said for an
    executor's verb only, or one that waits only for its ids to be read (`entra_tenant.UNJUDGED`). Kept on
    the item (`weight_said`): the steps' text, the console and Discord say the same words."""
    if not i.get("weight") or not (i.get("by") == "executor" or i.get("why_human") == entra_tenant.UNJUDGED):
        return ""
    if i["weight"] == "heavy":
        return ("Weight: heavy — once the identity executor exists (IR1c), approved on the operator's "
                "workstation, with the operator's key, the target's name typed (IR1ch)")
    return "Weight: light — once the identity executor exists (IR1c), one click in the console"


def steps_text(plan: dict) -> list[str]:
    """The plan as the card's steps (Discord, the TUI, `glorfindel pending`): a line per item, its
    command between backticks — only ids in it, never a name. Every other text is plain (`_plain`,
    IR1ca): a name never closes nor opens a command, nor starts a line of its own."""
    lines = [_plain(plan.get("confirm"))] + [_plain(x) for x in plan.get("protected") or []]
    if plan.get("tenant"):
        lines.append(_plain(plan.get("window")) or entra_tenant.WINDOW_B + ".")
    for i in plan.get("items") or []:
        tag = f"[{_plain(i['verb'])}] " if i.get("verb") else ""
        cmd = f": `{_plain(i['command'])}`" if i.get("command") else ""
        line = f"{_plain(i['n'])}. {tag}{_plain(i['what'])}{cmd}{'. ' + _plain(i['weight_said']) if i.get('weight_said') else ''}"
        unread = [p for p in i.get("params") or [] if not p.get("read")]
        if unread:
            line += ". Not read: " + "; ".join(
                f"{_plain(p['name'])} ({_plain(p.get('why') or 'not read')})"
                + (f", to put in place of {placeholder(p['name'])}" if placeholder(p["name"]) in i.get("command", "") else "")
                for p in unread)
        if i.get("protected"):
            line += f". By hand: {_plain(i['protected'])}"
        elif i.get("why_human") in entra_tenant.SAID:
            line += f". By hand: {i['why_human']}"
        if i.get("find"):
            line += f". To find it: `{_plain(i['find'])}`"
        if i.get("before"):
            line += f". Before: `{_plain(i['before'])}`"
        if i.get("side_effect"):
            line += f". Side effect: {_plain(i['side_effect'])}"
        if i.get("rollback"):
            line += f". Way back: {_plain(i['rollback'])}"
        lines.append(line)
    if plan.get("note"):
        lines.append(_plain(plan["note"]))
    if plan.get("event_at_why"):
        why = _plain(plan["event_at_why"])
        lines.append(why[:1].upper() + why[1:] + ".")
    graph = plan.get("graph") or {}
    if not graph.get("read") and graph.get("why") and plan.get("items"):
        lines.append(f"Graph not read ({_plain(graph['why'])}): each parameter not read is marked, never made up.")
    if any(i.get("check") for i in plan.get("items") or []):
        lines.append("After the gesture: “Verify” on the card, in the console. The watch reads Graph again and says "
                     "held, not held or unreadable.")
    return [x for x in lines if x]
