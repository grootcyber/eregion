"""Glorfindel's response actions — the import path everything uses (A1).

The code that lived here (4 394 lines) is split by concern, nothing changed in it:

  glorfindel/response/          the provider-neutral core
    policy.py                   which actions run alone, errors, verdicts
    ids.py                      resource ids
    state_files.py              its files: written atomically, keyed by name and resource id (SEC-H)
    state.py                    local state (~/.glorfindel/isolation, blocks)
    pair_journal.py             Glorfindel's own writes of perimeter pairs (L1W)
    legacy_state.py             an older version's isolation record, kept by a new one (I4E)
    locks.py                    one writer per VM, per quarantine NSG
  glorfindel/providers/         the provider interface (MC0)
    interface.py                CloudConnector, DetectionConnector, declared capabilities
  glorfindel/providers/azure/   the only adapter, and the only place the Azure SDK is imported
    connector.py                AzureConnector, the subscription guard, the VM lock on writes
    nsg.py                      reading security rules by content
    nsg_addresses.py            a rule's address fields: what they may hold, what they hold for sure (ISO4b)
    fallback_reach.py           what the isolation by rules doesn't cover, said (ISO7a)
    turned.py                   our rules turned into an allow, the denies they wait behind (I5Q)
    kept_cut.py                 what a deny on every address kept behind a turned rule cuts, said (ISO22)
    narrow.py                   an orphan rule narrowed to the addresses of the VMs held (U1G)
    network.py                  NICs and NSGs: reads, rule writes, names
    landed.py                   a deny of ours that raised, read: counted when on the NSG (PRB2)
    quarantine.py               the quarantine NSG
    quarantine_layout.py        its rules' priorities, in Azure's range; the layout before, read (QPR1)
    quarantine_origin.py        the original NSG its tag keeps, a bare NIC's looked up (SEC-H)
    quarantine_refusal.py       a quarantine refused: remembered, read again at a put-back, not retried there (ISO36)
    isolation.py, release.py, verify.py      isolation by quarantine or by rules
    release_origin.py           the original NSG a release puts back, the NIC seen from it (INV18)
    older.py                    an older version's isolation undone by its record (I4E)
    gone.py                     a VM gone: its NICs' rules looked for everywhere (I7S, I5R)
    gone_left.py                a VM gone with no state: the rules left for its NICs, taken off, or said (ISO22, ISO22b)
    older_names.py              an earlier version's name: whose it is, on an NSG the NIC carries or not (SEC-H)
    regional_reads.py           our quarantine of the region read by verify and reset as the release (VRS1, VRS2)
    blocks.py, unblock.py       IP blocks
    block_drain.py              a blocked address's sessions cut, when it was seen to log in (ISO6b)
    block_pair.py               a block's pair read by content, what is left of it passed (ISO4b)
    perimeter.py                a perimeter block merged with a VM block (RB1)
    perimeter_list.py           a subnet's perimeter as one list per NSG, behind the switch (BLK2b3)
    backup.py, restore.py       restore points
    restore_rights.py           a restore's rights read first, Azure's refusals said whole (RST1)
    restore_jobs.py             the vault's running restore read first, and what to do by hand (FS1g)
    probation_ports.py          the probation's ports rule planned by content (LEV4)
    probation_rule.py           the probation's ports rule placed, read back, taken off (LEV4)
    sweep.py, readers.py        reset and orphans; rights, inventory, audit reads
    public_ips.py               each NIC's public IP address, read for the audit (IPS1a)
    reset_bare.py               the reset's bare NICs, their original put back
    sdk.py                      SDK warm-up, error and enum helpers
    capabilities.py             what the adapter declares (read by the readiness check)
    monitor.py                  Log Analytics as a detection source (glorfindel.detectors)

`from glorfindel.actions import X` keeps working for every name that lived here: the CLI,
the War Room, the agent and the tests import from this path.

One namespace, as before the split. A name set here — a test's monkeypatch of
`_ISOLATION_STATE_DIR`, `_vm_lock`, `_save_block_state`… — is set in every module that
binds it, so the patch reaches all the code that reads it, as it did when that code was
one file. A name is read from the first module that binds it (they all bind the same
object, `tests/unit/test_provider_boundary.py`), live: a value a module changes itself
(`_warmed_up`) reads as changed.
"""
from __future__ import annotations

import importlib as _importlib
import sys as _sys
import types as _types

_MODULES = tuple(_importlib.import_module(name) for name in (
    "glorfindel.response.policy",
    "glorfindel.response.ids",
    "glorfindel.response.state_files",
    "glorfindel.response.state",
    "glorfindel.response.pair_journal",
    "glorfindel.response.block_intent",
    "glorfindel.response.unread",
    "glorfindel.response.legacy_state",
    "glorfindel.response.locks",
    "glorfindel.providers.interface",
    "glorfindel.providers.azure.sdk",
    "glorfindel.providers.azure.capabilities",
    "glorfindel.providers.azure.nsg_addresses",
    "glorfindel.providers.azure.nsg",
    "glorfindel.providers.azure.block_names",
    "glorfindel.providers.azure.grouped_names",
    "glorfindel.providers.azure.nsg_lock",
    "glorfindel.providers.azure.fallback_reach",
    "glorfindel.providers.azure.public_ips",
    "glorfindel.providers.azure.kept_cut",
    "glorfindel.providers.azure.turned",
    "glorfindel.providers.azure.narrow",
    "glorfindel.providers.azure.quarantine_origin",
    "glorfindel.providers.azure.quarantine_refusal",
    "glorfindel.providers.azure.quarantine_layout",
    "glorfindel.providers.azure.quarantine",
    "glorfindel.providers.azure.network",
    "glorfindel.providers.azure.landed",
    "glorfindel.providers.azure.run_command",
    "glorfindel.providers.azure.noted",
    "glorfindel.providers.azure.forensic_withhold",
    "glorfindel.providers.azure.isolation",
    "glorfindel.providers.azure.gone_left",
    "glorfindel.providers.azure.release",
    "glorfindel.providers.azure.release_origin",
    "glorfindel.providers.azure.older_names",
    "glorfindel.providers.azure.regional_reads",
    "glorfindel.providers.azure.gone",
    "glorfindel.providers.azure.away",
    "glorfindel.providers.azure.older",
    "glorfindel.providers.azure.verify",
    "glorfindel.providers.azure.block_holders",
    "glorfindel.providers.azure.blocks",
    "glorfindel.providers.azure.block_drain",
    "glorfindel.providers.azure.gone_by_nsg",
    "glorfindel.providers.azure.block_pair",
    "glorfindel.providers.azure.verify_block",
    "glorfindel.providers.azure.unblock",
    "glorfindel.providers.azure.unblock_away",
    "glorfindel.providers.azure.grouped_lift",
    "glorfindel.providers.azure.grouped_block",
    "glorfindel.providers.azure.grouped_guards",
    "glorfindel.providers.azure.grouped_limits",
    "glorfindel.providers.azure.grouped_cover",
    "glorfindel.providers.azure.grouped_migrate",
    "glorfindel.providers.azure.perimeter",
    "glorfindel.providers.azure.perimeter_list",
    "glorfindel.providers.azure.restore_rights",
    "glorfindel.providers.azure.restore_jobs",
    "glorfindel.providers.azure.backup",
    "glorfindel.providers.azure.restore",
    "glorfindel.providers.azure.recovery",
    "glorfindel.providers.azure.door_rules",
    "glorfindel.providers.azure.door",
    "glorfindel.providers.azure.door_rights",
    "glorfindel.providers.azure.dossier_reads",
    "glorfindel.providers.azure.probation_ports",
    "glorfindel.providers.azure.probation_rule",
    "glorfindel.providers.azure.sweep",
    "glorfindel.providers.azure.dormant",
    "glorfindel.providers.azure.reset_bare",
    "glorfindel.providers.azure.readers",
    "glorfindel.providers.azure.power",
    "glorfindel.providers.azure.client_network",
    "glorfindel.providers.azure.connector",
))


def _binders(name: str) -> list:
    return [] if name.startswith("__") else [m for m in _MODULES if name in vars(m)]


def __getattr__(name: str):
    for module in _binders(name):
        return vars(module)[name]
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def __dir__() -> list[str]:
    return sorted({n for m in _MODULES for n in vars(m) if not n.startswith("__")} | set(globals()))


class _OneNamespace(_types.ModuleType):
    """Writes reach every module of the split that binds the name (see the docstring)."""

    def __setattr__(self, name: str, value) -> None:
        binders = _binders(name)
        if not binders:
            super().__setattr__(name, value)
        for module in binders:
            setattr(module, name, value)

    def __delattr__(self, name: str) -> None:
        # No original to put back here: under a conftest patch, « the original » would be
        # the real ~/.glorfindel. mock.patch("glorfindel.actions.X") deletes on exit, so it
        # fails loudly — with the patched value left in every module until the test ends.
        if _binders(name):
            home = _binders(name)[0].__name__
            raise AttributeError(
                f"glorfindel.actions.{name} can't be deleted: this module forwards writes to every "
                f"module that binds it. mock.patch('glorfindel.actions.{name}') deletes on exit — "
                f"use monkeypatch.setattr(glorfindel.actions, '{name}', …), or mock.patch "
                f"'{home}.{name}' (only that module).")
        super().__delattr__(name)


_sys.modules[__name__].__class__ = _OneNamespace
