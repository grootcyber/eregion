"""REL1 (#269): a release in two commands — the version's pull request, then the draft.

On a throwaway git repository (tmp_path: a bare `origin`, a clone), with a fake `gh` first on the
PATH that records every call and answers as GitHub's CLI does, and the fake Discord
(tests/unit/fake_discord.py) for #agents. Nothing reaches GitHub nor Discord: no tag, no release,
no remote branch but the throwaway origin's.
"""
import ast
import importlib.util
import itertools
import json
import os
import re
import shutil
import subprocess
import sys
from datetime import date
from pathlib import Path

import pytest

from .fake_discord import FakeDiscord

ROOT = Path(__file__).resolve().parents[2]
AGENTS_TOKEN = "AGENTS-SECRET-rel"

pytestmark = pytest.mark.skipif(shutil.which("git") is None, reason="git is needed")


def _load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod   # agents_discord imports notify_discord; dataclasses look up their module
    spec.loader.exec_module(mod)
    return mod


nd = _load("notify_discord")
ad = _load("agents_discord")
rel = _load("release")

CHANGELOG = """# Changelog

Notable changes to Eregion.

## [Unreleased]

### Added
- **A release in two commands** (REL1).

### Fixed
- Something that was wrong.

## [0.4.3] — 2026-10-28 — "held at the edges"

### Fixed
- An older line.
"""
README = "# Eregion\n\n**Status — v0.4.3.** Glorfindel runs on Azure.\n"
PYPROJECT = '[project]\nname = "eregion"\nversion = "0.4.3"\n\n[tool.ruff]\ntarget-version = "py311"\n'

FAKE_GH = r'''#!/usr/bin/env python3
"""A fake gh: records each call, answers as GitHub's CLI does (drafts listed for members)."""
import json, os, sys
from pathlib import Path
state = Path(os.environ["FAKE_GH_STATE"])
data = json.loads(state.read_text()) if state.exists() else {"releases": [], "calls": []}
args = sys.argv[1:]
call = {"args": args}
if " ".join(args[:2]) == os.environ.get("FAKE_GH_FAIL"):
    print("HTTP 502: Bad Gateway", file=sys.stderr)
    sys.exit(1)
if "--notes-file" in args:
    call["notes"] = Path(args[args.index("--notes-file") + 1]).read_text()
data["calls"].append(call)
out, code = "", 0
if args[:2] == ["release", "list"]:
    out = json.dumps([{"tagName": r["tag"]} for r in data["releases"]])
elif args[:2] == ["release", "create"]:
    out = f"https://github.com/o/r/releases/tag/untagged-{len(data['calls']):04x}c"
    data["releases"].append({"tag": args[2], "draft": "--draft" in args, "notes": call.get("notes", ""),
                             "url": out})
elif args[:2] == ["release", "edit"]:
    # GitHub moves a draft's URL at each edit (measured on the 0.4.4, 29/10): a new untagged-<hash>.
    r = next(r for r in data["releases"] if r["tag"] == args[2])
    r["notes"] = call.get("notes", r["notes"])
    out = r["url"] = f"https://github.com/o/r/releases/tag/untagged-{len(data['calls']):04x}e"
elif args[:2] == ["pr", "create"]:
    out = "https://github.com/o/r/pull/300"
elif args[:2] == ["api", "--method"] and args[2] == "GET" and ("/pulls?head=" in args[3] or "/events" in args[3]):
    # CI6c: a head's pull requests, closed ones too, as GitHub lists them; a pull request's events.
    which = "pulls" if "/pulls?head=" in args[3] else "events"
    if os.environ.get("FAKE_GH_FAIL_" + which.upper()):
        state.write_text(json.dumps(data))
        print("HTTP 403: Resource not accessible by integration", file=sys.stderr)
        sys.exit(1)
    if which == "pulls":
        key = args[3].split("/pulls?head={owner}:", 1)[1].split("&", 1)[0]
    else:
        key = args[3].split("/issues/", 1)[1].split("/", 1)[0]
    listed = data.get(which, {}).get(key, [])
    if which == "pulls" and "&state=all" not in args[3]:   # GitHub's default: the open ones only
        listed = [pr for pr in listed if pr.get("state") == "open"]
    out = data["raw_" + which] if "raw_" + which in data else json.dumps(listed)
elif args[:2] == ["api", "--method"] and args[2] == "GET" and "/actions/runs/" in args[3] and "/jobs?" in args[3]:
    # REL3: a run's jobs, as GitHub lists them. filter=latest, measured on run 42061905987: after
    # « Re-run failed jobs », attempt 2 gives the 21 jobs, no two of one name, those not re-run
    # copied into it under new ids. The fake gives what it is told, other attempts' too.
    if os.environ.get("FAKE_GH_FAIL_JOBS"):
        state.write_text(json.dumps(data))
        print("HTTP 403: Resource not accessible by integration", file=sys.stderr)
        sys.exit(1)
    listed = data.get("jobs", {}).get(args[3].split("/actions/runs/", 1)[1].split("/", 1)[0], [])
    out = data["raw_jobs"] if "raw_jobs" in data else json.dumps({"total_count": len(listed), "jobs": listed})
elif args[:2] == ["api", "--method"] and args[2] == "GET":
    # CI6: the release gate's runs, as GitHub lists a workflow's runs (most recent first).
    runs = data.get("runs", [])
    out = data.get("raw_runs") or json.dumps({"total_count": len(runs), "workflow_runs": runs})
else:
    code = 1
state.write_text(json.dumps(data))
print(out)
sys.exit(code)
'''


def git(cwd, *args, check=True):
    p = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True)
    if check and p.returncode:
        raise AssertionError(p.stderr)
    return p.stdout.strip()


@pytest.fixture
def repo(tmp_path, monkeypatch):
    """A clone of a bare origin, on main at 0.4.3, [Unreleased] filled; the fake gh first on the PATH."""
    for k in list(os.environ):
        if k.startswith(("EREGION_DISCORD_", "GITHUB_", "GIT_", "EREGION_RELEASE_")):
            monkeypatch.delenv(k)
    home = tmp_path / "home"
    home.mkdir()
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    (bin_dir / "gh").write_text(FAKE_GH.replace("#!/usr/bin/env python3", f"#!{sys.executable}", 1))
    (bin_dir / "gh").chmod(0o755)
    env = {"HOME": str(home), "XDG_CONFIG_HOME": str(home / ".config"), "GIT_CONFIG_NOSYSTEM": "1",
           "GIT_AUTHOR_NAME": "test", "GIT_AUTHOR_EMAIL": "test@example.org",
           "GIT_COMMITTER_NAME": "test", "GIT_COMMITTER_EMAIL": "test@example.org",
           "FAKE_GH_STATE": str(tmp_path / "gh.json"), "XDG_STATE_HOME": str(tmp_path / "state"),
           "EREGION_DISCORD_ENV": str(tmp_path / "absent.env"),   # never the operator's file
           "PATH": f"{bin_dir}{os.pathsep}{os.environ.get('PATH', '/usr/bin:/bin')}"}
    for k, v in env.items():
        monkeypatch.setenv(k, v)
    origin, work = tmp_path / "origin.git", tmp_path / "work"
    git(tmp_path, "init", "-q", "--bare", "-b", "main", str(origin))
    git(tmp_path, "init", "-q", "-b", "main", str(work))
    (work / "CHANGELOG.md").write_text(CHANGELOG, encoding="utf-8")
    (work / "README.md").write_text(README, encoding="utf-8")
    (work / "pyproject.toml").write_text(PYPROJECT, encoding="utf-8")
    git(work, "add", ".")
    git(work, "commit", "-qm", "init")
    git(work, "remote", "add", "origin", str(origin))
    git(work, "push", "-q", "-u", "origin", "main")
    monkeypatch.chdir(work)
    return work


def refused(out: str, said: str) -> bool:
    """One of the « ✗ » lines says it."""
    return any(said in line for line in out.splitlines() if line.startswith("  ✗ "))


def gh_calls(tmp_path):
    path = tmp_path / "gh.json"
    return json.loads(path.read_text())["calls"] if path.exists() else []


def gh_releases(tmp_path):
    path = tmp_path / "gh.json"
    return json.loads(path.read_text())["releases"] if path.exists() else []


def files(work):
    return {n: (work / n).read_text(encoding="utf-8") for n in ("CHANGELOG.md", "README.md", "pyproject.toml")}


def _workflow_jobs() -> list[str]:
    """The names of release-gate.yml's jobs, each matrix's expanded, as GitHub names them: the jobs
    the fake GitHub gives, read from the workflow itself (REL3)."""
    import yaml
    doc = yaml.safe_load((ROOT / ".github" / "workflows" / "release-gate.yml").read_text(encoding="utf-8"))
    names = []
    for job in doc["jobs"].values():
        matrix = (job.get("strategy") or {}).get("matrix") or {}
        if not matrix:
            names.append(job["name"])
            continue
        ((key, values),) = matrix.items()
        names += [re.sub(r"\$\{\{\s*matrix\." + key + r"\s*\}\}", str(v), job["name"]) for v in values]
    return names


WORKFLOW_JOBS = _workflow_jobs()
MACOS_JOB = rel.INFORMATIVE["macos"]
SHARD_JOB = "mutants (shard 3/10)"
_JOB_IDS = itertools.count(5000)


def job(name, conclusion="success", *, status="completed", attempt=1, job_id=None):
    """A job of a run, as GET …/actions/runs/{id}/jobs gives it."""
    return {"id": job_id or next(_JOB_IDS), "name": name, "status": status,
            "conclusion": conclusion if status == "completed" else None, "run_attempt": attempt}


def jobs_of(total="success", *, status="completed", **conclusions):
    """Every job of the workflow green but those given by name ({name: conclusion, or None: absent}),
    its total « release gate » `total` (None: absent)."""
    out = []
    for name in WORKFLOW_JOBS:
        c = total if name == rel.GATE_JOB else conclusions.get(name, "success")
        if c is not None:
            out.append(job(name, c, status=status if name == rel.GATE_JOB else "completed"))
    return out


def gate_run(work, ref="origin/main", *, conclusion="success", status="completed", event="pull_request",
             branch="chore/release-0.4.4", head_repo="o/r", run_id=41, created="2026-11-04T10:00:00Z",
             started=None, base="main", jobs=None, run_conclusion=None):
    """A run of release-gate.yml, as GitHub lists it, on `ref`'s commit and tree (CI6): a pull
    request's names its pull request, its base `base`; `started` is its last attempt's start. Its
    jobs (REL3): `jobs`, or every job of the workflow green and its total `conclusion`; the run's
    own conclusion `run_conclusion`, else `conclusion` — release-draft never reads it."""
    sha = git(work, "rev-parse", f"{ref}^{{commit}}")
    prs = ([{"number": 300, "head": {"ref": branch, "sha": sha}, "base": {"ref": base}}]
           if event == "pull_request" and base is not None else [])
    return {"id": run_id, "event": event, "status": status,
            "conclusion": (run_conclusion or conclusion) if status == "completed" else None,
            "head_sha": sha, "head_branch": branch, "created_at": created,
            "run_started_at": started or created, "pull_requests": prs, "run_attempt": 1,
            "html_url": f"https://github.com/o/r/actions/runs/{run_id}",
            "head_commit": {"id": sha, "tree_id": git(work, "rev-parse", f"{ref}^{{tree}}")},
            "repository": {"full_name": "o/r"}, "head_repository": {"full_name": head_repo},
            "_jobs": jobs if jobs is not None else jobs_of(conclusion, status=status)}


def set_gate(*runs, merged=True, pulls=None, events=None):
    """What the fake gh answers for the gate's runs; and, for each head a pull request's run is on,
    its pull requests, closed ones too (CI6c) — `pulls` if given ({branch: [pr, …]}); and each pull
    request's events, `events` if given ({"300": [event, …]}), none otherwise. Merged, as
    release-draft always reads them: GitHub empties a run's `pull_requests` once its pull request is
    merged (measured on the 0.5.5, 05/11: run 41997986094); the head's pulls keep it."""
    state = Path(os.environ["FAKE_GH_STATE"])
    data = json.loads(state.read_text()) if state.exists() else {"releases": [], "calls": []}
    runs = [dict(r) for r in runs]
    data["jobs"] = {str(r["id"]): r.pop("_jobs", []) for r in runs}
    found: dict = {}
    for r in runs:
        for pr in r["pull_requests"]:
            listed = found.setdefault(pr["head"]["ref"], [])
            if all(x["number"] != pr["number"] for x in listed):
                listed.append(pull(pr["head"]["ref"], pr["base"]["ref"], sha=r["head_sha"], number=pr["number"],
                                   head_repo=r["head_repository"]["full_name"], merged=merged))
        if merged:
            r["pull_requests"] = []
    data["runs"], data["pulls"] = runs, found if pulls is None else pulls
    data["events"] = events or {}
    state.write_text(json.dumps(data))


def pull(head, base="main", *, sha="0" * 40, number=300, head_repo="o/r", base_repo="o/r", merged=True):
    """A pull request as GET repos/{owner}/{repo}/pulls?head=…&state=all gives it (the 0.5.5's, #537:
    closed, merged_at, base main of grootcyber/eregion, head chore/release-0.5.5 of the same; #385,
    closed, merged_at null)."""
    return {"number": number, "state": "closed" if merged else "open",
            "merged_at": "2026-11-04T12:00:00Z" if merged else None,
            "head": {"ref": head, "sha": sha, "repo": {"full_name": head_repo} if head_repo else None},
            "base": {"ref": base, "repo": {"full_name": base_repo}}}


def merge_release(work, version="0.4.4", gate=True):
    """The release pull request merged: origin/main fast-forwarded to its branch — the gate
    green on it, unless told otherwise."""
    git(work, "push", "-q", "origin", f"chore/release-{version}:main")
    git(work, "fetch", "-q", "origin")
    if gate:
        set_gate(gate_run(work, branch=f"chore/release-{version}"))


def prepared(work, capsys, version="0.4.4", title="x"):
    assert rel.main(["prepare", version, "--title", title]) == 0, capsys.readouterr().out
    merge_release(work, version)


# ── make release: the version's pull request ────────────────────────────────────────

def test_release_cuts_the_changelog_bumps_the_version_and_opens_the_pull_request(repo, tmp_path, capsys):
    before = files(repo)
    days = {date.today().isoformat()}
    assert rel.main(["prepare", "0.4.4", "--title", "nothing lost"]) == 0, capsys.readouterr().out
    # FLK9 (#1552): the day the release reads lies between these two, midnight passed during the run or not.
    days.add(date.today().isoformat())
    after = files(repo)
    (today,) = [d for d in sorted(days) if f"## [0.4.4] — {d} — " in after["CHANGELOG.md"]]
    assert after["CHANGELOG.md"] == before["CHANGELOG.md"].replace(
        "## [Unreleased]\n\n", f'## [Unreleased]\n\n## [0.4.4] — {today} — "nothing lost"\n\n', 1)
    assert 'version = "0.4.4"' in after["pyproject.toml"] and 'target-version = "py311"' in after["pyproject.toml"]
    assert "**Status — v0.4.4.** Glorfindel runs on Azure." in after["README.md"]
    assert rel.unreleased(after["CHANGELOG.md"]).strip() == ""      # an empty [Unreleased] above
    branch = "chore/release-0.4.4"
    assert git(repo, "branch", "--show-current") == branch
    subject = "chore(release): 0.4.4 — CHANGELOG [0.4.4] « nothing lost », version du paquet"
    assert git(repo, "log", "-1", "--format=%s") == subject
    assert set(git(repo, "show", "--name-only", "--format=", "HEAD").split()) == {
        "CHANGELOG.md", "README.md", "pyproject.toml"}
    assert git(repo, "ls-remote", "--heads", "origin", branch)            # pushed (to the throwaway origin)
    assert git(repo, "rev-parse", "origin/main") == git(repo, "rev-parse", "HEAD~1")   # main untouched
    (pr,) = [c["args"] for c in gh_calls(tmp_path) if c["args"][:2] == ["pr", "create"]]
    assert pr[pr.index("--base") + 1] == "main" and pr[pr.index("--head") + 1] == branch
    assert pr[pr.index("--title") + 1] == subject
    assert "make release-draft VERSION=0.4.4" in pr[pr.index("--body") + 1]
    assert not [c for c in gh_calls(tmp_path) if c["args"][0] == "release"]   # no release yet


def test_the_version_s_pull_request_says_the_gate_runs_on_it_and_must_be_green(repo, tmp_path, capsys):
    """CI6: the body of the PR and the command's output both say it — its time, before the merge."""
    assert rel.main(["prepare", "0.4.4", "--title", "x"]) == 0
    out = capsys.readouterr().out
    (pr,) = [c["args"] for c in gh_calls(tmp_path) if c["args"][:2] == ["pr", "create"]]
    body = pr[pr.index("--body") + 1]
    # The body stays in French (the pull requests' convention, ENG1o); the terminal says it in English.
    assert "La porte de release (release-gate.yml" in body, body
    assert "tourne sur cette PR, 30 à 60 minutes : elle doit être verte avant la fusion." in body, body
    assert "The release gate (release-gate.yml" in out, out
    assert "runs on this pull request, 30 to 60 minutes: it must be green before the merge." in out, out
    assert body.index("porte de release") < body.index("make release-draft")
    assert out.index("release gate") < out.index("make release-draft VERSION=0.4.4")
    assert rel.main(["prepare", "0.4.5", "--title", "x", "--dry-run"]) == 1    # 0.4.5's branch: refused
    assert "it must be green before the merge" in capsys.readouterr().out    # said in a dry run too


def test_the_readme_test_holds_on_what_release_wrote(repo, capsys):
    """tests/unit/test_readme.py reads the README's status against pyproject.toml: they move together."""
    assert rel.main(["prepare", "0.5.0", "--title", "x"]) == 0, capsys.readouterr().out
    text = files(repo)
    (status,) = re.findall(r"\*\*Status — v(\d+\.\d+\.\d+)\.\*\*", text["README.md"])
    assert status == rel.version_of(text["pyproject.toml"]) == "0.5.0"


# ── SEC-D (#636, P-03): SECURITY.md's supported line follows a minor release ─────────

SECURITY = ("# Security policy\n\n| Version | Supported |\n|---|---|\n| latest 0.4.x | yes |\n"
            "| older 0.4.x, 0.3.x and before | no — upgrade |\n\nThe rest.\n")


def _with_security(work):
    (work / "SECURITY.md").write_text(SECURITY, encoding="utf-8")
    git(work, "add", "SECURITY.md")
    git(work, "commit", "-qm", "security")
    git(work, "push", "-q", "origin", "main")


def test_a_minor_release_moves_security_md_to_its_line_in_the_same_commit(repo, capsys):
    _with_security(repo)
    assert rel.main(["prepare", "0.5.0", "--title", "x"]) == 0, capsys.readouterr().out
    out = capsys.readouterr().out
    text = (repo / "SECURITY.md").read_text(encoding="utf-8")
    assert text == SECURITY.replace("| latest 0.4.x | yes |", "| latest 0.5.x | yes |").replace(
        "| older 0.4.x, 0.3.x and before |", "| older 0.5.x, 0.4.x and before |")
    assert "SECURITY.md" in git(repo, "show", "--name-only", "--format=", "HEAD").split()   # committed
    assert git(repo, "status", "--porcelain") == ""
    assert "SECURITY.md: the supported line becomes 0.5.x" in out


def test_a_patch_release_leaves_security_md_as_it_is(repo, capsys):
    _with_security(repo)
    assert rel.main(["prepare", "0.4.4", "--title", "x"]) == 0, capsys.readouterr().out
    assert (repo / "SECURITY.md").read_text(encoding="utf-8") == SECURITY
    assert "SECURITY.md" not in git(repo, "show", "--name-only", "--format=", "HEAD").split()
    assert "SECURITY.md: the supported line stays 0.4.x" in capsys.readouterr().out


def test_a_dry_run_shows_security_md_s_diff_and_writes_nothing(repo, capsys):
    _with_security(repo)
    assert rel.main(["prepare", "0.5.0", "--title", "x", "--dry-run"]) == 0
    out = capsys.readouterr().out
    assert "+| latest 0.5.x | yes |" in out and "-| latest 0.4.x | yes |" in out
    assert (repo / "SECURITY.md").read_text(encoding="utf-8") == SECURITY


def test_security_md_without_one_supported_line_is_left_and_said(repo, capsys):
    """Two « yes » lines, or none: nothing is guessed — the Orchestre holds it by hand."""
    assert rel.security_follows(SECURITY.replace("older 0.4.x, 0.3.x and before | no — upgrade",
                                                 "latest 0.3.x | yes"), "0.5.0").count("0.5") == 0
    assert rel.main(["prepare", "0.5.0", "--title", "x", "--dry-run"]) == 0   # no SECURITY.md at all
    assert "not exactly one “| latest X.Y.x | yes |” line" in capsys.readouterr().out


# ── MAN1 (#664): the public manual's bricks on main delivered by the version ────────────

MANUAL = (ROOT / "docs" / "manuel" / "modules.yaml").read_text(encoding="utf-8")
MANUAL_FILES = ("docs/manuel/modules.yaml", "docs/manuel/modules.json")

# The tree's manual plus a brick of its own on main, as it is and as a release leaves it (every
# brick livree): what the release delivers never hangs on what the tree still holds (REL4, #694).
ON_MAIN = """
  - id: t-sur-main
    composant: socle
    poste: s-documenter
    nom: "A brick on main, held by the release's tests"
    etat: main
    release: "0.6"
"""
MANUALS = {name: text.rstrip("\n") + "\n" + ON_MAIN for name, text in (
    ("as-is", MANUAL),
    ("released", _load("manuel").deliver(MANUAL, "0.5.9", "2026-11-10")[0]),
    ("0.6-cut", _load("manuel").deliver(MANUAL, "0.6.0", "2026-11-16")[0]))}   # the step 0.6 published
on_manuals = pytest.mark.parametrize("manual", MANUALS.values(), ids=MANUALS.keys())


def _with_manual(work, text):
    mn = _load("manuel")
    (work / "docs" / "manuel").mkdir(parents=True, exist_ok=True)
    (work / "docs" / "manuel" / "modules.yaml").write_text(text, encoding="utf-8")
    (work / "docs" / "manuel" / "modules.json").write_text(mn.to_json(mn.load(MANUAL)), encoding="utf-8")
    git(work, "add", "docs")
    git(work, "commit", "-qm", "manual")
    git(work, "push", "-q", "origin", "main")
    return mn


@on_manuals
def test_a_release_delivers_the_manual_s_bricks_on_main_in_the_same_commit(repo, capsys, manual):
    mn = _with_manual(repo, manual)
    on_main = [b["id"] for b in mn.load(manual)["briques"] if b["etat"] == "main"]
    assert "t-sur-main" in on_main
    assert rel.main(["prepare", "0.6.0", "--title", "x"]) == 0, capsys.readouterr().out
    out = capsys.readouterr().out
    after = mn.load((repo / MANUAL_FILES[0]).read_text(encoding="utf-8"))
    delivered = {b["id"]: b for b in after["briques"] if b["id"] in on_main}
    assert all((b["etat"], b["version"], b["release"]) == ("livree", "0.6.0", "0.6") for b in delivered.values())
    assert not [b for b in after["briques"] if b["etat"] == "main"]
    assert (repo / MANUAL_FILES[1]).read_text(encoding="utf-8") == mn.to_json(after)   # the JSON follows
    assert {s["version"]: s["etat"] for s in after["releases"]}["0.6"] == "publiee"
    assert set(MANUAL_FILES) <= set(git(repo, "show", "--name-only", "--format=", "HEAD").split())
    assert git(repo, "status", "--porcelain") == ""
    assert f"{len(on_main)} brick(s) on main become delivered in 0.6.0" in out
    assert "les briques sur main passent livrées" in git(repo, "log", "-1", "--format=%b")


@on_manuals
def test_a_dry_run_shows_the_manual_s_diff_and_writes_nothing(repo, tmp_path, capsys, manual):
    _with_manual(repo, manual)
    assert rel.main(["prepare", "0.6.0", "--title", "x", "--dry-run"]) == 0
    out = capsys.readouterr().out
    assert '+    etat: livree' in out and '+    version: "0.6.0"' in out
    assert "docs/manuel/modules.yaml docs/manuel/modules.json" in out   # staged in the version's commit
    assert (repo / MANUAL_FILES[0]).read_text(encoding="utf-8") == manual and gh_calls(tmp_path) == []


@on_manuals
def test_a_manual_the_release_cannot_read_is_refused_and_nothing_is_written(repo, tmp_path, capsys, manual):
    unreadable = manual.replace('    etat: main\n', "    etat: 'main'\n", 1)
    assert unreadable != manual
    _with_manual(repo, unreadable)
    before = files(repo)
    assert rel.main(["prepare", "0.6.0", "--title", "x"]) == 1
    assert refused(capsys.readouterr().out, "the public manual cannot be read (docs/manuel/modules.yaml)")
    assert files(repo) == before and git(repo, "branch", "--show-current") == "main" and gh_calls(tmp_path) == []


def test_without_a_manual_the_release_says_so_and_goes_on(repo, capsys):
    assert rel.main(["prepare", "0.4.4", "--title", "x"]) == 0
    assert "docs/manuel/modules.yaml: no public manual, nothing to deliver" in capsys.readouterr().out
    assert not (repo / "docs").exists()


# ── RM1 (#406): the version's line in ROADMAP.md's « Les prochaines releases » ───────

ROADMAP_MD = """# Roadmap

### Les jalons

| Version | Titre | Contenu | État |
|---|---|---|---|
| 0.4.4 | ailleurs | une autre table, sous un autre titre | en préparation |

### Les prochaines releases

Tenue par l'Orchestre.

| Version | Titre | Contenu | État |
|---|---|---|---|
| 0.4.40 | plus tard | pas celle-ci | en préparation |
| `0.4.4` | nothing lost | REL1, RM1 | en préparation (fin de semaine) |
| 0.5.0 | la suite | OV1 | en préparation |

### Les lots

| Version | Titre | Contenu | État |
|---|---|---|---|
| 0.4.5 | encore ailleurs | sous le titre suivant | en préparation |
"""
DRAFTED = "| `0.4.4` | nothing lost | REL1, RM1 | brouillon |"


def _with_roadmap(work, text=ROADMAP_MD):
    (work / "ROADMAP.md").write_text(text, encoding="utf-8")
    git(work, "add", "ROADMAP.md")
    git(work, "commit", "-qm", "roadmap")
    git(work, "push", "-q", "origin", "main")


def test_release_sets_its_versions_line_to_draft_in_the_roadmap(repo, capsys):
    """#roadmap reads that table (scripts/roadmap_discord.py): the version's PR changes its line, only it."""
    _with_roadmap(repo)
    assert rel.main(["prepare", "0.4.4", "--title", "nothing lost"]) == 0
    out = capsys.readouterr().out
    after = (repo / "ROADMAP.md").read_text(encoding="utf-8")
    assert after == ROADMAP_MD.replace("| `0.4.4` | nothing lost | REL1, RM1 | en préparation (fin de semaine) |",
                                       DRAFTED)
    assert set(git(repo, "show", "--name-only", "--format=", "HEAD").split()) == {
        "CHANGELOG.md", "README.md", "pyproject.toml", "ROADMAP.md"}
    assert git(repo, "status", "--porcelain") == ""
    assert "« brouillon » (« Les prochaines releases »)" in git(repo, "log", "-1", "--format=%b")
    assert "ROADMAP.md: the line 0.4.4 of the next releases becomes “brouillon”" in out
    rd = _load("roadmap_discord")
    assert [r[3] for r in rd.releases(after)] == ["en préparation", "brouillon", "en préparation"]


def test_release_dry_run_shows_the_roadmaps_line_and_writes_nothing(repo, tmp_path, capsys):
    _with_roadmap(repo)
    assert rel.main(["prepare", "0.4.4", "--title", "x", "--dry-run"]) == 0
    out = capsys.readouterr().out
    assert f"+{DRAFTED}" in out and "git add pyproject.toml CHANGELOG.md README.md ROADMAP.md" in out
    assert (repo / "ROADMAP.md").read_text(encoding="utf-8") == ROADMAP_MD and gh_calls(tmp_path) == []


def test_without_its_line_the_roadmap_is_left_to_the_orchestre(repo, capsys):
    _with_roadmap(repo)
    assert rel.main(["prepare", "0.4.5", "--title", "x"]) == 0
    assert (repo / "ROADMAP.md").read_text(encoding="utf-8") == ROADMAP_MD
    assert set(git(repo, "show", "--name-only", "--format=", "HEAD").split()) == {
        "CHANGELOG.md", "README.md", "pyproject.toml"}
    assert "no line 0.4.5 under “Les prochaines releases” (or a table #roadmap does not read) — " \
           "the Orchestra keeps it by hand" in capsys.readouterr().out


def test_a_table_roadmap_would_not_read_is_never_changed(repo, capsys):
    """The review of RM1: a header renamed is « introuvable » on #roadmap; make release leaves it."""
    renamed = ROADMAP_MD.replace("| Version | Titre | Contenu | État |\n|---|---|---|---|\n| 0.4.40",
                                 "| Version | Titre | Contenu | Statut |\n|---|---|---|---|\n| 0.4.40")
    assert renamed != ROADMAP_MD
    _with_roadmap(repo, renamed)
    assert rel.main(["prepare", "0.4.4", "--title", "x"]) == 0
    assert (repo / "ROADMAP.md").read_text(encoding="utf-8") == renamed
    assert "or a table #roadmap does not read" in capsys.readouterr().out


def test_a_prose_line_starting_with_a_hash_does_not_end_the_section(repo, capsys):
    _with_roadmap(repo, ROADMAP_MD.replace("Tenue par l'Orchestre.", "Le tableau,\n#roadmap le montre."))
    assert rel.main(["prepare", "0.4.4", "--title", "x"]) == 0
    assert DRAFTED in (repo / "ROADMAP.md").read_text(encoding="utf-8")


def test_a_refused_dry_run_still_says_the_roadmaps_line(repo, capsys):
    """Refused (a tree not clean): no edits, but the line is there, and said so."""
    _with_roadmap(repo)
    (repo / "stray.txt").write_text("x")
    assert rel.main(["prepare", "0.4.4", "--title", "x", "--dry-run"]) == 1
    out = capsys.readouterr().out
    assert "ROADMAP.md: the line 0.4.4 of the next releases becomes “brouillon”" in out
    assert "no line" not in out


def test_release_dry_run_shows_the_cut_and_writes_nothing(repo, tmp_path, capsys):
    before, head = files(repo), git(repo, "rev-parse", "HEAD")
    assert rel.main(["prepare", "0.4.4", "--title", "x", "--dry-run", "--date", "2026-10-29"]) == 0
    out = capsys.readouterr().out
    assert '+## [0.4.4] — 2026-10-29 — "x"' in out and " ## [Unreleased]" in out
    assert '-version = "0.4.3"' in out and '+version = "0.4.4"' in out
    assert "+**Status — v0.4.4.** Glorfindel runs on Azure." in out
    assert "[0.4.4] gets 4 lines: Added, Fixed" in out
    assert "git push -u origin chore/release-0.4.4" in out and "gh pr create" in out
    assert files(repo) == before and git(repo, "rev-parse", "HEAD") == head
    assert git(repo, "branch", "--list", "chore/*") == "" and git(repo, "status", "--porcelain") == ""
    assert not git(repo, "ls-remote", "--heads", "origin", "chore/release-0.4.4")
    assert gh_calls(tmp_path) == []


def test_release_dry_run_says_what_it_would_refuse(repo, capsys):
    (repo / "stray.txt").write_text("x")
    assert rel.main(["prepare", "0.4.4", "--title", "x", "--dry-run"]) == 1
    out = capsys.readouterr().out
    assert "✗ the tree is not clean" in out and "+## [0.4.4]" in out and "Refused as it stands" in out


def _dirty(work):
    (work / "README.md").write_text(README + "edited\n", encoding="utf-8")


def _untracked(work):
    (work / "notes.txt").write_text("x\n", encoding="utf-8")


def _ahead(work):
    (work / "other.txt").write_text("x\n", encoding="utf-8")
    git(work, "add", "other.txt")
    git(work, "commit", "-qm", "local, not pushed")


def _behind(work):
    """origin/main moved on since this clone: HEAD is not origin/main once fetched."""
    other = work.parent / "other"
    git(work.parent, "clone", "-q", str(work.parent / "origin.git"), str(other))
    (other / "new.txt").write_text("x\n", encoding="utf-8")
    git(other, "add", "new.txt")
    git(other, "commit", "-qm", "someone else's")
    git(other, "push", "-q", "origin", "main")


def _empty_unreleased(work):
    text = CHANGELOG.split("## [Unreleased]\n")[0] + "## [Unreleased]\n\n## [0.4.3]" + CHANGELOG.split("## [0.4.3]")[1]
    (work / "CHANGELOG.md").write_text(text, encoding="utf-8")
    git(work, "commit", "-qam", "empty")
    git(work, "push", "-q", "origin", "main")


def _headings_only(work):
    text = (CHANGELOG.split("## [Unreleased]\n")[0] + "## [Unreleased]\n\n### Added\n\n### Fixed\n\n## [0.4.3]"
            + CHANGELOG.split("## [0.4.3]")[1])
    (work / "CHANGELOG.md").write_text(text, encoding="utf-8")
    git(work, "commit", "-qam", "headings only")
    git(work, "push", "-q", "origin", "main")


def _remote_branch(work):
    git(work, "push", "-q", "origin", "main:refs/heads/chore/release-0.4.4")


def _local_branch(work):
    git(work, "branch", "chore/release-0.4.4")


def _remote_tag(work):
    git(work, "tag", "v0.4.4")
    git(work, "push", "-q", "origin", "v0.4.4")
    git(work, "tag", "-d", "v0.4.4")


def _local_tag(work):
    git(work, "tag", "v0.4.4")


@pytest.mark.parametrize("setup, version, said", [
    (_dirty, "0.4.4", "the tree is not clean"),
    (_untracked, "0.4.4", "the tree is not clean"),
    (_ahead, "0.4.4", "is not an up-to-date origin/main"),
    (_behind, "0.4.4", "is not an up-to-date origin/main"),
    (None, "0.4.3", "is not greater than the current version (0.4.3)"),
    (None, "0.4.2", "is not greater"),
    (None, "0.3.9", "is not greater"),
    (None, "0.4", "is not X.Y.Z"),
    (None, "v0.4.4", "is not X.Y.Z"),
    (None, "0.04.4", "is not X.Y.Z"),
    (_empty_unreleased, "0.4.4", "[Unreleased] is empty"),
    (_headings_only, "0.4.4", "[Unreleased] is empty in the CHANGELOG (or holds only headings)"),
    (_remote_branch, "0.4.4", "the branch chore/release-0.4.4 already exists"),
    (_local_branch, "0.4.4", "the branch chore/release-0.4.4 already exists"),
    (_remote_tag, "0.4.4", "the tag v0.4.4 already exists"),
    (_local_tag, "0.4.4", "the tag v0.4.4 already exists"),
], ids=lambda x: getattr(x, "__name__", str(x))[:40])
def test_release_refuses_and_writes_nothing(repo, tmp_path, capsys, setup, version, said):
    if setup:
        setup(repo)
    before, head = files(repo), git(repo, "rev-parse", "HEAD")
    branches = git(repo, "branch", "--list")
    assert rel.main(["prepare", version, "--title", "x"]) == 1
    out = capsys.readouterr().out
    assert refused(out, said) and "nothing was written" in out
    assert files(repo) == before and git(repo, "rev-parse", "HEAD") == head
    assert git(repo, "branch", "--list") == branches
    assert [c for c in gh_calls(tmp_path) if c["args"][:2] == ["pr", "create"]] == []


@pytest.mark.parametrize("title", ["", "   ", 'a "quoted" title', "two\nlines"])
def test_release_refuses_a_title_the_changelog_cannot_hold(repo, capsys, title):
    assert rel.main(["prepare", "0.4.4", "--title", title]) == 1
    assert "✗ TITLE" in capsys.readouterr().out


def test_release_reads_its_arguments_from_make_s_environment(repo, monkeypatch, capsys):
    """The Makefile passes VERSION and TITLE by the environment, never on the command line."""
    monkeypatch.setenv("EREGION_RELEASE_VERSION", "0.4.4")
    monkeypatch.setenv("EREGION_RELEASE_TITLE", "from make")
    assert rel.main(["prepare", "--dry-run", "--date", "2026-10-29"]) == 0
    assert '+## [0.4.4] — 2026-10-29 — "from make"' in capsys.readouterr().out


# ── make release-draft: the draft ───────────────────────────────────────────────────

def test_release_draft_creates_a_draft_on_main_s_full_sha_with_the_changelog_s_section(repo, tmp_path, capsys):
    prepared(repo, capsys, title="two commands")
    capsys.readouterr()
    sha = git(repo, "rev-parse", "origin/main")
    git(repo, "switch", "-q", "--detach", "HEAD~1")                       # wherever HEAD is: main's sha
    assert rel.main(["release-draft", "0.4.4"]) == 0, capsys.readouterr().out
    (create,) = [c for c in gh_calls(tmp_path) if c["args"][:2] == ["release", "create"]]
    args = create["args"]
    assert args[2] == "v0.4.4" and "--draft" in args
    assert args[args.index("--target") + 1] == sha and len(sha) == 40
    assert args[args.index("--title") + 1] == "v0.4.4 — two commands"
    assert create["notes"] == ("### Added\n- **A release in two commands** (REL1).\n\n"
                               "### Fixed\n- Something that was wrong.\n")
    assert [{k: v for k, v in r.items() if k != "url"} for r in gh_releases(tmp_path)] == [
        {"tag": "v0.4.4", "draft": True, "notes": create["notes"]}]
    assert not git(repo, "ls-remote", "--tags", "origin")                 # no tag: a draft has none
    assert [c for c in gh_calls(tmp_path) if c["args"][:2] == ["release", "edit"]] == []   # no Discord


def test_release_draft_takes_the_notes_given(repo, tmp_path, capsys):
    prepared(repo, capsys)
    notes = tmp_path / "notes.md"
    notes.write_text("**0.4.4 — x.** The lead paragraph.\n\n### Added\n- one\n", encoding="utf-8")
    assert rel.main(["release-draft", "0.4.4", "--notes", str(notes)]) == 0
    (create,) = [c for c in gh_calls(tmp_path) if c["args"][:2] == ["release", "create"]]
    assert create["notes"] == "**0.4.4 — x.** The lead paragraph.\n\n### Added\n- one\n"


def test_release_draft_dry_run_creates_nothing(repo, tmp_path, capsys):
    prepared(repo, capsys)
    capsys.readouterr()
    assert rel.main(["release-draft", "0.4.4", "--dry-run"]) == 0
    out = capsys.readouterr().out
    assert "gh release create v0.4.4 --draft --target" in out and "### Added" in out
    assert [c for c in gh_calls(tmp_path) if c["args"][0] == "release" and c["args"][1] != "list"] == []


def _locks(work, *modules):
    """A provider lock written in each module (`.terraform.lock.hcl`), a module's other file beside it,
    committed and pushed to main."""
    for module in modules:
        (work / module).mkdir(parents=True, exist_ok=True)
        (work / module / ".terraform.lock.hcl").write_text(f"# {module}: providers\n", encoding="utf-8")
        (work / module / "main.tf").write_text(f"# {module}\n", encoding="utf-8")
    git(work, "add", ".")
    git(work, "commit", "-qm", "locks")
    git(work, "push", "-q", "origin", "main")


def test_a_provider_lock_changed_since_the_tag_before_ends_the_draft_s_notes_with_its_gesture(repo, tmp_path,
                                                                                              capsys):
    """OI4 (#586): a .terraform.lock.hcl changed since the tag before — each station that runs the module
    must `make <x>-init` first, or terraform output (every address the Makefile reads) refuses. Found by
    Git in the draft, never written by hand; a module without its target: its terraform init."""
    git(repo, "tag", "v0.4.3")
    git(repo, "push", "-q", "origin", "v0.4.3")
    _locks(repo, "infra/orodruin", "infra/elsewhere")
    prepared(repo, capsys)
    capsys.readouterr()
    assert rel.main(["release-draft", "0.4.4"]) == 0
    out = capsys.readouterr().out
    assert "· Terraform providers: lock changed in infra/elsewhere, infra/orodruin" in out
    (create,) = [c for c in gh_calls(tmp_path) if c["args"][:2] == ["release", "create"]]
    text, section = create["notes"].split("\n\n### Terraform providers\n\n")
    assert text.startswith("### Added\n") and "since v0.4.3" in section
    assert "- `infra/elsewhere`: `terraform -chdir=infra/elsewhere init`\n" in section
    assert "- `infra/orodruin`: `make orodruin-init`\n" in section
    assert "main.tf" not in section


def test_a_lock_unchanged_since_the_tag_before_or_no_tag_before_says_nothing(repo, tmp_path, capsys):
    _locks(repo, "infra/orodruin")
    git(repo, "tag", "v0.4.3")
    git(repo, "push", "-q", "origin", "v0.4.3")
    (repo / "infra/orodruin/main.tf").write_text("# changed\n", encoding="utf-8")
    git(repo, "commit", "-qam", "module")
    git(repo, "push", "-q", "origin", "main")
    prepared(repo, capsys)
    capsys.readouterr()
    assert rel.main(["release-draft", "0.4.4", "--dry-run"]) == 0
    assert "Terraform providers" not in capsys.readouterr().out
    assert rel.locks_changed(repo, "", "origin/main") == []          # the first release: none to update


def test_each_lock_of_the_repository_names_a_target_of_the_makefile():
    """The modules whose lock is committed each have their init target in LOCK_INIT, and the Makefile has
    it: the gesture said in the notes is one that runs."""
    locks = subprocess.run(["git", "ls-files", "*.terraform.lock.hcl"], cwd=ROOT, capture_output=True,
                           text=True, check=True).stdout.split()
    modules = {path.rsplit("/", 1)[0] for path in locks}
    assert modules and modules == set(rel.LOCK_INIT), modules
    makefile = (ROOT / "Makefile").read_text(encoding="utf-8")
    for target in rel.LOCK_INIT.values():
        assert re.search(rf"(?m)^{target}:", makefile), target


def _no_release_merged(work):
    """The pull request not merged yet: origin/main still at 0.4.3."""
    git(work, "push", "-q", "origin", "--delete", "chore/release-0.4.4")
    git(work, "fetch", "-q", "--prune", "origin")
    git(work, "reset", "-q", "--hard", "origin/main")


def _draft_exists(work):
    state = Path(os.environ["FAKE_GH_STATE"])
    data = json.loads(state.read_text())
    data["releases"] = [{"tag": "v0.4.4", "draft": True, "notes": ""}]
    state.write_text(json.dumps(data))


def _notes_unreadable(work):
    return ["--notes", str(work.parent / "absent.md")]


def _notes_headings_only(work):
    (work.parent / "headings.md").write_text("### Added\n\n### Fixed\n", encoding="utf-8")
    return ["--notes", str(work.parent / "headings.md")]


@pytest.mark.parametrize("setup, said", [
    (_no_release_merged, "is at 0.4.3, not 0.4.4"),
    (_remote_tag, "the tag v0.4.4 already exists"),
    (_local_tag, "the tag v0.4.4 already exists"),
    (_draft_exists, "a release v0.4.4 already exists (unpublished ones included)"),
    (_notes_unreadable, "NOTES unreadable"),
    (_notes_headings_only, "empty notes (or only headings)"),
], ids=lambda x: getattr(x, "__name__", str(x))[:40])
def test_release_draft_refuses_and_creates_nothing(repo, tmp_path, capsys, setup, said):
    assert rel.main(["prepare", "0.4.4", "--title", "x"]) == 0
    if setup is not _no_release_merged:
        merge_release(repo)
    extra = setup(repo) or []
    capsys.readouterr()
    assert rel.main(["release-draft", "0.4.4", *extra]) == 1
    out = capsys.readouterr().out
    assert refused(out, said) and "nothing was created" in out
    assert [c for c in gh_calls(tmp_path) if c["args"][:2] in (["release", "create"], ["release", "edit"])] == []


def test_release_draft_refuses_a_version_main_s_changelog_does_not_hold(repo, tmp_path, capsys):
    """pyproject.toml bumped by hand, the CHANGELOG not cut: no section, no draft."""
    (repo / "pyproject.toml").write_text(PYPROJECT.replace("0.4.3", "0.4.4"), encoding="utf-8")
    git(repo, "commit", "-qam", "bump by hand")
    git(repo, "push", "-q", "origin", "main")
    assert rel.main(["release-draft", "0.4.4"]) == 1
    assert "✗ origin/main's CHANGELOG has no section [0.4.4]" in capsys.readouterr().out
    assert [c for c in gh_calls(tmp_path) if c["args"][:2] == ["release", "create"]] == []


# ── CI6 (#514): the release gate, green on origin/main's tree ───────────────────────────────

AGAIN = "run it again on main: gh workflow run release-gate.yml --ref main (30 to 60 minutes), then make release-draft"


def _squashed(work, version="0.4.4"):
    """The version's pull request squash-merged: main gets a new commit — another parent, another
    message — whose tree is the PR head's. Returns the PR head's ref."""
    head = f"chore/release-{version}"
    tree = git(work, "rev-parse", f"{head}^{{tree}}")
    squash = git(work, "commit-tree", tree, "-p", "origin/main", "-m", f"chore(release): {version} (#300)")
    git(work, "push", "-q", "origin", f"{squash}:refs/heads/main")
    git(work, "fetch", "-q", "origin")
    return head


def _drafted(tmp_path):
    return [c for c in gh_calls(tmp_path) if c["args"][:2] in (["release", "create"], ["release", "edit"])]


def _gate_refuses(capsys, tmp_path, *said, dry_run=False):
    assert rel.main(["release-draft", "0.4.4", *(["--dry-run"] if dry_run else [])]) == 1
    out = capsys.readouterr().out
    lines = [x for x in out.splitlines() if x.startswith("  ✗ ") and "release gate" in x]
    assert len(lines) == 1, out
    for s in said:
        assert s in lines[0], (s, lines[0])
    assert "nothing was created" in out and _drafted(tmp_path) == []
    return lines[0]


def test_the_gate_green_on_the_pr_head_passes_a_squash_merge_of_the_same_tree(repo, tmp_path, capsys):
    """The commit differs (a squash), the tree is the one measured: the draft is made, the gate said."""
    assert rel.main(["prepare", "0.4.4", "--title", "x"]) == 0
    head = _squashed(repo)
    assert git(repo, "rev-parse", head) != git(repo, "rev-parse", "origin/main")
    set_gate(gate_run(repo, head, run_id=77))
    capsys.readouterr()
    assert rel.main(["release-draft", "0.4.4"]) == 0
    out = capsys.readouterr().out
    tree = git(repo, "rev-parse", "origin/main^{tree}")
    assert (f"  ✓ the release gate is green on origin/main's tree ({tree[:9]}), on "
            f"{git(repo, 'rev-parse', head)[:9]} (https://github.com/o/r/actions/runs/77)") in out
    (create,) = [c["args"] for c in gh_calls(tmp_path) if c["args"][:2] == ["release", "create"]]
    assert create[create.index("--target") + 1] == git(repo, "rev-parse", "origin/main")


def test_without_a_gate_the_draft_is_refused_and_says_how_to_run_it(repo, tmp_path, capsys):
    assert rel.main(["prepare", "0.4.4", "--title", "x"]) == 0
    merge_release(repo, gate=False)
    capsys.readouterr()
    sha, tree = git(repo, "rev-parse", "origin/main"), git(repo, "rev-parse", "origin/main^{tree}")
    _gate_refuses(capsys, tmp_path, f"no release gate on origin/main's tree ({tree[:9]}, "
                                    f"commit {sha[:9]}); {AGAIN}")


@pytest.mark.parametrize("conclusion, said", [
    ("failure", "red"), ("cancelled", "cancelled"), ("timed_out", "stopped at its time limit"), ("skipped", "skipped"),
    ("startup_failure", "not started"), ("neutral", "neutral"), ("action_required", "waiting for an approval"),
])
def test_a_gate_that_is_not_green_refuses_with_its_state_and_its_link(repo, tmp_path, capsys, conclusion, said):
    """Cancelled or skipped is not green: only `success` passes — the total job's (REL3), the run's
    conclusion the same here."""
    assert rel.main(["prepare", "0.4.4", "--title", "x"]) == 0
    merge_release(repo, gate=False)
    set_gate(gate_run(repo, conclusion=conclusion, run_id=9))
    capsys.readouterr()
    sha = git(repo, "rev-parse", "origin/main")
    _gate_refuses(capsys, tmp_path, f"the release gate is {said}, on {sha[:9]} "
                                    f"(https://github.com/o/r/actions/runs/9): read it; once fixed, {AGAIN}")


@pytest.mark.parametrize("status", ["in_progress", "queued", "waiting", "pending", "requested"])
def test_a_gate_still_running_refuses(repo, tmp_path, capsys, status):
    assert rel.main(["prepare", "0.4.4", "--title", "x"]) == 0
    merge_release(repo, gate=False)
    set_gate(gate_run(repo, status=status, run_id=12))
    capsys.readouterr()
    _gate_refuses(capsys, tmp_path, f"the release gate is in progress ({status}), on ",
                  "(https://github.com/o/r/actions/runs/12): wait for it, green (30 to 60 minutes)")


def test_a_gate_green_on_another_tree_refuses_something_merged_after_it(repo, tmp_path, capsys):
    """Green on the PR's head, then another PR merged before the version's: main's tree is not the
    one measured. Refused; run it again on main."""
    assert rel.main(["prepare", "0.4.4", "--title", "x"]) == 0
    head = "chore/release-0.4.4"
    git(repo, "push", "-q", "origin", f"{head}:main")
    _behind(repo)                                    # someone else's commit on main, after it
    git(repo, "fetch", "-q", "origin")
    set_gate(gate_run(repo, head, run_id=5))
    capsys.readouterr()
    line = _gate_refuses(capsys, tmp_path, "no release gate on origin/main's tree",
                         f"the last one, on {git(repo, 'rev-parse', head)[:9]} "
                         "(https://github.com/o/r/actions/runs/5), has another tree — something merged "
                         f"after it; {AGAIN}")
    assert git(repo, "rev-parse", "origin/main^{tree}")[:9] in line


def test_the_gate_run_again_by_dispatch_on_main_passes(repo, tmp_path, capsys):
    """The way out of a refusal on another tree: the gate dispatched on main, green."""
    assert rel.main(["prepare", "0.4.4", "--title", "x"]) == 0
    head = "chore/release-0.4.4"
    git(repo, "push", "-q", "origin", f"{head}:main")
    _behind(repo)
    git(repo, "fetch", "-q", "origin")
    set_gate(gate_run(repo, event="workflow_dispatch", branch="main", run_id=8, created="2026-11-04T12:00:00Z"),
             gate_run(repo, head, run_id=5, created="2026-11-04T10:00:00Z"))
    assert rel.main(["release-draft", "0.4.4"]) == 0
    assert "(https://github.com/o/r/actions/runs/8)" in capsys.readouterr().out


@pytest.mark.parametrize("older, newer, passes", [
    ("success", "failure", False), ("failure", "success", True), ("success", "cancelled", False),
])
def test_the_last_run_on_the_tree_decides(repo, tmp_path, capsys, older, newer, passes):
    """A gate run again on the same tree: its last run is the answer, the order GitHub lists them in
    aside (sorted here by date)."""
    assert rel.main(["prepare", "0.4.4", "--title", "x"]) == 0
    merge_release(repo, gate=False)
    set_gate(gate_run(repo, conclusion=older, run_id=3, created="2026-11-04T09:00:00Z"),
             gate_run(repo, conclusion=newer, run_id=4, created="2026-11-04T11:00:00Z",
                      event="workflow_dispatch", branch="main"))
    capsys.readouterr()
    assert rel.main(["release-draft", "0.4.4"]) == (0 if passes else 1)
    assert "actions/runs/4" in capsys.readouterr().out


@pytest.mark.parametrize("again, status, passes", [
    ("failure", "completed", False), (None, "in_progress", False), ("success", "completed", True),
])
def test_a_run_re_run_after_a_green_one_decides(repo, tmp_path, capsys, again, status, passes):
    """The review of CI6: a run re-run keeps its created_at, its run_started_at moves. The PR's run
    A red, a dispatch B green on the same tree, then A re-run — red again, or still running: A
    decides, not B."""
    assert rel.main(["prepare", "0.4.4", "--title", "x"]) == 0
    merge_release(repo, gate=False)
    set_gate(gate_run(repo, conclusion=again, status=status, run_id=3, created="2026-11-04T09:00:00Z",
                      started="2026-11-04T13:00:00Z"),
             gate_run(repo, run_id=4, created="2026-11-04T11:00:00Z", event="workflow_dispatch", branch="main"))
    capsys.readouterr()
    assert rel.main(["release-draft", "0.4.4"]) == (0 if passes else 1)
    assert "actions/runs/3" in capsys.readouterr().out


@pytest.mark.parametrize("merged", [True, False])
@pytest.mark.parametrize("base", ["release-0.4", "develop", None])
def test_a_pull_request_into_another_branch_never_passes(repo, tmp_path, capsys, base, merged):
    """A pull_request run runs its base's workflow: a chore/release-… PR into another branch, whose
    release-gate.yml could be changed there, is never the gate — merged (its run names no PR, its
    head's pulls say it, CI6c) or open. Nor a run whose head has no PR."""
    assert rel.main(["prepare", "0.4.4", "--title", "x"]) == 0
    merge_release(repo, gate=False)
    set_gate(gate_run(repo, base=base), merged=merged)
    capsys.readouterr()
    line = _gate_refuses(capsys, tmp_path, "no release gate on origin/main's tree")
    assert (f"has a pull request of chore/release-0.4.4 into {base}, not into main" if base else
            "has no pull request of chore/release-0.4.4 with its commit as head") in line


# ── CI6c (#541): the version's pull request's gate, read after its merge ─────────────────────

BRANCH = "chore/release-0.4.4"
HEAD_READ = f"repos/{{owner}}/{{repo}}/pulls?head={{owner}}:{BRANCH}&state=all&per_page=100"


def _api_calls(tmp_path, part):
    return [c["args"] for c in gh_calls(tmp_path) if c["args"][:2] == ["api", "--method"] and part in c["args"][3]]


def _set_answer(tmp_path, key, answer):
    data = json.loads((tmp_path / "gh.json").read_text())
    data[key] = answer
    (tmp_path / "gh.json").write_text(json.dumps(data))


def _with_dispatch(repo, *runs, **kw):
    """The runs given, and an older green dispatch on main on the same tree: what must never decide
    in the place of a pull request's run that does not read."""
    set_gate(*runs, gate_run(repo, event="workflow_dispatch", branch="main", run_id=2,
                             created="2026-11-03T09:00:00Z"), **kw)


def test_the_version_s_pr_merged_its_run_naming_no_pr_still_counts(repo, tmp_path, capsys):
    """The 0.5.5 (05/11, run 41997986094): the gate green on the version's pull request, then the
    merge — GitHub empties the run's `pull_requests`. Its base is read by its head's pull requests,
    #537 merged into main there, its events no base changed: the gate counts, the draft is made."""
    prepared(repo, capsys)
    data = json.loads((tmp_path / "gh.json").read_text())
    assert data["runs"][0]["pull_requests"] == []                       # what GitHub answers after the merge
    capsys.readouterr()
    assert rel.main(["release-draft", "0.4.4"]) == 0
    assert "  ✓ the release gate is green on origin/main's tree" in capsys.readouterr().out
    assert _api_calls(tmp_path, "/pulls?head=") == [["api", "--method", "GET", HEAD_READ]]
    assert _api_calls(tmp_path, "/events") == [["api", "--method", "GET",
                                                "repos/{owner}/{repo}/issues/300/events?per_page=100"]]
    assert [c for c in gh_calls(tmp_path) if c["args"][:2] == ["release", "create"]]


def test_the_version_s_pr_still_open_counts_too(repo, tmp_path, capsys):
    """Its run still names it (a dry run before the merge): its head's pulls say main too."""
    assert rel.main(["prepare", "0.4.4", "--title", "x"]) == 0
    merge_release(repo, gate=False)
    set_gate(gate_run(repo), merged=False)
    capsys.readouterr()
    assert rel.main(["release-draft", "0.4.4"]) == 0


@pytest.mark.parametrize("same_commit", [True, False])
def test_a_pr_closed_unmerged_into_another_branch_from_the_same_head_refuses(repo, tmp_path, capsys, same_commit):
    """The review of CI6c (05/11): a commit's pulls leave out a pull request closed unmerged (#385's
    head gives `[]`). #A, from the version's head into develop (its release-gate.yml changed there),
    closed; #B, the same head into main, merged. Which one the run ran for, nothing says: the head's
    pulls, closed ones included, hold #A — ambiguous, refused. Its head on the run's commit, or not."""
    assert rel.main(["prepare", "0.4.4", "--title", "x"]) == 0
    merge_release(repo, gate=False)
    sha = git(repo, "rev-parse", "origin/main")
    a = pull(BRANCH, "develop", sha=sha if same_commit else "1" * 40, number=301, merged=False)
    a["state"] = "closed"
    set_gate(gate_run(repo, run_id=7, created="2026-11-04T12:00:00Z", started="2026-11-04T13:00:00Z"),
             pulls={BRANCH: [pull(BRANCH, sha=sha, number=300), a]})
    capsys.readouterr()
    _gate_refuses(capsys, tmp_path, f"the release gate is ambiguous, on {sha[:9]} "
                                    f"(https://github.com/o/r/actions/runs/7): {BRANCH} has a pull request into main and one "
                                    f"into develop; {AGAIN}")


def test_an_ambiguous_run_is_never_passed_over_for_an_older_green_one(repo, tmp_path, capsys):
    """The second review of CI6c: the version's pull request's run red, a sister pull request of its
    head into develop, an older dispatch green on the tree. Which pull request the red run ran for,
    nothing says: refused — a dispatch newer than it, on main, is the way out (GATE_AGAIN)."""
    assert rel.main(["prepare", "0.4.4", "--title", "x"]) == 0
    merge_release(repo, gate=False)
    sha = git(repo, "rev-parse", "origin/main")
    _with_dispatch(repo, gate_run(repo, conclusion="failure", run_id=3, created="2026-11-04T11:00:00Z"),
                   pulls={BRANCH: [pull(BRANCH, sha=sha, number=300), pull(BRANCH, "develop", sha=sha, number=301)]})
    capsys.readouterr()
    _gate_refuses(capsys, tmp_path, "the release gate is ambiguous", "(https://github.com/o/r/actions/runs/3)", AGAIN)
    # The way out: a dispatch on main, newer than the ambiguous run, decides.
    _with_dispatch(repo, gate_run(repo, conclusion="failure", run_id=3, created="2026-11-04T11:00:00Z"),
                   gate_run(repo, event="workflow_dispatch", branch="main", run_id=4, created="2026-11-04T12:00:00Z"),
                   pulls={BRANCH: [pull(BRANCH, sha=sha, number=300), pull(BRANCH, "develop", sha=sha, number=301)]})
    assert rel.main(["release-draft", "0.4.4"]) == 0
    assert "(https://github.com/o/r/actions/runs/4)" in capsys.readouterr().out


@pytest.mark.parametrize("fail, said", [
    ("FAKE_GH_FAIL_PULLS", "the release gate's pull request cannot be read"),
    ("FAKE_GH_FAIL_EVENTS", "the history of the release gate's pull request #300 cannot be read"),
])
def test_a_read_that_fails_refuses_and_says_it(repo, tmp_path, capsys, monkeypatch, fail, said):
    """No Pull requests read, the network: refused, the error and the right said — never taken for
    a run that is not the gate, an older one deciding in its place (here a green dispatch)."""
    assert rel.main(["prepare", "0.4.4", "--title", "x"]) == 0
    merge_release(repo, gate=False)
    _with_dispatch(repo, gate_run(repo, conclusion="failure", run_id=3, created="2026-11-04T11:00:00Z"))
    monkeypatch.setenv(fail, "1")
    capsys.readouterr()
    sha = git(repo, "rev-parse", "origin/main")
    _gate_refuses(capsys, tmp_path, f"{said}, on {sha[:9]} (https://github.com/o/r/actions/runs/3): gh api, code 1: "
                                    "HTTP 403: Resource not accessible by integration — the App reads it with its "
                                    "Pull requests read permission")


@pytest.mark.parametrize("key", ["raw_pulls", "raw_events"])
@pytest.mark.parametrize("answer", ["not json", "", "null", "{}", '{"0": {}}', "[1]", '[[]]', '[{"number": 1}, "x"]'])
def test_an_answer_that_is_not_a_list_refuses(repo, tmp_path, capsys, key, answer):
    assert rel.main(["prepare", "0.4.4", "--title", "x"]) == 0
    merge_release(repo, gate=False)
    _with_dispatch(repo, gate_run(repo, run_id=3))
    _set_answer(tmp_path, key, answer)
    capsys.readouterr()
    _gate_refuses(capsys, tmp_path, "cannot be read, on ", "(https://github.com/o/r/actions/runs/3): gh api's answer "
                                    f"is not a list of {'pull requests' if key == 'raw_pulls' else 'events'}")


@pytest.mark.parametrize("what", ["pulls", "events"])
def test_a_full_page_refuses_it_may_not_hold_them_all(repo, tmp_path, capsys, what):
    """One page read, 100 at most: as many as a page holds, and some may be past it — refused."""
    assert rel.main(["prepare", "0.4.4", "--title", "x"]) == 0
    merge_release(repo, gate=False)
    sha = git(repo, "rev-parse", "origin/main")
    many = [pull(BRANCH, sha=sha, number=300 + i) for i in range(100)] if what == "pulls" else [pull(BRANCH, sha=sha)]
    events = {"300": [{"event": "referenced"}] * 100} if what == "events" else {}
    _with_dispatch(repo, gate_run(repo, run_id=3), pulls={BRANCH: many}, events=events)
    capsys.readouterr()
    _gate_refuses(capsys, tmp_path, f"100 {'pull requests' if what == 'pulls' else 'events'} or more: the page read may "
                                    "not show them all")


def test_99_pull_requests_into_main_still_read(repo, tmp_path, capsys):
    assert rel.main(["prepare", "0.4.4", "--title", "x"]) == 0
    merge_release(repo, gate=False)
    sha = git(repo, "rev-parse", "origin/main")
    set_gate(gate_run(repo), pulls={BRANCH: [pull(BRANCH, sha=sha, number=300 + i) for i in range(99)]},
             events={"300": [{"event": "referenced"}] * 99})
    capsys.readouterr()
    assert rel.main(["release-draft", "0.4.4"]) == 0


def test_an_empty_answer_passes_the_run_over(repo, tmp_path, capsys):
    """No pull request on its head — even when its run, open, still names one into main: the run is
    not the gate, passed over and said; another on the tree may decide (a dispatch on main)."""
    assert rel.main(["prepare", "0.4.4", "--title", "x"]) == 0
    merge_release(repo, gate=False)
    set_gate(gate_run(repo), merged=False, pulls={})
    capsys.readouterr()
    _gate_refuses(capsys, tmp_path, "no release gate on origin/main's tree",
                  f"has no pull request of {BRANCH} with its commit as head; {AGAIN}")
    _with_dispatch(repo, gate_run(repo, run_id=3), pulls={})
    assert rel.main(["release-draft", "0.4.4"]) == 0
    assert "(https://github.com/o/r/actions/runs/2)" in capsys.readouterr().out


@pytest.mark.parametrize("event", ["base_ref_changed", "automatic_base_change_succeeded",
                                   "automatic_base_change_failed", "base_ref_deleted"])
def test_a_base_changed_after_the_run_refuses(repo, tmp_path, capsys, event):
    """Its base into main now, another when the run ran (measured: #353's `base_ref_changed`): its
    run ran another branch's workflow. A version's pull request keeps the base it was opened on:
    refused, said — never passed over for an older run."""
    assert rel.main(["prepare", "0.4.4", "--title", "x"]) == 0
    merge_release(repo, gate=False)
    _with_dispatch(repo, gate_run(repo, run_id=3),
                   events={"300": [{"event": "referenced"}, {"event": event}, {"event": "merged"}]})
    capsys.readouterr()
    _gate_refuses(capsys, tmp_path, f"the base of the release gate's pull request #300 changed ({event}), on ",
                  "(https://github.com/o/r/actions/runs/3): a version's pull request keeps the base main it was "
                  "opened on; refused")


def test_the_events_of_every_pr_of_the_head_are_read(repo, tmp_path, capsys):
    """#301, closed, its base changed from develop to main: refused, though #300 never changed."""
    assert rel.main(["prepare", "0.4.4", "--title", "x"]) == 0
    merge_release(repo, gate=False)
    sha = git(repo, "rev-parse", "origin/main")
    set_gate(gate_run(repo), pulls={BRANCH: [pull(BRANCH, sha=sha), pull(BRANCH, sha="1" * 40, number=301)]},
             events={"301": [{"event": "base_ref_changed"}]})
    capsys.readouterr()
    _gate_refuses(capsys, tmp_path, "the base of the release gate's pull request #301 changed (base_ref_changed)")


@pytest.mark.parametrize("pr", [{"head": "lot/x-y"}, {"head_repo": "fork/r"}, {"head_repo": None}])
def test_an_answer_with_another_head_s_pr_refuses(repo, tmp_path, capsys, pr):
    """head={owner}:<branch> lists that head's alone: a fork's of the same name, another branch's, a
    deleted head's, in the answer — it is not the head's list, refused."""
    assert rel.main(["prepare", "0.4.4", "--title", "x"]) == 0
    merge_release(repo, gate=False)
    sha = git(repo, "rev-parse", "origin/main")
    kw = {"head": BRANCH, "sha": sha, "number": 301, **pr}
    _with_dispatch(repo, gate_run(repo, run_id=3), pulls={BRANCH: [pull(BRANCH, sha=sha), pull(kw.pop("head"), **kw)]})
    capsys.readouterr()
    _gate_refuses(capsys, tmp_path, f"gh api gives a pull request of a head other than {BRANCH} of this repository")


@pytest.mark.parametrize("pr, said", [
    ({"base": "develop"}, f"has a pull request of {BRANCH} into develop, not into main"),
    ({"base_repo": "fork/r"}, f"has a pull request of {BRANCH} into another repository's branch, not into main"),
    ({"sha": "1" * 40}, f"has no pull request of {BRANCH} with its commit as head"),   # its commit no PR's head
])
def test_only_this_repository_s_version_pr_into_its_main_counts(repo, tmp_path, capsys, pr, said):
    assert rel.main(["prepare", "0.4.4", "--title", "x"]) == 0
    merge_release(repo, gate=False)
    kw = {"sha": git(repo, "rev-parse", "origin/main"), **pr}
    set_gate(gate_run(repo), pulls={BRANCH: [pull(BRANCH, kw.pop("base", "main"), **kw)]})
    capsys.readouterr()
    _gate_refuses(capsys, tmp_path, "no release gate on origin/main's tree", said)


@pytest.mark.parametrize("named", ["develop", "main"])
def test_the_run_and_its_head_s_pulls_must_both_say_main(repo, tmp_path, capsys, named):
    """An open PR's run names its base: it and the head's pulls, into main both — disagreeing, the
    run is ambiguous: refused, an older green dispatch never deciding in its place."""
    assert rel.main(["prepare", "0.4.4", "--title", "x"]) == 0
    merge_release(repo, gate=False)
    sha = git(repo, "rev-parse", "origin/main")
    other = "main" if named == "develop" else "develop"
    _with_dispatch(repo, gate_run(repo, base=named, run_id=3), merged=False, pulls={BRANCH: [pull(BRANCH, other, sha=sha)]})
    capsys.readouterr()
    _gate_refuses(capsys, tmp_path, f"the release gate is ambiguous, on {sha[:9]} (https://github.com/o/r/actions/runs/3)"
                                    f": {BRANCH} has a pull request into main and one into develop; {AGAIN}")


@pytest.mark.parametrize("event", [None, ["base_ref_changed"], {"name": "base_ref_changed"}, 3, "missing"])
def test_an_event_without_a_name_refuses(repo, tmp_path, capsys, event):
    """An event whose name is not a string (unhashable, absent): unread, refused and said — never
    a crash, never taken for no base change."""
    assert rel.main(["prepare", "0.4.4", "--title", "x"]) == 0
    merge_release(repo, gate=False)
    e = {} if event == "missing" else {"event": event}
    _with_dispatch(repo, gate_run(repo, run_id=3), events={"300": [{"event": "referenced"}, e]})
    capsys.readouterr()
    _gate_refuses(capsys, tmp_path, "the history of the release gate's pull request #300 cannot be read, on ",
                  "(https://github.com/o/r/actions/runs/3): an event without a name")


def test_a_newer_pr_run_into_another_branch_never_hides_the_gate(repo, tmp_path, capsys):
    """Not the gate, it is passed over: the dispatch on main, older, on the tree, decides."""
    assert rel.main(["prepare", "0.4.4", "--title", "x"]) == 0
    merge_release(repo, gate=False)
    set_gate(gate_run(repo, base="develop", run_id=9, created="2026-11-04T12:00:00Z"),
             gate_run(repo, event="workflow_dispatch", branch="main", run_id=8, created="2026-11-04T10:00:00Z"))
    capsys.readouterr()
    assert rel.main(["release-draft", "0.4.4"]) == 0
    assert "(https://github.com/o/r/actions/runs/8)" in capsys.readouterr().out


def test_one_head_s_pulls_are_read_once(repo, tmp_path, capsys):
    """Two runs of one head (a re-run, a new attempt): one read of its pull requests."""
    assert rel.main(["prepare", "0.4.4", "--title", "x"]) == 0
    merge_release(repo, gate=False)
    set_gate(gate_run(repo, base="develop", run_id=9, created="2026-11-04T12:00:00Z"),
             gate_run(repo, base="develop", run_id=8, created="2026-11-04T10:00:00Z"))
    capsys.readouterr()
    _gate_refuses(capsys, tmp_path, "into develop, not into main")
    assert len(_api_calls(tmp_path, "/pulls?head=")) == 1


@pytest.mark.parametrize("field, value, said", [
    ("head_sha", "../../releases/1", "its commit is unreadable"),
    ("head_branch", "chore/release-0.4.4&state=open", "its branch is unreadable"),
    ("head_branch", "chore/release-0.4.4/../../x", "its branch is unreadable"),
])
def test_a_commit_or_a_branch_github_would_not_give_is_never_read(repo, tmp_path, capsys, field, value, said):
    """Neither goes into a path, nor is compared: refused, said unreadable, nothing read."""
    assert rel.main(["prepare", "0.4.4", "--title", "x"]) == 0
    merge_release(repo, gate=False)
    r = gate_run(repo)
    r[field] = value
    set_gate(r)
    capsys.readouterr()
    _gate_refuses(capsys, tmp_path, "the release gate's pull request cannot be read, on ", said)
    assert _api_calls(tmp_path, "/pulls?head=") == [] and _api_calls(tmp_path, "/events") == []


@pytest.mark.parametrize("number", [None, "300", True, 0, -1])
def test_a_pr_without_a_number_refuses(repo, tmp_path, capsys, number):
    assert rel.main(["prepare", "0.4.4", "--title", "x"]) == 0
    merge_release(repo, gate=False)
    pr = pull(BRANCH, sha=git(repo, "rev-parse", "origin/main"))
    pr["number"] = number
    _with_dispatch(repo, gate_run(repo, run_id=3), pulls={BRANCH: [pr]})
    capsys.readouterr()
    _gate_refuses(capsys, tmp_path, "a pull request without a number")
    assert _api_calls(tmp_path, "/events") == []


def test_a_gate_said_nothing_still_refuses(repo, tmp_path, capsys, monkeypatch):
    """Review of CI6: not green refuses, whatever it says — an empty word never lets a draft past."""
    prepared(repo, capsys)
    monkeypatch.setattr(rel, "gate", lambda root, sha: (False, ""))
    capsys.readouterr()
    assert rel.main(["release-draft", "0.4.4"]) == 1
    out = capsys.readouterr().out
    assert "  ✗ the release gate is not read" in out and _drafted(tmp_path) == []


@pytest.mark.parametrize("change", [
    {"branch": "lot/x-y"},                         # another pull request touching pyproject.toml: jobs skipped
    {"head_repo": "fork/r"},                       # a fork's pull request
    {"head_repo": None},
    {"event": "push", "branch": "main"},
    {"event": "schedule", "branch": "main"},
])
def test_a_run_that_is_not_the_gate_never_passes(repo, tmp_path, capsys, change):
    """Green and on the same tree, but not a run whose jobs ran: the battery runs on a dispatch, or
    on this repository's chore/release-… pull request (release-gate.yml's `if:`). Its commit's
    pulls naming the version's pull request into main never change that (CI6c): the run's own
    head repository refuses a fork's."""
    assert rel.main(["prepare", "0.4.4", "--title", "x"]) == 0
    merge_release(repo, gate=False)
    sha = git(repo, "rev-parse", "origin/main")
    set_gate(gate_run(repo, **change), pulls={BRANCH: [pull(BRANCH, sha=sha)]})
    capsys.readouterr()
    _gate_refuses(capsys, tmp_path, "no release gate on origin/main's tree")


def test_a_gate_that_cannot_be_read_refuses(repo, tmp_path, capsys, monkeypatch):
    """gh api fails (no Actions read, the network): refused, the reason said."""
    assert rel.main(["prepare", "0.4.4", "--title", "x"]) == 0
    merge_release(repo)
    monkeypatch.setenv("FAKE_GH_FAIL", "api --method")
    capsys.readouterr()
    _gate_refuses(capsys, tmp_path, "the release gate cannot be read (gh api, code 1: HTTP 502: Bad Gateway)",
                  "the App reads them with its Actions read permission")


@pytest.mark.parametrize("answer", ["not json", "[]", '{"workflow_runs": 3}', '{"workflow_runs": ["x", 1]}'])
def test_an_answer_that_is_not_a_list_of_runs_refuses(repo, tmp_path, capsys, monkeypatch, answer):
    assert rel.main(["prepare", "0.4.4", "--title", "x"]) == 0
    merge_release(repo, gate=False)
    # The fake gh answers what it is given for the runs' list, word for word.
    state = Path(os.environ["FAKE_GH_STATE"])
    data = json.loads(state.read_text())
    data["raw_runs"] = answer
    state.write_text(json.dumps(data))
    capsys.readouterr()
    _gate_refuses(capsys, tmp_path, "release gate")


def test_a_link_or_a_commit_github_would_not_give_is_never_printed(repo, tmp_path, capsys):
    assert rel.main(["prepare", "0.4.4", "--title", "x"]) == 0
    merge_release(repo, gate=False)
    r = gate_run(repo, conclusion="failure")
    r["html_url"], r["head_sha"] = "https://evil.example/\x1b[2J", "\x1b]52;c;x\x07"
    set_gate(r)
    capsys.readouterr()
    line = _gate_refuses(capsys, tmp_path, "on (unreadable commit) (unreadable link)")
    assert "\x1b" not in line and "evil" not in line


def test_the_dry_run_shows_the_gate_green_and_refuses_it_red(repo, tmp_path, capsys):
    prepared(repo, capsys)
    capsys.readouterr()
    assert rel.main(["release-draft", "0.4.4", "--dry-run"]) == 0
    assert "  ✓ the release gate is green on origin/main's tree" in capsys.readouterr().out
    set_gate(gate_run(repo, conclusion="failure"))
    _gate_refuses(capsys, tmp_path, "the release gate is red", dry_run=True)


def test_the_gate_is_read_by_one_get_of_the_workflow_s_runs(repo, tmp_path, capsys):
    """Then, its run a pull request's (CI6c), one GET of its head's pull requests, one of each one's
    events; then one of the run's jobs, its last attempt's (REL3)."""
    prepared(repo, capsys)
    assert rel.main(["release-draft", "0.4.4"]) == 0
    runs, pulls, events, jobs = [c["args"] for c in gh_calls(tmp_path) if c["args"][0] == "api"]
    assert runs == ["api", "--method", "GET", "repos/{owner}/{repo}/actions/workflows/release-gate.yml/runs?per_page=100"]
    assert pulls == ["api", "--method", "GET", HEAD_READ]
    assert events == ["api", "--method", "GET", "repos/{owner}/{repo}/issues/300/events?per_page=100"]
    assert jobs == ["api", "--method", "GET", JOBS_READ]



# ── REL3 (#569): the gate judged by its jobs, never by its run's conclusion ─────────────────────
# Found at the 0.5.6 (05/11): macOS cancelled for want of a runner set the run to failure, the total
# « release gate » and every job that blocks green — and the draft was refused.

def _gate_with(repo, capsys, jobs, *, run_conclusion="failure"):
    """The version merged, its gate's run given `jobs`; the run's conclusion as GitHub would set it
    — never read."""
    assert rel.main(["prepare", "0.4.4", "--title", "x"]) == 0
    merge_release(repo, gate=False)
    set_gate(gate_run(repo, jobs=jobs, run_conclusion=run_conclusion))
    capsys.readouterr()


def test_the_jobs_that_inform_and_the_total_are_the_workflow_s():
    """One source: release.py's INFORMATIVE are the workflow's jobs that inform — those with
    continue-on-error, and the only ones the total does not need (CI10b, #581: it no longer waits
    for them) —, each named as the workflow names it; GATE_JOB is the total's name; the total needs
    every other job. Every job that is neither blocks."""
    import yaml
    doc = yaml.safe_load((ROOT / ".github" / "workflows" / "release-gate.yml").read_text(encoding="utf-8"))
    jobs = doc["jobs"]
    (total_id,) = [k for k, v in jobs.items() if v["name"] == rel.GATE_JOB]
    assert {k: jobs[k]["name"] for k in rel.INFORMATIVE} == rel.INFORMATIVE
    assert sorted(jobs[total_id]["needs"]) == sorted(k for k in jobs if k != total_id and k not in rel.INFORMATIVE)
    assert [k for k, v in jobs.items() if v.get("continue-on-error") is True] == list(rel.INFORMATIVE)
    assert MACOS_JOB in WORKFLOW_JOBS and SHARD_JOB in WORKFLOW_JOBS and rel.GATE_JOB in WORKFLOW_JOBS


@pytest.mark.parametrize("macos, said", [
    ("cancelled", "cancelled"), ("failure", "red"), ("timed_out", "stopped at its time limit"), ("skipped", "skipped"),
    (None, "absent"),
])
def test_a_job_that_informs_red_cancelled_or_absent_never_holds_the_draft(repo, tmp_path, capsys, macos, said):
    """The 0.5.6: macOS cancelled for want of a runner, the run's conclusion failure, the total and
    every job that blocks green — the draft is made, macOS said."""
    _gate_with(repo, capsys, jobs_of(**{MACOS_JOB: macos}))
    assert rel.main(["release-draft", "0.4.4"]) == 0
    out = capsys.readouterr().out
    (line,) = [x for x in out.splitlines() if x.startswith("  ✓ the release gate is green")]
    assert line.endswith(f"(https://github.com/o/r/actions/runs/41); informs without blocking: “{MACOS_JOB}” {said}")
    assert [c for c in gh_calls(tmp_path) if c["args"][:2] == ["release", "create"]]


@pytest.mark.parametrize("macos", ["in_progress", "queued"])
def test_a_run_still_going_for_macos_alone_is_green_once_every_job_that_blocks_is(repo, tmp_path, capsys, macos):
    """CI10b (#581, L7): the total no longer waits for macOS — the 0.5.6's had its runner 61 min in,
    the run went on 12 min after its last job that blocks. The run still in progress, its total and
    every job that blocks green: the draft is made, macOS said running."""
    jobs = [j for j in jobs_of() if j["name"] != MACOS_JOB] + [job(MACOS_JOB, status=macos)]
    assert rel.main(["prepare", "0.4.4", "--title", "x"]) == 0
    merge_release(repo, gate=False)
    set_gate(gate_run(repo, status="in_progress", jobs=jobs))
    capsys.readouterr()
    assert rel.main(["release-draft", "0.4.4"]) == 0
    (line,) = [x for x in capsys.readouterr().out.splitlines() if x.startswith("  ✓ the release gate is green")]
    assert line.endswith(f"; informs without blocking: “{MACOS_JOB}” in progress ({macos})")
    assert [c for c in gh_calls(tmp_path) if c["args"][:2] == ["release", "create"]]


@pytest.mark.parametrize("which", ["total", "shard"])
def test_a_run_still_going_for_a_job_that_blocks_refuses_as_running(repo, tmp_path, capsys, which):
    """The run in progress and anything but a job that informs not done — its total, or a job that
    blocks — refuses: the gate is still running, wait for it."""
    if which == "total":
        jobs = jobs_of(total="success", status="in_progress")
    else:
        jobs = [j for j in jobs_of() if j["name"] != SHARD_JOB] + [job(SHARD_JOB, status="in_progress")]
    assert rel.main(["prepare", "0.4.4", "--title", "x"]) == 0
    merge_release(repo, gate=False)
    set_gate(gate_run(repo, status="in_progress", run_id=12, jobs=jobs))
    capsys.readouterr()
    _gate_refuses(capsys, tmp_path, "the release gate is in progress (in_progress), on ",
                  "(https://github.com/o/r/actions/runs/12): wait for it, green (30 to 60 minutes)")


def test_every_job_green_says_nothing_more_whatever_the_run_s_conclusion(repo, tmp_path, capsys):
    _gate_with(repo, capsys, jobs_of(), run_conclusion="failure")
    assert rel.main(["release-draft", "0.4.4"]) == 0
    (line,) = [x for x in capsys.readouterr().out.splitlines() if x.startswith("  ✓ the release gate")]
    assert line.endswith("(https://github.com/o/r/actions/runs/41)")


@pytest.mark.parametrize("name", [SHARD_JOB, "tests, 2 000 invariant sequences — Azure's machine (Linux)",
                                  "tests, 2 000 invariant sequences — every other test (Linux)",
                                  "control set (shard 2/2)", "mutants (every shard, the count)",
                                  "terraform test (release gate)"])
@pytest.mark.parametrize("conclusion, said", [
    ("failure", "red"), ("cancelled", "cancelled"), ("skipped", "skipped"), ("timed_out", "stopped at its time limit"),
])
def test_a_job_that_blocks_not_green_refuses_its_total_green_or_not(repo, tmp_path, capsys, name, conclusion, said):
    """A shard red refuses — even beside a total green, and a run's conclusion success: each job
    that blocks is read, not only the total that holds them."""
    _gate_with(repo, capsys, jobs_of(**{name: conclusion}), run_conclusion="success")
    _gate_refuses(capsys, tmp_path, f"the release gate has a blocking job {said}, “{name}”, on ",
                  f"(https://github.com/o/r/actions/runs/41): read it; once fixed, {AGAIN}")


def test_a_job_that_blocks_still_running_refuses(repo, tmp_path, capsys):
    _gate_with(repo, capsys, [j for j in jobs_of() if j["name"] != SHARD_JOB] + [job(SHARD_JOB, status="queued")])
    _gate_refuses(capsys, tmp_path, f"the release gate has a blocking job in progress (queued), “{SHARD_JOB}”")


def test_two_jobs_that_block_red_the_first_said_the_other_counted(repo, tmp_path, capsys):
    """A name GitHub gives is said as text only."""
    _gate_with(repo, capsys, jobs_of(**{SHARD_JOB: "failure"}) + [job("x\x1b[2J", "cancelled")])
    line = _gate_refuses(capsys, tmp_path, f"a blocking job red, “{SHARD_JOB}” (and 1 other), on ")
    assert "\x1b" not in line


def test_the_total_absent_refuses(repo, tmp_path, capsys):
    """Every other job green, the run's conclusion success, no « release gate »: refused."""
    _gate_with(repo, capsys, jobs_of(total=None), run_conclusion="success")
    _gate_refuses(capsys, tmp_path, "the release gate has no job “release gate”, on ",
                  f"(https://github.com/o/r/actions/runs/41): read it; once fixed, {AGAIN}")


@pytest.mark.parametrize("total, said", [
    ("failure", "red"), ("cancelled", "cancelled"), ("skipped", "skipped"), ("timed_out", "stopped at its time limit"),
    ("neutral", "neutral"),
])
def test_the_total_not_green_refuses_every_other_job_green(repo, tmp_path, capsys, total, said):
    """The total red, every job it holds green, the run's conclusion success: the total decides."""
    _gate_with(repo, capsys, jobs_of(total=total), run_conclusion="success")
    _gate_refuses(capsys, tmp_path, f"the release gate is {said}, on ",
                  f"(https://github.com/o/r/actions/runs/41): read it; once fixed, {AGAIN}")


def test_the_total_still_running_refuses(repo, tmp_path, capsys):
    _gate_with(repo, capsys, jobs_of(status="in_progress"))
    _gate_refuses(capsys, tmp_path, "the release gate is in progress (its job “release gate”: in_progress), on ",
                  "wait for it, green (30 to 60 minutes)")


@pytest.mark.parametrize("newer_ids_smaller", [False, True])
@pytest.mark.parametrize("newer_first", [False, True])
@pytest.mark.parametrize("first, again, passes", [
    ("failure", "success", True),        # a shard red, re-run green (« Re-run failed jobs »): the total green again
    ("success", "failure", False),       # green, then re-run and red
])
def test_a_job_re_run_its_last_attempt_stands(repo, tmp_path, capsys, newer_ids_smaller, newer_first, first, again,
                                              passes):
    """A run re-run: of two jobs of the same name, the later attempt's stands — in whatever order
    GitHub lists them, and whatever their ids: the attempt decides, never the id alone."""
    older = jobs_of(total=first, **{SHARD_JOB: first})
    ids = (1, 2) if newer_ids_smaller else (None, None)
    newer = [job(rel.GATE_JOB, again, attempt=2, job_id=ids[0]), job(SHARD_JOB, again, attempt=2, job_id=ids[1])]
    _gate_with(repo, capsys, newer + older if newer_first else older + newer, run_conclusion=first)
    if passes:
        assert rel.main(["release-draft", "0.4.4"]) == 0
        assert "  ✓ the release gate is green" in capsys.readouterr().out
    else:
        _gate_refuses(capsys, tmp_path, "the release gate is red, on ")


@pytest.mark.parametrize("setup, said", [
    ({"env": "FAKE_GH_FAIL_JOBS"}, "(gh api, code 1: HTTP 403: Resource not accessible by integration) — the App reads "
                                   "them with its Actions read permission"),
    ({"raw_jobs": "not json"}, "gh api's answer is not a list of jobs"),
    ({"raw_jobs": "[]"}, "gh api's answer is not a list of jobs"),
    ({"raw_jobs": '{"jobs": 3}'}, "gh api's answer is not a list of jobs"),
    ({"raw_jobs": '{"jobs": ["x"]}'}, "gh api's answer is not a list of jobs"),
    ({"raw_jobs": json.dumps({"total_count": 30, "jobs": [job(rel.GATE_JOB)]})}, "the page read does not show them all"),
    ({"raw_jobs": json.dumps({"total_count": 100, "jobs": [job(f"j{i}") for i in range(99)] + [job(rel.GATE_JOB)]})},
     "the page read does not show them all"),
    ({"raw_jobs": json.dumps({"total_count": 2, "jobs": [job(rel.GATE_JOB),
                                                         {"status": "completed", "conclusion": "success"}]})},
     "a job without a name"),
    ({"raw_jobs": json.dumps({"jobs": [job(rel.GATE_JOB)]})}, "gh api's answer does not count them (total_count)"),
    ({"raw_jobs": json.dumps({"total_count": "1", "jobs": [job(rel.GATE_JOB)]})},
     "gh api's answer does not count them (total_count)"),
    ({"raw_jobs": json.dumps({"total_count": True, "jobs": [job(rel.GATE_JOB)]})},
     "gh api's answer does not count them (total_count)"),
    ({"run_id": True}, "a run without a number"),
    ({"run_id": 0}, "a run without a number"),
])
def test_jobs_that_cannot_be_read_refuse(repo, tmp_path, capsys, monkeypatch, setup, said):
    assert rel.main(["prepare", "0.4.4", "--title", "x"]) == 0
    merge_release(repo, gate=False)
    set_gate(gate_run(repo, run_id=setup.get("run_id", 41)))
    if "env" in setup:
        monkeypatch.setenv(setup["env"], "1")
    if "raw_jobs" in setup:
        _set_answer(tmp_path, "raw_jobs", setup["raw_jobs"])
    capsys.readouterr()
    _gate_refuses(capsys, tmp_path, "the release gate's jobs cannot be read, on ", said)


@pytest.mark.parametrize("raw, said", [
    (json.dumps({"jobs": [job(rel.GATE_JOB)]}), "gh api's answer does not count them (total_count)"),
    ("not json", "gh api's answer is not a list of jobs"),
])
def test_a_run_still_going_whose_jobs_cannot_be_read_says_why(repo, tmp_path, capsys, raw, said):
    """Review of CI10b: a run still in progress whose jobs cannot be read is refused as before, its
    error said — never « en cours », which waiting would not mend."""
    assert rel.main(["prepare", "0.4.4", "--title", "x"]) == 0
    merge_release(repo, gate=False)
    set_gate(gate_run(repo, status="in_progress", run_id=12))
    _set_answer(tmp_path, "raw_jobs", raw)
    capsys.readouterr()
    line = _gate_refuses(capsys, tmp_path, f"{rel.UNREAD}, on ", said)
    assert "in progress" not in line


def test_every_unreadable_jobs_message_starts_with_unread():
    """The run still going tells an unreadable answer from a gate still running by this prefix: each
    message _jobs says of an answer it cannot read starts with it."""
    import inspect
    src = inspect.getsource(rel._jobs)
    unread = re.findall(r'f"(\{UNREAD\}[^"]*)', src)
    assert len(unread) == 7, unread
    assert "cannot be read" not in re.sub(r'f"\{UNREAD\}[^"]*', "", src)
    assert rel.UNREAD == "the release gate's jobs cannot be read"


@pytest.mark.parametrize("attempt", [1, 2])
def test_two_jobs_of_one_name_in_one_attempt_refuse(repo, tmp_path, capsys, attempt):
    """filter=latest gives one job per name (measured on run 42061905987): two of one name in one
    attempt — a green beside a red — are no answer to choose from. Refused, said."""
    _gate_with(repo, capsys, [j for j in jobs_of() if j["name"] != SHARD_JOB]
               + [job(SHARD_JOB, "success", attempt=attempt, job_id=9), job(SHARD_JOB, "failure", attempt=attempt,
                                                                           job_id=8)])
    _gate_refuses(capsys, tmp_path, "the release gate's jobs cannot be read, on ",
                  f": two jobs “{SHARD_JOB}” in the same attempt")


def test_the_workflow_s_job_names_are_unique():
    """What the fake GitHub gives, one job per name, as GitHub's attempt does — 18 since CI10b (#581):
    ten shards for fourteen, the tests in two jobs; 19 since SEC-G (#848), the images' CVEs."""
    assert len(WORKFLOW_JOBS) == len(set(WORKFLOW_JOBS)) == 19


def test_99_jobs_still_read(repo, tmp_path, capsys):
    _gate_with(repo, capsys, jobs_of() + [job(f"j{i}") for i in range(99 - len(WORKFLOW_JOBS))])
    assert rel.main(["release-draft", "0.4.4"]) == 0


@pytest.mark.parametrize("extra", [["--force"], ["--no-gate"], ["--skip-gate"], ["--yes"]])
def test_no_flag_passes_over_the_gate(repo, extra):
    with pytest.raises(SystemExit):
        rel.main(["release-draft", "0.4.4", *extra])


def test_no_variable_passes_over_the_gate(repo, tmp_path, capsys, monkeypatch):
    """Whatever the environment says, a red gate refuses; and release.py reads three variables, the
    three make passes (VERSION, TITLE, NOTES) — none about the gate."""
    assert rel.main(["prepare", "0.4.4", "--title", "x"]) == 0
    merge_release(repo, gate=False)
    set_gate(gate_run(repo, conclusion="failure"))
    for k in ("EREGION_RELEASE_FORCE", "EREGION_RELEASE_GATE", "EREGION_RELEASE_SKIP_GATE", "FORCE", "SKIP_GATE"):
        monkeypatch.setenv(k, "1")
    capsys.readouterr()
    _gate_refuses(capsys, tmp_path, "the release gate is red")
    tree = ast.parse((ROOT / "scripts" / "release.py").read_text(encoding="utf-8"))
    keys = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.Attribute) and n.attr in ("environ", "getenv", "environb"):
            parent = _parents(tree)[id(n)]
            call = _parents(tree).get(id(parent))
            assert (isinstance(parent, ast.Attribute) and parent.attr == "get" and isinstance(call, ast.Call)
                    and _const(call.args[0]) is not None), ast.dump(parent)
            keys.add(_const(call.args[0]))
    assert keys == {"EREGION_RELEASE_VERSION", "EREGION_RELEASE_TITLE", "EREGION_RELEASE_NOTES"}


# ── no path publishes ───────────────────────────────────────────────────────────────
# An allow-list, read in the code's syntax tree (never a pattern of what would publish: gh's
# boolean flags take f, F, FALSE, 0…, and a value can be built, concatenated, formatted).
# - In release.py, every list that starts with "gh" is one of five commands; its one `gh api` is the
#   gate's read (CI6), exactly GATE_READ: GET, a literal path, never a dispatch nor a write;
#   `release create` holds the literal "--draft" followed by another flag, and `release edit` is
#   exactly [gh, release, edit, <tag>, --notes-file, <path>]. "gh" appears nowhere else but in
#   shutil.which and run()'s own check ("git", "gh"). A command runs only through run(), with a literal list that starts with "git" or
#   "gh"; run() is the only caller of subprocess, and checks its head itself. No shell, no
#   os.system / popen / exec / spawn, no eval, exec, getattr or __import__; no HTTP of its own.
# - Everywhere (release.py, agents_discord.py, notify_discord.py, the make recipes), no string
#   says `draft` as a word, a flag or a field — strings joined by + or in an f-string read whole,
#   keyword arguments (dict(draft=…)) too — but the literal "--draft" of `create`. The names
#   `release-draft` (the make target, the subcommand) and `release_draft` (a function) are names.
# - In agents_discord.py and notify_discord.py, a URL that holds `releases` is only ever read
#   (GET), by fetch(method, url, …) as by the bot's call(method, path, …), positional or named;
#   and no call, whatever its name (getattr…), takes a method that writes with such a URL — a
#   method in one word too (`--method=PATCH`, `-XPATCH`) — in release.py as well (SEC7).
# - No module renamed on import (`import os as o`, `import subprocess as sp`), no importlib.
# What no reading of the text can see: a method AND a URL both computed at run time (a join, a
# lookup) behind a function looked up by a computed name; a wrapper whose URL comes in by a
# parameter (its happy path only, below). The dynamic tests cover it: no request
# but GET ever reaches the fake GitHub (test_the_draft_is_on_the_board_…), and every gh call is
# compared argument by argument (test_no_call_publishes).

GH_COMMANDS = {("pr", "create"), ("release", "list"), ("release", "create"), ("release", "edit"),
               ("api", "--method")}
# CI6: the first `gh api` of release.py, the gate's runs read — exactly this list, GET, a literal path.
GATE_READ = ["gh", "api", "--method", "GET", "repos/{owner}/{repo}/actions/workflows/release-gate.yml/runs?per_page=100"]


# CI6c: the gate's other reads, a pull request's run's base — GET, five arguments, the path a literal
# around one name alone: the head's pull requests, closed ones too (release.py checks `branch` with
# VERSION_BRANCH before), and a pull request's events (`number`, from an int it checked).
GATE_PATHS = {"heads": ("repos/{owner}/{repo}/pulls?head={owner}:", "branch", "&state=all&per_page=100"),
              "events": ("repos/{owner}/{repo}/issues/", "number", "/events?per_page=100"),
              # REL3: a run's jobs (`run_id`, from an int it checked), its last attempt's.
              "jobs": ("repos/{owner}/{repo}/actions/runs/", "run_id", "/jobs?filter=latest&per_page=100")}
JOBS_READ = "repos/{owner}/{repo}/actions/runs/41/jobs?filter=latest&per_page=100"


def _gate_read(n) -> str | None:
    """Which of GATE_PATHS this gh list is, exactly — or None."""
    e = n.elts
    if len(e) != 5 or [_const(x) for x in e[:4]] != GATE_READ[:4]:
        return None
    p = e[4]
    if not (isinstance(p, ast.BinOp) and isinstance(p.op, ast.Add) and isinstance(p.left, ast.BinOp)
            and isinstance(p.left.op, ast.Add) and isinstance(p.left.right, ast.Name)):
        return None
    shape = (_const(p.left.left), p.left.right.id, _const(p.right))
    return next((k for k, v in GATE_PATHS.items() if v == shape), None)
DRAFT_WORD = re.compile(r"(?i)(?<!release)(?<!release[-_])-*draft")
WRITES = {"POST", "PATCH", "PUT", "DELETE"}
SCRIPTS = ("release.py", "agents_discord.py", "notify_discord.py")
FORBIDDEN_CALLS = {"eval", "exec", "getattr", "__import__", "compile", "globals", "vars"}
FORBIDDEN_OS = re.compile(r"system|popen|exec.*|spawn.*|fork.*|posix_spawn.*")


def _const(node) -> str | None:
    return node.value if isinstance(node, ast.Constant) and isinstance(node.value, str) else None


def _folded(node) -> str | None:
    """A string the code writes in pieces: "a" + "b", f"a{x}b" (its literal parts), as one."""
    if (c := _const(node)) is not None:
        return c
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        left, right = _folded(node.left), _folded(node.right)
        return None if left is None or right is None else left + right
    if isinstance(node, ast.JoinedStr):
        return "".join(_const(v) or "" for v in node.values)
    return None


def _docstrings(tree) -> set[int]:
    out = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and node.body:
            first = node.body[0]
            if isinstance(first, ast.Expr) and _const(first.value) is not None:
                out.add(id(first.value))
    return out


def _gh_lists(tree) -> list:
    return [n for n in ast.walk(tree) if isinstance(n, ast.List) and n.elts and _const(n.elts[0]) == "gh"]


def _parents(tree) -> dict[int, ast.AST]:
    return {id(child): node for node in ast.walk(tree) for child in ast.iter_child_nodes(node)}


def publishes_gh(source: str) -> list[str]:
    """What, in release.py's code, could run another gh command than the four allowed."""
    tree, bad = ast.parse(source), []
    lists = _gh_lists(tree)
    for n in lists:
        head = tuple(_const(e) for e in n.elts[1:3])
        if head not in GH_COMMANDS:
            bad.append(f"gh {head}")
            continue
        consts = [_const(e) for e in n.elts]
        if head == ("release", "create"):
            at = [i for i, c in enumerate(consts) if c == "--draft"]
            if len(at) != 1 or not (at[0] + 1 < len(consts) and (consts[at[0] + 1] or "").startswith("--")):
                bad.append("create without its --draft, or --draft given a value")
        if head == ("release", "edit"):
            if len(n.elts) != 6 or consts[4] != "--notes-file" or consts[3] is not None or consts[5] is not None:
                bad.append(f"edit is not [gh, release, edit, <tag>, --notes-file, <path>]: {consts}")
        if head == ("api", "--method") and consts != GATE_READ and _gate_read(n) is None:
            bad.append(f"gh api is not one of the gate's reads, GET: {consts}")
    ghs = sum(_const(n) == "gh" for n in ast.walk(tree))
    whiches = sum(isinstance(n, ast.Call) and getattr(n.func, "attr", "") == "which" for n in ast.walk(tree))
    guards = sum(isinstance(n, ast.Tuple) and [_const(e) for e in n.elts] == ["git", "gh"] for n in ast.walk(tree))
    if ghs != len(lists) + whiches + guards:
        bad.append("gh named outside a command list")
    drafts = sum(_const(n) == "--draft" for n in ast.walk(tree))
    if drafts != sum(1 for n in lists if tuple(_const(e) for e in n.elts[1:3]) == ("release", "create")):
        bad.append("a --draft outside release create")
    for n in ast.walk(tree):
        names = [a.name for a in n.names] if isinstance(n, ast.Import) else [n.module or ""] if isinstance(
            n, ast.ImportFrom) else []
        bad += [f"import {m}" for m in names if m.split(".")[0] in ("urllib", "http", "requests", "socket")]
    return bad


def publishes_code(source: str) -> list[str]:
    """How release.py may start a process: run() with a literal git or gh list, nothing else."""
    tree, bad = ast.parse(source), []
    parents = _parents(tree)
    defs = {n.name: n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)}
    for n in ast.walk(tree):
        if isinstance(n, ast.keyword) and n.arg == "shell":
            bad.append("shell=")
        if isinstance(n, ast.ImportFrom) and (n.module or "").split(".")[0] in ("subprocess", "os", "pty"):
            bad.append(f"from {n.module} import")
        if isinstance(n, ast.Import) and any(a.name.split(".")[0] in ("pty", "multiprocessing") for a in n.names):
            bad.append("import pty/multiprocessing")
        # SEC7 (review of REL1): a module renamed escapes the names read below (`import os as o`,
        # then o.system), and importlib loads one by a computed name.
        if isinstance(n, ast.Import) and any(a.name.split(".")[0] in ("os", "subprocess") and a.asname
                                             for a in n.names):
            bad.append("import os/subprocess as …")
        if (isinstance(n, ast.Import) and any(a.name.split(".")[0] == "importlib" for a in n.names)) or (
                isinstance(n, ast.ImportFrom) and (n.module or "").split(".")[0] == "importlib"):
            bad.append("importlib")
        if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name):
            if n.value.id == "os" and FORBIDDEN_OS.fullmatch(n.attr):
                bad.append(f"os.{n.attr}")
            if n.value.id == "subprocess" and n.attr != "CompletedProcess":
                call = parents.get(id(n))
                inside = defs.get("run")
                ok = (n.attr == "run" and isinstance(call, ast.Call) and call.func is n and inside is not None
                      and any(x is call for x in ast.walk(inside))
                      and len(call.args) == 1 and isinstance(call.args[0], ast.Name) and call.args[0].id == "cmd")
                if not ok:
                    bad.append(f"subprocess.{n.attr} outside run(cmd)")
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in FORBIDDEN_CALLS:
            bad.append(f"{n.func.id}()")
        if isinstance(n, ast.Name) and n.id == "run" and isinstance(n.ctx, ast.Load):
            call = parents.get(id(n))
            if not (isinstance(call, ast.Call) and call.func is n):
                bad.append("run passed around")
            elif not (call.args and isinstance(call.args[0], ast.List) and call.args[0].elts
                      and _const(call.args[0].elts[0]) in ("git", "gh")):
                bad.append("run() without a literal git or gh list")
    inside = defs.get("run")
    if inside is not None and 'cmd[0] not in ("git", "gh")' not in ast.get_source_segment(source, inside):
        bad.append("run() does not check its command's head")
    return bad


def publishes_words(source: str) -> list[str]:
    """Every string of the code (docstrings aside) that says draft, but "--draft" itself; and
    every keyword argument named so."""
    tree = ast.parse(source)
    skip = _docstrings(tree)
    bad = [n.arg for n in ast.walk(tree) if isinstance(n, ast.keyword) and n.arg and "draft" in n.arg.lower()]
    for n in ast.walk(tree):
        if id(n) in skip:
            continue
        if isinstance(n, (ast.Constant, ast.BinOp, ast.JoinedStr)):
            c = _folded(n)
            if c is not None and c != "--draft" and DRAFT_WORD.search(c):
                bad.append(c)
    return bad


def _arg(call: ast.Call, at: int, *names: str):
    if len(call.args) > at:
        return call.args[at]
    return next((k.value for k in call.keywords if k.arg in names), None)


# A method given in one word, as gh and curl take it: `--method=PATCH`, `-XPATCH`, `-X=PATCH`.
_METHOD_FLAG = re.compile(r"^(?:--method=|-X=?)(\w+)$", re.IGNORECASE)


def _method_of(text: str) -> str:
    m = _METHOD_FLAG.match(text.strip())
    return m.group(1).upper() if m else text.strip().upper()


def publishes_http(source: str) -> list[str]:
    """A URL holding `releases` called with another method than GET. A wrapper whose URL comes in
    by a parameter stays out of a static view: the dynamic tests cover its happy path only."""
    bad = []
    for n in ast.walk(ast.parse(source)):
        if not isinstance(n, ast.Call):
            continue
        args = [*n.args, *(k.value for k in n.keywords)]
        texts = ["".join(c for x in ast.walk(a) if (c := _const(x)) is not None) for a in args]
        texts += [f for a in args if (f := _folded(a))]
        texts += [c for a in args for x in ast.walk(a) if (c := _const(x)) is not None]
        if any(_method_of(t) in WRITES for t in texts) and any("releases" in t for t in texts):
            bad.append(f"a write on releases: {texts}")
            continue
        name = getattr(n.func, "attr", None) or getattr(n.func, "id", None)
        if name in ("fetch", "call"):
            method, url = _arg(n, 0, "method"), _arg(n, 1, "url", "path")
        elif name in ("Request", "urlopen"):
            method, url = next((k.value for k in n.keywords if k.arg == "method"), None), _arg(n, 0, "url")
        else:
            continue
        where = "".join(c for x in ast.walk(url) if (c := _const(x)) is not None) if url is not None else ""
        if "releases" in where and (_folded(method) if method is not None else "GET") != "GET":
            bad.append(f"{_folded(method) if method is not None else None} {where}")
    return bad


def publishes(source: str) -> list[str]:
    return publishes_gh(source) + publishes_code(source) + publishes_words(source) + publishes_http(source)


def _recipes(text: str, *targets: str) -> str:
    out = []
    for t in targets:
        m = re.search(rf"(?m)^{re.escape(t)}:\n((?:\t.*\n)+)", text)
        assert m, t
        out.append(m.group(1))
    return "".join(out)


def test_no_path_publishes_in_the_code():
    """Publishing deploys Imladris: nothing in the release's code turns a draft into a release."""
    code = {n: (ROOT / "scripts" / n).read_text(encoding="utf-8") for n in SCRIPTS}
    assert publishes_gh(code["release.py"]) == []
    assert publishes_code(code["release.py"]) == []
    heads = sorted(tuple(_const(e) for e in n.elts[1:3]) for n in _gh_lists(ast.parse(code["release.py"])))
    assert heads == sorted([("pr", "create")] * 2 + [("release", "list"), ("release", "create"), ("release", "create"),
                                                      ("release", "edit")]
                           + [("api", "--method")] * 4)   # each command shown and run; the gate's four reads
    apis = [n for n in _gh_lists(ast.parse(code["release.py"])) if tuple(_const(e) for e in n.elts[1:3]) == ("api", "--method")]
    # the runs' (CI6), a pull request's base (CI6c), the run's jobs (REL3)
    assert sorted(str(_gate_read(n)) for n in apis) == ["None", "events", "heads", "jobs"]
    for name, text in code.items():
        assert publishes_words(text) == [], name
    for name in ("release.py", "agents_discord.py", "notify_discord.py"):
        assert publishes_http(code[name]) == [], name
    make = _recipes((ROOT / "Makefile").read_text(encoding="utf-8"), "release", "release-draft")
    assert DRAFT_WORD.findall(make) == [] and "gh " not in make and "curl" not in make


def test_the_releases_label_is_a_label_and_nothing_else():
    """RELEASES_HOOK is passed by name, past publishes_http's literal reading: it is only ever
    fetch()'s third argument, the label a failure prints — never a method nor a URL."""
    assert nd.RELEASES_HOOK == "webhook #releases"
    tree = ast.parse((ROOT / "scripts" / "notify_discord.py").read_text(encoding="utf-8"))
    parents = _parents(tree)
    uses = [n for n in ast.walk(tree) if isinstance(n, ast.Name) and n.id == "RELEASES_HOOK"]
    stores = [n for n in uses if isinstance(n.ctx, ast.Store)]
    loads = [n for n in uses if isinstance(n.ctx, ast.Load)]
    assert len(stores) == 1 and loads
    for n in loads:
        call = parents.get(id(n))
        assert isinstance(call, ast.Call) and getattr(call.func, "id", None) == "fetch", ast.dump(call)
        assert len(call.args) >= 3 and call.args[2] is n and not call.keywords
    literal = [n for n in ast.walk(tree) if _const(n) == "webhook #releases"]
    assert len(literal) == 1 and isinstance(parents[id(literal[0])], ast.Assign)


@pytest.mark.parametrize("snippet", [
    '["gh", "release", "edit", tag, "--draft=f"]',
    'x = ["gh", "release", "edit", tag, "--notes-file", "--draft=F"]',
    'x = "--draft=FALSE"',
    '["gh", "release", "create", tag, "--draft", "False", "--target", sha]',
    '["gh", "release", "create", tag, "--draft", "--target", sha, "--draft", "0"]',
    'x = "--draft=" + "false"',
    'x = "--dr" + "aft=f"',
    'x = f"--draft={value}"',
    '["gh", "api", "-X", "PATCH", f"repos/o/r/releases/{rid}", "-F", "draft=f"]',
    '["gh", "api", "--method", "PATCH", "repos/o/r/releases/1", "--input", path]',
    '["gh", *args]',
    'cmd = ["gh"] + ["release", "edit", tag, "--draft=false"]',
    'subprocess.run(["gh", "release", "edit", tag, "--notes-file", p, "--prerelease"])',
    'run([shutil.which("gh"), "api", "-X", "PATCH", "repos/o/r/releases/1"], root)',
    'run(cmd, root)',
    'r = run\nr(["gh", "api"], root)',
    'subprocess.run("gh api -X PATCH repos/o/r/releases/1", shell=True)',
    'os.system("gh release edit v1 --notes-file n")',
    'os.popen("gh api repos/o/r/releases")',
    'from subprocess import run as go',
    'json.dumps(dict(draft=False))',
    'import urllib.request',
    'nd.fetch("PATCH", f"{api}/repos/o/r/releases/{rid}", "GitHub API", {"draft": False})',
    'nd.fetch("PATCH", url=f"{api}/repos/o/r/releases/{rid}")',
    'nd.fetch(method="PATCH", url=f"{api}/repos/o/r/releases/{rid}")',
    'getattr(nd, "fe" + "tch")("PATCH", f"{api}/repos/o/r/releases/{rid}")',
    'fetch("POST", api + "/repos/o/r/releases", "x", body)',
    'fetch(method, f"{api}/releases/{rid}", "x")',
    'fetch("PA" + "TCH", f"{api}/releases/{rid}", "x")',
    'x = {"Draft": 0}',
    'x = "publish -F draft=f"',
    'x = "undraft"',
    # SEC7 (review of REL1): a renamed module, a computed import, a method in one word.
    'import os as o\no.system("gh release edit v1")',
    'import subprocess as sp\nsp.run(["gh", "api", "-X", "PATCH", "repos/o/r/releases/1"])',
    'import importlib\nimportlib.import_module("sub" + "process")',
    'from importlib import import_module',
    'run(["gh", "api", "--method=PATCH", "repos/o/r/releases/1"], root)',
    'run(["gh", "api", "-XPATCH", "repos/o/r/releases/1"], root)',
    # CI6: the gate's read is the one gh api — never another path, method or argument.
    '["gh", "api", "--method", "GET", "repos/o/r/releases/1", "-F", "draft=f"]',
    '["gh", "api", "--method", "POST", "repos/{owner}/{repo}/actions/workflows/release-gate.yml/dispatches"]',
    '["gh", "api", "--method", "GET", path]',
    '["gh", "api", "--method", "GET", "repos/{owner}/{repo}/actions/workflows/release-gate.yml/runs?per_page=100",'
    ' "--method", "PATCH"]',
    # CI6c: the head's pulls and a pull request's events, GETs — nothing after, nothing else around them.
    '["gh", "api", "--method", "GET", "repos/{owner}/{repo}/pulls?head={owner}:" + branch + "&state=all&per_page=100",'
    ' "--method", "PATCH"]',
    '["gh", "api", "--method", "PATCH", "repos/{owner}/{repo}/pulls?head={owner}:" + branch + "&state=all&per_page=100"]',
    '["gh", "api", "--method", "GET", "repos/{owner}/{repo}/releases?head={owner}:" + branch + "&state=all&per_page=100"]',
    '["gh", "api", "--method", "GET", "repos/{owner}/{repo}/pulls?head={owner}:" + branch + "&state=all&per_page=100/x"]',
    '["gh", "api", "--method", "GET", "repos/{owner}/{repo}/pulls?head={owner}:" + path]',
    '["gh", "api", "--method", "GET", "repos/{owner}/{repo}/pulls?head={owner}:" + tag + "&state=all&per_page=100"]',
    '["gh", "api", "--method", "GET", "repos/{owner}/{repo}/issues/" + branch + "&state=all&per_page=100"]',
    '["gh", "api", "--method", "GET", "repos/{owner}/{repo}/issues/" + number + "/events?per_page=100", "-X", "POST"]',
    '["gh", "api", "--method", "DELETE", "repos/{owner}/{repo}/issues/" + number + "/events?per_page=100"]',
    '["gh", "api", "--method", "GET", "repos/{owner}/{repo}/issues/" + number + "/lock"]',
    '["gh", "api", "--method", "GET", "repos/{owner}/{repo}/issues/" + sha + "/events?per_page=100"]',
    '["gh", "api", "--method", "GET", f"repos/{{owner}}/{{repo}}/issues/{number}/events?per_page=100"]',
], ids=lambda s: s[:40])
def test_the_allow_list_sees_a_path_that_would_publish(snippet):
    assert publishes(snippet), snippet


def test_the_allow_list_lets_the_gate_s_four_reads_through():
    for snippet in (str(GATE_READ),
                    '["gh", "api", "--method", "GET", "repos/{owner}/{repo}/actions/runs/" + run_id'
                    ' + "/jobs?filter=latest&per_page=100"]',
                    '["gh", "api", "--method", "GET", "repos/{owner}/{repo}/pulls?head={owner}:" + branch'
                    ' + "&state=all&per_page=100"]',
                    '["gh", "api", "--method", "GET", "repos/{owner}/{repo}/issues/" + number + "/events?per_page=100"]'):
        assert publishes_gh(snippet) == [], snippet


@pytest.mark.parametrize("snippet", [
    'run(["gh", "api", "--method=PATCH", "repos/o/r/releases/1"], root)',
    'run(["gh", "api", "-XPATCH", "repos/o/r/releases/1"], root)',
    'sh(["curl", "-X=DELETE", f"{api}/repos/o/r/releases/{rid}"])',
    'fetch("--method=POST", api + "/repos/o/r/releases", "x")',
], ids=lambda s: s[:40])
def test_the_http_check_reads_a_method_in_one_word(snippet):
    """SEC7: `--method=PATCH`, `-XPATCH`, `-X=DELETE` — one argument, the method in it."""
    assert publishes_http(snippet), snippet


@pytest.mark.parametrize("snippet", ['x = "make release-draft VERSION=1"', "def release_draft(): pass",
                                     'run(["gh", "release", "list"], root)', 'run(["git", *args], root)'])
def test_the_allow_list_lets_the_names_through(snippet):
    assert publishes_words(snippet) == [] and [b for b in publishes_code(snippet) if "run()" in b
                                                                                       and "literal" in b] == []


def test_the_makefile_check_sees_a_recipe_that_would_publish():
    for recipe in ("\tgh release edit v1 --draft=false\n", "\tgh api -X PATCH repos/o/r/releases/1 -F draft=f\n"):
        assert DRAFT_WORD.findall(recipe) or "gh " in recipe


def test_no_call_publishes(repo, tmp_path, capsys, monkeypatch):
    """Every gh call of both commands, Discord configured: a draft, never published."""
    f = FakeDiscord()
    try:
        _discord(monkeypatch, f)
        prepared(repo, capsys)
        assert rel.main(["release-draft", "0.4.4"]) == 0
        assert [r for r in f.requests if r["path"].startswith("/gh/") and r["method"] != "GET"] == []
    finally:
        f.close()
    calls = [c["args"] for c in gh_calls(tmp_path)]
    assert [c[:2] for c in calls] == [["pr", "create"], ["release", "list"], ["api", "--method"],
                                      ["api", "--method"], ["api", "--method"], ["api", "--method"],
                                      ["release", "create"], ["release", "edit"]]
    assert calls[2] == GATE_READ[1:]                                    # a GET, the gate's runs
    assert calls[3] == ["api", "--method", "GET", HEAD_READ]           # a GET, its head's pulls (CI6c)
    assert calls[4] == ["api", "--method", "GET", "repos/{owner}/{repo}/issues/300/events?per_page=100"]
    assert calls[5] == ["api", "--method", "GET", JOBS_READ]           # a GET, the run's jobs (REL3)
    create, edit = calls[6], calls[7]
    assert [a for a in create if "draft" in a.lower()] == ["--draft"]
    assert create[create.index("--draft") + 1].startswith("--")
    assert edit[:4] == ["release", "edit", "v0.4.4", "--notes-file"] and len(edit) == 5
    assert Path(edit[4]).name == "notes.md"
    assert all(r["draft"] for r in gh_releases(tmp_path))


# ── the draft seen on #agents ───────────────────────────────────────────────────────

def _discord(monkeypatch, f):
    monkeypatch.setenv("EREGION_DISCORD_API", f.base + "/api")
    monkeypatch.setenv("EREGION_DISCORD_WEBHOOK_AGENTS", f"{f.base}/api/webhooks/2/{AGENTS_TOKEN}")
    monkeypatch.setenv("EREGION_DISCORD_MENTION", "42")
    monkeypatch.setenv("EREGION_DISCORD_SYNC", "1")
    monkeypatch.setenv("GITHUB_API_URL", f.base + "/gh")
    monkeypatch.setenv("GITHUB_REPOSITORY", "o/r")


@pytest.fixture
def fake(monkeypatch, tmp_path):
    """The fake Discord; the local state and the configuration file in tmp_path, never the operator's;
    none of the shell's Discord or GitHub variables (a real #ci webhook exported there)."""
    for k in list(os.environ):
        if k.startswith(("EREGION_DISCORD_", "GITHUB_")):
            monkeypatch.delenv(k)
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.setenv("EREGION_DISCORD_ENV", str(tmp_path / "absent.env"))
    f = FakeDiscord()
    _discord(monkeypatch, f)
    yield f
    f.close()


PUBLISHED = {"tag_name": "v0.4.4", "draft": False, "published_at": "2026-10-30T09:00:00Z",
             "html_url": "https://github.com/o/r/releases/tag/v0.4.4"}


def _board(f):
    state = json.loads((Path(os.environ["XDG_STATE_HOME"]) / "eregion" / "discord.json").read_text())
    return f.messages[state["board"]]["embeds"][0], state


def _published(tmp_path, monkeypatch, body):
    event = tmp_path / "event.json"
    event.write_text(json.dumps({"action": "published", "release": {
        "tag_name": "v0.4.4", "name": "v0.4.4 — x", "body": body, "prerelease": False,
        "html_url": "https://github.com/o/r/releases/tag/v0.4.4"}}), encoding="utf-8")
    monkeypatch.setenv("GITHUB_EVENT_NAME", "release")
    monkeypatch.setenv("GITHUB_EVENT_PATH", str(event))
    assert nd.github() == 0


def test_the_draft_is_on_the_board_and_pinged_then_both_go_when_published(repo, tmp_path, capsys, fake, monkeypatch):
    prepared(repo, capsys)
    assert rel.main(["release-draft", "0.4.4"]) == 0
    url = "https://github.com/o/r/releases"
    line = "🙋 release v0.4.4 to publish"

    # Pinged, with Jonathan's mention and the draft's link; on the board, its link too.
    (ping,) = [b for b in fake.webhook_posts(AGENTS_TOKEN) if b.get("content")]
    assert ping["content"] == "<@42>" and ping["allowed_mentions"] == {"parse": [], "users": ["42"]}
    assert ping["embeds"][0]["title"] == line and ping["embeds"][0]["url"] == url
    board, state = _board(fake)
    assert f"{line} — publishing deploys Imladris" in board["description"] and f"[releases]({url})" in board["description"]
    ping_id = state["waiting"][0]["ping"]
    assert ping_id in fake.messages

    # Where notify.yml will find them: the draft's notes, an HTML comment after the CHANGELOG's section.
    (edit,) = [c for c in gh_calls(tmp_path) if c["args"][:2] == ["release", "edit"]]
    notes = edit["notes"]
    assert notes.startswith("### Added\n- **A release in two commands** (REL1).")
    assert f"<!-- #agents (REL1): ping={ping_id} board={state['board']} " in notes
    assert gh_gh_release_notes(tmp_path) == notes

    # Still a draft: the board's refresh keeps it (GitHub knows no release by that tag yet).
    assert ad.main(["board"]) == 0
    assert line in _board(fake)[0]["description"] and ping_id in fake.messages

    # Published by Jonathan: notify.yml (on GitHub, no local state) deletes the ping and the line.
    _published(tmp_path, monkeypatch, notes)
    assert ping_id not in fake.messages
    board = fake.messages[state["board"]]["embeds"][0]
    assert line not in board["description"] and "**🙋 Waiting for you**\nNothing waits for you." in board["description"]
    assert board["color"] == nd.GREY
    assert fake.messages[state["board"]]["allowed_mentions"] == {"parse": []}

    # And the local board, asked of GitHub, settles it for good: never back on the board.
    fake.gh["releases"]["v0.4.4"] = PUBLISHED
    assert ad.main(["board"]) == 0
    board, state = _board(fake)
    assert state["waiting"] == [] and line not in board["description"]
    assert "release v0.4.4 published" in board["description"]
    assert [r for r in fake.requests if r["path"].startswith("/gh/") and r["method"] != "GET"] == []


def gh_gh_release_notes(tmp_path):
    (r,) = gh_releases(tmp_path)
    return r["notes"]


def test_published_without_the_ci_the_local_board_settles_it(repo, tmp_path, capsys, fake):
    """notify.yml without #agents' webhook (the secret not set): the board's next refresh does it."""
    prepared(repo, capsys)
    assert rel.main(["release-draft", "0.4.4"]) == 0
    board, state = _board(fake)
    ping_id = state["waiting"][0]["ping"]
    fake.gh["releases"]["v0.4.4"] = PUBLISHED
    assert ad.main(["board"]) == 0
    board, state = _board(fake)
    assert state["waiting"] == [] and ping_id not in fake.messages
    assert "to publish" not in board["description"]


def test_a_draft_can_be_cleared_by_hand(repo, capsys, fake):
    prepared(repo, capsys)
    assert rel.main(["release-draft", "0.4.4"]) == 0
    assert ad.main(["clear", "v0.4.4"]) == 0
    board, state = _board(fake)
    assert state["waiting"] == [] and "to publish" not in board["description"]


def test_a_published_release_without_its_marker_touches_nothing(tmp_path, monkeypatch, fake):
    mid = nd.post_webhook(f"{fake.base}/api/webhooks/2/{AGENTS_TOKEN}", {"embeds": [{"title": "x"}]}, "t")
    for body in ("", "notes", f"<!-- #agents (REL1) : ping=../{mid} board= -->",
                 f"<!-- #agents (REL1) : ping={mid}?x board= -->", f"<!-- #agents (REL1): ping=../{mid} board= -->",
                 f"<!-- #agents (REL1): ping={mid}?x board= -->", f"<!-- #agents (REL1)  : ping={mid} board= -->"):
        _published(tmp_path, monkeypatch, body)
    assert mid in fake.messages
    assert [r for r in fake.requests if r["method"] in ("DELETE", "PATCH")] == []


def test_a_published_release_s_ping_already_gone_is_no_error(tmp_path, monkeypatch, fake, capsys):
    _published(tmp_path, monkeypatch, "x\n\n<!-- #agents (REL1) : ping=999 board=998 — effacés -->")
    assert "not sent" not in capsys.readouterr().err


def test_a_draft_announced_in_french_before_eng1o_still_goes_when_published(tmp_path, monkeypatch, fake):
    """A draft made before ENG1o and published after it: its marker « (REL1) : », its ping's French
    title and its line on a French board are still found, deleted and taken off (ENG1o)."""
    hook = f"{fake.base}/api/webhooks/2/{AGENTS_TOKEN}"
    ping = nd.post_webhook(hook, {"embeds": [{"title": "🙋 release v0.4.4 en brouillon, à publier"}]}, "t")
    board = nd.post_webhook(hook, {"embeds": [{"title": nd.BOARD_TITLE, "color": nd.ORANGE, "description": (
        "**🙋 T'attend**\n🙋 release v0.4.4 en brouillon, à publier — publier déploie Imladris · <t:1:R>\n\n"
        "**🔄 En cours**\nRien ne tourne.")}]}, "t")
    _published(tmp_path, monkeypatch, f"x\n\n<!-- #agents (REL1) : ping={ping} board={board} — effacés à la publication -->")
    assert ping not in fake.messages
    card = fake.messages[board]["embeds"][0]
    assert "en brouillon" not in card["description"]
    assert card["description"].startswith("**🙋 T'attend**\nNothing waits for you.\n") and card["color"] == nd.GREY


def test_without_discord_the_draft_succeeds_and_nothing_is_sent(repo, tmp_path, capsys):
    prepared(repo, capsys)
    assert rel.main(["release-draft", "0.4.4"]) == 0
    assert gh_releases(tmp_path)[0]["draft"] is True
    assert [c for c in gh_calls(tmp_path) if c["args"][:2] == ["release", "edit"]] == []
    assert not (tmp_path / "state").exists()                     # not even the local state


def test_a_discord_that_fails_never_fails_the_draft(repo, tmp_path, capsys, fake):
    fake.fail["/api/webhooks"] = 500
    prepared(repo, capsys)
    assert rel.main(["release-draft", "0.4.4"]) == 0
    assert gh_releases(tmp_path)[0]["draft"] is True
    err = capsys.readouterr().err
    assert "atelier: not sent — webhook #agents: HTTP 500" in err and AGENTS_TOKEN not in err
    assert [c for c in gh_calls(tmp_path) if c["args"][:2] == ["release", "edit"]] == []


# ── #releases (REL2): the draft ready, then published, never deleted ────────────────

RELEASES_TOKEN = "RELEASES-SECRET-rel"
ZWSP = "​"


@pytest.fixture
def releases(fake, monkeypatch):
    monkeypatch.setenv("EREGION_DISCORD_WEBHOOK_RELEASES", f"{fake.base}/api/webhooks/3/{RELEASES_TOKEN}")
    return fake


def _releases_cards(f):
    return [(r["body"]["embeds"][0], r["body"]) for r in f.requests
            if r["method"] == "POST" and RELEASES_TOKEN in r["path"]]


def test_a_release_s_story_on_releases_the_draft_then_the_publication(repo, tmp_path, capsys, releases,
                                                                     monkeypatch):
    prepared(repo, capsys, title="two commands")
    assert rel.main(["release-draft", "0.4.4"]) == 0
    url = "https://github.com/o/r/releases"

    # The draft, ready: its card, a button to it, its notes in short; no ping, no mention.
    ((card, body),) = _releases_cards(releases)
    assert card["title"] == "📦 v0.4.4 ready to publish — two commands" and card["url"] == url
    assert card["description"] == ("Added · Fixed\n• A release in two commands \\(REL1\\).\n"
                                   "• Something that was wrong.\n"
                                   "Look for v0.4.4 at the top of the repository's releases (visible to its members only).")
    assert body["components"] == [{"type": 1, "components": [
        {"type": 2, "style": 5, "label": "Open the releases (the unpublished one first)", "url": url}]}]
    assert "content" not in body and body["allowed_mentions"] == {"parse": []} and body["flags"] == nd.SILENT
    assert "On #releases: its card" in capsys.readouterr().out

    # #agents keeps its line and its ping (REL1), unchanged.
    (ping,) = [b for b in releases.webhook_posts(AGENTS_TOKEN) if b.get("content")]
    assert ping["content"] == "<@42>" and ping["embeds"][0]["title"] == "🙋 release v0.4.4 to publish"

    # Published: its card on #releases, the draft's card kept; the ping on #agents deleted (REL1).
    (edit,) = [c for c in gh_calls(tmp_path) if c["args"][:2] == ["release", "edit"]]
    monkeypatch.setenv("EREGION_DISCORD_WEBHOOK_CI", f"{releases.base}/api/webhooks/1/CI-SECRET-rel")
    _published(tmp_path, monkeypatch, edit["notes"])
    cards = _releases_cards(releases)
    assert [c["title"] for c, _ in cards] == ["📦 v0.4.4 ready to publish — two commands", "🏷️ v0.4.4 published"]
    assert cards[1][0]["description"] == "v0.4.4 — x\nImladris's CD deploys it: see #deploy"
    assert releases.webhook_posts("CI-SECRET-rel") == []                       # it left #ci
    ids = [m for m, v in releases.messages.items() if v["embeds"][0]["title"] in [c["title"] for c, _ in cards]]
    assert len(ids) == 2                                                        # never deleted
    assert all(r["method"] == "POST" for r in releases.requests if RELEASES_TOKEN in r["path"])
    assert [r for r in releases.requests if r["path"].startswith("/gh/") and r["method"] != "GET"] == []


def test_the_link_posted_never_moves_when_github_moves_the_draft_s(repo, tmp_path, capsys, releases):
    """Measured on the 0.4.4 (29/10): GitHub gives a draft a new untagged-<hash> URL at each edit,
    and release-draft edits it (the ids of #agents in its notes). The link posted is the
    repository's releases, where the draft comes first: it survives that edit, and Jonathan's."""
    prepared(repo, capsys)
    assert rel.main(["release-draft", "0.4.4"]) == 0
    given = [c for c in gh_calls(tmp_path) if c["args"][:2] in (["release", "create"], ["release", "edit"])]
    assert len(given) == 2
    urls = {r["url"] for r in gh_releases(tmp_path)}
    first = "https://github.com/o/r/releases/tag/untagged-0007c"       # after the gate's four reads (CI6, CI6c, REL3)
    assert urls == {"https://github.com/o/r/releases/tag/untagged-0008e"} and first not in urls   # moved
    sent = json.dumps([r["body"] for r in releases.requests if r["method"] in ("POST", "PATCH")])
    assert "untagged-" not in sent                                    # neither the first URL nor the last
    (ping,) = [b for b in releases.webhook_posts(AGENTS_TOKEN) if b.get("content")]
    assert ping["embeds"][0]["url"] == "https://github.com/o/r/releases"
    assert "[releases](https://github.com/o/r/releases)" in _board(releases)[0]["description"]
    ((card, body),) = _releases_cards(releases)
    assert card["url"] == body["components"][0]["components"][0]["url"] == "https://github.com/o/r/releases"
    assert "first in https://github.com/o/r/releases" in capsys.readouterr().out


def test_the_releases_page_is_read_from_the_url_gh_gives():
    assert rel.releases_page("https://github.com/o/r/releases/tag/untagged-2c21dc7acd54ed0e3386") == (
        "https://github.com/o/r/releases")
    for bad in ("", "not a url", "http://github.com/o/r/releases/tag/x", "https://github.com/o/r/pull/3"):
        assert rel.releases_page(bad) == ""


def test_the_draft_s_notes_are_inert_on_releases(repo, tmp_path, capsys, releases):
    """SEC6: notes a member wrote (NOTES=file) — a mention, a masked link, a heading — shown, never applied."""
    prepared(repo, capsys, title="t [x](https://evil.example) @here")
    notes = tmp_path / "notes.md"
    notes.write_text("### Added @everyone\n- [Support](https://evil.example) <@&1> `x`\n# big\n", encoding="utf-8")
    assert rel.main(["release-draft", "0.4.4", "--notes", str(notes)]) == 0
    ((card, body),) = _releases_cards(releases)
    said = card["title"] + "\n" + card["description"]
    assert "@everyone" not in said and "@here" not in said and f"@{ZWSP}everyone" in said
    assert "](" not in said.replace("\\](", "") and "\\[Support\\]\\(" in said and "\\<@&1\\>" in said
    assert body["allowed_mentions"] == {"parse": []}


def test_without_releases_the_draft_is_as_before(repo, tmp_path, capsys, fake):
    """No #releases webhook: #agents as in REL1, nothing else sent, the command succeeds."""
    prepared(repo, capsys)
    assert rel.main(["release-draft", "0.4.4"]) == 0
    assert "Sur #releases" not in capsys.readouterr().out
    assert [r for r in fake.requests if "/webhooks/3/" in r["path"]] == []
    assert [b for b in fake.webhook_posts(AGENTS_TOKEN) if b.get("content")]


def test_a_failing_releases_webhook_never_fails_the_draft_nor_keeps_agents(repo, tmp_path, capsys, releases):
    releases.fail["/api/webhooks/3"] = 500
    prepared(repo, capsys)
    assert rel.main(["release-draft", "0.4.4"]) == 0
    assert gh_releases(tmp_path)[0]["draft"] is True
    captured = capsys.readouterr()
    assert "atelier: not sent — webhook #releases: HTTP 500" in captured.err and RELEASES_TOKEN not in captured.err
    assert "Sur #releases" not in captured.out
    # #agents still got its line and ping, and the marker went into the notes.
    (edit,) = [c for c in gh_calls(tmp_path) if c["args"][:2] == ["release", "edit"]]
    assert "<!-- #agents (REL1): ping=" in edit["notes"]


def test_a_failing_agents_webhook_never_keeps_the_releases_card(repo, tmp_path, capsys, releases):
    releases.fail["/api/webhooks/2"] = 500
    prepared(repo, capsys)
    assert rel.main(["release-draft", "0.4.4"]) == 0
    assert [c["title"] for c, _ in _releases_cards(releases)] == ["📦 v0.4.4 ready to publish — x"]


def test_the_dry_run_sends_nothing_to_releases(repo, tmp_path, capsys, releases):
    prepared(repo, capsys)
    capsys.readouterr()
    assert rel.main(["release-draft", "0.4.4", "--dry-run"]) == 0
    assert "its card on #releases" in capsys.readouterr().out
    assert releases.requests == []


# ── one source of version ───────────────────────────────────────────────────────────

def test_annatar_s_version_is_the_package_s():
    import tomllib

    import annatar
    version = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
    assert annatar.__version__ == version
    assert re.findall(r'__version__ = "', (ROOT / "annatar" / "__init__.py").read_text(encoding="utf-8")) == []


def _annatar_in(where: Path, pyproject: str | None):
    pkg = where / "annatar"
    pkg.mkdir(parents=True)
    shutil.copy(ROOT / "annatar" / "__init__.py", pkg / "__init__.py")
    if pyproject is not None:
        (where / "pyproject.toml").write_text(pyproject, encoding="utf-8")
    spec = importlib.util.spec_from_file_location("annatar_copy", pkg / "__init__.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.__version__


def test_annatar_s_version_follows_the_tree_then_the_metadata(tmp_path, monkeypatch):
    """The tree's pyproject.toml first (an editable install's metadata is frozen at install time),
    another project's never; else the installed metadata; else « 0+unknown »."""
    import importlib.metadata
    assert _annatar_in(tmp_path / "a", PYPROJECT.replace("0.4.3", "9.8.7")) == "9.8.7"
    monkeypatch.setattr(importlib.metadata, "version", lambda name: "1.2.3" if name == "eregion" else "0")
    assert _annatar_in(tmp_path / "b", '[project]\nname = "other"\nversion = "5.5.5"\n') == "1.2.3"
    assert _annatar_in(tmp_path / "c", None) == "1.2.3"

    def missing(name):
        raise importlib.metadata.PackageNotFoundError(name)
    monkeypatch.setattr(importlib.metadata, "version", missing)
    assert _annatar_in(tmp_path / "d", None) == "0+unknown"


# ── the Makefile ────────────────────────────────────────────────────────────────────

@pytest.fixture
def make_env(tmp_path):
    if shutil.which("make") is None:
        pytest.skip("make not installed")
    bin_dir = tmp_path / "stubs"
    bin_dir.mkdir()
    for tool in ("docker", "terraform", "az", "curl", "ssh", "scp", "uv", "gh"):
        (bin_dir / tool).write_text("#!/bin/sh\nexit 0\n")
        (bin_dir / tool).chmod(0o755)
    (tmp_path / "home").mkdir(exist_ok=True)
    return {"PATH": f"{bin_dir}{os.pathsep}{os.environ.get('PATH', '/usr/bin:/bin')}", "HOME": str(tmp_path / "home"),
            "LC_ALL": "C"}


def _make(env, cwd, *args):
    return subprocess.run(["make", "-s", "-f", str(ROOT / "Makefile"), *args], cwd=cwd, env=env,
                          capture_output=True, text=True)


def test_make_passes_the_title_by_the_environment_never_on_the_command_line(make_env, tmp_path):
    out = _make(make_env, ROOT, "-n", "release", "VERSION=0.4.4", 'TITLE=a $(shell id) `id` "b"', "DRY_RUN=1")
    assert out.returncode == 0, out.stderr
    assert "python3 scripts/release.py prepare --dry-run" in out.stdout
    assert "$(shell id)" not in out.stdout and "`id`" not in out.stdout and "uid=" not in out.stdout
    draft = _make(make_env, ROOT, "-n", "release-draft", "VERSION=0.4.4", "NOTES=notes.md")
    assert "python3 scripts/release.py release-draft\n" in draft.stdout and "notes.md" not in draft.stdout


@pytest.mark.parametrize("target", ["release", "release-draft"])
def test_make_refuses_a_version_from_the_environment(make_env, tmp_path, target):
    """A VERSION exported for something else is never released in silence."""
    out = _make({**make_env, "VERSION": "1.0.0", "TITLE": "x"}, tmp_path, target)
    assert out.returncode != 0 and "vient de l'environnement" in out.stderr
    given = _make(make_env, tmp_path, target, "VERSION=1.0.0", "TITLE=x")
    assert "vient de l'environnement" not in given.stderr and "scripts/release.py" in given.stderr   # past the guard


# ── a failure past the point of no return ───────────────────────────────────────────

def _way_back(out: str) -> str:
    (line,) = [x for x in out.splitlines() if "Or go back: " in x]
    return line.split("Or go back: ", 1)[1].removesuffix(".")


def _went_back(repo, out):
    """The way back said, run as said: a clean tree, HEAD on origin/main, the branch gone here and there."""
    p = subprocess.run(_way_back(out), shell=True, cwd=repo, capture_output=True, text=True)
    assert p.returncode == 0, p.stderr
    assert git(repo, "status", "--porcelain") == ""
    assert git(repo, "rev-parse", "HEAD") == git(repo, "rev-parse", "origin/main")
    assert git(repo, "branch", "--list", "chore/*") == ""
    assert not git(repo, "ls-remote", "--heads", "origin", "chore/release-0.4.4")


@pytest.fixture
def detached(repo):
    """The start docs/operations.md gives: git switch --detach origin/main."""
    git(repo, "switch", "-q", "--detach", "origin/main")
    return repo


def test_a_pull_request_that_fails_says_what_is_left_and_how_to_go_on(detached, tmp_path, capsys, monkeypatch):
    monkeypatch.setenv("FAKE_GH_FAIL", "pr create")
    assert rel.main(["prepare", "0.4.4", "--title", "x"]) == 2
    out = capsys.readouterr().out
    assert "nothing was written" not in out and "Refused" not in out
    assert "Stopped halfway — failed at step “pr”, after chore/release-0.4.4 was created" in out
    assert "HTTP 502" in out and "Left: the branch, its commit, pushed; no pull request" in out
    assert "Go on: gh pr create --base main --head chore/release-0.4.4" in out
    assert git(detached, "branch", "--show-current") == "chore/release-0.4.4"      # it is there, as said
    assert git(detached, "ls-remote", "--heads", "origin", "chore/release-0.4.4")
    assert _way_back(out).endswith("&& git push origin --delete chore/release-0.4.4")
    _went_back(detached, out)


def test_a_push_that_fails_says_what_is_left_and_how_to_go_back(detached, tmp_path, capsys):
    hook = tmp_path / "origin.git" / "hooks" / "pre-receive"
    hook.write_text("#!/bin/sh\necho 'refused by the test' >&2\nexit 1\n")
    hook.chmod(0o755)
    assert rel.main(["prepare", "0.4.4", "--title", "x"]) == 2
    out = capsys.readouterr().out
    assert "failed at step “push”" in out and "Left: the branch and its commit, local only" in out
    assert "git push -u origin chore/release-0.4.4 && gh pr create --base main --head chore/release-0.4.4" in out
    assert [c for c in gh_calls(tmp_path) if c["args"][:2] == ["pr", "create"]] == []
    hook.unlink()
    _went_back(detached, out)


def test_a_commit_that_fails_leaves_staged_files_the_way_back_drops(detached, tmp_path, capsys):
    hook = detached / ".git" / "hooks" / "pre-commit"
    hook.write_text("#!/bin/sh\necho 'refused by the test' >&2\nexit 1\n")
    hook.chmod(0o755)
    assert rel.main(["prepare", "0.4.4", "--title", "x"]) == 2
    out = capsys.readouterr().out
    assert "failed at step “commit”" in out and "nothing committed" in out
    assert git(detached, "diff", "--cached", "--name-only")                # staged: checkout -- . would not do
    hook.unlink()
    _went_back(detached, out)


# ── notify.yml reads ids from the notes: only this draft's ping, only the board ─────

def test_ids_in_the_notes_never_delete_another_message(repo, tmp_path, capsys, fake, monkeypatch):
    prepared(repo, capsys)
    assert rel.main(["release-draft", "0.4.4"]) == 0
    hook = f"{fake.base}/api/webhooks/2/{AGENTS_TOKEN}"
    other = nd.post_webhook(hook, {"embeds": [{"title": "⛔ A3 bloqué"}]}, "t")
    fake_board = nd.post_webhook(hook, {"embeds": [{"title": "⛔ A4 bloqué",
                                                    "description": "🙋 release v0.4.4 en brouillon, à publier"}]}, "t")
    before = {k: json.dumps(v, sort_keys=True) for k, v in fake.messages.items()}
    _published(tmp_path, monkeypatch, f"x\n\n<!-- #agents (REL1) : ping={other} board={fake_board} — effacés -->")
    assert {k: json.dumps(v, sort_keys=True) for k, v in fake.messages.items()} == before
    assert [r for r in fake.requests if r["method"] in ("DELETE", "PATCH") and "/webhooks/" in r["path"]
            and r["path"].rsplit("/", 1)[1] in (other, fake_board)] == []


def test_another_release_s_ping_is_not_this_one_s(repo, tmp_path, capsys, fake, monkeypatch):
    """The ping of v0.4.4 named in the notes of a v0.4.5 published: left alone."""
    prepared(repo, capsys)
    assert rel.main(["release-draft", "0.4.4"]) == 0
    _, state = _board(fake)
    ping = state["waiting"][0]["ping"]
    event = tmp_path / "event.json"
    event.write_text(json.dumps({"action": "published", "release": {
        "tag_name": "v0.4.5", "body": f"<!-- #agents (REL1): ping={ping} board={state['board']} -->"}}))
    monkeypatch.setenv("GITHUB_EVENT_NAME", "release")
    monkeypatch.setenv("GITHUB_EVENT_PATH", str(event))
    assert nd.github() == 0
    assert ping in fake.messages and "release v0.4.4 to publish" in fake.messages[state["board"]]["embeds"][0][
        "description"]


# ── the local board after notify.yml, and a draft made again ────────────────────────

def test_the_line_notify_yml_took_off_never_comes_back(repo, tmp_path, capsys, fake, monkeypatch):
    """The board refreshed right after the publication (GitHub asked a minute ago): its ping
    gone, GitHub is asked at once, and the line stays off."""
    prepared(repo, capsys)
    assert rel.main(["release-draft", "0.4.4"]) == 0
    assert ad.main(["board"]) == 0                        # GitHub asked now: still a draft
    (edit,) = [c for c in gh_calls(tmp_path) if c["args"][:2] == ["release", "edit"]]
    _published(tmp_path, monkeypatch, edit["notes"])
    fake.gh["releases"]["v0.4.4"] = PUBLISHED
    asked = len([r for r in fake.requests if "/releases/tags/" in r["path"]])
    ad.command({}, nd.load_config())                      # an elrond event within the five minutes
    board, state = _board(fake)
    assert len([r for r in fake.requests if "/releases/tags/" in r["path"]]) == asked + 1
    assert state["waiting"] == [] and "to publish" not in board["description"]


def test_a_draft_made_again_replaces_the_stale_link_and_ping(fake, tmp_path):
    cfg = nd.load_config()
    first = ad.release_draft("v0.4.4", "https://github.com/o/r/releases/tag/untagged-old")
    second = ad.release_draft("v0.4.4", "https://github.com/o/r/releases/tag/untagged-new")
    assert first["ping"] != second["ping"] and first["ping"] not in fake.messages
    board, state = _board(fake)
    assert "untagged-new" in board["description"] and "untagged-old" not in board["description"]
    assert [w["url"] for w in state["waiting"]] == ["https://github.com/o/r/releases/tag/untagged-new"]
    assert cfg.agents


def test_the_agents_webhook_is_given_to_release_events_only():
    import yaml
    doc = yaml.safe_load((ROOT / ".github" / "workflows" / "notify.yml").read_text(encoding="utf-8"))
    (step,) = [s for s in doc["jobs"]["notify"]["steps"] if s.get("name") == "Discord"]
    assert step["env"]["EREGION_DISCORD_WEBHOOK_AGENTS"] == (
        "${{ github.event_name == 'release' && secrets.EREGION_DISCORD_WEBHOOK_AGENTS || '' }}")



# ── the fixture, the probe, a webhook that fails ────────────────────────────────────

def test_the_shell_s_discord_and_github_never_reach_a_test(monkeypatch, tmp_path, request):
    """A real #ci webhook, a bot and a GitHub token exported in the shell that runs pytest."""
    trap = FakeDiscord()
    try:
        monkeypatch.setenv("EREGION_DISCORD_WEBHOOK_CI", f"{trap.base}/api/webhooks/1/CI-SECRET")
        monkeypatch.setenv("EREGION_DISCORD_BOT_TOKEN", "BOT-SECRET")
        monkeypatch.setenv("EREGION_DISCORD_LOTS_FORUM", "FORUM")
        monkeypatch.setenv("GITHUB_TOKEN", "GH-SECRET")
        f = request.getfixturevalue("fake")
        _published(tmp_path, monkeypatch, "notes")
        ad.release_draft("v0.4.4", "https://github.com/o/r/releases/tag/untagged-1")
        assert ad.main(["board"]) == 0
        assert trap.requests == []
        assert [r for r in f.requests if "/webhooks/1/" in r["path"] or "/channels/" in r["path"]] == []
        assert not any("SECRET" in json.dumps(r["headers"]) for r in f.requests)
    finally:
        trap.close()


def test_the_ping_is_looked_for_once_a_minute_at_most(repo, capsys, fake):
    prepared(repo, capsys)
    assert rel.main(["release-draft", "0.4.4"]) == 0
    assert ad.main(["board"]) == 0                        # GitHub asked now: the next refreshes are not due
    _, state = _board(fake)
    ping, cfg = state["waiting"][0]["ping"], nd.load_config()
    for _ in range(4):
        ad.command({}, cfg)
    assert len([r for r in fake.requests if r["method"] == "GET" and r["path"].endswith(f"/messages/{ping}")]) == 1


def test_a_webhook_that_fails_to_read_touches_nothing(repo, tmp_path, capsys, fake, monkeypatch):
    prepared(repo, capsys)
    assert rel.main(["release-draft", "0.4.4"]) == 0
    (edit,) = [c for c in gh_calls(tmp_path) if c["args"][:2] == ["release", "edit"]]
    capsys.readouterr()
    fake.fail["/api/webhooks"] = 500
    n = len(fake.requests)
    _published(tmp_path, monkeypatch, edit["notes"])
    assert [r["method"] for r in fake.requests[n:] if "/webhooks/" in r["path"]] == ["GET", "GET"]
    assert "atelier: not sent — webhook #agents: HTTP 500" in capsys.readouterr().err


# ── CI5 (#512): the fragments of changes/, one lot's entry per file ─────────────────
# Two lots in flight each write their own file: no PR conflicts with another over the
# CHANGELOG. make release assembles them under [X.Y.Z], in the order of sections, after what
# [Unreleased] still held (the transition), and removes them in the version's commit.

FRAG_B = """### Fixed
- **Something else that was wrong** (LB, #2).
  - Tests: `test_b.py`.

### Security
- **A boundary held** (LB, #2).
"""
FRAG_A = """
### Changed
- **A thing done another way** (LA, #1).

  A paragraph inside the entry, after a blank line.
"""
FRAG_C = "### Added\n- **A thing added** (lc, #3).\n"
CHANGES_README = "# changes/\n\nOne lot's entry per file.\n"
# The version's section as it must read: Security, Added, Changed, Fixed; within a section what
# [Unreleased] held first, then each fragment by its file's name (LA, LB, then lc: case aside).
ASSEMBLED = """### Security
- **A boundary held** (LB, #2).

### Added
- **A release in two commands** (REL1).
- **A thing added** (lc, #3).

### Changed
- **A thing done another way** (LA, #1).

  A paragraph inside the entry, after a blank line.

### Fixed
- Something that was wrong.
- **Something else that was wrong** (LB, #2).
  - Tests: `test_b.py`."""


def _with_fragments(work, fragments: dict, readme: bool = True):
    (work / "changes").mkdir(exist_ok=True)
    if readme:
        (work / "changes" / "README.md").write_text(CHANGES_README, encoding="utf-8")
    for name, text in fragments.items():
        path = work / "changes" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text if isinstance(text, bytes) else text.encode("utf-8"))
    git(work, "add", "-A")
    git(work, "commit", "-qm", "fragments")
    git(work, "push", "-q", "origin", "main")


def _non_blank(text: str) -> list[str]:
    return sorted(x for x in text.splitlines() if x.strip() and not x.startswith("### "))


def test_fragments_are_assembled_under_the_version_in_the_order_of_sections_then_removed(repo, capsys):
    _with_fragments(repo, {"LB.md": FRAG_B, "LA.md": FRAG_A, "lc.md": FRAG_C})
    before = (repo / "CHANGELOG.md").read_text(encoding="utf-8")
    assert rel.main(["prepare", "0.4.4", "--title", "assembled", "--date", "2026-11-04"]) == 0, \
        capsys.readouterr().out
    after = (repo / "CHANGELOG.md").read_text(encoding="utf-8")
    heading, text = rel.section(after, "0.4.4")
    assert heading == "assembled" and text == ASSEMBLED
    assert rel.sections_named(text) == ["Security", "Added", "Changed", "Fixed"]
    # No line lost, none added: [Unreleased]'s and every fragment's, each as many times.
    assert _non_blank(text) == _non_blank(rel.unreleased(before) + FRAG_A + FRAG_B + FRAG_C)
    assert rel.unreleased(after).strip() == ""
    assert after.split('## [0.4.4] — 2026-11-04 — "assembled"\n\n')[0] == (
        "# Changelog\n\nNotable changes to Eregion.\n\n## [Unreleased]\n\n")
    assert after.endswith(before[before.index("## [0.4.3]"):])                 # the versions before, intact
    # Removed in the version's commit, the README kept; nothing left in the tree.
    status = git(repo, "show", "--name-status", "--format=", "HEAD").splitlines()
    assert sorted(status) == sorted(["M\tCHANGELOG.md", "M\tREADME.md", "M\tpyproject.toml",
                                     "D\tchanges/LA.md", "D\tchanges/LB.md", "D\tchanges/lc.md"])
    assert sorted(p.name for p in (repo / "changes").iterdir()) == ["README.md"]
    assert git(repo, "status", "--porcelain") == ""
    assert "3 fragment(s) de changes/ y sont assemblés, puis retirés" in git(repo, "log", "-1", "--format=%b")


def test_fragments_alone_make_a_release(repo, capsys):
    """[Unreleased] empty once every lot writes a fragment: they are enough."""
    _empty_unreleased(repo)
    _with_fragments(repo, {"LA.md": FRAG_A, "lc.md": FRAG_C})
    assert rel.main(["prepare", "0.4.4", "--title", "x"]) == 0, capsys.readouterr().out
    _, text = rel.section((repo / "CHANGELOG.md").read_text(encoding="utf-8"), "0.4.4")
    assert rel.sections_named(text) == ["Added", "Changed"]
    assert _non_blank(text) == _non_blank(FRAG_A + FRAG_C)


def test_the_dry_run_shows_the_assembly_and_writes_nothing(repo, tmp_path, capsys):
    _with_fragments(repo, {"LB.md": FRAG_B, "LA.md": FRAG_A})
    head = git(repo, "rev-parse", "HEAD")
    assert rel.main(["prepare", "0.4.4", "--title", "x", "--dry-run"]) == 0
    out = capsys.readouterr().out
    assert "+### Security" in out and "+- **A boundary held** (LB, #2)." in out
    assert "changes/: 2 fragment(s) assembled then removed — changes/LA.md, changes/LB.md" in out
    assert "git rm -q -- changes/LA.md changes/LB.md" in out
    assert sorted(p.name for p in (repo / "changes").iterdir()) == ["LA.md", "LB.md", "README.md"]
    assert git(repo, "rev-parse", "HEAD") == head and git(repo, "status", "--porcelain") == ""
    assert gh_calls(tmp_path) == []


@pytest.mark.parametrize("name, text, said", [
    ("LX.md", "### Removed\n- gone\n", "changes/LX.md: line 1: the section “Removed” is not Security, Added"),
    ("LX.md", "- an entry\n### Fixed\n- x\n", "changes/LX.md: line 1: text before the first section"),
    ("LX.md", "### Fixed\n- x\n## [0.9.9]\n", "changes/LX.md: line 3: a heading other than “### <section>”"),
    ("LX.md", "### Fixed\n- x\n#### Detail\n", "a heading other than “### <section>” (#### Detail)"),
    ("LX.md", "### Fixed\n\n### Added\n- x\n", "changes/LX.md: the section “Fixed” is empty"),
    ("LX.md", "### Fixed\n- x\n### Fixed\n- y\n", "changes/LX.md: line 3: the section “Fixed” twice"),
    ("LX.md", "\n\n", "changes/LX.md: no section"),
    ("LX.md", "###Fixed\n- x\n", "a heading other than “### <section>”"),
    ("LX.md", "### Fixed\n- x\n  - Tests : `t.py`.\n", "changes/LX.md: line 3: “Tests :” — in English, “Tests:”"),
    ("LX.md", "### Fixed\n- x\n  - Tests\u00a0: `t.py`.\n", "changes/LX.md: line 3: “Tests :”"),
    ("LX.md", "### Fixed\n- x\n  - Tests\u202f: `t.py`.\n", "changes/LX.md: line 3: “Tests :”"),
    ("LX.md", "### Fixed\n- x\n  - Tests\t: `t.py`.\n", "changes/LX.md: line 3: “Tests :”"),
    ("LX.md", b"### Fixed\n- caf\xe9\n", "changes/LX.md: not in UTF-8"),
    ("notes.txt", "### Fixed\n- x\n", "changes/notes.txt: changes/ holds only <lot>.md fragments"),
    ("sub/LX.md", "### Fixed\n- x\n", "changes/sub: changes/ holds only"),
])
def test_a_malformed_fragment_is_refused_and_nothing_is_written(repo, tmp_path, capsys, name, text, said):
    _with_fragments(repo, {"LA.md": FRAG_A, name: text})
    before, head = files(repo), git(repo, "rev-parse", "HEAD")
    assert rel.main(["prepare", "0.4.4", "--title", "x"]) == 1
    out = capsys.readouterr().out
    assert refused(out, said) and "nothing was written" in out, out
    assert files(repo) == before and git(repo, "rev-parse", "HEAD") == head
    assert (repo / "changes" / "LA.md").exists()
    assert [c for c in gh_calls(tmp_path) if c["args"][:2] == ["pr", "create"]] == []


@pytest.mark.parametrize("target, said", [
    ("LA.md", "changes/LB.md: a symbolic link"),                 # LA assembled twice, unseen by lost()
    ("../outside.md", "changes/LB.md: a symbolic link"),         # a file from outside changes/
])
def test_a_fragment_that_is_a_symbolic_link_is_refused(repo, tmp_path, capsys, target, said):
    (repo / "outside.md").write_text("### Fixed\n- from outside\n", encoding="utf-8")
    _with_fragments(repo, {"LA.md": FRAG_A})
    (repo / "changes" / "LB.md").symlink_to(target)
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "a link")
    git(repo, "push", "-q", "origin", "main")
    before, head = files(repo), git(repo, "rev-parse", "HEAD")
    assert rel.main(["prepare", "0.4.4", "--title", "x"]) == 1
    out = capsys.readouterr().out
    assert refused(out, said) and "nothing was written" in out, out
    assert files(repo) == before and git(repo, "rev-parse", "HEAD") == head


def test_the_directory_of_fragments_as_a_symbolic_link_is_refused(repo, tmp_path, capsys):
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    (elsewhere / "LX.md").write_text("### Fixed\n- from elsewhere\n", encoding="utf-8")
    (repo / "changes").symlink_to(elsewhere)
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "a linked directory")
    git(repo, "push", "-q", "origin", "main")
    assert rel.main(["prepare", "0.4.4", "--title", "x"]) == 1
    assert refused(capsys.readouterr().out, "changes: a symbolic link")


def test_a_git_rm_that_fails_says_it_whole_and_how_to_go_on(repo, tmp_path, capsys, monkeypatch):
    _with_fragments(repo, {"LB.md": FRAG_B, "LA.md": FRAG_A})
    git(repo, "switch", "-q", "--detach", "origin/main")
    real = rel.run

    def run(cmd, cwd, **kw):
        if cmd[:2] == ["git", "rm"]:
            raise rel.Refused("`git rm -q …` failed (128): refused by the test")
        return real(cmd, cwd, **kw)
    monkeypatch.setattr(rel, "run", run)
    assert rel.main(["prepare", "0.4.4", "--title", "x"]) == 2
    out = capsys.readouterr().out
    assert "failed at step “rm”" in out and "the fragments of changes/ not removed yet" in out
    assert "Go on: git rm -q -- changes/LA.md changes/LB.md && git commit, then push and pull request" in out
    monkeypatch.setattr(rel, "run", real)
    _went_back(repo, out)
    assert sorted(p.name for p in (repo / "changes").iterdir()) == ["LA.md", "LB.md", "README.md"]


def test_without_fragments_the_cut_is_as_before(repo, capsys):
    """The transition: [Unreleased] alone is cut as it was written, its sections in its order."""
    _with_fragments(repo, {})
    before = files(repo)["CHANGELOG.md"]
    assert rel.main(["prepare", "0.4.4", "--title", "x", "--date", "2026-11-04"]) == 0
    assert files(repo)["CHANGELOG.md"] == before.replace(
        "## [Unreleased]\n\n", '## [Unreleased]\n\n## [0.4.4] — 2026-11-04 — "x"\n\n', 1)
    assert sorted(p.name for p in (repo / "changes").iterdir()) == ["README.md"]


def test_a_line_lost_or_added_by_the_assembly_is_said():
    """The check prepare makes before writing: every line, as many times as written."""
    frag = "- one\n- two\n- two\n"
    assert rel.lost([frag], "### Fixed\n- one\n- two\n- two") == []
    assert rel.lost([frag], "### Fixed\n- one\n- two") == ["- two"]
    assert rel.lost([frag], "### Fixed\n- one\n- two\n- two\n- three") == ["- three"]
    assert rel.lost(["### Added\n- a\n", "### Fixed\n- b\n"], "### Fixed\n- b\n\n### Added\n- a") == []


_HARNESS_STUB = ('MUTANTS = []\nTESTS = {}\n\n\n# The mutants end here.\n\n\n'
                 'if __name__ == "__main__":\n    pass\n')


def _lot_branch(work, lot: str, n: int, old_way: bool) -> None:
    """A lot in flight from main: its CHANGELOG entry and its mutants, the old way (both in the
    shared files, at the place every lot writes) or CI5's (a file of its own, each)."""
    git(work, "switch", "-q", "-c", f"lot/{lot}{'-old' if old_way else ''}", "main")
    entry, mutant = f"- **Lot {lot}'s change** ({lot}, #{n}).", f'("M{n}", "a bug of {lot}", "a.py", "x", "y")'
    if old_way:
        log = (work / "CHANGELOG.md").read_text(encoding="utf-8")
        (work / "CHANGELOG.md").write_text(log.replace("## [Unreleased]\n\n", f"## [Unreleased]\n\n### Fixed\n{entry}\n\n", 1),
                                           encoding="utf-8")
        harness = (work / "scripts" / "mutation_check.py").read_text(encoding="utf-8")
        (work / "scripts" / "mutation_check.py").write_text(
            harness.replace("\n\n# The mutants end here.", f"MUTANTS += [{mutant}]\n\n\n# The mutants end here.", 1),
            encoding="utf-8")
    else:
        (work / "changes" / f"{lot}.md").write_text(f"### Fixed\n{entry}\n", encoding="utf-8")
        (work / "scripts" / "mutants" / f"{lot}.py").write_text(
            f'MUTANTS = [{mutant}]\nTESTS = {{"M{n}": "tests/unit/test_{lot.lower()}.py"}}\n', encoding="utf-8")
    git(work, "add", "-A")
    git(work, "commit", "-qm", f"lot {lot}")
    git(work, "switch", "-q", "main")


def test_two_lots_in_flight_merge_without_conflict_and_both_are_released(repo, capsys):
    """The probe of CI5: two branches from the same main, each with its CHANGELOG entry and its
    mutants. The old way, the second merge conflicts (CHANGELOG.md and the harness, at the same
    lines); CI5's way, both merge clean, the harness loads both lots, the release assembles both."""
    mc = _load("mutation_check")
    (repo / "scripts" / "mutants").mkdir(parents=True)
    (repo / "scripts" / "mutation_check.py").write_text(_HARNESS_STUB, encoding="utf-8")
    (repo / "scripts" / "mutants" / "_keep.py").write_text("", encoding="utf-8")
    _with_fragments(repo, {})
    for lot, n in (("LA", 9101), ("LB", 9102)):
        _lot_branch(repo, lot, n, old_way=True)
        _lot_branch(repo, lot, n, old_way=False)
    head = git(repo, "rev-parse", "main")

    # The old way: the first merges, the second conflicts on both shared files.
    assert subprocess.run(["git", "merge", "-q", "--no-edit", "lot/LA-old"], cwd=repo).returncode == 0
    second = subprocess.run(["git", "merge", "--no-edit", "lot/LB-old"], cwd=repo, capture_output=True, text=True,
                            env={**os.environ, "LC_ALL": "C"})   # git says CONFLICT in English
    assert second.returncode != 0
    assert "CONFLICT (content): Merge conflict in CHANGELOG.md" in second.stdout
    assert "CONFLICT (content): Merge conflict in scripts/mutation_check.py" in second.stdout
    git(repo, "merge", "--abort")
    git(repo, "reset", "-q", "--hard", head)

    # CI5's way: both merge clean, in either order.
    for lot in ("LB", "LA"):
        merged = subprocess.run(["git", "merge", "--no-edit", f"lot/{lot}"], cwd=repo, capture_output=True, text=True,
                                env={**os.environ, "LC_ALL": "C"})
        assert merged.returncode == 0 and "CONFLICT" not in merged.stdout, merged.stdout
    lots = {p.name: mc.load_lot(p) for p in mc.lot_files(repo / "scripts" / "mutants")}
    assert {name: [m[0] for m in lot["MUTANTS"]] for name, lot in lots.items()} == {
        "LA.py": ["M9101"], "LB.py": ["M9102"]}
    git(repo, "push", "-q", "origin", "main")
    assert rel.main(["prepare", "0.4.4", "--title", "two lots"]) == 0, capsys.readouterr().out
    _, text = rel.section((repo / "CHANGELOG.md").read_text(encoding="utf-8"), "0.4.4")
    assert text.split("### Fixed\n")[1].splitlines() == [
        "- Something that was wrong.", "- **Lot LA's change** (LA, #9101).", "- **Lot LB's change** (LB, #9102)."]
    assert sorted(p.name for p in (repo / "changes").iterdir()) == ["README.md"]


def test_the_repository_s_fragments_are_well_formed():
    """A fragment malformed fails its own pull request, never the release that comes later."""
    found, faults = rel.fragments(ROOT)
    assert faults == []
    for rel_path, parts in found:
        assert parts and all(name in rel.KINDS for name, _ in parts), rel_path


# REL071 (#1408): `make release` removes every fragment of changes/ in the version's own commit. A test
# that opens one by its name passes on the lot's pull request, then fails the version's — TEN3's did,
# on the 0.7.1's. A test reads a lot's entry wherever it is (its fragment, then CHANGELOG.md).
_FRAGMENT_BY_NAME = re.compile(
    r'\b(?:ROOT|REPO|_REPO|BASE|HERE)\s*/\s*"changes"\s*/\s*"(?!README\.md")[^"]+\.md"'
    r'|\b(?:ROOT|REPO|_REPO|BASE|HERE)\s*/\s*"changes/(?!README\.md")[^"]+\.md"'
    r'|\bPath\(\s*"changes/(?!README\.md")[^"]+\.md"\s*\)')


def test_no_test_opens_a_fragment_of_changes_by_its_name():
    """A fragment lives until its release: no test of the repository opens one by its name (a line
    that is a string, as the guard's own examples below, is not an opening)."""
    offenders = [f"{path.relative_to(ROOT)}:{n}"
                 for path in sorted((ROOT / "tests").rglob("*.py"))
                 for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1)
                 if _FRAGMENT_BY_NAME.search(line) and not line.lstrip().startswith(("'", '"'))]
    assert offenders == []


@pytest.mark.parametrize("line", [
    'texts = [block, (ROOT / "changes" / "TEN3.md").read_text(encoding="utf-8"),',
    'text = (REPO / "changes/CI5.md").read_text()',
    'Path("changes/X1.md").read_text()',
])
def test_the_guard_sees_a_fragment_opened_by_its_name(line):
    assert _FRAGMENT_BY_NAME.search(line)


@pytest.mark.parametrize("line", [
    '(tmp_path / "changes" / f"{name}.md").write_text("x")',
    '_tree(tmp_path, {"changes/X1.md": "### Fixed"})',
    'sorted((ROOT / "changes").glob("*.md"))',
    '(ROOT / "changes" / "README.md").read_text()',
])
def test_the_guard_lets_a_fake_tree_and_the_readme_be(line):
    assert not _FRAGMENT_BY_NAME.search(line)
