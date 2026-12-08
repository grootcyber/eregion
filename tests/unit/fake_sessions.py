"""The sessions a VM holds open, in the in-memory Azure (ISO6, #1535; tests/unit/fake_azure.py).

What a deny rule does to a connection, measured on the bench on 08/12/2026 (a VM of the bench in
`non_disruptive`, an address blocked by hand from the CLI, the block verified): the new connections from
that address refused 6 times out of 6 (a timeout), from 90 s to 7 min 46 s after the block; a session already
open — one that writes, one idle under sshd's keepalive of 120 s — intact more than 9 min after it. Azure's
documentation says the same: a new rule applies to new flows. So, here:

- a connection is judged by the NSGs when it opens (`connect`), as `fake_azure.open_flows` reads them: the
  probe of its way in, its address and its port; refused, nothing opens (the bench's timeout);
- once open, no rule closes it — not a block, not the quarantine NSG (L7, measured 2026-10-05) —; only a
  `ss -K` in the VM does, through Run Command: the isolation's drain (`drain_connections`), a block's cut
  (ISO6b, `block_drain.drain_blocked_ip`). `ran` plays the two lines both write — the cut, then the count
  of what its filter still names — each with its own filter, as `ss` reads it;
- the VM's own links, which no NSG judges — its agent's to the WireServer and to IMDS, a local service's on
  the loopback — are opened by the test (`own_links`): a drain leaves them (`isolation._DRAIN_FILTER`);
- a VM deleted, or deallocated, holds none (`held`).

`ss`'s filter, as the fake reads it: `dst <address>`, `dst <prefix>`, `dst [<IPv6>]`, `sport = :<port>`,
joined by `and`, `or`, `not` and parentheses — the grammar the code writes; two conditions side by side
are an `and`, as `ss` reads them (its `ssfilter.y`: `exprlist expr`); any other word is `ss`'s error (the
cut cuts nothing, the count prints `error`). `and` and `or` are of one rank, read from left to right, as
`ss` reads them (`exprlist '|' expr`, `exprlist '&' expr`; measured on iproute2 6.1.0: `A or B and C` is
`(A or B) and C`) — `not` binds its one condition. `dst` names the session's remote end as the VM's socket
writes it: an IPv4 peer on an IPv4 socket as `a.b.c.d` (`form` "v4"), on a dual-stack socket as
`::ffff:a.b.c.d` ("mapped"). The fake reads it strictly: `dst a.b.c.d` names the first form alone and
`dst [::ffff:a.b.c.d]` the second alone. Measured locally (iproute2 6.1.0, the loopback, no Azure), `ss`
is looser: `dst a.b.c.d` names the dual-stack socket too (`not dst 127.0.0.0/8` leaves a mapped loopback),
`dst [::ffff:a.b.c.d]` never an IPv4 socket — the `ss` of the VM's image is to confirm at ISO6's second
pass. The code's filter names both forms, so either reading holds it; the strict one is the harder for a
cut (a form forgotten is caught) and for a drain (a mapped loopback is cut here, left on the VM).
`sport` is the session's local port (the port the VM took the session on).

A Run Command held running (`hold_run_commands`, DRN1) cuts at its submission, its count read then: the
fake does not wait for its end.
"""
from __future__ import annotations

import ipaddress
import re
import shlex

from .fake_azure import key, open_flows

_KILL = re.compile(r"^ss -K state established(?: ('[^']*'))? >/dev/null 2>&1$")
_COUNT = re.compile(r"ss -Htn state established(?: ('[^']*'))? 2>/dev/null\);.*glorfindel-drain-remaining=")


def _world(az) -> dict:
    return {"nsgs": az.nsgs, "nics": az.nics, "subnets": az.subnets, "vms": az.vms}


def held(az, vm: str) -> list[dict]:
    """The sessions the VM holds open now: none once it is deleted (a VM of the same name made since holds
    its own), deallocated or stopped."""
    v = az.vms.get(key(vm))
    kept = az.sessions.get(key(vm))
    if v is None or kept is None or kept[0] is not v or v.get("power", "running") != "running":
        return []
    return kept[1]


def connect(az, vm: str, peer: str, port: int = 22, form: str = "v4") -> dict | None:
    """`peer` opens a TCP session to the VM on `port`: open when the NSGs let its way in through now (one of
    the VM's addresses reached), else refused (None)."""
    v = az.vms.get(key(vm))
    if v is None or v.get("power", "running") != "running":
        return None
    if not open_flows(_world(az), vm, (("in", peer, port),)):
        return None
    if az.sessions.get(key(vm), (None,))[0] is not v:
        az.sessions[key(vm)] = (v, [])
    az.opened += 1
    session = {"n": az.opened, "peer": peer, "form": form, "lport": port}
    az.sessions[key(vm)][1].append(session)
    return session


OWN_LINKS = (("168.63.129.16", "v4"), ("169.254.169.254", "v4"), ("127.0.0.1", "v4"), ("::1", "v6"))


def own_links(az, vm: str) -> list[dict]:
    """The sessions the VM opens itself and no NSG judges: its agent's to the WireServer (168.63.129.16, the
    link Run Command comes through), to IMDS (169.254.169.254) — platform addresses, let through by a deny-all
    (measured, fake_azure._PLATFORM) —, and a local service's on the loopback. A drain must leave them."""
    v = az.vms.get(key(vm))
    if v is None or v.get("power", "running") != "running":
        return []
    if az.sessions.get(key(vm), (None,))[0] is not v:
        az.sessions[key(vm)] = (v, [])
    out = []
    for peer, form in OWN_LINKS:
        az.opened += 1
        out.append({"n": az.opened, "peer": peer, "form": form, "lport": 40000 + az.opened})
    az.sessions[key(vm)][1].extend(out)
    return out


def written(session: dict) -> ipaddress.IPv4Address | ipaddress.IPv6Address:
    """The session's remote end as the VM's socket writes it (`form`)."""
    addr = ipaddress.ip_address(session["peer"])
    if session["form"] == "mapped" and addr.version == 4:
        return ipaddress.IPv6Address(f"::ffff:{addr}")
    return addr


def _tokens(text: str) -> list[str]:
    return re.findall(r"\(|\)|[^\s()]+", text)


def _match(tokens: list[str], session: dict) -> bool:
    """Whether the filter names the session; ValueError on a word `ss` would refuse."""
    at = [0]

    def peek():
        return tokens[at[0]] if at[0] < len(tokens) else None

    def take():
        if at[0] >= len(tokens):
            raise ValueError("the filter ends too soon")
        at[0] += 1
        return tokens[at[0] - 1]

    def joined() -> bool:
        """`ss`'s exprlist: `and`, `or` and two conditions side by side (an `and`), of one rank, read from left
        to right — `A or B and C` is `(A or B) and C`."""
        out = one()
        while peek() is not None and peek() != ")":
            word = peek()
            if word in ("and", "or"):
                take()
            then = one()
            out = (out or then) if word == "or" else (out and then)
        return out

    def one() -> bool:
        word = take()
        if word == "not":
            return not one()
        if word == "(":
            out = joined()
            if take() != ")":
                raise ValueError("an unclosed parenthesis")
            return out
        if word == "dst":
            net = ipaddress.ip_network(take().replace("[", "").replace("]", ""), strict=False)
            addr = written(session)
            return addr.version == net.version and addr in net
        if word == "sport" and take() == "=":
            port = take()
            if not port.startswith(":"):
                raise ValueError(f"a port as `ss` does not read it: {port!r}")
            return int(port[1:]) == session["lport"]
        raise ValueError(f"a word `ss` does not read: {word!r}")

    if not tokens:
        return True
    out = joined()
    if peek() is not None:
        raise ValueError(f"a word after the filter: {peek()!r}")
    return out


def _named(quoted: str | None, sessions: list[dict]) -> list[dict]:
    tokens = _tokens(shlex.split(quoted)[0]) if quoted else []
    _match(tokens, {"peer": "0.0.0.0", "form": "v4", "lport": 0})     # `ss` refuses a bad filter, sessions or not
    return [s for s in sessions if _match(tokens, s)]


def ran(az, v: dict, script: list[str]) -> str | None:
    """A session drain's Run Command on the VM `v` (its cut, then its count): what the guest prints, the
    sessions its cut names closed. None when the script is no drain (the fake answers as before)."""
    kill = next((m for line in script if (m := _KILL.match(line))), None)
    count = next((m for line in script if (m := _COUNT.search(line))), None)
    if kill is None and count is None:
        return None
    sessions = held(az, v["id"])
    if kill is not None:
        try:
            gone = {s["n"] for s in _named(kill.group(1), sessions)}
        except ValueError:
            gone = set()                       # `ss` refused its filter: nothing cut (its error to /dev/null)
        sessions[:] = [s for s in sessions if s["n"] not in gone]
    if count is None:
        return ""
    try:
        return f"glorfindel-drain-remaining={len(_named(count.group(1), sessions))}"
    except ValueError:
        return "glorfindel-drain-remaining=error"
