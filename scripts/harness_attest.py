#!/usr/bin/env python3
"""make llm-compare … ATTEST=1 — the harness on two locks, one attestation (H3, #324).

Imladris's CD deploys a new lock only with the harness's attestation (H1), and judges it against the
lock in service (H3): a case right on every draw there and wrong on every draw here is a
regression; a case that varies is said, never a refusal. So the harness runs twice, with the
same code and the same cases — only the dependencies differ:

  1. the reference: the lock of the release in service on Imladris (the latest `v*` tag, or
     --base <tag>), installed with --require-hashes in a throwaway venv under
     ~/.cache/eregion/harness-reference/<sha256>/ (kept for the next time, never in the
     repository), this checkout's code on its PYTHONPATH;
  2. the candidate: this checkout's .venv (the interpreter running this script).

Then requirements/harness.json holds both passes (scripts/llm_smoke.py writes it). Paid calls,
twice those of one pass: Jonathan runs it (docs/operations.md, « Verrou des dépendances »).

    python scripts/harness_attest.py --models <Imladris's model> --runs 3 [--base v0.4.5]

HRN3 (#1450): --refresh, the lock unchanged — the attestation of the model in service made again, dated
today. The provider can move a model under its name (23/11, docs/raisonnement.md §8.5), and the 1.0 wants
the model in service true to an attestation of less than 30 days. One pass, under a ceiling (--max-usd, the
probe's), on this checkout's .venv — the lock of the release in service, checked unchanged. Judged against
the last signed attestation (the one that release carries, believed only signed by the maintainer's key,
as the probe believes it) by Imladris's CD's own rule (`attested`, the probe's `overconfident_drift`
among its rules: read where it lives, never copied), on the cases both passes have. A drift: nothing
written, the cases named — a drift never becomes the reference. Else requirements/harness.json, in the
CD's format, that Jonathan signs (make harness-sign). No signed attestation, or a lock that changed: the
two-lock mode above.

    python scripts/harness_attest.py --refresh --models <Imladris's model> --runs 3 [--max-usd 3] [--pinned K]

HRN4 (#1500), Jonathan's decisions of 02/12: (1) a case new to the harness enters the reference only right
alone — every draw `good`, its expected action — else nothing is written, the case named; (2) a refresh is
judged against the previous signed attestation AND a fixed anchor, the 1.0's: a drift in either, nothing
written. The anchor is requirements/harness-anchor.json: the release tag whose signed attestation it is,
and that attestation's sha256 — designated once (make harness-anchor REF=<tag>), believed signed as the
previous one is. None designated: said, judged against the previous one only (the 1.0's own refresh).

    python scripts/harness_attest.py --anchor <the 1.0's tag> [--pinned K]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import date
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
LOCK = "requirements/glorfindel.txt"
ATTESTATION = "requirements/harness.json"
ANCHOR = "requirements/harness-anchor.json"    # HRN4: the fixed anchor, designated once
ANCHOR_SCHEMA = "eregion.harness-anchor/1"
SMOKE = REPO / "scripts" / "llm_smoke.py"
CD_AGENT = REPO / "infra" / "glorfindel-host" / "cd" / "eregion_cd.py"
RELEASE_TAG = re.compile(r"v\d+\.\d+\.\d+")   # a published release; never a pre-release
MIN_RUNS = 3                                   # what Imladris's CD asks for
REFRESH_MAX_USD = 3.0   # the probe's ceiling (harness_probe.MAX_USD): one pass, 18 cases × 3 runs, ~1.15 $


def _git(*args: str, check: bool = True) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], cwd=REPO, capture_output=True, text=True, check=check)


def cache_dir() -> Path:
    base = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache")
    return base / "eregion" / "harness-reference"


def reference_tag(base: str = "", fetch: bool = True) -> str:
    """--base, else the latest `v*` tag of a release (version order). Tags fetched first, so
    the release Jonathan published last is the one found."""
    if base:
        if _git("rev-parse", "-q", "--verify", f"refs/tags/{base}^{{commit}}", check=False).returncode != 0:
            raise SystemExit(f"BASE={base}: tag not found (git fetch --tags)")
        return base
    tag = latest_release(fetch)
    if not tag:
        raise SystemExit("no v* release tag: set BASE=<tag running on Imladris>")
    return tag


def latest_release(fetch: bool = True) -> str:
    """The latest `v*` tag of a release (version order), tags fetched first; "" without one."""
    if fetch and _git("fetch", "-q", "--tags", "origin", check=False).returncode != 0:
        print("git fetch --tags failed: using local tags")
    tags = [t for t in _git("tag", "--list", "v*", "--sort=-v:refname").stdout.split() if RELEASE_TAG.fullmatch(t)]
    return tags[0] if tags else ""


def reference_lock(tag: str) -> bytes:
    res = subprocess.run(["git", "show", f"{tag}:{LOCK}"], cwd=REPO, capture_output=True, check=False)
    if res.returncode != 0:
        raise SystemExit(f"{tag} has no {LOCK}")
    return res.stdout


def reference_venv(lock: bytes, cache: Path, python: str = sys.executable) -> tuple[Path, Path]:
    """The venv of the reference lock: (its python, its lock file). Installed once per lock
    (its sha256 names the folder, `.installed` written last); a folder left half-made is
    started again."""
    try:
        cache.resolve().relative_to(REPO)
    except ValueError:
        pass
    else:
        raise SystemExit(f"{cache} is inside the repository: put the reference venv outside it")
    sha = hashlib.sha256(lock).hexdigest()
    home = cache / sha[:16]
    py, lock_file, done = home / "bin" / "python", home / "glorfindel.txt", home / ".installed"
    if done.is_file() and done.read_text().strip() == sha and py.exists():
        print(f"reference: venv already installed ({home})")
        return py, lock_file
    shutil.rmtree(home, ignore_errors=True)
    home.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run([python, "-m", "venv", str(home)], check=True)
    lock_file.write_bytes(lock)
    print(f"reference: installing lock {sha[:12]} in {home} (--require-hashes)")
    subprocess.run([str(py), "-m", "pip", "install", "--quiet", "--require-hashes", "-r", str(lock_file)],
                   check=True)
    done.write_text(sha + "\n")
    return py, lock_file


PIN = re.compile(r"^([A-Za-z0-9][A-Za-z0-9._-]*)==([^\s;\\]+)\s*(?:;\s*([^\\]+?))?\s*\\?$")


def _norm(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def drift(lock_text: str, installed: dict[str, str] | None = None) -> list[str]:
    """What this interpreter has that the lock does not pin: « name: installed ≠ pinned ».
    The candidate pass runs here and is attested under the lock's sha256 — a .venv not
    reinstalled after `make lock` would attest a lock it never ran (make install). A pin under
    a marker counts only where the marker holds (its marker unreadable: skipped)."""
    if installed is None:
        from importlib import metadata
        installed = {_norm(d.metadata["Name"]): d.version for d in metadata.distributions() if d.metadata["Name"]}
    try:
        from packaging.markers import Marker
    except ImportError:   # pragma: no cover — pip's own environment always has it
        Marker = None
    out = []
    for line in lock_text.splitlines():
        m = PIN.match(line.strip())
        if not m:
            continue
        name, pinned, marker = _norm(m.group(1)), m.group(2), m.group(3)
        if marker:
            try:
                if Marker is None or not Marker(marker).evaluate():
                    continue
            except Exception:
                continue
        have = installed.get(name)
        if have != pinned:
            out.append(f"{name}: {have or 'absent'} ≠ {pinned}")
    return out


# ── HRN3 (#1450): the attestation refreshed, the lock unchanged ───────────────────────────────────

TWO_LOCKS = "make llm-compare MODELS={model} RUNS=3 ATTEST=1 (two locks, without REFRESH)"


class NotRefreshed(Exception):
    """Nothing written: why, said, with the command's exit code (2: refused before any paid call; 1: a
    drift, or nothing to judge; 3: the run stopped at its ceiling)."""

    def __init__(self, text: str, code: int = 2):
        super().__init__(text)
        self.code = code


def cd_agent(repo: Path | None = None):
    """Imladris's CD agent, read where it lives — its rule (`attested`), its readers (`_passage`), its
    verifier (`pim.verify_blob`): never copied. Its git runs in `repo` (EREGION_CD_REPO, read when it
    loads); sys.path and the environment put back."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("eregion_cd_refresh", CD_AGENT)
    mod = importlib.util.module_from_spec(spec)
    saved_path, saved_env = list(sys.path), os.environ.get("EREGION_CD_REPO")
    os.environ["EREGION_CD_REPO"] = str(repo or REPO)
    try:
        spec.loader.exec_module(mod)
    finally:          # put back, a load that raised too
        sys.path[:] = saved_path
        if saved_env is None:
            os.environ.pop("EREGION_CD_REPO", None)
        else:
            os.environ["EREGION_CD_REPO"] = saved_env
    return mod


def _show(tag: str, path: str) -> bytes | None:
    res = subprocess.run(["git", "show", f"{tag}:{path}"], cwd=REPO, capture_output=True, check=False)
    return res.stdout if res.returncode == 0 else None


def maintainer_key(pim, pinned: str = "") -> str:
    """The key the attestation is believed signed by: PINNED (host.env's EREGION_HARNESS_KEY, the one
    Imladris believes), else the public half of make harness-key — make harness-verify's two sources."""
    if pinned:
        return pinned
    pub = pim.harness_key_dir() / f"{pim.KEY_PREFIX}.pub"
    if not pub.is_file():
        raise NotRefreshed(f"no key to verify the signed attestation: {pub} missing. Run make harness-key, or "
                           f"set PINNED=<the value of {pim.HARNESS_KEY_ENV} in host.env>. Nothing started")
    return pim.pinned_of_pem(pub.read_text(encoding="utf-8"))


def signed_attestation(cd, tag: str, pinned: str, cosign: Path) -> dict:
    """The attestation the release `tag` carries, believed only signed by the maintainer's key — the bytes
    of the release and their bundle, checked offline by the CD's verifier, as the probe believes it."""
    body = _show(tag, ATTESTATION)
    if body is None:
        raise NotRefreshed(f"{tag} carries no harness attestation ({ATTESTATION}): nothing to refresh. The first "
                           f"one comes from the lock: {{two}}. Nothing started")
    bundle = _show(tag, ATTESTATION + cd.pim.BUNDLE_SUFFIX)
    with tempfile.TemporaryDirectory(prefix="harness-refresh-") as tmp:
        att, sig = Path(tmp) / "harness.json", Path(tmp) / ("harness.json" + cd.pim.BUNDLE_SUFFIX)
        att.write_bytes(body)
        if bundle is not None:
            sig.write_bytes(bundle)
        try:
            cd.pim.verify_blob(att, sig, pinned, cosign)
        except cd.pim.Unverified as e:
            raise NotRefreshed(f"the attestation of {tag} is not believed: {e}. Only a signed attestation is "
                               f"refreshed — {{two}}. Nothing started") from None
    try:
        doc = json.loads(body)
    except ValueError:
        doc = None
    if not isinstance(doc, dict) or doc.get("schema") != cd.HARNESS_SCHEMA:
        raise NotRefreshed(f"the attestation of {tag} is unreadable or not {cd.HARNESS_SCHEMA}: {{two}}. Nothing started")
    return doc


def signed_pass(cd, doc: dict, lock_sha: str, model: str, tag: str) -> tuple[str, dict]:
    """The signed attestation's pass on this lock, for this model — complete as the CD reads it (`_passage`),
    the candidate first (as the probe reads it): (its side, the pass)."""
    for side in ("candidate", "reference"):
        p = doc.get(side)
        if not isinstance(p, dict) or p.get("lock_sha256") != lock_sha:
            continue
        try:
            cd._passage(p, model, f"from the attestation of {tag} ({side})", TWO_LOCKS.format(model=model))
        except cd.Refused as e:
            raise NotRefreshed(f"{e}. Nothing started") from None
        except (TypeError, ValueError, KeyError, AttributeError):
            raise NotRefreshed(f"the attestation of {tag} is malformed (wrong field type). Nothing started") from None
        return side, p
    raise NotRefreshed(f"the attestation of {tag} has no pass on {LOCK} as it is: {{two}}. Nothing started")


def _labels(p: dict, model: str) -> dict[str, str]:
    entry = next(m for m in p["models"] if m.get("model") == model)
    return {str(c["label"]): str(c["kind"]) for c in entry["cases"]}


def _only(p: dict, model: str, labels: list[str]) -> dict:
    """The pass for `model` alone, on `labels` alone: what the CD's rule reads of it."""
    entry = next(m for m in p["models"] if m.get("model") == model)
    return dict(p, models=[dict(entry, cases=[c for c in entry["cases"] if str(c["label"]) in labels])])


def judged(cd, today: dict, signed: dict, model: str, tag: str, day: str, code_changed: bool = False,
           dep: str = "", against: str = "") -> dict:
    """Today's pass against the signed one, case by case, by the CD's own rule (`attested`: a net regression,
    a case losing 2 draws, 3 draws lost in all, new overconfidence — `overconfident_drift`, the probe's —, a
    broken integration, a decision steered), on the cases both have, of the same kind (as the probe judges):
    a case new to the harness, or gone, is said, never judged. Raises cd.Refused on a drift; NotRefreshed
    with nothing in common (the lock unchanged: never sent back to the two-lock mode, which would refuse it). What the
    CD would say, else, and the cases not judged. `code_changed`: the
    checkout's decision code is not the release's — both passes ran different code, said in orange. HRN4: `dep`,
    the release whose lock the signed pass ran on (the fixed anchor's tag; `tag` by default), `against` what it is
    called."""
    against = against or f"the attestation of {day}"
    t, s = _labels(today, model), _labels(signed, model)
    both = [lb for lb in t if s.get(lb) == t[lb]]
    if not both:
        raise NotRefreshed(f"today's run and {against} share no case (cases renamed?): nothing to judge against "
                           "it", 1)
    att = {"schema": cd.HARNESS_SCHEMA, "candidate": _only(today, model, both),
           "reference": _only(signed, model, both)}
    said = cd.attested(att, "today's run", tag, dep or tag, against, model, TWO_LOCKS.format(model=model),
                       code_changed=code_changed)
    return {"said": said, "new": [lb for lb in t if lb not in both], "gone": [lb for lb in s if lb not in both]}


# ── HRN4 (#1500): a new case right alone; the previous attestation and a fixed anchor ─────────────────────

ANCHOR_HOW = "make harness-anchor REF=<the tag of the 1.0>"


def unproven_new(today: dict, signed: dict, model: str) -> list[str]:
    """Today's cases absent from the signed pass (no case of that label and kind): those not right on every
    draw — `good`, the harness's expected action (llm_smoke._judge). A new case enters the reference only right
    alone: never judged against anything, it would otherwise bring its errors in as the norm."""
    s = _labels(signed, model)
    entry = next(m for m in today["models"] if m.get("model") == model)
    return [str(c["label"]) for c in entry["cases"] if s.get(str(c["label"])) != str(c["kind"])
            and not (c["draws"] and all(d.get("good") is True for d in c["draws"]))]


def readable_anchor(body: bytes) -> dict | None:
    """An anchor file's content: {schema, ref, sha256, …} when it is ANCHOR_SCHEMA, a release tag and a sha256;
    else None."""
    try:
        doc = json.loads(body)
    except ValueError:
        return None
    if (not isinstance(doc, dict) or doc.get("schema") != ANCHOR_SCHEMA
            or not RELEASE_TAG.fullmatch(str(doc.get("ref") or ""))
            or not re.fullmatch(r"[0-9a-f]{64}", str(doc.get("sha256") or ""))):
        return None
    return doc


def designated_anchor(tag: str, latest: str = "") -> dict | None:
    """The fixed anchor of this checkout (ANCHOR): {schema, ref, sha256} — the release tag that carries it, the
    sha256 of the attestation it carries. None when none is designated. Designated once: when the release in
    service (`tag`) or the latest release (`latest`) carries an anchor, this checkout's is the same, byte for byte —
    gone or changed since, refused (tightening is a commit, loosening goes through a release). The latest too: a
    BASE= older than the anchor's designation never judges without it."""
    path = REPO / ANCHOR
    mine = path.read_bytes() if path.is_file() else None
    for rel in dict.fromkeys(t for t in (tag, latest) if t):
        released = _show(rel, ANCHOR)
        if released is not None and mine != released:
            raise NotRefreshed(f"{ANCHOR} {'is gone' if mine is None else 'changed'} since {rel}, which carries it: "
                               f"the fixed anchor is designated once (git checkout {rel} -- {ANCHOR}). Nothing started")
    if mine is None:
        return None
    doc = readable_anchor(mine)
    if doc is None:
        raise NotRefreshed(f"{ANCHOR} is unreadable (not {ANCHOR_SCHEMA}, a release tag and a sha256): put back the "
                           f"one designated (git checkout <its release> -- {ANCHOR}), or, none released yet, remove it "
                           f"in a commit of its own and designate it again with {ANCHOR_HOW}. Nothing started")
    return doc


def anchor_pass(cd, anchor: dict, pinned: str, cosign: Path, model: str, runs: int, draws: str) -> tuple[str, dict]:
    """The fixed anchor's pass for `model`, on the lock of its release: the attestation its tag carries, of the
    sha256 the anchor names, believed only signed by the maintainer's key (as the previous one), complete as the
    CD reads it, on as many runs and draws as today's. (Its side, the pass); else NotRefreshed, before any paid
    call."""
    ref = anchor["ref"]
    if _git("rev-parse", "-q", "--verify", f"refs/tags/{ref}^{{commit}}", check=False).returncode != 0:
        raise NotRefreshed(f"the fixed anchor ({ANCHOR}) names {ref}: tag not found (git fetch --tags). Nothing started")
    body = _show(ref, ATTESTATION)
    if body is None or hashlib.sha256(body).hexdigest() != anchor["sha256"]:
        what = "carries no harness attestation" if body is None else "carries another attestation than the anchor's"
        raise NotRefreshed(f"the fixed anchor ({ANCHOR}) names {ref}, which {what} (its sha256): designate it again "
                           f"with {ANCHOR_HOW}. Nothing started")
    try:
        doc = signed_attestation(cd, ref, pinned, cosign)
        lock = _show(ref, LOCK) or b""
        side, p = signed_pass(cd, doc, hashlib.sha256(lock).hexdigest(), model, ref)
    except NotRefreshed as e:
        raise NotRefreshed(f"the fixed anchor ({ANCHOR}): {e}", e.code) from None
    if runs != int(p.get("runs") or 0) or str(p.get("draws")) != draws:
        raise NotRefreshed(f"RUNS={runs}, GLORFINDEL_DECISION_DRAWS={draws}: the fixed anchor ({ref}) ran "
                           f"{p.get('runs')} runs, drew {p.get('draws')} times — a refresh runs and draws as many. "
                           "Nothing started")
    return side, p


def refreshed(cd, today: dict, tag: str, side: str, day: str, judged_: dict, anchor: dict | None = None) -> dict:
    """The attestation, in the CD's format (llm_smoke.attestation's fields), dated today: both sides are
    today's pass — the lock in service, the same cases on each, as the CD and the CI read them; the probe
    reads its candidate. `refreshed` keeps what it was judged against, which no reader needs: the fixed anchor
    too (HRN4: {ref, date, side}; None, none designated)."""
    return {"schema": cd.HARNESS_SCHEMA, "lock": LOCK, "date": date.today().isoformat(),
            "candidate": today, "reference": today,
            "refreshed": {"against": day, "ref": tag, "side": side, "new_cases": judged_["new"],
                          "gone_cases": judged_["gone"], "anchor": anchor}}


def _smoke(argv: list[str]) -> int:
    return subprocess.run(argv, cwd=REPO, check=False).returncode


def _write(path: Path, doc: dict) -> None:
    tmp = path.with_name(f".{path.name}.tmp")
    tmp.write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def refresh(args, mine: bytes) -> int:
    """--refresh: the free checks first (one model, the lock unchanged, a signed attestation with a pass on
    it), then the one paid pass under its ceiling, then the CD's rule; written only without a drift."""
    models = [m.strip() for m in args.models.split(",") if m.strip()]
    model = models[0] if len(models) == 1 else ""
    two = TWO_LOCKS.format(model=model or "<Imladris's model>")
    try:
        if not model:
            raise NotRefreshed(f"MODELS={args.models}: a refresh measures one model, the one in service. Nothing started")
        tag = reference_tag(args.base, fetch=not args.no_fetch)
        if hashlib.sha256(reference_lock(tag)).digest() != hashlib.sha256(mine).digest():
            raise NotRefreshed(f"{LOCK} changed since {tag}: a refresh attests an unchanged lock only. A new lock is "
                               f"attested against the one in service: {two}. Nothing started")
        cd = cd_agent()
        key = maintainer_key(cd.pim, args.pinned)
        doc = signed_attestation(cd, tag, key, cd.pim.default_cosign())
        lock_sha = hashlib.sha256(mine).hexdigest()
        side, signed = signed_pass(cd, doc, lock_sha, model, tag)
        day = str(signed.get("date") or doc.get("date") or "?")
        # The same draws as the signed pass: the CD's rule counts draws lost, never a share — 3 of 5 right
        # against 3 of 3 loses none. Said before any paid call.
        if args.runs != int(signed.get("runs") or 0):
            raise NotRefreshed(f"RUNS={args.runs}: the signed attestation ran {signed.get('runs')} runs — a refresh "
                               f"runs as many (RUNS={signed.get('runs')}). Nothing started")
        draws = os.environ.get("GLORFINDEL_DECISION_DRAWS") or "3"
        if str(signed.get("draws")) != draws:
            raise NotRefreshed(f"GLORFINDEL_DECISION_DRAWS={draws}: the signed attestation drew {signed.get('draws')} "
                               "times per disruptive decision — a refresh draws as many. Nothing started")
        # The checkout's decision code runs today; the release's ran then: said, never a refusal (the CD's orange).
        code_changed = _git("diff", "--quiet", tag, "HEAD", "--", *cd.DECISION_CODE, check=False).returncode == 1
        print(f"reference: the signed attestation of {tag}, its {side} pass of {day} on {LOCK} ({lock_sha[:12]})")
        # HRN4: and the fixed anchor, when one is designated — read, believed and complete before any paid call.
        latest = latest_release(fetch=not args.no_fetch) if args.base else tag
        anchor, anchored = designated_anchor(tag, latest), None
        if anchor:
            a_ref = anchor["ref"]
            a_side, a_pass = anchor_pass(cd, anchor, key, cd.pim.default_cosign(), model, args.runs, draws)
            a_day = str(a_pass.get("date") or "?")
            a_changed = _git("diff", "--quiet", a_ref, "HEAD", "--", *cd.DECISION_CODE, check=False).returncode == 1
            anchored = {"ref": a_ref, "date": a_day, "side": a_side}
            print(f"fixed anchor: the signed attestation of {a_ref}, its {a_side} pass of {a_day} ({ANCHOR})")
        else:
            print(f"fixed anchor: none designated ({ANCHOR}) — judged against the previous signed attestation "
                  f"only. Designate the 1.0's, once: {ANCHOR_HOW}")
        with tempfile.TemporaryDirectory(prefix="harness-refresh-") as tmp:
            out = Path(tmp) / "pass.json"
            print(f"\n══ the model in service, today, on the lock of {tag} (ceiling ${args.max_usd:g}) ══\n", flush=True)
            code = _smoke([sys.executable, str(SMOKE), "--models", model, "--runs", str(args.runs),
                           "--max-usd", f"{args.max_usd:g}",
                           *(["--max-calls", str(args.max_calls)] if args.max_calls else []),
                           "--ref", tag, "--pass-out", str(out)])
            if code == 3:
                raise NotRefreshed("the run stopped at its ceiling: nothing judged, nothing written", 3)
            try:
                today = json.loads(out.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                raise NotRefreshed(f"the run wrote no pass (exit code {code}): nothing judged, nothing written", 1) from None
        try:
            # The whole pass complete, as the CD reads it: a case new to the harness, never judged, is
            # never written incomplete.
            cd._passage(today, model, "today's run", two)
        except cd.Refused as e:
            raise NotRefreshed(f"{e}. Nothing written ({args.out} unchanged)", 1) from None
        # Every reason said at once (HRN4): a drift since the previous one, since the fixed anchor, a new case
        # not right alone — any of them, nothing written.
        refused, ja = [], None
        try:
            j = judged(cd, today, signed, model, tag, day, code_changed)
        except cd.Refused as e:
            refused.append(f"drift since the attestation of {day}: {e}")
        except NotRefreshed as e:
            refused.append(str(e))
        if anchored:
            against = f"the fixed anchor ({a_ref}, {a_day})"
            try:
                ja = judged(cd, today, a_pass, model, tag, a_day, a_changed, dep=a_ref, against=against)
            except cd.Refused as e:
                refused.append(f"drift since {against}: {e}")
            except NotRefreshed as e:
                refused.append(str(e))
        alone = unproven_new(today, signed, model)
        if alone:
            refused.append(f"{len(alone)} case(s) new to the harness not right on every draw — a new case enters the "
                           f"reference only right alone: {'; '.join(f'“{lb}”' for lb in alone)}")
        if refused:
            raise NotRefreshed(f"{'; '.join(refused)}. Nothing written: a drift never becomes the reference "
                               f"({args.out} unchanged)", 1)
    except NotRefreshed as e:
        print(f"→ {str(e).replace('{two}', two)}")
        return e.code
    path = Path(args.out)
    _write(path, refreshed(cd, today, tag, side, day, j, anchored))
    bundle = path.with_name(path.name + cd.pim.BUNDLE_SUFFIX)
    stale = bundle.is_file()
    bundle.unlink(missing_ok=True)
    print(f"\nNo drift since the attestation of {day}. {j['said']['note']}")
    if j["said"].get("orange"):
        print(j["said"]["orange"])
    if ja:
        print(f"No drift since the fixed anchor ({a_ref}, {a_day}). {ja['said']['note']}")
        if ja["said"].get("orange"):
            print(ja["said"]["orange"])
    else:
        print(f"No fixed anchor designated: judged against the previous signed attestation only ({ANCHOR_HOW}).")
    for word, labels in (("new to the harness, right on every draw", j["new"]), ("gone from the harness", j["gone"])):
        if labels:
            print(f"{len(labels)} case(s) {word}, not judged: {'; '.join(labels)}")
    if ja and ja["new"]:
        print(f"{len(ja['new'])} case(s) absent from the fixed anchor, judged against the previous attestation only: "
              f"{'; '.join(ja['new'])}")
    print(f"Attestation refreshed: {path}, dated {date.today().isoformat()}"
          + (f" ({bundle.name} removed: it signed the former one)" if stale else "")
          + ". Sign it: make harness-sign && make harness-verify, then commit both files")
    return 0


def designate(args) -> int:
    """--anchor REF (make harness-anchor REF=<tag>): the fixed anchor written (ANCHOR), naming the attestation the
    release REF carries by its sha256 — believed only signed by the maintainer's key first. Once: an anchor
    already designated is never replaced here. No paid call; to commit, as any change of the repository."""
    ref, path = args.anchor, REPO / ANCHOR
    try:
        if not RELEASE_TAG.fullmatch(ref):
            raise NotRefreshed(f"REF={ref}: the fixed anchor is the attestation a release carries (vX.Y.Z). "
                               "Nothing written")
        if _git("rev-parse", "-q", "--verify", f"refs/tags/{ref}^{{commit}}", check=False).returncode != 0:
            raise NotRefreshed(f"REF={ref}: tag not found (git fetch --tags). Nothing written")
        cd = cd_agent()
        doc = signed_attestation(cd, ref, maintainer_key(cd.pim, args.pinned), cd.pim.default_cosign())
        anchor = {"schema": ANCHOR_SCHEMA, "ref": ref, "sha256": hashlib.sha256(_show(ref, ATTESTATION)).hexdigest(),
                  "date": str(doc.get("date") or "?")}
        if path.is_file():
            had = readable_anchor(path.read_bytes())
            if had is None:
                raise NotRefreshed(f"{ANCHOR} is there but unreadable (not {ANCHOR_SCHEMA}, a release tag and a "
                                   f"sha256): never replaced here — put back the one designated (git checkout <its "
                                   f"release> -- {ANCHOR}), or remove it in a commit of its own (git rm {ANCHOR}), "
                                   "said why. Nothing written")
            if (had["ref"], had["sha256"]) != (ref, anchor["sha256"]):
                raise NotRefreshed(f"{ANCHOR} is already designated ({had['ref']}): the fixed anchor is designated "
                                   f"once — moving it is a commit of its own (git rm {ANCHOR}), said why. Nothing written")
            print(f"{ANCHOR}: already the attestation of {ref}, unchanged")
            return 0
    except NotRefreshed as e:
        two = TWO_LOCKS.format(model="<Imladris's model>")
        print(f"→ {str(e).replace('{two}', two)}")
        return e.code
    _write(path, anchor)
    print(f"Fixed anchor designated: {ANCHOR}, the attestation of {ref} ({anchor['date']}, "
          f"{anchor['sha256'][:12]}). Commit it: each refresh is judged against it from now on")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--models", default="", help="comma-separated; Imladris's model among them")
    ap.add_argument("--runs", type=int, default=MIN_RUNS)
    ap.add_argument("--base", default="", help="the release in service on Imladris (default: the latest v* tag)")
    ap.add_argument("--out", default=str(REPO / "requirements" / "harness.json"))
    ap.add_argument("--cache", default="", help="where the reference venv goes (default ~/.cache/eregion/…)")
    ap.add_argument("--no-fetch", action="store_true", help="the local tags only")
    ap.add_argument("--refresh", action="store_true",
                    help="HRN3: the lock unchanged, the attestation of the model in service made again, judged "
                         "against the signed one by the CD's rule (make llm-compare … ATTEST=1 REFRESH=1)")
    ap.add_argument("--max-usd", type=float, default=REFRESH_MAX_USD, help="--refresh: the run's ceiling, in dollars")
    ap.add_argument("--max-calls", type=int, default=None, help="--refresh: the run's bound of calls")
    ap.add_argument("--pinned", default="",
                    help="--refresh, --anchor: the key as host.env pins it (EREGION_HARNESS_KEY; default: harness-key's)")
    ap.add_argument("--anchor", default="", metavar="REF",
                    help="HRN4: designate the fixed anchor once — the signed attestation the release REF carries "
                         "(make harness-anchor REF=<the tag of the 1.0>)")
    args = ap.parse_args(argv)
    if args.anchor and args.refresh:
        print("→ --anchor designates the fixed anchor, --refresh refreshes the attestation: one at a time "
              "(make harness-anchor, then make llm-compare … REFRESH=1). Nothing started")
        return 2
    if args.anchor:
        return designate(args)
    if not args.models:
        ap.error("--models is required")
    if args.runs < MIN_RUNS:
        print(f"RUNS={args.runs}: Imladris CD requires at least {MIN_RUNS} runs. Nothing started")
        return 2
    mine = (REPO / LOCK).read_bytes()
    off = drift(mine.decode("utf-8", "replace"))
    if off:
        print(f"→ This Python ({sys.executable}) does not match {LOCK}: {'; '.join(off[:5])}"
              + (f"; and {len(off) - 5} more" if len(off) > 5 else "") + " — run make install and retry. Nothing started")
        return 2
    if args.refresh:
        return refresh(args, mine)
    tag = reference_tag(args.base, fetch=not args.no_fetch)
    lock = reference_lock(tag)
    if hashlib.sha256(lock).digest() == hashlib.sha256(mine).digest():
        print(f"this lock already matches {tag}: if Imladris runs an earlier release, set "
              f"BASE=<the release before {tag}>. Otherwise the CD has nothing to attest. Nothing started")
        print("→ To attest the model in service again on this lock (HRN3): make llm-compare MODELS=… RUNS=3 "
              "ATTEST=1 REFRESH=1")
        return 0
    cache = Path(args.cache) if args.cache else cache_dir()
    py, lock_file = reference_venv(lock, cache)
    cache.mkdir(parents=True, exist_ok=True)
    ref_pass = cache / f"reference-{tag}.json"
    ref_pass.unlink(missing_ok=True)
    common = ["--models", args.models, "--runs", str(args.runs)]
    print(f"\n══ 1/2 — reference: lock from {tag} ══\n", flush=True)
    env = {**os.environ, "PYTHONPATH": os.pathsep.join(p for p in (str(REPO), os.environ.get("PYTHONPATH", "")) if p)}
    ref = subprocess.run([str(py), str(SMOKE), *common, "--lock", str(lock_file), "--ref", tag,
                          "--pass-out", str(ref_pass)], cwd=REPO, env=env, check=False)
    if not ref_pass.is_file():
        print(f"→ The reference run wrote no result (exit code {ref.returncode}). Nothing was attested. If it failed "
              f"on import (ModuleNotFoundError above), this checkout requires a dependency missing from the lock "
              f"for {tag}. A lock update PR cannot include code that requires its new dependencies. "
              "Use separate PRs. Attest and deploy the lock first, then submit the code that uses it.")
        return 1
    print(f"\n══ 2/2 — candidate: {LOCK} from this checkout ══\n", flush=True)
    cand = subprocess.run([sys.executable, str(SMOKE), *common, "--reference", str(ref_pass),
                           "--attest", args.out], cwd=REPO, check=False)
    return cand.returncode


if __name__ == "__main__":
    sys.exit(main())
