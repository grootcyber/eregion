"""ISO6 phase 2 (#1535): the sessions a VM holds open, in the in-memory Azure (tests/unit/fake_sessions.py) — the
bench's measure of 08/12 (an open session survives a block, a new one is refused), played with the code's cut
(ISO6b) and the isolation's drain (L7) on sessions that exist. M5683–M5685, measured by
tests/unit/test_fake_sessions.py; the machine's I3K (tests/unit/test_invariants.py) judges the first two when its
draws meet them. None is a mutant of M2520–M2524: those take the cut's proof, its whole filter, its verdict, SID1,
a card's proof. M5683 and M5684 (the filter's IPv4 form, the count's filter) are read by test_block_cut.py's text of
the script too; M5685 is caught by the fake's sessions alone: every `not dst …` is still in the drain's script
(test_glorfindel.py's text of it holds), only a session the drain must leave tells the filter's meaning apart."""
DRAIN = "glorfindel/providers/azure/block_drain.py"
ISOLATION = "glorfindel/providers/azure/isolation.py"

MUTANTS = [
    ("M5683", "the cut's filter without the address's IPv4 form: the attacker's session on an IPv4 socket (sshd's "
              "own, the usual) survives the cut, the count blind to it too — said cut, the block verified, the "
              "attacker logged in keeps the hand (ISO6, the fake's sessions)", DRAIN,
     "        flt = f\"( dst {addr} or dst [::ffff:{addr}] )\"",
     "        flt = f\"( dst [::ffff:{addr}] )\""),
    ("M5684", "the count without its filter: every established session of the VM counted as the attacker's — the "
              "operator's open session makes the cut `partial`, the block said not held, a false alarm on any VM "
              "someone is logged in to (ISO6, the fake's sessions; test_block_cut.py reads its text alone)", DRAIN,
     "        f\"if out=$(ss -Htn state established {flt} 2>/dev/null); \"",
     "        f\"if out=$(ss -Htn state established 2>/dev/null); \""),
    ("M5685", "the isolation drain's platform exceptions joined by `or`: each `not dst …` still written, but `ss` "
              "reads `and` and `or` at one rank from left to right, `((¬lo4 ∧ ¬::1) ∨ ¬wire) ∧ ¬imds` — the VM "
              "agent's link to the WireServer (the way Run Command comes in) and the loopback's cut with the rest, "
              "IMDS's alone left; the next Run Command (a lift's, a forensic one) waits on an agent cut off from the "
              "platform (ISO6, the fake's sessions: the script's words unchanged)", ISOLATION,
     "        \"and not dst 168.63.129.16 and not dst 169.254.169.254 )\"",
     "        \"or not dst 168.63.129.16 and not dst 169.254.169.254 )\""),
]
_T = "tests/unit/test_fake_sessions.py"
TESTS = {"M5683": _T, "M5684": _T, "M5685": _T}
