"""OI4 (#586): the address of Orodruin or Imladris, read by scripts/tf_ip.py, or why not.

Before, the Makefile read both by `terraform output … 2>/dev/null | grep`: a station without `init`
after a provider was added (« Required plugins are not installed »), no state, or an unknown output
gave an empty address, and the operator saw `ssh orodruin@` and « Could not resolve hostname », or
`orodruin-start` starting the VM and waiting two minutes for an ssh-keyscan with no host.

Every case runs against a fake `terraform` first on the PATH: no Terraform, no Azure, no ssh. The
Makefile's recipes run for real with fake `az`, `ssh`, `ssh-keyscan` and `scp` that only record.
"""
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "tf_ip.py"
sys.path.insert(0, str(ROOT / "scripts"))
import tf_ip  # noqa: E402

IP = "192.0.2.44"
FP = "SHA256:" + "A" * 43

PLUGINS = ("╷\n│ Error: Required plugins are not installed\n│ \n│ The installed provider plugins are not "
           "consistent with the packages selected in the dependency lock file:\n│   - registry.terraform.io/"
           "hashicorp/azuread: there is no package for registry.terraform.io/hashicorp/azuread 3.10.0 cached "
           "in .terraform/providers\n│ \n│ you must run \"terraform init\".\n╵\n")
NO_OUTPUTS = ("╷\n│ Warning: No outputs found\n│ \n│ The state file either has no outputs defined, or all the "
              "defined outputs are empty.\n╵\n")
UNKNOWN = ('╷\n│ Error: Output "public_ip" not found\n│ \n│ The output variable requested could not be found '
           "in the state file. If you recently added this to your configuration, be sure to run `terraform "
           "apply`.\n╵\n")
NULL = ("╷\n│ Error: Unsupported value for raw output\n│ \n│ The -raw option only supports strings, numbers, "
        "and boolean values, but output value \"public_ip\" is null.\n╵\n")


def _fake_tf(tmp_path, out="", err="", rc=0, log=True):
    """A `terraform` that answers `out` on stdout, `err` on stderr, exit `rc`; its calls in tf.log."""
    bin_ = tmp_path / "bin"
    bin_.mkdir(exist_ok=True)
    (tmp_path / "out").write_text(out)
    (tmp_path / "err").write_text(err)
    tf = bin_ / "terraform"
    tf.write_text("#!/bin/sh\n"
                  + (f'echo "$*" >> "{tmp_path / "tf.log"}"\n' if log else "")
                  + f'cat "{tmp_path / "out"}"; cat "{tmp_path / "err"}" >&2; exit {rc}\n')
    tf.chmod(0o755)
    return bin_


def _read(tmp_path, host="orodruin", *extra, path=None):
    env = {**os.environ, "PATH": path or f"{tmp_path / 'bin'}{os.pathsep}{os.environ['PATH']}"}
    return subprocess.run([sys.executable, str(SCRIPT), host, *extra, "terraform", f"-chdir=infra/{host}"],
                          env=env, capture_output=True, text=True, timeout=30)


# ── 1. The script: one case each, with its cause and its gesture ──────────────────────────────────

def test_an_ip_read_is_printed_alone_and_nothing_said(tmp_path):
    _fake_tf(tmp_path, out=IP)
    res = _read(tmp_path)
    assert (res.returncode, res.stdout, res.stderr) == (tf_ip.OK, IP + "\n", "")
    assert (tmp_path / "tf.log").read_text() == "-chdir=infra/orodruin output -no-color -raw public_ip\n"


@pytest.mark.parametrize("host,target", [("orodruin", "orodruin"), ("imladris", "imladris")])
def test_plugins_missing_say_the_init_of_this_station(tmp_path, host, target):
    _fake_tf(tmp_path, err=PLUGINS, rc=1)
    res = _read(tmp_path, host)
    assert res.returncode == tf_ip.NOT_INITIALISED and res.stdout == ""
    assert res.stderr.count("\n") == 1                                  # one line
    assert "Required plugins are not installed" in res.stderr
    assert f"make {target}-init" in res.stderr and "╷" not in res.stderr and "│" not in res.stderr


@pytest.mark.parametrize("err", ["Error: Inconsistent dependency lock file\n",
                                 "Error: Backend initialization required, please run \"terraform init\"\n"])
def test_a_lock_file_or_backend_not_initialised_says_the_same(tmp_path, err):
    _fake_tf(tmp_path, err=err, rc=1)
    res = _read(tmp_path, "imladris")
    assert res.returncode == tf_ip.NOT_INITIALISED and "make imladris-init" in res.stderr


@pytest.mark.parametrize("rc,stream", [(0, "err"), (0, "out"), (1, "err")])
def test_no_state_says_not_deployed_here(tmp_path, rc, stream):
    """« No outputs found » is a warning: terraform exits 0, on either stream by version."""
    _fake_tf(tmp_path, **{stream: NO_OUTPUTS}, rc=rc)
    res = _read(tmp_path)
    assert res.returncode == tf_ip.NO_STATE and res.stdout == ""
    assert "no state on this station" in res.stderr and "make orodruin-up" in res.stderr
    assert "infra/orodruin/terraform.tfstate" in res.stderr


def test_an_unknown_output_says_the_module_was_not_applied_up_to_it(tmp_path):
    _fake_tf(tmp_path, err=UNKNOWN, rc=1)
    res = _read(tmp_path)
    assert res.returncode == tf_ip.UNKNOWN_OUTPUT and res.stdout == ""
    assert "no output public_ip" in res.stderr and "make orodruin-plan" in res.stderr


@pytest.mark.parametrize("out,err,rc", [("", "", 0), ("\n", "", 0), ("", NULL, 1)])
def test_an_empty_output_is_not_a_stopped_vm_the_ip_is_static(tmp_path, out, err, rc):
    """Both public IPs are Static (infra/orodruin/main.tf, infra/glorfindel-host/main.tf): they read
    with the VM stopped. Empty or null: nothing on stdout, said."""
    _fake_tf(tmp_path, out=out, err=err, rc=rc)
    res = _read(tmp_path)
    assert res.returncode == tf_ip.EMPTY and res.stdout == ""
    assert "the output is empty" in res.stderr and "static" in res.stderr


@pytest.mark.parametrize("out", ["2001:db8::1", "10.0.0.300", "not an ip", "192.0.2.44\nmore"])
def test_an_answer_that_is_not_an_ipv4_is_said_as_such_never_empty(tmp_path, out):
    """Exit 0, but not an IPv4 address: nothing on stdout, and the line says what came instead — not
    « empty », which would send the operator after a state that does carry a value."""
    _fake_tf(tmp_path, out=out)
    res = _read(tmp_path)
    assert res.returncode == tf_ip.NOT_IPV4 and res.stdout == ""
    assert "the output is not an IPv4 address" in res.stderr and "empty" not in res.stderr
    assert out.splitlines()[0] in res.stderr and res.stderr.count("\n") == 1


@pytest.mark.parametrize("err", ["Error: Failed to read /home/x/terraform init.log: permission denied\n",
                                 "Error: state lock held by terraform init on another station\n"])
def test_an_error_that_only_mentions_terraform_init_is_not_said_repaired_by_it(tmp_path, err):
    """« terraform init » alone in an unknown error is no reason to send the operator to init: only
    terraform's own titles, or its quoted instruction (« run "terraform init" »), say so."""
    _fake_tf(tmp_path, err=err, rc=1)
    res = _read(tmp_path)
    assert res.returncode == tf_ip.OTHER and "-init" not in res.stderr
    assert err.split(": ", 1)[1].split(":")[0].strip() in res.stderr     # its own first line, said as is


@pytest.mark.parametrize("err", ["Error: Backend configuration changed\n",
                                 "Error: Plugin reinitialization required. Please run \"terraform init\".\n",
                                 'Error: Module not installed\n\nThis module is not yet installed. Run "terraform '
                                 'init" to install all modules required by this configuration.\n'])
def test_terraform_s_own_init_texts_still_say_the_init(tmp_path, err):
    _fake_tf(tmp_path, err=err, rc=1)
    res = _read(tmp_path)
    assert res.returncode == tf_ip.NOT_INITIALISED and "make orodruin-init" in res.stderr


def test_both_modules_keep_a_static_public_ip():
    """The premise of the case above: an empty output is abnormal only while the IPs are static."""
    for module in ("infra/orodruin", "infra/glorfindel-host"):
        text = (ROOT / module / "main.tf").read_text(encoding="utf-8")
        block = re.search(r'resource "azurerm_public_ip" "host" \{(.*?)\n\}', text, re.S)
        assert block and re.search(r'allocation_method\s*=\s*"Static"', block.group(1)), module


def test_terraform_absent_is_said(tmp_path):
    (tmp_path / "bin").mkdir()
    res = _read(tmp_path, path=str(tmp_path / "bin"))
    assert res.returncode == tf_ip.NO_TERRAFORM and "terraform is not installed" in res.stderr


def test_another_error_gives_its_first_line_without_identifiers(tmp_path):
    guid = "0f0e0d0c-0b0a-0908-0706-050403020100"
    _fake_tf(tmp_path, err=f"╷\n│ Error: Failed to load state: /subscriptions/{guid}/resourceGroups/rg denied "
                           f"for {guid}\n│ more\n╵\n", rc=1)
    res = _read(tmp_path)
    assert res.returncode == tf_ip.OTHER and res.stdout == ""
    assert "Failed to load state" in res.stderr and guid not in res.stderr and "more" not in res.stderr


def test_a_long_cause_is_bounded(tmp_path):
    _fake_tf(tmp_path, err="Error: " + "x" * 1000 + "\n", rc=1)
    res = _read(tmp_path)
    assert res.returncode == tf_ip.OTHER and len(res.stderr) < 400


def test_quiet_reads_the_same_and_says_nothing(tmp_path):
    _fake_tf(tmp_path, err=PLUGINS, rc=1)
    res = _read(tmp_path, "imladris", "--quiet")
    assert (res.returncode, res.stdout, res.stderr) == (tf_ip.NOT_INITIALISED, "", "")
    _fake_tf(tmp_path, out=IP)
    assert _read(tmp_path, "imladris", "--quiet").stdout == IP + "\n"


@pytest.mark.parametrize("argv", [[], ["elsewhere", "terraform"], ["orodruin"], ["orodruin", "--quiet"]])
def test_a_wrong_call_is_refused(argv):
    res = subprocess.run([sys.executable, str(SCRIPT), *argv], capture_output=True, text=True, timeout=30)
    assert res.returncode == tf_ip.USAGE and res.stdout == "" and "usage" in res.stderr


# ── 2. The Makefile: one reading, never an ssh without a host ─────────────────────────────────────

pytestmark_make = pytest.mark.skipif(shutil.which("make") is None, reason="make not installed")

SPIES = ("ssh", "ssh-keyscan", "scp", "az")


def _make(tmp_path, *args, environ=None):
    """`make args` in the repository, the fake terraform and spies first on the PATH: (result, calls)."""
    bin_ = tmp_path / "bin"
    bin_.mkdir(exist_ok=True)
    for name in SPIES:
        (bin_ / name).write_text(f'#!/bin/sh\necho "{name} $*" >> "{tmp_path / "calls"}"\n'
                                 + ('[ -z "$FAKE_KEY" ] || echo "$FAKE_KEY"\n' if name == "ssh-keyscan" else ""))
        (bin_ / name).chmod(0o755)
    (bin_ / "sleep").write_text("#!/bin/sh\nexit 0\n")
    (bin_ / "sleep").chmod(0o755)
    home = tmp_path / "home"
    home.mkdir(exist_ok=True)
    env = {k: v for k, v in os.environ.items()
           if k not in ("MAKEFLAGS", "MAKELEVEL", "MFLAGS", "REF", "NO_UPDATE", "NO_WATCH", "WATCH_PRINCIPALS",
                        "ORO_IP", "HOST_IP", "VM_ID")}
    env.update({"PATH": f"{bin_}{os.pathsep}{os.environ['PATH']}", "HOME": str(home),
                "ORO_SSH_FINGERPRINT": FP, "HOST_SSH_FINGERPRINT": FP,
                "ORO_KNOWN_HOSTS": str(home / "oro_kh"), "HOST_KNOWN_HOSTS": str(home / "host_kh")})
    env.update(environ or {})
    res = subprocess.run(["make", "-s", "--no-print-directory", "-C", str(ROOT), *args],
                         env=env, capture_output=True, text=True, timeout=60)
    calls = tmp_path / "calls"
    return res, calls.read_text().splitlines() if calls.exists() else []


UNREADABLE = [("plugins", PLUGINS, 1, "init"), ("no state", NO_OUTPUTS, 0, "-up"),
              ("unknown", UNKNOWN, 1, "-plan"), ("empty", "", 0, "static")]


@pytestmark_make
@pytest.mark.parametrize("case,err,rc,said", UNREADABLE, ids=[u[0] for u in UNREADABLE])
@pytest.mark.parametrize("target,host", [("orodruin-ssh", "Orodruin"), ("orodruin-check", "Orodruin"),
                                         ("orodruin-known", "Orodruin"), ("imladris-ssh", "Imladris"),
                                         ("imladris-known", "Imladris"), ("imladris-logs", "Imladris")])
def test_no_ssh_leaves_without_an_address_and_the_cause_is_said(tmp_path, target, host, case, err, rc, said):
    _fake_tf(tmp_path, err=err, rc=rc)
    res, calls = _make(tmp_path, target)
    assert res.returncode != 0 and calls == [], (res.stderr, calls)
    assert f"✗ the address of {host} does not read" in res.stderr and said in res.stderr
    assert f"No {host} address" in res.stderr and "nothing is sent" in res.stderr
    assert "Could not resolve" not in res.stderr and "@ " not in res.stdout


@pytestmark_make
@pytest.mark.parametrize("target,host", [("orodruin-known", "Orodruin"), ("imladris-known", "Imladris"),
                                         ("imladris-cd-check", "Imladris"), ("orodruin-start", "Orodruin")])
def test_a_refusal_says_its_cause_once(tmp_path, target, host):
    """The guard reads the address once, into the shell (orodruin-start: a prerequisite): one cause, then
    the refusal — never the same lines twice before it."""
    _fake_tf(tmp_path, err=PLUGINS, rc=1)
    res, calls = _make(tmp_path, target, "VM_ID=/x/vm-orodruin")
    assert res.returncode != 0 and calls == [], (res.stderr, calls)
    assert res.stderr.count(f"the address of {host} does not read") == 1, res.stderr
    assert res.stderr.count(f"No {host} address") == 1, res.stderr


@pytestmark_make
@pytest.mark.parametrize("case,err,rc,said", UNREADABLE, ids=[u[0] for u in UNREADABLE])
def test_orodruin_start_pays_nothing_for_nothing(tmp_path, case, err, rc, said):
    """Without an address, the VM is not started: no `az vm start`, no ssh-keyscan two minutes long."""
    _fake_tf(tmp_path, err=err, rc=rc)
    res, calls = _make(tmp_path, "orodruin-start", "VM_ID=/x/vm-orodruin")
    assert res.returncode != 0 and calls == [], (res.stderr, calls)
    assert "nothing is started, nothing is paid" in res.stderr and said in res.stderr
    assert "az vm start" not in res.stdout
    # The gesture without an update gives the id too: it comes from the same state, which does not read.
    assert "NO_UPDATE=1 VM_ID=" in res.stderr


@pytestmark_make
def test_orodruin_start_with_its_address_starts_then_waits_for_it(tmp_path):
    _fake_tf(tmp_path, out=IP)
    res, calls = _make(tmp_path, "orodruin-start", "VM_ID=/x/vm-orodruin", "ORO_SUBMAKE=echo submake",
                       environ={"FAKE_KEY": f"{IP} ssh-ed25519 AAAA"})
    assert res.returncode == 0, res.stderr
    assert calls == ["az vm start --ids /x/vm-orodruin", f"ssh-keyscan -T 5 -t ed25519 {IP}"]
    assert "submake orodruin-update" in res.stdout


@pytestmark_make
def test_orodruin_start_without_update_needs_no_address(tmp_path):
    """NO_UPDATE=1 never talks to the VM: started by its id, address or not — and the address is not even
    read (neither by the prerequisite nor by the ssh-keyscan line): no cause said for nothing."""
    _fake_tf(tmp_path, err=PLUGINS, rc=1)
    res, calls = _make(tmp_path, "orodruin-start", "NO_UPDATE=1", "VM_ID=/x/vm-orodruin")
    assert res.returncode == 0, res.stderr
    assert calls == ["az vm start --ids /x/vm-orodruin"]
    assert "does not read" not in res.stderr and "No Orodruin address" not in res.stderr, res.stderr
    log = tmp_path / "tf.log"
    assert "public_ip" not in (log.read_text() if log.exists() else ""), log.read_text()


@pytestmark_make
def test_orodruin_start_refuses_an_address_gone_by_the_ssh_keyscan_line(tmp_path):
    """The shell's guard on the ssh-keyscan line (MIN087): the address read for the prerequisite, then not by the
    recipe's own reading (the state changed between the two) — the VM is started, nothing goes to ssh-keyscan
    with an empty host, and the refusal gives the gesture that stops it (`make orodruin-stop`)."""
    bin_ = _fake_tf(tmp_path)
    once = tmp_path / "read-once"
    (bin_ / "terraform").write_text(
        f'#!/bin/sh\necho "$*" >> "{tmp_path / "tf.log"}"\n'
        f'case "$*" in *public_ip*) [ -e "{once}" ] && exit 0; : > "{once}"; echo {IP};; esac\nexit 0\n')
    res, calls = _make(tmp_path, "orodruin-start", "VM_ID=/x/vm-orodruin", "ORO_SUBMAKE=echo submake",
                       environ={"FAKE_KEY": f"{IP} ssh-ed25519 AAAA"})
    assert (tmp_path / "tf.log").read_text().count("public_ip") == 2, (tmp_path / "tf.log").read_text()
    assert res.returncode != 0, res.stderr
    assert calls == ["az vm start --ids /x/vm-orodruin"], (calls, res.stderr)
    assert "No Orodruin address (ORO_IP empty): nothing is sent, nothing is updated" in res.stderr, res.stderr
    assert "make orodruin-stop to stop it" in res.stderr and "submake" not in res.stdout


def _rules(text):
    """{target: (its prerequisites, its recipe)}, continuation lines joined."""
    text = text.replace("\\\n", " ")
    rules, current = {}, None
    for line in text.splitlines():
        if line.startswith("\t") and current:
            for t in current:
                rules[t][1].append(line)
            continue
        m = re.match(r"^([A-Za-z0-9_%.\- ]+):(?!=)([^=]*)$", line)
        current = None
        if m and not line.startswith("#"):
            current = m.group(1).split()
            for t in current:
                # Every name, those of a $(if …) too (orodruin-exercise: orodruin-known unless DRY_RUN).
                rules.setdefault(t, ([], []))[0].extend(re.findall(r"[A-Za-z0-9_.%-]+", m.group(2)))
    return rules


def _closure(rules, target, seen=None):
    seen = set() if seen is None else seen
    for p in rules.get(target, ([], []))[0]:
        if p not in seen:
            seen.add(p)
            _closure(rules, p, seen)
    return seen


# The base of each address, the target that pins it, and the guards that refuse it empty.
ADDRESS = {"orodruin": "ORO_IP", "imladris": "HOST_IP"}
KNOWN = {"orodruin": "orodruin-known", "imladris": "imladris-known"}
GUARDS = {
    "orodruin": ('[ -n "$(ORO_IP)" ]', '[ -z "$(ORO_IP)" ]', 'test -n "$(ORO_IP)"', 'ip="$(ORO_IP)"; [ -n "$$ip" ]'),
    "imladris": ("$(HOST_KNOWN_CHECK)", 'test -n "$(HOST_IP)"', '[ -n "$(HOST_IP)" ]'),
}
# A target that hands the address to a script through its environment, without a guard of the Makefile
# before: the script refuses an empty one itself (each reason checked below, by
# test_the_scripts_that_take_an_address_from_the_environment_refuse_it_empty).
SCRIPT_GUARDED = {
    ("bench-preflight", "orodruin"): "BENCH_ORO_SSH: bench_shared.ssh_argv gives no command for « orodruin@ »",
    ("bench-run-go", "orodruin"): "BENCH_ORO_SSH: bench_shared.ssh_argv gives no command for « orodruin@ »",
    ("imladris-tunnel-check", "imladris"): "MOBILE_HOST_IP: mobile.py check compares it to the unit, never "
                                           "connects to it (None when empty)",
    ("imladris-tunnel-install-go", "imladris"): "MOBILE_HOST_IP: mobile.py tunnel_install refuses it empty "
                                                "before writing; known_host.sh exits 0 on it without contact",
    ("imladris-tunnel-on-go", "imladris"): "MOBILE_HOST_IP: mobile.py tunnel_on compares it to the unit (None "
                                           "when empty); the tunnel goes to the installed unit's address",
}


def _variables(text):
    """{name: its value}, continuation lines joined, `override` and every assignment operator read."""
    text = text.replace("\\\n", " ")
    out = {}
    for m in re.finditer(r"(?m)^(?:override\s+)?([A-Za-z0-9_]+)\s*(?::=|\?=|\+=|=)(.*)$", text):
        out[m.group(1)] = out.get(m.group(1), "") + " " + m.group(2)
    return out


def _carriers(variables):
    """{host: the variables that carry its address}, its base and every variable whose value names one."""
    carry = {}
    for host, base in ADDRESS.items():
        names = {base}
        while True:
            more = {v for v, value in variables.items() if v not in names
                    and any(re.search(rf"\$\((?:call\s+)?{n}\b", value) for n in names)}
            if not more:
                break
            names |= more
        carry[host] = names
    return carry


def _exports(text):
    """[(targets, value)]: each target-specific `export X = value` of the Makefile."""
    text = text.replace("\\\n", " ")
    return [(m.group(1).split(), m.group(2))
            for m in re.finditer(r"(?m)^([A-Za-z0-9_%.\- ]+):\s*export\s+[A-Za-z0-9_]+\s*:?=(.*)$", text)]


def _audit(text):
    """(how many recipes reach a host, those that do it unguarded, the SCRIPT_GUARDED reasons used)."""
    rules = _rules(text)
    carry = _carriers(_variables(text))
    by_export = {}
    for targets, value in _exports(text):
        for host, names in carry.items():
            if any(re.search(rf"\$\((?:call\s+)?{n}\b", value) for n in names):
                for t in targets:
                    by_export.setdefault(t, set()).add(host)
    reached, loose, used = 0, [], set()
    for target in sorted(set(rules) | set(by_export)):
        body = "\n".join(rules.get(target, ([], []))[1])
        for host, names in carry.items():
            guards = GUARDS[host]
            spans = [(m.start(), m.start() + len(g)) for g in guards for m in re.finditer(re.escape(g), body)]
            refs = [m for m in re.finditer(r"\$\((?:call\s+)?(%s)\b" % "|".join(sorted(names)), body)
                    if not any(a <= m.start() < b for a, b in spans)]
            exported = host in by_export.get(target, set())
            if not refs and not exported:
                continue
            reached += 1
            before = _closure(rules, target)
            if KNOWN[host] in before or target == KNOWN[host]:
                continue
            if any(g in "\n".join(rules[p][1]) for p in before if p in rules for g in guards):
                continue
            first = min((m.start() for m in refs), default=len(body))
            if any(a < first for a, _ in spans) or (exported and spans):
                continue
            if (target, host) in SCRIPT_GUARDED:
                used.add((target, host))
                continue
            loose.append((target, host))
    return reached, loose, used


def test_every_recipe_that_reaches_a_host_refuses_an_empty_address_first():
    """Each recipe that hands the address of Orodruin or Imladris to a program — ssh, scp, ssh-keyscan,
    a script given `HOST_IP="$(HOST_IP)"`, an `export X = $(ORO_SSH)` of the target, a `$$MOBILE_HOST_IP`
    — either depends on its `-known` target (which refuses an empty address since OI4), on a target that
    tests it, or tests it itself before its first use; or its script refuses it empty (SCRIPT_GUARDED,
    each checked). Every variable that carries an address is followed, whatever its name.

    The limit: an address handed by an export is the recipe's from its first line; a guard anywhere in that
    recipe counts (each guard of today runs before the line that uses it)."""
    text = (ROOT / "Makefile").read_text(encoding="utf-8")
    reached, loose, used = _audit(text)
    assert reached > 60 and loose == [], loose
    assert used == set(SCRIPT_GUARDED), set(SCRIPT_GUARDED) - used          # no reason kept for nothing
    # PAIR_SSH reads the address itself (scripts/tf_ip.py) and composes ssh only when it is not empty.
    pair = _variables(text)["PAIR_SSH"]
    assert pair.index('if [ -n "$$ip" ]') < pair.index('ssh_cmd="ssh ')


FORMS = {
    "t-env": ("imladris", 't-env:\n\t@HOST_IP="$(HOST_IP)" HOST_USER=x bash x.sh\n'),
    "t-export": ("orodruin", "t-export: export T_SSH = $(ORO_SSH)\nt-export:\n\t@python3 x.py\n"),
    "t-mobile": ("imladris", 't-mobile: export MOBILE_HOST_IP = $(HOST_IP)\nt-mobile:\n'
                             '\t@bash k.sh "$$MOBILE_HOST_IP"\n'),
    "t-carrier": ("imladris", "NEW_CARRIER = ssh -p 22 x@$(HOST_IP)\nt-carrier:\n\t@$(NEW_CARRIER) true\n"),
    "t-keyscan": ("orodruin", 't-keyscan:\n\t@ssh-keyscan "$(ORO_IP)"; test -n "$(ORO_IP)"\n'),
}


@pytest.mark.parametrize("target", sorted(FORMS))
def test_the_audit_sees_every_form_that_hands_an_address(target):
    """Each form the audit must see — a script given HOST_IP="$(HOST_IP)", a $$MOBILE_HOST_IP or an ssh
    command through an export of the target, an address carried by a new variable, a guard after the use —
    is reported unguarded; the same, behind its -known target, is not."""
    host, rule = FORMS[target]
    text = (ROOT / "Makefile").read_text(encoding="utf-8")
    assert (target, host) in _audit(text + rule)[1]
    guarded = re.sub(rf"(?m)^{target}:$", f"{target}: {KNOWN[host]}", rule)
    assert guarded != rule and _audit(text + guarded)[1] == []


def test_the_scripts_that_take_an_address_from_the_environment_refuse_it_empty(tmp_path):
    """The reasons of SCRIPT_GUARDED, checked: an ssh command whose host is empty is no command; the tunnel
    is never written for an empty address, and nothing runs."""
    import bench_shared
    import mobile

    assert bench_shared.ssh_argv("BENCH_ORO_SSH", {"BENCH_ORO_SSH": "ssh -o BatchMode=yes orodruin@"}) == []
    assert bench_shared.ssh_argv("BENCH_ORO_SSH", {"BENCH_ORO_SSH": f"ssh orodruin@{IP}"}) == ["ssh", f"orodruin@{IP}"]
    said, ran = [], []
    rc = mobile.tunnel_install({"MOBILE_HOST_IP": " ", "HOST_SSH_FINGERPRINT": FP},
                               run=lambda *a, **k: ran.append(a), home=tmp_path, say=said.append)
    assert rc == 1 and ran == [] and "no address of Imladris" in said[0]
    assert not any(tmp_path.rglob("*.service"))


def test_the_guards_read_the_address_once_and_refuse_it_empty():
    makefile = (ROOT / "Makefile").read_text(encoding="utf-8")
    known = re.search(r"(?m)^orodruin-known:\n\t(.*)\n\t(.*)\n", makefile)
    assert known.group(1).startswith('@ip="$(ORO_IP)"; [ -n "$$ip" ] || {') and "exit 1; }" in known.group(1)
    assert 'known_host.sh "$$ip"' in known.group(2) and "$(ORO_IP)" not in known.group(2)
    check = re.search(r"(?m)^HOST_KNOWN_CHECK = (.*)$", makefile).group(1)
    assert check.startswith('ip="$(HOST_IP)"; [ -n "$$ip" ] || {') and 'known_host.sh "$$ip"' in check
    assert check.count("$(HOST_IP)") == 1
    start = re.search(r"(?m)^orodruin-start-address:\n\t(.*)\n", makefile).group(1)
    assert start.startswith('@$(if $(ORO_START_UPDATES),[ -n "$(ORO_IP)" ] || $(ORO_START_REFUSED),')
    assert "exit 1; }" in re.search(r"(?m)^ORO_START_REFUSED = (.*)$", makefile).group(1)
    # Without NO_UPDATE=1, the ssh-keyscan line reads the address again, into the shell, and refuses it empty.
    assert 'ip="$(if $(ORO_START_UPDATES),$(ORO_IP))"; [ -n "$$ip" ] || {' in makefile
    assert re.search(r"(?m)^orodruin-start: orodruin-start-address$", makefile)


def test_the_addresses_read_only_through_the_script():
    """One place reads them: no `output … public_ip` left in the Makefile."""
    makefile = (ROOT / "Makefile").read_text(encoding="utf-8")
    code = "\n".join(line for line in makefile.splitlines() if not line.lstrip().startswith("#"))
    assert "raw public_ip" not in code
    for var, host in (("HOST_IP", "imladris"), ("ORO_IP", "orodruin"), ("ORO_WATCH_IP", "imladris --quiet")):
        line = re.search(rf"(?m)^{var} += (.*)$", makefile).group(1)
        assert line.startswith(f"$(shell $(TF_IP) {host} $(") and line.endswith("_TF))"), var


# ── 3. TF_VAR_watch_public_ip empty: said, never refused (the module's behaviour unchanged) ───────

PRINCIPAL = "00000000-0000-0000-0000-00000000abcd"
SUBNET = "/subscriptions/00000000-0000-0000-0000-000000000000/resourceGroups/rg/providers/x/subnets/s"


def _watch(tmp_path, target, *args, ip=""):
    bin_ = tmp_path / "bin"
    bin_.mkdir(exist_ok=True)
    tf = bin_ / "hosttf"
    tf.write_text("#!/bin/sh\n"
                  f'case "$*" in *principal_id*) echo {PRINCIPAL};; *subnet_id*) echo "{SUBNET}";;\n'
                  f'  *public_ip*) [ -n "{ip}" ] && echo {ip} && exit 0; echo "Error: Required plugins are not '
                  'installed" >&2; exit 1;; esac\n')
    tf.chmod(0o755)
    env = {k: v for k, v in os.environ.items() if k not in ("NO_WATCH", "WATCH_PRINCIPALS", "MAKEFLAGS")}
    return subprocess.run(["make", "-s", "--no-print-directory", "-C", str(ROOT), target, f"HOST_TF={tf}",
                           "ORO_TF=echo terraform", "OPERATOR_CIDR=198.51.100.1/32", *args],
                          env=env, capture_output=True, text=True, timeout=60)


@pytestmark_make
@pytest.mark.parametrize("target", ["orodruin-plan", "orodruin-up", "orodruin-lock", "orodruin-down"])
def test_an_empty_watch_ip_is_said_with_its_cause_and_the_plan_goes_on(tmp_path, target):
    res = _watch(tmp_path, target)
    assert res.returncode == 0, res.stderr
    assert "TF_VAR_watch_public_ip empty" in res.stderr and "make imladris-init" in res.stderr
    assert "terraform " in res.stdout                                  # planned, applied or destroyed: unchanged


@pytestmark_make
@pytest.mark.parametrize("args", [(), ("NO_WATCH=1",)])
def test_a_read_watch_ip_or_no_watch_says_nothing(tmp_path, args):
    res = _watch(tmp_path, "orodruin-plan", *args, ip="" if args else IP)
    assert res.returncode == 0, res.stderr
    assert "TF_VAR_watch_public_ip" not in res.stderr
