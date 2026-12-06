"""TOT1 (#685, Jonathan's decisions of 10/11 and 06/12): the operator's one-time code for a restore from a
button — its secret drawn on the workstation, shown there once, placed beside the restore executor, which
alone checks the codes (glorfindel/restore_code.py). The console and the bot never see it.

  python scripts/restore_code.py --guard-only
      the guard alone: never in a code session (EREGION_AGENT_SESSION, a lot's worktree —
      bench_shared.session_refusal): a session never draws nor sees the secret.
  python scripts/restore_code.py draw [--label imladris]
      the guard; a terminal to talk to (/dev/tty), and a standard output that is NOT one (a pipe, to
      ``python -m glorfindel.restore_code place``: the document never on the screen). Then:
        1. the secret drawn (``secrets``, 160 bits), shown ONCE on the terminal: a QR code by the system's
           ``qrencode`` when it is there (the URI on its standard input, never in its arguments: ``ps``
           would show it), else the ``otpauth://`` URI;
        2. the code the app now shows, typed back — three tries; never typed right: nothing is placed, the
           secret before still holds (a rotation never leaves the operator without a working app);
        3. the screen cleared (its scrollback too, where the terminal allows), then the document written on
           the standard output, for ``place``.
      Never in an argument, a file of the workstation, a log, Discord: the secret goes from this process to the
      placer's standard input, through the pinned SSH for Imladris (make imladris-restore-code).

Rotation or loss: the same target. The new secret replaces the old one at once beside the executor, its register
(the codes taken, the locks) with it.
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

_HERE = Path(__file__).resolve().parent
for _p in (str(_HERE.parent), str(_HERE)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import bench_shared as bs  # noqa: E402
from glorfindel import restore_code as rc  # noqa: E402

NEVER = "never draws nor sees the restore's one-time secret. The operator runs it"
ISSUER = "Eregion"
TRIES = 3
CLEAR = "\033[2J\033[3J\033[H"      # the screen, its scrollback (where the terminal allows), the cursor home


def guard(env=None, cwd=None, here=None) -> str:
    return bs.session_refusal(env, cwd, here, never=NEVER)


def show(uri: str, tty, *, qrencode: str | None = None, run=subprocess.run) -> str:
    """The URI shown once on the terminal: a QR code by ``qrencode`` (the URI on its standard input), else the URI
    itself. Says which."""
    tool = shutil.which("qrencode") if qrencode is None else qrencode
    if tool:
        tty.write("Scan this QR code with your authenticator app (shown once):\n")
        tty.flush()
        try:
            done = run([tool, "-t", "ANSIUTF8"], input=uri.encode("ascii"), stdout=tty, check=False)
        except OSError:
            done = None
        if done is not None and done.returncode == 0:
            return "qr"
        tty.write("qrencode did not draw it: the URI instead.\n")
    tty.write("Add this URI to your authenticator app (shown once; qrencode not found):\n" if not tool else "")
    tty.write(f"\n  {uri}\n\n")
    tty.flush()
    return "uri"


def draw(tty, out, *, label: str = "", ask=None, clock=time.time, qrencode: str | None = None,
         run=subprocess.run) -> int:
    """Draw, show once, confirm by a code typed back, then write the document on ``out`` — 0; else 1, nothing
    written (the secret before still holds)."""
    key, doc = rc.new_secret()
    account = f"restore ({label})" if label else "restore"
    show(rc.otpauth_uri(key, issuer=ISSUER, account=account), tty, qrencode=qrencode, run=run)
    ask = ask or (lambda prompt: _ask(tty, prompt))
    for left in range(TRIES, 0, -1):
        typed = ask(f"The {rc.DIGITS}-digit code your app shows now ({left} {'try' if left == 1 else 'tries'}): ")
        if rc.matched_step(key, typed.strip(), clock()) is not None:
            break
        tty.write("✗ Not the code of this secret now.\n")
    else:
        tty.write(f"{CLEAR}✗ No code of the new secret typed back: nothing is placed, the secret before still "
                  "holds. Remove the entry from your app, then run the target again.\n")
        tty.flush()
        return 1
    tty.write(CLEAR)
    tty.write(f"✓ Your app holds the secret {doc['id']}: placing it beside the restore executor…\n")
    tty.flush()
    out.write(json.dumps(doc, sort_keys=True))
    out.flush()
    return 0


def _ask(tty, prompt: str) -> str:
    tty.write(prompt)
    tty.flush()
    with open("/dev/tty", encoding="utf-8") as f:
        return f.readline()


def main(argv: list[str] | None = None, *, env=None, stdout=None, open_tty=None) -> int:
    ap = argparse.ArgumentParser(prog="restore_code.py", description=__doc__.split("\n\n")[0])
    ap.add_argument("--guard-only", action="store_true")
    ap.add_argument("command", nargs="?", choices=["draw"])
    ap.add_argument("--label", default="", help="a word for the app's entry (imladris, local)")
    args = ap.parse_args(argv)
    why = guard(env)
    if why:
        print(f"✗ {why}: nothing is drawn.", file=sys.stderr)
        return 1
    if args.guard_only:
        return 0
    if args.command != "draw":
        ap.print_usage(sys.stderr)
        return 2
    if not all(ch.isalnum() or ch in "-_." for ch in args.label) or len(args.label) > 32:
        print("✗ --label: letters, digits, dash, underscore, dot, 32 at most: nothing is drawn.", file=sys.stderr)
        return 2
    out = sys.stdout if stdout is None else stdout
    if out.isatty():
        print("✗ The standard output is a terminal: the secret's document would show there. Through make "
              "restore-code or make imladris-restore-code, which pipe it to its placer: nothing is drawn.",
              file=sys.stderr)
        return 1
    try:
        tty = (open_tty or (lambda: open("/dev/tty", "w", encoding="utf-8")))()
    except OSError:
        print("✗ No terminal to show the secret on and read the code back (/dev/tty): run it from your own "
              "terminal. Nothing is drawn.", file=sys.stderr)
        return 1
    with tty:
        return draw(tty, out, label=args.label)


if __name__ == "__main__":
    raise SystemExit(main())
