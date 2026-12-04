"""LEV4 (#690; docs/design/levee-probation.md §6.4): `glorfindel probation status | end | extend` — out of
glorfindel/cli.py (its ceiling, WCH1).

`status` reads the probations, local only. `end` finishes one now: its ports rule taken off and read gone,
the state cleared, traced in the operator's journal — ending is no lift (the VM is in service already), and
the only way out of a suspended probation without a new one. `extend` moves ``ends_at`` later, traced too.
"""
from __future__ import annotations

import json

import click


def _cli():
    from glorfindel import cli
    return cli


def _vm(resource_id: str) -> str:
    rid = _cli()._resolve_resource_id(resource_id)
    if "/" not in rid:
        raise click.ClickException(f"{resource_id}: no isolation, block or discovery found — provide its ARM ID")
    return rid


@click.group("probation")
def probation_group():
    """The probation after a lift (LEV4): its state, its end now, its extension."""


@probation_group.command("status")
@click.argument("resource_id", required=False)
@click.option("--json", "as_json", is_flag=True, help="The states as JSON (ids included: this terminal only).")
def probation_status(resource_id: str | None, as_json: bool):
    """The probations, or one VM's: until when, its ports rule, its reisolations, the original disks."""
    from glorfindel import probation
    c = _cli()
    if resource_id:
        state = probation.load(_vm(resource_id))
        states, unreadable = ([state] if state else []), bool(state and state.get("status") == probation.UNREADABLE)
    else:
        states, unreadable = probation.recorded()
    if as_json:
        click.echo(json.dumps({"probations": states, "unreadable": unreadable}, indent=1, default=str))
        return
    if not states:
        c.console.print("No probation." + (" [yellow]A probation state can't be read: held as in probation."
                                            "[/yellow]" if unreadable else ""))
        return
    for s in states:
        rid = str(s.get("resource_id") or "")
        c.console.print(f"  {c._esc_markup(c._vm_said(rid))}: {c._esc_markup(probation.said(s))}")
        if s.get("reisolations"):
            c.console.print(f"    reisolated {int(s['reisolations'])} time(s) during it")
        if s.get("original_disks"):
            c.console.print("    original disks, evidence — do not delete: "
                            + c._esc_markup(", ".join(s["original_disks"])))
    if unreadable:
        c.console.print("[yellow]A probation state can't be read: held as in probation.[/yellow]")


@probation_group.command("end")
@click.argument("resource_id")
@click.option("--yes", is_flag=True, help="Skip the prompt (the VM's name typed).")
def probation_end(resource_id: str, yes: bool):
    """End a VM's probation now: its ports rule taken off and read gone, the state cleared (traced)."""
    from glorfindel import probation
    from glorfindel.actions import AzureConnector
    from glorfindel.probation_end import end_one
    c = _cli()
    rid = _vm(resource_id)
    state = probation.load(rid)
    if not state:
        c.console.print("[yellow]No probation on this VM.[/yellow]")
        return
    name = rid.rstrip("/").rsplit("/", 1)[-1]
    c.console.print(f"  Resource : {c._esc_markup(c._vm_said(rid))}\n  {c._esc_markup(probation.said(state))}")
    if not yes and click.prompt("Type the VM's name to end its probation", default="", show_default=False) != name:
        c.console.print("Aborted: the name typed is not the VM's.")
        return
    try:
        out = end_one(AzureConnector(dry_run=False), rid, by="cli")
    except TimeoutError as exc:
        raise click.ClickException(f"another write of this VM runs: nothing done ({str(exc)[:160]})")
    c._record_manual_action("end_probation", rid, {k: out.get(k) for k in ("status", "removed", "failed")})
    if out["status"] == "ended":
        c.console.print("[green]✓ Probation ended[/green] (traced): " + c._esc_markup(
            ", ".join(out.get("removed") or []) or "no ports rule was placed"))
        return
    raise click.ClickException(f"probation not ended ({out['status']}): "
                               + c._esc_markup("; ".join(out.get("failed") or [])[:300]))


@probation_group.command("extend")
@click.argument("resource_id")
@click.option("--hours", "more", type=float, required=True, help="Hours added to its end (from now when past).")
def probation_extend(resource_id: str, more: float):
    """Move a VM's probation end later (traced)."""
    from glorfindel import probation
    c = _cli()
    rid = _vm(resource_id)
    try:
        state = probation.extend(rid, more)
    except (OSError, ValueError) as exc:
        raise click.ClickException(f"probation not extended: {c._esc_markup(str(exc))[:200]}")
    c._record_manual_action("extend_probation", rid, {"status": "extended", "ends_at": state["ends_at"]})
    c.console.print(f"[green]✓ Extended[/green] (traced): {c._esc_markup(probation.said(state))}")
