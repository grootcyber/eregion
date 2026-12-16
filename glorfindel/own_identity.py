"""Who Glorfindel is on Azure, as its configuration says: AZURE_CLIENT_ID, GLORFINDEL_OWN_CALLERS — lower case.

The one reading of the configured ids, for the dossier (`dossier_platform.own_ids`, which adds its token's ids
the provider's reading of the activity log gives, DOS10) and for the card's `who` (`caller_who.known`, WHO1). A
neutral module: it imports no module of the dossier, so a reader of the card never imports the dossier
(tests/unit/test_dossier.py, `test_no_gate_imports_the_dossier`). The door reads the same variables apart, at the
provider's boundary (`providers/azure/door.py`, `_OWN_ENV`).
"""
from __future__ import annotations

import os

OWN_ENV = ("AZURE_CLIENT_ID", "GLORFINDEL_OWN_CALLERS")


def configured_ids() -> frozenset[str]:
    """Glorfindel's ids its configuration names (each variable a list, comma separated), lower case."""
    out: set[str] = set()
    for name in OWN_ENV:
        out |= {p.strip().lower() for p in (os.environ.get(name) or "").split(",") if p.strip()}
    return frozenset(out)
