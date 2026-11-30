"""The signal contract: what an injector writes in ``runs/<run_id>_signals.jsonl`` and
Glorfindel's watch reads (``attack_started``, ``detection_missed``…).

It lived in ``annatar/signals/schema.py`` until D1: Glorfindel imported it from Annatar, so
Glorfindel — the product, always present — could not run without Annatar's package. A
contract both sides read belongs to the shared core (``tests/unit/test_components.py``).
"""
from __future__ import annotations

from dataclasses import dataclass, field

# The number of the signal contract (CTR2, #1350; docs/design/contrats-publics.md, §3.2): what the
# watch admits of a line of the runs/ channel — the envelope below and glorfindel/signal_origin.py's
# events, fields, forms and bounds. MAJOR.MINOR, its own, never Eregion's version. Frozen at the
# release 1.0.0 (Q12): until then the fingerprint table (tests/contracts/signaux/) is rewritten,
# the number stays 1.0. CTR3 (#1360): Annatar writes its major in every line (SIGNAL_FORMAT_FIELD, the
# major only: Q2.1); the watch reads a line without it as 1 — a line of an Annatar from before CTR3,
# of exactly the shape frozen — and refuses, says and counts a major it does not read
# (glorfindel/signal_origin.py, `format_refusal`). Gothmog's lines are out of the contract and carry
# no number (Q6.1).
SIGNAL_FORMAT = (1, 0)
SIGNAL_FORMAT_FIELD = "signal_format"

_TTP_SEVERITY: dict[str, str] = {
    "T1486": "critical",    # Data Encrypted for Impact (ransomware)
    "T1041": "high",        # Exfiltration Over C2 Channel
    "T1110": "high",        # Brute Force
    "T1110.001": "high",    # Brute Force: Password Guessing
    "T1548": "critical",    # Abuse Elevation Control Mechanism
    "T1548.003": "critical", # Sudo and Sudo Caching
    "T1537": "high",        # Transfer Data to Cloud Account
    "T1055": "medium",      # Process Injection
    "T1078": "high",        # Valid Accounts
    "T1190": "critical",    # Exploit Public-Facing Application
}


def severity_for_ttp(ttp: str) -> str:
    return _TTP_SEVERITY.get(ttp, "medium")


@dataclass
class Signal:
    signal_id: str
    timestamp: str
    provider: str
    resource_id: str
    resource_type: str
    ttp: str
    severity: str
    event: str
    raw_signal: dict = field(default_factory=dict)
    context: dict = field(default_factory=dict)
