"""What relaxes, proposed by its two paths (ENQ6a, #1312; `docs/design/enquete-raisonnee.md` §3.4, Q3 of 23/11).

**Relaxing is always confirmed; tightening may apply alone** (`knowledge.appliquee`): a lesson that gives credit
to a hypothesis that relaxes, or takes it from one that tightens, waits for a human's accord; nothing here gives
one. A lesson that relaxes is proposed, and **only a human verdict or the bench proposes**: the model (0.1), a
fact of the guest (0.2), even a fact of the platform (0.5) are listed among a proposal's sources, never a
proposal alone — a series conditioned by a local user (§3.5) shows on the proposal, it never makes one.

- **A general lesson** (`GRAINE`), true for any client — the bench's, whose truth is the declared attack:
  a PR on the seed, **prepared** (its text, `texte_pr`), shown in the console, **never pushed by the watch**
  (nothing here runs git, gh, nor writes the seed: `glorfindel/enquiry/fiches/` changes by a reviewed PR,
  measured at the harness).
- **A lesson proper to the environment** (`COUCHE`) — the human verdicts on the cards of one VM and one rule:
  a card of the client's layer (`escalations.LESSON_TYPE`), **narrow** (one VM, one rule, one motif: the
  hypothesis) and **dated** (a deadline, `JOURS_MAX` days at most, `JOURS_DEFAUT` proposed — the exceptions of
  PRT3's form), accepted by the human on the card (`hypothesis_verdict.accept_lesson`), signed by the queue of
  actions (FS1) once it exists. It never touches the seed shipped to all.
- **A grave technique is never relaxed** (§7.3): a lesson accepted on one writes only text — for the human
  today, for the model with ENQ6b; the floor V-11 extended (`decision.plancher_grave`) reads neither the base
  nor this layer, and its card proposes the containment whatever was accepted.
- **The layer in force** (`actives`): the accepted lessons, each held again to its narrowness and its
  deadline when read — a lesson broader than its object, or past its deadline, or without one, is not in force.
"""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from glorfindel.enquiry import knowledge
from glorfindel.enquiry.apprentissage import BANC_REF, CARTE, CYCLE, DOSSIER_REF

GRAINE, COUCHE = "graine", "couche"
JOURS_DEFAUT, JOURS_MAX = 7, 30
SOURCES_MAX = 20
REPROPOSE_APRES = timedelta(days=JOURS_MAX)    # a lesson left (not accepted) is not proposed again before
_VM = re.compile(r"^/subscriptions/[0-9a-z-]+/resourcegroups/[^/*?\s]+/providers/microsoft\.compute/"
                 r"virtualmachines/[^/*?\s]+$", re.IGNORECASE)
_REGLE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,119}$")


@dataclass(frozen=True)
class Proposition:
    """A lesson that relaxes, proposed: its path, its hypothesis, its object (the layer's), its sources."""
    chemin: str
    technique: str
    hypothese: str
    enonce: str
    grave: bool
    vm: str = ""
    regle: str = ""
    sources: tuple = ()
    texte: str = ""


def _source(le: knowledge.Lecon) -> dict:
    return {"genre": le.genre, "poids": knowledge.poids(le.genre, le.auteur), "verdict": le.verdict,
            "ref": le.ref[:220], "auteur": le.auteur[:40]}


def _objet(card: dict) -> tuple[str, str]:
    """(VM, rule) of a card, or ("", "") — a detection attributed to no VM has no object of the layer."""
    from glorfindel.escalations import rule_of
    if (card.get("attribution") or {}).get("state") == "unattributed":
        return "", ""
    return str(card.get("resource_id") or ""), rule_of(card)


def _cartes_par_ref(cartes) -> dict[str, dict]:
    """Each reference a lesson can carry → the card it is about (by its id, or its signal's)."""
    out = {}
    for c in cartes or ():
        if isinstance(c, dict) and c.get("enquete"):
            out[f"{CARTE}{c.get('id')}"] = c
            out[f"{BANC_REF}{c.get('id')}"] = c
            if c.get("signal_id"):
                out.setdefault(f"{CYCLE}{c['signal_id']}", c)
                out.setdefault(f"{DOSSIER_REF}{c['signal_id']}", c)
    return out


def propositions(base: knowledge.Base, lecons, cartes) -> list[Proposition]:
    """The lessons that relax, waiting for an accord, proposed by their path (the module's docstring)."""
    lecons = list(lecons)
    refs = _cartes_par_ref(cartes)
    out = []
    for fiche in base.fiches.values():
        hyps = {h.id: h for h in fiche.hypotheses}
        for v in knowledge.evolutions(fiche, lecons):
            if v.id not in hyps or not v.en_attente_accord:
                continue
            waiting = list(v.en_attente_accord)
            banc = [le for le in waiting if le.genre == knowledge.BANC]
            if banc:
                out.append(Proposition(GRAINE, fiche.technique, v.id, v.enonce, fiche.grave,
                                       sources=tuple(_source(le) for le in waiting[:SOURCES_MAX]),
                                       texte=texte_pr(fiche, hyps[v.id], banc, waiting)))
            groups: dict[tuple[str, str], list] = {}
            for le in waiting:
                if le.genre == knowledge.VERDICT and le.ref.startswith(CARTE) and le.ref in refs:
                    vm, regle = _objet(refs[le.ref])
                    if vm and regle:
                        groups.setdefault((vm, regle), []).append(le)
            for (vm, regle), verdicts in groups.items():
                same = [le for le in waiting if le not in verdicts and le.ref in refs
                        and _objet(refs[le.ref]) == (vm, regle)]
                out.append(Proposition(COUCHE, fiche.technique, v.id, v.enonce, fiche.grave, vm=vm, regle=regle,
                                       sources=tuple(_source(le) for le in (verdicts + same)[:SOURCES_MAX])))
    return out


def texte_pr(fiche: knowledge.Fiche, hyp: knowledge.Hypothese, banc, waiting) -> str:
    """The text of the PR a general lesson becomes — prepared, never pushed: a human opens it, reviews it, has
    it measured at the harness (§3.4)."""
    lignes = [f"## {hyp.id} — une leçon du banc qui relâche, à relire en PR",
              "",
              f"La fiche `glorfindel/enquiry/fiches/{fiche.technique}.yaml`, hypothèse `{hyp.id}` "
              f"(sens {hyp.sens}, effet {hyp.effet}, état de la graine {hyp.etat}) : « {knowledge_plat(hyp.enonce)} ».",
              "",
              f"Le banc, sur {len(banc)} exercice(s) confirmé(s) (VP1), en donne une leçon qui relâche : "
              "elle n'entre dans la graine que par cette PR, relue, et mesurée au harnais (le genre `enquete`).",
              "",
              "Les sources (chacune son poids, tiré de sa source) :"]
    lignes += [f"- {s['genre']} ({s['poids']:g}) · {s['verdict']} · {knowledge_plat(s['ref'])}"
               + (f" · auteur {knowledge_plat(s['auteur'])}" if s["auteur"] else "")
               for s in (_source(le) for le in waiting[:SOURCES_MAX])]
    lignes += ["",
               "Ce que la PR change, à écrire par qui la relit : une source de genre `banc` sur l'hypothèse, sa "
               "date et sa référence ; jamais `sens` ni `effet` sans la mesure qui le justifie (§3.3, règle 3).",
               "Préparée par la watch, jamais poussée par elle."]
    if fiche.grave:
        lignes.append(f"{fiche.technique} est une technique grave : rien ne dispense la carte qui propose de contenir "
                      "(§7.3), quelle que soit la leçon.")
    return "\n".join(lignes)


def knowledge_plat(text) -> str:
    """A text on one line, bounded: a PR's line written from what the store says."""
    return " ".join(str(text or "").split())[:300]


def dict_de(p: Proposition) -> dict:
    return {"chemin": p.chemin, "technique": p.technique, "hypothese": p.hypothese, "enonce": p.enonce[:300],
            "grave": p.grave, "vm": p.vm, "regle": p.regle, "sources": list(p.sources), "texte": p.texte}


# ── The client's layer: the proposal's card, accepted, in force ───────────────────────────────────

def cle(vm: str, regle: str, hypothese: str) -> str:
    """The lesson's object: its VM (lowercase), its rule, its hypothesis — the card's signal id."""
    return "lecon-" + hashlib.sha256(f"{vm.rstrip('/').lower()}\n{regle}\n{hypothese}".encode()).hexdigest()[:16]


def _when(value) -> datetime | None:
    try:
        at = datetime.fromisoformat(str(value))
    except (TypeError, ValueError):
        return None
    return at if at.tzinfo is not None else None


def _deja(cartes, sid: str, now: datetime) -> bool:
    """A card of this lesson is pending, accepted and in force, or left less than `REPROPOSE_APRES` ago."""
    from glorfindel.escalations import LESSON_TYPE
    for c in cartes or ():
        if not isinstance(c, dict) or c.get("signal_id") != sid or c.get("escalation_type") != LESSON_TYPE:
            continue
        if c.get("status") == "pending" or en_vigueur(c, now) is not None:
            return True
        left = _when(c.get("resolved_at"))
        if left is None or now - left < REPROPOSE_APRES:
            return True
    return False


def proposer(base: knowledge.Base, lecons, cartes, now: datetime) -> list[str]:
    """The lessons proper to an environment, each a card of the client's layer to accept — once per
    object. A general lesson writes nothing: its PR's text is shown in the console. The ids written."""
    from glorfindel import escalations
    from glorfindel.vm_command import group_and_name
    written = []
    for p in propositions(base, lecons, cartes):
        if p.chemin != COUCHE:
            continue
        sid = cle(p.vm, p.regle, p.hypothese)
        if _deja(cartes, sid, now):
            continue
        if not etroite(lecon_de(p)):
            continue                                   # never a card no one could accept (a scale set, a pattern)
        grave = (" Technique grave : la carte qui propose de contenir reste (§7.3) — la leçon acceptée n'écrit que du "
                 "texte, pour l'humain (et pour le modèle avec ENQ6b)." if p.grave else "")
        reason = (f"Leçon qui relâche, propre à {group_and_name(p.vm)} et à la règle {p.regle} : {p.hypothese} — "
                  f"« {knowledge_plat(p.enonce)[:200]} ». Proposée par des verdicts humains sur ses cartes ; elle "
                  "n'applique rien seule. L'accepter la limite à cette VM, cette règle et cette hypothèse, jusqu'à "
                  f"une échéance (au plus {JOURS_MAX} jours)." + grave)
        lecon = lecon_de(p)
        written.append(escalations.record(
            signal_id=sid, resource_id=p.vm, action="", escalation_type=escalations.LESSON_TYPE, reason=reason,
            ttp=p.technique, rule_name=p.regle, lecon=lecon,
            suggested_steps=[f"Accepter pour {JOURS_DEFAUT} jours si le motif est propre à cette VM (une sauvegarde, "
                             "un job connu) ; sinon acquitter la carte : rien ne relâche.",
                             "Une leçon vraie pour tout client passe par une PR sur la graine, jamais par cette carte."]))
    return written


def lecon_de(p: Proposition) -> dict:
    """The lesson a card of the client's layer carries, from its proposal."""
    return {"hypothese": p.hypothese, "technique": p.technique, "enonce": p.enonce[:300], "vm": p.vm,
            "regle": p.regle, "motif": p.hypothese, "grave": p.grave, "sources": list(p.sources),
            "jours_proposes": JOURS_DEFAUT, "jours_max": JOURS_MAX}


RETIREE = ("leçon retirée : les verdicts qui la proposaient ont été retirés ou ne relâchent plus — rien ne "
           "relâche, la carte ne s'accepte plus")


def fermer(base: knowledge.Base, lecons, cartes) -> list[str]:
    """The cards of the client's layer still pending whose lesson no longer waits — its verdicts withdrawn
    (« unsure »), or turned — closed and said (`RETIREE`): never left to be accepted in silence. The ids closed."""
    from glorfindel import escalations
    vivantes = {cle(p.vm, p.regle, p.hypothese) for p in propositions(base, lecons, cartes) if p.chemin == COUCHE}
    closed = []
    for c in cartes or ():
        if (isinstance(c, dict) and c.get("escalation_type") == escalations.LESSON_TYPE
                and c.get("status") == "pending" and c.get("signal_id") not in vivantes):
            escalations.resolve(str(c.get("id")), RETIREE)
            closed.append(str(c.get("id")))
    return closed


def etroite(lecon: dict) -> bool:
    """The lesson's object is narrow: one VM (its full id, no pattern), one rule (its name), one motif — the
    hypothesis, of the seed's sheet of its technique."""
    if not isinstance(lecon, dict):
        return False
    vm, regle, hid = str(lecon.get("vm") or ""), str(lecon.get("regle") or ""), str(lecon.get("hypothese") or "")
    from glorfindel.enquiry.apprentissage import base
    fiche = base().fiches.get(str(lecon.get("technique") or ""))
    return (bool(_VM.match(vm)) and bool(_REGLE.match(regle)) and lecon.get("motif") == hid
            and fiche is not None and any(h.id == hid for h in fiche.hypotheses))


def en_vigueur(card: dict, now: datetime) -> dict | None:
    """The accepted lesson of `card`, if it is in force at `now`: accepted by a human, narrow, its deadline
    after `now` and at most `JOURS_MAX` days after its acceptance."""
    from glorfindel.escalations import LESSON_TYPE
    lecon = card.get("lecon") if isinstance(card, dict) and card.get("escalation_type") == LESSON_TYPE else None
    acceptee = lecon.get("acceptee") if isinstance(lecon, dict) else None
    if not isinstance(acceptee, dict) or not etroite(lecon):
        return None
    at, until = _when(acceptee.get("at")), _when(acceptee.get("echeance"))
    if at is None or until is None or not (at <= now < until) or until - at > timedelta(days=JOURS_MAX):
        return None
    return {"hypothese": lecon["hypothese"], "technique": lecon["technique"], "vm": lecon["vm"],
            "regle": lecon["regle"], "motif": lecon["motif"], "grave": bool(lecon.get("grave")),
            "echeance": until.isoformat(), "acceptee_a": at.isoformat(), "carte": str(card.get("id") or "")}


def actives(cartes, now: datetime | None = None) -> list[dict]:
    """The client's layer in force: each accepted lesson held again to its narrowness and its deadline."""
    now = now or datetime.now(timezone.utc)
    return [x for c in cartes or () if (x := en_vigueur(c, now)) is not None]
