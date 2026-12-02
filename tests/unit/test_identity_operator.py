"""IR1ch (#1503, docs/design/reponse-identite.md, §9.13): the operator's key, and his approval of a heavy verb
of identity — drawn on the workstation, never on Imladris; signed over the request's digest and the name
typed; verified by identity with the key it pins. Fixed seeds, never a real key; no network, no cloud."""
from __future__ import annotations

import json
import stat
from datetime import datetime, timedelta, timezone

import pytest

from eregion_core import action_queue as aq
from eregion_core import identity_operator as op
from eregion_core import watch_key

NOW = datetime(2026, 12, 3, 9, 0, tzinfo=timezone.utc)
RID = "0123456789abcdef0123456789abcdef"
OTHER = "fedcba9876543210fedcba9876543210"
REQUEST = json.dumps({"v": 1, "kind": "identity_request", "id": RID, "verb": "entra_disable_principal"}).encode()
OPERATOR = watch_key.Signer(bytes(range(32)))
STRANGER = watch_key.Signer(bytes(range(1, 33)))


@pytest.fixture
def seen(tmp_path):
    return aq.SeenFile(tmp_path / "seen.json")


def _approval(signer=OPERATOR, *, rid=RID, data=REQUEST, typed="app-target", at=NOW, **kw) -> dict:
    return op.sign(signer, request_id=rid, request_bytes=data, typed=typed, now=at, **kw)


def _bytes(doc: dict) -> bytes:
    return op.dumps(doc).encode()


def _verify(doc, seen, *, rid=RID, data=REQUEST, pin=OPERATOR.public, now=NOW + timedelta(seconds=5)):
    raw = doc if isinstance(doc, (bytes, bytearray)) else _bytes(doc)
    return op.verify(raw, request_id=rid, request_bytes=data, pin=pin, now=now, seen=seen)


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
    assert (got.request_id, got.typed, got.key) == (RID, "app-target", OPERATOR.fingerprint)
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


def test_two_approvals_of_one_request_have_two_nonces(seen):
    a, b = _approval(), _approval()
    assert a["id"] != b["id"]
    _verify(a, seen)
    _verify(b, seen)


def test_an_approval_from_the_future_is_refused(seen):
    doc = _approval(at=NOW + timedelta(seconds=op.SKEW_S + 1))
    assert _code(doc, seen, now=NOW) == "not_yet_valid"
    assert _verify(_approval(at=NOW + timedelta(seconds=op.SKEW_S)), seen, now=NOW).typed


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
    assert op.CRITICAL == {"unsigned", "unknown_key", "bad_signature", "other_request", "replayed"}
    assert op.Refused("expired").critical is False and op.Refused("unknown_key").critical is True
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


# ── The key, on the workstation ───────────────────────────────────────────────────────

def test_the_key_is_drawn_once_0600_and_read_again(tmp_path):
    d = tmp_path / "operator"
    first = op.draw(d, home=tmp_path)
    again = op.draw(d, home=tmp_path)
    assert first.public == again.public == op.load(d, home=tmp_path).public
    key = d / op.KEY_FILE
    assert stat.S_IMODE(key.stat().st_mode) == 0o600 and stat.S_IMODE(d.stat().st_mode) == 0o700
    assert key.stat().st_size == 32


def test_signing_never_draws_a_key(tmp_path):
    d = tmp_path / "operator"
    with pytest.raises(watch_key.KeyUnavailable, match="make operator-key"):
        op.load(d, home=tmp_path)
    assert not d.exists()


@pytest.mark.parametrize("act", ["draw", "load"])
def test_the_key_is_never_drawn_nor_used_on_imladris(tmp_path, act):
    d = tmp_path / "operator"
    op.draw(d, home=tmp_path)
    (tmp_path / op.IMLADRIS_MARK).touch()
    with pytest.raises(watch_key.KeyUnavailable, match="Imladris"):
        getattr(op, act)(tmp_path / "elsewhere" if act == "draw" else d, home=tmp_path)
    assert not (tmp_path / "elsewhere").exists()


def test_a_key_readable_by_others_is_never_used(tmp_path):
    d = tmp_path / "operator"
    op.draw(d, home=tmp_path)
    (d / op.KEY_FILE).chmod(0o644)
    with pytest.raises(watch_key.KeyUnavailable, match="readable by others"):
        op.load(d, home=tmp_path)


def test_the_tests_draw_in_tmp_never_the_operator_s_home(tmp_path):
    assert tmp_path in op.key_dir().parents
