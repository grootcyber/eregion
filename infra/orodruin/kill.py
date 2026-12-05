"""orodruin-kill (O1, M-1): stop what Orodruin does, from the operator's own `az login`.

The identity cannot, and must not be able to, drop its own rights. Four steps, in the
order eregion_core.orodruin.kill runs them:

  revoke  delete every role assignment of the identity, at every scope, on the CONTRACT's
          subscription (and the VM's own, when it differs) — never the CLI's current one:
          in the wrong context the listing comes back empty and proves nothing. "Nothing
          left" is said only from a listing of that subscription, read again after the
          deletion.
  cancel  cancel every chaos experiment still running on the bench: it acts with its own
          identity, so revoking Orodruin's does not stop it. Each experiment apart (KIL1): an
          error on one — an `az` in error, a next page outside ARM, no id — is noted, never
          raised before the last; one whose executions are not read whole has its cancel
          requested all the same. Only the bench's experiments are called (the subscription
          and group listed); a listing is read whole or said not; a cancel accepted is
          « requested » until its executions, read again once every cancel is sent, have
          ended. Then the step fails naming each one not cut, and why (KIL2: nothing is
          written before a cancel, nor copied from an answer — kill_bounds.py).
  stop    deallocate the VM, without waiting.
  close   close the exercise windows still open in the channel (B2), so the hosted watch
          stops labelling what their targets do as an exercise. The operator writes them
          (`channel_operator`, main.tf): Orodruin's identity has just been revoked. It reads
          the whole channel, page after page (SEC-A1b): a listing it cannot read whole, or a
          window it cannot download, fails the step — never « no window open » unseen.

Then what is still in flight, which no step stops: a Run Command already sent runs to its
end on its VM, and the atomic's cleanup may be left to replay; a cancelled fault may leave
its VM down; a closed window still labels its targets during its grace.

The drill of the week (DRL1, docs/design/drill-banc.md §3.1) adds three steps, by the same
operator's identity (infra/orodruin/drill_ops.py ``kill_steps``), in eregion_core.orodruin.kill's
order: right after revoke, its scheduled start disabled (the Logic App of DRL1c: nothing may wake
Orodruin while the kill runs; absent, « no scheduled start ») and its permit removed (an
occurrence refuses without it, whenever it comes); after close, its pulse written
``disarmed (killed)`` — Orodruin's identity, revoked, can no longer write it. The last line says
what they did (« drill: scheduled start disabled, permit removed; refused until re-armed »).
Without ``--channel``, close, the permit and the pulse are not done: the kill exits 1.

R2c (docs/design/stratus-cible.md §1) adds one more, right after the revocation, when a
Stratus identity is given (``--stratus-oid`` and ``--stratus-subscription``): the operator
cuts the Stratus identity's role on its dedicated subscription. Orodruin cannot — there it
holds only AUTHZ_READ_ONLY, and Stratus's closed role has no ``Authorization/*/write`` — so
this tools the operator's own gesture. The oid and the subscription come as arguments or from
a Terraform output, never hardcoded; absent, the step is not done. « Nothing left » is read
again after the deletion (the M191 listing: ``--all`` so a resource-group-scoped assignment
does not escape, ``--assignee-object-id`` for the identity, ``--subscription`` for the right one).

A failed step does not stop the next ones, and is reported: exit 1, never a kill that
claims success. RBAC removal is not instantaneous (the control plane caches): the first
refusal came under 3 s on the bench (19/10, a single measure — not a bound).

KIL3: each step runs within a budget (kill_bounds.STEP_BUDGET_S): past it, no further call
of the step is sent, the step fails by its own error (not an `az`'s 120 s) and the kill goes
on to the next one. A ^C stops the running `az` and its process group, then the kill: it
says what is in flight and what failed before, then the steps not done and how to relaunch it
(exit 130). Each failure is said by its bounded cause (kill_bounds.cause), never by a text an
answer gave; what the kill writes goes through a thread per stream (kill_bounds.Lines): a full
pipe holds no `az`, nor stderr's lines.

    python infra/orodruin/kill.py <principal_id> <vm_id> --subscription <id>
        [--bench-rg rg-celebrimbor] [--channel <url>] [--drill-autostart <id>]
        [--stratus-oid <oid> --stratus-subscription <id>] [--dry-run]
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import drill_ops  # noqa: E402 — the drill's three steps (DRL1), beside this file
import kill_bounds  # noqa: E402,F401 — what the kill prints, bounded; its az, timed (KIL2), beside this file
from kill_bounds import (MAX_PAGES, Failed, Lines, Refused, Unread, assignment_ids, az, budgeted,  # noqa: E402,F401
                         cause, page_key, quiet, refused_ids, shown, status, status_shown, trace, window_shown)
from eregion_core import exercise, exercise_channel  # noqa: E402
from eregion_core.held import arm_relative  # noqa: E402
from eregion_core.next_link import next_link  # noqa: E402
from eregion_core.orodruin import DEFAULT_BENCH_RG, KILL_ORDER, kill  # noqa: E402

# How the kill is relaunched, said when a ^C stopped it (KIL3): the Makefile's target, or this script.
RELAUNCH = "make orodruin-kill (or this same kill.py command)"
from gothmog.engines.chaos_studio import ARM, CHAOS_API, experiment_targets, is_terminal  # noqa: E402

_SUBSCRIPTION = re.compile(r"^/subscriptions/([^/]+)/", re.IGNORECASE)
# One of the bench's chaos experiments, exactly (KIL1): its subscription and group compared to the scope listed.
_CHAOS_EXPERIMENT = re.compile(r"/subscriptions/(?P<sub>[^/]+)/resourceGroups/(?P<rg>[^/]+)"
                               r"/providers/Microsoft\.Chaos/experiments/[^/]+", re.IGNORECASE)


def subscriptions(subscription: str, vm_id: str) -> list[str]:
    """The contract's subscription, then the VM's own if it differs — never the CLI's."""
    m = _SUBSCRIPTION.match(vm_id or "")
    found = [s for s in ((subscription or "").strip().strip('"'), m.group(1) if m else "") if s]
    return list({s.lower(): s for s in found}.values())


def redact(text: str, subs: list[str]) -> str:
    """Printed lines and errors never name the subscription (as the Makefile, M124)."""
    for s in subs:
        text = re.sub(re.escape(s), "<subscription>", text, flags=re.IGNORECASE)
    return text


def _cli_credential():
    # The operator's own `az login` — not DefaultAzureCredential, which would take a
    # service principal from the environment first (.envrc).
    from azure.identity import AzureCliCredential
    return AzureCliCredential()


def _lapsed(window: dict, at: datetime) -> bool:
    try:
        expires = datetime.fromisoformat(str(window.get("expires")).replace("Z", "+00:00"))
    except ValueError:
        return False  # unreadable: closed anyway
    return (expires if expires.tzinfo else expires.replace(tzinfo=timezone.utc)) <= at


def _channel_said(tally: dict, read: int, believed: int) -> tuple[str, int, int]:
    """What the close step read of the channel (SEC-A1c): the blobs listed, the windows read and
    believed by the watch's bounds, and each blob left by why — then two counts of those never taken
    for a window here. ``foreign``: not named as a window — the watch never pulls such a name, so
    never believes it. ``unread``: named as a window but past WINDOW_BYTES, unreadable or out of a
    window's form — possibly the rewrite of a window the watch pulled before: its pull refuses the
    rewrite and keeps its first copy, open (``exercise_channel._pull_windows``), so the kill never
    says it « never believed ». A blob created too long ago to carry an open window is left as the
    watch would refuse it (``exercise_channel._never_open``), in neither count."""
    foreign = int(tally.get("name", 0))
    unread = sum(int(tally.get(k, 0)) for k in ("large", "unreadable", "shape"))
    line = (f"the channel lists {int(tally.get('listed', 0))} blob(s), read whole: {read} window(s) "
            f"downloaded, {believed} believed; left: {int(tally.get('old', 0))} created too "
            f"long ago to carry an open window, {int(tally.get('name', 0))} not named as a window, "
            f"{int(tally.get('large', 0))} past {exercise.WINDOW_BYTES} bytes, "
            f"{int(tally.get('unreadable', 0))} unreadable, {int(tally.get('shape', 0))} out of a "
            "window's form")
    return line, foreign, unread


def _unread_said(unread: int) -> str:
    """The reserve on the blobs named as a window the kill could not read (SEC-A1c): never
    « never believed » — a copy the watch pulled before stays open until its expiry, bounded."""
    return (f"{unread} blob(s) named as a window not read (too large, unreadable or out of a "
            "window's form), none of them closed: a copy the watch pulled before stays open until its "
            f"expiry, at most {exercise.MAX_DURATION_S // 3600} h after it opened, plus "
            f"{exercise.GRACE_AFTER_S // 60} min")


def _foreign_said(foreign: int) -> str:
    return f"{foreign} blob(s) not named as a window: never believed by the watch, none of them closed"


def _cause(e: Exception, subs: list[str]) -> str:
    """Why one experiment was not cut, in one line, from bounded fields only (kill_bounds.cause, KIL2): an
    `az` by its exit code and the Azure error code recognised, a reason of the kill's own, any other error by
    its type — never a text an answer gave. Then the subscription redacted, then cut at 300 (M124)."""
    return redact(cause(e), subs)[:300]


def _in_flight(window: dict, at: datetime, said_down: set[str] = frozenset()) -> list[str]:
    """What a closed window says may still run: the injector's own leftovers — a VM the
    cancel step already said may stay down is not said twice. Its fields printed bounded (KIL2 r1)."""
    names = [str(i).rstrip("/").rsplit("/", 1)[-1] for i in window.get("targets") or []]
    run_id, injector, experiment = window_shown(window)
    targets = ", ".join(shown(n, "a target") for n in names) or "no target"
    grace = (at + timedelta(seconds=exercise.GRACE_AFTER_S)).strftime("%H:%M UTC")
    out = [f"{run_id} ({injector}, {experiment}): detections on "
           f"{targets} are still labelled exercise until {grace} (the window's grace)"]
    if window.get("injector") == "annatar":
        out.append(f"{run_id}: a Run Command already sent runs to its end on {targets} — the "
                   "revocation does not stop it; the atomic's cleanup may not have run: "
                   "`annatar run <scenario> --dry-run` prints it, to replay by hand "
                   "(az vm run-command invoke)")
    elif window.get("injector") == "gothmog" and not set(names) <= said_down:
        out.append(f"{run_id}: the fault may leave {targets} down — `az vm start` it if the "
                   "cancelled experiment did not bring it back")
    return out


def steps(principal_id: str, vm_id: str, *, subscription: str = "",
          bench_rg: str = DEFAULT_BENCH_RG, channel: str = "", run=None, credential=None,
          get=None, put=None, dry_run: bool = False, say=print,
          inflight: list[str] | None = None, now: datetime | None = None):
    """The four steps of the kill, as callables, in the order kill() runs them. What they
    see still running and cannot stop is appended to ``inflight``."""
    run, say = run or az, quiet(say)     # KIL2 r1: a line not written never holds the next `az`
    inflight = [] if inflight is None else inflight
    said_down: set[str] = set()  # the VMs the cancel step said a fault may leave down
    subs = subscriptions(subscription, vm_id)

    def call(args: list[str], page: int = 0) -> str:
        # What is printed is the kill's own (KIL2): a URL rebuilt, ids counted — never an answer's text.
        kill_bounds.left()      # KIL3: past its step's budget, no further call is sent (Overrun)
        say(redact(trace(args, dry_run, ARM, page), subs))
        return "[]" if dry_run else run(args)

    def listed(sub: str) -> list[str]:
        # Filtered on principalId by JMESPath: no Graph lookup, nothing missed by scope.
        return json.loads(call(["role", "assignment", "list", "--all", "--subscription", sub,
                                "--query", f"[?principalId=='{principal_id}'].id", "-o", "json"]))

    def revoke() -> None:
        if not subs:
            raise Failed("no subscription to check (the contract's is unknown): nothing proven")
        found, refused = 0, []
        contract = (subscription or "").strip().strip('"').lower()
        for sub in subs:
            ids, bad = assignment_ids(listed(sub))      # KIL2 r2: an id validated before `--ids`
            found += len(ids) + len(bad)
            # KIL3: the ranks said per listing — « rank 1 » of two subscriptions is never one rank —, by the
            # subscription listed: the contract's, or the VM's own (the only one when the contract gives none).
            refused.append(("the contract's subscription's listing" if sub.lower() == contract else "the VM's "
                            "subscription's listing", bad))
            if ids:
                call(["role", "assignment", "delete", "--subscription", sub, "--ids", *ids])
        if any(bad for _, bad in refused):
            raise Failed(refused_ids(refused))
        if dry_run:
            return
        # Read again: "nothing left" comes from a listing of these subscriptions, never assumed. It counts
        # what is still listed; the ranks said are those of the listing read before the deletion (KIL3).
        left = sum(len(ids) + len(bad) for ids, bad in (assignment_ids(listed(sub)) for sub in subs))
        if left:
            raise Failed(f"{left} role assignment(s) still listed after the deletion")
        if not found:
            # Nothing was there: true only if the principal is the VM's own identity.
            own = call(["vm", "show", "--ids", vm_id, "--query", "identity.principalId",
                        "-o", "tsv"]).strip()
            if own.lower() != principal_id.lower():
                # The VM's identity as Azure gives it is never printed (KIL2): an object id.
                raise Failed("nothing listed for the identity given, which is not the VM's own "
                             f"({'another one' if own else 'the VM has none'}): nothing proven")
        # KIL3 r2: on the subscriptions listed, said as such — the VM's alone when the contract gives none.
        on = " and ".join("the contract's subscription" if sub.lower() == contract else "the VM's subscription"
                          for sub in subs)
        say(f"no role assignment left for this identity on {on}")

    def pages(url: str):
        """The items of a listing, page after page, each page given as soon as it is read: what was read
        is cut before the listing's end is judged (a kill cuts all it saw, then fails). A page is an object
        whose ``value`` is a list, even an empty one: anything else is the listing not read whole, never an
        empty one; a next page is read in its listing's own collection only, and once (KIL1) — once under
        any of its forms, without a fragment, and in at most MAX_PAGES pages (KIL2)."""
        collection, read = url.split("?")[0].lower(), set()
        while url:
            # Azure Resource Manager only (SEC8): a next page elsewhere is refused, never followed.
            if not url.startswith(ARM + "/"):
                raise Unread("a listing's next page outside Azure Resource Manager: refused")
            if "#" in url:      # KIL2: a fragment is never sent; the page it names is not the one read
                raise Unread("a listing's next page with a fragment: refused")
            if url.split("?")[0].lower() != collection:
                raise Unread("a listing's next page outside its collection: refused")
            key = page_key(url)     # KIL2: one page under another form (case, order, quoting) is one page
            if key in read:
                raise Unread("a listing's next page already read (a cycle): not read whole")
            if len(read) >= MAX_PAGES:
                raise Unread(f"a listing of more than {MAX_PAGES} pages: not read whole")
            read.add(key)
            body = json.loads(call(["rest", "--method", "get", "--url", url, "-o", "json"], len(read))
                              or "null")
            items = body.get("value") if isinstance(body, dict) else None
            if not isinstance(items, list):
                raise Unread("a page that holds no list of items: not read whole")
            yield from items
            url = next_link(body)       # PGN1: a malformed end raises, never « nothing left »

    def running(experiment_id: str) -> tuple[list[dict], Exception | None]:
        """Its executions not ended, of those read; and, when they could not be read whole, why — a
        malformed end (PGN1), a next page outside ARM (SEC8), an `az` in error, a page that holds no list,
        a next page elsewhere or already read (KIL1), an execution without a status to read (KIL2: never
        taken for ended, nor for running unsaid)."""
        out: list[dict] = []
        illegible = 0
        try:
            for e in pages(f"{ARM}{experiment_id}/executions?api-version={CHAOS_API}"):
                said = status(e)
                if said is None:
                    illegible += 1
                elif not is_terminal(said):
                    out.append(e)
        except Exception as exc:        # KIL1: whatever left them unread, the experiment is still cut
            return out, exc
        if illegible:
            return out, Unread(f"{illegible} execution(s) without a status to read: not read whole")
        return out, None

    def bench_experiment(eid) -> str:
        """``eid`` if it names one of the bench's chaos experiments — exactly
        /subscriptions/<s>/resourceGroups/<g>/providers/Microsoft.Chaos/experiments/<name>, on the
        subscription and the group listed (case ignored, as ARM ignores it) — else Refused, whose reason
        never copies it (KIL1): a read or a cancel goes to the bench's experiments, nowhere else."""
        try:
            path = arm_relative(eid)    # SEC8: a path under ARM, refused by a fixed reason
        except ValueError as e:
            raise Refused(str(e)) from None
        m = _CHAOS_EXPERIMENT.fullmatch(path)
        if m is None:
            raise Refused("an id that is not a chaos experiment's")
        if (m["sub"].lower(), m["rg"].lower()) != (subs[0].lower(), bench_rg.lower()):
            raise Refused("an experiment outside the bench's subscription and group")
        return path

    def cut(experiment, problems: list[str], later: list[str]) -> str | None:
        """One experiment of the listing (KIL1): its cancel requested when an execution read has not ended,
        or when its executions were not read whole — a circuit breaker cuts too much rather than too little,
        and cancelling an experiment that has ended should start nothing (read, not measured on the bench).
        Returns its path when its cancel was sent. Nothing is written before the cancel (KIL2): what it
        leaves to say goes to ``later``, what keeps it from being proven cut to ``problems``, each with its
        cause; an experiment it does not call raises Refused, an `az` in error raises."""
        eid = experiment.get("id") if isinstance(experiment, dict) else None
        if not eid:
            raise Refused("no id in the listing")
        eid = bench_experiment(eid)
        live, unread = running(eid)
        if unread is not None:
            # Cut all the same, say it, and fail the step once every experiment is seen (PGN1, KIL1).
            later.append("executions not read whole — check it in the portal")
            problems.append(f"executions not read whole: {_cause(unread, subs)}")
        if live or unread is not None:
            call(["rest", "--method", "post", "--url", f"{ARM}{eid}/cancel?api-version={CHAOS_API}"])
            return eid
        return None

    def requested_said(experiment: dict, name: str, eid: str, problems: list[str], note) -> None:
        """What a cancel accepted leaves in flight, read once every cancel is sent (KIL2). An accepted POST
        proves the request, not the stop (KIL1): its executions are read again — « cancelled » only when
        they are read whole and every one has ended, else « cancellation requested »; a read again that
        fails is one more problem. Its targets and statuses are said by bounded fields (KIL2)."""
        after, unread_after = running(eid)
        if unread_after is not None:
            problems.append(f"executions not read again after the cancel: {_cause(unread_after, subs)}")
        try:
            targets = [shown(str(t).rstrip("/").rsplit("/", 1)[-1], "a target")
                       for t in experiment_targets(experiment)]
        except Exception:
            targets = []
        state = "cancelled" if not after and unread_after is None else "cancellation requested"
        if note(name, f"{state} — the fault may leave {', '.join(targets) or 'its targets'} down; "
                      "`az vm start` it if the cancel did not bring it back"):
            said_down.update(targets)   # said, then counted: close never leaves unsaid what this did not say
        for e in after:
            # Measured on the bench (26/10): Running right after the cancel, Cancelled
            # about 50 s later, the VM restarted by Chaos Studio itself.
            note(name, f"execution still {status_shown(status(e))} right after the "
                       "cancel (it usually ends within a minute)")

    def cancel() -> None:
        if not subs:
            raise Failed("no subscription to check: the bench's experiments were not read")
        # The scope listed: the contract's subscription — the VM's own when the contract gives none
        # (subscriptions()) — and the bench's group; no experiment outside it is ever called (KIL1).
        url = (f"{ARM}/subscriptions/{subs[0]}/resourceGroups/{bench_rg}"
               f"/providers/Microsoft.Chaos/experiments?api-version={CHAOS_API}")
        if dry_run:
            call(["rest", "--method", "get", "--url", url])
            return
        seen = 0
        each: list[tuple[str, list[str]]] = []      # every experiment read, and what keeps it from being cut
        sent: list[tuple] = []      # the cancels sent, read again once the last is sent (KIL2)
        not_cut: list[str] = []     # KIL1: each experiment apart, its failure noted, raised after the loop
        unsaid: list[str] = []      # KIL2: a line in flight not written never stops a cancel

        def note(name: str, line: str) -> bool:
            try:
                inflight.append(f"chaos {name}: {line}")
                return True
            except Exception:
                unsaid.append(name)
                return False

        try:
            for experiment in pages(url):
                seen += 1
                name = shown(experiment.get("name") if isinstance(experiment, dict) else None,
                             f"#{seen} of the listing")
                problems: list[str] = []
                later: list[str] = []
                each.append((name, problems))
                try:
                    eid = cut(experiment, problems, later)
                    if eid:
                        sent.append((experiment, name, eid, problems))
                except Refused as e:
                    later.append(f"{e} — not touched; check it in the portal")
                    problems.append(_cause(e, subs))
                except Exception as e:
                    problems.append(_cause(e, subs))
                for line in later:
                    note(name, line)
        except Exception as e:      # the listing itself: what it gave is cut already
            not_cut.append(f"the bench's experiments not read whole ({_cause(e, subs)})")
        for experiment, name, eid, problems in sent:
            requested_said(experiment, name, eid, problems, note)
        not_cut += [f"{name} ({'; '.join(problems)})" for name, problems in each if problems]
        if unsaid:
            not_cut.append("what is still in flight not written for "
                           f"{', '.join(dict.fromkeys(unsaid))} — check them in the portal")
        if not_cut:
            raise Failed("chaos experiments not cut, or not proven cut: " + "; ".join(not_cut))
        if not sent:
            say("no chaos experiment running on the bench")

    def stop() -> None:
        call(["vm", "deallocate", "--ids", vm_id, "--no-wait"])
        if not dry_run:
            inflight.append("the VM is deallocating (not awaited)")

    def channel_get(url, **kw):
        # KIL3: each request of the close step checks its budget first; its timeout (15 s) bounds each wait of
        # the request (to connect, between two reads), not the request whole.
        kill_bounds.left()
        if get is not None:
            return get(url, **kw)
        import requests
        return requests.get(url, stream=True, timeout=kw.pop("timeout", 15), **kw)

    def channel_put(url, **kw):
        kill_bounds.left()
        if put is not None:
            return put(url, **kw)
        import requests
        return requests.put(url, timeout=kw.pop("timeout", 15), **kw)

    def close() -> None:
        if not channel:
            raise Failed("no exercise channel given: its open windows were not checked")
        if dry_run:
            say(f"[dry-run] close the open windows of {channel}")
            return
        cred = credential or _cli_credential()
        at = now or datetime.now(timezone.utc)
        tally: dict = {}
        try:
            with tempfile.TemporaryDirectory() as tmp:
                # SEC-A1b: every window of the channel, never the first pull's bounded share.
                read = exercise_channel.pull_whole(Path(tmp), channel=channel, credential=cred,
                                                   get=channel_get, say=say, now=at, tally=tally)
                # Read at the kill's own moment: the purge and the bounds of a window by one clock.
                windows = exercise.load_windows(Path(tmp), now=at, max_files=None)
        except Exception as e:
            # KIL3: the cause bounded (a blob by its label, an HTTP status, a type), redacted by main — no text it carries.
            raise Failed(
                f"{cause(e)[:300]} — the operator writes the windows (channel_operator: make orodruin-lock "
                f"YES=1); a window still open lapses at its expiry, at most "
                f"{exercise.MAX_DURATION_S // 3600} h after it opened, plus "
                f"{exercise.GRACE_AFTER_S // 60} min") from e
        open_ = [w for w in windows if not w.get("end") and not _lapsed(w, at)]
        # SEC-A1c: what was listed and what was left, said before any conclusion.
        line, foreign, unread = _channel_said(tally, read, len(windows))
        unknown = foreign + unread
        say(line)
        if not open_ and unknown:
            # Never « no window open » without the reserve on what was not read.
            said = [_unread_said(unread)] if unread else []
            said += [_foreign_said(foreign)] if foreign else []
            say("no exercise window open among the windows read — " + "; ".join(said))
        elif unread:
            say(_unread_said(unread))
        elif not open_:
            say("no exercise window open in the channel (every blob that can carry one read)")
        still_open = []
        for w in open_:
            closed = {**w, "end": at.isoformat(), "closed_by": "orodruin-kill"}
            try:
                exercise_channel.publish(closed, channel=channel, credential=cred, put=channel_put)
            except Exception as e:
                still_open.append(f"{window_shown(w)[0]} ({cause(e)[:300]})")
                continue
            run_id, injector, experiment = window_shown(w)
            say(f"window {run_id} closed ({injector}: {experiment})")
            inflight.extend(_in_flight(closed, at, said_down))
        if still_open:
            raise Failed("windows still open: " + ", ".join(still_open))

    return revoke, cancel, stop, close


def stratus_revoke_step(oid: str, subscription: str, *, run=az, dry_run: bool = False,
                        say=print):
    """R2c (docs/design/stratus-cible.md §1): the operator cuts the Stratus identity's role on
    the dedicated subscription. Orodruin cannot — there it holds only AUTHZ_READ_ONLY, and
    Stratus's closed role has no ``Authorization/*/write`` — so the revocation is the operator's
    gesture (under their own ``az login``, as the whole kill is), that this tools.

    The oid and the dedicated subscription come in as arguments or from a Terraform output,
    never hardcoded; without them the step is absent (returns None), like the drill without a
    scheduled start. The listing is the M191 pattern: ``--all`` so an assignment posed on a
    resource group (not the subscription) does not escape, ``--subscription`` to target the
    dedicated one, filtered server-side on ``--assignee-object-id``. « Nothing left » is read
    again after the deletion, never assumed."""
    oid = (oid or "").strip()
    subscription = (subscription or "").strip().strip('"')
    if not (oid and subscription):
        return None
    say = quiet(say)        # KIL2 r1: a line not written never holds the next `az`

    def call(args: list[str]) -> str:
        kill_bounds.left()      # KIL3: past its step's budget, no further call is sent (Overrun)
        say(redact(trace(args, dry_run, ARM), [subscription]))
        return "[]" if dry_run else run(args)

    def listed() -> list[str]:
        return json.loads(call(["role", "assignment", "list", "--all",
                                "--assignee-object-id", oid, "--subscription", subscription,
                                "--query", "[].id", "-o", "json"]))

    def revoke_stratus() -> None:
        ids, refused = assignment_ids(listed())     # KIL2 r2: an id validated before `--ids`
        if ids:
            call(["role", "assignment", "delete", "--subscription", subscription, "--ids", *ids])
        if refused:
            raise Failed(refused_ids(refused))
        if dry_run:
            return
        # Read again: the proof « nothing to revoke » comes from a listing, never assumed.
        left = listed()
        if any(assignment_ids(left)):
            raise Failed(f"{len(left)} role assignment(s) still listed for the Stratus "
                         "identity after the deletion")
        say("no role assignment left for the Stratus identity on the dedicated subscription")

    return revoke_stratus


def interrupted(started: list[str], present: dict, failed: list[str] = (), az_stopped: bool = False) -> str:
    """What a ^C left undone (KIL3), in the kill's own words: the step it cut — the first of ``started``
    still to finish — and every step present after it; the steps that failed before it (``failed``, the
    kill's failures « <step>: <cause> »), not done either — by their names in KILL_ORDER, never a cause's
    text; then how to relaunch the kill. « The running az and its group stopped » only when one ran
    (``az_stopped``: kill_bounds.az marks the ^C that cut it)."""
    cut = started[-1] if started else None
    todo = [n for n in KILL_ORDER if present.get(n) is not None]
    rest = todo[todo.index(cut):] if cut in todo else todo
    names = {str(f).split(":", 1)[0] for f in failed}
    before = ", ".join(n for n in KILL_ORDER if n in names)
    return (f"!! kill INTERRUPTED (^C){f' during {cut}' if cut else ''}: "
            f"{'the running az and its group stopped; ' if az_stopped else ''}not done: "
            f"{', '.join(rest) or 'nothing'}{f'; failed before the ^C, not done either: {before}' if before else ''}"
            f" — relaunch it: {RELAUNCH}")


def main(argv: list[str], lines: Lines | None = None) -> int:
    ap = argparse.ArgumentParser(prog="kill.py", description=__doc__.splitlines()[0])
    ap.add_argument("principal_id")
    ap.add_argument("vm_id")
    ap.add_argument("--subscription", default="", help="the contract's (AZURE_SUBSCRIPTION_ID)")
    ap.add_argument("--bench-rg", default=DEFAULT_BENCH_RG)
    ap.add_argument("--channel", default="", help="EREGION_EXERCISE_CHANNEL")
    ap.add_argument("--drill-autostart", default="", help="the drill's scheduled start (DRL1c's "
                    "output drill_autostart_id); empty: none")
    ap.add_argument("--stratus-oid", default="", help="R2c: the Stratus identity's object id "
                    "(a Terraform output or `az ad sp show --id <appid> --query id -o tsv`); "
                    "with --stratus-subscription, the operator cuts its role too; empty: not done")
    ap.add_argument("--stratus-subscription", default="", help="R2c: EREGION_STRATUS_SUBSCRIPTION, "
                    "the dedicated test subscription where the Stratus identity holds its role")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv)
    if not (args.principal_id and args.vm_id):
        print(__doc__)
        return 2
    lines = lines or Lines()     # KIL3: every line by a thread of its own — a full pipe holds no `az`
    try:
        return _main(args, lines)
    finally:
        lines.close()


def _said_so_far(lines: Lines, inflight: list[str], failures: list[str], subs: list[str]) -> None:
    """What is still in flight, then each failure by its bounded cause — at the kill's end, or at its ^C."""
    if inflight:
        lines.out("still in flight — no step of the kill stops these:")
        for line in inflight:
            lines.out(f"  - {line}")
    for f in failures:
        lines.err(f"!! {redact(f, subs)}")


def _main(args, lines: Lines) -> int:
    subs = subscriptions(args.subscription, args.vm_id)
    inflight: list[str] = []
    said: dict = {}
    revoke, cancel, stop, close = steps(args.principal_id, args.vm_id, subscription=args.subscription,
                                        bench_rg=args.bench_rg, channel=args.channel,
                                        dry_run=args.dry_run, inflight=inflight, say=lines.out)
    present = {"revoke": revoke, "cancel": cancel, "stop": stop, "close": close,
               "revoke_stratus": stratus_revoke_step(args.stratus_oid, args.stratus_subscription, run=az,
                                                     dry_run=args.dry_run, say=lines.out),
               **drill_ops.kill_steps(args.drill_autostart, channel=args.channel, run=az,
                                      dry_run=args.dry_run, cli=_cli_credential, said=said,
                                      say=quiet(lambda line: lines.out(redact(line, subs))))}
    started: list[str] = []
    failures: list[str] = []        # KIL3: filled as each step fails — a ^C never hides one
    try:
        # KIL3: each step within its budget; a failure said by its bounded cause, never an answer's text.
        kill(**{name: budgeted(step) for name, step in present.items()},
             said=lambda e: _cause(e, subs), started=started, failures=failures)
    except KeyboardInterrupt as e:
        # « ^C stops everything » (KIL3): the running `az` and its group already stopped (kill_bounds.az);
        # no further step runs. What is in flight and what failed before it said first — a ^C never makes
        # the kill claim more than it did —, then the steps not done, and how to relaunch it.
        _said_so_far(lines, inflight, failures, subs)
        lines.err(interrupted(started, present, failures, az_stopped=getattr(e, "az_stopped", False)))
        return 130
    _said_so_far(lines, inflight, failures, subs)
    if failures:
        lines.err("!! kill INCOMPLETE — check by hand what failed above (the identity's role "
                  "assignments, the bench's experiments, the channel's windows)")
        return 1
    lines.out("[dry-run] nothing done" if args.dry_run else
              "identity revoked, cancellation of the running chaos experiments requested (what is "
              "confirmed is said above), VM deallocating, windows closed")
    if not args.dry_run:
        # After each step's own line: what they did, never a disabling that did not happen.
        lines.out(drill_ops.summary(said))
    return 0


if __name__ == "__main__":
    _lines = Lines()
    _code = main(sys.argv[1:], _lines)
    if _lines.closed and not _lines.drained:
        # KIL3: a stdout nobody reads (a full pipe) never keeps the kill from exiting: its lines dropped.
        # Only once Lines was closed (KIL3 r2): an exit before it (the help, printed alone) flushes its buffer.
        os._exit(_code)
    sys.exit(_code)
