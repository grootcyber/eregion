"""LEV3 (#690): `glorfindel door` and `glorfindel lift-hold` — out of glorfindel/cli.py (its ceiling, WCH1).

`door` (LEV2) reads who acted on a VM by the control plane, and their rights, read only. `lift-hold`
sets, clears or lists the holds of the lift after a restore (glorfindel/lift_holds.py): a hold only adds a
guard; its clearing is a HUMAN's gesture, traced in the operator's journal — the watch never clears one,
the bot never does, and a hold never expires (Q15).
"""
from __future__ import annotations

import json

import click


def _cli():
    from glorfindel import cli
    return cli


@click.command("door")
@click.argument("resource_id")
@click.option("--days", type=click.FloatRange(0.01, 90.0), default=7.0, show_default=True,
              help="How far back the activity log is read (90 days at most: its retention).")
@click.option("--json", "as_json", is_flag=True, help="The facts as JSON (ids included: this terminal only).")
def door(resource_id: str, days: float, as_json: bool):
    """Who acted on a VM by the control plane, and whether they keep their rights — READ ONLY, under
    this host's identity (LEV2, #690). Nothing is written, on Azure or here; nothing lifts or holds.
    On Imladris, the reads its Reader can make (H1, H2: docs/banc-lev2.md)."""
    from datetime import datetime, timedelta, timezone
    from glorfindel.actions import AzureConnector
    c = _cli()

    resource_id = c._resolve_resource_id(resource_id)
    if "/" not in resource_id:
        raise click.ClickException(f"{resource_id}: no isolation, block or discovery found — provide its ARM ID")
    from glorfindel.actions import _load_isolation_state
    connector = AzureConnector(dry_run=False)
    now = datetime.now(timezone.utc)
    iso = _load_isolation_state(resource_id) or {}
    try:
        seen = connector.observed_actors(resource_id, (now - timedelta(days=days)).isoformat(), until=now.isoformat(),
                                         disks=((iso.get("disks_at_isolation") or {}).get("ids") or ()),
                                         rules_at_isolation=iso.get("nsg_rules_at_isolation") or None)
        reading: dict = {}
        for a in seen.get("actors") or []:
            a["rights"] = connector.observed_rights(a.get("ids") or [], resource_id, scopes=seen.get("scopes") or (),
                                                    reading=reading)
        seen["rights_reads"] = [r for v in reading.values() for r in (getattr(v, "reads", None) or [])]
        if not seen.get("actors"):      # H1, H2: the rights read even with nobody, the VM's scopes
            probe = connector.observed_rights([], resource_id, scopes=seen.get("scopes") or (), reading=reading)
            seen["rights_reads"] = probe.get("reads") or []
    except Exception as exc:            # an answer of a shape not read: said in a sentence, never a trace
        raise click.ClickException(f"Cannot read the gate: {c._esc_markup(c._ids_masked(exc))[:240]}")
    if as_json:
        click.echo(json.dumps(seen, indent=1, default=str))
        return
    c.console.rule("[bold]Glorfindel — the gate (read-only, for information)[/bold]")
    c.console.print(f"  {c._esc_markup(resource_id.rsplit('/', 1)[-1])} · {seen.get('since')} → {seen.get('until')} "
                  f"· [bold]{seen.get('verdict')}[/bold]")
    for w in seen.get("unreadable") or []:
        c.console.print(f"  [orange1]unreadable[/orange1]: {c._esc_markup(c._ids_masked(w))}")
    for a in seen.get("actors") or []:
        r = a.get("rights") or {}
        c.console.print(f"  · {c._esc_markup(', '.join(a.get('ids') or []))} {c._esc_markup(a.get('role') or '')} "
                      f"— permissions [bold]{r.get('verdict')}[/bold]")
        for g in a.get("gestures") or []:
            c.console.print(f"      {g['at']} {c._esc_markup(g['operation'])} ({g['kind']}, {c._esc_markup(g['status'])})"
                            + (f" — {c._esc_markup(g['why'])}" if g.get("why") else ""))   # ISO14: by what it held
        for w in [*(r.get("unreadable") or []), *(r.get("notes") or [])]:     # LEV3: « no PIM license » said
            c.console.print(f"      {c._esc_markup(c._ids_masked(w))}")
    for r in seen.get("reads") or []:
        c.console.print(f"  read {r.get('how')} {r.get('what')}: "
                      + (f"[red]{c._esc_markup(c._ids_masked(r['error']))}[/red]" if r.get("error") else
                         f"{r.get('pages')} page(s), {r.get('events')} event(s)"))
    for r in seen.get("rights_reads") or []:
        c.console.print(f"  permissions {r.get('what')} on {c._esc_markup(c._ids_masked(r.get('scope')))}: "
                      + (f"[red]{c._esc_markup(c._ids_masked(r['error']))}[/red]" if r.get("error") else
                         f"{r.get('items')} read, including {r.get('inherited')} from another scope"))


@click.group("lift-hold")
def lift_hold_group():
    """The holds of the lift after a restore (LEV3): a VM held stays in quarantine until a human lifts it."""


def _vm(resource_id: str) -> str:
    rid = _cli()._resolve_resource_id(resource_id)
    if "/" not in rid:
        raise click.ClickException(f"{resource_id}: no isolation, block or discovery found — provide its ARM ID")
    return rid


@lift_hold_group.command("set")
@click.argument("resource_id")
@click.option("--why", default="", help="One line: why the VM is kept in quarantine.")
@click.option("--yes", is_flag=True, help="Skip confirmation prompt.")
def lift_hold_set(resource_id: str, why: str, yes: bool):
    """Keep this VM in quarantine after its restore: the watch never lifts it while the hold is there."""
    from glorfindel import lift_holds
    c = _cli()
    rid = _vm(resource_id)
    c.console.print(f"  Resource : {c._esc_markup(c._vm_said(rid))}")
    if not yes and not click.confirm("Hold the lift of this VM?", default=False):
        c.console.print("Aborted.")
        return
    try:
        rec = lift_holds.set_hold(rid, by="cli", why=why)
    except (OSError, ValueError) as exc:
        raise click.ClickException(f"hold not written: {c._esc_markup(str(exc))[:200]}")
    c._record_manual_action("hold_lift", rid, {"status": "held", "at": rec["at"]})
    c.console.print("[green]✓ Lift held:[/green] the watch keeps the quarantine until a human lifts it.")


@lift_hold_group.command("clear")
@click.argument("resource_id")
@click.option("--yes", is_flag=True, help="Skip the prompt (the VM's name typed).")
def lift_hold_clear(resource_id: str, yes: bool):
    """A human's gesture, traced: the hold removed — the watch's next pass applies the rule of the lift."""
    from glorfindel import lift_holds
    c = _cli()
    rid = _vm(resource_id)
    name = rid.rstrip("/").rsplit("/", 1)[-1]
    c.console.print(f"  Resource : {c._esc_markup(c._vm_said(rid))}")
    if not yes and click.prompt("Type the VM's name to clear its hold", default="", show_default=False) != name:
        c.console.print("Aborted: the name typed is not the VM's.")
        return
    try:
        rec = lift_holds.clear_hold(rid)
    except (OSError, ValueError) as exc:
        raise click.ClickException(f"hold not cleared: {c._esc_markup(str(exc))[:200]}")
    if rec is None:
        c.console.print("[yellow]No hold on this VM.[/yellow]")
        return
    c._record_manual_action("clear_lift_hold", rid, {"status": "cleared", "held_since": rec.get("at", ""),
                                                     "held_by": rec.get("by", "")})
    c.console.print("[green]✓ Hold cleared[/green] (traced): the watch applies the rule at its next pass.")


@lift_hold_group.command("list")
@click.option("--json", "as_json", is_flag=True)
def lift_hold_list(as_json: bool):
    """The holds of the lift, and who set them."""
    from glorfindel import lift_holds
    c = _cli()
    holds = lift_holds.all_holds()
    if as_json:
        click.echo(json.dumps(holds, indent=1))
        return
    if not holds:
        c.console.print("No lift hold.")
    for h in holds:
        c.console.print(f"  {c._esc_markup(str(h.get('resource_id') or '?').rsplit('/', 1)[-1])} · {h.get('at') or '?'} "
                        f"· {c._esc_markup(str(h.get('by') or '?'))} {c._esc_markup(str(h.get('why') or ''))}")
