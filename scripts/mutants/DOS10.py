"""DOS10 (#1601): the dossier knows Glorfindel by its token too, as the door does — on Imladris a managed
identity, no AZURE_CLIENT_ID nor GLORFINDEL_OWN_CALLERS: its gestures were « not recognised ». One read of the
token for the door and the dossier (`activity.token_ids_of`, `own_identities_of`); the adapter gives it with its
reading of the activity log (`Reading.own`), the dossier's F5a reads it (`dossier_platform.own_ids`). Each
mutant takes a guard back: the dossier's F5a deaf to the reading's identity (M9698), the adapter that no longer
gives it (M9699), a token unreadable that erases the configured ids (M9700), a token unreadable not said
(M9701). M9698–M9701, measured by tests/unit/test_dossier_reads.py.

Form loaded by scripts/mutation_check.py: MUTANTS (id, description, file, old, new) and TESTS (its ids
→ the tests that catch it); paths as plain strings.
"""
PLATFORM = "glorfindel/dossier_platform.py"
READS = "glorfindel/providers/azure/dossier_reads.py"
ACTIVITY = "glorfindel/providers/azure/activity.py"

_T = "tests/unit/test_dossier_reads.py::"

MUTANTS = [
    ("M9698", "the dossier's F5a reads the configured ids alone: on a managed identity, Glorfindel's gestures "
     "« not recognised » (DOS10)", PLATFORM,
     '    out |= {str(i).strip().lower() for i in getattr(reading, "own", None) or () if str(i).strip()}\n',
     "    pass\n"),
    ("M9699", "the adapter's reading of the activity log no longer says who Glorfindel is: its token's ids never "
     "reach the dossier (DOS10)", READS,
     "        return self._with_own(out), calls\n",
     "        return out, calls\n"),
    ("M9700", "a token unreadable erases the configured ids: Glorfindel's gestures « not recognised » though "
     "GLORFINDEL_OWN_CALLERS names it (DOS10)", ACTIVITY,
     "    return configured_identities() | token_ids, why\n",
     "    return (set() if why else configured_identities()) | token_ids, why\n"),
    ("M9701", "a token unreadable not said: the configured ids alone read as the whole identity (DOS10)", PLATFORM,
     '    alone = f" ({why}: Glorfindel known by its configured ids alone)" if why else ""\n',
     '    alone = ""\n'),
]

TESTS = {
    "M9698": f"{_T}test_on_a_managed_identity_the_dossier_knows_glorfindels_gestures_by_its_token",
    "M9699": f"{_T}test_on_a_managed_identity_the_dossier_knows_glorfindels_gestures_by_its_token",
    "M9700": f"{_T}test_a_token_unreadable_keeps_the_configured_ids_and_says_it "
             f"{_T}test_the_door_and_the_dossier_read_glorfindels_token_by_one_code",
    "M9701": f"{_T}test_a_token_unreadable_keeps_the_configured_ids_and_says_it",
}
