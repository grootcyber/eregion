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
    """The state of the autonomous response: the breaker of the actions (DJA1)."""
    from glorfindel import action_breaker
    view = action_breaker.view()
    if as_json:
        click.echo(json.dumps(view, ensure_ascii=False, sort_keys=True))
        return
    tone = "green" if view["state"] == "armed" else "bold red"
    Console().print(f"[{tone}]{escape(action_breaker.said(view))}[/{tone}]")
    for line in action_breaker.steps(view):
        Console().print(f"  [dim]{escape(line)}[/dim]")
