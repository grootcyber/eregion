"""The console's routes of the configuration — out of api.py (its ceiling, WCH1): a VM's mode, the default
mode, and since CFG5 (#1319, docs/design/configuration-console.md §4) the history and what the watch applies.

**The mode, two ways.** Behind ``EREGION_CONFIG_QUEUE=1`` (and the queue, ``EREGION_ACTION_QUEUE=1``), the
console never writes glorfindel-config.yaml (it mounts it read-only): it reads the file, notes its digest
(``base``), and deposits a request of the configuration signed by its key (``runs/console/queue/``); the
watch checks it, writes the file, keeps the history, and its receipt is followed by ``GET /api/queue/<id>``
(the page's ``_settled``). Off, the console writes the mode itself, as before CFG5 (Q5) — the watch sees that
write and says it in the history, as an edit from outside (L5).

The readiness (L6) runs here first, whatever the way: no VM leaves human_only without its reserves shown.
"""
from __future__ import annotations

import asyncio

from fastapi import APIRouter

router = APIRouter()


def _api():
    from eregion_console import api
    return api


def _queue_on() -> bool:
    from eregion_core.action_queue import config_queue_enabled
    return config_queue_enabled()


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


@router.on_event("startup")
async def _say_the_config_mount() -> None:
    """CFG5: with the flag, the console says at its start whether it still mounts the file writable — it
    should not (the watch alone writes it: EREGION_CONFIG_CONSOLE_MOUNT=ro)."""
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
    acknowledged (`acknowledged`: the reserve codes the operator was shown)."""
    api = _api()
    if api._read_only():
        return {"error": api._READ_ONLY_MODE}
    from glorfindel.readiness import activation_refusal
    assessment = await asyncio.to_thread(api._assess_vm, vm_name)
    if "error" in assessment:
        return assessment
    refusal = activation_refusal(assessment, (body or {}).get("acknowledged"))
    if refusal:
        return {"error": refusal, "readiness": assessment}
    if _queue_on():
        out = await _ask("set_mode", {"vm": vm_name, "mode": "non_disruptive"}, vm=vm_name, mode="non_disruptive")
        if out.get("error"):
            return out
        path = "runs/console/queue"
    else:
        try:
            from glorfindel.config import set_asset_mode
            path = await asyncio.to_thread(set_asset_mode, vm_name, "non_disruptive")
        except OSError:
            return {"error": api._CFG_READONLY_MSG}
        except Exception as e:
            return {"error": str(e)}
        out = {"ok": True, "vm": vm_name, "mode": "non_disruptive", "path": str(path)}
    # What the operator was shown and accepted: the watch's gate reads it (a reserve
    # that appears later puts the VM back in human_only).
    from glorfindel import readiness as _rd
    rid = api._resolve_vm(vm_name) or ""
    await asyncio.to_thread(_rd.record_assessment, assessment, rid)
    await asyncio.to_thread(_rd.acknowledge, rid or assessment["vm"], assessment["reserve_codes"], "war-room")
    await asyncio.to_thread(_rd.resolve_card, rid or assessment["vm"])
    return {**out, "acknowledged": assessment["reserve_codes"]}


@router.post("/api/autonomy/{vm_name}")
async def set_autonomy_mode(vm_name: str, body: dict) -> dict:
    """Set the autonomy mode for an asset and persist to glorfindel-config.yaml.

    Switching TO autonomous response goes through the readiness check, like
    /api/activate: no VM leaves human_only without its reserves having been shown."""
    api = _api()
    if api._read_only():
        return {"error": api._READ_ONLY_MODE}
    mode = body.get("mode", "")
    if mode == "non_disruptive":
        return await activate(vm_name, body)
    try:
        if _queue_on():
            if mode != "human_only":
                return {"error": f"mode: human_only or non_disruptive, not {str(mode)[:40]!r}"}
            out = await _ask("set_mode", {"vm": vm_name, "mode": mode}, vm=vm_name, mode=mode)
            if out.get("error"):
                return out
        else:
            from glorfindel.config import set_asset_mode
            path = await asyncio.to_thread(set_asset_mode, vm_name, mode)
            out = {"ok": True, "vm": vm_name, "mode": mode, "path": str(path)}
        if mode == "human_only":
            # Back to observation: a later activation shows the reserves again.
            from glorfindel import readiness as _rd
            await asyncio.to_thread(_rd.revoke, vm_name)
            await asyncio.to_thread(_rd.resolve_card, vm_name)
        return out
    except ValueError as e:
        return {"error": str(e)}
    except OSError:
        return {"error": api._CFG_READONLY_MSG}
    except Exception as e:
        return {"error": str(e)}


@router.patch("/api/config/autonomy/default")
async def set_autonomy_default(body: dict) -> dict:
    """Set the global default autonomy mode and persist to glorfindel-config.yaml.

    Autonomous by default is safe for VMs created later: the watch checks each VM it
    discovers, and only a ready one acts alone (L6 gate); the others stay in human_only
    with a card asking to confirm their reserves."""
    api = _api()
    if api._read_only():
        return {"error": api._READ_ONLY_MODE}
    mode = body.get("mode", "")
    note = ("Ready VMs act alone within a minute; VMs with reserves stay "
            "in human-only and ask for confirmation.") if mode == "non_disruptive" else ""
    try:
        if _queue_on():
            if mode not in ("human_only", "non_disruptive"):
                return {"error": f"mode: human_only or non_disruptive, not {str(mode)[:40]!r}"}
            out = await _ask("set_default_mode", {"mode": mode}, mode=mode)
        else:
            from glorfindel.config import set_default_mode
            path = await asyncio.to_thread(set_default_mode, mode)
            out = {"ok": True, "mode": mode, "path": str(path)}
        if note and not out.get("error"):
            out["note"] = note
        return out
    except ValueError as e:
        return {"error": str(e)}
    except OSError:
        return {"error": api._CFG_READONLY_MSG}
    except Exception as e:
        return {"error": str(e)}


@router.get("/api/config/history")
async def config_history_view(limit: int = 50) -> dict:
    """CFG5: what the watch applies and the last changes of the configuration, as the watch wrote them in its
    own directory (runs/glorfindel/config/: applied.json, history.jsonl) — read, never written here."""
    from eregion_console import config_view
    return await asyncio.to_thread(config_view.history, max(1, min(int(limit), 200)))
