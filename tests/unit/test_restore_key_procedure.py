"""CERT3 (#1557), after the cross review: the restore executor's key, drawn on the host by the block of
infra/glorfindel-host/README.md (« L'application de l'exécuteur de restore », step 3), is private by
construction — or the block fails before a key is written.

The block is read from the README itself, never copied here, and played by bash in a throwaway HOME, from
a working directory of its own, under a umask of 022 (the usual one), with a fake `openssl` first in the
PATH: no cryptography, no network. M9446 (the block no longer stops at the first failure), M9447 (the
rename into a directory of the same name), M9448 (the final check that no longer fails):
scripts/mutants/CERT3.py."""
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


def play(tmp_path, *, openssl_code=0, silent_mv=False):
    home, cwd, tools = tmp_path / "home", tmp_path / "cwd", tmp_path / "bin"
    for d in (home, cwd, tools):
        d.mkdir(exist_ok=True)
    (tools / "openssl").write_text(OPENSSL.replace("{code}", str(openssl_code)))
    (tools / "openssl").chmod(0o755)
    if silent_mv:                                   # a rename that does not happen, and says nothing
        (tools / "mv").write_text("#!/bin/sh\nexit 0\n")
        (tools / "mv").chmod(0o755)
    env = {"HOME": str(home), "PATH": f"{tools}:/usr/bin:/bin", "LC_ALL": "C"}
    done = subprocess.run(["bash", "-c", "umask 022\n" + block()], cwd=cwd, env=env, capture_output=True,
                          text=True, timeout=30)
    return done, home / ".eregion" / "restore-executor", cwd, tools


def mode(path: Path) -> int:
    return stat.S_IMODE(path.lstat().st_mode)


def keys_under(*roots: Path) -> list[Path]:
    return [p for r in roots for p in r.rglob("*") if p.name in {"key.pem", "restore.pem", "restore.pem.new"}]


def former(home_dir: Path) -> Path:
    """A former key in place, as a replacement finds it: its directory in 0755, its PEM in 0644."""
    home_dir.mkdir(parents=True)
    home_dir.chmod(0o755)
    old = home_dir / "restore.pem"
    old.write_text("OLD\n")
    old.chmod(0o644)
    return old


def test_the_block_replaces_a_former_key_private_by_construction(tmp_path):
    old = former(tmp_path / "home" / ".eregion" / "restore-executor")
    done, d, cwd, _ = play(tmp_path)
    assert done.returncode == 0, done.stderr
    pem = d / "restore.pem"
    assert mode(d) == 0o700 and stat.S_ISREG(pem.lstat().st_mode) and mode(pem) == 0o600
    assert pem.lstat().st_uid == os.getuid() and pem.read_text() == "KEY\nCERT\n" and old.exists()
    assert not (d / "key.pem").exists() and not (d / "restore.pem.new").exists()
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
    """M9448: a rename that silently does not happen leaves the former PEM in 0644 — the final check says it, and
    the block fails instead of only showing it."""
    former(tmp_path / "home" / ".eregion" / "restore-executor")
    done, _, _, _ = play(tmp_path, silent_mv=True)
    assert done.returncode != 0
    assert "✗" in done.stderr and "✓" not in done.stdout
