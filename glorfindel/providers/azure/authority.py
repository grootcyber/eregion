"""The authority Eregion's own principals ask their tokens from (CERT2, #1531; IR1cg's reader first,
docs/design/reponse-identite.md §9.15, §9.16).

What azure-identity (1.26, `MsalCredential`) and MSAL (1.39) still read of the environment, whatever the code
gives them:
  - the authority, from `AZURE_AUTHORITY_HOST` when none is given — so every credential of ours is built
    with `authority=AUTHORITY`, the public cloud's, the one `graph.microsoft.com` and ARM trust: the
    environment cannot send the request of the metadata (the discovery) to another cloud. MSAL then posts
    the token's request to the `token_endpoint` those metadata give: they are trusted as TLS to
    `login.microsoftonline.com` delivers them — altered, they take a broken TLS, outside the threat model
    (§9.16); no guard in the transport;
  - a regional token service, twice: azure-identity reads `AZURE_REGIONAL_AUTHORITY_NAME` when the credential
    is built and hands it to MSAL as `azure_region` (None when absent); MSAL, given None, reads
    `MSAL_FORCE_REGION` itself at the first token, and asks `<region>.login.microsoft.com`. Neither has an
    argument of azure-identity to override it.

Two locks, then:
  - **refused by their presence** (`regional_refusal`): either variable present — in the process, or in the
    environment given —, an empty value too (MSAL refuses `''` only at the first token, as « Invalid
    azure_region »), no credential is built and no token asked for: a refusal that names the variable,
    never its value;
  - **the region turned off on every credential built** (`central_only`): `azure_region=False`, MSAL's own
    « the user opts out of ESTS-R », which skips `MSAL_FORCE_REGION` and any detection. azure-identity 1.26
    does not expose it: its `_regional_authority`, what it hands MSAL at the first token, is set to False
    right after the credential is built — a variable set later (after the guard, after the build) changes
    nothing. Should a version of azure-identity no longer hold it, the credential is refused, never
    published (tests/unit/test_token_region.py asks for the first token, the SDK's own classes, in memory).

Who builds with it: the test tenant's reader (`dir_reader.py`), the restore executor (`connector.
explicit_credential`, its certificate alone — CERT3, #1557: no client secret any more) and the identity executor
(`identity_contract.executor_credential`). No SDK imported here: the names, the refusal, the switch.
"""
from __future__ import annotations

import os

AUTHORITY = "login.microsoftonline.com"     # the public cloud's, graph.microsoft.com's (AzureAuthorityHosts)
REGIONAL_ENV = "AZURE_REGIONAL_AUTHORITY_NAME"  # read by azure-identity when the credential is built
FORCE_ENV = "MSAL_FORCE_REGION"                 # read by MSAL itself, at the first token
REGIONAL_ENVS = (REGIONAL_ENV, FORCE_ENV)       # refused, never followed


class RegionalRefused(ValueError):
    """No credential, no token: a regional token service named, or the region cannot be turned off. `why`
    is the reason alone, the same the restore executor says when it refuses to start."""

    def __init__(self, whose: str, why: str):
        self.why = why
        super().__init__(f"{whose} refused: {why}")


def regional_names(env=None) -> list[str]:
    """The regional settings present: in `os.environ`, the one the SDK reads, or in `env` when one is given
    (the executor's own mapping). Present means present — an empty value too."""
    return [name for name in REGIONAL_ENVS if name in os.environ or (env is not None and name in env)]


def regional(env=None) -> bool:
    return bool(regional_names(env))


def regional_refusal(env=None) -> str:
    """Why no token may be asked for here — "" when it may. The variable named, its value never."""
    names = regional_names(env)
    if not names:
        return ""
    return (f"{' and '.join(names)} {'is' if len(names) == 1 else 'are'} set (an empty value counts): the SDK "
            "would ask a regional token service for the token, or fail on it — unset "
            f"{'it' if len(names) == 1 else 'them'} in this container")


def refuse_regional(whose: str, env=None) -> None:
    """Raises RegionalRefused, why said, when a regional token service is named: before any credential is built."""
    why = regional_refusal(env)
    if why:
        raise RegionalRefused(whose, why)


def central_only(credential, whose: str = "the credential"):
    """The region turned off on a credential azure-identity has just built, before its first token: what it
    hands MSAL as `azure_region` set to False. Refused (the credential closed) when the SDK no longer holds
    it, or has already built an MSAL application — the ordinary one or CAE's, each cached with the region it
    was built with (both caches must be there, and empty): never a silent success."""
    if (not hasattr(credential, "_regional_authority") or getattr(credential, "_client_applications", None) != {}
            or getattr(credential, "_cae_client_applications", None) != {}):
        close = getattr(credential, "close", None)
        if callable(close):
            close()
        raise RegionalRefused(whose, "azure-identity no longer holds what it hands MSAL as azure_region: the "
                                     "regional token service cannot be turned off — no token asked for")
    credential._regional_authority = False
    return credential
