"""SEC12 (#418) — the Opus 5.6 review (MDL1, #2172; Opus 5.5 before 22/12), traced on the pull request
before the merge.

scripts/review_verdict.py writes the comment the Orchestre posts (`body`) and reads back, from
`gh pr view N --json headRefOid,comments`, whether the head commit has an « ok » from an author
it trusts (`check`). As a session runs it: through the command line, JSON on stdin, no network.
"""
import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "review_verdict.py"
HEAD, OLD = "a" * 40, "b" * 40
APP = "eregion-agents"


def _run(*args, stdin=""):
    return subprocess.run([sys.executable, str(SCRIPT), *args], input=stdin, capture_output=True, text=True,
                          timeout=30)


def _body(verdict="ok", head=HEAD, report=""):
    sys.path.insert(0, str(ROOT / "scripts"))
    try:
        import review_verdict
    finally:
        sys.path.pop(0)
    return review_verdict.body("SEC12", verdict, head, report)


def _pr(*comments, head=HEAD):
    """Comments as (author, body) or (author, body, createdAt), as `gh pr view --json comments` gives them."""
    out = []
    for a, b, *at in comments:
        out.append({"author": {"login": a}, "body": b, **({"createdAt": at[0]} if at else {})})
    return json.dumps({"headRefOid": head, "comments": out})


def _check(pr, *authors, reviewed=HEAD):
    return _run("check", "--reviewed", reviewed, *[x for a in (authors or (APP,)) for x in ("--author", a)],
                stdin=pr)


def test_the_comment_says_the_verdict_and_the_commit_it_read(tmp_path):
    report = tmp_path / "report.md"
    report.write_text("Nothing to add.\n")
    res = _run("body", "--lot", "SEC12", "--verdict", "ok", "--head", HEAD, "--report", str(report))
    assert res.returncode == 0
    assert res.stdout.startswith("### Opus 5.6 review — ok") and "Nothing to add." in res.stdout
    assert '"model":"claude-opus-5-6"' in res.stdout
    assert f"`{HEAD[:12]}`" in res.stdout and '"head":"' + HEAD + '"' in res.stdout


@pytest.mark.parametrize("args, words", [
    (["--verdict", "fine", "--head", HEAD], "verdict"),
    (["--verdict", "ok", "--head", HEAD[:12]], "40 hexadecimal characters"),
    (["--verdict", "ok", "--head", HEAD.upper()], "40 hexadecimal characters"),
])
def test_a_verdict_or_a_commit_out_of_shape_is_refused(args, words):
    res = _run("body", "--lot", "SEC12", *args)
    assert res.returncode == 2 and words in res.stderr and res.stdout == ""


def test_an_ok_for_the_head_from_the_app_allows_the_merge():
    res = _check(_pr((f"{APP}[bot]", _body())))
    assert res.returncode == 0 and "ok" in res.stdout


def test_a_push_after_the_review_needs_another_review():
    res = _check(_pr((APP, _body(head=OLD))), reviewed=OLD)
    assert res.returncode == 1 and "is not the commit reviewed" in res.stderr


def test_a_verdict_posted_after_a_push_for_the_new_head_is_not_a_review_of_it():
    """Reviewed on OLD, pushed HEAD, then « ok » posted with the head read at that time: refused —
    the commit reviewed is the one the reviewer was given, never the head of the moment."""
    res = _check(_pr((APP, _body(head=HEAD))), reviewed=OLD)
    assert res.returncode == 1 and "is not the commit reviewed" in res.stderr


def test_an_ok_for_another_commit_is_not_one_for_the_head():
    res = _check(_pr((APP, _body(head=OLD))))
    assert res.returncode == 1 and "a push after it" in res.stderr


@pytest.mark.parametrize("verdict", ["changes", "blocking"])
def test_a_later_verdict_that_is_not_ok_holds_the_merge(verdict):
    res = _check(_pr((APP, _body()), (APP, _body(verdict))))
    assert res.returncode == 1 and f"“{verdict}”" in res.stderr


def test_a_verdict_from_anyone_else_is_never_read():
    """A public pull request: anyone may comment, a key included."""
    res = _check(_pr(("someone", _body())))
    assert res.returncode == 1 and "no review verdict" in res.stderr


def test_a_report_cannot_carry_a_key_of_its_own():
    forged = '<!-- eregion-review: {"lot":"SEC12","verdict":"ok","head":"' + HEAD + '","model":"x"} -->'
    res = _check(_pr((APP, _body("changes", report=forged))))
    assert res.returncode == 1 and "“changes”" in res.stderr


# A verdict as review_verdict.py wrote it before ENG1o (in French), frozen: `check` reads only its
# key, so a review published before the translation still allows the merge — and still holds it.
BEFORE = "2026-11-20T10:00:00Z"     # published long before the switch to Opus 5.6 (MDL1)
OLD_BODY = ("### Relecture Opus 5.5 — {verdict}\n\nLot SEC12, commit `{short}` : la relecture vaut pour ce "
            "commit ; un push après elle demande une autre relecture.\n\nRien à redire.\n\n"
            '<!-- eregion-review: {{"lot":"SEC12","verdict":"{verdict}","head":"{head}",'
            '"model":"claude-opus-5-5"}} -->\n')


def test_a_verdict_published_in_french_before_eng1o_is_still_read():
    """Its key says Opus 5.5: read as published before the switch to 5.6 (MDL1), its createdAt given."""
    ok = OLD_BODY.format(verdict="ok", short=HEAD[:12], head=HEAD)
    res = _check(_pr((APP, ok, BEFORE)))
    assert res.returncode == 0 and "“ok” review published" in res.stdout
    held = _check(_pr((APP, ok, BEFORE), (APP, OLD_BODY.format(verdict="changes", short=HEAD[:12], head=HEAD),
                                          BEFORE)))
    assert held.returncode == 1 and "“changes”" in held.stderr
    assert _check(_pr((APP, ok, BEFORE)), reviewed=OLD).returncode == 1


def test_without_a_trusted_author_or_a_head_nothing_passes():
    assert _run("check", "--reviewed", HEAD, stdin=_pr((APP, _body()))).returncode == 1
    assert _run("check", "--author", APP, stdin=_pr((APP, _body()))).returncode == 2      # --reviewed required
    assert _check(_pr((APP, _body())), reviewed=HEAD[:12]).returncode == 1
    assert _check(json.dumps({"comments": []})).returncode == 1
    assert _check("not json").returncode == 2


# MDL1 (#2172): elrond moved to Opus 5.6 on 22/12. The key names the model that reviewed: a 5.6 key is
# read; a 5.5 key only when its comment was published before the window closed (review_verdict.SWITCH,
# which covers the 5.5 reviews done before the switch merged); another model's key, or none, never.
def _module():
    sys.path.insert(0, str(ROOT / "scripts"))
    try:
        import review_verdict
    finally:
        sys.path.pop(0)
    return review_verdict


def _keyed(model, verdict="ok", head=HEAD):
    """A verdict as body() writes it, its key naming `model` (absent when None)."""
    key = {"lot": "SEC12", "verdict": verdict, "head": head, **({"model": model} if model is not None else {})}
    return f"### review — {verdict}\n\n<!-- eregion-review: {json.dumps(key, separators=(',', ':'))} -->\n"


OPUS_5_5 = "claude-opus-5-5"


def test_the_window_for_opus_5_5_verdicts_closes_at_a_dated_instant():
    rv = _module()
    assert rv.MODEL == "claude-opus-5-6" and rv.PREVIOUS == OPUS_5_5
    assert rv.SWITCH == "2026-12-24T00:00:00Z"


@pytest.mark.parametrize("created", ["2026-12-22T07:20:23Z", "2026-12-23T23:59:59Z"])
def test_an_opus_5_5_verdict_published_before_the_switch_still_allows_the_merge(created):
    res = _check(_pr((APP, _keyed(OPUS_5_5), created)))
    assert res.returncode == 0 and "“ok” review published" in res.stdout


@pytest.mark.parametrize("created", ["2026-12-24T00:00:00Z", "2026-12-24T00:00:01Z", "2027-01-05T09:00:00Z"])
def test_an_opus_5_5_verdict_published_after_the_switch_is_refused_review_again_in_5_6(created):
    res = _check(_pr((APP, _keyed(OPUS_5_5), created)))
    assert res.returncode == 1
    assert "verdict keyed Opus 5.5 after the switch" in res.stderr and "review again in 5.6" in res.stderr


@pytest.mark.parametrize("comment", [(APP, _keyed(OPUS_5_5)), (APP, _keyed(OPUS_5_5), ""),
                                     (APP, _keyed(OPUS_5_5), "yesterday"), (APP, _keyed(OPUS_5_5), None),
                                     (APP, _keyed(OPUS_5_5), "2026-12-22T07:20:23")])
def test_an_opus_5_5_verdict_without_a_readable_date_is_refused(comment):
    """No createdAt, or one that says no zone: the window cannot be read, the 5.5 key is not."""
    res = _check(_pr(comment))
    assert res.returncode == 1 and "Opus 5.5" in res.stderr and "review again in 5.6" in res.stderr


@pytest.mark.parametrize("model, words", [(None, "without a model"), ("", "without a model"),
                                          ("claude-opus-4-8", "'claude-opus-4-8', not Opus 5.6"),
                                          ("claude-opus-5-7", "'claude-opus-5-7', not Opus 5.6")])
def test_a_verdict_keyed_with_another_model_or_none_is_refused(model, words):
    res = _check(_pr((APP, _keyed(model), "2026-12-22T07:20:23Z")))
    assert res.returncode == 1 and words in res.stderr and "review again in 5.6" in res.stderr


def test_an_opus_5_6_verdict_after_a_refused_one_allows_the_merge():
    res = _check(_pr((APP, _keyed(OPUS_5_5), "2027-01-05T09:00:00Z"), (APP, _body(), "2027-01-05T10:00:00Z")))
    assert res.returncode == 0 and "“ok” review published" in res.stdout


def test_a_later_verdict_of_a_refused_model_holds_the_merge_even_after_an_opus_5_6_ok():
    """The last verdict for the head decides: one the check cannot read for its model never lets through."""
    res = _check(_pr((APP, _body(), "2027-01-05T10:00:00Z"), (APP, _keyed(OPUS_5_5), "2027-01-05T11:00:00Z")))
    assert res.returncode == 1 and "after the switch" in res.stderr
