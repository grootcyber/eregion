# infra/dir-tenant — le tenant de test dédié des techniques d'annuaire (TEN2b, #857)

Un module racine à part, son état à lui, dans le **seul** tenant dédié : le workspace d'audit et son
groupe, le diagnostic d'Entra ID, l'application native de l'injecteur (certificat public, une
attribution de Graph par permission), la délégation Lighthouse de la watch, des identités de test
synthétiques. Appliqué par Jonathan depuis la **fenêtre B** (la session `az` du tenant dédié, son propre
`AZURE_CONFIG_DIR`), jamais depuis celle du tenant réel :

```
make dir-tenant-plan
make dir-tenant-apply YES=1      # après relecture du plan
```

- Pourquoi un module à part, la garde, le format du certificat : [`docs/design/tenant-test-annuaire.md`](../../docs/design/tenant-test-annuaire.md), « Décisions du 01/12 ».
- Les gestes, les deux fenêtres, le fait-main recréé par le module (01/12) : [`docs/operations.md`](../../docs/operations.md), « Le tenant de test dédié pour les techniques d'annuaire ».
- Le PKCS#12 du run d'annuaire (la clé, jamais dans ce module) : vers Orodruin par `make orodruin-dir-cert`, le SSH épinglé, en fenêtre A ; retiré après le run par `make orodruin-dir-cert-rm` (TEN2c ; même section, « Le run d'annuaire »).
- `dir_tenant_id` et `real_tenant_id` sont requis, sans défaut, et validés en GUID avant toute configuration de fournisseur (TEN2c).
- Les identités qu'il déclare : [`docs/design/identites.md`](../../docs/design/identites.md), `dir-tenant-injector`, `dir-tenant-test`.
- Les tests : `terraform -chdir=infra/dir-tenant init -backend=false -lockfile=readonly`, puis `terraform -chdir=infra/dir-tenant test` (faux fournisseurs) ; `tests/unit/test_dir_tenant_guardrails.py`.
