from __future__ import annotations

import json
import logging
from pathlib import Path

from eregion_core.signals import Signal

log = logging.getLogger(__name__)


def load_signals(path: str | Path, say=None) -> list[Signal]:
    """Load the signals of a JSONL file for `glorfindel respond` — read as runs/ is read (SEC-A1,
    V-02: ``eregion_core.channel_reader.read_text``): a regular file only, never through a link,
    never blocking, at most FILE_BYTES. A pipe, a link, a file too large raise
    ``channel_reader.Refused`` (an OSError), never read.

    Each line's fields by the channel's admission (CTR3, ``signal_origin.admit_local``): the same
    format, fields and forms, an unknown field ignored, the defender's own entries kept apart. A line
    refused, or a field ignored, is said through ``say`` (default: the log), never decided."""
    from eregion_core.channel_reader import read_text
    from glorfindel import signal_origin
    say = say or log.warning
    signals = []
    for line in read_text(path).split("\n"):   # JSONL: \n ends a line, never U+2028
        line = line.strip()
        if not line:
            continue
        data = json.loads(line)
        adm = signal_origin.admit_local(data)
        if adm.signal is None:
            say(f"signal refused: {adm.refused}")
            continue
        if adm.dropped:
            say(f"fields ignored ({', '.join(adm.dropped[:8])}): not of the signal contract")
        signals.append(Signal(**{k: adm.signal.get(k, "") for k in Signal.__dataclass_fields__}))
    return signals


def load_latest_signals(run_id: str, runs_dir: str | Path | None = None) -> list[Signal]:
    """A run's signals, from Annatar's own directory (SEC18, ``runs/annatar``) by default."""
    if runs_dir is None:
        from eregion_core import runs_layout
        runs_dir = runs_layout.dir_of(runs_layout.ANNATAR)
    path = Path(runs_dir) / f"{run_id}_signals.jsonl"
    if not path.exists():
        raise FileNotFoundError(f"No signals file for run: {run_id}")
    return load_signals(path)
