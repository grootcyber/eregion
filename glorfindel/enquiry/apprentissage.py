"""The learning loop of the enquiry, its human part (ENQ6a, #1312; `docs/design/enquete-raisonnee.md` §3.3, §3.4,
§8): what reaches the base (`evolutions.py`), from which source and with which weight. **Written by the watch
alone; shown to the human alone.** The model is shown the seed (`decision._section_fiche`, the empty lessons),
whatever the base learned: ENQ6b brings the learned states to the model, after its harness session and the
maintainer's end-to-end run (tests/unit/test_enquiry_learning.py binds the message to the byte).

**The events**, each a `knowledge.Lecon`, appended and never rewritten (the store's triggers): a later word of
the same source on the same occasion is a new event, which `derniers` reads in place of the former.
- **the cycle's** (`du_cycle`, at the end of `store_cycle`, by `interrupteur.retenir`): per hypothesis the
  model cited, its own verdict (`modele`, 0.1: it never counts); per hypothesis the code settled by its
  predicate, the code's verdict (`lecture`, weighed by the weakest author of the reads it rests on: 0.5 for the
  platform's, 0.2 for the guest's or an unknown one) — a source that *reads* says whether the hypothesis held
  on this cycle. Never a VM (Q9), never the signal's source: an exercise's cycle is read like any other.
- **a word withdrawn** (`retraits`): the human back to « unsure », a hypothesis no longer settled — a
  `retire` takes the former word's place on its occasion, never counted nor applied;
- **the human's** (`du_carte`, at the watch's housekeeping): a verdict on a hypothesis (Q6: the console, the
  bot; `glorfindel/hypothesis_verdict.py`), and the card's own verdict, read as the truth it says (a real
  attack, a false alarm) on each hypothesis the code settled on that card — `verdict`, 0.8. A source that
  *knows* says whether the hypothesis was right. **Never with an accord**: a lesson that relaxes waits for one,
  which a verdict never carries (§3.4) — it is proposed (`relache.py`).
- **the bench's** (`du_carte`): an exercise card whose verdict proposed (VP1) Jonathan confirmed — its truth
  the declared attack, on each hypothesis the code settled — `banc`, 1.0. An exercise's card judged by hand,
  or not confirmed, teaches nothing — neither its card verdict nor a verdict on one of its hypotheses: **an
  exercise never teaches « it is an exercise »**
  (§3.3, rule 4), its lessons say what an indicator was worth during a real attack, never a window.
- **the dossier's** (`du_dossier`, DOS3 and DOS4): F1a, the vault's job read by the platform, on T1486-H2's
  term of a backup started in the five minutes before the signal — `dossier`, by the fact's author.
**Only the bench and a human change a state** (`knowledge.SOURCES_D_ETAT`): a fact of the guest, the code's
verdict on the guest's rows, the model — they count, or not, and never change a state.
"""
from __future__ import annotations

from datetime import datetime, timezone

from glorfindel.enquiry import catalog, knowledge

CYCLE, CARTE, BANC_REF, DOSSIER_REF = "cycle:", "carte:", "banc:", "dossier:"
FIELD = "hypothesis_verdicts"           # the card's verdicts per hypothesis (glorfindel/hypothesis_verdict.py)
ATTAQUE, BENIN = "attaque", "benin"
_TENU = {"confirme": knowledge.CONFIRME, "infirme": knowledge.CONTREDIT}
_HUMAIN = {"right": knowledge.CONFIRME, "wrong": knowledge.CONTREDIT}      # « unsure » teaches nothing
PORTEURS = (catalog.LIGNES, catalog.VIDE)
# The author of a read, from the weakest (§6.3): the guest's forgeable, provocable, Glorfindel's, the platform's.
_FORCE = {catalog.GUEST_FORGEABLE: 0, catalog.GUEST_PROVOCABLE: 1, knowledge.GLORFINDEL: 2, catalog.PLATFORM: 3}
REF_MAX = 200
_BASE: list = []


def base() -> knowledge.Base:
    """The seed, read once per process (never written: the watch never writes the seed, §3.2)."""
    if not _BASE:
        _BASE.append(knowledge.charger())
    return _BASE[0]


def _ref(prefix: str, value) -> str:
    return f"{prefix}{str(value or '')[:REF_MAX]}"


def _hypotheses(fiche: knowledge.Fiche | None) -> dict[str, knowledge.Hypothese]:
    return {h.id: h for h in fiche.hypotheses} if fiche is not None else {}


# ── The cycle's events (§8.1) ─────────────────────────────────────────────────────────────────────

def _plus_faible(lectures_hyp, lectures: dict) -> str:
    """The weakest author among `lectures_hyp` this cycle read and that can carry a verdict — "" when none
    is known (the weight of an unknown author is the guest's)."""
    authors = [str(lectures[r].get("auteur") or "") for r in lectures_hyp
               if r in lectures and lectures[r].get("servie", True) and lectures[r].get("etat") in PORTEURS]
    known = [a for a in authors if a in _FORCE]
    if not known or len(known) != len(authors):
        return ""
    return min(known, key=_FORCE.get)


def du_cycle(state: dict) -> list[knowledge.Lecon]:
    """The events of this cycle's enquiry (the module's docstring): the model's citations, the code's
    verdicts. [] without an enquiry, without a sheet, or without a signal's id."""
    enquete = state.get("enquete") if isinstance(state.get("enquete"), dict) else {}
    signal = state.get("signal") if isinstance(state.get("signal"), dict) else {}
    hyps = _hypotheses(base().fiches.get(str(enquete.get("fiche") or ""))) if enquete.get("fiche") else {}
    if not hyps or not signal.get("signal_id"):
        return []
    ref = _ref(CYCLE, signal["signal_id"])
    lectures = {str(x.get("id")): x for x in enquete.get("lectures") or [] if isinstance(x, dict)}
    out = []
    for h in enquete.get("hypotheses") or []:            # the model's citations, as the code checked them
        if isinstance(h, dict) and h.get("id") in hyps and h.get("modele") in _TENU:
            out.append(knowledge.Lecon(h["id"], knowledge.MODELE, _TENU[h["modele"]], ref))
    for hid, verdict in (enquete.get("verdicts_code") or {}).items():
        if hid in hyps and verdict in _TENU:
            out.append(knowledge.Lecon(hid, knowledge.LECTURE, _TENU[verdict], ref,
                                       auteur=_plus_faible(hyps[hid].lectures, lectures)))
    return out


# ── The human's and the bench's (§8.2, §8.4) ──────────────────────────────────────────────────────

def _pointe(hyp: knowledge.Hypothese, verdict) -> str:
    """Where the hypothesis's verdict on a cycle pointed: the attack, the benign, or nowhere ("")."""
    if verdict not in _TENU or hyp.sens == knowledge.AUCUN:
        return ""
    held = verdict == "confirme"
    return ATTAQUE if held == (hyp.sens == knowledge.CONFIRME) else BENIN


def verite(card: dict) -> str:
    """What the card's verdict says happened: a real attack, a false alarm, or "" (unsure, a « wrong »
    whose cause is unsaid after a gesture, no verdict). Read one way only (VRD1's causes)."""
    from glorfindel import verdict_cause
    verdict, gesture = card.get("verdict"), verdict_cause.gesture(card.get("action"))
    if verdict == "right":
        return ATTAQUE if gesture else BENIN
    if verdict == "wrong":
        cause = verdict_cause.of(card)
        if not gesture:
            return ATTAQUE
        return BENIN if cause == verdict_cause.FALSE_ALARM else ATTAQUE if cause == verdict_cause.TOO_STRONG else ""
    return ""


def banc_confirme(card: dict) -> bool:
    """The card is the bench's: an exercise's, its verdict the one VP1 proposed, confirmed by the operator."""
    return (card.get("source") == "exercise" and bool(card.get("exercise_run"))
            and card.get("verdict_from") == "proposed" and card.get("verdict") == "right")


def _par_le_code(h: dict) -> bool:
    return str(h.get("par") or "").startswith("le code")


def _par_hypothese(card: dict, shown: dict, cid: str) -> list[knowledge.Lecon]:
    """The verdicts on a hypothesis a card carries: the human's own word, right or wrong (unsure: none)."""
    given = card.get(FIELD) if isinstance(card.get(FIELD), dict) else {}
    out = []
    for hid in shown:
        word = given.get(hid) if isinstance(given.get(hid), dict) else {}
        if word.get("verdict") in _HUMAIN:
            out.append(knowledge.Lecon(hid, knowledge.VERDICT, _HUMAIN[word["verdict"]], _ref(CARTE, cid)))
    return out


def du_carte(card: dict) -> list[knowledge.Lecon]:
    """The human's and the bench's events of one card (the module's docstring). [] on a card without an
    enquiry, or whose sheet is not the seed's."""
    q = card.get("enquete") if isinstance(card.get("enquete"), dict) else {}
    hyps = _hypotheses(base().fiches.get(str(q.get("fiche") or ""))) if q.get("fiche") else {}
    cid = str(card.get("id") or "")
    if not hyps or not cid:
        return []
    # DOS12b (#2074): a stored card's hypotheses read only from a list — a line written by hand shows none.
    listed = q.get("hypotheses") if isinstance(q.get("hypotheses"), list) else []
    shown = {h["id"]: h for h in listed if isinstance(h, dict) and h.get("id") in hyps}
    exercice = card.get("source") == "exercise"
    # Rule 4: on an exercise's card, no human word is a lesson — neither its card verdict nor a verdict on a
    # hypothesis (« it was only an exercise »); only the bench's, its verdict proposed and confirmed.
    out = [] if exercice else _par_hypothese(card, shown, cid)
    if exercice:
        truth, genre, ref = (ATTAQUE, knowledge.BANC, _ref(BANC_REF, cid)) if banc_confirme(card) else ("", "", "")
    else:
        truth, genre, ref = verite(card), knowledge.VERDICT, _ref(CARTE, cid)
    if not truth:
        return out
    for hid, h in shown.items():
        if genre == knowledge.VERDICT and hid in {le.hypothese for le in out}:
            continue                                     # the human said it of this hypothesis: their word
        if _par_le_code(h) and (to := _pointe(hyps[hid], h.get("verdict"))):
            out.append(knowledge.Lecon(hid, genre, knowledge.CONFIRME if to == truth else knowledge.CONTREDIT, ref))
    return out


# ── The dossier's (§8.3) ──────────────────────────────────────────────────────────────────────────

_F1A_AVANT_S = 300                       # T1486-H2: a Backup job started in [T0 − 5 min, T0]


def _f1a(fact: dict) -> str:
    """F1a's word on T1486-H2's term « a Backup job of the vault started in the five minutes before »."""
    if fact.get("etat") == "vide":
        return knowledge.CONTREDIT
    if fact.get("etat") != "lu":
        return ""
    jobs = ((fact.get("valeurs") or {}).get("liste") or []) if isinstance(fact.get("valeurs"), dict) else []
    near = [j for j in jobs if isinstance(j, dict) and str(j.get("operation") or "").lower() == "backup"
            and isinstance(j.get("ecart_s"), (int, float)) and -_F1A_AVANT_S <= j["ecart_s"] <= 0]
    return knowledge.CONFIRME if near else knowledge.CONTREDIT


# A fact of the dossier → (the technique of its sheet, the hypothesis it speaks of, how it reads).
FAITS = {("F1a", "backup_job"): ("T1486", "T1486-H2", _f1a)}


def du_dossier(doc: dict) -> list[knowledge.Lecon]:
    """The dossier's events: each fact `FAITS` reads, on its hypothesis, weighed by the fact's author."""
    sid = str(doc.get("signal_id") or "")
    if not sid:
        return []
    out = []
    for f in doc.get("faits") or []:
        if not isinstance(f, dict) or (f.get("code"), f.get("id")) not in FAITS:
            continue
        technique, hid, lire = FAITS[(f["code"], f["id"])]
        if doc.get("ttp") != technique or hid not in _hypotheses(base().fiches.get(technique)):
            continue
        if verdict := lire(f):
            out.append(knowledge.Lecon(hid, knowledge.DOSSIER, verdict, _ref(DOSSIER_REF, sid),
                                       auteur=str(f.get("auteur") or "")[:40]))
    return out


# ── Appended, never rewritten; a later word read in place of the former ───────────────────────────

def _cle(le: knowledge.Lecon) -> tuple:
    return (le.hypothese, le.genre, le.ref, le.auteur)


def derniers(lecons) -> list[knowledge.Lecon]:
    """Each source's last word on each occasion (its hypothesis, its genre, its reference, its author), in
    the order of the last words: a verdict given again replaces the former in what is computed, never in the
    store, which keeps both."""
    last: dict = {}
    for le in lecons:
        last.pop(_cle(le), None)
        last[_cle(le)] = le
    return list(last.values())


def retraits(cartes, lecons, deja) -> list[knowledge.Lecon]:
    """For each card read, each of its own occasions (``carte:<id>``, ``banc:<id>``) whose last word in the store
    is a verdict and that the card no longer says — the human back to « unsure », a card verdict withdrawn, a
    hypothesis no longer settled, an exercise judged again by hand: a withdrawal (`knowledge.RETIRE`), which
    takes that word's place, never counted nor applied."""
    dites = {_cle(le) for le in lecons}
    refs = {r for c in cartes or () if isinstance(c, dict) and c.get("id")
            for r in (_ref(CARTE, c["id"]), _ref(BANC_REF, c["id"]))}
    return [knowledge.Lecon(le.hypothese, le.genre, knowledge.RETIRE, le.ref, auteur=le.auteur)
            for le in derniers(deja)
            if le.ref in refs and le.verdict in (knowledge.CONFIRME, knowledge.CONTREDIT) and _cle(le) not in dites]


def nouvelles(lecons, deja) -> list[knowledge.Lecon]:
    """Of `lecons`, those the store does not say already as its last word on their occasion."""
    known = {_cle(le): (le.verdict, le.accord, le.texte, le.effet) for le in derniers(deja)}
    out = []
    for le in derniers(lecons):
        if known.get(_cle(le)) != (le.verdict, le.accord, le.texte, le.effet):
            out.append(le)
    return out


def ajouter(lecons, store=None, now: datetime | None = None) -> int:
    """`lecons` appended to the store (`evolutions.Evolutions`), those it says already left out: the count."""
    from glorfindel.enquiry import evolutions
    lecons = list(lecons)
    if not lecons:
        return 0
    store = store if store is not None else evolutions.Evolutions()
    deja, _ = store.lire()
    new = nouvelles(lecons, deja)
    for le in new:
        store.ajouter(le, now=now)
    return len(new)


def au_cycle(state: dict, store=None) -> int:
    """At the end of the cycle (`store_cycle`, through `interrupteur.retenir`): this cycle's events."""
    return ajouter(du_cycle(state), store)


def passe(store=None, cartes=None, dossiers=None, now: datetime | None = None) -> dict:
    """The watch's pass (its housekeeping, every minute): the cards' and the dossiers' events appended,
    then the lessons that relax proposed (`relache.proposer`). Local files only: no call to Azure nor to a
    model. Returns what it did: {"ajoutes": n, "cartes": [ids of the proposal cards written], "fermees": [ids of
    the proposal cards closed, their lesson withdrawn]}."""
    from glorfindel import dossier as dossier_, escalations
    from glorfindel.enquiry import evolutions, relache
    cartes = escalations.all_escalations() if cartes is None else cartes
    dossiers = [d for _, d in dossier_.dossiers()] if dossiers is None else dossiers
    lecons = [le for c in cartes if isinstance(c, dict) and c.get("enquete") for le in du_carte(c)]
    lecons += [le for d in dossiers if isinstance(d, dict) for le in du_dossier(d)]
    if not lecons and (store is None and not evolutions.MAGASIN.exists()):
        return {"ajoutes": 0, "cartes": [], "fermees": []}
    store = store if store is not None else evolutions.Evolutions()
    deja, _ = store.lire()
    lecons += retraits(cartes, lecons, deja)          # a word withdrawn: said in the store, never left standing
    n = ajouter(lecons, store, now=now)
    tout, _ = store.lire()
    last = derniers(tout)
    closed = relache.fermer(base(), last, cartes)
    written = relache.proposer(base(), last, cartes, now=now or datetime.now(timezone.utc))
    return {"ajoutes": n, "cartes": written, "fermees": closed}


# ── What the human sees (§3.4, §8.2) ──────────────────────────────────────────────────────────────

def appris(fiche: knowledge.Fiche | None, lecons) -> dict[str, dict]:
    """Per hypothesis of `fiche`, what the base learned, for the human only: its state, its counts, how many
    lessons wait for an accord or for a PR."""
    if fiche is None:
        return {}
    seed = {h.id: h.etat for h in fiche.hypotheses}
    out = {}
    for v in knowledge.evolutions(fiche, derniers(lecons)):
        out[v.id] = {"etat": v.etat, "etat_graine": seed.get(v.id, knowledge.PROPOSEE), "effet": v.effet,
                     "confirmations": v.confirmations, "contradictions": v.contradictions,
                     "en_attente": len(v.en_attente_accord), "a_relire_en_pr": len(v.a_relire_en_pr)}
    return out


def lecons_lues() -> tuple[list[knowledge.Lecon], list[str]]:
    """The store's events, read only ([] when there is none yet) — the console's, the card's."""
    from glorfindel.enquiry import evolutions
    return evolutions.lire_seul()


def appris_de(fiche_id: str) -> dict[str, dict]:
    """What the base learned of the sheet `fiche_id`, read only — {} when it cannot be read: a card is
    written all the same, its hypotheses without what was learned."""
    try:
        lecons, _ = lecons_lues()
        return appris(base().fiches.get(fiche_id), lecons) if lecons else {}
    except Exception:
        return {}


def vue_humaine(cartes=None, now: datetime | None = None) -> dict:
    """What the console shows of the base (read only): each sheet, each hypothesis's learned state, the
    lessons that relax proposed by their two paths, the client's layer in force, the rows that do not read."""
    from glorfindel import escalations
    from glorfindel.enquiry import relache
    now = now or datetime.now(timezone.utc)
    lecons, refus = lecons_lues()
    lecons = derniers(lecons)
    cartes = escalations.all_escalations() if cartes is None else cartes
    b = base()
    fiches = []
    for fiche in b.fiches.values():
        a = appris(fiche, lecons)
        fiches.append({"technique": fiche.technique, "nom": fiche.nom, "grave": fiche.grave,
                       "hypotheses": [{"id": hid, "enonce": next((h.enonce for h in fiche.hypotheses if h.id == hid),
                                                                 "")[:300], **row} for hid, row in a.items()]})
    props = relache.propositions(b, lecons, cartes)
    return {"fiches": fiches, "evenements": len(lecons), "refus": refus[:20],
            "graine": [relache.dict_de(p) for p in props if p.chemin == relache.GRAINE][:20],
            "couche_proposee": [relache.dict_de(p) for p in props if p.chemin == relache.COUCHE][:20],
            "couche": relache.actives(cartes, now)[:50],
            "modele": "the seed only (ENQ6b will show the learned states to the model, after its session and run)"}
