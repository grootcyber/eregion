"""`glorfindel rules reliability` — DET1 (#1518): the measure of reliable detection on the targeted VMs
(glorfindel/detection_reliability.py), read from the watch's own files; `--live` adds one read of Log
Analytics per table a VM sends itself (Perf, Syslog), the only way to say that a VM — not the workspace —
is fed. Read-only: no model, no action, nothing written. Exit 0 reliable, 3 unknown only, 1 otherwise.
"""
from __future__ import annotations

import json
import time

import click

from glorfindel.terminal import GlorfindelConsole, outside

_TONE = {"reliable": "green", "watched": "green", "unknown": "yellow", "off": "dim", "set_aside": "dim",
         "blind": "bold red", "nothing": "bold red"}


def gather(rules_file: str | None, *, live: bool, fresh_h: float, names, timeout_s: float,
           now: float | None = None, client_for=None) -> dict:
    """Read what the watch wrote (its rules as it loads them, its discovery, its rules' state, its
    freshness, its cards), then — with `live` — each VM's own lines; and measure."""
    from glorfindel import detection_reliability as det
    from glorfindel import escalations, log_freshness
    from glorfindel.config import ConfigError, load_glorfindel_config
    from glorfindel.detection_rules import _load_status, load_config
    from glorfindel.discovery import AssetRegistry

    now = time.time() if now is None else now
    if not rules_file:
        return {"schema": det.SCHEMA, "load_error": "detection_rules.yaml not found (--rules PATH)"}
    try:
        gcfg = load_glorfindel_config()
        cfg = load_config(rules_file, glorfindel_cfg=gcfg)
    except ConfigError:
        return {"schema": det.SCHEMA, "load_error": "strict validation rejected glorfindel-config.yaml (A3)"}
    except Exception as exc:       # noqa: BLE001 — the watch would load no rule either
        return {"schema": det.SCHEMA, "load_error": f"shipped rules unreadable ({type(exc).__name__})"}
    assets = AssetRegistry().all()
    reads = None
    if live:
        vms, _, _ = det.targeted(assets, cfg.rules, names)
        client = client_for or log_freshness._default_client
        reads = det.read_live(det.live_pairs(cfg.rules, vms), client, now, timeout_s)
    return det.measure(cfg.rules, cfg=gcfg, assets=assets, status=_load_status(),
                       freshness=log_freshness.console_field().get("log_freshness"),
                       cards=escalations.all_escalations(), live=reads, now=now, fresh_h=fresh_h, names=names,
                       notes=cfg.notes, disabled_base=cfg.disabled_base)


def _cell_line(c: dict) -> str:
    from glorfindel import detection_reliability as det
    tone = _TONE.get(c["state"], "yellow")
    parts = [f"[{tone}]{outside(c['state'])}[/{tone}] {outside(c['rule'])}"]
    if c["state"] != "set_aside":
        parts.append(f"{outside(c['working'])} · {outside(c['table'] or '?')} {outside(c['fed'])}"
                     f" ({'this VM' if c['by'] == 'vm' else 'workspace'}) · attributed by {outside(c['attribution'])}")
    parts.append(f"fired {outside(c['fired'] or 'never')}")
    age = c.get("proof_age_days")
    stale = age is not None and age > det.PROOF_DAYS
    parts.append("no proof" if age is None else f"proof {age:g} d" + (" (stale)" if stale else ""))
    line = " · ".join(parts)
    return line + "".join(f"\n      [dim]{outside(w)}[/dim]" for w in c.get("why") or [] if w)


def print_report(report: dict, console=None) -> None:
    out = console or GlorfindelConsole()
    if report.get("load_error"):
        out.print(f"[bold red]✗ {outside(report['load_error'])}[/bold red]")
        return
    for name in report.get("missing") or []:
        out.print(f"[bold red]✗ no targeted VM named {outside(name)}[/bold red]")
    for vm in report["vms"]:
        tone = _TONE.get(vm["verdict"], "yellow")
        out.print(f"[{tone}]{outside(vm['verdict']).upper()}[/{tone}] [bold]{outside(vm['name'])}[/bold]"
                  f" [dim]Heartbeat {outside(vm.get('heartbeat') or 'unknown')}[/dim]")
        if vm["verdict"] == "off" or not vm["rules"]:       # else each cell says its own why
            for why in vm["why"]:
                out.print(f"  [dim]{outside(why)}[/dim]")
        for c in vm["rules"]:
            out.print("  " + _cell_line(c))
    if report["tenant_rules"]:
        out.print(f"[dim]Identity rules, about the tenant and no VM (not measured here): "
                  f"{outside(', '.join(report['tenant_rules']))}[/dim]")
    if report["instances_left_out"]:
        out.print(f"[dim]{report['instances_left_out']} scale-set instance(s) not measured[/dim]")
    for name in report["disabled_by_client"]:
        out.print(f"[yellow]Shipped rule {outside(name)} turned off by the client layer: its technique is "
                  "detected on no VM[/yellow]")
    for note in report["notes"]:
        out.print(f"  [yellow]·[/yellow] {outside(note)}")
    c = report["counts"]
    tone = _TONE.get(report["verdict"], "yellow")
    how = "each VM's own lines read (--live)" if report["live"] else \
        "the watch's files only: a VM's own lines not read (--live reads them)"
    out.print(f"[{tone}]Detection {outside(report['verdict']).upper()}[/{tone}] — {c['vms']} targeted VM(s): "
              f"{c['reliable']} reliable, {c['blind']} blind, {c['unknown']} unknown, {c['off']} off — {how}")


@click.command("reliability")
@click.option("--rules", "rules_file", default=None, metavar="PATH",
              help="The shipped base detection_rules.yaml (default: auto-detected).")
@click.option("--live", is_flag=True, help="Read each VM's own lines once, read-only (one query per table).")
@click.option("--vm", "names", multiple=True, metavar="NAME", help="Only this VM (repeatable).")
@click.option("--fresh-hours", "fresh_h", type=click.FloatRange(0.1, 24), default=1.0, show_default=True,
              help="A VM's own lines: fed when one arrived within this many hours.")
@click.option("--query-timeout", "timeout_s", type=click.FloatRange(0.1, 600), default=30.0, show_default=True,
              help="Seconds each read is waited for.")
@click.option("--json", "as_json", is_flag=True, help="The measure, in JSON.")
@click.pass_context
def reliability(ctx: click.Context, rules_file, live: bool, names, fresh_h: float, timeout_s: float,
                as_json: bool) -> None:
    """Reliable detection on the targeted VMs (DET1, the 1.0's criterion 5): for each VM and each rule that
    concerns it, whether the rule polls, is fed, names the VM, when it last fired and its last proof — and
    what is blind. No model, no write. Exit 0 reliable, 3 unknown only, 1 blind or nothing measured."""
    from glorfindel import detection_reliability as det
    from glorfindel.cli import _find_rules_file
    target = rules_file or (ctx.parent.params.get("rules_file") if ctx.parent else None) or _find_rules_file()
    report = gather(target, live=live, fresh_h=fresh_h, names=list(names), timeout_s=timeout_s)
    if as_json:
        click.echo(json.dumps(report, ensure_ascii=False, default=str))
    else:
        print_report(report)
    ctx.exit(det.exit_code(report))
