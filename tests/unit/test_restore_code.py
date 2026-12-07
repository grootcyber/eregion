"""TOT1 (#685): the operator's one-time code, checked by the restore executor alone (glorfindel/restore_code.py).

RFC 6238 and RFC 4226 test vectors; the VM's name typed, the code, single use, the bounded attempts (per VM, for
all, the hard lock until a new secret), the secret absent or loose, the register that does not read or write —
each refused, its reason said, never the secret nor a code. The secrets here are the RFCs' or drawn in tmp: never
a real one. No Azure, no network, no model. Mutants M4686–M4695 (scripts/mutants/TOT1.py) are measured here and in
tests/unit/test_restore_executor.py.
"""
from __future__ import annotations

import json
import os

import pytest

import eregion_core.restore_queue as rq
from glorfindel import restore_code as rc

VM = "vm-example-01"
OTHER = "vm-example-02"
AT = 1_800_000_015.0                      # in the middle of a step
KEY = bytes(range(1, 21))                 # 160 bits, fixed: never a real secret


def _place(where, key=KEY, sid="0123456789abcdef", mode=0o600, **over) -> dict:
    doc = {"v": 1, "id": sid, "secret": rc.b32(key), "algorithm": "SHA1", "digits": 6, "period": 30,
           "drawn_at": "2026-12-06T00:00:00+00:00", **over}
    path = where / rc.SECRET_NAME
    path.write_text(json.dumps(doc))
    os.chmod(path, mode)
    return doc


@pytest.fixture
def where(tmp_path):
    d = tmp_path / "restore-executor"
    d.mkdir(mode=0o700)
    _place(d)
    return d


def _code(at=AT, key=KEY) -> str:
    return rc.totp(key, at)


def _wrong(at=AT, key=KEY) -> str:
    right = {rc.hotp(key, rc.step_of(at) + d) for d in (-1, 0)}
    return next(c for c in (f"{n:06d}" for n in range(10 ** 6)) if c not in right)


def _state(where) -> dict:
    return json.loads((where / rc.STATE_NAME).read_text())


# ── The RFCs' vectors ───────────────────────────────────────────────────────────────

def test_hotp_holds_rfc_4226s_vectors():
    key = b"12345678901234567890"
    want = ["755224", "287082", "359152", "969429", "338314", "254676", "287922", "162583", "399871", "520489"]
    assert [rc.hotp(key, i) for i in range(10)] == want


@pytest.mark.parametrize("at,sha1,sha256,sha512", [
    (59, "94287082", "46119246", "90693936"),
    (1111111109, "07081804", "68084774", "25091201"),
    (1111111111, "14050471", "67062674", "99943326"),
    (1234567890, "89005924", "91819424", "93441116"),
    (2000000000, "69279037", "90698825", "38618901"),
    (20000000000, "65353130", "77737706", "47863826"),
])
def test_totp_holds_rfc_6238s_vectors(at, sha1, sha256, sha512):
    seed = b"1234567890"
    assert rc.totp(seed * 2, at, digits=8, algorithm="SHA1") == sha1
    assert rc.totp((seed * 4)[:32], at, digits=8, algorithm="SHA256") == sha256
    assert rc.totp((seed * 7)[:64], at, digits=8, algorithm="SHA512") == sha512


def test_a_secret_drawn_is_160_bits_and_its_uri_is_what_an_app_reads():
    key, doc = rc.new_secret()
    assert len(key) == rc.SECRET_BYTES and rc.unb32(doc["secret"]) == key and len(doc["id"]) == 16
    assert {k: doc[k] for k in ("v", "algorithm", "digits", "period")} == {"v": 1, "algorithm": "SHA1", "digits": 6,
                                                                          "period": 30}
    uri = rc.otpauth_uri(key, issuer="Eregion", account="restore")
    assert uri.startswith("otpauth://totp/Eregion:restore?secret=") and "digits=6" in uri and "period=30" in uri
    assert rc.new_secret()[0] != key


# ── Only the right name and the right code restore ──────────────────────────────────

def test_the_right_name_and_code_hold_and_the_step_is_taken(where):
    assert rc.check(VM, _code(), VM, AT, where) is None
    assert _state(where)["last_step"] == rc.step_of(AT)
    assert oct(os.stat(where / rc.STATE_NAME).st_mode & 0o777) == "0o600"


def test_the_code_of_the_step_before_holds_never_the_one_after_nor_two_before(where):
    """M4686: the window is the step before and the current one, at the executor's clock — never ahead."""
    assert rc.check(VM, _code(AT + 30), VM, AT, where).code == "code_wrong"
    assert rc.check(VM, _code(AT - 60), VM, AT, where).code == "code_wrong"
    assert rc.check(VM, _code(AT - 30), VM, AT, where) is None


def test_a_wrong_name_is_refused_and_never_counted(where):
    """M4687: the card's VM at the byte — another, or the same in another case, refused, the code not read."""
    for typed in (OTHER, VM.upper(), "", f"{VM} "):
        assert rc.check(typed, _code(), VM, AT, where).code == "name_mismatch"
    assert not (where / rc.STATE_NAME).exists()
    assert rc.check(VM, _code(), VM, AT, where) is None


def test_a_wrong_code_is_refused_counted_and_says_whats_left(where):
    got = rc.check(VM, _wrong(), VM, AT, where)
    assert got.code == "code_wrong" and "2 more before a lock of 15 min" in got.reason
    assert len(_state(where)["fails"]) == 1


@pytest.mark.parametrize("code", ["12345", "1234567", "12345a", " 123456", "１２３４５６", ""])
def test_a_code_not_of_six_digits_is_refused_and_never_counted(where, code):
    assert rc.check(VM, code, VM, AT, where).code == "code_wrong"
    assert not (where / rc.STATE_NAME).exists()


# ── Single use ───────────────────────────────────────────────────────────────────────

def test_a_code_replayed_is_refused(where):
    """M4688: single use — the same code, a second time within its 30 seconds, refused."""
    code = _code()
    assert rc.check(VM, code, VM, AT, where) is None
    again = rc.check(VM, code, VM, AT + 1, where)
    assert again.code == "code_used" and code not in again.reason
    assert rc.check(OTHER, code, OTHER, AT + 2, where).code == "code_used"     # used for one VM: for all


def test_an_older_code_after_a_newer_one_is_refused(where):
    assert rc.check(VM, _code(AT), VM, AT, where) is None
    assert rc.check(VM, _code(AT - 30), VM, AT + 1, where).code == "code_used"
    assert rc.check(VM, _code(AT + 30), VM, AT + 30, where) is None             # the next step holds


def test_the_register_survives_a_restart(where):
    """What a restarted executor reads is the file: a code taken before stays taken."""
    code = _code()
    assert rc.check(VM, code, VM, AT, where) is None
    assert _state(where)["last_step"] == rc.step_of(AT)                         # on disk, nothing held in memory
    assert rc.check(VM, code, VM, AT + 5, where).code == "code_used"


# ── The attempts, bounded ──────────────────────────────────────────────────────────

def test_three_wrong_codes_lock_the_vm_and_the_lock_says_its_end(where):
    """M4689: VM_FAILS wrong codes for a VM — its restore locked, the right code too, until they age out."""
    for i in range(rc.VM_FAILS):
        rc.check(VM, _wrong(), VM, AT + i, where)
    locked = rc.check(VM, _code(AT + 5), VM, AT + 5, where)
    assert locked.code == "code_locked" and "locked until" in locked.reason and "UTC" in locked.reason
    assert rc.check(OTHER, _code(AT + 5), OTHER, AT + 5, where) is None         # another VM: not locked
    later = AT + rc.FAIL_WINDOW_S + 60
    assert rc.check(VM, _code(later), VM, later, where) is None


def test_five_wrong_codes_for_all_lock_every_restore(where):
    """M4690: GLOBAL_FAILS wrong codes across VMs — every restore from a button locked."""
    for i in range(rc.GLOBAL_FAILS):
        rc.check(f"vm-example-{i:02d}", _wrong(), f"vm-example-{i:02d}", AT + i, where)
    got = rc.check("vm-example-99", _code(AT + 10), "vm-example-99", AT + 10, where)
    assert got.code == "code_locked" and "every restore from a button locked" in got.reason


def test_twenty_wrong_codes_lock_until_a_new_secret(where):
    """M4691: HARD_FAILS within a day — locked whatever the time, until a new secret is drawn."""
    at = AT
    for i in range(rc.HARD_FAILS):
        at = AT + i * (rc.FAIL_WINDOW_S + 1)
        rc.check(f"vm-example-{i:02d}", _wrong(at), f"vm-example-{i:02d}", at, where)
    later = at + rc.HARD_WINDOW_S * 2
    got = rc.check(VM, _code(later), VM, later, where)
    assert got.code == "code_locked" and "until a new secret is drawn" in got.reason
    assert "locked" in rc.status(where, later)
    _place(where, key=bytes(range(30, 50)), sid="fedcba9876543210")
    assert rc.check(VM, _code(later, bytes(range(30, 50))), VM, later, where) is None


def test_a_code_used_is_refused_and_never_counted(where):
    """TOT1c (M1874): a code taken, replayed as often as a lock would need — refused each time, nothing counted,
    nothing locked; the operator's next code holds. A replay could only lock the operator out."""
    code = _code()
    assert rc.check(VM, code, VM, AT, where) is None
    for i in range(rc.HARD_FAILS + 1):
        got = rc.check(VM, code, VM, AT + 1 + i % 25, where)
        assert got.code == "code_used" and "nothing is counted" in got.reason and code not in got.reason
    assert _state(where)["fails"] == [] and not _state(where)["hard_locked"]
    assert rc.check(VM, _code(AT + 30), VM, AT + 30, where) is None


def test_the_locks_still_count_every_wrong_code_beside_a_used_one(where):
    """TOT1c (M1875): the 3/5/20 locks whole — wrong codes counted between replays of a used one, which counts
    none: the third wrong code locks the VM, never earlier."""
    code = _code()
    assert rc.check(VM, code, VM, AT, where) is None
    for i in range(rc.VM_FAILS - 1):
        assert rc.check(VM, code, VM, AT + 1 + 2 * i, where).code == "code_used"
        assert rc.check(VM, _wrong(), VM, AT + 2 + 2 * i, where).code == "code_wrong"
    assert len(_state(where)["fails"]) == rc.VM_FAILS - 1
    assert rc.check(VM, _wrong(), VM, AT + 10, where).code == "code_locked"
    assert rc.check(VM, _code(AT + 30), VM, AT + 30, where).code == "code_locked"


# ── The secret, the register ───────────────────────────────────────────────────────

def test_without_a_secret_everything_is_refused_whatever_it_carries(tmp_path):
    """M4692: no secret drawn — every request refused, the right name included, the way to draw it said."""
    got = rc.check(VM, _code(), VM, AT, tmp_path)
    assert got.code == "second_factor" and "make imladris-restore-code" in got.reason
    assert rc.check("anything", "x", VM, AT, tmp_path).code == "second_factor"
    assert rc.status(tmp_path, AT).startswith("absent")


@pytest.mark.skipif(hasattr(os, "geteuid") and os.geteuid() == 0, reason="root reads through a mode")
@pytest.mark.parametrize("spoil", ["group", "other", "link", "dir", "form", "short", "algorithm"])
def test_a_secret_loose_or_out_of_form_refuses_everything(where, tmp_path, spoil):
    """M4693: a secret others may read, a link, not a file, or not of the form — never used."""
    path = where / rc.SECRET_NAME
    if spoil in ("group", "other"):
        os.chmod(path, 0o640 if spoil == "group" else 0o604)
    elif spoil == "link":
        real = tmp_path / "elsewhere.json"
        path.rename(real)
        path.symlink_to(real)
    elif spoil == "dir":
        path.unlink()
        path.mkdir()
    elif spoil == "form":
        path.write_text("not json")
    elif spoil == "short":
        _place(where, key=bytes(range(10)))
    else:
        _place(where, algorithm="SHA256")
    got = rc.check(VM, _code(), VM, AT, where)
    assert got.code == "second_factor", got.reason
    assert rc.b32(KEY) not in got.reason and _code() not in got.reason


def test_a_register_that_does_not_read_refuses_and_is_left_as_it_is(where):
    (where / rc.STATE_NAME).write_text('{"secret": "0123456789abcdef", "last_step": "x"}')
    os.chmod(where / rc.STATE_NAME, 0o600)
    got = rc.check(VM, _code(), VM, AT, where)
    assert got.code == "code_store_unavailable"
    assert json.loads((where / rc.STATE_NAME).read_text())["last_step"] == "x"


@pytest.mark.skipif(hasattr(os, "geteuid") and os.geteuid() == 0, reason="root writes through a mode")
def test_a_register_that_does_not_write_refuses_before_anything(where):
    """M4694: the step not written as taken — refused, never a code that could be played twice."""
    os.chmod(where, 0o500)
    try:
        got = rc.check(VM, _code(), VM, AT, where)
    finally:
        os.chmod(where, 0o700)
    assert got.code == "code_store_unavailable"


def test_a_new_secret_drops_the_old_codes_and_the_counts(where):
    for i in range(rc.VM_FAILS):
        rc.check(VM, _wrong(), VM, AT + i, where)
    new = bytes(range(60, 80))
    _place(where, key=new, sid="00112233aabbccdd")
    assert rc.check(VM, _code(AT + 5), VM, AT + 5, where).code == "code_wrong"     # the old secret's code
    assert rc.check(VM, _code(AT + 30, new), VM, AT + 30, where) is None


# ── Never the secret nor a code said ───────────────────────────────────────────────

def test_no_refusal_nor_status_ever_says_the_secret_or_a_code(where):
    secret, right, wrong = rc.b32(KEY), _code(), _wrong()
    said = [rc.check(OTHER, right, VM, AT, where), rc.check(VM, wrong, VM, AT, where),
            rc.check(VM, "12", VM, AT, where)]
    rc.check(VM, right, VM, AT, where)
    said += [rc.check(VM, right, VM, AT + 1, where)] + [rc.check(VM, wrong, VM, AT + 2 + i, where) for i in range(3)]
    texts = [str(r) for r in said] + [r.reason for r in said] + [rc.status(where, AT + 9)]
    for text in texts:
        assert secret not in text and right not in text and wrong not in text, text
    assert right not in json.dumps(_state(where))


def test_the_request_never_shows_its_code_in_its_repr():
    req = rq.Request(id="r", service="console", by={}, resource_id="x", card_id="c", before="b", issued_at=None,
                     expires_at=None, key="k", typed_vm=VM, code="246810")
    assert "246810" not in repr(req) and VM in repr(req)
