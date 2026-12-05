"""What the shared core writes to a terminal, and how text from outside is said there (SEC-Fb, #855).

The core prints during a run — the exercise channel's pulls and publications, an exercise window
refused, Orodruin's journal and verdict, the request's runner, the drill of the week, the watch's
return channel — and its command lines print on the operator's machine. What those lines quote can
come from outside: an exception (what the storage, Azure, Graph, a file or a library said), a reason
read again from a window, a request or a channel, a blob's or a file's name, a resource id. A
terminal control in that text (`ESC [ …`, a one-byte CSI `0x9b`, a carriage return that writes over
the line) reaches the operator's terminal as it is: it is obeyed, never seen.

The core prints with Python's `print`, which reads no markup: there, a value is said `literal` — its
control characters shown (`\\x1b`), its brackets kept as they are. A caller that hands the core's
words to Rich (a `say` it passes in, as the watch does with the runs channel) escapes the markup on
its side; `outside` is the whole contract for such a sink — the control characters shown and the
markup escaped — the same as Glorfindel's and Annatar's own (`glorfindel/terminal.py`,
`annatar/console.py`), which the core never imports (D1).

Never a guard: what is decided, written or refused stays as it was; only the text printed changes.
"""
from __future__ import annotations

import re

# The C0 controls but tab and newline (a carriage return writes over the line: shown), DEL, and the
# C1 controls (0x9b is a one-byte CSI).
_CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f-\x9f]")


def _text(value: object) -> str:
    """`value` as text, never an error: a value whose `str()` raises (an exception from a library
    that cannot say itself) is said by its type, `<TypeName: unprintable>` — the line is printed,
    the gesture goes on (never more disruptive)."""
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    try:
        return str(value)
    except Exception:
        try:
            name = type(value).__name__
            name = name if isinstance(name, str) else "object"
        except Exception:
            name = "object"
        return f"<{name}: unprintable>"


def literal(value: object) -> str:
    """`value` as text a plain `print` may write: its control characters shown (`\\x1b`), never
    obeyed — its brackets kept, `print` reads no markup. Never raises: a value that cannot be said
    is said by its type (`_text`), and that too has its controls shown."""
    return _CONTROL.sub(lambda m: f"\\x{ord(m.group()):02x}", _text(value))


def outside(value: object) -> str:
    """`value` as text a Rich sink may print: its control characters shown, its markup escaped.
    Never raises, as `literal`. Rich is imported here, never with the module: eregion_core's import
    (its store guard) stays light."""
    from rich.markup import escape
    return escape(literal(value))
