# Les contrats publics, figés et versionnés (CTR1, #1342) — conception

_Note de conception, sans code, 30/11. Un critère de la 1.0 (`ROADMAP.md:76`) : « Contrats publics figés
et versionnés : signaux, schéma d'expérience, catalogue, interface de fournisseur. » Et plus haut
(`ROADMAP.md:72`) : « En 0.x, schémas, signaux et interface peuvent encore changer ; la 1.0 les fige. »
Aucun lot ne le portait. La note fait l'inventaire, lu dans le code de `main` (`b049e62b`, 30/11),
dit ce que « figé et versionné » voudrait dire pour chacun, et pose les questions. **Rien n'est
tranché** : chaque choix porte « proposé », et les neuf questions du §6 attendent Jonathan. Le
découpage du §7 suppose les options recommandées ; il se refait sur ses réponses._

---

## 0. En bref

- **Aucun des quatre contrats ne porte de version qui bouge.** Les deux schémas disent « v1 » dans leur
  `$id` depuis le 14/10, et ont changé onze fois sans que ce « v1 » bouge. Le catalogue dit
  `version: "1.0"` depuis le 30/06, en treize changements, et personne ne lit ce champ. Les signaux et
  l'interface de fournisseur n'ont aucun numéro.
- **Le vrai contrat n'est pas toujours là où on le cherche.**
  - Celui des signaux est l'admission de la watch (`glorfindel/signal_origin.py`), pas la classe
    `Signal`.
  - Celui de l'interface de fournisseur déborde de `CloudConnector` : le cœur appelle neuf méthodes
    qu'elle ne déclare pas.
  - Celui du schéma d'expérience a deux validateurs : le JSON Schema, lancé en CI seulement, et le
    parseur d'Annatar, écrit à la main, qui tourne au run.
- **Le dépôt a déjà la forme qu'il faut, ailleurs.** Le rapport de run porte `run_format: 1` et lit un
  rapport sans ce champ comme `0` (C1). Les formats signés portent leur domaine
  (`eregion.watch-beat/1`, `eregion.action-request/1`). Les zones qui parlent au modèle sont figées
  par une empreinte (`USER_SHA256`). Il s'agit de reprendre ces formes, pas d'en inventer.
- **Proposé** :
  - un numéro par contrat, indépendant de la version d'Eregion ;
  - un ajout ne casse rien, une casse change le majeur ;
  - un test d'empreinte, rouge si un contrat change sans son numéro, et des échantillons de la v1 que
    le lecteur d'aujourd'hui doit toujours lire ;
  - les schémas publiés sur le site ;
  - une ligne de CHANGELOG qui nomme chaque changement de contrat, vérifiée par `make release`.
- **Le découpage proposé** : cinq lots, CTR2 à CTR6, de 12 à 14 jours. CTR2, le registre et
  l'empreinte, part dès que Q2 et Q3 sont tranchées.

---

## 1. Ce que « public » veut dire ici

Un contrat est public quand quelqu'un qui n'écrit pas le code d'en face en dépend. Cinq sortes de
lecteurs passent ces frontières, et la règle de compatibilité dépend d'eux :

| Qui | Exemple | Ce qui compte |
|---|---|---|
| un autre composant, à la même version | Annatar écrit une ligne de signal, la watch du même hôte la lit | rien ne casse dans le dépôt : un test de parité suffit |
| un autre hôte, à une autre version | Imladris déployé d'abord, Orodruin ensuite (`infra/orodruin/README.md:79-82`, « Le passage ») | un lecteur plus récent lit un écrit plus ancien ; un lecteur plus ancien refuse fermé, et le dit |
| une bibliothèque publique épinglée | Atomic Red Team, Stratus Red Team, appelés par `engine_ref` | l'identifiant est le leur ; l'épingle (`PIN`) tient leur contrat, pas le nôtre |
| un opérateur ou un client | un scénario écrit à la main, la couverture lue dans la console | ce qu'il a écrit hier se lit encore demain, ou on lui dit pourquoi |
| un contributeur | un adaptateur de fournisseur, une source de détection | une signature stable, une doc qui dit la vraie signature |

**Ce qui n'est pas un contrat public** (proposé) : le contexte qu'écrit le RulePoller dans ses propres
signaux, l'état de `~/.glorfindel/`, la ligne de debug du cycle, les routes de la console. Ils changent
avec le code qui les écrit et qui les lit, dans le même processus ou la même image.

---

## 2. L'inventaire, lu dans le code de `main`

Lu le 30/11 sur `b049e62b`. Les lignes citées sont celles de ce commit.

### 2.1 Les signaux

| | |
|---|---|
| **Où il vit** | l'enveloppe : `eregion_core/signals.py:30-41`, la classe `Signal`, dix champs (`signal_id`, `timestamp`, `provider`, `resource_id`, `resource_type`, `ttp`, `severity`, `event`, `raw_signal`, `context`). **Le contrat effectif** : ce que la watch admet, `glorfindel/signal_origin.py` — les événements (`CHANNEL_EVENTS`, `:59`), les champs de chacun (`_FIELDS`, `:62-71`), les champs de tête (`_TOP`, `:72`), la forme d'un identifiant de run (`_RUN_ID`, `:74`), les gravités (`SEVERITIES`, `:80`), les bornes d'`attack_time` (`:91-92`) et des durées (`DURATION_BOUNDS_S`, `:120`), les techniques connues (`known_techniques`, `:151`, lues dans le catalogue). Le fichier : `runs/annatar/<run_id>_signals.jsonl` (`eregion_core/runs_layout.py:20-22`). |
| **Qui le produit** | Annatar : `annatar/signals/emitter.py:59-84` ; `attack_started` en trois endroits (`annatar/runner/engine.py:457`, `:601`, `:851`), avec `attack_time`, `detection_timeout_s`, `detection_max_s` ; `detection_missed` (`:1243`). Gothmog écrit le même gabarit, en dictionnaire et non par la classe (`gothmog/signals/emitter.py:32-48`), quatre événements (`gothmog/runner/engine.py:447`, `:503`, `:532`), dans `runs/gothmog/`, que la watch ne lit pas. Glorfindel lui-même : `recovery_complete`, par `glorfindel restore --wait`, jamais par le canal (`glorfindel/signal_origin.py:30-36`). |
| **Qui le lit** | la watch, par le canal `runs/annatar/` (`glorfindel/watch/runs_channel.py:19-54`) ; `glorfindel respond <fichier>` (`glorfindel/cli.py:236-243`, `glorfindel/signals.py:9-22`) ; le fil de la console (`eregion_console/api.py:1123`) ; la TUI (`glorfindel/tui.py:522`). Au-dehors : personne. Les signaux ne passent aucun hôte : le canal d'exercice porte le rapport d'un run, jamais ses signaux (`eregion_core/exercise_channel.py:86-88`). La conception DEF1 prévoit d'y faire entrer les alertes de l'hébergeur (`docs/design/alertes-hebergeur.md`, §3). |
| **Ce qui le teste** | `tests/unit/test_signal_origin.py:84` (`test_the_inventory_of_the_injectors_is_the_channels`) : lit `annatar/runner/engine.py` par son arbre syntaxique, et exige que chaque événement émis, avec chacun de ses champs, soit ce que le canal admet ; `:41`, `:48`, `:68`, `:78` : l'admission ; `tests/unit/test_signals.py` : l'émetteur ; `tests/unit/test_runs_channel.py` : le canal. Rien ne fige la forme d'une version à l'autre. |
| **Sa version** | aucune. Ni champ dans la ligne, ni constante, ni doc. |
| **Son histoire** | né le 22/05 dans `annatar/signals/schema.py` (`1821c9a0`), des gravités de techniques ajoutées le 25/05 (`f30ee74e`), déplacé dans le cœur partagé le 27/10 (D1, `b6408c5a`). L'admission, elle, a changé sept fois du 28/10 au 18/11 : SEC3 (`3390d4b2` : seuls deux événements admis ; `attack_adapted` retiré), SEC4a (`addffedc` : `attack_time` borné), SEC4c (`8c43202d`), SEC8 (`9c4e8c59` : durées bornées, techniques connues seules, espace de travail de la config seul), SEC16 (`a6a70657`), SEC18 (`615e9bb0` : un répertoire par écrivain), SEC-F (`8b830ca0` : la gravité, l'identifiant de signal et le type de ressource d'une forme bornée). Chacun a resserré ce qui est admis ; aucun ne s'est vu dans un numéro. |

**Ce que l'inventaire montre** :
- **Deux lecteurs, deux règles.** Le canal ignore un champ inconnu (`glorfindel/watch/runs_channel.py:22-28`,
  « so a field added by a newer Annatar can't make Signal(**data) raise »). `glorfindel respond` construit
  `Signal(**data)` tel quel (`glorfindel/signals.py:21`) : un champ de tête inconnu lève une erreur, et
  n'importe quel événement passe, `detection` compris (c'est l'exemple du README, `README.md:416-424`).
- **La gravité vient d'une table d'Annatar** (`eregion_core/signals.py:12-27`), une donnée plus qu'un
  contrat : la watch n'en prend que la forme (`SEVERITIES`), jamais l'urgence seule (SEC-E).

### 2.2 Le schéma d'expérience

| | |
|---|---|
| **Où il vit** | `schemas/experiment.schema.json` : `$id` en `…/experiment.schema.v1.json` (`:3`), `additionalProperties: false` à la racine (`:8`), `schema_version` facultatif et constant à `"1"` (`:10`), `kind` (`technique` par défaut, `:12`), `status` (`implemented` ou `planned`, `:32`). Le validateur : `eregion_core/experiment.py:61-71`. L'ancien `schemas/scenario.schema.json` reste, sans `$id`, cité pour l'autocomplétion de l'éditeur (`CONTRIBUTING.md:119`, `README.md:768`). |
| **Qui le produit** | les scénarios d'Annatar, écrits à la main (`annatar/scenarios/azure/`, douze fichiers) ; le synthétiseur des campagnes (`annatar/campaign/synthesizer.py:287`, `schema_version: "1"`) ; les pannes de Gothmog (`gothmog/experiments/`, quatre fichiers) ; demain, un opérateur ou un client (`CONTRIBUTING.md`, « How to add a scenario »). |
| **Qui le lit** | Annatar, par son propre parseur (`annatar/runner/parser.py:81`, `validate`, écrit à la main) ; Gothmog, par son moteur (`gothmog/runner/engine.py`) et ses sondes (`gothmog/probes.py:3`). **Le JSON Schema ne tourne qu'en CI** : `eregion_core/experiment.py:11-13` le dit (« Validation is a dev/CI concern »), alors que `jsonschema` est déjà une dépendance déclarée des images (`pyproject.toml:41-43`, `requirements/annatar.txt`, `requirements/glorfindel.txt`). Les bibliothèques publiques lisent `engine_ref`, leur propre identifiant. |
| **Ce qui le teste** | `tests/unit/test_experiment_schema.py:31` (chaque scénario d'Annatar valide), `:163` (chaque panne déclarée), `:176` (un champ inconnu refusé), `:41` (`test_schemas_are_versioned` : l'`$id` finit par `.v1.json`, le titre par `v1`, `schema_version` vaut `"1"` — il échoue si le numéro bouge, jamais si la forme bouge sans lui) ; `tests/unit/test_campaign_synthesizer.py:184`. |
| **Sa version** | « v1 » dans l'`$id` et le titre ; `schema_version: "1"` porté par sept des douze scénarios d'Annatar et par les quatre pannes ; absent des cinq scénarios les plus anciens (`account-creation.yaml`, `data-exfiltration.yaml`, `lateral-movement.yaml`, `privilege-escalation.yaml`, `ransomware-vm.yaml`). |
| **Son histoire** | onze changements des deux schémas du 14/10 au 15/11, « v1 » jamais bougé : E1 (`9d05b1ad`, 14/10), sa relecture (`693bb591`), R1 (`e191adae`, `07c20628` : une sonde faite d'espaces refusée), G1 (`f7398245` : `effect`, `during`), SEC14 (`b8e65c3b` : `script_sha256`), REN1 (`3f037ca3` : l'`$id` suit le compte renommé), VM3 (`5a6abd4a` : `engine_args`, `revert`), VM3b (`003c94cb` : `requires_probe` **devient requis**, un resserrement qui refuse ce que VM3 acceptait), R2a (`3f6ae335` : `graph_probe`), RID2 (`bb1e96cd` : une cible `entra_id` sans groupe). Des ajouts surtout, et un resserrement au moins. |

### 2.3 Le catalogue

| | |
|---|---|
| **Où il vit** | `technique_catalog.yaml` (son champ `version: "1.0"`, `:70`) ; son schéma, `schemas/technique_catalog.schema.json` (`$id` en `.v1.json`, `:3` ; `version` requis, une chaîne quelconque, `:13`) ; les statuts : `implemented` ou `planned` au schéma (`:59-64`), et `proven` dans le code (`eregion_core/experiment.py:30-42`, `READY_STATUSES`, `is_ready`). |
| **Qui le produit** | les sessions, à la main : Annatar pour les techniques, Gothmog pour les pannes (liste `faults:` à part). |
| **Qui le lit** | le planificateur et la garde du destructif d'Annatar (`annatar/campaign/catalog.py:150`, `catalog_destructive`) ; l'écriture de règles de Glorfindel (`glorfindel/detection_authoring.py:62-69`) ; l'admission du canal (`glorfindel/signal_origin.py:151-163`, une technique inconnue du catalogue et des règles est refusée) ; la matrice de couverture de la console (`eregion_console/coverage.py:8`) ; le plan d'un exercice (`eregion_core/exercise_plan.py:46`) ; l'analyse (`analysis/triage.py:64`) ; le banc (`scripts/bench_run.py:213`). Il est copié dans les images (`glorfindel/Dockerfile:60`, `annatar/Dockerfile:56`) et monté en lecture seule par compose (`docker-compose.yml:272` et quatre autres). Au-dehors : le client le lit dans la console, comme couverture. |
| **Ce qui le teste** | `tests/unit/test_experiment_schema.py:37` (le catalogue valide), `:205` à `:230` (les pannes à part, invisibles des deux chargeurs de techniques) ; `tests/unit/test_catalog_ready.py` (`proven` compte comme `implemented`, jamais `planned`) ; l'empreinte des scripts (`script_sha256`, `tests/unit/test_injector_guards.py`). |
| **Sa version** | `version: "1.0"` dans le fichier, inchangé depuis sa création le 30/06 (`79cf4f7b`) ; lu par aucun code (aucune lecture de ce champ dans `annatar/`, `glorfindel/`, `eregion_core/`, `eregion_console/`). « v1 » dans l'`$id` du schéma. |
| **Son histoire** | treize changements du 30/06 au 21/11, dont les pannes (G0, `aebcf621`), R1 (`07c20628`), G1 (`f7398245`), SEC14 (`b8e65c3b`), VM3 et VM3b, R2a, RID2, G1c (`7e22516b` : deux pannes passent `implemented`), G1f (`1d2ee0ab`). Le statut `proven` (STM1g, 0.6.2) est compris par tous les lecteurs, mais le schéma le refuse encore : aucune entrée ne peut l'écrire (V31, #892). |

**Ce que l'inventaire montre** : le catalogue mêle deux choses qui vieillissent autrement. **Sa forme**
(les champs, le sens des statuts, la forme d'un identifiant) est un contrat. **Ses entrées** (une
technique de plus, une panne qui passe `implemented`) sont des données : elles changent chaque
semaine, et un lecteur plus ancien les lit sans peine.

### 2.4 L'interface de fournisseur

| | |
|---|---|
| **Où il vit** | `glorfindel/providers/interface.py` : `Capability` (`:17-28`), `ProviderCapabilities` (`:31-48`), les quatre noms du vocabulaire commun (`:52-55` : `network_quarantine`, `network_rules`, `session_drain`, `restore_point`), `capabilities_of` (`:58-72`), `DetectionConnector` (`:75-124`), `CloudConnector` (`:127-266` : dix méthodes abstraites, sept avec un défaut). Les déclarations : `glorfindel/providers/azure/capabilities.py:18-40`, `glorfindel/providers/aws/capabilities.py:23-44`. Le registre des sources : un dictionnaire fermé, `glorfindel/detectors.py:19-23`, et `detector_for` (`:55`). |
| **Qui le produit** | les adaptateurs : `AzureConnector` (`glorfindel/providers/azure/connector.py:41`), `AwsConnector` (`glorfindel/providers/aws/connector.py:35`, écrit contre un monde simulé, MC1) ; les sources : `AzureMonitorDetector` (`glorfindel/providers/azure/monitor.py:18`), `AzureActivityDetector` (`activity.py:293`), `AzureEntraDetector` (`entra.py:237`). Les faux mondes des tests : `tests/unit/fake_azure.py:210`, `tests/unit/fake_aws.py:110`. |
| **Qui le lit** | le cœur neutre de Glorfindel (`glorfindel/response/`, `glorfindel/agent.py`, la watch) ; la préparation, qui lit les droits déclarés (`glorfindel/readiness.py`). Au-dehors : un contributeur qui écrit un adaptateur (`CONTRIBUTING.md:79-112`, « How to add a detection source », « How to add a cloud provider » ; `README.md:778-841`). Aucun adaptateur hors du dépôt : rien ne charge un adaptateur qui n'est pas dans le registre. |
| **Ce qui le teste** | `tests/unit/test_provider_boundary.py:98` (aucun SDK hors de son adaptateur ; aussi étape CI), `:125` et `:133` (la dette connue ne fait que baisser), `:151` (les droits déclarés par Azure sont ceux que lit `check_permissions`), `:164` (chaque connecteur déclare ses capacités), `:220` (la préparation lit la déclaration) ; `tests/unit/test_invariants_aws.py:1318` (la machine à invariants sur le faux AWS). Rien ne fige une signature. |
| **Sa version** | aucune. La docstring de `Capability` dit seulement « `name` is stable » (`:20`). |
| **Son histoire** | né avec A1 et MC0 le 26/10 (`18df2d61`), changé huit fois jusqu'au 25/11 : AL1 (`a1c5f39a` : `plane` des sources), C2 (`c528c508` : le plan des identités), SEC4c (`8c43202d` : `before_attack_time` devient exigé, sans quoi un restore est refusé — un resserrement du sens, la signature inchangée), REC1 (`9d5eacb0` : `observed_restore`), LEV2 (`3792c8e6` : `observed_actors`, `observed_rights`), MID1 (`87b5018b` : `set_aside`), DOS4 (`21cd56f0` : `dossier_reads`), RSM3 (`34f230c0` : `vm_gone`). Sept ajouts avec un défaut, un resserrement. |

**Ce que l'inventaire montre** :
- **Le cœur appelle neuf méthodes que l'interface ne déclare pas**, toutes définies dans l'adaptateur
  Azure seul (`glorfindel/providers/azure/readers.py`, `sweep.py`, `backup.py`) :
  - `check_permissions` (`glorfindel/audit.py:429`, `glorfindel/readiness.py:123`) ;
  - `check_nsg_access` (`audit.py:556`, `readiness.py:203`, `glorfindel/posture.py:321`) ;
  - `check_backup_points` (`audit.py:618`, `posture.py:260`) ;
  - `check_compute_access` (`audit.py:698`) ;
  - `vm_os` (`readiness.py:195`) ;
  - `sweep_vm_rules` (`glorfindel/cli.py:1605`, `:1626`) ;
  - `remove_orphan_rule` (`glorfindel/orphans.py:188`) ;
  - `recent_changes` (`glorfindel/reassert.py:99` ; l'adaptateur AWS en a une, `aws/connector.py:64`) ;
  - `private_ip_owners`, lue par `getattr` (`glorfindel/agent.py:3270`) et par la watch
    (`glorfindel/watch/rules.py:27`).

  Un adaptateur qui n'implémente que `CloudConnector` ne passe pas la préparation : l'interface d'aujourd'hui
  n'est pas tout ce qu'un adaptateur doit tenir.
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
2. **La règle de compatibilité** (Q3) :
   - **un ajout** (un champ facultatif, un événement, une capacité, une méthode avec un défaut, une
     valeur d'énumération) change le mineur. Un lecteur plus ancien l'ignore, ou le refuse fermé et le
     dit, jamais ne le lit de travers. Un événement inconnu refusé par une watch plus ancienne, c'est
     déjà le comportement d'aujourd'hui : fermé ;
   - **une casse** change le majeur : un champ retiré ou renommé, un sens qui change, un champ qui
     devient requis, une méthode qui devient abstraite, une validation qui refuse ce qu'elle acceptait.
     VM3b et SEC4c (§2.2, §2.4) en seraient ;
   - **une dépréciation** : le champ ou la méthode reste lu, et dit déprécié, pendant une durée à
     trancher (Q3).
3. **Le sens de la compatibilité** : un lecteur d'une version lit tout document du même majeur, à son
   mineur ou plus bas. Un lecteur plus ancien qu'un document le refuse fermé, et dit pourquoi, par
   exemple « format 1.3, ce lecteur va jusqu'à 1.2 : mettre Glorfindel à jour ». C'est la direction
   du « passage » d'Imladris à Orodruin, et celle d'une campagne relue après une mise à jour.
4. **Le gel à la 1.0** : chaque contrat part en `1.0` avec la forme qu'il a sur `main` le jour du gel.
   Tout ce qui précède est de la 0.x, comme la ROADMAP le dit déjà. Le « v1 » des deux schémas devient
   leur `1.0` réel : le nom ne change pas, il commence à vouloir dire quelque chose.
5. **Un test d'empreinte** (proposé, CTR2) : pour chaque contrat, une empreinte canonique de sa forme,
   comparée à une table `{version: sha256}` écrite dans le test, à la manière de `USER_SHA256`
   (`tests/unit/test_cycle_line.py:320-321`). La forme change sans que le numéro bouge : rouge, avec
   le contrat et la règle. Le numéro bouge sans que la table ait sa ligne : rouge aussi. Ce qui ne
   compte pas dans l'empreinte : les descriptions, l'ordre des clés, les commentaires.
6. **Des échantillons figés** (proposé) : pour chaque version publiée, quelques documents de cette
   version, gardés dans le dépôt. Le lecteur d'aujourd'hui doit les lire tous. L'empreinte dit qu'on
   a changé ; les échantillons disent qu'on n'a rien cassé.
7. **La publication** (Q8) : un schéma lisible au-dehors pour chaque contrat de données, une page par
   contrat, une brique du manuel public.
8. **Le CHANGELOG et la release** (Q9) : chaque changement de contrat dit son nom et son nouveau numéro,
   et `make release` refuse une release dont une empreinte a changé sans cette ligne.

### 3.2 Les signaux

| | Proposé (Q4) |
|---|---|
| **Ce qui est figé** | la ligne du canal : les dix champs de l'enveloppe, les deux événements admis, leurs champs, leurs formes et leurs bornes, c'est-à-dire `CHANNEL_EVENTS`, `_FIELDS`, `_TOP`, `SEVERITIES`, `_RUN_ID`, les bornes de `signal_origin`. Pas le contexte qu'écrit le RulePoller : interne à la watch. |
| **Le numéro** | `SIGNAL_FORMAT = (1, 0)` dans `eregion_core/signals.py`, écrit dans chaque ligne par Annatar et Gothmog (`signal_format: 1`, le majeur). Une ligne sans ce champ se lit `1` : les lignes d'aujourd'hui sont la v1. Un majeur que la watch ne connaît pas : refusé, dit, compté (`channel_refusals.json`), comme un événement inconnu. |
| **Un ajout** | un champ facultatif dans `raw_signal` ou `context`, un événement nouveau, une gravité nouvelle. Une watch plus ancienne ignore le champ (elle le fait déjà, `runs_channel.py:22-28`) ou refuse l'événement : fermé. |
| **Une casse** | un champ retiré ou renommé, une borne resserrée (`ATTACK_TIME_MAX_AGE_S` raccourci), un événement retiré, un champ qui devient requis. |
| **Le test** | l'empreinte de la forme admise (les constantes ci-dessus, la liste des champs de `Signal`) ; des lignes de la v1 dans le dépôt, que l'admission accepte toujours ; le test de parité d'aujourd'hui (`test_signal_origin.py:84`) reste. |
| **Un seul lecteur** | `glorfindel respond` lit comme le canal : les champs inconnus ignorés, les mêmes formes, ou une règle dite à part pour un fichier local, puisqu'il décide aussi sur `detection` (le README le montre). |
| **Publié** | `schemas/signal.schema.json`, la ligne du canal en JSON Schema, tenu égal à `_FIELDS` par un test (le code reste la source). |

### 3.3 Le schéma d'expérience

| | Proposé (Q5) |
|---|---|
| **Ce qui est figé** | `schemas/experiment.schema.json`, entier. |
| **Le numéro** | dans le schéma : `$id` versionné et un champ `version` du schéma (`1.0`) ; dans chaque document : `schema_version: "1"`, le majeur, **requis à partir du gel**. Les cinq scénarios qui ne le portent pas le reçoivent dans le même lot. |
| **Un ajout** | un champ facultatif, une valeur d'énumération (`engine`, `resource_type`). |
| **Une casse** | un champ requis de plus, un motif resserré, une valeur retirée. VM3b (`requires_probe` requis) en aurait été une. |
| **Un seul validateur** | le JSON Schema valide aussi au run : Annatar (`annatar/runner/parser.py`) et Gothmog le lancent avant tout, `jsonschema` étant déjà dans les deux images. Le parseur d'Annatar ne garde que ce qu'un schéma ne sait pas dire (un moteur connu de lui, `KNOWN_ENGINES`). Deux validateurs qui divergent, c'est un scénario qui passe la CI et que le run refuse, ou l'inverse. |
| **Le test** | l'empreinte du schéma, sans ses descriptions ; les douze scénarios et les quatre pannes d'aujourd'hui gardés comme échantillons de la v1 ; `test_schemas_are_versioned` lit la table au lieu d'un « v1 » écrit en dur. |
| **`scenario.schema.json`** | retiré, ou réduit à un renvoi vers le schéma d'expérience : deux schémas pour un même fichier, c'est deux vérités. |

### 3.4 Le catalogue

| | Proposé (Q6) |
|---|---|
| **Ce qui est figé** | **la forme** : `schemas/technique_catalog.schema.json`, le sens de chaque statut (`planned`, `implemented`, `proven`) et la règle `is_ready`, la séparation `techniques` / `faults`. **Pas les entrées** : ajouter une technique, passer une panne `implemented`, c'est une donnée, sans numéro. |
| **Le numéro** | `version: "1"` dans le fichier, le majeur de son schéma, **lu** par ses lecteurs (aujourd'hui, par personne) : un majeur inconnu refusé, dit. Le schéma porte `1.0`. |
| **`proven`** | entre au schéma **avant le gel**, comme ajout : tous les lecteurs le comprennent déjà (`is_ready`), et figer un schéma qui le refuse figerait un trou. Si V31 (#892) l'a fait d'ici là, rien à faire ici. |
| **Un ajout** | un champ facultatif d'une entrée, un statut nouveau qu'`is_ready` lit fermé (`False` pour l'inconnu, `experiment.py:39-42`). |
| **Une casse** | un statut qui change de sens, un champ requis de plus, un identifiant dont la forme change. |
| **Le test** | l'empreinte du schéma et de `READY_STATUSES` ; le catalogue du jour du gel gardé comme échantillon. |

### 3.5 L'interface de fournisseur

| | Proposé (Q7) |
|---|---|
| **Ce qui est figé** | ce qu'un adaptateur doit tenir pour que Glorfindel tourne : les signatures de `CloudConnector` et de `DetectionConnector`, **et les neuf méthodes que le cœur appelle déjà** (§2.4), déclarées dans l'interface avec un défaut qui ne prétend rien (`NotImplementedError` ou « ne sait pas » : la préparation dit alors « non vérifiable », jamais « prêt ») ; les noms des capacités ; la forme de `Capability`. |
| **Le numéro** | `INTERFACE_VERSION = (1, 0)` dans `interface.py` ; chaque adaptateur déclare le majeur qu'il tient, dans sa déclaration de capacités (`ProviderCapabilities`) ; `capabilities_of` refuse un adaptateur d'un autre majeur. |
| **Un ajout** | une méthode avec un défaut fermé, une capacité nouvelle, un argument facultatif. Les sept ajouts du §2.4 en étaient. |
| **Une casse** | une méthode abstraite de plus, un argument requis, un sens resserré (SEC4c en était un), une capacité renommée. |
| **Le test** | l'empreinte des signatures (`inspect.signature` de chaque méthode publique, l'ensemble des abstraites, les noms des capacités) ; le faux AWS et l'adaptateur AWS déclarent `1` et passent la machine à invariants, comme aujourd'hui. |
| **Les valeurs rendues** | typées (`TypedDict`) pour ce que le cœur lit vraiment (`verified`, `method`…), ou dites comme une limite connue. Proposé : une limite connue en 1.0, typées en 1.x : c'est le plus long, et rien ne passe un hôte. |
| **La doc** | les exemples de `CONTRIBUTING.md` et du README tirés des vraies signatures, ou vérifiés par un test qui compare leur texte aux signatures. |

---

## 4. Les options, et ce qu'elles coûtent

Chaque ligne est une question du §6 ; l'option recommandée vient en premier.

| Décision | Recommandé | Ce que ça coûte | Les autres, et pourquoi pas d'abord |
|---|---|---|---|
| périmètre (Q1) | les quatre | rien de plus que la ROADMAP ; la 1.0 tient sa date | le rapport de run en plus (petit, déjà numéroté) ; tous les formats qui passent un hôte (deux à trois semaines de plus) |
| le numéro (Q2) | un par contrat, `MAJEUR.MINEUR`, le majeur seul dans la donnée | un champ dans chaque document, une constante par contrat | le mineur aussi dans la donnée (chaque ajout réécrit chaque fichier) ; la version d'Eregion (un bump des quatre pour un champ d'un seul) |
| la compatibilité (Q3) | ajout mineur, casse majeure ; déprécié gardé deux releases mineures d'Eregion au moins | une règle dite, des échantillons à garder | une seule release (un opérateur qui saute une version casse) ; aucune dépréciation (chaque nettoyage devient un majeur) |
| les signaux (Q4) | la ligne du canal, `signal_format` dans la ligne, un seul lecteur | trois écrivains et deux lecteurs touchés | le dataclass entier (fige l'interne du RulePoller) ; aucun numéro (rien ne passe un hôte aujourd'hui, mais DEF1 viendra) |
| l'expérience (Q5) | `schema_version` requis, le JSON Schema aussi au run | cinq fichiers, deux lecteurs ; aucune dépendance nouvelle | parité testée des deux validateurs (deux vérités tenues égales à la main) ; rien (« v1 » continue de ne rien dire) |
| le catalogue (Q6) | la forme figée, les entrées libres ; `proven` au schéma avant le gel | une lecture de `version` dans chacun de ses lecteurs | tout versionné (un bump par technique ajoutée) ; `proven` après le gel (un ajout mineur dès la 1.1) |
| le fournisseur (Q7) | public pour un adaptateur du dépôt ; les neuf méthodes déclarées | un lot de Glorfindel, trois jours | adaptateurs hors du dépôt (un chargeur, du code tiers avec les droits de réponse) ; rien de public (contredit « sans rien casser » de la 1.x, `ROADMAP.md:70`) |
| la publication (Q8) | `docs/contrats/` sur le site, `$id` à l'adresse du site | une page par contrat, des schémas copiés et tenus égaux | `schemas/` sur GitHub seul ; un paquet à part |
| la release (Q9) | une ligne « Contract … » vérifiée par `make release`, le tableau des versions dans la release | `scripts/release.py`, `changes/README.md` | deux sections nouvelles, Deprecated et Removed ; rien d'automatique |

---

## 5. Ce qui reste ouvert, quelles que soient les réponses

- **Le contexte d'un signal reste libre** : `context` porte des clés que la watch écrit pour elle-même
  (`plane`, `target`, `glorfindel/watch/runs_channel.py:72-76`). Le contrat ne fige que ce que le canal
  admet d'un injecteur.
- **Une empreinte ne voit que la forme.** Un sens qui change sans que la forme change (SEC4c : le même
  argument, devenu exigé) ne la fait pas bouger. Seuls un échantillon qui échoue, ou la relecture, le
  voient. Proposé : la règle de relecture le dit (« un sens resserré est une casse »).
- **Les bibliothèques publiques ont leur propre contrat**, tenu par leur épingle (`PIN`), pas par nous :
  un `engine_ref` qui disparaît en amont se voit à la montée de l'épingle, pas au gel.
- **Les formats voisins** (§2.5) gardent leurs numéros d'aujourd'hui, sans empreinte, si Q1 retient les
  quatre seuls.

---

## 6. Questions pour Jonathan

Une à la fois, dans l'ordre. L'option recommandée vient en premier. Rien n'est tranché ici : c'est
Driver qui les pose.

**Q1. Quels contrats la 1.0 fige-t-elle ?**
_Ce qu'on sait_ : la ROADMAP en nomme quatre (`ROADMAP.md:76`). Les formats qui passent vraiment un hôte
à deux versions sont ailleurs (§2.5 : le rapport de run, le battement signé, les fenêtres d'exercice),
et plusieurs ont déjà leur numéro. La 1.0 est attendue au 31/12.
1. **Les quatre de la ROADMAP, chacun réduit à ce qui passe une frontière** (recommandé). _Ce que ça
   fait_ : cinq lots (§7), de 12 à 14 jours ; les formats voisins gardent leur numéro d'aujourd'hui,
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

**Q3. Qu'est-ce qui casse, et combien de temps vit un déprécié ?**
_Ce qu'on sait_ : depuis E1 et MC0, les contrats ont reçu surtout des ajouts, et deux resserrements au
moins, VM3b et SEC4c (§2.2, §2.4) ; un client qui saute une release est le cas courant d'une mise à jour.
1. **Un ajout change le mineur, une casse le majeur (la liste du §3.1) ; un déprécié reste lu, et dit
   déprécié, jusqu'au majeur suivant du contrat, et pendant au moins deux releases mineures d'Eregion**
   (recommandé). _Ce que ça fait_ : un opérateur peut sauter une release sans rien perdre ; un nettoyage
   attend deux releases.
2. La même règle, un déprécié gardé une seule release mineure. _Ce que ça fait_ : on nettoie plus vite ;
   qui saute une version voit un champ refusé sans l'avoir vu déprécié.
3. Pas de dépréciation : une casse change le majeur, annoncée dans le CHANGELOG. _Ce que ça fait_ : le plus
   simple à tenir ; chaque nettoyage devient un majeur, que tous les lecteurs doivent suivre.

**Q4. Les signaux : qu'est-ce qui est figé, et la ligne porte-t-elle son numéro ?**
_Ce qu'on sait_ : le vrai contrat est l'admission (§2.1) ; aucun signal ne passe un hôte aujourd'hui ;
DEF1 prévoit d'y faire entrer les alertes de l'hébergeur ; `glorfindel respond` lit plus strictement que
le canal, et accepte des événements que le canal refuse.
1. **La ligne du canal (les dix champs, les deux événements, leurs champs et leurs bornes) ; un champ
   `signal_format` dans chaque ligne, absent lu comme `1` ; `respond` lit comme le canal** (recommandé).
   _Ce que ça fait_ : Annatar et Gothmog écrivent un champ de plus ; la watch refuse un majeur inconnu,
   compté ; un fichier local donné à `respond` est lu par la même admission, avec `detection` admis à
   part puisque c'est son usage.
2. Le dataclass `Signal` entier, avec le contexte qu'écrit le RulePoller. _Ce que ça fait_ : le contexte
   interne de la watch se fige aussi ; chaque clé de contexte ajoutée devient un mineur.
3. Aucun numéro dans la ligne : la version du code suffit, puisque l'écrivain et le lecteur sont sur le
   même hôte. _Ce que ça fait_ : rien à écrire maintenant ; le jour où un signal passe un hôte (DEF1, un
   injecteur tiers), un majeur sans champ pour le dire.

**Q5. Le schéma d'expérience : `schema_version` requis, et un seul validateur ?**
_Ce qu'on sait_ : cinq des douze scénarios n'ont pas `schema_version` ; le JSON Schema ne tourne qu'en
CI, le parseur d'Annatar écrit à la main tourne au run ; `jsonschema` est déjà dans les deux images.
1. **`schema_version` requis au gel (les cinq fichiers le reçoivent) ; Annatar et Gothmog valident par le
   JSON Schema avant tout run ; le parseur ne garde que ce que le schéma ne sait pas dire** (recommandé).
   _Ce que ça fait_ : un document sans numéro est refusé, avec la raison ; un scénario valide en CI l'est
   au run, et l'inverse.
2. `schema_version` requis ; deux validateurs, tenus égaux par un test de parité. _Ce que ça fait_ : rien
   ne change au run ; un test de plus, et deux vérités à tenir.
3. `schema_version` facultatif, comme aujourd'hui. _Ce que ça fait_ : un document sans numéro se lit
   comme `1` ; le jour d'un majeur `2`, il faudra deviner.

**Q6. Le catalogue : la forme seule, ou tout ? Et `proven` ?**
_Ce qu'on sait_ : le catalogue change chaque semaine par ses entrées ; son `version: "1.0"` n'est lu par
personne ; le schéma refuse `proven`, que tous les lecteurs comprennent (V31, #892).
1. **La forme figée (le schéma, le sens des statuts, `is_ready`), les entrées libres ; `version: "1"`,
   le majeur, lu par chaque lecteur ; `proven` entre au schéma avant le gel** (recommandé). _Ce que ça
   fait_ : ajouter une technique ne touche à aucun numéro ; un catalogue d'un autre majeur est refusé,
   dit ; le gel ne fige pas un trou.
2. Tout versionné : chaque entrée ajoutée change le mineur. _Ce que ça fait_ : un lecteur sait de quel
   catalogue il parle ; un bump par technique, et un CHANGELOG plein de numéros.
3. La forme figée, `proven` après le gel. _Ce que ça fait_ : le gel tient la date même si V31 tarde ; un
   ajout mineur dès la 1.1.

**Q7. L'interface de fournisseur : publique pour qui ?**
_Ce qu'on sait_ : seuls des adaptateurs du dépôt existent ; le registre des sources est fermé ; le cœur
appelle neuf méthodes hors de l'interface ; la 1.x promet « nouveaux clouds et moteurs ajoutés sans rien
casser » (`ROADMAP.md:70`).
1. **Publique pour un adaptateur écrit dans le dépôt, par une PR ; les neuf méthodes entrent dans
   l'interface avec un défaut qui ne prétend rien ; aucun chargement d'adaptateur extérieur avant la
   1.x** (recommandé). _Ce que ça fait_ : MC2 (AWS) écrit contre une interface figée et complète ; la
   préparation dit « non vérifiable » plutôt que d'échouer sur une méthode absente ; aucun code tiers
   ne tourne avec les droits de réponse.
2. Publique pour un adaptateur hors du dépôt dès la 1.0 : un point d'entrée (`entry_points`), un
   chargeur, la déclaration lue avant tout. _Ce que ça fait_ : un tiers étend Eregion sans PR ; un lot de
   plus, et une frontière de sécurité neuve (du code tiers sur l'hôte de la watch) à ajouter au modèle
   de menace.
3. Rien de public : seul le vocabulaire des capacités est figé. _Ce que ça fait_ : rien à écrire ; la
   promesse de la 1.x tient sur la relecture seule.

**Q8. Où un schéma se lit-il au-dehors ?**
_Ce qu'on sait_ : l'`$id` des schémas, `https://github.com/grootcyber/eregion/schemas/…`, ne pointe vers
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

**Q9. Comment le CHANGELOG et la release disent-ils un changement de contrat ?**
_Ce qu'on sait_ : un fragment n'a que quatre sections (`scripts/release.py:66`, `changes/README.md`) ;
rien ne relie aujourd'hui un changement de contrat à sa ligne.
1. **Aucune section nouvelle : la ligne commence par « Contract `<nom>` X.Y », dans la section qui
   convient (Added pour un ajout, Changed pour une casse) ; `make release` compare chaque empreinte à
   celle du tag précédent, refuse s'il manque la ligne, et écrit le tableau des versions dans le corps de
   la release** (recommandé). _Ce que ça fait_ : un lecteur de la release voit les contrats d'un coup
   d'œil ; un oubli bloque la porte, pas la relecture.
2. Deux sections nouvelles, Deprecated et Removed, comme Keep a Changelog. _Ce que ça fait_ : la forme
   habituelle ; `release.py`, `test_release.py` et chaque outil qui lit les sections changent, et rien ne
   relie encore l'empreinte à la ligne.
3. Rien d'automatique : la relecture veille. _Ce que ça fait_ : aucun code ; un oubli passe.

---

## 7. Le découpage en lots d'implémentation

Proposé, sur les options recommandées ; il se refait sur les réponses. Estimations en jours de travail
effectif, à ±50 %, comme la ROADMAP. Chaque lot demande sa plage de mutants à l'Orchestre.

| Lot | Contenu | Fini quand | Dépend de | Mutants | Sessions | Estimation |
|---|---|---|---|---|---|---|
| **CTR2** | **Le registre et l'empreinte.** Une constante de version par contrat, là où il vit (`eregion_core/signals.py`, les deux schémas, `glorfindel/providers/interface.py`) ; `tests/unit/test_contracts.py` (dans `TOGETHER`, `scripts/component_check.py`) : l'empreinte canonique de chaque contrat face à sa table, les échantillons de la v1 (`tests/contracts/<contrat>/1/`) lus par le lecteur d'aujourd'hui ; la règle dans `docs/sessions.md` et les fichiers de rôle. Aucun comportement ne change. | Un champ admis ajouté, un `required` de schéma, une signature de méthode changés sans le numéro : rouge, avec le contrat et la règle. Le numéro changé sans sa ligne dans la table : rouge. Chaque échantillon de la v1 se lit. | Q2, Q3 | ~6 : l'empreinte qui ignore un champ requis ; une description comptée (un faux rouge) ; un échantillon non lu ; la table non relue | General ; relecture Glorfindel, Annatar, Gothmog | 2 j |
| **CTR3** | **Les signaux v1.** `signal_format` écrit par Annatar et Gothmog ; la watch lit l'absent comme `1` et refuse un majeur inconnu (dit, compté) ; `respond` passe par l'admission ; `schemas/signal.schema.json`, tenu égal à `_FIELDS`. | Une ligne d'aujourd'hui sans le champ est admise comme avant ; une ligne `signal_format: 2` est refusée et comptée ; `respond` ignore un champ inconnu ; le schéma publié et l'admission disent la même chose. | CTR2, Q4 | ~6 : le majeur inconnu admis ; l'absent refusé ; `respond` qui lève sur un champ inconnu ; le schéma qui diverge | Glorfindel, Annatar, Gothmog | 2 j |
| **CTR4** | **L'expérience et le catalogue v1.** `schema_version` requis, les cinq scénarios mis à jour ; le JSON Schema au run chez Annatar et Gothmog, le parseur réduit ; `proven` au schéma du catalogue (si V31 ne l'a pas fait) ; `version: "1"` lu par chacun de ses lecteurs ; `scenario.schema.json` retiré ou réduit à un renvoi. | Un scénario sans numéro est refusé au run avec la raison ; un scénario refusé par le schéma l'est en CI et au run ; une entrée `proven` valide ; un catalogue `version: "2"` refusé, dit, par chaque lecteur. | CTR2, Q5, Q6 ; V31 | ~8 : le run qui ne valide pas ; le parseur qui accepte ce que le schéma refuse ; un lecteur du catalogue qui ignore la version ; `proven` refusé | Annatar, Gothmog, Glorfindel | 3 j |
| **CTR5** | **L'interface de fournisseur v1.** Les neuf méthodes déclarées, chacune avec un défaut fermé ; `INTERFACE_VERSION` ; le majeur déclaré par chaque adaptateur, refusé s'il diffère ; la préparation qui dit « non vérifiable » face à une méthode non implémentée ; les exemples de `CONTRIBUTING.md` et du README réalignés, vérifiés par un test. | Un adaptateur qui n'implémente que l'interface passe la préparation en disant ce qu'il ne vérifie pas ; un adaptateur d'un autre majeur est refusé ; la machine à invariants reste verte sur AWS ; un exemple de doc qui diverge d'une signature : rouge. | CTR2, Q7 | ~6 : un défaut qui dit « prêt » ; le majeur non lu ; un exemple de doc non comparé | Glorfindel | 3 j |
| **CTR6** | **La publication et la release.** `docs/contrats/` (un schéma et une page par contrat, l'`$id` à l'adresse du site, un test qui tient les copies égales) ; une brique du manuel par contrat ; `scripts/release.py` : l'empreinte comparée au tag précédent, la ligne « Contract … » exigée, le tableau des versions dans le corps ; `changes/README.md`. | Une release dont une empreinte a changé sans sa ligne est refusée (`DRY_RUN=1` le montre) ; le tableau des versions apparaît dans le corps ; chaque schéma publié est celui de `schemas/`. | CTR3, CTR4, CTR5 ; Q8, Q9 | ~5 : la comparaison au mauvais tag ; la ligne non exigée ; une copie qui diverge | General, Orchestre (`release.py`) | 2 j |

**Total** : de 12 à 14 jours, environ 31 mutants. CTR2 part dès que Q2 et Q3 sont tranchées ; CTR3,
CTR4 et CTR5 peuvent tourner en parallèle ensuite ; CTR6 ferme le critère. Le gel lui-même, c'est la
release qui porte CTR6 : la forme de ce jour-là devient la `1.0` de chaque contrat.

---

## 8. Ce que la note a trouvé dans le code et la doc

Relevé sans rien corriger : la note ne touche aucun code ni aucune autre doc.

1. **Le schéma du catalogue refuse `proven`** (`schemas/technique_catalog.schema.json:59-64`), que tous
   les lecteurs comprennent depuis STM1g (`eregion_core/experiment.py:36`). V31 (#892) le porte.
2. **`version: "1.0"` du catalogue n'est lu par personne**, et n'a jamais changé en treize modifications.
3. **Deux validateurs pour le schéma d'expérience** : le JSON Schema en CI, le parseur d'Annatar au run
   (`annatar/runner/parser.py:81`). Rien ne les tient égaux.
4. **`schemas/scenario.schema.json` reste cité pour l'éditeur** (`CONTRIBUTING.md:119`, `README.md:768`)
   alors que c'est le schéma d'expérience que la CI applique : un auteur peut suivre le mauvais.
5. **Cinq scénarios sans `schema_version`** (§2.2).
6. **`glorfindel respond` lit plus strictement que le canal** sur les champs (un champ de tête inconnu
   lève) et plus largement sur les événements (`detection` passe) : `glorfindel/signals.py:21` face à
   `glorfindel/watch/runs_channel.py:22-28`.
7. **Le cœur appelle neuf méthodes hors de `CloudConnector`** (§2.4) : l'adaptateur AWS ne passerait pas
   la préparation.
8. **La doc d'extension est en retard sur les signatures** (`CONTRIBUTING.md:84-112`, `README.md:783-797`,
   `:837-841`), et le README enregistre une source par un nom privé (`_DETECTORS`, `README.md:794`).
9. **L'`$id` des schémas n'est pas une adresse qui répond** (hypothèse, Q8).
10. **Le « v1 » des deux schémas est tenu par un test qui ne voit que le numéro**
    (`tests/unit/test_experiment_schema.py:41`) : onze changements de forme l'ont passé.
