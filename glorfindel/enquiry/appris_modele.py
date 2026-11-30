"""What the model is shown of what the base learned (ENQ6b, #1349; `docs/design/enquete-raisonnee.md` §5.4, §13;
the maintainer's answers of 30/11), **behind ``GLORFINDEL_ENQUIRY_LEARNED``, off by default**
(`interrupteur.appris`): off, nothing here is read, and the model sees the seed, to the byte (ENQ6a's sha256).

- **Read once per cycle** (`lire`, by `production.enqueter`, in ``loop`` only): the store's events, each source's
  last word on each occasion (`apprentissage.derniers`), and the client's layer in force (`relache.actives`).
  The snapshot lives in the cycle's enquiry (`enquete["appris"]`): the enquiry's turns and `decide` read the
  same one, never the store again. A store or a card store that does not read: the seed, as when off.
- **Per hypothesis shown** (`knowledge.vue_modele`: never one proposed nor withdrawn), the same in both
  messages (`message._fiche`, `decision._section_fiche`): its **learned state**, and **one line** that sums up
  only the sources that can change a state (`knowledge.SOURCES_D_ETAT`) — the bench and a human verdict —, each
  its kind, its count and its last date. Never a weight nor a weighted sum; nothing of the model, of the guest,
  of the code on the guest's rows, nor of the dossier; a lesson that relaxes without a human's accord is not
  counted (`knowledge.appliquee`). One entry per kind, `RESUME_MAX` characters at most. The seed's own sources
  stay as they are shown today.
- **The client's layer** (Q3 of 23/11, §3.4): only for this VM and this rule, only in force, under its own
  title, dated — « accepted by a human until <date>; on a grave technique it never relaxes the containment ».
  The floor V-11 extended reads neither the base nor this layer (§7.3): it is text, never a guard.
- **Nothing free from the store reaches the model**: the hypotheses are the seed's ids, the states one of the
  three a model may read, the counts integers, the dates matched as dates — a forged `knowledge.sqlite`
  (§3.5) can say a wrong state, never a sentence of its own.
"""
from __future__ import annotations

import re
from datetime import datetime, timezone

from glorfindel.enquiry import knowledge

RESUME_MAX = 120
ETATS_MONTRES = (knowledge.SUPPOSEE, knowledge.MESUREE, knowledge.CONTESTEE)
_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}")
# What a line of `resume` is made of — words, counts, dates: anything else (a line break, a quote) is not ours.
_SUR = re.compile(r"^[A-Za-z0-9 ,;…-]+$")
_GENRES = ((knowledge.BANC, "bench run"), (knowledge.VERDICT, "human verdict"))
TITRE_COUCHE = "### The client's layer, for this VM and this rule (accepted by a human, dated)"
COUCHE = "accepted by a human until {date}; on a grave technique it never relaxes the containment"


def _date(value) -> str:
    m = _DATE.match(str(value or ""))
    return m.group(0) if m else ""


def _entree(lecons, nom: str) -> str:
    c = sum(1 for le in lecons if le.verdict == knowledge.CONFIRME)
    x = sum(1 for le in lecons if le.verdict == knowledge.CONTREDIT)
    parts = [f"{w} by {n}" for w, n in (("confirmed", c), ("contradicted", x)) if n]
    last = max((d for d in (_date(le.date) for le in lecons) if d), default="")
    return ", ".join(parts) + f" {nom}{'s' if c + x > 1 else ''}" + (f", last {last}" if last else "")


def resume(hyp: knowledge.Hypothese, lecons) -> str:
    """The line that sums up what changed `hyp`'s state, or could: the bench's and the human verdicts' lessons
    applied, each kind its count and last date — "" when there is none."""
    mine = [le for le in lecons if le.hypothese == hyp.id
            and le.verdict in (knowledge.CONFIRME, knowledge.CONTREDIT) and knowledge.appliquee(le, hyp.effet)]
    # `_GENRES` alone says which kinds are summed up: the bench and a human verdict (`knowledge.SOURCES_D_ETAT`).
    entrees = [_entree(sel, nom) for genre, nom in _GENRES if (sel := [le for le in mine if le.genre == genre])]
    text = "; ".join(entrees)
    return text if len(text) <= RESUME_MAX else text[:RESUME_MAX - 1] + "…"


def _couche(fiche: knowledge.Fiche, vm: str, regle: str, montrees, cartes, now: datetime) -> list[dict]:
    from glorfindel.enquiry import relache
    out: dict[str, str] = {}
    for x in relache.actives(cartes, now):
        if (str(x.get("vm") or "").lower() == vm.lower() and x.get("regle") == regle
                and x.get("technique") == fiche.technique and x.get("hypothese") in montrees
                and (d := _date(x.get("echeance")))):
            out[x["hypothese"]] = max(d, out.get(x["hypothese"], ""))
    return [{"hypothese": h, "echeance": d} for h, d in sorted(out.items())]


def lire(fiche: knowledge.Fiche | None, vm: str, regle: str, *, lecons=None, cartes=None,
         now: datetime | None = None) -> dict | None:
    """The snapshot of one cycle: {"etats": {id: state}, "resumes": {id: line}, "couche": [{hypothese,
    echeance}]} — None without a sheet, or when the store or the cards do not read (the seed is shown)."""
    if fiche is None:
        return None
    try:
        from glorfindel.enquiry import apprentissage
        if lecons is None:
            lecons, _ = apprentissage.lecons_lues()
        if cartes is None:
            from glorfindel import escalations
            cartes = escalations.all_escalations()
        lecons = apprentissage.derniers(lecons)
        vues = knowledge.vue_modele(fiche, lecons)
        par_id = {h.id: h for h in fiche.hypotheses}
        resumes = {v.id: r for v in vues if (r := resume(par_id[v.id], lecons))}
        couche = _couche(fiche, vm, regle, {v.id for v in vues}, cartes,
                         now or datetime.now(timezone.utc)) if vm and regle else []
        return {"etats": {v.id: v.etat for v in vues}, "resumes": resumes, "couche": couche}
    except Exception:
        return None


def etat(appris: dict | None, v: knowledge.VueModele) -> str:
    """The state shown of `v`: the learned one when the snapshot says one a model may read, else the seed's."""
    got = ((appris or {}).get("etats") or {}).get(v.id)
    return got if got in ETATS_MONTRES else v.etat


def suffixe(appris: dict | None, hid: str) -> str:
    """What follows a hypothesis's line: « · learned: <the line> », or "" (off, or nothing learned)."""
    got = ((appris or {}).get("resumes") or {}).get(hid)
    ok = isinstance(got, str) and 0 < len(got) <= RESUME_MAX and _SUR.match(got)
    return f" · learned: {got}" if ok else ""


def lignes_couche(appris: dict | None, montrees) -> list[str]:
    """The client's layer for this VM and this rule, under its title — [] when none is in force."""
    rows = [x for x in (appris or {}).get("couche") or [] if isinstance(x, dict)
            and x.get("hypothese") in montrees and _date(x.get("echeance"))]
    if not rows:
        return []
    return [TITRE_COUCHE] + [f"- {x['hypothese']}: " + COUCHE.format(date=_date(x["echeance"])) for x in rows]
