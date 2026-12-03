"""What orodruin-kill prints, bounded; its `az`, timed (KIL2, #1560). Beside kill.py, which imports it.

The kill reads what Azure answers — listings, statuses, errors — and prints what it did. Nothing of an
answer is copied into what it prints: its command lines, the lines still in flight, the causes of a step,
what eregion_core.orodruin.kill returns. Each is built from bounded fields: the kill's own words, an exit
code, an Azure error code recognised, an experiment's name validated (else its index in the listing), a
status recognised. A third-party subscription, a tenant, an object id, a principal or a secret value that
an answer carries is never printed.

        what an answer gives                what the kill prints
        az's stderr                         its first words (the kill's own), its exit code, the Azure
                                            error code it names when one of AZURE_CODES (« (Code) » of a
                                            typed command, the outer JSON « "code" » of `az rest`) —
                                            failing one, `az rest`'s HTTP reason when one of
                                            HTTP_REASONS — never the text
        an exception of the kill's own      its reason, written in the kill (Unread, Refused, NotALink)
        any other exception                 its type alone (« its text not printed »)
        an experiment's or a target's name  the name when it is a plain name (NAME, no GUID, no long run
                                            of letters and digits), else its index or « a target »
        an execution's status               the status when recognised (STATUSES), else « a state not
                                            recognised »
        a URL read or posted                rebuilt: the bench's path, the name shown, the page's number
        role assignment ids                 their count, the arguments after them kept; an id not of
                                            the ARM form (ASSIGNMENT_ID) never passed: its rank
        a window's fields (the channel)     its run_id, injector, targets as names (shown), its experiment
                                            as a short printable text (text_shown), else a placeholder

Each `az` the kill runs through `az()` has a bounded time (AZ_TIMEOUT_S): one that does not answer is
stopped — its process group — and raises AzTimeout, naming its step; the kill goes on to the next ones.
The `az` AzureCliCredential runs to read the channel has its own timeout, outside this. A ^C stops the
running `az` and its group, then the kill itself: the remaining steps do not run (relaunch the kill).
A listing is read in at most MAX_PAGES pages: beyond, it is not read whole. A line whose write raises
(stdout closed) never holds the next `az` (quiet); a stdout that blocks (a full pipe) is not covered.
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
# The first line az writes for its error (KIL2 r1, r2): its form decides what is read in it, never its text.
#   `az rest`       « ERROR: Not Found({"error":{"code":"ResourceNotFound",…}}) »: the HTTP reason, then the
#                   body — its outer « "code" », decoded as JSON, never one written in its message;
#   a typed command « ERROR: (ResourceNotFound) The Resource … »: the code of its prefix.
_ERROR_LINE = re.compile(r"^ERROR: ", re.MULTILINE)
_REST_HEAD = re.compile(r"([A-Za-z ]{2,40})\(")
_TYPED_HEAD = re.compile(r"\(([A-Za-z][A-Za-z0-9]{1,63})\)")
HTTP_REASONS = frozenset({
    "Bad Request", "Unauthorized", "Forbidden", "Not Found", "Conflict", "Precondition Failed", "Too Many Requests",
    "Internal Server Error", "Bad Gateway", "Service Unavailable", "Gateway Timeout"})
# What says « not there » (a Logic App of the drill gone): a 404 of `az rest`, or a typed command's prefix code.
NOT_FOUND_CODES = frozenset({"ResourceNotFound"})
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
        self.azure_code, self.http_reason, self.head_code = az_fields(stderr)
        super().__init__(self._said())

    def _said(self) -> str:
        if self.azure_code:
            return f"az {self.verb} … exit {self.exit_code}: ({self.azure_code})"
        http = f"HTTP {self.http_reason}, " if self.http_reason else ""
        return f"az {self.verb} … exit {self.exit_code}: {http}no Azure error code recognised"


def az_fields(stderr) -> tuple[str | None, str | None, str | None]:
    """(the Azure error code printed, the HTTP reason, the code of a typed command's prefix) of an `az`'s
    stderr, each only when recognised (AZURE_CODES, HTTP_REASONS), else None (KIL2 r1, r2). The first
    « ERROR: » line gives the form: `az rest` (« ERROR: <reason>(<body>) »): its reason, and the outer
    « "code" » of its body decoded as JSON — never a « (Code) » nor a nested code written in its message;
    a typed command (« ERROR: (Code) … »): the code of its prefix, and for printing its last « (Code) ».
    Nothing else is kept."""
    text = stderr if isinstance(stderr, str) else ""
    first = _ERROR_LINE.search(text)
    rest = _REST_HEAD.match(text, first.end()) if first else None
    if rest:
        code = _outer_code(text[rest.end():])
        reason = rest.group(1) if rest.group(1) in HTTP_REASONS else None
        return code, reason, None
    codes = [c for c in _CODE.findall(text) if c in AZURE_CODES]
    head = _TYPED_HEAD.match(text, first.end()) if first else None
    return (codes[-1] if codes else None), None, (head.group(1) if head and head.group(1) in AZURE_CODES else None)


def _outer_code(body: str) -> str | None:
    """The outer « "code" » of an `az rest` error's body (``{"error": {"code": …}}``, or ``{"code": …}``),
    decoded as JSON — None when it does not decode, or names no code of AZURE_CODES."""
    try:
        doc, _ = json.JSONDecoder().raw_decode(body.lstrip())
    except ValueError:
        return None
    error = doc.get("error", doc) if isinstance(doc, dict) else None
    code = error.get("code") if isinstance(error, dict) else None
    return code if isinstance(code, str) and code in AZURE_CODES else None


def not_found(e) -> bool:
    """Whether ``e`` says « not there », by its bounded fields alone (az_fields), never by its text: an
    `az rest` error by its HTTP reason alone (a 403 is never absent, whatever code it carries); a typed
    command's by the code of its prefix."""
    reason = getattr(e, "http_reason", None)
    if reason is not None:
        return reason == "Not Found"
    return getattr(e, "head_code", None) in NOT_FOUND_CODES


# A role assignment's id, as ARM gives it: a path from the root, ending in a role assignment's name — never
# an option (« --… ») nor a text, before it is passed to `--ids` (KIL2 r2).
ASSIGNMENT_ID = re.compile(r"/[A-Za-z0-9/._()+:@-]{1,1000}/providers/Microsoft\.Authorization"
                           r"/roleAssignments/[A-Za-z0-9-]{1,64}", re.IGNORECASE)


def assignment_ids(listing) -> tuple[list[str], list[int]]:
    """The ids of a role assignment listing, each validated (ASSIGNMENT_ID) before a command is built with
    them; the ranks (from 1) of those refused, counted and never copied. Not a list: Unread."""
    if not isinstance(listing, list):
        raise Unread("the role assignment listing is not a list: nothing proven")
    ids, refused = [], []
    for n, i in enumerate(listing, 1):
        if isinstance(i, str) and ASSIGNMENT_ID.fullmatch(i):
            ids.append(i)
        else:
            refused.append(n)
    return ids, refused


def refused_ids(ranks: list[int]) -> str:
    return (f"{len(ranks)} role assignment(s) listed by an id that is not one (rank {', '.join(map(str, ranks))} "
            "of the listing): not deleted, nothing proven")


def quiet(say):
    """``say`` whose failure (stdout closed, a broken pipe) holds nothing (KIL2 r1): a line whose write raises
    never keeps the next `az` of the kill from being sent. A write that blocks (a full pipe) is not covered."""
    def said(line) -> None:
        try:
            say(line)
        except Exception:
            pass
    return said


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


# A free text of a window (its experiment): printable ASCII of a scenario's or a fault's name, bounded.
_TEXT = re.compile(r"[A-Za-z0-9][A-Za-z0-9 _.,:;()%'/+#&-]{0,119}")


def text_shown(value, instead: str) -> str:
    """``value`` when it is a short printable text — no control character, no GUID, no long run — else
    ``instead``: a field the channel gives (a window of an injector, perhaps compromised) printed bounded."""
    if isinstance(value, str) and _TEXT.fullmatch(value) and not _GUID.search(value) and not _RUN.search(value):
        return value
    return instead


def window_shown(window: dict) -> tuple[str, str, str]:
    """A window's run_id, injector and experiment as printed (KIL2 r1): the channel's fields, which an
    injector — perhaps compromised — writes, bounded (shown, text_shown); never a control character."""
    return (shown(window.get("run_id"), "a window"), shown(window.get("injector"), "an injector"),
            text_shown(window.get("experiment"), "an experiment"))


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
    ids = None
    for i, a in enumerate(args):
        if ids is not None and not a.startswith("--"):
            ids += 1                    # an id: counted, never printed
            continue
        if ids is not None:
            out.append(f"<{ids} id(s)>")
            ids = None
        if a == "--ids":
            out.append(a)
            ids = 0
            continue
        out.append(url_shown(a, arm) if i and args[i - 1] == "--url" else a)
    if ids is not None:
        out.append(f"<{ids} id(s)>")
    line = ("[dry-run] az " if dry_run else "az ") + " ".join(out)
    return line + (f" (page {page})" if page > 1 else "")
