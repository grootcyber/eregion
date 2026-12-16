"""WHO2 (#2021): the injectors' identities, as the watch knows them — the callers an exercise's operation of the
control plane may come from.

    variable                      whose                           the card names it
    EREGION_INJECTOR_OBJECT_ID    Orodruin's VM, its managed      « Orodruin (injector host, <id>) »
                                  identity (the `principal_id`
                                  output of infra/orodruin)

Each a list of object ids, commas or spaces, compared in lower case — read as EREGION_OPERATOR_OBJECT_ID is
(eregion_core/never_target.py, `ids`). Read strictly: an entry that is no object id refuses the whole list
(`UNREADABLE`) — a typo would leave the injector read as no one, or a mistaken id read as the injector; none
named: `UNSET`. Either way, no caller is the injector: the safe side (A0, the unknown is real).

What reads it: the card's `known` (« injector », glorfindel/caller_who.py) and, through it, the source of a
cycle of the control plane (`agent._cycle_source`): `exercise` only when an injector made the operation. It
only tightens — nothing it reads can make a cycle an exercise that its window alone did not. One exception,
outside the watch: the T0's guard of the measure (analysis/containment.py `by_injector`, T0I1) leaves the
injector's own gestures (`known` « injector », one caller) out of the first sight of the VM; the watch's path
is unchanged.

INJECTORS is the general mechanism: one line per injector, its variable and how a card names it. WSUB1 adds
its engine's line (the Stratus engine's identity); nothing else changes.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field

from eregion_core.never_target import ids

INJECTOR_ENV = "EREGION_INJECTOR_OBJECT_ID"
# One line per injector: the variable naming its identities, then its name and its role, as the card says
# « <name> (<role>, <id>) ».
INJECTORS = ((INJECTOR_ENV, "Orodruin", "injector host"),)
UNSET = "injector_unset"
UNREADABLE = "injector_unreadable"


@dataclass(frozen=True)
class Injectors:
    """The injectors' identities read: each object id (lower case) to its injector's (name, role);
    `refusal`: UNSET, UNREADABLE or "" — when set, `of` names no one."""
    names: dict = field(default_factory=dict)
    refusal: str = ""

    def of(self, oid: str = "", app: str = "") -> tuple[str, str] | None:
        """The (name, role) of the injector whose identity this caller is — by its object id, else its
        application (an id the list may hold, as EREGION_OPERATOR_OBJECT_ID may); None when it is none,
        or when the list is refused."""
        if self.refusal:
            return None
        key = str(oid or "").strip().lower() or str(app or "").strip().lower()
        return self.names.get(key) if key else None


def from_env(env=None) -> Injectors:
    """The injectors' identities from the process's environment (INJECTORS): an entry that is no object id
    refuses them all (UNREADABLE); none named, UNSET."""
    env = os.environ if env is None else env
    names: dict = {}
    for variable, name, role in INJECTORS:
        got, bad = ids(env.get(variable) or "")
        if bad:
            return Injectors(refusal=UNREADABLE)
        names.update(dict.fromkeys(got, (name, role)))
    return Injectors(names=names, refusal="" if names else UNSET)
