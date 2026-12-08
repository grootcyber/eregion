# Les contrats publics, figés et versionnés (CTR1, #1342) — conception

_Note de conception, sans code, 30/11. Un critère de la 1.0 (`ROADMAP.md:76`) : « Contrats publics figés
et versionnés : signaux, schéma d'expérience, catalogue, interface de fournisseur. » Et plus haut
(`ROADMAP.md:72`) : « En 0.x, schémas, signaux et interface peuvent encore changer ; la 1.0 les fige. »
Aucun lot ne le portait. La note fait l'inventaire, lu dans le code de `main` (`b049e62b`, 30/11),
dit ce que « figé et versionné » voudrait dire pour chacun, et pose les questions. **Tranché le
30/11** : Jonathan a répondu aux douze questions du §6, toutes sur l'option recommandée (« Les
réponses de Jonathan (30/11) ») ; ce qui porte « proposé » ci-dessous est décidé, et le découpage du
§7 tient tel quel. CTR2 en a posé le registre (§7). Deuxième tour,
après la relecture du 30/11 : le compte de l'interface de fournisseur refait (§2.4), DEF1 remis à sa
place (§2.1), la décision de #165 dite (§2.2, Q7), deux questions ajoutées (Q6, Q12). Troisième tour : la règle de compatibilité
remise en question (Q3), avec le resserrement de sûreté à part ; la porte de `make release` avant le gel
(CTR6) ; une table d'empreintes par contrat._

---

## 0. En bref

- **Aucun des quatre contrats ne porte de version qui bouge.** Les deux schémas disent « v1 » dans leur
  `$id` depuis le 14/10, et ont changé en onze commits sans que ce « v1 » bouge. Le catalogue dit
  `version: "1.0"` depuis le 30/06, en treize changements, et personne ne lit ce champ. Les signaux et
  l'interface de fournisseur n'ont aucun numéro.
- **Le vrai contrat n'est pas toujours là où on le cherche.**
  - Celui des signaux est l'admission de la watch (`glorfindel/signal_origin.py`), pas la classe
    `Signal`.
  - Celui de l'interface de fournisseur déborde largement de `CloudConnector` (au 30/11) : le cœur appelle onze
    méthodes qu'elle ne déclare pas, passe un argument qu'une signature déclarée n'a pas, et lit par
    `getattr` quatorze crochets propres à Azure ; il lit trois attributs, et en pose un quatrième (§2.4).
  - Celui du schéma d'expérience a deux validateurs : le JSON Schema, lancé en CI seulement, et le
    parseur d'Annatar, écrit à la main, qui tourne au run.
- **Le dépôt a déjà la forme qu'il faut, ailleurs.** Le rapport de run porte `run_format: 1` et lit un
  rapport sans ce champ comme `0` (C1). Les formats signés portent leur domaine
  (`eregion.watch-beat/1`, `eregion.action-request/1`). Les zones qui parlent au modèle sont figées
  par une empreinte (`USER_SHA256`). Il s'agit de reprendre ces formes, pas d'en inventer.
- **Proposé** :
  - un numéro par contrat, indépendant de la version d'Eregion ;
  - un ajout ne casse rien, une casse change le majeur ; un resserrement de sûreté des signaux, à
    part, un mineur annoncé (Q3) ;
  - un test d'empreinte, rouge si un contrat change sans son numéro, et des échantillons de la version
    figée que le lecteur doit toujours lire ;
  - les schémas publiés sur le site ;
  - une ligne de CHANGELOG qui nomme chaque changement de contrat, vérifiée par `make release`.
- **Le découpage proposé** : cinq lots, CTR2 à CTR6, de 13 à 15 jours de travail, dont 8 à 9 sur le
  chemin critique (CTR2, CTR5, CTR6).

---

## 1. Ce que « public » veut dire ici

Un contrat est public quand quelqu'un qui n'écrit pas le code d'en face en dépend. Cinq sortes de
lecteurs passent ces frontières, et la règle de compatibilité dépend d'eux :

| Qui | Exemple | Ce qui compte |
|---|---|---|
| un autre composant, à la même version | Annatar écrit une ligne de signal, la watch du même hôte la lit | rien ne casse dans le dépôt : un test de parité suffit |
| un autre hôte, à une autre version | Imladris (anciennement H0) déployé d'abord, Orodruin ensuite (`infra/orodruin/README.md:79-82`, « Le passage ») | un lecteur plus récent lit un écrit plus ancien ; un lecteur plus ancien refuse fermé, et le dit |
| une bibliothèque publique épinglée | Atomic Red Team, Stratus Red Team, appelés par `engine_ref` | l'identifiant est le leur ; l'épingle (`PIN`) tient leur contrat, pas le nôtre |
| un opérateur ou un client | un scénario écrit à la main, la couverture lue dans la console | ce qu'il a écrit hier se lit encore demain, ou on lui dit pourquoi |
| un contributeur | un adaptateur de fournisseur, une source de détection | une signature stable, une doc qui dit la vraie signature |

**Ce qui n'est pas un contrat public** (proposé) : les `Signal` que la watch construit elle-même (ceux du
RulePoller, et demain ceux de DEF1, §2.1) et leur contexte, l'état de `~/.glorfindel/`, la ligne de debug
du cycle, les routes de la console. Ils changent avec le code qui les écrit et qui les lit, dans le même
processus ou la même image.

---

## 2. L'inventaire, lu dans le code de `main`

Lu le 30/11 sur `b049e62b`. Les lignes citées sont celles de ce commit.

### 2.1 Les signaux

| | |
|---|---|
| **Où il vit** | l'enveloppe : `eregion_core/signals.py:30-41`, la classe `Signal`, dix champs (`signal_id`, `timestamp`, `provider`, `resource_id`, `resource_type`, `ttp`, `severity`, `event`, `raw_signal`, `context`). **Le contrat effectif** : ce que la watch admet, `glorfindel/signal_origin.py` — les événements (`CHANNEL_EVENTS`, `:59`), les champs de chacun (`_FIELDS`, `:62-71`), les champs de tête (`_TOP`, `:72`), la forme d'un identifiant de run (`_RUN_ID`, `:74`), les gravités (`SEVERITIES`, `:80`), les bornes d'`attack_time` (`:91-92`) et des durées (`DURATION_BOUNDS_S`, `:120`), les techniques connues (`known_techniques`, `:151`, lues dans le catalogue). Le fichier : `runs/annatar/<run_id>_signals.jsonl` (`eregion_core/runs_layout.py:20-22`). |
| **Qui le produit** | Annatar : `annatar/signals/emitter.py:59-84` ; `attack_started` en trois endroits (`annatar/runner/engine.py:457`, `:601`, `:851`), avec `attack_time`, `detection_timeout_s`, `detection_max_s` ; `detection_missed` (`:1243`). Gothmog écrit le même gabarit, en dictionnaire et non par la classe (`gothmog/signals/emitter.py:32-48`), dans `runs/gothmog/` (ci-dessous). Glorfindel lui-même : `recovery_complete`, par `glorfindel restore --wait`, jamais par le canal (`glorfindel/signal_origin.py:30-36`). |
| **Qui le lit** | la watch, par le canal `runs/annatar/` (`glorfindel/watch/runs_channel.py:19-54`) ; `glorfindel respond <fichier>` (`glorfindel/cli.py:236-265`, `glorfindel/signals.py:9-22`) ; le fil de la console (`eregion_console/api.py:1123`, le répertoire d'Annatar seul) ; la TUI (`glorfindel/tui.py:522`). Au-dehors : personne. Les signaux ne passent aucun hôte : le canal d'exercice porte le rapport d'un run, jamais ses signaux (`eregion_core/exercise_channel.py:86-88`). |
| **Ce qui le teste** | `tests/unit/test_signal_origin.py:84` (`test_the_inventory_of_the_injectors_is_the_channels`) : lit `annatar/runner/engine.py` par son arbre syntaxique, et exige que chaque événement émis, avec chacun de ses champs, soit ce que le canal admet ; `:41`, `:48`, `:68`, `:78` : l'admission ; `:282` : `respond` ne se porte garant d'un `recovery_complete` que dans le répertoire du défenseur ; `tests/unit/test_signals.py` : l'émetteur ; `tests/unit/test_runs_channel.py` : le canal. Rien ne fige la forme d'une version à l'autre. |
| **Sa version** | aucune. Ni champ dans la ligne, ni constante, ni doc. |
| **Son histoire** | né le 22/05 dans `annatar/signals/schema.py` (`1821c9a0`), des gravités de techniques ajoutées le 25/05 (`f30ee74e`), déplacé dans le cœur partagé le 27/10 (D1, `b6408c5a`). L'admission, elle, a changé sept fois du 28/10 au 18/11 : SEC3 (`3390d4b2` : seuls deux événements admis ; `attack_adapted` retiré), SEC4a (`addffedc` : `attack_time` borné), SEC4c (`8c43202d`), SEC8 (`9c4e8c59` : durées bornées, techniques connues seules, espace de travail de la config seul), SEC16 (`a6a70657`), SEC18 (`615e9bb0` : un répertoire par écrivain), SEC-F (`8b830ca0` : la gravité, l'identifiant de signal et le type de ressource d'une forme bornée). Chacun a resserré ce qui est admis ; aucun ne s'est vu dans un numéro. |

**Ce que l'inventaire montre** :
- **Deux lecteurs, deux règles.** Le canal ignore un champ inconnu (`glorfindel/watch/runs_channel.py:22-28`,
  « so a field added by a newer Annatar can't make Signal(**data) raise »). `glorfindel respond` construit
  `Signal(**data)` tel quel (`glorfindel/signals.py:21`) : un champ de tête inconnu lève une erreur, et
  n'importe quel événement passe, `detection` compris (c'est l'exemple du README, `README.md:416-424`).
- **`respond` porte un chemin de SEC3 que le canal n'a pas** : un `recovery_complete` lu dans
  `~/.glorfindel/recovery_signals/`, que seul `glorfindel restore` écrit, est garanti par la watch et peut
  lever une isolation (`glorfindel/cli.py:251-258`, `in_recovery_dir`, `vouch` ; `signal_origin.py:30-36`).
  Le canal, lui, le refuse toujours. Un `respond` qui lirait « comme le canal » casserait ce chemin.
- **Les lignes de Gothmog ne sont lues par personne.** Elles portent `severity: "info"`, hors de
  `SEVERITIES` (`gothmog/signals/emitter.py:41`), `ttp: ""` (`:39`), et quatre événements hors de
  `CHANNEL_EVENTS` : `fault_started`, `fault_ended`, `steady_state_restored`, `revert_failed`
  (`gothmog/runner/engine.py:447`, `:503`, `:532`). La watch ne lit pas `runs/gothmog/`, le fil de la
  console ne lit que le répertoire d'Annatar, et l'analyse ne lit de Gothmog que ses rapports
  (`analysis/containment.py:664-677`). Aucun lecteur de ces quatre événements hors de `gothmog/` et des
  tests (relevé par `git grep` le 30/11). Un mutant garde seulement leur répertoire (SEC18,
  `scripts/mutation_check.py:397-398`). Q6.
- **DEF1 ne fait passer aucun signal par un hôte.** Sa conception construit l'alerte en `Signal` dans la
  watch même, « comme une ligne du RulePoller, jamais par le canal `runs/` »
  (`docs/design/alertes-hebergeur.md:36-37`), et « aucun fichier d'Imladris ne porte l'alerte »
  (`:250-254`). Ces `Signal` sont internes à la watch : la ligne du canal (Q5.1) ne les figerait pas.
  Le seul écrivain extérieur concevable est un injecteur tiers, qui n'existe pas et qu'aucun lot ne
  prévoit : une hypothèse.
- **La gravité vient d'une table d'Annatar** (`eregion_core/signals.py:12-27`), une donnée plus qu'un
  contrat : la watch n'en prend que la forme (`SEVERITIES`), jamais l'urgence seule (SEC-E).

### 2.2 Le schéma d'expérience

| | |
|---|---|
| **Où il vit** | `schemas/experiment.schema.json` : `$id` en `…/experiment.schema.v1.json` (`:3`), `additionalProperties: false` à la racine (`:8`), `schema_version` facultatif et constant à `"1"` (`:10`), **requis depuis CTR4**, `kind` (`technique` par défaut, `:12`), `status` (`implemented` ou `planned`, `:32` : `proven` refusé ici aussi, §2.3 ; admis depuis CTR4). Le validateur : `eregion_core/experiment.py:61-71`. L'ancien `schemas/scenario.schema.json` reste, sans `$id`, cité pour l'autocomplétion de l'éditeur (`CONTRIBUTING.md:119`, `README.md:768`) ; depuis CTR4, un simple renvoi vers le schéma d'expérience (§7, « CTR4, en place »). |
| **Qui le produit** | les scénarios d'Annatar, écrits à la main (`annatar/scenarios/azure/`, douze fichiers) ; le synthétiseur des campagnes (`annatar/campaign/synthesizer.py:287`, `schema_version: "1"`) ; les pannes de Gothmog (`gothmog/experiments/`, quatre fichiers, chacune avec son `status`) ; demain, un opérateur ou un client (`CONTRIBUTING.md`, « How to add a scenario »). |
| **Qui le lit** | Annatar, par son propre parseur (`annatar/runner/parser.py`, `validate`) ; Gothmog, par son moteur (`gothmog/runner/engine.py`, `load_fault`) et ses sondes (`gothmog/probes.py:3`), dans l'image d'Annatar (`annatar/Dockerfile:52`). Les bibliothèques publiques lisent `engine_ref`, leur propre identifiant. **Depuis CTR4, le schéma s'applique au run** (Annatar, Gothmog), jamais au plan, par choix (M120), et `schemas/` est dans l'image (§7, « CTR4, en place »). |
| **Qui le lisait, avant CTR4** (relevé du 30/11, CTR1) | **Le JSON Schema ne tournait qu'en CI, et c'était une décision** : la relecture de #165 a refusé qu'il tourne au plan (« the plan must not depend on either […] The E1 schema is checked by the tests above — never at plan time », `tests/unit/test_campaign_synthesizer.py:256-262`, `test_atomic_synthesizes_without_jsonschema`), et le mutant M120 tue un synthétiseur qui validerait par `jsonschema` (`scripts/mutation_check.py:546-552`) ; `eregion_core/experiment.py:11-13` le redisait. Annatar lisait par un parseur écrit à la main (`annatar/runner/parser.py:81`). La raison donnée alors, une image qui n'a « ni `jsonschema` ni `schemas/` », n'était plus vraie qu'à moitié : `jsonschema` est une dépendance déclarée des images depuis HY1 (`pyproject.toml:41-43`, verrouillée dans `requirements/annatar.txt` et `requirements/glorfindel.txt`), mais `schemas/` n'était copié dans aucune (`annatar/Dockerfile:46-66`, `glorfindel/Dockerfile:45-66`) ni monté par compose. |
| **Ce qui le teste** | `tests/unit/test_experiment_schema.py:31` (chaque scénario d'Annatar valide), `:163` (chaque panne déclarée), `:176` (un champ inconnu refusé), `:41` (`test_schemas_are_versioned` : l'`$id` finit par `.v1.json`, le titre par `v1`, `schema_version` vaut `"1"` — il échoue si le numéro bouge, jamais si la forme bouge sans lui) ; `tests/unit/test_campaign_synthesizer.py:184`. |
| **Sa version** | « v1 » dans l'`$id` et le titre ; `schema_version: "1"` porté par sept des douze scénarios d'Annatar et par les quatre pannes ; absent des cinq scénarios les plus anciens (`account-creation.yaml`, `data-exfiltration.yaml`, `lateral-movement.yaml`, `privilege-escalation.yaml`, `ransomware-vm.yaml`), qui le reçoivent avec CTR4 : depuis, toutes les expériences livrées le portent, et il est requis. |
| **Son histoire** | onze commits sur les deux schémas du 14/10 au 15/11, « v1 » jamais bougé : E1 (`9d05b1ad`, 14/10), sa relecture (`693bb591`), R1 (`e191adae`, `07c20628` : une sonde faite d'espaces refusée), G1 (`f7398245` : `effect`, `during`), SEC14 (`b8e65c3b` : `script_sha256`), REN1 (`3f037ca3` : l'`$id` suit le compte renommé), VM3 (`5a6abd4a` : `engine_args`, `revert`), VM3b (`003c94cb` : `requires_probe` **devient requis**, un resserrement qui refuse ce que VM3 acceptait), R2a (`3f6ae335` : `graph_probe`), RID2 (`bb1e96cd` : une cible `entra_id` sans groupe). Des ajouts surtout, et un resserrement au moins. |

### 2.3 Le catalogue

| | |
|---|---|
| **Où il vit** | `technique_catalog.yaml` (son champ `version: "1.0"`, `:70`) ; son schéma, `schemas/technique_catalog.schema.json` (`$id` en `.v1.json`, `:3` ; `version` requis, une chaîne quelconque, `:13`) ; les statuts : `implemented` ou `planned` au schéma, pour une technique (`:59-64`) comme pour une panne (`:403-408`), et `proven` dans le code (`eregion_core/experiment.py:30-42`, `READY_STATUSES`, `is_ready`). |
| **Qui le produit** | les sessions, à la main : Annatar pour les techniques, Gothmog pour les pannes (liste `faults:` à part). |
| **Qui le lit** | le planificateur et la garde du destructif d'Annatar (`annatar/campaign/catalog.py:150`, `catalog_destructive`) ; l'écriture de règles de Glorfindel (`glorfindel/detection_authoring.py:62-69`) ; l'admission du canal (`glorfindel/signal_origin.py:151-163`, une technique inconnue du catalogue et des règles est refusée) ; la matrice de couverture de la console (`eregion_console/coverage.py:8`) ; le plan d'un exercice (`eregion_core/exercise_plan.py:46`) ; l'analyse (`analysis/triage.py:64`) ; le banc (`scripts/bench_run.py:213`). Il est copié dans les images (`glorfindel/Dockerfile:60`, `annatar/Dockerfile:56`) et monté en lecture seule par compose (`docker-compose.yml:272` et quatre autres). Au-dehors : le client le lit dans la console, comme couverture. |
| **Ce qui le teste** | `tests/unit/test_experiment_schema.py:37` (le catalogue valide), `:205` à `:230` (les pannes à part, invisibles des deux chargeurs de techniques) ; `tests/unit/test_catalog_ready.py` (`proven` compte comme `implemented`, jamais `planned`) ; l'empreinte des scripts (`script_sha256`, `tests/unit/test_injector_guards.py`). |
| **Sa version** | `version: "1.0"` dans le fichier, inchangé depuis sa création le 30/06 (`79cf4f7b`) ; lu par aucun code (aucune lecture de ce champ dans `annatar/`, `glorfindel/`, `gothmog/`, `eregion_core/`, `eregion_console/`, `analysis/`). « v1 » dans l'`$id` du schéma. Depuis CTR4 : `version: "1"`, le majeur, lu par chaque lecteur, un autre refusé. |
| **Son histoire** | treize changements du 30/06 au 21/11, dont les pannes (G0, `aebcf621`), R1 (`07c20628`), G1 (`f7398245`), SEC14 (`b8e65c3b`), VM3 et VM3b, R2a, RID2, G1c (`7e22516b` : deux pannes passent `implemented`), G1f (`1d2ee0ab`). Le statut `proven` (STM1g, 0.6.2) est compris par tous les lecteurs, mais les deux schémas le refusent encore : ni une entrée du catalogue ni une expérience ne peut l'écrire (V31, #892). |

**Ce que l'inventaire montre** : le catalogue mêle deux choses qui vieillissent autrement. **Sa forme**
(les champs, le sens des statuts, la forme d'un identifiant) est un contrat. **Ses entrées** (une
technique de plus, une panne qui passe `implemented`) sont des données : elles changent chaque
semaine, et un lecteur plus ancien les lit sans peine.

### 2.4 L'interface de fournisseur

| | |
|---|---|
| **Où il vit** | `glorfindel/providers/interface.py` : `Capability` (`:17-28`), `ProviderCapabilities` (`:31-48`), les quatre noms du vocabulaire commun (`:52-55` : `network_quarantine`, `network_rules`, `session_drain`, `restore_point`), `capabilities_of` (`:58-72`), `DetectionConnector` (`:75-124`), `CloudConnector` (`:127-266` : dix méthodes abstraites, sept avec un défaut). Les déclarations : `glorfindel/providers/azure/capabilities.py:18-40`, `glorfindel/providers/aws/capabilities.py:23-44`. Le registre des sources : un dictionnaire fermé, `glorfindel/detectors.py:19-23`, et `detector_for` (`:55`). |
| **Qui le produit** | les adaptateurs : `AzureConnector` (`glorfindel/providers/azure/connector.py:41`), `AwsConnector` (`glorfindel/providers/aws/connector.py:35`, écrit contre un monde simulé, MC1) ; les sources : `AzureMonitorDetector` (`glorfindel/providers/azure/monitor.py:18`), `AzureActivityDetector` (`activity.py:293`), `AzureEntraDetector` (`entra.py:237`). Les faux mondes des tests : `tests/unit/fake_azure.py:210`, `tests/unit/fake_aws.py:110`. |
| **Qui le lit** | le cœur neutre de Glorfindel (`glorfindel/response/`, `glorfindel/agent.py`, la watch) ; la préparation, qui lit les droits déclarés (`glorfindel/readiness.py`) ; la console (`eregion_console/api.py`). Au-dehors : un contributeur qui écrit un adaptateur (`CONTRIBUTING.md:79-112`, « How to add a detection source », « How to add a cloud provider » ; `README.md:778-841`). Aucun adaptateur hors du dépôt : rien ne charge un adaptateur qui n'est pas dans le registre. |
| **Ce qui le teste** | `tests/unit/test_provider_boundary.py:98` (aucun SDK hors de son adaptateur ; aussi étape CI), `:125` et `:133` (la dette connue ne fait que baisser), `:151` (les droits déclarés par Azure sont ceux que lit `check_permissions`), `:164` (chaque connecteur déclare ses capacités), `:220` (la préparation lit la déclaration) ; `tests/unit/test_invariants_aws.py:1318` (la machine à invariants sur le faux AWS). Rien ne fige une signature. |
| **Sa version** | aucune. La docstring de `Capability` dit seulement « `name` is stable » (`:20`). |
| **Son histoire** | né avec A1 et MC0 le 26/10 (`18df2d61`), changé dix fois jusqu'au 02/12 : AL1 (`a1c5f39a` : `plane` des sources), C2 (`c528c508` : le plan des identités), SEC4c (`8c43202d` : `before_attack_time` devient exigé, sans quoi un restore est refusé — un resserrement du sens, la signature inchangée), REC1 (`9d5eacb0` : `observed_restore`), LEV2 (`3792c8e6` : `observed_actors`, `observed_rights`), MID1 (`87b5018b` : `set_aside`), DOS4 (`21cd56f0` : `dossier_reads`), RSM3 (`34f230c0` : `vm_gone`), DET1 (02/12 : `vm_power`), puis LEV3 (02/12 : `door_excused`, les excuses des gestes de la porte, un défaut qui n'excuse rien). Neuf ajouts avec un défaut, un resserrement. |

**Ce que le cœur demande à un connecteur, au-delà de l'interface.** Relevé le 30/11 par `git grep` des
`connector.<nom>` et des `getattr(connector, "<nom>")` hors de `glorfindel/providers/`. Chaque nom n'est
défini que dans l'adaptateur Azure, sauf `recent_changes`, qu'a aussi l'adaptateur AWS
(`aws/connector.py:64`).

| Sorte | Nom | Où le cœur le lit | Où Azure le définit |
|---|---|---|---|
| appel direct | `check_permissions` | `glorfindel/audit.py:429`, `glorfindel/readiness.py:123` | `azure/readers.py:107` |
| appel direct | `check_nsg_access` | `audit.py:556`, `readiness.py:203`, `glorfindel/posture.py:321` | `readers.py:238` |
| appel direct | `check_backup_points` | `audit.py:618`, `posture.py:260` | `azure/backup.py:248` |
| appel direct | `check_compute_access` | `audit.py:698` | `readers.py:451` |
| appel direct | `list_backup_items` | `posture.py:143` ; la console, `eregion_console/api.py:2188` | `backup.py:331` |
| appel direct | `vm_os` | `readiness.py:195` | `readers.py:194` |
| appel direct | `vm_power` (DET1, 02/12 : ajouté avant le gel, la ligne 1.0 de la table réécrite) | `glorfindel/detection_reliability_cli.py:62` | `azure/power.py:21` |
| appel direct | `plan_probation_rule` (LEV4, 04/12 : ajouté avant le gel, la ligne 1.0 de la table réécrite ; défaut : nécessaire et non posable, la levée retenue) | `glorfindel/lift_facts.py:198` (`ports_plan`) | `azure/probation_rule.py:66` |
| appel direct | `place_probation_rule` (LEV4 ; défaut : retenue, rien d'écrit) | `glorfindel/probation.py:162` (`place_ports`) | `probation_rule.py:110` |
| appel direct | `remove_probation_rule` (LEV4 ; défaut : rien de retiré, dit) | `probation.py:353` (`end`) | `probation_rule.py:161` |
| appel direct | `probation_rule_state` (LEV4 ; `present`, `absent`, `displaced` — là, mais hors de sa place depuis la pose (sa préséance, l'adresse ou le sous-réseau de sa carte, une carte ajoutée qu'Internet atteint) : une alerte, jamais déplacée — ou `unknown` ; défaut : `unknown`, jamais `present`) | `glorfindel/reassert_probation.py:64` (`_one`) | `probation_rule.py:182` |
| appel direct | `sweep_vm_rules` | `glorfindel/cli.py:1605`, `:1626` | `azure/sweep.py:36` |
| appel direct | `remove_orphan_rule` | `glorfindel/orphans.py:223` | `sweep.py:442` |
| appel direct | `lift_unreadable` (BLK1c, 05/12 : ajouté avant le gel, la ligne 1.0 de la table réécrite ; ce qu'une levée par Glorfindel seul ne lit pas avant de retirer, en lecture seule ; défaut : non vérifiable, la levée retenue, ses règles gardées) | `glorfindel/internet_lift.py` (`_judged_again`) | `azure/unblock.py` (`lift_unreadable`) |
| appel direct | `recent_changes` | `glorfindel/reassert.py:99` | `readers.py:203` |
| appel direct | `enquiry_reads` | `glorfindel/enquiry/lecteur.py:151` | `azure/dossier_reads.py:95` |
| appel direct (et `getattr`, et `provided`) | `private_ip_owners` | `glorfindel/watch/rules.py:28` ; par `getattr`, `glorfindel/agent.py:3259` ; par `provided`, `glorfindel/probation_displaced.py:43` | `readers.py:160` |
| appel direct, console seule | `list_nsgs` | `eregion_console/api.py:2205` | `readers.py:331` |
| argument hors signature | `observed_actors(…, rules_at_isolation=…)` | `glorfindel/door_facts.py:87-88`, `glorfindel/lift_cli.py` (`glorfindel door`), `glorfindel/lift_facts.py` (`read_door`) ; déclaré `observed_actors(self, resource_id, since, until="", disks=())` (`interface.py:222`) | `azure/door.py:250` |
| crochet `provided` (`getattr` au relevé) | `find_dormant_isolations` | `glorfindel/dormant_isolations.py:134` | `azure/dormant.py:74` |
| crochet `provided` (`getattr` au relevé) | `followed_drains`, `superseded_drains`, `forget_superseded`, `drop_drain`, `drain_asked_at`, `follow_drain` (six) | `glorfindel/drain_watch.py:132`, `:154`, `:155`, `:171`, `:196`, `:203`, `:254` | `azure/run_command.py:111-163` |
| crochet `provided` (`getattr` au relevé) | `nic_left_addresses`, `vm_left_addresses` | `orphans.py:142`, `:144` ; `nic_left_addresses` aussi à `glorfindel/probation_displaced.py:65` | `readers.py:472`, `:488` |
| crochet `provided` (`getattr` au relevé) | `find_orphan_rules` | `orphans.py:248` | `sweep.py:280` |
| crochet `provided` (`getattr` au relevé) | `nsg_listing` | `reassert.py:248` | `sweep.py:234` |
| crochet `provided` (`getattr` au relevé) | `find_altered_quarantines` | `glorfindel/reassert_quarantine.py:69` | `azure/quarantine.py:431` |
| crochet `provided` (`getattr` au relevé) | `read_quarantine`, `outside_subscription` | `reassert_quarantine.py:102` | `sweep.py:256`, `:243` |
| crochet `provided` | `drain_blocked_ip` (ISO6b, 07/12 : ajouté avant le gel, la ligne 1.0 de la table réécrite ; défaut `NotProvided`, la coupure `unsupported`, le blocage non vérifié) | `glorfindel/block_cut.py:98` (`provided`) | `azure/block_drain.py:86` |
| crochet `provided` | `isolate_withholding` (ISO10b, 07/12 : ajouté avant le gel, la ligne 1.0 de la table réécrite ; l'isolement qui retire de l'accès forensique de cette isolation les sources forensiques du signal ; défaut : non suivi, l'isolement de toujours, la note dit qu'il ne tient pas contre l'adresse) | `glorfindel/response/forensic_source.py` (`isolate`), lu par `agent.py` (`execute_action`), `queue_watch.py` et `action_breaker.py` | `azure/forensic_withhold.py` (`isolate_withholding`) |
| crochet `provided`, lu sur la classe | `perimeter_nsg_now` (RSM3 ; déclaré par CTR5b, 07/12, avant le gel, la ligne 1.0 de la table réécrite ; le NSG que porte maintenant le sous-réseau de la carte primaire, demandé avant qu'une repose écrive une paire du périmètre ; défaut : non suivi, la repose ne demande rien, comme avant — jamais « aucun NSG », qui ferait refuser chaque repose, ni le NSG enregistré, une vérification qui n'en serait pas une) | `glorfindel/reassert_gone.py:151` (`refused_elsewhere`, `provided(connector, "perimeter_nsg_now", on_class=True)`) | `azure/perimeter.py:265` |
| crochet `provided`, lu sur la classe | `migrate_grouped` (BLK2b4, 08/12 : ajouté avant le gel, la ligne 1.0 de la table réécrite ; le déplacement des blocages par adresse d'une VM dans sa paire groupée, dans tous les modes, la forme seule, jamais un blocage, BLK2-Q1 ; défaut : non suivi, rien ne bouge, les paires par adresse restent — la forme d'un adaptateur sans paire groupée) | `glorfindel/response/grouped_migration.py` (`migrate_pass`, `provided(connector, "migrate_grouped", on_class=True)`), lu par `glorfindel/watch/passes.py` avant la réaffirmation | `azure/grouped_migrate.py` (`migrate_grouped`) |
| attribut | `dry_run`, `read_only` (déclarés, `glorfindel/providers/interface.py:203-204`) | `agent.py:2074`, `audit.py:80`, `:92`, `:429`, `:634`, `glorfindel/block_cut.py:95`, `cli.py:406`, `dormant_isolations.py:135`, `drain_watch.py:97`, `glorfindel/gestures.py:194`, `orphans.py:249`, `:270`, `posture.py:124`, `glorfindel/probation.py:365`, `glorfindel/probation_end.py:63`, `glorfindel/queue_watch.py:226`, `readiness.py:242`, `reassert.py:249`, `glorfindel/reassert_probation.py:41`, `glorfindel/release_precondition.py:259` ; `read_only` aussi par `glorfindel/watch/` (`breaker_tasks.py:29`, `housekeeping.py:114`, `internet_expiry_tasks.py:28`, `probation_tasks.py:25`) | l'adaptateur |
| attribut | `account_id` (le nom public qui remplace `_subscription_id`, CTR5 ; déclaré, `interface.py:205`) | `cli.py:1395`, `readiness.py:234` | l'adaptateur |
| attribut posé | `explicit_credential` | posé par `glorfindel/restore_executor.py:531`, sur un `AzureConnector` construit là | lu par l'adaptateur, `azure/connector.py:139` ; sa valeur construite par la fonction `explicit_credential`, `:230` |
| attribut posé | `grouped_host` (BLK2b2, 07/12 : ajouté avant le gel, hors contrat, la ligne 1.0 de la table réécrite ; qui fait autorité sur une paire groupée, BLK2-Q5) | posé par `glorfindel/grouped_host.py` (`mark`), sur l'`AzureConnector` que la CLI construit | lu par l'adaptateur, `azure/grouped_guards.py` (`_away_check`) |

**En tout** (recompté le 07/12 sur `glorfindel/providers/declared.py`) : dix-sept méthodes de la table
appelées directement par Glorfindel (dix-huit avec `list_nsgs`, de la console seule), un argument hors
d'une signature déclarée, dix-huit crochets, cinq attributs (`grouped_host` ajouté par BLK2b2, hors
contrat) ; plus aucune lecture que l'interface ne déclare pas (`perimeter_nsg_now` l'est depuis CTR5b,
ci-dessous). Les vérifications et lectures déclarées
(`Verifications`) sont vingt : ces dix-sept, et `control_topology`, `client_network`, `permission_mode`
(CTR5, ci-dessous). Les dix-huit crochets (`Hooks`) : les quatorze de l'inventaire, `drain_blocked_ip`
(ISO6b), `isolate_withholding` (ISO10b), `perimeter_nsg_now` (RSM3, déclaré par CTR5b) et
`migrate_grouped` (BLK2b4). Depuis CTR5, le
cœur les lit tous par `provided(connector, nom)` (`glorfindel/providers/interface.py:118`), plus aucun par
`getattr` : `provided` rend `None` quand l'adaptateur garde le défaut de l'interface (celui qui lève
`NotProvided`), et la passe qui le lirait ne fait rien. Restent lus par `getattr`, avec un repli, quatre
membres, tous déclarés dans l'interface, chacun avec un défaut : `private_ip_owners` (`agent.py:3259`),
`permission_mode` (`glorfindel/watch/startup.py:187`), `vm_gone` (`glorfindel/reassert_gone.py:43`) et
`door_excused` (`glorfindel/lift_facts.py:116` ; défaut : `interface.py:305`, LEV3).
**`perimeter_nsg_now`** (RSM3) se lit **sur la classe** : `provided(connector, "perimeter_nsg_now",
on_class=True)` (`glorfindel/reassert_gone.py:151`, `refused_elsewhere`). Avant CTR5b, la remise le lisait
par `getattr(type(connector), "perimeter_nsg_now", None)`, ni déclaré ni dans `OUT_OF_CONTRACT`, et la
relecture de CTR5 ne le voyait pas. `on_class` garde ce que la lecture sur la classe faisait : seule la
classe d'un adaptateur qui a le sien le fournit. Un double qui répond à tout nom (un `MagicMock`, avec ou
sans `spec`), ou qui ne le porte que sur l'instance, ne le fournit pas, et n'est pas interrogé, comme
avant. Un adaptateur qui garde le défaut (AWS, l'échantillon) : la remise d'une paire du périmètre ne
demande rien, comme avant ; elle perd ce second contrôle du NSG du sous-réseau, la défense en profondeur
derrière `_pair_not_home`, et la préparation le dit (« does not follow », `provider_unfollowed`). Azure :
inchangé. La relecture de CTR5 prend désormais `type(<connecteur>)` pour un connecteur.
`probation_rule_state` est gardé par un `hasattr`
(`reassert_probation.py:41`), toujours vrai pour un adaptateur qui hérite de l'interface (le défaut
rend « unknown »).

**Ce que l'inventaire montre** :
- **Un adaptateur qui n'implémente que `CloudConnector` ne passe pas la préparation** : `check_permissions`
  lui manque. Et il lève `TypeError` sur `observed_actors`, dont le cœur passe un argument que
  l'interface ne déclare pas. Les crochets (lus par `provided` ; par `getattr` au relevé du 30/11) sont optionnels par construction : absents, la
  fonction qui les lit ne fait rien (la coupure des sessions non suivie, aucune règle orpheline cherchée,
  aucune quarantaine altérée vue). Un adaptateur sans eux tourne, mais en silence sur ce qu'il ne fait
  pas.
- **Le choix du fournisseur n'existe pas encore** : le cœur et la console construisent `AzureConnector`
  eux-mêmes, en 32 endroits de 8 fichiers (`glorfindel/cli.py`, `glorfindel/watch/rules.py`,
  `eregion_console/api.py` en tête). Figer l'interface ne rend pas un autre adaptateur choisissable :
  c'est le travail de MC2 (§5).
- **Les valeurs rendues ne sont pas typées.** `isolate_vm`, `verify_isolation`, `observed_actors` rendent
  un `dict` dont les clés sont dites dans les docstrings, quand elles le sont : le contrat est à moitié
  écrit.
- **La doc d'extension est en retard sur la signature** :
  - `CONTRIBUTING.md:84-94` montre `poll_alert` sans `interval_s` ni `match_row` ;
  - `CONTRIBUTING.md:102-112` montre `block_suspicious_ip` sans `scope`, `replace`, `threat_port`, et
    `snapshot` sans coffre ;
  - le README enregistre une source en écrivant dans `_DETECTORS` (`README.md:794`), un nom privé.

### 2.5 Les formats voisins, hors des quatre

La ROADMAP n'en nomme que quatre. D'autres formats passent pourtant une frontière, et plusieurs
portent déjà leur numéro. C'est la forme à reprendre :

| Format | Où | Sa version aujourd'hui | Ce qu'il passe |
|---|---|---|---|
| le rapport d'un run (C1) | `eregion_core/run_report.py`, `schemas/run_report.schema.json` | `metrics.run_format: 1` (`run_report.py:42`), absent lu comme `0` (`:163`) | d'Orodruin à Imladris par le canal d'exercice ; lu par la console et l'analyse |
| le manifeste d'une campagne | `annatar/campaign/manifest.py`, `schemas/campaign_manifest.schema.json` | `SCHEMA_VERSION = "1.0"` (`manifest.py:20`) | d'Orodruin à Imladris |
| le battement et les détections signés | `eregion_core/watch_key.py` | domaines `eregion.watch-beat/1`, `eregion.watch-detection/1` (`:64`, `:66`) | d'Imladris à Orodruin, à deux versions pendant « le passage » |
| la file d'actions signée (FS1) | `eregion_core/action_queue.py` | `VERSION = 1` (`:51`), `eregion.action-request/1` (`:54`) | de la console et du bot à la watch |
| la file de restore | `eregion_core/restore_queue.py` | `VERSION = 1`, deux domaines en `/1` (`:39-41`) | de la watch à l'exécuteur |
| le contrôle des règles | `glorfindel/rule_check.py` | `eregion.rules-check/1` (`:39`) | une sortie lue par un outil |
| la couche du client (P1) | `~/.glorfindel/client_rules.yaml` | `base_sha256` par règle copiée : une empreinte, pas un numéro | d'une version de Glorfindel à la suivante, chez le client |
| la configuration | `glorfindel-config.yaml`, lue strictement (A3) | aucune | écrite par l'opérateur, lue par chaque version |
| les fenêtres d'exercice | `eregion_core/exercise.py` | aucune | d'Orodruin à Imladris |

Question de périmètre, Q1.

---

## 3. Ce que « figé et versionné » veut dire

### 3.1 Le principe commun (proposé)

1. **Un numéro par contrat, à lui**, indépendant de la version d'Eregion. Le paquet passe 1.0, 1.1, 1.2 ;
   le contrat des signaux peut rester `1.0` pendant ce temps. Un numéro commun obligerait à bumper les
   quatre pour un champ ajouté à un seul. La forme : `MAJEUR.MINEUR` (Q2).
2. **La règle de compatibilité** (proposé, Q3) :
   - **un ajout** (un champ facultatif, un événement, une capacité, une méthode avec un défaut, une
     valeur d'énumération) change le mineur. Un lecteur plus ancien l'ignore, ou le refuse fermé et le
     dit, jamais ne le lit de travers. Un événement inconnu refusé par une watch plus ancienne, c'est
     déjà le comportement d'aujourd'hui : fermé ;
   - **une casse** change le majeur : un champ retiré ou renommé, un sens qui change, un champ qui
     devient requis, une méthode qui devient abstraite, une validation qui refuse ce qu'elle acceptait.
     VM3b et SEC4c (§2.2, §2.4) en seraient ;
   - **un resserrement de sûreté**, proposé à part, **pour les signaux seuls** : une borne ou une forme
     que la watch refuse désormais pour fermer un trou change le mineur et s'annonce « (sûreté) », à une
     double condition. **Un** : chaque échantillon du même majeur, écrit par un vrai écrivain de chacune
     des versions encore lues, passe encore la borne nouvelle ; une version plus ancienne peut écrire sur
     l'hôte de la watch, par exemple une image d'Annatar reconstruite à part. **Deux** : une borne
     nouvelle sur une valeur que la ligne recopie du scénario (`detection.timeout`, `time_max`, la
     technique `mitre`, le `workspace_id` : `annatar/runner/engine.py:452-465`, `:598-607`, `:849-854`,
     `:1243-1253`) n'est un mineur que si le schéma d'expérience la tient déjà aussi serrée ; resserrer
     le schéma en même temps, c'est une casse de l'expérience, donc un majeur. Ce qui sort de la borne
     est refusé fermé, dit, compté. **Ce qui le prouve** : les échantillons seuls. Le test de parité
     (`test_signal_origin.py:84-107`) ne compare que des noms, les événements et les clés, jamais une
     valeur, une borne ou une forme ; il ne prouve rien d'un resserrement. **Pourquoi les signaux seuls**
     : leur ligne n'a pas d'écrivain de code hors du dépôt (un injecteur tiers reste une hypothèse, Q5),
     et les versions encore lues sont celles que le dépôt a publiées, dont on garde les échantillons ;
     les valeurs qu'elle porte, l'auteur d'un scénario les choisit, d'où la condition deux. Une expérience a des écrivains hors du dépôt (le
     scénario d'un opérateur ou d'un client, §1) qu'aucun échantillon ne représente : la refuser sous un
     mineur contredirait le principe 3 ci-dessous. Pour l'expérience, le catalogue et l'interface, tout
     resserrement reste une casse. Q3 tranche ;
   - **une dépréciation** : le champ ou la méthode reste lu, et dit déprécié, pendant une durée à
     trancher (Q4).
3. **Le sens de la compatibilité** : un lecteur d'une version lit tout document du même majeur, à son
   mineur ou plus bas. Un lecteur plus ancien qu'un document le refuse fermé, et dit pourquoi, par
   exemple « format 1.3, ce lecteur va jusqu'à 1.2 : mettre Glorfindel à jour ». C'est la direction
   du « passage » d'Imladris à Orodruin, et celle d'une campagne relue après une mise à jour.
4. **Un numéro absent ne se lit pas pareil partout, et c'est voulu** (proposé ; Q2, Q5, Q7, Q8) :
   - **une ligne de signal sans numéro se lit `1`.** Une ligne est écrite par du code, jamais à la main,
     et ne vit que le temps d'un run. Sans numéro, elle vient d'un Annatar d'avant CTR3, dont la forme
     est exactement celle qu'on fige. La refuser, ce serait perdre en silence (comptées, mais jamais
     décidées) les détections d'une image pas encore reconstruite, sans rien gagner en sûreté :
     l'admission reste la même ;
   - **un document d'expérience sans numéro est refusé.** Il est écrit à la main et gardé des mois.
     L'exiger, c'est que son auteur dise contre quelle version il écrit ; le refus est dit, et rien
     n'est perdu (le run ne démarre pas). Les cinq fichiers du dépôt qui ne le portent pas le reçoivent
     dans le même lot ;
   - **le catalogue porte déjà le champ**, requis par son schéma : il reste requis.
5. **Le gel** (Q12) : chaque contrat part en `1.0` avec la forme qu'il a sur `main` le jour du gel. Tout
   ce qui précède est de la 0.x, comme la ROADMAP le dit déjà. Le « v1 » des deux schémas devient leur
   `1.0` réel : le nom ne change pas, il commence à vouloir dire quelque chose. **D'ici le gel**, la
   table des empreintes et les échantillons se réécrivent sans que le numéro bouge : un lot qui change un
   contrat les met à jour, et le dit dans son fragment.
6. **Un test d'empreinte** (proposé, CTR2) : pour chaque contrat, une empreinte canonique de sa forme,
   comparée à une table `{version: sha256}` écrite dans le test, à la manière de `USER_SHA256`
   (`tests/unit/test_cycle_line.py:320-321`). Après le gel, la forme change sans que le numéro bouge :
   rouge, avec le contrat et la règle. Le numéro bouge sans que la table ait sa ligne : rouge aussi. Ce
   qui ne compte pas dans l'empreinte : les descriptions, l'ordre des clés, les commentaires.
7. **Des échantillons figés** (proposé) : pour chaque version publiée, quelques documents de cette
   version, gardés dans le dépôt. Le lecteur doit les lire tous. L'empreinte dit qu'on a changé ; les
   échantillons disent qu'on n'a rien cassé. Ce qui est pris avant le gel est provisoire : les cinq
   scénarios sans `schema_version`, pris par CTR2, seraient refusés après CTR4 ; ils quittent alors les
   échantillons et deviennent des cas de refus dit (« schema_version absent »).
8. **La publication** (Q10) : un schéma lisible au-dehors pour chaque contrat de données, une page par
   contrat, une brique du manuel public.
9. **Le CHANGELOG et la release** (Q11) : chaque changement de contrat dit son nom et son nouveau numéro,
   et, à partir du gel (Q12), `make release` refuse une release dont une empreinte a changé sans cette
   ligne ; avant, il le dit sans refuser (CTR6).

### 3.2 Les signaux

| | Proposé (Q5, Q6) |
|---|---|
| **Ce qui est figé** | la ligne du canal : les dix champs de l'enveloppe, les deux événements admis, leurs champs, leurs formes et leurs bornes, c'est-à-dire `CHANNEL_EVENTS`, `_FIELDS`, `_TOP`, `SEVERITIES`, `_RUN_ID`, les bornes de `signal_origin`. Pas les `Signal` que la watch construit (RulePoller, DEF1) ni leur contexte ; pas les lignes de Gothmog (Q6.1). |
| **Le numéro** | `SIGNAL_FORMAT = (1, 0)` dans `eregion_core/signals.py`, le majeur écrit dans chaque ligne par Annatar (`signal_format: 1`, si Q2.1). Une ligne sans ce champ se lit `1` (§3.1, 4). Un majeur que la watch ne connaît pas : refusé, dit, compté (`channel_refusals.json`), comme un événement inconnu. |
| **Un ajout** | un champ facultatif dans `raw_signal` ou `context`, un événement nouveau, une gravité nouvelle. Une watch plus ancienne ignore le champ (elle le fait déjà, `runs_channel.py:22-28`) ou refuse l'événement : fermé. |
| **Une casse** | un champ retiré ou renommé, un événement retiré, un champ qui devient requis, une borne ou une forme qui refuse ce qu'écrit une version encore lue d'Annatar. Une borne resserrée (`ATTACK_TIME_MAX_AGE_S` raccourci), une forme resserrée (SEC-F) que tous les échantillons du majeur passent encore : un resserrement de sûreté, un mineur annoncé si Q3.1, un majeur si Q3.2. |
| **Le test** | l'empreinte de la forme admise (les constantes ci-dessus, la liste des champs de `Signal`) ; des lignes de la version figée dans le dépôt, que l'admission accepte toujours ; le test de parité d'aujourd'hui (`test_signal_origin.py:84`) reste. |
| **`respond`** | lit les champs comme le canal (un champ inconnu ignoré, les mêmes formes), et garde ses deux entrées du défenseur, dites à part : `detection` d'un fichier local (son usage, le README le montre) et `recovery_complete` lu dans `~/.glorfindel/recovery_signals/` (SEC3, `cli.py:251-258`), toujours garanti et toujours refusé ailleurs. |
| **Publié** | `schemas/signal.schema.json`, la ligne du canal en JSON Schema, tenu égal à `_FIELDS` par un test (le code reste la source). |

### 3.3 Le schéma d'expérience

| | Proposé (Q7) |
|---|---|
| **Ce qui est figé** | `schemas/experiment.schema.json`, entier. |
| **Le numéro** | dans le schéma : `$id` versionné et un champ `version` du schéma (`1.0`) ; dans chaque document : `schema_version: "1"`, le majeur (si Q2.1), **requis à partir du gel** (§3.1, 4). Les cinq scénarios qui ne le portent pas le reçoivent dans le même lot. |
| **Un ajout** | un champ facultatif, une valeur d'énumération (`engine`, `resource_type`, un statut). |
| **Une casse** | un champ requis de plus, une valeur retirée, un motif resserré, même pour la sûreté (`engine_args`, VM3b : aucun argument en « - ») : un scénario d'opérateur valide hier serait refusé demain. VM3b (`requires_probe` requis) en aurait été une. La classe de sûreté de Q3.1 ne vaut pas ici (§3.1, 2). |
| **Un seul validateur, au run, pas au plan** | le JSON Schema valide au run : `annatar run`, `annatar campaign run` et `gothmog run` le lancent avant tout appel. Le plan ne change pas : la décision de #165 tient (le synthétiseur ne valide pas au plan, M120 et `test_atomic_synthesizes_without_jsonschema` restent), et une expérience synthétisée est de toute façon validée quand elle est jouée. Le parseur d'Annatar ne garde que ce qu'un schéma ne sait pas dire (un moteur connu de lui, `KNOWN_ENGINES`). Le prix : `schemas/` copié dans l'image d'Annatar, qui porte aussi Gothmog (`annatar/Dockerfile:52`), et la liste de `scripts/image_check.py` ; le commentaire du test de #165, qui dit l'image sans `jsonschema`, réécrit : le plan reste indépendant du schéma par choix, plus par manque. L'image de Glorfindel ne lit pas d'expérience : rien à y copier. |
| **Le test** | l'empreinte du schéma, sans ses descriptions ; les scénarios et les pannes du jour du gel gardés comme échantillons ; `test_schemas_are_versioned` lit la table au lieu d'un « v1 » écrit en dur. |
| **`scenario.schema.json`** | retiré, ou réduit à un renvoi vers le schéma d'expérience : deux schémas pour un même fichier, c'est deux vérités. CTR4 l'a réduit à un renvoi (`$ref`), gardé pour l'éditeur qui le cite. |

### 3.4 Le catalogue

| | Proposé (Q8) |
|---|---|
| **Ce qui est figé** | **la forme** : `schemas/technique_catalog.schema.json`, le sens de chaque statut (`planned`, `implemented`, `proven`) et la règle `is_ready`, la séparation `techniques` / `faults`. **Pas les entrées** : ajouter une technique, passer une panne `implemented`, c'est une donnée, sans numéro. |
| **Le numéro** | `version: "1"` dans le fichier, le majeur de son schéma (si Q2.1), **lu** par ses lecteurs (aujourd'hui, par personne) : un majeur inconnu refusé, dit. Le schéma porte `1.0`. |
| **`proven`, dans les deux schémas, avant le gel** | ce n'est pas une question : tous les lecteurs le comprennent déjà (`is_ready`), et figer des schémas qui le refusent figerait un trou. Il entre au schéma du catalogue, pour une technique (`:59-64`) et pour une panne (`:403-408`), et au schéma d'expérience (`experiment.schema.json:32`), puisque les pannes de Gothmog portent leur `status`. V31 (#892) le fait sans doute ; sinon CTR4 (§7, une dépendance molle). |
| **Un ajout** | un champ facultatif d'une entrée, un statut nouveau qu'`is_ready` lit fermé (`False` pour l'inconnu, `experiment.py:39-42`). |
| **Une casse** | un statut qui change de sens, un champ requis de plus, un identifiant dont la forme change. |
| **Le test** | l'empreinte du schéma et de `READY_STATUSES` ; le catalogue du jour du gel gardé comme échantillon. |

### 3.5 L'interface de fournisseur

| | Proposé (Q9) |
|---|---|
| **Ce qui est figé** | ce qu'un adaptateur doit tenir pour que Glorfindel tourne : les signatures de `CloudConnector` et de `DetectionConnector` ; **les onze méthodes que le cœur appelle déjà** (§2.4), déclarées avec un défaut qui ne prétend rien (`NotImplementedError` ou « ne sait pas » : la préparation dit alors « non vérifiable », jamais « prêt ») ; l'argument `rules_at_isolation` d'`observed_actors` ; `dry_run` et `read_only`, déclarés ; `_subscription_id` remplacé par un nom public ; les noms des capacités ; la forme de `Capability`. **Les quatorze crochets** : déclarés aussi, chacun avec un défaut qui dit ce qu'il ne fait pas (Q9.1), ou dits hors contrat dans une liste fermée (Q9.2). Un quinzième depuis, `drain_blocked_ip` (ISO6b, 07/12) : la coupure des sessions d'une adresse bloquée vue se connecter, une capacité facultative du contrat, jamais propre à Azure ; sans elle, le cœur ne coupe rien, la coupure se dit « unsupported », le blocage n'est pas vérifié, et la préparation dit ce que l'adaptateur ne suit pas. Un seizième, `isolate_withholding` (ISO10b, 07/12) : l'isolement qui retire de l'accès forensique de cette isolation les sources forensiques du signal ; sans lui, l'isolement de toujours, et la note dit qu'il ne tient pas contre l'adresse. `explicit_credential`, `list_nsgs` (la console) et `grouped_host` (BLK2b2, la CLI loin de la watch) restent propres à Azure, hors contrat. |
| **Le numéro** | `INTERFACE_VERSION = (1, 0)` dans `interface.py` ; chaque adaptateur déclare le majeur qu'il tient, dans sa déclaration de capacités (`ProviderCapabilities`) ; `capabilities_of` refuse un adaptateur d'un autre majeur. |
| **Un ajout** | une méthode avec un défaut fermé, une capacité nouvelle, un argument facultatif. Les sept ajouts du §2.4 en étaient. |
| **Une casse** | une méthode abstraite de plus, un argument requis, une capacité renommée, un sens resserré, même pour la sûreté (SEC4c : un restore sans `before_attack_time` refusé). La classe de sûreté de Q3.1 ne vaut pas ici (§3.1, 2). |
| **Le test** | l'empreinte des signatures (`inspect.signature` de chaque méthode publique, l'ensemble des abstraites, les noms des capacités) ; un test qui relit le cœur (`connector.<nom>`, `getattr(connector, "<nom>")`) et échoue sur un nom que l'interface ne déclare pas et que la liste hors contrat ne nomme pas ; le faux AWS et l'adaptateur AWS déclarent `1` et passent la machine à invariants, comme aujourd'hui. |
| **Les valeurs rendues** | typées (`TypedDict`) pour ce que le cœur lit vraiment (`verified`, `method`…), ou dites comme une limite connue. Proposé : une limite connue en 1.0, typées en 1.x : c'est le plus long, et rien ne passe un hôte. |
| **La doc** | les exemples de `CONTRIBUTING.md` et du README tirés des vraies signatures, ou vérifiés par un test qui compare leur texte aux signatures. |

---

## 4. Les options, et ce qu'elles coûtent

Chaque ligne est une question du §6 ; l'option recommandée vient en premier.

| Décision | Recommandé | Ce que ça coûte | Les autres, et pourquoi pas d'abord |
|---|---|---|---|
| périmètre (Q1) | les quatre | rien de plus que la ROADMAP ; la 1.0 tient sa date | le rapport de run en plus (petit, déjà numéroté) ; tous les formats qui passent un hôte (deux à trois semaines de plus) |
| le numéro (Q2) | un par contrat, `MAJEUR.MINEUR`, le majeur seul dans la donnée | un champ dans chaque document, une constante par contrat | le mineur aussi dans la donnée (chaque ajout réécrit chaque fichier) ; la version d'Eregion (un bump des quatre pour un champ d'un seul) |
| la compatibilité (Q3) | ajout mineur, casse majeure ; pour les signaux seuls, un resserrement de sûreté que tous les échantillons du majeur passent, et qui ne borne aucune valeur du scénario plus serré que le schéma d'expérience, un mineur annoncé | des échantillons de chaque version encore lue, écrits par les vrais écrivains ; la preuve vient d'eux, jamais du test de parité, qui ne voit que des noms | tout resserrement majeur (sept majeurs depuis le 28/10 sur l'admission, un par correctif) ; pas de règle (un numéro qui ne promet rien) |
| la dépréciation (Q4) | gardé jusqu'au majeur suivant, deux releases mineures d'Eregion au moins | une règle dite, des échantillons à garder | une seule release (un opérateur qui saute une version casse) ; aucune dépréciation (chaque nettoyage devient un majeur) |
| les signaux (Q5) | la ligne du canal ; `respond` par la même admission, ses deux entrées du défenseur gardées | deux lecteurs, un écrivain touchés | la classe entière (fige l'interne de la watch, DEF1 compris) ; l'enveloppe seule (ne fige pas ce que la watch admet vraiment) |
| Gothmog (Q6) | ses lignes hors contrat, dites journal de Gothmog | une phrase de doc | dans le contrat (une seconde admission que personne ne lit) ; retirées (un lot de Gothmog, un mutant de SEC18 à revoir) |
| l'expérience (Q7) | le JSON Schema au run, jamais au plan | `schemas/` dans l'image d'Annatar, deux lecteurs ; aucune dépendance nouvelle ; #165 tenu | parité testée des deux validateurs (deux vérités tenues égales à la main) ; rien (« v1 » continue de ne rien dire) |
| le catalogue (Q8) | la forme figée, les entrées libres | une lecture de `version` dans chacun de ses lecteurs | tout versionné (un bump par technique ajoutée) |
| le fournisseur (Q9) | public pour un adaptateur du dépôt ; tout ce que le cœur lit déclaré, crochets compris | un lot de Glorfindel, 4 à 5 jours | les crochets dits hors contrat (un jour de moins, un adaptateur muet sur ce qu'il ne fait pas) ; adaptateurs hors du dépôt (un chargeur, du code tiers avec les droits de réponse) ; rien de public (contredit « sans rien casser » de la 1.x, `ROADMAP.md:70`) |
| la publication (Q10) | `docs/contrats/` sur le site, `$id` à l'adresse du site | une page par contrat, des schémas copiés et tenus égaux | `schemas/` sur GitHub seul ; un paquet à part |
| la release (Q11) | une ligne « Contract … » vérifiée par `make release`, le tableau des versions dans la release | `scripts/release.py`, `changes/README.md` | deux sections nouvelles, Deprecated et Removed ; rien d'automatique |
| le gel (Q12) | à la release 1.0.0 ; d'ici là, table et échantillons réécrits sans numéro | rien pour les lots en vol, sinon tenir la table à jour | à la release qui porte CTR6 (les lots en vol paient un numéro dès décembre) ; à la fusion de CTR2 (trop tôt : CTR3 à CTR5 changent encore les formes) |

---

## 5. Ce qui reste ouvert, quelles que soient les réponses

- **Le contexte d'un signal reste libre** : `context` porte des clés que la watch écrit pour elle-même
  (`plane`, `target`, `glorfindel/watch/runs_channel.py:72-76`). Le contrat ne fige que ce que le canal
  admet d'un injecteur.
- **Une empreinte ne voit que la forme.** Un sens qui change sans que la forme change (SEC4c : le même
  argument, devenu exigé) ne la fait pas bouger. Seuls un échantillon qui échoue, ou la relecture, le
  voient. Proposé : la règle de relecture le dit (« un sens resserré est une casse »).
- **Le choix d'un fournisseur reste à écrire** (§2.4) : le cœur construit `AzureConnector` lui-même.
  Une interface figée et complète est la condition de MC2, pas MC2.
- **Les bibliothèques publiques ont leur propre contrat**, tenu par leur épingle (`PIN`), pas par nous :
  un `engine_ref` qui disparaît en amont se voit à la montée de l'épingle, pas au gel.
- **Les formats voisins** (§2.5) gardent leurs numéros d'aujourd'hui, sans empreinte, si Q1 retient les
  quatre seuls.

---

## 6. Questions pour Jonathan

Une à la fois, dans l'ordre. L'option recommandée vient en premier. Les questions restent ici telles
que Driver les a posées ; les réponses de Jonathan, du 30/11, suivent juste après. **Q5 à Q8 se lisent sur la réponse à Q2** : chacune dit ce qui est figé, et Q2
dit où son numéro s'écrit. Avec Q2.1, la ligne de signal porte `signal_format: 1`, une expérience
`schema_version: "1"`, le catalogue `version: "1"` ; avec Q2.2, `1.0` partout ; avec Q2.3, la version
d'Eregion. Ce qu'un numéro absent veut dire est la règle du §3.1, 4.

### Les réponses de Jonathan (30/11)

Toutes sur l'option recommandée, la première de chaque question. Le découpage du §7 tient donc tel
quel ; ce que le §3 dit « proposé » est décidé. La règle qui en sort, pour les sessions :
`docs/sessions.md`, « Les contrats publics » (CTR2).

| Question | L'option retenue |
|---|---|
| Q1, les contrats | Q1.1 : les quatre de la ROADMAP, chacun réduit à ce qui passe une frontière. Les formats voisins (§2.5) gardent leur numéro d'aujourd'hui, sans empreinte. |
| Q2, le numéro | Q2.1 : `MAJEUR.MINEUR` par contrat, indépendant de la version d'Eregion. Le code et le schéma publié portent les deux ; un document ne porte que le majeur. |
| Q3, ajout ou casse | Q3.1 : un ajout change le mineur, une casse le majeur. Pour les signaux seuls, un resserrement de sûreté est un mineur « (sûreté) », aux deux conditions de la note : chaque échantillon du même majeur le passe, et aucune valeur recopiée du scénario n'est bornée plus serré que le schéma d'expérience. Toute autre restriction est une casse. |
| Q4, la dépréciation | Q4.1 : un déprécié vit jusqu'au majeur suivant du contrat, et au moins deux releases mineures d'Eregion. |
| Q5, les signaux | Q5.1 : la ligne du canal. `respond` lit les champs par la même admission et garde ses deux entrées du défenseur (CTR3). |
| Q6, Gothmog | Q6.1 : ses lignes restent hors contrat, son journal ; Gothmog n'écrit pas `signal_format`. |
| Q7, l'expérience | Q7.1 : le JSON Schema valide au run, jamais au plan ; la décision de #165 tient (CTR4). |
| Q8, le catalogue | Q8.1 : la forme figée, les entrées libres. |
| Q9, le fournisseur | Q9.1 : tout ce que lit le cœur entre dans l'interface, crochets compris ; l'interface ne vaut que pour un adaptateur du dépôt (CTR5). |
| Q10, la publication | Q10.1 : `docs/contrats/` sur le site, l'`$id` à l'adresse du site (CTR6). |
| Q11, la release | Q11.1 : une ligne « Contract `<nom>` X.Y » dans la section qui convient, et la porte de `make release` (CTR6). |
| Q12, le gel | Q12.1 : le gel à la release 1.0.0. D'ici là, la table et les échantillons se réécrivent sans changer de numéro ; la porte de `make release` dit un contrat changé sans refuser. |

**Q1. Quels contrats la 1.0 fige-t-elle ?**
_Ce qu'on sait_ : la ROADMAP en nomme quatre (`ROADMAP.md:76`). Les formats qui passent vraiment un hôte
à deux versions sont ailleurs (§2.5 : le rapport de run, le battement signé, les fenêtres d'exercice),
et plusieurs ont déjà leur numéro. Décision de Jonathan du 02/12 : « les releases sortent
quand elles sont prêtes ». La 1.0 sort avant le 31/12 si elle est prête, en janvier sinon. Elle doit
atteindre le niveau de maturité attendu et pouvoir être démontrée. Le gel des contrats s’arme à la
release 1.0.0, quelle que soit sa date.
1. **Les quatre de la ROADMAP, chacun réduit à ce qui passe une frontière** (recommandé). _Ce que ça
   fait_ : cinq lots (§7), de 13 à 15 jours ; les formats voisins gardent leur numéro d'aujourd'hui,
   sans empreinte, et un lot de la 1.x les reprend.
2. Les quatre, plus le rapport de run (C1). _Ce que ça fait_ : un jour de plus dans CTR2 ;
   `run_format` passe sous l'empreinte, son schéma est publié avec les autres.
3. Tout format qui passe un hôte ou une version : les quatre, le rapport, le manifeste, le battement et
   les détections signés, les fenêtres, la file d'actions, la couche du client. _Ce que ça fait_ : deux
   à trois semaines de plus, la date de la 1.0 en jeu.

**Q2. Quelle forme pour le numéro, et où s'écrit-il ?**
_Ce qu'on sait_ : le rapport de run porte un entier (`run_format: 1`) ; les formats signés, un majeur
dans leur domaine (`/1`) ; le manifeste, `"1.0"`. Le paquet est en `0.6.14` (`pyproject.toml:7`).
1. **Un numéro par contrat, `MAJEUR.MINEUR`, indépendant de la version d'Eregion. Le code et le schéma
   publié portent les deux ; chaque document ne porte que le majeur** (recommandé). _Ce que ça fait_ :
   un ajout ne réécrit aucun fichier ; un lecteur refuse un majeur qu'il ne connaît pas, et dit lequel il
   lit.
2. Un numéro par contrat, `MAJEUR.MINEUR` dans chaque document aussi. _Ce que ça fait_ : un lecteur
   plus ancien sait dire « ce fichier veut 1.3 » ; mais chaque ajout réécrit les scénarios, le catalogue
   et les lignes de signal.
3. Les contrats suivent la version d'Eregion (1.0 pour tous). _Ce que ça fait_ : un seul numéro à lire ;
   un champ ajouté au catalogue fait bumper les quatre, et un numéro ne dit plus ce qui a changé.

**Q3. Qu'est-ce qui est un ajout, et qu'est-ce qui casse ?**
_Ce qu'on sait_ : depuis E1 et MC0, les contrats ont reçu surtout des ajouts (des champs, des méthodes
avec un défaut, des capacités), et des resserrements : VM3b (un champ devenu requis) et SEC4c (un argument
devenu exigé), et, sur l'admission du canal, sept en trois semaines, tous pour la sûreté — SEC3 (deux
événements seuls admis, `attack_adapted` retiré, `recovery_complete` refusé du canal), SEC4a
(`attack_time` borné), SEC4c, SEC8 (durées bornées, techniques connues seules, espace de travail de la
config seul), SEC16, SEC18 (un répertoire par écrivain), SEC-F (gravité, identifiant et type de ressource
d'une forme bornée) (§2.1). Le test de parité (`test_signal_origin.py:84-107`) ne compare que des
noms (les événements, les clés), jamais une valeur, une borne ou une forme : il ne dit pas si un
resserrement refuse ce qu'écrit un Annatar plus ancien. Seuls des échantillons écrits par chaque version
encore lue le disent : sur l'hôte de la watch, une image d'Annatar reconstruite à part peut avoir une
version de retard. La ligne n'a pas d'écrivain de code hors du dépôt, mais elle recopie des valeurs du
scénario, que son auteur choisit (`detection.timeout`, `time_max`, la technique, le `workspace_id` :
`annatar/runner/engine.py:452-465`, `:598-607`, `:849-854`, `:1243-1253`) : un `timeout: "2h"`, une
technique hors du catalogue. Et une expérience a des écrivains hors du dépôt, un opérateur, un client.
1. **Un ajout change le mineur ; une casse le majeur. Pour les signaux seuls, un resserrement de sûreté
   change le mineur et s'annonce « (sûreté) », à deux conditions : chaque échantillon du même majeur,
   écrit par un vrai Annatar de chaque version encore lue, passe la borne nouvelle ; et une borne nouvelle
   sur une valeur que la ligne recopie du scénario n'est un mineur que si le schéma d'expérience la tient
   déjà aussi serrée (resserrer le schéma en même temps est une casse de l'expérience, un majeur). Ce qui
   sort de la borne est refusé fermé, dit, compté. Pour l'expérience, le catalogue et l'interface, qui
   ont ou peuvent avoir des écrivains hors du dépôt, tout resserrement est une casse** (recommandé).
   _Ce que ça fait_ : avec cette règle, SEC3, SEC8 et SEC18 auraient été des casses, au moins : SEC3
   retirait `attack_adapted`, qu'un Annatar plus ancien écrivait encore ; SEC8 bornait des durées et des
   techniques recopiées du scénario, que le schéma d'expérience ne bornait pas ; SEC18 retirait le
   répertoire à plat où un Annatar plus ancien écrivait. Les autres se jugent sur les échantillons de
   CTR2, pas à la lecture du code : leur classement tient à des faits fins (SEC4a, par exemple : `T0`
   est pris au début des étapes, pas à l'émission de la ligne). `signal_format` serait resté bas, au plus
   `4`, au lieu de suivre chaque correctif. Aucune exception pour « ce qui était lui-même le danger » :
   une exception de jugement ne se vérifie pas sur un échantillon. Un correctif de sûreté ne se retarde
   jamais pour éviter un majeur ; VM3b, dans l'expérience, reste une casse ; un scénario d'opérateur
   valide en 1.0 l'est en 1.x.
2. **Tout resserrement est une casse** : une validation qui refuse ce qu'elle acceptait change le majeur.
   _Ce que ça fait_ : la règle la plus simple à dire, la même pour les quatre contrats ; sept majeurs
   depuis le 28/10, un par correctif, chacun refusé en bloc par une watch plus ancienne ; la tentation de
   retenir un correctif de sûreté jusqu'au majeur suivant.
3. Pas de règle écrite : la relecture juge chaque changement, et choisit le numéro. _Ce que ça fait_ :
   rien à tenir ; l'empreinte dit qu'on a changé, jamais ce que ça vaut, et le numéro ne promet rien à
   un lecteur.

**Q4. Combien de temps vit un déprécié ?**
_Ce qu'on sait_ : la règle d'un ajout et d'une casse est Q3 ; un client qui saute une release est le cas
courant d'une mise à jour.
1. **Un déprécié reste lu, et dit déprécié, jusqu'au majeur suivant du contrat, et pendant au moins deux
   releases mineures d'Eregion** (recommandé). _Ce que ça fait_ : un opérateur peut sauter une release
   sans rien perdre ; un nettoyage attend deux releases.
2. Un déprécié gardé une seule release mineure. _Ce que ça fait_ : on nettoie plus vite ; qui saute une
   version voit un champ refusé sans l'avoir vu déprécié.
3. Pas de dépréciation : ce qui disparaît disparaît au majeur suivant, annoncé dans le CHANGELOG. _Ce que
   ça fait_ : le plus simple à tenir ; chaque nettoyage devient un majeur, que tous les lecteurs doivent
   suivre.

**Q5. Les signaux : qu'est-ce qui est figé ?**
_Ce qu'on sait_ : le vrai contrat est l'admission (§2.1) ; aucun signal ne passe un hôte aujourd'hui, et
aucun lot n'en prévoit : DEF1 construit ses `Signal` dans la watch, comme le RulePoller, jamais par le
canal ; un injecteur tiers reste une hypothèse. `glorfindel respond` lit plus strictement que le canal
sur les champs, et porte deux entrées du défenseur : `detection` d'un fichier local, et
`recovery_complete` du répertoire de restore (SEC3).
1. **La ligne du canal : les dix champs de l'enveloppe, les deux événements, leurs champs, leurs formes et
   leurs bornes. `respond` lit les champs par la même admission, et garde ses deux entrées du défenseur,
   dites à part** (recommandé). _Ce que ça fait_ : un seul lecteur des champs ; `recovery_complete` lève
   toujours une isolation depuis `~/.glorfindel/recovery_signals/`, et seulement de là ; les `Signal` que
   construit la watch, ceux du RulePoller et ceux de DEF1, restent libres.
2. La classe `Signal` entière, avec le contexte qu'écrit la watch. _Ce que ça fait_ : le RulePoller et
   DEF1 se figent aussi ; chaque clé de contexte ajoutée devient un mineur, sans qu'aucun lecteur
   extérieur en dépende.
3. L'enveloppe seule (les dix champs), les événements et leurs champs laissés libres. _Ce que ça fait_ :
   le moins à tenir ; mais ce que la watch admet vraiment, qui a changé sept fois, n'est pas figé.

**Q6. Les lignes de Gothmog : dans le contrat, hors du contrat, ou retirées ?**
_Ce qu'on sait_ : Gothmog écrit dans `runs/gothmog/` quatre événements hors de `CHANNEL_EVENTS`, avec
`severity: "info"` (hors de `SEVERITIES`) et `ttp: ""` ; personne ne les lit, ni la watch, ni la console,
ni l'analyse, qui lit ses rapports (§2.1). Un mutant de SEC18 garde leur répertoire. C'est la décision de
G0 : les signaux de Gothmog restent « hors de ce que la watch lit » (`ROADMAP.md:110`,
`docs/architecture.md:874`) ; Glorfindel apprend une panne par sa fenêtre d'exercice et par sa propre
télémétrie.
1. **Hors du contrat : les lignes de Gothmog sont son journal, gardées telles quelles, dites hors
   contrat dans sa doc et dans la note ; Gothmog n'écrit pas `signal_format`** (recommandé). _Ce que ça
   fait_ : rien à écrire hors de la doc ; le jour où quelqu'un les lit, elles entrent par un ajout, avec
   leur admission.
2. Dans le contrat : une seconde admission, pour les pannes (quatre événements, la gravité `info`, une
   technique vide), figée sous le même numéro. _Ce que ça fait_ : un lot de plus dans CTR3, pour un
   format que personne ne lit.
3. Retirées : Gothmog cesse d'écrire ces lignes, son rapport (C1) dit déjà ce qui s'est passé. _Ce que ça
   fait_ : un format de moins ; un lot de Gothmog, et le mutant de SEC18 sur leur répertoire à retirer
   avec elles.

**Q7. Le schéma d'expérience : un seul validateur ?**
_Ce qu'on sait_ : le JSON Schema ne tourne qu'en CI, le parseur d'Annatar écrit à la main tourne au run.
La relecture de #165 a refusé le JSON Schema **au plan** (M120, `test_atomic_synthesizes_without_jsonschema`),
parce que l'image d'Orodruin n'avait ni `jsonschema` ni `schemas/`. Depuis HY1, `jsonschema` y est ;
`schemas/` n'est toujours copié dans aucune image. Le synthétiseur produit des expériences que le run
joue ensuite.
1. **Le JSON Schema valide au run (`annatar run`, `annatar campaign run`, `gothmog run`), jamais au plan ;
   `schemas/` copié dans l'image d'Annatar, qui porte Gothmog ; le parseur ne garde que ce que le schéma ne
   sait pas dire** (recommandé). _Ce que ça fait_ : un scénario valide en CI l'est au run, et l'inverse ; la
   décision de #165 tient pour le plan, M120 et son test restent (le commentaire du test réécrit) ; le
   synthétiseur ne change pas, ses expériences sont validées quand elles sont jouées.
2. Deux validateurs, tenus égaux par un test de parité sur tous les documents du dépôt et les cas refusés
   des tests. _Ce que ça fait_ : rien ne change au run ni dans les images ; deux vérités à tenir, et un
   cas que les tests n'ont pas peut encore passer l'un et pas l'autre.
3. Rien ne change. _Ce que ça fait_ : aucun coût ; le schéma figé n'est appliqué qu'en CI, et un document
   écrit hors du dépôt n'est jugé que par le parseur.

**Q8. Le catalogue : la forme seule, ou tout ?**
_Ce qu'on sait_ : le catalogue change chaque semaine par ses entrées ; son `version: "1.0"` n'est lu par
personne. `proven` entre aux deux schémas avant le gel quelle que soit la réponse (§3.4) : ce n'est pas
une question.
1. **La forme figée (le schéma, le sens des statuts, `is_ready`, la séparation `techniques` / `faults`),
   les entrées libres** (recommandé). _Ce que ça fait_ : ajouter une technique ne touche à aucun numéro ;
   un catalogue d'un autre majeur est refusé, dit, par chaque lecteur.
2. Tout versionné : chaque entrée ajoutée change le mineur. _Ce que ça fait_ : un lecteur sait de quel
   catalogue il parle ; un bump par technique, et un CHANGELOG plein de numéros.
3. Les entrées figées aussi : une technique ne change plus de sens sans un majeur. _Ce que ça fait_ : le
   plus strict ; une panne qui passe `implemented` devient un mineur, une technique retirée un majeur.

**Q9. L'interface de fournisseur : publique pour qui, et que deviennent les crochets optionnels ?**
_Ce qu'on sait_ : seuls des adaptateurs du dépôt existent ; le registre des sources est fermé ; au-delà de
l'interface, le cœur appelle onze méthodes, passe un argument non déclaré, lit quatorze crochets par
`getattr` et quatre attributs (§2.4) ; un crochet absent fait taire la fonction qui le lit. La 1.x promet
« nouveaux clouds et moteurs ajoutés sans rien casser » (`ROADMAP.md:70`).
1. **Publique pour un adaptateur écrit dans le dépôt, par une PR. Tout ce que le cœur lit entre dans
   l'interface : les onze méthodes, l'argument, `dry_run` et `read_only`, et les quatorze crochets, chacun
   avec un défaut qui dit ce qu'il ne fait pas. Aucun chargement d'adaptateur extérieur avant la 1.x**
   (recommandé). _Ce que ça fait_ : MC2 (AWS) écrit contre une interface complète ; la préparation et la
   console disent « non vérifiable » ou « non suivi » plutôt que de se taire ; aucun code tiers ne tourne
   avec les droits de réponse ; CTR5 prend 4 à 5 jours.
2. Publique pour un adaptateur du dépôt ; les onze méthodes, l'argument et les attributs dans l'interface ;
   les quatorze crochets dits hors contrat, extensions d'Azure, dans une liste fermée qu'un test tient.
   _Ce que ça fait_ : un jour de moins ; un adaptateur sans eux tourne, mais ne suit pas la coupure des
   sessions, ne cherche pas les règles orphelines, ne voit pas une quarantaine altérée, et rien ne le dit.
3. Publique pour un adaptateur hors du dépôt dès la 1.0 : un point d'entrée (`entry_points`), un chargeur,
   tout déclaré comme en 1. _Ce que ça fait_ : un tiers étend Eregion sans PR ; un lot de plus, et une
   frontière de sécurité neuve (du code tiers sur l'hôte de la watch) à ajouter au modèle de menace.
4. Rien de public : seul le vocabulaire des capacités est figé. _Ce que ça fait_ : rien à écrire ; la
   promesse de la 1.x tient sur la relecture seule.

**Q10. Où un schéma se lit-il au-dehors ?**
_Ce qu'on sait_ (avant CTR6, qui a tranché 1) : l'`$id` des schémas, `https://github.com/grootcyber/eregion/schemas/…`, ne pointe vers
aucun fichier servi tel quel (hypothèse : GitHub sert un fichier sous `/blob/<ref>/`, pas sous
`/schemas/`) ; le site sert `docs/` par Pages, avec le manuel public.
1. **`docs/contrats/` sur le site : un JSON Schema par contrat de données (signaux, expérience,
   catalogue), une page par contrat (ce qui est figé, la règle, l'historique des versions), l'`$id` à
   l'adresse du site, versionnée ; une brique du manuel par contrat** (recommandé). _Ce que ça fait_ :
   un éditeur et un outil tiers résolvent le schéma ; un test tient les copies égales à `schemas/`.
2. `schemas/` dans le dépôt seul, lu sur GitHub. _Ce que ça fait_ : rien à copier ; l'`$id` reste une
   adresse qui ne répond pas, et la page qui dit la règle n'existe pas.
3. Un paquet à part, publié, qui porte les schémas. _Ce que ça fait_ : un tiers l'installe et l'épingle ;
   une publication de plus, qui reste à Jonathan comme toute release.

**Q11. Comment le CHANGELOG et la release disent-ils un changement de contrat ?**
_Ce qu'on sait_ : un fragment n'a que quatre sections (`scripts/release.py:66`, `changes/README.md`) ;
rien ne relie aujourd'hui un changement de contrat à sa ligne. Ce que dit une dépréciation est Q4 ; ici,
seulement où elle s'écrit.
1. **Aucune section nouvelle : la ligne commence par « Contract `<nom>` X.Y », dans la section qui
   convient (Added pour un ajout, Changed pour une casse, une dépréciation ou un mineur
   de sûreté de Q3.1, ce dernier avec la mention « (sûreté) ») ; `make release` compare
   chaque empreinte à celle du tag précédent, refuse s'il manque la ligne, et écrit le tableau des versions
   dans le corps de la release** (recommandé). _Ce que ça fait_ : un lecteur de la release voit les
   contrats d'un coup d'œil ; un oubli bloque la porte, pas la relecture.
2. Deux sections nouvelles, Deprecated et Removed, comme Keep a Changelog. _Ce que ça fait_ : la forme
   habituelle ; `release.py`, `test_release.py` et chaque outil qui lit les sections changent, et rien ne
   relie encore l'empreinte à la ligne.
3. Rien d'automatique : la relecture veille. _Ce que ça fait_ : aucun code ; un oubli passe.

**Q12. À quelle release se fait le gel, et quelle règle vaut d'ici là pour les lots en vol ?**
_Ce qu'on sait_ : la ROADMAP dit « la 1.0 les fige » (`ROADMAP.md:72`). Des lots touchent un contrat
entre CTR2 et la 1.0 : V31 (le statut `proven`), DEF3 à DEF7 (des `Signal` internes, hors contrat si
Q5.1), les suites de MC1. Les versions 0.x d'ici là sont des releases comme les autres.
1. **Le gel à la release 1.0.0 : la forme de ce jour-là devient la `1.0` de chaque contrat. D'ici là, la
   table et les échantillons se réécrivent sans que le numéro bouge ; un lot qui change un contrat les met
   à jour et le dit dans son fragment** (recommandé). _Ce que ça fait_ : les lots en vol ne paient rien de
   plus qu'une table tenue à jour ; ce que la ROADMAP dit est tenu à la lettre ; la règle du §3.1 commence
   à la 1.0.0, et la porte de `make release` s'arme ce jour-là : avant, elle dit un contrat changé sans
   refuser (CTR6).
2. Le gel à la release qui porte CTR6 (une 0.7.x) : la règle vaut dès cette release, la 1.0 comprise.
   _Ce que ça fait_ : la 1.0 sort sur des contrats déjà tenus une release ; V31 et les lots de décembre
   paient un mineur s'ils changent une forme ; la porte de `make release` s'arme dès cette release.
3. Le gel à la fusion de CTR2. _Ce que ça fait_ : le plus tôt ; mais CTR3 à CTR5 changent encore les
   formes, et chacun devrait bumper ce qu'il vient de figer ; la porte de `make release`, qui n'existe
   qu'avec CTR6, s'arme à la première release après CTR6.

---

## 7. Le découpage en lots d'implémentation

Proposé, sur les options recommandées ; il se refait sur les réponses. Estimations en jours de travail
effectif, à ±50 %, comme la ROADMAP. Chaque lot demande sa plage de mutants à l'Orchestre.

| Lot | Contenu | Fini quand | Dépend de | Mutants | Sessions | Estimation |
|---|---|---|---|---|---|---|
| **CTR2** | **Le registre et l'empreinte.** Une constante de version par contrat, là où il vit (`eregion_core/signals.py`, les deux schémas, `glorfindel/providers/interface.py`) ; `tests/unit/test_contracts.py` (dans `TOGETHER`, `scripts/component_check.py`) : l'empreinte canonique de chaque contrat face à **sa propre table**, un fichier par contrat (`tests/contracts/<contrat>/empreintes.json`), et ses échantillons du jour (`tests/contracts/<contrat>/echantillons/`), lus par le lecteur : CTR3, CTR4 et CTR5, qui tournent en parallèle, n'éditent jamais le même fichier, comme CI5 l'a voulu pour le CHANGELOG et les mutants ; la règle dans `docs/sessions.md` et les fichiers de rôle, avec celle de Q12 pour les lots en vol. Aucun comportement ne change. Ce qu'il empreinte se lit sur Q5, Q8 et Q9, mais jusqu'au gel la table et les échantillons se réécrivent sans changer de numéro : CTR3 à CTR5 les mettent à jour, chacun dans le répertoire de son contrat. | Une forme changée sans que la table suive : rouge, avec le contrat et la règle. Un numéro changé sans sa ligne dans la table : rouge. Chaque échantillon se lit. | Q1, Q2, Q3, Q4, Q12 | ~6 : l'empreinte qui ignore un champ requis ; une description comptée (un faux rouge) ; un échantillon non lu ; la table non relue | General ; relecture Glorfindel, Annatar, Gothmog | 2 j |
| **CTR3** | **Les signaux.** `signal_format` écrit par Annatar ; la watch lit l'absent comme `1` et refuse un majeur inconnu (dit, compté) ; `respond` passe par l'admission pour les champs, et garde `detection` d'un fichier local et `recovery_complete` du répertoire de restore ; `schemas/signal.schema.json`, tenu égal à `_FIELDS` ; les lignes de Gothmog dites hors contrat (Q6.1). | Une ligne d'aujourd'hui sans le champ est admise comme avant ; une ligne `signal_format: 2` est refusée et comptée ; `respond` ignore un champ inconnu ; un `recovery_complete` du répertoire de restore lève toujours l'isolation, et pas ailleurs ; le schéma publié et l'admission disent la même chose ; la table et les échantillons de CTR2 suivent. | CTR2, Q5, Q6 | ~7 : le majeur inconnu admis ; l'absent refusé ; `respond` qui lève sur un champ inconnu ; `respond` qui refuse `recovery_complete` du répertoire de restore ; `respond` qui l'admet hors de ce répertoire ; le schéma qui diverge | Glorfindel, Annatar | 2 j |
| **CTR4** | **L'expérience et le catalogue** (en place, ci-dessous). `schema_version` requis, les cinq scénarios mis à jour (leurs échantillons d'avant deviennent des cas de refus dit) ; le JSON Schema au run chez Annatar et Gothmog, jamais au plan (M120 et son test gardés, son commentaire réécrit) ; `schemas/` copié dans l'image d'Annatar et dans `scripts/image_check.py` ; le parseur réduit ; `proven` aux deux schémas, si V31 ne l'a pas fait ; `version: "1"` lu par chaque lecteur du catalogue ; `scenario.schema.json` retiré ou réduit à un renvoi. | Un scénario sans numéro est refusé au run avec la raison ; un document refusé l'est en CI comme au run ; le plan d'une campagne ne lit toujours pas le schéma (M120 attrapé) ; l'image d'Annatar contient `schemas/` ; une entrée et une panne `proven` valident ; un catalogue `version: "2"` refusé, dit, par chaque lecteur. | CTR2, Q7, Q8 ; V31 en dépendance molle (fusionné ou non, CTR4 part) | ~9 : le run qui ne valide pas ; le parseur qui accepte ce que le schéma refuse ; un lecteur du catalogue qui ignore la version ; `proven` refusé par l'un des schémas ; `schemas/` absent de l'image | Annatar, Gothmog, Glorfindel | 3–4 j |
| **CTR5** | **L'interface de fournisseur.** Les onze méthodes déclarées, chacune avec un défaut fermé ; `rules_at_isolation` dans la signature d'`observed_actors` ; `dry_run`, `read_only` déclarés, `_subscription_id` remplacé par un nom public ; les quatorze crochets déclarés avec un défaut qui dit ce qu'il ne fait pas (Q9.1), et la préparation et la console qui le disent ; `INTERFACE_VERSION` ; le majeur déclaré par chaque adaptateur, refusé s'il diffère ; un test qui relit le cœur et échoue sur un nom non déclaré ; les exemples de `CONTRIBUTING.md` et du README réalignés, vérifiés par un test. | Un adaptateur qui n'implémente que l'interface passe la préparation en disant ce qu'il ne vérifie pas et ce qu'il ne suit pas ; un adaptateur d'un autre majeur est refusé ; un `connector.<nom>` ajouté au cœur sans l'interface : rouge ; la machine à invariants reste verte sur AWS ; un exemple de doc qui diverge d'une signature : rouge. | CTR2, Q9 | ~9 : un défaut qui dit « prêt » ; un crochet absent qui se tait ; le majeur non lu ; le test de relecture du cœur qui manque un `getattr` ; un exemple de doc non comparé | Glorfindel, Console | 4–5 j |
| **CTR6** | **La publication et la release.** `docs/contrats/` (un schéma et une page par contrat, l'`$id` à l'adresse du site, un test qui tient les copies égales) ; une brique du manuel par contrat ; `scripts/release.py` : l'empreinte comparée au tag précédent, la ligne « Contract … » exigée, le tableau des versions dans le corps ; `changes/README.md`. **La porte s'arme au gel** (Q12) : à partir de la release 1.0.0 si Q12.1, de la release qui porte CTR6 si Q12.2, de la première release après CTR6 si Q12.3. Avant, la ligne est facultative : `make release` dit seulement « contract `<nom>` changed (0.x, not frozen) » dans sa sortie, sans refuser, et le corps de la PR de version et les notes de la release portent la table « ### Contracts », où la ligne du contrat dit `changed` ; un lot de décembre ne paie rien de plus que sa table tenue à jour. L'`$id` compte dans l'empreinte des deux schémas : en le mettant à l'adresse du site, CTR6 réécrit leur ligne `1.0` (`tests/contracts/experience/`, `tests/contracts/catalogue/`). | Avant le gel, `DRY_RUN=1` sur une 0.x dont une empreinte a changé sans ligne passe, et le dit « 0.x » ; au gel, `DRY_RUN=1` sur la même empreinte changée sans ligne est refusé, avec le contrat ; avec la ligne, il passe ; le tableau des versions apparaît dans le corps ; chaque schéma publié est celui de `schemas/`. | CTR3, CTR4, CTR5 ; Q10, Q11, Q12 | ~6 : la comparaison au mauvais tag ; la ligne non exigée au gel ; la porte armée avant le gel ; une copie qui diverge | General, Orchestre (`release.py`) | 2 j |

**CTR2, en place (#1350)**. Les quatre numéros sont à `1.0` : `SIGNAL_FORMAT` (`eregion_core/signals.py`),
le `version` de chacun des deux schémas, `INTERFACE_VERSION` (`glorfindel/providers/interface.py`). Aucun
code ne les lit encore. Le registre est `tests/unit/contracts.py`, le test `tests/unit/test_contracts.py`.
Ce que chaque empreinte couvre :
- **`signaux`** : les champs de `Signal` et lesquels sont requis, `CHANNEL_EVENTS`, `_FIELDS`, `_TOP`,
  `SEVERITIES`, les formes (`_RUN_ID`, `_SIGNAL_ID`, `_RESOURCE_TYPE`), les bornes d'`attack_time` et
  `DURATION_BOUNDS_S`. Ses échantillons sont des lignes écrites par l'émetteur d'Annatar et admises par
  `admit` sans champ retiré. D'autres échantillons se placent aux bornes : à chaque borne, forme ou refus
  du canal, une ligne admise juste à la borne et une refusée juste après, avec la raison attendue. Les
  cas couverts : les durées, `attack_time`, `run_id` (sa longueur, `..`), `signal_id` (`:`, la longueur),
  `resource_type` (`/`, la longueur), un autre `provider`, les gravités, l'espace de travail, les
  événements refusés et une technique inconnue ;
- **`experience`** : le schéma entier, sans ses annotations. Ses échantillons sont une technique sans
  numéro (provisoire, §3.1, 7), une technique numérotée et une panne, lues par le schéma, par le parseur
  d'Annatar et par Gothmog ;
- **`catalogue`** : le schéma du catalogue et `READY_STATUSES`. Son échantillon est lu par le schéma
  et par les deux chargeurs de techniques, qui n'y voient pas les pannes ;
- **`fournisseur`** : les membres publics de `CloudConnector` et de `DetectionConnector`, et un
  `__init__` s'il y en a un. Pour chacun, la signature avec ses types et ses défauts, ce que rend la
  méthode, si elle est abstraite, et les attributs avec leur type. S'y ajoutent les champs de
  `Capability` et de `ProviderCapabilities`, les noms communs et la signature de `capabilities_of`. Son
  échantillon est un adaptateur écrit contre l'interface du jour. Il se construit, déclare ses capacités
  dans le vocabulaire commun et accepte chaque appel que permettent les signatures de l'interface. Et
  chaque défaut qu'il hérite, appelé sur des entrées fixes, fait ce que l'échantillon consigne
  (`DEFAULTS`).

**Ce que l'empreinte voit, et ce qu'elle ne voit pas.**
- Elle voit la **forme** : ce qu'un schéma accepte ou refuse, les constantes de l'admission, les
  signatures et leurs types.
- Elle ne voit pas le corps du code : ni la logique de refus d'`admit`, ni le corps d'un défaut. C'est
  voulu. Une refonte sans effet ne doit pas faire monter un numéro après le gel.
- Le **comportement** se prouve par les échantillons, lus par les vrais lecteurs : aux bornes pour les
  signaux, par les défauts consignés pour l'interface.
- Reste à la relecture un resserrement qu'aucun échantillon n'atteint, ou un sens qui change sans que
  la forme bouge (§5). Le lot qui le fait ajoute l'échantillon qui le montre.

Les crochets lus par `getattr` et les onze méthodes hors de l'interface (§2.4, au 30/11) n'y sont pas encore :
CTR5 les déclare, puis réécrit la ligne `1.0` de la table.

**CTR3, en place (#1360).** Le numéro des signaux est lu. Ce qui a changé :
- **Annatar écrit `signal_format: 1`** en tête de chaque ligne (`annatar/signals/emitter.py`), le
  majeur seul (Q2.1). La classe `Signal` ne change pas : le champ est celui de la ligne, pas de
  l'enveloppe (`SIGNAL_FORMAT_FIELD`, `eregion_core/signals.py`).
- **La watch** lit une ligne sans le champ comme `1` (`FORMAT_ABSENT`), admise à l'identique.
  Elle refuse un autre majeur que les siens (`FORMAT_MAJORS`), ou ce qui n'est pas un entier
  (`true`, `"1"`, `null`) : le refus passe avant tout le reste de la ligne, il est dit et compté
  (`format_refusal`, `channel_refusals.json`). Le champ n'entre jamais dans la ligne nettoyée, ni
  dans les champs ignorés. La recherche du moment d'un restore (`attack_moment`) passe par la même
  admission.
- **`glorfindel respond`** lit les champs par la même admission (`admit_local`, `admit_fields`). Un
  champ inconnu est ignoré et dit. Un champ de tête inconnu levait ; les sous-champs de `raw_signal`
  et de `context` d'un `attack_started` étaient lus, et ne le sont plus : sa requête, sa source et
  son espace de travail (`detection_query`, `detection_source`, `log_analytics_workspace_id`) sont
  toujours ceux d'une règle chargée, `respond` compris. Une `detection` écrite à la main garde son
  `raw_signal`. Un événement qui n'est ni d'un injecteur ni du
  défenseur est refusé et dit ; il passait au modèle. Les entrées du défenseur, que le canal refuse,
  sont gardées à part (`LOCAL_EVENTS`) : `detection` et `detection_timeout`, écrites à la main (le
  README, `scripts/simulate_annatar.py`), et `recovery_complete`. Leurs `raw_signal` et `context`
  sont gardés entiers, avec le même format et les mêmes formes. Un `recovery_complete` n'est garanti
  que lu dans `~/.glorfindel/recovery_signals/`, et lève alors l'isolation. Lu ailleurs, il passe à
  la décision sans garantie, et la levée attend un humain (`agent.py`, la précondition de la
  levée). « Refusé ailleurs », au §3.2, veut dire cela : jamais garanti, la levée retenue. Les
  bornes de l'admission (le moment, les durées, les techniques, l'espace de travail) restent au
  canal. La recherche borne encore le moment et les durées, `respond` compris.
- **`schemas/signal.schema.json`** dit la ligne du canal en JSON Schema (draft-07, `version: "1.0"`).
  `tests/unit/contracts.py` (`signal_schema_from_code`) le reconstruit depuis les constantes de
  l'admission, et le test exige les deux égaux, annotations à part. Un second test passe chaque
  échantillon, et chaque échantillon modifié par une trentaine de cas limites, au schéma et à
  l'admission : ils disent la même chose. Seule exception, ce que la watch sait à sa lecture : le
  moment autour de maintenant, ses techniques, les espaces de sa config. Le schéma prend la ligne,
  et ses descriptions le disent. Une limite connue : un motif JSON Schema se lit par `re.search`
  en Python, et `$` y prend une fin de ligne finale (`"a\n"`), que `fullmatch` refuse. Aucun
  écrivain du dépôt n'en écrit. Une autre : le `json` de Python lit `NaN` et `Infinity`, que le
  schéma admet comme nombres et que l'admission refuse (une durée, un moment non finis). Aucun
  écrivain du dépôt n'en écrit non plus.
- **Gothmog** reste hors du contrat (Q6.1) : sa doc et son émetteur le disent, ses lignes ne portent
  pas le champ.
- **La table et les échantillons** : la ligne `1.0` de `tests/contracts/signaux/empreintes.json`
  est réécrite. L'empreinte voit désormais le nom du champ, ce qu'un absent vaut et les majeurs lus.
  Deux échantillons s'ajoutent : `annatar-ctr3.jsonl`, les lignes de l'émetteur d'aujourd'hui (un
  test exige les mêmes clés que ce qu'il écrit), et `annatar-ctr3.bornes.json`, le format à sa
  borne (absent, `1`, `1.0` admis ; `2`, `0`, `true`, `"1"`, `null` refusés). Ceux de 0.6.14, sans le
  champ, restent : ils doivent toujours passer. Le numéro reste `1.0` (Q12).

**CTR5, en place (#1375).** L'interface de fournisseur dit ce que le cœur lit d'un connecteur (Q9.1) ; le
membre lu sur la classe qui lui échappait, `perimeter_nsg_now`, est déclaré depuis CTR5b (#1864, §2.4).
Ce qui a changé :
- **Les vérifications et les lectures** que le cœur appelle (`glorfindel/providers/declared.py`,
  `Verifications`) : les onze du §2.4, et trois que le cœur lit depuis l'inventaire du 30/11
  (`control_topology`, `client_network`, `permission_mode`) ; vingt au 07/12, avec `vm_power` (DET1),
  les quatre de la probation (LEV4) et `lift_unreadable` (BLK1c). Chacune a un défaut qui ne prétend rien :
  une vérification rend `ok` faux avec sa raison (« not verifiable »), un balayage ou un retrait ne
  fait rien et le dit, une lecture lève `NotProvided`, le régime des identifiants vaut `unknown`.
  Jamais « prêt », jamais « rien ».
- **Les dix-huit crochets** (`Hooks` ; le quinzième, `drain_blocked_ip`, ajouté par ISO6b, le seizième, `isolate_withholding`, par ISO10b, le dix-septième, `perimeter_nsg_now`, par CTR5b, le dix-huitième, `migrate_grouped`, par BLK2b4, avant le gel), chacun avec un défaut qui lève `NotProvided` en disant ce
  qu'il ne suit pas. Le cœur les lit par `provided(connector, nom)` (`interface.py`) : le défaut de
  l'interface n'est pas un crochet, la passe qui le lirait ne fait rien, comme avant. `perimeter_nsg_now`
  se lit sur la classe (`provided(…, on_class=True)`) : un double qui répond à tout nom n'est pas
  interrogé, comme quand la remise le lisait par `getattr(type(connector), …)`.
- **La préparation le dit** (`readiness.provider_gaps`) : deux réserves, `provider_unverified` et
  `provider_unfollowed`, qui nomment chaque membre laissé au défaut. La console les montre dans la
  fenêtre d'activation, comme les autres réserves. Azure ne laisse rien : sa préparation ne change pas.
- **`observed_actors`** déclare `rules_at_isolation`. **Les trois attributs** sont déclarés sans
  valeur, posés par l'instance de l'adaptateur : `dry_run`, `read_only` et `account_id`, le nom
  public du compte où il agit (l'abonnement d'Azure ; le cœur ne lit plus `_subscription_id`).
  `explicit_credential`, `list_nsgs` et `grouped_host` (BLK2b2) restent à Azure, dans une liste fermée
  (`OUT_OF_CONTRACT`).
- **Le majeur** : `ProviderCapabilities.interface_major`, requis ; Azure et AWS déclarent `1`.
  `capabilities_of` refuse un autre majeur (`InterfaceRefused`), donc la préparation aussi.
- **Les tests** (`tests/unit/test_provider_interface.py`) : l'un relit le cœur (`glorfindel/` hors
  des adaptateurs, et la console) et échoue sur un `connector.<nom>`, un `getattr`, un `hasattr` ou un
  `provided` d'un nom que l'interface ne déclare pas. Un connecteur se tient dans un nom qui finit par
  `connector` (`self._connector`, `ttl_connector`), se construit sur place (`AzureConnector(…).x`), ou
  se lit sur sa classe (`type(connector)`, `getattr(type(connector), …)` : depuis CTR5b, qui a déclaré
  `perimeter_nsg_now`, lu ainsi et jusque-là invisible) : c'est la limite de la relecture, et deux
  lectures ont reçu ce nom (`enquiry/lecteur.py`,
  `watch/rules.py`). L'autre compare les exemples de `CONTRIBUTING.md` et du README aux signatures
  (les paramètres, leurs défauts, leurs annotations, le retour) ; le registre des sources est devenu
  public (`DETECTORS`), fermé : une source s'y ajoute par une PR.
- **La table et l'échantillon** : la ligne `1.0` de `tests/contracts/fournisseur/empreintes.json`
  est réécrite. L'empreinte voit ce que l'interface hérite de `declared.py`, les attributs déclarés
  sans valeur, la liste fermée et les noms des deux tables de phrases. L'échantillon devient
  `adaptateur_1_0.py` : son majeur déclaré, ses attributs posés, chaque défaut hérité consigné.
  Celui de 0.6.14 ne se construirait plus (le majeur est requis) : il est réécrit, non gardé. Le
  numéro reste `1.0` (Q12).
- **Une limite connue** : les valeurs rendues restent des `dict` dits dans les docstrings (§3.5,
  « Les valeurs rendues ») ; le cœur construit toujours `AzureConnector` lui-même (MC2, §5).


**CTR4, en place (#1604).** Le numéro de l'expérience et celui du catalogue sont lus. Ce qui a changé :
- **`schema_version` est requis** (`schemas/experiment.schema.json`, `required`). Une expérience sans
  lui, ou d'une autre version, est refusée pour cela seul, avant ses champs : « schema_version
  absent … add schema_version: "1" » (`experiment_version_refusal`, `eregion_core/experiment.py`).
  Un nombre (`schema_version: 1`) n'est pas le texte `"1"`. Les cinq scénarios le reçoivent, la clé
  seule.
- **Le schéma s'applique au run.** Le parseur d'Annatar (`validate`, `load`) et le `load_fault` de
  Gothmog appellent `run_refusals`. `annatar run` refuse le run avec la raison
  (`RunOutcome.refused`), avant la garde de la watch et tout appel au cloud ; `gothmog run` aussi.
  `annatar campaign run` garde son ordre : la garde de la watch de la campagne d'abord, puis la
  campagne passe `running` (son manifeste écrit), puis chaque entrée est refusée au run de son
  scénario, avec la raison, avant tout appel au cloud et sans remise à zéro (`REFUSED_NO_RESET`). Un schéma qu'on ne peut appliquer (`jsonschema` absent, `schemas/` absent) refuse le run :
  jamais joué sans validation. **Jamais au plan** : le synthétiseur valide ce qu'il écrit avec
  `schema=False` ; M120 et `test_atomic_synthesizes_without_jsonschema` restent, son commentaire dit
  le plan indépendant du schéma par choix, et un test de plus tient le chemin `local-script`.
- **Le parseur réduit** à ce que le schéma ne dit pas : le YAML lisible, une table, un moteur de
  `KNOWN_ENGINES`, une cible présente et en table, et les règles de Stratus (jamais une VM, jamais
  une panne). Le nom, la description, la technique, les étapes, `engine_ref`, `engine_args` et le
  type de la cible sont au schéma. `engine_ref` n'est jamais vide ni blanc (`minLength`, `pattern`,
  dans le schéma d'expérience et les deux définitions du catalogue) : l'ancien parseur refusait un
  moteur sans référence, la relecture r1 l'a vu perdu, le schéma le tient. Le moteur atomique garde ses sondes (M90) en défense.
- **L'image** des injecteurs copie `schemas/` (`annatar/Dockerfile`) ; `scripts/image_check.py` y
  passe chaque expérience livrée au schéma, et exige qu'il refuse par lui-même.
- **`proven`** entre aux deux schémas : statut d'une expérience, d'une entrée et d'une panne du
  catalogue ; ses règles d'une entrée prête valent pour `implemented` comme pour `proven`.
- **Le catalogue** dit son majeur, `version: "1"` (`"1.0"`, la forme de 0.6.14, se lit majeur 1).
  `catalog_refusal` le lit pour chacun de ses lecteurs : le planificateur d'Annatar, l'écriture de
  règles de Glorfindel (vides, et dit), le plan d'un exercice (`ValueError`), la console
  (`/api/catalog`, l'erreur dite) et l'analyse. Un autre majeur : refusé, dit, rien n'en est lu.
- **`scenario.schema.json`** n'est plus qu'un renvoi (`$ref`) vers le schéma d'expérience.
- **La table et les échantillons** : les lignes `1.0` de `tests/contracts/experience/empreintes.json`
  et `tests/contracts/catalogue/empreintes.json` sont réécrites. La technique sans numéro devient
  un cas de refus (`technique-sans-numero.refus.yaml`) ; s'ajoutent une panne prouvée, un catalogue
  de majeur 1 où une entrée et une panne sont prouvées, et un catalogue de majeur 2, refusé par
  chaque lecteur. Le numéro reste `1.0` (Q12). Après la relecture r1, les deux lignes sont réécrites
  une fois de plus : `engine_ref` jamais vide ni blanc.
- **Une limite** : une campagne planifiée avant CTR4 a écrit ses scénarios sans `schema_version`.
  Au run, chaque entrée est refusée, la raison dite, et le manifeste dit de la replanifier
  (`annatar campaign plan`, qui écrit le numéro ; `REPLAN_UNNUMBERED`, `annatar/campaign/runner.py`).
  Le refus reste un refus : seul le texte s'ajoute. Une campagne ne se répare pas à la main.

**CTR6, en place (#1653).** Les contrats sont publiés, et la release les dit. Ce qui a changé :
- **`docs/contrats/` sur le site** (Q10.1), en anglais, statique, sans script : un index qui dit la
  règle (§4), une page par contrat (`signaux`, `experience`, `catalogue`, `fournisseur` : où il vit,
  ce qui est figé, son numéro, la table de ses versions) et une copie, octet pour octet, de chaque
  schéma de `schemas/` (`signal`, `experiment`, `technique_catalog`, en `.schema.v1.json`). L'accueil
  du site y mène. `tests/unit/test_release_contracts.py` tient les copies égales, une page par contrat
  du registre, le numéro de la page égal au plus haut de la table, chaque ligne de la table sur sa
  page, et les liens résolus.
- **L'`$id` à l'adresse du site** : `https://grootcyber.github.io/eregion/contrats/<nom>.schema.v1.json`,
  pour les trois schémas et le schéma que le test tire du code des signaux. L'`$id` compte dans
  l'empreinte de l'expérience et du catalogue : leurs lignes `1.0` sont réécrites, le numéro reste
  `1.0` (Q12). L'empreinte des signaux lit les constantes de l'admission, pas l'`$id` : elle ne bouge
  pas.
- **La porte de la release** (Q11.1, Q12.1), dans `scripts/release_contracts.py` (des fonctions pures)
  appelé par `scripts/release.py`. `make release` lit les tags dans Git (`fetch --tags`, puis
  `git tag --list`), prend le plus haut strictement sous la version, et compare chaque table
  d'`origin/main` à la sienne (`git show`, jamais GitHub). Avant le gel (une 0.x), un contrat changé
  est dit, « contract `<nom>` changed (0.x, not frozen) », avec sa ligne trouvée ou non, sans refus.
  À partir de la release 1.0.0, il est refusé, nommé, sans la ligne « Contract `<nom>` X.Y » (X.Y le
  numéro le plus haut de sa table) dans la section de la version ; de même un contrat nouveau, une
  table retirée ou illisible, ou l'absence d'un tag précédent. `make release-draft` repasse la même
  porte sur la section du CHANGELOG d'`origin/main`.
- **La table des numéros** (« ### Contracts », chaque contrat, son numéro, ce qui a changé depuis le
  tag précédent, l'adresse des pages) finit le corps de la PR de version et les notes de la release ;
  #releases garde les notes seules.
- **Une limite** : la table des versions de chaque page se tient à la main. Le test exige chaque ligne
  de la table d'empreintes sur la page, pas ce qu'elle dit du changement.

**Le total** : de 13 à 15 jours de travail, environ 37 mutants. L'écart vient de deux lots : CTR4 (3 jours
sans surprise, 4 si l'image d'Annatar ou le parseur résistent) et CTR5 (4 jours, 5 si les défauts des
crochets demandent des cartes ou des lignes de console neuves).

**Le chemin critique** : CTR2 (2 j), puis CTR5 (4 à 5 j), le plus long des trois qui tournent en
parallèle (CTR3, CTR4, CTR5), puis CTR6 (2 j), soit 8 à 9 jours de travail, plus une relecture et une
fusion par lot. V31 n'y est pas : CTR4 part sans l'attendre. Avec des réponses vers le 07/12, les fusions
sont estimées vers le 10/12 pour CTR2, le 17/12 pour CTR5 et le 22/12 pour CTR6.
À +50 %, le chemin critique prend 12 à 13 jours.

---

## 8. Ce que la note a trouvé dans le code et la doc

Relevé sans rien corriger : la note ne touche aucun code ni aucune autre doc.

1. **Les deux schémas refusent `proven`** : celui du catalogue, pour une technique et pour une panne
   (`schemas/technique_catalog.schema.json:59-64`, `:403-408`), et celui d'expérience
   (`schemas/experiment.schema.json:32`), alors que tous les lecteurs le comprennent depuis STM1g
   (`eregion_core/experiment.py:36`). V31 (#892) le porte. CTR4 l'a fait.
2. **`version: "1.0"` du catalogue n'est lu par personne**, et n'a jamais changé en treize modifications.
   CTR4 : `version: "1"`, lu par chaque lecteur.
3. **Deux validateurs pour le schéma d'expérience** : le JSON Schema en CI, le parseur d'Annatar au run
   (`annatar/runner/parser.py:81`). Rien ne les tient égaux. CTR4 : le parseur applique le schéma au
   run et ne garde que ce qu'il ne dit pas.
4. **Le commentaire de `test_atomic_synthesizes_without_jsonschema`** (`tests/unit/test_campaign_synthesizer.py:257-258`)
   dit l'image d'Orodruin sans `jsonschema` (« extra `dev` only ») ; elle l'a depuis HY1
   (`pyproject.toml:41-43`). Seul `schemas/` y manque encore. CTR4 : l'image le porte, le commentaire
   dit le plan indépendant du schéma par choix.
5. **`schemas/scenario.schema.json` reste cité pour l'éditeur** (`CONTRIBUTING.md:119`, `README.md:768`)
   alors que c'est le schéma d'expérience que la CI applique : un auteur peut suivre le mauvais.
   CTR4 : un renvoi, les deux citations pointent le schéma d'expérience.
6. **Cinq scénarios sans `schema_version`** (§2.2). CTR4 l'y a mis.
7. **`glorfindel respond` lit plus strictement que le canal** sur les champs (un champ de tête inconnu
   lève) et plus largement sur les événements (`detection` passe) : `glorfindel/signals.py:21` face à
   `glorfindel/watch/runs_channel.py:22-28`.
8. **Les lignes de Gothmog portent une gravité hors de la liste** (`severity: "info"`,
   `gothmog/signals/emitter.py:41`) et ne sont lues par personne (§2.1).
9. **Le cœur lit, au-delà de `CloudConnector`, onze méthodes, un argument, quatorze crochets et quatre
   attributs** (§2.4) : l'adaptateur AWS ne passerait pas la préparation, et lèverait sur `observed_actors`.
10. **Le cœur construit `AzureConnector` lui-même**, en 32 endroits de 8 fichiers (§2.4).
11. **La doc d'extension est en retard sur les signatures** (`CONTRIBUTING.md:84-112`, `README.md:783-797`,
    `:837-841`), et le README enregistre une source par un nom privé (`_DETECTORS`, `README.md:794`).
12. **L'`$id` des schémas n'est pas une adresse qui répond** (hypothèse, Q10).
13. **Le « v1 » des deux schémas est tenu par un test qui ne voit que le numéro**
    (`tests/unit/test_experiment_schema.py:41`) : onze commits de forme l'ont passé.
