# SEC-A3f (#1405) : la watch d'Imladris lit les blobs des VNet flow logs — la preuve d'une connexion,
# connexion par connexion, d'une adresse vers le port 22 d'une VM (docs/design/corroboration.md, §3.10 ;
# glorfindel/providers/azure/flow_blobs.py). Une lecture, sur le seul compte des flux du banc (INF-FL,
# infra/terraform/storage.tf, `azurerm_storage_account.flows`) : « Storage Blob Data Reader », attribué à
# l'identité managée de la VM, celle de la watch (et de la console et du bot, qui partagent le point de
# jeton de la VM) — jamais sur le groupe du banc, qui tient d'autres comptes (l'exfiltration, le transit du
# restore : leurs blobs sont leurs données), jamais une écriture.
#
# Ce que la watch lit d'autre pour cette source, elle le lit déjà avec `Reader` sur le groupe du banc
# (bench_reader, main.tf) : les cartes réseau de la VM, son identité, les attributions du compte et
# au-dessus (CR15 : aucune identité d'une VM ne doit pouvoir y écrire), la propriété allowSharedKeyAccess.
#
# Désactivé par défaut : `flow_blobs_read_enabled = true` et `flow_blobs_storage = "<le nom du compte>"`
# dans flow_blobs_reader.auto.tfvars (ignoré par git ; flow_blobs_reader.auto.tfvars.example), puis
# `make imladris-plan`, relu, puis `make imladris-up` sans YES — par Jonathan. Les gestes et le retour en
# arrière : docs/operations.md, « La preuve d'une connexion par les blobs de flux ». Le compte est relu sur
# Azure dans le groupe du banc, un seul : une faute de frappe échoue au plan. Par azurerm_resources (son
# type, son nom, son groupe), jamais azurerm_storage_account, qui lirait les clés du compte et les écrirait
# dans l'état d'Imladris (comme RST1). Désactivé, rien n'est lu ni attribué (`count`).

data "azurerm_resources" "flow_blobs" {
  count               = var.flow_blobs_read_enabled ? 1 : 0
  type                = "Microsoft.Storage/storageAccounts"
  name                = var.flow_blobs_storage
  resource_group_name = data.azurerm_resource_group.bench.name

  lifecycle {
    precondition {
      condition     = var.flow_blobs_storage != ""
      error_message = "flow_blobs_read_enabled demande flow_blobs_storage : le nom du compte des flux du banc (`make celebrimbor-output`, flow_logs_storage_account)."
    }
    postcondition {
      condition     = length(self.resources) == 1
      error_message = "flow_blobs_storage : aucun compte de stockage de ce nom dans le groupe du banc (ou plusieurs)."
    }
  }
}

resource "azurerm_role_assignment" "flow_blobs_reader" {
  count                = var.flow_blobs_read_enabled ? 1 : 0
  scope                = data.azurerm_resources.flow_blobs[0].resources[0].id
  role_definition_name = "Storage Blob Data Reader"
  principal_id         = azurerm_linux_virtual_machine.host.identity[0].principal_id
  principal_type       = "ServicePrincipal"
}
