"""VRF1 (#1894; Jonathan's decision, relayed by Driver on 08/12): the 🔎 Verify of an identity card's plan says what
it reads and what its answer means — a reading, never a verdict. Each mutant takes a piece back: the button without
its bubble (M6032); an answer without its line of meaning, « NOT held » read as an alarm (M6033); the test tenant's
reader not configured no longer recognised, only the variables its reason names left (M6034); the toast without its
meaning (M6035). M6032–M6035, measured by tests/unit/test_console_identity_verify.py."""
JS = "eregion_console/static/glorfindel.js"
_T = "tests/unit/test_console_identity_verify.py::"

MUTANTS = [
    ("M6032", "the Verify button without its bubble (VRF1)", JS,
     """ title="${_attr(_VERIFY_TIP)}">🔎 Verify</button>""", """>🔎 Verify</button>"""),
    ("M6033", "an answer of Verify without its line of meaning: « NOT held » read as an alarm (VRF1)", JS,
     """\n      <div class="vrf-means" style="color:var(--dim);font-size:10px">${_attr(_checkMeaning(c))}</div>${items}</div>`;""",
     """${items}</div>`;"""),
    ("M6034", "the test tenant's reader not configured no longer recognised as a missing reader (VRF1)", JS,
     """const _NO_READER = ["Graph of the card's tenant (", "the test tenant's reader is not configured"];""",
     """const _NO_READER = ["Graph of the card's tenant ("];"""),
    ("M6035", "the toast of Verify without its meaning (VRF1)", JS,
     """ + (means ? ' — ' + means : ''), 10000);""", """, 10000);"""),
]
TESTS = {
    "M6032": _T + "test_verify_says_in_its_bubble_what_it_reads_and_that_it_judges_nothing",
    "M6033": _T + "test_each_answer_says_under_it_what_it_means",
    "M6034": _T + "test_an_unreadable_for_want_of_a_reader_of_its_tenant_says_so_in_plain_words",
    "M6035": _T + "test_the_toast_says_the_answer_and_what_it_means",
}
