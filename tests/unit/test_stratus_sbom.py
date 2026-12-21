"""SBM1 (#1982): the control-plane injector's chain said (an SBOM) and judged (a dated scan) on the
operator's workstation, and the image that carries it refused without a fresh accepted scan
(scripts/stratus_sbom.py; Jonathan's decisions of 17/12: local only, only the binary we build
refuses, a dated acceptance reviewed as code). Hermetic: a fake staging and a fake PIN, the outputs of
syft and grype written by the test through the injected runner — no network, no real tool. The paths
grype gives are held by tests/fixtures/grype_stratus_chain.json, reduced from a real grype v0.121.1
report on the staging of 17/12.
"""
import hashlib
import importlib.util
import io
import json
import re
import shutil
import subprocess
import sys
import time
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

_REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(_REPO / "scripts"))
_spec = importlib.util.spec_from_file_location("stratus_sbom", _REPO / "scripts" / "stratus_sbom.py")
ss = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ss)

NOW = datetime(2026, 12, 17, 9, 0, 0, tzinfo=timezone.utc)
COMMIT = "2b63bed6d0d976b03e5124011ac9d53a9e6ecdf2"
STRATUS = b"\x7fELF fake stratus built by us"
TF = b"\x7fELF fake terraform 1.3.10"
PROVIDERS = {"azurerm": "4.81.0", "azuread": "2.53.1", "random": "3.6.3"}


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


_ZIP_DATE = (1980, 1, 1, 0, 0, 0)   # a fixed date: writestr(name) stamps the clock (2 s steps), so
                                    # two builds of one content would differ across a tick (SBM2)


def _zip(members: dict) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name, data in members.items():
            z.writestr(zipfile.ZipInfo(name, date_time=_ZIP_DATE), data)
    return buf.getvalue()


def _tf_zip() -> bytes:
    return _zip({"terraform": TF})


def _provider_zip(ptype: str, ver: str) -> bytes:
    return _zip({"LICENSE.txt": b"MPL", f"terraform-provider-{ptype}_v{ver}_x5": f"provider {ptype}".encode()})


@pytest.fixture
def staged(tmp_path):
    """A staging as make stratus-build leaves it, and the PIN that pins it."""
    st = tmp_path / "staged"
    (st / "home").mkdir(parents=True)
    (st / ".gitkeep").write_text("")
    (st / "stratus").write_bytes(STRATUS)
    (st / "home" / "terraform").write_bytes(TF)
    (st / "home" / "terraform.sha256").write_text(_sha(TF) + "  terraform\n")
    (st / "terraformrc").write_text("provider_installation {}\n")
    lines = [f"#   commit  : {COMMIT}   (= tag v2.39.0)", f"#   {_sha(STRATUS)}  stratus",
             f"#       {_sha(_tf_zip())}  terraform_1.3.10_linux_amd64.zip"]
    for ptype, ver in PROVIDERS.items():
        name = f"terraform-provider-{ptype}_{ver}_linux_amd64.zip"
        d = st / "plugin-cache" / "registry.terraform.io" / "hashicorp" / ptype
        d.mkdir(parents=True)
        (d / name).write_bytes(_provider_zip(ptype, ver))
        lines.append(f"#       {_sha(_provider_zip(ptype, ver))}  {name}")
    pin = tmp_path / "PIN"
    pin.write_text("\n".join(lines) + "\n")
    return st, pin


def _match(vid, severity, package, version, path, *, state="fixed", fixed=("9.9.9",)):
    return {"vulnerability": {"id": vid, "severity": severity,
                              "fix": {"state": state, "versions": list(fixed)}},
            "artifact": {"name": package, "version": version, "type": "go-module",
                         "locations": [{"path": path}]}}


TF_PATH = "/home/terraform"
AZURERM = ("/plugin-cache/registry.terraform.io/hashicorp/azurerm/terraform-provider-azurerm_4.81.0_linux_amd64/"
           "terraform-provider-azurerm_v4.81.0_x5")


def _grype(matches) -> dict:
    return {"matches": matches, "distro": {"name": "", "version": ""}, "source": {"type": "directory"},
            "descriptor": {"name": "grype", "version": "0.121.1",
                           "db": {"status": {"built": "2026-12-17T06:19:49Z", "valid": True}}}}


class Tools:
    """The injected runner: syft and grype write what the test says; every call is kept."""

    def __init__(self, report, *, sbom=None, update_rc=0):
        self.report, self.update_rc, self.calls, self.trees = report, update_rc, [], []
        self.sbom = sbom if sbom is not None else {
            "spdxVersion": "SPDX-2.3", "SPDXID": "SPDXRef-DOCUMENT", "name": "/tmp/tree",
            "packages": [{"name": "stdlib", "SPDXID": "SPDXRef-Package-go-stdlib", "versionInfo": "go1.27.5",
                          "sourceInfo": "acquired package info from go module information: /stratus"}],
            "relationships": []}

    def __call__(self, argv, env):
        self.calls.append((list(argv), dict(env)))
        if argv[1:3] == ["db", "update"]:
            return self.update_rc
        target = next(a for a in argv if a.startswith("dir:"))[4:]
        self.trees.append(sorted(p.relative_to(target).as_posix() for p in Path(target).rglob("*") if p.is_file()))
        if Path(argv[0]).name == "syft":
            out = next(a for a in argv if a.startswith("spdx-json="))[len("spdx-json="):]
            Path(out).write_text(json.dumps(self.sbom))
        else:
            out = argv[argv.index("--file") + 1]
            Path(out).write_text(self.report if isinstance(self.report, str) else json.dumps(self.report))
        return 0


def _prove(st, pin, tools, now=NOW, accepted=None):
    accepted = accepted or st.parent / "no-acceptance.json"
    return ss.prove(st, syft=Path("/x/syft"), grype=Path("/x/grype"), runner=tools, pin=pin, now=now,
                    accepted=accepted)


def _scan(st):
    return json.loads((st / ss.SCAN_NAME).read_text())


# ── the rule: only the binary we build refuses ────────────────────────────────────────────


def test_a_high_cve_fixed_upstream_in_the_stratus_binary_refuses(staged, capsys):
    st, pin = staged
    rc = _prove(st, pin, Tools(_grype([_match("GO-2026-7051", "High", "golang.org/x/net", "v0.63.0", "/stratus",
                                              fixed=("0.64.0",))])))
    assert rc == 1
    report = _scan(st)
    assert report["verdict"] == "refused"
    assert [r["id"] for r in report["refused"]] == ["GO-2026-7051"]
    out = capsys.readouterr().out
    assert "GO-2026-7051" in out and "Move the pin" in out
    assert ss.gate(st, now=NOW) == 1


def test_the_same_cve_in_terraform_or_a_provider_is_accepted_and_listed(staged, capsys):
    st, pin = staged
    rc = _prove(st, pin, Tools(_grype([
        _match("GO-2026-7051", "High", "golang.org/x/net", "v0.5.0", TF_PATH, fixed=("0.64.0",)),
        _match("GO-2026-6612", "Critical", "stdlib", "go1.26.5", AZURERM, fixed=("1.26.9",)),
    ])))
    assert rc == 0
    report = _scan(st)
    assert report["verdict"] == "accepted" and report["refused"] == []
    assert report["chain"]["count"] == 2
    assert [e["id"] for e in report["chain"]["all"]] == ["GO-2026-6612", "GO-2026-7051"]   # the most serious first
    out = capsys.readouterr().out
    assert "2 vulnerabilities" in out and "GO-2026-6612" in out and "GO-2026-7051" in out


def test_a_cve_without_a_fix_never_refuses(staged):
    st, pin = staged
    rc = _prove(st, pin, Tools(_grype([
        _match("GO-2026-0001", "Critical", "stdlib", "go1.27.5", "/stratus", state="not-fixed", fixed=()),
        _match("GO-2026-0002", "High", "stdlib", "go1.27.5", "/stratus", state="fixed", fixed=()),
        _match("GO-2026-0003", "Medium", "stdlib", "go1.27.5", "/stratus", fixed=("1.27.6",)),
    ])))
    assert rc == 0
    report = _scan(st)
    assert report["verdict"] == "accepted" and report["ours_other"]["count"] == 3
    assert {e["id"] for e in report["ours_other"]["all"]} == {"GO-2026-0001", "GO-2026-0002", "GO-2026-0003"}


def test_the_severity_is_read_without_its_case_and_an_unknown_word_refuses(staged):
    st, pin = staged
    assert _prove(st, pin, Tools(_grype([_match("X-1", "HIGH", "stdlib", "go1.27.5", "/stratus")]))) == 1
    assert _prove(st, pin, Tools(_grype([_match("X-2", "Severe", "stdlib", "go1.27.5", "/stratus")]))) == 2
    assert not (st / ss.SCAN_NAME).exists()


@pytest.mark.parametrize("report", [
    "not json",
    {"no": "matches"},
    _grype([{"vulnerability": "x"}]),
    _grype([dict(_match("X-3", "High", "stdlib", "go1.27.5", "/stratus"),
                 artifact={"name": "stdlib", "version": "go1.27.5", "type": "go-module"})]),
    _grype([dict(_match("X-4", "Low", "stdlib", "go1.19.6", TF_PATH),
                 artifact={"name": "stdlib", "version": "go1.19.6", "locations": [{"path": ""}]})]),
    dict(_grype([]), descriptor={"version": "0.121.1"}),
    _grype([_match("X-5", "Low", "stdlib", "go1.19.6", "/usr/bin/other")]),
    _grype([_match("X-6", "Low", "stdlib", "go1.19.6", "/home/terraform.sha256")]),
    _grype([_match("X-7", "Low", "stdlib", "go1.19.6", "/plugin-cache/registry.terraform.io/hashicorp/azurerm")]),
], ids=["not-json", "no-matches", "no-vulnerability", "no-location", "empty-location", "no-db-date",
        "no-piece", "beside-terraform", "provider-dir-itself"])
def test_an_unreadable_report_refuses_and_leaves_no_scan(staged, report):
    st, pin = staged
    (st / ss.SCAN_NAME).write_text(json.dumps({"verdict": "accepted"}))   # an older one: removed first
    assert _prove(st, pin, Tools(report)) == 2
    assert not (st / ss.SCAN_NAME).exists() and not (st / ss.SBOM_NAME).exists()
    assert ss.gate(st, now=NOW) == 1


def test_the_judgment_is_the_release_gates_not_a_copy():
    """readings() is image_cves's: the release gate's rule and this one read a match the same way."""
    src = (_REPO / "scripts" / "stratus_sbom.py").read_text()
    assert "ic.readings(" in src and "REFUSED_SEVERITIES" not in src and "SEVERITIES =" not in src


def test_the_database_is_updated_in_a_step_of_its_own_never_during_the_scan(staged):
    st, pin = staged
    tools = Tools(_grype([]))
    assert _prove(st, pin, tools) == 0
    (update, update_env), _syft, (scan, scan_env) = tools.calls
    assert update[1:] == ["db", "update"] and update_env.get("GRYPE_DB_AUTO_UPDATE") != "false"
    assert scan_env["GRYPE_DB_AUTO_UPDATE"] == "false" and "json" in scan
    assert _prove(st, pin, Tools(_grype([]), update_rc=1)) == 2
    assert not (st / ss.SCAN_NAME).exists()


def test_the_report_is_dated_and_names_what_it_scanned(staged):
    st, pin = staged
    assert _prove(st, pin, Tools(_grype([]))) == 0
    report = _scan(st)
    assert report["generated_at"] == "2026-12-17T09:00:00Z"
    assert report["grype_version"] == "0.121.1" and report["db_built"] == "2026-12-17T06:19:49Z"
    assert report["db_age_hours"] == 2.7
    assert report["files"]["stratus"] == _sha(STRATUS)
    assert ss.SBOM_NAME in report["files"] and ss.SCAN_NAME not in report["files"] and ".gitkeep" not in report["files"]


def test_the_tree_scanned_unpacks_each_provider_and_leaves_the_proofs_aside(staged):
    st, pin = staged
    tools = Tools(_grype([]))
    assert _prove(st, pin, tools) == 0
    tree = tools.trees[0]
    assert "stratus" in tree and "home/terraform" in tree
    assert ("plugin-cache/registry.terraform.io/hashicorp/azurerm/terraform-provider-azurerm_4.81.0_linux_amd64/"
            "terraform-provider-azurerm_v4.81.0_x5") in tree
    assert not any(p.endswith(".zip") or p in (ss.SBOM_NAME, ss.SCAN_NAME) for p in tree)


def test_an_archive_member_that_is_not_a_plain_name_refuses(staged):
    st, pin = staged
    z = next(st.glob("plugin-cache/**/terraform-provider-random_*.zip"))
    z.write_bytes(_zip({"../evil": b"x"}))
    lines = pin.read_text().splitlines()
    pin.write_text("\n".join(ln for ln in lines if "random" not in ln) + f"\n#   {_sha(z.read_bytes())}  {z.name}\n")
    assert _prove(st, pin, Tools(_grype([]))) == 1
    assert not (st / ss.SCAN_NAME).exists()


def test_a_test_zip_has_the_same_bytes_whatever_the_clock(monkeypatch):
    """SBM2: the fixture builds a zip and the test builds it again to compare shas; across a 2 s
    tick of the clock, a zip stamped with the time would differ, and the test would fail at random."""
    first_tf, first_provider = _tf_zip(), _provider_zip("azurerm", "3.0.0")
    later = time.time() + 86400  # a day, never the same local time, even across a DST change
    monkeypatch.setattr(time, "time", lambda: later)
    assert _sha(_tf_zip()) == _sha(first_tf)
    assert _sha(_provider_zip("azurerm", "3.0.0")) == _sha(first_provider)


# ── the SBOM ────────────────────────────────────────────────────────────────────────────


def test_the_sbom_names_terraform_and_each_provider_with_the_sha_of_the_pin(staged):
    st, pin = staged
    assert _prove(st, pin, Tools(_grype([]))) == 0
    doc = json.loads((st / ss.SBOM_NAME).read_text())
    assert doc["spdxVersion"] == "SPDX-2.3"
    assert any(p["name"] == "stdlib" for p in doc["packages"])          # syft's packages kept
    pinned = {p["name"]: p for p in doc["packages"] if p["SPDXID"].startswith("SPDXRef-Package-eregion-pinned-")}
    assert pinned["terraform"]["versionInfo"] == "1.3.10"
    assert pinned["terraform"]["checksums"] == [{"algorithm": "SHA256", "checksumValue": _sha(_tf_zip())}]
    for ptype, ver in PROVIDERS.items():
        p = pinned[f"terraform-provider-{ptype}"]
        assert p["versionInfo"] == ver
        assert p["checksums"] == [{"algorithm": "SHA256", "checksumValue": _sha(_provider_zip(ptype, ver))}]
        assert p["downloadLocation"].startswith("https://releases.hashicorp.com/")
    assert pinned["stratus-red-team"]["versionInfo"] == COMMIT
    assert pinned["stratus-red-team"]["checksums"][0]["checksumValue"] == _sha(STRATUS)
    described = {r["relatedSpdxElement"] for r in doc["relationships"] if r["relationshipType"] == "DESCRIBES"}
    assert {p["SPDXID"] for p in pinned.values()} <= described


@pytest.mark.parametrize("tamper", ["stratus", "provider", "terraform", "no-binary"])
def test_a_staged_file_not_the_pinned_one_gives_no_sbom(staged, tamper):
    st, pin = staged
    if tamper == "stratus":
        (st / "stratus").write_bytes(b"another binary")
    elif tamper == "provider":
        next(st.glob("plugin-cache/**/*.zip")).write_bytes(_zip({"x": b"y"}))
    elif tamper == "terraform":
        (st / "home" / "terraform").write_bytes(b"another terraform")
    else:
        (st / "stratus").unlink()
    tools = Tools(_grype([]))
    assert _prove(st, pin, tools) == 1
    assert tools.calls == [] and not (st / ss.SBOM_NAME).exists()


# ── the gate before the image ───────────────────────────────────────────────────────────


def _accepted(st, pin, now=NOW):
    assert _prove(st, pin, Tools(_grype([])), now=now) == 0


def test_the_gate_refuses_a_staging_without_a_scan(staged, capsys):
    st, _ = staged
    assert ss.gate(st, now=NOW) == 1
    assert "without a scan" in capsys.readouterr().err


def test_the_gate_passes_a_fresh_accepted_scan(staged):
    st, pin = staged
    _accepted(st, pin)
    assert ss.gate(st, now=NOW + timedelta(hours=1)) == 0


def test_seven_days_exactly_pass_one_second_more_refuses(staged):
    st, pin = staged
    _accepted(st, pin)
    assert ss.MAX_SCAN_AGE == timedelta(days=7)
    assert ss.gate(st, now=NOW + timedelta(days=7)) == 0
    assert ss.gate(st, now=NOW + timedelta(days=7, seconds=1)) == 1


def test_the_gate_refuses_a_stale_scan_and_one_from_the_future(staged):
    st, pin = staged
    _accepted(st, pin)
    assert ss.gate(st, now=NOW + timedelta(days=30)) == 1
    assert ss.gate(st, now=NOW - timedelta(seconds=1)) == 1


def test_a_changed_sha_refuses(staged, capsys):
    st, pin = staged
    _accepted(st, pin)
    (st / "terraformrc").write_text("provider_installation { direct {} }\n")   # same name, another sha
    assert ss.gate(st, now=NOW) == 1
    assert "terraformrc" in capsys.readouterr().err


def test_a_file_added_or_removed_after_the_scan_refuses(staged):
    st, pin = staged
    _accepted(st, pin)
    (st / "extra").write_text("x")
    assert ss.gate(st, now=NOW) == 1
    (st / "extra").unlink()
    assert ss.gate(st, now=NOW) == 0
    (st / ss.SBOM_NAME).unlink()
    assert ss.gate(st, now=NOW) == 1


@pytest.mark.parametrize("body", ["{", "[]", json.dumps({"verdict": "accepted"}),
                                  json.dumps({"generated_at": "2026-12-17T09:00:00", "files": {}, "verdict": "accepted"}),
                                  json.dumps({"generated_at": "2026-12-17T09:00:00Z", "files": [], "verdict": "accepted"})])
def test_the_gate_refuses_a_scan_that_does_not_read(staged, body):
    st, pin = staged
    _accepted(st, pin)
    (st / ss.SCAN_NAME).write_text(body)
    assert ss.gate(st, now=NOW) == 1


def test_the_gate_refuses_a_refused_verdict_even_when_fresh_and_matching(staged):
    st, pin = staged
    _accepted(st, pin)
    report = _scan(st)
    report["verdict"] = "refused"
    (st / ss.SCAN_NAME).write_text(json.dumps(report))
    assert ss.gate(st, now=NOW) == 1


def test_an_empty_staging_does_not_trigger_the_gate(tmp_path, capsys):
    st = tmp_path / "staged"
    st.mkdir()
    (st / ".gitkeep").write_text("")
    assert ss.gate(st, now=NOW) == 0
    assert "no Stratus staged" in capsys.readouterr().out
    assert ss.gate(tmp_path / "absent", now=NOW) == 0


def test_the_gate_runs_as_a_command_with_the_system_python(staged, tmp_path):
    st, _ = staged
    res = subprocess.run([sys.executable, "-I", str(_REPO / "scripts" / "stratus_sbom.py"), "gate", "--staged", str(st)],
                         capture_output=True, text=True, timeout=60, cwd=tmp_path)
    assert res.returncode == 1 and "without a scan" in res.stderr
    empty = tmp_path / "empty"
    empty.mkdir()
    res = subprocess.run([sys.executable, "-I", str(_REPO / "scripts" / "stratus_sbom.py"), "gate", "--staged", str(empty)],
                         capture_output=True, text=True, timeout=60, cwd=tmp_path)
    assert res.returncode == 0, res.stderr


# ── the Makefile ───────────────────────────────────────────────────────────────────────

MAKEFILE = (_REPO / "Makefile").read_text(encoding="utf-8")


def _recipe(target: str) -> list[str]:
    lines = MAKEFILE.splitlines()
    start = next(i for i, ln in enumerate(lines) if ln == f"{target}:" or ln.startswith(f"{target}: "))
    recipe = []
    for line in lines[start + 1:]:
        if not line.startswith("\t"):
            break
        recipe.append(line)
    return recipe


def _make_n(*args) -> list[str]:
    if shutil.which("make") is None:
        pytest.skip("make not installed")
    res = subprocess.run(["make", "-n", "--no-print-directory", "-C", str(_REPO), *args, "ORO_IP=203.0.113.7"],
                         capture_output=True, text=True, timeout=60)
    assert res.returncode == 0, res.stderr
    return res.stdout.splitlines()


def test_the_image_that_carries_stratus_is_gated_before_its_docker_build():
    """make orodruin-push-dev is the only path that carries the staging (annatar/Dockerfile COPY):
    the gate runs before its docker build, and nothing else on the way does any build."""
    out = _make_n("orodruin-push-dev")
    gate = next(i for i, ln in enumerate(out) if ln.strip() == "python3 scripts/stratus_sbom.py gate")
    build = next(i for i, ln in enumerate(out) if ln.startswith("docker build "))
    assert gate < build
    recipe = _recipe("orodruin-push-dev")
    assert recipe.index("\t@python3 scripts/stratus_sbom.py gate") < next(
        i for i, ln in enumerate(recipe) if "docker build" in ln)


def test_stratus_build_stages_then_proves():
    assert _recipe("stratus-build") == ["\t$(PYTHON) scripts/stratus_build.py",
                                         "\t$(PYTHON) scripts/stratus_sbom.py prove"]


def test_the_published_image_path_never_builds_so_never_carries_a_staging():
    out = "\n".join(_make_n("orodruin-push", "REF=v0.4.6"))
    assert "docker build" not in out and "stratus_sbom" not in out


def test_the_image_takes_the_proofs_with_the_staging():
    dockerfile = (_REPO / "annatar" / "Dockerfile").read_text()
    assert re.search(r"^COPY annatar/stratus/staged/ /opt/stratus/$", dockerfile, re.M)
    ignored = (_REPO / ".dockerignore").read_text()
    assert "staged" not in ignored and "spdx" not in ignored


def test_the_proofs_stay_out_of_git():
    gitignore = (_REPO / ".gitignore").read_text()
    assert "annatar/stratus/staged/*\n" in gitignore and "!annatar/stratus/staged/.gitkeep" in gitignore


def test_no_workflow_builds_or_scans_the_chain():
    """Local only (17/12): nothing in CI."""
    for wf in (_REPO / ".github" / "workflows").glob("*.y*ml"):
        assert "stratus" not in wf.read_text(encoding="utf-8").lower(), wf.name


# ── whose binary: the chain named positively, anything else unreadable (r1) ───────────────

FIXTURE = _REPO / "tests" / "fixtures" / "grype_stratus_chain.json"


def _real():
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


def test_the_real_grype_report_attributes_each_match_to_its_piece(staged):
    """grype v0.121.1's own paths (the fixture, reduced from the run of 17/12): /stratus, Terraform's
    binary and the file of each provider unpacked, every one placed; the two Highs of the binary we
    build refuse, Terraform's and the providers' are listed."""
    st, pin = staged
    assert FIXTURE.stat().st_size < 16_000
    assert _prove(st, pin, Tools(_real())) == 1
    report = _scan(st)
    assert sorted(e["id"] for e in report["refused"]) == ["GHSA-fpmh-frq8-7rj8", "GO-2026-7051"]
    assert {e["binary"] for e in report["refused"]} == {"/stratus"}
    assert {Path(e["binary"]).name for e in report["chain"]["all"]} == {
        "terraform", "terraform-provider-azurerm_v4.81.0_x5", "terraform-provider-azuread_v2.53.1_x5",
        "terraform-provider-random_v3.6.3_x5"}


def test_a_path_of_no_pinned_piece_never_passes_for_the_chain(staged):
    st, pin = staged
    real = _real()
    real["matches"][0]["artifact"]["locations"][0]["path"] = "/home/terraform-other"
    assert _prove(st, pin, Tools(real)) == 2
    assert not (st / ss.SCAN_NAME).exists()


def test_an_sbom_that_does_not_place_the_binary_we_build_refuses(staged, capsys):
    st, pin = staged
    sbom = {"spdxVersion": "SPDX-2.3", "SPDXID": "SPDXRef-DOCUMENT", "relationships": [],
            "packages": [{"name": "stdlib", "SPDXID": "SPDXRef-x",
                          "sourceInfo": "acquired package info from go module information: /home/terraform"}]}
    assert _prove(st, pin, Tools(_grype([]), sbom=sbom)) == 2
    assert "places no package in /stratus" in capsys.readouterr().err
    assert not (st / ss.SBOM_NAME).exists() and not (st / ss.SCAN_NAME).exists()


@pytest.mark.parametrize("extra", ["notes.txt", "home/terraform.bak", "plugin-cache/registry.terraform.io/hashicorp/azurerm/x",
                                   "plugin-cache/terraform-provider-azurerm_4.81.0_linux_amd64.zip"])
def test_a_file_the_build_does_not_stage_refuses_before_any_tool(staged, extra):
    st, pin = staged
    (st / extra).parent.mkdir(parents=True, exist_ok=True)
    (st / extra).write_bytes(b"x")
    tools = Tools(_grype([]))
    assert _prove(st, pin, tools) == 1
    assert tools.calls == [] and not (st / ss.SBOM_NAME).exists()


# ── the dated acceptance (Jonathan's third decision, 17/12) ────────────────────────────────

def _acceptance(path, *, sha=None, on="2026-12-17", expires="2027-01-16", vid="GO-2026-7051",
                package="golang.org/x/net", version="v0.63.0", **more):
    entry = {"id": vid, "package": package, "version": version, "binary_sha256": sha or _sha(STRATUS),
             "reason": "pinned upstream; accepted until upstream moves", "accepted_on": on, "expires": expires}
    entry.update(more)
    path.write_text(json.dumps({"about": "test", "accepted": [entry]}))
    return path


def test_an_accepted_vulnerability_is_listed_apart_with_its_expiry_and_any_other_refuses(staged, capsys):
    st, pin = staged
    acc = _acceptance(st.parent / "acc.json")
    assert _prove(st, pin, Tools(_real()), accepted=acc) == 1   # the other High still refuses
    report = _scan(st)
    assert [e["id"] for e in report["refused"]] == ["GHSA-fpmh-frq8-7rj8"]
    assert [(e["id"], e["expires"]) for e in report["accepted"]] == [("GO-2026-7051", "2027-01-16")]
    real = _real()
    real["matches"] = [m for m in real["matches"] if m["vulnerability"]["id"] != "GHSA-fpmh-frq8-7rj8"]
    capsys.readouterr()
    assert _prove(st, pin, Tools(real), accepted=acc) == 0
    report = _scan(st)
    assert report["verdict"] == "accepted" and report["refused"] == []
    out = capsys.readouterr().out
    assert "! accepted until 2027-01-16" in out and "GO-2026-7051" in out
    assert ss.gate(st, now=NOW) == 0
    assert "GO-2026-7051 accepted until 2027-01-16" in capsys.readouterr().out


@pytest.mark.parametrize("other", [{"vid": "GO-2026-7052"}, {"package": "golang.org/x/crypto"}, {"version": "v0.62.0"}])
def test_an_acceptance_never_covers_another_cve_package_or_version(staged, other):
    st, pin = staged
    acc = _acceptance(st.parent / "acc.json", **other)
    real = _real()
    real["matches"] = [m for m in real["matches"] if m["vulnerability"]["id"] != "GHSA-fpmh-frq8-7rj8"]
    assert _prove(st, pin, Tools(real), accepted=acc) == 1
    assert [e["id"] for e in _scan(st)["refused"]] == ["GO-2026-7051"]


def test_an_expired_acceptance_refuses_and_says_so(staged, capsys):
    st, pin = staged
    acc = _acceptance(st.parent / "acc.json", on="2026-11-20", expires="2026-12-17")
    real = _real()
    real["matches"] = [m for m in real["matches"] if m["vulnerability"]["id"] != "GHSA-fpmh-frq8-7rj8"]
    assert _prove(st, pin, Tools(real), accepted=acc) == 1
    report = _scan(st)
    assert report["refused"][0]["acceptance_expired"] == "2026-12-17" and report["accepted"] == []
    assert "its acceptance expired on 2026-12-17" in capsys.readouterr().out
    assert _prove(st, pin, Tools(real), accepted=acc, now=datetime(2026, 12, 16, 23, 59, 59, tzinfo=timezone.utc)) == 0
    capsys.readouterr()
    assert _prove(st, pin, Tools(real), accepted=acc, now=datetime(2026, 12, 17, tzinfo=timezone.utc)) == 1
    assert _scan(st)["refused"][0]["acceptance_expired"] == "2026-12-17"


@pytest.mark.parametrize("bad, says", [
    ({"sha": "0" * 64}, "bound to another Stratus binary"),
    ({"on": "2026-12-17", "expires": "2027-01-17"}, "runs 31 days"),
    ({"on": "2026-12-17", "expires": "2026-12-17"}, "runs 0 days"),
    ({"expires": "16/01/2027"}, "acc.json"),
    ({"reason": ""}, "without exactly"),
    ({"extra": "field"}, "without exactly"),
    ({"on": "2030-01-01", "expires": "2030-01-31"}, "a day still to come"),
], ids=["another-binary", "31-days", "no-span", "not-a-day", "no-reason", "a-field-more", "a-day-to-come"])
def test_an_acceptance_file_that_does_not_read_refuses_before_any_tool(staged, bad, says, capsys):
    st, pin = staged
    acc = _acceptance(st.parent / "acc.json", **bad)
    tools = Tools(_real())
    assert _prove(st, pin, tools, accepted=acc) == 1
    assert tools.calls == [] and not (st / ss.SCAN_NAME).exists()
    err = capsys.readouterr().err
    assert "acc.json" in err and says in err, err


def test_an_acceptance_dated_today_reads(tmp_path):
    path = _acceptance(tmp_path / "acc.json", on="2026-12-17", expires="2027-01-16")
    assert ss.acceptances(path, _sha(STRATUS), datetime(2026, 12, 17, tzinfo=timezone.utc))


def test_thirty_days_exactly_is_the_longest_acceptance(tmp_path):
    assert ss.MAX_ACCEPTANCE == timedelta(days=30)
    path = _acceptance(tmp_path / "acc.json", on="2026-12-17", expires="2027-01-16")
    assert list(ss.acceptances(path, _sha(STRATUS), NOW)) == [("GO-2026-7051", "golang.org/x/net", "v0.63.0")]
    assert ss.acceptances(tmp_path / "absent.json", _sha(STRATUS), NOW) == {}


def test_the_gate_refuses_once_an_acceptance_the_scan_relied_on_expires(staged, capsys):
    st, pin = staged
    acc = _acceptance(st.parent / "acc.json", on="2026-12-17", expires="2026-12-20")
    real = _real()
    real["matches"] = [m for m in real["matches"] if m["vulnerability"]["id"] != "GHSA-fpmh-frq8-7rj8"]
    assert _prove(st, pin, Tools(real), accepted=acc) == 0
    assert ss.gate(st, now=datetime(2026, 12, 19, 23, 59, 59, tzinfo=timezone.utc)) == 0
    capsys.readouterr()
    assert ss.gate(st, now=datetime(2026, 12, 20, tzinfo=timezone.utc)) == 1
    assert "acceptance that has expired (GO-2026-7051)" in capsys.readouterr().err


def test_the_gate_refuses_a_scan_that_does_not_name_the_binary_we_build(staged):
    st, pin = staged
    _accepted(st, pin)
    report = _scan(st)
    del report["files"]["stratus"]
    (st / ss.SCAN_NAME).write_text(json.dumps(report))
    (st / "stratus").unlink()
    assert ss.gate(st, now=NOW) == 1


def test_the_acceptances_of_17_12_are_the_two_of_the_binary_bound_to_the_pin():
    """The reviewed file: the two Highs of the measure of 17/12, nothing more (GO-2026-7052 came from
    go.mod alone, never from the binary), bound to the PIN's sha, running until 2027-01-16."""
    import stratus_build as sb
    taken = ss.acceptances(ss.ACCEPTED, sb.pinned_checksums()["stratus"], NOW)
    assert set(taken) == {("GO-2026-7051", "golang.org/x/net", "v0.63.0"),
                          ("GHSA-fpmh-frq8-7rj8", "github.com/klauspost/compress", "v1.19.2")}
    assert {(e["accepted_on"], e["expires"]) for e in taken.values()} == {("2026-12-17", "2027-01-16")}
