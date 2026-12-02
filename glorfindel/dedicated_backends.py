"""TEN3 (#1380, docs/glorfindel.md, « Un backend dédié ») : un backend de surveillance qu'une règle ne lit
que si elle le nomme.

**Le besoin.** La watch lit son workspace ; une règle peut devoir en lire un second, d'un autre tenant, par
une délégation qu'un autre lot pose (aucun code d'authentification ici : le même client, le même
détecteur). Ce second workspace ne sert qu'aux règles qui le nomment (`monitoring_backend: dir_tenant`).

**Le mécanisme : une clé réservée** (`DEDICATED_BACKENDS`), lue par son nom, casse et blancs ignorés. Un
champ de config (« nommé seulement ») ne fermerait pas le premier piège : une règle qui nomme `dir_tenant`
alors que la config ne le déclare pas n'a rien à lire pour savoir qu'il est dédié — seul le nom le dit.

- **La config** (`glorfindel/config.py`) range un backend au nom réservé à part, dans `dedicated_backends`,
  jamais dans `monitoring_backends` : la découverte, l'enquête, la santé, la préparation, les propositions
  de règle et le doctor lisent cette liste-là et ne le voient jamais — un lecteur à venir non plus (un
  défaut fermé). Seul `detection_rules.load_config` le lie, à la règle qui le nomme.
- **Jamais un candidat implicite** : une règle qui ne nomme aucun backend ne le prend jamais, et un second
  backend `azure_monitor` réservé ne rend ambiguë aucune règle livrée (`candidate`).
- **Jamais de repli** : une règle qui nomme un backend dédié que la config ne déclare pas est désactivée,
  et dit (`missing_note`) — elle ne retombe jamais sur le workspace de la watch, où elle ne trouverait
  jamais rien (un faux négatif silencieux).
- **Illisible, dit illisible** : une requête qui échoue sur un workspace dédié (pas de délégation, droit
  refusé, introuvable) est dite ainsi dans l'état des règles (`poll_error`), jamais « aucune
  correspondance ».

Dormant : sans backend au nom réservé dans la config, aucune règle ne change, ni ce que la watch
interroge. Rien ici n'atteint le modèle.
"""
from __future__ import annotations

DEDICATED_BACKENDS = frozenset({"dir_tenant"})


def is_dedicated(name) -> bool:
    """Le nom d'un backend dédié — casse et blancs ignorés : `DIR_TENANT` en est un (il ne retombe jamais
    sur un autre workspace), même si la config l'écrit autrement."""
    return str(name or "").strip().lower() in DEDICATED_BACKENDS


def card_tenant(rule) -> str:
    """IR1ca (#1491) : le tenant d'une carte de cette règle — le nom du backend dédié qu'elle lit (`dir_tenant`,
    en minuscules), « » (le tenant de la watch) sinon. Le RulePoller le pose sur le signal (`context.tenant`) :
    le plan d'une carte d'identité ne lit jamais pour elle le Graph du tenant de la watch
    (`graph.reader_for`)."""
    name = getattr(rule, "monitoring_backend_name", "")
    return str(name).strip().lower() if is_dedicated(name) else ""


_TENANTS: dict[str, str] = {}


def remember(rules) -> None:
    """IR1ca : le tenant de chaque règle que la watch interroge, par son nom (le RulePoller, à sa création) —
    ce que Verify lit pour une carte écrite avant IR1ca, dont le plan ne dit pas son tenant."""
    global _TENANTS
    _TENANTS = {str(r.name): card_tenant(r) for r in rules or [] if getattr(r, "name", "")}


def tenant_of_rule(name) -> str | None:
    """Le tenant d'une règle que la watch interroge (« » le sien), None quand elle ne l'interroge pas : la
    provenance d'une carte n'est alors pas sûre."""
    return _TENANTS.get(str(name or ""))


def candidate(backend) -> bool:
    """Un backend qu'une règle qui ne le nomme pas peut prendre (le seul de son type) : jamais un dédié."""
    return not is_dedicated(getattr(backend, "name", ""))


def alike(name, backends_by_name: dict):
    """The dedicated backend `name` designates when the config writes it in another case (`DIR_TENANT` for
    `dir_tenant`), None otherwise — a name that is not reserved never matches here."""
    if not is_dedicated(name):
        return None
    want = str(name).strip().lower()
    return next((b for n, b in backends_by_name.items() if str(n).strip().lower() == want), None)


def missing_note(rule_name: str, backend_name: str) -> str:
    """La raison d'une règle désactivée : elle nomme un backend dédié que la config ne déclare pas."""
    return (f"rule '{rule_name}': dedicated backend '{backend_name}' absent from glorfindel-config.yaml "
            "(dedicated_backends) — rule disabled; a dedicated backend is never replaced by another "
            "workspace (TEN3)")


def data_plane_note(rule_name: str, backend_name: str) -> str:
    """Une règle du plan des données liée à un backend dédié : la découverte ne le lit pas, aucune VM n'y
    est surveillée — ses lignes n'ont rien sur quoi s'ancrer, aucune ne fait une carte. Dit au chargement."""
    return (f"rule '{rule_name}': bound to the dedicated backend '{backend_name}', which the discovery "
            "never reads — a rule of the data plane watches no VM there: none of its rows makes a card (TEN3)")


def poll_error(rule, exc) -> str:
    """Ce que l'état des règles (`rule_status.json`, `last_error`) dit d'une requête qui a échoué : sur un
    workspace dédié, qu'il est illisible — jamais « aucune correspondance » ; ailleurs, l'erreur telle quelle
    (inchangé)."""
    name = getattr(rule, "monitoring_backend_name", "")
    if is_dedicated(name):
        return (f"dedicated workspace '{name}' unreadable (no delegation, access refused or not found) — "
                f"nothing read, not 'no match': {exc}")
    return str(exc)
