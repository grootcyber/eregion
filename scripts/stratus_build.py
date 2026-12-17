#!/usr/bin/env python3
"""R2BW (#608): build the control-plane injector FROM the vendored submodule (the OFFICIAL
DataDog/stratus-red-team at a pinned commit) with our reviewed in-repo patches applied, instead of
downloading the official binary (that was R2BS/R2BV, scripts/stratus_stage.py — replaced).

Runs on the operator's workstation WITH network (go mod + HashiCorp) — the only step that needs it.
Provenance of the binary: the pinned submodule commit + every reviewed patch of
annatar/stratus/patches/ (SPN1, #2005: none since v2.39.0, which carries our former bastion SKU
patch upstream, DataDog/stratus-red-team#1044; zero patches is a valid build) + a reproducible build
(Go pinned, -trimpath, CGO off) -> the sha256 recorded in PIN and verified here; re-checked before
EVERY phase by the adapter (annatar/engines/stratus.py, SEC5, unchanged). Anyone can verify by
rebuilding the pinned commit + the patches -> same sha. Terraform + the azurerm/azuread providers
stay OFFICIAL HashiCorp downloads, verified against PIN, their versions READ from the submodule
source (single source of truth).

Nothing is committed: the staged result (annatar/stratus/staged/) is gitignored; the image built
on this workstation copies it (make orodruin-push-dev — the published image never carries it: the
CI stages nothing), once scripts/stratus_sbom.py has written its SBOM and an accepted scan (SBM1). The submodule is a BUILD INPUT only, excluded from the image (.dockerignore).
The subprocess runner and the downloader are injected, so the tests drive a fake submodule + fake
downloads with no network and no real `go build`."""
from __future__ import annotations

import hashlib
import io
import os
import re
import shutil
import subprocess
import tempfile
import zipfile
from pathlib import Path
from urllib.request import urlopen

REPO = Path(__file__).resolve().parent.parent
SUBMODULE = REPO / "annatar" / "stratus" / "stratus-red-team"
# Les patchs relus appliqués à une COPIE de la source, tous, par ordre de nom ; aucun est un build
# valide (SPN1 : depuis v2.39.0, l'amont porte notre ancien patch de SKU, le répertoire est vide).
PATCHES = REPO / "annatar" / "stratus" / "patches"
PIN = REPO / "annatar" / "stratus" / "PIN"
STAGED = REPO / "annatar" / "stratus" / "staged"
GO = os.environ.get("EREGION_GO")   # défini → ce binaire go LOCAL (doit être GO_VERSION) ; sinon le conteneur épinglé
# La toolchain de build reproductible (SPN1 : v2.39.0 exige `go 1.27.0` dans v2/go.mod). GO_VERSION est
# ce que le build exige, de l'image comme d'un EREGION_GO local ; GO_IMAGE en est l'image, épinglée PAR
# DIGEST (`go version` y dit go1.27.5). Pas besoin de Go local ; `make stratus-build` tourne dans ce
# conteneur. Les deux restent d'accord (test_go_image_matches_the_required_version).
GO_VERSION = "go1.27.5"
GO_IMAGE = "golang:1.27.5@sha256:69a66737734b5ce5a8fd0d5f4a6f2cfa052d4c5771d9617947b0603680551deb"

_PIN_LINE = re.compile(r"^#\s+([0-9a-f]{64})\s+(\S+)\s*$")
_TF_VER = re.compile(r'TerraformVersion\s*=\s*"([^"]+)"')
_PROVIDER = re.compile(
    r'(\w+)\s*=\s*\{\s*source\s*=\s*"hashicorp/\w+"\s*version\s*=\s*"([^"]+)"', re.S)


def pinned_checksums(pin: Path = PIN) -> dict[str, str]:
    """``{filename: sha256}`` from the PIN's checksum lines (``#  <sha256>  <name>``)."""
    out: dict[str, str] = {}
    for line in pin.read_text(encoding="utf-8").splitlines():
        m = _PIN_LINE.match(line)
        if m:
            out[m.group(2)] = m.group(1)
    return out


def verify(data: bytes, want: str, label: str) -> None:
    """Fail closed: refuse unless the bytes hash to the pinned sha256."""
    got = hashlib.sha256(data).hexdigest()
    if got != want:
        raise SystemExit(f"{label}: sha256 {got} does not match the pinned {want} — refused")


def submodule_commit(submodule: Path = SUBMODULE) -> str:
    return subprocess.run(
        ["git", "-C", str(submodule), "rev-parse", "HEAD"],
        capture_output=True, text=True, check=True).stdout.strip()


def terraform_version(submodule: Path = SUBMODULE) -> str:
    """The Go const TerraformVersion, read from the submodule (single source of truth)."""
    src = (submodule / "v2" / "pkg" / "stratus" / "runner" / "terraform.go").read_text(encoding="utf-8")
    m = _TF_VER.search(src)
    if not m:
        raise SystemExit("TerraformVersion not found in the submodule — refused")
    return m.group(1)


def required_providers(submodule: Path = SUBMODULE) -> dict[str, str]:
    """``hashicorp/<type> @ <version>`` pinned by the azure techniques' required_providers."""
    out: dict[str, str] = {}
    base = submodule / "v2" / "internal" / "attacktechniques" / "azure"
    for tf in sorted(base.glob("**/main.tf")):
        for ptype, pver in _PROVIDER.findall(tf.read_text(encoding="utf-8")):
            prev = out.get(ptype)
            if prev is not None and prev != pver:
                raise SystemExit(
                    f"provider hashicorp/{ptype}: two versions in the techniques "
                    f"({prev} and {pver}) — pin one; refused")
            out[ptype] = pver
    return out


# R2BY (#608): providers a technique USES (a ``resource``/``data`` of that type) but does NOT
# declare in ``required_providers`` — Terraform auto-resolves them from the registry, which an
# OFFLINE mirror must still carry, or the warmup fails (`provider … was not found`, measured at the
# bench). The techniques pin no version for these, so they are pinned here. Fail closed: a used-but-
# unpinned provider refuses the build (add it here). At v2.39.0 the only one is ``random``.
IMPLICIT_VERSIONS = {"random": "3.6.3"}
_RESOURCE = re.compile(r'(?:resource|data)\s+"([a-z][a-z0-9]*)_\w+"')


def implicit_providers(submodule: Path = SUBMODULE,
                       declared: set[str] | None = None) -> dict[str, str]:
    """``hashicorp/<type> @ <pinned version>`` for providers the azure techniques use via a
    ``resource``/``data`` of that type without declaring them (so an offline mirror still carries
    them). ``declared`` (the ``required_providers`` set) is excluded; a used provider with no pin in
    ``IMPLICIT_VERSIONS`` refuses the build."""
    if declared is None:
        declared = set(required_providers(submodule))
    base = submodule / "v2" / "internal" / "attacktechniques" / "azure"
    used: set[str] = set()
    for tf in sorted(base.glob("**/main.tf")):
        used |= set(_RESOURCE.findall(tf.read_text(encoding="utf-8")))
    out: dict[str, str] = {}
    for ptype in sorted(used - declared):
        if ptype not in IMPLICIT_VERSIONS:
            raise SystemExit(
                f"the techniques use provider hashicorp/{ptype} without declaring it, and it has "
                f"no pin in IMPLICIT_VERSIONS — add its version; refused")
        out[ptype] = IMPLICIT_VERSIONS[ptype]
    return out


def _docker_build_argv(src: Path) -> list[str]:
    """The reproducible container build command: GO_VERSION pinned by digest (GO_IMAGE), run AS the
    operator (``--user`` so the temp source stays user-owned and cleans up), CGO off + ``-trimpath``
    (user/path independent) → the pinned sha. GOCACHE/GOPATH/HOME land inside the mount, writable."""
    uid, gid = os.getuid(), os.getgid()
    return [
        "docker", "run", "--rm",
        "-v", f"{src}:/src", "-w", "/src/v2",
        "-e", "CGO_ENABLED=0", "-e", "HOME=/src",
        "-e", "GOCACHE=/src/.gocache", "-e", "GOPATH=/src/.gopath",
        "--user", f"{uid}:{gid}", GO_IMAGE,
        "go", "build", "-trimpath", "-ldflags=-w -s", "-o", "/src/stratus", "./cmd/stratus",
    ]


def patch_files(patches: Path = PATCHES) -> list[Path]:
    """Every reviewed patch of the directory (``*.patch``), in name order. None is a valid answer
    (SPN1): the build is then the official commit, as is."""
    return sorted(patches.glob("*.patch")) if patches.is_dir() else []


def prepare_source(src: Path, submodule: Path = SUBMODULE, patches: Path = PATCHES) -> list[str]:
    """Copy the submodule source (sans its gitlink) to ``src`` and apply EVERY patch of ``patches``
    to the copy, in name order; a patch that does not apply refuses the build. The submodule stays
    pristine (= the official source). Returns the names of the patches applied."""
    shutil.copytree(submodule, src, ignore=shutil.ignore_patterns(".git"))
    applied: list[str] = []
    for patch in patch_files(patches):
        subprocess.run(["git", "apply", str(patch)], cwd=str(src), check=True)
        applied.append(patch.name)
    return applied


def check_local_go(go: str) -> None:
    """Fail closed: a local go (``EREGION_GO``) that is not GO_VERSION would build another sha."""
    out = subprocess.run([go, "version"], capture_output=True, text=True, check=True).stdout.split()
    got = out[2] if len(out) > 2 else "?"
    if got != GO_VERSION:
        raise SystemExit(
            f"EREGION_GO={go} is {got}; the reproducible build needs {GO_VERSION} — refused")


def _default_build(dest: Path, submodule: Path = SUBMODULE, patches: Path = PATCHES,
                   go: str | None = GO) -> str:
    """Copy the submodule source, apply our reviewed patches (none since SPN1), build reproducibly,
    stage the binary, return its sha256. The build runs in the pinned ``golang`` container by default
    (no local Go needed) ; ``EREGION_GO`` forces a local go binary instead, refused unless it is
    GO_VERSION (another Go builds another sha)."""
    dest.mkdir(parents=True, exist_ok=True)
    binary = dest / "stratus"
    if go:
        check_local_go(go)
    with tempfile.TemporaryDirectory(prefix="stratus-src-") as tmp:
        src = Path(tmp) / "stratus-red-team"
        applied = prepare_source(src, submodule, patches)
        print(f"patches applied: {', '.join(applied) if applied else 'none (the official commit as is)'}")
        if go:
            subprocess.run(
                [go, "build", "-trimpath", "-ldflags=-w -s", "-o", str(binary), "./cmd/stratus"],
                cwd=str(src / "v2"), check=True, env={**os.environ, "CGO_ENABLED": "0"})
        else:
            subprocess.run(_docker_build_argv(src), check=True)
            shutil.copy2(src / "stratus", binary)
    binary.chmod(0o755)
    return hashlib.sha256(binary.read_bytes()).hexdigest()


def _default_fetch(url: str) -> bytes:
    if not url.startswith("https://"):
        raise SystemExit(f"refusing a non-https download: {url}")
    with urlopen(url, timeout=180) as r:   # noqa: S310 — https-only, checked above
        return r.read()


def build(dest: Path = STAGED, *, fetch=_default_fetch, build_binary=_default_build,
          pin: Path = PIN, submodule: Path = SUBMODULE) -> None:
    """Build the pinned binary (plus our patches, if any), stage it + the official Terraform/providers (versions read
    from the submodule). ``fetch``/``build_binary`` are injected in the tests; nothing else reaches
    the network and no real ``go build`` runs there."""
    sums = pinned_checksums(pin)
    commit = submodule_commit(submodule)

    def need(name: str) -> str:
        if name not in sums:
            raise SystemExit(f"{name}: no sha256 recorded in {pin} — cannot verify, refused")
        return sums[name]

    # 1. The binary: BUILT from the submodule + our patches; its sha verified against PIN (repro guard).
    sha = build_binary(dest)
    want = sums.get("stratus")
    if want and sha != want:
        raise SystemExit(
            f"the built binary sha256 {sha} does not match the pinned {want} — a non-reproducible "
            f"build or a changed submodule/patches (submodule @ {commit}); refused")
    if not want:
        print(f"PIN has no 'stratus' sha yet — record it: {sha}  stratus  (submodule @ {commit})")

    home = dest / "home"
    home.mkdir(parents=True, exist_ok=True)
    mirror = dest / "plugin-cache"
    mirror.mkdir(parents=True, exist_ok=True)

    # 2. Terraform (version from the submodule), official HashiCorp, verified against PIN.
    tf_ver = terraform_version(submodule)
    tf_name = f"terraform_{tf_ver}_linux_amd64.zip"
    tf_zip = fetch(f"https://releases.hashicorp.com/terraform/{tf_ver}/{tf_name}")
    verify(tf_zip, need(tf_name), tf_name)
    with zipfile.ZipFile(io.BytesIO(tf_zip)) as z:
        tf = z.read("terraform")
    (home / "terraform").write_bytes(tf)
    (home / "terraform").chmod(0o755)
    (home / "terraform.sha256").write_text(
        hashlib.sha256(tf).hexdigest() + "  terraform\n", encoding="utf-8")

    # 3. The providers, official HashiCorp, verified against PIN: those the techniques DECLARE
    #    (versions read from the submodule) and those they only USE (implicit, pinned here — R2BY,
    #    else the offline warmup fails with `provider … was not found`).
    declared = required_providers(submodule)
    providers = {**declared, **implicit_providers(submodule, set(declared))}
    for ptype, pver in providers.items():
        name = f"terraform-provider-{ptype}_{pver}_linux_amd64.zip"
        plugin = fetch(f"https://releases.hashicorp.com/terraform-provider-{ptype}/{pver}/{name}")
        verify(plugin, need(name), name)
        pdir = mirror / "registry.terraform.io" / "hashicorp" / ptype
        pdir.mkdir(parents=True, exist_ok=True)
        (pdir / name).write_bytes(plugin)

    # 4. The Terraform CLI config: install providers from the mirror, never the registry.
    (dest / "terraformrc").write_text(
        'provider_installation {\n'
        '  filesystem_mirror {\n'
        '    path = "/opt/stratus/plugin-cache"\n'
        '  }\n'
        '  direct {\n'
        '    exclude = ["*/*"]\n'
        '  }\n'
        '}\n', encoding="utf-8")


if __name__ == "__main__":
    build()
    print(f"staged into {STAGED} — next its SBOM and scan (scripts/stratus_sbom.py prove), then "
          "make orodruin-push-dev builds the image that carries it")
