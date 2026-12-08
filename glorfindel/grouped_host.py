"""Where a gesture of the CLI writes, and who is the authority on a grouped pair (BLK2b2, BLK2-Q5; #1822).

The state a gesture writes is this host's ~/.glorfindel: the watch that reasserts it, and whose console lifts it,
is the one that runs here (CMD1). With the grouped pair (behind its switch, off), one pair holds every address the
VM blocks — written from the state of the host that writes it. Two hosts writing it (the watch on Imladris, a
terminal on a workstation) each wrote the list from their own state: one took off the other's addresses. Jonathan's
decision of 07/12 (option 1, « the watch is the authority »):
- on the host of a live watch, the CLI writes under its lock, in its state (`grouped_host` "");
- elsewhere, the pair is read again before the write — both directions, both names — and an address this host's
  state doesn't know refuses the grouped gesture (`grouped_host` "away"), said with the watch's own command;
  `--merge-azure-list` writes the union instead (`grouped_host` "merge"), said. The reset never merges.
This narrows CMD1 on a host with no watch — a derogation, said in docs/design/blocage-groupe.md §16.
"""
from __future__ import annotations


def watch_here() -> bool:
    """A live watch beats on this host."""
    from datetime import datetime, timezone
    from eregion_core import watch_gate
    return watch_gate.fresh(watch_gate.local_beat(), datetime.now(timezone.utc))


def state_here_said(console) -> bool:
    """No live watch here (a terminal of a workstation while the watch runs on Imladris): said, never refused —
    a watch stopped is when a hand is needed. True when one lives here."""
    if watch_here():
        return True
    console.print("  [yellow]No live watch on this host: this action writes state to the local "
                  "~/.glorfindel. A watch on another host (Imladris) cannot reassert it or lift it from "
                  "its console. To use the watch on Imladris, run the action in its container "
                  "(`docker exec -it eregion-watch …`).[/yellow]")
    return False


def mark(connector, merge: bool = False, watched: bool | None = None):
    """The connector told who the authority is (BLK2-Q5): nothing on the watch's host; elsewhere, refused or
    merged. Returns it."""
    here = watch_here() if watched is None else watched
    connector.grouped_host = "" if here else ("merge" if merge else "away")
    return connector


def connector_here(dry_run: bool):
    """The connector of `glorfindel respond` (BLK2-Q5): its autonomous gestures write the pair as the CLI's do —
    marked as block, unblock and reset are; never merged (no flag), as the reset."""
    from glorfindel.actions import AzureConnector
    return mark(AzureConnector(dry_run=dry_run))
