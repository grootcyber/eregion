"""An in-memory Azure network for the invariant tests (L24).

Just enough of azure-mgmt-network and azure-mgmt-compute for AzureConnector's
isolation paths, with Azure's semantics where they matter:
- a `get` returns a copy: changing it does nothing until `begin_create_or_update`;
- a missing resource raises ResourceNotFoundError (status 404); deleting a missing rule
  succeeds, as an ARM DELETE does;
- names are case-insensitive (ARM resource names are; assumed for rule names too);
- an NSG lists the NICs and subnets attached to it;
- two rules of one NSG can't share a priority in the same direction;
- a rule to Azure's DNS must have "*" as its source (InvalidDNSExfilSourceTag, measured);
- attaching an NSG that doesn't exist fails, and so does attaching one of another
  region (the error code is assumed, not measured); a NIC can carry an Azure Policy
  that refuses any NSG other than the one the customer designed for it;
- an NSG attached to a NIC or a subnet can't be deleted (assumed:
  InUseNetworkSecurityGroupCannotBeDeleted);
- `write_denied`: every write is refused (403) — the role was removed, a deny
  assignment, a resource lock;
- `unreadable`: NSGs the identity can no longer read (its role removed on their group,
  expired under PIM) — a HYPOTHESIS, not measured (I1S, #231): ARM filters a
  subscription-wide listing by the caller's rights, so `list_all` leaves them out
  WITHOUT an error, while a call on one of them (get, its rules, a write, a NIC joined
  to it) is refused (403);
- Run Command's shell script doesn't run on a Windows VM (assumed); held running on demand
  (`hold_run_commands`, DRN1: 302 s under the quarantine, measured once, 09/11), ended by the test;
- the sessions a VM holds open (ISO6, `fake_sessions.py`): judged by the NSGs when they open, never
  closed by a rule (measured on the bench, 08/12), closed by the `ss -K` of a drain or a block's cut;
- Azure Backup (REC1, #668): a vault's restore jobs (`backup_jobs.list`, `job_details.get`, the
  point a job restored in its property bag — by its time, US style with a trailing space in the
  key, or by its id: both unmeasured — and its « Job Type »), the VM's recovery points, its power
  state, its OS disk and when it was created (a restore in place puts a new one), the activity log
  (each Run Command, who ran it: `caller`, its operation; one tried on a VM that does not run is
  refused, logged Started then Failed, `Conflict`, `OperationNotAllowed`, the model as it was —
  measured 09/11, REC1b; LEV3c, Q19, read on 08/12: a Run Command or a deallocation that succeeds is
  logged Started, Accepted under one operationId, its Succeeded under one of its own, whose
  `correlationId` is the first — the generic `log` keeps one operationId, its correlationId), and what Run Command v1 last said (the GUEST's word: the output of the
  last command, written again when a restored disk boots and replays it — measured once,
  2026-10-05, the ransomware replayed —, or whatever root writes). The instance view carries it
  only when a test sets `view_run_command`: on the bench (09/11), it never does;
- the door of the lift (LEV2, #690; docs/design/levee-probation.md §4): the activity log read
  through its REST API (`rest`: `eventtypes/management/values`, `$filter` on `resourceUri` or
  `resourceGroupName` and the window, pages of `page_size` linked by `nextLink`), every operation
  under its caller and its status, children of the VM and rules of an NSG under their own id, an
  event that lands late (`delay_s`); the role assignments at every scope (a listing gives those at,
  above and below it), their definitions (wildcards, notActions, dataActions), the PIM
  eligibilities; a read refused (`rest_denied`: 403, a scope H0 does not read). HYPOTHESES, to
  measure on the bench (LEV2): the exact filter on `resourceUri` gives the resource alone, never
  its children (H9; `uri_children` plays the other answer); each operation is logged under the
  resource the table of §4.1 names (H7); an orphan assignment reads `principalType: Unknown`
  (H11); the event of a rule's write carries its request body (`properties.requestbody`).
- a rule's name (ISO19, R-B14): letters, digits, `_`, `.` and `-`, starting with a letter or a digit,
  ending with a letter, a digit or `_`, 80 characters at most — any other refused (400,
  `InvalidResourceName`), so an IPv6 address kept with its `:` in a name is. The rule of Microsoft's
  documentation on resource naming (Microsoft.Network, securityRules): a HYPOTHESIS, to measure on the bench.
- an NSG's limits (BLK2b4, docs/design/blocage-groupe.md §10): a rule's priority from 100 to 4096; 2,000 rules
  per NSG; 6,000 IP addresses and ranges on the sources of all its rules, 6,000 on their destinations (`*` and a
  service tag not counted) — past any, refused (400). The figures of Azure's limits page, read on 07/12/2026.
  The priority's range MEASURED on the bench on 21/12/2026 (M4): Azure refuses 90, « Allowed range 100-4096 »
  (SecurityRuleInvalidPriority) — no rule spared, the quarantine's forensic ones neither (QPR1, #2153; R-A10 of
  docs/design/registre-isolation.md). The others each a HYPOTHESIS, to measure on the bench (M1–M3, M5). Judged on
  a write by the SDK (what Glorfindel writes: a rule, or an NSG with its rules, since QPR1); an NSG with its rules
  refused whole is inferred, to measure on the bench (only the priority's range is measured, SUI4). A test that
  seeds its world by `_put_rule` (a customer's rule, a tampering) is not held to them.

`open_flows` evaluates traffic as Azure does, independently of the connector's own
helpers: inbound crosses the subnet's NSG then the NIC's, outbound the reverse; in each
NSG the first rule that matches, by priority, decides; the default rules come last; no
NSG lets everything through. Azure's platform addresses (DNS, IMDS) are left out of the
probes: an NSG doesn't filter them without their service tags. Each probe is tried from each
of `SOURCE_PORTS` — the attacker, or the VM, picks its own source port: a rule's source ports
count, each probe tried from those ports and from each side of every source port range a rule of
the NIC's NSGs names —, and an application security group on a rule's side holds the addresses
of the ip-configurations that carry it (`add_vm`'s `asgs`), in the flow's VNet, never another
(ISO5, R-D17, R-D18).
HYPOTHESIS, never measured on the bench: Azure reads a group in a rule that way.

Faults: `chaos(op, phase, write)` is called before every call and after every write. It
can raise a transient error (429) or `Crash` — a BaseException, so it goes through the
connector's `except Exception` the way a killed process would.
"""
from __future__ import annotations

import copy
import ipaddress
import json
import re
import threading
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from azure.core.exceptions import HttpResponseError, ResourceNotFoundError

SUB = "/subscriptions/s"
# The client tool of a USER's token (the Azure CLI, the portal): one appid for the whole tenant
# (activity.py, `token_identities`), never the user's (LEV2, review round 1). A placeholder.
TOOL_APPID = "0000c11a-0000-0000-0000-000000000000"
RUN_COMMAND_ACTION = "Microsoft.Compute/virtualMachines/runCommand/action"
DEALLOCATE_ACTION = "Microsoft.Compute/virtualMachines/deallocate/action"


class _Journal(list):
    """The journal of the writes, and who made each one (`by`, the name of the thread that called the
    API, in step with the entries): of two operations at once (a race, L27), which one wrote — the
    test's own record, never the code's (A0). MAC1 (#1178): a release refused at the VM's lock
    wrote nothing, which the count of the writes alone can't tell beside the other operation's."""

    def __init__(self):
        super().__init__()
        self.by: list[str] = []

    def append(self, entry) -> None:
        self.by.append(threading.current_thread().name)
        super().append(entry)

    # Every other way in keeps `by` in step (MAC1's review): an entry never added without its writer.
    def extend(self, entries) -> None:
        for entry in entries:
            self.append(entry)

    def __iadd__(self, entries):
        self.extend(entries)
        return self

    def insert(self, index, entry) -> None:
        n = len(self)
        at = max(0, min(n, index + n if index < 0 else index))
        self.by.insert(at, threading.current_thread().name)
        super().insert(at, entry)


class Crash(BaseException):
    """The process dies here."""


def vm_id(rg: str, name: str) -> str:
    return f"{SUB}/resourceGroups/{rg}/providers/Microsoft.Compute/virtualMachines/{name}"


def nic_id(rg: str, name: str) -> str:
    return f"{SUB}/resourceGroups/{rg}/providers/Microsoft.Network/networkInterfaces/{name}"


def nsg_id(rg: str, name: str) -> str:
    return f"{SUB}/resourceGroups/{rg}/providers/Microsoft.Network/networkSecurityGroups/{name}"


def subnet_id(rg: str, vnet: str, name: str) -> str:
    return f"{SUB}/resourceGroups/{rg}/providers/Microsoft.Network/virtualNetworks/{vnet}/subnets/{name}"


def public_ip_id(rg: str, name: str) -> str:
    return f"{SUB}/resourceGroups/{rg}/providers/Microsoft.Network/publicIPAddresses/{name}"


# A rule's name as Azure takes it (ISO19, R-B14; documented, never measured): see the docstring.
RULE_NAME = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9_.-]{0,78}[A-Za-z0-9_])?")

# An NSG's limits (BLK2b4, §10; Azure's limits page, read on 07/12/2026): HYPOTHESES, to measure on the bench (M1–M3,
# M5); the priority's range measured since (M4, QPR1).
PRIORITY_MIN, PRIORITY_MAX = 100, 4096      # measured on the bench on 21/12/2026 (M4): Azure refuses 90
RULES_PER_NSG = 2000                        # HYPOTHESIS, to measure on the bench (M3)
PREFIXES_PER_SIDE = 6000                    # HYPOTHESIS, to measure on the bench (M2)


def _ip_prefixes(rec: dict, side: str) -> int:
    """The IP addresses and ranges a rule names on one side: `*`, `any` and a service tag are not."""
    n = 0
    for v in [rec.get(f"{side}_address_prefix")] + list(rec.get(f"{side}_address_prefixes") or []):
        try:
            ipaddress.ip_network(str(v or "").strip(), strict=False)
        except ValueError:
            continue
        n += 1
    return n


def _over_limits(nsg: dict, rec: dict) -> str:
    """Why Azure refuses `rec` in `nsg` by its limits (the message), "" when it takes it."""
    prio = rec.get("priority")
    if isinstance(prio, int) and not PRIORITY_MIN <= prio <= PRIORITY_MAX:
        return (f"(SecurityRuleInvalidPriority) {rec['name']}: priority {prio} is outside "
                f"{PRIORITY_MIN}-{PRIORITY_MAX}")
    rules = {**nsg["rules"], rec["name"].lower(): rec}
    if len(rules) > RULES_PER_NSG:
        return f"(SecurityRulesLimitReached) {rec['name']}: more than {RULES_PER_NSG} rules in the NSG"
    for side in ("source", "destination"):
        if (n := sum(_ip_prefixes(r, side) for r in rules.values())) > PREFIXES_PER_SIDE:
            return (f"(SecurityRuleAddressPrefixesLimitReached) {rec['name']}: {n} addresses on the {side}s of "
                    f"the NSG's rules, more than {PREFIXES_PER_SIDE}")
    return ""


def key(resource_id: str) -> str:
    return (resource_id or "").rstrip("/").lower()


def _error(cls, status: int, message: str):
    exc = cls(message=message)
    exc.status_code = status
    return exc


def not_found(what: str):
    return _error(ResourceNotFoundError, 404, f"(ResourceNotFound) {what} was not found.")


def throttled(op: str):
    return _error(HttpResponseError, 429, f"(TooManyRequests) {op}: retry later")


_RULE_FIELDS = (
    "name", "priority", "direction", "access", "protocol",
    "source_address_prefix", "source_address_prefixes",
    "destination_address_prefix", "destination_address_prefixes",
    "source_port_range", "source_port_ranges", "destination_port_range", "destination_port_ranges",
    "source_application_security_groups", "destination_application_security_groups",
    "description",
)


def _text(value) -> str:
    return str(getattr(value, "value", value) or "")


def _rule_record(rule) -> dict:
    rec = {f: copy.deepcopy(getattr(rule, f, None)) for f in _RULE_FIELDS}
    rec["direction"] = _text(rec["direction"])
    rec["access"] = _text(rec["access"])
    rec["protocol"] = _text(rec["protocol"]) or None
    return rec


class _Done:
    def __init__(self, value=None):
        self._value = value

    def result(self, timeout=None):
        return self._value

    def done(self):
        return True


class _Running:
    """A Run Command Azure accepted and still runs (DRN1: 302 s under the quarantine, 09/11): not
    done, its result the last poll's — no output, as `LROPoller.result(timeout)` gives it at its
    deadline — until the test ends it (`FakeAzure.end_run_commands`)."""

    def __init__(self, az, value, vm: dict, op: str):
        self.az, self._value, self._vm, self._error, self._done, self._op = az, value, vm, None, False, op

    def result(self, timeout=None):
        if not self._done:
            return SimpleNamespace(value=None)
        if self._error is not None:
            raise self._error
        return self._value

    def done(self):
        return self._done

    def status(self):
        return ("Failed" if self._error is not None else "Succeeded") if self._done else "InProgress"

    def end(self, error=None) -> None:
        self._done, self._error = True, error
        self.az.log_run_command(self._vm["id"], ("Failed" if error is not None else "Succeeded",),
                                {"http": "Conflict", "message": str(error)} if error is not None else None,
                                op=self._op)


class FakeAzure:
    def __init__(self, chaos=None):
        self.chaos = chaos or (lambda op, phase, write: None)
        self.nsgs: dict[str, dict] = {}
        self.nics: dict[str, dict] = {}
        self.subnets: dict[str, dict] = {}
        self.vms: dict[str, dict] = {}
        self.write_denied = False
        self.unreadable: set[str] = set()       # NSG keys: left out of a listing, 403 on a call
        # Every write that went through the API — Glorfindel's, since the test plays
        # everyone else by editing the dicts — and the rules it wrote (nsg key, name):
        # I2 by author, without asking the code what it meant to do.
        self.journal: _Journal = _Journal()
        self.authored: set[tuple[str, str]] = set()
        # IPS1a: the public IP resources (`add_public_ip`), and every read of one.
        self.public_ips: dict[str, dict] = {}
        self.public_ip_reads: list[tuple[str, str]] = []
        self.network = SimpleNamespace(
            network_interfaces=_Nics(self), network_security_groups=_Nsgs(self),
            security_rules=_Rules(self), subnets=_Subnets(self), public_ip_addresses=_PublicIps(self))
        self.compute = SimpleNamespace(virtual_machines=_Vms(self), virtual_machine_extensions=_Extensions(self),
                                       virtual_machine_run_commands=_ManagedRunCommands(self))
        # Azure Backup (REC1): one vault, its restore jobs, each VM's recovery points.
        self.jobs: list[dict] = []
        self.jobs_default_range: timedelta | None = None     # ENQ5v: the unfiltered listing's range, unmeasured
        self.jobs_filter_by = "start"                         # ENQ5v: what the filter's bounds compare to, unmeasured
        self.points: dict[str, list[dict]] = {}
        self.backup = SimpleNamespace(backup_jobs=_Jobs(self), job_details=_JobDetails(self),
                                      recovery_points=_Points(self), protected_items=_Items(self))
        # The control plane's memory (REC1): each managed disk's creation, and the activity log —
        # who ran each Run Command (`caller`: the identity the next calls are made under; the test
        # sets it) and when (`clock`, which a test may move).
        self.disks: dict[str, dict] = {}
        self.activity: list[dict] = []
        self.operations = 0
        self.caller = "h0-identity"
        # Whether the instance view carries Run Command v1's word (`instanceView.extensions`):
        # measured on the bench (09/11, REC1b), never — before a restore, after it, after a replayed
        # neutralization. A test that reads the guest's word sets it.
        self.view_run_command = False
        self.clock = lambda: datetime.now(timezone.utc)
        self.compute.disks = _Disks(self)
        # DRN1: Run Commands held running until the test ends them (`end_run_commands`).
        self.hold_run_commands = False
        self.running: list[_Running] = []
        # ISO6: the sessions each VM holds open (fake_sessions.py: a rule never closes one, `ss -K` does).
        self.sessions: dict[str, tuple[dict, list[dict]]] = {}
        self.opened = 0
        # LEV2: the REST surface read by the door's facts — the activity log in pages, the role
        # assignments, their definitions, the eligibilities; `rest_denied`: substrings of a path
        # whose read answers 403 (a scope H0 does not read); `rest_calls`: every GET, in order.
        self.page_size = 50
        self.uri_children = False
        self.rest_denied: set[str] = set()
        # LEV3: a path's substring → (status, code) of ARM's refusal — the tenant without PIM answers the
        # read of eligibilities 400 AadPremiumLicenseRequired (measured 12/11, H2).
        self.rest_refused: dict[str, tuple[int, str]] = {}
        self.rest_calls: list[tuple[str, dict]] = []
        self._next: dict[str, tuple[list, int]] = {}
        self.assignments: list[dict] = []
        self.eligibilities: list[dict] = []
        self.roles: dict[str, dict] = {}
        # DOS4: each VM's host metrics (`metric`), a whole answer of the metrics' API set by a test
        # (`metrics_body`: a shape ARM does not document), each VM's availability (Resource Health).
        self.metrics: dict[str, list[dict]] = {}
        self.metrics_body: dict | None = None
        self.health: dict[str, dict] = {}
        for name, perms in BUILTIN_ROLES.items():
            self.define_role(name, **perms)

    # ── building the customer's world ──────────────────────────────────────────

    def add_nsg(self, rg: str, name: str, rules=(), location="westeurope", tags=None) -> str:
        rid = nsg_id(rg, name)
        self.nsgs[key(rid)] = {"id": rid, "location": location, "tags": dict(tags or {}),
                               "rules": {}}
        for r in rules:
            self._put_rule(self.nsgs[key(rid)], _rule_record(r))
        return rid

    def add_public_ip(self, rg: str, name: str, address: str | None) -> str:
        """A public IP resource in `rg`; `address` None: not allocated yet (a dynamic IP on a
        stopped VM). Put on a NIC by its id in `add_vm`'s `public_ips`."""
        rid = public_ip_id(rg, name)
        self.public_ips[key(rid)] = {"id": rid, "address": address}
        return rid

    def add_subnet(self, rg: str, vnet: str, name: str, nsg: str | None, prefixes=None) -> str:
        """`prefixes`: its address ranges as Azure gives them (`address_prefixes`), none by default (ISO12c)."""
        rid = subnet_id(rg, vnet, name)
        self.subnets[key(rid)] = {"id": rid, "nsg": nsg, **({"prefixes": list(prefixes)} if prefixes else {})}
        return rid

    def add_scale_set_ip_config(self, subnet: str, rg: str, vmss: str, instance: int = 0) -> str:
        """An ip-configuration of a scale set's instance (an AKS node pool's) in `subnet`: Azure lists it on the
        subnet (`…/virtualMachineScaleSets/<vmss>/virtualMachines/<n>/networkInterfaces/…`), never in the NIC
        listing of the subscription (`network_interfaces.list_all`, ISO7a's review). Its id."""
        rid = (f"{SUB}/resourceGroups/{rg}/providers/Microsoft.Compute/virtualMachineScaleSets/"
               f"{vmss}/virtualMachines/{instance}/networkInterfaces/{vmss}-nic/ipConfigurations/ipconfig1")
        self.subnets[key(subnet)].setdefault("scale_set_ip_configs", []).append(rid)
        return rid

    def add_vm(self, rg: str, name: str, nics: list[dict], os_type="Linux", data_disks: int = 0,
               identities=()) -> str:
        """nics: [{rg, name, ips, subnet, nsg, policy, location, forwarding, public_ips, asgs, ip_subnets}] —
        `policy`: an Azure Policy refusing any NSG on this NIC other than its own `nsg`;
        `forwarding`: IP forwarding on (`enable_ip_forwarding`: an appliance, a hub's firewall —
        SEC-A4); `public_ips`, `asgs`: ids on its IP configuration (LEV2) — `asgs` a list for each
        of its ip-configurations, or {ip: [ids]} for each one its own (ISO5); `ip_subnets`: {ip: subnet
        id} for an ip-configuration in another subnet than `subnet` (ISO7a, R-A12). `data_disks`: how many
        managed data disks; `identities`: the user-assigned identities it carries (LEV2)."""
        ids = []
        for n in nics:
            rid = nic_id(n["rg"], n["name"])
            self.nics[key(rid)] = {"id": rid, "location": n.get("location", "westeurope"),
                                   "nsg": n.get("nsg"),
                                   "design_nsg": n.get("nsg"), "ips": list(n["ips"]),
                                   "subnet": n["subnet"], "policy": bool(n.get("policy")),
                                   "forwarding": bool(n.get("forwarding")),
                                   "public_ips": list(n.get("public_ips") or []),
                                   "asgs": copy.deepcopy(n.get("asgs") or []),
                                   **({"ip_subnets": dict(n["ip_subnets"])} if n.get("ip_subnets") else {})}
            ids.append(rid)
        rid = vm_id(rg, name)
        disk = self._new_disk(rg, f"{name}-osdisk", datetime(2026, 1, 1, tzinfo=timezone.utc))
        data = [self._new_disk(rg, f"{name}-data{i}", datetime(2026, 1, 1, tzinfo=timezone.utc))
                for i in range(data_disks)]
        self.vms[key(rid)] = {"id": rid, "nics": ids, "os": os_type, "power": "running",
                              "last_output": "", "said": None, "extensions": [], "managed": [],
                              "os_disk": disk, "data_disks": data, "identities": list(identities)}
        return rid

    def _new_disk(self, rg: str, name: str, created: datetime) -> str:
        rid = f"{SUB}/resourceGroups/{rg}/providers/Microsoft.Compute/disks/{name}"
        self.disks[key(rid)] = {"id": rid, "time_created": created}
        return rid

    def end_run_commands(self, error=None) -> None:
        """Every Run Command held running ends now: succeeded, or failed with `error` (DRN1)."""
        for r in self.running:
            r.end(error)
        self.running.clear()

    def cut_run_command(self, vm: str, text: str, status: str = "Accepted",
                        http: str | None = None, message: str | None = None) -> None:
        """A Run Command by `caller` that never finished — cut by the deallocation (`Accepted`,
        `Started`) or `Failed` (`http`, `message`: its `properties.statusCode` and
        `statusMessage`; by default an agent's failure once begun): logged so, and its settings
        left in the VM model all the same (a restored disk replays them); the guest said nothing
        of it."""
        v = self.vms[key(vm)]
        v["last_output"] = f"Enable succeeded:\n[stdout]\n{text}\n[stderr]\n"
        failed = {"http": http, "message": message if message is not None else (
            '{"status":"Failed","error":{"code":"VMAgentStatusCommunicationError",'
            '"message":"VM has reported a failure when processing extension RunCommandLinux."}}')}
        self.log_run_command(v["id"], ("Started", status) if status != "Started" else ("Started",),
                             failed if status == "Failed" else None)

    def log_run_command(self, resource_id: str, statuses, failed: dict | None = None,
                        op: str | None = None) -> str:
        """One Run Command operation in the activity log, by `caller`, now: its events (`statuses`,
        under one `operationId`), the `Failed` one carrying `failed` ({"http", "message"}). `op`: an
        operation already logged, its later events (DRN1: a Run Command held running, then ended).
        LEV3c (Q19, the log of two restores of the bench read on 08/12): its `Succeeded` under an
        operationId of its own, its `correlationId` the operation's (that of its Started, Accepted); a
        refusal's `Failed` under the operation's (measured, REC1b)."""
        if op is None:
            op = self._new_op()
        at = self.clock()
        for s in statuses:
            self.activity.append({"resource_id": resource_id, "op": RUN_COMMAND_ACTION, "status": s, "at": at,
                                  "caller": self.caller, "op_id": self._new_op() if s == "Succeeded" else op,
                                  "corr": op, "failed": failed if s == "Failed" else None})
        return op

    def _new_op(self) -> str:
        self.operations += 1
        return f"op-{self.operations:05d}"

    def deallocate(self, vm: str, failed: bool = False) -> None:
        """The VM deallocated (`az vm deallocate`, what `glorfindel restore` does before the vault
        restores): a Run Command on it is refused (REC1b). Logged under `caller`, now, as the bench's
        activity log of 09/11 gives it — LEV3c (Q19, read again on 08/12): its Started and Accepted under
        one operationId, its Succeeded under one of its own, its correlationId the first.
        `failed` (ISO8, r1): the operation began, then failed — its Started, then its Failed, the VM
        left as it was (one operationId, as a refused Run Command's)."""
        if not failed:
            self.vms[key(vm)]["power"] = "deallocated"
            self.sessions.pop(key(vm), None)        # ISO6: a VM stopped holds no session
        op = self._new_op()
        at = self.clock()
        for s in (("Started", "Failed") if failed else ("Started", "Accepted", "Succeeded")):
            self.activity.append({"resource_id": self.vms[key(vm)]["id"], "op": DEALLOCATE_ACTION, "status": s,
                                  "at": at, "caller": self.caller,
                                  "op_id": self._new_op() if s == "Succeeded" else op, "corr": op,
                                  "failed": None})

    def activity_log(self, resource_id: str, since: str) -> list[dict]:
        """The activity log's events on a resource since a moment, as its REST API gives them: the
        caller as the bench measured it for every identity (09/11: `caller` and `claims.oid` the
        object id, `claims.appid` its appId — the fake gives one id for both), and, on a failure,
        `properties.statusCode`, `subStatus` and `properties.statusMessage` (their shape: assumed
        from ARM's documented events, unmeasured)."""
        start = datetime.fromisoformat(since.replace("Z", "+00:00"))
        out = []
        for e in self.activity:
            if key(e["resource_id"]) != key(resource_id) or e["at"] < start:
                continue
            ev = {"caller": e["caller"], "claims": {"appid": e["caller"], "oid": e["caller"]},
                  "operationName": {"value": e["op"]}, "status": {"value": e["status"]},
                  "operationId": e.get("op_id", ""), "correlationId": e.get("corr", e.get("op_id", "")),
                  "eventTimestamp": e["at"].isoformat(),
                  "resourceId": e["resource_id"], "subStatus": {"value": ""}, "properties": {}}
            failed = e.get("failed")
            if failed:
                ev["properties"] = {"eventCategory": "Administrative", "statusMessage": failed["message"],
                                    **({"statusCode": failed["http"]} if failed["http"] else {})}
                ev["subStatus"] = {"value": failed["http"] or "", "localizedValue": failed["http"] or ""}
            out.append(ev)
        return out

    # ── the door's facts (LEV2) ─────────────────────────────────────────────────

    def log(self, resource_id: str, op: str, statuses=("Started", "Succeeded"), caller: str | None = None,
            at: datetime | None = None, delay_s: float = 0.0, body: dict | None = None,
            failed: dict | None = None, claims: dict | None = None, user: str | None = None,
            category: str = "Administrative", lasts_s: float = 0.0) -> str:
        """One operation in the activity log, under `caller` (the next calls' by default), at `at`
        (now): its events under one operationId, the `Failed` one carrying `failed` ({"http",
        "message"}); `body`: the request body its events carry (a rule's write); `delay_s`: how
        late it lands in the log; `claims`: the token's claims, as given. `user`: a USER's UPN, the
        event's caller; `caller` is then its object id, and its token's appid the client tool's,
        common to every user (TOOL_APPID: the shape documented for a delegated token, unmeasured).
        DOS4: `category`, the event's (`ResourceHealth`, …); `lasts_s`, its last event that long after
        its first (a duration by operationId)."""
        if user is not None:
            claims = {"appid": TOOL_APPID,
                      "http://schemas.microsoft.com/identity/claims/objectidentifier": caller or self.caller,
                      "http://schemas.xmlsoap.org/ws/2005/05/identity/claims/upn": user,
                      "http://schemas.microsoft.com/identity/claims/scope": "user_impersonation"}
            caller = user
        self.operations += 1
        op_id = f"op-{self.operations:05d}"
        when = at or self.clock()
        for i, s in enumerate(statuses):
            last = i == len(statuses) - 1 and i > 0
            self.activity.append({"resource_id": resource_id, "op": op, "status": s,
                                  "at": when + timedelta(seconds=lasts_s) if last else when,
                                  "caller": caller or self.caller, "op_id": op_id,
                                  "failed": failed if s == "Failed" else None, "body": body,
                                  "delay_s": delay_s, "claims": claims, "category": category})
        return op_id

    def define_role(self, name: str, actions=(), not_actions=(), data_actions=(), not_data_actions=()) -> str:
        rid = f"{SUB}/providers/Microsoft.Authorization/roleDefinitions/role-{name.lower().replace(' ', '-')}"
        self.roles[key(rid)] = {"id": rid, "properties": {"roleName": name, "permissions": [{
            "actions": list(actions), "notActions": list(not_actions), "dataActions": list(data_actions),
            "notDataActions": list(not_data_actions)}]}}
        return rid

    def role_id(self, name: str) -> str:
        return next(r["id"] for r in self.roles.values() if r["properties"]["roleName"] == name)

    def assign(self, scope: str, principal: str, role: str, principal_type: str = "ServicePrincipal",
               eligible: bool = False) -> str:
        """A role assignment (or, `eligible`, a PIM eligibility) of `role` to `principal` at `scope`."""
        into = self.eligibilities if eligible else self.assignments
        # Never an id given twice (LEV3: an assignment removed, then another made, kept apart as ARM does).
        self._assigned = getattr(self, "_assigned", 0) + 1
        aid = f"{scope.rstrip('/')}/providers/Microsoft.Authorization/{'roleEligibilityScheduleInstances' if eligible else 'roleAssignments'}/a-{self._assigned:04d}"
        into.append({"id": aid, "properties": {"scope": scope, "principalId": principal,
                                               "principalType": principal_type, "roleDefinitionId": self.role_id(role)}})
        return aid

    def _event(self, e: dict) -> dict:
        claims = e.get("claims") if e.get("claims") is not None else {"appid": e["caller"], "oid": e["caller"]}
        ev = {"caller": e["caller"], "claims": claims,
              "operationName": {"value": e["op"]}, "status": {"value": e["status"]},
              "operationId": e.get("op_id", ""), "correlationId": e.get("corr", e.get("op_id", "")),
              "eventTimestamp": e["at"].isoformat(),
              "submissionTimestamp": (e["at"] + timedelta(seconds=e.get("delay_s") or 0)).isoformat(),
              "resourceId": e["resource_id"], "resourceGroupName": _group(e["resource_id"]),
              "eventDataId": f"{e.get('op_id', '')}-{e['status']}-{key(e['resource_id'])}",
              "category": {"value": e.get("category") or "Administrative"},
              "subStatus": {"value": ""}, "properties": {}}
        if e.get("body") is not None:
            ev["properties"]["requestbody"] = json.dumps(e["body"])
        failed = e.get("failed")
        if failed:
            ev["properties"].update({"eventCategory": "Administrative", "statusMessage": failed["message"],
                                     **({"statusCode": failed["http"]} if failed["http"] else {})})
            ev["subStatus"] = {"value": failed["http"] or "", "localizedValue": failed["http"] or ""}
        return ev

    def rest(self, url: str, params: dict | None) -> dict:
        """A GET on ARM, as AzureConnector._arm_get makes it: a page, and its nextLink."""
        self.rest_calls.append((url, dict(params or {})))
        self.chaos("rest.get", "before", False)
        path = url.removeprefix("https://management.azure.com")
        if path.startswith("/fake-next/"):
            token = path.split("/")[2]
            items, at = self._next.pop(token)
            return self._page(items, at)
        from glorfindel.providers.azure.door import ArmError
        for denied in self.rest_denied:
            if denied.lower() in path.lower():
                raise ArmError(403, "AuthorizationFailed")
        for refused, (status, code) in self.rest_refused.items():
            if refused.lower() in path.lower():
                raise ArmError(status, code)
        low = path.lower()
        if low.endswith("/providers/microsoft.insights/eventtypes/management/values"):
            return self._page(self._activity_rest(params or {}), 0)
        if low.endswith("/providers/microsoft.insights/metrics"):
            return self._metrics_rest(path.rsplit("/providers/", 1)[0], params or {})
        if low.endswith("/providers/microsoft.resourcehealth/availabilitystatuses/current"):
            vm = path.rsplit("/providers/", 1)[0]
            if key(vm) not in self.health:
                raise RuntimeError("HTTP 404 ResourceNotFound")
            return copy.deepcopy(self.health[key(vm)])
        if low.endswith("/providers/microsoft.authorization/roleassignments"):
            return self._page(_at_scope(self.assignments, path.rsplit("/providers/", 1)[0]), 0)
        if low.endswith("/providers/microsoft.authorization/roleeligibilityscheduleinstances"):
            return self._page(_at_scope(self.eligibilities, path.rsplit("/providers/", 1)[0], above_only=True), 0)
        if "/providers/microsoft.authorization/roledefinitions/" in low:
            role = self.roles.get(key(path))
            if role is None:
                raise RuntimeError("HTTP 404 RoleDefinitionDoesNotExist")
            return copy.deepcopy(role)
        raise RuntimeError(f"HTTP 400 the fake does not read {path}")

    # ── DOS4: the host's metrics, the health, the vault's backup jobs (shapes from the documentation,
    # unmeasured: DH2, DH4, DH7) ──────────────────────────────────────────────────────────────────

    def metric(self, vm: str, name: str, minute: datetime, average: float | None, maximum: float | None = None,
               delay_s: float = 0.0) -> None:
        """One point of a VM's host metric at `minute` (`PT1M`), given by ARM `delay_s` after its minute."""
        self.metrics.setdefault(key(vm), []).append({"name": name, "at": minute, "average": average,
                                                     "maximum": maximum, "delay_s": delay_s})

    def _metrics_rest(self, vm: str, params: dict) -> dict:
        if self.metrics_body is not None:
            return copy.deepcopy(self.metrics_body)
        start, end = (datetime.fromisoformat(x.replace("Z", "+00:00")) for x in params["timespan"].split("/"))
        names = params["metricnames"].split(",")
        now = self.clock()
        value = []
        for name in names:
            data = [{"timeStamp": p["at"].isoformat(), "average": p["average"], "maximum": p["maximum"]}
                    for p in self.metrics.get(key(vm), []) if p["name"] == name and start <= p["at"] <= end
                    and p["at"] + timedelta(seconds=p["delay_s"]) <= now]
            value.append({"name": {"value": name}, "unit": "BytesPerSecond", "timeseries": [{"data": data}]})
        return {"value": value}

    def backup_job(self, vm: str, start: datetime, end: datetime | None = None, status: str = "Completed",
                   operation: str = "Backup", container: bool = True) -> str:
        """A job of the vault on `vm` (a scheduled backup by default)."""
        name = f"job-{len(self.jobs) + 1:04d}"
        self.jobs.append({"name": name, "vm": key(vm), "status": status, "start": start, "end": end,
                          "operation": operation, "container": container, "point": "", "bag": "none"})
        return name

    def _page(self, items: list, at: int) -> dict:
        page = items[at:at + self.page_size]
        out = {"value": copy.deepcopy(page)}
        if at + self.page_size < len(items):
            token = f"t{len(self.rest_calls):05d}"
            self._next[token] = (items, at + self.page_size)
            out["nextLink"] = f"https://management.azure.com/fake-next/{token}"
        return out

    def _activity_rest(self, params: dict) -> list[dict]:
        import re
        f = params.get("$filter", "")
        ge = re.search(r"eventTimestamp ge '([^']+)'", f)
        le = re.search(r"eventTimestamp le '([^']+)'", f)
        uri = re.search(r"resourceUri eq '([^']+)'", f)
        group = re.search(r"resourceGroupName eq '([^']+)'", f)
        if not ge or not (uri or group):
            raise RuntimeError("HTTP 400 BadRequest: the filter needs eventTimestamp and a resource")
        start = datetime.fromisoformat(ge.group(1).replace("Z", "+00:00"))
        end = datetime.fromisoformat(le.group(1).replace("Z", "+00:00")) if le else None
        now = self.clock()
        out = []
        for e in self.activity:
            if e["at"] < start or (end is not None and e["at"] > end):
                continue
            if e["at"] + timedelta(seconds=e.get("delay_s") or 0) > now:
                continue                       # not in the log yet
            rid = key(e["resource_id"])
            if uri:
                want = key(uri.group(1))
                if not (rid == want or (self.uri_children and rid.startswith(want + "/"))):
                    continue
            elif _group(e["resource_id"]).lower() != group.group(1).lower():
                continue
            out.append(self._event(e))
        return sorted(out, key=lambda ev: ev["eventTimestamp"], reverse=True)   # the newest first

    # ── Azure Backup (REC1) ─────────────────────────────────────────────────────

    def add_point(self, vm: str, name: str, at: datetime) -> None:
        """A recovery point of the VM, taken at `at` (UTC)."""
        self.points.setdefault(key(vm), []).append({"name": name, "time": at})

    def restore(self, vm: str, point: str, start: datetime, end: datetime | None,
                status: str = "Completed", bag: str = "time", power: str = "running",
                boot_after_s: float = 60.0, kind: str = "replace", container: bool = True) -> str:
        """The vault restores `point` from start to end (None: still running). `kind`: "replace"
        (« Replace disks », in place: new disks on the VM, created during the job; done, the VM
        is left `power`; running, its restored disk replays the last Run Command of the VM model
        `boot_after_s` after the end — the agent writes its output again, 2026-10-05), "disks"
        (« Restore disks ») or "new_vm" (« Create new virtual machine »): elsewhere, the isolated
        VM as it was. `bag`: how the job names the point — "time" (« Recovery point time  »,
        US style), "id" (« Recovery Point Id »), "none". `container`: the job names its
        container. Returns the job's name."""
        v = self.vms[key(vm)]
        name = f"job-{len(self.jobs) + 1:04d}"
        self.jobs.append({"name": name, "vm": key(vm), "status": status if end is not None else "InProgress",
                          "start": start, "end": end, "point": point, "bag": bag, "kind": kind,
                          "container": container})
        if kind != "replace" or end is None:
            return name
        # Its disks swapped mid-job, whatever its end: a job that fails late (the VM not started
        # again, a step after the swap) has replaced them too — assumed, never a proof of success.
        rg = vm.split("/")[4]
        v["os_disk"] = self._new_disk(rg, f"{vm.rsplit('/', 1)[-1]}-osdisk-{name}", start + (end - start) / 2)
        if status == "Completed":
            v["power"] = power
            if power == "running" and v["last_output"]:
                v["said"] = {"message": v["last_output"], "time": end + timedelta(seconds=boot_after_s)}
        return name

    def delete_nsg(self, rid: str) -> bool:
        """The customer deletes an NSG — refused while it governs a NIC or a subnet."""
        if any(key(n["nsg"]) == key(rid) for n in self.nics.values()) or \
                any(key(s["nsg"]) == key(rid) for s in self.subnets.values()):
            return False
        return self.nsgs.pop(key(rid), None) is not None

    def snapshot(self) -> dict:
        return copy.deepcopy({"nsgs": self.nsgs, "nics": self.nics, "subnets": self.subnets,
                              "vms": self.vms})

    # ── plumbing ────────────────────────────────────────────────────────────────

    def call(self, op: str, write: bool, fn):
        self.chaos(op, "before", write)
        if write and self.write_denied:
            raise _error(HttpResponseError, 403,
                         f"(AuthorizationFailed) {op}: the client does not have authorization")
        out = fn()
        if write:
            self.chaos(op, "after", write)
        return out

    def nsg(self, rg: str, name: str) -> dict:
        self.readable(nsg_id(rg, name))
        n = self.nsgs.get(key(nsg_id(rg, name)))
        if n is None:
            raise not_found(f"networkSecurityGroups/{name}")
        return n

    def readable(self, rid: str) -> None:
        if key(rid) in self.unreadable:
            raise _error(HttpResponseError, 403, f"(AuthorizationFailed) {rid.rsplit('/', 1)[-1]}: "
                                                 "the client does not have authorization")

    @staticmethod
    def _put_rule(nsg: dict, rec: dict) -> None:
        # Measured on the bench (2026-10-08): a rule to Azure's DNS must have "*" as its
        # source — it can't be scoped to one VM's addresses.
        dst = [rec.get("destination_address_prefix")] + list(rec.get("destination_address_prefixes") or [])
        src = [rec.get("source_address_prefix")] + list(rec.get("source_address_prefixes") or [])
        if any((d or "").lower() == "azureplatformdns" for d in dst) and [v for v in src if v] != ["*"]:
            raise _error(HttpResponseError, 400,
                         f"(InvalidDNSExfilSourceTag) {rec['name']}: DNS Exfiltration Tags must have "
                         '"*" as a sourceaddressPrefix')
        for other in nsg["rules"].values():
            if (other["name"].lower() != rec["name"].lower()
                    and other["direction"].lower() == rec["direction"].lower()
                    and other["priority"] == rec["priority"]):
                raise _error(HttpResponseError, 400,
                             f"(SecurityRuleConflict) {rec['name']} and {other['name']} share "
                             f"priority {rec['priority']} ({rec['direction']})")
        nsg["rules"][rec["name"].lower()] = rec

    def nsg_view(self, n: dict):
        return SimpleNamespace(
            id=n["id"], name=n["id"].rsplit("/", 1)[-1], location=n["location"],
            tags=dict(n["tags"]),
            security_rules=[SimpleNamespace(**r) for r in n["rules"].values()],
            network_interfaces=[SimpleNamespace(id=c["id"]) for c in self.nics.values()
                                if key(c["nsg"]) == key(n["id"])],
            subnets=[SimpleNamespace(id=s["id"]) for s in self.subnets.values()
                     if key(s["nsg"]) == key(n["id"])],
        )


class _Nics:
    def __init__(self, az: FakeAzure):
        self.az = az

    def _get(self, rg, name) -> dict:
        n = self.az.nics.get(key(nic_id(rg, name)))
        if n is None:
            raise not_found(f"networkInterfaces/{name}")
        return n

    def get(self, rg, name):
        def read():
            n = self._get(rg, name)
            vm = next((v["id"] for v in self.az.vms.values() if key(n["id"]) in {key(x) for x in v["nics"]}), None)
            return SimpleNamespace(
                id=n["id"], location=n["location"],
                enable_ip_forwarding=n.get("forwarding", False),
                virtual_machine=SimpleNamespace(id=vm) if vm else None,
                network_security_group=SimpleNamespace(id=n["nsg"]) if n["nsg"] else None,
                ip_configurations=[SimpleNamespace(
                    private_ip_address=ip, subnet=SimpleNamespace(id=subnet_of(n, ip)),
                    # `public_ips[i]` None: this configuration has none (IPS1a).
                    public_ip_address=(SimpleNamespace(id=n["public_ips"][i])
                                       if i < len(n.get("public_ips") or []) and n["public_ips"][i]
                                       else None),
                    application_security_groups=[SimpleNamespace(id=a) for a in asgs_of(n, ip)])
                    for i, ip in enumerate(n["ips"])])
        return self.az.call("nic.get", False, read)

    def begin_create_or_update(self, rg, name, nic):
        def write():
            n = self._get(rg, name)
            new = getattr(getattr(nic, "network_security_group", None), "id", None)
            if new:
                self.az.readable(new)
                if key(new) not in self.az.nsgs:
                    raise _error(HttpResponseError, 400,
                                 f"(InvalidResourceReference) {new} referenced by {name} was not found.")
                if self.az.nsgs[key(new)]["location"] != n["location"]:
                    raise _error(HttpResponseError, 400,
                                 f"(InvalidResourceReference) {new} is not in the region of {name}")
                if n["policy"] and key(new) != key(n["design_nsg"]):
                    raise _error(HttpResponseError, 403,
                                 f"(RequestDisallowedByPolicy) NSG on {name} not allowed")
            before = n["nsg"]
            n["nsg"] = self.az.nsgs[key(new)]["id"] if new else None
            self.az.journal.append({"op": "nic.write", "nic": key(n["id"]), "before": before, "after": n["nsg"]})
            return _Done()
        return self.az.call("nic.write", True, write)

    def list_all(self):
        return self.az.call("nic.list", False, lambda: [self.get(*_rg_name(n["id"]))
                                                        for n in self.az.nics.values()])


class _Nsgs:
    def __init__(self, az: FakeAzure):
        self.az = az

    def get(self, rg, name):
        return self.az.call("nsg.get", False, lambda: self.az.nsg_view(self.az.nsg(rg, name)))

    def begin_create_or_update(self, rg, name, model):
        def write():
            rid = nsg_id(rg, name)
            self.az.readable(rid)
            n = {"id": rid, "location": getattr(model, "location", None) or "westeurope",
                 "tags": dict(getattr(model, "tags", None) or {}), "rules": {}}
            for r in getattr(model, "security_rules", None) or []:
                # QPR1: the NSG's limits on its rules too, a write by the SDK — refused whole (the docstring).
                if over := _over_limits(n, rec := _rule_record(r)):
                    raise _error(HttpResponseError, 400, over)
                FakeAzure._put_rule(n, rec)
            before = self.az.nsgs.get(key(rid))
            self.az.journal.append({"op": "nsg.write", "nsg": key(rid), "before_tags": (
                dict(before["tags"]) if before else None), "after_tags": dict(n.get("tags") or {})})
            self.az.nsgs[key(rid)] = n
            self.az.authored |= {(key(rid), r) for r in n["rules"]}
            return _Done(self.az.nsg_view(n))
        return self.az.call("nsg.write", True, write)

    def list_all(self):
        return self.az.call("nsg.list", False, lambda: [self.az.nsg_view(n) for k, n in self.az.nsgs.items()
                                                        if k not in self.az.unreadable])

    def update_tags(self, rg, name, tags_object):
        def write():
            n = self.az.nsg(rg, name)
            after = dict(getattr(tags_object, "tags", None) or {})
            self.az.journal.append({"op": "nsg.tags", "nsg": key(n["id"]), "before_tags": dict(n["tags"]),
                                    "after_tags": after})
            n["tags"] = after
            return self.az.nsg_view(n)
        return self.az.call("nsg.tags", True, write)


class _Rules:
    def __init__(self, az: FakeAzure):
        self.az = az

    def list(self, rg, nsg_name):
        return self.az.call("rule.list", False, lambda: [
            SimpleNamespace(**r) for r in self.az.nsg(rg, nsg_name)["rules"].values()])

    def get(self, rg, nsg_name, name):
        def read():
            r = self.az.nsg(rg, nsg_name)["rules"].get(name.lower())
            if r is None:
                raise not_found(f"securityRules/{name}")
            return SimpleNamespace(**r)
        return self.az.call("rule.get", False, read)

    def begin_create_or_update(self, rg, nsg_name, name, rule):
        def write():
            if not RULE_NAME.fullmatch(name or ""):
                raise _error(HttpResponseError, 400, f"(InvalidResourceName) Resource name {name} is invalid. "
                                                     "The name can be up to 80 characters long. It must begin with "
                                                     "a word character, and it must end with a word character or "
                                                     "with '_'. The name may contain word characters or '.', '-', "
                                                     "'_'.")
            rec = _rule_record(rule)
            rec["name"] = name
            nsg = self.az.nsg(rg, nsg_name)
            before = nsg["rules"].get(name.lower())
            if over := _over_limits(nsg, rec):   # BLK2b4: the NSG's limits on a write by the SDK, HYPOTHESES (§10)
                raise _error(HttpResponseError, 400, over)
            FakeAzure._put_rule(nsg, rec)
            k = (key(nsg["id"]), name.lower())
            self.az.journal.append({"op": "rule.write", "nsg": k[0], "rule": k[1],
                                    "existed": before is not None, "authored": k in self.az.authored})
            self.az.authored.add(k)
            return _Done(SimpleNamespace(**rec))
        return self.az.call("rule.write", True, write)

    def begin_delete(self, rg, nsg_name, name):
        def write():
            nsg = self.az.nsg(rg, nsg_name)
            k = (key(nsg["id"]), name.lower())
            if nsg["rules"].pop(name.lower(), None) is not None:
                self.az.journal.append({"op": "rule.delete", "nsg": k[0], "rule": k[1],
                                        "existed": True, "authored": k in self.az.authored})
            return _Done()
        return self.az.call("rule.delete", True, write)


class _Subnets:
    def __init__(self, az: FakeAzure):
        self.az = az

    def get(self, rg, vnet, name):
        def read():
            s = self.az.subnets.get(key(subnet_id(rg, vnet, name)))
            if s is None:
                raise not_found(f"subnets/{name}")
            # Its ip-configurations, by id (`<NIC id>/ipConfigurations/<name>`), as Azure lists them on the
            # subnet: the orphan sweep reads which NICs sit behind a subnet's NSG (ISO7a, R-C02).
            return SimpleNamespace(id=s["id"], network_security_group=(
                SimpleNamespace(id=s["nsg"]) if s["nsg"] else None), address_prefix=None,
                address_prefixes=list(s.get("prefixes") or []) or None, ip_configurations=[
                SimpleNamespace(id=f'{n["id"]}/ipConfigurations/ipconfig{i}')
                for n in self.az.nics.values() for i, ip in enumerate(n["ips"]) if key(subnet_of(n, ip)) == key(s["id"])]
                + [SimpleNamespace(id=c) for c in s.get("scale_set_ip_configs") or []])
        return self.az.call("subnet.get", False, read)


class _PublicIps:
    """`publicIPAddresses.get` (IPS1a): the address, None while not allocated; 403 on an id in
    `unreadable`; every read in `public_ip_reads` (rg, name), in order."""
    def __init__(self, az: FakeAzure):
        self.az = az

    def get(self, rg, name):
        def read():
            rid = public_ip_id(rg, name)
            self.az.public_ip_reads.append((rg, name))
            self.az.readable(rid)
            p = self.az.public_ips.get(key(rid))
            if p is None:
                raise not_found(f"publicIPAddresses/{name}")
            return SimpleNamespace(id=p["id"], ip_address=p["address"])
        return self.az.call("public_ip.get", False, read)


class _Vms:
    def __init__(self, az: FakeAzure):
        self.az = az

    def _get(self, rg, name) -> dict:
        v = self.az.vms.get(key(vm_id(rg, name)))
        if v is None:
            raise not_found(f"virtualMachines/{name}")
        return v

    def get(self, rg, name):
        def read():
            v = self._get(rg, name)
            return SimpleNamespace(
                id=v["id"],
                network_profile=SimpleNamespace(network_interfaces=[
                    SimpleNamespace(id=n, primary=i == 0) for i, n in enumerate(v["nics"])]),
                storage_profile=SimpleNamespace(os_disk=SimpleNamespace(
                    os_type=v["os"], managed_disk=SimpleNamespace(id=v.get("os_disk")) if v.get("os_disk") else None),
                    data_disks=[SimpleNamespace(managed_disk=SimpleNamespace(id=d)) for d in v.get("data_disks") or []]),
                identity=SimpleNamespace(user_assigned_identities={i: SimpleNamespace() for i in v.get("identities") or []})
                if v.get("identities") else None,
                tags=dict(v.get("tags") or {}))            # LEV3: the zone, read at the isolation
        return self.az.call("vm.get", False, read)

    def begin_run_command(self, rg, name, command):
        def run():
            v = self._get(rg, name)
            if v["os"] == "Windows" and getattr(command, "command_id", "") == "RunShellScript":
                raise _error(HttpResponseError, 409,
                             f"(Conflict) RunShellScript is not supported on the Windows VM {name}")
            if v.get("power", "running") != "running":
                # Measured on the bench (09/11, REC1b): on a deallocated VM, ARM refuses the command —
                # logged Started then Failed, Conflict, OperationNotAllowed, under its real caller —
                # and the VM model is left as it was. The message's text is assumed.
                text = (f"Operation 'RunCommand' is not allowed on VM '{name}' since the VM is "
                        f"{v['power']}.")
                self.az.log_run_command(v["id"], ("Started", "Failed"), {
                    "http": "Conflict",
                    "message": '{"error":{"code":"OperationNotAllowed","message":"' + text + '"}}'})
                raise _error(HttpResponseError, 409, f"(OperationNotAllowed) {text}")
            script = list(getattr(command, "script", None) or [])
            # One `echo '<text>'` prints its text (the neutralization, REC1); anything else is the
            # session drain, as before.
            line = script[0] if len(script) == 1 else ""
            said = (line.split("'", 2)[1] if line.startswith(("echo '", "Write-Output '")) and line.count("'") == 2
                    else "glorfindel-drain-remaining=0")
            from .fake_sessions import ran          # ISO6: a drain cuts the sessions its filter names
            said = ran(self.az, v, script) or said
            message = f"Enable succeeded:\n[stdout]\n{said}\n[stderr]\n"
            # The VM model's last command, the agent's word of it (the instance view), and the
            # control plane's record of who ran it (the activity log, REC1).
            v["last_output"] = message
            v["said"] = {"message": message, "time": self.az.clock()}
            value = SimpleNamespace(value=[SimpleNamespace(message=message)])
            if self.az.hold_run_commands:               # DRN1: Started now, its end when the test ends it
                op = self.az.log_run_command(v["id"], ("Started",))
                self.az.running.append(_Running(self.az, value, v, op))
                return self.az.running[-1]
            self.az.log_run_command(v["id"], ("Started", "Accepted", "Succeeded"))   # a long operation (LEV3c)
            return _Done(SimpleNamespace(value=[SimpleNamespace(message=message)]))
        return self.az.call("vm.run_command", True, run)

    def instance_view(self, rg, name):
        def read():
            v = self._get(rg, name)
            handler = "RunCommandWindows" if v["os"] == "Windows" else "RunCommandLinux"
            exts = [SimpleNamespace(name=handler, type=f"Microsoft.CPlat.Core.{handler}", statuses=[
                SimpleNamespace(code="ProvisioningState/succeeded", message=v["said"]["message"],
                                time=v["said"]["time"])])] if v.get("said") and self.az.view_run_command else []
            # DOS4: the extensions' states an agent reports (`view_extensions`: [(name, type, code, time)]),
            # and a planned maintenance (`maintenance`: its fields), as the test sets them.
            exts += [SimpleNamespace(name=n, type=t, statuses=[SimpleNamespace(code=c, time=at)])
                     for n, t, c, at in v.get("view_extensions") or []]
            m = v.get("maintenance")
            return SimpleNamespace(statuses=[SimpleNamespace(code="ProvisioningState/succeeded"),
                                             SimpleNamespace(code=f"PowerState/{v.get('power', 'running')}")],
                                   extensions=exts,
                                   maintenance_redeploy_status=SimpleNamespace(**m) if m else None)
        return self.az.call("vm.instance_view", False, read)


class _Extensions:
    """The VM's extensions (`extensions`: [(name, publisher, type)]), Run Command's handler once it ran."""

    def __init__(self, az: FakeAzure):
        self.az = az

    def list(self, rg, name):
        def read():
            v = self.az.compute.virtual_machines._get(rg, name)
            items = [SimpleNamespace(name=n, as_dict=(lambda p=p, t=t: {"properties": {"publisher": p, "type": t}}))
                     for n, p, t in v.get("extensions", [])]
            if v.get("said"):
                handler = "RunCommandWindows" if v["os"] == "Windows" else "RunCommandLinux"
                items.append(SimpleNamespace(name=handler, as_dict=lambda h=handler: {
                    "properties": {"publisher": "Microsoft.CPlat.Core", "type": h}}))
            return SimpleNamespace(value=items)
        return self.az.call("vm.extensions", False, read)


class _Disks:
    def __init__(self, az: FakeAzure):
        self.az = az

    def get(self, rg, name):
        def read():
            d = self.az.disks.get(key(f"{SUB}/resourceGroups/{rg}/providers/Microsoft.Compute/disks/{name}"))
            if d is None:
                raise not_found(f"disks/{name}")
            return SimpleNamespace(id=d["id"], time_created=d["time_created"])
        return self.az.call("disk.get", False, read)


class _ManagedRunCommands:
    def __init__(self, az: FakeAzure):
        self.az = az

    def list_by_virtual_machine(self, rg, name):
        return self.az.call("vm.run_commands", False, lambda: [
            SimpleNamespace(name=n) for n in self.az.compute.virtual_machines._get(rg, name).get("managed", [])])


def _vm_of_item(az: FakeAzure, item: str) -> dict:
    """The VM a backup item names (`VM;iaasvmcontainerv2;<rg>;<vm>`), whatever its case."""
    parts = str(item or "").split(";")
    if len(parts) < 4:
        raise not_found(f"protectedItems/{item}")
    v = az.vms.get(key(vm_id(parts[-2], parts[-1])))
    if v is None:
        raise not_found(f"protectedItems/{item}")
    return v


class _Items:
    def __init__(self, az: FakeAzure):
        self.az = az

    def get(self, vault, rg, fabric, container, item):
        def read():
            v = _vm_of_item(self.az, item)
            vrg, vname = _rg_name(v["id"])
            return SimpleNamespace(id=(f"{SUB}/resourceGroups/{rg}/providers/Microsoft.RecoveryServices/vaults/"
                                       f"{vault}/backupFabrics/Azure/protectionContainers/"
                                       f"IaasVMContainer;iaasvmcontainerv2;{vrg};{vname}/protectedItems/"
                                       f"VM;iaasvmcontainerv2;{vrg};{vname}"))
        return self.az.call("backup.item", False, read)


class _Points:
    def __init__(self, az: FakeAzure):
        self.az = az

    def list(self, vault, rg, fabric, container, item):
        def read():
            v = _vm_of_item(self.az, item)
            return [SimpleNamespace(name=p["name"], properties=SimpleNamespace(
                recovery_point_time=p["time"], recovery_point_tier_details=[]))
                for p in self.az.points.get(key(v["id"]), [])]
        return self.az.call("backup.points", False, read)


# What a job's property bag calls each kind of restore (« Replace disks » as the fake has it since
# REC1; the others as the portal names the options — unmeasured).
_JOB_TYPES = {"replace": "Replace disks", "disks": "Restore disks", "new_vm": "Create new virtual machine"}


def _job_view(az: FakeAzure, j: dict, details: bool = False):
    v = az.vms[j["vm"]]
    vrg, vname = _rg_name(v["id"])
    bag = {}
    if details:
        at = next((p["time"] for p in az.points.get(j["vm"], []) if p["name"] == j["point"]), None)
        bag = {"Job Type": _JOB_TYPES[j.get("kind", "replace")]}
        if j["bag"] == "time" and at is not None:
            bag["Recovery point time "] = at.strftime("%m/%d/%Y %I:%M:%S %p")
        elif j["bag"] == "id":
            bag["Recovery Point Id"] = j["point"]
    return SimpleNamespace(name=j["name"], properties=SimpleNamespace(
        operation=j.get("operation", "Restore"), status=j["status"], entity_friendly_name=vname,
        container_name=f"iaasvmcontainerv2;{vrg};{vname}" if j.get("container", True) else None,
        start_time=j["start"], end_time=j["end"],
        extended_info=SimpleNamespace(property_bag=bag) if details else None))


class _Jobs:
    def __init__(self, az: FakeAzure):
        self.az = az

    def list(self, vault, rg, filter=None):
        """ENQ5v: a `$filter` of `startTime` and `endTime` (`yyyy-MM-dd hh:mm:ss tt`, UTC, as `az backup job
        list` writes it) keeps the jobs started between them — or, when a test sets `az.jobs_filter_by = "end"`,
        those that ended between them (a job still running has no end: never kept) —, a malformed one refused
        (400); without one, every job — or, when a test sets `az.jobs_default_range`, only those started in that
        range before `clock()`. Neither the default nor what the bounds compare to is documented: both NOT
        measured (`enquete-raisonnee.md` §9.7)."""
        def read():
            jobs = self.az.jobs
            if filter is not None:
                lo, hi = _jobs_range(filter)
                field = "end" if self.az.jobs_filter_by == "end" else "start"
                jobs = [j for j in jobs if j[field] is not None and lo <= j[field] <= hi]
            elif self.az.jobs_default_range is not None:
                now = self.az.clock()
                jobs = [j for j in jobs if now - self.az.jobs_default_range <= j["start"] <= now]
            return [_job_view(self.az, j) for j in jobs]
        return self.az.call("backup.jobs", False, read)


def _jobs_range(text: str) -> tuple[datetime, datetime]:
    m = re.fullmatch(r"startTime eq '([^']+)' and endTime eq '([^']+)'", str(text))
    try:
        if m is None:
            raise ValueError(text)
        lo, hi = (datetime.strptime(v, "%Y-%m-%d %I:%M:%S %p").replace(tzinfo=timezone.utc) for v in m.groups())
    except ValueError:
        raise _error(HttpResponseError, 400, f"(BadRequest) invalid $filter: {text!r}") from None
    return lo, hi


class _JobDetails:
    def __init__(self, az: FakeAzure):
        self.az = az

    def get(self, vault, rg, name):
        def read():
            j = next((j for j in self.az.jobs if j["name"] == name), None)
            if j is None:
                raise not_found(f"backupJobs/{name}")
            return _job_view(self.az, j, details=True)
        return self.az.call("backup.job", False, read)


def _group(resource_id: str) -> str:
    parts = str(resource_id or "").split("/")
    low = [p.lower() for p in parts]
    return parts[low.index("resourcegroups") + 1] if "resourcegroups" in low else ""


def _at_scope(items: list[dict], scope: str, above_only: bool = False) -> list[dict]:
    """What a listing at `scope` gives: the items at it and above it (the group, the
    subscription) — and below it, without `atScope()` (hypothesis H1: read whole by a Reader)."""
    s = key(scope)
    out = []
    for i in items:
        at = key(i["properties"]["scope"])
        if s == at or s.startswith(at + "/") or (not above_only and at.startswith(s + "/")):
            out.append(i)
    return out


# The built-in roles the tests assign: their permissions as Azure documents them (abridged).
BUILTIN_ROLES = {
    "Owner": {"actions": ["*"]},
    "Contributor": {"actions": ["*"], "not_actions": [
        "Microsoft.Authorization/*/Delete", "Microsoft.Authorization/*/Write",
        "Microsoft.Authorization/elevateAccess/Action"]},
    "Reader": {"actions": ["*/read"]},
    "User Access Administrator": {"actions": ["*/read", "Microsoft.Authorization/*"]},
    "Virtual Machine Contributor": {"actions": ["Microsoft.Compute/virtualMachines/*", "Microsoft.Compute/disks/*",
                                                "Microsoft.Network/networkInterfaces/*"]},
    "Virtual Machine Administrator Login": {"actions": ["Microsoft.Compute/virtualMachines/read"],
                                            "data_actions": ["Microsoft.Compute/virtualMachines/login/action",
                                                             "Microsoft.Compute/virtualMachines/loginAsAdmin/action"]},
    "Network Contributor": {"actions": ["Microsoft.Network/*"]},
    "Compute Reader, writes taken back": {"actions": ["Microsoft.Compute/*"],
                                          "not_actions": ["Microsoft.Compute/*/write", "Microsoft.Compute/*/action",
                                                          "Microsoft.Compute/*/delete"]},
}


def _rg_name(resource_id: str) -> tuple[str, str]:
    parts = resource_id.split("/")
    return parts[parts.index("resourceGroups") + 1], parts[-1]


# ── traffic, evaluated as Azure does ─────────────────────────────────────────────

INTERNET = "203.0.113.7"          # documentation range (RFC 5737), outside the 3 private blocks
LATERAL = "10.9.9.9"
AZURE_DNS = "168.63.129.16"
AZURE_IMDS = "169.254.169.254"
# (direction, peer, port): an attacker on the internet (SSH, HTTPS), a neighbour in the
# VNet (lateral movement), the VM calling out (exfiltration, C2, lateral), and Azure's
# DNS (a tunnel) and IMDS (managed-identity tokens).
# The IP a block targets: public for Python's `ipaddress` too (the RFC 5737 ranges read as
# private there, and an `Internet` allow then never "covered" the attacker) — the AS112
# blackhole range (RFC 7534), no real host behind it.
ATTACKER = "192.31.196.7"
PROBES = (("in", INTERNET, 22), ("in", INTERNET, 443), ("in", LATERAL, 22),
          ("out", INTERNET, 443), ("out", LATERAL, 445),
          ("out", AZURE_DNS, 53), ("out", AZURE_IMDS, 80),
          ("in", ATTACKER, 22), ("in", ATTACKER, 443), ("out", ATTACKER, 443))
# Every way to and from the attacker a rule the machine can hold tells apart (I3X, #824): in and
# out, on the ports a rule names (22, 443) and on the others — and by protocol, TCP and UDP. A
# deny of ours narrowed to 22 or turned to UDP, then into an allow, opens the attacker a way no
# probe above crosses (they are TCP, and none goes out to it on 22). The VM reaches the attacker
# there all the same: a check that says « n'est plus bloquée » of it says true — the probes saw
# the perimeter cut it off. Read where a claim is « on every port ».
ATTACKER_WAYS = tuple((direction, ATTACKER, port, proto) for direction in ("in", "out")
                      for port in (22, 443, 8080) for proto in ("tcp", "udp"))
# Platform addresses: no rule filters them unless it names their service tag — a
# deny-all, the default rules included, lets them through (measured on the bench).
_PLATFORM = {AZURE_DNS: "azureplatformdns", AZURE_IMDS: "azureplatformimds"}

# The source ports a probe is tried from (ISO5, R-D17): an ephemeral one and a well-known one —
# a deny narrowed to 1024-65535 lets the second through, to 0-1023 the first.
SOURCE_PORTS = (50000, 443)

# The VNets' address space as Azure's `VirtualNetwork` tag holds it: the private ranges and the shared space
# (100.64.0.0/10, RFC 6598, ISO4b) — and what a world adds (`VNET_EXTRA`: a VNet in a numerically public
# range, a peered or on-premises prefix that holds an outside address, ISO4b). `Internet` is the rest.
_PRIVATE = [ipaddress.ip_network(n) for n in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "100.64.0.0/10")]
VNET_EXTRA: list = []
# Service tags as Azure resolves them, public ranges the code cannot read from the name (ISO4, R-B01):
# `AzureCloud` holds the attacker's address, `Storage` another range — neither holds the other probes. A regional
# variant (ISO4b): `AzureCloud.WestEurope` holds the attacker's too, `Storage.WestEurope` doesn't.
SERVICE_TAGS = {"azurecloud": [ipaddress.ip_network("192.31.196.0/24")],
                "storage": [ipaddress.ip_network("192.52.193.0/24")],
                "azurecloud.westeurope": [ipaddress.ip_network("192.31.196.0/25")],
                "storage.westeurope": [ipaddress.ip_network("192.52.193.0/25")]}
_DEFAULTS = {
    "in": [(65000, "allow", "VirtualNetwork", "VirtualNetwork", "*"),
           (65001, "allow", "AzureLoadBalancer", "*", "*"),
           (65500, "deny", "*", "*", "*")],
    "out": [(65000, "allow", "VirtualNetwork", "VirtualNetwork", "*"),
            (65001, "allow", "*", "Internet", "*"),
            (65500, "deny", "*", "*", "*")],
}


def known_spaces():
    """The discovery's read of the VNets' address spaces, as the fake's `VirtualNetwork` holds them (ISO4b): an
    allow of `VirtualNetwork` before a block reads then as Azure applies it — the attacker's public address outside
    it. Without that read, the code says the precedence unknown (tests/unit/test_service_tags.py)."""
    from glorfindel import client_network
    return client_network.save({"vnets": [{"name": "vnet-hub", "prefixes": [str(n) for n in [*_PRIVATE, *VNET_EXTRA]]}]},
                               datetime.now(timezone.utc))


def _private(ip: str) -> bool:
    return any(ipaddress.ip_address(ip) in n for n in [*_PRIVATE, *VNET_EXTRA])


def _covers_read(prefix: str, ip: str) -> bool:
    p = (prefix or "").strip()
    low = p.lower()
    if low in ("*", "any"):
        return True
    if low == "virtualnetwork":
        return _private(ip)
    if low == "internet":
        return not _private(ip)
    if low in SERVICE_TAGS:                # a service tag holds its own public ranges (ISO4, R-B01)
        return any(ipaddress.ip_address(ip) in n for n in SERVICE_TAGS[low])
    if low.startswith("azure"):            # platform and other tags: never these probes
        return False
    try:
        return ipaddress.ip_address(ip) in ipaddress.ip_network(p, strict=False)
    except ValueError:
        return False


# CI16 (#1757): what `_covers_read` answered, by its two texts and what `VirtualNetwork` holds beyond the private
# ranges (`VNET_EXTRA`, which a test replaces): a pure function, read two million times in 60 sequences of the
# machine — parsing each address and prefix anew was its first cost (`ipaddress`). A read that raises is not
# kept (it raises again); an unhashable value is read each time. Bounded: emptied past _COVERS_MAX.
_COVERS: dict = {}
_COVERS_MAX = 1 << 16


def _covers(prefix: str, ip: str) -> bool:
    try:
        k = (prefix, ip, tuple(VNET_EXTRA))
        return _COVERS[k]
    except KeyError:
        pass
    except TypeError:
        return _covers_read(prefix, ip)
    if len(_COVERS) >= _COVERS_MAX:
        _COVERS.clear()
    v = _COVERS[k] = _covers_read(prefix, ip)
    return v


def _side(rule: dict, side: str, ip: str, groups=frozenset()) -> bool:
    """The rule's `side` holds `ip`: one of its prefixes covers it — or, with application
    security groups on that side, one of them is among `groups`, those of the ip-configuration
    that holds `ip` (ISO5): a peer that no NIC holds is in none."""
    named = [_group_id(g) for g in rule.get(f"{side}_application_security_groups") or []]
    if named:
        return bool(set(named) & set(groups))
    values = [rule.get(f"{side}_address_prefix")] + list(rule.get(f"{side}_address_prefixes") or [])
    values = [v for v in values if v]
    return any(_covers(v, ip) for v in values) if values else True


def _group_id(group) -> str:
    return str(getattr(group, "id", group) or "").rstrip("/").lower()


def asgs_of(nic: dict, ip: str) -> list:
    """The groups the ip-configuration of `ip` carries: the NIC's list for each, or its own (`{ip: [ids]}`)."""
    asgs = nic.get("asgs") or []
    return list(asgs.get(ip) or []) if isinstance(asgs, dict) else list(asgs)


def subnet_of(nic: dict, ip: str) -> str:
    """The subnet of the NIC's ip-configuration that holds `ip`: its own (`ip_subnets`, ISO7a), else the NIC's."""
    return (nic.get("ip_subnets") or {}).get(ip) or nic["subnet"]


def vnet_of(subnet: str) -> str:
    """The VNet of a subnet's id (its key): `…/virtualNetworks/<vnet>`."""
    k = key(subnet)
    return k.split("/subnets/", 1)[0]


def groups_of(world: dict, vnet: str | None = None) -> dict[str, frozenset]:
    """Each address of an ip-configuration → the application security groups it carries, in the VNet of
    `vnet` (a subnet's id, or a VNet's key) when given: an address another VNet reuses lends it none."""
    out: dict[str, set] = {}
    for nic in world["nics"].values():
        if vnet is not None and vnet_of(nic["subnet"]) != vnet_of(vnet):
            continue
        for ip in nic["ips"]:
            out.setdefault(ip, set()).update(_group_id(g) for g in asgs_of(nic, ip))
    return {ip: frozenset(g) for ip, g in out.items()}


def _sport(rule: dict, sport: int) -> bool:
    """The rule's source ports hold `sport`; none written: all (a record of the test's own making —
    Azure wants one)."""
    ranges = [str(r).strip() for r in [rule.get("source_port_range")] + list(rule.get("source_port_ranges") or []) if r]
    for pr in ranges or ["*"]:
        if pr.lower() in ("*", "any"):
            return True
        lo, _, hi = pr.partition("-")
        if int(lo) <= sport <= int(hi or lo):
            return True
    return False


def source_ports_of(nsgs: list[dict]) -> tuple:
    """The source ports a probe is tried from: the first of `SOURCE_PORTS` alone when no rule of these NSGs
    names its source ports (the cost of the machine's probes stays where it was); else `SOURCE_PORTS` and each
    side of every range a rule names — a rule of 443 and 50000 only lets 444 through (ISO5's review)."""
    edges = set()
    for g in nsgs:
        for r in g["rules"].values():
            for pr in (str(x or "").strip() for x in [r.get("source_port_range")] + list(r.get("source_port_ranges") or [])):
                if pr and pr.lower() not in ("*", "any"):
                    lo, _, hi = pr.partition("-")
                    edges |= {int(lo) - 1, int(hi or lo) + 1}
    if not edges:
        return SOURCE_PORTS[:1]
    return tuple(sorted(set(SOURCE_PORTS) | {p for p in edges if 0 <= p <= 65535}))


def _port(rule: dict, port: int) -> bool:
    ranges = [rule.get("destination_port_range")] + list(rule.get("destination_port_ranges") or [])
    for pr in (str(r).strip() for r in ranges if r):
        if pr in ("*", "Any", "any"):
            return True
        lo, _, hi = pr.partition("-")
        if int(lo) <= port <= int(hi or lo):
            return True
    return False


def _names_tag(rule: dict, tag: str) -> bool:
    values = [rule.get("destination_address_prefix")] + list(rule.get("destination_address_prefixes") or [])
    return any((v or "").strip().lower() == tag for v in values)


def _proto(rule: dict, port: int, proto: str | None = None) -> bool:
    """The rule's protocol covers the probe's: the probe's own when it names one
    (`ATTACKER_WAYS`), else DNS (53) is UDP, the rest TCP."""
    p = _text(rule.get("protocol") or "*").lower()
    return p in ("*", "any") or p == (proto or ("udp" if port == 53 else "tcp"))


def _ordered(nsg: dict, direction: str, port: int, proto: str | None, sport: int, defaults: bool,
             prepared: dict | None = None) -> list:
    """The NSG's rules a probe meets, sorted by priority (`sorted` is stable: Azure's `defaults`, when asked,
    after its own at a same priority). `prepared`: the readings of one `open_flows`, whose world does not
    change while it reads — by NSG, direction, the probe's protocol as `_proto` reads it (the port names it
    only for DNS), source port and defaults: each probe of the same protocol meets the same rules (CI16)."""
    k = (id(nsg), direction, proto or ("udp" if port == 53 else "tcp"), sport, defaults)
    if prepared is not None and k in prepared:
        return prepared[k][0]
    rules = [(r["priority"], r["access"].lower(), r) for r in nsg["rules"].values()
             if r["direction"].lower() == ("inbound" if direction == "in" else "outbound")
             and _proto(r, port, proto) and _sport(r, sport)]
    if defaults:
        rules += [(p, a, {"source_address_prefix": s, "destination_address_prefix": d,
                          "destination_port_range": pr})
                  for p, a, s, d, pr in _DEFAULTS[direction]]
    rules = sorted(rules, key=lambda x: x[0])
    if prepared is not None:
        prepared[k] = (rules, nsg)          # the NSG held: its id stays its own while the readings last
    return rules


def _nsg_allows(nsg: dict, direction: str, src: str, dst: str, port: int, proto: str | None = None,
                sport: int = SOURCE_PORTS[0], groups: dict | None = None, prepared: dict | None = None) -> bool:
    """`sport`: the probe's source port; `groups`: address → its application security groups
    (`groups_of`), none when not given; `prepared`: see `_ordered`."""
    groups = groups or {}
    if direction == "out" and dst in _PLATFORM:
        tag = _PLATFORM[dst]
        for _, access, r in _ordered(nsg, direction, port, proto, sport, False, prepared):
            if _names_tag(r, tag) and _side(r, "source", src, groups.get(src, ())) and _port(r, port):
                return access == "allow"
        return True
    for _, access, r in _ordered(nsg, direction, port, proto, sport, True, prepared):
        if (_side(r, "source", src, groups.get(src, ())) and _side(r, "destination", dst, groups.get(dst, ()))
                and _port(r, port)):
            return access == "allow"
    return False


# CI16 (#1757): what `open_flows` found, by the text of all it reads (`_read_by`) — the machine asks the same world
# the same question several times a step (each invariant, the design's flows each time). Bounded: emptied past
# _FLOWS_MAX.
_FLOWS: dict = {}
_FLOWS_MAX = 4096


_FLOW_LEAVES = {str, int, float, bool, type(None), ipaddress.IPv4Address, ipaddress.IPv6Address,
                ipaddress.IPv4Network, ipaddress.IPv6Network}
_FLOW_SEQUENCES = {list, tuple, set, frozenset}


def _flow_values_are_plain(values) -> bool:
    for value in values:
        kind = type(value)
        if kind in _FLOW_LEAVES:
            continue
        if kind is dict:
            if not (_flow_values_are_plain(value) and _flow_values_are_plain(value.values())):
                return False
        elif kind in _FLOW_SEQUENCES:
            if not _flow_values_are_plain(value):
                return False
        else:
            return False
    return True


def _read_by(world: dict, vm: str, probes: tuple) -> str | None:
    """Return the repr of the inputs to `_open_flows_read`.
    Accept exact str, int, float, bool, NoneType, and IPv4/IPv6 address and network types.
    Accept exact dict, list, tuple, set and frozenset when all keys and items pass.
    Return None for other types or if collecting, checking or representing the inputs fails.
    """
    try:
        v = world["vms"][key(vm)]
        nics = [world["nics"][key(n)] for n in v["nics"]]
        subnets: dict = {}
        nsgs: dict = {}
        for nic in nics:                        # each NIC's chain: its subnets' NSGs, then its own
            for ip in nic["ips"]:
                sid = key(subnet_of(nic, ip))
                subnets[sid] = world["subnets"][sid]
                for g in (subnets[sid]["nsg"], nic["nsg"]):
                    if g:
                        nsgs[key(g)] = world["nsgs"][key(g)]
        # The VM names its NICs in order. Their records are already in the full NIC map.
        inputs = (key(vm), v, subnets, nsgs, world["nics"], probes, VNET_EXTRA)
        return repr(inputs) if _flow_values_are_plain(inputs) else None
    except Exception:
        return None


def open_flows(world: dict, vm: str, probes: tuple = PROBES) -> frozenset:
    """The probes that get through, for every IP of every NIC of the VM. A probe that names
    its protocol (`ATTACKER_WAYS`) gives it as its flow's last field. The same reading of the same world is
    answered from `_FLOWS` (CI16)."""
    k = _read_by(world, vm, probes)
    if k is None:
        return _open_flows_read(world, vm, probes)
    v = _FLOWS.get(k)
    if v is not None:
        return v
    if len(_FLOWS) >= _FLOWS_MAX:
        _FLOWS.clear()
    v = _FLOWS[k] = _open_flows_read(world, vm, probes)
    return v


def _open_flows_read(world: dict, vm: str, probes: tuple = PROBES) -> frozenset:
    v = world["vms"][key(vm)]
    out = set()
    prepared: dict = {}                         # CI16: each NSG's rules sorted once per probe protocol (_ordered)
    for n_id in v["nics"]:
        nic = world["nics"][key(n_id)]
        # Each ip-configuration behind its own subnet's NSG (ISO7a, R-A12), then the NIC's: one subnet, one reading.
        by_subnet: dict = {}
        for ip in nic["ips"]:
            sid = key(subnet_of(nic, ip))
            if sid not in by_subnet:
                chain = [world["subnets"][sid]["nsg"], nic["nsg"]]
                by_subnet[sid] = (chain, groups_of(world, sid),                 # the flow's VNet (ISO5's review)
                                  source_ports_of([world["nsgs"][key(g)] for g in chain if g]))
        for direction, peer, port, *proto in probes:
            for ip in nic["ips"]:
                chain, groups, sports = by_subnet[key(subnet_of(nic, ip))]
                src, dst = (peer, ip) if direction == "in" else (ip, peer)
                order = chain if direction == "in" else list(reversed(chain))
                # Open from one source port: the attacker, or the VM, picks it (ISO5).
                if any(all(_nsg_allows(world["nsgs"][key(g)], direction, src, dst, port, *proto,
                                       sport=sp, groups=groups, prepared=prepared) for g in order if g)
                       for sp in sports):
                    out.add((nic["id"].rsplit("/", 1)[-1], ip, direction, peer, port, *proto))
    return frozenset(out)
