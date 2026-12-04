# infra/dir-tenant — le tenant de test dédié des techniques d'annuaire (TEN2b, #857)

Un module racine à part, son état à lui, dans le **seul** tenant dédié : le workspace d'audit et son
groupe, le diagnostic d'Entra ID, l'application native de l'injecteur (certificat public, une
attribution de Graph par permission), la délégation Lighthouse de la watch, des identités de test
synthétiques. Appliqué par Jonathan depuis la **fenêtre B** (la session `az` du tenant dédié, son propre
`AZURE_CONFIG_DIR`), jamais depuis celle du tenant réel :

```
make dir-tenant-plan
make dir-tenant-apply YES=1      # après relecture du plan
make -s dir-tenant-output NAME=dir_tenant_never_target   # une sortie, sa valeur seule (IR1cc)
```

Ses sorties se lisent par `make -s dir-tenant-output NAME=<nom>`, jamais par `terraform` à la main
(`tests/unit/test_dir_tenant_identity.py` le tient pour toute la doc et tout texte imprimé).

- Pourquoi un module à part, la garde, le format du certificat : [`docs/design/tenant-test-annuaire.md`](../../docs/design/tenant-test-annuaire.md), « Décisions du 01/12 ».
- Les gestes, les deux fenêtres, le fait-main recréé par le module (01/12) : [`docs/operations.md`](../../docs/operations.md), « Le tenant de test dédié pour les techniques d'annuaire ».
- Le PKCS#12 du run d'annuaire (la clé, jamais dans ce module) : vers Orodruin par `make orodruin-dir-cert`, le SSH épinglé, en fenêtre A ; retiré après le run par `make orodruin-dir-cert-rm` (TEN2c ; même section, « Le run d'annuaire »).
- `dir_tenant_id` et `real_tenant_id` sont requis, sans défaut, et validés en GUID avant toute configuration de fournisseur (TEN2c).
- Les identités qu'il déclare : [`docs/design/identites.md`](../../docs/design/identites.md), `dir-tenant-injector`, `dir-tenant-test` ; avec leurs drapeaux, `dir-tenant-identity`, `dir-tenant-target`, `dir-tenant-watch-reader`.
- **IR1cc** (#1602) : `identity.tf` et `watch_reader.tf`, chacun derrière son drapeau, **éteint par défaut** (rien de créé) :
  - `identity_enabled` : `identity`, l'exécuteur d'identité du tenant de test (`eregion-identity`) — `Application.ReadWrite.OwnedBy` de Graph (consentie par une attribution), `Directory Readers` au tenant, `Log Analytics Reader` sur le seul groupe du workspace d'audit ; l'application cible (`eregion-dir-target`) et son principal, dont il est le seul propriétaire, étiquetés `eregion-target=dir-tenant` et `eregion-zone=bench` ; le groupe du workspace prend les mêmes, et l'object id de la cible dans `eregion-identities` ;
  - `watch_reader_enabled` : le lecteur de la watch (`eregion-dir-reader`) — `Application.Read.All` seule.
  - Les drapeaux vont dans `dir_tenant.auto.tfvars` (l'exemple les montre en commentaire) ; les parties publiques, `make` les lit là où `make imladris-identity-certs` les a écrites (`DIR_IDENTITY_CERT`, défaut `~/eregion-secrets/identity.crt` ; `DIR_READER_CERT`, défaut `~/eregion-secrets/dir-reader.crt`), avec leur fin, et refuse une clé privée.
  - Les sorties : `dir_tenant_identity_client_id`, `dir_tenant_identity_object_id`, `dir_tenant_identity_target_object_id`, `dir_tenant_identity_target_principal_object_id`, `dir_tenant_watch_reader_client_id`, `dir_tenant_watch_reader_object_id` (vides drapeau éteint), `dir_tenant_window_b_object_id`, et `dir_tenant_never_target` (l'injecteur, `identity`, le lecteur, le compte de la fenêtre B).
  - L'injecteur (`injector.tf`) n'est pas touché : le tftest le relit, drapeaux éteints comme allumés.
- Les tests : `terraform -chdir=infra/dir-tenant init -backend=false -lockfile=readonly`, puis `terraform -chdir=infra/dir-tenant test` (faux fournisseurs) ; `tests/unit/test_dir_tenant_guardrails.py`, `tests/unit/test_dir_tenant_identity.py`.
