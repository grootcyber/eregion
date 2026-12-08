"""ISO6 (#1535): the sessions a VM holds open, in the in-memory Azure (tests/unit/fake_sessions.py).

The bench's measure of 08/12/2026 (a VM in `non_disruptive`, an address blocked by hand from the CLI, the
block verified): the new connections from it refused 6 times out of 6, from 90 s to 7 min 46 s after the
block; a session already open — one that writes, one idle — intact more than 9 min after. The fake holds
that: a session opens when the NSGs let it in, no rule closes it, only a `ss -K` in the VM does. Played here
with the code's own cut (ISO6b, `block_cut`) and drain (L7), and in a sequence of the invariant machine
(I3K, I4K). Mutants M5683–M5685 (scripts/mutants/ISO6.py) are measured here.

No cloud call, no model call; a throwaway HOME (tests/unit/conftest.py); addresses from the documentation
ranges (RFC 5737).
"""
from __future__ import annotations

import pytest

from glorfindel import block_cut
from glorfindel.providers.azure import run_command
from glorfindel.providers.azure.block_drain import address_filter, cut_script

from . import fake_sessions
from .fake_azure import ATTACKER, LATERAL, FakeAzure, _rule_record, key, nsg_id
from .test_action_queue_watch import WEB, make_world
from .test_block_cut import IP, OTHER, _autonomous, _blocked, _signal
from .test_invariant_regressions import WEB1, Script, _net
from .test_invariants import _TEMPLATES, IsolationMachine, _rule, invariant_env


@pytest.fixture(autouse=True)
def _clean():
    block_cut.forget()
    run_command._FOLLOWED.clear()
    yield
    block_cut.forget()
    run_command._FOLLOWED.clear()


# The customer's allow of SSH on web's NIC too (make_world's NIC NSG is empty: the fake has no default rule).
_SSH = _rule("allow-ssh", 1000, _TEMPLATES["allow-ssh"])


@pytest.fixture
def world(tmp_path, monkeypatch):
    w = make_world(tmp_path, monkeypatch)
    f = w["fake"]
    f._put_rule(f.nsgs[key(nsg_id("rg-app1", "nsg-web-nic"))], _rule_record(_SSH))
    return w


def _peers(world) -> list[tuple[str, str]]:
    return sorted((s["peer"], s["form"]) for s in fake_sessions.held(world["fake"], WEB))


def _ran(world, script: list[str]) -> str | None:
    return fake_sessions.ran(world["fake"], world["fake"].vms[WEB.lower()], script)


# ── `ss`'s filter, as the fake reads it ─────────────────────────────────────────────────────

def _names(flt: str, peer: str = IP, form: str = "v4", lport: int = 22) -> bool:
    return fake_sessions._match(fake_sessions._tokens(flt), {"peer": peer, "form": form, "lport": lport})


def test_an_ipv4_address_names_its_ipv4_socket_alone_and_its_mapped_form_the_dual_stack_one():
    """The fake's strict reading: `ss` (iproute2 6.1.0, measured locally) names a dual-stack socket under the
    IPv4 form too, the VM image's `ss` to confirm on the bench; the code's filter names both, so either holds."""
    assert _names(f"dst {IP}") and not _names(f"dst {IP}", form="mapped")
    assert _names(f"dst [::ffff:{IP}]", form="mapped") and not _names(f"dst [::ffff:{IP}]")
    flt = f"( dst {IP} or dst [::ffff:{IP}] )"
    assert _names(flt) and _names(flt, form="mapped") and not _names(flt, peer=OTHER)


def test_the_filter_reads_prefixes_ports_and_the_words_that_join_them():
    assert _names("dst 203.0.113.0/24") and not _names("dst 198.51.100.0/24")
    assert _names("sport = :22") and not _names("sport = :22", lport=3389)
    assert _names(f"not dst {OTHER} and ( sport = :22 or sport = :3389 )")
    assert not _names("( not dst 127.0.0.0/8 and not dst [::1] ) and not dst 203.0.113.7")
    assert _names("")                                    # no filter: every session
    assert _names(f"dst {IP} dst 203.0.113.0/24") and not _names(f"dst {IP} dst {OTHER}")   # side by side: `and`


def test_and_and_or_are_of_one_rank_read_from_left_to_right_as_ss_reads_them():
    """`ss` (ssfilter.y: `exprlist '|' expr`, `exprlist '&' expr`), measured on iproute2 6.1.0 on three sessions
    from 127.0.0.5, .6 and .7: the first filter names none — `(A or B) and C`, never `A or (B and C)` —, the
    second names the session from .5 alone. M5685's filter is read this way."""
    first, second = ("( dst 127.0.0.5 or dst 127.0.0.6 and dst 127.0.0.7 )",
                     "( dst 127.0.0.7 and dst 127.0.0.6 or dst 127.0.0.5 )")
    peers = ("127.0.0.5", "127.0.0.6", "127.0.0.7")
    assert [p for p in peers if _names(first, peer=p)] == []
    assert [p for p in peers if _names(second, peer=p)] == ["127.0.0.5"]
    assert _names(f"not dst {OTHER} or dst {OTHER} and sport = :3389") is False      # (¬O ∨ O) ∧ :3389
    assert _names(f"not dst {OTHER} or dst {OTHER} and sport = :22") is True


@pytest.mark.parametrize("bad", ["dst", "src 203.0.113.7", "( dst 203.0.113.7", "dst 203.0.113.7 )",
                                 "sport = 22", "dst 203.0.113.7 and", "not and dst 203.0.113.7", "( )"])
def test_a_word_ss_would_refuse_is_an_error(bad):
    with pytest.raises(ValueError):
        _names(bad)


def test_a_filter_ss_refuses_cuts_nothing_and_its_count_says_error(world):
    fake_sessions.connect(world["fake"], WEB, IP)
    said = _ran(world, ["ss -K state established 'src 203.0.113.7' >/dev/null 2>&1",
                        "if out=$(ss -Htn state established 'src 203.0.113.7' 2>/dev/null); "
                        "then echo \"glorfindel-drain-remaining=$(printf '%s\\n' \"$out\" | grep -c .)\"; "
                        "else echo glorfindel-drain-remaining=error; fi"])
    assert said == "glorfindel-drain-remaining=error"
    assert _peers(world) == [(IP, "v4")]
    fake_sessions.held(world["fake"], WEB).clear()
    assert _ran(world, ["ss -K state established 'src 203.0.113.7' >/dev/null 2>&1",
                        "if out=$(ss -Htn state established 'src 203.0.113.7' 2>/dev/null); then echo "
                        "glorfindel-drain-remaining=0; fi"]) == "glorfindel-drain-remaining=error"   # none open: still


def test_a_script_that_is_no_drain_is_left_to_the_fake(world):
    assert _ran(world, ["uname -a"]) is None


# ── what a deny rule does to a session: the bench's measure of 08/12 ───────────────────────

def test_a_block_refuses_the_new_connections_and_leaves_an_open_session_open(world):
    """Jonathan's measure, 08/12: refused 6/6 after the block; the sessions open before it intact > 9 min."""
    fake = world["fake"]
    assert fake_sessions.connect(fake, WEB, IP) and fake_sessions.connect(fake, WEB, IP, form="mapped")
    _blocked(world)
    assert fake_sessions.connect(fake, WEB, IP) is None
    assert fake_sessions.connect(fake, WEB, OTHER) is not None
    assert _peers(world) == sorted([(IP, "v4"), (IP, "mapped"), (OTHER, "v4")])


def test_a_vm_deallocated_or_deleted_holds_none(world):
    fake = world["fake"]
    fake_sessions.connect(fake, WEB, IP)
    fake.deallocate(WEB)
    assert fake_sessions.held(fake, WEB) == [] and fake_sessions.connect(fake, WEB, IP) is None
    other = FakeAzure()
    sub = other.add_subnet("rg-net", "vnet-hub", "app", None)
    other.add_vm("rg-app1", "web", [{"rg": "rg-app1", "name": "web-nic", "ips": ["10.0.0.4"], "subnet": sub}])
    assert fake_sessions.connect(other, WEB, IP)
    other.vms.pop(WEB.lower())
    assert fake_sessions.held(other, WEB) == []
    other.add_vm("rg-app1", "web", [{"rg": "rg-app1", "name": "web-nic-2", "ips": ["10.0.0.5"], "subnet": sub}])
    assert fake_sessions.held(other, WEB) == []          # a VM of the same name made since holds its own


# ── the code's cut and drain, played on the sessions ────────────────────────────────────────

def test_the_cut_after_a_login_seen_closes_that_address_in_both_forms_and_nothing_else(world):
    """ISO6b's cut (Q1): `ss -K` on that address alone — its v4 socket and its dual-stack one; the operator's
    session from elsewhere stays. Said cut, its count read on what is left: verified. M5683, M5684."""
    fake = world["fake"]
    for form in ("v4", "mapped"):
        fake_sessions.connect(fake, WEB, IP, form=form)
    fake_sessions.connect(fake, WEB, OTHER)
    done, checked = _autonomous(world, _signal())
    assert _peers(world) == [(OTHER, "v4")]
    assert done["outcome"]["session_cut"]["status"] == "drained"
    assert checked["outcome"]["verified"] is True
    assert "were cut too" in block_cut.said_done("block_suspicious_ip", done["outcome"])


def test_a_session_the_cut_did_not_close_is_counted_and_the_block_not_verified(world, monkeypatch):
    """The count reads what the cut left: a session of that address still open is `partial`, never `drained`."""
    fake = world["fake"]
    fake_sessions.connect(fake, WEB, IP)
    real = fake_sessions.ran
    monkeypatch.setattr(fake_sessions, "ran", lambda az, v, script: real(az, v, script[1:]))   # the cut lost
    done, checked = _autonomous(world, _signal())
    assert done["outcome"]["session_cut"]["status"] == "partial"
    assert done["outcome"]["session_cut"].get("remaining") == 1
    assert checked["outcome"]["verified"] is not True
    assert _peers(world) == [(IP, "v4")]


def test_no_login_seen_the_sessions_stay_and_the_block_says_new_connections_only(world):
    fake = world["fake"]
    fake_sessions.connect(fake, WEB, IP)
    done, _ = _autonomous(world, _signal(seen=False))
    assert _peers(world) == [(IP, "v4")]
    assert block_cut.said_done("block_suspicious_ip", done["outcome"]).startswith(block_cut.NEW_ONLY.rstrip("."))


def test_the_isolation_drain_closes_every_session_of_the_vm(world):
    fake = world["fake"]
    for peer, form in ((IP, "v4"), (IP, "mapped"), (OTHER, "v4")):
        fake_sessions.connect(fake, WEB, peer, form=form)
    out = world["conn"].isolate_vm(WEB)
    assert out["drain"]["status"] == "drained", out["drain"]
    assert _peers(world) == []


def test_the_isolation_drain_leaves_the_vms_own_links_to_the_platform_and_the_loopback(world):
    """The agent's link to the WireServer (the way Run Command comes in), IMDS, the loopback: `_DRAIN_FILTER`
    leaves them — cut, the agent loses the platform the drain itself runs through. M5685: its words kept, the
    middle `and` an `or` — read from left to right as `ss` reads it, `((¬lo4 ∧ ¬::1) ∨ ¬wire) ∧ ¬imds`: the
    WireServer's link and the loopback's cut, IMDS's left —; only these sessions tell it apart."""
    fake = world["fake"]
    own = {s["n"] for s in fake_sessions.own_links(fake, WEB)}
    fake_sessions.connect(fake, WEB, IP)
    out = world["conn"].isolate_vm(WEB)
    assert out["drain"]["status"] == "drained", out["drain"]
    assert {s["n"] for s in fake_sessions.held(fake, WEB)} == own


def test_the_cut_script_is_what_the_fake_reads():
    """The fake plays the code's lines, not its own: the cut and the count both matched, the filter quoted."""
    kill, count = cut_script(IP)
    assert fake_sessions._KILL.match(kill).group(1) == address_filter(IP)
    assert fake_sessions._COUNT.search(count).group(1) == address_filter(IP)


# ── a sequence of the invariant machine (I3K, I4K) ──────────────────────────────────────────

def test_the_machine_opens_a_session_a_block_leaves_and_the_cut_after_a_login_closes(monkeypatch):
    """The attacker logs in to web (its v4 socket); a block without a login
    seen leaves its session open — said « new connections only » —; a new one is refused (its dual-stack try
    too); the block after a login seen cuts the session left, the operator's from the VNet stays. Each step
    judged by I3K and I4K in the machine."""
    invariant_env(monkeypatch)
    m = IsolationMachine()
    try:
        m.build(_net(web_nic={"own": "dedicated", "rules": [_SSH]}))

        def step(rule, *draws):
            getattr(m, rule)(data=Script(*draws))
            m.never_more_open_than_designed()
            m.customer_configuration_untouched()

        def peers():
            return sorted((s["peer"], s["form"]) for s in fake_sessions.held(m.fake, WEB1))

        step("someone_logs_in", WEB1, ATTACKER, "v4")
        step("block", WEB1, WEB1, None, 22)
        assert peers() == [(ATTACKER, "v4")]
        assert fake_sessions.connect(m.fake, WEB1, ATTACKER) is None
        step("block_after_a_login_seen", WEB1, WEB1, None, "mapped", True, 22)
        assert peers() == [(LATERAL, "v4")]
    finally:
        m.teardown()
