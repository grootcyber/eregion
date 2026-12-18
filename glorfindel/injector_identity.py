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

What reads it: the card's `known` (« injector », glorfindel/caller_who.py) — and, from that same reading, its
`injector` (WHO5: the name of the line, « Orodruin » or « Stratus engine », display only) — and, through it,
the source of a cycle of the control plane (`agent._cycle_source`): `exercise` only when an injector made the
operation. It
only tightens — nothing it reads can make a cycle an exercise that its window alone did not. One exception,
outside the watch: the T0's guard of the measure (analysis/containment.py `by_injector`, T0I1) leaves the
injector's own gestures (`known` « injector », one caller) out of the first sight of the VM; the watch's path
is unchanged.

INJECTORS is the general mechanism: one line per injector, its variables and how a card names it. WSUB1
(#2052) adds its engine's line, the Stratus engine's principal (its window names the dedicated subscription,
glorfindel/engine_exercise.py):

    EREGION_STRATUS_OBJECT_ID     the engine's service principal, its   « Stratus engine (dedicated-subscription
                                  object id                               injector, <id>) »
    EREGION_STRATUS_CLIENT_ID     its application (client) id — the
                                  name orodruin.env gives it

N7, the engine's caller is not measured (ID1, #281): the row may carry its object id, its application id, or
both — both are held, each from the watch's configuration, and read as every line is (`of`: the object id
first, the application only when the row names no object id). A user's token through the engine's application
names the user, never the engine — when the row carries the caller's object id. The limit (WSUB1b, #2056): if
a row carries only the appid (a client's rule that projects `CallerAppId` alone, neither `CallerObjectId` nor
`Claims`), any identity of the application, a delegated token included, passes for the engine; the shipped
rules project `Claims`, so the case does not arise with them. The fallback by appid is to be withdrawn after
the measure ID1 (#281) if the engine's rows carry its object id.

Each line is read on its own (WSUB1): an entry that is no object id refuses its line (its UNREADABLE), none
named its UNSET — never another line's: Orodruin's line is read as before whatever the engine's says.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field

from eregion_core.never_target import ids

INJECTOR_ENV = "EREGION_INJECTOR_OBJECT_ID"
ENGINE_OBJECT_ENV = "EREGION_STRATUS_OBJECT_ID"
ENGINE_CLIENT_ENV = "EREGION_STRATUS_CLIENT_ID"      # eregion_core/orodruin.py STRATUS_CLIENT_ID_ENV
ORODRUIN = "Orodruin"
ENGINE = "Stratus engine"
UNSET = "injector_unset"
UNREADABLE = "injector_unreadable"
ENGINE_UNSET = "engine_unset"
ENGINE_UNREADABLE = "engine_unreadable"
# One line per injector: the variables naming its identities, its name and its role, as the card says
# « <name> (<role>, <id>) », and its refusals (none named, an entry that is no object id).
INJECTORS = (
    ((INJECTOR_ENV,), ORODRUIN, "injector host", UNSET, UNREADABLE),
    ((ENGINE_OBJECT_ENV, ENGINE_CLIENT_ENV), ENGINE, "dedicated-subscription injector", ENGINE_UNSET,
     ENGINE_UNREADABLE),
)


@dataclass(frozen=True)
class Injectors:
    """The injectors' identities read: each id (lower case) to its injector's (name, role) — a refused line
    names none; `refusals`: each injector's name to its refusal ("" when its line is read)."""
    names: dict = field(default_factory=dict)
    refusals: dict = field(default_factory=dict)

    def of(self, oid: str = "", app: str = "") -> tuple[str, str] | None:
        """The (name, role) of the injector whose identity this caller is — by its object id, else its
        application (an id the list may hold, as EREGION_OPERATOR_OBJECT_ID may); None when it is none."""
        key = str(oid or "").strip().lower() or str(app or "").strip().lower()
        return self.names.get(key) if key else None

    def refusal_of(self, name: str = ORODRUIN) -> str:
        """Why the injector `name`'s line names no one — "" when it is read; an injector of no line: unset."""
        return self.refusals.get(name, UNSET)


def from_env(env=None) -> Injectors:
    """The injectors' identities from the process's environment (INJECTORS), each line on its own: an entry
    that is no object id refuses its line; none named, its unset."""
    env = os.environ if env is None else env
    names: dict = {}
    refusals: dict = {}
    for variables, name, role, unset, unreadable in INJECTORS:
        got: set = set()
        refused = False
        for variable in variables:
            ok, bad = ids(env.get(variable) or "")
            got |= ok
            refused = refused or bool(bad)
        refusals[name] = unreadable if refused else "" if got else unset
        if not refusals[name]:
            # An id two lines name is no one's: never the one that makes an exercise of the other's window.
            for i in got:
                names[i] = None if i in names else (name, role)
    return Injectors(names={i: v for i, v in names.items() if v}, refusals=refusals)
