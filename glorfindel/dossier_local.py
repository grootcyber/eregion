"""The dossier's local facts of step 0 (DOS3, #1043; `docs/design/dossier-isolation.md` §3.5 to §3.7): what
the cycle already holds, read at its end from its state and from local files, with no call — F3c (the
VM's past cards for the rule), F4c (what the model saw of a successful login), F5b (the drain), F5c (the
verification), F6a to F6h (the decision as it was taken; `glorfindel/cycle_line.py`).

Each fact in the form of `glorfindel/dossier.py` (`fact`): an unreadable source is `illisible` with its
reason, never `vide`; a source that cannot say anything here (the Process counter under Linux) is
`sans_objet`. One fact that breaks is unreadable, never the dossier lost (`local_facts`). Nothing here
reaches the signal, the memory or the model; no gate reads it.
"""
from __future__ import annotations

from glorfindel import decision_refusal
from glorfindel.enquiry import catalog
from glorfindel.dossier import (
    EN_ATTENTE, ILLISIBLE, ISOLATION, LISTED, LU, RECURRENCE_DAYS, SANS_OBJET, VIDE, WINDOWS_ONLY,
    _cut, _dict, _epoch, _first_line, _isolation_state, _iso, _kept, _same_id, fact, signal_time,
)

# ── F3c, F4c, F5b, F5c ─────────────────────────────────────────────────────────

def _past_cards(state: dict, t: str, now: str) -> dict:
    """F3c: the cards of this VM and this rule over RECURRENCE_DAYS before T, and their verdicts."""
    from glorfindel import escalations
    signal = state["signal"]
    rid, rule = str(signal.get("resource_id") or ""), str(_dict(signal.get("context")).get("rule_name") or "")
    ttp = str(signal.get("ttp") or "")
    by = f"the rule {rule}" if rule else f"the technique {ttp}"
    common = dict(source="~/.glorfindel/escalations.jsonl", lu_a=now,
                  lecture=f"the cards of the VM and of {by}, from T − {RECURRENCE_DAYS} d to T")
    until = _epoch(t)
    if until is None:
        return fact("F3c", "past_cards", etat=ILLISIBLE, dit="past cards not read",
                    pourquoi="the signal's time cannot be read: the window cannot be anchored", **common)
    try:
        lines = escalations._read_lines() if escalations._STORE.exists() else []
    except OSError as exc:
        return fact("F3c", "past_cards", etat=ILLISIBLE, dit="past cards not read",
                    pourquoi=f"the cards' store cannot be read: {_first_line(exc)}", **common)
    since = until - RECURRENCE_DAYS * 86400
    unreadable, undated, found = 0, 0, []
    for line in lines:
        e = escalations._card_of(line)
        if e is None:
            unreadable += bool(line.strip())
            continue
        if not _same_id(e.get("resource_id"), rid) or e.get("signal_id") == signal.get("signal_id"):
            continue
        if (escalations.rule_of(e) != rule) if rule else (str(e.get("ttp") or "") != ttp):
            continue
        at = escalations._zoned(e)
        if at is None:
            undated += 1
        elif since <= at.timestamp() < until:
            found.append((at.timestamp(), e))
    found.sort(key=lambda p: p[0], reverse=True)
    verdicts: dict[str, int] = {}
    for _, e in found:
        verdict = str(e.get("verdict") or "no verdict")
        verdicts[verdict] = verdicts.get(verdict, 0) + 1
    valeurs = {"jours": RECURRENCE_DAYS, "depuis": _iso(since), "jusqu_a": t, "cartes": len(found),
               "par_verdict": verdicts, "en_attente": sum(e.get("status") == "pending" for _, e in found),
               "non_datees": undated, "lignes_illisibles": unreadable,
               "dernieres": [{"id": str(e.get("id") or "")[:8], "first_seen": str(e.get("first_seen") or ""),
                              "type": str(e.get("escalation_type") or ""), "statut": str(e.get("status") or ""),
                              "verdict": str(e.get("verdict") or "")} for _, e in found[:LISTED]]}
    said = f"{len(found)} card(s) of this VM for {by} over {RECURRENCE_DAYS} d"
    if not found and (unreadable or undated):     # a card may be among them: never « none »
        return fact("F3c", "past_cards", etat=ILLISIBLE, dit=said, valeurs=valeurs, pourquoi=(
            f"{unreadable} line(s) of the store unreadable, {undated} card(s) with no time placed: "
            "a card of this VM may be among them"), **common)
    if unreadable or undated:
        said += f" (at least: {unreadable} line(s) unreadable, {undated} with no time)"
    return fact("F3c", "past_cards", etat=LU if found else VIDE, dit=said, valeurs=valeurs, **common)


def _context(state: dict) -> tuple[dict, list]:
    raw = _dict(state["signal"].get("raw_signal"))
    return _dict(raw.get("investigative_context")), [str(g) for g in state.get("telemetry_gaps") or []]


def _model_saw_auth(state: dict, now: str) -> dict:
    """F4c: the lines `successful_auth_from_ip` gave the model, when investigate ran it (a brute force)."""
    ctx, gaps = _context(state)
    common = dict(source="the cycle (raw_signal.investigative_context)", lu_a=now,
                  lecture="successful_auth_from_ip: Syslog, sshd, “Accepted” from the address, 5 min")
    name = "successful_auth_from_ip"
    if name in gaps:
        return fact("F4c", "model_saw_auth", etat=ILLISIBLE, dit="what the model saw of the logins: unknown",
                    pourquoi="the query failed, or was not run (a value refused)", **common)
    if name not in ctx:
        # investigate runs nothing without a workspace (agent.py), and this query on a brute force only.
        why = ("not a brute force (neither FailedAttempts nor SourceIP in the row)" if ctx
               else "the enquiry ran no query on this signal (no workspace, or nothing to ask it)")
        return fact("F4c", "model_saw_auth", etat=SANS_OBJET, dit=f"query not run by the enquiry: {why}",
                    **common)
    rows = [r for r in ctx[name] if isinstance(r, dict)] if isinstance(ctx[name], list) else None
    if rows is None:
        return fact("F4c", "model_saw_auth", etat=ILLISIBLE, dit="what the model saw of the logins: unknown",
                    pourquoi="the result is not shaped as a list of rows", **common)
    lines = [{"TimeGenerated": _cut(r.get("TimeGenerated"), 40), "SyslogMessage": _cut(r.get("SyslogMessage"))}
             for r in rows[:LISTED]]
    said = (f"{len(rows)} “Accepted” line(s) from the address seen by the model (Syslog: written by the guest, "
            "forgeable)") if rows else "no “Accepted” line from the address in the query's window"
    return fact("F4c", "model_saw_auth", etat=LU if rows else VIDE, dit=said,
                valeurs={"lignes": len(rows), "extraits": lines}, **common)


def _drain(state: dict, kind: str, now: str) -> dict:
    """F5b: the drain — asked when, ended or not, in how long; `pending` followed by DRN1."""
    from glorfindel.response.policy import DRAIN_CUT, drain_case, drain_said
    common = dict(source="the isolation state (drains_at, drain, drain_ended_at); the cycle's outcome", lu_a=now,
                  lecture="the VM's ~/.glorfindel/isolation/; outcome.drain")
    if kind != ISOLATION:
        return fact("F5b", "drain", etat=SANS_OBJET, dit="no isolation executed by this cycle", **common)
    iso, why = _isolation_state(str(state["signal"].get("resource_id") or ""))
    if why:
        return fact("F5b", "drain", etat=ILLISIBLE, dit="drain unknown", pourquoi=why, **common)
    iso = iso or {}
    drain = _dict(iso.get("drain")) or _dict(_dict(state.get("outcome")).get("drain"))
    if not drain:
        return fact("F5b", "drain", etat=ILLISIBLE, dit="drain unknown",
                    pourquoi="neither the isolation state nor the cycle's outcome says the drain", **common)
    asked = [str(a) for a in iso.get("drains_at") or [] if a][-1:]
    valeurs = {"statut": str(drain.get("status") or ""), "demandee_a": asked[0] if asked else "",
               "terminee_a": str(iso.get("drain_ended_at") or ""), "cas": drain_case(drain)}
    a, b = _epoch(valeurs["demandee_a"]), _epoch(valeurs["terminee_a"])
    if a is not None and b is not None:
        valeurs["duree_s"] = round(b - a)
    case = valeurs["cas"]
    if case == "pending":
        return fact("F5b", "drain", etat=EN_ATTENTE, valeurs=valeurs, **common,
                    dit="the sessions' drain pending on Azure, followed by the watch (DRN1)")
    if case == "never":                # DOS4: never confirmed — perhaps cut, perhaps not: unknown
        return fact("F5b", "drain", etat=ILLISIBLE, valeurs=valeurs, **common, dit="drain never confirmed",
                    pourquoi=drain_said(drain))
    status = valeurs["statut"]
    if not case and status != "drained":   # ISO10a c1: only a drain that ran `ss` says the cut, never more
        if status == "dry_run":
            return fact("F5b", "drain", etat=SANS_OBJET, valeurs=valeurs, **common, dit="no session cut: dry_run")
        if status == "unavailable":        # AWS (MC1): no drain on this provider, the sessions kept
            reason = str(drain.get("reason") or "").strip()
            return fact("F5b", "drain", etat=LU, valeurs=valeurs, **common,
                        dit="no session cut: unavailable" + (f" ({reason})" if reason else ""))
        return fact("F5b", "drain", etat=ILLISIBLE, valeurs=valeurs, **common, dit="drain unknown",
                    pourquoi=f"no session cut said: {status or 'no status'}")
    said = drain_said(drain) if case else f"drain done: {DRAIN_CUT}"
    if "duree_s" in valeurs:
        said += f", in {valeurs['duree_s']} s"
    return fact("F5b", "drain", etat=LU, dit=said, valeurs=valeurs, **common)


def _verification(state: dict, kind: str, now: str) -> dict:
    """F5c: the verdict of verify_action, its reason, when."""
    common = dict(source="the cycle's outcome (verify_action)", lecture="outcome: verified, method, verified_at, error",
                  lu_a=now)
    if kind != ISOLATION:
        return fact("F5c", "verification", etat=SANS_OBJET, dit="no isolation executed by this cycle", **common)
    out = _dict(state.get("outcome"))
    valeurs = {k: _cut(out.get(k)) for k in ("verified", "method", "verified_at", "error", "drain_case")
               if out.get(k) not in (None, "")}
    if out.get("verified") is True:
        return fact("F5c", "verification", etat=LU, valeurs=valeurs, **common,
                    dit=f"isolation verified on Azure ({out.get('method') or '?'})")
    if out.get("verified") is False:
        return fact("F5c", "verification", etat=LU, valeurs=valeurs, **common,
                    dit=f"verification failed: {_cut(out.get('error') or 'no reason said')}")
    return fact("F5c", "verification", etat=ILLISIBLE, dit="verification without a conclusion", valeurs=valeurs,
                pourquoi=str(out.get("error") or "Azure was not read again"), **common)


def _decision_facts(state: dict, source: str, exercise_run: str, now: str) -> list[dict]:
    """F6a to F6h: the decision as it was taken (§3.7)."""
    from glorfindel import cycle_line
    c = dict(source="the cycle's state", lu_a=now)
    signal = state["signal"]
    raw = _dict(signal.get("raw_signal"))
    row = _dict(raw.get("first_result_row") or raw.get("detected_data"))
    fp = _dict(cycle_line.rule_fingerprint(signal))
    shown = {str(k)[:60]: _cut(v) for k, v in list(row.items())[:8] if v not in (None, "", [], {})}
    rule = f"rule {fp.get('name') or '?'} ({fp.get('query_sha256') or 'fingerprint not read'})"
    unread_fp = str(fp.get("unreadable") or "rule not found, or no rule named")
    missing = ([] if row else ["the detection carries no row"]) + (
        [] if fp.get("query_sha256") else [f"the rule's fingerprint is not read ({unread_fp})"])
    out = [fact("F6a", "rule_margin", etat=ILLISIBLE if missing else LU, valeurs={"empreinte": fp, "ligne": shown},
                pourquoi="; ".join(missing), lecture="raw_signal.first_result_row; the rule", **c,
                dit=f"{rule}: {', '.join(f'{k}={v}' for k, v in shown.items()) or 'no row'}; the threshold and "
                    "the step live in the rule's query: not read, the margin not computed")]
    try:
        settings = cycle_line.settings()
    except Exception:
        settings = {"confidence_threshold": None, "decision_draws_required": None}
    threshold = settings.get("confidence_threshold")
    held = str(state.get("held_by") or ("mode" if state.get("mode_hold") else ""))
    gates = {"mode": str(state.get("autonomy_mode") or ""), "confiance": state.get("confidence"),
             "seuil": threshold, "retenue_par": held, "mode_hold": bool(state.get("mode_hold")),
             "escalade": bool(state.get("escalate")), "raison": _cut(state.get("escalation_reason"), 300),
             "plafond": {k: _kept(v) for k, v in _dict(state.get("ceiling")).items()},
             "plancher": _cut(state.get("floor")), "non_contenue": _cut(state.get("uncontained"))}
    conf = state.get("confidence")
    said = (f"mode {gates['mode'] or '?'}, confidence "
            f"{f'{conf:.0%}' if isinstance(conf, (int, float)) else '?'} (threshold "
            f"{f'{threshold:.0%}' if isinstance(threshold, (int, float)) else 'unreadable'}), "
            + (f"held by {held}" if held else "escalated" if gates["escalade"] else "went alone")
            + "; the gates passed are not noted, only the one that held")
    readable = isinstance(threshold, (int, float))       # null: malformed, every autonomous action held
    out.append(fact("F6b", "gates", etat=LU if readable else ILLISIBLE, dit=said, valeurs=gates, **c,
                    pourquoi="the confidence threshold cannot be read (GLORFINDEL_CONFIDENCE_THRESHOLD)",
                    lecture="autonomy_mode, held_by, escalate"))
    draws = [d for d in state.get("decision_draws") or [] if isinstance(d, dict)]
    required = settings.get("decision_draws_required")
    out.append(fact("F6c", "draws", etat=LU if draws else VIDE, lecture="decision_draws", **c,
                    valeurs={"requis": required, "tirages": [{k: _kept(v) for k, v in d.items()} for d in draws[:LISTED]]},
                    dit=(f"{len(draws)} draw(s) (required: {required})" if draws
                         else f"no confirming draw asked (required: {required})")))
    model = str(state.get("decision_model") or "")
    if model:
        refused = decision_refusal.card_field(state) or {}       # RFS1: refused, and which model decided
        out.append(fact("F6d", "model", etat=LU, dit=f"model {model}" + (f" ({refused['said']})" if refused else ""),
                        valeurs={"modele": model, **({"refus": refused} if refused else {})},
                        lecture="decision_model", **c))
        sampling = {"premier": cycle_line.sampling(state),
                    "confirmation": dict(cycle_line.CONFIRMING_SAMPLING) if draws else None}
        out.append(fact("F6e", "temperature", etat=LU, valeurs=sampling, lecture="decision_temperature", **c,
                        dit=("first draw: the provider's default (the model refuses a fixed temperature)"
                             if sampling["premier"]["refused"] else "first draw: temperature 0, fixed")
                            + ("; confirming draws: the provider's default" if draws else "")))
    else:
        for code, id_ in (("F6d", "model"), ("F6e", "temperature")):
            out.append(fact(code, id_, etat=SANS_OBJET, dit="the model was not called: a decision of the code",
                            lecture="decision_model", **c))
    version = cycle_line.glorfindel_version()
    out.append(fact("F6f", "version", etat=ILLISIBLE if version.get("unreadable") else LU, valeurs=version,
                    pourquoi=str(version.get("unreadable") or ""), lecture="eregion_core.version", **c,
                    dit=f"Glorfindel {version.get('ref') or version.get('revision') or '?'} "
                        f"(package {version.get('package') or '?'})"))
    out.append(_model_inputs(state, now))
    labelled = source in ("real", "exercise")
    out.append(fact("F6h", "source", etat=LU if labelled else ILLISIBLE, lecture="_cycle_source (B2)", **c,
                    valeurs={"source": source, "exercise_run": exercise_run},
                    pourquoi="the exercise or real labelling cannot be read",
                    dit="exercise" + (f" ({exercise_run})" if exercise_run else "") if source == "exercise"
                    else "real traffic" if source == "real" else "unknown source"))
    return out


def _vm_os(state: dict) -> str:
    """The VM's system, as the cycle tells it with no call: the drain ran `ss` (linux) or said Windows."""
    drain = _dict(_dict(state.get("outcome")).get("drain"))
    if drain.get("status") == "unsupported":
        return "windows"
    if drain.get("status") in ("drained", "partial", "pending"):     # RunShellScript, asked after the OS read
        return "linux"
    row = _dict(_dict(state["signal"].get("raw_signal")).get("first_result_row"))
    return "linux" if "SyslogMessage" in row else ""


def _model_inputs(state: dict, now: str) -> dict:
    """F6g: each query of investigate, its rows, and what it could not say; the failed ones."""
    ctx, gaps = _context(state)
    system = _vm_os(state)
    items = []
    for name in list(ctx) + [g for g in gaps if g not in ctx]:
        rows = ctx.get(name)
        n = len(rows) if isinstance(rows, list) else 0
        if name in gaps or not isinstance(rows, list):
            item = {"etat": ILLISIBLE, "pourquoi": "failed, or not run (a value refused)"}
        elif name in WINDOWS_ONLY and not n:
            # DOS4: the catalogue's own rule (`catalog.says`) — an unknown system is sans objet for a read
            # that depends on it, as the enquiry says it; step 1 reads the system in the VM's model.
            why = catalog.says(catalog.READS[name], system)
            item = {"etat": SANS_OBJET, "pourquoi": why} if why else {"etat": VIDE}
        else:
            item = {"etat": LU if n else VIDE}
        items.append({"requete": str(name)[:60], "lignes": n, **item})
    unread = [f"{i['requete']}: {i['pourquoi']}" for i in items if i["etat"] == ILLISIBLE]
    common = dict(source="the cycle (investigative_context, telemetry_gaps)", lu_a=now,
                  lecture="the queries of investigate", valeurs={"systeme": system or "inconnu", "requetes": items})
    said = "; ".join(f"{i['requete']}: {i['lignes']} row(s), {i['etat']}" for i in items)
    if unread:
        return fact("F6g", "model_inputs", etat=ILLISIBLE, dit=said, pourquoi="; ".join(unread), **common)
    return fact("F6g", "model_inputs", etat=LU if items else VIDE, **common,
                dit=said or "no query of the enquiry on this signal")


def local_facts(state: dict, kind: str, source: str, exercise_run: str, now: str) -> list[dict]:
    """The facts of step 0, each on its own: one that breaks is unreadable, never the dossier lost."""
    t, _ = signal_time(state["signal"])
    parts = [("F3c", "past_cards", lambda: [_past_cards(state, t, now)]),
             ("F4c", "model_saw_auth", lambda: [_model_saw_auth(state, now)]),
             ("F5b", "drain", lambda: [_drain(state, kind, now)]),
             ("F5c", "verification", lambda: [_verification(state, kind, now)]),
             ("F6", "decision", lambda: _decision_facts(state, source, exercise_run, now))]
    out = []
    for code, id_, read in parts:
        try:
            out.extend(read())
        except Exception as exc:
            out.append(fact(code, id_, etat=ILLISIBLE, dit="fact not composed", source="the cycle", lecture="",
                            pourquoi=_first_line(exc), lu_a=now))
    return out
