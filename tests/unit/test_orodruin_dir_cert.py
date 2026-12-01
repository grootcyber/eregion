"""TEN2c (#857) — `make orodruin-dir-cert` et `orodruin-dir-cert-rm` : le PKCS#12 du run d'annuaire,
du poste vers Orodruin, par le SSH épinglé, joués contre un FAUX ssh (qui exécute la commande distante
dans un HOME « distant » jetable) et le vrai openssl.

Avant tout envoi, la cible refuse, sans jamais montrer le contenu : un fichier absent ou vide, un PEM,
un PKCS#12 illisible sans mot de passe, à MAC SHA-256 (le défaut d'OpenSSL 3, que le SDK Go ne lit pas)
ou sans clé privée ; sans adresse d'Orodruin, ou sans l'empreinte de sa clé d'hôte (orodruin-known),
rien ne part. L'envoi passe par l'entrée standard de ssh, jamais en argument ; il arrive à
ORO_STRATUS_DIR_CERT, mode 600, sans fichier temporaire laissé ; une taille relue qui diffère échoue.
Aucune connexion réelle, aucun appel au cloud ; HOME jetable.
"""

import os
import re
import shutil
import stat
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
_MAKEFILE = (ROOT / "Makefile").read_text(encoding="utf-8")
ORO_IP = "203.0.113.7"                      # TEST-NET-3 : jamais une vraie adresse
REMOTE_REL = Path(".eregion-dir/dir-client-cert.pfx")

pytestmark = pytest.mark.skipif(
    not all(shutil.which(t) for t in ("make", "openssl", "ssh-keygen")),
    reason="make, openssl and ssh-keygen needed")

# Le faux ssh : chaque appel, ses arguments séparés par NUL, une ligne par appel ; puis la commande
# distante (le dernier argument) jouée par sh dans le HOME « distant », l'entrée standard transmise.
# FAKE_SSH_EXIT : la connexion échoue ; FAKE_SSH_STDOUT : la sortie distante remplacée (une taille fausse).
_FAKE_SSH = r"""#!/bin/bash
{ for a in "$@"; do printf '%s\0' "$a"; done; printf '\n'; } >> "$FAKE_SSH_LOG"
[ -z "$FAKE_SSH_EXIT" ] || exit "$FAKE_SSH_EXIT"
cmd="${@: -1}"
if [ -n "$FAKE_SSH_STDOUT" ]; then
  HOME="$FAKE_REMOTE_HOME" sh -c "$cmd" > /dev/null || exit $?
  echo "$FAKE_SSH_STDOUT"
else
  HOME="$FAKE_REMOTE_HOME" exec sh -c "$cmd"
fi
"""


def _openssl(*args: str, cwd: Path) -> None:
    subprocess.run(["openssl", *args], cwd=cwd, check=True, capture_output=True)


@pytest.fixture(scope="module")
def bundles(tmp_path_factory) -> dict[str, Path]:
    """Une clé et un certificat d'essai (jamais un vrai), et leurs paquets : le bon (PKCS#12 sans mot de
    passe, -legacy : MAC sha1), à MAC SHA-256, à mot de passe, sans clé ; un PEM ; des octets quelconques."""
    d = tmp_path_factory.mktemp("bundles")
    _openssl("req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:prime256v1", "-nodes",
             "-keyout", "k.pem", "-out", "c.pem", "-days", "1", "-subj", "/CN=eregion-test-only", cwd=d)
    _openssl("pkcs12", "-export", "-legacy", "-inkey", "k.pem", "-in", "c.pem", "-out", "good.pfx",
             "-passout", "pass:", cwd=d)
    _openssl("pkcs12", "-export", "-inkey", "k.pem", "-in", "c.pem", "-out", "sha256.pfx", "-passout", "pass:",
             cwd=d)
    _openssl("pkcs12", "-export", "-legacy", "-inkey", "k.pem", "-in", "c.pem", "-out", "password.pfx",
             "-passout", "pass:example-only", cwd=d)
    _openssl("pkcs12", "-export", "-legacy", "-nokeys", "-in", "c.pem", "-out", "nokey.pfx", "-passout", "pass:",
             cwd=d)
    (d / "both.pem").write_bytes((d / "c.pem").read_bytes() + (d / "k.pem").read_bytes())
    (d / "junk.pfx").write_bytes(b"\x30\x82not-a-pkcs12-bundle-c2VjcmV0LW1hcmtlcg==" * 8)
    (d / "empty.pfx").write_bytes(b"")
    return {p.stem: p for p in d.iterdir()}


@pytest.fixture
def world(tmp_path):
    """Un poste (HOME jetable, faux ssh et faux terraform sur le PATH, la clé d'hôte d'Orodruin épinglée
    dans un known_hosts dédié) et un HOME « distant » ; `.run(target, *args, **env)` joue make."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    for name, text in (("ssh", _FAKE_SSH), ("terraform", "#!/bin/sh\nexit 0\n"),
                       ("ssh-keyscan", "#!/bin/sh\necho keyscan >> \"$FAKE_SSH_LOG.keyscan\"\nexit 1\n")):
        (bin_dir / name).write_text(text)
        (bin_dir / name).chmod(0o755)
    home, remote = tmp_path / "home", tmp_path / "remote"
    home.mkdir()
    remote.mkdir()
    key = tmp_path / "hostkey"
    subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", str(key)], check=True)
    pub = key.with_suffix(".pub").read_text().split()
    fp = subprocess.run(["ssh-keygen", "-lf", str(key.with_suffix(".pub"))], capture_output=True, text=True,
                        check=True).stdout.split()[1]
    known = home / ".eregion" / "orodruin_known_hosts"
    known.parent.mkdir()
    known.write_text(f"{ORO_IP} {pub[0]} {pub[1]}\n")
    log = tmp_path / "ssh.log"
    log.write_text("")
    base = {k: v for k, v in os.environ.items()
            if not k.startswith(("ORO_", "DIR_", "FAKE_", "HOST_SSH", "ARM_", "AZURE_"))
            and k not in ("MAKEFLAGS", "MAKELEVEL", "MFLAGS", "SSH_AUTH_SOCK")}
    base.update({"PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}", "HOME": str(home),
                 "FAKE_SSH_LOG": str(log), "FAKE_REMOTE_HOME": str(remote), "ORO_SSH_FINGERPRINT": fp,
                 "ORO_KNOWN_HOSTS": str(known)})

    class World:
        def __init__(self):
            self.home, self.remote, self.known, self.log = home, remote, known, log

        def run(self, target, *args, **env):
            e = {**base, **env}
            e = {k: v for k, v in e.items() if v is not None}
            res = subprocess.run(["make", "-s", "--no-print-directory", "-C", str(ROOT), target,
                                  f"ORO_IP={ORO_IP}", *args], env=e, capture_output=True, timeout=60)
            return res.returncode, (res.stdout + res.stderr).decode("utf-8", "replace")

        def calls(self) -> list[list[str]]:
            return [line.split("\0")[:-1] for line in self.log.read_text().splitlines() if line]

    return World()


def _no_content(out: str, bundle: Path) -> None:
    """Rien du fichier dans la sortie : ni ses lignes (un PEM), ni le base64 de ses octets."""
    import base64
    raw = bundle.read_bytes()
    for line in raw.decode("latin-1").splitlines():
        if len(line) >= 16:
            assert line not in out
    if raw:
        assert base64.b64encode(raw[:24]).decode() not in out


# ── Le succès : le fichier à sa place, mode 600, par le SSH épinglé, sur l'entrée standard ─────────


def test_the_bundle_lands_at_the_mounted_path_mode_600(world, bundles):
    code, out = world.run("orodruin-dir-cert", DIR_PFX=str(bundles["good"]))
    assert code == 0, out
    dest = world.remote / REMOTE_REL
    assert dest.read_bytes() == bundles["good"].read_bytes()
    assert stat.S_IMODE(dest.stat().st_mode) == 0o600
    assert [p.name for p in dest.parent.iterdir()] == ["dir-client-cert.pfx"]     # aucun temporaire laissé
    assert "mode 600" in out
    _no_content(out, bundles["good"])


def test_the_bundle_lives_outside_the_runs_every_container_mounts(world, bundles):
    """Relecture 5.5 de TEN2c, note 1 : ~/runs est monté en écriture dans les autres conteneurs
    d'Orodruin (ORO_MOUNT) ; la clé privée du tenant dédié vit hors de ~/runs, dans un dossier 700,
    et seul le détonateur la monte."""
    code, out = world.run("orodruin-dir-cert", DIR_PFX=str(bundles["good"]))
    assert code == 0, out
    dest = world.remote / REMOTE_REL
    assert "runs" not in REMOTE_REL.parts
    assert stat.S_IMODE(dest.parent.stat().st_mode) == 0o700
    mounts = [line for line in _MAKEFILE.splitlines() if "$(ORO_STRATUS_DIR_CERT):" in line]
    assert len(mounts) == 1 and mounts[0].startswith("ORO_RUN_DETONATOR_DIR =")


def test_a_linked_bundle_directory_refuses(world, bundles):
    """Le dossier du certificat, s'il est un lien, n'est pas suivi : rien n'est écrit ailleurs."""
    elsewhere = world.remote / "elsewhere"
    elsewhere.mkdir()
    (world.remote / REMOTE_REL.parent).symlink_to(elsewhere)
    code, out = world.run("orodruin-dir-cert", DIR_PFX=str(bundles["good"]))
    assert code != 0, out
    assert list(elsewhere.iterdir()) == []
    _no_content(out, bundles["good"])


def test_the_copy_goes_through_the_pinned_ssh_and_stdin(world, bundles):
    code, out = world.run("orodruin-dir-cert", DIR_PFX=str(bundles["good"]))
    assert code == 0, out
    (call,) = world.calls()
    for opt in ("StrictHostKeyChecking=yes", f"UserKnownHostsFile={world.known}", "HostKeyAlgorithms=ssh-ed25519"):
        i = call.index(opt)
        assert call[i - 1] == "-o", opt
    assert call[-2] == f"orodruin@{ORO_IP}"
    remote_cmd = call[-1]
    # Le chemin distant : ORO_STRATUS_DIR_CERT, celui que monte orodruin-stratus-dir.
    assert 'f="$HOME/.eregion-dir/dir-client-cert.pfx"' in remote_cmd
    assert "umask 077" in remote_cmd and 'mv -f "$t" "$f"' in remote_cmd and 'chmod 600 "$t"' in remote_cmd
    # Le contenu passe par l'entrée standard : ni le fichier local, ni son contenu dans les arguments.
    assert all(str(bundles["good"]) not in a for a in call)
    assert all(not a.startswith("scp") for a in call)


def test_the_default_source_is_the_out_of_repo_bundle(world, bundles):
    src = world.home / "eregion-secrets" / "dir-client-cert.pfx"
    src.parent.mkdir()
    shutil.copy(bundles["good"], src)
    code, out = world.run("orodruin-dir-cert")
    assert code == 0, out
    assert (world.remote / REMOTE_REL).read_bytes() == src.read_bytes()


def test_a_second_copy_replaces_the_first(world, bundles):
    dest = world.remote / REMOTE_REL
    dest.parent.mkdir(parents=True)
    dest.write_bytes(b"an older bundle")
    code, out = world.run("orodruin-dir-cert", DIR_PFX=str(bundles["good"]))
    assert code == 0, out
    assert dest.read_bytes() == bundles["good"].read_bytes()


# ── Les refus, avant tout envoi ───────────────────────────────────────────────────────────────────


@pytest.mark.parametrize("name,said", [
    ("absent", "missing or empty"),
    ("empty", "missing or empty"),
    ("both", "is a PEM file"),
    ("c", "is a PEM file"),
    ("junk", "not a PKCS#12 bundle readable without a password"),
    ("password", "not a PKCS#12 bundle readable without a password"),
    ("sha256", "its MAC is not sha1"),
    ("nokey", "no private key inside"),
])
def test_a_bad_bundle_refuses_before_any_send(world, bundles, name, said):
    path = bundles.get(name, world.home / "absent.pfx")
    code, out = world.run("orodruin-dir-cert", DIR_PFX=str(path))
    assert code != 0
    assert said in out and "Nothing is sent" in out
    assert world.calls() == []
    assert not (world.remote / "runs").exists()
    if path.exists():
        _no_content(out, path)


def test_no_orodruin_address_refuses(world, bundles):
    code, out = world.run("orodruin-dir-cert", "ORO_IP=", DIR_PFX=str(bundles["good"]))
    assert code != 0 and "No Orodruin address" in out
    assert world.calls() == []


def test_without_the_host_key_fingerprint_nothing_is_sent(world, bundles):
    code, out = world.run("orodruin-dir-cert", DIR_PFX=str(bundles["good"]), ORO_SSH_FINGERPRINT="")
    assert code != 0 and "ORO_SSH_FINGERPRINT" in out
    assert world.calls() == []


def test_a_host_key_of_another_fingerprint_refuses(world, bundles):
    other = "SHA256:" + "A" * 43
    code, out = world.run("orodruin-dir-cert", DIR_PFX=str(bundles["good"]), ORO_SSH_FINGERPRINT=other)
    assert code != 0
    assert world.calls() == []


# ── Après l'envoi : un échec dit ──────────────────────────────────────────────────────────────────


def test_a_remote_size_that_differs_fails(world, bundles):
    code, out = world.run("orodruin-dir-cert", DIR_PFX=str(bundles["good"]), FAKE_SSH_STDOUT="7")
    assert code != 0
    assert "not the same file" in out
    _no_content(out, bundles["good"])


def test_a_failed_connection_says_so(world, bundles):
    code, out = world.run("orodruin-dir-cert", DIR_PFX=str(bundles["good"]), FAKE_SSH_EXIT="255")
    assert code != 0 and "The copy to Orodruin failed" in out


# ── Le retrait, après le run ──────────────────────────────────────────────────────────────────────


def test_rm_removes_the_bundle_and_any_leftover(world):
    dest = world.remote / REMOTE_REL
    dest.parent.mkdir(parents=True)
    dest.write_bytes(b"x")
    (dest.parent / ".dir-client-cert.Ab12Cd").write_bytes(b"y")
    (dest.parent / "keep.log").write_text("the journal stays")
    code, out = world.run("orodruin-dir-cert-rm")
    assert code == 0, out
    assert sorted(p.name for p in dest.parent.iterdir()) == ["keep.log"]
    (call,) = world.calls()
    assert "StrictHostKeyChecking=yes" in call and f"UserKnownHostsFile={world.known}" in call


def test_rm_with_nothing_in_place_succeeds(world):
    code, out = world.run("orodruin-dir-cert-rm")
    assert code == 0, out


def test_rm_without_address_or_pinning_reaches_nothing(world):
    code, _ = world.run("orodruin-dir-cert-rm", "ORO_IP=")
    assert code != 0 and world.calls() == []
    code, _ = world.run("orodruin-dir-cert-rm", ORO_SSH_FINGERPRINT="")
    assert code != 0 and world.calls() == []


# ── Le Makefile : les deux cibles déclarées, dites, épinglées ─────────────────────────────────────


def test_the_targets_are_phony_pinned_and_in_the_help():
    phony = _MAKEFILE[_MAKEFILE.index(".PHONY"):_MAKEFILE.index("# ── Help")]
    assert re.search(r"\borodruin-dir-cert\b", phony) and "orodruin-dir-cert-rm" in phony
    assert "orodruin-dir-cert: orodruin-known\n" in _MAKEFILE
    assert "orodruin-dir-cert-rm: orodruin-known\n" in _MAKEFILE
    assert '@echo "  make orodruin-dir-cert [DIR_PFX=' in _MAKEFILE
    assert '@echo "  make orodruin-dir-cert-rm ' in _MAKEFILE
    # jamais un scp (il sauterait SSH_OPTS), jamais le contenu en argument
    recipe = _MAKEFILE[_MAKEFILE.index("orodruin-dir-cert: orodruin-known"):_MAKEFILE.index("orodruin-dir-cert-rm: orodruin-known")]
    assert "scp" not in recipe and "$(ORO_SSH) '" in recipe and "< \"$$pfx\")" in recipe
