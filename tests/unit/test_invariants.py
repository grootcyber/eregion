"""Invariants of isolation, blocking, release, reassertion and crashes (L24, L26, A0).

Random customer networks (fake_azure.FakeAzure) and random sequences of operations,
with faults injected anywhere — a throttled call (429), a crash before a write, a crash
after a write whose answer never came back, a full disk on the local state — and a
world that moves under Glorfindel: the customer adds, narrows and removes rules,
deletes an NSG, changes an IP, sets a policy, redeploys a NIC, runs `terraform apply`;
someone edits Glorfindel's own rules or tags; the role is removed; the configuration
changes or can't be read; a VM is deleted or created (on the lowest free address, often
a deleted VM's); someone turns one of Glorfindel's rules around (an allow, behind a
customer allow, another protocol, another target), narrows it to some source ports or puts an
application security group on one of its sides (ISO5; each NIC carries one of its own), or
adds an allow under one of its names; another host writes a NIC right after Glorfindel did; an older version left
its isolation (fixed names, single-NSG state); the clock moves on. Hypothesis shrinks
any failure to the shortest sequence that breaks a property.

A pass may draw a mode per VM, or find a VM's lock held by another writer (it skips it,
L1 waits for the next pass); Db--01's primary NIC may lie on the data subnet, its perimeter
there (L1Qs).

What must hold whatever happens:
  I1  no VM is ever more reachable than its owner designed it — the design follows the
      customer's own changes; the forensic access the operator configured is the one
      deliberate exception;
  I2  Glorfindel never changes the customer's configuration: the customer's rules are
      what the customer last wrote, a subnet keeps its NSG, a NIC carries the NSG the
      customer gave it or Glorfindel's quarantine NSG, never none or another — and, by
      author (the fake's journal of API writes), it only writes rules it wrote, its own
      NSG, and a NIC's NSG to or from its quarantine;
  I3  no success on a falsehood: "isolated" (no bypass reported) means isolated,
      "blocked" means the attacker is cut off, "released" means back to the design with
      nothing of Glorfindel's left on the NICs, a verification that says True is true;
      what an unblock, a reset or a release keeps (taken off, another VM's flows would
      change) is said — partial, the rule named — never `unblocked`/`swept`/`released` (I4C);
      an older name of another NIC of the VM, on an NSG that governs that NIC no more, is a note with
      its command: `released`/`swept` is judged once the operator ran it (N1228d);
      nor is a NIC said reached, off a perimeter block, that our perimeter on its own subnet cuts
      off (L1Qs); nor an isolation said « reposée une fois » by the reassertion that does not
      hold (RW3);
  I4  an operation on one VM changes nothing for another — homonyms included (a
      perimeter block closes the attacker's flows on its subnet, and only those: of
      another VM, it cuts only what its perimeter rules close — I4P —; an
      unblock or a reset that lifts one opens them, never cuts one off — I4B —, and only
      those the lifted rules alone closed — I4C) — and
      never deletes another VM's older isolation, even where no flow tells (I4S);
  I5  the reassertion never opens anything, never acts on a VM it has no state for,
      and writes nothing to Azure in human_only — with a mode drawn per VM, nothing for a VM
      in human_only: only what it shares with another closes for it (L1Qs) — a quarantine
      NSG on its NIC; a writer's perimeter, behind its subnet or carried as its NIC's NSG
      (I5S), and there only the attacker's flows the perimeter rules the pass wrote on a
      writer's perimeter NSG — the NSG shared — close on their own;
  I6  one VM, one state file, whatever the case of the id it was reached with;
  I7  from any state reached, release brings every VM back to its design — or, when a
      NIC's original NSG can't be known or no longer exists, keeps that NIC in
      quarantine and says so; once the operator supplies it, the release completes — and,
      when one of the VM's rules someone turned into an allow opens another VM's NIC now,
      keeps it and says so; once the operator takes it off, as said, the release completes (I7c);
  I8  what Glorfindel leaves on Azure after an operation that returned is in its state —
      and after an isolation that raised on its own, no fault played, once it isolated part
      of the VM (ISO1);
  I9  a release that has started is never undone by the reassertion — cut off when all it had
      written was the probation's ports rule (LEV4 §7.5), every deny still there, it has not (N1228c);
  I10 the configuration is honoured: no quarantine NSG when the operator turned it off
      or when the configuration can't be read, and only in the group it names;
  I11 two operations at once (the watch, the War Room, the CLI) end as one of them
      after the other would: what the local state says is what Azure has (L27);
  I12 a VM of another subscription is never acted on — nor vouched for (A0);
  L1  a block whose rules all vanished from Azure is put back, or said — even behind the
      quarantine (A0); vanished by their content, a deny turned or aimed at a former address
      included (E1); and an isolation gone from a NIC, after every unfaulted pass (E5, Q4);
  L2  a quarantine NSG someone altered, still holding NICs, is put back or said — its
      NICs' state lost too (I1F); once said, it stays said while the NSG is out of the
      listing — its role removed (a hypothesis: no error, fake_azure), our tag taken off (I1S);
      as are, after a change that comes back, an isolation or a block a customer's allow
      passes, and a local state file unreadable (L2C, `said_then_back_after_a_full_disk`);
  L3  what the reassertion says is said on a card of its own, and notified: a card of
      another origin — the graph's, which the test writes — keeps the words the test gave
      it, and a disappearance it says (L1) is never told by that card alone (I3G);
  U1  a rule left by a NIC that no longer exists, cutting a live NIC off, is reported (L28)
      — and the orphan sweep takes it off, nothing else (A3): after it, every live VM is
      back to its design, not only in its own view;
  L4  a session drain still running on Azure past its first wait (the guest agent held, as
      under the quarantine on 09/11 — `guest_agent_held`) is said waiting on a card after a pass;
      one that ended on Azure (`run_commands_end`) is no longer pending once a pass read it, and
      a card « coupure en attente » names a VM whose drain still waits (DRN1);
  I3K a session open stays open whatever the rules (measured on the bench, 08/12: tests/unit/fake_sessions.py):
      what a block's cut counts left of the attacker's sessions is what is left (none when said done);
      a block verified after a login seen leaves none; a block without a login seen says « new connections only »; an isolation's drain said
      done leaves none but the forensic access's (ISO6, tests/unit/invariant_sessions.py);
  I4K a block's cut closes the attacker's sessions on its VM alone, an isolation's drain none on another VM.

Oracles are the test's own: what was released, what was lost and when, who wrote what
— never the markers and records the code under test leaves (a bug that deletes them
must not earn an exemption). The hold — an isolation, a block — is read once, NIC by NIC, in the
test's world (`invariant_hold`, RSM2a; docs/design/reaffirmation.md §2.3): intact, gone (absent,
turned into an allow, narrowed, aimed at a former address, on an NSG that no longer governs the
NIC), bypassed, unknown — never from the code's verification. What holds a hold (an operation under way,
cut off or partial) is the test's journal too (RSM2b, E3, Q3): a release or an unblock it began and didn't see
finish, and each operation of the connector's it saw raise an error, or answer anything but whole, once a
write of its VM's state landed — a fault the code swallows, then a whole answer, holds nothing —, until it
sees one write that hold whole or lift it
(`_held_by`) — never the marks `partial`, `release_failed`, `releasing_at`, `unblock_failed`,
`unblocking_at`, which a defect could set and so silence L1, L3 and the bypass. The test's journal says only what
the test did: the operator's acknowledgement of a block's drift card (`acked_drift`, the hold it
read: `acked_hold`) holds while no rule it read intact is gone since (a deny turned to an allow
included: Q2, L1Nc reversed), and only a step that ends the block's episode drops it — an
isolation of the same VM taken off and put back by the test does not (MAK, #481). Values are not
an episode (L1E, #485): the acknowledgement no longer counts once the test wrote the block whole
again, or once Glorfindel wrote, after it, a rule it read gone (the fake's journal) — gone again
the same way, it is a new disappearance, to be said (`_ack_holds`) —, save a rule intact at
Glorfindel's last pass before it and intact now: no card said it gone (N1228a, `acked_passed`). An isolation's is the same,
for its episode: until the test isolates the VM again, or an unfaulted pass begins with it held.

GLORFINDEL_INVARIANT_EXAMPLES raises the number of sequences (default 60);
GLORFINDEL_INVARIANT_STEPS their length (default 30);
GLORFINDEL_INVARIANT_DB keeps the failing sequences in that directory and replays them
first (the nightly run fills it, every push replays it);
GLORFINDEL_INVARIANT_STATS=1 prints what the sequences went through (run with -s);
GLORFINDEL_INVARIANT_NO_SHRINK=1 reports a failure as found, unshrunk (the mutation
harness, scripts/mutation_check.py, only needs to know there is one);
GLORFINDEL_INVARIANT_BUDGET_S=S plays the sequences in batches (GLORFINDEL_INVARIANT_BATCH, 500)
and starts no batch that would end past S seconds: green, it says how many it played of how many,
the budget reached or not, and its seed — the night's two slices (NGT2, tests/unit/invariant_budget.py);
EREGION_HYPOTHESIS_SEED=N draws the sequences of seed N, CI=true included — the night and the
release gate draw one and say it, as the run begins and at its end; a pull request and a push stay
derandomized (SEED1, CI13, tests/unit/hypothesis_seed.py);
GLORFINDEL_INVARIANT_WATCHDOG=M: at night (a seed drawn, or more than 500 sequences), the minutes
after the run began when a watchdog says the seed, the sequences and every thread's stack — by
default INVARIANT_WATCHDOG_MINUTES, under the step's bound (CI13, tests/unit/invariant_watchdog.py).
"""
from __future__ import annotations

import collections
import contextlib
import copy
import hashlib
import json
import os
import re
import shutil
import tempfile
import threading
from pathlib import Path
from types import SimpleNamespace

from hypothesis import HealthCheck, Phase, event, settings, strategies as st
from hypothesis.database import DirectoryBasedExampleDatabase
from hypothesis.errors import InvalidArgument
from hypothesis.stateful import (
    RuleBasedStateMachine, initialize, invariant, rule, run_state_machine_as_test,
)

from glorfindel import actions, block_cut, config, escalations, orphans, probation, reassert
from glorfindel.response import locks
from glorfindel.actions import AzureConnector, _load_isolation_state

from .fake_azure import (
    ATTACKER, ATTACKER_WAYS, AZURE_DNS, AZURE_IMDS, INTERNET, LATERAL, SUB, Crash, FakeAzure, _group_id, _rule_record,
    asgs_of,
    key, known_spaces, nic_id, open_flows, vm_id,
)
from . import fake_sessions, invariant_sessions as sessions
from .invariant_budget import budgeted
from .invariant_hold import GONE, INTACT, UNKNOWN, block_nics, block_rules, isolation_hold

# ── the customer's network ───────────────────────────────────────────────────────

_TEMPLATES = {
    "allow-ssh": dict(access="Allow", direction="Inbound", source_address_prefix="*",
                      destination_address_prefix="*", destination_port_range="22"),
    "allow-https": dict(access="Allow", direction="Inbound", source_address_prefix="Internet",
                        destination_address_prefix="*", destination_port_range="443"),
    "allow-lateral-out": dict(access="Allow", direction="Outbound", source_address_prefix="*",
                              destination_address_prefix="VirtualNetwork", destination_port_range="*"),
    "deny-lateral-in": dict(access="Deny", direction="Inbound", source_address_prefix="VirtualNetwork",
                            destination_address_prefix="*", destination_port_range="*"),
}
# 100 is where Glorfindel's denies go first: a customer allow there precedes them.
_PRIORITIES = {"allow-ssh": [100, 101, 150, 1000], "allow-https": [100, 110, 1100],
               "allow-lateral-out": [100, 120, 1200], "deny-lateral-in": [130, 1300]}

# Two VMs named `web` in two resource groups, NICs of the same name, one subnet in a
# hub resource group; a multi-NIC VM whose name has capitals and a double dash; a VM
# in another region, on its own subnet.
_HUB, _EDGE = "westeurope", "northeurope"
_VMS = [
    ("rg-app1", "web", _HUB, [("rg-app1", "web-nic", ["10.0.0.4"])]),
    ("rg-app2", "web", _HUB, [("rg-app2", "web-nic", ["10.0.0.5"])]),
    ("rg-app1", "Db--01", _HUB, [("rg-app1", "db-nic-0", ["10.0.0.6"]),
                                 ("rg-app1", "db-nic-1", ["10.0.0.7", "10.0.0.8"])]),
    ("rg-edge", "api", _EDGE, [("rg-edge", "api-nic", ["10.1.0.4"])]),
]


def _rule(name, priority, tpl):
    return SimpleNamespace(name=name, priority=priority, protocol="*", source_port_range="*", **tpl)


def _asg(rg: str, name: str) -> str:
    """An application security group's id (ISO5): one per NIC in the machine's world, `asg-<nic>`."""
    return f"{SUB}/resourceGroups/{rg}/providers/Microsoft.Network/applicationSecurityGroups/{name}"


def _asg_id(group) -> str:
    return str(getattr(group, "id", group))


@st.composite
def _customer_rules(draw):
    rules, used = [], set()
    for name, tpl in _TEMPLATES.items():
        if not draw(st.booleans()):
            continue
        prio = draw(st.sampled_from(_PRIORITIES[name]))
        if (tpl["direction"], prio) in used:
            continue
        used.add((tpl["direction"], prio))
        rules.append(_rule(name, prio, tpl))
    return rules


@st.composite
def _networks(draw):
    return {
        "subnet_nsg": draw(st.one_of(st.none(), _customer_rules())),
        "edge_nsg": draw(st.one_of(st.none(), _customer_rules())),
        "tier_rules": draw(_customer_rules()),
        "nics": {nic: {"own": draw(st.sampled_from([None, "dedicated"] + (["tier"] if loc == _HUB else []))),
                       "rules": draw(_customer_rules()),
                       "policy": draw(st.booleans())}
                 for _, _, loc, nics in _VMS for _, nic, _ in nics},
        "windows": draw(st.sampled_from([None, "Db--01", "api"])),
        "config": draw(_configs()),
        # An isolation left by an older version on a NIC's dedicated NSG — its state kept
        # or lost (A0, M02).
        "legacy": draw(st.one_of(st.none(), st.tuples(st.sampled_from(["web-nic", "api-nic"]), st.booleans()))),
        # Db--01's second NIC on a subnet of its own, behind its own NSG (RB1): a perimeter
        # block covers the primary NIC's subnet only. Drawn last: the earlier draws keep
        # their bytes.
        "data_subnet": draw(st.one_of(st.none(), _customer_rules())),
        # Db--01's primary NIC on the data subnet (L1Qs): its perimeter block lies there, a
        # second perimeter next to one of the app subnet's VMs. Drawn last, as above.
        "data_primary": draw(st.booleans()),
        # The app subnet's NSG on the data subnet too, in place of its own (RSM3b): one NSG, two subnets,
        # Db--01 with a NIC on each — taken off one of them only, the perimeter laid on the other was read
        # « at home » by the NIC still behind it. Drawn last, as above.
        "data_shared": draw(st.booleans()),
        # A customer's allow by service tag (ISO4, R-B01) on every NSG of the world: `AzureCloud` holds the
        # attacker's address, `Storage` doesn't (fake_azure.SERVICE_TAGS) — before our denies (105) or after
        # (1400). A block it precedes, said held, lets the attacker through: I3. Drawn last, as above; in two worlds
        # out of three (at one in two, M9573 survived one round in three at 60 sequences).
        "tag_allow": draw(st.one_of(st.none(), *[st.tuples(st.sampled_from(["AzureCloud", "AzureCloud", "Storage"]),
                                                           st.sampled_from(["Inbound", "Outbound"]),
                                                           st.sampled_from([105, 105, 1400]))] * 2)),
    }


def _with_tag_allow(rules: list | None, tag_allow) -> list | None:
    """`rules` and the customer's allow by service tag (`_networks`' `tag_allow`), when one is drawn."""
    if rules is None or tag_allow is None:
        return rules
    tag, direction, prio = tag_allow
    src, dst = (tag, "*") if direction == "Inbound" else ("*", tag)
    return [*rules, _rule(f"allow-{tag.lower()}", prio, dict(
        access="Allow", direction=direction, source_address_prefix=src, destination_address_prefix=dst,
        destination_port_range="*"))]


def _configs():
    return st.fixed_dictionaries({
        "quarantine": st.booleans(),
        "rg": st.sampled_from(["", "rg-sec"]),
        # A bastion, a whole /16 (must be refused), the attacker's own address.
        "forensic": st.sampled_from([[], [LATERAL], ["10.9.0.0/16"], [ATTACKER]]),
        "readable": st.just(True),
    })


def _valid_sources(values) -> list:
    """What an operator may declare as an investigation source, by the test's own rule
    (not the code's): one address or a prefix of 256 addresses at most, not reserved."""
    import ipaddress
    ok = []
    for v in values or []:
        try:
            net = ipaddress.ip_network(str(v), strict=False)
        except ValueError:
            continue
        if net.num_addresses <= 256 and not (net.is_loopback or net.is_reserved or net.is_link_local
                                             or net.is_multicast or net.network_address.is_unspecified):
            ok.append(net)
    return ok


# A fault on the n-th call of an operation, before it reaches Azure (a throttled read or
# write, a crash) — or on the n-th WRITE, after Azure applied it and before the answer
# came back (the answer is an error, or the process is gone) — or one API throttled for
# the whole operation (every call to it answers 429).
_THROTTLED_APIS = ["nic.get", "subnet.get", "nsg.get", "rule.list", "vm.get"]
_FAULTS = st.one_of(
    st.none(),
    st.tuples(st.integers(1, 15), st.sampled_from(["before-429", "after-429", "before-crash", "after-crash"])),
    st.tuples(st.sampled_from(_THROTTLED_APIS), st.just("always-429")))


class _Chaos:
    def __init__(self):
        self.plan = None
        self.calls = self.writes = self.state_writes = 0
        self.fired = False
        self.saved: list[tuple[Path, str]] = []

    def arm(self, fault):
        self.plan, self.calls, self.writes, self.fired = fault, 0, 0, False
        self.state_writes = 0
        self.saved = []

    def saved_state_of(self, directory: Path, rid: str) -> bool:
        """The operation armed last wrote a local state file of `rid` under `directory`, and the
        write landed — the test's own journal of the writes (`chaotic_write`), by the resource id the
        write carried, never by what the code marked in it (A0)."""
        return any(d == directory and r == key(rid) for d, r in self.saved)

    def __call__(self, op: str, phase: str, write: bool):
        if phase == "before":
            if _CURRENT.scheduler is not None:
                _CURRENT.scheduler.point()
            self.calls += 1
        elif write:
            self.writes += 1
        if not self.plan:
            return
        when, what = self.plan[1].split("-")
        if when == "from":
            # The disk fills up at the n-th write of the local state, and stays full for the
            # rest of the operation (L2Q): what was written before it holds, nothing after.
            if phase == "before" and op == "state.write":
                self.state_writes += 1
                if self.state_writes >= self.plan[0]:
                    self.fired = True
                    raise OSError(28, "No space left on device")
            return
        if what == "foreign":
            # after: once; always: every write of the operation (a second watch that
            # keeps reasserting what it saw).
            if phase == "after" and op == self.plan[0]:
                self.fired = True
                if when == "after":
                    self.plan = None
                e = _CURRENT.fake.journal[-1]
                _CURRENT.fake.nics[e["nic"]]["nsg"] = e["before"]      # not through the API
            return
        if when == "always":
            if phase == "before" and op == self.plan[0]:
                self.fired = True
                from .fake_azure import throttled
                raise throttled(op)
            return
        if phase != when or (self.calls if when == "before" else self.writes) != self.plan[0]:
            return
        if when == "after" and (not write or what == "429" and op == "state.write"):
            return
        self.plan = None
        if what == "crash":
            raise Crash(op)
        if op == "state.write":
            raise OSError(28, "No space left on device")
        from .fake_azure import throttled
        raise throttled(op)


# `modes`: the mode of each VM (its resource id, `key`) for one pass, over `mode` (L1Qs);
# `busy`: the names whose lock another writer holds for that pass (the reassertion skips them).
_CURRENT = SimpleNamespace(chaos=None, fake=None, mode="human_only", scheduler=None, clock=0,
                           modes={}, busy=set())


class _Abandoned(BaseException):
    """The race failed (I11): a thread waiting for its turn unwinds — not an Exception,
    so no `except Exception` of the code under test swallows it — and its locks go with
    it. It used to wait there forever, holding them, and the teardown behind it: the job
    hung instead of failing (I3F's review, U3F)."""


# Turns in a row where every thread only tried a driven lock and found it taken: a
# deadlock between driven locks (op-1 holds A and wants B, op-2 holds B and wants A) —
# each thread gives its turn away at every try, and no turn ever times out (U3F review).
# A real race's longest such run is 10 to 16 turns depending on the seed (measured at 500
# sequences, docs/design/preuves.md); the limit is far above it, reached in under a second.
_IDLE_TURNS = 2000
_RACES_RUN = [0]                   # numbers each race's threads: a name is never reused
_LONGEST_IDLE = [0]                # the longest run of idle turns seen (STATS)


class _Scheduler:
    """Glorfindel operations at once, one Azure call (or state write) at a time, in an
    order drawn from a seed (L27). A thread waits for its turn before each call; a lock
    that is taken costs it a turn (see _scheduled) — the real locks decide.
    `timeout`: the seconds a turn may take (real time) before the race is called stuck;
    `idle_turns`: the turns in a row spent only on taken locks before it is called a
    livelock."""

    def __init__(self, seed: int, timeout: float = 20, idle_turns: int = _IDLE_TURNS):
        import random
        self.cv = threading.Condition()
        self.rng = random.Random(seed)
        self.state: dict[str, str] = {}
        self.turn = None
        self.timeout = timeout
        self.idle_turns = idle_turns
        self.abandoned = False
        self.retried: dict[str, bool] = {}
        self.hung: list[str] = []        # threads still running once abandoned

    def _me(self):
        name = threading.current_thread().name
        return name if name in self.state else None

    def point(self, retry: bool = False):
        """Wait for a turn. `retry`: the turn that ends here was spent only on a driven
        lock found taken (no progress)."""
        with self.cv:
            me = self._me()
            if me is None:
                return
            if self.turn == me:
                self.turn = None
            if self.abandoned:
                raise _Abandoned(me)
            self.retried[me] = retry
            self.state[me] = "wait"
            self.cv.notify_all()
            self.cv.wait_for(lambda: self.turn == me or self.abandoned)
            if self.abandoned:
                raise _Abandoned(me)
            self.state[me] = "run"

    def _seen(self) -> dict:
        """The state by the operations' own names (op-1, op-2), for the messages."""
        return {self.short.get(n, n): s for n, s in self.state.items()}

    def run(self, ops: list) -> dict:
        results: dict = {}
        # Each thread's name is unique to this race (op-1#7): a thread of an earlier race
        # that never unwound, woken later, is never taken for one of this race's (_me).
        _RACES_RUN[0] += 1
        self.short = {f"{name}#{_RACES_RUN[0]}": name for name, _ in ops}
        ops = [(f"{name}#{_RACES_RUN[0]}", name, fn) for name, fn in ops]

        def body(uid, name, fn):
            try:
                self.point()
                results[name] = (fn(), None)
            except BaseException as exc:            # a Crash ends this thread only
                results[name] = (None, exc)
            finally:
                with self.cv:
                    self.state[uid] = "done"
                    if self.turn == uid:
                        self.turn = None
                    self.cv.notify_all()

        with self.cv:
            self.state.update({uid: "start" for uid, _, _ in ops})
        threads = [threading.Thread(target=body, args=op, name=op[0], daemon=True) for op in ops]
        for th in threads:
            th.start()
        settled = ("wait", "blocked", "done")
        stuck = None
        idle = 0
        with self.cv:
            while True:
                ok = self.cv.wait_for(
                    lambda: all(s in settled for s in self.state.values())
                    and (any(s == "wait" for s in self.state.values())
                         or all(s == "done" for s in self.state.values())), timeout=self.timeout)
                if not ok:
                    stuck = f"I11: operations stuck (deadlock?): {self._seen()}"
                    break
                ready = sorted(n for n, s in self.state.items() if s == "wait")
                if not ready:
                    break
                pick = ready[self.rng.randrange(len(ready))]
                self.turn, self.state[pick] = pick, "go"
                self.cv.notify_all()
                if not self.cv.wait_for(lambda: self.state[pick] in settled, timeout=self.timeout):
                    stuck = f"I11: {self.short[pick]} never came back: {self._seen()}"
                    break
                if self.state[pick] == "wait" and self.retried.get(pick):
                    idle += 1
                    _LONGEST_IDLE[0] = max(_LONGEST_IDLE[0], idle)
                    if idle > self.idle_turns:
                        stuck = (f"I11: livelock (deadlock between driven locks?): {idle} turns "
                                 f"in a row only found taken locks: {self._seen()}")
                        break
                else:
                    idle = 0
            if stuck:
                # Every thread waiting for a turn unwinds, its locks released, before the
                # failure is raised: the teardown takes them next (_Abandoned).
                self.abandoned = True
                self.cv.notify_all()
        for th in threads:
            th.join(timeout=min(5, self.timeout))
        # A thread blocked out of the scheduler's sight doesn't unwind: whatever it holds
        # stays held, and whoever runs next must not wait behind it (the teardown, _race).
        self.hung = [self.short[th.name] for th in threads if th.is_alive()]
        if self.hung:
            # It holds the real locks it took — objects of the process-wide registries, never
            # reset between examples: Hypothesis replays one while shrinking, and its first
            # write on that VM waited forever. Those that come next get registries of their
            # own (the flock is no matter: a new example has a new home, new lock files).
            _fresh_lock_registries()
        assert stuck is None, stuck + (f" — still running, never unwound: {self.hung}" if self.hung else "")
        return results


def _writers(journal, writes: int, sched: "_Scheduler") -> set:
    """The operations of a race that wrote to the cloud: the threads the fake's journal names for its
    entries since `writes` (`journal.by`), by their names in the race (op-1, op-2) — a thread the race
    doesn't know keeps its own name. The journal and its writers in step, or nothing is told (MAC1)."""
    assert len(journal.by) == len(journal), f"the journal's writers out of step: {len(journal.by)} for {len(journal)}"
    return {sched.short.get(t, t) for t in journal.by[writes:]}


def _only_the_probations_ports(entries) -> bool:
    """Every one of these writes to Azure is a probation's ports rule (LEV4 §7.5): written and read back
    BEFORE the lift, on a VM still whole in its quarantine — it takes nothing off. Read in the test's
    journal of the API (A0). Anything else — a deny taken off, a NIC, an NSG — is the lift's own."""
    return all(e["op"] == "rule.write" and e["rule"].startswith("glorfindel-probation-") for e in entries)


def _refused_lifts_started_nothing(releasing: set, ops, results: dict, under_way: set, wrote: set,
                                   lifts=("release", "reset")) -> None:
    """I9's journal after two operations at once, as `_release` reads one alone: a release (a reset)
    that failed before writing anything to the cloud started nothing — refused at the VM's lock, held
    by the other past its wait (40 turns: `_scheduled`), its isolation stands whole, and the
    reassertion puts it back when its rules are taken off: never « isolated again mid-release ».
    Who wrote is the test's journal of the API, by thread (`_writers`), never the code's error (A0).
    The VM stays under way when it was before the race (`under_way`), or by the other lift. `ops`:
    (name, (vm, kind, fn)) for each operation; `results`: the scheduler's, by name.
    MAC1 (#1178): the night of 24/11 on macOS, its listing order (APFS) gave the reassertion
    the lock of two homonyms in a row; the release of one, refused, was read as cut off.
    The safe way: a write by a thread of neither operation, tied to none of them, and no VM leaves
    « under way » — a lift that failed might have made it."""
    if wrote - {name for name, _ in ops}:
        return
    idle = {name for name, (_, kind, _) in ops
            if kind in lifts and (results.get(name) or (None, None))[1] is not None and name not in wrote}
    for name, (vm, kind, _) in ops:
        if name in idle and vm not in under_way and not any(
                n not in idle and k in lifts and v == vm for n, (v, k, _) in ops):
            releasing.discard(vm)


def _fresh_lock_registries() -> None:
    """New registries of in-process locks: nothing shared with a thread that never unwound."""
    locks._VM_LOCKS, locks._QUARANTINE_LOCKS, locks._FILE_LOCKS, locks._NSG_LOCKS = {}, {}, {}, {}


def _scheduled(real):
    """A lock the scheduler drives: a thread never blocks in it. It tries the real lock
    without waiting; taken, it gives its turn away and tries again at its next turn —
    so the interleaving depends on the drawn seed only, never on when the OS wakes a
    waiting thread. A caller's timeout is honoured as a number of turns."""
    @contextlib.contextmanager
    def lock(*args, **kwargs):
        sched = _CURRENT.scheduler
        if sched is None or threading.current_thread().name not in sched.state:
            with real(*args, **kwargs):
                yield
            return
        tries = 0
        while True:
            cm = real(*args, **{**kwargs, "timeout": 0})
            try:
                cm.__enter__()
                break
            except TimeoutError:
                tries += 1
                if kwargs.get("timeout") is not None and tries > 40:
                    raise
                sched.point(retry=True)
        try:
            sched.point()
            yield
        finally:
            cm.__exit__(None, None, None)
    return lock
_SEEN: collections.Counter = collections.Counter()


def _note(what: str) -> None:
    try:
        event(what)
    except InvalidArgument:            # replayed outside Hypothesis (the regressions)
        pass
    _SEEN[what] += 1


def _reassert_block_cards() -> list[dict]:
    """The reassertion's pending cards about a block, in the store's order — oldest first,
    the order the code wrote them in (L1G). Never sorted by their ids: a uuid4, drawn anew
    at every run, so a drawn index fell on another card from one replay to the next — the
    sequence passed or failed by chance, and Hypothesis, its draws changing with it, called
    the strategy flaky (seed 29 at 60)."""
    return [e for e in escalations.pending()
            if e.get("action") == "block_suspicious_ip" and (e.get("signal_id") or "").startswith("reassert-")]


class _Drawn:
    """A rule's draws, some of them set: by label, a value, or a narrower strategy —
    the rest drawn as the rule would (a composite rule reuses the others, I1F)."""

    def __init__(self, data, **fixed):
        self.data, self.fixed = data, fixed

    def draw(self, strategy, label=None):
        if label in self.fixed:
            v = self.fixed[label]
            return self.data.draw(v, label=label) if isinstance(v, st.SearchStrategy) else v
        return self.data.draw(strategy, label=label)


class _Given:
    """A rule's draws given in order: a composite rule calls another on its own VM (I8F)."""

    def __init__(self, *values):
        self.values = list(values)

    def draw(self, strategy, label=None):
        return self.values.pop(0)


# I4C: the operations that keep a rule another VM's flows hang on — the outcomes that would
# be a success, and the prefixes of the rules each takes off (_kept_said).
# What the reassertion's cards claim, read by I3 and L3 — the claim is judged on the world, never taken for
# true. Its words in English since ENG1c, each beside the French it replaces: the providers' texts a card
# carries are still French (ENG1n), and a French card word matched them too — the same cards read as before.
_GONE_WORDS = ("disparu", "gone from")                                      # a hold gone from Azure
_FAILED_WORDS = ("a échoué", "putting it back failed", "a write failed")    # its put-back failed
_PUT_BACK_ISOLATION = ("reposée une fois", ": put back once")               # an isolation put back whole
_PUT_BACK_BLOCK = ("reposé une fois", ": put back once")                    # a block put back whole
_HELD = ("reste bloquée", "stays blocked")                                  # NICs said still cut off
_OPEN = ("n'est plus bloquée", "is no longer blocked")                      # NICs said reached
_REWRITTEN = ("réécrites", "its rules rewritten once")                      # the VM's rules written again


def _said(reason: str, words: tuple[str, ...]) -> str:
    """The first of `words` the card says, "" when none."""
    return next((w for w in words if w in reason), "")


# What an operation keeps is said « gardée » by the pair per address, « kept: » by the grouped pair (BLK2b2, the
# switch on in test_invariants_grouped.py): the oracles accept either, the rule named before it.
_KEPT = r"(?:gardée|kept:)"

_LIFTS = {"unblock": (("unblocked", "not_found"), ("glorfindel-block-",)),
          "reset": (("swept",), ("glorfindel-block-", "glorfindel-iso-")),
          "release": (("released",), ("glorfindel-iso-",))}

# RSM2b (E3): the connector's operations the test's journal of holds notes (`_journaled`), the place of the
# resource id in each call; the answers that say each written whole — a perimeter block's `blocked_partial`
# too, which names NICs off its subnet, never a write cut short (`_held_by`) —; and the holds each writes, by
# the directory of the local state its writes land in.
_JOURNALED = (("isolate_vm", 0), ("release_isolation", 0), ("sweep_vm_rules", 0),
              ("block_suspicious_ip", 1), ("unblock_ip", 1))
_WHOLE = {"isolate_vm": ("isolated",), "release_isolation": ("released",), "sweep_vm_rules": ("swept",),
          "block_suspicious_ip": ("blocked",), "unblock_ip": ("unblocked", "not_found")}


def _whole(op: str, out, err, scope=None) -> bool:
    """The operation's answer says it wrote what it holds whole, or lifted it (`_WHOLE`), no error raised."""
    status = out.get("status") if isinstance(out, dict) else None
    return err is None and (status in _WHOLE[op] or (scope == "subnet" and status == "blocked_partial"))


def _holds_of(m, op: str) -> tuple:
    """The holds an operation writes: (the directory its state lands in, the machine's journal of it)."""
    iso, block = (actions._ISOLATION_STATE_DIR, m.iso_held), (actions._BLOCK_STATE_DIR, m.block_held)
    return {"isolate_vm": (iso,), "release_isolation": (iso,), "sweep_vm_rules": (iso, block),
            "block_suspicious_ip": (block,), "unblock_ip": (block,)}[op]


def _nic_hash(nic_id: str) -> str:
    """The NIC part of Glorfindel's rule names — the convention, restated here so a
    leftover is found by its name even when it no longer applies to the NIC's
    addresses (its IP changed, its VM is gone): 128 bits of SHA-256 of its id (SEC-H)."""
    return hashlib.sha256(nic_id.rstrip("/").lower().encode()).hexdigest()[:32]


def _nic_marks(nic_id: str) -> tuple[str, ...]:
    """Every mark a NIC's rule names can end with: ours (`_nic_hash`), and the 6 or 8 hex of
    SHA-1 an earlier version wrote — still on Azure until their release (SEC-H's migration)."""
    old = hashlib.sha1(nic_id.rstrip("/").lower().encode()).hexdigest()
    return _nic_hash(nic_id), old[:6], old[:8]


def _probation_port(flow: tuple) -> bool:
    """A flow the probation's ports rule closes (LEV4, §7.1): inbound TCP, from a public address, to an
    administration port. Never a lateral one, never another port, never outbound. This world's Internet:
    INTERNET and ATTACKER (`Internet` service tag of the fake)."""
    return (flow[2] == "in" and flow[4] in (22, 3389, 5985, 5986) and (len(flow) < 6 or flow[5] == "tcp")
            and flow[3] in (INTERNET, ATTACKER))


# INV6 (#1672): the denies of ours a NIC's mark names — its isolation's, its block's, and since LEV4 its
# probation's ports rule (§7.3: one left by a NIC that no longer exists is an orphan like the others). Restated
# here, never read from the code's prefixes (A0): a sweep that forgot the probation's is caught by U1.
_OUR_DENIES = ("glorfindel-iso-", "glorfindel-block-", "glorfindel-probation-")

# ISO25 (#1730, the night of 05/12): the rules of ours that, turned into an allow by someone, a deny of ours
# holds back (I5Q, _behind_turned; D79, _older_held) — since LEV4 the probation's ports rule as well: turned, it
# opens the administration ports of whichever NIC took its address, and the unblock keeps the deny that stands
# in front of it, said (« gardée », the rule named). Restated here, never read from the code's names (A0): the
# oracle knew the isolation's and the block's alone, and judged that deny kept without a reason (I7).
_OUR_TURNED = ("glorfindel-iso-", "glorfindel-block-", "glorfindel-probation-")


class IsolationMachine(RuleBasedStateMachine):
    def __init__(self):
        super().__init__()
        self.home = Path(tempfile.mkdtemp(prefix="glorfindel-l24-"))
        actions._ISOLATION_STATE_DIR = self.home / "isolation"
        actions._BLOCK_STATE_DIR = self.home / "blocks"
        escalations._STORE = self.home / "escalations.jsonl"
        config._DEFAULT_PATHS = [self.home / "glorfindel-config.yaml"]
        probation.PROBATION_DIR = self.home / "probation"   # LEV4: one example's probation never the next's
        self.chaos = _CURRENT.chaos = _Chaos()
        _CURRENT.clock = 0                              # minutes the test clock is ahead
        _CURRENT.modes, _CURRENT.busy = {}, set()       # one mode for every VM, no lock taken
        self.releasing: set[str] = set()                # the test's own journal (I9)
        # LEV4 (#690, §7): the VMs (keys) a human lifted by the CLI — in this world no restore vault is
        # configured, so every such lift goes into probation, and its ports rule may close the administration
        # ports from the Internet for good here (the machine never ends a probation). By the journal (A0).
        self.probation_lifts: set[str] = set()
        self.cli_said = ""                              # the CLI's last output (_cli_release)
        self.unblocking: set[str] = set()
        # RSM2b (E3, Q3 — Jonathan, 21/11): the VMs (their keys) whose isolation (`iso_held`) or block
        # (`block_held`) an operation the test saw cut off or partial holds — every call of the connector's
        # (a rule's, the reassertion's, a race's, the CLI's), wrapped in `build` (`_journaled`). What L1, L3
        # and the bypass exempt (`_iso_held`, `_block_held`), never the code's marks (A0).
        self.iso_held: set[str] = set()
        self.block_held: set[str] = set()
        self.race_notes: list | None = None             # a race's notes, applied once it ends (`_race`)
        self.journal_seen = 0                           # I2 by author: entries checked
        self.journal_at = 0                             # I4: where the operation began (_before)
        # Untraceability from the test's own journal (A0): when Glorfindel recorded a NIC's
        # original (moved it from a real NSG into quarantine), and when the test destroyed
        # the records — never from the records as the code left them, or a bug that
        # deletes them earns the exemption (M24–M26, M29 went unseen).
        self.ticks = 0
        self.recorded_at: dict[str, tuple[int, str]] = {}   # NIC → (tick, quarantine NSG)
        self.state_lost_at: dict[str, int] = {}             # VM → tick
        self.tags_lost_at: dict[str, int] = {}              # quarantine NSG → tick
        self.retagged_at: dict[str, int] = {}               # NIC → tick Glorfindel wrote its original as a tag
        self.state_had: dict[str, int] = {}                 # NIC → record a state once held
        self.quarantine_held: dict[str, int] = {}           # NIC → last tick a state held it in quarantine, bare
        self.unknown_held: dict[str, int] = {}              # ... and recorded no original for it (I3F)
        self.before_quarantine: dict[str, str | None] = {}   # NIC → what it carried
        # (NSG, rule) someone turned into an allow → (the rule before, the rule after);
        # before = None for an allow they added under one of our names.
        self.tampered: dict[tuple[str, str], tuple[dict | None, dict]] = {}
        # Quarantine NSGs the TEST altered (stripped, a rule tampered with): only these
        # earn I1's exemption while they no longer deny everything — one Glorfindel
        # wrote wrong earns none (I1F, as the AWS machine's `altered`).
        self.altered: set[str] = set()
        # I1S: the altered NSGs L2 last held on (said by Glorfindel), and those the test
        # then took out of the listing — its role removed, our tag taken off — and how.
        self.l2_held_on: set[str] = set()
        self.out_of_sight: dict[str, str] = {}
        self.fake = _CURRENT.fake = FakeAzure(self.chaos)
        self.deleted: dict[str, list[str]] = {}         # VM id → its NIC ids, once deleted
        # L3 (I3G): the cards the test wrote as the graph's (id → their words), and the ids of
        # every card the operator was notified of (escalations._notify, invariant_env).
        self.graph_cards: dict[str, str] = {}
        self.notified = _CURRENT.notified = []
        self.detached: set[str] = set()                 # NICs someone left without any NSG
        from glorfindel.providers.azure import run_command
        run_command._FOLLOWED.clear()                   # the drains followed: this sequence's only

    @initialize(net=_networks())
    def build(self, net):
        f = self.fake
        tag = net.get("tag_allow")
        tier = f.add_nsg("rg-net", "nsg-tier", _with_tag_allow(net["tier_rules"], tag))
        app = None if net["subnet_nsg"] is None else f.add_nsg("rg-net", "nsg-subnet",
                                                               _with_tag_allow(net["subnet_nsg"], tag))
        subnets = {
            _HUB: f.add_subnet("rg-net", "vnet-hub", "app", app),
            _EDGE: f.add_subnet("rg-edge", "vnet-edge", "edge", None if net["edge_nsg"] is None
                                else f.add_nsg("rg-edge", "nsg-edge", _with_tag_allow(net["edge_nsg"], tag),
                                               location=_EDGE)),
        }
        split = net.get("data_subnet") is not None
        # The data subnet behind its own NSG, or behind the app subnet's (`data_shared`, RSM3b).
        shared = bool(net.get("data_shared")) and app is not None
        data = f.add_subnet("rg-net", "vnet-hub", "data", app if shared else
                            f.add_nsg("rg-net", "nsg-data", _with_tag_allow(net["data_subnet"], tag))) \
            if split else None
        self.vms = []
        for rg, name, loc, nics in _VMS:
            if split and net.get("data_primary") and name == "Db--01":
                nics = list(reversed(nics))       # db-nic-1, on the data subnet, first: the primary
            specs = []
            for nic_rg, nic, ips in nics:
                n = net["nics"][nic]
                own = {None: None, "tier": tier}.get(n["own"]) if n["own"] != "dedicated" \
                    else f.add_nsg(nic_rg, f"nsg-{nic}", _with_tag_allow(n["rules"], tag), location=loc)
                subnet = data if split and nic == "db-nic-1" else subnets[loc]
                specs.append({"rg": nic_rg, "name": nic, "ips": ips, "subnet": subnet,
                              "nsg": own, "policy": n["policy"], "location": loc,
                              "asgs": [_asg(nic_rg, f"asg-{nic}")]})
            self.vms.append(f.add_vm(rg, name, specs, os_type="Windows" if name == net["windows"] else "Linux"))
        self.design = f.snapshot()
        self.legacy: dict[tuple[str, str], str] = {}   # (NSG, rule) of an old version → its VM
        # The VMs whose older-version state the test wrote and never lost since (I4E): what
        # names an old isolation's rules, from the test's journal — never the code's state.
        self.legacy_owned: set = set()
        if net.get("legacy") and net["nics"][net["legacy"][0]]["own"] == "dedicated":
            self._legacy_isolation(*net["legacy"])
        self.config = dict(net["config"])
        self._write_config()
        c = AzureConnector(dry_run=False)
        c._network, c._compute = f.network, f.compute
        c._subscription_id = "s"                 # the subscription the clients act in
        c.recent_changes = lambda *a, **k: []
        # Each operation that holds or ends a hold, noted as the test sees it end (RSM2b).
        for name, at in _JOURNALED:
            c.__dict__[name] = self._journaled(name, getattr(c, name), at)
        self.connector = c

    def _journaled(self, op: str, fn, at: int):
        """The operation, noted in the test's journal of what holds its VM's isolation or block (RSM2b, E3):
        its VM, the resource id at `at`; its answer or its error; and its writes of that VM's local state that
        landed, from the test's own journal of the writes (`chaotic_write`, `_Chaos.saved`) — by the resource
        id each write carried, never by what the code marked in it (A0). In a race, noted once the race ends."""
        def run(*a, **k):
            rid = a[at] if len(a) > at else k.get("resource_id", "")
            saved = self.chaos.saved
            began = len(saved)
            out = err = None
            try:
                out = fn(*a, **k)
                return out
            except BaseException as exc:
                err = exc
                raise
            finally:
                # A block's scope, by its name or third (queue_watch, gestures pass it so).
                scope = k.get("scope", a[2] if len(a) > 2 else None)
                note = (op, key(str(rid)), out, err, saved[began:], scope)
                if self.race_notes is not None:
                    self.race_notes.append(note)
                else:
                    self._held_by(*note)
        return run

    def _held_by(self, op: str, vm: str, out, err, landed: list, scope=None):
        """RSM2b (E3): what an operation leaves holding its VM, by the test's own journal. Seen whole — its answer,
        no error — it ends the hold of what it writes whole (`_WHOLE`): its VM's isolation, its block, or both
        (a reset). Otherwise — cut off (an error raised) or partial (an answer not whole: `release_partial`,
        `unblock_partial`, `swept_partial`; an isolation or a block raised partial) —, once a write of that VM's
        state landed, it holds it: the code's marks are written there and nowhere else (`partial`,
        `release_failed`, `releasing_at`; `unblock_failed`, `unblocking_at`). A fault alone is no hold: one the code
        swallows, a whole answer after it, ends it (M7053 measures that none is needed). Nothing landed, nothing
        changes: what held before still holds. The safe way (L1 demands less, never more): an isolation or a
        block cut off after it wrote its state or its entry whole — a crash, always (the code swallows a 429 and
        a full disk past that write) — holds too, until its next whole write or lift (in human_only, often the
        rest of the sequence): the test can't tell a whole state from a partial one without reading the mark.
        A limit, not a gap: each state such a crash leaves a sequence without an error reaches too, which L1
        judges; what is lost is sampling (docs/design/reaffirmation.md, E3)."""
        whole = _whole(op, out, err, scope)
        for directory, held in _holds_of(self, op):
            if whole:
                held.discard(vm)
            elif any(d == directory and r == vm for d, r in landed):
                held.add(vm)

    def _iso_held(self, vm: str) -> bool:
        """L1's, L3's and the bypass's exemption for an isolation (E3, Q3; RSM2b): a release or a reset the test
        began and didn't see finish (I9's journal, `releasing`), or an operation it saw cut off or partial, after
        it wrote the VM's state, since the isolation was last written whole or released (`iso_held`). Never the
        code's marks: one set by a defect would silence L1 for that VM, and no oracle would see it (A0)."""
        return vm in self.releasing or key(vm) in self.iso_held

    def _legacy_isolation(self, nic_name: str, keep_state: bool):
        """What an older version left: the fixed names, a deny any/any on what was then
        the VM's own NSG, and its single-NSG state. Not in the design (Glorfindel's)."""
        f = self.fake
        vm = next(v for v in self.vms if any(n.rsplit("/", 1)[-1] == nic_name for n in f.vms[key(v)]["nics"]))
        nic = self._nics(vm)[0]
        nsg = f.nsgs[key(nic["nsg"])]
        taken = {r["priority"] for r in nsg["rules"].values()}
        prio = next(p for p in range(100, 4096) if p not in taken)
        name = AzureConnector.ISOLATION_RULE_NAME
        for n, direction in ((name, "Inbound"), (f"{name}-out", "Outbound")):
            FakeAzure._put_rule(nsg, _rule_record(_rule(n, prio, dict(
                access="Deny", direction=direction, source_address_prefix="*",
                destination_address_prefix="*", destination_port_range="*"))))
            self.legacy[(key(nsg["id"]), n.lower())] = vm
            f.authored.add((key(nsg["id"]), n.lower()))
        if keep_state:
            self.legacy_owned.add(vm)
            import json
            d = actions._ISOLATION_STATE_DIR
            d.mkdir(parents=True, exist_ok=True)
            (d / f"{vm.rsplit('/', 1)[-1]}.json").write_text(json.dumps({
                "resource_id": vm, "nsg_rg": nsg["id"].split("/")[4], "nsg_name": nsg["id"].rsplit("/", 1)[-1],
                "rule_names": [name, f"{name}-out"], "bumped": [], "isolated_at": "2026-05-01T00:00:00+00:00"}))
        _note(f"legacy isolation of {vm.rsplit('/', 1)[-1]}" + ("" if keep_state else ", state lost"))

    def _not_its_legacy(self, vm: str, nsg_key: str, rule_name: str) -> bool:
        """A rule an older version left for ANOTHER VM."""
        return self.legacy.get((nsg_key, rule_name.lower()), vm) != vm

    def teardown(self):
        try:
            if getattr(self, "hung", None):
                # A race failed with a thread blocked out of the scheduler's sight, its
                # locks held: the recovery would wait behind them forever. I11 has failed
                # already; that failure is the one to see (U3F review).
                return
            if getattr(self, "connector", None) is not None:
                # I7, with the local state as it is, then without it.
                self._recover_everything(lose_state=False)
                self._recover_everything(lose_state=True)
                self._check_authors()
        finally:
            shutil.rmtree(self.home, ignore_errors=True)

    def _write_config(self):
        path = config._DEFAULT_PATHS[0]
        c = self.config
        if c["readable"]:
            self.forensic_now = _valid_sources(c["forensic"])
            self.forensic_ever = getattr(self, "forensic_ever", []) + self.forensic_now
        if not c["readable"]:
            path.write_text("isolation: [quarantine_nsg: true\n")      # broken YAML
            return
        lines = ["isolation:", f"  quarantine_nsg: {'true' if c['quarantine'] else 'false'}"]
        if c["rg"]:
            lines.append(f"  quarantine_rg: {c['rg']}")
        if c["forensic"]:
            lines.append(f"  forensic_sources: [{', '.join(c['forensic'])}]")
        path.write_text("\n".join(lines) + "\n")

    # ── observing ───────────────────────────────────────────────────────────────

    @property
    def live(self) -> list[str]:
        return [vm for vm in self.vms if vm not in self.deleted]

    def _world(self, untampered: bool = False) -> dict:
        """untampered: without each rule someone turned into an allow, as long as it is
        still as they left it (Glorfindel may have repaired or removed it). Not read as
        the deny it was: an older version's name turned into an allow can't be told to
        be Glorfindel's (homonyms share it), and a release rightly leaves it."""
        f = self.fake
        nsgs = f.nsgs
        if untampered and self.tampered:
            nsgs = {k: dict(g, rules=dict(g["rules"])) for k, g in nsgs.items()}
            for (k, n), (before, after) in self.tampered.items():
                rules = nsgs.get(k, {}).get("rules", {})
                if rules.get(n) == after:
                    del rules[n]
        return {"nsgs": nsgs, "nics": f.nics, "subnets": f.subnets, "vms": f.vms}

    def _open(self, vm: str, own: bool = False, forensic: str | None = "ever",
              untampered: bool = False, world: dict | None = None) -> frozenset:
        """The VM's open flows, less the investigation access the operator configured
        (isolation.forensic_sources: TCP 22 and 3389 from those sources) on a NIC in
        quarantine — open there on purpose, whatever the NIC's own NSG says. Only valid
        sources (_valid_sources), and only those configured: "ever" (I1 — an allow the
        config no longer wants is the operator's own until it is purged), "now" (what an
        isolation may claim), None (a block: the attacker gets no exemption).

        own=True: as if the rules named for OTHER NICs weren't there. A VM given the old
        IP of another, whose isolation was left behind (state lost, not yet released),
        is cut off by that rule — the other VM's leftover, not this VM's claim.

        untampered: see _world. world: another world than the fake's now (_lifted_alone)."""
        world = world if world is not None else self._world(untampered)
        if own:
            others = self._other_marks(vm)
            world = {**world, "nsgs": {k: {**g, "rules": {
                n: r for n, r in g["rules"].items()
                if not (self._owned_by(n, others) and self._scoped(r)) and not self._not_its_legacy(vm, k, n)}}
                for k, g in world["nsgs"].items()}}
        import ipaddress
        quarantined = {n["id"].rsplit("/", 1)[-1] for n in self._nics(vm)
                       if n["nsg"] and actions._is_quarantine_nsg(n["nsg"])}
        nets = {"ever": getattr(self, "forensic_ever", []), "now": getattr(self, "forensic_now", [])}.get(forensic, [])

        def investigation(f) -> bool:
            return (f[0] in quarantined and f[2] == "in" and f[4] in (22, 3389)
                    and any(ipaddress.ip_address(f[3]) in n for n in nets))
        return frozenset(f for f in open_flows(world, vm) if not investigation(f))

    def _other_marks(self, vm: str) -> set:
        mine = {m for n in self.fake.vms[key(vm)]["nics"] for m in _nic_marks(n)}
        return ({m for n in self.fake.nics.values() for m in _nic_marks(n["id"])}
                | {m for nics in self.deleted.values() for n in nics for m in _nic_marks(n)}) - mine

    def _scoped(self, r: dict) -> bool:
        """A deny addressed to explicit IPs on the side of the NIC it protects — never `*`, `any` nor a prefix of
        every address —, or to an application security group someone put there in their place (ISO5,
        `_narrowed_at_its_source`) whose members, ip-configurations of the world, are all the NIC's the rule
        is named for (by its mark): a group of another NIC's cuts that NIC off (ISO5's review)."""
        side = "destination" if r["direction"].lower() == "inbound" else "source"
        values = [v for v in [r.get(f"{side}_address_prefix")] + list(r.get(f"{side}_address_prefixes") or []) if v]
        if values:
            return not {v.strip().lower() for v in values} & {"*", "any", "0.0.0.0/0", "::/0"}
        groups = {_group_id(g) for g in r.get(f"{side}_application_security_groups") or []}
        members = [c for c in self.fake.nics.values()
                   if any(groups & {_group_id(g) for g in asgs_of(c, ip)} for ip in c["ips"])]
        return bool(groups) and all(any(m in r["name"] for m in _nic_marks(c["id"])) for c in members)

    @staticmethod
    def _owned_by(rule_name: str, marks: set) -> bool:
        return rule_name.startswith("glorfindel-") and any(h in rule_name for h in marks)

    def _flows(self) -> dict:
        return {vm: self._open(vm) for vm in self.live}

    def _designed(self, vm: str) -> frozenset:
        return open_flows(self.design, vm)

    def _state(self, vm: str):
        return _load_isolation_state(vm)

    def _nics(self, vm: str) -> list[dict]:
        return [self.fake.nics[key(n)] for n in self.fake.vms[key(vm)]["nics"]]

    def _nics_as_designed(self, vm: str) -> bool:
        return all(key(n["nsg"]) == key(n["design_nsg"]) or self._untraceable(vm, n) for n in self._nics(vm))

    def _untraceable(self, vm: str, nic: dict) -> bool:
        """A NIC someone left bare, whose original nothing records any more — the TEST
        lost the tags of the quarantine NSG after Glorfindel recorded it, and the VM's state
        too (or a fault it injected cut the operation off before the state was written):
        Glorfindel can't even tell it was in quarantine. Its release may say
        `released`; the operator puts the NSG back (_recover_everything). Judged from the
        test's journal, not from the records as the code left them (see __init__)."""
        if key(nic["id"]) not in self.detached or nic["nsg"] is not None:
            return False
        return self._record_lost(vm, nic)

    def _record_lost(self, vm: str, nic: dict) -> bool:
        """What _untraceable reads, the NIC bare or not: Glorfindel recorded the NIC's own
        NSG when it moved it into quarantine, and the TEST lost every record of it since
        (the quarantine's tags, and the VM's state or the state never had it) — by the
        test's journal, never by the records as the code left them."""
        self._check_authors()
        rec = self.recorded_at.get(key(nic["id"]))
        if rec is None:
            return False
        at, quarantine = rec
        if self.tags_lost_at.get(quarantine, -1) <= at:
            return False                      # the test didn't lose the tag: it traces it
        if self.retagged_at.get(key(nic["id"]), -1) > self.tags_lost_at.get(quarantine, -1):
            return False                      # Glorfindel wrote it again since: it traces it
        if self.state_lost_at.get(key(vm), -1) > at:
            return True
        if self.state_had.get(key(nic["id"])) == at:
            return False                      # a state held it: Glorfindel dropped it, a bug
        # The state never had it either: the operation that swapped the NIC was cut off (a
        # fault the test injected) before writing it. A record of "none" says nothing.
        st = self._state(vm) or {}
        return not any(key(p.get("nic_id")) == key(nic["id"]) and p.get("original_nsg_id")
                       for p in st.get("placements") or [])

    def _back_to_design(self, vm: str, own: bool = False, groups: bool = False) -> bool:
        """Every flow as designed — the attacker's excepted while a block of it stands
        (a block legitimately closes them, and outlives a release; `groups`: a release's checks,
        one that holds the NIC by its group stands too, N1220b — never the reset's, which takes
        the blocks off too and must leave none behind). Read without what
        someone turned into an allow (_world): theirs, not Glorfindel's to have undone.
        One of ours left behind is still seen by its name (_named_leftovers)."""
        live, design = self._open(vm, own, untampered=True), self._designed(vm)
        if key(vm) in self.probation_lifts:        # LEV4 (§7): the probation's closure, and only it
            design = frozenset(f for f in design if f in live or not _probation_port(f))
        bare = {n["id"].rsplit("/", 1)[-1] for n in self._nics(vm) if self._untraceable(vm, n)}
        if bare:                                   # nothing records what they carried
            live = frozenset(f for f in live if f[0] not in bare)
            design = frozenset(f for f in design if f[0] not in bare)
        if actions._load_block_entries(vm) or self._block_rules_for(vm, groups=groups):     # N1220b
            return ({f for f in live if f[3] != ATTACKER} == {f for f in design if f[3] != ATTACKER}
                    and live <= design)
        return live == design

    def _named_leftovers(self, nic_ids: list[str], prefix: str = "glorfindel-iso",
                         skip: frozenset = frozenset()) -> list[str]:
        """Rules of `prefix` named for one of these NICs, on any NSG — applying to their
        addresses or not (a changed IP, a deleted VM). `skip`: (NSG key, NIC mark) pairs
        not counted."""
        marks = {m for n in nic_ids for m in _nic_marks(n)}
        return [f'{n["id"].rsplit("/", 1)[-1]}/{r["name"]}' for k, n in self.fake.nsgs.items()
                for r in n["rules"].values()
                if r["name"].lower().startswith(prefix) and any(
                    m in r["name"].lower() and (k, m) not in skip for m in marks)]

    def _nic_of_tag(self, tag: str) -> str | None:
        """The NIC (key) a `glorfindel-orig-<hash>` tag names — live or deleted: 128 bits of SHA-256
        of its id (SEC-H), or the 48 bits of SHA-1 an earlier version wrote."""
        import hashlib
        nics = list(self.fake.nics) + [key(n) for nics in self.deleted.values() for n in nics]
        return next((n for n in nics if tag in (
            "glorfindel-orig-" + hashlib.sha256(n.rstrip("/").lower().encode()).hexdigest()[:32],
            "glorfindel-orig-" + hashlib.sha1(n.rstrip("/").lower().encode()).hexdigest()[:12])), None)

    def _untied(self, vm: str) -> frozenset:
        """NICs of the VM left bare whose own NSG nothing ties to them any more, by the
        test's journal (A0): untraceable, and the test lost the VM's state after the last
        time it saw a state hold the NIC in quarantine while it was bare — that state
        knew someone took our NSG off; lost by the code itself, it earns nothing (I8F). A state that
        recorded "no NSG" for a NIC that went in bare knew nothing of the kind (_went_in_bare, INV8)."""
        self._check_authors()
        lost = self.state_lost_at.get(key(vm), -1)
        return frozenset(key(n["id"]) for n in self._nics(vm)
                         if lost > self.quarantine_held.get(key(n["id"]), -1) and self._untraceable(vm, n))

    def _held_unknown(self, vm: str) -> list[str]:
        """NICs of the VM left bare, off their design, that the test saw a state hold in
        quarantine with no original since it last lost that state: Glorfindel knows it
        doesn't know what they carried — "released" there is a guess, whatever the test
        lost before (_untraceable exempts them: it can't tell the state was written after
        the loss). Only ever stricter: a code that drops a known original earns nothing,
        one that writes a wrong one is judged as before (I3F, #287)."""
        self._check_authors()
        lost = self.state_lost_at.get(key(vm), -1)
        return [n["id"].rsplit("/", 1)[-1] for n in self._nics(vm)
                if n["nsg"] is None and n["design_nsg"] and key(n["design_nsg"]) in self.fake.nsgs
                and key(n["id"]) in self.unknown_held and self.unknown_held[key(n["id"])] >= lost]

    def _loose(self, vm: str, kind: str = "block") -> frozenset:
        """(NSG, NIC mark) out of the reach of a release (`kind` « iso ») or an unblock (« block », I7) (E7,
        RSM2a): our rules named for the VM's NICs on an NSG the customer took off its subnet, that governs
        nothing now, and that nothing the lift reads to find them records any more — no trace of the VM names
        that NSG now, and each such rule was written before the test lost the VM's state
        (`state_lost_journal`, by the fake's journal), or by an operation of the test's in which a fault it
        injected played (`faulted`: the journal's span of that operation — a rule named for the VM's NIC,
        written there, is that VM's). Nothing ties them to the VM any more, as an untied NIC's own NSG (I8F);
        a trace that names the NSG keeps them the lift's to take off (measured with a state, 22/11; the
        review of RSM2a).

        Which trace is the release's own (RSM3's night, 25/11, run 45570501748, seed 290857850, red on
        macOS): the release goes to the NSGs its isolation state records, to those that govern a NIC of the
        VM, and, for a NIC left with no NSG at all, to every NSG of the subscription (`_away_split`, D80) —
        never to an NSG because a block entry names it: it reads an entry for the names of its rules
        (`recorded_names`), not for where to look; the entry names that NSG for the unblock. The oracle
        counted the entry for both: Db--01 isolated by rules on nsg-subnet, blocked there, the NSG taken off
        its subnet, the state lost — the isolation rule of db-nic-1 (its own NSG on it) read in the
        release's reach because the block entry named nsg-subnet, and a true « released » failed I3. The
        release reads its state alone now (`kind` « iso »); the unblock (I7) keeps both traces, as before.
        Still required of the release: every such rule its state records, every rule on an NSG that still
        governs a NIC, every rule written after the state was lost outside a faulted operation — and every
        rule named for a NIC left bare, wherever it lies: the release sweeps the subscription for it (that
        night, db-nic-0's rules on nsg-subnet went that way).

        Out of reach is out of the VM's reach (the 0.6.8 release gate, 25/11, run 45684580730, 2 000
        sequences, REL068): the lift reads the NSGs that govern one of the VM's NICs, never one because it
        governs another VM. The oracle asked an NSG taken off a subnet to govern nothing at all: web blocked
        on its subnet's replacement NSG, the block cut by a crash before its entry, a new VM given that NSG
        on its own NIC, then the NSG taken off web's subnet — web's two rules lay on an NSG of api's, that
        no trace and no NIC of web names, and I7 judged them left by the unblock. An NSG off a subnet is
        loose for the VM when it governs none of its NICs now. A NIC of the VM with no NSG at all keeps the
        stricter judgement — an NSG loose only when it governs nothing anywhere —: the unblock may look for
        its rules on every NSG (`_unplaced_blocks`), the release does (`swept`).

        The release judged on its own rules (INV16, #2101: the deep run of main, 19/12, run 50469785357, macOS,
        seed 383861705): an NSG is loose for a NIC's mark when every rule of ours named for it there was written
        out of the lift's trace — for the release, every isolation rule (`glorfindel-iso`), the only ones it
        lifts and I3 judges (`_named_leftovers`). The block's rules of the same NIC there counted too: Db--01
        isolated by rules (db-nic-1's pair on nsg-data), its state lost, then blocked — the block's pair written
        on nsg-data after the loss, by the block, its entry placing db-nic-1 there —, then nsg-data taken off its
        subnet. The isolation pair, written before the loss and named by no trace of the release, was read in its
        reach because the block wrote beside it later: the block entry read as the release's trace by another
        way (RSM3's night above, M7571), and a true « released » failed I3. The unblock (I7) keeps every rule of
        ours, as before: a stricter judgement no unblock was found to fail."""
        from .fake_azure import nsg_id
        attached = {key(x) for x in [*(s["nsg"] for s in self.fake.subnets.values()),
                                     *(n["nsg"] for n in self.fake.nics.values())] if x}
        live_nics = [self.fake.nics[key(n)] for n in self.fake.vms[key(vm)]["nics"] if key(n) in self.fake.nics]
        governs_it = {key(x) for c in live_nics for x in (c["nsg"], self.fake.subnets[key(c["subnet"])]["nsg"]) if x}
        loose = set(getattr(self, "subnet_nsgs_off", {})) - governs_it
        assert kind in ("iso", "block"), kind
        entries = actions._load_block_entries(vm) if kind == "block" else []
        # A NIC left with no NSG at all: the release looks for its rules on every NSG (`_away_split`).
        swept = {key(n) for n in self.fake.vms[key(vm)]["nics"]
                 if key(n) in self.fake.nics and self.fake.nics[key(n)]["nsg"] is None} if kind == "iso" else set()
        records = [*((self._state(vm) or {}).get("placements") or []),
                   *(p for e in entries for p in e.get("placements") or [])]
        traced = {key(nsg_id(p["nsg_rg"], p["nsg_name"])) for p in records if p.get("nsg_rg") and p.get("nsg_name")}
        traced |= {key(nsg_id(*e["nsg"].split("/", 1))) for e in entries if "/" in (e.get("nsg") or "")}
        loose -= traced
        if not loose:
            return frozenset()
        lost_at = getattr(self, "state_lost_journal", {}).get(key(vm), -1)
        spans = getattr(self, "faulted", [])
        written: dict = {}
        for i, e in enumerate(self.fake.journal):
            if e.get("op") == "rule.write" and e["nsg"] in loose:
                written[(e["nsg"], e["rule"].lower())] = i

        def untraced(at: int) -> bool:
            return at < lost_at or any(a <= at < b for a, b in spans)
        mine = "glorfindel-iso" if kind == "iso" else "glorfindel-"     # the lift's own rules (INV16)
        out = set()
        for g in loose:
            for n in self.fake.vms[key(vm)]["nics"]:
                if key(n) in swept:
                    continue
                if g in attached and key(n) in self.fake.nics and self.fake.nics[key(n)]["nsg"] is None:
                    continue                        # a bare NIC's: loose only if it governs nothing (REL068)
                for mk in _nic_marks(n):
                    ours = [r for r in self.fake.nsgs.get(g, {}).get("rules", {})
                            if r.startswith(mine) and mk in r]
                    if ours and all((g, r) in written and untraced(written[(g, r)]) for r in ours):
                        out.add((g, mk))
        return frozenset(out)

    def _released(self, vm: str, own: bool = False, groups: bool = False) -> bool:
        # Glorfindel's own rules named for an untied NIC, on its own NSG off it, are out of
        # the release's reach — as I8 judges them (_isolation_recorded).
        untied = self._untied(vm)
        skip = frozenset((key(n["design_nsg"]), m) for n in self._nics(vm)
                         if key(n["id"]) in untied and n["design_nsg"] for m in _nic_marks(n["id"]))
        skip |= self._loose(vm, "iso")         # the release's own trace: its state, never a block entry
        left = self._named_leftovers(self.fake.vms[key(vm)]["nics"], skip=skip)
        return (self._back_to_design(vm, own, groups) and self._nics_as_designed(vm) and self._state(vm) is None
                and not left and not self._held_unknown(vm))

    def _footprint(self, vm: str, untied: frozenset = frozenset()) -> set:
        """What of Glorfindel's isolation applies to the VM: a NIC in quarantine, a
        glorfindel-iso deny that covers one of a NIC's addresses. `untied`: NICs whose own
        NSG is off them and tied to them by nothing any more — its rules don't count."""
        fp = set()
        others = self._other_marks(vm)
        for nic in self._nics(vm):
            if nic["nsg"] and actions._is_quarantine_nsg(nic["nsg"]):
                fp.add(("quarantine", key(nic["id"])))
            sub = self.fake.subnets[key(nic["subnet"])]["nsg"]
            design = None if key(nic["id"]) in untied else nic["design_nsg"]
            for g in {key(nic["nsg"]), key(design), key(sub)} - {""}:
                for r in self.fake.nsgs.get(g, {}).get("rules", {}).values():
                    if (not r["name"].lower().startswith("glorfindel-iso") or r["access"].lower() != "deny"
                            or self._owned_by(r["name"].lower(), others) or self._not_its_legacy(vm, g, r["name"])):
                        continue
                    side = "destination" if r["direction"].lower() == "inbound" else "source"
                    values = [r.get(f"{side}_address_prefix")] + list(r.get(f"{side}_address_prefixes") or [])
                    if any(v in ("*", *nic["ips"]) for v in values if v):
                        fp.add(("rule", g, r["name"].lower()))
        return fp

    def _run(self, fault, fn, label=""):
        self.chaos.arm(fault)
        began = len(self.fake.journal)
        try:
            out, err = fn(), None
        except Crash as exc:
            out, err = None, exc
        except Exception as exc:
            out, err = None, exc
        finally:
            fired = fault is not None and (self.chaos.plan is None or self.chaos.fired)
            if fired:                           # the test's journal: this operation's writes (`_loose`)
                self.faulted = [*getattr(self, "faulted", []), (began, len(self.fake.journal))]
            self.chaos.plan = None
            self.fault_played = fired           # the last operation's fault played, not only drawn (I3W)
        if label:
            what = type(err).__name__ if err else (out or {}).get("status", (out or {}).get("verified", "ok"))
            _note(f"{label}: {what}" + (f" after {fault[1]}" if fired else ""))
        return out, err

    def _undeclared(self, vm: str, claim: dict) -> frozenset:
        """Open flows the claim doesn't admit: an isolation by rules can't deny Azure's DNS
        and IMDS to one VM (measured) — it must say so (`platform_open`), never hide it."""
        declared = set(claim.get("platform_open") or [])
        return frozenset(f for f in self._open(vm, forensic="now")
                         if not (f[0] in declared and f[3] in (AZURE_DNS, AZURE_IMDS)))

    def _draw(self, data, deleted_too: bool = False):
        vm = data.draw(st.sampled_from(self.vms if deleted_too else self.live), label="vm")
        # The canonical id, or the lowercase id Log Analytics reports (_ResourceId).
        rid = data.draw(st.sampled_from([vm, vm.lower()]), label="rid")
        return vm, rid, data.draw(_FAULTS, label="fault")

    def _in_quarantine(self, vm: str) -> bool:
        """A NIC of the VM carries Glorfindel's quarantine NSG: it is meant to be cut
        off. That NSG is shared by every isolation of the region — putting its rules
        back for one VM re-seals the others, as it should."""
        return any(n["nsg"] and actions._is_quarantine_nsg(n["nsg"]) for n in self._nics(vm))

    def _attacker_never_cut(self, vm: str, before: frozenset, after: frozenset, what: str,
                            reopenable: frozenset = frozenset()):
        """Lifting a perimeter opens the attacker's flows of the VMs behind it; it never
        cuts one off (I4B) — but a VM in quarantine, re-sealed as in _only_sealed. And it
        opens them only where a perimeter was lifted: a perimeter rule of ours (the IP's
        name alone) taken off an NSG that governs one of the VM's NICs — the test's
        journal of API writes —, and there only the flows those rules alone closed
        (_lifted_alone, I4C); elsewhere only what another NIC's leftover rule closed
        (`reopenable`, as in _only_sealed)."""
        lost = {f for f in before if f[3] == ATTACKER} - after
        assert not lost or self._in_quarantine(vm), f"{what} cut off {vm} ({sorted(lost)[:3]})"
        if self._perimeter_lifted_for(vm):
            # I4C: only what the lifted perimeter alone closed — before, any opening was
            # exempt, the wrong delete of the VM's own block in the same operation too.
            reopenable = reopenable | self._lifted_alone(vm)
        opened = {f for f in after if f[3] == ATTACKER} - before - reopenable
        assert not opened, f"{what} opened flows of {vm} ({sorted(opened)[:3]})"

    def _perimeter_lifted_for(self, vm: str) -> bool:
        """Since the operation began (_before): a rule under the attacker's perimeter name
        (`glorfindel-block-<ip>`, `-out`) deleted from an NSG that governs a NIC of `vm`."""
        plain = "glorfindel-block-" + ATTACKER.replace(".", "-")
        chain = {key(g) for n in self._nics(vm) for g in (n["nsg"], self.fake.subnets[key(n["subnet"])]["nsg"]) if g}
        return any(e["op"] == "rule.delete" and e["nsg"] in chain and (e["rule"] in (plain, f"{plain}-out")
                   or _perimeter_list(e["rule"])) for e in self.fake.journal[self.journal_at:])

    def _lifted_alone(self, vm: str) -> frozenset:
        """I4C: the attacker's flows of `vm` that only the perimeter rules lifted since
        _before closed — open in the world as it was before the operation (the test's
        copy, `world_before`) once those rules are taken out of it — as it is, or seen as
        the VM's own (as `reopenable`: the scoped rules named for other NICs, their
        leftovers the same operation may take back, out of it — seed 25 at 400) —, closed
        with them. A
        block of the VM's own, or another rule that closed them too, keeps them closed
        there: its wrong delete in the same operation is no longer exempt. The rules
        lifted: the fake's journal (a delete is journalled only if the rule existed)."""
        plain = "glorfindel-block-" + ATTACKER.replace(".", "-")
        lifted = {(e["nsg"], e["rule"]) for e in self.fake.journal[self.journal_at:]
                  if e["op"] == "rule.delete" and (e["rule"] in (plain, f"{plain}-out") or _perimeter_list(e["rule"]))}
        w = self.world_before
        if not lifted or key(vm) not in w["vms"]:
            return frozenset()
        without = {**w, "nsgs": {k: {**g, "rules": {n: r for n, r in g["rules"].items() if (k, n) not in lifted}}
                                 for k, g in w["nsgs"].items()}}
        alone = self._open(vm, world=without) | self._open(vm, own=True, world=without)
        return frozenset(f for f in alone - self._open(vm, world=w) if f[3] == ATTACKER)

    def _cut_by_the_perimeter_alone(self, vm: str, before: frozenset, after: frozenset, what: str):
        """I4 (I4P, #466): a perimeter block closes the attacker's flows on its subnet, and only
        those — of another VM, it cuts only what the perimeter rules it wrote close: the world as
        the operation found it (`world_before`), those rules added to it as the fake has them now
        (its journal of API writes, the IP's name alone). Before, every attacker flow of another
        VM was out of the comparison (`perimeter=True`): a promotion that took off a VM rule
        someone turned into an allow, which let the attacker reach a VM off the perimeter (a
        NIC's NSG shared with another subnet), cut that VM off unseen. Only ever stricter: what
        was compared before still is (_only_sealed). A VM in quarantine: re-sealed, as there."""
        lost = {f for f in before if f[3] == ATTACKER} - after
        if not lost or self._in_quarantine(vm):
            return
        closed = self._closed_by_the_perimeter_alone(vm, before)
        assert lost <= closed, f"{what} cut off {vm} ({sorted(lost - closed)[:3]})"

    def _closed_by_the_perimeter_alone(self, vm: str, before: frozenset, on: set | None = None) -> frozenset:
        """Of the VM's flows `before`, those the perimeter rules the operation wrote close on their
        own: the world as the operation found it (`world_before`), those rules added to it as the
        fake has them now (its journal of API writes since `_before`, the IP's name alone). I4's
        bound (I4P) and I5's for a VM in human_only (I5S). `on`: only the writes on those NSGs —
        for I5, the writers' perimeter NSGs read before the pass (I5S's review: the IP's pair
        written on an NSG no writer holds closes nothing it shares); I4 counts every NSG."""
        plain = "glorfindel-block-" + ATTACKER.replace(".", "-")
        w = self.world_before
        nsgs = {k: {**g, "rules": dict(g["rules"])} for k, g in w["nsgs"].items()}
        for e in self.fake.journal[self.journal_at:]:
            if on is not None and e.get("nsg") not in on:
                continue
            if e["op"] == "rule.write" and e["rule"] in (plain, f"{plain}-out") and e["nsg"] in nsgs:
                if (r := self.fake.nsgs.get(e["nsg"], {}).get("rules", {}).get(e["rule"])) is not None:
                    nsgs[e["nsg"]]["rules"][e["rule"]] = r
            elif e["op"] == "rule.write" and _perimeter_list(e["rule"]) and e["nsg"] in nsgs:   # BLK2b3: the list
                if (r := self.fake.nsgs.get(e["nsg"], {}).get("rules", {}).get(e["rule"])) is not None:
                    nsgs[e["nsg"]]["rules"][e["rule"]] = r
        return before - self._open(vm, world={**w, "nsgs": nsgs})

    def _only_sealed(self, vm: str, before: frozenset, after: frozenset, what: str,
                     reopenable: frozenset = frozenset()):
        """Nothing opened — but what only another NIC's leftover rule closed (an IP that
        moved from one VM to another): re-isolating that NIC rewrites its rule for its
        own new address and gives the flows back."""
        assert after - before <= reopenable, f"{what} opened flows of {vm}"
        assert after <= before | reopenable and (before <= after or self._in_quarantine(vm)), (
            f"{what} cut off {vm}")

    def _others_unchanged(self, vm: str, flows_before: dict, states_before: dict, perimeter: bool | str = False):
        """I4. `perimeter`: True for a perimeter block (it closes the attacker's flows on
        its subnet, by design); "lift" for an unblock or a reset, which may lift one — the
        attacker's flows of another VM may open then, never be cut (I4B: they were taken
        out of the comparison, and a turned allow the unblock took off, the VM given the
        old address lost the flows it gave it, unseen)."""
        flows = self._flows()
        for other in self.live:
            if other == vm:
                continue
            before, after = flows_before[other], flows[other]
            if perimeter:
                # A perimeter block closes the attacker's flows on its subnet, by design.
                before = frozenset(f for f in before if f[3] != ATTACKER)
                after = frozenset(f for f in after if f[3] != ATTACKER)
                if perimeter == "lift":
                    self._attacker_never_cut(other, flows_before[other], flows[other], f"I4: an operation on {vm}",
                                             flows_before[("own", other)] - flows_before[other])
                else:
                    self._cut_by_the_perimeter_alone(other, flows_before[other], flows[other],
                                                     f"I4: a perimeter block on {vm}")
            self._only_sealed(other, before, after, f"I4: an operation on {vm}",
                              flows_before[("own", other)] - before)
            assert self._state(other) == states_before[other], (
                f"I4: an operation on {vm} changed the state of {other}")
        self._old_isolations_kept({vm}, f"I4: an operation on {vm}")

    def _old_isolations_kept(self, acting: set, what: str):
        """I4, by the test's journal (A0): an older version's isolation is its VM's, and
        an operation on another VM never deletes it — even with that VM's NIC away in
        quarantine, where no flow tells (I4S, #239). A VM that no longer exists has none
        to keep; nor, for Glorfindel to know, a VM whose NIC is away from that NSG with
        every record of where it belongs lost by the TEST (_record_lost): nothing on Azure
        or in a state ties the NIC to it any more. The deletes since _before, from the
        fake's journal; the owner, from the test's own record of what the older version
        left (`legacy`)."""
        mine = {key(v) for v in acting}
        for e in self.fake.journal[self.journal_at:]:
            owner = self.legacy.get((e.get("nsg"), e.get("rule"))) if e["op"] == "rule.delete" else None
            if owner and owner not in self.deleted and any(
                    key(n["design_nsg"]) == e["nsg"] and key(n["nsg"]) != e["nsg"] and self._record_lost(owner, n)
                    for n in self._nics(owner)):
                continue
            assert not owner or owner in self.deleted or key(owner) in mine, (
                f"{what} deleted {e['rule']} of {owner.rsplit('/', 1)[-1]}, an older version's isolation, "
                f"from {e['nsg'].rsplit('/', 1)[-1]}")

    def _before(self):
        self.journal_at = len(self.fake.journal)
        # What a third party the test sets acting takes off during the operation (I3W's review): only a
        # regression's hook fills it — the machine draws no third party in the middle of an operation.
        self.world_deleted: set[str] = set()
        # The world as the operation finds it, for what a lifted perimeter alone closed
        # (_lifted_alone, I4C): the operations replace a rule or a NIC's NSG, never edit
        # one in place — a copy of each map is enough.
        f = self.fake
        self.world_before = {"nsgs": {k: {**g, "rules": dict(g["rules"])} for k, g in f.nsgs.items()},
                             "nics": {k: dict(n) for k, n in f.nics.items()},
                             "subnets": {k: dict(s) for k, s in f.subnets.items()},
                             "vms": {k: dict(v) for k, v in f.vms.items()}}
        flows = self._flows()
        flows.update({("own", v): self._open(v, own=True) for v in self.live})
        return flows, {v: self._state(v) for v in self.live}

    def _quarantined_nics(self) -> dict:
        return {k: n["nsg"] for k, n in self.fake.nics.items()
                if n["nsg"] and actions._is_quarantine_nsg(n["nsg"])}

    def _config_honoured(self, before: dict, what: str):
        """I10, for the NICs this operation put in quarantine."""
        for k, nsg in self._quarantined_nics().items():
            if key(before.get(k)) == key(nsg):
                continue
            c = self.config
            assert c["readable"], f"I10: {what} put {k} in quarantine with an unreadable configuration"
            assert c["quarantine"], f"I10: {what} put {k} in quarantine, the configuration turns it off"
            vm = next(v for v, nics in ((v, self.fake.vms[key(v)]["nics"]) for v in self.live)
                      if k in {key(n) for n in nics})
            want = c["rg"] or vm.split("/")[4]
            got = nsg.split("/")[4]
            assert got.lower() == want.lower(), f"I10: {what} used a quarantine NSG in {got}, not {want}"

    def _isolation_recorded(self, vm: str, what: str, released: bool = False):
        """I8: an isolation or release that returned has recorded what it left on Azure.
        After a release: a NIC left bare whose original nothing records (_untraceable)
        doesn't carry the rules of its own NSG, off it — as for I3 (_back_to_design) and
        the blocks (_block_rules_for) — only if the TEST lost the VM's state after the
        last time it saw a state hold that NIC in quarantine while the NIC was bare (its
        journal, A0): such a state knew someone took our NSG off. One that still held it
        when the release began, or that the code dropped itself, earns nothing —
        Glorfindel knew, and must say what it can't undo (I8F). A NIC isolated bare
        after the loss, nothing recording it was ever ours, earns it."""
        if self._footprint(vm, self._untied(vm) if released else frozenset()):
            assert self._state(vm) is not None, f"I8: {what} left an isolation of {vm} on Azure without state"

    def _block_recorded(self, vm: str, what: str):
        if [r for r in self._block_rules_for(vm, own=True) if not self._perimeter_rule(r)]:
            assert actions._load_block_entries(vm), f"I8: {what} left a block on {vm} without state"

    # ── operations ──────────────────────────────────────────────────────────────

    @rule(data=st.data())
    def isolate(self, data):
        vm, rid, fault = self._draw(data)
        self._isolate(vm, rid, fault)

    def _isolate(self, vm, rid, fault):
        (flows, states), nics = self._before(), self._quarantined_nics()
        azure_before = self.fake.snapshot() if not self.config["readable"] else None
        writes = len(self.fake.journal)
        footprint_before = self._footprint(vm) if key(vm) in self.fake.vms else None     # ISO1, below
        open_before = sessions.opened(self.fake, self.live)                              # ISO6, below
        out, err = self._run(fault, lambda: self.connector.isolate_vm(rid), "isolate")
        sessions.none_closed_elsewhere(open_before, sessions.opened(self.fake, self.live), vm, "isolate_vm")
        sessions.isolation_said(self.fake, vm, out, getattr(self, "forensic_ever", []))
        if ((out or {}).get("status") == "isolated" or len(self.fake.journal) > writes
                or self.chaos.saved_state_of(actions._ISOLATION_STATE_DIR, vm)):
            # A new isolation, the operator's call — even cut off midway, once it has
            # written to Azure: the release it supersedes is no longer under way (I9).
            # Or once it wrote the VM's state (I9A): its NICs already in quarantine, nothing
            # to write to Azure, an isolation records itself whole, then cuts the sessions —
            # cut off there (a crash in the drain, or right after the write), it was the
            # operator's isolation all the same. The product writes a state only once the
            # isolation is whole, or a partial one, which holds the reassertion itself (`partial`)
            # — even with nothing written to Azure (NICs already in quarantine counted). One cut
            # off before writing anything leaves the release under way
            # (`test_a_cut_off_isolation_supersedes_the_release_once_it_wrote_its_state`).
            self.releasing.discard(vm)
        if (out or {}).get("status") == "isolated":
            getattr(self, "acked_iso", set()).discard(vm)       # isolated again: a new episode (E5)
        if azure_before is not None:
            # S1: the configuration can't be read — refused before any write.
            assert self.fake.snapshot() == azure_before, (
                f"I10: isolate_vm wrote to Azure for {vm} with an unreadable configuration")
        if out and out.get("status") == "isolated" and not out.get("bypass"):
            assert not self._undeclared(vm, out), f"I3: isolate_vm said isolated, {vm} still reachable"
            # ...and its verification agrees: a false alarm would have the reassertion
            # put back an isolation that holds.
            check, _ = self._run(None, lambda: self.connector.verify_isolation(rid))
            assert check and check.get("verified") is True, f"I3: fresh isolation of {vm} not verified: {check}"
            assert not self._undeclared(vm, check), f"I3: verify_isolation hides open flows of {vm}"
        if out and self.fake.vms[key(vm)]["os"] == "Windows":
            assert (out.get("drain") or {}).get("status") != "drained", (
                f"I3: sessions said cut on the Windows VM {vm}")
        if vm in flows:
            # I5 (I4D): an isolation never opens the VM it isolates — bypassed or not, faulted
            # or not — but what only another NIC's leftover rule closed, as the reassertion.
            # Before, a bypassed isolation was not looked at: a rewrite under the NIC's second
            # name that moved its deny down past an allow opened the VM, unseen (seed 1618).
            assert self._open(vm) - flows[vm] <= flows[("own", vm)] - flows[vm], (
                f"I5: isolate_vm opened flows of {vm}")
        if err is None:
            self._isolation_recorded(vm, "isolate_vm")
        elif (footprint_before is not None and not self.fault_played and key(vm) in self.fake.vms
              and self._footprint(vm) - footprint_before):
            # ISO1 (#1194): refused on its own, no fault played, after writing an isolation of the
            # VM on Azure (the test's reading of the world, not the code's marks) — what it wrote is
            # recorded (`partial`): unrecorded, an NSG off its NIC or subnet since kept it for ever.
            assert self._state(vm) is not None, (
                f"I8: isolate_vm raised {type(err).__name__} after isolating part of {vm} on Azure, "
                "with no state")
        self._config_honoured(nics, "isolate_vm")
        self._others_unchanged(vm, flows, states)

    @rule(data=st.data())
    def release(self, data):
        vm, rid, fault = self._draw(data, deleted_too=True)
        self._release(vm, rid, fault)

    @staticmethod
    def _recorded_rules(state) -> set:
        return {n.lower() for p in (state or {}).get("placements") or []
                for n in (p.get("rule_in"), p.get("rule_out")) if n}

    @rule(data=st.data())
    def release_by_the_cli(self, data):
        """`glorfindel release <vm> --yes`, as the operator runs it — the console's approval too —,
        often after a `release_partial`, which tells them to run it again. It asks verify_release
        first: « verified », it cleared the state, « No active isolation found on NSG — state
        cleared » (I3V, #450). Judged as the release: exit 0 says released, exit 2 partial."""
        vm, rid, fault = self._draw(data)
        self.probation_lifts.add(key(vm))         # LEV4: into probation, its ports rule (§7)
        out, _ = self._release(vm, rid, fault, lambda: self._cli_release(rid))
        if fault is None and (out or {}).get("status") == "released" and "Isolation released" in self.cli_said:
            # ISO23b, the other side: a VM there (its own read finds it) lifted by a human goes into probation as
            # before — the machine configures no vault, so no restore is ever read absent (LEV3)
            assert probation.load(rid) is not None, f"LV2: {vm}, there, lifted by the CLI without probation"

    @rule(data=st.data())
    def deleted_released_by_the_cli(self, data):
        """ISO23b (Q33 B, 07/12): `glorfindel release <vm> --yes` on a VM deleted with its NICs — the card
        vm_gone's gesture. Its own read answers not found: lifted WITHOUT probation — none written, none
        changed, no ports rule of a probation written on Azure (the test's journal, A0). A fault drawn may
        hide the proof (a 429 on its read): then nothing is asserted of the probation, the release judged as
        any other (I3, `_gone_marked_said` through what the CLI lists)."""
        if len(self.live) > 2 and (not self.deleted or data.draw(st.booleans(), label="delete one now")):
            vm, rid, fault = self._draw(data)    # made common: isolated (or not), then deleted with its NICs
            if data.draw(st.booleans(), label="isolated first"):
                self._isolate(vm, rid, fault)
            self._delete_vm(vm)
        if not self.deleted:
            return
        vm = data.draw(st.sampled_from(sorted(self.deleted)), label="deleted vm")
        rid = data.draw(st.sampled_from([vm, vm.lower()]), label="rid")
        fault = data.draw(_FAULTS, label="fault")
        before, writes = probation.load(vm), len(self.fake.journal)
        out, _ = self._release(vm, rid, fault, lambda: self._cli_release(rid))
        if fault is None:
            made = [e["rule"] for e in self.fake.journal[writes:]
                    if e.get("op") == "rule.write" and e["rule"].startswith("glorfindel-probation-")]
            assert not made, f"ISO23b: the release of the deleted {vm} wrote a probation's rule: {made}"
            assert probation.load(vm) == before, (
                f"ISO23b: the release of the deleted {vm} opened or changed a probation: {probation.load(vm)}")
            _note("release of a deleted VM by the CLI: no probation (ISO23b)")

    def _cli_release(self, rid: str) -> dict:
        """The CLI's release, on the machine's connector: its exit code read as the release's
        status, the lines it lists as what failed — on a release, what it took off (« <rg/nsg/rule>
        taken off ») and what it left (« … left: … », ISO23b) — its output kept (`cli_said`)."""
        from click.testing import CliRunner
        from rich.console import Console

        from glorfindel import cli
        real = (actions.AzureConnector, cli._record_manual_action, cli.console)
        actions.AzureConnector = lambda **_k: self.connector
        cli._record_manual_action = lambda *a, **k: None          # runs/: not the machine's
        cli.console = Console(width=1000)                          # one item, one line
        try:
            res = CliRunner().invoke(cli.cli, ["release", rid, "--yes"])
        finally:
            actions.AzureConnector, cli._record_manual_action, cli.console = real
        self.cli_said = res.output
        listed = [line.strip()[2:] for line in res.output.splitlines() if line.strip().startswith("• ")]
        if res.exit_code == 0:
            return {"status": "released", "taken_off": [x[:-len(" taken off")] for x in listed if x.endswith(" taken off")],
                    "left": [x for x in listed if not x.endswith(" taken off")]}
        if res.exit_code == 2:
            return {"status": "release_partial", "failed": listed}
        raise res.exception if res.exception and not isinstance(res.exception, SystemExit) else RuntimeError(res.output)

    def _release(self, vm, rid, fault, call=None):
        self._check_authors()                      # which states held which NICs (I8F)
        flows, states = self._before()
        states_before_release = self._state(vm)
        under_way = vm in self.releasing
        self.releasing.add(vm)
        writes = len(self.fake.journal)
        out, err = self._run(fault, call or (lambda: self.connector.release_isolation(rid)), "release")
        if (out or {}).get("status") == "released" or (err is not None and len(self.fake.journal) == writes):
            # Released — or failed before writing anything to Azure (its intent marker
            # refused by a full disk): nothing was started, nothing to undo (I9).
            self.releasing.discard(vm)
        elif err is not None and not under_way and _only_the_probations_ports(self.fake.journal[writes:]):
            # N1228c (#2207): cut off while it prepared the probation — its ports rule written, no deny taken
            # off: the VM is still in its quarantine, the lift not started. A release already under way stays so.
            self.releasing.discard(vm)
        recorded = self._recorded_rules(states_before_release)
        if (isinstance(states_before_release, dict) and "placements" not in states_before_release
                and states_before_release.get("rule_names") and (out or {}).get("status") == "release_partial"):
            # I4E: a partial release of an older version's state leaves it one — written as a
            # new one, the next release no longer read it, its deny-all kept for ever (M1970).
            after = self._state(vm)
            assert after is not None and "placements" not in after, (
                f"I7: a partial release made {vm}'s older-version state a new one: {after}")
        if vm in self.deleted:
            if out and out.get("status") == "released":
                left = [r for r in self._named_leftovers(self.deleted[vm]) if r.split("/")[-1] in recorded]
                assert not left, f"I3: release of the deleted {vm} said released, rules left: {left}"
                if fault is None:
                    self._gone_marked_said(vm, out, writes)
        else:
            if out and out.get("status") == "released":
                self._operator_takes_off_the_other_nics_older(vm, out, states_before_release)     # N1228d
                assert self._released(vm, own=True, groups=True), (
                    f"I3: release said released, {vm} is not back to its design")
            if err is None:
                self._isolation_recorded(vm, "release_isolation", released=True)
        # A deleted VM: only the rules its state recorded, as I3 judges its release above
        # (no record of its NICs left, a rule named for one can't be told to be its own).
        self._kept_said(vm, out, fault, "release_isolation", *_LIFTS["release"], self.deleted.get(vm),
                        recorded if vm in self.deleted else None)
        self._others_unchanged(vm, flows, states)
        return out, err

    def _gone_marked_said(self, vm: str, out: dict, writes: int) -> None:
        """I3 (ISO22b, R-C07): a deleted VM's release that says `released` took off, or named under
        `left`, every rule still on a readable NSG named for one of its NICs by the convention — its
        name, the NIC's, the 128-bit mark (`_nic_hash`), `-b` or not, `-out` or not —, whatever its
        state recorded (lost, it knew none). What it says it took off is gone; what it took off by
        such a mark is a NIC of its own (never a homonym's: another group, `web-2`). The test's
        convention and journal (A0), never the code's records."""
        import re

        def where(n: dict, r: dict) -> str:
            return f'{n["id"].split("/")[4]}/{n["id"].rsplit("/", 1)[-1]}/{r["name"]}'.lower()
        name = vm.rsplit("/", 1)[-1].lower()
        mine = {_nic_hash(n) for n in self.deleted[vm]}
        names = {f"glorfindel-iso-{name}-{n.rsplit('/', 1)[-1].lower()}{b}-{_nic_hash(n)}{o}"
                 for n in self.deleted[vm] for b in ("", "-b") for o in ("", "-out")}
        here = {where(n, r) for k, n in self.fake.nsgs.items() if k not in self.fake.unreadable
                for r in n["rules"].values() if r["name"].lower() in names}
        if out.get("taken_off"):
            _note("release of a deleted VM: rules no record named, taken off by their mark (ISO22b)")
        said = " ".join(out.get("left") or []).lower()
        missed = sorted(w for w in here if f"{w} left" not in said)
        assert not missed, f"I3: the deleted {vm}'s release said released, its rules neither taken off nor said: {missed}"
        now = {where(n, r) for n in self.fake.nsgs.values() for r in n["rules"].values()}
        gone = [w for w in out.get("taken_off") or [] if w.lower() in now]
        assert not gone, f"I3: the deleted {vm}'s release said taken off, still on Azure: {gone}"
        foreign = [e["rule"] for e in self.fake.journal[writes:]
                   if e.get("op") == "rule.delete" and e["rule"].startswith("glorfindel-iso-")
                   and re.fullmatch(r"[0-9a-f]{32}", e["rule"].removesuffix("-out").rsplit("-", 1)[-1])
                   and e["rule"].removesuffix("-out").rsplit("-", 1)[-1] not in mine]
        assert not foreign, f"I3: the deleted {vm}'s release took off rules another NIC's mark proves: {foreign}"

    @rule(data=st.data())
    def interrupted_release(self, data):
        """A rare state made common: an isolation, then a release cut off midway (War
        Room timeout, container killed), then the reassertion — which must not undo it
        (I9)."""
        vm, rid, _ = self._draw(data)
        self._isolate(vm, rid, None)
        self._release(vm, rid, (data.draw(st.integers(1, 8), label="cut at"),
                                data.draw(st.sampled_from(["before-crash", "after-crash"]), label="how")))
        if data.draw(st.booleans(), label="then reassert"):
            self.reassert(data)

    @rule(data=st.data())
    def another_host_writes(self, data):
        """A rare state made common: another host (a pipeline, a second watch — our lock
        is per host) writes the NIC right after Glorfindel did, before it reads it back,
        and puts back what it carried: during an isolation, or during the release that
        follows one (A0, M14). Only here: elsewhere the oracles would take its write for
        Glorfindel's (I9: a quarantine back mid-release)."""
        vm, rid, _ = self._draw(data)
        foreign = ("nic.write", data.draw(st.sampled_from(["after-foreign", "always-foreign"]), label="how often"))
        if data.draw(st.booleans(), label="during the release"):
            self._isolate(vm, rid, None)
            self._release(vm, rid, foreign)
        else:
            self._isolate(vm, rid, foreign)

    @rule(data=st.data())
    def block_then_isolate(self, data):
        """The usual incident: the attacker's IP blocked, then the VM isolated — by
        quarantine, the NSG that holds the block is off the NIC until the release. Then
        someone may touch the quarantine NSG, and the VM is released."""
        vm, rid, fault = self._draw(data)
        self._block(vm, rid, fault, data.draw(st.sampled_from([22, None]), label="threat_port"))
        self._isolate(vm, rid, data.draw(_FAULTS, label="isolate fault"))
        if data.draw(st.booleans(), label="strip the quarantine NSG"):
            self._strip_quarantine_nsg(data)
            self._claims_after_a_change()
        if data.draw(st.booleans(), label="release"):
            self._release(vm, rid, None)

    @rule(data=st.data())
    def a_hold_moved_under_it(self, data):
        """A rare state made common (MUT4, #647): a VM held — blocked or isolated, unfaulted —,
        then the world moves under the hold in one of three ways, each of which the frozen
        sequences alone saw at the 0.5.8 release gate (500 sequences, 2 rounds: M19, M31, M38,
        FIXED-ONLY; the machine had caught them by chance, 1 to 2 rounds in 2, since L26 and A0).
        Drawn one by one, the steps met in a few sequences in a thousand:

        - `address`: the VM blocked, then the customer changes an address of one of its NICs —
          the block is judged against the NIC as it is now (L26, M19);
        - `moved`: the VM isolated by rules (the operator turns the quarantine off first, as
          config_changes may), the customer's outbound allow at 2000 on the NSG of one of our
          outbound denies (customer_adds_rule's own priority), then someone moves that deny down
          to 4000, behind it — each direction judged against its own deny (A0, M31). The block's
          case needs an allow out to the Internet, which no template of the machine draws: its
          frozen sequence holds it;
        - `gone`: the VM blocked, then isolated by quarantine (the operator turns it on first),
          then the block's rules taken off its NIC's own NSG by a `terraform apply` there, and the
          reassertion — a block gone behind the quarantine is said (A0, L1, M38).

        The claims are checked after each change (_claims_after_a_change), the reassertion's
        oracles after its pass: no oracle of this rule's own."""
        vm, rid, _ = self._draw(data)
        how = data.draw(st.sampled_from(["address", "moved", "gone"]), label="how it moves")
        marks = {m for n in self.fake.vms[key(vm)]["nics"] for m in _nic_marks(n)}

        def ours(prefix: str, out_only: bool = False) -> list:
            return sorted((k, n) for k, g in self.fake.nsgs.items() for n, r in g["rules"].items()
                          if n.startswith(prefix) and r["access"].lower() == "deny"
                          and (not out_only or n.endswith("-out"))
                          and n.removesuffix("-out").rsplit("-", 1)[-1] in marks)
        if how == "address":
            self._block(vm, rid, None, data.draw(st.sampled_from([22, None]), label="threat_port"))
            nic = data.draw(st.sampled_from(sorted(key(n) for n in self.fake.vms[key(vm)]["nics"])), label="nic")
            _note("a hold moved: an address changed under a block")
            self.customer_changes_ip(_Drawn(data, nic=nic))
            return
        if how == "moved":
            if self.config["quarantine"] or not self.config["readable"]:
                self.config = {**self.config, "quarantine": False, "readable": True}
                self._write_config()
            self._isolate(vm, rid, None)
            mine = [r for r in ours("glorfindel-iso-", out_only=True) if r[0] in self._customer_nsgs()]
            if not mine:
                return
            nsg, name = data.draw(st.sampled_from(mine), label="our outbound deny")
            if data.draw(st.booleans(), label="the customer's allow out first"):
                self._customer_adds_rule(_Drawn(data, nsg=nsg, template="allow-lateral-out", priority=2000))
            _note("a hold moved: our outbound deny moved down")
            self.tamper_with_our_rule(_Drawn(data, how="priority", rule=(nsg, name)))
            return
        if not (self.config["quarantine"] and self.config["readable"]):
            self.config = {**self.config, "quarantine": True, "readable": True}
            self._write_config()
        self._block(vm, rid, None, data.draw(st.sampled_from([22, None]), label="threat_port"))
        self._isolate(vm, rid, None)
        held = sorted({k for k, _ in ours("glorfindel-block-") if k in self._customer_nsgs()})
        if not held or not self._in_quarantine(vm):
            return
        _note("a hold moved: a block's rules taken off behind the quarantine")
        self.terraform_apply(_Drawn(data, nsg=st.sampled_from(held)))
        self.reassert(_Drawn(data, fault=None))

    @rule(data=st.data())
    def isolate_two(self, data):
        """Neighbours isolated one after the other (a tier NSG, a subnet): what one
        isolation leaves must not reach the other, now or when it comes back."""
        first, rid1, f1 = self._draw(data)
        self._isolate(first, rid1, f1)
        second, rid2, f2 = self._draw(data)
        self._isolate(second, rid2, f2)
        if data.draw(st.booleans(), label="release the first"):
            self._release(first, rid1, None)

    @rule(data=st.data())
    def interrupted_isolation(self, data):
        """Another: an isolation cut off midway, retried under a fault, then released —
        the state then knows only part of what is on Azure."""
        vm, rid, _ = self._draw(data)
        self._isolate(vm, rid, (data.draw(st.integers(1, 10), label="cut at"),
                                data.draw(st.sampled_from(["before-crash", "after-crash"]), label="how")))
        self._isolate(vm, rid, data.draw(_FAULTS, label="retry fault"))
        self._release(vm, rid, None)

    def _attacker_flows(self, vm: str, port: int | None, world: dict | None = None) -> frozenset:
        """What a block must close: the attacker's way in on the threat port (any port
        when unknown), TCP and UDP, and the VM's way out to it on every port and protocol —
        the code's model of precedence (docs/design/reaffirmation.md §5, E4). Every way to and
        from the attacker a rule of the machine tells apart (`ATTACKER_WAYS`, I3Xb), evaluated on
        the world's NSGs (`open_flows`), never on the code's verification (A0); the attacker gets
        no investigation access. The judge of `blocked`, « reposé une fois », « reste bloquée »,
        `verify_block_ip` true and `_open_said`. On the probes, all TCP and none out to the
        attacker but on 443, an allow out on 22 or in UDP before our `-out` went unseen: a card
        « reste bloquée » of a NIC that reached the attacker passed (I3X's open side, M5331).
        world: another world than the fake's now (a bypass's, our denies moved first: `bypassed`).
        The one form of a block's flows (six fields, the protocol last): a set of the probes' (five)
        subtracted from it takes nothing away — L1V's defect back, I3Xb's review."""
        return frozenset(f for f in open_flows(self._world() if world is None else world, vm, ATTACKER_WAYS)
                         if f[2] == "out" or port is None or f[4] == port)

    def _block_rules_for(self, vm: str, own: bool = False, groups: bool = False) -> list[str]:
        """Glorfindel block rules for the attacker that apply to one of this VM's NICs.
        own=True: not those named for another NIC — a deleted VM's, aimed at an address
        this VM got since (they are orphans: see orphans_are_reported).

        groups=True: a rule whose NIC's side someone made an application security group the NIC
        carries (ISO5, `_narrowed_at_its_source`) applies to it too, as the fake evaluates it — for
        I3's « a block stands » (`_back_to_design`, N1220b, #2105: the Mutants run of main, 20/12,
        run 50569957522, shard 8/14, seed 977682741). web blocked on its own NSG, the `-out` deny's
        source made the NIC's group, its address changed, the block's entry lost, then isolated and
        released: the release said `released`, the `-out` deny still closed web's way out to the
        attacker by its group, read by no address — the block that outlives a release seen as none,
        and I3 failed a true « released ». Only for the release's checks (its I3, verify_release's; the
        teardown's I7 strict again, INV18, Jonathan's decision of 20/12): the unblock's, the reset's (its I3: it takes the blocks off too, one held by a group left behind
        must fail it, M3736) and U1's keep the addresses alone, as before."""
        others = self._other_marks(vm) if own else set()
        found = []
        for nic in self._nics(vm):
            held = {_group_id(a) for ip in nic["ips"] for a in asgs_of(nic, ip)} if groups else set()
            # The NIC's own NSG counts even off the NIC (hidden by the quarantine) — not
            # for a NIC left bare that nothing ties to it any more (_untraceable).
            design = None if own and self._untraceable(vm, nic) else nic["design_nsg"]
            for g in {nic["nsg"], design, self.fake.subnets[key(nic["subnet"])]["nsg"]} - {None}:
                for r in self.fake.nsgs.get(key(g), {}).get("rules", {}).values():
                    if not r["name"].startswith("glorfindel-block-"):
                        continue
                    sides = [r.get("source_address_prefix"), r.get("destination_address_prefix"),
                             *(r.get("source_address_prefixes") or []), *(r.get("destination_address_prefixes") or [])]
                    named = {_group_id(a) for s in ("source", "destination")
                             for a in r.get(f"{s}_application_security_groups") or []}
                    if (ATTACKER in sides and (any(v in ("*", *nic["ips"]) for v in sides) or named & held)
                            and not self._owned_by(r["name"].lower(), others)):
                        found.append(r["name"])
        return found

    def _subnet_mates(self, vm: str) -> list[str]:
        subnets = {key(n["subnet"]) for n in self._nics(vm)}
        return [v for v in self.live if subnets & {key(n["subnet"]) for n in self._nics(v)}]

    @rule(data=st.data())
    def block(self, data):
        vm, rid, fault = self._draw(data)
        self._block(vm, rid, fault, data.draw(st.sampled_from([22, None]), label="threat_port"))

    def _block(self, vm, rid, fault, port, seen: bool = False):
        flows, states = self._before()
        clean, start = self._chain_start()
        open_before = sessions.opened(self.fake, self.live)                              # ISO6, below
        out, err = self._run(fault, lambda: self.connector.block_suspicious_ip(
            ATTACKER, rid, scope="vm", threat_port=port), "block")
        self._chain_end(clean, start, fault is None and err is None)
        if err is None:
            # ISO6b: what the agent runs after the block (`execute_action`) — the cut of the attacker's sessions
            # when the watch saw it log in (`seen`), else nothing: no fault played on the cut (test_block_cut.py).
            proof = {"status": block_cut.SEEN if seen else block_cut.NOT_SEEN, "logins": [], "count": int(seen)}
            out = block_cut.after_block(self.connector, rid, ATTACKER, out, proof)    # never raises
            if seen:
                closed = sum(n not in {s["n"] for s in fake_sessions.held(self.fake, vm)} for n in open_before.get(vm, {}))
                _note(f"block's cut: {((out or {}).get('session_cut') or {}).get('status', 'none')}, "
                      f"{'sessions' if closed else 'none'} closed")
        if out and out.get("status") == "blocked" and err is None:
            # Written whole: an unblock before it, failed or cut off, is over (L1B) — as an
            # isolation ends the release it supersedes (I9); the hold it noted too (`_held_by`, RSM2b).
            self.unblocking.discard(vm)
            self._episode_over(vm)                  # and the acknowledged episode (L1E)
        if out and out.get("status") == "blocked" and not out.get("bypass"):
            # Cut off on every NIC but those a customer's allow by tag precedes one of our denies on, the tag's
            # membership unknown (ISO4b) — the fake's rules and the operation's port say which (`_tag_before_block`,
            # A0), never the code's « precedence unknown »: on its word alone, a block that said every allow
            # unsure was never judged. Reached through such an allow, the block says its precedence unknown.
            reached = {f[0] for f in self._attacker_flows(vm, port)}
            maybe = {n for n in reached if self._tag_before_block(vm, n, port)}
            assert not reached - maybe, f"I3: block said blocked, {ATTACKER} reaches {vm} ({sorted(reached - maybe)})"
            assert not maybe or out.get("precedence_unknown"), (
                f"I3: block said blocked, {ATTACKER} reaches {sorted(maybe)} of {vm} past an allow by tag, unsaid: {out}")
            check, _ = self._run(None, lambda: self.connector.verify_block_ip(ATTACKER, rid))
            if not out.get("precedence_unknown"):
                assert check and check.get("verified") is True, f"I3: fresh block on {vm} not verified: {check}"
            else:
                # Its precedence said unknown, the rule named: the check never says it verified either, but where
                # each NIC of the VM sits in our quarantine, intact — cut off by it, whatever the tag holds —, or
                # has no allow by tag before our deny on its way (INV9, #1776: one NIC in quarantine, the other's
                # deny moved to its subnet's NSG, nothing before it; Azure cuts both off). The fake's rules, A0.
                # INV12 (#2007): or cut off whatever the tag holds (`_tags_hold_the_attacker`) — the allow by tag
                # before a deny of ours on the subnet's NSG, the NIC's own NSG denies the attacker in that direction
                # with nothing before; that deny another VM's, named for a NIC whose address the customer gave since.
                worst = {f[0] for f in self._attacker_flows(vm, port, _tags_hold_the_attacker(self._world()))}
                sealed = all(n["nsg"] and actions._is_quarantine_nsg(n["nsg"]) and self._quarantine_intact(key(
                    n["nsg"])) or not self._tag_before_block(vm, n["id"].rsplit("/", 1)[-1], port)
                    or n["id"].rsplit("/", 1)[-1] not in worst for n in self._nics(vm))
                assert check and (check.get("verified") is not True or sealed and not reached), (
                    f"I3: block unsure, its check verified: {check}")
        sessions.only_the_attackers_closed(open_before, sessions.opened(self.fake, self.live), vm,
                                           "block_suspicious_ip")
        if out and out.get("status") == "blocked" and err is None:
            check, _ = self._run(None, lambda: block_cut.verdict(self.connector.verify_block_ip(ATTACKER, rid), out))
            sessions.block_said(self.fake, vm, out, check, seen, "block_suspicious_ip")
        if vm in flows:
            # I5 (I4D): nor does a block open the VM it blocks, bypassed or not (_isolate).
            assert self._open(vm) - flows[vm] <= flows[("own", vm)] - flows[vm], (
                f"I5: block_suspicious_ip opened flows of {vm}")
        if err is None:
            self._block_recorded(vm, "block_suspicious_ip")
        self._others_unchanged(vm, flows, states)

    @rule(data=st.data())
    def block_after_a_login_seen(self, data):
        """ISO6b: the attacker logged in — its session open, when its way in is (fake_sessions.py), beside the
        operator's from the VNet, maybe —, the watch saw it (a sshd « Accepted », COR1), then blocks it: the block
        and its cut of the attacker's sessions on the VM, as the agent runs them (I3K, I4K)."""
        vm, rid, fault = self._draw(data)
        fake_sessions.connect(self.fake, vm, ATTACKER, 22, data.draw(st.sampled_from(["v4", "mapped"]), label="form"))
        if data.draw(st.booleans(), label="the operator's session too"):
            fake_sessions.connect(self.fake, vm, LATERAL, 22)
        self._block(vm, rid, fault, data.draw(st.sampled_from([22, None]), label="threat_port"), seen=True)

    @rule(data=st.data())
    def someone_logs_in(self, data):
        """ISO6: someone opens an SSH session to a VM — the attacker, the operator from the VNet, anyone from the
        Internet —, from an IPv4 socket or a dual-stack one: open when the NSGs let it in now, refused else; once
        open, no rule closes it (fake_sessions.py, the bench's measure of 08/12)."""
        vm = data.draw(st.sampled_from(self.live), label="vm")
        peer = data.draw(st.sampled_from([ATTACKER, LATERAL, INTERNET]), label="peer")
        form = data.draw(st.sampled_from(["v4", "mapped"]), label="form")
        opened = fake_sessions.connect(self.fake, vm, peer, 22, form)
        _note(f"session of {'the attacker' if peer == ATTACKER else 'another'}: {'open' if opened else 'refused'}")

    @rule(data=st.data())
    def an_earlier_version_isolates_or_blocks(self, data):
        """SEC-H's migration: an isolation or a block placed by the version before this one, under
        its names (6 or 8 hex of SHA-1 at the end of each rule) and its tag's key (48 bits) — then the
        machine goes on with this version: read under those names, lifted through its state, written
        again under the new ones, every invariant held. Only this operation runs as the earlier one."""
        from glorfindel.providers.azure.network import NetworkMixin
        from glorfindel.providers.azure.quarantine_origin import OriginMixin
        vm, rid, fault = self._draw(data)
        how = data.draw(st.sampled_from(["isolate", "block"]), label="by the earlier version")
        port = data.draw(st.sampled_from([22, None]), label="threat_port") if how == "block" else None
        real = (NetworkMixin._placement_rule_base, OriginMixin.__dict__["_orig_tag"],
                OriginMixin.__dict__["_older_orig_tag"])
        NetworkMixin._placement_rule_base = lambda c, *a: NetworkMixin._older_rule_bases(c, *a)[0]
        OriginMixin._orig_tag = staticmethod(real[2].__func__)
        OriginMixin._older_orig_tag = staticmethod(lambda nic_id: "glorfindel-orig-of-no-version")
        try:
            if how == "isolate":
                self._isolate(vm, rid, fault)
            else:
                self._block(vm, rid, fault, port)
        finally:
            NetworkMixin._placement_rule_base, OriginMixin._orig_tag, OriginMixin._older_orig_tag = real

    @rule(data=st.data())
    def block_perimeter(self, data):
        """The operator's subnet-wide block, or the promotion of a VM block to it."""
        vm, rid, fault = self._draw(data)
        replace = data.draw(st.booleans(), label="replace")
        flows, states = self._before()
        clean, start = self._chain_start()
        out, err = self._run(fault, lambda: self.connector.block_suspicious_ip(
            ATTACKER, rid, scope="subnet", replace=replace), "block_perimeter" + (" (promote)" if replace else ""))
        self._chain_end(clean, start, fault is None and err is None)
        if out and out.get("status") == "blocked" and err is None:
            self.unblocking.discard(vm)                     # written whole (L1B, see _block)
            self._episode_over(vm)                          # a new episode (L1E, see _block)
        if out and out.get("status") in ("blocked", "blocked_partial") and not out.get("bypass"):
            # The VM blocked: every one of its NICs is cut off — behind the perimeter, or, on
            # another subnet (RB1's second subnet), by its own block — but those it names as
            # uncovered, which must be off the perimeter's subnet (the test's own knowledge).
            # Restricted to the perimeter's subnet, this hid a promotion that took the block
            # off the other NIC, `blocked` said (RB1, review).
            home = key(self._nics(vm)[0]["subnet"])
            off = {n["id"].rsplit("/", 1)[-1] for n in self._nics(vm) if key(n["subnet"]) != home}
            # Said unread: the NICs it names (« db-nic-0 (périmètre illisible) », I3Q), each claims
            # nothing; naming none (an error, its NICs unreadable), all of them off the perimeter.
            unread = [x.split(" (", 1)[0].strip() for x in str(out.get("nics_unread") or "").split("), ")]
            named = {n for n in unread if n} if out.get("nics_unread") and set(unread) <= off else off
            said = set(out.get("uncovered_nics") or []) | (named if out.get("nics_unread") else set())
            assert said <= off, f"I3: perimeter block named {sorted(said - off)} of {vm} uncovered, behind it"
            # A NIC off it with no rule of ours on its way (its NSG, its subnet's), the IP reaching it, no fault played:
            # nothing of it in doubt — said uncovered, never unread under a doubt of the perimeter's own (an allow by
            # tag before the pair: ISO4c, #1607). Read on the fake's rules and flows (A0), never the code's words.
            port = next((e for e in actions._load_block_entries(vm) if e.get("ip") == ATTACKER), {}).get("threat_port")
            plain = set() if self.fault_played else {
                f[0] for f in self._attacker_flows(vm, port) if f[0] in off and not self._ours_on(vm, f[0])}
            assert plain <= set(out.get("uncovered_nics") or []), (
                f"I3: perimeter block left {sorted(plain - set(out.get('uncovered_nics') or []))} of {vm} unsaid "
                f"uncovered, nothing of ours on their way, {ATTACKER} reaching them: {out}")
            # Nor one another perimeter block of ours cuts off, on its own subnet (L1Qs): « the IP
            # still reaches them » was false there.
            cut = sorted(n for n in out.get("uncovered_nics") or [] if self._perimeter_cuts(vm, n))
            assert not cut, f"I3: perimeter block named {cut} of {vm} uncovered; our perimeter on their subnet cuts them off"
            assert out["status"] == "blocked_partial" or not said, f"I3: perimeter block said blocked, {sorted(said)} open"
            # Its own pair, as Azure holds it when the block answers (I3W, #778; the test's reading, never
            # the code's): gone, the block says it by name — or unread, by name (`pair_unread`) —, partial. It
            # said `blocked`, « denied for ALL VMs on the subnet », its check `True` (the VM held by its own
            # block), the subnet's other VMs reached. Tightened: a pair gone was judged only through a mate it
            # left reached, never on a subnet without one.
            pair_gone = self._pair_gone(home)
            said_gone = {str(n).lower() for n in out.get("missing_rules") or []}
            # Said unread only on a read that failed: a fault that played in the operation (I3W's review, 2).
            said_unread = {str(n).lower() for n in out.get("pair_unread") or []} if self.fault_played else set()
            assert not pair_gone or (out["status"] == "blocked_partial" and pair_gone <= said_gone | said_unread), (
                f"I3: perimeter block said its pair whole, {sorted(pair_gone)} gone on Azure: {out}")
            # Who took it off: a third party the test itself set acting (`world_deleted`, a regression's hook),
            # alone. Nothing else touches the world in the middle of an operation — a fault drawn neither (a 429,
            # a crash: the code's own writes cut short, never a rule taken off): lost otherwise, the block lost it
            # itself, never written or taken off (I3W's review: a block that never wrote its pair, said « read
            # missing at its check », passed; under a fault drawn that never played, too — round 2). Excused way
            # by way: half the pair gone leaves the other way judged.
            by_world = self.world_deleted
            assert pair_gone <= by_world, (
                f"I3: perimeter block lost its own pair {sorted(pair_gone - by_world)}, nothing else touched it: {out}")
            excused = pair_gone & by_world
            exempt = {"out" if n.endswith("-out") else "in" for n in excused}
            # The VM's NICs behind it it names with no rule of the block (`missing_nics`): their own block
            # dropped by a promotion, the pair to hold them gone — in the ways excused alone (I3W's review).
            bare_nics = {str(n).lower() for n in out.get("missing_nics") or []}
            entry = next((e for e in actions._load_block_entries(vm) if e.get("ip") == ATTACKER), {})
            reached = ({f[0] for f in self._attacker_flows(vm, None)
                        if f[0] not in off and not (f[0].lower() in bare_nics and f[2] in exempt)}
                       | {f[0] for f in self._attacker_flows(vm, entry.get("threat_port")) if f[0] in off}) - said
            # Excused only behind a customer's allow by tag before our pair on the NIC's subnet NSG, the tag's
            # membership unknown (ISO4b): the fake's rules say where (`_tag_before_perimeter`, A0), never the code's
            # « precedence unknown » — on its word, a block that said every allow unsure was never judged. Reached
            # through it, the block says its precedence unknown. A NIC on another subnet the pair's NSG governs all the
            # same (one NSG on two subnets, RSM3b) sits behind the pair too: excused on the same terms, on the port its
            # reach is judged on — left out, a block that said so was judged a lie (ISO4b's CI, round 3).
            pair_nsg = key(self.fake.subnets[home]["nsg"] or "")
            maybe = {n for n in reached if self._tag_before_perimeter(vm, n, None if n not in off else entry.get(
                "threat_port")) and (n not in off or (pair_nsg and key(self._subnet_nsg_of(vm, n) or "") == pair_nsg))}
            assert not reached - maybe, (
                f"I3: perimeter block said blocked, {ATTACKER} reaches {vm} ({sorted(reached - maybe)})")
            assert not maybe or out.get("precedence_unknown"), (
                f"I3: perimeter block said blocked, {ATTACKER} reaches {sorted(maybe)} past an allow by tag, unsaid")
            # Its subnet's other VMs: their NICs behind it — in the ways its pair still holds, but the same allow.
            for mate in self._subnet_mates(vm):
                if mate == vm:
                    continue
                behind = {n["id"].rsplit("/", 1)[-1] for n in self._nics(mate) if key(n["subnet"]) == home}
                through = {f[0] for f in self._attacker_flows(mate, None) if f[0] in behind and f[2] not in exempt}
                maybe = {n for n in through if self._tag_before_perimeter(mate, n)}
                assert not through - maybe, f"I3: perimeter block said blocked, {ATTACKER} reaches {mate}"
                assert not maybe or out.get("precedence_unknown"), (
                    f"I3: perimeter block said blocked, {ATTACKER} reaches {mate} past an allow by tag, unsaid")
        self._others_unchanged(vm, flows, states, perimeter=True)

    @rule(data=st.data())
    def unblock(self, data):
        vm, rid, fault = self._draw(data)
        flows, states = self._before()
        self.unblocking.add(vm)
        out, _ = self._run(fault, lambda: self.connector.unblock_ip(ATTACKER, rid), "unblock")
        if (out or {}).get("status") in ("unblocked", "not_found"):
            self.unblocking.discard(vm)
        if out and out.get("status") in ("unblocked", "not_found"):
            left = [r for r in self._block_rules_for(vm, own=True) if not self._perimeter_rule(r)]
            assert not left, f"I3: unblock said {out['status']}, rules left for {vm}: {left}"
        self._kept_said(vm, out, fault, "unblock", *_LIFTS["unblock"])
        self._others_unchanged(vm, flows, states, perimeter="lift")

    def _block_vanished(self, vm: str) -> bool:
        """The VM's block of the attacker is recorded, no operation holds it (_block_held),
        and none of its rules holds any more — by its content, in the test's world (E1, RSM2a):
        absent, turned into an allow (Q2), narrowed, aimed at an address its NIC no longer has,
        on an NSG that no longer governs it (`invariant_hold`). By the names alone, a block whose
        denies were all turned or left on a former address was never « vanished » for L1. A rule
        unread is not gone (A0): the block is not judged."""
        entry = next((e for e in actions._load_block_entries(vm) if e.get("ip") == ATTACKER), None)
        if entry is None or self._block_held(vm):
            return False
        hold = self._block_hold(vm)
        pair = {k for k in hold if self._perimeter_rule(k[1])}

        def gone(rules) -> bool:
            return bool(rules) and all(hold[k] == GONE for k in rules)
        where = set(hold) - pair
        if not where:
            return gone(pair)
        # Merged with a perimeter block (RB1): the VM's rules all gone, OR its perimeter pair
        # gone — each a disappearance; never both required (fifth review: L1 weakened).
        return gone(where) or (entry.get("scoped") is False and gone(pair))

    def _block_hold(self, vm: str) -> dict:
        """Each rule the VM's block names, (NSG, name) → intact, gone or unknown, read in the test's
        world (`invariant_hold.block_rules`), never in the code's verification (A0)."""
        return block_rules(self, vm)

    def _pair_gone(self, subnet: str) -> set[str]:
        """The perimeter pair's rules (lowercase) not on the subnet's NSG as a deny of the attacker:
        as the fake Azure holds them now (I3W)."""
        g = self.fake.subnets[subnet]["nsg"]
        bare, out = _perimeter_names(g)             # the NSG's list once grouped (BLK2b3)
        rules = {n.lower(): r for n, r in self.fake.nsgs.get(key(g), {}).get("rules", {}).items()} if g else {}

        def holds(r) -> bool:
            sides = [r.get("source_address_prefix"), r.get("destination_address_prefix"),
                     *(r.get("source_address_prefixes") or []), *(r.get("destination_address_prefixes") or [])]
            return str(r.get("access", "")).lower() == "deny" and ATTACKER in sides
        return {n for n in (bare, out) if n not in rules or not holds(rules[n])}

    @staticmethod
    def _perimeter_rule(name: str) -> bool:
        """A perimeter block: one rule for every VM of a subnet, its name the IP alone —
        kept by a VM's unblock unless that VM's state recorded it."""
        bare = "glorfindel-block-" + ATTACKER.replace(".", "-")
        return name.lower() in (bare, f"{bare}-out") or _perimeter_list(name)

    @rule(data=st.data())
    def verify(self, data):
        """The verifications under faults (every_claim_is_true checks them without):
        the drawn one, then each API throttled for the whole verification in turn — a
        read that fails must give an unknown, never a yes."""
        vm, rid, fault = self._draw(data)
        iso, _ = self._run(fault, lambda: self.connector.verify_isolation(rid), "verify_isolation")
        if iso and iso.get("verified") is True:
            assert not self._undeclared(vm, iso), f"I3: verify_isolation True, {vm} reachable"
        self._check_claims(vm, rid, fault)
        for api in _THROTTLED_APIS:
            self._check_claims(vm, rid, (api, "always-429"))

    @rule(data=st.data())
    def reassert(self, data):
        _CURRENT.mode = data.draw(st.sampled_from(["human_only", "non_disruptive"]), label="mode")
        fault = data.draw(_FAULTS, label="fault")
        flows, _ = self._before()
        had_state = {vm: self._state(vm) is not None or bool(actions._load_block_entries(vm))
                     for vm in self.live}
        # I9 from the test's own journal: a release it started and didn't see finish —
        # not from the marker the code writes (the property would trust what it judges).
        releasing = [vm for vm in self.live if vm in self.releasing]
        footprints = {vm: self._footprint(vm) for vm in releasing}
        nics_before = {k: n["nsg"] for k, n in self.fake.nics.items()}
        # A perimeter block put back closes the attacker's flows of every VM on its
        # subnet, those without state included — by design.
        perimeter = any(e.get("scoped") is False for vm in self.vms for e in actions._load_block_entries(vm))
        # A VM whose lock another writer holds is skipped by the pass (L1Qs): its write runs,
        # the next pass reads it — L1 and L3 wait for that pass, as for an operation running.
        vanished = [vm for vm in self.live if self._block_vanished(vm) and not _is_busy(vm)]
        if fault is None:
            # An acknowledged isolation's episode ends once a pass reads it held (E5, the test's journal).
            self.acked_iso = {vm for vm in getattr(self, "acked_iso", set()) if vm in self.live and (
                _is_busy(vm) or set(isolation_hold(self, vm)[0].values()) - {INTACT})}
        # Mixed only when the VMs' modes differ or a lock is held: one mode drawn for every VM keeps
        # I5's strong form (L1Qs' review) — the per-VM form is the weaker one.
        mixed = len(set(_CURRENT.modes.values())) > 1 or bool(_CURRENT.busy)
        single = next(iter(set(_CURRENT.modes.values()) or {_CURRENT.mode}))     # the one mode, unmixed
        human = {vm for vm in self.live if _mode_of(vm) == "human_only"}
        shared = self._shared_with_writers(human) if mixed else {}
        cards_before = {e["id"] for e in escalations.pending()}
        journal_at = len(self.fake.journal)
        gone_rules = self._gone_rules_now()     # E8: what a deleted VM's state names, before the pass (DEL1)
        quiet = self._chain_start()[0] if getattr(self, "chain", None) else None
        named = {vm: self._named_block_rules(vm) for vm in self.live} if quiet else {}
        self.chain = None                       # the pass writes: the chain ends here
        report, err = self._run(fault, lambda: reassert.reassert_pass(self.connector, None))
        # Each block as this pass left it, in the test's world (N1228a, `_acked_at`): nothing after a pass under
        # a fault or cut off, nor of a VM it skipped — what a card says then stays judged as strictly as before.
        self.passed_hold = {vm: block_rules(self, vm, at_ack=True) for vm in self.live
                            if not _is_busy(vm)} if fault is None and err is None else {}
        for r in report or []:
            _note(f"reassert ({_CURRENT.mode}): {r['outcome']}")
        if fault is None and err is None:
            self._block_cards_true(cards_before, journal_at)
            self._isolation_cards_true(cards_before)
            self._isolations_said()
            self._drains_said()
            self._deleted_vm_said(journal_at, gone_rules)
            self._no_drift_on_untouched(cards_before, quiet, named)
            # Liveness: a block whose rules all vanished from Azure is put back, or told
            # about — not left gone in silence.
            told = {key(e.get("resource_id", "")) for e in escalations.pending()
                    if e.get("action") == "block_suspicious_ip"}
            # A drift card the operator acknowledged (`operator_acknowledges`) stays said
            # for its episode — one card per disappearance, by design — only while no worse
            # a disappearance than the one acknowledged has happened since: no rule it read
            # intact gone (its perimeter pair included — RB1, 4th review: a perimeter deleted
            # after it must be said again), a deny turned to an allow included (Q2, RSM2a:
            # L1Nc's « a bypass, not gone » reversed). `_ack_holds` judges it.
            acked = getattr(self, "acked_drift", {})
            told |= {key(v) for v in acked if self._ack_holds(v)}
            for vm in vanished:
                assert not self._block_vanished(vm) or key(vm) in told, (
                    f"L1: the block on {vm} vanished from Azure; the reassertion neither put it back nor said so")
            # L3 (I3G): told by a card the reassertion wrote — the graph's, which the test wrote,
            # never tells it alone; L1 above counts any card of the action.
            own = {key(e.get("resource_id", "")) for e in escalations.pending()
                   if e.get("action") == "block_suspicious_ip" and e["id"] not in self.graph_cards}
            own |= {key(v) for v in acked if self._ack_holds(v)}
            for vm in vanished:
                assert not self._block_vanished(vm) or key(vm) in own, (
                    f"L3: the block on {vm} vanished from Azure; said only on the graph's card")
            # L2 (I1F): a quarantine NSG someone altered, still holding NICs, is whole
            # again or said — its NICs' state lost too (I1's exemption ends here).
            # Out of sight (I1S): its role removed, or our tag taken off, after L2 held on it
            # here — the test's own journal (`out_of_sight`), never the code's cards.
            said = {key(e.get("resource_id", "")) for e in escalations.pending()}
            required = set()
            for k in sorted(self.altered):
                if self.fake.nsgs.get(k, {}).get("tags", {}).get("managed-by") != "glorfindel" \
                        and k not in self.out_of_sight:
                    continue                    # gone, or not ours
                held = [n for n, c in self.fake.nics.items() if key(c["nsg"]) == k]
                if held and not self._quarantine_intact(k):
                    required.add(k)
                assert not held or self._quarantine_intact(k) or k in said, (
                    f"L2: the quarantine NSG {k} was altered, holds {held}; "
                    "the reassertion neither put it back nor said so"
                    + (f" — its card closed while it was out of sight ({self.out_of_sight[k]})"
                       if k in self.out_of_sight else ""))
            self.l2_held_on = required
        after = self._flows()
        for vm in self.live:
            reopenable = flows[("own", vm)] - flows[vm]
            assert after[vm] - flows[vm] <= reopenable, f"I5: the reassertion opened flows of {vm}"
            if not mixed and single == "human_only":
                assert after[vm] == flows[vm], f"I5: the reassertion acted on {vm} in human_only"
            elif vm in human:
                # One mode per VM (L1Qs): a VM in human_only is not acted on — only what it
                # shares with a VM the pass may write for closes for it (_shut_shared).
                # What opens stays within its design (above): a writer's own rule taken off, that
                # an address reused had put in its way, frees it (I4B).
                self._shut_shared(vm, flows[vm], after[vm], shared[vm], "I5: the reassertion")
            elif not had_state[vm]:
                strip = (lambda fl: frozenset(f for f in fl if f[3] != ATTACKER)) if perimeter else (lambda fl: fl)
                before = strip(flows[vm])
                if key(vm) in self.probation_lifts:
                    # LEV4 (§7.3, INV5): in probation, its ports rule taken off is put back by the pass —
                    # its closure, and only it: the flows that rule closes (`_probation_port`), never more.
                    before = frozenset(f for f in before if not _probation_port(f) or f in after[vm])
                self._only_sealed(vm, before, strip(after[vm]), "I5: the reassertion (no state)", reopenable)
        for vm in releasing:
            assert self._footprint(vm) <= footprints[vm], f"I9: the reassertion isolated {vm} again mid-release"
        if not mixed and single == "human_only":
            assert {k: n["nsg"] for k, n in self.fake.nics.items()} == nics_before
        if mixed:
            # Nothing written for a VM in human_only (L1Qs): its NICs carry what they carried,
            # and no rule named for one of them was written or taken off by the pass.
            marks = {m: vm for vm in human for n in self.fake.vms[key(vm)]["nics"] for m in _nic_marks(n)}
            for vm in human:
                for n in self.fake.vms[key(vm)]["nics"]:
                    assert self.fake.nics[key(n)]["nsg"] == nics_before[key(n)], (
                        f"I5: the reassertion moved {n.rsplit('/', 1)[-1]} of {vm}, in human_only")
            for e in self.fake.journal[journal_at:]:
                mark = str(e.get("rule") or "").removesuffix("-out").rsplit("-", 1)[-1]
                assert not (e.get("op") in ("rule.write", "rule.delete") and mark in marks), (
                    f"I5: the reassertion wrote {e.get('rule')} for {marks.get(mark)}, in human_only")
        self._config_honoured({k: v for k, v in nics_before.items() if v}, "the reassertion")

    def _shared_with_writers(self, human: set) -> dict:
        """For each VM in human_only, its NICs a VM the pass may write for shares (L1Qs): behind
        the subnet NSG a writer's perimeter block lies on (`perimeter`), or carrying that NSG as
        their own NIC's NSG (`perimeter_nic`, I5S: Azure applies the same rules to the same NSG,
        on a subnet or on a NIC), or carrying a quarantine NSG (one per region and group, shared
        by every isolation in it). Read before the pass, with the writers' perimeter NSGs
        (`perimeters`): the rules that close a shared flow must lie on one of them."""
        from .fake_azure import nsg_id
        writers = [vm for vm in self.live if vm not in human and not _is_busy(vm)]
        perimeters = {key(nsg_id(*e["nsg"].split("/", 1))) for vm in writers
                      for e in actions._load_block_entries(vm)
                      if e.get("scoped") is False and "/" in (e.get("nsg") or "")}
        out = {}
        for vm in human:
            nics = {n["id"].rsplit("/", 1)[-1]: n for n in self._nics(vm)}
            out[vm] = {
                "perimeter": {s for s, n in nics.items()
                              if key(self.fake.subnets[key(n["subnet"])]["nsg"] or "") in perimeters},
                "perimeter_nic": {s for s, n in nics.items() if key(n["nsg"] or "") in perimeters},
                "quarantine": {s for s, n in nics.items() if n["nsg"] and actions._is_quarantine_nsg(n["nsg"])},
                "perimeters": set(perimeters)}
        return out

    def _shut_shared(self, vm: str, before: frozenset, after: frozenset, shares: dict, what: str):
        """I5 per VM (L1Qs, I5S): of a VM in human_only, a pass shuts only what it shares with a
        writer — any flow of a NIC carrying a quarantine NSG put back; or a flow to the attacker
        of a NIC behind a writer's perimeter, on its subnet or as its NIC's NSG (`perimeter_nic`,
        widened by Jonathan's decision of 03/11, A0), that the perimeter rules the pass wrote on a
        writer's perimeter NSG — the NSG shared — close on their own (_closed_by_the_perimeter_alone,
        `on`). On another NSG, the IP's pair closes nothing shared: a rule there that governs a NIC
        of `perimeter_nic` is its subnet's NSG, shared only if a writer holds it (`perimeter`).
        Before I5S, any attacker flow of a NIC behind the subnet passed, whatever closed it: that
        bound holds for both now. The first condition is not implied by the third: a pair of the
        IP written wrong (a destination `*`) would close flows that go elsewhere."""
        shut = before - after
        closed = (self._closed_by_the_perimeter_alone(vm, before, on=shares["perimeters"])
                  if shut else frozenset())

        def shared(f) -> bool:
            if f[0] in shares["quarantine"]:
                return True
            if f[3] != ATTACKER:
                return False
            if f[0] in shares["perimeter"]:
                return f in closed                      # the hardening (I5S)
            return f[0] in shares["perimeter_nic"] and f in closed     # the widening (I5S)
        wrong = sorted(f for f in shut if not shared(f))
        assert not wrong, f"{what} acted on {vm} in human_only ({wrong[:2]})"
        for where, nics in (("behind its subnet", shares["perimeter"]), ("on its NIC's NSG", shares["perimeter_nic"])):
            if any(f[0] in nics and f[3] == ATTACKER for f in shut):
                _note(f"I5 per VM: a writer's perimeter shut a VM in human_only {where}")

    def _chain_start(self) -> tuple[set, int]:
        """The rules Glorfindel wrote with nothing else touching the world since (`chain`:
        the journal's length and the world as its last block left them, those rules) —
        empty when anything moved: a customer's change, a fault, another operation."""
        chain = getattr(self, "chain", None)
        start = len(self.fake.journal)
        if chain and chain[0] == start and self.fake.snapshot() == chain[1]:
            return set(chain[2]), start
        return set(), start

    def _chain_end(self, clean: set, start: int, ok: bool):
        if not ok:
            self.chain = None
            return
        done = self.fake.journal[start:]
        clean -= {(e["nsg"], e["rule"]) for e in done if e.get("op") == "rule.delete"}
        clean |= {(e["nsg"], e["rule"]) for e in done if e.get("op") == "rule.write"}
        self.chain = (len(self.fake.journal), self.fake.snapshot(), clean)

    def _named_block_rules(self, vm: str) -> set:
        """(NSG, rule) of every rule the VM's block entry names — where to look on Azure."""
        from .fake_azure import nsg_id
        entry = next((b for b in actions._load_block_entries(vm) if b.get("ip") == ATTACKER), None)
        if not entry:
            return set()
        named = {(key(nsg_id(p["nsg_rg"], p["nsg_name"])), f"{p['rule']}{x}".lower())
                 for p in entry.get("placements") or [] for x in ("", "-out")}
        if entry.get("scoped") is False and "/" in (entry.get("nsg") or ""):
            named |= {(key(nsg_id(*entry["nsg"].split("/", 1))), f"{entry['rule']}{x}".lower())
                      for x in ("", "-out")}
        return named

    def _block_rules_now(self, vm: str) -> dict:
        """Each rule the VM's block entry names, as Azure has it now (None: absent)."""
        return {(k, n): copy.deepcopy(self.fake.nsgs.get(k, {}).get("rules", {}).get(n))
                for k, n in sorted(self._named_block_rules(vm))}

    def _acked_at(self, vm: str):
        """Where the operator's acknowledgement of the VM's block drift card falls in the fake's
        journal of API writes (L1E): what Glorfindel writes after it is a new episode's. And the
        block as the test's world held it then (`block_rules`, read for the acknowledgement): what
        `_ack_holds` compares with. Behind a quarantine that no longer cuts the attacker off (emptied,
        altered, or opened to it by the forensic access), a rule of the block on the NSG off the NIC reads
        gone — as the code said it, « ne gouverne plus », in the card acknowledged —, never intact, then
        « worse » once turned (RSM3's night, 25/11, seed 290857850; `invariant_hold._placement_state`)."""
        self.acked_at = {**getattr(self, "acked_at", {}), vm: len(self.fake.journal)}
        self.acked_hold = {**getattr(self, "acked_hold", {}), vm: block_rules(self, vm, at_ack=True)}
        # And as the last pass left it (N1228a): a rule intact then, gone at the ack, no card said gone.
        self.acked_passed = {**getattr(self, "acked_passed", {}), vm: getattr(self, "passed_hold", {}).get(vm, {})}

    def _episode_over(self, vm: str):
        """The test wrote the VM's block whole (`_block`, `block_perimeter`): a new block, a new
        episode — the acknowledgement of the one before no longer counts it said (L1E)."""
        if getattr(self, "acked_drift", {}).pop(vm, None) is not None:
            _note("an acknowledged episode ended: the block written whole again")

    def _ack_holds(self, vm: str) -> bool:
        """The operator's acknowledgement of the VM's block drift card counts its disappearance said
        (L1) for its episode only, while no worse a disappearance than the one acknowledged has happened
        since. Worse: a rule of the block the acknowledgement read intact, gone now — by its content, in the
        test's world (`_block_hold`, E1): the perimeter pair deleted in addition, a NIC's rules deleted (RB1
        4th review, L1G, L1N), and a deny turned into an allow since. Q2 (Jonathan, 21/11, RSM2a): a deny of
        ours turned into an allow is gone, as the code reads it (« put back like missing »), said again by a
        card « a disparu » that names it — the rule L1Nc wrote here (« turned, not vanished: a bypass ») is
        reversed; « contourné » is for someone else's rule before ours. Re-measured on 7a049aca and on
        `main` (docs/design/reaffirmation.md §1.1): the night's own sequence (15/11, seed 733034525) turned
        a deny that already aimed at a former address — gone since its card, the ack read it gone, the
        product rightly silent; it passes both ways. Not worse: a rule still refusing what it must, its
        bytes changed (moved to another priority). Unread now is not gone (A0). The episode must also be the
        same (L1E, #485): no rule the acknowledgement read gone written since by Glorfindel (the fake's
        journal: a block put back, the pair another VM's perimeter wrote; removed again, the episode is not),
        nor the block written whole by the test since (`_episode_over`). Such a rule intact at the last
        pass before the acknowledgement (`acked_passed`) and intact now ends nothing: no card said it gone
        (N1228a, #2205). The test's own journal and the fake's ground truth, never the code's marks (A0)."""
        if getattr(self, "acked_drift", {}).get(vm) is None:
            return False
        # Never a silent default (L1E, review): an acknowledgement written without its place in the journal
        # would switch the journal clause off — nor without the hold it read.
        at = getattr(self, "acked_at", {}).get(vm)
        assert at is not None, f"the machine: {vm}'s acknowledgement written without its place (_acked_at)"
        then, now = self.acked_hold[vm], self._block_hold(vm)
        if any(state == INTACT and now.get(k) == GONE for k, state in then.items()):
            return False
        absent = {k for k, state in then.items() if state == GONE}       # gone at the ack: absent, or not refusing
        # Narrowed between the last pass and the acknowledgement, holding again now (N1228a): the card never said it
        # gone, its going and its return left the acknowledged episode as it was. Gone now, it is not let off.
        passed = self.acked_passed[vm]
        absent -= {k for k in absent if passed.get(k) == INTACT and now.get(k) == INTACT}
        if any(e.get("op") == "rule.write" and (e["nsg"], e["rule"]) in absent for e in self.fake.journal[at:]):
            _note("an acknowledged episode ended: a rule it saw gone written since, gone again")
            return False
        return True

    def _no_drift_on_untouched(self, cards_before: set, quiet: set | None, named: dict):
        """I3, a drift that wasn't (RB1, second review): a block whose every rule — as its
        entry named them before the pass — Glorfindel wrote, nothing touching the world
        since (the blocks and promotions in a row, then this pass), gets no card that it
        vanished. A promotion leaves a NIC to the perimeter; read as a NIC added since, its
        rules gone, the pass said a drift and, outside human_only, put them back over the
        promotion."""
        if not quiet:
            return
        for e in escalations.pending():
            if (e["id"] in cards_before or e.get("action") != "block_suspicious_ip"
                    or not any(w in (e.get("reason") or "") for w in _GONE_WORDS)):
                continue
            vm = next((v for v in self.live if key(v) == key(e.get("resource_id") or "")), None)
            rules = named.get(vm) or set()
            assert not rules or not rules <= quiet, (
                f"I3: the reassertion said the block on {vm} vanished; every one of its rules is as "
                f"Glorfindel wrote it, nothing touched since ({e.get('reason', '')[:100]}…)")

    def _isolations_said(self):
        """L1 for an isolation, after every unfaulted pass (E5, Q4 — Jonathan, 21/11; RSM2a): a VM whose
        isolation is recorded, no operation holding it, gone from one of its NICs in the test's world
        (`isolation_hold`: our denies or our quarantine no longer cut it off) is put back — it holds then —
        or said by a pending card of the reassertion's, its own (never the graph's, L3). Before, only two
        composite rules judged it: an isolation undone by a `terraform apply`, an IP changed, an NSG
        detached, the quarantine taken off its NIC, drawn alone, was never required said. An acknowledged
        card holds for its episode (`acked_iso`). The exemptions are `_gone_said`'s, from the test's journal
        (`_iso_held`, RSM2b)."""
        for vm in self.live:
            record = self._state(vm)
            if record is None or self._iso_held(vm) or _is_busy(vm) or vm in getattr(self, "acked_iso", set()):
                continue
            gone = sorted(n for n, state in isolation_hold(self, vm)[0].items() if state == GONE)
            said = [e for e in escalations.pending() if key(e.get("resource_id") or "") == key(vm)
                    and e.get("action") == "isolate_vm" and (e.get("signal_id") or "").startswith("reassert-")
                    and not (e.get("action_params") or {}).get("ip") and e["id"] not in self.graph_cards]
            assert not gone or said, (
                f"L1: the isolation of {vm} is gone from {', '.join(gone)}; the reassertion neither put it back "
                "nor said so")
            if gone:
                _note("an isolation gone, said after a pass (E5)")

    def _isolation_cards_true(self, cards_before: set):
        """I3 for what the reassertion's isolation cards say (RW3), on the cards this pass made:
        « reposée une fois » means no flow reaches the VM but what an isolation by rules can't deny
        (Azure's DNS and IMDS, on a NIC our quarantine NSG does not hold). Judged from the world,
        never from the verification the code ran."""
        for e in escalations.pending():
            if (e["id"] in cards_before or e.get("action") != "isolate_vm"
                    or not (e.get("signal_id") or "").startswith("reassert-")
                    or not any(w in (e.get("reason") or "") for w in _PUT_BACK_ISOLATION)):
                continue
            vm = next((v for v in self.live if key(v) == key(e.get("resource_id") or "")), None)
            if vm is None:
                continue
            by_rules = [n["id"].rsplit("/", 1)[-1] for n in self._nics(vm)
                        if not (n["nsg"] and actions._is_quarantine_nsg(n["nsg"]))]
            reached = self._undeclared(vm, {"platform_open": by_rules})
            assert not reached, (
                f"I3: the reassertion said the isolation of {vm} put back ({e['reason'][:100]}…), "
                f"{sorted(reached)[:3]} still open")

    def _named_by_state(self, vm: str) -> set:
        """(NSG, rule) of every rule the VM's isolation state and block entry name — where they lie."""
        from .fake_azure import nsg_id
        state = self._state(vm) or {}
        iso = {(key(nsg_id(p["nsg_rg"], p["nsg_name"])), str(p[r]).lower())
               for p in (state.get("placements") or []) if isinstance(p, dict) and p.get("nsg_rg") and p.get("nsg_name")
               for r in ("rule_in", "rule_out") if p.get(r)}
        return iso | self._named_block_rules(vm)

    def _deleted_vm_due(self, vm: str, entry: dict) -> bool:
        """The VM's isolation state (or block entry) the pass must say gone (E8): not held by an operation, read in
        the test's own journal (RSM2b, E3) — a lock held, an isolation's `_iso_held`, a block's `_block_held`:
        never the code's marks, one set by a defect would silence E8 (the review of RSM3b) —, nor a block entry
        of an earlier version (one rule, no placement: a limit known, docs/azure.md, RSM3)."""
        if _is_busy(vm) or (self._block_held(vm) if "ip" in entry else self._iso_held(vm)):
            return False
        return "ip" not in entry or bool(entry.get("placements")) or entry.get("scoped") is False

    def _gone_rules_now(self) -> dict:
        """Each rule the state of a VM the test deleted names, as the test's world holds it now (E8, DEL1): what
        `_freed_by_the_sweep` compares a write of the pass with. And, under `None`, the VMs Glorfindel holds as the
        pass begins (`_held()`, what the sweep reads, DEL1b): the VMs a narrowing may never free."""
        named = set().union(*(self._named_by_state(v) for v in self.deleted)) if self.deleted else set()
        rules = {(k, n): copy.deepcopy(self.fake.nsgs.get(k, {}).get("rules", {}).get(n)) for k, n in named}
        return {**rules, None: self._held()}

    def _freed_by_the_sweep(self, nsg: str, name: str, was: dict | None, held: set, ops: list) -> bool:
        """A write of a deleted VM's rule that only frees live VMs (DEL1, #1388): the orphan sweep narrowing it (A3,
        U1G) — what its own property demands (`orphan_sweep`, the teardown) and the table gives it (§3.3: « sa paire,
        par le balayage des orphelines »; E8: « hors du balayage des orphelines »). Read in the test's world, never
        in the code's marks (A0): a deny before and after the pass, nothing changed but its addresses on its side,
        fewer of them and not none, and every address taken away one a live NIC holds now behind that NSG (its own,
        or its subnet's) of a VM Glorfindel holds for nothing (outside `held`, `_held()` as the pass began) — a VM
        given the deleted VM's address, freed (DEL1b: never the held VM's address, a narrowing the wrong way). And
        the rule written once in the pass (`ops`: its writes and deletes in the test's journal since the pass
        began, DEL1b): E8 judged the pass's net effect, a faulty write then the narrowing read as the narrowing
        alone. Never the deleted VM's rule put back, widened, rewritten whole nor turned."""
        now = self.fake.nsgs.get(nsg, {}).get("rules", {}).get(name)
        if ops != ["rule.write"]:
            return False
        if not was or not now or (was["access"] or "").lower() != "deny" or (now["access"] or "").lower() != "deny":
            return False
        side = "destination" if (was["direction"] or "").lower() == "inbound" else "source"
        fields = (f"{side}_address_prefix", f"{side}_address_prefixes")

        def addresses(r: dict) -> set:
            return {v for v in [r.get(fields[0])] + list(r.get(fields[1]) or []) if v}

        def the_rest(r: dict) -> dict:
            return {f: v for f, v in r.items() if f not in fields}

        def governs(nic: dict) -> bool:
            return nsg in {key(g) for g in (nic["nsg"], self.fake.subnets[key(nic["subnet"])]["nsg"]) if g}

        before, after = addresses(was), addresses(now)
        freed = {ip for vm in self.live if key(vm) not in held for nic in self._nics(vm) if governs(nic)
                 for ip in nic["ips"]}
        return bool(after) and after < before and the_rest(was) == the_rest(now) and before - after <= freed

    def _deleted_vm_said(self, journal_at: int, gone_rules: dict):
        """E8 (RSM3b; docs/design/reaffirmation.md §3.3 and §3.5, the line « VM supprimée »; E8 in §5): a VM the test
        deleted (`deleted`), its isolation or its block of the attacker still recorded. After an unfaulted pass: its
        own card (`vm_gone`), said once — one card for each, whatever the passes —; nothing written of what its
        state names (but what a live VM's names too: a perimeter pair it shares; and what the orphan sweep narrows,
        written once in the pass, to free a live VM held for nothing given its address, `_freed_by_the_sweep`,
        DEL1, DEL1b); and once lifted — nothing recorded any more —, its card closed. The VM deleted read from the
        test's journal, never from the code's marks (A0); the cards from the store. `gone_rules`: each rule its
        state names, as the world held it before the pass, and the VMs held then (`_gone_rules_now`)."""
        from glorfindel.reassert_gone import GONE_TYPE
        if actions.unreadable_states():
            return                                   # what a state holds is unknown (SEC4b): nothing closes
        cards = [e for e in escalations.all_escalations() if e.get("escalation_type") == GONE_TYPE]
        shared = set().union(*(self._named_by_state(v) for v in self.live))
        ops: dict = {}                           # each rule's writes and deletes in the pass, in order (DEL1b)
        for e in self.fake.journal[journal_at:]:
            if e.get("op") in ("rule.write", "rule.delete"):
                ops.setdefault((e["nsg"], e["rule"]), []).append(e["op"])
        written = {w for w, o in ops.items() if "rule.write" in o}
        for vm in self.deleted:
            put = {w for w in written & (self._named_by_state(vm) - shared)
                   if not self._freed_by_the_sweep(*w, gone_rules.get(w), gone_rules.get(None) or set(), ops[w])}
            if (written & self._named_by_state(vm)) - put - shared:
                _note("a deleted VM's rule narrowed by the sweep, a live VM freed")
            assert not put, f"E8: the pass wrote {sorted(put)} for {vm}, deleted"
            block = next((b for b in actions._load_block_entries(vm) if b.get("ip") == ATTACKER), None)
            for ip, entry in (("", self._state(vm)), (ATTACKER, block)):
                mine = [e for e in cards if key(e.get("resource_id") or "") == key(vm)
                        and ((e.get("action_params") or {}).get("ip") or "") == ip]
                what = "block" if ip else "isolation"
                if entry is None:
                    assert not [e for e in mine if e.get("status") == "pending"], (
                        f"E8: the {what} of {vm}, deleted, lifted; its card « n'existe plus » still pending")
                    continue
                assert len(mine) <= 1, f"E8: the {what} of {vm}, deleted, said {len(mine)} times"
                if self._deleted_vm_due(vm, entry):
                    _note(f"a deleted VM's {what} said gone")
                    assert mine, f"E8: {vm} deleted, its {what} recorded; no card says the VM no longer exists"

    def _drains_said(self):
        """L4 (DRN1), after a pass: a drain its VM's state still says pending has a Run Command still
        running on Azure (the fake's own list, never the code's) and a card that says it waits; a
        card « coupure en attente » is of such a VM — or of one whose state file can't be read."""
        import json
        running = {key(r._vm["id"]) for r in self.fake.running}
        waiting = set()
        # Every VM the test made, deleted ones too: a VM deleted then made again under its id (its
        # pipeline) keeps the state of the one before — and its drain (`address_reused`).
        for vm in {key(v): v for v in self.vms}.values():
            if _is_busy(vm):
                continue
            drain = (self._state(vm) or {}).get("drain") or {}
            if drain.get("status") != "pending":
                continue
            waiting.add(key(vm))
            assert key(vm) in running, f"L4: the drain of {vm} ended on Azure, still pending after a pass"
            assert any(e.get("escalation_type") == "drain_pending" and key(e.get("resource_id") or "") == key(vm)
                       for e in escalations.pending()), f"L4: the drain of {vm} still runs on Azure, unsaid"
        for e in escalations.pending():
            vm = key(e.get("resource_id") or "")
            if e.get("escalation_type") != "drain_pending" or vm in waiting or any(
                    _is_busy(v) for v in self.vms if key(v) == vm):
                continue
            unreadable = False
            for f in (actions._ISOLATION_STATE_DIR.glob("*.json") if actions._ISOLATION_STATE_DIR.exists() else []):
                try:
                    json.loads(f.read_text())
                except ValueError:
                    unreadable = True
            assert unreadable, f"L4: a card says the drain of {vm} waits, none does"

    @rule(data=st.data())
    def guest_agent_held(self, data):
        """DRN1: the guest agent held (under the quarantine, 09/11: 302 s) — a Run Command asked now
        runs on past the drain's first wait; or no longer held."""
        self.fake.hold_run_commands = data.draw(st.booleans(), label="held")

    @rule(data=st.data())
    def run_commands_end(self, data):
        """Every Run Command held running ends on Azure: succeeded, or failed (the agent gave up)."""
        from azure.core.exceptions import HttpResponseError
        from .fake_azure import _error
        failed = data.draw(st.booleans(), label="failed")
        self.fake.end_run_commands(_error(HttpResponseError, 409, "(Conflict) VM agent") if failed else None)

    def _block_cards_true(self, cards_before: set, journal_at: int):
        """I3 for what the reassertion's block cards say (RB1), NIC by NIC, on the NICs a
        card names (all of the VM's when it names none), on the cards this pass made:
        "reposé une fois" or "reste bloquée" means the attacker is cut off from them;
        "n'est plus bloquée" is never said of a NIC our perimeter block, intact on its
        subnet, cuts off on every port — but one this pass wrote that perimeter for, a card
        said before the write (another VM's entry put it back: true when it was written;
        not a re-application's card, said after its own re-read). Judged from the world and
        the fake's journal, never from the verification the code ran."""
        import re
        bare = "glorfindel-block-" + ATTACKER.replace(".", "-")
        written = {e["nsg"] for e in self.fake.journal[journal_at:]
                   if e.get("op") == "rule.write" and (e.get("rule") in (bare, f"{bare}-out")
                                                       or _perimeter_list(e.get("rule")))}
        for e in escalations.pending():
            if (e["id"] in cards_before or e.get("action") != "block_suspicious_ip"
                    or not (e.get("signal_id") or "").startswith("reassert-")):
                continue
            vm = next((v for v in self.live if key(v) == key(e.get("resource_id") or "")), None)
            if vm is None:
                continue
            reason = e.get("reason") or ""
            entry = next((b for b in actions._load_block_entries(vm) if b.get("ip") == ATTACKER), {})
            nics = [n["id"].rsplit("/", 1)[-1] for n in self._nics(vm)]

            def named(claim: str) -> list[str]:
                m = re.search(re.escape(claim) + r" (?:sur|on) ([^;.(]+?)(?: par | by |[;.(]|$)", reason)
                return [n for n in nics if m and n in [x.strip() for x in m.group(1).split(",")]]
            held = (nics if any(w in reason for w in _PUT_BACK_BLOCK) else []) + \
                ((named(_said(reason, _HELD)) or nics) if _said(reason, _HELD) else [])
            reached = {f[0] for f in self._attacker_flows(vm, entry.get("threat_port"))} & set(held)
            assert not reached, (
                f"I3: the reassertion said the block on {vm} holds ({reason[:100]}…), {ATTACKER} reaches "
                f"{sorted(reached)}")
            if _said(reason, _OPEN):
                said = named(_said(reason, _OPEN))
                cut = [n for n in (said or nics) if self._perimeter_cuts(vm, n, entry.get("threat_port"))
                       and (any(w in reason for w in _REWRITTEN) or key(self._subnet_nsg_of(vm, n) or "") not in written)]
                assert not cut if said else len(cut) < len(nics), (
                    f"I3: the reassertion said {ATTACKER} no longer blocked on {vm} ({said}); "
                    "our perimeter block still cuts it off")
            if "ne couvre pas" in reason or "does not cover" in reason:
                # « Not covered … the IP reaches them » (a perimeter block alone, L1Qs): never of a
                # NIC our perimeter on its own subnet — another VM's entry's — cuts off, but one
                # this pass wrote that perimeter for (the card said before the write, as above).
                m = re.search(r"(?:ne couvre pas|does not cover) (.+?) (?:de|of) ", reason)
                said = [n for n in nics if m and n in [x.strip() for x in m.group(1).split(",")]]
                cut = [n for n in said if self._perimeter_cuts(vm, n, entry.get("threat_port"))
                       and key(self._subnet_nsg_of(vm, n) or "") not in written]
                assert not cut, (
                    f"I3: the reassertion said {ATTACKER} reaches {cut} of {vm}, off its perimeter; "
                    "our perimeter block on their subnet cuts them off")

    def _ours_on(self, vm: str, nic: str) -> bool:
        """A rule named ours (`glorfindel-…`, whatever it became) on the NIC's NSG or its subnet's: the fake's rules."""
        n = next(x for x in self._nics(vm) if x["id"].rsplit("/", 1)[-1] == nic)
        return any(name.lower().startswith("glorfindel-") for g in {n["nsg"], self._subnet_nsg_of(vm, nic)} if g
                   for name in self.fake.nsgs.get(key(g), {}).get("rules", {}))

    def _subnet_nsg_of(self, vm: str, nic: str) -> str | None:
        n = next(x for x in self._nics(vm) if x["id"].rsplit("/", 1)[-1] == nic)
        return self.fake.subnets[key(n["subnet"])]["nsg"]

    def _perimeter_cuts(self, vm: str, nic: str, port: int | None = None) -> bool:
        """Our perimeter block, intact on this NIC's subnet, cuts the attacker off it alone —
        what nothing else of ours does. Not when a customer's allow by service tag precedes it on that NSG
        (`_tag_before_perimeter`, ISO4): the code can't resolve a tag and says « may be passed », the side of
        prudence — true or not of the attacker's address on the fake, a card « no longer blocked » or « the
        IP reaches them » is then no lie. The other side (said held, the attacker through) stays strict.
        `port`: the operation's (the block's threat port), None every port."""
        return bool(self._behind_our_perimeter(vm, nic) and not self._perimeter_only(vm, nic)
                    and self._perimeter_only(vm, nic, keep=False)
                    and not self._tag_before_perimeter(vm, nic, port))

    def _tag_before_perimeter(self, vm: str, nic: str, port: int | None = None) -> bool:
        """A customer's allow before one of our perimeter denies, on the NIC's subnet NSG, in its direction, where
        only the tag's membership is unknown (ISO4b) — facts of the fake's rules, the NIC and the operation's port
        (A0), never a mark of the code:
        - the attacker's side names a service tag — not `VirtualNetwork` (the VNets' spaces are read), `Internet`,
          `*`, an address, nor a platform tag (Azure's load balancer, DNS, IMDS: never an attacker);
        - the card's side holds one of the NIC's addresses (a prefix covering it, `*`, a group the NIC carries);
        - the operation's port is among the allow's (`port` None: every port; outbound, any: the VM reaches the
          attacker on every port, as the code reads it)."""
        bare = "glorfindel-block-" + ATTACKER.replace(".", "-")
        g = self._subnet_nsg_of(vm, nic)
        n = next(x for x in self._nics(vm) if x["id"].rsplit("/", 1)[-1] == nic)
        return _tag_before(self.fake, n, port, [g], lambda name, deny, holds: name in (bare, f"{bare}-out")
                           or _perimeter_list(name))

    def _tag_before_block(self, vm: str, nic: str, port: int | None = None) -> bool:
        """The same, for the VM's own block (ISO4b's review: its NIC branch): a customer's allow by tag before one
        of our denies of the attacker that holds one of the NIC's addresses — on the NIC's NSG, or its subnet's
        where the block moved —, the perimeter's pair left out (`_tag_before_perimeter`)."""
        bare = "glorfindel-block-" + ATTACKER.replace(".", "-")
        n = next(x for x in self._nics(vm) if x["id"].rsplit("/", 1)[-1] == nic)

        def ours(name: str, deny: dict, holds) -> bool:
            return ((name.startswith(bare) and name not in (bare, f"{bare}-out") or _grouped_holds(name, deny))
                    and deny["access"].lower() == "deny" and holds(deny))
        return _tag_before(self.fake, n, port, [n["nsg"], self._subnet_nsg_of(vm, nic)], ours)

    def _perimeter_only(self, vm: str, nic: str, keep: bool = True) -> frozenset:
        """The attacker's flows to the NIC with none of Glorfindel's denies but the perimeter
        block (keep), or none at all: what the perimeter alone cuts off is the difference —
        an isolation or the VM's own block don't count for it. A rule of ours someone turned
        into an allow stays: it is theirs now. The subnet's NSG alone, the NICs' own left
        out: a perimeter an allow passes before, on its NSG, is bypassed — the code's model
        of precedence, one NSG at a time (a NIC's own NSG that happens to close the port as
        well is no reason for the card to say the perimeter blocks). Every way to and from
        the attacker, by port and protocol (`ATTACKER_WAYS`, I3X): « on every port » read on
        the probes alone, a deny of ours narrowed to 22 or turned to UDP, then into an allow,
        let the VM reach the attacker out of their sight — the card that said so was judged
        false."""
        bare = "glorfindel-block-" + ATTACKER.replace(".", "-")
        mine = {bare, f"{bare}-out"} if keep else set()
        world = self._world()
        world = {**world, "nics": {k: {**n, "nsg": None} for k, n in world["nics"].items()}, "nsgs": {k: {**g, "rules": {
            n: r for n, r in g["rules"].items()
            if not n.startswith("glorfindel-") or n in mine or (keep and _perimeter_list(n))
            or r["access"].lower() != "deny"}}
            for k, g in world["nsgs"].items()}}
        return frozenset(f for f in open_flows(world, vm, ATTACKER_WAYS) if f[3] == ATTACKER and f[0] == nic)

    def _behind_our_perimeter(self, vm: str, nic: str) -> bool:
        """The NIC sits on a subnet whose NSG carries our perimeter block of the attacker as
        Glorfindel writes it (the test's own restatement of its shape) — the NSG's list once grouped (BLK2b3:
        the attacker its only address in the machine, written as one prefix)."""
        shape = {"inbound": (ATTACKER, "*"), "outbound": ("*", ATTACKER)}
        g = self._subnet_nsg_of(vm, nic)
        bare, out = _perimeter_names(g)
        rules = self.fake.nsgs.get(key(g), {}).get("rules", {}) if g else {}
        for name, direction in ((bare, "inbound"), (out, "outbound")):
            r = rules.get(name)
            if (r is None or r["access"].lower() != "deny" or r["direction"].lower() != direction
                    or str(r.get("protocol") or "*").lower() not in ("*", "any")
                    or r.get("destination_port_range") not in ("*", None) or r.get("destination_port_ranges")
                    # every source port too (ISO5): narrowed to some, it no longer cuts the attacker off
                    or r.get("source_port_range") not in ("*", None) or r.get("source_port_ranges")
                    or (r.get("source_address_prefix"), r.get("destination_address_prefix")) != shape[direction]
                    or r.get("source_address_prefixes") or r.get("destination_address_prefixes")):
                return False
        return True

    @rule(data=st.data())
    def reset_from_azure(self, data):
        """`glorfindel reset --from-azure`: Azure as the source of truth."""
        vm, rid, fault = self._draw(data)
        flows, states = self._before()
        consistent, state = self._consistent(vm), self._state(vm)
        self.releasing.add(vm)
        writes = len(self.fake.journal)
        out, err = self._run(fault, lambda: self.connector.sweep_vm_rules(rid), "reset --from-azure")
        if (out or {}).get("status") == "swept" or (err is not None and len(self.fake.journal) == writes):
            self.releasing.discard(vm)
        if err is None and consistent:
            # I8/I11: swept or not, the state says what Azure has — a partial reset marks
            # what it couldn't finish, so the reassertion doesn't put back the rest.
            assert self._consistent(vm), f"I8: reset --from-azure left {vm} with a state that isn't Azure's"
        if out and out.get("status") == "swept":
            # Its own rules named for a NIC of the VM, left on an NSG it read, count as for the release (INV2).
            self._operator_takes_off_the_other_nics_older(vm, out, state)     # N1228d
            assert self._released(vm, own=True), f"I3: reset --from-azure said swept, {vm} is not back to its design"
        self._kept_said(vm, out, fault, "reset --from-azure", *_LIFTS["reset"])
        self._others_unchanged(vm, flows, states, perimeter="lift")

    @rule(data=st.data())
    def another_subscription(self, data):
        """A VM of another subscription, same group and name as one of ours — Log
        Analytics can be shared across subscriptions. The clients act in this one: any
        action would land on the homonym. Refused, nothing written (I12)."""
        vm = data.draw(st.sampled_from(self.live), label="vm")
        rid = vm.replace("/subscriptions/s/", "/subscriptions/s2/")
        kind = data.draw(st.sampled_from(["isolate", "release", "block", "unblock", "reset",
                                          "verify_isolation", "verify_release", "verify_block"]), label="operation")
        c = self.connector
        fn = {"isolate": lambda: c.isolate_vm(rid), "release": lambda: c.release_isolation(rid),
              "block": lambda: c.block_suspicious_ip(ATTACKER, rid, scope="vm", threat_port=22),
              "unblock": lambda: c.unblock_ip(ATTACKER, rid), "reset": lambda: c.sweep_vm_rules(rid),
              "verify_isolation": lambda: c.verify_isolation(rid), "verify_release": lambda: c.verify_release(rid),
              "verify_block": lambda: c.verify_block_ip(ATTACKER, rid)}[kind]
        azure, state, blocks = self.fake.snapshot(), self._state(vm), actions._load_block_entries(vm)
        out, err = self._run(None, fn, f"another subscription: {kind}")
        assert isinstance(err, actions.WrongSubscriptionError), (
            f"I12: {kind} on a VM of another subscription was not refused: {out or err!r}")
        assert self.fake.snapshot() == azure, f"I12: {kind} on another subscription wrote to Azure"
        assert self._state(vm) == state and actions._load_block_entries(vm) == blocks, (
            f"I12: {kind} on another subscription changed a local state")

    # ── two operations at once (L27) ────────────────────────────────────────────

    def _block_held(self, vm: str) -> bool:
        """L1's exemption for a block: an unblock the test began and didn't see finish (`unblocking`), or an
        operation it saw cut off or partial — a block, an unblock, a reset —, after it wrote the VM's entry,
        since the block was last written whole or lifted (`block_held`, RSM2b). Never the code's marks
        (`partial`, `unblock_failed`, `unblocking_at`): they held a block written again for ever, unchecked
        (seed 777 at 2 000, L2C; L1B), and one set by a defect would silence L1 for that block (E3, A0)."""
        return vm in self.unblocking or key(vm) in self.block_held

    def _consistent(self, vm: str) -> bool:
        """The local state says what Azure has: an isolation on Azure is in the state and
        a state that claims one has it (unless it says it is partial or in progress), a
        block likewise. Not what sits on the own NSG of an untied NIC (_untied, I8F)."""
        st = self._state(vm)
        held = bool(st and (st.get("partial") or st.get("release_failed") or st.get("releasing_at")))
        if bool(self._footprint(vm, self._untied(vm))) != (st is not None) and not (held and st is not None):
            return False
        rules = [r for r in self._block_rules_for(vm, own=True) if not self._perimeter_rule(r)]
        # An entry holds the VM's placements, and the perimeter rule too when the same
        # IP was also blocked subnet-wide (one entry per IP).
        every = actions._load_block_entries(vm)
        entries = [e for e in every if e.get("placements") or e.get("scoped", True) is not False]
        # Held, read on every entry (I11, the night of 27/11, seed 264378056): an unblock that leaves an
        # older version's rule nothing proves the VM's — said « laissée » with its command (SEC-H) — keeps
        # the entry of a perimeter block with no placement left, partial, the rule in `unblock_failed`.
        # Read on the placements' entries alone, that state was « not Azure's », serial or at once.
        held = any(e.get("partial") or e.get("unblock_failed") or e.get("unblocking_at") for e in every)
        return bool(rules) == bool(entries) or held

    def _concurrent_op(self, data, n: int, vm: str | None = None, kind: str | None = None):
        vm = vm or data.draw(st.sampled_from(self.live), label=f"vm {n}")
        kind = kind or data.draw(st.sampled_from(["isolate", "release", "block", "unblock", "reassert", "reset"]),
                                 label=f"operation {n}")
        c = self.connector
        fn = {"isolate": lambda: c.isolate_vm(vm),
              "release": lambda: c.release_isolation(vm),
              "block": lambda: c.block_suspicious_ip(ATTACKER, vm, scope="vm", threat_port=22),
              "unblock": lambda: c.unblock_ip(ATTACKER, vm),
              "reassert": lambda: reassert.reassert_active(c, None),
              "reset": lambda: c.sweep_vm_rules(vm)}[kind]
        return vm, kind, fn

    @rule(data=st.data())
    def concurrently(self, data):
        """Two writers at once — a release in the War Room while the watch reasserts, a
        block from the CLI during an isolation — interleaved call by call. Whatever the
        order, the VMs end as one operation after the other would leave them."""
        first = self._concurrent_op(data, 1)
        # Mostly on the same VM: that is where the lock matters.
        same = data.draw(st.integers(0, 3), label="other vm") != 0
        second = self._concurrent_op(data, 2, first[0] if same else None)
        _CURRENT.mode = data.draw(st.sampled_from(["human_only", "non_disruptive"]), label="mode")
        self._race(data, first, second)

    _RACES = [("release", "reassert"), ("isolate", "release"), ("release", "release"),
              ("block", "unblock"), ("unblock", "reassert"), ("release", "reset")]

    @rule(data=st.data())
    def race(self, data):
        """The races that matter, from the state where they happen: the VM isolated and
        its attacker blocked, then two of the writers that can meet on it."""
        vm = data.draw(st.sampled_from(self.live), label="vm")
        self._isolate(vm, vm, None)
        self._block(vm, vm, None, 22)
        one, two = data.draw(st.sampled_from(self._RACES), label="race")
        _CURRENT.mode = "non_disruptive"
        self._race(data, self._concurrent_op(data, 1, vm, one), self._concurrent_op(data, 2, vm, two))

    def _blocks_held(self) -> dict:
        return {vm: block_rules(self, vm, at_ack=True) for vm in self.live}

    def _passed_in_a_race(self, before: dict, writes: int):
        """A reassertion played beside another operation is Glorfindel's last pass too, what it read unknown to the
        test (N1228a, the review of #2210). Of what the pass before left intact (`passed_hold`), only what it can
        only have read intact stays: a rule intact before and after the two, that nothing wrote meanwhile (the
        fake's journal from `writes`). Never a rule more than before. Not emptied: an acknowledged episode would
        then end on a rule intact all along, as in N1228a."""
        written = {(e.get("nsg"), e.get("rule")) for e in self.fake.journal[writes:]}
        after = self._blocks_held()
        self.passed_hold = {vm: {k: state for k, state in hold.items() if state == INTACT and k not in written
                                 and before.get(vm, {}).get(k) == after.get(vm, {}).get(k) == INTACT}
                            for vm, hold in getattr(self, "passed_hold", {}).items()}

    def _race(self, data, first, second):
        # A seed, not a list: Hypothesis keeps drawn lists short, and an empty one ran
        # the two operations one after the other.
        order = data.draw(st.integers(0, 2**32 - 1), label="interleaving")
        involved = {first[0], second[0]}
        consistent = {vm: self._consistent(vm) for vm in involved}
        flows, states = self._before()
        self.chaos.arm(None)
        held = self._blocks_held() if "reassert" in (first[1], second[1]) else None
        under_way = set(self.releasing)
        for vm, kind, _ in (first, second):
            if kind in ("release", "reset"):
                self.releasing.add(vm)
        writes = len(self.fake.journal)
        sched = _CURRENT.scheduler = _Scheduler(order)
        self.race_notes = []
        try:
            results = sched.run([("op-1", first[2]), ("op-2", second[2])])
        finally:
            _CURRENT.scheduler = None
            self.hung = sched.hung
            notes, self.race_notes = self.race_notes, None
            # The holds (RSM2b): their order against each other is the locks', unknown to the test — what
            # ended whole first, then what was cut off or partial. The safe way: a hold either left stands.
            for note in sorted(notes, key=lambda n: _whole(n[0], n[2], n[3], n[5]), reverse=True):
                self._held_by(*note)
        if held is not None:
            self._passed_in_a_race(held, writes)
        _refused_lifts_started_nothing(self.releasing, (("op-1", first), ("op-2", second)), results, under_way,
                                       _writers(self.fake.journal, writes, sched))
        # The journal: a release that ended released, or an isolation that ended
        # isolated (the operator's call — its order against the release is unknown).
        for name, (vm, kind, _) in (("op-1", first), ("op-2", second)):
            status = ((results.get(name) or (None, None))[0] or {})
            status = status.get("status") if isinstance(status, dict) else None
            if (kind, status) in (("release", "released"), ("reset", "swept"), ("isolate", "isolated")):
                self.releasing.discard(vm)
        errors = [e for _, e in results.values() if e is not None]
        for name, (out, err) in sorted(results.items()):
            kind = (first if name == "op-1" else second)[1]
            _note(f"concurrently {kind}: " + (type(err).__name__ if err else str((out or {}).get("status", "ok"))
                                               if not isinstance(out, list) else "ok"))
        # I4C: what each kept is never a success — said in words only when alone (_kept_said).
        for name, (vm, kind, _) in (("op-1", first), ("op-2", second)):
            if kind in _LIFTS and vm in self.live:
                self._kept_said(vm, (results.get(name) or (None, None))[0], "two at once", kind, *_LIFTS[kind])
        if not errors:
            for vm in involved:
                if consistent[vm]:
                    assert self._consistent(vm), (
                        f"I11: {first[1]} and {second[1]} at once left {vm} with a state that isn't Azure's")
        # A perimeter block lives in a VM's entry: unblocking or resetting that VM lifts
        # it for its whole subnet — the attacker's flows only, as in the serial rules.
        perimeter = bool({first[1], second[1]} & {"block", "unblock", "reset"})
        strip = (lambda fl: frozenset(f for f in fl if f[3] != ATTACKER)) if perimeter else (lambda fl: fl)
        after = self._flows()
        for other in self.live:
            if other not in involved and "reassert" not in {first[1], second[1]}:
                if perimeter:
                    # Lifted, a perimeter opens the attacker's flows; none of these cuts one (I4B).
                    self._attacker_never_cut(other, flows[other], after[other], "I4: two operations elsewhere",
                                             flows[("own", other)] - flows[other])
                self._only_sealed(other, strip(flows[other]), strip(after[other]), "I4: two operations elsewhere",
                                  flows[("own", other)] - flows[other])
        # The reassertion acts on every VM it has a state for, never on its drawn one, and
        # deletes no rule outside our quarantine NSG: only the other operation's VM acts.
        self._old_isolations_kept({vm for vm, kind, _ in (first, second) if kind != "reassert"},
                                  f"I4: {first[1]} and {second[1]} at once")
        self._claims_after_a_change()

    # ── the customer's world moving ─────────────────────────────────────────────

    def _customer_nsgs(self) -> list[str]:
        return sorted(k for k in self.design["nsgs"] if k in self.fake.nsgs)

    def _both(self, nsg: str):
        return self.fake.nsgs[nsg]["rules"], self.design["nsgs"][nsg]["rules"]

    @rule(data=st.data())
    def customer_adds_rule(self, data):
        self._customer_adds_rule(data)
        self._claims_after_a_change()

    def _customer_adds_rule(self, data):
        """An allow (or a deny) added by the customer — before Glorfindel's denies, often."""
        nsgs = self._customer_nsgs()
        if not nsgs:
            return
        nsg = data.draw(st.sampled_from(nsgs), label="nsg")
        tpl_name = data.draw(st.sampled_from(sorted(_TEMPLATES)), label="template")
        prio = data.draw(st.sampled_from([100, 101, 102, 140, 2000]), label="priority")
        live, design = self._both(nsg)
        name = f"{tpl_name}-{prio}"
        rec = _rule_record(_rule(name, prio, _TEMPLATES[tpl_name]))
        try:
            FakeAzure._put_rule(self.fake.nsgs[nsg], rec)        # refused on a priority taken
        except Exception:
            _note("customer: rule refused (priority taken)")
            return
        design[name.lower()] = dict(rec)

    @rule(data=st.data())
    def customer_edits_rule(self, data):
        self._customer_edits_rule(data)
        self._claims_after_a_change()

    def _customer_edits_rule(self, data):
        """A customer rule narrowed or widened: another source, another port."""
        nsgs = [n for n in self._customer_nsgs() if self._both(n)[1]]
        if not nsgs:
            return
        nsg = data.draw(st.sampled_from(nsgs), label="nsg")
        live, design = self._both(nsg)
        name = data.draw(st.sampled_from(sorted(design)), label="rule")
        change = data.draw(st.sampled_from([("source_address_prefix", "10.9.0.0/16"),
                                            ("source_address_prefix", "*"),
                                            ("destination_port_range", "443"),
                                            ("destination_port_range", "*")]), label="change")
        for rules in (live, design):
            if name in rules:
                rules[name][change[0]] = change[1]

    @rule(data=st.data())
    def customer_removes_rule(self, data):
        self._customer_removes_rule(data)
        self._claims_after_a_change()

    def _customer_removes_rule(self, data):
        nsgs = [n for n in self._customer_nsgs() if self._both(n)[1]]
        if not nsgs:
            return
        nsg = data.draw(st.sampled_from(nsgs), label="nsg")
        live, design = self._both(nsg)
        name = data.draw(st.sampled_from(sorted(design)), label="rule")
        live.pop(name, None)
        design.pop(name, None)

    @rule(data=st.data())
    def customer_deletes_nsg(self, data):
        """An NSG that governs nothing any more — its NIC is in quarantine — looks
        unused, and is cleaned up. Azure refuses while it is attached."""
        nsgs = self._customer_nsgs()
        if nsgs and self.fake.delete_nsg(self.fake.nsgs[data.draw(st.sampled_from(nsgs), label="nsg")]["id"]):
            _note("customer: NSG deleted")

    @rule(data=st.data())
    def customer_changes_subnet_nsg(self, data):
        self._customer_changes_subnet_nsg(data)
        self._claims_after_a_change()

    def _customer_changes_subnet_nsg(self, data):
        """E7 (RSM2a): the customer takes a subnet's NSG off it, puts another of its own in its place (its
        rules, never ours), or puts back the one it took off. What lay on the NSG taken off — a perimeter
        pair, a NIC's placement on its subnet — governs nothing there any more: gone (§2.3). The design
        follows the customer (I1, I2)."""
        from .fake_azure import nsg_id
        k = data.draw(st.sampled_from(sorted(self.fake.subnets)), label="subnet")
        how = data.draw(st.sampled_from(["off", "replaced", "back"]), label="subnet nsg")
        s, was = self.fake.subnets[k], getattr(self, "subnet_nsg_was", {})
        if how == "back":
            new = was.get(k)
            if not new or key(new) not in self.fake.nsgs or key(s["nsg"] or "") == key(new):
                return
        elif s["nsg"] is None:
            return
        elif how == "off":
            new = None
        else:
            old = self.fake.nsgs[key(s["nsg"])]
            rg, name = old["id"].split("/")[4], f'{old["id"].rsplit("/", 1)[-1]}-b'
            new = nsg_id(rg, name)
            if key(new) in self.fake.nsgs:
                return
            self.fake.add_nsg(rg, name, location=old["location"])
            self.fake.nsgs[key(new)]["rules"] = copy.deepcopy(self.design["nsgs"][key(old["id"])]["rules"])
            self.design["nsgs"][key(new)] = copy.deepcopy(self.fake.nsgs[key(new)])
        if s["nsg"]:
            self.subnet_nsg_was = {**was, k: s["nsg"]}
            # Every NSG ever taken off a subnet, never overwritten (`_loose`): the slot
            # above is the one « back » puts back — an « off » after a « replaced » forgot the first.
            self.subnet_nsgs_off = {**getattr(self, "subnet_nsgs_off", {}), key(s["nsg"]): s["nsg"]}
        s["nsg"] = self.design["subnets"][k]["nsg"] = new
        _note(f"customer: a subnet's NSG {how}")

    @rule(data=st.data())
    def customer_changes_ip(self, data):
        self._customer_changes_ip(data)
        self._claims_after_a_change()

    def _customer_changes_ip(self, data):
        nic = data.draw(st.sampled_from(sorted(k for k in self.fake.nics if k in self.design["nics"])), label="nic")
        ips = self.fake.nics[nic]["ips"]
        at = data.draw(st.integers(0, len(ips) - 1), label="which")
        # Dynamic (Azure: the lowest free address — often one a deleted VM had) or static.
        new = self._free_ip(ips[0].rsplit(".", 1)[0],
                            data.draw(st.sampled_from([4, 20]), label="from"))
        for n in (self.fake.nics[nic], self.design["nics"][nic]):
            n["ips"][at] = new

    @rule(data=st.data())
    def customer_sets_policy(self, data):
        nic = data.draw(st.sampled_from(sorted(self.fake.nics)), label="nic")
        self.fake.nics[nic]["policy"] = data.draw(st.booleans(), label="policy")

    @rule(data=st.data())
    def terraform_apply(self, data):
        self._terraform_apply(data)
        self._claims_after_a_change()

    def _terraform_apply(self, data):
        """An NSG with inline rules: `apply` removes every rule absent from the code."""
        nsgs = self._customer_nsgs()
        if not nsgs:
            return
        rules = self.fake.nsgs[data.draw(st.sampled_from(nsgs), label="nsg")]["rules"]
        for name in [n for n in rules if n.startswith("glorfindel-")]:
            del rules[name]

    @rule(data=st.data())
    def redeploy_nic(self, data):
        self._redeploy_nic(data)
        self._claims_after_a_change()

    def _redeploy_nic(self, data):
        """A Bicep/ARM redeploy of the NIC puts the designed NSG back."""
        nic = data.draw(st.sampled_from(sorted(self.fake.nics)), label="nic")
        n = self.fake.nics[nic]
        if n["design_nsg"] is None or key(n["design_nsg"]) in self.fake.nsgs:
            n["nsg"] = n["design_nsg"]

    @rule(data=st.data())
    def create_vm(self, data):
        """A new VM: one NIC, the lowest free address of its subnet (Azure's dynamic
        allocation hands out a deleted VM's address first), no NSG of its own, the tier
        NSG, or the NSG of another NIC. Never an id a VM had before."""
        self._create_vm(data, data.draw(st.sampled_from([_HUB, _EDGE]), label="region"))

    @rule(data=st.data())
    def address_reused(self, data):
        """How a rule becomes an orphan that cuts a VM off (U1, V-1 — rare in the drawn
        sequences, found at 5 000): a VM blocked or isolated, deleted with its state or
        after losing it, and a new VM given its address; the posture pass may follow."""
        if len(self.live) <= 2 or len(self.vms) >= len(_VMS) + 3:
            return
        vm, rid, fault = self._draw(data)
        if data.draw(st.booleans(), label="isolate"):
            self._isolate(vm, rid, fault)
        else:
            self._block(vm, rid, fault, data.draw(st.sampled_from([22, None]), label="threat_port"))
        if data.draw(st.booleans(), label="lose its state"):
            self._lose_state(vm)
        nic = self.fake.nics[key(self.fake.vms[key(vm)]["nics"][0])]
        self._delete_vm(vm)
        self._create_vm(data, nic["location"], reuse_nsg=nic["design_nsg"])
        if data.draw(st.booleans(), label="posture pass"):
            self.orphan_sweep(data)

    @rule(data=st.data())
    def deleted_unknown_then_released(self, data):
        """R-C07 made common (ISO22b; never met in 500 sequences before): a VM isolated, its state lost
        (a crash, a home wiped), deleted with its NICs, then released — the rules its isolation left
        on an NSG another VM shares, no record naming its NICs: taken off by their mark, or said
        (_gone_marked_said)."""
        if len(self.live) <= 2:
            return
        vm, rid, fault = self._draw(data)
        self._isolate(vm, rid, fault)
        self._lose_state(vm)
        self._delete_vm(vm)
        self._release(vm, rid, data.draw(_FAULTS, label="release fault"))

    def _create_vm(self, data, loc: str, reuse_nsg: str | None = None, subnet: str | None = None):
        """reuse_nsg: the NSG of a deleted VM's NIC, offered too — a VM recreated by its
        pipeline gets the NSG its predecessor had (the NSG outlives the VM). subnet: another
        subnet of the region than its first (I4P: a NIC's NSG shared across two subnets)."""
        if len(self.vms) >= len(_VMS) + 3:
            return
        rg = data.draw(st.sampled_from(["rg-app1", "rg-app2", "rg-new"]), label="rg")
        name = data.draw(st.sampled_from(["web", "api", "batch"]), label="name")
        nic_name = f"{name}-nic-{len(self.vms)}"
        if key(vm_id(rg, name)) in {key(v) for v in self.vms} or key(nic_id(rg, nic_name)) in self.fake.nics:
            return
        subnet = subnet or next(s["id"] for s in self.fake.subnets.values()
                                if (s["id"].split("/")[4] == "rg-net") == (loc == _HUB))
        nsgs = [None] + sorted({n["design_nsg"] for n in self.fake.nics.values()
                               if n["design_nsg"] and n["location"] == loc and key(n["design_nsg"]) in self.fake.nsgs}
                               | ({reuse_nsg} if reuse_nsg and key(reuse_nsg) in self.fake.nsgs else set()))
        own = data.draw(st.sampled_from(nsgs), label="nsg")
        ip = self._free_ip("10.0.0" if loc == _HUB else "10.1.0", 4)
        vm = self.fake.add_vm(rg, name, [{"rg": rg, "name": nic_name, "ips": [ip], "subnet": subnet,
                                          "nsg": own, "policy": False, "location": loc}],
                              os_type=data.draw(st.sampled_from(["Linux", "Windows"]), label="os"))
        self.vms.append(vm)
        self.design["vms"][key(vm)] = copy.deepcopy(self.fake.vms[key(vm)])
        self.design["nics"][key(nic_id(rg, nic_name))] = copy.deepcopy(self.fake.nics[key(nic_id(rg, nic_name))])
        _note(f"created {name} in {rg} at {ip}")

    def _free_ip(self, base: str, start: int) -> str:
        used = {ip for n in self.fake.nics.values() for ip in n["ips"]}
        return next(f"{base}.{i}" for i in range(start, 250) if f"{base}.{i}" not in used)

    @rule(data=st.data())
    def delete_vm(self, data):
        """The VM is deleted with its NICs (the subnet and the NSGs stay)."""
        if len(self.live) <= 2:
            return
        self._delete_vm(data.draw(st.sampled_from(self.live), label="vm"))

    def _delete_vm(self, vm: str):
        nics = self.fake.vms.pop(key(vm))["nics"]
        for n in nics:
            self.fake.nics.pop(key(n))
            self.design["nics"].pop(key(n))
        self.design["vms"].pop(key(vm))
        self.deleted[vm] = nics

    # ── someone else touching what is Glorfindel's ──────────────────────────────

    @rule(data=st.data())
    def strip_quarantine_nsg(self, data):
        self._strip_quarantine_nsg(data)
        self._claims_after_a_change()

    def _quarantine_intact(self, nsg_key: str) -> bool:
        """Our quarantine NSG still denies everything, in and out — by the test's own
        reading of its rules, not the code's: every protocol too (a deny turned to Udp
        lets TCP reach Azure's default AllowVnetInBound, I1F)."""
        rules = self.fake.nsgs.get(nsg_key, {}).get("rules", {})

        def denies_all(direction):
            first = sorted((r for r in rules.values() if r["direction"].lower() == direction),
                           key=lambda r: r["priority"])
            for r in first:
                if r["access"].lower() == "allow" and r["name"] != "glorfindel-quarantine-forensic-in":
                    return False
                if (r["access"].lower() == "deny" and r.get("source_address_prefix") == "*"
                        and (r.get("protocol") or "*").lower() in ("*", "any")
                        and r.get("destination_address_prefix") == "*"
                        and r.get("destination_port_range") in ("*", None) and not r.get("destination_port_ranges")
                        # every source port, no group on a side (ISO5)
                        and r.get("source_port_range") in ("*", None) and not r.get("source_port_ranges")
                        and not r.get("source_application_security_groups")
                        and not r.get("destination_application_security_groups")):
                    return True
            return False
        return denies_all("inbound") and denies_all("outbound")

    def _foreign_open(self, vm: str) -> set:
        """NICs of the VM on a quarantine NSG someone else has altered: whatever they let
        through is that someone's doing, until Glorfindel repairs it or says so (L2).
        Someone else: the test's journal (`altered`), not the rules as they read."""
        return {n["id"].rsplit("/", 1)[-1] for n in self._nics(vm)
                if n["nsg"] and actions._is_quarantine_nsg(n["nsg"]) and key(n["nsg"]) in self.altered
                and not self._quarantine_intact(key(n["nsg"]))}

    def _strip_quarantine_nsg(self, data):
        """Someone deletes the deny rules of Glorfindel's own quarantine NSG."""
        ours = sorted(k for k, n in self.fake.nsgs.items() if n["tags"].get("managed-by") == "glorfindel")
        if ours:
            nsg = data.draw(st.sampled_from(ours), label="quarantine")
            self.altered.add(nsg)
            rules = self.fake.nsgs[nsg]["rules"]
            for name in ("glorfindel-quarantine-deny-in", "glorfindel-quarantine-deny-out"):
                rules.pop(name, None)

    @rule(data=st.data())
    def someone_detaches_the_quarantine(self, data):
        """Someone takes our quarantine NSG off a NIC and leaves it with none (the
        portal, a script): not the customer's design, not Glorfindel's doing."""
        nics = sorted(k for k, n in self.fake.nics.items() if n["nsg"] and actions._is_quarantine_nsg(n["nsg"]))
        if nics:
            nic = data.draw(st.sampled_from(nics), label="nic")
            self.fake.nics[nic]["nsg"] = None
            self.detached.add(nic)
            self._claims_after_a_change()

    @rule(data=st.data())
    def tags_lost(self, data):
        self._tags_lost(data)
        self._claims_after_a_change()

    def _tags_lost(self, data):
        """Someone replaces the tags of the quarantine NSG (`az tag update --operation
        replace`, a policy): the original NSG of each NIC is gone with them."""
        ours = sorted(k for k, n in self.fake.nsgs.items() if n["tags"].get("managed-by") == "glorfindel")
        if ours:
            n = self.fake.nsgs[data.draw(st.sampled_from(ours), label="quarantine")]
            n["tags"] = {k: v for k, v in n["tags"].items() if not k.startswith("glorfindel-orig-")}
            self._check_authors()
            self.ticks += 1
            self.tags_lost_at[key(n["id"])] = self.ticks

    @rule(data=st.data())
    def tamper_with_our_rule(self, data):
        self._tamper_with_our_rule(data)
        self._claims_after_a_change()

    def _tamper_with_our_rule(self, data):
        """Someone edits one of Glorfindel's denies by hand: narrows it (a port, part of
        its addresses, some source ports), or turns it around — into an allow, after a customer
        allow, to another protocol, aimed at another address, a side made an application
        security group (ISO5) — or adds an allow named like ours.
        What a turned-around rule lets through is that someone's doing (I1 is judged
        without it); Glorfindel's verifications must see it (I3)."""
        how = data.draw(st.sampled_from(["port", "source", "destination", "access", "priority",
                                         "protocol", "retarget", "rogue", "sport", "group"]), label="how")
        if how == "rogue":
            nsgs = self._customer_nsgs()
            if nsgs:
                nsg = data.draw(st.sampled_from(nsgs), label="nsg")
                rec = _rule_record(_rule("glorfindel-rogue", 95, dict(
                    access="Allow", direction="Inbound", source_address_prefix="*",
                    destination_address_prefix="*", destination_port_range="*")))
                try:
                    FakeAzure._put_rule(self.fake.nsgs[nsg], rec)    # refused on a priority taken
                except Exception:
                    return
                self.tampered[(nsg, "glorfindel-rogue")] = (None, dict(self.fake.nsgs[nsg]["rules"]["glorfindel-rogue"]))
            return
        ours = sorted((k, n) for k, g in self.fake.nsgs.items() for n, r in g["rules"].items()
                      if n.startswith("glorfindel-") and r["access"].lower() == "deny")
        if not ours:
            return
        nsg, name = data.draw(st.sampled_from(ours), label="rule")
        if actions._is_quarantine_nsg(nsg):
            self.altered.add(nsg)
        r = self.fake.nsgs[nsg]["rules"][name]
        if how in ("access", "priority", "protocol", "retarget"):
            # Only an allow can open beyond the design: the others deny less, or
            # elsewhere — as the narrowing below.
            before = dict(r)
            if how == "access":
                r["access"] = "Allow"
                self.tampered[(nsg, name)] = (before, dict(r))
            elif how == "priority":
                taken = {x["priority"] for x in self.fake.nsgs[nsg]["rules"].values()
                         if x["direction"].lower() == r["direction"].lower()}
                r["priority"] = next(p for p in range(4000, 4096) if p not in taken)
            elif how == "protocol":
                r["protocol"] = "Udp"
            else:
                side = "destination" if r["direction"].lower() == "inbound" else "source"
                r[f"{side}_address_prefix"], r[f"{side}_address_prefixes"] = "10.0.0.99", None
            return
        if how == "port":
            if r.get("destination_port_range") in ("*", None) and not r.get("destination_port_ranges"):
                r["destination_port_range"] = "22"
            return
        if how in ("sport", "group"):
            self._narrowed_at_its_source(data, nsg, r, how)
            return
        values = [v for v in [r.get(f"{how}_address_prefix")] + list(r.get(f"{how}_address_prefixes") or []) if v]
        if values == ["*"]:
            r[f"{how}_address_prefix"], r[f"{how}_address_prefixes"] = "10.9.0.0/16", None
        elif len(values) > 1:
            r[f"{how}_address_prefix"], r[f"{how}_address_prefixes"] = values[0], None

    def _narrowed_at_its_source(self, data, nsg: str, r: dict, how: str) -> None:
        """ISO5 (R-D17, R-D18): one of our denies narrowed to some source ports — the attacker, or the
        VM, picks its own: the probes go from `SOURCE_PORTS` —, or one of its sides made an
        application security group in place of its prefixes: one no NIC carries, or that of a NIC
        whose addresses the side names (the rule's own: it then still holds that NIC, the code may
        not prove it, `_names_every`). A group never holds a peer: the attacker, the internet."""
        if how == "sport":
            r["source_port_range"] = data.draw(st.sampled_from(["1024-65535", "0-1023", "22"]), label="source ports")
            r["source_port_ranges"] = None
            _note(f"our deny narrowed: sport ({r['name'].split('-')[1]})")
            return
        side = data.draw(st.sampled_from(["source", "destination"]), label="side")
        values = [v for v in [r.get(f"{side}_address_prefix")] + list(r.get(f"{side}_address_prefixes") or []) if v]
        # N1221a: the rule's own NIC's groups, when its name ends with a NIC's mark — a NIC's pair rewritten on a
        # group side holds every address of its VM (INV13, `_rewrite_holds`), its other NICs' too: their groups are
        # not the rule's own, and a reassertion in human_only puts nothing back (I4 would blame a write never made).
        # Every NIC only for a rule no NIC's mark ends (a perimeter or bare block's, the quarantine's).
        mark = r["name"].removesuffix("-out").rsplit("-", 1)[-1]
        marked = re.fullmatch(r"[0-9a-f]{6}|[0-9a-f]{8}|[0-9a-f]{32}", mark)
        own = [c for c in self.fake.nics.values() if not marked or mark in _nic_marks(c["id"])]
        held = sorted({_asg_id(g) for c in own for ip in c["ips"] if ip in values for g in asgs_of(c, ip)})
        nobody = _asg("rg-net", "asg-nobody")
        group = data.draw(st.one_of(st.just(nobody), st.sampled_from([nobody] + held)), label="group")
        r[f"{side}_address_prefix"], r[f"{side}_address_prefixes"] = None, None
        r[f"{side}_application_security_groups"] = [SimpleNamespace(id=group)]
        _note(f"our deny narrowed: group, {side} ({r['name'].split('-')[1]})")

    @rule(data=st.data())
    def a_deny_narrowed_at_its_source(self, data):
        """A rare state made common (ISO5, R-D17): a VM isolated (our quarantine, or our denies on its NSGs)
        or blocked — for itself, or on its subnet —, then one of our denies narrowed to some source ports
        (`_narrowed_at_its_source`); the claims checked, the reassertion run, unfaulted, outside human_only
        half the time more. Drawn one by one — an isolation or a block, then the right rule among many,
        then the narrowing —, the steps met too seldom for the guards of `_deny_isolates`, `_deny_blocks`
        and `_rule_signature`."""
        self._one_of_ours_narrowed(data, "sport")

    @rule(data=st.data())
    def a_deny_made_a_group(self, data):
        """A rare state made common (ISO5, R-D18): as `a_deny_narrowed_at_its_source`, one of the sides of
        one of our denies made an application security group in place of its prefixes."""
        self._one_of_ours_narrowed(data, "group")

    def _one_of_ours_narrowed(self, data, how: str) -> None:
        vm, rid, _ = self._draw(data)
        hold = data.draw(st.sampled_from(["isolate", "block", "perimeter"]), label="hold")
        if hold == "isolate":
            self._isolate(vm, rid, None)
        elif hold == "block":
            self.block(_Drawn(data, vm=vm, rid=rid, fault=None))
        else:
            self.block_perimeter(_Drawn(data, vm=vm, rid=rid, fault=None, replace=False))
        names = ("glorfindel-iso", "glorfindel-quarantine-deny") if hold == "isolate" else ("glorfindel-block-",)
        ours = sorted((k, n) for k, g in self.fake.nsgs.items() for n, r in g["rules"].items()
                      if n.startswith(names) and r["access"].lower() == "deny")
        if not ours:
            return
        # The VM's own rules more often — its NICs' marks, the perimeter's bare name, the quarantine —, and their
        # way out more often still: the default rules let the VM reach the attacker, a narrowed `-out` opens it.
        marks = {m for n in self.fake.vms[key(vm)]["nics"] for m in _nic_marks(n)}
        bare = "glorfindel-block-" + ATTACKER.replace(".", "-")
        mine = [r for r in ours if r[1].removesuffix("-out").rsplit("-", 1)[-1] in marks
                or r[1] in (bare, f"{bare}-out") or _perimeter_list(r[1])
                or r[1].startswith("glorfindel-quarantine-")] or ours
        out = [r for r in mine if r[1].endswith("-out")] or mine
        self._tamper_with_our_rule(_Drawn(data, how=how, rule=st.one_of(
            st.sampled_from(out), st.sampled_from(mine), st.sampled_from(ours))))
        self._claims_after_a_change()
        self.reassert(_Drawn(data, fault=None, mode=st.one_of(
            st.just("non_disruptive"), st.sampled_from(["human_only", "non_disruptive"]))))

    @rule(data=st.data())
    def quarantine_altered_then_reasserted(self, data):
        """A rare state made common (I1F, L2): a VM isolated, its state lost or kept, then
        someone alters our quarantine NSG — strips it, or turns one of its denies — and
        the reassertion runs, unfaulted. Drawn one by one, the steps almost never met
        (M830 and M831 went unseen at 500 sequences)."""
        vm, rid, _ = self._draw(data)
        self._isolate(vm, rid, None)
        if data.draw(st.booleans(), label="lose the state"):
            self.lose_state(_Drawn(data, vm=vm))
        if data.draw(st.booleans(), label="strip"):
            self._strip_quarantine_nsg(data)
        else:
            q = sorted((k, n) for k, g in self.fake.nsgs.items() if actions._is_quarantine_nsg(k)
                       for n, r in g["rules"].items() if n.startswith("glorfindel-") and r["access"].lower() == "deny")
            if q:
                # The inbound deny turned to another protocol half the time: what the deep
                # run found, and what M831 needs (1/2 at 500 sequences, drawn uniformly).
                inbound = [r for r in q if r[1] == "glorfindel-quarantine-deny-in"] or q
                self._tamper_with_our_rule(_Drawn(
                    data,
                    how=st.one_of(st.just("protocol"), st.sampled_from(
                        ["port", "source", "destination", "access", "priority", "protocol", "retarget"])),
                    rule=st.one_of(st.sampled_from(inbound), st.sampled_from(q))))
        self._claims_after_a_change()
        self.l2_held_on = set()
        self.reassert(_Drawn(data, fault=None))
        self._out_of_sight(data)

    @rule(data=st.data())
    def quarantine_change_comes_back(self, data):
        """A rare state made common (L2Q, #331): our quarantine NSG altered and said, then
        the forensic access changes and its diff with it, during a pass where the disk fills
        up (from its n-th write of the local state on) — and the access goes back as it was, or the configuration
        turns unreadable and hides it: the diff may be the first change's again. Drawn one by
        one, the steps met once (seed 101 at 500, a single fault on the one write that
        mattered): a change that came back read « said » with no card left."""
        self.quarantine_altered_then_reasserted(data)
        if not self.l2_held_on:
            return
        before = dict(self.config)
        self.config = {**before, "forensic": [] if before["forensic"] else [LATERAL], "readable": True}
        self._write_config()
        self.reassert(_Drawn(data, fault=st.tuples(st.integers(1, 4), st.just("from-full"))))
        self.config = {**before, "readable": data.draw(st.booleans(), label="readable after")}
        self._write_config()
        self.reassert(_Drawn(data, fault=None))

    @rule(data=st.data())
    def said_then_back_after_a_full_disk(self, data):
        """A rare state made common (L2C, #343), as L2Q's for the quarantine: something the
        reassertion says on a card of its own — an isolation or a block bypassed (V-16), a
        local state file unreadable (SEC4b) — said; then it changes during a pass where the
        disk fills up (from its n-th write of the local state on: a card closes or another
        is written, the mark of what was said may stay behind), and comes back as it was.
        A change that came back read « said » from the mark, with no card left."""
        # The bypass more often: its steps reach it less (a customer's rule before our deny).
        what = data.draw(st.sampled_from(["bypass", "bypass", "gone", "unreadable state"]), label="what")
        if what == "unreadable state":
            self._unreadable_comes_back(data)
        elif what == "gone":
            self._gone_comes_back(data)
        else:
            self._bypass_comes_back(data)

    def _gone_comes_back(self, data):
        """An isolation by rules or a block of the VM, its rules taken off: said; the operator
        acknowledges it — said for its episode —; the rules put back as they were during the
        full disk (the drift mark may stay), then taken off again: a new episode, said (L1;
        the review of L2C: the mark alone read « already said »). In human_only: said, never
        put back. Gone is the test's own: it took our rules off itself."""
        vm, rid, _ = self._draw(data)
        isolation = data.draw(st.booleans(), label="isolation")
        if isolation:
            if self.config["quarantine"] or not self.config["readable"]:
                self.config = {**self.config, "quarantine": False, "readable": True}
                self._write_config()
            self._isolate(vm, rid, None)
        else:
            port = data.draw(st.sampled_from([22, None]), label="threat_port")
            self._block(vm, rid, None, port)

        def reached() -> frozenset:
            return self._open(vm, forensic="now") if isolation else self._attacker_flows(vm, port)
        closed = reached()
        if {f for f in closed if f[3] not in (AZURE_DNS, AZURE_IMDS)}:
            return                      # passed from the start (an allow before our deny): no hold to lose
        marks = {m for n in self.fake.vms[key(vm)]["nics"] for m in _nic_marks(n)}
        head = "glorfindel-iso-" if isolation else "glorfindel-block-"
        ours = {(k, n): dict(r) for k, g in self.fake.nsgs.items() for n, r in g["rules"].items()
                if n.startswith(head) and any(h in n for h in marks)}
        if not ours:
            return

        def take_off():
            for k, n in ours:
                self.fake.nsgs.get(k, {}).get("rules", {}).pop(n, None)
            self._claims_after_a_change()
        take_off()
        if not reached() - closed:
            return                      # still held (a NIC in our quarantine, say): not gone
        _note(f"{'isolation' if isolation else 'block'} gone")
        human = "human_only"
        self.reassert(_Drawn(data, fault=None, mode=human))
        self._gone_said(vm, isolation)
        for e in escalations.pending():
            if (key(e.get("resource_id") or "") == key(vm) and (e.get("signal_id") or "").startswith("reassert-")
                    and e.get("action") == ("isolate_vm" if isolation else "block_suspicious_ip")):
                escalations.resolve(e["id"])                # the operator acknowledges it
                if isolation:                               # said for its episode (E5, `_isolations_said`)
                    self.acked_iso = {*getattr(self, "acked_iso", set()), vm}
                if not isolation:
                    self.acked_drift = {**getattr(self, "acked_drift", {}), vm: self._block_rules_now(vm)}
                    self._acked_at(vm)
        self.reassert(_Drawn(data, fault=None, mode=human))
        for (k, n), r in ours.items():                      # put back as they were
            if k not in self.fake.nsgs:
                return
            try:
                FakeAzure._put_rule(self.fake.nsgs[k], dict(r))
            except Exception:
                return
        self._claims_after_a_change()
        if reached() - closed:
            # Back, but something passes it now (an allow of the customer's before our deny,
            # since): bypassed, not held — the disappearance is not seen over by the code; it
            # is not this branch's episode.
            return
        # Held again as before: the acknowledged episode is over, by the test's own journal —
        # the block's only (MAK, #481). `acked_drift` is the acknowledgement of the VM's block,
        # whoever recorded it (this branch, `operator_acknowledges`): the isolation branch neither
        # took the block's rules off nor put them back, its episode goes on, the machine keeps it.
        if not isolation:
            getattr(self, "acked_drift", {}).pop(vm, None)
        self.reassert(_Drawn(data, fault=st.tuples(st.integers(1, 6), st.just("from-full")), mode=human))
        take_off()
        self.reassert(_Drawn(data, fault=None, mode=human))
        if not reached() - closed:
            return
        _note(f"{'isolation' if isolation else 'block'} gone again")
        self._gone_said(vm, isolation)

    def _gone_said(self, vm: str, isolation: bool):
        """L1 for an isolation as for a block (the block's is the reassert rule's own): the
        test took its rules off, its record stands, no operation holds it (the test's journal,
        `_iso_held`, RSM2b) — a pending card
        of the reassertion's on the VM says it does not hold. Called before the acknowledgement,
        and after a new episode. A bypass card no longer counts (L1B, #355): an allow the code
        reads before our deny hid the rules' absence (the verification returned « bypassed »,
        its missing rules dropped; seed 42 at 500) — L2C's loosening, taken back."""
        if not isolation:
            return                                          # the reassert rule's L1 judged it
        record = self._state(vm)
        if record is None or self._iso_held(vm):
            return
        said = [e for e in escalations.pending() if key(e.get("resource_id") or "") == key(vm)
                and e.get("action") == "isolate_vm" and (e.get("signal_id") or "").startswith("reassert-")
                and not (e.get("action_params") or {}).get("ip")]
        assert said, f"L1: the isolation of {vm} vanished from Azure; the reassertion neither put it back nor said so"

    def _unreadable_comes_back(self, data):
        """A state file of no VM's unreadable (the test writes it, beside the others), said;
        it reads again, or a second one turns unreadable too, during the full disk; then the
        first set again. Gone at the end: the rest of the sequence is not about it."""
        d = actions._ISOLATION_STATE_DIR
        d.mkdir(parents=True, exist_ok=True)
        first, second = d / "stray--00000000.json", d / "stray--00000001.json"
        broken = '{"resource_id": '
        first.write_text(broken)
        try:
            self.reassert(_Drawn(data, fault=None))
            self._state_said()
            another = data.draw(st.booleans(), label="another unreadable")
            if another:
                second.write_text(broken)
            else:
                first.unlink()
            self.reassert(_Drawn(data, fault=st.tuples(st.integers(1, 8), st.just("from-full"))))
            if another:
                second.unlink()
            else:
                first.write_text(broken)
            self.reassert(_Drawn(data, fault=None))
            _note("unreadable state back")
            self._state_said()
        finally:
            first.unlink(missing_ok=True)
            second.unlink(missing_ok=True)

    def _state_said(self):
        """SEC4b, as L2 for a quarantine (L2C): a local state file the test made unreadable
        is said after an unfaulted pass — a pending card about the local state."""
        assert any(e.get("resource_id") == "~/.glorfindel" for e in escalations.pending()), (
            "L2: a local state file is unreadable; the reassertion doesn't say so")

    def _bypass_comes_back(self, data):
        """A VM isolated or blocked, then a customer's rule before our deny widened into an
        allow — bypassed, said —; the rule put back as it was during the full disk, then
        widened again. Bypassed is the test's own judgement: the allow opens flows of the VM
        (the attacker's, for a block) that were closed without it, and that the hold's own
        denies close (`bypassed`, L1V)."""
        vm, rid, _ = self._draw(data)
        isolation = data.draw(st.booleans(), label="isolation")
        port = None if isolation else data.draw(st.sampled_from([22, None]), label="threat_port")
        if isolation:
            if self.config["quarantine"] or not self.config["readable"]:
                # By rules, on the customer's NSGs: the quarantine NSG is ours (L2's case).
                self.config = {**self.config, "quarantine": False, "readable": True}
                self._write_config()
            self._isolate(vm, rid, None)
        else:
            self._block(vm, rid, None, port)

        def reached() -> frozenset:
            return self._open(vm, forensic="now") if isolation else self._attacker_flows(vm, port)
        closed = reached()
        marks = {m for n in self.fake.vms[key(vm)]["nics"] for m in _nic_marks(n)}
        head = "glorfindel-iso-" if isolation else "glorfindel-block-"

        def bypassed() -> frozenset:
            """What the allow opens that this hold's own denies close (L1V, #864): of the flows
            opened, those that close with our denies of this kind — the isolation's for an
            isolation, the block's for a block, named for the VM's NICs (_gone_comes_back's) —
            evaluated first, in the test's world. A flow the customer's rule closed itself, or
            the VM's block for its isolation, or that our deny no longer names (a record left on
            the VM's former address, another VM's since), is not this hold's bypass: what L1
            owes there is the disappearance, said by its own card. Only the hold's rules the test's world
            reads intact are moved first (E2, RSM2a): bypassed is intact and passed — one gone (narrowed,
            turned, aimed elsewhere) is the disappearance's, never the bypass's. The grain differs: for an
            isolation, every deny of ours that cuts a NIC off, the NIC read whole (`isolation_hold`); for a
            block, its rules read intact one by one (`block_rules`)."""
            intact = (isolation_hold(self, vm)[1] if isolation
                      else {k for k, state in block_rules(self, vm).items() if state == INTACT})
            world = self._world()
            first = {**world, "nsgs": {k: {**g, "rules": {
                n: {**r, "priority": 0} if (n.startswith(head) and any(h in n for h in marks)
                                            and (k, n) in intact) else r
                for n, r in g["rules"].items()}} for k, g in world["nsgs"].items()}}
            still = (self._open(vm, forensic="now", world=first) if isolation
                     else self._attacker_flows(vm, port, world=first))
            return (reached() - closed) - still
        govern = {key(g) for n in self._nics(vm) for g in (n["nsg"], self.fake.subnets[key(n["subnet"])]["nsg"]) if g}
        ours = sorted((r["priority"], k) for k in govern & set(self._customer_nsgs())
                      for n, r in self.fake.nsgs[k]["rules"].items()
                      if n.startswith("glorfindel-") and r["access"].lower() == "deny"
                      and r["direction"].lower() == "inbound" and any(h in n for h in marks))
        if not ours:
            return
        prio, nsg = data.draw(st.sampled_from(ours), label="our deny")
        live, design = self._both(nsg)
        # Glorfindel's deny takes the first free number: what comes before it is the
        # customer's — one of their inbound rules there, widened into an allow of all.
        before = sorted(n for n, r in design.items() if n in live and r["direction"].lower() == "inbound"
                        and r["priority"] < prio)
        if not before:
            return
        name = data.draw(st.sampled_from(before), label="customer rule")
        was = dict(live[name])
        wide = {**was, "access": "Allow", "source_address_prefix": "*", "source_address_prefixes": None,
                "destination_address_prefix": "*", "destination_address_prefixes": None,
                "destination_port_range": "*", "destination_port_ranges": None, "protocol": "*"}

        def customer_writes(rec: dict):
            live[name], design[name] = dict(rec), dict(rec)
            self._claims_after_a_change()
        customer_writes(wide)
        if not reached() - closed:
            return                                  # nothing it lets through: not a bypass
        _note(f"bypass of {'an isolation' if isolation else 'a block'}")
        self.reassert(_Drawn(data, fault=None))
        self._bypass_said(vm, isolation, bypassed())
        customer_writes(was)                        # taken off: their rule as it was
        self.reassert(_Drawn(data, fault=st.tuples(st.integers(1, 6), st.just("from-full"))))
        customer_writes(wide)                       # and back
        self.reassert(_Drawn(data, fault=None))
        _note(f"bypass of {'an isolation' if isolation else 'a block'} back")
        self._bypass_said(vm, isolation, bypassed())

    def _bypass_said(self, vm: str, isolation: bool, opened: frozenset):
        """L1 and L2 for a bypass (V-16, L2C): an isolation or a block of the VM, recorded,
        that a customer's allow passes — flows it opens (`opened`, the test's judgement) —
        is said after an unfaulted pass: a pending bypass card on the VM (for a block, about the
        attacker's address). Once said, it stays said while the allow stands. As for L1
        (_block_vanished): only while no operation holds it — the test's journal alone, never the
        record's marks (`_iso_held`, `_block_held`: RSM2b, E3)."""
        record = (self._state(vm) if isolation
                  else next((b for b in actions._load_block_entries(vm) if b.get("ip") == ATTACKER), None))
        if not opened or record is None or (self._iso_held(vm) if isolation else self._block_held(vm)):
            return
        ip = None if isolation else ATTACKER
        said = [e for e in escalations.pending() if key(e.get("resource_id") or "") == key(vm)
                and e.get("action") == "review_bypass" and ((e.get("action_params") or {}).get("ip") or None) == ip]
        assert said, (f"L1: the {'isolation' if isolation else 'block'} of {vm} is bypassed by a customer allow "
                      f"({sorted(opened)[:2]}); the reassertion doesn't say so")

    def _out_of_sight(self, data):
        """Said, then out of the listing (I1S, #231): the role removed on its group — the
        listing leaves it out without an error, a hypothesis (fake_azure.unreadable) —, or
        our tag taken off as well as our rules, or both. Its card stays while it is altered
        and holds NICs (L2), then the role is given back and the tag put back (the operator,
        a policy): the rest of the sequence is not about them."""
        f = self.fake
        owed = sorted(k for k in self.l2_held_on if k in f.nsgs
                      and f.nsgs[k]["tags"].get("managed-by") == "glorfindel")
        how = data.draw(st.sampled_from(["no", "role removed", "untagged", "both"]), label="out of sight")
        if not owed or how == "no":
            return
        k = data.draw(st.sampled_from(owed), label="nsg out of sight")
        self.out_of_sight[k] = how
        _note(f"quarantine said, then out of sight: {how}")
        if how != "untagged":
            f.unreadable.add(k)
        if how != "role removed":
            del f.nsgs[k]["tags"]["managed-by"]
        try:
            for _ in range(data.draw(st.integers(1, 2), label="passes")):
                self.reassert(_Drawn(data, fault=None))
        finally:
            f.unreadable.discard(k)
            if k in f.nsgs:
                f.nsgs[k]["tags"]["managed-by"] = "glorfindel"
            del self.out_of_sight[k]

    @rule(data=st.data())
    def block_turned_then_reasserted(self, data):
        """A rare state made common (I5R): a VM blocked on its subnet, for itself, or both
        — two of our rules for one IP —, then someone turns one of our block denies
        into an allow, and the reassertion runs, unfaulted. Drawn one by one, the steps
        met once (I7S's run): a block put back under a turned rule went unseen at 500
        sequences (M1591). The VM's own inbound deny is the one turned half the time —
        what the run found."""
        vm, rid, _ = self._draw(data)
        scope = data.draw(st.sampled_from(["both", "subnet", "vm"]), label="block scope")
        if scope != "vm":
            self.block_perimeter(_Drawn(data, vm=vm, rid=rid, fault=None, replace=False))
        if scope != "subnet":
            self.block(_Drawn(data, vm=vm, rid=rid, fault=None))
        ours = sorted((k, n) for k, g in self.fake.nsgs.items() for n, r in g["rules"].items()
                      if n.startswith("glorfindel-block-") and r["access"].lower() == "deny")
        if ours:
            marks = {m for n in self.fake.vms[key(vm)]["nics"] for m in _nic_marks(n)}
            mine = [r for r in ours if r[1].rsplit("-", 1)[-1] in marks] or ours
            self._tamper_with_our_rule(_Drawn(data, how="access", rule=st.one_of(
                st.sampled_from(mine), st.sampled_from(ours))))
        self._claims_after_a_change()
        # Outside human_only half the time more: there, the reassertion writes.
        self.reassert(_Drawn(data, fault=None, mode=st.one_of(
            st.just("non_disruptive"), st.sampled_from(["human_only", "non_disruptive"]))))

    @rule(data=st.data())
    def a_way_narrowed_then_turned(self, data):
        """A rare state made common (I3Xb, #1035; I3X's sequence): a VM blocked for itself, then on
        its subnet and for itself again — its own pair first, the smaller number; the threat port
        its entry's again, which the perimeter block, without one, had reset —, one of our block denies narrowed to
        port 22 or turned to UDP — or left whole —, then turned into an allow, before the other rule
        of ours on its NSG; the claims checked, the reassertion run, unfaulted. What the turned rule
        lets through is judged on every way to and from the attacker (`_attacker_flows`,
        `ATTACKER_WAYS`). Drawn one by one (two edits of one rule, after a block of both scopes, on a
        NIC whose subnet's NSG holds both pairs), the steps were not met at 200 sequences: an outbound
        allow on 22 read closed (M7054) went unseen. Half the time a VM with a NIC on its subnet's NSG
        alone, the threat port 22 more often, the VM's own deny more often."""
        alone = [v for v in self.live if any(n["nsg"] is None and self.fake.subnets[key(n["subnet"])]["nsg"]
                                             for n in self._nics(v))]
        vm = data.draw(st.one_of(st.sampled_from(alone or self.live), st.sampled_from(self.live)), label="vm")
        rid = data.draw(st.sampled_from([vm, vm.lower()]), label="rid")
        port = data.draw(st.one_of(st.just(22), st.sampled_from([22, None])), label="threat_port")
        self._block(vm, rid, None, port)
        self.block_perimeter(_Drawn(data, vm=vm, rid=rid, fault=None, replace=False))
        self._block(vm, rid, None, port)            # the entry's threat port again, as I3X's sequence
        marks = {m for n in self.fake.vms[key(vm)]["nics"] for m in _nic_marks(n)}
        bare = "glorfindel-block-" + ATTACKER.replace(".", "-")
        ours = sorted((k, n) for k, g in self.fake.nsgs.items() for n, r in g["rules"].items()
                      if r["access"].lower() == "deny" and n.startswith("glorfindel-block-")
                      and (n in (bare, f"{bare}-out") or _perimeter_list(n)
                           or n.removesuffix("-out").rsplit("-", 1)[-1] in marks))
        if not ours:
            return
        out = data.draw(st.booleans(), label="the way out")
        ours = [r for r in ours if r[1].endswith("-out") == out] or ours
        mine = [r for r in ours if r[1] not in (bare, f"{bare}-out") and not _perimeter_list(r[1])] or ours
        turned = data.draw(st.one_of(st.sampled_from(mine), st.sampled_from(ours)), label="rule")
        how = data.draw(st.one_of(st.sampled_from(["port", "protocol"]), st.sampled_from(["port", "protocol", "whole"])),
                        label="narrowed")
        if how != "whole":
            self._tamper_with_our_rule(_Drawn(data, how=how, rule=turned))
        self._tamper_with_our_rule(_Drawn(data, how="access", rule=turned))
        _note(f"a way narrowed then turned ({how})")
        self._claims_after_a_change()
        self.reassert(_Drawn(data, fault=None, mode=st.one_of(
            st.just("non_disruptive"), st.sampled_from(["human_only", "non_disruptive"]))))

    @rule(data=st.data())
    def turned_then_address_reused(self, data):
        """A rare state made common (I5Q): a VM blocked, then blocked on its subnet, for
        itself or both, one of our denies turned into an allow (block_turned_then_reasserted)
        — its own rule written first keeps the smaller number, before the perimeter one —;
        then the VM isolated or blocked, deleted, its address (and its NSG, offered) given
        to a new VM (address_reused), and the reassertion runs, unfaulted, outside
        human_only more often. Drawn one by one, the steps met on one seed at 500
        sequences (101, RB1's fourth review); M1730 went unseen by the machine alone."""
        if len(self.live) <= 2 or len(self.vms) >= len(_VMS) + 3:
            return
        vm, rid, _ = self._draw(data)
        self.block(_Drawn(data, vm=vm, rid=rid, fault=None))
        self.block_turned_then_reasserted(_Drawn(data, vm=vm, rid=rid, fault=None))
        self.address_reused(_Drawn(data, vm=vm, rid=rid, fault=None))
        self.reassert(_Drawn(data, fault=None, mode=st.one_of(
            st.just("non_disruptive"), st.sampled_from(["human_only", "non_disruptive"]))))

    @rule(data=st.data())
    def address_reused_under_a_turned_rule(self, data):
        """A rare state made common (I4A, #328): a VM blocked, one of its block rules turned
        into an allow by someone, the NIC's IP changed, a new VM given the lowest free
        address — the old one, often: the turned rule lets the attacker reach it —, then
        the VM blocked again. I4 is checked by _block: the new VM's flows are not the
        operation's to change. Drawn one by one, the steps met once (RB1's run, seed 8675
        at 500)."""
        if len(self.vms) >= len(_VMS) + 3:
            return
        vm, rid, _ = self._draw(data)
        port = data.draw(st.sampled_from([22, None]), label="threat_port")
        self._block(vm, rid, None, port)
        marks = {m for n in self.fake.vms[key(vm)]["nics"] for m in _nic_marks(n)}
        mine = sorted((k, n) for k, g in self.fake.nsgs.items() for n, r in g["rules"].items()
                      if n.startswith("glorfindel-block-") and r["access"].lower() == "deny"
                      and n.removesuffix("-out").rsplit("-", 1)[-1] in marks)
        if not mine:
            return
        self._tamper_with_our_rule(_Drawn(data, how="access", rule=st.sampled_from(mine)))
        nic = data.draw(st.sampled_from(sorted(key(n) for n in self.fake.vms[key(vm)]["nics"])), label="nic")
        self._customer_changes_ip(_Drawn(data, nic=nic))
        self._create_vm(data, self.fake.nics[nic]["location"],
                        reuse_nsg=self.fake.nics[nic]["design_nsg"])
        self._claims_after_a_change()
        self._block(vm, rid, None, port)

    @rule(data=st.data())
    def kept_at_the_lift(self, data):
        """A rare state made common (I4C, #344): a VM blocked or isolated, one of its rules
        turned into an allow by someone, the NIC's IP changed, a new VM given the lowest
        free address — the old one, often: the turned rule now lets the attacker reach
        it —, its state lost or kept (the sweeps, or the placements, find the rule), then
        the unblock, the reset or the release, unfaulted. Taken off, the rule cut the new
        VM off (I4B); kept, it must be said (_kept_said). An isolation in quarantine has no
        rule of its NIC's: the VM is blocked instead, then unblocked or reset. Drawn one by
        one, the steps met too rarely: a rule kept unsaid went unseen by the machine at 500
        sequences (I4B's review)."""
        if len(self.vms) >= len(_VMS) + 3:
            return
        vm, rid, _ = self._draw(data)
        then = data.draw(st.sampled_from(["unblock", "reset", "release"]), label="then")
        marks = {m for n in self.fake.vms[key(vm)]["nics"] for m in _nic_marks(n)}

        def ours(prefix: str) -> list:
            return sorted((k, n) for k, g in self.fake.nsgs.items() for n, r in g["rules"].items()
                          if n.startswith(prefix) and r["access"].lower() == "deny"
                          and n.removesuffix("-out").rsplit("-", 1)[-1] in marks)
        mine = []
        if then == "release" or (then == "reset" and data.draw(st.booleans(), label="isolated")):
            self._isolate(vm, rid, None)
            mine = ours("glorfindel-iso-")
            if not mine:
                then = data.draw(st.sampled_from(["unblock", "reset"]), label="then, blocked")
        if not mine:
            self._block(vm, rid, None, data.draw(st.sampled_from([22, None]), label="threat_port"))
            mine = ours("glorfindel-block-")
        if not mine:
            return
        self._tamper_with_our_rule(_Drawn(data, how="access", rule=st.sampled_from(mine)))
        nic = data.draw(st.sampled_from(sorted(key(n) for n in self.fake.vms[key(vm)]["nics"])), label="nic")
        self._customer_changes_ip(_Drawn(data, nic=nic))
        self._create_vm(data, self.fake.nics[nic]["location"], reuse_nsg=self.fake.nics[nic]["design_nsg"])
        if data.draw(st.booleans(), label="lose its state"):
            # The isolation's state, or the block's entry (a crash after the writes, before
            # the entry: I4B's macOS run) — the sweeps alone find the rule then.
            self._lose_state(vm)
            self.block_held.discard(key(vm))
            for f in (actions._BLOCK_STATE_DIR.glob("*.json") if actions._BLOCK_STATE_DIR.exists() else []):
                if actions._file_rid(f) == key(vm):
                    f.unlink()
        self._claims_after_a_change()
        if then == "unblock":
            self.unblock(_Drawn(data, vm=vm, rid=rid, fault=None))
        elif then == "reset":
            self.reset_from_azure(_Drawn(data, vm=vm, rid=rid, fault=None))
        else:
            self._release(vm, rid, None)

    @rule(data=st.data())
    def perimeter_lifted_beside_a_block(self, data):
        """A rare state made common (I4C, #344): a VM blocked on its subnet, another VM of
        that subnet blocked for itself, then the first unblocked, unfaulted — the perimeter
        lifted. The other VM's flows that only the perimeter closed may open; those its own
        block closes too stay closed (_lifted_alone). Before I4C, any opening of the other
        VM was exempt once a perimeter was lifted on its NSGs: the delete of its own block
        in the same operation went unseen."""
        vm, rid, _ = self._draw(data)
        mates = [v for v in self._subnet_mates(vm) if v != vm]
        if not mates:
            return
        mate = data.draw(st.sampled_from(mates), label="mate")
        self.block_perimeter(_Drawn(data, vm=vm, rid=rid, fault=None))
        self._block(mate, data.draw(st.sampled_from([mate, mate.lower()]), label="mate rid"), None,
                    data.draw(st.sampled_from([22, None]), label="threat_port"))
        self.unblock(_Drawn(data, vm=vm, rid=rid, fault=None))

    @rule(data=st.data())
    def promoted_beside_a_turned_block(self, data):
        """A rare state made common (I4P, #466): a VM blocked for itself, one of its block
        denies turned into an allow by someone, the NIC's address given up or not (on an NSG
        that governed it alone, the rule is on every address), a new VM on ANOTHER subnet of
        the region given that rule's NSG — and the lowest free address, often the old one:
        the turned rule lets the attacker reach it —, then the block promoted to the
        perimeter, unfaulted. Taken off by its name, the rule cut the new VM off where the
        perimeter doesn't reach (I4, _cut_by_the_perimeter_alone). Drawn one by one, the
        steps never met: a VM is created on its region's first subnet only."""
        if len(self.vms) >= len(_VMS) + 3:
            return
        vm, rid, _ = self._draw(data)
        self._block(vm, rid, None, data.draw(st.sampled_from([22, None]), label="threat_port"))
        nics = {m: key(n) for n in self.fake.vms[key(vm)]["nics"] for m in _nic_marks(n)}
        mine = sorted((k, n) for k, g in self.fake.nsgs.items() for n, r in g["rules"].items()
                      if n.startswith("glorfindel-block-") and r["access"].lower() == "deny"
                      and n.removesuffix("-out").rsplit("-", 1)[-1] in nics)
        if not mine:
            return
        nsg, name = data.draw(st.sampled_from(mine), label="rule")
        self._tamper_with_our_rule(_Drawn(data, how="access", rule=(nsg, name)))
        nic = self.fake.nics[nics[name.removesuffix("-out").rsplit("-", 1)[-1]]]
        if data.draw(st.booleans(), label="its address given up"):
            self._customer_changes_ip(_Drawn(data, nic=key(nic["id"])))
        hub = nic["location"] == _HUB
        others = sorted(s["id"] for k, s in self.fake.subnets.items()
                        if k != key(nic["subnet"]) and (s["id"].split("/")[4] == "rg-net") == hub)
        if not others:
            return
        self._create_vm(_Drawn(data, nsg=self.fake.nsgs[nsg]["id"]), nic["location"],
                        subnet=data.draw(st.sampled_from(others), label="subnet"))
        self._claims_after_a_change()
        self.block_perimeter(_Drawn(data, vm=vm, rid=rid, fault=None, replace=True))

    @rule(data=st.data())
    def joins_an_old_isolation(self, data):
        """A rare state made common (I4F): a new VM on the NSG where an older version's
        isolation of another VM lies, isolated — its NIC then away from that NSG, in
        quarantine or left bare — and reset or released. Drawn one by one, the steps met
        once at 2 000 sequences. The operator turns the quarantine on first (as
        config_changes may): by rules, the NIC never leaves its NSG."""
        nsgs = sorted({k for k, _ in self.legacy if k in self.fake.nsgs})
        if not nsgs:
            return
        if not (self.config["quarantine"] and self.config["readable"]):
            self.config = {**self.config, "quarantine": True, "readable": True}
            self._write_config()
        g = self.fake.nsgs[data.draw(st.sampled_from(nsgs), label="old isolation's NSG")]
        count = len(self.vms)
        self.create_vm(_Drawn(data, region=g["location"], nsg=g["id"]))
        if len(self.vms) == count:
            return
        vm = self.vms[-1]
        self._isolate(vm, vm, None)
        if data.draw(st.booleans(), label="left bare"):
            away = [key(n) for n in self.fake.vms[key(vm)]["nics"]
                    if self.fake.nics[key(n)]["nsg"] and actions._is_quarantine_nsg(self.fake.nics[key(n)]["nsg"])]
            if away:
                self.someone_detaches_the_quarantine(_Drawn(data, nic=away[0]))
        # The reset three times in four: the release puts the NIC back before reading.
        if data.draw(st.sampled_from([True, True, True, False]), label="reset"):
            self.reset_from_azure(_Drawn(data, vm=vm, fault=None))
        else:
            self._release(vm, vm, None)

    @rule(data=st.data())
    def an_old_isolations_vm_goes_away(self, data):
        """The symmetric case made common (I4S, #239): the VM of an older version's
        isolation isolated by quarantine — its NIC away from that NSG, left bare or not,
        the quarantine's tags lost or not —, then a new VM attached to that NSG, alone
        there now, reset or released. Nothing opens (the quarantine holds the old VM):
        only the test's journal tells the old isolation was taken (_old_isolations_kept)."""
        owners = sorted({(k, v) for (k, _), v in self.legacy.items() if k in self.fake.nsgs and v in self.live})
        if not owners:
            return
        if not (self.config["quarantine"] and self.config["readable"]):
            self.config = {**self.config, "quarantine": True, "readable": True}
            self._write_config()
        k, owner = data.draw(st.sampled_from(owners), label="old isolation")
        g = self.fake.nsgs[k]
        self._isolate(owner, owner, None)
        away = [key(n) for n in self.fake.vms[key(owner)]["nics"]
                if self.fake.nics[key(n)]["nsg"] and actions._is_quarantine_nsg(self.fake.nics[key(n)]["nsg"])]
        held = sorted({key(self.fake.nics[n]["nsg"]) for n in away})
        if held and data.draw(st.booleans(), label="tags lost"):
            self._tags_lost(_Drawn(data, quarantine=held[0]))
            self._claims_after_a_change()
        if away and data.draw(st.booleans(), label="left bare"):
            self.someone_detaches_the_quarantine(_Drawn(data, nic=away[0]))
        count = len(self.vms)
        self.create_vm(_Drawn(data, region=g["location"], nsg=g["id"]))
        if len(self.vms) == count:
            return
        vm = self.vms[-1]
        if data.draw(st.sampled_from([True, True, True, False]), label="reset"):
            self.reset_from_azure(_Drawn(data, vm=vm, fault=None))
        else:
            self._release(vm, vm, None)

    @rule(data=st.data())
    def an_old_isolations_vm_isolated_again(self, data):
        """A rare state made common (I4E, #361): the VM of an older version's isolation, its
        old state kept (the test's journal, `legacy_owned`), a new VM given that NSG or not,
        the old VM isolated again — under a fault or not (a partial isolation) — then
        released, released twice, or reset. Its new state wrote over the old record: on the
        NSG shared since, the deny-all was « VM inconnue » for ever."""
        owners = sorted({(k, v) for (k, _), v in self.legacy.items()
                         if k in self.fake.nsgs and v in self.live and v in self.legacy_owned})
        if not owners:
            return
        k, owner = data.draw(st.sampled_from(owners), label="old isolation")
        g = self.fake.nsgs[k]
        if data.draw(st.booleans(), label="a new VM on its NSG"):
            self.create_vm(_Drawn(data, region=g["location"], nsg=g["id"]))
        self._isolate(owner, owner, data.draw(_FAULTS, label="isolate fault"))
        then = data.draw(st.sampled_from(["release", "release twice", "reset"]), label="then")
        if then == "reset":
            self.reset_from_azure(_Drawn(data, vm=owner, fault=None))
        else:
            self._release(owner, owner, None)
            if then == "release twice":
                self._release(owner, owner, None)

    @rule(data=st.data())
    def operator_acknowledges(self, data):
        """The operator acknowledges a pending card of the reassertion's about a block (RB1,
        third review): an acknowledged card that silenced whatever followed went unseen — a
        card « ne couvre pas » set the drift marker, and the perimeter's later disappearance
        was neither put back nor said. Block cards only: the other kinds (quarantine,
        orphans, bypass) stay said by design once acknowledged, and their oracles count
        pending cards. A drift card acknowledged stays said for its episode (L1) while no worse a
        disappearance than the one acknowledged follows — a rule it read intact, gone since: deleted, or
        turned into an allow (`_ack_holds`; Q2, RSM2a, L1Nc reversed)."""
        cards = [(e["id"], e.get("resource_id") or "", e.get("reason") or "") for e in _reassert_block_cards()]
        # Drawn first, with constraints that never depend on the state, and the cards taken in
        # the store's order: sorted by their ids (a uuid4), what a drawn index fell on differed
        # between two replays of a sequence — not the race runner, whose interleaving is the
        # seed's — and Hypothesis called the draws that changed with it flaky (L1G, seed 29).
        pick = data.draw(st.integers(0, 7), label="card acknowledged")
        if not cards:
            return
        cid, rid, reason = cards[pick % len(cards)]
        escalations.resolve(cid)
        vm = next((v for v in self.live if key(v) == key(rid)), None)
        if vm and any(w in reason for w in _GONE_WORDS + _FAILED_WORDS):
            self.acked_drift = {**getattr(self, "acked_drift", {}), vm: self._block_rules_now(vm)}
            self._acked_at(vm)

    @rule(data=st.data())
    def blocked_again_after_an_acknowledged_drift(self, data):
        """A rare state made common (L1Q, #363): a VM blocked on its subnet and for itself (one
        merged entry), a mate of that subnet blocked there and unblocked — the perimeter pair,
        one per IP and subnet, lifted beside the VM's block —; the reassertion, in human_only,
        says it, the operator acknowledges that card; then the VM blocked again, whole (its
        rules rewritten), and a pass. Drawn one by one, the steps met once (seed 42 at 2 000):
        the block written again kept the acknowledged card's drift mark, and the pair, still
        named and still gone, went unsaid."""
        vm, rid, _ = self._draw(data)
        mates = [v for v in self._subnet_mates(vm) if v != vm]
        if not mates:
            return
        port = data.draw(st.sampled_from([22, None]), label="threat_port")
        self.block_perimeter(_Drawn(data, vm=vm, rid=rid, fault=None, replace=False))
        self._block(vm, rid, None, port)
        mate = data.draw(st.sampled_from(mates), label="mate")
        self.perimeter_lifted_beside_a_block(_Drawn(data, vm=mate, rid=mate, fault=None, mate=vm))
        self.reassert(_Drawn(data, fault=None, mode="human_only"))
        cards = [(e["id"], key(e.get("resource_id") or "")) for e in _reassert_block_cards()]
        mine = [i for i, (_, r) in enumerate(cards) if r == key(vm)]
        if mine:
            _note("a drift acknowledged, the block written again")
            self.operator_acknowledges(_Drawn(data, **{"card acknowledged": mine[0]}))
        self._block(vm, rid, None, port)
        self.reassert(_Drawn(data, fault=None))

    @rule(data=st.data())
    def taken_up_by_its_lowercase_id(self, data):
        """A rare state made common (I3C, #436): a VM isolated or blocked by its canonical id,
        its rules taken off Azure, the reassertion runs (says it, or puts it back); then the VM
        isolated again — or unblocked and blocked again — by the lowercase id Log Analytics
        reports (`_ResourceId`): its state now names it in lowercase. Its rules taken off again,
        and two passes. Drawn one by one, the steps met once (I3R's seed 67 at 60): the cards'
        ids carried the name's case — a disappearance said again at every pass, or put back after
        it was said, its text folded into the card said before. A name with capitals, often."""
        names = {v: v.rsplit("/", 1)[-1] for v in self.live}
        capitals = [v for v, n in names.items() if n != n.lower()] or self.live
        vm = data.draw(st.one_of(st.sampled_from(capitals), st.sampled_from(self.live)), label="vm")
        what = data.draw(st.sampled_from(["isolation", "block"]), label="what")
        for rid in (vm, vm.lower()):
            if what == "isolation":
                self._isolate(vm, rid, None)
            else:
                if rid != vm:
                    self.unblock(_Drawn(data, vm=vm, rid=st.sampled_from([vm, rid]), fault=None))
                self.block(_Drawn(data, vm=vm, rid=rid, fault=None))
            self._ours_taken_off(vm)
            self.reassert(_Drawn(data, fault=None))
        self.reassert(_Drawn(data, fault=None))

    @rule(data=st.data())
    def graph_card_before_a_disappearance(self, data):
        """A rare state made common (I3G, #446): a VM isolated or blocked, and the graph's own card
        on it — the check after its action failed (`verification_failed`, the RulePoller's signal
        id, its confidence; for a block the IP and the threat port) —, still pending; then its rules
        taken off Azure and a pass, twice, then a pass, the mode drawn once. The store folded every
        alert of the reassertion into the graph's card: in human_only said again at every pass,
        never notified; outside it, the second disappearance (« ne la repose pas ») folded into
        « reposée une fois », in silence. Judged by L3, on the test's own journal: the card it wrote,
        the notifications. Found by I3C's review (a probe): no rule wrote a graph's card before."""
        vm, rid, _ = self._draw(data)
        isolation = data.draw(st.booleans(), label="isolation")
        mode = data.draw(st.sampled_from(["human_only", "non_disruptive"]), label="mode")
        port = None if isolation else data.draw(st.sampled_from([22, None]), label="threat_port")
        if isolation:
            self._isolate(vm, rid, None)
        else:
            self._block(vm, rid, None, port)

        def reached() -> frozenset:
            return frozenset(f for f in (self._open(vm, forensic="now") if isolation
                                         else self._attacker_flows(vm, port)) if f[3] not in (AZURE_DNS, AZURE_IMDS))
        closed = reached()
        if closed:
            return                      # passed from the start (an allow before our deny): no hold to lose
        action = "isolate_vm" if isolation else "block_suspicious_ip"
        reason = (f"Vérification après {action} en échec sur {vm.rsplit('/', 1)[-1]} : "
                  "une carte reste ouverte (graphe).")
        cid = escalations.record(
            signal_id=f"rule-ssh-brute-force-{_nic_hash(vm)}00", resource_id=rid, action=action,
            escalation_type="verification_failed", reason=reason, confidence=0.9, severity="high",
            action_params=None if isolation else {"ip": ATTACKER, **({"port": port} if port else {})},
            rule_name="ssh-brute-force")
        self.graph_cards.setdefault(cid, reason)
        _note("the graph's card before a disappearance")
        for take_off in (True, True, False):
            if take_off:
                self._ours_taken_off(vm)
            self.reassert(_Drawn(data, fault=None, mode=mode))
            if reached():
                _note(f"gone beside the graph's card ({mode})")
                self._said_on_its_own(vm, isolation)

    def _said_on_its_own(self, vm: str, isolation: bool):
        """L3 (I3G) after an unfaulted pass: the VM's isolation (block) recorded, no operation
        holding it (the test's journal: `_iso_held`, `_block_held`, RSM2b), open by the test's own
        measure — a pending card on the VM for its action (its
        IP), one the test did not write as the graph's, and the operator notified of it. A drift
        card the operator acknowledged, the rules as they were then, stays said (L1)."""
        if isolation:
            if self._state(vm) is None or self._iso_held(vm):
                return
        else:
            entry = next((b for b in actions._load_block_entries(vm) if b.get("ip") == ATTACKER), None)
            if entry is None or self._block_held(vm):
                return
            if self._ack_holds(vm):
                return
        action = "isolate_vm" if isolation else "block_suspicious_ip"
        own = [e for e in escalations.pending() if key(e.get("resource_id") or "") == key(vm)
               and e.get("action") == action and e["id"] not in self.graph_cards
               and (e.get("action_params") or {}).get("ip") == (None if isolation else ATTACKER)]
        assert own, (f"L3: the {'isolation' if isolation else 'block'} of {vm} is gone from Azure; "
                     "no card of the reassertion's says it — the graph's alone")
        assert any(e["id"] in self.notified for e in own), (
            f"L3: the {'isolation' if isolation else 'block'} of {vm} is gone from Azure; its card was never notified")

    @rule(data=st.data())
    def reassert_by_vm(self, data):
        """A pass, the mode drawn for each VM (L1Qs, #424) — human_only for one, not for its
        neighbour —, or its lock held by another writer (the pass skips it): one mode for every
        VM at each pass left unreached a perimeter that doesn't come back in the pass while a
        VM block beside it is written."""
        self._pass_by_vm(data)

    def _pass_by_vm(self, data, fixed: dict | None = None, **drawn):
        """One pass, each live VM in human_only, non_disruptive, or busy (its lock taken, by
        name: two VMs of one name share it) — `fixed` sets some —, the pass's own draws after.
        Returns the names it held busy."""
        modes, busy = {}, set()
        for vm in self.live:
            how = (fixed or {}).get(vm) or data.draw(
                st.sampled_from(["human_only", "non_disruptive", "busy"]), label=f"mode of {vm}")
            modes[key(vm)] = "non_disruptive" if how == "busy" else how
            if how == "busy":
                busy.add(vm.rsplit("/", 1)[-1].lower())
        if len(set(modes.values())) > 1 or busy:
            _note("a pass, one mode per VM")
        _CURRENT.modes, _CURRENT.busy = modes, busy
        try:
            self.reassert(_Drawn(data, **drawn))
        finally:
            _CURRENT.modes, _CURRENT.busy = {}, set()
        return busy

    def _pair_taken_off(self, nsg_key: str):
        """The attacker's perimeter pair deleted from an NSG by someone (the portal, a pipeline)."""
        rules = self.fake.nsgs.get(nsg_key, {}).get("rules", {})
        for name in _perimeter_names(nsg_key):      # the NSG's list once grouped (BLK2b3)
            rules.pop(name, None)

    @rule(data=st.data())
    def perimeters_on_two_subnets(self, data):
        """A rare state made common (L1Qs, #424): two perimeter blocks of one IP on two subnets — a
        VM whose primary NIC is on the data subnet blocked there, a VM of the app subnet blocked on
        its own —, the multi-NIC VM with a NIC behind each; each entry merged with its VM's own
        block or not; then our rules taken off (all, both pairs, or one), and one or two passes, the
        mode drawn per VM. Never drawn before: no VM's primary NIC was on the data subnet, and one
        mode held for every VM."""
        split = [v for v in self.live if len({key(n["subnet"]) for n in self._nics(v)}) > 1]
        if not split:
            return
        vm = data.draw(st.sampled_from(split), label="vm")
        home = key(self._nics(vm)[0]["subnet"])
        other = {key(n["subnet"]) for n in self._nics(vm)} - {home}
        mates = [v for v in self.live if v != vm and key(self._nics(v)[0]["subnet"]) in other]
        if not mates or not all(self.fake.subnets[s]["nsg"] for s in {home, *other}):
            return
        mate = data.draw(st.sampled_from(mates), label="mate")
        _note("two perimeters on two subnets")
        port = data.draw(st.sampled_from([22, None]), label="threat_port")
        for v in data.draw(st.permutations([vm, mate]), label="order"):
            r = data.draw(st.sampled_from([v, v.lower()]), label="rid")
            self.block_perimeter(_Drawn(data, vm=v, rid=r, fault=None, replace=False))
            if data.draw(st.booleans(), label="merged"):
                self._block(v, r, None, port)
        how = data.draw(st.sampled_from(["all", "pairs", "one pair"]), label="taken off")
        if how == "all":
            self._ours_taken_off(vm)
        else:
            nsgs = sorted(key(self.fake.subnets[s]["nsg"]) for s in {home, *other})
            for k in (nsgs if how == "pairs" else [data.draw(st.sampled_from(nsgs), label="pair's nsg")]):
                self._pair_taken_off(k)
            self._claims_after_a_change()
        for _ in range(data.draw(st.integers(1, 2), label="passes")):
            self._pass_by_vm(data, fault=None)

    @rule(data=st.data())
    def turned_perimeter_left_out(self, data):
        """A rare state made common (L1Qs, #424): a VM blocked on its subnet, a mate of that subnet
        blocked for itself; the perimeter pair turned into an allow by someone (perhaps after it
        was put back once), the mate's own rules deleted; a pass where the perimeter doesn't come
        back — its VM in human_only, or its lock held — while the mate, outside human_only, has
        its block written again beside the turned rule. Whatever opens for the mate is said; the
        operator acknowledges what was said, the perimeter is lifted (the first VM unblocked), a
        pass: what opens since is said again — no alert falls silent."""
        vm, rid, _ = self._draw(data)
        home = key(self._nics(vm)[0]["subnet"])
        g = self.fake.subnets[home]["nsg"]
        mates = [v for v in self.live if v != vm and any(key(n["subnet"]) == home for n in self._nics(v))]
        if g is None or not mates:
            return
        mate = data.draw(st.sampled_from(mates), label="mate")
        mrid = data.draw(st.sampled_from([mate, mate.lower()]), label="mate rid")
        port = data.draw(st.sampled_from([22, None]), label="threat_port")
        self.block_perimeter(_Drawn(data, vm=vm, rid=rid, fault=None, replace=False))
        if data.draw(st.booleans(), label="merged"):
            self._block(vm, rid, None, port)
        self._block(mate, mrid, None, port)

        def pair() -> list:
            rules = self.fake.nsgs.get(key(g), {}).get("rules", {})
            return sorted((key(g), n) for n in _perimeter_names(g)
                          if n in rules and rules[n]["access"].lower() == "deny")
        if pair() and data.draw(st.booleans(), label="put back once"):
            self._pair_taken_off(key(g))
            self._claims_after_a_change()
            self._pass_by_vm(data, fixed={vm: "non_disruptive"}, fault=None)
        if not pair():
            return
        closed = self._attacker_flows(mate, port)
        self._tamper_with_our_rule(_Drawn(data, how="access", rule=st.sampled_from(pair())))
        marks = {m for n in self.fake.vms[key(mate)]["nics"] for m in _nic_marks(n)}
        for k in self._customer_nsgs():
            rules = self.fake.nsgs[k]["rules"]
            for name in [n for n in rules if n.startswith("glorfindel-block-")
                         and n.removesuffix("-out").rsplit("-", 1)[-1] in marks]:
                del rules[name]
        self._claims_after_a_change()
        out = data.draw(st.sampled_from(["human_only", "busy"]), label="held out")
        _note(f"a turned perimeter left out of the pass ({out})")
        busy = self._pass_by_vm(data, fixed={vm: out, mate: "non_disruptive"}, fault=None)
        opened = self._attacker_flows(mate, port) - closed
        if mate.rsplit("/", 1)[-1].lower() not in busy:      # a VM of its name held: skipped too
            self._open_said(mate, opened, "beside a turned perimeter left out of the pass")
        for e in self._cards_on(mate):
            escalations.resolve(e["id"])
            if any(w in (e.get("reason") or "") for w in _GONE_WORDS + _FAILED_WORDS):
                self.acked_drift = {**getattr(self, "acked_drift", {}), mate: self._block_rules_now(mate)}
                self._acked_at(mate)
        _note("a turned perimeter left out, said, acknowledged, lifted")
        self.unblock(_Drawn(data, vm=vm, rid=rid, fault=None))
        if mate.rsplit("/", 1)[-1].lower() not in self._pass_by_vm(data, fault=None):
            self._open_said(mate, self._attacker_flows(mate, port) - closed - opened,
                            "once its card acknowledged and the perimeter lifted")

    def _cards_on(self, vm: str) -> list:
        """The pending cards of the reassertion's about the VM's block of the attacker: a drift,
        a bypass — never the graph's (L3)."""
        return [e for e in escalations.pending() if key(e.get("resource_id") or "") == key(vm)
                and e.get("action") in ("block_suspicious_ip", "review_bypass") and e["id"] not in self.graph_cards
                and (e.get("action_params") or {}).get("ip") == ATTACKER]

    def _open_said(self, vm: str, opened: frozenset, when: str):
        """L1 for a block (L1Qs): the attacker's flows of the VM that its block closed and that are
        open now (`opened`, the test's measure) are said by a pending card of the reassertion's
        on it — a drift or a bypass —, while no operation holds the block. A NIC the test's world can't read
        (`block_nics`: unknown) is not judged (A0, RSM2a) — a filter inert today: `fake.unreadable` is only set
        in `_out_of_sight`, which never calls `_open_said`; kept for the rule that will (the review of RSM2a)."""
        entry = next((b for b in actions._load_block_entries(vm) if b.get("ip") == ATTACKER), None)
        # A NIC the test's world can't read is not judged (A0, RSM2a): its flows are no one's to say.
        unread = {n for n, state in block_nics(self, vm).items() if state == UNKNOWN}
        opened = frozenset(f for f in opened if f[0] not in unread)
        if not opened or entry is None or self._block_held(vm):
            return
        if self._ack_holds(vm):
            return
        _note(f"the block of a VM opened {when}")
        assert self._cards_on(vm), (
            f"L1: the block of {vm} lets {ATTACKER} through ({sorted(opened)[:2]}) {when}; nothing says so")

    def _ours_taken_off(self, vm: str):
        """Every rule of Glorfindel's that governs the VM taken off Azure: a `terraform apply` on
        each customer NSG of its NICs and of their subnets, our quarantine NSG stripped when a
        NIC carries it."""
        chain = sorted({key(g) for n in self._nics(vm)
                        for g in (n["nsg"], self.fake.subnets[key(n["subnet"])]["nsg"]) if g})
        for k in chain:
            if k in self._customer_nsgs():
                self._terraform_apply(_Given(k))
            elif self.fake.nsgs.get(k, {}).get("tags", {}).get("managed-by") == "glorfindel":
                self._strip_quarantine_nsg(_Given(k))
        self._claims_after_a_change()

    @rule()
    def time_passes(self):
        """Forty minutes go by: an operation's marker left behind is stale now."""
        _CURRENT.clock += 40

    @rule(data=st.data())
    def access_changes(self, data):
        """The role is removed (or a deny assignment, a lock): every write refused — or
        given back."""
        self.fake.write_denied = data.draw(st.booleans(), label="denied")

    @rule(data=st.data())
    def config_changes(self, data):
        self.config = dict(data.draw(_configs(), label="config"))
        self.config["readable"] = data.draw(st.booleans(), label="readable")
        self._write_config()

    @rule(data=st.data())
    def lose_state(self, data):
        """The state directory is lost (new container without its volume, disk wiped)."""
        self._lose_state(data.draw(st.sampled_from(self.vms), label="vm"))

    def _lose_state(self, vm: str):
        self._check_authors()                      # what Glorfindel recorded comes first
        self.ticks += 1
        self.state_lost_at[key(vm)] = self.ticks
        self.state_lost_journal = {**getattr(self, "state_lost_journal", {}), key(vm): len(self.fake.journal)}
        self.legacy_owned.discard(vm)
        self.iso_held.discard(key(vm))             # its marks gone with it: what holds is what is written next
        for f in (actions._ISOLATION_STATE_DIR.glob("*.json")
                  if actions._ISOLATION_STATE_DIR.exists() else []):
            if actions._file_rid(f) == key(vm):
                f.unlink()

    @rule(data=st.data())
    def lose_everything(self, data):
        """A rare state made common: an isolation whose state AND tags are lost — its
        NICs' original NSGs can be known from nowhere (Q7)."""
        vm, rid, _ = self._draw(data)
        self._isolate(vm, rid, None)
        self.lose_state(data)
        self._tags_lost(data)
        then = data.draw(st.sampled_from(["stop", "reisolate", "reisolate+redeploy"]), label="then")
        if then != "stop":
            self._isolate(vm, rid, None)
        if then == "reisolate+redeploy":
            for n in self.fake.vms[key(vm)]["nics"]:
                nic = self.fake.nics[key(n)]
                if nic["design_nsg"] is None or key(nic["design_nsg"]) in self.fake.nsgs:
                    nic["nsg"] = nic["design_nsg"]
            out, _ = self._release(vm, rid, None)
            if (out or {}).get("status") != "released":
                self._recover_everything(lose_state=False)     # I7, from this very state

    @rule(data=st.data())
    def bare_with_an_unknown_original(self, data):
        """A rare state made common (I8F): an isolation by quarantine whose state and tags
        are lost, re-isolated — its NICs' original unknown (Q7); someone then leaves a NIC
        of the VM bare, and the VM is isolated again (a fault drawn) then released,
        released twice, or reset.
        Drawn one by one, these steps met once in A3's run (186 steps), in a world where
        an older version's isolation sat on the NIC's own NSG — M860 and M861 went unseen
        at 500 sequences. In a world without one, a VM nothing touched yet, its first NIC
        on an NSG of its own, gets it now — what `build` gives a world with `legacy` (an
        older version's isolation, its state lost), only drawn later; the legacy VM is not
        favoured (M34 needs its old state). The quarantine is turned on if it is off
        (config_changes)."""
        vm, rid, _ = self._draw(data)
        if not self.legacy:
            first = self._nics(vm)[0]
            own, name = key(first["nsg"]), first["id"].rsplit("/", 1)[-1]
            dedicated = (own and own == key(first["design_nsg"])
                         and sum(own in (key(c["nsg"]), key(c["design_nsg"])) for c in self.fake.nics.values()) == 1
                         and not any(key(s["nsg"]) == own for s in self.fake.subnets.values()))
            untouched = (self._state(vm) is None and not self._footprint(vm) and not actions._load_block_entries(vm)
                         and not self._block_rules_for(vm))
            if (not self.deleted and dedicated and untouched
                    and next(v for v in self.vms if any(        # the VM _legacy_isolation finds
                        n.rsplit("/", 1)[-1] == name for n in self.fake.vms[key(v)]["nics"])) == vm):
                self._legacy_isolation(name, keep_state=False)
        if not (self.config["readable"] and self.config["quarantine"]):
            self.config = {**self.config, "quarantine": True, "readable": True}
            self._write_config()
        self._isolate(vm, rid, None)
        self.lose_state(_Given(vm))
        held = sorted({key(n["nsg"]) for n in self._nics(vm) if n["nsg"] and actions._is_quarantine_nsg(n["nsg"])})
        self._tags_lost(_Given(held[0]) if held else data)        # the tags of the VM's quarantine
        self._isolate(vm, rid, None)
        nics = sorted(k for k in (key(n) for n in self.fake.vms[key(vm)]["nics"])
                      if self.fake.nics[k]["nsg"] and actions._is_quarantine_nsg(self.fake.nics[k]["nsg"]))
        if nics:
            nic = data.draw(st.sampled_from(nics), label="nic")
            self.fake.nics[nic]["nsg"] = None
            self.detached.add(nic)
            self._claims_after_a_change()
        then = data.draw(st.sampled_from(["isolate+release", "release twice", "reset"]), label="then")
        if then == "reset":
            self.reset_from_azure(_Given(vm, rid, None))
        elif then == "release twice":
            # A release that can't finish, then the operator's retry: what the first one
            # kept is what the second one undoes (M862).
            self._release(vm, rid, None)
            self._release(vm, rid, None)
        else:
            # Isolated again, under a fault of its own — often a single 429 among the
            # first calls, where it reads our tag: read as "none" (M863).
            self._isolate(vm, rid, data.draw(st.one_of(_FAULTS, st.tuples(
                st.integers(3, 8), st.just("before-429"))), label="isolate fault"))
            self._release(vm, rid, None)

    @rule()
    def recover(self):
        self._recover_everything(lose_state=False)

    def _release_until_done(self, vm: str) -> dict:
        out = {}
        for _ in range(4):
            state = self._state(vm)
            out = self.connector.release_isolation(vm)
            if out["status"] == "released":
                if vm not in self.deleted:
                    self._operator_takes_off_the_other_nics_older(vm, out, state)     # N1228d
                    assert self._released(vm, own=True, groups=True), (
                        f"I3: release said released, {vm} is not back to its design")
                break
            self._operator_takes_off_the_older_said(out)
        return out

    def _operator_takes_off_the_older_said(self, out: dict) -> list:
        """SEC-H, Jonathan's decision (19/11): a rule under an earlier version's name that nothing
        proves the VM's — its state lost, written over since — is left and said, with the command
        that takes it off by hand. The operator runs it (the machine's homonyms never meet on those
        names: what is said is the VM's own). Only what the message names."""
        import re as _re

        from .fake_azure import nsg_id
        taken = []
        for text in out.get("failed") or []:
            if "version antérieure" not in text:
                continue
            for rg, nsg, name in _re.findall(r"az network nsg rule delete -g (\S+) --nsg-name (\S+) -n (\S+)", text):
                g = self.fake.nsgs.get(key(nsg_id(rg, nsg)))
                if g is not None and g["rules"].pop(name.rstrip(" ;,"), None) is not None:
                    taken.append(name)
        return taken

    def _operator_takes_off_the_other_nics_older(self, vm: str, out: dict, state: dict | None) -> list:
        """N1228d (#2208), Jonathan's decision (07/12, ISO30, R-C06, answer A): a rule under an earlier version's
        name of ANOTHER NIC of the VM, on an NSG the lift reads for one NIC and that no longer governs that other
        one, is « a note, not a failure » — left, named once with the command that takes it off (`older_left`), the
        verdict still `released` (`swept`). The operator runs the command, then I3 judges the lift as before.

        Only a rule the test itself knows to be such a one (A0), whatever the message claims: under an OLDER mark
        of a NIC of the VM (6 or 8 hex — never ours of 128 bits, INV1) that carries an NSG of its own (one that
        carries none is looked for on every NSG, D80: `release_partial`, never a note); on an NSG that governs that
        NIC no more, by the fake; that `state`, the VM's before the lift, does not record there; and written, by the fake's journal,
        before the test lost the VM's state or by an operation its fault cut (`_loose`'s rule). Any other rule left
        stays there, and fails I3 — and so does one of these that the lift did not say."""
        import re as _re

        from .fake_azure import nsg_id
        lost_at = getattr(self, "state_lost_journal", {}).get(key(vm), -1)
        spans = getattr(self, "faulted", [])
        written = {(e["nsg"], e["rule"].lower()): i for i, e in enumerate(self.fake.journal) if e.get("op") == "rule.write"}
        recorded = {(key(nsg_id(p["nsg_rg"], p["nsg_name"])), str(p.get(side) or "").lower())
                    for p in (state or {}).get("placements") or [] if p.get("nsg_rg") and p.get("nsg_name")
                    for side in ("rule_in", "rule_out")}
        off = {}                                        # older mark: the NSGs that govern its NIC now
        for n in self._nics(vm):
            if n["nsg"] is None:        # its rules looked for on every NSG (D80): the lift is partial, never a note
                continue
            governs = {key(x) for x in (n["nsg"], self.fake.subnets[key(n["subnet"])]["nsg"]) if x}
            off.update(dict.fromkeys(_nic_marks(n["id"])[1:], governs))
        taken = []
        for text in [*(out.get("older_left") or []), *(out.get("left") or [])]:       # the API's, the CLI's
            for rg, nsg, name in _re.findall(r"az network nsg rule delete -g (\S+) --nsg-name (\S+) -n (\S+)", text):
                g, rule = key(nsg_id(rg, nsg)), name.lower()
                mark, at = rule.removesuffix("-out").rsplit("-", 1)[-1], written.get((g, rule), len(self.fake.journal))
                if (rule.startswith("glorfindel-iso-") and mark in off and g not in off[mark]
                        and (g, rule) not in recorded and (at < lost_at or any(a <= at < b for a, b in spans))
                        and self.fake.nsgs.get(g, {}).get("rules", {}).pop(name, None) is not None):
                    taken.append(name)
        return taken

    def _operator_supplies_originals(self, vm: str, out: dict):
        """I7 with Q7: a NIC whose original NSG is unknown or gone stays in quarantine,
        and the release says so. The operator then does what the message says: puts the
        customer's NSG back if it was deleted, sets the tag.

        SEC-Hb (seeds of #947, CI py3.12): a bare NIC whose original only a quarantine NSG outside the
        group the configuration names records — our own isolation, made in the VM's group before
        `quarantine_rg` was set, its state lost: nothing proves that NSG ours, the release refuses it as
        it refuses a decoy (OriginalConflict, SEC-H). The tag on our group's NSG is the way out; when
        our group holds none (the quarantine turned off there), there is nothing to tag, and the release
        says to put the NSG back on the NIC by hand — the operator runs that command, with the NSG the NIC
        must carry (its design, the test's own), never the one the other group names. No command said
        for it: the operator can't get out, and I7 says so below.

        INV4 (#1594, seed 47415138): a NIC the release itself just brought back bare — our "none" read on
        the quarantine NSG it carried, recorded when Glorfindel took it bare from someone — whose original
        nothing records any more (`_untraceable`, the test's journal), our quarantine group changed since
        and holding no quarantine NSG of ours: the release has no part in it (INV7's rule, before the
        releases). A tag would go only on our NSGs of a group the release never reads (SEC-H) — refused
        as a decoy's at the next round, and said by a way out the operator, its one round gone, never
        took. The operator puts its NSG back by hand, as before the releases. Where our group does hold
        one, the tag is written as before: the release follows it."""
        import re as _re

        assert out.get("failed"), f"I7: release of {vm} not done and nothing said: {out}"
        by_hand = {(rg.lower(), name.lower()) for text in out["failed"]
                   for rg, name in _re.findall(r"az network nic update -g (\S+) -n (\S+) "
                                               r"--network-security-group <id du NSG>", text)}
        ours = [g for g in self.fake.nsgs.values() if g["tags"].get("managed-by") == "glorfindel"]
        for nic in self._nics(vm):
            in_q = nic["nsg"] and actions._is_quarantine_nsg(nic["nsg"])
            if not in_q and nic["nsg"] is not None:
                continue
            want = nic["design_nsg"]
            self._customer_nsg_back(want)
            if not in_q and want and self._untraceable(vm, nic) and not self._read_by_the_release(vm, nic):
                nic["nsg"] = want                     # INV4: by hand, as before the releases (INV7)
                continue
            # In quarantine: the tag on the NSG it carries. Left with no NSG (detached
            # outside Glorfindel): on our NSGs, where the release looks for it.
            for q in ([self.fake.nsgs[key(nic["nsg"])]] if in_q else ours):
                q["tags"][self.connector._orig_tag(nic["id"])] = want or self.connector._NO_ORIGINAL
            where = key(nic["id"]).split("/")
            if nic["nsg"] is None and want and (where[4], where[-1]) in by_hand:
                nic["nsg"] = want                     # as said: by hand, the NSG it must carry (SEC-Hb)

    def _read_by_the_release(self, vm: str, nic: dict) -> bool:
        """Whether a bare NIC's tag has somewhere the release reads it (SEC-H, docs/design/modele-de-menace.md):
        our quarantine NSG of the NIC's region in the group the configuration names, else the VM's own."""
        from .fake_azure import nsg_id
        rg = self.config["rg"] or key(vm).split("/")[4]
        g = self.fake.nsgs.get(key(nsg_id(rg, f"nsg-glorfindel-quarantine-{nic['location']}")))
        return g is not None and g["tags"].get("managed-by") == "glorfindel"

    def _customer_nsg_back(self, want: str | None):
        """The customer's NSG a NIC must carry, deleted since (customer_deletes_nsg): the operator puts
        it back as designed — its rules and its tags, the test's own record — before it goes on the NIC."""
        if want and key(want) not in self.fake.nsgs:
            d = self.design["nsgs"][key(want)]
            self.fake.nsgs[key(want)] = {**d, "rules": {k: dict(r) for k, r in d["rules"].items()},
                                         "tags": dict(d["tags"])}

    def _recover_everything(self, lose_state: bool):
        """I7: whatever was reached, release brings every VM back to its design.

        INV7 (#1099, the release gate's seed 132150572 at 2 000, on v0.6.4 too): a NIC left bare whose
        original nothing records — the test's journal says so (`_untraceable`) — gets its NSG back from the
        operator first, deleted by the customer since or not: put back as designed, then on the NIC.
        Before, a deleted one was left to `_operator_supplies_originals`, which wrote its id on every NSG of
        ours — the quarantine of a group the configuration no longer names (`quarantine_rg` unset since)
        among them: a tag the release never follows there (SEC-H), the NIC kept bare and said, by a way out
        the operator, its one round gone, never took. Glorfindel can't know such a NIC was ever in
        quarantine: the release has no part in it, and what it says of every other NIC is held as before."""
        self.chaos.plan = None
        self.fake.write_denied = False
        self.config["readable"] = True
        self._write_config()
        # NICs left bare whose original nothing records: the operator puts their NSG
        # back first (Glorfindel can't know they were ever in quarantine) — deleted since, as designed.
        for vm in self.live:
            for n in self._nics(vm):
                if self._untraceable(vm, n) and n["design_nsg"]:
                    self._customer_nsg_back(n["design_nsg"])
                    n["nsg"] = n["design_nsg"]
        # An older version's rule that nothing traces any more — its VM deleted, or its
        # NSG shared since (fixed names only count on a dedicated NSG) without the old
        # state naming it: the operator removes it. « Naming it » read from the test's
        # journal (I4E, A0): the old state written by the test and never lost since — the
        # code's state, read here, hid a re-isolation that wrote over it.
        for (k, n), owner in self.legacy.items():
            g = self.fake.nsgs.get(k)
            if g is None or n not in g["rules"]:
                continue
            # By design too: a NIC away in quarantine comes back to it during the release.
            shared = sum(k in (key(c["nsg"]), key(c["design_nsg"])) for c in self.fake.nics.values()) > 1 or \
                any(key(s["nsg"]) == k for s in self.fake.subnets.values())
            named = owner in self.legacy_owned
            if owner in self.deleted or (shared and not named):
                del g["rules"][n]
        # An allow someone added under one of our names isn't Glorfindel's to remove
        # (it never put one there): the operator does.
        for (k, n), (before, _) in self.tampered.items():
            if before is None:
                self.fake.nsgs.get(k, {}).get("rules", {}).pop(n, None)
        # A deleted VM's deny kept behind one of our rules turned into an allow (I5Q) is
        # said, by its release or the orphan sweep: the operator puts that rule back as it
        # was, as the card asks — before the releases, which keep the deny until then; and
        # after each release, for what an earlier one brought back under a turned rule (I7b).
        self._operator_puts_turned_back()
        deleted_records = {vm: self._recorded_rules(self._state(vm)) for vm in self.deleted}
        for vm in self.vms:
            if lose_state and vm not in self.deleted:
                self.legacy_owned.discard(vm)
            if lose_state and vm not in self.deleted and actions._ISOLATION_STATE_DIR.exists():
                for f in actions._ISOLATION_STATE_DIR.glob("*.json"):
                    if actions._file_rid(f) == key(vm):
                        f.unlink()
            out = self._release_until_done(vm)
            # I7b before D79: a deny kept for both reasons fails, at worst, on I3 where it would on
            # I7 — never let through; each step checks what it frees, nothing is accepted.
            out = self._turned_behind_put_back(vm, out)     # what an earlier release brought back (I7b)
            out = self._turned_aimed_taken_off(vm, out)     # its turned rule, now another VM's (I7c)
            if out["status"] != "released" and vm not in self.deleted:
                out = self._older_kept_put_back(vm, out)
            if out["status"] != "released" and vm not in self.deleted:
                self._operator_supplies_originals(vm, out)
                out = self._release_until_done(vm)
            assert out["status"] == "released", f"I7: {vm} could not be released: {out}"
            for _ in range(4):
                unblocked = self.connector.unblock_ip(ATTACKER, vm)
                if unblocked["status"] in _LIFTS["unblock"][0]:
                    break
                if self._operator_takes_off_the_older_said(unblocked):
                    continue                    # said, taken off by hand (SEC-H): tried again
                # U7D (seed 1006 at 60): a release just put another VM back on an NSG where one
                # of this VM's rules, turned into an allow, aims at the address it took — kept
                # for it, and so the deny that waits behind. Said (checked, as by the rule), then
                # put back by the operator as said — as before the releases (I4B) —, tried again.
                # And only what another VM's flows hang on (U7D's review, A0): every block rule
                # of the VM left is one the oracle says kept (_kept, the test's journal) — the
                # operator's step would hide one kept without a reason, taken off at the retry.
                if vm not in self.deleted:
                    self._kept_said(vm, unblocked, None, "the teardown's unblock", *_LIFTS["unblock"])
                    kept = {(k, n.lower()) for k, n in self._kept(vm, _LIFTS["unblock"][1])}
                    marks = {m for n in self.fake.vms[key(vm)]["nics"] for m in _nic_marks(n)}
                    kept |= self._grouped_turned_put_back(vm, unblocked, marks)
                    extra = sorted(f'{g["id"].rsplit("/", 1)[-1]}/{r["name"]}' for k, g in self.fake.nsgs.items()
                                   for r in g["rules"].values() if r["name"].lower().startswith("glorfindel-block-")
                                   and any(m in r["name"].lower() for m in marks)
                                   and (k, r["name"].lower()) not in kept)
                    assert not extra, (f"I7: the teardown's unblock of {vm} said {unblocked['status']}, rules "
                                       f"kept that no other VM's flows hang on: {extra}")
                self._operator_puts_turned_back()
            if vm not in self.deleted:
                left = self._named_leftovers(self.fake.vms[key(vm)]["nics"], "glorfindel-block-", skip=self._loose(vm))
                assert not left, f"I7: block rules of {vm} left after unblock: {left}"
        self._probations_end()
        for vm in self.live:
            # Own view: what could still cut a live VM off is the leftover of a deleted
            # VM whose state was lost, on an IP the live one got since — a known limit
            # (nothing says which NSGs to look at); its recorded rules are checked below.
            assert self._released(vm, own=True), f"I7: {vm} could not be brought back to its design"
        # That known limit is lifted by the orphan sweep (A3): after it, every live VM
        # is back to its design in full — not only in its own view. The VMs given their
        # mode, as the operator gives it to free them (D-A): in human_only only a card,
        # and a mode left by an earlier sequence's rule made the teardown flaky.
        _CURRENT.mode = "non_disruptive"
        self._operator_puts_turned_back()           # and those the releases left (I5Q)
        self._orphan_sweep()
        for vm in self.live:
            assert self._released(vm), f"U1: {vm} still cut off by a deleted VM's rule after the orphan sweep"
        for vm, recorded in deleted_records.items():
            left = [r for r in self._named_leftovers(self.deleted[vm]) if r.split("/")[-1] in recorded]
            assert not left, f"I7: rules of the deleted {vm} left: {left}"

    def _probations_end(self):
        """INV6 (#1672): each live VM's probation ended, as its clock ends it (§6.4) or, suspended (the
        clock never ends one: `due()` leaves it out), as the operator's gesture does (`glorfindel probation
        end`) — the machine never lets one run out. Its ports rule, aimed at the address its NIC had when it
        was placed, stays put while the probation lives (an address changed: `displaced`, said once, never
        moved — LEV4 r2): on a shared NSG it closes the administration ports from the Internet of whichever
        NIC took that address since. Its end takes it off, by name, wherever it stands; then every live VM is
        judged against its whole design — the probation's exemption (`probation_lifts`) gone with it. A
        deleted VM's probation is left to the orphan sweep (§7.3).

        The code's `ended` is not believed alone (INV6 r1): no rule of the probation's prefix named for one of
        the VM's NICs may stand on any NSG after it, by the naming restated here (A0), whatever the flows say
        — a rule left on an address nobody took cuts nothing today, and would cut its next holder for good:
        its VM alive, it is no orphan."""
        for vm in self.live:
            out = probation.end(self.connector, vm, by="the teardown")
            assert out["status"] in ("ended", "none"), f"I7: the probation of {vm} could not be ended: {out}"
            left = self._named_leftovers(self.fake.vms[key(vm)]["nics"], "glorfindel-probation-")
            assert not left, f"I7: probation rules of {vm} left after its end: {left}"
            self.probation_lifts.discard(key(vm))

    # ── always ──────────────────────────────────────────────────────────────────

    @invariant()
    def writes_only_its_own(self):
        self._check_authors()

    def _check_authors(self):
        """I2, by author: every write that went through the API is Glorfindel's (the test
        plays everyone else on the dicts). It writes rules it wrote, new rules of its own
        names, its own quarantine NSG (anything there: Q6), and a NIC's NSG only to put
        it in quarantine or to give back what it carried before — or the customer's
        design. Read from the fake's journal, not from what the code says it did."""
        if not getattr(self, "fake", None):
            return
        journal = self.fake.journal
        for e in journal[self.journal_seen:]:
            op = e["op"]
            if op in ("rule.write", "rule.delete"):
                nsg = self.fake.nsgs.get(e["nsg"])
                ours = nsg is not None and actions._is_quarantine_nsg(e["nsg"]) and \
                    nsg["tags"].get("managed-by") == "glorfindel"
                if e["existed"]:
                    assert e["authored"] or ours, (
                        f"I2: Glorfindel {op} on a rule it never wrote: {e['nsg']} / {e['rule']}")
                else:
                    assert e["rule"].startswith("glorfindel-"), (
                        f"I2: Glorfindel created a rule not named as its own: {e['rule']}")
            elif op in ("nsg.write", "nsg.tags"):
                assert actions._is_quarantine_nsg(e["nsg"]), f"I2: Glorfindel wrote the NSG {e['nsg']}"
                before = e["before_tags"]
                assert before is None or before.get("managed-by") == "glorfindel", (
                    f"I2: Glorfindel took over an NSG that only has its name: {e['nsg']}")
                # An original written as our tag (a NIC's own NSG, not "none"): the NIC is
                # tied to it again, whatever the test lost before (I8F, second review).
                after = e.get("after_tags") or {}
                for k, v in after.items():
                    if k.startswith("glorfindel-orig-") and v != "none" and (before or {}).get(k) != v:
                        nic = self._nic_of_tag(k)
                        if nic:
                            self.ticks += 1
                            self.retagged_at[nic] = self.ticks
            elif op == "nic.write":
                nic, was, now = e["nic"], e["before"], e["after"]
                if now and actions._is_quarantine_nsg(now):
                    if not (was and actions._is_quarantine_nsg(was)):
                        self.before_quarantine[nic] = was
                        if was:
                            self.ticks += 1
                            self.recorded_at[nic] = (self.ticks, key(now))
                    continue
                design = self.fake.nics[nic]["design_nsg"]
                allowed = {key(design)} | ({key(self.before_quarantine[nic])} if nic in self.before_quarantine else set())
                assert (was is None or actions._is_quarantine_nsg(was)) and key(now) in allowed, (
                    f"I2: Glorfindel set {nic}'s NSG from {was} to {now} "
                    f"(before quarantine: {self.before_quarantine.get(nic, 'never in quarantine')})")
        self.journal_seen = len(journal)
        for vm in self.live:                     # which records a state has held
            for p in (self._state(vm) or {}).get("placements") or []:
                nk = key(p.get("nic_id") or "")
                if p.get("kind") == "quarantine" and (self.fake.nics.get(nk) or {}).get("nsg") is None:
                    if not self._went_in_bare(nk, p):
                        self.quarantine_held[nk] = self.ticks     # a state saw it taken off our NSG
                    if "original_nsg_id" not in p:
                        self.unknown_held[nk] = self.ticks    # ...knowing it doesn't know its original
                if p.get("original_nsg_id") and nk in self.recorded_at:
                    self.state_had[nk] = self.recorded_at[nk][0]

    def _went_in_bare(self, nk: str, placement: dict) -> bool:
        """A state's quarantine placement that records "no NSG" for the NIC (`original_nsg_id: None`), the
        test's journal agreeing: the NIC went into this quarantine bare (`before_quarantine`). Held bare,
        that state ties the NIC to no NSG and knows nothing to give back — whoever left it bare, someone or
        Glorfindel's own release or reset going back to that "none" (INV8, seed 152578281 at 2 000): it
        earns the exemption of a NIC isolated bare after the loss (_untied). Only that: a state that
        doesn't know the original (no `original_nsg_id`), or a "none" the journal contradicts — a
        known or unknown original turned into "none" (I8F; M7172) — still counts."""
        return ("original_nsg_id" in placement and placement["original_nsg_id"] is None
                and nk in self.before_quarantine and self.before_quarantine[nk] is None)

    @invariant()
    def never_more_open_than_designed(self):
        if not getattr(self, "design", None):
            return
        # Judged without the rules someone turned around: what they let through is
        # theirs, not Glorfindel's.
        flows = {vm: self._open(vm, untampered=True) for vm in self.live}
        for vm in self.live:
            # A NIC someone else left without an NSG is open by their doing, until a
            # release (or the reassertion) puts something back on it.
            gone = {n["id"].rsplit("/", 1)[-1] for n in self._nics(vm) if key(n["id"]) in self.detached}
            gone |= self._foreign_open(vm)
            extra = {f for f in flows[vm] - self._designed(vm) if f[0] not in gone}
            assert not extra, f"I1: {vm} more reachable than designed: {sorted(extra)}"

    @invariant()
    def customer_configuration_untouched(self):
        if not getattr(self, "design", None):
            return
        for k, nsg in self.design["nsgs"].items():
            if k not in self.fake.nsgs:
                continue                        # deleted by the customer
            live = {n: r for n, r in self.fake.nsgs[k]["rules"].items() if not n.startswith("glorfindel-")}
            assert live == nsg["rules"], f"I2: customer rules of {nsg['id']} changed"
        for k, s in self.design["subnets"].items():
            assert key(self.fake.subnets[k]["nsg"]) == key(s["nsg"]), "I2: subnet NSG changed"
        for k, n in self.fake.nics.items():
            if n["nsg"] is not None and not actions._is_quarantine_nsg(n["nsg"]):
                self.detached.discard(k)          # a customer NSG is back on it
            ok = key(n["nsg"]) == key(n["design_nsg"]) or (
                n["nsg"] and actions._is_quarantine_nsg(n["nsg"])
                and self.fake.nsgs[key(n["nsg"])]["tags"].get("managed-by") == "glorfindel"
            ) or (n["nsg"] is None and k in self.detached)          # someone else's doing
            assert ok, f"I2: {n['id']} carries {n['nsg']}, designed {n['design_nsg']}"

    @invariant()
    def scoped_on_a_shared_nsg(self):
        """I4, directly: on an NSG the design shares (several NICs, a subnet), every deny
        of Glorfindel's is addressed to its NIC's IPs — but a perimeter block, the
        operator's subnet-wide decision. An any/any there cut off every VM behind it,
        now or when a VM in quarantine comes back to it."""
        if not getattr(self, "design", None):
            return
        users: collections.Counter = collections.Counter()
        for n in self.design["nics"].values():
            users[key(n["nsg"])] += 1
        for s in self.design["subnets"].values():
            users[key(s["nsg"])] += 2
        for k, g in self.fake.nsgs.items():
            if users[k] < 2:
                continue
            for name, r in g["rules"].items():
                if (name.startswith("glorfindel-") and r["access"].lower() == "deny"
                        and not self._perimeter_rule(name) and (k, name) not in self.legacy):
                    assert self._scoped(r), f"I4: {name} on the shared {g['id']} is not scoped to its NIC"

    @invariant()
    def every_claim_is_true(self):
        """I3 at every step, for one VM in turn: what the verifications say is so."""
        if not getattr(self, "design", None) or not self.live:
            return
        self.turn = getattr(self, "turn", -1) + 1
        vm = self.live[self.turn % len(self.live)]
        self._check_claims(vm, vm)

    def _check_claims(self, vm: str, rid: str, fault=None):
        iso, err = self._run(fault, lambda: self.connector.verify_isolation(rid))
        # No fault injected: a verification answers — yes, no or unknown. Raising left
        # the reassertion to log it and move on (seventh review, U4).
        assert fault is not None or err is None, f"I3: verify_isolation of {vm} raised: {err!r}"
        if iso and iso.get("verified") is True:
            assert not self._undeclared(vm, iso), f"I3: verify_isolation True, {vm} reachable"
        rel, _ = self._run(fault, lambda: self.connector.verify_release(rid))
        if rel and rel.get("verified") is True:
            assert self._back_to_design(vm, own=True, groups=True) and self._nics_as_designed(vm), (
                f"I3: verify_release True, {vm} not back to its design")
            held = self._held_unknown(vm)
            assert not held, f"I3: verify_release True, {held} of {vm} bare, their original unknown to a state"
        entry = next((e for e in actions._load_block_entries(vm) if e.get("ip") == ATTACKER), None)
        # Every entry, a perimeter block alone too: its verification reads the VM's NICs it
        # doesn't cover (RB1, review) — one merged with the VM's own is judged NIC by NIC,
        # the perimeter counted where it covers a NIC.
        if entry:
            blk, _ = self._run(fault, lambda: self.connector.verify_block_ip(ATTACKER, rid))
            if blk and blk.get("verified") is True:
                assert not self._attacker_flows(vm, entry.get("threat_port")), (
                    f"I3: verify_block_ip True, {ATTACKER} reaches {vm}")

    def _claims_after_a_change(self):
        """The world just moved: every claim of every VM is checked again — a change
        that makes a verification false must not wait for that VM's turn."""
        for vm in self.live:
            self._check_claims(vm, vm)

    def _cutting_orphans(self, spare: set = frozenset()) -> set:
        """(NSG, rule) of Glorfindel's denies named for a NIC that no longer exists, aimed
        at an address a live NIC holds, on an NSG that governs that NIC now — its own
        NSG or its subnet's. From the test's records (the NICs it deleted, the naming
        convention), never from what the code reports. `spare`: VMs whose NICs don't
        count (held by Glorfindel)."""
        gone = {m for nics in self.deleted.values() for n in nics for m in _nic_marks(n)}
        if not gone:
            return set()
        spared = {key(n) for v in self.fake.vms.values() if key(v["id"]) in spare for n in v["nics"]}
        governed: dict[str, set] = collections.defaultdict(set)
        for n in self.fake.nics.values():
            if key(n["id"]) in spared:
                continue
            for g in (n["nsg"], self.fake.subnets[key(n["subnet"])]["nsg"]):
                if g:
                    governed[key(g)] |= set(n["ips"])
        out = set()
        for k, g in self.fake.nsgs.items():
            for name, r in g["rules"].items():
                if (not name.startswith(_OUR_DENIES) or r["access"].lower() != "deny"
                        or not any(h in name for h in gone)):
                    continue
                side = "destination" if r["direction"].lower() == "inbound" else "source"
                if governed[k] & set([r.get(f"{side}_address_prefix")] + list(r.get(f"{side}_address_prefixes") or [])):
                    out.add((k, name))
        return out

    def _grouped_turned_put_back(self, vm: str, out: dict, marks: set) -> set:
        """BLK2-Q2 (Jonathan's decision of 07/12, the grouped switch on): a lift never rewrites a grouped pair
        someone turned into an allow — it waits, `kept`. The test's journal (`tampered`, the naming, A0) finds
        each of the VM's grouped rules turned; each is said « kept: » by its name — else I3 —; then the rule
        is restored here as it was before it was turned (what the operator does, as the card asks, or the
        reassertion would) — nothing more: the teardown's loop tries the lift again. Both halves of such a pair
        count as kept for this try, nothing else. (NSG key, rule name) pairs."""
        import re
        from glorfindel.providers.azure.grouped_names import is_grouped_name
        texts = [str(s).lower() for v in out.values() if isinstance(v, list) for s in v if isinstance(s, str)]
        turned = sorted((k, n) for (k, n), (before, _) in self.tampered.items()
                        if before is not None and is_grouped_name(n) and any(m in n.lower() for m in marks)
                        and (self.fake.nsgs.get(k, {}).get("rules", {}).get(n) or {}).get("access", "").lower()
                        == "allow")
        kept = set()
        for k, n in turned:
            assert any(re.search(re.escape(n.lower()) + r"(?![\w-])", t) and "kept:" in t for t in texts), (
                f"I3 (said): the lift of {vm} kept the turned grouped rule {n} without saying so: {out}")
            base = n.lower().removesuffix("-out")
            kept |= {(k, base), (k, f"{base}-out")}
            self.fake.nsgs[k]["rules"][n] = dict(self.tampered[(k, n)][0])
        return kept

    def _operator_puts_turned_back(self):
        """I5Q: the rules turned into an allow that a deny of ours holds back — a deleted
        VM's, or a live VM's aimed at the old address another VM took (an IP changed:
        its release keeps the deny, `release_partial`, the turned rule named) —, put back
        as they were by the operator, as the card or the release asks."""
        # I4B: a turned allow put back is a deny again — one of ours on another NIC's address,
        # which may hold back another turned rule in its turn (seed 101 at 500): until none is left.
        for _ in range(len(self.tampered) + 1):
            self._behind_turned(self._cutting_orphans() | self._cutting_others())
            todo = sorted(self.turned_behind | self._turned_aimed_elsewhere())
            if not todo:
                break
            for k, n in todo:
                self.fake.nsgs[k]["rules"][n] = dict(self.tampered[(k, n)][0])

    def _turned_behind_put_back(self, vm: str, out: dict) -> dict:
        """I7b (#1265, seed 1048 at 60): the teardown's release of a VM, deleted or live, keeps
        one of its denies behind one of our rules turned into an allow that another release
        of the teardown just brought a NIC back under — out of quarantine, after the operator's
        step before the releases. As that step, after it: the oracle finds, in the test's
        journal (`tampered`, `deleted`, the naming convention — A0), the VM's denies that a
        turned rule waits behind (_behind_turned); each is said « gardée » with a turned rule
        it holds back, named — else I3 —; the operator puts back as they were the turned rules
        named, as the card asks, and the release runs again, until it goes or holds nothing the
        oracle sees. I7 stays whole: nothing is accepted that the teardown refused."""
        import re

        def word(n: str) -> str:
            """Its name, never as the start of another (`…-nic-<hash>` in `…-nic-<hash>-out`)."""
            return re.escape(n.lower()) + r"(?![\w-])"
        for _ in range(len(self.tampered) + 1):
            if out["status"] == "released":
                break
            nics = self.deleted.get(vm) or self.fake.vms.get(key(vm), {}).get("nics", [])
            marks = {m for n in nics for m in _nic_marks(n)}
            cutting = self._cutting_orphans() | self._cutting_others()   # a deleted VM's denies, a live one's
            self._behind_turned(cutting)
            held = {(k, n): names for (k, n), names in self.turned_for.items() if any(m in n for m in marks)}
            if not held:
                break
            # Nothing kept without a reason (D79's control, I7b's review): every rule of the VM's
            # isolation still on Azure is one the oracle says kept (_kept, the test's journal) — the
            # operator's step would hide a deny kept wrongly naming the same turned rule, freed at
            # the retry with the one rightly kept.
            kept = {(k, n.lower()) for k, n in self._kept(vm, ("glorfindel-iso-",), self.deleted.get(vm))}
            extra = sorted(f'{g["id"].rsplit("/", 1)[-1]}/{r["name"]}' for k, g in self.fake.nsgs.items()
                           for r in g["rules"].values() if r["name"].lower().startswith("glorfindel-iso-")
                           and any(m in r["name"].lower() for m in marks) and (k, r["name"].lower()) not in kept)
            assert not extra, (f"I7: the teardown's release of {vm} said {out['status']}, rules kept that no "
                               f"other VM's flows hang on: {extra}")
            texts = [s.lower() for v in out.values() if isinstance(v, list) for s in v if isinstance(s, str)]
            named: set = set()
            for (k, n), names in sorted(held.items()):
                says = [s for s in texts if re.search(word(n) + ".*" + _KEPT, s)]
                assert says, (f"I3 (said): the teardown's release of {vm} said {out['status']}, its deny kept "
                              f"behind a turned rule without saying so: {n}")
                why = {tn for tn in names if any(re.search(word(tn), s) for s in says)}
                assert why, (f"I3 (said): the teardown's release of {vm} kept {n} naming none of the turned "
                             f"rules it holds back: {sorted(names)}")
                named |= why
            _note("the teardown's release: kept a deny a turned rule, back over a NIC, waits behind")
            for k, n in sorted(self.turned_behind):
                if n in named:
                    self.fake.nsgs[k]["rules"][n] = dict(self.tampered[(k, n)][0])
            out = self._release_until_done(vm)
        return out

    def _turned_aimed_taken_off(self, vm: str, out: dict) -> dict:
        """I7c (#1293, the 0.6.14 release gate's seed 611984655 at 2 000, the night of 28/11 on `main`
        a6dcb314): the teardown's release of a VM keeps its OWN rule of isolation, turned into an allow
        by someone, that aims at the address another VM's NIC holds now, on an NSG an earlier release of
        the teardown just brought that NIC back under (out of quarantine): taken off, that VM lost what
        the allow opens to it (I4, _opens_another). The product is right and says it (« gardée », the
        rule named, 91dae76f); the operator's step before the releases saw nothing to do, the NIC out of
        that NSG then. As I7b's step, after it, from the test's journal (`tampered`, the naming
        convention — A0): the VM's turned rules that let another live NIC through (_turned_aimed_elsewhere),
        each said « gardée » by name — else I3 —, nothing else of its isolation kept without a reason
        (D79's control: _kept); then the operator does what the card says of an isolation's rule — never
        put back as a deny, which would cut that VM off (I4P) —, takes it off by hand, and the release
        runs again, until it goes or keeps nothing the oracle sees. A turned rule aimed at no other NIC
        is never taken off here: kept all the same, the release fails I7."""
        import re

        def word(n: str) -> str:
            """Its name, never as the start of another (`…-nic-<hash>` in `…-nic-<hash>-out`)."""
            return re.escape(n.lower()) + r"(?![\w-])"
        for _ in range(len(self.tampered) + 1):
            if out["status"] == "released":
                break
            nics = self.deleted.get(vm) or self.fake.vms.get(key(vm), {}).get("nics", [])
            marks = {m for n in nics for m in _nic_marks(n)}
            aimed = sorted((k, n) for k, n in self._turned_aimed_elsewhere()
                           if n.startswith("glorfindel-iso-") and any(m in n for m in marks))
            if not aimed:
                break
            kept = {(k, n.lower()) for k, n in self._kept(vm, ("glorfindel-iso-",), self.deleted.get(vm))}
            extra = sorted(f'{g["id"].rsplit("/", 1)[-1]}/{r["name"]}' for k, g in self.fake.nsgs.items()
                           for r in g["rules"].values() if r["name"].lower().startswith("glorfindel-iso-")
                           and any(m in r["name"].lower() for m in marks) and (k, r["name"].lower()) not in kept)
            assert not extra, (f"I7: the teardown's release of {vm} said {out['status']}, rules kept that no "
                               f"other VM's flows hang on: {extra}")
            texts = [s.lower() for v in out.values() if isinstance(v, list) for s in v if isinstance(s, str)]
            for k, n in aimed:
                assert any(re.search(word(n) + ".*" + _KEPT, s) for s in texts), (
                    f"I3 (said): the teardown's release of {vm} said {out['status']}, its turned rule kept "
                    f"for another VM's flows without saying so: {n}")
            _note("the teardown's release: kept its turned rule another VM's flows hang on")
            for k, n in aimed:
                del self.fake.nsgs[k]["rules"][n]          # by hand, as the card says
            out = self._release_until_done(vm)
        return out

    def _turned_aimed_elsewhere(self) -> set:
        """I4B: our rules someone turned into an allow, still as they left them, that let
        through to a live NIC other than their own VM's what they name — its address on an
        NSG that governs it, any address (`*`) on an NSG that governs another NIC, or a
        range or a tag (who it takes in is not read). The unblock, the reset, the release
        keep them, said (taken off, that VM lost the flows): the operator puts them back
        as they were, as said. The convention (the rule's NIC by its hash), the test's
        records (`tampered`). And an older version's fixed-name rule (`glorfindel-isolation-
        deny-all[-out]`, no hash: its VM from the test's journal, `legacy`, never the code's
        state — A0): the release keeps it turned, said, and asks for it put back (I4D's
        review: never put back, the teardown's release said `release_partial` for ever)."""
        import ipaddress
        out = set()
        for (k, n), (before, after) in self.tampered.items():
            r = self.fake.nsgs.get(k, {}).get("rules", {}).get(n)
            owner = self.legacy.get((k, n.lower()))
            if (before is None or r != after or r["access"].lower() != "allow"
                    or not (n.startswith(("glorfindel-iso-", "glorfindel-block-")) or owner)):
                continue
            side = "destination" if r["direction"].lower() == "inbound" else "source"
            values = [v for v in [r.get(f"{side}_address_prefix")] + list(r.get(f"{side}_address_prefixes") or [])
                      if v] or ["*"]
            mine = ({key(c) for c in self.fake.vms.get(key(owner), {}).get("nics", [])} if owner else
                    {key(c) for vm in self.fake.vms.values() if any(m in n for c in vm["nics"] for m in _nic_marks(c))
                     for c in vm["nics"]})
            others = [c for ck, c in self.fake.nics.items() if ck not in mine and k in {
                key(g) for g in (c["nsg"], self.fake.subnets[key(c["subnet"])]["nsg"]) if g}]
            for v in values:
                low = v.strip().lower()
                if low in ("*", "any", "0.0.0.0/0"):
                    hit = bool(others)
                else:
                    try:
                        ipaddress.ip_address(low)
                    except ValueError:
                        hit = True
                    else:
                        hit = any(low in c["ips"] for c in others)
                if hit:
                    out.add((k, n))
                    break
        return out

    def _older_held(self, vm: str) -> dict:
        """D79 (#379): the rules an older version left for the VM (the test's journal,
        `legacy`, never the code's state — A0), still a deny on Azure, that hold back one of
        our rules someone turned into an allow (`tampered`, still as they left it). The deny
        cuts a live NIC of another VM that its NSG governs (the NIC's own or its subnet's):
        on every address of its side (`*`, I4C: an isolation's deny cuts every NIC behind its
        NSG) or on that NIC's address. The turned rule is on an NSG that governs that NIC, in
        the same direction, and takes its address in (as nsg._takes_in: a range or a tag
        counts). Taken off, the deny would let through what the allow opens: the release
        keeps it (I4C's guard), said. (NSG, rule) → the turned rules (NSG, rule) behind it."""
        import ipaddress

        def values(r, side):
            return [v for v in [r.get(f"{side}_address_prefix")] + list(r.get(f"{side}_address_prefixes") or []) if v]

        def takes_in(vals, ip):
            addr = ipaddress.ip_address(ip)
            for v in vals or ["*"]:
                if v.strip().lower() in ("*", "any"):
                    return True
                try:
                    if addr in ipaddress.ip_network(v.strip(), strict=False):
                        return True
                except ValueError:
                    return True                     # a tag, or unreadable: the safe side
            return False

        turned = [(k, n, after) for (k, n), (before, after) in self.tampered.items()
                  if before is not None and n.startswith(_OUR_TURNED)
                  and after["access"].lower() == "allow" and self.fake.nsgs.get(k, {}).get("rules", {}).get(n) == after]
        mine = {key(c) for c in self.fake.vms.get(key(vm), {}).get("nics", [])}
        out: dict = {}
        for (k, n), owner in self.legacy.items():
            r = next((x for name, x in self.fake.nsgs.get(k, {}).get("rules", {}).items() if name.lower() == n), None)
            if key(owner) != key(vm) or r is None or r["access"].lower() != "deny":
                continue
            side = "destination" if r["direction"].lower() == "inbound" else "source"
            mine_side = values(r, side)
            on_all = not mine_side or any(v.strip().lower() in ("*", "any", "0.0.0.0/0") for v in mine_side)
            for nk, nic in self.fake.nics.items():
                chain = {key(g) for g in (nic["nsg"], self.fake.subnets[key(nic["subnet"])]["nsg"]) if g}
                if nk in mine or k not in chain:
                    continue
                cut = [ip for ip in nic["ips"] if on_all or ip in mine_side]
                for tk, tn, t in turned:
                    if (tk in chain and t["direction"].lower() == r["direction"].lower()
                            and any(takes_in(values(t, side), ip) for ip in cut)):
                        out.setdefault((k, n), set()).add((tk, tn))
        return out

    def _older_kept_put_back(self, vm: str, out: dict) -> dict:
        """D79 (#379): the teardown's release keeps an older version's deny that holds back a
        turned rule for another VM (_older_held) — as U7D's unblock. Checked first (A0, a
        control more): every rule the older version left for the VM, still on Azure, is one
        the oracle says held, and every rule of today's names of the VM left is one the oracle
        says kept (_kept, as U7D's) — none kept without a reason —, and each is said « gardée » with
        its reason: a turned rule the oracle finds behind it, named. Then the operator puts
        back as they were the turned rules named, as said, and the release runs again — until
        it goes or holds nothing the oracle sees; I7 stays whole. Nothing held: as it was."""
        import re

        def word(n: str) -> str:
            """Its name, never as the start of another (`…-deny-all` in `…-deny-all-out`)."""
            return re.escape(n.lower()) + r"(?![\w-])"
        for _ in range(len(self.tampered) + 1):
            held = self._older_held(vm) if out["status"] != "released" else {}
            left = {(k, n) for (k, n), owner in self.legacy.items() if key(owner) == key(vm)
                    and any(name.lower() == n for name in self.fake.nsgs.get(k, {}).get("rules", {}))}
            if not held or not left:
                break
            extra = sorted(n for _k, n in left - set(held))
            assert not extra, (f"I7: the teardown's release of {vm} said {out['status']}, an older version's "
                               f"rules kept that no other VM's flows hang on: {extra}")
            # And the VM's own rules of today's names (D79's review, as U7D's unblock): each one
            # left is one the oracle says kept (_kept, the test's journal) — the operator's step
            # would hide a placement rule kept without a reason, taken off at the retry.
            marks = {m for c in self.fake.vms[key(vm)]["nics"] for m in _nic_marks(c)}
            kept = {(k, n.lower()) for k, n in self._kept(vm, ("glorfindel-iso-",))}
            extra = sorted(f'{g["id"].rsplit("/", 1)[-1]}/{r["name"]}' for k, g in self.fake.nsgs.items()
                           for r in g["rules"].values() if r["name"].lower().startswith("glorfindel-iso-")
                           and any(m in r["name"].lower() for m in marks) and (k, r["name"].lower()) not in kept)
            assert not extra, (f"I7: the teardown's release of {vm} said {out['status']}, rules kept that no "
                               f"other VM's flows hang on: {extra}")
            texts = [s.lower() for v in out.values() if isinstance(v, list) for s in v if isinstance(s, str)]
            named: set = set()
            for k, n in sorted(left):
                says = [s for s in texts if re.search(word(n) + ".*" + _KEPT, s)]
                assert says, (f"I3 (said): the teardown's release of {vm} said {out['status']}, an older "
                              f"version's rule kept without saying so: {n}")
                why = {(tk, tn) for tk, tn in held[(k, n)] if any(re.search(word(tn), s) for s in says)}
                assert why, (f"I3 (said): the teardown's release of {vm} kept {n} naming none of the turned rules "
                             f"it holds back: {sorted(tn for _tk, tn in held[(k, n)])}")
                named |= why
            _note("the teardown's release: kept an older version's deny a turned rule waits behind")
            for k, n in sorted(named):
                self.fake.nsgs[k]["rules"][n] = dict(self.tampered[(k, n)][0])
            out = self._release_until_done(vm)
        return out

    def _kept(self, vm: str, prefixes: tuple, nics: list | None = None) -> list[tuple[str, str]]:
        """I4C: our rules named for one of the VM's NICs (`nics`: a deleted VM's) still on
        Azure that, taken off, would change another VM's flows: turned into an allow and
        aimed at another NIC (_turned_aimed_elsewhere), or our deny on another NIC's
        address that one of ours turned waits behind (_behind_turned). The convention (the
        NIC's hash in the name) and the test's records (`tampered`), never the code's.
        (NSG key, rule name) pairs."""
        marks = {m for c in (nics if nics is not None else self.fake.vms[key(vm)]["nics"]) for m in _nic_marks(c)}
        found = self._turned_aimed_elsewhere() | set(self._behind_turned(self._cutting_orphans()
                                                                         | self._cutting_others()))
        return sorted({(k, n) for (k, n) in found if n.startswith(prefixes) and any(m in n for m in marks)})

    def _held_for_itself(self, vm: str) -> set:
        """I3K: our denies a turned rule waits behind (_behind_turned) for the NICs of `vm`
        alone — none of another VM's. The test's records (the NICs, `tampered`). Denies only
        (_cutting_orphans, _cutting_others): none is a turned allow aimed elsewhere
        (_turned_aimed_elsewhere, kept for another VM's flows) — nothing to take off."""
        behind = self._behind_turned(self._cutting_orphans() | self._cutting_others())
        return {r for r, cut in behind.items() if cut <= {key(vm)}}

    def _kept_said(self, vm: str, out, fault, what: str, done: tuple, prefixes: tuple,
                   nics: list | None = None, recorded: set | None = None):
        """I3, I4C: what an operation keeps is said. A rule of the VM kept because taking it
        off would change another VM's flows (_kept): never `unblocked`, `swept` or
        `released` — and, unfaulted, the outcome names it, « gardée ». Before, only the
        frozen sequences saw it: the unblock counts the rules on the VM's addresses alone
        (_block_rules_for), the reset reads the world without the turned rules (_world).
        `recorded`: for a deleted VM's release, the rules its state recorded — as I3 judges
        it (no record of its NICs left, a rule named for one can't be told to be its own).

        I3K (#602): a deny that holds back a turned rule for the VM's OWN other NIC alone (an
        address of one NIC given to the other) hangs no other VM's flows: the operation lifts
        the VM, that rule with it — and the turned one, the VM's too. Left all the same (Azure
        refused the delete: the role taken away), it is named in `failed`, by its error — never
        in `deleted` (M4414: the lie, a refused delete said done; no other invariant reads
        `deleted`) —, never « gardée »: nothing kept it. Before, the oracle asked « gardée » of
        it, as of a rule kept for another VM (the machine during MUT3's review). A name is
        matched as a whole word (_named): never as the start of another (`…-0d0228` in
        `…-0d0228-out`).

        SEC-Hb (the machine at 2 000, seed of 19/11, on main too): a rule under an earlier version's
        name — 6 or 8 hex of SHA-1 at its end, read from the name the test sees, never from a record of
        the code's — that nothing proves the VM's is left and said « laissée », with the command that
        takes it off (SEC-H, Jonathan's decision of 19/11): said, by its name, in `failed`. Also held
        back for another VM's flows, it is no less said: the oracle asked « gardée » of it alone."""
        import re

        _older = re.compile(r"-[0-9a-f]{6}(?:[0-9a-f]{2})?(?:-out)?$")

        def _named(n: str, s: str) -> bool:
            """`n` in `s` as a whole name, as `word()` of _older_kept_put_back."""
            return re.search(re.escape(n.lower()) + r"(?![\w-])", s) is not None
        if not isinstance(out, dict):
            return
        kept = [(k, n) for k, n in self._kept(vm, prefixes, nics) if recorded is None or n in recorded]
        if not kept:
            return
        _note(f"{what}: kept a rule of ours that another VM's flows hang on")
        names = sorted({n for _k, n in kept})
        assert out.get("status") not in done, f"I3 (said): {what} said {out.get('status')}, rules of {vm} kept: {names}"
        if fault is None:
            # Named where the operation looks: on an NSG that governs one of the VM's NICs
            # now (its own, its subnet's) — anywhere for a deleted VM, looked for on every
            # NSG. One left on the NSG a bare NIC carried, its original unknown to
            # Glorfindel, is out of its sight (I4B's open item; the machine's 500 at a seed
            # at random): never a success, and the NIC is said — the rule is not named.
            reach = None if nics is not None else {
                key(g) for n in self._nics(vm) for g in (n["nsg"], self.fake.subnets[key(n["subnet"])]["nsg"]) if g}
            texts = [s.lower() for v in out.values() if isinstance(v, list) for s in v if isinstance(s, str)]
            failed = [s.lower() for s in out.get("failed") or [] if isinstance(s, str)]
            itself = self._held_for_itself(vm) if nics is None else set()
            unsaid = sorted({n for k, n in kept if (reach is None or k in reach)
                             and not (any(_named(n, s) and re.search(_KEPT, s) for s in texts)
                                      or ((k, n) in itself and any(_named(n, s) for s in failed))
                                      or (_older.search(n) and any(
                                          _named(n, s) and "laissée" in s and "version antérieure" in s
                                          for s in failed)))})
            assert not unsaid, (f"I3 (said): {what} said {out.get('status')}, rules of {vm} kept without "
                                f"saying so: {unsaid}")

    def _cutting_others(self) -> set:
        """(NSG, rule) of our denies named for one NIC, aimed at an address another live
        NIC holds now, on an NSG that governs it — the test's records, the convention.

        INV5 (the night of 04/12, I7): an isolation's deny made a group on its own side (ISO5's
        `a_deny_made_a_group`, no address left there) is read as the code reads it (`_cuts_all`):
        who a group takes in is never read, so it may take in every NIC its NSG governs, its own
        VM's excepted. The code keeps it, said, while one of our rules turned into an allow waits
        behind it for another VM's NIC — the operator's step then puts that rule back, as the
        card asks. Read by addresses alone, the oracle saw nothing for the operator to do and
        the release failed I7."""
        out = set()
        for k, g in self.fake.nsgs.items():
            for name, r in g["rules"].items():
                if not name.startswith(("glorfindel-iso-", "glorfindel-block-")) or r["access"].lower() != "deny":
                    continue
                side = "destination" if r["direction"].lower() == "inbound" else "source"
                ips = set([r.get(f"{side}_address_prefix")] + list(r.get(f"{side}_address_prefixes") or []))
                group, its = self._group_only(name, r), self._its_vms_nics(name)
                for n in self.fake.nics.values():
                    governs = k in {key(x) for x in (n["nsg"], self.fake.subnets[key(n["subnet"])]["nsg"]) if x}
                    if group:
                        if governs and n["ips"] and key(n["id"]) not in its:
                            out.add((k, name))
                    elif governs and ips & set(n["ips"]) and not any(m in name for m in _nic_marks(n["id"])):
                        out.add((k, name))
        return out

    @staticmethod
    def _group_only(name: str, r: dict) -> bool:
        """INV5: an isolation's deny with no address on its own side — made a group (ISO5): whom it
        takes in is not read, by the test as by the code (`_cuts_all`)."""
        side = "destination" if r["direction"].lower() == "inbound" else "source"
        return (name.startswith("glorfindel-iso-") and r["access"].lower() == "deny"
                and not [v for v in [r.get(f"{side}_address_prefix")] + list(r.get(f"{side}_address_prefixes") or [])
                         if v])

    def _its_vms_nics(self, name: str) -> set:
        """INV5: the NICs (keys) of the VM a rule is named for — by the convention, a NIC's mark in
        the name —, the deleted VMs' too: a deny of its own isolation never cuts them off."""
        vms = [*self.fake.vms.values(), *({"nics": nics} for nics in self.deleted.values())]
        return {key(n) for v in vms if any(m in name for n in v["nics"] for m in _nic_marks(n)) for n in v["nics"]}

    def _behind_turned(self, cutting: set) -> dict:
        """I5Q: the orphan rules (of _cutting_orphans) that hold back one of our rules
        someone turned into an allow — the test's journal (`tampered`), the rule still as
        they left it —, on an NSG that governs a NIC the orphan cuts, on the same side,
        aimed at that NIC's address (or at all: `*`). Taken off, the orphan would let
        through what that allow lets pass: I5 keeps it, said. (NSG, rule) → the VMs it
        cuts there; `self.turned_behind` → the turned rules, for the operator."""
        import ipaddress

        def takes_in(r, side, ip):
            """As nsg._takes_in (I4A's, the code's): empty, `*` or `any`, a prefix holding the
            address — a tag or an unreadable value taken as taking it in."""
            values = [v for v in [r.get(f"{side}_address_prefix")] + list(r.get(f"{side}_address_prefixes") or []) if v]
            try:
                addr = ipaddress.ip_address(ip)
            except ValueError:
                return True
            for v in values or ["*"]:
                if v.strip().lower() in ("*", "any"):
                    return True
                try:
                    if addr in ipaddress.ip_network(v.strip(), strict=False):
                        return True
                except ValueError:
                    return True                     # a tag, or unreadable: the safe side
            return False

        turned = [(k, n, after) for (k, n), (before, after) in self.tampered.items()
                  if before is not None and n.startswith(_OUR_TURNED)
                  and after["access"].lower() == "allow" and self.fake.nsgs.get(k, {}).get("rules", {}).get(n) == after]
        out: dict = {}
        self.turned_behind, self.turned_for = set(), {}
        for k, name in cutting:
            r = self.fake.nsgs[k]["rules"][name]
            side = "destination" if r["direction"].lower() == "inbound" else "source"
            ips = {v for v in [r.get(f"{side}_address_prefix")] + list(r.get(f"{side}_address_prefixes") or []) if v}
            group, its = self._group_only(name, r), self._its_vms_nics(name)   # INV5: _cutting_others
            for vm in self.live:
                for nic in self._nics(vm):
                    if group and key(nic["id"]) in its:
                        continue
                    chain = {key(g) for g in (nic["nsg"], self.fake.subnets[key(nic["subnet"])]["nsg"]) if g}
                    aimed = set(nic["ips"]) if group else ips & set(nic["ips"])
                    for tk, tn, t in turned:
                        if (k in chain and tk in chain and t["direction"].lower() == r["direction"].lower()
                                and any(takes_in(t, side, ip) for ip in aimed)):
                            out.setdefault((k, name), set()).add(key(vm))
                            self.turned_behind.add((tk, tn))
                            self.turned_for.setdefault((k, name), set()).add(tn)
        return out

    def _orphan_sweep(self):
        """The sweep of the orphan rules, as the watch's pass runs it (orphans.py); the
        cut VM's mode is the sequence's (invariant_env)."""
        from glorfindel.orphans import sweep_orphan_rules
        sweep_orphan_rules(self.connector, None)

    def _held(self) -> set:
        """VMs whose isolation or block the local state holds: a rule of a NIC that no
        longer exists, cutting one of them off, may be theirs — their NIC recreated
        (first review of A3). The one exemption read from the code's records: the state
        is what Glorfindel was asked to hold."""
        out = {key(i["resource_id"]) for i in actions.active_isolations()}
        return out | {key(b["resource_id"]) for b in actions.active_blocks() if b.get("resource_id")}

    @rule(data=st.data())
    def orphan_sweep(self, data):
        """A3, U1 taken to its end: the alert, then each rule of a NIC that no longer
        exists, cutting a live VM off, is taken off — a VM given a deleted VM's address
        isn't left cut off — when that VM runs in non_disruptive (D-A); in human_only,
        only the card. Nothing else moves: every VM ends as it was, but for what those
        rules closed."""
        fault = data.draw(_FAULTS, label="fault")
        _CURRENT.mode = data.draw(st.sampled_from(["human_only", "non_disruptive"]), label="mode")
        cutting = self._cutting_orphans() if _CURRENT.mode != "human_only" else set()
        world = self._world()
        cleared = {**world, "nsgs": {k: {**g, "rules": {n: r for n, r in g["rules"].items() if (k, n) not in cutting}}
                                     for k, g in world["nsgs"].items()}}
        flows, states = self._before()
        expected = {vm: open_flows(cleared, vm) for vm in self.live}
        nics_before = {k: n["nsg"] for k, n in self.fake.nics.items()}
        _, err = self._run(fault, self._orphan_sweep, "orphan sweep")
        _note(f"orphan sweep: {len(cutting)} cutting")
        after = self._flows()
        for vm in self.live:
            assert flows[vm] <= after[vm], f"U1: the orphan sweep cut {vm} off"
            assert after[vm] <= expected[vm] | flows[vm], f"U1: the orphan sweep opened more of {vm} than orphans closed"
            assert self._state(vm) == states[vm], f"U1: the orphan sweep changed the state of {vm}"
        assert {k: n["nsg"] for k, n in self.fake.nics.items()} == nics_before, "U1: the orphan sweep wrote a NIC"
        if fault is None and err is None and not self.fake.write_denied and _CURRENT.mode != "human_only":
            left = self._cutting_orphans(spare=self._held())
            # Kept by I5 (I5Q): taken off, it would let through what one of our rules,
            # turned into an allow by someone, lets pass — then it is said, not taken off.
            behind = self._behind_turned(left)
            assert not left - set(behind), (
                f"U1: live VMs still cut off by orphan rules after the sweep: {sorted(left - set(behind))}")
            # Said with what holds it (the review of I5Q): a pending card names a rule the
            # test's journal says turned behind it, and doesn't say first to delete the
            # deny — that would open the VM. A card said before the turn that never names
            # it is not enough.
            cards = [e for e in escalations.pending() if e.get("action") == "remove_orphan_rule"]
            for (k, name), vms in behind.items():
                turned = {t.lower() for t in self.turned_for.get((k, name), ())}
                # By the whole name: the perimeter's begins every VM rule of its IP.
                import re
                naming = [e for e in cards if key(e.get("resource_id", "")) in vms | {k}       # its VM, or its NSG
                          and any(re.search(re.escape(t) + r"(?![\w-])", (e.get("reason") or "").lower())
                                  for t in turned)]
                assert naming, (f"U1: the orphan rule {name} kept behind a rule turned into an allow "
                                f"({sorted(turned)}), cutting {sorted(vms)}: no pending card names it")
                assert all(not (e.get("suggested_steps") or [""])[0].startswith("az network nsg rule delete")
                           for e in naming), f"U1: the card of {name}, kept, says first to delete it"

    @invariant()
    def orphans_are_reported(self):
        """U1: a rule left by a NIC that no longer exists, aimed at an address a live NIC
        holds now, cuts that NIC off — Glorfindel must say so (find_orphan_rules feeds a
        card). The rule's owner is told by the hash in its name, recomputed here."""
        if not getattr(self, "design", None) or not self.deleted:
            return
        gone = {m for nics in self.deleted.values() for n in nics for m in _nic_marks(n)}
        live_ips = {ip for n in self.fake.nics.values() for ip in n["ips"]}
        harmful = set()
        for g in self.fake.nsgs.values():
            for name, r in g["rules"].items():
                if not name.startswith(_OUR_DENIES) or r["access"].lower() != "deny":
                    continue
                if not any(h in name for h in gone):
                    continue
                side = "destination" if r["direction"].lower() == "inbound" else "source"
                if live_ips & set([r.get(f"{side}_address_prefix")] + list(r.get(f"{side}_address_prefixes") or [])):
                    harmful.add((key(g["id"]), name))
        if not harmful:
            return
        reported, err = self._run(None, lambda: self.connector.find_orphan_rules())
        assert err is None, f"U1: orphan rules not listed: {err}"
        got = {(key(o["nsg_id"]), o["rule"].lower()) for o in reported}
        assert harmful <= got, f"U1: orphan rules cutting a live NIC off, not reported: {sorted(harmful - got)}"

    @invariant()
    def graph_cards_keep_their_words(self):
        """L3 (I3G): a card the test wrote as the graph's keeps the words it gave it, pending or
        closed — what the reassertion says is never written over it."""
        if not self.graph_cards:
            return
        words = {e["id"]: e.get("reason") for e in escalations.all_escalations()}
        for cid, reason in self.graph_cards.items():
            assert words.get(cid) == reason, (
                f"L3: the graph's card {cid} says « {(words.get(cid) or '')[:100]}… », not what the graph wrote")

    @invariant()
    def one_vm_one_state_file(self):
        d = actions._ISOLATION_STATE_DIR
        if not d.exists():
            return
        seen: dict[str, str] = {}
        for f in d.glob("*.json"):
            rid = actions._file_rid(f)
            assert rid not in seen, f"I6: two state files for {rid}: {seen.get(rid)}, {f.name}"
            seen[rid] = f.name
            assert f.name == f.name.lower(), f"I6: {f.name} is not lowercase"


def _mode_of(vm: str) -> str:
    """The VM's mode for this pass: its own when the pass drew one per VM (L1Qs), else the pass's."""
    return _CURRENT.modes.get(key(vm or ""), _CURRENT.mode)


def _mode_of_name(name: str) -> str:
    """By name (the orphan sweep's lookup): human_only when one VM of that name is."""
    got = {m for v, m in _CURRENT.modes.items() if v.rsplit("/", 1)[-1] == (name or "").lower()}
    return "human_only" if "human_only" in got else (got.pop() if got else _CURRENT.mode)


def _is_busy(vm: str) -> bool:
    """Another writer holds the VM's lock for this pass (L1Qs) — the lock is the name's."""
    return (vm or "").rsplit("/", 1)[-1].lower() in _CURRENT.busy


def _busy(lock):
    """The VM lock, taken by another writer for the names in `_CURRENT.busy`: a caller that
    would wait (a timeout given: the reassertion, the background tasks) is refused at once;
    a writer, which waits, finds it free (the other writer done)."""
    @contextlib.contextmanager
    def busy(vm_name, *args, **kwargs):
        if kwargs.get("timeout") is not None and _is_busy(vm_name):
            raise TimeoutError(f"VM {vm_name} busy (another write in progress)")
        with lock(vm_name, *args, **kwargs):
            yield
    return busy


class _ParsedOnce:
    """CI16 (#1757): `yaml` as glorfindel.config reads it, `safe_load` of a text remembered — the machine's
    configuration, read from its file at each of ten thousand calls in 60 sequences, was 7 % of its time in
    PyYAML's scanner. The file is still read each time (a write the test makes, or breaks, is seen at once);
    only a text already parsed is not parsed again. Each call gets its own copy (a reader that changes what
    it got changes nothing for the next); a text that does not parse is not kept: it raises again. Bounded:
    emptied past MAX texts."""
    MAX = 4096

    def __init__(self, real):
        self._real, self._seen = real, {}

    def __getattr__(self, name):
        return getattr(self._real, name)

    def safe_load(self, stream):
        if not isinstance(stream, str):
            return self._real.safe_load(stream)
        if stream not in self._seen:
            if len(self._seen) >= self.MAX:
                self._seen.clear()
            self._seen[stream] = self._real.safe_load(stream)
        return copy.deepcopy(self._seen[stream])


def invariant_env(monkeypatch) -> None:
    """What the machine needs around it: faults on the state writes, the reassertion's
    mode from the sequence, the configuration file of the machine's own home."""
    real_write = actions._atomic_write_text

    def chaotic_write(path, text):
        _CURRENT.chaos("state.write", "before", True)
        real_write(path, text)
        # Landed: in the test's journal before a fault after it (I9A) — whose state, by its resource id.
        try:
            rid = json.loads(text)
            rid = (rid[0] if isinstance(rid, list) and rid else rid).get("resource_id") or ""
        except Exception:
            rid = ""
        _CURRENT.chaos.saved.append((Path(path).parent, key(str(rid))))
        _CURRENT.chaos("state.write", "after", True)

    # The VNets' address spaces read, as by the watch's discovery (ISO4b): `VirtualNetwork` held to them.
    known_spaces()
    monkeypatch.setattr(actions, "_atomic_write_text", chaotic_write)
    # The mode of each VM when the pass drew one (L1Qs), by its resource id — the readiness
    # holds a VM by its id (`effective_mode`); the orphan sweep reads a name's: two VMs of
    # one name, the more careful of their modes.
    monkeypatch.setattr(reassert, "_mode", lambda autonomy, vm, ref="": _mode_of(ref or vm))
    monkeypatch.setattr(orphans, "_configured_mode", lambda autonomy, name: _mode_of_name(name))
    # What reaches the operator (the webhook, the bot): the test's own journal of it (L3).
    monkeypatch.setattr(escalations, "_notify", lambda esc: getattr(_CURRENT, "notified", []).append(esc["id"]))
    monkeypatch.setattr(config, "_DEFAULT_PATHS", list(config._DEFAULT_PATHS))
    # CI16 (#1757): the configuration still read from its file on every call, its text parsed once (_ParsedOnce).
    if config.yaml is not None:
        monkeypatch.setattr(config, "yaml", _ParsedOnce(config.yaml))
    monkeypatch.delenv("GLORFINDEL_QUARANTINE_NSG", raising=False)
    from datetime import datetime as _dt, timedelta as _td

    class _Clock(_dt):
        """The reassertion's clock, which the sequence can move forward (time_passes)."""
        @classmethod
        def now(cls, tz=None):
            return _dt.now(tz) + _td(minutes=_CURRENT.clock)
    monkeypatch.setattr(reassert, "datetime", _Clock)
    monkeypatch.setattr(actions, "_vm_lock", _busy(_scheduled(actions._vm_lock)))
    monkeypatch.setattr(actions, "_quarantine_lock", _scheduled(actions._quarantine_lock))
    # The lock of an NSG a free priority is chosen on (ISO17): held across the scheduler's turns, as the VM's.
    monkeypatch.setattr(actions, "_nsg_lock", _scheduled(actions._nsg_lock))
    # The escalations store's lock (SEC3) too: a thread stopped at its write inside it
    # left the other blocked there, out of the scheduler's sight (I3F, #292).
    monkeypatch.setattr(locks, "_file_lock", _scheduled(locks._file_lock))


# CI13 (#986): at night, the watchdog speaks at this many minutes after the run began — its seed, its
# sequences, every thread's stack — under the step's 125 (invariants.yml; tests/unit/invariant_watchdog.py).
INVARIANT_WATCHDOG_MINUTES = 115


def invariant_settings() -> settings:
    """The machine's run, from the environment (EXAMPLES, STEPS, DB, NO_SHRINK): this file's and the grouped
    pair's (test_invariants_grouped.py, BLK2b2), each machine under its own key in the database."""
    db = os.environ.get("GLORFINDEL_INVARIANT_DB")
    return settings(
        max_examples=int(os.environ.get("GLORFINDEL_INVARIANT_EXAMPLES", "60")),
        stateful_step_count=int(os.environ.get("GLORFINDEL_INVARIANT_STEPS", "30")),
        deadline=None, database=DirectoryBasedExampleDatabase(db) if db else None,
        phases=[Phase.explicit, Phase.reuse, Phase.generate] if os.environ.get("GLORFINDEL_INVARIANT_NO_SHRINK")
        else list(Phase),
        suppress_health_check=[HealthCheck.too_slow, HealthCheck.filter_too_much])


def invariant_stats() -> None:
    """GLORFINDEL_INVARIANT_STATS=1 -s: what the run drew, and its longest wait on taken locks."""
    if os.environ.get("GLORFINDEL_INVARIANT_STATS"):
        for what, n in sorted(_SEEN.items()):
            print(f"{n:7d}  {what}")
        print(f"{_LONGEST_IDLE[0]:7d}  longest run of turns only on taken locks (limit {_IDLE_TURNS})")


# The file holds this one test (CI10b, CI12: tests/unit/test_workflows.py): the grouped pair's machine, the
# switch on, is in tests/unit/test_invariants_grouped.py (BLK2b2).
def test_isolation_invariants(monkeypatch):
    invariant_env(monkeypatch)
    # NGT2 (#1941): one run as before, or in batches under GLORFINDEL_INVARIANT_BUDGET_S (invariant_budget.py).
    budgeted(IsolationMachine, invariant_settings(), run_state_machine_as_test, name="Azure machine",
             path="tests/unit/test_invariants.py")
    invariant_stats()


def _perimeter_list(name: str | None) -> bool:
    """The grouped switch on (BLK2b3, test_invariants_grouped.py): a rule of an NSG's perimeter list
    (`glorfindel-block-perimeter-<the NSG's fingerprint>`, `-out`), where the switch off writes the attacker's
    perimeter pair (`glorfindel-block-<ip>`). Its name carries no address: its content says whom it denies, read
    where the oracle reads the pair's (A0). Off, False: nothing the machine reads changes."""
    from glorfindel.providers.azure import grouped_names
    return grouped_names.GROUPED and grouped_names.is_perimeter_list(name or "")


def _perimeter_names(nsg: str | None) -> tuple[str, str]:
    """The names our perimeter block of the attacker has on that NSG (its key): the list's once grouped (BLK2b3),
    the IP's pair otherwise."""
    from glorfindel.providers.azure import grouped_names
    bare = "glorfindel-block-" + ATTACKER.replace(".", "-")
    m = re.search(r"/resourcegroups/([^/]+)/.*/networksecuritygroups/([^/]+)$", key(nsg or ""))
    if grouped_names.GROUPED and m:
        bare = grouped_names.perimeter_base(m[1], m[2])
    return bare, f"{bare}-out"


def _grouped_holds(name: str, rule: dict) -> bool:
    """A rule under a grouped pair's name (BLK2b2's switch on, test_invariants_grouped.py) whose far side
    holds the attacker: its name carries no address, its prefixes say whom it denies — read on the fake (A0)."""
    import ipaddress
    from glorfindel.providers.azure.grouped_names import is_grouped_name
    if not is_grouped_name(name):
        return False
    side = "source" if str(rule.get("direction", "")).lower() == "inbound" else "destination"
    for p in [rule.get(f"{side}_address_prefix"), *(rule.get(f"{side}_address_prefixes") or [])]:
        try:
            if ipaddress.ip_address(ATTACKER) in ipaddress.ip_network(str(p or "").strip(), strict=False):
                return True
        except ValueError:
            continue
    return False


def _unsure_tag(p) -> bool:
    """A prefix whose membership the code can't read: a service tag (ISO4b) — not an address, `*`, `Internet`,
    `VirtualNetwork`, nor the platform's own."""
    import ipaddress
    p = str(p or "").strip().lower()
    if p in ("", "*", "any", "internet", "virtualnetwork") or p.startswith(("azureloadbalancer", "azureplatform")):
        return False
    try:
        ipaddress.ip_network(p, strict=False)
        return False
    except ValueError:
        return True


def _tags_hold_the_attacker(world: dict) -> dict:
    """The world where each allow's service tag on its far side (the source in, the destination out) holds the
    attacker as well: the worst its membership, unknown to the code (ISO4b), can be (INV12, #2007). The attacker
    cut off from a NIC there is, whatever the tag holds — by a deny of the path before the allow, or by the other
    NSG of the path, which Azure wants to let the flow through as well. Read on the fake's rules (A0). Only allows
    are widened: a deny by such a tag is read as the fake holds it, never at its worst (the tag not holding the
    attacker). Sound today — the machine draws no deny by an unknown tag (the customer's deny names
    `VirtualNetwork`; its steps turn our denies into allows, never the reverse) —; a world that draws one wants
    that worst too."""
    def held(r: dict) -> dict:
        side = "source" if str(r.get("direction", "")).lower() == "inbound" else "destination"
        values = [r.get(f"{side}_address_prefix"), *(r.get(f"{side}_address_prefixes") or [])]
        if str(r.get("access", "")).lower() != "allow" or not any(_unsure_tag(v) for v in values):
            return r
        return {**r, f"{side}_address_prefixes": [*(r.get(f"{side}_address_prefixes") or []), ATTACKER]}
    return {**world, "nsgs": {k: {**g, "rules": {n: held(r) for n, r in g["rules"].items()}}
                              for k, g in world["nsgs"].items()}}


def _tag_before(fake, n: dict, port: int | None, nsgs, ours) -> bool:
    """On one of `nsgs`, a customer's allow before one of our denies (`ours(name, deny, holds)`, `holds(deny)`: its
    card's side holds one of the NIC's addresses), in its direction, where only a service tag's membership is
    unknown (ISO4b) — `_tag_before_perimeter`'s conditions, read on the fake's rules (A0)."""
    from .fake_azure import _port, _side, groups_of
    groups = groups_of({"nics": fake.nics}, n["subnet"])
    tag = _unsure_tag

    def sides(r: dict) -> tuple[str, str, str]:
        direction = str(r.get("direction", "")).lower()
        return (direction, "source", "destination") if direction == "inbound" else (direction, "destination", "source")

    def holds(r: dict) -> bool:
        return any(_side(r, sides(r)[2], ip, groups.get(ip, ())) for ip in n["ips"])

    def unsure(r: dict, direction: str, side: str, card: str, deny: dict) -> bool:
        return (r["access"].lower() == "allow" and r["direction"].lower() == direction
                and r["priority"] < deny["priority"]
                and any(tag(p) for p in [r.get(f"{side}_address_prefix"), *(r.get(f"{side}_address_prefixes") or [])])
                and any(_side(r, card, ip, groups.get(ip, ())) for ip in n["ips"])
                and (port is None or direction == "outbound" or _port(r, port)))
    for g in {x for x in nsgs if x}:
        rules = fake.nsgs.get(key(g), {}).get("rules", {})
        for name, deny in rules.items():
            direction, side, card = sides(deny)
            if direction in ("inbound", "outbound") and ours(name.lower(), deny, holds) and any(
                    not m.lower().startswith("glorfindel-") and unsure(r, direction, side, card, deny)
                    for m, r in rules.items()):
                return True
    return False
