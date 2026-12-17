"""Dagorlad, phase (b) in the console (DG-b, docs/design/console.md §7): « Request run » writes a
request for Orodruin — behind SEC1, judged by the shared core before it is written, in the
console's own directory only — and gives the command that carries it. The page never takes a name.

No Azure, no model: the bench's VMs are a list handed to the route, the watch's gate is stubbed,
the catalogue is the shipped one, the requests' directory is the conftest's tmp. Requires the
console extra.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")

from .console_client import ORIGIN, TOKEN, console  # noqa: E402

import eregion_console.api as api  # noqa: E402
from eregion_core import exercise_request as xr  # noqa: E402
from eregion_core import watch_gate  # noqa: E402

RG = "/subscriptions/00000000-0000-0000-0000-000000000000/resourceGroups/rg-celebrimbor/providers/Microsoft.Compute/virtualMachines/"
GONDOLIN, SENTINEL, BREE = RG + "vm-celebrimbor-gondolin", RG + "vm-sentinel", RG + "vm-celebrimbor-bree"
BENCH_RG = {"eregion-target": "celebrimbor"}


def _vm(rid, tags):
    return {"resource_id": rid, "name": rid.rsplit("/", 1)[-1], "resource_group": "rg-celebrimbor",
            "rg_tags": dict(BENCH_RG), "tags": tags}


VMS = [_vm(GONDOLIN, {"eregion-target": "celebrimbor", "eregion-zone": "bench"}),
       _vm(SENTINEL, {"eregion-target": "celebrimbor", "eregion-zone": "production"}),
       _vm(BREE, {})]


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "runs").mkdir()
    monkeypatch.setenv("EREGION_CONSOLE_SECTIONS", "annatar,gothmog")
    monkeypatch.delenv("EREGION_BENCH", raising=False)
    monkeypatch.setattr(api, "READ_TARGETS", lambda subscription: VMS)
    api._targets_cache.update(at=0.0, value=None)
    monkeypatch.setattr(api, "_board_rules", lambda: [])
    monkeypatch.setattr(watch_gate, "refusal", lambda now=None, **kw: "")
    return console()


def _requests() -> list[Path]:
    d = xr.requests_dir()
    return sorted(d.glob("*.json")) if d.exists() else []


def _post(client, *wires, **extra):
    body = {"wires": [{"experiment": e, "target": t} for e, t in wires], **extra}
    return client.post("/api/dagorlad/requests", json=body)


def test_a_request_is_judged_then_written_in_the_consoles_directory_only(client, tmp_path):
    r = _post(client, ("T1110.001", GONDOLIN), ("vm-shutdown", GONDOLIN), ("T1486", GONDOLIN))
    assert r.status_code == 200, r.text
    out = r.json()
    [path] = _requests()
    assert path.parent == tmp_path / "console-requests"           # the conftest's requests dir
    assert path.name == f"{out['request']}.json"
    doc = json.loads(path.read_text())
    assert set(doc) == {"id", "at", "wires"}
    assert [set(w) for w in doc["wires"]] == [{"experiment", "target", "rank"}] * 3
    assert [(w["experiment"], w["rank"]) for w in doc["wires"]] == [
        ("T1110.001", 1), ("vm-shutdown", 2), ("T1486", 3)]
    assert xr.load(path).id == out["request"]
    # Nothing under runs/ (where the watch reads), nor any expected result anywhere in it.
    assert not any((tmp_path / "runs").rglob("*"))
    assert "expected" not in path.read_text() and "zone" not in path.read_text()


def test_the_answer_gives_the_command_and_what_will_be_typed_there(client):
    out = _post(client, ("T1110.001", GONDOLIN), ("T1486", GONDOLIN)).json()
    assert re.fullmatch(r"make orodruin-exercise REQUEST=r-\d{8}T\d{6}Z-[0-9a-f]{6}", out["command"])
    assert [(w["experiment"], w["typed_name"]) for w in out["wires"]] == [("T1110.001", False), ("T1486", True)]
    assert out["wires"][1]["target_name"] == "vm-celebrimbor-gondolin"


@pytest.mark.parametrize("wire, code", [
    (("T1486", SENTINEL), "zone_forbids"),          # destructive, in production
    (("vm-shutdown", SENTINEL), "zone_forbids"),     # a fault, in production
    (("T1110.001", BREE), "not_enrolled"),           # the VM with a real load
    (("T9999", GONDOLIN), "unknown_experiment"),
])
def test_a_request_with_a_refused_wire_is_never_written(client, wire, code):
    r = _post(client, ("T1110.001", GONDOLIN), wire)
    assert r.status_code == 409
    assert code in {w["code"] for w in r.json()["plan"]["wires"]}
    assert _requests() == []


def test_no_live_watch_no_request(client, monkeypatch):
    monkeypatch.setattr(watch_gate, "refusal", lambda now=None, **kw: "no heartbeat")
    r = _post(client, ("T1110.001", GONDOLIN))
    assert r.status_code == 409
    assert {w["code"] for w in r.json()["plan"]["wires"]} == {"no_watch"}
    assert _requests() == []


@pytest.mark.parametrize("body", [
    {"wires": [{"experiment": "T1486", "target": GONDOLIN, "typed_name": "vm-celebrimbor-gondolin"}]},
    {"wires": [{"experiment": "T1486", "target": GONDOLIN, "zone": "bench"}]},
    {"wires": [{"experiment": "T1486", "target": GONDOLIN, "destructive": False}]},
    {"wires": [{"experiment": "T1486", "target": GONDOLIN}], "typed": {"1": "vm-celebrimbor-gondolin"}},
    {"wires": [{"experiment": "T1486", "target": GONDOLIN}], "verdict": "ok"},
    {"wires": []},
    {"wires": [["T1486", GONDOLIN]]},
    {"wires": [{"experiment": "T1110.001", "target": GONDOLIN}] * 2},
])
def test_the_browser_sends_two_identifiers_per_wire_nothing_else(client, body):
    """Never a name typed, never a verdict, a zone or a destructiveness from the browser."""
    r = client.post("/api/dagorlad/requests", json=body)
    assert r.status_code == 400, r.text
    assert _requests() == []


def test_a_request_goes_through_the_consoles_boundary(client):
    """SEC1: the token, the origin, a JSON body."""
    body = {"wires": [{"experiment": "T1110.001", "target": GONDOLIN}]}
    assert console(token=None).post("/api/dagorlad/requests", json=body).status_code == 401
    other = client.post("/api/dagorlad/requests", json=body, headers={"Origin": "http://evil.example"})
    assert other.status_code == 403
    raw = client.post("/api/dagorlad/requests", content=json.dumps(body),
                      headers={"Content-Type": "text/plain"})
    assert raw.status_code == 415
    assert _requests() == []
    ok = client.post("/api/dagorlad/requests", json=body, headers={"Origin": ORIGIN})
    assert ok.status_code == 200 and len(_requests()) == 1
    assert TOKEN not in _requests()[0].read_text()


def test_an_unwritable_directory_is_said_never_a_request_claimed(client, tmp_path, monkeypatch):
    blocker = tmp_path / "blocked"
    blocker.write_text("a file where the directory should be")
    monkeypatch.setenv(xr.REQUESTS_ENV, str(blocker / "requests"))
    r = _post(client, ("T1110.001", GONDOLIN))
    assert r.status_code == 503 and "not written" in r.json()["error"]


def test_the_only_posts_among_the_injectors_routes_are_the_request_and_the_drill():
    """Two writes, each a file of the console's own directory, neither a launch: a request for
    Orodruin (DG-b), a drill kept (DG-d). And one POST that writes nothing: a drill's YAML
    imported, placed on the board (DG-e; its body is too large for a query —
    test_console_dagorlad_annatar.py checks that it writes nothing)."""
    posts = sorted(r.path for r in api.app.routes
                   if getattr(r, "path", "").startswith(("/api/dagorlad", "/dagorlad"))
                   and "POST" in (getattr(r, "methods", None) or set()))
    assert posts == ["/api/dagorlad/drills", "/api/dagorlad/drills/import", "/api/dagorlad/requests"]


def test_the_page_sends_two_identifiers_per_wire_and_takes_no_name():
    """The page shows what will be typed; it never collects it (§7: a name the console kept would
    prove nothing). Its request is the wires' two identifiers, and the box « as a real incident »
    when ticked (LEV6), nothing else. Its only fields are a drill's name and description (DG-d,
    « Save as drill »), a drill's YAML to import (DG-e) and that box — never a VM's name."""
    static = Path(api.__file__).parent / "static"
    js = (static / "dagorlad.js").read_text(encoding="utf-8")
    html = (static / "dagorlad.html").read_text(encoding="utf-8")
    assert (js + html).count("<input") == 3 and (js + html).count("<textarea") == 1
    assert sorted(re.findall(r'<input id="([^"]+)"', js + html)) == ["drill-desc", "drill-name"]
    assert re.findall(r'<input type="checkbox" ([^>]+)>', js + html) == [
        "${_on('click', 'toggleReal', k)}${S.wires[k][2] === true ? ' checked' : ''}"]
    assert re.findall(r'<textarea id="([^"]+)"', js + html) == ["drill-yaml"]
    assert ("wires: S.wires.map(w => ({ experiment: w[0], target: w[1], ...(w[2] === true ? { as_real: true } : {}) }))"
            in js)
    assert "fetch('/api/dagorlad/requests', { method: 'POST'" in js


# ── What Orodruin says (part 6): its verdict, the request's status — pulled by the watch ──────

def _plan_check(client) -> dict:
    r = client.get("/api/dagorlad/plan", params=[("wire", f"T1110.001@{GONDOLIN}")]).json()
    [check] = [c for c in r["checks"] if c["text"].startswith("Orodruin")]
    return check


def _contract(tmp_path, doc):
    d = tmp_path / "runs" / "glorfindel" / "orodruin"
    d.mkdir(parents=True, exist_ok=True)
    (d / "contract.json").write_text(json.dumps(doc))


def test_without_orodruins_verdict_the_page_says_unknown_here(client):
    check = _plan_check(client)
    assert check["ok"] is None and check["text"].startswith("Orodruin: unknown here")


def test_orodruins_verdict_as_it_published_it(client, tmp_path):
    _contract(tmp_path, {"verdict": "armed", "codes": [], "at": "2026-10-30T08:00:00+00:00"})
    assert _plan_check(client)["ok"] is True
    _contract(tmp_path, {"verdict": "passive", "codes": ["network_open"], "at": "2026-10-30T08:00:00+00:00"})
    check = _plan_check(client)
    assert check["ok"] is False and "network_open" in check["text"]


@pytest.mark.parametrize("doc", [
    {"verdict": "armed", "codes": [], "at": "2026-10-30T08:00:00+00:00", "subscription": "0000"},
    {"verdict": "armed", "codes": ["network_open"], "at": "2026-10-30T08:00:00+00:00"},
    "armed",
])
def test_a_verdict_not_of_its_shape_is_unknown_here(client, tmp_path, doc):
    _contract(tmp_path, doc)
    assert _plan_check(client)["ok"] is None


def test_the_requests_status_is_what_orodruin_published(client, tmp_path):
    rid = _post(client, ("T1110.001", GONDOLIN)).json()["request"]
    first = client.get(f"/api/dagorlad/requests/{rid}").json()
    assert first["written_here"] is True and first["status"] is None
    d = tmp_path / "runs" / "glorfindel" / "orodruin" / "requests"
    d.mkdir(parents=True)
    status = {"request": rid, "state": "running", "at": "2026-10-30T08:00:00+00:00", "codes": [],
              "wires": [{"rank": 1, "state": "running", "code": "", "runs": [], "result": ""}]}
    (d / f"{rid}.json").write_text(json.dumps(status))
    assert client.get(f"/api/dagorlad/requests/{rid}").json()["status"] == status
    (d / f"{rid}.json").write_text(json.dumps({**status, "target": GONDOLIN}))
    assert client.get(f"/api/dagorlad/requests/{rid}").json()["status"] is None
    assert client.get("/api/dagorlad/requests/..%2Fx").status_code in (400, 404)
    assert client.get("/api/dagorlad/requests/r-1").status_code == 400


# ── « Stop all » (part 7): the command, what it stops, what stays in flight ───────────────────

def _window(run_id, *, start, end=None, expires, targets=(GONDOLIN,), **extra):
    from eregion_core.exercise import exercises_dir
    d = exercises_dir()
    d.mkdir(parents=True, exist_ok=True)
    (d / f"{run_id}.json").write_text(json.dumps({
        "run_id": run_id, "injector": "annatar", "kind": "technique", "experiment": "T1110.001 ssh",
        "targets": [t.lower() for t in targets], "start": start, "end": end, "expires": expires,
        "destructive": False, **extra}))


def test_stop_all_gives_the_kill_what_it_stops_and_what_stays_in_flight(client):
    from datetime import datetime, timedelta, timezone
    now = datetime.now(timezone.utc)
    iso = lambda d: (now + d).isoformat()  # noqa: E731
    _window("open-1", start=iso(timedelta(minutes=-5)), expires=iso(timedelta(hours=1)),
            request="r-20261030T080000Z-abcdef")
    _window("grace-1", start=iso(timedelta(minutes=-30)), end=iso(timedelta(minutes=-5)),
            expires=iso(timedelta(hours=1)))
    _window("old-1", start=iso(timedelta(days=-2)), end=iso(timedelta(days=-2, minutes=10)),
            expires=iso(timedelta(days=-1)))
    s = client.get("/api/dagorlad/stop").json()
    assert s["command"] == "make orodruin-kill"
    assert [(w["run_id"], w["targets"], w["request"]) for w in s["stops"]] == [
        ("open-1", ["vm-celebrimbor-gondolin"], "r-20261030T080000Z-abcdef")]
    assert [w["run_id"] for w in s["grace"]] == ["grace-1"]
    assert len(s["in_flight"]) == 3 and "revokes nothing" in s["never"]


_SUB = "/subscriptions/00000000-0000-0000-0000-00000000abcd"


def test_stop_all_names_a_run_confined_to_its_dedicated_subscription_never_its_id(client):
    """STP1 (#2053): a run confined to its dedicated subscription (STS1) said by its id — a GUID — in the
    list of what the kill stops, open or in its grace. Named « dedicated subscription » by the window's
    confinement; a run without one keeps its VM's name, to the byte. M3124."""
    from datetime import datetime, timedelta, timezone
    now = datetime.now(timezone.utc)
    iso = lambda d: (now + d).isoformat()  # noqa: E731
    _window("sub-1", start=iso(timedelta(minutes=-5)), expires=iso(timedelta(hours=1)), targets=(_SUB,),
            confinement="stratus-subscription")
    _window("vm-1", start=iso(timedelta(minutes=-4)), expires=iso(timedelta(hours=1)))
    _window("sub-2", start=iso(timedelta(minutes=-30)), end=iso(timedelta(minutes=-5)),
            expires=iso(timedelta(hours=1)), targets=(_SUB + "/",), confinement="stratus-subscription")
    s = client.get("/api/dagorlad/stop").json()
    assert sorted((w["run_id"], w["targets"]) for w in s["stops"]) == [
        ("sub-1", ["dedicated subscription"]), ("vm-1", ["vm-celebrimbor-gondolin"])]
    assert [(w["run_id"], w["targets"]) for w in s["grace"]] == [("sub-2", ["dedicated subscription"])]
    assert "abcd" not in json.dumps(s)


@pytest.mark.parametrize("window, target, said", [
    # the confinement decides, never the target's shape alone: no confinement, the id as before (M6254)
    ({}, _SUB, "00000000-0000-0000-0000-00000000abcd"),
    # a confinement that is not one of exercise.CONFINEMENTS, or not a string: none (M3125)
    ({"confinement": "another-frame"}, _SUB, "00000000-0000-0000-0000-00000000abcd"),
    ({"confinement": ["stratus-subscription"]}, _SUB, "00000000-0000-0000-0000-00000000abcd"),
    # confined, a target that is not the subscription's scope keeps its name: a VM never said a subscription (M6255)
    ({"confinement": "stratus-subscription"}, GONDOLIN, "vm-celebrimbor-gondolin"),
    ({"confinement": "stratus-subscription"}, _SUB + "/resourcegroups/rg-x", "rg-x"),
    # confined and the scope, its case aside (M3124)
    ({"confinement": "stratus-subscription"}, _SUB.upper().replace("/SUBSCRIPTIONS/", "/Subscriptions/"),
     "dedicated subscription"),
])
def test_stop_all_names_the_subscription_by_the_confinement_and_the_scope_together(window, target, said):
    """STP1: both, never one of them — the window's confinement read by ``confinement_of`` and the
    target exactly ``/subscriptions/<id>``. M6254, M6255, M3124, M3125."""
    from eregion_console import board
    assert board.stop_target(window, target) == said


def test_stop_all_is_a_read_the_console_revokes_nothing():
    [route] = [r for r in api.app.routes if getattr(r, "path", "") == "/api/dagorlad/stop"]
    assert route.methods == {"GET"}
    js = (Path(api.__file__).parent / "static" / "dagorlad.js").read_text(encoding="utf-8")
    assert "stopAll()" in js and "getJSON('/api/dagorlad/stop')" in js


# ── LEV6 (#1668): the box « as a real incident », one per wire ─────────────────────────────────

def test_a_wire_ticked_as_a_real_incident_is_written_and_said_back(client):
    body = {"wires": [{"experiment": "T1110.001", "target": GONDOLIN, "as_real": True},
                      {"experiment": "vm-shutdown", "target": GONDOLIN, "as_real": False},
                      {"experiment": "T1486", "target": GONDOLIN}]}
    r = client.post("/api/dagorlad/requests", json=body)
    assert r.status_code == 200, r.text
    [path] = _requests()
    doc = json.loads(path.read_text())
    assert [w.get("as_real") for w in doc["wires"]] == [True, None, None]
    assert [w["as_real"] for w in r.json()["wires"]] == [True, False, False]
    assert [w.as_real for w in xr.load(path).wires] == [True, False, False]


@pytest.mark.parametrize("value", ["true", 1, 0, None, [], {"x": 1}])
def test_a_box_not_a_json_boolean_is_refused_nothing_written(client, value):
    r = client.post("/api/dagorlad/requests",
                    json={"wires": [{"experiment": "T1110.001", "target": GONDOLIN, "as_real": value}]})
    assert r.status_code == 400 and "as_real" in r.json()["error"]
    assert _requests() == []


def test_the_follow_says_the_box_of_the_request_and_of_its_window(client):
    from datetime import datetime, timedelta, timezone
    now = datetime.now(timezone.utc)
    body = {"wires": [{"experiment": "T1110.001", "target": GONDOLIN, "as_real": True},
                      {"experiment": "T1486", "target": GONDOLIN}]}
    rid = client.post("/api/dagorlad/requests", json=body).json()["request"]
    _window("run-a", start=(now - timedelta(minutes=2)).isoformat(),
            expires=(now + timedelta(hours=1)).isoformat(), request=rid, as_real=True)
    out = client.get(f"/api/dagorlad/requests/{rid}").json()
    by_rank = {w["rank"]: w for w in out["wires"]}
    assert (by_rank[1]["as_real"], by_rank[2]["as_real"]) == (True, False)
    assert by_rank[1]["run"] == "run-a" and by_rank[1]["window"]["as_real"] is True


# ── LEV6b (#1677): the same pair twice at case aside, refused before the plan; the follow's two
# disagreements, as the page draws them ────────────────────────────────────────────────────────

@pytest.mark.parametrize("second", [GONDOLIN.upper(), GONDOLIN.replace("vm-celebrimbor-gondolin", "VM-Celebrimbor-Gondolin"),
                                    GONDOLIN])
def test_the_same_pair_twice_at_case_aside_is_refused_before_judged_nothing_written(client, monkeypatch, second):
    """Two wires of one pair whose targets differ by their case only, their boxes different: a 400 that
    says why, before the plan is judged — never two boxes folded into one, never a 503 « not written »."""
    async def judged(pairs):
        raise AssertionError("judged: the same pair twice reached the plan")
    monkeypatch.setattr(api, "_judged", judged)
    body = {"wires": [{"experiment": "T1110.001", "target": GONDOLIN, "as_real": True},
                      {"experiment": "vm-shutdown", "target": GONDOLIN},
                      {"experiment": "T1110.001", "target": second, "as_real": False}]}
    r = client.post("/api/dagorlad/requests", json=body)
    assert r.status_code == 400, r.text
    assert r.json() == {"error": "wire 3: the same pair twice (its experiment and its target, the target's "
                                 "case aside) — nothing is written"}
    assert _requests() == []


def test_one_experiment_on_two_vms_or_two_on_one_is_never_the_same_pair(client):
    body = {"wires": [{"experiment": "T1110.001", "target": GONDOLIN, "as_real": True},
                      {"experiment": "T1110.001", "target": BREE},
                      {"experiment": "vm-shutdown", "target": GONDOLIN}]}
    r = client.post("/api/dagorlad/requests", json=body)
    assert "the same pair twice" not in r.text and r.status_code != 503


_ROW_FNS: list[str] = []


def _rows(*lines: dict) -> list[str]:
    """``chronoRow`` of dagorlad.js run as it is (tests/unit/js_engine.py: Node, else a headless
    Chromium), on the follow's lines; its neighbours that draw other cells are stubbed."""
    from . import js_engine
    if not _ROW_FNS:
        js = (Path(api.__file__).parent / "static" / "dagorlad.js").read_text(encoding="utf-8")
        _ROW_FNS.append(js_engine.take(js, "STATE_CHIP", "RESULT_CLS", "decisionCell", "chronoRow"))
    harness = ("const esc = s => String(s ?? '').replace(/[&<>\"']/g, c => ({ '&': '&amp;', '<': '&lt;', "
               "'>': '&gt;', '\"': '&quot;', \"'\": '&#39;' })[c]);\n"
               "const hms = s => String(s), pct = c => '', runLink = () => '';\n"
               "const lineResult = l => ({ text: '', style: '' });\n" + _ROW_FNS[0] +
               f"emit(JSON.stringify({json.dumps(list(lines))}.map(chronoRow)));\n")
    return json.loads(js_engine.run(harness))


def _line(as_real=None, window=None) -> dict:
    line = {"rank": 1, "experiment": "T1110.001", "target_name": "vm-celebrimbor-gondolin", "state": "running",
            "run": "run-a" if window is not None else None, "window": window}
    return {**line, **({} if as_real is None else {"as_real": as_real})}


def _said(row: str) -> tuple[bool, list[str]]:
    """Whether the row says « as a real incident », and its warnings."""
    return "as a real incident" in row, re.findall(r'class="r-warn">([^<]*)<', row)


def test_the_follow_draws_each_disagreement_of_the_box_and_says_the_path_never_the_outcome():
    """LEV6b (the relecture of LEV6, points 1 and 2): the request ticked and its window without the box —
    the lift follows the exercise's rule, without probation only if the exercise's proof holds
    (glorfindel/response/lift.py: ``exercise_proof``, case 4), so the page says that path and never
    « lifted as an exercise »; the window ticked and the request not — said too. Agreeing, or no window
    yet, nothing is warned."""
    ticked_unsaid, unticked_said, both, neither, no_window_yet = _rows(
        _line(True, {"state": "open"}), _line(False, {"state": "open", "as_real": True}),
        _line(True, {"state": "open", "as_real": True}), _line(None, {"state": "open"}), _line(True))
    assert _said(ticked_unsaid) == (True, ["its window does not say it: the lift follows the exercise's rule, "
                                           "without probation only if the exercise's proof holds"])
    assert "lifted as an exercise" not in ticked_unsaid
    assert _said(unticked_said) == (True, ['its window says "as a real incident", the request did not'])
    assert _said(both) == (True, []) and _said(no_window_yet) == (True, [])
    assert _said(neither) == (False, [])


# SEC11 (R-19): the bench's scope names its subscription (Scope.for_bench reads it) — the one of
# this file's targets; conftest removes the operator's.
@pytest.fixture(autouse=True)
def _bench_subscription(monkeypatch):
    monkeypatch.setenv("AZURE_SUBSCRIPTION_ID", "00000000-0000-0000-0000-000000000000")
