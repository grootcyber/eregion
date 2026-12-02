"""SEC6 (#277): what the README claims stays true without anyone remembering it.

It said « v0.2.0 » and « ~870 tests » at 0.4.3, with about three thousand; it told readers to
install the console from a package index by name, not from the repository. Each claim is now
read against its source.
"""
import re
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
README = (ROOT / "README.md").read_text(encoding="utf-8")
# DOC15 (#1474): the README is a summary; its long sections moved, as they were, to docs/guide/.
GUIDE = ROOT / "docs" / "guide"
GUIDE_PAGES = sorted(GUIDE.glob("*.md"))
USER_DOCS = [ROOT / "README.md", *sorted((ROOT / "docs").rglob("*.md")), ROOT / "CONTRIBUTING.md",
             *sorted((ROOT / "eregion_console").glob("*.py"))]


def _version() -> str:
    return tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]


def _test_functions() -> int:
    return sum(len(re.findall(r"^\s*(?:async\s+)?def test_", p.read_text(encoding="utf-8"), re.M))
               for p in (ROOT / "tests").rglob("test_*.py"))


def test_the_status_names_the_packages_version():
    """The release that bumps pyproject.toml updates the README's status with it."""
    (status,) = re.findall(r"\*\*Status — v(\d+\.\d+\.\d+)\.\*\*", README)
    assert status == _version()


def test_every_count_of_tests_is_about_right():
    """« ~N tests » within the suite's size: no fewer than its test functions, no more than
    twice as many (parametrized cases add to them: 2,982 collected for 2,094 at 0.4.3). Read in the
    README and in each of its guide pages, where « How we prove it » and « Tests » went (DOC15)."""
    functions = _test_functions()
    proofs = (GUIDE / "proofs.md").read_text(encoding="utf-8")
    counted = {p.name: [int(n.replace(",", "")) for n in re.findall(r"~(\d[\d,]*)(?: tests|, \d+ ?\w+\"\])",
                                                                    p.read_text(encoding="utf-8"))]
               for p in [ROOT / "README.md", *GUIDE_PAGES]}
    assert re.findall(r"~\d[\d,]* tests", proofs), "the guide's « Tests » states the suite's size"
    assert [f"{name}: {n}" for name, counts in counted.items() for n in counts
            if not functions <= n <= 2 * functions] == []


def test_nothing_is_installed_from_pypi_by_a_name_we_do_not_hold():
    bad = [f"{p.relative_to(ROOT)}: {m}" for p in USER_DOCS
           for m in re.findall(r"pip install (?:-U\s+)?['\"]?eregion\b[^\s'\"]*", p.read_text(encoding="utf-8"))]
    assert bad == []


def test_the_read_only_evaluation_says_what_leaves():
    """Read-only on Azure is not « zero risk »: the logs go to the model's provider. The whole
    evaluation is in docs/guide/evaluate.md (DOC15); the README's quick start says it too, and leads there."""
    evaluate = (GUIDE / "evaluate.md").read_text(encoding="utf-8")
    for text in (README, evaluate):
        assert "zero risk" not in text.lower()
    section = evaluate.split("# Evaluate on your infrastructure", 1)[1].split("\n## ", 1)[0]
    assert "What leaves your machine" in section and "ollama/" in section and "--model" in section
    quick = README.split("## Quick start — evaluate read-only on Azure", 1)[1].split("\n## ", 1)[0]
    assert 'Read-only on Azure is not "nothing leaves"' in quick and "ollama/" in quick
    assert "GLORFINDEL_READ_ONLY=1" in quick and "--role Reader" in quick
    assert "(docs/guide/evaluate.md#evaluate-on-your-infrastructure--read-only-on-azure)" in quick


def test_the_readme_says_how_to_remove_eregion_and_report_a_flaw():
    remove = (GUIDE / "remove.md").read_text(encoding="utf-8")
    assert remove.startswith("# Remove Eregion\n") and "~/.glorfindel/" in remove and "glorfindel list" in remove
    assert "(docs/guide/remove.md)" in README
    assert "SECURITY.md" in README and (ROOT / "SECURITY.md").exists()
    assert (ROOT / "docs" / "design" / "modele-de-menace.md").exists()


def test_the_readme_stays_a_summary_and_leads_to_each_guide_page():
    """DOC15 (#1474): about 150 lines, every page of docs/guide/ in its table, each page leading back
    to it, and the French guides of docs/demarrer/ linked. A section that grows long goes to its
    page, never back into the README."""
    assert len(README.splitlines()) <= 170
    assert GUIDE_PAGES and [p.name for p in GUIDE_PAGES if f"](docs/guide/{p.name})" not in README] == []
    assert [p.name for p in GUIDE_PAGES
            if p.read_text(encoding="utf-8").count("[← Back to the README](../../README.md)") != 2] == []
    for french in ("bleu.md", "banc.md", "mobile.md", "a-rejouer.md"):
        assert f"](docs/demarrer/{french})" in README, french
    assert "[CONTRIBUTING.md](CONTRIBUTING.md)" in README and "[LICENSE](LICENSE)" in README


# ── the security process's documents (SEC6) ─────────────────────────────────────────────────

THREAT_MODEL = ROOT / "docs" / "design" / "modele-de-menace.md"
LINK = re.compile(r"\]\(([^)#\s]+)(?:#[^)]*)?\)")


def test_security_md_says_where_to_report_without_an_address():
    """SEC-D (P-03): the supported line is the package's own — it said « latest 0.4.x » at 0.5.7.
    The version pull request of a minor release updates it with pyproject.toml (`make release`)."""
    text = (ROOT / "SECURITY.md").read_text(encoding="utf-8")
    line = ".".join(_version().split(".")[:2])
    assert "Report a vulnerability" in text
    supported = [x for x in text.splitlines() if x.startswith("|") and x.rstrip().endswith("| yes |")]
    assert supported == [f"| latest {line}.x | yes |"]           # exactly one line supported: this one
    assert re.findall(r"[\w.+-]+@[\w-]+\.[\w.]+", text) == []      # no e-mail address
    assert "human_only" in text                                   # what is not a vulnerability


def test_the_threat_model_has_a_page_per_boundary():
    text = THREAT_MODEL.read_text(encoding="utf-8")
    pages = re.split(r"\n## \d\. ", text)[1:]
    assert len(pages) == 9               # SEC12: the agent sessions → main → the CD; BRO1: the Banc session; MOB1: the phone
    for page in pages:
        page = page.split("\n## ", 1)[0]
        rows = re.findall(r"^\| ([STRIDE]) \|", page, re.M)
        assert sorted(set(rows)) == sorted("STRIDE"), page[:40]   # one line of STRIDE at least each
        assert "**Ouvert**" in page, page[:40]
    assert "I8S" in text and "Décisions assumées" in text


def test_an_open_point_names_its_plan_never_its_use():
    """A public repository: what is open is « planifié : #n » or « planifié », never a recipe."""
    text = THREAT_MODEL.read_text(encoding="utf-8")
    opens = re.findall(r"\*\*Ouvert\*\* :(.*?)(?=\n---|\n## )", text, re.S)
    assert len(opens) == 10   # the tenth: the timer of Orodruin (DRL1a)
    item = re.compile(r"[^`/()_\[\]]{3,70} — planifié(?: : #\d+)?")   # a title, its plan: no name, no path
    for o in opens:
        points = [p.strip(" -;.\n") for p in re.split(r"\n- | ; ", o.strip()) if p.strip(" -;.\n")]
        assert points, o
        for p in points:
            assert p.startswith("rien de connu") or item.fullmatch(p), p


@pytest.mark.parametrize("path", [THREAT_MODEL, ROOT / "SECURITY.md", ROOT / "README.md"], ids=lambda p: p.name)
def test_every_anchor_resolves_as_github_computes_it(path):
    """GitHub's anchor: the heading in lower case, every character but letters, digits, `-`, `_`
    and spaces dropped (parentheses, colons, backticks, dashes —), each space a `-`."""
    def slugs(p: Path) -> set[str]:
        heads = re.findall(r"^#{1,6} (.+)$", p.read_text(encoding="utf-8"), re.M)
        return {re.sub(r"[^\w\- ]", "", h.strip().lower()).replace(" ", "-") for h in heads}
    text = path.read_text(encoding="utf-8")
    broken = []
    for target, anchor in re.findall(r"\]\(([^)#\s]*)#([^)\s]+)\)", text):
        if "://" in target:
            continue
        where = (path.parent / target) if target else path
        if where.suffix == ".md" and anchor not in slugs(where):
            broken.append(f"{target}#{anchor}")
    assert broken == []


def test_the_security_documents_links_resolve():
    for path in (ROOT / "SECURITY.md", THREAT_MODEL, ROOT / "README.md"):
        targets = [t for t in LINK.findall(path.read_text(encoding="utf-8"))
                   if "://" not in t and not t.startswith("mailto:")]
        assert [t for t in targets if not (path.parent / t).exists()] == [], path.name


def test_codeowners_covers_the_sensitive_paths_and_no_catch_all():
    lines = [line.split() for line in (ROOT / ".github" / "CODEOWNERS").read_text(encoding="utf-8").splitlines()
             if line.strip() and not line.startswith("#")]
    owned = {parts[0] for parts in lines if len(parts) >= 2 and parts[1].startswith("@")}
    # SEC-K (#847): the sensitive paths only, no catch-all (tests/unit/test_codeowners.py derives them).
    assert {"/.github/", "/infra/canary/", "/infra/glorfindel-host/cd/"} <= owned and "*" not in owned
