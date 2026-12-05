"""CFG5 (#1319): the configuration the watch applies — ``runs/glorfindel/config/applied.json``, written by the
watch alone (docs/design/configuration-console.md §3.3, the decision of Jonathan of 26/11: « retenu jusqu'à
confirmation », whoever writes the file).

**Its pass** (``reconcile``: at the start, every minute, after each request of the queue): the file read again
and compared with what the watch applies.

- **A change no writer noted** (no line of the history accounts for it: a ``sudoedit``, the console writing
  the mode itself while the queue is off, a push) is **seen and said**: its line in the history, author
  ``outside``, its diff, its class (Q9).
- **What tightens applies at once; what relaxes is held** — object by object (``merge``): a VM's entry, an
  exclusion, an address of ``never_block``, the default, any other section whole. Each object of the file is
  brought into the applied configuration in turn, and kept only if glorfindel/config_class.py does not call
  that step « relax »; the others stay as they were applied, listed in ``held``. The merge passes the strict
  reading, as any write; refused, the applied configuration stays whole, and it is said.
- **A relaxation is applied once confirmed**: by the queue for the mode — **its operation applied to the
  applied text, never the file's object taken whole** (a relaxation held on the same entry stays held), and only
  while the file is still the one the watch wrote (its digest, ``file_after``: an edit by hand in between is
  never taken for confirmed); its request is its confirmation, the readiness of L6 shown first by the console
  (L2: until CFG6 the queue takes no other relaxation) — or by a confirmation typed at the CLI on the host
  (``glorfindel config confirm <unit> --reason <why>``, the unit as ``held`` names it, ``entry:vm-a``, a line of the
  history bound to the file's digest). The console's confirmation, its delay and its announcement: CFG6.
- **At the first start** (no ``applied.json``, no marker), the file is applied as it is, and it is said.
  **``applied.json`` lost** once installed (removed, unreadable, of another form): the watch never takes the
  file for reference in its place — the prudent default (``GlorfindelConfig()``) is, everything that relaxes
  from it held, said loud (every section it does not classify too, the backends included: the watch stays
  blind to them until they are confirmed). The marker lives beside the watch's register
  (``~/.eregion/watch-queue/``, the watch alone mounts it) and in ``runs/glorfindel/config/`` (``installed``,
  for the readers of the other services, which mount it read-only).

**Its readers** (``applied_text``): behind ``EREGION_CONFIG_QUEUE=1`` (``action_queue.config_queue_enabled``),
``load_glorfindel_config()`` returns the applied configuration, never the file — once installed, an
``applied.json`` absent, unreadable or of another form gives the prudent default, never the file; a state that
cannot be written leaves the last one written (the pass raises, its caller says it) — every reader of the
configuration that goes through it (``decide``'s mode, the exclusions, ``never_block``, the readiness, the
budget). Off, nothing is held: the file applies at its reading, as before CFG5, and the history still says
each change (L5). **Its listeners** (``on_change``): the RulePoller's exclusions and ``expected_sudo``, and the
PostureChecker's configuration (its posture exclusions, its vault; EXC3), both told by ``Rules.reload``, read again
once the applied configuration changes — without a restart.
"""
from __future__ import annotations

import copy
import json
import os
import threading
from typing import TYPE_CHECKING
from datetime import datetime, timedelta, timezone
from pathlib import Path

import yaml

from glorfindel import config_history

if TYPE_CHECKING:
    from glorfindel.config import AutonomyConfig

VERSION = 1
NAME = "applied.json"
MARKER = "config-installed"
RUNS_MARKER = "installed"
MAX_BYTES = 2 * 1024 * 1024
CONFIRM_MAX_AGE = timedelta(hours=1)     # a confirmation typed at the CLI holds this long, for this file
_LOCK = threading.Lock()
_LISTENERS: list = []
_CACHE: dict = {}
_TABLES = ("assets", "autonomy")


def applied_path() -> Path:
    return config_history.store_dir() / NAME


def marker_path() -> Path:
    from eregion_core import action_queue
    return action_queue.queue_dir() / MARKER


def installed() -> bool:
    """The watch was installed already (its marker, beside its register or beside its state): a missing
    ``applied.json`` is then a loss, never a first reading."""
    return marker_path().exists() or (config_history.store_dir() / RUNS_MARKER).exists()


def holding(environ=None) -> bool:
    """What relaxes is held (and the readers read the applied configuration) behind the flag only."""
    from eregion_core import action_queue
    return action_queue.config_queue_enabled(environ)


class _NoAliases(yaml.SafeDumper):
    def ignore_aliases(self, data):
        return True


def _dump(raw: dict) -> str:
    """A configuration as text, never an anchor nor an alias (the round trip refuses them)."""
    return yaml.dump(raw, Dumper=_NoAliases, sort_keys=False, allow_unicode=True) if raw else ""


def _load(text: str) -> dict:
    data = yaml.safe_load(text) if text.strip() else {}
    return data if isinstance(data, dict) else {}


# ── the state on disk ────────────────────────────────────────────────────────────────────────────

def read_state(path: Path | None = None) -> dict | None:
    """``applied.json`` as the watch wrote it — None when absent, unreadable, or of another form (its text
    must be the one its digest names)."""
    from eregion_core import channel_reader
    from glorfindel.config_edit import digest
    try:
        doc = json.loads(channel_reader.read_file(path or applied_path(), MAX_BYTES))
    except (OSError, ValueError, RecursionError):
        return None
    if not isinstance(doc, dict) or doc.get("v") != VERSION:
        return None
    applied = doc.get("applied")
    if (not isinstance(applied, dict) or not isinstance(applied.get("text"), str)
            or applied.get("digest") != digest(applied["text"]) or not isinstance(doc.get("held"), list)):
        return None
    seen = doc.get("seen")
    if not isinstance(seen, dict) or not isinstance(seen.get("text"), str) or not isinstance(seen.get("digest"), str):
        return None
    return doc


def _write(state: dict, path: Path | None = None) -> None:
    path = path or applied_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.{threading.get_ident()}")
    tmp.write_text(json.dumps(state, indent=1, ensure_ascii=False, sort_keys=True), encoding="utf-8")
    tmp.replace(path)


def applied_text(environ=None) -> str | None:
    """The text of the configuration the watch applies, for every reader of it — behind the flag only, and
    only when ``applied.json`` is the watch's (else None: the file, as before CFG5). Read again when it
    changes (its stat)."""
    if not holding(environ):
        return None
    path = applied_path()
    try:
        st = path.stat()
        key = (str(path), st.st_ino, st.st_mtime_ns, st.st_size)     # a replace changes the inode
    except OSError:
        key = (str(path), "absent")
    if _CACHE.get("key") != key:
        state = read_state(path) if len(key) > 2 else None
        _CACHE.update(key=key, text=state["applied"]["text"] if state else None)
    if _CACHE.get("text") is not None:
        return _CACHE["text"]
    return "" if installed() else None              # lost once installed: the prudent default, never the file


def on_change(listener) -> None:
    """``listener(cfg)`` called with the applied GlorfindelConfig each time it changes (``Rules.reload``: the
    RulePoller, and the PostureChecker's posture exclusions and vault, EXC3)."""
    _LISTENERS.append(listener)


def _notify(text: str, say) -> None:
    from glorfindel.config import _parse_config
    try:
        cfg = _parse_config(_load(text))
    except Exception as exc:          # a listener never sees a refused configuration
        say(f"configuration: the applied configuration does not read ({type(exc).__name__}): nothing reloaded")
        return
    for listener in list(_LISTENERS):
        try:
            listener(cfg)
        except Exception as exc:
            say(f"configuration: a reader could not reload it ({type(exc).__name__}: {str(exc)[:200]})")


# ── the merge, object by object ──────────────────────────────────────────────────────────────────

def _ident(section: str, item) -> str:
    from glorfindel.config_edit import _canon
    if section == "never_block":
        return _canon(item) or str(item).strip()
    field = "asset_pattern" if section == "exceptions" else "match"
    return str(item.get(field, "")).lower() if isinstance(item, dict) else str(item)


def _list_units(section: str, a_items, f_items, prefix: str) -> list[str]:
    def groups(items) -> dict:
        out: dict = {}
        for item in items if isinstance(items, list) else []:
            out.setdefault(_ident(section, item), []).append(item)
        return out
    ga, gf = groups(a_items), groups(f_items)
    return [f"{prefix}:{k}" for k in sorted(set(ga) | set(gf)) if ga.get(k) != gf.get(k)]


def _table(raw: dict) -> str:
    return "assets" if "assets" in raw else "autonomy"


def unit_object(unit: str) -> str:
    """What a unit names, as the CLI's confirmation types it: a VM, a pattern, an address, a section — the
    modes' table written in the other format, ``assets``."""
    return "assets" if unit == "format" else unit.partition(":")[2]


def units(a: dict, f: dict) -> list[str]:
    """The objects in which the file ``f`` differs from the applied ``a`` — ``entry:<name>`` (a VM's or a
    pattern's entry of the modes), ``key:<table>.<key>`` (the default, allow_destructive), ``exceptions:<name>``,
    ``never_block:<address>``, ``section:<name>`` (any other section, whole), ``format`` (the modes' table
    written in the other format: both tables, whole)."""
    out = []
    for name in sorted((set(a) | set(f)) - {"exceptions", "never_block", *_TABLES}):
        if a.get(name) != f.get(name):
            out.append(f"section:{name}")
    out += _list_units("exceptions", a.get("exceptions"), f.get("exceptions"), "exceptions")
    out += _list_units("never_block", a.get("never_block"), f.get("never_block"), "never_block")
    in_a, in_f = {t for t in _TABLES if t in a}, {t for t in _TABLES if t in f}
    if (in_a and in_f and in_a != in_f) or len(in_a) > 1 or len(in_f) > 1:
        if any(a.get(t) != f.get(t) for t in _TABLES):
            out.append("format")
        return out
    if not (in_a or in_f):
        return out
    sec = (in_f or in_a).pop()            # a table on one side only (the prudent default has none): its entries
    ta, tf = a.get(sec), f.get(sec)
    ta, tf = (ta if isinstance(ta, dict) else {}), (tf if isinstance(tf, dict) else {})
    lst = "list" if sec == "assets" else "assets"
    for key in sorted((set(ta) | set(tf)) - {lst}):
        if ta.get(key) != tf.get(key):
            out.append(f"key:{sec}.{key}")
    out += _list_units("assets", ta.get(lst), tf.get(lst), "entry")
    return out


def _put_list(cur: list, want: list, ident: str, section: str) -> list:
    at = next((i for i, x in enumerate(cur) if _ident(section, x) == ident), None)
    kept = [x for x in cur if _ident(section, x) != ident]
    mine = [x for x in want if _ident(section, x) == ident]
    if at is None:
        return kept + mine
    at = min(at, len(kept))
    return kept[:at] + mine + kept[at:]


def bring(cur: dict, f: dict, unit: str) -> dict:
    """``cur`` with the one object ``unit`` taken as the file ``f`` holds it."""
    out = copy.deepcopy(cur)
    kind, _, name = unit.partition(":")
    if kind == "section":
        if name in f:
            out[name] = copy.deepcopy(f[name])
        else:
            out.pop(name, None)
    elif kind == "format":
        for t in _TABLES:
            if t in f:
                out[t] = copy.deepcopy(f[t])
            else:
                out.pop(t, None)
    elif kind in ("exceptions", "never_block"):
        out[kind] = _put_list(list(out.get(kind) or []), list(f.get(kind) or []), name, kind)
    elif kind == "key":
        sec, _, key = name.partition(".")
        table = out.get(sec) if isinstance(out.get(sec), dict) else {}
        out[sec] = table
        src = f.get(sec) if isinstance(f.get(sec), dict) else {}
        if key in src:
            table[key] = copy.deepcopy(src[key])
        else:
            table.pop(key, None)
    elif kind == "entry":
        sec = _table(f) if any(t in f for t in _TABLES) else _table(cur)
        lst = "list" if sec == "assets" else "assets"
        table = out.get(sec) if isinstance(out.get(sec), dict) else {}
        out[sec] = table
        src = f.get(sec) if isinstance(f.get(sec), dict) else {}
        table[lst] = _put_list(list(table.get(lst) or []), list(src.get(lst) or []), name, "assets")
    return out


def _relaxes(before: dict, after: dict) -> tuple[bool, list[str]]:
    """(does going from ``before`` to ``after`` relax, its reasons) — a step refused by the strict reading
    is never taken (it counts as relaxing, said)."""
    from glorfindel.config import ConfigError
    from glorfindel.config_class import classify
    try:
        said = classify(_dump(before), _dump(after))
    except (ConfigError, yaml.YAMLError, ValueError) as exc:
        return True, [f"refused by the strict reading alone: {str(exc)[:200]}"]
    return said["class"] == "relax", said["reasons"]


def merge(a: dict, f: dict, confirmed=frozenset()) -> tuple[dict, list[dict]]:
    """(the configuration applied after the file ``f`` is read, what stays held) — from ``a``, the one
    applied: each object of ``f`` brought in turn, kept unless that step relaxes (or ``confirmed``: the
    queue's mode, a confirmation typed at the CLI). Passes until nothing more comes in (an object refused
    alone may come once another did: a named network and what cites it)."""
    from glorfindel.config import _parse_config
    cur, waiting = copy.deepcopy(a), units(a, f)
    reasons: dict = {}
    moved = True
    while moved and waiting:
        moved = False
        for unit in list(waiting):
            trial = bring(cur, f, unit)
            relax, why = _relaxes(cur, trial)
            if relax and unit not in confirmed:
                reasons[unit] = why
                continue
            try:
                _parse_config(trial)
            except Exception as exc:
                reasons[unit] = [f"refused by the strict reading: {str(exc)[:200]}"]
                continue
            cur, moved = trial, True
            waiting.remove(unit)
            reasons.pop(unit, None)
    held = [{"unit": u, "object": u, "name": unit_object(u), "reasons": reasons.get(u, [])} for u in waiting]
    return cur, held


def units_of_op(op: dict, f: dict) -> set[str]:
    """The objects an operation of the queue touches — confirmed by its request (the mode: L2)."""
    from glorfindel.config_edit import _canon, form_paths
    name, args = op.get("op"), op.get("args") or {}
    sec, _, dflt = form_paths(f)
    if name in ("set_mode", "unset_mode"):
        return {f"entry:{str(args.get('vm', '')).lower()}"}
    if name == "set_default_mode":
        return {f"key:{sec}.{dflt}"}
    if name in ("exclude", "unexclude"):
        return {f"exceptions:{str(args.get('vm', '')).lower()}"}
    if name in ("never_block_add", "never_block_remove"):
        return {f"never_block:{_canon(args.get('address', '')) or args.get('address', '')}"}
    return set()


def _confirmed_at_cli(lines: list[dict], digest: str, now: datetime, applied: str, held_since: dict) -> dict:
    """{unit (lower case): its line} — the confirmations typed at the CLI for this very file, recent (never dated
    ahead of the watch's clock), and for this very applied configuration (``applied``, its digest when the human
    typed it): once applied, the applied configuration changes and the line is dead — a tightening after it
    (the emergency gesture to human_only, an unexclude), then the file put back to the confirmed bytes, is held
    again, never applied by the old confirmation (the review of 30/11, P11). And for this very hold
    (``held_since``: since when the unit is held now) — one use: a loss of ``applied.json`` holds the unit anew,
    a new ``since``, and a confirmation typed during an earlier loss is dead even when the prudent default gives
    the same applied digest again (the review of the third round, Q2b)."""
    out = {}
    for item in lines:
        if item.get("kind") != "confirm" or item.get("after") != digest or (item.get("by") or {}).get("via") != "cli":
            continue
        if item.get("applied") != applied:
            continue
        unit = str((item.get("args") or {}).get("unit", "")).lower()
        if not item.get("since") or item.get("since") != held_since.get(unit):
            continue
        try:
            at = datetime.fromisoformat(str(item.get("at")))
        except ValueError:
            continue
        if at.tzinfo is not None and timedelta(0) <= now - at <= CONFIRM_MAX_AGE:
            out[unit] = item
    return out


# ── the pass ─────────────────────────────────────────────────────────────────────────────────────

def _file(cfg_path: Path | None) -> tuple[str, str, str, AutonomyConfig | None]:
    """(state, text, error, autonomy) of glorfindel-config.yaml — ``read``, ``absent``, ``refused`` (the strict
    reading: the watch's readers then fall to the prudent side, as before CFG5, G2)."""
    from glorfindel.config import AutonomyConfig, _parse_config, _read_text
    if cfg_path is None or not cfg_path.exists():
        return "absent", "", "", AutonomyConfig()
    try:
        text = _read_text(cfg_path)
        cfg = _parse_config(_load(text))
    except Exception as exc:
        return "refused", "", f"{type(exc).__name__}: {str(exc)[:400]}", None
    return "read", text, "", cfg.autonomy


def config_file() -> Path | None:
    from glorfindel import config
    return next((p for p in config._DEFAULT_PATHS if p.exists()), None)


def _with_op(text_a: str, op: dict, say) -> tuple[str, bool]:
    """The applied text with the queue's operation applied to it (the round trip of CFG4) — the request
    confirms its operation, never the file's object whole. Refused (an entry the applied text lacks): the
    applied text unchanged, the file then merged as any other change."""
    from glorfindel.config_edit import EditRefused, apply_change
    try:
        return apply_change(text_a, op), True
    except EditRefused as exc:
        say(f"configuration: the request's {op.get('op')} not applied to the applied configuration ({exc.code}): "
            "the file is merged as any change")
        return text_a, False


def reconcile(now: datetime | None = None, cfg_path: Path | None = None, confirmed=frozenset(), say=print,
              environ=None, op: dict | None = None, file_after: str | None = None,
              queue_write: tuple[str, str] | None = None) -> dict:
    """The watch's pass (module docstring): the file read again, a change no writer noted written in the
    history (``outside``), the objects that tighten applied, those that relax held unless ``confirmed``,
    ``applied.json`` written, the listeners told when the applied configuration changed. Returns the state.
    ``op``: the queue's operation the watch just wrote, the file then at ``file_after`` — applied to the
    applied text only while the file is still that one. Raises OSError when the state can't be written (the
    caller says it)."""
    from glorfindel.config_edit import digest
    from glorfindel.watch import priority_losses
    now = now or datetime.now(timezone.utc)
    hold = holding(environ)
    with _LOCK:
        path = cfg_path or config_file()
        fstate, text, error, autonomy = _file(path)
        prior = read_state()
        lines = config_history.read(limit=400)
        if prior is None:
            text_a, seen, lost = _baseline(text, fstate, hold, now, say)
        else:
            text_a, seen, lost = prior["applied"]["text"], prior["seen"], bool(prior.get("lost"))
        if fstate == "refused":
            state = {**(prior or _fresh(text_a, seen, now)), "at": now.isoformat(),
                     "file": {"path": str(path or ""), "state": fstate, "digest": "", "error": error}}
            _write(state)
            return state
        fdigest = digest(text)
        priority_losses.observe(autonomy, fdigest, lines, now, say, queue_write)
        if fdigest != seen.get("digest"):
            _note_outside(seen.get("text", ""), text, lines, say)
        held_since = {str(h.get("unit", "")).lower(): h.get("since") for h in (prior or {}).get("held", [])
                      if isinstance(h, dict)}
        cli = _confirmed_at_cli(lines, fdigest, now, digest(text_a), held_since)
        before_a, op_applied = text_a, False
        if hold:
            if op is not None and file_after is not None and fdigest == file_after:
                text_a, op_applied = _with_op(text_a, op, say)
            fraw = _load(text)
            wanted = set(confirmed) | {u for u in units(_load(text_a), fraw) if u.lower() in cli}
            raw, held = merge(_load(text_a), fraw, frozenset(wanted))
            new_text = text if not held else _dump(raw)
        else:
            new_text, held = text, []
        since = {h["unit"]: h.get("since") for h in (prior or {}).get("held", []) if isinstance(h, dict)}
        for h in held:
            h["since"] = since.get(h["unit"]) or now.isoformat()
        changed = digest(new_text) != digest(before_a)
        state = {"v": VERSION, "at": now.isoformat(),
                 "since": now.isoformat() if changed or prior is None else prior.get("since", now.isoformat()),
                 "hold": hold, "lost": lost and bool(held),
                 "file": {"path": str(path or ""), "state": fstate, "digest": fdigest, "error": ""},
                 "applied": {"digest": digest(new_text), "text": new_text},
                 "seen": {"digest": fdigest, "text": text}, "held": held, "op_applied": op_applied,
                 "parts": _parts(_load(new_text), _load(text))}
        _write(state)
    if changed:
        _notify(new_text, say)
    if held and (changed or prior is None or [h["unit"] for h in held] != [h.get("unit") for h in prior.get("held", [])]):
        say(f"configuration: {len(held)} relaxation(s) held until confirmed — "
            + ", ".join(str(h["unit"])[:60] for h in held[:10]) + " (glorfindel config held)")
    return state


def _fresh(text: str, seen: dict, now: datetime) -> dict:
    from glorfindel.config_edit import digest
    return {"v": VERSION, "at": now.isoformat(), "since": now.isoformat(), "hold": False, "lost": False,
            "applied": {"digest": digest(text), "text": text}, "seen": seen, "held": [], "parts": {}}


def _baseline(text: str, fstate: str, hold: bool, now: datetime, say) -> tuple[str, dict, bool]:
    """(the applied text to start from, the file last seen, lost) when there is no ``applied.json``: the first
    start applies the file as it is (said, the marker set); once installed, the prudent default — never the
    file, else removing ``applied.json`` would let a relaxation through."""
    from glorfindel.config_edit import digest
    seen_text = text if fstate == "read" else ""
    if installed() and hold:
        say("configuration: the applied configuration is lost (runs/glorfindel/config/applied.json absent or "
            "unreadable) — the prudent default applies, every relaxation of the file held until confirmed")
        _line("lost", seen_text, now, say)
        return "", {"digest": digest(seen_text), "text": seen_text}, True
    for marker, mode in ((marker_path(), 0o700), (config_history.store_dir() / RUNS_MARKER, 0o755)):
        try:
            marker.parent.mkdir(mode=mode, parents=True, exist_ok=True)
            marker.write_text(now.isoformat() + "\n", encoding="utf-8")
        except OSError as exc:
            say(f"configuration: the marker of the installation could not be written ({exc.strerror or exc})")
    say("configuration: first reading — glorfindel-config.yaml applied as it is")
    _line("first", seen_text, now, say)
    return seen_text, {"digest": digest(seen_text), "text": seen_text}, False


def _line(kind: str, text: str, now: datetime, say) -> None:
    """The watch's own line (``first``, ``lost``): one the history can't take whole is said, never lost in
    silence (ATW2's review)."""
    try:
        config_history.append(config_history.line(by="watch", before_text="", after_text=text, kind=kind, now=now))
    except OSError as exc:
        say(f"configuration: the history could not be written, its line '{kind}' lost "
            f"({config_history.history_path()}: {exc.strerror or exc})")


def _note_outside(before: str, after: str, lines: list[dict], say) -> None:
    """A change no writer noted: its line, author ``outside``, its class and its diff (Q9)."""
    from glorfindel.config_class import classify
    from glorfindel.config_edit import digest
    if config_history.accounted(digest(before), digest(after), lines) is not None:
        return
    try:
        said = classify(before, after)
    except Exception as exc:
        said = {"class": "unknown", "reasons": [f"not classed: {type(exc).__name__}"]}
    try:
        config_history.append(config_history.line(by="outside", before_text=before, after_text=after, said=said))
    except OSError as exc:
        say(f"configuration: the history could not be written ({exc.strerror or exc})")
    say(f"configuration: glorfindel-config.yaml changed outside the console — class {said.get('class')}"
        + (f" ({'; '.join(said.get('reasons', [])[:3])})" if said.get("reasons") else ""))


def _parts(applied: dict, file: dict) -> dict:
    """Per section: is the file's the one applied (« changed in the file, not applied yet » otherwise)."""
    return {k: applied.get(k) == file.get(k) for k in sorted(set(applied) | set(file))}
