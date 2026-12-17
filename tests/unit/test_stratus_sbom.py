"""SBM1 (#1982): the control-plane injector's chain said (an SBOM) and judged (a dated scan) on the
operator's workstation, and the image that carries it refused without a fresh accepted scan
(scripts/stratus_sbom.py; Jonathan's decisions of 17/12: local only, only the binary we build
refuses). Hermetic: a fake staging and a fake PIN, the outputs of syft and grype written by the
test through the injected runner — no network, no real tool.
"""
import hashlib
import importlib.util
import io
import json
import re
import shutil
import subprocess
import sys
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


def _zip(members: dict) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name, data in members.items():
            z.writestr(name, data)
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
            "packages": [{"name": "stdlib", "SPDXID": "SPDXRef-Package-go-stdlib", "versionInfo": "go1.27.5"}],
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


def _prove(st, pin, tools, now=NOW):
    return ss.prove(st, syft=Path("/x/syft"), grype=Path("/x/grype"), runner=tools, pin=pin, now=now)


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
    assert report["verdict"] == "accepted" and report["ours_other_matches"] == 3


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
], ids=["not-json", "no-matches", "no-vulnerability", "no-location", "empty-location", "no-db-date"])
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
