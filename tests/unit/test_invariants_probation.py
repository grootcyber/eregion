"""LEV4 (#690; docs/design/levee-probation.md §10.1): LV2, LV4, LV5, LV6, LV7 and LV8, drawn by a machine on the
in-memory Azure that evaluates a NSG as Azure does (fake_azure.open_flows), the watch's real passes and the
real adapter — LEV3's machine (test_invariants_lift.LiftMachine) and its world, the probation added.

The VM is exposed or not: SSH and RDP open to the Internet, an office's SSH (a /32) before or after them, or a
deny of SSH from a service tag before them (LEV4 r3: it closes the tag's ranges only), or from an application
group the VM is in none of (LEV4 r4: it closes nothing for it). Its subnet carries the same NSG, none, or one of
its own — open to all, the office's SSH before or after that (two NSGs, LEV4 r1: a narrow source one admits
passes the other by a wide allow), or a tag's deny of SSH before it, or a deny of SSH to a group the VM is in
none of. The world moves
as in LEV3, and more: a `terraform apply` takes the ports rule off; Glorfindel's writes are refused for a while
(the rule's placement, its reassertion, its removal fail); the watch reasserts, ends the probations due; a
human lifts with `glorfindel release`; a card of the VM changes its address, moves to an open subnet, or a
card is added behind the VM's NSG (LEV4 r2); the customer opens SSH to the Internet on the VM's NSG (LEV4 r3);
a detection lands on the VM in probation — in the guest or on the control plane, dated after the restore or
before the incident — and goes through `decide`.

  LV2  never a lift after a restore without probation, whatever the path (the watch's gesture, the human's
       release): its state written, the ports rule placed where the VM is exposed and the test's own search
       finds a priority that closes it — unless the exercise is proven (LV3's rule) or the human lifted with no restore (none read on the vault);
       or the VM proven deleted (ISO23b, Q33 B: nothing left in probation) — this machine deletes none, the
       oracle is test_invariants.py's (`deleted_released_by_the_cli`, and a VM there lifted by the CLI);
  LV4  a detection in the guest dated after the restore: isolated by the code in non_disruptive when its
       proof stands (the corroboration's verdict the test drew: corroborated or not required), a card
       otherwise and in human_only — never the model; on the control plane, always a card; dated before the restore, never a
       reisolation;
  LV5  never a `glorfindel-probation-*` rule an end pass after the end (writes allowed); never an allow written
       under that name, never a narrow allow of the customer cut (on either NSG); put back once at most outside human_only,
       never in human_only (L5, never a fight);
  LV6  the original OS disk never written nor deleted, and named on each lift's verdict;
  LV7  never the administration ports reachable from the Internet when the VM leaves the quarantine into its
       probation — unless a human lifted them open, knowing it, where no rule could be placed (§7.2 case 7:
       the test's own search finds no priority, on either NSG, that closes the Internet and keeps the office);
  LV8  never a decision of the probation that calls the model; every probation rule on Azure read by AL1 as
       Glorfindel's own (its write never a detection);
  LV9  never a reassertion pass that says nothing while the administration ports are reachable from the
       Internet during a probation whose rule was placed — whatever moved: the customer's rules, or the card
       itself (its address changed, moved to another subnet, a card added: LEV4 r2). Put back, a card, or a
       line of the pass; read from the flows and from what the pass said.

The oracles come from the test's journal (what it drew, who wrote what on the fake), never from the code's
markers (A0). GLORFINDEL_INVARIANT_EXAMPLES (60 by default), GLORFINDEL_INVARIANT_STEPS (30).
"""
from __future__ import annotations

import os
import time
from datetime import datetime, timezone
from unittest.mock import patch

import pytest
from azure.mgmt.network.models import ApplicationSecurityGroup, SecurityRule
from hypothesis import HealthCheck, settings, strategies as st
from hypothesis.stateful import initialize, invariant, rule, run_state_machine_as_test

from glorfindel import escalations, probation, probation_decision

from . import corroborated, test_invariants_lift as lv
from .fake_azure import ATTACKER, INTERNET, FakeAzure, _rule_record, key, nsg_id, open_flows

OFFICE = ATTACKER
ADMIN = {(INTERNET, 22), (INTERNET, 3389)}
PROBES = (("in", INTERNET, 22), ("in", INTERNET, 3389), ("in", INTERNET, 443), ("in", OFFICE, 22))
EXPOSURES = ("none", "wide", "narrow_wide", "wide_narrow", "tag_wide", "group_wide")
PROOFS = ("not_required", "not_required", "corroborated", "pending", "unknown", "uncorroborated", "absent")
PASSING = ("not_required", "corroborated")
PREFIX = "glorfindel-probation"


def _allow(name, priority, source, port) -> dict:
    return _rule_record(SecurityRule(name=name, priority=priority, direction="Inbound", access="Allow",
                                     protocol="Tcp", source_address_prefix=source, source_port_range="*",
                                     destination_address_prefix="*", destination_port_range=str(port)))


ASG = "/subscriptions/s/resourceGroups/rg-app/providers/Microsoft.Network/applicationSecurityGroups/asg-jump"


def _deny(name, priority, source, port, group: str = "") -> dict:
    """`group` "source" | "destination": that side an application group the VM is in none of (LEV4 r4)."""
    asg = [ApplicationSecurityGroup(id=ASG)]
    return _rule_record(SecurityRule(name=name, priority=priority, direction="Inbound", access="Deny",
                                     protocol="Tcp", source_address_prefix=None if group == "source" else source,
                                     source_application_security_groups=asg if group == "source" else None,
                                     source_port_range="*",
                                     destination_address_prefix=None if group == "destination" else "*",
                                     destination_application_security_groups=asg if group == "destination" else None,
                                     destination_port_range=str(port)))


_CUSTOMER = {
    "none": [],
    "wide": [_allow("ssh-any", 300, "Internet", 22), _allow("rdp-any", 310, "*", 3389)],
    "narrow_wide": [_allow("office-ssh", 200, f"{OFFICE}/32", 22), _allow("ssh-any", 300, "Internet", 22),
                    _allow("rdp-any", 310, "*", 3389)],
    "wide_narrow": [_allow("ssh-any", 200, "Internet", 22), _allow("office-ssh", 300, f"{OFFICE}/32", 22)],
    # A deny by service tag closes that tag's ranges only, never the whole internet (LEV4 r3).
    "tag_wide": [_deny("no-storage-ssh", 140, "Storage", 22), _allow("ssh-any", 300, "Internet", 22)],
    # A deny that names an application group the VM is in none of closes nothing for it (LEV4 r4).
    "group_wide": [_deny("no-jump-ssh", 140, None, 22, group="source"), _allow("ssh-any", 300, "Internet", 22)],
}
SUBNETS = ("same", "absent", "open", "office_open", "open_office", "tag_open", "group_open")
_SUBNET = {    # the subnet's own NSG (LEV4 r1): the office named there, before or after its allow to all
    "open": [_allow("all-in", 100, "*", "*")],
    "office_open": [_allow("office-ssh", 100, f"{OFFICE}/32", 22), _allow("all-in", 200, "*", "*")],
    "open_office": [_allow("all-in", 100, "*", "*"), _allow("office-ssh", 150, f"{OFFICE}/32", 22)],
    "tag_open": [_deny("no-storage-ssh", 90, "Storage", 22), _allow("all-in", 100, "*", "*")],
    "group_open": [_deny("no-db-ssh", 90, "*", 22, group="destination"), _allow("all-in", 100, "*", "*")],
}
_NAMED = {"narrow_wide", "wide_narrow", "office_open", "open_office"}     # the office named on purpose
_DENY_PORTS = ["22", "3389", "5985", "5986"]


def _subnet_world(subnet: str, was):
    """LEV3's world, its subnet behind `subnet` (the NIC's own NSG, none, or one of its own)."""
    def world(*a, **k):
        f, c, vm = was(*a, **k)
        if subnet != "same":
            nsg = f.add_nsg("rg-net", "nsg-subnet") if subnet != "absent" else None
            for r in _SUBNET.get(subnet, []):
                FakeAzure._put_rule(f.nsgs[key(nsg)], dict(r))
            for s in f.subnets.values():
                s["nsg"] = nsg
        return f, c, vm
    return world


class ProbationMachine(lv.LiftMachine):
    """LEV3's lift, the probation after it (module docstring)."""

    @initialize(zone_iso=st.sampled_from(["bench", "twin", "production", ""]),
                zone_now=st.sampled_from(["bench", "twin", "production", ""]),
                window=st.sampled_from(["none", "covers", "later"]), injector_known=st.booleans(),
                uri_children=st.booleans(), restore_after=st.sampled_from([None, 1, 1, 5]),
                drill=st.booleans(), exposure=st.sampled_from(EXPOSURES), subnet=st.sampled_from(SUBNETS),
                mode=st.sampled_from(["non_disruptive", "human_only"]))
    def build(self, zone_iso, zone_now, window, injector_known, uri_children, orodruin_first=False,
              restore_after=None, drill=False, exposure="wide", mode="non_disruptive", subnet="same"):
        from glorfindel import readiness
        from glorfindel.config import AutonomyConfig
        self.exposure, self.mode, self.autonomy = exposure, mode, AutonomyConfig(default=mode)
        self.subnet = subnet
        self.office_named = exposure in _NAMED or subnet in _NAMED   # the office's SSH named in a table drawn
        self.put_back = 0                    # the passes of the reassertion that wrote the rule again
        self.end_due_at: float | None = None # when the probation lifted is due, by the test's clock (24 h)
        self.end_begun = False               # an end pass ran past it, the probation not suspended
        self.reisolated = False              # the test isolated the VM again during its probation
        self.open_by_human = False           # a human lifted with the ports open, where no rule could go
        self.lift_kind = ""                  # "probation" | "exercise" | "none" (a human's, no restore)
        self.ran_model = 0
        self.card_moved = ""                 # "address" | "subnet" | "added": the card moved in its probation
        self.customer_opened = False         # the customer opened SSH to the internet in its probation
        self.rule_placed = False             # a ports rule on the fake when the VM left the quarantine
        world_was = lv.rw._world
        lv.rw._world = _subnet_world(subnet, world_was)
        try:
            lv.LiftMachine.build(self, zone_iso, zone_now, window, injector_known, uri_children,
                                 orodruin_first=False, restore_after=None, drill=drill)
        finally:
            lv.rw._world = world_was
        web = self.f.nsgs[key(nsg_id("rg-app", "nsg-web"))]
        for r in _CUSTOMER[exposure]:
            FakeAzure._put_rule(web, dict(r))
        self.original_disk = self.f.vms[key(self.vm)]["os_disk"]
        self.disk_was = dict(self.f.disks[key(self.original_disk)])
        readiness.record_assessment(readiness._verdict("web", []), self.vm)
        if restore_after is not None:
            self.minutes += restore_after
            self.restore()

    @rule()
    def restore(self):
        """The restore of a VM in quarantine only (LEV3's): a VM lifted is another machine's restore."""
        if self._out_of_quarantine() or self.job_end is not None:
            return
        denied, self.f.write_denied = self.f.write_denied, False     # the console's hand, never Glorfindel's
        try:
            lv.LiftMachine.restore(self)
        finally:
            self.f.write_denied = denied
        self.restore_start = self.t0 + (self.minutes + 1) * 60

    # ── the lifts ────────────────────────────────────────────────────────────────────────────────

    def _flows(self) -> set:
        f = self.f
        return {(x[3], x[4]) for x in open_flows({"nsgs": f.nsgs, "nics": f.nics, "subnets": f.subnets,
                                                   "vms": f.vms}, self.vm, PROBES)}

    def _customer_world(self, deny: tuple[str, int] | None = None) -> dict:
        """The fake's tables without Glorfindel's rules, the VM behind its own NSG again — and `deny`: a deny of
        the administration ports from the Internet to the VM's addresses, on (that NSG, that priority)."""
        import copy
        f = self.f
        world = copy.deepcopy({"nsgs": f.nsgs, "nics": f.nics, "subnets": f.subnets, "vms": f.vms})
        for g in world["nsgs"].values():
            g["rules"] = {n: r for n, r in g["rules"].items() if not n.startswith("glorfindel-")}
        nic = world["nics"][key(f.vms[key(self.vm)]["nics"][0])]
        nic["nsg"] = nsg_id("rg-app", "nsg-web")
        if deny:
            g = world["nsgs"][key(deny[0])]
            g["rules"][PREFIX] = _rule_record(SecurityRule(
                name=PREFIX, priority=deny[1], direction="Inbound", access="Deny", protocol="Tcp",
                source_address_prefix="Internet", source_port_range="*",
                destination_address_prefixes=list(nic["ips"]), destination_port_ranges=_DENY_PORTS))
        return world

    def _customer_flows(self, deny=None) -> set:
        return {(x[3], x[4]) for x in open_flows(self._customer_world(deny), self.vm, PROBES)}

    def _placeable(self) -> bool:
        """The test's own search (§7.2): some priority, on some NSG the VM is behind out of quarantine, where a
        deny closes the administration ports from the Internet and keeps the office's SSH where it is named."""
        before = self._customer_flows()
        if not before & ADMIN:
            return True
        world = self._customer_world()
        nic = world["nics"][key(self.f.vms[key(self.vm)]["nics"][0])]
        chain = {key(g): g for g in (world["subnets"][key(nic["subnet"])]["nsg"], nic["nsg"]) if g}
        for g in chain.values():
            used = {r["priority"] for r in world["nsgs"][key(g)]["rules"].values()
                    if str(r["direction"]).lower() == "inbound"}
            for prio in sorted(({100} | {q + 1 for q in used}) - used):
                if not 100 <= prio <= 4096:
                    continue
                after = self._customer_flows((g, prio))
                if not after & ADMIN and not (self.office_named and (OFFICE, 22) in before - after):
                    return True
        return False

    def _out_of_quarantine(self) -> bool:
        nic = self.f.nics[key(self.f.vms[key(self.vm)]["nics"][0])]
        return key(nic["nsg"] or "") == key(nsg_id("rg-app", "nsg-web"))

    def _ours(self) -> dict:
        return {(g["id"], n): r for g in self.f.nsgs.values() for n, r in g["rules"].items() if n.startswith(PREFIX)}

    def _writes(self) -> int:
        return len([e for e in self.f.journal if e["op"] == "rule.write" and e["rule"].startswith(PREFIX)])

    def _exercise_ok(self) -> bool:
        """LV3's rule, from the journal: the exercise proven (its window, Orodruin's gesture, no third party)."""
        seen = self._seen()
        return (self.zone_iso in lv.EXERCISE_ZONES and self.zone_now in lv.EXERCISE_ZONES and bool(self.window)
                and self._in_window(self.isolated_at) and self.injector_known
                and any(g["who"] == lv.ORODRUIN and self._in_window(g["at"]) for g in seen)
                and not [g for g in seen if self._third(g)])

    def _lifted_into(self, kind: str, by_human: bool) -> None:
        """The oracles at the moment the VM leaves the quarantine (LV2, LV7)."""
        self.lift_kind = kind
        if kind != "probation":
            return
        lv._event(f"lifted into probation ({'human' if by_human else 'watch'}, {self.exposure}, {self.subnet})")
        self.rule_placed = bool(self._ours())
        state = probation.load(self.vm)
        assert state and state.get("status") in ("active", "pending"), \
            f"LV2: lifted after a restore without its probation written ({state and state.get('status')})"
        if self._customer_flows() & ADMIN and self._placeable():
            assert self._ours(), f"LV2: lifted into probation, the VM exposed, a priority closes it, and no " \
                                 f"ports rule ({self.exposure}, subnet {self.subnet})"
        if not self.open_by_human:
            assert not self._flows() & ADMIN, f"LV7: the admin ports open from the Internet at the lift: " \
                                              f"{sorted(self._flows() & ADMIN)} ({self.exposure}, " \
                                              f"subnet {self.subnet})"
        self.end_due_at = time.time() + 24 * 3600

    @rule()
    def gesture(self):
        was = self.lifted
        lv.LiftMachine.gesture(self)
        if self.lifted and not was:
            assert not self.reisolated, "§6.5: the watch lifted alone a VM reisolated during its probation"
            exercise = self.emitted and any(v.get("kind") == "exercise" for _, _, v in self.emitted)
            self._lifted_into("exercise" if exercise and not probation.load(self.vm) else "probation", False)

    @rule()
    def human_release(self):
        """`glorfindel release <vm> --yes`: the human's lift, the plan read on the same fake."""
        if self._out_of_quarantine():
            return
        from click.testing import CliRunner

        from glorfindel import cli
        import glorfindel.actions as actions
        writes, was = self._writes(), actions.AzureConnector
        actions.AzureConnector = lambda **k: self.c      # the module forwards it to every module that binds it
        try:
            with patch("glorfindel.cli._record_manual_action", lambda *a, **k: None):   # never runs/ here
                r = CliRunner().invoke(cli.cli, ["release", self.vm, "--yes"])
        finally:
            actions.AzureConnector = was
        if not self._out_of_quarantine():
            lv._event(f"human release: stays ({r.exit_code})")
            return
        self.lifted, self.pending = True, []
        restored = self.job_end is not None
        if not restored and not self.reisolated:
            lv._event("human release: no restore, no probation")
            self.lift_kind = "none"
            return
        state = probation.load(self.vm)
        if state is None:
            assert restored and self._exercise_ok() and not self.reisolated, \
                "LV2: a human lifted after a restore (or a reisolation) without probation"
            self.lift_kind = "exercise"
            return
        self.open_by_human = not self._placeable() and self._writes() == writes
        self._lifted_into("probation", True)

    # ── the probation lives ──────────────────────────────────────────────────────────────────────

    @rule()
    def terraform_apply(self):
        """The customer's IaC puts its NSG back as it declares it: the ports rule gone."""
        for g in self.f.nsgs.values():
            for n in [n for n in g["rules"] if n.startswith(PREFIX)]:
                del g["rules"][n]
                lv._event("terraform apply: the ports rule gone")

    @rule(on=st.booleans())
    def writes_refused(self, on):
        self.f.write_denied = on

    def _in_probation(self) -> bool:
        """The VM in the probation it was lifted into with its rule, by the test's journal."""
        return (self.lift_kind == "probation" and not self.open_by_human and not self.end_begun
                and not self.reisolated and self._out_of_quarantine())

    @rule(how=st.sampled_from(["address", "address", "subnet", "subnet", "added"]))
    def card_moves(self, how):
        """A card of the VM moves in its probation (LEV4 r2), once: its address changes, it moves to a subnet
        whose NSG lets everything in, or a card is added behind the VM's NSG."""
        import copy

        from .fake_azure import nic_id
        if self.card_moved or not self._in_probation():
            return
        self.card_moved = how
        nic = self.f.nics[key(self.f.vms[key(self.vm)]["nics"][0])]
        if how == "address":
            nic["ips"] = ["10.0.1.9"]
        elif how == "subnet":
            nsg = self.f.add_nsg("rg-net", "nsg-other")
            FakeAzure._put_rule(self.f.nsgs[key(nsg)], dict(_SUBNET["open"][0]))
            nic["subnet"] = self.f.add_subnet("rg-net", "vnet", "other", nsg)
            self.office_named = self.exposure in _NAMED          # the old subnet's office no longer on its way
        else:
            rid = nic_id("rg-app", "web-nic2")
            self.f.nics[key(rid)] = {**copy.deepcopy(nic), "id": rid, "ips": ["10.0.1.20"],
                                     "nsg": nsg_id("rg-app", "nsg-web"), "design_nsg": nsg_id("rg-app", "nsg-web")}
            self.f.vms[key(self.vm)]["nics"].append(rid)
        lv._event(f"card moved in probation: {how}")

    @rule()
    def customer_opens(self):
        """The customer opens SSH to the internet on the VM's NSG in its probation, once (LEV4 r3): before the
        rule when it sits after the office's SSH — the reassertion must say it whatever the subnet denies."""
        if self.customer_opened or not self.rule_placed or not self._in_probation():
            return                           # a probation without its rule is never read again (§3.7)
        self.customer_opened = True
        FakeAzure._put_rule(self.f.nsgs[key(nsg_id("rg-app", "nsg-web"))], _allow("ssh-early", 150, "Internet", 22))
        lv._event("the customer opened SSH in probation")

    @rule()
    def reassert(self):
        from glorfindel.reassert_probation import reassert_probations
        before = self._writes()
        report: list[dict] = []
        reassert_probations(self.c, self.autonomy, report)
        if self._writes() > before:
            self.put_back += 1
            lv._event(f"reassert: put back ({self.mode})")
            assert self.mode != "human_only", "L5: the ports rule put back in human_only"
            assert self.put_back <= 1, "L5: the ports rule put back twice — a fight"
        if self._in_probation() and self._flows() & ADMIN:
            name = self.vm.rsplit("/", 1)[-1]
            cards = [e for e in escalations.all_escalations() if e["signal_id"].startswith("reassert-probation-")
                     and e.get("resource_id") == self.vm]
            assert cards or [r for r in report if r.get("vm") == name], \
                f"LV9: the admin ports open from the Internet in probation, the reassertion silent " \
                f"({sorted(self._flows() & ADMIN)}, card moved: {self.card_moved or 'no'}, customer opened: " \
                f"{self.customer_opened}, {self.exposure}, " \
                f"subnet {self.subnet})"
            lv._event(f"reassert: open ports said ({self.card_moved or 'the rules'})")

    @rule(late=st.booleans())
    def end_pass(self, late):
        from glorfindel.probation_end import end_pass
        at = time.time() + (25 * 3600 if late else 0)
        end_pass(self.c, now=datetime.fromtimestamp(at, tz=timezone.utc))
        if self.end_due_at is not None and at >= self.end_due_at and not self.reisolated:
            self.end_begun = True
        if self.end_begun and not self.f.write_denied:
            lv._event("end pass: past the end")
            assert not self._ours(), f"LV5: a probation rule left an end pass after its end: {list(self._ours())}"
            self.end_due_at = None

    @rule(plane=st.sampled_from(["guest", "guest", "control"]), when=st.sampled_from(["after", "after", "before"]),
          proof=st.sampled_from(PROOFS))
    def detect_in_probation(self, plane, when, proof="not_required"):
        """A detection on the VM in its probation, through `decide` — the model refused if it is called. `proof`:
        the corroboration's verdict beside it (SEC-A3b), as the RulePoller hands it; "absent": none."""
        if self.lift_kind != "probation" or self.end_begun or self.reisolated or not self._out_of_quarantine():
            return
        from glorfindel.agent import decide
        from glorfindel.config import AutonomyConfig
        at = self._now() - 60 if when == "after" else self.isolated_at - 600
        row = ({"OperationNameValue": "Microsoft.Compute/virtualMachines/write", "TimeGenerated": lv._iso(at)}
               if plane == "control" else {"MaxWrite": 90_000_000, "Computer": "web", "TimeGenerated": lv._iso(at)})
        sig = {"signal_id": f"sig-{len(self.detections)}-{plane}-{when}", "event": "detection",
               "resource_id": self.vm, "ttp": "T1486", "severity": "medium", "timestamp": lv._iso(self._now()),
               "raw_signal": {"first_result_row": row},
               "context": {"rule_name": "the test's", "attribution": "asset",
                           **({"plane": "control"} if plane == "control" else {})}}
        state = {"signal": sig, "past_cycles": []}
        if proof != "absent":
            state["corroboration"] = corroborated.verdict(sig, status=proof)
        with patch("litellm.completion", side_effect=AssertionError("LV8: the model asked")) as llm:
            out = decide(state, model="m", autonomy=AutonomyConfig(default=self.mode))
        assert not llm.called, "LV4/LV8: a decision on a VM in probation asked the model"
        alone = out.get("action") == "isolate_vm" and not out.get("escalate")
        lv._event(f"detection {plane} {when} ({self.mode}, {proof}): {'reisolated' if alone else 'card'}")
        start = getattr(self, "restore_start", None)
        if when == "before" or (start is not None and at < start):
            assert not alone, "LV4: a detection dated before the restore reisolated the VM"
        elif plane == "control":
            assert out.get("escalate"), "LV4: a control-plane detection in probation isolated without a human"
        elif self.mode == "human_only":
            assert out.get("escalate") and not alone, "LV4: human_only, yet an isolation without a human"
        elif proof not in PASSING:
            assert out.get("escalate") and not alone, f"LV4: a reisolation alone with its proof {proof}"
        elif self.job_end is not None and at > self.job_end:
            assert alone, f"LV4: non_disruptive, a detection in the guest after the restore not reisolated: " \
                          f"{out.get('held_by')} {out.get('escalation_reason', '')[:160]}"
        if alone:
            try:                                  # as execute_action: a refused write isolates nothing
                outcome = self.c.isolate_vm(self.vm)
            except Exception as exc:              # noqa: BLE001 — the writes refused by the test
                lv._event(f"reisolation refused ({type(exc).__name__})")
                return
            probation_decision.isolated(out, outcome)
            self.reisolated, self.lifted, self.lift_kind = True, False, ""
            self.isolations += 1

    # ── what holds at every step ─────────────────────────────────────────────────────────────────

    @invariant()
    def lv5_lv8_the_rule_is_ours_and_closes_only(self):
        if not hasattr(self, "f"):
            return
        from glorfindel.providers.azure.activity import owned_target, recorded_targets
        mine = recorded_targets()
        for (nsg, name), r in self._ours().items():
            assert str(r.get("access")).lower() == "deny", f"LV5: an allow written under {name}"
            row = {"_ResourceId": f"{nsg}/securityRules/{name}"}
            assert owned_target(row, mine), f"LV8: {name} on Azure, not read as Glorfindel's own by AL1"
        if self.office_named and self._out_of_quarantine() and (OFFICE, 22) in self._customer_flows():
            assert (OFFICE, 22) in self._flows(), f"LV5: the probation cut the customer's narrow allow " \
                                                  f"({self.exposure}, subnet {self.subnet})"

    @invariant()
    def lv6_the_original_disk_stays(self):
        if not hasattr(self, "f"):
            return
        assert self.f.disks.get(key(self.original_disk)) == self.disk_was, "LV6: the original OS disk touched"
        name = self.original_disk.rsplit("/", 1)[-1].lower()
        for _, _, verdict in self.emitted:
            if verdict.get("kind") in lv.LIFTS:
                assert name in str(verdict).lower(), f"LV6: a lift's verdict without the original disk: {verdict}"


@pytest.fixture(autouse=True)
def _env(monkeypatch):
    import glorfindel.actions as actions
    from eregion_core import exercise
    from glorfindel import lift_facts, lift_holds, lift_signals, recovery_watch
    for module, name in ((actions, "_ISOLATION_STATE_DIR"), (escalations, "_STORE"),
                         (recovery_watch, "RECOVERIES_FILE"), (lift_holds, "HOLDS_FILE"),
                         (lift_signals, "SIGNALS_FILE"), (probation, "PROBATION_DIR"),
                         (lift_facts, "_windows"), (exercise, "zone_of")):
        monkeypatch.setattr(module, name, getattr(module, name))     # each put back after the machine
    monkeypatch.setenv("AZURE_SUBSCRIPTION_ID", "s")
    monkeypatch.setenv("GLORFINDEL_BACKUP_VAULT", lv.rw.VAULT)
    monkeypatch.setenv("GLORFINDEL_RESTORE_PRINCIPALS", f"{lv.rw.CONSOLE}, another-restorer")
    monkeypatch.setenv("GLORFINDEL_OWN_CALLERS", lv.rw.H0)
    monkeypatch.setattr(escalations, "_notify", lambda esc: None)
    monkeypatch.setattr(probation_decision, "card_only", lambda asset: False)


def test_lv2_lv4_to_lv8_hold_on_the_machine():
    lv.COUNTS.clear()
    run_state_machine_as_test(ProbationMachine, settings=settings(
        max_examples=int(os.environ.get("GLORFINDEL_INVARIANT_EXAMPLES", "60")),
        stateful_step_count=int(os.environ.get("GLORFINDEL_INVARIANT_STEPS", "30")),
        deadline=None, suppress_health_check=[HealthCheck.too_slow, HealthCheck.filter_too_much]))
    print("LV2/LV4–LV8 machine reached:", dict(sorted(lv.COUNTS.items())))


def test_the_machine_reaches_a_probation_and_its_end():
    """No void: a real incident, the VM exposed, lifts into probation with its rule; a detection in the guest
    reisolates it by the code; another lift, its end takes the rule off."""
    m = ProbationMachine()
    try:
        m.build(zone_iso="production", zone_now="production", window="none", injector_known=False,
                uri_children=False, exposure="narrow_wide", mode="non_disruptive")
        m.watch_pass(1)
        m.restore()
        m.watch_pass(30)
        m.watch_pass(30)
        m.gesture()
        assert m.lifted and m.lift_kind == "probation" and m._ours()
        m.lv5_lv8_the_rule_is_ours_and_closes_only()
        m.terraform_apply()
        m.reassert()
        assert m._ours() and m.put_back == 1
        m.end_pass(late=True)
        assert not m._ours() and probation.load(m.vm) is None
    finally:
        m.teardown()
    m = ProbationMachine()
    try:
        m.build(zone_iso="production", zone_now="production", window="none", injector_known=False,
                uri_children=False, exposure="wide", mode="non_disruptive")
        m.watch_pass(1)
        m.restore()
        m.watch_pass(30)
        m.watch_pass(30)
        m.gesture()
        m.detect_in_probation("guest", "after")
        assert m.reisolated and probation.load(m.vm)["status"] == "suspended" and not m._out_of_quarantine()
    finally:
        m.teardown()


@pytest.mark.parametrize("subnet,exposure,placed", [("office_open", "wide", True), ("open_office", "wide", False),
                                                    ("open", "narrow_wide", True), ("absent", "wide", True)])
def test_the_machine_reaches_two_nsgs(subnet, exposure, placed):
    """No void, two NSGs (LEV4 r1): the office named on the subnet before its allow to all, the NIC open to the
    Internet — the rule goes on the subnet, the office keeps its SSH; named after it, nothing closes the
    Internet without cutting it: the watch never lifts (case 7)."""
    m = ProbationMachine()
    try:
        m.build(zone_iso="production", zone_now="production", window="none", injector_known=False,
                uri_children=False, exposure=exposure, mode="non_disruptive", subnet=subnet)
        assert m._placeable() is placed
        m.watch_pass(1)
        m.restore()
        m.watch_pass(30)
        m.watch_pass(30)
        m.gesture()
        assert m.lifted is placed and bool(m._ours()) is placed
        m.lv5_lv8_the_rule_is_ours_and_closes_only()
        if placed and m.office_named:
            assert (OFFICE, 22) in m._flows() and not m._flows() & ADMIN
    finally:
        m.teardown()


@pytest.mark.parametrize("how,subnet", [("address", "same"), ("added", "same"), ("subnet", "office_open")])
def test_the_machine_reaches_a_card_moved_in_probation(how, subnet):
    """No void, LV9 (LEV4 r2): the VM in probation, its card moves — the internet reaches its administration
    ports again, and the reassertion says it (the rule on the subnet's NSG for the subnet's case)."""
    m = ProbationMachine()
    try:
        m.build(zone_iso="production", zone_now="production", window="none", injector_known=False,
                uri_children=False, exposure="wide", mode="non_disruptive", subnet=subnet)
        m.watch_pass(1)
        m.restore()
        m.watch_pass(30)
        m.watch_pass(30)
        m.gesture()
        assert m.lifted and m.lift_kind == "probation" and m._ours() and not m._flows() & ADMIN
        m.card_moves(how)
        assert m.card_moved == how and m._flows() & ADMIN
        m.reassert()
        assert [e for e in escalations.all_escalations() if e["signal_id"].startswith("reassert-probation-")]
    finally:
        m.teardown()


@pytest.mark.parametrize("exposure,subnet,opens", [("tag_wide", "open", False), ("narrow_wide", "tag_open", True),
                                                   ("group_wide", "open", False), ("narrow_wide", "group_open", True)])
def test_the_machine_reaches_a_tag_deny(exposure, subnet, opens):
    """No void, a deny by service tag (LEV4 r3) or one that names an application group (LEV4 r4): on the VM's
    NSG, the internet still reaches SSH — the rule is placed (LV2, LV7); on the subnet's, the customer opens SSH
    before the rule in probation — the reassertion says it (LV9)."""
    m = ProbationMachine()
    try:
        m.build(zone_iso="production", zone_now="production", window="none", injector_known=False,
                uri_children=False, exposure=exposure, mode="non_disruptive", subnet=subnet)
        assert m._customer_flows() & ADMIN
        m.watch_pass(1)
        m.restore()
        m.watch_pass(30)
        m.watch_pass(30)
        m.gesture()
        assert m.lifted and m.lift_kind == "probation" and m._ours() and not m._flows() & ADMIN
        if opens:
            m.customer_opens()
            assert m.customer_opened and (INTERNET, 22) in m._flows()
            m.reassert()
            assert [e for e in escalations.all_escalations() if e["signal_id"].startswith("reassert-probation-")]
    finally:
        m.teardown()
