# SEC-A3d (#1372) — le canal d'audit : /var/log/audit/audit.log, lu par l'agent comme un journal texte.
#
# Pas un script à lui : la suite de scripts/auditd.sh (et de scripts/auditd_write.sh, si les montres de
# WRT1 sont allumées), dans la même extension CustomScript (auditd.tf, local.auditd_script), seulement
# quand `auditd_enabled` et `audit_channel_enabled` sont vrais (terraform.tfvars ; désactivés par
# défaut). Terraform écrit juste avant les lignes AUDIT_CHANNEL_* (audit_channel.tf), tirées du contrat
# (audit_channel.yaml) : le fichier, son groupe de lecture, les fichiers d'identité, leur clé. auditd est
# donc posé, ses règles chargées. Idempotent : relancé, il réécrit les mêmes fichiers.
#
# Pourquoi un canal à part (docs/design/corroboration.md, §2.3) : les lignes d'AUD1 vont à Syslog par
# audisp-syslog, et tout utilisateur local y écrit sous la même étiquette (`logger`). Le fichier
# d'audit, lui, n'est écrit que par auditd, en root (CR7). L'agent le lit comme un journal texte, vers la
# table EregionAudit_CL (la DCR d'audit_channel.tf). Le canal tient contre un utilisateur sans privilège,
# jamais contre root.
#
# Ce qu'il pose :
#   - /etc/audit/rules.d/56-eregion-identity.rules : la surveillance des fichiers d'identité du CIS
#     (`-w <fichier> -p wa -k identity`) ; un fichier dont le dossier manque est sauté, et dit ;
#   - dans /etc/audit/auditd.conf : `log_file` au chemin du contrat, `log_group` au groupe de lecture,
#     `write_logs = yes`, `name_format = NONE` (chaque ligne commence par `type=`, ce que garde la
#     transformation de la DCR) ;
#   - les droits du fichier et de son dossier : root, jamais d'écriture pour le groupe ni les autres ;
#     lisibles par le groupe `adm` (0640 et 0750) ou par root seul (0600 et 0700). Vérifiés à la fin.
#
# Chaque contrôle arrête l'extension et dit ce qu'il a lu (SEC-A3d1, #1392) : le groupe, les droits du
# fichier, ceux du dossier, le compte des montres. Sans `set -e` à lui : le fragment ne compte pas sur
# celui d'auditd.sh, et n'en pose pas un qui changerait les scripts qui le précèdent.
#
# Ce qui reste des hypothèses, à mesurer au banc avec Jonathan (docs/operations.md, « Le canal d'audit au
# banc (SEC-A3d) », l'étape 5 du §5 de la conception : CR7, CR9 à CR12) : que l'agent lise le fichier
# avec ces droits et suive sa rotation par auditd, le délai, le volume.
#
# Le défaire : retirer /etc/audit/rules.d/56-eregion-identity.rules, remettre `log_group = root`, puis
# `augenrules --load` et `service auditd restart` (éteindre le drapeau retire la DCR, la table et leurs
# associations, mais ne défait rien sur la VM, comme pour AUD1).

AUDIT_CHANNEL_RULES=/etc/audit/rules.d/56-eregion-identity.rules
case "$AUDIT_CHANNEL_GROUP" in
  adm)  AUDIT_CHANNEL_FILE_MODE=640; AUDIT_CHANNEL_DIR_MODE=750 ;;
  root) AUDIT_CHANNEL_FILE_MODE=600; AUDIT_CHANNEL_DIR_MODE=700 ;;
  *) echo "SEC-A3d: log group '$AUDIT_CHANNEL_GROUP' refused (adm or root)" >&2; exit 1 ;;
esac
getent group "$AUDIT_CHANNEL_GROUP" > /dev/null \
  || { echo "SEC-A3d: group '$AUDIT_CHANNEL_GROUP' is not on the VM" >&2; exit 1; }

AUDIT_CHANNEL_WATCHED=0
{
  echo "## SEC-A3d (#1372) — Eregion, the bench. Written by infra/terraform/scripts/audit_channel.sh."
  echo "## CIS: the identity files, every write or attribute change, read from audit.log by the agent."
  for f in $AUDIT_CHANNEL_IDENTITY; do
    if [ -d "$(dirname "$f")" ]; then
      echo "-w $f -p wa -k $AUDIT_CHANNEL_KEY"
      AUDIT_CHANNEL_WATCHED=$((AUDIT_CHANNEL_WATCHED + 1))
    else
      echo "SEC-A3d: $(dirname "$f") is not on the VM: $f not watched" >&2
    fi
  done
} > "$AUDIT_CHANNEL_RULES"
chmod 0640 "$AUDIT_CHANNEL_RULES"

# auditd.conf : une clé posée à sa valeur, ou ajoutée.
audit_channel_set() {
  if grep -qE "^[[:space:]]*$1[[:space:]]*=" /etc/audit/auditd.conf; then
    sed -i -E "s|^[[:space:]]*$1[[:space:]]*=.*|$1 = $2|" /etc/audit/auditd.conf
  else
    echo "$1 = $2" >> /etc/audit/auditd.conf
  fi
}
audit_channel_set log_file "$AUDIT_CHANNEL_FILE"
audit_channel_set log_group "$AUDIT_CHANNEL_GROUP"
audit_channel_set write_logs yes
audit_channel_set name_format NONE

AUDIT_CHANNEL_DIR=$(dirname "$AUDIT_CHANNEL_FILE")
mkdir -p "$AUDIT_CHANNEL_DIR"
chown "root:$AUDIT_CHANNEL_GROUP" "$AUDIT_CHANNEL_DIR"
chmod "0$AUDIT_CHANNEL_DIR_MODE" "$AUDIT_CHANNEL_DIR"

augenrules --load
service auditd restart
# auditd rouvre son fichier au démarrage, sous log_group ; le script le pose aussi, pour le fichier déjà là.
for _ in 1 2 3 4 5 6 7 8 9 10; do [ -f "$AUDIT_CHANNEL_FILE" ] && break; sleep 1; done
chown "root:$AUDIT_CHANNEL_GROUP" "$AUDIT_CHANNEL_FILE"
chmod "0$AUDIT_CHANNEL_FILE_MODE" "$AUDIT_CHANNEL_FILE"

# Dit ce qui est posé, puis le vérifie : les droits du fichier et du dossier, les montres chargées.
stat -c '%n %U:%G %a' "$AUDIT_CHANNEL_DIR" "$AUDIT_CHANNEL_FILE"
AUDIT_CHANNEL_RIGHTS=$(stat -c '%U:%G %a' "$AUDIT_CHANNEL_FILE" || true)
[ "$AUDIT_CHANNEL_RIGHTS" = "root:$AUDIT_CHANNEL_GROUP $AUDIT_CHANNEL_FILE_MODE" ] \
  || { echo "SEC-A3d: $AUDIT_CHANNEL_FILE is '$AUDIT_CHANNEL_RIGHTS', not 'root:$AUDIT_CHANNEL_GROUP $AUDIT_CHANNEL_FILE_MODE'" >&2; exit 1; }
AUDIT_CHANNEL_RIGHTS=$(stat -c '%U:%G %a' "$AUDIT_CHANNEL_DIR" || true)
[ "$AUDIT_CHANNEL_RIGHTS" = "root:$AUDIT_CHANNEL_GROUP $AUDIT_CHANNEL_DIR_MODE" ] \
  || { echo "SEC-A3d: $AUDIT_CHANNEL_DIR is '$AUDIT_CHANNEL_RIGHTS', not 'root:$AUDIT_CHANNEL_GROUP $AUDIT_CHANNEL_DIR_MODE'" >&2; exit 1; }
auditctl -l | grep -E -- "-k $AUDIT_CHANNEL_KEY\$" || true
AUDIT_CHANNEL_LOADED=$(auditctl -l | grep -cE -- "-k $AUDIT_CHANNEL_KEY\$" || true)
[ "$AUDIT_CHANNEL_LOADED" = "$AUDIT_CHANNEL_WATCHED" ] \
  || { echo "SEC-A3d: ${AUDIT_CHANNEL_LOADED:-no} identity watches loaded, $AUDIT_CHANNEL_WATCHED written" >&2; exit 1; }
