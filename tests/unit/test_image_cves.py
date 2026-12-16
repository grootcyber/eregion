"""SEC-G (audit of 13/11, P-06): no release publishes a system package its distribution already fixed.

The base image of both images is pinned by its digest and nothing refreshed it: a fix of the distribution
reached the images only by a bump made by hand. Now Dependabot proposes the digest's bump every
week (.github/dependabot.yml), and the release gate builds both images and runs scripts/image_cves.py:
a High or Critical CVE, fixed upstream, in a package of the operating system refuses the release.

Here: the judgement on grype's reports (written by hand in grype's JSON form — no grype, no network),
the pinned installer (a local archive), the scan's call, and Dependabot's file against the Dockerfiles.
The gate's job itself: tests/unit/test_workflows.py (with Jonathan's patch of release-gate.yml).

ZLIB1 (#962): the first of the exceptions to « no apt-get upgrade », written and dated in both Dockerfiles —
a package at its exact fixed version, until a digest of the base carries it. LIBC1 (#1098) was the second.
Both left with the bump to Debian 13.8, whose base carries their fixes.

OSSL1 (#1784), LIBC2 (#1918) and SHD1 (#2019): the three exceptions written today — openssl, libssl3t64 and
openssl-provider-legacy, then libc6 and libc-bin, then passwd and login.defs, each at its exact fixed version,
from trixie-security, in one layer right after the FROM; the header names them. Read from the files, never built here; the versions
in a built image are read only when the operator names the images (EREGION_EXCEPTION_IMAGES), skipped
otherwise.
"""
import hashlib
import io
import json
import os
import re
import subprocess
import sys
import tarfile
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "image_cves.py"
sys.path.insert(0, str(SCRIPT.parent))
import image_cves as ic  # noqa: E402

sys.path.remove(str(SCRIPT.parent))
DEBIAN = {"name": "debian", "version": "13"}


def _match(cve="CVE-2026-0001", severity="High", state="fixed", versions=("1.2-1+deb13u1",), name="libexample1",
           version="1.2-1", kind="deb"):
    return {"vulnerability": {"id": cve, "severity": severity, "fix": {"state": state, "versions": list(versions)}},
            "artifact": {"name": name, "version": version, "type": kind}}


def _judge(tmp_path, report, summary=None):
    path = tmp_path / "report.json"
    path.write_text(report if isinstance(report, str) else json.dumps(report))
    env = {k: v for k, v in os.environ.items() if k != "GITHUB_STEP_SUMMARY"}
    if summary:
        env["GITHUB_STEP_SUMMARY"] = str(summary)
    return subprocess.run([sys.executable, str(SCRIPT), "judge", str(path), "--image", "eregion-gate/glorfindel"],
                          capture_output=True, text=True, timeout=30, env=env)


@pytest.mark.parametrize("severity", ["High", "Critical"])
@pytest.mark.parametrize("kind", ["deb", "rpm", "apk"])
def test_a_high_or_critical_cve_fixed_upstream_in_a_system_package_refuses(tmp_path, severity, kind):
    res = _judge(tmp_path, {"distro": DEBIAN, "matches": [_match(severity=severity, kind=kind)]})
    assert res.returncode == 1
    assert "CVE-2026-0001" in res.stdout and "libexample1" in res.stdout and "1.2-1+deb13u1" in res.stdout
    assert "la porte est rouge" in res.stdout and "Monter l'empreinte de l'image de base" in res.stdout


@pytest.mark.parametrize("match", [
    _match(state="not-fixed", versions=()),               # nothing to take: said, never a refusal
    _match(state="wont-fix", versions=()),
    _match(state="unknown", versions=()),
    _match(state="fixed", versions=()),                   # « fixed » without a version is no fix to take
    _match(severity="Medium"), _match(severity="Low"), _match(severity="Negligible"), _match(severity="Unknown"),
    _match(kind="python", name="litellm"),                # the lock's: pip-audit's job, not this one
    _match(kind="binary", name="python"),
])
def test_what_has_no_fix_is_less_grave_or_outside_the_system_s_packages_passes_said(tmp_path, match):
    res = _judge(tmp_path, {"distro": DEBIAN, "matches": [match]})
    assert res.returncode == 0, res.stdout + res.stderr
    assert "Aucune vulnérabilité élevée ou critique corrigée en amont" in res.stdout
    assert "1 autre(s) correspondance(s)" in res.stdout


@pytest.mark.parametrize("severity", ["HIGH", "high", "critical", " Critical "])
def test_the_severity_is_compared_without_its_case(tmp_path, severity):
    res = _judge(tmp_path, {"distro": DEBIAN, "matches": [_match(severity=severity)]})
    assert res.returncode == 1 and "CVE-2026-0001" in res.stdout


@pytest.mark.parametrize("severity", ["Severe", "Important", "", None, "Hi gh", 7])
def test_a_severity_of_another_word_proves_nothing_never_a_mild_one(tmp_path, severity):
    """Another word (a scanner that changed, a field moved) is never taken for a severity that passes."""
    match = _match()
    match["vulnerability"]["severity"] = severity
    res = _judge(tmp_path, {"distro": DEBIAN, "matches": [match]})
    assert res.returncode == 2 and "une sévérité inconnue" in res.stderr


@pytest.mark.parametrize("severity", ["Unknown", "Negligible"])
def test_a_cve_the_distribution_rates_unknown_or_negligible_never_refuses(tmp_path, severity):
    """The known limit (docs/operations.md, « Les images publiées »): the gate follows the distribution's rating."""
    res = _judge(tmp_path, {"distro": DEBIAN, "matches": [_match(severity=severity)]})
    assert res.returncode == 0


def test_one_refusing_among_many_refuses_each_said_once(tmp_path):
    matches = [_match(severity="Medium"), _match(cve="CVE-2026-0002", severity="Critical", name="apt"),
               _match(cve="CVE-2026-0002", severity="Critical", name="apt"), _match(state="not-fixed", versions=())]
    res = _judge(tmp_path, {"distro": DEBIAN, "matches": matches})
    assert res.returncode == 1 and res.stdout.count("CVE-2026-0002") == 1
    assert "1 vulnérabilité(s) élevée(s) ou critique(s)" in res.stdout


def test_the_judgement_goes_to_the_run_s_summary(tmp_path):
    summary = tmp_path / "summary.md"
    res = _judge(tmp_path, {"distro": DEBIAN, "matches": [_match()]}, summary=summary)
    assert res.returncode == 1 and "| CVE-2026-0001 | High | libexample1 |" in summary.read_text()


@pytest.mark.parametrize("report", [
    "not json", "[]", {"distro": DEBIAN}, {"distro": DEBIAN, "matches": "x"},
    {"matches": []},                                       # no distribution seen: the system's packages unread
    {"distro": {"name": ""}, "matches": []},
    {"distro": DEBIAN, "matches": [{"vulnerability": "x"}]},
])
def test_a_report_that_proves_nothing_never_passes(tmp_path, report):
    res = _judge(tmp_path, report)
    assert res.returncode == 2 and "la porte ne passe pas" in res.stderr


def test_a_clean_report_passes(tmp_path):
    assert _judge(tmp_path, {"distro": DEBIAN, "matches": []}).returncode == 0


# ── grype, pinned ───────────────────────────────────────────────────────────────────

def _archive(members: dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        for name, data in members.items():
            info = tarfile.TarInfo(name)
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
    return buf.getvalue()


def test_grype_is_installed_only_from_the_archive_of_its_pinned_sha256(tmp_path, monkeypatch, capsys):
    good = _archive({"README.md": b"x", "grype": b"#!/bin/sh\necho grype\n"})
    (tmp_path / "good.tgz").write_bytes(good)
    monkeypatch.setattr(ic, "GRYPE_SHA256", hashlib.sha256(good).hexdigest())
    dest = tmp_path / "bin" / "grype"
    assert ic.install(dest, url=(tmp_path / "good.tgz").as_uri()) == 0
    assert dest.read_bytes() == b"#!/bin/sh\necho grype\n" and dest.stat().st_mode & 0o111
    other = _archive({"grype": b"something else"})
    (tmp_path / "other.tgz").write_bytes(other)
    dest.unlink()
    assert ic.install(dest, url=(tmp_path / "other.tgz").as_uri()) == 1 and not dest.exists()
    assert "rien n'est installé" in capsys.readouterr().err


def test_an_archive_without_the_binary_installs_nothing(tmp_path, monkeypatch):
    body = _archive({"README.md": b"x"})
    (tmp_path / "a.tgz").write_bytes(body)
    monkeypatch.setattr(ic, "GRYPE_SHA256", hashlib.sha256(body).hexdigest())
    assert ic.install(tmp_path / "grype", url=(tmp_path / "a.tgz").as_uri()) == 1
    assert not (tmp_path / "grype").exists()


def test_the_pin_names_one_release_of_grype_and_its_sha256():
    assert re.fullmatch(r"v\d+\.\d+\.\d+", ic.GRYPE_VERSION) and re.fullmatch(r"[0-9a-f]{64}", ic.GRYPE_SHA256)
    assert ic.GRYPE_URL == (f"https://github.com/anchore/grype/releases/download/{ic.GRYPE_VERSION}/"
                            f"grype_{ic.GRYPE_VERSION[1:]}_linux_amd64.tar.gz")


def test_the_scan_never_updates_the_database_and_judges_what_grype_wrote(tmp_path):
    """The database is fetched in a step of its own (retried); the scan reads it as it is."""
    fake = tmp_path / "grype"
    seen = tmp_path / "seen"
    fake.write_text("#!/bin/sh\n"
                    f'echo "$GRYPE_DB_AUTO_UPDATE $GRYPE_CHECK_FOR_APP_UPDATE $*" > "{seen}"\n'
                    'out=""; while [ $# -gt 0 ]; do [ "$1" = --file ] && out=$2; shift; done\n'
                    f"echo '{json.dumps({'distro': DEBIAN, 'matches': [_match()]})}' > \"$out\"\n")
    fake.chmod(0o755)
    out = tmp_path / "r.json"
    res = subprocess.run([sys.executable, str(SCRIPT), "scan", "eregion-gate/annatar", "--grype", str(fake),
                          "--json", str(out)], capture_output=True, text=True, timeout=30)
    assert res.returncode == 1 and "CVE-2026-0001" in res.stdout
    assert seen.read_text().split() == ["false", "false", "docker:eregion-gate/annatar", "-o", "json", "--file", str(out)]
    fake.write_text("#!/bin/sh\nexit 3\n")
    res = subprocess.run([sys.executable, str(SCRIPT), "scan", "x", "--grype", str(fake), "--json", str(out)],
                         capture_output=True, text=True, timeout=30)
    assert res.returncode == 2                                # grype failed: never a pass


# ── Dependabot proposes the base image's bump ─────────────────────────────────────────

DEPENDABOT = ROOT / ".github" / "dependabot.yml"


def _pinned_dockerfiles() -> dict[str, str]:
    """Each Dockerfile of the repository whose base is pinned by its digest: its directory → its FROM."""
    out = {}
    for path in sorted(ROOT.glob("*/Dockerfile")):
        froms = re.findall(r"(?m)^FROM\s+(\S+)", path.read_text(encoding="utf-8"))
        if froms and "@sha256:" in froms[0]:
            out[f"/{path.parent.name}"] = froms[0]
    return out


def test_dependabot_proposes_the_digest_of_every_pinned_base_image_weekly_in_one_pull_request():
    doc = yaml.safe_load(DEPENDABOT.read_text(encoding="utf-8"))
    assert doc["version"] == 2
    (docker,) = [u for u in doc["updates"] if u["package-ecosystem"] == "docker"]
    pinned = _pinned_dockerfiles()
    assert set(pinned) == {"/glorfindel", "/annatar"} and sorted(docker["directories"]) == sorted(pinned)
    assert docker["schedule"]["interval"] == "weekly"
    assert docker["groups"] == {"base-image": {"patterns": ["python"]}}          # both Dockerfiles, one PR
    (ignored,) = docker["ignore"]
    assert ignored["dependency-name"] == "python"
    assert sorted(ignored["update-types"]) == ["version-update:semver-major", "version-update:semver-minor"]


def test_both_images_start_from_the_same_base_by_its_digest():
    """One bump moves both (Dependabot's group): a base pinned apart would be refreshed apart."""
    froms = set(_pinned_dockerfiles().values())
    assert len(froms) == 1 and re.fullmatch(r"python:3\.12-slim@sha256:[0-9a-f]{64}", froms.pop())


def test_no_dockerfile_upgrades_its_packages_at_build():
    """The image is what its digest says: no apt-get upgrade (docs/operations.md, « Les images publiées »)."""
    for path in ROOT.glob("*/Dockerfile"):
        code = "\n".join(ln for ln in path.read_text(encoding="utf-8").splitlines() if not ln.lstrip().startswith("#"))
        assert not re.search(r"apt(-get)?\s+(dist-|full-)?upgrade", code), path


# ── The written exceptions: one layer, each package at its exact version, each exception dated ─────────
# ZLIB1 (#962) set the rules; LIBC1 (#1098) followed; both left with the bump to Debian 13.8 (OSSL1, #1784),
# whose base carries their fixes. The exceptions written today: OSSL1's, then LIBC2's (#1918), then SHD1's (#2019),
# in one layer.

OSSL = "3.5.10-1~deb13u1"
LIBC = "2.41-12+deb13u6"
SHADOW = "1:4.17.5-0+deb13u1"    # the epoch « 1: » included: shadow's version, as dpkg says it
EXCEPTIONS = ("OSSL1", "LIBC2", "SHD1")  # the exceptions written in both Dockerfiles, in the order they were decided
ISSUES = {"OSSL1": 1784, "LIBC2": 1918, "SHD1": 2019}
PINS = {"OSSL1": {"openssl": OSSL, "libssl3t64": OSSL, "openssl-provider-legacy": OSSL},
        "LIBC2": {"libc6": LIBC, "libc-bin": LIBC},
        "SHD1": {"passwd": SHADOW, "login.defs": SHADOW}}
EXCEPTION_PINS = " ".join(f"{package}={version}" for lot in EXCEPTIONS for package, version in PINS[lot].items())
EXCEPTION_RUN = ("RUN apt-get update && \\\n"
                 f"    apt-get install -y --no-install-recommends {EXCEPTION_PINS} && \\\n"
                 "    rm -rf /var/lib/apt/lists/*\n")
EXCEPTION_INSTRUCTION = (f"RUN apt-get update && apt-get install -y --no-install-recommends {EXCEPTION_PINS} "
                         "&& rm -rf /var/lib/apt/lists/*")
IMAGES = ("glorfindel", "annatar")


def _dockerfile(name: str) -> str:
    return (ROOT / name / "Dockerfile").read_text(encoding="utf-8")


def _instructions(text: str) -> list[str]:
    """A Dockerfile's instructions as docker reads them: comments dropped, a line continued by a backslash
    joined to the next, the keyword in upper case, the words separated by one space."""
    out, cur = [], ""
    for line in text.splitlines():
        if not cur and line.lstrip().startswith("#"):
            continue
        if line.rstrip().endswith("\\"):
            cur += line.rstrip()[:-1] + " "
            continue
        cur += line
        if cur.split():
            keyword, _, rest = cur.strip().partition(" ")
            out.append(f"{keyword.upper()} {' '.join(rest.split())}")
        cur = ""
    return out


def _exception(text: str) -> str:
    """The exceptions as written: their comments, from the first one's « # <LOT> (#N) » (EXCEPTIONS[0], whichever
    it is), through the layer: removing one exception leaves the others' comments and this test standing."""
    start = text.index(f"# {EXCEPTIONS[0]} (#{ISSUES[EXCEPTIONS[0]]})")
    return text[start:text.index(EXCEPTION_RUN, start) + len(EXCEPTION_RUN)]


def _comment(text: str, lot: str) -> str:
    """One exception's own comment: from « # <LOT> (#N) — » to the next exception's, or to the layer."""
    block = _exception(text)
    start = block.index(f"# {lot} (#{ISSUES[lot]}) — ")
    ends = [m.start() for m in re.finditer(r"(?m)^# [A-Z][A-Z0-9-]* \(#\d+\) — |^RUN ", block) if m.start() > start]
    return block[start:min(ends)]


def _installed(instruction: str) -> dict[str, str]:
    """The packages an apt-get install of the instruction names, each to the version it pins."""
    out = {}
    for command in re.split(r"&&|;|\|\|", instruction):
        words = command.split()
        if "install" in words and ("apt-get" in words or "apt" in words):
            for word in words[words.index("install") + 1:]:
                if not word.startswith("-"):
                    package, _, version = word.partition("=")
                    out[package] = version
    return out


def test_both_dockerfiles_carry_the_same_exception_byte_for_byte_with_the_exact_version():
    """One decision each, one text: an exception edited in one Dockerfile only would leave the other image
    with the CVEs, or with another version than the one decided; every package named, none left to the
    version apt-get resolves for it; one layer for them all, never a second apt-get."""
    texts = {name: _dockerfile(name) for name in IMAGES}
    for name, text in texts.items():
        assert text.count(EXCEPTION_RUN) == 1, name
        for lot in EXCEPTIONS:
            assert text.count(f"# {lot} (#{ISSUES[lot]})") == 1, (name, lot)
        assert [i for i in _instructions(text) if re.search(r"openssl|libssl|libc|passwd|login", i)] == [EXCEPTION_INSTRUCTION], name
    assert _exception(texts["glorfindel"]) == _exception(texts["annatar"])


@pytest.mark.parametrize("lot", EXCEPTIONS)
def test_each_exception_installs_its_packages_at_the_exact_version_decided(lot):
    """Each exception's packages, all of them, at the version its decision names: one left out stays at the
    base's vulnerable version, another version is not the one decided."""
    for name in IMAGES:
        (layer,) = [i for i in _instructions(_dockerfile(name)) if "apt-get" in i]
        installed = _installed(layer)
        assert {p: installed.get(p) for p in PINS[lot]} == PINS[lot], (name, lot, installed)


def test_the_exception_is_the_first_layer_after_from_run_as_root_before_any_user():
    """apt-get needs root, and the layer must not depend on what the image copies after it."""
    for name in IMAGES:
        instructions = _instructions(_dockerfile(name))
        assert instructions[0].startswith("FROM python:3.12-slim@sha256:"), name
        assert instructions[1] == EXCEPTION_INSTRUCTION, (name, instructions[1])
        assert instructions[2].startswith("WORKDIR "), (name, instructions[2])
        users = [n for n, i in enumerate(instructions) if i.startswith("USER ")]
        assert users and min(users) > 1, name


def test_every_apt_get_install_names_each_package_at_an_exact_version():
    """Never a free version, never a pattern: the image is what the Dockerfile and its digest say."""
    for path in sorted(ROOT.glob("*/Dockerfile")):
        for instruction in _instructions(path.read_text(encoding="utf-8")):
            for command in re.split(r"&&|;|\|\|", instruction):
                words = command.split()
                if "apt-get" not in words and "apt" not in words:
                    continue
                verb = [w for w in words if not w.startswith("-") and w not in ("RUN", "apt-get", "apt")]
                assert not verb or verb[0] in ("update", "install"), (path, command)
                if verb and verb[0] == "install":
                    packages = verb[1:]
                    assert packages, (path, command)
                    for package in packages:
                        assert re.fullmatch(r"[a-z0-9][a-z0-9.+-]*=[0-9][A-Za-z0-9.+:~-]*", package), (path, package)


def test_the_written_exceptions_are_the_only_packages_installed_and_the_earlier_ones_left():
    """The list of the exceptions written: each one a dated comment « # <LOT> (#N) — », their one layer, nothing
    else installed by apt-get. ZLIB1's zlib1g and LIBC1's libc6 and libc-bin at +deb13u5 left with Debian 13.8:
    a layer of theirs back would pin what the base already carries, a version the next bump would have to chase."""
    expected = {package: version for lot in EXCEPTIONS for package, version in PINS[lot].items()}
    for name in IMAGES:
        text = _dockerfile(name)
        assert tuple(re.findall(r"(?m)^# ([A-Z][A-Z0-9-]*) \(#\d+\) — ", text)) == EXCEPTIONS, name
        (layer,) = [i for i in _instructions(text) if "apt-get" in i]
        assert _installed(layer) == expected, (name, _installed(layer))
        assert layer == EXCEPTION_INSTRUCTION, name
        assert not re.search(r"\bzlib1g=", text), name
        assert not re.search(r"\blibc(6|-bin)=2\.41-12\+deb13u5\b", text), name


_SAID = {
    "OSSL1": ("CVE-2026-84786", "CVE-2026-95691", "CVE-2026-95692", "CVE-2026-107494", "CVE-2026-107496",
              "CVE-2026-121482", "CVE-2026-124709", "the base's 3.5.9-1~deb13u1", "trixie-security",
              "Jonathan's decision of 06/12", "never an apt-get upgrade, never a free version",
              "Remove these three packages from the layer as soon as the base digest carries openssl, libssl3t64 "
              "and openssl-provider-legacy 3.5.10-1~deb13u1 or newer",
              "in the very PR of Dependabot's bump that brings it",
              "the build breaks loudly — on purpose"),
    "LIBC2": ("CVE-2026-84243", "CVE-2026-136270", "the base's 2.41-12+deb13u5", "fixed them in 2.41-12+deb13u6",
              "trixie-security", "Jonathan's decision of 09/12", "never an apt-get upgrade, never a free version",
              "Remove libc6 and libc-bin from the layer as soon as the base digest carries them at "
              "2.41-12+deb13u6 or newer", "in the very PR of Dependabot's bump that brings it",
              "the layer itself leaves with the last of its exceptions",
              "apt-get no longer finds it and the build breaks loudly — on purpose",
              "never another version slipped in unseen"),
    "SHD1": ("CVE-2026-150246", "the base's 1:4.17.4-2", "fixed it in 1:4.17.5-0+deb13u1", "the epoch 1: included",
             "trixie-security", "Jonathan's decision of 16/12", "never an apt-get upgrade, never a free version",
             "they bring no other package", "login, from another source package, stays the base's",
             "Remove passwd and login.defs from the layer as soon as the base digest carries them at "
             "1:4.17.5-0+deb13u1 or newer", "in the very PR of Dependabot's bump that brings it",
             "the layer itself leaves with the last of its exceptions",
             "apt-get no longer finds it and the build breaks loudly — on purpose",
             "never another version slipped in unseen"),
}


@pytest.mark.parametrize("lot", EXCEPTIONS)
def test_the_exception_says_its_reason_its_date_and_when_to_remove_it(lot):
    """A pin nobody knows when to drop stays forever: each exception's comment carries its own way out."""
    assert set(_SAID) == set(EXCEPTIONS)
    for name in IMAGES:
        text = " ".join(_comment(_dockerfile(name), lot).replace("#", " ").split())
        for said in _SAID[lot]:
            assert said in text, (name, lot, said)


def test_the_header_says_the_exception_once():
    """« no apt-get upgrade here » stays the rule, and names its exceptions written below, in both Dockerfiles
    (the list of every exception: OSSL1, LIBC2 and SHD1; one alone would be said « the one exception »)."""
    count = {1: "the one exception", 2: "the two exceptions", 3: "the three exceptions"}[len(EXCEPTIONS)]
    for name in IMAGES:
        header = _dockerfile(name).split("\nFROM ", 1)[0]
        assert header.count("no apt-get upgrade here") == 1, name
        assert " ".join(header.replace("#", " ").split()).count(
            f"but for {count} written and dated below ({', '.join(EXCEPTIONS)}), each package at its exact version"
        ) == 1, name


def test_the_operations_doc_says_the_exception_and_its_removal():
    doc = " ".join((ROOT / "docs" / "operations.md").read_text(encoding="utf-8").split())
    for said in ("OSSL1", "#1784", "CVE-2026-84786", "CVE-2026-124709", "`3.5.10-1~deb13u1`", "`3.5.9-1~deb13u1`",
                 "trixie-security", "retirer ces trois paquets de la couche dans la même PR",
                 "Les couches de ZLIB1 et de LIBC1 sont parties avec cette montée",
                 "LIBC2", "#1918", "CVE-2026-84243", "CVE-2026-136270", "`2.41-12+deb13u6`", "`2.41-12+deb13u5`",
                 "retirer `libc6` et `libc-bin` de la couche dans la même PR",
                 "la couche part avec sa dernière exception", "`EREGION_EXCEPTION_IMAGES",
                 "SHD1", "#2019", "CVE-2026-150246", "`1:4.17.5-0+deb13u1`", "`1:4.17.4-2`",
                 "retirer `passwd` et `login.defs` de la couche dans la même PR"):
        assert said in doc, said


# What a built image must carry: each exception's packages at the exact version its layer installs; ZLIB1's fix
# at its version or newer, from the base alone.
_AT_LEAST = {"zlib1g": "1:1.3.dfsg+really1.3.1-1+deb13u1"}
_BUILT = [i.strip() for i in os.environ.get("EREGION_EXCEPTION_IMAGES", "").split(",") if i.strip()]


@pytest.mark.skipif(not _BUILT, reason="EREGION_EXCEPTION_IMAGES names no image built on this workstation")
@pytest.mark.parametrize("image", _BUILT or ["-"])
def test_a_built_image_carries_the_fixed_packages(image):
    """Optional, on the workstation only: images already built (never built here), read without network."""
    import shutil
    if not shutil.which("docker"):
        pytest.skip("no docker")

    def run(entrypoint, *args):
        return subprocess.run(["docker", "run", "--rm", "--network", "none", "--entrypoint", entrypoint, image, *args],
                              capture_output=True, text=True, timeout=120)

    exact = {package: version for lot in EXCEPTIONS for package, version in PINS[lot].items()}
    for package in (*exact, *_AT_LEAST):
        res = run("dpkg-query", "-W", "-f=${Version}", package)
        assert res.returncode == 0, (package, res.stderr)
        if package in _AT_LEAST:
            assert run("dpkg", "--compare-versions", res.stdout, "ge", _AT_LEAST[package]).returncode == 0, (
                package, res.stdout)
        else:
            assert res.stdout == exact[package], (package, res.stdout)
