"""TOT1 (#685): the operator's one-time secret, drawn on the workstation (scripts/restore_code.py), shown there
once, confirmed by a code typed back, then placed beside the restore executor (glorfindel/restore_code.py,
``place``) — and the executor's public key, read for the watch to pin (eregion_core/restore_queue.py,
``public_line``; AL1).

Never the secret in an argument, a file of the workstation, a log or an error: it goes from the drawer's standard
output to the placer's standard input. The secrets here are drawn in tmp or fixed: never a real one. No Azure, no
network, no model, no terminal (a fake one).
"""
from __future__ import annotations

import importlib.util
import io
import json
import os
import stat
import sys
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import pytest

import eregion_core.restore_queue as rq
import eregion_core.watch_key as watch_key
from glorfindel import restore_code as rc

ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("restore_code_script_tot1", ROOT / "scripts" / "restore_code.py")
script = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(script)

VM = "vm-example-01"
AT = 1_800_000_015.0
KEY = bytes(range(1, 21))


def _doc(key=KEY, sid="0123456789abcdef", **over) -> bytes:
    return json.dumps({"v": 1, "id": sid, "secret": rc.b32(key), "algorithm": "SHA1", "digits": 6, "period": 30,
                       "drawn_at": "2026-12-06T00:00:00+00:00", **over}).encode()


def _wrong(key=KEY, at=AT) -> str:
    right = {rc.hotp(key, rc.step_of(at) + d) for d in (-1, 0)}
    return next(c for c in (f"{n:06d}" for n in range(10 ** 6)) if c not in right)


@pytest.fixture
def where(tmp_path):
    d = tmp_path / "restore-executor"
    d.mkdir(mode=0o700)
    return d


# ── place: the document checked, then written at once, 0600 ────────────────────────

def test_a_secret_placed_is_the_one_the_executor_reads_0600_its_directory_made_0700(tmp_path):
    d = tmp_path / "absent" / "restore-executor"
    got = rc.place(_doc(), d)
    assert got.id == "0123456789abcdef" and rc.read_secret(d).key == KEY
    assert stat.S_IMODE(d.stat().st_mode) == 0o700
    assert stat.S_IMODE((d / rc.SECRET_NAME).stat().st_mode) == 0o600
    assert rc.check(VM, rc.totp(KEY, AT), VM, AT, d) is None


@pytest.mark.parametrize("data, said", [
    (b"", "nothing on the standard input"),
    (b"x" * (rc.SECRET_MAX_BYTES + 1), "more than"),
    (b"{not json", "not a secret of this form"),
    (_doc(digits=8), "not a secret of this form"),
    (_doc(key=bytes(10)), "not a secret of this form"),
    (_doc(sid="../../x"), "not a secret of this form"),
])
def test_a_document_not_of_the_form_places_nothing_and_the_secret_before_holds(where, data, said):
    rc.place(_doc(), where)
    with pytest.raises(rc.Unavailable, match=said) as e:
        rc.place(data, where)
    assert rc.b32(KEY) not in str(e.value)
    assert rc.read_secret(where).key == KEY


def test_a_new_secret_placed_drops_the_old_codes_and_the_locks(where):
    """Rotation or loss: the same target — the VM locked under the old secret is free under the new one."""
    rc.place(_doc(), where)
    for i in range(rc.VM_FAILS):
        rc.check(VM, _wrong(), VM, AT + i, where)
    assert rc.check(VM, rc.totp(KEY, AT + 5), VM, AT + 5, where).code == "code_locked"
    new = bytes(range(60, 80))
    rc.place(_doc(key=new, sid="00112233aabbccdd"), where)
    assert rc.check(VM, rc.totp(KEY, AT + 31), VM, AT + 31, where).code == "code_wrong"
    assert rc.check(VM, rc.totp(new, AT + 60), VM, AT + 60, where) is None


def test_a_directory_that_is_a_link_is_refused(tmp_path):
    real = tmp_path / "real"
    real.mkdir(mode=0o700)
    link = tmp_path / "restore-executor"
    link.symlink_to(real)
    with pytest.raises(rc.Unavailable, match="not a directory"):
        rc.place(_doc(), link)
    assert not (real / rc.SECRET_NAME).exists()


def test_a_directory_open_to_others_is_refused(where):
    os.chmod(where, 0o755)
    with pytest.raises(rc.Unavailable, match="700 expected"):
        rc.place(_doc(), where)
    assert not (where / rc.SECRET_NAME).exists()


class _Stdin:
    def __init__(self, data: bytes):
        self.buffer = io.BytesIO(data)


def test_the_placer_reads_its_standard_input_and_says_the_id_never_the_secret(where, monkeypatch, capsys):
    monkeypatch.setattr(sys, "stdin", _Stdin(_doc()))
    assert rc.main(["place", str(where)]) == 0
    err = capsys.readouterr().err
    assert "0123456789abcdef" in err and rc.b32(KEY) not in err
    monkeypatch.setattr(sys, "stdin", _Stdin(b""))
    assert rc.main(["place", str(where)]) == 1
    assert rc.main(["draw"]) == 2 and rc.main([]) == 2
    assert rc.read_secret(where).key == KEY


# ── scripts/restore_code.py: drawn, shown once, confirmed, then written for the placer ────

class _Tty(io.StringIO):
    def isatty(self):
        return True


class _Pipe(io.StringIO):
    def isatty(self):
        return False


def _key_of(uri: str) -> bytes:
    return rc.unb32(parse_qs(urlparse(uri).query)["secret"][0])


def _uri_shown(tty: _Tty) -> str:
    return next(w for w in tty.getvalue().split() if w.startswith("otpauth://"))


def test_a_code_of_the_new_secret_typed_back_writes_its_document_and_clears_the_screen():
    tty, out = _Tty(), _Pipe()
    ask = lambda prompt: rc.totp(_key_of(_uri_shown(tty)), AT)    # noqa: E731
    assert script.draw(tty, out, label="local", ask=ask, clock=lambda: AT, qrencode="") == 0
    doc = json.loads(out.getvalue())
    key = rc.unb32(doc["secret"])
    assert key == _key_of(_uri_shown(tty)) and len(key) * 8 >= 160
    assert rc.secret_of(out.getvalue().encode()).id == doc["id"]
    assert tty.getvalue().rindex(script.CLEAR) > tty.getvalue().index("otpauth://")
    assert "restore%20%28local%29" in _uri_shown(tty) or "restore (local)" in _uri_shown(tty)


def test_three_wrong_codes_write_nothing_and_say_the_secret_before_holds():
    tty, out = _Tty(), _Pipe()
    asked = []

    def ask(prompt):
        asked.append(prompt)
        return _wrong(_key_of(_uri_shown(tty)))

    assert script.draw(tty, out, ask=ask, clock=lambda: AT, qrencode="") == 1
    assert out.getvalue() == "" and len(asked) == script.TRIES
    assert "nothing is placed, the secret before still holds" in tty.getvalue()
    assert tty.getvalue().rindex(script.CLEAR) > tty.getvalue().index("otpauth://")


def test_the_qr_code_gets_the_uri_on_its_standard_input_never_in_its_arguments():
    tty, out, ran = _Tty(), _Pipe(), []

    class Done:
        returncode = 0

    def run(argv, input=None, stdout=None, check=None):
        ran.append((argv, input))
        return Done()

    keys = []

    def ask(prompt):
        keys.append(_key_of(ran[0][1].decode()))
        return rc.totp(keys[0], AT)

    assert script.draw(tty, out, ask=ask, clock=lambda: AT, qrencode="/usr/bin/qrencode", run=run) == 0
    (argv, given), = ran
    assert argv == ["/usr/bin/qrencode", "-t", "ANSIUTF8"] and given.startswith(b"otpauth://")
    assert "otpauth://" not in tty.getvalue()                    # the QR code alone on the screen
    assert rc.unb32(json.loads(out.getvalue())["secret"]) == keys[0]


def test_without_qrencode_or_when_it_fails_the_uri_is_shown():
    tty = _Tty()
    assert script.show("otpauth://totp/x?secret=AAAA", tty, qrencode="") == "uri"
    assert "otpauth://totp/x?secret=AAAA" in tty.getvalue()

    class Failed:
        returncode = 1

    tty = _Tty()
    assert script.show("otpauth://totp/x?secret=AAAA", tty, qrencode="qrencode", run=lambda *a, **k: Failed()) == "uri"
    assert "otpauth://totp/x?secret=AAAA" in tty.getvalue() and "did not draw it" in tty.getvalue()


def test_the_guard_refuses_a_code_session_and_a_lot_worktree(tmp_path):
    here = tmp_path / "checkout"
    here.mkdir()
    assert script.guard({}, cwd=here, here=here) == ""
    assert "EREGION_AGENT_SESSION" in script.guard({"EREGION_AGENT_SESSION": "1"}, cwd=here, here=here)
    lot = tmp_path / ".claude" / "worktrees" / "lot-x"
    lot.mkdir(parents=True)
    assert "worktree" in script.guard({}, cwd=lot, here=here)


def test_refused_in_a_code_session_before_anything_is_drawn(monkeypatch, capsys):
    drawn = []
    monkeypatch.setattr(script.rc, "new_secret", lambda *a, **k: drawn.append(1))
    assert script.main(["draw"], env={"EREGION_AGENT_SESSION": "1"}, stdout=_Pipe()) == 1
    assert script.main(["--guard-only"], env={"EREGION_AGENT_SESSION": "1"}) == 1
    assert "nothing is drawn" in capsys.readouterr().err and not drawn


def test_a_standard_output_that_is_a_terminal_or_no_terminal_draws_nothing(monkeypatch, capsys):
    monkeypatch.setattr(script, "guard", lambda env=None, cwd=None, here=None: "")
    drawn = []
    monkeypatch.setattr(script.rc, "new_secret", lambda *a, **k: drawn.append(1))
    assert script.main(["draw"], stdout=_Tty(), open_tty=_Tty) == 1
    assert "standard output is a terminal" in capsys.readouterr().err

    def no_tty():
        raise OSError("no tty")

    assert script.main(["draw"], stdout=_Pipe(), open_tty=no_tty) == 1
    assert "/dev/tty" in capsys.readouterr().err
    assert script.main(["draw", "--label", "a b"], stdout=_Pipe(), open_tty=_Tty) == 2
    assert script.main(["--guard-only"]) == 0
    assert not drawn


def test_the_targets_pipe_the_document_and_check_the_host_before_drawing():
    """make restore-code and make imladris-restore-code: the guard first, alone; on Imladris the pinned host
    key checked before anything is drawn; the document only on a pipe, placed by a container without a
    network — never an argument, never a file of the workstation."""
    makefile = (ROOT / "Makefile").read_text(encoding="utf-8")

    def body(target):
        return makefile.split(f"\n{target}:", 1)[1].split("\n\n", 1)[0]

    local = body("restore-code")
    assert local.index("--guard-only") < local.index("draw --label local | $(PYTHON) -m glorfindel.restore_code place")
    remote = body("imladris-restore-code-go")
    assert remote.index("--guard-only") < remote.index("$(HOST_KNOWN_CHECK)") < remote.index(
        "$(IDENTITY_SSH_CHECK)") < remote.index("draw --label imladris | $(IDENTITY_SSH_ARGV) '$(RESTORE_CODE_PLACE)'")
    assert body("imladris-restore-code").index("--guard-only") < body("imladris-restore-code").index("ORO_SUBMAKE")
    place = makefile.split("\nRESTORE_CODE_PLACE = ", 1)[1].split("\n", 1)[0]
    for flag in ("docker run --rm -i", "--network none", "--read-only", "--cap-drop ALL",
                 "-m glorfindel.restore_code place"):
        assert flag in place
    for text in (local, remote, place):
        assert "mktemp" not in text and "> " not in text.replace("2>&1", "").replace(">&2", "")


# ── The executor's public key, the line the watch pins (AL1) ───────────────────────

def test_the_public_line_is_the_executors_public_half_never_drawn_here(tmp_path, capsys):
    d = tmp_path / "restore-executor"
    with pytest.raises(watch_key.KeyUnavailable, match="first start"):
        rq.public_line(d)
    assert not d.exists() or not (d / watch_key.RESTORE_KEY_FILE).exists()
    assert rq.main(["public", str(d)]) == 1
    signer = watch_key.load_or_create(d, name=watch_key.RESTORE_KEY_FILE)
    line = rq.public_line(d)
    assert line == f"{rq.KEY_ENV}={watch_key.public_text(signer.public)}"
    assert watch_key.parse_pin(line.split("=", 1)[1])[0] == signer.public
    capsys.readouterr()
    assert rq.main(["public", str(d)]) == 0
    got = capsys.readouterr()
    assert got.out.strip() == line and "fingerprint" in got.err and line not in got.err
    assert rq.main([]) == 2 and rq.main(["private", str(d)]) == 2


# ── host_env.py --check: the executor's key, as the watch reads it ─────────────────────

def _host_env():
    spec = importlib.util.spec_from_file_location("host_env_tot1", ROOT / "infra" / "glorfindel-host" / "host_env.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _check(tmp_path, env: dict):
    path = tmp_path / "host.env"
    path.write_text("EREGION_CONSOLE_TOKEN=fake-token\nEREGION_ACTION_QUEUE=0\nANTHROPIC_API_KEY=fake-key\n"
                    + "".join(f"{k}={v}\n" for k, v in env.items()), encoding="utf-8")
    try:
        return _host_env().check(str(path)), ""
    except SystemExit as e:
        return "refused", str(e)


def test_check_refuses_a_restore_key_the_watch_would_not_read_and_says_an_empty_one(tmp_path, capsys):
    """AL1: judged flag on or off, never its value said; empty with the flag on, said, never refused — every
    write of the executor a critical card."""
    for value, said in (("fake-not-a-key", "is no key the watch reads"), ("ed25519:fake", "is no key the watch reads"),
                        ("   # later", "holds only a comment")):
        code, message = _check(tmp_path, {"EREGION_RESTORE_KEY": value})
        assert code == "refused" and f"EREGION_RESTORE_KEY {said}" in message, message
        assert "fake" not in message.split("EREGION_RESTORE_KEY", 1)[1].split("(")[0]
    good = watch_key.public_text(watch_key.Signer(bytes(range(160, 192))).public)
    capsys.readouterr()
    assert _check(tmp_path, {"EREGION_RESTORE_QUEUE": "1", "EREGION_RESTORE_KEY": good}) == (0, "")
    assert "EREGION_RESTORE_KEY" not in capsys.readouterr().err
    assert _check(tmp_path, {"EREGION_RESTORE_QUEUE": "1"}) == (0, "")
    err = capsys.readouterr().err
    assert "EREGION_RESTORE_QUEUE=1 with EREGION_RESTORE_KEY empty" in err and "make imladris-restore-key" in err
    assert _check(tmp_path, {}) == (0, "")
    assert "EREGION_RESTORE_KEY" not in capsys.readouterr().err


def test_the_keys_warning_says_the_gestures_that_recreate_the_containers_as_the_doc_writes_them():
    """TOT1b: make imladris-push only lays .env on Imladris — the warning says the gestures that make the watch, the
    console and the bot read the flag, and the watch its key, each word for word as docs/operations.md writes them
    (« Allumer le restore depuis un bouton (TOT1) », steps 3 and 6), never one of its own."""
    said = _host_env().restore_key_warning({"EREGION_RESTORE_QUEUE": "1"})
    doc = (ROOT / "docs" / "operations.md").read_text(encoding="utf-8")
    section = doc.split("### Allumer le restore depuis un bouton (TOT1)", 1)[1].split("\n### ", 1)[0]
    gestures = ("make imladris-ssh", "cd eregion && docker compose --profile bot up -d watch war-room bot",
                "cd eregion && docker compose up -d --no-deps watch")
    for gesture in gestures:
        assert gesture in said and gesture in section, gesture
    assert said.index("make imladris-push") < said.index(gestures[0]) < said.index(gestures[1]) < said.index(gestures[2])
    assert "the watch, the console and the bot read the flag once recreated" in said
    assert "“Allumer le restore depuis un bouton (TOT1)”" in said
    assert _host_env().restore_key_warning({"EREGION_RESTORE_QUEUE": "1", "EREGION_RESTORE_KEY": "x"}) == ""
