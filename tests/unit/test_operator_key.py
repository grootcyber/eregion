"""IR1ch (#1503; Q9.9 decided by Jonathan, 02/12): the operator's key — drawn on the workstation, never on
Imladris, encrypted by a passphrase: the file alone signs nothing, and a code session that reads it cannot.
Keys drawn in tmp at a few rounds (tests/unit/conftest.py), never a real one; no network."""
from __future__ import annotations

import re
import stat
from pathlib import Path

import pytest

from eregion_core import operator_key as ok
from eregion_core import watch_key

PASS = "correct horse battery staple"
NOWHERE = Path("/nonexistent-homes")


def _draw(d, home, passphrase=PASS):
    return ok.draw(passphrase, d, home=home, homes=NOWHERE)


def _load(d, home, passphrase=PASS):
    return ok.load(passphrase, d, home=home, homes=NOWHERE)


def test_the_key_is_drawn_encrypted_0600_and_opened_by_its_passphrase(tmp_path):
    d = tmp_path / "operator"
    signer = _draw(d, tmp_path)
    key = d / ok.KEY_FILE
    data = key.read_bytes()
    assert data.startswith(b"-----BEGIN OPENSSH PRIVATE KEY-----")
    assert stat.S_IMODE(key.stat().st_mode) == 0o600 and stat.S_IMODE(d.stat().st_mode) == 0o700
    assert _load(d, tmp_path).public == signer.public
    assert PASS.encode() not in data
    from cryptography.hazmat.primitives.serialization import load_ssh_private_key
    with pytest.raises(TypeError):
        load_ssh_private_key(data, None)        # encrypted: no key without the passphrase


def test_a_wrong_passphrase_opens_nothing_and_is_never_said(tmp_path):
    d = tmp_path / "operator"
    _draw(d, tmp_path)
    for wrong in ("correct horse battery stapler", "x"):
        with pytest.raises(watch_key.KeyUnavailable) as e:
            _load(d, tmp_path, wrong)
        assert "passphrase does not open" in str(e.value) and wrong not in str(e.value)


def test_no_passphrase_typed_opens_nothing(tmp_path):
    d = tmp_path / "operator"
    _draw(d, tmp_path)
    with pytest.raises(watch_key.KeyUnavailable, match="no passphrase typed"):
        _load(d, tmp_path, "")


def test_a_key_not_encrypted_is_refused_at_load(tmp_path):
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from cryptography.hazmat.primitives.serialization import Encoding, NoEncryption, PrivateFormat
    d = tmp_path / "operator"
    d.mkdir(mode=0o700)
    clear = Ed25519PrivateKey.generate().private_bytes(Encoding.PEM, PrivateFormat.OpenSSH, NoEncryption())
    (d / ok.KEY_FILE).write_bytes(clear)
    (d / ok.KEY_FILE).chmod(0o600)
    with pytest.raises(watch_key.KeyUnavailable, match="is not encrypted"):
        _load(d, tmp_path)


def test_a_short_passphrase_draws_nothing(tmp_path):
    d = tmp_path / "operator"
    with pytest.raises(watch_key.KeyUnavailable, match=f"at least {ok.PASSPHRASE_MIN}"):
        _draw(d, tmp_path, "a" * (ok.PASSPHRASE_MIN - 1))
    assert not (d / ok.KEY_FILE).exists()


def test_a_key_is_never_drawn_again(tmp_path):
    d = tmp_path / "operator"
    first = _draw(d, tmp_path)
    with pytest.raises(watch_key.KeyUnavailable, match="never drawn again"):
        _draw(d, tmp_path, "another passphrase here")
    assert _load(d, tmp_path).public == first.public


def test_signing_never_draws_a_key(tmp_path):
    d = tmp_path / "operator"
    with pytest.raises(watch_key.KeyUnavailable, match="make operator-key"):
        _load(d, tmp_path)
    assert not d.exists()


@pytest.mark.parametrize("act", ["draw", "load"])
def test_the_key_is_never_drawn_nor_used_on_imladris(tmp_path, act):
    d = tmp_path / "operator"
    _draw(d, tmp_path)
    (tmp_path / ok.IMLADRIS_MARK).touch()
    with pytest.raises(watch_key.KeyUnavailable, match="Imladris"):
        getattr(ok, act)(PASS, tmp_path / "elsewhere" if act == "draw" else d, home=tmp_path, homes=NOWHERE)
    assert not (tmp_path / "elsewhere").exists()


def test_imladris_is_seen_from_another_home_too(tmp_path):
    """Under sudo the home is /root: the mark in a home under /home still says Imladris (review r1, 6)."""
    homes = tmp_path / "home"
    (homes / "glorfindel").mkdir(parents=True)
    (homes / "glorfindel" / ok.IMLADRIS_MARK).touch()
    root = tmp_path / "root"
    root.mkdir()
    assert "this host is Imladris" in ok.imladris_refusal(root, homes)
    assert ok.imladris_refusal(root, tmp_path / "nohomes") == ""
    with pytest.raises(watch_key.KeyUnavailable, match="Imladris"):
        ok.draw(PASS, tmp_path / "operator", home=root, homes=homes)


def test_a_key_readable_by_others_or_a_link_is_never_used(tmp_path):
    d = tmp_path / "operator"
    _draw(d, tmp_path)
    (d / ok.KEY_FILE).chmod(0o644)
    with pytest.raises(watch_key.KeyUnavailable, match="readable by others"):
        _load(d, tmp_path)
    (d / ok.KEY_FILE).chmod(0o600)
    other = tmp_path / "other"
    _draw(other, tmp_path)
    (d / ok.KEY_FILE).unlink()
    (d / ok.KEY_FILE).symlink_to(other / ok.KEY_FILE)
    with pytest.raises(watch_key.KeyUnavailable):
        _load(d, tmp_path)


def test_the_key_is_never_kept_under_glorfindel_nor_runs(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    with pytest.raises(watch_key.KeyUnavailable, match="glorfindel"):
        _draw(tmp_path / ".glorfindel" / "operator", tmp_path)


def test_the_derivation_is_bcrypt_at_64_rounds_outside_the_tests():
    text = (Path(ok.__file__)).read_text(encoding="utf-8")
    assert re.search(r"^KDF_ROUNDS = 64\b", text, re.M)


def test_the_tests_draw_in_tmp_never_the_operator_s_home(tmp_path):
    assert tmp_path in ok.key_dir().parents
