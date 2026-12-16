"""R2BW (#608): `make stratus-build` (scripts/stratus_build.py) — build the control-plane injector
FROM the vendored submodule (the OFFICIAL DataDog/stratus-red-team at a pinned commit) with our
in-repo patches (none since SPN1, #2005), instead of downloading the official binary (that was
R2BS/R2BV). Hermetic: a fake submodule (a tiny git tree carrying the version sources), an injected
``build_binary``, a fake local ``go`` and an injected ``fetch`` — nothing reaches the network and
no real ``go build`` runs. Terraform + the
providers stay verified against a PIN fixture before they are laid out (verify + fail-closed, the
R2BS invariants, preserved by this lot).
"""
import difflib
import hashlib
import importlib.util
import io
import subprocess
import zipfile
from pathlib import Path

import pytest

_REPO = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location(
    "stratus_build", _REPO / "scripts" / "stratus_build.py")
stratus_build = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(stratus_build)
pinned_checksums = stratus_build.pinned_checksums
verify = stratus_build.verify
build = stratus_build.build
submodule_commit = stratus_build.submodule_commit
terraform_version = stratus_build.terraform_version
required_providers = stratus_build.required_providers
implicit_providers = stratus_build.implicit_providers


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _zip(members: dict) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name, data in members.items():
            z.writestr(name, data)
    return buf.getvalue()


_TERRAFORM_GO = 'package runner\n\nconst TerraformVersion = "1.3.10"\n'


def _main_tf(providers: dict[str, str]) -> str:
    """A technique's main.tf with the required_providers the build reads version pins from."""
    blocks = "\n".join(
        f'    {t} = {{\n      source  = "hashicorp/{t}"\n      version = "{v}"\n    }}'
        for t, v in providers.items())
    return "terraform {\n  required_providers {\n" + blocks + "\n  }\n}\n"


def _fake_submodule(tmp_path: Path, *, providers: dict[str, str] | None = None,
                    extra_tf: str | None = None, uses: tuple[str, ...] = ("random",)) -> Path:
    """A tiny git repo mirroring the submodule layout: the Terraform version const and one azure
    technique's main.tf. ``extra_tf`` adds a second technique (to exercise divergent pins). ``uses``
    adds a ``resource "<provider>_x"`` for each — a provider the technique USES but does not declare
    (``random`` by default, like the real bastion's ``random_password``)."""
    providers = providers or {"azurerm": "4.81.0", "azuread": "2.53.1"}
    sub = tmp_path / "stratus-red-team"
    runner = sub / "v2" / "pkg" / "stratus" / "runner"
    runner.mkdir(parents=True)
    (runner / "terraform.go").write_text(_TERRAFORM_GO, encoding="utf-8")
    tech = sub / "v2" / "internal" / "attacktechniques" / "azure" / "persistence" / "fic"
    tech.mkdir(parents=True)
    uses_tf = "".join(f'\nresource "{p}_x" "x" {{}}\n' for p in uses)
    (tech / "main.tf").write_text(_main_tf(providers) + uses_tf, encoding="utf-8")
    if extra_tf is not None:
        tech2 = sub / "v2" / "internal" / "attacktechniques" / "azure" / "execution" / "run"
        tech2.mkdir(parents=True)
        (tech2 / "main.tf").write_text(extra_tf, encoding="utf-8")
    subprocess.run(["git", "init", "-q", str(sub)], check=True)
    subprocess.run(["git", "-C", str(sub), "add", "-A"], check=True)
    subprocess.run(["git", "-C", str(sub), "-c", "user.email=t@e", "-c", "user.name=t",
                    "commit", "-q", "-m", "fake"], check=True)
    return sub


def _world(tmp_path):
    """A fake build world: a submodule, the two HashiCorp downloads, an injected ``build_binary``
    that stages a fake binary, and a PIN recording every sha256. Returns
    ``(submodule, pin, fetch, build_binary, want)``."""
    submodule = _fake_submodule(tmp_path)
    binary = b"fake-built-injector\n"
    tf = b"fake-terraform-1.3.10\n"
    tf_zip = _zip({"terraform": tf})
    azurerm = b"fake-azurerm-4.81.0\n"
    azuread = b"fake-azuread-2.53.1\n"
    random = b"fake-random-3.6.3\n"   # an implicit provider (used, not declared — R2BY)
    served = {
        "terraform_1.3.10_linux_amd64.zip": tf_zip,
        "terraform-provider-azurerm_4.81.0_linux_amd64.zip": azurerm,
        "terraform-provider-azuread_2.53.1_linux_amd64.zip": azuread,
        "terraform-provider-random_3.6.3_linux_amd64.zip": random,
    }
    recorded = dict(served)
    recorded["stratus"] = binary   # the built binary's sha is pinned (the reproducibility guard)
    pin = tmp_path / "PIN"
    pin.write_text("".join(f"#   {_sha(d)}  {n}\n" for n, d in recorded.items()), encoding="utf-8")

    def fetch(url: str) -> bytes:
        for name, data in served.items():
            if url.endswith(name):
                return data
        raise AssertionError(f"unexpected url {url}")

    def build_binary(dest: Path) -> str:
        dest.mkdir(parents=True, exist_ok=True)
        (dest / "stratus").write_bytes(binary)
        return _sha(binary)

    return submodule, pin, fetch, build_binary, {"binary": binary, "tf": tf}


def test_pinned_checksums_reads_the_pin_lines(tmp_path):
    pin = tmp_path / "PIN"
    pin.write_text("# a comment\n#   " + "a" * 64 + "  file.zip\nnot a checksum line\n",
                   encoding="utf-8")
    assert pinned_checksums(pin) == {"file.zip": "a" * 64}


def test_verify_refuses_a_mismatch():
    verify(b"x", _sha(b"x"), "ok")   # a match raises nothing
    with pytest.raises(SystemExit):
        verify(b"x", _sha(b"y"), "bad")


def test_terraform_version_read_from_submodule(tmp_path):
    submodule = _fake_submodule(tmp_path)
    assert terraform_version(submodule) == "1.3.10"


def test_required_providers_read_from_submodule(tmp_path):
    submodule = _fake_submodule(tmp_path)
    assert required_providers(submodule) == {"azurerm": "4.81.0", "azuread": "2.53.1"}


def test_required_providers_refuses_divergent_pins(tmp_path):
    submodule = _fake_submodule(
        tmp_path, extra_tf=_main_tf({"azurerm": "4.80.0"}))   # a second azurerm version
    with pytest.raises(SystemExit, match="pin one"):
        required_providers(submodule)


def test_implicit_providers_finds_a_used_undeclared_one(tmp_path):
    # the technique uses random_x but declares only azurerm/azuread — random must be mirrored (R2BY)
    submodule = _fake_submodule(tmp_path)
    assert implicit_providers(submodule) == {"random": "3.6.3"}


def test_implicit_providers_excludes_the_declared_ones(tmp_path):
    # a resource of a declared provider (azurerm_*) is not an implicit provider
    submodule = _fake_submodule(tmp_path, uses=("azurerm", "random"))
    assert implicit_providers(submodule) == {"random": "3.6.3"}


def test_implicit_providers_refuses_an_unpinned_one(tmp_path):
    # a used, undeclared provider with no pin in IMPLICIT_VERSIONS fails closed
    submodule = _fake_submodule(tmp_path, uses=("tls",))
    with pytest.raises(SystemExit, match="no pin in IMPLICIT_VERSIONS"):
        implicit_providers(submodule)


def test_submodule_commit_reads_head(tmp_path):
    submodule = _fake_submodule(tmp_path)
    assert len(submodule_commit(submodule)) == 40


def test_docker_build_argv_is_reproducible_and_pinned(tmp_path):
    """R2BX: the default build runs in the pinned golang container (no local Go). The command must
    stay reproducible and pin the toolchain by digest."""
    argv = stratus_build._docker_build_argv(tmp_path / "src")
    assert argv[0] == "docker"
    assert stratus_build.GO_IMAGE in argv
    assert "@sha256:" in stratus_build.GO_IMAGE            # toolchain pinned by digest (M5691)
    assert "-trimpath" in argv                             # reproducible build (M5692)
    assert "CGO_ENABLED=0" in argv                         # static, cross-user reproducible
    assert "--user" in argv                                # built as the operator (temp stays user-owned)


def test_build_lays_out_the_verified_tree(tmp_path):
    submodule, pin, fetch, build_binary, want = _world(tmp_path)
    dest = tmp_path / "staged"
    build(dest, fetch=fetch, build_binary=build_binary, pin=pin, submodule=submodule)
    assert (dest / "stratus").read_bytes() == want["binary"]
    assert (dest / "home" / "terraform").read_bytes() == want["tf"]
    assert (dest / "home" / "terraform.sha256").read_text().split()[0] == _sha(want["tf"])
    mirror = dest / "plugin-cache" / "registry.terraform.io" / "hashicorp"
    assert (mirror / "azurerm" / "terraform-provider-azurerm_4.81.0_linux_amd64.zip").exists()
    assert (mirror / "azuread" / "terraform-provider-azuread_2.53.1_linux_amd64.zip").exists()
    # the implicit provider (used by the technique, not declared) is mirrored too (R2BY)
    assert (mirror / "random" / "terraform-provider-random_3.6.3_linux_amd64.zip").exists()
    assert "/opt/stratus/plugin-cache" in (dest / "terraformrc").read_text()


def test_build_refuses_a_non_reproducible_binary(tmp_path):
    submodule, pin, fetch, _, _ = _world(tmp_path)

    def wrong(dest: Path) -> str:
        dest.mkdir(parents=True, exist_ok=True)
        (dest / "stratus").write_bytes(b"not the pinned bytes")
        return _sha(b"not the pinned bytes")

    with pytest.raises(SystemExit, match="does not match the pinned"):
        build(tmp_path / "staged", fetch=fetch, build_binary=wrong, pin=pin, submodule=submodule)


def test_build_refuses_a_tampered_download(tmp_path):
    submodule, pin, fetch, build_binary, _ = _world(tmp_path)

    def tampered(url: str) -> bytes:
        data = fetch(url)
        return data + b"tampered" if url.endswith("azurerm_4.81.0_linux_amd64.zip") else data

    with pytest.raises(SystemExit, match="does not match"):
        build(tmp_path / "staged", fetch=tampered, build_binary=build_binary, pin=pin,
              submodule=submodule)


def test_build_refuses_when_the_pin_has_no_checksum(tmp_path):
    submodule, _, fetch, build_binary, _ = _world(tmp_path)
    pin = tmp_path / "empty-PIN"
    pin.write_text("# nothing pinned here\n", encoding="utf-8")
    with pytest.raises(SystemExit, match="no sha256"):
        build(tmp_path / "staged", fetch=fetch, build_binary=build_binary, pin=pin,
              submodule=submodule)


# ── SPN1 (#2005): v2.39.0, no patch, go1.27.5 ─────────────────────────────────────────

def test_go_image_matches_the_required_version():
    """GO_VERSION (what the build requires, of the image as of a local EREGION_GO) and GO_IMAGE stay
    in agreement, and the PIN's header says the same toolchain (M7578)."""
    tag, digest = stratus_build.GO_IMAGE.split("@sha256:")
    assert tag == "golang:" + stratus_build.GO_VERSION.removeprefix("go")
    assert len(digest) == 64
    header = stratus_build.PIN.read_text(encoding="utf-8")
    assert f"Go      : {stratus_build.GO_VERSION} " in header
    assert f"{tag}@sha256:{digest[:8]}" in header


def _fake_go(tmp_path: Path, version: str) -> Path:
    """A local `go` that says ``version`` and, on `build -o <out>`, writes the (patched) technique
    main.tf it finds in the source as the « binary » — so its sha says what was built."""
    go = tmp_path / "bin" / "go"
    go.parent.mkdir(parents=True)
    go.write_text(
        "#!/bin/sh\n"
        f'if [ "$1" = version ]; then echo "go version {version} linux/amd64"; exit 0; fi\n'
        'while [ $# -gt 0 ]; do if [ "$1" = -o ]; then out="$2"; fi; shift; done\n'
        'cat internal/attacktechniques/azure/persistence/fic/main.tf > "$out"\n',
        encoding="utf-8")
    go.chmod(0o755)
    return go


_TECH = "v2/internal/attacktechniques/azure/persistence/fic/main.tf"


def _patch(before: str, old: str, new: str) -> str:
    """A unified diff of the technique's main.tf, ``old`` → ``new`` (``before`` its text so far)."""
    assert old in before
    return "".join(difflib.unified_diff(
        before.splitlines(keepends=True), before.replace(old, new).splitlines(keepends=True),
        fromfile=f"a/{_TECH}", tofile=f"b/{_TECH}"))


def _two_patches(tmp_path: Path, submodule: Path) -> tuple[Path, str]:
    """A patches directory holding two patches, the second applying only over the first, plus a
    README that is not a patch. Returns ``(directory, the technique's text once both applied)``."""
    patches = tmp_path / "patches"
    patches.mkdir()
    text = (submodule / _TECH).read_text(encoding="utf-8")
    first = text.replace('"4.81.0"', '"4.81.1"')
    (patches / "01-first.patch").write_text(
        _patch(text, '"4.81.0"', '"4.81.1"'), encoding="utf-8")
    (patches / "02-second.patch").write_text(
        _patch(first, '"4.81.1"', '"4.81.2"'), encoding="utf-8")
    (patches / "README.md").write_text("not a patch\n", encoding="utf-8")
    return patches, first.replace('"4.81.1"', '"4.81.2"')


def test_prepare_source_applies_every_patch_of_the_directory(tmp_path):
    """Every *.patch of the directory, in name order, applied to the COPY; the submodule stays the
    official source, untouched (M7581)."""
    submodule = _fake_submodule(tmp_path)
    official = (submodule / _TECH).read_text(encoding="utf-8")
    patches, want = _two_patches(tmp_path, submodule)
    src = tmp_path / "src"
    applied = stratus_build.prepare_source(src, submodule, patches)
    assert applied == ["01-first.patch", "02-second.patch"]
    assert (src / _TECH).read_text(encoding="utf-8") == want
    assert (submodule / _TECH).read_text(encoding="utf-8") == official
    assert not (src / ".git").exists()


def test_prepare_source_accepts_zero_patches(tmp_path):
    """No patch (SPN1: upstream took ours): the copy is the official source, as is."""
    submodule = _fake_submodule(tmp_path)
    for patches in (tmp_path / "absent", tmp_path / "empty"):
        if patches.name == "empty":
            patches.mkdir()
        src = tmp_path / f"src-{patches.name}"
        assert stratus_build.prepare_source(src, submodule, patches) == []
        assert (src / _TECH).read_bytes() == (submodule / _TECH).read_bytes()


def test_prepare_source_refuses_a_patch_that_does_not_apply(tmp_path):
    submodule = _fake_submodule(tmp_path)
    patches, _ = _two_patches(tmp_path, submodule)
    (patches / "01-first.patch").unlink()   # the second no longer applies on its own
    with pytest.raises(subprocess.CalledProcessError):
        stratus_build.prepare_source(tmp_path / "src", submodule, patches)


def test_repo_builds_the_official_commit_with_no_patch():
    """SPN1: the pinned tag carries our former patch upstream; the repo's directory holds none, as
    the PIN says. A patch added there changes the sha: record it, and name it in the PIN."""
    assert stratus_build.patch_files() == []
    assert "patchs  : AUCUN" in stratus_build.PIN.read_text(encoding="utf-8")


def test_check_local_go_refuses_another_version(tmp_path):
    """EREGION_GO must be GO_VERSION: another Go builds another sha (M7579)."""
    stratus_build.check_local_go(str(_fake_go(tmp_path / "ok", stratus_build.GO_VERSION)))
    with pytest.raises(SystemExit, match="refused"):
        stratus_build.check_local_go(str(_fake_go(tmp_path / "old", "go1.26.11")))


def test_default_build_with_a_local_go_applies_the_patches(tmp_path):
    submodule = _fake_submodule(tmp_path)
    patches, want = _two_patches(tmp_path, submodule)
    go = _fake_go(tmp_path, stratus_build.GO_VERSION)
    sha = stratus_build._default_build(tmp_path / "staged", submodule, patches, go=str(go))
    assert sha == _sha(want.encode())
    assert (tmp_path / "staged" / "stratus").read_text(encoding="utf-8") == want


def test_default_build_refuses_a_local_go_of_another_version(tmp_path):
    """The check runs before anything is built (M7580)."""
    submodule = _fake_submodule(tmp_path)
    go = _fake_go(tmp_path, "go1.26.11")
    with pytest.raises(SystemExit, match="needs go1"):
        stratus_build._default_build(tmp_path / "staged", submodule, tmp_path / "none", go=str(go))
    assert not (tmp_path / "staged" / "stratus").exists()
