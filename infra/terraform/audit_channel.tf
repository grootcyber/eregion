# Le canal d'audit au banc (SEC-A3d, #1372 ; docs/design/corroboration.md, §2.3, canal A, Q1).
#
# AUD1 envoie les lignes d'auditd à Syslog par audisp-syslog : tout utilisateur local y écrit sous la même
# étiquette (`logger`), elles ne corroborent rien. Le fichier /var/log/audit/audit.log, lui, n'est écrit que
# par auditd, en root (CR7). Ce fichier pose sa collecte : l'agent Azure Monitor le lit comme un journal
# texte, vers une table à lui, EregionAudit_CL, dont la transformation ne garde que les types que lira
# SEC-A3e (§3.9). Le contrat (le fichier, ses droits, le flux, la table, ses colonnes, les types, les
# fichiers d'identité) est écrit une fois, dans audit_channel.yaml, et lu ici, par le script posé sur la VM
# et par le lecteur à venir.
#
# Désactivé par défaut : `audit_channel_enabled = true` dans terraform.tfvars (avec `auditd_enabled = true` ;
# seul, sans effet, et le plan le dit par un avertissement), puis `make celebrimbor-audit-channel-plan`,
# relu, puis `make celebrimbor-audit-channel-up` — par Jonathan (docs/operations.md, « Le canal d'audit au
# banc (SEC-A3d) »). Ce que le drapeau pose, et rien d'autre :
#   - la table personnalisée EregionAudit_CL du workspace du banc (plan Analytics, la rétention du
#     workspace) ;
#   - une DCR à part, `dcr-celebrimbor-audit` (kind Linux), qui lit le fichier et l'envoie à la table par
#     sa transformation. **La DCR de la règle (monitoring.tf) reste intacte** : local6 y reste tant que les
#     règles d'AUD1 et de VM3 lisent Syslog (Q7, SEC-A3e) ;
#   - son association à chaque VM du banc. **Aucun rôle à l'identité des VM** : ni sur cette DCR, ni sur
#     la table, ni sur le workspace. Monitoring Metrics Publisher sur une DCR est le droit de l'API Logs
#     Ingestion (Microsoft.Insights/Telemetry/Write) ; l'identité d'une VM se prend par IMDS depuis tout
#     compte local, et un point d'ingestion qui atteint la DCR (il en existe un dès que PIO1 est allumé)
#     lui ferait écrire un faux USER_CMD que la transformation garde. L'agent n'en a pas besoin : il passe
#     par son identité managée et l'association. Si CR9 montre le contraire, le rôle revient dans un lot
#     à lui, avec la mesure du refus d'un envoi d'essai (docs/operations.md, l'étape 5) ;
#   - dans l'extension d'auditd (auditd.tf), après le script d'AUD1 (et de WRT1) : scripts/audit_channel.sh,
#     les règles `identity` qui manquaient (§2.4), le chemin du fichier et ses droits, vérifiés.
#
# **Aucun fournisseur nouveau** : azurerm 4.81.0 (la version de .terraform.lock.hcl) sait la table
# (azurerm_log_analytics_workspace_table_custom_log) et le journal texte d'une DCR (data_sources.log_file,
# stream_declaration, data_flow.transform_kql et output_stream). Ni azapi, ni montée.
#
# **Aucun point de collecte (DCE)** : la page de Learn du journal texte (« Collect text file from virtual
# machine with Azure Monitor ») n'en demande pas, celle des DCE ne l'exige que pour Private Link ; l'exemple
# de DCR en porte un. Si rien n'arrive dans la table, c'est le premier contrôle (CR9, docs/operations.md).
#
# **Ce qui n'est pas mesuré** (CR9 à CR12, l'étape 5 du §5) : que l'agent lise le fichier avec ces droits et
# suive sa rotation ; que chaque ligne fasse un enregistrement ; que la transformation garde ce qu'il faut ;
# le délai ; le volume (estimé sous 1 USD par mois au banc, CR10).
#
# Désactivé, rien ne s'exécute : ni la table, ni la DCR, ni l'association (`count`, `for_each`),
# et le script de l'extension reste celui d'AUD1 (ou d'AUD1 puis WRT1), à l'octet.

locals {
  audit_channel_contract = yamldecode(file("${path.module}/audit_channel.yaml"))
  # Le canal, seulement avec auditd : c'est son script qui pose auditd.
  audit_channel     = var.auditd_enabled && var.audit_channel_enabled
  audit_channel_vms = { for k, v in local.vms : k => v if local.audit_channel }

  # Ce que Terraform écrit juste avant scripts/audit_channel.sh, tiré du contrat.
  audit_channel_script_vars = join("", [
    "AUDIT_CHANNEL_FILE=\"${local.audit_channel_contract.file}\"\n",
    "AUDIT_CHANNEL_GROUP=\"${var.audit_channel_log_group}\"\n",
    "AUDIT_CHANNEL_KEY=\"${local.audit_channel_contract.identity_key}\"\n",
    "AUDIT_CHANNEL_IDENTITY=\"${join(" ", local.audit_channel_contract.identity_files)}\"\n",
  ])

  # La transformation : le type lu en tête de ligne, jamais une sous-chaîne (§3.9) ; les types du contrat
  # seuls ; les colonnes du contrat seules.
  audit_channel_transform = join(" ", [
    "source",
    "| extend AuditType = extract(@\"^type=([A-Z_]+) msg=audit\\(\", 1, RawData)",
    "| where AuditType in (${join(", ", [for t in local.audit_channel_contract.types : "\"${t}\""])})",
    "| project ${join(", ", [for c in local.audit_channel_contract.columns : c.name])}",
  ])
  # Les types de colonne de la table (l'API des tables : dateTime) et du flux (l'API des DCR : datetime).
  audit_channel_table_type = { datetime = "dateTime", string = "string" }
}

# audit_channel_enabled sans auditd_enabled ne pose rien : le plan le dit (un avertissement), plutôt que
# de se taire.
check "audit_channel_needs_auditd" {
  assert {
    condition     = !var.audit_channel_enabled || var.auditd_enabled
    error_message = "audit_channel_enabled = true sans auditd_enabled = true : rien n'est posé (le canal d'audit passe par l'extension d'auditd)."
  }
}

resource "azurerm_log_analytics_workspace_table_custom_log" "audit_channel" {
  count        = local.audit_channel ? 1 : 0
  name         = local.audit_channel_contract.table
  workspace_id = azurerm_log_analytics_workspace.celebrimbor.id
  plan         = "Analytics"
  description  = "SEC-A3d : ${local.audit_channel_contract.file} des VM du banc, lu par l'agent comme un journal texte (seul root l'écrit)."

  dynamic "column" {
    for_each = local.audit_channel_contract.columns
    content {
      name = column.value.name
      type = local.audit_channel_table_type[column.value.type]
    }
  }
}

resource "azurerm_monitor_data_collection_rule" "audit_channel" {
  count               = local.audit_channel ? 1 : 0
  name                = "dcr-${local.project}-audit${local.ns}"
  resource_group_name = azurerm_resource_group.celebrimbor.name
  location            = azurerm_resource_group.celebrimbor.location
  kind                = "Linux"
  description         = "SEC-A3d : le journal d'audit des VM du banc vers ${local.audit_channel_contract.table} (la DCR de la règle reste intacte)."
  tags                = local.common_tags

  destinations {
    log_analytics {
      workspace_resource_id = azurerm_log_analytics_workspace.celebrimbor.id
      name                  = "law-audit"
    }
  }

  stream_declaration {
    stream_name = local.audit_channel_contract.stream
    dynamic "column" {
      for_each = local.audit_channel_contract.columns
      content {
        name = column.value.name
        type = column.value.type
      }
    }
  }

  data_sources {
    log_file {
      name          = "audit-log"
      streams       = [local.audit_channel_contract.stream]
      file_patterns = [local.audit_channel_contract.file]
      format        = "text"
      settings {
        text {
          record_start_timestamp_format = local.audit_channel_contract.record_start_timestamp_format
        }
      }
    }
  }

  data_flow {
    streams       = [local.audit_channel_contract.stream]
    destinations  = ["law-audit"]
    transform_kql = local.audit_channel_transform
    output_stream = "Custom-${local.audit_channel_contract.table}"
  }

  # La table doit exister avant la DCR qui y écrit (Learn).
  depends_on = [azurerm_log_analytics_workspace_table_custom_log.audit_channel]
}

resource "azurerm_monitor_data_collection_rule_association" "audit_channel" {
  for_each                = local.audit_channel_vms
  name                    = "dcra-${local.project}-${each.key}-audit${local.ns}"
  target_resource_id      = azurerm_linux_virtual_machine.baseline[each.key].id
  data_collection_rule_id = azurerm_monitor_data_collection_rule.audit_channel[0].id
}
