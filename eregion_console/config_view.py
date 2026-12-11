"""CFG5 (#1319): what the page Configuration says of the configuration's writes — read from the watch's own
directory (runs/glorfindel/config/, mounted read-only here), never computed nor written by the console.

- ``queue``: is the configuration asked through the signed queue (``EREGION_CONFIG_QUEUE=1``), and does this
  console still mount the file writable (it should not, whenever the queue is on: the mode goes through it
  since FS1f);
- ``applied``: what the watch applies — since when, the file it last read, what it holds until confirmed
  (``held``), the applied configuration lost (``lost``); ``file_changed``: the file read here is not the one
  the watch last read (« changed in the file, not applied yet »: it reads it again within a minute);
- ``lines``: the last changes, newest first, each with its author, its class, its operation and its diff.
"""
from __future__ import annotations

import os


def _file_digest() -> tuple[str, str]:
    from glorfindel import config
    from glorfindel.config_edit import digest
    from glorfindel.relaxed import _read_bytes
    path = next((p for p in config._DEFAULT_PATHS if p.exists()), None)
    if path is None:
        return "", ""
    try:
        return digest(_read_bytes(path)), str(path)
    except OSError:
        return "", str(path)


def _line(item: dict) -> dict:
    by = item.get("by") if isinstance(item.get("by"), dict) else {}
    return {"at": str(item.get("at", ""))[:40], "kind": str(item.get("kind", ""))[:20],
            "via": str(by.get("via", ""))[:40], "session": str(by.get("session", ""))[:16],
            "request": str(item.get("request", ""))[:32], "op": str(item.get("op", ""))[:40],
            "args": {str(k)[:40]: str(v)[:200] for k, v in (item.get("args") or {}).items()}
            if isinstance(item.get("args"), dict) else {},
            "class": str(item.get("class", ""))[:20], "latent": bool(item.get("latent")),
            "reasons": [str(r)[:300] for r in item.get("reasons") or []][:10],
            "loud": str(item.get("loud") or "")[:200],
            "backends_removed": [str(b)[:80] for b in item.get("backends_removed") or []][:20],
            "diff": str(item.get("diff", ""))[:4000]}


def history(limit: int = 50) -> dict:
    from eregion_core import action_queue as aq
    from glorfindel import config_applied, config_history
    on = aq.config_queue_enabled()
    digest, path = _file_digest()
    state = config_applied.read_state()
    applied = None
    if state is not None:
        applied = {"at": state.get("at"), "since": state.get("since"), "hold": bool(state.get("hold")),
                   "lost": bool(state.get("lost")), "file": state.get("file") or {},
                   "digest": (state.get("applied") or {}).get("digest", ""),
                   "held": [{"object": str(h.get("name", h.get("object", "")))[:120], "unit": str(h.get("unit", ""))[:160],
                             "since": str(h.get("since", ""))[:40],
                             "reasons": [str(r)[:300] for r in h.get("reasons") or []][:5]}
                            for h in state.get("held", []) if isinstance(h, dict)][:50],
                   "parts": {str(k)[:40]: bool(v) for k, v in (state.get("parts") or {}).items()}}
    seen = ((state or {}).get("seen") or {}).get("digest", "")
    writable = bool(path) and os.access(path, os.W_OK)
    said = [] if state is not None else ["the watch has not written what it applies "
                                         "(runs/glorfindel/config/applied.json): a watch older than CFG5, or not started"]
    try:
        lines = [_line(i) for i in reversed(config_history.read(limit=limit))]
    except OSError as exc:            # turned by a writer at each read (HST2): said, never a 500 nor a start failed
        lines = []                    # a fixed text: never the journal's path, which the error carries
        said.append(f"the history could not be read ({config_history.unreadable_why(exc)}): reload in a moment")
    # FS1f (#1600): the mode asked through the queue whenever it is on, CFG5's flag or not — the console that
    # still mounts the file writable is said then.
    return {"queue": {"on": on, "console_writes_file": writable,
                      "said": ("the console still mounts glorfindel-config.yaml writable: the watch alone writes it "
                               "(docker-compose.yml mounts it read-only, fixed since SEC-Ja)")
                      if aq.enabled() and writable else ""},
            "applied": applied, "file_changed": bool(digest and seen and digest != seen),
            "said": "; ".join(said), "lines": lines}
