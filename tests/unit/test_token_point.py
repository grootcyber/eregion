"""IR1ci (#1495): glorfindel/token_point.py — does the VM's token point answer from here? Three verdicts:
silent (the connection's delay ran out: the host's DROP rule), reachable (it opened, or was refused), error
(any other failure: says nothing of the cut). Only silent lets anything start.

The socket is simulated: it opens, times out, is refused, or fails at once with a local error. No connection
is ever made, nothing reaches Azure.
"""
from __future__ import annotations

import errno

import pytest

from glorfindel import token_point as tp


class _Sock:
    def __init__(self, outcome):
        self.outcome, self.timeout, self.closed, self.to = outcome, None, False, None

    def settimeout(self, t):
        self.timeout = t

    def connect(self, addr):
        self.to = addr
        if isinstance(self.outcome, BaseException):
            raise self.outcome

    def close(self):
        self.closed = True


def _factory(outcome, made=None):
    def make():
        s = _Sock(outcome)
        if made is not None:
            made.append(s)
        return s
    return make


@pytest.mark.parametrize("outcome, verdict", [
    (TimeoutError(), tp.SILENT),                                    # the DROP rule's silence
    (None, tp.REACHABLE),                                            # it opened
    (ConnectionRefusedError(errno.ECONNREFUSED, "refused"), tp.REACHABLE),
    (OSError(errno.ENOBUFS, "no buffer space"), tp.ERROR),            # a local error, immediate
    (OSError(errno.ENETUNREACH, "network unreachable"), tp.ERROR),
    (OSError(errno.EHOSTUNREACH, "no route to host"), tp.ERROR),
    (PermissionError(errno.EPERM, "operation not permitted"), tp.ERROR),
], ids=["timeout", "opened", "refused", "enobufs", "netunreach", "hostunreach", "eperm"])
def test_the_probe_tells_silent_reachable_and_error_apart(outcome, verdict):
    """M9141: only a delay run out reads as the cut; an immediate local error never does."""
    made = []
    got, seen = tp.probe(sock_factory=_factory(outcome, made))
    assert got == verdict, seen
    [s] = made
    assert s.to == tp.POINT and s.timeout == tp.TIMEOUT_S and s.closed


def test_no_socket_is_an_error():
    def fail():
        raise OSError(errno.EMFILE, "too many open files")
    assert tp.probe(sock_factory=fail)[0] == tp.ERROR


@pytest.mark.parametrize("outcome, code", [(TimeoutError(), 0), (None, 3), (OSError(errno.ENOBUFS, "x"), 4)])
def test_probe_exits_0_3_or_4(outcome, code, capsys):
    assert tp.main(["probe"], sock_factory=_factory(outcome)) == code
    assert "token point 169.254.169.254" in capsys.readouterr().err


@pytest.mark.parametrize("outcome, code", [(None, 3), (OSError(errno.ENOBUFS, "x"), 4),
                                           (ConnectionRefusedError(), 3)])
def test_the_guard_never_runs_the_command_unless_silent(outcome, code):
    """M9142: whatever starts identity (not make imladris-identity-start: docker compose by hand, a restart),
    the executor runs only behind a silent point."""
    ran = []
    assert tp.main(["guard", "python", "-m", "x"], sock_factory=_factory(outcome),
                   execvp=lambda f, a: ran.append((f, a))) == code
    assert ran == []


def test_the_guard_runs_the_command_when_silent():
    ran = []
    tp.main(["guard", "python", "-m", "glorfindel.identity_executor", "/app/runs"],
            sock_factory=_factory(TimeoutError()), execvp=lambda f, a: ran.append((f, a)))
    assert ran == [("python", ["python", "-m", "glorfindel.identity_executor", "/app/runs"])]


@pytest.mark.parametrize("argv", [[], ["guard"], ["other"]])
def test_a_wrong_use_is_refused(argv):
    assert tp.main(argv, sock_factory=_factory(TimeoutError()), execvp=lambda f, a: None) == 2
