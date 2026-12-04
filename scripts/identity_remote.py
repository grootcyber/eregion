"""identity_remote — what `make identity-act` runs ON Imladris (IR1ch, #1503; review r2; IR1cl, #1511): read the
console's request, deposit the operator's approval beside it, without a link at any level.

Sent whole as `python3 -I -c <this source> <command> …` through the pinned SSH (scripts/identity_act.py), run as
the VM's user from its home (where SSH lands): the standard library only, nothing installed on Imladris (its
deployment runs python3 already, deploy.sh).

**The directory** (IR1cl, point 3) is the one ``identity`` reads: the source of its mount
``/app/runs/console/identity``, as Compose resolves it in ``~/eregion`` (``docker compose --profile identity
config``, its ``.env`` and ``EREGION_RUNS`` included — what infra/glorfindel-host/identity_host.sh starts it
with), never a path of its own. A bind mount below the home, else refused. Each directory from the home down to
it is opened from the one before it, never through a link, each this user's; the request and the approval are
opened from that very descriptor — a path changed between two steps changes nothing.

    read <id> <max>          the request's bytes on stdout: a regular file, never a link nor a FIFO, at most <max>
    deposit <id> <nonce>     the approval read on stdin, written aside (exclusive, 0600) whole, fsync'd, renamed
                             onto ``<id>.operator.json`` in the same directory (never into a directory of that
                             name); the aside file removed on any failure before the rename

Exit codes: 2 usage, 3 the request absent, 4 the request a link or not a regular file, 5 a directory a link, not
a directory or not this user's, 6 the aside name taken, 7 the approval's name held by a directory, 8 too large,
9 renamed but its directory not synced (the approval may lie in place: uncertain), 10 not written (nothing
deposited), 11 identity's directory not resolved by Compose (nothing read nor written).
Every code but 9 says nothing was deposited.
"""
import json
import os
import re
import stat
import subprocess
import sys

TARGET = "/app/runs/console/identity"
COMPOSE = ("docker", "compose", "--profile", "identity", "config", "--format", "json", "identity")
SUFFIX = ".operator.json"
APPROVAL_MAX = 4096         # eregion_core/identity_operator.MAX_BYTES: every approval the command signs fits
HEX = re.compile(r"[0-9a-f]{32}")


def fail(code, said):
    sys.stderr.write(said + "\n")
    sys.exit(code)


def parts():
    """The directory identity reads, as Compose resolves it: its components below the home (the cwd)."""
    try:
        got = subprocess.run(COMPOSE, cwd="eregion", capture_output=True, timeout=60, stdin=subprocess.DEVNULL)
        vols = json.loads(got.stdout.decode("utf-8"))["services"]["identity"]["volumes"] if got.returncode == 0 \
            else None
        mounts = [v for v in vols if isinstance(v, dict) and v.get("target") == TARGET]
    except (OSError, ValueError, KeyError, TypeError, subprocess.TimeoutExpired):
        mounts = None
    if not mounts or len(mounts) != 1 or mounts[0].get("type") != "bind" or not isinstance(mounts[0].get("source"), str):
        fail(11, "identity's directory of requests is not resolved by Compose (~/eregion, docker compose --profile "
                 "identity config): nothing read nor written")
    source, home = mounts[0]["source"], os.getcwd()
    rel = os.path.relpath(source, home) if os.path.isabs(source) else ".."
    if os.path.normpath(source) != source or rel == "." or rel.startswith(".."):
        fail(11, "nothing read nor written: identity's directory of requests is not below the home (" + source + ")")
    return rel.split(os.sep)


def folder():
    names = parts()
    fd = os.open(".", os.O_RDONLY | os.O_DIRECTORY)
    for i, part in enumerate(names):
        try:
            nfd = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
        except OSError:
            fail(5, "~/" + "/".join(names[:i + 1]) + " is a link or not a directory: never followed")
        os.close(fd)
        fd = nfd
        if os.fstat(fd).st_uid != os.getuid():
            fail(5, "~/" + "/".join(names[:i + 1]) + " is not this user's")
    return fd


def read(rid, limit):
    fd = folder()
    try:
        f = os.open(rid + ".json", os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd)
    except FileNotFoundError:
        fail(3, "no request " + rid)
    except OSError:
        fail(4, "the request " + rid + " is a link: never followed")
    if not stat.S_ISREG(os.fstat(f).st_mode):
        fail(4, "the request " + rid + " is not a regular file")
    data = os.read(f, limit + 1)
    sys.stdout.buffer.write(data)


def write_all(fd, data):
    """Every byte written, or OSError: a short write never published as a truncated approval."""
    view = memoryview(data)
    while view:
        n = os.write(fd, view)
        if n <= 0:
            raise OSError("a write of no byte")
        view = view[n:]


def deposit(rid, nonce):
    data = sys.stdin.buffer.read(APPROVAL_MAX + 1)
    if len(data) > APPROVAL_MAX:
        fail(8, "an approval larger than " + str(APPROVAL_MAX) + " bytes")
    fd = folder()
    aside = "." + rid + ".operator." + nonce
    try:
        t = os.open(aside, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=fd)
    except FileExistsError:
        fail(6, "the aside name " + aside + " is taken: nothing written")
    except OSError as e:
        fail(10, "the aside file could not be opened (" + type(e).__name__ + "): nothing deposited")
    try:
        try:
            write_all(t, data)
            os.fsync(t)
        finally:
            os.close(t)
        try:
            if stat.S_ISDIR(os.stat(rid + SUFFIX, dir_fd=fd, follow_symlinks=False).st_mode):
                fail(7, "a directory holds the approval's name: nothing written")
        except FileNotFoundError:
            pass
        os.rename(aside, rid + SUFFIX, src_dir_fd=fd, dst_dir_fd=fd)
    except BaseException as e:
        try:
            os.unlink(aside, dir_fd=fd)
        except OSError:
            pass
        if isinstance(e, OSError):
            fail(10, "the approval could not be written (" + type(e).__name__ + "): nothing deposited")
        raise
    # Renamed: the approval is in place. A failure from here on is no « nothing deposited ».
    try:
        os.fsync(fd)
    except OSError as e:
        fail(9, "renamed, but its directory not synced (" + type(e).__name__ + "): the approval may lie in place")


def main(argv):
    if len(argv) == 3 and argv[0] == "read" and HEX.fullmatch(argv[1]) and argv[2].isdigit():
        read(argv[1], int(argv[2]))
    elif len(argv) == 3 and argv[0] == "deposit" and HEX.fullmatch(argv[1]) and HEX.fullmatch(argv[2]):
        deposit(argv[1], argv[2])
    else:
        fail(2, "usage: read <id> <max> | deposit <id> <nonce>")


if __name__ == "__main__":
    main(sys.argv[1:])
