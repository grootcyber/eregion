# NSGB1 (#1484) : un apply du banc ne retire jamais une règle que Glorfindel a écrite dans le NSG du
# sous-réseau. Contre de faux azurerm, azapi, null et azuread : aucun appel à Azure ; les adresses sont
# de la documentation (RFC 5737), l'identifiant un exemple. À la main :
#   terraform -chdir=infra/terraform init -backend=false -lockfile=readonly
#   terraform -chdir=infra/terraform test -filter=tests/network_nsg.tftest.hcl
# La CI le lance à chaque PR (ci.yml, job terraform-test, CI4).
#
# Le cas : un banc en place, dont Glorfindel a écrit trois règles dans le NSG (un blocage d'adresse,
# une isolation en entrée et en sortie). Le premier run pose cet état en appliquant un module de
# tests/fixtures/ (ce que Terraform relit sur Azure ; des ressources azurerm seules, sans provisioner,
# appliquées sous le faux azurerm de ce fichier, sans bloc provider ni providers dans le run : ce que
# test_workflows.py vérifie) ; le module du banc, lui, ne fait que planifier sur cet état, le même
# state_key (vm.tf porte un local-exec : aucun run ne l'applique). Le plan est ce que l'apply écrit :
# ses cinq règles restent, celles de Glorfindel comprises, et aucun des attributs qui forceraient chez
# azurerm le remplacement du NSG (son nom, son lieu, son groupe) ne change. Un faux fournisseur ne
# calcule pas de remplacement : que le vrai n'en planifie pas se lit au plan de Jonathan
# (make celebrimbor-plan), pas ici.
# Sans `ignore_changes = [security_rule]` (network.tf), le plan ne garde que les deux du banc — le
# constat du 02/12, 51 blocages retirés par un `make celebrimbor-up`. Un banc neuf reçoit, lui, les
# deux règles du banc, hors de la plage de Glorfindel (100–999).
# tests/unit/test_bench_nsg.py tient la même forme en lisant les fichiers.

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
  auditd_enabled              = false
  audit_channel_enabled       = false
  auditd_write_watch_enabled  = false
  entra_test_identity_enabled = false
  entra_bench_unit_enabled    = false
  bench_reader_enabled        = false
}

# L'état relu sur Azure : le NSG du banc, avec les règles que Glorfindel y a posées.
run "a_bench_whose_nsg_glorfindel_wrote" {
  command   = apply
  state_key = "bench_in_place"

  module {
    source = "./tests/fixtures/nsg_with_glorfindel"
  }

  override_resource {
    target = azurerm_network_security_group.celebrimbor
    values = {
      id = "/subscriptions/00000000-0000-0000-0000-000000000000/resourceGroups/rg-celebrimbor/providers/Microsoft.Network/networkSecurityGroups/nsg-celebrimbor"
    }
  }

  assert {
    condition     = length(azurerm_network_security_group.celebrimbor.security_rule) == 5
    error_message = "L'état de départ doit porter les deux règles du banc et trois de Glorfindel."
  }
}

run "the_plan_keeps_every_rule_of_glorfindel" {
  command   = plan
  state_key = "bench_in_place"

  # Les attributs qui, chez azurerm, forcent le remplacement du NSG (ForceNew) : égaux à ceux de
  # l'état relu (la fixture). Le faux fournisseur ne planifie jamais un remplacement — l'identifiant
  # garde celui de l'état quoi que le code change —, d'où ces trois comparaisons plutôt que l'id.
  # Ce qu'elles ne prouvent pas : le calcul du remplacement par le vrai fournisseur, mesuré au plan.
  assert {
    condition     = azurerm_network_security_group.celebrimbor.name == "nsg-celebrimbor"
    error_message = "Le plan renomme le NSG du banc : chez azurerm, il serait remplacé, les règles de Glorfindel avec lui."
  }

  assert {
    condition     = azurerm_network_security_group.celebrimbor.location == "westeurope"
    error_message = "Le plan déplace le NSG du banc : chez azurerm, il serait remplacé, les règles de Glorfindel avec lui."
  }

  assert {
    condition     = azurerm_network_security_group.celebrimbor.resource_group_name == "rg-celebrimbor"
    error_message = "Le plan change le groupe du NSG du banc : chez azurerm, il serait remplacé, les règles de Glorfindel avec lui."
  }

  assert {
    condition = toset([for r in azurerm_network_security_group.celebrimbor.security_rule : r.name]) == toset([
      "allow-ssh",
      "deny-inbound-default",
      "glorfindel-block-203-0-113-7",
      "glorfindel-isolation-deny-all-gondolin",
      "glorfindel-isolation-deny-all-gondolin-out",
    ])
    error_message = "Le plan du banc réécrit les règles du NSG : un apply retirerait celles de Glorfindel."
  }

  # Le blocage, tel que Glorfindel l'a écrit : ni sa priorité ni son adresse ne bougent.
  assert {
    condition = anytrue([for r in azurerm_network_security_group.celebrimbor.security_rule :
    r.name == "glorfindel-block-203-0-113-7" && r.priority == 200 && r.access == "Deny" && r.source_address_prefix == "203.0.113.7"])
    error_message = "Le blocage de Glorfindel n'est plus celui qu'il a écrit."
  }
}

# Un banc neuf : le NSG naît avec les deux règles du banc, et elles seules ; l'allow SSH après la
# plage où Glorfindel pose ses refus (100–999), sinon elle passerait avant eux (le constat du 05/10).
run "a_new_bench_gets_the_two_rules_of_the_bench" {
  command   = plan
  state_key = "new_bench"

  assert {
    condition = toset([for r in azurerm_network_security_group.celebrimbor.security_rule : r.name]) == toset([
      "allow-ssh",
      "deny-inbound-default",
    ])
    error_message = "Un banc neuf doit recevoir les deux règles du banc, et elles seules."
  }

  assert {
    condition = alltrue([for r in azurerm_network_security_group.celebrimbor.security_rule :
    r.priority >= 1000 if r.access == "Allow"])
    error_message = "Une allow du banc dans la plage de Glorfindel (100–999) passerait avant ses refus."
  }
}
