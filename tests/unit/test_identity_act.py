"""`make operator-key`, `make identity-act REQUEST=<id>` (IR1ch, #1503; docs/design/reponse-identite.md, §9.13):
the operator's gesture for a heavy verb of identity, tested dry.

The command runs against a fake `ssh` first on PATH, which runs the remote command with bash in a tmp directory
standing for Imladris's home — scripts/identity_remote.py included, by the local python3: nothing connects,
nothing reaches Azure nor Graph. The key is drawn in tmp, encrypted by a test passphrase, never a real one. The
oracles are written here: never in a code session, never on Imladris, never without a terminal, a name typed
nor the key's passphrase read without echo; the passphrase never said; the request shown so two requests never
read alike; its very bytes signed, the approval beside it, opened without a link at any level; identity's
check passes on what was deposited — and refuses it once the request changed."""
from __future__ import annotations

import getpass
import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys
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
REQUEST = (json.dumps({"v": 1, "kind": "identity_request", "id": RID, "verb": "entra_disable_principal",
                       "object_id": "11111111-1111-1111-1111-111111111111", "target_name": "app-target"})
           + "\r\n").encode()
PASS = "correct horse battery staple"
NOWHERE = Path("/nonexistent-homes")
HOME = Path("/nonexistent-home")
NONCE = "a" * 32
needs_make = pytest.mark.skipif(shutil.which("make") is None, reason="make not installed")


def ssh_line(known: Path, *, first: str = "") -> str:
    """The command's ssh as the Makefile composes it (IDENTITY_ACT_SSH), its known_hosts a real file."""
    return (f"ssh -F none {first}-o StrictHostKeyChecking=yes -o UserKnownHostsFile={known} "
            "-o HostKeyAlgorithms=ssh-ed25519 -o GlobalKnownHostsFile=/dev/null -o UpdateHostKeys=no "
            "-o ControlMaster=no -o ControlPath=none glorfindel@10.0.0.4")


@pytest.fixture
def known(tmp_path):
    k = tmp_path / "h0_known_hosts"
    k.write_text("10.0.0.4 ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIExampleExampleExampleExampleExampleExampl\n")
    return k


@pytest.fixture
def imladris(tmp_path, monkeypatch, known):
    """A fake `ssh` that logs its argv and runs the remote command with bash in ``imladris/`` (its home), stdin
    passed through; the console's directory of identity requests there, holding one request."""
    bindir, home = tmp_path / "bin", tmp_path / "imladris"
    folder = home / act.REMOTE_DIR
    folder.mkdir(parents=True)
    bindir.mkdir()
    (folder / f"{RID}.json").write_bytes(REQUEST)
    log = tmp_path / "ssh.jsonl"
    (bindir / "ssh").write_text(
        f"#!{sys.executable}\nimport json, os, sys\n"
        f"open({str(log)!r}, 'a').write(json.dumps(sys.argv[1:]) + '\\n')\n"
        f"os.chdir({str(home)!r})\nos.execvp('bash', ['bash', '-c', sys.argv[-1]])\n")
    (bindir / "ssh").chmod(0o755)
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
    full = {"PATH": os.environ["PATH"], "IDENTITY_H0_SSH": SSH, "IDENTITY_REQUEST": RID, **(env or {})}
    code = act.main(list(args), full, cwd=where, here=where, ask=ask, say=said.append,
                    ask_secret=lambda _p: secret, tty=tty, directory=key, home=home or HOME, homes=homes)
    return code, said


def _identity_check(folder, key_dir):
    pin = ok.load(PASS, key_dir, home=HOME, homes=NOWHERE).public
    return op.verify((folder / f"{RID}{op.SUFFIX}").read_bytes(), request_id=RID,
                     request_bytes=(folder / f"{RID}.json").read_bytes(), pin=pin, now=datetime.now(timezone.utc),
                     seen=aq.SeenFile(folder.parent / "seen.json"))


def _steps():
    return act.Steps({"IDENTITY_H0_SSH": SSH})


# ── The gesture, whole ────────────────────────────────────────────────────────────────

def test_the_request_s_very_bytes_are_signed_and_the_approval_lies_beside_it(imladris, key_dir):
    folder, calls = imladris
    code, said = _main("app-target", "y", key=key_dir)
    assert code == 0, said
    path = folder / f"{RID}{op.SUFFIX}"
    doc = json.loads(path.read_bytes())
    assert doc["request"] == {"id": RID, "digest": op.digest(REQUEST)}     # \r\n included: the bytes as read
    assert doc["typed"] == "app-target"
    assert oct(path.stat().st_mode & 0o777) == "0o600"
    assert sorted(p.name for p in folder.iterdir()) == [f"{RID}.json", f"{RID}{op.SUFFIX}"]
    assert _identity_check(folder, key_dir).typed == "app-target"
    assert calls() and all(c[:2] == ["-F", "none"] and "BatchMode=yes" in c for c in calls())
    assert "this workstation's clock" in said[-1]
    assert PASS not in "\n".join(said) and not any(PASS in " ".join(c) for c in calls())


def test_the_request_is_shown_as_json_two_requests_never_alike(imladris, key_dir):
    folder, _ = imladris
    long_value = "".join(f"{i:03d}" for i in range(200))           # 600 characters, whole
    tricky = json.dumps({"id": RID, "note": "x\x1b[2Jy", "esc": "\\u001b", "a_long_field_name_" * 4: long_value,
                         "target": {"name": "a"}, "target.name": "b", "s": "[]", "l": [], "e": {},
                         "name": "\u0430pp-target", "sig": "S" * 88}, ensure_ascii=False).encode()
    (folder / f"{RID}.json").write_bytes(tricky)
    code, said = _main("app-target", "n", key=key_dir)
    text = "\n".join(said)
    assert code == 1 and "\x1b" not in text and "\u0430" not in text
    assert '"note": "x\\u001b[2Jy"' in text and '"esc": "\\\\u001b"' in text        # the escape and its text apart
    assert f'"{"a_long_field_name_" * 4}": "{long_value}"' in text                 # a name and a value whole
    assert '"target.name": "b"' in text and '"name": "a"' in text                 # a dotted key, a nested field
    assert '"s": "[]"' in text and '"l": []' in text and '"e": {}' in text        # a string, an array, {}
    assert '"name": "\\u0430pp-target"' in text and any("out of ASCII" in s for s in said)   # a look-alike seen
    assert '"sig"' not in text and op.digest(tricky) in text
    assert not (folder / f"{RID}{op.SUFFIX}").exists()


def test_a_request_changed_after_the_gesture_is_refused_by_identity(imladris, key_dir):
    folder, _ = imladris
    assert _main("app-target", "y", key=key_dir)[0] == 0
    (folder / f"{RID}.json").write_bytes(REQUEST.replace(b"app-target", b"app-other"))
    with pytest.raises(op.Refused) as e:
        _identity_check(folder, key_dir)
    assert e.value.code == "other_request"


def test_dry_run_signs_nothing_it_deposits(imladris, key_dir):
    folder, calls = imladris
    code, said = _main("app-target", "y", key=key_dir, env={"IDENTITY_DRY_RUN": "1"})
    assert code == 0 and any(s.startswith("DRY_RUN: nothing deposited") for s in said)
    assert not (folder / f"{RID}{op.SUFFIX}").exists()
    assert len(calls()) == 1 and calls()[0][-1].endswith(f" read {RID} {act.READ_MAX}")   # the read alone


# ── The passphrase (Q9.9) ─────────────────────────────────────────────────────────────

@pytest.mark.parametrize("secret", ["correct horse battery stapler", ""])
def test_a_wrong_or_no_passphrase_signs_nothing_and_is_never_said(imladris, key_dir, secret):
    folder, calls = imladris
    code, said = _main("app-target", "y", key=key_dir, secret=secret)
    assert code == 1 and "The operator's key" in said[-1]
    assert not (folder / f"{RID}{op.SUFFIX}").exists() and len(calls()) == 1
    assert not secret or secret not in "\n".join(said)


def test_a_terminal_that_cannot_hide_the_passphrase_signs_nothing(imladris, key_dir):
    folder, calls = imladris
    code, said = _main("app-target", "y", key=key_dir, secret=None)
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
    code = act.main([], {"IDENTITY_H0_SSH": SSH, "IDENTITY_REQUEST": RID}, cwd=Path("/"), here=Path("/"),
                    ask=lambda q: asked.append(q) or ("app-target" if "name" in q else "y"), say=asked.append,
                    ask_secret=lambda q: asked.append(f"SECRET {q}") or PASS, tty=True, directory=key_dir,
                    home=HOME, homes=NOWHERE)
    assert code == 0
    order = [i for i, q in enumerate(asked) if q.startswith(("Type the", "Sign the", "SECRET"))]
    assert [asked[i].split()[0] for i in order] == ["Type", "Sign", "SECRET"]


# ── Each refusal: nothing signed, nothing deposited ───────────────────────────────────

@pytest.mark.parametrize("answers", [(), ("",), ("app-target",), ("app-target", "n"), (" ", "y"),
                                     ("app-target ", "y"), (" app-target", "y")])
def test_without_a_name_typed_as_it_is_and_a_yes_nothing_is_signed(imladris, key_dir, answers):
    folder, calls = imladris
    assert _main(*answers, key=key_dir)[0] == 1
    assert not (folder / f"{RID}{op.SUFFIX}").exists()
    assert len(calls()) == 1


def test_a_code_session_is_refused_before_anything(imladris, key_dir, tmp_path):
    folder, calls = imladris
    code, said = _main("app-target", "y", key=key_dir, env={"EREGION_AGENT_SESSION": "1"})
    assert code == 1 and "never holds nor uses the operator's key" in said[0]
    lot = tmp_path / ".claude" / "worktrees" / "lot"
    lot.mkdir(parents=True)
    assert _main("app-target", "y", key=key_dir, where=lot)[0] == 1
    assert calls() == [] and not (folder / f"{RID}{op.SUFFIX}").exists()


def test_on_imladris_the_command_refuses(imladris, key_dir, tmp_path):
    _, calls = imladris
    (tmp_path / ok.IMLADRIS_MARK).touch()
    code, said = _main("app-target", "y", key=key_dir, home=tmp_path)
    assert code == 1 and "this host is Imladris" in said[0] and calls() == []
    homes = tmp_path / "home"
    (homes / "glorfindel").mkdir(parents=True)
    (homes / "glorfindel" / ok.IMLADRIS_MARK).touch()
    code, said = _main("app-target", "y", key=key_dir, homes=homes)
    assert code == 1 and "this host is Imladris" in said[0] and calls() == []


def test_without_a_terminal_nothing_is_read(imladris, key_dir):
    _, calls = imladris
    code, said = _main("app-target", "y", key=key_dir, tty=False)
    assert code == 1 and "No terminal" in said[0] and calls() == []


def test_without_the_operator_s_key_nothing_is_read_and_none_is_drawn(imladris, tmp_path):
    _, calls = imladris
    code, said = _main("app-target", "y", key=tmp_path / "none")
    assert code == 1 and "make operator-key" in said[-1] and calls() == []
    assert not (tmp_path / "none").exists()


@pytest.mark.parametrize("rid", ["", "r-20261030T075200Z-a1b2c3", RID.upper(), RID + "0", "../" + RID[3:]])
def test_a_request_id_that_is_none_reads_nothing(imladris, key_dir, rid):
    _, calls = imladris
    assert _main(key=key_dir, env={"IDENTITY_REQUEST": rid})[0] == 2 and calls() == []


def test_a_request_absent_a_link_or_a_fifo_on_imladris_is_never_signed(imladris, key_dir, tmp_path):
    folder, _ = imladris
    (folder / f"{RID}.json").unlink()
    code, said = _main("app-target", "y", key=key_dir)
    assert code == 1 and "no request" in said[-1]
    target = tmp_path / "elsewhere.json"
    target.write_bytes(REQUEST)
    (folder / f"{RID}.json").symlink_to(target)
    code, said = _main("app-target", "y", key=key_dir)
    assert code == 1 and "a link" in said[-1] and not (folder / f"{RID}{op.SUFFIX}").exists()
    (folder / f"{RID}.json").unlink()
    os.mkfifo(folder / f"{RID}.json")
    code, said = _main("app-target", "y", key=key_dir)           # never blocks: refused at once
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
    code, said = _main("app-target", "y", key=key_dir)
    assert code == 1 and "is a link or not a directory" in said[-1]
    with pytest.raises(RuntimeError, match="is a link or not a directory"):
        _steps().deposit(RID, "{}", NONCE)
    assert not list(real.rglob(f"*{op.SUFFIX}")) and not list(real.rglob(f".{RID}.operator.*"))


@pytest.mark.parametrize("content", [
    b"not json", json.dumps({"id": "f" * 32}).encode(),
    f'{{"id": "{RID}", "verb": "entra_enable_principal", "verb": "entra_disable_principal"}}'.encode(),
    f'{{"id": "{RID}", "n": NaN}}'.encode(), f'{{"id": "{RID}", "n": 1e400}}'.encode(),
])
def test_what_is_not_strictly_that_request_is_never_signed(imladris, key_dir, content):
    folder, _ = imladris
    (folder / f"{RID}.json").write_bytes(content)
    assert _main("app-target", "y", key=key_dir)[0] == 1
    assert not (folder / f"{RID}{op.SUFFIX}").exists()


def test_a_request_beyond_the_bound_is_never_signed_even_valid(imladris, key_dir):
    folder, _ = imladris
    (folder / f"{RID}.json").write_bytes(json.dumps({"id": RID, "pad": "x" * act.READ_MAX}).encode())
    code, said = _main("app-target", "y", key=key_dir)
    assert code == 1 and f"larger than {act.READ_MAX} bytes" in said[-1]
    assert not (folder / f"{RID}{op.SUFFIX}").exists()


# ── The pinned SSH alone ──────────────────────────────────────────────────────────────

@pytest.mark.parametrize("line,why", [
    ("ssh glorfindel@10.0.0.4", "-F none"),
    ("ssh -o StrictHostKeyChecking=yes -o UserKnownHostsFile={k} glorfindel@10.0.0.4", "-F none"),
])
def test_an_ssh_that_is_not_the_pinned_one_alone_reads_nothing(imladris, key_dir, known, line, why):
    _, calls = imladris
    code, said = _main("app-target", "y", key=key_dir, env={"IDENTITY_H0_SSH": line.format(k=known)})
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
        _steps().deposit(RID, "{}", NONCE)
    assert elsewhere.read_text() == "keep" and not (folder / f"{RID}{op.SUFFIX}").exists()


def test_the_deposit_never_lands_inside_a_directory_of_the_approval_s_name_and_leaves_nothing(imladris):
    folder, _ = imladris
    (folder / f"{RID}{op.SUFFIX}").mkdir()
    with pytest.raises(RuntimeError, match="could not be written"):
        _steps().deposit(RID, "{}", NONCE)
    assert list((folder / f"{RID}{op.SUFFIX}").iterdir()) == []
    assert not (folder / f".{RID}.operator.{NONCE}").exists()               # the aside file removed


def test_the_deposit_replaces_a_link_at_the_approval_s_name_never_writes_through_it(imladris, tmp_path):
    folder, _ = imladris
    elsewhere = tmp_path / "elsewhere"
    elsewhere.write_text("keep")
    (folder / f"{RID}{op.SUFFIX}").symlink_to(elsewhere)
    _steps().deposit(RID, '{"x":1}', NONCE)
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
    ssh = text.split("\nIDENTITY_ACT_SSH = ", 1)[1].split("\nidentity-act-go:", 1)[0].replace("\\\n\t", "")
    for option in ("ssh -F none $(HOST_SSH_OPTS)", "GlobalKnownHostsFile=/dev/null", "UpdateHostKeys=no",
                   "ControlMaster=no", "ControlPath=none", "$(HOST_USER)@$(HOST_IP)"):
        assert option in ssh, option
    assert "identity-act-go: export IDENTITY_REQUEST = $(value REQUEST)" in text
    first = text.split("\nidentity-act:\n", 1)[1].split("\n\n", 1)[0]
    assert first.index("--guard-only") < first.index("$(ORO_SUBMAKE) identity-act-go") and "HOST_SSH" not in first


def test_no_passphrase_reaches_the_script_but_its_terminal():
    """Never an argument, never the environment (Q9.9): the script has neither, the Makefile passes neither."""
    source = (ROOT / "scripts" / "identity_act.py").read_text(encoding="utf-8")
    assert "--passphrase" not in source and "PASSPHRASE" not in source.replace("PASSPHRASE_MIN", "")
    assert "getpass.getpass" in source
    assert "PASSPHRASE" not in (ROOT / "Makefile").read_text(encoding="utf-8")
