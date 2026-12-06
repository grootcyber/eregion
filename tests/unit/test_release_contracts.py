"""CTR6 (#1653): the public contracts, published and said at the release.

- docs/contrats/: each data contract's JSON Schema, a byte-for-byte copy of schemas/, its `$id` its
  address on the site; a page per contract of the register (tests/unit/contracts.py) that says its
  number and every line of its table; static, as the home page (tests/unit/test_docs_home.py).
- scripts/release_contracts.py, read by scripts/release.py: each contract's table compared to the
  tag before the version, read in Git. Before the freeze (a 0.x) a change is said, never refused;
  at the freeze (1.0.0) it is refused, named, without its line « Contract `<name>` X.Y »; the table
  of numbers ends the pull request's body and the notes.

On the throwaway repository of tests/unit/test_release.py (a bare origin, a clone, a fake gh):
nothing reaches GitHub; the tags are the clone's own.
"""
from __future__ import annotations

import ast
import importlib.util
import json
import re
import sys
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlparse

import pytest

from . import contracts as reg
from .test_release import gh_calls, git, merge_release, rel, repo  # noqa: F401  (repo: read by `work`)

ROOT = Path(__file__).resolve().parents[2]
SITE_DIR = ROOT / "docs" / "contrats"
_spec = importlib.util.spec_from_file_location("release_contracts", ROOT / "scripts" / "release_contracts.py")
rc = importlib.util.module_from_spec(_spec)
sys.modules["release_contracts"] = rc
_spec.loader.exec_module(rc)

# The data contracts' schemas, by contract: schemas/<file> published as docs/contrats/<file .v1>.
PUBLISHED = {"signaux": "signal.schema.json", "experience": "experiment.schema.json",
             "catalogue": "technique_catalog.schema.json"}


def _published_name(source: str) -> str:
    return source.removesuffix(".schema.json") + ".schema.v1.json"


# ── docs/contrats/: the schemas published ───────────────────────────────────────────

def test_each_published_schema_is_schemas_byte_for_byte():
    """Q10.1: a copy that diverges from schemas/ is red — the site never says another contract."""
    published = sorted(p.name for p in SITE_DIR.glob("*.json"))
    assert published == sorted(_published_name(s) for s in PUBLISHED.values())
    for source in PUBLISHED.values():
        assert (SITE_DIR / _published_name(source)).read_bytes() == (ROOT / "schemas" / source).read_bytes(), source


def test_each_schema_s_id_is_its_address_on_the_site():
    for source in PUBLISHED.values():
        doc = json.loads((ROOT / "schemas" / source).read_text(encoding="utf-8"))
        assert doc["$id"] == rc.SITE + _published_name(source), source
    assert reg.signal_schema_from_code()["$id"] == rc.SITE + "signal.schema.v1.json"
    assert rc.SITE == "https://grootcyber.github.io/eregion/contrats/"


# ── docs/contrats/: the pages ───────────────────────────────────────────────────────

class _Page(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.tags: list[tuple[str, dict]] = []
        self.version: list[str] = []
        self.numbers: list[str] = []
        self._in: str = ""

    def handle_starttag(self, tag, attrs):
        a = {k: v or "" for k, v in attrs}
        self.tags.append((tag, a))
        self._in = ("version" if a.get("id") == "version" else
                    "number" if tag == "td" and a.get("class") == "number" else "")

    def handle_endtag(self, tag):
        self._in = ""

    def handle_data(self, data):
        if self._in == "version":
            self.version.append(data.strip())
        elif self._in == "number":
            self.numbers.append(data.strip())


def _page(name: str) -> _Page:
    p = _Page()
    p.feed((SITE_DIR / name).read_text(encoding="utf-8"))
    return p


PAGES = ["index.html"] + [f"{c.name}.html" for c in reg.CONTRACTS]


def test_a_page_per_contract_of_the_register_that_says_its_number_and_its_table():
    assert sorted(p.name for p in SITE_DIR.glob("*.html")) == sorted(PAGES)
    index = _page("index.html")
    hrefs = {a.get("href") for t, a in index.tags if t == "a"}
    for c in reg.CONTRACTS:
        number = reg.version_text(c.number())
        page = _page(f"{c.name}.html")
        assert page.version == [number], c.name
        assert set(reg.table(c.name)) <= set(page.numbers), f"{c.name}: a line of its table is not on its page"
        assert f"{c.name}.html" in hrefs, c.name
        if c.name in PUBLISHED:
            assert _published_name(PUBLISHED[c.name]) in {a.get("href") for t, a in page.tags if t == "a"}
    assert index.numbers == [reg.version_text(c.number()) for c in reg.CONTRACTS]


@pytest.mark.parametrize("name", PAGES)
def test_the_pages_are_static_and_their_links_resolve(name):
    p = _page(name)
    tags = [t for t, _ in p.tags]
    assert not {"script", "iframe", "object", "embed", "frame", "base", "form", "img"} & set(tags)
    assert [(t, k) for t, a in p.tags for k in a if k.lower().startswith("on")] == []
    assert [a["href"] for t, a in p.tags if t == "link"] == ["contrats.css"]
    css = (SITE_DIR / "contrats.css").read_text(encoding="utf-8")
    assert "@import" not in css and "url(" not in css and "@font-face" not in css
    for href in [a["href"] for t, a in p.tags if t == "a" and a.get("href")]:
        u = urlparse(href)
        if u.scheme:
            assert u.scheme == "https" and u.netloc == "github.com", href
            if u.path.startswith("/grootcyber/eregion/blob/main/"):
                assert (ROOT / u.path.removeprefix("/grootcyber/eregion/blob/main/")).is_file(), href
        elif not href.startswith("#"):
            assert (SITE_DIR / href.split("#")[0]).exists(), href


def test_the_home_page_leads_to_the_contracts():
    assert 'href="contrats/"' in (ROOT / "docs" / "index.html").read_text(encoding="utf-8")


# ── scripts/release_contracts.py: pure ──────────────────────────────────────────────

def test_the_module_runs_nothing_and_reads_nothing_itself():
    tree = ast.parse((ROOT / "scripts" / "release_contracts.py").read_text(encoding="utf-8"))
    imported = {a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
    imported |= {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
    assert imported == {"__future__", "json", "re"}
    calls = {n.func.id for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)}
    assert not calls & {"open", "eval", "exec", "getattr", "__import__", "compile"}


@pytest.mark.parametrize("version,frozen", [("0.7.6", False), ("0.99.0", False), ("1.0.0", True),
                                            ("1.2.3", True), ("2.0.0", True), ("x", False), ("", False)])
def test_the_freeze_is_the_release_1_0_0(version, frozen):
    assert rc.frozen(version) is frozen


@pytest.mark.parametrize("tags,version,previous", [
    (["v0.7.5", "v0.7.4", "v0.6.13"], "0.7.6", "v0.7.5"),
    (["v0.6.13", "v0.7.5", "v0.7.10"], "0.7.11", "v0.7.10"),       # numbers, not text
    (["v0.9.3", "v0.10.0"], "1.0.0", "v0.10.0"),
    (["v0.7.5", "v0.7.6", "v0.8.0"], "0.7.6", "v0.7.5"),            # the version's own tag, and above: never
    (["v0.7.5", "v0.7.6-rc1", "v1.0", "0.7.5x", "w0.7.5"], "0.7.7", "v0.7.5"),
    ([], "0.7.6", ""),
    (["v0.7.6"], "0.7.6", ""),
    (["v0.7.5"], "not.a.version", ""),
])
def test_the_previous_tag_is_the_greatest_release_below(tags, version, previous):
    assert rc.previous_tag(tags, version) == previous


def _t(name, versions):
    return json.dumps({"contract": name, "versions": versions})


A, B, C = "a" * 64, "b" * 64, "c" * 64


def test_each_contract_s_state_since_the_tag_before():
    now = {"experience": _t("experience", {"1.0": B}), "signaux": _t("signaux", {"1.0": A}),
           "catalogue": _t("catalogue", {"1.0": A, "1.1": C}), "nouveau": _t("nouveau", {"1.0": A}),
           "casse": "{", "autre": _t("pas-autre", {"1.0": A})}
    before = {"experience": _t("experience", {"1.0": A}), "signaux": _t("signaux", {"1.0": A}),
              "catalogue": _t("catalogue", {"1.0": A}), "parti": _t("parti", {"1.0": A}),
              "casse": _t("casse", {"1.0": A}), "autre": _t("autre", {"1.0": A})}
    assert rc.compare(now, before) == [
        ("autre", rc.UNREADABLE, ""), ("casse", rc.UNREADABLE, ""), ("catalogue", rc.CHANGED, "1.1"),
        ("experience", rc.CHANGED, "1.0"), ("nouveau", rc.NEW, "1.0"), ("parti", rc.REMOVED, ""),
        ("signaux", rc.UNCHANGED, "1.0")]


@pytest.mark.parametrize("text", [None, "", "[]", '{"contract": "x", "versions": {}}',
                                  '{"contract": "x", "versions": {"1": "a"}}',
                                  '{"contract": "x", "versions": {"1.0": ""}}',
                                  '{"contract": "x", "versions": {"01.0": "a"}}'])
def test_a_table_that_is_not_one_reads_as_none(text):
    assert rc.versions("x", text) is None


def test_the_lines_of_the_section_are_read_with_their_number():
    section = ("### Changed\n- **Contract `experience` 1.0 (rewritten before the freeze): the $id.\n"
               "* Contract `signaux` 1.2 (safety): a bound.\n"
               "- A line that names Contract `catalogue` 1.0 in passing.\n"
               "- **Contract `fournisseur` 1.10**: ten.\n- **Contract `x` 1.0.1**: no.\n")
    assert rc.lines(section) == {"experience": {"1.0"}, "signaux": {"1.2"}, "fournisseur": {"1.10"}}


CHANGED = [("experience", rc.CHANGED, "1.0"), ("signaux", rc.UNCHANGED, "1.0")]
WITH_LINE = "### Changed\n- **Contract `experience` 1.0 (rewritten before the freeze): its $id.\n"


def test_before_the_freeze_a_change_is_said_never_refused():
    said, refused = rc.gate(CHANGED, "", "0.7.7", "v0.7.6")
    assert refused == [] and said == [
        "contract `experience` changed (0.x, not frozen) — no line \"Contract `experience` 1.0\" in [0.7.7]"]
    said, refused = rc.gate([("experience", rc.REMOVED, "")], "", "0.7.7", "v0.7.6")
    assert refused == [] and said == ["contract `experience` removed (0.x, not frozen)"]
    said, refused = rc.gate(CHANGED, WITH_LINE, "0.7.7", "v0.7.6")
    assert refused == [] and said[0].endswith("its line \"Contract `experience` 1.0\" is there")
    assert rc.gate(CHANGED, "", "0.7.7", "") == (
        ["contracts: no tag vX.Y.Z before v0.7.7, nothing compared (0.x, not frozen)"], [])


def test_at_the_freeze_a_change_without_its_line_is_refused_named():
    said, refused = rc.gate(CHANGED, "", "1.0.0", "v0.9.3")
    assert said == [] and len(refused) == 1
    assert refused[0].startswith("contract `experience` changed since v0.9.3 without its line "
                                 "\"Contract `experience` 1.0\" in [1.0.0]")
    assert rc.gate(CHANGED, WITH_LINE, "1.0.0", "v0.9.3") == (
        ["contract `experience` 1.0 changed since v0.9.3, its line is there"], [])
    # the line says the table's highest number, not another one
    bumped = [("experience", rc.CHANGED, "1.1")]
    assert rc.gate(bumped, WITH_LINE, "1.0.1", "v1.0.0")[1]
    assert rc.gate(bumped, WITH_LINE.replace("1.0 (", "1.1 ("), "1.0.1", "v1.0.0") == (
        ["contract `experience` 1.1 changed since v1.0.0, its line is there"], [])
    # another contract's line is not its own
    assert rc.gate(CHANGED, WITH_LINE.replace("experience", "signaux"), "1.0.0", "v0.9.3")[1]


@pytest.mark.parametrize("state", [rc.REMOVED, rc.UNREADABLE])
def test_at_the_freeze_a_table_removed_or_unreadable_is_refused_named(state):
    said, refused = rc.gate([("catalogue", state, "")], WITH_LINE, "1.0.0", "v0.9.3")
    assert said == [] and refused and refused[0].startswith(f"contract `catalogue` {state} since v0.9.3")


def test_at_the_freeze_no_tag_before_is_refused():
    said, refused = rc.gate(CHANGED, WITH_LINE, "1.0.0", "")
    assert said == [] and refused and "no tag vX.Y.Z before v1.0.0" in refused[0]


def test_without_a_contract_nothing_is_said_nor_refused():
    assert rc.gate([], "", "1.0.0", "") == ([], [])
    assert rc.table_md([], "v0.9.3") == ""


def test_the_table_of_numbers():
    assert rc.table_md(CHANGED, "v0.7.6") == (
        "### Contracts\n\n| Contract | Version | Since v0.7.6 |\n|---|---|---|\n"
        "| `experience` | 1.0 | changed |\n| `signaux` | 1.0 | unchanged |\n\n"
        f"Each one's schema and page: {rc.SITE}")
    assert "| `experience` | 1.0 | — |" in rc.table_md(CHANGED, "")


# ── make release, on a throwaway repository ─────────────────────────────────────────

@pytest.fixture
def work(request):
    """tests/unit/test_release.py's throwaway repository (a bare origin, a clone at 0.4.3, the fake gh)."""
    return request.getfixturevalue("repo")


def _table(work: Path, name: str, versions: dict) -> None:
    path = work / "tests" / "contracts" / name / "empreintes.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"contract": name, "versions": versions}, indent=2) + "\n", encoding="utf-8")


def _at(work: Path, version: str, experience: str = A) -> None:
    """The clone at `version`, its tables: experience at `experience`, signaux at A; tagged v<version>."""
    for name, text in (("pyproject.toml", None), ("README.md", None)):
        path = work / name
        s = path.read_text(encoding="utf-8")
        s = re.sub(r'(?m)^version = "[^"]+"$', f'version = "{version}"', s) if name == "pyproject.toml" else \
            re.sub(r"\*\*Status — v[0-9.]+\.\*\*", f"**Status — v{version}.**", s)
        path.write_text(s, encoding="utf-8")
    _table(work, "experience", {"1.0": experience})
    _table(work, "signaux", {"1.0": A})
    git(work, "add", ".")
    git(work, "commit", "-qm", f"{version}")
    git(work, "tag", f"v{version}")
    git(work, "push", "-q", "origin", "main", f"v{version}")


def _changes(work: Path, line: str = "") -> None:
    """experience's table rewritten on main since the tag, and `line` under [Unreleased]."""
    _table(work, "experience", {"1.0": B})
    if line:
        path = work / "CHANGELOG.md"
        path.write_text(path.read_text(encoding="utf-8").replace("### Fixed\n", f"### Changed\n{line}\n\n### Fixed\n", 1),
                        encoding="utf-8")
    git(work, "add", ".")
    git(work, "commit", "-qm", "experience rewritten")
    git(work, "push", "-q", "origin", "main")


LINE = "- **Contract `experience` 1.0 (rewritten before the freeze): its $id."


def test_a_0_x_whose_contract_changed_without_its_line_passes_and_says_0_x(work, capsys):
    _at(work, "0.4.3")
    _changes(work)
    assert rel.main(["prepare", "0.4.4", "--title", "x", "--dry-run"]) == 0
    out = capsys.readouterr().out
    assert "  · contract `experience` changed (0.x, not frozen) — no line \"Contract `experience` 1.0\"" in out
    assert "signaux" not in out.split("Lancerait")[0].replace("| `signaux` |", "")   # unchanged: not said
    assert "| `experience` | 1.0 | changed |" in out                                # in the body shown


def test_at_the_freeze_the_same_change_without_its_line_is_refused_named(work, tmp_path, capsys):
    _at(work, "0.9.3")
    _changes(work)
    assert rel.main(["prepare", "1.0.0", "--title", "x", "--dry-run"]) == 1
    out = capsys.readouterr().out
    assert any(x.startswith("  ✗ contract `experience` changed since v0.9.3 without its line") for x in out.splitlines())
    assert rel.main(["prepare", "1.0.0", "--title", "x"]) == 1                     # and for real: nothing written
    assert gh_calls(tmp_path) == [] and git(work, "branch", "--list", "chore/*") == ""


def test_at_the_freeze_with_its_line_it_passes(work, capsys):
    _at(work, "0.9.3")
    _changes(work, LINE)
    assert rel.main(["prepare", "1.0.0", "--title", "x", "--dry-run"]) == 0, capsys.readouterr().out
    assert "  · contract `experience` 1.0 changed since v0.9.3, its line is there" in capsys.readouterr().out


def test_the_previous_tag_is_the_last_one_not_an_older(work, capsys):
    """Changed since v0.4.2, not since v0.9.3: nothing to say, nothing refused at the freeze either."""
    _at(work, "0.4.2")                              # experience at A
    _at(work, "0.9.3", experience=B)                # at B, tagged v0.9.3: main is there
    assert rel.main(["prepare", "1.0.0", "--title", "x", "--dry-run"]) == 0, capsys.readouterr().out
    out = capsys.readouterr().out
    assert "contract `experience`" not in out and "| `experience` | 1.0 | unchanged |" in out


def test_the_table_of_numbers_is_in_the_pull_request_and_ends_the_notes(work, tmp_path, capsys):
    _at(work, "0.4.3")
    _changes(work)
    assert rel.main(["prepare", "0.4.4", "--title", "x"]) == 0, capsys.readouterr().out
    (pr,) = [c for c in gh_calls(tmp_path) if c["args"][:2] == ["pr", "create"]]
    body = pr["args"][pr["args"].index("--body") + 1]
    table = rc.table_md([("experience", rc.CHANGED, "1.0"), ("signaux", rc.UNCHANGED, "1.0")], "v0.4.3")
    assert body.endswith("\n\n" + table)
    merge_release(work)
    capsys.readouterr()
    assert rel.main(["release-draft", "0.4.4"]) == 0, capsys.readouterr().out
    (create,) = [c for c in gh_calls(tmp_path) if c["args"][:2] == ["release", "create"]]
    assert create["notes"] == ("### Added\n- **A release in two commands** (REL1).\n\n"
                               "### Fixed\n- Something that was wrong.\n\n" + table + "\n")


def test_at_the_freeze_the_notes_are_refused_without_the_line_too(work, tmp_path, capsys):
    """The version's pull request merged with a table changed after it (a merge past the freeze): the
    notes are refused all the same, named."""
    _at(work, "0.9.3")
    _changes(work, LINE)
    assert rel.main(["prepare", "1.0.0", "--title", "x"]) == 0, capsys.readouterr().out
    _table(work, "signaux", {"1.0": C})
    git(work, "commit", "-qam", "signaux rewritten")
    merge_release(work, "1.0.0")
    capsys.readouterr()
    assert rel.main(["release-draft", "1.0.0", "--dry-run"]) == 1
    out = capsys.readouterr().out
    assert any(x.startswith("  ✗ contract `signaux` changed since v0.9.3 without its line") for x in out.splitlines())
    assert [c for c in gh_calls(tmp_path) if c["args"][:2] == ["release", "create"]] == []


def _since_the_tag(work: Path, state: str) -> None:
    """signaux's table removed or made unreadable on main since the tag, or a new contract's table added."""
    path = work / "tests" / "contracts" / "signaux" / "empreintes.json"
    if state == rc.REMOVED:
        path.unlink()
    elif state == rc.UNREADABLE:
        path.write_text("{", encoding="utf-8")
    else:
        _table(work, "nouveau", {"1.0": A})
    git(work, "add", "-A")
    git(work, "commit", "-qm", state)
    git(work, "push", "-q", "origin", "main")


@pytest.mark.parametrize("state,name,number", [(rc.REMOVED, "signaux", ""), (rc.UNREADABLE, "signaux", ""),
                                               (rc.NEW, "nouveau", "1.0")])
def test_a_0_x_whose_table_is_removed_unreadable_or_new_passes_and_says_0_x(work, tmp_path, capsys,
                                                                            state, name, number):
    """r1: the 0.x paths of `make release` end to end, as the changed one — never refused, said."""
    _at(work, "0.4.3")
    _since_the_tag(work, state)
    assert rel.main(["prepare", "0.4.4", "--title", "x", "--dry-run"]) == 0, capsys.readouterr().out
    said = [x for x in capsys.readouterr().out.splitlines() if x.startswith("  · contract")]
    tail = f" — no line \"Contract `{name}` {number}\" in [0.4.4]" if number else ""
    assert said == [f"  · contract `{name}` {state} (0.x, not frozen){tail}"]
    assert rel.main(["prepare", "0.4.4", "--title", "x"]) == 0, capsys.readouterr().out    # and for real
    assert [c for c in gh_calls(tmp_path) if c["args"][:2] == ["pr", "create"]]


@pytest.mark.parametrize("state,name", [(rc.REMOVED, "signaux"), (rc.UNREADABLE, "signaux"), (rc.NEW, "nouveau")])
def test_at_the_freeze_a_table_removed_unreadable_or_new_without_its_line_is_refused_named(work, capsys, state, name):
    _at(work, "0.9.3")
    _since_the_tag(work, state)
    assert rel.main(["prepare", "1.0.0", "--title", "x", "--dry-run"]) == 1
    out = capsys.readouterr().out.splitlines()
    assert any(x.startswith(f"  ✗ contract `{name}` {state} since v0.9.3") for x in out), out


def test_a_0_x_without_a_tag_before_passes_and_says_so(work, tmp_path, capsys):
    """No tag vX.Y.Z at all (the clone at 0.4.3, never tagged): nothing compared, said, never refused;
    at the freeze, the same is refused."""
    _table(work, "experience", {"1.0": A})
    git(work, "add", ".")
    git(work, "commit", "-qm", "experience's table")
    git(work, "push", "-q", "origin", "main")
    assert git(work, "tag", "--list") == ""
    assert rel.main(["prepare", "0.4.4", "--title", "x", "--dry-run"]) == 0, capsys.readouterr().out
    out = capsys.readouterr().out
    assert "  · contracts: no tag vX.Y.Z before v0.4.4, nothing compared (0.x, not frozen)" in out
    assert "| `experience` | 1.0 | — |" in out
    assert rel.main(["prepare", "0.4.4", "--title", "x"]) == 0, capsys.readouterr().out    # and for real
    assert [c for c in gh_calls(tmp_path) if c["args"][:2] == ["pr", "create"]]


def test_at_the_freeze_without_a_tag_before_it_is_refused(work, capsys):
    _at(work, "0.9.3")
    git(work, "tag", "-d", "v0.9.3")
    git(work, "push", "-q", "origin", ":refs/tags/v0.9.3")
    assert rel.main(["prepare", "1.0.0", "--title", "x", "--dry-run"]) == 1
    assert "  ✗ contracts: no tag vX.Y.Z before v1.0.0" in capsys.readouterr().out


# ── the tags fetched: a local tag that diverges from origin's ───────────────────────

@pytest.mark.parametrize("annotated", [False, True])
def test_a_local_tag_that_diverges_from_origin_s_is_named_not_a_contract_s_refusal(work, capsys, annotated):
    """r1: `git fetch --tags` fails on a local v* tag that diverges from origin's (« would clobber
    existing tag ») and --quiet says nothing of it: the refusal names the tag and the remedy."""
    _at(work, "0.4.3")
    _since_the_tag(work, rc.NEW)
    bad = "v0.4.2" if annotated else "v0.4.3"
    if annotated:
        git(work, "tag", "-a", "-m", "x", bad, "HEAD~1")
        git(work, "push", "-q", "origin", bad)
        git(work, "tag", "-f", "-a", "-m", "y", bad, "HEAD")
    else:
        git(work, "tag", "-f", bad, "HEAD")
    assert rel.main(["prepare", "0.4.4", "--title", "x", "--dry-run"]) == 1
    out = capsys.readouterr().out
    assert f"Refusé : git fetch --tags origin failed: the local tag {bad} diverges from origin's" in out
    assert f"git tag -d {bad}, then run it again" in out and "contract `" not in out
    git(work, "tag", "-d", bad)                                                 # the remedy
    assert rel.main(["prepare", "0.4.4", "--title", "x", "--dry-run"]) == 0, capsys.readouterr().out


def test_a_fetch_that_fails_otherwise_says_git_s_own_words(work, capsys):
    # A local v* tag absent from the remote's (empty) listing: never named as diverging (r2 of CTR6).
    _at(work, "0.4.3")
    git(work, "remote", "set-url", "origin", str(work.parent / "nowhere.git"))
    assert rel.main(["prepare", "0.4.4", "--title", "x", "--dry-run"]) == 1
    out = capsys.readouterr().out
    assert "Refusé : `git fetch --quiet …` a échoué (" in out and "diverges" not in out
