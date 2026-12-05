"""The expiry of the blocks of the Internet in the watch's housekeeping — BLK1 (#1479): every minute, each
block of an Internet address 7 days without a detection of it, or past its NSG's cap of 200, lifted and said
(glorfindel/internet_blocks.py, `expiry_pass`).

A cheap local read first: no block recorded, nothing started (the exposed zone's counted: they fill an
NSG's cap, BLK1c). Then a pass in a thread of its own, one at a time (`Solo`): an Azure that does not
answer never holds the loop. Never in dry run, never with read-only credentials (nothing could be lifted).
What holds the pass (a store unreadable) is said once until it changes, as a lift held on one block
(glorfindel/internet_lift.py). A mixin of `Housekeeping`: it reads its console, its lock, its dry run and
its connector.
"""
from __future__ import annotations

from glorfindel.terminal import outside as _outside, say_failure as _say_failure
from glorfindel.watch.passes import Solo


class InternetExpiryTasks:
    """The Internet blocks' expiry, part of `Housekeeping`."""

    def _init_internet_expiry(self) -> None:
        self._internet_thread = Solo("internet-expiry")
        self._internet_held = ""

    def _expire_internet(self) -> None:
        """BLK1: the blocks of the Internet due, lifted in their own thread — no block recorded, nothing started."""
        from glorfindel import internet_blocks
        if self.dry_run or getattr(self.ttl_connector, "read_only", False) or self._internet_thread.busy():
            return
        if not internet_blocks.recorded():
            return
        self._internet_thread.start(self._internet_run)

    def _internet_run(self) -> None:
        from glorfindel import internet_blocks
        try:
            report = internet_blocks.expiry_pass(self.ttl_connector)
        except Exception as exc:
            _say_failure(self.console, "watch: Internet block expiry failed", exc, self._output_lock)
            return
        held = " ; ".join(r["why"] for r in report if r["kind"] == "held")
        if held and held != self._internet_held:
            with self._output_lock:
                self.console.print(f"[yellow]Internet blocks: held[/yellow] ({_outside(held)})")
        self._internet_held = held
        for r in report:
            if r["outcome"] in ("lifted", "failed") or (r["outcome"] == "held" and r.get("new")):
                with self._output_lock:
                    self.console.print(f"[yellow]Internet block: {_outside(r['ip'])} on {_outside(r['vm'])} → "
                                       f"{r['outcome']}[/yellow] ({_outside(r['why'])})")
