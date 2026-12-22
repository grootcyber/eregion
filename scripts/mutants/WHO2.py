"""WHO2 (#2021): the injector known on a card of the control plane, and an exercise there only when it made the
operation — glorfindel/injector_identity.py, glorfindel/caller_who.py (`known`, `named`, `refusal`, `source`,
`with_window`), `_cycle_source` in glorfindel/agent.py. M6122–M6131: `known` ignoring the injector; the `and`
of the source weakened to `or` (a window alone an exercise again); the variable unset read as no refusal; a row
naming no caller read as the injector's; a signal from inside the VM losing its window's mark; the injector
read before the operator; the injector compared without lower case; a list with a bad entry accepted in part;
the card without its mark `not_by_injector`; the phrase without its label.
Measured by tests/unit/test_who_injector.py."""
AGENT = "glorfindel/agent.py"
WHO = "glorfindel/caller_who.py"
INJ = "glorfindel/injector_identity.py"
_T = "tests/unit/test_who_injector.py"

MUTANTS = [
    ("M6122", "`known` ignores the injector: Orodruin's operation never known, never an exercise (WHO2)", WHO,
     "    if made:\n        return KNOWN_INJECTOR, made\n",
     ""),
    ("M6123", "the source's `and` weakened to `or`: a window alone an exercise, whoever made it (WHO2)", WHO,
     "    if window[0] == EXERCISE and not refusal(who, _injector_of(window)):\n",
     "    if window[0] == EXERCISE or not refusal(who, _injector_of(window)):\n"),
    ("M6124", "the injectors' list unset or unreadable read as no refusal: the safe side inverted (WHO2)", WHO,
     "    if unread:\n        return unread\n",
     "    if unread:\n        return \"\"\n"),
    ("M6125", "a row of the control plane naming no caller read as the injector's: an exercise (WHO2)", WHO,
     "        return NO_CALLER\n",
     "        return \"\"\n"),
    ("M6126", "a signal from inside the VM (no caller) loses its window's mark: real (WHO2)", AGENT,
     "        return window\n    except Exception:  # labelling must never break a cycle\n",
     "        return \"real\", \"\"\n    except Exception:  # labelling must never break a cycle\n"),
    ("M6127", "the injector read before the operator: an operator's id in both lists makes an exercise (WHO2)", WHO,
     "    if seen & NeverTarget.from_env().operators:\n        return KNOWN_OPERATOR, None\n"
     "    if _restores(oid):\n        return KNOWN_RESTORE, None\n"
     "    made = _injector(oid, app)\n    if made:\n        return KNOWN_INJECTOR, made\n",
     "    made = _injector(oid, app)\n    if made:\n        return KNOWN_INJECTOR, made\n"
     "    if seen & NeverTarget.from_env().operators:\n        return KNOWN_OPERATOR, None\n"
     "    if _restores(oid):\n        return KNOWN_RESTORE, None\n"),   # WHO6: re-anchored, the restore between
    ("M6128", "the injector compared without lower case: its id in capitals not known (WHO2)", INJ,
     "        key = str(oid or \"\").strip().lower() or str(app or \"\").strip().lower()\n",
     "        key = str(oid or \"\").strip() or str(app or \"\").strip()\n"),
    ("M6129", "a list with an entry that is no object id accepted in part: a typo, an injector all the same (WHO2)",
     INJ,
     "            refused = refused or bool(bad)\n",
     "            refused = refused\n"),
    ("M6130", "the card real in a window without its mark `not_by_injector`: it does not say why (WHO2)", WHO,
     "    marks = [m for m in MARKS if m in who[\"marks\"] or m == mark]\n",
     "    marks = list(who[\"marks\"])\n"),
    ("M6131", "the card's phrase without its label: Orodruin said by its raw id only (WHO2)", WHO,
     "    return f\"{label[0]} ({label[1]}, {said(caller)})\" if label else said(caller)\n",
     "    return said(caller)\n"),
]

TESTS = {f"M{n}": _T for n in range(6122, 6132)}
