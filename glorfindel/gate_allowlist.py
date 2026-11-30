"""PRT3 (#1308): the allowlist of the gate's motif — decision of Jonathan, 30/11 (« Une liste blanche »).

A sudo command may have a motif (glorfindel/gate_exceptions.py) only when it is admitted here, narrow by
construction: what is not listed is refused, in doubt.

- **the program** is an absolute path already in normal form (no ``.``, ``..`` nor ``//``), right under
  ``/usr/bin/``, ``/usr/sbin/``, ``/bin/`` or ``/sbin/``, and its name is one of `PROGRAMS`: programs that open no
  shell and run none, each with a line that says why;
- **each option** is one its entry lists — an unknown option, or one that takes a program (``tar -I``,
  ``--use-compress-program``, ``-F``, ``--info-script``, ``--new-volume-script``, ``--to-command``,
  ``--checkpoint-action``, ``--rsh-command``; ``rsync -e``, ``--rsh``, ``--rsync-path``; ``find -exec``,
  ``-execdir``, ``-ok``, ``-okdir``, ``-delete``), is never listed: no motif. A long option's value is given with
  ``=`` only;
- **each argument** — a word that is not an option (for ``pg_dump`` and ``mysqldump``, a database's name may be
  one), or an option's value with a ``/`` — is an absolute path in normal form (`allowed_path`) **under one of
  `ALLOWED_ROOTS`** — ``/srv``, ``/var/backups``, ``/backup``, ``/backups``, ``/data``, ``/mnt``, ``/media``: the root
  itself or ``root/…``; anything else, ``/``, ``/var``, ``/var/lib``, ``/opt``, ``/var/www`` included, is a card —
  and, a second barrier, outside the trees anyone may write or that are no files (`OPEN_TREES`: ``/home``,
  ``/root``, ``/tmp``, ``/var/tmp``, ``/dev``, ``/proc``, ``/sys``, ``/run``, ``/var/run``, ``/var/lock``,
  ``/var/crash``, ``/usr/tmp``) and outside the system's own trees (``/etc``, ``/usr`` and its aliases on a merged
  /usr — ``/bin``, ``/sbin``, ``/lib``, ``/lib32``, ``/lib64``, ``/libx32`` —, ``/boot``, ``/var/lib/waagent``,
  ``/var/lib/dpkg``, ``/var/lib/polkit-1``, ``/var/log``, ``/var/mail``, ``/var/spool``); never relative (an rsync remote, ``[user@]host:/path`` whose
  user and host start with a letter or a digit and whose path is held as a local one, the only other form); no word
  carries a character of the shell (``;|&$`<>(){}'"\\!~``);
- **an option's value** never starts with « - » and never holds « : », « @ » or « = »; one that names a file or a
  directory (``tar -f``, ``-C``, ``--file``; ``cp -t``; ``pg_dump -f``; ``mysqldump -r``…) is an allowed path, never
  relative.
- **``journalctl``**, under its narrow form only (PRT3c, #1353; Jonathan, 30/11, « forme étroite + plancher »;
  `journal_vacuum`): right under ``/usr/bin`` or ``/bin``; only ``--vacuum-time=``, ``--vacuum-size=``,
  ``--vacuum-files=`` and ``--rotate``, each at most once, a value given with ``=`` only, at least one
  ``--vacuum-*``; no argument, no other option (neither ``--file``, ``--directory``, ``-D``, ``-M``, ``--root`` nor
  ``--image``). A floor on each value: ``--vacuum-time=`` an integer and one of systemd's units (`TIME_UNITS`, read
  in ``man systemd.time``), at least one day; ``--vacuum-size=`` an integer and ``K``, ``M``, ``G`` or ``T``, at least
  10M; ``--vacuum-files=`` an integer, at least 2. No unit, under the floor, unreadable: no motif. An exception holds
  the exact line: replaying it erases only what the next pass would have erased; a degenerate value
  (``--vacuum-time=1s``) would erase everything, hence the floor.
"""
from __future__ import annotations

import posixpath
import re
from dataclasses import dataclass

PROGRAM_DIRS = ("/usr/bin", "/usr/sbin", "/bin", "/sbin")
# The only roots a path may lie under (review of PRT3, tour 6; decision of Driver, after Jonathan's « une liste
# blanche »): the data and the backups. Everything else — /, /var, /var/lib, /opt, /var/www, /home… — is a card. A root
# more is to discuss with Jonathan, if the bench asks for one.
ALLOWED_ROOTS = ("/srv", "/var/backups", "/backup", "/backups", "/data", "/mnt", "/media")
OPEN_TREES = ("/home", "/root", "/tmp", "/var/tmp", "/dev", "/proc", "/sys", "/run", "/var/run", "/var/lock",
              "/var/crash", "/usr/tmp",
              # the system's own trees (review of PRT3, tour 4): its configuration and secrets, its programs, its boot,
              # the Azure agent's (ovf-env.xml), the mail and the spools (cron's crontabs) — neither read nor written
              "/etc", "/usr", "/boot", "/var/lib/waagent", "/var/mail", "/var/spool",
              # /usr's aliases on a merged /usr (/bin -> usr/bin, /lib -> usr/lib…: review of PRT3, tour 5)
              "/bin", "/sbin", "/lib", "/lib32", "/lib64", "/libx32",
              # what runs as root later (dpkg's maintainer scripts, polkit's rules) and the logs (overwriting one hides)
              "/var/lib/dpkg", "/var/lib/polkit-1", "/var/log")
_PATH = re.compile(r"/[A-Za-z0-9._+-]+(?:/[A-Za-z0-9._+-]+)*/?")
# rsync's remote, [user@]host:/path — the user and the host start with a letter or a digit, the path is never empty
# and is held to `allowed_path` as a local one.
_REMOTE = re.compile(r"(?:[A-Za-z0-9][A-Za-z0-9._-]*@)?[A-Za-z0-9][A-Za-z0-9._-]*:(/.*)")
_NAME = re.compile(r"[A-Za-z0-9_][A-Za-z0-9._-]*")
_SHELL_CHARS = set(";|&$`<>(){}'\"\\!~")

# journalctl's narrow form (PRT3c): its directories (never /usr/sbin nor /sbin), its options, the floor.
JOURNAL_DIRS = ("/usr/bin", "/bin")
JOURNAL_VACUUM = ("vacuum-time", "vacuum-size", "vacuum-files")
# systemd's time units (man systemd.time), in microseconds; « μs » is not ASCII, and the message is (gate_exceptions).
# A month is 2 629 800 s (systemd's USEC_PER_MONTH, « 30.44 days »), a year 365.25 days; « m » is a minute,
# « M » a month.
_S = 1_000_000
TIME_UNITS = {**dict.fromkeys(("usec", "us"), 1), **dict.fromkeys(("msec", "ms"), 1000),
              **dict.fromkeys(("seconds", "second", "sec", "s"), _S),
              **dict.fromkeys(("minutes", "minute", "min", "m"), 60 * _S),
              **dict.fromkeys(("hours", "hour", "hr", "h"), 3600 * _S),
              **dict.fromkeys(("days", "day", "d"), 86400 * _S),
              **dict.fromkeys(("weeks", "week", "w"), 7 * 86400 * _S),
              **dict.fromkeys(("months", "month", "M"), 2_629_800 * _S),
              **dict.fromkeys(("years", "year", "y"), 31_557_600 * _S)}
SIZE_UNITS = {"K": 1024, "M": 1024 ** 2, "G": 1024 ** 3, "T": 1024 ** 4}
TIME_FLOOR = 86400 * _S                 # one day
SIZE_FLOOR = 10 * 1024 ** 2             # 10M
FILES_FLOOR = 2
_TIME = re.compile(r"([0-9]{1,12})([A-Za-z]+)")
_SIZE = re.compile(r"([0-9]{1,12})([KMGT])")
_COUNT = re.compile(r"[0-9]{1,12}")


@dataclass(frozen=True)
class Spec:
    why: str
    flags: str = ""                         # short options without a value
    valued: str = ""                        # short options that take one (the rest of the word, or the next)
    long_flags: frozenset = frozenset()
    long_valued: frozenset = frozenset()    # given as --name=value only
    old_style: bool = False                 # tar: its first word may bundle its letters without a dash
    remote: bool = False                    # rsync: host:/path is an argument
    paths: str = ""                         # short options whose value is a file or a directory: an allowed path
    long_paths: frozenset = frozenset()     # the long ones
    names: bool = False                     # pg_dump, mysqldump: an argument is a database's name, never a path


def _f(*names: str) -> frozenset:
    return frozenset(names)


_COMPRESS = dict(flags="cdkfvqt123456789", long_flags=_f("stdout", "decompress", "keep", "force", "verbose", "quiet",
                                                        "test"))
PROGRAMS: dict[str, Spec] = {
    "tar": Spec("archives files: no option that runs a program is listed (-I, -F, --to-command, --checkpoint-action…)",
                flags="cxtzjJavpkhW", valued="fC", old_style=True, paths="fC",
                long_paths=_f("file", "directory", "exclude-from", "listed-incremental"),
                long_flags=_f("create", "extract", "list", "gzip", "bzip2", "xz", "zstd", "auto-compress", "verbose",
                              "preserve-permissions", "same-owner", "numeric-owner", "one-file-system",
                              "ignore-failed-read", "sparse", "totals", "verify"),
                long_valued=_f("file", "directory", "exclude", "exclude-from", "listed-incremental", "warning")),
    "gzip": Spec("compresses a file, runs nothing", **_COMPRESS),
    "gunzip": Spec("decompresses a file, runs nothing", **_COMPRESS),
    "bzip2": Spec("compresses a file, runs nothing", **_COMPRESS),
    "xz": Spec("compresses a file, runs nothing; -T its threads", valued="T", **_COMPRESS),
    "zstd": Spec("compresses a file, runs nothing; -T its threads", valued="T", **_COMPRESS),
    "cp": Spec("copies files, runs nothing", flags="arRpfvunxd", valued="t", paths="t",
               long_paths=_f("target-directory"),
               long_flags=_f("archive", "recursive", "no-clobber", "update", "verbose", "one-file-system",
                             "preserve"),
               long_valued=_f("preserve", "target-directory")),
    "rsync": Spec("copies files; no option that names the remote shell or program is listed (-e, --rsh, "
                  "--rsync-path)", flags="avzrlptgoDHAXhPnuWSxqc", remote=True,
                  long_flags=_f("archive", "verbose", "compress", "recursive", "delete", "delete-after",
                                "numeric-ids", "partial", "hard-links", "acls", "xattrs", "one-file-system", "sparse",
                                "stats", "human-readable", "checksum", "inplace", "times", "perms"),
                  long_valued=_f("exclude", "exclude-from", "include", "bwlimit", "timeout"),
                  long_paths=_f("exclude-from")),
    "mkdir": Spec("makes a directory; no -m: never a mode", flags="pv", long_flags=_f("parents", "verbose")),
    "cat": Spec("reads a file, runs nothing", flags="n"),
    "ls": Spec("lists a directory, runs nothing", flags="lahRtrSd1i", long_flags=_f("all", "human-readable")),
    "du": Spec("measures a tree, runs nothing", flags="shxcab", valued="d",
               long_flags=_f("summarize", "human-readable", "one-file-system", "total"),
               long_valued=_f("max-depth")),
    "df": Spec("measures the file systems, runs nothing", flags="hTPia",
               long_flags=_f("human-readable", "print-type", "portability", "local")),
    "journalctl": Spec("vacuums the journal, runs nothing: its narrow form only, with a floor (`journal_vacuum`)"),
    "find": Spec("walks a tree; never -exec, -execdir, -ok, -okdir, -delete nor -fprint: it runs and writes nothing"),
    "pg_dump": Spec("dumps a PostgreSQL database to a file, runs nothing", flags="cCOxvsw", valued="UhpdFfZnNtTj",
                    names=True, paths="f", long_paths=_f("file"),
                    long_flags=_f("no-owner", "clean", "create", "verbose", "schema-only", "data-only",
                                  "no-privileges", "if-exists"),
                    long_valued=_f("username", "host", "port", "dbname", "format", "file", "compress", "schema",
                                   "table", "jobs")),
    "mysqldump": Spec("dumps a MySQL database to a file, runs nothing; no --defaults-file nor --plugin-dir",
                      valued="uhPr", names=True, paths="r", long_paths=_f("result-file"),
                      long_flags=_f("single-transaction", "all-databases", "databases", "quick", "routines",
                                    "triggers", "events", "no-tablespaces", "lock-tables", "add-drop-table",
                                    "skip-lock-tables", "hex-blob"),
                      long_valued=_f("user", "host", "port", "result-file", "default-character-set")),
}
# find: its predicates with a value, and without one. Never -exec, -execdir, -ok, -okdir, -delete, -fprint*, -fls.
_FIND_VALUED = _f("-name", "-iname", "-type", "-mtime", "-mmin", "-size", "-maxdepth", "-mindepth", "-newer", "-user",
                  "-group", "-perm")
_FIND_FLAGS = _f("-print", "-print0", "-prune", "-o", "-a", "-not", "-xdev", "-mount", "-daystart", "-empty", "-L",
                 "-P", "-H")


def _under(path: str, tree: str) -> bool:
    """`path` is `tree` itself, or under it — never a sibling that only starts alike (``/srvx`` is not ``/srv``)."""
    return path == tree or path.startswith(tree + "/")


def allowed_path(path: str) -> bool:
    """An absolute path in normal form (a trailing « / » aside), under one of `ALLOWED_ROOTS` — the root itself or
    ``root/…`` —, and outside `OPEN_TREES` all the same (a root mounted under a tree of the system)."""
    if not _PATH.fullmatch(path):
        return False
    bare = path.rstrip("/") or "/"
    if posixpath.normpath(bare) != bare:
        return False
    if not any(_under(bare, r) for r in ALLOWED_ROOTS):
        return False                            # / , /var, /var/lib, /opt, /var/www…: a card
    return not any(bare == t or bare.startswith(t + "/") for t in OPEN_TREES)


def _remote(word: str) -> bool:
    m = _REMOTE.fullmatch(word)
    return m is not None and allowed_path(m.group(1))


def _argument(word: str, spec: Spec) -> bool:
    return (allowed_path(word) or (spec.remote and _remote(word))
            or (spec.names and bool(_NAME.fullmatch(word))))


def _value(value: str) -> bool:
    """An option's value: never one that starts with « - » (an option in disguise), nor holds « : », « @ » or « = »
    (a remote file, a host, a connection string); a path is held to `allowed_path`; any other text, as it is."""
    if not value or value.startswith("-"):
        return False
    if any(c in value for c in ":@="):
        return False
    return "/" not in value or allowed_path(value)


def _find(args: list[str]) -> bool:
    i = 0
    while i < len(args) and args[i] in ("-L", "-P", "-H"):
        i += 1
    starts = 0
    while i < len(args) and not args[i].startswith("-"):
        if not allowed_path(args[i]):
            return False
        starts, i = starts + 1, i + 1
    while i < len(args):
        a = args[i]
        if a in _FIND_FLAGS:
            i += 1
        elif a in _FIND_VALUED and i + 1 < len(args) and _value(args[i + 1]):
            i += 2
        else:
            return False
    return starts > 0


def _options(args: list[str], spec: Spec) -> bool:
    i, values, words = 0, [], []
    if spec.old_style and args and not args[0].startswith("-"):
        letters = args[0]
        if not letters or any(c not in spec.flags + spec.valued for c in letters):
            return False
        need = sum(1 for c in letters if c in spec.valued)
        if len(args) < 1 + need:
            return False
        values += [(c in spec.paths, v) for c, v in zip([c for c in letters if c in spec.valued], args[1:1 + need])]
        i = 1 + need
    while i < len(args):
        a = args[i]
        if a == "--":
            words += args[i + 1:]
            break
        if a.startswith("--"):
            name, eq, val = a[2:].partition("=")
            if not eq and name in spec.long_flags:
                pass
            elif eq and name in spec.long_valued:
                values.append((name in spec.long_paths, val))
            else:
                return False                    # an unknown long option: no motif
        elif a.startswith("-") and len(a) > 1:
            j = 1
            while j < len(a):
                c = a[j]
                if c in spec.flags:
                    j += 1
                    continue
                if c in spec.valued:
                    if j + 1 < len(a):
                        values.append((c in spec.paths, a[j + 1:]))
                    elif i + 1 < len(args):
                        i += 1
                        values.append((c in spec.paths, args[i]))
                    else:
                        return False
                    break
                return False                    # an unknown short option: no motif
        else:
            words.append(a)
        i += 1
    # A file's or a directory's value: an allowed path, never relative (« -C etc », « -f x.sql »).
    return (all(allowed_path(v) if path else _value(v) for path, v in values)
            and all(_argument(w, spec) for w in words))


def _floor(option: str, value: str) -> bool:
    """A vacuum's value at its floor or above: a time with its unit, at least a day; a size with its unit, at least
    10M; a count of files, at least 2. Anything else — no unit, an unknown one, a sign, a blank — is no motif."""
    if option == "vacuum-time":
        m = _TIME.fullmatch(value)
        return m is not None and m[2] in TIME_UNITS and int(m[1]) * TIME_UNITS[m[2]] >= TIME_FLOOR
    if option == "vacuum-size":
        m = _SIZE.fullmatch(value)
        return m is not None and int(m[1]) * SIZE_UNITS[m[2]] >= SIZE_FLOOR
    return _COUNT.fullmatch(value) is not None and int(value) >= FILES_FLOOR


def journal_vacuum(command: str) -> bool:
    """Is this the narrow form of journalctl's vacuum, each value at its floor? (module docstring)"""
    words = command.split(" ")
    folder, _, name = words[0].rpartition("/")
    if folder not in JOURNAL_DIRS or name != "journalctl":
        return False
    seen: set[str] = set()
    for word in words[1:]:
        option, eq, value = word[2:].partition("=") if word.startswith("--") else ("", "", "")
        if word == "--rotate":
            option = "rotate"
        elif not eq or option not in JOURNAL_VACUUM or not _floor(option, value):
            return False                        # an argument, another option, a value without « = »: no motif
        if option in seen:
            return False                        # an option given twice: no motif
        seen.add(option)
    return any(o in seen for o in JOURNAL_VACUUM)


def admitted(command: str) -> bool:
    """May this sudo command have a motif? (module docstring)"""
    words = command.split(" ")
    if not words or any(not w or _SHELL_CHARS & set(w) for w in words):
        return False
    program = words[0]
    folder, _, name = program.rpartition("/")
    if folder not in PROGRAM_DIRS or posixpath.normpath(program) != program or name not in PROGRAMS:
        return False
    if name == "find":
        return _find(words[1:])
    if name == "journalctl":
        return journal_vacuum(command)
    return _options(words[1:], PROGRAMS[name])
