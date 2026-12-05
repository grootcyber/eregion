"""WL1 (#595): the bench's rules reach the client's layer of the hosted Glorfindel (Imladris), merged.

`make imladris-client-rules` reads Imladris's `~/.glorfindel/client_rules.yaml` by ssh, merges each
rule of `infra/glorfindel-host/client_rules.bench.yaml` into it by name
(`infra/glorfindel-host/host_client_rules.py`), reads the result back as the watch will, and puts it
in place on Imladris under the layer's lock, only if the layer did not change since it was read. Then the
watch restarts and `glorfindel rules` says what runs. A rule approved on Imladris is never lost.

The recipe really runs, against a fake `ssh` that runs its command in a directory standing for Imladris's
home, a fake `scp` that copies there, and a fake `docker` that records its calls; the real `flock`
holds the lock. No VM, no network, no Azure, no model.
"""
from __future__ import annotations

import logging
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "infra" / "glorfindel-host"))
import host_client_rules  # noqa: E402

from glorfindel.detection_rules import load_config, shipped_rules_path  # noqa: E402

BENCH = ROOT / "infra" / "glorfindel-host" / "client_rules.bench.yaml"
NAME = "sudo-privilege-escalation"
CANARY = "nsg-change-outside-glorfindel"      # CAN2: its appid from the environment of H0's watch
SIGNIN = "entra-sp-unusual-signin"             # CAN3: the same variable
AUDITD = "auditd-sensitive-root-command"       # WL2: bree's journalctl routine
ENTRA = "entra-credential-added-dir-tenant"    # TEN2: a NEW client rule (added, not an override)
WRITES = "entra-identity-write-dir-tenant"     # IR1d: a NEW client rule too
IP = "192.0.2.10"   # TEST-NET-1: no machine answers there
APPROVED = {"name": "log-clearing", "ttp": "T1070.002", "assets": ["auto"], "monitoring_backends": ["law-main"],
            "query": 'Syslog\n| where SyslogMessage has "rm -f /var/log"\n'}
needs_tools = pytest.mark.skipif(not (shutil.which("make") and shutil.which("flock")),
                                 reason="make or flock not installed")


@pytest.fixture(autouse=True)
def _operator_checkout(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "infra").symlink_to(ROOT / "infra", target_is_directory=True)


def _h0_layer(home: Path, data: dict | None, raw: str | None = None) -> Path:
    path = home / ".glorfindel" / "client_rules.yaml"
    path.parent.mkdir(parents=True, exist_ok=True)
    if raw is not None:
        path.write_text(raw)
    elif data is not None:
        path.write_text(yaml.safe_dump(data, sort_keys=False))
    return path


def _make(tmp_path, *args, touch_on_push: bool = False):
    home = tmp_path / "h0"
    (home / ".glorfindel").mkdir(parents=True, exist_ok=True)
    (home / "eregion").mkdir(exist_ok=True)
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir(exist_ok=True)
    log = tmp_path / "calls.log"
    log.write_text("")
    (bin_dir / "ssh").write_text(
        '#!/bin/sh\necho "ssh $*" >> "$FAKE_LOG"\n'
        'while [ $# -gt 0 ]; do case "$1" in *@*) shift; break;; esac; shift; done\n'
        'cd "$FAKE_H0" && exec sh -c "$*"\n')
    # The last two arguments: the local file, then user@host:path (relative to H0's home).
    (bin_dir / "scp").write_text(
        '#!/bin/sh\necho "scp $*" >> "$FAKE_LOG"\n'
        'for a; do src=$dst; dst=$a; done\n'
        'cp "$src" "$FAKE_H0/${dst#*:}"\n'
        # An approval on H0 between the read and the write (the console, the CLI).
        'case "$dst" in *.push) [ -n "$FAKE_TOUCH" ] && echo "# approuvée entre-temps" >> "$FAKE_H0/.glorfindel/client_rules.yaml";; esac\n'
        'exit 0\n')
    (bin_dir / "docker").write_text('#!/bin/sh\necho "docker $*" >> "$FAKE_LOG"\n')
    (bin_dir / "ssh-keyscan").write_text("#!/bin/sh\n")
    for f in ("ssh", "scp", "docker", "ssh-keyscan"):
        (bin_dir / f).chmod(0o755)
    env = {**os.environ, "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}", "HOME": str(tmp_path),
           "FAKE_LOG": str(log), "FAKE_H0": str(home), "FAKE_TOUCH": "1" if touch_on_push else ""}
    for k in ("HOST_SSH_FINGERPRINT", "HOST_KNOWN_HOSTS", "HOST_IP", "HOST_SSH_KEY", "CLIENT_RULES"):
        env.pop(k, None)
    # The host key aside (tests/unit/test_host_ssh.py: required since SEC-C): the layer is what is read here.
    res = subprocess.run(["make", "-s", "--no-print-directory", "-f", str(ROOT / "Makefile"),
                          "-o", "imladris-known",
                          "imladris-client-rules", f"HOST_IP={IP}", f"PYTHON={sys.executable}", *args],
                         env=env, capture_output=True, text=True, timeout=120)
    return res, log.read_text().splitlines(), home


def _rules(path: Path) -> dict:
    return {r["name"]: r for r in yaml.safe_load(path.read_text())["rules"]}


def _left_over(home: Path) -> list[str]:
    return sorted(p.name for p in (home / ".glorfindel").iterdir()
                  if p.name.startswith(".client_rules.yaml.") and not p.name.endswith(".lock"))


@needs_tools
def test_the_bench_rule_is_merged_beside_the_rules_approved_on_h0(tmp_path):
    layer = _h0_layer(tmp_path / "h0", {"rules": [APPROVED], "disable": ["data-exfiltration-blob"]})
    res, calls, home = _make(tmp_path)
    assert res.returncode == 0, res.stdout + res.stderr
    rules = _rules(layer)
    assert rules["log-clearing"] == APPROVED                      # the approval stays
    assert rules[NAME] == yaml.safe_load(BENCH.read_text())["rules"][0]
    assert yaml.safe_load(layer.read_text())["disable"] == ["data-exfiltration-blob"]
    assert oct(layer.stat().st_mode & 0o777) == "0o600" and _left_over(home) == []
    assert f"added: “{NAME}”" in res.stdout and "couche du client écrite" in res.stdout
    assert "replaced by the client rule" in res.stdout   # what the watch will say
    assert "docker compose restart watch" in calls
    assert any(c == "docker exec eregion-watch glorfindel rules" for c in calls)


@needs_tools
def test_an_h0_without_a_layer_gets_one_and_a_second_push_changes_nothing(tmp_path):
    res, _, home = _make(tmp_path)
    assert res.returncode == 0, res.stdout + res.stderr
    layer = home / ".glorfindel" / "client_rules.yaml"
    assert list(_rules(layer)) == [NAME, CANARY, SIGNIN, AUDITD, ENTRA, WRITES]
    first = layer.read_text()
    res, _, _ = _make(tmp_path)
    assert res.returncode == 0 and f"unchanged: “{NAME}”" in res.stdout
    assert layer.read_text() == first


@needs_tools
def test_a_layer_changed_during_the_push_is_never_replaced(tmp_path):
    layer = _h0_layer(tmp_path / "h0", {"rules": [APPROVED]})
    res, calls, home = _make(tmp_path, touch_on_push=True)
    assert res.returncode != 0
    assert "a changé pendant le push" in res.stdout + res.stderr
    assert list(_rules(layer)) == ["log-clearing"] and layer.read_text().endswith("# approuvée entre-temps\n")
    assert _left_over(home) == [] and not any(c.startswith("docker") for c in calls)


@needs_tools
def test_an_unreadable_layer_on_h0_is_refused_before_anything_is_sent(tmp_path):
    _h0_layer(tmp_path / "h0", None, raw="rules: [unclosed\n")
    res, calls, _ = _make(tmp_path)
    assert res.returncode != 0 and "unreadable client layer" in res.stderr
    assert not any(c.startswith(("scp", "docker")) for c in calls)


@needs_tools
def test_a_stale_copy_of_the_base_is_refused_before_anything_is_sent(tmp_path):
    data = yaml.safe_load(BENCH.read_text())
    data["rules"][0]["base_sha256"] = "0" * 64      # the fingerprint of no shipped rule
    stale = tmp_path / "stale.yaml"
    stale.write_text(yaml.safe_dump(data, sort_keys=False, allow_unicode=True))
    res, calls, home = _make(tmp_path, f"CLIENT_RULES={stale}")
    assert res.returncode != 0 and "stale copy" in res.stderr
    assert not any(c.startswith(("scp", "docker")) for c in calls)
    assert not (home / ".glorfindel" / "client_rules.yaml").exists()


@needs_tools
@pytest.mark.parametrize("h0", [{"disable": [NAME]}, {"rules": [{"name": NAME, "enabled": False}]}])
def test_a_disable_of_the_same_name_on_h0_does_not_stop_the_pushed_rule(tmp_path, h0):
    """WL1 (review): `disable: [<name>]` on Imladris drops the BASE rule of that name only; the pushed
    rule is a client rule, and it loads in its place (`merge_layers`). A rule of that name
    `enabled: false` is replaced by the push. Either way the target does not lie: what it says
    pushed is what the watch runs — nothing to refuse."""
    layer = _h0_layer(tmp_path / "h0", h0)
    res, _, _ = _make(tmp_path)
    assert res.returncode == 0, res.stdout + res.stderr
    cfg = load_config(shipped_rules_path(), client_layer=layer)
    [rule] = [r for r in cfg.rules if r.name == NAME]
    assert rule.layer == "client" and rule.query == yaml.safe_load(BENCH.read_text())["rules"][0]["query"]
    # The canary's copies need their GUID (none here: set aside); WL2's copy needs none. TEN2's
    # entra rule is ADDED under its own name (not an override of a shipped rule), so it is not in
    # overrides.
    assert sorted(cfg.overrides) == sorted([NAME, AUDITD]) and cfg.disabled_base == [] and cfg.drifted == []
    assert ENTRA in {r.name for r in cfg.rules}   # the added directory rule still loads


def test_the_target_waits_on_the_host_key_check():
    text = (ROOT / "Makefile").read_text()
    assert "\nimladris-client-rules: imladris-known\n" in text


def test_the_target_is_phony_and_in_make_help():
    text = (ROOT / "Makefile").read_text()
    phony = text[text.index("\n.PHONY:"):]
    phony = phony[:phony.index("\n\n")].replace("\\\n", " ").split()
    assert "imladris-client-rules" in phony
    if shutil.which("make"):
        res = subprocess.run(["make", "-s", "--no-print-directory", "-C", str(ROOT), "help"],
                             capture_output=True, text=True, timeout=60)
        assert "make imladris-client-rules" in res.stdout


# ── The merge itself ────────────────────────────────────────────────────────────────

def _write(path: Path, data) -> Path:
    path.write_text(yaml.safe_dump(data, sort_keys=False, allow_unicode=True))
    return path


def test_merge_replaces_by_name_and_keeps_every_other_entry(tmp_path):
    old = {**yaml.safe_load(BENCH.read_text())["rules"][0], "interval_s": 60}
    h0 = _write(tmp_path / "h0.yaml", {"rules": [APPROVED, old], "assets": [{"name": "a", "type": "azure_vm"}]})
    out = tmp_path / "out.yaml"
    said = host_client_rules.merge(BENCH, h0, out)
    assert f"replaced: “{NAME}”" in said
    data = yaml.safe_load(out.read_text())
    assert [r["name"] for r in data["rules"]] == ["log-clearing", NAME, CANARY, SIGNIN, AUDITD, ENTRA, WRITES]
    assert data["rules"][1]["interval_s"] == 30 and data["assets"] == [{"name": "a", "type": "azure_vm"}]
    assert not list(tmp_path.glob(".out.yaml.*"))


def test_the_directory_rule_is_additive_and_bound_to_the_dedicated_backend():
    # TEN2 round-2 B: the bench detection of the directory technique is ADDITIVE — a NEW client rule
    # bound to the dedicated backend, never a copy (no base_sha256). The shipped rule stays intact.
    rules = {r["name"]: r for r in yaml.safe_load(BENCH.read_text())["rules"]}
    r = rules[ENTRA]
    assert r["monitoring_backend"] == "dir_tenant"   # reads the dedicated tenant's workspace
    assert "base_sha256" not in r                     # a new rule, not a copy of a shipped one
    assert r["source"] == "azure_entra" and r["ttp"] == "T1098.001"
    # the shipped rule of the same object stays untouched (real tenant, no backend named):
    from glorfindel.detection_rules import _named, _read_layer, shipped_rules_path
    shipped = {x["name"]: x for x in _named(_read_layer(shipped_rules_path()).get("rules"))}
    assert "monitoring_backend" not in shipped["entra-credential-added"]


@pytest.mark.parametrize("content", [
    "rules: [unclosed\n", "- a list\n", "rules: {}\n", "disable: [x]\nrules: []\n", "rules: []\n",
    "rules:\n  - query: x\n",
])
def test_merge_refuses_a_rules_file_it_cannot_read_whole(tmp_path, content):
    src = tmp_path / "src.yaml"
    src.write_text(content)
    with pytest.raises(host_client_rules.rule_layers.ClientLayerError):
        host_client_rules.merge(src, _write(tmp_path / "h0.yaml", {"rules": []}), tmp_path / "out.yaml")
    assert not (tmp_path / "out.yaml").exists()


def test_merge_refuses_a_rule_the_watch_would_skip(tmp_path):
    rule = {**yaml.safe_load(BENCH.read_text())["rules"][0], "interval_s": "30s"}
    src = _write(tmp_path / "src.yaml", {"rules": [rule]})
    with pytest.raises(host_client_rules.rule_layers.ClientLayerError, match="ignored by the watch"):
        host_client_rules.merge(src, tmp_path / "absent.yaml", tmp_path / "out.yaml")
    assert not (tmp_path / "out.yaml").exists()


def test_merge_reads_a_rule_that_takes_a_guid_of_h0_s_watch_with_a_stand_in_and_says_so(tmp_path, monkeypatch):
    """CAN2: the canary's appid is Imladris's, never this poste's — the push reads the copy back with a
    stand-in GUID (the copy checked as the watch reads it with its variable), writes it as it is
    (`${…}` kept: Imladris's watch replaces it), and says that Imladris's watch needs the variable."""
    monkeypatch.delenv("EREGION_RULE_CANARY_APPID", raising=False)
    out = tmp_path / "out.yaml"
    said = host_client_rules.merge(BENCH, tmp_path / "absent.yaml", out)
    assert f"added: “{CANARY}”" in said
    assert any("EREGION_RULE_CANARY_APPID" in line and "Imladris" in line and CANARY in line for line in said)
    assert f"added: “{SIGNIN}”" in said and _rules(out)[SIGNIN] == _rules(BENCH)[SIGNIN]
    assert any("EREGION_RULE_CANARY_APPID" in line and "Imladris" in line and SIGNIN in line for line in said)
    assert _rules(out)[CANARY] == _rules(BENCH)[CANARY]
    assert "${EREGION_RULE_CANARY_APPID}" in _rules(out)[CANARY]["query"]
    assert host_client_rules._STAND_IN not in out.read_text()
    # A copy whose variable is named wrong is refused: the watch would skip it.
    wrong = {**_rules(BENCH)[CANARY], "env_guids": ["AZURE_CLIENT_ID"]}
    with pytest.raises(host_client_rules.rule_layers.ClientLayerError, match="ignored by the watch"):
        host_client_rules.merge(_write(tmp_path / "src.yaml", {"rules": [wrong]}), tmp_path / "absent.yaml",
                                tmp_path / "out2.yaml")


def test_merge_reads_against_the_base_of_this_checkout():
    assert host_client_rules.shipped_rules_path() == shipped_rules_path()


def test_the_cli_says_its_usage_and_exits_2(capsys):
    assert host_client_rules.main([]) == 2
    assert "host_client_rules.py RULES.yaml H0_LAYER.yaml OUT.yaml" in capsys.readouterr().err


@pytest.fixture
def _glorfindel_log_level():
    # main() quiets the "glorfindel" logger for the CLI: a test that calls it gives the level back,
    # or a later test in the same process loses its warnings (test_reassert reads them by caplog).
    logger = logging.getLogger("glorfindel")
    level = logger.level
    yield
    logger.setLevel(level)


@pytest.mark.parametrize("config", ["declared", "undeclared", "missing", "malformed", "unreadable"])
def test_the_cli_reports_dedicated_binding_from_the_operator_config(tmp_path, capsys, config,
                                                                     _glorfindel_log_level):
    path = tmp_path / "glorfindel-config.yaml"
    if config == "declared":
        _write(path, {"monitoring_backends": [
            {"name": "DIR_TENANT", "type": "azure_monitor", "workspace_id": "dedicated-workspace"},
        ]})
    elif config == "undeclared":
        _write(path, {"monitoring_backends": [
            {"name": "law-watch", "type": "azure_monitor", "workspace_id": "watch-workspace"},
        ]})
    elif config == "malformed":
        path.write_text("monitoring_backends: [\n")
    elif config == "unreadable":
        path.mkdir()

    assert host_client_rules.main([str(BENCH), "seen.yaml", "out.yaml"]) == 0
    captured = capsys.readouterr()
    assert captured.err == ""
    assert _rules(tmp_path / "out.yaml")[ENTRA] == _rules(BENCH)[ENTRA]
    notes = [line for line in captured.out.splitlines() if "·" in line and ENTRA in line]
    if config == "declared":
        assert notes == []
    elif config == "undeclared":
        [note] = notes
        assert "absent from glorfindel-config.yaml (dedicated_backends) — rule disabled" in note
    else:
        [note] = notes
        assert "cannot assess dedicated backend 'dir_tenant'" in note
        assert "missing or unreadable" in note
        assert "rule disabled" not in captured.out
