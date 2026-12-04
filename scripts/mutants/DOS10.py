"""DOS10 (#1601): the dossier knows Glorfindel by its token too, as the door does — on Imladris a managed
identity, no AZURE_CLIENT_ID nor GLORFINDEL_OWN_CALLERS: its gestures were « not recognised ». One read of the
token for the door and the dossier (`activity.token_ids_of`); the adapter gives its ids with its reading of the
activity log (`Reading.own`), the dossier's F5a adds them to the configured ids it reads itself
(`dossier_platform.own_ids`). Each mutant takes a guard back: the dossier's F5a deaf to the reading's identity
(M9698), the adapter that no longer gives it (M9699), a token unreadable that erases the configured ids in the
core (M9700), a token unreadable not said (M9701), an exception's message in the fact, not its type alone
(M9727). M9698–M9701, M9727, measured by tests/unit/test_dossier_reads.py.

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
    ("M9700", "a token unreadable erases the configured ids in the dossier's core: Glorfindel's gestures « not "
     "recognised » though GLORFINDEL_OWN_CALLERS names it (DOS10)", PLATFORM,
     "    return frozenset(out), why\n",
     "    return (frozenset() if why else frozenset(out)), why\n"),
    ("M9701", "a token unreadable not said: the configured ids alone read as the whole identity (DOS10)", PLATFORM,
     '    alone = f" ({why}: Glorfindel known by its configured ids alone)" if why else ""\n',
     '    alone = ""\n'),
    ("M9727", "a token unreadable said by its exception's message, not its type alone: an error of the token, "
     "which can name an application or a tenant, in the dossier, the console and the notice (DOS10)", ACTIVITY,
     '        why = f"Glorfindel\'s token unreadable: {type(exc).__name__}"\n',
     '        why = f"Glorfindel\'s token unreadable: {exc}"\n'),
]

TESTS = {
    "M9698": f"{_T}test_on_a_managed_identity_the_dossier_knows_glorfindels_gestures_by_its_token",
    "M9699": f"{_T}test_on_a_managed_identity_the_dossier_knows_glorfindels_gestures_by_its_token",
    "M9700": f"{_T}test_a_token_unreadable_keeps_the_configured_ids_and_says_it",
    "M9701": f"{_T}test_a_token_unreadable_keeps_the_configured_ids_and_says_it",
    "M9727": f"{_T}test_a_token_unreadable_keeps_the_configured_ids_and_says_it",
}
