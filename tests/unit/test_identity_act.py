"""`make operator-key`, `make identity-act REQUEST=<id>` (IR1ch, #1503; docs/design/reponse-identite.md, §9.13):
the operator's gesture for a heavy verb of identity, tested dry.

The command runs against a fake `ssh` first on PATH, which runs the remote command in a tmp directory standing
for Imladris's home: nothing connects, nothing reaches Azure nor Graph. The key is a fixed seed or drawn in tmp,
never a real one. The oracles are written here: never in a code session, never on Imladris, never without a
terminal nor a name typed; the request's very bytes signed, the approval beside it, identity's check passes on
what was deposited — and refuses it once the request changed."""
from __future__ import annotations

import importlib.util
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
from eregion_core import watch_key  # noqa: E402

RID = "0123456789abcdef0123456789abcdef"
REQUEST = (json.dumps({"v": 1, "kind": "identity_request", "id": RID, "verb": "entra_disable_principal",
                       "object_id": "11111111-1111-1111-1111-111111111111", "target_name": "app-target"})
           + "\r\n").encode()
SSH = "ssh -o StrictHostKeyChecking=yes -o UserKnownHostsFile=/dev/null glorfindel@10.0.0.4"
needs_make = pytest.mark.skipif(shutil.which("make") is None, reason="make not installed")


@pytest.fixture
def imladris(tmp_path, monkeypatch):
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

    def calls():
        return [json.loads(ln) for ln in log.read_text().splitlines()] if log.exists() else []
    return folder, calls


@pytest.fixture
def key_dir(tmp_path):
    d = tmp_path / "operator"
    op.draw(d, home=tmp_path)
    return d


def _main(*answers, args=(), env=None, tty=True, key=None, home=None, said=None, where=Path("/")):
    queue = list(answers)
    said = [] if said is None else said

    def ask(prompt):
        said.append(prompt)
        if not queue:
            raise EOFError
        return queue.pop(0)
    full = {"PATH": os.environ["PATH"], "IDENTITY_H0_SSH": SSH, "IDENTITY_REQUEST": RID, **(env or {})}
    code = act.main(list(args), full, cwd=where, here=where, ask=ask, say=said.append, tty=tty, directory=key,
                    home=home or Path("/nonexistent-home"))
    return code, said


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
    # identity's check takes what was deposited, with the key it pins
    pin = op.load(key_dir, home=Path("/nonexistent-home")).public
    seen = aq.SeenFile(folder.parent / "seen.json")
    got = op.verify(path.read_bytes(), request_id=RID, request_bytes=(folder / f"{RID}.json").read_bytes(), pin=pin,
                    now=datetime.now(timezone.utc), seen=seen)
    assert got.typed == "app-target"
    # every ssh went through the pinned options, never a prompt
    assert calls() and all("BatchMode=yes" in c and "StrictHostKeyChecking=yes" in c for c in calls())


def test_the_request_is_shown_field_by_field_its_escapes_written_as_codes(imladris, key_dir):
    folder, _ = imladris
    tricky = json.dumps({"id": RID, "note": "x\x1b[2Jy", "sig": "S" * 88}).encode()
    (folder / f"{RID}.json").write_bytes(tricky)
    code, said = _main("app-target", "n", key=key_dir)
    text = "\n".join(said)
    assert code == 1 and "  note: x\\u001b[2Jy" in text and "\x1b" not in text
    assert "sig:" not in text and op.digest(tricky) in text
    assert not (folder / f"{RID}{op.SUFFIX}").exists()


def test_a_request_changed_after_the_gesture_is_refused_by_identity(imladris, key_dir):
    folder, _ = imladris
    assert _main("app-target", "y", key=key_dir)[0] == 0
    (folder / f"{RID}.json").write_bytes(REQUEST.replace(b"app-target", b"app-other"))
    pin = op.load(key_dir, home=Path("/nonexistent-home")).public
    with pytest.raises(op.Refused) as e:
        op.verify((folder / f"{RID}{op.SUFFIX}").read_bytes(), request_id=RID,
                  request_bytes=(folder / f"{RID}.json").read_bytes(), pin=pin, now=datetime.now(timezone.utc),
                  seen=aq.SeenFile(folder.parent / "seen.json"))
    assert e.value.code == "other_request"


def test_dry_run_signs_nothing_it_deposits(imladris, key_dir):
    folder, calls = imladris
    code, said = _main("app-target", "y", key=key_dir, env={"IDENTITY_DRY_RUN": "1"})
    assert code == 0 and any(s.startswith("DRY_RUN: nothing deposited") for s in said)
    assert not (folder / f"{RID}{op.SUFFIX}").exists()
    assert len(calls()) == 1 and "head -c" in calls()[0][-1]                  # the read alone


# ── Each refusal: nothing signed, nothing deposited ───────────────────────────────────

@pytest.mark.parametrize("answers", [(), ("",), ("app-target",), ("app-target", "n"), (" ", "y")])
def test_without_a_name_typed_and_a_yes_nothing_is_signed(imladris, key_dir, answers):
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
    (tmp_path / op.IMLADRIS_MARK).touch()
    code, said = _main("app-target", "y", key=key_dir, home=tmp_path)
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


def test_a_request_absent_or_a_link_on_imladris_is_never_signed(imladris, key_dir, tmp_path):
    folder, _ = imladris
    (folder / f"{RID}.json").unlink()
    code, said = _main("app-target", "y", key=key_dir)
    assert code == 1 and "no request" in said[-1]
    target = tmp_path / "elsewhere.json"
    target.write_bytes(REQUEST)
    (folder / f"{RID}.json").symlink_to(target)
    code, said = _main("app-target", "y", key=key_dir)
    assert code == 1 and "a link" in said[-1] and not (folder / f"{RID}{op.SUFFIX}").exists()


@pytest.mark.parametrize("content", [b"not json", json.dumps({"id": "f" * 32}).encode(), b"x" * (act.READ_MAX + 1)])
def test_what_is_not_that_request_is_never_signed(imladris, key_dir, content):
    folder, _ = imladris
    (folder / f"{RID}.json").write_bytes(content)
    assert _main("app-target", "y", key=key_dir)[0] == 1
    assert not (folder / f"{RID}{op.SUFFIX}").exists()


def test_an_unpinned_host_key_reads_nothing(imladris, key_dir):
    _, calls = imladris
    code, said = _main("app-target", "y", key=key_dir, env={"IDENTITY_H0_SSH": "ssh glorfindel@10.0.0.4"})
    assert code == 1 and "HOST_SSH_FINGERPRINT" in said[-1] and calls() == []


def test_without_the_console_s_directory_on_imladris_nothing_is_deposited(imladris, key_dir):
    folder, _ = imladris
    data = (folder / f"{RID}.json").read_bytes()

    class Gone(act.Steps):
        def read(self, rid):
            shutil.rmtree(folder)
            return data
    code, said = act.main([], {"IDENTITY_H0_SSH": SSH, "IDENTITY_REQUEST": RID}, cwd=Path("/"), here=Path("/"),
                          ask=lambda _q, a=iter(["app-target", "y"]): next(a), say=(said := []).append, tty=True,
                          directory=key_dir, home=Path("/nonexistent-home"),
                          steps=Gone({"IDENTITY_H0_SSH": SSH})), said
    assert code == 1 and "not a directory on Imladris" in said[-1]


# ── make operator-key ─────────────────────────────────────────────────────────────────

def test_the_key_is_drawn_once_and_its_pin_printed(tmp_path):
    said: list[str] = []
    d = tmp_path / "operator"
    assert act.main(["key"], {}, cwd=Path("/"), here=Path("/"), say=said.append, directory=d, home=tmp_path) == 0
    signer = op.load(d, home=tmp_path)
    assert f"{op.KEY_ENV}={watch_key.public_text(signer.public)}" in "\n".join(said)
    assert "Operator key created" in said[0]
    said.clear()
    assert act.main(["key"], {}, cwd=Path("/"), here=Path("/"), say=said.append, directory=d, home=tmp_path) == 0
    assert "already exists" in said[0] and op.load(d, home=tmp_path).public == signer.public


def test_the_key_is_never_drawn_on_imladris_nor_in_a_code_session(tmp_path):
    d = tmp_path / "operator"
    said: list[str] = []
    assert act.main(["key"], {"EREGION_AGENT_SESSION": "1"}, cwd=Path("/"), here=Path("/"), say=said.append,
                    directory=d, home=tmp_path) == 1
    (tmp_path / op.IMLADRIS_MARK).touch()
    assert act.main(["key"], {}, cwd=Path("/"), here=Path("/"), say=said.append, directory=d, home=tmp_path) == 1
    assert "this host is Imladris" in said[-1] and not d.exists()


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


def test_the_internal_target_checks_imladris_s_host_key_before_the_script():
    text = (ROOT / "Makefile").read_text(encoding="utf-8")
    recipe = text.split("\nidentity-act-go:\n", 1)[1].split("\n\n", 1)[0]
    assert [ln.strip() for ln in recipe.splitlines()] == [
        "@$(IR1CH_ORIGIN)", "@$(PYTHON) scripts/identity_act.py --guard-only",
        '@test -n "$(HOST_IP)" || { echo "✗ No Imladris (HOST_IP): make imladris-up. Nothing read." >&2; exit 1; }',
        "@$(HOST_KNOWN_CHECK)", "@$(PYTHON) scripts/identity_act.py"]
    assert "identity-act-go: export IDENTITY_H0_SSH = $(HOST_SSH)" in text
    assert "identity-act-go: export IDENTITY_REQUEST = $(value REQUEST)" in text
    first = text.split("\nidentity-act:\n", 1)[1].split("\n\n", 1)[0]
    assert first.index("--guard-only") < first.index("$(ORO_SUBMAKE) identity-act-go") and "HOST_SSH" not in first
