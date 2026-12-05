#!/bin/bash
# install.sh — on Imladris, with sudo: the CD's systemd units (H1, #244), the model's probe's (HRN2,
# #1079), and the cut of the network notoken from the VM's token point (IR1cj, #1502). Run by `make
# imladris-cd-install`, after the agent's files are copied to ~/.eregion-cd/.
#
#   sudo bash ~/.eregion-cd/install.sh            install (or update) the units; the CD's and the probe's
#                                                 timers stay as they were — disabled at the first
#                                                 installation: make imladris-cd-check, then make
#                                                 imladris-cd-enable; make imladris-probe-check, then make
#                                                 imladris-probe-enable. The notoken cut is laid at once,
#                                                 enabled at the host's start, its timer on, its proof read
#   sudo bash ~/.eregion-cd/install.sh --remove   stop and remove the CD's and the probe's units
#                                                 (~/.eregion-cd stays); the notoken cut stays, said
set -euo pipefail

die() { echo "✗ $*" >&2; exit 1; }
[ "$(id -u)" = 0 ] || die "run with sudo"
USER_NAME="${SUDO_USER:-}"
[ -n "$USER_NAME" ] && [ "$USER_NAME" != root ] || die "run with sudo from the Imladris account (SUDO_USER is missing)"
USER_HOME=$(getent passwd "$USER_NAME" | cut -d: -f6)
SRC="$USER_HOME/.eregion-cd"
UNITS=/etc/systemd/system
# IR1cj: the copy systemd runs as root — root's, never the one in ~/.eregion-cd, which the VM's user can write.
NOTOKEN=/usr/local/libexec/eregion-notoken.sh

if [ "${1:-}" = "--remove" ]; then
  systemctl disable --now eregion-cd.timer 2>/dev/null || true
  systemctl disable --now harness-probe.timer 2>/dev/null || true
  rm -f "$UNITS/eregion-cd.service" "$UNITS/eregion-cd.timer" "$UNITS/harness-probe.service" "$UNITS/harness-probe.timer"
  systemctl daemon-reload
  echo "✓ CD and probe units removed ($SRC remains)"
  # IR1cj: never removed with the CD — identity may still be there; the cut goes only by hand, identity gone.
  echo "  the notoken cut stays (eregion-notoken.service and .timer, $NOTOKEN): identity's network keeps no token point"
  exit 0
fi

for f in eregion_cd.py deploy.sh notify_discord.py chat_text.py published_image.py cosign \
         eregion-cd.service eregion-cd.timer harness_probe.py harness-probe.service harness-probe.timer \
         notoken.sh eregion-notoken.service eregion-notoken.timer; do
  [ -f "$SRC/$f" ] || die "$SRC/$f is missing: make imladris-cd-install copies it"
done
# CI3: the CD verifies each release's image with this cosign, pinned by its sha256.
sudo -u "$USER_NAME" python3 "$SRC/published_image.py" install-cosign "$SRC/cosign" >/dev/null \
  || die "$SRC/cosign is not the pinned cosign (published_image.py, COSIGN_SHA256)"
command -v python3 >/dev/null || die "python3 is missing"
id -nG "$USER_NAME" | grep -qw docker || die "$USER_NAME is not in the docker group"
for unit in eregion-cd harness-probe; do
  sed -e "s|@USER@|$USER_NAME|g" -e "s|@HOME@|$USER_HOME|g" "$SRC/$unit.service" > "$UNITS/$unit.service"
  cp "$SRC/$unit.timer" "$UNITS/$unit.timer"
  chmod 644 "$UNITS/$unit.service" "$UNITS/$unit.timer"
done
systemctl daemon-reload
state=$(systemctl is-enabled eregion-cd.timer 2>/dev/null || true)
probe=$(systemctl is-enabled harness-probe.timer 2>/dev/null || true)
echo "✓ CD units installed for $USER_NAME (timer: ${state:-disabled})"
[ "$state" = enabled ] || echo "  next: make imladris-cd-check (dry run), then make imladris-cd-enable"
echo "✓ model probe units installed (timer: ${probe:-disabled})"
[ "$probe" = enabled ] || echo "  next: make imladris-probe-check (free), then make imladris-probe-enable (~\$1.15 per week)"
# IR1cj (#1502): the network notoken (172.30.251.0/24, identity's) cut from the VM's token point by a
# DOCKER-USER rule, laid now, at every start of the host after Docker, and every minute by its timer; then its
# proof read (notoken.sh check). A failure stops the installation: identity's start refuses without it.
install -D -o root -g root -m 0755 "$SRC/notoken.sh" "$NOTOKEN"
for unit in eregion-notoken.service eregion-notoken.timer; do
  install -o root -g root -m 0644 "$SRC/$unit" "$UNITS/$unit"
done
systemctl daemon-reload
systemctl enable eregion-notoken.service >/dev/null 2>&1 || die "eregion-notoken.service could not be enabled"
systemctl enable --now eregion-notoken.timer >/dev/null 2>&1 || die "eregion-notoken.timer could not be enabled"
systemctl start eregion-notoken.service || die "the notoken cut could not be laid: journalctl -u eregion-notoken"
"$NOTOKEN" check || die "the notoken cut is not seen laid after its start"
echo "✓ notoken cut from the token point (eregion-notoken: at the host's start, then every minute)"
