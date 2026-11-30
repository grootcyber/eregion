# SEC-A3d (#1372) : le canal d'audit — audit.log lu par l'agent comme un journal texte, vers la table
# EregionAudit_CL (audit_channel.tf), le script posé par l'extension d'auditd (scripts/audit_channel.sh),
# planifiés contre de faux azurerm, azapi, null et azuread : aucun appel à Azure. La CI le lance à chaque
# PR (ci.yml, job terraform-test, CI4) ; à la main :
#   terraform -chdir=infra/terraform init -backend=false -lockfile=readonly
#   terraform -chdir=infra/terraform test -filter=tests/audit_channel.tftest.hcl
# Éteint (le défaut), rien n'est posé : ni table, ni DCR, ni association, ni rôle, et le script de
# l'extension reste celui d'AUD1, à l'octet. Allumé sans auditd, rien non plus, et le plan l'avertit.
# Allumé avec auditd : la table, la DCR du journal texte, une association et un rôle par VM du banc, le
# script d'AUD1 puis les variables du contrat puis celui du canal ; la DCR de la règle ne change pas.
# Le contrat est relu dans audit_channel.yaml : la table, la DCR et le script disent la même chose.
# tests/unit/test_bench_audit_channel.py tient le même contrat en lisant les fichiers.

mock_provider "azurerm" {}
mock_provider "azapi" {}
mock_provider "null" {}
mock_provider "azuread" {}

variables {
  # La clé jetable du test d'ID1 (sa clé privée n'a jamais été gardée).
  admin_ssh_public_key = "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIHJsmbq1cw7yKD96VpcLp0pc+ghC6Shc4ZG5t9jktOyi id1-test"
  # Hermétique face au terraform.tfvars de l'opérateur (qui peut les activer).
  activity_log_enabled        = false
  entra_logs_enabled          = false
  auditd_enabled              = true
  audit_channel_enabled       = false
  audit_channel_log_group     = "adm"
  auditd_write_watch_enabled  = false
  auditd_write_watch_dirs     = ["/home", "/root", "/srv", "/var/www", "/var/backups", "/mnt/testdata"]
  cron_logs_enabled           = false
  process_io_enabled          = false
  entra_test_identity_enabled = false
  entra_bench_unit_enabled    = false
  bench_reader_enabled        = false
}

run "off_nothing_is_added_and_the_script_is_aud1_s" {
  command = plan

  assert {
    condition = (length(azurerm_log_analytics_workspace_table_custom_log.audit_channel) == 0
      && length(azurerm_monitor_data_collection_rule.audit_channel) == 0
      && length(azurerm_monitor_data_collection_rule_association.audit_channel) == 0
    && length(azurerm_role_assignment.audit_channel_ama_dcr) == 0)
    error_message = "le canal d'audit éteint pose quelque chose : une table, une DCR, une association ou un rôle"
  }
  assert {
    condition = alltrue([for k, e in azurerm_virtual_machine_extension.auditd :
    base64decode(jsondecode(e.settings).script) == file("scripts/auditd.sh")])
    error_message = "le canal d'audit éteint, le script de l'extension n'est plus celui d'AUD1 : le banc changerait sans qu'on le demande"
  }
  assert {
    condition     = toset(azurerm_monitor_data_collection_rule.celebrimbor.data_sources[0].syslog[0].facility_names) == toset(["auth", "authpriv", "syslog", "daemon", "local6"])
    error_message = "le canal d'audit éteint change les facilités de la DCR de la règle"
  }
}

run "on_without_auditd_nothing_is_posed_and_the_plan_says_so" {
  command = plan

  variables {
    auditd_enabled        = false
    audit_channel_enabled = true
  }

  expect_failures = [check.audit_channel_needs_auditd]

  assert {
    condition = (length(azurerm_log_analytics_workspace_table_custom_log.audit_channel) == 0
      && length(azurerm_monitor_data_collection_rule.audit_channel) == 0
      && length(azurerm_monitor_data_collection_rule_association.audit_channel) == 0
    && length(azurerm_virtual_machine_extension.auditd) == 0)
    error_message = "le canal d'audit sans auditd pose quelque chose"
  }
}

run "on_the_table_the_dcr_and_the_script_say_the_contract" {
  command = plan

  variables {
    audit_channel_enabled = true
  }

  # La table : le nom et les colonnes du contrat, aux types de l'API des tables.
  assert {
    condition     = azurerm_log_analytics_workspace_table_custom_log.audit_channel[0].name == yamldecode(file("audit_channel.yaml")).table && azurerm_log_analytics_workspace_table_custom_log.audit_channel[0].name == "EregionAudit_CL"
    error_message = "la table n'est pas EregionAudit_CL, le nom du contrat"
  }
  assert {
    condition = ([for c in azurerm_log_analytics_workspace_table_custom_log.audit_channel[0].column : c.name] == [for c in yamldecode(file("audit_channel.yaml")).columns : c.name]
    && [for c in azurerm_log_analytics_workspace_table_custom_log.audit_channel[0].column : c.type] == ["dateTime", "string", "string", "string"])
    error_message = "les colonnes de la table ne sont pas celles du contrat (TimeGenerated, Computer, FilePath, RawData)"
  }
  assert {
    condition     = azurerm_log_analytics_workspace_table_custom_log.audit_channel[0].plan == "Analytics"
    error_message = "la table n'est pas au plan Analytics (requêtes et règles de Glorfindel)"
  }

  # La DCR : Linux, le seul fichier du contrat, en texte, son flux, sa transformation, la table.
  assert {
    condition     = azurerm_monitor_data_collection_rule.audit_channel[0].kind == "Linux"
    error_message = "la DCR du canal d'audit n'est pas de kind Linux"
  }
  assert {
    condition = (jsonencode(azurerm_monitor_data_collection_rule.audit_channel[0].data_sources[0].log_file[0].file_patterns) == jsonencode(["/var/log/audit/audit.log"])
      && azurerm_monitor_data_collection_rule.audit_channel[0].data_sources[0].log_file[0].format == "text"
      && jsonencode(azurerm_monitor_data_collection_rule.audit_channel[0].data_sources[0].log_file[0].streams) == jsonencode(["Custom-EregionAudit"])
    && azurerm_monitor_data_collection_rule.audit_channel[0].data_sources[0].log_file[0].settings[0].text[0].record_start_timestamp_format == yamldecode(file("audit_channel.yaml")).record_start_timestamp_format)
    error_message = "la DCR ne lit pas /var/log/audit/audit.log seul, en texte, vers le flux du contrat"
  }
  assert {
    condition = (length(azurerm_monitor_data_collection_rule.audit_channel[0].data_sources[0].syslog) == 0
      && length(azurerm_monitor_data_collection_rule.audit_channel[0].data_sources[0].performance_counter) == 0
    && length(azurerm_monitor_data_collection_rule.audit_channel[0].data_sources[0].extension) == 0)
    error_message = "la DCR du canal d'audit collecte autre chose que le fichier d'audit"
  }
  assert {
    condition = (one(azurerm_monitor_data_collection_rule.audit_channel[0].stream_declaration).stream_name == "Custom-EregionAudit"
    && jsonencode([for c in one(azurerm_monitor_data_collection_rule.audit_channel[0].stream_declaration).column : { name = c.name, type = c.type }]) == jsonencode(yamldecode(file("audit_channel.yaml")).columns))
    error_message = "le flux déclaré n'a pas les colonnes du contrat"
  }
  assert {
    condition = (length(azurerm_monitor_data_collection_rule.audit_channel[0].data_flow) == 1
      && jsonencode(azurerm_monitor_data_collection_rule.audit_channel[0].data_flow[0].streams) == jsonencode(["Custom-EregionAudit"])
      && azurerm_monitor_data_collection_rule.audit_channel[0].data_flow[0].output_stream == "Custom-EregionAudit_CL"
    && jsonencode(azurerm_monitor_data_collection_rule.audit_channel[0].data_flow[0].destinations) == jsonencode(["law-audit"]))
    error_message = "la DCR n'envoie pas le flux du contrat, et lui seul, à la table EregionAudit_CL"
  }
  assert {
    condition = (startswith(azurerm_monitor_data_collection_rule.audit_channel[0].data_flow[0].transform_kql, "source | extend AuditType = extract(@\"^type=([A-Z_]+) msg=audit\\(\", 1, RawData) | where AuditType in (")
      && strcontains(azurerm_monitor_data_collection_rule.audit_channel[0].data_flow[0].transform_kql, "| where AuditType in (\"USER_AUTH\", \"USER_LOGIN\", \"USER_CMD\", \"ADD_USER\", \"SYSCALL\", \"EXECVE\", \"PATH\")")
    && endswith(azurerm_monitor_data_collection_rule.audit_channel[0].data_flow[0].transform_kql, "| project TimeGenerated, Computer, FilePath, RawData"))
    error_message = "la transformation ne garde pas les seuls types du contrat, lus en tête de ligne, ni les seules colonnes du contrat"
  }

  # Une association et un rôle par VM du banc, sur la DCR du canal.
  assert {
    condition = (keys(azurerm_monitor_data_collection_rule_association.audit_channel) == keys(azurerm_linux_virtual_machine.baseline)
    && keys(azurerm_role_assignment.audit_channel_ama_dcr) == keys(azurerm_linux_virtual_machine.baseline))
    error_message = "le canal d'audit n'est pas associé à chaque VM du banc, et à elles seules"
  }
  assert {
    condition = alltrue([for k, r in azurerm_role_assignment.audit_channel_ama_dcr :
    r.role_definition_name == "Monitoring Metrics Publisher"])
    error_message = "l'agent reçoit sur la DCR du canal un autre rôle que celui qu'il a sur la DCR de la règle"
  }

  # Le script : celui d'AUD1, puis les variables du contrat, puis celui du canal ; rien d'autre.
  assert {
    condition = alltrue([for k, e in azurerm_virtual_machine_extension.auditd :
      base64decode(jsondecode(e.settings).script) == join("", [file("scripts/auditd.sh"),
        "AUDIT_CHANNEL_FILE=\"/var/log/audit/audit.log\"\n",
        "AUDIT_CHANNEL_GROUP=\"adm\"\n",
        "AUDIT_CHANNEL_KEY=\"identity\"\n",
        "AUDIT_CHANNEL_IDENTITY=\"/etc/group /etc/passwd /etc/gshadow /etc/shadow /etc/security/opasswd\"\n",
    file("scripts/audit_channel.sh")])])
    error_message = "canal allumé, le script n'est pas celui d'AUD1, les variables du contrat, puis celui du canal"
  }

  # La DCR de la règle reste intacte : ses flux, ses facilités.
  assert {
    condition = (jsonencode(azurerm_monitor_data_collection_rule.celebrimbor.data_flow[0].streams) == jsonencode(["Microsoft-Perf", "Microsoft-Syslog"])
    && toset(azurerm_monitor_data_collection_rule.celebrimbor.data_sources[0].syslog[0].facility_names) == toset(["auth", "authpriv", "syslog", "daemon", "local6"]))
    error_message = "le canal d'audit change la DCR de la règle"
  }
}

run "on_with_wrt1_aud1_then_wrt1_then_the_channel" {
  command = plan

  variables {
    audit_channel_enabled      = true
    audit_channel_log_group    = "root"
    auditd_write_watch_enabled = true
  }

  assert {
    condition = alltrue([for k, e in azurerm_virtual_machine_extension.auditd :
      base64decode(jsondecode(e.settings).script) == join("", [file("scripts/auditd.sh"),
        "WRT1_DIRS=\"/home /root /srv /var/www /var/backups /mnt/testdata\"\n", file("scripts/auditd_write.sh"),
        "AUDIT_CHANNEL_FILE=\"/var/log/audit/audit.log\"\n",
        "AUDIT_CHANNEL_GROUP=\"root\"\n",
        "AUDIT_CHANNEL_KEY=\"identity\"\n",
        "AUDIT_CHANNEL_IDENTITY=\"/etc/group /etc/passwd /etc/gshadow /etc/shadow /etc/security/opasswd\"\n",
    file("scripts/audit_channel.sh")])])
    error_message = "canal et montres allumés, le script n'est pas AUD1, puis WRT1, puis le canal (groupe root)"
  }
}

run "refused_a_log_group_that_is_neither_adm_nor_root" {
  command = plan

  variables {
    audit_channel_enabled   = true
    audit_channel_log_group = "users"
  }

  expect_failures = [var.audit_channel_log_group]
}
