# Orodruin — l'hôte d'où les injecteurs agissent (O1)

Celebrimbor forge les cibles, Orodruin ce qui les éprouve : une petite VM, groupe
`rg-orodruin`, d'où Annatar (puis Gothmog) injecte sur le banc. Elle ne s'arme que si son
contrat tient ; sinon les injecteurs restent passifs et ne touchent rien.

Contrat (garanties, vérifications, kill, mutants) :
[`docs/design/orodruin-contract.md`](../../docs/design/orodruin-contract.md). Code :
[`eregion_core/orodruin.py`](../../eregion_core/orodruin.py).

## Ce que ce module pose

- **État Terraform séparé** (ici, local) : un apply ou un down de Celebrimbor ou de Glorfindel
  ne touche jamais Orodruin, et inversement.
- **Identité managée** de la VM, sans secret. Trois rôles personnalisés, les seules actions que
  demandent les injecteurs — les listes sont celles d'`eregion_core/orodruin.py`, un test les
  garde identiques : lire le groupe, les VM, les NSG et les expériences, sur `rg-celebrimbor` ;
  démarrer une VM et Run Command, **sur chaque VM inscrite** (tag `eregion-target`) ; démarrer et
  annuler une expérience, sur chaque expérience (SEC5, #182). Jamais d'écriture sur le groupe
  entier : bree, jamais inscrite, reste hors d'atteinte. Plus `Log Analytics Reader` sur l'espace
  de logs du banc. Rien d'autre : le contrat tient une liste de ce que chaque portée peut porter,
  et tout autre droit le rend passif (SEC11, `docs/design/orodruin-contract.md`). Une VM inscrite plus tard : `make orodruin-lock` (son plan relu, puis confirmé) lui donne ses droits.
- **Le compte du canal derrière son pare-feu** (SEC5) : seuls les sous-réseaux d'Orodruin et de
  Imladris, anciennement H0 (points de terminaison de service) et les IP d'Orodruin, d'Imladris et de l'opérateur y entrent.
  Appliquer `infra/glorfindel-host` d'abord (le point de terminaison d'Imladris), puis ce module.
- **Le canal journalisé** (SEC-G, #848 ; audit du 13/11, V-39) : un réglage de diagnostic du service de
  blobs du compte (`channel_blobs`) envoie chaque lecture, écriture et suppression (`StorageRead`,
  `StorageWrite`, `StorageDelete` : qui, quand, d'où, quel blob) vers le workspace du banc
  (`bench_workspace`), table `StorageBlobLogs`. Ce workspace, parce qu'aucune identité que ce module ou
  celui d'Imladris admet au canal ne peut l'effacer ni en purger les lignes : Orodruin et la watch
  hébergée n'y ont que `Log Analytics Reader`, et aucun droit sur le réglage, posé dans le groupe
  d'Orodruin. L'opérateur, propriétaire de l'abonnement, le peut : ce journal ne le garde pas de lui-même.
  Il vit avec le banc (`celebrimbor-down` l'emporte). Le pare-feu du compte (Deny) ne retient pas ces
  journaux : Azure Monitor les émet hors du plan de données. **Le prix** : l'ingestion des lignes — la
  watch lit le battement et les fenêtres chaque minute, quelques milliers de lignes par jour, à mesurer
  au banc (`StorageBlobLogs | summarize count() by bin(TimeGenerated, 1d)`). Posé au prochain
  `make orodruin-lock` (son plan relu : une création, `azurerm_monitor_diagnostic_setting.channel_blobs`).
  Test : `infra/orodruin/tests/channel_journal.tftest.hcl`.
- **Sortie fermée** hors périmètre : API de contrôle d'Azure, Entra ID, API du modèle
  (`160.79.104.0/23`), DNS et IMDS ; le reste d'Internet refusé. Pas de peering avec le banc :
  Run Command passe par l'API de contrôle.
- **Entrée** : SSH depuis ton IP seulement — une adresse IPv4 publique, en `/32` (SEC-G, audit du 13/11,
  V-40) : `OPERATOR_CIDR=<ton IP>/32`, ou, sans lui, la réponse d'un service tiers (`api.ipify.org`), dite
  et vérifiée par `scripts/operator_cidr.py` avant tout plan. Une plage (`0.0.0.0/1`, `/24`), une IPv6, une
  adresse privée, partagée ou réservée est refusée, par le Makefile puis par la validation
  d'`operator_cidr` : la même adresse entre aussi au pare-feu du canal, qui ne prend que l'IPv4.
- Pas de tag `eregion-target` : Orodruin n'est pas une cible.
- **La lecture de Microsoft Graph** (IDI1, #546), désactivée par défaut : `graph_read_enabled = true`
  donne à l'identité d'Orodruin les rôles d'application `Application.Read.All` et
  `RoleManagement.Read.Directory` de Graph, et rien d'autre — la garde d'une identité d'Entra ID
  (`eregion_core/inscription.py`) lit l'application, son principal, ses permissions et ses rôles
  d'annuaire (une identité privilégiée n'est jamais inscrite). Le contrat relit son jeton Graph : un
  autre droit, ou un rôle d'annuaire (`wids`, mesuré le 05/11 : IDI1s, #559), et il est passif, le droit
  déclaré ou non. Tant qu'il n'est pas **déclaré** (`EREGION_TENANT_ID` dans `orodruin.env`), tout rôle
  Graph le rend passif, et un jeton Graph introuvable est seulement dit. L'apply demande un `az login` Administrateur des rôles privilégiés (ou général). Trois
  sorties pour `orodruin.env` : `tenant_id`, `operator_object_id`, `protected_identities` (sans
  l'opérateur, la garde refuse toute identité). Les gestes, dans l'ordre : `docs/operations.md`,
  « L'identité de test du banc (IDI1) ». Test : `infra/orodruin/tests/graph_read.tftest.hcl`.
- **Le canal des fenêtres d'exercice** : un conteneur `exercises` (compte `storodruin…`, sans clé
  partagée). Orodruin y écrit, le Glorfindel hébergé le lit (`watch_principal_id`, lu dans l'état
  de `infra/glorfindel-host` ; cet état illisible sur le poste, `orodruin-plan`, `-up` et `-lock`
  refusent : le plan retirerait à la watch l'accès au canal — `NO_WATCH=1` pour un Orodruin sans
  Glorfindel hébergé, SEC7). Dans `orodruin.env` : `EREGION_EXERCISE_CHANNEL` (`terraform output
  channel_url`) et `EREGION_CHANNEL_SCOPE` (`channel_scope`). Dans le `host.env` de Glorfindel :
  `EREGION_EXERCISE_CHANNEL`. L'opérateur (qui applique ce module) y écrit aussi, pour que
  `orodruin-kill` ferme les fenêtres restées ouvertes (`channel_operator`, M-1).
- **Le canal retour** (#159) : un conteneur `watch` dans le même compte. Le Glorfindel hébergé y
  écrit son battement de cœur et ses détections des VM d'une fenêtre ouverte ou en grâce ;
  Orodruin le lit, et le contrat refuse tout rôle d'écriture d'Orodruin à cette portée. Dans
  `orodruin.env` : `EREGION_WATCH_CHANNEL` (`watch_channel_url`) et `EREGION_WATCH_CHANNEL_SCOPE`
  (`watch_channel_scope`). Dans le `host.env` de Glorfindel : `EREGION_WATCH_CHANNEL`. Canal
  coupé → le run écrit `detection: unknown`, jamais `missed` (`docs/design/orodruin-contract.md`).
  Le battement et chaque détection sont signés par la clé de la watch (SEC19, SEC21) ; un run ne
  compte une détection que vérifiée avec `EREGION_WATCH_KEY` d'`orodruin.env`, la clé déjà épinglée
  pour le battement — aucune épingle de plus. Une détection refusée (non signée, d'une autre clé,
  altérée, recopiée) est dite dans la sortie du run, dans `runs/orodruin/audit.jsonl`
  (`detection_refused`) et dans le rapport ; le run est `unknown`. Le battement liste aussi ce
  qu'il couvre (SEC21b) : une détection couverte absente du canal est dite de même
  (`detection_missing`), et le run est `unknown`, jamais `missed`. **Le passage** : la release
  publiée, le CD d'Imladris la déploie d'abord ; puis Orodruin (OI3, ou `make orodruin-push REF=<tag>`).
  Dans l'autre ordre, les runs d'Orodruin restent `unknown` (« unsigned … update Glorfindel », ou
  « the heartbeat does not say which detections it covers ») tant que la watch n'est pas à jour
  (`docs/design/watch-key.md`, « Les détections signées », « Ce que le battement couvre »).
- **Le démarrage planifié du drill, et l'extinction de 23:00 UTC** (DRL1c, #613 ;
  `drill_autostart.tf`, `drill_autostart.json` ; `docs/design/drill-banc.md` §5.1, §14). Orodruin est
  désallouée entre les sessions, et un minuteur ne part pas d'une VM éteinte :
  - **une Logic App** (Consumption, `logic-orodruin-drill`) la démarre chaque jour armé à
    `drill_autostart_at` (`tue 18:40` UTC par défaut : le `schedule` du drill moins 20 min ;
    `tue,fri 18:40` pour un armement `DAYS=tue,fri AT=19:00`, DRL2b, posé dans le `.tfvars`). Elle est **déployée
    `Disabled`** par un modèle ARM qui porte l'état lui-même : Terraform ne suit que le déploiement,
    jamais l'état de la Logic App. Seul `make orodruin-drill-arm` l'active ; `-disarm` et le kill la
    désactivent. **Un apply ne l'active jamais** ; s'il la redéploie (une heure, des jours, un nom changés), il la
    remet `Disabled` (à mesurer, §6.2) : réarmer. `make orodruin-drill-check` le dit (« armed but scheduled
    start disabled: re-arm », DRL1e). Le plan d'une heure changée met à jour le déploiement sur
    place, et peut annoncer le remplacement de l'attribution du rôle : son `principal_id` vient de la sortie
    du déploiement, connue seulement après l'apply. L'identité de la Logic App ne change pas (à mesurer) :
    ce remplacement n'est pas une alarme. Pourquoi pas `azurerm_logic_app_workflow` : son déclencheur et son action
    réécrivent le workflow sans son état (le §14 de la conception) ;
  - **son identité** est la sienne, managée, et ne peut qu'une chose : un rôle d'une seule action,
    `Microsoft.Compute/virtualMachines/start/action`, défini et assignable dans `rg-orodruin`, attribué à
    la portée de `vm-orodruin` seule. L'identité d'Orodruin ne gagne rien, et le contrat ne change pas ;
  - **l'extinction quotidienne**, le planning DevTest de la VM : chaque jour à 23:00 UTC, drill ou non,
    elle désalloue Orodruin (une session plus tardive est coupée : `make orodruin-start` la rallume).
    **Finir ou nettoyer avant 23:00 UTC** (minuit à Paris en hiver, 1 h en été) : un run coupé au milieu
    peut laisser un échauffement ou un nettoyage inachevé sur sa cible, et rien n'alerte. Pour le drill,
    l'armement le garde (DRL1e, §16 de la conception) : refus si l'extinction tombe entre le réveil et
    l'heure du drill plus son `max_run_s`, avertissement si elle ne tombe qu'avant le plafond du service
    (`RuntimeMaxSec`, puis `TimeoutStopSec` : 3 720 s). Le drill livré, 19:00 + 30 min, passe sans rien
    dire ;
  - **la sortie `drill_autostart_id`**, l'id de la Logic App, que lisent `orodruin-drill-check`, `-arm`,
    `-disarm` et le kill (`drill_ops.py autostart-id`). Avant l'apply : « no scheduled start », et
    l'armement refuse (« apply first »).

  **Le geste** (Jonathan) : `make orodruin-plan`, le plan relu — quatre créations
  (`azurerm_resource_group_template_deployment.drill_autostart`, `azurerm_role_definition.drill_autostart`,
  `azurerm_role_assignment.drill_autostart`, `azurerm_dev_test_global_vm_shutdown_schedule.host`), rien de
  changé ni de détruit —, puis `make orodruin-lock`. Puis la mesure du §6.2, point 2 : la Logic App
  allume Orodruin avec le seul `start/action` (ou il lui faut `virtualMachines/read`) ; son identité ne
  peut rien d'autre ; l'extinction désalloue ; un `make orodruin-lock` après une désactivation ne la
  réactive pas. Test : `infra/orodruin/tests/drill_autostart.tftest.hcl`,
  `tests/unit/test_drill_autostart.py`.
- **Qui écrit le canal retour** (WC1, #523) : par défaut la watch d'Imladris seule, comme avant. Sans Imladris,
  la watch d'un poste ou d'une équipe : `WATCH_PRINCIPALS=<id>[,<id>…]` (la variable
  `watch_principal_ids`), voir ci-dessous.

## Sans Imladris : la watch d'un poste ou d'une équipe (WC1)

Une watch qui tourne sur ton poste (`make glorfindel-start`, `make profile-discover`) ou pour une
équipe (`make team-start`) publie son battement signé et ses détections sur le canal retour par le
même chemin qu'Imladris (`eregion_core/watch_channel.py`), sous **son** principal de service
(`GLORFINDEL_AZURE_CLIENT_*`, jamais `ANNATAR_AZURE_CLIENT_*`). Il lui faut deux droits, et rien
d'autre : lire `exercises` (les fenêtres) et écrire `watch`.

- **L'identité** : l'*object id* du principal de service de la watch (l'application d'entreprise),
  pas son *client id* : `az ad sp show --id <GLORFINDEL_AZURE_CLIENT_ID> --query id -o tsv`. C'est
  toi qui la nommes : Terraform ne connaît pas l'identité d'Annatar, il donne le droit à celle que
  tu lui donnes. Le plan refuse seulement l'identité d'Orodruin et la tienne (celle qui applique).
- **Le plan** : `make orodruin-plan WATCH_PRINCIPALS=<object id> NO_WATCH=1`. `NO_WATCH=1` dit
  qu'il n'y a pas de Glorfindel hébergé (SEC7). Avec Imladris, sa watch ne garde le canal que si son
  identité est dans la liste (`terraform -chdir=infra/glorfindel-host output principal_id`) ;
  sinon le Makefile refuse, sauf `NO_WATCH=1`.
- **Chaque apply redonne la liste** : à chaque `orodruin-up` et `orodruin-lock` (une VM inscrite
  plus tard, la sortie refermée), la même `WATCH_PRINCIPALS`, et `NO_WATCH=1` sans Imladris. Sans elles,
  le plan retire ses droits à la watch du poste.
- **Ce que le Makefile vérifie** : `WATCH_PRINCIPALS` se donne sur la ligne de commande (jamais de
  l'environnement), des GUID séparés par des virgules, sans espace, aucun deux fois ; jamais
  développée par make. Le plan refuse aussi ce qui n'est pas un GUID, une identité nommée deux fois,
  et l'identité d'Orodruin (un injecteur n'écrit jamais ce que dit la watch).
- **Le réseau** : le pare-feu du compte admet déjà l'IP de l'opérateur (l'arrêt d'urgence). Une
  watch sur ton poste passe par là ; ton IP a changé depuis le dernier apply, elle n'atteint plus le
  canal, et les runs sont refusés (aucun battement frais). Une watch sur un autre hôte n'y entre pas.
- **Sur le poste de la watch** : `EREGION_WATCH_CHANNEL` (`terraform output watch_channel_url`) et
  `EREGION_EXERCISE_CHANNEL` (`channel_url`) dans ton environnement, ou dans le `team.env` de
  l'équipe.
- **Sur Orodruin** : la clé de cette watch épinglée dans `orodruin.env`, `EREGION_WATCH_KEY`
  (`make watch-key` sur son poste), puis `make orodruin-push`. Un battement d'une autre clé, celui
  d'Imladris compris, reste refusé (SEC19).
- **Une watch à la fois** : le battement est un seul blob (`heartbeat.json`). Deux watches qui
  publient en même temps l'écrasent tour à tour, et la garde refuse celle dont la clé n'est pas
  épinglée. Plusieurs identités servent à passer de l'une à l'autre, pas à les faire tourner ensemble.
- **Les détections sont signées** (SEC21) : par la clé de la watch, comme son battement. Un run ne
  compte une détection pour « vu » que vérifiée avec la clé épinglée dans `orodruin.env`, pour ce run
  et ce signal ; et il ne conclut à un « missed » que sur un battement de fin d'attente qu'elle a
  signé. Une identité listée dont la clé n'est pas épinglée ne fausse donc pas la mesure : ce qu'elle
  écrit est refusé, dit, et le run est `unknown`. Ce qui reste ouvert : une détection retirée du
  canal (`docs/design/watch-key.md`, « Ce que cela prouve, et ce que non »).

Tests : `infra/orodruin/tests/watch_writers.tftest.hcl` (`terraform test`, fournisseur mocké),
`tests/unit/test_makefile_bench.py`, `tests/unit/test_watch_key.py`. Mesure au banc : un run depuis
Orodruin, la watch sur le poste, à faire avec Jonathan.

## Déroulé (avec Jonathan — c'est lui qui lance les apply)

```bash
# 0. Lecture seule : quota de la famille, SKU, prix → vm_size (repli : D2als_v6)
make orodruin-plan                 # relire le plan : il est calculé sortie FERMÉE (egress_locked=true),
                                   # celui du 2e apply, pas celui du 1er
make orodruin-up                   # 1er apply, il OUVRE la sortie (egress_locked=false), le temps que la VM
                                   # installe Docker : son plan est montré, relu, confirmé (jamais YES=1 ici :
                                   # le plan relu au-dessus n'est pas celui qu'il applique)
make orodruin-fingerprint          # l'empreinte de sa clé d'hôte, lue sur la VM par Azure (Run Command) :
                                   # export ORO_SSH_FINGERPRINT=SHA256:… dans ton environnement (V-32)
make orodruin-ssh                  # attendre ~/.orodruin-ready, puis exit
make orodruin-lock                 # 2e apply, il REFERME la sortie : son plan montré, relu, confirmé
                                   # sans Imladris (WC1) : à chaque -up et -lock, la même WATCH_PRINCIPALS=<id> NO_WATCH=1,
                                   # sinon le plan retire ses droits à la watch du poste
cp infra/orodruin/orodruin.env.example infra/orodruin/orodruin.env   # abonnement, plafond
make orodruin-push                 # l'image d'Annatar publiée (CI3) : digest, signature et provenance vérifiés ici, archive tirée des blobs du registre (OI1) | ssh docker load ; + orodruin.env
                                   # REF=<tag|commit> (défaut : la plus haute release dont l'image publiée est
                                   # vérifiée, SEC-C — jamais un tag local cru sur son nom) ; jamais sous le
                                   # plancher (plus bas) ; ROLLBACK=1, avec REF : le retour arrière demandé
                                   # make orodruin-push-dev : construite ici, non vérifiée (développement)
make orodruin-check                # le contrat lu depuis la VM : armed ou passive ; avant lui, l'image en
                                   # service et la dernière release (plus ancienne : un avertissement, OI3)
```

**SSH : la clé d'hôte épinglée (V-32, SEC14).** Chaque commande du poste vers Orodruin
(`orodruin-push`, `-check`, `-ssh`, `-exercise`, `-campaign-*`, `gothmog-*`) passe d'abord par
`orodruin-known` (`infra/glorfindel-host/known_host.sh`, comme Imladris) : un `known_hosts` dédié,
`ORO_KNOWN_HOSTS` (défaut `~/.eregion/orodruin_known_hosts`, mode 600), écrit à partir de la clé que
présente la VM seulement si elle a l'empreinte `ORO_SSH_FINGERPRINT` ; ssh et scp n'acceptent ensuite
que ce fichier (`StrictHostKeyChecking=yes`, `ssh-ed25519`). **Sans l'empreinte, rien ne part** :
jamais `accept-new` pour ce qui fait agir Orodruin, ni pour y porter `orodruin.env` ou les noms tapés.
L'empreinte se lit par le plan de contrôle d'Azure, jamais par le SSH qu'elle vérifie :
`make orodruin-fingerprint` (ton `az login`, Run Command : `ssh-keygen -lf
/etc/ssh/ssh_host_ed25519_key.pub` sur la VM) affiche la ligne `export` à poser. Une VM reconstruite
a une autre clé : la relire, la poser, retirer `~/.eregion/orodruin_known_hosts`. Depuis IR1cj, ce fichier
ne tient que la clé épinglée : une autre clé ou une ligne `@` à côté, et `orodruin-known` le refuse
(« Remove … ») — même quand la VM reconstruite a changé d'adresse, où il était avant complété ; le retirer
suffit, le suivant n'écrit que la nouvelle clé. **À mesurer sur
Azure réel, avec Jonathan** : la sortie de Run Command telle que la cible la lit (écrite et testée
contre une réponse simulée seulement).

**Les conteneurs durcis (V-34, SEC14).** Chaque `docker run` d'un injecteur sur Orodruin tourne comme
le compose : racine en lecture seule, `/tmp` en tmpfs, aucune capacité, aucun gain de privilège
(`ORO_HARDEN`). Les runs d'Annatar (`ORO_RUN`, `ORO_RUN_REQUEST`, `BENCH_ORO_RUN`) et le service du
drill de la semaine, qui ne joue que des runs d'Annatar, portent en plus `ORO_EXEC_HOME`
(`--tmpfs /stratus-home:exec`, R2BZ) : le seul tmpfs exécutable, où l'adaptateur de la bibliothèque du
plan de contrôle bâtit le `HOME` du run ; `/tmp` reste sans exec. Le contrat, Gothmog et les lectures
du drill ne le reçoivent pas. Le service du drill reprend ces options à l'identique, et un test les relit
dans le `Makefile` (DRL1d, `tests/unit/test_drill_ops.py`). Chaque injecteur n'écrit que dans son
répertoire de `~/runs` (SEC18, N-05) : Annatar dans `~/runs/annatar`, Gothmog dans `~/runs/gothmog`,
l'un et l'autre dans `~/runs/orodruin` (le journal avant chaque appel, le verrou « un run à la fois »,
les statuts des demandes) ; le lanceur d'une demande monte les trois, puisqu'il lance les deux. Aucun ne
monte `~/runs` entier : seule la migration de l'ancienne disposition le fait, une fois, à
`make orodruin-push` (`ORO_MIGRATE`, `eregion_core/runs_layout.py`).

Un run se lance ensuite depuis la VM (`make orodruin-ssh`, puis `docker run … annatar run …`) :
le moteur relit le contrat au démarrage, journalise chaque appel dans `~/runs/orodruin/audit.jsonl`
avant de l'exécuter, et s'arrête au plafond déclaré.

Entre les sessions : `make orodruin-stop` (désalloue), `make orodruin-start`.

**À jour au démarrage (OI3, #522).** Après une publication, `make orodruin-start` suffit : une fois
la VM démarrée et qu'elle répond en SSH, il lit l'image en service (docker qui répond, le tag
`eregion-annatar:orodruin` et le commit de son étiquette, `~/.eregion-image`, en lecture seule, par la
clé d'hôte épinglée) et la compare, sur le poste, à la dernière release (le plus haut tag `v*` par
ordre de version, puis par commit dans l'histoire de git). Un marqueur vérifié dont le tag dit un
autre commit est illisible : la release est poussée.

```bash
make orodruin-start                # plus ancienne, absente ou illisible : il le dit, puis make orodruin-push
                                   # REF=<la dernière release> (vérifiée, run de contrôle compris) ;
                                   # égale : rien, en une ligne ; plus récente (un commit de main poussé à
                                   # la main, orodruin-push-dev) : gardée, et la commande pour revenir est dite
make orodruin-start NO_UPDATE=1    # démarrée sans rien lire ni changer
make orodruin-start REF=v0.5.4     # une autre release visée que la dernière
make orodruin-update [REF=…]       # la même mise à jour, la VM déjà démarrée
```

Une erreur (la VM qui ne répond pas en 2 min, docker qui ne répond pas sur Orodruin, la lecture, une
`REF` hors d'`origin/main`, le push, sa vérification, son run de contrôle) : un code non nul, la cause
dite, rien d'armé, et la VM reste démarrée (c'est dit : `make orodruin-stop` pour l'éteindre). `REF`
et `NO_UPDATE` se donnent sur la ligne de commande (`NO_UPDATE=1`, ou rien), validés avant tout,
jamais développés par make ; avant `az vm start` aussi, `ORO_SSH_FINGERPRINT` (sauf `NO_UPDATE=1`) et
`ORO_CHECK_TIMEOUT`. `make -n orodruin-start` montre ses lignes et n'en lance aucune. Rien ne change au réseau
d'Orodruin ni à son contrat : la mise à jour est le même `orodruin-push`, depuis le poste. Le détail :
`docs/design/orodruin-contract.md`, « L'image des injecteurs », « À jour au démarrage ».

**Le plancher, le retour arrière (SEC-C, #635 ; audit du 06/11, V-24).** `make orodruin-push REF=` et
`make orodruin-update REF=` acceptaient une release plus ancienne que celle en service : un `REF` nommé
passait. Maintenant, une release plus ancienne que la plus haute déjà poussée et vérifiée est refusée,
avant que rien ne parte (« … est plus ancienne que …, … : jamais de retour arrière sans qu'on le demande
— make orodruin-push REF=… ROLLBACK=1 »). Le plancher a deux marques, la plus haute l'emporte :
- **l'image en service sur Orodruin** : son `~/.eregion-image` (« commit digest »), lu d'abord par la
  clé d'hôte épinglée, comme OI3 le lit. Une image de développement (`dev …`), un marqueur illisible
  ou dont le tag dit un autre commit ne marquent rien. L'image en service illisible (docker qui ne
  répond pas, ssh) : rien ne part ;
- **la mémoire de ce poste**, `~/.eregion/orodruin_floor.json` (`{"tag", "commit"}`, hors du dépôt,
  `EREGION_ORODRUIN_FLOOR` pour un autre chemin) : relevée à chaque poussée réussie, à la plus haute
  version poussée et vérifiée depuis ce poste, jamais baissée — ni par un retour arrière, ni par une
  référence sans version (un commit sans tag). Elle tient encore quand Orodruin a été reconstruit (plus
  d'image, plus de marqueur). Illisible : refusé, jamais pris pour « aucun plancher » (la réparer, ou la
  retirer).

« Plus ancienne » se lit par la version (`vX.Y.Z`), puis par le commit dans l'histoire de git (le commit
de la release, ancêtre de celui de la marque) ; un commit que ce poste ne connaît pas ne se place pas,
et n'est jamais pris pour « pas plus ancien » : `git fetch origin`, ou `ROLLBACK=1`.

```bash
make orodruin-push REF=v0.5.9 ROLLBACK=1      # le retour arrière demandé : dit (« ↩ retour arrière demandé
                                              # (ROLLBACK=1) : … »), vérifié comme toute release ; le
                                              # plancher du poste ne baisse pas
make orodruin-update REF=v0.5.9 ROLLBACK=1    # de même, l'image en service plus récente remplacée
make orodruin-start REF=v0.5.9 ROLLBACK=1     # de même, au démarrage
```

`ROLLBACK` se donne sur la ligne de commande, avec `REF` (`ROLLBACK=1`, ou rien), validé avant tout,
jamais développé par make ; une variable `ROLLBACK` de l'environnement est refusée. Sans `REF`, la
release prise est la plus haute dont l'image publiée est vérifiée (son tag sur `origin/main`, son image
signée et attestée par le workflow de publication) : une release plus haute dont l'image manque ou n'est
pas signée est écartée, et c'est dit (« ⚠ v… écartée : … ») ; le registre ou sigstore muets arrêtent tout
(rien n'est prouvé). `make orodruin-check` le lit de même, en avertissement. Ce que le plancher ne voit
pas : un autre poste qui a poussé une release plus haute sur un Orodruin reconstruit depuis (sa mémoire
est la sienne).

**Urgence** : `make orodruin-kill` — depuis ton `az login`, quel que soit son abonnement
courant. Le kill révoque toutes les attributions de rôle de l'identité **sur l'abonnement du
contrat** (`AZURE_SUBSCRIPTION_ID` d'`orodruin.env`). Il **demande l'annulation** des expériences
de chaos en cours sur le banc (« cancellation requested » : la demande, pas l'arrêt), désalloue la VM
(il redemande la désallocation, sans relire la VM ni attendre qu'elle s'arrête) et ferme les fenêtres d'exercice encore ouvertes. Enfin, il dit ce qui reste en vol : Run Command
déjà parti, nettoyage atomic à rejouer, VM qu'une panne peut laisser arrêtée. Il sort en 1 si une
étape a échoué.
- `DRY_RUN=1` montre les commandes.
- Il tente l'annulation de **chaque** expérience valide qu'il a lue (KIL1) : celles du groupe du
  banc dont une exécution lue est en cours, ou dont il n'a pas lu toutes les exécutions. Une
  expérience hors du groupe listé, ou sans `id`, n'est jamais appelée. Un `az` en échec, une page
  illisible, hors de sa collection ou déjà lue n'arrêtent jamais les suivantes. Un POST accepté se
  dit « cancellation requested » ; « cancelled » seulement quand la relecture montre les exécutions
  terminées. Puis l'étape échoue en nommant chaque expérience qu'il n'a pas pu couper, ou dont
  les exécutions n'ont pu être lues en entier, avant ou après l'annulation, avec ses causes
  (`docs/design/orodruin-contract.md`). Une annulation acceptée dont l'exécution tourne encore est
  dite en vol, sans faire échouer l'étape : vérifier sur la console ou relancer le kill.
- **L'inventaire lui-même illisible** (la liste des expériences du groupe, sa première page en
  échec ou mal formée) fait aussi échouer l'étape `cancel` : jamais « no chaos experiment running »
  sans l'avoir lu en entier. Ce que les pages lues ont donné est annulé d'abord.
- **Ses listes ont une fin** (KIL2) : 20 pages au plus par liste (`MAX_PAGES`), au-delà la liste
  n'est pas lue en entier ; un `nextLink` avec un fragment (`#…`) n'est jamais suivi ; une même page
  sous une autre forme (casse, ordre des paramètres, encodage) est une page déjà lue. Une exécution
  sans statut lisible compte comme non lue : son expérience est annulée quand même, l'étape échoue.
- **Chaque `az` lancé par le kill a un délai** (KIL2) : 120 s (`AZ_TIMEOUT_S`). Un `az` muet est
  arrêté, lui et ce qu'il a lancé, et son étape échoue en le disant (« no answer within 120 s:
  stopped ») ; les étapes suivantes partent quand même. Cela vaut pour les appels directs du kill ;
  l'`az` qu'`AzureCliCredential` lance pour lire le canal a son propre délai, hors de ce groupe.
- **Chaque étape a un budget** (KIL3) : 600 s (`STEP_BUDGET_S`), distinct des 120 s d'un `az`.
  Vérifient d'abord ce qui leur reste : chaque `az` du kill (étapes, révocation de Stratus, drill), qui
  n'attend jamais plus, et les deux requêtes du canal de l'étape `close` ; les requêtes du canal du
  drill (permis, pulsation) ne le vérifient pas. Au-delà, l'étape échoue par sa propre erreur (« past
  its budget of 600 s (STEP_BUDGET_S): stopped, not done whole », suivie de sa cause bornée quand
  l'étape a échoué en disant ce qui reste), même si elle notait ses échecs pour continuer
  (l'annulation), et le kill passe à la suivante. Le budget est coopératif : une requête du canal
  déjà partie va à son terme (son délai de 15 s borne chaque attente, pas la requête entière).
- **Un `^C` arrête tout** (KIL3, décision du 04/12) : l'`az` en cours est arrêté, lui et son groupe
  de processus, puis le kill lui-même ; les étapes restantes ne partent pas. Le kill dit d'abord les
  lignes en vol et les échecs déjà recueillis (« !! revoke: … »), puis, borné : « !! kill INTERRUPTED
  (^C) during <étape>: [the running az and its group stopped; ]not done: <étapes>[; failed before the
  ^C, not done either: <étapes>] — relaunch it: make orodruin-kill (or this same kill.py command) »
  (l'`az` arrêté n'est dit que si un `az` tournait), et sort en 130. Relancer le kill : chaque étape relit l'état
  (attributions, expériences, VM, fenêtres) avant d'agir.
- **Rien d'une réponse n'est recopié** (KIL2) : ni le stderr d'un `az` (son verbe, son code de
  sortie, le code d'erreur Azure qu'il nomme s'il est connu, à défaut la raison HTTP d'un `az rest`), ni
  le texte d'une erreur inattendue (son type seul), ni un nom d'expérience ou de cible qui pourrait
  porter un identifiant (son rang dans la liste, ou « a target »), ni un statut inconnu, ni le jeton
  d'une page suivante ou les ids d'attributions (leur nombre ; un id qui n'a pas la forme ARM — une
  portée, racine `/providers/…` comprise, puis `/providers/Microsoft.Authorization/roleAssignments/`
  et un GUID (KIL3) — n'est ni passé à `--ids` ni recopié : son rang dans la liste de **son**
  abonnement, dix rangs au plus sur la ligne, et l'étape échoue). Les rangs sont ceux de la liste lue
  avant la suppression ; la relecture qui suit ne fait que compter. Des portées réelles mais rares
  sont refusées aussi (une ressource d'extension posée sur l'abonnement, un nom de plus de 90
  caractères) : refus bruyant, kill INCOMPLETE, du côté sûr — l'attribution se supprime à la main. Les champs d'une fenêtre du canal
  (`run_id`, injecteur, expérience, cibles), qu'un injecteur écrit, sont bornés de même : jamais un
  caractère de contrôle dans le terminal. Un blob du canal refusé est dit par son nom s'il est court
  et simple, sinon par son rang (« #3 of the listing ») ; une erreur du canal par son statut HTTP
  (KIL3). Une erreur d'`az` se lit par sa forme : sans ligne « ERROR: », rien ; le corps d'un
  `az rest` décodé en entier jusqu'à sa parenthèse fermante, ou pas de code (la raison HTTP gardée).
- **Une ligne qui lève ne retient aucun `az`** (KIL2) : avant le POST d'une expérience, seules
  les traces de commande la nomment (le GET de ses exécutions, le POST lui-même, écrites avant leur
  appel) ; ses lignes « en vol » sont **notées** juste après son POST et **écrites** à la fin du
  kill, sa confirmation après **toutes** les annulations. Un id d'expérience refusé est noté quand son
  entrée est traitée. Une sortie standard fermée (une écriture qui lève) ne retient aucun appel,
  révocation comprise. Une sortie bloquée (un tube plein que personne ne lit) non plus (KIL3) : les
  lignes passent par un fil d'écriture par flux, et une sortie standard pleine ne retient jamais la
  sortie d'erreur ; les lignes perdues (2000 en file au plus par flux) sont comptées et ce compte dit
  sur la sortie d'erreur ; le kill va au bout, attend 5 s (`DRAIN_S`) qu'elles partent, puis sort
  quand même. L'aide (principal ou VM vide, code 2) arrive même vers un tube ou un fichier.
- `PRINCIPAL=`, `VM_ID=`, `SUBSCRIPTION=`, `CHANNEL=` servent si l'état Terraform ou
  `orodruin.env` est illisible.
- Pour fermer les fenêtres, l'opérateur écrit sur le conteneur `exercises` (`channel_operator`,
  posé par `make orodruin-lock`).
- Le kill lit **tout** le canal, page après page (SEC-A1b) : jamais les 200 premières fenêtres
  d'un tirage de la watch. Une liste qu'il ne lit pas en entier (plus de `KILL_MAX_BLOBS`, 100 000
  noms) ou une fenêtre qu'il ne peut télécharger font échouer l'étape `close` : jamais « no
  exercise window open » sans les avoir toutes vues. Il dit ce qu'il a lu et laissé (SEC-A1c) :
  combien de blobs le canal liste, combien de fenêtres il a téléchargées et combien les bornes de
  la watch en croient (pas son registre), et combien il en a laissé, par raison — trop vieux pour
  porter une fenêtre ouverte, pas nommé comme une fenêtre, au-delà de `WINDOW_BYTES`, illisible,
  hors de la forme d'une fenêtre. S'il en a laissé un pour une autre raison que son âge, il dit
  « no exercise window open among the windows read », avec leur nombre et ce qu'il en sait. Un
  blob pas nommé comme une fenêtre : jamais cru par la watch, aucun fermé. Un blob nommé comme une
  fenêtre mais trop gros, illisible ou hors forme peut être la réécriture d'une fenêtre que la
  watch a déjà tirée : son tirage refuse la réécriture et garde sa première copie, ouverte. L'arrêt
  dit donc qu'il ne l'a pas lu, n'en a fermé aucun, et qu'une copie tirée avant par la watch reste
  ouverte jusqu'à son expiration, au plus 2 h après son ouverture, plus 15 min ; il le dit aussi à
  côté des fenêtres qu'il ferme. Il ne télécharge
  pas un blob créé il y a plus de 2 h 20 (`MAX_DURATION_S` + `FUTURE_SKEW_S` + 15 min de marge) :
  la watch ne croit une fenêtre tirée que si elle commence à moins de 5 min de la création de son
  blob, et une fenêtre dure 2 h au plus — un tel blob ne porte aucune fenêtre ouverte. **Un blob
  disparu entre la liste et son téléchargement (404)** — effacé par la rétention ou par un écrivain —
  fait échouer l'étape, fermé : relance le kill. Mis à jour sur Orodruin par sa mise à jour (OI3),
  après la release.

**Le drill de la semaine** (DRL1a, `docs/design/drill-banc.md`). Trois pas de plus au kill, par
ton `az login`, dans cet ordre : `revoke`, puis le démarrage planifié du drill désactivé (la Logic App
de DRL1c ; absente, « no scheduled start » ; illisible, une erreur), puis son permis supprimé du canal,
puis `cancel`, `stop`, `close`, et enfin son pouls écrit `disarmed (killed)`. Un pas en échec n'arrête
pas les suivants, et le kill sort en 1. Sa dernière ligne dit ce que ces pas ont fait (« drill:
scheduled start disabled, permit removed; refused until re-armed » quand ils l'ont fait). **Sans
canal** (`CHANNEL=` vide, l'état et `orodruin.env` illisibles), la fermeture des fenêtres, le permis et
le pouls ne se font pas : le kill sort en 1 — comme avant DRL1 pour les fenêtres. `AUTOSTART=<id>`
donne le démarrage planifié quand l'état Terraform est illisible.

Les cibles du drill, depuis ton poste, par la clé d'hôte épinglée (`ORO_SSH_FINGERPRINT`) et ton
`az login` (`infra/orodruin/drill_ops.py`) :

```bash
make orodruin-drill-check [DRILL=banc-hebdo TARGETS=vm-celebrimbor-gondolin] [DAYS=tue,fri AT=19:00]   # à blanc : rien n'est écrit
make orodruin-drill-arm DRILL=banc-hebdo TARGETS=vm-celebrimbor-gondolin [DAYS=tue,fri AT=19:00]       # Jonathan seul, jamais TARGETS=all
make orodruin-drill-disarm                                      # chacun de ses pas dit ; ne lit ni DRILL ni TARGETS
```

**Le rythme** (DRL2b, `docs/design/drill-rythme.md`) : `DAYS` et `AT` vont ensemble, sur la ligne de
commande seulement (jamais de l'environnement, ni d'un `MAKEFLAGS` ou d'un `GNUMAKEFLAGS` exporté, pour
le check et l'armement, DRL2e : ces deux-là refusés s'ils portent une affectation, un blanc échappé
(`DRILL_RETENTION\ =999`), un saut de ligne ou un `$` compris, `DRILL_VMS=` aussi par
prudence, et `make -e` ou `--eval` refusés, DRL2f ; sous `make -i` aussi, la garde et l'appel dans
un seul shell, DRL2g, et `make -i` lui-même refusé à la lecture du Makefile, pour toutes les cibles,
un `MAKEFLAGS` ou un `GNUMAKEFLAGS` affecté sur la ligne de commande aussi, MKI1 ; sous Linux, hors d'un make
récursif ou d'un `MAKELEVEL` exporté, que la garde ne juge pas ; elle protège d'un accident, mais contre un
environnement hostile ce n'est pas une frontière : un `MAKEFILES` exporté change le Makefile avant elle, un `SHELL=` ou un
`MAKELEVEL=` venus de `MAKEFLAGS` entrent dans sa ligne avant son refus ; le désarmement ne lit ni eux, ni `DRILL`, ni `TARGETS`, et aucune variable,
exportée ou tapée, ne l'arrête jamais). Sans eux, le rythme du fichier du drill, comme avant ;
avec eux, des jours distincts et une heure `HH:MM` UTC dans le plafond de l'image (au plus une
occurrence par jour), sinon un refus avant toute écriture, avec la raison de l'image. Une image
d'avant DRL2a refuse un rythme : `make orodruin-push` d'abord. Le check juge le rythme donné, sinon
celui de l'armement, sinon celui du fichier, et le dit. Trois gardes pour un rythme, chacune refuse
avant toute écriture : la Logic App doit réveiller Orodruin chaque jour armé (« apply first » dit la
valeur de `drill_autostart_at`) ; l'extinction de 23:00 UTC ne doit pas couper le drill (son heure plus
son `max_run_s`) ; le plus long écart entre deux jours armés, plus un jour, ne dépasse pas la rétention
du canal. La rétention, c'est la sortie `channel_retention_days` d'abord (DRL2e) ; `RETENTION=<jours>`
n'est pris que si l'état Terraform est illisible — l'état lu, un `RETENTION=` différent est dit, jamais
jugé ; sortie absente : 8 jours, dit ; une valeur qui n'est pas un nombre de jours en chiffres ASCII
(`0`, `x`, `²`) est refusée. **Le coût**, à part, n'est pas une garde : il est dit (Orodruin allumée du
réveil à 23:00 UTC, chaque jour armé) et ne décide jamais.

Donne le nom exact de la VM inscrite dans `TARGETS`. Un surnom ne suffit pas. Le contrôle ignore
la casse et refuse avec `not_placed` si le nom ne désigne pas exactement une VM inscrite.

- **Le contrôle à blanc** lit la Logic App une fois, son heure et son état (`properties.state`, par ton
  `az login`, le droit de lecture que l'armement demande déjà), et dit l'état face à l'armement sur le
  disque d'Orodruin : armé et `Disabled` (un apply l'a redéployée), « armed but scheduled start disabled:
  re-arm », sortie 1 ; armé et un état illisible, dit, jamais pris pour activé, sortie 1 ; rien d'armé et
  `Enabled`, un avertissement. Limite : une lecture à l'instant du contrôle (DRL1e). Il dit aussi la garde
  de 23:00 UTC.
- **L'armement** refuse avant toute écriture si le drill ne se lit pas dans l'image d'Orodruin, si
  le démarrage planifié manque ou ne réveille pas Orodruin à l'heure du drill moins 20 min, chaque
  jour armé (« apply first » : `make orodruin-plan`, puis `make orodruin-lock`), ou si l'extinction de 23:00 UTC
  couperait le drill (son heure plus son `max_run_s`, DRL1e ; un avertissement seulement quand elle ne
  tombe qu'avant le plafond du service). Puis, chaque pas dit : l'armement
  (`~/drill/armed.json`, mode 600), les unités systemd posées par SSH (jamais par `custom_data`), le
  minuteur activé, le permis écrit, le démarrage planifié activé, le pouls `armed`. Un pas en échec :
  l'armement est partiel, c'est dit, rien d'après n'est fait — `make orodruin-drill-disarm`, puis
  réarmer. Un pas en échec après l'écriture de l'armement arrête d'abord le minuteur (`systemctl
  disable --now`), le sien compris d'un armement précédent, et le dit ; s'il ne s'arrête pas, c'est dit
  aussi, sans masquer le premier échec (DRL2e) : aucune occurrence ne part d'un armement partiel.
  Refusé dans la session d'un lot.
- **Le désarmement** désactive le minuteur et retire ses unités, retire l'armement, supprime le permis,
  désactive le démarrage planifié, écrit le pouls `disarmed`, et sort en 1 si l'un manque. Il ne lit ni
  `DRILL`, ni `TARGETS`, ni le rythme : un `TARGETS=all` ou un `DRILL=` laissé sur la ligne ne l'arrête
  pas (DRL2e). Orodruin
  éteinte ou injoignable : ses deux pas sur Orodruin sont dits manqués (une erreur), le reste est fait
  quand même ; une occurrence refuse alors sans permis. Le refaire une fois Orodruin rallumée.
- `make orodruin-down` dit « drill armed: lost, re-arm after up » : le minuteur et l'armement sont sur
  son disque.

Le kill retire les droits hors de Terraform : `make orodruin-lock` les repose. Retirer un rôle ne
prend pas effet à l'instant (cache du plan de contrôle) : c'est pour ça que la VM s'arrête aussi.
**Mesuré le 26/10** pendant une `vm-shutdown` : révocation, annulation, fenêtre fermée et tirée par
Imladris en 11 s ; gondolin redémarrée par Chaos Studio. Après le réarmement, `orodruin-check` dit
`armed` tout de suite, mais Log Analytics a refusé Gothmog encore quelques minutes :
`make gothmog-preflight` avant de relancer une panne.
Détail : [« L'arrêt d'urgence arrête ce qui tourne »](../../docs/design/orodruin-contract.md).

## Les garde-fous Stratus (R2b, R2BGb)

L'abonnement de test **dédié** de Stratus porte trois garde-fous (R2b) : les limites d'Azure Policy
(régions, types, SKU, pas d'IP publique sur une NIC), le diagnostic qui remonte son journal d'activité
au Log Analytics du banc (ce que lit la détection), et un budget. Leurs variables vivent dans
`infra/orodruin/stratus.auto.tfvars` — copie `stratus.auto.tfvars.example`, renseigne tes valeurs,
puis mets `stratus_guardrails_enabled = true`. Ce fichier est **ignoré par git** (règle `*.tfvars`) et
Terraform le charge **de lui-même à chaque plan** (comme `session_drain.auto.tfvars`) : les variables
sont donc toujours passées.

Pourquoi ce fichier plutôt qu'un export de shell : un `make orodruin-lock` lancé sans ces variables
voit `count = 0` et **détruit les garde-fous** en silence (incident du 18/11). Avec le fichier, ça
n'arrive plus. En dernier recours, `scripts/stratus_guard.py` tourne avant `orodruin-plan`/`-up`/
`-lock` : si l'état Terraform porte des garde-fous Stratus mais que le drapeau est éteint, il refuse
le plan. Le fichier fait foi sur l'environnement (la précédence de Terraform).

Pour **retirer** volontairement les garde-fous, lance avec `STRATUS_GUARD_ACK=1`. `make orodruin-down`
les emporte aussi (même état qu'un hôte jetable), sans la garde.

## À mesurer sur le banc (O1, partie B)

1. ~~L'identité peut-elle lire ses attributions au niveau de l'abonnement avec ses seuls droits
   sur le banc ?~~ **Non, mesuré le 19/10** : Azure ne liste que ce qu'elle peut lire, et le
   premier `armed` était aveugle. `contract_reader` est vrai par défaut (une lecture
   d'attributions, rien d'autre) et le contrat refuse une liste qu'il ne voit pas en entier.
2. ~~La sortie~~ **Mesurée le 19/10** : le hors-périmètre échoue ; l'API de contrôle, Entra ID,
   l'API du modèle et IMDS passent, depuis l'hôte et depuis le conteneur.
3. ~~Le délai entre `orodruin-kill` et le premier refus~~ **Mesuré le 19/10** : premier 403
   moins de 3 s après le début de la révocation, avant l'extinction de la VM (une mesure).
4. ~~Un vrai run~~ **Fait le 19/10** : sortie rouverte exprès → `passive` ; attribution hors du
   banc → `passive` ; refermé → `armed`. T1136.001 sur gondolin : audit écrit 0,6 s avant le
   Run Command, appelant = l'identité d'Orodruin.

Modes suivants : Kubernetes (O2, un namespace par projet), relais.
