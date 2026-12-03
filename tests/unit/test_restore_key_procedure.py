"""CERT3 (#1557), after the cross review: the restore executor's key, drawn on the host by the block of
infra/glorfindel-host/README.md (« L'application de l'exécuteur de restore », step 3), is private by
construction — or the block fails before a key is written.

The block is read from the README itself, never copied here, and played by bash in a throwaway HOME, from
a working directory of its own, under a umask of 022 (the usual one), with a fake `openssl` first in the
PATH: no cryptography, no network. M9446 (the block no longer stops at the first failure), M9447 (the
rename into a directory of the same name), M9448 (the final check that no longer fails); after the third
cross review, M9454 (`mv` that may be an alias or a function), M9455 (a new name left behind, unnoticed),
M9456 (the certificate written in place), M9457 (the former PEM replaced before the new one is checked):
scripts/mutants/CERT3.py."""
import shutil
import os
import re
import stat
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="the block is written for the host's GNU tools")

README = Path(__file__).resolve().parents[2] / "infra" / "glorfindel-host" / "README.md"

OPENSSL = """#!/bin/sh
echo called >> "$(dirname "$0")/openssl.log"
while [ $# -gt 0 ]; do
  case "$1" in
    -keyout) printf 'KEY\\n' > "$2"; shift;;
    -out) printf 'CERT\\n' > "$2"; shift;;
  esac
  shift
done
exit {code}
"""


def block() -> str:
    """The README's block that draws the restore executor's key: the one `sh` fence that writes
    restore.pem.new."""
    fences = re.findall(r"^( *)```sh\n(.*?)^\1```", README.read_text(encoding="utf-8"), re.M | re.S)
    found = [textwrap.dedent(body) for _, body in fences if "restore.pem.new" in body]
    assert len(found) == 1, f"{len(found)} blocks drawing the restore key in {README}"
    return found[0]


LOST_MV = """#!/bin/bash
# a rename that loses its source and keeps the former name: says nothing, exits 0
rm -f -- "${@: -2:1}"
"""

# a chmod that leaves the new PEM readable, as a default ACL of the directory would (no setfacl needed)
ACL_CHMOD = """#!/bin/sh
for a; do last=$a; done
if [ "$last" = restore.pem.new ]; then exec /bin/chmod 644 -- "$last"; fi
exec /bin/chmod "$@"
"""


def play(tmp_path, *, openssl_code=0, silent_mv=False, lost_mv=False, acl_chmod=False, prelude="",
         shell="bash"):
    home, cwd, tools = tmp_path / "home", tmp_path / "cwd", tmp_path / "bin"
    for d in (home, cwd, tools):
        d.mkdir(exist_ok=True)
    (tools / "openssl").write_text(OPENSSL.replace("{code}", str(openssl_code)))
    (tools / "openssl").chmod(0o755)
    if silent_mv:                                   # a rename that does not happen, and says nothing
        (tools / "mv").write_text("#!/bin/sh\nexit 0\n")
        (tools / "mv").chmod(0o755)
    for name, script, on in (("mv", LOST_MV, lost_mv), ("chmod", ACL_CHMOD, acl_chmod)):
        if on:
            (tools / name).write_text(script)
            (tools / name).chmod(0o755)
    # the block read as a paste is, after the shell's own aliases and functions: `eval`, since `zsh -c` parses its
    # whole string before an alias it defines applies
    env = {"HOME": str(home), "PATH": f"{tools}:/usr/bin:/bin", "LC_ALL": "C", "PASTED": block()}
    done = subprocess.run([shell, "-c", "umask 022\n" + prelude + 'eval "$PASTED"\n'], cwd=cwd, env=env,
                          capture_output=True, text=True, timeout=30)
    return done, home / ".eregion" / "restore-executor", cwd, tools


def mode(path: Path) -> int:
    return stat.S_IMODE(path.lstat().st_mode)


def keys_under(*roots: Path) -> list[Path]:
    return [p for r in roots for p in r.rglob("*") if p.name in {"key.pem", "restore.pem", "restore.pem.new"}]


def former(home_dir: Path, pem_mode=0o644) -> Path:
    """A former key in place, as a replacement finds it: its directory in 0755, its PEM in 0644."""
    home_dir.mkdir(parents=True)
    home_dir.chmod(0o755)
    old = home_dir / "restore.pem"
    old.write_text("OLD\n")
    old.chmod(pem_mode)
    return old


def test_the_block_replaces_a_former_key_private_by_construction(tmp_path):
    old = former(tmp_path / "home" / ".eregion" / "restore-executor")
    done, d, cwd, _ = play(tmp_path)
    assert done.returncode == 0, done.stderr
    pem = d / "restore.pem"
    assert mode(d) == 0o700 and stat.S_ISREG(pem.lstat().st_mode) and mode(pem) == 0o600
    assert pem.lstat().st_uid == os.getuid() and pem.read_text() == "KEY\nCERT\n" and old.exists()
    assert not (d / "key.pem").exists() and not (d / "restore.pem.new").exists()
    assert (d / "cert.pem").read_text() == "CERT\n" and not (d / "cert.pem.new").exists()
    assert keys_under(cwd) == []


def test_a_file_in_place_of_the_directory_stops_the_block_before_any_key_is_written(tmp_path):
    """M9446: without `set -e`, `mkdir` and `cd` fail, and the lines after still run — the private PEM written in
    the working directory."""
    eregion = tmp_path / "home" / ".eregion"
    eregion.mkdir(parents=True)
    (eregion / "restore-executor").write_text("not a directory\n")
    done, _, cwd, tools = play(tmp_path)
    assert done.returncode != 0
    assert keys_under(tmp_path / "home", cwd) == []
    assert not (tools / "openssl.log").exists(), "openssl ran after the directory failed"
    assert "✓" not in done.stdout


def test_a_directory_named_like_the_pem_never_receives_the_key(tmp_path):
    """M9447: without `mv -T`, the PEM lands inside a directory called restore.pem, and its check reads the
    directory."""
    d = tmp_path / "home" / ".eregion" / "restore-executor"
    (d / "restore.pem").mkdir(parents=True)
    done, d, _, _ = play(tmp_path)
    assert done.returncode != 0
    assert (d / "restore.pem").is_dir() and list((d / "restore.pem").iterdir()) == []
    assert "✓" not in done.stdout


def test_a_failing_openssl_stops_the_block_before_the_concatenation(tmp_path):
    old = former(tmp_path / "home" / ".eregion" / "restore-executor")
    done, d, _, tools = play(tmp_path, openssl_code=1)
    assert done.returncode != 0 and (tools / "openssl.log").exists()
    assert not (d / "restore.pem.new").exists() and old.read_text() == "OLD\n"
    assert "✓" not in done.stdout


def test_the_final_check_fails_the_block_when_the_pem_in_place_is_not_private(tmp_path):
    """M9448: a rename that loses its source without a word leaves the former PEM in 0644 — the final check says
    it, and the block fails instead of only showing it."""
    former(tmp_path / "home" / ".eregion" / "restore-executor")
    done, _, _, _ = play(tmp_path, lost_mv=True)
    assert done.returncode != 0
    assert "✗" in done.stderr and "✓" not in done.stdout


@pytest.mark.parametrize("shell", ["bash", "zsh"])
@pytest.mark.parametrize("prelude", ["shopt -s expand_aliases 2>/dev/null || :\nalias mv='mv -n'\n",
                                     "mv() { /bin/mv -n \"$@\"; }\n"], ids=["alias", "function"])
def test_an_mv_that_replaces_nothing_never_stands_for_the_rename(tmp_path, shell, prelude):
    """M9454: the operator's `mv` an alias or a function that replaces nothing (`mv -n`): without `command`, the
    former PEM stays in place — the block calls the binary itself, and the new PEM is published."""
    if shutil.which(shell) is None:
        pytest.skip(f"no {shell} here")
    old = former(tmp_path / "home" / ".eregion" / "restore-executor", pem_mode=0o600)
    done, d, _, _ = play(tmp_path, prelude=prelude, shell=shell)
    assert done.returncode == 0, done.stderr
    assert old == d / "restore.pem" and old.read_text() == "KEY\nCERT\n" and mode(old) == 0o600
    assert not (d / "restore.pem.new").exists() and "✓" in done.stdout


def test_a_rename_that_does_not_happen_fails_the_block_even_on_a_private_former_pem(tmp_path):
    """M9455: a rename that says nothing and does nothing leaves the former PEM, private, in place — the block
    fails on the new name left behind, never ✓ on the former key."""
    old = former(tmp_path / "home" / ".eregion" / "restore-executor", pem_mode=0o600)
    done, d, _, _ = play(tmp_path, silent_mv=True)
    assert done.returncode != 0 and "✓" not in done.stdout
    assert old.read_text() == "OLD\n" and "n'a pas été renommé" in done.stderr


def test_a_certificate_linked_to_the_former_pem_never_overwrites_it(tmp_path):
    """M9456: a cert.pem hard-linked to the former restore.pem, and an openssl that writes then fails: the
    certificate is written under a new name, the former PEM keeps its key."""
    old = former(tmp_path / "home" / ".eregion" / "restore-executor", pem_mode=0o600)
    os.link(old, old.parent / "cert.pem")
    done, d, _, _ = play(tmp_path, openssl_code=1)
    assert done.returncode != 0 and "✓" not in done.stdout
    assert old.read_text() == "OLD\n" and (d / "cert.pem").read_text() == "OLD\n"


def test_a_new_pem_not_private_never_replaces_the_former(tmp_path):
    """M9457: the new PEM left readable (a default ACL of the directory, played by a chmod that keeps it in
    0644): the check before the rename fails the block, the former PEM intact."""
    old = former(tmp_path / "home" / ".eregion" / "restore-executor", pem_mode=0o600)
    done, d, _, _ = play(tmp_path, acl_chmod=True)
    assert done.returncode != 0 and "✓" not in done.stdout
    assert old.read_text() == "OLD\n" and mode(old) == 0o600
    assert "l'ancien restore.pem reste" in done.stderr
