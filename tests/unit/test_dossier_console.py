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
        # DOS11: its lead read speaks first, its first sentence; what the family lacks follows, named (below)
        ("Platform", "illisible", "sauvegarde démarrée 2 min 37 s avant le signal"),
        ("Host", "lu", "host 9.4 MB/s at 02:35, the guest 11.1 at 02:34 (same size)"),
        ("Recurrence", "lu", "0 over 10 days"),
        ("Logins", "lu", "Accepted: 0 over 24 h"),
        ("After the action", "en_attente", "waiting, 3 min"),     # still waiting, and since when
        ("Decision", "lu", "isolate_vm at 0.92 by the model")]
    assert [(s["lead"], s["missing"]) for s in v["glance"]] == [
        ("lu", "1 of 3 unreadable (extensions_view)"), ("lu", ""), ("lu", ""), ("lu", ""),
        ("", ""),                               # its lead (drain) still waiting: the family says it, as before
        ("lu", "")]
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
    assert only == {"family": "F1", "label": "Platform", "state": "illisible", "said": "unreadable", "lead": "",
                    "missing": ""}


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


# ── DOS11: the lead fact speaks first, then what the family lacks; since the decision ────────────────────

NO_JOB = "no job of the vault from T − 30 min to T + 10 min. The write is not a backup of the vault."


def _f1(*facts) -> list[dict]:
    return dv.view(_bree(faits=list(facts)), now=NOW)["glance"]


def test_a_lead_empty_speaks_its_fact_first_sentence_then_what_lacks_named():
    """M1471: an empty lead excluded — « no job of the vault » hidden by one unreadable (Jonathan 16/12, ephemeral-b).
    M1473: the lead said whole, never its first sentence."""
    [s] = _f1(_f("F1a", "backup_job", "vide", NO_JOB), _f("F1c", "reboot", "lu", "no reboot"),
              _f("F1e", "guest_context", "illisible", "Syslog: not read", pourquoi="403"))
    assert s == {"family": "F1", "label": "Platform", "state": "illisible", "lead": "vide",
                 "said": "no job of the vault from T − 30 min to T + 10 min",
                 "missing": "1 of 3 unreadable (guest_context)"}
    assert dv._sentence("0.92 by the model. Then") == "0.92 by the model"        # a number's dot never cuts
    assert dv._sentence("") == "" and dv._sentence(None) == ""


def test_a_lead_missing_says_its_family_state_no_fact_further_on_speaks_in_its_place():
    """M1472: the first fact read further on speaks for a lead that is missing."""
    [s] = _f1(_f("F1a", "backup_job", "illisible", "x", pourquoi="403"), _f("F1c", "reboot", "lu", "no reboot"))
    assert (s["said"], s["lead"], s["missing"]) == ("unreadable (1 of 2)", "", "")
    [w] = _f1(_f("F1a", "backup_job", "en_attente", "x"), _f("F1c", "reboot", "lu", "no reboot"))
    assert (w["state"], w["said"], w["lead"]) == ("en_attente", "waiting, 3 min", "")
    # Not applicable never speaks nor lacks: the next in the declared order does.
    [n] = _f1(_f("F1a", "backup_job", "sans_objet", "x"), _f("F1c", "reboot", "vide", "no reboot over 24 h"))
    assert (n["said"], n["lead"], n["missing"]) == ("no reboot over 24 h", "vide", "")
    # The declared order, never the dossier's: reboot written first, backup_job still speaks.
    [o] = _f1(_f("F1c", "reboot", "lu", "no reboot"), _f("F1a", "backup_job", "lu", "a job at T − 2 min"))
    assert o["said"] == "a job at T − 2 min"
    # A lead with nothing to say says its state's word, never blank.
    [b] = _f1(_f("F1a", "backup_job", "vide", ""))
    assert (b["said"], b["lead"]) == ("empty", "vide")


def test_what_the_family_lacks_counted_by_state_named_when_one_or_two():
    """M1474: what the family lacks dropped after its lead."""
    held = "not composed: the dossier's Log Analytics budget of the minute is held (20 of 20 queries)"
    [s] = _f1(_f("F1a", "backup_job", "lu", "a job"), *[_f("F1b", f"x{i}", "illisible", "x") for i in range(3)],
              _f("F1c", "health_events", "illisible", "x", pourquoi=held), _f("F1d", "availability", "en_attente", "x"))
    assert s["missing"] == ("3 of 6 unreadable, 1 not composed: ceiling reached (health_events), "
                            "1 waiting 3 min (availability)")
    [two] = _f1(_f("F1a", "backup_job", "lu", "a job"), _f("F1b", "a", "illisible", "x"), _f("F1b", "b", "illisible", "x"))
    assert two["missing"] == "2 of 3 unreadable (a, b)"
    [long] = _f1(_f("F1a", "backup_job", "lu", "a job"), _f("F1b", "a" * 60, "illisible", "x"),
                 _f("F1b", "b" * 60, "illisible", "x"))
    assert len(long["missing"]) == dv.MISSING_MAX and long["missing"].endswith("…")


ENQ = {"trous": ["vault_jobs", "vault_activity", "perf_minute_series", "successful_auth_from_ip"],
       "lectures": [{"id": "vault_jobs", "etat": "en_attente"}, {"id": "vault_activity", "etat": "en_attente"},
                    {"id": "perf_minute_series", "etat": "echec"}, {"id": "successful_auth_from_ip", "etat": "refusee"}]}


def _settled(minutes: int, **over) -> dict:
    facts = [_f("F1a", "backup_job", "vide", NO_JOB), _f("F2", "guest_series", "en_attente", "x"),
             _f("F4a", "ssh_accepted", "illisible", "x", pourquoi="403")]
    return dv.view(_bree(faits=over.pop("faits", facts), regle_a=(T + timedelta(minutes=minutes)).isoformat(),
                         **over), now=NOW)


def test_since_the_decision_each_gap_faces_the_dossiers_fact_of_the_same_source():
    """M1476: a fact still missing said as the dossier's answer. M1477: the vault's activity paired with its jobs."""
    card = {"timestamp": (T + timedelta(seconds=40)).isoformat(), "enquete": ENQ}
    got = dv.since(card, _settled(16))
    assert got["head"] == "since the decision · the dossier, settled 15 min later"
    assert got["rows"] == [
        {"id": "vault_jobs", "was": "pending at the decision", "state": "vide",
         "said": "no job of the vault from T − 30 min to T + 10 min"},
        {"id": "vault_activity", "was": "pending at the decision", "state": "", "said": "not read by the dossier"},
        {"id": "perf_minute_series", "was": "failed at the decision", "state": "en_attente",
         "said": "dossier: still waiting"},
        {"id": "successful_auth_from_ip", "was": "refused at the decision", "state": "illisible",
         "said": "dossier: unreadable"}]
    # Each pair checked one by one: a window of the dossier narrower than the enquiry's is never its answer.
    assert dv.SINCE == {"vault_jobs": "backup_job", "perf_minute_series": "guest_series",
                        "successful_auth_from_ip": "ssh_accepted"}


def test_since_a_fact_that_reads_wider_answers_empty_and_says_its_reach_when_read():
    """M1479 (the relecture of DOS11): the enquiry kept the « Accepted » lines of the detection's address over 5 min,
    the dossier's fact counts those of every address over 24 h — read, never said as « the IP logged in »."""
    card = {"timestamp": (T + timedelta(seconds=40)).isoformat(),
            "enquete": {"trous": ["successful_auth_from_ip"], "lectures": [{"id": "successful_auth_from_ip",
                                                                           "etat": "en_attente"}]}}
    empty = _settled(16, faits=[_f("F4a", "ssh_accepted", "vide", "no 'Accepted' line of sshd in Syslog from T - 24 h "
                                                                  "to T - not 'nobody logged in'")])
    assert dv.since(card, empty)["rows"][0]["said"] == ("no 'Accepted' line of sshd in Syslog from T - 24 h to T - not "
                                                        "'nobody logged in'")
    read = _settled(16, faits=[_f("F4a", "ssh_accepted", "lu", "3 'Accepted' line(s) of sshd in Syslog over the last "
                                                                "24 h, accounts ops, from 2 address(es) (192.0.2.7, "
                                                                "198.51.100.9)")])
    assert dv.since(card, read)["rows"] == [
        {"id": "successful_auth_from_ip", "was": "pending at the decision", "state": "lu",
         "said": "dossier: 'Accepted' lines over 24 h from every address — the IP's not told apart"}]
    # Its reach, only on the pair that reads wider: the vault's jobs read still say their fact.
    assert set(dv.WIDER) <= set(dv.SINCE) and "vault_jobs" not in dv.WIDER


def test_since_said_when_the_dossier_settled_against_the_cards_time_never_since_when_before():
    card = {"timestamp": (T + timedelta(minutes=20)).isoformat(), "enquete": ENQ}
    assert dv.since(card, _settled(5))["head"] == "beside the decision · the dossier, settled 15 min before"
    assert dv.since(card, _settled(20))["head"] == "since the decision · the dossier, settled 0 min later"
    unsettled = dv.view(_bree(), now=NOW)
    assert dv.since(card, unsettled)["head"] == "since the decision · the dossier, not settled yet"
    # A card fired again replaced its reason and its enquiry (glorfindel/escalations.py): its last decision's time,
    # never its first (the relecture of DOS11).
    again = {**card, "timestamp": (T + timedelta(seconds=40)).isoformat(),
             "updated_at": (T + timedelta(minutes=30)).isoformat()}
    assert dv.since(again, _settled(16))["head"] == "beside the decision · the dossier, settled 14 min before"
    untimed = dv.since({"enquete": ENQ}, _settled(16))
    assert untimed["head"] == f"since the decision · the dossier, settled {(T + timedelta(minutes=16)).isoformat()}"


def test_since_reads_the_time_of_the_decision_first_never_a_note_after_it():
    """DOS13 (#2076): `decided_at` read before `updated_at`, which a note moves too. M2336: `updated_at` read first."""
    noted = {"timestamp": (T + timedelta(seconds=40)).isoformat(), "decided_at": (T + timedelta(seconds=40)).isoformat(),
             "updated_at": (T + timedelta(minutes=30)).isoformat(), "enquete": ENQ}
    assert dv.since(noted, _settled(16))["head"] == "since the decision · the dossier, settled 15 min later"
    # Unreadable, it is no time: read past to the one after it, as `updated_at` was.
    assert dv.since({**noted, "decided_at": ""}, _settled(16))["head"] == (
        "beside the decision · the dossier, settled 14 min before")


def test_since_a_card_of_before_without_decided_at_reads_its_updated_at_as_before():
    """DOS13: a card written before has no `decided_at` — its `updated_at`, else its first time, as DOS12 read it.
    M2337: the fallback on `updated_at` dropped, the card's first time read instead."""
    before = {"timestamp": (T + timedelta(seconds=40)).isoformat(), "updated_at": (T + timedelta(minutes=30)).isoformat(),
              "enquete": ENQ}
    assert dv.since(before, _settled(16))["head"] == "beside the decision · the dossier, settled 14 min before"
    first = {"timestamp": (T + timedelta(seconds=40)).isoformat(), "enquete": ENQ}
    assert dv.since(first, _settled(16))["head"] == "since the decision · the dossier, settled 15 min later"


def test_since_no_block_without_a_gap_a_dossier_composed_or_an_enquiry_of_its_shape():
    d = _settled(16)
    for card in ({}, {"enquete": "x"}, {"enquete": {"trous": []}}, {"enquete": {"trous": "vault_jobs"}},
                 {"enquete": {}}):
        assert dv.since(card, d) is None, card
    for doc in (None, "x", {}, {"status": "unreadable", "facts": []}):
        assert dv.since({"enquete": ENQ}, doc) is None, doc
    # A read's state the console does not name, or none: said as it was, never dropped; at most SINCE_MAX rows.
    odd = dv.since({"enquete": {"trous": ["vault_jobs", "x", *map(str, range(20))],
                                "lectures": [{"id": "vault_jobs", "etat": "non_permise"}, "a line", 4]}}, d)
    assert [r["was"] for r in odd["rows"][:2]] == ["non_permise at the decision", "? at the decision"]
    assert len(odd["rows"]) == dv.SINCE_MAX


def test_with_dossiers_carries_since_the_decision_and_a_failure_draws_no_block(monkeypatch):
    _write(_bree(regle_a=(T + timedelta(minutes=16)).isoformat(),
                 faits=[_f("F1a", "backup_job", "vide", NO_JOB)]))
    cards = [{"id": "a", "resource_id": VM, "signal_id": SIGNAL, "enquete": ENQ,
              "timestamp": (T + timedelta(seconds=40)).isoformat()},
             {"id": "b", "resource_id": VM, "signal_id": SIGNAL}]
    a, b = dv.with_dossiers(cards, {})
    assert a["since_decision"]["rows"][0]["said"] == "no job of the vault from T − 30 min to T + 10 min"
    assert b["since_decision"] is None and "since_decision" not in cards[0]
    monkeypatch.setattr(dv, "since", lambda *a, **k: 1 / 0)
    [c] = dv.with_dossiers(cards[:1], {})
    assert c["since_decision"] is None and c["dossier"]["status"] == "composed"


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
    assert got["text"].startswith("Platform: sauvegarde démarrée 2 min 37 s avant le signal · 1 of 3 unreadable "
                                  "(extensions_view) · Host: host 9.4 MB/s")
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


def test_the_line_drawn_a_lead_in_its_color_what_lacks_after_it_in_its_states():
    """M1475: what the family lacks never drawn on the line."""
    d = json.dumps({"dossier": dv.view(_bree(faits=[
        _f("F1a", "backup_job", "vide", NO_JOB), _f("F1e", "guest_context", "illisible", "x", pourquoi="403"),
        _f("F2", "host_vs_guest", "lu", "host 9.4 MB/s")]), "x.json", NOW)})
    got = _run(f"const e = {d}; emit(JSON.stringify({{ glance: _dossierGlance(e.dossier), "
               "text: _dossierText(e.dossier) }));")
    assert got["text"] == ("Platform: no job of the vault from T − 30 min to T + 10 min · 1 of 2 unreadable "
                           "(guest_context) · Host: host 9.4 MB/s")
    assert ('<span style="color:var(--text)">Platform: no job of the vault from T − 30 min to T + 10 min</span>'
            '<span style="color:var(--yellow)"> · 1 of 2 unreadable (guest_context)</span>') in got["glance"]
    assert '<span style="color:var(--green)">Host: host 9.4 MB/s</span>' in got["glance"]
    # A lead the page does not know: drawn in its family's state, as before — never green.
    odd = json.dumps({"glance": [{"label": "Platform", "state": "illisible", "said": "s", "lead": "peut_etre",
                                  "missing": "m"}]})
    assert _run(f"emit(JSON.stringify(_dossierGlance({odd})));") == '<span style="color:var(--yellow)">Platform: s</span>'


def test_the_line_writes_a_name_of_what_lacks_through_its_escape():
    d = json.dumps({"dossier": dv.view(_bree(faits=[_f("F1a", "backup_job", "lu", "a job"),
                                                    _f("F1b", EVIL, "illisible", "x")]), "x.json", NOW)})
    got = _run(f"const e = {d}; emit(JSON.stringify([_dossierGlance(e.dossier), _dossierLine(e), _dossierChip(e)]));")
    for html in got:
        assert "<img" not in html, html[:300]
    assert "&lt;img" in got[0]


_SINCE = {"head": "since the decision · the dossier, settled 15 min later", "rows": [
    {"id": "vault_jobs", "was": "pending at the decision", "state": "vide", "said": "no job of the vault"},
    {"id": "vault_activity", "was": "pending at the decision", "state": "", "said": "not read by the dossier"},
    {"id": "perf_minute_series", "was": "failed at the decision", "state": "en_attente",
     "said": "dossier: still waiting"},
    {"id": "x", "was": "w", "state": "illisible", "said": "dossier: unreadable"},
    {"id": "y", "was": "w", "state": "sans_objet", "said": "dossier: not applicable"}]}


def test_since_the_decision_drawn_one_row_per_gap_each_in_its_state():
    got = _run(f"emit(JSON.stringify(_dossierSince({{ since_decision: {json.dumps(_SINCE)} }})));")
    assert got.startswith('<div class="dossier-since"><div class="dossier-since-h">since the decision · the dossier, '
                          'settled 15 min later</div>')
    assert ('<div class="dossier-since-r"><span class="dossier-since-id">vault_jobs</span><span><span '
            'style="color:var(--dim)">pending at the decision →</span> <span style="color:var(--text)">no job of the '
            'vault</span></span></div>') in got
    assert '<span style="color:var(--dim)">not read by the dossier</span>' in got
    assert '<span style="color:var(--cyan)">dossier: still waiting</span>' in got
    assert '<span style="color:var(--yellow)">dossier: unreadable</span>' in got
    assert '<span style="color:var(--dim)">dossier: not applicable</span>' in got     # never the alert's yellow
    assert got.count('class="dossier-since-r"') == 5


def test_since_the_decision_writes_everything_through_its_escape_and_never_breaks():
    """M1478: the dossier's sentence written raw in the block."""
    evil = {"head": EVIL, "rows": [{"id": EVIL, "was": EVIL, "state": EVIL, "said": EVIL}]}
    got = _run(f"emit(JSON.stringify(_dossierSince({{ since_decision: {json.dumps(evil)} }})));")
    assert "<img" not in got and got.count("&lt;img") == 4
    odd = _run("emit(JSON.stringify([_dossierSince(null), _dossierSince({}), _dossierSince({ since_decision: 'x' }), "
               "_dossierSince({ since_decision: { rows: 'x' } }), _dossierSince({ since_decision: { rows: [null, 1] } }),"
               " _dossierSince({ since_decision: { rows: [{}] } })]));")
    assert odd[:5] == ["", "", "", "", ""]
    assert "since the decision" in odd[5] and ">?</span>" in odd[5]          # a row of nothing: said, never blank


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
    assert ("  dossierFold(id) { if (typeof id === 'string' && typeof _dossierFold === 'function') _dossierFold(id, _foldTo()); },"
            in _GF)                                                                  # the page's action, in its table


def test_the_dossier_folds_to_what_the_click_makes_it_read_from_the_page():
    """M2399 (JUG12, the relecture of DPL1): the set flipped on each click, never the page read — a set and a page that
    disagreed (a click lost in a redraw) stayed crossed: the dossier shown open, kept closed, and the other way.
    Set to what the click makes it: its <details> open before the click (the actions run in capture) closes it."""
    got = _run(r"""
let _target = null;
""" + js_engine.take(_GF, "_foldTo") + r"""
const click = (open, tag = 'DETAILS') => { _target = { parentElement: { tagName: tag, open } };
  const to = _foldTo(); _dossierFold('c1', to); _target = null; return [to, _dossierOpen.has('c1')]; };
_dossierOpen.add('c1');
const crossed = click(false);               // the set says open, the page shows it closed: the click opens it
const again = click(false);                 // clicked again while the page shows it closed (a redraw): still open
const closes = click(true);
const outside = click(true, 'DIV');         // not a summary's: as before, flipped
emit(JSON.stringify({ crossed, again, closes, outside, none: (() => { _target = null; return _foldTo() === undefined; })() }));""", "")
    assert got == {"crossed": [True, True], "again": [True, True], "closes": [False, False],
                   "outside": [None, True], "none": True}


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


def test_the_judge_card_says_since_the_decision_under_the_watchs_notes_unfolded_only():
    d = json.dumps({"id": "c1", "escalation_type": "mode_hold", "action": "snapshot", "reason": "Plafond. — Note.",
                    "since_decision": _SINCE})
    got = _run(f"const c = {d}; const folded = _jcHtml(c, 'w', {{}}); _jcOpen.add('w|c1');"
               " emit(JSON.stringify({ folded, open: _jcHtml(c, 'w', {}) }));", _JC_HELPERS)
    assert 'class="dossier-since"' not in got["folded"]
    happened = got["open"].split("<dt>Happened</dt>", 1)[1].split("</dd>", 1)[0]
    assert happened.index("Plafond") < happened.index('class="dossier-since"')     # the watch's words first, kept


def test_the_page_loads_the_dossier_before_the_cards_and_draws_it_on_each_isolated_badge():
    html = (STATIC / "glorfindel.html").read_text(encoding="utf-8")
    assert html.index("/static/dossier_card.js") < html.index("/static/judge_card.js") < html.index("/static/glorfindel.js")
    assert _GF.count("${_doorNote(s)}${_dossierBadge(s)}") == 3
    assert "const dossier = typeof _dossierNote === 'function' ? _dossierNote(e, true) : '';" in _GF
    assert "<button" not in _DC                                               # the dossier is not an action


# ── DOS12 (#2036): the block « since the decision » in TO JUDGE too ─────────────────────────────────────────────────

def test_to_judge_serves_since_the_decision_with_a_gap_and_none_without():
    """`/api/to-judge` carries the enquiry and the card's times (escalations.to_judge), so the block is drawn there as in
    its VM's window — acknowledged too, out of `/api/state`. A card without a gap, or one of before: no block."""
    _write(_bree(regle_a=(T + timedelta(minutes=16)).isoformat(), faits=[_f("F1a", "backup_job", "vide", NO_JOB)]))
    gap = escalations.record(SIGNAL, VM, "isolate_vm", "mode_hold", "held", enquete=ENQ)
    none = escalations.record(SIGNAL, VM, "snapshot", "mode_hold", "held too", enquete={**ENQ, "trous": []})
    old = escalations.record(SIGNAL, VM, "block_suspicious_ip", "mode_hold", "of before")
    escalations.resolve(gap)                                          # acknowledged, not judged: still to judge
    cards = {c["id"]: c for c in console().get("/api/to-judge").json()["cards"]}
    assert [r["id"] for r in cards[gap]["since_decision"]["rows"]] == ENQ["trous"]
    assert cards[gap]["since_decision"]["rows"][0]["said"] == "no job of the vault from T − 30 min to T + 10 min"
    assert cards[gap]["dossier"]["status"] == "composed" and cards[gap]["enquete"]["trous"] == ENQ["trous"]
    assert cards[none]["since_decision"] is None and cards[old]["since_decision"] is None
    assert cards[old]["enquete"] is None


def test_a_line_of_to_judge_draws_since_the_decision_unfolded_with_a_gap_and_never_without():
    """The list's card (`_jcHtml(c, 'list', { line: true })`), from what `/api/to-judge` serves: the block under the
    watch's notes, as in its VM's window; absent on the card without a gap."""
    _write(_bree(regle_a=(T + timedelta(minutes=16)).isoformat(), faits=[_f("F1a", "backup_job", "vide", NO_JOB)]))
    gap = escalations.record(SIGNAL, VM, "isolate_vm", "mode_hold", "Plafond. — Note.", enquete=ENQ)
    none = escalations.record(SIGNAL, VM, "snapshot", "mode_hold", "held")
    cards = {c["id"]: c for c in console().get("/api/to-judge").json()["cards"]}
    got = _run(f"const a = {json.dumps(cards[gap])}, b = {json.dumps(cards[none])};"
               " const folded = _jcHtml(a, 'list', { line: true }); _jcOpen.add('list|' + a.id);"
               " _jcOpen.add('list|' + b.id);"
               " emit(JSON.stringify({ folded, open: _jcHtml(a, 'list', { line: true }),"
               " none: _jcHtml(b, 'list', { line: true }) }));", _JC_HELPERS)
    assert 'class="dossier-since"' not in got["folded"]
    happened = got["open"].split("<dt>Happened</dt>", 1)[1].split("</dd>", 1)[0]
    assert happened.index("Plafond") < happened.index('class="dossier-since"')
    assert "no job of the vault from T − 30 min to T + 10 min" in happened
    assert "<dt>Happened</dt>" in got["none"] and 'class="dossier-since"' not in got["none"]


# ── DOS13 (#2076): the time of the decision on the card, never moved by a note ─────────────────────────────────────

class _Clock(datetime):
    """The watch's clock, set by the test: `glorfindel.escalations` stamps its writes with it."""
    at = T

    @classmethod
    def now(cls, tz=None):
        return cls.at


def _at(monkeypatch, minutes: int) -> str:
    monkeypatch.setattr(escalations, "datetime", _Clock)
    _Clock.at = T + timedelta(minutes=minutes)
    return _Clock.at.isoformat()


def _stored(esc_id: str) -> dict:
    return next(e for e in escalations.all_escalations() if e["id"] == esc_id)


def test_a_note_after_the_dossier_never_moves_the_time_of_the_decision(monkeypatch):
    """The card decided at T + 1 min, its dossier settled at T + 16 min, then noted — the watch's check of an identity,
    a reason brought up to date (`refresh`: the corroboration's wait, the drain, the reassertion), the door read: its
    `updated_at` moves, its `decided_at` never; the block still says « since ». M2332: the card created without it.
    M2334: `refresh` writes it. M2335: TO JUDGE does not serve it."""
    decided = _at(monkeypatch, 1)
    card = escalations.record(SIGNAL, VM, "isolate_vm", "mode_hold", "held", enquete=ENQ)
    door = escalations.record(SIGNAL, VM, "release_isolation", "lift_door_open", "door", enquete=ENQ)
    assert _stored(card)["decided_at"] == _stored(card)["timestamp"] == decided
    _at(monkeypatch, 20)
    assert escalations.note_identity_check(card, {"requested_at": "", "held": True})
    noted = _at(monkeypatch, 25)
    assert escalations.refresh(card, "held — the corroboration waits")
    assert escalations.note_door_read(VM, {"verdict": "open", "read_at": noted}) == 1
    for esc_id in (card, door):
        stored = _stored(esc_id)
        assert (stored["decided_at"], stored["updated_at"]) == (decided, noted), esc_id
        assert dv.since(stored, _settled(16))["head"] == "since the decision · the dossier, settled 15 min later"
    [served] = [c for c in escalations.to_judge() if c["id"] == card]
    assert served["decided_at"] == decided and served["updated_at"] == noted
    assert dv.since(served, _settled(16))["head"] == "since the decision · the dossier, settled 15 min later"


def test_a_decision_made_again_after_the_dossier_says_beside_it(monkeypatch):
    """The card fired again with a confidence that moves (`material`: its reason and its enquiry replaced) at
    T + 30 min, after its dossier settled: a new decision — the block says « beside », never « since ». M2333: the
    rewrite leaves `decided_at` at the first decision."""
    first = _at(monkeypatch, 1)
    card = escalations.record(SIGNAL, VM, "isolate_vm", "mode_hold", "held", confidence=0.5, enquete=ENQ)
    again = _at(monkeypatch, 30)
    assert escalations.record(SIGNAL, VM, "isolate_vm", "mode_hold", "held again", confidence=0.9,
                              enquete=ENQ) == card
    stored = _stored(card)
    assert (stored["timestamp"], stored["decided_at"], stored["updated_at"]) == (first, again, again)
    assert dv.since(stored, _settled(16))["head"] == "beside the decision · the dossier, settled 14 min before"
    # Seen again without a new decision (the same confidence): its time stays the decision's.
    _at(monkeypatch, 40)
    escalations.record(SIGNAL, VM, "isolate_vm", "mode_hold", "held again", confidence=0.9, enquete=ENQ)
    assert _stored(card)["decided_at"] == again
