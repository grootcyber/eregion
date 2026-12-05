"""SEC-A3e (#1699): one record of the audit channel's table (`EregionAudit_CL`, `RawData`), read strictly
(docs/design/corroboration.md, §3.9) — pure, no query, nothing written.

The kernel's form: `type=<T> msg=audit(<seconds>.<ms>:<serial>): ` and then `name=value` fields. A record
written by a program (`USER_AUTH`, `USER_LOGIN`, `USER_CMD`, `ADD_USER`) holds its own fields inside
`msg='…'` (`acct=`, `addr=`, `exe=`, `cmd=`, `res=`); the kernel's (`pid`, `uid`, `auid`, `ses`) are outside.
An untrusted value (an account, a path, a command) is quoted, or in hex when it holds a space, a quote, a
control character or a byte above 0x7e (audit_log_untrustedstring) — so a value never carries a space.

What makes the reading strict:
- a field is a `name=value` token at its place, never a substring of the line: a file named `addr=…`, an
  account `addr=…`, a `comm` chosen, an argument that imitates a field are values, not fields (M4537);
- nothing is read after the separator of the enriched part (0x1d, or `#035` once escaped): the enriched
  names (`AUID="alice"`) are what auditd resolved, never what the kernel wrote (M4585);
- a line break, a token that is no field, a field written twice: the record is not read at all.

This is never a proof (CR17, 01/12): a local account can make a record arrive in the table that no column
tells from a true one. What this module reads is shown on a card as a hint, nothing more.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from types import MappingProxyType
from typing import Mapping

# The separator of the enriched part (`log_format = ENRICHED`): the byte, or its escape once written to
# a file by a forwarder (`#035`).
ENRICHED = ("\x1d", "#035")
RAW_MAX = 8192
_HEADER = re.compile(r"type=([A-Z_]{1,32}) msg=audit\(([0-9]{1,12})\.([0-9]{1,6}):([0-9]{1,12})\): ?")
_KEY = re.compile(r"[A-Za-z_][A-Za-z0-9_-]{0,31}=")


@dataclass(frozen=True)
class Record:
    type: str
    at: float                           # the kernel's instant, in seconds since the epoch
    serial: int
    outer: Mapping[str, str]            # the kernel's fields, as written (quotes kept)
    msg: Mapping[str, str]              # the fields inside `msg='…'`, as written
    line: str                           # the raw part, the enriched part cut off


def raw_part(raw: str) -> str:
    """The raw part of a record: everything before the enriched part's separator."""
    for sep in ENRICHED:
        i = raw.find(sep)
        if i >= 0:
            raw = raw[:i]                           # M4585
    return raw


def _tokens(text: str, inner: bool) -> tuple[dict[str, str], int] | None:
    """The `name=value` fields of `text`, up to its end — or, `inner`, up to the `'` that closes `msg='…'`
    (returned with the index past it). A bare word (`op=adding user`) is skipped; a token that starts as a
    field and is not one, a field written twice, an unclosed quote: None."""
    out: dict[str, str] = {}
    i, n = 0, len(text)
    stop = " '" if inner else " "
    while i < n:
        if text[i] == " ":
            i += 1
            continue
        if inner and text[i] == "'":
            return out, i + 1
        m = _KEY.match(text, i)
        if m is None:                   # a bare word: skipped, never read
            j = i
            while j < n and text[j] not in stop:
                j += 1
            i = j
            continue
        name = m.group(0)[:-1]
        i = m.end()
        if i < n and text[i] == '"':
            j = text.find('"', i + 1)
            if j < 0:
                return None
            value, i = text[i:j + 1], j + 1
        elif i < n and text[i] == "'" and not inner and name == "msg":
            got = _tokens(text[i + 1:], inner=True)
            if got is None:
                return None
            inside, used = got
            value, i = "", i + 1 + used
            if "msg" in out:
                return None
            out["msg"] = value
            out["\0msg"] = inside           # kept apart, read through Record.msg only
            continue
        else:
            j = i
            while j < n and text[j] not in stop:
                j += 1
            value, i = text[i:j], j
        if i < n and text[i] not in stop:
            return None
        if name in out:
            return None
        out[name] = value
    if inner:
        return None                     # `msg='…` never closed
    return out, n


def parse(raw) -> Record | None:
    """One record, its raw part read strictly; None when it cannot be read whole."""
    if not isinstance(raw, str) or len(raw) > RAW_MAX:
        return None
    line = raw_part(raw).rstrip(" ")
    if "\n" in line or "\r" in line:
        return None
    m = _HEADER.match(line)
    if m is None:
        return None
    got = _tokens(line[m.end():], inner=False)
    if got is None:
        return None
    fields = got[0]
    if "msg" in fields and "\0msg" not in fields:      # a `msg=` that is no `msg='…'`: not read
        return None
    inside = fields.pop("\0msg", {})
    fields.pop("msg", None)
    return Record(type=m.group(1), at=float(f"{m.group(2)}.{m.group(3)}"), serial=int(m.group(4)),
                  outer=MappingProxyType(fields), msg=MappingProxyType(dict(inside)), line=line)


def untrusted(value: str | None) -> str | None:
    """An untrusted value as the kernel wrote it: quoted, its text; in hex, decoded (UTF-8); anything
    else (`(null)`, `?`, a bare word) None."""
    if value is None:
        return None
    if len(value) >= 2 and value[0] == value[-1] == '"':
        return value[1:-1]
    if re.fullmatch(r"(?:[0-9A-F]{2})+", value):
        try:
            return bytes.fromhex(value).decode("utf-8")
        except UnicodeDecodeError:
            return None
    return None


def number(value: str | None) -> int | None:
    """A field's number: ASCII digits only, 10 at most (as `auditd._number`)."""
    return int(value) if value is not None and re.fullmatch(r"[0-9]{1,10}", value) else None
