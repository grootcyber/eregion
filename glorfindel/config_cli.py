"""CFG5 (#1319): ``glorfindel config history``, ``held`` and ``confirm`` — the configuration's history and what
the watch holds, at the CLI (docs/design/configuration-console.md §3.3, §3.4).

``confirm`` is the confirmation typed on the host (the held unit as ``held`` names it — its kind and its object,
``entry:vm-a``, ``exceptions:vm-a``: one unit, never every unit of a name —, the reason): it writes its line in the
history (``kind: confirm``, bound to the digest of the file as it is now), and the watch's next pass applies
the relaxation it holds for that object — within a minute, without the delay of CFG6, the bot stopped
included: whoever holds a shell on the host holds the watch's identity already (FS1, Q4). A confirmation
holds for this very file and this very applied configuration (its digest written with it: applied, the line is
dead — a later tightening, then the file put back to the same bytes, is held again), and to the hold itself (its
``since``: a second loss of applied.json holds the unit anew, the line stays dead), an hour at most. Run in the watch's container on Imladris (``docker exec``): its
directory of runs/ is the watch's.
"""
from __future__ import annotations

import click

from glorfindel.config_migrate import config_group


def _said(item: dict) -> str:
    by = item.get("by") if isinstance(item.get("by"), dict) else {}
    what = item.get("op") or item.get("kind") or "change"
    args = item.get("args") or {}
    named = ", ".join(f"{k}={v}" for k, v in args.items()) if isinstance(args, dict) else ""
    removed = item.get("backends_removed") or []
    return (f"{str(item.get('at', ''))[:19]}  {by.get('via', '?'):<13} {what:<18} {item.get('class', ''):<8} "
            + named + (f"  backends removed: {', '.join(map(str, removed))}" if removed else "")
            + (f"  — {item['loud']}" if item.get("loud") else ""))


@config_group.command("history")
@click.option("--limit", default=20, show_default=True, help="the last lines shown")
@click.option("--diff", "show_diff", is_flag=True, help="each change's diff too (shown, never applied)")
def history(limit: int, show_diff: bool) -> None:
    """The last changes of glorfindel-config.yaml: who, when, what, their class (runs/glorfindel/config/)."""
    from glorfindel import config_history
    try:
        lines = config_history.read(limit=limit)
    except OSError as exc:                       # turned at each read (HST2): said, never « no history »
        raise click.ClickException(f"the history could not be read ({exc.strerror or exc})") from None
    if not lines:
        click.echo(f"no history in {config_history.history_path()}")
        return
    for item in lines:
        click.echo(_said(item))
        if show_diff and item.get("diff"):
            click.echo(item["diff"].rstrip("\n"))


@config_group.command("held")
def held() -> None:
    """What the watch holds until confirmed: each relaxation of the file it does not apply yet."""
    from glorfindel import config_applied
    state = config_applied.read_state()
    if state is None:
        raise click.ClickException("the watch has not written what it applies (runs/glorfindel/config/applied.json)")
    if state.get("lost"):
        click.echo("the applied configuration was lost: the prudent default applies, every relaxation held")
    if not state.get("held"):
        click.echo("nothing held: the watch applies the file as it is")
        return
    for h in state["held"]:
        click.echo(f"{h.get('object')}  since {str(h.get('since', ''))[:19]}  — {'; '.join(h.get('reasons') or [])}")
    click.echo("confirm one: glorfindel config confirm <unit> --reason <why> (the unit as written above)")


@config_group.command("confirm")
@click.argument("unit", metavar="UNIT")
@click.option("--reason", required=True, help="why this relaxation is wanted: kept in the history")
def confirm(unit: str, reason: str) -> None:
    """Confirm a relaxation the watch holds, on the host — UNIT typed as `glorfindel config held` names it
    (entry:vm-a, exceptions:vm-a, never_block:203.0.113.9/32, key:assets.default_mode, section:…)."""
    from glorfindel import config_applied, config_history
    from glorfindel.config_edit import digest
    state = config_applied.read_state()
    named = [h for h in (state or {}).get("held", []) if str(h.get("unit", "")).lower() == unit.lower()]
    if not named:
        raise click.ClickException(f"{unit}: the watch holds no such unit (glorfindel config held names them)")
    if not reason.strip() or len(reason) > 200 or "\n" in reason:
        raise click.ClickException("--reason: one line of at most 200 characters")
    path = config_applied.config_file()
    from glorfindel.config import _read_text
    text = _read_text(path) if path is not None else ""
    if digest(text) != (state.get("seen") or {}).get("digest"):
        raise click.ClickException("glorfindel-config.yaml changed since the watch last read it: wait for its "
                                   "next pass (a minute), then confirm again")
    entry = config_history.line(by="cli", before_text=text, after_text=text, kind="confirm",
                                op={"op": "", "args": {"unit": named[0]["unit"], "reason": reason.strip()}},
                                applied=(state.get("applied") or {}).get("digest", ""), since=named[0].get("since", ""))
    entry["op"] = "confirm"
    config_history.append(entry)
    click.echo(f"confirmed: {named[0]['unit']} — the watch applies it at its next pass (a minute)")
