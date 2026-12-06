"""CFG5 (#1319): the watch's pass on its configuration (glorfindel/config_applied.py) — at its start, before
anything reads the configuration, then every minute: a change no writer noted seen, said and written in the
history (``outside``); behind EREGION_CONFIG_QUEUE=1, what relaxes held until confirmed, what tightens applied;
the RulePoller and the PostureChecker (its posture exclusions, its vault; EXC3) told when the applied configuration
changes. Local reads only, never Azure.
"""
from __future__ import annotations

from rich.markup import escape as _esc_markup

from glorfindel.terminal import say_failure as _say_failure


def _sayer(console, lock=None):
    def say(text: str) -> None:
        line = f"[cyan]{_esc_markup(str(text))}[/cyan]"
        if lock is None:
            console.print(line)
        else:
            with lock:
                console.print(line)
    return say


def start_config(console) -> dict | None:
    """The first pass, before the agent reads its autonomy: the applied configuration adopted (the first
    reading, or the last one applied, or the prudent default when it was lost). Then the watch's mount said: the
    queue on, a file it cannot write refuses every mode the console asks (FS1f); then CFG5's flag."""
    from eregion_core import action_queue as aq
    from glorfindel import config_applied, config_requests
    say = _sayer(console)
    try:
        state = config_applied.reconcile(say=say)
    except Exception as exc:          # the watch goes on, its configuration read from the file as before
        _say_failure(console, "configuration: the applied configuration could not be written", exc)
        return None
    if aq.enabled():                   # FS1f: the mode asked through the queue whenever it is on
        path = config_applied.config_file() or config_requests.config_path()
        if not config_requests.writable(path):
            console.print(f"[bold red]⚠ the watch cannot write {_esc_markup(str(path))}[/bold red] — every "
                          "mode the console asks is refused until it is mounted read-write "
                          "(EREGION_CONFIG_WATCH_MOUNT=rw, its default; docs/operations.md)")
    if aq.config_queue_enabled():
        console.print("[dim]Configuration: asked through the signed queue, written by the watch alone; what "
                      "relaxes held until confirmed (runs/glorfindel/config/)[/dim]")
    return state


class ConfigTasks:
    """Mixed in the watch's Housekeeping: ``_reconcile_config`` every minute."""

    def _reconcile_config(self) -> None:
        from glorfindel import config_applied
        config_applied.reconcile(say=_sayer(self.console, self._output_lock))
