"""The breaker of the actions in the watch's housekeeping — DJA1 (#1307): the actions it held for an incident
a human gave back run (glorfindel/action_breaker.py, `replay_pass`).

Every few seconds (with « Verify »), a cheap local read first: nothing given back, nothing started. Then a
pass in a thread of its own, one at a time (`Solo`): an Azure that does not answer never holds the loop.
Never in dry-run, never with read-only credentials. A mixin of `Housekeeping`: it reads its console, its
lock, its dry-run and its connector.
"""
from __future__ import annotations

from glorfindel.terminal import outside as _outside, say_failure as _say_failure
from glorfindel.watch.passes import Solo


class BreakerTasks:
    """The breaker's part of `Housekeeping`."""

    def _init_breaker(self) -> None:
        self._breaker_thread = Solo("action-breaker")

    def _say_breaker(self, line: str) -> None:
        with self._output_lock:
            self.console.print(f"[bold yellow]{_outside(line)}[/bold yellow]")

    def _breaker_replay(self) -> None:
        """DJA1: the cards held for an incident given back, run in their own thread — nothing given back,
        nothing started."""
        from glorfindel import action_breaker
        if (self.dry_run or getattr(self.ttl_connector, "read_only", False) or self._breaker_thread.busy()
                or not action_breaker.given_back()):
            return
        self._breaker_thread.start(self._breaker_run)

    def _breaker_run(self) -> None:
        from glorfindel import action_breaker
        try:
            action_breaker.replay_pass(self.ttl_connector, say=self._say_breaker)
        except Exception as exc:
            _say_failure(self.console, "watch: action breaker, replay failed", exc, self._output_lock)
