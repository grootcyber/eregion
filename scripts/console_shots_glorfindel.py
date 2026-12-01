#!/usr/bin/env python3
"""Glorfindel's page shown (SITE1, #1438): the public site's and the README's captures, from the sample data.

    python scripts/console_shots_glorfindel.py           # docs/images/glorfindel/: sky.webp, bubble.webp, phone.webp
    python scripts/console_shots_glorfindel.py --check   # which tools are here; renders nothing
    make console-shots                                    # Dagorlad's and these

The console is started as Dagorlad's captures start it (``scripts/console_shots.py``): the shipped
sample only, written into a throwaway directory that is the server's HOME and working directory, the
loopback only, no Azure, no model, no Imladris. Its watch is given the cards of
``tests/fixtures/glorfindel_cards.json``, written by the server itself once it is refused nowhere —
in its throwaway HOME, as the watch writes them (``glorfindel/escalations.py``), never in
``~/.glorfindel``. A card names one of the sample's VMs or its group, and carries no identifier but
the allowed ones (``cards_refusal``): the zero subscription, the documentation's addresses.

The planets stand still (``prefers-reduced-motion``): the same sky at each render. Its times — « 20s
ago », the clock — are the render's. WebP at QUALITY: the wide sky in PNG weighs four times more for
the same text. ``docs/images/glorfindel/shots.json`` binds the images to the
sample and the cards: their sha256 and each image's. ``tests/unit/test_console_shots_glorfindel.py``
checks it.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import secrets
import signal
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import console_shots as cs  # noqa: E402

REPO = cs.REPO
CARDS = REPO / "tests" / "fixtures" / "glorfindel_cards.json"
OUT = REPO / "docs" / "images" / "glorfindel"
WIDE = (1600, 900)                 # the sky beside To judge, the feed, GUARDRAILS and the legend
PHONE = (390, 844)
QUALITY = 92                       # WebP: 110 KB for the wide sky, its text as sharp as in PNG (429 KB)
SKY_READY = ("typeof InfraSkyDraw !== 'undefined' && document.querySelector('#sky-wrap svg [data-s]')"
             " && typeof _toJudge !== 'undefined' && _toJudge.length >= 3")


def group_id(doc: dict, rg: str) -> str:
    return f"/subscriptions/{doc['subscription']}/resourceGroups/{rg}"


def cards_refusal(cards, doc: dict) -> str:
    """Why these cards must not be shown — "" when they may: each on one of the sample's VMs or on
    its group, no identifier anywhere but the allowed ones."""
    if not isinstance(cards, dict) or not isinstance(cards.get("cards"), list) or not cards["cards"]:
        return "no « cards » list"
    names = {t["name"] for t in doc["targets"]}
    groups = {"group:" + t["resource_group"] for t in doc["targets"]}
    for c in cards["cards"]:
        on = c.get("on") if isinstance(c, dict) else None
        if on not in names and on not in groups:
            return f"a card on neither a VM nor the group of the sample: {on!r}"
    found = cs.identifiers(json.dumps(cards, ensure_ascii=False))
    if found:
        return f"an identifier outside the allowed ones: {found[0]!r}"
    return ""


def seed(cards: dict, doc: dict) -> int:
    """The cards written by the watch's own code, in the HOME of the process — the server's, its
    throwaway directory (``console_shots.serve``, after its refusal). Returns how many."""
    from glorfindel import escalations
    by_name = {t["name"]: t for t in doc["targets"]}
    n = 0
    for c in cards["cards"]:
        kw = {k: v for k, v in c.items() if k != "on"}
        on = c["on"]
        if on.startswith("group:"):
            rid = group_id(doc, on.split(":", 1)[1])
            kw["target"] = {"kind": "resource_group", "id": rid, "name": on.split(":", 1)[1]}
        else:
            rid = cs.resource_id(doc, by_name[on])
        escalations.record(resource_id=rid, **kw)
        n += 1
    return n


def nominal(doc: dict) -> None:
    """The sample watch as it runs, not degraded — written in the server's process, its HOME and working directory the
    throwaway ones, once refused nowhere and bound to the loopback (``console_shots.serve``): its subscription known
    (the zero one, which the console masks; set here, never inherited — the refusal stands), its workspace declared
    (the bench's, the zero GUID: DETECT not inert), the model's count of the day written by the watch's own ledger at
    its start (LIM1: GUARDRAILS armed, its bounds known)."""
    import os
    os.environ["AZURE_SUBSCRIPTION_ID"] = doc["subscription"]
    with open(Path.cwd() / cs.CONFIG, "a", encoding="utf-8") as f:
        f.write(f"monitoring_backends:\n  - name: {doc['backend']}\n    type: azure_monitor\n"
                f"    workspace_id: \"{doc['subscription']}\"\n")
    from glorfindel import model_budget
    model_budget.Ledger()


# Every character the page draws beyond ASCII, where it is drawn (HTML or SVG) — each checked against the fonts.
SHOWN = r"""(() => { const out = new Set(), w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  while (w.nextNode()) { const e = w.currentNode.parentElement; if (!e || !e.getClientRects().length) continue;
    for (const c of w.currentNode.textContent) if (c.codePointAt(0) > 0x7e) out.add(c); }
  return [...out].join(''); })()"""
_NOT_DRAWN = ("Mn", "Me", "Cf", "Cc", "Zs", "Zl", "Zp")    # marks, joiners, spaces: no glyph of their own


def _fc_covers(c: str) -> bool:
    """A font of the workstation draws ``c`` (fontconfig): absent, none is known to."""
    import shutil
    import subprocess
    fc = shutil.which("fc-list")
    if not fc:
        return False
    r = subprocess.run([fc, f":charset={ord(c):x}", "family"], capture_output=True, text=True, timeout=20)
    return bool(r.stdout.strip())


def uncovered(chars: str, covers=None) -> list[str]:
    """SITE1 (the relecture of Driver: ⓘ drawn as a box): the characters no font of the workstation draws — never
    published as a box. ``covers``: how a character is looked up (fontconfig's, by default)."""
    import unicodedata
    covers = covers or _fc_covers
    return [c for c in sorted(set(chars)) if unicodedata.category(c) not in _NOT_DRAWN and not covers(c)]


def open_sky(b: cs.Browser, base: str, token: str) -> None:
    b.go(f"{base}/glorfindel?token={token}")
    b.js("localStorage.clear(); true")
    b.go(f"{base}/glorfindel")
    b.wait("typeof setInfraView === 'function' && typeof ACTIONS !== 'undefined'")
    b.js("setInfraView('sky'); ACTIONS.setGroupBy('rg'); true")
    b.wait(SKY_READY)
    b.pump(1.5)


def render_shots(b: cs.Browser, base: str, token: str) -> dict[str, bytes]:
    b.send("Emulation.setEmulatedMedia", features=[{"name": "prefers-reduced-motion", "value": "reduce"}])
    b.viewport(*WIDE)
    open_sky(b, base, token)
    # The sky at rest: the bubble a fresh card opens by itself (SKY6, within its minute — the sample's are all fresh)
    # closed, as its ✕ closes it.
    b.js("ACTIONS.skyBubbleClose(); true")
    b.wait("document.getElementById('sky-bubble').hidden")
    b.pump(0.5)
    sky = b.shot("webp", QUALITY)
    shown = b.js(SHOWN)
    # A VM pinned, as a line of To judge pins it: its bubble beside it, what waits on it with its buttons.
    b.js("InfraSkyDraw.pinTo({ a: (_skyModelLast.tiles.find(t => t.name === 'vm-celebrimbor-gondolin') || {}).key }); true")
    b.wait("!document.getElementById('sky-bubble').hidden")
    b.pump(0.8)
    bubble = b.shot("webp", QUALITY)
    shown += b.js(SHOWN)
    b.send("Emulation.setDeviceMetricsOverride", width=PHONE[0], height=PHONE[1], deviceScaleFactor=1, mobile=True)
    b.send("Emulation.setTouchEmulationEnabled", enabled=True)
    b.size = PHONE
    open_sky(b, base, token)
    b.js("mobileTab('infra'); true")
    b.pump(1.0)
    phone = b.shot("webp", QUALITY)
    shown += b.js(SHOWN)
    missing = uncovered(shown)
    if missing:
        said = ", ".join(f"{c} (U+{ord(c):04X})" for c in missing)
        raise SystemExit(f"console_shots_glorfindel: refused — no font of this workstation draws {said}: it would show "
                         "as a box on the public site; install one that does (fonts-symbola covers them) — nothing written")
    return {"sky.webp": sky, "bubble.webp": bubble, "phone.webp": phone}


def manifest(images: dict[str, bytes]) -> dict:
    return {"rendered_by": "scripts/console_shots_glorfindel.py",
            "sample": str(cs.SAMPLE.relative_to(REPO)), "sample_sha256": cs.sha256(cs.SAMPLE),
            "cards": str(CARDS.relative_to(REPO)), "cards_sha256": cs.sha256(CARDS),
            "images": {n: hashlib.sha256(d).hexdigest() for n, d in sorted(images.items())}}


def _render(args, doc: dict, cards: dict, token: str, chromium: str) -> int:
    with tempfile.TemporaryDirectory(prefix="glorfindel-sample-") as tmp:
        work = Path(tmp)
        cs.materialize(doc, work)
        server = browser = None
        try:
            server, port = cs.start_server(work, token, script=Path(__file__))
            browser = cs.Browser(chromium, work / "chrome")
            images = render_shots(browser, f"http://127.0.0.1:{port}", token)
            args.out.mkdir(parents=True, exist_ok=True)
            for name, data in images.items():
                (args.out / name).write_bytes(data)
                flag = "" if len(data) <= cs.MAX_PNG else f"  OVER {cs.MAX_PNG // 1024} KB"
                print(f"{args.out / name}  {len(data) / 1024:.0f} KB{flag}")
            (args.out / cs.MANIFEST).write_text(json.dumps(manifest(images), indent=2) + "\n", encoding="utf-8")
            print(f"page errors (JS, CSP): {len(browser.errors)}")
            for e in browser.errors[:10]:
                print(f"  {e[:200]}")
        finally:
            if browser is not None:
                browser.close()
            cs.stop(server)
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--out", type=Path, default=OUT, help="where the images go")
    ap.add_argument("--chromium")
    ap.add_argument("--check", action="store_true", help="say which tools are here, render nothing")
    ap.add_argument("--serve", type=Path, help=argparse.SUPPRESS)
    ap.add_argument("--port", type=int, default=0, help=argparse.SUPPRESS)
    ap.add_argument("--parent", type=int, help=argparse.SUPPRESS)
    args = ap.parse_args(argv)
    doc = json.loads(cs.SAMPLE.read_text(encoding="utf-8"))
    cards = json.loads(CARDS.read_text(encoding="utf-8"))
    reason = cs.sample_refusal(cs.SAMPLE) or cards_refusal(cards, doc)
    if reason:
        print(f"console_shots_glorfindel: refused — {reason}", file=sys.stderr)
        return 2
    if args.serve:
        return cs.serve(args.serve.resolve(), args.port, args.parent, seed=lambda: (nominal(doc), seed(cards, doc)))
    chromium = cs.find_chromium(args.chromium)
    missing = cs.missing_tools(chromium, None, False)
    broken = cs.chromium_refusal(chromium) if chromium else ""
    if args.check:
        print(f"chromium: {chromium or 'missing'}")
        for m in missing:
            print(f"missing: {m}")
        if broken:
            print(f"broken: {broken}")
        return 3 if missing or broken else 0
    if missing or broken:
        for m in missing + ([broken] if broken else []):
            print(f"console_shots_glorfindel: {m}", file=sys.stderr)
        print("console_shots_glorfindel: nothing rendered; the CI never runs this script", file=sys.stderr)
        return 3
    token = secrets.token_urlsafe(24)
    before = signal.signal(signal.SIGTERM, cs._terminated)
    try:
        return _render(args, doc, cards, token, chromium)
    finally:
        signal.signal(signal.SIGTERM, before)


if __name__ == "__main__":
    sys.exit(main())
