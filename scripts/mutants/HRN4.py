"""HRN4 (#1500), Jonathan's decisions of 02/12 on HRN3: the refresh of the harness's attestation (scripts/harness_attest.py
--refresh) lets a case new to the harness into the reference only right on every draw, and is judged against the
previous signed attestation AND a fixed anchor (requirements/harness-anchor.json: the 1.0's, designated once, named by
its tag and its sha256, believed signed as the previous one).
M9655–M9656: a new case wrong let in; a new case right on one draw only let in.
M9657–M9662: the anchor never read; judged against the previous one instead; another attestation than the anchor's
believed; the anchor believed unsigned; the anchor gone since the release, judged without it; the anchor on other runs.
Measured by tests/unit/test_harness_refresh.py."""
ATT = "scripts/harness_attest.py"
_T = "tests/unit/test_harness_refresh.py"

MUTANTS = [
    ("M9655", "a case new to the harness enters the reference wrong: never judged, its error becomes the norm (HRN4)",
     ATT,
     "        alone = unproven_new(today, signed, model)\n",
     "        alone = []\n"),
    ("M9656", "a case new to the harness enters the reference right on one draw of three (HRN4)", ATT,
     '            and not (c["draws"] and all(d.get("good") is True for d in c["draws"]))]\n',
     '            and not (c["draws"] and any(d.get("good") is True for d in c["draws"]))]\n'),
    ("M9657", "the fixed anchor never read: the tolerance adds up from one refresh to the next (HRN4)", ATT,
     "        anchor, anchored = designated_anchor(tag), None\n",
     "        anchor, anchored = None, None\n"),
    ("M9658", "the fixed anchor believed whatever attestation its tag carries, not the one of its sha256 (HRN4)", ATT,
     '    if body is None or hashlib.sha256(body).hexdigest() != anchor["sha256"]:\n',
     "    if body is None:\n"),
    ("M9659", "the fixed anchor's attestation believed without its signature (HRN4)", ATT,
     "        doc = signed_attestation(cd, ref, pinned, cosign)\n",
     "        doc = json.loads(body)\n"),
    ("M9660", "the fixed anchor the release carries gone from the checkout: judged against the previous one alone "
     "(HRN4)", ATT,
     "    if released is not None and mine != released:\n",
     "    if False:\n"),
    ("M9661", "today's run judged against the previous attestation in place of the fixed anchor (HRN4)", ATT,
     "                ja = judged(cd, today, a_pass, model, tag, a_day, a_changed, dep=a_ref, against=against)\n",
     "                ja = judged(cd, today, signed, model, tag, a_day, a_changed, dep=tag, against=against)\n"),
    ("M9662", "the fixed anchor on other runs or draws than today's: refused after the paid call, or a drift "
     "missed (HRN4)", ATT,
     '    if runs != int(p.get("runs") or 0) or str(p.get("draws")) != draws:\n',
     "    if False:\n"),
]
TESTS = {
    "M9655": f"{_T}::test_a_new_case_wrong_on_one_draw_writes_nothing_and_is_named",
    "M9656": f"{_T}::test_a_new_case_wrong_on_one_draw_writes_nothing_and_is_named",
    "M9657": f"{_T}::test_a_drift_from_the_anchor_alone_writes_nothing",
    "M9658": f"{_T}::test_an_anchor_naming_other_bytes_runs_nothing",
    "M9659": f"{_T}::test_an_anchor_not_believed_signed_runs_nothing",
    "M9660": f"{_T}::test_an_anchor_gone_or_changed_since_the_release_runs_nothing",
    "M9661": f"{_T}::test_a_drift_from_the_anchor_alone_writes_nothing",
    "M9662": f"{_T}::test_an_anchor_on_other_runs_runs_nothing",
}
