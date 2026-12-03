"""What orodruin-kill prints, bounded; its `az`, timed (KIL2, #1560). Beside kill.py, which imports it.

The kill reads what Azure answers — listings, statuses, errors — and prints what it did. Nothing of an
answer is copied into what it prints: its command lines, the lines still in flight, the causes of a step,
what eregion_core.orodruin.kill returns. Each is built from bounded fields: the kill's own words, an exit
code, an Azure error code recognised, an experiment's name validated (else its index in the listing), a
status recognised. A third-party subscription, a tenant, an object id, a principal or a secret value that
an answer carries is never printed.

        what an answer gives                what the kill prints
        az's stderr                         its first words (the kill's own), its exit code, the Azure
                                            error code it names when one of AZURE_CODES — never the text
        an exception of the kill's own      its reason, written in the kill (Unread, Refused, NotALink)
        any other exception                 its type alone (« its text not printed »)
        an experiment's or a target's name  the name when it is a plain name (NAME, no GUID, no long run
                                            of letters and digits), else its index or « a target »
        an execution's status               the status when recognised (STATUSES), else « a state not
                                            recognised »
        a URL read or posted                rebuilt: the bench's path, the name shown, the page's number
        role assignment ids                 their count

Each `az` has a bounded time (AZ_TIMEOUT_S): one that does not answer is stopped — its process group —
and raises AzTimeout, naming its step; the kill goes on to the next ones. A listing is read in at most
MAX_PAGES pages: beyond, it is not read whole.
"""
from __future__ import annotations

import json
import os
import re
import signal
import subprocess
from urllib.parse import parse_qsl, unquote, urlsplit

AZ_TIMEOUT_S = 120      # one `az` of the kill: past it, stopped, its step failed (KIL2)
MAX_PAGES = 20          # the pages of one listing: past them, the listing not read whole (KIL2)

# Azure's error codes the kill names, as az prints them in its stderr (« (AuthorizationFailed) … »).
AZURE_CODES = frozenset({
    "AuthorizationFailed", "LinkedAuthorizationFailed", "AuthenticationFailed", "InvalidAuthenticationToken",
    "ExpiredAuthenticationToken", "Forbidden", "BadRequest", "Conflict", "NotFound", "ResourceNotFound",
    "ResourceGroupNotFound", "SubscriptionNotFound", "RoleAssignmentNotFound", "InvalidResourceType",
    "NoRegisteredProviderFound", "OperationNotAllowed", "TooManyRequests", "Throttled", "InternalServerError",
    "ServiceUnavailable", "GatewayTimeout", "InvalidRequestContent", "InvalidParameter",
})
_CODE = re.compile(r"\(([A-Za-z][A-Za-z0-9]{1,63})\)")
_WORD = re.compile(r"[a-z-]{1,30}")
# A chaos execution's statuses, as the kill says them (lower case → as written).
STATUSES = {s.lower(): s for s in (
    "Running", "Cancelling", "Queued", "PreProcessingQueued", "PostProcessingQueued", "Starting", "Started",
    "Success", "Succeeded", "Completed", "Failed", "Cancelled", "Canceled")}
NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,62}")
_GUID = re.compile(r"[0-9a-f]{8}-?[0-9a-f]{4}-?[0-9a-f]{4}-?[0-9a-f]{4}-?[0-9a-f]{12}", re.IGNORECASE)
_RUN = re.compile(r"[A-Za-z0-9]{24,}")
_EXPERIMENTS = re.compile(r"(?P<head>/subscriptions/[^/]+/resourceGroups/[^/]+/providers/Microsoft\.Chaos"
                          r"/experiments)(?:/(?P<name>[^/]+)(?P<tail>/[A-Za-z]+)?)?", re.IGNORECASE)


class Unread(RuntimeError):
    """A listing not read whole, by a reason written here or in kill.py — never a copy of an answer."""


class Refused(ValueError):
    """An experiment the kill does not call (no id, an id outside the bench), by a fixed reason."""


class AzError(RuntimeError):
    """An `az` that failed, said by bounded fields only: its first words (the kill's own), its exit code, the
    Azure error code its stderr names when it is one of AZURE_CODES — never the stderr itself."""

    def __init__(self, args: list, exit_code, stderr: str = ""):
        self.verb = " ".join(w for w in list(args)[:3] if isinstance(w, str) and _WORD.fullmatch(w))
        self.exit_code = exit_code if isinstance(exit_code, int) else None
        codes = [c for c in _CODE.findall(stderr or "") if c in AZURE_CODES]
        self.azure_code = codes[-1] if codes else None
        super().__init__(self._said())

    def _said(self) -> str:
        return (f"az {self.verb} … exit {self.exit_code}: "
                f"{f'({self.azure_code})' if self.azure_code else 'no Azure error code recognised'}")


class AzTimeout(AzError):
    """An `az` that did not answer within its time: stopped, its step failed."""

    def __init__(self, args: list, seconds: float):
        self.seconds = seconds
        super().__init__(args, None)

    def _said(self) -> str:
        return f"az {self.verb} … no answer within {self.seconds:g} s: stopped"


def _stop(p: subprocess.Popen) -> None:
    """The `az` and what it started, stopped (its own process group)."""
    try:
        os.killpg(p.pid, signal.SIGKILL)
    except (AttributeError, OSError):
        p.kill()
    try:
        p.communicate(timeout=5)
    except subprocess.TimeoutExpired:
        pass


def az(args: list[str]) -> str:
    """`az` run once, within AZ_TIMEOUT_S: its stdout, or AzError (AzTimeout when it does not answer)."""
    p = subprocess.Popen(["az", *args], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                         start_new_session=True)
    try:
        out, err = p.communicate(timeout=AZ_TIMEOUT_S)
    except subprocess.TimeoutExpired:
        _stop(p)
        raise AzTimeout(args, AZ_TIMEOUT_S) from None
    except BaseException:       # the operator's ^C: the `az` never left running behind the kill
        _stop(p)
        raise
    if p.returncode:
        raise AzError(args, p.returncode, err)
    return out


def cause(e: BaseException) -> str:
    """Why, in one line, from bounded fields: an `az` by AzError's fields, a reason of the kill's own as
    written, anything else by its type alone."""
    from eregion_core.next_link import NotALink
    if isinstance(e, AzError):
        return str(e)
    if isinstance(e, (Unread, Refused, NotALink)):
        return f"{type(e).__name__}: {e}"
    if isinstance(e, json.JSONDecodeError):
        return "an answer that is not JSON"
    return f"{type(e).__name__} (its text not printed)"


def shown(name, instead: str) -> str:
    """``name`` when it is a plain name — NAME, no GUID in it, no run of 24 letters and digits — else
    ``instead``: what a listing names is printed only when it cannot carry an id or a secret."""
    if isinstance(name, str) and NAME.fullmatch(name) and not _GUID.search(name) and not _RUN.search(name):
        return name
    return instead


def status(execution) -> str | None:
    """An execution's status, a text not empty — None when the execution has none to read (not an object,
    no ``properties`` object, a status absent, empty, or not a text): the executions then not read whole."""
    props = execution.get("properties") if isinstance(execution, dict) else None
    value = props.get("status") if isinstance(props, dict) else None
    return value.strip() if isinstance(value, str) and value.strip() else None


def status_shown(value) -> str:
    return STATUSES.get(value.lower(), "in a state not recognised") if isinstance(value, str) \
        else "in a state not recognised"


def page_key(url: str) -> tuple:
    """A page's HTTP destination, normalised: its host and path in lower case and unquoted, its query's
    names unquoted in lower case and sorted, the api-version in lower case, any other value as given (an
    opaque token keeps its case). Two links to one page have one key."""
    parts = urlsplit(url)
    query = []
    for k, v in parse_qsl(parts.query, keep_blank_values=True):
        k = k.lower()
        query.append((k, v.lower() if k == "api-version" else v))
    return parts.netloc.lower(), unquote(parts.path).lower().rstrip("/"), tuple(sorted(query))


def url_shown(url: str, arm: str) -> str:
    """A URL of the bench's experiments as printed: its path rebuilt, the experiment's name shown (else
    « <experiment> »), no query — never a token or an id an answer gave. Any other URL: « <url> »."""
    m = _EXPERIMENTS.fullmatch(urlsplit(url).path) if url.startswith(arm + "/") else None
    if m is None:
        return "<url>"
    name = f"/{shown(m['name'], '<experiment>')}{m['tail'] or ''}" if m["name"] else ""
    return f"{arm}{m['head']}{name}"


def trace(args: list[str], dry_run: bool, arm: str, page: int = 0) -> str:
    """A command line as printed: a URL rebuilt (url_shown) with its page's number, role assignment ids by
    their count; the rest is the kill's own (its words, the operator's arguments)."""
    out = []
    for i, a in enumerate(args):
        if a == "--ids":
            out += ["--ids", f"<{len(args) - i - 1} id(s)>"]
            break
        out.append(url_shown(a, arm) if i and args[i - 1] == "--url" else a)
    line = ("[dry-run] az " if dry_run else "az ") + " ".join(out)
    return line + (f" (page {page})" if page > 1 else "")
