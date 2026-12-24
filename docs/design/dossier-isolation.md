# Le dossier d'une isolation : les faits lus pour qu'un humain n'ait plus qu'à juger (DOS1, #727) — conception

_Conception — 11/11 (DOS1, #727), mise à jour le 22/11 (DOS1b, #1041), le 23/11 (DOS3b, #1063), le
24/11 (DOS4, #1138), le 29/11 (DOS5, #1309) et le 30/11 (DOS6, #1320 ; DOS7, #1321) — statut : **conception, questions tranchées** (§12, les
décisions de Jonathan du 12/11, du 23/11 et du 24/11). Codés : la ligne de debug (DOS2), l'étape 0 du
dossier avec son fichier (DOS3, 22/11), les lectures d'Azure, le fil `dossier` de la watch et un budget de
lectures par service (DOS4, 24/11, §11), les faits de KQL (DOS5, 29/11, §11), le dossier sur les cartes de la
console (DOS6, 30/11, §11), les messages dans le fil de la VM (DOS7, 30/11, §11) ; le reste ne l'est pas. Jonathan a décidé le
lot le 11/11 (« conception maintenant »), après l'enquête qu'il a menée à la main sur bree. Une
première mesure, DOS8, a été faite le 12/11, en lecture seule (§9.2) ; chaque autre fait nouveau
reste à mesurer au banc avant d'être cru (§9)._

> « J'aurais aimé que ce soit Glorfindel qui fasse tout ça, et pas moi qui passe mon temps à tout
> vérifier. » — Jonathan, le 11/11, après l'enquête sur l'isolement de bree.

**Lié** : [`levee-probation.md`](levee-probation.md) (LEV1, LEV2 : des faits « pour information » sur
la carte d'isolement, le modèle que ce document suit) ; [`corroboration.md`](corroboration.md)
(SEC-A3 : une preuve non forgeable avant une action autonome) ; [`identites.md`](identites.md) (IDM1 :
ce que tient chaque identité) ; [`docs/glorfindel.md`](../glorfindel.md) (l'enquête, les gardes de
`decide`, la vérification, la coupure suivie de DRN1, la porte de LEV2) ;
[`modele-de-menace.md`](modele-de-menace.md).

**Règle de lecture.** Ce qui est lu dans le dépôt est une affirmation, avec son fichier et sa ligne :
au commit `b59c2419` (11/11) pour le texte de DOS1, au commit `d543ec49` (22/11) pour ce que DOS1b
ajoute (les décisions, la mesure, ce qui a changé depuis). Les renvois à `glorfindel/agent.py` se
font par le contenu, le nom de la fonction, depuis DOS4 (24/11) : ses lignes bougent à chaque lot. Ce qui est dit d'Azure (le
journal d'activité, les métriques de l'hôte, les jobs du coffre, la santé des ressources) vient de la
documentation publique de Microsoft ou d'une mesure faite au banc, et le dit. Tout le reste est une
**hypothèse**, numérotée DH1 à DH13 (§9 ; DH13 vient de DOS1b), à mesurer avant le code qui en
dépend. Les chiffres de la nuit du 10/11 sont ceux du relevé de la session Tests (fiche du lot). Ceux du 12/11 (§9.2) viennent
de la mesure DOS8, faite par la session Tests et lue par Jonathan. Ce document les reprend sans les
avoir relus.

**Ce qui a changé depuis le 12/11 (22/11).**
- **La direction de la 0.7** (ENQ1, #1040) fait du dossier une source, de poids moyen, de la base de
  connaissance de l'enquête : au-dessous du banc et du verdict humain, au-dessus du raisonnement du
  modèle. La décision Q3 (« jamais au modèle en v1 ») tient. Le dossier nourrit la base, il n'entre
  pas dans le message du modèle (§4.4). Mais dans ENQ1, le modèle raisonne sur la base : le dossier y
  pèsera donc, de façon indirecte, sur ce que voit le modèle. C'est une question qu'ENQ1 posera à
  Jonathan.
- **DOS4 et DOS5 attendent la forme du catalogue d'ENQ1.** Les lectures du dossier sont aussi des
  lectures de l'enquête : elles se codent une seule fois, dans la forme que le catalogue fixera (§11).
- **Les plafonds de WCH1** (`tests/unit/test_file_sizes.py:20-25`) : `glorfindel/agent.py` ne peut
  plus grandir (3 753 lignes au plus), ni `glorfindel/cli.py`, ni `glorfindel/bot.py`, ni
  `eregion_console/api.py`. DOS3 sort donc du code d'`agent.py` au lieu de l'y ajouter : la
  composition vit dans `glorfindel/dossier.py`, et `store_cycle` (`glorfindel/agent.py`) ne gagne qu'un appel, payé par des lignes retirées d'abord (§11).

---

## 0. En bref

- **Le dossier, ce sont des faits, jamais un verdict.** Pour une isolation (et pour une carte qui
  propose d'isoler, Q2), la watch lit ce que Jonathan a lu à la main le 11/11 : ce que faisait la
  plateforme au moment du signal, ce que l'hôte a vu du même chiffre, si le dépassement revient, qui
  s'est connecté, et ce qu'ont donné les propres gestes de Glorfindel. Chaque fait dit sa source, son
  auteur (la plateforme, l'invité, Glorfindel), la requête qui l'a lu et son état : **lu**, **vide**,
  **illisible** ou **en attente**. Une lecture qui échoue est dite illisible, jamais vide. Le dossier
  ne conclut pas « faux positif ». L'humain juge.
- **Il vient après l'action, jamais avant.** La contention ne l'attend pas. Il se compose en trois
  temps (§4.5) : ce que le cycle sait déjà, écrit à la fin du cycle, sans aucun appel ; les lectures
  d'Azure, dans un fil à part, comme la porte de LEV2 ; l'après-coup (la coupure, la vérification,
  les cartes), complété jusqu'à ce qu'il soit réglé.
- **Il n'atteint jamais le modèle.** Le dossier vit à côté du signal, dans un fichier de la watch, comme
  les faits de la porte (`glorfindel/door_facts.py`). Ni `_build_user_message()`, ni
  `few_shot_examples.yaml`, ni `_SYSTEM_PROMPT` ne changent : un test fige le message. Jamais en v1
  (Q3, 12/11) : la question se rejuge quand le dossier aura montré au banc ce qu'il apporte, par un
  lot à part, avec son run de bout en bout, par Jonathan.
- **Il ne demande aucun droit nouveau.** Le journal d'activité de la VM, les jobs du coffre, la vue
  d'instance, l'état de santé de la ressource et les métriques se lisent sous le `Reader`
  qu'Imladris (anciennement H0) tient sur le groupe du banc ; `Perf`, `Syslog` et `Heartbeat`, sous son `Log Analytics Reader`. Deux
  de ces lectures n'ont encore jamais été faites par Glorfindel : les métriques de l'hôte et l'état de
  santé de la ressource. Leur droit est tenu sur le papier, et à mesurer (DH4, DH7). Les événements
  `ServiceHealth`, qui vivent au niveau de l'abonnement, demanderaient un `Reader` sur l'abonnement :
  ils restent **sans objet** sous les droits actuels (§3.2).
- **Pas de garde en v1 (Q1, 12/11).** Rien ne retient sur le dossier : il sert au jugement seul. La
  mesure du même jour le confirme (§9.2) : à grandeur égale, la moyenne de la minute, l'hôte et
  l'invité concordent à environ 15 % près, l'hôte décalé d'une minute. Le pic de bree du 10/11 n'a
  duré que 10 à 20 s : c'est un faux positif par sa **durée**, que l'hôte ne contredit pas. Le
  11/11, une écriture réelle et soutenue, l'hôte la confirme. Une garde de corroboration par l'hôte
  (B, l'hôte face à l'invité) n'aurait arrêté aucun des deux cas. Sa latence se serait payée sur la
  contention d'une technique grave.
- **Sur Discord, un message dans le fil de la VM à chaque étape** (Q5, 12/11), jamais un champ de la
  carte ; un rappel ciblé dans le même fil quand la VM reste isolée sans réponse (Q4). Les lectures
  d'Azure du dossier puisent dans leur propre budget, celui d'ARM ; la détection a le sien, celui de
  Log Analytics (décisions du 24/11, qui remplacent le plafond de 6 dossiers par heure de Q9, §7). Les
  requêtes KQL du dossier (DOS5) ont un budget de Log Analytics à elles, compté à part de celui de la
  détection (décision du 29/11, « un budget à lui ») : aucun des deux n'attend l'autre.
- **Sept lots de code** (§11), DOS2 à DOS8 ; DOS8, la mesure, est fait en partie (le 12/11). Les deux
  lots conditionnels, DOS9 (la garde) et DOS10 (le modèle ; le lot du 12/11, écarté — un autre lot,
  le jeton de Glorfindel, #1601, a repris le nom le 04/12), ne partent pas en v1 (Q1, Q3).

---

## 1. Le cas qui fonde le lot : bree, la nuit du 10/11

### 1.1 Ce qui s'est passé

| Heure (UTC, 10/11) | Fait | Source |
|---|---|---|
| 02:33:19 | la sauvegarde nocturne de bree démarre | le job du coffre |
| ~02:33:50 et ~02:34:00 | deux échantillons de 10 s de `Disk Write Bytes/sec` sur `/`, 30,4 puis 65,9 Mo/s, le premier daté 31 s après le départ de la sauvegarde (un échantillon daté couvre les 10 s qui précèdent sa date). Le pic n'en compte que ces deux : 10 à 20 s, et une moyenne de la minute à 11,1 Mo/s (mesuré le 12/11, §9.2) | `Perf` (l'agent de l'invité) |
| autour du pic | la métrique de l'hôte, `OS Disk Write Bytes/sec`, moyenne de la minute (`PT1M`) : 9,4 Mo/s à 02:35. L'invité, sur sa minute 02:34, en moyenne 11,1 Mo/s. Les deux disent la même grandeur, l'hôte une minute plus tard (mesuré le 12/11, DOS8, §9.2) | Azure Monitor (l'hôte) |
| 02:35:56 | `ransomware-disk-write` (T1486) correspond | le RulePoller |
| juste après | `decide` : `isolate_vm`, confiance 0,80 ; bree en `non_disruptive` ; les 3 tirages de D-1 sont unanimes ; l'isolation part seule | `*_debug.jsonl` |
| 02:36:22 → 02:43:36 | la coupure des sessions (Run Command) dure 7 min 14 s, pendant que l'extension de sauvegarde tourne. Qu'elle **attende derrière** l'extension est l'hypothèse du relevé, pas une mesure (DH11) | le journal d'activité |
| ensuite | la v0.5.8 n'a pas DRN1 : la vérification échoue (d'après le code de la v0.5.8 : la coupure était attendue 300 s, puis lue comme une sortie illisible, `docs/glorfindel.md`, « La coupure suivie sur Azure ») | la carte `verification_failed` |
| ensuite | une carte critique T1651 naît de cette seule coupure (la règle de SID1, `run-command-by-glorfindel-outside-isolation`, `detection_rules.yaml:708`) | la carte |
| pendant 35 h | personne n'acquitte les trois cartes | `escalations.jsonl` |
| sur 10 jours | aucun autre dépassement ; aucune connexion SSH acceptée ; 298 échecs depuis 41 sources | `Perf`, `Syslog` |

**Le seuil, lu dans la règle.** La fiche dit « 50 Mo/s ». La règle livrée est plus fine
(`glorfindel/rules/azure/detection_rules.yaml:29-80`). Le banc échantillonne toutes les 10 s
(`infra/terraform/config.yaml:115`, `perf_sampling_frequency: 10`) : la règle est alors en pas fin, et
elle compare la **moyenne de deux échantillons consécutifs** à 45 000 000 octets/s. Sur les chiffres
relevés, (30,4 + 65,9) / 2 = 48,2 Mo/s, soit 7 % au-dessus du seuil ; `MaxWrite` porte le pic, 65,9.
Ce calcul est fait ici, sur le relevé. Il reste à confirmer sur la ligne `detected_data` du cycle, et
selon l'unité du relevé (Mo de 10⁶ octets, ou Mio).

### 1.2 Ce que les principales gardes ont fait, lu dans le code

| Garde | Ce qu'elle a fait ce soir-là | Pourquoi |
|---|---|---|
| le garde-fou du signal (`_apply_signal_guardrail`, `glorfindel/agent.py`) | rien | `MaxWrite` est un indicateur curé : le signal est caractérisé |
| la porte de confiance (`_apply_confidence_gate`, `agent.py`) | rien | 0,80, au-dessus du seuil par défaut de 0,7 (`glorfindel/config.py`, `confidence_threshold`) |
| la garde de télémétrie (`_apply_telemetry_guard`, `agent.py`) | rien | aucune requête d'enquête **en échec**. Mais une requête qui ne peut rien dire n'est pas un échec (§1.3) |
| le mode (`_apply_autonomy_mode`, `agent.py`) | laisse partir | bree en `non_disruptive` depuis le 01/11 ([`bl1-technique-grave.md`](bl1-technique-grave.md)) |
| l'accord des tirages (D-1, `_apply_agreement_guard`, `agent.py`) | laisse partir | 3 tirages sur 3. Les tirages sondent la variance du modèle sur **la même entrée**, pas la vérité de l'entrée : un modèle constant dans l'erreur passe |
| `GRAVE_TTPS` (`glorfindel/decision_queue.py:95`) | fait passer la détection en tête de file | ce n'est pas une garde : il ordonne la file de décision (SEC-A2), il ne retient rien |

Les autres gardes de `decide` ne visent pas ce cas, d'après leur docstring : la garde exécutable
(`_apply_executable_guard`, `agent.py` : `isolate_vm` est implémentée), l'attribution
(`_apply_attribution_guard`, `agent.py` : la ligne nomme sa VM), la précondition de levée
(`_apply_release_precondition` : une levée seulement), `never_block` (`_apply_never_block_guard` : un blocage seulement), le
plancher d'un compromis confirmé (B3a, `_root_compromise_floor` : ni brute force réussi ni sudo vers root) et
celui d'une détection non contenue (`_uncontained_floor` : un instantané seul).

Toutes les gardes déterministes ont vu juste sur ce qu'elles regardent. Aucune ne regarde la
plateforme. La seule lecture qui aurait pu changer l'issue est une lecture que personne ne faisait.

### 1.3 Ce que le modèle ne pouvait pas voir

`investigate` (`glorfindel/agent.py`) lance, sur un dépassement d'écriture, trois requêtes
(`glorfindel/enquiry/fixed.py:40-45`) :
- `top_write_processes` et `backup_agent_check` lisent le compteur `Process` `IO Write Bytes/sec`.
  Le code le dit lui-même (`glorfindel/enquiry/catalog.py:227-232`) : ce compteur n'existe que sous Windows, et **ces deux
  requêtes rendent toujours `[]` sur une VM Linux**. Ce que le modèle a reçu sur bree, c'est le texte
  que `_build_user_message()` rend pour une liste vide (`_build_user_message`, le contexte d'enquête) :
  `**backup agent check** : aucun résultat (requête vide ou données absentes)`, là où la télémétrie ne
  pouvait rien en dire. Comment le modèle l'a lu (une absence de sauvegarde, ou une donnée manquante)
  reste à vérifier dans le `reasoning` du cycle, que ce document n'a pas relu. Ce n'est pas un échec de
  requête : la garde de télémétrie ne le compte pas ;
- `heartbeat_gap` cherche un redémarrage récent, sur deux heures.

`successful_auth_from_ip` (`glorfindel/enquiry/catalog.py:189-199`, `fixed.py:47-48`) ne tourne que sur un brute force, pour
l'adresse de la ligne. Sur le signal de bree, personne ne l'a lancée. Rien, dans le cycle, ne lit le
coffre, le journal d'activité ni la métrique de l'hôte.

### 1.4 Ce que l'humain a dû lire à la main

Jonathan a ouvert le coffre (le job de 02:33:19), la métrique de l'hôte (9,4 Mo/s, une moyenne de
minute : §9.2), `Perf` sur dix
jours (aucun autre dépassement), `Syslog` (aucune connexion acceptée), le journal d'activité (la
coupure de 7 min 14 s), et le fichier de debug sur Imladris. Ce dernier ne disait pas le modèle de la
décision (§3.7). Ce sont ces lectures que le dossier fait à sa place.

---

## 2. Les principes

1. **Des faits, jamais un verdict.** Le dossier ne dit ni « bénin » ni « attaque ». Il peut aligner des
   faits qui se répondent (« la sauvegarde a démarré 31 s avant la date du premier échantillon ») ; il ne les
   pèse pas. LEV2 a posé la même règle pour la porte (`glorfindel/door_facts.py`, en-tête).
2. **Illisible n'est jamais vide.** Une lecture coupée, refusée, en échec, ou d'une forme inattendue
   rend le fait **illisible**, avec sa raison. « Aucun job de sauvegarde » ne s'écrit que si le coffre a
   répondu en entier (la propriété de LEV2, `tests/unit/test_door_facts.py`). Une source qui ne peut
   rien dire sur cette VM (le compteur `Process` sous Linux) le dit : **sans objet**, jamais vide.
3. **Chaque fait dit son auteur.** La plateforme (le coffre, ARM, l'hôte) : un utilisateur local ne
   l'écrit pas. L'invité (`Perf`, `Syslog`) : `Syslog` est forgeable par tout utilisateur local
   ([`corroboration.md`](corroboration.md), §1.1). `Perf` ne l'est pas, mais un utilisateur local peut
   provoquer une vraie écriture (§2.2 du même document) : il est **provocable**. Un trou de `Heartbeat`
   (un root local arrête l'agent) et l'état d'une extension dans la vue d'instance (écrit par l'agent
   de la VM) le sont aussi : ce sont des faits de l'invité, et la carte les dit « dit par l'invité ».
   Glorfindel (son état, ses cartes, sa ligne de debug).
4. **Après l'action, ou à côté.** Aucune lecture du dossier ne se fait dans le fil de la VM avant
   l'action, ni sous son verrou. L'étape 0 (§4.5) se fait dans le fil de la VM, mais après l'action et
   sa vérification ; elle ne lit que des fichiers locaux (`escalations.jsonl`, l'état d'isolement, le
   registre des assets) et l'état du cycle, sans aucun appel. Les lectures d'Azure se font dans un
   autre fil. La contention ne paie rien (§7).
5. **Jamais au modèle sans le dire.** Le dossier ne va ni dans le signal, ni dans la mémoire
   (ChromaDB : `past_cycles` est l'entrée du modèle), ni dans le message (§4.4).
6. **Aucune identité, aucun droit nouveau** (§6).
7. **Borné.** Chaque lecture a sa fenêtre, ses pages, son délai. Un budget par service, et aucun ne prend
   sur un autre : les lectures d'ARM du dossier puisent dans un budget d'ARM qui n'est qu'à elles (§7,
   décisions du 24/11) ; ses requêtes KQL (DOS5), dans un budget de Log Analytics qui n'est qu'à elles,
   jamais dans celui de la détection (décision du 29/11).

---

## 3. Les faits du dossier

### 3.1 La forme d'un fait

Chaque fait est une entrée du fichier du dossier :

| Champ | Ce qu'il dit |
|---|---|
| `id` | le nom du fait (`backup_job`, `host_metric`…) |
| `dit` | la phrase de la carte, composée par le code à partir des valeurs lues |
| `valeurs` | ce qui a été lu, brut et borné (heures, octets, nombres) |
| `source` | la table, l'API ou le fichier |
| `lecture` | la requête KQL, ou l'appel REST, tels qu'envoyés (sans jeton) |
| `auteur` | `plateforme`, `invité` ou `glorfindel` ; un fait de l'invité porte `forgeable: true` (une ligne de `Syslog`, qu'un utilisateur local écrit) ou `provocable: true` (un fait vrai qu'il peut faire naître : une écriture dans `Perf`, un trou de `Heartbeat`, l'état d'une extension écrit par l'agent) |
| `etat` | `lu`, `vide`, `sans_objet`, `illisible` (avec `pourquoi`), `en_attente` (la latence de la source n'est pas encore passée) |
| `etat_lecture` | (DOS4) l'état de la lecture dont le fait est tiré, l'un des sept du catalogue de l'enquête (`lignes`, `vide`, `sans_objet`, `en_attente`, `echec`, `refusee`, `non_permise`) ; `etat` en est le mot (`catalog.CARD_STATE` : `lignes` se dit `lu`, `echec`, `refusee` et `non_permise` se disent `illisible`, avec leur raison). Un seul vocabulaire, pour l'enquête et le dossier |
| `lu_a` | l'heure de la lecture ; un fait relu garde la dernière |
| `mesure` | `mesuré` (et où) ou `à mesurer` (le numéro DH) : ce qui n'est pas mesuré le dit sur la carte |

Toutes les fenêtres sont **ancrées sur l'heure du signal** (`T`, l'heure de la ligne qui a déclenché la
règle), jamais sur l'heure de la lecture. Les requêtes d'`investigate` utilisent `ago(5m)` à
`ago(10m)` (`glorfindel/enquiry/catalog.py:164-225`), et `ago(2h)` pour `heartbeat_gap` (`catalog.py:151-162`) : lues dix
minutes plus tard, elles ne verraient plus la même chose.
Le dossier passe au contraire une fenêtre absolue (`run_query(…, timespan=(début, fin))`,
`glorfindel/providers/azure/monitor.py:93`), et chaque valeur tirée d'une ligne entre dans sa requête
comme littéral vérifié (`glorfindel/kql.py`, SEC4c).

### 3.2 F1 — Le contexte de la plateforme

Ce que faisait Azure sur la VM, de `T − 30 min` à `T + 10 min`.

| Fait | Ce qu'il dit | Source, lecture | Auteur | Illisible quand | État |
|---|---|---|---|---|---|
| **F1a** `backup_job` | un job du coffre sur cette VM dans la fenêtre : son type (`Backup`, `Restore`…), son heure de départ, son état, sa durée ; l'écart entre son départ et `T` | les jobs du coffre : `backup_jobs.list(vault, vault_rg)`. Deux lecteurs existent déjà : celui des jobs `Backup` de l'action `snapshot` (`glorfindel/providers/azure/backup.py:160-187` : `operation == "Backup"`, `entity_friendly_name`, `start_time`), et celui de REC1 pour un restore (`recovery.py:250`), filtré par la VM et son conteneur | plateforme | le coffre ne répond pas, la liste est coupée, la VM n'a pas de coffre connu (`action_backends`) | les jobs `Backup` d'un instantané à la demande sont lus en service ; **la forme d'un job planifié et son filtrage sur N jours, à mesurer** (DH2) |
| **F1b** `extensions` | les extensions de la VM en cours ou finies dans la fenêtre (la sauvegarde : `VMSnapshotLinux` ; l'agent ; une extension d'un tiers), leur état et l'heure de cet état | la vue d'instance (`virtualMachines/instanceView`), et les écritures d'extension du journal d'activité (la lecture du groupe de LEV2, `door.py`, filtrée sur les enfants de la VM) | l'écriture d'une extension au journal : plateforme. **Son état dans la vue d'instance : invité, `provocable`** (l'agent de la VM l'écrit ; la carte dit « dit par l'invité ») | la vue d'instance ne se lit pas | **à mesurer** (DH3) : la vue d'instance ne porte jamais Run Command v1 (mesuré, REC1b), on ignore ce qu'elle porte d'une sauvegarde en cours |
| **F1c** `reboot` | un démarrage, un redémarrage, un redéploiement dans la fenêtre ; un trou de `Heartbeat` | le journal d'activité (`restart/action`, `start/action`, `redeploy/action`, `deallocate/action`) ; `Heartbeat` (la requête `heartbeat_gap` d'`investigate`, déjà lancée sur ce signal : son résultat est repris, sans relecture) | le journal : plateforme. **Le trou de `Heartbeat` : invité, `provocable`** (un root local arrête l'agent, et le code lit ce trou comme un redémarrage, une explication bénigne de l'écriture : `glorfindel/enquiry/fixed.py:41-43`) ; la carte dit « dit par l'invité » | le journal ne se lit pas | `Heartbeat` lu par `investigate` ; le journal **à mesurer** (DH1) |
| **F1d** `platform_health` | un événement de santé de la VM dans la fenêtre (une dégradation de l'hôte, une migration à chaud), et une maintenance planifiée en attente | le journal d'activité, catégorie `ResourceHealth`, dans la même lecture que F1c ; l'état de disponibilité de la ressource (`Microsoft.ResourceHealth/availabilityStatuses`) ; `instanceView.maintenanceRedeployStatus` (la maintenance planifiée), dans la lecture de la vue d'instance de F1b. **`ServiceHealth` : sans objet sous les droits actuels.** D'après la documentation d'Azure (pas une mesure), un événement `ServiceHealth` vit au niveau de l'abonnement, sans le `resourceUri` de la VM : la lecture exacte de la VM ne le rend jamais, et le lire au niveau de l'abonnement demanderait `Microsoft.Insights/eventtypes/values/read` sur l'abonnement (un `Reader` d'abonnement), qu'Imladris n'a pas | plateforme | la lecture échoue | **à mesurer** (DH7) : la portée et le délai de ces événements viennent de la documentation d'Azure ; on ne sait pas s'ils arrivent pour une VM du banc |
| **F1e** `guest_context` | ce que l'invité dit faire dans la fenêtre : les lignes de `waagent`, d'`apt`/`unattended-upgrades`, de `cron` | `Syslog`, sur la VM, dans la fenêtre | **invité, forgeable** | la requête échoue | la carte le marque « dit par l'invité » |

**Pourquoi F1e.** La règle a déjà tiré, au matin du 05/10, sur le rattrapage d'`apt`/`snap` d'Ubuntu
(commentaire de la règle, `detection_rules.yaml:37-38`). Ce contexte aide l'humain. Mais un attaquant
local écrit dans `Syslog` sous l'étiquette qu'il veut : F1e ne pèse jamais seul, et la carte le dit.

**Un angle mort de F1e au banc** (relevé le 12/11). La collecte `Syslog` du banc ne prend que `auth`,
`authpriv`, `syslog` et `daemon`, plus `cron` et la facilité d'auditd quand on les active
(`infra/terraform/monitoring.tf:56`). Les lignes d'`apt` et d'`unattended-upgrades` n'y arrivent
donc pas. Sur le banc, F1e ne peut pas dire une mise à jour en cours. Il dit alors « non collecté »
et nomme les facilités lues, jamais « aucune mise à jour ».

**Une seule lecture du journal pour F1b, F1c et F1d.** Une lecture exacte de la VM
(`resourceUri eq '<vm>'`) sur la fenêtre, toutes catégories, bornée à `ACTIVITY_PAGES` pages comme
REC1b et LEV2 (`glorfindel/providers/azure/recovery.py`, `door.py`) ; plus la lecture du groupe
filtrée sur les enfants de la VM, que LEV2 fait déjà pour la porte (H9 de LEV2 : le filtre exact ne
rend pas les enfants).

### 3.3 F2 — Un second avis sur le chiffre

**Ce qu'il dit.** Pour une règle qui lit un compteur de l'invité, la métrique de l'hôte qui mesure la
même grandeur, **sur les mêmes minutes**. Aujourd'hui, une seule règle livrée lit `Perf` :
`ransomware-disk-write`. Les autres lisent `Syslog`, `StorageBlobLogs`, `AzureActivity` ou les journaux
d'Entra ID (`detection_rules.yaml`).

| Règle (compteur de l'invité) | Métrique de l'hôte (Azure Monitor, `Microsoft.Compute/virtualMachines`) | Correspondance |
|---|---|---|
| `ransomware-disk-write` (`Logical Disk` / `Disk Write Bytes/sec`, par point de montage) | `OS Disk Write Bytes/sec` pour `/` ; `Data Disk Write Bytes/sec` par LUN pour un disque de données ; `Disk Write Bytes` (tous disques) en total | une table fermée, dans le code : un point de montage ne se relie pas seul à un LUN (DH5). Faute de lien sûr, le dossier compare le total de l'invité (`_Total`) au total de l'hôte, et le dit. Au banc, le 12/11, `/` s'est lu face au disque OS, et `/mnt/testdata` de gondolin face à son disque de données (§9.2) |
| une règle d'un client sur `Network Interface` / `Bytes Sent/sec` | `Network Out Total` | la même table, une ligne de plus le jour où une règle l'exige |

**La fenêtre et le rapport.** C'est le cœur du fait, et ce que le cas de bree apprend :
- La métrique de la plateforme a une granularité d'**une minute** au plus fin (la documentation
  d'Azure Monitor ; DH4). Le compteur de l'invité, au banc, en a une de **10 s**. Comparer un
  échantillon de 10 s de l'invité à une moyenne d'une minute de l'hôte, ce n'est pas comparer la même
  grandeur : l'écart ne dit alors que la **durée** du pic.
- Le dossier compare donc **la même chose** : pour chaque minute de `T − 5 min` à `T + 2 min`, la
  moyenne des échantillons de l'invité dans cette minute (reconstruite par une requête `Perf`, `bin(1m)`
  sur l'heure de l'échantillon) face à la moyenne de l'hôte (agrégation `Average`, et `Maximum` si
  Azure la fournit pour cette métrique, DH4). Il écrit les deux séries et leur rapport, minute par
  minute.
- **Mesuré le 12/11 (DOS8, §9.2)** : à grandeur égale, les deux séries concordent à environ 15 %
  près, et **l'hôte est décalé d'une minute** : sa minute `m` vaut celle de l'invité à `m − 1`. Sur
  bree, la minute 02:34 de l'invité vaut 11,1 Mo/s en moyenne, la minute 02:35 de l'hôte 9,4. Le
  dossier aligne donc la minute `m` de l'invité sur la minute `m + 1` de l'hôte (la fenêtre de l'hôte
  va alors jusqu'à `T + 3 min`), et dit ce décalage sur la carte. Il garde aussi les deux séries
  brutes, pour qu'on voie le décalage s'il change. Cet alignement est une proposition de DOS1b. Le
  décalage ne repose que sur trois points, sur deux VM, et il peut venir de la convention
  d'horodatage (une minute de l'hôte datée par son début ou par sa fin). DOS5 le relit face à la
  mesure avant de le coder (DH13).
- **Ce que F2 dit, alors.** Il ne départage pas un bénin d'une attaque. Il dit la durée d'un pic
  (un pic court disparaît dans la moyenne de la minute) et il confirme, par une source que
  l'invité n'écrit pas, qu'une écriture soutenue a bien eu lieu. Le 11/11 sur bree comme le T1486 du
  09/11, l'hôte a vu l'écriture que l'invité voyait (§9.2).

**Le lien avec la corroboration (SEC-A3, CR15).** Ce n'est **pas** le même mécanisme, et ce n'est
pas la même question.
- La corroboration demande : **la ligne a-t-elle pu être écrite par un utilisateur local ?** Elle exige
  une source qu'il ne peut pas écrire (le journal d'audit du noyau, un flux réseau par 5-tuple). Pour
  `Perf`, la réponse est déjà non : l'agent lit le noyau, et aucune preuve n'est requise
  ([`corroboration.md`](corroboration.md), §2.1 et §2.2). CR15 est une propriété du compte des flux
  (aucune identité joignable depuis une VM n'y écrit), sans rapport avec les disques.
- Le second avis demande : **le chiffre, vrai, mesure-t-il ce que la règle croit ?** Un pic réel, court,
  que la plateforme a provoqué (un gel du système de fichiers pour l'instantané, une écriture de
  l'extension) est un fait vrai que la règle lit comme un chiffrement.
- Ce qu'ils partagent : **l'architecture**. Q1 a écarté la garde en v1 (12/11), et la mesure ne lui
  donne pas d'objet (§5.4). Si F2 devenait un jour une garde, elle prendrait la forme que SEC-A3 a
  décidée. Un verdict qui voyage à côté du signal, dans
  `GlorfindelState`, jamais dans le message. Une garde de `decide` qui retient l'action disruptive
  quand le verdict n'est pas « corroboré ». Une source en retard, en panne ou muette : une carte
  (`corroboration.md`, §3.2 à §3.5). Le dossier, lui, n'a besoin de rien de cela : il est lu après.

### 3.4 F3 — La récurrence

| Fait | Ce qu'il dit | Source, lecture | Auteur | État |
|---|---|---|---|---|
| **F3a** `recurrence` | sur les `N` derniers jours (Q6, 12/11 : 10 jours), le nombre de fenêtres où la règle aurait tiré sur cette VM, avec le même calcul (pas fin ou grossier, moyenne de deux échantillons ou échantillon seul), par heure du jour et par point de montage ; le maximum de la même heure, nuit après nuit | `Perf`, la requête de la règle rejouée sur `[T − N jours, T]` pour cette seule VM, résumée par `bin(1h)` et par `InstanceName` | invité (non forgeable, provocable) | une première lecture le 12/11, sur 10 jours : les échantillons au-dessus de 50 Mo/s, par heure et par point de montage, pas encore le calcul de la règle (§9.2) ; **son coût à mesurer** (DH9 : dix jours d'échantillons à 10 s) |
| **F3b** `recurrence_vs_backup` | les mêmes nuits, l'écriture maximale de l'invité dans les 5 minutes qui suivent le départ de chaque job de sauvegarde de la VM | F3a croisé avec la liste des jobs `Backup` de F1a sur `N` jours (la même lecture du coffre, la fenêtre élargie) | les jobs : plateforme ; l'écriture : invité, `provocable` (un attaquant peut écrire chaque nuit à la même heure, pour conditionner la série) | **à mesurer** (DH2, DH9) |
| **F3c** `past_cards` | les cartes de cette VM et de cette règle sur `N` jours, et leur verdict quand un humain en a donné un (`escalations.verdict` : jugée bénigne, malveillante…) | `~/.glorfindel/escalations.jsonl`, `escalations.recurrence` (`glorfindel/escalations.py:767`) étendu à la règle | glorfindel | lu (local) |

**Pourquoi F3b.** C'est le fait qui aurait suffi à Jonathan : chaque nuit, à la même minute, une
écriture qui suit la sauvegarde. Ou au contraire aucune les neuf autres nuits, ce qui ferait du 10/11
une nuit à part. Le dossier aligne les deux séries ; il ne dit pas laquelle des deux lectures est la
bonne.

**La rétention.** `Perf` est gardé 30 jours au banc (`infra/terraform/config.yaml:114`,
`log_retention_days: 30`). `N` ne peut pas dépasser la rétention du workspace : le dossier lit ce qui
reste, et dit la fenêtre réellement couverte.

### 3.5 F4 — Les connexions acceptées, et les portes du plan de contrôle

| Fait | Ce qu'il dit | Source, lecture | Auteur | État |
|---|---|---|---|---|
| **F4a** `ssh_accepted` | les lignes `Accepted …` de sshd sur la VM de `T − 24 h` à `T`, quelle que soit l'adresse : leur nombre, les comptes, les adresses (au plus 10, le reste compté) | `Syslog` : les filtres de `SUCCESS_AUTH` (`glorfindel/enquiry/catalog.py:189-199` : `Facility == "auth"`, `ProcessName in ("sshd", "sshd-session")`, `SyslogMessage startswith "Accepted "`), sans le filtre d'adresse, sur une fenêtre absolue | **invité, forgeable** | le filtre est celui d'`investigate`, déjà en service ; la fenêtre de 24 h **à mesurer** (DH8) |
| **F4b** `ssh_failed` | les échecs de connexion de la même fenêtre, et sur `N` jours : leur nombre, le nombre de sources | `Syslog`, les filtres de la règle `ssh-brute-force` (`detection_rules.yaml:104`) | invité, forgeable | lu par la règle |
| **F4c** `model_saw_auth` | quand `investigate` a lancé `successful_auth_from_ip` (un brute force), les lignes que le modèle a vues | `raw_signal.investigative_context` du cycle : repris, sans relecture | glorfindel | lu (local) |
| **F4d** `control_plane_doors` | qui a agi sur la VM par le plan de contrôle (une Run Command, une extension, VMAccess, la console série…) et s'il garde ses droits | **les faits de la porte de LEV2** (`~/.glorfindel/door/<vm>-<h8>.json`, `glorfindel/door_facts.py`), repris tels quels, avec leur heure de lecture | plateforme | lu par LEV2 ; ses hypothèses (H1, H2, H7, H9, H12 de LEV2) restent ouvertes |

**« Réutilise-le pour la carte »** (la fiche). Le dossier réutilise ce qu'`investigate` a lu (F4c) et
les filtres de sa requête (F4a). Il ne réutilise pas l'appel lui-même : sur le signal de bree, il n'a
pas eu lieu (§1.3). Sa fenêtre (`ago(5m)`) est aussi trop courte pour la question de l'humain : « quelqu'un
est-il entré avant ? ».

**Ce que F4 ne prouve pas.** « Aucune connexion acceptée dans le journal de l'invité » ne veut pas dire
« personne n'est entré ». Un root local efface ou n'écrit pas ses lignes ; une coquille inverse
n'en écrit aucune ; Run Command et la console série passent par le plan de contrôle (F4d). La carte dit
« aucune ligne `Accepted` dans `Syslog` », jamais « aucune connexion ». Quand la preuve par les flux
réseau existera (SEC-A3f), F4 la reprendra : une connexion établie vers le port 22 dans la fenêtre,
écrite par la plateforme.

### 3.6 F5 — L'après-coup

| Fait | Ce qu'il dit | Source | Auteur | État |
|---|---|---|---|---|
| **F5a** `own_operations` | les gestes de Glorfindel sur la VM depuis `T` : chaque écriture de règle de NSG, chaque Run Command (la coupure), leur heure de départ et de fin, leur durée, leur statut | les gestes de rôle `glorfindel` des faits de la porte (`door.py:246`, `observed_actors` : `gestures` porte `at`, `operation`, `status`) ; la durée se calcule par `operationId`, du premier `Started` au dernier état, ce que `observed_actors` ne regroupe pas encore (DOS4) | plateforme | **à mesurer** : la latence du journal (H12 de LEV2, DH1) |
| **F5b** `drain` | la coupure : demandée à quelle heure, aboutie ou non, en combien de temps ; `pending` suivie par DRN1 | l'état d'isolement (`drains_at`, écrit par `glorfindel/providers/azure/isolation.py` juste avant la Run Command de la coupure ; `drain` et `drain_ended_at`, écrits par `glorfindel/drain_watch.py`) | glorfindel | lu (local) |
| **F5c** `verification` | le verdict de `verify_action` (`glorfindel/agent.py`), sa raison, `verified_at` | l'`outcome` du cycle | glorfindel | lu (local) |
| **F5d** `cards` | les cartes de la VM nées depuis `T` (la vérification, la coupure, une carte de SID1), leur type, leur état (acquittée ou non), leur âge | `escalations.jsonl` | glorfindel | lu (local) |

**Pourquoi F5d.** Sur bree, une carte T1651 critique est née de la seule coupure de Glorfindel. Le
dossier la range sous l'isolation qui l'a causée, avec l'heure de la coupure (F5b). Il ne la ferme pas :
le rapprochement d'une coupure lente par SID1 est un lot à part (§10). Les 35 h sans acquittement se
lisent aussi ici : l'âge de chaque carte en attente.

### 3.7 F6 — La décision telle qu'elle a été prise

Ce que le cycle sait déjà, écrit sans aucun appel, à la fin du cycle.

| Fait | Ce qu'il dit | Source | Écrit aujourd'hui ? |
|---|---|---|---|
| **F6a** `rule_margin` | la règle, son calcul (pas fin ou grossier, moyenne de deux échantillons ou échantillon seul), la valeur, le seuil dans l'unité de la règle (45 000 000 octets/s), l'écart en pourcentage | `detected_data` du signal ; la règle (`detection_rules.yaml`), son nom et l'empreinte de sa requête | la valeur oui (le signal) ; le seuil et le pas, non |
| **F6b** `gates` | le mode résolu, le seuil de confiance en vigueur, les gardes traversées, celle qui a retenu (`held_by`) | l'état du cycle | `resolved_autonomy_mode` oui ; le seuil, non |
| **F6c** `draws` | les tirages de D-1 : leur nombre requis, chacun avec son action, sa confiance, son escalade | `decision_draws` | **oui** (`decide`, puis `glorfindel/cycle_line.py`) |
| **F6d** `model` | le modèle de la décision (`glorfindel_model()`, `eregion_core/models.py:30`, ou `GLORFINDEL_LLM_MODEL`) | l'appel de `decide` | **non** |
| **F6e** `temperature` | la température du premier tirage : `0.0`, ou `null` quand le modèle refuse une température fixée (le cas du modèle par défaut, `claude-sonnet-5-5`, mesuré le 26/10 : `decide`, `temperature_refused`, `eregion_core/llm_call.py`) ; les tirages de confirmation, toujours à l'échantillonnage par défaut du fournisseur (`_confirming_draws`) | `decision_temperature` | **oui** (`decide`), mais `null` se lit mal : « défaut du fournisseur » doit être dit en clair, et rien ne dit la température des tirages de confirmation |
| **F6f** `version` | la version de Glorfindel en service : la référence déployée (`EREGION_REF`, `EREGION_REVISION`), sinon le commit et la version du paquet | `eregion_console/sections.py:80`, `version()`, déplacé dans un module neutre (`eregion_core/`) pour que la watch le lise sans importer la console (D1) | **non** |
| **F6g** `model_inputs` | ce que le modèle a vu de l'enquête : chaque requête d'`investigate`, son nombre de lignes, et **ce qu'elle ne pouvait pas dire** (`top_write_processes` et `backup_agent_check` sans objet sous Linux, §1.3) ; les requêtes en échec (`telemetry_gaps`) | `investigative_context`, `telemetry_gaps`, le système d'exploitation de la VM (le registre des assets) | les résultats oui ; « sans objet », non |
| **F6h** `source` | exercice ou réel (B2, `_cycle_source`, `glorfindel/agent.py`) | le cycle | **oui** |

**La fiche dit que le cycle « ne note ni le modèle ni la température ».** Lu dans le code, c'est vrai
pour le modèle et à moitié pour la température. `decision_temperature` est écrit dès qu'une décision du
modèle a eu lieu, mais vaut `null` avec le modèle par défaut, qui refuse une température fixée : la
ligne de bree portait sans doute `null`, qui se lit comme « non noté ». DOS2 (§11) écrit, **dans la
seule ligne de debug** :
- `decision_model` : la chaîne du modèle appelé ;
- `decision_temperature` : gardé tel quel (les lecteurs existants, `scripts/llm_smoke.py:400`, le
  lisent), plus `decision_sampling` : `fixed` ou `provider_default`, et `confirming_sampling:
  provider_default` ;
- `confidence_threshold` et `decision_draws_required` : les réglages en vigueur au moment du cycle ;
- `glorfindel_version` : `{ref, revision, package}` ;
- `rule_fingerprint` : le nom de la règle et les huit premiers caractères du sha256 de sa requête.
  Une règle change d'une version à l'autre, et l'humain doit savoir laquelle a tiré.

**Jamais dans la mémoire.** Le `cycle` que `store_cycle` écrit dans ChromaDB (le dict `cycle` de `store_cycle`) ne
change pas : la mémoire nourrit `past_cycles`, donc le message au modèle. Un test fige les clés de ce
dict.

**Écrit par DOS2 (#1042, 22/11)** : `glorfindel/cycle_line.py`, que `store_cycle` appelle ; les champs et
leurs sources sont dans [`docs/glorfindel.md`](../glorfindel.md) (« La décision notée »). Deux précisions
sur la forme ci-dessus : `decision_sampling` et `confirming_sampling` sont des objets
`{requested_temperature, refused, sampling}` (`sampling` vaut `fixed` ou `provider_default`), pour dire
la température demandée et le refus du modèle, pas seulement le mot ; `rule_fingerprint` est
`{name, query_sha256, read}`, sur une détection seulement. La requête hachée est celle qui a tiré :
celle que le RulePoller de la watch a chargée à son démarrage (la watch ne recharge pas ses règles :
après un `approve` ou une couche du client éditée, le disque ne dit plus ce qui tourne), tenue dans un
registre du processus et jamais dans le signal ; sinon la `detection_query` d'un `attack_started` ou
d'un `respond` ; sinon les règles du disque (celles que lit le plafond de RDW1). Le `cycle` de la
mémoire et le message au modèle sont figés à l'octet (`tests/unit/test_cycle_line.py`).

### 3.8 Les faits écartés, et pourquoi

- **Les processus qui écrivent, sous Linux.** Ce compteur n'existe pas sous Linux (§1.3). Le lire
  autrement (auditd, `/proc` par Run Command) demanderait une collecte nouvelle, ou une commande root
  sur une VM isolée : le dossier ne lance jamais de Run Command. Il dit « sans objet ».
- **Le planning de la sauvegarde** (la politique du coffre). F3b dit mieux la même chose, par les jobs
  réellement joués, et sans lecture de plus.
- **Les événements planifiés d'IMDS** (`/metadata/scheduledevents`). Ils ne se lisent que depuis
  l'invité, donc par Run Command : écarté pour la même raison.
- **Les métriques de l'hôte sur une règle qui ne lit pas `Perf`.** Une ligne de `Syslog` n'a pas
  d'équivalent à l'hôte. Sa preuve, c'est la corroboration (SEC-A3).
- **Un résumé rédigé par un modèle.** L'IA d'analyse (IA0) pourrait résumer le dossier. Ce serait un
  texte d'un modèle sur la carte d'un incident, hors de ce lot ; la phrase de chaque fait reste
  composée par le code.

### 3.9 La table d'ensemble

| Fait | Source | Droit | Auteur | Mesuré ? |
|---|---|---|---|---|
| F1a job du coffre | `backupJobs` (ARM) | `Microsoft.RecoveryServices/vaults/backupJobs/read` (Reader, tenu : `snapshot`, REC1) | plateforme | lecteurs en service (`backup.py`, `recovery.py`) ; job planifié sur N jours à mesurer (DH2) |
| F1b extensions | vue d'instance ; journal d'activité | `virtualMachines/instanceView/read`, `Microsoft.Insights/eventtypes/values/read` (Reader, tenus : REC1, LEV2) | l'écriture : plateforme ; l'état : invité, provocable | à mesurer (DH3) |
| F1c redémarrage | journal d'activité ; `Heartbeat` | Reader ; Log Analytics Reader (tenus) | le journal : plateforme ; le trou de `Heartbeat` : invité, provocable | `Heartbeat` en service ; journal à mesurer (DH1) |
| F1d santé, maintenance | journal d'activité (`ResourceHealth`) ; `availabilityStatuses` ; `maintenanceRedeployStatus` | Reader sur le groupe (`*/read`), jamais lu pour `availabilityStatuses`. `ServiceHealth` : un Reader d'abonnement, **non tenu**, donc sans objet | plateforme | à mesurer (DH7) |
| F1e contexte de l'invité | `Syslog` | Log Analytics Reader (tenu) | invité, forgeable | filtre à écrire ; volume à mesurer (DH8) |
| F2 métrique de l'hôte | Azure Monitor, `metrics` (ARM) | `Microsoft.Insights/metrics/read` (Reader `*/read` : tenu sur le papier, **jamais lu par Glorfindel**) | plateforme | à mesurer (DH4, DH5, DH6) |
| F2 série de l'invité | `Perf` | Log Analytics Reader (tenu) | invité | la règle en service ; la série par minute à écrire |
| F3a, F3b récurrence | `Perf` ; jobs du coffre | Log Analytics Reader ; Reader (tenus) | invité, provocable ; plateforme | à mesurer (DH9) |
| F3c cartes passées | `escalations.jsonl` | aucun (local) | glorfindel | lu |
| F4a, F4b connexions | `Syslog` | Log Analytics Reader (tenu) | invité, forgeable | filtres en service ; fenêtre à mesurer (DH8) |
| F4c ce que le modèle a vu | le cycle | aucun | glorfindel | lu |
| F4d portes du plan de contrôle | faits de LEV2 | aucun de plus (LEV2 lit sous Reader) | plateforme | hypothèses de LEV2 ouvertes |
| F5a gestes de Glorfindel | journal d'activité | Reader (tenu) | plateforme | latence à mesurer (DH1) |
| F5b–F5d coupure, vérification, cartes | état local | aucun | glorfindel | lu |
| F6 la décision | le cycle ; l'environnement | aucun | glorfindel | F6d, F6e, F6f et l'empreinte de la règle écrits par DOS2 (§3.7) ; F6 entier dans le dossier, F6g compris, par DOS3 (§11) |

---

## 4. Où le dossier vit, et qui le voit

### 4.1 Le fichier

`~/.glorfindel/dossier/<vm>-<h8>-<signal8>.json` : le nom de la VM et le hachage de son identifiant,
comme la porte (`door_facts._file`), plus les huit premiers caractères du `signal_id` (codé par DOS3 : leur hachage, voir l'écart du §11). Un dossier par
cycle : deux isolations de la même VM ont deux dossiers. Écrit **par la watch seule** (codé par DOS3 : par Glorfindel, la watch et `respond` hors dry-run, jamais par la console ni le bot), en entier et en
mode `0600` (`response.state._atomic_write_text`, SEC13), jamais à travers un lien (SEC16). La console
et le bot le lisent, n'y écrivent jamais. Gardé 30 jours après la levée (Q7, 12/11), puis retiré à la passe
suivante. Le dossier est la trace d'un incident, il ne meurt pas avec la quarantaine, à la différence
des faits de la porte.

La ligne de debug du cycle (`*_debug.jsonl`) gagne le nom du fichier du dossier (`dossier`), pas son
contenu : la ligne est écrite avant que les lectures d'Azure aient eu lieu.

### 4.2 La carte de la console

Sur la carte d'isolement (`/api/state`, `eregion_console/api.py:681-735`, à côté de `door` : un champ
`dossier`), et sur chaque carte du même cycle (la vérification, la coupure, la carte de SID1 : par le
`signal_id` et la VM) :
- **une ligne d'un coup d'œil**, composée par le code, un segment par famille, chacun avec son état. Sur
  bree, elle aurait dit : « Plateforme : sauvegarde démarrée 2 min 37 s avant le signal · Hôte :
  9,4 Mo/s à 02:35, l'invité 11,1 à 02:34 (même grandeur, l'hôte une minute après) · Récurrence : 0
  sur 10 j · `Accepted` : 0 sur 24 h · Coupure : 7 min 14 s · Cartes en attente : 3 ». Un segment illisible le dit (« Plateforme : illisible »), un
  segment pas encore réglé aussi (« Hôte : en attente, 3 min »). Depuis DOS11 (16/12), le fait de tête d'une famille
  parle d'abord, lu ou vide, sa première phrase, puis ce qui manque à la famille, compté et nommé : « Plateforme : aucun
  job du coffre de T − 30 min à T + 10 min · 1 sur 10 illisible (guest_context) ». Une famille dont le fait de tête
  manque dit son état comme avant ;
- **depuis la décision** (DOS11) : sous les notes de la watch, chaque lecture que l'enquête de la carte a laissée
  ouverte, en face de ce que le dossier a lu de la même source depuis (`eregion_console/dossier_view.py`, `SINCE`), ou
  « non lue par le dossier ». Le texte de la watch n'est jamais réécrit. Dans la fenêtre de la VM comme dans TO
  JUDGE (DOS12 : `/api/to-judge` sert l'enquête et les heures de la carte) ;
- **le détail au dépli** : chaque fait, sa phrase, sa source, sa requête, son auteur, son état, l'heure
  de sa lecture, « à mesurer » quand il l'est ;
- tout texte venu d'Azure ou de l'invité passe par l'échappement de la console (`_attr`, #254, #257 :
  `tests/unit/test_console_escaping.py`) ;
- **aucun bouton** de plus : le dossier n'est pas une action. Les boutons de la carte restent ceux
  qu'elle a ;
- un dossier que le budget d'ARM n'a pas laissé lire (§7, décisions du 24/11) le dit sur sa carte :
  « lectures d'Azure en attente du budget ARM du dossier », puis, passé son réglage (`T + 35 min`),
  « lectures d'Azure non composées », avec ce qui tenait le budget (les appels de la minute, le
  plafond, sa variable). Un objet critique ne l'est jamais : il attend. La carte, elle, part toujours.

### 4.3 Discord

**Un message dans le fil de la VM à chaque étape** (Q5, 12/11), jamais un champ de la carte. À
chaque étape réglée (`0`, `1`, `2`, §4.5), la watch dit le dossier par une notice de la VM
(`glorfindel/vm_notices.py`, `say`, `vm_notices.py:385`) : une fois par clé, la clé portant le
dossier et l'étape. Le bot la poste dans le fil de la VM (`_post_notices`, `bot.py:1740`) ; sans bot,
le webhook ; sans l'un ni l'autre, elle est seulement inscrite, et le dossier reste sur la carte de la
console. Le message porte la ligne d'un coup d'œil, puis au plus quatre lignes (les faits lus, les
illisibles d'abord), dans la limite d'un message de Discord. Le texte est rendu inerte au moment de
poster (`glorfindel/chat_text.py`, SEC6, N-09).

L'embed de la carte ne change pas, ni sa signature (`_card_signature`, `bot.py:690`) : le bot ne la
redessine toujours que si son état change. C'est l'écart de Jonathan avec la recommandation : un
dossier long se lit mieux en messages, au prix de messages en plus dans le fil.

La notification d'une action autonome (`notify_action`, `glorfindel/escalations.py:809`) part avant
le dossier ; elle gagne une ligne « dossier : dans le fil de la VM, et sur la carte de la console ».

**Le rappel d'une VM isolée** (Q4, 12/11). Tant que la carte d'isolement d'une VM n'est ni acquittée,
ni levée, ni restaurée, un message dans le fil de la VM la rappelle, 4 h après l'isolation puis toutes
les 12 h, avec la ligne d'un coup d'œil du dossier. Il s'arrête au premier de ces trois gestes. C'est
un lot à part, du bot, hors de DOS2 à DOS8 (§11).

### 4.4 Ce que voit le modèle : rien

| Ce qui atteint le modèle | Change-t-il ? |
|---|---|
| `_build_user_message()` (`glorfindel/agent.py`) : le signal, `past_cycles`, l'incident, l'état de la VM | **non** : le dossier n'est ni dans le signal ni dans l'incident |
| `past_cycles` (ChromaDB) | **non** : le `cycle` stocké garde ses clés (§3.7) |
| `_SYSTEM_PROMPT`, `few_shot_examples.yaml`, `_DECISION_TOOL` | **non** |

Chaque lot de code porte un test qui compose le message d'un signal fixe, avec un dossier présent, et
le compare à l'octet au message sans dossier. C'est la forme du test de LEV2
(`tests/unit/test_recovery_watch.py`). Montrer un fait du dossier au modèle (F1a, le job de
sauvegarde, serait le premier candidat) change ce qu'il voit : la règle de `CLAUDE.md` exige alors un
run de bout en bout T1486 et un autre TTP, par Jonathan. Q3 l'a écarté en v1 (12/11) : DOS10 (le lot
du 12/11, écarté ; pas celui du jeton, #1601) ne part pas, et la question se rejuge quand le dossier aura montré au banc ce qu'il apporte. La réponse tient
dans la direction de la 0.7 (ENQ1, #1040) : le dossier y devient une source de la base de
connaissance, qui ajuste les hypothèses de l'enquête, et ses faits n'entrent pas dans le message.
Mais dans ENQ1, le modèle raisonne sur la base : le dossier y pèsera donc, de façon indirecte, sur
ce que voit le modèle. C'est une question qu'ENQ1 posera à Jonathan.

### 4.5 Quand il se compose : trois étapes

| Étape | Quand | Quoi | Où | Appels |
|---|---|---|---|---|
| **0** | à la fin du cycle, dans `store_cycle`, après l'action et sa vérification | F3c, F4c, F5b, F5c, F6 : ce que le cycle sait | le fil de la VM, après l'action | **aucun** |
| **1** | à la première passe d'entretien de la watch qui suit (toutes les ~60 s, `glorfindel/watch/loop.py`, `Watch.tick`), dans **son propre fil** (`dossier`), une passe à la fois | F1, F2, F3a, F3b, F4a, F4b, F4d | hors du fil de la VM, hors de son verrou, hors de la file de décision | §7 |
| **1 bis** | relu à `T + 5`, `T + 15` et `T + 35 min` (DOS4 : quand la dernière lecture est complète, plus bas), pour les seules lectures dont la fenêtre était ouverte ou la source en retard | les faits dont la source n'avait pas encore livré | le même fil | les seuls faits à relire |
| **2** | quand la coupure est réglée (aboutie, refusée, ou à `DRAIN_DEADLINE_S`, 30 min, DRN1), et à chaque carte nouvelle de la VM | F5a, F5b, F5d | le même fil | une lecture du journal |

Le dossier est « réglé » quand sa dernière lecture est complète, et relue alors : sa fenêtre close et
la latence de sa source passée. Le journal d'activité court jusqu'à `T + 30 min` et sa latence déclarée
est de 300 s : le dossier se règle à `T + 35 min` (codé par DOS4, `dossier_platform.SETTLE_S`, tiré des
lectures). Un journal sans événement y est donc dit `vide`, jamais laissé en attente. Ce qui attend
encore au réglage devient `illisible`, avec sa raison juste : « la source n'a rien livré : sa fenêtre
close et sa latence passée », ou « sa fenêtre n'était pas close à sa dernière lecture, et le budget ne
l'a pas laissé relire ». Un fait `lu` dans une fenêtre encore ouverte dit l'heure de sa relecture. Ces
délais sont des hypothèses (DH1, DH4) : ils se règlent sur la mesure. Une mesure les serre déjà : le 11/11,
après le retour du réseau de bree, des échantillons de `Perf` sont arrivés jusqu'à 20 min 34 après
leur heure (§9.2). Un fait de `Perf` lu à `T + 5` peut donc être incomplet sans paraître vide. Il
est relu aux étapes 1 bis, et la carte dit l'heure de sa dernière lecture (`lu_a`).

### 4.6 Le périmètre

Jonathan a retenu (Q2, 12/11) un dossier pour :
- toute isolation exécutée (autonome, ou approuvée par un humain) ;
- toute carte d'un cycle du plan de données qui **propose** `isolate_vm` ou `block_suspicious_ip`
  sans l'exécuter (retenue par le mode, la confiance, D-1, une garde). C'est là que l'humain doit
  trancher, et c'est là que le dossier lui sert le plus.

Pas pour un cycle du plan de contrôle ou d'identité (AL1, C2) : décidés par le code, leurs faits sont
déjà sur la carte. Ni pour un instantané seul. Un exercice (B2) a son dossier, marqué exercice.

**Un blocage exécuté seul n'a pas de dossier** (décision du 23/11, §12) : sa carte, son raisonnement
et sa ligne de décision (DOS2) disent déjà pourquoi, et un blocage est réversible. Jonathan avait
demandé une exception pour une adresse interne (privée, ou du réseau du client) : là, la question
« qu'est-ce que ça a coupé ? » compterait. **Ce cas n'arrive jamais, pour aucune adresse du client
(SEC2, SEC2b)** : la liste livrée (`NEVER_BLOCK_SHIPPED`, `glorfindel/response/policy.py`) tient
RFC 1918, `100.64.0.0/10` et `fc00::/7`, `single_host_ip` refuse le lien local et la boucle locale,
écrits en IPv4 comme en IPv6 (`::ffff:169.254.169.254`, SEC2b), et tout blocage passe par
`blockable_ip`, quel que soit le fournisseur. Depuis SEC2b (#1089), la découverte lit aussi le réseau
du client — les espaces d'adresses des VNet et de leurs sous-réseaux, les IP publiques des cartes
réseau, des passerelles NAT et des frontaux d'équilibreur (`glorfindel/client_network.py`) — et les
réseaux nommés de `glorfindel-config.yaml` (`networks`) : une adresse d'un VNet hors des plages
privées (`30.0.0.4`, Azure accepte un tel espace) n'est plus bloquée, ni par la watch, ni par une
approbation. Un mouvement latéral se traite en isolant la VM source.

**Une seule fenêtre reste** (décision 4 du 23/11) : quand la liste du réseau du client est illisible,
jamais lue, partielle ou trop vieille, une adresse du client ni privée ni connue d'une lecture plus
ancienne ni d'un réseau nommé redevient bloquable comme une adresse d'Internet — dit fort (la bannière
de la watch, une carte sur la console et Discord, la raison de la carte). Un tel blocage n'a pas de
dossier non plus ; sur AWS, les CIDR des VPC ne sont pas lus (`docs/glorfindel.md`). Le code que DOS3b
avait écrit, puis retiré sur décision de Jonathan (23/11), n'a pas à revenir : il n'y a plus d'adresse
interne qu'un blocage puisse viser hors de cette fenêtre.

**Une détection non attribuée** (décision du 23/11) garde son dossier de l'étape 0, ses faits locaux,
marqué « non attribuée » (l'en-tête `attribution` : `unattributed`, codé par DOS3). DOS4 ne lit jamais
Azure pour elle, et le dossier le dit, dès l'étape 0 : `lectures.etat` vaut `sans_lecture`, et le fait
`F1 platform_reads`, `sans_objet`, dit « no read of Azure, no VM attributed » (codé par DOS4 ; en anglais depuis ENG1m, comme tout le texte du dossier : ses clés et ses états, eux, ne changent pas).

**Une proposition de blocage approuvée plus tard** (un point ouvert, relevé par DOS3b le 23/11 ; à
DOS4, §11) : la carte qui propose `block_suspicious_ip` a son dossier (Q2). Si un humain l'approuve
ensuite (console, bot, file signée : `glorfindel/bot.py`, `glorfindel/queue_watch.py`), le blocage
devient réel. Mais la rétention (`retention_pass`, codée par DOS3) ne juge une proposition que sur les
isolations : elle pose `leve_vu_a` dès la première passe, et le dossier part 30 jours plus tard même si
le blocage tient dans `~/.glorfindel/blocks/`. **DOS4 tranche (24/11) : le dossier est tenu tant que
le blocage approuvé est inscrit**, et ses 30 jours courent depuis le déblocage vu, comme ceux d'une
isolation depuis la levée (Q7). Le blocage tient le dossier quand il vise sa VM, son adresse (l'en-tête
`ip`, lu comme l'agent la lit) et date du signal ou après. La règle actuelle aurait retiré la trace d'un
incident dont le geste tient encore : le contraire de Q7.

---

## 5. La question de la garde (Q1, tranchée le 12/11 : le jugement seul)

Le dossier sert-il seulement au jugement, ou certains faits deviennent-ils une garde ? Jonathan a
répondu le 12/11 : le jugement seul en v1 (§5.4, §12). Les §5.1 à §5.3 gardent le raisonnement qui
a mené à la question, avec ce que la mesure du même jour en a fait.

### 5.1 La leçon du projet

**La sûreté ne se délègue jamais à la confiance du modèle.** Elle se juge par l'action, l'asset, le mode
et l'alerte. Sur bree :
- **l'action**, `isolate_vm`, est réversible ;
- **l'asset** est une VM du banc ;
- **le mode** est `non_disruptive`, choisi par Jonathan le 01/11 pour mesurer la part contenue seule
  (au 12/11, bree est en `human_only` : Q1 et Q2 le rappellent) ;
- **l'alerte**, elle, a manqué : trois cartes, 35 h sans acquittement.

Le coût réel de la nuit, c'est une isolation de 35 h sur une VM du banc que personne n'a regardée. La
v0.5.8 l'a en plus déclarée non vérifiée (DRN1 le corrige depuis la v0.5.9). Une garde ne règle pas
la part de l'alerte. La boucle humaine est une question à part (Q4).

### 5.2 Les options pesées

**A. Le dossier pour le jugement seul, en v1 (recommandée).** Rien ne retient sur le dossier. On
mesure (§9) sur les données gardées, puis sur le trafic réel pendant quelques semaines, combien de fois
l'hôte et l'invité divergent sur un bénin et sur une attaque. La question revient avec des chiffres.

**B. Une garde de corroboration par l'hôte, sur `ransomware-disk-write` seule, après la mesure.** Une
isolation autonome sur un dépassement que la métrique de l'hôte ne corrobore pas, sur les mêmes
minutes et au-delà d'un rapport mesuré, est retenue : une carte, avec le dossier. Une métrique
illisible ou en retard : une carte (A0).

**C. Une garde de contexte : un job de sauvegarde en cours retient l'isolation (déconseillée).**

| | Gain | Risque | Latence de la contention | Ce que les gardes existantes font déjà |
|---|---|---|---|---|
| **A** | l'humain juge en une minute au lieu d'une enquête d'une heure ; aucun risque nouveau | bree se répète : une isolation réversible à tort, jusqu'à ce qu'un humain lève | **aucune** | D-1, la confiance et le garde-fou du signal ont laissé passer bree. Aucune ne lit la plateforme |
| **B** | bree n'aurait sans doute pas isolé, **si** la divergence tient sur la même minute (DH5, pas acquis : §3.3) | **un vrai rançongiciel que l'hôte voit mal** : une attaque courte (celle du banc écrit environ 50 s : `detection_rules.yaml:50-53`), lue sur une moyenne d'une minute, peut tomber sous le rapport ; une écriture absorbée par le cache de l'hôte (DH6) ; un disque que la table ne relie pas au bon point de montage | la métrique de l'hôte arrive en quelques minutes (DH4). Attendre la preuve, c'est retarder l'isolation d'une technique de `GRAVE_TTPS`, « every minute counts » (`decision_queue.py:92-94`). Ne pas l'attendre, c'est retenir sur une source absente : une carte à chaque fois | la corroboration (SEC-A3) a fait le choix d'attendre la preuve pour le brute force (Q3 de SEC-A3), sur une source **forgeable**. Ici, la source n'est pas forgeable : le gain est plus mince et le prix est le même |
| **C** | bree n'aurait pas isolé | **un trou prévisible** : l'heure de la sauvegarde est stable, nuit après nuit (F3b), et l'invité voit l'extension tourner. Un attaquant sur la VM chiffre pendant la sauvegarde, et l'isolation autonome devient une carte, à l'heure où personne ne lit | aucune (la lecture du coffre est rapide) | aucune |

**Ce que la mesure a fait du gain de B** (12/11, §9.2). La divergence que B supposait n'existe pas sur
la même minute : l'hôte et l'invité concordent à environ 15 % près, l'hôte une minute plus tard. B
retient quand l'hôte ne corrobore pas l'invité : il n'aurait donc retenu ni le pic du 10/11 (11,1
face à 9,4), ni l'écriture réelle et soutenue du 11/11, que l'hôte a confirmée. Le gain de B
tombe, et son risque reste. Lecture de DOS1b, pas une décision : une garde qui jugerait plutôt la
minute de l'hôte face au seuil de la règle aurait écarté le 10/11 (9,4 sous 45). Mais elle ne
ferait que remplacer la durée de la règle (20 s) par celle de la métrique (60 s), sans le dire
(§5.3) : la piste est dans la règle, à poser à Jonathan (§10).

### 5.3 La règle face à un pic ponctuel : ce que la garde ne règle pas

La règle `ransomware-disk-write` a tiré sur deux échantillons de 10 s dont la moyenne vaut 48,2 Mo/s
(§1.1, calculée ici sur le relevé), 7 % au-dessus de son seuil. **La durée du pic est mesurée**
(12/11, §9.2) : 10 à 20 s, deux échantillons, et une moyenne de la minute à 11,1 Mo/s. La règle
tire sur un échantillon ou sur une moyenne de 20 s : c'est un faux positif par sa durée. La fiche
demande si la garde du point 3 règle ce cas. **Pas proprement.**
- La métrique de l'hôte ne fait que lisser le pic sur la minute (mesuré le 12/11, §9.2) : une garde
  sur elle **déplacerait** le seuil de durée de la règle (20 s) vers la granularité de la métrique
  (60 s), sans le dire.
- La bonne réponse au pic ponctuel est dans la règle : une durée minimale, ou une somme d'octets sur
  une fenêtre, calibrée sur les attaques mesurées (`detection_rules.yaml:35-53`). C'est le lot à part
  que la fiche nomme (§10). Le dossier lui apporte ses données : F3a et F3b disent combien de fois,
  par nuit et par point de montage, un pic court revient.
- **La piste de la règle, c'est la durée**, et elle a un prix, mesuré le 12/11 : le chiffrement du
  T1486 du 09/11 ne dépasse le seuil, en moyenne de minute, qu'à sa deuxième minute (18,4 puis
  59,4 Mo/s). Une règle qui exige un dépassement soutenu détecterait cette attaque une minute plus
  tard. C'est à poser à Jonathan dans le lot de la règle (§10).

### 5.4 La décision de Jonathan (12/11)

**L'option A : le jugement seul en v1** (Q1, §12). Les raisons, celles de la recommandation :
- la seule garde qui aurait arrêté bree (B) reposait sur une divergence **pas établie** une fois
  les deux chiffres comparés sur la même minute ;
- elle risquait de retenir l'attaque de référence du banc (environ 50 s d'écriture) ;
- elle ajoutait de la latence à la contention d'une technique grave ;
- et bree est déjà en `human_only`.

**La mesure du même jour la renforce** (§9.2) : sur la même minute, l'hôte et l'invité concordent.
Une garde de corroboration par l'hôte (B, l'hôte face à l'invité) n'aurait arrêté aucun des deux
cas de bree, ni le pic court du 10/11, ni l'écriture soutenue du 11/11. C est écartée avec B, pour
le trou qu'elle ouvre. DOS9 ne part donc pas. Proposition : il se rouvrirait seulement si une mesure nouvelle, sur des bénins réels comme
sur les attaques du banc, montrait une divergence franche et stable. Jonathan trancherait alors
sur ces chiffres.

---

## 6. Les identités et les droits

**Qui lit.** La watch, sous l'identité managée d'Imladris (`imladris-mi`), ou sous la paire de la
watch sur un poste (WC1). La console et le bot ne lisent que le fichier du dossier : aucun appel à
Azure, aucun droit de plus pour leurs paires.

**Ce qu'elle tient** ([`identites.md`](identites.md), §3.1) : `Reader` sur le groupe du banc, où sont la
VM, ses disques et le coffre ; `Log Analytics Reader` sur le workspace ; Response et Session Drain, que
le dossier n'utilise pas.

| Lecture | Action | Sous quel rôle | Déjà lue par Glorfindel ? |
|---|---|---|---|
| journal d'activité (REST d'ARM) | `Microsoft.Insights/eventtypes/values/read` | Reader (`*/read`) | oui : REC1, LEV2 |
| jobs du coffre | `Microsoft.RecoveryServices/vaults/backupJobs/read` | Reader | oui : REC1 |
| vue d'instance, extensions | `Microsoft.Compute/virtualMachines/instanceView/read`, `.../extensions/read` | Reader | oui : REC1 |
| métriques de l'hôte | `Microsoft.Insights/metrics/read` | Reader (`*/read`) | **non** : tenu sur le papier, à mesurer (DH4) |
| santé de la ressource | `Microsoft.ResourceHealth/availabilityStatuses/read` ; le journal d'activité de la VM, catégorie `ResourceHealth` | Reader (`*/read`) sur le groupe | **non** pour `availabilityStatuses` : à mesurer (DH7) |
| événements `ServiceHealth` | `Microsoft.Insights/eventtypes/values/read` **sur l'abonnement** | un Reader d'abonnement : **non tenu** | sans objet : F1d le dit, aucun droit n'est demandé |
| `Perf`, `Syslog`, `Heartbeat` | la lecture du workspace | Log Analytics Reader | oui : le RulePoller, `investigate` |

**Rien de nouveau.** Aucune identité, aucune attribution, aucun rôle n'est ajouté : `ServiceHealth`,
qui demanderait un Reader sur l'abonnement, reste sans objet plutôt que de l'exiger ; aucune déclaration
de Terraform ni d'environnement ne change. `scripts/identity_map.py check` passe donc tel quel : le lot
de conception ne touche aucun de ses fichiers. Une lecture refusée (403) par un Reader plus étroit chez
un client est un fait `illisible`, avec la raison « droit absent », jamais un échec du cycle.

**Le coffre ailleurs.** Chez un client, le coffre peut vivre dans un autre groupe que la VM. Imladris
n'y a Reader que si on le lui donne. Sans lui, F1a et F3b sont illisibles et le disent. La conception
n'ajoute pas ce droit : il appartient au geste d'inscription du client (`docs/operations.md`,
« Identités Azure »).

---

## 7. Le coût et les bornes

**Par dossier (étape 1)**, estimé, à mesurer :

| Lecture | Appels | Borne |
|---|---|---|
| journal d'activité de la VM (F1b, F1c, F1d, F5a) | 1 lecture exacte + 1 lecture du groupe filtrée (celle de LEV2, partagée quand elle a eu lieu dans la minute) | `ACTIVITY_PAGES` (20) pages chacune ; fenêtre `T − 30 min` → `T + 30 min` |
| jobs du coffre (F1a, F3b) | 1 liste, filtrée sur la VM et la fenêtre de `N` jours | les pages d'ARM, bornées comme REC1 |
| vue d'instance (F1b) | 1 | — |
| métriques de l'hôte (F2) | 1 (plusieurs métriques en un appel, `PT1M`) | fenêtre de 8 min (7, plus la minute de décalage mesurée, §3.3) |
| santé de la ressource (F1d) | 1 | — |
| `Perf` : la série par minute (F2) | 1 KQL | `T − 5` → `T + 3 min`, une VM |
| `Perf` : la récurrence (F3a) | 1 KQL | `N` jours, une VM : ~8 640 échantillons par jour et par volume à 10 s (DH9) |
| `Perf` : l'écriture après chaque sauvegarde (F3b) | 1 KQL, aucune sans job `Backup` | du premier départ au dernier, sur `N` jours au plus ; 40 départs au plus, 400 lignes |
| `Syslog` : le contexte de l'invité (F1e) | 1 KQL | `T − 30` → `T + 10 min`, une VM ; 3 exemples par famille |
| `Syslog` : les connexions (F4a, F4b) | 1 KQL | `N` jours (et 24 h pour F4a), une VM ; une ligne de comptes, 10 comptes et 10 adresses au plus, le reste compté |

Codé par DOS4 : **7 appels à ARM, aucune requête KQL**, par étape 1 d'un dossier — le journal
d'activité 2 (la VM, son groupe, une page chacun ; une page de plus est un appel de plus, compté), les
jobs du coffre 1 (une page du SDK, chaque page comptée), le modèle et la vue d'instance 2, les
métriques 1, Resource Health 1. Codé par DOS5 : **cinq requêtes KQL au plus**, une par lecture de
`Perf` et de `Syslog` de la table (la série par minute ; la récurrence ; l'écriture après chaque
sauvegarde, sautée quand le coffre n'en a aucune ; le contexte de l'invité ; les lignes de sshd, F4a et F4b
en une requête), prises sur le budget de Log Analytics du dossier (plus bas).
Les relectures (étape 1 bis, étape 2) ne reprennent que les lectures encore ouvertes, trois fois au
plus : **au pire une trentaine d'appels à ARM** par isolation, étalés sur 35 min.

**Les bornes.**
- Un fil, une passe à la fois, comme la porte de LEV2 (`glorfindel/watch/housekeeping.py`, `_door_facts`). Les lectures d'un dossier
  se font l'une après l'autre : le dossier tient au plus **une** des requêtes simultanées que Log
  Analytics accorde à une identité (cinq, d'après la documentation), jamais plus. Mais il la tient : une
  requête de dix jours d'échantillons à 10 s (F3a, F3b, F4) peut occuper ce créneau plusieurs secondes,
  et un RulePoller qui demande ses cinq en même temps peut alors attendre derrière elle. Son coût est à
  mesurer (DH9) ; s'il pèse, F3a et F3b passeront en agrégats précalculés ou en fenêtres plus courtes.
- Chaque appel REST porte `REST_TIMEOUT_S` (`glorfindel/providers/azure/sdk.py`) ; chaque requête KQL,
  une fenêtre absolue.
- **Un budget par service** (décisions de Jonathan du 24/11, qui remplacent le plafond fixe de Q9 ;
  codé par DOS4, `glorfindel/read_budget.py`). Pas de plafond à l'étape 0, qui ne lit rien. Chaque
  budget compte ses appels réels, minute par minute, et aucun ne prend sur l'autre :
  - **Log Analytics**, celui de la détection (`GLORFINDEL_LA_BUDGET_PER_MIN`, 120 par défaut) : le
    RulePoller et `investigate` notent chaque requête KQL, jamais refusée ni retardée. Ce budget est un
    seuil : passé, sa pression se dit. 120 est sous le tiers des 400 requêtes par minute que documente
    Azure pour une identité (environ 200 en 30 s), et cinq fois ce que demandent les règles livrées
    (environ 24 par minute).
  - **Log Analytics du dossier** (DOS5, décision de Jonathan du 29/11 : « un budget à lui » ;
    `GLORFINDEL_DOSSIER_LA_BUDGET_PER_MIN`, 20 par défaut, au moins une passe de 5 requêtes) : les
    requêtes KQL du dossier (`Perf`, `Syslog`), comptées à part de celles de la détection. Le fil prend une
    requête avant de la lancer ; refusée, la lecture est `refusee`, le fait dit « not composed » avec sa
    variable et son plafond, et **la lecture se refait à la passe suivante où ce budget a de la place**
    (`kql_tenues`), jamais à la seule marque suivante : le budget borne la charge, le réglage à `T + 35 min`
    la durée ; les marques ne servent qu'aux fenêtres encore ouvertes (`kql_a_relire`). 20, ce sont quatre
    passes de dossier par minute : un incident sur quatre VM se lit en entier dans sa première minute (la
    relecture du troisième tour, 30/11, avait vu, à une passe par minute et relu aux seules marques, quatre
    dossiers du même `T` perdre jusqu'à six faits). Une valeur non nulle sous une
    passe ne laisserait jamais lire un dossier en entier : elle est relevée à 5, et la watch le dit à son
    démarrage ; 0 : le dossier ne lit rien de Log Analytics, et chaque fait le dit. Ces lectures ont leurs
    propres étapes (`due_kql`) : l'ordre strict d'ARM ne les retient jamais, et un fait de KQL ne dit
    jamais « non composé » à cause d'ARM.
  - **La limite de l'identité** : tous les lecteurs de Log Analytics de la watch (la détection, la
    fraîcheur des journaux et `auditd_write`, qui prennent sur le budget de la détection, et le dossier)
    tournent sous une seule identité, qu'Azure freine au-delà d'environ 200 requêtes en 30 s (la
    documentation, pas une mesure : DH14). La watch vérifie à son démarrage que la somme des plafonds (la
    détection et le dossier) reste sous **180 par minute** (`read_budget.LA_SAFE_PER_MIN`), et le dit
    sinon. **La somme prudente** : la limite se compte sur 30 s ; avec une somme sous 180 par minute, même
    une minute entière dépensée dans une seule fenêtre de 30 s reste un dixième sous la limite (200). **Tant
    que la détection reste sous son seuil** : son budget n'est qu'un seuil, qu'elle ne se voit jamais
    imposer (elle note ses requêtes, jamais refusées) ; une détection qui le passe peut porter l'identité
    au-delà, et sa pression se dit alors dans le journal de la watch. Par défaut, 120 + 20 = 140.
  - **ARM**, celui du dossier (`GLORFINDEL_ARM_BUDGET_PER_MIN`, 60 par défaut ; 0 : aucune lecture
    d'Azure du dossier) : le fil `dossier` prend avant de lire, et il est refusé quand la minute ne
    laisse pas la place. 60, c'est environ huit passes de dossier par minute, sous 5 % des 25 lectures par
    seconde qu'ARM documente par abonnement. Une valeur non nulle sous une passe (7 appels) ne laisserait
    jamais lire un dossier : elle est relevée à 7, et la watch le dit à son démarrage.
  Dans le budget d'ARM, les dossiers attendent dans leur ordre : un vrai isolement avant un exercice, un
  objet critique avant les autres, le plus ancien d'abord, et un dossier refusé ne laisse lire aucun de
  ceux qui le suivent. Faute de place à son réglage, un dossier dit « non composé » sur sa carte, avec ce
  qui tenait le budget, jamais en silence ; un objet critique attend, il n'est jamais sans dossier.
  **La pression de chaque budget** se dit dans le journal de la watch, une fois par épisode : un budget
  tenu (le seuil de Log Analytics passé, ou un refus d'ARM dans la minute), ses appels de la minute par
  auteur, son plafond (DH14) ; celui du dossier sur Log Analytics aussi (DOS5). **Une limite connue** : les autres lecteurs d'ARM de la watch (la porte de
  LEV2, les reprises de REC1, la réassertion) ne sont pas comptés dans le budget d'ARM ; ils partagent
  pourtant le seau de l'abonnement. Les valeurs sont lues dans la documentation, pas mesurées : elles se
  fixent au banc (DH14).
- **La file de décision (SEC-A2)** n'est pas touchée : le dossier n'appelle jamais le modèle, n'entre pas
  dans `MODEL_CALLS_PER_MIN`, et ne tient jamais le verrou de la VM. Une détection suivante de la VM
  n'attend pas le dossier.
- **La contention** ne paie rien : l'étape 0 se fait après l'action et sa vérification, sans appel ;
  les étapes 1 et 2, dans un autre fil.

**Le prix en argent.** Les lectures d'ARM sont gratuites. Les requêtes KQL sur un workspace en
facturation à l'ingestion ne coûtent rien de plus. À vérifier sur un workspace en tables `Basic` ou
`Auxiliary`, où la requête se paie : pas le cas du banc.

---

## 8. Le modèle de menace

| Frontière | Ce qui la tient | Ce qui reste ouvert |
|---|---|---|
| **un fait de l'invité trompe l'humain** (une ligne `Syslog` écrite pour faire croire à un `apt` ou à une absence de connexion) | l'auteur dit sur chaque fait, « forgeable » sur `Syslog` ; F4 dit « aucune ligne », jamais « aucune connexion » | l'humain peut quand même s'y fier : c'est le prix d'un fait dit plutôt que tu |
| **un fait provoqué par l'invité passe pour une explication bénigne** : un root local arrête l'agent (un trou de `Heartbeat`, lu comme un redémarrage, `glorfindel/enquiry/fixed.py:41-43`), ou fait écrire à l'agent l'état d'une extension | ces faits portent l'auteur `invité` et `provocable` ; la carte dit « dit par l'invité », et la ligne d'un coup d'œil ne les range jamais sous « Plateforme » | le même prix : un fait dit, que l'humain pèse |
| **un fait vrai de la plateforme, à une heure prévisible, pousse l'humain à juger bénin** : le job de sauvegarde (F1a) ne se forge pas, mais son heure est stable nuit après nuit (F3b), et un attaquant peut chiffrer à cette heure-là (l'argument de l'option C, §5.2) | la carte dit, à côté de F1a : « l'heure de la sauvegarde est prévisible : une attaque peut s'y caler » ; aucun verdict | l'humain peut conclure trop vite ; F2 et F4d sont là pour le contredire |
| **le dossier pousse l'humain à lever à tort** (un « tout semble bénin » qui n'est que l'absence de preuve) | aucun verdict ; les illisibles en tête ; F4d (la porte de LEV2) toujours présent ; la levée garde ses propres règles (REC1, LEV3) | un humain pressé lit la ligne d'un coup d'œil. Le rappel de Q4 (12/11) ne doit pas devenir « lever en un clic » |
| **un fichier du dossier forgé** (`~/.glorfindel/` s'écrit aussi depuis la console et le bot) | le dossier n'est lu par aucune garde, aucun modèle, aucune levée ; la console et le bot le lisent comme une information | un conteneur de la console compromis peut mentir à l'humain sur la carte. C'est la même frontière que les faits de la porte de LEV2 (§2 du modèle de menace, `runs/` et l'état) |
| **un texte d'Azure ou de l'invité dans la console ou sur Discord** | `_attr` (#254, #257), `discord_text` (SEC6, N-09) | — |
| **une lecture fait taire une source** (un 403, une page coupée lus comme « rien ») | `illisible` avec sa raison ; le test de LEV2 étendu à chaque lecture du dossier | — |
| **le dossier devient une garde sans le dire** | Q1 ; un test : aucune garde de `decide` n'importe `glorfindel.dossier` | — |

---

## 9. Ce qui n'est pas mesuré, et ce que DOS8 a mesuré le 12/11

Chaque fait nouveau, avec sa forme réelle, est à prouver au banc avant d'être cru. DOS1 n'a rien
mesuré. La mesure DOS8 du 12/11 (§9.2) a tranché DH5 et DH6, et lu une partie de DH4 et de DH9. La
dernière colonne dit, pour chaque hypothèse, où elle en est au 22/11.

| N° | Hypothèse | Ce qui la mesure | Si elle tombe | État (22/11) |
|---|---|---|---|---|
| **DH1** | le journal d'activité livre les écritures et les Run Commands d'une VM en quelques minutes (la documentation ; H12 de LEV2, non mesurée) | les heures `eventTimestamp` et `submissionTimestamp` des gestes de la coupure de bree, lus après coup | les délais de l'étape 1 bis s'allongent ; F5a reste `en_attente` plus longtemps | **reste à mesurer** |
| **DH2** | un job `Backup` **planifié** se lit comme celui d'un instantané à la demande, que `backup.py:160-187` lit déjà (`operation`, `entity_friendly_name`, `start_time`), et la liste du coffre se filtre sur `N` jours sans couper | la liste des jobs du coffre sur bree, du 01/11 au 11/11 | F1a et F3b changent de filtre, ou `N` baisse | **tient** (ING5, 30/11) : chacune des 11 nuits du 01/11 au 11/11 a son job `Backup` sur bree, `Completed`, parti entre 02:30 et 02:51, fini entre 04:26 et 05:49 ; 26 jobs sur la plage ([`mesure-en-retard.md`](mesure-en-retard.md) §10) |
| **DH3** | la vue d'instance porte l'état de `VMSnapshotLinux` pendant une sauvegarde | une lecture de la vue d'instance pendant une sauvegarde à la demande (un geste de Jonathan) | F1b se réduit au journal d'activité | **reste à mesurer** |
| **DH4** | les métriques `OS Disk Write Bytes/sec`, `Data Disk Write Bytes/sec` et `Disk Write Bytes` d'une VM se lisent sous Reader, à `PT1M`, avec `Average` (et `Maximum` ?), avec quelques minutes de latence | une lecture des métriques de bree sur la nuit du 10/11 (gardées 93 jours, la documentation) | F2 est illisible | **en partie, mesurée le 12/11** : `OS Disk` et `Data Disk Write Bytes/sec` se lisent à `PT1M`, en `Average`, sur bree et gondolin. **Reste à mesurer** : la lecture sous le Reader d'Imladris, `Maximum`, la latence |
| **DH5** | **sur la même minute**, la moyenne de l'invité et celle de l'hôte divergent nettement pendant le pic de bree | la série `Perf` de bree, `bin(1m)`, de 02:28 à 02:38 le 10/11, face à DH4 ; le lien entre `/` et le disque OS | si elles ne divergent pas, F2 ne dit que la durée du pic, et B n'a plus d'objet | **mesurée le 12/11 : elle tombe.** Les deux concordent à environ 15 % près, l'hôte décalé d'une minute (§9.2). F2 dit la durée du pic ; B n'a plus d'objet (§5.4) |
| **DH6** | sur une attaque T1486 du banc (environ 50 s d'écritures), l'hôte voit autant que l'invité sur la même minute ; le cache de l'hôte (disque OS en `ReadWrite`) n'absorbe pas les écritures | le dernier T1486 du banc (09/11), même lecture | si l'hôte voit moins, B retiendrait la vraie attaque : B tombe | **mesurée le 12/11 : elle tient** sur un disque de données (§9.2). Le cache du disque OS n'est pas éprouvé : le T1486 du banc écrit sur `/mnt/testdata` |
| **DH7** | les événements `ResourceHealth` d'une VM arrivent dans la lecture exacte de la VM au journal d'activité ; `availabilityStatuses` et `instanceView.maintenanceRedeployStatus` se lisent sous le Reader du groupe ; `ServiceHealth` ne s'y lit pas (la documentation d'Azure le place au niveau de l'abonnement : à confirmer, sans le lire au niveau de l'abonnement) | une lecture sur bree et gondolin, sur 30 jours | F1d se réduit à ce qui se lit ; si `ServiceHealth` se lisait sous le groupe, il entrerait dans F1d sans droit nouveau | **reste à mesurer** |
| **DH8** | les lignes `Accepted` et `Failed` d'une VM exposée tiennent en une requête bornée sur 24 h et sur `N` jours | le volume de `Syslog` `auth` de bree sur 10 jours (298 échecs, 41 sources) | les bornes de F4 changent | **reste à mesurer** |
| **DH9** | la requête de récurrence sur `N` jours d'échantillons à 10 s, pour une VM, rend en quelques secondes | la requête rejouée sur bree, `N` = 10 et 30 | `N` baisse, ou F3a passe en agrégats précalculés | **en partie, mesurée le 12/11** : la récurrence lue sur 10 jours, par heure et par point de montage (§9.2). **Reste à mesurer** : son coût, et `N` = 30 |
| **DH10** | la sauvegarde du coffre apparaît parmi les acteurs de la porte de LEV2 (une écriture d'extension par le service de sauvegarde) | les faits de la porte d'une VM isolée pendant une sauvegarde | à dire à LEV3, pour « qui n'est pas un tiers » | **reste à mesurer** |
| **DH11** | la coupure attend derrière l'extension de sauvegarde (une Run Command après l'autre) | le journal d'activité de bree, 02:33–02:44 le 10/11 | F5a le dit autrement ; DRN1 et SID1 en tirent leurs délais | **tient** (ING5, 30/11) : « Take Snapshot » de 02:33:21 à 02:41:03 ; la coupure démarre à 02:36:22 et réussit à 02:43:36, 7 min 14 s dont 4 min 41 s sous la tâche de l'instantané ([`mesure-en-retard.md`](mesure-en-retard.md) §10) |
| **DH12** | une lecture complète du dossier tient sous une minute | l'étape 1 jouée sur bree par la commande à la demande (DOS4 : `glorfindel dossier <vm> --at <T>`), sans rien écrire | les bornes du §7 changent | **reste à mesurer** (après DOS4) |
| **DH14** | (DOS4) les limites de Log Analytics et d'ARM pour l'identité de la watch, et ce qu'en prennent la détection et le dossier : les requêtes KQL du RulePoller et d'`investigate` par minute au banc, face au seuil de 120 ; les appels d'ARM du dossier, face aux 60 ; ce qu'y ajoutent les lecteurs d'ARM non comptés (LEV2, REC1, la réassertion) | les comptes d'une heure de watch au banc (`read_budget.LOG_ANALYTICS.used()`, `read_budget.ARM.used()`), et les lignes « budget de lectures … tenu » du journal de la watch, une par épisode, face aux limites documentées et aux 429 reçus | un budget change de valeur ; les lecteurs d'ARM non comptés entrent dans le budget d'ARM | **reste à mesurer** (DOS4, 24/11) |
| **DH13** | le décalage d'une minute entre l'hôte et l'invité est stable, d'une VM et d'un disque à l'autre, et tient à la façon dont chaque source date sa minute | la série `Perf` par minute et la métrique de l'hôte, sur plus de trois minutes et plus de deux VM (DOS5 code la lecture ; DOS8 la mesure) | F2 compare sur une fenêtre de deux minutes, sans aligner | **reste à mesurer, par Jonathan** (trois points, sur deux VM, le 12/11). DOS5 (29/11) aligne la minute `m` de l'invité sur la minute `m + 1` de l'hôte et garde, à côté, le rapport de la même minute (`rapport_meme_minute`) : un décalage qui change se voit dans le fait |

### 9.1 Ce qui se mesure encore, sur les données gardées

DH1, DH2, DH8, DH9 (son coût) et DH11 se mesurent **en lecture seule, sur les données déjà gardées**,
sans attaque ni panne : la nuit du 10/11 sur bree. **La rétention de `Perf` et de `Syslog` au banc
est de 30 jours** : les échantillons du 10/11 disparaissent vers le 10/12. Les métriques de l'hôte et
le journal d'activité restent 90 jours environ (la documentation). DH5 et DH6, qui décidaient Q1,
ont été mesurées les premières, le 12/11, comme Q8 le voulait. Le protocole, `docs/banc-dos.md`
(DOS8), n'est pas encore dans le dépôt : les requêtes exactes, que Jonathan lance depuis le poste ;
rien n'écrit sur Azure. DH2 et DH11, sur la même nuit de bree, sont déjà écrites dans le protocole
du retard ([`docs/banc-retard.md`](../banc-retard.md), ING5), pour se lire dans la même séance.

DH3 et DH10 demandent une sauvegarde à la demande d'une VM du banc. C'est un geste non destructif, mais
il reste un geste de Jonathan.

### 9.2 La mesure DOS8 (12/11)

Faite par la session Tests, lue par Jonathan, en lecture seule, sur les données gardées. L'invité,
c'est `Perf` (`Logical Disk` / `Disk Write Bytes/sec`, un échantillon toutes les 10 s) ; l'hôte, c'est
`OS Disk Write Bytes/sec` ou `Data Disk Write Bytes/sec`, à `PT1M`, en `Average`. Les heures sont en
UTC, les débits en Mo/s.

**DH5 : l'hôte et l'invité concordent, à grandeur égale.** Comparées sur la moyenne de la minute,
les deux séries concordent à environ 15 % près. L'hôte est décalé d'une minute : sa minute `m` vaut
la minute `m − 1` de l'invité.

| Minute de l'invité → minute de l'hôte | Invité (moyenne de la minute) | Hôte |
|---|---|---|
| 02:34 → 02:35 (bree, 10/11) | 11,1 | 9,4 |
| 16:12 → 16:13 (bree, 11/11) | 71,7 | 72,8 |
| 16:42 → 16:43 (gondolin, 09/11) | 59,4 | 71,6 |

La mesure ne nomme pas la VM de chaque exemple : DOS1b l'attribue par l'heure. 02:34 est le pic
de bree du 10/11, 16:12 l'écriture de bree du 11/11, 16:42 le T1486 de gondolin du 09/11, dont
les mêmes chiffres (59,4 et 71,6) sont donnés pour DH6.

**La comparaison faite les 10 et 11/11 était fausse.** Elle opposait un échantillon de 10 s de
l'invité à la moyenne d'une minute de l'hôte : elle ne disait que la durée du pic. DOS1b l'a retirée
de ce document et de `docs/glorfindel.md`.

**Le 10/11 sur bree (02:33–02:34) : un faux positif par sa durée.** Au départ de la sauvegarde, un
pic de 10 à 20 s : deux échantillons, 30,4 puis 65,9, et une moyenne de la minute à 11,1. La règle
tire sur un échantillon ou sur une moyenne de 20 s (§1.1). C'est la **durée** du pic qui en fait un
faux positif, pas son niveau. L'hôte ne le contredit pas : il le lisse, comme la moyenne de la minute
de l'invité.

**Le 11/11 sur bree (de 15:56 à 16:16 environ) : une écriture réelle et soutenue.** Environ 80 Mo/s
pendant plus de 15 min, et l'hôte la confirme. On compte 19 échantillons au-dessus de 50 dans l'heure
de 15:00, tous après la levée de 15:54:10, puis 89 dans l'heure de 16:00. Une garde par l'hôte ne
l'aurait pas écartée. **Restent ouverts** : qui écrivait (`Syslog`, par processus, en lecture) ; et
pourquoi la détection n'est venue qu'à 16:17:18 (le retard d'ingestion, plus bas ? une garde après la
levée ?).

**DH6 : l'hôte voit le vrai chiffrement.** `/mnt/testdata`, sur gondolin (le T1486 du 09/11), est un
disque de données. L'hôte y voit le chiffrement : `Data Disk Write Bytes/sec` à 71,6 à 16:43.
L'invité monte au plus à 110,5 et 96,2 (des échantillons), avec des moyennes de la minute de 18,4 à
16:41 et de 59,4 à 16:42.

**La récurrence sur 10 jours** (les échantillons au-dessus de 50 Mo/s, par heure et par point de
montage) :

| VM | Jour | Heure | Point de montage | Échantillons > 50 |
|---|---|---|---|---|
| bree | 10/11 | 02 | `/` | 1 |
| bree | 11/11 | 15 | `/` | 19 |
| bree | 11/11 | 16 | `/` | 89 |
| gondolin | 09/11 | 16 | `/mnt/testdata` | 5 |

Rien d'autre sur les 10 jours. Aucune autre nuit de bree n'a d'échantillon au-dessus de 50 Mo/s : le
pic du 10/11 est une nuit à part. C'est ce que F3b dirait sur la carte.

**Le retard d'ingestion** (relevé le 12/11, sur bree, pour le 11/11). Le premier échantillon au-dessus
de 50 Mo/s est daté 15:56:20, 2 min 10 après la levée. On en compte 108 jusqu'à 16:15:4x. Leur retard
d'ingestion (`ingestion_time() − TimeGenerated`) va jusqu'à 1 234 s, soit 20 min 34.
- **L'hypothèse à trancher.** Les règles choisissent leurs lignes par leur heure
  (`TimeGenerated > ago(10m)`, `glorfindel/rules/azure/detection_rules.yaml:71`). Une mesure arrivée
  avec plus de 10 min de retard n'est donc jamais jugée. Après une coupure du réseau, un vrai
  rançongiciel pourrait être détecté en retard, voire manqué. Cela touche l'indicateur « temps pour
  contenir ».
- **Où elle se traite.** Pas dans le dossier, mais dans la conception d'ING1
  ([`mesure-en-retard.md`](mesure-en-retard.md), #738), avec son coût en requêtes : juger une ligne à
  son arrivée (`ingestion_time()`), ou garder une fenêtre de rattrapage. Son propre relevé du même
  après-midi va jusqu'à 26 min 50 s de retard. Le dossier en tire une prudence : un fait de `Perf` lu
  tôt peut être incomplet (§4.5).

**Ce que la mesure change.**
- **Q1 tient, renforcée** : une garde de corroboration par l'hôte (B, l'hôte face à l'invité)
  n'aurait arrêté aucun des deux cas de bree (§5.4).
- **F2 compare la minute `m` de l'invité à la minute `m + 1` de l'hôte**, et dit le décalage (§3.3)
  (proposition de DOS1b : elle ne vient pas de la mesure lue par Jonathan).
- **La piste de la règle, c'est la durée** : un dépassement soutenu au-delà d'un pic de 20 s. Mais
  le chiffrement du 09/11 ne dépasse le seuil en moyenne de minute qu'à sa deuxième minute : la
  détection prendrait une minute de plus. C'est à poser à Jonathan dans le lot de la règle (§5.3,
  §10).
- **Un angle mort de F1e au banc** : `apt` et `unattended-upgrades` ne sont pas collectés (§3.2).

---

## 10. Ce qui va ailleurs

Cité ici, fait ailleurs, chacun dans son lot :
- **La carte TTL qui dit « levée à l'expiration »** alors que rien n'est levé : un bug de texte (corrigé par JUG2d, #799 : « isolation au-delà du TTL (à revoir, jamais levée seule) »).
- **Le rapprochement par SID1 d'une coupure lente** : la carte T1651 née de la coupure de bree (la
  fenêtre `DRAIN_BEFORE_S`/`DRAIN_AFTER_S`, `glorfindel/providers/azure/own_run_command.py:57-58`).
  Le dossier range la carte sous l'isolation (F5d), il ne la ferme pas.
- **La règle `ransomware-disk-write` face à un pic ponctuel de l'invité** : une durée minimale ou une
  somme d'octets (§5.3). La garde ne la règle pas ; F3 lui donne ses données. La mesure du 12/11
  l'appuie (un faux positif par sa durée) et lui donne son prix : une minute de plus pour détecter le
  chiffrement du 09/11 (§9.2). Ce prix est une question pour Jonathan, dans ce lot.
- **Le retard d'ingestion** (jusqu'à 20 min 34 sur bree le 11/11, §9.2) : une mesure arrivée avec plus
  de 10 min de retard n'est jamais jugée. C'est ING1 ([`mesure-en-retard.md`](mesure-en-retard.md)).
- **L'indicateur des actions disruptives à tort**, qui passe à 1 (`docs/proofs.json`).
- **La boucle humaine**, 35 h sans acquittement : le rappel ciblé de Q4 (12/11, §4.3), un lot à part
  du bot.
- **Les requêtes d'`investigate` sans objet sous Linux** (`top_write_processes`,
  `backup_agent_check`, §1.3) : les compter comme un trou de télémétrie retiendrait toute isolation
  autonome d'un T1486 sous Linux. Les remplacer change ce que voit le modèle (DOS10, le lot du 12/11,
  écarté par Q3). Le dossier
  se contente de le dire (F6g).

---

## 11. Les lots de code proposés

Dans l'ordre. Les mutants sont comptés ; l'Orchestre donne les plages. Mis d'accord le 22/11 (DOS1b)
avec les décisions du 12/11 (§12), la mesure DOS8 (§9.2) et ce qui a changé depuis (en tête du
document).

**Les plafonds de WCH1.** `glorfindel/agent.py`, `glorfindel/bot.py`, `glorfindel/cli.py` et
`eregion_console/api.py` ont chacun un plafond de lignes qui ne monte jamais
(`tests/unit/test_file_sizes.py:20-25`). Un lot qui doit y ajouter une ligne en retire d'abord
autant, dans un module à lui. Le code du dossier vit donc dans ses propres modules. Les gros fichiers
ne gagnent qu'un appel, payé d'avance.

| Lot | Session | Contenu | Ce qu'il prouve au banc | Mutants |
|---|---|---|---|---|
| **DOS2** — la décision notée | Glorfindel | la ligne de debug gagne `decision_model`, `decision_sampling`, `confirming_sampling`, `confidence_threshold`, `decision_draws_required`, `glorfindel_version`, `rule_fingerprint` (§3.7). `version()` passe de `eregion_console/sections.py` à `eregion_core/` (la console l'importe de là, D1). La ligne s'écrit dans `agent.py` (`_write_debug_record`, `glorfindel/agent.py`) : ses champs nouveaux se composent hors d'`agent.py`, et `agent.py` reste sous son plafond. Le `cycle` de la mémoire et le message au modèle sont figés par un test | rien à jouer : la ligne du prochain cycle d'Imladris se lit | **3** : le modèle absent de la ligne ; la version absente ; un champ nouveau qui fuit dans le `cycle` de la mémoire. **3 de plus**, de sa relecture : l'empreinte lue sur le disque au lieu des requêtes du RulePoller ; le repli des réglages retiré ; celui de la version |
| **DOS3** — le dossier, étape 0, et son fichier — **fait (#1043, 22/11)** | Glorfindel | `glorfindel/dossier.py`, un module neutre : la forme d'un fait (§3.1), les faits locaux F3c, F4c, F5b, F5c, F6 (avec « sans objet » sous Linux), le fichier de la watch (§4.1), pour le périmètre retenu (Q2 : toute isolation exécutée, et toute carte qui propose `isolate_vm` ou `block_suspicious_ip` sans l'exécuter), la rétention (Q7 : 30 jours après la levée). **Sorti d'`agent.py`** (WCH1) : `store_cycle` n'appelle qu'une fonction du module, et `agent.py` perd d'abord autant de lignes qu'il en gagne. Aucune garde n'importe le module (un test). **Fait** : `glorfindel/dossier.py` (la forme, le périmètre, le fichier, le plafond de Q9, la rétention) et `glorfindel/dossier_local.py` (les faits), `agent.py` plus court de six lignes ; ses écarts, dits après la table | rien à jouer | **4** : un illisible écrit vide ; le dossier dans le signal ; un cycle hors périmètre composé ; le fichier écrit à travers un lien |
| **DOS3b** — le blocage d'une adresse interne — **doc seulement : le cas n'arrive pas pour une adresse privée (SEC2)** (#1063, 23/11) | Glorfindel | les décisions du 23/11, écrites au §4.6 et au §12. Un blocage exécuté seul n'a pas de dossier. Pour une adresse privée, l'exception demandée n'arrive jamais : SEC2 ne la bloque jamais (`never_block`, `blockable_ip`). Une adresse d'un réseau du client hors des plages privées peut être bloquée aujourd'hui (SEC2 ne connaît pas ces réseaux, sauf inscrits dans `never_block`) : l'exception demanderait d'abord que la découverte garde les réseaux du client. Le code écrit pour elle ne couvrait que les plages privées ; il a été retiré, sur décision de Jonathan (23/11) : il serait mort. Rien ne change dans `glorfindel/dossier.py` | — | **0** (M7091–M7094 libérés) |
| **DOS4** — les lectures d'Azure — **fait (#1138, 24/11)** | Glorfindel | `glorfindel/providers/azure/dossier_reads.py` : le journal d'activité de la fenêtre (la VM et ses enfants, la durée par `operationId`), les jobs du coffre, le modèle et la vue d'instance, les métriques de l'hôte (REST d'ARM, `metrics`, `PT1M`), la santé de la ressource ; chaque lecture ancrée sur `T`, bornée, illisible jamais vide, chaque appel compté. Déclarées dans la forme du catalogue (`glorfindel/enquiry/platform.py`), hors de `READS` tant que le banc ne les a pas mesurées. **Jamais de lecture d'Azure pour une détection non attribuée** (23/11) : son dossier garde ses faits locaux et le dit (« pas de lecture d'Azure, aucune VM attribuée »). Le fil `dossier` de la watch (étapes 1, 1 bis, 2, réglé quand sa dernière lecture est complète, `T + 35 min`). **Un budget par service** (décisions du 24/11) : Log Analytics pour les requêtes KQL de la détection, jamais refusées ; ARM pour le dossier, qui prend avant de lire, dans son ordre (le réel avant l'exercice, l'objet critique d'abord, le plus ancien), et dit « non composé » avec ce qui tenait le budget ; chacun dit sa pression une fois par épisode ; le plafond de Q9 retiré. **La rétention d'une proposition de blocage approuvée** tranchée : tenue tant que le blocage est inscrit, 30 jours après le déblocage. Le faux Azure gagne les jobs `Backup`, les métriques, la santé | DH1, DH2, DH3, DH4, DH7 sur bree au prochain isolement ; DH14 (les deux budgets) | **6** prévus ; **26** codés : M7290–M7309, M7338–M7343 |
| **DOS5** — les faits de KQL — **fait (#1309, 29/11)** | Glorfindel | la série de l'invité par minute et son rapport à l'hôte, sur la minute décalée que DH5 a mesurée (F2) ; la récurrence sur 10 jours (Q6) et son croisement avec les sauvegardes (F3a, F3b) ; le contexte de l'invité (F1e), qui dit les facilités non collectées ; les connexions (F4a, F4b) ; fenêtres absolues, littéraux vérifiés (SEC4c), lignes bornées. **Attend la forme du catalogue d'ENQ1**, comme DOS4 | DH8, DH9 sur les données gardées ; DH5 et DH6 rejouées par le code face à la mesure du 12/11 ; **DH13** (la stabilité du décalage d'une minute, sur plus de deux VM et plus de trois minutes : à mesurer, par Jonathan) | **5** prévus : la série de l'invité comparée au pic plutôt qu'à la minute ; le filtre `startswith "Accepted "` relâché ; une valeur de la ligne hors de son littéral ; la récurrence sur toutes les VM ; « forgeable » retiré de `Syslog`. **16** codés : M6990–M6994, et M8406–M8409 (la minute de l'hôte non décalée ; la fenêtre ancrée sur la lecture ; une requête en échec écrite vide ; le dossier qui prendrait sur le budget de la détection) ; et, de la relecture, M8423–M8427 (une réponse d'une autre forme lue comme un fait, deux fois ; le KQL retenu par l'ordre strict d'ARM ; une absence dite vide sur un système non lu ; les faits de KQL laissés en attente quand ARM n'est pas composé) ; et, du troisième tour, M8452–M8453 (une lecture tenue par son budget remise à la seule marque suivante ; le résumé F1 écrit avant les lectures KQL) |
| **DOS6** — la section de la console — **fait (#1320, 30/11)** | Console | le champ `dossier` de `/api/state` et des cartes du cycle ; la ligne d'un coup d'œil, le détail au dépli, l'état de chaque fait, « à mesurer », « non composé : plafond atteint » ; l'échappement. `eregion_console/api.py` reste sous son plafond (WCH1) | une capture de la carte de bree rejouée sur le jeu d'exemple | **3** : un texte d'Azure non échappé ; un illisible affiché comme vide ; la carte qui casse sur un dossier absent. **3** codés : M6995–M6997 ; et, de la relecture, M8480–M8483 (le dossier replié de la fenêtre qui se refermait à chaque rafraîchissement ; le repli d'une isolation pris sur une autre isolation ; un budget éteint dit « plafond atteint » ; un fichier de toute taille lu en entier) |
| **DOS7** — les messages dans le fil de la VM — **fait (#1321, 30/11)** | Glorfindel (bot) | à chaque étape réglée du dossier, une notice de la VM (`vm_notices.say`), une fois par clé (le dossier et l'étape), postée dans le fil de la VM (Q5) : la ligne d'un coup d'œil, les illisibles d'abord, dans la limite d'un message de Discord. L'embed de la carte et `_card_signature` ne changent pas. La ligne de `notify_action`. `glorfindel/bot.py` reste sous son plafond (WCH1) | les messages d'un dossier dans le fil de la VM, étape par étape, sur le banc : **à mesurer**, par Jonathan | **2** prévus : une étape dite deux fois (la clé sans l'étape) ; le message au-delà de la limite de Discord. **9** codés : M6998–M6999, M8484–M8486 (les illisibles plus en tête ; un état inconnu caché ; les lignes postées brutes) et, de la relecture, M8527–M8530 |
| **DOS8** — la mesure | Tests, gestes de Jonathan | **fait en partie le 12/11** (§9.2) : DH5, DH6, une partie de DH4 et de DH9, la récurrence et le retard d'ingestion. Reste : `docs/banc-dos.md`, les requêtes de DH1 à DH12 ; DH1, DH2, DH8, DH9 et DH11 sur les données gardées avant le 10/12 (§9.1), puis une sauvegarde à la demande pour DH3 et DH10 ; les résultats reportés au §9 ; et DH13, la stabilité du décalage d'une minute (sur plus de deux VM et plus de trois minutes), que DOS5 lit sans la mesurer | DH1 à DH13 | **0** |
| **DOS9** — la garde de l'hôte | Glorfindel | **ne part pas** (Q1, 12/11) : la mesure ne lui donne pas d'objet (§5.4). Elle ne se rouvrirait que sur une mesure nouvelle d'une divergence franche et stable | — | — |
| **DOS10** (le lot du 12/11, écarté ; le DOS10 du 04/12, #1601, est un autre lot : le jeton de Glorfindel lu par F5a) — le contexte de la plateforme au modèle | Glorfindel | **ne part pas en v1** (Q3, 12/11). Se rejuge quand le dossier aura montré au banc ce qu'il apporte, avec un run de bout en bout T1486 et un autre TTP, par Jonathan. Dans la direction d'ENQ1, le dossier nourrit la base, pas le message : Q3 tient. Y revenir serait une question à Jonathan, posée par ENQ1 | — | — |

**Total** : 23 mutants pour DOS2 à DOS7, et 3 de plus venus de la relecture de DOS2.

**Ce que DOS3 a fait autrement que la table** (22/11, `docs/glorfindel.md`, « Le dossier d'une isolation »).
- **Le plafond de Q9 est dans DOS3**, comme la fiche du lot le demandait, et non dans DOS4 : il borne les dossiers composés dès l'étape 0 ; DOS4 le reprend pour ses lectures. **Retiré par DOS4** (décision du 24/11) : le budget d'ARM du dossier le remplace (§7).
- **Le nom du fichier** hache le `signal_id` (`s8`) au lieu d'en garder les huit premiers caractères (§4.1) : ceux d'une détection du RulePoller sont toujours `rule-ran`, et deux isolations de la même VM auraient partagé un fichier.
- **Le système de la VM** (F6g) ne vient pas du registre des assets, qui ne le garde pas : sans appel, il se tire de la coupure ou d'une ligne de `Syslog`. Inconnu, le `[]` des deux requêtes du compteur `Process` est illisible. DOS4 le lira dans la vue d'instance. **Fait par DOS4**, autrement : inconnu, il est `sans_objet` comme le catalogue le dit, et l'étape 1 le lit dans le modèle de la VM (l'`os_type` de son disque, écrit par la plateforme), pas dans la vue d'instance (l'agent de l'invité l'écrit).
- **`T`** est l'heure de la ligne quand elle en a une, sinon celle du signal (une règle agrégée n'a pas d'heure de ligne, et `IngFirstAt`, que propose ING1, n'est pas codé) : le dossier dit d'où il l'a lu (`T_lu_dans`).
- **Hors du périmètre** : un `dry_run`, et un blocage exécuté (Q2 ne retient que l'isolation exécutée ; la décision du 23/11 le confirme, §4.6). Une isolation approuvée par un humain a le dossier de la carte qui la proposait.
- **Une VM tenue** (Q7) : une isolation active depuis le moment du dossier ou après. Isoler de nouveau une VM isolée réécrit son `isolated_at` sans levée : le premier dossier reste gardé.
- **Le plafond** est compté par processus (un verrou de la watch) : un `respond` lancé à côté compte pour lui. **Retiré par DOS4**, avec le plafond ; le budget de lectures se compte de même, par processus.
- **Pour DOS4** : une coupure jamais aboutie (`never`, DRN1) serait écrite `lu` par F5b. Le cas n'arrive pas à l'étape 0 (la coupure y est au plus `pending`) ; DOS4 le traitera à l'étape 2. **Fait par DOS4** : `never` est illisible, avec sa raison.

**Ce que DOS4 a fait autrement que la table** (24/11, `docs/glorfindel.md`, « Le dossier d'une isolation »).
- **Le plafond de Q9 est retiré** (décisions du 24/11) : l'étape 0 n'en a plus, et les lectures d'Azure
  puisent dans le budget d'ARM du dossier, la détection dans celui de Log Analytics (§7).
  `GLORFINDEL_DOSSIER_MAX_PER_H` ne règle plus rien.
- **Le réglage** se fait quand la dernière lecture est complète (`T + 35 min`), pas à `T + 30 min` : à
  `T + 30`, la fenêtre du journal vient de se clore et sa latence court encore ; un journal sans
  événement n'y aurait jamais été dit `vide` (relecture de DOS4). Une marque de relecture tirée des
  lectures, plutôt qu'une marque fixe de plus : elle suit une lecture dont la fenêtre ou la latence
  change.
- **La forme du catalogue** : les cinq lectures sont des `Read` de `glorfindel/enquiry/platform.py`
  (`kind="arm"`, une fenêtre ancrée sur `T`, `ahead` pour l'après), hors de `READS` tant que le banc ne
  les a pas mesurées (Q8 d'ENQ1) : l'enquête ne peut pas les demander. Le coffre est un paramètre de
  `PARAMS` (`vault`, vérifié comme un identifiant de ressource). `raw` se construit depuis `PARAMS`, sa
  sentinelle est `NO_OBJECT` : une valeur `None` passe sa vérification et entre dans `refused`. Les deux
  vocabulaires d'états convergent : `catalog.CARD_STATE`, et `etat_lecture` sur chaque fait tiré d'une
  lecture (§3.1). Sous un système inconnu, une requête du compteur `Process` est `sans_objet`, comme
  l'enquête la dit ; l'étape 1 lit le système dans le modèle de la VM (une écriture de la plateforme,
  jamais l'invité) et refait F6g.
- **Les faits** : F1a, F1b (deux faits : l'écriture au journal, de la plateforme ; l'état dans la vue
  d'instance, de l'invité, provocable), F1c, F1d (quatre : les événements de santé, la disponibilité, la
  maintenance planifiée, `ServiceHealth` sans objet), F2 (la série de l'hôte seule : le rapport à
  l'invité est DOS5), F5a (les gestes de Glorfindel par `operationId`, leur durée). L'identité de
  Glorfindel est lue comme la porte la lit (`AZURE_CLIENT_ID`, `GLORFINDEL_OWN_CALLERS`, et son jeton
  depuis le lot du 04/12, #1601 : l'adaptateur la donne avec la lecture du journal, `Reading.own`) :
  inconnue, F5a est illisible ; un jeton illisible laisse les identifiants configurés seuls, et le dit. F1c ne reprend pas le trou de `Heartbeat` : son résultat n'est pas gardé par le
  cycle (DOS5). F5d (les cartes nées depuis `T`) n'est pas codé.
- **`T`** n'est tiré de la ligne que dans les deux heures avant le signal, et jamais après lui (une
  minute de dérive) : sinon `T` est l'heure du signal, `T_lu_dans` dit « signal (ligne écartée) ». L'heure
  d'une ligne de `Syslog` est la parole de l'invité ; elle ancre désormais des lectures d'Azure.
- **L'étape 2** relit la coupure (F5b, locale) et le journal (F5a) quand la coupure est réglée ; une
  coupure jamais confirmée (`never`, DRN1) est illisible, jamais « lue ». Elle ne se relance pas à
  chaque carte nouvelle (F5d n'est pas codé).
- **Un objet critique**, en attendant la criticité d'un objet (PRT3) : une détection de la classe
  critique ou d'une technique grave (`decision_queue.gravity`), lue à l'étape 0 (l'en-tête `critique`).
- **La commande `glorfindel dossier <vm> --at <T>`** n'est pas codée : DH12 attend (`glorfindel/cli.py`
  est sous son plafond de WCH1 ; un lot à part).
- **Les autres lecteurs d'ARM de la watch** (LEV2, REC1, la réassertion) ne sont pas comptés dans le
  budget d'ARM : une limite connue (§7), à mesurer avec DH14.
- **Un dossier écrit avant DOS4** (sans `lectures`) est laissé tel quel : aucune lecture d'Azure sur un
  vieux dossier au démarrage de la watch.

**Ce que DOS5 a fait autrement que la table** (29/11, `docs/glorfindel.md`, « Le dossier d'une isolation »).
- **La forme du catalogue** : les cinq lectures sont des `Read` de `glorfindel/enquiry/guest.py` (`kind="kql"`),
  hors de `READS` tant que le banc ne les a pas mesurées (Q8), sauf la série par minute : c'est
  `perf_minute_series`, la lecture d'ENQ5a, codée une fois, son texte et sa fenêtre ceux du lecteur de la
  boucle, à l'octet (un test). Le dossier n'importe pas la boucle (ENQ5b) : il écrit la même requête.
- **Les fenêtres** sont écrites dans la requête, deux littéraux `datetime()` ancrés sur `T` (`{debut}`,
  `{fin}`), jamais un `ago()`. T − 24 h (F4a), l'heure de `T` (F3a) et les départs des sauvegardes (F3b) sont
  des littéraux que le code écrit à partir d'heures qu'il a lues ; un départ qui n'est pas une heure est
  écarté, jamais recopié.
- **F2** : deux faits. `guest_series`, la série de l'invité, lue ; `host_vs_guest`, le rapport, composé par
  le code (auteur `glorfindel`) dès que les deux séries sont au dossier. La table fermée : `/` face au
  disque OS (mesuré le 12/11), `_Total` face aux disques OS et de données ensemble ; un autre point de
  montage n'est relié à aucun disque de l'hôte (DH5) : sa série est gardée, jamais appariée. La série gardée
  (48 minutes, le volume au plus haut pic d'abord) tient toujours celles de `/` et de `_Total`, et le fait garde
  le nom de tous les volumes lus (`volumes`) : le rapport est le même quel que soit l'ordre (PIC1). Le fait de
  l'hôte de DOS4 garde désormais ses points (60 au plus) pour ce rapport.
- **F3a** dit aussi la même heure que `T`, jour après jour, et la fenêtre réellement couverte ; sans aucun
  échantillon dans la fenêtre, il est `sans_objet` (le compteur n'est pas collecté), jamais « aucune
  récurrence ». **F3b** se lit sur les départs des jobs `Backup` du coffre (la lecture de DOS4) ; sans job,
  il dit « rien à croiser », sans requête ; le coffre illisible, il est illisible.
- **F1e** dit les familles vues (l'agent, cron, les mises à jour de paquets), les facilités lues dans la
  fenêtre et celles qui ne l'ont pas été ; une famille non vue est « non collectée, ou rien d'écrit », jamais
  « aucune mise à jour ». La facilité de chaque famille reste à mesurer au banc.
- **F4a et F4b** en une requête : les lignes `Accepted` des 24 h (les filtres de `successful_auth_from_ip`,
  sans l'adresse) ; les échecs des 24 h et des 10 jours (les filtres de `ssh-brute-force`) ; comptes et
  adresses au plus 10, le reste compté.
- **Les textes** des faits nouveaux sont en anglais (ENG1a : une surface ne monte jamais), à côté de ceux de
  DOS4, en français, que ENG1m traduira.
- **Le budget** : un à lui sur Log Analytics (décision du 29/11, §12), et des étapes à lui (`due_kql`,
  `kql_faites_a`, `kql_a_relire` pour les fenêtres ouvertes, `kql_tenues` pour ce que le budget a retenu, relu
  à chaque passe où il a de la place) : l'ordre strict d'ARM ne retient jamais une requête KQL ; le résumé F1
  est recomposé après elles ; un dossier non
  composé sur ARM garde ses faits de KQL, et ce qui attend encore est réglé avec lui (F3b, sans coffre lu,
  le dit).
- **Une réponse d'une autre forme** (sans sa ligne `couverture` pour F3a, `facilites` pour F1e, sa ligne de
  comptes pour F4) est `echec`, un fait illisible, jamais un fait faux ; seule une `couverture` sans aucun
  échantillon fait F3a `sans_objet`.
- **Un système non lu** (le modèle de la VM illisible) : les requêtes de `Syslog` sont lancées quand même,
  et leurs lignes gardées, le fait le dit (« the VM's system not read ») ; une absence y est `sans_objet`,
  jamais `vide` (la règle de `catalog.says` : sous Windows, `Syslog` ne dit rien). Le plus sûr des deux
  choix : rendre la lecture `sans_objet` sans la lancer cacherait les lignes `Accepted` d'une VM Linux dont
  le modèle n'a pas répondu.
- **Plusieurs espaces de travail, une limite connue** : la watch lit le premier espace de la
  configuration (`config_workspace()`, `monitoring_backends`). Une VM dont l'agent envoie à un autre espace
  y a des faits vides ou sans objet, jamais ceux de son espace : ce sera à lier à la VM (son espace de la
  règle de collecte) dans un lot à part.
- **Pas fait** : le trou de `Heartbeat` de F1c (son résultat n'est toujours pas gardé par le cycle) ; une VM
  Windows ne lit pas `Syslog` (`sans_objet`), son journal d'événements n'est pas lu.

**Ce que DOS6 a fait autrement que la table** (30/11, [`console.md`](console.md), « Le dossier d'une isolation sur ses cartes »).
- **Où il se lit** : la console ne l'écrit jamais ; `eregion_console/dossier_view.py` le lit, borné (80 faits, leurs
  textes coupés ; un fichier de plus de 1 Mo refusé à son `lstat`, dit illisible), jamais à travers un lien, relu
  seulement quand le fichier change (un cache par fichier, le moins récemment lu sorti d'abord, 2 000 au plus) ; le
  répertoire n'est parcouru qu'une fois par requête de `/api/state`, pour toutes les VM. Sur l'état isolé,
  le dossier composé pour cette isolation (son `isolated_at`) ; à défaut, pour une isolation approuvée depuis sa carte,
  le dernier dossier d'une **proposition** de la VM qui proposait d'isoler, jusqu'à un jour avant — jamais le dossier
  d'une autre isolation, levée depuis (la relecture : P proposée à 08:00, A isolée seule à 10:00 et levée à 11:00, P
  approuvée à 12:00 montre P). Sur une carte, celui de son
  signal et de sa VM ; la carte de la coupure suivie par la réassertion (DRN1), dont le signal n'est pas celui du cycle,
  prend celui de l'isolation de sa VM. `/api/to-judge` le porte aussi : la même carte partout (JUG6).
- **La ligne d'un coup d'œil** est composée par la console, pas par la watch : DOS7 aura à la composer pour Discord, ou à
  reprendre celle-ci : une question pour DOS7. Un segment par famille (F1 à F6), son état celui qui parle pour
  elle (un illisible d'abord, puis un non composé, puis une attente) ; tout lu, la phrase de son fait de tête, coupée.
- **« non composé : plafond atteint »** se lit à trois endroits : une requête KQL que son budget a tenue (`not composed:`
  de DOS5), le résumé F1 des lectures d'ARM non composées (DOS4), et un dossier d'avant DOS4 que le plafond de Q9 n'a pas
  composé (`compose: false`, DOS3), avec sa raison telle qu'écrite. Un budget **éteint** (sa variable à 0) se dit
  « not composed: off », jamais « plafond atteint ».
- **Le dépli dans la fenêtre « details »** tient d'un rafraîchissement à l'autre (toutes les 5 s) : gardé par l'id de
  la carte, comme `_jcOpen` garde celui d'une carte (la relecture).
- **« à mesurer »** : toute mesure autre que `local` se dit « to measure », sa DH gardée — DOS4 l'écrit en français,
  DOS5 en anglais.
- **Pas fait** : la capture de la carte de bree rejouée sur un jeu d'exemple, à mesurer par Jonathan (la page Glorfindel
  n'a pas de jeu d'exemple ; celui de `make console-shots` est celui de Dagorlad).

**Ce que DOS7 a fait autrement que la table** (30/11, `docs/glorfindel.md`, « Le dossier d'une isolation »).
- **Les étapes dites** : 0, 1, 2 et le réglage (`settled`, à `T + 35 min`, ou les lectures d'Azure non
  composées), le dernier mot du dossier, où ce qui attendait devient illisible avec sa raison. « 1 bis » et
  une passe de KQL seule n'ont pas de notice à elles. Un dossier critique qui attend le budget d'ARM n'a pas de
  notice d'étape 1 tant qu'il attend : sa carte le dit.
- **La clé** porte aussi le moment de composition du dossier (`compose_a`, haché) : un dossier réécrit depuis
  l'étape 0 par un second cycle du même signal est dit de nouveau, ses étapes avec lui.
- **Les faits dits** sont tous ceux écrits depuis la dernière étape dite avant elle (relecture du 30/11 : l'étape
  1 depuis l'étape 0, la 2 depuis la 1, le réglage depuis la dernière des trois), non tous les illisibles du
  dossier à chaque message : ce qu'une passe de KQL seule a écrit avant l'étape 1, ce que « 1 bis » et le KQL ont
  écrit entre 1 et 2, est dit par l'étape suivante ; une notice que le magasin a refusée n'est pas une étape
  dite, ses faits passent à la suivante. La ligne d'un coup d'œil dit, elle, tout le dossier.
- **Les mots** sont ceux de la console (DOS6), et son segment par famille : l'état qui parle pour elle, les
  illisibles d'abord (« unreadable (n of m) », « not composed: ceiling reached » ou « off », « waiting, N min »,
  sinon la phrase de son fait de tête) ; un état inconnu est `unreadable`, avec sa raison ; un code d'aucune
  famille va dans Other.
- **La composition est faite deux fois**, pour Discord ici (`glorfindel/dossier_notice.py`) et pour la console
  (DOS6, `eregion_console/dossier_view.py`), que le bot n'importe pas (D1), alignées à la main : un lot suivant
  pourra la déplacer dans un module neutre de `glorfindel/` que la console lira.
- **La limite de Discord** (2 000) est comptée en points de code : comment Discord compte un emoji est à mesurer
  au banc.
- **Le bot muet** : une notice du dossier n'est pas relayée par le webhook (elle n'est pas dans
  `RELAY_KINDS`) ; elle attend le bot, 24 h au plus, et le dossier reste sur la carte.
- **Le fil `dossier`** n'attend jamais un webhook : sa notice est mise en file (`vm_notices.deferred`) pour la
  passe de relais de la watch. L'étape 0, dite à la fin de `store_cycle`, part comme une carte.
- **`glorfindel/bot.py`** n'est pas touché : le bot poste la notice comme les autres (`_post_notices`), son rendu
  vit dans `vm_notices.bot_message`. Mutants : **9** codés, M6998–M6999 (les deux de la table),
  M8484–M8486 (les illisibles plus en tête ; un état inconnu caché ; les lignes postées brutes) et, de la
  relecture, M8527–M8530 (les faits de la seule passe de l'étape ; le dossier relayé par le webhook, le bot
  muet ; une notice refusée prise pour dite ; un budget éteint dit « ceiling reached »).

**Le rappel de Q4** (§4.3) : un lot à part, du bot, hors de cette table. L'Orchestre lui donne son
nom et sa plage.

**L'ordre** (Q8, 12/11). DOS8 d'abord, sur les données gardées : DH5 et DH6 sont faites, le reste
avant le 10/12. DOS2 et DOS3, qui ne lisent pas Azure, partent en même temps. DOS4 et DOS5 viennent
après la mesure de DH1, DH2 et DH4 (ils codent la forme mesurée, pas celle de la documentation), et
depuis le 22/11 après la forme du catalogue d'ENQ1. DOS6 et DOS7 suivent DOS3 (le fichier existe,
même en étape 0). Le code de DOS2 et des suivants vient après la 0.6.0 (la décision du 11/11,
« conception maintenant ») : la 0.6.0 est sortie, ce verrou est levé.

---

## 12. Les décisions de Jonathan (12/11, 23/11)

Les neuf questions ont été posées une à une par l'Orchestre, l'option recommandée en premier. Jonathan
les a tranchées le 12/11. Chacune garde ici sa réponse, sa raison, et ses options en bref, pour
l'histoire. Jonathan ne s'est écarté de la recommandation que sur Q5.

**Q1 — Le dossier sert-il seulement au jugement, ou certains faits deviennent-ils une garde ?** (§5)
- **Décision : le jugement seul en v1.** La garde se rejuge sur la mesure de DH5 et DH6 (l'écart entre
  l'hôte et l'invité, sur la même minute).
- **Raison.** La divergence n'est pas établie sur la même minute. L'attaque du banc (environ 50 s)
  pourrait être retenue à tort. Une garde ajoute de la latence à la contention d'une technique grave.
  Et bree est déjà en `human_only`. La mesure du même jour (§9.2) a renforcé la décision : une garde
  de corroboration par l'hôte (B, l'hôte face à l'invité) n'aurait arrêté aucun des deux cas de
  bree. DOS9 ne part pas (§5.4).
- *Les options écartées* : une garde de corroboration par l'hôte sur `ransomware-disk-write`, codée
  après la mesure quel qu'en soit le résultat (DOS9) ; une garde de contexte, qu'une sauvegarde en
  cours retienne l'isolation (déconseillée : l'heure de la sauvegarde est prévisible).

**Q2 — Pour quels cycles composer un dossier ?** (§4.6)
- **Décision : toute isolation exécutée, et toute carte qui propose `isolate_vm` ou
  `block_suspicious_ip` sans l'exécuter** (en `human_only`, par exemple).
- **Raison.** C'est sur une carte retenue que l'humain tranche, et bree est en `human_only`.
- *Les options écartées* : les seules isolations exécutées (le moins d'appels) ; toute carte d'un cycle
  du plan de données (des dossiers où ils n'aident pas).

**Q3 — Le modèle verra-t-il un jour un fait du dossier ?** (§4.4)
- **Décision : jamais en v1.** Le dossier va sur la carte, pour l'humain seul. Q3 se rejuge quand le
  dossier aura montré au banc ce qu'il apporte.
- **Raison.** Ne pas changer en même temps ce que le modèle voit et ce que l'humain lit.
- *Depuis* (22/11) : la direction de la 0.7 (ENQ1, #1040) fait du dossier une source de la base de
  connaissance de l'enquête. La réponse tient : le dossier nourrit la base, pas le message du modèle.
- *Les options écartées* : plus tard, par un lot à part (DOS10, le lot du 12/11, avec son run de bout en
  bout ; pas celui du jeton, #1601) ; jamais,
  pour de bon.

**Q4 — La boucle humaine : que faire quand les cartes d'une VM isolée restent sans réponse ?** (35 h
sur bree)
- **Un fait relevé au banc le 12/11.** En `human_only`, trois propositions de blocage d'IP sur bree,
  faites la nuit, ont été jugées Right au réveil. Mais « Approve & execute » a été refusé : la carte
  avait 5,8 h. C'est la garde FS1b (`glorfindel/approval.py:44-50`, `GLORFINDEL_APPROVAL_MAX_AGE_H`,
  2 h par défaut). Elle conseille d'acquitter, puis de laisser la détection se reproduire, ou de
  passer par la CLI. Une détection de nuit ne s'approuve donc jamais en un clic au réveil. Pour un
  brute force qui continue, ça va ; pour un signal unique, il ne reste que la CLI.
- **Décision : un rappel ciblé.** Un message Discord dans le fil de la VM isolée, 4 h après
  l'isolation puis toutes les 12 h, avec la ligne du dossier. Il s'arrête dès que la carte est
  acquittée, levée ou restaurée (§4.3). C'est un lot à part, du bot.
- **Raison (celle de la recommandation, retenue avec elle).** La VM isolée est l'état qui coûte ;
  un rappel ciblé ne noie pas le canal.
- *Les options écartées* : un récapitulatif quotidien à heure fixe (une isolation de la nuit attend
  jusqu'au matin) ; rien de neuf (le résumé du lundi et le tableau de #agents).

**Q5 — Sur Discord, comment le dossier arrive-t-il ?** (§4.3)
- **Décision : un message dans le fil de la VM à chaque étape**, et non un champ de la carte.
- **Raison.** Jonathan s'écarte ici de la recommandation : c'est plus lisible pour un dossier long,
  au prix de messages en plus. DOS7 change en conséquence (§11).
- *Les options écartées* : le champ « Dossier » de l'embed, réédité à chaque étape (la
  recommandation) ; la console seule.

**Q6 — Sur combien de jours lire la récurrence (`N`) ?** (§3.4)
- **Décision : 10 jours, par heure et par point de montage.**
- **Raison (celle de la recommandation, retenue avec elle).** C'est la fenêtre que Jonathan a lue à
  la main : plus d'une semaine de sauvegardes nocturnes, pour un coût de requête à mesurer (DH9).
- *Les options écartées* : 30 jours, toute la rétention du banc ; 7 jours.

**Q7 — Combien de temps garder un dossier ?** (§4.1)
- **Décision : 30 jours après la levée.**
- **Raison (celle de la recommandation, retenue avec elle).** C'est l'âge de la preuve de la feuille
  de route (« dernière preuve < 30 jours »), et la rétention de `Perf` au banc : au-delà, le dossier
  ne se relit plus.
- *Les options écartées* : jusqu'à la levée, comme les faits de la porte ; 90 jours, la rétention du
  journal d'activité.

**Q8 — Dans quel ordre ?** (§11)
- **Décision : la mesure sur les données gardées (DOS8) tout de suite**, en lecture seule, avec la
  session Tests, avant que `Perf` n'efface le 10/11 (vers le 10/12). DOS2 et DOS3, qui ne lisent pas
  Azure, partent en même temps. DOS4 et DOS5 viennent après la mesure. Le code de DOS2 et des
  suivants vient après la 0.6.0, selon la décision du 11/11 (« conception maintenant »).
- **Raison.** Les échantillons du 10/11 disparaissent vers le 10/12 (celle de Jonathan). Le code
  d'Azure suit la forme mesurée (celle de la recommandation, retenue avec elle). La mesure a été
  faite le jour même (§9.2).
- *Depuis* (22/11) : DOS4 et DOS5 attendent aussi la forme du catalogue d'ENQ1.
- *Les options écartées* : tout après la mesure ; tout le code d'abord.

**Q9 — Le plafond de dossiers par heure, pour toute la watch ?** (§7)
- **Décision : 6 dossiers par heure pour toute la watch.** Un dossier non composé, faute de place sous
  le plafond, le dit sur sa carte ; la carte elle-même part toujours.
- **Raison (celle de la recommandation, retenue avec elle).** Une isolation réelle est rare ; une
  rafale (une campagne d'exercices) ne se paie pas en appels, et chaque dossier non composé est dit.
- *Les options écartées* : 20 par heure ; pas de plafond.
- *Depuis* (23/11) : Jonathan en questionne le besoin. La question se repose au cadrage de DOS4
  (ci-dessous, « Les décisions du 23/11 »). **Remplacée le 24/11** (ci-dessous, « La décision du 24/11 »).

### Les décisions du 23/11

Trois points, tranchés par Jonathan le 23/11, à la lecture de DOS3 fait.

**Un blocage exécuté seul a-t-il un dossier ?** (§4.6)
- **Décision : non.** Jonathan avait demandé une exception pour une adresse interne (privée, ou du
  réseau du client), où la question « qu'est-ce que ça a coupé ? » compterait. Pour une adresse
  privée, ce cas n'arrive jamais : SEC2 ne la bloque jamais (`never_block`, `blockable_ip`, §4.6), et
  un mouvement latéral se traite en isolant la VM source. Depuis SEC2b (#1089), une adresse d'un
  réseau du client hors des plages privées n'est plus bloquée non plus : la découverte lit les VNet et
  les IP publiques du client, et les réseaux nommés s'y ajoutent (§4.6). Le code que DOS3b avait écrit
  pour l'exception ne couvrait que les plages privées : il a été retiré, sur décision de Jonathan
  (23/11), et n'a pas à revenir. La décision tient donc sans code.
- **Raison.** Un blocage est réversible ; la carte, le raisonnement et la ligne de décision (DOS2),
  puis les preuves de l'enquête, disent déjà pourquoi.
- *Quand y revenir* : la découverte garde les réseaux du client depuis SEC2b. Reste la fenêtre d'une
  liste non fiable (illisible, partielle, trop vieille : décision 4), où une adresse du client ni privée
  ni connue redevient bloquable, dit fort ; et AWS, où les CIDR des VPC ne sont pas lus. Si un blocage
  y part un jour à tort, la question du dossier se repose là.

**Une détection non attribuée a-t-elle un dossier ?**
- **Décision : oui, celui de l'étape 0** (ses faits locaux, sans appel), marqué « non attribuée » ;
  **DOS4 ne lit jamais Azure pour elle**, et le dossier le dit (« pas de lecture d'Azure, aucune VM
  attribuée »). À coder par DOS4.
- **Raison.** La VM d'ancrage n'est peut-être pas la bonne : des lectures pour rien, et des preuves qui
  tromperaient.

**Le plafond de Q9 (6 dossiers par heure)** : Jonathan en questionne le besoin. Rien ne change dans le
code ; la question se repose **au cadrage de DOS4**. La proposition de l'Orchestre, à poser alors : pas
de plafond à l'étape 0 (elle ne lit rien) ; à partir de DOS4, un budget de lectures partagé avec le
RulePoller (la détection d'abord), les vrais isolements avant les exercices, un objet critique jamais
sans dossier ; les limites de l'API Log Analytics mesurées au banc (une DH de DOS4) avant le chiffre.

### Les décisions du 24/11 (au cadrage de DOS4, puis à sa relecture)

**La borne des lectures du dossier** (§7)
- **Au cadrage : un budget partagé, la détection d'abord** (l'option recommandée). Pas de plafond à
  l'étape 0, qui ne lit rien. Un vrai isolement passe avant un exercice. Un objet critique n'est jamais
  sans dossier. Le chiffre se fixe après une mesure au banc (DH14). Le plafond fixe de 6 par heure (Q9)
  est remplacé.
- **À la relecture de DOS4 : un budget par service.** La relecture a montré qu'un compte unique laissait
  la détection affamer le dossier, et un critique attendre pour toujours en tête. Jonathan a tranché :
  deux budgets, chacun réglable, chacun comptant ses appels réels — Log Analytics pour les requêtes KQL
  de la détection, ARM pour les lectures du dossier ; plus de « la détection d'abord » entre les deux,
  puisque aucun ne prend sur l'autre. Dans le budget d'ARM, l'ordre du dossier reste le même, et « non
  composé » se dit avec une raison juste. Un budget d'ARM non nul sous une passe est relevé, et dit. La
  pression de chaque côté se dit dans le journal de la watch, une fois par épisode (DH14). Les autres
  lecteurs d'ARM de la watch ne sont pas comptés dans ce lot : une limite connue. Codé par DOS4 (§7, §11).

**La rétention d'une proposition de blocage approuvée** (§4.6) : tranchée par DOS4 sur la cellule du §11,
pas une question à Jonathan — tenue tant que le blocage est inscrit, 30 jours après le déblocage.

### Les décisions du 29/11 (à la relecture de DOS5)

**Le budget des requêtes KQL du dossier** (§7)
- **Décision : « un budget à lui ».** La règle du 24/11, **un budget par service, aucun ne prenant sur
  l'autre**, s'étend aux requêtes KQL du dossier : elles ont leur propre budget de Log Analytics
  (`GLORFINDEL_DOSSIER_LA_BUDGET_PER_MIN`), réglable et compté à part de celui de la détection. La
  détection n'attend jamais le dossier, et le dossier n'attend jamais la détection.
- **Raison.** Le premier tour de DOS5 prenait sur le budget de la détection, dans la moitié de sa minute :
  la fiche du lot l'avait dit « partagé », contre la règle du 24/11. Un budget à part dit sa propre pression
  dans le journal de la watch, et la somme des plafonds se vérifie face à la limite de l'identité (§7).
