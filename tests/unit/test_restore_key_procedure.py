"""CERT3 (#1557), after the cross review: the restore executor's key, drawn on the host by the block of
infra/glorfindel-host/README.md (« L'application de l'exécuteur de restore », step 3), is private by
construction — or the block fails before a key is written.

The block is read from the README itself, never copied here, and played by bash in a throwaway HOME, from
a working directory of its own, under a umask of 022 (the usual one), with a fake `openssl` first in the
PATH: no cryptography, no network. M9446 (the block no longer stops at the first failure), M9447 (the
rename into a directory of the same name), M9448 (the final check that no longer fails); after the third
cross review, M9454 (`mv` that may be an alias or a function), M9455 (a new name left behind, unnoticed),
M9456 (the certificate written in place), M9457 (the former PEM replaced before the new one is checked):
scripts/mutants/CERT3.py.

CERT4 (#1564), after the last reviews of CERT3: two blocks pasted together (two terminals of the same
operator, one HOME) would share their new names — the block takes a lock first, `flock -n` on a
descriptor opened in its subshell, given back at any exit. M9458 (the lock removed), M9459 (the lock taken
after the cleaning), M9460 (a lock never given back on a failure), M9461 (cert.pem published before its key
is checked): scripts/mutants/CERT4.py. A real default ACL of the directory, set by its extended attribute
(no setfacl needed), skipped where the filesystem has none."""
import os
import re
import shutil
import signal
import stat
import struct
import subprocess
import sys
import textwrap
import time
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

# a chmod that does not take on the new PEM, left in 0644 — as a chmod that does not take would (a real default ACL
# is set right by the block's own `chmod 600`: test_a_real_default_acl_of_the_directory_never_leaves_the_pem_readable)
ACL_CHMOD = """#!/bin/sh
for a; do last=$a; done
if [ "$last" = restore.pem.new ]; then exec /bin/chmod 644 -- "$last"; fi
exec /bin/chmod "$@"
"""


# an openssl that writes this block's key and certificate, says it is inside (the `inside` file), then waits for the
# test's word on its fifo (`go`: the code it exits with) — a signal, never a blind delay
WAITING_OPENSSL = """#!/bin/sh
here=$(dirname "$0")
echo called >> "$here/openssl.log"
while [ $# -gt 0 ]; do
  case "$1" in
    -keyout) printf 'KEY-A\\n' > "$2"; shift;;
    -out) printf 'CERT-A\\n' > "$2"; shift;;
  esac
  shift
done
: > "$here/inside"
read code < "$here/go"
exit "$code"
"""


def tools_for(tmp_path, name="", *, openssl_code=0, waiting=False):
    """A block's own working directory and tools (a second block has its own), its fake openssl first."""
    cwd, tools = tmp_path / f"cwd{name}", tmp_path / f"bin{name}"
    for d in (tmp_path / "home", cwd, tools):
        d.mkdir(exist_ok=True)
    (tools / "openssl").write_text(WAITING_OPENSSL if waiting else OPENSSL.replace("{code}", str(openssl_code)))
    (tools / "openssl").chmod(0o755)
    if waiting:
        os.mkfifo(tools / "go")
    return cwd, tools


def command(tmp_path, cwd, tools, *, prelude="", shell="bash", path=None):
    """The block played as a paste: `eval`, since `zsh -c` parses its whole string before an alias it defines
    applies."""
    env = {"HOME": str(tmp_path / "home"), "PATH": path or f"{tools}:/usr/bin:/bin", "LC_ALL": "C",
           "PASTED": block()}
    return {"args": [shutil.which(shell) or shell, "-c", "umask 022\n" + prelude + 'eval "$PASTED"\n'], "cwd": cwd, "env": env,
            "stdout": subprocess.PIPE, "stderr": subprocess.PIPE, "text": True}


def play(tmp_path, *, openssl_code=0, silent_mv=False, lost_mv=False, acl_chmod=False, prelude="",
         shell="bash"):
    home = tmp_path / "home"
    cwd, tools = tools_for(tmp_path, openssl_code=openssl_code)
    if silent_mv:                                   # a rename that does not happen, and says nothing
        (tools / "mv").write_text("#!/bin/sh\nexit 0\n")
        (tools / "mv").chmod(0o755)
    for name, script, on in (("mv", LOST_MV, lost_mv), ("chmod", ACL_CHMOD, acl_chmod)):
        if on:
            (tools / name).write_text(script)
            (tools / name).chmod(0o755)
    # the block read as a paste is, after the shell's own aliases and functions
    done = subprocess.run(**command(tmp_path, cwd, tools, prelude=prelude, shell=shell), timeout=30)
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
    """M9457: the new PEM left readable (a chmod that does not take, keeping it in 0644): the check before the
    rename fails the block, the former PEM intact. M9461 (CERT4): its former certificate too — cert.pem is
    published after its key is checked, never before."""
    old = former(tmp_path / "home" / ".eregion" / "restore-executor", pem_mode=0o600)
    (old.parent / "cert.pem").write_text("OLDCERT\n")
    done, d, _, _ = play(tmp_path, acl_chmod=True)
    assert done.returncode != 0 and "✓" not in done.stdout
    assert old.read_text() == "OLD\n" and mode(old) == 0o600
    assert "l'ancien restore.pem reste" in done.stderr
    assert (d / "cert.pem").read_text() == "OLDCERT\n", "cert.pem published before its key was checked"


def test_a_real_default_acl_of_the_directory_never_leaves_the_pem_readable(tmp_path):
    """A real default ACL on the directory (u::rwx,g::r-x,o::r-x, set by its extended attribute: no setfacl
    needed) makes new files 0644 whatever the umask: the block's own `chmod 600` sets the new PEM right, and
    the block succeeds. Skipped where the filesystem holds no POSIX ACL."""
    d = tmp_path / "home" / ".eregion" / "restore-executor"
    d.mkdir(parents=True)
    entries = [(0x01, 7), (0x04, 5), (0x20, 5)]              # user::rwx, group::r-x, other::r-x
    acl = struct.pack("<I", 2) + b"".join(struct.pack("<HHI", tag, perm, 0xFFFFFFFF) for tag, perm in entries)
    try:
        os.setxattr(d, "system.posix_acl_default", acl)
    except OSError as e:
        pytest.skip(f"no POSIX default ACL on this filesystem ({e})")
    done, d, _, _ = play(tmp_path)
    assert done.returncode == 0, done.stderr
    assert mode(d / "cert.pem") == 0o644, "the default ACL did not apply: the test would prove nothing"
    pem = d / "restore.pem"
    assert mode(pem) == 0o600 and pem.read_text() == "KEY\nCERT\n" and "✓" in done.stdout
    with pytest.raises(OSError):                             # no extended access ACL left on the key
        os.getxattr(pem, "system.posix_acl_access")


def wait_inside(first: subprocess.Popen, tools: Path) -> None:
    """Until the first block's openssl says it is inside (its new key and certificate written, the lock held)."""
    deadline = time.monotonic() + 30
    while not (tools / "inside").exists():
        assert first.poll() is None, f"the first block ended before its openssl: {first.communicate()}"
        assert time.monotonic() < deadline, "the first block never reached its openssl"
        time.sleep(0.01)


def say(tools: Path, code: int) -> None:
    """The waiting openssl's word: the code it exits with."""
    with open(tools / "go", "w") as go:
        go.write(f"{code}\n")


@pytest.mark.parametrize("shell", ["bash", "zsh"])
def test_a_second_block_touches_nothing_while_the_first_holds_the_lock(tmp_path, shell):
    """CERT4: two terminals of one operator, one HOME. While the first block is inside its openssl (its new key
    and certificate written), a second one is refused at once — code 1, the refusal said, its openssl never run,
    the first one's new names untouched; the first then publishes its own key and certificate. M9458 (no lock:
    the second publishes its own), M9459 (the lock taken after the cleaning: the first one's new names
    removed)."""
    if shutil.which(shell) is None:
        pytest.skip(f"no {shell} here")
    d = tmp_path / "home" / ".eregion" / "restore-executor"
    old = former(d, pem_mode=0o600)
    cwd_a, tools_a = tools_for(tmp_path, "a", waiting=True)
    cwd_b, tools_b = tools_for(tmp_path, "b")
    first = subprocess.Popen(**command(tmp_path, cwd_a, tools_a, shell=shell))
    try:
        wait_inside(first, tools_a)
        news = ("key.pem.new", "cert.pem.new")
        before = {n: ((d / n).stat().st_ino, (d / n).read_text()) for n in news}
        second = subprocess.run(**command(tmp_path, cwd_b, tools_b, shell=shell), timeout=30)
        assert second.returncode == 1 and "✓" not in second.stdout, second.stderr
        assert "un autre bloc tire déjà la clé" in second.stderr
        assert not (tools_b / "openssl.log").exists(), "the second block ran openssl"
        assert {n: ((d / n).stat().st_ino, (d / n).read_text()) for n in news if (d / n).exists()} == before
        assert old.read_text() == "OLD\n" and not (d / "restore.pem.new").exists()
        say(tools_a, 0)
        out, err = first.communicate(timeout=30)
    finally:
        if first.poll() is None:
            first.kill()
            first.wait()
    assert first.returncode == 0 and "✓" in out, err
    assert old.read_text() == "KEY-A\nCERT-A\n" and (d / "cert.pem").read_text() == "CERT-A\n"


@pytest.mark.parametrize("shell", ["bash", "zsh"])
@pytest.mark.parametrize("end", ["failure", "interrupt"])
def test_the_lock_is_given_back_at_any_end_of_the_first_block(tmp_path, shell, end):
    """CERT4: the first block fails (its openssl), or is interrupted (^C: SIGINT to its process group), while it
    holds the lock — the next block passes, no lock to remove by hand. M9460 (a lock only a success gives back:
    the next one refused)."""
    if shutil.which(shell) is None:
        pytest.skip(f"no {shell} here")
    d = tmp_path / "home" / ".eregion" / "restore-executor"
    former(d, pem_mode=0o600)
    cwd_a, tools_a = tools_for(tmp_path, "a", waiting=True)
    first = subprocess.Popen(**command(tmp_path, cwd_a, tools_a, shell=shell), start_new_session=True)
    try:
        wait_inside(first, tools_a)
        if end == "failure":
            say(tools_a, 1)
        else:
            os.killpg(first.pid, signal.SIGINT)
        out, _ = first.communicate(timeout=30)
    finally:
        if first.poll() is None:
            os.killpg(first.pid, signal.SIGKILL)
            first.wait()
    assert first.returncode != 0 and "✓" not in out
    cwd_b, tools_b = tools_for(tmp_path, "b")
    second = subprocess.run(**command(tmp_path, cwd_b, tools_b, shell=shell), timeout=30)
    assert second.returncode == 0 and "✓" in second.stdout, second.stderr
    assert (d / "restore.pem").read_text() == "KEY\nCERT\n"


def test_without_flock_the_block_refuses_before_creating_anything(tmp_path):
    """CERT4: a host without flock — the block says so and stops before its directory: it never runs without its
    lock."""
    cwd, tools = tools_for(tmp_path)
    for name in ("mkdir", "chmod", "rm", "cat", "stat", "mv", "id", "dirname"):
        (tools / name).symlink_to(shutil.which(name, path="/usr/bin:/bin"))
    done = subprocess.run(**command(tmp_path, cwd, tools, path=str(tools)), timeout=30)
    assert done.returncode == 1 and "flock manque" in done.stderr and "✓" not in done.stdout
    assert not (tmp_path / "home" / ".eregion").exists() and not (tools / "openssl.log").exists()
