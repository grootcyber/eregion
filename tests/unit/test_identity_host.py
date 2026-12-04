"""IR1ck (#1507; the review of IR1ci) — what Imladris's side of the identity executor and the workstation's
hold, beyond IR1ci's place (tests/unit/test_identity_place.py, whose fakes these tests share):

- the two key directories apart: a key file with another name (a hard link) refused by `certs`, `start` and
  `watch`; a runs directory of identity showing the watch's reader directory refused; the watch recreated by
  `make imladris-identity-watch` only when none of its mounts shows identity's key directory, its reader's
  own read-only;
- `start`: a `docker compose ps` that fails is no sight of identity stopped; the container probed is the one
  Docker created, read by its id (created, on eregion-notoken alone, never restarted by Docker, its three
  mounts); a ✓ only once it is seen running after its entry guard;
- `certs`: the second key's placing failing puts the first place back as it was; the destinations checked
  and made ready before anything reaches Imladris; the answer read as bytes, exactly;
- `host_env.py --check` as strict as identity's contract, or stricter.

The make targets really run, against IR1ci's fake ssh and docker and the real openssl. No VM, no network,
no Azure, no Graph, no model.
"""
from __future__ import annotations

import importlib.util
import json
import os
import shutil
import stat
from pathlib import Path

import pytest

from .test_identity_place import CID, HOST, READY, SUB, _check, _world, needs_host_tools

_spec = importlib.util.spec_from_file_location("identity_certs_ir1ck", HOST / "identity_certs.py")
identity_certs = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(identity_certs)

REAL_MV = shutil.which("mv")


def _mv_fails(w, *patterns: str) -> None:
    """A `mv` on Imladris's PATH that fails when its arguments match one of ``patterns`` (shell globs)."""
    cases = "".join(f"  {p}) exit 1;;\n" for p in patterns)
    mv = w.home.parent / "bin" / "mv"
    mv.write_text(f'#!/bin/sh\ncase "$*" in\n{cases}esac\nexec {REAL_MV} "$@"\n')
    mv.chmod(0o755)


def _keys(w) -> tuple[Path, Path]:
    return w.h0 / ".eregion" / "identity" / "identity.pem", w.h0 / ".eregion" / "dir-reader" / "reader.pem"


def _ssh_calls(w) -> list[str]:
    return [c for c in w.calls() if c.startswith("ssh ")]


# ── The two key directories apart (point 1) ────────────────────────────────────────────────────────


@needs_host_tools
@pytest.mark.parametrize("target", ["imladris-identity-certs", "imladris-identity-start", "imladris-identity-watch"])
def test_a_key_with_another_name_is_refused_everywhere(tmp_path, target):
    """M9632: identity's key hard-linked as the reader's — the watch would mount identity's key. No link at
    any level, but one file with two names: refused before anything changes, is drawn or started."""
    w = _world(tmp_path)
    w.certs()
    ident, reader = _keys(w)
    reader.unlink()
    os.link(ident, reader)
    code, out = w.run(target)
    assert code != 0 and "has another name (a hard link)" in out, out
    assert w.docker() == [] or not [c for c in w.docker() if " up " in c or c.startswith("docker run")]
    assert w.secrets() == []


@needs_host_tools
def test_a_readers_directory_that_is_a_link_to_identitys_is_refused_by_watch(tmp_path):
    """~/.eregion/dir-reader a link to ~/.eregion/identity, identity's key already there: the watch is not
    recreated."""
    w = _world(tmp_path)
    w.certs()
    reader_dir = _keys(w)[1].parent
    shutil.rmtree(reader_dir)
    reader_dir.symlink_to(w.h0 / ".eregion" / "identity")
    code, out = w.run("imladris-identity-watch")
    assert code != 0 and "symbolic link" in out, out
    assert w.docker() == []


@needs_host_tools
def test_the_watch_is_recreated_after_its_mounts_are_read(tmp_path):
    w = _world(tmp_path)
    w.certs()
    code, out = w.run("imladris-identity-watch")
    assert code == 0 and "✓ the watch recreated" in out, out
    assert w.docker() == [
        "docker compose config --format json watch",
        "docker compose up -d --no-deps watch",
        "docker compose exec -T watch sh -c test -n \"$EREGION_DIR_READER_CLIENT_ID\" && "
        "test -n \"$EREGION_DIR_TENANT_NEVER_TARGET\"",
    ]
    assert _ssh_calls(w)[-1].rstrip().endswith("bash -s -- watch")


@needs_host_tools
def test_the_watch_without_its_readers_variables_is_said(tmp_path):
    w = _world(tmp_path)
    w.certs()
    code, out = w.run("imladris-identity-watch", FAKE_WATCH_ENV="1")
    assert code != 0 and "without its reader's client id" in out, out


def _watch_config(w, change) -> None:
    cfg = json.loads((w.fake / "config.json").read_text())
    change(cfg["services"]["watch"]["volumes"])
    (w.fake / "config.json").write_text(json.dumps(cfg))


@needs_host_tools
@pytest.mark.parametrize("how", ["link", "above", "reader-source"])
def test_a_watch_mount_showing_identitys_key_is_never_recreated(tmp_path, how):
    """M9633, M9634: one of the watch's sources a link to ~/.eregion/identity, a source above it, or its
    reader's mount from identity's directory (an override): the watch is not recreated."""
    w = _world(tmp_path)
    w.certs()
    analysis = w.h0 / ".eregion" / "analysis"
    if how == "link":
        analysis.symlink_to(w.h0 / ".eregion" / "identity")
        said = "/root/.eregion/analysis would show identity's key directory"
    elif how == "above":
        _watch_config(w, lambda v: v.append({"type": "bind", "source": str(w.h0 / ".eregion"), "target": "/e"}))
        said = "/e would show identity's key directory"
    else:
        def swap(vols):
            for v in vols:
                if v["target"] == "/root/.eregion/dir-reader":
                    v["source"] = str(w.h0 / ".eregion" / "identity")
        _watch_config(w, swap)
        said = "its reader's directory is not ~/.eregion/dir-reader, read-only"
    code, out = w.run("imladris-identity-watch")
    assert code != 0 and said in out, out
    assert not [c for c in w.docker() if " up " in c]


@needs_host_tools
@pytest.mark.parametrize("kind", ["volume", "npipe", None])
def test_a_watch_mount_neither_bind_nor_tmpfs_is_never_recreated(tmp_path, kind):
    """M9683: a named volume (an override; its driver's `device` could be ~/.eregion/identity, never read
    here) — refused, whatever its source; a tmpfs passes."""
    w = _world(tmp_path)
    w.certs()
    mount = {"source": "keys", "target": "/k"} | ({"type": kind} if kind else {})
    _watch_config(w, lambda v: v.extend([mount, {"type": "tmpfs", "target": "/scratch"}]))
    code, out = w.run("imladris-identity-watch")
    assert code != 0 and "/k is a" in out and "neither bind nor tmpfs" in out, out
    assert not [c for c in w.docker() if " up " in c]
    _watch_config(w, lambda v: v.remove(mount))
    code, out = w.run("imladris-identity-watch")
    assert code == 0 and "✓ the watch recreated" in out, out


@needs_host_tools
def test_a_runs_directory_showing_the_readers_keys_is_refused(tmp_path):
    """EREGION_RUNS elsewhere, its identity a link to ~/.eregion/dir-reader: identity would mount the reader's
    key read-write. Refused before anything is made or started."""
    w = _world(tmp_path, runs=str(tmp_path / "h0" / "other-runs"))
    w.certs()
    (w.h0 / "other-runs").mkdir()
    (w.h0 / "other-runs" / "identity").symlink_to(w.h0 / ".eregion" / "dir-reader")
    code, out = w.run("imladris-identity-start")
    assert code != 0 and "would show the watch's reader directory" in out, out
    assert not [c for c in w.docker() if c.startswith("docker run") or " up " in c]


# ── start: seen stopped, the container read by its id, seen running (point 2) ─────────────────────


@needs_host_tools
def test_a_listing_that_fails_is_no_sight_of_identity_stopped(tmp_path):
    """M9629: `docker compose ps` failing prints nothing — empty is not « stopped »."""
    w = _world(tmp_path)
    w.certs()
    code, out = w.run("imladris-identity-start", FAKE_INITIAL="running", FAKE_STOP_NOOP="1", FAKE_PS_FAIL="1")
    assert code != 0 and "docker compose ps failed after the stop" in out, out
    assert len(w.docker()) == 2


def _inspect(w, change) -> None:
    seen = json.loads((w.fake / "inspect.json").read_text())
    change(seen[0])
    (w.fake / "inspect.json").write_text(json.dumps(seen))


@needs_host_tools
@pytest.mark.parametrize("change, said", [
    (lambda c: c["HostConfig"].__setitem__("NetworkMode", "bridge"), "its network is not eregion-notoken alone"),
    (lambda c: c["NetworkSettings"]["Networks"].__setitem__("bridge", {}), "its network is not eregion-notoken alone"),
    (lambda c: c["HostConfig"].__setitem__("RestartPolicy", {"Name": "always"}), "restart it by itself"),
    (lambda c: c["Mounts"].append({"Source": "/", "Destination": "/h", "RW": True}), "its mounts are not its three"),
    (lambda c: c["Mounts"][2].__setitem__("RW", False), "its mounts are not its three"),
    (lambda c: c.__setitem__("Id", "f" * 64), "not the container listed"),
], ids=["network-mode", "second-network", "restart", "extra-mount", "mount-mode", "another-id"])
def test_a_container_other_than_the_one_checked_is_removed_unprobed(tmp_path, change, said):
    """M9630: an override that names another network (or a mount, a restart): the container Docker made is
    read by its id before the probe — refused, removed, never started; the probe never runs elsewhere."""
    w = _world(tmp_path)
    w.certs()
    _inspect(w, change)
    code, out = w.run("imladris-identity-start")
    assert code != 0 and said in out and "nothing started" in out, out
    assert w.docker()[-1] == "docker compose --profile identity rm -f -s identity"
    assert not [c for c in w.docker() if "token_point probe" in c or c.startswith("docker start")]
    assert w.state() == "absent"


@needs_host_tools
def test_a_container_that_dies_after_its_start_gets_no_tick(tmp_path):
    """M9631, M9682: its entry guard refuses (or it fails) — no ✓; its last lines shown before the container
    is removed (they go with it), nothing else of it copied."""
    w = _world(tmp_path)
    w.certs()
    code, out = w.run("imladris-identity-start", FAKE_DIES="1")
    assert code != 0 and "identity started, then stopped" in out and "its last lines above" in out, out
    assert "fake identity: its entry guard refused" in out, out
    assert "✓ identity" not in out
    assert w.docker()[-3:] == [f"docker inspect -f {{{{.State.Status}}}} {CID}",
                               f"docker logs --tail 50 {CID}",
                               "docker compose --profile identity rm -f -s identity"]
    assert w.state() == "absent"


@needs_host_tools
@pytest.mark.parametrize("before", ["started-twice", "after-a-restart"])
def test_start_again_judges_a_new_container(tmp_path, before):
    """M9681: Compose keeps an unchanged container as it is — exited after the gesture's own stop, or after a
    restart of Imladris (restart: "no"). The old one removed first, the one judged is always new and created:
    the documented gesture, « make imladris-identity-start again », passes the first time."""
    w = _world(tmp_path)
    w.certs()
    if before == "started-twice":
        code, out = w.run("imladris-identity-start")
        assert code == 0 and "✓ identity runs" in out, out
    else:
        (w.fake / "state").write_text("exited\n")
    code, out = w.run("imladris-identity-start")
    assert code == 0 and "✓ identity runs" in out, out
    last = w.docker()[-8:]
    assert last[:2] == ["docker compose --profile identity rm -f -s identity",
                        "docker compose --profile identity up --no-start --no-deps identity"], last
    assert w.state() == "running"


@needs_host_tools
def test_an_old_container_that_cannot_be_removed_is_never_judged(tmp_path):
    w = _world(tmp_path)
    w.certs()
    (w.fake / "state").write_text("exited\n")
    code, out = w.run("imladris-identity-start", FAKE_RM_FAIL="1")
    assert code != 0 and "identity's old container could not be removed" in out, out
    assert not [c for c in w.docker() if " up " in c or "token_point probe" in c or c.startswith("docker start")]


@needs_host_tools
def test_a_container_compose_did_not_create_is_never_probed(tmp_path):
    w = _world(tmp_path)
    w.certs()
    code, out = w.run("imladris-identity-start", FAKE_UP_FAIL="1")
    assert code != 0 and "Compose could not create identity's container" in out, out
    assert not [c for c in w.docker() if "token_point probe" in c]


# ── certs: the place put back, the destinations first, the bytes exactly (point 3, point 5) ──────────


@needs_host_tools
def test_a_first_draw_whose_second_key_cannot_be_placed_leaves_no_key(tmp_path):
    """M9635: nothing drawn before; the reader's key not placed — identity's place put back as it was: no
    file."""
    w = _world(tmp_path)
    _mv_fails(w, "*/dir-reader/reader.pem")
    code, out = w.run("imladris-identity-certs")
    assert code != 0 and "identity's place is put back as it was" in out, out
    ident, reader = _keys(w)
    assert not ident.exists() and not reader.exists()
    assert [p.name for p in ident.parent.iterdir()] == [] and w.secrets() == []


@needs_host_tools
def test_a_rotation_whose_second_key_cannot_be_placed_keeps_both_old_keys(tmp_path):
    w = _world(tmp_path)
    w.certs()
    ident, reader = _keys(w)
    before = ident.read_bytes(), reader.read_bytes()
    _mv_fails(w, "*/dir-reader/reader.pem")
    code, out = w.run("imladris-identity-certs", "ROTATE=1")
    assert code != 0 and "put back as it was" in out, out
    assert (ident.read_bytes(), reader.read_bytes()) == before
    assert [p.name for p in ident.parent.iterdir()] == ["identity.pem"]


@needs_host_tools
def test_a_place_that_cannot_be_put_back_is_said_incomplete(tmp_path):
    w = _world(tmp_path)
    w.certs()
    ident = _keys(w)[0]
    before = ident.read_bytes()
    _mv_fails(w, "*/dir-reader/reader.pem", "*/prev.pem*")
    code, out = w.run("imladris-identity-certs", "ROTATE=1")
    assert code != 0 and "could not be put back" in out and "prev.pem" in out, out
    [draft] = [p for p in ident.parent.iterdir() if p.name.startswith(".draw.")]
    assert (draft / "prev.pem").read_bytes() == before
    assert w.secrets() == []


@needs_host_tools
@pytest.mark.parametrize("where, said", [
    ("relative", "not an absolute path"),
    ("parent-link", "reached through a symbolic link"),
    ("dot-dot", "reached through a symbolic link or “..”"),
    ("fifo", "not a regular file"),
    ("same-by-hard-link", "the same file"),
], ids=["relative", "parent-link", "dot-dot", "fifo", "same-by-hard-link"])
def test_destinations_are_refused_before_anything_reaches_imladris(tmp_path, where, said):
    """M9636, M9637: a destination refused after the SSH would leave ROTATE=1's new keys on Imladris and their
    public parts nowhere. Refused first: no ssh, the keys of Imladris as they were."""
    w = _world(tmp_path)
    w.certs()
    before = [p.read_bytes() for p in _keys(w)]
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    out_dir = tmp_path / "out"
    out_dir.mkdir()
    reader_out = str(out_dir / "reader.crt")
    if where == "relative":
        ident_out = "identity.crt"
    elif where == "parent-link":
        (tmp_path / "link").symlink_to(elsewhere)
        ident_out = str(tmp_path / "link" / "identity.crt")
    elif where == "dot-dot":
        ident_out = str(out_dir / ".." / "out" / "identity.crt")
    elif where == "fifo":
        os.mkfifo(out_dir / "identity.crt")
        ident_out = str(out_dir / "identity.crt")
    else:                       # one file, two names (a hard link)
        (out_dir / "same.crt").write_text("")
        os.link(out_dir / "same.crt", out_dir / "other.crt")
        ident_out, reader_out = str(out_dir / "same.crt"), str(out_dir / "other.crt")
    sent = len(_ssh_calls(w))
    code, out = w.run("imladris-identity-certs", "ROTATE=1", f"IDENTITY_CERT_OUT={ident_out}",
                      f"READER_CERT_OUT={reader_out}")
    assert code != 0 and said in out and "nothing is sent to Imladris" in out, out
    assert len(_ssh_calls(w)) == sent
    assert [p.read_bytes() for p in _keys(w)] == before
    assert list(elsewhere.iterdir()) == []


@needs_host_tools
@pytest.mark.skipif(os.geteuid() == 0, reason="root writes anywhere")
def test_a_destination_that_cannot_be_written_is_refused_before_the_ssh(tmp_path):
    w = _world(tmp_path)
    shut = tmp_path / "shut"
    shut.mkdir()
    shut.chmod(0o500)
    try:
        code, out = w.run("imladris-identity-certs", f"IDENTITY_CERT_OUT={shut / 'identity.crt'}")
    finally:
        shut.chmod(0o700)
    assert code != 0 and "cannot be written" in out, out
    assert _ssh_calls(w) == []


@needs_host_tools
def test_a_blank_line_after_the_answer_is_refused(tmp_path):
    """Read as bytes, exactly: a shell variable dropped trailing line breaks — a blank line after the two
    certificates passed. Now nothing beside them passes."""
    w = _world(tmp_path)
    w.certs()
    code, out = w.run("imladris-identity-certs", FAKE_SSH_TAIL_NL="1")
    assert code != 0 and "not exactly two certificates" in out, out
    assert w.secrets() == []


@needs_host_tools
def test_a_failing_ssh_writes_nothing(tmp_path):
    w = _world(tmp_path)
    (w.h0 / ".eregion").mkdir()
    (w.h0 / ".eregion" / "identity").symlink_to(tmp_path)
    code, out = w.run("imladris-identity-certs")
    assert code != 0 and "could not be drawn on Imladris" in out, out
    assert w.secrets() == []


# ── publish: never one new public part beside an old one ──────────────────────────────────────────────


def _failing_second_replace(monkeypatch, also_restore=False):
    real = os.replace
    calls = []

    def replace(src, dst):
        calls.append(dst)
        if len(calls) == 2 or (also_restore and len(calls) == 3):
            raise OSError("fake: no space")
        return real(src, dst)
    monkeypatch.setattr(identity_certs.os, "replace", replace)


@pytest.mark.parametrize("old", [b"old identity\n", None], ids=["old", "none"])
def test_publish_puts_the_first_destination_back_when_the_second_fails(tmp_path, monkeypatch, old):
    """M9638 (the workstation's side of point 3): the reader's public part not written — identity's put back
    as it was (its old content, or no file), and no draft left."""
    dests = {"identity": tmp_path / "identity.crt", "reader": tmp_path / "reader.crt"}
    if old is not None:
        dests["identity"].write_bytes(old)
    _failing_second_replace(monkeypatch)
    with pytest.raises(identity_certs.Refused) as e:
        identity_certs.publish(dests, {"identity": "new identity\n", "reader": "new reader\n"})
    assert not isinstance(e.value, identity_certs.Incomplete)
    assert (dests["identity"].read_bytes() if dests["identity"].exists() else None) == old
    assert not dests["reader"].exists()
    assert sorted(p.name for p in tmp_path.iterdir()) == (["identity.crt"] if old else [])


def test_publish_says_when_the_first_cannot_be_put_back(tmp_path, monkeypatch):
    dests = {"identity": tmp_path / "identity.crt", "reader": tmp_path / "reader.crt"}
    dests["identity"].write_bytes(b"old\n")
    _failing_second_replace(monkeypatch, also_restore=True)
    with pytest.raises(identity_certs.Incomplete, match="could not be put back"):
        identity_certs.publish(dests, {"identity": "new identity\n", "reader": "new reader\n"})


def test_publish_writes_both_mode_600(tmp_path):
    dests = {"identity": tmp_path / "a" / "identity.crt", "reader": tmp_path / "a" / "reader.crt"}
    identity_certs.prepare(dests)
    identity_certs.publish(dests, {"identity": "i\n", "reader": "r\n"})
    assert [d.read_text() for d in dests.values()] == ["i\n", "r\n"]
    assert {stat.S_IMODE(d.stat().st_mode) for d in dests.values()} == {0o600}
    assert stat.S_IMODE(dests["identity"].parent.stat().st_mode) == 0o700


# ── host_env.py --check: as strict as identity's contract, or stricter (point 4) ────────────────────


@pytest.mark.parametrize("env, said", [
    ({"EREGION_IDENTITY_RG": "."}, "EREGION_IDENTITY_RG is no resource group's name identity takes"),
    ({"EREGION_IDENTITY_RG": "rg/../other"}, "EREGION_IDENTITY_RG is no resource group's name identity takes"),
    ({"EREGION_IDENTITY_RG": "rg-${X}"}, "EREGION_IDENTITY_RG holds a “$”"),
    ({"EREGION_IDENTITY_TENANT_ID": "$TENANT"}, "EREGION_IDENTITY_TENANT_ID holds a “$”"),
    ({"EREGION_IDENTITY_RG": "   # the audit workspace's group"}, "EREGION_IDENTITY_RG holds only a comment"),
    ({"EREGION_DIR_READER_CLIENT_ID": "  # later"}, "EREGION_DIR_READER_CLIENT_ID holds only a comment"),
], ids=["group-dot", "group-path", "group-dollar", "tenant-dollar", "group-comment", "reader-comment"])
def test_check_refuses_what_identity_would_not_take_even_switched_off(tmp_path, env, said):
    """M9638 (the group): the switch turned on later — each value judged when it is written, never its value
    said. A comment alone is what Compose gives the container (« # … »): refused, the strict side."""
    code, message = _check(tmp_path, env)
    assert code == "refused" and said in message, message
    assert "audit workspace" not in message and "later" not in message


def test_check_refuses_the_real_subscription_as_the_test_tenants(tmp_path):
    """identity never receives AZURE_SUBSCRIPTION_ID: its contract cannot compare — --check does."""
    code, message = _check(tmp_path, READY | {"AZURE_SUBSCRIPTION_ID": SUB.upper()})
    assert code == "refused" and "names the subscription of AZURE_SUBSCRIPTION_ID" in message, message
    assert _check(tmp_path, READY | {"AZURE_SUBSCRIPTION_ID": "00000000-0000-0000-0000-00000000ff01"}) == (0, "")
