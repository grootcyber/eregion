"""`make operator-key`, `make identity-act REQUEST=<id>` (IR1ch, #1503; docs/design/reponse-identite.md, §9.13):
the operator's gesture for a heavy verb of identity, tested dry.

The command runs against a fake `ssh` first on PATH, which runs the remote command with bash in a tmp directory
standing for Imladris's home — scripts/identity_remote.py included, by the local python3: nothing connects,
nothing reaches Azure nor Graph. The key is drawn in tmp, encrypted by a test passphrase, never a real one. The
oracles are written here: never in a code session, never on Imladris, never without a terminal, a name typed
nor the key's passphrase read without echo; the passphrase never said; the request shown so two requests never
read alike; its very bytes signed, the approval beside it, opened without a link at any level; identity's
check passes on what was deposited — and refuses it once the request changed. IR1cl (#1511): the known_hosts
given to ssh a private copy of the pinned key alone, the ssh of the pinned form alone, the directory the one
Compose resolves (a fake ``docker``), what is approved framed, an outcome unknown said uncertain. IR1cm (#1611):
the first 8 characters of the object id typed from the Discord card, hidden in the frame and the JSON, signed."""
from __future__ import annotations

import base64
import getpass
import importlib.util
import io
import json
import os
import re
import shlex
import shutil
import signal
import stat
import struct
import subprocess
import sys
import time
import types
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))


def _load(name: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


bs = _load("bench_shared")
act = _load("identity_act")
from eregion_core import action_queue as aq  # noqa: E402
from eregion_core import identity_operator as op  # noqa: E402
from eregion_core import operator_key as ok  # noqa: E402
from eregion_core import watch_key  # noqa: E402

RID = "0123456789abcdef0123456789abcdef"
TARGET = "a1b2c3d4-1111-1111-1111-111111111111"
PREFIX = TARGET[:8]                 # IR1cm: what the Discord card shows, typed by the operator
# The watch's proposal the request answers, as identity_queue.proposal_refusal returns it (its plane, its target):
# the one the 8 characters are compared with.
PROPOSAL = {"plane": "identity", "target": {"type": "servicePrincipal", "id": TARGET}}


def _request(**change) -> bytes:
    """A request of identity's queue (eregion_core/identity_queue.REQUEST_FIELDS), its bytes as the console
    writes them — the signature a placeholder: the command never checks it, identity does."""
    doc = {"v": 1, "kind": "identity_request", "id": RID, "service": "console", "by": "operator",
           "verb": "entra_disable_principal", "tenant": "dir_tenant", "target": TARGET, "card": "card-app-target",
           "issued_at": "2026-12-04T09:00:00+00:00", "expires_at": "2026-12-04T09:15:00+00:00",
           "key": "SHA256:" + "k" * 43, "sig": "S" * 88}
    doc.update(change)
    return (json.dumps({k: v for k, v in doc.items() if v is not None}) + "\r\n").encode()


REQUEST = _request()
_HEAD = struct.pack(">I", 11) + b"ssh-ed25519" + struct.pack(">I", 32)
HOST_KEY = base64.b64encode(_HEAD + bytes(range(32))).decode()          # Imladris's, pinned: a test key
OTHER_KEY = base64.b64encode(_HEAD + bytes(range(1, 33))).decode()      # another, for the same address
FINGERPRINT = act.fingerprint_of(_HEAD + bytes(range(32)))
PASS = "correct horse battery staple"
NOWHERE = Path("/nonexistent-homes")
HOME = Path("/nonexistent-home")
NONCE = "a" * 32
needs_make = pytest.mark.skipif(shutil.which("make") is None, reason="make not installed")


def ssh_line(known: Path, *, first: str = "") -> str:
    """The command's ssh as the Makefile composes it (IDENTITY_ACT_SSH: HOST_SSH_OPTS, IR1cj's order), its
    known_hosts a real file."""
    return (f"ssh -F none {first}-o StrictHostKeyChecking=yes -o UserKnownHostsFile={known} "
            "-o GlobalKnownHostsFile=/dev/null -o UpdateHostKeys=no -o HostKeyAlgorithms=ssh-ed25519 "
            "-o ControlMaster=no -o ControlPath=none glorfindel@10.0.0.4")


@pytest.fixture
def known(tmp_path):
    k = tmp_path / "h0_known_hosts"
    k.write_text(f"10.0.0.4 ssh-ed25519 {HOST_KEY}\n")
    return k


def _compose(source, *more) -> dict:
    """``docker compose --profile identity config --format json identity``, as Compose prints it."""
    vols = [{"type": "bind", "source": str(source), "target": "/app/runs/console/identity"}, *more]
    return {"name": "eregion", "services": {"identity": {"image": "eregion-glorfindel", "volumes": vols}}}


@pytest.fixture
def imladris(tmp_path, monkeypatch, known):
    """A fake `ssh` that logs its argv and runs the remote command with bash in ``imladris/`` (its home), stdin
    passed through — or exits FAKE_SSH_RC on a deposit; a fake `docker` that prints ``compose.json`` as
    Compose's config (absent: Compose fails), and logs its argv and directory; the console's directory of
    identity requests there, holding one request."""
    bindir, home = tmp_path / "bin", tmp_path / "imladris"
    folder = home / act.REMOTE_DIR
    folder.mkdir(parents=True)
    bindir.mkdir()
    (folder / f"{RID}.json").write_bytes(REQUEST)
    log = tmp_path / "ssh.jsonl"
    (bindir / "ssh").write_text(
        f"#!{sys.executable}\nimport json, os, sys\n"
        f"open({str(log)!r}, 'a').write(json.dumps(sys.argv[1:]) + '\\n')\n"
        "if os.environ.get('FAKE_SSH_RC') and sys.argv[-1].split()[-3:-2] == ['deposit']:\n"
        "    sys.exit(int(os.environ['FAKE_SSH_RC']))\n"
        f"os.chdir({str(home)!r})\nos.execvp('bash', ['bash', '-c', sys.argv[-1]])\n")
    (bindir / "ssh").chmod(0o755)
    compose = tmp_path / "compose.json"
    compose.write_text(json.dumps(_compose(folder)))
    (bindir / "docker").write_text(
        f"#!{sys.executable}\nimport json, os, sys\n"
        f"open({str(tmp_path / 'docker.jsonl')!r}, 'a').write(json.dumps([os.getcwd(), *sys.argv[1:]]) + '\\n')\n"
        f"if not os.path.exists({str(compose)!r}):\n    sys.exit(1)\n"
        f"sys.stdout.write(open({str(compose)!r}).read())\n")
    (bindir / "docker").chmod(0o755)
    monkeypatch.setenv("PATH", f"{bindir}{os.pathsep}{os.environ['PATH']}")
    monkeypatch.setattr(sys.modules[__name__], "SSH", ssh_line(known))

    def calls():
        return [json.loads(ln) for ln in log.read_text().splitlines()] if log.exists() else []
    return folder, calls


SSH = ""        # set by the fixture `imladris`, to its known_hosts


@pytest.fixture
def key_dir(tmp_path):
    d = tmp_path / "operator"
    ok.draw(PASS, d, home=tmp_path, homes=NOWHERE)
    return d


def _main(*answers, args=(), env=None, tty=True, key=None, home=None, said=None, where=Path("/"), secret=PASS,
          homes=NOWHERE):
    queue = list(answers)
    said = [] if said is None else said

    def ask(prompt):
        said.append(prompt)
        if not queue:
            raise EOFError
        return queue.pop(0)
    full = {"PATH": os.environ["PATH"], "IDENTITY_H0_SSH": SSH, "IDENTITY_H0_FINGERPRINT": FINGERPRINT,
            "IDENTITY_REQUEST": RID, **(env or {})}
    code = act.main(list(args), full, cwd=where, here=where, ask=ask, say=said.append,
                    ask_secret=lambda _p: secret, tty=tty, directory=key, home=home or HOME, homes=homes)
    return code, said


def _identity_check(folder, key_dir):
    pin = ok.load(PASS, key_dir, home=HOME, homes=NOWHERE).public
    return op.verify((folder / f"{RID}{op.SUFFIX}").read_bytes(), request_id=RID,
                     request_bytes=(folder / f"{RID}.json").read_bytes(), proposal=PROPOSAL, pin=pin,
                     now=datetime.now(timezone.utc), seen=aq.SeenFile(folder.parent / "seen.json"))


def _steps():
    return act.Steps({"IDENTITY_H0_SSH": SSH, "IDENTITY_H0_FINGERPRINT": FINGERPRINT})


def _deposit(rid=RID, text="{}", nonce=NONCE):
    steps = _steps()
    try:
        return steps.deposit(rid, text, nonce)
    finally:
        steps.close()


def _known_of(call: list[str]) -> str:
    return next(w for w in call if w.startswith("UserKnownHostsFile="))


# ── The gesture, whole ────────────────────────────────────────────────────────────────

def test_the_request_s_very_bytes_are_signed_and_the_approval_lies_beside_it(imladris, key_dir, known):
    folder, calls = imladris
    code, said = _main("app-target", PREFIX, "y", key=key_dir)
    assert code == 0, said
    path = folder / f"{RID}{op.SUFFIX}"
    doc = json.loads(path.read_bytes())
    assert doc["request"] == {"id": RID, "digest": op.digest(REQUEST)}     # \r\n included: the bytes as read
    assert doc["typed"] == "app-target"
    assert oct(path.stat().st_mode & 0o777) == "0o600"
    assert sorted(p.name for p in folder.iterdir()) == [f"{RID}.json", f"{RID}{op.SUFFIX}"]
    assert _identity_check(folder, key_dir).typed == "app-target"
    assert calls() and all(c[:2] == ["-F", "none"] and "BatchMode=yes" in c for c in calls())
    assert len({_known_of(c) for c in calls()}) == 1 and _known_of(calls()[0]) != f"UserKnownHostsFile={known}"
    assert not Path(_known_of(calls()[0]).split("=", 1)[1]).exists()           # the private copy removed
    assert "this workstation's clock" in said[-1]
    assert PASS not in "\n".join(said) and not any(PASS in " ".join(c) for c in calls())


def test_the_request_is_shown_as_json_two_requests_never_alike(imladris, key_dir):
    folder, _ = imladris
    long_value = "".join(f"{i:03d}" for i in range(200))           # 600 characters, whole
    tricky = json.dumps({"id": RID, "verb": "entra_disable_principal", "tenant": "dir_tenant", "target": TARGET,
                         "note": "x\x1b[2Jy", "esc": "\\u001b", "a_long_field_name_" * 4: long_value,
                         "card": {"name": "a"}, "card.name": "b", "s": "[]", "l": [], "e": {},
                         "name": "\u0430pp-target", "sig": "S" * 88}, ensure_ascii=False).encode()
    (folder / f"{RID}.json").write_bytes(tricky)
    code, said = _main("app-target", PREFIX, "n", key=key_dir)
    text = "\n".join(said)
    assert code == 1 and "\x1b" not in text and "\u0430" not in text
    assert '"note": "x\\u001b[2Jy"' in text and '"esc": "\\\\u001b"' in text        # the escape and its text apart
    assert f'"{"a_long_field_name_" * 4}": "{long_value}"' in text                 # a name and a value whole
    assert '"card.name": "b"' in text and '"name": "a"' in text                   # a dotted key, a nested field
    assert '"s": "[]"' in text and '"l": []' in text and '"e": {}' in text        # a string, an array, {}
    assert '"name": "\\u0430pp-target"' in text and any("out of ASCII" in s for s in said)   # a look-alike seen
    assert '"sig"' not in text and op.digest(tricky) in text
    assert not (folder / f"{RID}{op.SUFFIX}").exists()


def test_a_request_changed_after_the_gesture_is_refused_by_identity(imladris, key_dir):
    folder, _ = imladris
    assert _main("app-target", PREFIX, "y", key=key_dir)[0] == 0
    (folder / f"{RID}.json").write_bytes(REQUEST.replace(TARGET.encode(), b"22222222-2222-2222-2222-222222222222"))
    with pytest.raises(op.Refused) as e:
        _identity_check(folder, key_dir)
    assert e.value.code == "other_request"


def test_dry_run_signs_nothing_it_deposits(imladris, key_dir):
    folder, calls = imladris
    code, said = _main("app-target", PREFIX, "y", key=key_dir, env={"IDENTITY_DRY_RUN": "1"})
    assert code == 0 and any(s.startswith("DRY_RUN: nothing deposited") for s in said)
    assert not (folder / f"{RID}{op.SUFFIX}").exists()
    assert len(calls()) == 1 and calls()[0][-1].endswith(f" read {RID} {act.READ_MAX}")   # the read alone


# ── The passphrase (Q9.9) ─────────────────────────────────────────────────────────────

@pytest.mark.parametrize("secret", ["correct horse battery stapler", ""])
def test_a_wrong_or_no_passphrase_signs_nothing_and_is_never_said(imladris, key_dir, secret):
    folder, calls = imladris
    code, said = _main("app-target", PREFIX, "y", key=key_dir, secret=secret)
    assert code == 1 and "The operator's key" in said[-1]
    assert not (folder / f"{RID}{op.SUFFIX}").exists() and len(calls()) == 1
    assert not secret or secret not in "\n".join(said)


def test_a_terminal_that_cannot_hide_the_passphrase_signs_nothing(imladris, key_dir):
    folder, calls = imladris
    code, said = _main("app-target", PREFIX, "y", key=key_dir, secret=None)
    assert code == 1 and "could not hide the passphrase" in said[-1]
    assert not (folder / f"{RID}{op.SUFFIX}").exists()


def test_the_secret_is_never_read_in_clear_when_echo_cannot_be_turned_off(monkeypatch):
    """getpass's fallback warns, then reads stdin with echo (review r2): the warning refuses, stdin unread."""
    stdin = io.StringIO("a passphrase that would echo\n")
    monkeypatch.setattr(sys, "stdin", stdin)
    assert act.read_secret("Passphrase: ", reader=getpass.fallback_getpass) is None
    assert stdin.tell() == 0
    assert act.read_secret("Passphrase: ", reader=lambda p: "typed hidden") == "typed hidden"


def test_the_passphrase_is_asked_after_the_name_never_before_the_request_is_shown(imladris, key_dir):
    asked: list[str] = []
    code = act.main([], {"IDENTITY_H0_SSH": SSH, "IDENTITY_H0_FINGERPRINT": FINGERPRINT, "IDENTITY_REQUEST": RID},
                    cwd=Path("/"), here=Path("/"),
                    ask=lambda q: asked.append(q) or ("app-target" if "name" in q else
                                                      PREFIX if "8 characters" in q else "y"), say=asked.append,
                    ask_secret=lambda q: asked.append(f"SECRET {q}") or PASS, tty=True, directory=key_dir,
                    home=HOME, homes=NOWHERE)
    assert code == 0
    order = [i for i, q in enumerate(asked) if q.startswith(("Type the", "Sign the", "SECRET"))]
    assert [" ".join(asked[i].split()[:3]) for i in order] == ["Type the target's", "Type the first", "Sign the approval",
                                                                "SECRET Passphrase of"]


# ── Each refusal: nothing signed, nothing deposited ───────────────────────────────────

@pytest.mark.parametrize("answers", [(), ("",), ("app-target",), ("app-target", PREFIX, "n"), (" ", "y"),
                                     ("app-target ", PREFIX, "y"), (" app-target", PREFIX, "y"),
                                     ("app-target", PREFIX)])
def test_without_a_name_typed_as_it_is_and_a_yes_nothing_is_signed(imladris, key_dir, answers):
    folder, calls = imladris
    assert _main(*answers, key=key_dir)[0] == 1
    assert not (folder / f"{RID}{op.SUFFIX}").exists()
    assert len(calls()) == 1


def test_a_code_session_is_refused_before_anything(imladris, key_dir, tmp_path):
    folder, calls = imladris
    code, said = _main("app-target", PREFIX, "y", key=key_dir, env={"EREGION_AGENT_SESSION": "1"})
    assert code == 1 and "never holds nor uses the operator's key" in said[0]
    lot = tmp_path / ".claude" / "worktrees" / "lot"
    lot.mkdir(parents=True)
    assert _main("app-target", PREFIX, "y", key=key_dir, where=lot)[0] == 1
    assert calls() == [] and not (folder / f"{RID}{op.SUFFIX}").exists()


def test_on_imladris_the_command_refuses(imladris, key_dir, tmp_path):
    _, calls = imladris
    (tmp_path / ok.IMLADRIS_MARK).touch()
    code, said = _main("app-target", PREFIX, "y", key=key_dir, home=tmp_path)
    assert code == 1 and "this host is Imladris" in said[0] and calls() == []
    homes = tmp_path / "home"
    (homes / "glorfindel").mkdir(parents=True)
    (homes / "glorfindel" / ok.IMLADRIS_MARK).touch()
    code, said = _main("app-target", PREFIX, "y", key=key_dir, homes=homes)
    assert code == 1 and "this host is Imladris" in said[0] and calls() == []


def test_without_a_terminal_nothing_is_read(imladris, key_dir):
    _, calls = imladris
    code, said = _main("app-target", PREFIX, "y", key=key_dir, tty=False)
    assert code == 1 and "No terminal" in said[0] and calls() == []


def test_without_the_operator_s_key_nothing_is_read_and_none_is_drawn(imladris, tmp_path):
    _, calls = imladris
    code, said = _main("app-target", PREFIX, "y", key=tmp_path / "none")
    assert code == 1 and "make operator-key" in said[-1] and calls() == []
    assert not (tmp_path / "none").exists()


@pytest.mark.parametrize("rid", ["", "r-20261030T075200Z-a1b2c3", RID.upper(), RID + "0", "../" + RID[3:]])
def test_a_request_id_that_is_none_reads_nothing(imladris, key_dir, rid):
    _, calls = imladris
    assert _main(key=key_dir, env={"IDENTITY_REQUEST": rid})[0] == 2 and calls() == []


def test_a_request_absent_a_link_or_a_fifo_on_imladris_is_never_signed(imladris, key_dir, tmp_path):
    folder, _ = imladris
    (folder / f"{RID}.json").unlink()
    code, said = _main("app-target", PREFIX, "y", key=key_dir)
    assert code == 1 and "no request" in said[-1]
    target = tmp_path / "elsewhere.json"
    target.write_bytes(REQUEST)
    (folder / f"{RID}.json").symlink_to(target)
    code, said = _main("app-target", PREFIX, "y", key=key_dir)
    assert code == 1 and "a link" in said[-1] and not (folder / f"{RID}{op.SUFFIX}").exists()
    (folder / f"{RID}.json").unlink()
    os.mkfifo(folder / f"{RID}.json")
    code, said = _main("app-target", PREFIX, "y", key=key_dir)           # never blocks: refused at once
    assert code == 1 and "not a regular file" in said[-1]


@pytest.mark.parametrize("linked", ["eregion", "runs", "console", "identity"])
def test_a_directory_on_the_way_that_is_a_link_is_never_followed(imladris, key_dir, tmp_path, linked):
    """Each directory of eregion/runs/console/identity opened without a link, for the read and the deposit."""
    folder, _ = imladris
    home = tmp_path / "imladris"
    parts = ["eregion", "runs", "console", "identity"]
    here = home.joinpath(*parts[:parts.index(linked) + 1])
    real = tmp_path / f"real-{linked}"
    here.rename(real)
    here.symlink_to(real)
    code, said = _main("app-target", PREFIX, "y", key=key_dir)
    assert code == 1 and "is a link or not a directory" in said[-1]
    with pytest.raises(RuntimeError, match="is a link or not a directory"):
        _deposit()
    assert not list(real.rglob(f"*{op.SUFFIX}")) and not list(real.rglob(f".{RID}.operator.*"))


@pytest.mark.parametrize("content", [
    b"not json", json.dumps({"id": "f" * 32}).encode(),
    f'{{"id": "{RID}", "verb": "entra_enable_principal", "verb": "entra_disable_principal"}}'.encode(),
    f'{{"id": "{RID}", "n": NaN}}'.encode(), f'{{"id": "{RID}", "n": 1e400}}'.encode(),
    _request(n=1).replace(b'"n": 1', b'"n": 1e-4000'), _request(n=1).replace(b'"n": 1', b'"n": 9007199254740993.0'),
    _request(n=2 ** 53),
])
def test_what_is_not_strictly_that_request_is_never_signed(imladris, key_dir, content):
    folder, _ = imladris
    (folder / f"{RID}.json").write_bytes(content)
    assert _main("app-target", PREFIX, "y", key=key_dir)[0] == 1
    assert not (folder / f"{RID}{op.SUFFIX}").exists()


def test_a_request_beyond_the_bound_is_never_signed_even_valid(imladris, key_dir):
    folder, _ = imladris
    (folder / f"{RID}.json").write_bytes(json.dumps({"id": RID, "pad": "x" * act.READ_MAX}).encode())
    code, said = _main("app-target", PREFIX, "y", key=key_dir)
    assert code == 1 and f"larger than {act.READ_MAX} bytes" in said[-1]
    assert not (folder / f"{RID}{op.SUFFIX}").exists()


# ── The pinned SSH alone ──────────────────────────────────────────────────────────────

@pytest.mark.parametrize("line,why", [
    ("ssh glorfindel@10.0.0.4", "-F none"),
    ("ssh -o StrictHostKeyChecking=yes -o UserKnownHostsFile={k} glorfindel@10.0.0.4", "-F none"),
])
def test_an_ssh_that_is_not_the_pinned_one_alone_reads_nothing(imladris, key_dir, known, line, why):
    _, calls = imladris
    code, said = _main("app-target", PREFIX, "y", key=key_dir, env={"IDENTITY_H0_SSH": line.format(k=known)})
    assert code == 1 and why in said[-1] and calls() == []


@pytest.mark.parametrize("change,why", [
    (lambda s, k: s.replace(" -F none", " -F /etc/ssh/ssh_config"), "-F none"),
    (lambda s, k: s.replace("-o StrictHostKeyChecking=yes", "-o StrictHostKeyChecking=no -o StrictHostKeyChecking=yes"),
     "stricthostkeychecking=yes"),
    (lambda s, k: s.replace("-o GlobalKnownHostsFile=/dev/null ", ""), "globalknownhostsfile"),
    (lambda s, k: s.replace("-o ControlPath=none", "-o ControlPath=/tmp/shared"), "controlpath"),
    (lambda s, k: s.replace("-o ControlMaster=no ", ""), "controlmaster"),
    (lambda s, k: s.replace("-o UpdateHostKeys=no ", ""), "updatehostkeys"),
    (lambda s, k: s.replace(str(k), "/dev/null"), "known_hosts"),
    (lambda s, k: s.replace(str(k), str(k) + ".absent"), "known_hosts"),
])
def test_the_ssh_s_effective_options_are_checked(known, change, why):
    assert why in act.ssh_refusal(change(ssh_line(known), known).split())
    assert act.ssh_refusal(ssh_line(known).split()) == ""


def test_an_empty_known_hosts_is_none(tmp_path):
    empty = tmp_path / "empty"
    empty.write_text("")
    assert "known_hosts" in act.ssh_refusal(ssh_line(empty).split())


# ── The deposit on Imladris ───────────────────────────────────────────────────────────

def test_the_deposit_never_writes_over_a_file_already_at_its_aside_name(imladris, tmp_path):
    folder, _ = imladris
    aside = folder / f".{RID}.operator.{NONCE}"
    elsewhere = tmp_path / "elsewhere"
    elsewhere.write_text("keep")
    aside.symlink_to(elsewhere)                                 # exclusive: never through it
    with pytest.raises(RuntimeError, match="could not be written"):
        _deposit()
    assert elsewhere.read_text() == "keep" and not (folder / f"{RID}{op.SUFFIX}").exists()


def test_the_deposit_never_lands_inside_a_directory_of_the_approval_s_name_and_leaves_nothing(imladris):
    folder, _ = imladris
    (folder / f"{RID}{op.SUFFIX}").mkdir()
    with pytest.raises(RuntimeError, match="could not be written"):
        _deposit()
    assert list((folder / f"{RID}{op.SUFFIX}").iterdir()) == []
    assert not (folder / f".{RID}.operator.{NONCE}").exists()               # the aside file removed


def test_the_deposit_replaces_a_link_at_the_approval_s_name_never_writes_through_it(imladris, tmp_path):
    folder, _ = imladris
    elsewhere = tmp_path / "elsewhere"
    elsewhere.write_text("keep")
    (folder / f"{RID}{op.SUFFIX}").symlink_to(elsewhere)
    _deposit(text='{"x":1}')
    assert elsewhere.read_text() == "keep"
    assert not (folder / f"{RID}{op.SUFFIX}").is_symlink() and (folder / f"{RID}{op.SUFFIX}").read_text() == '{"x":1}'


def test_the_remote_helper_refuses_what_is_not_an_id(tmp_path):
    for args in (["read", "../x", "10"], ["deposit", RID, "../x"], ["delete", RID, NONCE], []):
        res = subprocess.run([sys.executable, "-I", str(act.REMOTE), *args], capture_output=True, cwd=tmp_path,
                             timeout=30, stdin=subprocess.DEVNULL)
        assert res.returncode == 2


# ── make operator-key ─────────────────────────────────────────────────────────────────

def _key(tmp_path, *secrets, env=None, tty=True, homes=NOWHERE):
    said: list[str] = []
    queue = list(secrets)

    def ask_secret(prompt):
        said.append(prompt)
        if not queue:
            return ""
        return queue.pop(0)
    code = act.main(["key"], env or {}, cwd=Path("/"), here=Path("/"), say=said.append, ask_secret=ask_secret,
                    tty=tty, directory=tmp_path / "operator", home=tmp_path, homes=homes)
    return code, said


def test_the_key_is_drawn_once_its_passphrase_twice_and_its_pin_printed(tmp_path):
    code, said = _key(tmp_path, PASS, PASS)
    assert code == 0, said
    signer = ok.load(PASS, tmp_path / "operator", home=tmp_path, homes=NOWHERE)
    assert f"{op.KEY_ENV}={watch_key.public_text(signer.public)}" in "\n".join(said)
    assert any("Operator key created" in s for s in said) and PASS not in "\n".join(said)
    code, said = _key(tmp_path, PASS)                       # already there: its passphrase once, never redrawn
    assert code == 0 and any("already exists" in s for s in said)
    assert ok.load(PASS, tmp_path / "operator", home=tmp_path, homes=NOWHERE).public == signer.public


@pytest.mark.parametrize("secrets,why", [((PASS, PASS + "!"), "differ"), (("short", "short"), "at least"),
                                         ((), "at least"), ((None,), "could not hide"), ((PASS, None), "could not hide")])
def test_two_passphrases_that_differ_a_short_one_or_one_in_clear_draw_nothing(tmp_path, secrets, why):
    code, said = _key(tmp_path, *secrets)
    assert code == 1 and why in said[-1] and not (tmp_path / "operator" / ok.KEY_FILE).exists()


def test_the_key_of_a_wrong_passphrase_prints_no_pin(tmp_path):
    assert _key(tmp_path, PASS, PASS)[0] == 0
    code, said = _key(tmp_path, "not the passphrase at all")
    assert code == 1 and op.KEY_ENV not in "\n".join(said)


def test_the_key_is_never_drawn_on_imladris_in_a_code_session_nor_without_a_terminal(tmp_path):
    assert _key(tmp_path, PASS, PASS, env={"EREGION_AGENT_SESSION": "1"})[0] == 1
    assert _key(tmp_path, PASS, PASS, tty=False)[0] == 1
    (tmp_path / ok.IMLADRIS_MARK).touch()
    code, said = _key(tmp_path, PASS, PASS)
    assert code == 1 and "this host is Imladris" in said[-1] and not (tmp_path / "operator").exists()


# ── The Makefile ──────────────────────────────────────────────────────────────────────

def _make(tmp_path, *args, env_extra=None):
    bindir = tmp_path / "bin"
    bindir.mkdir(exist_ok=True)
    log = tmp_path / "calls.log"
    for name in ("ssh", "scp", "az", "terraform"):
        (bindir / name).write_text(f'#!/bin/sh\necho "{name} $*" >> "{log}"\n')
        (bindir / name).chmod(0o755)
    env = {k: v for k, v in os.environ.items() if k not in ("REQUEST", "DRY_RUN")}
    env.update(PATH=f"{bindir}{os.pathsep}{os.environ['PATH']}", HOME=str(tmp_path), **(env_extra or {}))
    res = subprocess.run(["make", "-s", "--no-print-directory", "-C", str(ROOT), *args, f"PYTHON={sys.executable}"],
                         capture_output=True, text=True, env=env, timeout=60)
    return res, (log.read_text().splitlines() if log.exists() else [])


@needs_make
@pytest.mark.parametrize("target", ["identity-act", "operator-key"])
def test_make_refuses_in_an_agent_session_before_anything_runs(tmp_path, target):
    res, calls = _make(tmp_path, target, f"REQUEST={RID}", env_extra={"EREGION_AGENT_SESSION": "1"})
    assert res.returncode != 0 and "never holds nor uses the operator's key" in res.stdout + res.stderr
    assert calls == [] and not (tmp_path / ".eregion" / "operator").exists()


@needs_make
@pytest.mark.parametrize("target", ["identity-act", "identity-act-go"])
def test_make_refuses_a_request_from_the_environment(tmp_path, target):
    res, calls = _make(tmp_path, target, env_extra={"REQUEST": RID})
    assert res.returncode != 0 and "REQUEST comes from the environment" in res.stderr, res.stdout + res.stderr
    assert not [c for c in calls if c.split()[0] in ("ssh", "scp", "az")], calls


def test_the_internal_target_checks_imladris_s_host_key_and_its_options_before_the_script():
    text = (ROOT / "Makefile").read_text(encoding="utf-8")
    recipe = text.split("\nidentity-act-go:\n", 1)[1].split("\n\n", 1)[0]
    assert [ln.strip() for ln in recipe.splitlines()] == [
        "@$(IR1CH_ORIGIN)", "@$(PYTHON) scripts/identity_act.py --guard-only",
        '@test -n "$(HOST_IP)" || { echo "✗ No Imladris (HOST_IP): make imladris-up. Nothing read." >&2; exit 1; }',
        "@$(HOST_KNOWN_CHECK)",
        '@bash infra/glorfindel-host/ssh_opts.sh check "$(HOST_IP)" "$(HOST_USER)" "$(HOST_SSH_OPTS)"',
        "@$(PYTHON) scripts/identity_act.py"]
    assert "identity-act-go: export IDENTITY_H0_SSH = $(IDENTITY_ACT_SSH)" in text
    assert "identity-act-go: export IDENTITY_H0_FINGERPRINT = $(HOST_SSH_FINGERPRINT)" in text
    # IR1cj (#1502): -F none, no global known_hosts, UpdateHostKeys=no come with HOST_SSH_OPTS — once each
    # (identity_act.ssh_form refuses an option twice; the expanded command, below).
    ssh = text.split("\nIDENTITY_ACT_SSH = ", 1)[1].split("\nidentity-act-go:", 1)[0]
    assert ssh == "ssh $(HOST_SSH_OPTS) -o ControlMaster=no -o ControlPath=none $(HOST_USER)@$(HOST_IP)"
    assert "identity-act-go: export IDENTITY_REQUEST = $(value REQUEST)" in text
    first = text.split("\nidentity-act:\n", 1)[1].split("\n\n", 1)[0]
    assert first.index("--guard-only") < first.index("$(ORO_SUBMAKE) identity-act-go") and "HOST_SSH" not in first


@needs_make
@pytest.mark.parametrize("key", ["", "~/.ssh/id_imladris"])
def test_the_ssh_the_makefile_hands_the_script_is_the_pinned_form(tmp_path, known, key):
    """IR1cj (#1502): IDENTITY_ACT_SSH expanded by make, HOST_SSH_OPTS printed by ssh_opts.sh — the command the
    script receives passes its own check: -F none first, each option once, the dedicated known_hosts. The probe
    rule: a second makefile read after the Makefile (make --eval is refused, MKI2)."""
    probe = tmp_path / "probe.mk"
    probe.write_text("ir1cj-show: ; @echo $(IDENTITY_ACT_SSH)\n")
    res = subprocess.run(["make", "-s", "--no-print-directory", "-C", str(ROOT), "-f", "Makefile", "-f", str(probe),
                          "ir1cj-show", "HOST_IP=10.0.0.4",
                          "HOST_USER=glorfindel", f"HOST_KNOWN_HOSTS={known}", f"HOST_SSH_KEY={key}"],
                         capture_output=True, text=True, timeout=60, env={**os.environ, "HOME": str(tmp_path)})
    assert res.returncode == 0, res.stderr
    words = res.stdout.split()
    assert words[:3] == ["ssh", "-F", "none"] and words.count("-F") == 1, words
    assert act.ssh_refusal(words) == "", words


def test_no_passphrase_reaches_the_script_but_its_terminal():
    """Never an argument, never the environment (Q9.9): the script has neither, the Makefile passes neither."""
    source = (ROOT / "scripts" / "identity_act.py").read_text(encoding="utf-8")
    assert "--passphrase" not in source and "PASSPHRASE" not in source.replace("PASSPHRASE_MIN", "")
    assert "getpass.getpass" in source
    assert "PASSPHRASE" not in (ROOT / "Makefile").read_text(encoding="utf-8")


# ── IR1cl (#1511) ─────────────────────────────────────────────────────────────────────
# Point 1: what is approved, framed; a look-alike warned whatever its bytes.

def test_what_is_approved_is_framed_verb_tenant_and_the_principal_s_object_id(imladris, key_dir):
    code, said = _main("app-target", PREFIX, "n", key=key_dir)
    text = "\n".join(said)
    assert code == 1 and "│ verb       entra_disable_principal" in text and "│ tenant     dir_tenant" in text
    assert f"│ principal  ********{TARGET[8:]}" in text          # IR1cm: its first 8 characters hidden
    assert text.index("What you approve") < text.index('"verb": "entra_disable_principal"')


@pytest.mark.parametrize("change", [dict(verb=None), dict(verb="isolate_vm"), dict(tenant=None), dict(tenant=7),
                                   dict(target="app-target"), dict(target={"id": TARGET}), dict(target=None)])
def test_a_request_that_names_no_verb_tenant_and_principal_is_never_signed(imladris, key_dir, change):
    folder, _ = imladris
    (folder / f"{RID}.json").write_bytes(_request(**change))
    code, said = _main("app-target", PREFIX, "y", key=key_dir)
    assert code == 1 and "does not name a verb of identity" in said[-1]
    assert not any(s.startswith("Type the") for s in said) and not (folder / f"{RID}{op.SUFFIX}").exists()


@pytest.mark.parametrize("tenant", ["dir_tеnant",                                  # a Cyrillic е
                                    "dir_tenant" + " " * 200 + "│ principal  " + TARGET,  # a false line on a narrow terminal
                                    "a" * 65])                                          # longer than identity reads
def test_a_tenant_the_executor_refuses_is_never_framed(imladris, key_dir, tenant):
    """IR1cl r1: the frame judges the tenant as identity does (eregion_core/identity_queue._TENANT), before any
    frame — a look-alike, blanks, a length it refuses are never shown as what is approved."""
    folder, _ = imladris
    (folder / f"{RID}.json").write_bytes(_request(tenant=tenant))
    code, said = _main("app-target", PREFIX, "y", key=key_dir)
    assert code == 1 and "does not name a verb of identity" in said[-1]
    assert not any("What you approve" in s for s in said) and not (folder / f"{RID}{op.SUFFIX}").exists()


def test_an_object_id_in_capitals_is_framed_as_the_executor_takes_it(imladris, key_dir):
    """IR1cl r1: identity takes an object id in capitals (identity_queue._GUID): the frame does too, or the
    gesture would be impossible. IR1cm r1: its tail never holds a run of its 8 first characters (« ABCD-EF01 »
    would be masked, as anything the operator could copy them from)."""
    folder, _ = imladris
    upper = "ABCDEF01-2345-6789-ABCD-0123456789EF"
    (folder / f"{RID}.json").write_bytes(_request(target=upper))
    code, said = _main("app-target", PREFIX, "n", key=key_dir)
    assert code == 1 and (f"  │ principal  ********{upper[8:]}   (its object id: it never changes — its first 8 "
                          "characters are on the Discord card)") in said


def test_a_look_alike_written_in_ascii_bytes_is_still_warned(imladris, key_dir):
    folder, _ = imladris
    data = _request(card="\u0430pp-target")                    # json.dumps: \u0430, every byte ASCII
    assert data.isascii()
    (folder / f"{RID}.json").write_bytes(data)
    code, said = _main("app-target", PREFIX, "n", key=key_dir)
    assert code == 1 and any("out of ASCII" in s and s.startswith("⚠") for s in said)
    assert act.out_of_ascii({"k": [{"\u0430": "a"}]}) and not act.out_of_ascii({"k": ["a", 1, None]})


# Point 2: the known_hosts given to ssh holds the pinned key alone; the ssh, the pinned form alone.

def test_the_known_hosts_given_to_ssh_holds_the_pinned_key_alone(imladris, known):
    known.write_text(f"10.0.0.4 ssh-ed25519 {OTHER_KEY}\n# a comment\n10.0.0.4 ssh-ed25519 {HOST_KEY}\n")
    steps = _steps()
    argv = steps._base()
    copy = Path(_known_of(argv).split("=", 1)[1])
    assert copy.read_text() == f"10.0.0.4 ssh-ed25519 {HOST_KEY}\n" and copy != known
    assert stat.S_IMODE(copy.stat().st_mode) == 0o600 and stat.S_IMODE(copy.parent.stat().st_mode) == 0o700
    assert argv == ["ssh", "-F", "none", "-o", "StrictHostKeyChecking=yes", "-o", f"UserKnownHostsFile={copy}",
                    "-o", "HostKeyAlgorithms=ssh-ed25519", "-o", "GlobalKnownHostsFile=/dev/null",
                    "-o", "UpdateHostKeys=no", "-o", "ControlMaster=no", "-o", "ControlPath=none",
                    "glorfindel@10.0.0.4"]
    steps.close()
    assert not copy.parent.exists()


@pytest.mark.parametrize("name", ["a b", "a%h", "a$HOME", "a\tb"])
def test_a_temporary_directory_ssh_would_read_otherwise_is_refused_before_ssh(imladris, key_dir, tmp_path,
                                                                               monkeypatch, name):
    """IR1cl r1: the copy's path goes whole into UserKnownHostsFile= — a blank there names a second file, a % or
    a $ is expanded by ssh: refused before any ssh, the directory removed."""
    folder, calls = imladris
    odd = tmp_path / name
    odd.mkdir()
    monkeypatch.setattr(act.tempfile, "tempdir", str(odd))
    with pytest.raises(RuntimeError, match="not a plain absolute path"):
        _steps()._base()
    code, said = _main("app-target", PREFIX, "y", key=key_dir)
    assert code == 1 and "set TMPDIR to a plain path" in said[-1]
    assert calls() == [] and list(odd.iterdir()) == [] and not (folder / f"{RID}{op.SUFFIX}").exists()


@pytest.mark.parametrize("content,fingerprint,why", [
    (f"10.0.0.4 ssh-ed25519 {OTHER_KEY}\n", FINGERPRINT, "no Ed25519 key of HOST_SSH_FINGERPRINT"),
    (f"10.0.0.4 ssh-rsa {HOST_KEY}\n", FINGERPRINT, "no Ed25519 key of HOST_SSH_FINGERPRINT"),
    (f"@revoked 10.0.0.4 ssh-ed25519 {HOST_KEY}\n", FINGERPRINT, "no Ed25519 key of HOST_SSH_FINGERPRINT"),
    (f"10.0.0.4 ssh-ed25519 {HOST_KEY}\n", "", "HOST_SSH_FINGERPRINT is required"),
    (f"10.0.0.4 ssh-ed25519 {HOST_KEY}\n", "SHA256:short", "HOST_SSH_FINGERPRINT is required"),
])
def test_without_the_pinned_key_in_the_dedicated_file_nothing_is_sent(imladris, key_dir, known, content,
                                                                      fingerprint, why):
    _, calls = imladris
    known.write_text(content)
    code, said = _main("app-target", PREFIX, "y", key=key_dir, env={"IDENTITY_H0_FINGERPRINT": fingerprint})
    assert code == 1 and why in said[-1] and calls() == []


def test_the_dedicated_file_changed_between_the_read_and_the_deposit_changes_nothing(imladris, known):
    folder, calls = imladris
    steps = _steps()
    try:
        assert steps.read(RID) == REQUEST
        known.write_text(f"10.0.0.4 ssh-ed25519 {OTHER_KEY}\n")            # a key changed under the gesture
        steps.deposit(RID, '{"x":1}', NONCE)
        copy = Path(_known_of(calls()[1]).split("=", 1)[1])
        assert _known_of(calls()[0]) == _known_of(calls()[1]) and HOST_KEY in copy.read_text()
    finally:
        steps.close()
    assert (folder / f"{RID}{op.SUFFIX}").read_text() == '{"x":1}'


@pytest.mark.parametrize("change", [
    lambda s: s.replace(" glorfindel@", " -J jump@10.0.0.9 glorfindel@"),
    lambda s: s.replace(" glorfindel@", " -o ProxyCommand=true glorfindel@"),
    lambda s: s.replace(" glorfindel@", " -o KnownHostsCommand=/bin/true glorfindel@"),
    lambda s: s.replace(" glorfindel@", " -o HostKeyAlgorithms=ssh-ed25519 glorfindel@"),
    lambda s: s.replace("HostKeyAlgorithms=ssh-ed25519", "HostKeyAlgorithms=ssh-rsa"),
    lambda s: s.replace(" glorfindel@", " -v glorfindel@"),
    lambda s: s.replace(" glorfindel@", " -i -oProxyCommand=true glorfindel@"),
    lambda s: s.replace("glorfindel@10.0.0.4", "glorfindel@imladris.example"),
    lambda s: s.replace("glorfindel@10.0.0.4", "-oProxyCommand=true@10.0.0.4"),
])
def test_the_ssh_holds_nothing_but_the_pinned_form(known, change):
    assert "not the pinned form" in act.ssh_refusal(shlex.split(change(ssh_line(known))))


def test_the_maintainer_s_key_is_kept_in_the_built_ssh(imladris, known):
    line = ssh_line(known).replace(" -o GlobalKnownHostsFile", " -i ~/.ssh/id_ed25519 -o IdentitiesOnly=yes "
                                                               "-o GlobalKnownHostsFile")
    steps = act.Steps({"IDENTITY_H0_SSH": line, "IDENTITY_H0_FINGERPRINT": FINGERPRINT})
    try:
        argv = steps._base()
        assert argv[argv.index("-i"):argv.index("-i") + 4] == ["-i", "~/.ssh/id_ed25519", "-o", "IdentitiesOnly=yes"]
    finally:
        steps.close()


@pytest.mark.skipif(shutil.which("ssh-keygen") is None, reason="ssh-keygen not installed")
def test_the_fingerprint_is_the_one_ssh_keygen_prints(known):
    got = subprocess.run(["ssh-keygen", "-l", "-E", "sha256", "-f", str(known)], capture_output=True, text=True,
                         timeout=30)
    assert got.returncode == 0 and got.stdout.split()[1] == FINGERPRINT


# Point 3: the directory is the one Compose resolves.

def test_the_directory_is_the_one_compose_resolves_its_root_moved(imladris, key_dir, tmp_path):
    home = tmp_path / "imladris"
    moved = home / "runs-test" / "console" / "identity"
    moved.mkdir(parents=True)
    (moved / f"{RID}.json").write_bytes(REQUEST)
    (tmp_path / "compose.json").write_text(json.dumps(_compose(moved, {"type": "volume", "source": "x",
                                                                       "target": "/data"})))
    code, said = _main("app-target", PREFIX, "y", key=key_dir)
    assert code == 0, said
    assert (moved / f"{RID}{op.SUFFIX}").exists() and not (home / act.REMOTE_DIR / f"{RID}{op.SUFFIX}").exists()
    docker = [json.loads(ln) for ln in (tmp_path / "docker.jsonl").read_text().splitlines()]
    assert docker and all(d == [str(home / "eregion"), *act_remote().COMPOSE[1:]] for d in docker)


@pytest.mark.parametrize("compose", [
    None, "not json", {"services": {}},
    lambda home, folder: _compose(folder, {"type": "bind", "source": str(folder), "target": "/app/runs/console/identity"}),
    lambda home, folder: _compose(home.parent / "elsewhere"),
    lambda home, folder: _compose(home),
    lambda home, folder: _compose(f"{home}/eregion/../eregion/runs/console/identity"),
    lambda home, folder: {"services": {"identity": {"volumes": [{"type": "volume", "source": "identity",
                                                                 "target": "/app/runs/console/identity"}]}}},
])
def test_a_directory_compose_does_not_resolve_below_the_home_reads_and_writes_nothing(imladris, key_dir, tmp_path,
                                                                                       compose):
    folder, _ = imladris
    home = tmp_path / "imladris"
    (home.parent / "elsewhere").mkdir()
    path = tmp_path / "compose.json"
    if compose is None:
        path.unlink()
    else:
        got = compose(home, folder) if callable(compose) else compose
        path.write_text(got if isinstance(got, str) else json.dumps(got))
    code, said = _main("app-target", PREFIX, "y", key=key_dir)
    assert code == 1 and "nothing read nor written" in said[-1], said
    with pytest.raises(RuntimeError, match="not deposited") as e:
        _deposit()
    assert not isinstance(e.value, act.Uncertain)
    assert not list(tmp_path.rglob(f"*{op.SUFFIX}")) and not list(tmp_path.rglob(f".{RID}.operator.*"))


def act_remote():
    return _load("identity_remote")


# Point 4: every approval the command signs is deposited, its widest name included.

def test_an_approval_of_the_widest_name_is_signed_deposited_and_verified(imladris, key_dir):
    folder, _ = imladris
    wide = "\U0001f600" * op.TYPED_MAX
    code, said = _main(wide, PREFIX, "y", key=key_dir)
    assert code == 0, said
    assert _identity_check(folder, key_dir).typed == wide
    assert act_remote().APPROVAL_MAX == op.MAX_BYTES


def test_an_approval_identity_would_refuse_for_its_size_is_never_signed(imladris, key_dir, monkeypatch):
    folder, calls = imladris
    monkeypatch.setattr(op, "MAX_BYTES", 200)
    code, said = _main("app-target", PREFIX, "y", key=key_dir)
    assert code == 1 and said[-1].endswith("nothing signed.") and "200 bytes" in said[-1]
    assert len(calls()) == 1 and not (folder / f"{RID}{op.SUFFIX}").exists()


# Point 6: an outcome unknown is said uncertain, never « nothing deposited ».

@pytest.mark.parametrize("rc,uncertain", [(9, True), (255, True), (1, True), (2, False), (6, False), (8, False),
                                          (10, False), (11, False)])
def test_a_deposit_whose_outcome_is_unknown_is_said_uncertain(imladris, monkeypatch, rc, uncertain):
    monkeypatch.setenv("FAKE_SSH_RC", str(rc))
    with pytest.raises(RuntimeError) as e:
        _deposit()
    assert isinstance(e.value, act.Uncertain) is uncertain


def test_ssh_that_does_not_answer_on_the_deposit_is_uncertain(imladris, monkeypatch):
    def late(*a, **k):
        raise subprocess.TimeoutExpired("ssh", 60)
    monkeypatch.setattr(act.subprocess, "run", late)
    with pytest.raises(act.Uncertain):
        _deposit()


def test_the_command_says_an_uncertain_deposit_with_the_approval_s_id(key_dir):
    class Fake:
        def read(self, rid):
            return REQUEST

        def deposit(self, rid, text, nonce):
            self.nonce = nonce
            raise act.Uncertain("Imladris did not answer over SSH in 60 s")
    fake, said = Fake(), []
    code = act.main([], {"IDENTITY_REQUEST": RID}, cwd=Path("/"), here=Path("/"), ask=lambda q: "app-target"
                    if "name" in q else PREFIX if "8 characters" in q else "y", say=said.append,
                    ask_secret=lambda q: PASS, steps=fake, tty=True, directory=key_dir, home=HOME, homes=NOWHERE)
    assert code == 1 and said[-1].startswith("⚠") and fake.nonce in said[-1] and "may lie" in said[-1]
    assert "nothing deposited" not in said[-1] and "make the gesture again" in said[-1]


class _Os(types.SimpleNamespace):
    """identity_remote's ``os``, one call changed: the module's own, never the process's."""

    def __getattr__(self, name):
        return getattr(os, name)


def _remote_deposit(monkeypatch, tmp_path, data=b'{"x":1}', **calls):
    remote = act_remote()
    folder = tmp_path / "imladris" / act.REMOTE_DIR
    folder.mkdir(parents=True, exist_ok=True)
    monkeypatch.chdir(tmp_path / "imladris")
    monkeypatch.setattr(remote, "parts", lambda: act.REMOTE_DIR.split("/"))
    monkeypatch.setattr(remote, "os", _Os(**calls))
    monkeypatch.setattr(sys, "stdin", types.SimpleNamespace(buffer=io.BytesIO(data)))
    with pytest.raises(SystemExit) as e:
        remote.deposit(RID, NONCE)
        raise SystemExit(0)
    return e.value.code, folder


def test_a_directory_not_synced_after_the_rename_is_uncertain_its_approval_in_place(monkeypatch, tmp_path):
    synced = []

    def fsync(fd):
        synced.append(fd)
        if len(synced) == 2:
            raise OSError("EIO")
        os.fsync(fd)
    code, folder = _remote_deposit(monkeypatch, tmp_path, fsync=fsync)
    assert code == 9 and (folder / f"{RID}{op.SUFFIX}").read_bytes() == b'{"x":1}'


def test_a_short_write_never_deposits_a_truncated_approval(monkeypatch, tmp_path):
    code, folder = _remote_deposit(monkeypatch, tmp_path, data=b'{"x": "' + b"y" * 3000 + b'"}',
                                   write=lambda fd, b: os.write(fd, bytes(b[:7])))
    assert code == 0 and (folder / f"{RID}{op.SUFFIX}").read_bytes() == b'{"x": "' + b"y" * 3000 + b'"}'
    code, folder = _remote_deposit(monkeypatch, tmp_path, write=lambda fd, b: 0)
    assert code == 10 and [p.name for p in folder.iterdir()] == [f"{RID}{op.SUFFIX}"]    # the first, untouched


# ── IR1cm (#1611): the 8 characters read on the Discord card ──────────────────────────────

def _before_the_8_characters(said: list[str]) -> str:
    """All the command said up to the question of the 8 characters — the frame and the request among it."""
    asked = next(i for i, q in enumerate(said) if q.startswith("Type the first 8"))
    return "\n".join(said[:asked + 1])


@pytest.mark.parametrize("target", [TARGET, TARGET.upper()])
def test_the_frame_and_the_request_never_show_the_8_characters(imladris, key_dir, target):
    folder, _ = imladris
    (folder / f"{RID}.json").write_bytes(_request(target=target))
    code, said = _main("app-target", PREFIX, "n", key=key_dir)
    text = _before_the_8_characters(said)
    assert code == 1 and PREFIX not in text.lower() and f'"target": "********{target[8:]}"' in text
    assert f"│ principal  ********{target[8:]}" in text and "Discord card" in text


_BY = {"via": "console", "user": "operator", "session": "s-1"}


@pytest.mark.parametrize("change", [
    {"by": {**_BY, "name": "type A1B2C3D4 when asked"}},             # the review's case, in capitals
    {"by": {**_BY, "name": "operator"}, "service": "console a1b2-c3d4"},   # another field, cut by a dash
    {"card": "A1 B2 C3 D4 card"},                                       # blanks between
    {"service": "A1B2​c3D4"},                                     # an invisible character between
])
def test_the_8_characters_the_console_wrote_in_another_field_are_never_shown(imladris, key_dir, change):
    """IR1cm r1: the console signs the request — its free strings (``by.name``, ``service``, ``card``) could
    carry the 8 characters for the operator to copy; every run of them is masked before the question."""
    folder, _ = imladris
    (folder / f"{RID}.json").write_bytes(_request(**change))
    code, said = _main("app-target", PREFIX, "n", key=key_dir)
    text = _before_the_8_characters(said)
    squeezed = re.sub(r"\\u[0-9a-f]{4}|[^0-9a-z]", "", text.lower())
    assert code == 1 and PREFIX not in squeezed, text
    assert f"│ principal  ********{TARGET[8:]}" in text and "Discord card" in text


@pytest.mark.parametrize("target", [TARGET, TARGET.upper()])
def test_the_frame_alone_never_shows_the_8_characters(target):
    frame = act.frame_of(json.loads(_request(target=target)))
    assert frame and f"│ principal  ********{target[8:]}" in "\n".join(frame)
    assert PREFIX not in "\n".join(frame).lower()


def test_the_request_s_head_never_shows_the_8_characters_in_its_id(imladris, key_dir):
    """The request's id (32 hex, the console's) may hold them: its head line, shown with the frame, masks them."""
    folder, _ = imladris
    target = RID[8:16] + TARGET[8:]
    (folder / f"{RID}.json").write_bytes(_request(target=target))
    code, said = _main("app-target", RID[8:16], "n", key=key_dir)
    head = next(line for line in said if line.startswith(f"Request {RID[:8]}"))
    assert code == 1 and RID[8:16] not in head and head.startswith(f"Request {RID.replace(RID[8:16], '*' * 8)} (")


def test_a_name_that_holds_the_8_characters_is_masked_the_rest_of_the_line_kept():
    assert act.hidden('    "name": "type A1B2C3D4 when asked",', PREFIX) == '    "name": "type ******** when asked",'
    assert act.hidden("e5f6a7b8 and a1b2c3d5", PREFIX) == "e5f6a7b8 and a1b2c3d5"     # not them: kept


@contextmanager
def _within(seconds: float):
    """The block stopped by an alarm after ``seconds`` (IR1cm r2): a masking that takes exponential time fails
    the test cleanly — ``re`` checks signals while it matches — never hangs it nor the mutants' run."""
    def late(signum, frame):
        pytest.fail(f"more than {seconds} s: the masking backtracks (IR1cm r2)")
    before = signal.signal(signal.SIGALRM, late)
    signal.setitimer(signal.ITIMER_REAL, seconds)
    try:
        yield
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, before)


def test_a_request_full_of_escapes_is_shown_in_well_under_a_second():
    """IR1cm r2: ``by.name`` is a free string the console signs — the 8 characters' first one, then backslashes
    and quotes (``\\\\`` and ``\\"`` in the JSON) and no second one: the masking reads each position one way,
    so a request of 4 KiB is shown at once, the question asked, nothing signed on « n »."""
    data = _request(by={**_BY, "name": PREFIX[0] + '\\"' * 880 + "q"})
    assert 3500 < len(data) <= op.MAX_BYTES                     # about 4 KiB, under the approval's bound
    said, answers = [], iter(["app-target", PREFIX, "n"])
    with _within(5):
        start = time.monotonic()
        assert act.confirm(RID, data, lambda prompt: (said.append(prompt), next(answers))[1], said.append) is None
        assert time.monotonic() - start < 1
    assert any(q.startswith("Type the first 8") for q in said) and said[-1] == "Nothing signed."


def test_a_long_run_of_escapes_is_masked_or_kept_in_linear_time():
    """IR1cm r2: ``hidden`` straight — a long run of escapes between two of the 8 characters still masks them
    (the run is no letter nor digit), and one that ends on another character keeps the line as it is."""
    kept = "a" + "\\\\" * 3000 + "q"
    run = "a" + '\\"\\n\\u200b-' * 500 + "1b2c3d4"
    with _within(5):
        start = time.monotonic()
        assert act.hidden(kept, PREFIX) == kept
        assert act.hidden(run, PREFIX) == "*" * len(run)
        assert act.hidden("x" + run + "x", PREFIX) == "x" + "*" * len(run) + "x"
        assert time.monotonic() - start < 1


def test_the_8_characters_typed_are_signed_and_identity_takes_them(imladris, key_dir):
    folder, _ = imladris
    assert _main("app-target", PREFIX, "y", key=key_dir)[0] == 0
    doc = json.loads((folder / f"{RID}{op.SUFFIX}").read_bytes())
    assert doc["target_prefix"] == PREFIX and _identity_check(folder, key_dir).target_prefix == PREFIX


def test_the_8_characters_in_capitals_are_taken_signed_in_lower_case(imladris, key_dir):
    folder, _ = imladris
    code, said = _main("app-target", PREFIX.upper(), "y", key=key_dir)
    assert code == 0, said
    assert json.loads((folder / f"{RID}{op.SUFFIX}").read_bytes())["target_prefix"] == PREFIX
    assert _identity_check(folder, key_dir).target_prefix == PREFIX


@pytest.mark.parametrize("typed", [PREFIX[:7], PREFIX + "1", "a1b2c3dz", " " + PREFIX[:7], PREFIX + " ", "",
                                   "a1b2-c3d", "\uff41" + PREFIX[1:]])
def test_8_characters_that_are_none_sign_nothing_and_ask_no_passphrase(imladris, key_dir, typed):
    folder, calls = imladris
    secrets_asked: list[str] = []
    said: list[str] = []
    queue = ["app-target", typed, "y"]
    code = act.main([], {"PATH": os.environ["PATH"], "IDENTITY_H0_SSH": SSH, "IDENTITY_H0_FINGERPRINT": FINGERPRINT,
                         "IDENTITY_REQUEST": RID}, cwd=Path("/"), here=Path("/"), ask=lambda q: queue.pop(0),
                    say=said.append, ask_secret=lambda q: secrets_asked.append(q) or PASS, tty=True,
                    directory=key_dir, home=HOME, homes=NOWHERE)
    assert code == 1 and "first 8 characters" in said[-1] and said[-1].endswith("nothing signed.")
    assert secrets_asked == [] and len(calls()) == 1 and not (folder / f"{RID}{op.SUFFIX}").exists()


def test_8_characters_of_another_principal_are_signed_and_identity_refuses_them_critical(imladris, key_dir):
    """The command cannot know the watch's proposal: it signs what the operator read; identity compares (IR1cf)."""
    folder, _ = imladris
    assert _main("app-target", "e5f6a7b8", "y", key=key_dir)[0] == 0
    with pytest.raises(op.Refused) as e:
        _identity_check(folder, key_dir)
    assert e.value.code == "target_mismatch" and e.value.critical
