"""The probation's end in the watch's housekeeping — LEV4 (#690; docs/design/levee-probation.md §6.4): every
probation past its ``ends_at`` ended (glorfindel/probation_end.py, `end_pass`), its ports rule taken off.

A cheap local read first: nothing due, nothing started. Then a pass in a thread of its own, one at a time
(`Solo`): an Azure that does not answer never holds the loop. Never in dry run, never with read-only
credentials. What fails is said once until it changes, and tried again at the next pass. A mixin of
`Housekeeping`: it reads its console, its lock, its dry run and its connector.
"""
from __future__ import annotations

from glorfindel.terminal import outside as _outside, say_failure as _say_failure
from glorfindel.watch.passes import Solo


class ProbationTasks:
    """The probation's part of `Housekeeping`."""

    def _init_probation(self) -> None:
        self._probation_thread = Solo("probation-end")
        self._probation_said: dict = {}

    def _probation_ends(self) -> None:
        """LEV4: the probations due, ended in their own thread — nothing due, nothing started."""
        from glorfindel import probation
        if self.dry_run or getattr(self.ttl_connector, "read_only", False) or self._probation_thread.busy():
            return
        if not probation.due():
            return
        self._probation_thread.start(self._probation_run)

    def _probation_run(self) -> None:
        from glorfindel.probation_end import end_pass
        try:
            report = end_pass(self.ttl_connector)
        except Exception as exc:
            _say_failure(self.console, "watch: probation end failed", exc, self._output_lock)
            return
        for r in report:
            if r["outcome"] != "ended" and self._probation_said.get(r["vm"]) == r["detail"]:
                continue
            self._probation_said[r["vm"]] = r["detail"]
            colour = "green" if r["outcome"] == "ended" else "yellow"
            with self._output_lock:
                self.console.print(f"[{colour}]probation {_outside(r['vm'])} → {r['outcome']}[/{colour}] "
                                   f"{_outside(r['detail'])}")
