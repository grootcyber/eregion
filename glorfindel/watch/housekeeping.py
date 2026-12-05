"""What the watch does beside reading runs/ — WCH1 (#1019): out of glorfindel/cli.py's `watch()`, nothing
changed in what each task does, says, or when.

Every minute (30 polls at 2 s): the recoveries, the door's facts, the dossiers' retention (DOS3, once an
hour), the notices the bot did not post, the TTL, the jobs, the reassertion, the exercise windows, the
proposed verdicts, the drill of the week; every 5 polls, the identity checks the console asked for, and the
door's (LEV5: its « Verify » runs the recoveries' pass at once). A
task that reaches Azure, Graph or a webhook runs in a thread of its own, one at a time (`Solo`): none
ever holds the loop.

WCH2 (#1150): two concerns in modules of their own, mixed in, nothing changed in what they do: the
dossiers (dossier_tasks.py: the retention, the reads of Azure, the budgets) and the local reads
(local_reads.py: the windows, the verdicts, the drill, the view « Relaxed »).
"""
from __future__ import annotations

import time

from glorfindel.terminal import outside as _outside, say_failure as _say_failure
from glorfindel.watch import passes
from glorfindel.watch.breaker_tasks import BreakerTasks
from glorfindel.watch.config_tasks import ConfigTasks
from glorfindel.watch.dossier_tasks import DossierTasks
from glorfindel.watch.internet_expiry_tasks import InternetExpiryTasks
from glorfindel.watch.local_reads import LocalReads
from glorfindel.watch.log_tasks import LogTasks
from glorfindel.watch.name_tasks import NameTasks
from glorfindel.watch.passes import Solo, interval_s
from glorfindel.watch.probation_tasks import ProbationTasks


class Housekeeping(DossierTasks, LocalReads, LogTasks, NameTasks, BreakerTasks, ConfigTasks, ProbationTasks,
                   InternetExpiryTasks):
    """The watch's periodic tasks and the memory they keep between passes. `emit` hands a
    recovery_complete to its VM's queue; `say_channel` says a line of the runs/ channel."""

    def __init__(self, console, lock, *, dry_run: bool, mode_override, runs_dir, ttl_h: float,
                 emit, say_channel) -> None:
        from glorfindel.actions import AzureConnector
        self.console = console
        self._output_lock = lock
        self.dry_run = dry_run
        self.mode_override = mode_override
        self.runs_dir = runs_dir
        self.ttl_h = ttl_h
        self._emit_recovery = emit
        self._say_channel = say_channel
        self.ttl_connector = AzureConnector(dry_run=dry_run)
        # Reassert isolations/blocks whose rules vanished from Azure (terraform apply on an
        # NSG with inline rules, removal in the portal): re-apply once, then alert only.
        self._reassert_every_s = interval_s("GLORFINDEL_REASSERT_INTERVAL_S")
        self._last_reassert = time.time()
        self._reassert_thread = Solo("reassert")
        self._reassert_seen: dict = {}
        # IR1a: the console's « Verify » on an identity card — the watch reads Graph, read only, and
        # notes « held », « not held » or « unreadable » on the card's thread. In its own thread, one
        # at a time: a Graph that does not answer never stalls the loop.
        self._identity_thread = Solo("identity-checks")
        # REC1 (#668): the recovery of a VM this watch isolated, read on Azure — a restore run from
        # another host (Imladris never restores, SEC17) proven there hands the VM's queue its own
        # recovery_complete. In its own thread, one pass at a time.
        self._recovery_every_s = interval_s("GLORFINDEL_RECOVERY_INTERVAL_S")
        self._last_recovery = 0.0
        self._recovery_thread = Solo("recoveries")
        self._recovery_said: dict = {}
        # LEV2 (#690): the door's facts of each isolated VM — who acted on it by the control plane,
        # and whether they keep their rights — read on Azure and written for its isolation card, for
        # information only: nothing here lifts or holds. Its own thread, one pass at a time; how often
        # each VM is read again is the pass's (GLORFINDEL_DOOR_FACTS_INTERVAL_S, 900 s; 0: off).
        self._door_thread = Solo("door-facts")
        self._door_said: dict = {}
        self._init_dossier()                 # DOS3, DOS4: the dossiers' memory (dossier_tasks.py)
        self._relay_thread = Solo("relay-notices")
        # SEC2c (#1107): the blocks of the exposed zone lifted at 24 h, or once another VM holds the address —
        # read from their entries (a restart keeps the deadline), lifted in a thread of their own.
        self._expiry_thread = Solo("exposed-expiry")
        self._init_internet_expiry()         # BLK1: the Internet's blocks at 7 days, or past 200 (internet_expiry_tasks.py)
        self._init_relaxed()                 # CFG3: the view « Relaxed », its thread (local_reads.py)
        self._init_logs()                    # LOGF1: the logs' freshness, its thread (log_tasks.py)
        self._init_names()                   # SUBN1: the subscriptions' names, their thread (name_tasks.py)
        self._init_breaker()                 # DJA1: the actions held for an incident given back (breaker_tasks.py)
        self._init_probation()               # LEV4: the probations ended at their term (probation_tasks.py)

    # ── TTL and jobs: local, cheap ─────────────────────────────────────────────────────────────

    def _check_ttl(self) -> None:
        """Past the TTL an isolation is escalated, never released (fourth review, Q1)."""
        if self.dry_run:
            return
        from glorfindel.reassert import ttl_alerts
        for a in ttl_alerts(self.ttl_h):
            with self._output_lock:
                self.console.print(f"[yellow]⚠ TTL exceeded[/yellow] — {_outside(a['vm'])} isolated {a['age_h']:.1f}h "
                                   f"(limit {self.ttl_h}h): escalated, NOT released")

    def _reconcile_jobs(self) -> None:
        """Move InProgress snapshot/restore jobs to a terminal state. Without this a
        fire-and-forget job lingers 'InProgress' forever if nobody opens the jobs view
        to --refresh it (a real snapshot sat InProgress for 10 days)."""
        from glorfindel import jobs as _jobs
        if not any(j.get("status") == "InProgress" for j in _jobs.all_jobs()):
            return  # cheap local check — no Azure call when nothing is pending
        for j in _jobs.reconcile_jobs(None if self.dry_run else self.ttl_connector):
            vm_short = j.get("resource_id", "").rsplit("/", 1)[-1]
            self.console.print(f"[dim]Job {_outside(j.get('type'))} {_outside(vm_short)} → "
                               f"{_outside(j.get('status'))}[/dim]")

    # ── the passes, each in its own thread ─────────────────────────────────────────────────────

    def _reassert(self) -> None:
        """Start a reassertion pass in its own thread: a re-application cuts sessions
        through Run Command (up to 300 s) and used to stall the main loop — no new
        signal read, no TTL check, no heartbeat meanwhile (third review, details)."""
        if self.dry_run or self._reassert_every_s <= 0 or getattr(self.ttl_connector, "read_only", False):
            return
        if time.time() - self._last_reassert < self._reassert_every_s:
            return
        if self._reassert_thread.busy():
            return      # the previous pass is still running: never two at once
        self._last_reassert = time.time()
        self._reassert_thread.start(self._reassert_pass)

    def _reassert_pass(self) -> None:
        passes._watch_reassert_pass(self.console, self.ttl_connector, self.mode_override, self._output_lock,
                                    self._reassert_seen)

    def _identity_checks(self) -> None:
        if self.dry_run:
            return
        from glorfindel import escalations as _escs
        if not _escs.identity_checks_requested():
            return                       # cheap local check — no Graph call when nothing waits
        if self._identity_thread.busy():
            return
        self._identity_thread.start(self._identity_run)

    def _identity_run(self) -> None:
        from glorfindel.identity_checks import run_requested
        try:
            for r in run_requested():
                with self._output_lock:
                    self.console.print(f"[dim]Identity check {_outside(r['id'][:8])}: "
                                       f"{_outside(r['verdict'])}[/dim]")
        except Exception as exc:
            _say_failure(self.console, "watch: identity check failed", exc, self._output_lock)

    def _recoveries(self) -> None:
        if self.dry_run or self._recovery_every_s <= 0:
            return
        if time.time() - self._last_recovery < self._recovery_every_s:
            return
        if self._recovery_thread.busy():
            return
        self._last_recovery = time.time()
        self._recovery_thread.start(self._recovery_pass)

    def _door_checks(self) -> None:
        """LEV5 (§4.6): « Verify » on a card lift_door_open — the recoveries' pass run now, which reads the
        door again and notes it on the card; once per request (a cheap local read first, no Azure call)."""
        if self.dry_run or self._recovery_every_s <= 0 or self._recovery_thread.busy():
            return
        from glorfindel import escalations as _escs
        asked = max((str(e.get("door_check_requested")) for e in _escs.door_checks_requested()), default="")
        if asked <= getattr(self, "_door_forced", ""):
            return
        self._door_forced, self._last_recovery = asked, 0.0
        self._recoveries()

    def _recovery_pass(self) -> None:
        passes._watch_recovery_pass(self.console, self.ttl_connector, self._emit_recovery, self._output_lock,
                                    self._recovery_said)

    def _door_facts(self) -> None:
        from glorfindel.door_facts import interval_s as _door_every
        if self.dry_run or _door_every() <= 0:
            return
        if self._door_thread.busy():
            return
        self._door_thread.start(self._door_pass)

    def _door_pass(self) -> None:
        passes._watch_door_pass(self.console, self.ttl_connector, self._output_lock, self._door_said)

    def _relay_notices(self) -> None:
        """JUG2 (#765): every minute, an autonomous action's announcement — and a cut's closure
        (JUG2b) — left to the Discord bot and not posted by it, the bot mute (its heartbeat absent or
        stale) or the notice waiting for 10 min, said by the webhook, once (glorfindel/vm_notices.py,
        ``relay_pass``). JUG2b (#768): in its own thread, one pass at a time — a webhook that does not
        answer never holds this loop (runs/ read, the heartbeat, the reassertion, the TTL, « Verify »)."""
        if self._relay_thread.busy():
            return      # the previous pass is still running: never two at once
        self._relay_thread.start(self._relay_run)

    def _relay_run(self) -> None:
        from glorfindel import vm_notices as _vm_notices
        try:
            said = _vm_notices.relay_pass()
        except Exception as exc:
            _say_failure(self.console, "watch: notice relay failed", exc, self._output_lock)
            return
        if said:
            with self._output_lock:
                self.console.print(f"[yellow]{said} notice(s) sent by the webhook: the Discord bot "
                                   "stays silent (JUG2)[/yellow]")

    def _expire_exposed(self) -> None:
        """SEC2c (#1107): every minute, the blocks of the exposed zone due — their 24 h past, or the address
        held by another VM — lifted and said (glorfindel/exposed_blocks.py); a lift that fails, tried again
        at the next pass. A cheap local read first: no thread, no Azure call when none is recorded."""
        from glorfindel import exposed_blocks
        if self.dry_run or self._expiry_thread.busy() or not exposed_blocks.marked():
            return
        self._expiry_thread.start(self._expiry_run)

    def _expiry_run(self) -> None:
        from glorfindel import exposed_blocks
        try:
            report = exposed_blocks.expiry_pass(self.ttl_connector)
        except Exception as exc:
            _say_failure(self.console, "watch: exposed-zone block expiry failed", exc,
                         self._output_lock)
            return
        for r in report:
            if r["outcome"] in ("lifted", "failed"):
                with self._output_lock:
                    self.console.print(f"[yellow]Exposed zone: {_outside(r['ip'])} on {_outside(r['vm'])} → "
                                       f"{r['outcome']}[/yellow] ({_outside(r['why'])})")
