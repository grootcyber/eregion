#!/usr/bin/env python3
"""nightly_invariants — a counterexample of the nightly invariants opens its issue (NGT1, #1310; docs/operations.md,
« Un contre-exemple de la nuit d'invariants, son issue »).

  nightly_invariants.py issues --run-id ID [--repo OWNER/NAME] [--days 7] [--summary FILE] [--dry-run]
      in GitHub Actions: invariants.yml's `issues` job, after both machines (pushed by Jonathan, PR #1476).
      Reads the night's jobs and their logs, classes each red,
      opens one issue per invariant and class or comments the open one, and says the week's reds by class.
  nightly_invariants.py week [--repo OWNER/NAME] [--days 7] [--summary FILE]
      the week's reds by class alone, read only.

The nights of 27 and 28/11 found two counterexamples, I11 and I7: they were seen only at the release
gate of the 0.6.14 (the tenth pass, P10-2). CI13 (#986) makes one night say its seed and where its machine
runs before its step's bound cuts it; it opens nothing and counts nothing. This reads the nights after
they ran:
- **the class of a red**, from the job's log (`gh api …/actions/jobs/ID/logs`), machine by machine (the
  step that runs tests/unit/test_invariants.py, Azure's, or test_invariants_aws.py, AWS's):
  `counterexample` — an invariant's property broken (`AssertionError: I7: …`), the invariant named;
  `error` — the machine raised something else (a crash of the product or of the fake), its exception's
  type named, beside an invariant too (a sub-exception of a group, another test of the file); `timeout` — the step or the job cut by its bound (CI13's ground: no issue); `other` — red
  outside the machines' properties (the install, the collection, a process killed): no issue either.
  Whether a counterexample is the product's defect, the oracle's or the fake's is a human's triage;
- **the slices** (NGT2, #1941): Linux plays its night in slices, one job each (`invariants (ubuntu-latest,
  slice 2)`), macOS in one; every job is read. A red batch under a time budget names its own seed and size
  (`its batch seed S, N sequences`), the ones that replay it, read before the run's. A job that did not
  succeed under a name neither a machine's nor one of the night's others (`OTHER_JOBS`) is said unread,
  by its name (NGT2b, #1945): the night is not counted green behind a job renamed;
- **one issue per invariant and class** (`counterexample` and `error`, whatever slice or system), opened while none is open, else
  the open one commented — a later night never opens another. An issue is the bot's
  (github-actions[bot]) and carries its key in its body (`<!-- eregion-invariant-night: {...} -->`):
  anyone else's issue is never read, a key of the wrong shape is ignored, a closed issue counts for
  nothing (the counterexample back after its fix opens a new one);
- **the week's reds by class**: the scheduled nights of the last DAYS days, each class with its nights
  and what broke — in the job's summary and in each issue or comment. CI13 makes one night tell a cut
  from a counterexample; this counts them across the nights, so that three nights cut in a row (18 to
  20/11, no issue) are seen as such.

Nothing of the log's free text is written: only what its shape is checked against (an invariant's id, an
exception's type, a seed, a number of sequences, the machine, the system), the run's link and commit, and
the fixed text around them. Every text is checked before it is written (`neutral`): no address, no GUID, no
Azure path, no e-mail, no other workflow's key. `--dry-run` reads GitHub and writes nothing there: it
prints what it would open or comment.

The order, assumed: the night, then the week, then the open issues, then the writes. A week unread still
lets the night's issues be written, their text saying the week unread; the open issues unread write
nothing, so that no issue is ever doubled.

Exit 0. Exit 1 when an answer of GitHub is not of the shape expected (`Unexpected`): the run is not an
invariants run, a JSON that is not an object where one is expected, a job without its id. Exit 2 when a
call to GitHub failed (`GitHubError`): the run, a job's log, the week's runs, the issues, a write — a dry
run included. What could be done is done. Standard library only.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from collections import defaultdict
from dataclasses import dataclass, replace
from datetime import datetime, timedelta, timezone

WORKFLOW = ".github/workflows/invariants.yml"
BOT = "github-actions[bot]"
CLASSES = {
    "counterexample": "counterexample",
    "error": "error of the machine",
    "timeout": "cut by its bound",
    "other": "another red",
}
ISSUED = ("counterexample", "error")             # the classes that open an issue
MACHINES = {
    "azure": ("tests/unit/test_invariants.py", "the simulated Azure machine", "tests/unit/test_invariant_regressions.py"),
    "aws": ("tests/unit/test_invariants_aws.py", "the simulated AWS machine",
            "tests/unit/test_invariant_regressions_aws.py"),
}
SYSTEMS = {"ubuntu": "Linux", "macos": "macOS"}
# A job of the night: `invariants (ubuntu-latest)`, and since NGT2 (#1941) a slice of Linux's,
# `invariants (ubuntu-latest, slice 2)` — each slice read, none left out.
JOB_NAME = re.compile(r"invariants \((ubuntu|macos)-[\w.-]+(?:, slice (\d{1,2}))?\)")
# The night's other jobs, no machine in them: `issues` (this one) and, with NGT2's patch, the merge of the
# slices' databases. NGT2b (#1945): a job of any other name that did not succeed is said unread, by its
# name — a machine's job renamed in the workflow would otherwise let a red night count green. One that
# succeeded is passed over, as these are: it carries no red, and saying it would redden nothing.
OTHER_JOBS = frozenset({"a counterexample of the night, an issue", "the night's database, both slices"})
SLUG = re.compile(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+")
SERVER = re.compile(r"https://[A-Za-z0-9.-]+")
SHA = re.compile(r"[0-9a-f]{40}")
DAY = re.compile(r"(\d{4}-\d\d-\d\d)T")
# A job's log, as the API gives it: each line after its timestamp; a step begins with its group.
STAMP = re.compile(r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d+)?Z ?")
STEP = "##[group]Run "
SEED = re.compile(r"Hypothesis seed (\d{1,19}) for every property test")
EXAMPLES = re.compile(r"^\s*GLORFINDEL_INVARIANT_EXAMPLES: (\d{1,6})\s*$")
# NGT2 (#1941): a machine under its time budget plays its sequences in batches of a seed each; a red batch
# says its own (tests/unit/invariant_budget.py) — the seed and the sequences that replay it alone.
BATCH = re.compile(r"its batch seed (\d{1,19}), (\d{1,6}) sequences: replay")
SUMMARY = re.compile(r"\b\d+ (?:passed|failed|skipped|xfailed|xpassed|deselected|errors?)\b.* in \d+(?:\.\d+)?s\b")
FAILED = re.compile(r"\b(\d+) failed\b")
CUT = re.compile(r"##\[error\]The (?:action '[^']*' has timed out after \d+ minutes|operation was canceled)")
# The invariant an assertion names, as the machines word it: `I7:`, `I3 (said):`, `I5Q:`, `L1 for a block (L1Qs):`
# — the invariant itself (I3, I5, L1), its variant or its words aside.
INVARIANT = re.compile(r"\bAssertionError: ([ILU]\d{1,2})(?![0-9])[^\n:]{0,60}:")
RAISED = re.compile(r"^FAILED \S+ - ([A-Za-z_][\w.]{0,120}?)(?::|$| \()")
# A sub-exception of an exception group, as pytest draws it (`  | KeyError: 'x'`): a class's name, capitalised
# (a module's path before it), never a line of code (`|     else:`).
SUB_RAISED = re.compile(r"^(?:E\s+)?[\s+|-]*\|\s+((?:[a-z_]\w*\.)*[A-Z]\w{0,60})(?::|$)")
# What wraps or carries the failures, never one of its own: an invariant's assertion, a group, Hypothesis's.
WRAPPERS = {"AssertionError", "ExceptionGroup", "BaseExceptionGroup", "FlakyFailure", "Flaky", "MultipleFailures"}
# Hypothesis's own words drawn like a sub-exception, never one (NGT2b, #1945): its explain phase writes
# `| Explanation:` in a group, then the lines only failing examples ran — read, it opened `error / Explanation`.
NOT_RAISED = {"Explanation"}
NAME = re.compile(r"(?:[ILU]\d{1,2}|[A-Za-z_]\w{0,60})")
KEY = re.compile(r"<!-- eregion-invariant-night: (\{[^<>]*\}) -->")
# What an issue never says (`neutral`): each with what it is.
NOT_SAID = (
    ("an IPv4 address", re.compile(r"\b\d{1,3}(?:\.\d{1,3}){3}\b")),
    ("a GUID", re.compile(r"\b[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\b")),
    ("an Azure path", re.compile(r"/subscriptions/|/resourcegroups/|/providers/microsoft\.", re.I)),
    ("an e-mail address", re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")),
    ("another workflow's key", re.compile(r"eregion-pip-audit")),
)


class GitHubError(RuntimeError):
    """A call to GitHub that failed (exit 2)."""


class Unexpected(RuntimeError):
    """An answer of GitHub not of the shape expected, or a run that is not an invariants run (exit 1)."""


@dataclass(frozen=True)
class Red:
    """What broke in one job of a night: its class, what it names (an invariant, an exception's type; empty
    for a cut or another red), the machine and the system, the seed and the sequences of its step (of its red
    batch under a budget: what replays it), and the slice of the night it ran in (NGT2; None: the only one)."""
    klass: str
    name: str
    machine: str
    system: str
    seed: int | None = None
    examples: int | None = None
    slice: int | None = None


@dataclass
class Night:
    run_id: int
    day: str
    sha: str
    url: str
    scheduled: bool
    reds: list[Red]
    unread: list[str]
    gh_failed: bool = False         # a call to GitHub failed while reading it (exit 2), not a shape (exit 1)


# ── A job's log ────────────────────────────────────────────────────────────────────────────────────

def _lines(log: str) -> list[str]:
    return [STAMP.sub("", line) for line in log.splitlines()]


def machine_steps(log: str) -> dict[str, list[str]]:
    """Each machine's step of a job's log, by the test file its command runs: {machine: its lines}."""
    out: dict[str, list[str]] = {}
    current = None
    for line in _lines(log):
        if line.startswith(STEP):
            words = line[len(STEP):].split()
            current = next((m for m, (path, *_) in MACHINES.items() if path in words), None)
            if current is not None:
                out.setdefault(current, [])
        if current is not None:
            out[current].append(line)
    return out


def _first(pattern: re.Pattern, lines: list[str]) -> int | None:
    for line in lines:
        if m := pattern.search(line):
            return int(m.group(1))
    return None


def _raised(lines: list[str]) -> list[str]:
    """The exceptions' types a failing step names, their last part: pytest's short summary (`FAILED … -
    KeyError: …`) and the sub-exceptions of a group (`| KeyError: …`)."""
    names = []
    for line in lines:
        if m := RAISED.match(line) or SUB_RAISED.match(line):
            name = m.group(1).rsplit(".", 1)[-1]
            if NAME.fullmatch(name) and name not in NOT_RAISED:
                names.append(name)
    return sorted(set(names))


def judge_step(machine: str, system: str, lines: list[str], cut: bool = False) -> list[Red]:
    """The reds of one machine's step: none when pytest ended with nothing failed."""
    seed, examples = _first(SEED, lines), _first(EXAMPLES, lines)
    batch = next((m for line in lines if (m := BATCH.search(line))), None)
    if batch:                    # a red batch under a budget (NGT2): its own seed and size replay it
        seed, examples = int(batch.group(1)), int(batch.group(2))
    summary = next((line for line in reversed(lines) if SUMMARY.search(line)), None)
    if summary is None:          # pytest never said its end: cut by its bound, or killed
        klass = "timeout" if cut or any(CUT.search(line) for line in lines) else "other"
        return [Red(klass, "", machine, system, seed, examples)]
    failed = FAILED.search(summary)
    if not failed or int(failed.group(1)) == 0:
        return [Red("other", "", machine, system, seed, examples)] if re.search(r"\b\d+ errors?\b", summary) else []
    invariants = sorted({m.group(1) for line in lines for m in INVARIANT.finditer(line)})
    raised = _raised(lines)
    if not invariants:
        return [Red("error", n, machine, system, seed, examples)
                for n in ([n for n in raised if n not in WRAPPERS - {"AssertionError"}] or ["Exception"])]
    reds = [Red("counterexample", n, machine, system, seed, examples) for n in invariants]
    # Beside an invariant, what the step raised of its own (a group's KeyError, another test of the file
    # that crashed): an error of the machine too, never lost behind the invariant.
    reds += [Red("error", n, machine, system, seed, examples) for n in raised if n not in WRAPPERS]
    return reds


def judge_job(name: str, conclusion: str | None, log: str) -> list[Red]:
    """The reds of one job of the night (`invariants (ubuntu-latest)`, `invariants (ubuntu-latest, slice 2)`):
    none when it succeeded."""
    m = JOB_NAME.fullmatch(name or "")
    if not m or conclusion == "success":
        return []
    system, cut = m.group(1), conclusion in ("cancelled", "timed_out")
    part = int(m.group(2)) if m.group(2) else None
    reds = []
    for machine, lines in machine_steps(log).items():
        reds += judge_step(machine, system, lines, cut=cut)
    if not reds:
        reds = [Red("timeout" if cut or CUT.search(log) else "other", "", "", system)]
    return [replace(red, slice=part) for red in reds]


# ── GitHub ─────────────────────────────────────────────────────────────────────────────────────────

def _gh(args: list[str], stdin: str | None = None) -> str:
    res = subprocess.run([os.environ.get("EREGION_GH", "gh"), *args], input=stdin, capture_output=True, text=True,
                         timeout=120)
    if res.returncode != 0:
        raise GitHubError(f"gh {' '.join(args[:2])}: {(res.stderr or res.stdout).strip()[:300]}")
    return res.stdout


def _json(gh, args: list[str]) -> dict:
    """An object GitHub answers: GitHubError when the call failed, Unexpected when it is no JSON object."""
    try:
        value = json.loads(gh(args))
    except ValueError as e:
        raise Unexpected(f"gh {' '.join(args[:2])}: not JSON ({e})") from None
    if not isinstance(value, dict):
        raise Unexpected(f"gh {' '.join(args[:2])}: a JSON {type(value).__name__}, not an object")
    return value


def _list(value, what: str) -> list:
    if value is None:
        return []
    if not isinstance(value, list):
        raise Unexpected(f"{what}: a JSON {type(value).__name__}, not a list")
    return value


def _stream(text: str):
    """The JSON values `gh --jq` prints, one after another."""
    dec, i = json.JSONDecoder(), 0
    while True:
        while i < len(text) and text[i].isspace():
            i += 1
        if i >= len(text):
            return
        value, i = dec.raw_decode(text, i)
        yield value


# Match control strings before single escapes, then remove the remaining C0, DEL and C1 controls.
TERMINAL_CONTROL = re.compile(
    r"(?:\x1b\]|\x9d)[^\x07\x1b\x9c\r\n]*(?:\x07|\x1b\\|\x9c|(?=[\r\n]|$))"
    r"|(?:\x1b[PX^_]|[\x90\x98\x9e\x9f])[^\x1b\x9c\r\n]*(?:\x1b\\|\x9c|(?=[\r\n]|$))"
    r"|(?:\x1b\[|\x9b)[0-?]*[ -/]*[@-~]"
    r"|\x1b[ -/]*[0-~]|[\x00-\x08\x0b-\x1f\x7f-\x9f]"
)


def _strip_terminal(text: str) -> str:
    """Remove terminal sequences and controls, keeping tabs and newlines."""
    return TERMINAL_CONTROL.sub("", text)


def _job_log(gh, slug: str, job_id: int) -> str:
    """Read a job log, retrying once if an older gh lacks the flag."""
    path = f"repos/{slug}/actions/jobs/{job_id}/logs"
    flag = "--allow-escape-sequences"
    try:
        log = gh(["api", path, flag])
    except GitHubError as e:
        if f"unknown flag: {flag}" not in _strip_terminal(str(e)):
            raise
        log = gh(["api", path])
    return _strip_terminal(log)


def read_night(gh, slug: str, run_id: int, server: str = "https://github.com") -> Night:
    """One run of invariants.yml: its jobs' reds, read from the logs of the jobs that did not succeed.
    Unexpected when the run is not an invariants run or its answers not of their shape; GitHubError when
    the run or its jobs could not be read. A job's log not read is said (`unread`, `gh_failed`)."""
    run = _json(gh, ["api", f"repos/{slug}/actions/runs/{run_id}"])
    if run.get("path") != WORKFLOW:
        raise Unexpected(f"run {run_id} is not a run of {WORKFLOW}")
    day = DAY.match(str(run.get("created_at") or ""))
    sha = str(run.get("head_sha") or "")
    night = Night(run_id, day.group(1) if day else "", sha if SHA.fullmatch(sha) else "",
                  f"{server}/{slug}/actions/runs/{run_id}", run.get("event") == "schedule", [], [])
    jobs = _list(_json(gh, ["api", f"repos/{slug}/actions/runs/{run_id}/jobs?per_page=100"]).get("jobs"), "jobs")
    for job in jobs:
        if not isinstance(job, dict):
            night.unread.append(f"a job of another shape ({type(job).__name__})")
            continue
        name, conclusion = str(job.get("name") or ""), job.get("conclusion")
        if conclusion in ("success", None, "skipped") or name in OTHER_JOBS:
            continue
        if not JOB_NAME.fullmatch(name):
            night.unread.append(f"{_strip_terminal(name)[:120]}: a job of no name expected, "
                                f"{_strip_terminal(str(conclusion))[:20]}, not read")
            continue
        job_id = job.get("id")
        if not isinstance(job_id, int) or isinstance(job_id, bool):
            night.unread.append(f"{name}: no id of its shape ({job_id!r})")
            continue
        try:
            log = _job_log(gh, slug, job_id)
        except GitHubError as e:
            night.unread.append(f"{name}: its log not read ({_strip_terminal(str(e))})")
            night.gh_failed = True
            continue
        night.reds += judge_job(name, conclusion, log)
    return night


def week_nights(gh, slug: str, now: datetime, days: int, server: str, current: Night | None = None) -> list[Night]:
    """The scheduled nights of the last `days` days, ended, and the current one when it is scheduled."""
    cutoff = now - timedelta(days=days)
    since, after = cutoff.date().isoformat(), cutoff.strftime("%Y-%m-%dT%H:%M:%SZ")
    runs = _list(_json(gh, ["api", f"repos/{slug}/actions/workflows/invariants.yml/runs?event=schedule"
                                   f"&created=%3E%3D{since}&per_page=50"]).get("workflow_runs"), "workflow_runs")
    nights = [current] if current is not None and current.scheduled else []
    seen = {n.run_id for n in nights}
    for run in runs:
        if not isinstance(run, dict):
            raise Unexpected(f"a run of another shape ({type(run).__name__})")
        rid = run.get("id")
        if not isinstance(rid, int) or rid in seen or run.get("status") != "completed" \
                or str(run.get("created_at") or "") < after:
            continue
        seen.add(rid)
        try:
            nights.append(read_night(gh, slug, rid, server))
        except RuntimeError as e:       # GitHubError or Unexpected: that night said unread, the others read
            nights.append(Night(rid, "", "", f"{server}/{slug}/actions/runs/{rid}", True, [], [str(e)],
                                isinstance(e, GitHubError)))
    return sorted(nights, key=lambda n: (n.day, n.run_id))


# ── The week, by class ─────────────────────────────────────────────────────────────────────────────

def _where(red: Red, slices: bool = True) -> str:
    machine = {"azure": "Azure", "aws": "AWS"}.get(red.machine, "")
    part = f"slice {red.slice}" if slices and red.slice else ""
    return ", ".join(x for x in (machine, SYSTEMS.get(red.system, ""), part) if x)


def week_count(nights: list[Night]) -> dict[str, list[tuple[str, Red]]]:
    """Each class: (the night's day, a red) for every red of the nights, a night once per class and place — the
    same invariant broken in both slices of one night (NGT2), with two seeds, counted once."""
    out: dict[str, list[tuple[str, Red]]] = {k: [] for k in CLASSES}
    for night in nights:
        seen = set()
        for red in night.reds:
            if (key := (red.klass, red.name, red.machine, red.system)) not in seen:
                seen.add(key)
                out[red.klass].append((night.day, red))
    return out


def week_text(nights: list[Night], days: int) -> str:
    count = week_count(nights)
    green = sum(1 for n in nights if not n.reds and not n.unread)
    unread = sum(1 for n in nights if n.unread and not n.reds)
    lines = [f"**The reds of the last {days} nights, by class** ({len(nights)} scheduled night(s) read, "
             f"{green} green" + (f", {unread} unread" if unread else "") + ")", "",
             "| Class | Nights | What broke |", "|---|---|---|"]
    for klass, label in CLASSES.items():
        seen = count[klass]
        broke = " ; ".join(f"{day[5:]}: " + " ".join(x for x in (red.name, f"({_where(red, False)})") if x)
                           for day, red in seen) or "—"
        lines.append(f"| {label} | {len({day for day, _ in seen})} | {broke} |")
    return "\n".join(lines) + "\n"


# ── The issues ─────────────────────────────────────────────────────────────────────────────────────

def parse_key(body: str) -> tuple[str, str] | None:
    """(name, class) of the key an issue's body carries; None without one, or of the wrong shape."""
    m = KEY.search(body or "")
    if not m:
        return None
    try:
        key = json.loads(m.group(1))
    except ValueError:
        return None
    if not isinstance(key, dict) or set(key) != {"name", "class"}:
        return None
    name, klass = key["name"], key["class"]
    if not isinstance(name, str) or not NAME.fullmatch(name) or klass not in ISSUED:
        return None
    return name, klass


def key_text(name: str, klass: str) -> str:
    return f"<!-- eregion-invariant-night: {json.dumps({'name': name, 'class': klass}, separators=(',', ':'))} -->"


def open_issues(gh, slug: str) -> dict[tuple[str, str], int]:
    """The bot's open issues that carry a key: {(name, class): the lowest number}. A pull request, anyone
    else's issue and a key of the wrong shape are never read."""
    out = gh(["api", "--paginate", f"repos/{slug}/issues?state=open&per_page=100", "--jq",
              ".[] | {number, body, pull_request, user: {login: .user.login}}"])
    found: dict[tuple[str, str], int] = {}
    for it in _stream(out):
        if not isinstance(it, dict) or it.get("pull_request") or (it.get("user") or {}).get("login") != BOT:
            continue
        key, number = parse_key(it.get("body") or ""), it.get("number")
        if key and isinstance(number, int) and (key not in found or number < found[key]):
            found[key] = number
    return found


def neutral(text: str) -> list[str]:
    """What a text must never say, found in it: none, it may be written."""
    out = [what for what, pattern in NOT_SAID if pattern.search(text)]
    if text.count("<!--") != len(KEY.findall(text)):
        out.append("a comment other than its key")
    return out


def title(name: str, klass: str) -> str:
    return f"Invariant night: {name}, {CLASSES[klass]}"


def _replays(reds: list[Red], run_id: int) -> str:
    rows, commands = ["| Where | Hypothesis seed | Sequences |", "|---|---|---|"], []
    for red in reds:
        path, machine, _ = MACHINES.get(red.machine, ("", "a machine not read", ""))
        seed = str(red.seed) if red.seed is not None else "not said"
        examples = str(red.examples) if red.examples is not None else "not said"
        part = f", slice {red.slice}" if red.slice else ""
        rows.append(f"| {machine}, {SYSTEMS.get(red.system, '')}{part} | {seed} | {examples} |")
        if red.seed is not None and path:
            commands.append(f"CI=true EREGION_HYPOTHESIS_SEED={red.seed} GLORFINDEL_INVARIANT_EXAMPLES="
                            f"{red.examples or 10000} python -m pytest {path} -q -s")
    text = "\n".join(rows) + "\n\n"
    if commands:
        text += ("Replay it on a workstation, where only the seed counts (and the night's number of "
                 "sequences):\n```bash\n" + "\n".join(dict.fromkeys(commands)) + "\n```\n")
    else:
        text += "No seed in the log: a workstation cannot replay this night's draw.\n"
    text += ("The nights' database (the sequences that failed, the cache `invariants-db-`) is replayed only by a "
             "dispatch on GitHub (Actions, *Invariants (deep)*, *Run workflow*, with that `seed` and those "
             "`examples`; a seed given replays the first slice of Linux, and macOS): it restores the "
             f"latest one, saved from Linux (this night's: `invariants-db-{run_id}`).\n")
    return text


def _night_line(night: Night) -> str:
    commit = f", commit `{night.sha[:12]}`" if night.sha else ""
    return f"[run {night.run_id}]({night.url}){commit}"


def body(name: str, klass: str, reds: list[Red], night: Night, week: str) -> str:
    what = (f"the property of the invariant **{name}** broken by a sequence" if klass == "counterexample"
            else f"the machine raised **{name}** in a sequence, outside any invariant's property")
    fixes = " or ".join(f"`{MACHINES[m][2]}`" for m in dict.fromkeys(r.machine for r in reds) if m in MACHINES)
    return (f"A night of the invariants (`invariants.yml`, {night.day}) found a {CLASSES[klass]}: {what}.\n\n"
            f"- **Invariant**: {name} (the list of the properties: the docstring of "
            "`tests/unit/test_invariants.py`)\n"
            f"- **Class**: {CLASSES[klass]}. The product's defect, the oracle's or the fake's: to be triaged.\n"
            f"- **Night**: {night.day}, {_night_line(night)}\n\n"
            + _replays(reds, night.run_id) +
            f"\nThe remedy: a fix, then the sequence frozen in {fixes or 'the regressions of its machine'}; close "
            "this issue then. While it is open, a night that sees this again comments it: never one more "
            "issue (NGT1).\n\n" + week + "\n" + key_text(name, klass) + "\n")


def comment(name: str, klass: str, reds: list[Red], night: Night, week: str) -> str:
    return (f"The night of {night.day} sees **{name}** ({CLASSES[klass]}) again: {_night_line(night)}.\n\n"
            + _replays(reds, night.run_id) + "\n" + week)


def plan(night: Night, issues: dict[tuple[str, str], int], week: str) -> list[tuple[str, object, str]]:
    """What to write: ("create", title, body) or ("comment", number, text), one per invariant and class."""
    grouped: dict[tuple[str, str], list[Red]] = defaultdict(list)
    for red in night.reds:
        if red.klass in ISSUED and NAME.fullmatch(red.name):
            grouped[(red.name, red.klass)].append(red)
    out = []
    for (name, klass), reds in sorted(grouped.items()):
        if (name, klass) in issues:
            out.append(("comment", issues[(name, klass)], comment(name, klass, reds, night, week)))
        else:
            out.append(("create", title(name, klass), body(name, klass, reds, night, week)))
    return out


def write(gh, slug: str, actions: list, dry_run: bool) -> tuple[list[str], bool]:
    """Each action written (or printed, with `dry_run`): what was done, and whether a GitHub call failed."""
    done, failed = [], False
    for kind, target, text in actions:
        bad = neutral(f"{target}\n{text}")
        if bad:
            done.append(f"not written ({kind} {target}): it would say {', '.join(bad)}")
            failed = True
            continue
        if dry_run:
            done.append(f"dry run: would {kind} {target}\n{text}")
            continue
        try:
            if kind == "create":
                url = gh(["issue", "create", "--repo", slug, "--title", str(target), "--body-file", "-"], stdin=text)
                done.append(f"opened: {target} {url.strip()}")
            else:
                gh(["issue", "comment", str(target), "--repo", slug, "--body-file", "-"], stdin=text)
                done.append(f"commented: #{target}")
        except RuntimeError as e:
            done.append(f"{kind} {target}: {e}")
            failed = True
    return done, failed


# ── The command ────────────────────────────────────────────────────────────────────────────────────

def _summary(path: str | None, text: str) -> None:
    if not path:
        return
    try:
        with open(path, "a", encoding="utf-8") as out:
            out.write("\n" + text + "\n")
    except OSError:
        pass


def _slug(value: str | None) -> str:
    if not value or not SLUG.fullmatch(value):
        raise SystemExit(f"nightly_invariants: the repository (owner/name, --repo or GH_REPO) is not said: {value!r}")
    return value


def main(argv: list[str] | None = None, gh=_gh, now: datetime | None = None, env=os.environ) -> int:
    ap = argparse.ArgumentParser(prog="nightly_invariants.py", description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("issues", "week"):
        p = sub.add_parser(name)
        p.add_argument("--repo", default=env.get("GH_REPO"))
        p.add_argument("--days", type=int, default=7)
        p.add_argument("--summary", default=None, help="a file the week's count is added to ($GITHUB_STEP_SUMMARY)")
        if name == "issues":
            p.add_argument("--run-id", type=int, required=True)
            p.add_argument("--dry-run", action="store_true", help="read GitHub, write nothing there")
    args = ap.parse_args(argv)
    slug = _slug(args.repo)
    server = env.get("GITHUB_SERVER_URL") or "https://github.com"
    server = server if SERVER.fullmatch(server) else "https://github.com"
    now = now or datetime.now(timezone.utc)
    if args.cmd == "week":
        return _week(gh, slug, now, args, server)
    return _issues(gh, slug, now, args, server)


def _week(gh, slug: str, now: datetime, args, server: str) -> int:
    try:
        nights = week_nights(gh, slug, now, args.days, server)
    except RuntimeError as e:
        print(f"nightly_invariants: the week not read ({e})")
        return 2 if isinstance(e, GitHubError) else 1
    text = week_text(nights, args.days)
    print(text)
    _summary(args.summary, text)
    return 0


def _issues(gh, slug: str, now: datetime, args, server: str) -> int:
    try:
        night = read_night(gh, slug, args.run_id, server)
    except RuntimeError as e:
        print(f"nightly_invariants: the night not read ({e}): nothing written")
        return 2 if isinstance(e, GitHubError) else 1
    code = 2 if night.gh_failed else 1 if night.unread else 0
    try:
        week = week_text(week_nights(gh, slug, now, args.days, server, current=night), args.days)
    except RuntimeError as e:
        week, code = f"The week's reds not read ({e}).\n", max(code, 2 if isinstance(e, GitHubError) else 1)
    try:
        issues = open_issues(gh, slug)
    except (RuntimeError, ValueError) as e:
        print(f"nightly_invariants: the open issues not read ({e}): nothing written, no issue doubled")
        _summary(args.summary, week)
        return 2 if isinstance(e, GitHubError) else 1
    done, failed = write(gh, slug, plan(night, issues, week), args.dry_run)
    reds = ", ".join(f"{r.klass} {r.name} ({_where(r)})".replace("  ", " ") for r in night.reds) or "none"
    print(f"nightly_invariants: run {night.run_id} ({night.day}): reds: {reds}")
    for line in night.unread + done:
        print(f"- {line}")
    print(week)
    _summary(args.summary, week + "".join(f"\n- {line.splitlines()[0]}" for line in done))
    return 2 if failed else code


if __name__ == "__main__":
    sys.exit(main())
