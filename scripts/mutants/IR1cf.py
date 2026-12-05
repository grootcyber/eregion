"""IR1cf (#1603): the identity executor (docs/design/reponse-identite.md §3.3, §9.2, §9.4, §9.14).

The executor (glorfindel/identity_executor.py): M9752 makes no card of a critical refusal — a forged request,
an approval of another hand, unseen; M9753 takes the operator's critical refusals out of its list — IR1cm's
``target_mismatch`` (8 characters of another principal) without a card; M9754 calls Graph without its register
written first — a crash between the two would replay the verb; M9755 enables a principal identity did not
disable (its way back unbounded); M9756 acts on a proposal older than a day; M9757 believes a card that no
longer waits (the card not read again); M9758 disables a principal whose name names several; M9761 reads
never_target only after Graph (and on the target's own id, never); M9762 takes a name typed that is not Graph's;
M9763 acts when the workspace no longer holds the evidence.

After the review r1: M9808 believes the contract without reading its verdict; M9809 lets a request wait for its
approval without its signature checked — a forged one, on a card that waits, never judged nor carded; M9810
does not read the card again just before the claim — a card closed while the guards are read, acted on; M9811
judges the rate before never_target and the evidence — a card held hides a critical refusal; M9812 takes a card
that proposes the enabling for a forward verb; M9813 makes no card of a verb whose outcome is not known.

The register (glorfindel/identity_register.py): M9759 lets a second verb run on one card; M9760 lets a second
verb run in the hour on the test tenant (option C, Jonathan 04/12).

Measured by tests/unit/test_identity_executor.py."""
_T = "tests/unit/test_identity_executor.py"
EX = "glorfindel/identity_executor.py"
REG = "glorfindel/identity_register.py"

MUTANTS = [
    ("M9752", "a critical refusal of the identity queue makes no card (IR1cf)", EX,
     "        if code in CRITICAL or code in UNAVAILABLE or code in RATE:\n",
     "        if code in UNAVAILABLE or code in RATE:\n"),
    ("M9753", "the operator's critical refusals (IR1cm's target_mismatch) out of identity's critical list (IR1cf)",
     EX,
     'CRITICAL = iq.CRITICAL | {"too_long"} | iop.CRITICAL\n',
     'CRITICAL = iq.CRITICAL | {"too_long"}\n'),
    ("M9754", "Graph called with no verb written in identity's register first (IR1cf)", EX,
     "            self.register.claim(key, card=req.card_id, verb=req.verb, target=req.target, request=req.id,\n",
     "            (lambda *a, **k: None)(key, card=req.card_id, verb=req.verb, target=req.target, request=req.id,\n"),
    ("M9755", "the way back enables a principal identity did not disable (IR1cf)", EX,
     "            why = self.register.undone_by_me(req.proposal, FORWARD)\n",
     '            why = ""\n'),
    ("M9756", "a proposal older than a day acted on (IR1cf)", EX,
     "        if forward and now - issued > timedelta(seconds=iq.PROPOSAL_MAX_AGE_S):\n",
     "        if False:\n"),
    ("M9757", "a card no longer pending believed: the card not read again (IR1cf)", EX,
     "        return iq.proposal_refusal(card, req, watch_public=self.watch_public, consumed=consumed)\n",
     '        return iq.proposal_refusal(dict(card or {}, status="pending"), req, watch_public=self.watch_public, '
     "consumed=consumed)\n"),
    ("M9758", "a principal whose display name names several disabled (IR1cf)", EX,
     "            if len(named) != 1 or _guid(named[0].get(\"id\")) != _guid(req.target):\n",
     "            if not named:\n"),
    ("M9759", "a second verb on one card (IR1cf, option C)", REG,
     "            if len(ran) >= PER_CARD:\n",
     "            if len(ran) > PER_CARD:\n"),
    ("M9760", "a second verb in the hour on the test tenant (IR1cf, option C)", REG,
     "        if len(recent) >= PER_HOUR:\n",
     "        if len(recent) > PER_HOUR:\n"),
    ("M9761", "never_target not read before Graph, on the proposal's own ids (IR1cf)", EX,
     "            if oid and self.scope.never.covers(oid):\n",
     "            if False:\n"),
    ("M9762", "a name typed that is not the one Graph reads taken (IR1cf)", EX,
     '            if approval is None or approval.typed != sp.get("displayName"):\n',
     "            if approval is None:\n"),
    ("M9763", "a proposal acted on when the workspace no longer holds its evidence (IR1cf)", EX,
     "        if holds is not True:\n",
     "        if holds is None:\n"),
    ("M9808", "identity's contract read again but its verdict not believed (IR1cf r1)", EX,
     "        if not verdict.allows(req.verb):\n",
     "        if False:\n"),
    ("M9809", "a request left to wait for its approval without its signature checked (IR1cf r1)", EX,
     "            iq._signed_by(doc, service, self.pins)\n",
     "            pass\n"),
    ("M9810", "the card not read again just before the claim (IR1cf r1)", EX,
     "        self._still_pending(req)\n",
     "        pass\n"),
    ("M9811", "the rate judged before never_target and the evidence (IR1cf r1)", EX,
     '        target = proposal["target"]\n',
     "        held = self.register.rate_refusal(req.card_id, req.verb, now)\n"
     "        if held:\n"
     "            raise iq.Refused(held.code, held.detail)\n"
     '        target = proposal["target"]\n'),
    ("M9812", "a card that proposes the enabling taken for a forward verb (IR1cf r1)", EX,
     '            if proposal["verb"] != FORWARD:\n',
     "            if False:\n"),
    ("M9813", "no card for a verb whose outcome is not known (IR1cf r1)", EX,
     "    def _uncertain(self, key: str, verb: str, target: str, card: str, why: str) -> None:\n",
     "    def _uncertain(self, key: str, verb: str, target: str, card: str, why: str) -> None:\n"
     "        return\n"),
]
# Each mutant's test by its file — no method call: the night's guard reads this file (scripts/night_guard.py).
_BY_FILE = {EX: _T, REG: _T}
TESTS = {m[0]: _BY_FILE[m[2]] for m in MUTANTS}
