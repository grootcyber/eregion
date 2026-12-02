"""SEC-A3f (#1405, Partie de #632): the proof of a connection by the blobs of the VNet flow logs
(docs/design/corroboration.md, §3.10, §3.11, §7, the line SEC-A3f) — on fake blobs and a fake Azure Resource Manager,
through `requests`' shape: no Azure, no network, no model.

- an established connection of the address proves, to any address of any card of the VM of the registry;
- a SYN alone, SYN-ACKs retransmitted, RSTs in number, a handshake: nothing (M4583); a 5-tuple denied, or to another
  port (M4586), to the address of another VM, from another address, from a port sshd never wrote: nothing; only the
  registry's addresses count, never `Computer` nor `HostIP` of the line (M4534);
- a blob unreadable, too big, of a version unknown, of another card, a read refused (403): `unknown`; no recent
  blob: the source is silent;
- an assignment that writes the data or leads to it (`listKeys`) for an identity of a VM of the registry, on the
  account or above: the source refused (M4587) — checked at each reading of the configuration;
- the reader reads the declared account only, its new blocks only;
- through the core, the RulePoller and the graph: the block runs alone on its proof, a forged line is a card.
"""
from __future__ import annotations

import hashlib
import re
import json
import types
from datetime import datetime, timedelta, timezone
from urllib.parse import unquote, urlsplit

import pytest

from glorfindel import corroboration, escalations, proof_source
from glorfindel.config import ConfigError, _parse_config
from glorfindel.providers.azure import flow_access, flow_blobs, flow_records, flow_store
from glorfindel.providers.azure.subscriptions import ARM

from .test_corroboration import PEER, STORAGE, VM, _bf_row, _cards, _Registry, _respond, _rule
# test_corroboration's autouse fixture, by its own name: the same home, the same fakes.
from .test_corroboration import hermetic as _hermetic_fixture  # noqa: F401
from glorfindel.detection_rules import RulePoller, _save_status

SUB = "/subscriptions/00000000-0000-0000-0000-0000000000a3"
RG = SUB + "/resourceGroups/rg-a3"
OTHER = VM.replace("vm-a3", "vm-other")
ACCOUNT = "flowsa3"
HOST = f"{ACCOUNT}.blob.core.windows.net"
NIC1, NIC2 = (RG + f"/providers/Microsoft.Network/networkInterfaces/nic-a3-{i}" for i in (1, 2))
MAC1, MAC2 = "00-22-48-AA-00-01", "00-22-48-AA-00-02"
CARD1, CARD2 = "002248AA0001", "002248AA0002"
IP1, IP2A, IP2B = "10.3.0.4", "10.3.1.4", "10.3.1.5"
OTHER_IP = "10.3.0.9"                          # the other VM's
STRANGER = "203.0.113.50"                      # RFC 5737
PORT = 50022
ROOT = ("flowLogResourceID=/SUBSCRIPTIONS/00000000-0000-0000-0000-0000000000A3/RESOURCEGROUPS/NETWORKWATCHERRG/"
        "PROVIDERS/MICROSOFT.NETWORK/NETWORKWATCHERS/NETWORKWATCHER_WESTEUROPE/FLOWLOGS/FL-A3/")
NOW = datetime(2026, 11, 30, 10, 30, tzinfo=timezone.utc)
WINDOW = (NOW - timedelta(minutes=15), NOW - timedelta(minutes=5))
VM_PID, OTHER_PID, OPERATOR_PID = ("00000000-0000-0000-0000-0000000000%s" % x for x in ("b1", "b2", "c1"))
ROLE = SUB + "/providers/Microsoft.Authorization/roleDefinitions/00000000-0000-0000-0000-0000000000%s"
ROLES = {
    "reader": ("Reader", {"actions": ["*/read"]}),
    "blob_reader": ("Storage Blob Data Reader", {"dataActions": [
        "Microsoft.Storage/storageAccounts/blobServices/containers/blobs/read"]}),
    "blob_contributor": ("Storage Blob Data Contributor", {"dataActions": [
        "Microsoft.Storage/storageAccounts/blobServices/containers/blobs/read",
        "Microsoft.Storage/storageAccounts/blobServices/containers/blobs/write",
        "Microsoft.Storage/storageAccounts/blobServices/containers/blobs/delete"]}),
    "contributor": ("Contributor", {"actions": ["*"], "notActions": [
        "Microsoft.Authorization/*/Delete", "Microsoft.Authorization/*/Write"]}),
    "owner": ("Owner", {"actions": ["*"]}),
    "role_writer": ("Role Definition Writer", {"actions": ["*/read", "Microsoft.Authorization/roleDefinitions/write"]}),
    "custom": ("Eregion Custom Reader", {"actions": ["*/read"]}),
    "uaa": ("User Access Administrator", {"actions": ["*/read", "Microsoft.Authorization/*"]}),
}
_ROLE_N = {name: f"{i:02d}" for i, name in enumerate(ROLES, start=10)}


def ms(at: datetime) -> int:
    return int(at.timestamp() * 1000)


def tup(at, src=PEER, dst=IP1, sport=PORT, dport=22, proto=6, d="I", state="C", out=(12, 1800),
        back=(10, 2400)) -> str:
    """One tuple: `out` from the source to the VM, `back` from the VM to the source (packets, bytes)."""
    return f"{ms(at)},{src},{dst},{sport},{dport},{proto},{d},{state},NX,{out[0]},{out[1]},{back[0]},{back[1]}"


def established(at, **kw) -> list[str]:
    """A connection made: its begin (no count yet), then its end with more than a handshake each way."""
    return [tup(at, state="B", out=(0, 0), back=(0, 0), **{k: v for k, v in kw.items() if k not in ("out", "back")}),
            tup(at + timedelta(seconds=6), state="E", **kw)]


def life(at=None, card_ip=IP1) -> str:
    """A flow of the VM to elsewhere, the test of life's record."""
    return tup(at or NOW - timedelta(seconds=30), src=card_ip, dst="20.50.2.3", sport=40000, dport=443, d="O")


def record(card: str, tuples, version=4, mac_said=None) -> dict:
    return {"time": "2026-11-30T10:00:00.0000000Z", "flowLogVersion": version, "flowLogGUID": "g-a3",
            "macAddress": mac_said or card, "category": "FlowLogFlowEvent",
            "flowLogResourceID": "/SUBSCRIPTIONS/X/FLOWLOGS/FL-A3", "targetResourceID": RG + "/vnet-a3",
            "operationName": "FlowLogFlowEvent",
            "flowRecords": {"flows": [{"aclID": "acl-a3", "flowGroups": [{"rule": "allow-ssh",
                                                                         "flowTuples": list(tuples)}]}]}}


def doc(*records) -> bytes:
    return ('{"records":[' + ",".join(json.dumps(r, separators=(",", ":")) for r in records) + "]}").encode()


def blob_of(card: str, at=NOW) -> str:
    return flow_store.blob_name(ROOT, at.replace(minute=0, second=0, microsecond=0), card)


class Resp:
    def __init__(self, status: int, body=b"", headers=None):
        self.status_code, self.headers = status, dict(headers or {})
        self.content = body if isinstance(body, bytes) else json.dumps(body).encode()

    @property
    def ok(self) -> bool:
        return self.status_code < 400

    def json(self):
        return json.loads(self.content)


class Azure:
    """A fake Azure: Resource Manager by path, the flows' account by blob name — any other host is a failure."""

    def __init__(self):
        self.arm: dict[str, object] = {}
        self.blobs: dict[str, bytes] = {}
        self.storage_status = 0
        self.calls: list[tuple[str, dict, dict]] = []
        self.registry = [VM]
        self.vm(VM, VM_PID, [(NIC1, MAC1, [IP1]), (NIC2, MAC2, [IP2A, IP2B])])
        self.vm(OTHER, OTHER_PID, [(NIC1.replace("nic-a3-1", "nic-other"), "00-22-48-AA-00-09", [OTHER_IP])])
        self.arm[STORAGE.lower()] = {"properties": {"allowSharedKeyAccess": False}}
        self.assignments: list[dict] = []
        for name, (role_name, perms) in ROLES.items():
            self.arm[(ROLE % _ROLE_N[name]).lower()] = {"properties": {"roleName": role_name, "permissions": [perms]}}
        self.assign(OPERATOR_PID, "owner", SUB)                   # a human's Owner: never a VM's
        self.assign(VM_PID, "reader", RG)

    def vm(self, rid, pid, nics) -> None:
        self.arm[rid.lower()] = {"identity": {"principalId": pid}, "properties": {
            "networkProfile": {"networkInterfaces": [{"id": n} for n, _m, _i in nics]}}}
        for nic, mac, ips in nics:
            self.arm[nic.lower()] = {"properties": {"macAddress": mac, "virtualMachine": {"id": rid},
                                                    "ipConfigurations": [{"properties": {"privateIPAddress": a}}
                                                                         for a in ips]}}

    def assign(self, pid: str, role: str, scope: str) -> None:
        self.assignments.append({"properties": {"principalId": pid, "roleDefinitionId": ROLE % _ROLE_N[role],
                                                "scope": scope}})

    def get(self, url, headers=None, params=None, timeout=None):
        params, headers = dict(params or {}), dict(headers or {})
        self.calls.append((url, params, headers))
        if url.startswith(ARM + "/"):
            path = unquote(urlsplit(url).path).lower()
            tail = "/providers/microsoft.authorization/roleassignments"
            if path.endswith(tail):
                # As Azure lists them: without a filter, at, above and below the scope; `atScope()`, at and above.
                scope, at = path[:-len(tail)], params.get("$filter") == "atScope()"
                assert set(params) <= {"api-version", "$filter"} and params.get("$filter") in (None, "atScope()")
                def above(a):            # a management group is above every subscription of the fake
                    x = a["properties"]["scope"].lower()
                    return scope.startswith(x) or x.startswith("/providers/microsoft.management/")
                return Resp(200, {"value": [a for a in self.assignments if above(a) or (
                    not at and a["properties"]["scope"].lower().startswith(scope))]})
            got = self.arm.get(path)
            return Resp(got, {"error": {"code": "Nope"}}) if isinstance(got, int) else \
                Resp(200, got) if got is not None else Resp(404, {"error": {"code": "NotFound"}})
        parts = urlsplit(url)
        assert parts.hostname == HOST, f"a read outside the declared account: {url}"
        assert headers.get("Authorization") == "Bearer token-for-https://storage.azure.com/.default"
        if self.storage_status:
            return Resp(self.storage_status)
        base = f"/{flow_records.CONTAINER}"
        if parts.path == base:
            return self._listing(params["prefix"])
        name = unquote(parts.path[len(base) + 1:])
        body = self.blobs.get(name)
        if body is None:
            return Resp(404)
        etag = '"%s"' % hashlib.sha256(body).hexdigest()[:16]
        if headers.get("If-None-Match") == etag:
            return Resp(304, b"", {"ETag": etag})
        if "Range" in headers:
            start = int(headers["Range"].split("=")[1].rstrip("-"))
            return Resp(206, body[start:], {"ETag": etag}) if start < len(body) else Resp(416)
        return Resp(200, body, {"ETag": etag})

    def _listing(self, prefix: str) -> Resp:
        children = sorted({prefix + n[len(prefix):].split("/")[0] + "/" for n in self.blobs
                           if n.startswith(prefix) and "/" in n[len(prefix):]})
        xml = "<EnumerationResults><Blobs>" + "".join(f"<BlobPrefix><Name>{c}</Name></BlobPrefix>"
                                                      for c in children) + "</Blobs><NextMarker/></EnumerationResults>"
        return Resp(200, xml.encode())

    def storage_calls(self) -> list:
        return [c for c in self.calls if not c[0].startswith(ARM)]

    def assignment_reads(self) -> int:
        return sum(1 for c in self.calls if c[0].lower().endswith("/roleassignments"))


class Cred:
    def get_token(self, scope):
        return types.SimpleNamespace(token=f"token-for-{scope}")


@pytest.fixture(autouse=True)
def _hermetic(_hermetic_fixture):  # noqa: F811 — the imported fixture, by its name
    """test_corroboration's home and fakes; the reader's memory forgotten between tests."""
    for cache in (flow_blobs._CHECK, flow_blobs._CARDS, flow_store._STORES):
        cache.clear()
    yield


@pytest.fixture
def azure():
    a = Azure()
    a.blobs[blob_of(CARD1)] = doc(record(CARD1, established(NOW - timedelta(minutes=10)) + [life()]))
    a.blobs[blob_of(CARD2)] = doc(record(CARD2, [life(card_ip=IP2A)]))
    return a


def declare(**params) -> proof_source.Declaration:
    return proof_source.Declaration("flow_blobs", 0.0, types.MappingProxyType({"storage_account_id": STORAGE,
                                                                               **params}))


def reader(azure: Azure, declaration=None) -> flow_blobs.FlowBlobs:
    return flow_blobs.FlowBlobs(declaration or declare(), arm=flow_access.Arm(Cred(), azure.get),
                                store=flow_store.Store(STORAGE, Cred(), azure.get), registry=lambda: azure.registry)


def ports_query(rows=None, fail=None, seen=None):
    """The rule's workspace, answering the ports sshd wrote."""
    def run(query, timespan=None):
        if seen is not None:
            seen.append(query)
        if fail:
            raise fail
        return [dict(r) for r in (rows if rows is not None else [
            {"SourceIP": PEER, "SourcePort": PORT, "First": (NOW - timedelta(minutes=11)).isoformat(),
             "Last": (NOW - timedelta(minutes=9)).isoformat()}])]
    return run


def claim(ip=PEER, window=WINDOW, **row) -> proof_source.Claim:
    return proof_source.Claim(resource_id=VM, ip=ip, rule="ssh-brute-force", ttp="T1110.001", window=window,
                              row=types.MappingProxyType({"SourceIP": ip, "Computer": "vm-a3", **row}))


def judge(azure, claims=None, run=None, now=NOW, declaration=None) -> list[proof_source.Finding]:
    claims = claims or [claim()]
    return list(reader(azure, declaration).judge(VM, claims, proof_source.Context(now=now, run_query=run or ports_query())))


# ── 1. An established connection proves, to any address of any card of the VM of the registry ─────

def test_an_established_connection_of_the_address_proves(azure):
    [f] = judge(azure)
    assert f.status == "corroborated"
    assert f.evidence == {"connections": 1, "first": (NOW - timedelta(minutes=10)).isoformat(timespec="seconds"),
                          "last": (NOW - timedelta(minutes=10, seconds=-6)).isoformat(timespec="seconds")}
    assert "1 established connection(s) of 198.51.100.23 to port 22 of vm-a3" in f.why


@pytest.mark.parametrize("dst,card", [(IP2A, CARD2), (IP2B, CARD2), (IP1, CARD1)])
def test_a_connection_proves_to_any_address_of_any_card(azure, dst, card):
    azure.blobs[blob_of(CARD1)] = doc(record(CARD1, [life()]))
    azure.blobs[blob_of(card)] = doc(record(card, established(NOW - timedelta(minutes=10), dst=dst) + [life()]))
    assert [f.status for f in judge(azure)] == ["corroborated"]


def test_one_read_for_every_line_of_the_vm_each_its_finding(azure):
    """Two lines of one VM: one read, a finding each, in their order — the one that never connected, no."""
    [a, b] = judge(azure, [claim(), claim(ip=STRANGER)], run=ports_query([
        {"SourceIP": PEER, "SourcePort": PORT, "First": WINDOW[0].isoformat(), "Last": WINDOW[1].isoformat()},
        {"SourceIP": STRANGER, "SourcePort": 41000, "First": WINDOW[0].isoformat(), "Last": WINDOW[1].isoformat()}]))
    assert (a.status, b.status) == ("corroborated", "uncorroborated")


# ── 2. A handshake proves nothing (M4583) ─────────────────────────────────────────────────────────

@pytest.mark.parametrize("out,back", [
    ((1, 60), (0, 0)),          # a SYN alone (a scan of ports)
    ((1, 60), (5, 300)),        # SYN-ACKs retransmitted: a source spoofed never answers
    ((20, 800), (20, 800)),     # RSTs in number, to spoofed ACKs
    ((2, 112), (1, 60)),        # a handshake, nothing after
    ((3, 180), (4, 1400)),      # a banner reader: the VM sends its banner, the source a handshake only
    ((1, 200), (1, 300)),       # one packet each way, however big
    ((3, 172), (2, 120)),       # a handshake and an ACK: still below the mean size
])
def test_a_handshake_proves_nothing(azure, out, back):
    azure.blobs[blob_of(CARD1)] = doc(record(CARD1, established(NOW - timedelta(minutes=10), out=out, back=back)
                                             + [life()]))
    [f] = judge(azure)
    assert f.status == "uncorroborated" and "no established connection of 198.51.100.23" in f.why


def test_the_thresholds_are_the_declaration_s(azure):
    """Raised by the declaration (M1b), the same connection no longer proves."""
    assert judge(azure, declaration=declare(vm_mean_bytes=300))[0].status == "uncorroborated"
    assert judge(azure, declaration=declare(peer_mean_bytes=140))[0].status == "corroborated"


# ── 3. A 5-tuple denied, another port, another VM, another address, another port of sshd ────────

@pytest.mark.parametrize("over", [
    {"state": "D"},             # denied by the NSG (M4586)
    {"dport": 2222},            # another port (M4586)
    {"proto": 17},              # not TCP
    {"d": "O"},                 # the VM's own way out
    {"dst": OTHER_IP},          # the address of another VM
    {"src": STRANGER},          # from another address
    {"sport": 50023},           # a source port sshd never wrote: a banner reader (CR13)
])
def test_a_tuple_that_is_not_a_connection_of_the_address_to_sshd_proves_nothing(azure, over):
    tuples = [tup(NOW - timedelta(minutes=10), **{**over, "state": "B"}, out=(0, 0), back=(0, 0)),
              tup(NOW - timedelta(minutes=10, seconds=-6), **over)]
    azure.blobs[blob_of(CARD1)] = doc(record(CARD1, tuples + [life()]))
    assert [f.status for f in judge(azure)] == ["uncorroborated"]


def test_only_the_registry_s_addresses_count_never_the_line_s_computer_nor_host_ip(azure):
    """M4534: the line names another VM (`Computer`, `HostIP`) to which the address connected — never a proof for
    the VM of the registry."""
    azure.blobs[blob_of(CARD1)] = doc(record(CARD1, established(NOW - timedelta(minutes=10), dst=OTHER_IP)
                                             + [life()]))
    [f] = judge(azure, [claim(Computer="vm-other", HostIP=OTHER_IP)])
    assert f.status == "uncorroborated"


def test_a_connection_out_of_the_window_proves_nothing(azure):
    azure.blobs[blob_of(CARD1)] = doc(record(CARD1, established(NOW - timedelta(minutes=25)) + [life()]))
    assert judge(azure)[0].status == "uncorroborated"


def test_the_ports_sshd_wrote_are_read_for_that_vm_and_that_address_in_the_window(azure):
    seen: list[str] = []
    judge(azure, run=ports_query(seen=seen))
    [query] = seen
    assert f'_ResourceId =~ "{VM}"' in query and f'SourceIP in ("{PEER}")' in query
    assert "datetime(2026-11-30T10:15:00Z) .. datetime(2026-11-30T10:25:00Z)" in query
    assert 'ProcessName in ("sshd", "sshd-session")' in query


@pytest.mark.parametrize("run,said", [
    ("none", "not read here"),
    (ports_query(fail=RuntimeError("workspace gone")), "unread (RuntimeError: workspace gone)"),
    (ports_query(rows=[]), "no failure that sshd wrote"),
    (ports_query(rows=[{"SourceIP": PEER, "SourcePort": PORT, "First": "2026-11-30T08:00:00+00:00",
                        "Last": "2026-11-30T08:01:00+00:00"}]), "no failure that sshd wrote"),
])
def test_the_ports_of_sshd_not_read_is_unknown(azure, run, said):
    ctx = proof_source.Context(now=NOW, run_query=None if run == "none" else run)
    [f] = reader(azure).judge(VM, [claim()], ctx)
    assert f.status == "unknown" and said in f.why


# ── 4. Pending, until the blobs are written past the window ──────────────────────────────────────

def test_no_proof_yet_waits_until_the_blobs_are_written_past_the_window(azure):
    """The window just closed (its end, now): no connection yet, the blobs not written past it — `pending`, until
    its end, the skew and `wait_s` (SEC-A3c waits for it)."""
    azure.blobs[blob_of(CARD1)] = doc(record(CARD1, [life()]))
    now_window = (NOW - timedelta(minutes=10), NOW)
    [f] = judge(azure, [claim(window=now_window)])
    assert f.status == "pending" and "yet" in f.why
    assert f.until == (NOW + timedelta(seconds=120 + 180)).isoformat()
    [f] = judge(azure, [claim(window=now_window)], declaration=declare())
    decl = proof_source.Declaration("flow_blobs", 120.0, types.MappingProxyType({"storage_account_id": STORAGE}))
    assert judge(azure, [claim(window=now_window)], declaration=decl)[0].until == \
        (NOW + timedelta(seconds=240)).isoformat()


# ── 5. A blob unreadable, too big, of a version unknown; a read refused; silent ──────────────────

@pytest.mark.parametrize("body,said", [
    (b"{not json", "not {\"records\""),
    (b'{"records":[{"flowLogVersion":4,', "not JSON"),
    (doc(record(CARD1, [life()], version=5)), "version '5'"),
    (doc(record(CARD1, [life()], version="4")), "version '4'"),
    (doc(record(CARD1, [life()], mac_said="002248AA0099")), "another network card"),
    (doc(record(CARD1, [life()[: life().rindex(",")]])), "12 fields"),
    (doc(record(CARD1, [life().replace(",443,", ",4430000,")])), "beyond 65535"),
    (doc(record(CARD1, [life().replace(",NX,", ",nx;,")])), "encryption unknown"),
    (doc(record(CARD1, [life()])) + b"trailing", "does not end"),
    ("é".encode() + doc(record(CARD1, [life()])), "not ASCII"),
])
def test_a_blob_this_reader_does_not_read_is_unknown(azure, body, said):
    azure.blobs[blob_of(CARD1)] = body
    [f] = judge(azure)
    assert f.status == "unknown" and said in f.why, f.why


def test_a_blob_too_big_is_unknown_never_read_whole(azure, monkeypatch):
    monkeypatch.setattr(flow_store, "BLOB_MAX", 200)
    [f] = judge(azure)
    assert f.status == "unknown" and "past its bound" in f.why


def test_too_many_tuples_is_unknown(azure, monkeypatch):
    monkeypatch.setattr(flow_records, "TUPLES_MAX", 2)
    assert "more than 2 tuples" in judge(azure)[0].why


@pytest.mark.parametrize("status,said", [(403, "the read refused"), (500, "HTTP 500")])
def test_a_read_refused_is_unknown(azure, status, said):
    azure.storage_status = status
    [f] = judge(azure)
    assert f.status == "unknown" and said in f.why


def test_no_recent_blob_is_a_silent_source(azure):
    """CR6: the VM's cards have no record for `silent_s` — the source is silent, never « no »."""
    azure.blobs[blob_of(CARD1)] = doc(record(CARD1, established(NOW - timedelta(minutes=25))))
    azure.blobs[blob_of(CARD2)] = doc(record(CARD2, [life(NOW - timedelta(minutes=20), IP2A)]))
    [f] = judge(azure)
    assert f.status == "unknown" and "the source is silent" in f.why and "since 10:10 UTC" in f.why
    azure.blobs.clear()
    [f] = judge(azure)
    assert f.status == "unknown" and "silent" in f.why and "in the last 10 min" in f.why


def test_the_vm_s_cards_unread_is_unknown(azure):
    azure.arm[NIC2.lower()]["properties"]["virtualMachine"]["id"] = OTHER
    assert "names another VM" in judge(azure)[0].why
    flow_blobs._CARDS.clear()
    azure.arm[VM.lower()] = 403
    flow_blobs._CHECK.clear()
    assert judge(azure)[0].status == "unknown"


def test_the_windows_beyond_its_hours_are_not_read(azure):
    [f] = judge(azure, [claim(window=(NOW - timedelta(hours=6), NOW))])
    assert f.status == "unknown" and "more than 4 hours" in f.why


# ── 6. The writers of the account (CR15, M4587) ───────────────────────────────────────────────────

@pytest.mark.parametrize("pid,role,scope", [
    (OTHER_PID, "blob_contributor", RG),                        # another VM of the registry, on the group
    (VM_PID, "blob_contributor", STORAGE),                     # the VM itself, on the account
    (VM_PID, "contributor", SUB),                              # listKeys, from the subscription
    (OTHER_PID, "uaa", SUB),                                   # it may give itself the data
    (OTHER_PID, "owner", "/providers/Microsoft.Management/managementGroups/mg-a3"),
    (VM_PID, "blob_contributor", STORAGE + "/blobServices/default/containers/insights-logs-flowlogflowevent"),           # below the account: its container (B1)
    (OTHER_PID, "blob_contributor", STORAGE + "/blobServices/default/containers/insights-logs-flowlogflowevent" + "/blobs/x.json"),    # a blob
    (VM_PID, "role_writer", SUB),                              # it may rewrite a role it holds (B2)
])
def test_an_identity_of_a_vm_that_may_write_the_account_refuses_the_source(azure, pid, role, scope):
    azure.registry = [VM, OTHER]
    azure.assign(pid, role, scope)
    [f] = judge(azure)
    assert f.status == "unknown" and "written from a VM" in f.why and ROLES[role][0] in f.why
    assert azure.storage_calls() == []                           # nothing read on an account that is no proof


@pytest.mark.parametrize("pid,role", [(VM_PID, "reader"), (VM_PID, "blob_reader"), (OPERATOR_PID, "contributor")])
def test_a_reader_or_a_principal_that_is_no_vm_s_leaves_the_source_alone(azure, pid, role):
    azure.registry = [VM, OTHER]
    azure.assign(pid, role, SUB)
    assert judge(azure)[0].status == "corroborated"


def test_a_user_assigned_identity_counts_too(azure):
    azure.arm[VM.lower()]["identity"]["userAssignedIdentities"] = {RG + "/uami-a3": {"principalId": "u-a3"}}
    azure.assignments.append({"properties": {"principalId": "U-A3", "roleDefinitionId": ROLE % _ROLE_N["owner"],
                                             "scope": RG}})
    assert "uami-a3" in judge(azure)[0].why


@pytest.mark.parametrize("props,said", [({}, "shared keys"), ({"allowSharedKeyAccess": True}, "shared keys"),
                                        (403, "unread")] + [
    ({"allowSharedKeyAccess": False, feature: True}, feature) for feature in flow_access.FEATURES])
def test_an_account_that_allows_its_keys_or_unread_refuses_the_source(azure, props, said):
    azure.arm[STORAGE.lower()] = props if isinstance(props, int) else {"properties": props}
    [f] = judge(azure)
    assert f.status == "unknown" and said in f.why


def test_an_identity_of_the_registry_unread_refuses_the_source(azure):
    azure.registry = [VM, OTHER]
    azure.arm[OTHER.lower()] = 403
    [f] = judge(azure)
    assert f.status == "unknown" and "writers not checked" in f.why
    azure.arm[OTHER.lower()] = 404                               # a VM gone: no identity, nothing to refuse
    flow_blobs._CHECK.clear()
    assert judge(azure)[0].status == "corroborated"


def _writers_on_one_page(azure, end):
    """The account's role assignments on one page that names no writer — the source admitted, were it the
    whole list —, its nextLink `end`."""
    real = azure.get

    def get(url, headers=None, params=None, timeout=None):
        r = real(url, headers, params, timeout)
        if url.lower().endswith("/roleassignments"):
            return Resp(200, {**r.json(), "nextLink": end})
        return r
    azure.get = get
    [f] = judge(azure)
    return f


@pytest.mark.parametrize("end", [None, ""])
def test_writers_listed_to_their_end_as_arm_writes_it_admit_the_source(azure, end):
    assert _writers_on_one_page(azure, end).status == "corroborated"


@pytest.mark.parametrize("end", [[], {}, False, 0, True, 1])
def test_writers_whose_list_ends_on_no_address_refuse_the_source(azure, end):
    """PGN1 (M9171): a nextLink neither absent, null, "" nor an address — a VM's writer may be on the next
    page: the source refused, never a proof on the first page."""
    f = _writers_on_one_page(azure, end)
    assert f.status == "unknown" and "nextLink is no address: not all read" in f.why


def test_the_writers_are_checked_at_each_reading_of_the_configuration(azure):
    """Once a declaration and a registry, not at each pass; a new reading of the configuration (a new declaration),
    or a VM come into the registry, checks again — an assignment given since is seen."""
    decl = declare()
    judge(azure, declaration=decl)
    judge(azure, declaration=decl)
    assert azure.assignment_reads() == 1
    azure.assign(VM_PID, "blob_contributor", RG)
    assert judge(azure, declaration=decl)[0].status == "corroborated"           # the same reading
    assert judge(azure, declaration=declare())[0].status == "unknown"          # reread: refused
    assert azure.assignment_reads() == 2
    azure.registry = [VM, OTHER]
    judge(azure, declaration=decl)
    assert azure.assignment_reads() == 3


# ── 7. The declared account only, its new blocks only ────────────────────────────────────────────

def test_the_reader_reads_the_declared_account_only():
    assert flow_store.account_url(STORAGE) == f"https://{HOST}/insights-logs-flowlogflowevent"
    for bad in ("flowsa3", RG + "/providers/Microsoft.Storage/storageAccounts/Bad_Name"):
        with pytest.raises(flow_store.StoreError):
            flow_store.account_url(bad)


def test_every_read_goes_to_the_declared_account_with_a_token_for_storage(azure):
    judge(azure)
    hosts = {urlsplit(u).hostname for u, _p, _h in azure.storage_calls()}
    assert hosts == {HOST}            # the fake fails any other host, and any other token


def test_a_blob_read_before_is_read_again_from_its_last_record_only(azure):
    """Its new blocks: a range from the end of its last record (and the bytes before it, checked); unchanged, 304."""
    r = reader(azure)
    ctx = proof_source.Context(now=NOW, run_query=ports_query())
    r.judge(VM, [claim()], ctx)
    first = len(azure.blobs[blob_of(CARD1)])
    more = record(CARD1, [life(NOW - timedelta(seconds=10))])
    azure.blobs[blob_of(CARD1)] = azure.blobs[blob_of(CARD1)][:-2] + b"," + json.dumps(more).encode() + b"]}"
    azure.calls.clear()
    r.judge(VM, [claim()], ctx)
    [got] = [c for c in azure.storage_calls() if c[0].endswith(f"macAddress={CARD1}/PT1H.json")]
    assert got[2]["Range"] == f"bytes={first - 2 - flow_records.TAIL}-" and "If-None-Match" in got[2]
    blob = r.store._blobs[f"https://{HOST}/{flow_records.CONTAINER}/{blob_of(CARD1)}"]
    assert blob.records == 2 and blob.newest_ms == ms(NOW - timedelta(seconds=10))
    azure.calls.clear()
    assert r.judge(VM, [claim()], ctx)[0].status == "corroborated"
    assert all(len(c[2]) for c in azure.storage_calls())


def test_a_blob_changed_before_its_last_record_is_read_whole_again(azure):
    r = reader(azure)
    ctx = proof_source.Context(now=NOW, run_query=ports_query())
    r.judge(VM, [claim()], ctx)
    azure.blobs[blob_of(CARD1)] = doc(record(CARD1, [life()] + established(NOW - timedelta(minutes=10))))
    assert r.judge(VM, [claim()], ctx)[0].status == "corroborated"


def test_the_flow_logs_are_found_by_their_roots(azure):
    other_root = ROOT.replace("FL-A3", "FL-B3")
    azure.blobs[flow_store.blob_name(other_root, NOW.replace(minute=0), "0022480000FF")] = doc(record(
        "0022480000FF", [life()]))
    assert reader(azure).store.roots(flow_store._Budget()) == [ROOT, other_root]
    azure.blobs.clear()
    assert reader(azure).store.roots(flow_store._Budget()) == []


def test_a_mac_reads_as_the_blobs_write_it():
    assert flow_records.mac(MAC1) == CARD1 == flow_records.mac(CARD1.lower())
    assert flow_records.mac("00-22") == ""


# ── 8. What it judges, its declaration ───────────────────────────────────────────────────────────

def test_it_judges_an_address_of_a_brute_force_only(azure):
    r = reader(azure)
    assert r.covers(claim()) and r.covers(proof_source.Claim(VM, PEER, "x", "T1110", WINDOW))
    assert not r.covers(proof_source.Claim(VM, PEER, "x", "T1548.003", WINDOW))
    assert not r.covers(proof_source.Claim(VM, "", "x", "T1110.001", WINDOW))


def test_the_declaration_s_thresholds_are_read_strictly():
    cfg = _parse_config({"corroboration": {"sources": [
        {"kind": "flow_blobs", "storage_account_id": STORAGE, "vm_mean_bytes": 120, "peer_mean_bytes": 90,
         "silent_s": 900}]}})
    assert dict(cfg.corroboration.sources[0].params) == {"storage_account_id": STORAGE, "vm_mean_bytes": 120.0,
                                                         "peer_mean_bytes": 90.0, "silent_s": 900.0}
    for bad, said in [({"vm_mean_bytes": 60}, "never below a handshake"), ({"peer_mean_bytes": "100"}, "a number"),
                      ({"silent_s": 30}, "between 120 and 3600"), ({"vm_mean_bytes": True}, "a number"),
                      ({"peer_mean_bytes": float("nan")}, "between 75"), ({"port": 22}, "port")]:
        with pytest.raises(ConfigError) as e:
            _parse_config({"corroboration": {"sources": [{"kind": "flow_blobs", "storage_account_id": STORAGE,
                                                          **bad}]}})
        assert said in str(e.value), bad


def test_the_reader_is_the_one_the_interface_names():
    got = proof_source.load(declare())
    assert isinstance(got, flow_blobs.FlowBlobs) and isinstance(got, proof_source.ProofSource)
    assert got.store.url == f"https://{HOST}/insights-logs-flowlogflowevent"


# ── 9. Through the core, the RulePoller and the graph ────────────────────────────────────────────

class _Workspace:
    """The rule's workspace: its rows to the rule, the ports sshd wrote to the reader."""

    def __init__(self, rows, ports):
        self.rows, self.ports = rows, ports

    def run_query(self, query, timespan=None):
        if "summarize First = min(TimeGenerated)" in query:
            return [dict(r) for r in self.ports]
        return [dict(r) for r in self.rows]


def _real(monkeypatch, azure):
    """The real reader, declared in glorfindel-config.yaml, on the fake Azure."""
    cfg = _parse_config({"corroboration": {"sources": [{"kind": "flow_blobs", "storage_account_id": STORAGE}]}})
    monkeypatch.setattr("glorfindel.config.load_glorfindel_config", lambda *a, **k: cfg)
    monkeypatch.setattr(flow_blobs, "source", lambda d: reader(azure, d))
    return cfg


def _poll(cfg, ports) -> list[dict]:
    _save_status({})
    sent: list = []
    rule = _rule()
    p = RulePoller([rule], sent.append)
    p._detector = lambda r: _Workspace([_bf_row()], ports)
    p._registry = _Registry(VM)
    p._cfg = cfg
    p.poll_once(rule)
    return sent


def test_through_the_rulepoller_the_block_runs_alone_on_its_proof(azure, monkeypatch):
    now = datetime.now(timezone.utc)
    azure.blobs = {blob_of(CARD1, now): doc(record(CARD1, established(now - timedelta(minutes=2))
                                                    + [life(now - timedelta(seconds=20))]))}
    cfg = _real(monkeypatch, azure)
    [sig] = _poll(cfg, [{"SourceIP": PEER, "SourcePort": PORT, "First": now - timedelta(minutes=2),
                         "Last": now - timedelta(minutes=2)}])
    v = corroboration.carried(sig)
    assert (v["status"], v["source"], v["ip"], v["evidence"]["connections"]) == ("corroborated", "flow_blobs", PEER, 1)
    final, writes = _respond(sig)
    assert writes == ["block_suspicious_ip"] and final["escalate"] is False
    [card] = _cards(escalations.EXECUTED_TYPE)
    assert "Corroborated by flow_blobs (1 proof(s)" in card["reason"]


def test_through_the_rulepoller_a_forged_line_is_a_card_and_blocks_nothing(azure, monkeypatch):
    """The ports the forged line names, no connection from its address: a card, no block."""
    now = datetime.now(timezone.utc)
    azure.blobs = {blob_of(CARD1, now): doc(record(CARD1, [life(now - timedelta(seconds=20))]))}
    cfg = _real(monkeypatch, azure)
    [sig] = _poll(cfg, [{"SourceIP": PEER, "SourcePort": PORT, "First": now, "Last": now}])
    assert corroboration.carried(sig)["status"] == "pending"
    final, writes = _respond(sig)
    assert writes == [] and final["escalate"] and final["held_by"] == corroboration.HELD_PENDING


def test_through_the_rulepoller_a_refused_account_is_a_card(azure, monkeypatch):
    now = datetime.now(timezone.utc)
    azure.blobs = {blob_of(CARD1, now): doc(record(CARD1, established(now - timedelta(minutes=2))
                                                    + [life(now - timedelta(seconds=20))]))}
    azure.assign(VM_PID, "blob_contributor", STORAGE)
    cfg = _real(monkeypatch, azure)
    [sig] = _poll(cfg, [{"SourceIP": PEER, "SourcePort": PORT, "First": now, "Last": now}])
    v = corroboration.carried(sig)
    assert v["status"] == "unknown" and "written from a VM" in v["why"]
    final, writes = _respond(sig)
    assert writes == [] and final["held_by"] == corroboration.HELD_PENDING


# ── 10. The ports of the failures only; the clocks; the bounds; a read that fails ────────────────

_PEER_PORT = re.compile(r"from (\d{1,3}(?:\.\d{1,3}){3}) port (\d+)( ssh2)?( \[preauth\])?\]?\s*$")


def syslog(lines):
    """A workspace that applies the ports query's own filters (its facility, its `has` terms, its addresses) to
    lines of Syslog `(minutes before NOW, facility, message)` — to see which lines lend their port; grouped as the
    query groups them (by the minute when it says `bin(TimeGenerated, 1m)`), within its time range."""
    def run(query, timespan=None):
        facility = re.search(r'Facility == "(\w+)"', query).group(1)
        terms = re.findall(r'SyslogMessage has "([^"]+)"', query)
        ips = re.findall(r'"([\d.]+)"', query.split("SourceIP in (", 1)[1].split(")", 1)[0])
        start, end = (datetime.fromisoformat(x.replace("Z", "+00:00"))
                      for x in re.search(r"between \(datetime\((\S+)\) \.\. datetime\((\S+)\)\)", query).groups())
        by_minute = "bin(TimeGenerated, 1m)" in query
        out: dict = {}
        for before, fac, message in lines:
            m = _PEER_PORT.search(message)
            at = NOW - timedelta(minutes=before)
            if fac != facility or not any(t in message for t in terms) or not m or m.group(1) not in ips \
                    or not start <= at <= end:
                continue
            key = (m.group(1), int(m.group(2)), at.replace(second=0, microsecond=0) if by_minute else None)
            first, last = out.get(key, (at, at))
            out[key] = (min(first, at), max(last, at))
        return [{"SourceIP": ip, "SourcePort": port, "First": f.isoformat(), "Last": la.isoformat()}
                for (ip, port, _m), (f, la) in out.items()]
    return run


def test_a_real_login_never_lends_its_port_to_forged_failures(azure):
    """C1: the established connection is a real login (`Accepted`, its port); the failures naming the address
    are forged, on other ports — and an `authpriv` line, or another line of sshd, lends nothing either."""
    lines = [(10, "auth", f"Accepted password for admin1 from {PEER} port {PORT} ssh2"),
             (10, "authpriv", f"Failed password for root from {PEER} port {PORT} ssh2"),
             (10, "auth", f"Connection closed by authenticating user root {PEER} port {PORT} [preauth]"),
             (10, "auth", f"Did not receive identification string from {PEER} port {PORT}"),
             (10, "auth", f"Failed password for root from {PEER} port 41001 ssh2")]
    assert judge(azure, run=syslog(lines))[0].status == "uncorroborated"
    lines.append((10, "auth", f"Failed password for invalid user oracle from {PEER} port {PORT} ssh2"))
    assert judge(azure, run=syslog(lines))[0].status == "corroborated"


def test_the_ports_window_is_written_in_utc_whatever_the_verdict_s_zone(azure):
    seen: list[str] = []
    paris = timezone(timedelta(hours=2))
    judge(azure, [claim(window=(WINDOW[0].astimezone(paris), WINDOW[1].astimezone(paris)))],
          run=ports_query(seen=seen))
    assert "datetime(2026-11-30T10:15:00Z) .. datetime(2026-11-30T10:25:00Z)" in seen[0]


def test_ports_past_their_bound_are_unknown(azure, monkeypatch):
    monkeypatch.setattr(flow_blobs, "PORT_ROWS_MAX", 1)
    rows = [{"SourceIP": PEER, "SourcePort": p, "First": WINDOW[0].isoformat(), "Last": WINDOW[1].isoformat()}
            for p in (PORT, PORT + 1)]
    [f] = judge(azure, run=ports_query(rows))
    assert f.status == "unknown" and "past its bound" in f.why


class Clock:
    def __init__(self, monkeypatch):
        self.t = 1000.0
        monkeypatch.setattr(flow_blobs, "_clock", lambda: self.t)


def test_a_check_that_failed_to_read_is_tried_again_soon_one_that_read_kept_an_hour(azure, monkeypatch):
    """C7: a 429 refuses the source a minute and a half, never an hour; a check that read everything is kept an
    hour (or to the next reading of the configuration)."""
    clock, decl = Clock(monkeypatch), declare()
    azure.arm[STORAGE.lower()] = 429
    assert "not checked" in judge(azure, declaration=decl)[0].why
    azure.arm[STORAGE.lower()] = {"properties": {"allowSharedKeyAccess": False}}
    clock.t += 60
    assert judge(azure, declaration=decl)[0].status == "unknown"
    clock.t += flow_blobs.WRITERS_RETRY_S
    assert judge(azure, declaration=decl)[0].status == "corroborated"
    azure.assign(VM_PID, "blob_contributor", STORAGE)
    clock.t += flow_blobs.WRITERS_TTL_S - 1
    assert judge(azure, declaration=decl)[0].status == "corroborated"
    clock.t += 2
    assert "written from a VM" in judge(azure, declaration=decl)[0].why


def test_a_role_rewritten_since_the_last_check_is_read_as_it_is_now(azure):
    """B2: the role definitions are read anew at each check — a custom role held, rewritten to write."""
    azure.assign(VM_PID, "custom", RG)
    assert judge(azure, declaration=declare())[0].status == "corroborated"
    azure.arm[(ROLE % _ROLE_N["custom"]).lower()]["properties"]["permissions"] = [{"dataActions": [
        "Microsoft.Storage/storageAccounts/blobServices/containers/blobs/*"]}]
    [f] = judge(azure, declaration=declare())
    assert f.status == "unknown" and "Eregion Custom Reader" in f.why


def test_new_blocks_whose_bytes_before_differ_are_never_read_on(azure):
    blob = flow_records.Blob(CARD1).whole(doc(record(CARD1, [life()])))
    with pytest.raises(flow_records.Unreadable, match="changed before its last record"):
        blob.more(b"x" * len(blob.tail) + b"]}", "e2")
    assert blob.more(blob.tail + b"]}", "e2").records == 1


def test_a_read_of_new_blocks_that_fails_counts_nothing_twice(azure):
    """C9: the new blocks are read into a copy — a read that fails leaves the blob as it was, and the next read
    counts its records once. Here a record whose packets, counted twice, would pass the handshake."""
    r = reader(azure)
    ctx = proof_source.Context(now=NOW, run_query=ports_query())
    name = blob_of(CARD1)
    azure.blobs[name] = doc(record(CARD1, [life()]))
    assert r.judge(VM, [claim()], ctx)[0].status == "uncorroborated"
    half = record(CARD1, [tup(NOW - timedelta(minutes=10), out=(1, 300), back=(1, 400))])
    base = azure.blobs[name][:-2]
    azure.blobs[name] = base + b"," + json.dumps(half).encode() + b",{oops]}"
    assert r.judge(VM, [claim()], ctx)[0].status == "unknown"
    azure.blobs[name] = base + b"," + json.dumps(half).encode() + b"]}"
    assert r.judge(VM, [claim()], ctx)[0].status == "uncorroborated"


def test_a_json_nested_past_the_stack_is_unknown(azure):
    deep = b'{"records":[' + b"[" * 200_000 + b"]" * 200_000 + b"]}"
    azure.blobs[blob_of(CARD1)] = deep
    [f] = judge(azure)
    assert f.status == "unknown" and "not JSON" in f.why


# ── 11. The second review (01/12): a line and its session; a session on its own ──────────────────

def _fail(before, port=PORT, ip=PEER):
    return (before, "auth", f"Failed password for root from {ip} port {port} ssh2")


def test_a_session_out_of_the_window_lends_nothing_to_lines_forged_in_it(azure):
    """Constat 3 (Jonathan, 01/12): one real session, its failure at T−14 min, out of the rule's window; lines
    forged in the window, on other ports — nothing pairs: `uncorroborated`."""
    azure.blobs[blob_of(CARD1)] = doc(record(CARD1, established(NOW - timedelta(minutes=14)) + [life()]))
    window = (NOW - timedelta(minutes=12), NOW - timedelta(minutes=3))
    lines = [_fail(14), _fail(8, 41001), _fail(6, 41002)]
    assert judge(azure, [claim(window=window)], run=syslog(lines))[0].status == "uncorroborated"
    lines.append(_fail(10, PORT))          # the session's port again, in the window but 4 min from the session
    assert judge(azure, [claim(window=window)], run=syslog(lines))[0].status == "uncorroborated"


def test_a_line_and_its_session_pair_by_port_and_by_instant(azure):
    """Constat 3 (M8944): the same source port is not enough — the line and its session 120 s apart at most."""
    azure.blobs[blob_of(CARD1)] = doc(record(CARD1, established(NOW - timedelta(minutes=14)) + [life()]))
    assert judge(azure, run=syslog([_fail(6)]))[0].status == "uncorroborated"
    assert judge(azure, run=syslog([_fail(6), _fail(13)]))[0].status == "corroborated"


def test_a_port_s_lines_out_of_the_window_never_span_it(azure):
    """Constat 3, the `min`/`max` of before: the port's lines before and after the window, none in it, never
    read as an extent across it — the lines are kept by the minute."""
    azure.blobs[blob_of(CARD1)] = doc(record(CARD1, established(NOW - timedelta(minutes=10)) + [life()]))
    seen: list[str] = []

    def run(query, timespan=None):
        seen.append(query)
        return syslog([_fail(16), _fail(4)])(query.replace("10:15:00Z", "10:00:00Z").replace("10:25:00Z", "10:30:00Z"))
    [f] = judge(azure, run=run)
    assert f.status != "corroborated" and "bin(TimeGenerated, 1m)" in seen[0]


@pytest.mark.parametrize("old", [
    [tup(NOW - timedelta(minutes=41), state="B", out=(0, 0), back=(0, 0)), tup(NOW - timedelta(minutes=40), state="E")],
    [tup(NOW - timedelta(minutes=40), state="C")],          # its end in a blob not read
])
def test_a_session_proves_on_its_own_counts_never_summed_with_an_older_one(azure, old):
    """Constat 2 (M8946): the same 5-tuple, a session complete 40 min ago, then a handshake in the window — each
    session on its own: nothing."""
    now_ = [tup(NOW - timedelta(minutes=10), state="B", out=(0, 0), back=(0, 0)),
            tup(NOW - timedelta(minutes=9, seconds=50), state="C", out=(2, 112), back=(1, 60))]
    azure.blobs[blob_of(CARD1)] = doc(record(CARD1, old + now_ + [life()]))
    assert judge(azure)[0].status == "uncorroborated"


def test_a_line_counts_for_its_own_window_never_for_another_read_with_it(azure):
    """Constat 3 (M8945): two lines of one address in one read (a line awaiting its proof, a line of this pass):
    the failure at T-14 min is in the first one's window, not in the second's — it proves nothing for the second."""
    azure.blobs[blob_of(CARD1)] = doc(record(CARD1, established(NOW - timedelta(minutes=14)) + [life()]))
    older = claim(window=(NOW - timedelta(minutes=25), NOW - timedelta(minutes=13)))
    newer = claim(window=(NOW - timedelta(minutes=12), NOW - timedelta(minutes=3)))
    first, second = judge(azure, [older, newer], run=syslog([_fail(14), _fail(8, 41001)]))
    assert (first.status, second.status) == ("corroborated", "uncorroborated")
