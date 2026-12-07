"""The rules a deleted VM's isolation left for a NIC no local record names — found by their mark, taken off
by its release (ISO22, R-C07; ISO22b, Jonathan's decision of 07/12, Q30 B).

A VM gone, its NICs with it: its release looks for the rules named for the NICs its records name
(`_known_nics`, `_gone_vm_rules`, I7S). Its state lost (a crash, a home wiped, another host's
isolation), it knew none: `released`, and the pair one of its NICs left on a shared NSG — aimed at
an address Azure hands to the next VM — stayed. Here, the NSGs of the subscription are read once, and
each rule named `glorfindel-iso-<vm>-<nic>-<mark>` whose mark proves it that VM's NIC (the 128 bits of
the NIC's id, `_nic_mark`, the id rebuilt in the VM's resource group) goes the way I7S takes a known
NIC's: the NIC read first (`_gone_nic_check`: kept on a VM of the same name, or unreadable, its rules
stay), then the guard of turned rules (`_turned_guard`, I5Q, I4B: a deny a turned rule of ours waits
behind, one turned into an allow that opens another live NIC, stays — « kept »), then the delete. A
homonym's (another group, `web-2` beside `web`) never meets the mark: never touched.

What could not go is said under `left` (its NSG, why, the command that takes it off): the release stays
`released` (Q31 A: the VM is gone, nothing of it to give back to the network; I7 holds it). What went is
said under `taken_off`. A state of the VM's that cannot be read (I7S: the release keeps it, never
`released`) may name that NIC: each rule said, none taken off before its repair. A listing that fails is
said: nothing found is not nothing there. A reading that breaks never breaks the release: said, its
verdict as before.

Not seen (said in docs/azure.md): a NIC in another resource group than its VM's, a name cut to
Azure's 80 characters (the NIC's name dropped), an earlier version's names (6 or 8 hex).
"""
from __future__ import annotations

from glorfindel.providers.azure.nsg import _is_mark, _nic_mark, _rule_name, MARK_SIZE
from glorfindel.providers.azure.turned import _turned_guard
from glorfindel.response.ids import _parse_nsg_resource_id
from glorfindel.response.policy import _ERR_MAX, _first_line


def _nic_of(name: str, vm_name: str, base: str) -> str | None:
    """The NIC id a rule's name proves, or None: `glorfindel-iso-<vm>-<nic>[-b]-<mark>[-out]`, the
    NIC's id rebuilt under `base` (the VM's group) and hashed — its mark, or no proof (A0)."""
    head = f"glorfindel-iso-{vm_name.lower()}-"
    name = name.lower()
    if not name.startswith(head):
        return None
    rest = name[len(head):].removesuffix("-out")
    nic, _, mark = rest.rpartition("-")
    if not nic or len(mark) != MARK_SIZE or not _is_mark(mark):
        return None
    for short in (nic, nic.removesuffix("-b")):        # the second base (I4A): `-b` before the mark
        cid = f"{base}/providers/microsoft.network/networkinterfaces/{short}"
        if short and _nic_mark(cid) == mark:
            return cid
    return None


def _left(where: str, cid: str, vm_name: str, why: str) -> str:
    """A rule this release could not take off, said: where it is, whose, why, and the gesture, in full —
    once: a reason that already names it bare (`_gone_nic_check`'s, a NIC on a VM of the same name) has it
    completed in place, never followed by it again (ISO23b, the r2 of ISO22b)."""
    rg, nsg, name = where.split("/", 2)
    command = f"az network nsg rule delete -g {rg} --nsg-name {nsg} -n {name}"
    said = (f"{where} left: named for NIC {cid.rsplit('/', 1)[-1]} of {vm_name}, deleted, which no local record "
            f"names — not taken off by this release: ")
    if "(az network nsg rule delete)" in why:
        return said + why.replace("(az network nsg rule delete)", f"({command})")
    return f"{said}{why}; take it off by hand if it is no longer wanted ({command}), or run the release again"


def _proven(nsgs: list, vm_name: str, base: str, seen: set) -> list[tuple]:
    """(NSG, rule, `rg/nsg/name`, NIC id) for each rule whose mark proves it a NIC of this VM's that no
    local record names (`seen`: those that do, `_gone_vm_rules`'s)."""
    out = []
    for nsg in nsgs:
        n_rg, n_name = _parse_nsg_resource_id(nsg.id)
        for r in (getattr(nsg, "security_rules", None) or []):
            cid = _nic_of(_rule_name(r), vm_name, base)
            if cid is not None and cid not in seen:
                out.append((nsg, r, f"{n_rg}/{n_name}/{_rule_name(r)}", cid))
    return out


def _take_off(conn, resource_id: str, vm_name: str, known: list[str], out: dict, take: bool) -> None:
    cut = resource_id.lower().find("/providers/")
    if cut < 0:
        return
    base = resource_id[:cut].lower()
    seen = {k.rstrip("/").lower() for k in known}
    try:
        nsgs = list(conn._network.network_security_groups.list_all())
    except Exception as exc:
        out["left"].append(f"{vm_name} deleted: the rules named for NICs no local record names were not looked for "
                           f"(NSG listing unreadable: {_first_line(exc)[:_ERR_MAX]})")
        return
    nic_why: dict[str, str | None] = {}
    guard = None
    for nsg, r, where, cid in _proven(nsgs, vm_name, base, seen):
        if not take:                         # a state of its unreadable (I7S): nothing taken off on a guess
            out["left"].append(_left(where, cid, vm_name, "a state of its that cannot be read may name that NIC — "
                                     "repair it first (the release keeps it, release_partial)"))
            continue
        if cid not in nic_why:               # as I7S: a NIC kept on a VM of its name, or unread, keeps them
            nic_why[cid] = conn._gone_nic_check(resource_id, vm_name, cid)
        if nic_why[cid]:
            out["left"].append(_left(where, cid, vm_name, nic_why[cid]))
            continue
        if guard is None:                    # the NICs listed only when a rule of ours is turned (I5Q)
            try:
                guard = _turned_guard(conn._network, nsgs)
            except Exception as exc:
                guard = f"the NICs of the subscription could not be read, no turned rule excluded " \
                        f"({_first_line(exc)[:_ERR_MAX]})"
        if isinstance(guard, str):
            out["left"].append(_left(where, cid, vm_name, guard))
            continue
        if held := guard(nsg, r):            # ISO26's guard: taking it off would change another VM's flows
            out["left"].append(_left(where, cid, vm_name, f"kept by the guard of turned rules: {held}"))
            continue
        err = conn._delete_rule(*where.split("/", 2))
        if err:                              # Azure refused: said, the release stays `released` (Q31 A)
            out["left"].append(_left(where, cid, vm_name, f"Azure refused the delete: {err}"))
        else:
            out["taken_off"].append(where)


def gone_left(conn, resource_id: str, vm_name: str, known: list[str], take: bool = True) -> dict:
    """The rules named for a NIC of this deleted VM that no local record names (`known`: those it does,
    looked for by `_gone_vm_rules`): taken off (`taken_off`, each `rg/nsg/name`), or said with why and
    the gesture (`left`). `take`: False when a state of the VM's cannot be read (`_gone_vm_unknown`) —
    each said, none taken off (its repair comes first, the file kept). Only the keys that hold something.
    Never raises: a reading that breaks is said."""
    out: dict = {"left": [], "taken_off": []}
    try:
        _take_off(conn, resource_id, vm_name, known, out, take)
    except Exception as exc:
        out["left"].append(f"{vm_name} deleted: the rules named for NICs no local record names were not looked for"
                           f"{' in full' if out['taken_off'] else ''} ({_first_line(exc)[:_ERR_MAX]})")
    return {k: v for k, v in out.items() if v}
