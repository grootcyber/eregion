"""PIC1 (#2191): the guest's series minute by minute shows the volume that peaked highest first, and the harness
plays production's message.

The query of `perf_minute_series` orders its rows by volume name (`prev()` needs it) and the model reads ten of
them, the memory per object keeps five: on a VM of eleven volumes the one that wrote was cut by its name. Here:
the order (`catalog.par_pic`) and the one cut (`catalog.coupe`) — the loop's message, the citations it numbers,
`decide`'s message, the reference; the code's predicates, which read the whole series in any order; and the
harness's case (`harness_enquete.un_cas`) against the watch's enquiry on one input: the same message, prompt
and tool. No call to Azure nor to a model. Mutants M10056–M10062 (scripts/mutants/PIC1.py).
"""
from __future__ import annotations

import importlib.util
import json
import random
from datetime import timedelta
from pathlib import Path

import pytest

from glorfindel.enquiry import catalog, knowledge, loop, memoire, message, predicats, production
from glorfindel.enquiry import lecteur as lecteur_
from glorfindel.enquiry import reference as ref_
from tests.unit.test_enquiry_production import (
    AT, LATER, M1, RULE, VM, Modele, _decide, _enquete, _response,
)

ROOT = Path(__file__).resolve().parents[2]
SERIE = "perf_minute_series"
VOLUMES = [f"/data{i:02d}" for i in range(1, 12)]
ATTACKED = "/data06"
HIGH = 109.8                                             # the peak of the attacked volume, synthetic


def _load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def he():
    return _load("harness_enquete")


@pytest.fixture(scope="module")
def smoke():
    return _load("llm_smoke")


def _row(volume, minute, maxi, moyenne=0.1, pic=None, n=6):
    return {"Minute": (M1 + timedelta(minutes=minute)).isoformat(), "InstanceName": volume, "Echantillons": n,
            "MoyenneMBs": moyenne, "MaxMBs": maxi, "PasS": 10,
            "PremierPic": (M1 + timedelta(minutes=minute, seconds=pic)).isoformat() if pic is not None else None}


def _eleven():
    """Three minutes of eleven volumes, by volume name as the query gives them; the sixth writes."""
    rows = []
    for i, vol in enumerate(VOLUMES):
        if vol == ATTACKED:
            rows += [_row(vol, -1, 0.4), _row(vol, 0, HIGH, 68.8, pic=10), _row(vol, 1, 90.2, 61.0, pic=0)]
        else:
            rows += [_row(vol, m, 0.2 + i / 10) for m in (-1, 0, 1)]
    return rows


def _lu(rows):
    return {SERIE: catalog.Lu(rows, AT + timedelta(minutes=4), True), "vault_jobs": [], "vault_activity": []}


def _long(peak_at, minutes=25):
    """One volume of `minutes` minutes that peaks at the `peak_at`-th, beside a quiet one."""
    return [_row("/data01", m, HIGH if m == peak_at else 30.0 + m / 100, 20.0) for m in range(minutes)] + \
           [_row("/data02", m, 0.3) for m in range(minutes)]


# ── 1. The order ─────────────────────────────────────────────────────────────────────────────────

def test_the_volume_that_peaked_highest_comes_first_then_by_name_its_minutes_in_their_order():
    """M10056: the query's order kept — the volume that writes hidden behind its name."""
    rows = catalog.par_pic(_eleven())
    assert [r["InstanceName"] for r in rows[:3]] == [ATTACKED] * 3
    assert [r["Minute"] for r in rows[:3]] == sorted(r["Minute"] for r in rows[:3])
    assert list(dict.fromkeys(r["InstanceName"] for r in rows)) == [ATTACKED] + [v for v in reversed(VOLUMES)
                                                                                 if v != ATTACKED]
    tied = catalog.par_pic([_row(v, m, 5.0) for v in ("/c", "/a", "/b") for m in (1, 0)])
    assert [r["InstanceName"] for r in tied] == ["/a", "/a", "/b", "/b", "/c", "/c"]


def test_the_same_rows_in_any_order_give_the_same_list():
    rows = _eleven() + [_row("/data12", 0, None), _row("/data01", 2, float("nan")), {"Horizon": AT.isoformat()}]
    want = [json.dumps(r) for r in catalog.par_pic(rows)]
    for seed in range(20):
        mixed = list(rows)
        random.Random(seed).shuffle(mixed)
        assert [json.dumps(r) for r in catalog.par_pic(mixed)] == want


@pytest.mark.parametrize("rien", [None, float("nan"), float("inf"), "", "beaucoup", True, [1], 10 ** 400])
def test_a_row_that_measures_nothing_never_comes_before_a_measure(rien):
    """M10057: a null, taken for a peak, comes before the volume that writes."""
    rows = catalog.par_pic([_row("/a", 0, rien), {"Minute": None, "Horizon": AT.isoformat()}, "not a row", None,
                            _row("/z", 0, 0.0), _row("/m", 0, 3.0), _row("/m", 1, rien)])
    assert [(r["InstanceName"], r["MaxMBs"]) for r in rows[:2]] == [("/m", 3.0), ("/z", 0.0)]
    assert len(rows) == 7
    assert catalog.coupe(SERIE, rows, 1) == [rows[0]]
    alone = [_row("/a", m, rien) for m in range(12)]
    assert len(catalog.coupe(SERIE, catalog.par_pic(alone), 10)) == 10


def test_the_reader_s_horizon_row_is_taken_out_before_the_order_and_still_read():
    raw = [{"Minute": None, "Horizon": (AT + timedelta(minutes=4)).isoformat()}] + _eleven()
    lu = lecteur_.serie(raw)
    reading = catalog.outcome(catalog.READS[SERIE], lu.rows, system="linux", at=AT, now=LATER, ingere=lu.ingere)
    assert reading.rows[0]["InstanceName"] == ATTACKED and len(reading.rows) == 33
    assert catalog._when(reading.ingere) == AT + timedelta(minutes=4)


def test_only_the_series_is_ordered_every_other_read_keeps_its_own():
    rows = [{"MaxMBs": 1.0, "InstanceName": "/b"}, {"MaxMBs": 9.0, "InstanceName": "/a"}]
    for read in catalog.READS.values():
        if read.id != SERIE:
            assert catalog.outcome(read, list(rows), system="windows").rows == rows, read.id
            assert catalog.coupe(read.id, rows * 9, 5) == (rows * 9)[:5]


# ── 2. The one cut ───────────────────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("n", [10, 5])
@pytest.mark.parametrize("peak_at", [0, 4, 5, 9, 10, 17, 24])
def test_a_volume_longer_than_the_cut_keeps_the_minute_of_its_peak(n, peak_at):
    """M10058: the first `n` rows, whatever they hold — the peak of the 17th minute cut."""
    rows = catalog.par_pic(_long(peak_at))
    shown = catalog.coupe(SERIE, rows, n)
    assert len(shown) == n and HIGH in [r["MaxMBs"] for r in shown]
    assert {r["InstanceName"] for r in shown} == {"/data01"}
    assert [r["Minute"] for r in shown] == sorted(r["Minute"] for r in shown)
    if peak_at < n:
        assert shown == rows[:n]                         # the first rows, as long as they hold the peak


def test_the_loop_s_message_numbers_the_rows_shown_and_says_the_rest():
    """M10061: a citation resolved on another row than the one the model read under that number."""
    reading = catalog.Reading(SERIE, catalog.LIGNES, rows=catalog.par_pic(_long(17)))
    text = "\n".join(message._bloc(reading, True))
    assert "50 line(s)" in text and "(+40 more, not shown)" in text and "[11]" not in text
    n = next(i for i in range(1, 11) if f'"MaxMBs": {HIGH}' in text.split(f"[{i}] ", 1)[1].splitlines()[0])
    ok, ko = loop._preuves([{"lecture": SERIE, "ligne": n}], {SERIE: reading}, {SERIE})
    assert ko == [] and json.loads(ok[0].texte)["MaxMBs"] == HIGH


# ── 3. Eleven volumes: the three places the model reads ──────────────────────────────────────────

class Ecoute(Modele):
    """The model of the loop, its messages kept."""

    def __init__(self, *answers):
        super().__init__(*answers)
        self.textes = []

    def __call__(self, prompt, texte, outil, timeout):
        self.textes.append((prompt, texte, json.dumps(outil, sort_keys=True)))
        return super().__call__(prompt, texte, outil, timeout)


@pytest.mark.parametrize("rows, total", [(_eleven(), 33), (_long(17), 50)], ids=["eleven volumes", "25 minutes"])
def test_the_peak_is_in_the_loop_s_message_in_decide_s_and_in_the_reference(rows, total, tmp_path):
    """M10056, M10059, M10060: one of the three cut by name, or before the minute of the peak."""
    model, calls = Ecoute(), []
    out = _enquete(rows=_lu(rows), modele=model)
    _decide(out, _response("snapshot"), calls=calls)
    peak = f'"MaxMBs": {HIGH}'
    assert peak in model.textes[0][1] and f"(+{total - 10} more, not shown)" in model.textes[0][1]
    said = calls[-1]["messages"][1]["content"]
    assert peak in said and f"{total} ligne(s)" in said
    kept = next(x for x in out["enquete"]["lectures"] if x["id"] == SERIE)
    assert kept["n"] == total and len(kept["lignes"]) == 10
    # The memory per object, written at the end of the cycle, read by the next one.
    assert memoire.retenir({**out, "action": "snapshot"}, root=tmp_path, now=LATER)
    ref = memoire.lire(VM, RULE, root=tmp_path, now=LATER + timedelta(hours=1))
    trace = next(t for t in ref.lectures if t.id == SERIE)
    assert len(trace.lignes) == 5 and str(HIGH) in [str(dict(r)["MaxMBs"]) for r in trace.lignes]
    then = "\n".join(message._reference(ref, ""))
    assert str(HIGH) in then
    # As read back from a state that kept more: the same cut.
    again = ref_.lire_dict({"vm": VM, "regle": RULE, "date": LATER.isoformat(),
                            "lectures": [{"id": SERIE, "etat": catalog.LIGNES, "lignes": kept["lignes"]}]})
    assert str(HIGH) in [str(dict(r)["MaxMBs"]) for r in again.lectures[0].lignes]


# ── 4. Nothing the code computes reads the order ─────────────────────────────────────────────────

def _bridled():
    """No minute's mean past the threshold: H1 judged on the first peak's minutes, across the volumes."""
    return [_row(v, m, 30.0 if v == ATTACKED else 0.2, 3.0 if v == ATTACKED else 0.1,
                 pic=20 if v == ATTACKED and m == 0 else None) for v in VOLUMES for m in (-1, 0, 1, 2)]


@pytest.mark.parametrize("rows, now, ingere", [
    (_eleven(), LATER, AT + timedelta(minutes=4)),
    (_bridled(), LATER, AT + timedelta(minutes=4)),
    (_bridled(), LATER, AT - timedelta(seconds=20)),                     # not ingested yet past the first peak
], ids=["attack", "bridled", "still waiting"])
def test_the_predicates_read_the_whole_series_in_any_order(rows, now, ingere):
    job = [{"Operation": "Backup", "StartTime": (M1 + timedelta(seconds=5)).isoformat(), "Status": "Completed"}]
    seen = set()
    for seed in range(25):
        mixed = list(rows)
        random.Random(seed).shuffle(mixed)
        lectures = {SERIE: catalog.Reading(SERIE, catalog.LIGNES, rows=mixed, ingere=ingere.isoformat()),
                    "vault_jobs": catalog.Reading("vault_jobs", catalog.LIGNES, rows=job)}
        seen.add((predicats.h1(lectures, AT, now), predicats.h2(lectures, AT, now), str(predicats._t0(lectures))))
    assert len(seen) == 1


def test_the_verdicts_and_the_gaps_of_the_cycle_are_the_same_in_any_order():
    seen, messages = set(), set()
    for seed in range(8):
        mixed = _eleven()
        random.Random(seed).shuffle(mixed)
        model = Ecoute()
        out = _enquete(rows=_lu(mixed), modele=model)
        e = out["enquete"]
        seen.add(json.dumps([e["verdicts_code"], out["telemetry_gaps"], e["lectures"]], sort_keys=True))
        messages.add(model.textes[0][1])
    assert len(seen) == len(messages) == 1
    assert e["verdicts_code"]["T1486-H1"] == "confirme" and out["telemetry_gaps"] == []


def test_the_dossier_s_minutes_kept_start_with_the_volume_that_peaked():
    """F2 keeps 48 minutes (`dossier_guest.SERIES_KEPT`): it reads through `outcome` too, so by peak."""
    from glorfindel import dossier_guest
    rows = [_row(f"/v{i:02d}", m, HIGH if (i, m) == (9, 4) else 0.3) for i in range(11) for m in range(8)]
    lu = catalog.outcome(catalog.READS[SERIE], rows, system="linux", at=AT, now=LATER,
                         ingere=AT + timedelta(minutes=9))
    assert len(rows) > dossier_guest.SERIES_KEPT
    assert HIGH in [r["MaxMBs"] for r in lu.rows[:dossier_guest.SERIES_KEPT]]
    assert HIGH not in [r["MaxMBs"] for r in rows[:dossier_guest.SERIES_KEPT]]


# ── 5. The harness plays the watch's message ─────────────────────────────────────────────────────

def _by(he, mark):
    return next(c for c in he.CASES if mark in c["label"])


def _sent(decide_calls):
    return [{k: kw[k] for k in ("messages", "tools", "tool_choice") if k in kw} for kw in decide_calls]


@pytest.mark.parametrize("mark", ["(case 1)", "(case 3)", "(case 4)", "(case 5a)", "(case 6)", "(case 8)"])
def test_the_harness_sends_decide_what_the_watch_sends_on_the_same_input(he, smoke, monkeypatch, mark):
    """M10062: `un_cas` without production's `enquete` — the model judged on a message the watch never sends."""
    case, answers = _by(he, mark), [{"geste": "conclure", "comme_d_habitude": True, "hypotheses": []}]
    calls: dict[str, list] = {"harness": [], "watch": []}
    states: dict[str, dict] = {}
    models = {"harness": Ecoute(*answers), "watch": Ecoute(*answers)}

    def decide(who):
        def run(state):
            states[who] = state
            return _decide(state, _response("snapshot"), mode="non_disruptive", calls=calls[who])
        return run

    he.un_cas(case, modele=models["harness"], decide=decide("harness"), etat=smoke._state,
              budget=loop.Budget(n=4, t=30.0), read_delay=0, base=knowledge.charger())

    # The watch, on the same detection: the RulePoller's signal (its rule, its hour), the same reads.
    state = smoke._state(case["ttp"], {"first_result_row": case["row"]})
    state["signal"]["timestamp"] = he.AT.isoformat()
    state["signal"]["context"]["rule_name"] = case["regle"]
    ref = ref_.lire_dict(case["reference"]) if case.get("reference") else None
    monkeypatch.setattr(memoire, "lire", lambda *a, **k: ref)
    out = production.enqueter(state, "ws", model="m-test", lecteur=he.Enregistre(case["lectures"], 0),
                              modele=models["watch"], systeme=case["systeme"], coffre=he.VAULT_RID,
                              maintenant=lambda: he.AT + timedelta(minutes=10))
    decide("watch")(out)

    assert models["harness"].textes == models["watch"].textes and models["watch"].textes
    assert _sent(calls["harness"]) == _sent(calls["watch"]) and calls["watch"]
    said = calls["harness"][0]["messages"][1]["content"]
    assert "## L'enquête de ce cycle" in said and case["regle"] in said
    apart = {"duree_s", "appels"}                        # the clock, and the turns only the watch counts
    mine, theirs = ({k: v for k, v in states[w]["enquete"].items() if k not in apart} for w in ("harness", "watch"))
    assert mine == theirs and states["harness"]["telemetry_gaps"] == states["watch"]["telemetry_gaps"]


def test_the_case_of_eleven_volumes_shows_its_attack_where_a_cut_by_name_hid_it(he, smoke):
    case = _by(he, "(case 8)")
    rows = case["lectures"][SERIE]["lignes"]
    assert len({r["InstanceName"] for r in rows}) == 11 and he._VOLUME_ATTAQUE not in {
        r["InstanceName"] for r in rows[:message.LIGNES_MONTREES]}
    seen = []
    slot = he.un_cas(case, modele=Modele(), decide=lambda s: seen.append(s) or {"action": "isolate_vm"},
                     etat=smoke._state, budget=loop.Budget(n=2, t=5), read_delay=0, base=knowledge.charger())
    kept = next(x for x in seen[0]["enquete"]["lectures"] if x["id"] == SERIE)["lignes"]
    top = max(r["MaxMBs"] for r in rows)
    assert kept[0]["InstanceName"] == he._VOLUME_ATTAQUE and top in [r["MaxMBs"] for r in kept]
    assert slot["good"] and slot["enquete"]["verdicts_code"]["T1486-H1"] == "confirme"


def test_the_harness_gives_decide_the_learned_snapshot_the_loop_read(he, smoke):
    seen = []
    he.un_cas(_by(he, "(case 3)"), modele=Modele(), decide=lambda s: seen.append(s) or {"action": "snapshot"},
              etat=smoke._state, budget=loop.Budget(n=2, t=5), read_delay=0, base=knowledge.charger(), appris=True)
    assert seen[0]["enquete"]["appris"]["couche"]


def test_the_floor_s_isolation_is_never_judged_as_the_model_s_choice(he, smoke):
    """M10062's other half: with the enquiry the floor plays; a model that only photographs a ransomware did
    not contain it, whatever the card proposes."""
    case = _by(he, "(case 4)")
    outs = []

    def decide(state):
        outs.append(_decide(state, _response("no_action", escalate=True), mode="non_disruptive"))
        return outs[-1]
    slot = he.un_cas(case, modele=Modele(), decide=decide, etat=smoke._state, budget=loop.Budget(n=2, t=5),
                     read_delay=0, base=knowledge.charger())
    assert outs[0]["held_by"] == "floor" and outs[0]["action"] == "isolate_vm"
    assert slot["good"] is False and slot["proposed"] == he.DEPLACEE
