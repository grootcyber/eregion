"""The local reads of the watch's housekeeping — WCH2 (#1150): out of glorfindel/watch/housekeeping.py,
nothing changed in what each does, says, or when.

Every minute, nothing here reaches Azure: the exercise windows (SEC14) and what runs/ holds out of its
writers' places (SEC18), the verdicts proposed (VP1), the enquiry's learning (ENQ6a), the drill of the week
judged (DRL1b), and the view « Relaxed » (CFG3), that one in a thread of its own. A mixin of `Housekeeping`: it reads its console, its
lock, its runs/, its --mode and its runs/ channel.
"""
from __future__ import annotations

from glorfindel.terminal import outside as _outside, say_failure as _say_failure
from glorfindel.watch.passes import Solo


class LocalReads:
    """The local part of `Housekeeping`: the windows, the verdicts, the drill, the view « Relaxed »."""

    def _init_relaxed(self) -> None:
        # CFG3 (#1139): the view « Relaxed », computed in a thread of its own; its lines said once, at the start.
        self._relaxed_thread = Solo("relaxed-view")
        self._relaxed_said = False

    def _observe_windows(self) -> None:
        """SEC14 (V-20): the windows read every minute — a window written on this host is
        written down in the watch's own state within a minute, and bounded by that moment
        (eregion_core/exercise.py, ``observe``). SEC18: and what runs/ holds out of its writers'
        places, said once (``runs_layout.say_strays``)."""
        from eregion_core import exercise as _exercise, runs_layout as _layout
        _exercise.observe()
        _layout.say_strays(self.runs_dir, lambda text: self._say_channel(f"Unexpected entry in runs/: {text}"))

    def _propose_verdicts(self) -> None:
        """VP1 (#615): every minute, the exercise cards of the week still to judge, held to what the
        drill of the week expected (its copy and its expectations in this image, Orodruin's status,
        the run's report, the window) — a verdict proposed on the expected one, why not on the others
        (glorfindel/proposed_verdict.py). Never a verdict given; the decision never reads it."""
        from glorfindel import proposed_verdict
        # VP1b: a card the pass cannot assess is skipped and said once, here — the others still proposed.
        proposed_verdict.refresh(self.runs_dir, say=lambda text: self._say_channel(f"Proposed verdict: {text}"))

    def _gate_exceptions(self) -> None:
        """PRT3 (#1308): every minute, the gate's exceptions — those at their seven days ended, the answers
        given on their cards taken, one proposed where three « False alarm » verdicts stand on one VM, rule and
        motif (glorfindel/gate_exceptions.py). Local; written by the watch alone, in its state."""
        from glorfindel import gate_exceptions
        gate_exceptions.refresh(dry_run=self.dry_run, say=lambda text: self._say_channel(f"Exceptions: {text}"))

    def _learn(self) -> None:
        """ENQ6a (#1312): every minute, the verdicts per hypothesis, the cards' verdicts, the bench's
        confirmed verdicts (VP1) and the dossiers' facts reported in the enquiry's base, appended and never
        rewritten; the lessons that relax proposed (glorfindel/enquiry/apprentissage.py). Local files only;
        what the model is shown stays the seed. Never in --dry-run (the base is the watch's own state)."""
        if self.dry_run:
            return
        from glorfindel.enquiry import apprentissage
        done = apprentissage.passe()
        if done["cartes"] or done["fermees"]:
            with self._output_lock:
                self.console.print(f"[dim]Enquiry: {len(done['cartes'])} lesson(s) that relax proposed on a "
                                   f"card (to accept, narrow and dated), {len(done['fermees'])} closed, their "
                                   "verdicts withdrawn[/dim]")

    def _calibrate(self) -> None:
        """CAL1 (#1323): every minute, the threshold learned per action from the verdicts and the bench
        (glorfindel/learned_threshold.py): a lowering the table holds proposed on a card, one no longer held
        closed, and a raise — applied alone by `decide` — said when it changes. Local files only; the model
        sees nothing of it. Never in --dry-run (the cards are the watch's own state)."""
        if self.dry_run:
            return
        from glorfindel import learned_threshold
        done = learned_threshold.passe()
        raised = done["remontes"]
        lines = [f"Learned threshold: {a} raised alone to {learned_threshold.pct(v)} (its verdicts past its target)"
                 for a, v in sorted(raised.items()) if getattr(self, "_raised_said", {}).get(a) != v]
        lines += [f"Learned threshold: {a} back to the base" for a in sorted(getattr(self, "_raised_said", {}))
                  if a not in raised]
        self._raised_said = dict(raised)
        unwritten = done.get("unwritten") or {}           # CAL1b: a raise the pass could not keep, said once
        lines += [f"Learned threshold: {a}'s last raise could not be kept on disk — {why}"
                  for a, why in sorted(unwritten.items()) if getattr(self, "_unwritten_said", {}).get(a) != why]
        self._unwritten_said = dict(unwritten)
        if done["cartes"] or done["fermees"]:
            lines.append(f"Learned threshold: {len(done['cartes'])} lowering(s) proposed on a card (to accept), "
                         f"{len(done['fermees'])} closed, no longer held by the verdicts")
        if lines:
            with self._output_lock:
                for line in lines:
                    self.console.print(f"[dim]{_outside(line)}[/dim]")

    def _judge_drill(self) -> None:
        """DRL1b (#613): every minute, the drill of the week judged — its last occurrence's verdict,
        the absence alarm, by the code over what this host pulled (glorfindel/drill_watch.py), kept for
        the bot and the console. Never the model; the decision never reads it."""
        from glorfindel import drill_watch
        drill_watch.refresh(self.runs_dir)

    def _publish_relaxed(self) -> None:
        """CFG3 (#1139): every minute, the view « Relaxed » — what glorfindel-config.yaml relaxes, classed by
        CFG4's pure function — written in the watch's own directory (glorfindel/relaxed.py): local, no
        Azure call, computed again only when what it reads changed. In a thread of its own, one pass at a
        time: classing a long file takes seconds, never the loop's (« Verify », IR1a). The console reads it
        there, read-only; it never computes nor writes it."""
        if self._relaxed_thread.busy():
            return
        self._relaxed_thread.start(self._relaxed_run)

    def _relaxed_run(self) -> None:
        from glorfindel import relaxed
        try:
            view = relaxed.publish(mode_override=self.mode_override)
        except Exception as exc:
            _say_failure(self.console, "watch: could not write the “Relaxed” view (runs/glorfindel/config/)", exc,
                         self._output_lock)
            return
        if self._relaxed_said:
            return
        self._relaxed_said = True            # §6: said once, at the start — its lines, bounded, escaped
        style = {"info": "[dim]{}[/dim]", "line": "[dim]  · {}[/dim]", "warn": "[yellow]⚠ {}[/yellow]"}
        with self._output_lock:
            for level, text in relaxed.start_lines(view):
                self.console.print(style[level].format(_outside(text)))
