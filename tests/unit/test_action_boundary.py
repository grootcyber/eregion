"""FS1e (#1599): the console and the bot never write on Azure — a gesture is a request of the signed queue, the
watch alone runs it (docs/design/file-actions-signee.md §4.4; docs/design/modele-de-menace.md §3.3).

A static read (ast) of every file of the console (eregion_console/) and of the bot (glorfindel/bot*.py), on the
model of tests/unit/test_provider_boundary.py:
  - no call of a connector's write (WRITES: the methods of AzureConnector that change Azure), nor of a gesture
    the watch runs on a request (GESTURES: glorfindel/gestures.py, glorfindel/jobs.py, glorfindel/approval.py);
  - no process started (subprocess, os, asyncio's subprocess) but in a function of EXCEPTIONS — the restore
    alone (TOT1, Q2: out of the queue until FS1g, ``EREGION_RESTORE_QUEUE``), its argv the restore's
    (``restore_plan.restore_args``), by every caller. EXCEPTIONS only shrinks: an entry that starts no process
    any more fails, to be removed.
A breach names its file, its line and what it calls. The source is read, never run: no Azure, no process.
Mutants M498, M499 (scripts/mutants/FS1e.py).
"""
from __future__ import annotations

import ast
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]

# The connector's writes: what changes Azure. Each is a method of AzureConnector (checked below): a rename
# never leaves the boundary open in silence.
WRITES = frozenset({
    "isolate_vm", "release_isolation", "block_suspicious_ip", "unblock_ip", "snapshot", "restore_from_backup",
    "drain_connections", "drain_blocked_ip", "place_probation_rule", "remove_probation_rule", "remove_orphan_rule",
    "sweep_vm_rules",
})
# What the watch runs on a request of the queue, around the connector's writes (the gesture and its check).
GESTURES = {
    "start_snapshot": "glorfindel/jobs.py",
    "contain": "glorfindel/gestures.py",
    "reset_apply": "glorfindel/gestures.py",
    "release_needed": "glorfindel/gestures.py",
    "verify_approved": "glorfindel/approval.py",
}
# Starting a process: the module, then the names that start one.
PROCESS = {
    "subprocess": {"run", "Popen", "call", "check_call", "check_output", "getoutput", "getstatusoutput"},
    "os": {"system", "popen", "execv", "execve", "execvp", "execvpe", "execl", "execlp", "spawnv", "spawnvp",
           "spawnl", "spawnlp", "posix_spawn", "posix_spawnp"},
    "asyncio": {"create_subprocess_exec", "create_subprocess_shell"},
}
# The one way left to start a process: the restore (TOT1), file → its function. Shrink-only.
EXCEPTIONS = {
    "eregion_console/api.py": "_bg_restore",     # `glorfindel restore --before`, in the background
    "glorfindel/bot.py": "_run_cli",             # the bot's restore button (bot_restore, the CLI's)
}
# The function that hands its argument to the bot's process: each call names the restore's argv.
RUNS_ITS_ARGUMENT = "_run_cli"


def _files() -> list[Path]:
    console = sorted((ROOT / "eregion_console").rglob("*.py"))
    bot = sorted((ROOT / "glorfindel").glob("bot*.py"))
    return [p for p in console + bot if "__pycache__" not in p.parts]


def _parents(tree: ast.AST) -> dict:
    up = {}
    for node in ast.walk(tree):
        for child in ast.iter_child_nodes(node):
            up[child] = node
    return up


def _function(node, up) -> ast.AST | None:
    """The function (def, async def) that holds ``node`` — a lambda's own, never the lambda."""
    while node in up:
        node = up[node]
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            return node
    return None


def _name(func: ast.AST) -> str:
    return func.attr if isinstance(func, ast.Attribute) else func.id if isinstance(func, ast.Name) else ""


def _process(node: ast.AST) -> str:
    """``subprocess.run`` and its kin, called or handed along (``_gesture(subprocess.run, …)``) — or ''."""
    if (isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name)
            and node.attr in PROCESS.get(node.value.id, ())):
        return f"{node.value.id}.{node.attr}"
    return ""


def _starts_a_process(call: ast.Call) -> str:
    return _process(call.func)


def _is_restore_args(node: ast.AST) -> bool:
    return isinstance(node, ast.Call) and _name(node.func) == "restore_args"


def breaches(source: str, rel: str) -> list[str]:
    """Each write, gesture or process this source holds outside the restore's exception: ``file:line what``."""
    tree = ast.parse(source)
    up = _parents(tree)
    found = []
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.level == 0:
            bad = sorted({a.name for a in node.names} & (PROCESS.get(node.module) or {
                g for g, home in GESTURES.items() if home == (node.module or "").replace(".", "/") + ".py"}))
            if bad:
                found.append(f"{rel}:{node.lineno} from {node.module} import {', '.join(bad)}")
        # Called or handed along (the base's ``_gesture(connector.isolate_vm, rid)``): the reference is the breach.
        if isinstance(node, ast.Attribute) and node.attr in WRITES:
            found.append(f"{rel}:{node.lineno} a write of the connector: .{node.attr}")
        elif isinstance(node, ast.Attribute) and node.attr in GESTURES:     # its import is read above
            found.append(f"{rel}:{node.lineno} a gesture of the watch: {node.attr} ({GESTURES[node.attr]})")
        elif (isinstance(node, ast.Call) and _name(node.func) == "getattr" and len(node.args) > 1
              and isinstance(node.args[1], ast.Constant) and node.args[1].value in WRITES):
            found.append(f"{rel}:{node.lineno} a write of the connector: getattr(…, {node.args[1].value!r})")
        if started := _process(node):
            held = _function(node, up)
            if EXCEPTIONS.get(rel) != getattr(held, "name", None):
                found.append(f"{rel}:{node.lineno} a process started: {started} in "
                             f"{getattr(held, 'name', 'the module')}")
    return found


def _argument_is_the_restores(call: ast.Call, up) -> bool:
    """The call's argument is ``restore_plan.restore_args(…)``, or a name its function binds to that alone."""
    if len(call.args) != 1 or call.keywords:
        return False
    arg = call.args[0]
    if _is_restore_args(arg):
        return True
    if not isinstance(arg, ast.Name):
        return False
    held = _function(call, up)
    bound = [n.value for n in ast.walk(held) if isinstance(n, ast.Assign)
             and any(isinstance(t, ast.Name) and t.id == arg.id for t in n.targets)] if held else []
    return bool(bound) and all(_is_restore_args(v) for v in bound)


def misuses_of_the_restore_way(source: str, rel: str) -> list[str]:
    """Each use of ``_run_cli`` that is not a call with the restore's argv — passed along, or another command."""
    tree = ast.parse(source)
    up = _parents(tree)
    found = []
    for node in ast.walk(tree):
        if not (isinstance(node, ast.Name) and node.id == RUNS_ITS_ARGUMENT and isinstance(node.ctx, ast.Load)):
            continue
        call = up.get(node)
        if not (isinstance(call, ast.Call) and call.func is node):
            found.append(f"{rel}:{node.lineno} {RUNS_ITS_ARGUMENT} passed along, never called with the restore's argv")
        elif not _argument_is_the_restores(call, up):
            found.append(f"{rel}:{node.lineno} {RUNS_ITS_ARGUMENT}() runs another command than the restore")
    return found


def _rel(p: Path) -> str:
    return p.relative_to(ROOT).as_posix()


# ── The boundary ───────────────────────────────────────────────────────────────────────

def test_the_console_and_the_bot_never_write_on_azure():
    """M498, M499: a write of the connector, a gesture of the watch, a process started that is not the restore —
    in the console or the bot, it fails here, named."""
    found = []
    for p in _files():
        found += breaches(p.read_text(encoding="utf-8"), _rel(p))
    assert not found, "the console or the bot writes on Azure:\n" + "\n".join(found)


def test_the_bots_process_runs_the_restore_alone():
    """M499: ``_run_cli`` — the bot's one process — is called with ``restore_plan.restore_args(…)`` alone: a
    Revert, a reset, an unblock through it again fails here."""
    found = []
    for p in _files():
        found += misuses_of_the_restore_way(p.read_text(encoding="utf-8"), _rel(p))
    assert not found, "\n".join(found)


def test_the_consoles_process_runs_the_restore_alone():
    """The console's one process (``_bg_restore``): its argv, the CLI and the restore's arguments — nothing else."""
    tree = ast.parse((ROOT / "eregion_console" / "api.py").read_text(encoding="utf-8"))
    up = _parents(tree)
    calls = [n for n in ast.walk(tree) if isinstance(n, ast.Call) and _starts_a_process(n)]
    assert calls and all(getattr(_function(c, up), "name", "") == "_bg_restore" for c in calls)
    for c in calls:
        argv = c.args[0]
        assert isinstance(argv, ast.List), ast.unparse(c)
        starred = [e.value for e in argv.elts if isinstance(e, ast.Starred)]
        plain = [e for e in argv.elts if not isinstance(e, ast.Starred)]
        assert [ast.unparse(e) for e in plain] == ["_bin()"] and len(starred) == 1, ast.unparse(argv)
        assert _is_restore_args(starred[0]), ast.unparse(argv)


@pytest.mark.parametrize("rel, function", sorted(EXCEPTIONS.items()))
def test_each_exception_still_starts_its_process(rel, function):
    """Shrink-only: an exception whose function starts no process any more (the restore gone to its queue,
    FS1g) is removed from EXCEPTIONS — never left open for another command."""
    tree = ast.parse((ROOT / rel).read_text(encoding="utf-8"))
    up = _parents(tree)
    held = {getattr(_function(n, up), "name", "") for n in ast.walk(tree)
            if isinstance(n, ast.Call) and _starts_a_process(n)}
    assert function in held, f"{rel}: {function} starts no process any more — remove it from EXCEPTIONS"


def test_the_writes_named_are_the_connectors():
    """WRITES names methods of the connector, GESTURES functions of their modules: renamed, the test says it."""
    pytest.importorskip("azure.mgmt.network")
    from glorfindel.actions import AzureConnector
    assert not sorted(w for w in WRITES if not callable(getattr(AzureConnector, w, None)))
    for name, rel in GESTURES.items():
        tree = ast.parse((ROOT / rel).read_text(encoding="utf-8"))
        assert any(isinstance(n, ast.FunctionDef) and n.name == name for n in tree.body), (name, rel)


def test_the_files_read_are_the_console_and_the_bot():
    rels = {_rel(p) for p in _files()}
    assert {"eregion_console/api.py", "glorfindel/bot.py", "glorfindel/bot_restore.py"} <= rels
    assert all(r.startswith("eregion_console/") or r.startswith("glorfindel/bot") for r in rels)


# ── The reader itself: each breach it is meant to see ─────────────────────────────────────

@pytest.mark.parametrize("source, said", [
    ("def f(c):\n    c.isolate_vm(rid)\n", "a write of the connector: .isolate_vm"),
    ("def f():\n    AzureConnector(dry_run=False).unblock_ip(ip, rid)\n", ".unblock_ip"),
    ("async def f(c):\n    await _gesture(c.block_suspicious_ip, ip, rid, 'subnet', True)\n", ".block_suspicious_ip"),
    ("def f(c):\n    getattr(c, 'release_isolation')(rid)\n", "getattr(…, 'release_isolation')"),
    ("def f(c):\n    jobs.start_snapshot(rid, c, v)\n", "a gesture of the watch: start_snapshot"),
    ("from glorfindel.jobs import vault_job, start_snapshot\n", "from glorfindel.jobs import start_snapshot"),
    ("def f(c):\n    approval.verify_approved(c, e, a, rid, {})\n", "verify_approved"),
    ("from glorfindel.gestures import contain\n", "from glorfindel.gestures import contain"),
    ("import subprocess\ndef f():\n    subprocess.run(['glorfindel', 'reset', rid, '--yes'])\n",
     "a process started: subprocess.run in f"),
    ("import subprocess\nasync def f():\n    await _gesture(subprocess.run, [_bin(), 'unblock', ip])\n",
     "a process started: subprocess.run in f"),
    ("import asyncio\nasync def f():\n    await asyncio.create_subprocess_exec('glorfindel', 'revert')\n",
     "asyncio.create_subprocess_exec"),
    ("import os\ndef f():\n    os.system('glorfindel unblock')\n", "os.system"),
    ("from subprocess import run\n", "from subprocess import run"),
], ids=["write", "write-chained", "write-handed", "write-getattr", "gesture", "gesture-import-jobs", "check",
        "gesture-import",
        "subprocess", "subprocess-handed", "asyncio", "os", "import"])
def test_the_reader_sees_each_breach(source, said):
    found = breaches(source, "eregion_console/x.py")
    assert len(found) == 1 and said in found[0], found


def test_the_reader_lets_the_restore_and_the_reads_pass():
    """The restore's process in its exception; a read of the connector (``verify_isolation``); a write's or a
    gesture's name as a plain name of the console's own (never a connector's attribute, never imported from the
    watch's module); a read of the jobs (``vault_job``)."""
    ok = ("import subprocess\nasync def _bg_restore(rid):\n    subprocess.run([_bin(), *restore_args(rid, '')])\n"
          "def g(c, contain):\n    c.verify_isolation(rid)\n    snapshot_view(rid)\n    return contain(rid)\n"
          "from glorfindel.jobs import vault_job\n")
    assert breaches(ok, "eregion_console/api.py") == []
    assert breaches(ok, "eregion_console/other.py") != [], "the exception is its file's alone"


@pytest.mark.parametrize("source, ok", [
    ("def f(e, b):\n    args = restore_plan.restore_args(e, b)\n    _run_cli(args)\n", True),
    ("def f(e, b):\n    _run_cli(restore_plan.restore_args(e, b))\n", True),
    ("def f(rid):\n    _run_cli(['revert', rid, '--yes'])\n", False),
    ("def f(self):\n    _run_cli(self.cli_args)\n", False),
    ("def f(e, b):\n    args = restore_plan.restore_args(e, b)\n    args = ['reset']\n    _run_cli(args)\n", False),
    ("def f():\n    run = _run_cli\n", False),
], ids=["restore-named", "restore-inline", "revert", "attribute", "rebound", "passed-along"])
def test_the_reader_of_the_bots_process(source, ok):
    assert (misuses_of_the_restore_way(source, "glorfindel/bot.py") == []) is ok


def test_the_guards_say_the_console_deposits_a_request():
    """FS1h (#1768): the guards of a gesture (glorfindel/approval.py) are judged by the console before it deposits
    a signed request, replayed by the watch — their first lines no longer speak of a direct call (FS1e)."""
    doc = ast.get_docstring(ast.parse((ROOT / "glorfindel" / "approval.py").read_text(encoding="utf-8")))
    head = " ".join(doc.split("\n\n", 1)[0].split())
    assert "deposits a signed request" in head and "the watch replays them" in head, head
    assert "direct call" not in head.replace("no direct call", ""), head
