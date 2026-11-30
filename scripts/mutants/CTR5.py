"""CTR5 (#1375): the provider interface whole — every check, read and hook the core reads declared with a
default that claims nothing (glorfindel/providers/declared.py), the readiness that says what an adapter
leaves to them, the major each adapter declares, refused when it differs (glorfindel/providers/interface.py),
the test that reads the core and the one that holds the docs' examples to the signatures
(tests/unit/test_provider_interface.py).

M8761: a check's default that says « ready »; M8762: the readiness silent on the hooks not followed;
M8763: `unprovided` that never lists a hook; M8764: `provided` that hands the interface's default out as
a hook; M8765: the major not read; M8766: `True` read as the major 1; M8767: the reading of the core that
misses a `getattr`; M8768: a doc example's default not compared; M8769: a hook's default that keeps
quiet; M8770: a read's default that answers « Linux » for a VM it never read."""
DECLARED = "glorfindel/providers/declared.py"
ITF = "glorfindel/providers/interface.py"
_P = "tests/unit/test_provider_interface.py"
_I = f"{_P}::"
_T = "tests/unit/test_contracts.py::"

MUTANTS = [
    ("M8761", "the default of check_permissions says the rights are all there: an adapter that never read "
              "them reads « ready » (CTR5)",
     DECLARED,
     '        return {"ok": False, "error": not_done(self, "check_permissions")}\n',
     '        return {"ok": True, "missing": []}\n'),
    ("M8762", "the readiness keeps quiet on the hooks an adapter does not follow: the session cut, the "
              "orphan rules, an altered quarantine left undone, and nothing says it (CTR5)",
     "glorfindel/readiness.py",
     '    if gaps["follows"]:\n',
     "    if False:\n"),
    ("M8763", "`unprovided` never lists a hook: what an adapter does not follow said by no one (CTR5)",
     ITF,
     '            "follows": [n for n in FOLLOWS if provided(connector, n) is None]}\n',
     '            "follows": []}\n'),
    ("M8764", "`provided` hands the interface's default out as the adapter's hook: the core calls what "
              "raises, and the readiness says nothing (CTR5)",
     ITF,
     "    if default is not None and getattr(type(connector), name, None) is default:\n",
     "    if False:\n"),
    ("M8765", "the major an adapter declares is not read: an adapter of the interface 2 accepted (CTR5)",
     ITF,
     "    if isinstance(major, bool) or not isinstance(major, int) or major != INTERFACE_VERSION[0]:\n",
     "    if isinstance(major, bool) or not isinstance(major, int):\n"),
    ("M8766", "`interface_major=True` read as the major 1 — a boolean is no number (CTR5)",
     ITF,
     "    if isinstance(major, bool) or not isinstance(major, int) or major != INTERFACE_VERSION[0]:\n",
     "    if not isinstance(major, int) or major != INTERFACE_VERSION[0]:\n"),
    ("M8767", "the reading of the core misses `getattr(connector, …)`: a hook read so without the interface "
              "passes (CTR5)",
     _P,
     '_READERS = ("getattr", "hasattr", "provided")\n',
     '_READERS = ("hasattr", "provided")\n'),
    ("M8768", "a doc example's defaults never compared: `snapshot(…, wait=False)` in CONTRIBUTING.md passes "
              "(CTR5)",
     _P,
     "                if (d is None) != (p.default is p.empty) or (d is not None and ast.literal_eval(d) != "
     "p.default):\n",
     "                if False:\n"),
    ("M8769", "the default of follow_drain keeps quiet (None, « still running ») instead of saying it does "
              "not follow the session cut (CTR5)",
     DECLARED,
     '        raise NotProvided(not_done(self, "follow_drain"))\n',
     "        return None\n"),
    ("M8770", "the default of vm_os answers « linux » for a VM it never read: a Windows VM's open sessions "
              "unsaid (CTR5)",
     DECLARED,
     '        raise NotProvided(not_done(self, "vm_os"))\n',
     '        return "linux"\n'),
]

TESTS = {
    "M8761": f"{_I}test_an_adapter_of_the_interface_only_passes_the_readiness_saying_what_it_does_not "
             f"{_T}test_the_adapter_samples_hold_the_interface",
    "M8762": f"{_I}test_an_adapter_of_the_interface_only_passes_the_readiness_saying_what_it_does_not",
    "M8763": f"{_I}test_an_adapter_of_the_interface_only_passes_the_readiness_saying_what_it_does_not "
             f"{_I}test_an_adapter_that_provides_a_hook_is_not_said_for_it",
    "M8764": f"{_I}test_provided_reads_the_adapters_own_never_the_interfaces_default",
    "M8765": f"{_I}test_an_adapter_of_another_major_is_refused",
    "M8766": f"{_I}test_an_adapter_of_another_major_is_refused",
    "M8767": f"{_I}test_a_name_read_without_the_interface_is_seen",
    "M8768": f"{_I}test_an_example_that_diverges_from_a_signature_is_red",
    "M8769": f"{_I}test_provided_reads_the_adapters_own_never_the_interfaces_default "
             f"{_T}test_the_adapter_samples_hold_the_interface",
    "M8770": f"{_T}test_the_adapter_samples_hold_the_interface",
}
