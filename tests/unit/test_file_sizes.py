"""WCH1 (#1019): no file too big, no giant function — to test the most in unit tests (the maintainer's
decision, 21/11).

Two guards. The product's big files (`CAPS`) each hold a ceiling, set at their size when WCH1 landed: a
file over its ceiling fails here, and so does a file that slimmed well below it (more than `SLACK` lines):
its ceiling then comes down to its size, in the same change — the ratchet, a ceiling only ever goes
down. A change that must add to one of these files takes as many lines out of it first (into a module of
their own, as WCH1 did with the watch); raising a ceiling is no fix. And the package born of the split,
glorfindel/watch/: no module beyond MODULE_MAX lines, no function nor method beyond FUNCTION_MAX — a part
a test reaches alone stays one it can read whole. A module cut out of a big file on its own (`MODULES`, ISO33:
the orphan sweep's cards to replace) is held the same, alone. Selected module-level functions
(`FUNCTION_CAPS`) have their own ceilings and slack.
"""
from __future__ import annotations

import ast
from collections.abc import Iterator
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

# Lines: each file's size after WCH1 — lowered as the file slims, never raised.
CAPS = {
    "glorfindel/cli.py": 2566,
    "glorfindel/agent.py": 3542,      # QUN1: its isolation notes out (isolation_note.py)
    "eregion_console/api.py": 3627,      # FS1e: no direct call left (FS1d: azure_errors.py, gone with it)
    "glorfindel/bot.py": 1904,
    "glorfindel/orphans.py": 426,        # ISO33: U1O, I5Q and the pass's end out of _sweep (it was 498)
}
SLACK = 100            # a file this many lines under its ceiling: the ceiling comes down to its size
FUNCTION_CAPS = {"glorfindel/orphans.py::_sweep": 139}   # ISO35: the pass held in its file's ceiling too (ISO33)
FUNCTION_SLACK = 20   # a function this many lines under its ceiling: the ceiling comes down to its size
PACKAGES = ("glorfindel/watch",)
MODULES = ("glorfindel/orphan_replaced.py",)     # one file each, held as a package's module (ISO33)
MODULE_MAX = 300
FUNCTION_MAX = 50


def lines(path: Path) -> int:
    return len(path.read_text(encoding="utf-8").splitlines())


def over_ceiling(root: Path, caps: dict[str, int]) -> list[str]:
    """Each file of `caps` over its ceiling, said with what to do."""
    return [f"{rel}: {n} lines, over its ceiling of {cap} — take {n - cap} line(s) out of it (a module of "
            "their own); a ceiling is never raised"
            for rel, cap in caps.items() if (n := lines(root / rel)) > cap]


def ceiling_to_lower(root: Path, caps: dict[str, int], slack: int = SLACK) -> list[str]:
    """Each file of `caps` more than `slack` lines under its ceiling: lower the ceiling (the ratchet)."""
    return [f"{rel}: {n} lines, {cap - n} under its ceiling of {cap} — lower it to {n} in CAPS "
            "(tests/unit/test_file_sizes.py): what slimmed stays slim"
            for rel, cap in caps.items() if cap - (n := lines(root / rel)) > slack]


def function_lines(node: ast.FunctionDef | ast.AsyncFunctionDef) -> int:
    return node.end_lineno - node.lineno + 1


def capped_function_sizes(root: Path, caps: dict[str, int]) -> Iterator[tuple[str, int, int | None]]:
    """Measure direct module definitions. A missing file or definition has no size."""
    for key, cap in caps.items():
        rel, name = key.split("::")
        path = root / rel
        size = None
        if path.is_file():
            for node in ast.parse(path.read_text(encoding="utf-8")).body:
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name:
                    size = function_lines(node)
        yield key, cap, size


def functions_over_ceiling(root: Path, caps: dict[str, int]) -> list[str]:
    """Report missing functions and functions above their ceilings."""
    out = []
    for key, cap, size in capped_function_sizes(root, caps):
        if size is None:
            out.append(f"{key}: module-level function not found")
        elif size > cap:
            out.append(f"{key}: {size} lines, over its ceiling of {cap} — take {size - cap} line(s) out of it")
    return out


def function_ceiling_to_lower(root: Path, caps: dict[str, int], slack: int = FUNCTION_SLACK) -> list[str]:
    """Report function ceilings that must come down after a function shrinks."""
    return [f"{key}: {size} lines, {cap - size} under its ceiling of {cap} — lower it to {size} in FUNCTION_CAPS"
            for key, cap, size in capped_function_sizes(root, caps) if size is not None and cap - size > slack]


def giants(root: Path, packages, module_max: int = MODULE_MAX, function_max: int = FUNCTION_MAX) -> list[str]:
    """Each module of `packages` beyond `module_max` lines, and each function — a method, a nested one
    too — beyond `function_max`, from its `def` to its last line. An entry that is a file is that module
    alone (ISO33)."""
    out = []
    for pkg in packages:
        base = root / pkg
        for path in [base] if base.is_file() else sorted(base.rglob("*.py")):
            rel = path.relative_to(root).as_posix()
            if (n := lines(path)) > module_max:
                out.append(f"{rel}: {n} lines, over {module_max} — split it by concern")
            for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    size = function_lines(node)
                    if size > function_max:
                        out.append(f"{rel}:{node.lineno}: {node.name}, {size} lines, over {function_max}")
    return out


def test_no_big_file_grows_past_its_ceiling():
    assert not over_ceiling(ROOT, CAPS)


def test_a_ceiling_comes_down_with_its_file():
    assert not ceiling_to_lower(ROOT, CAPS)


def test_no_capped_function_is_missing_or_grows_past_its_ceiling():
    assert not functions_over_ceiling(ROOT, FUNCTION_CAPS)


def test_a_ceiling_comes_down_with_its_function():
    assert not function_ceiling_to_lower(ROOT, FUNCTION_CAPS)


def test_no_module_nor_function_of_the_watch_is_a_giant():
    assert not giants(ROOT, PACKAGES)
    assert len(list((ROOT / "glorfindel/watch").glob("*.py"))) >= 8      # the package is there, read


def test_no_module_split_out_alone_nor_its_functions_is_a_giant():
    """ISO33 (#1749): the orphan sweep's cards to replace (U1O, I5Q), out of orphans._sweep — under
    MODULE_MAX lines, each function under FUNCTION_MAX. A module gone from the tree is no pass."""
    assert [m for m in MODULES if not (ROOT / m).is_file()] == []
    assert not giants(ROOT, MODULES)


# ── the guards themselves ─────────────────────────────────────────────────────────────────────

def _file(tmp_path, n: int) -> dict[str, int]:
    (tmp_path / "big.py").write_text("x = 1\n" * n)
    return {"big.py": 10}


def test_a_file_one_line_over_its_ceiling_fails(tmp_path):
    assert over_ceiling(tmp_path, _file(tmp_path, 10)) == []
    [said] = over_ceiling(tmp_path, _file(tmp_path, 11))
    assert said.startswith("big.py: 11 lines, over its ceiling of 10 — take 1 line(s) out of it")


def test_a_file_that_slimmed_past_the_slack_asks_for_its_ceiling_lowered(tmp_path):
    caps = _file(tmp_path, 5)
    assert ceiling_to_lower(tmp_path, caps, slack=5) == []                 # within the slack: as it is
    [said] = ceiling_to_lower(tmp_path, caps, slack=4)
    assert said.startswith("big.py: 5 lines, 5 under its ceiling of 10 — lower it to 5 in CAPS")
    assert ceiling_to_lower(tmp_path, _file(tmp_path, 12), slack=0) == []  # over: the other guard's


def test_a_function_one_line_over_its_ceiling_fails(tmp_path):
    path = tmp_path / "big.py"
    caps = {"big.py::f": 2}
    path.write_text("def f():\n    pass\n", encoding="utf-8")
    assert functions_over_ceiling(tmp_path, caps) == []
    path.write_text("def f():\n\n    pass\n", encoding="utf-8")
    assert functions_over_ceiling(tmp_path, caps) == [
        "big.py::f: 3 lines, over its ceiling of 2 — take 1 line(s) out of it"]


def test_a_function_that_slimmed_past_the_slack_asks_for_its_ceiling_lowered(tmp_path):
    (tmp_path / "big.py").write_text("def f():\n    pass\n", encoding="utf-8")
    caps = {"big.py::f": 7}
    assert function_ceiling_to_lower(tmp_path, caps, slack=5) == []
    assert function_ceiling_to_lower(tmp_path, caps, slack=4) == [
        "big.py::f: 2 lines, 5 under its ceiling of 7 — lower it to 2 in FUNCTION_CAPS"]


def test_a_missing_module_function_fails(tmp_path):
    caps = {"big.py::f": 2}
    missing = ["big.py::f: module-level function not found"]
    assert functions_over_ceiling(tmp_path, caps) == missing
    (tmp_path / "big.py").write_text("def renamed():\n    pass\n", encoding="utf-8")
    assert functions_over_ceiling(tmp_path, caps) == missing


def test_a_method_does_not_count_as_the_module_function(tmp_path):
    path = tmp_path / "big.py"
    caps = {"big.py::f": 2}
    method = "class Example:\n    def f(self):\n        pass\n        pass\n"
    path.write_text(method, encoding="utf-8")
    assert functions_over_ceiling(tmp_path, caps) == ["big.py::f: module-level function not found"]
    path.write_text("def f():\n    pass\n\n" + method, encoding="utf-8")
    assert functions_over_ceiling(tmp_path, caps) == []


def test_a_method_and_a_nested_function_are_held_too(tmp_path):
    pkg = tmp_path / "pkg"
    pkg.mkdir()
    body = "        x = 1\n" * 4
    (pkg / "m.py").write_text("class A:\n    def method(self):\n" + body
                              + "def outer():\n    def inner():\n" + body + "    return inner\n")
    said = giants(tmp_path, ("pkg",), module_max=100, function_max=4)
    assert sorted(s.split(": ")[1].split(",")[0] for s in said) == ["inner", "method", "outer"]
    assert giants(tmp_path, ("pkg",), module_max=100, function_max=7) == []
    assert giants(tmp_path, ("pkg",), module_max=5, function_max=100) == ["pkg/m.py: 13 lines, over 5 — split it by concern"]


def test_a_module_named_alone_is_held_like_a_package_s_own(tmp_path):
    """ISO33: a file in the list is read itself — its lines, each function —, beside a package's modules;
    the package's other files are not read for it."""
    pkg = tmp_path / "pkg"
    pkg.mkdir()
    (pkg / "alone.py").write_text("def f():\n" + "    x = 1\n" * 5)
    (pkg / "other.py").write_text("def g():\n" + "    x = 1\n" * 9)
    assert giants(tmp_path, ("pkg/alone.py",), module_max=100, function_max=6) == []
    assert giants(tmp_path, ("pkg/alone.py",), module_max=100, function_max=5) == ["pkg/alone.py:1: f, 6 lines, over 5"]
    assert giants(tmp_path, ("pkg/alone.py",), module_max=5, function_max=100) == [
        "pkg/alone.py: 6 lines, over 5 — split it by concern"]
    assert len(giants(tmp_path, ("pkg",), module_max=100, function_max=5)) == 2      # the package: both


def test_check_paragraphs_finds_code_by_whole_lines_and_prose_by_parts():
    """The review of WCH1: in `--code` mode a line moved is found only as a whole line of the new
    code, never inside a longer one (`x = 1` is not found in `x = 10`); prose, rewrapped, is still
    found as a part of the corpus."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("check_paragraphs", ROOT / "scripts" / "check_paragraphs.py")
    cp = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(cp)

    def corpus(text: str, code: bool) -> str:
        return "\n".join(cp._norm(line, code) for line in text.split("\n"))

    old = "def f():\n    total = 1\n"
    assert [lost for _, lost in cp.missing(old, corpus("def f():\n    total = 10\n", True), True)] == [["total = 1"]]
    assert cp.missing(old, corpus("def f():\n    total = 1\n", True), True) == []
    assert cp.missing("the watch reads its rules", corpus("so the watch reads its rules again", False)) == []
