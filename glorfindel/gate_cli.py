"""PRT3 (#1308): `glorfindel exception` — the exceptions of the gate the watch proposed, answered by hand (accept,
refuse) or listed; and what `glorfindel report` says of the detections they set aside. Out of glorfindel/cli.py
(its ceiling, WCH1). Only the answer is written, on the proposal's card (`escalations.answer_exception`): the
watch takes it at its next pass, and writes the exception in its own state (glorfindel/gate_exceptions.py).
"""
from __future__ import annotations

import click
from rich.console import Console
from rich.markup import escape as _esc_markup

console = Console()


def _shown(text) -> str:
    """A text from a log line (an account, a command) or a card: printable only, no markup."""
    return _esc_markup("".join(c for c in str(text) if c.isprintable()))


@click.group("exception")
def exception_group():
    """The gate's exceptions (PRT3): proposed after three false alarms, accepted for seven days."""


def _answer(card: str, accept: bool, note: str) -> None:
    from glorfindel import escalations
    try:
        e = escalations.answer_exception(card, accept, note)
    except (KeyError, ValueError) as exc:
        raise click.ClickException(str(exc).strip("'"))
    p = e["gate_exception"]
    console.print(f"Exception {_shown(p['answer'])} — rule {_shown(p.get('rule'))}, account {_shown(p.get('account') or '—')}, "
                  f"command {_shown(p.get('command') or '—')}. The watch takes it at its next pass (about a minute)"
                  + (": seven days from then." if accept else "."))


@exception_group.command("accept")
@click.argument("card")
@click.option("--note", default="", help="Why, kept on the card.")
def accept(card: str, note: str):
    """Accept the exception proposed on CARD (its id, or its first 6 characters or more)."""
    _answer(card, True, note)


@exception_group.command("refuse")
@click.argument("card")
@click.option("--note", default="", help="Why, kept on the card.")
def refuse(card: str, note: str):
    """Refuse the exception proposed on CARD: nothing changes; proposed again after three new false alarms."""
    _answer(card, False, note)


@exception_group.command("list")
def listed():
    """The live exceptions, what each set aside, and the last ends."""
    from glorfindel import gate_exceptions
    v = gate_exceptions.view()
    if v.get("error"):
        console.print(f"[yellow]{_shown(v['error'])}[/yellow]")
        return
    console.print(f"Set aside since {_shown(str(v.get('since') or '')[:19])}: [bold]{int(v['total'])}[/bold] · "
                  f"{int(v['proposals'])} proposal(s) waiting for an answer")
    for rid, vm in sorted(v["vms"].items()):
        console.print(f"  {_shown(vm.get('name') or rid)}: {_shown(vm['said'])}")
    for p in v.get("waiting") or []:
        console.print(f"  proposed, card {_shown(str(p.get('card') or '')[:8])}: {_shown(p.get('rule'))} on "
                      f"{_shown(str(p.get('vm') or '').rsplit('/', 1)[-1])} — account {_shown(p.get('account') or '—')}, "
                      f"command {_shown(p.get('command'))}: glorfindel exception accept <card>, or "
                      "glorfindel exception refuse <card>")
    for x in v["ended"]:
        console.print(f"[dim]  ended {_shown(str(x.get('ended_at') or '')[:16])}: {_shown(x.get('rule'))} on "
                      f"{_shown(str(x.get('vm') or '').rsplit('/', 1)[-1])} — "
                      f"{_shown(gate_exceptions.WHY_SAID.get(x.get('why'), x.get('why')))}[/dim]")


def print_set_aside(g: dict) -> None:
    """`glorfindel report`: the detections the accepted exceptions set aside in the period — never silent."""
    if g.get("error"):
        console.print(f"[yellow]Gate exceptions (PRT3): {_shown(g['error'])}[/yellow]")
    broken = ", ".join(f"{_shown(k)} {v}" for k, v in sorted(g["broken"].items())) or "none"
    head = (f"Set aside by an accepted exception (PRT3): [bold]{g['set_aside']}[/bold] · {g['live']} live · "
            f"proposed {g['proposed']}, accepted {g['accepted']}, refused {g['refused']}, expired {g['expired']}, "
            f"broken {broken}")
    console.print(head)
    if g["set_aside"]:
        console.print("  per VM: " + ", ".join(f"{_shown(k.rsplit('/', 1)[-1])} ({_shown(k)}) {v}"
                                               for k, v in sorted(g["by_vm"].items()))
                      + " · per rule: " + ", ".join(f"{_shown(k)} {v}" for k, v in sorted(g["by_rule"].items())))
    if g.get("journal_from"):
        console.print(f"[dim]  journal from {_shown(g['journal_from'][:19])} (~/.glorfindel/gate_exceptions.jsonl)[/dim]")
