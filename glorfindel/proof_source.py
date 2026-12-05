"""SEC-A3b (#1391): the interface of a proof source — what the core of the corroboration asks of a source
that a local user of a VM cannot write (docs/design/corroboration.md, §3.11, the contract).

Two sources will fill it, each in a lot of its own, without touching the core (`glorfindel/corroboration.py`):
the blobs of the VNet flow logs (`flow_blobs`, SEC-A3f: a connection of an address to port 22 of the VM) and
the audit channel (`audit`, SEC-A3e: a sudo, an account created, a login). This lot ships none: a source
declared in `glorfindel-config.yaml` whose reader this version does not hold says `unknown` (a card).

The contract, in five rules:

1. **A reader is a module** named in `READER_MODULES`; it exposes `source(declaration) -> ProofSource`.
   `declaration` is the source's table of `glorfindel-config.yaml`, already read strictly (`KIND_KEYS`).
   A module missing, or `source` raising: the source is unreadable, each line it covers `unknown`.
2. **One read per VM and per source, for every line of a pass**: `judge(resource_id, claims, context)`
   receives every claim of that VM this source `covers`, and returns one `Finding` per claim, in their
   order. The core caps the reads per rule and per pass (`corroboration.READS_PER_PASS`); beyond: `unknown`.
3. **The source never says what it proves.** A claim carries the VM of the registry (never the one the line
   writes) and the address read in the line; the core binds the verdict to them, whatever the finding says.
   The source only says whether it found the proof for *that* claim.
4. **A finding is bounded**: its status in `FINDING_STATUSES` (anything else: `unknown`), its `why` cut to
   `WHY_MAX` characters, its `evidence` numbers and instants only (`corroboration.bounded_evidence`) — and
   `facts`, the B3a facts it proves, from the closed list `FACTS` of its kind (any other is dropped).
5. **Everything fails closed**: an exception, a reply of another length, a status unknown, a source cut at
   its bound or silent — `unknown`; a live source that shows nothing — `uncorroborated`. Never a
   `corroborated` the core did not read from a finding of the source for that very claim.
"""
from __future__ import annotations

import importlib
from dataclasses import dataclass, field
from datetime import datetime
from types import MappingProxyType
from typing import Callable, Mapping, Protocol, Sequence, runtime_checkable

# The kinds a declaration may name (§3.3, `source`), and the family of claims each one proves when its
# reader is present: an address that spoke to the VM (`address`), a fact of the VM itself (`vm`).
KINDS = ("flow_blobs", "audit")
FAMILIES = {"flow_blobs": frozenset({"address"}), "audit": frozenset({"address", "vm"})}
# The keys each kind's declaration may hold, beside `kind` and `wait_s` (read strictly, A3). A reader lot
# adds its own here, with its tests. The account of the flows by its resource id, never by its name
# (§5.4: a storage account's name is global, and the bench's is public). SEC-A3f: the thresholds of the proof
# by connection (CR13, the mean size of a packet each way) and the test of life (CR6), optional. SEC-A3e: an
# image whose sudo writes no USER_CMD, declared (measured per image, CR8; never decided record by record, §3.9).
KIND_KEYS: dict[str, tuple[str, ...]] = {
    "flow_blobs": ("storage_account_id", "vm_mean_bytes", "peer_mean_bytes", "silent_s"),
    "audit": ("table", "sudo_without_user_cmd")}
COMMON_KEYS = ("kind", "wait_s")
# Where each kind's reader lives (rule 1). Absent in this version: `unknown`, a card.
READER_MODULES = {"flow_blobs": "glorfindel.providers.azure.flow_blobs", "audit": "glorfindel.audit_source"}

FINDING_STATUSES = ("corroborated", "uncorroborated", "pending", "unknown")
# B3a's facts (`agent.LOGIN_AFTER_BRUTE_FORCE`, `agent.ROOT_ELEVATION`): a finding names those it proves in
# `evidence["facts"]` — only a kind of `FACTS` may name them (the audit: `USER_LOGIN res=success`, the sudo;
# never the flows, which prove that an address spoke to port 22, never a login nor root).
B3A_FACTS = frozenset({"login_after_brute_force", "root_elevation"})
FACTS: dict[str, frozenset] = {"audit": B3A_FACTS}
WHY_MAX = 300


@dataclass(frozen=True)
class Declaration:
    """One source of `glorfindel-config.yaml`'s `corroboration.sources`, read strictly."""

    kind: str
    wait_s: float = 0.0
    params: Mapping[str, str] = field(default_factory=lambda: MappingProxyType({}))


@dataclass(frozen=True)
class Claim:
    """What a line asks a source to prove. `resource_id`: the VM of the registry the line was routed to;
    `ip`: the address read in the line (`detected_data` or `first_result_row`, never `context`), canonical,
    or "" for a fact of the VM; `window`: the pass's (start, end), UTC; `row`: the line, read-only."""

    resource_id: str
    ip: str
    rule: str
    ttp: str
    window: tuple[datetime, datetime]
    row: Mapping = field(default_factory=lambda: MappingProxyType({}))

    @property
    def family(self) -> str:
        return "address" if self.ip else "vm"


@dataclass(frozen=True)
class Finding:
    """What a source says of one claim. `until`: for `pending`, the instant the proof may still arrive
    (ISO, UTC) — read by the wait (SEC-A3c)."""

    status: str
    why: str = ""
    evidence: Mapping | None = None
    until: str = ""


@dataclass(frozen=True)
class Context:
    """What the core hands a source for one read: the moment, and the rule's query runner (the detector's
    `run_query`, for a source read in Log Analytics — the audit's)."""

    now: datetime
    run_query: Callable | None = None


@runtime_checkable
class ProofSource(Protocol):
    kind: str

    def covers(self, claim: Claim) -> bool:
        """Does this source judge this claim (its family, its technique)?"""

    def judge(self, resource_id: str, claims: Sequence[Claim], context: Context) -> Sequence[Finding]:
        """One read for this VM: one finding per claim, in their order (rule 2)."""


def load(declaration: Declaration) -> ProofSource | None:
    """The reader of a declared source, or None when this version does not hold it (rule 1). Raises what
    the reader's `source` raises: the core says it, `unknown`."""
    module = READER_MODULES.get(declaration.kind)
    if not module:
        return None
    try:
        mod = importlib.import_module(module)
    except ModuleNotFoundError as exc:
        if exc.name and module.startswith(exc.name):
            return None
        raise
    return mod.source(declaration)
