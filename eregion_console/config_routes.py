"""The console's routes of the configuration — out of api.py (its ceiling, WCH1): a VM's mode, the default
mode, and since CFG5 (#1319, docs/design/configuration-console.md §4) the history and what the watch applies.

**The mode, one way** (FS1f, #1600): the console never writes glorfindel-config.yaml (it mounts it read-only,
fixed in docker-compose.yml since SEC-Ja), nor ``readiness.json``: it reads the file, notes its digest
(``base``), and deposits a request of the configuration signed by its key (``runs/console/queue/``); the watch
checks it, writes the file, keeps the history, notes the reserves acknowledged (``acknowledged``, in the
request) and its receipt is followed by ``GET /api/queue/<id>`` (the page's ``_settled``). Whatever CFG5's flag
(``EREGION_CONFIG_QUEUE``): the flag holds what relaxes until confirmed, the mode goes through the queue
whenever the queue is on. The queue off (``EREGION_ACTION_QUEUE=0``), the mode is refused, as every gesture
(FS1e, ``QUEUE_OFF``): the watch's CLI on its host alone (``glorfindel activate``).

The readiness (L6) runs here first: no VM leaves human_only without its reserves shown.
"""
from __future__ import annotations

import asyncio

from fastapi import APIRouter

router = APIRouter()
MODES = ("human_only", "non_disruptive")


def _api():
    from eregion_console import api
    return api


def _queue_on() -> bool:
    """FS1f: the mode asked through the queue whenever it is on — never written here."""
    return _api()._queue_on()


def _file_base() -> tuple[str, str]:
    """(the digest of the file the console reads now, "") — or ("", why it can't be read)."""
    from glorfindel import config
    from glorfindel.config_edit import digest
    from glorfindel.relaxed import _read_bytes
    path = next((p for p in config._DEFAULT_PATHS if p.exists()), None)
    if path is None:
        return digest(b""), ""
    try:
        return digest(_read_bytes(path)), ""
    except OSError as exc:
        return "", f"glorfindel-config.yaml could not be read ({exc.strerror or type(exc).__name__})"


async def _ask(op: str, args: dict, **extra) -> dict:
    """The change deposited as a request of the configuration, never awaited (FS1c): the route answers at once
    with its id (``pending``); the page follows its receipt."""
    from eregion_core import action_queue as aq
    api = _api()
    base, why = await asyncio.to_thread(_file_base)
    if why:
        return {"error": why}
    by = {"via": "console-token", "session": api._SESSION_TAG.get()}
    asked = await api._gesture(aq.deposit_config_request, "console", base=base, op=op, args=args, by=by,
                               root=api._RUNS)
    if "error" in asked:
        return {"via": "queue", "request": "", "error": asked["error"]}
    return {"via": "queue", "request": asked["request"], "state": "deposited", "pending": True,
            "follow": f"/api/queue/{asked['request']}", "op": op, **extra}


def _refused(api, mode) -> dict | None:
    """What every mode route refuses first: read-only credentials, the queue off (FS1e), a mode not of MODES."""
    if api._read_only():
        return {"error": api._READ_ONLY_MODE}
    if not _queue_on():
        return api._queue_off()
    if mode not in MODES:
        return {"error": f"mode: human_only or non_disruptive, not {str(mode)[:40]!r}"}
    return None


@router.on_event("startup")
async def _say_the_config_mount() -> None:
    """FS1f: the queue on, the console says at its start whether it still mounts the file writable — it
    should not (the watch alone writes it: docker-compose.yml mounts it read-only, fixed since SEC-Ja)."""
    if not _queue_on():
        return
    from eregion_console import config_view
    said = (await asyncio.to_thread(config_view.history, 1))["queue"]["said"]
    print(f"  {'✗ ' + said if said else 'configuration: asked through the signed queue, written by the watch'}",
          flush=True)


@router.post("/api/activate/{vm_name}")
async def activate(vm_name: str, body: dict | None = None) -> dict:
    """Switch a VM to autonomous response (non_disruptive). Recomputes the readiness
    verdict and refuses a VM that isn't ready, or one whose reserves were not all
    acknowledged (`acknowledged`: the reserve codes the operator was shown). FS1f: the reserves accepted travel
    in the signed request; the watch notes them once the mode written, and checks the VM again itself."""
    api = _api()
    refused = _refused(api, "non_disruptive")
    if refused:
        return refused
    from glorfindel.readiness import activation_refusal
    assessment = await asyncio.to_thread(api._assess_vm, vm_name)
    if "error" in assessment:
        return assessment
    refusal = activation_refusal(assessment, (body or {}).get("acknowledged"))
    if refusal:
        return {"error": refusal, "readiness": assessment}
    rid = await asyncio.to_thread(api._resolve_vm, vm_name) or ""
    codes = list(assessment["reserve_codes"])
    out = await _ask("set_mode", {"vm": vm_name, "mode": "non_disruptive",
                                  "acknowledged": {"resource_id": rid, "codes": codes}},
                     vm=vm_name, mode="non_disruptive")
    if out.get("error"):
        return out
    return {**out, "acknowledged": codes}


@router.post("/api/autonomy/{vm_name}")
async def set_autonomy_mode(vm_name: str, body: dict) -> dict:
    """Ask the autonomy mode of an asset — the watch writes glorfindel-config.yaml (FS1f).

    Switching TO autonomous response goes through the readiness check, like
    /api/activate: no VM leaves human_only without its reserves having been shown. Back to human_only, the
    watch revokes the reserves acknowledged: a later activation shows them again."""
    api = _api()
    mode = body.get("mode", "")
    refused = _refused(api, mode)
    if refused:
        return refused
    if mode == "non_disruptive":
        return await activate(vm_name, body)
    return await _ask("set_mode", {"vm": vm_name, "mode": mode}, vm=vm_name, mode=mode)


@router.patch("/api/config/autonomy/default")
async def set_autonomy_default(body: dict) -> dict:
    """Ask the global default autonomy mode — the watch writes glorfindel-config.yaml (FS1f).

    Autonomous by default is safe for VMs created later: the watch checks each VM it
    discovers, and only a ready one acts alone (L6 gate); the others stay in human_only
    with a card asking to confirm their reserves."""
    api = _api()
    mode = body.get("mode", "")
    refused = _refused(api, mode)
    if refused:
        return refused
    out = await _ask("set_default_mode", {"mode": mode}, mode=mode)
    if mode == "non_disruptive" and not out.get("error"):
        out["note"] = ("Ready VMs act alone within a minute; VMs with reserves stay "
                       "in human-only and ask for confirmation.")
    return out


@router.get("/api/config/history")
async def config_history_view(limit: int = 50) -> dict:
    """CFG5: what the watch applies and the last changes of the configuration, as the watch wrote them in its
    own directory (runs/glorfindel/config/: applied.json, history.jsonl) — read, never written here."""
    from eregion_console import config_view
    return await asyncio.to_thread(config_view.history, max(1, min(int(limit), 200)))
