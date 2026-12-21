r"""SRX1 (#2148): what a Stratus phase printed, masked before it leaves the sandbox or is shown.

Stratus logs on its standard output (``pkg/stratus/log`` and the standard library's ``log``, both
set to ``os.Stdout`` by the CLI's ``setupLogging``), one line per message, prefixed by the time
(``2006/01/02 15:04:05``). Some detonations log a credential they created that way — the shareable
link of a Bastion, its user name and its password — so the phase's output is masked at both ends:
in the detonator, before its response is written to the run's box (the secret does not leave the
sandbox), and on the bridge, before it is shown or put in a failed phase's error (defence in
depth: another executor, or a test, may supply the phase's output).

``mask_output`` is the one mask, pure. A KEY is a word that says a password, a passphrase, a
secret (``secretText`` too), a token, a key, a credential, a user name (``userPWD`` too) or a
shareable link. Three forms of a value are masked, each becoming ``[masked]``:

- on a line, the value after a key followed by ``:`` or ``=`` (``Bastion password: <v>``,
  ``client_secret=<v>``), up to the end of the line;
- a command-line option whose name ends with a key, followed by a space or a tab, then its value
  (``--password <v>``, ``--client-secret '<v>'``, ``--federated-token "<v>"``, SUR1): the value is
  the next word, or what its quotes enclose (the quotes stay); a lone ``\`` that continues the
  command on the next line is not a value;
- the value printed alone on the line after a key that ends its line with no value (SUR1):
  ``token:`` then, on the first following line that says anything — blank lines, and lines that
  carry only the log's time prefix, are skipped — a single word, the time prefix aside. That line
  is masked whole; a line of several words is not a value, it is kept, and the wait ends there.

Any shareable-link URL becomes ``[masked]`` wherever it stands. Everything else is kept as it is,
byte for byte — the warmup's line that names its resource group by its ARM path stays readable
(``engine._warmup_group``). A line ends at ``\n``, ``\r\n`` or a lone ``\r`` (SUR1, #2155): a value
after a carriage return is masked like any other, and every line end is kept as it was written.

SUR1 (#2155): the same mask covers what a target VM answers to Run Command, before the executor
shows its last 200 characters (``annatar/executors/azure_vm.py``, ``_run_shell``), and the output of
a failed integrity check (``verify_restore_integrity``).

The limit: a mask by pattern only sees a secret whose key it knows. A secret printed bare, under a
key it does not recognise (``clientCredential=``, one word in camelCase), or with a control sequence
(an ANSI colour) between its key and the separator, goes through (docs/design/modele-de-menace.md,
the Stratus boundary). A type name that ends in ``Credential`` (``DefaultAzureCredential: failed to
acquire a token``) is not a key: the error after it stays readable. A Go error in lower case whose
word ``credential(s)`` stands right before its colon (``failed to create credential: <err>``)
loses its cause: the mask leans to the safe side. ``could not create credential on <what>: <err>``
keeps it (the word before the colon is not a key).
"""
from __future__ import annotations

import re

MASK = "[masked]"

# The key of a line that carries a credential: it ENDS with one of these words (``password``,
# ``admin_password``, ``adminPassword``, ``"client_secret"``…), right before its ``:`` or ``=``.
# ``credential`` only as a word of its own (``credential``, ``client_credential``, ``Credentials``):
# the SDK's type names (``DefaultAzureCredential: <its error>``) are not keys (SUR1).
# SUR1: ``secretText`` (the Graph SDK's name of a new password) and ``userPWD`` are keys; ``PWD=``
# alone (the shell's working directory) is not.
_SECRET_KEY = (r"(?:pass(?:word|wd|phrase)|secret|secret[ _-]?text|token|api[ _-]?key|access[ _-]?key"
               r"|private[ _-]?key"
               r"|(?<![a-z])credentials?"
               r"|user[ _-]?name|user[ _-]?pwd|shareable[ _-]?(?:link[ _-]?)?url)")
# The head is lazy: the FIRST key on the line that says a credential, followed by its separator
# (an earlier ``15:04:05`` of the time prefix holds no such key, so it is skipped).
_KEYED = re.compile(rf"^(?P<head>[^\r\n]*?{_SECRET_KEY}[\"']?[ \t]*[:=])(?P<value>[^\r\n]*)$",
                    re.IGNORECASE | re.MULTILINE)
# A shareable-link URL, wherever it stands (``…/api/shareable-url/<token>``).
_SHAREABLE_URL = re.compile(r"\b[a-z][a-z0-9+.-]*://[^\s\"'<>]*shareable[^\s\"'<>]*", re.IGNORECASE)
# SUR1 (#2155): what ends a line — a carriage return too, alone or before ``\n``. Without it, a line
# that carries a ``\r`` escapes the mask (``_KEYED`` stops at the ``\r``, never at the line's end).
_LINE_END = re.compile(r"(\r\n|\r|\n)")
# SUR1: an option whose name ends with a key, then a space or a tab, then its value — quoted (the
# quotes stay) or the next word (``az login … --username <v> --password <v>``).
_OPTION = re.compile(rf"(?P<head>(?<![\w-])--[\w-]*?{_SECRET_KEY}[ \t]+)"
                     r"(?:'(?P<sq>[^'\r\n]*)'|\"(?P<dq>[^\"\r\n]*)\"|(?P<bare>[^\s'\"]\S*))",
                     re.IGNORECASE)
# The time prefix of a Stratus log line (``2006/01/02 15:04:05``, microseconds optional).
_LOG_TIME = r"(?:\d{4}/\d{2}/\d{2}[ \t]+\d{2}:\d{2}:\d{2}(?:\.\d+)?)"
# SUR1: a line that says nothing — blank, or the time prefix alone (``log.Println("\n" + value)``).
_SAYS_NOTHING = re.compile(rf"[ \t]*(?:{_LOG_TIME}[ \t]*)?")
# SUR1: a value printed alone on its line, the time prefix aside: one word, no space nor tab inside.
_ALONE = re.compile(rf"(?P<head>[ \t]*(?:{_LOG_TIME}[ \t]+)?)(?P<value>\S+)(?P<tail>[ \t]*)")


def _mask_value(m: re.Match) -> str:
    value = m.group("value")
    if not value.strip():
        return m.group(0)                      # a key with nothing after it: nothing to hide
    lead = value[:len(value) - len(value.lstrip())]
    return f"{m.group('head')}{lead}{MASK}"


def _mask_option(m: re.Match) -> str:
    head = m.group("head")
    for group, quote in (("sq", "'"), ("dq", '"')):
        if m.group(group) is not None:
            return f"{head}{quote}{MASK}{quote}" if m.group(group) else m.group(0)
    if m.group("bare") == "\\":
        return m.group(0)                      # the command goes on on the next line: no value here
    return f"{head}{MASK}"


def _ends_on_an_empty_key(line: str) -> bool:
    """The line's first key, followed by its separator, has nothing after it (``token:``)."""
    m = _KEYED.match(line)
    return bool(m) and not m.group("value").strip()


def _mask_lines(lines: list[str]) -> list[str]:
    masked, waiting = [], False                # waiting: the line before ended on an empty key
    for line in lines:
        if waiting:
            if _SAYS_NOTHING.fullmatch(line):
                masked.append(line)
                continue
            waiting = False
            alone = _ALONE.fullmatch(line)
            if alone:
                masked.append(f"{alone.group('head')}{MASK}{alone.group('tail')}")
                continue
        masked.append(_KEYED.sub(_mask_value, _OPTION.sub(_mask_option, line)))
        waiting = _ends_on_an_empty_key(line)
    return masked


def mask_output(text):
    r"""``text`` with every credential value and every shareable-link URL replaced by ``[masked]``;
    the rest kept as it is, byte for byte. Not a ``str`` (``None``): returned as it is.

    Each line is masked on its own, whatever ends it: ``\n``, ``\r\n`` or a lone ``\r``. A lone
    ``\r`` is NOT replaced: it stays where it was, and only ends the line before it for the mask. A
    caller that shows the text still gets the ``\r`` as it was (``outside()`` keeps it too)."""
    if not isinstance(text, str):
        return text
    pieces = _LINE_END.split(_SHAREABLE_URL.sub(MASK, text))
    pieces[::2] = _mask_lines(pieces[::2])     # the lines, not their ends
    return "".join(pieces)


def last_lines(text, n: int = 3) -> list[str]:
    """The last ``n`` non-blank lines of ``text``, whole (never a line cut in the middle), their
    trailing spaces dropped."""
    if not isinstance(text, str):
        return []
    lines = [line.rstrip() for line in text.splitlines() if line.strip()]
    return lines[-n:] if n > 0 else []
