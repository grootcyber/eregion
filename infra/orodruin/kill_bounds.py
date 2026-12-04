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
        an exception of the kill's own      its reason, written in the kill (Unread, Refused, NotALink, Failed,
                                            Overrun), or the channel's bounded line (exercise_channel.Said)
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
Each step has a budget too (STEP_BUDGET_S, KIL3, ``budgeted``): past it, no further call of the step is
sent, a running `az` is stopped when the budget ends, and the step fails by Overrun — distinct from an
`az`'s own time —, keeping what a Failed of the step said; the kill goes on to the next ones. The calls that
check the budget: every `az` of the kill (kill.py's steps, the drill's through this ``az``) and the two
requests of the close step (``channel_get``, ``channel_put``); the drill's requests of the channel
(permit, pulse) do not. The `az` AzureCliCredential runs to read the channel has its own timeout, outside
this. A ^C stops the running `az` and its group, then the kill itself: the remaining steps do not run; the
kill says what failed before, which steps are not done, and how to relaunch it (KIL3). A listing is read in
at most MAX_PAGES pages: beyond, it is not read whole. What the kill writes goes through ``Lines``, a
thread per stream (KIL3): a line whose write raises (stdout closed) or blocks (a full pipe nobody reads)
never holds the next `az`, nor stderr's lines; a line dropped is counted, said on stderr at the end.
"""
from __future__ import annotations

import json
import os
import re
import signal
import subprocess
import sys
import threading
import time
from urllib.parse import parse_qsl, unquote, urlsplit

AZ_TIMEOUT_S = 120      # one `az` of the kill: past it, stopped, its step failed (KIL2)
MAX_PAGES = 20          # the pages of one listing: past them, the listing not read whole (KIL2)
STEP_BUDGET_S = 600     # one step of the kill: past it, no further call, the step failed (KIL3)

# Azure's error codes the kill names, as az prints them in its stderr (« (AuthorizationFailed) … »).
AZURE_CODES = frozenset({
    "AuthorizationFailed", "LinkedAuthorizationFailed", "AuthenticationFailed", "InvalidAuthenticationToken",
    "ExpiredAuthenticationToken", "Forbidden", "BadRequest", "Conflict", "NotFound", "ResourceNotFound",
    "ResourceGroupNotFound", "SubscriptionNotFound", "RoleAssignmentNotFound", "InvalidResourceType",
    "NoRegisteredProviderFound", "OperationNotAllowed", "TooManyRequests", "Throttled", "InternalServerError",
    "ServiceUnavailable", "GatewayTimeout", "InvalidRequestContent", "InvalidParameter",
})
_CODE = re.compile(r"\(([A-Za-z][A-Za-z0-9]{1,63})\)")
# The first line az writes for its error (KIL2 r1, r2; KIL3): its form decides what is read, never its text.
#   `az rest`       « ERROR: Not Found({"error":{"code":"ResourceNotFound",…}}) »: the HTTP reason glued to its
#                   parenthesis, then the body up to az's closing one — its outer « "code" », the whole body
#                   decoded as JSON (a JSON prefix followed by text is no body), never one in its message;
#   a typed command « ERROR: (ResourceNotFound) The Resource … »: the code of its prefix; words then a space
#                   before a parenthesis (« ERROR: The Resource (Code) … ») are a typed message, not `az rest`.
#   no « ERROR: » line: nothing is read.
_ERROR_LINE = re.compile(r"^ERROR: ", re.MULTILINE)
_REST_HEAD = re.compile(r"([A-Za-z]{1,20}(?: [A-Za-z]{1,20}){0,4})\(")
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
    stderr, each only when recognised (AZURE_CODES, HTTP_REASONS), else None (KIL2 r1, r2; KIL3). The first
    « ERROR: » line gives the form — without one, nothing is read: `az rest` (« ERROR: <reason>(<body>) »):
    its reason first, then the outer « "code" » of its body, decoded whole up to az's closing parenthesis —
    never a « (Code) » nor a nested code written in its message; a body that does not decode (a JSON prefix
    then text, a nesting too deep) is no code, the reason kept. A typed command (« ERROR: (Code) … »): the
    code of its prefix, printed — failing it, the first « (Code) » after « ERROR: ». Nothing else is kept."""
    text = stderr if isinstance(stderr, str) else ""
    first = _ERROR_LINE.search(text)
    if first is None:
        return None, None, None
    rest = _REST_HEAD.match(text, first.end())
    if rest:
        reason = rest.group(1) if rest.group(1) in HTTP_REASONS else None
        return _outer_code(text[rest.end():]), reason, None
    head = _TYPED_HEAD.match(text, first.end())
    head_code = head.group(1) if head and head.group(1) in AZURE_CODES else None
    codes = [c for c in _CODE.findall(text, first.end()) if c in AZURE_CODES]
    return head_code or (codes[0] if codes else None), None, head_code


def _outer_code(after: str) -> str | None:
    """The outer « "code" » of an `az rest` error's body (``{"error": {"code": …}}``, or ``{"code": …}``):
    what follows az's opening parenthesis up to its closing one, decoded whole as JSON — None when there is
    no closing one, it does not decode (a prefix followed by text; a nesting too deep, RecursionError), or
    it names no code of AZURE_CODES."""
    body = after.rstrip()
    if not body.endswith(")"):
        return None
    try:
        doc = json.loads(body[:-1])
    except (ValueError, RecursionError):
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


# A role assignment's id, as ARM gives it (KIL2 r2, KIL3): its scope's structure — the root, a management
# group, a subscription, a resource group of it, or a resource under one (its provider's namespace, then
# type and name pairs) — then the assignment's name, a GUID. Never an option (« --… »), a text, nor a path
# of another shape (« /x/providers/…/roleAssignments/text ») before it is passed to `--ids`.
_SEG = r"[A-Za-z0-9._()+:@-]{1,90}"
_SCOPE = (r"(?:/providers/Microsoft\.Management/managementGroups/" + _SEG
          + r"|/subscriptions/[A-Za-z0-9-]{1,64}(?:/resourceGroups/" + _SEG
          + r"(?:/providers/[A-Za-z0-9]{1,40}(?:\.[A-Za-z0-9]{1,40}){1,4}(?:/[A-Za-z0-9]{1,64}/" + _SEG
          + r"){1,6})?)?)?")
ASSIGNMENT_ID = re.compile(_SCOPE + r"/providers/Microsoft\.Authorization/roleAssignments"
                           r"/[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", re.IGNORECASE)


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


SHOWN_RANKS = 10       # the ranks of refused ids said per listing; the rest counted (KIL3)


def refused_ids(listings) -> str:
    """The ids refused, by their ranks (KIL3): ``listings`` the ranks of one listing, or (its label, its
    ranks) per listing — « rank 1 » of two subscriptions is never one rank. At most SHOWN_RANKS ranks per
    listing, the rest counted: the line stays short. The ranks are those of the listing read before the
    deletion. Never an id."""
    if listings and not isinstance(listings[0], tuple):
        listings = [("the listing", listings)]
    parts = []
    for label, ranks in listings:
        if ranks:
            more = f" and {len(ranks) - SHOWN_RANKS} more" if len(ranks) > SHOWN_RANKS else ""
            parts.append(f"rank {', '.join(map(str, ranks[:SHOWN_RANKS]))}{more} of {label}")
    count = sum(len(ranks) for _, ranks in listings)
    return (f"{count} role assignment(s) listed by an id that is not one ({'; '.join(parts)}): not deleted, "
            "nothing proven")


def quiet(say):
    """``say`` whose failure (stdout closed, a broken pipe) holds nothing (KIL2 r1): a line whose write raises
    never keeps the next `az` of the kill from being sent. A write that blocks: ``Lines`` (KIL3)."""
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


class Failed(RuntimeError):
    """A step's failure in the kill's own words (KIL3), built from bounded fields only — counts, ranks, names
    shown, causes already bounded: what the kill prints of it is its text (``cause``)."""


class Overrun(Failed):
    """A step past its budget (STEP_BUDGET_S, KIL3): no further call sent — distinct from an `az`'s own time.
    ``detail``: what the step said of itself when it failed past it (a Failed's bounded text, ``cause``) —
    which experiments not cut, which windows still open —, cut at 300; never repeated when it is this same
    overrun said again."""

    def __init__(self, seconds: float, detail: str = ""):
        self.seconds = seconds
        said = f"past its budget of {seconds:g} s (STEP_BUDGET_S): stopped, not done whole"
        detail = detail[:300]
        super().__init__(f"{said}: {detail}" if detail and not detail.startswith(said) else said)


# The budget of the step running (KIL3): its deadline on ``clock``, its seconds, and whether it was passed.
clock = time.monotonic
_budget: dict = {"at": None, "seconds": 0.0, "over": False}


def left() -> float | None:
    """The seconds the running step has left — None when no step budget runs. Past it: Overrun, the step
    marked over (``budgeted`` then fails it, whatever the step made of the Overrun)."""
    if _budget["at"] is None:
        return None
    rest = _budget["at"] - clock()
    if rest <= 0:
        _budget["over"] = True
        raise Overrun(_budget["seconds"])
    return rest


def budgeted(step, seconds: float = STEP_BUDGET_S):
    """``step`` run within ``seconds`` (KIL3): each call it sends checks ``left()`` first, an `az` waits at
    most what is left; past it, the step fails by Overrun and the kill goes on to the next one."""
    if step is None:
        return None

    def run() -> None:
        _budget.update(at=clock() + seconds, seconds=seconds, over=False)
        try:
            step()
        except Exception as e:
            if _budget["over"]:
                # A Failed caught past the budget keeps its bounded cause (KIL3 r1): what is left not done.
                detail = cause(e) if isinstance(e, Failed) and not isinstance(e, Overrun) else ""
                raise Overrun(seconds, detail) from None
            raise
        finally:
            over = _budget["over"]
            _budget.update(at=None, seconds=0.0, over=False)
        if over:
            raise Overrun(seconds)
    return run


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
    """`az` run once, within AZ_TIMEOUT_S and what its step has left (``left``): its stdout, or AzError —
    AzTimeout when it does not answer in its own time, Overrun when its step's budget ends first (KIL3)."""
    rest = left()
    wait = AZ_TIMEOUT_S if rest is None else min(AZ_TIMEOUT_S, rest)
    p = subprocess.Popen(["az", *args], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                         start_new_session=True)
    try:
        out, err = p.communicate(timeout=wait)
    except subprocess.TimeoutExpired:
        _stop(p)
        if wait < AZ_TIMEOUT_S:
            _budget["over"] = True
            raise Overrun(_budget["seconds"]) from None
        raise AzTimeout(args, AZ_TIMEOUT_S) from None
    except BaseException as e:  # the operator's ^C: the `az` never left running behind the kill
        _stop(p)
        if isinstance(e, KeyboardInterrupt):
            e.az_stopped = True     # KIL3: the kill says « the running az stopped » only when one ran
        raise
    if p.returncode:
        raise AzError(args, p.returncode, err)
    return out


def cause(e: BaseException) -> str:
    """Why, in one line, from bounded fields: an `az` by AzError's fields, a step's failure in the kill's own
    words (Failed), the channel's error by its bounded line (exercise_channel.Said, KIL3), a reason of the
    kill's own as written, anything else by its type alone."""
    from eregion_core.exercise_channel import Said
    from eregion_core.next_link import NotALink
    if isinstance(e, (AzError, Failed)):
        return str(e)
    if isinstance(e, Said):
        return e.said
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


# ── What the kill writes, by a thread of its own (KIL3) ──────────────────────────────────────────────

MAX_QUEUED = 2000       # lines waiting to be written, per stream: past them, a line is dropped and counted
DRAIN_S = 5             # at the end, the time the lines waiting are given to be written
ORDER_WAIT_S = 1        # a line waits this long at most for the other stream's earlier ones (KIL3 r1)


def _print(stream: str, line: str) -> None:
    print(line, file=sys.stderr if stream == "err" else sys.stdout, flush=True)


class Lines:
    """What the kill writes (KIL3): a line is queued, then written by a thread of its stream — a stdout that
    raises (closed) or blocks (a full pipe nobody reads) holds that thread, never a step nor its next `az`,
    nor stderr's lines (« !! kill INCOMPLETE », « INTERRUPTED »): one queue and one thread per stream. A line
    waits for the other stream's earlier lines, so a terminal reads them in order — ORDER_WAIT_S at most,
    then that stream is held stuck and no longer waited for until it writes again. Past ``max_queued`` lines
    waiting on a stream, a line is dropped and counted (``dropped``), the count said on stderr at ``close``.
    ``close`` gives the lines waiting ``DRAIN_S`` to be written: past it, ``drained`` stays False, and the
    kill exits all the same."""

    def __init__(self, write=_print, max_queued: int = MAX_QUEUED):
        self._write, self._max = write, max_queued
        self._cond = threading.Condition()
        self._queues: dict = {"out": [], "err": []}     # (its rank among every line, the line), oldest first
        self._stuck = {"out": False, "err": False}
        self._seq, self._closing = 0, False
        self.dropped = 0
        self.drained = self.closed = False    # closed: close() ran (KIL3 r2)
        self._threads = [threading.Thread(target=self._run, args=(s,), name=f"kill-{s}", daemon=True)
                         for s in self._queues]
        for t in self._threads:
            t.start()

    def out(self, line) -> None:
        self._put("out", str(line))

    def err(self, line) -> None:
        self._put("err", str(line))

    def _put(self, stream: str, line: str, bound: bool = True) -> None:
        with self._cond:
            if bound and len(self._queues[stream]) >= self._max:
                self.dropped += 1
                return
            self._seq += 1
            self._queues[stream].append((self._seq, line))
            self._cond.notify_all()

    def _run(self, stream: str) -> None:
        mine, other = self._queues[stream], "err" if stream == "out" else "out"
        while True:
            with self._cond:
                self._cond.wait_for(lambda: mine or self._closing)
                if not mine:
                    return
                seq = mine[0][0]
                if not self._cond.wait_for(lambda: self._stuck[other] or not self._queues[other]
                                           or self._queues[other][0][0] > seq, ORDER_WAIT_S):
                    self._stuck[other] = True
            try:
                self._write(stream, mine[0][1])
            except Exception:
                pass
            with self._cond:
                mine.pop(0)         # removed once written: the other stream waits for it until then
                self._stuck[stream] = False
                self._cond.notify_all()

    def close(self, timeout: float | None = None) -> bool:
        """The count of lines dropped said on stderr, then the lines waiting written within ``timeout``
        (DRAIN_S): whether they were (``drained``)."""
        timeout = DRAIN_S if timeout is None else timeout
        end = time.monotonic() + timeout
        if self.dropped:
            self._put("err", f"!! {self.dropped} line(s) of the kill dropped, never written (a stream nobody "
                             "read, its queue full)", bound=False)
        with self._cond:
            self._closing = True
            self._cond.notify_all()
        self.closed = True
        for t in self._threads:
            t.join(max(0.0, end - time.monotonic()))
        self.drained = not any(t.is_alive() for t in self._threads)
        return self.drained
