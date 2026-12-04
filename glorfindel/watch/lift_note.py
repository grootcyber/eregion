"""What the watch says at its start of the lift after a restore — INJ1 (#1586).

LEV3 proves that a restore follows an exercise by Orodruin's gestures on the VM inside a window of its
channel, Orodruin known by GLORFINDEL_INJECTOR_PRINCIPALS (glorfindel/response/lift.py,
`injector_principals`). Empty, no exercise is ever proven: every restore follows the rule of a real incident.
Nothing breaks, nothing changes — said once, at the start, so that a bench run never waits on a proof the
watch could not make. Never in a dry run (nothing is lifted there).
"""
from __future__ import annotations

from glorfindel.response.lift import injector_principals

NOTE = ("GLORFINDEL_INJECTOR_PRINCIPALS empty — no exercise is ever proven, every restore follows the rule "
        "of a real incident (make orodruin-principal, docs/operations.md)")


def injector_note() -> str:
    """The line said at the start when Orodruin's identity is unknown to the watch; "" when it is known."""
    return "" if injector_principals() else NOTE


def say_injectors(console, dry_run: bool) -> None:
    """INJ1: the line, once, at the start — never in a dry run."""
    if dry_run:
        return
    if note := injector_note():
        console.print(f"[yellow]Lift after a restore: {note}[/yellow]")
