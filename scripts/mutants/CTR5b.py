"""CTR5b (#1864): `perimeter_nsg_now` declared as a hook of the provider interface (glorfindel/providers/declared.py),
read by the reassertion through `provided(…, on_class=True)` (glorfindel/reassert_gone.py, `refused_elsewhere`), and
the reading of the core that sees a read on the class of a connector, `getattr(type(connector), …)`
(tests/unit/test_provider_interface.py, `_receiver`).

M5595: the reading of the core blind to `type(connector)` again — the read of RSM3 escaped CTR5 so; M5596: the
reassertion that reads `perimeter_nsg_now` on the instance, past the declared way — an adapter that keeps the
interface's default (AWS, the sample) has every put-back of a perimeter pair refused « unread »."""
_P = "tests/unit/test_provider_interface.py"
_I = f"{_P}::"

MUTANTS = [
    ("M5595", "the reading of the core no longer takes `type(connector)` for a connector: a member read on the "
              "class, undeclared, passes it, as `perimeter_nsg_now` did before CTR5b",
     _P,
     '        if isinstance(f, ast.Name) and f.id == "type" and len(node.args) == 1:   # type(connector): its '
     'class (CTR5b)\n            return _receiver(node.args[0])\n',
     ""),
    ("M5596", "the reassertion reads `perimeter_nsg_now` on the instance, past the declared way: an adapter that "
              "keeps the interface's default is asked, its default raises, every put-back of its perimeter "
              "pairs refused « unread » (CTR5b)",
     "glorfindel/reassert_gone.py",
     '    read = provided(connector, "perimeter_nsg_now", on_class=True)\n',
     '    read = getattr(connector, "perimeter_nsg_now", None)\n'),
]

TESTS = {
    "M5595": f"{_I}test_a_name_read_without_the_interface_is_seen "
             f"{_I}test_a_read_on_the_class_of_a_connector_is_seen_and_perimeter_nsg_now_is_declared",
    "M5596": f"{_I}test_a_put_back_on_an_adapter_that_cannot_say_the_subnets_nsg_asks_nothing",
}
