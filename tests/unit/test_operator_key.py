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


def test_the_derivation_is_bcrypt_at_64_rounds_outside_the_tests(tmp_path, monkeypatch):
    """The cost read in the file the production draw writes (review r2, 6), not in the constant alone."""
    text = (Path(ok.__file__)).read_text(encoding="utf-8")
    assert re.search(r"^KDF_ROUNDS = 64\b", text, re.M)
    monkeypatch.setattr(ok, "KDF_ROUNDS", 64)
    d = tmp_path / "operator"
    _draw(d, tmp_path)
    assert ok.envelope((d / ok.KEY_FILE).read_bytes()) == ("aes256-ctr", "bcrypt", 64)
    assert _load(d, tmp_path).public


def test_a_key_of_a_weaker_derivation_is_refused_at_load(tmp_path, monkeypatch):
    d = tmp_path / "operator"
    monkeypatch.setattr(ok, "KDF_ROUNDS", 1)
    _draw(d, tmp_path)
    assert ok.envelope((d / ok.KEY_FILE).read_bytes())[2] == 1
    monkeypatch.setattr(ok, "KDF_ROUNDS", 2)
    with pytest.raises(watch_key.KeyUnavailable, match="weaker than"):
        _load(d, tmp_path)


def test_the_envelope_of_a_key_in_clear_and_of_what_is_none():
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from cryptography.hazmat.primitives.serialization import Encoding, NoEncryption, PrivateFormat
    clear = Ed25519PrivateKey.generate().private_bytes(Encoding.PEM, PrivateFormat.OpenSSH, NoEncryption())
    assert ok.envelope(clear) == ("none", "none", 0)
    for bad in (b"", b"-----BEGIN PRIVATE KEY-----\nAAAA\n-----END PRIVATE KEY-----\n",
                b"-----BEGIN OPENSSH PRIVATE KEY-----\nb3BlbnNzaC1rZXktdjEA\n-----END OPENSSH PRIVATE KEY-----\n"):
        with pytest.raises(ValueError):
            ok.envelope(bad)


def test_without_bcrypt_the_key_is_neither_drawn_nor_opened_and_it_is_said(tmp_path):
    """bcrypt blocked in a fresh interpreter (review r2, 1): said « make install », never « wrong passphrase »."""
    d = tmp_path / "operator"
    _draw(d, tmp_path)
    code = (
        "import sys; sys.modules['bcrypt'] = None\n"
        "from pathlib import Path\n"
        "from eregion_core import operator_key as ok, watch_key\n"
        "ok.KDF_ROUNDS = 2\n"
        f"d, home = Path({str(d)!r}), Path({str(tmp_path)!r})\n"
        "for act in (lambda: ok.load(%r, d, home=home, homes=Path('/nonexistent-homes')),\n"
        "            lambda: ok.draw(%r, home / 'other', home=home, homes=Path('/nonexistent-homes'))):\n"
        "    try:\n"
        "        act(); print('OPENED')\n"
        "    except watch_key.KeyUnavailable as e:\n"
        "        print(e)\n" % (PASS, PASS))
    import subprocess
    import sys
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=60,
                         cwd=Path(ok.__file__).resolve().parents[1])
    lines = out.stdout.splitlines()
    assert out.returncode == 0, out.stderr
    assert len(lines) == 2 and all("bcrypt package is absent" in ln and "make install" in ln for ln in lines), lines
    assert not (tmp_path / "other" / ok.KEY_FILE).exists()


def test_a_passphrase_that_is_not_text_is_said_not_raised(tmp_path):
    """A passphrase the terminal did not decode (a lone surrogate, review r2, 3): refused in words."""
    with pytest.raises(watch_key.KeyUnavailable, match="not UTF-8"):
        _draw(tmp_path / "operator", tmp_path, "correct horse \udcff battery")
    d = tmp_path / "other"
    _draw(d, tmp_path)
    with pytest.raises(watch_key.KeyUnavailable, match="not UTF-8"):
        _load(d, tmp_path, "correct horse \udcff battery")


@pytest.mark.parametrize("linked", [".eregion", "operator"])
def test_a_managed_directory_that_is_a_link_is_never_followed(tmp_path, monkeypatch, linked):
    """Under the home, `.eregion` and `operator` opened without a link (review r2, 5)."""
    monkeypatch.setenv("HOME", str(tmp_path))
    elsewhere = tmp_path / "elsewhere"
    _draw(elsewhere / "operator", tmp_path)
    if linked == ".eregion":
        (tmp_path / ".eregion").symlink_to(elsewhere)
    else:
        (tmp_path / ".eregion").mkdir()
        (tmp_path / ".eregion" / "operator").symlink_to(elsewhere / "operator")
    d = tmp_path / ".eregion" / "operator"
    with pytest.raises(watch_key.KeyUnavailable, match="is a link or not a directory"):
        _load(d, tmp_path)
    with pytest.raises(watch_key.KeyUnavailable, match="is a link or not a directory"):
        _draw(tmp_path / ".eregion" / "operator", tmp_path, "another passphrase here")


def test_a_key_directory_open_to_others_is_refused_at_load(tmp_path):
    d = tmp_path / "operator"
    _draw(d, tmp_path)
    d.chmod(0o750)
    with pytest.raises(watch_key.KeyUnavailable, match="open to others"):
        _load(d, tmp_path)


def test_a_fifo_at_the_key_s_name_never_blocks(tmp_path):
    import os
    d = tmp_path / "operator"
    d.mkdir(mode=0o700)
    os.mkfifo(d / ok.KEY_FILE, 0o600)
    with pytest.raises(watch_key.KeyUnavailable, match="not a regular file"):
        _load(d, tmp_path)


def test_the_tests_draw_in_tmp_never_the_operator_s_home(tmp_path):
    assert tmp_path in ok.key_dir().parents
