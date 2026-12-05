"""IR1ch (#1503, docs/design/reponse-identite.md, §9.13): the operator's key, and his approval of a heavy verb
of identity — drawn on the workstation, never on Imladris; signed over the request's digest and the name
typed; verified by identity with the key it pins. IR1cm (#1611): the 8 characters of the object id typed from
the Discord card, compared with the watch's proposal. Fixed seeds, never a real key; no network, no cloud."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from eregion_core import action_queue as aq
from eregion_core import identity_operator as op
from eregion_core import identity_queue as iq
from eregion_core import watch_key

NOW = datetime(2026, 12, 3, 9, 0, tzinfo=timezone.utc)
RID = "0123456789abcdef0123456789abcdef"
OTHER = "fedcba9876543210fedcba9876543210"
REQUEST = json.dumps({"v": 1, "kind": "identity_request", "id": RID, "verb": "entra_disable_principal"}).encode()
OPERATOR = watch_key.Signer(bytes(range(32)))
STRANGER = watch_key.Signer(bytes(range(1, 33)))
ROOT = Path(__file__).resolve().parents[2]
WATCH = watch_key.Signer(bytes(range(64, 96)))            # the watch's key, a fixed seed
SP = "a1b2c3d4-0000-0000-0000-0000000000c2"                # the principal the watch proposes (a placeholder)
ELSEWHERE = "e5f6a7b8-0000-0000-0000-0000000000c2"         # another principal: the one a lying console names
PREFIX = "a1b2c3d4"


def _proposal(target=SP) -> dict:
    """The watch's proposal on an identity card, as the watch signs it (identity_queue.sign_proposal)."""
    plan = {"tenant": "dir_tenant", "correlation_id": "c-1", "event_id": "c-1|x",
            "items": [{"n": 1, "verb": "entra_disable_principal", "by": "executor", "weight": "heavy",
                       "target": {"type": "servicePrincipal", "id": target, "name": "app-target"}}]}
    return iq.sign_proposal(iq.proposal_fields("card-1", plan, plan["items"][0]), WATCH, NOW)


PROPOSAL = _proposal()


@pytest.fixture
def seen(tmp_path):
    return aq.SeenFile(tmp_path / "seen.json")


def _approval(signer=OPERATOR, *, rid=RID, data=REQUEST, typed="app-target", prefix=PREFIX, at=NOW, **kw) -> dict:
    return op.sign(signer, request_id=rid, request_bytes=data, typed=typed, target_prefix=prefix, now=at, **kw)


def _bytes(doc: dict) -> bytes:
    return op.dumps(doc).encode()


def _verify(doc, seen, *, rid=RID, data=REQUEST, proposal=PROPOSAL, pin=OPERATOR.public,
            now=NOW + timedelta(seconds=5)):
    raw = doc if isinstance(doc, (bytes, bytearray)) else _bytes(doc)
    return op.verify(raw, request_id=rid, request_bytes=data, proposal=proposal, pin=pin, now=now, seen=seen)


def _resign(doc: dict, signer=OPERATOR) -> dict:
    out = {k: v for k, v in doc.items() if k != "sig"}
    out["sig"] = signer.sign(op.DOMAIN, out)
    return out


def _code(doc, seen, **kw) -> str:
    with pytest.raises(op.Refused) as e:
        _verify(doc, seen, **kw)
    return e.value.code


# ── The approval, accepted ────────────────────────────────────────────────────────────

def test_an_approval_signed_by_the_pinned_key_for_this_request_is_taken(seen):
    doc = _approval()
    got = _verify(doc, seen)
    assert (got.request_id, got.typed, got.key, got.target_prefix) == (RID, "app-target", OPERATOR.fingerprint,
                                                                        PREFIX)
    assert got.request_digest == op.digest(REQUEST) == doc["request"]["digest"]
    assert set(doc) == set(op.FIELDS)


def test_what_is_signed_is_the_domain_then_every_field_but_the_signature():
    doc = _approval()
    assert watch_key.holds(OPERATOR.public, op.DOMAIN, doc)
    assert not watch_key.holds(OPERATOR.public, aq.DOMAIN_REQUEST, doc)
    assert op.DOMAIN == "eregion.identity-operator/1"
    assert op.DOMAIN not in (aq.DOMAIN_REQUEST, aq.DOMAIN_QUEUE, watch_key.DOMAIN_BEAT, watch_key.DOMAIN_DETECTION)


# ── Each refusal (Fini quand : signature fausse, autre clé, autre demande, périmée, rejouée) ──

def test_a_field_changed_after_the_signature_is_a_bad_signature(seen):
    doc = _approval()
    doc["typed"] = "another-app"
    assert _code(doc, seen) == "bad_signature"


def test_a_signature_made_under_another_domain_does_not_hold(seen):
    doc = _approval()
    doc["sig"] = OPERATOR.sign(aq.DOMAIN_REQUEST, doc)
    assert _code(doc, seen) == "bad_signature"


def test_another_key_than_the_pinned_one_is_refused(seen):
    assert _code(_approval(STRANGER), seen) == "unknown_key"


def test_a_key_said_but_not_the_signer_is_refused_by_the_signature(seen):
    doc = _approval(STRANGER)
    doc["key"] = OPERATOR.fingerprint
    assert _code(doc, seen) == "bad_signature"


def test_an_approval_of_another_request_is_refused(seen):
    assert _code(_approval(rid=OTHER), seen) == "other_request"


def test_a_request_whose_bytes_changed_after_the_gesture_is_refused(seen):
    changed = REQUEST.replace(b"entra_disable_principal", b"entra_disable_user")
    with pytest.raises(op.Refused) as e:
        _verify(_approval(), seen, data=changed)
    assert e.value.code == "other_request" and "changed after his gesture" in e.value.reason


def test_an_expired_approval_is_refused(seen):
    doc = _approval()
    assert _code(doc, seen, now=NOW + timedelta(seconds=op.MAX_LIFETIME_S)) == "expired"
    assert _verify(_approval(), seen, now=NOW + timedelta(seconds=op.MAX_LIFETIME_S - 1)).typed == "app-target"


def test_an_approval_replayed_is_refused(seen):
    doc = _approval()
    _verify(doc, seen)
    assert _code(doc, seen) == "replayed"


def test_an_approval_replayed_through_another_register_instance_on_the_same_file_is_refused(seen):
    """Two executors' registers on one file (review r2, 10): the second instance sees the first one's claim."""
    doc = _approval()
    _verify(doc, seen)
    assert _code(doc, aq.SeenFile(seen.path)) == "replayed"


def test_two_approvals_of_one_request_have_two_nonces(seen):
    a, b = _approval(), _approval()
    assert a["id"] != b["id"]
    _verify(a, seen)
    _verify(b, seen)


def test_an_approval_from_the_future_is_refused(seen):
    doc = _approval(at=NOW + timedelta(seconds=op.SKEW_S + 1))
    assert _code(doc, seen, now=NOW) == "not_yet_valid"
    assert _verify(_approval(at=NOW + timedelta(seconds=op.SKEW_S)), seen, now=NOW).typed


def test_a_refusal_of_the_time_names_the_workstation_s_clock(seen):
    for at, now in ((NOW + timedelta(seconds=op.SKEW_S + 1), NOW), (NOW, NOW + timedelta(seconds=op.MAX_LIFETIME_S))):
        with pytest.raises(op.Refused) as e:
            _verify(_approval(at=at), seen, now=now)
        assert "the workstation's clock" in e.value.reason and "date -u" in e.value.reason


def test_the_strict_reader_refuses_a_field_twice_and_the_constants():
    assert op.loads_strict(b'{"a": 1}') == {"a": 1}
    assert op.loads_strict(b'{"a": 1.5e3}') == {"a": 1500.0}
    for raw in (b'{"a":1,"a":2}', b'{"a": NaN}', b'{"a": Infinity}', b"\xff", b"[" * 100000, b'{"a": 1e400}',
                b'{"a": [{"b": -1e400}]}', b'{"a": {"a": 1, "a": 2}}'):
        with pytest.raises(ValueError):
            op.loads_strict(raw)


def test_an_approval_valid_too_long_is_refused(seen):
    doc = _approval(lifetime_s=op.MAX_LIFETIME_S + 1)
    assert _code(doc, seen) == "too_long"


def test_an_unsigned_approval_is_refused(seen):
    doc = _approval()
    del doc["sig"]
    assert _code(doc, seen) == "unsigned"


def test_without_a_key_pinned_nothing_is_taken(seen):
    with pytest.raises(op.Refused) as e:
        _verify(_approval(), seen, pin=None)
    assert e.value.code == "no_key_pinned" and op.KEY_ENV in e.value.reason


def test_a_register_that_cannot_be_kept_refuses(tmp_path):
    (tmp_path / "seen.json").write_text("[]")
    assert _code(_approval(), aq.SeenFile(tmp_path / "seen.json")) == "seen_store_unavailable"


def test_the_nonce_is_claimed_under_the_operator_s_prefix(seen):
    doc = _approval()
    _verify(doc, seen)
    assert list(json.loads(seen.path.read_text())) == [f"operator:{doc['id']}"]


def test_nothing_is_claimed_for_an_approval_refused_before_its_nonce(seen):
    _code(_approval(STRANGER), seen)
    assert not seen.path.exists()


@pytest.mark.parametrize("change", [
    lambda d: d.update(extra=1),
    lambda d: d.pop("typed"),
    lambda d: d.update(v=True),
    lambda d: d.update(kind="request"),
    lambda d: d.update(id="r-1"),
    lambda d: d.update(request={"id": RID}),
    lambda d: d.update(request={"id": RID, "digest": "sha256:xyz"}),
    lambda d: d.update(typed=""),
    lambda d: d.update(typed=" app-target"),
    lambda d: d.update(typed="app\x1b[2Jtarget"),
    lambda d: d.update(typed="a" * (op.TYPED_MAX + 1)),
    lambda d: d.pop("target_prefix"),                       # IR1cm: required, never the old format
    lambda d: d.update(target_prefix="A1B2C3D4"),           # signed in lower case only
    lambda d: d.update(target_prefix="a1b2c3d"),
    lambda d: d.update(target_prefix="a1b2c3d4e"),
    lambda d: d.update(target_prefix="a1b2c3dz"),
    lambda d: d.update(target_prefix=12345678),
    lambda d: d.update(issued_at="2026-12-03T09:00:00"),
    lambda d: d.update(expires_at=d["issued_at"]),
])
def test_an_approval_of_another_form_is_malformed(seen, change):
    doc = _approval()
    change(doc)
    assert _code(_resign(doc), seen) == "malformed"


def test_bytes_that_are_no_approval_are_malformed(seen):
    for raw in (b"", b"[]", b"\xff", b'{"v":1,"v":1}', b"x" * (op.MAX_BYTES + 1), b'{"v": NaN}'):
        assert _code(raw, seen) == "malformed"


def test_the_critical_refusals_say_another_hand():
    assert op.CRITICAL == {"unsigned", "unknown_key", "bad_signature", "other_request", "replayed", "too_long",
                           "target_mismatch"}
    assert op.Refused("expired").critical is False and op.Refused("unknown_key").critical is True
    assert op.Refused("not_yet_valid").critical is False and op.Refused("too_long").critical is True
    with pytest.raises(ValueError):
        op.Refused("operator_gesture_missing")


def test_sign_refuses_a_request_id_or_a_name_that_is_none():
    with pytest.raises(ValueError):
        _approval(rid="r-1")
    with pytest.raises(ValueError):
        _approval(typed="")


def test_the_approval_lies_beside_its_request():
    assert op.path_for("runs/console/identity", RID).as_posix() == f"runs/console/identity/{RID}.operator.json"
    with pytest.raises(ValueError):
        op.path_for("runs/console/identity", "../x")


# ── The pin, at identity ──────────────────────────────────────────────────────────────

def test_the_pin_is_read_from_identity_s_environment_only():
    good = watch_key.public_text(OPERATOR.public)
    assert op.pinned({op.KEY_ENV: good}) == (OPERATOR.public, "")
    assert op.pinned({})[0] is None and op.KEY_ENV in op.pinned({})[1]
    assert op.pinned({op.KEY_ENV: "ssh-ed25519 AAAA"})[0] is None
    assert op.KEY_ENV == "EREGION_OPERATOR_KEY"


# ── IR1cl (#1511) ─────────────────────────────────────────────────────────────────────

def test_every_approval_sign_writes_is_one_verify_reads_its_widest_name_included(seen, monkeypatch):
    """Point 4: 256 characters out of the basic plane, ``\\uXXXX\\uXXXX`` each in ASCII JSON — never malformed."""
    wide = "\U0001f600" * op.TYPED_MAX
    doc = _approval(typed=wide)
    assert op.MAX_BYTES >= len(_bytes(doc)) > 3000
    assert _verify(doc, seen).typed == wide
    monkeypatch.setattr(op, "MAX_BYTES", len(_bytes(doc)) - 1)
    with pytest.raises(ValueError, match="identity would refuse it"):
        _approval(typed=wide)


@pytest.mark.parametrize("raw", [b'{"a": 9007199254740993.0}', b'{"a": 1e-4000}', b'{"a": 9007199254740992}',
                                 b'{"a": -9007199254740992}', b'{"a": [0.1, 123456789012345678901234567890]}',
                                 b'{"a": 0.30000000000000000001}'])
def test_a_number_a_double_does_not_hold_as_written_is_refused(raw):
    """Point 5: what is shown is what is signed — never a number read rounded, flushed or beyond 2**53."""
    with pytest.raises(ValueError):
        op.loads_strict(raw)


def test_the_numbers_every_reader_reads_alike_are_taken():
    got = op.loads_strict(b'{"a": 0.1, "b": 1.50, "c": 9007199254740991, "d": -9007199254740991, "e": -0.0, '
                          b'"f": 1.5e3, "g": 0}')
    assert got == {"a": 0.1, "b": 1.5, "c": 2 ** 53 - 1, "d": 1 - 2 ** 53, "e": 0.0, "f": 1500.0, "g": 0}


def test_an_approval_too_long_and_ahead_of_the_clock_is_critical(seen):
    """Point 6: the length signed is checked before the clock — no skew explains ten minutes of life."""
    doc = _approval(at=NOW + timedelta(minutes=2), lifetime_s=600)
    with pytest.raises(op.Refused) as e:
        _verify(doc, seen, now=NOW)
    assert e.value.code == "too_long" and e.value.critical


_CHILD = """
import sys, time
from datetime import datetime
from pathlib import Path
from eregion_core import action_queue as aq, identity_operator as op
doc, data, seen, ready, go, pin, rid, now = sys.argv[1:]
real = aq.SeenFile._read
def slow(self):
    got = real(self)
    time.sleep(0.4)          # both processes read before either writes, unless the lock holds them apart
    return got
aq.SeenFile._read = slow
Path(ready).touch()
while not Path(go).exists():
    time.sleep(0.005)
try:
    op.verify(Path(doc).read_bytes(), request_id=rid, request_bytes=Path(data).read_bytes(),
              proposal={"plane": "identity", "target": {"id": "a1b2c3d4-0000-0000-0000-0000000000c2"}},
              pin=bytes.fromhex(pin), now=datetime.fromisoformat(now), seen=aq.SeenFile(Path(seen)))
    print("taken")
except op.Refused as e:
    print(e.code)
"""


def test_one_approval_verified_by_two_processes_at_once_is_taken_once(tmp_path):
    """Point 6: two executors on one register, at the same instant — one takes it, the other reads it replayed
    (the register's lock between processes, eregion_core/action_queue._between_processes)."""
    doc, data = tmp_path / "approval.json", tmp_path / "request.json"
    doc.write_bytes(_bytes(_approval()))
    data.write_bytes(REQUEST)
    env = {**os.environ, "HOME": str(tmp_path), "PYTHONPATH": str(ROOT)}
    procs = []
    for i in range(2):
        argv = [sys.executable, "-c", _CHILD, str(doc), str(data), str(tmp_path / "seen.json"),
                str(tmp_path / f"ready{i}"), str(tmp_path / "go"), OPERATOR.public.hex(), RID,
                (NOW + timedelta(seconds=5)).isoformat()]
        procs.append(subprocess.Popen(argv, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env, cwd=ROOT))
    deadline = time.monotonic() + 60
    while not all((tmp_path / f"ready{i}").exists() for i in range(2)) and time.monotonic() < deadline:
        time.sleep(0.01)
    (tmp_path / "go").touch()
    out = [p.communicate(timeout=60) for p in procs]
    assert sorted(o.decode().strip() for o, _ in out) == ["replayed", "taken"], out


# ── IR1cm (#1611): the 8 characters read on the Discord card ──────────────────────────────

def test_an_approval_without_the_8_characters_is_refused_and_never_taken_as_the_old_format(seen):
    """Required, no fallback: an approval of IR1ch's format (no ``target_prefix``), even signed, is malformed."""
    doc = _approval()
    del doc["target_prefix"]
    with pytest.raises(op.Refused) as e:
        _verify(_resign(doc), seen)
    assert e.value.code == "malformed" and "target_prefix" in e.value.reason
    assert not seen.path.exists()


def test_8_characters_of_another_principal_are_a_critical_refusal(seen):
    with pytest.raises(op.Refused) as e:
        _verify(_approval(prefix=ELSEWHERE[:8]), seen)
    assert e.value.code == "target_mismatch" and e.value.critical and "Discord" in e.value.reason
    assert "typed e5f6a7b8, proposed a1b2c3d4" in e.value.reason
    assert not seen.path.exists()                           # refused before its nonce is claimed


def test_the_8_characters_are_compared_with_the_watch_s_proposal_never_the_console_s_request(seen):
    """The console's request names one principal, the watch's proposal another: the 8 characters the operator read
    on Discord (the proposal's) are taken; those of the request, never."""
    request = json.dumps({"v": 1, "kind": "identity_request", "id": RID, "verb": "entra_disable_principal",
                          "target": ELSEWHERE}).encode()
    assert _verify(_approval(data=request, prefix=PREFIX), seen, data=request).target_prefix == PREFIX
    assert _code(_approval(data=request, prefix=ELSEWHERE[:8]), seen, data=request) == "target_mismatch"


def test_capitals_typed_are_taken_and_signed_in_lower_case(seen):
    doc = _approval(prefix=PREFIX.upper())
    assert doc["target_prefix"] == PREFIX
    assert _verify(doc, seen).target_prefix == PREFIX
    upper = _proposal(SP.upper())                           # an object id in capitals on the card, too
    assert op.proposed_prefix(upper) == PREFIX
    assert _verify(_approval(), aq.SeenFile(seen.path.with_name("other.json")), proposal=upper).typed


@pytest.mark.parametrize("prefix", ["a1b2c3d", "a1b2c3d4e", "a1b2c3dz", "", " a1b2c3d4", "a1b2-c3d", "a1b2c3d\n",
                                    "\uff41" + "1b2c3d4", None, 12345678])
def test_sign_refuses_8_characters_that_are_none(prefix):
    with pytest.raises(ValueError, match="first 8 characters"):
        _approval(prefix=prefix)
    assert op.prefix_refusal(prefix) and op.prefix_refusal("A1B2c3d4") == ""


@pytest.mark.parametrize("proposal", [None, {}, {"plane": "vm", "target": {"id": SP}},
                                      {"plane": "identity", "target": {"id": "a1b2c3d4"}},
                                      {"plane": "identity", "target": SP}, {"plane": "identity"}])
def test_a_proposal_that_names_no_object_id_takes_no_approval(seen, proposal):
    """Fail closed: no proposal of the watch to compare with is no match."""
    assert op.proposed_prefix(proposal) == ""
    assert _code(_approval(), seen, proposal=proposal) == "target_mismatch"


def test_the_8_characters_are_signed(seen):
    doc = _approval()
    doc["target_prefix"] = ELSEWHERE[:8]
    assert _code(doc, seen) == "bad_signature"
