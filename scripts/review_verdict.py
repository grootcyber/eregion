#!/usr/bin/env python3
"""review_verdict — the Opus 5.6 review, traced on the pull request before the merge (SEC12, #418;
docs/sessions.md, « Relecture et fusion »). Its text is in English (ENG1o); only
the key is read back, so a verdict published in French before ENG1o is still read.

  review_verdict.py body --lot ID --verdict ok|changes|blocking --head REVIEWED [--report FILE]
      the comment to post (gh pr comment N --body-file -): the verdict, the commit the review read,
      the report, and a key the check reads back
  gh pr view N --json headRefOid,comments | review_verdict.py check --reviewed REVIEWED --author LOGIN [--author …]
      exit 0 when the pull request's head is REVIEWED and the last verdict one of these authors
      posted for it is « ok »; else exit 1, and why

REVIEWED is the commit the reviewer was given and read — `git rev-parse <branch>` when it is
launched, said back in its report — never the head read at the time of posting: a push between
the review and the post would be taken for reviewed. A verdict holds for that commit only: a
push after it fails the check (another review), and the merge is tied to it
(`gh pr merge N --squash --match-head-commit REVIEWED`). Anyone can comment on a public pull request:
only the authors named (the sessions' GitHub App, the maintainer) are read, and a report's own
text can never carry a key (it is neutralised in `body`).

The key names the model that reviewed (MDL1, #2172): elrond moved from Opus 5.5 to Opus 5.6 on 22/12.
A key `claude-opus-5-6` is read; a key `claude-opus-5-5` only when its comment was published
(`createdAt`, which `gh pr view --json comments` gives) before SWITCH, the end of the window that
covers the 5.5 reviews done before the switch merged; a key of another model, or without one, never.
Standard library only.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime

VERDICTS = ("ok", "changes", "blocking")
MARKER = re.compile(r"<!-- eregion-review: (\{[^<>]*\}) -->")
SHA = re.compile(r"[0-9a-f]{40}")
LOT = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,31}")
MODEL = "claude-opus-5-6"
# The 5.5 verdicts published before the switch still hold; after SWITCH, a 5.5 key is refused (MDL1).
PREVIOUS = "claude-opus-5-5"
SWITCH = "2026-12-24T00:00:00Z"


def body(lot: str, verdict: str, head: str, report: str = "") -> str:
    if not LOT.fullmatch(lot):
        raise ValueError(f"unreadable lot: {lot!r}")
    if verdict not in VERDICTS:
        raise ValueError(f"verdict: {' | '.join(VERDICTS)}")
    if not SHA.fullmatch(head):
        raise ValueError("--head: the full commit (40 hexadecimal characters) the review read")
    # The report is the reviewer's text: it never carries a key of its own.
    report = (report or "").replace("<!--", "&lt;!--").strip()
    key = json.dumps({"lot": lot, "verdict": verdict, "head": head, "model": MODEL}, separators=(",", ":"))
    return (f"### Opus 5.6 review — {verdict}\n\n"
            f"Lot {lot}, commit `{head[:12]}`: the review holds for this commit; a push after it "
            "needs another review.\n\n"
            + (f"{report}\n\n" if report else "")
            + f"<!-- eregion-review: {key} -->\n")


def _login(author) -> str:
    login = author.get("login") if isinstance(author, dict) else author
    return str(login or "").lower().removesuffix("[bot]")


def _instant(value) -> datetime | None:
    """An ISO 8601 time with its zone (`createdAt`), or None."""
    try:
        t = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    return t if t.tzinfo is not None else None


def model_refused(key: dict, created) -> str | None:
    """Why a verdict's key is not read for its model, or None when it is (MDL1)."""
    model = key.get("model")
    if model == MODEL:
        return None
    if model == PREVIOUS:
        at, end = _instant(created), _instant(SWITCH)
        if at is None:
            return ("verdict keyed Opus 5.5 without the date of its comment (createdAt): "
                    "review again in 5.6")
        if at < end:
            return None
        return (f"verdict keyed Opus 5.5 after the switch (published {created}, the window closed {SWITCH}): "
                "review again in 5.6")
    if not model:
        return "verdict keyed without a model: review again in 5.6"
    return f"verdict keyed {str(model)[:40]!r}, not Opus 5.6: review again in 5.6"


def check(pr: dict, authors: list[str], reviewed: str) -> tuple[bool, str]:
    """(merge allowed, why) for `gh pr view --json headRefOid,comments` and the commit reviewed."""
    if not isinstance(reviewed, str) or not SHA.fullmatch(reviewed):
        return False, "--reviewed: the full commit the review read (40 hexadecimal characters)"
    head = pr.get("headRefOid") if isinstance(pr, dict) else None
    if not isinstance(head, str) or not SHA.fullmatch(head):
        return False, "the pull request does not say its head commit (headRefOid)"
    if head != reviewed:
        return False, (f"the pull request's head ({head[:12]}) is not the commit reviewed ({reviewed[:12]}): a push "
                       "after the review — another review")
    allowed = {_login(a) for a in authors if _login(a)}
    if not allowed:
        return False, "no review author named (--author)"
    last, elsewhere, created = None, None, None
    for c in pr.get("comments") or []:
        if not isinstance(c, dict) or _login(c.get("author")) not in allowed:
            continue
        for raw in MARKER.findall(str(c.get("body") or "")):
            try:
                key = json.loads(raw)
            except ValueError:
                continue
            if not isinstance(key, dict) or key.get("verdict") not in VERDICTS:
                continue
            if key.get("head") == head:
                last = key
                created = c.get("createdAt")
            else:
                elsewhere = key
    if last is None:
        if elsewhere is not None:
            return False, (f"the last review is of {str(elsewhere.get('head'))[:12]}, not of the head "
                           f"{head[:12]}: a push after it — another review")
        return False, f"no review verdict published for {head[:12]}"
    if last["verdict"] != "ok":
        return False, f"the verdict published for {head[:12]} is “{last['verdict']}”"
    refused = model_refused(last, created)
    if refused:
        return False, f"{refused} ({head[:12]})"
    return True, f"“ok” review published for {head[:12]} (lot {last.get('lot')})"


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("body")
    b.add_argument("--lot", required=True)
    b.add_argument("--verdict", required=True)
    b.add_argument("--head", required=True)
    b.add_argument("--report", default="")
    c = sub.add_parser("check")
    c.add_argument("--author", action="append", default=[])
    c.add_argument("--reviewed", required=True)
    args = ap.parse_args(argv)
    if args.cmd == "body":
        try:
            report = open(args.report, encoding="utf-8").read() if args.report else ""
            sys.stdout.write(body(args.lot, args.verdict, args.head, report))
        except (OSError, ValueError) as e:
            print(f"review_verdict: {e}", file=sys.stderr)
            return 2
        return 0
    try:
        pr = json.load(sys.stdin)
    except ValueError:
        print("review_verdict: the output of gh pr view --json headRefOid,comments is expected", file=sys.stderr)
        return 2
    ok, why = check(pr, args.author, args.reviewed)
    print(why, file=sys.stdout if ok else sys.stderr)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
