"""FS1g (#1127, docs/design/file-actions-signee.md, Q2): the restore executor — the restore's own queue
(eregion_core/restore_queue.py), its verification, the guards it replays, its refusal to start, and
the console's and the bot's deposits.

The keys come from fixed seeds: never a real key. A throwaway HOME, runs/ in tmp, no Azure (a
connector that records what it is asked, and refuses anything but the restore), no network (IMDS is a
fake connect), no model. The oracles are the receipts the executor signs and the calls the connector
saw — never the code's markers (A0). Mutants M7226–M7245 (scripts/mutants/FS1g.py) are measured here.
"""
from __future__ import annotations

import asyncio
import json
import os
import re
from datetime import datetime, timedelta, timezone

import pytest

import eregion_core.action_queue as aq
import eregion_core.restore_queue as rq
import eregion_core.watch_key as watch_key
from glorfindel import approval, escalations, jobs, queue_watch, restore_executor
from glorfindel.providers.azure.authority import AUTHORITY, FORCE_ENV, REGIONAL_ENV

EXECUTOR = watch_key.Signer(bytes(range(160, 192)))
CONSOLE = watch_key.Signer(bytes(range(40, 72)))
BOT = watch_key.Signer(bytes(range(80, 112)))
STRANGER = watch_key.Signer(bytes(range(120, 152)))
PINS = {"console": CONSOLE.public, "bot": BOT.public}
SIGNERS = {"console": CONSOLE, "bot": BOT}
SUB = "00000000-0000-0000-0000-0000000000cc"
VM = f"/subscriptions/{SUB}/resourceGroups/rg-example-a/providers/Microsoft.Compute/virtualMachines/vm-example-01"
# TOT1d: within the executor's bounds — before the card, recorded now, and inside its window.
BEFORE = (datetime.now(timezone.utc) - timedelta(hours=1)).replace(microsecond=0).isoformat()
DISCORD = {"via": "discord", "user": "111", "name": "an operator"}
ALLOWED = {"DISCORD_ALLOWED_USERS": "111"}


class Connector:
    """What the executor may call on Azure — the restore, recorded; anything else raises (the
    executor isolates nothing, blocks nothing, writes no configuration)."""

    def __init__(self, fail: Exception | None = None):
        self.calls: list[tuple] = []
        self.fail = fail

    def restore_from_backup(self, resource_id, **kw):
        self.calls.append((resource_id, kw))
        if self.fail:
            raise self.fail
        return {"job_name": "job-0001", "rg": "rg-example-a", "recovery_point": "rp-1",
                "recovery_point_time": "2026-10-29T07:00:00+00:00", "recovery_point_vault_tier": True}

    def __getattr__(self, name):
        raise AssertionError(f"the restore executor called {name} on Azure")


@pytest.fixture
def world(tmp_path, monkeypatch):
    for var in ("DISCORD_ALLOWED_USERS", "DISCORD_ALLOWED_ROLES", "GLORFINDEL_WEBHOOK_URL", "DISCORD_BOT_TOKEN"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("GLORFINDEL_BACKUP_VAULT", "rsv-example")
    monkeypatch.chdir(tmp_path)
    conn = Connector()
    said: list[str] = []
    ex = restore_executor.RestoreExecutor(EXECUTOR, conn, root=tmp_path / "runs", pins=PINS, say=said.append,
                                          inline=True, environ=ALLOWED, seen=aq.MemorySeen())
    return {"ex": ex, "conn": conn, "root": tmp_path / "runs", "said": said, "tmp": tmp_path}


@pytest.fixture
def second_factor(monkeypatch):
    """TOT1 stood in for: the operator's code taken as given — to reach the restore behind it."""
    monkeypatch.setattr(restore_executor, "second_factor_refusal", lambda *a, **k: None)


def _card(**kw) -> dict:
    fields = {"signal_id": "rule-ransomware-0123abcd", "resource_id": VM, "action": "restore_from_backup",
              "escalation_type": "destructive_action", "reason": "restore needs a human", "ttp": "T1486", **kw}
    cid = escalations.record(**fields)
    return next(e for e in escalations.all_escalations() if e["id"] == cid)


def _ask(w, card, *, service="console", signer=None, resource_id=None, before=BEFORE, by=None, now=None,
         lifetime_s=rq.MAX_LIFETIME_S, nonce=None, vm="", code="") -> dict:
    doc = rq.new_request(signer or SIGNERS[service], service=service, vm=vm, code=code,
                         resource_id=resource_id if resource_id is not None else card["resource_id"],
                         card=card["id"], before=before, now=now, lifetime_s=lifetime_s, nonce=nonce,
                         by=by if by is not None else (DISCORD if service == "bot" else
                                                       {"via": "console-token", "session": "0a1b2c3d"}))
    _write(w, service, doc)
    return doc


def _write(w, service, doc) -> None:
    d = rq.request_dir(service, w["root"])
    d.mkdir(parents=True, exist_ok=True)
    (d / f"{doc['id']}.json").write_text(json.dumps(doc))


def _receipt(w, doc, service=None) -> dict:
    got, why = rq.receipt_said(service or doc["service"], doc["id"], root=w["root"], public=EXECUTOR.public)
    assert got is not None, why or "no receipt"
    return got


def _code(w, doc) -> str:
    r = _receipt(w, doc)
    assert r["state"] == "refused", r
    return r["code"]


# ── From end to end ──────────────────────────────────────────────────────────────────

def test_a_restore_signed_deposited_picked_up_and_started_once(world, second_factor):
    """M7226: the request verified, its card's guards replayed, the restore started under the claim,
    the receipt says it — the connector asked the restore once, of the card's VM, before the moment."""
    card = _card()
    doc = _ask(world, card)
    world["ex"].poll()
    r = _receipt(world, doc)
    assert r["state"] == "done" and r["result"]["status"] == "started", r
    assert r["result"]["restore_job_name"] == "job-0001"
    assert [c[0] for c in world["conn"].calls] == [VM]
    assert world["conn"].calls[0][1]["before_attack_time"] == BEFORE
    assert world["conn"].calls[0][1]["vault"] == "rsv-example"
    assert jobs.get_job(VM)["status"] == "InProgress"        # followed as any other restore
    assert jobs.restore_in_progress(VM)                       # one at a time, from now on
    world["ex"].poll()                                        # never judged twice
    assert len(world["conn"].calls) == 1


def test_without_a_secret_every_restore_from_a_button_is_refused_and_said(world):
    """M7227: no secret drawn (TOT1, #685) — refused whatever the request carries, the reason and the way to
    draw it said, Azure never asked; the status says it absent."""
    doc = _ask(world, _card(), vm="vm-example-01", code="123456")
    world["ex"].poll()
    assert _code(world, doc) == "second_factor"
    reason = _receipt(world, doc)["reason"]
    assert "TOT1" in reason and "make imladris-restore-code" in reason and "otp.json absent" in reason
    assert world["conn"].calls == []
    status = json.loads((rq.receipts_dir(world["root"]) / rq.STATUS_NAME).read_text())
    assert status["second_factor"].startswith("absent") and not rq.executor_refusal(status, "status",
                                                                                     EXECUTOR.public)


KEY = bytes(range(1, 21))                         # the one-time code's secret, fixed: never a real one


def _draw(key=KEY):
    """A secret placed where the executor reads it (TOT1) — as `make restore-code` would, 0600."""
    from glorfindel import restore_code
    d = rq.executor_dir()
    d.mkdir(mode=0o700, parents=True, exist_ok=True)
    path = d / restore_code.SECRET_NAME
    path.write_text(json.dumps({"v": 1, "id": "0123456789abcdef", "secret": restore_code.b32(key),
                                "algorithm": "SHA1", "digits": 6, "period": 30, "drawn_at": BEFORE}))
    path.chmod(0o600)


def _otp(key=KEY) -> str:
    import time
    from glorfindel import restore_code
    return restore_code.totp(key, time.time())


def _not_otp(key=KEY) -> str:
    import time
    from glorfindel import restore_code
    step = restore_code.step_of(time.time())
    right = {restore_code.hotp(key, step + d) for d in (-1, 0, 1)}
    return next(c for c in ("000000", "111111", "222222", "333333") if c not in right)


def test_only_the_cards_vm_name_and_the_right_code_restore(world):
    """M4695: with the secret, a wrong name, a wrong code, a code replayed — each refused before Azure; the
    card's VM's name and the code of now restore, once. Neither the code nor the secret in a receipt, a line
    said, the status."""
    from glorfindel import restore_code
    _draw()
    card = _card()
    _refused_before_azure(world, _ask(world, card, vm="vm-example-02", code=_otp()), "name_mismatch")
    _refused_before_azure(world, _ask(world, card, vm="VM-EXAMPLE-01", code=_otp()), "name_mismatch")
    _refused_before_azure(world, _ask(world, card, vm="vm-example-01", code=_not_otp()), "code_wrong")
    code = _otp()
    doc = _ask(world, card, vm="vm-example-01", code=code)
    world["ex"].poll()
    assert _receipt(world, doc)["state"] == "done" and [c[0] for c in world["conn"].calls] == [VM]
    other = VM.replace("vm-example-01", "vm-example-02")
    again = _ask(world, _card(resource_id=other), resource_id=other, vm="vm-example-02", code=code)
    world["ex"].poll()
    assert _code(world, again) == "code_used" and len(world["conn"].calls) == 1
    status = (rq.receipts_dir(world["root"]) / rq.STATUS_NAME).read_text()
    assert json.loads(status)["second_factor"].startswith("set")
    receipts = "".join(f.read_text() for f in rq.receipts_dir(world["root"]).rglob("*.json"))
    for text in (receipts, "\n".join(world["said"]), json.dumps(escalations.all_escalations())):
        assert code not in text and restore_code.b32(KEY) not in text


def test_only_a_restore_approved_by_its_name_and_code_is_recorded_for_the_watch(world):
    """AL1 (TOT1): ``approved_at``, signed, only once the name and the code held — never on a refusal; the
    watch reads it back (own_restore.approved) under the executor's key pinned, and finds that VM alone."""
    from glorfindel.providers.azure import own_restore
    _draw()
    card = _card()
    refused = _ask(world, card, vm="vm-example-02", code=_otp())
    world["ex"].poll()
    assert "approved_at" not in _receipt(world, refused)
    doc = _ask(world, card, vm="vm-example-01", code=_otp())
    world["ex"].poll()
    r = _receipt(world, doc)
    assert r["state"] == "done" and r["approved_at"]
    pinned = {rq.KEY_ENV: watch_key.public_text(EXECUTOR.public)}
    restores, blind = own_restore.approved(world["root"], pinned)
    assert not blind and [v for v, _, _ in restores] == [(SUB, "rg-example-a", "vm-example-01")]
    stranger = {rq.KEY_ENV: watch_key.public_text(STRANGER.public)}
    assert own_restore.approved(world["root"], stranger)[0] == []


def test_wrong_codes_lock_the_vm_said_on_a_critical_card(world):
    """Too many wrong codes through a service: locked, said, and a critical card — someone may be guessing."""
    from glorfindel import restore_code
    _draw()
    card = _card()
    for _ in range(restore_code.VM_FAILS - 1):
        _refused_before_azure(world, _ask(world, card, vm="vm-example-01", code=_not_otp()), "code_wrong")
    _refused_before_azure(world, _ask(world, card, vm="vm-example-01", code=_not_otp()), "code_locked")
    _refused_before_azure(world, _ask(world, card, vm="vm-example-01", code=_otp()), "code_locked")
    cards = [e for e in escalations.pending() if e["escalation_type"] == "queue_tampered"]
    assert cards and "guessing the operator's one-time code" in cards[0]["reason"]
    assert cards[0]["severity"] == "critical"
    world["ex"].status(datetime.now(timezone.utc), force=True)
    status = json.loads((rq.receipts_dir(world["root"]) / rq.STATUS_NAME).read_text())
    assert "1 VM locked" in status["second_factor"] and "vm-example-01" in status["second_factor"]


def test_the_receipt_is_signed_by_the_executor_under_its_own_domain(world):
    doc = _ask(world, _card())
    world["ex"].poll()
    r = _receipt(world, doc)
    assert not rq.executor_refusal(r, "receipt", EXECUTOR.public)
    assert not watch_key.holds(EXECUTOR.public, aq.DOMAIN_QUEUE, r)     # never reads as the watch's
    assert rq.receipt_said("console", doc["id"], root=world["root"], public=STRANGER.public)[0] is None


# ── The verification, refused before anything ──────────────────────────────────────

def _refused_before_azure(w, doc, code):
    w["ex"].poll()
    assert _code(w, doc) == code
    assert w["conn"].calls == []


def test_unsigned_refused_and_a_critical_card(world, second_factor):
    """M7228"""
    doc = _ask(world, _card())
    doc.pop("sig")
    _write(world, "console", doc)
    _refused_before_azure(world, doc, "unsigned")
    assert [e for e in escalations.pending() if e["escalation_type"] == "queue_tampered"]


def test_a_field_changed_after_the_signature_is_refused(world, second_factor):
    """M7229: the moment changed after the console signed — bad_signature."""
    doc = _ask(world, _card())
    doc["before"] = "2026-10-01T08:00:00+00:00"
    _write(world, "console", doc)
    _refused_before_azure(world, doc, "bad_signature")


def test_another_key_is_refused_and_the_other_services_key_is_wrong_service(world, second_factor):
    """M7230"""
    card = _card()
    _refused_before_azure(world, _ask(world, card, signer=STRANGER), "unknown_key")
    doc = rq.new_request(BOT, service="console", resource_id=VM, card=card["id"], before=BEFORE)
    _write(world, "console", doc)
    _refused_before_azure(world, doc, "wrong_service")


def test_a_service_without_its_key_pinned_is_refused(world, second_factor):
    world["ex"].pins = {"bot": BOT.public}
    _refused_before_azure(world, _ask(world, _card()), "no_key_pinned")


def test_a_request_of_the_watchs_queue_never_reads_as_a_restore(world, second_factor):
    """M7231: the domains apart — an action request's signature never holds for a restore, nor the
    reverse; a restore request with the action queue's fields is not one."""
    card = _card()
    body = {k: v for k, v in rq.new_request(CONSOLE, service="console", resource_id=VM, card=card["id"],
                                            before=BEFORE).items() if k != "sig"}
    body["sig"] = CONSOLE.sign(aq.DOMAIN_REQUEST, body)
    _write(world, "console", body)
    _refused_before_azure(world, body, "bad_signature")
    act = aq.new_request(CONSOLE, service="console", verb="reset", resource_id=VM)
    _write(world, "console", act)
    _refused_before_azure(world, act, "malformed")


def test_the_time_is_held(world, second_factor):
    """M7232, M7233: expired, issued ahead, valid too long."""
    card, now = _card(), datetime.now(timezone.utc)
    _refused_before_azure(world, _ask(world, card, now=now - timedelta(seconds=300)), "expired")
    _refused_before_azure(world, _ask(world, card, now=now + timedelta(seconds=120)), "not_yet_valid")
    _refused_before_azure(world, _ask(world, card, lifetime_s=rq.MAX_LIFETIME_S + 60), "too_long")


def test_a_replayed_nonce_is_refused(world, second_factor):
    """M7234: the same signed request deposited again, under another name — refused ``replayed``, never restored
    twice. Under its own name, its receipt gone: in the process that claimed its nonce, ``replayed`` still
    (TOT1c r2, M1908); after a restart, TOT1c says it cut before « received » (interrupted). Never restored
    twice."""
    card = _card()
    doc = _ask(world, card)
    world["ex"].poll()
    assert _receipt(world, doc)["state"] == "done"
    jobs.save_job(VM, {**jobs.get_job(VM), "status": "Completed"})
    for claim in jobs._JOBS_DIR.glob("*.restore-claim"):
        claim.unlink()
    copy = rq.request_dir("console", world["root"]) / f"{'f' * len(doc['id'])}.json"
    copy.write_text(json.dumps(doc))
    world["ex"].poll()
    got, why = rq.receipt_said("console", copy.name[:-5], root=world["root"], public=EXECUTOR.public)
    assert got is not None and (got["state"], got["code"]) == ("refused", "replayed"), why or got
    rq.receipt_path("console", doc["id"], world["root"]).unlink()
    world["ex"]._judged.clear()
    world["ex"].poll()
    assert _code(world, doc) == "replayed"
    rq.receipt_path("console", doc["id"], world["root"]).unlink()
    fresh = restore_executor.RestoreExecutor(EXECUTOR, world["conn"], root=world["root"], pins=PINS,
                                             say=world["said"].append, inline=True, seen=world["ex"].seen)
    fresh.poll()
    assert (_receipt(world, doc)["state"], _receipt(world, doc)["code"]) == ("failed", "interrupted")
    assert len(world["conn"].calls) == 1


def test_a_copy_under_another_name_judged_first_leaves_the_request_replayed_and_a_card(world, second_factor):
    """TOT1c, review r2 (M1908): a copy of a signed request under another name, an earlier mtime — judged first
    in the same poll, it claims the nonce and is refused ``malformed`` (its name is not its nonce). The request,
    judged next under its own name and without a receipt, is no cut: its nonce was claimed by this process.
    Refused ``replayed``, the critical card raised, nothing restored."""
    card = _card()
    doc = _ask(world, card)
    d = rq.request_dir("console", world["root"])
    copy = d / f"{'0' * len(doc['id'])}.json"
    copy.write_text(json.dumps(doc))
    t = (d / f"{doc['id']}.json").stat().st_mtime_ns
    os.utime(copy, ns=(t - 10**9, t - 10**9))
    world["ex"].poll()
    got, why = rq.receipt_said("console", copy.name[:-5], root=world["root"], public=EXECUTOR.public)
    assert got is not None and (got["state"], got["code"]) == ("refused", "malformed"), why or got
    assert _code(world, doc) == "replayed"
    assert [e for e in escalations.pending() if e["escalation_type"] == "queue_tampered"]
    assert world["ex"].refused["replayed"] == 1 and world["conn"].calls == []


def test_the_rate_bounds_a_service(world):
    """M7235"""
    card = _card()
    docs = [_ask(world, card) for _ in range(rq.RATE_PER_MIN + 1)]
    world["ex"].poll()
    world["ex"].poll()
    codes = [_code(world, d) for d in docs]
    assert codes.count("rate_limited") == 1


def test_an_identifier_out_of_ascii_is_refused(world, second_factor):
    _refused_before_azure(world, _ask(world, _card(), resource_id=VM.replace("rg-example-a", "rg-exаmple-a")),
                          "not_ascii")


def test_a_register_that_cannot_be_kept_refuses(world, second_factor):
    class Broken:
        def claim(self, *a):
            raise OSError("disk full")
    world["ex"].seen = Broken()
    _refused_before_azure(world, _ask(world, _card()), "seen_store_unavailable")


# ── The card, the guards ─────────────────────────────────────────────────────────────

def test_the_restore_runs_on_its_cards_vm_named_at_the_byte(world, second_factor):
    """M7236: the request naming the card's VM in another case is refused — the restore runs on the card's."""
    card = _card()
    _refused_before_azure(world, _ask(world, card, resource_id=VM.replace("rg-example-a", "RG-EXAMPLE-A")),
                          "card_mismatch")


def test_a_card_resolved_meanwhile_is_refused(world, second_factor):
    """M7237"""
    card = _card()
    escalations.resolve(card["id"])
    _refused_before_azure(world, _ask(world, card), "card_not_pending")


@pytest.mark.parametrize("kw", [{"escalation_type": "control_plane_change"}, {"action": "snapshot"}])
def test_a_card_that_holds_no_restore_or_an_anchored_one_is_refused(world, second_factor, kw):
    """M7238: the console's own guard, replayed."""
    _refused_before_azure(world, _ask(world, _card(**kw)), "guard")


def test_another_vms_card_is_refused(world, second_factor):
    other = VM.replace("vm-example-01", "vm-example-02")
    _refused_before_azure(world, _ask(world, _card(), resource_id=other), "guard")


@pytest.mark.parametrize("before", ["2026-10-29T08:00:00", "2999-01-01T00:00:00+00:00", ""])
def test_a_moment_without_its_zone_or_ahead_is_refused(world, second_factor, before):
    """M7239: SEC4c, RTZ1 — never guessed, never the newest point."""
    _refused_before_azure(world, _ask(world, _card(), before=before), "guard")


def test_no_vault_configured_is_refused(world, second_factor, monkeypatch):
    monkeypatch.delenv("GLORFINDEL_BACKUP_VAULT", raising=False)
    _refused_before_azure(world, _ask(world, _card()), "guard")


def test_another_restore_of_the_vm_running_refuses_this_one(world, second_factor):
    """M7240: the CLI's own claim — a restore the CLI runs on this host refuses the request."""
    card = _card()
    with jobs.restore_claim(VM):
        _refused_before_azure(world, _ask(world, card), "restore_busy")


def test_the_claim_taken_between_the_acceptance_and_the_run_fails_it(world, second_factor):
    """The CLI took the VM after the request was accepted: failed, never two restores."""
    card = _card()
    world["ex"].inline = False
    doc = _ask(world, card)
    real = world["ex"]._serve
    world["ex"]._serve = lambda: None
    world["ex"].poll()
    assert _receipt(world, doc)["state"] == "accepted"
    with jobs.restore_claim(VM):
        item = world["ex"]._backlog.get_nowait()
        world["ex"]._take(item)
    assert _receipt(world, doc)["code"] == "restore_busy" and world["conn"].calls == []
    world["ex"]._serve = real


def test_the_bots_human_is_read_against_the_executors_copy(world, second_factor):
    """M7241: a user the executor's copy of DISCORD_ALLOWED_USERS does not list is refused."""
    card = _card()
    _refused_before_azure(world, _ask(world, card, service="bot", by={**DISCORD, "user": "999"}), "guard")
    doc = _ask(world, card, service="bot")
    world["ex"].poll()
    assert _receipt(world, doc)["state"] == "done"


def test_a_request_whose_life_ended_while_it_waited_is_never_restored_late(world, second_factor):
    """M7242: no_slot — a stale request during an outage is refused, never run late."""
    card = _card()
    world["ex"].inline = False
    world["ex"]._serve = lambda: None
    doc = _ask(world, card)
    world["ex"].poll()
    item = world["ex"]._backlog.get_nowait()
    world["ex"]._take(item, now=datetime.now(timezone.utc) + timedelta(seconds=rq.MAX_LIFETIME_S + 5))
    assert _code(world, doc) == "no_slot" and world["conn"].calls == []


def test_a_stop_between_the_claim_and_the_end_is_said_failed_never_run_again(world, second_factor):
    """M7243: recover — a receipt left accepted is failed (interrupted), never restored again."""
    card = _card()
    world["ex"].inline = False
    world["ex"]._serve = lambda: None
    doc = _ask(world, card)
    world["ex"].poll()
    fresh = restore_executor.RestoreExecutor(EXECUTOR, world["conn"], root=world["root"], pins=PINS,
                                             say=world["said"].append, inline=True, seen=aq.MemorySeen())
    assert fresh.recover() == 1
    r = _receipt(world, doc)
    assert (r["state"], r["code"]) == ("failed", "interrupted")
    fresh.poll()
    assert world["conn"].calls == []


def _states(world, monkeypatch) -> list[tuple[str, str]]:
    """Every receipt the executor signs, as it signs it: (request, state)."""
    written: list[tuple[str, str]] = []
    sign = world["ex"]._receipt

    def recording(service, request_id, state, **kw):
        written.append((request_id, state))
        return sign(service, request_id, state, **kw)
    monkeypatch.setattr(world["ex"], "_receipt", recording)
    return written


@pytest.mark.parametrize("spoil", ["unsigned", "another_key", "not_json", "empty"])
def test_a_file_nobody_signed_gets_its_refusal_alone_never_received(world, second_factor, monkeypatch, spoil):
    """TOT1c (M1876): « received » only once the signature holds — a file the pinned key did not sign, or no
    request at all, gets one receipt, its refusal; nothing reaches Azure."""
    written = _states(world, monkeypatch)
    card = _card()
    doc = _ask(world, card, signer=STRANGER if spoil == "another_key" else None)
    path = rq.request_dir("console", world["root"]) / f"{doc['id']}.json"
    if spoil == "unsigned":
        doc.pop("sig")
        _write(world, "console", doc)
    elif spoil in ("not_json", "empty"):
        path.write_text("" if spoil == "empty" else "{ not json")
    world["ex"].poll()
    assert written == [(doc["id"], "refused")]
    assert _receipt(world, doc)["state"] == "refused" and world["conn"].calls == []


def test_received_follows_the_signature_and_names_the_vm_a_stop_then_says(world, second_factor, monkeypatch):
    """TOT1c (M1877): a request signed — « received » (its VM and its card named) before « accepted »; cut after
    it, the next start says it failed (interrupted), the VM still named, and never restores it."""
    written = _states(world, monkeypatch)
    card = _card()
    world["ex"].inline = False
    world["ex"]._serve = lambda: None
    seen = {}
    accept = world["ex"]._attach

    def attach(req):      # the receipt on disk when the card is read: written before, never after
        seen["receipt"] = _receipt(world, doc)
        return accept(req)
    monkeypatch.setattr(world["ex"], "_attach", attach)
    doc = _ask(world, card)
    world["ex"].poll()
    assert written == [(doc["id"], "received"), (doc["id"], "accepted")]
    r = seen["receipt"]
    assert (r["state"], r["resource_id"], r["card"]) == ("received", VM, card["id"])
    # Cut while received (a stop, here as the card is read): the receipt the judge wrote is left « received »;
    # a fresh executor says it failed, its VM named, and nothing reaches Azure.
    def stop(req):
        raise SystemExit("stopped")
    monkeypatch.setattr(world["ex"], "_attach", stop)
    cut = _ask(world, _card())
    with pytest.raises(SystemExit):
        world["ex"].poll()
    assert _receipt(world, cut)["state"] == "received"
    fresh = restore_executor.RestoreExecutor(EXECUTOR, world["conn"], root=world["root"], pins=PINS,
                                             say=world["said"].append, inline=True, seen=aq.MemorySeen())
    assert fresh.recover() == 2                       # the one left accepted above, and this one
    r = _receipt(world, cut)
    assert (r["state"], r["code"], r["resource_id"]) == ("failed", "interrupted", VM)
    fresh.poll()
    assert world["conn"].calls == []


def test_a_stop_between_the_nonce_and_received_is_said_interrupted_never_replayed(world, second_factor,
                                                                                  monkeypatch):
    """TOT1c, review r1 (M1907): cut after its nonce is claimed and before « received » — no receipt left —, the
    request is judged again at the next start, its nonce found in the register: said failed (interrupted), its
    VM named, never ``replayed`` (no card « someone replays »), never restored."""
    sign = world["ex"]._receipt

    def stop(service, request_id, state, **kw):
        if state == "received":
            raise SystemExit("stopped")
        return sign(service, request_id, state, **kw)
    monkeypatch.setattr(world["ex"], "_receipt", stop)
    card = _card()
    doc = _ask(world, card)
    with pytest.raises(SystemExit):
        world["ex"].poll()
    assert not rq.receipt_path("console", doc["id"], world["root"]).exists()
    fresh = restore_executor.RestoreExecutor(EXECUTOR, world["conn"], root=world["root"], pins=PINS,
                                             say=world["said"].append, inline=True, seen=world["ex"].seen)
    assert fresh.recover() == 0                       # nothing to recover: no receipt was written
    fresh.poll()
    r = _receipt(world, doc)
    assert (r["state"], r["code"], r["resource_id"], r["card"]) == ("failed", "interrupted", VM, card["id"])
    assert not [e for e in escalations.pending() if e["escalation_type"] == "queue_tampered"]
    assert fresh.refused["replayed"] == 0 and world["conn"].calls == []


def test_a_failed_restore_says_it_masked(world, second_factor):
    world["conn"].fail = RuntimeError(f"vault refused on /subscriptions/{SUB}/x")
    doc = _ask(world, _card())
    world["ex"].poll()
    r = _receipt(world, doc)
    assert r["state"] == "failed" and SUB not in r["reason"]
    assert not jobs.restore_in_progress(VM)          # the claim given back


# ── The start ────────────────────────────────────────────────────────────────────────

# CERT3 (#1557): its certificate alone — never a client secret.
FULL = {rq.FLAG_ENV: "1", "AZURE_CLIENT_ID": "a", "AZURE_TENANT_ID": "t", "AZURE_CLIENT_CERTIFICATE_PATH": "/k.pem"}
CERT = "AZURE_CLIENT_CERTIFICATE_PATH"
SECRET = "AZURE_CLIENT_SECRET"


def test_the_executor_starts_only_with_the_flag_its_pair_and_imds_cut():
    """M7244, M7245"""
    cut, open_ = (lambda: False), (lambda: True)
    assert restore_executor.startup_refusal(FULL, cut) == ""
    assert "EREGION_RESTORE_QUEUE" in restore_executor.startup_refusal({**FULL, rq.FLAG_ENV: ""}, cut)
    assert CERT in restore_executor.startup_refusal({**FULL, CERT: " "}, cut)
    assert "AZURE_CLIENT_ID" in restore_executor.startup_refusal({**FULL, "AZURE_CLIENT_ID": " "}, cut)
    assert "AZURE_TENANT_ID" in restore_executor.startup_refusal({**FULL, "AZURE_TENANT_ID": ""}, cut)
    assert "169.254.169.254" in restore_executor.startup_refusal(FULL, open_)


class _Read(dict):
    """An environment that records every name read of it — `get`, `[]`, `in`."""

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.read = set()

    def get(self, name, default=None):
        self.read.add(name)
        return super().get(name, default)

    def __getitem__(self, name):
        self.read.add(name)
        return super().__getitem__(name)

    def __contains__(self, name):
        self.read.add(name)
        return super().__contains__(name)


def _sentinels(monkeypatch):
    """The SDK's two classes replaced by recorders (CERT1: replaced, never created), the default chain refused."""
    import azure.identity as identity
    built = []

    class Made:
        def __init__(self, kind, a, k):
            self.kind, self.a, self.k, self._regional_authority = kind, a, k, None
            self._client_applications, self._cae_client_applications = {}, {}
    monkeypatch.setattr(identity, "CertificateCredential", lambda *a, **k: built.append(Made("cert", a, k)) or built[-1])
    monkeypatch.setattr(identity, "ClientSecretCredential",
                        lambda *a, **k: built.append(Made("secret", a, k)) or built[-1])

    def never(*a, **k):
        raise AssertionError("DefaultAzureCredential")
    monkeypatch.setattr(identity, "DefaultAzureCredential", never)
    return built


def test_a_secret_alone_no_longer_starts_the_executor_and_the_refusal_names_the_certificate(monkeypatch, capsys,
                                                                                            tmp_path):
    """CERT3 (#1557), M9418, M9419, M9434: a client secret without a certificate — the executor refuses to start, and
    says the certificate it expects and that a secret is no longer accepted, never the secret's value. No
    credential built, no lock taken, no request: not at the start, not by its credential, not by `main`."""
    from glorfindel.providers.azure import connector as conn_mod
    built = _sentinels(monkeypatch)

    def never_probed(*a, **k):                  # M9434: refused on its pair, before any connection tried
        pytest.fail("the instance's metadata point probed before the pair was refused")
    alone = {**FULL, CERT: "", SECRET: "a-secret-value"}
    for env in (alone, {k: v for k, v in alone.items() if k != CERT}):
        said = restore_executor.startup_refusal(env, never_probed)
        assert CERT in said and SECRET in said and "no longer accepted" in said, said
        assert "a-secret-value" not in said
        with pytest.raises(ValueError, match=CERT) as refused:
            conn_mod.explicit_credential(env)
        assert "a-secret-value" not in str(refused.value)
        with pytest.raises(ValueError):
            restore_executor.restore_connector(env)
    assert built == []
    monkeypatch.setenv("HOME", str(tmp_path))
    for name in (REGIONAL_ENV, FORCE_ENV, CERT):
        monkeypatch.delenv(name, raising=False)
    for name, value in alone.items():
        if value:
            monkeypatch.setenv(name, value)
    monkeypatch.setattr(restore_executor, "imds_reachable", never_probed)
    monkeypatch.setattr(restore_executor, "hold", lambda *a, **k: pytest.fail("the lock taken while refused"))
    assert restore_executor.main([]) == 1
    err = capsys.readouterr().err
    assert CERT in err and "no longer accepted" in err and "a-secret-value" not in err and built == []


def test_a_certificate_and_a_secret_together_build_the_certificate_and_never_read_the_secret(monkeypatch):
    """CERT3 (#1557), M9420, M9435: both set — the start accepted, the certificate alone built (its authority
    pinned, CERT2), and the secret's name never even read, neither by the start nor to build: a secret beside the
    certificate is ignored, never a fallback nor a preference."""
    from glorfindel.providers.azure import connector as conn_mod
    built = _sentinels(monkeypatch)
    for name in (REGIONAL_ENV, FORCE_ENV):
        monkeypatch.delenv(name, raising=False)
    both = {**FULL, SECRET: "a-secret-value"}
    started = _Read(both)
    assert restore_executor.startup_refusal(started, lambda: False) == ""
    assert SECRET not in started.read and CERT in started.read
    env = _Read({k: v for k, v in both.items() if k != rq.FLAG_ENV})
    cred = conn_mod.explicit_credential(env)
    assert [b.kind for b in built] == ["cert"] and cred is built[0]
    assert cred.a == ("t", "a") and cred.k == {"authority": AUTHORITY, "certificate_path": "/k.pem"}
    assert cred._regional_authority is False                       # central_only, as ever (CERT2)
    assert SECRET not in env.read and CERT in env.read


def test_imds_is_reachable_only_when_a_connection_opens():
    class Conn:
        closed = False

        def close(self):
            Conn.closed = True

    def refused(addr, timeout):
        raise ConnectionRefusedError()

    def slow(addr, timeout):
        raise TimeoutError()
    assert restore_executor.imds_reachable(connect=lambda addr, timeout: Conn()) and Conn.closed
    assert not restore_executor.imds_reachable(connect=refused)
    assert not restore_executor.imds_reachable(connect=slow)


def test_main_refuses_to_start_and_says_why(monkeypatch, capsys):
    monkeypatch.delenv(rq.FLAG_ENV, raising=False)
    assert restore_executor.main([]) == 1
    assert "EREGION_RESTORE_QUEUE" in capsys.readouterr().err


def test_one_executor_per_home(tmp_path):
    fd = restore_executor.hold(tmp_path / "x")
    try:
        with pytest.raises(restore_executor.SecondExecutor):
            restore_executor.hold(tmp_path / "x")
    finally:
        os.close(fd)


# ── The watch never restores ───────────────────────────────────────────────────────────

def test_the_watch_never_takes_a_restore(world):
    """SEC7: the restore in none of the watch's verbs; a restore request in the console's directory
    is never read by the watch's queue."""
    assert not any("restore" in v for v in aq.VERBS)
    doc = _ask(world, _card())
    watch = queue_watch.QueueWatch(watch_key.Signer(bytes(range(32))), Connector(), root=world["root"],
                                   pins=PINS, say=lambda m: None, inline=True, seen=aq.MemorySeen(),
                                   read_only=False)
    watch.poll()
    assert not aq.receipt_path("console", doc["id"], world["root"]).exists()


def test_the_executor_and_the_console_refuse_the_same_cards():
    """The executor's replay (approval.restore_refusal) is the console's guard (api._restore_refusal)."""
    from eregion_console import api
    from glorfindel import bot
    assert approval.ANCHORED_TYPES == frozenset(api._ANCHORED_TYPES) == frozenset(bot._ANCHORED_TYPES)
    for kw in ({}, {"escalation_type": "control_plane_change"}, {"escalation_type": "identity_change"},
               {"action": "snapshot"}, {"resource_id": VM.replace("vm-example-01", "vm-example-02")}):
        card = _card(**kw)
        console_says, _ = api._restore_refusal(card["id"], "vm-example-01")
        assert (console_says is None) == (approval.restore_refusal(card, "vm-example-01") is None), kw


# ── The console and the bot deposit ─────────────────────────────────────────────────────

def test_the_console_deposits_with_the_queue_on_and_its_card_says_the_refusal(world, monkeypatch):
    from eregion_console import api, restore_requests
    monkeypatch.setenv(rq.FLAG_ENV, "1")
    monkeypatch.setattr(api, "_RUNS", world["root"])
    ran = []
    monkeypatch.setattr(api, "_bg_restore", lambda *a: ran.append(a))
    world["ex"].pins = {"console": aq.load_service_key("console").public}     # its key, drawn in tmp
    card = _card()
    asked = {"escalation": card["id"], "before": BEFORE, "vm": "vm-example-01", "code": "123456"}
    out = asyncio.run(api.action_restore("vm-example-01", asked))
    assert out["status"] == "requested" and out["via"] == "restore-queue" and ran == []
    assert "123456" not in json.dumps(out)
    assert [r["vm_name"] for r in api._active_restores()] == ["vm-example-01"]
    world["ex"].poll()                                    # refused: no TOT1
    assert restore_requests.settle(root=world["root"], noted=api._note_restore_failure, done=api._restore_done) == 1
    assert "second_factor" in api._restore_failures()[card["id"]]["error"]
    assert api._active_restores() == []
    assert rq.waiting("console", world["root"]) == []


def test_the_console_asks_the_name_and_the_code_and_only_the_right_ones_restore(world, monkeypatch):
    """TOT1: the queue on, the plan says the name and the code are asked; a request without them is refused by
    the console, nothing deposited; with the card's VM's name and the code of now, the executor restores."""
    from eregion_console import api, restore_requests
    from glorfindel import restore_plan
    monkeypatch.setenv(rq.FLAG_ENV, "1")
    monkeypatch.setattr(api, "_RUNS", world["root"])
    monkeypatch.setattr(api, "_bg_restore", lambda *a: pytest.fail("the CLI's restore, with the queue on"))
    monkeypatch.setattr(restore_plan, "points_before", lambda *a, **k: [])
    world["ex"].pins = {"console": aq.load_service_key("console").public}
    card = _card()
    assert asyncio.run(api.restore_plan_view("vm-example-01", card["id"], BEFORE))["code_asked"] is True
    for typed in ({}, {"vm": "vm-example-01"}, {"vm": "vm-example-01", "code": "  "},
                  {"vm": "vm-example-01", "code": "1" * (rq.TYPED_MAX + 1)}, {"vm": ["x"], "code": "123456"}):
        out = asyncio.run(api.action_restore("vm-example-01", {"escalation": card["id"], "before": BEFORE, **typed}))
        assert out["error"].startswith("Refused: ") and rq.waiting("console", world["root"]) == [], typed
    _draw()
    code = _otp()
    out = asyncio.run(api.action_restore("vm-example-01", {"escalation": card["id"], "before": BEFORE,
                                                           "vm": "vm-example-01", "code": code}))
    assert out["status"] == "requested" and code not in json.dumps(out)
    world["ex"].poll()
    assert restore_requests.settle(root=world["root"], noted=api._note_restore_failure, done=api._restore_done) == 1
    assert [c[0] for c in world["conn"].calls] == [VM] and card["id"] not in api._restore_failures()
    monkeypatch.delenv(rq.FLAG_ENV)
    assert asyncio.run(api.restore_plan_view("vm-example-01", card["id"], BEFORE))["code_asked"] is False


def test_the_console_page_asks_the_name_and_the_code_and_sends_them_as_typed():
    """TOT1: the restore window asks the VM's name and the code (an app's one-time code field) only when the plan
    says so, and posts them with the request; the toast says « requested », never « done »."""
    from pathlib import Path
    js = (Path(__file__).resolve().parents[2] / "eregion_console" / "static" / "glorfindel.js").read_text()
    window = js[js.index("async function confirmRestore("):js.index("function _renderRestorePoints(")]
    assert "d.code_asked ?" in window and 'autocomplete="one-time-code"' in window and 'id="restore-vm"' in window
    assert "doRestore(vmName, escId, before, typed)" in window
    restore = js[js.index("async function doRestore("):js.index("// ── Observation")]
    assert "{ escalation: escId, before, ...typed }" in restore and "Restore requested" in restore
    assert "done" not in restore.lower().replace("isn't done", "")


def test_without_the_flag_the_console_restores_as_before(world, monkeypatch):
    from eregion_console import api
    monkeypatch.setattr(api, "_RUNS", world["root"])

    async def bg(*a):
        return None
    monkeypatch.setattr(api, "_bg_restore", bg)
    card = _card()
    out = asyncio.run(api.action_restore("vm-example-01", {"escalation": card["id"], "before": BEFORE}))
    assert out["status"] == "started" and rq.waiting("console", world["root"]) == []


@pytest.mark.skipif(hasattr(os, "geteuid") and os.geteuid() == 0, reason="root writes through a read-only mode")
def test_without_the_flag_a_console_mounting_the_state_read_only_refuses_and_says_the_way(world, monkeypatch):
    """FS1i (#1770): the CLI's restore writes ~/.glorfindel, which the console mounts read-only — refused before
    anything starts, with the way that remains; never a restore half-run."""
    from eregion_console import api
    monkeypatch.setattr(api, "_RUNS", world["root"])
    started = []
    monkeypatch.setattr(api, "_restore_start", lambda *a: started.append(a))
    card = _card()
    home = world["tmp"] / "ro-home"
    (home / ".glorfindel").mkdir(parents=True)
    monkeypatch.setenv("HOME", str(home))
    (home / ".glorfindel").chmod(0o500)
    try:
        out = asyncio.run(api.action_restore("vm-example-01", {"escalation": card["id"], "before": BEFORE}))
    finally:
        (home / ".glorfindel").chmod(0o700)
    assert out["error"].startswith("Refused: the console mounts ~/.glorfindel read-only (FS1i)")
    assert started == [] and api._active_restores() == []


def test_the_bot_deposits_follows_and_says_the_receipt(world, monkeypatch):
    from glorfindel import bot_restore
    monkeypatch.setenv(rq.FLAG_ENV, "1")
    assert bot_restore.arun(_card(), BEFORE, type("I", (), {"user": None, "channel": None})()) is not None
    monkeypatch.delenv(rq.FLAG_ENV)
    assert bot_restore.arun(_card(), BEFORE, None) is None

    class User:
        id, display_name = 111, "an operator"

    class Channel:
        def __init__(self):
            self.sent = []

        async def send(self, text):
            self.sent.append(text)
            world["ex"].poll()

    card, channel = _card(), Channel()
    world["ex"].pins = {"bot": aq.load_service_key("bot").public}
    monkeypatch.setattr(rq, "receipts_dir", lambda root=None, _r=rq.receipts_dir: _r(world["root"]))
    monkeypatch.setattr(rq, "request_dir", lambda s, root=None, _r=rq.request_dir: _r(s, world["root"]))
    code, text = asyncio.run(bot_restore.ask(card, BEFORE, User(), channel, poll_s=0))
    assert code == 1 and "second_factor" in text
    assert any("deposited" in s for s in channel.sent)
    assert rq.waiting("bot", world["root"]) == []


# ── The restore's own flag, apart from the action queue's (Jonathan, 24/11) ─────────────

@pytest.mark.parametrize("action_queue,restore_queue", [("1", ""), ("", "1"), ("1", "1"), ("", "")])
def test_the_restore_follows_its_own_flag_whatever_the_action_queues(world, monkeypatch, action_queue,
                                                                     restore_queue):
    """M7272: the action queue switched on (FS1c) never changes today's Restore button; the restore's
    flag alone sends it to the executor — the console, the bot and the executor alike."""
    from eregion_console import api
    from glorfindel import bot_restore
    for var, value in ((aq.FLAG_ENV, action_queue), (rq.FLAG_ENV, restore_queue)):
        if value:
            monkeypatch.setenv(var, value)
        else:
            monkeypatch.delenv(var, raising=False)
    monkeypatch.setattr(api, "_RUNS", world["root"])

    async def bg(*a):
        return None
    monkeypatch.setattr(api, "_bg_restore", bg)
    out = asyncio.run(api.action_restore("vm-example-01", {"escalation": _card()["id"], "before": BEFORE,
                                                           "vm": "vm-example-01", "code": "123456"}))
    deposited = bool(rq.waiting("console", world["root"]))
    assert deposited == (restore_queue == "1") and out["status"] == ("requested" if restore_queue else "started")
    env = {**FULL, aq.FLAG_ENV: action_queue, rq.FLAG_ENV: restore_queue}
    assert (restore_executor.startup_refusal(env, lambda: False) == "") == (restore_queue == "1")
    interaction = type("I", (), {"user": None, "channel": None})()
    assert (bot_restore.arun(_card(), BEFORE, interaction) is not None) == (restore_queue == "1")


# ── A restore the vault runs already, started elsewhere (Jonathan, 24/11) ───────────────

def _vault_world(monkeypatch):
    from glorfindel.actions import AzureConnector

    from .fake_azure import FakeAzure
    f = FakeAzure()
    nsg = f.add_nsg("rg-app", "nsg-web")
    sub = f.add_subnet("rg-net", "vnet", "app", nsg)
    vm = f.add_vm("rg-app", "web", [{"rg": "rg-app", "name": "web-nic", "ips": ["10.0.1.4"], "subnet": sub,
                                     "nsg": nsg}])
    c = AzureConnector(dry_run=False, read_only=False)
    c._network, c._compute, c._backup = f.network, f.compute, f.backup
    c._subscription_id = "s"
    import azure.mgmt.recoveryservicesbackup as rsb
    monkeypatch.setattr(rsb, "RecoveryServicesBackupClient", lambda *a, **k: f.backup)
    return f, c, vm


def test_a_restore_the_vault_runs_already_refuses_before_anything(monkeypatch):
    """M7273: on the in-memory Azure — a restore of the VM in progress in the vault (a `make
    bench-restore` from the workstation) refuses this one, the VM never deallocated; the executor's
    and the CLI's path alike (both reach restore_from_backup)."""
    from glorfindel.providers.azure.restore import RestoreJobRunning
    f, c, vm = _vault_world(monkeypatch)
    now = datetime.now(timezone.utc)
    f.add_point(vm, "p-1", now - timedelta(hours=3))
    f.restore(vm, "p-1", now - timedelta(minutes=5), None)                    # InProgress
    before = json.dumps(f.vms, default=str, sort_keys=True)
    with pytest.raises(RestoreJobRunning, match="restaure déjà web"):
        c.restore_from_backup(vm, vault="rsv-example", before_attack_time=(now - timedelta(hours=1)).isoformat(),
                              wait=False, staging_storage="stexample")
    assert json.dumps(f.vms, default=str, sort_keys=True) == before          # nothing touched


def test_only_a_running_restore_of_this_vm_counts_and_unreadable_jobs_refuse(monkeypatch):
    from glorfindel.providers.azure.restore import RestoreJobRunning
    f, c, vm = _vault_world(monkeypatch)
    now = datetime.now(timezone.utc)
    f.add_point(vm, "p-1", now - timedelta(hours=3))
    f.restore(vm, "p-1", now - timedelta(hours=2), now - timedelta(hours=1))   # finished
    from glorfindel.providers.azure import restore_jobs
    assert restore_jobs.running(f.backup, "rsv-example", "rg-app", "rg-app", "web") == []
    f.restore(vm, "p-1", now - timedelta(minutes=1), None)
    assert restore_jobs.running(f.backup, "rsv-example", "rg-app", "rg-other", "web") == []   # another VM's
    assert restore_jobs.running(f.backup, "rsv-example", "rg-app", "rg-app", "web") != []

    class Broken:
        class backup_jobs:
            @staticmethod
            def list(*a):
                raise RuntimeError("403")
    with pytest.raises(RestoreJobRunning, match="ne se lisent pas"):
        restore_jobs.refuse_if_running(Broken(), "rsv-example", "rg-app", "rg-app", "web")


def test_unreadable_jobs_stay_closed_and_say_all_to_restore_by_hand(monkeypatch):
    """M7280: Jonathan, 24/11 — the jobs do not read: refused (no option forces it), the refusal saying
    the VM, the vault, the item and its container, the point (time and id), the staging account and the
    target group, the complete az command, the portal's path and the guards to check; never the
    subscription's id."""
    from glorfindel.providers.azure.restore import RestoreJobRunning
    f, c, vm = _vault_world(monkeypatch)
    now = datetime.now(timezone.utc)
    f.add_point(vm, "p-1", now - timedelta(hours=3))

    def refused(*a, **k):
        raise RuntimeError("403 AuthorizationFailed")
    monkeypatch.setattr(f.backup.backup_jobs, "list", refused)
    before = json.dumps(f.vms, default=str, sort_keys=True)
    with pytest.raises(RestoreJobRunning) as said:
        c.restore_from_backup(vm, vault="rsv-example", before_attack_time=(now - timedelta(hours=1)).isoformat(),
                              wait=False, staging_storage="stexample")
    text = str(said.value)
    assert json.dumps(f.vms, default=str, sort_keys=True) == before          # nothing touched
    assert "ne se lisent pas" in text
    command = next(ln for ln in text.splitlines() if "az backup restore restore-disks" in ln)
    for part in ("--resource-group rg-app", "--vault-name rsv-example", "--rp-name p-1", "--storage-account stexample",
                 "--target-resource-group rg-app", "--container-name", "--item-name"):
        assert part in command, part
    for part in ("web (groupe rg-app)", "Élément protégé", "Conteneur", "id p-1", "az backup job list",
                 "az vm deallocate", "--command-id RunShellScript", "n'ont été mesurés au banc"):
        assert part in text, part
    assert "/subscriptions/" not in text and "AZURE_CLIENT_SECRET" not in text
    # M7325: Glorfindel's own restore — « Replace existing », in place — first; the az command, which
    # restores disks and leaves the VM unchanged, apart and said so; never a mode not measured.
    assert text.index("« Remplacer l'existant »") < text.index("az backup restore restore-disks")
    assert "laisse la VM inchangée" in text and "--restore-mode" not in text


def test_a_windows_vm_is_neutralized_by_powershell_by_hand_as_the_code_does():
    """M7326: the neutralization by hand, as `_neutralize_run_command`: PowerShell on Windows."""
    from glorfindel.providers.azure import restore_jobs
    said = {"vm_name": "web", "vm_rg": "rg-app", "vault": "rsv", "v_rg": "rg-app", "container": "c", "item": "i",
            "point": "p-1", "point_time": "t", "before": "b", "staging": "st"}
    assert "--command-id RunPowerShellScript" in restore_jobs.by_hand(**said, windows=True)
    assert "--command-id RunShellScript" in restore_jobs.by_hand(**said)


def test_the_cli_says_the_vaults_refusal_whole_never_a_traceback(monkeypatch):
    """The CLI's claim turns the vault's refusal into its error, said whole (exit 1), never a traceback."""
    import click

    from glorfindel import cli
    from glorfindel.providers.azure.restore import RestoreJobRunning
    with pytest.raises(click.ClickException, match="restaure déjà"):
        with cli._restore_claimed(VM):
            raise RestoreJobRunning("Restore refusé avant de toucher la VM : le coffre restaure déjà vm-example-01")
    assert not jobs.restore_in_progress(VM)                                   # the claim given back


def test_the_executor_says_the_vaults_running_restore(world, second_factor):
    """M7274: refused (vault_job_running), the claim given back, the job never recorded."""
    from glorfindel.providers.azure.restore import RestoreJobRunning
    world["conn"].fail = RestoreJobRunning(f"le coffre restaure déjà vm-example-01 (/subscriptions/{SUB})"
                                           + " ." * 600 + "\n  Commande : az backup restore restore-disks …")
    doc = _ask(world, _card())
    world["ex"].poll()
    r = _receipt(world, doc)
    assert (r["state"], r["code"]) == ("refused", "vault_job_running") and SUB not in r["reason"]
    assert "az backup restore restore-disks" in r["reason"]          # M7324: said whole, on the card
    assert not jobs.restore_in_progress(VM)


def test_a_card_acknowledged_while_the_request_waited_is_never_restored(world, second_factor):
    """M7320: the card read again at its turn — acknowledged meanwhile, the request refused."""
    card = _card()
    world["ex"].inline = False
    world["ex"]._serve = lambda: None
    doc = _ask(world, card)
    world["ex"].poll()
    assert _receipt(world, doc)["state"] == "accepted"
    escalations.resolve(card["id"])
    world["ex"]._take(world["ex"]._backlog.get_nowait())
    assert _code(world, doc) == "card_not_pending" and world["conn"].calls == []


def test_a_judge_that_breaks_says_failed_never_received(world, second_factor, monkeypatch):
    """M7321: a store that does not read, a bug — the receipt says failed, masked; nothing restored."""
    def broken(req, card):
        raise RuntimeError(f"unreadable /subscriptions/{SUB}/x")
    monkeypatch.setattr(world["ex"], "_guards", broken)
    doc = _ask(world, _card())
    world["ex"].poll()
    r = _receipt(world, doc)
    assert r["state"] == "failed" and "RuntimeError" in r["reason"] and SUB not in r["reason"]
    assert world["conn"].calls == []


def test_the_executor_restores_under_its_own_principal_never_the_default_chain(monkeypatch):
    """M7281: an explicit credential — its certificate, and nothing else (CERT3) —, never
    DefaultAzureCredential (its chain reaches the VM's managed identity, the watch's). CERT1 (#1513): names the
    SDK has, replaced — never created (raising=False hid that the code imported a ClientCertificateCredential
    azure.identity has never had)."""
    from glorfindel.providers.azure import connector as conn_mod
    built = _sentinels(monkeypatch)
    env = {"AZURE_TENANT_ID": "t", "AZURE_CLIENT_ID": "c", CERT: "/k.pem"}
    cred = conn_mod.explicit_credential(env)
    assert (cred.kind, cred.a, cred.k) == ("cert", ("t", "c"), {"authority": AUTHORITY, "certificate_path": "/k.pem"})
    for lacking in ("AZURE_TENANT_ID", "AZURE_CLIENT_ID", CERT):          # CERT2: M9381 above
        with pytest.raises(ValueError):
            conn_mod.explicit_credential({**env, lacking: " "})
    monkeypatch.setenv("AZURE_SUBSCRIPTION_ID", "00000000-0000-0000-0000-000000000001")
    c = restore_executor.restore_connector(env)
    c._ensure_clients()
    assert c._credential is built[-1] and [b.kind for b in built] == ["cert", "cert"]


def _throwaway_certificate(path):
    """A self-signed certificate and its key, made for the test — no real identity behind it."""
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography.x509.oid import NameOID

    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "restore-executor.example.invalid")])
    now = datetime.now(timezone.utc)
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
            .serial_number(x509.random_serial_number()).not_valid_before(now)
            .not_valid_after(now + timedelta(days=1)).sign(key, hashes.SHA256()))
    path.write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                       serialization.NoEncryption())
                     + cert.public_bytes(serialization.Encoding.PEM))
    return str(path)


def test_the_executor_s_certificate_builds_with_the_real_sdk_offline(monkeypatch, tmp_path):
    """CERT1 (#1513): the identity by certificate built by the real azure.identity, no name of it replaced —
    the import the code makes is the SDK's own; and no network: a socket opened fails the test (building
    a credential reads the file, asks no token)."""
    import socket

    import azure.identity as identity

    from glorfindel.providers.azure import connector as conn_mod

    def offline(*a, **k):
        raise AssertionError("a credential built went to the network")
    monkeypatch.setattr(socket.socket, "connect", offline)
    monkeypatch.setattr(socket, "getaddrinfo", offline)
    env = {"AZURE_TENANT_ID": "00000000-0000-0000-0000-0000000000aa",
           "AZURE_CLIENT_ID": "00000000-0000-0000-0000-0000000000bb",
           "AZURE_CLIENT_CERTIFICATE_PATH": _throwaway_certificate(tmp_path / "executor.pem")}
    for given in (env, {**env, SECRET: "s"}):          # CERT3: a secret beside it changes nothing
        cred = conn_mod.explicit_credential(given)
        assert type(cred) is identity.CertificateCredential
        cred.close()
    with pytest.raises(ValueError, match=CERT):          # CERT3: a secret alone builds nothing
        conn_mod.explicit_credential({**env, CERT: "", SECRET: "s"})
    monkeypatch.setenv("AZURE_SUBSCRIPTION_ID", "00000000-0000-0000-0000-000000000001")
    c = restore_executor.restore_connector(env)
    assert type(c.explicit_credential) is identity.CertificateCredential


def test_the_executor_s_authority_is_the_public_clouds_whatever_azure_authority_host_says(monkeypatch, tmp_path):
    """CERT2 (#1531), M9381: azure-identity takes its authority from AZURE_AUTHORITY_HOST when none is given. The
    SDK's own class, built as the executor builds it — its certificate (CERT3: its only credential) — keeps the
    public cloud's. No name replaced, no network: only built."""
    import socket

    import azure.identity as identity

    from glorfindel.providers.azure import connector as conn_mod

    def offline(*a, **k):
        raise AssertionError("a credential built went to the network")
    monkeypatch.setattr(socket.socket, "connect", offline)
    monkeypatch.setattr(socket, "getaddrinfo", offline)
    monkeypatch.setenv("AZURE_AUTHORITY_HOST", "login.chinacloudapi.cn")
    monkeypatch.delenv(REGIONAL_ENV, raising=False)
    pem = _throwaway_certificate(tmp_path / "executor.pem")
    env = {"AZURE_TENANT_ID": "00000000-0000-0000-0000-0000000000aa",
           "AZURE_CLIENT_ID": "00000000-0000-0000-0000-0000000000bb"}
    cred = conn_mod.explicit_credential({**env, CERT: pem})
    assert cred._authority == "https://" + AUTHORITY and cred._regional_authority is False   # turned off
    cred.close()
    # the SDK's default, for the record: the variable would have moved it
    default = identity.CertificateCredential(env["AZURE_TENANT_ID"], env["AZURE_CLIENT_ID"], certificate_path=pem)
    assert default._authority == "https://login.chinacloudapi.cn"
    default.close()


@pytest.mark.parametrize("where", ["process", "given"])
@pytest.mark.parametrize("name", [REGIONAL_ENV, FORCE_ENV])
@pytest.mark.parametrize("value", ["westus", "tryautodetect", ""])
def test_a_regional_token_service_named_refuses_the_executor_s_credential_and_its_start(monkeypatch, where, name,
                                                                                         value):
    """CERT2 (#1531), M9383, M9384, M9391, M9392: azure-identity reads AZURE_REGIONAL_AUTHORITY_NAME as it builds
    the credential, MSAL reads MSAL_FORCE_REGION at the first token. Either present — in the process (what the
    SDK reads) or in the environment given, an empty value too —, no credential is built (its certificate, a
    secret beside it or not), and the executor refuses to start: the variable named, its value never."""
    import azure.identity as identity

    from glorfindel.providers.azure import connector as conn_mod
    built = []
    monkeypatch.setattr(identity, "CertificateCredential", lambda *a, **k: built.append(a))
    monkeypatch.setattr(identity, "ClientSecretCredential", lambda *a, **k: built.append(a))
    full, cut = dict(FULL), (lambda: False)
    for other in (REGIONAL_ENV, FORCE_ENV):
        monkeypatch.delenv(other, raising=False)
    if where == "process":
        monkeypatch.setenv(name, value)
    else:
        full[name] = value
    for env in (full, {**full, SECRET: "s"}):
        with pytest.raises(ValueError, match=name):
            conn_mod.explicit_credential(env)
        said = restore_executor.startup_refusal(env, cut)
        assert name in said and (not value or value not in said)
    assert built == []


def test_a_regional_setting_present_after_the_start_ends_the_executor_with_the_same_words(monkeypatch, capsys,
                                                                                          tmp_path):
    """CERT2, M9393: the start accepted by the real first guard (`startup_refusal`, IMDS cut), then a regional
    setting set between the two guards (here, as the executor takes its lock) — the second guard, just before
    the credential's constructor, ends it as the first would have refused to start: the same words, the same
    code, no traceback (XR-CERT2b: the transition run, not the first guard replaced)."""
    from eregion_core import watch_key as wk
    monkeypatch.setenv("HOME", str(tmp_path))
    for name, value in FULL.items():
        monkeypatch.setenv(name, value)
    monkeypatch.delenv(REGIONAL_ENV, raising=False)
    monkeypatch.delenv(FORCE_ENV, raising=False)
    monkeypatch.setattr(restore_executor, "imds_reachable", lambda *a, **k: False)
    monkeypatch.setattr(wk, "load_or_create", lambda *a, **k: EXECUTOR)
    held = []

    def hold(*a, **k):                  # the first guard has run and accepted: the setting comes now
        assert restore_executor.startup_refusal() == ""
        monkeypatch.setenv(FORCE_ENV, "")
        held.append(True)
        return os.open(os.devnull, os.O_RDONLY)
    monkeypatch.setattr(restore_executor, "hold", hold)
    assert restore_executor.main([]) == 1 and held
    late = capsys.readouterr().err
    assert "Traceback" not in late
    # the same setting present from the start: refused by the first guard — the same words, the same code
    monkeypatch.setattr(restore_executor, "hold", lambda *a, **k: pytest.fail("the lock taken while refused"))
    assert restore_executor.main([]) == 1
    assert capsys.readouterr().err == late and FORCE_ENV in late


def test_the_bot_asks_the_name_and_the_code_in_a_modal_and_carries_them_as_typed(monkeypatch):
    """TOT1: the flag on, the confirmation asks the VM's name and the one-time code in a modal (never a message
    of the channel); its submit hands them, as typed, to the restore."""
    pytest.importorskip("discord")
    from glorfindel import bot_restore
    assert not bot_restore.code_asked()
    monkeypatch.setenv(rq.FLAG_ENV, "1")
    assert bot_restore.code_asked()
    got = []

    async def go(interaction, typed):
        got.append(typed)

    async def submit():
        modal = bot_restore.code_modal(go)
        modal.vm._value, modal.code._value = " vm-example-01 ", "123456"
        await modal.on_submit(None)
        return modal
    modal = asyncio.run(submit())
    assert got == [{"vm": "vm-example-01", "code": "123456"}]
    assert modal.code.min_length == modal.code.max_length == 6 and modal.vm.max_length == rq.TYPED_MAX


def test_the_bots_confirmation_opens_the_modal_with_the_flag_and_runs_nothing_before_it(monkeypatch):
    bot = pytest.importorskip("glorfindel.bot")
    monkeypatch.setenv(rq.FLAG_ENV, "1")
    sent = []

    class Response:
        async def send_modal(self, modal):
            sent.append(modal)

        async def edit_message(self, **kw):
            raise AssertionError("the restore went on before the modal")

    async def press():
        view = bot._RestoreConfirmView(_card(), BEFORE)
        await view.confirm.callback(type("I", (), {"response": Response()})())
    asyncio.run(press())
    assert len(sent) == 1 and sent[0].code.label == "The one-time code your app shows"


def test_the_bot_restores_with_the_right_name_and_code_and_never_says_the_code(world, monkeypatch):
    from glorfindel import bot_restore
    monkeypatch.setenv(rq.FLAG_ENV, "1")

    class User:
        id, display_name = 111, "an operator"

    class Channel:
        def __init__(self):
            self.sent = []

        async def send(self, text):
            self.sent.append(text)
            world["ex"].poll()

    _draw()
    card, channel, code = _card(), Channel(), _otp()
    world["ex"].pins = {"bot": aq.load_service_key("bot").public}
    monkeypatch.setattr(rq, "receipts_dir", lambda root=None, _r=rq.receipts_dir: _r(world["root"]))
    monkeypatch.setattr(rq, "request_dir", lambda s, root=None, _r=rq.request_dir: _r(s, world["root"]))
    got, text = asyncio.run(bot_restore.ask(card, BEFORE, User(), channel, poll_s=0,
                                            typed={"vm": "vm-example-01", "code": code}))
    assert got == 0 and [c[0] for c in world["conn"].calls] == [VM]
    assert code not in text and not any(code in s for s in channel.sent)


def test_the_bot_says_it_deposits_a_request_with_the_flag(monkeypatch):
    """M7323: the flag on, the thread never says `glorfindel restore` — a request for the executor."""
    from glorfindel import bot_restore
    assert bot_restore.said() == ""
    monkeypatch.setenv(rq.FLAG_ENV, "1")
    assert "restore executor" in bot_restore.said()


# ── The principal in Imladris's Terraform (Jonathan, 24/11) ───────────────────────────────

def test_the_restore_principal_is_declared_off_by_default_with_a_certificate_never_a_secret():
    """The contract terraform test plans (infra/glorfindel-host/tests/restore_executor.tftest.hcl), read
    in the files: off by default, no password, Restore on the groups only, its id among restore_principals."""
    from pathlib import Path
    host = Path(__file__).resolve().parents[2] / "infra" / "glorfindel-host"
    tf = (host / "restore_executor.tf").read_text(encoding="utf-8")
    block = (host / "variables.tf").read_text(encoding="utf-8").split('variable "restore_executor_enabled"', 1)[1]
    assert "default     = false" in block.split("\n}\n", 1)[0]
    assert 'resource "azuread_application_password"' not in tf
    roles = re.findall(r'role_definition_name = "([^"]+)"', tf)
    assert sorted(roles) == ["Eregion Glorfindel Restore", "Reader"]          # Reader on the same groups (24/11)
    assert "executor = azuread_service_principal.restore_executor[0].object_id" in tf
    assert (host / "main.tf").read_text(encoding="utf-8").count("local.restore_principals_all") == 3
