"""Entra ID as a detection source (C2): its audit and sign-in logs, read from the same Log
Analytics workspace as Perf, Syslog and AzureActivity. Detection only.

A row says who (`ActorName`, `ActorId`, `ActorAppId`, `ActorIp`) did what (`EntraOperation`)
to which identity (`TargetName`, `TargetId`, `TargetType`). The RulePoller gives each one its
card; `decide` builds the decision by code, without the model (`_identity_decision`,
glorfindel/agent.py): an escalation `identity_change`, its steps (who, what, how to revoke),
no action — never an autonomous one on an identity (`revoke_service_principal` does not
exist).

The columns a shipped rule projects (glorfindel/rules/azure/detection_rules.yaml), whatever
the table it reads:
  - `EntraKind`: `credential` (T1098.001), `consent` (T1528), `role` (T1098.003),
    `signin` (an unusual sign-in of a service principal);
  - `EventId`: what makes the finding one across polls (its CorrelationId and target; for a
    sign-in, the service principal and the address) — the RulePoller's dedup;
  - `Result`, `RoleName`, `Permissions`, `AdminConsent`, `AppOnly`, `CredentialAdded`, `Location`,
    `SignIns`, `BaselineSignIns`, `BaselineDays`: what the thresholds and the card read.

What this adapter does before the rows leave it — the thresholds a rule's query cannot hold
alone, in code, so they are tested on fake logs:
  - a failed operation is not a finding (`Result` other than success);
  - a role is a finding only when it is privileged (`PRIVILEGED_ROLES`; a role whose name
    the row does not give is kept: never silenced for want of a column);
  - a sign-in is unusual only for a service principal with a history: seen on at least
    `MIN_BASELINE_DAYS` days of the baseline (the query: 14 days, the last hour left out),
    and from an address never seen in it — a new service principal, or the first days
    after the diagnostic setting, would otherwise flood.
And the marks, never a drop: `GlorfindelIdentity` (Glorfindel's identity is the actor —
it never writes in Entra ID, and its sign-in from a new address is its credential used
elsewhere), `GlorfindelManaged` (the target is Glorfindel's identity — a credential added
there gives its rights to someone else —, or the client of a consent, `ClientId` outside
« Consent to application »: IR1f, `target_ids`). Both critical. **No row is dropped under
Glorfindel's identity**: unlike the Activity Log (AL1), Glorfindel makes no write here; its
usual sign-ins are left out by the baseline, as anyone's. Its identity is read as AL1 reads
it (AZURE_CLIENT_ID, GLORFINDEL_OWN_CALLERS, its token) — but its token's ids only when the
token is an application's (`app_identities`): under `az login` the token's oid is the
operator's, and every action of that administrator would read as Glorfindel's stolen
credential. Its application's object id, the target of a credential added to its
registration, is not in its token: add it to GLORFINDEL_OWN_CALLERS.

One set-aside, counted, never silent (MID1, #981; entra_msi.py, `set_aside`, called by the RulePoller
on the shipped `entra-credential-added` only): the certificate Azure puts on a managed identity it
creates — « Add service principal » on a ServicePrincipal, by the tenant's « Managed Service Identity »
principal known by its object id (EREGION_ENTRA_MSI_ACTOR_ID, never by its name), every credential an
AsymmetricX509Cert of usage Verify. The marks come first: a row marked as Glorfindel's stays a card.

One judgment, by the code (IR1d, #1651; entra_receipts.py, `judge_writes`, called by the RulePoller on the
bench's `entra-identity-write-dir-tenant` only): a write made under identity's application (the identity
executor, EREGION_IDENTITY_EXECUTOR_CLIENT_ID) with no signed receipt of its own stays, marked
`GlorfindelUnreceipted` (its reason): a critical card, `EntraKind` `executor_write`, no verb in its plan.
With its right receipt, nothing; another application's write, set aside, counted.

Entra's logs reach the workspace only through a diagnostic setting of the TENANT (not of the
subscription): AuditLogs, ServicePrincipalSignInLogs — infra/terraform/entra_logs.tf proposes
it, disabled. Hypotheses to measure on the bench: the tables and columns, the latency (minutes,
sometimes more), and the licence (sign-in logs in a workspace: Entra ID P1 or P2).
"""
from __future__ import annotations

import logging

from glorfindel.providers.azure.activity import AzureActivityDetector
from glorfindel.providers.azure.monitor import AzureMonitorDetector

logger = logging.getLogger("glorfindel.providers.azure.entra")

# A rule on Entra's logs whose window is shorter than this misses the rows that arrive late.
MIN_LOOKBACK_S = 1800.0
# A service principal's sign-in from a new address is unusual only if it has a history: seen
# on at least this many days of the baseline.
MIN_BASELINE_DAYS = 3
# The directory roles Entra ID marks privileged (its documentation, « privileged roles »),
# by display name — the same in every tenant. Lowercase.
PRIVILEGED_ROLES = frozenset(r.lower() for r in (
    "Global Administrator", "Privileged Role Administrator",
    "Privileged Authentication Administrator", "Application Administrator",
    "Cloud Application Administrator", "Application Developer", "Authentication Administrator",
    "Authentication Extensibility Administrator", "B2C IEF Keyset Administrator",
    "Cloud Device Administrator", "Conditional Access Administrator",
    "Directory Synchronization Accounts", "Directory Writers", "Domain Name Administrator",
    "External Identity Provider Administrator", "Global Reader", "Helpdesk Administrator",
    "Hybrid Identity Administrator", "Intune Administrator",
    "Lifecycle Workflows Administrator", "Password Administrator", "Security Administrator",
    "Security Operator", "Security Reader", "User Administrator",
    "Partner Tier1 Support", "Partner Tier2 Support",
    # Global Administrator's former name, still read in some logs (hypothesis, to measure).
    "Company Administrator",
))
KINDS = ("credential", "consent", "role", "signin")
# Entra's tables: a rule of another source that reads one is said at load (no threshold,
# no mark) — its signals still carry `plane: identity`, from the query itself
# (detection_rules `_signal`): decided by the code, whatever the columns it projects.
ENTRA_TABLES = ("auditlogs", "signinlogs", "aadserviceprincipalsigninlogs",
                "aadnoninteractiveusersigninlogs", "aadmanagedidentitysigninlogs")
# Columns that only an Entra row carries (raw or projected): the guard of `decide` reads them
# when the signal says neither its plane nor its source.
IDENTITY_COLUMNS = ("EntraOperation", "EntraKind", "InitiatedBy", "TargetResources",
                    "ServicePrincipalId")


def _ids(row: dict, *cols: str) -> set[str]:
    return {str(row[c]).strip().lower() for c in cols if row.get(c)} - {""}


def actor_ids(row: dict) -> set[str]:
    return _ids(row, "ActorId", "ActorAppId", "ActorName")


def target_ids(row: dict) -> set[str]:
    """The identities a finding gives to, or changes: its target, and the client of a consent —
    outside « Consent to application » the target is the resource's principal (Microsoft Graph),
    the client in `ClientId` (IR1f, E-1: the watch's own consent, on the bench of 14/11)."""
    from glorfindel.providers.azure.entra_grants import consent_client
    client = consent_client(row) if str(row.get("EntraKind") or "").strip().lower() == "consent" else ""
    return _ids(row, "TargetId", "TargetAppId") | ({client} - {""})


def _succeeded(row: dict) -> bool:
    result = str(row.get("Result") or "").strip().lower()
    return result in ("", "success", "0")


def _number(value) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def above_threshold(row: dict) -> bool:
    """The thresholds of the shipped rules, in code (see the module's docstring)."""
    if not _succeeded(row):
        return False
    kind = str(row.get("EntraKind") or "").strip().lower()
    if kind == "role":
        role = str(row.get("RoleName") or "").strip().lower()
        return not role or role in PRIVILEGED_ROLES
    if kind == "signin":
        days = _number(row.get("BaselineDays"))
        return days is None or days >= MIN_BASELINE_DAYS
    return True


def prepare_rows(rows: list[dict], own: set[str]) -> list[dict]:
    """Keep the findings; mark each one. Nothing is dropped for being Glorfindel's."""
    out = []
    for row in rows:
        if not above_threshold(row):
            continue
        out.append({**row,
                    "GlorfindelIdentity": bool(own) and bool(actor_ids(row) & own),
                    "GlorfindelManaged": bool(own) and bool(target_ids(row) & own)})
    return out


# ── What a card says (read by `_identity_decision`, glorfindel/agent.py) ──────────────────

def _target(row: dict) -> str:
    name, tid, kind = (str(row.get(c) or "").strip() for c in ("TargetName", "TargetId", "TargetType"))
    label = f"{kind} " if kind else ""
    if name and tid and name != tid:
        return f"{label}{name} ({tid})"
    return f"{label}{name or tid or '?'}"


def _actor(row: dict) -> str:
    who = str(row.get("ActorName") or row.get("ActorId") or row.get("ActorAppId") or "").strip()
    where = str(row.get("ActorIp") or "").strip()
    return (who or "unknown actor") + (f" from {where}" if where else "")


def _ref(row: dict) -> str:
    corr = str(row.get("CorrelationId") or "").strip()
    return f" (CorrelationId {corr})" if corr else ""


def describe(row: dict, plan: dict | None = None) -> tuple[str, list[str]]:
    """What an identity detection says, from its row alone, and the steps for a human: the plan
    of the card (IR1a, entra_plan.py — `plan`, else built from the row alone, Graph not read).
    Never an action: the steps are commands for a human."""
    from glorfindel.providers.azure import entra_plan
    kind = str(row.get("EntraKind") or "").strip().lower()
    op = str(row.get("EntraOperation") or row.get("OperationName") or "?").strip()
    target, actor = _target(row), _actor(row)
    if kind == "credential":
        added = str(row.get("CredentialAdded") or "").strip()
        what = (f"Entra ID: credential added ({op}) by {actor} to {target}."
                + (f" Credential: {added}." if added else ""))
    elif kind == "consent":
        # C2b: the permission, the application, its nature and for whom, in one line — never the
        # raw diff of ConsentAction.Permissions (`[] => [[Id: …, ClientId: …]]`).
        from glorfindel.providers.azure import entra_consent
        admin = str(row.get("AdminConsent") or "").strip().lower() in ("true", "1")
        what = (f"Entra ID: consent granted ({op}) by {actor}"
                + (", an administrator's consent, for the whole tenant" if admin else "")
                + f". {entra_consent.line(row)}")
    elif kind == "role":
        role = str(row.get("RoleName") or "").strip() or "role not read"
        what = (f"Entra ID: privileged directory role “{role}” assigned ({op}) by {actor} "
                f"to {target}.")
    elif kind == "signin":
        loc = str(row.get("Location") or "").strip()
        days, count = row.get("BaselineDays"), row.get("SignIns")
        what = (f"Entra ID: unusual sign-in of the service principal {actor}"
                + (f" ({loc})" if loc else "") + ": an address never seen in its baseline"
                + (f" ({days} days of history)" if days not in (None, "") else "")
                + (f", {count} sign-in(s)" if count not in (None, "") else "")
                + (f", to {row['TargetName']}" if row.get("TargetName") else "") + ".")
    elif kind == "executor_write":
        # IR1d (#1651, entra_receipts.py): a write under identity's application, no receipt of its own.
        enabled = str(row.get("AccountEnabled") or "").strip()
        what = (f"Entra ID: a write of the identity executor (identity) with no receipt of its own — {op} by "
                f"{actor} on {target}{_ref(row)}" + (f", AccountEnabled {enabled}" if enabled else "") + ". "
                f"Why: {str(row.get('GlorfindelUnreceipted') or 'not said')[:400]}. identity writes only the "
                "verbs Eregion asked of it, each with its signed receipt: its credentials may be in other "
                "hands, or its receipts tampered with.")
    else:
        what = f"Entra ID: {op} by {actor} on {target}{_ref(row)}."
    if row.get("GlorfindelIdentity") is True:
        what += (" The actor is Glorfindel's identity: it writes nothing in Entra ID, and "
                 "a sign-in from a new address is its credential used "
                 "elsewhere. Its credentials may be in other hands.")
    if row.get("GlorfindelManaged") is True and kind == "consent":
        what += (" The client application is Glorfindel's identity, an identity of the defense: "
                 "permissions given to the watch. Expected if it is the operator's gesture (the "
                 "watch's reads of Microsoft Graph, docs/operations.md); otherwise, whoever holds its "
                 "credentials holds these rights. Never disabled by the plan: an attacker must "
                 "never be able to have Eregion cut off the defense.")
    elif row.get("GlorfindelManaged") is True:
        what += (" The target is Glorfindel's identity: a credential or a role added there "
                 "gives its rights (isolate, block) to someone else.")
    omitted = row.get("OmittedOperations") or []
    if omitted:
        listed = "; ".join(
            f"{o.get('EntraOperation') or '?'} by {o.get('ActorName') or '?'} on "
            f"{o.get('TargetName') or o.get('TargetId') or '?'} ({str(o.get('TimeGenerated') or '')[:19]})"
            for o in omitted)
        what = (f"Entra ID: {len(omitted)} more operation(s) in the same poll, beyond "
                f"the individual cards, each listed here: {listed}.")
        if any(o.get("GlorfindelManaged") for o in omitted):
            what += " At least one targets Glorfindel's identity."
        if any(o.get("GlorfindelIdentity") for o in omitted):
            what += " At least one is made under Glorfindel's identity."
    steps = entra_plan.steps_text(plan if plan is not None else entra_plan.build(row, None))
    steps.append("Legitimate (a known pipeline): exclude it in the client's layer. Glorfindel "
                 "never acts alone on an identity (detection only).")
    return what, steps


class AzureEntraDetector(AzureActivityDetector):
    """Entra ID's audit and sign-in logs, in the Log Analytics workspace. Glorfindel's
    identity: `app_identities` (an application's token only, never an operator's oid)."""

    plane = "identity"
    backend_type = "azure_monitor"   # same workspace as Perf / Syslog / AzureActivity
    min_lookback_s = MIN_LOOKBACK_S

    @classmethod
    def set_aside(cls, rule_name: str, rows: list[dict]) -> tuple[list[dict], dict | None]:
        """MID1 (#981): the certificate Azure puts on a managed identity it creates, set aside from
        the shipped `entra-credential-added` by the tenant's « Managed Service Identity » principal's
        object id (EREGION_ENTRA_MSI_ACTOR_ID), never its name — entra_msi.py. The rows come from
        `run_query`, marked: a row marked as Glorfindel's stays a card."""
        from glorfindel.providers.azure import entra_msi
        return entra_msi.set_aside(rule_name, rows)

    @classmethod
    def judge_writes(cls, rule_name: str, rows: list[dict], *, bound: dict, row_identity, now,
                     seen: dict | None = None, root=None) -> tuple[list[dict], dict | None]:
        """IR1d (#1651): the writes of Entra ID made under identity's (the identity executor) on
        `entra-identity-write-dir-tenant`, each matched to its signed receipt — entra_receipts.py. Without
        one, the row stays, marked: a critical card, decided by the code. Any other rule: as it came. ``root``:
        the watch's runs/ (its receipts under it, runs/identity)."""
        from glorfindel.providers.azure import entra_receipts
        if not entra_receipts.reads(rule_name):
            return rows, None
        return entra_receipts.judge(rows, bound=bound, seen=seen, row_identity=row_identity, now=now, root=root)

    def run_query(self, query: str, timespan=None) -> list[dict]:
        rows = AzureMonitorDetector.run_query(self, query, timespan=timespan)
        return prepare_rows(rows, self.app_identities())

    def poll_alert(self, query, since, timeout_s, interval_s=10.0, verbose=True, match_row=None):
        own = self.app_identities()

        def keep(row):
            return above_threshold(row) and (match_row is None or match_row(row))

        result = AzureMonitorDetector.poll_alert(self, query, since, timeout_s, interval_s=interval_s,
                                                 verbose=verbose, match_row=keep)
        if result is None:
            return None
        elapsed, row = result
        return elapsed, prepare_rows([row], own)[0]
