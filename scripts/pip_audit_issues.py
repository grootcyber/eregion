#!/usr/bin/env python3
"""pip_audit_issues — the advisories of the locked dependencies, one issue per advisory (CI2, #268).

  pip_audit_issues.py issues LOCK...   in GitHub Actions (pip-audit.yml): weekly and by hand
  pip_audit_issues.py report LOCK...   make lock, make audit: says what it finds, exit 0
  pip_audit_issues.py pr LOCK...       on each push and pull request (ci.yml, SEC14 P-03): says
                                       what it finds; red only for an advisory that has a fix and
                                       is not accepted — informative while none has one

`--accepted FILE` (requirements/audit-accepted.json): the advisories a human accepted, each with
its reason (R-20) — said as accepted, never red; an accepted one no longer found is said, to be
removed from the file. `issues` reads that file by default (DEP4, #990): an accepted advisory's
issue says it (its reason and date, in its body), and opening, reopening or finding it back turns
the run red no more. A human still closes the issue.

Each lock (requirements/dev.txt, glorfindel.txt, annatar.txt) is read by pip-audit as it is:
`--require-hashes --disable-pip`, so nothing is resolved — the versions are the lock's, and only
the advisory service is asked (pypi.org). An advisory is a package and its identifiers (its id
and its aliases: PYSEC, GHSA, CVE); the same advisory seen twice, in one lock or in several, is
one advisory.

`issues`, through `gh` (GH_TOKEN, GH_REPO: the workflow's GITHUB_TOKEN, nothing else):
- an advisory with no issue opens one, label `security`: the package, the version of each lock
  it touches, the fixed versions, the identifiers. The issue keeps a key in its body (the
  package, every identifier seen, the locks): an issue the workflow opened (its author
  github-actions[bot]) whose key names the package and shares one identifier is that advisory's,
  open or closed, whatever its title or labels became — the same advisory never gets a second
  issue. Anyone else's issue is never read: a key there neither silences an advisory nor puts
  its words in the bot's; a key whose fields are not of their shape is ignored;
- its issue open: its body rewritten when what it says changed (a lock, a version, a fix, an
  alias); closed as done (`completed`) while the advisory is still there: reopened, with a
  comment; closed as not planned (or a duplicate): a human's decision, left alone;
- an open issue whose advisory is no longer found, in locks all audited this run: one comment
  (the bump was made?), never closed by the workflow — a human closes it;
- never a pull request: a bump goes through `make lock`, then the harness
  (`make llm-compare … ATTEST=1`, Jonathan) — docs/operations.md, « Verrou des dépendances ».

Exit 1 when a human has something new to see — an issue opened or reopened, an advisory back,
unless a human accepted it; an acceptance withdrawn (DEP4) — or when an audit failed: a red scheduled run is announced in #ci (notify.yml); an issue the
workflow's token opens triggers no workflow. Exit 2 on a GitHub error — the other advisories
and issues still done. Exit 0 otherwise.

Text from outside (an advisory's identifiers, a package's name, a version) is checked against
its shape before it reaches an issue: anything else is dropped; an advisory's description never
is written. Standard library only.

What it writes is in English (ENG1o); the title `pip-audit · <package> · <id>` and the key stay as
they are, and an acceptance said in French by an issue written before ENG1o is still read
(ACCEPTED_SAID_BEFORE).
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from dataclasses import dataclass, field
from datetime import date, datetime, timezone

LABEL = "security"
# The author of every issue the workflow opens (GITHUB_TOKEN). Only its issues are read for a key:
# anyone can open an issue carrying one — to silence an advisory, or to put words in the bot's.
BOT = "github-actions[bot]"
MARKER = re.compile(r"<!-- eregion-pip-audit: (\{[^<>]*\}) -->")
ID = re.compile(r"^[A-Za-z][A-Za-z0-9]*-[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
PACKAGE = re.compile(r"^[a-z0-9]([a-z0-9-]{0,98}[a-z0-9])?$")
VERSION = re.compile(r"^[A-Za-z0-9][A-Za-z0-9.+!_-]{0,63}$")
LOCK = re.compile(r"^[A-Za-z0-9_./-]{1,200}$")
PREFERRED = ("GHSA-", "CVE-", "PYSEC-")


@dataclass
class Advisory:
    package: str
    ids: set[str]
    fixes: list[str] = field(default_factory=list)
    locks: dict[str, set[str]] = field(default_factory=dict)   # lock → versions locked there

    @property
    def primary(self) -> str:
        return primary(self.ids)


@dataclass
class Issue:
    number: int
    title: str
    body: str
    state: str          # open, closed
    reason: str         # completed, not_planned, duplicate, reopened, ""
    key: dict


def primary(ids) -> str:
    for prefix in PREFERRED:
        if found := sorted(i for i in ids if i.startswith(prefix)):
            return found[0]
    return sorted(ids)[0]


def canonical(name: str) -> str:
    return re.sub(r"[-_.]+", "-", str(name)).lower()


# ── pip-audit ──────────────────────────────────────────────────────────────────────────

def audit(pip_audit: str, lock: str) -> tuple[list | None, str]:
    """(dependencies, "") — what pip-audit says of `lock`, read as is; (None, why) on failure."""
    cmd = [pip_audit, "-r", lock, "--require-hashes", "--disable-pip",
           "--format", "json", "--progress-spinner", "off"]
    try:
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=900)
    except (OSError, subprocess.SubprocessError) as e:
        return None, type(e).__name__
    try:                                     # exit 1 also means « vulnerabilities found »
        deps = json.loads(res.stdout)["dependencies"]
        if not isinstance(deps, list):
            raise TypeError
    except (ValueError, KeyError, TypeError):
        tail = (res.stderr or res.stdout or "").strip().splitlines()[-1:] or [f"exit {res.returncode}"]
        return None, tail[0][:300]
    return deps, ""


def advisories(reports: dict[str, list]) -> list[Advisory]:
    """One Advisory per package and advisory, whatever the lock or the duplicates: entries of a
    package sharing an identifier (its id or an alias) are merged."""
    out: list[Advisory] = []
    for lock, deps in reports.items():
        for dep in deps:
            if not isinstance(dep, dict):
                continue
            package, version = canonical(dep.get("name", "")), str(dep.get("version", ""))
            if not PACKAGE.match(package):
                continue
            version = version if VERSION.match(version) else "?"
            for v in dep.get("vulns") or []:
                if not isinstance(v, dict):
                    continue
                ids = {i for i in [v.get("id"), *(v.get("aliases") or [])] if isinstance(i, str) and ID.match(i)}
                if not ids:
                    print(f"pip-audit: an advisory of {package} without a readable identifier, skipped",
                          file=sys.stderr)
                    continue
                fixes = [f for f in v.get("fix_versions") or [] if isinstance(f, str) and VERSION.match(f)]
                same = [a for a in out if a.package == package and a.ids & ids]
                adv = Advisory(package, set(ids), [], {})
                for a in same:
                    out.remove(a)
                    adv.ids |= a.ids
                    adv.fixes += [f for f in a.fixes if f not in adv.fixes]
                    for k, vs in a.locks.items():
                        adv.locks.setdefault(k, set()).update(vs)
                adv.fixes += [f for f in fixes if f not in adv.fixes]
                adv.locks.setdefault(lock, set()).add(version)
                out.append(adv)
    return sorted(out, key=lambda a: (a.package, a.primary))


# ── the issue ──────────────────────────────────────────────────────────────────────────

def _link(i: str) -> str:
    if i.startswith("GHSA-"):
        return f"[{i}](https://github.com/advisories/{i})"
    return f"[{i}](https://osv.dev/vulnerability/{i})"


def title(adv: Advisory) -> str:
    return f"pip-audit · {adv.package} · {adv.primary}"


def key(adv: Advisory, present: bool = True) -> dict:
    return {"package": adv.package, "ids": sorted(adv.ids), "locks": sorted(adv.locks), "present": present}


# DEP4 (#990): the one list of accepted advisories, read by `issues` when no --accepted is given.
DEFAULT_ACCEPTED = "requirements/audit-accepted.json"
# An acceptance's reason, at most (load_accepted): GitHub refuses a body past 65 536 characters, and
# a reason is a sentence or a paragraph, never a document.
REASON_MAX = 1000
# What an issue's body carries once the advisory is accepted: its absence after it, a withdrawal.
ACCEPTED_SAID = "**Accepted on "
# The same, as the bodies written before ENG1o say it: an issue accepted then, still open, is read alike.
ACCEPTED_SAID_BEFORE = "**Accepté le "


def says_accepted(text: str) -> bool:
    """An issue's body says its advisory is accepted, in either language (ENG1o)."""
    return ACCEPTED_SAID in text or ACCEPTED_SAID_BEFORE in text


def _inert(reason: str) -> str:
    """A reason as an issue says it: one line, no markup — `<` and `>` written as entities, so no
    HTML comment, no key of an issue, can be carried into the body (parse_key reads the first) —,
    no mention able to ping anyone."""
    one_line = " ".join(reason.split())
    return (one_line.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            .replace("@", "&#64;"))


def _accepted_said(ok: dict | None) -> str:
    """An acceptance in an issue's body: its date and reason, the maintainer's words (the
    repository's file, its shape checked by load_accepted: a date not to come, a reason of at most
    REASON_MAX characters), made inert (`_inert`)."""
    if not ok:
        return ""
    return (f"{ACCEPTED_SAID}{ok['since']}** (`{DEFAULT_ACCEPTED}`): {_inert(ok['reason'])} "
            "The advisory is still followed here; it no longer turns the workflow red (DEP4).\n\n")


def body(adv: Advisory, present: bool = True, ok: dict | None = None) -> str:
    others = sorted(adv.ids - {adv.primary})
    rows = "\n".join(f"| `{lock}` | {', '.join(sorted(vs))} |" for lock, vs in sorted(adv.locks.items()))
    fixes = ", ".join(adv.fixes) if adv.fixes else "none yet"
    return (
        f"**{adv.package}** — advisory {_link(adv.primary)}"
        + (f" ({', '.join(_link(i) for i in others)})" if others else "") + "\n\n"
        "| Lock | Version locked |\n|---|---|\n" + rows + "\n\n"
        f"**Fixed version**: {fixes}.\n\n"
        + _accepted_said(ok) +
        "Found by `pip-audit` on the locks, as they are (`--require-hashes --disable-pip`), by "
        "`.github/workflows/pip-audit.yml` (CI2).\n\n"
        "**No automatic bump pull request.** The bump: `make lock` (the version in `pyproject.toml` "
        "if it is pinned there, or `make lock UPGRADE=1`), a pull request, then the harness "
        "(`make llm-compare … ATTEST=1`, Jonathan) — docs/operations.md, “Verrou des dépendances”. "
        "The workflow never closes this issue: when the advisory is no longer found, it says so here; "
        "a human closes it.\n\n"
        f"<!-- eregion-pip-audit: {json.dumps(key(adv, present), separators=(',', ':'))} -->\n")


def with_present(text: str, present: bool) -> str:
    """The same body, its key's « present » set (the rest of what it said kept)."""
    def sub(m):
        k = json.loads(m.group(1))
        k["present"] = present
        return f"<!-- eregion-pip-audit: {json.dumps(k, separators=(',', ':'))} -->"
    return MARKER.sub(sub, text, count=1)


def _valid_key(k) -> bool:
    """Every field of a key of the shape the workflow writes — never a text JSON decoded into
    something else (a `-->`, a link, a mention)."""
    return (isinstance(k, dict) and isinstance(k.get("package"), str) and bool(PACKAGE.match(k["package"]))
            and isinstance(k.get("ids"), list) and bool(k["ids"])
            and all(isinstance(i, str) and ID.match(i) for i in k["ids"])
            and isinstance(k.get("locks", []), list)
            and all(isinstance(x, str) and LOCK.match(x) for x in k.get("locks", []))
            and isinstance(k.get("present", True), bool))


def parse_key(text: str) -> dict | None:
    """The key of an issue's body; None when there is none, or one field is not of its shape."""
    m = MARKER.search(text or "")
    if not m:
        return None
    try:
        k = json.loads(m.group(1))
    except ValueError:
        return None
    if not _valid_key(k):
        return None
    return {"package": k["package"], "ids": set(k["ids"]), "locks": set(k.get("locks", [])),
            "present": k.get("present", True)}


# ── gh ─────────────────────────────────────────────────────────────────────────────────

def gh(*args: str, stdin: str | None = None) -> str:
    res = subprocess.run([os.environ.get("EREGION_GH", "gh"), *args], input=stdin,
                         capture_output=True, text=True, timeout=120)
    if res.returncode != 0:
        raise RuntimeError(f"gh {args[0]} {args[1] if len(args) > 1 else ''}: "
                           f"{(res.stderr or res.stdout).strip()[:300]}")
    return res.stdout


def _stream(text: str):
    """The JSON values `gh --jq` prints, one after another (one per line, or not)."""
    dec, i = json.JSONDecoder(), 0
    while True:
        while i < len(text) and text[i].isspace():
            i += 1
        if i >= len(text):
            return
        value, i = dec.raw_decode(text, i)
        yield value


def load_issues() -> list[Issue]:
    """Every issue the workflow opened, open or closed, that carries a key — by its author and its
    body, whatever its labels (one removed must not make a second issue). Every page is read; a
    pull request (the issues API lists them too) and an issue of anyone else are never read."""
    out = gh("api", "--paginate", "repos/{owner}/{repo}/issues?state=all&per_page=100", "--jq",
             ".[] | {number, title, body, state, state_reason, pull_request, user: {login: .user.login}}")
    issues = []
    for it in _stream(out):
        if not isinstance(it, dict) or it.get("pull_request"):
            continue
        if (it.get("user") or {}).get("login") != BOT:
            continue
        if k := parse_key(it.get("body") or ""):
            issues.append(Issue(int(it["number"]), it.get("title") or "", it.get("body") or "",
                                it.get("state") or "", it.get("state_reason") or "", k))
    return sorted(issues, key=lambda i: i.number)


def _same(text: str) -> str:
    return text.replace("\r\n", "\n").strip()


def _one(adv: Advisory, audited: set[str], issues: list[Issue], matched: set[int], done: list[str],
         accepted: list[dict] = ()) -> bool:
    """Open, update or reopen the issue of one advisory; True when a human has something new — never
    for an advisory a human accepted (DEP4): its issue says so, the run stays green."""
    ok = acceptance(adv, accepted)
    mine = [i for i in issues if i.key["package"] == adv.package and i.key["ids"] & adv.ids]
    if mine and mine[0].number in matched:           # two advisories now, one issue's key: said once
        done.append(f"#{mine[0].number}: {adv.primary} too")
        return False
    if not mine:
        url = gh("issue", "create", "--title", title(adv), "--label", LABEL, "--body-file", "-",
                 stdin=body(adv, ok=ok)).strip()
        done.append(f"opened: {title(adv)} {url}" + (" (accepted)" if ok else ""))
        return not ok
    issue = mine[0]
    matched.update(i.number for i in mine)
    adv.ids |= issue.key["ids"]                      # the key only grows: an alias seen once stays
    text = body(adv, ok=ok)
    if issue.state == "closed":
        if issue.reason in ("not_planned", "duplicate"):   # a human's decision
            done.append(f"#{issue.number} closed ({issue.reason}): left alone")
            return False
        gh("issue", "reopen", str(issue.number))
        gh("issue", "comment", str(issue.number), "--body-file", "-",
           stdin=f"The advisory is still there, in {', '.join(f'`{x}`' for x in sorted(adv.locks))}: "
                 "issue reopened (CI2).")
        gh("issue", "edit", str(issue.number), "--body-file", "-", stdin=text)
        done.append(f"#{issue.number} reopened")
        return not ok
    new = False
    if not issue.key["present"]:
        gh("issue", "comment", str(issue.number), "--body-file", "-",
           stdin=f"The advisory is found again, in {', '.join(f'`{x}`' for x in sorted(adv.locks))} (CI2).")
        new = not ok
    if not ok and says_accepted(issue.body):        # an acceptance withdrawn: red, said once
        done.append(f"#{issue.number}: acceptance withdrawn")
        new = True
    if not issue.key["locks"] <= audited:          # a lock of its own not read this run:
        if not issue.key["present"]:                # what it says is kept, back said once
            gh("issue", "edit", str(issue.number), "--body-file", "-", stdin=with_present(issue.body, True))
        done.append(f"#{issue.number}: left alone (lock not read)")
        return new
    if _same(issue.body) != _same(text):
        gh("issue", "edit", str(issue.number), "--body-file", "-", stdin=text)
        done.append(f"#{issue.number} updated")
    return new


def _gone(issue: Issue, done: list[str]) -> None:
    gh("issue", "comment", str(issue.number), "--body-file", "-",
       stdin="The advisory is no longer found in "
             f"{', '.join(f'`{x}`' for x in sorted(issue.key['locks']))}: was the bump made? "
             "The workflow does not close the issue: a human closes it, once checked (CI2).")
    gh("issue", "edit", str(issue.number), "--body-file", "-", stdin=with_present(issue.body, False))
    done.append(f"#{issue.number}: the advisory is no longer found (comment)")


def reconcile(advs: list[Advisory], audited: set[str], issues: list[Issue],
              accepted: list[dict] = ()) -> tuple[list[str], bool, list[str]]:
    """Open, update, reopen, say gone: (what was done, a human has something new to see, errors).
    A GitHub error on one advisory or one issue is kept, and the others are still done."""
    done, new, matched, errors = [], False, set(), []
    for adv in advs:
        try:
            new = _one(adv, audited, issues, matched, done, accepted) or new
        except (RuntimeError, OSError, subprocess.SubprocessError) as e:
            errors.append(f"{adv.package} · {adv.primary}: {e}")
    for issue in issues:
        if issue.number in matched or issue.state != "open" or not issue.key["present"]:
            continue
        if not issue.key["locks"] or not issue.key["locks"] <= audited:
            continue                                     # a lock not read this run: nothing known
        try:
            _gone(issue, done)
        except (RuntimeError, OSError, subprocess.SubprocessError) as e:
            errors.append(f"#{issue.number}: {e}")
    return done, new, errors


# ── main ───────────────────────────────────────────────────────────────────────────────

def load_accepted(path: str) -> list[dict]:
    """The advisories a human accepted (R-20): ``{"accepted": [{"package", "id", "reason",
    "since"}]}`` — each field of its shape, a reason written; anything else refuses the file
    (ValueError): an acceptance is never guessed."""
    with open(path, encoding="utf-8") as f:
        doc = json.load(f)
    items = doc.get("accepted") if isinstance(doc, dict) else None
    if not isinstance(items, list):
        raise ValueError(f"{path}: no list “accepted”")
    for i, a in enumerate(items):
        if not (isinstance(a, dict) and set(a) == {"package", "id", "reason", "since"}
                and isinstance(a["package"], str) and PACKAGE.match(a["package"])
                and isinstance(a["id"], str) and ID.match(a["id"])
                and isinstance(a["reason"], str) and 20 <= len(a["reason"].strip()) <= REASON_MAX
                and isinstance(a["since"], str) and re.match(r"^\d{4}-\d{2}-\d{2}$", a["since"])
                and _past(a["since"])):
            raise ValueError(f"{path}: entry {i} is not {{package, id, reason (written, {REASON_MAX} characters "
                             "at most), since (YYYY-MM-DD, a real date, not to come)}}")
    return items


def _past(since: str) -> bool:
    """An acceptance's date: a real one (« 2099-99-99 » is none), and not to come (DEP4). It never
    expires: an age past which it would is another lot, a risk assumed (docs/operations.md)."""
    try:
        return date.fromisoformat(since) <= datetime.now(timezone.utc).date()
    except ValueError:
        return False


def acceptance(adv: Advisory, accepted: list[dict]) -> dict | None:
    """The human acceptance of this advisory: its package, and one of its identifiers."""
    return next((a for a in accepted if a["package"] == adv.package and a["id"] in adv.ids), None)


def summary(advs: list[Advisory], accepted: list[dict] = ()) -> str:
    if not advs:
        return "pip-audit: no known advisory."
    lines = [f"pip-audit: {len(advs)} advisor{'y' if len(advs) == 1 else 'ies'}."]
    for a in advs:
        where = "; ".join(f"{lock} {', '.join(sorted(vs))}" for lock, vs in sorted(a.locks.items()))
        others = sorted(a.ids - {a.primary})
        ok = acceptance(a, accepted)
        lines.append(f"- {a.package} · {a.primary}" + (f" ({', '.join(others)})" if others else "")
                     + f" — {where} — fixed: {', '.join(a.fixes) or 'none yet'}"
                     + (f" — accepted on {ok['since']}: {ok['reason']}" if ok else ""))
    return "\n".join(lines)


def pr_verdict(advs: list[Advisory], accepted: list[dict], audited: set[str], failed: list[str]) -> int:
    """On a push or a pull request (P-03): red (1) only for an advisory with a fix that no human
    accepted — the bump is due. Without a fix, or accepted, informative; an audit that failed is
    said, never red (the weekly run is). An acceptance no longer found is said, to be removed."""
    due = [a for a in advs if a.fixes and not acceptance(a, accepted)]
    for a in advs:
        if a not in due and not acceptance(a, accepted):
            print(f"::warning::{a.package} {a.primary}: no fixed version yet — to follow")
    for a in due:
        print(f"::error::{a.package} {a.primary}: fixed in {', '.join(a.fixes)} — bump the lock "
              "(make lock, then the harness), or accept it with its reason (requirements/audit-accepted.json)")
    for lock in failed:
        print(f"::warning::pip-audit {lock}: failed — nothing is said of this lock here (the weekly run says it)")
    if not failed:
        for a in accepted:
            if not any(acceptance(adv, [a]) for adv in advs):
                print(f"::notice::{a['package']} {a['id']} accepted, no longer found: remove it from the list")
    return 1 if due else 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("mode", choices=("issues", "report", "pr"))
    ap.add_argument("locks", nargs="+")
    ap.add_argument("--pip-audit", default="pip-audit")
    ap.add_argument("--accepted", default="", help="the advisories accepted, with their reason (R-20)")
    args = ap.parse_args(argv)
    if bad := [lock for lock in args.locks if not LOCK.match(lock)]:
        ap.error(f"not a lock path: {bad[0]!r}")
    accepted: list[dict] = []
    path = args.accepted or (DEFAULT_ACCEPTED if args.mode == "issues" and os.path.exists(DEFAULT_ACCEPTED) else "")
    if path:
        try:
            accepted = load_accepted(path)
        except (OSError, ValueError) as e:
            print(f"the list of accepted advisories is unreadable: {e}", file=sys.stderr)
            return 2

    reports, failed = {}, []
    for lock in args.locks:
        deps, why = audit(args.pip_audit, lock)
        if deps is None:
            failed.append(lock)
            print(f"pip-audit {lock}: failed ({why})", file=sys.stderr)
        else:
            reports[lock] = deps
    advs = advisories(reports)
    print(summary(advs, accepted))
    if args.mode == "report":
        return 0
    if args.mode == "pr":
        return pr_verdict(advs, accepted, set(reports), failed)
    try:
        issues = load_issues()
    except (RuntimeError, ValueError, OSError, subprocess.SubprocessError) as e:
        print(f"GitHub: {e}", file=sys.stderr)
        return 2
    done, new, errors = reconcile(advs, set(reports), issues, accepted)
    print("\n".join(done) or "Nothing to change in the issues.")
    for e in errors:
        print(f"GitHub: {e}", file=sys.stderr)
    if path := os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(path, "a", encoding="utf-8") as f:
            f.write(summary(advs, accepted) + "\n\n" + ("\n".join(f"- {d}" for d in done) or "Nothing to change.") + "\n"
                    + "".join(f"- GitHub error: {e}\n" for e in errors))
    if errors:
        return 2
    return 1 if failed or new else 0


if __name__ == "__main__":
    sys.exit(main())
