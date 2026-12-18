"""ENQ6a (#1312; `docs/design/enquete-raisonnee.md` §3.3, §3.4, §8, §13): the learning loop of the enquiry, its
human part.

- **The events** (`glorfindel/enquiry/apprentissage.py`): the cycle's (the model's citations, 0.1; the code's
  verdicts, by the weakest author they read), the human's (a verdict on a hypothesis, the card's verdict read as
  the truth it says), the bench's (an exercise whose proposed verdict was confirmed, VP1), the dossier's (F1a) —
  appended to the store and never rewritten.
- **The verdict per hypothesis** (`glorfindel/hypothesis_verdict.py`): the console and the bot
  (`glorfindel/bot_hypotheses.py`), the same path as a card's verdict, never a write to Azure, escaped.
- **What relaxes, by its two paths** (`glorfindel/enquiry/relache.py`): the bench's general lesson, a PR's text
  prepared, never pushed; a human's lesson proper to the environment, a card of the client's layer, narrow and
  dated; relaxing is always confirmed, tightening applies alone; a grave technique is never relaxed (§7.3).
- **What the model sees**: the seed, to the byte, with a base that learned.

No call to Azure nor to a model (`dry_run` where a cycle runs; the reads and the model replaced). Mutants
M8410–M8419 (scripts/mutants/ENQ6a.py) are measured here.
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import sqlite3
from datetime import datetime, timedelta, timezone

import pytest

from glorfindel import agent, escalations, hypothesis_verdict, verdict_cause
from glorfindel.enquiry import apprentissage as ap
from glorfindel.enquiry import decision, evolutions, interrupteur, knowledge, relache
from tests.unit import js_engine
from tests.unit.test_enquiry_production import (
    AT, ROOT, RULE, SUB, VM, _decide, _enquete, _response, _state,
)

NOW = datetime(2026, 11, 29, 12, 0, tzinfo=timezone.utc)
CITED = [{"id": "T1486-H1", "verdict": "infirme", "lectures": ["perf_minute_series"]},
         {"id": "T1486-H2", "verdict": "confirme", "lectures": ["perf_minute_series", "vault_jobs"]}]


def _cycle(**kw):
    """A cycle of the watch with its enquiry (GLORFINDEL_ENQUIRY=loop) decided: the model cites H1 and H2."""
    return _decide(_enquete(), _response("no_action", escalate=True, hypotheses=kw.pop("hypotheses", CITED)))


def _card(state=None, **fields) -> dict:
    """A card of that cycle, as the watch records it — its enquiry's hypotheses on it (`decision.carte`)."""
    state = state or _cycle()
    rid = fields.pop("resource_id", VM)
    esc_id = escalations.record(fields.pop("signal_id", state["signal"]["signal_id"]), rid,
                                fields.pop("action", "isolate_vm"), fields.pop("escalation_type", "floor_proposal"),
                                "x", rule_name=RULE, ttp="T1486", enquete=interrupteur.carte(state), **fields)
    return escalations.card_of(esc_id)


def _store(tmp_path=None):
    return evolutions.Evolutions(tmp_path / "k.sqlite" if tmp_path else None)


def _h(hid: str) -> knowledge.Hypothese:
    return next(h for h in ap.base().fiches["T1486"].hypotheses if h.id == hid)


def _evolved(lecons) -> dict:
    return {v.id: v for v in knowledge.evolutions(ap.base().fiches["T1486"], ap.derniers(lecons))}


def _judge_card(card: dict, verdict: str, cause: str | None = None) -> dict:
    return escalations.set_verdict(card["id"], verdict, "", cause=cause)


# ── 1. The cycle's events (§8.1) ──────────────────────────────────────────────────────────────────

def test_the_cycles_events_are_the_models_citations_and_the_codes_verdicts_each_by_its_source(tmp_path):
    state = _cycle()
    got = {(le.hypothese, le.genre): le for le in ap.du_cycle(state)}
    ref = f"cycle:{state['signal']['signal_id']}"
    assert got[("T1486-H1", "modele")].verdict == "contredit" and got[("T1486-H1", "modele")].ref == ref
    assert got[("T1486-H2", "modele")].verdict == "confirme"
    # the code's verdicts, by its predicate, on the rows of Perf (the guest's): weighed as the guest's facts
    assert got[("T1486-H1", "lecture")].verdict == "confirme" and got[("T1486-H2", "lecture")].verdict == "contredit"
    assert knowledge.poids("lecture", got[("T1486-H1", "lecture")].auteur) == 0.2
    assert knowledge.poids("modele") == 0.1 and knowledge.poids("lecture", "plateforme") == 0.5
    assert all(not le.accord for le in got.values())
    store = _store(tmp_path)
    assert ap.au_cycle(state, store) == len(got) and ap.au_cycle(state, store) == 0     # once per occasion
    assert {le.ref for le in store.lire()[0]} == {ref}                                   # never a VM (Q9)


def test_the_watch_writes_the_cycles_events_at_the_end_of_the_cycle_never_in_dry_run():
    state = _cycle()
    interrupteur.retenir({**state, "dry_run": True})
    assert not evolutions.MAGASIN.exists()
    interrupteur.retenir(state)
    lecons, refus = evolutions.lire_seul()
    assert refus == [] and {le.genre for le in lecons} == {"modele", "lecture"}
    interrupteur.retenir({**_state(), "dry_run": False})                  # `fixed`: no enquiry, nothing more
    assert len(evolutions.lire_seul()[0]) == len(lecons)


def test_a_guest_fact_counts_and_never_changes_a_state(tmp_path):
    """M8412: the code's verdict on the guest's rows (Perf) taken for a human's — five cycles contest H2."""
    lecons = []
    for i in range(5):
        state = _cycle()
        state["signal"] = {**state["signal"], "signal_id": f"sig-{i}"}
        lecons += ap.du_cycle(state)
    h2 = _evolved(lecons)["T1486-H2"]
    assert h2.contradictions == pytest.approx(1.0)              # counted, 0.2 each: what tightens applies alone
    assert h2.etat == "mesuree"                                 # never a state: only the bench and a human


# ── 2. The verdict per hypothesis (Q6): the card's path, never Azure ──────────────────────────────

def test_a_verdict_on_a_hypothesis_goes_by_the_cards_path_never_azure(monkeypatch):
    from eregion_console import judging
    import glorfindel.actions as actions

    def no_azure(*a, **k):
        raise AssertionError("a verdict on a hypothesis never reaches Azure")
    monkeypatch.setattr(actions, "AzureConnector", no_azure)
    card = _card()
    out = asyncio.run(judging.set_hypothesis_verdict(card["id"], "T1486-H2", {"verdict": "wrong", "note": "n"}))
    assert out == {"ok": True, "hypothese": "T1486-H2", "verdict": "wrong"}
    stored = escalations.card_of(card["id"])
    assert stored["hypothesis_verdicts"]["T1486-H2"]["verdict"] == "wrong"
    assert "verdict" not in stored and stored["status"] == "pending"     # the card's own verdict untouched
    assert "error" in asyncio.run(judging.set_hypothesis_verdict(card["id"], "T1486-H99", {"verdict": "right"}))
    assert "error" in asyncio.run(judging.set_hypothesis_verdict(card["id"], "T1486-H1", {"verdict": "maybe"}))
    with pytest.raises(ValueError):
        hypothesis_verdict.set_hypothesis_verdict(card["id"], "<b>x</b>", "right")


def test_a_forged_verdict_never_relaxes():
    """M8410: a verdict on a hypothesis written with an accord — a console's word relaxes alone."""
    card = _card()
    hypothesis_verdict.set_hypothesis_verdict(card["id"], "T1486-H2", "right")     # credit to what relaxes
    hypothesis_verdict.set_hypothesis_verdict(card["id"], "T1486-H1", "wrong")     # credit taken from what tightens
    lecons = ap.du_carte(escalations.card_of(card["id"]))
    assert {(le.hypothese, le.genre, le.verdict) for le in lecons} >= {
        ("T1486-H2", "verdict", "confirme"), ("T1486-H1", "verdict", "contredit")}
    assert all(not le.accord for le in lecons)
    ev = _evolved(lecons)
    assert ev["T1486-H2"].confirmations == 0 and len(ev["T1486-H2"].en_attente_accord) == 1
    assert ev["T1486-H1"].contradictions == 0 and ev["T1486-H1"].etat == "mesuree"   # never contested alone


def test_relaxing_waits_for_a_human_and_tightening_applies_alone():
    card = _card()
    hypothesis_verdict.set_hypothesis_verdict(card["id"], "T1486-H2", "wrong")     # the benign explanation misled
    ev = _evolved(ap.du_carte(escalations.card_of(card["id"])))
    assert ev["T1486-H2"].etat == "contestee" and ev["T1486-H2"].contradictions == pytest.approx(0.8)
    assert ev["T1486-H2"].en_attente_accord == ()


def test_the_cards_verdict_is_read_as_the_truth_it_says_on_what_the_code_settled():
    card = _card()                          # a floor's card: isolate_vm proposed — judged right, a real attack
    _judge_card(card, "right")
    got = {(le.hypothese, le.genre): le.verdict for le in ap.du_carte(escalations.card_of(card["id"]))}
    # H1 (the code: confirmed) pointed at the attack; H2 (the code: infirmed) too — both right
    assert got == {("T1486-H1", "verdict"): "confirme", ("T1486-H2", "verdict"): "confirme"}
    _judge_card(card, "wrong", verdict_cause.FALSE_ALARM)            # a false alarm: both misled
    got = {(le.hypothese, le.genre): le.verdict for le in ap.du_carte(escalations.card_of(card["id"]))}
    assert got == {("T1486-H1", "verdict"): "contredit", ("T1486-H2", "verdict"): "contredit"}
    _judge_card(card, "unsure")
    assert ap.du_carte(escalations.card_of(card["id"])) == []
    hypothesis_verdict.set_hypothesis_verdict(card["id"], "T1486-H1", "unsure")     # said, taught nothing
    assert ap.du_carte(escalations.card_of(card["id"])) == []



@pytest.mark.parametrize("hand", [5, True, {"a": 1}, "abc"])
def test_a_stored_card_whose_hypotheses_are_not_a_list_teaches_nothing_never_raises(hand):
    """DOS12b (#2074): the watch's pass reads the stored cards (du_carte) — an enquiry whose hypotheses are not a
    list (a line written by hand) shows none: no event, never a TypeError that stops the pass. A list as before.
    M2338."""
    card = _card()
    hypothesis_verdict.set_hypothesis_verdict(card["id"], "T1486-H2", "wrong")
    judged = _judge_card(card, "right")
    assert {le.hypothese for le in ap.du_carte(judged)} == {"T1486-H1", "T1486-H2"}
    assert ap.du_carte({**judged, "enquete": {**judged["enquete"], "hypotheses": hand}}) == []

# ── 3. The bench, with the confirmed verdict only; an exercise never teaches « it is an exercise » ──

def _exercise_card(**kw) -> dict:
    return _card(source="exercise", exercise_run="run-ex-1", **kw)


def _confirmed(card: dict) -> dict:
    escalations.note_proposals({card["id"]: {"proposed": {"verdict": "right", "drill": "d", "rule": RULE}}})
    return escalations.confirm_proposed(card["id"])


def test_a_bench_lesson_needs_the_verdict_confirmed():
    """M8415: an exercise's card judged by hand taken for the bench."""
    card = _exercise_card()
    assert ap.du_carte(card) == []                                           # nothing proposed nor judged
    by_hand = _judge_card(card, "right")
    assert not ap.banc_confirme(by_hand) and [le for le in ap.du_carte(by_hand) if le.genre == "banc"] == []
    escalations.resolve(card["id"])
    other = _confirmed(_exercise_card(signal_id="sig-other"))
    got = {(le.hypothese, le.genre, le.verdict, le.ref) for le in ap.du_carte(other)}
    assert got == {("T1486-H1", "banc", "confirme", f"banc:{other['id']}"),
                   ("T1486-H2", "banc", "confirme", f"banc:{other['id']}")}
    assert knowledge.poids("banc") == 1.0


def test_an_exercise_never_teaches_that_it_is_an_exercise():
    """M8411: an exercise's card judged « wrong, a false alarm » by hand — « it was only an exercise » — read
    as the truth: the benign explanation credited, the indicator of the attack discredited."""
    card = _judge_card(_exercise_card(), "wrong", verdict_cause.FALSE_ALARM)
    assert ap.du_carte(card) == []
    escalations.resolve(card["id"])
    confirmed = _confirmed(_exercise_card(signal_id="sig-bench"))
    for le in ap.du_carte(confirmed):          # the truth of an exercise is the attack it declared, never a window
        assert "exercise" not in f"{le.ref}{le.texte}" and "run-ex-1" not in le.ref
    assert ap.du_cycle({**_cycle(), "signal": {**_cycle()["signal"], "source": "exercise"}}) == ap.du_cycle(_cycle())


# ── 4. The dossier as a source (§8.3) ─────────────────────────────────────────────────────────────

def _dossier(etat, jobs=(), auteur="plateforme"):
    return {"signal_id": "sig-dos", "ttp": "T1486", "faits": [
        {"code": "F1a", "id": "backup_job", "etat": etat, "auteur": auteur,
         "valeurs": {"liste": [dict(j) for j in jobs]}}]}


def test_the_dossiers_vault_job_speaks_of_h2_by_its_author():
    near = {"operation": "Backup", "status": "Completed", "start": AT.isoformat(), "ecart_s": -120}
    far = {"operation": "Backup", "status": "Completed", "start": AT.isoformat(), "ecart_s": -1500}
    [credit] = ap.du_dossier(_dossier("lu", [near]))
    assert (credit.hypothese, credit.genre, credit.verdict, credit.ref) == ("T1486-H2", "dossier", "confirme",
                                                                          "dossier:sig-dos")
    assert knowledge.poids(credit.genre, credit.auteur) == 0.5
    assert [le.verdict for le in ap.du_dossier(_dossier("lu", [far]))] == ["contredit"]
    assert [le.verdict for le in ap.du_dossier(_dossier("vide"))] == ["contredit"]
    assert ap.du_dossier(_dossier("en_attente")) == [] and ap.du_dossier(_dossier("illisible")) == []
    assert ap.du_dossier({**_dossier("vide"), "ttp": "T1110"}) == []
    ev = _evolved([credit])["T1486-H2"]
    assert ev.etat == "mesuree" and len(ev.en_attente_accord) == 1     # a fact relaxes nothing alone


# ── 5. Appended, never rewritten ──────────────────────────────────────────────────────────────────

def test_an_event_is_never_rewritten_a_later_word_is_a_new_one(tmp_path):
    """M8413: the store's trigger against a rewrite gone — the first word of the human erased by the second."""
    store = _store(tmp_path)
    card = _card()
    hypothesis_verdict.set_hypothesis_verdict(card["id"], "T1486-H2", "right")
    assert ap.passe(store, now=NOW)["ajoutes"] == 1
    hypothesis_verdict.set_hypothesis_verdict(card["id"], "T1486-H2", "wrong")
    assert ap.passe(store, now=NOW)["ajoutes"] == 1 and ap.passe(store, now=NOW)["ajoutes"] == 0
    rows, _ = store.lire()
    assert [le.verdict for le in rows if le.genre == "verdict"] == ["confirme", "contredit"]     # both kept
    assert [le.verdict for le in ap.derniers(rows)] == ["contredit"]                             # the last word
    conn = sqlite3.connect(store.path)
    with pytest.raises(sqlite3.DatabaseError):
        conn.execute("UPDATE evenements SET verdict = 'confirme'")
    with pytest.raises(sqlite3.DatabaseError):
        conn.execute("DELETE FROM evenements")
    conn.close()
    assert [le.verdict for le in store.lire()[0] if le.genre == "verdict"] == ["confirme", "contredit"]


def test_the_watchs_pass_reports_the_verdicts_every_minute_never_in_dry_run():
    import threading
    from types import SimpleNamespace
    from glorfindel.terminal import GlorfindelConsole
    from glorfindel.watch.local_reads import LocalReads
    card = _card()
    hypothesis_verdict.set_hypothesis_verdict(card["id"], "T1486-H2", "wrong")
    hk = SimpleNamespace(dry_run=True, console=GlorfindelConsole(), _output_lock=threading.Lock())
    LocalReads._learn(hk)
    assert not evolutions.MAGASIN.exists()                                    # --dry-run: nothing written
    hk.dry_run = False
    LocalReads._learn(hk)
    assert [(le.hypothese, le.genre, le.verdict) for le in evolutions.lire_seul()[0]] == [
        ("T1486-H2", "verdict", "contredit")]
    assert ap.passe(cartes=[], dossiers=[])["ajoutes"] == 0                   # nothing new: nothing appended


# ── 6. What relaxes, by its two paths (§3.4, Q3) ──────────────────────────────────────────────────

def test_a_verdict_withdrawn_is_withdrawn_from_the_base_and_its_proposal_closed(tmp_path):
    """M8457: the withdrawal ignored — back to « unsure », the former word stays the last; M8459: the proposal of
    a lesson whose verdicts were withdrawn left pending, to be accepted in silence."""
    store = _store(tmp_path)
    card = _card()
    hypothesis_verdict.set_hypothesis_verdict(card["id"], "T1486-H2", "right")
    [lesson_id] = ap.passe(store, now=NOW)["cartes"]
    hypothesis_verdict.set_hypothesis_verdict(card["id"], "T1486-H2", "unsure")
    done = ap.passe(store, now=NOW)
    assert done["ajoutes"] == 1 and done["fermees"] == [lesson_id] and done["cartes"] == []
    rows, _ = store.lire()
    assert [le.verdict for le in rows if le.hypothese == "T1486-H2" and le.genre == "verdict"] == ["confirme", "retire"]
    h2 = _evolved(rows)["T1486-H2"]
    assert (h2.confirmations, h2.contradictions, h2.en_attente_accord, h2.etat) == (0, 0, (), "mesuree")
    closed = escalations.card_of(lesson_id)
    assert closed["status"] == "resolved" and closed["resolution"] == relache.RETIREE
    with pytest.raises(ValueError):
        hypothesis_verdict.accept_lesson(lesson_id, 7)
    assert ap.passe(store, now=NOW) == {"ajoutes": 0, "cartes": [], "fermees": []}


def test_a_card_verdict_withdrawn_takes_back_what_it_contested(tmp_path):
    """M8457: a false alarm, then « unsure » — H2 stays contested by a verdict no one gives any more."""
    store = _store(tmp_path)
    card = _card()
    _judge_card(card, "wrong", verdict_cause.FALSE_ALARM)
    ap.passe(store, now=NOW)
    assert _evolved(store.lire()[0])["T1486-H2"].etat == "contestee"
    _judge_card(card, "unsure")
    ap.passe(store, now=NOW)
    ev = _evolved(store.lire()[0])
    assert ev["T1486-H2"].etat == "mesuree" and ev["T1486-H2"].contradictions == 0
    assert {le.verdict for le in ap.derniers(store.lire()[0])} == {"retire"}


def test_an_exercises_verdict_on_a_hypothesis_teaches_nothing(tmp_path):
    """M8456: a verdict on a hypothesis of an exercise's card read as the human's — « it was only an exercise »
    relaxes H2 on the bench's VM."""
    store = _store(tmp_path)
    card = _exercise_card()
    hypothesis_verdict.set_hypothesis_verdict(card["id"], "T1486-H2", "right")
    assert ap.du_carte(escalations.card_of(card["id"])) == []
    assert ap.passe(store, now=NOW) == {"ajoutes": 0, "cartes": [], "fermees": []}
    confirmed = _confirmed(escalations.card_of(card["id"]))         # the bench's, by the declared attack only
    assert {(le.genre, le.ref) for le in ap.du_carte(confirmed)} == {("banc", f"banc:{card['id']}")}


def test_a_lesson_no_one_could_accept_is_never_carded(tmp_path):
    """M8458: a card of the client's layer written on an object broader than one VM (a scale set): refused at
    its acceptance, proposed again every 30 days."""
    vmss = f"/subscriptions/{SUB}/resourceGroups/rg-example/providers/Microsoft.Compute/virtualMachineScaleSets/ss-01"
    card = _card(resource_id=vmss, signal_id="sig-vmss")
    hypothesis_verdict.set_hypothesis_verdict(card["id"], "T1486-H2", "right")
    [p] = [p for p in relache.propositions(ap.base(), ap.du_carte(escalations.card_of(card["id"])),
                                           escalations.all_escalations()) if p.chemin == relache.COUCHE]
    assert p.vm == vmss and not relache.etroite(relache.lecon_de(p))
    assert ap.passe(_store(tmp_path), now=NOW)["cartes"] == []
    assert [c for c in escalations.all_escalations() if c["escalation_type"] == escalations.LESSON_TYPE] == []


def test_the_consoles_routes_answer_with_the_token_and_the_origin():
    pytest.importorskip("fastapi")
    pytest.importorskip("httpx")
    from tests.unit.console_client import console
    client = console()
    card = _card()
    url = f"/api/escalations/{card['id']}/hypotheses/T1486-H2/verdict"
    assert client.post(url, json={"verdict": "right"}).json() == {"ok": True, "hypothese": "T1486-H2", "verdict": "right"}
    assert "error" in client.post(url, json={"verdict": "maybe"}).json()
    assert console(token=None).post(url, json={"verdict": "wrong"}).status_code in (401, 403)
    assert escalations.card_of(card["id"])["hypothesis_verdicts"]["T1486-H2"]["verdict"] == "right"
    [lesson_id] = ap.passe(now=NOW)["cartes"]
    accept = f"/api/escalations/{lesson_id}/lesson/accept"
    assert "error" in client.post(accept, json={"jours": 31}).json()
    assert "error" in client.post(accept, json={"jours": "7"}).json()
    assert console(token=None).post(accept, json={"jours": 7}).status_code in (401, 403)
    said = client.post(accept, json={"jours": 7}).json()
    assert said["ok"] is True and said["echeance"] == escalations.card_of(lesson_id)["lecon"]["acceptee"]["echeance"]
    view = client.get("/api/enquiry/learned").json()
    assert view["couche"][0]["carte"] == lesson_id and view["modele"].startswith("the seed only")
    assert console(token=None).get("/api/enquiry/learned").status_code in (401, 403)


def test_a_lesson_proper_to_the_environment_becomes_a_card_narrow_and_dated(tmp_path):
    store = _store(tmp_path)
    card = _card()
    hypothesis_verdict.set_hypothesis_verdict(card["id"], "T1486-H2", "right")      # « its backup », here
    done = ap.passe(store, now=NOW)
    [lesson_id] = done["cartes"]
    lesson = escalations.card_of(lesson_id)
    assert lesson["escalation_type"] == escalations.LESSON_TYPE and not escalations.is_decision(lesson)
    assert {k: lesson["lecon"][k] for k in ("hypothese", "vm", "regle", "motif", "grave")} == {
        "hypothese": "T1486-H2", "vm": VM, "regle": RULE, "motif": "T1486-H2", "grave": True}
    assert "the card that proposes to contain stays" in lesson["reason"]
    assert ap.passe(store, now=NOW)["cartes"] == []                                  # once per object
    assert relache.actives(escalations.all_escalations(), NOW) == []                 # nothing in force yet
    with pytest.raises(ValueError):
        hypothesis_verdict.accept_lesson(lesson_id, relache.JOURS_MAX + 1)
    hypothesis_verdict.accept_lesson(lesson_id, 7)
    [force] = relache.actives(escalations.all_escalations())
    assert (force["vm"], force["regle"], force["hypothese"]) == (VM, RULE, "T1486-H2")
    assert escalations.card_of(lesson_id)["status"] == "resolved"
    # the base's lessons still wait: the layer is one VM's, never the base's, never the seed's
    assert len(_evolved(store.lire()[0])["T1486-H2"].en_attente_accord) == 1


def test_a_general_lesson_becomes_a_pr_prepared_never_pushed(tmp_path):
    import ast
    lecons = [knowledge.Lecon("T1486-H1", "banc", "contredit", "banc:card-1"),
              knowledge.Lecon("T1486-H1", "modele", "contredit", "cycle:s1")]
    [p] = relache.propositions(ap.base(), lecons, [])
    assert p.chemin == relache.GRAINE and p.hypothese == "T1486-H1"
    assert "fiches/T1486.yaml" in p.texte and "never pushed" in p.texte and "grave technique" in p.texte
    assert [s["genre"] for s in p.sources] == ["banc", "modele"]
    assert relache.proposer(ap.base(), lecons, [], NOW) == []                  # a PR's text: no card, no write
    tree = ast.parse((ROOT / "glorfindel/enquiry/relache.py").read_text())
    names = {a.name for n in ast.walk(tree) if isinstance(n, (ast.Import, ast.ImportFrom)) for a in n.names}
    mods = {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
    assert not ({"subprocess", "os"} & (names | mods))                         # never git, gh, nor the seed written


def test_the_model_or_the_guest_alone_proposes_nothing():
    lecons = [knowledge.Lecon("T1486-H2", "modele", "confirme", f"cycle:s{i}") for i in range(20)]
    lecons += [knowledge.Lecon("T1486-H2", "lecture", "confirme", f"cycle:s{i}", auteur="invité, provocable")
               for i in range(20)]
    lecons += [knowledge.Lecon("T1486-H2", "dossier", "confirme", "dossier:s1", auteur="plateforme")]
    assert relache.propositions(ap.base(), lecons, []) == []


def _lesson_card(**lecon) -> dict:
    base = {"hypothese": "T1486-H2", "technique": "T1486", "enonce": "e", "vm": VM, "regle": RULE,
            "motif": "T1486-H2", "grave": True, "sources": []}
    return {"id": "lesson-1", "escalation_type": escalations.LESSON_TYPE, "lecon": {**base, **lecon}}


def _accepted(at=NOW - timedelta(days=1), days=7, **lecon):
    return _lesson_card(acceptee={"at": at.isoformat(), "echeance": (at + timedelta(days=days)).isoformat()}, **lecon)


def test_a_lesson_of_the_layer_is_in_force_until_its_deadline_only():
    """M8416: a lesson of the client's layer without a deadline — past it, it is still in force."""
    assert relache.en_vigueur(_accepted(), NOW) is not None
    assert relache.en_vigueur(_accepted(at=NOW - timedelta(days=8)), NOW) is None          # past its deadline
    assert relache.en_vigueur(_lesson_card(acceptee={"at": NOW.isoformat()}), NOW) is None  # none
    assert relache.en_vigueur(_accepted(days=relache.JOURS_MAX + 5), NOW) is None          # beyond the bound
    assert relache.en_vigueur(_lesson_card(), NOW) is None                                  # never accepted


@pytest.mark.parametrize("field, value", [
    ("vm", f"/subscriptions/{SUB}/resourceGroups/rg-example"),
    ("vm", f"/subscriptions/{SUB}/resourceGroups/rg-example/providers/Microsoft.Compute/virtualMachines/*"),
    ("regle", "*"), ("regle", ""), ("motif", "T1486-H1"), ("hypothese", "T1486-H42")])
def test_a_lesson_of_the_layer_is_never_broader_than_its_object(field, value):
    """M8417: a lesson broader than its object — a group, a pattern, every rule — in force."""
    assert relache.etroite(_lesson_card()["lecon"])
    assert not relache.etroite(_lesson_card(**{field: value})["lecon"])
    assert relache.en_vigueur(_accepted(**{field: value}), NOW) is None


def test_a_grave_technique_is_never_relaxed_the_floor_reads_no_lesson(monkeypatch):
    """M8419: the floor V-11 extended reads the client's layer — an accepted lesson lifts its proposal."""
    monkeypatch.setattr(escalations, "all_escalations", lambda: [_accepted(at=datetime.now(timezone.utc) - timedelta(hours=1))])
    assert relache.actives(escalations.all_escalations(), datetime.now(timezone.utc))
    state = _decide(_enquete(), _response("snapshot", escalate=True, hypotheses=CITED))
    assert state["action"] == "isolate_vm" and state["enquete"]["plancher"].startswith("Technique grave")
    assert state["held_by"] == "floor"


# ── 7. What the model sees: the seed, to the byte, with a base that learned ───────────────────────

# The message of `decide` with an enquiry, on the fixed signal of tests/unit/test_enquiry_production.py
# (Linux, the attack's rows), the base empty — measured on this lot's base (9d399f7c).
MESSAGE_SHA256 = "640459af25c072f50656e2573718cfe30fc2352b6596a7dbb88207d746ded51f"


def _learned(store) -> None:
    for le in (knowledge.Lecon("T1486-H4", "banc", "confirme", "banc:c1"),           # supposee → mesuree
               knowledge.Lecon("T1486-H2", "verdict", "contredit", "carte:c2"),      # mesuree → contestee
               knowledge.Lecon("T1486-P1", "verdict", "propose", "carte:c3", texte="un chiffrement lent")):
        store.ajouter(le)


def test_the_model_sees_the_seed_to_the_byte_with_a_base_that_learned():
    """M8418: the learned states shown to the model before ENQ6b — its harness session and the run."""
    def sent():
        calls: list = []
        _decide(_enquete(), _response("snapshot"), calls=calls)
        return calls[0]
    before = sent()
    _learned(evolutions.Evolutions())
    seen = {h["id"]: h for h in interrupteur.carte(_enquete())["hypotheses"]}
    assert seen["T1486-H4"]["appris"]["etat"] == "mesuree" and seen["T1486-H2"]["appris"]["etat"] == "contestee"
    now = sent()
    after = now["messages"][1]["content"]
    assert after == before["messages"][1]["content"] and now["tools"] == before["tools"]
    assert now["messages"][0]["content"][0]["text"] == agent._SYSTEM_PROMPT + decision.LOOP_PROMPT
    assert hashlib.sha256(after.encode("utf-8")).hexdigest() == MESSAGE_SHA256
    assert "contestee" not in after and "un chiffrement lent" not in after
    from tests.unit.test_enquiry_production import PROMPT_SHA256, TOOL_SHA256
    assert hashlib.sha256(agent._SYSTEM_PROMPT.encode()).hexdigest() == PROMPT_SHA256
    assert hashlib.sha256(json.dumps(agent._DECISION_TOOL, sort_keys=True, ensure_ascii=False).encode()
                          ).hexdigest() == TOOL_SHA256


def test_the_human_sees_what_was_learned_read_only():
    from eregion_console import judging
    assert asyncio.run(judging.learned())["evenements"] == 0 and not evolutions.MAGASIN.exists()   # nothing made
    _learned(evolutions.Evolutions())
    view = asyncio.run(judging.learned())
    rows = {h["id"]: h for h in view["fiches"][0]["hypotheses"]}
    assert rows["T1486-H2"]["etat"] == "contestee" and rows["T1486-H2"]["etat_graine"] == "mesuree"
    assert rows["T1486-P1"]["etat"] == "proposee" and view["modele"].startswith("the seed only")


# ── 8. The bot: the field, the menu, the signature (§8.2) ─────────────────────────────────────────

def test_the_bots_field_lists_the_hypotheses_escaped_within_its_limit():
    from glorfindel import bot_hypotheses
    card = _card()
    q = dict(card["enquete"])
    q["hypotheses"] = [{**h, "par": "**bold** <@123> " + "x" * 400} for h in q["hypotheses"]]
    name, value = bot_hypotheses.field({**card, "enquete": q})
    assert len(value) <= 1024 and "<@123>" not in value and "**bold**" not in value
    assert bot_hypotheses.field({"id": "c", "enquete": None}) is None


@pytest.mark.parametrize("hand", [5, True, {"a": 1}, "abc"])
def test_the_bots_field_shows_no_hypothesis_when_they_are_not_a_list_never_raises(hand):
    """DOS12b (#2074): a stored card whose enquiry's hypotheses are not a list (a line written by hand) — the bot's
    embed shows no hypothesis (no field, no menu), never a TypeError on the card's message. M2339."""
    from glorfindel import bot_hypotheses
    card = _card()
    assert {"T1486-H1", "T1486-H2"} <= {h["id"] for h in bot_hypotheses.hypotheses(card)}
    forged = {**card, "enquete": {**card["enquete"], "hypotheses": hand}}
    assert bot_hypotheses.hypotheses(forged) == [] and bot_hypotheses.field(forged) is None


def test_the_bots_signature_carries_the_verdicts_per_hypothesis():
    """M8414: the card's signature without the verdicts per hypothesis — a verdict given in the console never
    redraws the message on Discord."""
    from glorfindel import bot
    card = _card()
    before = bot._card_signature(card)
    assert before == f"{card['status']}||1"                       # no verdict given: the signature of before
    judged = hypothesis_verdict.set_hypothesis_verdict(card["id"], "T1486-H2", "wrong")
    assert bot._card_signature(judged) != before and "T1486-H2=wrong" in bot._card_signature(judged)


def test_the_bots_menu_writes_the_verdict_by_the_cards_path():
    from glorfindel import bot, bot_hypotheses
    card = _card()

    class _Response:
        async def edit_message(self, **kw):
            self.edited = kw

        async def send_message(self, *a, **kw):
            raise AssertionError("no error expected")

    class _Followup:
        sent: list = []

        async def send(self, text):
            self.sent.append(text)

    class _Interaction:
        response, followup = _Response(), _Followup()
        user = type("U", (), {"display_name": "jonathan"})()
        channel = None                  # FS1i r1: where the bot says the watch's answer, past the click's moment

    async def pick():
        view = bot.EscalationView(card)
        [menu] = [i for i in view.children if isinstance(i, bot_hypotheses.HypothesisSelect)]
        assert len(menu.options) == 3 * len(bot_hypotheses.hypotheses(card)) <= 25 and menu.row == 4
        menu._values = ["T1486-H1|right"]                     # what Discord hands the callback
        await menu.callback(_Interaction())
        return view

    asyncio.run(pick())
    assert escalations.card_of(card["id"])["hypothesis_verdicts"]["T1486-H1"]["verdict"] == "right"
    assert bot._button_kind(bot_hypotheses.custom_id(card["id"][:8])) == bot_hypotheses.KIND
    assert bot._stale_reason(escalations.card_of(card["id"]), bot_hypotheses.KIND) == ""


# ── 9. The console: the details window's card, escaped ────────────────────────────────────────────

STATIC = ROOT / "eregion_console" / "static"


def test_the_consoles_card_gives_a_verdict_per_hypothesis_escaped():
    js = (STATIC / "glorfindel.js").read_text(encoding="utf-8")
    helpers = js_engine.take(js, "_attr", "_on")
    card = {"id": "c<1>", "status": "pending", "hypothesis_verdicts": {"T1486-H2": {"verdict": "wrong"}},
            "enquete": {"fiche": "T1486", "fin": "conclue", "tours": 2, "citees": True, "trous": [], "lectures": [],
                        "hypotheses": [{"id": "T1486-H2\"><img>", "etat": "mesuree", "effet": "relache",
                                        "verdict": "infirme", "par": "le code", "lectures": [],
                                        "appris": {"etat": "contestee", "confirmations": 0, "contradictions": 0.8}},
                                       {"id": "T1486-H2", "etat": "mesuree", "effet": "relache", "verdict": "infirme",
                                        "par": "le code", "lectures": []}]}}
    out = js_engine.run(helpers + (STATIC / "enquiry_card.js").read_text(encoding="utf-8")
                        + f"\nemit(_enquiryNote({json.dumps(card)}));")
    assert "<img>" not in out and "c<1>" not in out
    assert out.count('data-on-click="judgeHypothesis"') == 6 and "your verdict: wrong" in out
    assert "learned: contestee" in out
    lesson = {"id": "l1", "status": "pending", "lecon": {"hypothese": "T1486-H2", "regle": RULE, "enonce": "<b>e</b>",
                                                          "grave": True, "sources": [], "jours_proposes": 7,
                                                          "jours_max": 30}}
    out = js_engine.run(helpers + (STATIC / "enquiry_card.js").read_text(encoding="utf-8")
                        + f"\nemit(_enquiryNote({json.dumps(lesson)}));")
    assert "<b>e</b>" not in out and out.count('data-on-click="acceptLesson"') == 2 and "grave technique" in out
    assert "judgeHypothesis, acceptLesson," in js


def _enquiry_js() -> str:
    js = (STATIC / "glorfindel.js").read_text(encoding="utf-8")
    return js_engine.take(js, "_attr", "_on") + (STATIC / "enquiry_card.js").read_text(encoding="utf-8")


def test_a_verdict_on_a_hypothesis_redraws_to_judge_too():
    """DOS12: the hypothesis judged, TO JUDGE is read again (refreshObservation) — its line says « your verdict » as its
    VM's window does; never a card that only a toast answered. M4553."""
    harness = ("\nconst calls = []; const toast = () => {};"
               " const refreshState = () => calls.push('state'); const refreshObservation = () => calls.push('observation');"
               " globalThis.fetch = async () => ({ json: async () => ({}) });"
               " const _seg = encodeURIComponent; const _asked = async (url, body) => { calls.push(url); return {}; };"
               " judgeHypothesis('c1', 'T1486-H1', 'right').then(() => emit(JSON.stringify(calls)));")
    calls = json.loads(js_engine.run(_enquiry_js() + harness))
    assert calls[0] == "/api/escalations/c1/hypotheses/T1486-H1/verdict"
    assert "state" in calls and "observation" in calls


def test_unfolding_the_enquiry_in_a_line_of_to_judge_never_opens_its_vms_window():
    """DOS12: the enquiry's <details> keeps the click from the line around it (openJudgeLine), as the dossier does
    (dossier_card.js) — the dispatcher takes the closest data-on-click."""
    card = {"id": "c1", "status": "pending", "enquete": {"fiche": "T1486", "fin": "conclue", "tours": 1, "citees": True,
                                                          "trous": [], "lectures": [],
                                                          "hypotheses": [{"id": "T1486-H1", "verdict": "confirme"}]}}
    out = js_engine.run(_enquiry_js() + f"\nemit(_enquiryNote({json.dumps(card)}));")
    assert out.startswith('<details class="esc-context" style="margin:4px 0" data-on-click="stop">')


def _enq(id_: str) -> dict:
    return {"id": id_, "status": "pending", "enquete": {"fiche": "T1486", "fin": "conclue", "tours": 1, "citees": True,
                                                         "trous": [], "lectures": [],
                                                         "hypotheses": [{"id": "T1486-H1", "verdict": "confirme"}]}}


_OPEN = '<details class="esc-context" style="margin:4px 0" open data-on-click="stop">'
_SHUT = '<details class="esc-context" style="margin:4px 0" data-on-click="stop">'


def test_the_enquiry_unfolded_stays_so_across_the_redraws_and_folded_stays_folded():
    """DPL1 (#2046): every refreshObservation (30 s, a verdict — a hypothesis's in the enquiry itself) drew the enquiry
    folded under the eyes of whoever read it. Kept by the card's id, as the dossier's (_dossierOpen): the summary's
    click alone changes it; another card is never touched; never unfolded, it is drawn folded. M4554, M4555."""
    a, b = json.dumps(_enq("c1")), json.dumps(_enq("c2"))
    got = json.loads(js_engine.run(_enquiry_js() + f"""
const a = {a}, b = {b};
const never = _enquiryNote(a);
_enquiryFold('c1');
const again = _enquiryNote(a), twice = _enquiryNote(a), other = _enquiryNote(b);
_enquiryFold('c1');
emit(JSON.stringify({{ never, again, twice, other, shut: _enquiryNote(a) }}));"""))
    assert got["never"].startswith(_SHUT) and got["shut"].startswith(_SHUT)
    assert got["again"].startswith(_OPEN) and got["twice"].startswith(_OPEN)       # drawn again: still open
    assert got["other"].startswith(_SHUT)                                          # another card: untouched
    assert '<summary style="cursor:pointer" data-on-click="enquiryFold" data-click-args="[&quot;c1&quot;]">' in got["never"]


def test_the_enquiry_of_a_card_without_an_id_is_never_kept_open_nor_its_summary_a_fold():
    """No id, nothing to keep it by: drawn folded, its summary without a click of its own (the <details> keeps the
    line's click from it all the same). M4556."""
    card = json.dumps({k: v for k, v in _enq("x").items() if k != "id"})
    got = js_engine.run(_enquiry_js() + f"\n_enquiryFold(''); emit(_enquiryNote({card}));")
    assert got.startswith(_SHUT) and "enquiryFold" not in got


def test_the_fold_is_the_pages_action_kept_by_the_card_in_to_judge_and_in_its_window():
    """The summary's click reaches the page's table of actions (glorfindel.js ACTIONS, the dispatcher takes the closest
    data-on-click), and both places draw the enquiry with the same function by the card's id: TO JUDGE's line
    (judge_card.js) and the window « details » (glorfindel.js) — unfolded in one, unfolded in the other. M4557."""
    gf = (STATIC / "glorfindel.js").read_text(encoding="utf-8")
    jc = (STATIC / "judge_card.js").read_text(encoding="utf-8")
    assert ("  enquiryFold(id) { if (typeof id === 'string' && typeof _enquiryFold === 'function') "
            "_enquiryFold(id, _foldTo()); }," in gf)
    assert "_enquiryNote(c)" in jc and "_enquiryNote(e)" in gf



def test_the_enquiry_folds_to_what_the_click_makes_it_read_from_the_page():
    """M3344 (JUG12, the relecture of DPL1): the set flipped on each click, never the page read — a set and a page that
    disagreed (a click lost in a redraw) stayed crossed: the enquiry shown open, kept closed, and the other way. Set to
    what the click makes it, as the dossier's (_dossierFold): its <details> open before the click (the page's actions
    run in capture, before the browser folds it) closes it."""
    gf = (STATIC / "glorfindel.js").read_text(encoding="utf-8")
    got = json.loads(js_engine.run(_enquiry_js() + "\nlet _target = null;\n" + js_engine.take(gf, "_foldTo") + r"""
const click = (open, tag = 'DETAILS') => { _target = { parentElement: { tagName: tag, open } };
  const to = _foldTo(); _enquiryFold('c1', to); _target = null; return [to, _enquiryOpen.has('c1')]; };
_enquiryOpen.add('c1');
const crossed = click(false);               // the set says open, the page shows it closed: the click opens it
const again = click(false);                 // clicked again while the page shows it closed (a redraw): still open
const closes = click(true);
const outside = click(true, 'DIV');         // not a summary's: as before, flipped
emit(JSON.stringify({ crossed, again, closes, outside, other: _enquiryOpen.has('c2') }));"""))
    assert got == {"crossed": [True, True], "again": [True, True], "closes": [False, False],
                   "outside": [None, True], "other": False}

def test_an_enquiry_with_an_entry_that_is_no_object_is_drawn_without_it_never_a_throw():
    """DOS12: `null` (or a word) among the hypotheses or the reads — a line of the store written by hand — is not drawn;
    the rest is, and the list it is drawn in never freezes on a throw."""
    card = {"id": "c1", "status": "pending",
            "enquete": {"fiche": "T1486", "fin": "conclue", "tours": 1, "citees": True, "trous": ["vault_jobs"],
                        "lectures": [None, "a word", 3, {"id": "vault_jobs", "etat": "vide"}],
                        "hypotheses": [None, "a word", 7, {"id": "T1486-H1", "verdict": "confirme", "lectures": []}]}}
    out = js_engine.run(_enquiry_js() + f"\nemit(_enquiryNote({json.dumps(card)}));")
    assert "T1486-H1" in out and "1 hypothesis(es)" in out
    assert "vault_jobs: vide" in out and "a word" not in out


def test_the_lesson_card_is_no_decision_in_the_console_either():
    from tests.unit.test_console import _js_set
    assert escalations.LESSON_TYPE in _js_set("_NOT_DECISIONS")
