"""ISO10a (#1691, R-A10, R-A11): the forensic access and the drain say what they leave. Each mutant takes back one
saying: a forensic source read by equality, its prefix no longer counted (M313); the forensic sources unread read
as « none » in place of « perhaps » (M314); the note left out of the card executed and of the announcement (M247);
the drain's outcome without its reach (M248); the closure of a drain announced pending saying « sessions cut »
again, wider than what `ss` saw (M249); a comparison that fails labelling the isolation done `action_failed`
(M219); the card of a check that fails without the note (M250). Measured by tests/unit/test_forensic_signal_source.py and
tests/unit/test_drain_scope.py, and the closure by tests/unit/test_drain_closure.py: each reads what is said (the
outcome, the card, the posts, the closure), never a marker of the code (A0)."""
FORENSIC = "glorfindel/response/forensic_source.py"
AGENT = "glorfindel/agent.py"
NOTE = "glorfindel/isolation_note.py"     # the isolation's notes, out of agent.py since QUN1
RUN = "glorfindel/providers/azure/run_command.py"
CLOSURE = "glorfindel/drain_watch.py"
_SOURCE = "tests/unit/test_forensic_signal_source.py"
_SCOPE = "tests/unit/test_drain_scope.py"

MUTANTS = [
    ("M313", "a forensic source read by equality: an address within its declared prefix no longer said (ISO10a, "
             "R-A10)", FORENSIC,
     "    return [a for a in addresses if any(ipaddress.ip_address(a) in n for n in nets)], \"\"\n",
     "    return [a for a in addresses if any(ipaddress.ip_address(a) == n.network_address for n in nets)], \"\"\n"),
    ("M314", "the forensic sources unread read as « none »: never « perhaps » (ISO10a, R-A10)", FORENSIC,
     "        return list(addresses), _why(exc)\n",
     "        return [], \"\"\n"),
    ("M247", "the signal's forensic source left out of the card executed and of the announcement: the isolation "
             "said held without reserve (ISO10a, R-A10)", NOTE,
     "    if outcome.get(\"forensic_note\"):                 # ISO10a (R-A10): never said held for that source\n"
     "        notes.append(str(outcome[\"forensic_note\"]))\n",
     ""),
    ("M248", "the drain's outcome without its reach: « drained » said wider than the host's TCP (ISO10a, R-A11)",
     RUN,
     "    return {\"status\": \"drained\", **drain_scope()}\n",
     "    return {\"status\": \"drained\"}\n"),
    ("M249", "the closure of a drain announced pending says « sessions cut » again (ISO10a, R-A11)", CLOSURE,
     "        text = f\"Session cut done on {vm}{when}: {DRAIN_CUT}; isolation checked.\"\n",
     "        text = f\"Session cut done on {vm}{when}: sessions cut, isolation checked.\"\n"),
    ("M219", "a comparison of the signal's addresses that raises makes the isolation done `action_failed` "
             "(ISO10a c1, R-A10)", FORENSIC,
     "    except Exception as exc:                     # noqa: BLE001 — the isolation done stays done: perhaps\n"
     "        found, why = [], _why(exc)\n",
     "    except Exception:\n"
     "        raise\n"),
    ("M250", "the card of a check that fails without the signal's forensic source (ISO10a c1, R-A10)", AGENT,
     "    if escalate and outcome.get(\"forensic_note\"):    # ISO10a (R-A10): the card of the check says it too\n"
     "        escalation_reason += f\" — {outcome['forensic_note']}\"\n",
     ""),
]

TESTS = {"M313": _SOURCE, "M314": _SOURCE, "M247": _SOURCE, "M248": _SCOPE,
         "M249": "tests/unit/test_drain_closure.py::test_a_cut_read_drained_at_the_next_pass_is_closed_once_by_the_webhook",
         "M219": _SOURCE, "M250": _SOURCE}
