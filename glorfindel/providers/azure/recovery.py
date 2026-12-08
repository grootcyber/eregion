"""What Azure says of a VM's recovery, read only (REC1, #668): facts, each with its author —
the control plane (the vault, ARM, the activity log) or the guest (what the VM's agent reports).

Imladris never restores (SEC17): a restore runs from the operator's workstation, and the
`recovery_complete` it writes stays on that host. The watch that isolated the VM reads the
recovery here instead — never from a file another host wrote, never from the model — and
glorfindel/recovery_watch.py decides what the facts prove. Read here:

  the control plane  the VM's last restore job since a moment (the vault: its status, its type,
                     its container, the point it restored); the VM's power state and the creation
                     time of its OS disk (ARM: a restore in place puts new disks on it); each Run
                     Command on the VM, who ran it, its status, and whether the platform refused it
                     (the activity log) — enough to decide the neutralization (REC1b);
  the guest          what Run Command v1 last said (the instance view: the agent writes it, root
                     on the VM can write it too) — information only: absent, it holds nothing;
                     present and contrary, the watch holds the release;

and the scripts a restored disk may replay (`_replayable_scripts`). Reads only, under Reader:
`Microsoft.RecoveryServices/vaults/backupJobs/read`, `.../recoveryPoints/read`,
`Microsoft.Compute/virtualMachines/read`, `.../instanceView/read`, `.../extensions/read`,
`.../runCommands/read`, `Microsoft.Compute/disks/read`, `Microsoft.Insights/eventtypes/values/read`
— all under `*/read`. Measured on the bench (09/11, REC1b): the instance view never carries Run
Command v1 (`RunCommandLinux` `Ready` in `vmAgent.extensionHandlers`, absent from
`instanceView.extensions`, before and after a restore); the activity log names a managed identity
and a principal with a secret alike (`caller` = object id, `claims.appid` = appId, `claims.oid` =
object id); a Run Command tried on a deallocated VM is logged `Started` then `Failed`, `Conflict`,
code `OperationNotAllowed`, under its real caller, the VM model left as it was; a restore in place
has the « Job Type » « Replace disks ». Unmeasured: in which fields the event carries that status
and that code (`_refused` reads `properties.statusCode`, else `subStatus`, then the error of
`properties.statusMessage`); where an event's `operationId` comes from (ARM, or a client that
could choose it: hence one `Started` at most per refusal, within a minute, `_refused_operations`);
and how a job names its point.
"""
from __future__ import annotations

from datetime import datetime, timezone

from eregion_core.next_link import next_link
from glorfindel.providers.azure.restore import NEUTRALIZED_MARKER, _rp_time
from glorfindel.response.ids import _parse_vm_resource_id

# The time formats a job's property bag may give a point's time in (Azure writes it as text,
# US style in the portal's exports — unmeasured): each candidate must match one of the VM's
# recovery points to the second, or the point is unreadable.
_BAG_FORMATS = ("%m/%d/%Y %I:%M:%S %p", "%m/%d/%Y %H:%M:%S", "%d/%m/%Y %I:%M:%S %p", "%d/%m/%Y %H:%M:%S",
                "%Y-%m-%d %H:%M:%S")
# Run Command v1's handlers (a type, or the extension's name): v2's commands are resources of
# their own, listed by _replayable_scripts.
_RUN_COMMAND_V1 = ("runcommandlinux", "runcommandwindows")
RUN_COMMAND_OP = "microsoft.compute/virtualmachines/runcommand/action"
# ISO8 (R-E10): the deallocation `glorfindel restore` runs right after its harmless command (the bench, 09/11).
DEALLOCATE_OP = "microsoft.compute/virtualmachines/deallocate/action"
# The activity log read at most this many pages; one left past it is an error, never « all read ».
ACTIVITY_PAGES = 20
_OID_CLAIM = "http://schemas.microsoft.com/identity/claims/objectidentifier"
_SCOPE_CLAIM = "http://schemas.microsoft.com/identity/claims/scope"
_UPN_CLAIM = "http://schemas.xmlsoap.org/ws/2005/05/identity/claims/upn"
# Where the activity log is read, and its next pages: Azure Resource Manager only — the bearer token
# goes nowhere else (SEC-H, as door._arm_paged and restore_rights, SEC8).
ARM_PREFIX = "https://management.azure.com/"
# A refusal of the platform (REC1b, measured 09/11 on a deallocated VM): the HTTP status and the
# error code ARM gives a Run Command it never sent to the guest. Any other failure may have reached
# it, and a code that can't be read is not this one.
_REFUSED_STATUS = "conflict"
_REFUSED_CODE = "operationnotallowed"
# The `Started` that goes with a refusal comes at most this long before it (about 2 s on the bench).
STARTED_WINDOW_S = 60


def _utc(value) -> datetime | None:
    """A datetime in UTC (naive: UTC), from a datetime or an ISO text; None otherwise."""
    if isinstance(value, datetime):
        dt = value
    elif isinstance(value, str) and value.strip():
        try:
            dt = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
        except ValueError:
            return None
    else:
        return None
    return (dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt).astimezone(timezone.utc)


def _bag_times(text: str) -> list[datetime]:
    """Every reading of a point's time as the property bag writes it, in UTC."""
    raw = " ".join(str(text or "").replace("UTC", "").split())
    found = []
    iso = _utc(raw)
    if iso is not None:
        found.append(iso)
    for fmt in _BAG_FORMATS:
        try:
            found.append(datetime.strptime(raw, fmt).replace(tzinfo=timezone.utc))
        except ValueError:
            continue
    return found


def _bag(details) -> dict[str, str]:
    """A job's property bag, its keys folded (spaces, case): Azure's keys carry a trailing space
    or not, by version."""
    info = getattr(getattr(details, "properties", None), "extended_info", None)
    bag = getattr(info, "property_bag", None) or {}
    return {" ".join(str(k).split()).lower(): str(v) for k, v in dict(bag).items()}


def _sections(message: str) -> tuple[str, str]:
    """(stdout, stderr) of Run Command v1's word ("Enable succeeded: [stdout] … [stderr] …"), or
    the whole message as stdout when it has no sections."""
    text = str(message or "")
    if "[stdout]" not in text:
        return text.strip(), ""
    out = text.split("[stdout]", 1)[1]
    out, _, err = out.partition("[stderr]")
    return out.strip(), err.strip()


def _callers(event: dict) -> list[str]:
    """The object ids of who made an activity log event, lowercased (SEC-H): its token's `oid`, and
    for an APPLICATION's token (a service principal, a managed identity: `activity.is_app_token`) its
    `caller` — the object id too, measured on the bench. Never an `appid`: a user's delegated token
    carries the client application's, and a user who signs in through the application a principal
    that restores uses was read as that principal. Never a user's `caller`: its UPN."""
    claims = event.get("claims") if isinstance(event.get("claims"), dict) else {}
    ids = [claims.get(_OID_CLAIM), claims.get("oid")]
    if _app_token(claims):
        ids.append(event.get("caller"))
    return sorted({str(i).strip().lower() for i in ids if i and str(i).strip() and "@" not in str(i)})


def _apps(event: dict) -> list[str]:
    """The `appid` of an application's token, lowercased — said only, never an identity: a
    GLORFINDEL_RESTORE_PRINCIPALS that names it (an appId, not an object id) is told so."""
    claims = event.get("claims") if isinstance(event.get("claims"), dict) else {}
    if not _app_token(claims):
        return []
    return sorted({str(claims[k]).strip().lower() for k in ("appid", "azp") if claims.get(k)} - {""})


def _app_token(claims: dict) -> bool:
    """`activity.is_app_token`, the claims' long names read as their short ones (an event's claims
    carry `…/claims/scope` and `…/claims/upn`)."""
    from glorfindel.providers.azure.activity import is_app_token
    return is_app_token({**claims,
                         "scp": claims.get("scp") or claims.get(_SCOPE_CLAIM) or "",
                         "upn": claims.get("upn") or claims.get(_UPN_CLAIM) or claims.get("unique_name") or ""})


def _fold(value) -> str:
    return " ".join(str(value or "").split()).lower()


def _deallocations(events: list[dict], resource_id: str) -> list[dict]:
    """ISO8 (R-E10): each deallocation event of this VM in the activity log already read — who, when, its
    status, its operation (`operationId`, folded; "" when absent), its `correlationId` (folded; "" when absent —
    LEV3c, measured 08/12: the Succeeded has an operationId of its own, its correlationId that of its Started and
    Accepted): [{"at", "callers", "caller", "status", "op_id", "corr"}], oldest first. The watch ties the neutralization to the restore by it
    (recovery_watch.neutralized_by_the_control_plane): an operation one of whose events failed ties
    nothing (r1, 3); no new read, no new right. ISO8c (B2): an event without a readable date is kept, its
    `at` "" (first in the order) — it ties its operation to nothing, never dropped from it; `caller` is the
    event's raw requester, folded (a UPN, an object id), read only to untie: an operation whose events name
    another requester is not the restore's. The proof stays `callers` (SEC-H)."""
    want = resource_id.rstrip("/").lower()
    out = []
    for e in events:
        op = str((e.get("operationName") or {}).get("value") or "").lower()
        rid = str(e.get("resourceId") or e.get("resourceUri") or want).rstrip("/").lower()
        at = _utc(e.get("eventTimestamp"))
        if op == DEALLOCATE_OP and rid == want:
            out.append({"at": at.isoformat() if at is not None else "", "callers": _callers(e),
                        "caller": _fold(e.get("caller")),
                        "status": str((e.get("status") or {}).get("value") or ""),
                        "op_id": _fold(e.get("operationId")), "corr": _fold(e.get("correlationId"))})
    return sorted(out, key=lambda d: d["at"])


def _status(event: dict) -> str:
    return _fold((event.get("status") or {}).get("value"))


def _error_code(message) -> str:
    """The top-level error code of an event's status message — a JSON text (`{"error": {"code":
    …}}`, or `{"status": "Failed", "error": {…}}`) or its object; "" when it can't be read. A code
    under `details` is not the operation's own (a long operation that failed once begun)."""
    import json
    body = message
    if isinstance(body, str):
        try:
            body = json.loads(body)
        except ValueError:
            return ""
    err = body.get("error") if isinstance(body, dict) else None
    return _fold(err.get("code")) if isinstance(err, dict) else ""


def _refused(event: dict) -> bool:
    """A Run Command the platform refused (REC1b): its event `Failed`, its HTTP status `Conflict`
    (`properties.statusCode`, else `subStatus`), its error code `OperationNotAllowed` (the status
    message). Measured on a deallocated VM: it never reached the guest, the VM model as it was.
    Anything else — another code, another status, a message that can't be read — is not."""
    if _status(event) != "failed":
        return False
    props = event.get("properties") if isinstance(event.get("properties"), dict) else {}
    status = props.get("statusCode") or (event.get("subStatus") or {}).get("value")
    return _fold(status) == _REFUSED_STATUS and _error_code(props.get("statusMessage")) == _REFUSED_CODE


def _at(event: dict) -> datetime:
    return _utc(event.get("eventTimestamp")) or datetime.min.replace(tzinfo=timezone.utc)


def _refused_operations(events: list[dict]) -> set[str]:
    """The operations (`operationId`) the platform refused: one of their events is a refusal, and
    each other one is a `Started` that goes with one refusal — AT MOST ONE per refusal, by the same
    callers, within STARTED_WINDOW_S before it (about 2 s on the bench, 09/11). A `Started` left
    over, or out of the window, or any other status (`Accepted`, `Succeeded`: it went further): not
    refused. The count and the window hold the boundary (which `Started` of the window is taken
    bears nothing). They are there because the origin of `operationId` is unmeasured: if a client
    could choose it, a command cut by the deallocation (its `Started` alone in the log) could hide
    behind a later refusal under the same id — one `Started` within a minute of the refusal leaves
    it no room."""
    groups: dict[str, list[dict]] = {}
    for e in events:
        if _fold(e.get("operationId")):
            groups.setdefault(_fold(e.get("operationId")), []).append(e)
    out = set()
    for op, group in groups.items():
        refusals = sorted((e for e in group if _refused(e)), key=_at)
        left = sorted((e for e in group if not _refused(e)), key=_at)
        if not refusals or any(_status(e) != "started" for e in left):
            continue                           # it went further than its Started: not refused
        for r in refusals:
            near = [s for s in left if _callers(s) == _callers(r)
                    and _status(s) == "started"
                    and 0 <= (_at(r) - _at(s)).total_seconds() <= STARTED_WINDOW_S]
            if near:
                left.remove(near[-1])          # one Started of the window, and only one
        if not left:
            out.add(op)
    return out


class RecoveryMixin:
    """A VM's recovery, read on Azure (part of AzureConnector)."""

    def _backup_client(self):
        """The vault's client: the test's fake when it gave one (`_backup`), else the SDK's."""
        given = getattr(self, "_backup", None)
        if given is not None:
            return given
        from azure.mgmt.recoveryservicesbackup import RecoveryServicesBackupClient
        if getattr(self, "_credential", None) is None:   # ENQ5c: made before its first use (the enquiry reads first)
            self._ensure_clients()
        return RecoveryServicesBackupClient(self._credential, self._subscription_id)

    def observed_restore(self, resource_id: str, since: str, vault: str = "", vault_rg: str = "") -> dict:
        """The last restore of this VM the vault ran since `since` (ISO 8601), read only.

        {"job": None} when there is none. Else {"job": {"name", "status", "start", "end",
        "container_named"}} — and, the job ended (whatever its status: the watch judges it):
        "point" ({"name", "time", "by": "id" | "time"} or {"time": "", "why"}); "job_type" (the
        property bag's « Job Type », "" when absent); "os_disk_created" (ISO, "" when unreadable,
        with "os_disk_why"); "power"; "run_commands" (each Run Command event on the VM since
        `since`: [{"at", "callers", "status", "refused"}], oldest first) and "deallocations" (each
        deallocation event, from the same read: [{"at", "callers", "status"}], ISO8) or "run_commands_error";
        and, the VM running, "run_command" (the guest's word since the job's end: {"neutralized":
        True | False | None, "why"}) and "replay_vectors". Facts only: nothing here says the
        recovery is proven. Raises when the vault or the VM can't be read."""
        if self.dry_run:
            return {"job": None, "dry_run": True}
        if not vault:
            from glorfindel.config import NO_VAULT_MSG
            raise RuntimeError(NO_VAULT_MSG)
        self._ensure_clients()
        rg, vm_name = _parse_vm_resource_id(resource_id)
        v_rg = vault_rg or rg
        client = self._backup_client()
        job = self._last_restore_job(client, vault, v_rg, rg, vm_name, _utc(since))
        if job is None:
            return {"job": None}
        if job.get("ambiguous"):             # LEV3 (tour 3): a candidate the vault can't date, never « none »
            return {"job": None, "ambiguous": job["ambiguous"]}
        out: dict = {"job": job}
        if not job["end"]:
            return out                         # still running: nothing ended to read
        bag = _bag(client.job_details.get(vault, v_rg, job["name"]))
        out["job_type"] = bag.get("job type", "")
        out["point"] = self._restored_point(client, bag, vault, v_rg, rg, vm_name)
        out.update(self._os_disk_created(rg, vm_name))
        try:
            events = self._activity_events(resource_id, since)     # one read: the commands, the deallocations
            out["run_commands"] = self._run_commands_on(resource_id, since, events)
            out["deallocations"] = _deallocations(events, resource_id)
        except Exception as exc:               # unreadable: the neutralization unknown, said
            out["run_commands_error"] = f"activity log unreadable: {str(exc)[:160]}"
        view = self._compute.virtual_machines.instance_view(rg, vm_name)
        out["power"] = self._power_of(view)
        if out["power"] == "running":
            out["run_command"] = self._run_command_since(view, _utc(job["end"]))
            out["replay_vectors"] = self._replayable_scripts(rg, vm_name)
        return out

    def _last_restore_job(self, client, vault: str, v_rg: str, vm_rg: str, vm_name: str,
                          since: datetime | None) -> dict | None:
        """The newest Restore job of THIS VM started after `since`: its name in the vault
        (`entity_friendly_name`), and its container — a job naming another group's is another
        VM's (two VMs of one name share a vault); one naming none is said (`container_named`)."""
        if since is None:
            return None
        want = f";{vm_rg.lower()};{vm_name.lower()}"
        best, ambiguous = None, ""
        for j in client.backup_jobs.list(vault, v_rg):
            p = getattr(j, "properties", None)
            if p is None or str(getattr(p, "operation", "") or "").lower() != "restore":
                continue
            if str(getattr(p, "entity_friendly_name", "") or "").lower() != vm_name.lower():
                continue
            container = str(getattr(p, "container_name", "") or "").lower()
            if container and not container.endswith(want):
                continue
            start = _utc(getattr(p, "start_time", None))
            if start is None:
                ambiguous = f"a restore job of the VM without a start time ({str(getattr(j, 'name', '') or '?')[:80]})"
                continue
            if start <= since:
                continue
            if best is None or start > best[0]:
                best = (start, j, p, bool(container))
        if ambiguous:          # tour 4 (Codex T3-4): never effaced by a dated job — the undated may be the last
            return {"ambiguous": ambiguous}
        if best is None:
            return None
        start, j, p, named = best
        end = _utc(getattr(p, "end_time", None))
        return {"name": str(getattr(j, "name", "") or ""), "status": str(getattr(p, "status", "") or "Unknown"),
                "start": start.isoformat(), "end": end.isoformat() if end else "", "container_named": named}

    def _restored_point(self, client, bag: dict, vault: str, v_rg: str, vm_rg: str, vm_name: str) -> dict:
        """The recovery point a restore job restored, as the VM's recovery points give it: named
        by the job's property bag (`by: "id"`), or found by the time the bag writes (`by:
        "time"`) — each reading of it must match exactly one point, to the second. Else
        {"time": "", "why"}."""
        container, item = self._resolve_backup_item_names(client, vault, v_rg, vm_rg, vm_name)
        points = {}
        for rp in client.recovery_points.list(vault, v_rg, "Azure", container, item):
            t = _utc(_rp_time(rp))
            if t is not None and getattr(rp, "name", None):
                points[str(rp.name)] = t
        named = next((bag[k] for k in ("recovery point id", "recoverypointid", "recovery point name")
                      if bag.get(k)), "")
        if named:
            name = named.rstrip("/").rsplit("/", 1)[-1]
            if name in points:
                return {"name": name, "time": points[name].isoformat(), "by": "id"}
            return {"time": "", "why": f"the point {name[:60]} the job names is not among the VM's"}
        said = bag.get("recovery point time", "")
        if not said:
            return {"time": "", "why": "the job does not say which point it restored"}
        hits = {n for n, t in points.items() for c in _bag_times(said) if abs((t - c).total_seconds()) < 1}
        if len(hits) == 1:
            name = hits.pop()
            return {"name": name, "time": points[name].isoformat(), "by": "time"}
        return {"time": "", "why": (f"“{said[:40]}” names "
                                    + ("no" if not hits else "not one single") + " point of the VM")}

    def _os_disk_created(self, rg: str, vm_name: str) -> dict:
        """When the VM's current OS disk was created (ARM): a restore in place puts new disks on the
        VM; a restore elsewhere (« Restore disks », a new VM) leaves its disk as it was."""
        try:
            vm = self._compute.virtual_machines.get(rg, vm_name)
            disk_id = str(getattr(getattr(getattr(vm.storage_profile, "os_disk", None), "managed_disk", None),
                                  "id", "") or "")
            if not disk_id:
                return {"os_disk_created": "", "os_disk_why": "the VM names no managed OS disk"}
            d_rg, d_name = _parse_vm_resource_id(disk_id)
            created = _utc(getattr(self._compute.disks.get(d_rg, d_name), "time_created", None))
            if created is None:
                return {"os_disk_created": "", "os_disk_why": "the OS disk's creation time cannot be read"}
            return {"os_disk_created": created.isoformat(), "os_disk": disk_id}
        except Exception as exc:
            return {"os_disk_created": "", "os_disk_why": f"OS disk unreadable: {str(exc)[:160]}"}

    def _run_commands_on(self, resource_id: str, since: str, events: list[dict] | None = None) -> list[dict]:
        """Every Run Command (v1, `runCommand/action`) event on this VM since `since`, from the
        activity log — the control plane's word, never the guest's: [{"at", "callers", "status",
        "refused"}], oldest first, whatever the status. A command that failed, or stayed Accepted
        or Started (cut by the deallocation), left its settings in the VM model all the same: a
        restored disk may replay it. `refused`: the platform refused it (`_refused`, and the one
        `Started` that goes with it, `_refused_operations`): it never reached the guest (REC1b). Raises when the log can't
        be read. `events`: the log already read."""
        events = self._activity_events(resource_id, since) if events is None else events
        mine = []
        want = resource_id.rstrip("/").lower()
        for e in events:
            op = str((e.get("operationName") or {}).get("value") or "").lower()
            status = str((e.get("status") or {}).get("value") or "")
            rid = str(e.get("resourceId") or e.get("resourceUri") or want).rstrip("/").lower()
            at = _utc(e.get("eventTimestamp"))
            if op != RUN_COMMAND_OP or rid != want or at is None:
                continue
            mine.append((e, {"at": at.isoformat(), "callers": _callers(e), "status": status,
                             **({"apps": _apps(e)} if _apps(e) else {})}))
        refused = _refused_operations([e for e, _ in mine])
        out = [{**r, "refused": _refused(e) or _fold(e.get("operationId")) in refused} for e, r in mine]
        return sorted(out, key=lambda e: e["at"])

    def _activity_events(self, resource_id: str, since: str) -> list[dict]:
        """The activity log's events on this resource since `since` (REST, every page): the test's
        fake when it gave one (`_activity`)."""
        given = getattr(self, "_activity", None)
        if given is not None:
            return list(given(resource_id, since))
        import requests
        start = _utc(since)
        token = self._credential.get_token("https://management.azure.com/.default").token
        url = (f"https://management.azure.com/subscriptions/{self._subscription_id}"
               "/providers/Microsoft.Insights/eventtypes/management/values")
        params = {"api-version": "2015-04-01",
                  "$filter": f"eventTimestamp ge '{start:%Y-%m-%dT%H:%M:%SZ}' and resourceUri eq '{resource_id}'",
                  "$select": ("caller,claims,operationName,operationId,correlationId,eventTimestamp,status,"
                              "subStatus,properties,resourceId")}
        events: list[dict] = []
        for _ in range(ACTIVITY_PAGES):        # bounded: a VM's few hours of events
            if not str(url).startswith(ARM_PREFIX):
                raise RuntimeError("activity log: a next page outside Azure Resource Manager, refused")
            r = requests.get(url, headers={"Authorization": f"Bearer {token}"}, timeout=20, params=params)
            if not r.ok:
                raise RuntimeError(f"activity log: {r.status_code} {r.text[:120]}")
            body = r.json()
            events += list(body.get("value") or [])
            # The end: no nextLink, null or "" (PGN1); any other value, the log not read whole: raises.
            url, params = next_link(body), None
            if url is None:
                return events
        # Pages left past the bound: what they hold is unknown — the last command among them, maybe.
        raise RuntimeError(f"activity log: more than {ACTIVITY_PAGES} pages, the rest is not read")

    @staticmethod
    def _power_of(view) -> str:
        for s in getattr(view, "statuses", None) or []:
            code = str(getattr(s, "code", "") or "")
            if code.lower().startswith("powerstate/"):
                return code.split("/", 1)[1].lower() or "unknown"
        return "unknown"

    @staticmethod
    def _run_command_since(view, end: datetime | None) -> dict:
        """What Run Command v1 last said on the VM — the GUEST's word: its agent writes it, root on
        the VM can too. Read after the restore's end: the harmless command (NEUTRALIZED_MARKER,
        nothing on stderr) → neutralized; another word → not; no word since the restore → None.
        Information, never a proof: the activity log decides, and a word present and contrary holds
        the release (recovery_watch, REC1b). On the bench the instance view never carries Run
        Command v1 (09/11): None."""
        latest = None
        for ext in getattr(view, "extensions", None) or []:
            kind = f"{getattr(ext, 'type', '') or ''} {getattr(ext, 'name', '') or ''}".lower()
            if not any(k in kind for k in _RUN_COMMAND_V1):
                continue
            for s in getattr(ext, "statuses", None) or []:
                at = _utc(getattr(s, "time", None))
                if at is not None and (latest is None or at > latest[0]):
                    latest = (at, str(getattr(s, "message", "") or ""))
        if latest is None:
            return {"neutralized": None, "why": "no word of Run Command on the VM"}
        if end is None or latest[0] <= end:
            return {"neutralized": None, "why": "Run Command has said nothing since the restore's end"}
        out, err = _sections(latest[1])
        if out == NEUTRALIZED_MARKER and not err:
            return {"neutralized": True, "why": ""}
        return {"neutralized": False,
                "why": "the last Run Command replayed is not Glorfindel's harmless one"}
