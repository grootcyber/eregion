"""orphan_alerts.json, the orphan sweep's memory (glorfindel/orphans.py): each orphan rule said, by its
key, with the id of its card; under `_said`, what each card said the rule cut (U1O).

Read back as it was written — but a hand edit, another version, can leave a card id that is not a string (a
list, an object, a number, null). Such an id is held as said, as ISO29 reads an id that does not read: the
rule makes no new card, and the pass goes on for every other orphan (ISO31) — never down at each minute
on a value it cannot compare. The log says it once per rule; the value stays as it is in the file.
"""
from __future__ import annotations

import json
import logging

log = logging.getLogger("glorfindel.orphans")

# What each card said the rule cut when it was said (U1O).
_SAID = "_said"

# ISO31: the rules whose card id does not read as one — the log says it once for them.
_ODD_SAID: set[str] = set()


def _alerts_path():
    """Beside the isolation states (~/.glorfindel/orphan_alerts.json): the rules said,
    each with its card."""
    from glorfindel import actions
    return actions._ISOLATION_STATE_DIR.parent / "orphan_alerts.json"


def _load_alerts() -> dict:
    try:
        data = json.loads(_alerts_path().read_text())
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _save_alerts(alerts: dict) -> None:
    from glorfindel import actions
    try:
        actions._atomic_write_text(_alerts_path(), json.dumps(alerts, sort_keys=True))
    except Exception as exc:                  # said again at the next pass: noisier, not silent
        log.warning("orphans: alerts not recorded (%s)", exc)


def hold_odd(alerts: dict) -> dict:
    """ISO31: each card id that is not a string held as said — set to None in `alerts`, a rule said that no
    card of the store answers to, never compared, never said again; returned, to be written back as it was
    read. The log says it once per rule, never at each pass."""
    odd = {k: v for k, v in alerts.items() if not isinstance(v, str)}
    if set(odd) - _ODD_SAID:
        log.warning("orphans: orphan_alerts.json holds %d card id(s) that does not read as a card id (%s) — "
                    "held as said, no new card; the pass goes on (ISO31)", len(odd), ", ".join(sorted(odd)))
        _ODD_SAID.update(odd)
    alerts.update(dict.fromkeys(odd))
    return odd
