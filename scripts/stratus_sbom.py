#!/usr/bin/env python3
"""stratus_sbom — what the control-plane injector's chain carries, said and judged on the
operator's workstation, before its image leaves it (SBM1, #1982; docs/design/stratus-cible.md,
« La provenance du binaire »).

  python3 scripts/stratus_sbom.py prove [--staged DIR]
        after `make stratus-build` staged the chain (scripts/stratus_build.py): the pinned syft
        (scripts/published_image.py) writes its SBOM, the pinned grype (scripts/image_cves.py)
        updates its database in a step of its own then scans it; both proofs are written beside the
        staging, so the image carries them at /opt/stratus/. Exit 1 when the scan refuses, 2 when
        it does not read.
  python3 scripts/stratus_sbom.py gate [--staged DIR]
        before `make orodruin-push-dev` builds the image that carries the staging: exit 1 unless an
        accepted scan, fresh (MAX_SCAN_AGE), naming the Stratus binary and the sha256 of every file
        staged today, every acceptance it relied on still running, sits beside it. A staging with
        nothing in it (no Stratus) is not checked: nothing goes in.

The rule (Jonathan's decision of 17/12): only the binary we build (`stratus`, its Go standard
library and its modules) refuses, on a vulnerability rated High or Critical fixed upstream (a fixed
version published) — fixed by moving the pin. Terraform 1.3.10 and the providers are HashiCorp's,
pinned by the Stratus source (SPN1): each of their vulnerabilities is counted and the most serious
named, in the build's output and the dated report, never a refusal. A scan that does not read, a
match whose binary is not said or is no pinned piece, an SBOM without the binary we build, refuses.
The judgment of a match (known severities, an unknown one never taken for a mild one, what « fixed »
means) is the release gate's (image_cves.readings), not a copy — its limit too: a vulnerability the
database rates « Unknown » never refuses, even fixed upstream.

The dated acceptance (Jonathan's third decision, 17/12): annatar/stratus/accepted-vulnerabilities.json,
reviewed as code, may accept a serious vulnerability of the Stratus binary alone — one id, in one
package at one version, bound to the binary's sha256 in the PIN, for MAX_ACCEPTANCE at most. An
accepted one is listed apart with its expiry, never silent; an expired one refuses, said; a file that
does not read (an entry malformed, longer than MAX_ACCEPTANCE, bound to another binary) refuses.

Local only (17/12): nothing here runs in CI. The subprocess runner, the clock and the tools' paths
are injected: the tests write fake syft and grype outputs, no network, no real tool. Standard
library only.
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
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import image_cves as ic  # noqa: E402  (scripts/ is not a package)
import stratus_build as sb  # noqa: E402

SBOM_NAME = "stratus-sbom.spdx.json"
SCAN_NAME = "stratus-scan.json"
KEEP = ".gitkeep"
# A scan is fresh for at most this long after it was made (the Orchestra's choice, 17/12): seven
# days exactly still passes, one second more refuses. The database moves every day; a week bounds
# what a scan may have missed without making the operator rescan before every push.
MAX_SCAN_AGE = timedelta(days=7)
# The binary we build, where grype says it is in the tree scanned: the only one that refuses.
OURS = "/stratus"
# What the staging holds besides the binary (scripts/stratus_build.py); anything else refuses.
TERRAFORM, TERRAFORM_SUM, TERRAFORMRC = "home/terraform", "home/terraform.sha256", "terraformrc"
MIRROR = "plugin-cache/registry.terraform.io/hashicorp"
# The reviewed acceptances, and how long one may run (Jonathan's decision of 17/12): thirty days from
# the day it was accepted, after which the pin moves or a reviewed PR renews it.
ACCEPTED = sb.REPO / "annatar" / "stratus" / "accepted-vulnerabilities.json"
MAX_ACCEPTANCE = timedelta(days=30)
ACCEPT_FIELDS = ("id", "package", "version", "binary_sha256", "reason", "accepted_on", "expires")
_DAY = re.compile(r"^\d{4}-\d{2}-\d{2}$")
# Order in which the matches of the chain are named (an unknown severity is never put below a
# known mild one).
RANK = {"critical": 0, "high": 1, "unknown": 2, "medium": 3, "low": 4, "negligible": 5}
_COMMIT = re.compile(r"^#\s+commit\s*:\s*([0-9a-f]{40})\b", re.M)
_TF_ZIP = re.compile(r"^terraform_([^_]+)_linux_amd64\.zip$")
_PROVIDER_ZIP = re.compile(r"^terraform-provider-([a-z0-9]+)_([^_]+)_linux_amd64\.zip$")


class Refused(Exception):
    """The staging cannot be proven (a file not the pinned one, nothing staged)."""


def _sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _day(text: str) -> datetime:
    """A day written YYYY-MM-DD, as its first second in UTC; anything else is not one (ValueError)."""
    if not _DAY.match(text):
        raise ValueError(f"{text[:20]!r} is not a day written YYYY-MM-DD")
    return datetime.fromisoformat(text).replace(tzinfo=timezone.utc)


def _utc(ts: str) -> datetime:
    """An ISO-8601 time; a time without its zone is not one (ValueError)."""
    t = datetime.fromisoformat(ts.replace("Z", "+00:00"))
    if t.tzinfo is None:
        raise ValueError("a time without its zone")
    return t.astimezone(timezone.utc)


def staged_files(staged: Path) -> dict[str, str]:
    """``{relative path: sha256}`` of everything staged, the scan report and .gitkeep aside: what
    the image takes (annatar/Dockerfile copies the staging whole), the SBOM included."""
    out: dict[str, str] = {}
    if not staged.is_dir():
        return out
    for p in sorted(staged.rglob("*")):
        rel = p.relative_to(staged).as_posix()
        if p.is_file() and rel not in (SCAN_NAME, KEEP):
            out[rel] = _sha(p)
    return out


def inventory(staged: Path, pin: Path = sb.PIN) -> list[dict]:
    """What the staging carries, each piece checked against the PIN: the binary we build (its sha),
    Terraform (the binary against the sha recorded beside it at build, from the archive verified
    against the PIN) and every provider archive of the mirror (its sha). Refused otherwise."""
    sums = sb.pinned_checksums(pin)
    m = _COMMIT.search(pin.read_text(encoding="utf-8"))
    expected = {"stratus", TERRAFORM, TERRAFORM_SUM, TERRAFORMRC}
    for rel in staged_files(staged):
        pm = _PROVIDER_ZIP.match(Path(rel).name)
        provider = pm and rel == f"{MIRROR}/{pm.group(1)}/{Path(rel).name}"
        if rel not in expected and rel != SBOM_NAME and not provider:
            raise Refused(f"{rel} is not a piece of the chain stratus_build stages: refused, nothing scanned")
    binary = staged / "stratus"
    if not binary.is_file():
        raise Refused(f"no Stratus binary in {staged}: run make stratus-build first")
    if _sha(binary) != sums.get("stratus"):
        raise Refused("the staged Stratus binary is not the one pinned in annatar/stratus/PIN")
    commit = m.group(1) if m else "NOASSERTION"
    out = [{"name": "stratus-red-team", "version": commit, "sha256": sums["stratus"],
            "file": "stratus", "supplier": "Organization: DataDog (built from source by Eregion)",
            "download": f"git+https://github.com/DataDog/stratus-red-team@{commit}"}]
    tf = staged / TERRAFORM
    recorded = staged / TERRAFORM_SUM
    zips = [n for n in sums if _TF_ZIP.match(n)]
    if tf.is_file():
        if len(zips) != 1:
            raise Refused("annatar/stratus/PIN names no single Terraform archive")
        said = recorded.read_text(encoding="utf-8").split()[:1] if recorded.is_file() else []
        if said != [_sha(tf)]:
            raise Refused("the staged Terraform does not match the sha256 recorded beside it")
        ver = _TF_ZIP.match(zips[0]).group(1)
        out.append({"name": "terraform", "version": ver, "sha256": sums[zips[0]], "file": TERRAFORM,
                    "supplier": "Organization: HashiCorp", "archive": zips[0],
                    "download": f"https://releases.hashicorp.com/terraform/{ver}/{zips[0]}"})
    for z in sorted(staged.glob(f"{MIRROR}/*/*.zip")):
        pm = _PROVIDER_ZIP.match(z.name)
        if not pm or sums.get(z.name) != _sha(z):
            raise Refused(f"{z.relative_to(staged)} is not an archive pinned in annatar/stratus/PIN")
        ptype, ver = pm.groups()
        out.append({"name": f"terraform-provider-{ptype}", "version": ver, "sha256": sums[z.name],
                    "file": z.relative_to(staged).as_posix(), "supplier": "Organization: HashiCorp",
                    "archive": z.name,
                    "download": f"https://releases.hashicorp.com/terraform-provider-{ptype}/{ver}/{z.name}"})
    return out


def scan_tree(staged: Path, tree: Path) -> None:
    """The tree syft and grype read: the staging as the image takes it, each provider archive
    unpacked where it sits (grype does not open a zip), the proofs aside. A member that is not a
    plain name refuses."""
    for p in sorted(staged.rglob("*")):
        rel = p.relative_to(staged)
        if not p.is_file() or rel.as_posix() in (SCAN_NAME, SBOM_NAME, KEEP):
            continue
        if p.suffix == ".zip":
            dest = tree / rel.with_suffix("")
            dest.mkdir(parents=True, exist_ok=True)
            with zipfile.ZipFile(p) as z:
                for info in z.infolist():
                    name = info.filename
                    if not name or "/" in name or "\\" in name or name in (".", ".."):
                        raise Refused(f"{rel}: member {name[:60]!r} is not a plain file name")
                    (dest / name).write_bytes(z.read(info))
            continue
        (tree / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(p, tree / rel)


def sbom(raw: dict, pieces: list[dict]) -> dict:
    """syft's SPDX document, plus one package per pinned piece: its version and its sha256 from
    annatar/stratus/PIN (the archive's for Terraform and the providers), where it comes from."""
    doc = dict(raw)
    doc["name"] = "eregion-annatar /opt/stratus"
    pkgs = list(doc.get("packages") or [])
    rels = list(doc.get("relationships") or [])
    for p in pieces:
        spdx_id = "SPDXRef-Package-eregion-pinned-" + re.sub(r"[^A-Za-z0-9.-]", "-", p["name"])
        pkgs.append({
            "name": p["name"], "SPDXID": spdx_id, "versionInfo": p["version"], "supplier": p["supplier"],
            "downloadLocation": p["download"], "filesAnalyzed": False,
            "packageFileName": p.get("archive") or p["file"],
            "checksums": [{"algorithm": "SHA256", "checksumValue": p["sha256"]}],
            "licenseConcluded": "NOASSERTION", "licenseDeclared": "NOASSERTION", "copyrightText": "NOASSERTION",
            "comment": f"pinned in annatar/stratus/PIN, verified; staged at /opt/stratus/{p['file']}"})
        rels.append({"spdxElementId": "SPDXRef-DOCUMENT", "relatedSpdxElement": spdx_id,
                     "relationshipType": "DESCRIBES"})
    doc["packages"], doc["relationships"] = pkgs, rels
    return doc


def acceptances(path: Path, binary_sha: str, now: datetime) -> dict[tuple, dict]:
    """The reviewed acceptances, ``{(id, package, version): entry}``; none when the file is absent.
    Unreadable when the file is not one: an entry without each field (and nothing more), a day not
    written YYYY-MM-DD, an acceptance dated after the day of ``now`` (a day ahead would carry the
    window of MAX_ACCEPTANCE past its bound), an expiry not after the acceptance or more than
    MAX_ACCEPTANCE after it, an entry bound to another binary than the one pinned (moving the pin
    drops every acceptance), a vulnerability accepted twice."""
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise ic.Unreadable(f"{path.name} does not read ({type(e).__name__})") from None
    entries = data.get("accepted") if isinstance(data, dict) and set(data) <= {"about", "accepted"} else None
    if not isinstance(entries, list):
        raise ic.Unreadable(f"{path.name}: no list \"accepted\"")
    out: dict[tuple, dict] = {}
    for e in entries:
        if (not isinstance(e, dict) or set(e) != set(ACCEPT_FIELDS)
                or not all(isinstance(e[k], str) and e[k].strip() for k in ACCEPT_FIELDS)):
            raise ic.Unreadable(f"{path.name}: an entry without exactly {', '.join(ACCEPT_FIELDS)}")
        if e["binary_sha256"] != binary_sha:
            raise ic.Unreadable(f"{path.name}: {e['id'][:40]} is bound to another Stratus binary than the "
                                "pinned one — moving the pin drops it")
        try:
            span = _day(e["expires"]) - _day(e["accepted_on"])
        except ValueError as err:
            raise ic.Unreadable(f"{path.name}: {e['id'][:40]}: {err}") from None
        if _day(e["accepted_on"]) > now:
            raise ic.Unreadable(f"{path.name}: {e['id'][:40]} is accepted on {e['accepted_on'][:10]}, a day "
                                "still to come")
        if not timedelta(0) < span <= MAX_ACCEPTANCE:
            raise ic.Unreadable(f"{path.name}: {e['id'][:40]} runs {span.days} days: at most "
                                f"{MAX_ACCEPTANCE.days}, after the day it was accepted")
        key = (e["id"], e["package"], e["version"])
        if key in out:
            raise ic.Unreadable(f"{path.name}: {e['id'][:40]} accepted twice")
        out[key] = e
    return out


def pieces_paths(pieces: list[dict]) -> tuple[set[str], tuple[str, ...]]:
    """Where each piece of the chain sits in the tree scanned: Terraform's binary, and the directory
    each provider archive is unpacked into. The binary we build is not among them."""
    exact = {"/" + p["file"] for p in pieces if p["name"] == "terraform"}
    dirs = tuple("/" + p["file"].removesuffix(".zip") + "/" for p in pieces if p.get("archive")
                 and p["name"].startswith("terraform-provider-"))
    return exact, dirs


def _whose(path: str, chain: tuple[set[str], tuple[str, ...]]) -> str:
    """« ours » for the binary we build, « chain » for a pinned piece of Terraform's; any other path
    is unreadable — never taken for the chain's, where nothing refuses."""
    if path == OURS:
        return "ours"
    if path in chain[0] or path.startswith(chain[1]):
        return "chain"
    raise ic.Unreadable(f"a match in {path[:80]}, no piece of the chain: whose binary is unknown")


def sbom_places_ours(raw: dict) -> None:
    """Unreadable unless syft's SBOM places at least one package in the binary we build: an SBOM
    that does not see it says nothing of what refuses."""
    packages = raw.get("packages") if isinstance(raw, dict) else None
    for p in packages if isinstance(packages, list) else []:
        if isinstance(p, dict) and str(p.get("sourceInfo") or "").rsplit(": ", 1)[-1].strip() == OURS:
            return
    raise ic.Unreadable(f"syft's SBOM places no package in {OURS}: the binary we build is not seen")


def judge(report: dict, pieces: list[dict] | None = None, accepted: dict | None = None,
          now: datetime | None = None) -> dict:
    """``{"refused", "accepted", "chain", "ours_others", "grype_version", "db_built"}`` from grype's
    report on the tree. Refused: a serious match (image_cves.readings) in the binary we build, unless
    a running acceptance names it (then listed apart; an expired one refuses, said). The chain: every
    match in a pinned piece of Terraform's, said and never a refusal. Unreadable when the report is
    not one: no matches, a match whose binary is not said or is no pinned piece, no database date."""
    chain_at = pieces_paths(pieces or [])
    accepted, now = accepted or {}, now or datetime.now(timezone.utc)
    if not isinstance(report, dict) or not isinstance(report.get("matches"), list):
        raise ic.Unreadable("no list of matches: not a grype report")
    desc = report.get("descriptor") if isinstance(report.get("descriptor"), dict) else {}
    db = desc.get("db") if isinstance(desc.get("db"), dict) else {}
    status = db.get("status") if isinstance(db.get("status"), dict) else db
    built = str(status.get("built") or "")
    try:
        _utc(built)
    except ValueError:
        raise ic.Unreadable("no date for grype's database: what the scan knew is unknown") from None
    refused, taken, chain, ours_others, seen = [], [], [], [], set()
    for r in ic.readings(report["matches"]):
        locs = r["artifact"].get("locations")
        paths = [str(loc.get("path") or "") for loc in locs if isinstance(loc, dict)] if isinstance(locs, list) else []
        if not paths or not all(paths):
            raise ic.Unreadable(f"{r['id']} in {r['package']}: no binary said, ours or the chain's")
        ours = "ours" in {_whose(p, chain_at) for p in paths}
        entry = {k: r[k] for k in ("id", "severity", "package", "version", "fixed")}
        entry["binary"] = OURS if ours else sorted(paths)[0]
        if (entry["binary"],) + r["key"] in seen:
            continue
        seen.add((entry["binary"],) + r["key"])
        acc = accepted.get(r["key"]) if ours and r["serious"] else None
        if acc and now < _day(acc["expires"]):
            taken.append({**entry, **{k: acc[k] for k in ("accepted_on", "expires", "reason")}})
        elif acc:
            refused.append({**entry, "acceptance_expired": acc["expires"]})
        elif ours and r["serious"]:
            refused.append(entry)
        elif ours:
            ours_others.append(entry)
        else:
            chain.append(entry)
    for found in (refused, taken, chain, ours_others):
        found.sort(key=lambda e: (RANK.get(e["severity"].lower(), 2), e["binary"], e["id"], e["package"]))
    return {"refused": refused, "accepted": taken, "chain": chain, "ours_others": ours_others,
            "grype_version": str(desc.get("version") or ""), "db_built": built}


def _run(argv: list[str], env: dict) -> int:
    return subprocess.run(argv, env=env, check=False).returncode


def prove(staged: Path = sb.STAGED, *, syft: Path, grype: Path, runner=_run, pin: Path = sb.PIN,
          accepted: Path = ACCEPTED, now: datetime | None = None) -> int:
    """The SBOM and the dated scan of the staging, written beside it. The previous proofs go first:
    a scan that fails leaves none, never an older one."""
    for name in (SCAN_NAME, SBOM_NAME):
        (staged / name).unlink(missing_ok=True)
    at = (now or datetime.now(timezone.utc)).astimezone(timezone.utc).replace(microsecond=0)
    try:
        pieces = inventory(staged, pin)
        taken = acceptances(accepted, pieces[0]["sha256"], at)
    except (Refused, OSError, ic.Unreadable) as e:
        print(f"✗ {e} — no SBOM, no scan", file=sys.stderr)
        return 1
    env = {**os.environ, "GRYPE_CHECK_FOR_APP_UPDATE": "false", "SYFT_CHECK_FOR_APP_UPDATE": "false"}
    if runner([str(grype), "db", "update"], env) != 0:
        print("✗ grype could not update its database — no scan", file=sys.stderr)
        return 2
    env["GRYPE_DB_AUTO_UPDATE"] = "false"
    with tempfile.TemporaryDirectory(prefix="stratus-scan-") as tmp:
        tree, raw_sbom, raw_scan = Path(tmp) / "tree", Path(tmp) / "sbom.json", Path(tmp) / "scan.json"
        tree.mkdir()
        try:
            scan_tree(staged, tree)
        except (Refused, OSError, zipfile.BadZipFile) as e:
            print(f"✗ {e} — no SBOM, no scan", file=sys.stderr)
            return 1
        if runner([str(syft), "scan", f"dir:{tree}", "-q", "-o", f"spdx-json={raw_sbom}"], env) != 0:
            print("✗ syft failed — no SBOM, no scan", file=sys.stderr)
            return 2
        if runner([str(grype), f"dir:{tree}", "-q", "-o", "json", "--file", str(raw_scan)], env) != 0:
            print("✗ grype failed — no scan", file=sys.stderr)
            return 2
        try:
            raw = json.loads(raw_sbom.read_text(encoding="utf-8"))
            sbom_places_ours(raw)
            doc = sbom(raw, pieces)
            verdict = judge(json.loads(raw_scan.read_text(encoding="utf-8")), pieces, taken, at)
        except (OSError, ValueError, ic.Unreadable) as e:
            print(f"✗ the SBOM or the scan does not read ({e}) — the image will not carry this staging",
                  file=sys.stderr)
            return 2
    (staged / SBOM_NAME).write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8")
    report = {
        "generated_at": at.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "grype_version": verdict["grype_version"],
        "db_built": verdict["db_built"],
        "db_age_hours": round((at - _utc(verdict["db_built"])).total_seconds() / 3600, 1),
        "max_scan_age_days": MAX_SCAN_AGE.days,
        "files": staged_files(staged),
        "pinned": [{k: p[k] for k in ("name", "version", "sha256", "file")} for p in pieces],
        "verdict": "refused" if verdict["refused"] else "accepted",
        "refused": verdict["refused"],
        "accepted": verdict["accepted"],
        "ours_other": {"count": len(verdict["ours_others"]), "all": verdict["ours_others"]},
        "chain": {"count": len(verdict["chain"]), "all": verdict["chain"]},
    }
    (staged / SCAN_NAME).write_text(json.dumps(report, indent=1) + "\n", encoding="utf-8")
    print(summary(report))
    return 1 if verdict["refused"] else 0


def summary(report: dict) -> str:
    lines = [f"Stratus chain scanned {report['generated_at']} by grype {report['grype_version']} "
             f"(database built {report['db_built']}, {report['db_age_hours']} h old)"]
    chain = report["chain"]
    lines.append(f"Terraform and the providers (HashiCorp's, pinned by the Stratus source; listed, never a "
                 f"refusal): {chain['count']} vulnerabilities")
    for e in chain["all"][:ic.SAID]:
        lines.append(f"  {e['severity']:<8} {e['id']:<22} {e['package']} {e['version']} "
                     f"(fixed in {e['fixed'] or '-'}) in {Path(e['binary']).name}")
    if chain["count"] > ic.SAID:
        lines.append(f"  … and {chain['count'] - ic.SAID} more, in {SCAN_NAME}")
    if report["refused"]:
        lines.append(f"✗ the Stratus binary we build carries {len(report['refused'])} vulnerability(ies) rated "
                     "High or Critical, fixed upstream: refused, the image will not carry it")
        for e in report["refused"]:
            expired = f" — its acceptance expired on {e['acceptance_expired']}" if e.get("acceptance_expired") else ""
            lines.append(f"  {e['severity']:<8} {e['id']:<22} {e['package']} {e['version']} "
                         f"(fixed in {e['fixed']}){expired}")
        lines.append("  Move the pin: a Stratus Red Team release whose go.mod or Go toolchain carries the fix "
                     "(annatar/stratus/PIN says how to move it), then make stratus-build again; or renew "
                     f"an expired acceptance by a reviewed PR ({ACCEPTED.name}).")
    else:
        but = f", but the {len(report['accepted'])} accepted below" if report["accepted"] else ""
        lines.append(f"✓ the Stratus binary we build: no High or Critical vulnerability fixed upstream{but} "
                     f"({report['ours_other']['count']} other match(es), said in {SCAN_NAME})")
    for e in report["accepted"]:
        lines.append(f"  ! accepted until {e['expires']} ({ACCEPTED.name}, since {e['accepted_on']}): "
                     f"{e['severity']} {e['id']} {e['package']} {e['version']} (fixed in {e['fixed']})")
    return "\n".join(lines)


def gate(staged: Path = sb.STAGED, *, now: datetime | None = None) -> int:
    """0 when the image may carry the staging: nothing staged, or an accepted scan, fresh, naming
    the sha256 of every file staged (the SBOM among them). 1 otherwise, said."""
    present = staged_files(staged)
    report_path = staged / SCAN_NAME
    if not present and not report_path.exists():
        print("no Stratus staged: nothing to check, the image carries none")
        return 0
    redo = " — run make stratus-build, nothing is built"
    if not report_path.is_file():
        print(f"✗ Stratus is staged without a scan ({SCAN_NAME}){redo}", file=sys.stderr)
        return 1
    try:
        report = json.loads(report_path.read_text(encoding="utf-8"))
        at = _utc(str(report["generated_at"]))
        files, verdict, taken = report["files"], report["verdict"], report["accepted"]
        if not isinstance(files, dict) or not isinstance(taken, list):
            raise ValueError("files")
        ends = [_day(str(e["expires"])) for e in taken]
    except (OSError, ValueError, KeyError, TypeError) as e:
        print(f"✗ the Stratus scan does not read ({type(e).__name__}){redo}", file=sys.stderr)
        return 1
    if verdict != "accepted":
        print(f"✗ the Stratus scan refused this staging (verdict {str(verdict)[:20]!r}){redo}", file=sys.stderr)
        return 1
    age = (now or datetime.now(timezone.utc)) - at
    if age > MAX_SCAN_AGE or age < timedelta(0):
        print(f"✗ the Stratus scan dates from {report['generated_at']}: more than {MAX_SCAN_AGE.days} days "
              f"ago, or ahead of this clock{redo}", file=sys.stderr)
        return 1
    if "stratus" not in files:
        print(f"✗ the Stratus scan does not name the binary we build{redo}", file=sys.stderr)
        return 1
    lapsed = [e["id"] for e, end in zip(taken, ends) if (now or datetime.now(timezone.utc)) >= end]
    if lapsed:
        print(f"✗ the scan relied on an acceptance that has expired ({', '.join(map(str, lapsed[:5]))}): "
              f"renew it by a reviewed PR ({ACCEPTED.name}) or move the pin{redo}", file=sys.stderr)
        return 1
    if SBOM_NAME not in present:
        print(f"✗ Stratus is staged without its SBOM ({SBOM_NAME}){redo}", file=sys.stderr)
        return 1
    if files != present:
        changed = sorted(set(files) ^ set(present) | {k for k in files if present.get(k) not in (None, files[k])})
        print(f"✗ the staging is not the one scanned ({', '.join(changed[:5])}){redo}", file=sys.stderr)
        return 1
    said = "".join(f"\n  ! {e['id']} accepted until {e['expires']}" for e in taken)
    print(f"✓ Stratus staging scanned {report['generated_at']}, accepted, every file the one scanned{said}")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="stratus_sbom.py")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("prove", "gate"):
        sub.add_parser(name).add_argument("--staged", type=Path, default=sb.STAGED)
    a = ap.parse_args(argv)
    if a.cmd == "gate":
        return gate(a.staged)
    import published_image  # the installer of the pinned syft (R-14); only prove needs it
    with tempfile.TemporaryDirectory(prefix="stratus-tools-") as tools:
        syft, grype = Path(tools) / "syft", Path(tools) / "grype"
        if published_image.install_syft(syft) != 0 or ic.install(grype) != 0:
            print("✗ syft or grype not installed — no SBOM, no scan", file=sys.stderr)
            return 2
        return prove(a.staged, syft=syft, grype=grype)


if __name__ == "__main__":
    sys.exit(main())
