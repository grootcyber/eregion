"""KIL2 (#1560): what orodruin-kill prints is bounded, its `az` is timed, and its listings end.

The kill reads what Azure answers and prints what it did: nothing of an answer is copied into what it
prints — a third-party subscription, a tenant, an object id, a secret value an `az` error, a listing's name,
a target, a status or a next page carries (XR-KIL1 7, XR-KIL1b 3). A next page with a fragment is refused,
one page under another form is one page, a listing ends in MAX_PAGES pages (XR-KIL1b 1). An execution without
a status to read is never read as running nor as ended (XR-KIL1b 2). Nothing written about an experiment
comes before its cancel, and a line that cannot be written never stops one (XR-KIL1 4). An `az` that does
not answer is stopped, its step failed, the next steps run.

Every value here is a fake. The `az` binary, when one runs, is a script in tmp_path put first on PATH —
never the real CLI. Mutants M9424–M9433 (scripts/mutants/KIL2.py) are measured here."""
import importlib.util
import json
import os
import sys
import time
from urllib.parse import parse_qsl, urlsplit

import pytest

from eregion_core import orodruin

from .test_orodruin_kill import (BENCH_EXPERIMENTS, CHANNEL, CONTRACT, CRED, GONDOLIN, KILL, NOW, VM, FakeAz,
                                 FakeChannel, _experiment, _kill, _window)
from .test_orodruin_kill_cancel import API, LISTING, Faulty, _cancels, _executions, _failed, _statuses, _urls

sys.path.insert(0, str(KILL.parent))
import kill_bounds  # noqa: E402 — beside kill.py, which imports it the same way

# Fake values, shaped as Azure gives them: a GUID of another subscription, a tenant, an object id, a secret.
FOREIGN_SUB = "4f3c2b1a-9d8e-4c7b-a6f5-0e1d2c3b4a59"
TENANT = "7a6b5c4d-3e2f-4a1b-9c8d-7e6f5a4b3c2d"
OBJECT_ID = "1b2c3d4e-5f60-4718-8a9b-0c1d2e3f4a5b"
SECRET = "sig=FAKEsecretVALUE0123456789abcdef"
LEAK = (f"ERROR: (AuthorizationFailed) The client with object id '{OBJECT_ID}' has no authorization over "
        f"scope '/subscriptions/{FOREIGN_SUB}/resourceGroups/rg-other' of tenant '{TENANT}'; {SECRET}")
SAID_EXPERIMENTS = BENCH_EXPERIMENTS.replace(CONTRACT, "<subscription>")   # as the command lines say it
NEVER = (FOREIGN_SUB, TENANT, OBJECT_ID, SECRET, "FAKEsecretVALUE", "rg-other", CONTRACT)


@pytest.fixture(scope="module")
def kill_script():
    spec = importlib.util.spec_from_file_location("orodruin_kill_bounds", KILL)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _leaks(*texts) -> list[str]:
    joined = "\n".join(t for text in texts for t in ([text] if isinstance(text, str) else text))
    return [v for v in NEVER if v.lower() in joined.lower()]


def _fake_az(tmp_path, monkeypatch, body: str):
    """A fake `az` first on PATH: a shell script, never the real CLI."""
    (tmp_path / "stderr.txt").write_text(LEAK + "\n")
    script = tmp_path / "az"
    script.write_text("#!/bin/sh\n" + body + "\n")
    script.chmod(0o755)
    monkeypatch.setenv("PATH", f"{tmp_path}{os.pathsep}{os.environ.get('PATH', '')}")


def _main(kill_script, monkeypatch, capsys, az=None):
    """main() as the operator runs it, the drill aside, without a channel (close fails by its own words)."""
    if az is not None:
        monkeypatch.setattr(kill_script, "az", az)
    monkeypatch.setattr(kill_script.drill_ops, "kill_steps", lambda *a, **kw: {})
    monkeypatch.setattr(kill_script.drill_ops, "summary", lambda said: "")
    code = kill_script.main(["oid-1", VM, "--subscription", CONTRACT])
    return code, capsys.readouterr()


# ── An `az` in error: its exit code and its Azure code, never its stderr (M9428) ──────────

def test_az_says_its_exit_code_and_azure_code_never_its_stderr(tmp_path, monkeypatch):
    _fake_az(tmp_path, monkeypatch, 'cat "$(dirname "$0")/stderr.txt" >&2\nexit 3')
    with pytest.raises(kill_bounds.AzError) as raised:
        kill_bounds.az(["rest", "--method", "post", "--url", f"https://x/subscriptions/{FOREIGN_SUB}"])
    said = str(raised.value)
    assert said == "az rest --method post … exit 3: (AuthorizationFailed)"
    assert _leaks(said) == []


def test_an_unrecognised_code_is_never_named(tmp_path, monkeypatch):
    (tmp_path / "x").mkdir()
    _fake_az(tmp_path / "x", monkeypatch, f"echo '(Leak{SECRET[4:20]}) {SECRET}' >&2\nexit 1")
    with pytest.raises(kill_bounds.AzError, match="no Azure error code recognised") as raised:
        kill_bounds.az(["vm", "show", "--ids", f"/subscriptions/{FOREIGN_SUB}"])
    assert _leaks(str(raised.value)) == [] and "Leak" not in str(raised.value)


def test_main_never_prints_what_an_az_error_carries(kill_script, tmp_path, monkeypatch, capsys):
    """Every `az` refused, its stderr full of ids and a secret: each step fails by its own words."""
    _fake_az(tmp_path, monkeypatch, 'cat "$(dirname "$0")/stderr.txt" >&2\nexit 1')
    code, out = _main(kill_script, monkeypatch, capsys)     # its own az: kill_bounds.az
    assert code == 1 and "!! revoke:" in out.err and "!! cancel:" in out.err and "!! stop:" in out.err
    assert "(AuthorizationFailed)" in out.err
    assert _leaks(out.out, out.err) == []


# ── Any other error: its type, never its text (M9433) ────────────────────────────────

def test_an_unexpected_error_is_said_by_its_type_never_its_text(kill_script):
    def fault(args, path):
        if args[:3] == ["rest", "--method", "post"] and path.endswith("/exp-a/cancel"):
            return ValueError(f"boom on /subscriptions/{FOREIGN_SUB} {SECRET}")
        return None
    az = Faulty(fault, experiments={"exp-a": ["Running"], "exp-b": ["Running"]})
    failures, inflight, said = _kill(kill_script, az)
    failed = _failed(failures)
    assert len(failed) == 1 and "exp-a (ValueError (its text not printed))" in failed[0]
    assert _cancels(az) == ["exp-a", "exp-b"]
    assert _leaks(failures, inflight, said) == []


# ── What a listing names: its name, its targets, its statuses, bounded (M9429, M9430) ──

LEAKY_NAME = f"exp-{OBJECT_ID}"                     # an experiment's name that is an object id
LEAKY_VM = "vm-FAKEsecretVALUE0123456789abcdef"     # a target's name that is a secret's run
LEAKY_STATUS = f"Running {SECRET}"                  # a status that is not one


def _leaky_experiment():
    exp = _experiment(LEAKY_NAME)
    vm = GONDOLIN.replace("vm-celebrimbor-gondolin", LEAKY_VM)
    exp["properties"]["selectors"][0]["targets"] = [
        {"id": f"{vm}/providers/Microsoft.Chaos/targets/Microsoft-VirtualMachine"}]
    return exp


def test_a_listings_names_targets_and_statuses_are_never_copied(kill_script):
    az = Faulty(listing=[_leaky_experiment()], experiments={LEAKY_NAME: ["Running"]},
                cancel_to=LEAKY_STATUS)
    failures, inflight, said = _kill(kill_script, az)
    assert _cancels(az) == [LEAKY_NAME] and _failed(failures) == []
    assert "chaos #1 of the listing: cancellation requested — the fault may leave a target down; " \
           "`az vm start` it if the cancel did not bring it back" in inflight
    assert "chaos #1 of the listing: execution still in a state not recognised right after the cancel " \
           "(it usually ends within a minute)" in inflight
    assert any(f"{SAID_EXPERIMENTS}/<experiment>/cancel" in line for line in said)
    assert _leaks(failures, inflight, said) == [] and LEAKY_VM not in "\n".join(inflight)


def test_a_plain_name_and_a_known_status_are_said_as_they_are(kill_script):
    failures, inflight, _ = _kill(kill_script, FakeAz(experiments={"exp-a": ["Running"]}, cancel_to="Running"))
    assert _failed(failures) == []
    assert "chaos exp-a: cancellation requested — the fault may leave vm-celebrimbor-gondolin down; " \
           "`az vm start` it if the cancel did not bring it back" in inflight
    assert "chaos exp-a: execution still Running right after the cancel (it usually ends within a minute)" \
        in inflight


def test_a_next_link_and_role_assignment_ids_are_never_printed(kill_script):
    """A next page's token and the ids of the role assignments come from Azure: the command lines say
    the page's number and their count."""
    page2 = f"{LISTING}&$skiptoken={SECRET}"
    az = Faulty(routes={LISTING: {"value": [_experiment("exp-a")], "nextLink": page2},
                        page2: {"value": [_experiment("exp-b")]}},
                experiments={"exp-a": ["Running"], "exp-b": ["Running"]})
    az.assignments[CONTRACT] = [f"/subscriptions/{CONTRACT}/providers/Microsoft.Authorization/roleAssignments/"
                                f"{OBJECT_ID}"]
    failures, inflight, said = _kill(kill_script, az)
    assert failures == [] and _cancels(az) == ["exp-a", "exp-b"]
    assert f"az rest --method get --url {SAID_EXPERIMENTS} -o json (page 2)" in said
    assert "az role assignment delete --subscription <subscription> --ids <1 id(s)>" in said
    assert _leaks(failures, inflight, said) == []


def test_the_vms_identity_as_azure_gives_it_is_never_printed(kill_script):
    az = FakeAz()
    az.assignments[CONTRACT] = []
    az.vm_principal = OBJECT_ID
    failures, _, said = _kill(kill_script, az)
    revoke = [f for f in failures if f.startswith("revoke")]
    assert len(revoke) == 1 and "not the VM's own (another one)" in revoke[0]
    assert _leaks(failures, said) == []


# ── A next page with a fragment, one page under another form, a listing without end (M9424–M9426) ──

def _key(url: str) -> tuple:
    """The page an HTTP request reaches: no fragment (never sent), host and path in any case, the query
    in any order — as Azure Resource Manager reads them."""
    parts = urlsplit(url.split("#")[0])
    return parts.path.lower(), tuple(sorted((k.lower(), v) for k, v in parse_qsl(parts.query)))


class Http(Faulty):
    """The fake `az`, its pages answered as HTTP reaches them (_key), and every URL it is given kept."""

    def __init__(self, pages: dict, **kw):
        super().__init__(**kw)
        self.pages = {_key(u): body for u, body in pages.items()}

    def __call__(self, args):
        url = args[args.index("--url") + 1] if "--url" in args else ""
        if args[:3] == ["rest", "--method", "get"] and _key(url) in self.pages:
            self.calls.append(args)
            if sum(1 for c in self.calls if "--url" in c and _key(c[c.index("--url") + 1]) == _key(url)) > 20:
                raise RuntimeError("the fake's page read over 20 times: a loop")
            return json.dumps(self.pages[_key(url)])
        return super().__call__(args)


def _reads(az, url) -> int:
    return sum(1 for u in _urls(az) if _key(u) == _key(url))


def test_a_next_page_with_a_fragment_is_refused_never_sent(kill_script):
    """The fragment never reaches Azure: the page it names is the one read already — refused, the
    experiment cut all the same, the next one too."""
    page = _executions("exp-a")
    az = Http({page: {**_statuses("Succeeded"), "nextLink": page + "#again"}},
              experiments={"exp-a": ["Succeeded"], "exp-b": ["Running"]})
    failures, _, _ = _kill(kill_script, az)
    assert not [u for u in _urls(az) if "#" in u]
    assert _cancels(az) == ["exp-a", "exp-b"]
    failed = _failed(failures)
    assert len(failed) == 1 and "exp-a" in failed[0] and "with a fragment" in failed[0]


@pytest.mark.parametrize("again", [
    lambda u: u.replace("/providers/Microsoft.Chaos/", "/providers/microsoft.chaos/"),
    lambda u: u.replace("/resourceGroups/rg-celebrimbor/", "/RESOURCEGROUPS/RG-CELEBRIMBOR/"),
    lambda u: u.replace("api-version=2024-01-01", "API-VERSION=2024-01-01"),
])
def test_one_page_under_another_form_is_a_cycle_never_a_loop(kill_script, again):
    page1 = _executions("exp-a")
    page2 = page1 + "&$skiptoken=2"
    az = Http({page1: {**_statuses("Succeeded"), "nextLink": page2},
               page2: {"value": [], "nextLink": again(page1)}},
              experiments={"exp-a": ["Succeeded"], "exp-b": ["Running"]})
    failures, _, _ = _kill(kill_script, az)
    assert _reads(az, page1) <= 2        # its read, and its read again after the cancel
    assert _cancels(az) == ["exp-a", "exp-b"]
    failed = _failed(failures)
    assert len(failed) == 1 and "exp-a" in failed[0] and "cycle" in failed[0]


def test_a_query_in_another_order_is_the_same_page(kill_script):
    page1 = LISTING
    page2 = f"{BENCH_EXPERIMENTS}?$skiptoken=2&api-version=2024-01-01"
    again = f"{BENCH_EXPERIMENTS}?api-version=2024-01-01&$skiptoken=2"
    az = Http({page1: {"value": [_experiment("exp-a")], "nextLink": page2},
               page2: {"value": [], "nextLink": again}}, experiments={"exp-a": ["Running"]})
    failures, _, _ = _kill(kill_script, az)
    assert _reads(az, page2) == 1 and _cancels(az) == ["exp-a"]
    failed = _failed(failures)
    assert len(failed) == 1 and "cycle" in failed[0]


def _endless(base: str, item):
    """A listing whose every page names a next one, never the same: page n, then n + 1."""
    def fault(args, path):
        url = args[args.index("--url") + 1] if "--url" in args else ""
        if args[:3] != ["rest", "--method", "get"] or url.split("?")[0] != base:
            return None
        n = int(dict(parse_qsl(urlsplit(url).query)).get("$skiptoken", "1"))
        if n > 100:
            raise AssertionError("the fake's listing read over 100 pages")
        return json.dumps({"value": [item] if n == 1 else [], "nextLink": f"{base}{API}&$skiptoken={n + 1}"})
    return fault


def test_executions_without_end_are_read_in_max_pages_then_cut(kill_script):
    base = _executions("exp-a").split("?")[0]
    az = Faulty(_endless(base, {"properties": {"status": "Succeeded"}}),
                experiments={"exp-a": ["Succeeded"], "exp-b": ["Running"]})
    failures, _, _ = _kill(kill_script, az)
    reads = [u for u in _urls(az) if u.split("?")[0] == base]
    assert len(reads) <= 2 * kill_bounds.MAX_PAGES      # its read, its read again: each bounded
    assert _cancels(az) == ["exp-a", "exp-b"]
    failed = _failed(failures)
    assert len(failed) == 1 and "exp-a" in failed[0] and f"more than {kill_bounds.MAX_PAGES} pages" in failed[0]


def test_a_listing_of_experiments_without_end_is_read_in_max_pages(kill_script):
    az = Faulty(_endless(BENCH_EXPERIMENTS, _experiment("exp-a")), experiments={"exp-a": ["Running"]})
    failures, _, said = _kill(kill_script, az)
    assert len([u for u in _urls(az) if u.split("?")[0] == BENCH_EXPERIMENTS]) == kill_bounds.MAX_PAGES
    assert _cancels(az) == ["exp-a"]
    failed = _failed(failures)
    assert len(failed) == 1 and "the bench's experiments not read whole" in failed[0]
    assert "no chaos experiment running on the bench" not in said


# ── An execution without a status to read (M9427) ──────────────────────────────────

ILLEGIBLE = [{"properties": {}}, {"properties": {"status": ""}}, {"properties": {"status": "  "}},
             {"properties": {"status": None}}, {"properties": {"status": False}}, {"properties": {"status": 0}},
             {"properties": "x"}, {}, "x", None, []]


@pytest.mark.parametrize("execution", ILLEGIBLE)
def test_an_execution_without_a_status_before_the_cancel_cuts_it_and_fails(kill_script, execution):
    """Never read as running nor as ended: its experiment cancelled all the same (KIL1 point 3), and the
    step fails naming it."""
    az = Faulty(routes={_executions("exp-a"): {"value": [{"properties": {"status": "Succeeded"}}, execution]}},
                experiments={"exp-a": ["Succeeded"], "exp-b": ["Running"]})
    failures, inflight, said = _kill(kill_script, az)
    assert _cancels(az) == ["exp-a", "exp-b"]
    failed = _failed(failures)
    assert len(failed) == 1 and "exp-a" in failed[0] and "not read whole" in failed[0]
    assert "no chaos experiment running on the bench" not in said
    assert not any("still None" in line or "still False" in line for line in inflight)


@pytest.mark.parametrize("execution", ILLEGIBLE[:6])
def test_an_execution_without_a_status_after_the_cancel_fails_the_step(kill_script, execution):
    reads = []

    def fault(args, path):
        if args[:3] == ["rest", "--method", "get"] and path.endswith("/exp-a/executions"):
            reads.append(path)
            return json.dumps({"value": [execution]}) if len(reads) > 1 else None
        return None
    az = Faulty(fault, experiments={"exp-a": ["Running"]})
    failures, inflight, _ = _kill(kill_script, az)
    assert _cancels(az) == ["exp-a"] and len(reads) == 2
    failed = _failed(failures)
    assert len(failed) == 1 and "exp-a" in failed[0] and "read again" in failed[0]
    assert not any(line.startswith("chaos exp-a: cancelled") for line in inflight)


# ── Nothing written before a cancel; a line not written never stops one (M9431) ──────

class Refusing(list):
    """A collector of the lines in flight that refuses those naming ``word``."""

    def __init__(self, word):
        super().__init__()
        self.word = word

    def append(self, line):
        if self.word in line:
            raise OSError("the collector refused a line")
        super().append(line)


def _steps(kill_script, az, inflight, channel=None):
    channel = channel or FakeChannel([])
    return kill_script.steps("oid-1", VM, subscription=CONTRACT, channel=CHANNEL, run=az, credential=CRED,
                             get=channel.get, put=channel.put, say=lambda line: None, inflight=inflight)


def test_a_line_not_written_never_stops_a_cancel(kill_script):
    """exp-a's executions not read whole: its line refused by the collector — its cancel sent all the
    same, exp-b's too, and the step names what it could not write, apart from what it could not cut."""
    def fault(args, path):
        if args[:3] == ["rest", "--method", "get"] and path.endswith("/exp-a/executions"):
            return kill_bounds.AzError(["rest", "--method", "get"], 1, "(Throttled)")
        return None
    az = Faulty(fault, experiments={"exp-a": ["Running"], "exp-b": ["Running"]})
    inflight = Refusing("exp-a")
    failures = orodruin.kill(*_steps(kill_script, az, inflight)[:3], lambda: None)
    assert _cancels(az) == ["exp-a", "exp-b"] and az.experiments["exp-b"] == ["Cancelled"]
    failed = _failed(failures)
    assert len(failed) == 1 and "what is still in flight not written for exp-a" in failed[0]
    assert "exp-b" not in failed[0]
    assert any(line.startswith("chaos exp-b: cancelled") for line in inflight)


def test_a_cancel_whose_line_is_not_written_is_counted_cut(kill_script):
    """Its executions read running, its cancel accepted, its line refused: cut — named only for its line."""
    az = FakeAz(experiments={"exp-a": ["Running"], "exp-b": ["Running"]})
    inflight = Refusing("chaos exp-a")
    failures = orodruin.kill(*_steps(kill_script, az, inflight)[:3], lambda: None)
    assert _cancels(az) == ["exp-a", "exp-b"]
    failed = _failed(failures)
    assert len(failed) == 1 and "chaos experiments not cut, or not proven cut: what is still in flight not " \
                                "written for exp-a" in failed[0]


def test_a_vm_never_said_down_by_the_cancel_is_said_by_close(kill_script):
    """The cancel's line refused: its VM is not counted said, and close says it may stay down."""
    channel = FakeChannel([_window("run-g", injector="gothmog")])
    az = FakeAz(experiments={"exp-a": ["Running"]})
    inflight = Refusing("chaos exp-a: cancelled")
    *rest, close = _steps(kill_script, az, inflight, channel)
    failures = orodruin.kill(*rest, close)
    assert [f for f in failures if f.startswith("close")] == []
    assert "run-g: the fault may leave vm-celebrimbor-gondolin down — `az vm start` it if the cancelled " \
           "experiment did not bring it back" in inflight


# ── An `az` that does not answer: stopped, its step failed, the next ones run (M9432) ──

def test_an_az_that_does_not_answer_is_stopped(tmp_path, monkeypatch):
    _fake_az(tmp_path, monkeypatch, "exec sleep 5")
    monkeypatch.setattr(kill_bounds, "AZ_TIMEOUT_S", 0.5)
    start = time.monotonic()
    with pytest.raises(kill_bounds.AzTimeout, match=r"az rest --method get … no answer within 0\.5 s: stopped"):
        kill_bounds.az(["rest", "--method", "get", "--url", "https://x"])
    assert time.monotonic() - start < 4


def test_an_experiment_whose_read_does_not_answer_is_cut_and_the_next(kill_script, tmp_path, monkeypatch):
    _fake_az(tmp_path, monkeypatch, "exec sleep 5")
    monkeypatch.setattr(kill_bounds, "AZ_TIMEOUT_S", 0.3)
    plain = FakeAz(experiments={"exp-a": ["Running"], "exp-b": ["Running"]})
    reads = []

    def az(args):
        url = args[args.index("--url") + 1] if "--url" in args else ""
        if args[:3] == ["rest", "--method", "get"] and url.split("?")[0].endswith("/exp-a/executions"):
            reads.append(url)
            if len(reads) == 1:
                return kill_bounds.az(args)     # the fake binary: no answer
        return plain(args)
    failures, _, _ = _kill(kill_script, az)
    assert _cancels(plain) == ["exp-a", "exp-b"]
    failed = _failed(failures)
    assert len(failed) == 1 and "exp-a" in failed[0] and "no answer within 0.3 s" in failed[0]


def test_main_every_az_without_answer_each_step_fails_by_its_name(kill_script, tmp_path, monkeypatch, capsys):
    _fake_az(tmp_path, monkeypatch, "exec sleep 5")
    monkeypatch.setattr(kill_bounds, "AZ_TIMEOUT_S", 0.3)
    start = time.monotonic()
    code, out = _main(kill_script, monkeypatch, capsys)     # its own az: kill_bounds.az
    assert time.monotonic() - start < 4
    assert code == 1
    for step in ("revoke", "cancel", "stop"):
        assert any(line.startswith(f"!! {step}:") and "no answer within 0.3 s" in line
                   for line in out.err.splitlines()), step
    assert "!! close:" in out.err      # the next step runs: here, without a channel, by its own words


# ── KIL2 r1: an `az rest` error as azure-cli writes it — its code read, never its text (M9442, M9443) ──

# azure-cli's own form for `az rest` (as tests/unit/test_bench_users.py fakes it): the HTTP reason, then the
# body — here full of what must never be printed.
REST_404 = ('ERROR: Not Found({"error":{"code":"ResourceNotFound","message":"The Resource \'Microsoft.Logic/'
            f"workflows/la-x' under resource group 'rg-other' of subscription '{FOREIGN_SUB}' was not found; "
            f'{SECRET}"}}}})')
REST_403 = ('ERROR: Forbidden({"error":{"code":"AuthorizationFailed","message":"The client with object id '
            f"'{OBJECT_ID}' has no authorization over scope '/subscriptions/{FOREIGN_SUB}' of tenant "
            f"'{TENANT}'\"}}}})")
REST_UNKNOWN = f'ERROR: Not Found({{"error":{{"code":"Request_{SECRET[4:20]}","message":"{SECRET}"}}}})'
LOGIC = ("/subscriptions/00000000-0000-0000-0000-000000000000/resourceGroups/rg-orodruin/providers"
         "/Microsoft.Logic/workflows/la-orodruin-drill")


def _rest_error(tmp_path, monkeypatch, stderr: str):
    (tmp_path / "rest.txt").write_text(stderr + "\n")
    _fake_az(tmp_path, monkeypatch, 'cat "$(dirname "$0")/rest.txt" >&2\nexit 1')


@pytest.mark.parametrize("stderr, said, code, reason", [
    (REST_404, "az rest --method get … exit 1: (ResourceNotFound)", "ResourceNotFound", "Not Found"),
    (REST_403, "az rest --method get … exit 1: (AuthorizationFailed)", "AuthorizationFailed", "Forbidden"),
    (REST_UNKNOWN, "az rest --method get … exit 1: HTTP Not Found, no Azure error code recognised", None,
     "Not Found"),
])
def test_an_az_rest_error_gives_its_code_and_reason_never_its_text(tmp_path, monkeypatch, stderr, said, code,
                                                                   reason):
    _rest_error(tmp_path, monkeypatch, stderr)
    with pytest.raises(kill_bounds.AzError) as raised:
        kill_bounds.az(["rest", "--method", "get", "--url", f"https://x/subscriptions/{FOREIGN_SUB}"])
    assert str(raised.value) == said
    assert (raised.value.azure_code, raised.value.http_reason) == (code, reason)
    assert _leaks(str(raised.value)) == [] and "Request_" not in str(raised.value)


def test_a_drill_start_gone_is_no_scheduled_start_through_the_kills_az(kill_script, tmp_path, monkeypatch):
    """The regression of KIL2 (r1): the kill gives the drill its own `az`, which copies no text; a Logic App
    gone (a 404 of `az rest`) is still « no scheduled start », never a failure of the kill."""
    _rest_error(tmp_path, monkeypatch, REST_404)
    ops = kill_script.drill_ops
    assert ops.read_autostart(LOGIC, kill_bounds.az) is None
    lines, said = [], {}
    steps = ops.kill_steps(LOGIC, channel=CHANNEL, run=kill_bounds.az, say=lines.append, said=said)
    steps["disable_start"]()
    assert said == {"disable_start": "no scheduled start"}
    assert lines == ["drill: no scheduled start (DRL1c not applied, or gone)"]


@pytest.mark.parametrize("stderr", [REST_403, 'ERROR: Bad Request({"error":{"code":"InvalidRequestContent"}})'])
def test_a_drill_start_unreadable_through_the_kills_az_is_a_failure(kill_script, tmp_path, monkeypatch, stderr):
    _rest_error(tmp_path, monkeypatch, stderr)
    with pytest.raises(kill_bounds.AzError):
        kill_script.drill_ops.read_autostart(LOGIC, kill_bounds.az)


@pytest.mark.parametrize("text", ["az rest … exit 1: Not Found", "ResourceNotFound, said a proxy"])
def test_a_text_that_says_not_found_is_never_read_for_absent(kill_script, text):
    """« Absent » comes from the error's bounded fields alone: a text that says it — an error without them
    — is a failure, never « no scheduled start »."""
    def run(args):
        raise RuntimeError(text)
    with pytest.raises(RuntimeError):
        kill_script.drill_ops.read_autostart(LOGIC, run)


def test_the_drills_own_az_reads_a_404_by_its_fields(kill_script, tmp_path, monkeypatch):
    """drill_ops's own `az` (check, arm, disarm): its message as before, its fields read the same way."""
    _rest_error(tmp_path, monkeypatch, REST_404)
    assert kill_script.drill_ops.read_autostart(LOGIC) is None
    _rest_error(tmp_path, monkeypatch, REST_403)
    with pytest.raises(kill_script.drill_ops.AzFailed):
        kill_script.drill_ops.read_autostart(LOGIC)


# ── KIL2 r1: --ids counted up to the next option, the rest of the line kept ──────────

@pytest.mark.parametrize("args, line", [
    (["vm", "show", "--ids", VM, "--query", "identity.principalId", "-o", "tsv"],
     "az vm show --ids <1 id(s)> --query identity.principalId -o tsv"),
    (["vm", "deallocate", "--ids", VM, "--no-wait"], "az vm deallocate --ids <1 id(s)> --no-wait"),
    (["role", "assignment", "delete", "--ids", f"/x/{OBJECT_ID}", f"/y/{TENANT}"],
     "az role assignment delete --ids <2 id(s)>"),
    (["vm", "show", "--ids", "--query", "x"], "az vm show --ids <0 id(s)> --query x"),
])
def test_ids_are_counted_up_to_the_next_option(args, line):
    said = kill_bounds.trace(args, False, "https://management.azure.com")
    assert said == line and _leaks(said) == []


# ── KIL2 r1: a line that cannot be written never holds an `az` (M9445) ────────────────

def _closed(line):
    raise ValueError("I/O operation on closed file.")


def test_a_closed_stdout_holds_no_az_of_the_kill(kill_script):
    """Every line refused (stdout closed): the revocation, the cancels and the deallocation still go."""
    az = FakeAz(experiments={"exp-a": ["Running"], "exp-b": ["Running"]})
    channel = FakeChannel([])
    steps = kill_script.steps("oid-1", VM, subscription=CONTRACT, channel=CHANNEL, run=az, credential=CRED,
                              get=channel.get, put=channel.put, say=_closed, inflight=[])
    failures = orodruin.kill(*steps[:3], lambda: None)
    assert failures == []
    assert az.assignments[CONTRACT] == [] and _cancels(az) == ["exp-a", "exp-b"]
    assert any(c[:2] == ["vm", "deallocate"] for c in az.calls)


def test_a_closed_stdout_holds_no_az_of_the_stratus_revocation(kill_script):
    calls = []

    def az(args):
        calls.append(args)
        if args[:3] == ["role", "assignment", "list"]:
            return json.dumps([STRATUS_ID] if len(calls) == 1 else [])
        return ""
    kill_script.stratus_revoke_step("oid-s", "sub-stratus-0003", run=az, say=_closed)()
    assert [c[:3] for c in calls] == [["role", "assignment", "list"], ["role", "assignment", "delete"],
                                      ["role", "assignment", "list"]]


# ── KIL2 r1: a window's fields, written in the channel, printed bounded (M9444) ──────

HOSTILE = {"run_id": "run-" + "A" * 40, "injector": "annatar\x1b]0;pwned\x07",
           "experiment": "\x1b[2J\x1b[31mINJECTED\nfake: kill complete" + "x" * 300,
           "targets": [GONDOLIN.lower() + "\x1b[1A\rINJECTED"]}


def test_a_hostile_windows_fields_are_never_printed_raw(kill_script):
    channel = FakeChannel([{**_window("run-h"), **HOSTILE}])
    inflight, said = [], []
    close = kill_script.steps("oid-1", VM, subscription=CONTRACT, channel=CHANNEL, run=FakeAz(),
                              credential=CRED, get=channel.get, put=channel.put, say=said.append,
                              inflight=inflight, now=NOW)[3]
    close()
    assert channel.puts, "the window is closed"
    printed = "\n".join(said + inflight)
    assert "window a window closed (an injector: an experiment)" in said
    assert any(line.startswith("a window (an injector, an experiment): detections on a target are still")
               for line in inflight)
    for bad in ("\x1b", "\x07", "\r", "INJECTED", "pwned", "fake: kill complete", "A" * 24):
        assert bad not in printed, repr(bad)
    assert all("\n" not in line for line in said + inflight)


def test_a_plain_windows_fields_are_said_as_they_are(kill_script):
    lines = kill_script._in_flight(_window("run-g", injector="gothmog"), NOW)
    assert lines[0].startswith("run-g (gothmog, T1136.001 create-local-account): detections on "
                               "vm-celebrimbor-gondolin are still labelled exercise until")


# ── KIL2 r2: « absent » decided by the error's form, never by a text of the answer (M9449–M9452) ──

# A 403 whose message writes « (ResourceNotFound) » — a resource group named so by the operator, which the
# scope of a 403 copies: its outer code is AuthorizationFailed, its reason Forbidden; never « absent ».
REST_403_SAYS_NOT_FOUND = (
    'ERROR: Forbidden({"error":{"code":"AuthorizationFailed","message":"The client with object id '
    f"'{OBJECT_ID}' has no authorization over scope '/subscriptions/{FOREIGN_SUB}/resourceGroups/"
    "rg(ResourceNotFound)/providers/Microsoft.Logic/workflows/la'\"}})")
# A code nested under an outer code not known: not the error's own, never read.
REST_403_NESTED = ('ERROR: Forbidden({"error":{"code":"Request_Unknown","details":[{"code":"ResourceNotFound",'
                   f'"message":"{SECRET}"}}]}}}})')
REST_404_NESTED = REST_403_NESTED.replace("ERROR: Forbidden(", "ERROR: Not Found(")
# The drill's resource group deleted: a real 404 whose code is not ResourceNotFound.
REST_404_GROUP = ('ERROR: Not Found({"error":{"code":"ResourceGroupNotFound","message":"Resource group '
                  "'rg-other' could not be found.\"}})")
# A typed command's form: the code of its prefix, no HTTP reason.
TYPED_404 = ("ERROR: (ResourceNotFound) The Resource 'Microsoft.Logic/workflows/la-x' under resource group "
             "'rg-other' was not found.\nCode: ResourceNotFound\nMessage: The Resource was not found.")
TYPED_403 = (f"ERROR: (AuthorizationFailed) The client '{OBJECT_ID}' has no authorization over scope "
             "'/resourceGroups/rg(ResourceNotFound)'\nCode: AuthorizationFailed")


@pytest.mark.parametrize("stderr, said, absent", [
    (REST_403_SAYS_NOT_FOUND, "az rest --method get … exit 1: (AuthorizationFailed)", False),
    (REST_403_NESTED, "az rest --method get … exit 1: HTTP Forbidden, no Azure error code recognised", False),
    (REST_404_NESTED, "az rest --method get … exit 1: HTTP Not Found, no Azure error code recognised", True),
    (REST_404_GROUP, "az rest --method get … exit 1: (ResourceGroupNotFound)", True),
    (TYPED_404, "az rest --method get … exit 1: (ResourceNotFound)", True),
    # KIL3: the code of its prefix, never a « (Code) » its message writes after it; never absent.
    (TYPED_403, "az rest --method get … exit 1: (AuthorizationFailed)", False),
])
def test_absent_is_decided_by_the_errors_form_never_by_its_message(tmp_path, monkeypatch, stderr, said, absent):
    _rest_error(tmp_path, monkeypatch, stderr)
    with pytest.raises(kill_bounds.AzError) as raised:
        kill_bounds.az(["rest", "--method", "get", "--url", "https://x"])
    assert said is None or str(raised.value) == said
    assert kill_bounds.not_found(raised.value) is absent
    assert _leaks(str(raised.value)) == []


def test_a_403_that_writes_not_found_is_a_failure_of_the_drills_step(kill_script, tmp_path, monkeypatch):
    """The reproduction of the review (r2): the kill said « no scheduled start » and left the start on."""
    _rest_error(tmp_path, monkeypatch, REST_403_SAYS_NOT_FOUND)
    said = {}
    steps = kill_script.drill_ops.kill_steps(LOGIC, channel=CHANNEL, run=kill_bounds.az, say=lambda line: None,
                                             said=said)
    with pytest.raises(kill_bounds.AzError):
        steps["disable_start"]()
    assert said == {}


def test_a_drill_resource_group_gone_is_no_scheduled_start(kill_script, tmp_path, monkeypatch):
    """Only the HTTP reason says it: the branch of not_found that reads it, alone (M9450)."""
    _rest_error(tmp_path, monkeypatch, REST_404_GROUP)
    assert kill_script.drill_ops.read_autostart(LOGIC, kill_bounds.az) is None


def test_a_typed_commands_not_found_is_read_by_its_prefix(kill_script, tmp_path, monkeypatch):
    """Only the code of the prefix says it, no HTTP reason: the typed branch of not_found, alone (M9451)."""
    _rest_error(tmp_path, monkeypatch, TYPED_404)
    assert kill_script.drill_ops.read_autostart(LOGIC, kill_bounds.az) is None
    _rest_error(tmp_path, monkeypatch, TYPED_403)
    with pytest.raises(kill_bounds.AzError):
        kill_script.drill_ops.read_autostart(LOGIC, kill_bounds.az)


# ── KIL2 r2: the Logic App gone between the read and the POST /disable (M9452) ───────────

def _read_then_post(tmp_path, monkeypatch, stderr: str):
    """The GET reads the Logic App; the POST /disable fails with ``stderr``."""
    (tmp_path / "rest.txt").write_text(stderr + "\n")
    _fake_az(tmp_path, monkeypatch, 'case "$*" in\n'
             '  *"--method get"*) echo \'{"properties": {"state": "Enabled"}}\' ;;\n'
             '  *) cat "$(dirname "$0")/rest.txt" >&2; exit 1 ;;\nesac')


def test_a_drill_start_gone_before_its_disable_is_no_scheduled_start(kill_script, tmp_path, monkeypatch):
    _read_then_post(tmp_path, monkeypatch, REST_404)
    lines, said = [], {}
    kill_script.drill_ops.kill_steps(LOGIC, channel=CHANNEL, run=kill_bounds.az, say=lines.append,
                                     said=said)["disable_start"]()
    assert said == {"disable_start": "no scheduled start"}
    assert lines == ["drill: no scheduled start (DRL1c not applied, or gone)"]


def test_a_drill_start_refused_its_disable_is_a_failure(kill_script, tmp_path, monkeypatch):
    _read_then_post(tmp_path, monkeypatch, REST_403)
    said = {}
    with pytest.raises(kill_bounds.AzError):
        kill_script.drill_ops.kill_steps(LOGIC, channel=CHANNEL, run=kill_bounds.az, say=lambda line: None,
                                         said=said)["disable_start"]()
    assert said == {}


# ── KIL2 r2: a role assignment id validated before `--ids` — never an option, never copied (M9453) ──

STRATUS_ID = ("/subscriptions/sub-stratus-0003/providers/Microsoft.Authorization/roleAssignments/"
              "0a1b2c3d-0000-4000-8000-000000000001")
BAD_IDS = ["--debug", f"--query={SECRET}", f"/x/{OBJECT_ID} y", 7]


def test_an_assignment_id_that_is_not_one_is_never_passed_nor_printed(kill_script):
    az = FakeAz()
    good = list(az.assignments[CONTRACT])
    az.assignments[CONTRACT] = [good[0], *BAD_IDS, good[1]]
    failures, inflight, said = _kill(kill_script, az)
    deletes = [c for c in az.calls if c[:3] == ["role", "assignment", "delete"]]
    assert deletes and all(c[c.index("--ids") + 1:] == good for c in deletes)
    assert any("4 role assignment(s) listed by an id that is not one (rank 2, 3, 4, 5 of the contract's "
               "subscription's listing)" in f for f in failures)
    assert "az role assignment delete --subscription <subscription> --ids <2 id(s)>" in said
    printed = "\n".join([*failures, *inflight, *said])
    assert "--debug" not in printed and "--query=" not in printed and _leaks(printed) == []


def test_a_stratus_assignment_id_that_is_not_one_is_never_passed_nor_printed(kill_script):
    calls, said = [], []

    def az(args):
        calls.append(args)
        if args[:3] == ["role", "assignment", "list"]:
            return json.dumps([STRATUS_ID, *BAD_IDS])
        return ""
    with pytest.raises(RuntimeError) as raised:
        kill_script.stratus_revoke_step("oid-s", "sub-stratus-0003", run=az, say=said.append)()
    assert "rank 2, 3, 4, 5 of the listing" in str(raised.value)
    assert [c[c.index("--ids") + 1:] for c in calls if c[:3] == ["role", "assignment", "delete"]] == [[STRATUS_ID]]
    printed = "\n".join([str(raised.value), *said])
    assert "--debug" not in printed and "--query=" not in printed and _leaks(printed) == []


@pytest.mark.parametrize("listing", [{"value": []}, "--debug"])
def test_a_role_assignment_listing_that_is_not_a_list_is_not_read(kill_script, listing):
    def az(args):
        return json.dumps(listing) if args[:3] == ["role", "assignment", "list"] else ""
    with pytest.raises(kill_bounds.Unread):
        kill_script.stratus_revoke_step("oid-s", "sub-stratus-0003", run=az, say=lambda line: None)()
