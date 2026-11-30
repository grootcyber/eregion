"""TEN2 (#857) — le tenant de test DÉDIÉ pour les techniques d'annuaire, lu dans le Terraform.

On lit infra/orodruin/dir_tenant_guardrails.tf et variables.tf comme texte (comme
test_stratus_guardrails.py) : pas d'apply, pas de credential. Invariant par invariant
(docs/design/tenant-test-annuaire.md, § 5 et § 8) :

- tout est ÉTEINT par défaut (un apply normal d'Orodruin n'y touche pas) ;
- le refus de viser le tenant RÉEL d'Orodruin est une precondition (pas un check) ;
- les fournisseurs azuread/azurerm aliasés visent le tenant dédié (jamais le tenant réel) ;
- (a) le paramètre de diagnostic Entra route AuditLogs/SignInLogs vers le workspace du tenant
  dédié, via azurerm.dir_tenant ;
- (b) la délégation Lighthouse donne Log Analytics Reader, scopé au SEUL workspace, à l'identité
  de la watch ; le tenant gestionnaire vient du data (jamais un GUID en dur), sans secret ;
- (c) les identités de test sont synthétiques (noms génériques), aucune B2B vers le tenant réel ;
  les utilisateurs ne sont posés qu'avec un domaine et un mot de passe hors dépôt.
"""

import re
from pathlib import Path

_MODULE = Path(__file__).resolve().parents[2] / "infra" / "orodruin"
_GUARDRAILS = (_MODULE / "dir_tenant_guardrails.tf").read_text(encoding="utf-8")
_VARIABLES = (_MODULE / "variables.tf").read_text(encoding="utf-8")
_OUTPUTS = (_MODULE / "outputs.tf").read_text(encoding="utf-8")
_EXAMPLE = (_MODULE / "dir_tenant.auto.tfvars.example").read_text(encoding="utf-8")

# Log Analytics Reader (rôle intégré) — et rien d'autre (§ 5).
LOG_ANALYTICS_READER = "73c42c96-874c-492b-b04d-ab87d138a893"


def _block(source: str, header: str) -> str:
    """Le corps d'un bloc HCL `resource/provider "<header>"` — accolades équilibrées."""
    start = source.index(header)
    depth = 0
    opened = False
    for i in range(start, len(source)):
        c = source[i]
        if c == "{":
            depth += 1
            opened = True
        elif c == "}":
            depth -= 1
            if opened and depth == 0:
                return source[start : i + 1]
    raise AssertionError(f"bloc non terminé : {header}")


def _var_default(name: str) -> str:
    block = _block(_VARIABLES, f'variable "{name}"')
    m = re.search(r"default\s*=\s*(.+)", block)
    assert m, f"{name} n'a pas de default"
    return m.group(1).strip()


# ── Éteint par défaut ───────────────────────────────────────────────────────────────────────


def test_the_guardrails_are_off_by_default():
    assert _var_default("dir_tenant_guardrails_enabled") == "false"


def test_the_dedicated_tenant_and_workspace_are_empty_by_default():
    assert _var_default("dir_tenant_id") == '""'
    assert _var_default("dir_tenant_subscription_id") == '""'
    assert _var_default("dir_tenant_workspace_id") == '""'
    assert _var_default("dir_tenant_workspace_rg_id") == '""'
    assert _var_default("watch_principal_id") == '""'
    assert _var_default("dir_tenant_user_domain") == '""'


def test_the_seed_users_and_password_are_empty_by_default():
    assert _var_default("dir_tenant_seed_users") == "[]"
    assert _var_default("dir_tenant_seed_password") == '""'


def test_the_seed_password_is_sensitive_and_has_no_default_value_in_the_repo():
    block = _block(_VARIABLES, 'variable "dir_tenant_seed_password"')
    assert "sensitive   = true" in block or re.search(r"sensitive\s*=\s*true", block)
    # jamais un vrai secret dans le dépôt : le défaut est la chaîne vide.
    assert _var_default("dir_tenant_seed_password") == '""'


def test_every_dedicated_tenant_resource_is_gated_on_the_enable_flag():
    # Aucun garde-fou ne s'instancie sans dir_tenant_guardrails_enabled. terraform_data est à part
    # (il porte la precondition, inerte, sa condition passe trivialement quand le flag est faux).
    for m in re.finditer(r'^(resource|data)\s+"([^"]+)"', _GUARDRAILS, re.MULTILINE):
        if m.group(2) == "terraform_data":
            continue
        header = _GUARDRAILS[m.start() : _GUARDRAILS.index("{", m.start())].strip()
        block = _block(_GUARDRAILS, header)
        assert "var.dir_tenant_guardrails_enabled" in block, f"ressource non gardée : {block[:80]}"


# ── Le refus de viser le tenant réel — une precondition, pas un check ────────────────────────


def test_a_precondition_refuses_pointing_at_the_real_tenant():
    block = _block(_GUARDRAILS, 'resource "terraform_data" "dir_tenant_guard"')
    assert "precondition" in block
    # la cible, comparée au tenant réel d'Orodruin, doit DIFFÉRER (!=) ; pas un != quelconque.
    assert "!= lower(data.azurerm_subscription.current.tenant_id)" in block
    assert 'var.dir_tenant_id != ""' in block


def test_the_dedicated_tenant_resources_depend_on_the_guard():
    # chaque ressource de l'annuaire/abonnement dédié dépend de la garde (depends_on explicite pour
    # le diagnostic et Lighthouse), ou n'écrit rien sans elle.
    assert "terraform_data.dir_tenant_guard" in _GUARDRAILS
    for rname in ("azurerm_monitor_aad_diagnostic_setting", "azurerm_lighthouse_definition"):
        m = re.search(rf'^resource\s+"{rname}"\s+"([^"]+)"', _GUARDRAILS, re.MULTILINE)
        block = _block(_GUARDRAILS, f'resource "{rname}" "{m.group(1)}"')
        assert "terraform_data.dir_tenant_guard" in block, f"{rname} ne dépend pas de la garde"


# ── Les fournisseurs aliasés visent le tenant dédié ─────────────────────────────────────────


def test_the_alias_providers_target_the_dedicated_tenant():
    for prov in ("azurerm", "azuread"):
        block = _block(_GUARDRAILS, f'provider "{prov}"')
        assert re.search(r'alias\s*=\s*"dir_tenant"', block)
        assert "var.dir_tenant_id" in block
        # jamais repointé sur le tenant réel d'Orodruin (var.subscription_id / le data du tenant).
        assert "var.subscription_id" not in block


def test_every_dedicated_tenant_resource_declares_a_dir_tenant_provider():
    # chaque ressource passe par un alias dir_tenant (azurerm.dir_tenant ou azuread.dir_tenant) ;
    # le garde-fou terraform_data est à part (fournisseur par défaut, inerte).
    for m in re.finditer(r'^resource\s+"([^"]+)"\s+"([^"]+)"', _GUARDRAILS, re.MULTILINE):
        rtype, rname = m.group(1), m.group(2)
        if rtype == "terraform_data":
            continue
        block = _block(_GUARDRAILS, f'resource "{rtype}" "{rname}"')
        assert ".dir_tenant" in block, f"{rname} ne déclare pas un fournisseur dir_tenant"


# ── (a) Le paramètre de diagnostic Entra ────────────────────────────────────────────────────


def test_the_entra_diagnostic_routes_audit_categories_to_the_dedicated_workspace():
    block = _block(_GUARDRAILS, 'resource "azurerm_monitor_aad_diagnostic_setting" "dir_tenant_audit"')
    assert "azurerm.dir_tenant" in block
    assert "var.dir_tenant_workspace_id" in block
    # les catégories viennent de la variable (AuditLogs d'abord) ; la ressource est de niveau tenant.
    assert "var.dir_tenant_audit_categories" in block
    assert "enabled_log" in block
    # par défaut AuditLogs et SignInLogs
    assert _var_default("dir_tenant_audit_categories") == '["AuditLogs", "SignInLogs"]'


# ── (b) La délégation Azure Lighthouse ──────────────────────────────────────────────────────


def test_the_lighthouse_definition_grants_only_log_analytics_reader_on_the_subscription():
    # relecture 5.5 : scoper au workspace SEUL échoue à l'apply. La définition se pose sur
    # l'ABONNEMENT du tenant dédié ; l'affectation (ci-dessous) la restreint au groupe de ressources
    # du workspace.
    block = _block(_GUARDRAILS, 'resource "azurerm_lighthouse_definition" "watch_reader"')
    assert "azurerm.dir_tenant" in block
    # Log Analytics Reader, et rien d'autre (une seule authorization, un seul rôle).
    assert LOG_ANALYTICS_READER in block
    assert block.count("role_definition_id") == 1
    assert block.count("authorization {") == 1
    # la portée de la définition est l'abonnement du tenant dédié, jamais la ressource workspace
    # (le workspace_id ne figure que dans le count, pas comme scope).
    assert 'scope = "/subscriptions/${var.dir_tenant_subscription_id}"' in block
    assert "scope = var.dir_tenant_workspace_id" not in block
    # le tenant gestionnaire vient du data (jamais un GUID en dur), à l'identité de la watch.
    assert "managing_tenant_id = data.azurerm_subscription.current.tenant_id" in block
    assert "var.watch_principal_id" in block


def test_the_lighthouse_assignment_scopes_to_the_dedicated_workspace_resource_group():
    # relecture 5.5 : l'affectation porte sur le groupe de ressources dédié qui ne porte QUE le
    # workspace — la portée la plus étroite qu'Azure accepte pour Lighthouse.
    block = _block(_GUARDRAILS, 'resource "azurerm_lighthouse_assignment" "watch_reader"')
    assert "azurerm.dir_tenant" in block
    assert "scope                    = var.dir_tenant_workspace_rg_id" in block
    assert "azurerm_lighthouse_definition.watch_reader[0]" in block
    # deux preconditions : le workspace appartient au groupe de ressources, et ce groupe appartient
    # à l'abonnement du tenant dédié (celui que scope la définition).
    assert block.count("precondition") == 2
    assert "startswith(lower(var.dir_tenant_workspace_id)" in block
    assert 'startswith(lower(var.dir_tenant_workspace_rg_id), "/subscriptions/${lower(var.dir_tenant_subscription_id)}/resourcegroups/")' in block


def test_the_lighthouse_delegation_needs_the_watch_principal():
    # pas de délégation sans l'object id de la watch (ni sans l'abonnement et le groupe de ressources
    # de la portée).
    for rname in ("azurerm_lighthouse_definition", "azurerm_lighthouse_assignment"):
        m = re.search(rf'^resource\s+"{rname}"\s+"([^"]+)"', _GUARDRAILS, re.MULTILINE)
        block = _block(_GUARDRAILS, f'resource "{rname}" "{m.group(1)}"')
        assert 'var.watch_principal_id != ""' in block
        assert 'var.dir_tenant_subscription_id != ""' in block
        assert 'var.dir_tenant_workspace_rg_id != ""' in block
        assert 'var.dir_tenant_workspace_id != ""' in block


# ── (c) Les identités de test — synthétiques, aucune B2B vers le tenant réel ─────────────────


def test_the_seed_group_is_synthetic_and_has_no_guest_invitation():
    block = _block(_GUARDRAILS, 'resource "azuread_group" "dir_tenant_seed"')
    assert "azuread.dir_tenant" in block
    # jamais d'invitation / B2B / invité vers le tenant réel (§ 7).
    assert "azuread_invitation" not in _GUARDRAILS
    assert "guest" not in _GUARDRAILS.lower()


def test_the_seed_users_are_only_posed_with_a_domain_and_an_out_of_repo_password():
    block = _block(_GUARDRAILS, 'resource "azuread_user" "dir_tenant_seed"')
    assert "azuread.dir_tenant" in block
    assert 'var.dir_tenant_user_domain != ""' in block
    assert 'var.dir_tenant_seed_password != ""' in block
    # les UPN sont construits des noms génériques + le domaine, jamais un vrai identifiant en dur.
    assert "var.dir_tenant_seed_users" in block
    assert "var.dir_tenant_seed_password" in block


def test_the_example_seeds_only_generic_synthetic_names():
    m = re.search(r"dir_tenant_seed_users\s*=\s*\[([^\]]*)\]", _EXAMPLE)
    assert m, "l'exemple ne montre pas de noms de test"
    for name in re.findall(r'"([^"]+)"', m.group(1)):
        assert name.startswith("eregion-test-"), name
    # le mot de passe n'est JAMAIS une valeur dans l'exemple (sensible, hors dépôt).
    assert re.search(r"^\s*dir_tenant_seed_password\s*=", _EXAMPLE, re.MULTILINE) is None


# ── Les sorties restent nulles quand c'est éteint ───────────────────────────────────────────


def test_outputs_exist_for_the_dedicated_tenant_guardrails():
    for name in ("dir_tenant_diagnostic_setting_id", "dir_tenant_lighthouse_definition_id",
                 "dir_tenant_seed_group_id"):
        assert f'output "{name}"' in _OUTPUTS


def test_the_workspace_contract_outputs_feed_the_cross_tenant_read():
    # ajout A : le côté Imladris lit ces sorties pour brancher la requête cross-tenant de la watch
    # (workspace()) — l'id du workspace d'audit dédié et le groupe de ressources de la portée.
    for name in ("dir_tenant_workspace_id", "dir_tenant_workspace_rg_id"):
        block = _block(_OUTPUTS, f'output "{name}"')
        assert f"value       = var.{name}" in block
