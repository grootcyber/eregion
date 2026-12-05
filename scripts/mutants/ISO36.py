"""ISO36 (#1758, the review of ISO34: a quarantine refusal only read again, at a put-back or an isolation asked again
while one stands, went to the readiness gate dated now, as if tried). Each mutant takes a piece back: the placement
no longer marks a refusal read again (M489); the readiness reserve dated now whatever was tried (M490); the
isolation's outcome told the gate as a try (M491); the NICs not tried again dropped from the isolation's answer
(M492); the put-back's card silent on it (M493); a refusal read again, then really tried and refused anew with the
same first line, still marked not tried (M496, its review r1). M489–M493 and M496, measured by
tests/unit/test_glorfindel.py, tests/unit/test_readiness.py and tests/unit/test_reassert.py."""
REFUSAL = "glorfindel/providers/azure/quarantine_refusal.py"
READINESS = "glorfindel/readiness.py"
REASSERT = "glorfindel/reassert.py"
ISOLATION = "glorfindel/providers/azure/isolation.py"
_G = "tests/unit/test_glorfindel.py::"
_FLOW = _G + "test_a_refusal_read_again_keeps_its_date_and_is_said_not_tried_again"
_ANEW = _G + "test_a_refusal_read_again_then_tried_and_refused_anew_is_a_try_of_now"
_NOTED = _G + "test_a_refusal_not_retried_is_noted_on_its_placement_and_said_by_nic"
_GATE = "tests/unit/test_readiness.py::test_a_refusal_not_tried_again_keeps_the_date_of_its_last_try_and_says_so"
_CARD = "tests/unit/test_reassert.py::test_a_put_back_that_did_not_try_its_refused_quarantine_again_says_so_on_its_card"

MUTANTS = [
    ("M489", "a refusal read again at a put-back no longer marked on its placement: dated and said as a try of now "
             "(ISO36)", REFUSAL,
     "    return {\"quarantine_error\": error, **({\"quarantine_not_retried\": True} if kept and error == kept else {})}\n",
     "    return {\"quarantine_error\": error}\n"),
    ("M490", "the readiness reserve dated now, whatever was tried: « refused again » and « not tried » alike (ISO36)",
     READINESS,
     "            \"at\": _now() if tried else last.get(\"at\"), \"errors\": [str(e)[:200] for e in (errors or [])][:3],\n",
     "            \"at\": _now(), \"errors\": [str(e)[:200] for e in (errors or [])][:3],\n"),
    ("M491", "an isolation that tried nothing told the readiness gate as a try (ISO36)", REFUSAL,
     "            tried = any(p.get(\"quarantine_error\") and not p.get(\"quarantine_not_retried\") for p in placements)\n",
     "            tried = True\n"),
    ("M492", "the NICs whose quarantine is not tried again dropped from the isolation's answer (ISO36)", REFUSAL,
     "            for p in placements if p.get(\"quarantine_error\") and p.get(\"quarantine_not_retried\")]\n",
     "            for p in placements if False]\n"),
    ("M493", "the put-back's card silent on a quarantine not tried again (ISO36)", REASSERT,
     "        left += f\" {put['quarantine_note']}.\" if isinstance(put, dict) and put.get(\"quarantine_note\") else \"\"\n",
     "        left += \"\"\n"),
    ("M496", "a refusal read again, then tried and refused anew with the same first line, still marked not tried "
             "and dated as the old try (ISO36, r1)", ISOLATION,
     "                    quarantine_error, kept = _first_line(exc)[:_ERR_MAX], \"\"     # tried, refused anew (ISO36)\n",
     "                    quarantine_error = _first_line(exc)[:_ERR_MAX]\n"),
]
TESTS = {
    "M489": _FLOW + " " + _NOTED,
    "M490": _FLOW + " " + _GATE,
    "M491": _FLOW,
    "M492": _FLOW + " " + _NOTED,
    "M493": _CARD,
    "M496": _ANEW,
}
