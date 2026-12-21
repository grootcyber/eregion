"""FS1b (#563, docs/design/file-actions-signee.md §2.9): the operator's lifts of a containment — a
release, a reset — out of glorfindel/cli.py as callables, so the watch runs a request of the queue
with the CLI's own code (glorfindel/queue_watch.py), never a copy of it. The CLI keeps its prompt
and its words around them (``release``, ``reset``); what they do is here.

CMD1 (#797): and the containments a human makes by hand — ``glorfindel isolate``, ``glorfindel block``
(``direct_refusal``, ``address_refusal``, ``contain``): the console's approval of a held card, without
the card, the same calls and the same guards. CMD1b (#811): and the VM's enrollment zone said before the
prompt (``zone_of``), never a reason to refuse.
"""
from __future__ import annotations


def released(resource_id: str) -> None:
    """SEC-E (#846): the VM's isolation lifted whole by a human (``release``, ``reset``, the console's
    approval, a request of the queue) — what its incidents confirmed for B3a's floor is forgotten: the
    human judged the VM, the next detection is judged anew. Never raises: the release stands, said."""
    try:
        from glorfindel.incidents import IncidentRegistry
        IncidentRegistry().forget_facts(resource_id)
    except Exception as exc:
        import logging
        logging.getLogger(__name__).warning("B3a facts not forgotten after the release of %s: %s",
                                            resource_id, exc)


class ReleaseRefused(RuntimeError):
    """RET1 (the review r1, 2): a release refused before anything is cleared or written — why, for a human."""


def release_needed(connector, resource_id: str, said: list | None = None) -> bool:
    """False when no NIC still carries an isolation rule — then the stale state is cleared, so the
    console updates. A partially isolated VM (one NIC still cut off) needs its release: the former
    test (``not verify_isolation()``) cleared its state, the rule left orphaned. ISO23 (#1728): a VM
    proven gone (its own GET answers 404, `reassert_gone._is_gone`) needs it too — its check could not
    read its NICs and raised, so the gesture its card gives (`glorfindel release … --yes`, the queue's)
    failed before `release_isolation`, the one that knows a VM gone. A 403, a 429, a network error:
    not gone — it raises, as before, the state kept.

    ISO30 (R-C06, review r1): nothing to release, what the verification read besides — an older name of
    another NIC of the VM, on an NSG that no longer governs it, never judged (``older_left``) — is said
    once, by this gesture: in the log, and into ``said`` for the CLI's words or the queue's receipt.

    RET1 (the review r1, 2): not verified only because the config can't be read — the configured quarantine group
    unknown, a bare NIC's tag read in the VM's group alone — while no NIC shows a rule of ours: raises
    ``ReleaseRefused``, nothing cleared nor written. The gesture went on: a probation prepared (its ports rule placed
    on Azure), a `release_partial` that wrote an isolation state for a VM never isolated."""
    try:
        verification = connector.verify_release(resource_id)
    except Exception:
        from glorfindel.reassert_gone import _is_gone
        if _is_gone(connector, resource_id):      # its own GET, 404: proven gone, nothing else
            return True
        raise
    if verification.get("verified"):
        from glorfindel.actions import _clear_isolation_state
        _clear_isolation_state(resource_id)      # by id: two VMs may share a name
        lines = list(verification.get("older_left") or [])
        if lines:
            import logging
            for line in lines:
                logging.getLogger(__name__).warning("%s", line)
            if said is not None:
                said += lines
        return False
    from glorfindel.providers.azure.quarantine_origin import CONFIG_UNREAD
    unread = [str(u) for u in verification.get("unreadable") or []]
    if unread and all(CONFIG_UNREAD in u for u in unread) and not verification.get("still_isolated") \
            and not verification.get("original_unknown"):
        raise ReleaseRefused("configuration unreadable: fix it, then release again — no rule of this VM's isolation "
                             f"seen on its NICs, nothing cleared nor written ({unread[0]})")
    return True


def release_said(result: dict) -> tuple[dict, list[str]]:
    """ISO23b (the reviews of ISO22b): a release's words for a human — the rules a deleted VM's release took
    off (`taken_off`, each `rg/nsg/name`) and those it left (`left`: each with where, why and the command
    that takes it off), one line each, out of the raw result; (the result without them, the lines)."""
    rest = {k: v for k, v in result.items() if k not in ("taken_off", "left")}
    lines = [f"{w} taken off" for w in result.get("taken_off") or []]
    return rest, lines + [str(w) for w in result.get("left") or []]


def reset_targets(resource_id: str) -> tuple[list[dict], list[dict]]:
    """(the isolations, the blocks) the local state holds on this VM — what a reset lifts.
    Case-insensitive: Azure ARM ids are, Python's == is not (an orphan isolation state was left,
    « Nothing to reset » while `list` still showed ISOLATED). Its isolation state unreadable is
    not « nothing to reset »: the release says what it can't verify, the file kept (I3U, #440)."""
    from glorfindel.actions import _isolation_unreadable, active_blocks, active_isolations
    rid_lower = resource_id.lower()
    isolations = [i for i in active_isolations() if i.get("resource_id", "").lower() == rid_lower]
    blocks = [b for b in active_blocks() if b.get("resource_id", "").lower() == rid_lower]
    isolations = isolations or ([{"resource_id": resource_id}] if _isolation_unreadable(resource_id) else [])
    return isolations, blocks


def reset_apply(connector, resource_id: str, isolations: list[dict], blocks: list[dict],
                say=None, lift: dict | None = None, left: list | None = None,
                taken_off: list | None = None) -> list[str]:
    """Lift what ``reset_targets`` found: the isolation released, each block removed. What is
    still in place (each rule a removal could not take off) is returned — empty: nothing left to retry (clean,
    unless ``left`` holds the rules a deleted VM's release left, below).
    ``say``: each step's outcome, as the CLI prints it.

    ISO23c (the Orchestra's decision on the review r1, Q31 A): a deleted VM's release that stays `released`
    with rules it could not take off (`left`: Azure's refusal, the guard of turned rules, a NIC on a VM of the
    same name) is a reset done, as `glorfindel release` says it released — its state is cleared, a reset run
    again would say « Nothing to reset ». Those rules are said (``say``) and handed in ``left``, for the
    receipt, never counted as leftovers. A partial release (`release_partial`, a state unreadable) stays
    incomplete, its `left` counted, as before.

    ISO23d (the cross-review of ISO23c, B4): the rules a deleted VM's release took off by their mark (`taken_off`,
    each `rg/nsg/name`, a partial release's too) handed in ``taken_off`` beside ``left`` — the queue's receipt
    says them, as a release's does — and said (``say``)."""
    leftovers: list[str] = []
    if isolations:
        from glorfindel.human_lift import after, plan
        if lift is None:                     # LEV3: a reset lifts too — the restore read here, the one rule
            lift = plan(connector, resource_id)
        from glorfindel.human_lift import engage
        # Under the VM's lock: the isolation the plan read, the probation before the gesture (raises NotPrepared).
        r = engage(resource_id, lift, "reset", lambda: connector.release_isolation(resource_id),
                   again=lambda: plan(connector, resource_id), connector=connector)
        if say is not None:
            say(f"  [cyan]release_isolation[/cyan] → {r.get('status', '?')}")
        rules = [str(w) for w in r.get("left") or []]
        taken = [str(w) for w in r.get("taken_off") or []]
        if taken_off is not None:            # ISO23d (B4): what the reset took off, said on its receipt
            taken_off += taken
        from rich.markup import escape

        from glorfindel.masking import ids_masked
        for line in taken if say is not None else []:
            say(f"  [green]• {escape(ids_masked(line))} taken off[/green]")
        leftovers += r.get("failed", []) + (rules if r.get("status") != "released" else [])
        if r.get("status") == "released" and rules:      # ISO23c, Q31 A: said, never a leftover
            if left is not None:
                left += rules
            for line in rules if say is not None else []:
                say(f"  [yellow]• {escape(ids_masked(line))}[/yellow]")
        if r.get("status") == "released":
            released(resource_id)            # SEC-E: B3a's facts forgotten
            line = after(resource_id, lift, r, by="reset")
            if line and say is not None:
                say(f"  [cyan]{line}[/cyan]")
    for b in blocks:
        r = connector.unblock_ip(b["ip"], resource_id)
        if say is not None:
            say(f"  [cyan]unblock {b['ip']}[/cyan] → {r.get('status', '?')}")
        leftovers += r.get("failed", [])
    return leftovers


# ── CMD1 (#797): a containment by a human's hand — `glorfindel isolate`, `glorfindel block` ──────────
#
# The console's approval of a held card (eregion_console/api.py, ``action_approve``), without the card:
# the same calls and the same guards, here, where the CLI calls them and the console may import them
# (D1: glorfindel/ never imports the console). What the CLI keeps: its prompt and its words. What a
# card would have said is asked of the human, who names the VM and the address.

# The cards whose VM is an anchor the detection may not concern (AL1, C2) — the console's, the bot's
# and the TUI's own set (tests/unit/test_cli_contain.py keeps the four equal).
ANCHORED_TYPES = frozenset({"control_plane_change", "identity_change", "unattributed_signal"})


def _same(a: str, b: str) -> bool:
    return (a or "").rstrip("/").lower() == (b or "").rstrip("/").lower()


def _pending_on(resource_id: str, strict: bool = False) -> list[dict]:
    from glorfindel import escalations
    return [e for e in escalations.pending(strict) if _same(e.get("resource_id", ""), resource_id)]


def direct_refusal(resource_id: str) -> str:
    """Why a human's containment of this VM by the CLI is refused — "" when it is not. A VM's own id
    the watch knows (``approval.in_perimeter``: discovered, held, or the VM of a pending card), never
    another resource; and never a VM a pending card is only anchored on (AL1): the detection does not
    name it — read the card, acknowledge it, then act on the VM it is about. The cards' store refused (SEC-M r3):
    refused too — an anchored card cannot be ruled out."""
    from glorfindel import approval
    if not approval.is_vm_id(resource_id):
        return (f"{str(resource_id)[:80]}: unknown VM (not discovered, held or named on a card). "
                "Use `glorfindel list --ids` in this terminal for its full ID.")
    if not approval.in_perimeter(resource_id):
        return ("This VM is outside the watch perimeter (not discovered, isolated, blocked or named on a "
                "pending card). No changes made.")
    from glorfindel import escalations
    try:            # SEC-M r3: strict — a store refused never reads « no card anchored here »
        anchored = [e for e in _pending_on(resource_id, True) if e.get("escalation_type") in ANCHORED_TYPES]
    except escalations.StoreUnreadable as exc:
        return (f"The cards cannot be read ({str(exc)[:200]}): whether a card is only anchored on this VM is "
                "unknown (AL1). No changes made — repair the cards' store first: a pipe or a link in its place "
                "holds no card, remove it; a file past its ceiling, its gesture: "
                "docs/fichiers-cles.md, “Le magasin au plafond (64 Mio)”.")
    if anchored:
        ids = ", ".join(str(e.get("id", ""))[:8] for e in anchored)
        return (f"Card(s) {ids} are anchored to this VM, but the detection does not name it (AL1). "
                "Read and acknowledge the card(s) (`glorfindel ack <id>`), then act on the VM concerned.")
    return ""


def address_refusal(ip: str) -> tuple[str, str]:
    """(the address, "") when ``ip`` is one host address Glorfindel may block — the console's two
    guards in their order: ``single_host_ip`` (a range, a tag, ``*``, a reserved address), then the
    never-block list (``approval.address_refusal``, SEC2). Else ("", why)."""
    from glorfindel import approval
    from glorfindel.response.policy import single_host_ip
    try:
        ip = single_host_ip(ip)
    except ValueError as exc:
        return "", str(exc)
    return approval.address_refusal(ip)


def held_cards(resource_id: str, action: str) -> list[dict]:
    """The pending cards of this VM that hold this very action — said by the CLI, never resolved by
    it: the human acknowledges them (``glorfindel ack``) once the containment is verified."""
    return [e for e in _pending_on(resource_id)
            if e.get("action") == action and e.get("escalation_type") not in ANCHORED_TYPES]


def contain(connector, action: str, resource_id: str, *, ip: str = "", scope: str = "vm",
            port: int | None = None, record=None, drain_followed: bool | None = None) -> dict:
    """``isolate_vm`` or ``block_suspicious_ip``, then the check after — under the VM's lock for the
    whole gesture, as the watch runs a request of the queue (glorfindel/queue_watch.py). The check is
    the console's (``approval.verify_approved``): the agent's own verification, the gesture noted
    (``record``), a ``verification_failed`` card when it is not ``True``. ``drain_followed`` False:
    no watch lives where the CLI runs — a session cut still running is read again by nobody, not
    verified. A write that lands on some NICs only (``PartialActionError``: what landed is kept and
    recorded by the connector) is noted and left on a card too. A dry run calls nothing on Azure,
    writes nothing, verifies nothing. {"result", "verification"} (verification None in a dry run)."""
    if action not in ("isolate_vm", "block_suspicious_ip"):
        raise ValueError(f"not a containment: {action!r}")

    def _act() -> dict:
        if action == "isolate_vm":
            out = connector.isolate_vm(resource_id)
            from glorfindel.probation_decision import isolated
            isolated({"signal": {"resource_id": resource_id}}, out)     # LEV4 (§6.5): its probation suspended
            return out
        return connector.block_suspicious_ip(ip, resource_id, scope, False, port)

    if getattr(connector, "dry_run", False):
        return {"result": _act(), "verification": None}
    from glorfindel import approval
    from glorfindel.response.locks import _vm_lock, writer_wait_s
    from glorfindel.response.policy import PartialActionError
    with _vm_lock(resource_id.rstrip("/").rsplit("/", 1)[-1], timeout=writer_wait_s()):   # bounded (SEC-H)
        try:
            result = _act()
        except PartialActionError as exc:
            _by_hand(action, resource_id, ip)
            return _partial(action, resource_id, exc, record)
        _by_hand(action, resource_id, ip)
        verification = approval.verify_approved(connector, {"id": ""}, action, resource_id, result, ip,
                                                record=record, signal_id=f"cli-{action}",
                                                drain_followed=drain_followed)
    return {"result": result, "verification": verification}


def _by_hand(action: str, resource_id: str, ip: str) -> None:
    """BLK1c (#1623): a block placed by a human's gesture, written so on its entry at the placement
    (`placed_by: manual`, kept when the watch blocks the address again): never lifted by Glorfindel alone —
    neither by its expiry nor by its NSG's cap (glorfindel/internet_blocks.py). Under the VM's lock, as the
    placement. An entry that can't be written is left as it is: the block then expires as the watch's."""
    if action != "block_suspicious_ip":
        return
    from glorfindel.internet_blocks import BY_HAND
    from glorfindel.response.policy import _as_address
    from glorfindel.response.state import _load_block_entries, _update_block_entry
    addr = _as_address(str(ip or ""))
    try:
        for e in _load_block_entries(resource_id):        # the entry's own text (an IPv4 written as IPv6)
            if addr is not None and _as_address(str(e.get("ip") or "")) == addr:
                _update_block_entry(resource_id, e["ip"], placed_by=BY_HAND)
    except OSError:
        pass


def _partial(action: str, resource_id: str, exc, record) -> dict:
    """A containment that landed on some NICs only: what landed stays (the connector recorded it, for
    `release`, `unblock`, `reset`); noted, and a ``verification_failed`` card that says which NIC
    failed — never a trace said once and lost."""
    from glorfindel import escalations
    covered = list(getattr(exc, "covered", None) or [])
    failed = str(getattr(exc, "failed_nic", "") or "?")
    why = (f"Partial action: covered {', '.join(covered) or 'no NICs'}, failed on {failed} — "
           f"{str(exc)[:300]}")
    result = {"status": f"{action}_partial", "partial": True, "covered": covered, "failed_nic": failed}
    verification = {"verified": False, "error": why}
    if record is not None:
        try:
            record(action, resource_id, {**result, **verification, "approved_escalation": ""})
        except Exception:
            pass
    escalations.record(signal_id=f"cli-{action}", resource_id=resource_id, action=action,
                       escalation_type="verification_failed",
                       reason=f"Manual action `{action}`: {why}", ttp="", severity="")
    return {"result": result, "verification": verification}


# ── CMD1b (#811): the VM's enrollment zone, said before the prompt — never a refusal ──────────────────
#
# Jonathan's decision of 14/11: the CLI says the zone, and never refuses for it. O0's production rule
# bounds what Eregion injects, not what it contains; isolating a VM of production is disruptive but
# reversible (`release`, `unblock`). Read as the console reads it (eregion_console/board.py,
# ``blue_cards``): the VM's tags and its group's through TagEnrollment, judged by ``enrollment``.

def tags_read(resource_id: str) -> tuple[dict, dict]:
    """(the resource group's tags, the VM's), read now through Azure Resource Manager with this host's
    identity — TagEnrollment's own read (eregion_core/inscription.py): two GETs, never a write, no SDK
    of a provider here (MC0). An error raises: ``zone_of`` says it."""
    from eregion_core.inscription import TagEnrollment
    return TagEnrollment().tags(resource_id)


# The reader ``zone_of`` calls — replaced in the tests by one that reads nothing (tests/unit/conftest.py)
# or by a fake reader of tags (tests/unit/test_cli_contain.py): never an Azure call in a test.
TAGS_READER = tags_read


# How long the CLI waits for the zone before its prompt: the credential's own search (DefaultAzureCredential,
# on a workstation without credentials) has no bound of its own; the two GETs, 15 s each (review of CMD1b).
READ_TIMEOUT_S = 20.0


def zone_of(resource_id: str) -> tuple[str, str]:
    """(what the VM's zone is, why) — never raises, never refuses, never waits more than READ_TIMEOUT_S.
    The kind: ``bench``, ``twin`` or ``production`` (enrolled there; why "" — or « ancien tag » when only
    the old chaos tag enrolls it, as the console reads it); ``unknown`` (enrolled, with a zone none of
    those three: why is the zone as written); ``not_enrolled`` (why: ``enrollment``'s reason);
    ``unreadable`` (the tags not read — no credential, a 403, an error, no answer in time: why says it).
    Neither of the last three is ever taken for ``bench``: nothing says the VM is the bench's — it may
    carry a real load. The read runs in a thread of its own, a daemon: past the bound it is left to end
    alone — two GETs, nothing written."""
    import os
    import threading

    from eregion_core.inscription import BENCH_ENV, DEFAULT_BENCH, ZONES, enrollment
    box: dict = {}

    def read() -> None:
        try:
            box["tags"] = TAGS_READER(resource_id)
        except Exception as exc:
            box["error"] = exc
    reader = threading.Thread(target=read, name="zone-read", daemon=True)
    reader.start()
    reader.join(READ_TIMEOUT_S)
    if "tags" not in box and "error" not in box:
        return "unreadable", f"no response in {READ_TIMEOUT_S:g} s"
    try:
        if "error" in box:
            raise box["error"]
        rg_tags, tags = box["tags"]
        verdict = enrollment(rg_tags, tags, bench=os.environ.get(BENCH_ENV, DEFAULT_BENCH))
    except Exception as exc:
        return "unreadable", str(exc) or type(exc).__name__
    if not verdict.allowed:
        return "not_enrolled", verdict.reason
    if verdict.zone not in ZONES:
        return "unknown", verdict.zone
    return verdict.zone, "legacy tag" if verdict.legacy else ""
