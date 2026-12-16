# SEC14 (P-02): the base image pinned by its digest (the multi-architecture index read on Docker
# Hub on 06/12, Debian 13.8), the tag beside it for the reader: a tag moves, a digest does not. Its security
# updates come by a bump — `docker buildx imagetools inspect python:3.12-slim`, the digest here
# and in the other Dockerfile, in one PR (docs/operations.md, « Les images publiées »). SEC-G (P-06):
# Dependabot proposes that bump every Monday, for both Dockerfiles at once (.github/dependabot.yml), and
# the release gate refuses a release whose packages carry a High or Critical CVE fixed upstream
# (scripts/image_cves.py) — no apt-get upgrade here: the image stays what its digest says, but for
# the three exceptions written and dated below (OSSL1, LIBC2, SHD1), each package at its exact version.
FROM python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016

# OSSL1 (#1784) — the first exception, Jonathan's decision of 06/12. openssl, libssl3t64 and openssl-provider-legacy
# carry seven High CVEs in the base's 3.5.9-1~deb13u1: CVE-2026-84786, CVE-2026-95691, CVE-2026-95692,
# CVE-2026-107494, CVE-2026-107496, CVE-2026-121482 and CVE-2026-124709 (all but CVE-2026-95691 in
# openssl-provider-legacy too); Debian fixed them in 3.5.10-1~deb13u1, from trixie-security, a suite the base
# already reads, and no digest of python:3.12-slim carries the fix yet. This exact version, the three packages
# named: never an apt-get upgrade, never a free version. The base's Debian 13.8 carries the fixes the two
# earlier exceptions installed (ZLIB1's zlib1g +deb13u1, LIBC1's libc6 and libc-bin +deb13u5): their layers
# left with this bump.
# Remove these three packages from the layer as soon as the base digest carries openssl, libssl3t64 and
# openssl-provider-legacy 3.5.10-1~deb13u1 or newer: in the very PR of Dependabot's bump that brings it
# (docs/operations.md, « Les images publiées »). If Debian replaces this version in the suites the base reads,
# apt-get no longer finds it and the build breaks loudly — on purpose: the decision is taken again, never another
# version slipped in unseen. Both Dockerfiles, byte for byte (tests/unit/test_image_cves.py).
# LIBC2 (#1918) — the second exception, Jonathan's decision of 09/12, in the same layer: one layer, each package
# named at its exact version. libc6 and libc-bin carry two High CVEs in the base's 2.41-12+deb13u5:
# CVE-2026-84243 and CVE-2026-136270; Debian fixed them in 2.41-12+deb13u6, from trixie-security, a suite the
# base already reads, and no digest of python:3.12-slim carries the fix yet (the digest of 06/12 is still the
# one served on 09/12). This exact version, both packages named: never an apt-get upgrade, never a free
# version; they bring no other package (apt-get install --dry-run on the base, measured on 09/12).
# Remove libc6 and libc-bin from the layer as soon as the base digest carries them at 2.41-12+deb13u6 or newer:
# in the very PR of Dependabot's bump that brings it (docs/operations.md, « Les images publiées »); the layer
# itself leaves with the last of its exceptions. If Debian replaces this version, apt-get no longer finds it and
# the build breaks loudly — on purpose: the decision is taken again, never another version slipped in unseen.
# Both Dockerfiles, byte for byte (tests/unit/test_image_cves.py).
# SHD1 (#2019) — the third exception, Jonathan's decision of 16/12, in the same layer: one layer, each package
# named at its exact version. passwd and login.defs carry a High CVE in the base's 1:4.17.4-2: CVE-2026-150246;
# Debian fixed it in 1:4.17.5-0+deb13u1 (the epoch 1: included), from trixie-security, a suite the base already
# reads, and no digest of python:3.12-slim carries the fix yet (the digest of 06/12 is still the one served on
# 16/12). This exact version, both packages named: never an apt-get upgrade, never a free version; they bring no
# other package (apt-get install --dry-run on the base, measured on 16/12; login, from another source package,
# stays the base's).
# Remove passwd and login.defs from the layer as soon as the base digest carries them at 1:4.17.5-0+deb13u1 or
# newer: in the very PR of Dependabot's bump that brings it (docs/operations.md, « Les images publiées »); the
# layer itself leaves with the last of its exceptions. If Debian replaces this version, apt-get no longer finds
# it and the build breaks loudly — on purpose: the decision is taken again, never another version slipped in
# unseen. Both Dockerfiles, byte for byte (tests/unit/test_image_cves.py).
RUN apt-get update && \
    apt-get install -y --no-install-recommends openssl=3.5.10-1~deb13u1 libssl3t64=3.5.10-1~deb13u1 openssl-provider-legacy=3.5.10-1~deb13u1 libc6=2.41-12+deb13u6 libc-bin=2.41-12+deb13u6 passwd=1:4.17.5-0+deb13u1 login.defs=1:4.17.5-0+deb13u1 && \
    rm -rf /var/lib/apt/lists/*

WORKDIR /app

# M-3 (#183), HY1: the dependencies come from the lock, every file checked against its hash
# (pip refuses any unpinned or unhashed requirement); the build backend too, so the project
# installs without fetching anything else. litellm is in it: the campaign planner
# (`annatar campaign plan --llm`) needs it. Before the code: a code change keeps this layer.
# Regenerate with `make lock` (docs/operations.md, « Verrou des dépendances »).
COPY requirements/annatar.txt requirements/annatar.txt
RUN pip install --no-cache-dir --require-hashes -r requirements/annatar.txt

COPY pyproject.toml .
COPY annatar/ annatar/
# Gothmog (G0) shares this image: it is the injectors' image on Orodruin (make orodruin-push).
COPY gothmog/ gothmog/
COPY eregion_core/ eregion_core/
# CTR4 (#1604): the experiment schema is applied at the run — Annatar's parser and Gothmog's
# load_fault refuse an experiment without its schema_version, or one the schema refuses, before
# anything reaches the cloud (eregion_core/experiment.py, run_refusals; fails closed without it).
COPY schemas/ schemas/
COPY analysis/ analysis/
COPY scripts/ scripts/
COPY technique_catalog.yaml .
# Eregion's shipped drills (DG-d), where the drill of the week reads its own (DRL1,
# eregion_core/scheduled_drill.py: /app/drills/). Never expectations/: what the watch should see is
# not this image's to read (tests/unit/test_drill_expectations.py reads both Dockerfiles).
COPY drills/ drills/

# R2BS (#841): the pinned control-plane injector tool and its offline provisioning toolchain,
# carried read-only at /opt/stratus/ (the adapter reads them there). `make stratus-build` (the only
# step with network) builds + verifies them into annatar/stratus/staged/ — never committed. In
# CI nothing is staged (only .gitkeep), so the image builds but no control-plane technique runs.
COPY annatar/stratus/staged/ /opt/stratus/

# The campaign planner/synthesizer reads the shared technique catalog at repo root.

# The project alone: its dependencies are all above (--no-deps), nothing resolved here.
RUN pip install --no-cache-dir --no-deps --no-build-isolation -e .

# Run as the host operator's UID/GID (injected by `make build` via `id -u`/`id -g`) so
# state written to the bind-mounted ~/.annatar is owned by the operator, not root. HOME
# stays /root (chowned) so mount targets and shell init-files keep working unchanged.
# Building as root (UID=0) falls back to the historical root image.
ARG UID=1001
ARG GID=1001
RUN groupadd -o -g "$GID" app && \
    useradd -o -u "$UID" -g "$GID" -d /root -s /bin/bash app && \
    chown -R "$UID:$GID" /root /app
ENV HOME=/root
USER app

CMD ["annatar"]
