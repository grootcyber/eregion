"""DOC8 (#1155): a changelog fragment says "Tests:", the French spacing before the colon refused. M7410–M7412."""
MUTANTS = [
    ("M7410", "scripts/release.py accepts a fragment's « - Tests : » again: the refusal of FRENCH_TESTS removed (DOC8)",
     "scripts/release.py",
     '            if FRENCH_TESTS.match(line):\n'
     '                raise ValueError(f"line {i}: “Tests :” — in English, “Tests:”, no space before the colon")\n',
     ""),
    ("M7411", "scripts/release.py lets a no-break space before the colon through: left out of FRENCH_TESTS (DOC8)",
     "scripts/release.py", 'FRENCH_TESTS = re.compile(r"\\s*[-*]\\s+Tests[ \\t\\u00a0\\u202f]+:")\n',
     'FRENCH_TESTS = re.compile(r"\\s*[-*]\\s+Tests[ \\t\\u202f]+:")\n'),
    ("M7412", "scripts/release.py lets a narrow no-break space before the colon through: left out of FRENCH_TESTS (DOC8)",
     "scripts/release.py", 'FRENCH_TESTS = re.compile(r"\\s*[-*]\\s+Tests[ \\t\\u00a0\\u202f]+:")\n',
     'FRENCH_TESTS = re.compile(r"\\s*[-*]\\s+Tests[ \\t\\u00a0]+:")\n'),
]
TESTS = {"M7410": "tests/unit/test_release.py::test_a_malformed_fragment_is_refused_and_nothing_is_written",
         "M7411": "tests/unit/test_release.py::test_a_malformed_fragment_is_refused_and_nothing_is_written",
         "M7412": "tests/unit/test_release.py::test_a_malformed_fragment_is_refused_and_nothing_is_written"}
