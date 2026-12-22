import importlib
import importlib.util
import os
import types

import pytest

# DEP7 (#2171): LiteLLM's shipped map of prices, never its online one — set before anything imports litellm.
# From 1.114.2 its import installs the shipped map, then a thread (`litellm-model-cost-map-refresh`) fetches the
# online map and puts it in its place about a second later: over a test's own table (a monkeypatch), and by its
# own native transport, which the network guard below does not see. With this variable LiteLLM starts no thread
# and fetches nothing (litellm/litellm_core_utils/get_model_cost_map.py, `_remote`); its subprocesses inherit it.
# Proved by tests/unit/test_harness_candidates.py (`test_litellm_reads_its_shipped_map_in_the_tests`).
os.environ["LITELLM_LOCAL_MODEL_COST_MAP"] = "True"


def _beside(name: str):
    """A module of this folder, loaded by its path: this conftest is also copied alone, with its
    companions, into a throwaway repository with no package (tests/unit/test_repo_hermetic.py)."""
    spec = importlib.util.spec_from_file_location(f"_conftest_{name}", os.path.join(os.path.dirname(__file__),
                                                                                    f"{name}.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# HY2 (#769): HOME a throwaway folder before any module of the repository is imported — the paths
# they compute at their import (Path.home() / ".glorfindel" / …), a forgotten redirection's, an undone
# monkeypatch's all lie under it (tests/unit/home_sandbox.py). Removed by the process that made it.
home_sandbox = _beside("home_sandbox")
try:
    SANDBOX = home_sandbox.enter()
except home_sandbox.Early as exc:
    raise pytest.UsageError(str(exc)) from None
if SANDBOX.made:
    import atexit
    atexit.register(home_sandbox.leave, SANDBOX)

hypothesis_seed = _beside("hypothesis_seed")
invariant_watchdog = _beside("invariant_watchdog")


def _present(package: str) -> bool:
    """D1: a component's tests also run with the other components absent
    (scripts/component_check.py) — a fixture of an absent one has nothing to redirect."""
    try:
        return importlib.util.find_spec(package) is not None
    except ModuleNotFoundError:   # made absent by the component check
        return False


GLORFINDEL = _present("glorfindel")
CONSOLE = _present("eregion_console")

NICENESS = 10

# SEED1 (#655): the run's Hypothesis seed (tests/unit/hypothesis_seed.py) — drawn for the night and
# the release gate, given by scripts/mutation_check.py to each round, none on a pull request or a push.
_SEED = pytest.StashKey()
# CI13 (#986): a night of the invariant machines (tests/unit/invariant_watchdog.py) — the stderr the
# run began with, where the watchdog writes before the step's bound; None outside a night.
_WATCH_FD = pytest.StashKey()


def _seed_the_run(config) -> None:
    worker = getattr(config, "workerinput", None)
    try:
        seed, drew = hypothesis_seed.resolve(os.environ, (worker or {}).get("testrunuid"))
    except ValueError as exc:
        raise pytest.UsageError(str(exc)) from None
    config.stash[_SEED] = seed
    # CI13: a worker's seed comes as a number; that its controller drew it comes beside it.
    _watch_the_night(config, drew or hypothesis_seed.drawn_upstream(os.environ, seed))
    if seed is None:
        return
    # CI13: said as the run begins, before any test — a step cut by its bound has written it.
    if worker is None:
        print(hypothesis_seed.said(seed), flush=True)
    # A process this run starts (an xdist worker, spawned after this) takes the same seed.
    os.environ[hypothesis_seed.VAR] = str(seed)
    if drew:
        os.environ[hypothesis_seed.DRAWN_VAR] = str(seed)
    if drew and os.environ.get("PYTEST_XDIST_WORKER", "gw0") == "gw0":
        hypothesis_seed.write_summary(seed)


def _watch_the_night(config, drew: bool) -> None:
    config.stash[_WATCH_FD] = None
    try:
        invariant_watchdog.minutes(os.environ, invariant_watchdog.DEFAULT_MINUTES)
    except ValueError as exc:
        raise pytest.UsageError(str(exc)) from None
    if invariant_watchdog.at_night(os.environ, drew):
        try:
            config.stash[_WATCH_FD] = os.dup(2)
        except OSError:   # never a reason to fail the run
            pass


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_call(item):
    """CI13: at night, a test that runs an invariant machine says, before its step's bound, its
    seed, its sequences and where every thread is (tests/unit/invariant_watchdog.py)."""
    fd = item.config.stash.get(_WATCH_FD, None)
    watch = None
    if fd is not None and invariant_watchdog.runs_machine(item):
        watch = invariant_watchdog.Watch(
            fd, item.config.stash.get(_SEED, None),
            invariant_watchdog.minutes(os.environ, getattr(item.module, invariant_watchdog.MODULE_DEFAULT,
                                                           invariant_watchdog.DEFAULT_MINUTES)),
            backstop=invariant_watchdog.backstop_for(item.config), name=item.nodeid)
        watch.arm()
    yield
    if watch is not None:
        watch.disarm()


def pytest_collection_modifyitems(config, items):
    seed = config.stash.get(_SEED, None)
    if seed is not None:
        hypothesis_seed.apply(seed, [getattr(item, "obj", None) for item in items])


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    outcome = yield
    report = outcome.get_result()
    seed = item.config.stash.get(_SEED, None)
    if seed is not None and report.failed and hypothesis_seed.runs_hypothesis(item):
        report.sections.append(("Hypothesis seed (SEED1)", hypothesis_seed.said(seed)))


def pytest_terminal_summary(terminalreporter, config):
    seed = config.stash.get(_SEED, None)
    if seed is not None:
        terminalreporter.write_line(hypothesis_seed.said(seed))


def pytest_configure(config):
    """The suite yields the CPU on a workstation, never in CI. Sub-agents run it side by side
    in their worktrees; at full priority, on 06/11, the WSL starved VS Code until it killed its
    extension host seven times in a day. Raised to NICENESS, never lowered, by every process that
    loads this conftest (it is not an initial conftest: each xdist worker raises itself as it
    collects; xdist's controller, which does not collect, keeps its priority). A CI runner runs one
    suite: it keeps its priority. Called without a config (tests/unit/test_suite_priority.py, the
    priority alone), it seeds nothing."""
    if config is not None:
        _seed_the_run(config)
        config.addinivalue_line("markers", "real_state_queue: the local state's gestures through the signed queue "
                                           "itself, not the loopback (FS1i, tests/unit/state_loopback.py)")
    if os.environ.get("CI") or not hasattr(os, "nice"):
        return
    try:
        current = os.nice(0)
        if current < NICENESS:
            os.nice(NICENESS - current)
    except OSError:   # never a reason to fail the run
        pass


@pytest.fixture(autouse=True)
def fake_anthropic_key(monkeypatch):
    """Ensure ANTHROPIC_API_KEY is set in all unit tests — actual calls are mocked.
    The operator's AZURE_SUBSCRIPTION_ID is removed: the subscription guard would
    otherwise refuse the tests' "/subscriptions/s/..." ids on a configured machine."""
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-test-fake")
    monkeypatch.delenv("AZURE_SUBSCRIPTION_ID", raising=False)
    # CAN2: the GUIDs a client rule takes from the watch's environment (EREGION_RULE_…, `env_guids`)
    # never come from the developer's shell — a test sets the one it reads.
    for name in [n for n in os.environ if n.startswith("EREGION_RULE_")]:
        monkeypatch.delenv(name)
    # MID1: the tenant's « Managed Service Identity » principal, which Entra's adapter reads from the
    # watch's environment — never the developer's shell; a test sets it itself.
    monkeypatch.delenv("EREGION_ENTRA_MSI_ACTOR_ID", raising=False)
    # SLF2: Orodruin's identity, which the watch reads to set its writes in the exercise channel aside.
    monkeypatch.delenv("EREGION_ORODRUIN_PRINCIPAL_ID", raising=False)
    # WHO2: the injectors' identities (glorfindel/injector_identity.py), whose operations alone make an
    # exercise of the control plane — never the developer's shell; a test sets them itself.
    monkeypatch.delenv("EREGION_INJECTOR_OBJECT_ID", raising=False)
    # WSUB1: the Stratus engine's dedicated subscription, its identities and the subscriptions never the dedicated
    # one (glorfindel/engine_exercise.py) — never the developer's shell; a test sets them itself.
    for name in ("EREGION_STRATUS_SUBSCRIPTION", "EREGION_STRATUS_OBJECT_ID", "EREGION_STRATUS_CLIENT_ID",
                 "EREGION_PROTECTED_SUBSCRIPTIONS"):
        monkeypatch.delenv(name, raising=False)
    # FS1d: the console's and the bot's principals (GLORFINDEL_SERVICE_PRINCIPALS), which the watch reads for its
    # marks and never_target — never the developer's shell; a test sets them itself.
    monkeypatch.delenv("GLORFINDEL_SERVICE_PRINCIPALS", raising=False)
    # WHO6: the principals that restore (GLORFINDEL_RESTORE_PRINCIPALS), which the watch reads for the neutralization
    # and to name a card's caller — never the developer's shell; a test sets them itself.
    monkeypatch.delenv("GLORFINDEL_RESTORE_PRINCIPALS", raising=False)
    # MEM2: the memory's switch (GLORFINDEL_MEMORY) never comes from the developer's shell — off, today's
    # memory; a test that wants the memory by keys sets it, or passes `mode`.
    monkeypatch.delenv("GLORFINDEL_MEMORY", raising=False)
    # SEC2d: the switch of the lateral movement (GLORFINDEL_LATERAL) never comes from the developer's shell —
    # off, the shipped rule and the model's message as today; a test that wants it on sets it.
    monkeypatch.delenv("GLORFINDEL_LATERAL", raising=False)
    # ENQ5b: the enquiry's switch (GLORFINDEL_ENQUIRY) and its T, N never come from the developer's shell —
    # `fixed`, today's enquiry and decision; a test that wants the loop sets it.
    for name in ("GLORFINDEL_ENQUIRY", "GLORFINDEL_ENQUIRY_T_S", "GLORFINDEL_ENQUIRY_N", "GLORFINDEL_ENQUIRY_LEARNED"):
        monkeypatch.delenv(name, raising=False)


# CERT1 (#1513): a test replaces a name of a provider's SDK, never creates one. `raising=False` on
# azure.identity once created a ClientCertificateCredential the SDK has never had — the code imported
# it, the test passed, the executor's identity by certificate could not be built.
SDK_PACKAGES = ("azure", "msal", "boto3", "botocore", "google", "googleapiclient")


def created_on_the_sdk(target, name) -> str | None:
    """The `module.name` of an SDK a monkeypatch.setattr would create instead of replacing, or None."""
    if isinstance(target, str):                         # setattr("azure.identity.Name", value)
        path, _, name = target.rpartition(".")
        try:
            target = importlib.import_module(path)
        except ImportError:
            return None
    if (isinstance(target, types.ModuleType) and target.__name__.split(".")[0] in SDK_PACKAGES
            and isinstance(name, str) and not hasattr(target, name)):
        return f"{target.__name__}.{name}"
    return None


@pytest.fixture(autouse=True)
def sdk_names_replaced_never_created(monkeypatch):
    """CERT1: `monkeypatch.setattr` refuses a name an SDK's module does not have — raising=False or not."""
    setattr_ = monkeypatch.setattr

    def guarded(target, name, *args, **kwargs):
        created = created_on_the_sdk(target, name)
        if created:
            raise AttributeError(f"{created} does not exist in the SDK: a test replaces a name, never creates "
                                 "one (CERT1)")
        return setattr_(target, name, *args, **kwargs)
    monkeypatch.setattr = guarded                       # this test's monkeypatch alone


# MSK2 (#762): what would post for real if the developer's shell (direnv) exported it — Glorfindel's
# webhook and bot (vm_notices.say, escalations._notify, post_webhook), the workshop's Discord
# (scripts/notify_discord.py, agents_discord.py). A test that needs one sets it itself.
ALERTING_ENV = ("GLORFINDEL_WEBHOOK_URL", "DISCORD_BOT_TOKEN", "DISCORD_CHANNEL_ID", "GLORFINDEL_DISCORD_BOT")
ALERTING_PREFIX = "EREGION_DISCORD_"


def drop_alerting_env(monkeypatch, tmp_path) -> None:
    """Remove every variable a test could post with; the workshop's Discord file is one that does
    not exist (unset, it would be the operator's ~/.config/eregion/discord.env)."""
    for name in ALERTING_ENV:
        monkeypatch.delenv(name, raising=False)
    for name in [n for n in os.environ if n.startswith(ALERTING_PREFIX)]:
        monkeypatch.delenv(name)
    monkeypatch.setenv(ALERTING_PREFIX + "ENV", str(tmp_path / "no-discord.env"))


@pytest.fixture(autouse=True)
def no_alerting_env(tmp_path, monkeypatch):
    """No webhook, no bot, from the developer's environment (MSK2): `drop_alerting_env`."""
    drop_alerting_env(monkeypatch, tmp_path)


@pytest.fixture(autouse=True)
def hermetic_orodruin(tmp_path, monkeypatch):
    """Orodruin's contract (O1) without Azure or the network: its readers report a
    contract that holds — check() and the gate still run — and the audit journal goes
    to tmp. test_orodruin.py swaps in readers that fail."""
    import eregion_core.orodruin as orodruin
    monkeypatch.setattr(orodruin, "READERS", {
        "identity": lambda: [],
        "graph": lambda: [],
        "network": lambda: [],
        "cap": lambda: ([], {"max_injections": 20, "max_run_s": 3600}),
    })
    monkeypatch.setenv(orodruin.AUDIT_ENV, str(tmp_path / "orodruin-audit.jsonl"))
    # Orodruin's one lock (R-10) in tmp, never the repository's runs/; no descriptor handed down.
    monkeypatch.setenv("EREGION_RUN_LOCK", str(tmp_path / "orodruin-run.lock"))
    monkeypatch.delenv("EREGION_RUN_LOCK_FD", raising=False)
    # No exercise channel, no return channel (#159): nothing reaches Azure Storage.
    monkeypatch.delenv("EREGION_EXERCISE_CHANNEL", raising=False)
    monkeypatch.delenv("EREGION_WATCH_CHANNEL", raising=False)
    # SEC17 (N-15): nor the scopes that declare the channels' account (Orodruin's).
    monkeypatch.delenv("EREGION_CHANNEL_SCOPE", raising=False)
    monkeypatch.delenv("EREGION_WATCH_CHANNEL_SCOPE", raising=False)
    # DG-b: the console's requests in tmp, never ~/.eregion/console/requests.
    monkeypatch.setenv("EREGION_REQUESTS_DIR", str(tmp_path / "console-requests"))
    # DG-d: the instance's drills in tmp, never ~/.eregion/console/drills.
    monkeypatch.setenv("EREGION_DRILLS_DIR", str(tmp_path / "console-drills"))
    # IA0's index (analysis/campaign_report.py) in tmp, never ~/.eregion/analysis (#167).
    monkeypatch.setenv("EREGION_ANALYSIS_INDEX", str(tmp_path / "analysis-index"))
    # Its model's bound at the default, whatever the operator set in .envrc.
    monkeypatch.delenv("EREGION_ANALYSIS_TIMEOUT_S", raising=False)
    # PRT3b: the planner's journal of its calls in tmp, never the repository's runs/annatar; the watches'
    # journal beside their count (in tmp), the real's part of the minute at its default.
    monkeypatch.setenv("EREGION_MODEL_SPEND_ROOT", str(tmp_path / "model-spend-runs"))
    monkeypatch.delenv("GLORFINDEL_MODEL_JOURNAL_DIR", raising=False)
    monkeypatch.delenv("GLORFINDEL_MODEL_REAL_CALLS_PER_MIN", raising=False)
    monkeypatch.delenv("GLORFINDEL_MODEL_CALLS_PER_MIN", raising=False)


@pytest.fixture(autouse=True)
def live_glorfindel_watch(monkeypatch):
    """V1 (#214): Annatar and Gothmog refuse to run without a live Glorfindel watch. Here the
    gate's readers see one — a heartbeat written just now, no channel — so the injectors'
    tests run as before; tests/unit/test_watch_gate.py swaps in readers that see none. The
    wait for a detection keeps reading the real local file (watch_gate.local_beat)."""
    from datetime import datetime, timezone

    import eregion_core.watch_gate as gate
    # SEC5 (N-03): a watch of this injector's subscription — the same perimeter on both sides.
    scope = gate.perimeter("00000000-0000-0000-0000-000000000000")
    monkeypatch.setattr(gate, "READERS", {
        "channel": lambda: None,
        "local": lambda: gate.Beat(gate.LOCAL, datetime.now(timezone.utc), perimeter=scope),
        "own": lambda: scope,
        # SEC19: signed by the key pinned (tests/unit/test_watch_key.py checks the real proof).
        "proof": lambda body, record=True: "",
    })


@pytest.fixture(autouse=True)
def isolated_watch_key(tmp_path, monkeypatch):
    """SEC19 (N-03): the watch's key drawn in tmp, never ~/.eregion/watch-key; the counters an
    injector keeps in tmp, never runs/orodruin; no key pinned from the operator's environment."""
    import eregion_core.watch_key as watch_key
    monkeypatch.setattr(watch_key, "KEY_DIR", tmp_path / "watch-key")
    monkeypatch.setattr(watch_key, "SEEN_FILE", tmp_path / "watch_seen.json")
    monkeypatch.delenv(watch_key.KEY_ENV, raising=False)
    # FS1a: the services' keys of the action queue and the watch's register of nonces in tmp, never
    # ~/.eregion/console, ~/.eregion/bot nor ~/.eregion/watch-queue; no key pinned from the operator's.
    import eregion_core.action_queue as action_queue
    monkeypatch.setattr(action_queue, "KEY_ROOT", tmp_path / "service-keys")
    monkeypatch.setattr(action_queue, "QUEUE_DIR", tmp_path / "watch-queue")
    monkeypatch.delenv(action_queue.KEYS_ENV, raising=False)
    # FS1b, FSD1: the queue off — « 0 » — never the developer's shell's EREGION_ACTION_QUEUE. The queue is the
    # default since FSD1: the tests of the queue turn it on, and those of the default clear the variable
    # (test_action_queue.py, ``test_fsd1_*``). FS1e (#1599): « 0 » keeps no direct call — the console and the
    # bot refuse every gesture then; a test of a gesture turns the queue on (``queue_on``, test_action_queue_async.py).
    monkeypatch.setenv(action_queue.FLAG_ENV, action_queue.FLAG_OFF)
    # IR1cd: identity's register of nonces in tmp, never ~/.eregion/identity; its switch off, as by default.
    import eregion_core.identity_queue as identity_queue
    monkeypatch.setattr(identity_queue, "EXECUTOR_DIR", tmp_path / "identity-executor")
    monkeypatch.delenv(identity_queue.FLAG_ENV, raising=False)
    # FS1g: the restore executor's key, register and lock in tmp, never ~/.eregion/restore-executor;
    # its key never pinned from the operator's environment.
    import eregion_core.restore_queue as restore_queue
    monkeypatch.setattr(restore_queue, "EXECUTOR_DIR", tmp_path / "restore-executor")
    monkeypatch.delenv(restore_queue.KEY_ENV, raising=False)
    monkeypatch.delenv(restore_queue.FLAG_ENV, raising=False)      # the restore's own flag, off
    # IR1ch: the operator's key in tmp, never ~/.eregion/operator; never pinned from the operator's environment;
    # its passphrase's derivation at a few rounds (a key drawn by a test is a test's).
    import eregion_core.identity_operator as identity_operator
    import eregion_core.operator_key as operator_key
    monkeypatch.setattr(operator_key, "KEY_DIR", tmp_path / "operator-key")
    monkeypatch.setattr(operator_key, "KDF_ROUNDS", 2)
    monkeypatch.delenv(identity_operator.KEY_ENV, raising=False)


@pytest.fixture
def signed_channel(monkeypatch):
    """SEC21 (#530): the watch's key — a fixed seed, never a real key — pinned for this injector
    (``EREGION_WATCH_KEY``); ``sign(record, run_id)`` gives ``(signal, body)`` as the watch files
    it on the return channel, ``detections/<run_id>/<signal>.json``, signed under its domain."""
    from types import SimpleNamespace

    import eregion_core.watch_key as watch_key
    signer = watch_key.Signer(bytes(range(32)))
    monkeypatch.setenv(watch_key.KEY_ENV, watch_key.public_text(signer.public))

    def sign(record: dict, run_id: str = "rid", n: int = 0) -> tuple[str, dict]:
        sid = str(record.get("signal_id") or f"rule-t1136-001-v1-{n:08x}")
        return sid, watch_key.sign_detection({**record, "signal_id": sid, "exercise_run": run_id}, signer)
    return SimpleNamespace(signer=signer, sign=sign)


@pytest.fixture(autouse=True)
def isolated_escalations_store(tmp_path, monkeypatch):
    """Redirect escalations._STORE to a temp file.

    Prevents test runs from writing pending escalations to ~/.glorfindel/,
    which the Discord bot would then pick up as real incidents.
    """
    if _present("analysis"):
        # BL1: the campaign report reads the cards (an isolation that did not hold) from the
        # same store, never the operator's ~/.glorfindel.
        import analysis.containment as containment
        monkeypatch.setattr(containment, "_cards_file", lambda: tmp_path / "escalations.jsonl")
    if not GLORFINDEL:
        return
    import glorfindel.escalations as esc_module
    monkeypatch.setattr(esc_module, "_STORE", tmp_path / "escalations.jsonl")
    # FS1a: the signer of the proposals the watch command installs never outlives its test.
    monkeypatch.setattr(esc_module, "_PROPOSER", None)
    # SEC-B: nor what it remembers having signed.
    monkeypatch.setattr(esc_module, "_SIGNED", {})
    # SEC-M: nor what the last read refused, nor the refusals already said — a refusal said in one
    # test would otherwise be silent in the next one on the same worker.
    monkeypatch.setattr(esc_module, "_REFUSED", {"why": ""})
    monkeypatch.setattr(esc_module, "_REFUSAL_SAID", set())
    # FS1i: nor the register of the cards it wrote (off: every card folds, as outside the watch).
    import glorfindel.own_cards as own_cards_module
    monkeypatch.setattr(own_cards_module, "_ON", False)
    monkeypatch.setattr(own_cards_module, "_IDS", {})
    # JUG2c: nor the queue it serves — a notice queued in a test starts no pass of its own.
    import glorfindel.vm_notices as notices_module
    monkeypatch.setattr(notices_module, "_SERVED", False)
    # SEC-M: nor the refusals of its store already said.
    monkeypatch.setattr(notices_module, "_REFUSAL_SAID", set())


@pytest.fixture(autouse=True)
def isolated_rule_status(tmp_path, monkeypatch):
    """Redirect rule_status.json to a temp file — avoids root-owned Docker file."""
    if not GLORFINDEL:
        return
    import glorfindel.detection_rules as dr_module
    monkeypatch.setattr(dr_module, "_STATUS_FILE", tmp_path / "rule_status.json")


@pytest.fixture(autouse=True)
def fresh_read_budgets(monkeypatch):
    """DOS4 : les budgets de lecture sont des objets uniques du module. La minute qu'un test a dépensée
    restait dépensée pour le suivant, dans le même processus : la lecture de la fraîcheur des journaux
    (LOGF1) était alors remise, et son test échouait selon l'ordre (py3.11, 25/11). Un budget neuf par test."""
    if not GLORFINDEL:
        return
    import glorfindel.read_budget as rb
    for name in ("LOG_ANALYTICS", "ARM", "PROMETHEUS"):
        b = getattr(rb, name)
        monkeypatch.setattr(rb, name, rb.ReadBudget(b.service, b.env, b.default, floor=b.floor))


@pytest.fixture(autouse=True)
def stop_rule_pollers(isolated_rule_status):
    """Stop every RulePoller a test started BEFORE the status file redirection is
    undone (this fixture's teardown runs first): a poll thread outlived its test and
    wrote the operator's real ~/.glorfindel/rule_status.json (sixth review, S5)."""
    yield
    if not GLORFINDEL:
        return
    import glorfindel.detection_rules as dr_module
    for poller in list(dr_module.RulePoller._live):
        poller.stop(join_s=2.0)


def pytest_unconfigure(config):
    """HY2: the throwaway HOME removed at the end of the session, by the process that made it."""
    home_sandbox.leave(SANDBOX)


REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
# What a test run may leave in the repository: the caches of Python, pytest and Hypothesis
# (ignored by git, or by their own .gitignore). Anything else is a test writing where it must not.
CACHES = frozenset({"__pycache__", ".pytest_cache", ".hypothesis", ".hypothesis-invariants",
                    ".ruff_cache", ".coverage"})
_WRITE_FLAGS = os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_APPEND | os.O_TRUNC
# The audit events of a write other than `open`: the positions of the paths written, then of the
# dir_fd arguments (-1 when there is none). A path relative to a dir_fd cannot be placed: skipped.
_WRITE_EVENTS = {
    "os.mkdir": ((0,), (2,)),
    "os.rmdir": ((0,), (1,)),
    "os.remove": ((0,), (1,)),              # os.unlink too
    "os.rename": ((0, 1), (2, 3)),          # os.replace, shutil.move on one file system
    "os.symlink": ((1,), (2,)),
    "os.link": ((1,), (2, 3)),
    "os.utime": ((0,), (3,)),               # Path.touch() on a file that exists
    "os.truncate": ((0,), ()),
    "shutil.rmtree": ((0,), ()),            # it then removes by dir_fd, which is not placed
    "sqlite3.connect": ((0,), ()),          # it may create the file
}
_writes_in_the_repo: list[tuple[str, str]] = []
# HY2: the operator's ~/.glorfindel — as given and resolved —, its photograph at the conftest's
# import, and the writes the test process makes there.
_STORE_ROOTS = home_sandbox.roots_of(SANDBOX.store)
_store_before: dict = {}
_store_existed = [False]
_writes_in_the_store: list[tuple[str, str]] = []
_store_watching = [False]
_store_checked = [False]
_watching = [False]
_before: set[str] = set()
_checked = [False]


def _in_the_repo(path) -> str | None:
    """The path relative to the repository, if a test would write there (caches aside)."""
    if isinstance(path, int) or path is None:
        return None
    full = os.path.abspath(os.fsdecode(path))
    if not full.startswith(REPO + os.sep):
        return None
    rel = full[len(REPO) + 1:]
    parts = rel.split(os.sep)
    if CACHES & set(parts) or parts[0].startswith(".coverage"):
        return None
    return rel


def _written(event, args) -> list:
    """The paths an audit event writes (created, changed, renamed or removed), as given."""
    if event == "open":
        path, mode, flags = args
        writes = any(c in mode for c in "wax+") if isinstance(mode, str) else bool((flags or 0) & _WRITE_FLAGS)
        return [path] if writes else []
    if event not in _WRITE_EVENTS:
        return []
    paths, dir_fds = _WRITE_EVENTS[event]
    if any(args[i] not in (None, -1) for i in dir_fds if i < len(args)):
        return []
    if event == "sqlite3.connect":
        db = args[0]
        if isinstance(db, (str, bytes, os.PathLike)):
            db = os.fsdecode(db)
            if db.startswith("file:"):
                db = db[5:].split("?")[0]
            return [] if db in ("", ":memory:") else [db]
        return []
    return [args[i] for i in paths if i < len(args)]


def _audit(event, args):
    """HY1: the writes the test process makes inside the repository, as they happen, with the
    test that made them. Python's audit hook sees them whatever the code (open, pathlib,
    os, shutil, sqlite3), relative paths included."""
    if not (_watching[0] or _store_watching[0]):
        return
    for path in _written(event, args):
        if _store_watching[0]:   # HY2: the operator's ~/.glorfindel, wherever the suite runs
            mine = home_sandbox.inside(path, _STORE_ROOTS)
            if mine is not None:
                _writes_in_the_store.append((mine, os.environ.get("PYTEST_CURRENT_TEST", "outside a test").split(" (")[0]))
        if not _watching[0]:
            continue
        rel = _in_the_repo(path)
        if rel is not None:
            _writes_in_the_repo.append((rel, os.environ.get("PYTEST_CURRENT_TEST", "outside a test").split(" (")[0]))


def _ignored_by_git(name: str) -> bool | None:
    """True/False as git sees it; None without git or outside a repository (a mutant's copy)."""
    import subprocess
    try:
        proc = subprocess.run(["git", "-C", REPO, "check-ignore", "-q", "--", name],
                              capture_output=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return None
    return {0: True, 1: False}.get(proc.returncode)


def _arm():
    import sys
    if not getattr(sys, "_eregion_repo_audit", False):   # one hook per interpreter, never removed
        sys.addaudithook(_audit)
        sys._eregion_repo_audit = True
    _before.clear()
    _before.update(os.listdir(REPO))
    _writes_in_the_repo.clear()
    _checked[0] = False
    _watching[0] = True


def _what_was_written() -> str | None:
    """Stops the watch; what the run wrote in the repository, or None."""
    _watching[0] = False
    _checked[0] = True
    new = sorted(set(os.listdir(REPO)) - _before)
    left = [n for n in new if n == "runs" or (n not in CACHES and _ignored_by_git(n) is not True)]
    found = sorted({f"{rel} ({test})" for rel, test in _writes_in_the_repo})
    if not (found or left):
        return None
    return ("the test suite wrote in the repository's folder: "
            + "; ".join(found + [f"{n} (new at the root)" for n in left]))


def _arm_store():
    """HY2: the operator's ~/.glorfindel photographed (names, sizes, dates), its writes watched."""
    shot = home_sandbox.photograph(SANDBOX.store)
    _store_existed[0] = shot is not None
    _store_before.clear()
    _store_before.update(shot or {})
    _writes_in_the_store.clear()
    _store_checked[0] = False
    _store_watching[0] = True


def _what_the_store_shows() -> tuple[str | None, str | None]:
    """Stops the watch of the operator's ~/.glorfindel: (what fails the run, what is only said)."""
    _store_watching[0] = False
    _store_checked[0] = True
    store = SANDBOX.store
    after = home_sandbox.photograph(store)
    seen = sorted({f"{rel} ({test})" for rel, test in _writes_in_the_store})
    if seen:
        return f"the test suite wrote in the operator's {store}: " + "; ".join(seen), None
    if not _store_existed[0]:
        if after is not None:
            return f"the test suite wrote outside its sandbox: {sorted(after)}", None
        return None, None
    changed = home_sandbox.changes(_store_before, after)
    if not changed:
        return None, None
    if home_sandbox.a_glorfindel_lives(_store_before, after):
        return None, (f"{store} changed while the suite ran, and a Glorfindel of this workstation "
                      "writes there (a heartbeat moved): not a verdict — " + "; ".join(changed))
    return (f"the test suite changed the operator's {store} (no Glorfindel of this workstation "
            "wrote there: its heartbeats did not move): " + "; ".join(changed)), None


# Armed when this conftest is imported, before pytest imports a test module: what a module
# writes at collection is seen too.
_arm()
_arm_store()
# SDK1b's review (#1017): the test process does not leave the machine, a module's import included — a
# client built on its own transport fails instead of reaching Azure (tests/unit/network_guard.py; a
# subprocess that does not load this conftest is not held).
network_guard = _beside("network_guard")
network_guard.install()


@pytest.fixture(scope="session", autouse=True)
def nothing_written_in_the_operators_store():
    """HY2 (#769): no test writes in the operator's real ~/.glorfindel — even where it exists, the
    workstation's own Glorfindel writing there. HOME is a throwaway folder (home_sandbox.py): a
    write there now takes a path computed from the real HOME (a module's constant computed before
    this conftest, a path written in full, `EREGION_TEST_REAL_HOME` read). Two checks, from this
    conftest's import to the end of the session:

    - in the test process (each xdist worker its own), every write under the real ~/.glorfindel
      as HY1's audit sees one (_audit: the same events, the same blind spots — a C library's
      writes once a file is open, a path relative to a dir_fd): fails the run, the file and the
      test said. What a live watch or bot writes is never seen: only this process's writes are;
    - the photograph of the folder (names, sizes, dates — never a content) before and after,
      whatever wrote it (a subprocess of a test too): where the folder did not exist (CI), a
      folder there at the end fails the run (HY1's check, kept); where it did, a file created,
      changed or removed fails the run when none of a live Glorfindel's heartbeats moved
      (home_sandbox.HEARTBEATS: the watch's, its copy for the injectors, the bot's), and is only
      said (a warning) when one did.

    The choice, and its limit: a live Glorfindel is told by its heartbeats, rewritten every few
    seconds. While one runs, a subprocess's write is said, not failed (a photograph cannot tell
    who wrote). A hand on the workstation while the suite runs (`glorfindel unblock`), or the
    watch writing another file in a session too short for a heartbeat to move, fails it wrongly;
    another session's suite that writes there fails this one too. Where no test ran,
    pytest_sessionfinish checks instead."""
    yield
    failed, said = _what_the_store_shows()
    if said:
        import warnings
        warnings.warn(pytest.PytestWarning(said))
    if failed:
        pytest.fail(failed)


@pytest.fixture(scope="session", autouse=True)
def nothing_written_in_the_repository():
    """HY1: no test writes in the repository's folder. A test that called store_cycle left
    runs/run001_debug.jsonl at the root (it writes Path("runs") relative to the current
    folder); nothing said so. Two checks, from this conftest's import (collection included) to
    the end of the session, failing the run:

    - in the test process, the writes under the repository, caches aside (_audit) — this holds
      even where runs/ already exists (an operator's checkout, the watch writing there).
      Seen: a file opened for writing (open, pathlib, os.open, shutil's copies), a folder made
      or removed, a file removed, renamed or replaced (os.replace, shutil.move), a link made
      (os.symlink, os.link), its times or size changed (Path.touch on a file that exists,
      os.utime, os.truncate), shutil.rmtree, sqlite3.connect.
      NOT seen: what a C library writes once a file is open (sqlite's pages, a write through
      a file descriptor, mmap); ChromaDB 1.x's store (written by its Rust core, no audit
      event); a path given relative to a dir_fd, or as a descriptor; any
      write by a subprocess below the root.
    - at the root, whatever wrote it (a subprocess too): a runs/ that was not there before, or
      any new entry git does not ignore.

    Known limits:
    - in the main checkout, another process that creates an entry git does not ignore at the
      root while the suite runs (another session, an editor) fails the run wrongly;
    - a TMPDIR or a --basetemp inside the repository makes every tmp_path a write there;
    - os.makedirs(exist_ok=True) on a folder that exists counts as a write (Python raises the
      event before the folder is found), as does os.remove of a file that is not there;
    - only tests/unit/ is guarded (this conftest); tests/integration/ is not;
    - a repository opened through a symbolic link: paths are compared as given, not resolved,
      so a write through the link's other name is not seen.

    Where no test ran (all deselected), pytest_sessionfinish checks instead."""
    yield
    found = _what_was_written()
    if found:
        pytest.fail(found)


def _chroma_model_script():
    """scripts/chroma_model.py (CI8, FLK1), loaded by its path: None where it is not (this conftest
    copied alone into a throwaway repository, tests/unit/test_repo_hermetic.py)."""
    path = os.path.join(REPO, "scripts", "chroma_model.py")
    if not os.path.isfile(path):
        return None
    spec = importlib.util.spec_from_file_location("_conftest_chroma_model", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="session", autouse=True)
def chroma_model():
    """FLK1 (#723): ChromaDB's embedding model, fetched by one process at a time. Without it, on
    11/11, in `pytest -n 4` with a throwaway HOME, two workers fetched it into one ~/.cache/chroma
    at once (test_agent_nodes.py's real CycleMemory, test_containment.py's campaign report and its
    index); ChromaDB removes an archive whose SHA-256 does not match, the other's half-written one
    included, and test_containment.py failed (FileNotFoundError on onnx.tar.gz). In each process,
    xdist's workers included, `lock_downloads` wraps ChromaDB's own check-then-fetch in a file lock
    beside the model, when ChromaDB is imported: lazily — a session that never embeds a text
    fetches nothing (the CI jobs without the model's cache, a local run of a few files); the first
    process that needs it fetches it, the others wait, then find it there. Nothing to do without
    chromadb (D1: a component's tests without Glorfindel's dependencies). A lock that cannot be
    taken, or a ChromaDB without the method, is said (a warning), never a verdict."""
    script = _chroma_model_script() if _present("chromadb") else None
    if script is None:
        return None
    import warnings
    return script.lock_downloads(say=lambda text: warnings.warn(pytest.PytestWarning(text)))


@pytest.hookimpl(trylast=True)
def pytest_sessionfinish(session, exitstatus):
    if not _store_checked[0]:   # HY2: no test ran, the store's fixture did not
        _fail_the_session(session, _what_the_store_shows()[0])
    if _checked[0]:
        return
    found = _what_was_written()
    _fail_the_session(session, found)


def _fail_the_session(session, found: str | None) -> None:
    if found:
        reporter = session.config.pluginmanager.get_plugin("terminalreporter")
        if reporter is not None:
            reporter.write_line(found, red=True)
        if session.exitstatus in (pytest.ExitCode.OK, pytest.ExitCode.NO_TESTS_COLLECTED):
            session.exitstatus = pytest.ExitCode.TESTS_FAILED


@pytest.fixture(autouse=True)
def isolated_posture_state(tmp_path, monkeypatch):
    """Redirect posture_state.json to a temp file."""
    if not GLORFINDEL:
        return
    import glorfindel.posture as posture_module
    monkeypatch.setattr(posture_module, "_STATE_FILE", tmp_path / "posture_state.json")


@pytest.fixture(autouse=True)
def isolated_glorfindel_home(tmp_path, monkeypatch):
    """Redirect EVERY ~/.glorfindel path a test can write through to tmp_path.

    The three fixtures above covered escalations, rule status and posture only;
    `jobs._RECOVERY_DIR` was missed and test_jobs wrote a real
    ~/.glorfindel/recovery/vm.json on the developer's machine (found 2026-09 — the
    War Room and the LLM prompt read that directory). One fixture for all the others,
    so "0 écriture dans ~/.glorfindel" holds by construction.
    """
    if not GLORFINDEL:
        return
    home = tmp_path / "glorfindel-home"
    import glorfindel.actions as actions
    import glorfindel.jobs as jobs
    import glorfindel.proposed_rules as proposed_rules
    import glorfindel.discovery as discovery
    import glorfindel.readiness as readiness
    from glorfindel.incidents import IncidentRegistry

    monkeypatch.setattr(actions, "_ISOLATION_STATE_DIR", home / "isolation")
    monkeypatch.setattr(actions, "_BLOCK_STATE_DIR", home / "blocks")
    monkeypatch.setattr(jobs, "_JOBS_DIR", home / "active_jobs")
    monkeypatch.setattr(jobs, "_RECOVERY_DIR", home / "recovery")
    monkeypatch.setattr(proposed_rules, "_STORE", home / "proposed_rules.jsonl")
    # P1: the client's layer of detection rules (approved rules land there).
    import glorfindel.detection_rules as detection_rules
    monkeypatch.setattr(detection_rules, "_CLIENT_RULES_FILE", home / "client_rules.yaml")
    # ADM1: the journal of the administrators' expected sudo.
    import glorfindel.expected_sudo as expected_sudo
    monkeypatch.setattr(expected_sudo, "_JOURNAL", home / "expected_sudo.jsonl")
    monkeypatch.setattr(discovery, "_CACHE_FILE", home / "discovered_assets.json")
    # SEC2b: the client's network, in the watch's own directory of runs/ — never under ~/.glorfindel.
    import glorfindel.client_network as client_network
    monkeypatch.setattr(client_network, "_STORE",
                        tmp_path.joinpath("runs", "glorfindel", *client_network.STORE_PARTS))
    # CFG3: the view « Relaxed », in the watch's own directory of runs/ — never in the checkout.
    import glorfindel.relaxed as relaxed
    monkeypatch.setattr(relaxed, "_STORE", tmp_path.joinpath("runs", "glorfindel", *relaxed.STORE_PARTS))
    monkeypatch.setattr(relaxed, "_LAST", {})          # the last view computed, never another test's
    # CFG5: the history and the applied configuration, in the watch's own directory of runs/ — never in the
    # checkout; no listener nor reading cached from another test; the configuration's queue off by default.
    import glorfindel.config_applied as config_applied
    import glorfindel.config_history as config_history
    monkeypatch.setattr(config_history, "_DIR", tmp_path.joinpath("runs", "glorfindel", *config_history.STORE_PARTS))
    monkeypatch.setattr(config_applied, "_LISTENERS", [])
    monkeypatch.setattr(config_applied, "_CACHE", {})
    monkeypatch.delenv("EREGION_CONFIG_QUEUE", raising=False)
    # SEC17: the memory of past cycles, which `glorfindel report` now reads.
    import glorfindel.memory as memory
    monkeypatch.setattr(memory, "_DEFAULT_PATH", home / "cycles")
    # MEM2: the memory by keys, whose default lies under ~/.eregion/watch-memory (the watch's alone).
    import glorfindel.memory_keys as memory_keys
    monkeypatch.setattr(memory_keys, "DEFAULT_PATH", tmp_path / "watch-memory" / "cycles.sqlite3")
    monkeypatch.setattr(IncidentRegistry, "_DEFAULT_PATH", home / "incidents.jsonl")
    monkeypatch.setattr(readiness, "_STATE_FILE", home / "readiness.json")
    # SEC3: the recovery signals `glorfindel restore` keeps, and what this process vouched for.
    import glorfindel.signal_origin as signal_origin
    monkeypatch.setattr(signal_origin, "RECOVERY_SIGNALS_DIR", home / "recovery_signals")
    monkeypatch.setattr(signal_origin, "_VOUCHED", set())
    monkeypatch.setattr(signal_origin, "_REFUSED", {})
    monkeypatch.setattr(signal_origin, "REFUSALS_FILE", home / "channel_refusals.json")
    import glorfindel.recovery_watch as recovery_watch   # REC1: what the watch did of each restore job
    monkeypatch.setattr(recovery_watch, "RECOVERIES_FILE", home / "recoveries.json")
    monkeypatch.setattr(recovery_watch, "_REJUDGE_LATER", {})   # ISO8b: the rejudges to try again, this test's
    import glorfindel.lift_holds as lift_holds           # LEV3: the lift holds, the detections, the probation
    monkeypatch.setattr(lift_holds, "HOLDS_FILE", home / "lift_holds.json")
    import glorfindel.lift_signals as lift_signals
    monkeypatch.setattr(lift_signals, "SIGNALS_FILE", home / "lift_signals.json")
    monkeypatch.setattr(lift_signals, "_NOT_NOTED", {})
    import glorfindel.internet_blocks as internet_blocks  # BLK1: the Internet's last detections, its lifts traced
    import glorfindel.internet_seen as internet_seen
    monkeypatch.setattr(internet_seen, "SEEN_FILE", home / "internet_seen.json")
    monkeypatch.setattr(internet_blocks, "_stuck_said", "")
    import glorfindel.internet_lift as internet_lift      # BLK1c: its locks next to SEEN_FILE (home/locks)
    monkeypatch.setattr(internet_lift, "TRACE_FILE", home / "internet_lifts.jsonl")
    monkeypatch.setattr(internet_lift, "_held_said", {})
    monkeypatch.setattr(internet_lift, "_rest", {})       # ISO26: a lift kept on purpose rests, in memory
    import glorfindel.exposed_blocks as exposed_blocks
    monkeypatch.setattr(exposed_blocks, "_rest", {})      # ISO27: the exposed zone's rests, apart
    monkeypatch.setattr(exposed_blocks, "_held_said", {})  # RET1: a lift held, said once
    import glorfindel.probation as probation
    monkeypatch.setattr(probation, "PROBATION_DIR", home / "probation")
    import glorfindel.human_lift as human_lift
    monkeypatch.setattr(human_lift, "VAULTS_FILE", home / "restore_vaults.json")
    import glorfindel.reassert_skipped as reassert_skipped   # SEC-H: the VMs the reassertion skipped, counted
    monkeypatch.setattr(reassert_skipped, "_SKIPPED", {})
    monkeypatch.setattr(reassert_skipped, "_PASS", {"skipped": set(), "read": set()})     # RSM6: this pass's
    import glorfindel.door_facts as door_facts           # LEV2: the door's facts of each isolated VM
    monkeypatch.setattr(door_facts, "FACTS_DIR", home / "door")
    monkeypatch.setattr(door_facts, "_LAST_READ", {})
    import glorfindel.dossier as dossier                 # DOS3: the dossier of an isolation, step 0
    monkeypatch.setattr(dossier, "DOSSIER_DIR", home / "dossier")
    import glorfindel.vm_notices as vm_notices           # DRN2: what the watch says of a VM outside a card
    monkeypatch.setattr(vm_notices, "_STORE", home / "vm_notices.jsonl")
    # JUG2: the bot's stores the watch reads — the files isolated_bot_state gives the bot, below.
    monkeypatch.setattr(vm_notices, "_BOT_NOTICES_POSTED", tmp_path / "bot_notices_posted.json")
    monkeypatch.setattr(vm_notices, "_BOT_CARDS_POSTED", tmp_path / "bot_posted.json")
    import glorfindel.bot_beat as bot_beat               # JUG2: the bot's heartbeat
    monkeypatch.setattr(bot_beat, "_STORE", home / "bot_heartbeat.json")
    from glorfindel.providers.azure import run_command   # DRN2: the drains replaced before their end
    monkeypatch.setattr(run_command, "_SUPERSEDED", {})
    # OWN2: the states this process wrote, read by the control plane's exclusion — never another test's.
    import collections
    import glorfindel.response.state as response_state
    monkeypatch.setattr(response_state, "_WRITTEN", collections.deque(maxlen=response_state._WRITTEN_MAX))
    # PRT2: the watch's breaker in dollars is the guard of every call of its process — never another
    # test's (its count, ~/.glorfindel/model_budget.json, follows actions._ISOLATION_STATE_DIR above).
    import eregion_core.llm_call as llm_call
    monkeypatch.setattr(llm_call, "_GUARD", None)
    # DJA1: the breaker of the actions the watch installs, and the cards its replay tried — never another
    # test's (its file, ~/.glorfindel/action_breaker.json, follows actions._ISOLATION_STATE_DIR above).
    import glorfindel.action_breaker as action_breaker
    monkeypatch.setattr(action_breaker, "_INSTALLED", None)
    monkeypatch.setattr(action_breaker, "_TRIED", {})
    import glorfindel.drill_watch as drill_watch    # DRL1b: the drill of the week's verdicts
    monkeypatch.setattr(drill_watch, "_STORE", home / "drill_verdicts.json")
    import glorfindel.own_channel as own_channel     # SLF1, SLF2: the channels the watch registers
    monkeypatch.setattr(own_channel, "_SOURCE", None)
    monkeypatch.setattr(own_channel, "_EXERCISE", (None, ""))
    import glorfindel.watch.beat as watch_beat       # the injectors' heartbeat directory (SEC3, WCH1)
    monkeypatch.setattr(watch_beat, "_INJECTORS_DIR", home / "injectors")
    import glorfindel.gate_exceptions as gate_exceptions   # PRT3: the gate's exceptions, the watch's state
    monkeypatch.setattr(gate_exceptions, "STORE", home / "gate_exceptions.json")
    monkeypatch.setattr(gate_exceptions, "JOURNAL", home / "gate_exceptions.jsonl")
    monkeypatch.setattr(gate_exceptions, "_UNREADABLE_SAID", set())
    import glorfindel.enquiry.evolutions as evolutions   # ENQ3: the store of the enquiry base's evolutions
    monkeypatch.setattr(evolutions, "MAGASIN", home / "enquiry" / "knowledge.sqlite")
    try:
        import eregion_console.api as api
        monkeypatch.setattr(api, "_RESTORE_TRACKING", home / "restore_in_progress.json")
        monkeypatch.setattr(api, "_RESTORE_FAILURES", home / "restore_failures.json")  # SEC4c
    except ImportError:  # war-room extra not installed
        pass


# FLK5 (#1220): how long a test's teardown waits for the watch's passes it started.
PASSES_JOIN_S = 10.0


@pytest.fixture(autouse=True)
def watch_passes_end_with_their_test(monkeypatch):
    """FLK5 (#1220): every pass of the watch a test started (`Solo`, glorfindel/watch/passes.py: the
    view « Relaxed », the reassertion, the notices…) has ended before the test's redirections are
    undone. A pass still running then reads the module's own paths again — `relaxed._STORE` is
    runs/glorfindel/config/relaxed.json, relative to the current folder: the repository's — and
    writes there during the next test, which HY1 then names (CI of ENG1a, 25/11). Waited for at most
    PASSES_JOIN_S in all; one still running after that fails its own test, by its name. Torn down
    before `monkeypatch` (it asks for it): the redirections still hold while the passes end."""
    if not GLORFINDEL:
        yield
        return
    from glorfindel.watch import passes
    started: list = []
    start = passes.Solo.start

    def recorded(self, target):
        start(self, target)
        started.append(self._thread)
    monkeypatch.setattr(passes.Solo, "start", recorded)
    yield
    import time
    deadline = time.monotonic() + PASSES_JOIN_S
    for t in started:
        t.join(max(0.0, deadline - time.monotonic()))
    left = sorted({t.name for t in started if t.is_alive()})
    if left:
        pytest.fail(f"FLK5: the watch's pass(es) {', '.join(left)} still running {PASSES_JOIN_S:.0f} s after "
                    "the test: they would write once its redirections are undone")


@pytest.fixture(autouse=True)
def no_graph(monkeypatch):
    """Microsoft Graph never read by a test (IR1a): the watch's reader is one that reads nothing
    and says why — the graph tests (dry_run=False) would otherwise ask the developer's real tenant
    for an identity card's plan. Tests that read a « Graph » hand in the fake one
    (tests/unit/fake_graph.py). The test tenant's reader too (IR1cg): a developer's environment naming
    it would otherwise read that tenant's Graph (tests/unit/test_dir_reader.py builds its own)."""
    if not GLORFINDEL:
        return
    from glorfindel.providers.azure import graph
    monkeypatch.setattr(graph, "default_reader", lambda: graph.NoGraph("tests : Graph jamais lu"))
    monkeypatch.setattr(graph, "test_tenant_reader",
                        lambda: graph.NoGraph("tests : Graph du tenant de test jamais lu (IR1cg)"))


@pytest.fixture(autouse=True)
def no_tags(monkeypatch):
    """A VM's tags never read through Azure by a test (CMD1b): `glorfindel isolate` and `block` say the
    VM's enrollment zone before the prompt, read by TagEnrollment with this host's identity — here, a
    reader that reads nothing and says why (the zone said unreadable). The tests of the zone hand in a
    fake reader of tags (tests/unit/test_cli_contain.py)."""
    if not GLORFINDEL:
        return
    from glorfindel import gestures

    def unread(resource_id):
        raise RuntimeError("tests : tags jamais lus")
    monkeypatch.setattr(gestures, "TAGS_READER", unread)


@pytest.fixture(autouse=True)
def no_local_glorfindel_config(monkeypatch):
    """Never read the developer's real glorfindel-config.yaml.

    With a local config present, the graph tests (state dry_run=False) resolved the
    REAL Log Analytics workspace in `investigate` and ran live KQL queries — "0 appel
    Azure" held only on a machine without that file, and the suite ran ~5x slower.
    Tests that need a config build or inject one explicitly.
    """
    if not GLORFINDEL:
        return
    import glorfindel.config as config
    monkeypatch.setattr(config, "_DEFAULT_PATHS", [])


@pytest.fixture(autouse=True)
def no_console_settings(tmp_path, monkeypatch):
    """The console's token, host names and chosen sections never come from the developer's
    shell, and the sections are read afresh in each test (they are cached a few seconds).
    There is no console without a token (SEC1): every test has one, `console_client.TOKEN`;
    the token a console draws when it has none goes to tmp, never ~/.glorfindel."""
    try:
        from .console_client import TOKEN
    except ImportError:   # this conftest copied alone, without the tests (test_repo_hermetic.py)
        TOKEN = ""
    for name in ("EREGION_CONSOLE_TOKEN", "GLORFINDEL_WARROOM_TOKEN", "EREGION_CONSOLE_HOSTS",
                 "EREGION_CONSOLE_SECTIONS"):
        monkeypatch.setenv(name, "")      # recorded, so restored even if a CLI test sets it
        monkeypatch.delenv(name)
    if TOKEN:
        monkeypatch.setenv("EREGION_CONSOLE_TOKEN", TOKEN)
    if not CONSOLE:
        return
    from eregion_console import sections
    monkeypatch.setitem(sections._cache, "key", None)
    try:
        import eregion_console.api as api
    except ImportError:  # the console's extra not installed
        return
    # Both of the token's places under tmp — its own, and the former one it retires at a start
    # (SEC10): never the operator's.
    monkeypatch.setattr(api, "_TOKEN_FILE", tmp_path / "console-home" / ".eregion" / "console" / "token")
    monkeypatch.setattr(api, "_LEGACY_TOKEN_FILE", tmp_path / "glorfindel-home" / "console_token")
    monkeypatch.setitem(api._local_token, "value", "")
    monkeypatch.setitem(api._local_token, "key", None)
    monkeypatch.setitem(api._local_token, "retired", False)


@pytest.fixture(autouse=True)
def isolated_exercise_windows(tmp_path, monkeypatch):
    """B2: the injectors' exercise windows live under tmp, never the real runs/exercises.
    H-1: the watch reads each VM's enrollment from its tags at startup (glorfindel/watch/loop.py);
    here every target is enrolled, and no Azure call is made — the tests of the guard pass
    their own check (tests/unit/test_exercise_guard.py)."""
    monkeypatch.setenv("EREGION_EXERCISES_DIR", str(tmp_path / "exercises"))
    # SEC14 (V-20): the watch's record of the windows it saw, in tmp, never ~/.glorfindel.
    monkeypatch.setenv("EREGION_EXERCISE_SEEN", str(tmp_path / "exercise_seen.json"))
    from eregion_core import exercise
    monkeypatch.setattr(exercise, "_enrollment_check", lambda resource_id: True)
    monkeypatch.setattr(exercise, "_refused", {})
    # SEC-A1: the spans of the watch's record, the chain's words said: fresh for every test.
    monkeypatch.setattr(exercise, "_record_spans", {})
    monkeypatch.setattr(exercise, "_chained", {})
    # SEC-A1b: the floods of window files said once — fresh for every test too.
    monkeypatch.setattr(exercise, "_flooded", set())
    # Most tests write windows dated in the past, as if seen then: the watch's record of when it
    # saw each local window (SEC14, V-20) is off here, and tested on its own (test_exercise.py,
    # ``seen_record`` puts the real one back, in tmp).
    monkeypatch.setattr(exercise, "seen_path", lambda: None)
    # And as written then (SEC-A1, V-21): a local window's last declared moment is bounded by its
    # file's mtime — the window an injector writes (``open_window``, ``close_window``) gets the
    # mtime it would have had, written at its start, then at its end. Tested on its own, with the
    # real mtime (test_bounded_reads.py).
    real_write = exercise._write

    def written_then(path, window):
        real_write(path, window)
        latest = exercise._parse(window.get("end") or window.get("start"))
        if latest is not None and latest.timestamp() < os.path.getmtime(path):
            os.utime(path, (latest.timestamp(), latest.timestamp()))
    monkeypatch.setattr(exercise, "_write", written_then)


@pytest.fixture(autouse=True)
def isolated_bot_state(tmp_path, monkeypatch):
    """The Discord bot's stores (posted ids, threads, message ids) under tmp, never ~/.glorfindel."""
    try:
        import glorfindel.bot as bot
    except ImportError:  # discord.py not installed: no bot tests run
        return
    monkeypatch.setattr(bot, "_POSTED_STORE", tmp_path / "bot_posted.json")
    monkeypatch.setattr(bot, "_THREADS_STORE", tmp_path / "bot_threads.json")
    monkeypatch.setattr(bot, "_MESSAGES_STORE", tmp_path / "bot_messages.json")
    monkeypatch.setattr(bot, "_SYNCED_STORE", tmp_path / "bot_synced.json")
    monkeypatch.setattr(bot, "_WEEKLY_STORE", tmp_path / "bot_weekly.json")
    monkeypatch.setattr(bot, "_NOTICES_POSTED_STORE", tmp_path / "bot_notices_posted.json")   # DRN2
    monkeypatch.setattr(bot, "_DRILL_POSTED_STORE", tmp_path / "bot_drill_posted.json")   # DRL1b


@pytest.fixture(autouse=True)
def state_loopback(request, monkeypatch):
    """FS1i: the console's and the bot's gestures on the local state run in line, as the watch runs them
    (tests/unit/state_loopback.py) — unless the test marks ``real_state_queue``."""
    if request.node.get_closest_marker("real_state_queue"):
        return
    from tests.unit import state_loopback as loop
    try:
        from eregion_console import judging
        monkeypatch.setattr(judging, "ask", loop.console_ask)
    except ImportError:  # war-room extra not installed
        pass
    try:
        from glorfindel import bot_state
        monkeypatch.setattr(bot_state, "ask", loop.bot_ask)
    except ImportError:
        pass


@pytest.fixture(autouse=True)
def fresh_reassertion_memory(monkeypatch):
    """The reassertion's memory of one process (L2C): its cards read once per pass, and the
    disappearances it saw open — fresh for every test."""
    try:
        from glorfindel import reassert_cards
    except ImportError:  # another component's tests, alone (D1)
        return
    monkeypatch.setattr(reassert_cards, "_HISTORY", {})
    monkeypatch.setattr(reassert_cards, "_EPISODE_OPEN", set())
    monkeypatch.setattr(reassert_cards, "_NARROWED", {})          # L1Q: what still holds of a card
    monkeypatch.setattr(reassert_cards, "_UNVERIFIED_OPEN", set())  # SEC13: the checks that raised


@pytest.fixture
def rules_without_ceiling(monkeypatch):
    """RDW1 (#994): the rules as if none carried a ceiling — for the files that test the isolation's
    machinery on a T1486 example (the graph, its draws, its dependencies, the card of an action taken
    alone), not the rule's ceiling, which tests/unit/test_rule_ceiling.py measures: the shipped
    disk-write rule would bring their isolation back to a snapshot."""
    from glorfindel import rule_ceiling
    monkeypatch.setattr(rule_ceiling, "current", lambda: rule_ceiling.RuleCeilings(by_name={}, rules=[]))
