"""IR1ci (#1495; docs/design/reponse-identite.md, §9.3, the second lock): does the VM's token point answer
from here? Three answers, never two.

On Imladris, the instance's metadata point (IMDS, 169.254.169.254) gives a token of the VM's managed
identity — the watch's, in the real tenant. The identity executor runs on a network the host's
``DOCKER-USER`` rule cuts from it (docker-compose.yml, ``notoken``; the rule comes with IR1cj, #1502), a
rule that DROPs: a connection then waits, and its delay runs out. So:

- **silent** — the connection's delay ran out (``TimeoutError``): what the DROP rule gives. Its reach,
  said: a token point down for the length of the delay would read the same; the rule's own proof on the
  host (IR1cj) and the executor's contract at its start (IR1cf) are what close that;
- **reachable** — the connection opened, or was refused (``ECONNREFUSED``: something on the way
  answered): no cut;
- **error** — any other failure, immediate (no route, ``ENOBUFS``, a local refusal, no socket): the probe
  says nothing of the cut, so nothing may start on it.

Only *silent* lets anything start. Two uses:

    python -m glorfindel.token_point probe            # exit 0 silent, 3 reachable, 4 error
    python -m glorfindel.token_point guard CMD ARG…   # CMD run (exec) only when silent; else exit 3 or 4

``make imladris-identity-start`` runs ``probe`` from a throwaway container on ``notoken`` before it starts
identity (infra/glorfindel-host/identity_host.sh); the identity service's command is ``guard`` in front of
the executor (docker-compose.yml): started by another way than the script, it refuses all the same.
Nothing here reaches Azure: a TCP connection opened, closed, never a request sent.
"""
from __future__ import annotations

import errno
import os
import socket
import sys

POINT = ("169.254.169.254", 80)
TIMEOUT_S = 3.0
SILENT, REACHABLE, ERROR = "silent", "reachable", "error"
EXIT = {SILENT: 0, REACHABLE: 3, ERROR: 4}


def probe(timeout: float = TIMEOUT_S, sock_factory=None) -> tuple[str, str]:
    """(silent | reachable | error, what was seen)."""
    factory = sock_factory or (lambda: socket.socket(socket.AF_INET, socket.SOCK_STREAM))
    try:
        sock = factory()
    except OSError as e:
        return ERROR, f"no socket: {errno.errorcode.get(e.errno, e.errno)}"
    try:
        sock.settimeout(timeout)
        try:
            sock.connect(POINT)
        except TimeoutError:
            return SILENT, f"no answer within {timeout:g} s (the DROP rule's silence)"
        except ConnectionRefusedError:
            return REACHABLE, "refused: something on the way answered"
        except OSError as e:
            return ERROR, f"an error that says nothing of the cut: {errno.errorcode.get(e.errno, e.errno)}"
        return REACHABLE, "the connection opened"
    finally:
        try:
            sock.close()
        except OSError:
            pass


def _say(verdict: str, seen: str) -> None:
    if verdict == SILENT:
        print(f"token point {POINT[0]}: silent — {seen}", file=sys.stderr)
    elif verdict == REACHABLE:
        print(f"token point {POINT[0]}: REACHABLE — {seen}: the VM's identity (the watch's, in the real tenant) "
              "would be within reach; nothing starts (the host's DOCKER-USER rule, IR1cj)", file=sys.stderr)
    else:
        print(f"token point {POINT[0]}: probe error — {seen}; nothing starts", file=sys.stderr)


def main(argv: list[str], sock_factory=None, execvp=None) -> int:
    if not argv or argv[0] not in ("probe", "guard") or (argv[0] == "guard" and len(argv) < 2):
        print("usage: python -m glorfindel.token_point probe | guard CMD [ARG…]", file=sys.stderr)
        return 2
    verdict, seen = probe(sock_factory=sock_factory)
    _say(verdict, seen)
    if verdict != SILENT or argv[0] == "probe":
        return EXIT[verdict]
    (execvp or os.execvp)(argv[1], argv[1:])
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
