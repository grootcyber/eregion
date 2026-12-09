"""The scheduled drill, from the operator's machine (DRL1a, docs/design/drill-banc.md §2.1, §3.1,
§5.1; its rhythm, DRL2b, docs/design/drill-rythme.md): ``make orodruin-drill-check``, ``-arm`` and
``-disarm``, and the three steps of the kill.

What runs on Orodruin goes by SSH, the host key pinned (``DRILL_ORO_SSH``, the Makefile's
ORO_SSH); what is written in the channel and on the scheduled start goes by the operator's own
``az login`` — never Orodruin's identity:

    check   dry: the drill read in Orodruin's image (its fingerprint, its schedule), the rhythm
            (DAYS= AT= given, else the arming's on the disk, else the drill file's — handed to the
            image's own check, which says it and its next occurrence), the contract, the watch, the
            permit, the targets; the scheduled start of DRL1c, its days and hour, and its state
            (``properties.state``, the same read) said against the arming on the disk — « armed but
            scheduled start disabled: re-arm » after an apply that redeployed it; the shutdown of
            23:00 UTC; the channel's retention; the cost. Nothing is written, on Orodruin or Azure.
    arm     DRILL= TARGETS=VM_NAME (several: VM_A,VM_B) — never ``all`` — [DAYS=tue,fri AT=HH:MM, both
            or neither: the drill file's rhythm when neither, DRL2b]: refused unless the rhythm is
            within the image's cap (``drill.read_rhythm``), unless the scheduled start exists and wakes
            Orodruin each armed day at the hour less 20 min (« apply first »), unless the drill's
            budget ends before Orodruin's shutdown of 23:00 UTC (a warning when only the service's
            ceiling passes it: ``shutdown_guard``, DRL1e), and unless the permit outlives the
            rhythm's longest gap (``retention_guard``); then the arming (~/drill/armed.json, mode
            600, the rhythm in it when given), the units (eregion-drill.timer, eregion-drill.service),
            the timer enabled; the permit written, the scheduled start enabled, the pulse « armed »
    disarm  the timer disabled and its units removed, the arming removed, the permit removed, the
            scheduled start disabled, the pulse « disarmed »: each step said, exit 1 if one fails

The scheduled start (DRL1c, the contract fixed here): Terraform's output ``drill_autostart_id``
(``DRILL_AUTOSTART``), the resource id of a Logic App (``Microsoft.Logic/workflows``) whose one
trigger is a weekly ``Recurrence`` in UTC (``frequency: Week``, ``interval: 1``, ``timeZone: UTC``,
``schedule: {weekDays: [<day>, …], hours: [<h>], minutes: [<m>]}``: one to seven days since DRL2b, the
same hour and minute for each), created ``Disabled``, its state
ignored by Terraform; enabled by the arming (``POST …/enable``), disabled by the disarming and the
kill (``POST …/disable``), api-version 2019-05-01. The Makefile reads it from
``terraform output -json`` (``autostart-id``, below), in three cases: the output absent (DRL1c not
applied), « no scheduled start »; Terraform's state unreadable (``az login``, the backend), the
sentinel ``unreadable``, an error for the kill and the disarming — never taken for absent; an id,
read. A 404 on the id: « no scheduled start ». Anything else unreadable: an error.

The channel's retention (DRL2b, drill-rythme.md §7.1): Terraform's output ``channel_retention_days``,
read from the same ``terraform output -json`` (``retention``, below): absent (a module applied before
DRL2b), judged at the variable's floor, 8 days, and said; unreadable, the arming refused —
``RETENTION=<days>`` to give it, as ``AUTOSTART=<id>``. The output first (DRL2e): ``RETENTION=`` is
taken only when the state does not read; the output read, a different ``RETENTION=`` is said, never
judged. A value given too high can only close, without the arming saying it: a permit not rewritten
in time expires, and the occurrence refuses (``no_permit``).

The disarming reads neither ``DRILL`` nor ``TARGETS`` (DRL2e): nothing it does not use stops it. An
arming that fails once its file is written stops the timer before saying it is partial. A failure at
the file's own step stops nothing: written by a rename, the previous arming stands whole — but for
the connection lost just after the rename, which leaves the new file beside the old timer and permit
(the image refuses, ``permit_mismatch``; the failure says the command of the disarming). A Ctrl-C amid
the arming stops nothing either (``KeyboardInterrupt``): make orodruin-drill-disarm, or arm again.

    python infra/orodruin/drill_ops.py check|arm|disarm
    terraform output -json | python infra/orodruin/drill_ops.py autostart-id|retention
"""
from __future__ import annotations

import json
import os
import re
import shlex
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from eregion_core import drill as dr  # noqa: E402
from eregion_core import drill_arming as da  # noqa: E402
from eregion_core import exercise_channel as xc  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
from kill_bounds import AzError, Failed, not_found  # noqa: E402 — an `az` error's bounded fields (KIL2 r1, KIL3)

ARM = "https://management.azure.com"
LOGIC_API = "2019-05-01"
# The scheduled start wakes Orodruin this long before the drill's hour (§5.1).
LEAD_MIN = 20
# Orodruin's DevTest shutdown, every day at 23:00 UTC (drill_autostart.tf, daily_recurrence_time),
# in minutes past midnight UTC.
SHUTDOWN_MIN = 23 * 60
# The service's ceiling (RuntimeMaxSec); the grace docker gives its container (docker stop --time);
# and systemd's bound on the whole stop (TimeoutStopSec), after which it kills: the occurrence's last
# second is RUNTIME_MAX_S + TIMEOUT_STOP_S after its hour, never later (DRL1e).
RUNTIME_MAX_S, STOP_S, TIMEOUT_STOP_S = 3600, 90, 120
SERVICE_BOUND_S = RUNTIME_MAX_S + TIMEOUT_STOP_S
SERVICE, TIMER = "eregion-drill.service", "eregion-drill.timer"
UNIT_DIR = "/etc/systemd/system"
IMAGE = "eregion-annatar:orodruin"
CONTAINER = "eregion-drill"
# As ORO_HARDEN in the Makefile: every injector's docker run on Orodruin.
HARDEN = "--read-only --tmpfs /tmp --cap-drop ALL --security-opt no-new-privileges:true"
# As ORO_EXEC_HOME in the Makefile (R2BZ): the one executable tmpfs of Annatar's runs, where its
# control-plane adapter builds the run HOME (annatar/executors/stratus_host.py, EXEC_HOME) and
# Terraform executes its providers; /tmp stays noexec. The drill plays Annatar's runs only (a
# technique, never a fault in v1: eregion_core/drill.py), so its service gets it (DRL1d).
EXEC_HOME = "--tmpfs /stratus-home:exec"
# The options of the drill's docker run, those of ORO_RUN (Annatar's runs on Orodruin): ORO_HARDEN
# then ORO_EXEC_HOME, no more, no less (tests/unit/test_drill_ops.py reads them in the Makefile).
RUN_OPTS = f"{HARDEN} {EXEC_HOME}"
_LOGIC_ID = re.compile(r"/subscriptions/[0-9a-fA-F-]{36}/resourceGroups/[-\w._()]{1,90}/providers/"
                       r"Microsoft\.Logic/workflows/[A-Za-z0-9][A-Za-z0-9._-]{0,79}", re.ASCII)
_WEEKDAYS = {"Monday": "mon", "Tuesday": "tue", "Wednesday": "wed", "Thursday": "thu",
             "Friday": "fri", "Saturday": "sat", "Sunday": "sun"}
_USER = re.compile(r"[a-z_][a-z0-9_-]{0,31}")
# DRL1c's output, and what the Makefile says when Terraform's state does not read.
AUTOSTART_OUTPUT = "drill_autostart_id"
UNREADABLE = "unreadable"
# DRL2b (drill-rythme.md §7.1): the channel's retention, Terraform's output; absent, the floor its
# variable's validation holds every applied state to (variables.tf, channel_retention_days >= 8).
RETENTION_OUTPUT = "channel_retention_days"
RETENTION_FLOOR_DAYS = 8


class AzFailed(AzError):
    """An `az` of the drill's own commands in error, said as the kill's (kill_bounds.AzError, KIL3): its first
    words, its exit code, the Azure error code or the HTTP reason recognised (az_fields) — never a line of its
    stderr, which may carry a scope, an object id or a message of the answer. What read_autostart judges: its
    bounded fields, never its text."""


def az(args: list[str]) -> str:
    r = subprocess.run(["az", *args], capture_output=True, text=True)
    if r.returncode:
        raise AzFailed(args, r.returncode, r.stderr)
    return r.stdout


# ── The scheduled start of DRL1c (a Logic App), by the operator's identity ───────────────

def read_autostart(logic_id: str, run: Callable = az) -> dict | None:
    """The Logic App, as ARM says it — None when there is none (no id given, or not found).
    Anything else that fails raises: unreadable, never taken for absent."""
    if not logic_id:
        return None
    if logic_id == UNREADABLE:
        raise Failed("the scheduled start unreadable: Terraform's state of Orodruin did not read "
                           "(az login? make orodruin-init?) — never taken for absent; AUTOSTART=<id> to give it")
    if not _LOGIC_ID.fullmatch(logic_id):
        raise Failed("DRILL_AUTOSTART is not a Logic App's resource id")
    try:
        out = run(["rest", "--method", "get", "--url", f"{ARM}{logic_id}?api-version={LOGIC_API}", "-o", "json"])
    except RuntimeError as e:
        # A 404 by the error's form alone (`az rest`'s HTTP reason, else a typed prefix code: KIL2 r2) —
        # the kill's `az` copies no text, and a text is never read for « absent ».
        if not_found(e):
            return None
        raise
    doc = json.loads(out or "{}")
    if not isinstance(doc, dict):
        raise Failed("the Logic App read is not an object")
    return doc


def autostart_at(workflow: dict) -> tuple[tuple[str, ...], str]:
    """(its days in the week's order, HH:MM UTC) of the Logic App's one trigger — ValueError unless it
    is one weekly Recurrence in UTC, on one to seven days, each once, at one hour and one minute, the
    same for each day (DRL2b)."""
    triggers = ((workflow.get("properties") or {}).get("definition") or {}).get("triggers") or {}
    if not isinstance(triggers, dict) or len(triggers) != 1:
        raise ValueError("not one trigger")
    trigger = next(iter(triggers.values()))
    if not isinstance(trigger, dict) or trigger.get("type") != "Recurrence":
        raise ValueError("its trigger is not a Recurrence")
    rec = trigger.get("recurrence") or {}
    if rec.get("frequency") != "Week" or int(rec.get("interval", 0)) != 1 or rec.get("timeZone", "UTC") != "UTC":
        raise ValueError("its recurrence is not weekly, in UTC")
    sched = rec.get("schedule") or {}
    days, hours, minutes = sched.get("weekDays") or [], sched.get("hours") or [], sched.get("minutes") or []
    if (not isinstance(days, list) or not 1 <= len(days) <= len(_WEEKDAYS)
            or any(not isinstance(d, str) or d not in _WEEKDAYS for d in days) or len(set(days)) != len(days)
            or len(hours) != 1 or len(minutes) != 1):
        raise ValueError("its recurrence is not days of the week, each once, at one hour and one minute")
    h, m = int(hours[0]), int(minutes[0])
    if not (0 <= h <= 23 and 0 <= m <= 59):
        raise ValueError("its hour is not an hour")
    return tuple(sorted((_WEEKDAYS[d] for d in days), key=dr.DAYS.index)), f"{h:02d}:{m:02d}"


def autostart_id(outputs: str) -> str:
    """The scheduled start's id from ``terraform output -json``: "" when the output is absent or
    null (DRL1c not applied), the id when it is one, else ``UNREADABLE`` — never an absence."""
    try:
        doc = json.loads(outputs)
    except ValueError:
        return UNREADABLE
    if not isinstance(doc, dict):
        return UNREADABLE
    if AUTOSTART_OUTPUT not in doc:
        return ""
    out = doc[AUTOSTART_OUTPUT]
    value = out.get("value") if isinstance(out, dict) else UNREADABLE
    if value is None or value == "":
        return ""
    return value if isinstance(value, str) and _LOGIC_ID.fullmatch(value) else UNREADABLE


def retention_days(outputs: str) -> str:
    """The channel's retention from ``terraform output -json`` (DRL2b): "" when the output is absent
    (a module applied before DRL2b), its days when they are a whole number of at least one, else
    ``UNREADABLE`` — never an absence."""
    try:
        doc = json.loads(outputs)
    except ValueError:
        return UNREADABLE
    if not isinstance(doc, dict):
        return UNREADABLE
    if RETENTION_OUTPUT not in doc:
        return ""
    out = doc[RETENTION_OUTPUT]
    value = out.get("value") if isinstance(out, dict) else None
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return str(value) if isinstance(value, int) and not isinstance(value, bool) and value >= 1 else UNREADABLE


def expected_at(schedule: dr.Schedule) -> tuple[tuple[str, ...], str]:
    """Each armed day's hour less LEAD_MIN: (the days the scheduled start wakes Orodruin, in the
    week's order; its HH:MM) — every day carried back across midnight together (DRL2b)."""
    totals = [(w * 1440 + schedule.minutes - LEAD_MIN) % (7 * 1440) for w in schedule.weekdays]
    hm = totals[0] % 1440
    return (tuple(sorted((dr.DAYS[t // 1440] for t in totals), key=dr.DAYS.index)),
            f"{hm // 60:02d}:{hm % 60:02d}")


def autostart_value(schedule: dr.Schedule) -> str:
    """``drill_autostart_at`` as the user's .tfvars writes it for this rhythm (« tue,fri 18:40 »)."""
    days, at = expected_at(schedule)
    return f"{','.join(days)} {at}"


def autostart_state(workflow: dict) -> str:
    """The Logic App's ``properties.state`` as ARM says it (``Enabled``, ``Disabled``, …) — "" when
    it does not read. Only ``Enabled`` wakes Orodruin."""
    props = workflow.get("properties") if isinstance(workflow, dict) else None
    state = props.get("state") if isinstance(props, dict) else None
    return state if isinstance(state, str) else ""


def _crosses_shutdown(start_s: int, end_s: int) -> bool:
    """Whether a shutdown of 23:00 UTC falls in [start_s, end_s], seconds from Monday 00:00 UTC (the
    week's edges carried across: a wake on Sunday before midnight, an end on Monday after it)."""
    first = SHUTDOWN_MIN * 60 - 86400
    return any(start_s <= first + k * 86400 <= end_s for k in range(10))


def shutdown_guard(schedule: dr.Schedule) -> tuple[str, str]:
    """The drill against Orodruin's shutdown of 23:00 UTC (DRL1e, docs/design/drill-banc.md §16):
    (``refuse``, why) when a shutdown falls between the scheduled start's wake (the drill's hour less
    LEAD_MIN) and the drill's hour plus its ``max_run_s`` — the budget the drill declares cut for
    certain; (``warn``, why) when it falls only before the service's bound (``RuntimeMaxSec``, then
    ``TimeoutStopSec``, systemd's bound on the stop) — an occurrence slow to start may be cut; ("", "")
    when neither. Judged once, whatever its days (DRL2b): the hour is the same every armed day, and
    the shutdown every day's — one day of the week reads as all of them (a Tuesday here)."""
    at = 86400 + schedule.minutes * 60
    wake, budget, ceiling = at - LEAD_MIN * 60, at + schedule.max_run_s, at + SERVICE_BOUND_S
    hm = f"{SHUTDOWN_MIN // 60:02d}:{SHUTDOWN_MIN % 60:02d}"
    if _crosses_shutdown(wake, budget):
        return "refuse", (f"the drill ({schedule.said()} UTC, max_run_s {schedule.max_run_s} s) ends "
                          f"after Orodruin's shutdown of {hm} UTC: the occurrence would be cut — an earlier "
                          "schedule, or a shorter max_run_s")
    if _crosses_shutdown(budget, ceiling):
        return "warn", (f"the drill's max_run_s ends before Orodruin's shutdown of {hm} UTC, not the service's "
                        f"bound ({RUNTIME_MAX_S} s, then at most {TIMEOUT_STOP_S} s to stop): an occurrence slow "
                        "to start "
                        "may be cut")
    return "", ""


def longest_gap(schedule: dr.Schedule) -> int:
    """The rhythm's longest gap between two slots, in days: 7 for one day a week (DRL2b)."""
    w = sorted(schedule.weekdays)
    return max(b - a for a, b in zip(w, w[1:] + [w[0] + 7]))


def _days(value: str) -> int:
    """A number of days written in ASCII digits, at least 1; 0 else (DRL2e: ``²`` is a digit to
    ``str.isdigit``, not to ``int``)."""
    return int(value) if value.isascii() and value.isdigit() and int(value) >= 1 else 0


def retention_guard(schedule: dr.Schedule, retention: str, given: str = "") -> tuple[str, str]:
    """The permit against the channel's retention (drill-rythme.md §7.1): each occurrence rewrites the
    permit, and the channel deletes a blob not rewritten for more than its retention. (``refuse``,
    why) when the rhythm's longest gap plus one day passes it — the day is the margin a slot played
    up to 30 min late needs — or when it does not read; ("", what was judged) else. ``retention``:
    the Makefile's reading of Terraform's output (``retention_days``), "" when absent (judged at the
    floor, and said), ``unreadable`` when the state did not read. ``given``: ``RETENTION=``, taken
    only when the state did not read (DRL2e); the output read, it is judged and the difference said."""
    origin = ""
    if retention == UNREADABLE:
        if not given:
            return "refuse", ("the channel's retention unreadable: Terraform's state of Orodruin did not read "
                              "(az login? make orodruin-init?) — RETENTION=<days> to give it, as "
                              "AUTOSTART=<id>")
        days, origin = _days(given), "; given by RETENTION=, Terraform's state unreadable"
        if not days:
            return "refuse", f"RETENTION={given[:20]!r} is not a number of days"
    elif retention:
        days = _days(retention)
        if not days:
            return "refuse", f"{RETENTION_OUTPUT}={retention[:20]!r} is not a number of days"
    else:
        days, origin = RETENTION_FLOOR_DAYS, (f"; no {RETENTION_OUTPUT} in Terraform's outputs (a module "
                                              f"applied before DRL2b): its floor")
    if given and retention != UNREADABLE and given != retention:
        origin += (f"; RETENTION={given[:20]} not taken: Terraform's state read, its output is judged "
                   f"(RETENTION= only when the state does not read)")
    gap = longest_gap(schedule)
    if gap + 1 > days:
        return "refuse", (f"the permit would expire: the rhythm's longest gap ({gap} days) plus one day passes the "
                          f"channel's retention ({days} days{origin}) — a permit not rewritten for more than "
                          f"{days} days is deleted, and the drill refused (no_permit)")
    return "", (f"the permit outlives the rhythm: its longest gap ({gap} days) plus one day is within the "
                f"channel's retention ({days} days{origin})")


def _hm(minutes: int) -> str:
    return f"{minutes // 60} h {minutes % 60:02d}"


def cost_line(schedule: dr.Schedule) -> str:
    """What the rhythm costs in Orodruin up (drill-rythme.md §9): from the scheduled start's wake to
    the shutdown of 23:00 UTC, each occurrence — said, never refused: a cost, not a guard."""
    wake = (schedule.minutes - LEAD_MIN) % 1440
    up = (SHUTDOWN_MIN - wake) % 1440 or 1440
    n = len(schedule.days)
    return (f"cost: Orodruin up ~{_hm(up)} per occurrence (woken {wake // 60:02d}:{wake % 60:02d}, shut down "
            f"at 23:00 UTC), ~{_hm(up * n)} a week at {n} occurrence{'s' if n > 1 else ''}")


def set_autostart(logic_id: str, enabled: bool, run: Callable = az) -> None:
    run(["rest", "--method", "post", "--url",
         f"{ARM}{logic_id}/{'enable' if enabled else 'disable'}?api-version={LOGIC_API}"])


# ── The units (§2.1) ─────────────────────────────────────────────────────────────────

def units(schedule: dr.Schedule, user: str) -> dict[str, str]:
    """eregion-drill.timer and eregion-drill.service, for Orodruin's admin user (its home holds
    orodruin.env, ~/runs and ~/drill)."""
    if not _USER.fullmatch(user or ""):
        raise ValueError(f"not a user name: {user!r}")
    home = f"/home/{user}"
    mounts = " ".join(f"-v {home}/runs/{w}:/app/runs/{w}" for w in ("annatar", "gothmog", "orodruin"))
    timer = (
        "[Unit]\n"
        "Description=Eregion: the drill of the week (DRL1), armed by the operator\n\n"
        "[Timer]\n"
        f"OnCalendar={schedule.on_calendar()}\n"
        "Persistent=false\n"
        "AccuracySec=1min\n"
        f"Unit={SERVICE}\n\n"
        "[Install]\n"
        "WantedBy=timers.target\n")
    service = (
        "[Unit]\n"
        "Description=Eregion: one occurrence of the drill of the week (DRL1)\n"
        "Requires=docker.service\n"
        "After=docker.service\n\n"
        "[Service]\n"
        "Type=simple\n"
        f"User={user}\n"
        f"WorkingDirectory={home}\n"
        f"ExecStartPre=-/usr/bin/docker rm -f {CONTAINER}\n"
        f"ExecStart=/usr/bin/docker run --rm --pull never --init --name {CONTAINER} {RUN_OPTS} "
        f"--env-file orodruin.env {mounts} -v {home}/drill:/app/drill:ro {IMAGE} "
        "python -m eregion_core.scheduled_drill run\n"
        f"ExecStop=-/usr/bin/docker stop --time {STOP_S} {CONTAINER}\n"
        f"TimeoutStopSec={TIMEOUT_STOP_S}\n"
        f"RuntimeMaxSec={RUNTIME_MAX_S}\n")
    return {TIMER: timer, SERVICE: service}


# ── Orodruin, by SSH (the host key pinned) ───────────────────────────────────────────

class Orodruin:
    """One remote command on Orodruin: ``(code, stdout, stderr)``. Never a prompt."""

    def __init__(self, ssh: str | list[str], run=subprocess.run):
        self.base = shlex.split(ssh) if isinstance(ssh, str) else list(ssh)
        if len(self.base) < 2 or self.base[0] != "ssh" or self.base[-1].endswith("@"):
            raise RuntimeError("no Orodruin to reach (DRILL_ORO_SSH: make orodruin-up, ORO_SSH_FINGERPRINT)")
        self._run = run

    def __call__(self, command: str, stdin: str | None = None) -> tuple[int, str, str]:
        argv = [*self.base[:-1], "-o", "BatchMode=yes", "-o", "ConnectTimeout=15", self.base[-1], command]
        r = self._run(argv, input=stdin, capture_output=True, text=True, timeout=300)
        return r.returncode, r.stdout or "", r.stderr or ""


def _must(oro, command: str, what: str, stdin: str | None = None) -> str:
    code, out, err = oro(command, stdin)
    if code:
        last = (err.strip().splitlines() or [f"exit {code}"])[-1]
        raise RuntimeError(f"{what}: {last}"[:300])
    return out


DISARM_UNITS = (f"sudo -n systemctl disable --now {TIMER} >/dev/null 2>&1; "
                f"sudo -n rm -f {UNIT_DIR}/{TIMER} {UNIT_DIR}/{SERVICE} && sudo -n systemctl daemon-reload && "
                f"test ! -e {UNIT_DIR}/{TIMER} && test ! -e {UNIT_DIR}/{SERVICE}")
DISARM_FILE = "rm -f drill/armed.json && test ! -e drill/armed.json"


# ── The pulse and the permit, by the operator's identity ─────────────────────────────

def _now() -> datetime:
    return datetime.now(timezone.utc)


def write_pulse(doc: dict, *, channel: str, credential=None, put=None) -> None:
    if not xc.publish_drill(xc.DRILL_BLOB, da.read_pulse(doc), channel=channel, credential=credential, put=put):
        raise Failed("no exercise channel: the pulse not written")


def disarmed_pulse(reason: str, *, channel: str, credential=None, get=None, now=_now) -> dict:
    """The pulse ``disarmed (<reason>)``: the drill, its fingerprint, its last occurrence kept from
    the pulse in the channel when it reads — else said unknown (empty)."""
    keep = {}
    try:
        doc, _ = xc.read_drill(xc.DRILL_BLOB, channel=channel, credential=credential, get=get)
        if doc is not None:
            keep = da.read_pulse(doc)
    except (RuntimeError, da.ArmingRefused, OSError):
        keep = {}
    return da.pulse(state="disarmed", reason=reason, drill=keep.get("drill", ""),
                    sha256=keep.get("sha256", ""), next_at="", last=keep.get("last"),
                    image=keep.get("image", ""), at=now().isoformat())


def kill_steps(logic_id: str, *, channel: str, run: Callable = az, credential=None, get=None, put=None,
               delete=None, dry_run: bool = False, say=print, now=_now, cli: Callable | None = None,
               said: dict | None = None) -> dict:
    """The kill's three steps for the drill (§3.1), by the operator's identity: the scheduled start
    disabled, the permit removed, the pulse written ``disarmed (killed)``. Each raises on failure —
    the kill says it and goes on (eregion_core/orodruin.py ``kill``). ``cli``: the kill's own
    ``az login`` credential; ``said``: what each step did, for the kill's summary (``summary``)."""
    said = {} if said is None else said

    def cred():
        return credential or (cli or _cli_credential)()

    def disable_start() -> None:
        if dry_run:
            what = {"": "none given", UNREADABLE: "Terraform's state unreadable"}.get(logic_id, "the Logic App")
            say(f"[dry-run] disable the scheduled start ({what})")
            return
        if read_autostart(logic_id, run) is None:
            said["disable_start"] = "no scheduled start"
            say("drill: no scheduled start (DRL1c not applied, or gone)")
            return
        try:
            set_autostart(logic_id, False, run)
        except RuntimeError as e:
            # Gone between the read and the POST (KIL2 r2): a 404 by the same bounded fields is « no
            # scheduled start »; anything else (a 403…) stays a failure of the step.
            if not not_found(e):
                raise
            said["disable_start"] = "no scheduled start"
            say("drill: no scheduled start (DRL1c not applied, or gone)")
            return
        said["disable_start"] = "scheduled start disabled"
        say("drill: scheduled start disabled")

    def remove_permit() -> None:
        if not channel:
            raise Failed("no exercise channel given: the drill's permit was not removed")
        if dry_run:
            say("[dry-run] remove the drill's permit from the channel")
            return
        gone = xc.delete_drill(xc.PERMIT_BLOB, channel=channel, credential=cred(), delete=delete)
        said["remove_permit"] = "permit removed" if gone else "no permit in the channel"
        say(f"drill: {said['remove_permit']}")

    def disarm() -> None:
        if not channel:
            raise Failed("no exercise channel given: the drill's pulse was not written")
        if dry_run:
            say("[dry-run] write the drill's pulse: disarmed (killed)")
            return
        c = cred()
        write_pulse(disarmed_pulse("killed", channel=channel, credential=c, get=get, now=now),
                    channel=channel, credential=c, put=put)
        said["disarm"] = "pulse disarmed (killed)"
        say("drill: pulse written, disarmed (killed)")

    return {"disable_start": disable_start, "remove_permit": remove_permit, "disarm": disarm}


def summary(said: dict) -> str:
    """The kill's last line for the drill, from what its steps did — never a disabling or a removal
    that did not happen (« drill: scheduled start disabled, permit removed; refused until
    re-armed » when both did)."""
    parts = [said.get("disable_start", "scheduled start not checked"),
             said.get("remove_permit", "permit not checked")]
    return f"drill: {', '.join(parts)}; refused until re-armed"


def _cli_credential():
    # The operator's own `az login`, as the kill takes it (infra/orodruin/kill.py, the adapter that
    # imports the SDK: MC0) — never DefaultAzureCredential. The kill passes its own (``cli``):
    # this import serves this script's own commands, run as __main__.
    from kill import _cli_credential as cli
    return cli()


# ── check, arm, disarm ───────────────────────────────────────────────────────────────

def _fingerprint(oro, oro_run: str, name: str) -> dict:
    out = _must(oro, f"{oro_run} python -m eregion_core.scheduled_drill fingerprint {shlex.quote(name)}",
                f"the drill {name} in Orodruin's image")
    try:
        fp = json.loads(out.strip().splitlines()[-1])
    except (ValueError, IndexError):
        raise RuntimeError(f"the drill {name} in Orodruin's image: its fingerprint does not read") from None
    if fp.get("drill") != name:
        raise RuntimeError(f"Orodruin's image read another drill than {name}")
    return fp


def _schedule(fp: dict) -> dr.Schedule:
    """The drill file's schedule, as the image's fingerprint says it: its days (DRL2a), else its one
    day (an image before DRL2a)."""
    days = tuple(fp["days"]) if "days" in fp else fp["day"]
    return dr.Schedule(days, fp["at"], int(fp["max_injections"]), int(fp["max_run_s"]))


def read_rhythm(days: str, at: str) -> tuple[tuple[str, ...], str] | None:
    """The rhythm the command line gives (``DAYS=``, ``AT=``, DRL2b): None when neither — the drill
    file's (Q-R4); both, or refused: ``da.ArmingRefused`` (one alone, a day that is none, a day twice)
    or ``dr.DrillRefused`` (out of the image's cap, ``drill.read_rhythm`` — its own reason, never a
    second cap here)."""
    days, at = (days or "").strip(), (at or "").strip()
    if not days and not at:
        return None
    if not (days and at):
        raise da.ArmingRefused("DAYS= and AT=: a rhythm is its days and its hour — both, or neither (the "
                               "drill file's)")
    return dr.read_rhythm(da.parse_days(days), at)


def _rhythmed(fp: dict, rhythm: tuple | None) -> dr.Schedule:
    """The schedule armed: the drill file's, at the rhythm given — refused (RuntimeError) when the
    image reads no rhythm (before DRL2a: its fingerprint has no ``days``)."""
    schedule = _schedule(fp)
    if rhythm is None:
        return schedule
    if "days" not in fp:
        raise RuntimeError("Orodruin's image reads no rhythm (an image before DRL2a): make orodruin-push "
                           "first, or arm without DAYS and AT")
    return schedule.with_rhythm(*rhythm)


def _read_start(logic_id: str, schedule: dr.Schedule, run: Callable) -> tuple[str, str | None]:
    """The scheduled start, in one read: (why the arming may not go on — "" when it may; its state —
    None when there is no Logic App, "" when its state does not read). Raises when it does not read.
    It must wake Orodruin each armed day, and no other, at the hour less LEAD_MIN (DRL2b)."""
    wf = read_autostart(logic_id, run)
    if wf is None:
        return ("no scheduled start (the Logic App of DRL1c): apply first — make orodruin-plan, then "
                "make orodruin-lock"), None
    state = autostart_state(wf)
    try:
        days, at = autostart_at(wf)
    except (ValueError, TypeError) as e:
        return f"the scheduled start's trigger does not read ({e}): apply first", state
    want = expected_at(schedule)
    if (days, at) != want:
        return (f"the scheduled start wakes Orodruin {','.join(days)} {at} UTC, not {','.join(want[0])} {want[1]} "
                f"(the drill's {schedule.said()} less {LEAD_MIN} min): apply first, drill_autostart_at = "
                f"\"{autostart_value(schedule)}\""), state
    return "", state


def _autostart_refusal(logic_id: str, schedule: dr.Schedule, run: Callable) -> str:
    """Why the arming may not go on, by the scheduled start — "" when it may."""
    return _read_start(logic_id, schedule, run)[0]


def state_line(state: str | None, armed: bool, unread: str = "", why: str = "") -> tuple[bool, str]:
    """The scheduled start's state said against the arming on Orodruin's disk (DRL1e): (ok, the
    line). Armed, anything but ``Enabled`` fails, and says why — never a silent refusal of the next
    occurrence, seen only as Imladris's ``not_run``. ``unread``: why the Logic App did not read;
    ``why``: why its trigger does not do (another hour): enabled then, no ✓ said — it fails."""
    if armed:
        if state == "Enabled" and why:
            return False, ""
        if state == "Enabled":
            return True, "✓ scheduled start enabled: it wakes Orodruin for the armed drill"
        if state == "Disabled":
            return False, ("✗ armed but scheduled start disabled: re-arm — make orodruin-drill-disarm, then "
                           "make orodruin-drill-arm (an apply that redeploys it puts it back Disabled)")
        if state is None:
            return False, "✗ armed but no scheduled start: apply first, then re-arm"
        why = unread or (f"its state is {state!r}" if state else "no properties.state")
        return False, f"✗ armed but the scheduled start's state does not read ({why}): never taken for enabled"
    if state == "Enabled":
        return True, ("! scheduled start enabled with nothing armed: it wakes Orodruin for nothing — "
                      "make orodruin-drill-disarm")
    if state == "Disabled":
        return True, "· scheduled start disabled (nothing armed)"
    return True, ""


def _guards(schedule: dr.Schedule, retention: str, say, given: str = "") -> bool:
    """The check's guards on the rhythm, each said: the shutdown of 23:00 UTC, the channel's
    retention, then the cost (said, never refused). True when none refuses."""
    verdict, said = shutdown_guard(schedule)
    say({"refuse": "✗ ", "warn": "! "}.get(verdict, "✓ ")
        + (said or "Orodruin's shutdown of 23:00 UTC: the drill ends before it"))
    kept, said_r = retention_guard(schedule, retention, given)
    say(f"{'✗' if kept else '✓'} {said_r}")
    say(f"· {cost_line(schedule)}")
    return verdict != "refuse" and not kept


def check(name: str, targets: list[str], *, oro, oro_run: str, logic_id: str, rhythm: tuple | None = None,
          retention: str = "", retention_given: str = "", run: Callable = az, say=print) -> int:
    """orodruin-drill-check: nothing written. Exit 0 when the next occurrence would play. The rhythm
    judged: ``rhythm`` given (DAYS= AT=), else the arming's on Orodruin's disk, else the drill file's —
    handed to the image's check (``--days``, ``--at``), which says it and its next occurrence."""
    try:
        fp = _fingerprint(oro, oro_run, name)
        file_days = ",".join(fp["days"]) if "days" in fp else fp["day"]
        say(f"✓ the drill {name} in Orodruin's image: {fp['sha256'][:12]}…, {file_days} {fp['at']} UTC")
    except RuntimeError as e:
        say(f"✗ {e}")
        return 1
    ok = True
    armed = None
    code, out, _ = oro("test -f drill/armed.json && head -c 16384 drill/armed.json")
    armed_here = code == 0
    if armed_here:
        try:
            armed = da.read_armed(json.loads(out))
        except (ValueError, da.ArmingRefused) as e:
            armed_error, ok = str(e), False
    origin = "given: DAYS=, AT=" if rhythm else "the drill file's"
    # The arming's rhythm only for its own drill: another drill's arming hands nothing (DRL2b r1).
    if rhythm is None and armed is not None and armed["drill"] == name and da.rhythm_of(armed):
        rhythm, origin = (tuple(armed["days"]), armed["at"]), "the arming's"
    try:
        schedule = _rhythmed(fp, rhythm)
    except RuntimeError as e:
        say(f"✗ {e}")
        return 1
    say(f"· rhythm: {schedule.said()} UTC ({origin})")
    unread = ""
    try:
        why, state = _read_start(logic_id, schedule, run)
        say(f"{'✗' if why else '✓'} scheduled start: {why or 'its days and hour are the drill less 20 min'}")
    except RuntimeError as e:
        # Unreadable (az login lapsed, a 403, Terraform's state): said, and the check goes on.
        why, state, unread = str(e), "", str(e)[:200]
        say(f"✗ scheduled start unreadable: {e}")
    ok = ok and not why
    ok = _guards(schedule, retention, say, retention_given) and ok
    if not armed_here:
        say("· arming: none on Orodruin (make orodruin-drill-arm)")
    elif armed is None:
        say(f"✗ arming unreadable: {armed_error}")
    else:
        same = armed["drill"] == name and armed["sha256"] == fp["sha256"]
        say(f"{'✓' if same else '✗'} arming: {armed['drill']} on {', '.join(armed['targets'])}, "
            f"armed {armed['armed_at']}" + ("" if same else " — not this drill as the image holds it: "
                                            "drill_changed until re-armed"))
        ok = ok and same
        targets = targets or armed["targets"]
    state_ok, line = state_line(state, armed_here, unread, why)
    if line:
        say(line)
    ok = ok and state_ok
    args = f" --targets {shlex.quote(','.join(targets))}" if targets else ""
    if rhythm:
        args += f" --days {shlex.quote(','.join(schedule.days))} --at {shlex.quote(schedule.at)}"
    code, out, err = oro(f"{oro_run} python -m eregion_core.scheduled_drill check {shlex.quote(name)}{args}")
    for line in (out or err).strip().splitlines():
        say(f"  {line}")
    return 0 if ok and code == 0 else 1


def arm(name: str, targets: list[str], *, oro, oro_run: str, user: str, logic_id: str, channel: str,
        rhythm: tuple | None = None, retention: str = "", retention_given: str = "", run: Callable = az,
        credential=None, put=None, now=_now, say=print) -> int:
    """orodruin-drill-arm: refused before anything is written unless the drill reads in Orodruin's
    image, the scheduled start is there, waking Orodruin each armed day at the hour less 20 min, the
    drill's budget ends before Orodruin's shutdown of 23:00 UTC (``shutdown_guard``: a warning when
    only the service's ceiling passes it), and the permit outlives the rhythm's longest gap
    (``retention_guard``). ``rhythm``: (days, HH:MM) given (DAYS=, AT=, read by ``read_rhythm``),
    written in the arming, the permit and the pulse; None, the drill file's — DRL1's arming, as it
    was. Then each step said; one failing once the arming is written, the timer is stopped before
    anything else is said (DRL2e: never a timer left running on a partial arming), and its own
    failure said without hiding the first."""
    if not channel:
        say("✗ no exercise channel (EREGION_EXERCISE_CHANNEL): the permit could not be written — nothing armed")
        return 1
    try:
        fp = _fingerprint(oro, oro_run, name)
        schedule = _rhythmed(fp, rhythm)
        why = _autostart_refusal(logic_id, schedule, run)
    except RuntimeError as e:
        say(f"✗ {e} — nothing armed")
        return 1
    if why:
        say(f"✗ {why} — nothing armed")
        return 1
    verdict, said = shutdown_guard(schedule)
    if verdict == "refuse":
        say(f"✗ {said} — nothing armed")
        return 1
    kept, said_r = retention_guard(schedule, retention, retention_given)
    if kept:
        say(f"✗ {said_r} — nothing armed")
        return 1
    if verdict == "warn":
        say(f"! {said}")
    say(f"· {said_r}")
    say(f"· {cost_line(schedule)}")
    code, image, _ = oro("head -c 200 .eregion-image 2>/dev/null")
    image = " ".join(image.split()) if code == 0 else ""
    doc = {"drill": name, "sha256": fp["sha256"], "targets": list(targets),
           "armed_at": now().isoformat(timespec="seconds"), "image": image}
    if rhythm:
        doc.update(days=list(schedule.days), at=schedule.at)
    try:
        armed = da.read_armed(doc)
        unit_text = units(schedule, user)
    except (da.ArmingRefused, ValueError) as e:
        say(f"✗ {e} — nothing armed")
        return 1
    cred = credential or _cli_credential()
    steps = [
        ("the arming written (~/drill/armed.json, mode 600)", lambda: _must(
            oro, "umask 077 && mkdir -p drill && chmod 700 drill && cat > drill/.armed.json.tmp && "
                 "mv -f drill/.armed.json.tmp drill/armed.json", "the arming", json.dumps(armed, indent=2))),
        ("the runs' directories (never a link, SEC18)", lambda: _must(
            oro, 'for d in runs/annatar runs/gothmog runs/orodruin; do { test ! -L "$d" && { test ! -e "$d" '
                 '|| test -d "$d"; }; } || exit 3; mkdir -p "$d"; done', "the runs' directories")),
        (f"the units posed ({TIMER}: {schedule.on_calendar()})", lambda: [
            _must(oro, f"sudo -n tee {UNIT_DIR}/{unit} >/dev/null", unit, text) for unit, text in unit_text.items()]),
        ("the timer enabled", lambda: _must(oro, f"sudo -n systemctl daemon-reload && sudo -n systemctl enable --now {TIMER}",
                                            "the timer")),
        ("the permit written (orodruin/drill-permit.json)", lambda: xc.publish_drill(
            xc.PERMIT_BLOB, da.permit_of(armed), channel=channel, credential=cred, put=put)),
        ("the scheduled start enabled", lambda: set_autostart(logic_id, True, run)),
        ("the pulse written: armed", lambda: write_pulse(da.pulse(
            state="armed", drill=name, sha256=fp["sha256"], next_at=schedule.next(now()).isoformat(),
            image=image, at=now().isoformat(), rhythm=da.rhythm_of(armed)), channel=channel, credential=cred,
            put=put)),
    ]
    for i, (what, step) in enumerate(steps):
        try:
            step()
        except Exception as e:
            say(f"✗ {what}: {e}"[:400])
            if i:
                say(_stop_timer(oro))
            say("  the arming is partial: make orodruin-drill-disarm, then arm again")
            return 1
        say(f"✓ {what}")
    say(f"armed: {name} on {', '.join(targets)}, {schedule.said()} UTC — next "
        f"{schedule.next(now()).isoformat(timespec='minutes')}; make orodruin-drill-disarm, or make orodruin-kill")
    return 0


def _stop_timer(oro) -> str:
    """An arming failed once its file is written (DRL2e): the timer stopped, whatever it was — a
    previous arming's included, its permit now not the file's —, so that no occurrence starts on
    a partial arming. Its line, ✓ or ✗; never raises, the first failure stays the one said."""
    try:
        _must(oro, f"sudo -n systemctl disable --now {TIMER}", "the timer")
    except Exception as e:  # noqa: BLE001 — said, never hiding the arming's own failure
        return f"✗ the timer not stopped: {e} — make orodruin-drill-disarm now"[:400]
    return f"✓ the timer stopped ({TIMER}): nothing starts on a partial arming"


def disarm(*, oro, logic_id: str, channel: str, run: Callable = az, credential=None, get=None, put=None,
           delete=None, now=_now, say=print, unreached: str = "") -> int:
    """orodruin-drill-disarm: every step tried and said; exit 1 when one fails. Orodruin not
    reached (``oro`` None: stopped, no address, its host key not verified — ``unreached`` says
    why): its two steps said missed, the permit and the scheduled start still done by the
    operator's identity — an occurrence then refuses (``no_permit``), whenever Orodruin wakes."""
    failures = 0
    cred = None

    def on_orodruin(command: str, what: str):
        def step():
            if oro is None:
                raise RuntimeError(f"Orodruin not reached ({unreached or 'no address'}): missed — it stays "
                                   "on its disk; disarm again once Orodruin is up")
            _must(oro, command, what)
        return step

    def creds():
        nonlocal cred
        cred = cred or credential or _cli_credential()
        return cred

    def autostart() -> str:
        if read_autostart(logic_id, run) is None:
            return "no scheduled start"
        set_autostart(logic_id, False, run)
        return "scheduled start disabled"

    def permit() -> str:
        if not channel:
            raise RuntimeError("no exercise channel: the permit not removed")
        gone = xc.delete_drill(xc.PERMIT_BLOB, channel=channel, credential=creds(), delete=delete)
        return "permit removed" if gone else "no permit in the channel"

    def pulse() -> str:
        if not channel:
            raise RuntimeError("no exercise channel: the pulse not written")
        write_pulse(disarmed_pulse("operator", channel=channel, credential=creds(), get=get, now=now),
                    channel=channel, credential=creds(), put=put)
        return "pulse written: disarmed"

    steps = [
        ("the timer disabled, its units removed", on_orodruin(DISARM_UNITS, "the units")),
        ("the arming removed", on_orodruin(DISARM_FILE, "the arming")),
        ("the permit", permit),
        ("the scheduled start", autostart),
        ("the pulse", pulse),
    ]
    for what, step in steps:
        try:
            said = step()
        except Exception as e:
            failures += 1
            say(f"✗ {what}: {e}"[:400])
            continue
        say(f"✓ {what}" + (f": {said}" if said else ""))
    say("an occurrence running now runs to its end: make orodruin-kill stops it")
    if failures:
        say(f"✗ disarming INCOMPLETE: {failures} step(s) failed — above")
        return 1
    say("disarmed")
    return 0


def session_refusal(env, cwd: str | None = None, here: str | None = None) -> str:
    """Why this runs in a code session — '' when it does not (§6.1: no session arms, triggers nor
    re-arms the drill). A lot's session carries EREGION_AGENT_SESSION, or works in a worktree of
    .claude/worktrees/ — as its directory, or as the checkout this script runs from (the rule of
    scripts/bench_shared.py, ``session_refusal``)."""
    if env.get("EREGION_AGENT_SESSION"):
        return "a code session (EREGION_AGENT_SESSION) never arms the drill: Jonathan arms it"
    for where in (Path(cwd or os.getcwd()), Path(here or Path(__file__).resolve().parents[2])):
        parts = where.resolve().parts
        if ".claude" in parts and "worktrees" in parts[parts.index(".claude"):]:
            return "a lot's worktree (.claude/worktrees/) never arms the drill: Jonathan arms it"
    return ""


def main(argv: list[str] | None = None, env=None, cwd: str | None = None, here: str | None = None) -> int:
    env = os.environ if env is None else env
    args = list(sys.argv[1:] if argv is None else argv)
    if args in (["autostart-id"], ["retention"]):
        print((autostart_id if args[0] == "autostart-id" else retention_days)(sys.stdin.read()))
        return 0
    if len(args) != 1 or args[0] not in ("check", "arm", "disarm"):
        print(__doc__)
        return 2
    cmd = args[0]
    if cmd == "arm" and (why := session_refusal(env, cwd, here)):
        print(f"✗ {why} — nothing armed", file=sys.stderr)
        return 1
    name = env.get("EREGION_DRILL", "") or ("banc-hebdo" if cmd == "check" else "")
    if cmd != "disarm" and not dr.valid_name(name):
        print(f"✗ DRILL={name!r}: a drill's name (a-z, 0-9, '-') — nothing done", file=sys.stderr)
        return 1
    unreached = env.get("DRILL_ORO_UNREACHED", "").strip()
    try:
        # The disarming reads neither DRILL nor TARGETS: nothing it does not use stops it (DRL2e).
        raw = env.get("EREGION_DRILL_TARGETS", "") if cmd != "disarm" else ""
        targets = da.parse_targets(raw) if (cmd == "arm" or raw.strip()) else []
        oro = None if (cmd == "disarm" and unreached) else Orodruin(env.get("DRILL_ORO_SSH", ""))
    except RuntimeError as e:
        if cmd != "disarm":
            print(f"✗ {e} — nothing done", file=sys.stderr)
            return 1
        # The disarming does what needs no Orodruin: the permit, the scheduled start, the pulse.
        oro, unreached = None, unreached or "no address: make orodruin-start"
    except da.ArmingRefused as e:
        print(f"✗ {e} — nothing done", file=sys.stderr)
        return 1
    try:
        rhythm = (read_rhythm(env.get("EREGION_DRILL_DAYS", ""), env.get("EREGION_DRILL_AT", ""))
                  if cmd != "disarm" else None)
    except (da.ArmingRefused, dr.DrillRefused) as e:
        print(f"✗ {e} — nothing done", file=sys.stderr)
        return 1
    oro_run = env.get("DRILL_ORO_RUN", "")
    logic_id = env.get("DRILL_AUTOSTART", "").strip()
    channel = env.get("DRILL_CHANNEL", "").strip()
    retention = env.get("DRILL_RETENTION", "").strip()
    given = env.get("DRILL_RETENTION_GIVEN", "").strip()
    if cmd == "check":
        return check(name, targets, oro=oro, oro_run=oro_run, logic_id=logic_id, rhythm=rhythm,
                     retention=retention, retention_given=given)
    if cmd == "arm":
        return arm(name, targets, oro=oro, oro_run=oro_run, user=env.get("DRILL_ORO_USER", ""),
                   logic_id=logic_id, channel=channel, rhythm=rhythm, retention=retention,
                   retention_given=given)
    return disarm(oro=oro, logic_id=logic_id, channel=channel, unreached=unreached)


if __name__ == "__main__":
    sys.exit(main())
