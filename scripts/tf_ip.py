#!/usr/bin/env python3
"""The public IP of Orodruin or Imladris, read from Terraform state, or why not (OI4, #586).

    python3 scripts/tf_ip.py <orodruin|imladris> [--quiet] <terraform command...>

The Makefile reads both addresses here, and nowhere else (ORO_IP, HOST_IP, ORO_WATCH_IP,
PAIR_SSH). It runs ``<terraform command...> output -no-color -raw public_ip``: an IPv4 is
printed on stdout, exit 0. Otherwise stdout stays empty — every recipe that talks to the VM
refuses an empty address before any ssh, ssh-keyscan or scp — and one line on stderr says the
cause (terraform's own error, summarised to one line, without subscription identifiers) and the gesture.
Before OI4, the error went to /dev/null and the operator saw ``ssh orodruin@`` and « Could not
resolve hostname », or ``orodruin-start`` waiting two minutes for an ssh-keyscan with no host.

Both public IPs are Static (infra/orodruin/main.tf, infra/glorfindel-host/main.tf): they read
with the VM stopped or deallocated. An empty output is therefore never « the VM is stopped »:
it is a state that does not carry the address.

--quiet: the same reading, nothing on stderr (a value that may be legitimately absent, said
elsewhere). Python standard library only: the Makefile runs it with python3, before any venv.
"""

from __future__ import annotations

import ipaddress
import re
import subprocess
import sys

# Exit codes, one per case: the Makefile only reads stdout, tests and mutants read these.
OK = 0
USAGE = 2
EMPTY = 3          # output present but empty or null
NOT_INITIALISED = 4  # plugins, lock file or backend not installed on this station
NO_STATE = 5       # no state here: no outputs at all
UNKNOWN_OUTPUT = 6  # the state has outputs, but not public_ip
NO_TERRAFORM = 7   # terraform not on PATH
OTHER = 8          # any other error: its first line
NOT_IPV4 = 9       # terraform answered (exit 0), but not an IPv4 address: an IPv6, a typo, a stray line

TIMEOUT_S = 60
MAX_CAUSE = 160

HOSTS = {
    "orodruin": ("Orodruin", "infra/orodruin", "orodruin"),
    "imladris": ("Imladris", "infra/glorfindel-host", "imladris"),
}

# Errors that `terraform init` repairs, as terraform words them (1.5 to 1.14): their titles, and its own
# instruction, quoted (« run "terraform init" »). Never « terraform init » alone: an error that only
# mentions it (a path, a log line) is not said to be repaired by it.
_INIT_MARKERS = (
    "required plugins are not installed",
    "inconsistent dependency lock file",
    "backend initialization required",
    "backend configuration changed",
    "plugin reinitialization required",
    "module not installed",
    "missing required provider",
    "run \"terraform init\"",
)
_NO_STATE_MARKERS = ("no outputs found",)
_EMPTY_MARKERS = ("unsupported value for raw output",)
_UNKNOWN_RE = re.compile(r'output "[^"]*" not found', re.IGNORECASE)

_BOX = re.compile(r"[│╷╵─]")
_GUID = re.compile(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}")
_ARM_ID = re.compile(r"/subscriptions/\S+", re.IGNORECASE)


def scrub(text: str) -> str:
    """No subscription identifier leaves: subscription paths and GUIDs masked, terraform's box drawing gone."""
    text = _ARM_ID.sub("/subscriptions/…", text)
    return _GUID.sub("<id>", text)


def first_line(text: str) -> str:
    """The first meaningful line of terraform's output, one line, bounded, scrubbed."""
    for raw in text.splitlines():
        line = _BOX.sub("", raw).strip()
        if line.lower().startswith(("error:", "warning:")):
            line = line.split(":", 1)[1].strip()
        if line:
            line = scrub(line)
            return line if len(line) <= MAX_CAUSE else line[: MAX_CAUSE - 1] + "…"
    return ""


def is_ipv4(text: str) -> bool:
    try:
        return isinstance(ipaddress.ip_address(text), ipaddress.IPv4Address)
    except ValueError:
        return False


def classify(rc: int, out: str, err: str) -> int:
    """The case, from terraform's exit code and both streams (warnings go to either)."""
    value = out.strip()
    if rc == 0 and is_ipv4(value):
        return OK
    both = f"{err}\n{out}".lower()
    if any(m in both for m in _INIT_MARKERS):
        return NOT_INITIALISED
    if _UNKNOWN_RE.search(both):
        return UNKNOWN_OUTPUT
    if any(m in both for m in _NO_STATE_MARKERS):
        return NO_STATE
    if any(m in both for m in _EMPTY_MARKERS):
        return EMPTY
    if rc == 0:
        return NOT_IPV4 if value else EMPTY
    return OTHER


def message(case: int, host: str, cause: str) -> str:
    """One line: what does not read, why, and the gesture."""
    name, module, target = HOSTS[host]
    head = f"✗ the address of {name} does not read (terraform output public_ip, {module})"
    if case == NOT_INITIALISED:
        why = cause or "terraform is not initialised here"
        return f"{head}: {why}. Run make {target}-init on this station (a provider was added or updated), then again."
    if case == NO_STATE:
        return (f"{head}: no state on this station ({module}/terraform.tfstate has no outputs): "
                f"{name} is not deployed, or was deployed from another station. make {target}-up to deploy it.")
    if case == UNKNOWN_OUTPUT:
        return (f"{head}: the state has no output public_ip (applied by an older version of the module). "
                f"make {target}-plan, then make {target}-up.")
    if case == EMPTY:
        return (f"{head}: the output is empty. Its public IP is static (it reads with the VM stopped): "
                f"the state does not carry it. make {target}-plan, then make {target}-up.")
    if case == NOT_IPV4:
        return (f"{head}: the output is not an IPv4 address ({cause or 'unreadable'}): nothing is sent to it. "
                f"make {target}-plan, then make {target}-up.")
    if case == NO_TERRAFORM:
        return f"{head}: terraform is not installed or not on PATH."
    return f"{head}: {cause or 'terraform failed without a message'}."


def read(host: str, cmd: list[str]) -> tuple[int, str, str]:
    """(case, ip, the line for stderr)."""
    try:
        proc = subprocess.run(
            [*cmd, "output", "-no-color", "-raw", "public_ip"],
            capture_output=True, text=True, timeout=TIMEOUT_S, check=False,
        )
    except FileNotFoundError:
        return NO_TERRAFORM, "", message(NO_TERRAFORM, host, "")
    except subprocess.TimeoutExpired:
        return OTHER, "", message(OTHER, host, f"terraform output did not answer in {TIMEOUT_S} s")
    case = classify(proc.returncode, proc.stdout, proc.stderr)
    if case == OK:
        return OK, proc.stdout.strip(), ""
    if case == NOT_IPV4:
        cause = first_line(proc.stdout)         # what it answered instead, scrubbed and bounded
    else:
        cause = first_line(proc.stderr) or first_line(proc.stdout)
    return case, "", message(case, host, cause)


def main(argv: list[str]) -> int:
    args = list(argv)
    if not args or args[0] not in HOSTS:
        print("usage: tf_ip.py <orodruin|imladris> [--quiet] <terraform command...>", file=sys.stderr)
        return USAGE
    host = args.pop(0)
    quiet = bool(args) and args[0] == "--quiet"
    if quiet:
        args.pop(0)
    if not args:
        print("usage: tf_ip.py <orodruin|imladris> [--quiet] <terraform command...>", file=sys.stderr)
        return USAGE
    case, ip, line = read(host, args)
    if case == OK:
        print(ip)
    elif not quiet:
        print(line, file=sys.stderr)
    return case


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
