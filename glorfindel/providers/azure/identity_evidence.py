"""IR1cf (#1603; docs/design/reponse-identite.md §3.3, guard 6): the evidence read again — ``identity`` reads,
with its own credential and its own Log Analytics Reader at the audit workspace's group (identity_arm.py), the
line of the journal the watch's proposal names, and says whether it says what the proposal says. A watch
compromised never makes it act on a finding that does not exist.

        the proposal's ``event_id``            what is read again (the last ``EVIDENCE_DAYS`` days)
        ``<CorrelationId>|<TargetId>``         AuditLogs: a success of that CorrelationId on that target
        ``<CorrelationId>``                    AuditLogs: a success of that CorrelationId naming the target
        ``<ServicePrincipalId>|<IP address>``  AADServicePrincipalSignInLogs: a success of that principal
                                               from that address, of that CorrelationId

The target named is the proposal's — its principal (``id``) or its application (``application``): a line
about another object never holds. Each value goes into the query only once checked (an object id, an
address), never as written: an ``event_id`` of no shape above, or an id that is none, does not hold.

The workspace: the one Log Analytics workspace of ``EREGION_IDENTITY_RG`` in the test tenant's subscription,
read in ARM (its ``customerId``) — none, or more than one, is unreadable, never a guess.

Hypothesis (to measure on the bench, IR1e): Log Analytics Reader at the group lets it list the group's
workspaces and query this one.
"""
from __future__ import annotations

import ipaddress
import re

from eregion_core import identity_queue as iq

ARM = "https://management.azure.com"
ARM_SCOPE = f"{ARM}/.default"
LOGS = "https://api.loganalytics.io"
LOGS_SCOPE = f"{LOGS}/.default"
WORKSPACES_API = "2022-10-01"
# A proposal is acted on within a day of its signature; its finding, before it. The way back is read over the same
# days: one constant, the console's offer of it bounded by it too (eregion_core/identity_queue.py, IR1cq).
EVIDENCE_DAYS = iq.EVIDENCE_DAYS
TIMEOUT_S = (5, 30)
_GUID = re.compile(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}")


class EvidenceUnreadable(Exception):
    """The workspace could not be read now: nothing is concluded from it."""


def _guid(value) -> str:
    text = str(value or "")
    return text.lower() if _GUID.fullmatch(text) else ""


def _address(value) -> str:
    try:
        return str(ipaddress.ip_address(str(value or "")))
    except ValueError:
        return ""


def query_for(evidence, target) -> str:
    """The query that finds the proposal's line again — "" when the evidence names none that can be read."""
    if not isinstance(evidence, dict) or not isinstance(target, dict):
        return ""
    ids = [i for i in (_guid(target.get("id")), _guid(target.get("application"))) if i]
    cid = _guid(evidence.get("correlation_id"))
    first, sep, second = str(evidence.get("event_id") or "").partition("|")
    if not ids:
        return ""
    names = ", ".join(f'"{i}"' for i in ids)
    if sep and _guid(first) and _address(second):
        # A sign-in: the principal itself, from that address (its CorrelationId when the plan says one).
        if _guid(first) != ids[0]:
            return ""
        corr = f' and CorrelationId =~ "{cid}"' if cid else ""
        return (f'AADServicePrincipalSignInLogs | where ServicePrincipalId =~ "{ids[0]}" and IPAddress == '
                f'"{_address(second)}" and ResultType == "0"{corr} | take 1 | project ServicePrincipalId')
    if not cid or _guid(first) != cid:
        return ""
    if sep:
        tid = _guid(second)
        if tid not in ids:
            return ""
        return (f'AuditLogs | where CorrelationId =~ "{cid}" and Result =~ "success" | mv-expand T = '
                f'TargetResources | where tolower(tostring(T.id)) == "{tid}" | take 1 | project CorrelationId')
    return (f'AuditLogs | where CorrelationId =~ "{cid}" and Result =~ "success" | mv-expand T = TargetResources '
            f'| where tolower(tostring(T.id)) in ({names}) or tolower(tostring(T.modifiedProperties)) has_any '
            f'({names}) | take 1 | project CorrelationId')


class EvidenceReader:
    """The executor's read of the audit workspace: ``holds(proposal)`` True, False, or EvidenceUnreadable."""

    def __init__(self, credential, tenant, session=None, timeout=TIMEOUT_S):
        self._credential = credential
        self._tenant = tenant              # eregion_core.identity_tenant.TestTenant
        self._session = session
        self._timeout = timeout
        self._workspace = ""

    def _token(self, scope: str) -> str:
        try:
            return self._credential.get_token(scope).token
        except Exception as e:
            raise EvidenceUnreadable(f"its token not had ({type(e).__name__})") from None

    def _json(self, method: str, url: str, **kw) -> dict:
        import requests
        session = self._session or requests
        try:
            r = getattr(session, method)(url, timeout=self._timeout, allow_redirects=False, **kw)
        except requests.RequestException as e:
            raise EvidenceUnreadable(f"not read ({type(e).__name__})") from None
        if getattr(r, "status_code", 0) != 200:
            raise EvidenceUnreadable(f"answered {getattr(r, 'status_code', 0)}")
        try:
            body = r.json()
        except Exception:
            raise EvidenceUnreadable("an answer that is not JSON") from None
        if not isinstance(body, dict):
            raise EvidenceUnreadable("an answer that is not an object")
        return body

    def workspace(self) -> str:
        """The audit workspace's id (``customerId``): the one workspace of the group, else unreadable."""
        if self._workspace:
            return self._workspace
        url = f"{ARM}{self._tenant.group_scope}/providers/Microsoft.OperationalInsights/workspaces"
        body = self._json("get", url, headers={"Authorization": f"Bearer {self._token(ARM_SCOPE)}"},
                          params={"api-version": WORKSPACES_API})
        found = body.get("value")
        if not isinstance(found, list) or len(found) != 1 or body.get("nextLink"):
            raise EvidenceUnreadable("the audit workspace's group does not hold exactly one workspace")
        props = found[0].get("properties") if isinstance(found[0], dict) else None
        wid = _guid((props or {}).get("customerId"))
        if not wid:
            raise EvidenceUnreadable("the workspace names no customerId")
        self._workspace = wid
        return wid

    def holds(self, proposal: dict) -> bool:
        """Does the workspace still hold the line the proposal names, on its target? False when the proposal
        names no line that can be read."""
        query = query_for(proposal.get("evidence"), proposal.get("target"))
        if not query:
            return False
        url = f"{LOGS}/v1/workspaces/{self.workspace()}/query"
        body = self._json("post", url, headers={"Authorization": f"Bearer {self._token(LOGS_SCOPE)}"},
                          json={"query": query, "timespan": f"P{EVIDENCE_DAYS}D"})
        tables = body.get("tables")
        if not isinstance(tables, list) or not tables or not isinstance(tables[0], dict) \
                or not isinstance(tables[0].get("rows"), list):
            raise EvidenceUnreadable("an answer with no table")
        return len(tables[0]["rows"]) > 0
