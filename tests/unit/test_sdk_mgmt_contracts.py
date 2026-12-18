"""SDK1b (#1017): the ten `azure.mgmt` operations Glorfindel's adapters read most, each read on the
pinned SDK's own objects — the body ARM sends, deserialized by the SDK's operation, then read by the
adapter's code. Never only on fake_azure's `SimpleNamespace`, whose enums are flat texts: on 06/10,
azure-mgmt-network 33's enums made every allow rule invisible to the precedence check (docs/azure.md).

The pinned versions (requirements/glorfindel.txt) are generated from TypeSpec: they have no
`Model.deserialize()` classmethod; each operation reads its reply with `_deserialize(Model, body)`, and
that is the path these tests take — the SDK's client, its pipeline, its pager, its errors, over
azure-core's transport, only the socket replaced (tests/unit/sdk_mgmt.py).

The ten, by how often the adapters read them (INVENTORY: every `azure.mgmt` call of the adapters):
- `network_security_groups.list_all` — each pass of the watch (60 s), whatever the state: the
  quarantine NSGs read by content and the orphan sweep (reassert.py, `nsg_listing`);
- `network_interfaces.list_all` — each pass too: the orphan sweep; and the rule poller's attribution
  of an address to its VM (`private_ip_owners`);
- `virtual_machines.get`, `network_interfaces.get`, `subnets.get`, `network_security_groups.get`,
  `security_rules.list` — each verification of an isolated VM or a block (each pass, for each), each
  action, and the posture's NSG check (each 30 min, each VM): a VM's NICs, the NSGs that govern
  them, whether one is shared, the allows evaluated before a deny (`_get_vm_nic_targets`,
  `_list_rules`, `_precedence_issues`);
- `backup_jobs.list` — each recovery pass (60 s), for each isolated VM (`observed_restore`), and the
  search of a snapshot's or a restore's job;
- `job_details.get` — the jobs' reconciliation while a restore runs, each recovery pass once a restore
  ended, a snapshot's verification;
- `recovery_points.list` — the posture's backup check (each 30 min, each VM), a restore, the point a
  restore restored.
And `protected_items.get`, measured with them: the names the vault stores a VM's item under, which
`recovery_points.list` reads case-sensitively.
Left out, read less often: `security_rules.get` (a block without state, a rule turned, a narrowing),
`virtual_machines.instance_view`, `disks.get`, the extensions and run commands (after a restore
only), `backup_protected_items.list` (posture, the console), the public IPs (posture), and every write.

**The bodies are MEASURED** (the bench, 06/12, scripts/sdk_capture.py, anonymized; `source:
"measured"`): two Linux VMs behind one subnet's NSG — their NICs have none of their own —, that NSG
holding 120 deny rules of Glorfindel's blocks left at the bench (priorities 200 to 790, both ways), an
allow of SSH at 1000 and a deny of everything at 4096; the quarantine NSG on standby, attached to
nothing; a vault with ten nightly backups of the two VMs and no restore, their recovery points listed
newest first. A case the bench did not hold (a NIC with its own NSG, a shared one, a restore's job,
an allow before our deny) is a measured body changed by its test, said there. The restore's property
bag stays the hypothesis the REST reference gave (tests/unit/sdk_bodies/hypotheses/): no restore was
measured. The ids the tests use are read from the bodies.

No Azure, no model, no network (`sdk_mgmt.offline`); every identifier is made up.
"""
from __future__ import annotations

import ast
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from . import sdk_mgmt as m

ROOT = Path(__file__).resolve().parents[2]

TEN = (
    "network.network_security_groups.list_all",
    "network.network_interfaces.list_all",
    "compute.virtual_machines.get",
    "network.network_interfaces.get",
    "network.subnets.get",
    "network.security_rules.list",
    "network.network_security_groups.get",
    "backup.backup_jobs.list",
    "backup.job_details.get",
    "backup.recovery_points.list",
)
MEASURED = (*TEN, "backup.protected_items.get")

# Every `azure.mgmt` operation the adapters call (glorfindel/providers/azure/): how often, what for.
# pass: each pass of the watch (60 s); reassert: each verification of an isolated VM or a block, each
# pass; posture: each posture pass (30 min), each VM; action: each action or its verification;
# recovery: each recovery pass of an isolated VM; rare: a command, the console, a card; write.
INVENTORY = {
    "network.network_security_groups.list_all": "pass — quarantine NSGs, orphan sweep; console, card target",
    "network.network_interfaces.list_all": "pass — orphan sweep; rule poller attribution; console; discovery "
                                           "(SEC2c: who holds an address, the appliances)",
    "compute.virtual_machines.get": "reassert, posture, action — NICs, OS type, disks",
    "network.network_interfaces.get": "reassert, posture, action — NSG, addresses, subnet, public IPs",
    "network.subnets.get": "reassert, posture, action — the subnet's NSG",
    "network.security_rules.list": "reassert, posture, action — precedence, quarantine content, blocks",
    "network.network_security_groups.get": "reassert, posture, action — sharing, quarantine read by id",
    "backup.backup_jobs.list": "recovery, action — the last restore of a VM, a trigger's job",
    "backup.job_details.get": "recovery, action — property bag, status, error details",
    "backup.recovery_points.list": "posture, recovery, action — the newest point, the vault tier",
    "network.security_rules.get": "action, rare — a block without state, a rule turned, a narrowing",
    "network.public_ip_addresses.get": "posture — the NSG audit's public addresses",
    # SEC2b (#1089): the client's network, never blocked — every 10 minutes, the discovery.
    "network.virtual_networks.list_all": "discovery — the VNets' address spaces and subnets (SEC2b)",
    "network.public_ip_addresses.list_all": "discovery — the client's public IPs, what holds each (SEC2b)",
    "network.public_ip_prefixes.list_all": "discovery — the client's public prefixes (SEC2b)",
    "network.load_balancers.list_all": "discovery — the load balancers' private frontends (SEC2b)",
    # ISO15 (#1709): the client's sites over a gateway, a virtual WAN or a circuit — every 10 minutes, the discovery.
    "network.local_network_gateways.list": "discovery — the on-premises ranges of each group's local gateways (ISO15)",
    "network.vpn_sites.list": "discovery — the virtual WAN's VPN sites and their ranges (ISO15)",
    "network.express_route_circuits.list_all": "discovery — the ExpressRoute circuits' advertised public prefixes (ISO15)",
    # ISO15c (#1831): the groups that hold a local gateway, over the whole subscription (azure-mgmt-resource).
    "resource.resources.list": "discovery — the subscription's local gateways listed by type, their groups (ISO15c)",
    "compute.virtual_machines.instance_view": "recovery, rare — power state (recovery; DET1's measure, --live), Run Command's word",
    "compute.disks.get": "recovery — the OS disk's creation time",
    "compute.disks.list": "rare — card target",
    # CPW1 (#2024): the principal a role was assigned to, named when it is a VM's identity (role_names.py).
    "compute.virtual_machines.list_all": "rare — card wrote: each VM's system and user-assigned identities (CPW1)",
    "compute.snapshots.list": "rare — card target",
    "compute.snapshots.get": "rare — an older snapshot's verification",
    "compute.virtual_machine_extensions.list": "recovery, action — replayable scripts",
    "compute.virtual_machine_run_commands.list_by_virtual_machine": "recovery, action — replayable scripts",
    "backup.protected_items.get": "action, recovery, posture — the item's stored names (measured, SDK1b)",
    "backup.backup_protected_items.list": "posture, rare — the vault's inventory",
    "network.security_rules.begin_create_or_update": "write",
    "network.security_rules.begin_delete": "write",
    "network.network_security_groups.begin_create_or_update": "write",
    "network.network_security_groups.update_tags": "write",
    "network.network_interfaces.begin_create_or_update": "write",
    "compute.virtual_machines.begin_run_command": "write",
    "compute.virtual_machines.begin_deallocate": "write",
    "compute.virtual_machines.begin_start": "write",
}


@pytest.fixture(autouse=True)
def _offline(monkeypatch):
    m.offline(monkeypatch)


# ── the bodies' ids, read from the bodies ───────────────────────────────────────────────────────

def _bodies(op: str) -> list[dict]:
    return [r["body"] for r in m.load(op)["responses"]]


def _vm(name: str = "") -> dict:
    """A measured VM: the first, or the one named."""
    return next(v for v in _bodies("compute.virtual_machines.get") if not name or v["name"] == name)


def _nic() -> dict:
    return next(n for n in _bodies("network.network_interfaces.get") if n["id"].lower() == NIC_ID.lower())


def _subnet() -> dict:
    return m.body(m.load("network.subnets.get"))


VM_ID = _vm()["id"]
OTHER_VM_ID = next(v["id"] for v in _bodies("compute.virtual_machines.get") if v["id"] != VM_ID)
NIC_ID = next(n["id"] for n in _vm()["properties"]["networkProfile"]["networkInterfaces"]
              if (n.get("properties") or {}).get("primary", True))
SUBNET_ID = _nic()["properties"]["ipConfigurations"][0]["properties"]["subnet"]["id"]
SUBNET_NSG_ID = _subnet()["properties"]["networkSecurityGroup"]["id"]
NSG_ID = SUBNET_NSG_ID              # the bench's VMs: governed by their subnet's NSG alone
QUARANTINE_ID = next(n["id"] for n in m.items(m.load("network.network_security_groups.list_all"))
                     if n["name"].startswith("nsg-glorfindel-quarantine"))
VAULT_RG, VAULT = re.search(r"resourceGroups/([^/]+)/providers/Microsoft\.RecoveryServices/vaults/([^/?]+)",
                            m.load("backup.backup_jobs.list")["responses"][0]["url"]).groups()


def _name(arm_id: str) -> str:
    return arm_id.rstrip("/").rsplit("/", 1)[-1]


def _rg(arm_id: str) -> str:
    return arm_id.split("/")[4]


def _jobs(vm_id: str, operation: str = "Backup") -> list[dict]:
    """The measured jobs of a VM, as the vault lists them (newest first)."""
    return [j for j in m.items(m.load("backup.backup_jobs.list"))
            if j["properties"]["operation"] == operation and j["properties"]["entityFriendlyName"] == _name(vm_id)]


def _at(text: str) -> datetime:
    return datetime.fromisoformat(text.replace("Z", "+00:00"))


def _points(vm_id: str) -> list[dict]:
    """The measured recovery points of a VM, in the order the vault lists them."""
    cap = m.load("backup.recovery_points.list")
    return next(r["body"]["value"] for r in cap["responses"] if f";{_name(vm_id)}/".lower() in r["url"].lower())


def _arm(*changed: dict) -> m.Arm:
    """Every measured body, those of `changed` in their operation's place."""
    ops = {c["operation"] for c in changed}
    return m.Arm(*[c for c in m.captures() if c["operation"] not in ops], *changed)


def _with(op: str, change, which=None) -> dict:
    """A measured capture of `op`, changed in place by `change(body)`: its first body, or each
    body `which(body)` holds."""
    cap = m.load(op)
    for r in (cap["responses"] if which else cap["responses"][:1]):
        if which is None or which(r["body"]):
            change(r["body"])
    return cap


# ── the utility and the bodies themselves ───────────────────────────────────────────────────────

def test_the_sdks_read_here_are_the_ones_the_image_locks():
    """The SDKs these tests read are the versions Glorfindel's image installs: their models, their
    enums, the API versions they send are production's."""
    from importlib.metadata import version
    locked = (ROOT / "requirements/glorfindel.txt").read_text()
    for pkg in ("azure-mgmt-network", "azure-mgmt-compute", "azure-mgmt-recoveryservicesbackup",
                "azure-mgmt-resource", "azure-core"):
        pin = re.search(rf"^{pkg}==(\S+) \\$", locked, re.MULTILINE)
        assert pin and version(pkg) == pin.group(1), pkg


def test_each_of_the_ten_has_a_measured_body(monkeypatch):
    """Each of the ten, and the protected item, has its file MEASURED at the bench (`source:
    "measured"`, its day): the contracts read only these — the hypotheses they replaced are never
    served, they stay the anonymization's material. Each body's API version is the one the pinned
    SDK sends for it — a new SDK sending another one asks for a body measured again."""
    assert sorted(c["operation"] for c in m.captures()) == sorted(MEASURED)
    assert {c["source"] for c in m.captures()} == {"measured"}
    assert {c["source"] for c in m.captures(hypothesis=True)} == {"hypothesis"}
    arm = m.Arm(*m.captures())
    c = arm.connector(monkeypatch)
    import glorfindel.providers.azure.backup as backup_module
    calls = {
        "network.network_security_groups.list_all": lambda: c.nsg_listing(),
        "network.network_interfaces.list_all": lambda: list(c._network.network_interfaces.list_all()),
        "compute.virtual_machines.get": lambda: c.vm_os(VM_ID),
        "network.network_interfaces.get": lambda: c._nic_nsg_id(NIC_ID),
        "network.subnets.get": lambda: c._get_subnet_nsg(NIC_ID),
        "network.security_rules.list": lambda: c._list_rules({}, _rg(NSG_ID), _name(NSG_ID)),
        "network.network_security_groups.get": lambda: c._nsg_sharing(_rg(NSG_ID), _name(NSG_ID)),
        "backup.backup_jobs.list": lambda: list(c._backup.backup_jobs.list(VAULT, VAULT_RG)),
        "backup.job_details.get": lambda: c.restore_job_status(VAULT, VAULT_RG, _jobs(VM_ID)[0]["name"]),
        "backup.recovery_points.list": lambda: c.check_backup_points(VM_ID, VAULT, VAULT_RG),
        "backup.protected_items.get": lambda: c._is_protected_item(
            c._backup, VAULT, VAULT_RG, *backup_module._backup_item_names(_rg(VM_ID), _name(VM_ID))),
    }
    for op in MEASURED:
        cap = m.load(op)
        assert cap["operation"] == op and cap["source"] == "measured", op
        assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", cap["captured"]), op
        arm.requests.clear()
        calls[op]()
        sent = {re.search(r"api-version=([^&]+)", r["query"]).group(1) for r in arm.requests}
        assert sent == {cap["api_version"]}, op
    assert arm.writes == []


# The names the adapters give an SDK's client (`self._network`, `network`, `client`…): an operation
# group reached on one of them must be called there and then.
CLIENTS = frozenset({"_network", "_compute", "_backup", "network", "compute", "client", "backup_client", "bc",
                     "_resources", "resources"})


def _sdk_groups() -> dict[str, tuple[str, frozenset[str]]]:
    """Every operation group of the four SDKs' clients → its SDK and its operations."""
    arm = m.Arm()
    out = {}
    for sdk, client in (("network", arm.network()), ("compute", arm.compute()), ("backup", arm.backup()),
                        ("resource", arm.resources())):
        for name, ops in vars(client).items():
            if type(ops).__name__.endswith("Operations"):
                out[name] = (sdk, frozenset(n for n in dir(type(ops)) if not n.startswith("_")))
    return out


def _model_fields() -> frozenset[str]:
    """Every field name of the four SDKs' models: `vm.network_profile.network_interfaces` is a
    model's field, not an operation group."""
    import azure.mgmt.compute.models as cm
    import azure.mgmt.network.models as nm
    import azure.mgmt.recoveryservicesbackup.models as bm
    import azure.mgmt.resource.resources.models as rm
    fields = set()
    for module in (nm, cm, bm, rm):
        for cls in vars(module).values():
            if isinstance(cls, type):
                fields |= {k for c in cls.__mro__ for k, v in vars(c).items() if type(v).__name__ == "_RestField"}
    return frozenset(fields)


def _client(node) -> bool:
    return ((isinstance(node, ast.Name) and node.id in CLIENTS)
            or (isinstance(node, ast.Attribute) and node.attr in CLIENTS))


def scan(source: str, groups: dict, fields: frozenset[str]) -> tuple[set[str], list[int]]:
    """The calls `<…>.<group>.<operation>(` of a source, by its syntax tree (a call written on two
    lines is one call), and the lines where an operation group is reached otherwise — kept in a
    name, passed to `getattr`, a client given to `getattr`: an inventory by text would not see what
    is called there."""
    tree = ast.parse(source)
    parents = {child: node for node in ast.walk(tree) for child in ast.iter_child_nodes(node)}
    found, odd = set(), []
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and getattr(node.func, "id", "") == "getattr" and node.args:
            named = node.args[1].value if len(node.args) > 1 and isinstance(node.args[1], ast.Constant) else None
            if _client(node.args[0]) or (named in groups and named not in fields):
                odd.append(node.lineno)
        if not (isinstance(node, ast.Attribute) and node.attr in groups):
            continue
        sdk, ops = groups[node.attr]
        parent = parents.get(node)
        if (isinstance(parent, ast.Attribute) and parent.attr in ops
                and isinstance(parents.get(parent), ast.Call) and parents[parent].func is parent):
            found.add(f"{sdk}.{node.attr}.{parent.attr}")
        elif _client(node.value) or node.attr not in fields:
            odd.append(node.lineno)
    return found, odd


def test_every_azure_mgmt_call_of_the_adapters_is_inventoried():
    """Every call of an SDK's operation group in the adapters, read by their syntax tree, is in
    INVENTORY, and INVENTORY names no call that is gone: a new read is placed among the others, or
    among the ten. A group reached any other way — an alias, `getattr` — fails: it would escape the
    inventory."""
    groups, fields = _sdk_groups(), _model_fields()
    found, odd = set(), []
    for path in sorted((ROOT / "glorfindel/providers/azure").glob("*.py")):
        calls, lines = scan(path.read_text(), groups, fields)
        found |= calls
        odd += [f"{path.name}:{n}" for n in lines]
    assert odd == []
    assert found == set(INVENTORY)
    assert set(TEN) <= set(INVENTORY)
    assert all(op.rsplit(".", 1)[1] in ("get", "list", "list_all") for op in TEN)


def test_the_scan_sees_a_call_on_two_lines_an_alias_and_a_getattr():
    """The scan itself: a call written on two lines is found; an alias of a group, a `getattr` of
    an operation, a `getattr` on a client are said; a model's field is none of them."""
    groups, fields = _sdk_groups(), _model_fields()
    two_lines = "def f(self):\n    return self._network.route_tables\\\n        .get('rg', 'rt')\n"
    assert scan(two_lines, groups, fields) == ({"network.route_tables.get"}, [])
    alias = "def f(self):\n    rt = self._network.route_tables\n    return rt.get('rg', 'rt')\n"
    assert scan(alias, groups, fields)[1] == [2]
    by_name = "def f(self):\n    return getattr(self._network.route_tables, 'get')('rg', 'rt')\n"
    assert scan(by_name, groups, fields)[1]
    by_group = "def f(c):\n    return getattr(c, 'route_tables').get('rg', 'rt')\n"
    assert "route_tables" not in fields and scan(by_group, groups, fields)[1]
    on_client = "def f(self):\n    return getattr(self._network, 'route_tables').get('rg', 'rt')\n"
    assert scan(on_client, groups, fields)[1]
    model = ("def f(vm, nsg):\n    return [n.id for n in vm.network_profile.network_interfaces]"
             " + list(getattr(nsg, 'security_rules', None) or [])\n")
    assert scan(model, groups, fields) == (set(), [])


def test_a_listing_on_two_pages_is_read_whole(monkeypatch):
    """A listing ARM gives on two pages (its `nextLink`, a skip token — the measured one fit on
    one): the SDK's pager reads both, and the watch's pass sees every NSG."""
    cap = m.load("network.network_security_groups.list_all")
    first = cap["responses"][0]
    *head, last = first["body"]["value"]
    path = first["url"].split("?")[0]
    first["body"] = {"value": head, "nextLink": f"{m.ARM}{path}?api-version={cap['api_version']}&$skiptoken=page-2"}
    cap["responses"].append({"url": f"{path}?api-version={cap['api_version']}&$skiptoken=page-2", "status": 200,
                             "body": {"value": [last]}})
    arm = _arm(cap)
    listed = arm.connector(monkeypatch).nsg_listing()
    assert [n.name for n in listed] == [n["name"] for n in head] + [last["name"]]
    assert len(arm.sent("networkSecurityGroups")) == 2


def test_the_in_memory_arm_answers_reads_only(monkeypatch):
    """The utility: a write through the SDK is refused (405) and kept apart — a reader's test sees
    every write it would have sent."""
    from azure.core.exceptions import HttpResponseError
    arm = m.Arm(*m.captures())
    c = arm.connector(monkeypatch)
    with pytest.raises(HttpResponseError) as exc:
        c._network.security_rules.begin_delete(_rg(NSG_ID), _name(NSG_ID), "any").result()
    assert exc.value.status_code == 405 and [w["method"] for w in arm.writes] == ["DELETE"]


# ── 1. network_security_groups.list_all ─────────────────────────────────────────────────────────

def test_the_nsg_listing_through_the_sdk_keeps_its_enums_and_reads_the_quarantine_on_standby(monkeypatch):
    """The listing the watch's pass reads each minute, as the SDK gives it: an enum for a rule's
    access and direction (never « Allow »'s text — the 06/10 bug), the integer priority. Our
    quarantine NSG on standby reads `ok`, by its content (its four denies), holding no NIC — its
    body leaves out `networkInterfaces` and `subnets` both."""
    from azure.mgmt.network.models import NetworkSecurityGroup, SecurityRuleAccess, SecurityRuleDirection
    arm = m.Arm(*m.captures())
    c = arm.connector(monkeypatch)
    nsgs = c.nsg_listing()
    assert all(type(n) is NetworkSecurityGroup for n in nsgs)
    rule = next(r for n in nsgs for r in n.security_rules or [])
    assert type(rule.access) is SecurityRuleAccess and type(rule.direction) is SecurityRuleDirection
    assert str(rule.access) != rule.access.value and type(rule.priority) is int
    quarantine = next(n for n in nsgs if n.id == QUARANTINE_ID)
    assert (quarantine.network_interfaces, quarantine.subnets) == (None, None)
    [q] = c.find_altered_quarantines(nsgs)
    assert (q["status"], q["nics"], q["diff"]) == ("ok", [], [])
    assert q["nsg_id"].lower() == QUARANTINE_ID.lower()
    assert c.find_orphan_rules(nsgs) == []
    assert arm.writes == []


def test_a_quarantine_deny_turned_into_an_allow_reads_altered_through_the_sdk(monkeypatch):
    """Our deny-all turned into an allow by hand (the measured quarantine, changed): `altered`, the
    rule named — the access read by its value."""
    def turn(body):
        q = next(n for n in body["value"] if n["id"] == QUARANTINE_ID)
        deny = next(r for r in q["properties"]["securityRules"] if r["name"] == "glorfindel-quarantine-deny-in")
        deny["properties"]["access"] = "Allow"
    c = _arm(_with("network.network_security_groups.list_all", turn)).connector(monkeypatch)
    [q] = c.find_altered_quarantines(c.nsg_listing())
    assert q["status"] == "altered" and q["diff"] == ["glorfindel-quarantine-deny-in"]


def test_an_nsg_with_our_name_and_no_tag_is_not_ours(monkeypatch):
    """An NSG named like our quarantine, in another group, without tags (the body leaves `tags`
    out: the SDK gives None): not ours, never read as one — and no error."""
    def homonym(body):
        q = next(n for n in body["value"] if n["id"] == QUARANTINE_ID)
        other = {k: v for k, v in q.items() if k != "tags"}
        other["id"] = q["id"].replace(f"/resourceGroups/{m.RG}/", "/resourceGroups/rg-example-09/")
        body["value"].append(other)
    c = _arm(_with("network.network_security_groups.list_all", homonym)).connector(monkeypatch)
    listed = c.find_altered_quarantines(c.nsg_listing())
    assert [_rg(q["nsg_id"]) for q in listed] == [m.RG]


@pytest.mark.parametrize("plurals", ["measured", "absent", "null"])
def test_a_rule_s_empty_absent_or_null_lists_read_as_none(monkeypatch, plurals):
    """A rule's plural fields (`sourceAddressPrefixes`, `destinationPortRanges`…): the bench sends
    them empty (`[]`, measured), the reference left them out, null is read too — our quarantine
    reads `ok` all the same, never raises."""
    def fill(body):
        for n in body["value"]:
            for r in n["properties"].get("securityRules") or []:
                for f in ("sourceAddressPrefixes", "destinationAddressPrefixes", "sourcePortRanges",
                          "destinationPortRanges", "sourceApplicationSecurityGroups"):
                    if plurals == "absent":
                        r["properties"].pop(f, None)
                    elif plurals == "null":
                        r["properties"][f] = None
    cap = _with("network.network_security_groups.list_all", fill)
    if plurals == "measured":
        q = next(n for n in m.items(cap) if n["id"] == QUARANTINE_ID)
        assert all(r["properties"]["sourceAddressPrefixes"] == [] for r in q["properties"]["securityRules"])
    c = _arm(cap).connector(monkeypatch)
    [q] = c.find_altered_quarantines(c.nsg_listing())
    assert q["status"] == "ok"


def test_a_quarantine_whose_rules_are_left_out_reads_altered(monkeypatch):
    """`securityRules` left out of our quarantine's body (the SDK: None): every deny missing,
    `altered` — never `ok`, never an error."""
    def strip(body):
        q = next(n for n in body["value"] if n["id"] == QUARANTINE_ID)
        del q["properties"]["securityRules"]
    c = _arm(_with("network.network_security_groups.list_all", strip)).connector(monkeypatch)
    [q] = c.find_altered_quarantines(c.nsg_listing())
    assert q["status"] == "altered" and "glorfindel-quarantine-deny-in" in q["diff"]


def test_the_console_s_inventory_through_the_sdk(monkeypatch):
    """`list_nsgs` (the console's NSG inventory) on the bench as measured: the subnet's NSG governs
    both VMs through their subnet (its body names no NIC: `networkInterfaces` left out), and the
    blocks left there — 120 rules of Glorfindel — make it « restricted »; the quarantine on standby
    holds its four denies and restricts nothing."""
    c = m.Arm(*m.captures()).connector(monkeypatch)
    by_id = {n["id"].lower(): n for n in c.list_nsgs()}
    assert set(by_id) == {SUBNET_NSG_ID.lower(), QUARANTINE_ID.lower()}
    sub = by_id[SUBNET_NSG_ID.lower()]
    assert [s.lower() for s in sub["subnets"]] == [SUBNET_ID.lower()] and sub["nics"] == []
    assert sub["vms"] == sorted([VM_ID, OTHER_VM_ID])
    blocks = [r for r in m.items(m.load("network.security_rules.list")) if r["name"].startswith("glorfindel-block-")]
    assert (sub["restricted"], sub["glorfindel_rules"], len(blocks)) == (True, 120, 120)
    q = by_id[QUARANTINE_ID.lower()]
    assert (q["quarantine"], q["restricted"], q["glorfindel_rules"], q["vms"]) == (True, False, 4, [])


# ── 2. network_interfaces.list_all ──────────────────────────────────────────────────────────────

def _orphan_rule(body, nic_id: str, ip: str) -> None:
    """A deny of ours left by a NIC that no longer exists, on the subnet's NSG, aimed at `ip`."""
    import hashlib
    nsg = next(n for n in body["value"] if n["id"].lower() == SUBNET_NSG_ID.lower())
    mark = hashlib.sha256(nic_id.lower().encode()).hexdigest()[:32]
    name = f"glorfindel-iso-vm-example-09-nic-example-09-{mark}"
    nsg["properties"]["securityRules"].append({
        "name": name, "id": f"{nsg['id']}/securityRules/{name}",
        "properties": {"access": "Deny", "direction": "Inbound", "priority": 101, "protocol": "*",
                       "sourceAddressPrefix": "*", "destinationAddressPrefixes": [ip],
                       "sourcePortRange": "*", "destinationPortRange": "*", "provisioningState": "Succeeded"}})


def test_the_orphan_sweep_reads_the_nic_listing_through_the_sdk(monkeypatch):
    """The orphan sweep of the watch's pass on the SDK's NICs: the measured ones have no NSG of
    their own (`networkSecurityGroup` left out: None) and sit behind the subnet's. A deny of a
    deleted NIC, added there, aimed at an address one of them holds now, is removable, and names
    what it cuts off."""
    nics = m.items(m.load("network.network_interfaces.list_all"))
    assert all("networkSecurityGroup" not in n["properties"] for n in nics)
    bare = nics[0]
    ip = bare["properties"]["ipConfigurations"][0]["properties"]["privateIPAddress"]
    gone = bare["id"].replace(_name(bare["id"]), "nic-example-09")
    cap = _with("network.network_security_groups.list_all", lambda b: _orphan_rule(b, gone, ip))
    arm = _arm(cap)
    c = arm.connector(monkeypatch)
    [orphan] = c.find_orphan_rules(c.nsg_listing())
    assert orphan["removable"] and orphan["ips"] == [ip]
    [cut] = orphan["cut"]
    assert (cut["ip"], cut["nic_id"], cut["vm_id"]) == (ip, bare["id"], bare["properties"]["virtualMachine"]["id"])
    assert cut["governed_by"] == [SUBNET_NSG_ID.lower()]
    assert arm.writes == []


def test_private_ip_owners_through_the_sdk(monkeypatch):
    """The rule poller's attribution: each measured address to its VM (`enableIPForwarding` false,
    a boolean as JSON reads it); a NIC attached to no VM (`virtualMachine` left out) is nobody's; one
    that forwards packets makes its VM an appliance (changed: the bench has none)."""
    from glorfindel.detection_rules import appliance_owner
    ip = lambda n: n["properties"]["ipConfigurations"][0]["properties"]["privateIPAddress"]  # noqa: E731
    measured = m.items(m.load("network.network_interfaces.list_all"))
    owners = m.Arm(*m.captures()).connector(monkeypatch).private_ip_owners()
    assert {ip(n): owners[ip(n)] for n in measured} == {ip(n): n["properties"]["virtualMachine"]["id"] for n in measured}

    def change(body):
        first, second = body["value"][:2]
        second["properties"]["enableIPForwarding"] = True
        loose = {**first, "id": first["id"] + "-loose", "properties": {
            k: v for k, v in first["properties"].items() if k != "virtualMachine"}}
        loose["properties"]["ipConfigurations"] = [{"name": "ipconfig1", "properties": {
            "privateIPAddress": "10.240.1.99", "subnet": {"id": SUBNET_ID}}}]
        body["value"].append(loose)
    cap = _with("network.network_interfaces.list_all", change)
    owners = _arm(cap).connector(monkeypatch).private_ip_owners()
    first, second = m.items(cap)[:2]
    assert owners[ip(first)] == first["properties"]["virtualMachine"]["id"]
    assert owners[ip(second)] == appliance_owner(second["properties"]["virtualMachine"]["id"])
    assert "10.240.1.99" not in owners


# ── 3. virtual_machines.get ─────────────────────────────────────────────────────────────────────

def test_the_vm_through_the_sdk_names_its_nic_its_os_and_its_disks(monkeypatch):
    """The VM as the SDK gives it: its OS type an enum read as « linux » (the readiness), its managed
    disks (the snapshot's readiness: the OS disk, and the data disks of the VM that has some), its
    NIC — a reference the bench sends with `primary: true`."""
    from azure.mgmt.compute.models import OperatingSystemTypes
    c = m.Arm(*m.captures()).connector(monkeypatch)
    vm = c._compute.virtual_machines.get(_rg(VM_ID), _name(VM_ID))
    assert type(vm.storage_profile.os_disk.os_type) is OperatingSystemTypes
    assert [n.primary for n in vm.network_profile.network_interfaces] == [True]
    for vm_id in (VM_ID, OTHER_VM_ID):
        sp = _vm(_name(vm_id))["properties"]["storageProfile"]
        assert c.vm_os(vm_id) == sp["osDisk"]["osType"].lower() == "linux"
        disks = [_name(d["managedDisk"]["id"]) for d in [sp["osDisk"], *sp["dataDisks"]]]
        assert c.check_compute_access(vm_id) == {"ok": True, "vm": _name(vm_id), "disks": disks}
    assert len(_vm(_name(OTHER_VM_ID))["properties"]["storageProfile"]["dataDisks"]) == 1
    assert c._get_primary_nic_id(_rg(VM_ID), _name(VM_ID)) == NIC_ID


def test_a_vm_whose_body_leaves_out_its_data_disks(monkeypatch):
    """`dataDisks` left out of the body (the bench sends `[]`): the SDK gives None, never [] — the
    snapshot's readiness reads no data disk; it said the VM unreadable (« 'NoneType' object is not
    iterable »)."""
    cap = _with("compute.virtual_machines.get", lambda b: b["properties"]["storageProfile"].pop("dataDisks"))
    out = _arm(cap).connector(monkeypatch).check_compute_access(VM_ID)
    assert out["ok"] is True and len(out["disks"]) == 1


# ── 4–7. network_interfaces.get, subnets.get, network_security_groups.get, security_rules.list ──

def _allow_at(priority: int) -> dict:
    """The rules of the subnet's NSG as measured, the allow of SSH moved to `priority`."""
    def move(body):
        allow = next(r for r in body["value"] if r["properties"]["access"] == "Allow")
        allow["properties"]["priority"] = priority
    return _with("network.security_rules.list", move)


def test_the_nsg_audit_through_the_sdk(monkeypatch):
    """The NSG audit (the posture, each 30 min; the same reads as each verification of an isolated
    VM) on the bench as measured: the VM, its NIC, its subnet, the subnet's NSG and its rules, each
    from the SDK. The NIC has no NSG of its own: the subnet's governs it, a deny there scoped to its
    addresses (another VM sits behind it). The allow of SSH at 1000 comes after the deny an isolation
    (100) or a block (800: the first free slot after the 60 left at the bench) would place: nothing
    said. A public IP Azure does not have (404): said by its code, never an error of the audit."""
    arm = m.Arm(*m.captures())
    c = arm.connector(monkeypatch)
    out = c.check_nsg_access(VM_ID)
    assert out["ok"] is True and out["scope"] == "subnet" and out["nsg"] == f"{_rg(NSG_ID)}/{_name(NSG_ID)}"
    [nic] = out["nsgs"]
    ips = [cfg["properties"]["privateIPAddress"] for cfg in _nic()["properties"]["ipConfigurations"]]
    assert nic["nic_id"] == NIC_ID and nic["ips"] == ips
    assert [p.get("code") for p in nic["public_ips"]] == ["not_found"]
    assert out["precedence"] == []
    [target] = c._get_vm_nic_targets(_rg(VM_ID), _name(VM_ID), allow_no_nsg=True)
    assert (target["scope"], target["nsg_name"], target["nic_has_nsg"]) == ("subnet", _name(SUBNET_NSG_ID), False)
    assert (target["shared_nsg"], target["ip_scoped"], target["subnet_unreadable"]) == (False, True, False)
    assert target["alt_nsg"] is None and target["private_ips"] == ips
    assert target["location"] == _nic()["location"]
    assert arm.writes == []
    # The allow moved before both denies (the bench, changed): both said — access and direction
    # read by their value.
    allow = next(r for r in m.items(m.load("network.security_rules.list")) if r["properties"]["access"] == "Allow")
    out = _arm(_allow_at(90)).connector(monkeypatch).check_nsg_access(VM_ID)
    found = {(p["rule"], p["action"], p["direction"], p["ports"]) for p in out["precedence"]}
    assert found == {(allow["name"], "isolate_vm", "inbound", "22"), (allow["name"], "block_suspicious_ip", "inbound", "22")}


def test_an_allow_between_the_isolation_and_the_next_block_is_said_for_the_block_only(monkeypatch):
    """The allow of SSH moved to 795 (the bench, changed): after the isolation's deny (100), before
    the next block's — whose slot is 800, the 60 blocks left at the bench holding 200 to 790. Only the
    block is said: the slot read from the rules as measured, never « 200 »."""
    used = {r["properties"]["priority"] for r in m.items(m.load("network.security_rules.list"))}
    assert {p for p in range(200, 800, 10)} <= used and 800 not in used
    out = _arm(_allow_at(795)).connector(monkeypatch).check_nsg_access(VM_ID)
    assert {(p["action"], p["direction"]) for p in out["precedence"]} == {("block_suspicious_ip", "inbound")}


def _own_nsg(*nics: str) -> tuple[str, dict]:
    """An NSG of the NIC's own (the bench has none): its body as ARM sends an NSG attached to NICs
    only — `subnets` left out."""
    nsg_id = SUBNET_NSG_ID.replace(_name(SUBNET_NSG_ID), "nsg-example-02")
    return nsg_id, {"id": nsg_id, "name": "nsg-example-02", "location": _nic()["location"],
                    "type": "Microsoft.Network/networkSecurityGroups",
                    "properties": {"securityRules": [], "networkInterfaces": [{"id": n} for n in nics]}}


def _nic_with(nsg_id: str) -> dict:
    return _with("network.network_interfaces.get",
                 lambda b: b["properties"].__setitem__("networkSecurityGroup", {"id": nsg_id}),
                 which=lambda b: b["id"].lower() == NIC_ID.lower())


def test_a_nic_with_its_own_nsg_is_governed_by_both(monkeypatch):
    """A NIC with an NSG of its own (the bench, changed: its own NSG's body leaves out `subnets`, the
    SDK gives None): that NSG governs it alone — an any/any deny there — and the subnet's is the
    other place a deny holds."""
    nsg_id, nsg = _own_nsg(NIC_ID)
    arm = _arm(_nic_with(nsg_id)).serve(nsg_id, nsg)
    [t] = arm.connector(monkeypatch)._get_vm_nic_targets(_rg(VM_ID), _name(VM_ID), allow_no_nsg=True)
    assert (t["scope"], t["nsg_name"], t["nic_has_nsg"], t["shared_nsg"], t["ip_scoped"]) == (
        "nic", "nsg-example-02", True, False, False)
    assert t["alt_nsg"] == {"nsg_rg": _rg(SUBNET_NSG_ID), "nsg_name": _name(SUBNET_NSG_ID)}


def test_an_nsg_attached_to_two_nics_is_shared_through_the_sdk(monkeypatch):
    """The NIC's own NSG attached to the other VM's NIC as well (its `networkInterfaces`): shared —
    an any/any deny there would cut the other VM off; the deny is scoped to the NIC's addresses."""
    other = next(n["id"] for n in _bodies("network.network_interfaces.get") if n["id"].lower() != NIC_ID.lower())
    nsg_id, nsg = _own_nsg(NIC_ID, other)
    arm = _arm(_nic_with(nsg_id)).serve(nsg_id, nsg)
    [t] = arm.connector(monkeypatch)._get_vm_nic_targets(_rg(VM_ID), _name(VM_ID), allow_no_nsg=True)
    assert (t["scope"], t["shared_nsg"], t["ip_scoped"]) == ("nic", True, True)


def test_a_subnet_without_nsg_is_read_as_none_and_an_unread_one_as_unknown(monkeypatch):
    """`networkSecurityGroup` left out of the subnet's body (the bench, changed): no NSG governs the
    NIC — and the subnet READ, never unknown. A subnet the SDK cannot read (403): unknown, never
    « none »."""
    cap = _with("network.subnets.get", lambda b: b["properties"].pop("networkSecurityGroup"), which=lambda b: True)
    [t] = _arm(cap).connector(monkeypatch)._get_vm_nic_targets(_rg(VM_ID), _name(VM_ID), allow_no_nsg=True)
    assert (t["scope"], t["alt_nsg"], t["subnet_unreadable"]) == ("none", None, False)
    arm = m.Arm(*m.captures()).serve(SUBNET_ID, {"error": {"code": "AuthorizationFailed", "message": "no"}}, 403)
    [t] = arm.connector(monkeypatch)._get_vm_nic_targets(_rg(VM_ID), _name(VM_ID), allow_no_nsg=True)
    assert t["subnet_unreadable"] is True


def test_the_rules_of_an_nsg_gone_are_none_and_of_an_unread_one_unknown(monkeypatch):
    """`security_rules.list` of an NSG Azure no longer has (the SDK's ResourceNotFoundError): no
    rules — a block on it reads gone; of an NSG the SDK cannot read (403): unknown (None), never
    « nothing precedes our deny »."""
    assert len(m.Arm(*m.captures()).connector(monkeypatch)._list_rules({}, _rg(NSG_ID), _name(NSG_ID))) == 122
    rules = f"{NSG_ID}/securityRules"
    c = m.Arm(*m.captures()).serve(rules, {"error": {"code": "NotFound", "message": "gone"}}, 404) \
        .connector(monkeypatch)
    assert c._list_rules({}, _rg(NSG_ID), _name(NSG_ID)) == []
    c = m.Arm(*m.captures()).serve(rules, {"error": {"code": "AuthorizationFailed", "message": "no"}}, 403) \
        .connector(monkeypatch)
    assert c._list_rules({}, _rg(NSG_ID), _name(NSG_ID)) is None


def test_a_quarantine_read_by_its_id_through_the_sdk(monkeypatch):
    """`read_quarantine` (a card the listing no longer shows): our NSG read by `get`, by its content
    (the listing's measured body, served by id); gone (404): None."""
    q = next(n for n in m.items(m.load("network.network_security_groups.list_all")) if n["id"] == QUARANTINE_ID)
    c = m.Arm(*m.captures()).serve(q["id"], q).connector(monkeypatch)
    assert c.read_quarantine(q["id"])["status"] == "ok"
    assert m.Arm(*m.captures()).connector(monkeypatch).read_quarantine(q["id"]) is None


# ── 8. backup_jobs.list ─────────────────────────────────────────────────────────────────────────

def test_the_vault_s_jobs_through_the_sdk(monkeypatch):
    """The vault's jobs as the SDK gives them: `properties` the class its `jobType` names (an
    AzureIaaSVMJob, whose `containerName` the base class has not — the bench writes it without the
    `IaasVMContainer;` prefix), its times aware datetimes. The bench restored nothing: no last
    restore, never the night's backup read as one."""
    from azure.mgmt.recoveryservicesbackup.models import AzureIaaSVMJob
    arm = m.Arm(*m.captures())
    c = arm.connector(monkeypatch)
    jobs = list(c._backup.backup_jobs.list(VAULT, VAULT_RG))
    assert all(type(j.properties) is AzureIaaSVMJob for j in jobs)
    assert all(j.properties.start_time.utcoffset() == timedelta(0) for j in jobs)
    assert {j.properties.operation for j in jobs} == {"Backup"}
    assert all(j.properties.container_name.lower().startswith("iaasvmcontainerv2;") for j in jobs)
    since = _at(_jobs(VM_ID)[-1]["properties"]["startTime"]) - timedelta(days=1)
    assert c._last_restore_job(c._backup, VAULT, VAULT_RG, _rg(VM_ID), _name(VM_ID), since) is None
    assert arm.writes == []


def test_the_last_restore_of_the_vm_is_its_own(monkeypatch):
    """The night's backup of the VM turned into a restore (the bench, changed: it restored
    nothing): the last restore since the isolation is that one, its container named, its end aware;
    none after it."""
    restore = _jobs(VM_ID)[0]
    cap = _with("backup.backup_jobs.list", lambda b: next(
        j for j in b["value"] if j["name"] == restore["name"])["properties"].__setitem__("operation", "Restore"))
    c = _arm(cap).connector(monkeypatch)
    since = _at(restore["properties"]["startTime"]) - timedelta(hours=1)
    last = c._last_restore_job(c._backup, VAULT, VAULT_RG, _rg(VM_ID), _name(VM_ID), since)
    assert last["name"] == restore["name"] and last["status"] == restore["properties"]["status"]
    assert last["container_named"] is True and last["end"].endswith("+00:00")
    assert c._last_restore_job(c._backup, VAULT, VAULT_RG, _rg(VM_ID), _name(VM_ID),
                               since + timedelta(days=1)) is None


def test_a_backup_s_job_is_found_for_its_vm_never_the_other_s_of_the_same_night(monkeypatch):
    """A backup's job found after its trigger, as measured: the two VMs' backups of a night start a
    minute apart; each trigger finds its own VM's job — by the job's VM, by its container (the
    bench's, without the `IaasVMContainer;` prefix) — never the other's, newer."""
    c = m.Arm(*m.captures()).connector(monkeypatch)
    for vm_id, other in ((VM_ID, OTHER_VM_ID), (OTHER_VM_ID, VM_ID)):
        job = _jobs(vm_id)[0]
        triggered = _at(job["properties"]["startTime"])
        assert abs(_at(_jobs(other)[0]["properties"]["startTime"]) - triggered) < timedelta(minutes=2)
        for vm_rg in (_rg(vm_id), ""):
            found = c._find_backup_job(c._backup, VAULT, VAULT_RG, "Backup", _name(vm_id), triggered,
                                       attempts=1, delay_s=0, vm_rg=vm_rg)
            assert found is not None and found.name == job["name"], (vm_id, vm_rg)


def test_the_vault_s_listing_sends_its_filter_through_the_pinned_sdk(monkeypatch):
    """ENQ5v (#1221): `backup_jobs.list(..., filter=…)` of the pinned SDK sends `$filter` as the read wrote it, and
    the same jobs come back (what the service does with it stays to measure, `enquete-raisonnee.md` §9.7)."""
    from urllib.parse import parse_qs

    from glorfindel.providers.azure import dossier_reads
    arm = m.Arm(*m.captures())
    c = arm.connector(monkeypatch)
    at = datetime(2026, 11, 10, 2, 35, 56, tzinfo=timezone.utc)
    want = dossier_reads.jobs_filter(at - timedelta(minutes=30), at)
    jobs = list(c._backup.backup_jobs.list(VAULT, VAULT_RG, filter=want))
    assert jobs and len(jobs) == len(list(c._backup.backup_jobs.list(VAULT, VAULT_RG)))
    sent = [parse_qs(r["query"]).get("$filter") for r in arm.requests if r["path"].lower().endswith("/backupjobs")]
    assert sent[0] == [want] and sent[-1] is None
    assert arm.writes == []


def test_a_job_of_a_kind_the_sdk_does_not_know_is_left_aside(monkeypatch):
    """A restore whose `jobType` the SDK does not know (the bench, changed): its base class, without
    `containerName` — the search reads it as unnamed, never raises."""
    restore = _jobs(VM_ID)[0]

    def odd(body):
        j = next(j for j in body["value"] if j["name"] == restore["name"])
        j["properties"].update(operation="Restore", jobType="SomeNewJob")
    c = _arm(_with("backup.backup_jobs.list", odd)).connector(monkeypatch)
    since = _at(restore["properties"]["startTime"]) - timedelta(hours=1)
    last = c._last_restore_job(c._backup, VAULT, VAULT_RG, _rg(VM_ID), _name(VM_ID), since)
    assert last is not None and last["container_named"] is False


# ── 9. job_details.get ──────────────────────────────────────────────────────────────────────────

def test_a_job_s_details_through_the_sdk(monkeypatch):
    """The details of a backup's job, as measured: its status a text (the SDK declares one), its
    property bag a dict — the VM's name, the backup's size, the subscription, nothing more —, its
    keys folded; a snapshot's verification reads `Completed`."""
    from glorfindel.providers.azure.recovery import _bag
    c = m.Arm(*m.captures()).connector(monkeypatch)
    name = _jobs(VM_ID)[0]["name"]
    bag = _bag(c._backup.job_details.get(VAULT, VAULT_RG, name))
    assert set(bag) == {"vm name", "backup size", "vm subscription id"} and bag["vm name"] == _name(VM_ID)
    assert c.restore_job_status(VAULT, VAULT_RG, name) == "Completed"
    assert c.verify_snapshot(f"rsv:{VAULT}/{VAULT_RG}/{name}") == {"verified": True, "method": "rsv_backup", "job": name}


def test_a_restore_s_details_name_the_point_it_restored(monkeypatch):
    """A restore's details (the bench restored nothing: the measured job, its bag the one the REST
    reference gives a restore, `Recovery point time ` with its trailing space — a HYPOTHESIS): the
    keys folded, the point it restored found among the measured ones by the bag's time, to the
    second — its name a number of 19 digits."""
    from glorfindel.providers.azure.recovery import _bag
    name = _jobs(VM_ID)[0]["name"]
    newest = _points(VM_ID)[0]
    t = _at(newest["properties"]["recoveryPointTime"])
    said = f"{t.month}/{t.day}/{t.year} {t.hour % 12 or 12}:{t:%M:%S} {'AM' if t.hour < 12 else 'PM'}"
    hyp = m.body(m.load("backup.job_details.get", hypothesis=True))["properties"]["extendedInfo"]["propertyBag"]
    assert "Recovery point time " in hyp

    def restore(body):
        body["properties"]["operation"] = "Restore"
        bag = body["properties"]["extendedInfo"]["propertyBag"]
        bag.update({k: v for k, v in hyp.items() if k != "VM Name"}, **{"Recovery point time ": said})
    cap = _with("backup.job_details.get", restore, which=lambda b: b["name"] == name)
    c = _arm(cap).connector(monkeypatch)
    bag = _bag(c._backup.job_details.get(VAULT, VAULT_RG, name))
    assert bag["job type"] == "Replace disks" and bag["recovery point time"] == said
    point = c._restored_point(c._backup, bag, VAULT, VAULT_RG, _rg(VM_ID), _name(VM_ID))
    assert point["by"] == "time" and point["name"] == newest["name"] and re.fullmatch(r"\d{19}", point["name"])


def test_a_job_whose_details_carry_no_extended_info(monkeypatch):
    """`extendedInfo` left out of the details (the bench, changed; the SDK: None): an empty bag —
    the point said not named, never an error."""
    from glorfindel.providers.azure.recovery import _bag
    name = _jobs(VM_ID)[0]["name"]
    cap = _with("backup.job_details.get", lambda b: b["properties"].pop("extendedInfo"), which=lambda b: b["name"] == name)
    c = _arm(cap).connector(monkeypatch)
    bag = _bag(c._backup.job_details.get(VAULT, VAULT_RG, name))
    assert bag == {}
    assert c._restored_point(c._backup, bag, VAULT, VAULT_RG, _rg(VM_ID), _name(VM_ID)) == {
        "time": "", "why": "the job does not say which point it restored"}


# ── 10. recovery_points.list ────────────────────────────────────────────────────────────────────

def _check_points(monkeypatch, *changed: dict) -> tuple[dict, list[dict]]:
    c = _arm(*changed).connector(monkeypatch)
    return c.check_backup_points(VM_ID, VAULT, VAULT_RG), c.list_recovery_points(VM_ID, VAULT, VAULT_RG)


def test_the_recovery_points_through_the_sdk(monkeypatch):
    """The VM's points as measured (`nextLink` left out: the last page): each the class its
    `objectType` names, its time an aware datetime, its tiers enums. The bench lists them newest
    first, their names numbers that follow no order of time. The posture's age is the newest
    point's, whatever the order (the bench's, and its reverse); the points for a restore come newest
    first — by their time, never their name —, each said in the vault tier by its tier's value."""
    from azure.mgmt.recoveryservicesbackup.models import IaasVMRecoveryPoint, RecoveryPointTierType
    import glorfindel.providers.azure.backup as backup_module
    arm = m.Arm(*m.captures())
    c = arm.connector(monkeypatch)
    container, item = backup_module._backup_item_names(_rg(VM_ID), _name(VM_ID))
    points = list(c._backup.recovery_points.list(VAULT, VAULT_RG, "Azure", container, item))
    assert all(type(p.properties) is IaasVMRecoveryPoint for p in points)
    assert all(type(t.type) is RecoveryPointTierType for p in points for t in p.properties.recovery_point_tier_details)
    times = [p.properties.recovery_point_time for p in points]
    assert times == sorted(times, reverse=True) and len(points) == len(_points(VM_ID))
    names = [p.name for p in points]
    assert names != sorted(names, reverse=True) and names != sorted(names)
    newest = times[0]
    reverse = _with("backup.recovery_points.list", lambda b: b["value"].reverse(), which=lambda b: True)
    for changed in ((), (reverse,)):
        out, listed = _check_points(monkeypatch, *changed)
        assert out["ok"] is True and out["points"] == len(points)
        age = (datetime.now(timezone.utc) - newest).total_seconds() / 3600
        assert abs(out["latest_age_h"] - age) <= 0.2
        assert [p["name"] for p in listed] == names
        assert listed[0]["time"] == newest.isoformat() and all(p["vault_tier"] for p in listed)
    assert arm.writes == []


def test_a_point_whose_vault_tier_is_gone_is_not_in_the_vault_tier(monkeypatch):
    """A point whose `HardenedRP` tier reads `Deleted` (the bench, changed: each of its points holds
    its vault tier, the older ones their snapshot gone): not in the vault tier — the enum compared by
    its value, both ways."""
    def drop(body):
        for p in body["value"]:
            for t in p["properties"]["recoveryPointTierDetails"]:
                if t["type"] == "HardenedRP":
                    t["status"] = "Deleted"
    _, listed = _check_points(monkeypatch, _with("backup.recovery_points.list", drop, which=lambda b: True))
    assert [p["vault_tier"] for p in listed] == [False] * len(_points(VM_ID))


# ── the protected item (protected_items.get) ────────────────────────────────────────────────────

def test_the_protected_item_s_stored_names_are_read_from_its_id(monkeypatch):
    """The VM's item as the vault stores it (measured): its names read from its id —
    `IaasVMContainer;iaasvmcontainerv2;<group>;<vm>` and `VM;iaasvmcontainerv2;<group>;<vm>`, the
    canonical ones, case included —, never from its `containerName`, which the bench writes without
    the `IaasVMContainer;` prefix: the points read under it would be another container's. The item
    is protected, its last point the newest listed."""
    import glorfindel.providers.azure.backup as backup_module
    c = m.Arm(*m.captures()).connector(monkeypatch)
    canonical = backup_module._backup_item_names(_rg(VM_ID), _name(VM_ID))
    item = c._backup.protected_items.get(VAULT, VAULT_RG, "Azure", *canonical)
    assert item.properties.container_name == canonical[0].split(";", 1)[1]
    assert item.properties.last_recovery_point == _at(_points(VM_ID)[0]["properties"]["recoveryPointTime"])
    for vm_id in (VM_ID, OTHER_VM_ID):
        names = backup_module._backup_item_names(_rg(vm_id), _name(vm_id))
        assert c._resolve_backup_item_names(c._backup, VAULT, VAULT_RG, _rg(vm_id), _name(vm_id)) == names
        assert c._is_protected_item(c._backup, VAULT, VAULT_RG, *names) is True


def test_a_protected_item_without_points_is_said_pending_and_without_item_unlinked(monkeypatch):
    """No point served (the bench, changed): the protected item read — protected, its first backup
    pending; without the item (404): not linked to the vault."""
    import glorfindel.providers.azure.backup as backup_module
    names = backup_module._backup_item_names(_rg(VM_ID), _name(VM_ID))
    item = (f"/subscriptions/{m.SUB}/resourceGroups/{VAULT_RG}/providers/Microsoft.RecoveryServices/vaults/{VAULT}"
            f"/backupFabrics/Azure/protectionContainers/{names[0]}/protectedItems/{names[1]}")
    arm = m.Arm(*m.captures()).serve(f"{item}/recoveryPoints", {"value": []})
    out = arm.connector(monkeypatch).check_backup_points(VM_ID, VAULT, VAULT_RG)
    assert (out["ok"], out["protected"], out["no_recovery_point"]) == (False, True, True)
    arm.serve(item, {"error": {"code": "BMSUserErrorDataSourceObjectNotFound", "message": "no"}}, 404)
    out = arm.connector(monkeypatch).check_backup_points(VM_ID, VAULT, VAULT_RG)
    assert (out["ok"], out["protected"]) == (False, False)
