"""SRX1 (#2148): what a Stratus phase printed, masked before it leaves the sandbox or is shown.

Stratus logs on its standard output (``pkg/stratus/log`` and the standard library's ``log``, both
set to ``os.Stdout`` by the CLI's ``setupLogging``), one line per message, prefixed by the time
(``2006/01/02 15:04:05``). Some detonations log a credential they created that way — the shareable
link of a Bastion, its user name and its password — so the phase's output is masked at both ends:
in the detonator, before its response is written to the run's box (the secret does not leave the
sandbox), and on the bridge, before it is shown or put in a failed phase's error (defence in
depth: another executor, or a test, may supply the phase's output).

``mask_output`` is the one mask, pure: on each line whose key says a password, a secret, a token, a
key or a user name, followed by ``:`` or ``=``, the value becomes ``[masked]``; any shareable-link
URL becomes ``[masked]`` wherever it stands. Everything else is kept as it is — the warmup's line
that names its resource group by its ARM path stays readable (``engine._warmup_group``).

The limit: a mask by pattern only sees a secret whose key it knows. A secret printed bare, or under
a key it does not recognise, goes through (docs/design/modele-de-menace.md, the Stratus boundary).
"""
from __future__ import annotations

import re

MASK = "[masked]"

# The key of a line that carries a credential: it ENDS with one of these words (``password``,
# ``admin_password``, ``adminPassword``, ``"client_secret"``…), right before its ``:`` or ``=``.
_SECRET_KEY = (r"(?:pass(?:word|wd)|secret|token|api[ _-]?key|access[ _-]?key|private[ _-]?key"
               r"|user[ _-]?name|shareable[ _-]?(?:link[ _-]?)?url)")
# The head is lazy: the FIRST key on the line that says a credential, followed by its separator
# (an earlier ``15:04:05`` of the time prefix holds no such key, so it is skipped).
_KEYED = re.compile(rf"^(?P<head>[^\r\n]*?{_SECRET_KEY}[\"']?[ \t]*[:=])(?P<value>[^\r\n]*)$",
                    re.IGNORECASE | re.MULTILINE)
# A shareable-link URL, wherever it stands (``…/api/shareable-url/<token>``).
_SHAREABLE_URL = re.compile(r"\b[a-z][a-z0-9+.-]*://[^\s\"'<>]*shareable[^\s\"'<>]*", re.IGNORECASE)


def _mask_value(m: re.Match) -> str:
    value = m.group("value")
    if not value.strip():
        return m.group(0)                      # a key with nothing after it: nothing to hide
    lead = value[:len(value) - len(value.lstrip())]
    return f"{m.group('head')}{lead}{MASK}"


def mask_output(text):
    """``text`` with every credential value and every shareable-link URL replaced by ``[masked]``;
    the rest kept as it is. Not a ``str`` (``None``): returned as it is."""
    if not isinstance(text, str):
        return text
    return _KEYED.sub(_mask_value, _SHAREABLE_URL.sub(MASK, text))


def last_lines(text, n: int = 3) -> list[str]:
    """The last ``n`` non-blank lines of ``text``, whole (never a line cut in the middle), their
    trailing spaces dropped."""
    if not isinstance(text, str):
        return []
    lines = [line.rstrip() for line in text.splitlines() if line.strip()]
    return lines[-n:] if n > 0 else []
