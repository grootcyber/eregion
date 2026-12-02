"""identity_remote — what `make identity-act` runs ON Imladris (IR1ch, #1503; review r2): read the console's
request, deposit the operator's approval beside it, without a link at any level.

Sent whole as `python3 -I -c <this source> <command> …` through the pinned SSH (scripts/identity_act.py), run as
the VM's user from its home (where SSH lands): the standard library only, nothing installed on Imladris (its
deployment runs python3 already, deploy.sh). Each directory of ``eregion/runs/console/identity`` is opened from
the one before it, never through a link, each this user's; the request and the approval are opened from that
very descriptor — a path changed between two steps changes nothing.

    read <id> <max>          the request's bytes on stdout: a regular file, never a link nor a FIFO, at most <max>
    deposit <id> <nonce>     the approval read on stdin, written aside (exclusive, 0600), fsync'd, renamed onto
                             ``<id>.operator.json`` in the same directory (never into a directory of that name);
                             the aside file removed on any failure

Exit codes: 2 usage, 3 the request absent, 4 the request a link or not a regular file, 5 a directory a link, not
a directory or not this user's, 6 the aside name taken, 7 the approval's name held by a directory, 8 too large.
"""
import os
import re
import stat
import sys

PARTS = ("eregion", "runs", "console", "identity")
SUFFIX = ".operator.json"
APPROVAL_MAX = 4096
HEX = re.compile(r"[0-9a-f]{32}")


def fail(code, said):
    sys.stderr.write(said + "\n")
    sys.exit(code)


def folder():
    fd = os.open(".", os.O_RDONLY | os.O_DIRECTORY)
    for i, part in enumerate(PARTS):
        try:
            nfd = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
        except OSError:
            fail(5, "~/" + "/".join(PARTS[:i + 1]) + " is a link or not a directory: never followed")
        os.close(fd)
        fd = nfd
        if os.fstat(fd).st_uid != os.getuid():
            fail(5, "~/" + "/".join(PARTS[:i + 1]) + " is not this user's")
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
    try:
        try:
            os.write(t, data)
            os.fsync(t)
        finally:
            os.close(t)
        try:
            if stat.S_ISDIR(os.stat(rid + SUFFIX, dir_fd=fd, follow_symlinks=False).st_mode):
                fail(7, "a directory holds the approval's name: nothing written")
        except FileNotFoundError:
            pass
        os.rename(aside, rid + SUFFIX, src_dir_fd=fd, dst_dir_fd=fd)
        os.fsync(fd)
    except BaseException:
        try:
            os.unlink(aside, dir_fd=fd)
        except OSError:
            pass
        raise


def main(argv):
    if len(argv) == 3 and argv[0] == "read" and HEX.fullmatch(argv[1]) and argv[2].isdigit():
        read(argv[1], int(argv[2]))
    elif len(argv) == 3 and argv[0] == "deposit" and HEX.fullmatch(argv[1]) and HEX.fullmatch(argv[2]):
        deposit(argv[1], argv[2])
    else:
        fail(2, "usage: read <id> <max> | deposit <id> <nonce>")


if __name__ == "__main__":
    main(sys.argv[1:])
