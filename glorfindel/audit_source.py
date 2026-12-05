"""SEC-A3e (#1699): the source `audit` — what the audit channel's table finds, shown on a card as a hint,
never as a proof (docs/design/corroboration.md, §3.9, §6.1 ter, §7).

CR17 (01/12, measured on the bench): a local account without privilege makes a record arrive in
`EregionAudit_CL` that no column tells from a true one. So the table proves nothing:

- **in the verdict, the source covers no line** (`AuditSource.covers` is False): a declared `audit` source is
  skipped by the core (`corroboration._covering`), never `corroborated`, never a fact of B3a, never in the way
  of the proof by the flows. The verdict is the same with and without it, with and without a record;
- **on a card only**, `card_hint` reads the table once — one query, bounded (`TAKE` rows), on the VM the
  registry gave the detection, in a window of seconds around its instant — and returns what it found, said as
  a hint (« audit hint, not proof: … — it proves nothing »). It is called where a card is filed (the agent's
  `escalate_to_human`, the B3a floor's card, the compromise's card), never before an action nor to decide one,
  never in dry-run: the floor's and the compromise's cards read it after an action that ran alone, in the same
  cycle, with no effect on it. Nothing it returns changes the card's type, key, debit, action or mode: a field
  beside them. The account is compared only where the record names it (`ADD_USER`, `USER_LOGIN`); for sudo and
  the `identity` watch the hint says the account is not in the record. At `TAKE` rows (a brute force from the
  Internet, often), no hint.

The reading is strict (`glorfindel.audit_record`), by case of the detection:

| detection | record | matched on |
|---|---|---|
| sudo to root (T1548.003) | `USER_CMD res=success` | the command, the instant (2 s) — the account is not in the record: its uid is shown |
| the same, on an image declared without `USER_CMD` (`sudo_without_user_cmd: true`) | `SYSCALL` `key="root_command"` `success=yes` | **uid = euid = 0** (a setuid sets only the euid), a human auid, `exe` = the path of `COMMAND=`, the instant |
| an account created (T1136.001) | `ADD_USER res=success`, or the `SYSCALL` `key="identity"` of `/usr/sbin/useradd` (its write to the identity files, a watch: not its execve) | the account (`acct=`, ADD_USER only), the instant |
| B3a's login (T1110.001 marked `ssh-login-after-brute-force`) | `USER_LOGIN res=success` | the account, the address, the instant of the login |
| a brute force (T1110.001) | `USER_AUTH res=failed` | the address, counted in the window |

The table missing or unreadable (the channel off, a 403, no row), no source declared, no match: no hint, the
card as it was, and one line of diagnostic in the log — never an error.
"""
from __future__ import annotations

import logging
import re
from datetime import datetime, timedelta, timezone

from glorfindel import audit_record, kql, proof_source
from glorfindel.audit_record import number, untrusted

logger = logging.getLogger(__name__)

TOLERANCE_S = 2.0                   # the instant of the record to the detection's, at most (§3.4)
BRUTE_WINDOW_S = 900.0              # the failures of a brute force, read this far back
TAKE = 200                          # the query's bound: reached, the read says nothing (no hint)
VALUE_MAX = 64                      # what the table writes, cut to this on the card (as SEC-A3a's reasons)
SAID_MAX = 300
HUMAN_UID_MIN = 1000
UNSET = 4294967295
# The types each case reads — a subset of the channel's contract (infra/terraform/audit_channel.yaml, a test).
TYPES = {"sudo": ("USER_CMD",), "sudo_exec": ("SYSCALL",), "account": ("ADD_USER", "SYSCALL"),
         "login": ("USER_LOGIN",), "brute_force": ("USER_AUTH",)}
_NOT_PROOF = "it proves nothing (a local account can write this table, CR17); nothing runs on it"
_TABLE = re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,60}_CL")
_NEW_USER = re.compile(r"new user: name=([^,\s]{1,64}),")


class AuditSource:
    """The reader the core loads (proof_source rule 1): it covers no line — a hint is never a proof."""
    kind = "audit"

    def __init__(self, declaration: proof_source.Declaration):
        self.declaration = declaration

    def covers(self, claim) -> bool:
        return False

    def judge(self, resource_id, claims, context):
        return [proof_source.Finding("unknown", why="the audit is a hint, never a proof (CR17)") for _ in claims]


def source(declaration) -> AuditSource:
    return AuditSource(declaration)


# ── What a card shows ─────────────────────────────────────────────────────────────────────────────

def _shown(value) -> str:
    """A value of the table, as a card may show it: one line, printable, `VALUE_MAX` characters."""
    text = "".join(ch if ch.isprintable() else "?" for ch in str(value))
    return text[:VALUE_MAX]


def _iso(at: float) -> str:
    return datetime.fromtimestamp(at, tz=timezone.utc).isoformat(timespec="seconds")


def _row(signal: dict) -> dict:
    raw = signal.get("raw_signal") or {}
    for r in (raw.get("first_result_row"), raw.get("detected_data")):
        if isinstance(r, dict):
            return r
    return {}


def _instant(value) -> float | None:
    from glorfindel.correlation import instant
    at = instant(value) if value not in (None, "") else None
    return at.timestamp() if at else None


def _case(signal: dict, now: float) -> tuple[str, dict] | None:
    """The case of a detection the audit can say something of, and what it is matched on; None otherwise."""
    from glorfindel import expected_sudo
    from glorfindel.correlation import COMPROMISED, address
    row, ttp = _row(signal), signal.get("ttp")
    if ttp == "T1548.003":
        line = expected_sudo.parse(row.get("SyslogMessage"))
        at = _instant(row.get("TimeGenerated"))
        if line is None or not line.to_root or at is None or not line.command:
            return None
        return "sudo", {"at": at, "command": line.command, "account": line.account}
    if ttp == "T1136.001":
        m = _NEW_USER.search(str(row.get("SyslogMessage") or ""))
        at = _instant(row.get("TimeGenerated"))
        if m is None or at is None:
            return None
        return "account", {"at": at, "account": m.group(1)}
    if ttp == "T1110.001":
        ip = address(row.get("SourceIP"))
        if ip is None:
            return None
        if row.get("Correlation") == COMPROMISED:
            logins = [(str(x.get("account") or ""), _instant(x.get("at")))
                      for x in (row.get("SuccessfulLogins") or []) if isinstance(x, dict)]
            logins = [(a, t) for a, t in logins if a and t is not None]
            if logins:
                return "login", {"ip": ip, "logins": logins, "at": max(t for _, t in logins)}
            return None
        return "brute_force", {"ip": ip, "at": now}
    return None


# ── The strict match (§3.9) ───────────────────────────────────────────────────────────────────────

def _near(at: float, wanted: float) -> bool:
    return abs(at - wanted) <= TOLERANCE_S                   # M4539


def _account_is(rec: audit_record.Record, account: str) -> bool:
    return untrusted(rec.msg.get("acct")) == account         # M4538


def _addr_is(rec: audit_record.Record, ip) -> bool:
    from glorfindel.correlation import address
    return address(rec.msg.get("addr")) == ip                # M4537


def _root_exec(rec: audit_record.Record) -> bool:
    """sudo sets uid and euid to 0 before it runs the command; a setuid (`passwd`, `chsh`) sets the euid only."""
    return number(rec.outer.get("uid")) == 0 and number(rec.outer.get("euid")) == 0   # M4584


def _human(auid: int | None) -> bool:
    return auid is not None and HUMAN_UID_MIN <= auid != UNSET


def _same_command(cmd: str | None, command: str) -> bool:
    """sudo's `cmd=` (USER_CMD) against the line's `COMMAND=`: the same words, the program by its path or
    its name (sudo writes the command as it ran it, the line its full path)."""
    if not cmd:
        return False
    got, want = cmd.split(" "), command.split(" ")
    return (len(got) == len(want) and got[1:] == want[1:]
            and got[0] in (want[0], want[0].rsplit("/", 1)[-1]))


def _matches(case: str, w: dict, records: list[audit_record.Record], declared_exec: bool) -> tuple[str, list]:
    if case == "sudo":
        found = [r for r in records if r.type == "USER_CMD" and r.msg.get("res") == "success"
                 and _near(r.at, w["at"]) and _same_command(untrusted(r.msg.get("cmd")), w["command"])]
        if found or not declared_exec:
            return "USER_CMD", found
        path = w["command"].split(" ", 1)[0]
        return "SYSCALL", [r for r in records if r.type == "SYSCALL" and r.outer.get("success") == "yes"
                           and untrusted(r.outer.get("key")) == "root_command" and _root_exec(r)
                           and _human(number(r.outer.get("auid"))) and untrusted(r.outer.get("exe")) == path
                           and _near(r.at, w["at"])]
    if case == "account":
        added = [r for r in records if r.type == "ADD_USER" and r.msg.get("res") == "success"
                 and _account_is(r, w["account"]) and _near(r.at, w["at"])]
        if added:
            return "ADD_USER", added
        return "SYSCALL", [r for r in records if r.type == "SYSCALL" and r.outer.get("success") == "yes"
                           and untrusted(r.outer.get("key")) == "identity"
                           and untrusted(r.outer.get("exe")) == "/usr/sbin/useradd" and _near(r.at, w["at"])]
    if case == "login":
        return "USER_LOGIN", [r for r in records if r.type == "USER_LOGIN" and r.msg.get("res") == "success"
                              and _addr_is(r, w["ip"])
                              and any(_account_is(r, a) and _near(r.at, t) for a, t in w["logins"])]
    lo = w["at"] - BRUTE_WINDOW_S
    return "USER_AUTH", [r for r in records if r.type == "USER_AUTH" and r.msg.get("res") == "failed"
                         and _addr_is(r, w["ip"]) and lo <= r.at <= w["at"] + TOLERANCE_S]


def _said(case: str, rtype: str, found: list, w: dict) -> dict:
    last = found[-1]
    hint = {"case": case, "type": rtype, "records": len(found), "at": _iso(last.at)}
    if case == "sudo":
        who = number(last.outer.get("uid") if rtype == "USER_CMD" else last.outer.get("auid"))
        hint["uid"] = who if who is not None else -1
        what = (f"{rtype} {'res=success' if rtype == 'USER_CMD' else 'uid=euid=0'} by uid {hint['uid']}, "
                f"'{_shown(w['command'])}', the account not in the record")
    elif case == "account":
        hint["account"] = _shown(w["account"])
        what = (f"ADD_USER res=success for '{hint['account']}'" if rtype == "ADD_USER"
                else "SYSCALL of useradd on the identity files, the account not in the record")
    elif case == "login":
        hint["account"] = _shown(untrusted(last.msg.get("acct")) or "")
        what = f"USER_LOGIN res=success for '{hint['account']}' from {_shown(w['ip'])}"
    else:
        what = f"{len(found)} USER_AUTH res=failed from {_shown(w['ip'])}"
    said = f"audit hint, not proof: {what}, at {hint['at']} — {_NOT_PROOF}"
    hint["said"] = _shown_line(said)
    return hint


def _shown_line(text: str) -> str:
    return "".join(ch if ch.isprintable() else "?" for ch in text)[:SAID_MAX]


# ── The read ─────────────────────────────────────────────────────────────────────────────────────

def _declared(cfg):
    for decl in getattr(getattr(cfg, "corroboration", None), "sources", ()) or ():
        if getattr(decl, "kind", "") == "audit":
            return decl
    return None


def _workspace(signal: dict, cfg) -> str:
    raw = signal.get("raw_signal") or {}
    ws = raw.get("log_analytics_workspace_id") or (signal.get("context") or {}).get("workspace_id") or ""
    if not ws:
        ws = next((b.workspace_id for b in getattr(cfg, "monitoring_backends", ()) or ()
                   if getattr(b, "workspace_id", "")), "")
    return str(ws)


def query(table: str, resource_id: str, types: tuple[str, ...], lo: float, hi: float) -> str:
    """The one query of a card: the VM of the registry, the case's types read at the head of the line, the
    kernel's instant in [lo, hi] — `TimeGenerated` (the ingestion) only bounds the scan."""
    if not isinstance(table, str) or not _TABLE.fullmatch(table):
        raise kql.UnsafeValue("not the name of a custom table")
    since = datetime.fromtimestamp(lo, tz=timezone.utc) - timedelta(minutes=5)
    heads = ", ".join(kql.literal(t) for t in types)
    return (f"{table}\n"
            f"| where TimeGenerated >= datetime({since.strftime('%Y-%m-%dT%H:%M:%SZ')})\n"
            f"| where _ResourceId =~ {kql.literal(kql.resource_id(resource_id))}\n"
            f"| extend Type = extract(@\"^type=([A-Z_]+) msg=audit\\(\", 1, RawData),\n"
            f"         At = todouble(extract(@\"^type=[A-Z_]+ msg=audit\\(([0-9]+\\.[0-9]+):\", 1, RawData))\n"
            f"| where Type in ({heads}) and At between ({lo:.3f} .. {hi:.3f})\n"
            f"| project RawData\n"
            f"| take {TAKE}")


def card_hint(signal, *, cfg=None, run_query=None, now: datetime | None = None) -> dict | None:
    """The hint a card shows (one line, bounded), or None — never raises, never changes anything else."""
    try:
        return _hint(signal, cfg, run_query, now)
    except Exception as exc:
        logger.info("audit hint: not read (%s) — the card without a hint", type(exc).__name__)
        return None


def _hint(signal, cfg, run_query, now) -> dict | None:
    if not isinstance(signal, dict) or signal.get("event") != "detection":
        return None
    if (signal.get("context") or {}).get("attribution") == "unattributed":
        return None                     # the VM is an anchor the detection does not name: nothing to read
    t_now = (now or datetime.now(timezone.utc)).timestamp()
    got = _case(signal, t_now)
    if got is None:
        return None
    case, w = got
    if cfg is None:
        from glorfindel.config import load_glorfindel_config
        cfg = load_glorfindel_config()
    decl = _declared(cfg)
    if decl is None:
        logger.info("audit hint (%s): no audit source declared — the card without a hint", case)
        return None
    params = getattr(decl, "params", {}) or {}
    declared_exec = params.get("sudo_without_user_cmd") is True
    workspace = _workspace(signal, cfg)
    if not workspace:
        logger.info("audit hint (%s): no workspace — the card without a hint", case)
        return None
    types = TYPES[case] + (TYPES["sudo_exec"] if case == "sudo" and declared_exec else ())
    if case == "login":
        lo = min(t for _, t in w["logins"]) - TOLERANCE_S
        hi = max(t for _, t in w["logins"]) + TOLERANCE_S
    elif case == "brute_force":
        lo, hi = w["at"] - BRUTE_WINDOW_S, w["at"] + TOLERANCE_S
    else:
        lo, hi = w["at"] - TOLERANCE_S, w["at"] + TOLERANCE_S
    try:
        text = query(params.get("table") or "EregionAudit_CL", str(signal.get("resource_id") or ""), types, lo, hi)
    except kql.UnsafeValue:
        logger.info("audit hint (%s): the VM's resource id is not one — the card without a hint", case)
        return None
    if run_query is None:
        from glorfindel.enquiry.fixed import run_query
    rows = run_query(workspace, text)
    if rows is None:
        logger.info("audit hint (%s): the table could not be read (channel off, 403…) — the card without a hint",
                    case)
        return None
    if len(rows) >= TAKE:
        logger.info("audit hint (%s): %d records, the bound reached — the card without a hint", case, len(rows))
        return None
    records = [r for r in (audit_record.parse((row or {}).get("RawData")) for row in rows if isinstance(row, dict))
               if r is not None]
    rtype, found = _matches(case, w, records, declared_exec)
    if not found:
        logger.info("audit hint (%s): %d record(s) read, none matches — the card without a hint", case, len(rows))
        return None
    found.sort(key=lambda r: (r.at, r.serial))
    return _said(case, rtype, found, w)
