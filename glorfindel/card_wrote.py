"""CPW1 (#2024): what a card of the control plane says was written — a role assigned, a NSG's rules.

The cards « Azure role assigned » and « NSG changed outside Glorfindel » said who made the operation, from
where, on which resource (WHO1) — never what it wrote. The measure of 18/12 (the bench, 8 assignments and a NSG
written by Terraform) says where it is: the operation's Start line carries the request (`Properties_d.
requestbody`), the NSG's Accept line its response (`Properties_d.responseBody`), its Success line neither. The
two rules take it on the same operation's lines, in their `summarize` (`WriteRequest`, `WriteResponse`), never
from another operation, never when its lines name several callers (glorfindel/rules/azure/detection_rules.yaml).

`of_row` reads them into the card's field `wrote` (the contract: docs/glorfindel.md, « Ce qui a été écrit »):

- **a role** (`kind` `role_assignment`): its definition (`role_id`), its name — a built-in role's from
  `BUILTIN_ROLES`, a custom role's read on Azure (`RoleNames`, glorfindel/providers/azure/role_names.py), a 404
  said, never a name —, the mark of a privileged role (`PRIVILEGED_ROLES`, the one place it lives); the principal,
  its type as the author wrote it (never guessed), named when it is known — Glorfindel, an operator, an injector
  (glorfindel/caller_who.py), a discovered VM's identity (the topology's `identity_vms`) — else « unknown »; the
  scope, read in the assignment's id (`_ResourceId`), its kind and its name.
- **a NSG** (`kind` `nsg`): each rule written — its name, direction, access, priority, protocol, ports, sources and
  destinations —, a rule open to any source marked (`open_source`: `OPEN_SOURCES`, inbound, not a Deny). A write
  of the NSG carries its whole list (Terraform writes the rules with the NSG, one PUT): the watch keeps no state of
  a client's rules, so the card shows the list and says what changed is not known.

Display only, as `who`: never in the dedup (`_row_identity` reads CorrelationId, operation and resource), never
the severity, the mode or the action — a privileged role is a mark, never an escalation. What cannot be read is
said in `limits`, never hidden (A0): an unreadable body shown at its start (`body_unread`), as written. Every text
from the outside is cleaned of its control and format characters and cut; the console escapes it.
"""
from __future__ import annotations

import json
import logging
import re
import threading
import time
import unicodedata

logger = logging.getLogger(__name__)

KIND_ROLE = "role_assignment"
KIND_NSG = "nsg"
ROLE_WRITE = "microsoft.authorization/roleassignments/write"
NSG_WRITE = "microsoft.network/networksecuritygroups/write"
NSG_DELETE = "microsoft.network/networksecuritygroups/delete"
RULE_WRITE = "microsoft.network/networksecuritygroups/securityrules/write"
RULE_DELETE = "microsoft.network/networksecuritygroups/securityrules/delete"
NSG_OPS = (NSG_WRITE, NSG_DELETE, RULE_WRITE, RULE_DELETE)
# The columns the two rules project (the bodies, as their lines carry them): off the signal's row once read.
BODY_COLUMNS = ("WriteRequest", "WriteResponse")

# The privileged roles, by the GUID of their built-in definition (the same in every tenant): every right, or the
# right to grant one. The one place this list lives (tests/unit/test_card_wrote.py holds it).
PRIVILEGED_ROLES = {
    "8e3af657-a8ff-443c-a75c-2fe8c4bcb635": "Owner",
    "b24988ac-6180-42a0-ab88-20f7382dd24c": "Contributor",
    "18d7d88d-d35e-4fb5-a5c3-7773c20a72d9": "User Access Administrator",
    "f58310d9-a9f6-439a-9e8d-f62e7b41a168": "Role Based Access Control Administrator",
}
# Built-in roles named without a read on Azure (their GUIDs are public); any other is read (`RoleNames`).
BUILTIN_ROLES = {
    **PRIVILEGED_ROLES,
    "acdd72a7-3385-48ef-bd42-f606fba81ae7": "Reader",
    "3913510d-42f4-4e42-8a64-420c390055eb": "Monitoring Metrics Publisher",
}
# A source that is any address: a rule that lets it in is open to any source.
OPEN_SOURCES = frozenset({"*", "0.0.0.0/0", "0.0.0.0", "internet", "any", "::/0"})

TEXT_MAX = 160          # a text read in a body, cut
NAME_MAX = 80           # a name (a role's, a rule's, a principal's)
LIST_MAX = 20           # the ports, sources or destinations of one rule
RULES_MAX = 50          # the rules of one card; beyond, `rules_omitted`
VMS_MAX = 10            # the VMs a principal is the identity of
BODY_MAX = 64_000       # a body beyond this is not parsed
RAW_MAX = 300           # the start of a body that cannot be read, shown as written
NAME_TTL_S = 6 * 3600.0     # a custom role's name, kept
ERROR_TTL_S = 600.0         # a failed read, kept before another try
CACHE_MAX = 500

SEVERAL = "Its lines name several callers: what was written is not shown, it may be another caller's."
NOT_CARRIED = ("The rule's query does not carry what was written (no WriteRequest column): a copy of the rule "
               "older than CPW1, in the client's layer?")
NO_BODY = "No line of the operation carries its body (its Start line not read, or older than the window)."
UNREADABLE = "The body does not read as JSON (or it is cut): its start is shown as written."
TOO_LONG = "The body is too long to read here: its start is shown as written."
WHOLE_LIST = ("The NSG was written with its whole list of rules (one write): what changed is not known, the watch "
              "keeps no state of a client's rules.")
NO_RULE = "The body holds no rule (no securityRules)."
NO_TYPE = "The principal's type is not in the body (the assignment's author did not give it): not guessed."
NO_PRINCIPAL = "The body names no principal (principalId)."
NO_ROLE = "The body names no role (roleDefinitionId)."
UNKNOWN_PRINCIPAL = "Unknown principal: not Glorfindel, an operator, an injector, nor a discovered VM's identity."
IDENTITIES_UNREAD = "Unknown principal: the VMs' identities could not be read on Azure."
ROLE_GONE = "The role definition no longer exists (404): its name is not known."
ROLE_NO_READER = "A custom role, its name not read: no reader (a dry run)."
SCOPE_FROM_BODY = "The scope is read in the body, not in the assignment's id."
SCOPE_UNREAD = "The assignment's scope is not read."

_GUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", re.I)
_ROLE_DEF = re.compile(r"/roledefinitions/(?P<guid>[0-9a-f-]{36})/?$", re.I)
_ROLE_RE = re.compile(r"^(?P<scope>.*?)/providers/microsoft\.authorization/roleassignments/[^/]+/?$", re.I)
_NSG_RE = re.compile(r"/networksecuritygroups/(?P<nsg>[^/]+)(?:/securityrules/(?P<rule>[^/]+))?/?$", re.I)
_MG_RE = re.compile(r"^/providers/microsoft\.management/managementgroups/(?P<name>[^/]+)$", re.I)
_SUB_RE = re.compile(r"^/subscriptions/(?P<name>[^/]+)$", re.I)
_RG_RE = re.compile(r"^/subscriptions/[^/]+/resourcegroups/(?P<name>[^/]+)$", re.I)
_RES_RE = re.compile(r"^/subscriptions/[^/]+/resourcegroups/[^/]+/providers/(?P<path>.+)$", re.I)
# How the card names a known principal (caller_who's names).
_KNOWN_NAMES = {"glorfindel": "Glorfindel", "operator": "an operator", "restore": "a principal that restores"}


def _clean(value, limit: int = TEXT_MAX) -> str:
    """A text from the outside, for display: its control and format characters taken off, cut at `limit`."""
    if value is None or isinstance(value, (dict, list)):
        return ""
    text = "".join(" " if unicodedata.category(c) in ("Cc", "Cf", "Zl", "Zp") else c for c in str(value)).strip()
    return text if len(text) <= limit else text[:limit - 1] + "…"


def _int(value) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0


def _lower(d) -> dict:
    """A JSON object's keys in lower case (ARM writes `roleDefinitionId`, a client's copy may differ)."""
    return {str(k).lower(): v for k, v in d.items()} if isinstance(d, dict) else {}


def _short(rid: str) -> str:
    return str(rid or "").rstrip("/").rsplit("/", 1)[-1]


def _guid_of(role_id: str) -> str:
    m = _ROLE_DEF.search(role_id or "")
    return m.group("guid").lower() if m else ""


def without_bodies(row):
    """The row the signal carries: the bodies left out once `wrote` has read them (up to ~8 k characters each)."""
    if isinstance(row, dict) and any(c in row for c in BODY_COLUMNS):
        return {k: v for k, v in row.items() if k not in BODY_COLUMNS}
    return row


# ── a custom role's name ──

class RoleNames:
    """A custom role's name, read through `reader` (`RoleDefinitionReader`: the role definition's id → its
    `roleName`, raising on a refusal), cached: a name NAME_TTL_S, a failure ERROR_TTL_S. `__call__` → (name,
    limit): a 404 is ROLE_GONE, never a name; another failure says its status or its kind."""

    def __init__(self, reader, clock=time.monotonic) -> None:
        self._reader = reader
        self._clock = clock
        self._lock = threading.Lock()
        self._cache: dict[str, tuple[str, str, float]] = {}

    def __call__(self, role_id: str) -> tuple[str, str]:
        key = str(role_id or "").strip().lower()
        with self._lock:
            hit = self._cache.get(key)
            if hit and self._clock() < hit[2]:
                return hit[0], hit[1]
        try:
            out, ttl = (_clean(self._reader(str(role_id).strip()), NAME_MAX), ""), NAME_TTL_S
        except Exception as exc:
            status = getattr(exc, "status_code", None)
            why = f"HTTP {status}" if status else type(exc).__name__
            out, ttl = ("", ROLE_GONE if status == 404 else f"The role's name not read ({why})."), ERROR_TTL_S
        with self._lock:
            if len(self._cache) >= CACHE_MAX:
                self._cache.clear()
            self._cache[key] = (out[0], out[1], self._clock() + ttl)
        return out


def reader():
    """The watch's `RoleNames`, its reader on Azure (glorfindel/providers/azure/role_names.py)."""
    from glorfindel.providers.azure.role_names import RoleDefinitionReader
    return RoleNames(RoleDefinitionReader())


# ── the body ──

def _body(row: dict, columns: tuple) -> tuple[dict | None, str, list[str], str]:
    """(the body read, where from: "request" | "response", its limits, the start of a body unread) — the first of
    `columns` ((column, from), …) that reads as a JSON object. Never when the operation's lines name several
    callers: the body may be another's."""
    if _int(row.get("Callers")) > 1:
        return None, "", [SEVERAL], ""
    if not any(c in row for c, _ in columns):
        return None, "", [NOT_CARRIED], ""
    unread, limit = "", ""
    for column, source in columns:
        text = row.get(column)
        if isinstance(text, dict):
            return text, source, [], ""
        text = "" if text is None else str(text).strip()
        if not text:
            continue
        if len(text) > BODY_MAX:
            unread, limit = unread or text, limit or TOO_LONG
            continue
        try:
            parsed = json.loads(text)
        except ValueError:
            parsed = None
        if isinstance(parsed, dict):
            return parsed, source, [], ""
        unread, limit = unread or text, limit or UNREADABLE
    if unread:
        return None, "", [limit], _clean(unread, RAW_MAX)
    return None, "", [NO_BODY], ""


def _props(body) -> dict:
    """The body's `properties` (ARM's shape), else the body itself — its keys in lower case."""
    low = _lower(body)
    return _lower(low["properties"]) if isinstance(low.get("properties"), dict) else low


# ── a role assigned ──

def _scope(scope: str) -> dict:
    s = str(scope or "").rstrip("/")
    if not s:
        return {"scope": "/", "scope_kind": "root", "scope_name": "/", "scope_type": ""}
    out = {"scope": _clean(s, 400), "scope_kind": "", "scope_name": "", "scope_type": ""}
    for kind, rx in (("management_group", _MG_RE), ("subscription", _SUB_RE), ("resource_group", _RG_RE)):
        m = rx.match(s)
        if m:
            return {**out, "scope_kind": kind, "scope_name": _clean(m.group("name"), NAME_MAX)}
    m = _RES_RE.match(s)
    if m:
        parts = m.group("path").split("/")
        # provider/type/name[/subtype/subname…]: the type is the provider and every type, the name the last.
        kind = "/".join([parts[0], *parts[1::2]]) if len(parts) >= 3 else ""
        return {**out, "scope_kind": "resource", "scope_name": _clean(parts[-1], NAME_MAX),
                "scope_type": _clean(kind.lower(), TEXT_MAX)}
    return out


def _lookup(topology, section: str, key: str):
    from glorfindel.card_target import UNREAD
    if topology is None:
        return UNREAD
    try:
        return topology.lookup(section, key)
    except Exception as exc:  # a card is never lost to a topology that raises
        logger.warning("CPW1: the topology's %s unreadable (%s)", section, type(exc).__name__)
        return UNREAD


def _principal(w: dict, pid: str, topology) -> None:
    from glorfindel import caller_who, injector_identity
    from glorfindel.card_target import UNREAD
    key = pid.lower()
    if not _GUID.fullmatch(key):
        w["limits"].append("The principal's id does not read as an id: shown as written.")
    # The row's mark (GlorfindelIdentity) is its caller's, never the principal's: never passed here.
    known = caller_who.known((key,), False, oid=key)
    if known:
        hit = injector_identity.from_env().of(key) if known == caller_who.KNOWN_INJECTOR else None
        w["principal_known"] = known
        w["principal_name"] = hit[0] if hit else _KNOWN_NAMES.get(known, known)
        return
    vms = _lookup(topology, "identity_vms", key)
    if vms is UNREAD:
        w["limits"].append(IDENTITIES_UNREAD)
    elif isinstance(vms, list) and vms:
        held = [v for v in vms if isinstance(v, (list, tuple)) and len(v) == 2][:VMS_MAX]
        w["principal_known"] = "vm"
        w["principal_vms"] = [{"id": str(v[0]), "name": _clean(_short(v[0]), NAME_MAX),
                               "identity": "system" if v[1] == "system" else "user"} for v in held]
        more = len(vms) - 1
        w["principal_name"] = w["principal_vms"][0]["name"] + (f" and {more} more VM(s)" if more else "")
    else:
        w["limits"].append(UNKNOWN_PRINCIPAL)


def _role(row: dict, topology, role_names) -> dict:
    w = {"kind": KIND_ROLE, "from": "", "limits": [], "role_id": "", "role_name": "", "role_name_from": "",
         "privileged": False, "principal_id": "", "principal_type": "", "principal_known": "", "principal_name": "",
         "principal_vms": []}
    body, source, limits, unread = _body(row, (("WriteRequest", "request"),))
    w["from"], w["limits"] = source, list(limits)
    if unread:
        w["body_unread"] = unread
    props = _props(body)
    m = _ROLE_RE.match(str(row.get("_ResourceId") or row.get("ResourceId") or "").strip())
    if m:
        w.update(_scope(m.group("scope")))
    elif props.get("scope"):
        w.update(_scope(str(props["scope"])))
        w["limits"].append(SCOPE_FROM_BODY)
    else:
        w.update({"scope": "", "scope_kind": "", "scope_name": "", "scope_type": ""})
        w["limits"].append(SCOPE_UNREAD)
    if body is None:
        return w
    role_id = _clean(props.get("roledefinitionid"), 400)
    guid = _guid_of(role_id)
    w["role_id"] = role_id
    if not role_id:
        w["limits"].append(NO_ROLE)
    elif not guid:
        w["limits"].append("The role definition's id does not read: shown as written.")
    elif guid in BUILTIN_ROLES:
        w["role_name"], w["role_name_from"] = BUILTIN_ROLES[guid], "builtin"
    elif role_names is None:
        w["limits"].append(ROLE_NO_READER)
    else:
        name, limit = role_names(role_id)
        w["role_name"], w["role_name_from"] = name, "azure" if name else ""
        if limit:
            w["limits"].append(limit)
    w["privileged"] = guid in PRIVILEGED_ROLES
    w["principal_type"] = _clean(props.get("principaltype"), 40)
    if not w["principal_type"]:
        w["limits"].append(NO_TYPE)
    pid = _clean(props.get("principalid"), NAME_MAX)
    w["principal_id"] = pid
    if pid:
        _principal(w, pid, topology)
    else:
        w["limits"].append(NO_PRINCIPAL)
    return w


# ── a NSG's rules ──

def _values(p: dict, one: str, many: str) -> list[str]:
    got = [p.get(one)] + (p.get(many) if isinstance(p.get(many), list) else [])
    return [t for t in (_clean(v, NAME_MAX) for v in got) if t][:LIST_MAX]


def _groups(p: dict, key: str) -> list[str]:
    """An application security group named by its id: `asg:<name>`."""
    got = p.get(key) if isinstance(p.get(key), list) else []
    return [f"asg:{_clean(_short(_lower(g).get('id')), NAME_MAX) or '?'}" for g in got][:LIST_MAX]


def open_source(rule: dict) -> bool:
    """A rule that lets any source in: inbound (or of a direction not read), not a Deny, a source in
    OPEN_SOURCES. An access or a direction that does not read counts as open — never hidden (A0)."""
    if str(rule.get("access") or "").strip().lower() == "deny":
        return False
    if str(rule.get("direction") or "").strip().lower() == "outbound":
        return False
    return any(str(s).strip().lower() in OPEN_SOURCES for s in rule.get("sources") or ())


def _rule(raw, name: str = "") -> dict:
    r = _lower(raw)
    p = _props(raw)
    priority = p.get("priority")
    rule = {
        "name": _clean(r.get("name") or p.get("name") or name, NAME_MAX),
        "direction": _clean(p.get("direction"), 20),
        "access": _clean(p.get("access"), 20),
        "priority": priority if isinstance(priority, int) and not isinstance(priority, bool) else _clean(priority, 20),
        "protocol": _clean(p.get("protocol"), 20),
        "ports": _values(p, "destinationportrange", "destinationportranges"),
        "sources": _values(p, "sourceaddressprefix", "sourceaddressprefixes")
        + _groups(p, "sourceapplicationsecuritygroups"),
        "destinations": _values(p, "destinationaddressprefix", "destinationaddressprefixes")
        + _groups(p, "destinationapplicationsecuritygroups"),
    }
    rule["open_source"] = open_source(rule)
    return rule


def _nsg(row: dict, op: str) -> dict:
    m = _NSG_RE.search(str(row.get("_ResourceId") or row.get("ResourceId") or "").strip())
    named_rule = _clean(m.group("rule"), NAME_MAX) if m and m.group("rule") else ""
    w = {"kind": KIND_NSG, "from": "", "limits": [], "nsg": _clean(m.group("nsg"), NAME_MAX) if m else "",
         "rule": named_rule, "changed": "rule" if op in (RULE_WRITE, RULE_DELETE) else "all",
         "deleted": op in (NSG_DELETE, RULE_DELETE), "rules": [], "rules_omitted": 0}
    if w["deleted"]:
        return w                        # a deletion carries no body: the NSG, or its rule, is gone
    body, source, limits, unread = _body(row, (("WriteRequest", "request"), ("WriteResponse", "response")))
    w["from"], w["limits"] = source, list(limits)
    if unread:
        w["body_unread"] = unread
    if body is None:
        return w
    props = _props(body)
    if isinstance(props.get("securityrules"), list):
        rules = [_rule(r) for r in props["securityrules"] if isinstance(r, dict)]
        w["changed"] = "all"
        w["limits"].append(WHOLE_LIST)
    elif any(k in props for k in ("access", "direction", "protocol", "priority")):
        rules = [_rule(body, named_rule)]
    else:
        rules = []
        w["limits"].append(NO_RULE)
    # A rule open to any source is never the one left out: those first, each kind in the body's order.
    rules = [r for r in rules if r["open_source"]] + [r for r in rules if not r["open_source"]]
    w["rules"], w["rules_omitted"] = rules[:RULES_MAX], max(0, len(rules) - RULES_MAX)
    return w


# ── the card ──

def of_row(row, topology=None, role_names=None) -> dict | None:
    """The card's field `wrote` for a row of the control plane: a role assigned or a NSG written; None for another
    operation and for a summary card (`OmittedOperations`: each operation its own). Never raises: a row that
    cannot be read says so in `limits`."""
    if not isinstance(row, dict) or row.get("OmittedOperations"):
        return None
    op = str(row.get("OperationNameValue") or "").strip().lower()
    if op != ROLE_WRITE and op not in NSG_OPS:
        return None
    kind = KIND_ROLE if op == ROLE_WRITE else KIND_NSG
    try:
        return _role(row, topology, role_names) if kind == KIND_ROLE else _nsg(row, op)
    except Exception as exc:  # a card is never lost to what it wrote
        logger.warning("CPW1: what the operation wrote unreadable (%s)", type(exc).__name__)
        return {"kind": kind, "from": "", "limits": [f"What was written could not be read ({type(exc).__name__})."]}


def said(wrote) -> str:
    """The sentence the card's reason adds (« Wrote: … »); "" for no `wrote`, or a deletion (the operation says
    it). The names are the outside's, cleaned and cut (`_clean`)."""
    if not isinstance(wrote, dict):
        return ""
    limits = [str(x) for x in wrote.get("limits") or []]
    if wrote.get("kind") == KIND_ROLE:
        if not (wrote.get("role_id") or wrote.get("principal_id")):
            return f" What was written is not read: {limits[0]}" if limits else ""
        role = wrote.get("role_name") or _guid_of(str(wrote.get("role_id") or "")) or "?"
        mark = " (privileged)" if wrote.get("privileged") else ""
        who = wrote.get("principal_name") or wrote.get("principal_id") or "?"
        unknown = "" if wrote.get("principal_known") else " (unknown principal)"
        where = f"{str(wrote.get('scope_kind') or 'scope').replace('_', ' ')} {wrote.get('scope_name') or '?'}"
        return f" Wrote: role {role}{mark} to {wrote.get('principal_type') or 'principal'} {who}{unknown}, at {where}."
    if wrote.get("kind") != KIND_NSG or wrote.get("deleted"):
        return ""
    rules = [r for r in wrote.get("rules") or [] if isinstance(r, dict)]
    if not wrote.get("from"):
        return f" What was written is not read: {limits[0]}" if limits else ""
    count = len(rules) + _int(wrote.get("rules_omitted"))
    text = f" Wrote: {count} rule(s)" + (", the whole list (what changed is not known)"
                                         if wrote.get("changed") == "all" else "")
    opened = [r.get("name") or "?" for r in rules if r.get("open_source")]
    if opened:
        text += f"; open to any source: {', '.join(opened[:5])}{' …' if len(opened) > 5 else ''}"
    return text + "."
