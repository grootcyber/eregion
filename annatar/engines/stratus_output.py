r"""SRX1 (#2148): what a Stratus phase printed, masked before it leaves the sandbox or is shown.

Stratus logs on its standard output (``pkg/stratus/log`` and the standard library's ``log``, both
set to ``os.Stdout`` by the CLI's ``setupLogging``), one line per message, prefixed by the time
(``2006/01/02 15:04:05``). Some detonations log a credential they created that way — the shareable
link of a Bastion, its user name and its password — so the phase's output is masked at both ends:
in the detonator, before its response is written to the run's box (the secret does not leave the
sandbox), and on the bridge, before it is shown or put in a failed phase's error (defence in
depth: another executor, or a test, may supply the phase's output).

``mask_output`` is the one mask, pure: on each line whose key says a password, a passphrase, a
secret, a token, a key, a credential or a user name, followed by ``:`` or ``=``, the value becomes
``[masked]``; any shareable-link URL becomes ``[masked]`` wherever it stands. Everything else is kept
as it is — the warmup's line that names its resource group by its ARM path stays readable
(``engine._warmup_group``). A line ends at ``\n``, ``\r\n`` or a lone ``\r`` (SUR1, #2155): a value
after a carriage return is masked like any other, and every line end is kept as it was written.

SUR1 (#2155): the same mask covers what a target VM answers to Run Command, before the executor
shows its last 200 characters (``annatar/executors/azure_vm.py``, ``_run_shell``).

The limit: a mask by pattern only sees a secret whose key it knows. A secret printed bare, under a
key it does not recognise, or with a control sequence (an ANSI colour) between its key and the
separator, goes through (docs/design/modele-de-menace.md, the Stratus boundary). A type name that
ends in ``Credential`` (``DefaultAzureCredential: failed to acquire a token``) is not a key: the
error after it stays readable.
"""
from __future__ import annotations

import re

MASK = "[masked]"

# The key of a line that carries a credential: it ENDS with one of these words (``password``,
# ``admin_password``, ``adminPassword``, ``"client_secret"``…), right before its ``:`` or ``=``.
# ``credential`` only as a word of its own (``credential``, ``client_credential``, ``Credentials``):
# the SDK's type names (``DefaultAzureCredential: <its error>``) are not keys (SUR1).
_SECRET_KEY = (r"(?:pass(?:word|wd|phrase)|secret|token|api[ _-]?key|access[ _-]?key|private[ _-]?key"
               r"|(?<![a-z])credentials?"
               r"|user[ _-]?name|shareable[ _-]?(?:link[ _-]?)?url)")
# The head is lazy: the FIRST key on the line that says a credential, followed by its separator
# (an earlier ``15:04:05`` of the time prefix holds no such key, so it is skipped).
_KEYED = re.compile(rf"^(?P<head>[^\r\n]*?{_SECRET_KEY}[\"']?[ \t]*[:=])(?P<value>[^\r\n]*)$",
                    re.IGNORECASE | re.MULTILINE)
# A shareable-link URL, wherever it stands (``…/api/shareable-url/<token>``).
_SHAREABLE_URL = re.compile(r"\b[a-z][a-z0-9+.-]*://[^\s\"'<>]*shareable[^\s\"'<>]*", re.IGNORECASE)
# SUR1 (#2155): what ends a line — a carriage return too, alone or before ``\n``. Without it, a line
# that carries a ``\r`` escapes the mask (``_KEYED`` stops at the ``\r``, never at the line's end).
_LINE_END = re.compile(r"(\r\n|\r|\n)")


def _mask_value(m: re.Match) -> str:
    value = m.group("value")
    if not value.strip():
        return m.group(0)                      # a key with nothing after it: nothing to hide
    lead = value[:len(value) - len(value.lstrip())]
    return f"{m.group('head')}{lead}{MASK}"


def mask_output(text):
    r"""``text`` with every credential value and every shareable-link URL replaced by ``[masked]``;
    the rest kept as it is, byte for byte. Not a ``str`` (``None``): returned as it is.

    Each line is masked on its own, whatever ends it: ``\n``, ``\r\n`` or a lone ``\r``. A lone
    ``\r`` is NOT replaced: it stays where it was, and only ends the line before it for the mask. A
    caller that shows the text still gets the ``\r`` as it was (``outside()`` keeps it too)."""
    if not isinstance(text, str):
        return text
    pieces = _LINE_END.split(_SHAREABLE_URL.sub(MASK, text))
    pieces[::2] = [_KEYED.sub(_mask_value, line) for line in pieces[::2]]   # the lines, not their ends
    return "".join(pieces)


def last_lines(text, n: int = 3) -> list[str]:
    """The last ``n`` non-blank lines of ``text``, whole (never a line cut in the middle), their
    trailing spaces dropped."""
    if not isinstance(text, str):
        return []
    lines = [line.rstrip() for line in text.splitlines() if line.strip()]
    return lines[-n:] if n > 0 else []
