"""A rule of an NSG, and whether it reaches a VM (LEV2, #690; docs/design/levee-probation.md §4.1):
on a shared NSG only a rule that covers the VM is a gesture on it. Read from an SDK object, a
request body of the activity log, or what the isolation noted (`nsg_rules_at_isolation`).

ISO14 (R-E11): a rule is judged on what it held BEFORE a gesture as well — a deny re-aimed away from the VM
opens it, a rule rewritten to cover it then deleted took off what covered it. The content before, with no
read more: the latest content known before the gesture wins — the rule's latest earlier operation in the
window already read (`rule_ops`), or the list the isolation noted when it was read inside the window and
before the gesture (`LISTED_AT`), and newer than that operation. Neither sure: unknown, and it counts
(`rule_before`)."""
from __future__ import annotations

import ipaddress
import json
from datetime import timedelta

# The moment an NSG's list was noted at the isolation, beside its rules (`nsg_rules_at_isolation`): never a
# rule's name (Azure's begin with a letter or a digit). Without it (a state before ISO14): the list unsure.
LISTED_AT = "@listed_at"
# Azure's clock and the host's, and the order of two moments that close: a list is « before » a gesture
# only this much before it, « in the window » only this much after its start.
SKEW = timedelta(seconds=120)
WAS = "covered the VM before it was rewritten"
WRITE_UNKNOWN = "what it covered before this write is not known: it counts"
DELETED = "covered the VM before it was deleted"
DELETE_UNKNOWN = "what it covered when deleted is not known: it counts"
_WRITE = "microsoft.network/networksecuritygroups/securityrules/write"
_DELETE = "microsoft.network/networksecuritygroups/securityrules/delete"


def _k(resource_id) -> str:
    return str(resource_id or "").strip().rstrip("/").lower()


def _side(rule: dict, side: str) -> tuple[list[str], list[str]]:
    """(prefixes, ASG ids) of one side of a rule, from an SDK object's fields or a request body's."""
    pre = [rule.get(f"{side}_address_prefix")] + list(rule.get(f"{side}_address_prefixes") or [])
    asgs = [a if isinstance(a, str) else a.get("id") if isinstance(a, dict) else getattr(a, "id", None)
            for a in (rule.get(f"{side}_application_security_groups") or [])]
    return [str(p) for p in pre if p], [_k(a) for a in asgs if a]


def _rule_fields(source) -> dict | None:
    """A rule as {direction, source_…, destination_…}: from an SDK object, or a request body
    (`{"properties": {"direction", "sourceAddressPrefix", …}}`, camelCase). None: nothing read."""
    if source is None:
        return None
    if isinstance(source, str):
        try:
            source = json.loads(source)
        except ValueError:
            return None
    if isinstance(source, dict):
        p = source.get("properties") if isinstance(source.get("properties"), dict) else source
        camel = {"direction": "direction",
                 "sourceAddressPrefix": "source_address_prefix",
                 "sourceAddressPrefixes": "source_address_prefixes",
                 "destinationAddressPrefix": "destination_address_prefix",
                 "destinationAddressPrefixes": "destination_address_prefixes",
                 "sourceApplicationSecurityGroups": "source_application_security_groups",
                 "destinationApplicationSecurityGroups": "destination_application_security_groups"}
        out = {snake: p.get(c, p.get(snake)) for c, snake in camel.items()}
        return out if any(v for v in out.values()) else None
    fields = ("direction", "source_address_prefix", "source_address_prefixes", "destination_address_prefix",
              "destination_address_prefixes", "source_application_security_groups",
              "destination_application_security_groups")
    out = {f: getattr(source, f, None) for f in fields}
    out["direction"] = str(getattr(out["direction"], "value", out["direction"]) or "")
    return out


def rule_record(rule) -> dict:
    """A rule of an NSG as the isolation notes it (`nsg_rules_at_isolation`, Q16): its name, its
    direction, its prefixes and ASG ids — plain JSON, read back by rule_covers."""
    out: dict = {"name": str(getattr(rule, "name", "") or "")}
    for key, value in (_rule_fields(rule) or {}).items():
        if key.endswith("application_security_groups"):
            ids = [a if isinstance(a, str) else a.get("id") if isinstance(a, dict) else getattr(a, "id", None)
                   for a in value or []]
            out[key] = [str(i) for i in ids if i]
        elif key.endswith("prefixes"):
            out[key] = [str(x) for x in value or []]
        else:
            out[key] = str(value) if value not in (None, "") else None
    return out


def rule_covers(rule: dict | None, ips: list[str], asgs: set[str]) -> bool:
    """The rule reaches the VM: its destination (inbound) or source (outbound) holds one of its
    addresses, `*`, a tag (not evaluated: it counts), a prefix holding one, or one of its ASGs. A
    rule that can't be read, or names neither side, counts."""
    if not rule:
        return True
    d = str(rule.get("direction") or "").lower()
    sides = ["destination"] if d == "inbound" else ["source"] if d == "outbound" else ["destination", "source"]
    named = False
    for side in sides:
        prefixes, side_asgs = _side(rule, side)
        named = named or bool(prefixes or side_asgs)
        if set(side_asgs) & asgs:
            return True
        for p in prefixes:
            if p.strip().lower() in ("*", "any"):
                return True
            try:
                net = ipaddress.ip_network(p.strip(), strict=False)
            except ValueError:
                return True                   # a service tag: VirtualNetwork, or one not evaluated here
            if any(_in(ip, net) for ip in ips):
                return True
    return not named


def _in(ip: str, net) -> bool:
    try:
        return ipaddress.ip_address(ip) in net
    except ValueError:
        return False


def _extension_type(e: dict) -> str:
    """An extension's type as its write's request body says it (`properties.type`), or "" when the body
    does not (LEV3: an expected caller is then never excused for it, Q6)."""
    import json
    body = (e.get("properties") or {}).get("requestbody") if isinstance(e.get("properties"), dict) else None
    if isinstance(body, str):
        try:
            body = json.loads(body)
        except ValueError:
            return ""
    props = body.get("properties") if isinstance(body, dict) else None
    if not isinstance(props, dict) or not isinstance(props.get("type"), str):
        return ""
    return str(props["type"])[:80]


def door_origins(resource_id: str, out: dict, planned=None) -> None:
    """LEV3 (relecture 1): the NSG each NIC in quarantine had, which the lift will put back — a gesture on
    it, or on a rule of it, is a door, and its scope is read for rights. Recorded by the isolation
    (`original_nsg_id`); not recorded, or the state unreadable: unreadable, the lift held."""
    from glorfindel.response.state import _load_isolation_state
    try:
        state = _load_isolation_state(resource_id) or {}
    except Exception as exc:
        out["origins_unknown"] = [f"the isolation's state unreadable, the NSG the lift puts back unknown: "
                                  f"{str(exc)[:120]}"]
        return
    unknown = []
    for p in state.get("placements") or []:
        if not isinstance(p, dict) or p.get("kind") != "quarantine":
            continue
        nic = str(p.get("nic_id") or "?").rsplit("/", 1)[-1]
        if planned is None:                 # no plan of the release to share: what the state records alone
            if "original_nsg_id" not in p:
                unknown.append(f"the NSG the lift puts back on {nic} is not recorded")
            elif p["original_nsg_id"]:
                out["nsgs"].setdefault(str(p["original_nsg_id"]), None)
            continue
        try:                                # tour 3 (Codex B6): the release's own plan, its tag's priority too
            original = planned(p)
        except Exception as exc:
            unknown.append(f"the NSG the lift puts back on {nic} is not known ({str(exc)[:120]})")
            continue
        if original:
            out["nsgs"].setdefault(str(original), None)
    out["origins_unknown"] = unknown


def _body(e: dict):
    return (e.get("properties") or {}).get("requestbody") if isinstance(e.get("properties"), dict) else None


def rule_ops(events) -> dict:
    """ISO14: the operations of each rule in the events already read, {rule id folded: [{"id", "at", "op",
    "landed", "rule"}]}, oldest first: one per operation (its Started and its Succeeded are one), `at` its
    first event, `landed` when an event of it says Succeeded, `rule` its request body read (None: unread)."""
    from glorfindel.providers.azure.recovery import _utc
    out: dict = {}
    for n, e in enumerate(events):
        op = str((e.get("operationName") or {}).get("value") or "").lower()
        at = _utc(e.get("eventTimestamp"))
        if op not in (_WRITE, _DELETE) or at is None:
            continue
        oid = str(e.get("operationId") or "").lower() or f"#{n}"
        ops = out.setdefault(_k(e.get("resourceId") or e.get("resourceUri")), {})
        o = ops.setdefault(oid, {"id": oid, "at": at, "op": op, "landed": False, "rule": None})
        o["at"] = min(o["at"], at)
        o["landed"] |= str((e.get("status") or {}).get("value") or "").lower() == "succeeded"
        o["rule"] = o["rule"] or _rule_fields(_body(e))
    return {rid: sorted(ops.values(), key=lambda o: o["at"]) for rid, ops in out.items()}


def _said(o: dict, ips, asgs) -> str:
    if o["op"] == _DELETE:
        return "not"                         # after a deletion, the rule is no more
    return "unknown" if o["rule"] is None else "covers" if rule_covers(o["rule"], ips, asgs) else "not"


def _listed(t: dict, rid: str, nsg: str | None, at) -> tuple[str, object]:
    """What the isolation's list says the rule held, and the moment it was read: sure only when read inside
    the window and before the event (SKEW). Absent from a sure list, the rule was not there ("not"); present
    in another form, unknown (ISO14 c1). Not sure: ("unknown", None)."""
    from glorfindel.providers.azure.recovery import _utc
    listed = (t.get("at_isolation") or {}).get(_k(nsg)) if nsg else None
    when = _utc(listed.get(LISTED_AT)) if isinstance(listed, dict) else None
    start = t.get("start")
    if when is None or start is None or when + SKEW > at or when - SKEW < start:
        return "unknown", None
    name = rid.rsplit("/", 1)[-1]
    if name not in listed:
        return "not", when
    was = listed[name]
    if not isinstance(was, dict):
        return "unknown", when
    return ("covers" if rule_covers(was, t["ips"], t["asgs"]) else "not"), when


def before_said(t: dict, rid: str, nsg: str | None, e: dict) -> str:
    """"covers", "not" or "unknown": what the rule `rid` held just before the event `e` (ISO14). The latest
    content known before it wins. Its operations before it, the latest first: one landed says it; one not
    known to have landed (only started, failed, or at the same moment) settles it only when it may have
    covered — else the walk goes on. The isolation's list (`_listed`), sure, is newer than every operation
    older than its moment: the walk reaching one (or one in SKEW's margin around it), a list that says
    "covers" or "unknown" says it — an older operation never takes a gesture off it; a list that says "not"
    lets the walk go on, as before it (never a gesture less). Nothing sure: unknown."""
    from glorfindel.providers.azure.recovery import _utc
    at, oid = _utc(e.get("eventTimestamp")), str(e.get("operationId") or "").lower()
    if at is None:
        return "unknown"
    lst, when = _listed(t, rid, nsg, at)
    earlier = [o for o in (t.get("rule_ops") or {}).get(rid) or [] if o["at"] <= at and (not oid or o["id"] != oid)]
    for o in reversed(earlier):
        if when is not None and lst != "not" and o["at"] <= when + SKEW:
            return lst                       # the list read after it, or as close: the prudent of the two
        said = _said(o, t["ips"], t["asgs"])
        if (o["landed"] and o["at"] < at) or said != "not":
            return said
    return lst


def rule_before(t: dict, rid: str, nsg: str | None, e: dict) -> str:
    """Why a rule's gesture counts by what the rule held before it (ISO14), said on the card; "" when it
    did not cover the VM, sure."""
    said = before_said(t, rid, nsg, e)
    deleted = str((e.get("operationName") or {}).get("value") or "").lower() == _DELETE
    if said == "covers":
        return DELETED if deleted else WAS
    return "" if said == "not" else DELETE_UNKNOWN if deleted else WRITE_UNKNOWN
