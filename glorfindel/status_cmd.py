"""`glorfindel status` — DJA1 (#1307): the state of the autonomous response, as the watch's files say it, read
only. Today the breaker of the actions (glorfindel/action_breaker.py): armed and its count, tripped and since
when, what was given back and when it re-arms, or its state unreadable — said as tripped, never as armed.
"""
from __future__ import annotations

import json

import click
from rich.console import Console
from rich.markup import escape


@click.command("status")
@click.option("--json", "as_json", is_flag=True, help="The breaker's view, in JSON.")
def status(as_json: bool) -> None:
    """The state of the autonomous response: the breaker of the actions (DJA1) — one line a count, the real
    and the exercises. Never fails: a view that cannot be told is said so."""
    from glorfindel import action_breaker
    view = action_breaker.view()
    if as_json:
        click.echo(json.dumps(view, ensure_ascii=False, sort_keys=True, default=str))
        return
    out = Console()
    try:
        envs = view.get("envelopes") or {}
        for name, line in zip(action_breaker.ENVELOPES, action_breaker.said_lines(view)):
            tone = "green" if (envs.get(name) or {}).get("state") == "armed" else "bold red"
            out.print(f"[{tone}]{escape(line)}[/{tone}]")
        for line in action_breaker.steps(view):
            out.print(f"  [dim]{escape(line)}[/dim]")
    except Exception as exc:
        out.print(f"[bold red]action breaker: not told ({escape(type(exc).__name__)}) — held as tripped[/bold red]")
