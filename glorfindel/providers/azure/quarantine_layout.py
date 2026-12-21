"""QPR1 (#2153): the layout of our quarantine NSG — every priority of its rules, in Azure's range.

Measured on the bench on 21/12/2026 (step P): Azure refuses a rule at priority 90, « Allowed range 100-4096 »
(SecurityRuleInvalidPriority). The forensic allow sat at 90 and the denies ISO10b withholds at 70-89: with
`isolation.forensic_sources` and `forensic_ports` set, a new quarantine NSG was refused whole (its rules are written
with it), an existing one took its denies and refused the forensic rule — the isolation by quarantine failed. The
layout of the maintainer's decision (21/12), every priority from a constant below:

    inbound   100-119   the denies one isolation withholds (ISO10b), the first free going down from 119
              120       the forensic allow (`isolation.forensic_sources`, on `forensic_ports`)
              130       deny everything
    outbound  100       deny everything
              110, 111  deny Azure's DNS, IMDS (a deny-all does not filter them)

A quarantine NSG put before QPR1 (the layout of `LEGACY_IN_PRIORITY`: deny-all in at 100, no forensic rule — Azure
always refused it) reads intact: its deny comes before everything, the forensic sources cut there. Its next application
(`_ensure_quarantine_nsg`) rewrites it in place, by the same names. ISO10b's priorities: `WITHHELD_PRIORITIES`
(`forensic_withhold.py`), from the forensic allow's.
"""
from __future__ import annotations

import logging

from glorfindel.providers.azure.sdk import _enum_text

QUARANTINE_RULE_IN = "glorfindel-quarantine-deny-in"
QUARANTINE_RULE_OUT = "glorfindel-quarantine-deny-out"
QUARANTINE_FORENSIC_RULE = "glorfindel-quarantine-forensic-in"
QUARANTINE_IN_PRIORITY = 130             # deny everything in: after the forensic allow
QUARANTINE_FORENSIC_PRIORITY = 120       # a source withheld from one isolation is denied before it (ISO10b)
QUARANTINE_OUT_PRIORITY = 100            # deny everything out
# NSGs don't filter the platform addresses (168.63.129.16 DNS, 169.254.169.254 IMDS)
# unless a rule names their service tags: an "isolated" VM still resolved names through
# Azure DNS (a tunnel) and fetched managed-identity tokens from IMDS (measured on the
# bench, 2026-10-07). The VM agent (Run Command, used to cut sessions) talks to the
# WireServer, which these tags don't cover.
QUARANTINE_PLATFORM_RULES = (
    ("glorfindel-quarantine-deny-dns", 110, "AzurePlatformDNS"),
    ("glorfindel-quarantine-deny-imds", 111, "AzurePlatformIMDS"),
)
LEGACY_IN_PRIORITY = 100                 # the inbound deny-all before QPR1: read intact, rewritten at 130

# Our last deny in each direction: an allow at it or before it is evaluated before our deny-all.
LAST_DENY = {"inbound": QUARANTINE_IN_PRIORITY,
             "outbound": max([QUARANTINE_OUT_PRIORITY] + [p for _, p, _ in QUARANTINE_PLATFORM_RULES])}

LEGACY_NOTE = ("laid out before QPR1 (deny-all in at 100, no forensic access): intact, the forensic sources cut "
               "there; rewritten in place at its next application")
_LEGACY_SAID: set[str] = set()


def _opens_quarantine(rule) -> bool:
    """A rule in our quarantine NSG that could let traffic through: an allow evaluated
    before our last deny OF ITS DIRECTION — inbound the deny-all (130), outbound the
    deny of IMDS (111). A deny, or an allow after them, changes nothing. A priority that
    does not read opens; so does a direction that does not read, judged by the later of
    the two."""
    prio = getattr(rule, "priority", None)
    last = LAST_DENY.get(_enum_text(getattr(rule, "direction", "")), max(LAST_DENY.values()))
    return (_enum_text(getattr(rule, "access", "")) == "allow"
            and (not isinstance(prio, int) or prio <= last))


def legacy_said(nsg_name: str) -> None:
    """A quarantine NSG read in the layout before QPR1: said once per NSG in the log, a note — never an alert."""
    if (low := (nsg_name or "").lower()) not in _LEGACY_SAID:
        _LEGACY_SAID.add(low)
        logging.getLogger(__name__).info("quarantine NSG %s %s", nsg_name, LEGACY_NOTE)
