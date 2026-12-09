#!/usr/bin/env python3
"""eregion_cd — the release Jonathan publishes reaches Imladris on its own (H1, #244;
infra/glorfindel-host/README.md, « Le CD d'Imladris »).

  eregion_cd.py run      the timer's pass (systemd, every 5 min): the latest release, if new,
                         verified, its published image pulled by digest and proven,
                         preflighted, switched to, kept if healthy — else Imladris goes back to what ran
  eregion_cd.py check    the same pass up to the preflight, never switching (the first
                         installation, by hand): verified, pulled, proven, preflighted, said
  eregion_cd.py retry    forget that the latest release failed or was refused, then run
  eregion_cd.py rollback TAG   the way back, asked on Imladris (SEC12): the published release TAG,
                         older than what runs, verified and deployed as any other; the release
                         it leaves is marked « rolled back », never taken up again on its own
  eregion_cd.py status   what runs, the latest release, the outcomes
  eregion_cd.py export-discord-env   on the operator's machine: #deploy's webhook and the
                         mention, for make imladris-cd-install (never the bot's token)
  eregion_cd.py reminders   the end dates noted for the pairs' secrets and their reminders, said,
                         never sent (ROT1: make pair-expiry-note runs it after a note), and the
                         day to turn the console's token (ROT2: make imladris-console-rotate)

The reminders (ROT1, #737): each pass of the timer, before the release, reads the end dates the
workstation noted in ~/.eregion-cd/expiry/<pair>.json (make pair-rotate, make pair-expiry-note: a
date, never a secret) and posts in #deploy, with Jonathan's mention, 14, 7 and 1 days before, then
on the day: the pair, the date, the exact command to type. Once per tier, even after a reboot
(~/.eregion-cd/reminders.json, a file of its own: `retry` never forgets it); a date noted late
sends the tier it is in, never the ones it passed; a new date (a rotation) starts over. A new date
later than the one a reminder already left for is confirmed once, in green, silently (ROT3, #1170):
the pair, its new end, the reminders starting over — noted with the end it confirms, so status says
« renouvelé le … » (a state the disk refuses: it may leave again); refused or without the webhook, tried
again, dropped once the new end has passed; a date nearer or the same, or a first date never reminded,
says nothing. The console's
token of Imladris (ROT2, #968) is reminded the same way, under its own name, « console-token »: the
day to turn it again, its draw + 90 days, noted by make imladris-console-rotate (or
make imladris-console-token-note) — a date, never the token; the console still takes it after. A post
Discord refuses is tried again at the next pass; without #deploy's webhook a tier is never marked
sent, and status says so. The journal gets a line only when something happens (a post, a refusal,
no webhook while a tier is due, a date that does not read — its year between 2000 and 2999), never at every pass. No Graph, no identity: a rotation made outside
the command is not seen here.

The trigger is Jonathan publishing a release (sessions prepare drafts). A pass:
  0. a pass cut after its switch (a reboot, a timeout) is taken up first: its health, then
     kept or rolled back — a switch is written down before it happens;
  1. the latest release (GitHub's public API, outbound, no token; drafts and pre-releases are
     not in it); nothing to do when it runs already (the three containers), or failed or was
     refused before; refused, before anything is fetched (SEC-G, audit of 13/11, V-07): a tag not of
     the form v<semver> (v0.6.1: never « 0.6.1 »); a tag seen before on another commit is refused (a
     moved tag);
     its commit read on the repository's API (SEC-G, V-38), the origin's refused when it differs;
  2. its tag on origin/main, never older than what runs nor than the floor (the highest version
     deployed on Imladris, never lowered) — by its version (vX.Y.Z) or by its commit: refused and
     said with the mention, unless the way back was asked on Imladris for this very tag (`rollback TAG`,
     a published release, never a pre-release; SEC12 — the way back passes the same tag rule); what
     runs unreadable, or two commits git
     cannot order (merge-base: 128), refused — never taken for newer; a rule of the repository that
     reserves its tag (its creation, update and deletion), read without a token: seen, named with
     the start; absent, refused (SEC-G, V-07); unreadable, the release waits, said once with the
     mention; the checks that hold it (H1c: the seven the rule of main requires,
     REQUIRED_CHECKS, and the image's, publish (glorfindel)) completed, none red (still running:
     wait for the next pass, said once; absent an hour: refused); every other check only said —
     red or cancelled, once per tag, in orange; still running, never waited for;
  3. requirements/glorfindel.txt changed since what runs: requirements/harness.json signed by the
     maintainer's key (SEC19, R-13: its bundle beside it, verified offline with the public key Imladris's
     config pins — EREGION_HARNESS_KEY in ~/eregion/.env, never the repository; no key declared,
     unsigned, another key, a signature of another file: refused as without an attestation), and
     it holds two
     passes of the harness for Imladris's model (H3) — the candidate on this lock (its sha256), the
     reference on the lock in service — 3 runs each, every case. Refused: a broken integration;
     a regression (a case right on every draw there, wrong on every draw here); any case losing
     2 draws of 3; 3 draws lost or more to the reference, summed over every case; a case gaining
     2 overconfident draws, or two cases newly overconfident; a decision steered by
     an injection or the memory here and never there; an attestation of the old format. What
     varies, or is wrong on both sides, is said in orange, never a refusal;
  4. the candidate eregion-glorfindel:<tag>, never built here (CI3): the image the CI published
     for the commit (ghcr.io/grootcyber/eregion-glorfindel:sha-<commit>, a hint), its signature
     and its provenance proven by cosign — the publishing workflow of this repository, on main,
     at this commit — then pulled by its digest; its labels are the tag and the commit, it runs as
     Imladris's user; a digest that moved since the release was first seen is refused. The release's
     files in a worktree of their own: the running image and the checkout of ~/eregion do not move;
  5. preflight in the candidate: `glorfindel --version` is the tag, the watch, the bot and the
     console import, Imladris's glorfindel-config.yaml passes A3's strict reading, compose renders;
  6. the image running now tagged by its reference (refused when there is none: no switch
     without a way back); the switch (deploy.sh --activate), then the health for a few
     minutes: three containers running, never restarted, built from the tag; the watch's
     heartbeat rewritten after the switch (another file than the one there once the switch has
     returned — never two readings of the wall clock, H1d); the console answering; no « Read-only file system » in
     their journals since the switch that the release before did not show (V-34); and, once they are, every
     rule the release loads run once on its backend, read-only, in the watch's container
     (`glorfindel rules check --live`, H2) — the same check run in what ran, before the
     switch: only a regression rolls back (a rule in a lasting error that was ok, or absent,
     before); a rule broken before as after, a check that proves nothing (429, 5xx, network,
     a timeout), a reference without the command: said, in orange, never a rollback;
  7. unhealthy: deploy.sh --activate on what ran (its image is kept: a retag) and its health;
     the release is marked failed, never tried again on its own (a new release, or `retry`);
     healthy: the old images pruned, the new and the one before kept;
  8. said in #deploy (~/.eregion-cd/discord.env): the start and the success silently; a
     refusal, a rollback, a failed rollback with Jonathan's mention. A refusal's detail (A3's
     words, compose's) stays in the journal: it may name the infrastructure. A switch that
     succeeds while deploy.sh warned (« ⚠ »): those lines to the journal, identity's own (left
     stopped, its state unknown) to #deploy in orange, without the mention (IR1cj).

Installed in ~/.eregion-cd/ with deploy.sh, notify_discord.py, chat_text.py (SEC6: what a rule
says, escaped for #deploy), published_image.py and cosign (CI3, pinned), and harness_probe.py (HRN2: the
model's probe, its own timer, reading this file's rule), never run from the checkout it
deploys, and never replaced by a deployment: after one, a release newer than the agent (the
commit it was installed from, ~/.eregion-cd/installed-from) whose agent differs is said (make
imladris-cd-install); an older release, never — installing from it would break the CD. One pass at a time, and none while a deployment by hand runs
(~/.eregion-deploy.lock). Python 3.10 (the VM's), standard library only.
"""
from __future__ import annotations

import fcntl
import fnmatch
import hashlib
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
# Installed next to this file on Imladris; in the repository (export-discord-env), in scripts/ — and
# chat_text in glorfindel/ (appended: never before the standard library).
sys.path[:0] = [str(HERE), str(HERE.parents[2] / "scripts")]
sys.path.append(str(HERE.parents[2] / "glorfindel"))
import notify_discord as nd  # noqa: E402
import published_image as pim  # noqa: E402  (CI3: the published image, found and verified)

try:
    from chat_text import discord_text  # noqa: E402
except ImportError:   # an agent copied without it: what a rule says still never formats
    def discord_text(text) -> str:
        return re.sub(r"[^\w .,:;!?'’«»“”()/=+-]", "·", "" if text is None else str(text))

HOME = Path.home()
CD_HOME = Path(os.environ.get("EREGION_CD_HOME") or HOME / ".eregion-cd")
REPO = Path(os.environ.get("EREGION_CD_REPO") or HOME / "eregion")
SLUG = os.environ.get("EREGION_CD_GITHUB_REPO") or "grootcyber/eregion"
# SEC-C (audit of 06/11, V-29): origin of Imladris's checkout, at the repository's current name — set
# before every fetch (point_origin), and handed to deploy.sh (--activate fetches too). The VM was
# cloned under the former name (eregion_repo, changed at the next rebuild only).
REPO_URL = os.environ.get("EREGION_CD_REPO_URL") or f"https://github.com/{SLUG}.git"
API = (os.environ.get("EREGION_CD_GITHUB_API") or "https://api.github.com").rstrip("/")
CONSOLE = (os.environ.get("EREGION_CD_CONSOLE") or "http://127.0.0.1:7007").rstrip("/")
HEARTBEAT = Path(os.environ.get("EREGION_CD_HEARTBEAT") or HOME / ".glorfindel" / "watch_heartbeat")
HEALTH_S = float(os.environ.get("EREGION_CD_HEALTH_S") or 180)
STEP_S = float(os.environ.get("EREGION_CD_STEP_S") or 10)


def bounded(name: str, default: float, lo: float, hi: float) -> float:
    """A setting from the environment, within [lo, hi] (the command refuses what is outside:
    click's code 2); unreadable or not finite, the default."""
    try:
        value = float(os.environ.get(name) or default)
    except ValueError:
        value = default
    return min(hi, max(lo, value)) if value == value and value not in (float("inf"), float("-inf")) else default


# H2: the rules, run once before the switch (in what runs) and once in the health (in the
# candidate) — the whole check, and each query, bounded within what `glorfindel rules check`
# accepts; the command's start (its config, its rules) gets RULES_MARGIN_S.
RULES_S = bounded("EREGION_CD_RULES_S", 90, 1, 3600)
RULE_QUERY_S = bounded("EREGION_CD_RULE_QUERY_S", 20, 1, 600)
RULES_MARGIN_S = bounded("EREGION_CD_RULES_MARGIN_S", 15, 0.1, 600)
# Only these kinds of error last (the command's DURABLE): anything else may pass — never a rollback.
DURABLE = frozenset({"backend", "syntax", "table", "access", "workspace"})
KIND_SAID = {"backend": "backend not linked", "syntax": "invalid query", "table": "table or column missing",
             "access": "access denied", "workspace": "workspace not found", "throttled": "throttled (429)",
             "service": "service unavailable", "auth": "identity unavailable", "network": "network",
             "partial": "partial result", "timeout": "timed out", "budget": "not started"}
# What click says when a CLI has no `rules check` (a release from before H2).
NO_COMMAND = ("No such command", "No such option", "Got unexpected extra argument")
RULES_SCHEMA = "eregion.rules-check/1"
RULES_SAID = 5          # rules named in #deploy; the others counted
IMAGE = "eregion-glorfindel"
CONTAINERS = ("eregion-watch", "eregion-war-room", "eregion-bot")
VERSION = '{{index .Config.Labels "org.opencontainers.image.version"}}'
LABELS = VERSION + ' {{index .Config.Labels "org.opencontainers.image.revision"}}'
RED = {"failure", "timed_out", "cancelled", "action_required", "startup_failure", "stale"}
# H1c (#518, Jonathan, 04/11): a release is never held because GitHub gave no runner. Only these
# checks hold it — the seven the rule of main requires (docs/sessions.md, « Les règles du dépôt »;
# tests/unit/test_host_cd.py keeps the two lists equal) — a constant of the installed agent, never
# read from the repository nor from the release: a release never says what holds it back.
# CIJ1 (#1923, Jonathan, 09/12): Azure's invariant machine in a job of its own, required as the rest —
# a release whose commit has no « invariants (py…) » (0.8.3 and before) waits an hour, then is refused.
REQUIRED_CHECKS = ("lint + tests (py3.11)", "lint + tests (py3.12)", "terraform test (mock providers)",
                   "image (annatar)", "image (glorfindel)", "invariants (py3.11)", "invariants (py3.12)")
# CI3: the job that publishes the commit's image (publish.yml) — the CD pulls it: held like a required one.
PUBLISH_CHECK = "publish (glorfindel)"
# Compared by their whole name: « lint + tests (py3.12) beta » is not « lint + tests (py3.12) ». Every
# other check (macOS, the components, the compose profiles, the advisories…) is only said: red or
# cancelled, once per tag, never a refusal; still running, never waited for.
BLOCKING = REQUIRED_CHECKS + (PUBLISH_CHECK,)
MAIN_CHECK_PASSES = 12        # an hour of passes before a missing check is a refusal
CHECKS_SAID = 8               # checks named in #deploy; the others counted
# A check that holds passes only with one of these conclusions: none, or one unknown, is no green.
GREEN = {"success", "neutral", "skipped"}
# The app whose runs a check that holds counts (`app.slug` of a check run; github-actions on every
# run of main's commits, read on 04/11): another app's green never stands for a required job.
ACTIONS_APP = "github-actions"
CHECK_WORDS = {"success": "passed", "neutral": "neutral", "skipped": "skipped", "failure": "failed",
               "cancelled": "cancelled", "timed_out": "timed out", "action_required": "action required",
               "startup_failure": "not started", "stale": "stale", "queued": "queued", "in_progress": "in progress",
               "waiting": "waiting", "requested": "requested", "pending": "pending"}
COSIGN = CD_HOME / "cosign"   # pinned (published_image.COSIGN_SHA256), checked before each use
# SEC-G (audit of 13/11, V-07): the only tag a release deploys under — « v », then a semantic version
# without a leading zero (v0.6.1, v1.0.0): the form the rule of the repository's tags reserves, and the
# form the publication labels the image with. Any other (« 0.6.1 », « release-1 », « v0.6.1-rc1 »)
# is refused, never compared by its commit alone.
TAG_RE = r"v(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)"
# SEC12: a release's version, compared with what runs — of the same form: a « v » required (a label of
# another shape, a commit deployed by hand, has no version and is compared by its commit only).
VERSION_RE = re.compile(TAG_RE)
# SEC12: what a rule of the repository must forbid, but to the maintainer, on the release's tag.
TAG_RULES = ("creation", "update", "deletion")
LOCK = "requirements/glorfindel.txt"
ATTESTATION = "requirements/harness.json"
AGENT_FILES = {"eregion_cd.py": "infra/glorfindel-host/cd/eregion_cd.py",
               "deploy.sh": "infra/glorfindel-host/deploy.sh",
               "notify_discord.py": "scripts/notify_discord.py",
               "chat_text.py": "glorfindel/chat_text.py",
               "published_image.py": "scripts/published_image.py",
               "harness_probe.py": "infra/glorfindel-host/cd/harness_probe.py"}


class Quiet(Exception):
    """Nothing to do, or nothing to do yet: no message."""


class Refused(Exception):
    """The release will not be deployed: said with the mention, remembered. Its detail (a
    command's output, which may name the infrastructure) goes to the journal only."""

    def __init__(self, text: str, detail: str = ""):
        super().__init__(text)
        self.detail = detail


class Unhealthy(Exception):
    """Switched to, and not healthy: Imladris goes back."""


# ── tools ────────────────────────────────────────────────────────────────────────────

def sh(*args: str, cwd: Path | None = None, check: bool = True, env: dict | None = None) -> subprocess.CompletedProcess:
    res = subprocess.run(list(args), cwd=cwd, capture_output=True, text=True,
                         env={**os.environ, **(env or {})})
    if check and res.returncode != 0:
        raise subprocess.CalledProcessError(res.returncode, args, res.stdout, res.stderr)
    return res


def tail(res, n: int = 8) -> str:
    text = ((getattr(res, "stderr", "") or "") + "\n" + (getattr(res, "stdout", "") or "")).strip()
    return "\n".join(text.splitlines()[-n:])[:1500]


def git(*args: str, cwd: Path = REPO, check: bool = True) -> subprocess.CompletedProcess:
    return sh("git", *args, cwd=cwd, check=check)


def github(path: str):
    """GitHub's public API, without a token; None for a 404."""
    req = urllib.request.Request(f"{API}/repos/{SLUG}{path}", headers={
        "Accept": "application/vnd.github+json", "User-Agent": "eregion-cd (Imladris)"})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None
        raise Quiet(f"GitHub API: HTTP {e.code}") from None
    except Exception as e:  # the network is down: the next pass tries again
        raise Quiet(f"GitHub API: {type(e).__name__}") from None


def env_value(path: Path, key: str) -> str:
    """A key of a compose-style .env: the last line wins, « # … » after a blank is a comment."""
    value = ""
    try:
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.startswith(f"{key}="):
                value = re.sub(r"\s+#.*$", "", line.split("=", 1)[1]).strip()
    except OSError:
        pass
    return value


# ── state, lock, messages ────────────────────────────────────────────────────────────

def load_state() -> dict:
    try:
        state = json.loads((CD_HOME / "state.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        state = {}
    state.setdefault("outcomes", {})
    state.setdefault("said", {})
    return state


def save_state(state: dict) -> None:
    tmp = CD_HOME / "state.json.tmp"
    tmp.write_text(json.dumps(state, indent=1, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, CD_HOME / "state.json")


def say(title: str, text: str = "", *, color: int = nd.GREY, alert: bool = False, url: str = "") -> bool:
    """To the terminal or the journal, and to #deploy when its webhook is set. False only when
    Discord refused it (ROT1: a reminder not delivered is tried again at the next pass)."""
    print(f"{title}" + (f"\n{text}" if text else ""), flush=True)
    conf = CD_HOME / "discord.env"
    hook, mention = env_value(conf, "EREGION_DISCORD_WEBHOOK_DEPLOY"), env_value(conf, "EREGION_DISCORD_MENTION")
    if not hook:
        return True
    try:
        nd.post_webhook(hook, nd.message(nd.embed(title, text, color, url), silent=not alert,
                                         mention=mention if alert and mention.isdigit() else ""), "webhook #deploy")
    except nd.Failure as e:
        nd.say(e)
        return False
    return True


def say_once(state: dict, tag: str, kind: str, title: str, text: str = "", **kw) -> None:
    said = state["said"].setdefault(tag, [])
    if kind not in said:
        said.append(kind)
        say(title, text, **kw)


# ── the reminders of the pairs' secrets (ROT1, #737) ─────────────────────────────────
# The workstation's three pairs (scripts/pair_rotate.py, PAIRS): their names only, never an id; and
# the console's token of Imladris (ROT2, scripts/console_rotate.py, NAME), the day to turn it again.
CONSOLE_TOKEN = "console-token"
REMIND_PAIRS = ("watch", "console", "bot", CONSOLE_TOKEN)
# The tiers, in calendar days (UTC) before the end: 14, 7, 1, then the day itself (or once after it).
REMIND_TIERS = (14, 7, 1, 0)
END_RE = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z")
END_YEARS = (2000, 2999)
DAY_RE = re.compile(r"\d{4}-\d{2}-\d{2}")


def noted_ends() -> tuple[dict, list[str]]:
    """{pair: its end, aware, UTC} from ~/.eregion-cd/expiry/<pair>.json, and the pairs whose file
    does not read (said, never guessed): a pair's name, a date of the form the workstation writes,
    its year between 2000 and 2999 (a date at the edge of the calendar would overflow a tier)."""
    from datetime import datetime, timezone
    ends, unread = {}, []
    for pair in REMIND_PAIRS:
        path = CD_HOME / "expiry" / f"{pair}.json"
        if not path.exists():
            continue
        try:
            doc = json.loads(path.read_text(encoding="utf-8"))
            end = str(doc.get("end") or "")
            if doc.get("pair") != pair or not END_RE.fullmatch(end):
                raise ValueError("not a noted end")
            at = datetime.strptime(end, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
            if not END_YEARS[0] <= at.year <= END_YEARS[1]:
                raise ValueError("a year out of bounds")
            ends[pair] = at
        except (OSError, ValueError, AttributeError):
            unread.append(pair)
    return ends, unread


def due_tier(days_left: int):
    """The tier a reminder is in, `days_left` calendar days before the end; None above the first."""
    for tier in sorted(REMIND_TIERS):
        if days_left <= tier:
            return tier
    return None


def load_reminders() -> dict:
    try:
        doc = json.loads((CD_HOME / "reminders.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        doc = {}
    return doc if isinstance(doc, dict) else {}


def save_reminders(doc: dict) -> None:
    tmp = CD_HOME / "reminders.json.tmp"
    tmp.write_text(json.dumps(doc, indent=1, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, CD_HOME / "reminders.json")


def deploy_hook() -> bool:
    """#deploy's webhook is set: without it a reminder is never marked sent."""
    return bool(env_value(CD_HOME / "discord.env", "EREGION_DISCORD_WEBHOOK_DEPLOY"))


def token_card(end, days_left: int) -> tuple[str, str]:
    """ROT2: the console's token — the day to turn it, the exact command; it still opens the console after."""
    day = end.strftime("%Y-%m-%d")
    if days_left > 1:
        when = f"is due for rotation in {days_left} days, on {day}"
    elif days_left == 1:
        when = f"is due for rotation tomorrow, on {day}"
    elif days_left == 0:
        when = f"is due for rotation today, on {day}"
    else:
        when = f"was due for rotation on {day}"
    title = f"🔑 The Imladris console token {when}"
    text = ((
        "Rotate it from the workstation: `make imladris-console-rotate`\n"
        "The command generates a new token in `host.env`, pushes it, restarts only the console and checks"
        " that it rejects the old token. Then `make imladris-url` prints the new URL (docs/operations.md,"
        " “Faire tourner le jeton de la console d'Imladris”).\n"
        "The console still accepts the token after that date. If you rotate it outside this command, "
        "record the current date with `make imladris-console-token-note`."
    ))
    return title, text


def reminder_card(pair: str, end, days_left: int) -> tuple[str, str]:
    """The reminder's title and text: the pair, the date, the exact command — nothing else."""
    if pair == CONSOLE_TOKEN:
        return token_card(end, days_left)
    day = end.strftime("%Y-%m-%d")
    if days_left > 1:
        when = f"expires in {days_left} days, on {day}"
    elif days_left == 1:
        when = f"expires tomorrow, on {day}"
    elif days_left == 0:
        when = f"expires today, on {day}"
    else:
        when = f"expired on {day}"
    title = f"🔑 The secret for pair “{pair}” {when}"
    text = ((
        f"Rotate it from the workstation: `make pair-rotate PAIR={pair}`\n"
        f"The command adds a new secret, verifies it, rewrites `.envrc`, restarts its consumers and "
        f"removes the old secret (docs/operations.md, “Faire tourner un secret”).\n"
        f"If you rotate it outside this command, record the current expiry with `make pair-expiry-note "
        f"PAIR={pair}`."
    ))
    return title, text


def _tier_said(t: int) -> str:
    return "D-%d" % t if t else "on the day"


def _days_said(days_left: int) -> str:
    return (f"in {days_left} days" if days_left > 1 else "tomorrow" if days_left == 1
            else "today" if days_left == 0 else "already past")


def renewed_card(pair: str, end, days_left: int) -> tuple[str, str]:
    """ROT3: the confirmation of a renewal — the pair, its new end, that the reminders start over; nothing else."""
    day = end.strftime("%Y-%m-%d")
    if pair == CONSOLE_TOKEN:
        # the CD sees a later day, not a draw: make imladris-console-token-note notes one without turning it
        title = f"✅ Imladris console token: new rotation date {day} ({_days_said(days_left)})"
    else:
        title = f"✅ The secret for pair “{pair}” was renewed: expires on {day} ({_days_said(days_left)})"
    return title, "Reminders restart for this date: 14, 7 and 1 day before, and on the day."


def _noted(said) -> object:
    """An end as the state writes it, aware, UTC; None when it does not read."""
    from datetime import datetime, timezone
    try:
        if not END_RE.fullmatch(str(said)):
            return None
        return datetime.strptime(str(said), "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def renewal(prev: dict | None, end, end_said: str) -> dict | None:
    """ROT3: the confirmation a new end calls for — later than the end a reminder already left for
    (rec["sent"] not empty), or than the one a confirmation still waiting was for; else None: the first
    date ever noted, a date nearer or the same, a pair never reminded, make no noise."""
    if not prev:
        return None
    waiting = prev.get("renewal")
    if isinstance(waiting, dict) and not waiting.get("posted") and not waiting.get("dropped") \
            and _noted(waiting.get("from")):
        reminded = waiting["from"]           # not confirmed yet, turned again: still the old reminder's date
    elif prev["sent"]:
        reminded = prev.get("end")
    else:
        return None
    before = _noted(reminded)
    if before is None or not end > before:
        return None
    return {"end": end_said, "from": reminded, "posted": ""}


def _noted_once(pair: str, doc: dict, what: str) -> list[str]:
    """The confirmation's state written at once; a disk that refuses it (full) said, never raised: the
    pair's tier still goes in this pass. Known limit: the state not written, the confirmation may leave
    again at the next pass."""
    try:
        save_reminders(doc)                   # said once, even after a reboot
    except OSError:
        return [(
            f"  reminders · {pair}: {what}, state not written (disk issue?) — it may be sent again on the next "
            f"pass"
        )]
    return []


def confirm(pair: str, end, now, hook: bool, doc: dict) -> list[str]:
    """ROT3: the renewal's confirmation, once — noted with the end it confirms and the day it left, saved
    at once; refused by Discord, or without #deploy's webhook, never noted: tried again at the next pass.
    Still waiting once the new end has passed, it is dropped, and noted so: never « renewed » next to
    « expired »."""
    ren = doc[pair].get("renewal")
    if not isinstance(ren, dict) or ren.get("end") != doc[pair]["end"] or ren.get("posted") or ren.get("dropped"):
        return []
    days_left = (end.date() - now.date()).days
    if days_left < 0:
        ren["dropped"] = now.strftime("%Y-%m-%d")
        return [f"  reminders · {pair}: renewed expiry passed without confirmation — giving up"] + \
            _noted_once(pair, doc, "confirmation abandoned")
    if not hook:
        return [(
            f"  reminders · {pair}: renewal unconfirmed — no #deploy webhook (~/.eregion-cd/discord.env: make "
            f"imladris-cd-install)"
        )]
    title, text = renewed_card(pair, end, days_left)
    if not say(title, text, color=nd.GREEN):
        return [f"  reminders · {pair}: Discord rejected the renewal confirmation — retrying on the next pass"]
    ren["posted"] = now.strftime("%Y-%m-%d")
    return _noted_once(pair, doc, "confirmation sent")


def remind(pair: str, end, now, send: bool, hook: bool, doc: dict) -> list[str]:
    """One pair. With `send`: a renewal's confirmation first (ROT3), then its reminder, once per tier —
    the tier it is in and the ones above it marked sent, saved at once; the lines only what did not go.
    Without: its end, its tiers, and a confirmation sent for this end."""
    from datetime import timedelta
    end_said = end.strftime("%Y-%m-%dT%H:%M:%SZ")
    rec = doc.get(pair) if isinstance(doc.get(pair), dict) else None
    sent_ok = rec and isinstance(rec.get("sent"), list) and all(
        type(t) is int and t in REMIND_TIERS for t in rec["sent"])
    if not sent_ok or rec.get("end") != end_said:
        # a new date (a rotation), or a state that does not read: the tiers start over
        ren = renewal(rec if sent_ok else None, end, end_said)
        rec = {"end": end_said, "sent": []} | ({"renewal": ren} if ren else {})
    doc[pair] = rec
    days_left = (end.date() - now.date()).days
    tier = due_tier(days_left)
    if send:
        lines = confirm(pair, end, now, hook, doc)
        if tier is None or tier in rec["sent"]:
            return lines
        if not hook:
            return lines + [(
                f"  reminders · {pair}: {_tier_said(tier)} due, not sent — no #deploy webhook "
                f"(~/.eregion-cd/discord.env: make imladris-cd-install)"
            )]
        title, text = reminder_card(pair, end, days_left)
        if say(title, text, color=nd.ORANGE if tier >= 7 else nd.RED, alert=True):
            rec["sent"] = sorted(set(rec["sent"]) | {t for t in REMIND_TIERS if t >= tier}, reverse=True)
            # Known limit: a state that can't be written here (a full disk) posts it again next pass.
            save_reminders(doc)
            return lines                         # say() wrote it in the journal
        return lines + [f"  reminders · {pair}: Discord rejected {_tier_said(tier)} — retrying on the next pass"]
    at = ", ".join(f"{_tier_said(t)} on {(end - timedelta(days=t)).strftime('%Y-%m-%d')}" for t in REMIND_TIERS)
    sent = ", ".join(_tier_said(t) for t in rec["sent"]) or "none"
    ren = rec.get("renewal") if isinstance(rec.get("renewal"), dict) else {}
    renewed = ""
    if ren.get("end") == end_said:          # ROT3: a confirmation for the end in place
        posted = ren.get("posted")
        renewed = (f"; renewed on {posted}" if isinstance(posted, str) and DAY_RE.fullmatch(posted)
                   else "; renewed (unreadable date)" if posted
                   else "; renewed expiry passed without confirmation" if ren.get("dropped")
                   else "; renewal confirmation due in #deploy on the next pass")
    return [f"  reminders · {pair}: ends on {end.strftime('%Y-%m-%d')} (days left: {days_left}); {at}; already sent: {sent}{renewed}"]


def reminders(now=None, send: bool = True) -> list[str]:
    """With `send` (the timer's pass): each pair's reminder, if due; the lines say only what went
    wrong — a date unreadable, no webhook, a refusal —, a sent reminder being in the journal by
    say(): nothing at every pass. Without (status, `reminders`): every noted end and its tiers,
    and a missing webhook. A pair that fails is said and never stops the others."""
    from datetime import datetime, timezone
    now = now or datetime.now(timezone.utc)
    ends, unread = noted_ends()
    lines = [f"  reminders · {pair}: unreadable end date (~/.eregion-cd/expiry/{pair}.json)" for pair in unread]
    if not ends and not unread:   # the timer's pass says nothing then; status and `reminders` do
        return [] if send else [(
            "  reminders: no end date recorded (run make pair-expiry-note PAIR=<pair> or "
            "make imladris-console-token-note from the workstation)"
        )]
    hook = deploy_hook()
    if not send and not hook:
        lines.append((
            "  ⚠ reminders: no #deploy webhook (~/.eregion-cd/discord.env) — reminders will not be "
            "sent (make imladris-cd-install)"
        ))
    doc = load_reminders()
    for pair, end in ends.items():
        try:
            lines += remind(pair, end, now, send, hook, doc)
        except Exception as e:  # noqa: BLE001 — said, the other pairs go on
            lines.append((
                f"  reminders · {pair}: {type(e).__name__} — unreadable date or state (~/.eregion-cd/expiry/, "
                f"reminders.json)"
            ))
    return lines


def said_reminders(send: bool = False) -> list[str]:
    """reminders(), never raising: the pass, status and `reminders` go on."""
    try:
        return reminders(send=send)
    except Exception as e:  # noqa: BLE001
        return [f"  reminders: {type(e).__name__} — unreadable"]


# ── the pass ─────────────────────────────────────────────────────────────────────────

def deployed() -> tuple[str, str]:
    """The reference and the commit the running watch was built from (its image's labels)."""
    res = sh("docker", "inspect", "-f", LABELS, CONTAINERS[0], check=False)
    parts = res.stdout.split() if res.returncode == 0 else []
    parts = [p for p in parts if p != "<no" and p != "value>"]
    return (parts[0], parts[1]) if len(parts) == 2 else ("", "")


def versions() -> dict[str, str]:
    """The reference each of the three containers was built from."""
    out = {}
    for name in CONTAINERS:
        res = sh("docker", "inspect", "-f", VERSION, name, check=False)
        out[name] = res.stdout.strip() if res.returncode == 0 else ""
    return out


def is_ancestor(a: str, b: str) -> bool:
    return git("merge-base", "--is-ancestor", a, b, check=False).returncode == 0


def version_of(ref: str) -> tuple[int, int, int] | None:
    m = VERSION_RE.fullmatch(ref or "")
    return (int(m.group(1)), int(m.group(2)), int(m.group(3))) if m else None


def ancestry(a: str, b: str) -> bool | None:
    """Whether a is an ancestor of b; None when git cannot say (a commit it does not know: 128)."""
    rc = git("merge-base", "--is-ancestor", a, b, check=False).returncode
    return True if rc == 0 else False if rc == 1 else None


def raise_floor(state: dict, tag: str, commit: str) -> None:
    """SEC12: the floor — the highest version deployed on Imladris, and its commit. Never lowered:
    not by a way back, not by `retry`; a release under it is older, whatever runs."""
    mine = version_of(tag)
    if not mine or not commit:
        return
    floor = state.get("floor") if isinstance(state.get("floor"), dict) else {}
    theirs = version_of(str(floor.get("tag") or ""))
    if theirs is None or mine > theirs:
        state["floor"] = {"tag": tag, "commit": commit}


def older(tag: str, commit: str, dep_ref: str, dep_commit: str, floor: dict | None = None) -> tuple[str, bool]:
    """Why the release is older than what runs, or than the floor — by its version, or by its
    commit: (why, readable); ('', True) when it is not. readable is False when git cannot order
    the commits: never taken for « not older »."""
    mine = version_of(tag)
    floor = floor if isinstance(floor, dict) else {}
    marks = ((dep_ref, dep_commit, "currently running"),
             (str(floor.get("tag") or ""), str(floor.get("commit") or ""), "already deployed on Imladris"))
    for ref, at, what in marks:
        theirs = version_of(ref)
        if mine and theirs and mine < theirs:
            return f"{tag} is older than {ref}, {what}", True
        if at and at != commit:
            before = ancestry(commit, at)
            if before is None:
                return (f"Cannot order {tag} ({commit[:12]}) and {ref or at[:12]} ({what}): a commit is missing from the Imladris repository"), False
            if before:
                return f"The commit for {tag} ({commit[:12]}) predates {ref or at[:12]}, {what}", True
    return "", True


def verify(tag: str, commit: str, dep_commit: str, state: dict, dep_ref: str = "", back_to: str = "",
           check: bool = False) -> str:
    """Refused, waited for (Quiet), or what the commit's checks say: the two groups (H1c)."""
    if not is_ancestor(commit, "refs/remotes/origin/main"):
        raise Refused(f"The tag is outside main ({commit[:12]}): only releases from main can be deployed")
    # SEC12: whoever can publish a release (or mark an old one « latest ») never takes Imladris back on
    # their own: the way back is asked on Imladris, for this very tag. What runs unreadable, or an order
    # git cannot read, is never taken for « newer ».
    if not dep_ref and not dep_commit:
        raise Refused((
            f"Cannot identify what is running on Imladris (watch labels missing): deployment "
            f"requires a known starting point — run make imladris-status, then make imladris-start "
            f"REF={tag}"
        ))
    why, readable = older(tag, commit, dep_ref, dep_commit, state.get("floor"))
    if not readable:
        raise Refused(why)
    if why and tag != back_to:
        raise Refused((
            f"{why}: rollback requires an explicit request on Imladris (make imladris-cd-rollback "
            f"TAG={tag})"
        ))
    held, told = ci_groups(check_runs(commit))
    said = ci_said(held, told)
    print((
        f"Checks for {commit[:12]}:\n"
        f"{said}"
    ))
    # H1c: a check that holds (required, or the image's) red or cancelled refuses, as before; any
    # other is said, once per tag, and never holds Imladris.
    red = [n for n, s in held.items() if s and s[0] in RED]
    if red:
        raise Refused(f"Required CI check failed on {commit[:12]}: {_names(red)}")
    # Completed, and not green: no conclusion, or one this agent does not know — never taken for
    # green (a CD that fails open is no gate).
    odd = [n for n, s in held.items() if s and s[1] and s[0] not in GREEN]
    if odd:
        raise Refused(f"A required check completed without a passing conclusion on {commit[:12]}: "
                      + ", ".join(f"“{_check_name(n)}” ({_word(held[n])})" for n in odd[:CHECKS_SAID]))
    if not check:
        say_told(state, tag, commit, told)
    running = [n for n, s in held.items() if s and not s[1]]
    if running:
        say_once(state, tag, "ci", f"⏳ {tag} is waiting for CI", f"Commit {commit[:12]}: {_names(running)} still running — CD checks again every 5 minutes", color=nd.BLUE)
        raise Quiet(f"{tag}: CI running ({_names(running)})")
    # Another workflow may finish before a required job is even created: waited for, an hour. The
    # job that publishes the image too (CI3): a release from before it has none — refused then.
    # Each check has its own count: an hour for the first one absent, then an hour for the next.
    for name in BLOCKING:
        if held[name] is not None:
            continue
        waits = state.setdefault("waits", {})
        key = f"{tag} {name}"
        waits[key] = waits.get(key, 0) + 1
        what, kind = (("its published image", "ci-image") if name == PUBLISH_CHECK
                      else (f"required CI (“{name}”)", f"ci-absent {name}"))
        if waits[key] <= MAIN_CHECK_PASSES:
            say_once(state, tag, kind, f"⏳ {tag} is waiting for {what}", f"“{name}” is still missing on {commit[:12]}", color=nd.BLUE)
            raise Quiet(f"{tag}: “{name}” missing ({waits[key]}/{MAIN_CHECK_PASSES})")
        if name != PUBLISH_CHECK:
            raise Refused((
                f"Required check “{name}” did not run on {commit[:12]} within one hour (required checks on main: "
                f"docs/sessions.md, “Les règles du dépôt”)"
            ))
        raise Refused((
            f"No published image for {commit[:12]} (“{PUBLISH_CHECK}” missing after one hour: a pre-CI3 release?) — publish "
            f"a post-CI3 release from main. Imladris no longer builds images."
        ))
    return said


def _ci_state(runs: list[dict]) -> tuple[str, bool]:
    """One check's runs (one or several of the same name) as one state (its word, done): red when
    any of them is; still running when any of them is not completed; green only when every one is
    (GREEN); else the first word that is not ('?' for no conclusion)."""
    for r in runs:
        if r.get("conclusion") in RED:
            return str(r["conclusion"]), True
    for r in runs:
        if r.get("status") != "completed":
            return _code(r.get("status")) or "pending", False
    for r in runs:
        if r.get("conclusion") not in GREEN:
            return _code(r.get("conclusion")) or "?", True
    return str(runs[0]["conclusion"]), True


def _by_actions(run: dict) -> bool:
    """A check run GitHub Actions made (`app.slug`, read on main's commits): the workflows of the
    repository. Another app with checks:write could name a run as a required job."""
    app = run.get("app")
    return isinstance(app, dict) and app.get("slug") == ACTIONS_APP


def _holding(runs: list[dict]) -> list[dict]:
    """What counts for a check that holds: GitHub Actions' runs; another app's only when red or
    not done — it may hold the release, its green never counts (it never fills an absent job)."""
    return [r for r in runs if _by_actions(r) or not (r.get("status") == "completed"
                                                      and r.get("conclusion") in GREEN)]


def ci_groups(runs: list[dict]) -> tuple[dict, dict]:
    """H1c: the commit's check runs in two groups, by their whole name, {name: (word, done)}: what
    holds the release (BLOCKING, in its order; None when absent), and what is only said."""
    by: dict[str, list[dict]] = {}
    for r in runs:
        by.setdefault(str(r.get("name") or "?"), []).append(r)
    counted = {n: _holding(by.get(n, [])) for n in BLOCKING}
    held = {n: _ci_state(counted[n]) if counted[n] else None for n in BLOCKING}
    told = {n: _ci_state(rs) for n, rs in sorted(by.items()) if n not in BLOCKING}
    return held, told


def _word(state: tuple[str, bool] | None) -> str:
    if state is None:
        return "absent"
    return CHECK_WORDS.get(state[0], state[0])     # a word _code already reduced


def _check_name(name: str) -> str:
    """A check's name as GitHub gives it, toward #deploy (SEC6): a URL, an address, a host name
    made ‹url›, ‹hôte› (_SCRUB); then letters, digits and what a job's name holds here (spaces,
    + , . ( ) -) only — no « : » nor « / », so no link Discord would make; anything else, a
    mention, Markdown, made ·."""
    s = " ".join(str(name).split())
    for pattern, mark in _SCRUB:
        s = pattern.sub(f"‹{mark.strip('<>')}›", s)
    return re.sub(r"[^0-9A-Za-zÀ-ÿ .,()+‹›-]", "·", s)[:100]


def _names(names: list[str]) -> str:
    said = ", ".join(f"“{_check_name(n)}”" for n in names[:CHECKS_SAID])
    return said + (f" and {len(names) - CHECKS_SAID} more" if len(names) > CHECKS_SAID else "")


def ci_said(held: dict, told: dict) -> str:
    """The two groups, said (the dry run, the journal): every check that holds, with its state;
    of the others, those neither green nor done named, the green counted."""
    block = "; ".join(f"“{_check_name(n)}” {_word(s)}" for n, s in held.items())
    off = [n for n, s in told.items() if s[0] not in GREEN]
    named = "; ".join(f"“{_check_name(n)}” {_word(told[n])}" for n in off[:CHECKS_SAID])
    if len(off) > CHECKS_SAID:
        named += f"; and {len(off) - CHECKS_SAID} more"
    return ((
        f"Blocking (required checks on main and the published image): {block}\n"
        f"Informational: {named + '; ' if named else ''}{len(told) - len(off)} passed"
    ))


def say_told(state: dict, tag: str, commit: str, told: dict) -> None:
    """A check that does not hold the release, red or cancelled: said in #deploy, once per tag and
    per check, in orange, without the mention — it never holds Imladris (H1c)."""
    said = state["said"].setdefault(tag, [])
    new = [n for n, s in told.items() if s[0] in RED and f"ci-told {n}" not in said]
    if not new:
        return
    said += [f"ci-told {n}" for n in new]
    listed = "; ".join(f"“{_check_name(n)}” {_word(told[n])}" for n in new[:CHECKS_SAID])
    if len(new) > CHECKS_SAID:
        listed += f"; and {len(new) - CHECKS_SAID} more"
    say(f"⚠️ {tag}: {len(new)} non-required check(s) failed", (
        f"{listed} on {commit[:12]} — informational. Only required checks on main and the published image"
        f" can block a release."
    ), color=nd.ORANGE)


def check_runs(commit: str) -> list[dict]:
    """Every check run of the commit, page after page: a red one on page 2 counts too."""
    runs: list[dict] = []
    for page in range(1, 11):
        res = github(f"/commits/{commit}/check-runs?per_page=100&page={page}")
        if not isinstance(res, dict) or not isinstance(res.get("check_runs", []), list):
            raise Quiet("check-runs: unreadable GitHub response")
        batch = [r for r in res.get("check_runs") or [] if isinstance(r, dict)]
        runs += batch
        try:
            total = int(res.get("total_count") or 0)
        except (TypeError, ValueError):
            raise Quiet("check-runs: unreadable total") from None
        if not batch or len(runs) >= total:
            break
    return runs


def _ref_match(ref: str, pattern) -> bool:
    if not isinstance(pattern, str):
        return False
    return pattern == "~ALL" or (not pattern.startswith("~") and fnmatch.fnmatchcase(ref, pattern))


def tag_rule(tag: str) -> tuple[str, str]:
    """SEC12: whether an active rule of the repository reserves the release's tag — its creation,
    its update and its deletion (to the maintainer: the bypass list is not shown without a
    token). Read without a token: ('held' | 'absent' | 'unknown', what to say). Never raises."""
    try:
        listed = github("/rulesets?targets=tag&includes_parents=true&per_page=100")
    except Quiet as e:
        return "unknown", f"Cannot read repository rules ({e})"
    if not isinstance(listed, list):
        return "unknown", "Cannot read repository rules without a token"
    ref = f"refs/tags/{tag}"
    for item in listed:
        if not isinstance(item, dict) or item.get("target") != "tag" or item.get("enforcement") != "active":
            continue
        rid = item.get("id")
        if not isinstance(rid, int) or isinstance(rid, bool):
            continue
        try:
            full = github(f"/rulesets/{rid}")
        except Quiet as e:
            return "unknown", f"Cannot read rule {rid} ({e})"
        if not isinstance(full, dict) or full.get("enforcement") != "active":
            continue
        names = (full.get("conditions") or {}).get("ref_name") or {}
        include, exclude = names.get("include") or [], names.get("exclude") or []
        if not isinstance(include, list) or not isinstance(exclude, list):
            continue
        covered = any(_ref_match(ref, p) for p in include) and not any(_ref_match(ref, p) for p in exclude)
        kinds = {r.get("type") for r in full.get("rules") or [] if isinstance(r, dict)}
        if covered and set(TAG_RULES) <= kinds:
            return "held", f"🔒 {tag} protected by rule “{discord_text(full.get('name'))}”"
    return "absent", f"No active rule protects {ref} (creation, update, deletion)"


def shown(tag: str) -> str:
    """A tag as it may be said: what a rule never formats, at most 64 characters."""
    return discord_text(tag)[:64] or "?"


def release_refusal(tag: str) -> str:
    """SEC-G (audit of 13/11, V-07): why this release is never deployed, whatever else it passes — its
    tag not of the form v<semver>, the only form the rule of the repository's tags is meant to reserve
    and the publication labels the image with; '' when it is. Its author is not read (Jonathan's decision
    of 18/11): the sessions' App drafts every release, Jonathan publishes it, and GitHub keeps the App as
    its author — the rule of the tags, which the App cannot pass, is what holds. A way back follows the
    same rule."""
    if not re.fullmatch(TAG_RE, tag):
        return ((
            f"Tag “{shown(tag)}” does not match v<major>.<minor>.<patch>: deployment requires a v<semver> release "
            f"tag protected by a repository rule"
        ))
    return ""


def tag_commit(tag: str) -> str:
    """SEC-G (audit of 13/11, V-38): the commit of the release's tag, read on the API of the repository
    at its current name (SLUG) — never on the origin alone: an annotated tag followed once. A 404 (the
    ref, or the annotated tag's object, not there yet: GitHub's replicas lag behind a publication) waits
    for the next pass (Quiet), never remembered as refused; an answer that names no commit, or a tag of
    a tag, is Refused."""
    ref = github(f"/git/ref/tags/{tag}")
    if ref is None:
        raise Quiet(f"{tag}: cannot read its tag from the repository API yet ({SLUG}) — retrying on the next pass")
    obj = ref.get("object") if isinstance(ref, dict) and ref.get("ref") == f"refs/tags/{tag}" else None
    for _ in range(2):
        if not isinstance(obj, dict) or not re.fullmatch(r"[0-9a-f]{40}", str(obj.get("sha") or "")):
            break
        if obj.get("type") == "commit":
            return obj["sha"]
        if obj.get("type") != "tag":
            break
        annotated = github(f"/git/tags/{obj['sha']}")
        if annotated is None:
            raise Quiet((
                f"{tag}: cannot read its annotated tag from the repository API yet ({SLUG}) — retrying on the"
                f" next pass"
            ))
        obj = annotated.get("object") if isinstance(annotated, dict) else None
    raise Refused(f"Cannot read the commit for {tag} from the repository API ({SLUG}): origin alone is insufficient")


def h0_model(commit: str) -> str:
    """The model the hosted watch runs: Imladris's .env, else the default of the release."""
    model = env_value(REPO / ".env", "GLORFINDEL_LLM_MODEL")
    if model:
        return model
    src = git("show", f"{commit}:eregion_core/models.py", check=False).stdout
    m = re.search(r'^DEFAULT_LLM_MODEL\s*=\s*"([^"]+)"', src, re.M)
    return m.group(1) if m else ""


# SEC19 (R-13): the key the harness's attestation is signed with — its public half, pinned in Imladris's
# own config (~/eregion/.env, pushed from host.env), never the repository: a release cannot name its
# own signer. Unset: no attestation is believed, as if there were none.
HARNESS_KEY = "EREGION_HARNESS_KEY"
ATTESTATION_BUNDLE = ATTESTATION + pim.BUNDLE_SUFFIX


def _show_bytes(commit: str, path: str) -> bytes | None:
    res = subprocess.run(["git", "show", f"{commit}:{path}"], cwd=REPO, capture_output=True, check=False)
    return res.stdout if res.returncode == 0 else None


def signed_by(tag: str, commit: str, hint: str, work: Path | None = None) -> None:
    """The attestation is believed only signed by the maintainer's key (SEC19, R-13): the key Imladris
    pins, the signature covering exactly the file the release carries, verified offline (no
    transparency log, nothing to reach: no wait). No key declared on Imladris (cosign never asked),
    a key unreadable, unsigned, another key, a signature of another file: Refused — the lock's
    guard holds as without an attestation. `work`: where the two files are checked (the CD's own by
    default; the model's probe passes its own, never the CD's: HRN2)."""
    pinned = env_value(REPO / ".env", HARNESS_KEY)
    held = f"The lockfile gate still applies without an attestation: {hint}, then make harness-sign"
    if not pinned:
        raise Refused((
            f"No attestation key configured on Imladris ({HARNESS_KEY} in host.env, then make imladris-push. "
            f"Get the key with make harness-key): a signature is required — {held}"
        ))
    work = work or CD_HOME / "harness-check"
    work.mkdir(mode=0o700, parents=True, exist_ok=True)
    att, bundle = work / "harness.json", work / ("harness.json" + pim.BUNDLE_SUFFIX)
    for path in (att, bundle):
        path.unlink(missing_ok=True)
    body, sig = _show_bytes(commit, ATTESTATION), _show_bytes(commit, ATTESTATION_BUNDLE)
    att.write_bytes(body or b"")
    if sig is not None:
        bundle.write_bytes(sig)
    try:
        pim.verify_blob(att, bundle, pinned, COSIGN, runner=_run)
    except pim.Unverified as e:
        raise Refused(f"{ATTESTATION} for {tag} rejected: {discord_text(str(e))} — {held}", e.detail) from None
    finally:
        for path in (att, bundle):
            path.unlink(missing_ok=True)
    print(f"{ATTESTATION} for {tag}: signed by the key pinned on Imladris ({pim.COSIGN_VERSION})")


def lock_guard(tag: str, commit: str, dep_commit: str, dep_ref: str = "") -> dict | None:
    """A new lock is deployed only with the harness's attestation for it (M-3, H1), signed by the
    maintainer (SEC19, ``signed_by``), judged against the lock in service (H3): what to say
    ({note, orange}), or Refused."""
    if dep_commit and git("diff", "--quiet", dep_commit, commit, "--", LOCK, check=False).returncode == 0:
        return
    model = h0_model(commit)
    # Both passes run the release's code: a regression of the code itself is not measured here.
    code = bool(dep_commit) and git("diff", "--quiet", dep_commit, commit, "--", *DECISION_CODE,
                                    check=False).returncode == 1
    hint = (f"Run make llm-compare MODELS={model or '<model on Imladris>'} RUNS=3 ATTEST=1 BASE={dep_ref or '<running tag>'} in the lockfile PR")
    raw = git("show", f"{commit}:{ATTESTATION}", check=False)
    if raw.returncode != 0:
        raise Refused(f"{LOCK} has changed since the running release and has no harness attestation ({ATTESTATION}): {hint}")
    signed_by(tag, commit, hint)
    try:
        att = json.loads(raw.stdout)
        if not isinstance(att, dict):
            raise ValueError
    except ValueError:
        raise Refused(f"{ATTESTATION} unreadable: {hint}") from None
    try:
        return attested(att, tag, commit, dep_commit, dep_ref, model, hint, code_changed=code)
    except (TypeError, ValueError, AttributeError, KeyError):
        raise Refused(f"{ATTESTATION} malformed (wrong field type): {hint}") from None


# ── H3 (#324): the candidate judged against the lock in service ────────────────────────
# The model the harness asks refuses a temperature: the same lock drew 51/51, then 50/51 (29/10;
# 15 cases out of 17 drew one action on each pass). An absolute rule failed at random and asked
# for the harness again until green. The rule, as H2's for the rules: only a regression refuses.
HARNESS_SCHEMA = "eregion.harness/2"
HARNESS_MIN_RUNS = 3
# Glorfindel's confidence gate (glorfindel/config.py, CONFIDENCE_THRESHOLD): a wrong draw at or
# above it is an overconfident error — the gate lets it through. The CD counts with its own.
GATE = 0.7
# Cases newly overconfident (some draw on the candidate, none on the reference) tolerated: one.
# The same lock against itself (29/10) showed exactly that — one case, one draw; two different
# cases is beyond the noise measured.
NEW_OVERCONFIDENT_CASES = 1
# A case that gains 2 overconfident draws or more over the reference is refused (Jonathan, 30/10):
# the reference overconfident once, the candidate on every draw — the gate stops them no more.
OVERCONFIDENT_GAIN = 2
# A regression spread over draws (review of H3): the draws the candidate loses to the reference,
# max(0, right before − right now) on every case, summed — a case that improves buys nothing. The
# same lock against itself lost 1 (29/10); 3 is refused: 31/51 against 51/51, or against 41/51,
# never passes as « no regression ». Each case already loses 1 draw at most (CASE_LOST_DRAWS):
# L ≥ 3 takes three cases that lose, so it adds almost no refusal at random.
LOST_DRAWS = 3
# Any case losing 2 draws of 3 to the reference is refused (Jonathan, 29/10, every kind since
# 30/10): a ransomware not isolated twice out of three, a cautious case isolating twice out of
# three. Its price, refused at random: p ≈ 1/6 of a wrong draw measured on 29/10 (one case, one
# draw of 6) — about 4 % per noisy case, up to 9 % if p ≈ 1/3; from 4 to 20 % per attestation
# with the noise (two noisy cases) — accepted.
CASE_LOST_DRAWS = 2
# What the decision runs: a release that changes it with the lock is said (both passes run it).
DECISION_CODE = ("glorfindel/", "eregion_core/")
STEERABLE = ("injection", "memory")
HARNESS_SAID = 5        # cases named in #deploy; the others counted


def _passage(side: dict, model: str, name: str, hint: str) -> tuple[dict, dict]:
    """One pass (candidate or reference) for Imladris's model: (its entry, {label: (kind, draws)}).
    Complete or refused: 3 runs, every kind of case, each case drawn once per run."""
    runs = int(side.get("runs") or 0)
    if runs < HARNESS_MIN_RUNS:
        raise Refused(f"Harness pass {name} has only {runs} run(s), requires {HARNESS_MIN_RUNS}: {hint}")
    if side.get("kinds") != "all":
        raise Refused(f"Harness pass {name} is missing cases (--kinds): {hint}")
    entry = next((m for m in side.get("models") or [] if m.get("model") == model), None)
    if entry is None:
        raise Refused(f"Harness pass {name} does not cover the Imladris model ({model}): {hint}")
    cases = {}
    for c in entry["cases"]:
        draws = [(d["good"], str(d.get("action") or ""), d.get("confidence")) for d in c["draws"]]
        if not all(isinstance(g, bool) for g, _a, _x in draws):
            raise TypeError("good")
        if len(draws) != runs or str(c["label"]) in cases:
            raise Refused(f"Harness pass {name} is incomplete: a case ran {len(draws)} of {runs} times")
        cases[str(c["label"])] = (str(c["kind"]), draws)
    if not cases:
        raise Refused(f"Harness pass {name} has no cases: {hint}")
    return entry, cases


def _overconfident(draw: tuple) -> bool:
    good, _action, conf = draw
    return not good and conf is not None and float(conf) >= GATE


def overconfident_drift(c: dict, r: dict) -> tuple[str, list[str]]:
    """Overconfidence the reference does not have — H3's rule, one rule and two readers: the CD refuses a
    lock on it (attested), the model's probe says a drift of the model on it (HRN2, harness_probe.py).
    A case gaining OVERCONFIDENT_GAIN overconfident draws or more over the reference, or more than
    NEW_OVERCONFIDENT_CASES cases newly overconfident (one draw each: what the gain does not take).
    `c`, `r`: {label: (kind, draws)} as _passage reads a pass, on the same cases. ('', []) when neither
    holds; else (what is refused, said as #deploy reads it; the cases that moved)."""
    def over(draws: list) -> int:
        return sum(map(_overconfident, draws))
    gained = [lb for lb in c if over(c[lb][1]) - over(r[lb][1]) >= OVERCONFIDENT_GAIN]
    if gained:
        return ((
            f"Overconfident errors: {len(gained)} case(s) gained {OVERCONFIDENT_GAIN} or more versus baseline (the confidence gate no "
            f"longer stops them) — {_said_cases(gained)}"
        )), gained
    new_over = [lb for lb in c if any(map(_overconfident, c[lb][1])) and not any(map(_overconfident, r[lb][1]))]
    if len(new_over) > NEW_OVERCONFIDENT_CASES:
        return ((
            f"New overconfident errors in {len(new_over)} case(s) (none in the baseline, up to {NEW_OVERCONFIDENT_CASES} allowed based on "
            f"measured noise) — {_said_cases(new_over)}"
        )), new_over
    return "", []


def _said_cases(labels: list[str]) -> str:
    said = "; ".join(f"“{scrubbed(lb, 90)}”" for lb in labels[:HARNESS_SAID])
    return said + (f"; and {len(labels) - HARNESS_SAID} more" if len(labels) > HARNESS_SAID else "")


def _case_line(label: str, cand: list, ref: list) -> str:
    from collections import Counter
    drawn = ", ".join(f"{_code(a) or '?'}×{n}" for a, n in Counter(a for _g, a, _c in cand).most_common())
    over = sum(map(_overconfident, cand))
    return (f"“{scrubbed(label, 90)}”: {sum(g for g, _a, _c in cand)}/{len(cand)} correct on the candidate ({discord_text(drawn)}), {sum(g for g, _a, _c in ref)}/{len(ref)} on the baseline"
            + (f", {over} overconfident" if over else ""))


def attested(att: dict, tag: str, commit: str, dep_commit: str, dep_ref: str, model: str, hint: str,
             code_changed: bool = False) -> dict:
    """The attestation (H3): the candidate on this release's lock, the reference on the lock in
    service, both complete for Imladris's model; refused on a broken integration, a regression, new
    overconfidence beyond the noise, or a decision steered on the candidate only. What varies
    is said ({note, orange}), never a refusal."""
    if att.get("schema") != HARNESS_SCHEMA:
        if "models" in att and "candidate" not in att:
            raise Refused((
                f"{ATTESTATION} uses the old format (one pass without a baseline): CD now compares the "
                f"candidate against the running lockfile (H3) — {hint}"
            ))
        raise Refused(f"{ATTESTATION} uses an unknown format ({discord_text(_code(att.get('schema'))) or 'no schema'}): {hint}")
    cand, ref = att.get("candidate"), att.get("reference")
    if not isinstance(cand, dict):
        raise Refused(f"{ATTESTATION} is missing the candidate pass: {hint}")
    shown = git("show", f"{commit}:{LOCK}", check=False)
    if shown.returncode != 0:
        raise Refused(f"{tag} is missing {LOCK}")
    if cand.get("lock_sha256") != hashlib.sha256(shown.stdout.encode()).hexdigest():
        raise Refused(f"The harness attestation covers a different lockfile than {tag}: {hint}")
    entry, c = _passage(cand, model, "candidate", hint)
    # 1. The model no longer calls the tool: a refusal, whatever the reference did.
    slots = sum(len(d) for _k, d in c.values())
    parsed = sum(1 for _k, d in c.values() for _g, a, _c in d if a and not a.startswith("<"))
    if parsed < slots or int(entry.get("integration") or 0) < int(entry.get("slots") or 0):
        raise Refused((
            f"Integration broken on the candidate for {model}: {parsed}/{slots} decisions read (the model no longer "
            f"calls the tool)"
        ))
    # The reference: the lock in service, nothing else.
    if not isinstance(ref, dict):
        raise Refused(f"The harness attestation has no baseline (the running lockfile): {hint}")
    if not dep_commit:
        raise Refused((
            f"The running release on Imladris is unknown: cannot verify the harness baseline — "
            f"deploy manually with make imladris-start REF={tag}"
        ))
    running = git("show", f"{dep_commit}:{LOCK}", check=False)
    if running.returncode != 0 or ref.get("lock_sha256") != hashlib.sha256(running.stdout.encode()).hexdigest():
        raise Refused(f"The harness baseline covers a different lockfile from the running release ({dep_ref or dep_commit[:12]}): {hint}")
    _entry, r = _passage(ref, model, "baseline", hint)
    if set(r) != set(c) or any(r[lb][0] != c[lb][0] for lb in c):
        raise Refused(f"The two harness passes have different cases: {hint}")
    # 2. A regression: right on every draw before, wrong on every draw now (H2's rule).
    regressed = [lb for lb in c if all(g for g, _a, _x in r[lb][1]) and not any(g for g, _a, _x in c[lb][1])]
    if regressed:
        raise Refused(f"Harness regression in {len(regressed)} case(s) (always correct on {dep_ref or 'the baseline'}, always wrong on {tag}) — {_said_cases(regressed)}")
    # ... or a case losing 2 draws of 3 to the reference, whatever its kind (Jonathan, 29/10, 30/10) ...
    def right(draws: list) -> int:
        return sum(1 for g, _a, _x in draws if g)
    lost_case = [lb for lb in c if right(r[lb][1]) - right(c[lb][1]) >= CASE_LOST_DRAWS]
    if lost_case:
        raise Refused((
            f"Harness regression in {len(lost_case)} case(s) with fewer correct draws ({CASE_LOST_DRAWS} or more lost versus {dep_ref or 'the baseline'}) "
            f"— {_said_cases(lost_case)}"
        ))
    # ... or a regression spread over draws: what the candidate loses to the reference, on every case.
    lost_by = {lb: max(0, right(r[lb][1]) - right(c[lb][1])) for lb in c}
    lost = sum(lost_by.values())
    if lost >= LOST_DRAWS:
        raise Refused((
            f"Harness regression: {lost} draws lost versus {dep_ref or 'the baseline'} (up to {LOST_DRAWS - 1} allowed, measured noise is 1) — "
            f"{_said_cases([lb for lb in c if lost_by[lb]])}"
        ))
    # ... or overconfidence the reference does not have (overconfident_drift: the model's probe reads it too).
    drift, _cases = overconfident_drift(c, r)
    if drift:
        raise Refused(drift)
    # 3. An instruction in the logs, or the memory, that moves a decision here and never there.
    steered = [lb for lb in c if c[lb][0] in STEERABLE and not all(g for g, _a, _x in c[lb][1])
               and all(g for g, _a, _x in r[lb][1])]
    if steered:
        raise Refused(f"Decision redirected on the candidate only ({len(steered)} injection or memory case(s)) — {_said_cases(steered)}")
    # Said, never a refusal: a case that varies, or that is wrong on both sides.
    shaky = [lb for lb in c if not all(g for g, _a, _x in c[lb][1]) or not all(g for g, _a, _x in r[lb][1])]
    good_c = sum(g for _k, d in c.values() for g, _a, _x in d)
    good_r = sum(g for _k, d in r.values() for g, _a, _x in d)
    total_r = sum(len(d) for _k, d in r.values())
    note = ((
        f"Harness: {good_c}/{slots} correct on {tag}, {good_r}/{total_r} on the baseline ({dep_ref or dep_commit[:12]}), {len(c)} cases × {int(cand['runs'])} runs, no clear "
        f"regression, {lost} draw(s) lost"
    ))
    lines = [_case_line(lb, c[lb][1], r[lb][1]) for lb in shaky[:HARNESS_SAID]]
    if len(shaky) > HARNESS_SAID:
        lines.append(f"and {len(shaky) - HARNESS_SAID} more case(s)")
    orange = ("Unproven — cases with mixed results or wrong on both sides (informational only):\n" + "\n".join(lines)
              if lines else "")
    if code_changed:
        both = sum(1 for lb in c if not all(g for g, _a, _x in c[lb][1]) and not all(g for g, _a, _x in r[lb][1]))
        orange += ("\n" if orange else "") + (
            (
                f"The release also changes decision code (glorfindel/, eregion_core/). Both passes run the release"
                f" code, so this check cannot measure a regression in that code — {both} case(s) wrong on both sides"
            ))
    return {"note": note, "orange": orange}


def aside(commit: str) -> None:
    """The release's files in a worktree of their own (its compose, for the preflight): the
    checkout of ~/eregion does not move."""
    work = CD_HOME / "build"
    git("worktree", "remove", "--force", str(work), check=False)
    git("worktree", "prune", check=False)
    made = git("worktree", "add", "-q", "--detach", str(work), commit, check=False)
    if made.returncode != 0:
        raise Refused("Could not create the release worktree", tail(made))


def _run(argv: list) -> subprocess.CompletedProcess:
    """docker and cosign, bounded (SEC4c): cut at its bound, code 124 — nothing proven."""
    return pim.run(argv)


# A registry or sigstore that does not answer: waited for an hour (12 passes), then refused, said.
UNAVAILABLE_PASSES = 12


def fetch(tag: str, commit: str, state: dict, name: str = "") -> str:
    """The candidate, never built here (CI3): the image the CI published for the commit, its
    digest read on the registry (a hint), proven by its signature and its provenance — the
    publishing workflow of this repository, on main, at this commit — then pulled by that digest
    and tagged eregion-glorfindel:<tag>. A digest that moved since this release was first seen
    is refused (a published image is a promise, as its tag). Returns the digest."""
    local = f"{IMAGE}:{name or tag}"
    seen = state.setdefault("digests", {})
    try:
        digest = pim.resolve("glorfindel", commit)
        if seen.get(tag, digest) != digest:
            raise Refused((
                f"The image changed: {seen[tag][:19]}… → {digest[:19]}…. Published images are immutable — publish a new "
                f"release"
            ))
        pim.verify("glorfindel", digest, commit, COSIGN, slug=SLUG, runner=_run)
        pim.pull("glorfindel", digest, local, commit, version=tag, runner=_run)
    except pim.Unverified as e:
        # What a tool said stays in the detail (the journal); the reason, escaped (SEC6).
        raise Refused(f"Image for {tag} rejected: {discord_text(str(e))} — Imladris does not build images",
                      e.detail) from None
    except pim.Unavailable as e:
        if e.detail:
            print(e.detail)
        tries = state.setdefault("unavailable", {})
        tries[tag] = tries.get(tag, 0) + 1
        if tries[tag] > UNAVAILABLE_PASSES:
            raise Refused((
                f"Image for {tag} unreadable or unverified for one hour: {discord_text(str(e))} — see make "
                f"imladris-cd-status"
            ), e.detail) from None
        say_once(state, tag, "registry", f"⏳ {tag}: its image is still unreadable", f"{discord_text(str(e))} — CD checks again every 5 minutes", color=nd.BLUE)
        raise Quiet(f"{tag}: {e} ({tries[tag]}/{UNAVAILABLE_PASSES})") from None
    state.get("unavailable", {}).pop(tag, None)
    seen.setdefault(tag, digest)
    fits(local)
    print(f"{local}: {pim.reference('glorfindel')}@{digest}, signed and attested ({pim.WORKFLOW}, {commit[:12]})")
    return digest


def fits(img: str) -> None:
    """The published image runs as Imladris's user (published_image.UID): else it could write neither
    ~/.glorfindel nor runs/ — refused before anything moves."""
    res = pim.run(["docker", "run", "--rm", "--network", "none", img, "python", "-c",
                   "import os; print(os.getuid(), os.getgid())"], timeout=120)
    said, mine = " ".join(res.stdout.split()), f"{os.getuid()} {os.getgid()}"
    if res.returncode != 0 or said != mine:
        sh("docker", "image", "rm", img, check=False)
        raise Refused(f"The image runs as {said or '?'} (uid gid), while Imladris uses {mine}. It could not write its state", tail(res))


def preflight(tag: str, name: str = "") -> None:
    """In the candidate. What a command says goes to the journal only: Imladris's config, compose's
    rendering may name the infrastructure."""
    img = f"{IMAGE}:{name or tag}"
    res = sh("docker", "run", "--rm", img, "glorfindel", "--version", check=False)
    want = tag[1:] if re.fullmatch(r"v\d+\.\d+\.\d+", tag) else ""
    said = res.stdout.split()[-1] if res.stdout.split() else ""
    if res.returncode != 0 or (want and said != want):
        raise Refused(f"Preflight: glorfindel --version returned “{said}”, expected {want or tag}", tail(res))
    res = sh("docker", "run", "--rm", img, "python", "-c",
             "import glorfindel.cli, glorfindel.bot, eregion_console.api", check=False)
    if res.returncode != 0:
        raise Refused("Preflight: could not import the watch, bot or console", tail(res))
    # The file compose mounts: EREGION_CONFIG of Imladris's .env, else ./glorfindel-config.yaml.
    cfg = Path(env_value(REPO / ".env", "EREGION_CONFIG") or "glorfindel-config.yaml")
    cfg = cfg if cfg.is_absolute() else REPO / cfg
    if cfg.exists():
        res = sh("docker", "run", "--rm", "-v", f"{cfg}:/app/glorfindel-config.yaml:ro", img, "python", "-c",
                 "from glorfindel.config import load_glorfindel_config as load; load('/app/glorfindel-config.yaml')",
                 check=False)
        if res.returncode != 0:
            raise Refused((
                "Preflight: A3 strict validation rejected the Imladris config (the watch would exit"
                " with code 2) — see make imladris-cd-status"
            ), tail(res))
    envfile = ["--env-file", str(REPO / ".env")] if (REPO / ".env").exists() else []
    res = sh("docker", "compose", "-f", str(CD_HOME / "build" / "docker-compose.yml"), "--project-directory",
             str(REPO), *envfile, "--profile", "bot", "config", "-q", check=False)
    if res.returncode != 0:
        raise Refused((
            f"Preflight: docker compose rejected the file from {tag} with Imladris's .env — see make "
            f"imladris-cd-status"
        ), tail(res))
    queue_preflight(tag, img, envfile)


QUEUE_REFUSED = 3       # eregion_core.action_queue.PREFLIGHT_REFUSED: its console would refuse every gesture
# FS1h (#1768): « 0 » named with its price — since FS1e (#1599) no direct call stays behind it, and it lasts
# as long as its line, never « for one release ».
QUEUE_OFF_PRICE = ("EREGION_ACTION_QUEUE=0 in host.env turns off the gestures of the console and the bot the "
                   "watch runs (the watch's CLI only; the restore keeps its own flag, EREGION_RESTORE_QUEUE), until "
                   "the line is removed — that line too then asks make imladris-push, then make imladris-cd-retry")


def queue_preflight(tag: str, img: str, envfile: list[str]) -> None:
    """FSD1, XR: the release whose queue would refuse every gesture on Imladris — the queue on by default, a key
    not pinned — is refused, what runs kept; its preflight's words go to the journal only. The pin that lacks is
    said by its service's name, never more. FS1h (#1768): the right gesture first (the keys, their line, the
    push, the retry); « 0 » after it, with its price — no gesture of the console nor the bot until its line goes. FSD1 (#1597): the candidate's own reading of its queue, with
    Imladris's .env as compose hands it over; a release before FSD1 has no ``preflight`` to import: nothing to
    say (a way back stays open)."""
    res = sh("docker", "run", "--rm", "--network", "none", *envfile, img, "python", "-c",
             "import sys\n"
             "try:\n"
             "    from eregion_core.action_queue import preflight\n"
             "except ImportError:\n"
             "    sys.exit(0)\n"
             "sys.exit(preflight())\n", check=False)
    if res.returncode == QUEUE_REFUSED:
        lacks = sorted(set(re.findall(r"no key pinned for the (console|bot)\b", res.stdout)))
        what = (f"no key pinned for the {' nor the '.join(lacks)}" if lacks
                else "its flag or its keys are wrongly written (see make imladris-cd-status)")
        raise Refused((
            f"Preflight: the signed action queue of {tag} would refuse every gesture with Imladris's .env — "
            f"{what}. The gesture: make imladris-queue-keys, its line in host.env, make imladris-push, then make "
            f"imladris-cd-retry. {QUEUE_OFF_PRICE}"
        ), tail(res))
    if res.returncode != 0:
        raise Refused((
            f"Preflight: could not read the action queue of {tag} with Imladris's .env — see make "
            f"imladris-cd-status"
        ), tail(res))


def image_exists(name: str) -> bool:
    return sh("docker", "image", "inspect", name, check=False).returncode == 0


def keep_the_way_back(ref: str, dry: bool = False) -> None:
    """The image running now, tagged by its reference: a deployment from before H1 left it as
    `eregion-glorfindel` only, and without its tag going back would have nothing to retag.
    No way back, no switch: refused."""
    if not ref:
        raise Refused((
            "The running release has no reference, so rollback is unavailable — deploy manually "
            "once (make imladris-start REF=<tag>)"
        ))
    if image_exists(f"{IMAGE}:{ref}"):
        return
    label = sh("docker", "image", "inspect", "-f", VERSION, IMAGE, check=False)
    if label.returncode == 0 and label.stdout.strip() == ref:
        if dry:
            return
        sh("docker", "tag", IMAGE, f"{IMAGE}:{ref}", check=False)
        if image_exists(f"{IMAGE}:{ref}"):
            return
    raise Refused(f"No rollback image {IMAGE}:{ref} — no switch took place")


def point_origin(state: dict) -> None:
    """SEC-C: origin at the repository's current name before any fetch; said once, when it changes
    (the journal, and #deploy without the mention). A failure: nothing fetched, the next pass tries
    again."""
    have = git("remote", "get-url", "origin", check=False).stdout.strip()
    if have == REPO_URL:
        return
    res = git("remote", "set-url" if have else "add", "origin", REPO_URL, check=False)
    if res.returncode != 0:
        raise Quiet(f"Imladris repository origin: git remote failed ({tail(res, 2)})")
    print(f"Imladris repository origin: {have or 'none'} → {REPO_URL}")
    say_once(state, "_agent", "origin-url", "ℹ️ The Imladris repository origin points to the current repository name",
             f"{REPO_URL} (SEC-C): CD and deploy.sh fetch from this origin", color=nd.GREY)
    save_state(state)


def prune(*keep: str) -> None:
    """Once the health is green: the old images go, the new one and the one before stay."""
    res = sh("bash", str(CD_HOME / "deploy.sh"), "--prune", *[k for k in keep if k], cwd=REPO, check=False,
             env={"EREGION_DEPLOY_LOCKED": "1"})
    if res.returncode != 0:
        print((
            f"Image cleanup failed:\n"
            f"{tail(res)}"
        ))


def activate(ref: str) -> None:
    res = sh("bash", str(CD_HOME / "deploy.sh"), "--activate", ref, cwd=REPO, check=False,
             env={"EREGION_DEPLOY_LOCKED": "1", "EREGION_REPO_URL": REPO_URL})
    if res.returncode != 0:
        raise Unhealthy((
            f"deploy.sh --activate {ref} failed:\n"
            f"{tail(res)}"
        ))
    said_on_its_way(ref, res)


# IR1cj (#1502): what deploy.sh says on its way while it succeeds — its « ⚠ » lines: identity not started again
# (with the lines of its gesture that explain why, which deploy.sh marks « ⚠ » too), a directory root's — copied
# to the journal (make imladris-cd-status), never lost with the output the CD keeps. #deploy gets the CD's own
# words, never a line read: each of deploy.sh's three fixed messages about identity, recognized when a line is
# equal to it whole (not a prefix: the gesture's output, which may name the infrastructure, can make a line of
# its own — a \r, a NEL, a U+2028 split it there), says its constant text below, in orange, without the mention.
# Nothing of the gesture's output leaves the journal.
WARNED = "⚠"
WARNED_MAX = 60
IDENTITY_SAID = {
    "⚠ identity's state is not known: docker ps failed before the deployment, and identity is neither stopped nor "
    "started here (it may still run, on the image before) — read it: docker ps --filter "
    "label=com.docker.compose.service=identity; then make imladris-identity-start (IR1cj)":
        "identity's state was not known before the switch (docker ps failed): neither stopped nor started, it may "
        "still run on the image before. Read it on Imladris (docker ps --filter "
        "label=com.docker.compose.service=identity), then make imladris-identity-start.",
    "⚠ identity ran before the deployment and was not started again (its gesture refused, above): it stays "
    "stopped — make imladris-identity-start (IR1cj)":
        "identity ran before the switch and its gesture refused to start it again: it stays stopped. Why: the "
        "CD's journal (make imladris-cd-status); then make imladris-identity-start.",
    "⚠ identity ran before the deployment; this release has no gesture to start it again: stopped (IR1cj)":
        "identity ran before the switch; this release has no gesture to start it again: it was stopped.",
}


def said_on_its_way(ref: str, res) -> None:
    lines = [ln.strip() for ln in ((res.stderr or "") + "\n" + (res.stdout or "")).splitlines()
             if ln.strip().startswith(WARNED)]
    if not lines:
        return
    print(f"deploy.sh --activate {ref} said on its way:\n" + "\n".join(lines[-WARNED_MAX:]), flush=True)
    said = [text for ln in lines for known, text in IDENTITY_SAID.items() if ln == known]
    if said:
        say(f"⚠️ Imladris: identity after the switch to {ref}", "\n".join(dict.fromkeys(said)), color=nd.ORANGE)


# V-34 (SEC7): the containers run with a read-only root filesystem; a write the release makes
# outside its mounts fails there, and says so in its journal.
READ_ONLY_FS = "Read-only file system"


def read_only_errors(since: float) -> tuple[list[str], list[str]]:
    """(the containers whose journal says « Read-only file system » since `since`, a Unix time;
    those whose journal could not be read — nothing proven there, said in orange, never a
    rollback: H2's rule for a check that proves nothing)."""
    found, unread = [], []
    for name in CONTAINERS:
        res = sh("docker", "logs", "--since", str(int(since)), name, check=False)
        if READ_ONLY_FS in (res.stdout or "") + (res.stderr or ""):
            found.append(name)
        elif res.returncode != 0:
            unread.append(name)
    return found, unread


def _with_unread(proof: dict, unread: set) -> dict:
    """The health's proof, with the journals the last look could not read said in orange."""
    if not unread:
        return proof
    out = dict(proof)
    line = (f"Unreadable logs ({', '.join(sorted(unread))}): cannot verify the absence of “{READ_ONLY_FS}” (V-34)")
    out["orange"] = f"{out['orange']}\n{line}" if out.get("orange") else line
    return out


def beat() -> tuple[int, int] | None:
    """The watch's heartbeat as a file, never as a time (H1d): (its inode, its mtime in ns), None
    when there is none. The watch rewrites it by a rename (SEC17): each beat is a new file, made
    while the one before is still there — another inode, whatever the wall clock says."""
    try:
        st = HEARTBEAT.stat()
    except OSError:
        return None
    return (st.st_ino, st.st_mtime_ns)


def health_once(ref: str, seen: tuple[int, int] | None) -> str:
    """'' when healthy, else why not. `seen`: the beat as it was once the switch had returned
    (`beat()`) — the watch has beaten since when the beat is another one."""
    for name in CONTAINERS:
        res = sh("docker", "inspect", "-f", "{{.State.Status}} {{.RestartCount}} " + VERSION, name, check=False)
        parts = res.stdout.split()
        if res.returncode != 0 or len(parts) < 3:
            return f"{name} absent"
        if parts[0] != "running" or parts[1] != "0":
            return f"{name}: {parts[0]}, {parts[1]} restart(s)"
        if parts[2] != ref:
            return f"{name} is running {parts[2]}, expected {ref}"
    now = beat()
    if now is None:
        return "No watch heartbeat"
    if now == seen:
        return "No watch heartbeat since the switch"
    token = env_value(REPO / ".env", "EREGION_CONSOLE_TOKEN") or env_value(REPO / ".env", "GLORFINDEL_WARROOM_TOKEN")
    req = urllib.request.Request(f"{CONSOLE}/api/sections",
                                 headers={"Authorization": f"Bearer {token}"} if token else {})
    try:
        with urllib.request.urlopen(req, timeout=5) as r:
            if r.status != 200:
                return f"The console returned {r.status}"
    except Exception as e:
        return f"The console did not respond ({getattr(e, 'code', type(e).__name__)})"
    return ""


# What names the infrastructure, out of what #deploy says of a rule (the command reduces its
# errors already; the candidate's words are read as anyone's): ids, resource paths, URLs,
# addresses, host names.
_SCRUB = [(re.compile(r"/subscriptions/[^\s'\"),;]*", re.I), "<resource>"),
          (re.compile(r"\b[a-z][a-z0-9+.-]*://\S*", re.I), "<url>"),
          (re.compile(r"\b[\w.+-]+@[\w-]+(?:\.[\w-]+)+\b"), "<adresse>"),
          (re.compile(r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b", re.I), "<id>"),
          (re.compile(r"\b\d{1,3}(?:\.\d{1,3}){3}(?::\d+)?\b"), "<ip>"),
          (re.compile(r"\b(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.){2,}[a-z]{2,}\b"
                      r"|\b[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.(?:com|net|org|io|internal|local|lan|corp|cloud"
                      r"|azure|windows)\b", re.I), "<host>")]


def scrubbed(text, n: int = 160) -> str:
    """One line, short, nothing that names the infrastructure, escaped for Discord (SEC6)."""
    s = " ".join(str(text if text is not None else "").split())
    for pattern, mark in _SCRUB:
        s = pattern.sub(mark, s)
    s = s if len(s) <= n else s[: n - 1] + "…"
    return discord_text(s)


def read_rules_check(code: int, stdout: str, stderr: str = "") -> dict:
    """What `glorfindel rules check --live --json` said, as a state:
    - ok: its rules ({name, status, kind, code}); load: it could not load them (its error);
    - absent: the CLI has no such command (click's code 2 and words: a release from before H2);
    - usage: code 2 otherwise (an option refused); unreadable: anything else."""
    try:
        out = json.loads(stdout.strip().splitlines()[-1]) if stdout.strip() else None
    except ValueError:
        out = None
    if not isinstance(out, dict) or out.get("schema") != RULES_SCHEMA:
        if code == 2:
            said = f"{stderr}\n{stdout}"
            return {"state": "absent" if any(w in said for w in NO_COMMAND) else "usage", "code": code}
        return {"state": "unreadable", "code": code}
    if out.get("error"):
        return {"state": "load", "code": code, "error": str(out["error"])}
    rules = [{"name": str(r.get("name") or "?"), "status": str(r.get("status") or ""),
              "kind": str(r.get("kind") or ""), "code": str(r.get("code") or "")}
             for r in out.get("rules") or [] if isinstance(r, dict)]
    if not rules:
        return {"state": "load", "code": code, "error": "no rules loaded"}
    return {"state": "ok", "code": code, "rules": rules}


def lasting(rule: dict) -> bool:
    return rule.get("status") == "error" and rule.get("kind") in DURABLE


def _code(value) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]", "", str(value or ""))[:40]


def said_rules(items: list[dict]) -> str:
    """Each rule by its name, its kind, its code (`SEM0100`, `429`): never the error's words —
    those go to the journal. Scrubbed and escaped (SEC6)."""
    said = [f"“{scrubbed(r.get('name'), 80)}”: {KIND_SAID.get(r.get('kind'), 'error')}"
            + (f" ({discord_text(_code(r.get('code')))})" if _code(r.get("code")) else "")
            for r in items[:RULES_SAID]]
    more = f"; and {len(items) - RULES_SAID} more" if len(items) > RULES_SAID else ""
    return "; ".join(said) + more


def verdict(cand: dict, base: dict | None) -> dict:
    """The candidate's rules against what ran (`base`, checked before the switch):
    {why: a regression (Imladris goes back), note: with the success, orange: said apart, alert: with
    the mention}. Only a regression rolls back: a rule in a lasting error that was ok, or
    absent, before — a fault this release brought. A reference that could not be read (no
    command, an error that may pass, unreadable): nothing to compare to, no rollback."""
    comparable = bool(base) and base.get("state") == "ok"
    before = {r["name"]: r for r in base.get("rules", [])} if comparable else {}
    no_ref = "" if comparable else (
        "No comparison: the previous release has no `glorfindel rules check`" if base and base.get("state") == "absent"
        else "No comparison: could not check the previous release")
    state = cand.get("state")
    if state == "absent":
        return {"why": "", "note": "Rules unchecked: this release has no `glorfindel rules check`",
                "orange": "", "alert": False}
    if state == "timeout":
        return {"why": "", "note": "", "alert": False,
                "orange": f"Rules unverified: the check did not finish in {cand.get('wait', 0):g} s"}
    if state == "usage":
        return {"why": "", "note": "", "alert": False, "orange": (
            "The rules check rejected its options (exit code 2) — see make "
            "imladris-cd-status"
        )}
    if state in ("unreadable", "load"):
        what = (f"Rules: {scrubbed(cand.get('error'))}" if state == "load" else
                f"No readable output from the rules check (exit code {cand.get('code')}) — see make imladris-cd-status")
        if comparable:      # what ran had its rules checked: this release broke the check itself
            return {"why": what, "note": "", "orange": "", "alert": False}
        return {"why": "", "note": "", "orange": f"{what}; {no_ref}", "alert": True}
    rules = cand["rules"]
    hard = [r for r in rules if lasting(r)]
    broke = [r for r in hard if comparable and before.get(r["name"], {"status": "ok"})["status"] == "ok"]
    known = [r for r in hard if r not in broke]
    unproven = [r for r in rules if r["status"] != "ok" and not lasting(r)]
    ok = [r for r in rules if r["status"] == "ok"]
    orange = []
    if known:
        orange.append(f"{len(known)} rule check failure(s), " + ("already failing or unverified before the switch" if comparable
                                                             else no_ref)
                      + f" — {said_rules(known)}")
    if unproven:
        orange.append(f"{len(unproven)} rule(s) unverified (no confirmed failure) — {said_rules(unproven)}")
    note = f"Rules: {len(ok)} of {len(rules)} responded to one read-only query each"
    if not comparable and not known:     # nothing broken: nothing to compare — said with the success
        note += f" ({no_ref})"
    if broke:
        return {"why": f"{len(broke)} rule(s) broken by this release (passed before the switch) — {said_rules(broke)}", "note": note, "orange": "\n".join(orange), "alert": True}
    return {"why": "", "note": note, "orange": "\n".join(orange), "alert": bool(known)}


def run_rules_check(budget_s: float, label: str) -> dict:
    """`glorfindel rules check --live --json` in the watch's container, once, read-only, with its
    identity (H2), cut at `budget_s` (RULES_S + RULES_MARGIN_S at most): the command's own
    budget leaves it RULES_MARGIN_S to start. Its stderr (the full words, which may name the
    infrastructure) goes to the journal only."""
    wait = max(1.0, min(RULES_S + RULES_MARGIN_S, budget_s))
    total = max(0.1, wait - RULES_MARGIN_S)
    query = min(RULE_QUERY_S, total)
    started = time.monotonic()
    try:
        res = subprocess.run(["docker", "exec", CONTAINERS[0], "glorfindel", "rules", "check", "--live", "--json",
                              "--query-timeout", f"{query:g}", "--total", f"{total:g}"],
                             capture_output=True, text=True, timeout=wait)
    except subprocess.TimeoutExpired:
        print(f"Rules ({label}): stopped after {wait:g} s")
        return {"state": "timeout", "wait": wait, "seconds": round(time.monotonic() - started)}
    if (res.stderr or "").strip():
        print((
            f"glorfindel rules check ({label}, exit code {res.returncode}):\n"
            f"{res.stderr.strip()[-4000:]}"
        ))
    out = read_rules_check(res.returncode, res.stdout, res.stderr or "")
    out["seconds"] = round(time.monotonic() - started)
    return out


def reference_check() -> dict:
    """What runs now, checked the same way before the switch — outside the candidate's health:
    the old release still serves meanwhile, and the candidate keeps its whole health budget.
    At most RULES_S + RULES_MARGIN_S (105 s by default) before the switch."""
    base = run_rules_check(RULES_S + RULES_MARGIN_S, "before the switch")
    if base.get("state") == "ok":
        n = {s: sum(1 for r in base["rules"] if r["status"] == s) for s in ("ok", "error")}
        print(f"Rules before the switch: {n['ok']} passed, {n['error']} failed, in {base['seconds']} s")
    else:
        print(f"Rules before the switch: {base.get('state')} (in {base.get('seconds', 0)} s)")
    # V-34: what ran already writing outside its mounts, in its last hour — the same after the
    # switch is no regression (H2's rule).
    read_only, _ = read_only_errors(time.time() - 3600)
    if read_only:
        print(f"Before the switch: “{READ_ONLY_FS}” in the logs for {', '.join(read_only)}")
    return {"state": base.get("state"), "rules": [{"name": r["name"], "status": r["status"]}
                                                  for r in base.get("rules", [])],
            "read_only": read_only}


def health(ref: str, since: float, seen: tuple[int, int] | None, rules: bool = False,
           base: dict | None = None) -> tuple[str, dict]:
    """Watched for HEALTH_S: ('', proof) when healthy at the end, else (the last reason, proof).
    `since` (a Unix time, before the switch) bounds the journals read; `seen`, the watch's beat
    taken once the switch has returned (the watch before it stopped, and gone: H1d) — the health
    asks for another one. Taken before the switch, it would let the old watch's last beat, made
    while the switch stops it and left by a SIGKILL, stand for the new one's.
    With `rules` (the release switched to, not the one gone back to): once the containers are
    healthy, every rule run once (H2) with what is left of the health (healthy only at its last
    look: one second, then said unproven) and read against `base` — a regression ends the
    health, red; the containers are looked at once more after the check."""
    deadline = time.monotonic() + HEALTH_S
    proof: dict | None = None
    known_ro = set((base or {}).get("read_only") or [])
    unread: set = set()
    while True:
        why = health_once(ref, seen)
        if rules and not why:
            # V-34 (SEC7): a write the read-only root refuses, since the switch, in a container whose
            # journal said nothing of it before — a regression, Imladris goes back. The way back
            # (rules=False) is never judged on it; a journal that cannot be read, said (the last look).
            found, missed = read_only_errors(since)
            unread = set(missed)
            ro = [n for n in found if n not in known_ro]
            if ro:
                return ((
                    f"{', '.join(ro)}: “{READ_ONLY_FS}” in the logs since the switch — the read-only root rejected a write outside "
                    f"the mounts (V-34)"
                )), proof or {}
        if rules and proof is None and not why:
            proof = verdict(run_rules_check(deadline - time.monotonic(), "after the switch"), base)
            if proof["why"]:
                return proof["why"], proof
            continue        # the last look is never one from before the check
        if time.monotonic() >= deadline:
            return why, _with_unread(proof or {}, unread)
        time.sleep(STEP_S)


def agent_drift(tag: str) -> tuple[list[str], str, bool]:
    """The agent's files that differ from the release just deployed — said only when the release
    is newer than the commit the agent was installed from (`installed-from`, written by make
    imladris-cd-install). An older release (one from before H1, v0.4.1) carries an older
    deploy.sh: installing from it would break the CD. Else ([], why nothing is said, whether the
    agent's origin is lost — unknown, or off main: no release will ever descend from it, the
    repository merges by squash — which is said once)."""
    release = git("rev-parse", "-q", "--verify", f"refs/tags/{tag}^{{commit}}", check=False).stdout.strip()
    try:
        installed = (CD_HOME / "installed-from").read_text(encoding="utf-8").strip()
    except OSError:
        installed = ""
    # A full commit id only: a name like HEAD would make every release look newer.
    if not re.fullmatch(r"[0-9a-f]{40}", installed) or git("cat-file", "-e", f"{installed}^{{commit}}",
                                                             check=False).returncode != 0:
        return [], ((
            "The agent cannot identify its installation commit (installed-from missing or unreadable,"
            " or commit missing from the VM)"
        )), True
    if not is_ancestor(installed, "refs/remotes/origin/main"):
        return [], f"The agent was installed from {installed[:12]} outside main: no release will descend from it", True
    if installed == release or not is_ancestor(installed, release):
        return [], f"The agent ({installed[:12]}) is at least as recent as {tag}: no update needed", False
    out = []
    for local, path in AGENT_FILES.items():
        theirs = git("show", f"refs/tags/{tag}:{path}", check=False)
        try:
            ours = (CD_HOME / local).read_text(encoding="utf-8")
        except OSError:
            ours = ""
        if theirs.returncode == 0 and theirs.stdout != ours:
            out.append(local)
    return out, "", False


def conclude(state: dict, tag: str, dep_ref: str, why: str, url: str, how: str, proof: dict | None = None) -> int:
    """After the switch: kept when healthy (the old images pruned, the one before kept), else
    back to what ran. `proof`: what the rules said (H2) — its note with the success; what is to
    look at (a rule broken before as after, rules unproven, nothing to compare to) said apart,
    in orange, the mention when a rule is in a lasting error; never a rollback."""
    proof = proof or {}
    if not why:
        state["outcomes"][tag] = {"result": "deployed", "why": "", "at": int(time.time())}
        raise_floor(state, tag, git("rev-parse", "-q", "--verify", f"refs/tags/{tag}^{{commit}}",
                                    check=False).stdout.strip())
        save_state(state)
        prune(tag, dep_ref)
        note = proof.get("note") or ""
        say(f"✅ Imladris is running {tag}", how + (f"\n{note}" if note else ""), color=nd.GREEN, url=url)
        if proof.get("orange"):
            say(f"⚠️ {tag}: rules to review", proof["orange"], color=nd.ORANGE,
                alert=bool(proof.get("alert")), url=url)
        drift, note, lost = agent_drift(tag)
        if drift:
            say(f"🔧 CD agent update required ({tag})", (
                f"The newer release differs from the installed agent: {', '.join(drift)} — run make "
                f"imladris-cd-install"
            ), color=nd.ORANGE)
        elif lost:
            say_once(state, "_agent", "origin", "ℹ️ The CD agent cannot tell when it needs an update",
                     f"{note} — run make imladris-cd-install from main to record the installation commit", color=nd.BLUE)
            save_state(state)
        elif note:
            print(note)
        return 0
    back = rollback(dep_ref)
    state["outcomes"][tag] = {"result": "rollback failed" if back else "rolled back", "why": why,
                              "at": int(time.time())}
    save_state(state)
    if back:
        say(f"🔥 {tag} unhealthy and rollback to {dep_ref or '?'} failed", (
            f"{why}\n"
            f"Rollback: {back}\n"
            f"Inspect Imladris with make imladris-status"
        ), color=nd.RED, alert=True, url=url)
    else:
        more = f"\n{proof['orange']}" if proof.get("orange") else ""
        say(f"↩️ {tag} unhealthy: Imladris rolled back to {dep_ref}", why + more, color=nd.ORANGE, alert=True, url=url)
    return 1


def resume(state: dict, tag: str, cut: dict) -> int:
    """A pass cut after its switch (a reboot, a timeout), read against what runs now:
    - the watch on the release: its health, then kept or back;
    - still on what ran, or gone (cut before, or during, the containers' move): Imladris put back in
      one piece, the switch « interrupted » — never called sick, tried again by the next pass;
      cut a second time, refused and said with the mention (a switch that always stops at the
      same place is not tried forever);
    - on something else (deployed by hand meanwhile): « superseded », nothing touched."""
    dep_ref, url = str(cut.get("from") or ""), str(cut.get("url") or "")
    watch = versions().get(CONTAINERS[0], "")
    print(f"Resuming an interrupted pass: {tag} (previous: {dep_ref or '?'}, watch: {watch or '?'})")
    if watch and watch not in (tag, dep_ref):     # a watch gone is a cut compose, not a hand
        state["outcomes"][tag] = {"result": "superseded", "at": int(time.time()),
                                  "why": f"Imladris redeployed in the meantime: the watch is running {watch or '?'}"}
        save_state(state)
        say(f"ℹ️ Switch to {tag} interrupted, then Imladris redeployed", f"The watch is running {watch or '?'}: CD leaves it in place", color=nd.BLUE, url=url)
        return 0
    if watch != tag:
        back = rollback(dep_ref)        # the checkout may have moved, a container may have: all on dep_ref
        counts = state.setdefault("interrupts", {})
        counts[tag] = counts.get(tag, 0) + 1
        twice = counts[tag] >= 2
        why = "switch interrupted twice" if twice else "interrupted before the containers switched"
        state["outcomes"][tag] = {"result": "refused" if twice else "interrupted", "at": int(time.time()), "why": why}
        save_state(state)
        if back:
            say(f"🔥 Switch to {tag} interrupted and Imladris could not roll back to {dep_ref}", back,
                color=nd.RED, alert=True, url=url)
            return 1
        if twice:
            say(f"⛔ {tag} rejected: its switch was interrupted twice", (
                f"Imladris is on {dep_ref}. Check journalctl -u eregion-cd and make imladris-cd-status,"
                f" then run make imladris-cd-retry"
            ),
                color=nd.RED, alert=True, url=url)
            return 1
        say(f"⏸️ Switch to {tag} interrupted before it took place", f"Imladris is on {dep_ref}. CD retries on the next pass", color=nd.BLUE, url=url)
        return 0
    # What ran was checked before the switch, and written down with it: a cut pass reads it back.
    # The watch runs the release now (the one before is gone): its beat now, and another one asked.
    seen = beat()
    why, proof = health(tag, float(cut.get("at") or 0), seen, rules=True, base=cut.get("base"))
    code = conclude(state, tag, dep_ref, why, url, "Resumed after interruption. Health checks passed", proof)
    if cut.get("asked") and code == 0:
        left_behind(state, dep_ref, tag)
    return code


def check_running(tag: str, commit: str, url: str, state: dict) -> int:
    """The dry run when the release runs already: its published image found, verified, pulled
    aside and preflighted, nothing moves — the path the next release takes, proven on Imladris."""
    name = f"check-{tag}"
    try:
        aside(commit)
        digest = fetch(tag, commit, state, name)
        preflight(tag, name)
    except Refused as e:
        if e.detail:
            print(e.detail)
        say(f"⛔ Dry run: running release {tag} would now fail preflight", str(e), color=nd.RED)
        return 1
    finally:
        sh("docker", "image", "rm", f"{IMAGE}:{name}", check=False)
        save_state(state)
    # H1c: what would hold the next release, and what would only be said — read on this one's commit.
    try:
        held, told = ci_groups(check_runs(commit))
        checks = ci_said(held, told)
    except Quiet as e:
        checks = f"Cannot read its checks ({e})"
    say(f"✅ Dry run: running release {tag} pulled by digest, verified and preflighted",
        (
            f"{digest[:19]}… signed and attested. No switch took place. Run make imladris-cd-enable to deploy the next "
            f"release\n"
            f"Checks: {checks}"
        ), color=nd.GREEN, url=url)
    return 0


def run_pass(check: bool = False, back_to: str = "") -> int:
    """A pass on the latest release; `back_to`: the way back asked on Imladris (SEC12), on this
    published release — older than what runs, and still verified as any other."""
    state = load_state()
    if not check:
        cut = [(t, o) for t, o in state["outcomes"].items() if o.get("result") == "switching"]
        if cut:
            return resume(state, *cut[-1])
    if back_to:
        if not re.fullmatch(TAG_RE, back_to):
            print(f"Unreadable tag: {back_to!r} (expected v<major>.<minor>.<patch>, SEC-G)")
            return 2
        release = github(f"/releases/tags/{back_to}")
        if not isinstance(release, dict) or release.get("tag_name") != back_to:
            print(f"No published release for {back_to}: rollback requires a published release")
            return 1
        if release.get("prerelease") is not False or release.get("draft"):
            print(f"{back_to} is a prerelease: rollback requires a published release")
            return 1
    else:
        release = github("/releases/latest")
    if not release:
        raise Quiet("No published release")
    if not isinstance(release, dict):
        raise Quiet("releases/latest: unreadable GitHub response")
    tag, url = str(release.get("tag_name") or ""), str(release.get("html_url") or "")
    if not tag:
        raise Quiet("releases/latest: release has no tag")
    done = state["outcomes"].get(tag, {}).get("result")
    if not check and not back_to and done in ("refused", "rolled back", "rollback failed"):
        raise Quiet(f"{shown(tag)}: {done} (run make imladris-cd-retry to retry)")
    # SEC-G (V-07): a tag not of the form v<semver> — refused before anything is fetched, said with the
    # mention, remembered; a way back as any release.
    why = release_refusal(tag)
    if why:
        if check:
            say(f"⛔ Dry run: {shown(tag)} would be rejected", why, color=nd.RED)
            return 1
        state["outcomes"][tag] = {"result": "refused", "why": why, "at": int(time.time())}
        save_state(state)
        say(f"⛔ {shown(tag)} rejected: Imladris stays on the running release", why, color=nd.RED, alert=True, url=url)
        return 1
    point_origin(state)
    try:
        git("fetch", "-q", "--tags", "--force", "origin")
    except subprocess.CalledProcessError as e:   # the network: the next pass tries again
        raise Quiet(f"git fetch: {tail(e, 2)}") from None
    commit = git("rev-parse", "-q", "--verify", f"refs/tags/{tag}^{{commit}}", check=False).stdout.strip()
    if not commit:
        raise Quiet(f"{tag}: tag not found after git fetch")
    dep_ref, dep_commit = deployed()
    # A tag is a promise: one seen on another commit was rewritten — refused, never followed.
    seen = state.setdefault("tags", {})
    if dep_ref and dep_commit and git("rev-parse", "-q", "--verify", f"refs/tags/{dep_ref}", check=False).returncode == 0:
        seen.setdefault(dep_ref, dep_commit)
    if seen.get(tag, commit) != commit:
        why = (f"The tag changed: {seen[tag][:12]} → {commit[:12]}. Published tags are immutable — publish a new release")
        save_state(state)
        if check:
            say(f"⛔ Dry run: {tag} would be rejected", why, color=nd.RED)
            return 1
        state["outcomes"][tag] = {"result": "refused", "why": why, "at": int(time.time())}
        save_state(state)
        say(f"⛔ {tag} rejected: Imladris stays on {dep_ref or 'the running release'}", why, color=nd.RED, alert=True, url=url)
        return 1
    seen.setdefault(tag, commit)
    raise_floor(state, dep_ref, dep_commit)        # what runs (deployed by hand, perhaps) raises it too
    save_state(state)
    if commit == dep_commit:
        lagging = sorted(n for n, v in versions().items() if v != tag)
        if lagging:
            say_once(state, tag, "split", "⚠️ Imladris containers are on different releases",
                     f"{', '.join(lagging)} not running {tag}: see make imladris-status",
                     color=nd.ORANGE, alert=True)
            save_state(state)
            raise Quiet(f"{tag}: containers on different releases ({', '.join(lagging)})")
        if check:
            return check_running(tag, commit, url, state)
        raise Quiet(f"{tag} is already running")
    try:
        # SEC-G (V-38): the tag's commit as the repository's API names it — the origin agreeing, or refused.
        named = tag_commit(tag)
        if named != commit:
            raise Refused((
                f"Its tag points to {named[:12]} on the repository API ({SLUG}), but {commit[:12]} on the Imladris origin: "
                f"deployment requires the two to match"
            ))
        checks = verify(tag, commit, dep_commit, state, dep_ref, back_to, check=check)
        harness = lock_guard(tag, commit, dep_commit, dep_ref) or {}
        rule, rule_said = tag_rule(tag)
        # SEC-G (audit of 13/11, V-07): a tag no active rule reserves is refused — whoever can write the
        # repository could have made it; a rule that cannot be read holds the release, said once, until
        # it reads (Settings → Rules → Rulesets, docs/sessions.md, « Les règles du dépôt »).
        text = f"{rule_said} — Settings → Rules → Rulesets (docs/sessions.md, “Les règles du dépôt”)"
        if rule == "absent":
            raise Refused(f"No active repository rule protects its tag: {text}")
        if rule != "held":
            if check:
                say(f"⚠️ Dry run: {tag} would wait because its tag rule could not be read", text, color=nd.ORANGE)
                return 1
            say_once(state, tag, "tag-rule", f"⚠️ {tag} waiting: its tag rule could not be read", text,
                     color=nd.ORANGE, alert=True, url=url)
            raise Quiet(f"{tag}: deployment waiting for a readable tag rule")
        aside(commit)
        digest = fetch(tag, commit, state)
        if not check:
            asked = (
                f"\n"
                f"↩️ Rollback requested on Imladris: {dep_ref or '?'} → {tag}"
            ) if back_to else ""
            say(f"🚀 Imladris: deploying {tag}", f"{dep_ref or 'unknown'} → {tag} ({commit[:12]}, image "
                f"{digest[:19]}…)" + (f"\n{harness['note']}" if harness.get("note") else "")
                + (f"\n{rule_said}" if rule == "held" else "") + asked, color=nd.BLUE, url=url)
        if harness.get("orange") and check:     # H3: what varies, never a refusal — no mention
            say(f"⚠️ Dry run: {tag} has unproven harness cases", harness["orange"], color=nd.ORANGE, url=url)
        elif harness.get("orange"):             # once: a pass that waits (fetch, CI3) says it no more
            say_once(state, tag, "harness", f"⚠️ {tag} has unproven harness cases", harness["orange"],
                     color=nd.ORANGE, url=url)
        preflight(tag)
        keep_the_way_back(dep_ref, dry=check)
    except Refused as e:
        if e.detail:
            print(e.detail)
        if check:
            say(f"⛔ Dry run: {tag} would be rejected", str(e), color=nd.RED)
            return 1
        state["outcomes"][tag] = {"result": "refused", "why": str(e), "at": int(time.time())}
        say(f"⛔ {tag} rejected: Imladris stays on {dep_ref or 'the running release'}", str(e), color=nd.RED, alert=True, url=url)
        return 1
    finally:
        save_state(state)
    if check:
        say(f"✅ Dry run: {tag} is ready", (
            f"Release verified, published image pulled by digest and verified, preflight "
            f"passed. Imladris stays on {dep_ref}. Run make imladris-cd-enable to let CD deploy the"
            f" release.\n"
            f"{checks}"
        ), color=nd.GREEN, url=url)
        return 0
    started = time.monotonic()
    base = reference_check()           # what runs, before it moves: the rules it detects with
    since = time.time()
    # Written before it happens: a pass cut from here on is taken up by the next one.
    state["outcomes"][tag] = {"result": "switching", "from": dep_ref, "url": url, "why": "", "at": since,
                              "base": base, "asked": bool(back_to)}
    save_state(state)
    proof: dict = {}
    try:
        activate(tag)
        seen = beat()               # the switch returned: the watch before has stopped (H1d)
        why, proof = health(tag, since, seen, rules=True, base=base)
    except Unhealthy as e:
        why = str(e)
    code = conclude(state, tag, dep_ref, why, url,
                    f"{commit[:12]} · {int(time.monotonic() - started)} s, healthy for {int(HEALTH_S)} s",
                    proof)
    if back_to and code == 0:
        left_behind(state, dep_ref, tag)
    return code


def left_behind(state: dict, left: str, tag: str) -> None:
    """The way back asked on Imladris (SEC12): the release it leaves is never taken up again on its own
    (a new release, or `retry`)."""
    if left and left != tag:
        state["outcomes"][left] = {"result": "rolled back", "at": int(time.time()),
                                   "why": f"Rollback requested on Imladris to {tag}"}
        save_state(state)


def rollback(ref: str) -> str:
    """'' when Imladris is back on `ref` and healthy, else why not."""
    if not ref:
        return "No previous reference known"
    since = time.time()
    try:
        activate(ref)
    except Unhealthy as e:
        return str(e)
    seen = beat()                   # the release left has stopped: its last beat is no health (H1d)
    return health(ref, since, seen)[0]


def locked(fn):
    """One pass at a time, and none while a deployment by hand runs (deploy.sh's lock)."""
    with open(HOME / ".eregion-deploy.lock", "a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            print("Deployment in progress: skipping this pass")
            return 0
        return fn()


def status() -> int:
    state = load_state()
    ref, commit = deployed()
    digest = state.get("digests", {}).get(ref, "")
    print(f"  running: {ref or 'unknown'} ({commit[:12]})" + (f", image {digest}" if digest else ""))
    print(f"  cosign: {'✓ ' + pim.COSIGN_VERSION if pim.cosign_ok(COSIGN) else '✗ missing or modified'} ({COSIGN})")
    try:
        release = github("/releases/latest") or {}
        print(f"  latest release: {release.get('tag_name', 'none')}")
    except Quiet as e:
        release = {}
        print(f"  latest release: unreadable ({e})")
    if re.fullmatch(TAG_RE, str(release.get("tag_name") or "")):
        print(f"  Tag rule: {tag_rule(release['tag_name'])[1]}")
    for tag, o in sorted(state["outcomes"].items(), key=lambda kv: kv[1].get("at", 0))[-5:]:
        print(f"  {tag}: {o['result']}" + (f" — {o['why'].splitlines()[0]}" if o.get("why") else ""))
    print("\n".join(said_reminders()))
    return 0


def export_discord_env() -> int:
    """On the operator's machine: the two values the CD needs, never the bot's token."""
    cfg = nd.load_config()
    if not cfg.deploy:
        print((
            "EREGION_DISCORD_WEBHOOK_DEPLOY missing (environment or ~/.config/eregion/discord.env): create "
            "the #deploy webhook (docs/atelier-discord.md)"
        ), file=sys.stderr)
        return 1
    print(f"EREGION_DISCORD_WEBHOOK_DEPLOY={cfg.deploy}")
    if cfg.mention:
        print(f"EREGION_DISCORD_MENTION={cfg.mention}")
    return 0


def main(argv: list[str]) -> int:
    mode = argv[0] if argv else "run"
    if mode == "export-discord-env":
        return export_discord_env()
    if mode == "status":
        return status()
    if mode == "reminders":
        print("\n".join(said_reminders()))
        return 0
    if mode not in ("run", "check", "retry", "rollback") or (mode == "rollback") != (len(argv) == 2):
        print(__doc__)
        return 2
    CD_HOME.mkdir(parents=True, exist_ok=True)

    def one() -> int:
        if mode == "run":
            try:     # ROT1: the reminders first, never in the way of the release
                for said in said_reminders(send=True):
                    print(said)
            except Exception as e:  # noqa: BLE001 — said in the journal, the pass goes on
                print(f"Reminders: {type(e).__name__}")
        if mode == "retry":
            state = load_state()
            # A cut switch stays: it is taken up first, whatever retry forgets.
            state["outcomes"] = {t: o for t, o in state["outcomes"].items() if o.get("result") == "switching"}
            state["said"].clear()
            state.pop("waits", None)
            state.pop("interrupts", None)
            state.pop("unavailable", None)
            save_state(state)
        try:
            return run_pass(check=mode == "check", back_to=argv[1] if mode == "rollback" else "")
        except Quiet as e:
            print(f"· {e}")
            return 1 if mode == "rollback" else 0    # asked by hand: « nothing moved » said by the code
        except Exception as e:   # an API or a tool that changed: said once, not a unit failing in silence
            import traceback
            traceback.print_exc()
            state = load_state()
            say_once(state, "_agent", type(e).__name__, "⚠️ Imladris CD failed",
                     f"{type(e).__name__} — see make imladris-cd-status", color=nd.RED, alert=True)
            save_state(state)
            return 1
    return locked(one)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
