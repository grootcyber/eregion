"""The authority Eregion's own principals ask their tokens from (CERT2, #1531; IR1cg's reader first,
docs/design/reponse-identite.md §9.15, §9.16).

What azure-identity (1.26, `MsalCredential`) still reads of the environment, whatever the code gives it:
  - the authority, from `AZURE_AUTHORITY_HOST` when none is given — so every credential of ours is built
    with `authority=AUTHORITY`, the public cloud's, the one `graph.microsoft.com` and ARM trust: the
    environment cannot send the token's request to another cloud;
  - a regional token service, from `AZURE_REGIONAL_AUTHORITY_NAME`, read in `os.environ` when the credential
    is built, with no argument to override it — set, no credential is built and no token asked for: a
    refusal, said (`regional_refusal`), never a token from a service nobody chose.

Who builds with it: the test tenant's reader (`dir_reader.py`), the restore executor (`connector.
explicit_credential`, its certificate and its secret alike) and the identity executor (`identity_contract.
executor_credential`). No SDK here: the names, and the refusal.
"""
from __future__ import annotations

import os

AUTHORITY = "login.microsoftonline.com"     # the public cloud's, graph.microsoft.com's (AzureAuthorityHosts)
REGIONAL_ENV = "AZURE_REGIONAL_AUTHORITY_NAME"  # read by azure-identity itself: refused, never followed


def regional(env=None) -> bool:
    """A regional token service named: in `os.environ`, the one the SDK reads, or in `env` when one is given
    (the executor's own mapping). Set means any value the SDK would follow (it takes any non-empty one)."""
    return bool(os.environ.get(REGIONAL_ENV) or (env is not None and env.get(REGIONAL_ENV)))


def regional_refusal(env=None) -> str:
    """Why no token may be asked for here — "" when it may. The value is never said."""
    if not regional(env):
        return ""
    return (f"{REGIONAL_ENV} is set: azure-identity would ask a regional token service for its token, and no "
            "argument overrides it — unset it in this container")


def refuse_regional(whose: str, env=None) -> None:
    """Raises ValueError, why said, when a regional token service is named: before any credential is built."""
    why = regional_refusal(env)
    if why:
        raise ValueError(f"{whose} refused: {why}")
