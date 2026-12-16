"""DOS6 (#1320): the dossier of an isolation in the console — the line at a glance, the detail, the state of each fact
(`docs/design/dossier-isolation.md` §4.2, §11; `eregion_console/dossier_view.py`, `eregion_console/static/dossier_card.js`).

Held here: the field `dossier` in `/api/state` (the isolated state and each card of the cycle) and in `/api/to-judge`;
the line at a glance, one segment per family with its state; the detail, each fact with its sentence, source, query,
author, state, time of reading and « to measure »; each state said as it is — read, empty, not applicable,
unreadable, waiting, not composed: ceiling reached —, an unreadable fact, an unknown state, an entry of another shape
or a file that cannot be read never shown as empty nor absent; everything from Azure escaped on the page; a card
without a dossier that never breaks. Crosses components (the console over Glorfindel's dossier): TOGETHER.
"""
from __future__ import annotations

import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

from eregion_console import dossier_view as dv
from glorfindel import dossier, escalations
from glorfindel.actions import _save_isolation_state
from tests.unit import js_engine

from .console_client import console

VM = "/subscriptions/s/resourceGroups/rg-bench/providers/Microsoft.Compute/virtualMachines/bree"
SIGNAL = "rule-ransomware-disk-write-0011aa22"
T = datetime(2026, 11, 10, 2, 34, tzinfo=timezone.utc)
NOW = T + timedelta(minutes=3)
EVIL = '<img src=x onerror="fetch(`/api/action/reset/bree`)">'
STATIC = Path(__file__).resolve().parents[2] / "eregion_console" / "static"


def _f(code, id_, etat, dit, **kw):
    out = {"code": code, "id": id_, "etat": etat, "dit": dit, "valeurs": {}, "source": kw.pop("source", "src"),
           "lecture": kw.pop("lecture", "query"), "auteur": kw.pop("auteur", "glorfindel"),
           "lu_a": NOW.isoformat(), "mesure": kw.pop("mesure", "local")}
    out.update(kw)
    return out


def _bree(**over) -> dict:
    """bree's dossier of the night of 10/11, as §4.2's line tells it — and what the reads may also say."""
    doc = {"format": 1, "pour_information": True, "resource_id": VM, "vm": "bree", "signal_id": SIGNAL,
           "T": T.isoformat(), "T_lu_dans": "ligne", "perimetre": "isolation", "action": "isolate_vm",
           "executee": True, "isolated_at": (T + timedelta(seconds=40)).isoformat(), "source": "",
           "critique": True, "etape": 1, "compose": True,
           "lectures": {"etat": "faites", "appels": 7, "requetes": 5, "faites_a": NOW.isoformat()},
           "faits": [
               _f("F1a", "backup_job", "lu", "sauvegarde démarrée 2 min 37 s avant le signal",
                  auteur="plateforme", mesure="à mesurer (DH2)", etat_lecture="lignes"),
               _f("F1b", "extensions_view", "illisible", "la vue d'instance : non lue", pourquoi="403 Forbidden",
                  auteur="invité, provocable", mesure="à mesurer (DH3)", etat_lecture="refusee"),
               _f("F1e", "guest_context", "sans_objet", "Syslog (the guest): not read",
                  pourquoi="the VM's system is not read", auteur="invité, forgeable", mesure="to measure (F1e)"),
               _f("F2", "host_vs_guest", "lu", "host 9.4 MB/s at 02:35, the guest 11.1 at 02:34 (same size)",
                  mesure="to measure (DH5 measured 12/11 on three points; DH13)"),
               _f("F3a", "recurrence", "lu", "0 over 10 days", auteur="invité, provocable", mesure="to measure (DH9)"),
               _f("F4a", "ssh_accepted", "lu", "Accepted: 0 over 24 h", auteur="invité, forgeable",
                  mesure="to measure (DH8)"),
               _f("F4b", "ssh_failed", "vide", "no failure over 24 h", auteur="invité, forgeable"),
               _f("F5b", "drain", "en_attente", "coupure en attente"),
               _f("F6", "decision", "lu", "isolate_vm at 0.92 by the model"),
           ]}
    doc.update(over)
    return doc


def _write(doc: dict) -> Path:
    path = dossier.file_for(doc["resource_id"], doc["signal_id"])
    dossier._write(path, doc)
    return path


# ── The view: the line at a glance, each state as it is ───────────────────────────────────────────────

def test_the_line_at_a_glance_one_segment_per_family_each_with_its_state():
    v = dv.view(_bree(), "bree.json", NOW)
    assert v["status"] == "composed"
    assert [(s["label"], s["state"], s["said"]) for s in v["glance"]] == [
        ("Platform", "illisible", "unreadable (1 of 3)"),       # an unreadable fact speaks for its family
        ("Host", "lu", "host 9.4 MB/s at 02:35, the guest 11.1 at 02:34 (same size)"),
        ("Recurrence", "lu", "0 over 10 days"),
        ("Logins", "lu", "Accepted: 0 over 24 h"),
        ("After the action", "en_attente", "waiting, 3 min"),     # still waiting, and since when
        ("Decision", "lu", "isolate_vm at 0.92 by the model")]
    assert v["reads"]["said"] == "reads of Azure made (7 ARM call(s), 5 KQL query(ies))"
    assert v["counts"] == {"lu": 5, "vide": 1, "sans_objet": 1, "illisible": 1, "en_attente": 1}


def test_each_state_said_as_it_is_never_an_unreadable_as_empty():
    """M6996: an unreadable fact shown as empty."""
    got = {f["id"]: (f["state"], f["word"]) for f in dv.view(_bree(), now=NOW)["facts"]}
    assert got == {"backup_job": ("lu", "read"), "extensions_view": ("illisible", "unreadable"),
                   "guest_context": ("sans_objet", "not applicable"), "host_vs_guest": ("lu", "read"),
                   "recurrence": ("lu", "read"), "ssh_accepted": ("lu", "read"), "ssh_failed": ("vide", "empty"),
                   "drain": ("en_attente", "waiting"), "decision": ("lu", "read")}
    [only] = dv.view(_bree(faits=[_f("F1a", "backup_job", "illisible", "x", pourquoi="")]), now=NOW)["glance"]
    assert only == {"family": "F1", "label": "Platform", "state": "illisible", "said": "unreadable"}


def test_an_unknown_state_an_entry_of_another_shape_a_silent_unreadable_are_unreadable():
    v = dv.view(_bree(faits=[_f("F1a", "backup_job", "lu_peut_etre", "x"), "a line", 42,
                             _f("F2", "host_metric", "illisible", "y")]), now=NOW)
    assert [(f["state"], f["word"], f["why"]) for f in v["facts"]] == [
        ("illisible", "unreadable", "unknown state 'lu_peut_etre'"),
        ("illisible", "unreadable", "an entry of the dossier of another shape"),
        ("illisible", "unreadable", "an entry of the dossier of another shape"),
        ("illisible", "unreadable", "no reason said")]
    assert [s["said"] for s in v["glance"]] == ["unreadable", "unreadable", "unreadable (2 of 2)"]
    odd = dv.view(_bree(faits={"F1a": "x"}, lectures=["faites"]), now=NOW)        # fields of another shape
    assert [f["state"] for f in odd["facts"]] == ["illisible"] and "unreadable" in odd["reads"]["said"]
    assert "(0 ARM call(s)" in dv.view(_bree(lectures={"etat": "faites", "appels": "x"}), now=NOW)["reads"]["said"]


def test_a_read_its_budget_held_says_not_composed_ceiling_reached():
    held = ("not composed: the dossier's Log Analytics budget of the minute is held (20 of 20 queries, "
            "GLORFINDEL_DOSSIER_LA_BUDGET_PER_MIN); read again at the next pass with room")
    v = dv.view(_bree(faits=[_f("F3a", "recurrence", "illisible", "Perf: not read", pourquoi=held)]), now=NOW)
    [f] = v["facts"]
    assert (f["state"], f["word"], f["why"]) == ("non_compose", "not composed: ceiling reached", held)
    assert v["glance"][0]["said"] == "not composed: ceiling reached"
    # The reads of ARM not composed (DOS4): their summary says it, and the header with what held the budget.
    arm = dv.view(_bree(lectures={"etat": "non_composees", "pourquoi": "budget ARM du dossier tenu : 60 sur 60"},
                        faits=[_f("F1", "platform_reads", "illisible", "lectures d'Azure non composées",
                                  pourquoi="budget ARM du dossier tenu : 60 sur 60")]), now=NOW)
    assert arm["facts"][0]["state"] == "non_compose"
    assert arm["reads"] == {"state": "non_composees", "said": "reads of Azure not composed: ceiling reached",
                            "why": "budget ARM du dossier tenu : 60 sur 60"}


def test_a_budget_turned_off_says_off_never_ceiling_reached():
    """M8482: a budget turned off said « ceiling reached »."""
    off = "not composed: the dossier's queries of Log Analytics are off (GLORFINDEL_DOSSIER_LA_BUDGET_PER_MIN=0)"
    v = dv.view(_bree(faits=[_f("F3a", "recurrence", "illisible", "Perf: not read", pourquoi=off)]), now=NOW)
    assert (v["facts"][0]["state"], v["facts"][0]["word"]) == ("non_compose", "not composed: off")
    assert v["glance"][0]["said"] == "not composed: off"
    arm = "lectures d'Azure du dossier éteintes (GLORFINDEL_DOSSIER_ARM_BUDGET_PER_MIN=0)"
    r = dv.view(_bree(lectures={"etat": "non_composees", "pourquoi": arm},
                      faits=[_f("F1", "platform_reads", "illisible", "lectures d'Azure non composées", pourquoi=arm)]),
                now=NOW)
    assert r["reads"]["said"] == "reads of Azure not composed: off" and r["facts"][0]["word"] == "not composed: off"
    assert dv._off("budget held: 20 of 20 (X)") is False and dv._off("X=05 a minute") is False


def test_to_measure_said_on_each_fact_that_is_whatever_its_language():
    got = {f["id"]: (f["measure"], f["to_measure"]) for f in dv.view(_bree(), now=NOW)["facts"]}
    assert got["backup_job"] == ("to measure (DH2)", True)                 # DOS4 writes it in French
    assert got["recurrence"] == ("to measure (DH9)", True)                 # DOS5 in English
    assert got["decision"] == ("local", False)                             # a fact of the cycle


def test_each_fact_carries_its_sentence_source_query_author_and_time():
    [f] = dv.view(_bree(faits=[_f("F4a", "ssh_accepted", "lu", "Accepted: 1", source="Syslog (the guest)",
                                  lecture="Syslog | where …", auteur="invité, forgeable")]), now=NOW)["facts"]
    assert {k: f[k] for k in ("code", "said", "source", "query", "author", "read_at")} == {
        "code": "F4a", "said": "Accepted: 1", "source": "Syslog (the guest)", "query": "Syslog | where …",
        "author": "the guest, forgeable", "read_at": NOW.isoformat()}


def test_the_reads_of_azure_each_state_said():
    said = {s: dv.view(_bree(lectures={"etat": s}), now=NOW)["reads"]["said"] for s in
            ("a_faire", "attente_budget", "non_composees", "sans_lecture", "reglees", "autre")}
    assert said == {"a_faire": "reads of Azure: not made yet",
                    "attente_budget": "reads of Azure waiting for the dossier's ARM budget",
                    "non_composees": "reads of Azure not composed: ceiling reached",
                    "sans_lecture": "no read of Azure: the detection is attributed to no VM",
                    "reglees": "reads of Azure settled (0 ARM call(s), 0 KQL query(ies))",
                    "autre": "reads of Azure: state unknown 'autre'"}
    old = _bree()
    old.pop("lectures")                                   # a dossier written before DOS4
    assert dv.view(old, now=NOW)["reads"]["said"] == dv.BEFORE_READS


def test_a_dossier_not_composed_by_the_hourly_ceiling_of_before_says_it():
    v = dv.view(_bree(compose=False, faits=[], pourquoi="plafond atteint : 6 dossiers composés dans l'heure"), now=NOW)
    assert v["status"] == "not_composed" and v["glance"] == []
    assert v["said"] == "not composed: ceiling reached — plafond atteint : 6 dossiers composés dans l'heure"
    off = dv.view(_bree(compose=False, pourquoi="dossier éteint (GLORFINDEL_DOSSIER_MAX_PER_H=0)"), now=NOW)
    assert off["said"] == "not composed: off — dossier éteint (GLORFINDEL_DOSSIER_MAX_PER_H=0)"


# ── Where it is found: a card's signal and VM, an isolation, a file unreadable ──────────────────────────

def test_a_cards_dossier_by_its_signal_and_vm_none_when_absent():
    assert dv.for_signal(VM, SIGNAL) is None                     # absent: nothing, never a crash
    _write(_bree())
    assert dv.for_signal(VM, SIGNAL)["vm"] == "bree"
    assert dv.for_signal(VM.replace("bree", "rivendell"), SIGNAL) is None


def test_a_file_there_that_cannot_be_read_is_said_unreadable_never_absent(tmp_path):
    path = dossier.file_for(VM, SIGNAL)
    dossier._own_dir()
    path.write_text("{ not json")
    got = dv.for_signal(VM, SIGNAL)
    assert got["status"] == "unreadable" and got["said"].startswith("the dossier cannot be read: ")
    path.unlink()
    (tmp_path / "elsewhere.json").write_text(json.dumps(_bree()))
    os.symlink(tmp_path / "elsewhere.json", path)                 # a link is never followed
    assert dv.for_signal(VM, SIGNAL)["status"] == "unreadable"


def test_a_file_over_a_megabyte_is_refused_at_its_stat_said_unreadable():
    """M8483: a dossier of any size read whole on each request."""
    _write(_bree(padding="x" * (dv.FILE_MAX + 10)))
    got = dv.for_signal(VM, SIGNAL)
    assert got["status"] == "unreadable" and "larger than 1 MB" in got["said"]


def test_the_cache_drops_the_least_recently_used_never_all_at_once(monkeypatch):
    monkeypatch.setattr(dv, "CACHE_MAX", 2)
    dv._CACHE.clear()
    paths = [_write(_bree(signal_id=f"sig-{n}")) for n in range(3)]
    dv._doc(paths[0]), dv._doc(paths[1]), dv._doc(paths[0]), dv._doc(paths[2])
    assert list(dv._CACHE) == [str(paths[0]), str(paths[2])]          # paths[1], the least recently used, out


def test_the_state_reads_the_directory_once_for_every_vm(monkeypatch):
    for vm in ("bree", "rivendell"):
        rid = VM.replace("bree", vm)
        _save_isolation_state(rid, {"resource_id": rid, "isolated_at": T.isoformat(), "placements": []})
    calls, real = [], dv.scan
    monkeypatch.setattr(dv, "scan", lambda: calls.append(1) or real())
    console().get("/api/state")
    assert calls == [1]


def test_an_isolations_dossier_its_own_else_the_card_that_proposed_it():
    iso = {"resource_id": VM, "isolated_at": (T + timedelta(seconds=40)).isoformat()}
    assert dv.for_isolation(VM, iso) is None
    _write(_bree(perimetre="proposition", executee=False, signal_id="sig-proposal", isolated_at=""))
    assert dv.for_isolation(VM, iso)["signal_id"] == "sig-proposal"      # approved from its card
    _write(_bree())
    assert dv.for_isolation(VM, iso)["signal_id"] == SIGNAL              # its own, the isolated_at it holds
    later = {"resource_id": VM, "isolated_at": (T + timedelta(days=3)).isoformat()}
    assert dv.for_isolation(VM, later) is None                          # another isolation: not that dossier


def test_an_isolation_approved_late_never_takes_the_dossier_of_an_isolation_lifted_before_it():
    """M8481 (the relecture's probe): P proposes to isolate bree at 08:00; A isolates it alone at 10:00, lifted at
    11:00; P approved at 12:00 shows P's facts, never A's."""
    day = T.replace(hour=0, minute=0)
    at = lambda h: (day + timedelta(hours=h)).isoformat()                          # noqa: E731
    _write(_bree(perimetre="proposition", executee=False, signal_id="sig-P", T=at(8), isolated_at=""))
    _write(_bree(perimetre="isolation", signal_id="sig-A", T=at(10), isolated_at=at(10)))
    assert dv.for_isolation(VM, {"resource_id": VM, "isolated_at": at(12)})["signal_id"] == "sig-P"
    assert dv.for_isolation(VM, {"resource_id": VM, "isolated_at": at(10)})["signal_id"] == "sig-A"


def test_with_dossiers_a_card_without_one_carries_none_and_a_failure_is_said(monkeypatch):
    _write(_bree())
    cards = [{"id": "a", "resource_id": VM, "signal_id": SIGNAL}, {"id": "b", "resource_id": VM, "signal_id": "x"},
             {"id": "c"}, {"id": "d", "resource_id": VM, "signal_id": "reassert-drain:bree-0000"}]
    iso = {VM: {"resource_id": VM, "isolated_at": (T + timedelta(seconds=40)).isoformat()}}
    got = dv.with_dossiers(cards, iso)
    assert [bool(c["dossier"]) for c in got] == [True, False, False, True]    # the drain's card: its isolation's
    assert "dossier" not in cards[0]                                          # the store's cards never touched
    monkeypatch.setattr(dv, "for_signal", lambda *a, **k: 1 / 0)
    [c] = dv.with_dossiers(cards[:1], iso)
    assert c["dossier"]["status"] == "unreadable"


# ── /api/state and /api/to-judge ──────────────────────────────────────────────────────────────────────

def test_the_state_carries_the_dossier_on_the_isolation_and_its_cards_as_data():
    _save_isolation_state(VM, {"resource_id": VM, "isolated_at": (T + timedelta(seconds=40)).isoformat(),
                               "placements": []})
    _write(_bree(faits=[_f("F1b", "extensions_log", "lu", EVIL, source=EVIL, lecture=EVIL, auteur="plateforme")]))
    escalations.record(SIGNAL, VM, "isolate_vm", "autonomous_action", "isolated alone")
    escalations.record("rule-other-0000", VM, "snapshot", "mode_hold", "held")
    state = console().get("/api/state").json()
    [iso] = [s for r in state["resources"] for s in r["states"] if s["type"] == "isolated"]
    assert iso["dossier"]["facts"][0]["said"] == EVIL                   # data: the page escapes it
    by = {e["signal_id"]: e["dossier"] for e in state["escalations"]}
    assert by[SIGNAL]["signal_id"] == SIGNAL and by["rule-other-0000"] is None
    cards = console().get("/api/to-judge").json()["cards"]
    seen = {c["signal_id"]: bool(c["dossier"]) for c in cards}
    assert seen[SIGNAL] is True and not any(v for k, v in seen.items() if k != SIGNAL)


def test_an_isolation_without_a_dossier_says_none():
    _save_isolation_state(VM, {"resource_id": VM, "isolated_at": T.isoformat(), "placements": []})
    state = console().get("/api/state").json()
    [iso] = [s for r in state["resources"] for s in r["states"] if s["type"] == "isolated"]
    assert iso["dossier"] is None and "door" in iso


# ── The page: drawn, escaped, never broken ────────────────────────────────────────────────────────────

_GF = (STATIC / "glorfindel.js").read_text(encoding="utf-8")
_DC = (STATIC / "dossier_card.js").read_text(encoding="utf-8")
_JC = (STATIC / "judge_card.js").read_text(encoding="utf-8")
_PAGE = js_engine.take(_GF, "_attr", "_on", "_dossierBadge") + _DC


def _run(body: str, extra: str = ""):
    return json.loads(js_engine.run(_PAGE + extra + "\n" + body))


def _evil_view() -> dict:
    return dv.view(_bree(faits=[_f("F1b", "extensions_log", "lu", EVIL, source=EVIL, lecture=EVIL, auteur=EVIL,
                                   pourquoi=EVIL, mesure="à mesurer (" + EVIL + ")"),
                                _f("F2", "host_metric", "illisible", EVIL, pourquoi=EVIL)]), "x.json", NOW)


def test_the_page_writes_everything_from_azure_through_its_escape():
    """M6995: a text of Azure written raw."""
    d = json.dumps({"dossier": _evil_view()})
    got = _run(f"const e = {d}; emit(JSON.stringify([_dossierNote(e), _dossierNote(e, true), _dossierLine(e), "
               "_dossierChip(e)]));")
    for html in got:
        assert "<img" not in html and "onerror=\"" not in html, html[:300]
    assert "&lt;img" in got[0] and "&lt;img" in got[1]


def test_the_line_and_the_detail_drawn_each_state_in_its_word():
    d = json.dumps({"dossier": dv.view(_bree(), "bree.json", NOW)})
    got = _run(f"const e = {d}; emit(JSON.stringify({{ note: _dossierNote(e), line: _dossierLine(e), "
               "chip: _dossierChip(e), text: _dossierText(e.dossier) }));")
    assert got["text"].startswith("Platform: unreadable (1 of 3) · Host: host 9.4 MB/s")
    assert "After the action: waiting, 3 min" in got["text"]
    for word in ("[read]", "[unreadable]", "[empty]", "[not applicable]", "[waiting]"):
        assert word in got["note"], word
    assert "why: 403 Forbidden" in got["note"] and "to measure (DH2)" in got["note"]
    assert "by the guest, forgeable" in got["note"] and "reads of Azure made" in got["note"]
    assert "▤ dossier · 1 unreadable · 1 waiting" in got["chip"]
    assert 'class="judge-why dossier-line"' in got["line"]


def test_a_state_the_page_does_not_know_is_drawn_unreadable_never_empty():
    f = json.dumps({"code": "F1a", "id": "x", "state": "peut_etre", "word": "", "said": "s"})
    got = _run(f"emit(JSON.stringify([_dossierWord({f}), _dossierWord({{state: 'vide', word: ''}})]));")
    assert got == ["unreadable", "unreadable"]


def test_a_card_without_a_dossier_never_breaks():
    """M6997: the card that breaks on an absent dossier."""
    got = _run("emit(JSON.stringify([_dossierNote(null), _dossierNote({}), _dossierNote({ dossier: null }), "
               "_dossierNote({ dossier: 'x' }), _dossierNote({ dossier: [] }), _dossierLine(undefined), "
               "_dossierChip(undefined), _dossierBadge(undefined), _dossierNote({ dossier: {} }, true)]));")
    assert got[:8] == ["", "", "", "", "", "", "", ""]
    assert "unreadable" in got[8]                         # a dossier with nothing in it says so, never blank


_DETAIL = js_engine.take(_GF, "_cardDetail", "_cardBody", "_cardQuery", "_cardSteps", "_looseSteps", "_ceilingOf",
                         "_ceilingNote", "_isExecuted", "_executedDetail", "ACTION_LABELS", "ACTION_LABELS_VERB",
                         "actionLabelVerb", "_auditHintNote") + r"""
const escTitle = e => 'Lesson', _relTime = iso => 'at ' + iso, _escCtx = () => '', _targetNote = () => '';
const _identityPlan = () => '', _enquiryNote = () => '', _unattributed = () => null;
"""


def test_the_folded_dossier_of_a_cards_details_stays_open_across_the_redraws():
    """M8480 (the relecture's bug): the window « details » redraws every 5 s (refreshState, _escWindowAgain) and its
    folded dossier closed each time. Kept by the card's id, as _jcOpen keeps a card's — a card with nothing to judge
    (a lesson_proposal, ENQ6a) drawn by _cardDetail too."""
    d = json.dumps({"id": "c1", "escalation_type": "lesson_proposal", "reason": "r",
                    "dossier": dv.view(_bree(), "bree.json", NOW)})
    got = _run(f"const e = {d}; const before = _cardDetail(e, 'bree'); dossierFold('c1');"
               " const again = _cardDetail(e, 'bree'), twice = _cardDetail(e, 'bree'); dossierFold('c1');"
               " emit(JSON.stringify({ before, again, twice, closed: _cardDetail(e, 'bree') }));",
               _DETAIL + "\nfunction dossierFold(id) { _dossierFold(id); }\n")
    tag = '<details class="esc-context dossier"'
    assert tag + " open" not in got["before"] and tag + " open" not in got["closed"]
    assert tag + " open" in got["again"] and tag + " open" in got["twice"]           # drawn again: still open
    assert 'data-on-click="dossierFold" data-click-args="[&quot;c1&quot;]"' in got["before"]
    assert ("  dossierFold(id) { if (typeof id === 'string' && typeof _dossierFold === 'function') _dossierFold(id); },"
            in _GF)                                                                  # the page's action, in its table


_JC_HELPERS = js_engine.take(_GF, "ACTION_LABELS", "ACTION_LABELS_VERB", "actionLabelVerb", "ESC_LABELS", "escLabel",
                             "_heldWord", "_isExecuted", "_executedDetail", "_ceilingOf", "_ceilingNote", "_cardSteps",
                             "_looseSteps", "_cardQuery", "_proposedLine", "_UNTIMED") + r"""
const _relTime = iso => 'at ' + iso, escTitle = c => c.title || 'Detection';
const _unattributed = c => null, _unattributedTxt = u => 'not attributed', _targetOf = c => c.target || null;
const _TARGET_KINDS = { control_plane: 'control plane', identity: 'identity' }, _isAnchored = c => false;
const _DETECTION_ONLY = new Set(['control_plane_change']), _FILED_BEFORE = 'filed before AL1c';
const _targetNote = (c, vm) => '', _enquiryNote = c => '', _identityPlan = c => '<i>plan</i>';
""" + _JC


def test_the_judge_card_folded_shows_the_line_unfolded_the_detail_and_without_one_nothing():
    d = json.dumps({"id": "c1", "escalation_type": "autonomous_action", "action": "isolate_vm", "reason": "r",
                    "dossier": dv.view(_bree(), "bree.json", NOW)})
    got = _run(f"const c = {d}; const folded = _jcHtml(c, 'w', {{}}); _jcOpen.add('w|c1');"
               " const open = _jcHtml(c, 'w', {}); const none = _jcHtml({ id: 'c2', reason: 'r' }, 'w', {});"
               " emit(JSON.stringify({ folded, open, none }));", _JC_HELPERS)
    assert "dossier-line" in got["folded"] and "<dt>Dossier</dt>" not in got["folded"]
    assert "<dt>Dossier</dt>" in got["open"] and "[unreadable]" in got["open"]
    # M2253 (JUG10: unfolded in the card, about three screens): folded, its line in its summary, its unfolding kept.
    assert '<details class="esc-context dossier" data-on-click="stop">' in got["open"]
    assert 'data-on-click="dossierFold" data-click-args="[&quot;c1&quot;]"' in got["open"]
    assert "dossier" not in got["none"]


def test_the_page_loads_the_dossier_before_the_cards_and_draws_it_on_each_isolated_badge():
    html = (STATIC / "glorfindel.html").read_text(encoding="utf-8")
    assert html.index("/static/dossier_card.js") < html.index("/static/judge_card.js") < html.index("/static/glorfindel.js")
    assert _GF.count("${_doorNote(s)}${_dossierBadge(s)}") == 3
    assert "const dossier = typeof _dossierNote === 'function' ? _dossierNote(e, true) : '';" in _GF
    assert "<button" not in _DC                                               # the dossier is not an action
