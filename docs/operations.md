# Opérations

_Extrait tel quel de `CLAUDE.md` le 2026-10-15 (lot DX1) : la CLI, les workflows opérateur, les variables d'environnement, le packaging et les coûts. Les règles de sûreté et les conventions restent dans `CLAUDE.md`._

**Les commandes du poste marchent telles qu'écrites, sous zsh comme sous bash** (MEN3, #734 ; quatre
pièges mesurés au banc le 11/11). Un mode opératoire de variable les suit aussi :
- **`az role assignment list --role "<nom>" --all` plante** (« ValueError: No value for given
  attribute », dans `_resolve_role_id` : sans `--scope`, az ne sait pas où chercher le rôle par son
  nom). Mesuré sans `--assignee` ; avec, déduit du code d'az (le rôle s'y résout de même, sans
  portée). Le filtre se fait sur la sortie :
  `az role assignment list --all --query "[?roleDefinitionName=='<nom>']" -o table`.
- **`$SUB` se pose avant de servir**, dans le même shell : vide, le `sed` des rôles écrit
  « /subscriptions/ » et az répond « InvalidSubscriptionId 'providers' ». Il se lit, jamais tapé
  (`SUB=$(az account show --query id -o tsv)`), et ce qui s'en sert tient dans un `if` qui le
  contrôle sans l'afficher :

  ```bash
  GUID='^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$'
  if printf %s "$SUB" | grep -qE "$GUID"; then
    …                                            # les commandes qui servent $SUB
  else echo "SUB n'est pas un GUID : az login, ou az account set --subscription <…>, puis le relire"; fi
  ```

  Pourquoi un `if` : collé d'un coup dans le terminal, un `if … fi` est lu en entier avant de
  tourner, et rien n'en part si `$SUB` est vide. Un `… || { return 1 2>/dev/null || exit 1; }` ne
  convient pas : sous bash, `return` hors d'une fonction échoue, et `exit` ferme le terminal ; sous
  zsh, `return` au niveau du terminal ne dit rien, et les lignes suivantes partent quand même
  (essayé sous `bash --norc -i` et `zsh -f -i`, le 12/11).
- **Un `!` ou un accent grave entre guillemets doubles** : le `!` est l'historique du shell
  interactif (zsh répond « event not found » et ne lance rien), l'accent grave une substitution de
  commande (`` echo "[?a == `false`]" `` affiche `[?a == ]`, sous bash comme sous zsh). Une requête qui
  porte `!` ou un accent grave (un littéral JMESPath) s'écrit entre guillemets simples :
  `` --query '[?enabled == `false`]' `` ; entre guillemets doubles, chaque accent grave s'échappe
  (`` \` ``). Aucune requête de ce document ne porte ni l'un ni l'autre.
- **Une cible d'Orodruin ou d'Imladris (anciennement H0) qui dit « the address of … does not read »** : l'adresse vient de
  `terraform output public_ip`, lu sur ce poste, et rien ne part sans elle (ni `ssh`, ni `ssh-keyscan`,
  ni `az vm start` pour `orodruin-start`). La ligne dit la cause et le geste : le plus souvent un
  fournisseur ajouté ou monté depuis le dernier `init` (`make orodruin-init`, `make imladris-init`).
  Le détail, cas par cas : « Une adresse qui ne se lit pas » plus bas (OI4).
- **Un plan de Terraform est en couleurs** : `grep '^Plan:'` n'y trouve rien. Pour en lire une ligne,
  `TF_CLI_ARGS_plan=-no-color` devant la cible (`TF_CLI_ARGS_plan=-no-color make imladris-plan |
  tee /tmp/eregion-plan.txt`, puis `grep '^Plan:' /tmp/eregion-plan.txt`) ; Terraform le lit à
  chaque `plan`, `make` le transmet.

## CLI — référence complète

**`make -i` est refusé** (MKI1, #1933), pour toutes les cibles : tapé, `--ignore-errors`, ou un `i`
dans un `MAKEFLAGS` ou un `GNUMAKEFLAGS` exporté. Sous `-i`, make ignorerait l'erreur d'une ligne de
recette ou d'un prérequis, donc le refus d'une garde ; le Makefile le refuse en tête, à sa lecture,
avant que rien ne tourne (`nothing done. Run it again without -i`). Les autres drapeaux (`-k`, `-j`,
`-n`, `-s`, `-C`, `--no-print-directory`) passent comme avant, un make récursif aussi (sous un parent
lancé avec `-i`, il refuse à son tour). **Un `MAKEFLAGS` ou un `GNUMAKEFLAGS` affecté sur la ligne de
commande est refusé d'abord** (MKI1 r1) : tapé (`make -i MAKEFLAGS=`, `make MAKEFLAGS=--no-print-directory`),
ou après le `--` d'un `MAKEFLAGS` ou d'un `GNUMAKEFLAGS` exporté (`MAKEFLAGS='i -- MAKEFLAGS='`). Un tel
`MAKEFLAGS` remplace la valeur que lit le refus de `-i` alors que make garde `-i`, un tel
`GNUMAKEFLAGS=i` donne `-i` sans l'écrire dans `MAKEFLAGS` ; le refus le dit avec ses mots (`MAKEFLAGS
or GNUMAKEFLAGS given on the command line would hide make's own flags from the -i check: nothing
done`). Passe les drapeaux eux-mêmes (`make --no-print-directory …`), ou exporte `MAKEFLAGS` sans
affectation dedans (`export MAKEFLAGS=--no-print-directory`). Le Makefile ne déclare pas `.IGNORE`, qui
ferait la même chose, ni n'affecte `MAKEFLAGS` ou `GNUMAKEFLAGS` (un test l'interdit). **`make --eval`
(ou `-E`) est refusé lui aussi, et d'abord** (MKI2, #1938), tapé ou venu d'un `MAKEFLAGS` ou d'un
`GNUMAKEFLAGS` exporté, quelle que soit sa valeur : son texte est lu avant le Makefile et peut défaire
ses gardes (sous make 4.3, `make -i --eval=MAKEFLAGS=` vidait ce que lit le refus de `-i`). Le refus lit
la variable interne que make définit pour tout `--eval` (`-*-eval-flags-*-`, qu'aucun texte ne change),
puis le mot `--eval=…` parmi les options de `MAKEFLAGS`, avant son premier mot `--` ; il le dit avec ses
mots (`puts text before the Makefile and could undo its guards: nothing done. Run it again without
--eval`). Une valeur tapée qui contient `--eval` passe, sous make 4.3 comme 4.4.1 : sur la ligne de
commande, exportée après le `--` d'un `MAKEFLAGS` ou passée à un sous-make, même après un blanc
(`NOTE=--eval`, `NOTE='une --eval=X=1'`, que make 4.4.1 écrit `NOTE=une\ --eval=X=1` après ce `--`) ; la
garde du drill, plus prudente, la refuse. Sous make 4.4.1, un dossier `-I` dont le nom contient
` --eval=` est refusé aussi (une limite connue). Le mot `--eval=…` n'est qu'un repli, si un make à venir
renommait la variable interne : seul, il ne verrait pas tout (sous 4.4.1, `--eval=MAKEFLAGS=`,
`--eval='override MAKEFLAGS='`, un `-I` dont le nom contient `¤--¤`). Restent hors de ces refus, hors de
la décision : ce que le texte d'un `--eval` lance lui-même (un `$(shell …)`, un `include`), lu avant la
tête, un `MAKEFILES` exporté, `make -f <autre fichier>`.

```bash
# Workflow opérateur — Docker Compose (recommandé) ; le pas à pas, de zéro : docs/demarrer/ (GS1)
make doctor [PROFILE=discover|bench]         # les prérequis (outils, variables présentes — jamais leur valeur —,
                                             # config lue comme la watch, dossiers à ton nom, port 7007 ; bench : clés
                                             # et canaux d'Orodruin et d'Imladris, anciennement H0) ; sans cloud ni modèle ; 0 si tout est vert, sinon 2 par make (1 du script)
make glorfindel-start                        # lance watch + la console → http://localhost:7007
make console-url                             # l'URL de la console avec son jeton (celui de l'environnement ou de .env,
                                             # sinon ~/.eregion/console/token, attendu CONSOLE_WAIT=20 s) ; glorfindel-start l'affiche ;
                                             # le tunnel du poste tient 7007 : celle d'Imladris, comme make imladris-url (IML1c)
                                             # refuse si AZURE_SUBSCRIPTION_ID est vide (watch aveugle) ; ALLOW_NO_AZURE=1 pour une démo
make console-rotate                          # un nouveau jeton tiré : toute session de l'ancien refusée aussitôt, le flux
                                             # en direct compris (SEC10) ; refusé quand EREGION_CONSOLE_TOKEN est posé (Imladris :
                                             # make imladris-console-rotate, ROT2)
make glorfindel-logs                         # tail logs des deux services
make glorfindel-dev                          # auto-reload sur modification de code (docker compose watch)
make glorfindel-stop                         # arrêt

# Profils d'usage (D1) — docs/profils/ ; Glorfindel est dans chacun (il démarre sans profil compose)
make profile-discover                        # = glorfindel-start : Glorfindel seul, en observation
make profile-detection                       # + l'image d'Annatar ; profile-resilience : Gothmog ; profile-proven : tout
                                             # (crée à ton nom ~/.glorfindel, ~/.cache/chroma : sinon root)
docker compose --profile annatar run --rm annatar list          # APRÈS make profile-… : un injecteur à la demande ;
docker compose --profile gothmog run --rm gothmog preflight vm-shutdown   # depends_on démarre la watch sans attendre
                                             # son battement : la 1re minute, il peut refuser (V1) ; sur un poste, contrat passive
make team-init TEAM=<nom>                    # plusieurs équipes : ~/.eregion/teams/<nom>/ (team.env 600, config, runs)
make team-start TEAM=<nom> [BOT=1]           # son Glorfindel : compose -p eregion-<nom> sous env -i (ton shell
                                             # n'atteint pas l'équipe), conteneurs eregion-<nom>-*, port de team.env ;
                                             # refuse sans AZURE_SUBSCRIPTION_ID ni EREGION_CONSOLE_PORT ; team-stop, team-logs
make profiles-check                          # docker compose config : chaque profil rend ses services (CI)
make components-check [COMPONENT=annatar]    # chaque composant tourne seul : ses tests, les autres absents (CI)

# Montages (SEC3, #274) — qui voit quoi de l'état (docker-compose.yml, le Makefile pour make annatar-*)
#   watch, war-room (console), bot : runs/<le leur> en écriture — Glorfindel, le même utilisateur ;
#     la console et le bot écrivent runs/ (manual_actions.jsonl : le fil des actions de l'opérateur, les
#     commandes que lancent les boutons du bot ; leur file ; leurs fichiers, runs/<service>/state), d'où
#     l'écriture. ~/.glorfindel : en écriture chez la watch seule (et l'exécuteur de restore) ; en lecture
#     seule chez la console et le bot depuis FS1i (#1770), leurs gestes sur l'état passent par la file.
#   annatar, gothmog : runs/ en écriture (leurs signaux, leurs rapports, leurs campagnes) et, de ~/.glorfindel,
#     ~/.glorfindel/injectors seulement, en lecture seule, monté comme leur ~/.glorfindel : la watch y écrit
#     son battement (le garde V1, eregion_core/watch_gate.py), rien d'autre ; ni Annatar ni Gothmog ne lisent
#     d'autre fichier de Glorfindel (le guetteur des blocages d'Annatar est retiré). Les escalades, l'état
#     d'isolation et de blocage, les règles du client, l'historique restent hors de leur portée. La watch crée
#     ce dossier au démarrage, et make glorfindel-start avant elle, à ton nom (laissé à docker, il serait à
#     root, et la watch ne pourrait pas y écrire : elle le dit et continue).
#   La watch ne prend de runs/ que ce qu'un injecteur émet (docs/glorfindel.md, « Le canal runs/ ») : une ligne
#     refusée est dite dans `make glorfindel-logs` et comptée dans ~/.glorfindel/channel_refusals.json.
#   État local (docs/fichiers-cles.md) : isolation/, blocks/, escalations.jsonl, channel_refusals.json et
#     recovery_signals/ en 0600 (dossiers 0700), écrits entiers ; isolation/ et blocks/ d'avant resserrés au
#     démarrage de la watch (un fichier à root d'une ancienne image reste tel quel : make fix-state-ownership).
#     Les autres fichiers de ~/.glorfindel restent au umask (suite notée). Le battement de la watch
#     (watch_heartbeat, et sa copie pour les injecteurs) s'écrit d'un coup, en 0644 (SEC17) : un lecteur
#     ne le trouve jamais vide ni coupé.

# Glorfindel hébergé (Imladris) — infra/glorfindel-host/README.md ; ses commandes : make imladris-* (IML1b,
# les anciens noms glorfindel-host-* et mobile-* restent des alias muets jusqu'à IML2)
make imladris-fingerprint                    # SEC-C : l'empreinte de sa clé d'hôte, lue sur la VM par Azure (Run Command,
                                             # ton az login), jamais par SSH ; la ligne export HOST_SSH_FINGERPRINT=… à
                                             # poser dans .envrc — exigée : sans elle, aucune commande ne part vers Imladris
make imladris-start REF=<tag|commit>         # le chemin de secours : REF vérifiée sur le poste (son commit sur origin/main,
                                             # la signature et la provenance de son image publiée), puis construite sur la VM
                                             # à ce commit seul (SEC-C) ; une référence sans image publiée vérifiée : refusée
make imladris-url                            # l'URL de la console d'Imladris ; le jeton de host.env :
                                             # EREGION_CONSOLE_TOKEN s'il n'est pas vide, sinon GLORFINDEL_WARROOM_TOKEN
                                             # (l'ancien nom reste valide, rien à renommer) ; le tunnel du poste
                                             # pas armé, une ligne dit make imladris-tunnel-on
make imladris-console-rotate [DAYS=90]       # ROT2 : un nouveau jeton de la console (sa seule ligne de host.env, 0600), poussé
                                             # (imladris-push), la console seule relancée, l'ancien refusé ; le rappel dans #deploy
                                             # (« Faire tourner le jeton de la console d'Imladris », plus bas) ; jamais affiché
make imladris-console-token-note [DAYS=90]   # ROT2 : le jeton en place noté (compté tiré aujourd'hui) : son rappel, rien ne tourne
make imladris-tunnel                         # le secours : le tunnel au premier plan (Ctrl+C), et la même URL ;
                                             # -F none, écoute sur 127.0.0.1, la clé d'hôte épinglée (SEC-G) :
                                             # la clé SSH vient de l'agent SSH ou de HOST_SSH_KEY, jamais de ~/.ssh/config
make imladris-status                         # tout tourne ? lit le jeton sur la VM sous l'un ou l'autre nom, sans l'afficher ;
                                             # puis le budget du modèle tel que la watch le tient (STB1, « Le budget du modèle dans la watch »)
make imladris-push                           # host_env.py --check d'abord : refuse un host.env sans jeton de la console (et dit, sans refuser, une variable de never_target vide, NT1)
make imladris-client-rules                  # WL1 : les règles du banc (infra/glorfindel-host/client_rules.bench.yaml) fondues dans la couche du client d'Imladris, par nom ; la watch redémarre (README, « La couche du client du banc »)
                                             # à relancer après chaque déploiement qui change une règle livrée recopiée au banc
                                             # (sa base_sha256 bouge) : sinon la watch écarte la copie restée sur Imladris (« stale copy
                                             # ignored ») et la règle livrée tourne sans l'exclusion du banc. CPW1 : la copie
                                             # de nsg-change-outside-glorfindel change de base ; sans ce geste, les écritures du canari
                                             # azurerm (CAN2) redonnent des cartes
make imladris-cd-install                     # le CD d'Imladris (H1) : agent dans ~/.eregion-cd/, timer désactivé ; README, « Le CD d'Imladris »
make imladris-cd-check                       # à blanc : vérifie, construit à côté, préflight (config sous A3), sans basculer
make imladris-cd-enable                      # puis : toute release publiée se déploie (5 min), retour arrière si malade
make imladris-cd-status | -cd-retry | -cd-disable | -cd-uninstall

# Workflow opérateur — 3 terminaux (local sans Docker Compose) : la watch et l'alerte, sur ce poste
glorfindel watch runs/                       # terminal 1 — réponses automatiques
glorfindel pending --watch                   # terminal 3 — alerting (poll 2s, NEW ESCALATION)
# Le terminal 2, l'attaque, ne tourne plus sur ce poste (GS1). Ici l'injecteur est passif : --dry-run,
# validate, list. Depuis Orodruin armé, un run ne croit que le battement du canal retour, que seule la
# watch d'Imladris écrit : une watch de ce poste n'y parvient pas (WC1, #523, en cours). Le seul run possible
# avec elle est un run de développement, détection non mesurée et dite au rapport :
#   make orodruin-ssh, puis : annatar run <scénario> --yes --without-glorfindel   (dans le docker run durci)
# La vraie boucle, mesurée : les cibles de campagne (make orodruin-campaign-plan / -run), la watch de
# Imladris répondant — l'ordre complet, de zéro : docs/demarrer/banc.md.

# Setup scénario T1486 (avant chaque run ; annatar clean et run, depuis Orodruin armé, comme ci-dessus)
annatar clean annatar/scenarios/azure/ransomware-vm.yaml   # nettoyage disque
# ⚠ Attendre 10 min après annatar clean — les I/O du nettoyage peuvent déclencher
#   ransomware-disk-write (ago(10m)) et fausser detection_time_s à 0.
glorfindel snapshot <resource_id> --yes --wait             # recovery point propre (~5-20min, --wait requis)
annatar run annatar/scenarios/azure/ransomware-vm.yaml     # lancer l'attaque

# État
glorfindel list                              # toutes VMs : isolations + IPs bloquées + assets découverts ;
                                             # LEV5 : une VM en probation, même levée, sa ligne « PROBATION ·
                                             # until <fin> · ce qui la suspend ou la finit » ; la commande de
                                             # levée offerte sans --yes quand la porte lit open ou unreadable
glorfindel list --ids                        # les mêmes, avec leur id ARM complet (ce terminal seulement)
glorfindel status [--json]                   # DJA1 : le disjoncteur des actions, une ligne par compte (le réel,
                                             # les exercices) — armé et son compte, sauté et son réarmement, les
                                             # incidents rendus, ou illisible (dit sauté)
# Ce que la CLI montre à l'humain ne porte jamais l'id d'un abonnement (IML1c, MSK2 ; la TUI de même, MSK2c) : une VM est dite
# par son nom et son groupe (« vm (group rg) »), le coffre par son nom, et l'id d'un abonnement laissé nu
# devient « <abonnement> ». Cela vaut pour le texte d'une erreur d'Azure et tout refus, le refus d'un nom
# court ambigu, la décision rendue (explication, raisonnement, raison d'escalade), la carte de `pending`
# (sa raison, les étapes du modèle et les siennes), les règles qu'il propose (analyse, explication,
# requête KQL ; `approve-rule` prend l'id de la proposition), les raisons d'`activate`, release, unblock,
# snapshot, jobs (son étape 2 aussi), list (son mode retenu aussi), door, reset et restore. Une commande proposée
# nomme la VM par `<groupe>/<nom>` (MSK3b, #787 : jamais son nom seul, qu'un homonyme d'un autre groupe
# pourrait prendre) seulement si cette forme revient à la même ressource ; sinon (une VM inconnue ici, un même
# groupe et un même nom dans deux abonnements, un NSG, un compte) elle demande l'id complet, que `list --ids`
# montre. Deux VM d'un même nom dans deux groupes : chacune nommée par le sien. Les étapes d'une carte écrite
# avant MSK3b (le nom court, ou l'id complet, masqué en « vm (groupe rg) ») sont dites de même, masquées par
# l'abonnement que l'étape nommait et celui de la carte, appris avant la réécriture. Le signal, les
# fichiers d'état et les journaux (JSONL) gardent l'id complet ; `door --json` aussi, demandé. Les lignes
# de `glorfindel watch` (docker logs, journal de la machine) ne sont pas masquées : une erreur d'Azure y
# garde son texte, ids compris. Ce que le modèle voit n'est pas filtré. Ni l'object id d'un principal ni
# l'id d'un tenant ne sont masqués.
# Une commande qui agit sur une VM (restore, release, unblock, isolate, block, reset, revert, activate, snapshot) prend son nom court,
# son id complet, ou `<groupe>/<nom>` — la forme des commandes du bot Discord (MSK3) : résolue sur ce poste,
# le groupe et le nom correspondant, sinon refusée (« inconnue de ce poste »), jamais un homonyme ; et la
# VM résolue est relue par son nom et son groupe avant d'agir, --yes compris. Limite connue (MSK3) : un poste
# qui ne connaît, de ce groupe et de ce nom, que la VM d'un autre abonnement la prend (deux abonnements, un
# même groupe et un même nom) ; la ligne relue la dit par son nom et son groupe, pas par son abonnement.
# Limites connues, quand l'environnement ne nomme pas l'abonnement (AZURE_SUBSCRIPTION_ID, obligatoire,
# couvre le principal) : « "subscriptionId" : "<guid>" » (séparateur de 5 caractères), « %3D<guid> », le
# double encodage (« %252Fsubscriptions%252F »), une liste JSON (« subscriptions: ["<guid>"] ») passent.
# Une étape écrite par le modèle, une fois masquée (« glorfindel restore vm (groupe rg) --yes »), ne se
# copie plus : le shell la refuse (bash : erreur de syntaxe ; zsh : erreur de motif) ; rien ne s'exécute.
# La forme est choisie au moment de l'affichage : une commande copiée puis lancée bien plus tard peut
# trouver un état ou un registre changé (une VM levée, sortie de la découverte) ; `<groupe>/<nom>` est alors
# refusé (« inconnue de ce poste »), jamais pris pour un homonyme d'un autre groupe ; la VM résolue est
# relue avant d'agir. Une commande ancienne au nom court (d'avant MSK3b) : relancer `glorfindel list`.
glorfindel pending                           # escalades en attente
glorfindel pending --watch                   # alerting temps réel

# Actions remédiation — choisir le bon périmètre
#
# Sémantique :
#   isolated = règle NSG deny-all sur la VM  → glorfindel release (lever l'isolation)
#   blocked  = règle NSG deny sur une IP     → glorfindel unblock (dé-bloquer l'IP)
#   les deux → glorfindel reset (reset complet)
#
# Console :   ↩️ Release (isolated) | ↩️ Unblock (cette IP seule) | ⟳ Reset (les deux)
# TUI :       x:release  u:unblock  v:reset  r:restore (demande le moment, pré-rempli ; Entrée :
#             les points d'avant, y : --before ; le refus reste à l'écran — SEC4c)
#
glorfindel release <resource_id> --yes       # lever la quarantaine : LEV3, le restore lu ici, la règle de la levée —
                                             # un restore lu ou illisible : en probation (LEV4 : la règle des ports
                                             # posée et relue avant le retrait de la quarantaine ; la levée retenue
                                             # sinon) ; un exercice prouvé ou aucun restore : sans probation.
                                             # LEV5 (Codex 9) : avec --yes, une porte lue ouverte ou illisible au
                                             # geste refuse sans --door <open|unreadable> (l'état lu, dit) ;
                                             # sans --yes, la question dit la porte. Une VM retenue (cas 1 à 3,
                                             # LEV5c) : la porte lue au-delà de la retenue, même règle. Sans
                                             # porte lue au geste (pas de restore jugé), celle que la watch a lue
                                             # compte (not_read : un clic) ; une règle illisible au geste, ou
                                             # sa configuration (LEV5b), se lit unreadable. Une porte relue au
                                             # geste autre que --door, ou que celle du serveur sans --door :
                                             # refusé, l'issue dite (--door <l'état relu> ; la configuration
                                             # illisible, la réparer ; Verify sur une carte lift_door_open)
glorfindel probation status [<vm>] [--json]  # LEV4 : les probations — jusqu'à quand, la règle des ports, les
                                             # réisolations, les disques d'origine ; un état illisible dit
glorfindel probation end <vm> [--yes]        # LEV4 : finir maintenant (le nom de la VM tapé, tracé) — la règle retirée
                                             # et relue partie, puis l'état effacé ; un retrait qui échoue : code 1,
                                             # l'état gardé `ending`, la watch réessaie
glorfindel probation extend <vm> --hours N   # LEV4 : repousser la fin (depuis maintenant si elle est passée), tracé
# La probation (LEV4) : un signal dans l'invité réisole par le code (`decided_by=probation`, jamais le modèle, jamais
#   une mémoire), selon le mode de la VM ; le plan de contrôle et assets.probation_card : une carte. La fin
#   (24 h, GLORFINDEL_PROBATION_HOURS) retire la règle, par la watch. Une réisolation la suspend : son horloge ne
#   la finit plus (docs/glorfindel.md, « La probation »). Une levée retenue après sa préparation la remet
#   `suspended` (la VM reste en quarantaine). Un `glorfindel reset` qui lève sans probation laisse une probation
#   suspendue, et sa règle des ports sur le NSG : elle ne finit jamais seule — la sortie du reset le dit, et
#   `glorfindel probation end <vm>` la finit (LEV4 r1).
glorfindel door <vm> [--days 7] [--json]     # LEV2 : qui a agi sur la VM, et ses droits — lecture seule, rien n'est écrit
glorfindel lift-hold set <vm> [--why …] --yes   # LEV3 : retenir la levée après restore (la watch ne lève pas)
glorfindel lift-hold clear <vm> [--yes]      # LEV3 : un geste humain, tracé (le nom de la VM tapé) ; la watch
                                             # ne retire jamais une retenue, le bot non plus, aucune expiration
glorfindel lift-hold list [--json]           # LEV3 : les retenues, qui les a posées
# glorfindel restore … --wait : attend le job et dit ce qu'il a vu ; ne lève plus (LEV3, Q5) : la levée est celle
#   de la watch qui tient l'isolement, après lift.log_settle_s (15 min). glorfindel-config.yaml : assets.lift_human
#   (les VM dont la levée après restore est toujours humaine) et la section lift: (log_settle_s, settle_s,
#   lookback_days, expected_callers : un appelant attendu par opération, jamais pour une Run Command ni beginGetAccess)
glorfindel unblock <ip> <resource_id> --yes  # supprimer une règle block IP
# block et unblock, --merge-azure-list (BLK2b2, BLK2-Q5 ; sans effet tant que la paire groupée est éteinte,
#   jusqu'à BLK2b5) : sur un hôte sans watch vivante, la paire groupée qui porte une adresse inconnue de l'état
#   de cet hôte refuse le geste (« the watch … is the authority », rien n'est écrit) — le lancer dans le conteneur
#   de la watch (docker exec -it eregion-watch glorfindel …), ou avec ce drapeau, qui écrit l'union de l'état et
#   d'Azure, dite. Une dérogation à CMD1 (dit, jamais refusé), pour la voie groupée seule ; le reset et
#   glorfindel respond ne fusionnent jamais (docs/design/blocage-groupe.md, §16, BLK2-Q5)
glorfindel isolate <groupe>/<nom> --yes      # CMD1 : contenir de sa main — approuver une carte tenue quand la
                                             # console est fermée (le poste, Termius : MOB1), ou sans carte
glorfindel block <ip> <groupe>/<nom> --yes [--scope vm|subnet]   # CMD1 : bloquer une adresse de sa main ;
                                             # --scope vm (défaut) : cette VM seule ; subnet : tout son sous-réseau
                                             # (la carte de la réaffirmation sur une carte réseau non couverte :
                                             # glorfindel block <ip> <groupe>/<nom> --scope vm --yes)
# isolate et block, l'approbation de la console sans la carte (glorfindel/gestures.py) : les mêmes appels et les
# mêmes gardes, dans cet ordre, avant tout appel au cloud — la VM résolue comme release (<groupe>/<nom>, MSK3b) et
# relue ; une seule adresse d'hôte (single_host_ip), jamais une plage, un tag, `*` ni une adresse never_block
# (SEC2) ; une VM du périmètre de la watch (découverte, tenue, ou d'une carte en attente), jamais une autre
# ressource ; jamais la VM où une carte n'est qu'ancrée (AL1 : lire la carte, l'acquitter, agir sur la VM qu'elle
# concerne) ; des identifiants qui écrivent (GLORFINDEL_READ_ONLY refusé avant la question). Puis, sous le verrou
# de la VM, l'écriture du connecteur — l'état de la watch, relu par la réaffirmation, levé par release et unblock —
# et la vérification de la console : une carte verification_failed si elle ne tient pas, dite, code 2 ; de même
# pour une écriture faite en partie (une carte réseau en échec, ce qui est posé gardé), et pour une coupure des
# sessions qui court encore quand aucune watch ne vit sur l'hôte (personne ne la relira : la couper à la main).
# Le geste est noté dans runs/console là où la CLI peut l'écrire (un poste, le conteneur de la console) ; dans le
# conteneur de la watch, runs/console est monté en lecture seule : le geste n'y est pas noté, la CLI le dit une
# fois (SEC16), comme pour release et unblock. --dry-run : les gardes (lecture seule comprise) et la zone de la
# VM lue (CMD1b) — des lectures seulement, aucune écriture sur Azure, rien écrit ici. Une carte en attente pour ce même geste est dite, jamais résolue : l'acquitter
# (glorfindel ack <id>) une fois le geste vérifié. Le mode (human_only) retient l'action autonome, pas le geste de
# l'humain. La zone d'inscription (O0, CMD1b) : dite, jamais une garde — décision de Jonathan du 14/11 ; la règle
# de production borne ce qu'Eregion injecte, pas ce qu'il contient, et le geste est réversible (release,
# unblock). Une ligne « Zone : » avant la question, avec --yes et --dry-run aussi, lue comme la console la lit
# (les tags de la VM et de son groupe par TagEnrollment, l'identité de l'hôte, deux GET, jugés par enrollment,
# eregion_core/inscription.py) : bench et twin dits tels quels ; production dite une charge réelle, avec la
# commande qui lève le geste ; une VM non inscrite (sa raison), une zone ni bench ni twin ni production, des
# tags illisibles (un 403, pas d'identifiants, une erreur) : dits tels, « bench enrollment unconfirmed: this could be a real workload », jamais pris pour bench. --dry-run la lit aussi (décision de Jonathan du 14/11 :
# l'essai à blanc n'écrit rien sur Azure, il peut lire — les deux GET, bornés) et dit la vraie zone, dans les
# mêmes cas que le vrai lancement. Aucune zone, et aucune lecture en échec, n'empêche le geste ni ne change son code de sortie ; un
# geste refusé par une garde (périmètre, carte ancrée, lecture seule) ne lit aucun tag. Une VM que seul l'ancien
# tag chaos inscrit est dite « bench (legacy tag) ». block --scope subnet : la zone dite est celle de la VM
# nommée seulement ; la règle se pose sur le NSG du sous-réseau et touche ses voisines, dont aucune zone n'est
# lue (l'une peut porter une charge réelle) — la ligne le dit. La lecture attend au plus 20 s
# (gestures.READ_TIMEOUT_S) : la recherche d'identifiants (DefaultAzureCredential, sur un poste sans
# identifiants) n'a pas de borne propre ; au-delà, la zone est dite illisible (« no response in 20 s ») et
# la lecture finit seule dans son fil, deux GET, rien d'écrit.
# Où tourne l'état : comme release et unblock, dans le ~/.glorfindel de l'hôte où la commande tourne. La watch
# sur Imladris : lancer le geste dans son conteneur (make imladris-ssh, puis docker exec -it eregion-watch
# glorfindel isolate <groupe>/<nom> : -it, sinon la question lit une fin de fichier ; ou --yes), ou par la
# console. Lancé sur le poste, il écrit l'état du poste, qu'Imladris ne relit pas (ni réaffirmation, ni levée par
# sa console) ; la CLI le dit quand aucune watch ne bat sur l'hôte. Le verrou de la VM est celui de l'hôte : entre
# le poste et Imladris, aucun verrou n'est commun ; et la CLI attend ce verrou en silence, sans délai maximal,
# derrière une écriture de la watch qui peut durer (une coupure des sessions, ~300 s).
glorfindel reset <resource_id> --yes        # reset complet : release + unblock toutes IPs ; une levée : avec
                                             # --yes, une porte ouverte ou illisible veut --door <état> (LEV5 ;
                                             # l'alias caché revert aussi)
glorfindel reset <resource_id> --dry-run    # ce que le reset ferait, rien lu ni écrit sur Azure (jamais « clean », I3V)
glorfindel reset <resource_id> --from-azure  # source de vérité = Azure (sans état local) : retire les
                                             # glorfindel-* de CETTE VM sur ses NSG (noms déterministes,
                                             # segment IP qui ancre la correspondance) ; garde les blocages
                                             # de périmètre ; aperçu + confirmation ; --dry-run pour lister ;
                                             # une levée : avec --yes, la même porte, --door <état> (LEV5)
glorfindel snapshot <resource_id> --yes      # backup on-demand RSV (setup scénario, ~5-20min)
glorfindel restore <resource_id> --yes       # Azure Backup fire-and-forget ; point = le plus récent AVANT
                                             # le début de l'attaque sur CETTE VM : --before <ISO8601>
                                             # (avec son fuseau : sans fuseau → refusé, jamais deviné, RTZ1),
                                             # sinon le moment de la 1re carte en attente
                                             # de la VM (sa 1re détection, ou son isolation si avant ; pour
                                             # une carte d'exercice, l'attack_started de son run, jamais
                                             # après sa 1re détection — jamais runs/ sur un incident réel,
                                             # SEC8) ; inconnu → refusé, --before demandé (SEC4c). Nom court :
                                             # deux VMs de ce nom (état ou découverte) → refusé ;
                                             # un autre restore de la VM en cours → refusé ; un moment
                                             # futur ou hors calendrier → refusé ; après l'isolation → dit ;
                                             # une carte ou une isolation datée sans fuseau → aucun moment
                                             # proposé, ce qu'elle porte dit, --before demandé (RTZ1)
glorfindel restore <resource_id> --yes --wait  # attend la fin du job et redémarre la VM ; la watch lève ensuite
                                             # l'isolement selon sa règle (LEV3), ou `glorfindel release`
glorfindel jobs <vm-name> [--refresh]        # état du job snapshot/restore en cours
glorfindel ack <escalation_id>               # acquitter escalade (l'id, ou ses 6 premiers caractères au moins :
                                             # la console et la TUI en donnent 8 ; une carte inconnue est dite, code 1)
glorfindel ack --all                         # acquitter toutes
glorfindel verdict <id> right|wrong|unsure [--cause false_alarm|too_strong] [--note "…"]  # observation : la recommandation était-elle juste ? (VRD1 : la cause d'un wrong)
glorfindel report [--since 7d|4w|all] [--json]  # verdicts par action et par règle, taux de disruptives fausses
                                             # PRT3 : et les détections écartées par une exception acceptée
glorfindel exception accept <carte> [--note "…"]  # PRT3 : l'exception proposée après 3 fausses alertes, acceptée
                                             # acceptée : 7 jours, à la passe suivante de la watch
glorfindel exception refuse <carte> [--note "…"]  # PRT3 : ou refusée (rien ne change ; reproposée après 3 nouvelles)
glorfindel exception list                    # PRT3 : les exceptions vivantes, ce qu'elles ont écarté, les fins
                                             # (docs/observation.md — le critère « 4 semaines en human_only »)
glorfindel check-ttl                         # escalade les isolations au-delà du TTL (ne lève JAMAIS — quatrième passe Q1)
                                             # sans bot, poste sa carte au webhook avant de finir, hors verrou,
                                             # bornée (JUG2c : la carte, écrite sous le verrou, est mise en file)
glorfindel identity-contract                 # IR1b : le contrat de l'exécuteur d'identité, lu avec SON identité
                                             # (EREGION_IDENTITY_EXECUTOR_* et EREGION_TENANT_ID) : armed ou
                                             # passive, chaque droit en trop nommé (beyond_contract) ; 0 si armed

# Audit remédiation — vérifier que Glorfindel peut agir avant l'incident
glorfindel activate <vm|resource_id>         # réponse autonome pour une VM : contrôle de préparation,
                                             # réserves affichées puis acceptées (--yes), refus si pas prête
glorfindel audit <resource_id>               # NSG / backup / compute / IAM
glorfindel audit --all                       # toutes ressources de detection_rules.yaml
glorfindel audit --all --vault <nom>         # vault non-défaut (défaut: rsv-celebrimbor-erebor)

# Boucle purple team — apprentissage détection
glorfindel pending                           # voir les règles proposées (proposed_rule) — les approuvables seules
glorfindel propose-rules [--ttp T..] [--include-planned] [--dry-run]  # autoring PROACTIF cold-start :
                                             # génère la détection depuis technique_catalog.yaml AVANT
                                             # l'attaque (getschema sur le vrai LAW → KQL groundée).
                                             # Skip les TTPs déjà couverts. Sortie = propositions ;
                                             # une règle sans `_ResourceId` (ni `CallerIpAddress` sur le
                                             # stockage) : « Cannot approve », inscrite hors de
                                             # pending, jamais offerte à approve-rule (SEC-A4b).
                                             # Une technique implemented ou proven (STM1g) ; planned
                                             # seulement avec --include-planned.
glorfindel approve-rule <id>                 # appliquer la règle → couche du client (~/.glorfindel/client_rules.yaml, P1)
                                             # ; jamais à la place d'une règle livrée (nom suffixé -proposed,
                                             # dit), et dit si elle remplace une règle du client (SEC2)
glorfindel reject-rule <id>                  # écarter la règle sans l'approuver
glorfindel rules                             # règles chargées : la base livrée, puis la couche du client (couche de chaque
                                             # règle ; ce que la couche fait à la base : règle remplacée, désactivée ;
                                             # une règle livrée remplacée : « client (override) », en rouge, SEC2)
glorfindel rules check [--live] [--json]     # H2 : chaque règle chargée (base, couche du client, approuvées), comme
                                             # la watch la charge : liée à son backend ? Avec --live, sa requête lancée
                                             # UNE fois, en lecture seule, sur son backend (même détecteur, même fenêtre
                                             # que le RulePoller) : ok (zéro ligne compris) ; erreur seulement pour ce
                                             # qui dure (requête invalide, table ou colonne absente, 403, 404, backend
                                             # non lié, source inconnue) ; non prouvée pour ce qui peut passer (429,
                                             # 5xx, 401 ou identité indisponible, réseau, résultat partiel, inconnu) ;
                                             # délai dépassé. --query-timeout (30 s) par requête, --total (120 s) pour
                                             # le tout : au-delà, les règles restantes ne partent pas, et c'est dit.
                                             # Jamais de nouvel essai. Aucun appel au modèle, aucune écriture, aucune
                                             # action. Sortie : 0 tout ok, 1 une erreur durable, 3 des non prouvées ou
                                             # des délais seulement. --json : ce que lit le CD d'Imladris, avant et après une
                                             # bascule (genre, code KQL ou HTTP, ligne réduite sans workspace,
                                             # abonnement, chemin de ressource, hôte ni adresse) ; les mots complets
                                             # sur stderr. Utile après un imladris-push :
                                             # docker exec eregion-watch glorfindel rules check --live
glorfindel rules reliability [--live] [--vm NOM] [--fresh-hours 1] [--json]  # DET1 : la détection fiable
                                             # sur les VM visées (critère 5 de la 1.0) : pour chaque VM de la
                                             # découverte et chaque règle qui la concerne, la règle lit-elle
                                             # (rule_status.json), est-elle nourrie (la fraîcheur de la watch ; avec
                                             # --live, la dernière ligne de CETTE VM dans Perf et Syslog, une requête
                                             # par table), nomme-t-elle la VM, sa dernière détection, l'âge de sa
                                             # preuve ; avec --live, l'alimentation de chaque VM (sa vue
                                             # d'instance, le droit instanceView/read du rôle Reader) : une
                                             # VM sans Heartbeat arrêtée est éteinte si une même règle
                                             # qui la couvre a un routage et un état qui se disent
                                             # et qu'une seule entrée de la découverte la tient
                                             # (sinon inconnue ; deux entrées : au mieux inconnue),
                                             # en marche aveugle ;
                                             # qu'aucune règle ne couvre (exclue, non routée, sans
                                             # attribution, ou aucune qui interroge), aveugle, même
                                             # arrêtée (DET1c, DET1d) ; le plan de contrôle calculé
                                             # sur les colonnes de sa requête, chaque entrée de la
                                             # découverte, l'id puis l'adresse (DET1d).
                                             # La table vient de la source du seul résultat, un let
                                             # lu à travers. La source est inconnue avec plusieurs
                                             # résultats, une union de tables distinctes, une union
                                             # après un | ou une source que le texte ne dit pas.
                                             # Une règle du stockage passe par sa table.
                                             # L'adresse telle
                                             # qu'Azure l'écrit (écrite autrement que le port ôté,
                                             # lu en entier, ou que le complément d'une règle
                                             # livrée lue sur son texte entier : un chemin
                                             # inconnu), un nom entre crochets ou un opérande de
                                             # projection non lu en entier : des clés inconnues ;
                                             # et la carte des adresses privées que lit le RulePoller (DET1b),
                                             # lue si une règle d'une VM choisie route par adresse.
                                             # Aveugle, inconnue, éteinte, fiable. Lecture seule, aucun
                                             # modèle. Sortie : 0 fiable, 3 inconnue seulement (aussi une VM
                                             # de --vm absente, une découverte lue en partie), 1 aveugle ou rien
                                             # de mesuré. Sur Imladris : make imladris-detection [VM=…] [JSON=1]
                                             # — Make rend 2 sur un code 1 ou 3 : le verdict se lit dans la
                                             # sortie (docs/design/detection-fiable.md)
glorfindel config migrate [--to assets|autonomy] [--path P] [--yes]  # PRI2a : glorfindel-config.yaml de
                                             # l'ancien format (autonomy:) vers assets:, à valeurs égales (classe
                                             # neutre, sinon rien n'est écrit) ; le changement montré, puis écrit sous
                                             # le verrou ; --to autonomy : le retour vers l'ancien (jamais un mode plus
                                             # hardi). Imladris : make imladris-push lit les deux formats et
                                             # écrit celui que lit sa release (PRI2b, « Configuration »)
glorfindel config history [--limit N] [--diff]  # CFG5 : les derniers changements de la configuration — l'auteur
                                             # (console, cli, outside), l'opération, la classe, les backends
                                             # retirés ; --diff : le diff de chacun (montré, jamais appliqué)
glorfindel config held                       # CFG5 : ce que la watch retient jusqu'à confirmation (EREGION_CONFIG_QUEUE=1)
glorfindel config confirm <unité> --reason R # CFG5 : confirme une unité retenue (entry:vm-a…), sur l'hôte ; la watch
                                             # l'applique à son passage suivant (une minute)
glorfindel migrate-rules --from <modifié> --base <livré> [--dry-run]  # règles approuvées DANS la base avant P1
                                             # → couche du client, une règle au workspace en ligne liée à son
                                             # backend (Imladris : infra/glorfindel-host/README.md)

glorfindel memory-stats                      # la mémoire que l'interrupteur ouvre (MEM2), ses cycles, ceux que
                                             # la borne d'âge écarte
python -m glorfindel.memory_import <copie>/cycles [--to <fichier>]  # MEM2 : les cycles d'une COPIE de la
                                             # mémoire par distance, versés une fois dans la mémoire par clés
glorfindel bot                               # démarrer le bot Discord interactif
glorfindel dashboard                         # TUI full-screen : resources + feed + escalations
eregion console [--sections annatar,gothmog] # la console web sur http://localhost:7007 (pip install -e '.[console]' depuis le clone) ;
                                             # Glorfindel toujours, Annatar et Gothmog s'ils ont des runs sur l'hôte
                                             # (ou --sections) ; `glorfindel war-room` reste un alias caché
                                             # toujours un jeton : EREGION_CONSOLE_TOKEN, sinon tiré au premier démarrage
                                             # (~/.eregion/console/token, 600), jamais imprimé : make console-url le lit
eregion coverage [--json] [--check]          # la matrice de couverture (C1), depuis runs/ du répertoire courant : chaque
                                             # technique du catalogue et chaque panne, son dernier run, sa dernière preuve,
                                             # son état (fresh < 21 j, aging, stale > 30 j, regressed, unproven, never) et
                                             # ses derniers résultats (✓ ✗ ? ·) ; fichiers seulement, ni cloud ni modèle.
                                             # --check : la non-régression, sort en 1 sur une technique ou une panne
                                             # prouvée avant et ratée depuis (après un rejeu du catalogue sur le banc,
                                             # depuis Orodruin, sur l'hôte de la watch : Imladris garde les rapports et les cycles)
glorfindel --version                         # 0.2.0

# Annatar et Gothmog exigent Glorfindel (V1, #214) : avant chaque run (chaque run d'une campagne aussi),
#   avant tout appel au cloud, l'injecteur lit le battement de la watch. Le canal retour fait foi s'il est
#   configuré (EREGION_WATCH_CHANNEL : la watch hébergée vue d'Orodruin — un fichier de cet hôte n'en dit
#   rien) ; sinon le fichier local ~/.glorfindel/watch_heartbeat (une watch sur le même hôte ; `make
#   annatar-run` monte sa copie, ~/.glorfindel/injectors — SEC3). Un battement de moins de 90 s, et pas daté de plus de 10 s dans le futur (le
#   décalage des horloges Imladris ↔ Orodruin), signé par la clé de la watch et vérifié avec EREGION_WATCH_KEY, la clé
#   publique épinglée de ce côté (SEC19 ; make watch-key, make imladris-watch-key) : la watch vit. Non
#   signé, d'une autre clé, rejoué, ou aucune clé épinglée : refusé, la raison dite. Sinon : refus, code 1, et le message dit depuis quand
#   date le dernier battement (« never » s'il n'y en a pas, la raison entre parenthèses : pas de fichier, canal
#   illisible… ; « in the future » si une horloge est fausse). Rien n'a été touché : ni contrat d'Orodruin, ni
#   cible, ni fenêtre, ni rapport. Une campagne sans watch est refusée entière (une ligne, code 1, son état
#   reste « ratified ») ; une watch qui meurt en cours de campagne l'arrête au run suivant (« aborted », code 1).
#   --without-glorfindel (annatar run, annatar campaign run, gothmog run, gothmog preflight ; Make d'Orodruin :
#   WITHOUT_GLORFINDEL=1, yes ou true — toute autre valeur, 0 compris, n'y touche pas) : run de développement.
#   Le rapport l'inscrit (metrics.without_glorfindel: true, metrics.detection_note « detection not measured, by
#   choice ») ; aucune attente de détection, jamais de detection_missed ; Imladris accepte ce rapport au tirage (un
#   tel rapport qui dirait detected ou missed est refusé), et la console l'affiche « not measured, by choice »,
#   à part d'unknown. Une campagne ainsi lancée le porte dans son manifeste (without_glorfindel: true) et ne
#   se reprend que de la même façon ; elle n'a pas de rapport d'analyse (IA0), ni sur Orodruin ni sur Imladris,
#   n'entre pas dans l'index ni dans les comparaisons (D-2), et c'est dit : « campaign without Glorfindel: no
#   detection report, by choice ». Le --dry-run n'exige rien.
#   SEC5 (#276) : le battement porte le périmètre de la watch — un condensé de l'abonnement qu'elle lit
#   (AZURE_SUBSCRIPTION_ID), jamais l'abonnement lui-même ; l'injecteur le compare au sien. Une watch vivante
#   d'un autre abonnement, ou un battement sans périmètre (une watch plus ancienne : mettre Glorfindel à
#   jour), est refusé. Le garde est relu avant chaque action d'un run (chaque étape, la commande de l'atomic,
#   le démarrage de la panne) : une watch qui meurt en cours de run l'arrête là (« glorfindel: lost during
#   the run »), et la campagne avec lui. `annatar clean` passe par le garde comme `run` (--without-glorfindel
#   aussi). --without-glorfindel est refusé en zone production, et inscrit au journal d'Orodruin
#   (outcome « declared ») en plus du rapport. Ce que le garde prouve et ce qu'il ne prouve pas :
#   docs/design/orodruin-contract.md, « SEC5 ».

# Annatar
annatar validate <scénario> | --all                 # le scénario (chemin ou nom), ou tous : chaque faute avec sa cause
#   Code de sortie (AV1, #524) : 1 dès qu'un scénario est invalide (--all : la liste des fautifs à la fin) ou qu'un nom
#   ne désigne rien ; 0 s'ils sont tous valides. `make annatar-validate [SCENARIO=…]` le lance dans l'image (sans
#   SCENARIO : tous) et échoue de même. Un fichier vide ou qui n'est pas un mapping YAML est un scénario invalide, dit.
annatar run annatar/scenarios/azure/<scenario>.yaml  # --dry-run disponible, --skip-preflight pour bypasser le check VM
#   Code de sortie (#158) : 0 seulement pour un run allé au bout (détecté, manqué ou non mesuré), un --dry-run ou un
#   « non » à la confirmation ; 1 pour tout refus (pas de watch de Glorfindel vivante, contrat d'Orodruin passif, cible non inscrite, départ sale, atomic
#   refusé ou sondes incomplètes, plafond, preflight, scénario invalide) et toute erreur (aucun effet observé, état
#   initial non restauré ou non vérifié, commande qui lève). Une ligne + un indice ; ANNATAR_DEBUG=1 pour la pile.
#   `annatar campaign run` lit RunOutcome.error, marque le scénario en erreur et continue — sauf un refus
#   `glorfindel:` (la watch morte en route) : la campagne s'arrête (« aborted ») et sort en 1.
annatar run annatar/scenarios/azure/account-creation-atomic.yaml  # R1 : un test Atomic Red Team épinglé (engine: atomic)
#   depuis Orodruin armé seulement (ailleurs le contrat est passif) ; les atomics sont dans l'image (annatar/atomics/, cf. PIN
#   + sha256 vérifié par test) ; l'adaptateur (annatar/engines/atomic.py) refuse ce qu'il ne jouerait pas fidèlement (non-linux,
#   exécuteur hors sh/bash, dependencies, elevation_required: false, #{...} non résolu, PathToAtomicsFolder) et préfixe le shebang
#   #!/bin/<executor>. Le test est joué dans la VM par Run Command, puis son cleanup (toujours, même si la commande lève — rapport
#   écrit, attack: ERROR). Cycle : état initial vérifié avant (départ propre exigé), effet prouvé juste après (sinon pas
#   d'attack_started), état restauré après le cleanup (sinon le run est une erreur + commande de rattrapage affichée). La
#   détection (detected/missed/unknown) est écrite dans runs/annatar/<run_id>.json. Un moteur inconnu est refusé (pas de run vide).
#   Les deux moteurs écrivent aussi metrics.detection_latency_s (#157) : secondes entre attack_time (T0, l'appel de la
#   commande) et la détection notée par Glorfindel, null si non détecté (annatar report <run_id> l'affiche). Ne compte
#   qu'une détection du même TTP, sur la même VM (resource_id comparé sans la casse : la watch écrit le _ResourceId de
#   Log Analytics en minuscules), vue à partir de l'attaque — une détection antérieure est celle d'un autre run
#   (annatar/runner/detection.py, même règle pour runs/glorfindel/<run_id>_debug.jsonl et les fichiers watch-*).
#   Depuis Orodruin (#159), la watch est sur Imladris : avec EREGION_WATCH_CHANNEL, l'attente lit le canal retour (battement
#   de cœur, detections/<run_id>/), même règle. Sans watch locale, `missed` exige un battement de cœur écrit après
#   l'attente (jusqu'à 130 s de plus), par une watch démarrée avant l'attaque, qui connaît la fenêtre du run ; sinon
#   `unknown`, sans detection_missed, et la raison s'affiche (« channel unreadable », « does not know the run's window »…).

# Gothmog (G0) — depuis Orodruin seulement (ailleurs le contrat est passif)
make gothmog-preflight [FAULT=vm-shutdown]   # watch de Glorfindel, contrat, cibles relues dans l'expérience, état normal, puis droits d'Orodruin sur l'expérience, agent Chaos, séries de l'effet (G1b) — rien d'écrit
make gothmog-run [FAULT=vm-shutdown]         # la panne, son retour vérifié par sonde (~15 min) ; WITHOUT_GLORFINDEL=1 : sans watch (V1)
#   G1 : FAULT=vm-disk-write | vm-restart (implemented, jouées le 20/11) | vm-cpu-pressure (planned jusqu'à
#   son premier run mesuré ; son compteur CPU collecté depuis DCR1, lu sous l'instance total, G1f),
#   le bruit bénin ; ≥ 16 min entre deux runs
#   (gothmog/README.md « G1 »). Le bruit s'applique à lui seul, l'abonnement du banc vérifié d'abord :
make celebrimbor-noise-plan                  # plan ciblé des 11 ressources de G1 (lecture seule) ; garde d'abonnement (G1c)
make celebrimbor-noise-up [YES=1]            # l'applique ; jamais celebrimbor-up complet pour G1 (le NSG partagé)
make imladris-fault-rate [DAYS=30] [JSON=1]          # sur Imladris : les pannes prises pour une attaque, par run (G1)
make fault-rate [DAYS=30] [JSON=1]                   # le même taux, sur l'hôte de la watch seulement (ses runs/) ;
#   ailleurs (Orodruin, un poste) chaque panne est « non mesurée » : les décisions n'y sont pas
gothmog run vm-shutdown --dry-run            # la panne déclarée, sans appel Azure
gothmog report <run_id>                      # runs/gothmog/<run_id>.json (même forme qu'Annatar)
#   Depuis Orodruin, avec EREGION_EXERCISE_CHANNEL (#193, pas encore mesuré sur le banc) : à la fin
#   de `annatar run` comme de `gothmog run`, le rapport du run part vers Imladris (le blob runs/<run_id>.json dans
#   le conteneur des fenêtres, sans droit nouveau), après la fermeture de sa fenêtre. La watch
#   hébergée le tire dans son runs/ (une forme refusée n'est pas écrite, un rapport local jamais
#   écrasé) : la page de son injecteur, dans la console, affiche son verdict. Un échec de publication est signalé
#   (« run report … not published ») et ne change ni le run ni son code de sortie.

# Dagorlad, phase (b) (DG-b) — demander un exercice depuis la console, le porter sur Orodruin
#   La console écrit une demande ; elle ne lance rien, n'appelle pas Orodruin, et Imladris n'a aucun droit
#   ni canal de plus (docs/design/console.md, §7 ; docs/design/orodruin-contract.md, « La demande »).
#   1. Dans Dagorlad (/dagorlad), tirer les fils, puis « Request run from Orodruin » : les fils jugés
#      comme Orodruin les jugera ; un fil refusé, rien n'est écrit. La demande va dans
#      ~/.eregion/console/requests/<id>.json (sur Imladris : celui de la VM). La page donne la commande et
#      dit quels fils demanderont le nom de leur cible ; elle ne prend aucun nom.
#   2. Sur ton poste :
make orodruin-exercise REQUEST=r-20261030T075200Z-a1b2c3 [DRY_RUN=1] [REQUEST_FROM=local]
#      Ou un drill (DG-d, docs/dagorlad.md, « Garder et rejouer un drill ») : la demande s'écrit sur ton
#      poste, depuis le drill de l'instance (Imladris, ou REQUEST_FROM=local), sinon celui livré (drills/) :
make orodruin-exercise DRILL=<nom> [TARGETS=<vm>,<vm>…|all] [DRY_RUN=1] [REQUEST_FROM=local]
#      - DRILL vérifié avant toute commande (a-z, 0-9, -) ; DRILL, TARGETS et DRILL_VMS jamais lus de
#        l'environnement ; un drill de l'instance qui est un lien : refusé, jamais suivi ni remplacé par le
#        drill livré ; DRILL_VMS=<liste.json> lit les VM d'une liste (tests, poste sans accès Azure), dit ;
#      - ses fils posés sur les VM inscrites lues maintenant par Azure, avec ton identité
#        (AZURE_SUBSCRIPTION_ID, EREGION_BENCH) ; un drill livré attend TARGETS — sans lui, refusé, les
#        candidates de chaque fil listées ; un nom que porte plus d'une VM inscrite : refusé, ses VM dites
#        par leur groupe ; chaque fil jugé comme le plan le juge (un refusé : rien) ;
#      - puis comme REQUEST= : affichée, les noms tapés, [y/N], Orodruin.
#      - REQUEST vérifié avant toute commande (r-<heure UTC>-<6 hex>), jamais lu de l'environnement ;
#      - la demande tirée d'Imladris par SSH, sa clé d'hôte vérifiée par son empreinte : HOST_SSH_FINGERPRINT
#        est exigée (sans elle, rien n'est fait — jamais accept-new pour ce qui fait agir Orodruin) ;
#        REQUEST_FROM=local : la console de ce poste (make glorfindel-start), sans SSH vers Imladris ;
#      - portée à Orodruin par SSH, sa clé d'hôte vérifiée par ORO_SSH_FINGERPRINT, toujours exigée
#        (V-32, SEC14 ; make orodruin-fingerprint la lit par Azure) ;
#      - relue par son seul lecteur (un champ de plus : refusée, rien n'est envoyé), affichée fil par
#        fil : rang, technique ou panne, cible, groupe, DESTRUCTIVE ;
#      - pour chaque fil destructif, ou dont personne n'a dit qu'il ne l'est pas (A0) : taper le nom de
#        la VM, tel qu'Azure l'écrit. Un autre nom, ou « n » à la confirmation : rien n'est envoyé ;
#      - DRY_RUN=1 s'arrête là et affiche le scp et le ssh qu'il ferait ;
#      - sinon : la demande et les noms tapés (à part, <id>.typed.json) copiés dans ~/requests/
#        d'Orodruin, puis python -m eregion_core.exercise_runner lancé dans l'image des injecteurs.
#   3. Sur Orodruin, dans ton terminal : le verdict du contrat (passive : refusée, ses codes), chaque
#      fil jugé avec les codes de la console (zone_forbids, not_enrolled, outside_scope, no_watch,
#      no_engine, over_cap… ; typed_name : nom absent ou autre que celui qu'Orodruin lit). Un fil
#      refusé : rien ne part. Puis les fils l'un après l'autre (annatar wire, gothmog run --request) :
#      avant chacun, le plafond restant à la demande entière (EREGION_MAX_INJECTIONS appels et
#      EREGION_MAX_RUN_S pour toute la demande), la watch, la cible relue (inscription, zone), le nom ;
#      une VM dont la panne n'a pas vérifié son retour ne prend plus de fil (not_returned) ; une VM
#      isolée par Glorfindel est attendue 20 min au plus, puis son fil est sauté (isolated) — jamais
#      levée. Code de sortie 0 si chaque fil a tourné, 1 sinon.
#   4. La console : chaque fenêtre porte l'identifiant de la demande (Runs) ; Orodruin publie son
#      verdict et le statut de la demande dans le canal (orodruin/…), la watch d'Imladris les tire dans
#      runs/orodruin/ ; la page les relit (« Orodruin: armed », ou « unknown here » sans eux).
#   « Stop all » (le bouton de Dagorlad) : la commande make orodruin-kill, ce qu'elle arrêtera (les
#   fenêtres ouvertes et leurs cibles) et ce qui reste en vol. La console ne révoque rien.

# Le drill de la semaine (DRL1a, docs/design/drill-banc.md) — le minuteur d'Orodruin, armé par Jonathan
make orodruin-drill-check [DRILL=banc-hebdo TARGETS=VM_NAME] [DAYS=tue,fri AT=19:00]   # à blanc, rien n'est écrit
make orodruin-drill-arm DRILL=banc-hebdo TARGETS=VM_NAME [DAYS=tue,fri AT=19:00]   # Jonathan seul ; plusieurs : VM_A,VM_B ; jamais TARGETS=all
make orodruin-drill-disarm                                                              # ne lit ni DRILL ni TARGETS
#   - check : le drill relu dans l'image d'Orodruin (son empreinte, son schedule), le contrat, la watch, le
#     permis, les cibles (zone, isolation, état), le démarrage planifié de DRL1c, l'armement sur le disque ;
#     ce que ferait la prochaine occurrence et quand. Aucune écriture, ni sur Orodruin ni sur Azure.
#   - arm : refusé avant toute écriture sans le démarrage planifié, ou s'il ne réveille pas Orodruin à
#     l'heure du drill moins 20 min (« apply first ») ; puis l'armement (~/drill/armed.json, 600), les
#     unités systemd (eregion-drill.timer, eregion-drill.service) posées par SSH, le minuteur activé, le
#     permis écrit dans le canal, le démarrage planifié activé, le pouls « armed » — chaque pas dit ; un
#     pas en échec : partiel, dit, rien d'après ; après l'écriture de l'armement, le minuteur est d'abord
#     arrêté, et c'est dit (DRL2e). Refusé dans la session d'un lot (EREGION_AGENT_SESSION, un worktree
#     de .claude/worktrees/).
#   - disarm : le minuteur et ses unités, l'armement, le permis, le démarrage planifié, le pouls
#     « disarmed » ; chacun dit, une erreur si l'un manque. Orodruin éteinte ou injoignable : ses deux pas
#     sur Orodruin dits manqués, le reste fait quand même (une occurrence refuse alors sans permis).
#   - Le rythme (DRL2b, docs/design/drill-rythme.md) : DAYS et AT ensemble, ou aucun (le rythme du
#     fichier, comme avant) ; hors du plafond de l'image, refus avant toute écriture, sa raison dite. Le
#     check juge le rythme donné, sinon celui de l'armement, sinon celui du fichier, et le dit. L'armement
#     refuse un rythme dont le plus long écart, plus un jour, dépasse la rétention du canal (sortie
#     channel_retention_days d'abord ; RETENTION=<jours> seulement si l'état est illisible, sinon dit et
#     non jugé, DRL2e) ; le coût est dit, jamais une garde.
#   - DRILL, TARGETS, DAYS, AT et RETENTION sur la ligne de commande, jamais de l'environnement ni d'un
#     MAKEFLAGS ou d'un GNUMAKEFLAGS exporté : celui-ci est refusé s'il porte une affectation (un blanc
#     échappé, NOM\ =valeur, un saut de ligne ou un $ compris ; DRILL_VMS= aussi, refus prudent), et make
#     -e ou --eval aussi (DRL2e, DRL2f ; Linux seulement ; un make récursif, ou un MAKELEVEL exporté dans
#     le shell, n'est pas jugé). Sous make -i aussi : la garde et l'appel dans un seul shell (DRL2g) ;
#     et make -i est refusé, pour toutes les cibles, à la lecture du Makefile, un MAKEFLAGS affecté
#     sur la ligne de commande aussi (MKI1), make --eval aussi, d'abord (MKI2). La
#     garde protège d'un accident ; contre un environnement hostile, ce
#     n'est pas une frontière : un MAKEFILES exporté
#     change le Makefile avant elle, un SHELL= ou un MAKELEVEL= venus de MAKEFLAGS entrent dans sa ligne
#     avant son refus. Le désarmement n'en lit aucune et n'a pas de garde : ni
#     un AT exporté, ni TARGETS=all ne l'arrêtent. Le démarrage planifié : la sortie Terraform
#     drill_autostart_id, lue par terraform output -json (absente : « no scheduled start » ; l'état
#     illisible : une erreur, jamais une absence) ; AUTOSTART=<id> pour la donner.
#   - make orodruin-kill désactive aussi le démarrage planifié (juste après la révocation), supprime le
#     permis et écrit le pouls « disarmed (killed) » ; make orodruin-down dit que l'armement est perdu.
#   - Le démarrage planifié (DRL1c, infra/orodruin/drill_autostart.tf) : une Logic App, posée par
#     make orodruin-plan puis make orodruin-lock (Jonathan), déployée Disabled ; elle réveille Orodruin
#     à drill_autostart_at, chaque jour armé (tue 18:40 UTC, le drill moins 20 min ; "tue,fri 18:40" pour
#     DAYS=tue,fri AT=19:00). Un apply ne l'active jamais ; s'il la
#     redéploie (une heure ou des jours changés), il la remet Disabled (à mesurer) : réarmer. Orodruin s'éteint chaque jour à
#     23:00 UTC (le planning DevTest, qui désalloue), drill ou non : une session plus tardive est coupée.

# Campagne (kill-chain générative + rapport IA0) — depuis Orodruin, sur le modèle de gothmog
make orodruin-campaign-plan CAMPAIGN_TARGET=<resource_id de la VM inscrite> [CAMPAIGN_MAX=5]
#   BL1 (#280) : CAMPAIGN_DECLARED=annatar/campaign/declared/bl1-reponse.yaml — exactement les
#   techniques déclarées, dans leur ordre, vérifiées contre le catalogue (bibliothèque publique,
#   implémentée, non destructive ; zone bench, mode non_disruptive) ; le planner n'y choisit rien.
#   La session de banc pas à pas : docs/banc-bl1.md. Après la campagne :
#   make imladris-containment CAMPAIGN=<id> [FAULT_RUNS=<run Gothmog>]   (sur Imladris)
#   make campaign-containment CAMPAIGN=<id> [FAULT_RUNS=…] [JSON=1]               (ici, runs/)
#   — le temps pour contenir et la part contenue seule (docs/analysis.md), lecture seule.
#   Planifie une kill-chain depuis le catalogue (annatar campaign plan) et rend un id. Le planner
#   choisit, le synthétiseur assemble : une entrée engine: atomic (T1136.001) devient une expérience
#   E1 (aucune étape, engine_ref résolu au plan contre les atomics de l'image, sondes comprises) ;
#   une entrée local-script devient un scénario de script. Le moteur de l'entrée fait foi (jamais de
#   repli script pour un atomic). Une entrée atomic sans engine_ref valide ou sans sondes n'est pas
#   synthétisée. Le plan ne dépend ni de jsonschema ni de schemas/ (absents de l'image) : il valide
#   l'expérience comme le run la lira (parser + sondes du moteur atomic) ; le schéma E1 est vérifié
#   par les tests. Une entrée destructive (atomic ou script) demande --allow-destructive et un
#   safe_target. Manifeste et scénarios dans ~/runs/glorfindel/campaigns/<id>/ (bind-monté). La commande n'est
#   pas répétée à l'écran (CAMPAIGN_TARGET porte l'abonnement).
make orodruin-campaign-run CAMPAIGN=<id>     # joue la campagne (la watch d'Imladris répond selon le mode de chaque VM : gondolin non_disruptive) ; refusée sans watch vivante (V1)
#   Chaque run passe par le moteur de son expérience (atomic ou script) ; sa détection (detected/
#   missed/unknown) et sa latence (#157) arrivent dans le manifeste, comme pour un run seul. Le reset
#   entre scénarios (glorfindel reset) n'est pas dans l'image d'Orodruin : le lanceur glorfindel y
#   est (pip install -e ".[annatar]" installe tous les [project.scripts]) mais pas le paquet, qui
#   n'est pas copié. Le runner teste donc le paquet (find_spec), puis le lanceur : s'il manque l'un
#   ou l'autre, le reset est sauté proprement (ni appel, ni échec, ni écriture) et le manifeste le
#   note (scenarios[].reset : reset, skipped: …, ou failed: exit <code> si un glorfindel installé
#   sort en erreur).
#   Le rapport s'écrit sur Imladris, pas sur Orodruin (#167, 21/10 : code, tests et mutants M126–M149,
#   M159–M169, M180–M188 écrits, pas encore mesuré sur le banc). Orodruin n'a ni chromadb ni litellm. Avec
#   EREGION_EXERCISE_CHANNEL (orodruin.env), la fin de la campagne publie son manifeste et le
#   rapport de chacun de ses runs dans le conteneur des fenêtres (campaigns/<id>/…), sans rien
#   d'autre et sans droit nouveau. La campagne affiche l'id publié et, pour une campagne done, où
#   le rapport s'écrira ; pour une autre (aborted), elle renvoie à make campaign-report. Un run
#   exécuté sans rapport à publier (campaign run --runs-dir X : les rapports de run restent dans
#   runs/) est signalé, et le rapport sur Imladris n'est pas annoncé : Imladris l'attendrait sans fin. Un
#   échec de publication est signalé et ne fait pas échouer la campagne. Avec --no-report
#   (annatar campaign run), la campagne n'est pas publiée non plus : Imladris n'en écrit pas le
#   rapport. L'image d'Orodruin doit être reconstruite pour écrire l'attack_time dans le rapport
#   de chaque run : sans lui, aucune décision de la watch n'est rattachée au run.
make imladris-campaign-report CAMPAIGN=<id>          # lit runs/glorfindel/campaigns/<id>/report.md sur Imladris
#   (à défaut, son report.error). Le thread campaign-report de la watch hébergée tire la campagne
#   toutes les 30 s et écrit report.md une fois, quand elle est done et que le rapport de chaque run
#   exécuté est arrivé, seulement pour une campagne tirée du canal (marqueur .pulled). Les
#   décisions viennent des watch-*_debug.jsonl d'Imladris (règle de #157 bornée par la fenêtre du run,
#   docs/analysis.md). Un run détecté (ou de détection inconnue) sans décision retrouvée fait
#   attendre le rapport jusqu'à la fin de sa fenêtre (grâce comprise), ou 15 min après la fin de
#   la campagne sans fenêtre, plus 10 min pour que le cycle écrive sa décision : environ 25 min
#   après la fin de la campagne. Sans attack_time ou sans resource_id, aucune attente (rien ne pourra
#   être rattaché). Ensuite, le rapport dit pourquoi la décision est inconnue ; il donne action,
#   confiance et escalade pour les décisions retrouvées. Un tirage des fenêtres en échec reporte
#   le rapport au tirage suivant ; un tirage en échec n'est journalisé qu'une fois tant qu'il dure. En cas d'échec (une réponse du modèle
#   sans appel d'outil compte), 3 essais au plus, puis abandon signalé dans make
#   imladris-logs ([campaign-report]). Le compteur d'essais vit aussi en mémoire : effacer
#   report.error ne suffit pas à relancer : redémarrer la watch (docker restart eregion-watch
#   sur la VM) ou lancer la commande à la main ci-dessous. Index campaign_runs dans
#   ~/.eregion/analysis sur la VM (monté dans le conteneur ; montage et image au prochain
#   redéploiement d'Imladris). À la main, sur la VM, si le rapport automatique a été abandonné :
#     docker exec eregion-watch python -m analysis.campaign_report runs/glorfindel/campaigns/<id>
#   D-2 (#184) : le rapport se compare à la campagne précédente, choisie dans l'index. Pour y
#   verser les campagnes passées (idempotent, aucun appel au modèle), sur la VM :
#     docker exec eregion-watch python -m analysis.campaign_index --all runs/glorfindel/campaigns
#   quand aucun rapport n'est en attente (le fil campaign-report écrit dans le même index
#   chromadb) : la liste de hosted_report.ready doit être vide —
#     docker exec eregion-watch python -c "from pathlib import Path; from analysis import hosted_report as h; print([p.name for p in h.ready(Path('runs/glorfindel/campaigns'))])"
#   (en local : python -m analysis.campaign_index --all runs/annatar/campaigns ; docs/analysis.md)
annatar campaign plan --target <resource_id> [--llm]   # en local (banc) ; --llm pour le planner LLM
#   DG-e : écrit aussi le drill de la campagne (auteur annatar), annatar-<id>.yaml à côté du
#   manifeste — à coller dans Dagorlad, « Import YAML », puis « Save as drill » (docs/dagorlad.md)
annatar campaign run <campaign_id> --yes               # ratifie le budget/scope et exécute
#   L'arrêt d'une campagne (KS1, #648) : le runner relit le kill_switch de son manifeste (lecteur
#   borné de runs/, SEC-A1) avant chaque run et avant chaque écriture du manifeste ; un arrêt vu
#   est gardé (collant), jamais écrasé par ce que le runner réécrit — un kill_switch posé pendant
#   un run arrête la campagne avant le suivant. true : la campagne s'arrête (« aborted », code 1).
#   Un manifeste absent (effacé du dehors : le runner ne le laisse jamais absent), refusé (un tube,
#   un lien, plus de 1 Mio) ou illisible (pas du JSON, imbriqué trop profond, une erreur d'E/S, pas
#   un objet, un kill_switch ni true ni false, null compris) l'arrête aussi (échec fermé) ; un arrêt
#   vu pendant le dernier run aussi. La raison est dite une fois dans la sortie et inscrite au
#   manifeste (stop_reason) ; le dossier d'une campagne effacé en cours de route n'est jamais recréé.

# Simulation locale sans Azure — les signaux d'un run dans un fichier temporaire, puis
# `glorfindel respond <fichier> --dry-run` (pas de watch, pas runs/ : SEC3) ; une clé de modèle
make annatar-simulate
make annatar-simulate-gap

# Variables d'environnement
ANTHROPIC_API_KEY=...               # requis si provider Anthropic (défaut)
OPENAI_API_KEY= / MISTRAL_API_KEY= / GEMINI_API_KEY=...   # la clé du fournisseur du modèle (eregion_core/models.py, PROVIDER_ENV ; Gemini depuis DEP7 : gemini/<modèle>, Google AI Studio)
GLORFINDEL_LLM_MODEL=...            # ex: ollama/llama3.1, openai/gpt-4o, azure/gpt-4o (défaut : anthropic/claude-sonnet-5-5, eregion_core/models.py)
ANNATAR_LLM_MODEL=...               # planificateur de campagne d'Annatar (défaut : anthropic/claude-sonnet-4-6 — claude-sonnet-5-5 refuse ce prompt, 19/10)
EREGION_ANALYSIS_MODEL=...          # IA d'analyse, rapport de campagne (défaut : anthropic/claude-haiku-5-5 — un autre modèle que Glorfindel ; celui de Glorfindel est refusé, IA1) ; passé à la watch par docker-compose.yml (rapport écrit sur Imladris, #167) et recopié dans host.env par host_env.py (IA1) ; le conteneur d'Annatar reçoit aussi GLORFINDEL_LLM_MODEL, pour que le refus y voie le vrai modèle de Glorfindel
EREGION_ANALYSIS_INDEX=...          # index campaign_runs du rapport de campagne, un fichier SQLite (défaut : ~/.eregion/analysis/index.sqlite, MEM3 ; refusé dans ~/.glorfindel, IA1 ; sur Imladris, le disque de la VM, monté)
EREGION_ANALYSIS_TIMEOUT_S=300      # borne d'un appel au modèle d'analyse (rapport de campagne), par tentative (défaut 300 ; illisible, ≤0, >3600 → 300) ; passée aux conteneurs (x-env) et à l'image d'Annatar ; sur Imladris, à poser à la main dans host.env (host_env.py ne la recopie pas)
GLORFINDEL_LLM_BASE_URL=...         # endpoint self-hosted/Ollama (ex: http://localhost:11434)
GLORFINDEL_WEBHOOK_URL=...          # Slack/Teams/Discord webhook — escalades ET actions autonomes
                                    # Discord : https://discord.com/api/webhooks/<id>/<token>/slack
DISCORD_BOT_TOKEN=...               # Bot Discord interactif (fils par VM, boutons Acquitter/Commande) ; le conteneur du bot seul (M-3)
DISCORD_CHANNEL_ID=...              # ID du channel (clic droit → Copy Channel ID) ; avec DISCORD_BOT_TOKEN, la watch et la console laissent les cartes au bot (webhook muet) ; seul, il ne fait taire rien
DISCORD_PING_ROLE=...               # ID du rôle à pinger à l'ouverture d'un fil, et à chaque action prise seule (sa carte à juger, JUG1) (optionnel)
DISCORD_ALLOWED_USERS=111,222       # M-3 : ids des utilisateurs qui peuvent cliquer les boutons des cartes
DISCORD_ALLOWED_ROLES=333           # M-3 : ids des rôles autorisés ; les deux vides → tous les boutons refusent (fermé par défaut), refus journalisé
EREGION_OPERATOR_OBJECT_ID=...      # NT1 : never_target (eregion_core/never_target.py), à la watch seule (plan d'identité, IR1a) ; recopiée dans host.env ; source : terraform -chdir=infra/orodruin output -raw operator_object_id ; vide → liste illisible, tout verbe une étape de l'humain
EREGION_PROTECTED_IDENTITIES=...    # NT1 : idem ; source : output protected_identities d'Orodruin, plus identity_executor_object_id d'Imladris (« L'exécuteur d'identité », geste 6)
EREGION_IDENTITY_EXECUTOR_CLIENT_ID=...  # NT1 : idem ; source (IR1ci) : l'application d'identity dans le tenant de test, make -s dir-tenant-output NAME=dir_tenant_identity_client_id, en fenêtre B (vide : exécuteur non appliqué) ; à la watch et à identity
EREGION_DIR_TENANT_NEVER_TARGET=...  # IR1ca : never_target du tenant de test (eregion_core/never_target.py, of_tenant), à la watch seule, pour le plan d'une carte de `dir_tenant` : pour identity, le lecteur de la watch et l'injecteur, l'object id de l'application, son client id ET l'object id de son principal (les trois : le plan ne laisse une désactivation à l'exécuteur que s'il les a tous lus, et compare chacun), pour le compte de la fenêtre B son object id (toute faite : make -s dir-tenant-output NAME=dir_tenant_never_target, en fenêtre B, IR1cc), séparés par des virgules ; s'ajoute à la liste du tenant réel ; vide ou un élément qui n'est pas un id → toute identité du tenant de test refusée, chaque étape celle de l'humain. Passée à la watch et à identity par docker-compose.yml, copiée dans host.env par host_env.py (IR1ci) ; source : make -s dir-tenant-output NAME=dir_tenant_never_target, en fenêtre B
EREGION_IDENTITY_QUEUE=1            # IR1cd : l'interrupteur de la file d'identité (eregion_core/identity_queue.py), « 1 » seulement, éteint par défaut (Q9.5) ; à la console (son dépôt) et à identity (sa relève) ; ni EREGION_ACTION_QUEUE ni EREGION_RESTORE_QUEUE ne l'allument ; jamais au bot, qui ne demande aucun verbe d'identité (docs/design/reponse-identite.md, §9.14)
EREGION_IDENTITY_KEY=ed25519:...    # IR1cf : la clé publique d'identity (~/.eregion/identity/identity_ed25519, tirée à son premier démarrage ; la ligne toute faite : make imladris-identity-key, dite aussi dans son journal au démarrage) ; épinglée par qui lit ses reçus et son statut (runs/identity/, domaine eregion.identity-executor/1) : la watch (IR1d, qui accorde chaque écriture d'Entra sous l'identité d'identity à son reçu ; vide → chaque écriture une carte critique, dit), la console (IR1ce), qui dit sur la carte ce qu'identity a fait d'une demande ; vide, la carte dit qu'elle ne lit aucun reçu ; host_env.py --check refuse une clé illisible, et avertit sans refuser d'une clé vide sous l'interrupteur allumé (EREGION_IDENTITY_QUEUE=1 : chaque écriture une carte critique à la watch, aucun reçu lu à la console ; la ligne : make imladris-identity-key, puis make imladris-push) ; jamais chez identity lui-même
EREGION_RULE_CANARY_APPID=...       # CAN2 : l'appid du principal du canari azurerm (l'inscription eregion-canary, par le filtre exact `displayName eq` d'`az ad app list`, écrite par le shell dans host.env : le geste et ses vérifications, `infra/glorfindel-host/README.md`, « Le canari azurerm (CAN2) »), à la watch et à la console ; recopiée dans host.env ; la copie du banc de nsg-change-outside-glorfindel écarte avec lui les runs du canari dans rg-eregion-canary, celle d'entra-sp-unusual-signin ses connexions OIDC (CAN3) ; vide ou pas un GUID → la règle livrée tourne (dit)
EREGION_ENTRA_MSI_ACTOR_ID=...      # MID1 : l'object id du principal « Managed Service Identity » du tenant, à la watch seule ; l'adaptateur d'Entra écarte d'entra-credential-added, compté, le certificat qu'Azure pose sur une identité managée qu'il crée (jamais par le nom) ; recopiée dans host.env ; vide → rien n'est écarté, dit ; pas un GUID → host_env.py --check refuse (le geste : « Le principal Managed Service Identity (MID1, #981) »)
EREGION_ORODRUIN_PRINCIPAL_ID=...   # SLF2 : l'object id du principal de l'identité managée d'Orodruin (terraform -chdir=infra/orodruin output -raw principal_id), à la watch seule ; elle écarte de data-exfiltration-blob, comptées, les écritures d'Orodruin dans son canal d'exercices (cette identité, le conteneur d'EREGION_EXERCISE_CHANNEL, son compte ; jamais par l'adresse) ; écrite dans host.env par le shell ; vide → rien n'est écarté, dit ; pas un GUID → host_env.py --check refuse (le geste : « L'identité d'Orodruin (SLF2, #1010) »)
# L'atelier dans Discord (N1, docs/atelier-discord.md) — à part de la défense : jamais sur Imladris, host_env.py ne les recopie pas
EREGION_DISCORD_WEBHOOK_CI=...              # webhook de #ci (secret GitHub : notify.yml)
EREGION_DISCORD_WEBHOOK_AGENTS=...          # webhook de #agents (poste de l'opérateur : hooks d'elrond)
EREGION_DISCORD_BOT_TOKEN=...               # le bot « Eregion », celui de l'atelier (pas celui de Glorfindel) : fils du forum #lots et leurs étiquettes
EREGION_DISCORD_LOTS_FORUM=...              # id du forum #lots
EREGION_DISCORD_ROADMAP_CHANNEL=...         # id du salon #roadmap : le message de la feuille de route (N2, secret GitHub : roadmap.yml)
EREGION_DISCORD_WEBHOOK_DEPLOY=...          # webhook de #deploy : copié sur Imladris par make imladris-cd-install (~/.eregion-cd/discord.env, H1)
EREGION_DISCORD_MENTION=...                 # id de l'utilisateur que mentionnent les pings de #agents
                                    # sur le poste : ~/.config/eregion/discord.env (600) si l'environnement ne les a pas
GLORFINDEL_AZURE_CLIENT_ID=…        # V-17 : le principal de la watch (et …_SECRET) ; EREGION_CONSOLE_AZURE_CLIENT_* la console,
                                    # GLORFINDEL_BOT_AZURE_CLIENT_* le bot ; vides : aucun principal de service (l'identité managée de la VM s'il y en a une), jamais AZURE_CLIENT_* (SEC11)
HOST_SSH_FINGERPRINT=SHA256:…       # V-32 : l'empreinte de la clé d'hôte d'Imladris, lue sur la VM par Azure (make imladris-fingerprint) ;
                                    # exigée (SEC-C) : sans elle, aucune commande ne part vers Imladris, jamais accept-new
                                    # (infra/glorfindel-host/README.md, « SSH ») ; HOST_KNOWN_HOSTS : son fichier (~/.eregion/h0_known_hosts)
ORO_SSH_FINGERPRINT=SHA256:…        # V-32 (SEC14) : celle d'Orodruin, lue sur la VM par Azure (make orodruin-fingerprint) ; exigée par
                                    # toute commande vers Orodruin, jamais accept-new ; ORO_KNOWN_HOSTS : ~/.eregion/orodruin_known_hosts
GLORFINDEL_KEEP_ISOLATED=1          # restore --keep-isolated (LEV3) : une retenue de la levée pour la watch de cet hôte,
                                    # quand elle tient l'isolement ; sinon rien d'écrit ici (la poser sur la console d'Imladris)
GLORFINDEL_ISOLATION_TTL_H=4        # TTL isolation (défaut 4h) : au-delà, une carte ttl_exceeded — jamais de levée automatique ;
                                    # 0 : toutes escaladées tout de suite (comme check-ttl --ttl 0, l'option prime) ; négatif ou illisible, ou infini :
                                    # check-ttl refuse (code 1, rien d'escaladé), la watch le dit au démarrage et garde 4 h (TTL1)
GLORFINDEL_RECOVERY_INTERVAL_S=60   # REC1 : la watch relit sur Azure la reprise des VM qu'elle a isolées (0 : jamais) ;
                                    # GLORFINDEL_RECOVERY_GRACE_S=300 (un job fini depuis moins attend), _START_WAIT_S=600
                                    # (VM arrêtée au-delà : une carte)
GLORFINDEL_DOOR_FACTS_INTERVAL_S=900  # LEV2 : la watch relit qui a agi sur chaque VM isolée, et ses droits, pour la
                                    # carte d'isolement — pour information (0 : jamais) ; la règle de LEV3 relit à la levée
GLORFINDEL_INJECTOR_PRINCIPALS=oid  # LEV3 : l'identité d'Orodruin (la sortie principal_id d'infra/orodruin, dans host.env) ;
                                    # vide : aucun exercice n'est jamais prouvé, chaque restore suit la règle d'un incident réel
                                    # (la watch le dit une fois au démarrage). INJ1 : copiée par host_env.py depuis le .envrc
                                    # (make orodruin-principal l'imprime), des GUID séparés par des virgules, sinon refusée
                                    # (la variable nommée, jamais la valeur) ; « L'identité d'Orodruin pour la levée (INJ1) »
EREGION_INJECTOR_OBJECT_ID=oid      # WHO2 : l'identité d'Orodruin sur une carte du plan de contrôle (la même valeur, sortie
                                    # principal_id d'infra/orodruin) ; la carte la nomme « Orodruin (injector host, <id>) », et
                                    # une opération dans une fenêtre d'exercice n'en est un que si Orodruin l'a faite. Vide ou
                                    # mal formée : aucun injecteur connu, chaque carte du plan de contrôle dans une fenêtre est
                                    # réelle (la carte dit pourquoi). À la watch seule ; copiée par host_env.py, sinon refusée
                                    # (la variable nommée, jamais la valeur) ; « L'injecteur sur une carte (WHO2) »
EREGION_STRATUS_SUBSCRIPTION=sub    # WSUB1 : l'abonnement dédié du moteur Stratus (un GUID, la même valeur qu'orodruin.env) ;
                                    # une opération du plan de contrôle rangée sur aucune VM, sur cet abonnement, dans une
                                    # fenêtre du moteur, n'est un exercice que si le moteur l'a faite. Vide, pas un GUID, égal à
                                    # AZURE_SUBSCRIPTION_ID ou à un abonnement protégé : rien n'est marqué (dit au journal) ;
                                    # --check refuse les deux derniers ; « Le moteur Stratus et son abonnement dédié (WSUB1) ».
                                    # La console la lit aussi (STP3) : la vue Runs tient cet abonnement pour inscrit, sans
                                    # jamais l'afficher ; même règle, une config refusée laisse « Not enrolled »
EREGION_STRATUS_OBJECT_ID=oid       # WSUB1 : l'object id du principal de service du moteur (lu d'abord) ;
EREGION_STRATUS_CLIENT_ID=appid     # WSUB1 : son application (client id, la même qu'orodruin.env) ; la carte dit « Stratus
                                    # engine (dedicated-subscription injector, <id>) ». Vides ou mal formés : aucun appelant
                                    # n'est le moteur, la carte dit pourquoi ; mal formés, --check refuse
EREGION_PROTECTED_SUBSCRIPTIONS=sub # WSUB1 : les abonnements où le moteur ne s'arme jamais (la même liste qu'orodruin.env,
                                    # des GUID, virgules ou espaces), que la watch refuse comme abonnement dédié (N8) ;
                                    # la console la lit aussi, pour la même règle (STP3)
GLORFINDEL_LIFT_LOG_SETTLE_S=900    # LEV3 : aucun verdict de levée avant la fin du job plus cette marge (lift.log_settle_s ;
                                    # l'environnement prime ; jamais moins que GLORFINDEL_RECOVERY_GRACE_S)
GLORFINDEL_LIFT_SETTLE_S=600        # LEV3 : la porte relue fermée, l'attente avant la levée (lift.settle_s, §4.6)
GLORFINDEL_LIFT_LOOKBACK_DAYS=7     # LEV3 : la lecture de la porte part de ce temps avant le point restauré (lift.lookback_days, ≤ 90)
GLORFINDEL_PROBATION_HOURS=24       # LEV3, LEV4 : la durée de la probation ; à son terme, la watch retire la règle des ports
GLORFINDEL_LIFT_LOCAL_WINDOWS=1     # LEV3 : un poste de développement seulement — une fenêtre locale d'injecteur peut prouver
                                    # un exercice ; jamais sur Imladris (seules les fenêtres tirées du canal y comptent)
GLORFINDEL_ARM_BUDGET_PER_MIN=60    # DOS4 : les appels d'ARM par minute des lectures du dossier, son budget à lui (la
                                    # détection n'y prend jamais) ; refusé, le dossier attend dans son ordre et le dit ;
                                    # 0 : aucune lecture d'Azure du dossier ; sous une passe (7 appels) : relevé à 7, dit
                                    # au démarrage ; illisible ou négatif : 60. Les autres lecteurs d'ARM de la watch
                                    # (LEV2, REC1, réassertion) n'y sont pas comptés. À mesurer (DH14)
GLORFINDEL_LA_BUDGET_PER_MIN=120    # DOS4 : les requêtes KQL par minute de la détection (RulePoller, investigate),
                                    # notées, jamais refusées ni retardées : un seuil ; passé, la watch le dit une fois
                                    # par épisode ; 0 : aucun seuil ; illisible ou négatif : 120. À mesurer (DH14).
                                    # Les deux remplacent GLORFINDEL_DOSSIER_MAX_PER_H (DOS3), qui ne règle plus rien
GLORFINDEL_DOSSIER_LA_BUDGET_PER_MIN=20  # DOS5 : les requêtes KQL par minute du dossier (Perf, Syslog : cinq
                                    # au plus par dossier), un budget à lui (décision du 29/11), jamais celui de la
                                    # détection ; 20 : quatre dossiers par minute ; refusée, le fait dit « not
                                    # composed » et se relit à la passe suivante où ce budget a de la place ; sous
                                    # une passe (5) : relevé à 5, dit au démarrage ; 0 : le dossier ne lit rien de
                                    # Log Analytics ; illisible ou négatif : 20. La watch dit à son démarrage si
                                    # GLORFINDEL_LA_BUDGET_PER_MIN + celui-ci passe 180 par minute (un dixième sous
                                    # la limite de l'identité, environ 200 requêtes en 30 s, tant que la détection
                                    # reste sous son seuil)
GLORFINDEL_LOG_SILENT_HOURS=24      # LOGF1 : au-delà de ce nombre d'heures sans journal arrivé, une table du plan
                                    # d'identité (Entra ID) ou du plan de contrôle est « muette » : une carte logs_silent,
                                    # une par épisode et par table (Perf, Syslog… : dans le champ, jamais une carte) ;
                                    # un nombre de 1 à 168, sinon 24, dit dans le journal de la watch. La console le lit
                                    # dans /api/watch/status (silent_after_hours). Une semaine de mesure au banc avant
                                    # de resserrer — « La fraîcheur des journaux ». Depuis LOGF2, AuditLogs et SigninLogs
                                    # n'y sont plus jugées : Entra les juge, par Graph, sinon un repli à 7 jours
GLORFINDEL_GRAPH_BUDGET_PER_MIN=30  # LOGF2 : les lectures de Graph par minute de la fraîcheur (le dernier événement
                                    # d'Entra, $top=1) ; refusée, une lecture est remise d'une minute ; 0 : aucun seuil ;
                                    # illisible ou négatif : 30. Les autres lectures de Graph n'y sont pas comptées
GLORFINDEL_PROM_BUDGET_PER_MIN=30   # PIO1 : les requêtes PromQL par minute de l'espace de travail Azure Monitor
                                    # (process_write_io, qui écrit sous Linux) ; refusée, la lecture est « refusee »,
                                    # dite ; 0 : aucune lecture ; illisible ou négatif : 30. Ni investigate ni decide ne
                                    # la lancent avant ENQ5b : seule la capture au banc la lit
GLORFINDEL_ARM_WRITE_TIMEOUT_S=300  # SEC-H : l'attente d'une écriture ARM (règle, carte, NSG de quarantaine) ; au-delà,
                                    # l'écriture est inconnue, jamais faite : dite en échec, relue au passage suivant
GLORFINDEL_VM_LOCK_WAIT_S=900       # SEC-H : l'attente d'un écrivain derrière le verrou d'une VM ; au-delà, l'écriture est
                                    # refusée et dite (la levée, l'isolation, le blocage, la file d'actions)
GLORFINDEL_REASSERT_INTERVAL_S=60   # L5 : la passe de réaffirmation (ce qu'elle repose, dit ou laisse : la table de
                                    # docs/design/reaffirmation.md) ; illisible : 60 ; 0 ou moins : jamais ; jamais en
                                    # dry-run ni en lecture seule (GLORFINDEL_READ_ONLY=1)
GLORFINDEL_REASSERT_SKIPS_SAID=5    # SEC-H : une VM que la réaffirmation saute (son verrou tenu) autant de passes de
                                    # suite est dite sur une carte, fermée à la première passe qui la relit
                                    # (un redémarrage entre les deux aussi), ou qui ne l'a plus à relire (RSM6)
GLORFINDEL_RESTORE_PRINCIPALS=oid   # REC1 : les principaux qui restaurent (leurs object id seulement, séparés par des
                                    # virgules ; un appId ne compte pas : le jeton délégué d'un utilisateur porte celui de
                                    # l'application par laquelle il s'est connecté — SEC-H, `az ad sp show --id <appId>
                                    # --query id -o tsv` donne l'object id) ; leur Run Command, au journal d'activité,
                                    # prouve la neutralisation ; vide : une carte — docs/glorfindel.md, « La reprise lue sur Azure »
EREGION_CONSOLE_HOSTS=nom,nom       # SEC1 : noms (sans port) sous lesquels la console répond, en plus de localhost / 127.0.0.1 / [::1] ; une
                                    # modification n'est acceptée que de l'origine de la console sous ce nom (compose la passe à la console)
GLORFINDEL_APPROVAL_MAX_AGE_H=2     # âge max d'une carte exécutable en un clic (console, « Approve & execute ») ; nan/inf → 2 ; ≤0 → approbation en un clic fermée
GLORFINDEL_INCIDENT_TTL_S=300       # TTL fenêtre incident
GLORFINDEL_CONFIDENCE_THRESHOLD=0.7 # gate autonomie LLM (défaut 0.7 — en dessous → escalade forcée) ; illisible, hors [0, 1] → tout est retenu ; la base du seuil appris par action (CAL1 : remonté seul par les verdicts, abaissé sur une carte acceptée, jamais sous 0,6)
GLORFINDEL_LLM_TIMEOUT_S=120        # borne d'un appel au modèle de Glorfindel (décision, autoring de règle), par tentative (défaut 120 ; illisible, ≤0, >3600 → 120) ; pas le rapport de campagne : EREGION_ANALYSIS_TIMEOUT_S
GLORFINDEL_DECISION_DRAWS=3         # D-1 : tirages qui doivent s'accorder avant une action disruptive autonome (défaut 3 ; entier de 2 à 10 ; illisible, 1, >10 → toute action disruptive autonome retenue) ; aucun tirage de plus en human_only ; la watch réserve ces tirages à l'admission de chaque décision (PRT1) : au-delà de 4, la place des graves, la borne de 10 appels par minute ne tient plus, les tirages en plus sont comptés après la décision (docs/glorfindel.md, « La file de décision »)
GLORFINDEL_READ_ONLY=1              # creds lecture seule (SP Reader) — mode observe-only ; toute valeur sauf vide/0/false/no/off = lecture seule
GLORFINDEL_OWN_CALLERS=<id>,<id>    # AL1 : identités de Glorfindel sur Azure, en plus des claims de son jeton (jeton d'application : appid/azp et oid ; jeton d'utilisateur, `az login` : l'oid seul — l'appid y est celui de la CLI, commun au tenant, dit une fois) et d'AZURE_CLIENT_ID ; ses écritures (isolation, quarantaine, blocage) dans le journal d'activité ne s'escaladent pas, seulement sur une cible qui est à lui (NSG de quarantaine, règle qu'un état d'isolation ou de blocage nomme — un nom glorfindel-* seul ne suffit pas —, règle du client dont une isolation a décalé la priorité, NIC mise en quarantaine) — son identité sur une autre ressource s'escalade, critique. Glorfindel lancé sous l'identité d'un opérateur écarte aussi les écritures de cet opérateur sur les ressources de Glorfindel ; un seul principal pour Annatar et Glorfindel (option A de .envrc.example) écarte de même celles d'Annatar. Journaux d'Entra ID (C2) : rien n'est écarté sous ces identités, elles y sont marquées (acteur ou cible, critique) ; y ajouter l'objet de l'application de Glorfindel pour qu'un identifiant ajouté à son inscription soit marqué
GLORFINDEL_DISCOVERY_RETENTION_H=8  # rétention d'une VM éteinte dans le registre avant éviction (défaut 8h)
EREGION_EXERCISE_CHANNEL=https://…/exercises  # O1 : canal des fenêtres d'exercice (Orodruin publie, la watch hébergée lit) ; vide → fenêtres locales. Porte aussi les campagnes finies (campaigns/<id>/…, #167) et le rapport d'un run seul (le blob runs/<run_id>.json, tiré sur Imladris dans runs/glorfindel/, #193) ; posé sur la watch, il démarre le thread campaign-report, qui tire les deux
# Orodruin seulement (orodruin.env) : EREGION_CHANNEL_SCOPE (le conteneur, seule attribution hors du banc acceptée),
# EREGION_MAX_INJECTIONS / EREGION_MAX_RUN_S (plafond du contrat), EREGION_BENCH_RG
# Gothmog : EREGION_BENCH_WORKSPACE (Log Analytics du banc pour la sonde Heartbeat, défaut law-celebrimbor-amonsul)
```

Chaque conteneur ne reçoit que ses variables (M-3, `docker-compose.yml`) : les clés des modèles
à la watch seule ; `DISCORD_BOT_TOKEN` et `DISCORD_ALLOWED_*` au bot seul ;
`EREGION_CONSOLE_TOKEN` (et son ancien nom, `GLORFINDEL_WARROOM_TOKEN` ; un nouveau `host.env`
reçoit le nouveau, celui d'Imladris garde l'ancien) à la console seule ;
`GLORFINDEL_WEBHOOK_URL` à la watch et à la console, avec `GLORFINDEL_DISCORD_BOT` (« 1 » si `DISCORD_BOT_TOKEN` est posé, vide sinon,
jamais sa valeur : avec `DISCORD_CHANNEL_ID`, leur webhook se tait) ; à chacun des trois son
principal de service Azure (la watch, « Approve & execute », les boutons Restore / Revert du bot :
« Identités Azure », plus bas ; vide : aucun principal de service — l'identité managée de la VM s'il y en a une —, jamais `AZURE_CLIENT_*`, SEC11) ; les
réglages sans secret aux trois. Une variable nouvelle s'ajoute
dans le bloc de son conteneur, et dans `SECRETS` de `tests/unit/test_glorfindel_host.py` si elle
porte un secret.

Les injecteurs du compose (D1, profils `annatar` et `gothmog`) ont leur bloc, `x-injector` : leur
principal à eux (`ANNATAR_AZURE_CLIENT_ID` / `…_SECRET`, jamais celui de Glorfindel ; vide, pas
d'identité), l'abonnement, les deux canaux et le contrat d'Orodruin (vide : `passive`) ; Annatar
y ajoute `ANNATAR_LLM_MODEL` et `ANTHROPIC_API_KEY` (le planificateur `--llm`), Gothmog
`EREGION_BENCH_WORKSPACE`. Ni webhook, ni jeton du bot, ni jeton de la console.

Plusieurs équipes (D1, `docs/profils/equipes.md`) : `EREGION_INSTANCE` (préfixe des conteneurs,
défaut `eregion`), `EREGION_CONSOLE_PORT` (défaut 7007), `EREGION_RUNS` (défaut `./runs`),
`EREGION_CONFIG` (défaut `./glorfindel-config.yaml`) ; vides, `docker-compose.yml` rend ce qu'il
rendait avant D1 (Imladris lit `eregion-watch`, `eregion-war-room`). `make team-start` les pose, et le
`HOME` de l'équipe, sous `env -i`.

**Aucun test n'écrit dans le dépôt** (HY1). Le garde de `tests/unit/conftest.py`
(`nothing_written_in_the_repository`), armé dès l'import du conftest, collecte comprise, fait
échouer la suite :
- **ce que le processus de test écrit sous le dépôt**, caches à part. Vu : un fichier ouvert en
  écriture, un dossier créé ou retiré, un fichier retiré, renommé ou remplacé (`os.replace`,
  `shutil.move`), un lien (`os.symlink`, `os.link`), des dates ou une taille changées
  (`Path.touch` sur un fichier existant, `os.utime`, `os.truncate`), `shutil.rmtree`,
  `sqlite3.connect`. **Pas vu** : ce qu'une bibliothèque C écrit après l'ouverture (les pages
  de sqlite, une écriture par descripteur, mmap), le store de ChromaDB 1.x (écrit par son cœur
  Rust), un chemin relatif à un
  `dir_fd` ou donné en descripteur, et toute écriture d'un sous-processus sous la racine ;
- **à la racine**, quel que soit l'auteur : un `runs/` nouveau, ou toute entrée nouvelle que git
  n'ignore pas.

Limites connues :
- dans l'arbre principal, un autre processus qui crée à la racine une entrée non ignorée
  pendant la suite (une autre session, un éditeur) la fait échouer à tort ;
- un `TMPDIR` ou un `--basetemp` dans le dépôt fait de chaque `tmp_path` une écriture ;
- `os.makedirs(exist_ok=True)` sur un dossier existant compte comme une écriture, de même qu'un
  `os.remove` d'un fichier absent ;
- seul `tests/unit/` est gardé ;
- un dépôt ouvert par un lien symbolique : les chemins sont comparés tels quels, pas résolus.

**Les passes de la watch finissent avec leur test** (FLK5, #1220). Une passe (`Solo`,
`glorfindel/watch/passes.py` : la vue « Relaxed », la réassertion, les annonces…) qu'un test a lancée
et qui tournait encore après lui relisait les chemins de son module une fois les redirections du
conftest défaites : `relaxed._STORE`, `runs/glorfindel/config/relaxed.json` relatif au dossier
courant, celui du dépôt — HY1 nommait alors le test suivant. La fixture
`watch_passes_end_with_their_test` attend chaque passe lancée par le test avant que `monkeypatch` ne
défasse quoi que ce soit, 10 s au plus en tout ; une passe encore là fait échouer son propre test, par
son nom. Limite : seules les passes `Solo` sont attendues ; les autres fils de la watch (la file de
chaque VM, la file d'actions, les fils des annonces) ne le sont pas.

**La suite ne touche jamais le vrai `~/.glorfindel`, même sur le poste** (HY2, #769). Le 12/11, deux
tests y avaient écrit (DRN2 : `vm_notices.jsonl` avant sa redirection ; JUG2 : `bot_heartbeat.json`,
par un `monkeypatch.undo()` qui défaisait la redirection du conftest), et le garde ne voyait une
écriture là que si le dossier n'existait pas au départ (la CI, jamais un poste).
- **Un `HOME` jetable pour toute la session** (`tests/unit/home_sandbox.py`) : posé à l'import du
  conftest, avant tout module du dépôt (la session refuse de démarrer si l'un est déjà importé, et
  le nomme). Chaque chemin calculé de `HOME`, à l'import ou plus tard, une redirection oubliée,
  un `monkeypatch` défait, vit sous un dossier temporaire ; les sous-processus en héritent. Les
  `XDG_*` du shell sont retirés. Un seul lien vers le vrai `HOME` : `~/.cache/chroma`, le modèle de
  ChromaDB (~80 Mo, CI8, FLK1), créé au premier téléchargement, sous le verrou de FLK1, là où il
  l'était avant. Le processus qui a fait le dossier le retire en fin de session (le lien, jamais sa
  cible). `EREGION_TEST_HOME` et `EREGION_TEST_REAL_HOME` le passent à un worker xdist ; un
  pytest lancé avec un `HOME` à lui fait le sien.
- **Le garde du vrai `~/.glorfindel`** (`nothing_written_in_the_operators_store`) : dans le
  processus de test (chaque worker le sien), toute écriture sous le vrai dossier, vue par l'audit
  de HY1, fait échouer la session et dit le fichier et le test — jamais faussé par un Glorfindel du
  poste, puisque seules les écritures de ce processus sont vues. Et la photographie du dossier
  (noms, tailles, dates, jamais un contenu) avant et après, quel qu'en soit l'auteur : sans dossier
  au départ, un dossier à la fin échoue (le cas de la CI, gardé) ; avec, un fichier créé, changé ou
  retiré échoue quand aucun battement d'un Glorfindel vivant n'a bougé (`watch_heartbeat`, sa copie
  `injectors/watch_heartbeat`, `bot_heartbeat.json`), et n'est que dit (un avertissement) quand l'un
  a bougé.
- **`monkeypatch.undo()` interdit dans les tests** (`tests/unit/test_home_sandbox.py` lit leur code) :
  une fixture qui change un temps prend son `pytest.MonkeyPatch.context()`.

Limites : pendant qu'un Glorfindel du poste tourne, l'écriture d'un sous-processus d'un test n'est
que dite (une photographie ne dit pas qui a écrit) ; une main sur le poste pendant la suite
(`glorfindel unblock`), ou la watch qui écrit un autre fichier pendant une session trop courte pour
qu'un battement bouge, la font échouer à tort ; la suite d'une autre session qui écrirait là fait
échouer celle-ci. Un chemin calculé du vrai `HOME` hors de Python (un `getpwuid`, un chemin écrit en
dur dans un script shell) n'est pas redirigé : le garde le voit, il ne l'empêche pas.

**Une sonde d'agent n'écrit jamais dans le vrai ~/.glorfindel, ~/.eregion ni ~/.annatar** (HY2b, #791 ;
HY2c, #800). HY2 garde la suite ; une
sonde lancée hors d'elle (un pytest sur un fichier hors de `tests/unit/`, un script qui importe
Glorfindel) n'a ni le conftest ni le `HOME` jetable. Le 12/11 vers 23:16 UTC, 52 sondes d'une
relecture, lancées depuis un fichier hors de `tests/unit/`, ont écrit trois fichiers de test dans le
vrai `~/.glorfindel` du poste (`vm_notices.jsonl` et son verrou, un verrou de job de restore). La règle
était dans les prompts ; rien ne la tenait.
- **Le garde, dans le code** (`eregion_core/store_guard.py`) : `eregion_core` l'installe à son import,
  et `glorfindel/__init__.py` comme `eregion_console/__init__.py` importent `eregion_core` en premier.
  Dans une session d'agent seulement, un hook d'audit de Python refuse toute écriture sous le vrai
  `~/.glorfindel`, le vrai `~/.eregion` et le vrai `~/.annatar` **avant qu'elle ait lieu** : une
  `PermissionError` (le code de Glorfindel la reçoit comme d'un disque en lecture seule), et une ligne
  sur stderr, une fois par fichier, qui dit le dossier refusé, le fichier, pourquoi, et quoi faire
  (`HY2b: write refused in the operator's ~/.eregion (…) — an agent session
  (EREGION_AGENT_SESSION). A probe takes a throwaway HOME … or goes into the suite …`, en anglais
  depuis ENG1a). Une sonde qui avale l'erreur est dite quand même.
- **Ce que gardent `~/.eregion` et `~/.annatar`** (HY2c, décision de Jonathan du 13/11) :
  `~/.eregion` tient la clé de signature de la watch (`watch-key/`, SEC19 : le code en tire une s'il
  n'y en a pas), les clés de service de la file signée (`console/`, `bot/`), la file elle-même
  (`watch-queue/`), le jeton de la console, ses demandes d'exercice et ses drills, l'index de l'IA
  d'analyse (`analysis/index.sqlite`, MEM3) ; `~/.annatar`, le `.bashrc` et l'historique du shell d'Annatar. Leurs
  écrivains en Python qui n'ouvrent pas leur fichier par `open` passent par un événement que le hook
  voit : la clé de la watch et celles des services (`eregion_core/watch_key.py` : `os.mkdir`,
  `os.open` en `O_EXCL`, `os.link`, `os.chmod`), les registres et les demandes de la file
  (`channel_reader.write_file` : `mkstemp`, `os.chmod`, `os.replace`), le jeton, un drill, une
  demande d'exercice (`os.open`, `mkstemp`, `os.replace`, `os.link`). Une exception : le jeton de la
  console, relu, est remis en 0600 par `os.fchmod` sur son descripteur
  (`eregion_console/api.py`, `_read_token_file`) ; `located()` ne lit pas un descripteur, c'est déjà
  un « non vu » d'HY2b (une écriture par un descripteur), et c'est sans danger : il ne fait que
  resserrer les droits.
- **Une session d'agent** : `EREGION_AGENT_SESSION` posé (le bloc `env` de
  `~/eregion/.claude/settings.local.json` le donne à chaque session lancée dans `~/eregion` et aux
  sous-agents qu'elle lance, `docs/sessions.md`, SEC12), un dossier courant dans le worktree d'un
  lot (`.claude/worktrees/`), ou un code qui vient d'un worktree (le fichier du garde y est, lancé
  d'ailleurs) : la règle de `scripts/bench_shared.py`. **Sortir du worktree n'est jamais une issue
  pour une sonde** (HY2c) : refusée pour son dossier courant, la ligne le dit à l'opérateur seul, qui
  aurait lancé la commande à la main depuis un worktree (« For the operator alone, if he ran this
  command himself from this worktree: let him run it again outside the worktree. A probe of an agent
  session never leaves the worktree to write there. ») ; refusée pour sa variable ou son code, elle
  n'en dit rien. **Partout ailleurs, rien n'est installé** : le terminal de l'opérateur, ses conteneurs
  (`docker run` ne leur passe pas la variable), la watch, le bot, Imladris et la CI écrivent comme
  avant, sans hook ni coût.
- **Le vrai `~/.glorfindel`, `~/.eregion`, `~/.annatar`** : ceux du dossier personnel que le système
  donne à l'utilisateur (`pwd`), quel que soit `HOME`, tels quels et résolus. Un dossier à côté
  (`~/.eregion-cd`, `~/.eregion-image`) n'est pas gardé. Une sonde avec un `HOME` jetable
  (`HOME=$(mktemp -d) python …`) écrit dans le sien, sa clé de watch et sa file comprises ; le `HOME`
  jetable de la suite (HY2) en est un.
- **Une écriture** : ce que voit l'audit de HY1 (un fichier ouvert en écriture par `open`, `pathlib`
  ou `os.open`, un dossier créé ou retiré, un fichier retiré, renommé ou remplacé, un lien créé, ses
  dates ou sa taille changées, `shutil.rmtree`, `sqlite3.connect`), plus `chmod` et `chown`. Un chemin
  est placé tel quel et résolu (un lien vers le dossier est vu). Un `mkdir` d'un dossier déjà là
  n'écrit rien : il échoue seul (`os.makedirs(exist_ok=True)` passe). Lire n'est jamais refusé.
- **Un magasin qu'une bibliothèque écrit d'elle-même** : la mémoire des cycles (`~/.glorfindel/cycles`),
  que ChromaDB 1.x écrit depuis Rust, hors de la vue du hook. `CycleMemory` appelle
  `store_guard.check(chemin)` avant d'ouvrir ChromaDB : dans une session d'agent, l'ouverture même est
  refusée et dite (l'ouvrir peut déjà écrire), en lecture comme en écriture. C'est le seul écrivain
  natif sous `~/.glorfindel` (relecture de HY2b, tour 1). C'est le seul : l'index de l'IA d'analyse
  sous `~/.eregion`, ChromaDB jusqu'à MEM3 (que `_collection` refusait de même, HY2c), est une table
  SQLite depuis (`~/.eregion/analysis/index.sqlite`, `analysis/run_index.py`) : son ouverture est un
  `sqlite3.connect`, que le hook refuse avant toute page écrite.
- **Ce qui écrit sous ces dossiers sans passer par le garde** (HY2c) :
  - **les recettes du `Makefile`**, des shells (`mkdir`, `touch`, `>>`, `>`), que le garde ne voit
    pas, comme le `>` d'un shell. Ainsi : `annatar-shell` (`~/.annatar/.bashrc` et `.bash_history`) ;
    `glorfindel-start`, `glorfindel-restart`, `glorfindel-dev` et les `docker run` de la watch
    (`WATCH_KEY_DIR` : les `mkdir -p` de `~/.eregion/watch-key`, `bot`, `watch-queue`, `analysis`,
    `console/requests`) ; `imladris-pull` (`~/.eregion/host-backups`) ; `imladris-known` et
    `orodruin-known` (`~/.eregion/h0_known_hosts`, `~/.eregion/orodruin_known_hosts`, par
    `infra/glorfindel-host/known_host.sh`) ; `team-init` (`~/.eregion/teams/<équipe>/`). La liste
    vaut exemples : toute recette qui écrit sous `$(HOME)/.eregion` en est ;
  - **`scripts/published_image.py`** (le binaire de cosign, `~/.eregion/cosign/` ; le plancher d'Orodruin,
    `~/.eregion/orodruin_floor.json`, SEC-C), un script autonome
    qui n'importe aucun module du dépôt ;
  - **`scripts/mobile.py`**, qui écrit lui-même sous `~/.eregion/console-tunnel/` le `known_hosts`
    épinglé et l'échéance du tunnel (`_write` : `os.open`, `os.chmod`, `os.replace`) et y retire des
    fichiers. Il n'importe que `scripts/bench_shared.py`, jamais `eregion_core` : le garde n'y est pas
    installé, mais chacun de ses gestes qui écrivent (`tunnel-install`, `-remove`, `-on`, `-off`)
    refuse lui-même en session d'agent, avant de rien lire (`guard`, `bench_shared.session_refusal`).
- **Le code que la sonde importe** : le garde vaut pour lui seul. L'installation éditable du venv
  pointe vers `~/eregion` : une sonde lancée par le Python du venv, hors d'un worktree et sans
  `PYTHONPATH`, importe le code de `~/eregion`, et le garde n'y vaut qu'une fois `~/eregion` à jour sur
  `main` (l'Orchestre l'avance après chaque fusion).

Le choix : un garde dans le code, pas un hook de Claude Code. Un hook (`PreToolUse` sur `Bash`) voit le
texte d'une commande, pas ce qu'écrit le script qu'elle lance : les 52 sondes du 12/11 étaient
`python <fichier>`, le chemin n'y figurait pas. Le hook d'audit voit l'écriture elle-même, où qu'elle
soit calculée (un module à son import, un chemin écrit en entier, un sous-processus Python qui hérite
de la variable). Il ne demande aucun geste à Jonathan : rien n'est installé dans ses réglages.

Limites (un garde-fou contre l'erreur, jamais contre une session qui le veut : même utilisateur Unix) :
ce qu'une bibliothèque C ou Rust écrit une fois son fichier ouvert, ou d'elle-même, quand son ouvreur
n'appelle pas `check` (les pages de sqlite, une écriture par descripteur, mmap) ; un chemin relatif à un
`dir_fd` ; un processus qui n'importe aucun module du dépôt (un `>` du shell, un script à lui) ; une
session lancée sans les réglages du dépôt et hors d'un worktree. Les tests :
`tests/unit/test_store_guard.py`, sur un opérateur simulé dans tmp (le dossier personnel du système
d'un interpréteur neuf pointé sur `tmp_path`, son code une copie des paquets dans tmp), jamais sur ce
poste ; mutants M5150–M5159, M5190–M5194.

**Les secrets passent par leur nom** (L23, #228). Les cibles du `Makefile` qui lancent un conteneur
(`annatar-run`, `annatar-dry-run`, `annatar-shell`, `glorfindel-watch`, `-list`, `-shell`…)
donnent chaque secret à `docker run` par son nom, `-e AZURE_CLIENT_SECRET`, jamais par sa valeur :
`-e AZURE_CLIENT_SECRET=…` se lisait dans `ps`, l'historique du shell et `make -n`. Le shell de la
recette choisit la valeur (`GLORFINDEL_AZURE_CLIENT_*` seul, jamais `AZURE_CLIENT_*` — SEC11 ;
`ANNATAR_AZURE_CLIENT_*` seul, jamais le partagé — SEC7) et la pose dans l'environnement de `docker run` seulement (`*_AZURE_PICK`, devant
la commande). Le canary, `tests/unit/test_makefile_secrets.py` : chaque cible rendue par `make -n`
avec des secrets factices, aucune valeur sur une ligne de commande ; puis les recettes des
conteneurs lancées contre un faux `docker` (le bon principal dans son environnement, rien dans
ses arguments). Une valeur que le shell développe (`-e NOM="$NOM"`) n'apparaît pas dans
`make -n`, mais bien dans `ps` : le texte rendu refuse aussi `-e NOM=`, `--env NOM=` et, sur une
ligne qui lance ssh, `export NOM=`, pour tout nom de secret. Une cible nouvelle qui passe un secret fait de même.

---

## Identités Azure — un principal par service, au moindre droit (V-17, SEC7)

**La vue d'ensemble** (IDM1) : toutes les identités d'Eregion — celles-ci, Imladris, Orodruin, le
banc, Entra ID, GitHub, Discord, le poste et le téléphone —, leurs droits par type de portée, leur
rotation et leurs schémas, dans [la carte des identités](design/identites.md). Une attribution, un
rôle ou une variable d'identité ajoutés ici prennent leur ligne là-bas : `python3
scripts/identity_map.py check` dit ce qui manque.

Plus jamais `Contributor` sur l'abonnement (`tests/unit/test_azure_roles.py` refuse un
`--role Contributor` ou `Owner` à la portée d'un abonnement dans la doc et les scripts). Trois
services de Glorfindel, trois principaux, chacun avec ce que son code appelle vraiment :

| Service | Ce qu'il appelle sur Azure | Rôles, portée : les groupes inscrits |
|---|---|---|
| la watch | lit (journaux, NSG, NIC, coffre) ; isole, lève, bloque, débloque, instantané — seule, dans son mode ; coupe les sessions d'une VM qu'elle isole | `Reader`, `Log Analytics Reader` (le workspace), **Eregion Glorfindel Response** ; **Eregion Glorfindel Session Drain** sur chaque VM qu'elle défend |
| la console | lit (audit, préparation, jobs) ; ce qu'un humain approuve (isoler, bloquer, instantané, lever, reset) part en **demande signée**, que la watch juge et exécute sous sa propre identité (la file d'actions, son défaut depuis FSD1) | **depuis FS1d : `Reader` et `Log Analytics Reader`**, plus les trois rôles du restore — **Eregion Glorfindel Restore**, **Eregion Glorfindel Restore Neutralize**, **Eregion Glorfindel Restore Staging** — tant que le restore n'a pas d'autre chemin (TOT1) : leur retrait est l'étape bloquante de l'allumage de TOT1 (« Allumer le restore depuis un bouton (TOT1) »), car tant qu'ils restent, une console prise restaure sur Azure sans code (TOT1c) ; **Response** et **Session Drain** se retirent par le geste ci-dessous (« Le retrait des rôles d'écriture de la console et du bot ») ; tant qu'il n'est pas fait, elle les tient encore (leurs lignes ci-dessous) |
| le poste (`make bench-restore`, TOT1e) | restaure une VM du banc depuis le poste de l'opérateur, sous sa paire à lui (« La paire du poste (TOT1e) ») — jamais celle de la console | **Eregion Glorfindel Restore** et `Reader` sur le groupe du banc (et celui du coffre s'il est distinct), **Restore Neutralize** sur chaque VM de `restore_vms`, **Restore Staging** sur le seul compte de transit ; un certificat, sa clé sur le poste seul ; éteint par défaut (`workstation_restore_enabled`) |
| le bot | lit les points de restauration ; son Revert (levée et déblocage) part en demande signée, que la watch exécute ; Restore lançait la CLI, refusée depuis FS1i (`~/.glorfindel` en lecture seule), jusqu'à l'exécuteur de restore (TOT1) | **depuis FS1d : `Reader`**, plus **Restore**, **Restore Neutralize** et **Restore Staging** tant que le restore n'a pas d'autre chemin (TOT1 : retirés à son allumage, étape bloquante) — même geste pour **Response** ; tant qu'il n'est pas fait, il la tient encore |

- **Eregion Glorfindel Response** (`infra/identities/glorfindel-response.json`) : les écritures
  de la réponse, rien d'autre — les droits que l'adaptateur déclare
  (`glorfindel/providers/azure/capabilities.py`, testé contre le fichier), les contrôles liés
  d'une écriture de NIC (IP publique, ASG, équilibreur : à mesurer sur le banc, ci-dessous) et
  le déclenchement d'un instantané du coffre. Jamais un restore, une suppression, une identité,
  un rôle — ni Run Command (SEC11).
- **Eregion Glorfindel Session Drain** (`infra/identities/glorfindel-session-drain.json`, SEC11,
  R-03) : Run Command seul, le droit le plus fort de la watch (une commande en root sur la VM),
  pour couper les sessions déjà ouvertes d'une VM qu'elle isole (`ss -K`, écrit dans le code).
  **Attribué VM par VM, aux VM que Glorfindel défend** (une liste explicite : `session_drain_vms`
  sur Imladris), jamais sur un groupe. Pas le tag d'inscription : il dit où un injecteur peut agir,
  pas ce que Glorfindel défend — bree, jamais inscrite, est la VM du banc qui reçoit de vraies
  attaques. Une VM qui ne l'a pas est quand même isolée ; la coupure est
  refusée, et la carte le dit (« Run Command refusé sur cette VM : le rôle … n'y est pas »), la
  vérification de l'isolation en échec, comme pour toute session restée ouverte. La préparation
  le dit avant (`no_drain`), l'audit aussi (« Isolation permissions », avertissement). Le droit
  est lu sur la VM elle-même (`check_permissions`) ; tenu sur tout le groupe, il est dit comme
  plus que la réponse (`identity_beyond_response`). Sur Imladris, c'est Terraform qui l'attribue
  (`infra/glorfindel-host/session_drain.auto.tfvars`, ci-dessous). **La console aussi** (SEC17,
  relecture) : elle isole dans son propre processus ce qu'un humain approuve (le chemin par défaut en
  `human_only`), et la coupure des sessions part alors sous son identité. Avant SEC17, son rôle
  Restore lui donnait Run Command sur tout le groupe ; elle reçoit la coupure VM par VM, sur les mêmes
  VM que la watch — plus étroit, aucun droit en plus. **Pas le bot** : il n'isole pas (ses boutons
  lancent Restore et Revert, une levée et un déblocage ; le restore neutralise par une Run Command, sous
  « Restore Neutralize », VM par VM). Sur Imladris, la console a
  l'identité de la VM, qui tient déjà la coupure par `session_drain_vms` ; pour la console d'un poste
  sur le banc, le Terraform d'Imladris la donne aussi (`session_drain_principals`, son object id dans
  `principals.auto.tfvars`). La neutralisation avant un restore a son propre rôle, ci-dessous
  (SEC17).
- **Eregion Glorfindel Restore** (`infra/identities/glorfindel-restore.json`) : un restore en
  place depuis le coffre — VM désallouée, disques restaurés par le compte de transit, VM
  redémarrée. **Jamais à la watch** : Glorfindel ne restaure jamais seul, et même un bogue ou une
  décision détournée ne le pourrait pas. Plus Run Command (SEC17) : sur un groupe entier, c'était
  une commande en root sur toute VM du groupe, pour la console et le bot.
- **Eregion Glorfindel Restore Neutralize** (`infra/identities/glorfindel-restore-neutralize.json`,
  SEC17) : Run Command seul, pour rendre inoffensive la dernière commande d'une VM avant l'échange
  de ses disques (un disque restauré rejoue la dernière Run Command au démarrage ; la commande est
  écrite dans le code). **Attribué VM par VM, aux VM que le restore défend** (une liste explicite :
  `restore_vms`, `infra/glorfindel-host/restore.auto.tfvars`, commité), aux principaux qui
  restaurent — la console et le bot (`restore_principals`, leurs object id, hors du dépôt) —,
  jamais à la watch, jamais sur un groupe. Un rôle à part de la coupure des sessions, plutôt que
  « Session Drain » réutilisé : d'autres principaux (la coupure va à la watch, la neutralisation
  jamais), une autre liste qui change sans l'autre, et, sur un hôte où une seule identité tiendrait
  les deux (Imladris), deux attributions distinctes au lieu d'une même attribution que deux listes se
  disputeraient (Azure n'en garde qu'une par principal, rôle et portée). Une VM hors de la liste est
  **restaurée quand même** : la neutralisation y est refusée, la sortie de `glorfindel restore` le
  dit, et la carte de la levée retenue aussi (« Run Command refusé sur cette VM : le rôle … n'y est
  pas »). Imladris n'a jamais ce rôle : il ne restaure pas, et son plan refuse son identité parmi
  `restore_principals`.
- **Eregion Glorfindel Restore Staging** (`infra/identities/glorfindel-restore-staging.json`,
  RST1, #680) : `Microsoft.Storage/storageAccounts/listKeys/action` seul, les clés du compte de
  transit (`restore_staging_storage`). Un restore depuis le coffre vérifie ce droit lié sur le
  compte : sans lui, Azure refuse le déclenchement (403 `LinkedAuthorizationFailed`, mesuré au
  banc le 09/11, le premier restore sous le principal de la console ; le 05/10, l'ancien principal
  partagé avait `Contributor`). **Attribué sur le seul compte de transit**, aux principaux qui
  restaurent — la console et le bot —, jamais sur le groupe (il tient d'autres comptes de stockage,
  et les clés d'un compte sont ses données), jamais à la watch, jamais à l'identité d'Imladris. Un rôle à
  part du rôle Restore, qui va sur des groupes entiers. Sur le banc, c'est le Terraform d'Imladris qui
  l'attribue (`restore_staging_storage`, `infra/glorfindel-host/restore.auto.tfvars`, commité) ;
  ailleurs, la commande ci-dessous. Le restore lit ce droit avant de toucher la VM, comme ceux du
  coffre et de la VM (`docs/azure.md`, « Le restore depuis la console ») : sans lui, il refuse en le
  nommant, la VM ni neutralisée ni désallouée.
- Les **lectures** : `Reader` sur chaque groupe qui tient une VM inscrite, ses NIC, NSG et
  VNet, et sur celui du coffre ; `Log Analytics Reader` sur le workspace. À mesurer sur une
  portée de groupe (ci-dessous) : ce que rendent les listes à l'échelle de l'abonnement
  (`list_all` des NSG et des NIC, le balayage, les adresses privées), et le contexte « qui a
  changé ce NSG » (le journal d'activité de l'abonnement, lu en REST) — l'un ou l'autre peut
  demander `Reader` sur l'abonnement, jamais plus.
- **Les variables** : `GLORFINDEL_AZURE_CLIENT_ID` / `…_SECRET` (la watch),
  `EREGION_CONSOLE_AZURE_CLIENT_ID` / `…_SECRET` (la console), `GLORFINDEL_BOT_AZURE_CLIENT_ID` /
  `…_SECRET` (le bot) ; `EREGION_WORKSTATION_RESTORE_CLIENT_ID` /
  `…_CERTIFICATE_PATH` (la paire du poste, TOT1e : un certificat, le `.envrc` du poste seul, jamais
  `host.env`). **Aucun repli** (SEC11) : vide, un service n'a pas de principal de
  service — l'identité managée de la VM s'il y en a une (Imladris), sinon aucune —, jamais
  `AZURE_CLIENT_*`, le principal unique d'avant, `Contributor` sur l'abonnement là où il traîne
  encore. `make glorfindel-start` (`check-azure-env`) dit chaque service sans paire, et la watch
  le dit à son démarrage (« Identity: no service principal »). C'est ce qui rend vrai « plus
  jamais `Contributor` » : aucun conteneur ne peut le reprendre par défaut.
  - **Une paire va ensemble.** Un `…_CLIENT_ID` posé sans son `…_SECRET` (ou l'inverse) ne fait
    pas un principal : `make glorfindel-start` (`check-azure-env`) dit une paire incomplète, sans
    jamais en dire la valeur.
  - **`AZURE_CLIENT_*`, le venv seulement** : la watch lancée depuis le venv
    (`DefaultAzureCredential`) ; aucun conteneur, ni du compose ni des cibles `make glorfindel-*`
    (`GLORFINDEL_AZURE_PICK`). Y mettre le principal de la watch (`.envrc.example`), jamais celui
    de la console : il restaure. Un restore depuis la CLI du poste prend la paire du poste (TOT1e)
    pour cette commande seulement, le secret de la watch retiré (`env -u AZURE_CLIENT_SECRET
    AZURE_CLIENT_ID=$EREGION_WORKSTATION_RESTORE_CLIENT_ID
    AZURE_CLIENT_CERTIFICATE_PATH=$EREGION_WORKSTATION_RESTORE_CERTIFICATE_PATH glorfindel restore …`,
    `.envrc.example`) — ce que `make bench-restore` fait seul.
    **Une paire vide ne fait pas échouer** (RST1, mesuré au banc le 09/11) : si
    `EREGION_CONSOLE_AZURE_CLIENT_*` n'est pas chargée, la commande reçoit des valeurs vides et
    `DefaultAzureCredential` passe à la suite de sa chaîne — l'identité managée, l'`az login` de
    l'opérateur —, sans le dire. `glorfindel restore` affiche donc son identité (`Identity :` : la
    paire de la console, celle du bot, celle de la watch, une autre, ou aucune paire complète),
    jamais un id ; elle doit dire « la paire du poste » (« the workstation's restore pair »).
  - **Une instance d'équipe** (`team.env.example`) : la paire de sa watch et celle de sa console,
    le même principal `Reader` pouvant servir aux deux.
  - **Les injecteurs ne prennent jamais `AZURE_CLIENT_*`** : `x-injector` dans le compose, et
    `make annatar-*` / `annatar-shell` (`ANNATAR_AZURE_PICK`) ne lisent que
    `ANNATAR_AZURE_CLIENT_*` ; vides, le conteneur rouge n'a pas d'identité
    (`tests/unit/test_makefile_secrets.py`).
  - **`GLORFINDEL_OWN_CALLERS`** (la watch) : les identités de Glorfindel que l'opérateur liste
    (AL1), **sans celles de la console et du bot depuis FS1d** (#1598). Le compose les y ajoutait
    (SEC7) pour que leurs écritures approuvées ne deviennent pas chacune une carte du plan de
    contrôle ; lectrices, elles n'écrivent plus — la watch exécute leurs demandes sous sa propre
    identité, déjà la sienne. Une écriture sous l'identité de la console ou du bot est désormais
    celle d'un autre : une carte, jamais écartée. Deux effets à connaître : (1) tant que le geste
    de retrait n'est pas fait, un restore lancé du poste sous la paire de la console ouvre une
    carte du plan de contrôle (l'appel direct de la console et du bot, qui en ouvrait aussi, est
    retiré depuis FS1e, #1599) ; (2) ces deux identités restent celles de la défense : le compose les
    met dans **`GLORFINDEL_SERVICE_PRINCIPALS`** (la watch seule, depuis leurs `…_CLIENT_ID`), que
    lisent la liste que la réponse d'identité refuse de viser (`eregion_core/never_target.py`) et les
    marques des journaux — dans Entra ID, une connexion ou une écriture sous l'une d'elles est
    marquée `GlorfindelIdentity` (critique), son plan est celui de la défense (renouveler ses
    secrets, jamais la couper par défaut) ; dans l'Activity Log, la carte est marquée. Jamais la mise
    à l'écart d'AL1 : cette variable ne la nourrit pas. Une watch lancée depuis le venv la reçoit de
    `.envrc` (`export GLORFINDEL_SERVICE_PRINCIPALS=$EREGION_CONSOLE_AZURE_CLIENT_ID,$GLORFINDEL_BOT_AZURE_CLIENT_ID`).
  - **Ce que la watch tient de trop est dit** : la préparation lit les droits sur le groupe de
    la VM, et un principal qui tient `deallocate` ou le restore du coffre y reçoit une ligne
    `identity_beyond_response` (information, jamais une retenue) ; la watch le journalise une
    fois.
- **L'exécuteur de restore** (FS1g) : un quatrième service, son id et son certificat
  (`EREGION_RESTORE_AZURE_CLIENT_ID`, `EREGION_RESTORE_AZURE_CLIENT_CERTIFICATE_PATH`),
  destiné à être seul à tenir Restore, Restore Neutralize et Restore Staging ; ses rôles sont
  déclarés dans le Terraform d'Imladris, désactivés par défaut ; il ne restaure que sur le nom de la VM et le
  code à usage unique de l'opérateur, qu'il vérifie seul (TOT1, éteint par défaut, à ne pas allumer avant
  TOT1c, #1792 : « L'exécuteur de restore », plus bas).
- **Les identités lectrices** (FS1d, #1598) : la console et le bot déposent une demande
  signée (la file d'actions, leur défaut depuis FSD1) ; la watch la juge et l'exécute sous sa
  propre identité. Leurs identités n'ont donc plus besoin que de lire. Ce que le code en dit :
  - **ce qui écrit encore est dit** : `check_permissions` nomme les écritures qu'une identité
    tient (`held`) ; une console ou un bot qui en tient une, la file allumée, sous **un principal à
    lui**, reçoit à sa préparation une ligne `service_still_writes` (information, jamais une retenue :
    la watch écrit, pas elle) et, à l'audit, un avertissement « … still writes » avec les rôles à
    retirer — **Response**, et **Session Drain** pour la console (le bot ne l'a jamais tenu), jamais un rôle à accorder, jamais un rôle
    du restore tant que l'exécuteur est éteint (TOT1). Une console déjà lectrice n'est plus jugée sur les droits de la réponse à
    l'audit (« Not checked from the console ») : c'est la watch qui les lit, les siens ;
  - **les droits du restore se disent à part** : `deallocate`, le restore du coffre et Run Command
    (celui de Restore Neutralize sur une VM que le restore défend) restent tant que le restore n'a
    pas d'autre chemin (TOT1) — une ligne `service_keeps_restore` à la préparation, une phrase « keeps
    the restore's rights … kept until … TOT1 » à l'audit, information, rien à retirer. L'API des
    droits ne dit pas quel rôle donne Run Command : une **Session Drain** restante s'y confond ; la
    relecture de l'étape 5 la montre ;
  - **un principal à lui, ou rien à retirer** : la console ou le bot n'a un principal à lui que si
    son conteneur porte une paire complète (`AZURE_CLIENT_ID`, un secret ou un certificat,
    `AZURE_TENANT_ID` — ce que `DefaultAzureCredential` prend en premier). Sans elle, il descend la
    chaîne : sur **Imladris**, l'identité managée de la VM, **celle de la watch** (`host.env` ne
    pose aucun `AZURE_CLIENT_*`). Ce qu'il tient est alors à la watch : la préparation le dit
    (`service_identity_shared`, information), l'audit le juge comme celui de la watch et ajoute une
    ligne « Identity of the console … remove nothing from it » — jamais un conseil de retrait, qui
    désarmerait la watch (`design/file-actions-signee.md` §13). Sur un poste, une paire donnée à la
    fois à la watch et à la console (contraire à SEC11) ne se voit pas du conteneur de la console : le
    conseil le dit (« If the watch runs under this same principal, remove nothing ») ;
  - **plus d'appel direct, donc plus de 403 d'une écriture** (FS1e, #1599) : la console et le bot
    n'écrivent plus sur Azure, file allumée ou non ; `EREGION_ACTION_QUEUE=0` refuse leurs gestes et
    dit la voie qui reste (la CLI de la watch sur son hôte). Un restore (hors file, Q2) garde sa
    phrase sur un 403 ; depuis FS1i (#1770), il ne part plus ni du bot ni de la console tant que
    l'exécuteur de restore refuse (TOT1) : la CLI qu'ils lançaient écrit `~/.glorfindel`, en lecture
    seule chez eux, et elle est refusée avec la voie qui reste (« L'état local par la file ») ;
  - **ce qui ne change pas encore** : la préparation que la console affiche et son activation lisent
    les droits de **son** identité (`/api/readiness`, `/api/activate`) ; lectrice, elle y verrait
    `cannot_isolate`. Tranché 1 par Jonathan le 07/12 (FS1d, « Ce qui reste ») : la watch jugera avec
    sa propre identité et écrira le résultat, que la console montrera ; pas encore codé, le geste de
    retrait attend ce code. Le restore, lui, reste hors de la file (Q2) : tant que l'exécuteur de restore
    refuse tout (TOT1), un restore se lance du poste, sous un principal qui tient **Restore**.
- **Le retrait des rôles d'écriture de la console et du bot** (FS1d, un geste de Jonathan, depuis un
  poste, dans l'ordre de [`design/file-actions-signee.md`](design/file-actions-signee.md) §4.2) :
  1. la file par défaut mesurée au banc (une approbation d'isolation par la file, sa levée, un Revert
     du bot) ;
  2. les attributions de chaque principal, lues :
     `az role assignment list --assignee "$EREGION_CONSOLE_AZURE_CLIENT_ID" --all -o table`, puis
     de même avec `"$GLORFINDEL_BOT_AZURE_CLIENT_ID"` ;
  3. **Eregion Glorfindel Response** (posé à la main) : `az role assignment delete --ids <id>` pour
     chaque ligne de ce rôle (l'id : `-o json`, champ `id`) ; **Eregion Glorfindel Session Drain** :
     celles du banc viennent du Terraform d'Imladris — `session_drain_principals = {}` dans
     `infra/glorfindel-host/principals.auto.tfvars`, puis `make imladris-plan`, relu sans `YES` : il ne
     montre que la destruction des attributions `azurerm_role_assignment.session_drain_principals`, puis
     l'apply ; une ligne posée à la main ailleurs, par `az role assignment delete --ids <id>` ;
  4. **Restore**, **Restore Neutralize** et **Restore Staging** : seulement quand le restore a un autre
     chemin (l'exécuteur de restore armé, TOT1 : tranché A par Jonathan le 07/12, Q-D de FS1d) ;
     d'ici là, ils restent : sans eux, ni la console ni le bot ne restaurent. Allumer TOT1 les retire, et
     c'est son étape bloquante (« Allumer le restore depuis un bouton (TOT1) », « Avant tout ») : tant
     qu'ils restent, une console ou un bot pris restaure sur Azure sans code (TOT1c) ;
  5. la relecture : `az role assignment list --assignee <principal> --all -o table` ne montre plus que
     `Reader` (et `Log Analytics Reader` pour la console) — Restore et ses deux rôles en plus tant que
     l'étape 4 attend ; l'audit de la console ne dit plus « still writes », seulement, tant que
     l'étape 4 attend, une information « keeps the restore's rights … kept until … TOT1 » (le
     `deallocate`, le restore du coffre, Run Command). Une ligne **Session Drain** encore là dans la
     liste se retire comme à l'étape 3 : l'audit ne la distingue pas de Restore Neutralize.
- **Imladris** : ses conteneurs partagent l'identité managée de la VM : une identité par conteneur ne
  s'y sépare pas (le point de jeton de la VM répond à chacun d'eux), et les variables de chaque
  service y restent vides. Depuis le 31/10 (décision de Jonathan, BL1), elle tient `Reader` et
  **Eregion Glorfindel Response** sur le seul groupe du banc, `Log Analytics Reader` sur son
  workspace, jamais le restore ; `GLORFINDEL_READ_ONLY=0`, gondolin en `non_disruptive` (bree aussi
  du 01/11 au 11/11, en `human_only` depuis : `docs/banc-bl1.md`).
  Après les gestes de SEC11 (ci-dessous), la coupure des sessions lui vient de Terraform, VM par
  VM : `session_drain_vms` (gondolin et bree, gardée dans
  `infra/glorfindel-host/session_drain.auto.tfvars`, commité) ; chaque VM relue sur Azure, une
  attribution de « Eregion Glorfindel Session Drain » par VM (`infra/glorfindel-host/main.tf`,
  `terraform output session_drain_vms`), jamais sur le groupe. Un `make imladris-up`
  ordinaire relit la liste : il ne retire rien.
  `make imladris-push` garde ces modes (décision de Jonathan, 02/11 : il lit la config en
  place sur Imladris, n'en reporte que le mode de chaque VM, jamais un plus hardi, et le dit VM par VM ;
  avant, SEC7 remettait tout en `human_only` à chaque push) ; `HUMAN_ONLY=1` remet toutes les VM
  en `human_only`, le geste d'urgence (`infra/glorfindel-host/README.md`).
  La watch, la console et le bot écrivent donc avec la même identité, sur le banc seulement : ce
  que ça ouvre et ce qui le borne, au modèle de menace. **La séparation (Q3, FS1d)** : couper le point
  de jeton à la console et au bot (la règle `DOCKER-USER` d'IR1cj, sur le réseau `notoken`) et leur
  donner un principal lecteur — ses deux questions sont tranchées par Jonathan le 07/12 (le lecteur
  s'authentifie par un certificat, comme l'exécuteur de restore ; le réseau se choisit par une variable,
  `EREGION_READER_NETWORK`), sans être encore codées (FS1d, #1598) ; d'ici là,
  la console et le bot d'Imladris lisent et écrivent avec l'identité de la VM, et leurs gestes passent
  quand même par la file
  ([`design/modele-de-menace.md`](design/modele-de-menace.md), §5).

**Créer** (une fois par tenant pour les rôles ; `<…>` à remplacer, rien de réel ici) :

```bash
SUB=$(az account show --query id -o tsv)      # celui de ton az login ; un autre : az account set --subscription <…> d'abord
GUID='^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$'
RG=<groupe des VM inscrites>; VAULT_RG=<groupe du coffre>
LAW=<id de ressource du workspace>
if printf %s "$SUB" | grep -qE "$GUID"; then    # vide : rien ne part (en tête de ce document)
  for r in response restore session-drain restore-neutralize restore-staging; do
    sed "s|<SUBSCRIPTION_ID>|$SUB|" infra/identities/glorfindel-$r.json > /tmp/eregion-role-$r.json
    az role definition create --role-definition @/tmp/eregion-role-$r.json
  done
  # Un principal par service, sans rôle à sa création (appId → …_CLIENT_ID, password → …_SECRET).
  for s in watch console bot; do az ad sp create-for-rbac --name "eregion-glorfindel-$s"; done
else echo "SUB n'est pas un GUID : az login, puis relancer le bloc"; fi
```

Le nom d'un rôle personnalisé est unique dans le tenant : pour un **second abonnement du même
tenant**, `az role definition create` refuse (le nom existe). Ajouter l'abonnement aux portées
du rôle existant, puis l'attribuer comme ci-dessous. Dans le shell du bloc « Créer » (`$SUB` et
`$GUID` y sont posés) ; `$SUB2` se lit de même, jamais tapé :

```bash
SUB2=$(az account show --subscription <nom ou id du second abonnement> --query id -o tsv)
if printf %s "$SUB" | grep -qE "$GUID" && printf %s "$SUB2" | grep -qE "$GUID"; then
  for r in "Eregion Glorfindel Response" "Eregion Glorfindel Restore" "Eregion Glorfindel Session Drain" \
           "Eregion Glorfindel Restore Neutralize" "Eregion Glorfindel Restore Staging"; do
    az role definition list --name "$r" --scope /subscriptions/$SUB --query '[0]' -o json \
      | python3 -c 'import json,sys; d=json.load(sys.stdin); d["assignableScopes"].append(sys.argv[1]); print(json.dumps(d))' \
          "/subscriptions/$SUB2" > /tmp/eregion-role.json
    az role definition update --role-definition @/tmp/eregion-role.json
  done
else echo "SUB ou SUB2 n'est pas un GUID : le bloc « Créer » d'abord, puis relancer"; fi
```

**Attribuer** (`<appId-…>` : ce que la création a rendu), dans le shell du bloc « Créer » : `$SUB`,
`$GUID`, `$RG`, `$VAULT_RG` et `$LAW` y sont posés. Seule la première boucle se sert de `$SUB` :

```bash
if printf %s "$SUB" | grep -qE "$GUID"; then
  for scope in /subscriptions/$SUB/resourceGroups/$RG /subscriptions/$SUB/resourceGroups/$VAULT_RG; do
    for a in <appId-watch> <appId-console> <appId-bot>; do
      az role assignment create --assignee $a --role Reader --scope $scope
      az role assignment create --assignee $a --role "Eregion Glorfindel Response" --scope $scope
    done
    for a in <appId-console> <appId-bot>; do
      az role assignment create --assignee $a --role "Eregion Glorfindel Restore" --scope $scope
    done
  done
else echo "SUB n'est pas un GUID : le bloc « Créer » d'abord, puis relancer"; fi
for a in <appId-watch> <appId-console>; do
  az role assignment create --assignee $a --role "Log Analytics Reader" --scope $LAW
done
# La coupure des sessions (SEC11) : à la watch et à la console (elle isole ce qu'un humain approuve,
# SEC17), sur chaque VM que Glorfindel défend, jamais sur le groupe ; jamais au bot, qui n'isole pas.
# L'id d'une VM : az vm show -g $RG -n <nom> --query id -o tsv
for vm in <id de chaque VM défendue>; do
  for a in <appId-watch> <appId-console>; do
    az role assignment create --assignee $a --role "Eregion Glorfindel Session Drain" --scope $vm
  done
done
# La neutralisation avant un restore (SEC17) : à la console et au bot, sur chaque VM que le restore
# défend, jamais sur le groupe, jamais à la watch. Sur le banc, c'est le Terraform d'Imladris qui la donne
# (restore_vms, restore_principals : ci-dessous) ; ailleurs :
for vm in <id de chaque VM que le restore défend>; do
  for a in <appId-console> <appId-bot>; do
    az role assignment create --assignee $a --role "Eregion Glorfindel Restore Neutralize" --scope $vm
  done
done
# Les clés du compte de transit (RST1) : à la console et au bot, sur ce seul compte, jamais sur le
# groupe, jamais à la watch. Sur le banc, c'est le Terraform d'Imladris qui les donne
# (restore_staging_storage, restore_principals : ci-dessous) ; ailleurs :
staging=$(az storage account show -g $RG -n <restore_staging_storage> --query id -o tsv)
for a in <appId-console> <appId-bot>; do
  az role assignment create --assignee $a --role "Eregion Glorfindel Restore Staging" --scope $staging
done
# Le compte de transit du restore, s'il est dans un autre groupe :
#   for a in <appId-console> <appId-bot>; do
#     az role assignment create --assignee $a --role "Eregion Glorfindel Restore" --scope <son groupe>
#   done
```

Puis dans `.envrc` les trois paires `…_CLIENT_ID` / `…_SECRET`, et `AZURE_CLIENT_*` sur celle
de la watch (`.envrc.example`) ; `make glorfindel-restart` (aucun « paire incomplète ») ; et, par
conteneur, `docker exec eregion-watch glorfindel audit <resource_id>` (la console : sa page
Audit) — un droit manquant y est nommé.

**À mesurer sur le banc** avant de retirer l'ancien principal : une isolation et sa levée sur
une VM du banc qui porte une IP publique (les contrôles liés d'une écriture de NIC), un
instantané ; un 403 nomme l'action qui manque, à ajouter au fichier du rôle (`az role definition
update --role-definition @…`). **Le restore depuis la console, mesuré le 09/11** (RST1) : il lui
manquait `listKeys` sur le compte de transit, le rôle « Restore Staging » ci-dessus ; avec lui, le
déclenchement est accepté. Ce que la CLI fait depuis :
- elle **lit les droits avant de toucher la VM** (`Microsoft.Authorization/permissions` sur le
  coffre, la VM et le compte de transit) et refuse en nommant celui qui manque, avec son rôle ;
  illisibles, elle le dit et continue comme avant (une hypothèse : `Reader` sur le groupe les lit) ;
- **un refus d'Azure est dit en entier** : l'action et le type de portée, jamais un id. Après la
  désallocation, la sortie dit que la VM est désallouée, et le geste pour la redémarrer ;
- **un déclenchement refusé ne laisse aucune trace au journal d'activité** du groupe (relu 2 h 40
  après, au banc) : seule la sortie de la CLI le garde. La lire, et la garder ;
- `glorfindel restore` dit **sous quelle identité** il restaure (`Identity :`, jamais un id) : la
  paire de la console, celle du bot (dans leurs conteneurs, `GLORFINDEL_AZURE_PAIR`), ou aucune paire complète — `DefaultAzureCredential` prend
  alors une autre identité, sans le dire (ci-dessus, « `AZURE_CLIENT_*`, le venv seulement »).

**Depuis un rôle « Restore Staging » posé à la main** (le banc, le 09/11 : le rôle créé dans le
tenant, puis attribué à la console sur le seul compte de transit) : le Terraform d'Imladris reprend
l'attribution de la console, sans fenêtre où elle manque, et donne celle du bot —

1. **le rôle** : le relire (`az role definition list --name "Eregion Glorfindel Restore Staging"
   --query '[0].permissions[0].actions'`, `listKeys` seul), puis l'aligner sur le fichier du dépôt
   (`az role definition update --role-definition @…`, ci-dessous) ;
2. **l'attribution à la main**, relue : `az role assignment list --all --query
   "[?roleDefinitionName=='Eregion Glorfindel Restore Staging']" -o table` — une seule, pour la
   console, à la portée du compte de transit ;
3. **l'importer** dans l'état d'Imladris, sous la clé de la console (`restore_principals`), plutôt que la
   supprimer puis la recréer : `terraform import` prend l'id de l'attribution (la même liste,
   `--query "[?roleDefinitionName=='…'] | [0].id"`) ;
4. **le plan**, relu : `make imladris-plan` — une création, `restore_staging["bot"]`, rien
   d'autre (ni `restore_staging["console"]`, importée, ni la VM d'Imladris remplacée) ; sa ligne
   `Plan: 1 to add, 0 to change, 0 to destroy`, sans couleur (le bloc ci-dessous) ;
5. **l'application** : `make imladris-up`, sans `YES` ; puis `terraform -chdir=infra/glorfindel-host
   output restore_staging` (`bot`, `console`) et la même liste (`az role assignment list --all
   --query …`), deux attributions à la portée du compte, aucune de groupe.

Sans l'import, l'apply échoue sur la console : Azure refuse une seconde attribution du même rôle, au
même principal, sur la même portée (409 `RoleAssignmentExists`). Rien n'est perdu, l'attribution à la
main reste ; l'importer, puis relancer.

```bash
SUB=$(az account show --query id -o tsv)
GUID='^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$'
if printf %s "$SUB" | grep -qE "$GUID"; then                                            # 1
  sed "s|<SUBSCRIPTION_ID>|$SUB|" infra/identities/glorfindel-restore-staging.json > /tmp/eregion-role-restore-staging.json
  az role definition update --role-definition @/tmp/eregion-role-restore-staging.json
else echo "SUB n'est pas un GUID : az login, puis relancer le bloc"; fi
az role assignment list --all --query "[?roleDefinitionName=='Eregion Glorfindel Restore Staging']" -o table   # 2 : une seule
id=$(az role assignment list --all --query "[?roleDefinitionName=='Eregion Glorfindel Restore Staging'] | [0].id" -o tsv)
if printf %s "$SUB" | grep -qE "$GUID"; then                                            # 3 : les variables du plan
  ARM_SUBSCRIPTION_ID=$SUB terraform -chdir=infra/glorfindel-host import -var-file=../terraform/terraform.tfvars \
    -var="operator_cidr=<ton IP>/32" 'azurerm_role_assignment.restore_staging["console"]' "$id"
else echo "SUB n'est pas un GUID : az login, puis relancer le bloc"; fi
TF_CLI_ARGS_plan=-no-color make imladris-plan | tee /tmp/eregion-plan.txt                 # 4 : une création, le bot
grep '^Plan:' /tmp/eregion-plan.txt                                                       #     Plan: 1 to add, 0 to change, 0 to destroy
make imladris-up                                                                          # 5 : sans YES
terraform -chdir=infra/glorfindel-host output restore_staging
az role assignment list --all --query "[?roleDefinitionName=='Eregion Glorfindel Restore Staging']" -o table   #     deux, à la portée du compte
```

Un tenant neuf n'a rien à migrer : le rôle se crée avec les autres (« Créer »), et le premier `make
imladris-up` donne les deux attributions.

**Depuis un rôle de la réponse d'avant SEC11** (il tient Run Command, sur tout le groupe — c'est
le cas d'Imladris aujourd'hui) : dans cet ordre, pour qu'aucune VM défendue ne perde la coupure entre
deux gestes —

1. créer le rôle de la coupure ;
2. l'attribuer sur chaque VM défendue : sur Imladris, `make imladris-plan`, le plan relu (une
   attribution par VM de `session_drain_vms`, aucune sur le groupe), puis `make
   imladris-up`, sans `YES` ; ailleurs, la boucle `for vm in …` ci-dessus ;
3. vérifier les attributions, juste après l'apply : `terraform -chdir=infra/glorfindel-host output
   session_drain_vms`, ou `az role assignment list --assignee <principal> --all --query
   "[?roleDefinitionName=='Eregion Glorfindel Session Drain']" -o table`, montre une portée de VM
   par VM défendue (deux sur le banc : gondolin, bree), aucune de groupe. La préparation ne prouve rien encore : le rôle de la réponse porte
   toujours Run Command sur le groupe, elle ne peut pas dire `no_drain` ;
4. **seulement ensuite**, retirer Run Command du rôle de la réponse ;
5. **après le geste 4**, relire la préparation de chaque VM défendue (console, page Glorfindel) :
   aucune `no_drain`. C'est là que la coupure VM par VM se prouve.

```bash
SUB=$(az account show --query id -o tsv)
GUID='^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$'
if printf %s "$SUB" | grep -qE "$GUID"; then                                            # 1
  sed "s|<SUBSCRIPTION_ID>|$SUB|" infra/identities/glorfindel-session-drain.json > /tmp/eregion-role-session-drain.json
  az role definition create --role-definition @/tmp/eregion-role-session-drain.json
else echo "SUB n'est pas un GUID : az login, puis relancer le bloc"; fi
# 2 : ci-dessus ; 3 :
terraform -chdir=infra/glorfindel-host output session_drain_vms                         # deux VM
if printf %s "$SUB" | grep -qE "$GUID"; then                                            # 4 : sans Run Command
  sed "s|<SUBSCRIPTION_ID>|$SUB|" infra/identities/glorfindel-response.json > /tmp/eregion-role-response.json
  az role definition update --role-definition @/tmp/eregion-role-response.json
else echo "SUB n'est pas un GUID : az login, puis relancer le bloc"; fi
# 5 : la préparation de chaque VM défendue, sans no_drain
```

Dans l'autre ordre, une VM défendue perd la coupure jusqu'au geste suivant : isolée quand même,
la coupure refusée et dite, mais `no_drain` la tient en réserve à la préparation.

**Depuis un rôle Restore d'avant SEC17** (il tient Run Command, sur des groupes entiers, pour la
console et le bot) : dans cet ordre, pour qu'aucune VM que le restore défend ne perde la
neutralisation, ni aucune VM défendue la coupure des sessions d'une isolation approuvée dans la
console, entre deux gestes —

1. **créer le rôle** de la neutralisation (une fois par tenant ; pour un second abonnement, l'ajouter
   aux portées du rôle existant, ci-dessus). Le rôle « Eregion Glorfindel Restore Staging » doit
   exister aussi : le plan l'attribue dès que `restore_principals` est rempli
   (`restore_staging_storage` est commité, `restore.auto.tfvars`), et l'apply échoue sans lui. Absent
   (`az role definition list --name "Eregion Glorfindel Restore Staging" --query 'length(@)'` → 0), le
   créer comme dans « Créer », ci-dessus ;
2. **les principaux**, sur le poste seulement : `infra/glorfindel-host/principals.auto.tfvars`,
   copié de `principals.auto.tfvars.example` (ignoré par git, jamais dans le dépôt), avec
   l'**object id** de chacun (`az ad sp show --id <appId-console> --query id -o tsv`, de même pour le
   bot) — jamais l'appId, jamais l'identité d'Imladris (le plan la refuse) : `restore_principals` (la
   console, le bot) et `session_drain_principals` (la console seule) ;
3. **le plan**, relu : `make imladris-plan`. Quand aucune de ces attributions n'est encore
   dans l'état d'Imladris, il doit montrer huit créations (`Plan: 8 to add, 0 to change, 0 to
   destroy`, sans couleur : le bloc ci-dessous ; la paire du poste ou l'exécuteur de restore
   allumés en ajoutent 3 chacun, 2 neutralisations et un « Restore Staging »), et **rien d'autre** :
   - quatre de `azurerm_role_assignment.restore_neutralize` (`console/vm-celebrimbor-gondolin`,
     `console/vm-celebrimbor-bree`, `bot/…`, `bot/…`, le rôle « Eregion Glorfindel Restore
     Neutralize »), chacune à la portée d'une VM ;
   - deux de `azurerm_role_assignment.session_drain_principals` (`console/vm-celebrimbor-gondolin`,
     `console/vm-celebrimbor-bree`, le rôle « Eregion Glorfindel Session Drain »), chacune à la portée
     d'une VM ;
   - deux de `azurerm_role_assignment.restore_staging` (`["console"]`, `["bot"]`, le rôle « Eregion
     Glorfindel Restore Staging »), à la portée du seul compte de transit (`restore_staging_storage`,
     RST1) ;
   - ni la VM d'Imladris remplacée, ni la coupure d'Imladris touchée, ni une attribution sur un groupe.

   Une attribution de « Restore Staging » déjà posée à la main pour la console (le banc, le 09/11) :
   l'importer d'abord (« Depuis un rôle "Restore Staging" posé à la main », ci-dessus, gestes 1 à 3) ;
   le plan montre alors `Plan: 7 to add, 0 to change, 0 to destroy`, sans `restore_staging["console"]`.
   Sans l'import, l'apply échoue sur elle (409 `RoleAssignmentExists`). Un autre compte : s'arrêter,
   lire ce que l'état d'Imladris tient déjà (`terraform -chdir=infra/glorfindel-host state list`) ;
4. **l'application** : `make imladris-up`, sans `YES` (le même plan, confirmé) ;
5. **la vérification**, juste après : `terraform -chdir=infra/glorfindel-host output restore_neutralize`
   (les quatre paires), `output session_drain_principals` (les deux) et `output restore_staging`
   (`bot`, `console`), puis `az role assignment list --all --query
   "[?roleDefinitionName=='Eregion Glorfindel Restore Neutralize']" -o table` et de même pour
   « Session Drain » et « Restore Staging » : des portées de VM seulement pour les deux premiers, celle
   du seul compte de transit pour le troisième, aucune de groupe, ni la neutralisation pour la watch ou
   Imladris, ni la coupure pour le bot ;
   **Hors du banc** (un déploiement sans Imladris, les principaux par la boucle `az` ci-dessus) : les gestes
   2 à 5 sont les deux boucles `for vm in …` — la coupure à la watch et à la console sur chaque VM
   défendue, la neutralisation à la console et au bot sur chaque VM que le restore défend —, puis la
   même vérification par `az role assignment list` ;
6. **seulement ensuite**, retirer Run Command du rôle Restore (`az role definition update`, le fichier
   du dépôt) ; puis `az role definition list --name "Eregion Glorfindel Restore" --query
   '[0].permissions[0].actions'` ne le montre plus ;
7. **au prochain restore** d'une VM de la liste, la sortie dit « Run Command neutralized before restore » ; d'une VM hors de la liste, « Run Command refusé sur cette VM : le rôle … n'y est pas »,
   la VM restaurée quand même, sa levée retenue pour un humain.

```bash
SUB=$(az account show --query id -o tsv)
GUID='^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$'
if printf %s "$SUB" | grep -qE "$GUID"; then                                            # 1
  sed "s|<SUBSCRIPTION_ID>|$SUB|" infra/identities/glorfindel-restore-neutralize.json > /tmp/eregion-role-restore-neutralize.json
  az role definition create --role-definition @/tmp/eregion-role-restore-neutralize.json
else echo "SUB n'est pas un GUID : az login, puis relancer le bloc"; fi
az role definition list --name "Eregion Glorfindel Restore Staging" --query 'length(@)'   #     1 (0 : le créer, « Créer »)
cp -n infra/glorfindel-host/principals.auto.tfvars.example infra/glorfindel-host/principals.auto.tfvars   # -n : un fichier rempli reste
#   2 : les deux object id dedans (az ad sp show --id <appId> --query id -o tsv)
TF_CLI_ARGS_plan=-no-color make imladris-plan | tee /tmp/eregion-plan.txt                 # 3 : huit attributions, rien d'autre
grep '^Plan:' /tmp/eregion-plan.txt                                                       #     Plan: 8 to add, 0 to change, 0 to destroy
                                                                                          #     (7 : Restore Staging de la console importé d'abord ;
                                                                                          #     +3 par paire du poste ou exécuteur allumé)
make imladris-up                                                                          # 4 : sans YES
terraform -chdir=infra/glorfindel-host output restore_neutralize                         # 5
terraform -chdir=infra/glorfindel-host output session_drain_principals
terraform -chdir=infra/glorfindel-host output restore_staging
az role assignment list --all --query "[?roleDefinitionName=='Eregion Glorfindel Restore Neutralize']" -o table
az role assignment list --all --query "[?roleDefinitionName=='Eregion Glorfindel Session Drain']" -o table
az role assignment list --all --query "[?roleDefinitionName=='Eregion Glorfindel Restore Staging']" -o table
if printf %s "$SUB" | grep -qE "$GUID"; then                                            # 6 : sans Run Command
  sed "s|<SUBSCRIPTION_ID>|$SUB|" infra/identities/glorfindel-restore.json > /tmp/eregion-role-restore.json
  az role definition update --role-definition @/tmp/eregion-role-restore.json
else echo "SUB n'est pas un GUID : az login, puis relancer le bloc"; fi
```

Dans l'autre ordre, un restore entre les deux gestes restaure la VM sans neutraliser sa dernière
commande : refusé et dit, la levée retenue, mais le disque restauré a pu la rejouer ; et une
isolation approuvée dans la console isole la VM sans couper ses sessions (refusé, dit sur la carte). Les
attributions vivent dans l'état d'Imladris : `make imladris-down` les retire avec la VM, le
prochain `make imladris-up` les reprend ; une VM que Celebrimbor reconstruit perd la sienne
(l'attribution porte l'id de la VM) jusqu'au prochain apply d'Imladris.

**Faire tourner un secret** (ROT1, #737) : une commande, tapée par toi dans ton terminal,
`make pair-rotate PAIR=<watch|console|bot>` (`scripts/pair_rotate.py`), 90 jours par défaut
(décision de Jonathan du 12/11 ; `DAYS=…`, de 1 à 365 ; la valeur par défaut n'est écrite qu'à un
endroit, `DEFAULT_DAYS` dans le script). **Les deux formes d'une paire** (PAIR1, #736) : son secret vit sur l'un de
deux objets, son application ou son principal de service. Au banc, le 12/11, celui de la watch était
sur son application (la forme d'`az ad sp create-for-rbac`), celui de la console sur son principal
de service (posé le 09/11 pour 30 jours). La commande lit les deux, comme `make azure-pairs-expiry`
(RST1) : `az ad app show --id <appId>` puis `az ad sp show --id <appId>`, la même requête aux deux,
`{secrets: passwordCredentials[].endDateTime, certificates: keyCredentials[].endDateTime}`, puis les
seuls `keyId` des secrets ; elle fait tourner celui de l'objet qui le porte et le dit
(« on its application », « on its service principal »). **Quand le faire** : quand `#deploy` le rappelle
(ci-dessous), ou quand `make azure-pairs-expiry` avertit, à moins de 14 jours. Ce contrôle lit sous
ton `az login` la date de fin des secrets et des certificats des trois paires, sur les deux objets ;
la plus proche fait le verdict ; il dit « no pair » pour une paire absente, un ancien secret
expiré à côté d'un valable (« to remove »), et sort en 1 sur un objet illisible ou quand aucun secret
n'est valable. « No secret nor certificate » (✗) ne se dit que des deux objets lus et vides ; un
objet illisible se dit tel (✗), jamais « aucun ». Avant PAIR1, seule l'application se lisait (`az ad
app credential list`) : le préflight du banc disait « aucun secret » d'une paire qui se connectait.
`check-azure-env` et le démarrage de Glorfindel n'appellent jamais Graph.

**Quelle paire sert où** (lu dans le dépôt : `docker-compose.yml`, le `Makefile`, `scripts/`) :

| Paire | Ses variables (`.envrc`) | Ce que la commande relance | Ce qui prend la nouvelle valeur à son prochain départ |
|---|---|---|---|
| `watch` | `GLORFINDEL_AZURE_CLIENT_*` (et `AZURE_CLIENT_*`, la copie du venv) | `watch`, du compose, s'il tourne | `make glorfindel-shell`, la CLI du venv ; une watch lancée depuis le venv, à relancer à la main |
| `console` | `EREGION_CONSOLE_AZURE_CLIENT_*` | `war-room`, du compose, s'il tourne | — (le restore du poste a sa paire à lui depuis TOT1e : un certificat, hors de cette commande, « La paire du poste (TOT1e) ») |
| `bot` | `GLORFINDEL_BOT_AZURE_CLIENT_*` | `bot`, du compose (profil `bot`), s'il tourne | — |

Sur Imladris, aucune paire : ses conteneurs prennent l'identité managée de la VM (`host_env.py`
n'écrit jamais de secret Azure). Une instance d'équipe (`team.env`) n'est pas suivie par la commande.

**Ce que fait la commande**, dans cet ordre, pour que le service ne soit jamais coupé :
1. **Refusée** en session de code (`EREGION_AGENT_SESSION`, un worktree de lot : la règle de
   `scripts/bench_shared.py`) et sans terminal : elle écrit un secret.
2. **Elle lit avant tout** : `.envrc` (les deux lignes de la paire, une seule chacune, une valeur
   écrite, pas une référence), l'environnement chargé, les deux objets de la paire, et les services
   du compose qui tournent. Refusé, rien n'est fait : un environnement qui n'est pas ce `.envrc` (la
   paire absente ou différente : le service serait relancé sans son id, puis l'ancien secret retiré —
   `source .envrc`, puis relancer), un objet illisible, aucun secret, des secrets valables sur les deux
   objets (celui de `.envrc` ne s'en distingue pas : `make azure-pairs-expiry` dit leurs dates ; un
   reste expiré sur l'autre objet ne compte pas), une copie de secours restée d'une rotation
   interrompue, un `host.env` qui tiendrait ce secret.
3. **Elle dit ce qu'elle va faire, puis demande « Continue? [y/N] »** : la paire, son appId masqué (ses quatre
   derniers caractères), l'objet qui porte le secret, la durée et la nouvelle date de fin, les lignes de
   `.envrc`, le service relancé, les autres lecteurs, ce qui sera retiré, la note sur Imladris.
4. **Un nouveau secret, à côté de l'ancien** : `az ad <app|sp> credential reset --id <appId>
   --append --end-date <date> --display-name eregion-<paire>-<jour>`. L'ancien vaut encore : rien
   n'est coupé. Un `reset` sans `--append` couperait tous ses lecteurs d'un coup, avant qu'un seul ait la
   nouvelle valeur. La réponse d'az est lue dans son tube, jamais affichée ; sur un échec, seule sa
   sortie d'erreur est dite, et une clé ajoutée malgré l'échec est retirée.
5. **Vérifié avant le reste** : un jeton de la paire (le flux client credentials, le secret dans le
   corps de la requête, jamais sur une ligne), puis une lecture d'Azure Resource Manager
   (`GET /subscriptions`), retentés toutes les 10 s pendant 3 min, le temps qu'Entra le propage (le
   délai n'est pas mesuré). Refusé : le nouveau secret est retiré, l'ancien reste, `.envrc` et les
   services n'ont pas bougé.
6. **`.envrc`** : une copie de secours d'abord (`.envrc.pair-rotate.bak`, 0600), puis le fichier
   réécrit à côté et renommé par-dessus, ses droits gardés, puis relu. Chaque ligne qui tenait
   l'ancienne valeur prend la nouvelle (`AZURE_CLIENT_SECRET`, quand c'est une copie et pas
   `$GLORFINDEL_AZURE_CLIENT_SECRET`) ; le commentaire d'une ligne reste. La copie et le nouveau
   fichier s'écrivent en entier ou s'arrêtent (ATW2, #1624) : une écriture courte (disque plein) est
   reprise, une qui n'écrit rien lève ; le temporaire ou la copie est retiré, jamais renommé, `.envrc`
   et ses droits restent tels quels, et la rotation s'arrête comme sur toute erreur (le nouveau secret
   retiré).
7. **Le service relancé** : `docker compose up -d --no-deps --force-recreate <service>`, la nouvelle
   valeur dans son environnement (jamais sur sa ligne), puis relu en marche. Un service qui ne tournait
   pas n'est pas démarré.
8. **Seulement ensuite, l'ancien secret retiré**, par son `keyId` lu à l'étape 2 :
   `az ad <app|sp> credential delete --id <appId> --key-id <keyId>` ; puis, juste après, la copie de
   secours retirée.
9. **Relu** sur les deux objets (un seul secret valable doit rester ; un certificat à côté ne compte
   pas), **noté sur Imladris** (comme `make pair-expiry-note`, ci-dessous), et le résultat dit : la
   paire, l'objet, la nouvelle date, ce qui a été relancé, vérifié, retiré, noté.

Le secret ne paraît jamais : ni à l'écran, ni dans un journal, ni dans la ligne de commande d'un
processus (`tests/unit/test_pair_rotate.py`, sur un faux `az`, un faux `docker`, un faux `ssh`).
Ton shell garde l'ancienne valeur jusqu'à `source .envrc` (ou `direnv allow`) : la commande le dit.

**Ce qu'elle ne fait pas** : un certificat (une paire qui n'a que des certificats n'a « aucun
secret » à faire tourner) ; `team.env` ; une watch ou une CLI lancées depuis le venv, qu'on relance
soi-même ; aucun droit nouveau, aucune identité nouvelle, rien sur Graph au-delà de ce que ton
`az login` lit et écrit déjà (`scripts/identity_map.py check`). **Une rotation faite hors de la
commande n'est pas vue** par Imladris : `make azure-pairs-expiry` et le préflight du banc restent le
filet, et `make pair-expiry-note PAIR=<paire>` note la nouvelle date.

**La reprise en cas d'échec** : chaque échec dit ce qui est en place. Avant l'étape 6, rien n'a
bougé que le nouveau secret, retiré. Aux étapes 6 et 7, `.envrc` est remise depuis sa copie, le
service relancé sur l'ancien secret, le nouveau retiré : l'ancien n'a jamais été touché. Ce qui ne
se fait pas de soi-même est dit avec sa commande : un nouveau secret qui ne se retire pas (`az ad
<app|sp> credential list --id <appId>`, celui de la nouvelle date), un ancien qui ne se retire pas
(toujours valable, `make azure-pairs-expiry` le montre, « 2 secrets valables »), Imladris injoignable
(`make pair-expiry-note PAIR=<paire>` ensuite). **Une exception ou un Ctrl-C** en cours de route est
rattrapé de même : avant que `.envrc` soit remplacée, le nouveau secret retiré ; après, `.envrc` remise
et le service relancé sur l'ancien — une interruption pendant cette remise la refait en entier ; une
fois le service relancé sur le nouveau, il reste en place et
la commande dit ce qui peut rester de l'ancien. La copie de secours n'est gardée que si `.envrc` ne
se remet pas, et c'est dit, avec la commande (`cp -p .envrc.pair-rotate.bak .envrc`). Elle est ignorée
par git (`.gitignore`, le dépôt est public), et une copie restée refuse la rotation suivante :
compare-la à `.envrc`, garde le bon, retire la copie (elle tient les secrets), relance.

**Les rappels, dans `#deploy`** (décision de Jonathan du 12/11). La date de fin, une date et jamais
un secret, est écrite sur Imladris par la connexion ssh du poste, dans `~/.eregion-cd/expiry/<paire>.json`
(0600). Le CD d'Imladris la lit à chaque passage de son timer, toutes les 5 minutes, et poste dans
`#deploy`, avec ta mention, à **J-14, J-7, J-1 et le jour même** : la paire, la date et la commande
exacte, `make pair-rotate PAIR=console`. Une fois par palier, même après un redémarrage
(`~/.eregion-cd/reminders.json`) ; une date notée tard envoie le palier où elle se trouve, jamais
ceux qu'elle a passés ; une nouvelle date (une rotation) repart de zéro ; un message que Discord
refuse repart au passage suivant ; sans le webhook, aucun palier n'est compté envoyé, et
`make imladris-cd-status` le dit. Le journal n'a une ligne que pour un envoi, un refus, une
date illisible ou un webhook absent (celle-ci à chaque passage tant qu'un palier est dû), jamais sinon. Pourquoi `#deploy` : son webhook est déjà le seul secret de
l'atelier sur Imladris (`docs/atelier-discord.md`), avec ta mention ; rien de nouveau à poser, rien
de copié ailleurs. Imladris n'a aucun droit sur Graph (IR1a) : il ne lit pas la date lui-même, le
poste la lui donne. **ROT1 change l'agent du CD** (`eregion_cd.py`) :
`make imladris-cd-install` depuis un `main` à jour, **juste après la fusion** de ROT1 — l'agent ne
dépend pas de la release, ce qui donne de la marge pour le rappel de J-14 — ou, au plus tard, quand
`#deploy` le demande après la release (`infra/glorfindel-host/README.md`, « Le CD d'Imladris »).

**La confirmation, sous le rappel** (ROT3, #1170, décision de Jonathan du 25/11 : c'est le CD qui
confirme, pas la commande de rotation — il voit aussi `make pair-expiry-note` et le jeton de la
console). Une fois la paire tournée, le rappel de J-14 resterait seul dans `#deploy`, et il ne serait
plus vrai. Quand le CD lit une date de fin **plus tardive** que celle pour laquelle **un rappel est
déjà parti**, il poste une fois, en vert et sans mention : « ✅ The secret for pair “console” was renewed:
expires on 2027-02-23 (in 90 days) », puis « Reminders restart for this date: 14, 7 and 1 day before,
and on the day. » Rien d'autre : ni secret, ni identifiant. Elle est notée dans
`reminders.json`, avec la date qu'elle confirme, sauvée tout de suite : une seule fois, même après un
redémarrage — sauf un disque plein : l'état non écrit, le journal le dit (« confirmation sent, state not written
(disk issue?) »), le palier dû de la paire part quand même, et la confirmation peut repartir au
passage suivant. Refusée par Discord, elle repart au passage suivant ; sans le webhook, le journal le
dit et elle attend. Encore en attente quand la nouvelle fin est passée, elle est abandonnée, et notée
comme telle : jamais « renewed » à côté de « expired ». Une date plus proche, la même, ou la première jamais notée (aucun rappel parti) ne
confirme rien : pas de bruit. `make imladris-cd-status` (et la ligne que `make pair-rotate` affiche
après la note) dit « renewed on … » pour la date en place, ou « renewal confirmation due in #deploy
on the next pass ». **ROT3 change l'agent du CD** : après la fusion, `make imladris-cd-install`
depuis un `main` à jour, puis `make imladris-cd-enable` (l'installation garde le timer comme il était).
Une rotation faite avant l'installation se confirme au premier passage si l'agent d'avant n'a rien
posté depuis, ni pour cette paire ni pour une autre (il n'écrit `reminders.json` qu'après un rappel :
le fichier garde l'ancienne date et son J-14) ; sinon, ses paliers remis à zéro ont été sauvés, et rien
ne se confirme après coup.

**Noter la date d'un secret déjà posé** : `make pair-expiry-note PAIR=<paire>` lit la date en place
(la plus proche des deux objets, la lecture de PAIR1 ; un objet illisible refuse), la note sur Imladris
et dit les dates des rappels, sans rien faire tourner. Refusée en session de code.

> **Note du 12/11 (PAIR1, ROT1), pour Jonathan** : le secret de la console, sur son principal de
> service, expire vers le **08/12** ; il n'a pas été posé par la commande, Imladris ne connaît pas sa
> date. Une fois l'agent du CD réinstallé depuis `main` (juste après la fusion de ROT1, sans attendre
> la release), **une fois** :
> `make pair-expiry-note PAIR=console`, avant le **24/11** pour que le rappel de J-14 parte à sa date
> (plus tard, il part au moment de la note, avec les jours qui restent). Puis, au rappel,
> `make pair-rotate PAIR=console`, avant le 08/12 : ce jour-là, le restore depuis le poste
> s'arrêterait. Après, `make azure-pairs-expiry` : une seule date doit rester pour la console.

**Faire tourner le jeton de la console d'Imladris** (ROT2, #968) : une commande, tapée par toi
depuis le poste, `make imladris-console-rotate` (`scripts/console_rotate.py`). Sur Imladris, la
console lit son jeton dans `host.env` (`EREGION_CONSOLE_TOKEN`), tiré une fois par
`make imladris-env`, qui n'écrase jamais un `host.env` ; `make console-rotate` refuse un jeton que
le déploiement pose (SEC10). Avant ROT2, rien ne le faisait donc tourner, et il restait dans
l'historique du navigateur et du terminal, téléphone compris. **Quand** : quand `#deploy` le
rappelle (tous les 90 jours), ou dès qu'un appareil qui a ouvert la console n'est plus sûr.

**Avant de la lancer, vérifie ta config locale** (`glorfindel-config.yaml`) : la commande pose
`host.env` par `make imladris-push`, qui repousse aussi cette config sur Imladris (le défaut forcé à
`human_only`, le mode de chaque VM gardé tel qu'il est sur Imladris, une VM qu'Imladris ne connaît pas
en `human_only`, la liste destructive vidée, chaque niveau d'Imladris gardé, au format que lit sa
release ; `infra/glorfindel-host/host_config.py`, et
`infra/glorfindel-host/README.md`, « Déroulé »). Les backends et les exceptions partent tels qu'ils
sont dans ta config : une config locale qui a dérivé de celle d'Imladris la remplace.

**Ce que fait la commande**, dans cet ordre :
1. **Refusée** en session de code (`EREGION_AGENT_SESSION`, un worktree de lot : la règle de
   `scripts/bench_shared.py`), et sans Imladris joignable (pas d'adresse, ou sa clé d'hôte refusée :
   `HOST_SSH_FINGERPRINT`, `make imladris-known`) : rien n'est tiré.
2. **Elle lit `infra/glorfindel-host/host.env`** : absent, illisible, ou sans jeton de la console
   (`EREGION_CONSOLE_TOKEN`, ou son ancien nom `GLORFINDEL_WARROOM_TOKEN`, la règle de la console) —
   refusé, rien n'est écrit.
3. **Un nouveau jeton, dans `host.env`** (la forme que tire `make imladris-env`). Seule la ligne du
   jeton change : elle prend le nouveau sous `EREGION_CONSOLE_TOKEN`, à sa place. Une ligne
   `GLORFINDEL_WARROOM_TOKEN`, l'ancien nom, est ainsi remplacée quand c'est elle qui portait le
   jeton, et retirée sinon, comme une ligne plus haute de la même clé : elle tenait un jeton qui ne
   sert plus. Toutes les autres lignes restent à l'octet (commentaires, guillemets, fins de ligne).
   Le fichier est écrit à côté, en 0600, vérifié comme `make imladris-push` le vérifie
   (`host_env.py --check`), puis renommé par-dessus l'ancien : jamais un fichier à moitié écrit ;
   refusé par la vérification, rien n'est remplacé. Écrit jusqu'au dernier octet ou pas du tout
   (ATW1, #1608) : un `write` qui n'en prend qu'une partie, sur un disque presque plein, est suivi du
   reste ; s'il n'en prend plus aucun (`ENOSPC`), la commande s'arrête sur l'erreur, `host.env` reste tel
   qu'il était et le temporaire est effacé.
4. **La pose**, par le chemin existant : `make imladris-push` (`host.env` → `~/eregion/.env`, et la
   config, les modes d'Imladris gardés).
5. **La console seule relancée** : `docker compose up -d --no-deps --force-recreate war-room`, pour
   qu'elle relise son environnement ; la watch et le bot ne bougent pas. Sous le verrou des
   déploiements (`~/.eregion-deploy.lock`, que le CD tient pendant son passage, `deploy.sh`) : tenu,
   la console n'est pas relancée, et c'est dit — le nouveau jeton reste à repousser, comme pour une
   pose qui échoue (ci-dessous).
6. **Vérifiée** comme `make imladris-status` sonde la console : curl sur Imladris, le jeton sur son
   entrée, jamais sur une ligne de commande. Le nouveau répond (200, attendu jusqu'à 60 s, le temps
   qu'elle démarre) et l'ancien est refusé (401) : toute session de l'ancien est refusée, son cookie
   étant signé par le HMAC du jeton (SEC1, SEC10).
7. **Le rappel noté sur Imladris** : le jour de le refaire, le tirage + 90 jours (`DAYS=…`, de 1 à
   365), sous son propre nom, `console-token`, par le chemin des paires (ROT1) :
   `~/.eregion-cd/expiry/console-token.json` (0600), un nom et une date. Le CD d'Imladris le rappelle
   dans `#deploy`, avec ta mention, à **J-14, J-7, J-1 et le jour même**, avec la commande exacte, une
   fois par palier (les règles des paires, plus haut). La console accepte encore le jeton après cette
   date : c'est un rappel, pas une fin.

Le jeton n'est jamais affiché, ni à l'écran, ni sur une ligne de commande, ni dans un journal
(`tests/unit/test_console_rotate.py`, sur un faux `ssh`, un faux `scp`, un faux `docker` et un faux
`curl`) : `make imladris-url` le relit dans `host.env` et donne la nouvelle URL ; le navigateur et le
téléphone se rouvrent avec elle.

**En cas d'échec**, la commande dit ce qui est en place. Refusée avant l'étape 3 : rien n'a bougé.
Après : `host.env` porte le nouveau jeton, sur le poste, cohérent (`--check` passe). Une pose ou un
redémarrage qui échoue (un déploiement en cours compris) laisse la console d'Imladris sur l'ancien : relance
`make imladris-console-rotate` une fois Imladris joignable — un autre jeton, la même pose. Une console
qui n'accepte pas le nouveau, ou ne refuse pas l'ancien, est dite (`make imladris-status`,
`make imladris-logs`), et rien n'est noté.

**Noter le jeton en place**, sans le faire tourner : `make imladris-console-token-note`. Imladris ne
sait pas quand le jeton a été tiré : il est compté tiré aujourd'hui, à refaire dans 90 jours
(`DAYS=…`). Refusée en session de code.

**Une nouvelle date du jeton après un rappel** est confirmée dans `#deploy` comme une paire (ROT3,
#1170, « La confirmation, sous le rappel », plus haut), avec des mots qui ne prétendent que ce que le CD
voit : « ✅ Imladris console token: new rotation date 2027-05-06 (in 90 days) »,
puis « Reminders restart for this date: 14, 7 and 1 day before, and on the day. » Le CD lit une date, pas
un tirage : `make imladris-console-token-note` en note une sans refaire le jeton, et la carte ne dit
donc pas qu'il a tourné. Une fois, seulement pour un jour plus tardif que celui d'un rappel déjà parti.

**ROT2 change l'agent du CD** (`eregion_cd.py` : le jeton de la console parmi les rappels) :
`make imladris-cd-install` depuis un `main` à jour, après la fusion, sans attendre la release. Un agent
d'avant ROT2 ne lit que les trois paires : la commande le dit (« une version d'avant ROT2 »), la date
notée quand même.

> **Pour Jonathan, une fois, après la fusion de ROT2** : `make imladris-cd-install` (depuis `main` à
> jour), puis, ta config locale vérifiée (elle repart avec `host.env`), `make imladris-console-rotate`
> — le jeton en place date de la création d'Imladris. Ou,
> pour le garder et seulement poser son rappel, `make imladris-console-token-note`.

**Retirer l'ancien principal partagé** (`Contributor` sur l'abonnement, l'option A d'avant) :

```bash
SUB=$(az account show --query id -o tsv)
GUID='^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$'
az role assignment list --assignee <appId-ancien> --all -o table
if printf %s "$SUB" | grep -qE "$GUID"; then
  az role assignment delete --assignee <appId-ancien> --role Contributor --scope /subscriptions/$SUB
  az ad sp delete --id <appId-ancien>
  az ad app delete --id <appId-ancien>    # l'inscription d'application, que sp delete laisse
else echo "SUB n'est pas un GUID : az login, puis relancer le bloc"; fi
```

Le principal `annatar` d'avant (`Contributor` sur l'abonnement) se retire de même (les trois
commandes) : sur un
poste, un injecteur reste passif ; il agit depuis Orodruin, avec l'identité managée qu'y crée
`make orodruin-up` (ses droits par VM inscrite, SEC5).

### La lecture de Microsoft Graph par la watch (IR1a, #552)

Une carte `identity_change` porte un **plan** (`docs/glorfindel.md`, « Identités »), écrit par le
code : ses paramètres (l'`id` de l'objet, le `keyId`, l'`id` de l'octroi ou de l'attribution) sont
lus dans Microsoft Graph, **en lecture seule**, et le bouton **Verify** de la console demande à la
watch de relire Graph après le geste de l'humain. Sans droit sur Graph, le plan reste utile (ce que
le journal donne, chaque paramètre non lu marqué, jamais inventé) et la vérification dit
« unreadable », jamais « held ». C'est le cas d'Imladris aujourd'hui.

**Le droit à donner à l'identité de la watch** (l'identité managée d'Imladris ; sur un poste, le
principal de la watch) — un **geste de Jonathan**, hors de tout lot, avec un compte qui peut
consentir des permissions d'application (Privileged Role Administrator) :

| Permission d'application (Microsoft Graph) | Pour |
|---|---|
| `Application.Read.All` | une application ou un principal : ses identifiants (`keyId`), son état (`accountEnabled`), ses attributions de rôles d'application, ses identifiants fédérés |
| `DelegatedPermissionGrant.Read.All` | les octrois délégués d'une application cliente (`oauth2PermissionGrants`) |
| `RoleManagement.Read.Directory` | les attributions de rôles d'annuaire d'un membre, actives et éligibles |
| `User.Read.All` | l'heure depuis laquelle les sessions d'un utilisateur valent (`signInSessionsValidFromDateTime`) |

Des **lectures** seulement : aucune n'écrit, et la watch n'écrit jamais sur Entra ID (§3.4 de
`docs/design/reponse-identite.md`). Les droits exacts sont l'hypothèse 10 de la conception, à
mesurer au banc. Les commandes, pour une identité managée (`<objectId>` : celui de la watch) :

```bash
GRAPH_SP=$(az ad sp show --id 00000003-0000-0000-c000-000000000000 --query id -o tsv)   # Microsoft Graph
for p in Application.Read.All DelegatedPermissionGrant.Read.All RoleManagement.Read.Directory User.Read.All; do
  ROLE=$(az ad sp show --id 00000003-0000-0000-c000-000000000000 --query "appRoles[?value=='$p'].id" -o tsv)
  az rest --method POST --url "https://graph.microsoft.com/v1.0/servicePrincipals/<objectId>/appRoleAssignments" \
    --body "{\"principalId\":\"<objectId>\",\"resourceId\":\"$GRAPH_SP\",\"appRoleId\":\"$ROLE\"}"
done
```

Pour un principal de service : les mêmes permissions dans son inscription d'application, puis
« Accorder le consentement d'administrateur ». **Jamais** une permission en écriture
(`*.ReadWrite.*`) : la liste refusée de la conception (§3.4) vaut pour la watch comme pour toute
identité d'Eregion. La lecture de Graph, ce que voit `Verify`, ce qui manque : `docs/glorfindel.md`.

**Ce que la watch refuse** (V28a, #1946) : avant de lire Graph, elle juge son jeton — le premier, puis
chaque nouveau (un droit ajouté pendant qu'elle tourne se voit au renouvellement du jeton, que le
point de jeton d'une identité managée peut garder jusqu'à 24 h selon Microsoft, non mesuré) —, depuis ses claims, sans appel. Il ne doit porter que les quatre lectures ci-dessus, et
`AuditLog.Read.All` en plus (LOGF2). **Refusés** : un jeton d'utilisateur (`scp` : `az login` sous un
compte d'utilisateur, sur un poste — la watch lit Graph sous un principal de service ou une identité
managée), tout autre droit d'application (une écriture, un autre `*.Read.All` comme
`Directory.Read.All`), un rôle d'annuaire (Directory Readers compris), un jeton illisible : vide, ou
qui n'est pas un JWT compact — exactement trois segments en base64url, sans remplissage (`=`),
l'en-tête et la charge utile des objets JSON en UTF-8 (ni UTF-16, ni UTF-32, ni marque d'ordre des
octets), aucun nom de membre en double, à aucune profondeur (V28d, #1971 : `roles` ou `wids` dit deux
fois serait jugé sur la dernière valeur seule), la signature non vide et décodable (V28b, #1955 ;
V28c, #1968). Refusé, Graph n'est pas lu avec ce jeton, aucune requête ne part : le
plan garde les valeurs de la ligne du journal et ne laisse « non lus » que les paramètres qui
dépendent d'une lecture refusée ; chaque étape que `Verify` vérifie par Graph dit « unreadable »,
jamais « held », et la carte suit les règles de Verify (`docs/glorfindel.md`) : une étape obligatoire
refusée la laisse « unreadable » (sauf une autre « not held », qui l'emporte), une étape facultative
n'est pas comptée — refusée après une étape obligatoire lue, elle ne change pas le verdict ; la
fraîcheur des journaux juge AuditLogs et SigninLogs à 7 jours ; la watch continue de tourner. **Où
elle le dit** : une ligne de son journal à chaque changement de jeton, par lecteur (une carte, une
passe de Verify, la fraîcheur ; un retour à un jeton déjà refusé la redit :
`watch: Microsoft Graph not read with its token, refused (V28a): its token carries more than the
watch's reads (<droits>) …`), et la même raison dans chaque
paramètre non lu du plan, dans `Verify` et dans la fraîcheur des journaux de la console (« the
watch's Graph token refused (…) »). Retirer le droit en trop suffit : le jeton suivant rend la
lecture. **Une watch sous `az login`** (lancée sur un poste, sous un compte d'utilisateur) : son jeton
de Graph est refusé, et chaque jeton suivant avec lui. Graph n'est pas lu du tout (aucun paramètre du
plan lu dans Graph, chaque étape de `Verify` « unreadable »), et la fraîcheur des journaux repasse
AuditLogs et SigninLogs au seuil de 7 jours, faute de la date du dernier événement d'Entra (LOGF2).
Le remède : lancer la watch sous un principal de service ou une identité managée qui porte les quatre
lectures ci-dessus (et `AuditLog.Read.All` pour la fraîcheur). Sur Imladris, rien ne change : son
identité managée ne porte au plus que `AuditLog.Read.All` (LOGF2), accepté ; la watch y nomme les
lectures qui lui manquent. Une des quatre lectures qui manque ne refuse rien (sa lecture dit déjà « unreadable ») :
la watch la nomme, une fois à chaque changement de jeton, par lecteur (une carte, une passe de
Verify, la fraîcheur) (`watch: its Graph token lacks …`).

**Les limites de ce jugement** (V28b, #1955). La raison d'un refus nomme les valeurs de `roles` qui
ont la forme d'un nom de permission (cinq au plus) et jusqu'à trois `wids` : dans un jeton de Graph,
ce sont des noms de permission de Graph et des identifiants de modèle des rôles intégrés d'Entra,
les mêmes dans tous les tenants — ni secret ni identifiant du client. Une valeur de `roles` qui a
cette forme (lettres, chiffres, `.` et `_`, 80 caractères au plus) est citée telle quelle, quelle
qu'elle soit : c'est voulu, Entra n'y met que des noms de permission de Graph (V28d, #1971). Le
contrôle est local : il lit
les claims du jeton sans vérifier ni sa signature ni son expiration ; c'est Graph qui les vérifie, et
refuse un jeton forgé ou expiré.

**Ce geste fait lui-même quatre cartes** `entra-app-consent` (mesuré au banc le 14/11) : quatre
« Add app role assignment to service principal », dont le client est la watch. Depuis IR1f (#828),
chacune est marquée **identité de la défense** (critique) : son plan ne propose jamais de désactiver
la watch ni de lui retirer ces droits d'office ; il dit d'abord de vérifier que le geste est celui
de l'opérateur, et chaque autre étape ne vaut que s'il ne l'est pas. L'opérateur, auteur du geste,
est dit protégé quand `EREGION_OPERATOR_OBJECT_ID` le nomme, et aucune étape ne le coupe (ni
désactivation ni révocation de ses sessions). Le geste
confirmé, la carte se résout à la main.

### L'exécuteur d'identité : son application et son contrat (IR1b, #572)

L'**exécuteur d'identité** répondra à une identité volée (IR1c) : retirer l'identifiant ajouté,
désactiver puis réactiver un principal, révoquer les sessions, désactiver un utilisateur de test —
toujours sur l'approbation d'un humain, jamais seul, jamais la watch
([`design/reponse-identite.md`](design/reponse-identite.md), §3.3 à §3.5). IR1b pose son
**application** (Terraform d'Imladris, désactivée par défaut) et son **contrat**, lu à son démarrage ;
il n'écrit encore rien : ses verbes sont le travail d'IR1c.

**Ses droits** — la liste fermée du contrat (`glorfindel/providers/azure/identity_contract.py`) :

| Droit | Où | Posé par | Pour |
|---|---|---|---|
| `Application.ReadWrite.OwnedBy` (Graph, application) | les seules applications dont il est **propriétaire** | `infra/glorfindel-host/identity_executor.tf` | retirer un identifiant, désactiver et réactiver un principal ; la propriété des applications inscrites vient d'IDI1 (Celebrimbor), jamais de lui |
| `User.RevokeSessions.All` (Graph, application) | le tenant ; le code la borne aux utilisateurs inscrits (décision du Q3) | `identity_executor.tf` | révoquer les sessions |
| `Log Analytics Reader` | le workspace du banc | `identity_executor.tf` | relire lui-même la preuve d'un constat |
| Directory Readers | le tenant (`/`) | IDI1b (Celebrimbor) | lire ses propres droits ; un principal ne se sert d'un rôle borné qu'avec lui |
| User Administrator | l'unité administrative du banc seule (`/administrativeUnits/<id>`, l'`id` épinglé) | IDI1b | désactiver un utilisateur de test |
| Attribute Assignment Reader | l'ensemble d'attributs d'Eregion seul (`/attributeSets/<nom>`) | IDI1b | lire l'inscription d'un utilisateur |

**Ce qu'il ne fait jamais** : tenir un droit de la liste refusée (`RoleManagement.ReadWrite.Directory`,
`RoleEligibilitySchedule.ReadWrite.Directory`, `RoleAssignmentSchedule.ReadWrite.Directory`,
`AppRoleAssignment.ReadWrite.All`, `DelegatedPermissionGrant.ReadWrite.All`,
`Application.ReadWrite.All`, `Directory.ReadWrite.All` ; Global Administrator, Privileged Role
Administrator, Privileged Authentication Administrator, Application Administrator, Cloud
Application Administrator, et User Administrator ailleurs qu'à l'unité du banc) ; retirer un rôle
ou un consentement (un plan, que l'humain exécute avec son compte) ; prendre l'identité managée de
Imladris (celle de la watch : il n'a que son certificat, jamais `DefaultAzureCredential`) ; être
membre d'un groupe (un groupe peut porter un rôle) ; posséder autre chose qu'une application
inscrite et son principal (ni lui-même, ni une identité de Glorfindel, d'Orodruin, d'Annatar ou
d'un opérateur, ni un groupe) ; posséder une identité **privilégiée** (décision du Q6), jugée par
la garde d'IDI1 elle-même (`eregion_core.inscription.privilege_refusal`) : le principal de chaque
objet qu'il possède ne tient aucun rôle d'annuaire, actif ou éligible, aucun groupe, **aucune
permission d'application, pas même une lecture** (posséder une application qui lit toutes les
boîtes, c'est pouvoir lui ajouter un identifiant et les lire), et ne possède rien à son tour (un
principal Global Administrator possédé par ce qu'il possède serait à sa portée) ; lu avec les
mêmes droits de lecture que les siens (hypothèse 10). **La
limite** : comme la garde d'IDI1, le contrat ne lit ni les rôles Azure (RBAC) d'un objet possédé,
ni ses consentements délégués (`oauth2PermissionGrants`) — l'identité de test de Celebrimbor n'en a
aucun (IDI2, #556, lèvera la limite) ; être la cible de qui que ce soit
(`EREGION_IDENTITY_EXECUTOR_CLIENT_ID` rejoint `eregion_core/never_target.py`).

**Le contrat, lu à son démarrage** (`identity_contract.start`, `glorfindel identity-contract`) —
comme celui d'Orodruin, rien n'est écrit :
- son **jeton Graph**, sans appel : un jeton d'application (pas de `scp`), du tenant déclaré
  (`tid`) et de son application (`appid`) ; ses permissions (`roles`) et ses rôles d'annuaire au
  tenant (`wids`) dans la liste — Directory Readers seul : `wids` ne porte que les rôles au tenant,
  et User Administrator ou Attribute Assignment Reader qui y figure (par un groupe compris, que ses
  attributions ne montrent pas) est un rôle borné tenu au tenant, `beyond_contract` ;
- **Graph, en lecture seule** (un GET, `graph.GraphReader`) : ses permissions d'application, chacune
  nommée par sa ressource (Microsoft Graph seule) ; ses rôles d'annuaire, actifs, chacun reconnu par
  l'`id` de sa définition (jamais son nom, ni le `templateId` qu'un rôle personnalisé peut choisir),
  à sa seule portée, et aucun rôle éligible (`roleEligibilityScheduleInstances`, sans `$expand`,
  comme IDI1 : tout rôle éligible est refusé) ; aucun groupe (`transitiveMemberOf`) ; ce qu'il
  possède, et ce que tient le principal de chaque objet possédé (sept lectures environ par objet :
  ses rôles, actifs et éligibles, ses groupes, ses permissions, ce qu'il possède, qui tient un rôle
  sur lui). Une permission ne compte comme tenue que si le jeton **et** les attributions la disent.
- **Le plafond** : toutes ses lectures **de Graph** tiennent en 60 s (`READ_BUDGET_S`) ; la lecture d'ARM
  qui suit (IR1cb) a ses propres bornes, 5 s pour se connecter et 15 s par attente, 5 pages au plus
  (`identity_arm.py`) ; au-delà de **20 objets
  possédés** (`MAX_OWNED`), ce qu'il possède n'est pas lu en entier, et le contrat reste passif à son
  démarrage (`contract_unreadable`). Le banc n'en compte qu'un ou deux ; le temps réel par objet est
  une mesure d'IR1e.
- **`armed`** : rien en trop. Un droit de Graph qui manque n'arme ni ne désarme : il retire seulement
  les verbes qui en ont besoin (`Verdict.allows`, `VERB_RIGHTS`). Sauf Log Analytics Reader sur le groupe
  du workspace d'audit : sans lui, la lecture d'ARM ne rend rien, et le contrat reste passif (IR1cb).
- **`passive`**, et il refuse de démarrer (`Passive`) : un droit en trop, `beyond_contract` (le
  droit nommé : refusé, inconnu, hors de sa portée, un rôle borné au tenant, éligible, sur une autre
  API, un groupe, une identité protégée ou privilégiée possédée) ; un contrat illisible,
  `contract_unreadable` (une variable absente ou mal formée, un jeton qu'il n'a pas, un jeton d'un
  autre tenant ou d'une autre application, une lecture de Graph qui échoue — les siennes comme
  celles d'un objet possédé —, la liste `never_target` illisible alors qu'il possède des objets).

**Le tenant de test, à part du tenant réel** (IR1cb, #1492 ; [`design/reponse-identite.md`](design/reponse-identite.md),
§9.3, le verrou 4, et §9.12). Le tenant où il agit est le **tenant de test**, et non plus `EREGION_TENANT_ID`, qui ne sert
désormais qu'à comparer :
- `EREGION_IDENTITY_TENANT_ID` : le tenant de test, où il agit ; le `tid` de son jeton doit le porter ;
- `EREGION_TENANT_ID` : le tenant réel, qu'il ne sert qu'à comparer ;
- `EREGION_IDENTITY_SUBSCRIPTION_ID` : l'abonnement du tenant de test, jamais `AZURE_SUBSCRIPTION_ID`
  (ni lue à sa place, ni égale à sa valeur) ;
- `EREGION_IDENTITY_RG` : le groupe du workspace d'audit, dans cet abonnement (la sortie
  `dir_tenant_workspace_rg_id` d'`infra/dir-tenant`, son dernier segment ; jamais un nom qui finit par
  un point).

Chacune absente, vide ou mal écrite, ou les deux tenants égaux : `contract_unreadable`, passif, et la
raison nomme la variable (`eregion_core/identity_tenant.py`). **La moitié d'ARM, à son démarrage** :
une seule lecture, à la portée de ce groupe, de ses propres attributions de rôle d'Azure
(`$filter=assignedTo('<son object id>')` : celles du groupe, de ses ressources et de l'abonnement au-dessus,
hypothèse H-l) ; **Log Analytics Reader sur le groupe, et rien d'autre parmi ce que cette lecture
voit** (un rôle sur un autre groupe de l'abonnement n'y paraît pas, et n'ouvre pas les étiquettes de
celui-ci). Un autre rôle, une autre portée,
une attribution à un autre principal : `beyond_contract` (il pourrait écrire les étiquettes du groupe, la
moitié d'ARM de l'inscription, Q9.3) ; une lecture qui échoue, ou qui ne rend rien : `contract_unreadable`
(`glorfindel/providers/azure/identity_arm.py`). Le banc du tenant de test s'appelle `dir-tenant`
(l'étiquette `eregion-target` de l'application cible et du groupe) : aucune instance de Celebrimbor ne
peut le prendre.

**Son environnement** (jamais dans le dépôt) : les quatre variables ci-dessus,
`EREGION_IDENTITY_EXECUTOR_CLIENT_ID` (l'application d'`identity` dans le tenant où il agit : celle du
tenant de test au banc, la sortie `dir_tenant_identity_client_id` d'`infra/dir-tenant` (IR1cc) ; la watch lit la même variable
pour `never_target`),
`EREGION_IDENTITY_EXECUTOR_CERTIFICATE` (le chemin de son certificat et de sa clé, sur Imladris), et pour
ses rôles bornés `EREGION_BENCH_ADMIN_UNIT_ID` (la sortie de l'unité du banc d'IDI1b) et
`EREGION_IDENTITY_ATTRIBUTE_SET=Eregion` (l'ensemble qu'IDI1b fige : la sortie `entra_attribute_set`
de Celebrimbor). Aucune n'a de valeur par défaut, fermé : non déclarée, User Administrator ou
Attribute Assignment Reader le rendent passif. Et `EREGION_OPERATOR_OBJECT_ID`, pour lire
`never_target`. Trois variables du SDK qu'il ne suit pas (CERT2, #1531, §9.16 de la conception) :
`AZURE_AUTHORITY_HOST` — son autorité est épinglée à celle du cloud public, `login.microsoftonline.com` — ;
`AZURE_REGIONAL_AUTHORITY_NAME` (lue par azure-identity quand le credential est construit) et
`MSAL_FORCE_REGION` (lue par MSAL au premier jeton) — l'une ou l'autre **présente, même vide**, aucun
credential n'est construit : le contrat lu par `identity_contract.check` et `start`, et par
`glorfindel identity-contract`, reste passif (`contract_unreadable`), la variable nommée, jamais sa valeur.
Et sur le credential construit, la région est coupée avant le premier jeton (`azure_region=False`) : une
variable posée plus tard ne l'envoie pas à un service régional. Ce que cela garantit : la découverte (les métadonnées) demandée à `login.microsoftonline.com`, et la région coupée ; le POST du jeton part là où ces métadonnées le disent (`token_endpoint`), crues telles que le TLS vers l'autorité les livre — les altérer exigerait un TLS compromis, hors du modèle de menace ; aucune garde dans le transport (§9.16). Le service `identity` du compose ne rendra
ce verdict qu'une fois son exécuteur raccordé (IR1cf : `glorfindel.identity_executor` n'existe pas encore).

**Les gestes de Jonathan, dans l'ordre** (rien n'est appliqué par une session) :

1. **Le plan propre d'abord** : `make imladris-plan` ne montre rien à changer.
2. **Activer** : `cp infra/glorfindel-host/identity_executor.auto.tfvars.example
   infra/glorfindel-host/identity_executor.auto.tfvars` (ignoré par git, sur le poste seulement) ;
   `identity_executor_enabled = true`, le certificat vide pour l'instant.
3. **Le plan, relu** : `make imladris-plan`. Il doit montrer **cinq créations, et rien
   d'autre** : `azuread_application.identity_executor[0]` (`eregion-glorfindel-identity-executor`,
   `AzureADMyOrg`), `azuread_service_principal.identity_executor[0]`, deux
   `azuread_app_role_assignment.identity_executor` (`Application.ReadWrite.OwnedBy`,
   `User.RevokeSessions.All`, sur le principal de Microsoft Graph), et
   `azurerm_role_assignment.identity_executor_logs_reader[0]` (`Log Analytics Reader`, à la portée
   du workspace du banc). Ni la VM d'Imladris remplacée, ni une autre attribution touchée.
4. **Appliquer** : `make imladris-up`, **sans `YES`** (le même plan, confirmé), sous un
   `az login` qui peut créer une application et **consentir des permissions d'application de
   Microsoft Graph** (Administrateur des rôles privilégiés, ou Administrateur général) : chaque
   `azuread_app_role_assignment` est ce consentement.
5. **Vérifier** : `terraform -chdir=infra/glorfindel-host output identity_executor_client_id` et
   `output identity_executor_object_id` ; puis
   `az rest --method GET --url "https://graph.microsoft.com/v1.0/servicePrincipals/<object id>/appRoleAssignments"`
   montre les deux permissions, et rien d'autre ; `az role assignment list --assignee <object id>
   --all -o table` montre `Log Analytics Reader` sur le workspace seul.
6. **Le protéger** (§3.5 de la conception) : `EREGION_IDENTITY_EXECUTOR_CLIENT_ID=<client id>`
   dans `orodruin.env` (la garde d'une identité ne le vise jamais) **et** dans `host.env` (la watch
   lit `never_target` pour écrire son plan, IR1a) ; l'**object id de son principal**
   (`identity_executor_object_id`) ajouté à `EREGION_PROTECTED_IDENTITIES`, pas seulement le client
   id : `never_target` compare l'un et l'autre. Puis transmettre l'object id à IDI1b (ses rôles
   bornés, `entra_identity_executor_object_id` de Celebrimbor) et à IDI1 (la propriété des
   applications inscrites). **Côté watch** (NT1, #583) : le compose passe à la watch, et à elle
   seule, les trois variables de `never_target` — `EREGION_OPERATOR_OBJECT_ID`,
   `EREGION_PROTECTED_IDENTITIES`, `EREGION_IDENTITY_EXECUTOR_CLIENT_ID` ; ni la console ni le bot ne
   lisent la liste. `host_env.py` les recopie de ton environnement dans `host.env`, comme le reste :
   pose-les d'abord dans ton `.envrc`, depuis leurs sorties Terraform —

   | Variable | Sa source |
   |---|---|
   | `EREGION_OPERATOR_OBJECT_ID` | `terraform -chdir=infra/orodruin output -raw operator_object_id` |
   | `EREGION_PROTECTED_IDENTITIES` | `terraform -chdir=infra/orodruin output -raw protected_identities`, plus `terraform -chdir=infra/glorfindel-host output -raw identity_executor_object_id`, séparés par des virgules |
   | `EREGION_IDENTITY_EXECUTOR_CLIENT_ID` | `terraform -chdir=infra/glorfindel-host output -raw identity_executor_client_id` (vide tant que l'exécuteur n'est pas activé) |

   — ou, sur un `host.env` déjà écrit, ajoute les trois lignes à la main (son jeton ne change pas).
   Un **principal d'Annatar de poste** dans le tenant du banc (`ANNATAR_AZURE_CLIENT_ID`) : son
   object id s'ajoute aussi à `EREGION_PROTECTED_IDENTITIES`. Ne recopie dans `host.env` ni
   `ANNATAR_AZURE_CLIENT_ID` ni `GLORFINDEL_AZURE_CLIENT_ID` : le compose en ferait l'`AZURE_CLIENT_ID`
   d'un service (V-17), et sur Imladris, `DefaultAzureCredential` chercherait une identité assignée qui
   n'existe pas.
   L'écriture de `host.env` et `host_env.py --check` (lancé par `make imladris-push`) disent
   une variable vide, ou une entrée qui n'est pas un object id, avec sa source, jamais sa valeur
   (le client id de l'exécuteur vide, en `ℹ` : rien à faire tant qu'il n'est pas activé) ;
   **ils ne refusent jamais une absence** : sans la liste, ou mal écrite, elle est illisible et
   tout verbe d'un plan devient une étape de l'humain — fermé, pas une panne. Ils refusent en
   revanche une valeur **mal écrite**, de n'importe quelle variable recopiée : un saut de ligne, un
   retour chariot, un guillemet, un `$` ou une barre oblique inverse dans une valeur (une paire de
   guillemets autour d'elle est retirée, comme le fait compose), refusés à l'écriture — un saut de
   ligne ajouterait à `host.env` une variable à lui (la file signée allumée, avec une clé venue de
   la valeur), un guillemet resté ouvert ferait refuser tout le fichier par compose, et rien ne
   démarrerait sur Imladris, un `$` serait interpolé par compose ; `--check` refuse une ligne dont la
   valeur ouvre un guillemet sans le fermer, ou porte une barre oblique inverse entre guillemets
   (compose lit `\"` comme un guillemet échappé : la valeur avalerait la ligne suivante). Édité à
   la main, `host.env` s'écrit donc sans guillemets. La variable est nommée, jamais sa valeur. Puis
   `make imladris-push`, et sur Imladris `cd ~/eregion && docker compose up -d watch` : la watch
   est recréée avec le nouvel `.env` — un `docker restart` ne relit pas `.env`, elle garderait son
   ancien environnement.
7. **Le certificat** (avec IR1c, qui monte le conteneur) : la clé tirée sur Imladris, dans un répertoire
   que seul l'exécuteur monte ; sa partie publique (PEM, `BEGIN CERTIFICATE`, jamais une clé : le
   plan la refuse) dans `identity_executor_certificate`, puis les gestes 3 et 4 (une création de
   plus, `azuread_application_certificate.identity_executor[0]`).
8. **Le contrat, mesuré** : avec son environnement, `glorfindel identity-contract` → `armed` attendu
   une fois IDI1b appliqué ; avant IDI1b, ses propres lectures de Graph échouent sans Directory
   Readers (hypothèse 10) : `passive`, `contract_unreadable`, ce qui est juste.

**Retirer**, dans cet ordre : d'abord ses rôles bornés dans Celebrimbor — retirer
`entra_identity_executor_object_id` (IDI1b), puis son plan et son apply —, sans quoi l'état de
Celebrimbor viserait un principal supprimé ; ensuite l'exécuteur : `identity_executor_enabled =
false` (ou le fichier ôté), puis les gestes 3 et 4 : le plan montre les mêmes destructions. `make
imladris-down` le retire avec le reste de l'état d'Imladris (même ordre : Celebrimbor d'abord).

**Les hypothèses** (§5 de la conception, à mesurer sur le tenant du banc) : les droits qu'il faut
pour lire ses propres droits et ceux de ce qu'il possède (10) — Directory Readers est celui que le
contrat attend, pour les attributions de rôles, les appartenances, les permissions d'application et
les instances éligibles de PIM ; **si Directory Readers ne lit pas PIM, le contrat ne s'arme
jamais**, et un droit de lecture serait à ajouter après la mesure (jamais une écriture) — sur un tenant
sans licence PIM, Graph répond à cette lecture `400` `AadPremiumLicenseRequired` (mesuré le 06/11 par la
garde d'IDI1) : aucun rôle éligible ne peut y exister, le contrat le lit comme « aucun » et le dit
(`note — eligible roles: none can exist…`, IDI1p), toute autre réponse le laisse `passive` ; `wids` ne
porte que les rôles au tenant, jamais un rôle borné à une unité ; le temps de ses lectures par objet
possédé, contre le budget de 60 s et le plafond de 20 objets (IR1e). Les identifiants des rôles intégrés
que le contrat épingle (`DIRECTORY_READERS`, `USER_ADMINISTRATOR`, `ATTRIBUTE_ASSIGNMENT_READER`,
`REFUSED_ROLES`) sont ceux de « Microsoft Entra built-in roles » (relus le 05/11).

### L'exécuteur d'identité sur Imladris (IR1ci, #1495)

La place d'`identity`, l'exécuteur d'identité du tenant de test, et du lecteur de l'annuaire de la watch,
sur Imladris ([`design/reponse-identite.md`](design/reponse-identite.md), §9.3 et §9.6, gestes 2 et 5).
Le code d'`identity` est IR1cf, celui du lecteur IR1cg (« Le lecteur de l'annuaire du tenant de test »,
plus bas) ; ici, leur place : le compose, le réseau, les
montages, l'environnement, deux cibles `make`.

**Ce que le compose pose** (`docker-compose.yml`, tenu par `tests/unit/test_identity_place.py`) :

| | `identity` (conteneur `eregion-identity`) | le lecteur, dans la watch |
|---|---|---|
| Démarre | sous son profil, `identity`, jamais avec la watch et la console ; `make imladris-identity-start`, jamais relancé par Docker seul (`restart: "no"`), derrière la garde de la sonde | avec la watch |
| Réseau | `notoken` seul : un pont à lui (`eregion-notoken`, `172.30.251.0/24`), jamais le réseau par défaut, jamais celui de l'hôte | le réseau de la watch (le point de jeton lui répond : c'est voulu, la watch lit le tenant réel par l'identité de la VM) |
| Sa clé | `~/.eregion/identity/identity.pem`, monté par lui seul (`EREGION_IDENTITY_EXECUTOR_CERTIFICATE`, ce chemin par défaut) | `~/.eregion/dir-reader/reader.pem`, monté par la watch seule, en lecture seule (`EREGION_DIR_READER_CERTIFICATE`, ce chemin par défaut) |
| Ses montages | `runs/console/identity/` en lecture seule (les demandes de la console, la signature de l'opérateur à côté) ; `runs/identity/` (ses reçus, son statut) ; `~/.eregion/identity/` | ceux de la watch, et `~/.eregion/dir-reader/` |
| Son environnement | une liste fermée : son interrupteur `EREGION_IDENTITY_QUEUE` ; `EREGION_IDENTITY_TENANT_ID`, `EREGION_TENANT_ID`, `EREGION_IDENTITY_SUBSCRIPTION_ID`, `EREGION_IDENTITY_RG` (IR1cb) ; `EREGION_IDENTITY_EXECUTOR_CLIENT_ID` et le chemin de son certificat ; les listes `never_target` (celle du tenant réel, et celle du tenant de test, `EREGION_DIR_TENANT_NEVER_TARGET`) ; les clés publiques de la watch, de la console et de l'opérateur (`EREGION_OPERATOR_KEY`, IR1ch). **Aucune variable `AZURE_*` ni `ARM_*`**, rien de `x-env`, ni `~/.azure`, ni `~/.glorfindel`, ni la clé d'un autre service | `EREGION_DIR_READER_CLIENT_ID`, le chemin de son certificat, `EREGION_IDENTITY_TENANT_ID` et `EREGION_TENANT_ID` (comparés), `EREGION_DIR_TENANT_NEVER_TARGET` (IR1ca) |

La clé publique de l'opérateur, épinglée chez `identity` seul, est `EREGION_OPERATOR_KEY` : la ligne que
`make operator-key` imprime sur le poste (IR1ch, « Le geste de l'opérateur pour un verbe lourd
d'identité », ci-dessous).

**Le réseau sans point de jeton : la règle de l'hôte.** Sur Imladris, le point de jeton de la VM
(`169.254.169.254`) rend un jeton de l'identité managée, celle de la watch dans le tenant réel. Le réseau
`notoken` **en est coupé** par une règle de la chaîne `DOCKER-USER`, posée par l'hôte, comme le bac à
sable d'Orodruin (`infra/orodruin/main.tf`), **en tête de la chaîne** :

```bash
iptables -I DOCKER-USER -s 172.30.251.0/24 -d 169.254.169.254/32 -j DROP    # -I sans rang : en tête
```

Elle demande root : **le Makefile ne la pose pas**, le CD d'Imladris si (**IR1cj**, #1502, sous le
CODEOWNERS). `make imladris-cd-install` installe `infra/glorfindel-host/cd/notoken.sh` en
`/usr/local/libexec/eregion-notoken.sh` (à root, 0755 : systemd ne lance jamais la copie de
`~/.eregion-cd`, que l'utilisateur de la VM peut écrire), et deux unités : `eregion-notoken.service`
(`notoken.sh apply`, en root, au démarrage de l'hôte après Docker) et `eregion-notoken.timer` (15 s après
le démarrage, puis chaque minute : un Docker redémarré ou un pare-feu rechargé la perd). Le service
**ne démarre jamais Docker** (`Requisite=docker.service`, pas `Requires=`) : un démon que tu as arrêté reste
arrêté, la watch avec lui ; le passage échoue, la preuve vieillit, et `identity` est refusé. Chaque appel
d'`iptables` attend le verrou xtables 5 s au plus (`-w 5`) : Docker le tient pendant qu'il pose ses propres
règles (un `compose up`). `apply` retire la
règle de partout ailleurs dans la chaîne et la remet en tête (une règle `ACCEPT` posée avant elle ne la
contourne jamais), la relit, puis écrit la chaîne dans sa **preuve**, `/run/eregion-notoken-rules`
(à root, 0644, lisible sans root). `notoken.sh check` lit cette preuve : un fichier à root, de moins de
180 s, dont la première règle de `DOCKER-USER` est celle-ci ; l'installation s'arrête si elle ne la voit
pas. `make imladris-cd-uninstall` laisse la règle et ses unités (`identity` peut encore être là) : elles
ne se retirent qu'à la main, `identity` arrêté. La même règle servira FS1d, qui placera la console, le bot
et `restore` sur ce réseau, sans rien réécrire.

Ce que tu vois sur Imladris, la règle posée (depuis `make imladris-ssh`) :

```bash
sudo iptables -S DOCKER-USER | head -2      # -N DOCKER-USER, puis -A DOCKER-USER -s 172.30.251.0/24 -d 169.254.169.254/32 -j DROP
systemctl status eregion-notoken.timer      # active (waiting)
/usr/local/libexec/eregion-notoken.sh check && echo posée
```

**La preuve, puis une sonde, jugent chaque démarrage d'`identity`.** `make imladris-identity-start`
refuse tant que `eregion-notoken.sh check` ne voit pas la règle (non installée : `make
imladris-cd-install`). Puis la sonde
(`glorfindel/token_point.py`) ouvre une connexion vers `169.254.169.254:80` et rend l'un de trois verdicts :
**silencieux** (le délai de 3 s est écoulé), **joignable** (la connexion s'ouvre, ou elle est refusée :
quelque chose répond), **erreur** (toute autre erreur, immédiate : pas de route, `ENOBUFS`, un refus local —
elle ne dit rien de la coupure). Seul « silencieux » laisse démarrer. **Sa portée, dite (IR1ck)** : un
verdict d'un instant, depuis ce réseau, jamais la preuve de la règle. Le silence d'une règle DROP et celui
d'un point de jeton en panne le temps du délai se lisent pareil, et rien ne revérifie après le démarrage :
un point qui répond de nouveau ensuite n'arrête pas `identity`. La preuve de la règle sur l'hôte (IR1cj),
reposée chaque minute, ferme ce cas pour la règle ; le contrat de l'exécuteur à son démarrage (IR1cf), pour
l'exécuteur. La sonde sert deux fois :
- `make imladris-identity-start` la lance depuis un conteneur jetable sur `eregion-notoken`, avant de
  démarrer `identity` ;
- la commande du service est la garde de la sonde devant l'exécuteur (`python -m glorfindel.token_point
  guard …`) : `identity` démarré autrement (un `docker compose up` à la main) refuse de même.

Et Docker ne le relance jamais seul (`restart: "no"`) : un démon ou un hôte redémarré avant que la règle soit
reposée le ramènerait sans sonde. Après un redémarrage d'Imladris, `make imladris-identity-start` de nouveau ;
la règle posée au démarrage de l'hôte (IR1cj) n'y change rien : un arrêt dit vaut mieux qu'un démarrage sans
sonde. **Au redéploiement** (une release par le CD, ou `deploy.sh` à la main), `identity` qui tournait avant
est relancé par son geste (`identity_host.sh start` : ses montages, sa clé, la preuve de la règle, la sonde)
sur l'image neuve ; un refus le laisse arrêté, et le déploiement continue. `deploy.sh` le dit par des lignes
« ⚠ » : chaque ligne du geste refusé, marquée « ⚠ (identity_host.sh start) », puis « ⚠ identity ran before the
deployment and was not started again … ». Quand la bascule du CD réussit, il recopie ces lignes « ⚠ » dans son
journal (`make imladris-cd-status`). Dans `#deploy`, en orange, sans ta mention, il ne dit que son propre texte :
un texte constant pour chacun des trois messages fixes de `deploy.sh` sur `identity` (état inconnu, geste refusé,
release sans geste), reconnu quand une ligne lui est égale en entier, jamais par son début. Rien de la sortie du
geste, qui peut nommer l'infrastructure, ne sort du journal, pas même une ligne qu'elle coupe en deux par un `\r`,
un NEL ou un U+2028. Si `docker ps` échoue avant le déploiement, l'état d'`identity` n'est pas connu : il n'est ni arrêté ni
relancé (il peut tourner encore, sur l'image d'avant), et la ligne le dit, avec `docker ps --filter
label=com.docker.compose.service=identity` et `make imladris-identity-start`. Une release d'avant IR1ci, sans ce geste, l'arrête.
L'exécuteur refuse aussi lui-même
(IR1cf, `startup_refusal`), comme `restore` (`glorfindel/restore_executor.py`). **Le réseau est d'une seule instance** :
son nom et son sous-réseau sont fixes (la règle les vise) ; deux instances d'Eregion sur un même hôte
(`make team-start`) ne peuvent pas démarrer chacune son `identity`.

**Le SSH de ces trois cibles** est celui du tunnel : `imladris-known` avant tout envoi (sans
`HOST_SSH_FINGERPRINT`, rien ne part), puis `ssh_opts.sh check` (l'adresse, l'utilisateur, la forme épinglée),
et `ssh -F none … -o GlobalKnownHostsFile=/dev/null -o UpdateHostKeys=no` : le `known_hosts` dédié est la
seule source de confiance. `ROTATE`, `IDENTITY_CERT_OUT` et `READER_CERT_OUT` passent par l'environnement,
comme des données (`$(value …)`) : des espaces, des guillemets, un `$(…)` y sont inertes. Pour les clés,
`identity_certs.py draw` lance lui-même ce SSH et juge les octets exacts de sa sortie : aucune substitution
du shell n'ôte un saut de ligne final avant le jugement (IR1ck).

**Le geste 2, les deux clés tirées sur Imladris** (fenêtre A, sur le poste ; n'attend pas la release) :

```bash
make imladris-identity-certs        # ROTATE=1 : deux clés neuves
```

**Sur le poste d'abord, avant que rien ne parte** (IR1ck) : les deux destinations sont jugées et leur
répertoire essayé en écriture avant le SSH — un chemin absolu, un répertoire parent atteint sans lien ni
`..` (un `HOME` sous un lien : donner le chemin réel), ni lien, ni répertoire, ni fichier spécial, deux
fichiers distincts (aussi par un lien dur). Un refus là : « nothing is sent to Imladris, nothing is
written », aucune clé tirée ni tournée.

Sur Imladris (`infra/glorfindel-host/identity_host.sh`, sous l'utilisateur de la VM, jamais root, un geste à
la fois : un verrou), **les deux emplacements sont vérifiés avant tout changement** : aucun lien de `~` jusqu'à
la clé (`~/.eregion` compris), des répertoires et des fichiers de l'utilisateur, des fichiers réguliers, deux
répertoires distincts (ni le même par un montage), chaque clé sous un seul nom (un lien dur est refusé,
IR1ck). Chaque
clé est tirée par `openssl` (RSA 3072, un certificat de 90 jours) dans son répertoire, `0700`, le fichier
`0600`. Une clé déjà tirée est gardée, remise en `0600`, son certificat renvoyé ; `ROTATE=1` tire les deux
nouvelles **avant** qu'aucune ne remplace l'ancienne. Si celle du lecteur ne peut pas être posée, la place
d'`identity` est remise telle qu'elle était : son ancienne clé, ou aucune au premier tirage (IR1ck) ; si
même cette remise échoue, le geste le dit (« identity's place could not be put back ») et nomme où
l'ancienne attend (`…/prev.pem`). Le certificat de l'application change à chaque rotation : le geste 3 de
nouveau. **S'ils appartiennent à
root** (une release a recréé la watch avant ce geste : Docker a fait `~/.eregion/dir-reader` pour son
montage, à root ; depuis IR1cj, `deploy.sh` le crée avant, en 0700, et dit s'il est déjà à root), depuis le
shell de `make imladris-ssh` :
`sudo chown -R "$(id -u):$(id -g)" ~/.eregion/dir-reader ~/.eregion/identity`, puis la cible de nouveau.

**Seules les parties publiques reviennent.** La réponse est gardée en mémoire, jamais écrite avant d'être
jugée (`infra/glorfindel-host/identity_certs.py`) : deux sections exactement, `identity` puis `reader`, un
certificat chacune et rien d'autre — aucune ligne avant, entre ou après, aucun autre bloc. Chaque certificat
est relu par `openssl` et réécrit tel qu'il l'imprime ; les deux sont jugés avant qu'aucun ne soit écrit ;
leurs destinations, jugées avant le SSH (ci-dessus) : `~/eregion-secrets/identity.crt` et
`~/eregion-secrets/dir-reader.crt` (`IDENTITY_CERT_OUT=`, `READER_CERT_OUT=` pour d'autres chemins), `0600`.
Si la seconde ne peut pas être écrite, la première est remise (l'ancienne partie, ou aucune) ; si cette
remise échoue aussi, c'est dit : écrire les deux de nouveau (IR1ck).
Ce que le poste peut refuser, il le refuse ; ce qui empêche une clé de voyager, c'est Imladris, qui n'imprime
que des certificats (`openssl x509`). **Ce qu'elle doit montrer** : deux lignes `✓ … its public part in …`,
et aucune ligne `BEGIN` à l'écran.

**Le geste 3**, en fenêtre B : `identity_enabled = true` et `watch_reader_enabled = true` dans
`infra/dir-tenant/dir_tenant.auto.tfvars` (IR1cc) ; les deux parties publiques restent où ce geste les a
écrites, et `make` les y lit avec leur fin (`DIR_IDENTITY_CERT`, `DIR_READER_CERT` s'il a fallu d'autres
chemins) ; puis `make dir-tenant-plan`, relu, puis `make dir-tenant-apply`. Le détail, le plan attendu et
les sorties : « Le tenant de test dédié », « `identity` et le lecteur de la watch (IR1cc) ».

**Le geste 5, après la release** qui porte IR1ca à IR1ci et IR1d, et son déploiement par le CD :

1. dans `infra/glorfindel-host/host.env`, les lignes du bloc IR1ci de `host.env.example` : le tenant de
   test et le tenant réel, l'abonnement et le groupe du tenant de test, l'application d'`identity` et
   celle du lecteur (les sorties `dir_tenant_identity_client_id` et `dir_tenant_watch_reader_client_id`
   d'`infra/dir-tenant`, lues en fenêtre B), la liste `EREGION_DIR_TENANT_NEVER_TARGET` (la sortie
   `dir_tenant_never_target`, telle quelle), la clé publique
   de l'opérateur (la ligne `EREGION_OPERATOR_KEY=ed25519:…` que `make operator-key` imprime sur le poste,
   IR1ch, ci-dessous), puis `EREGION_IDENTITY_QUEUE=1`, sans blanc ni guillemets. Les chemins des
   certificats : rien à écrire, le compose les connaît ;
2. `make imladris-push` : `host_env.py --check` lit ces valeurs comme Compose les donne au conteneur
   (`" 1 "` n'est pas `1`), et refuse un interrupteur autre que `1`, un id qui n'est pas un GUID, une clé
   de l'opérateur qu'`identity` ne lirait pas, et, l'interrupteur posé, une des variables d'`identity`
   vide (la clé de l'opérateur comprise), les deux tenants égaux, ou l'abonnement du tenant de test égal à
   `AZURE_SUBSCRIPTION_ID` — la variable nommée, jamais sa valeur. **Aligné sur le plus strict des deux,
   le conteneur ou `--check`** (IR1ck), interrupteur posé ou non : un groupe qu'`identity` ne prend pas
   (`identity_tenant.group_name` : ni `.`, ni `..`, ni chemin, ni point final), un `$` (Compose
   remplacerait ce qui le suit), et une valeur réduite à un commentaire (`X=   # plus tard` : Compose
   passe `# plus tard` au conteneur, ce n'est pas une valeur vide) — laisser la valeur vide, le
   commentaire sur sa propre ligne ;
3. **la watch recréée**, pour qu'elle prenne ses nouvelles variables (le lecteur, le tenant de test, la
   liste `never_target` du tenant de test) : `make imladris-push` ne touche pas les conteneurs, et un
   `restart` garde l'ancien environnement. Depuis le poste :

   ```bash
   make imladris-identity-watch
   ```

   Sur Imladris, avant de la recréer (IR1ck) : les deux répertoires de clés sous `~`, sans lien à aucun
   niveau, deux répertoires distincts (pas un montage de l'un sur l'autre), chaque clé sous un seul nom
   (aucun lien dur) ; `~/.eregion/dir-reader` un répertoire de l'utilisateur, non un lien, remis en
   `0700` (fait s'il manque). Ce geste ne relit ni le propriétaire de `~/.eregion/identity` ni celui des
   clés, ni qu'elles sont des fichiers réguliers : c'est le geste 2 qui le fait. Puis ses montages tels
   que Compose les résout : des montages `bind` ou `tmpfs` seulement (un volume nommé est refusé : la
   source de son pilote n'est pas relue), celui du lecteur exactement `~/.eregion/dir-reader`, en lecture
   seule, et aucun montage qui montrerait `~/.eregion/identity` (le même, dessous ou dessus, par un lien
   ou non). Recréée, ses deux variables relues dans le conteneur. Ce qu'il doit montrer :
   `✓ the watch recreated…` ;
4. `make imladris-identity-start` : sur Imladris, un geste à la fois ; `identity` arrêté s'il tournait, et
   vu arrêté (un `docker compose ps` en échec n'est pas « arrêté » : rien ne démarre, IR1ck) ; ses montages
   tels que Compose les résout (`EREGION_RUNS` compris : exactement ses trois, sous `~`, sans lien à aucun
   niveau, aucun sous `~/.eregion` hors sa clé, aucun qui montre `~/.eregion/dir-reader`), faits par
   l'utilisateur ; sa clé, un fichier régulier de l'utilisateur, `0600`, lisible, sous un seul nom ;
   l'image qui tourne vérifiée (elle doit porter l'exécuteur, IR1cf) ; son ancien conteneur retiré (Compose
   garde tel quel un conteneur inchangé, arrêté après un `stop` ou un redémarrage d'Imladris : le conteneur
   jugé est toujours neuf, fait de la configuration lue, IR1ck), un nouveau créé sans démarrer,
   puis **relu par son identifiant** (IR1ck) : créé, sur `eregion-notoken` seul (mode réseau et réseaux),
   jamais relancé par Docker, exactement ses trois montages — sinon retiré, rien ne démarre ; le
   sous-réseau du réseau relu ; la sonde (silencieux, ou rien ne démarre, le conteneur retiré) ; puis **ce
   conteneur-là** démarré par son identifiant (`docker start <id>`), sa garde d'entrée sondant de nouveau,
   puis les refus de l'exécuteur lui-même (`startup_refusal`, une seconde sonde) et son contrat. **Le ✓
   attend que l'exécuteur dise qu'il a démarré** (IDS1, #1661) : sa ligne de départ, au début d'une ligne
   de sa sortie standard (`identity: runs/console/identity → runs/identity (key …)`, qu'il n'imprime
   qu'une fois son contrat lu et armé : un contrat passif le fait sortir), le conteneur tournant encore.
   Le geste regarde tout de suite, puis après chaque seconde d'attente, pendant au plus `START_WAIT` = 86
   secondes (`identity_host.sh` : 87 regards, 86 pauses d'une seconde, plus le temps des appels à docker).
   La borne couvre les deux sondes du point de jeton (3 s chacune quand il se tait, `token_point.TIMEOUT_S`),
   puis le budget que l'exécuteur se donne pour lire son contrat dans Graph (60 s,
   `identity_contract.READ_BUDGET_S` : aucune lecture ne part après, chaque attente du socket est coupée à
   ce qui reste ; épuisé, le contrat est passif et l'exécuteur sort, une sortie que le geste voit), plus
   20 s de marge pour ce que ce budget ne compte pas : le démarrage de Python (environ 0,5 s), ses deux
   jetons tirés de son certificat (Graph, ARM : `azure.identity` n'en borne aucun), la lecture de ses rôles
   Azure dans ARM après Graph (15 s au plus par attente du socket). 2 × 3 + 60 + 20 = 86 ; un test lit les
   deux constantes dans leurs fichiers et rougit si l'une monte. Le prix : un exécuteur muet n'est refusé
   qu'au bout de 86 s, et un redéploiement attend autant. Le conteneur sorti avant (sa garde a refusé, ou
   l'exécuteur, ou il a échoué), ou muet jusqu'à la borne (« identity did not say it started within
   86 s ») : ses 50 dernières lignes
   (`docker logs --tail 50 <id>`) sont imprimées sur la sortie d'erreur, rien d'autre, puis il est
   retiré, et c'est dit, le geste en échec : ses journaux partent avec lui, ces lignes sont les seules
   qui restent. Jamais un ✓ sans la ligne. Chaque regard lit les journaux d'abord, l'état ensuite : un
   ✓ veut dire « la ligne était écrite, et le conteneur tournait après ». Tout refus laisse `identity`
   arrêté ; au redéploiement,
   `deploy.sh` le dit donc par ses lignes « ⚠ » (`identity_again`, plus haut). Ce qu'il fait ensuite, il le dit dans
   `docker compose logs identity`.

   **Ce qui reste à mesurer au premier passage au banc** (IR1e) : que 86 secondes suffisent à
   l'exécuteur pour démarrer et lire son contrat sur Imladris (ses jetons et sa lecture dans ARM ne sont
   bornés que par la marge) ; trop court, le geste refuse et retire un `identity` qui aurait démarré (le
   côté sûr) : la borne se monte alors dans `identity_host.sh`. La relecture du conteneur créé suppose deux comportements de Docker : que
   `NetworkSettings.Networks` est rempli pour un conteneur seulement créé, et que le `tmpfs` de `/tmp`
   n'apparaît pas dans `Mounts`. Si l'un des deux est faux, le geste refuse toujours ; il ne laisse rien
   passer.

**Ce qu'IR1cj (#1502, sous le CODEOWNERS) a branché** :
- la règle `DOCKER-USER` (ci-dessus), reposée chaque minute, et sa preuve lisible sans root ;
- `runs/identity` nommé par `deploy.sh` avec les autres répertoires d'écrivain (jamais un lien) ;
- `~/.eregion/dir-reader` fait par `deploy.sh`, `0700`, au nom de l'utilisateur, avant le démarrage de la
  watch (déjà à root : dit, jamais un arrêt) ; `~/.eregion/identity` reste fait par le geste d'`identity`
  (`identity_host.sh`, `certs` et `start`), que seul ce service monte ;
- `identity` relancé au redéploiement par son geste (ci-dessus), son refus recopié au journal du CD et dit
  dans `#deploy` quand la bascule réussit ; après un redémarrage d'Imladris, `make imladris-identity-start` de
  nouveau ;
- le SSH isolé dans `HOST_SSH_OPTS` lui-même, pour toutes les cibles : `-F none` en tête,
  `GlobalKnownHostsFile=/dev/null`, `UpdateHostKeys=no` (`ssh_opts.sh print`), et le fichier d'hôtes épinglé
  qui ne tient que la clé d'Imladris (`known_host.sh`, `ssh_opts.sh check` : ni autre clé, ni ligne `@`).
  **`~/.ssh/config` n'est plus lu pour Imladris** (`-F none`, toutes les cibles : tunnel, `imladris-*`,
  gestes d'`identity`) : ce que tu y avais réglé pour elle (`User`, `IdentityFile`, `ProxyJump`,
  `ServerAliveInterval`) ne compte plus. L'utilisateur se pose par `HOST_USER`, la clé par `HOST_SSH_KEY`
  (sinon l'agent SSH) ; un rebond n'est pas pris. Le même fichier d'hôtes à une clé vaut pour
  `orodruin-known` (`~/.eregion/orodruin_known_hosts`) : après une reconstruction d'Orodruin, retire-le ;
  le suivant n'écrit que la nouvelle clé ;
- la watch recréée par le CD ou `deploy.sh` passe d'abord par les contrôles de `make
  imladris-identity-watch` (`identity_host.sh watch-check`) : s'ils refusent, rien n'est recréé.

**Ce qui reste** : un redémarrage d'Imladris ou du démon Docker remonte la watch (`restart:
unless-stopped`) sans aucun contrôle : Docker relit alors le chemin de `~/.eregion/dir-reader` tel qu'il
est à ce moment, lien compris. La séparation des clés n'est vérifiée qu'au moment d'un geste.

### L'exécuteur d'identité : ce qu'il fait, son débit (IR1cf, #1603)

`identity` (`python -m glorfindel.identity_executor`, la commande du service derrière la garde de la sonde)
relève les demandes de la console (`runs/console/identity/`), les juge, et ne fait qu'un verbe et son retour :
**désactiver le principal d'une application inscrite dans le tenant de test**, puis le réactiver
([`design/reponse-identite.md`](design/reponse-identite.md), §9.2, §9.14). Tout autre verbe est refusé
(`not_executed`).

**Il refuse de démarrer**, et le dit sur sa sortie d'erreur (`docker compose logs identity`), sans
l'interrupteur `EREGION_IDENTITY_QUEUE=1` ; sans les deux tenants nommés à part (`EREGION_IDENTITY_TENANT_ID`,
`EREGION_TENANT_ID`, `EREGION_IDENTITY_SUBSCRIPTION_ID`, `EREGION_IDENTITY_RG`) ; sans une liste
`EREGION_DIR_TENANT_NEVER_TARGET` lisible ; sans les clés publiques de la watch (`EREGION_WATCH_KEY`), de la
console (`EREGION_QUEUE_KEYS`, `console=ed25519:…`) et de l'opérateur (`EREGION_OPERATOR_KEY`) ; avec un réglage
régional (CERT2) ; quand le point de jeton lui répond ; sans le magasin des cartes (il relit chaque carte avant
d'agir) ; puis quand son contrat le dit passif. Un seul `identity` par `HOME`.

**Le débit : l'option C** (décision de Jonathan, 04/12) :
- **un verbe par carte**, son retour à part (`card_rate`) ;
- **un verbe par heure pour tout le tenant de test, retour compris** (`tenant_rate`). **Un retour après une
  désactivation attend donc la fin de l'heure** : réactiver le principal tout de suite, c'est un geste à la
  main dans le tenant de test.

Un refus du débit fait une carte `identity_held` (« identity verb held by the rate », moyenne, jamais une décision) qui dit
quand le verbe suivant peut partir ; redemander depuis la console après cette heure.

**Ce qu'il écrit**, dans ses seuls répertoires :
- `~/.eregion/identity/executions.json` : son registre des exécutions. Un verbe y est pris, durablement, avant
  l'appel à Graph : un arrêt entre les deux le laisse pris (`interrupted`), jamais rejoué. Un verbe pris dont
  la fin manque (`failed`, `interrupted`), ou que Graph relu ne montre pas, se vérifie à la main dans le
  tenant de test : Graph a pu agir. Il fait une carte `identity_uncertain` (« identity verb's outcome
  uncertain », haute, jamais une décision) ; un verbe coupé par un arrêt la fait au redémarrage ;
- `~/.eregion/identity/seen.json` : ses nonces ; `identity_ed25519` : sa clé (sa partie publique,
  `EREGION_IDENTITY_KEY`, ci-dessus) ;
- `runs/identity/<service>-<id>.json` : le reçu de chaque demande (`received`, puis `refused` avec son code,
  `done` avec ce que Graph relu dit, ou `failed`), et `runs/identity/status.json` toutes les 10 s, signés ;
- une carte décidée par le code pour un refus critique (une demande forgée, rejouée, d'un autre service, une
  approbation qui ne tient pas, une cible de `never_target`, une preuve absente) ou un registre illisible.

**Ce qui reste avant son premier démarrage sur Imladris** : le magasin des cartes (`~/.glorfindel/`) n'est pas
monté dans son conteneur (IR1ci : « ni `~/.glorfindel` ») ; `identity` refuse donc de démarrer. Le montage est
tranché A par Jonathan le 07/12 : le magasin en lecture seule, les cartes d'`identity` déposées signées dans
`runs/identity/` et ouvertes par la watch (FS1). Un lot de suite le code avant le premier vrai verbe, dans le
compose et `identity_host.sh` (sous le CODEOWNERS) ; d'ici là, `identity` écrit encore ses cartes lui-même.

### La watch accorde chaque écriture d'identity à son reçu (IR1d, #1651)

La règle du banc `entra-identity-write-dir-tenant` (backend dédié `dir_tenant`, sa couche du banc) lit,
toutes les 2 minutes sur l'heure passée, **chaque écriture réussie d'une application** dans le journal
d'audit du tenant de test, sans filtre d'opération ; l'acteur y est dit par son `appId` ou par son principal
(`servicePrincipalId`). Le filtre de l'acteur est dans le code :

- une ligne sans `appId` (son principal seul) : **une carte**, de qui est l'écriture ne peut se dire (du
  bruit accepté : le tenant de test est dédié, ses écritures d'application rares) ;
- une ligne d'une autre application que celle d'`identity` (`EREGION_IDENTITY_EXECUTOR_CLIENT_ID`) :
  écartée, comptée — sauf si un reçu d'`identity` la couvrirait (même principal, même verbe, `done`, dans sa
  fenêtre) : alors une carte, l'identifiant configuré n'est sans doute pas l'`appId` d'`identity` ;
- chaque ligne d'`identity` est tenue face à ses reçus (`runs/identity/` sous le répertoire des runs de la
  watch, monté en lecture seule chez elle, lus par leur seule vérification,
  `eregion_core/identity_receipts.py`, avec la clé que la watch épingle, `EREGION_IDENTITY_KEY`) :
  - **avec son reçu juste**, rien : signé par la clé d'`identity`, `done`, le même principal, le même verbe
    (la valeur d'`AccountEnabled` : `false` la désactivation, `true` la réactivation), signé au plus
    5 minutes après l'écriture et au plus 2 minutes avant, et lié à aucune autre écriture (un reçu vaut une
    écriture, ses liaisons gardées 6 h dans le statut de la règle) ;
  - **sinon, une carte critique** (« GlorfindelUnreceipted », la raison en mots), décidée par le code : ni
    modèle, ni action, un plan sans verbe. Dans le doute, la carte s'ouvre : aucun reçu, une autre clé, un
    reçu retouché, un autre verbe, un autre principal, hors de sa fenêtre, pas `done`, déjà lié ; une
    écriture d'`identity` qui n'est pas `AccountEnabled` (« Update application » sous son identité compris),
    son heure illisible ; la clé ou l'application d'`identity` absente ou mal formée (chaque ligne une
    carte, et la watch le dit une fois) ; les reçus illisibles ou plus de 2000.

Chaque ligne n'est comptée qu'une fois (la règle relit l'heure à chaque passe ; sa carte part une fois) :
`executor_receipts_matched`, `_cards`, `_aside` dans le statut de la règle (`rule_status.json`, `status_snapshot`), avec
le problème de configuration s'il y en a un.

**La clé d'`identity`, épinglée à la watch.** `identity` tire sa clé à son premier démarrage
(`~/.eregion/identity/identity_ed25519` sur Imladris) ; `runs/identity/` est créé par `deploy.sh` (la
migration des runs) et par `identity_host.sh`, sans geste à part. Le mode opératoire, une fois `identity`
démarré (`make imladris-identity-start`) :

1. `make imladris-identity-key` : lit, dans le conteneur d'`identity` sur Imladris, la moitié **publique**
   seule et imprime la ligne `EREGION_IDENTITY_KEY=ed25519:…` (son empreinte suit, à part). `identity` dit
   la même ligne dans son journal à chaque démarrage. Si `identity` ne tourne pas, la cible le dit et ne
   rend rien.
2. Copier la ligne dans le `host.env` du poste (elle remplace `EREGION_IDENTITY_KEY=`), puis
   `make imladris-push`, qui porte `host.env` sur Imladris et la passe à la watch.
3. Vérifier : le statut de la règle ne dit plus `unset` ni `malformed`
   (`executor_receipts_config`), et une désactivation faite par `identity` passe sans carte.

Une nouvelle clé (la clé effacée, `identity` en tire une autre) : refaire 1 à 3 ; d'ici là, chaque écriture
d'`identity` fait une carte.

**Avant de la croire au banc** : la forme réelle de la ligne (`ModifiedProperties`, l'acteur par son
`appId`, hypothèse H-k) se mesure à IR1e. **Ce qui reste muet** (la requête ne le rend pas) : une écriture sans
`TargetResources`, une seconde écriture de même `CorrelationId` et même cible (réduite à la plus récente),
une ligne ingérée plus d'une heure après son `TimeGenerated`, un acteur qui ne dit ni `appId` ni
`servicePrincipalId` ou qui agit comme utilisateur (`InitiatedBy.user`) ; un client id bien formé mais faux, pour une
écriture d'`identity` qu'aucun reçu ne couvre ; un `rule_status.json` illisible au démarrage efface les
liaisons (un reçu pourrait couvrir une seconde écriture dans sa fenêtre de 7 minutes). **Ce qui fait du
bruit** : un reçu encore `received` quand la ligne est lue, un retry du SDK sous un autre `CorrelationId`, un
acteur journalisé sans `appId`, une autre application qui écrit le même verbe sur le même principal dans la
fenêtre d'un reçu — chacun une carte ([`design/reponse-identite.md`](design/reponse-identite.md), §9.17).

### Le geste de l'opérateur pour un verbe lourd d'identité (IR1ch, #1503)

Un verbe lourd d'identité (désactiver le principal d'une application, §9.2 de la conception) ne part
jamais sur un clic seul : la console dépose la demande, **l'opérateur l'approuve sur son poste**, avec
sa clé, le nom de la cible tapé, puis les 8 premiers caractères de son object id **lus sur la carte
Discord** ([`design/reponse-identite.md`](design/reponse-identite.md), §9.13 ; IR1cm).
Le retour (réactiver) reste un clic.

```bash
make operator-key                            # une fois, sur le poste : la phrase deux fois, tire la clé, imprime son épingle
make identity-act REQUEST=<id> [DRY_RUN=1]   # à chaque verbe lourd : la commande que la carte donne
```

- **`operator-key`** tire la clé Ed25519 de l'opérateur dans `~/.eregion/operator/operator_ed25519`,
  **chiffrée par une phrase de passe** (Q9.9) : tapée deux fois dans le terminal, au moins 12 caractères,
  jamais en argument ni en variable d'environnement. Une clé déjà là : sa phrase une fois, jamais retirée.
  Elle imprime `EREGION_OPERATOR_KEY=ed25519:…` et son empreinte : cette ligne va dans le `host.env`
  d'Imladris (l'environnement d'`identity`), puis `make imladris-push`. Refusée sur Imladris (la clé vit
  sur le poste : root sur Imladris la tiendrait), dans une session d'agent et sans terminal. **Pourquoi la
  phrase** : les sessions de code tournent sous l'utilisateur de l'opérateur et liraient un fichier en
  clair ; le refus de session est la garde de la commande, pas celle de la clé. Ce qu'elle ne borne pas : une session
  qui change ce que l'opérateur exécute (son dépôt, son venv, son shell) peut prendre la phrase quand il la
  tape — la clé matérielle le bornerait (§9.13).
- **`identity-act`** (`scripts/identity_act.py`) : refusée dans une session d'agent, sur Imladris et
  sans terminal ; la clé chargée, jamais tirée ; la demande lue sur Imladris par le SSH épinglé
  (`HOST_SSH_FINGERPRINT`, comme `make bench-run`), jamais à travers un lien ; montrée champ par champ
  en JSON, avec son empreinte, chaque champ en entier, tout caractère hors d'ASCII écrit `\uXXXX` ; le nom
  de la cible tapé tel quel, puis « [y/N] » ; la phrase de passe, tapée sans écho (un terminal qui ne peut
  pas la cacher refuse) ; l'empreinte de la demande et le nom signés ; l'approbation déposée à côté de la
  demande, `eregion/runs/console/identity/<id>.operator.json` sur Imladris, valable 5 minutes. Le SSH est
  celui d'IR1ci (`-F none`, le `known_hosts` dédié seul) ; sur Imladris, `scripts/identity_remote.py` lit et
  dépose sans suivre aucun lien. **IR1cl** : la cible montée dans un cadre (le verbe, le tenant, l'object
  id du principal) avant le JSON, jugés comme `identity` les juge (un tenant ou un object id qu'il refuserait
  n'est jamais montré ni signé) ; `HOST_SSH_FINGERPRINT` requise, SSH ne voit qu'une copie privée de la
  seule clé qu'elle désigne (un `TMPDIR` qui n'est pas un chemin absolu simple : refusé avant SSH) ; le répertoire est celui que Compose résout pour `identity` (son montage), et
  un dépôt à l'issue inconnue est dit **incertain** : refaire le geste, une approbation neuve remplace
  l'autre (§9.13). La clé demande le paquet `bcrypt` (`make install`). `DRY_RUN=1` : tout, sauf le dépôt. Depuis le téléphone : la même
  commande, dans le terminal du poste ([`demarrer/mobile.md`](demarrer/mobile.md)).
  **IR1cm** (#1611) : après le nom, la commande demande **les 8 premiers caractères de l'object id du
  principal, tels que la carte Discord les montre** (le champ « Confirm the target (make identity-act) »,
  écrit depuis la proposition que la watch a signée) : exactement 8 parmi `0-9`, `a-f`, majuscules
  acceptées ; sinon rien n'est signé. Le cadre et le JSON les masquent (`********-…`) : ils se lisent sur
  Discord, jamais dans ce que la console a écrit. Depuis le téléphone (MOB1) : Discord dans une
  application, le terminal du poste dans une autre. Une carte qui dit « not shown: the bot pins no watch
  key » : le bot n'a pas `EREGION_WATCH_KEY` dans son environnement, rien ne peut être approuvé depuis elle.
  **Avec le `docker-compose.yml` livré, c'est le cas** : le service `bot` ne reçoit pas encore cette clé, la
  carte dit « not shown » tant qu'elle ne lui est pas donnée ; une suite le portera (après IR1cj). Une clé
  mal formée est dite telle (« … is not a watch key »), jamais absente, et jamais réécrite. Toute suite des
  8 caractères que la console aurait écrite ailleurs dans la demande (`by.name`, `service`, `card`) est
  masquée elle aussi (§9.13 : ce qui reste en limite connue).
- **Ce qu'`identity` en fait** (IR1cf) : il vérifie l'approbation avec la clé qu'il épingle
  (`eregion_core/identity_operator.py`) — la signature, la clé, la demande par son empreinte, les 8
  caractères comparés à la proposition de la watch (un autre principal : `target_mismatch`, critique), la
  fraîcheur, le nonce —, puis compare le nom tapé au nom qu'il relit dans Graph. Une clé tirée de nouveau
  se réépingle (`unknown_key` sinon) ; une approbation périmée se refait (`expired`).
- **L'horloge du poste.** Le poste signe l'heure, Imladris la juge (une minute d'écart admise). Un
  `expired` ou un `not_yet_valid` à peine signé : comparer `date -u` sur le poste et sur Imladris ; dans WSL,
  après une veille, `sudo hwclock -s` (ou `wsl --shutdown` depuis Windows) remet l'horloge à l'heure. La
  commande dit l'heure de sa signature.

### Le principal Managed Service Identity (MID1, #981)

Quand une ressource reçoit une identité managée affectée par le système, Azure crée son principal de
service et y pose un certificat. Entra ID l'écrit « Add service principal », sur un `ServicePrincipal`,
par le principal « Managed Service Identity » du tenant : `InitiatedBy.app.servicePrincipalId`, l'`ActorId`
de la règle `entra-credential-added`, `ActorAppId` vide ; l'identifiant `KeyType=AsymmetricX509Cert,
KeyUsage=Verify, DisplayName=CN=<guid>`. Le 20/11, la Logic App du drill, recréée après des applies
ratés, en a fait cinq cartes hautes sur Imladris (six lignes), chaque fois un autre principal, jugées
Wrong. L'adaptateur d'Entra écarte désormais une telle ligne, comptée et dite, **seulement** quand son
`ActorId` est l'object id de ce principal, donné à la watch par `EREGION_ENTRA_MSI_ACTOR_ID`
(`docs/glorfindel.md`, « Le certificat qu'Azure pose sur une identité managée »). Le nom n'est jamais
une preuve : il sert à trouver le principal, pas à le reconnaître.

**Le modop de la variable** (une fois déployée une release qui contient MID1, la 0.6.4) :

- **La valeur** : l'object id (`id`, pas l'`appId`) du principal de service « Managed Service
  Identity » du tenant. Un GUID, aucun secret, jamais dans le dépôt ni affiché.
- **La commande qui la lit** (en lecture seule, sous ton `az login`) : `az ad sp list --filter
  "displayName eq 'Managed Service Identity'" --query '[].id' -o tsv` — un seul GUID attendu.
  `--filter` est le filtre OData exact d'`az ad sp list` ; `--display-name` prend tout nom qui
  **commence par**.
- **Où l'écrire** : `infra/glorfindel-host/host.env`, par le shell (`echo "EREGION_ENTRA_MSI_ACTOR_ID=$(…)"
  >> $F`, jamais recopiée de l'écran), puis `make imladris-push` (qui lance `host_env.py --check`), puis
  la watch recréée sur Imladris (`docker compose up -d watch` ; un `restart` ne relit pas `.env`).
  Sur un poste, la même ligne dans `.envrc` : `host_env.py` la recopie dans un `host.env` neuf.
- **Les contrôles, sans afficher la valeur** : une seule ligne ajoutée et un GUID (`grep -cE`) ;
  `az ad sp show --id "$ID" --query "[displayName, appOwnerOrganizationId == '<ton tenantId>']"`
  rend « Managed Service Identity » et `False` (l'application appartient à Microsoft, pas au tenant) ;
  sur le workspace, l'`ActorId` des « Add service principal » de « Managed Service Identity » des
  30 derniers jours est cet id (au moins les six lignes du 20/11) ; sur Imladris, `docker compose exec
  watch sh -c 'test -n "$EREGION_ENTRA_MSI_ACTOR_ID" && echo posée'`. `host_env.py --check` refuse une
  valeur qui n'est pas un GUID, la variable nommée, jamais la valeur.
- **Les commandes complètes, dans l'ordre** : `infra/glorfindel-host/README.md`, « Le principal Managed
  Service Identity (MID1) ».
- **Sans elle** (vide, ou absente) : rien n'est écarté, les cartes reviennent ; le statut de la règle
  le dit à chaque passage (`msi_certificate.config` : `unset`), le journal de la watch une fois, et le
  détail de la règle dans la console. Mal formée (si elle passait sans `--check`) : `malformed`, dit
  en orange sur la ligne de la règle (« ⚠ MSI id »), rien d'écarté.
- **Pour revenir aux cartes** : vider la variable, `make imladris-push`, la watch recréée.

### L'identité d'Orodruin (SLF2, #1010)

Orodruin publie ses fenêtres et le rapport de chaque run dans le canal d'exercices
(`EREGION_EXERCISE_CHANNEL`), sur le compte de la voie de retour de la watch : un `PutBlob` depuis son
adresse privée. Le 21/11, une telle écriture (un rapport de run, `EgressBytes` 0) a fait une carte
`data-exfiltration-blob` non attribuée, un instantané proposé à 40 %, jugée Wrong. La watch écarte
désormais ces écritures, comptées et dites, **seulement** quand leur compte est celui du canal, leur
conteneur le sien et leur écrivain l'identité d'Orodruin, donnée à la watch par
`EREGION_ORODRUIN_PRINCIPAL_ID` (`docs/glorfindel.md`, « Le canal d'exercices d'Orodruin »). L'adresse n'est jamais une preuve. La watch ne connaissait pas cette identité :
`EREGION_PROTECTED_IDENTITIES` la tient, mais mêlée à celles des watches ; la variable nouvelle est la
plus étroite, un seul id. C'est celle que la composition du banc autonome lira (BNC4,
`docs/design/banc-autonome.md`, § 5.5) : un seul geste pour les deux.

**Le modop de la variable** (une fois déployée une release qui contient SLF2, la 0.6.4) :

- **La valeur** : l'object id du principal de l'identité managée de la VM d'Orodruin — ce que Azure
  Storage écrit en `RequesterObjectId`. Un GUID, aucun secret, jamais dans le dépôt ni affiché.
- **La commande qui la lit** : `terraform -chdir=infra/orodruin output -no-color -raw principal_id`
  (l'état d'Orodruin, en lecture seule).
- **Où l'écrire** : `infra/glorfindel-host/host.env`, par le shell (`print -r -- "EREGION_ORODRUIN_PRINCIPAL_ID=$P"
  >> $F`, jamais recopiée de l'écran), puis `make imladris-push` (qui lance `host_env.py --check`), puis
  la watch recréée sur Imladris (`docker compose up -d watch` ; un `restart` ne relit pas `.env`).
- **Les contrôles, sans afficher la valeur** : une ligne et un GUID (`grep -cE`) ; `az ad sp show --id
  "$ID" --query "[servicePrincipalType, displayName == '<nom de la VM d'Orodruin>']"` rend
  `ManagedIdentity` et `True` (le nom tiré de la sortie `vm_id`) ; sur Imladris, `docker compose exec
  watch sh -c 'test -n "$EREGION_ORODRUIN_PRINCIPAL_ID" && echo posée'`. `host_env.py --check` refuse
  une valeur qui n'est pas un GUID, la variable nommée, jamais la valeur.
- **Les commandes complètes, dans l'ordre** : `infra/glorfindel-host/README.md`, « L'identité
  d'Orodruin (SLF2) ».
- **Sans elle** (vide, ou absente) avec le canal configuré : rien n'est écarté, la carte revient ; le
  statut de la règle le dit à chaque passage (`exercise_channel.config` : `unset`), le journal de la
  watch une fois, la ligne de la règle dans la console en orange (« ⚠ Orodruin id ») et son détail.
  Mal formée : `malformed`, de même ; un canal absent ou une URL que le canal refuse (l'id posé ou
  non) : `no channel`.
- **Orodruin reconstruit** change d'identité : refaire le geste ; d'ici là, ses écritures refont leur
  carte, jamais un autre écart.
- **Pour revenir aux cartes** : vider la variable, `make imladris-push`, la watch recréée.

### L'identité d'Orodruin pour la levée (INJ1, #1586)

La levée après un restore (LEV3, `docs/glorfindel.md`, « L'exercice prouvé ») ne prouve un exercice
que par les gestes, sur la VM et dans la fenêtre, de l'identité d'Orodruin, que la watch lit dans
`GLORFINDEL_INJECTOR_PRINCIPALS`. Vide, aucun exercice n'est jamais prouvé : chaque restore suit la
règle d'un incident réel (une levée en probation, ou une carte), et la watch le dit une fois à son
démarrage (« Lift after a restore: GLORFINDEL_INJECTOR_PRINCIPALS empty… »). Rien d'autre ne change.

C'est la même valeur que `EREGION_ORODRUIN_PRINCIPAL_ID` (SLF2, ci-dessus) : l'object id du principal
de l'identité managée de la VM d'Orodruin, la sortie `principal_id` d'`infra/orodruin`. Un GUID, aucun
secret, jamais dans le dépôt. Plusieurs (un Orodruin reconstruit pendant qu'un ancien exercice se lit
encore) : séparés par des virgules ; la watch les compare en minuscules.

**Le geste**, depuis le poste, en zsh, une fois déployée une release qui porte INJ1 :

1. `make orodruin-principal` lit l'état d'Orodruin (en lecture seule) et imprime la ligne,
   `export GLORFINDEL_INJECTOR_PRINCIPALS=<object id>`, en minuscules. Refus clair, rien d'imprimé,
   si l'état ne se lit pas (`make orodruin-init`) ou si la valeur n'est pas un GUID ;
   `PRINCIPAL=<object id>` la force.
2. Cette ligne va dans le `.envrc` du poste, par le shell, jamais recopiée de l'écran
   (`L=$(make orodruin-principal) && print -r -- "$L" >> .envrc` ; rien n'est écrit sur un refus),
   puis `source .envrc`.
3. **Un `host.env` neuf** : `make imladris-env` la copie avec le reste. **Un Imladris en place** :
   `make imladris-env` refuse un `host.env` existant, et le laisse intact — le refaire depuis zéro
   perdrait tout ce qui y a été écrit à la main (le jeton de la console, redessiné ; les clés de la file
   d'actions et de la configuration, celles d'identité, la clé du harnais). `make imladris-env-injector`
   n'écrit que la ligne `GLORFINDEL_INJECTOR_PRINCIPALS` : remplacée si elle y est, ajoutée sinon,
   **toutes les autres lignes gardées à l'octet** (fins de ligne CRLF comprises) ; puis `host_env.py --check`.
   Le fichier est écrit à côté (`infra/glorfindel-host/.host.env.add`), puis renommé, et seulement s'il est
   écrit en entier (ATW1, #1608) : un disque plein arrête la commande sur l'erreur, `host.env` intact.
   Une ligne `export GLORFINDEL_INJECTOR_PRINCIPALS=…` dans `host.env` n'est ni vue ni remplacée (ni
   par `--check`) : `make imladris-env` n'en écrit jamais ; s'il y en a une, la retirer d'abord.
4. `make imladris-push`, **sans `HUMAN_ONLY=1`**, pendant qu'une **release publiée** tourne : le push
   garde alors le mode de chaque VM. Après un commit déployé à la main (`make imladris-start REF=…`),
   le push remet toutes les VM en `human_only` : attendre la release, ou pousser avant le `start`.
5. La watch recréée : `make imladris-ssh`, puis sur Imladris `cd eregion && docker compose up -d watch`
   (un `restart` ne relit pas `~/eregion/.env`).

**Les contrôles, sans afficher la valeur** : `grep -cE
'^GLORFINDEL_INJECTOR_PRINCIPALS=[0-9a-f,-]+$' infra/glorfindel-host/host.env` → 1 ; sur Imladris,
`docker compose exec watch sh -c 'test -n "$GLORFINDEL_INJECTOR_PRINCIPALS" && echo posée'` → posée ;
au démarrage, la ligne « Lift after a restore » ne paraît plus. `host_env.py` refuse une valeur mal
formée (la variable nommée, jamais la valeur), à l'écriture, au `--check` de `imladris-push` et à
`imladris-env-injector`. Seule la watch la reçoit (`docker-compose.yml`), comme
`GLORFINDEL_RESTORE_PRINCIPALS`.

**Orodruin reconstruit** change d'identité : refaire le geste (les trois variables, celles de SLF2 et de WHO2 aussi).
**Pour revenir à la règle d'un incident réel** : retirer la ligne du `.envrc` et de `host.env`, puis les
étapes 4 et 5.

### L'injecteur sur une carte (WHO2, #2021)

Une carte du plan de contrôle (`control_plane_change`) nomme l'appelant de l'opération. Sans cette
variable, celle d'Orodruin ne se lit que par un object id brut. Et la marque « exercise » ne regardait
que le créneau d'une fenêtre : une opération de n'importe qui, sur une VM inscrite et pendant une
fenêtre, comptait avec les exercices. Avec `EREGION_INJECTOR_OBJECT_ID`, la carte dit
« by Orodruin (injector host, <id>) ». Dans une fenêtre, une opération n'est un exercice que si Orodruin
l'a faite ; sinon la carte est réelle et dit pourquoi (`docs/glorfindel.md`, « L'injecteur reconnu »).

**Ce que coûte la variable vide** : rien n'est relâché. Les cartes du plan de contrôle d'un drill sont
réelles, avec la raison « EREGION_INJECTOR_OBJECT_ID is not set » : ce sont des cartes de détection
seule, sans action ni appel au modèle, qui comptent au réel (le disjoncteur, le budget, les règles).
Les signaux de l'intérieur de la VM (syslog, Perf) ne changent pas : ils n'ont pas d'appelant.

**Le modop de la variable**, une fois déployée une release qui porte WHO2 :

- **La valeur** : encore l'object id du principal de l'identité managée de la VM d'Orodruin, la même que
  `EREGION_ORODRUIN_PRINCIPAL_ID` (SLF2) et `GLORFINDEL_INJECTOR_PRINCIPALS` (INJ1). C'est la sortie
  `principal_id` d'`infra/orodruin`, ce que le journal d'activité écrit en `CallerObjectId` (la claim
  `oid`). Un GUID, aucun secret, jamais dans le dépôt ni affiché. Plusieurs valeurs, par exemple un
  Orodruin reconstruit pendant qu'un ancien drill se lit encore : séparées par des virgules ou des
  espaces, comparées en minuscules.
- **La commande qui la lit**, en lecture seule, depuis le poste, en zsh :
  `P=$(make -s orodruin-principal | sed 's/.*=//')`, qui lit l'état d'Orodruin et imprime la ligne
  d'INJ1. Sinon, sur Azure, l'identité de la VM d'Orodruin :
  `P=$(az vm show --ids "$ORO_VM_ID" --query identity.principalId -o tsv | tr A-F a-f)`. `$ORO_VM_ID`
  est la sortie `vm_id` d'`infra/orodruin` (`terraform -chdir=infra/orodruin output -no-color -raw vm_id`).
  La valeur n'est jamais recopiée de l'écran.
- **Où l'écrire** :
  - dans le `.envrc` du poste, par le shell : `print -r -- "export EREGION_INJECTOR_OBJECT_ID=$P" >> .envrc`,
    puis `source .envrc` ;
  - **un `host.env` neuf** : `make imladris-env` la copie avec le reste ;
  - **un Imladris en place** :
    `.venv/bin/python infra/glorfindel-host/host_env.py --add EREGION_INJECTOR_OBJECT_ID infra/glorfindel-host/host.env`.
    Cette commande n'écrit que cette ligne, toutes les autres gardées à l'octet, comme
    `make imladris-env-injector` le fait pour INJ1 ;
  - puis `make imladris-push`, sans `HUMAN_ONLY=1`, pendant qu'une release publiée tourne (INJ1, étape 4) ;
  - puis la watch recréée : sur Imladris, `cd eregion && docker compose up -d watch` (un `restart` ne
    relit pas `.env`).
- **Les contrôles, sans afficher la valeur** :
  - `grep -cE '^EREGION_INJECTOR_OBJECT_ID=[0-9a-f, -]+$' infra/glorfindel-host/host.env` rend 1 ;
  - `test "$EREGION_INJECTOR_OBJECT_ID" = "$GLORFINDEL_INJECTOR_PRINCIPALS" && echo même` rend « même »
    dans le shell du poste où `.envrc` est chargé ;
  - sur Imladris, `docker compose exec watch sh -c 'test -n "$EREGION_INJECTOR_OBJECT_ID" && echo posée'`
    rend « posée » ;
  - au drill suivant, la carte d'une Run Command d'Orodruin dit « by Orodruin (injector host, … ) » et
    porte la source `exercise`.
  - `host_env.py` refuse une valeur mal formée, à l'écriture, au `--check` d'`imladris-push` et à `--add`,
    en nommant la variable, jamais la valeur. Seule la watch la reçoit (`docker-compose.yml`).
- **Orodruin reconstruit** change d'identité : refaire le geste, avec les trois variables.
- **Pour revenir en arrière**, retirer la ligne du `.envrc` et de `host.env`, `make imladris-push`, puis
  recréer la watch. Les cartes du plan de contrôle dans une fenêtre redeviennent réelles. Ce n'est pas
  l'état d'avant WHO2, où elles étaient « exercise » : c'est le côté sûr.

### Le moteur Stratus et son abonnement dédié (WSUB1, #2052)

Le moteur Stratus agit dans un abonnement dédié, vide, et sa fenêtre d'exercice vise
`/subscriptions/<id>`, jamais une VM. Sans ces variables, la watch ne marque rien de cette fenêtre :
chaque carte du run est réelle. Avec elles, une opération du plan de contrôle rangée sur aucune VM
n'est un exercice que si son abonnement est l'abonnement dédié, qu'une fenêtre du moteur la couvre à son
heure, et que le moteur l'a faite ; sinon la carte est réelle et dit pourquoi (`docs/glorfindel.md`,
« La fenêtre du moteur Stratus sur son abonnement dédié »).

**Ce que coûtent les variables vides** : rien n'est relâché. Les cartes du run sont réelles, avec la
raison (« EREGION_STRATUS_SUBSCRIPTION is not set », « neither EREGION_STRATUS_OBJECT_ID nor
EREGION_STRATUS_CLIENT_ID is set ») : des cartes de détection seule, sans action ni appel au modèle, qui
comptent au réel.

**Le modop des variables**, une fois déployée une release qui porte WSUB1. Toutes sont des ids, aucun
secret, jamais dans le dépôt ni affichés ; la valeur n'est jamais recopiée de l'écran.

- **`EREGION_STRATUS_SUBSCRIPTION`** : l'id de l'abonnement dédié, la même valeur que dans
  `orodruin.env`. Jamais l'abonnement du banc (`AZURE_SUBSCRIPTION_ID` de la watch) ni un abonnement
  protégé : la watch refuserait (N8). En lecture seule, depuis le poste, en zsh :
  `S=$(az account list --query "[?name=='<nom-de-l-abonnement-dédié>'].id" -o tsv | tr A-F a-f)`.
- **`EREGION_STRATUS_CLIENT_ID`** : l'application (client id) du moteur, la même valeur que dans
  `orodruin.env`. En lecture seule :
  `A=$(az ad app list --display-name '<nom-de-l-application-du-moteur>' --query '[].appId' -o tsv | tr A-F a-f)`.
- **`EREGION_STRATUS_OBJECT_ID`** : l'object id du principal de service de cette application (celui
  qu'`infra/orodruin` reçoit en `stratus_principal_id`). En lecture seule :
  `O=$(az ad sp show --id "$A" --query id -o tsv | tr A-F a-f)`.
- **`EREGION_PROTECTED_SUBSCRIPTIONS`** : la même liste que dans `orodruin.env`, les abonnements
  d'Imladris et de la VM d'Orodruin quand ils diffèrent de celui du banc (le troisième champ de l'id ARM
  de chaque VM : `echo "$ORO_VM_ID" | cut -d/ -f3`, `$ORO_VM_ID` comme pour WHO2). Des GUID séparés par
  des virgules ou des espaces ; vide si tout est dans l'abonnement du banc.
- **Où les écrire** :
  - dans le `.envrc` du poste, par le shell, par exemple
    `print -r -- "export EREGION_STRATUS_OBJECT_ID=$O" >> .envrc`, une ligne par variable (celles
    qu'il porte déjà pour Orodruin restent), puis `source .envrc` ;
  - **un `host.env` neuf** : `make imladris-env` les copie avec le reste ;
  - **un Imladris en place**, pour chacune :
    `.venv/bin/python infra/glorfindel-host/host_env.py --add <NOM> infra/glorfindel-host/host.env`.
    Cette commande n'écrit que cette ligne, toutes les autres gardées à l'octet ; pour
    `EREGION_STRATUS_SUBSCRIPTION`, elle relit N8 contre l'`AZURE_SUBSCRIPTION_ID` et la liste protégée
    du fichier (ajouter la liste d'abord) ;
  - puis `make imladris-push`, sans `HUMAN_ONLY=1`, pendant qu'une release publiée tourne ;
  - puis la watch et la console recréées : sur Imladris, `cd eregion && docker compose up -d watch war-room`
    (un `restart` ne relit pas `.env`).
- **Les contrôles, sans afficher les valeurs** :
  - `grep -cE '^EREGION_STRATUS_(SUBSCRIPTION|OBJECT_ID|CLIENT_ID)=[0-9a-f-]+$' infra/glorfindel-host/host.env`
    rend 3 ;
  - `test "$EREGION_STRATUS_SUBSCRIPTION" != "$AZURE_SUBSCRIPTION_ID" && echo distinct` rend
    « distinct » dans le shell du poste où `.envrc` est chargé ;
  - `.venv/bin/python infra/glorfindel-host/host_env.py --check infra/glorfindel-host/host.env` ne
    refuse rien : une valeur mal formée, ou l'abonnement dédié égal à un abonnement interdit, y est
    refusée en nommant la variable, jamais la valeur ;
  - sur Imladris, `docker compose exec watch sh -c 'test -n "$EREGION_STRATUS_SUBSCRIPTION" && echo posée'`
    rend « posée », et `docker compose logs watch | grep -c "Stratus engine's window marks nothing"`
    rend 0 — un contrôle qui vaut dès le démarrage, sans attendre de signal : la watch lit cette config
    juste après la mise en place de ses journaux et dit tout de suite une config refusée (WSUB1b, #2056).
    **Mais seulement une fois la watch démarrée**, sa ligne « Glorfindel watching » sortie : lancé
    juste après `docker compose up -d watch`, avant cette ligne, le `grep -c` rend 0 même si la config est
    refusée, parce que la watch ne l'a pas encore lue. D'abord attendre la ligne (cinq minutes au plus,
    sans rien afficher), puis compter (WSUB1c, #2061) :
    `timeout 300 sh -c 'until docker compose logs watch | grep -q "Glorfindel watching"; do sleep 5; done' && docker compose logs watch | grep -c "Stratus engine's window marks nothing"`
    rend 0 ; s'il ne rend rien, la watch n'a pas démarré dans les cinq minutes : compter sur tout
    son journal, `docker compose logs watch | grep -c "Stratus engine's window marks nothing"` (la
    ligne de refus sort dès les premières secondes, un `--tail 50` peut ne plus la montrer), puis lire
    `docker compose logs --tail 50 watch` avant de conclure.
    La console appelle le même code (STP3) : une config refusée y écrit la même ligne dans ses propres
    journaux, mais seulement à la première lecture de `/api/exercises` depuis son démarrage (la vue
    Runs, ou l'accueil quand une section d'injecteur est active) qui trouve au moins une fenêtre
    d'exercice (ouverte, dans sa grâce, ou commencée depuis le `since` demandé), quel que soit
    l'injecteur filtré : sans aucune, la console rend la main avant de lire cette config (WHO4, #2068).
    Avant une telle lecture, `docker compose logs war-room | grep -c
    "Stratus engine's window marks nothing"` à 0 ne prouve rien : le contrôle qui fait foi reste celui de
    la watch, ci-dessus ;
  - au run suivant du moteur, une carte de l'abonnement dédié dit « by Stratus engine
    (dedicated-subscription injector, … ) » et porte la source `exercise` — la mesure d'ID1 (#281) :
    `docs/design/stratus-cible.md`, « À mesurer au banc ».
  - la vue Runs de la console tient l'abonnement dédié pour inscrit : la cible du run n'y est plus
    « Not enrolled » (STP3, #2060), et ni la page ni l'API n'en montrent l'identifiant ;
  - la watch reçoit les quatre ; la console, l'abonnement dédié et la liste protégée seulement
    (`docker-compose.yml`, STP3), pour la même règle : une config refusée laisse « Not enrolled ».
- **Pour revenir en arrière**, retirer les lignes du `.envrc` et de `host.env`, `make imladris-push`,
  puis recréer la watch et la console. Les cartes du run redeviennent réelles, et la vue Runs redit
  « Not enrolled » : c'est le côté sûr.

## Le canari azurerm, sans secret (P-04, 30/10)

Le canari (`.github/workflows/canary-azurerm.yml`, chaque jour ; `make canary-jit` sur un poste)
revérifie, sur la dernière version de chaque ligne d'azurerm (3.x, 4.x, 5.x), le comportement de
Terraform dont dépend l'isolation juste à temps (`docs/design/module-isolation-iac.md`). Il tenait
un secret client de longue durée, et son principal pouvait créer un groupe dans l'abonnement
(constat P-04 du contre-audit). Maintenant :

- **Aucun secret de longue durée.** Le job demande à GitHub un jeton OIDC (`id-token: write`, à ce
  seul job), valable quelques minutes, qu'Entra ID échange contre le principal `eregion-canary`.
  Son identifiant fédéré ne fait confiance qu'à l'environnement `canary` de ce dépôt
  (son sujet immuable, `repo:grootcyber@<id du compte>/eregion@<id du dépôt>:environment:canary`),
  que seul `main` peut déployer (sa règle de
  branches) : un run lancé sur une autre branche, une PR ou un fork n'obtient rien, et le jeton
  d'un autre job de `main` — celui de `publish.yml`, dont le sujet est
  `repo:grootcyber@<…>/eregion@<…>:ref:refs/heads/main` — non plus. Terraform lit le jeton lui-même
  (`ARM_USE_OIDC`, et `ACTIONS_ID_TOKEN_REQUEST_URL` / `…_TOKEN`, que le runner pose) ; `az`, dont le canari se sert
  pour le NSG de quarantaine, se connecte avec le même genre de jeton (`az login
  --federated-token`), tiré par `curl` : aucune action tierce. `ARM_USE_CLI=false` : Terraform
  ne se rabat jamais sur cette session `az`, un canari vert prouve l'OIDC du fournisseur.
- **Ses identifiants sont des secrets de l'environnement `canary`** — `CANARY_AZURE_CLIENT_ID`,
  `CANARY_AZURE_TENANT_ID`, `CANARY_AZURE_SUBSCRIPTION_ID` —, jamais des variables, qui
  s'impriment en clair dans un journal public. Sans eux, ou hors de `main`, le run échoue (T16).
- **Au moindre droit.** Le principal est `Network Contributor` sur un seul groupe,
  `rg-eregion-canary`, créé une fois par Jonathan ; le canari ne crée ni ne supprime de groupe.
  Le rôle intégré `Network Contributor` (ses actions, lues le 30/10 dans « Azure built-in roles
  for Networking », learn.microsoft.com) : `Microsoft.Network/*`,
  `Microsoft.Resources/subscriptions/resourceGroups/read`, `Microsoft.Resources/deployments/*`,
  et des lectures (`Microsoft.Authorization/*/read`, `Microsoft.Insights/alertRules/*`,
  `Microsoft.ResourceHealth/availabilityStatuses/read`, `Microsoft.Support/*`) — de quoi lire le
  groupe (`data "azurerm_resource_group"`, `az group show`) et créer, joindre, modifier, lister et
  supprimer VNet, sous-réseau, NSG et NIC ; ni supprimer le groupe, ni créer une VM, ni attribuer
  un rôle. Le balayage passe par `az network … list` et `delete`, pas par `az resource`, dont la
  liste d'un groupe demande `Microsoft.Resources/subscriptions/resourceGroups/resources/read`,
  hors du rôle. Chaque run y crée des
  ressources gratuites (VNet, NSG, NIC) nommées avec son suffixe (`gh<run>-<tentative>-<ligne>`)
  et marquées `canary-run=<suffixe>` : les trois lignes du `matrix` tournent côte à côte sans
  collision. Il les détruit à la fin, en succès comme en échec (`terraform destroy`, puis le NSG
  de quarantaine créé hors de Terraform ; un destroy qui échoue laisse place à un balayage par
  l'étiquette du run, les NIC d'abord). Le fournisseur n'enregistre aucun fournisseur de
  ressources (3.x : `ARM_SKIP_PROVIDER_REGISTRATION=true` ; 4.x et 5.x :
  `ARM_RESOURCE_PROVIDER_REGISTRATIONS=none`) : ce droit est à l'abonnement, le principal ne l'a pas.
- **Ce que le canari éprouve ne change pas** : les mêmes ressources, le même NSG posé hors de
  Terraform sur une NIC dont le NSG est dans le code puis sur une NIC sans NSG, le même `apply`
  qui met la NIC à jour, le même NSG d'origine remis, les mêmes six vérifications et les mêmes
  codes de sortie. Ce qui change : le groupe existe d'avance (sa région fait celle des
  ressources), les noms portent le suffixe, les NIC portent deux étiquettes de plus.
- **Sur un poste**, `make canary-jit` travaille dans le même groupe (`CANARY_RESOURCE_GROUP`
  pour un autre), avec la session `az` de l'opérateur ; sans le groupe, il s'arrête (code 2)
  sans rien créer.
- **Une commande qui échoue dit la fin de son erreur, rien de réel** (CAN1, #501). Un
  `terraform` raté (init, apply, destroy, un plan qui rend 1) imprime ses 30 dernières lignes,
  un `az` son stderr (la lecture du groupe comprise), sur stderr. Avant,
  `infra/canary/jit-terraform/redact.py` en retire les identifiants du canari (abonnement,
  locataire, client), les ids de ressource (`/subscriptions/…`, encodés dans une URL ou échappés
  en JSON, `\/subscriptions\/…`), les GUID (avec ou sans tirets), un jeton (un JWT, ou ce qui
  suit `Bearer`), la signature et l'échéance d'un SAS (`sig=`, `se=`), le domaine d'un locataire
  (`*.onmicrosoft.com`), une adresse e-mail et les IP (v4 et v6, après un mot et deux-points
  aussi). Un filtre, pas `::add-mask::` : un masque ne cache qu'une valeur connue d'avance — les
  trois identifiants, que GitHub masque déjà comme secrets —, jamais les GUID, ids et adresses
  qu'une erreur d'Azure porte ; il ne vaut que dans Actions, pas pour un `make canary-jit` collé
  dans une issue, et ne se teste pas hors ligne. Ce qui est tenu contre les **commandes de
  workflow** : le runner en lit deux formes (`actions/runner`, `ActionCommand.cs`) —
  `::nom::valeur` en début de ligne, espaces de tête ôtés, que le préfixe `   | ` de chaque
  ligne écarte, et l'ancienne `##[nom]valeur` n'importe où dans la ligne, dont chaque `##[`
  devient `# #[`. Ligne par ligne plutôt qu'un `::stop-commands::<jeton>` autour du bloc : rien
  à refermer, un bloc coupé (un job tué, une ligne tronquée) ne laisse rien d'ouvert. Le
  filtre n'imprime qu'une fois tout filtré, et `run.sh` n'imprime ce qu'il a dit que sur ses
  codes 0 et 3 : s'il échoue, « output withheld », rien du texte, ses propres erreurs tues.
  Une erreur passagère (un statut 429 — jamais un horodatage `…:29.429` —, `TooManyRequests`,
  `AnotherOperationInProgress`, `RetryableError`, `ReferencedResourceNotProvisioned`) est dite
  comme telle ; **code 3 = non concluant** : la mise en place a échoué sur elle, ou chaque
  vérification ratée est venue après elle — relancer la ligne. Une vérification ratée avant
  toute erreur passagère reste un changement (code 1). Au nettoyage, une erreur passagère est
  dite sans demander de relance : le verdict est déjà rendu.

**Les gestes de Jonathan, dans l'ordre** (une fois ; `<…>` à remplacer, rien de réel ici). Rien
ne se lance depuis une session : ces commandes écrivent dans Entra ID, dans l'abonnement et dans
le dépôt (son environnement `canary` et ses secrets).

```bash
REPO=grootcyber/eregion
az account set --subscription <nom ou id de l'abonnement du banc>
SUB=$(az account show --query id -o tsv)          # lu, jamais tapé : rien dans l'historique

# 1. L'inscription eregion-canary et son principal — sans secret ni certificat.
APP=$(az ad app create --display-name eregion-canary --query appId -o tsv)
az ad sp create --id "$APP" -o none

# 2. L'environnement canary, que seul main déploie (API REST de GitHub, « Create or update an
#    environment » puis « Create a deployment branch policy » : custom_branch_policies doit être
#    true, protected_branches false, pour poser une règle par nom).
gh api -X PUT "repos/$REPO/environments/canary" --input - <<'EOF'
{"deployment_branch_policy": {"protected_branches": false, "custom_branch_policies": true}}
EOF
gh api -X POST "repos/$REPO/environments/canary/deployment-branch-policies" -f name=main -f type=branch
gh api "repos/$REPO/environments/canary/deployment-branch-policies" --jq '.branch_policies[].name'  # main, seul

# 3. L'identifiant fédéré : l'environnement canary de ce dépôt seulement. Son sujet est celui que
#    GitHub émet vraiment pour ce dépôt — immuable, le compte et le dépôt par leurs identifiants —,
#    lu sur l'API plutôt que tapé : aucun identifiant dans ce document.
PREFIX=$(gh api "repos/$REPO/actions/oidc/customization/sub" --jq .sub_claim_prefix)
echo "$PREFIX"                                   # repo:grootcyber@<id du compte>/eregion@<id du dépôt>
cat > /tmp/eregion-canary-fic.json <<EOF
{"name": "eregion-canary-environment",
 "issuer": "https://token.actions.githubusercontent.com",
 "subject": "$PREFIX:environment:canary",
 "audiences": ["api://AzureADTokenExchange"],
 "description": "canary-azurerm.yml, environment canary (main only)"}
EOF
az ad app federated-credential create --id "$APP" --parameters @/tmp/eregion-canary-fic.json
az ad app federated-credential list --id "$APP" -o table   # un seul, ce sujet-là

# 4. Le groupe, et Network Contributor sur lui seul (jamais sur l'abonnement). Par l'id d'objet
#    du principal : juste après `az ad sp create`, Graph ne l'a pas toujours répliqué, et
#    l'attribution par appId échoue.
az group create -n rg-eregion-canary -l westeurope --tags purpose=eregion-canary-jit -o none
az role assignment create --role "Network Contributor" \
  --assignee-object-id "$(az ad sp show --id "$APP" --query id -o tsv)" \
  --assignee-principal-type ServicePrincipal \
  --scope /subscriptions/$SUB/resourceGroups/rg-eregion-canary
az role assignment list --assignee "$APP" --all -o table      # ce seul rôle, ce seul groupe

# 5. Les secrets de l'environnement, la valeur par l'entrée standard : ni sur la ligne de
#    commande, ni dans l'historique du shell.
printf %s "$APP" | gh secret set CANARY_AZURE_CLIENT_ID --env canary --repo "$REPO"
az account show --query tenantId -o tsv | tr -d '\n' | gh secret set CANARY_AZURE_TENANT_ID --env canary --repo "$REPO"
printf %s "$SUB" | gh secret set CANARY_AZURE_SUBSCRIPTION_ID --env canary --repo "$REPO"

# 6. Le premier run (quelques minutes après le rôle : sa propagation), sur main.
gh workflow run canary-azurerm.yml --repo "$REPO" --ref main
sleep 10                                                     # le temps que le run apparaisse
gh run watch --repo "$REPO" \
  "$(gh run list --repo "$REPO" --workflow canary-azurerm.yml --limit 1 --json databaseId -q '.[0].databaseId')"
az resource list -g rg-eregion-canary -o table               # vide : tout a été détruit
```

**Puis, après un canari vert seulement** : retirer l'ancien secret du dépôt, puis l'identifiant
de l'ancien principal. Les quatre secrets `AZURE_*` du dépôt partent dans tous les cas : aucun
autre workflow ne les lit.

```bash
for s in AZURE_CLIENT_SECRET AZURE_CLIENT_ID AZURE_TENANT_ID AZURE_SUBSCRIPTION_ID; do
  gh secret delete "$s" --repo "$REPO"
done
gh secret list --repo "$REPO"        # restent ceux de Discord
gh secret list --env canary --repo "$REPO"   # les trois CANARY_AZURE_*
```

Ensuite, qui d'autre se sert de l'ancien principal, et lequel de ses identifiants (secrets) est
celui du poste. `az ad app credential list` et `az ad sp credential list` en donnent le `hint`, les
trois premiers caractères — sur les deux objets : un secret peut vivre sur l'application ou sur le
principal de service (PAIR1, « Faire tourner un secret »), et ne lire que l'application en laisserait
passer un ; on le compare à chaque secret de `.envrc` qui va avec cet appId, sans rien afficher (zsh) :

```bash
OLD=<appId de l'ancien principal du canari>
az role assignment list --assignee "$OLD" --all -o table              # ses droits, partout
for o in app sp; do
  az ad $o credential list --id "$OLD" --query "[].[keyId,displayName,endDateTime]" -o tsv | sed "s/^/$o /"
done
source .envrc
for o in app sp; do
  echo "sur $o :"
  az ad $o credential list --id "$OLD" --query "[].[keyId,hint]" -o tsv | while read -r k h; do
    for v in AZURE GLORFINDEL_AZURE EREGION_CONSOLE_AZURE GLORFINDEL_BOT_AZURE ANNATAR_AZURE; do
      id="${v}_CLIENT_ID"; sec="${v}_CLIENT_SECRET"
      [ "${(P)id}" = "$OLD" ] && [ "${${(P)sec}[1,3]}" = "$h" ] && echo "keyId $k : $sec, le poste s'en sert"
    done
  done
done
```

- **Un identifiant dont le `hint` est celui d'un secret du poste ne se supprime jamais** : ce
  serait couper le poste (la watch, la console, le bot ou l'injecteur qui le tient).
- **Si l'ancien principal sert ailleurs** (un rôle hors du canari, ou une variable du poste qui
  nomme son appId) : ne supprimer que l'identifiant du canari, un `hint` qu'aucun secret du poste
  ne partage — `az ad app credential delete --id "$OLD" --key-id <keyId de cet identifiant>`, ou
  `az ad sp …` quand la liste l'a lu sur le principal —,
  jamais le principal.
- **Sinon** (il ne servait qu'au canari) :

```bash
az role assignment list --assignee "$OLD" --all --query "[].[roleDefinitionName,scope]" -o tsv
az role assignment delete --assignee "$OLD" --role <rôle lu ci-dessus> --scope <portée lue ci-dessus>
az ad sp delete --id "$OLD"
az ad app delete --id "$OLD"         # l'inscription, que sp delete laisse
```

**Ce qui reste à mesurer au premier run** (hypothèses, rien n'a tourné sur Azure dans ce lot) :
que `az login` voit l'abonnement d'un principal qui n'a de rôle que sur un groupe ; que les
trois lignes s'authentifient par OIDC avec `ARM_USE_CLI=false` (lu dans la doc du fournisseur à
v3.117.1, v4.81.0 et v5.12.0, et les noms des variables trouvés dans chacun de ces binaires,
30/10) ; que `Network Contributor` sur le groupe suffit au `data "azurerm_resource_group"`, aux
NIC, aux NSG et à leurs jointures, et au balayage (`az network nic|nsg|vnet list` filtré sur l'étiquette côté client — `az` refuse
`--tag` avec `-g` —, puis `delete --ids`) ; qu'aucune ressource ne reste dans le groupe après le run.
**Si le rôle ne suffit pas** : le job échoue sur un 403 qui nomme l'action refusée (son journal).
Le repli, dit et jamais silencieux : `Contributor` sur ce même groupe à la place (jamais plus
large), noté dans le modèle de menace (« Décisions assumées ») avec l'action qui l'a demandé :

```bash
# Seulement après un 403 hors de Microsoft.Network, l'action notée :
OBJ=$(az ad sp show --id "$APP" --query id -o tsv)
az role assignment create --role Contributor --assignee-object-id "$OBJ" \
  --assignee-principal-type ServicePrincipal --scope /subscriptions/$SUB/resourceGroups/rg-eregion-canary
az role assignment delete --role "Network Contributor" --assignee "$OBJ" \
  --scope /subscriptions/$SUB/resourceGroups/rg-eregion-canary
```

**Ce qui reste ouvert** : un job annulé ou hors délai tente de nettoyer (le runner envoie SIGINT,
SIGTERM environ 7,5 s plus tard, puis SIGKILL ; le nettoyage ignore le second signal, pas le
dernier) ; s'il n'a pas le temps, comme un runner tué (pas d'`EXIT`), il laisse les ressources de
son run dans le groupe, gratuites et marquées par leur suffixe (`az resource list -g rg-eregion-canary -o
table`) ; et le principal, `Network Contributor` sur son groupe, pourrait y créer une ressource
réseau payante (une IP publique, une passerelle) — seul un job de l'environnement `canary`, que seul `main` déploie, obtient son
jeton (`tests/unit/test_workflows.py`).

**Si le compte du dépôt change de nom** (REN1, novembre 2026 : `Vanyar53` → `grootcyber`) : le sujet
du jeton porte le login du propriétaire, et Entra ID ne reconnaît plus l'ancien. Mesuré le 04/11 :
depuis le renommage, GitHub émet pour ce dépôt un **sujet immuable** (`use_immutable_subject`, lu
sur `repos/$REPO/actions/oidc/customization/sub`), qui nomme le compte et le dépôt avec leurs
identifiants, `repo:grootcyber@<id du compte>/eregion@<id du dépôt>:…`. Un identifiant fédéré au
sujet par nom ne correspond plus (`AADSTS700213`) ; le 3., qui lit le préfixe sur l'API, donne le
bon. Le sujet immuable vaut mieux : il ne dépend plus d'un nom qu'un autre pourrait prendre, un
identifiant ne se reprend pas. Le nom y reste : un prochain renommage le changera sans doute
encore. Avant lui, un deuxième identifiant fédéré au nouveau sujet (le 3., un autre `name`),
l'ancien gardé ; après le premier canari vert, l'ancien retiré (`az ad app federated-credential
delete --id "$APP" --federated-credential-id <son nom>`). « Un seul, ce sujet-là » (le 3.) ne vaut
plus pendant cette transition.

## Les conteneurs durcis (V-34, SEC7)

Chaque service du compose tourne sans capacité (`cap_drop: [ALL]`), sans gain de privilège
(`no-new-privileges:true`), la racine en lecture seule (`read_only: true`, `/tmp` en tmpfs) :
il n'écrit que dans ses montages (son répertoire de `runs/` — SEC18, ci-dessous —, `~/.glorfindel`, `~/.cache/chroma`,
`~/.eregion/analysis` pour la watch — `~/.cache/chroma`, le modèle d'embedding qu'elle charge, n'est monté que
chez elle : ni la console ni le bot, FS1j ; pour un injecteur, son répertoire de `runs/` et celui d'Orodruin
— jamais ce que l'opérateur lance : ses scénarios et ses scripts en lecture seule, SEC20). La config, seule la watch
la réécrit parmi les services (la CLI de l'hôte aussi, hors conteneur), sur place, sous verrou (`glorfindel/config.py`) : la console la monte en lecture seule et la demande
par la file signée (FS1f, #1600 ; corrigé par FS1k, #1812). `tests/unit/test_profiles.py`
exige les quatre clés sur chaque service. Mesuré le 29/10 sur Docker (compose 5.5) : les
écritures de chaque service (escalades, état, découverte, ChromaDB, l'index d'analyse, la
config, `/tmp`) passent, l'image et `/root` refusent, `CapEff` à zéro, `NoNewPrivs` à 1. Depuis,
la console et le bot n'écrivent plus l'état local (escalades, état, découverte, le magasin
ChromaDB : FS1i) — la watch l'écrit, avec l'exécuteur de restore (profil `restore` : le job du
restore, sa réclamation de la VM) et la CLI de l'hôte —, ni la config (FS1f), ni le cache du
modèle d'embedding (FS1j), que la watch seule écrit parmi les services. Les
`docker run` de `make glorfindel-shell` / `annatar-shell` et du préflight du CD ne passent pas par
le compose. Les `docker run` des injecteurs sur Orodruin (`ORO_RUN`, `ORO_RUN_REQUEST` du Makefile :
`orodruin-check`, `orodruin-exercise`, `gothmog-*`, `orodruin-campaign-*`) portent les mêmes quatre
réglages depuis SEC14 (`ORO_HARDEN`, `tests/unit/test_host_ssh.py`) ; à mesurer au premier run sur
Orodruin qu'aucune écriture hors de son répertoire de `~/runs` et de `/tmp` n'y manque. Annatar ne monte ni `~/.eregion/analysis` ni `~/.cache/chroma` : le rapport de
sa campagne s'écrit sur Imladris, par la watch, et l'index de l'IA d'analyse ne s'ouvre jamais dans son conteneur
(chromadb n'est pas dans son image, `tests/unit/test_profiles.py`). Sur Imladris, la santé du CD lit
le journal de chaque conteneur depuis la bascule : un « Read-only file system » que la release
d'avant ne montrait pas (relu dans sa dernière heure, avant la bascule) est une régression, et
Imladris revient en arrière (`infra/glorfindel-host/cd/eregion_cd.py`, `read_only_errors`) ; le même
avant et après est dit, jamais un retour ; un journal illisible est dit en orange, non prouvé.

### Les plafonds des conteneurs (SEC-Ja, #1986)

Chaque service du compose a un plafond de mémoire (`mem_limit`) et de processus (`pids_limit`) : un
conteneur qui s'emballe (une fuite, un fork en boucle) est arrêté seul, sans prendre l'hôte, et la watch
avec lui. `tests/unit/test_profiles.py` les exige sur chaque service (`test_each_container_has_its_ceilings`),
avec un plancher pour la watch et un toit sous la mémoire d'Imladris (4 Go, `Standard_D2als_v6`).

| Service | `mem_limit` | `pids_limit` | Mesuré hors charge (poste, imports seuls) |
|---|---|---|---|
| `watch` | 2g | 512 | ~280 Mo ses imports ; ~700 Mo avec le modèle d'embedding de ChromaDB chargé |
| `war-room` (la console) | 1g | 256 | ~85 Mo ; plus la CLI qu'elle lance (`glorfindel restore`, ~140 Mo) |
| `bot` | 1g | 256 | ~100 Mo ; plus la CLI qu'il lance |
| `restore` | 512m | 256 | ~80 Mo |
| `identity` | 512m | 256 | ~80 Mo |
| `annatar` | 1g | 256 | le planificateur et ses appels au modèle (litellm, ~300 Mo importé) |
| `gothmog` | 512m | 256 | ~20 Mo |

Ces mesures sont des planchers : prises sur le poste, imports et modèle chargés, sans enquête, sans graphe ni
rapport en cours. **La mesure sur Imladris reste à prendre** (le pic de chaque conteneur sur une journée,
`docker stats --no-stream` à intervalles, ou `memory.peak` de son cgroup), **avant de publier la release
qui porte les plafonds** : publier, c'est déployer, et un plafond trop bas tuerait la watch à sa première
enquête. Ce qui rattrape un plafond trop bas, et ce qui ne le rattrape pas :

- la watch, la console, le bot et l'exécuteur de restore (`restart: unless-stopped`) redémarrent. La santé
  du CD ne lit que les trois premiers (`CONTAINERS` d'`eregion_cd.py`), et seulement pendant les 180 s qui
  suivent une bascule (`HEALTH_S`) : un redémarrage dans ce délai fait revenir en arrière ;
- au-delà, rien ne le rattrape : une passe sans release nouvelle ne lance pas `deploy.sh` et ne lit pas la
  santé ; la watch qui dépasse son plafond à une enquête, des heures après la bascule, redémarre sans
  retour arrière ni alerte. Seul `docker inspect -f '{{.State.OOMKilled}} {{.RestartCount}}' eregion-watch`
  le dit ;
- l'exécuteur d'identité, Annatar et Gothmog (`restart: "no"`) restent arrêtés, et la santé du CD ne
  les lit pas.

Les `docker run` du Makefile (`make glorfindel-shell`, `annatar-shell`) et des
injecteurs sur Orodruin (`ORO_HARDEN`) ne passent pas par le compose : ils n'ont pas encore de plafond.

### Ce que chaque service monte en écriture (SEC-Ja, #1986)

Tout ce qu'un service n'écrit pas est monté en lecture seule (`test_what_a_service_does_not_write_is_read_only`) :

- **La console** monte `glorfindel-config.yaml` en lecture seule, en dur : aucune variable ne la rend
  inscriptible (`EREGION_CONFIG_CONSOLE_MOUNT` n'est plus lue).
- **L'exécuteur de restore** monte `~/.glorfindel` en écriture, et à sa racine : il y écrit le job du
  restore (`active_jobs/`, sa réclamation de la VM et son verrou), la date du restore
  (`recovery/last_restore_at`) et ses cartes critiques (`escalations.jsonl`, à la racine, réécrit par un
  remplacement atomique à côté de son verrou). Un fichier monté seul répondrait `EBUSY` au remplacement ;
  une racine en lecture seule perdrait ces cartes en silence (l'écriture d'une carte n'arrête jamais le
  restore). Le battement des injecteurs (`~/.glorfindel/injectors`), que la watch seule écrit, y est en
  lecture seule, comme chez la console. Le resserrer encore (la racine en lecture seule, `active_jobs/` et
  `recovery/` seuls en écriture) demande que ses cartes passent par son statut signé (`runs/restore`), que
  la watch relirait : une question de conception, ouverte.

### Le bac à sable des unités du CD (SEC-Ja, #1986)

Les trois unités systemd d'Imladris (`infra/glorfindel-host/cd/`) tournent dans un bac à sable. **Elles ne
valent qu'après `make imladris-cd-install`**, qui les recopie ; `make imladris-cd-check`,
`make imladris-cd-retry` et `make imladris-probe-check` lancent l'agent par ssh, hors de l'unité : seul le
minuteur les éprouve (`journalctl -u eregion-cd` après sa passe suivante).

- **`eregion-cd.service`, `harness-probe.service`** (l'utilisateur de la VM) : `NoNewPrivileges` (un `sudo`
  lancé par une passe ne regagne rien), aucune capacité, `/tmp` et `/dev` privés, le système en lecture seule
  (`ProtectSystem=strict`), les autres comptes en lecture seule, le sien en écriture (`ReadWritePaths=` son
  `HOME` : la passe écrit `~/.eregion-cd`, `~/eregion`, `~/.eregion/`, `~/.glorfindel/`, le verrou du
  déploiement et les caches de `docker` et de `cosign`), mais `~/.ssh`, les fichiers du shell et le code
  du CD lui-même (`eregion_cd.py`, `deploy.sh`, `cosign`, `discord.env`…) en lecture seule ; noyau, cgroups,
  horloge, nom d'hôte et espaces de noms protégés ; sockets Unix, IP et netlink seulement. Le démon
  Docker vit hors de ce bac à sable : chaque chemin qu'on lui passe est sous `HOME`, jamais dans le `/tmp`
  privé. Jamais `PrivateUsers` : le groupe `docker` y serait perdu.
- **`eregion-notoken.service`** (root, pour `iptables`) : les capacités du pare-feu seules
  (`CAP_NET_ADMIN`, `CAP_NET_RAW`), le système en lecture seule sauf `/run` (sa preuve,
  `/run/eregion-notoken-rules`, et le verrou d'`iptables`), aucun `HOME`, le reste comme ci-dessus, plus
  `MemoryDenyWriteExecute`. Jamais `PrivateNetwork` : la règle est celle de l'hôte. `install.sh` la démarre
  aussitôt installée et s'arrête si elle échoue : le bac à sable s'éprouve là, sur Imladris.

Leur exposition, `systemd-analyze security --offline=yes` (systemd 255, sur le poste) : `eregion-cd` et
`harness-probe` de 9.0 à 3.2, `eregion-notoken` de 9.4 à 3.7. Pas encore de `SystemCallFilter` : `docker`,
`cosign` et `git` à mesurer d'abord sous systemd 249 (Ubuntu 22.04, Imladris).

---

## `runs/` : un répertoire par écrivain — le redéploiement coordonné (SEC18, #455)

Depuis SEC18 (N-05), `runs/` n'est plus un répertoire que chaque service monte en écriture : chaque
écrivain a le sien, que lui seul monte en écriture, et ceux qui le lisent en lecture seule
(`eregion_core/runs_layout.py` ; la carte complète, avant et après, dans
[`fichiers-cles.md`](fichiers-cles.md), « `runs/` — qui écrit, qui lit, qui monte ») :

| Répertoire | Écrit par | Lu (lecture seule) par |
|---|---|---|
| `runs/glorfindel/` | la watch (ses cycles ; sur Imladris, ce qu'elle tire du canal ; les rapports et le tri des campagnes) | la console |
| `runs/console/` | la console, la CLI de Glorfindel (`manual_actions.jsonl` ; `queue/`, FS1b) | la watch |
| `runs/bot/` | le bot et la CLI qu'il lance (`manual_actions.jsonl`, FS1c ; `queue/`, FS1b) | la watch, la console |
| `runs/annatar/` | Annatar (ses signaux, ses rapports, ses fenêtres, ses campagnes) | la watch, le bot, la console |
| `runs/gothmog/` | Gothmog (ses signaux, ses rapports, ses fenêtres) | la watch, la console |
| `runs/orodruin/` | les injecteurs sur Orodruin et le lanceur d'une demande (journal, verrou, statuts) | — |
| `runs/verdicts/` | la watch, sans canal retour du stockage : le verdict de chaque run, rien d'autre | Annatar, Gothmog |

Le rouge ne monte ni `runs/glorfindel/` ni `runs/console/`. La détection d'un run d'Annatar se mesure
par le canal retour du stockage (`EREGION_WATCH_CHANNEL`), qui garde la priorité ; sans lui — un poste
—, par le canal local des verdicts, `runs/verdicts/`, que la watch écrit et que le rouge lit en
lecture seule : la boucle purple locale garde sa mesure. Sans aucun des deux, elle est `unknown`,
dite, jamais un raté. `annatar campaign run` sans canal vers Imladris n'écrit plus le rapport de campagne :
il dit le geste, `make campaign-report CAMPAIGN=<id>` (le rapport lit les cycles de la watch, que le
rouge ne lit pas). Un lecteur ne lit un fichier que dans le répertoire de son écrivain ; ce qui est
ailleurs n'est jamais lu, et la watch (dans son journal, toutes les minutes, chaque chose une fois),
la console (dans le sien) et `make runs-survey` le disent.

**La migration.** L'ancienne disposition (des fichiers à plat dans `runs/`) n'est jamais lue. Elle est
déplacée une fois, **sur l'hôte**, avant que les services démarrent — aucun service ne monte `runs/`
entier, aucun ne pourrait déplacer —, par `python3 -m eregion_core.runs_layout migrate <runs>` :
`make glorfindel-start`, `glorfindel-restart`, `team-start` et `team-init` sur un poste, `deploy.sh`
sur Imladris (au démarrage des services, le CD compris), `make orodruin-push` (et `-push-dev`) sur
Orodruin, dans un conteneur de l'image tout juste vérifiée — le seul qui monte `~/runs` entier, une
fois. `make runs-migrate` la lance à la main, `make runs-survey` dit ce qui reste hors de place (code
1 s'il y en a). Ses règles :
- un fichier va au répertoire de son écrivain **quand il se reconnaît sans ambiguïté** : par son nom
  (`*_debug.jsonl` → la watch, `*_signals.jsonl` à plat → Annatar, `manual_actions.jsonl` → la
  console), par ce qu'il dit de lui (un rapport : `metrics.injector`, avant C1 une attaque est
  d'Annatar ; une fenêtre : son `injector`, ou `channel_created` quand la watch l'a tirée), ou par un
  marqueur du tirage à côté (`.pulled-runs/<run_id>`, le `.pulled` d'une campagne : à la watch) ; d'une
  campagne d'Annatar, `report.md`, `report.error`, `triage.*` et `replay.json` vont à la watch ;
  `runs/orodruin/` qui tient un `contract.json` est la copie d'Imladris (→ `runs/glorfindel/orodruin/`),
  sinon c'est déjà le répertoire d'Orodruin ;
- sinon il est **laissé où il est**, jamais lu, et dit avec le geste : le déplacer à la main vers
  `runs/<écrivain>/` s'il est connu, sinon le garder à part ;
- un fichier dont l'écrivain a déjà un fichier du même nom est laissé, dit : les deux sont gardés ;
- **rien n'est jamais effacé** : un fichier est renommé (`os.rename`, son heure gardée — une fenêtre
  reste datée comme avant), un répertoire de l'ancienne disposition retiré seulement une fois vide ;
- relancée, elle ne déplace plus rien ;
- **un répertoire d'écrivain qui est un lien** (ou un fichier) arrête tout, avant le moindre
  déplacement (code 3) : monté, il donnerait sa cible à son écrivain. `RUNS_DIRS`, `ORO_DIRS` et
  `deploy.sh` refusent de même de partir. Le geste : le retirer à la main (`rm`, jamais à travers
  lui), puis relancer. Plus bas, un lien ou un tube est laissé, dit, jamais suivi ; un fichier est
  déplacé par un lien dur puis l'ancien nom retiré — jamais par-dessus ce qui est là ;
- quand l'ancienne disposition contient quelque chose (`python3 -m eregion_core.runs_layout
  pending runs`), `make runs-migrate` et `deploy.sh` arrêtent d'abord `watch`, `war-room` et
  `bot` : un fichier qu'ils écriraient pendant ce temps resterait de côté.

Pourquoi déplacer plutôt que lire l'ancienne disposition ou l'abandonner : lire à plat garderait ce que
SEC18 retire (un fichier à plat ne dit pas qui l'a écrit) ; l'abandonner ferait perdre l'histoire que
lisent la couverture, les indicateurs et les rapports. Déplacer ce qui se reconnaît garde cette
histoire. **Ce que la migration ne fait pas** : elle classe par le nom et par ce que dit le fichier,
comme les lecteurs le croyaient avant SEC18 — un fichier écrit avant par un autre que son écrivain
apparent (sur un poste où le rouge montait `runs/` en écriture) le reste. Ce qui tient, c'est ce qui
s'écrit après. Sur Imladris, aucun injecteur ne tournait : tout `runs/` y était écrit par la watch et la
console.

**Le redéploiement, dans l'ordre — poste, Imladris, Orodruin.** Aucun run en vol pendant les trois (ni
`make orodruin-exercise`, ni campagne, ni panne).
1. **Le poste.** La branche fusionnée tirée : `make glorfindel-start` (il migre `runs/`, puis démarre
   la watch et la console), puis `make runs-survey` — rien, ou chaque chose laissée et son geste.
   Une équipe : `make team-start TEAM=<nom>`.
2. **Imladris.** **Avant de publier** la release qui porte SEC18 : `make imladris-cd-install`
   depuis un checkout de `main` à jour, puis `make imladris-cd-check`, puis
   `make imladris-cd-enable`. Le CD bascule par **son** `deploy.sh`, la copie installée dans
   `~/.eregion-cd/`, jamais celui de la release (l'agent ne se remplace jamais lui-même,
   [`infra/glorfindel-host/README.md`](../infra/glorfindel-host/README.md), « Le CD d'Imladris ») : celui
   d'avant SEC18 ne migre pas, et `docker compose up` créerait `runs/glorfindel/`, `runs/console/` et
   les autres au nom de root — la watch n'y écrirait plus ses cycles, la console ses gestes, la
   migration suivante échouerait sur eux. Puis publier : le CD la déploie (`deploy.sh` migre
   `~/eregion/runs` avant `docker compose up`) ; ou à la main, `make imladris-start REF=<tag>`,
   qui lance le `deploy.sh` de la release. Vérifier : `make imladris-logs` ne dit aucun
   « Unexpected entry in runs/: … never read », et la console montre les campagnes et les runs d'avant.
3. **Orodruin.** `make orodruin-push REF=<le même tag>` : l'image vérifiée, chargée, puis `~/runs`
   migré (`ORO_MIGRATE`) ; puis `make orodruin-check`.

**Ce qui casse si l'ordre n'est pas tenu.**
- **Le Makefile de SEC18 (le poste) face à l'image d'avant sur Orodruin** (l'étape 3 oubliée) :
  chaque `docker run` monte `~/runs/annatar`, `~/runs/gothmog`, `~/runs/orodruin`, et l'injecteur
  d'avant écrit à la racine de `/app/runs` — dans la racine en lecture seule du conteneur. Sa fenêtre
  d'exercice ne s'écrit pas : le run s'arrête là, **avant de toucher sa cible**, en « Read-only file
  system ». Rien n'agit, rien ne se mesure, jusqu'à `make orodruin-push`.
- **L'image de SEC18 sur Orodruin face au Makefile d'avant** (un poste resté en arrière) : `~/runs`
  monté entier, l'injecteur écrit dans ses répertoires ; rien ne casse, mais l'ancienne disposition
  n'est pas migrée tant que `make orodruin-push` du poste à jour n'a pas tourné.
- **Le canal entre Orodruin et Imladris ne change pas** (les mêmes blobs, aux mêmes noms) : l'un à jour et
  l'autre pas, les fenêtres, les rapports et les campagnes passent ; seul l'emplacement sur le disque
  d'Imladris change.
- **Un retour d'Imladris sous SEC18** (le CD qui revient sur la release d'avant si la santé échoue, ou
  `make imladris-cd-rollback`) : le compose d'avant monte `runs/` entier et ne lit qu'à plat — il
  ne voit plus ce que la migration a rangé. La console paraît vide d'historique ; la watch tire de
  nouveau du canal les campagnes qui y restent et réécrit leur rapport (un appel au modèle d'analyse
  par campagne `done` encore sur le canal, au plus trois tentatives). Le geste : redéployer une release
  qui porte SEC18 ; sinon, remettre à la main le contenu de `runs/glorfindel/` et de `runs/console/` à
  la racine de `runs/` (rien n'a été effacé).
- **`docker compose up` sans `make`** (sans la migration) sur un poste neuf : docker crée les
  répertoires manquants au nom de root ; la watch ne peut plus écrire ses cycles (« debug non écrit »,
  dit une fois), la console ses gestes. Le geste : `make fix-state-ownership`, puis `make runs-migrate`.

---

## Les détections signées — le passage (SEC21, #530)

Chaque détection du canal retour est signée par la clé de la watch (la même que le battement, un
autre domaine), et un injecteur ne la compte que vérifiée avec `EREGION_WATCH_KEY`
([`docs/design/watch-key.md`](design/watch-key.md), « Les détections signées »). **Aucun geste de
clé** : ni clé nouvelle, ni épingle nouvelle. **L'ordre** : la release publiée → le CD d'Imladris la
déploie (sa watch signe) → Orodruin (OI3, ou `make orodruin-push REF=<tag>`) → une watch de poste
ou d'équipe : `make glorfindel-restart`. Une watch encore d'avant, des injecteurs à jour : les
runs sont `unknown`, chaque détection refusée dite (« unsigned … update Glorfindel ») dans la
sortie du run, le journal d'Orodruin et le rapport — jamais `missed`, jamais `detected`.

## Le battement signé, l'attestation signée — les gestes (SEC19, #456)

**Ce qui change.** Un injecteur ne croit plus le battement de la watch que **signé par la clé de la
watch**, vérifié avec la clé publique épinglée de son côté (`EREGION_WATCH_KEY`, N-03 ;
[`docs/design/watch-key.md`](design/watch-key.md)). Le CD d'Imladris ne croit plus l'attestation du
harnais que **signée par ta clé** (une paire cosign à toi, sans journal public : aucune adresse
publiée, ni dans le dépôt ni chez sigstore), sa clé publique épinglée dans la config d'Imladris (R-13 ;
`infra/glorfindel-host/README.md`, « L'attestation du harnais »). Sans clé épinglée, un injecteur
refuse tout run et le dit, et Dagorlad refuse toute demande ; sans clé déclarée sur Imladris, le CD
refuse tout nouveau verrou et le dit. Rien ne se déploie en silence.

**La clé de l'attestation, une fois** (Jonathan) : `make harness-key`. cosign tire la paire dans
`~/.config/eregion/harness/` (0700), la clé privée chiffrée par la phrase de passe que tu tapes —
jamais dans `.envrc`, jamais dans un fichier du dépôt ; **une phrase vide laisse la clé sans
protection** —, `cosign.key` en 0600 ; la commande refuse hors d'un terminal (cosign lirait la phrase
sur l'entrée standard), une destination sous le dépôt (`*.key` est aussi dans `.gitignore`), un lien
ou une clé déjà là ; `COSIGN_PASSWORD` n'est jamais passé à cosign, ni ici ni par `make harness-sign` :
la phrase se tape à chaque fois, et imprime la ligne à épingler, `EREGION_HARNESS_KEY=…` : le DER de la
clé publique (`cosign.pub` sans ses deux lignes PEM) en base64, **sur une ligne, sans guillemets**
(le CD lit `host.env` comme compose, une ligne par clé, et garderait les guillemets). Les sessions
tournent sous ton utilisateur Unix (SEC12) et s'interdisent de lire `~/.config/eregion/` : la
phrase de passe est ce qui protège la clé d'une session qui l'enfreindrait. Plus fort, en option :
une clé matérielle (`cosign generate-key-pair --sk`, puis `sign-blob --sk`), jamais sur disque.

**L'ordre (Jonathan), pour la 0.5.3 — REN1 et SEC19 ensemble.** Une installation de l'agent faite
selon la seule liste de REN1, avant la fusion de SEC19, est à refaire (étape 2) : l'agent d'avant
ne crée pas le répertoire de la clé de la watch et ne lit pas `EREGION_HARNESS_KEY`.

1. **La clé de l'attestation sur Imladris.** `make harness-key` (ci-dessus) ; sa ligne
   `EREGION_HARNESS_KEY=…` dans `infra/glorfindel-host/host.env` ; puis
   `source .envrc && make imladris-push`. Cette clé ne va dans aucun conteneur ; seul le CD
   la lit, jamais le dépôt.
2. **L'agent du CD, avant de publier.** `make imladris-cd-install` depuis un checkout de
   `main` qui porte REN1 et SEC19 (`make imladris-cd-disable` d'abord pour voir la release à
   blanc avant qu'elle se déploie) : son `deploy.sh` crée `~/.eregion/watch-key` au nom de
   l'utilisateur d'Imladris avant que le compose ne le monte (laissé à docker, il serait à root, et la
   watch n'aurait pas de clé).
3. **La release** publiée (la 0.5.3).
4. `make imladris-cd-check` (« ✅ Dry run: v0.5.3 is ready »), puis
   `make imladris-cd-enable`. Le verrou de Glorfindel ne change pas dans SEC19 : aucune
   attestation n'est demandée pour cette release.
5. **La clé de la watch d'Imladris.** Une fois la release en service : `make imladris-watch-key`
   (lue dans le conteneur de la watch, par SSH, clé d'hôte épinglée). Sa ligne
   `EREGION_WATCH_KEY=ed25519:…` dans `host.env` et dans `infra/orodruin/orodruin.env` ; puis
   `source .envrc && make imladris-push`, et **sur Imladris** (`make imladris-ssh`)
   `cd eregion && docker compose up -d war-room` : la console relit son environnement (`restart` ne
   le relit pas). Entre la release et ce geste, Dagorlad refuse toute demande (« no watch key
   pinned ») : c'est attendu.
6. **Orodruin.** `make orodruin-push REF=v0.5.3` (l'image des injecteurs qui vérifie, et
   `orodruin.env`), puis `make orodruin-check`. Un exercice lancé avant l'étape 5 est refusé
   (« no watch key pinned ») : c'est attendu.
7. **Ce poste.** `make glorfindel-restart` : la watch locale tire sa clé dans `~/.eregion/watch-key/`
   (créé en 0700 par la cible) et dit son empreinte dans `make glorfindel-logs`. Puis
   `make watch-key`, sa ligne `export EREGION_WATCH_KEY=ed25519:…` dans ton `.envrc`,
   `source .envrc`, et **`make glorfindel-restart` de nouveau** : la console locale n'avait pas la
   clé au premier démarrage. Sans elle, `make annatar-run` et Gothmog refusent (« no watch key
   pinned »).
8. **Au prochain verrou** : `make llm-compare … ATTEST=1`, puis `make harness-sign`, puis
   `make harness-verify`, les deux fichiers dans la PR du verrou (« Verrou des dépendances »,
   ci-dessous).

**`make glorfindel-shell` ne monte pas la clé de la watch** (elle n'est montée que là où tourne la
watch : `make glorfindel-start`, `make glorfindel-watch`). Dans ce shell, `glorfindel watch-key` dit
qu'il ne la trouve pas — elle est sur l'hôte : `make watch-key`. Une watch lancée depuis ce shell
tirerait une clé éphémère, dans le conteneur, que les injecteurs refuseraient (« signed by another
key ») : lancer la watch par `make glorfindel-start`.

**La règle de passage** (l'attestation) : la signature est exigée à chaque changement de
`requirements/glorfindel.txt`, dès l'agent de SEC19 installé ; une release qui garde le verrou n'en
demande pas, comme avant. Aucune attestation antérieure n'est relue : chacune est liée au sha256 de
son verrou, et un nouveau verrou demande une nouvelle attestation — la première signée sera donc
celle du prochain verrou, faite en même temps. Pas de grâce par date ni par commit : la date est
dans le fichier, écrit par qui le fusionne, et aucune attestation d'avant SEC19 ne peut porter un
verrou à venir. Un retour arrière (`make imladris-cd-rollback`) vers une release d'avant
SEC19 dont le verrou diffère de celui en service est refusé (son attestation n'est pas signée) ; le
secours reste `make imladris-start REF=<tag>`.

**La rotation, la révocation.** Changer de clé : `make harness-key` dans un autre répertoire
(`python3 scripts/published_image.py harness-key <dir>`, ou l'ancienne retirée d'abord), la nouvelle
ligne dans `host.env`, `make imladris-push`, puis re-signer l'attestation du verrou en attente
(`make harness-sign KEY=<dir>/cosign.key`). Révoquer : vider `EREGION_HARNESS_KEY` dans `host.env` et
pousser — plus aucun nouveau verrou n'est cru. Une clé volée signe comme toi jusque-là. Après une
rotation, un retour arrière vers une release dont le verrou diffère de celui en service, et dont
l'attestation est signée par l'ancienne clé, est refusé (« signed by a different key ») : le secours
reste `make imladris-start REF=<tag>`.

**Si l'ordre n'est pas tenu** :
- la release publiée avant l'étape 2 : `~/.eregion/watch-key` est créé par docker, au nom de root ;
  la watch le dit en rouge (« Watch signing key unavailable ») et ses battements partent sans
  signature, refusés par les injecteurs à jour. Sur Imladris (`make imladris-ssh`) :
  `sudo chown "$USER": ~/.eregion/watch-key && chmod 700 ~/.eregion/watch-key && docker restart eregion-watch`,
  puis l'étape 2 ;
- un nouveau verrou avant l'étape 1 : refusé (« aucune clé de l'attestation déclarée sur Imladris »),
  puis `make imladris-cd-retry` une fois `host.env` poussé ;
- la clé de la watch retirée ou tirée à nouveau (une VM reconstruite, une clé vide après un disque
  plein : la watch dit « remove it ») : « signed by another key » chez les injecteurs ; refaire
  l'étape 5 (et la 7 pour ce poste).

---

## La file d'actions signée — les clés des services (FS1b, #563 ; FS1c, #571 ; FSD1, #1597 ; FS1e, #1599)

**La file est le défaut depuis FSD1** : `EREGION_ACTION_QUEUE` vide ou absent vaut « 1 ». La console et
le bot ne font plus que déposer une demande signée par **leur propre clé**, que la watch juge et
exécute ; seule la watch écrit. **Depuis FS1d**, leurs identités Azure n'ont plus besoin que de lire :
ce qu'elles tiennent encore se dit, leur retrait est un geste (« Identités Azure », plus haut). **`EREGION_ACTION_QUEUE=0`**, et rien d'autre, éteint
la file — et **depuis FS1e (#1599), aucun appel direct ne reste derrière** : aucune demande déposée,
aucune file lue, et chaque geste de la console et du bot refusé, dit (« the action queue is off … run
it with the watch's CLI on its host (docker compose exec watch glorfindel …) ») — après les contrôles
propres du geste : une VM introuvable ou un coffre absent refuse d'abord avec sa propre raison, sans
rien déposer non plus ; la page grise ses
boutons d'écriture, le bot ne dessine aucun Revert. La CLI de la watch sur son hôte reste la seule
voie (Q4). Pour `EREGION_ACTION_QUEUE`, une autre valeur que vide, « 0 »
ou « 1 » est lue comme allumée — une faute de frappe n'éteint jamais la file sans qu'on le voie — et
`host_env.py --check` la refuse avant un push. Le restore depuis un bouton a son propre drapeau,
`EREGION_RESTORE_QUEUE` (`1` seulement : toute autre valeur l'éteint), éteint par défaut
([« Allumer le restore depuis un bouton (TOT1) »](#allumer-le-restore-depuis-un-bouton-tot1), pas avant TOT1c, #1792). Une seule
lecture pour tous : `eregion_core/action_queue.py` (`enabled`, `env_problems`, `dotenv_value`) ; le
compose passe la valeur, vide quand elle n'est pas posée. Le Makefile, lui, décide des montages de
la configuration par la file (CFG5) sur la valeur que compose lira : celle du shell s'il la pose,
sinon la ligne du `.env` lue par `dotenv_value` (`docs/design/file-actions-signee.md`, §12).

Le drapeau se pose dans `.envrc` sur un poste, dans `host.env` sur Imladris — pour les trois services :
la watch le lit aussi. Chacun tire sa clé à son premier démarrage avec la file, dans le répertoire
que lui seul monte : `~/.eregion/console/queue_ed25519` et
`~/.eregion/bot/queue_ed25519` (32 octets, 0600 ; `make glorfindel-start` et `deploy.sh` créent
`~/.eregion/bot` et `~/.eregion/watch-queue` au nom de l'opérateur, en 0700, avant que docker ne les
crée au nom de root). La watch **épingle** leurs clés publiques, dans son environnement seulement :

1. **Ce poste** : `make glorfindel-start`, puis `make queue-keys` — la ligne
   `export EREGION_QUEUE_KEYS=console=ed25519:…,bot=ed25519:…` (le bot seulement s'il tourne,
   profil `bot`) dans ton `.envrc`, puis `make glorfindel-restart`. Jamais la clé privée. Tant que la
   ligne manque, ce que tu vois est dit, jamais un refus muet : `make glorfindel-start` imprime
   « Queue → make queue-keys, its line in .envrc… » ; la watch dit à son démarrage chaque clé qui
   manque, puis le geste (« Action queue: make queue-keys here… — or EREGION_ACTION_QUEUE=0 turns the
   queue off — no gesture from the console nor the bot then, the watch's CLI alone ») ; la console grise ses boutons d'écriture et dit pourquoi en survol (le statut signé
   de la watch : « the watch pins no key for the console »). Le choix (FSD1) : le défaut reste la file
   sur un poste aussi, plutôt qu'un « 0 » écrit d'office — un poste est l'endroit où la file se rode,
   et le geste se fait en une minute ; `export EREGION_ACTION_QUEUE=0` dans `.envrc` le remet à plus tard, sans
   aucun geste de la console ni du bot d'ici là (FS1e).
2. **Imladris** : **les clés d'abord, la release ensuite** — l'ordre des gestes ci-dessous
   (« La bascule du défaut sur Imladris »). `make imladris-queue-keys` (par SSH, la clé d'hôte
   épinglée) tire la clé de la console et celle du bot dans leurs conteneurs s'ils n'en ont pas
   encore (`pin <service> --draw`, sans le drapeau) et imprime `EREGION_QUEUE_KEYS=…` ; cette ligne
   va dans `host.env`, puis `make imladris-push`. `host_env.py --check` (que le push lance) refuse
   la file allumée — vide, son défaut, ou « 1 » — sans la clé de la console, ou sans celle du bot
   quand `DISCORD_BOT_TOKEN` est posé, et une valeur autre que vide, « 0 » ou « 1 ».
   `make imladris-env` ne recopie jamais ces deux variables de ton `.envrc` : ce sont les clés
   de ce poste, Imladris a les siennes.
3. **La copie des autorisés du bot** chez la watch : `DISCORD_ALLOWED_USERS` et
   `DISCORD_ALLOWED_ROLES` passent aussi à la watch (le compose), qui relit l'humain qu'une demande du
   bot nomme ; vides chez elle, le Revert du bot est refusé (`guard`).

Sans clé épinglée pour un service, la watch refuse chacune de ses demandes (`no_key_pinned`) et le
dit au démarrage (chaque clé qui manque ou qui est fausse) ; la console grise ses boutons d'écriture
et dit pourquoi (le statut signé de la watch) ; une clé tirée de nouveau est refusée avec les deux empreintes (`unknown_key`,
une carte critique) : épingler la nouvelle. Le registre de la watch (`~/.eregion/watch-queue/`, les
nonces vus et les propositions exécutées) est à elle seule ; illisible, elle refuse tout et le dit
(`queue_unavailable`) — le réparer ou le retirer, la watch le recrée. Les reçus et le statut :
`runs/glorfindel/queue/` (le bot en monte ce seul sous-répertoire, en lecture seule).

**Une seule watch par HOME, la file allumée (SEC-B)** : une seconde est refusée et s'arrête en erreur
(« Watch startup refused: another watch is already polling the action queue for this HOME », le pid de la première,
`~/.eregion/watch-queue/watch.lock`) — arrêter l'autre (`make glorfindel-stop`), puis relancer. Une
demande refusée `busy` (les 4 exécutions prises et 32 demandes qui attendent déjà) ou `no_slot`
(acceptée, mais sa fin de vie passée avant son tour) n'a rien exécuté : la redemander ; sa proposition
n'est pas consommée. Le statut signé dit ce qui tourne et ce qui attend (`executions`).

**Avec la file, les gestes sont asynchrones (FS1c)** : une route de la console rend aussitôt l'id
de sa demande, et la page suit son reçu (`GET /api/queue/<id>` : reçue, acceptée, puis faite,
échouée ou refusée, et pourquoi) ; le bot dit chaque état dans le fil de la VM. Un « Approve »
grisé dit pourquoi en survol : la watch arrêtée (son statut a plus de 60 s), en lecture seule, ou qui
n'épingle pas la clé de la console. **En lecture seule** (`GLORFINDEL_READ_ONLY`, PST1), les actions
restent grisées, mais les verdicts, les acquittements et Skip passent si la clé de la console est
épinglée : le démarrage de la console le dit sans ✗ (« action queue: the watch is read-only …: actions
are not taken; verdicts, acknowledgements and Skip still pass »). Clé absente ou une autre : le ✗ de la
clé au démarrage et une ligne dans le bandeau d'observation de la page (le bandeau quand la console
est elle aussi en lecture seule, sinon le titre des boutons grisés) — `make queue-keys` (ou
`make imladris-queue-keys`), même en lecture seule. « signed by … the watch's key pinned here is … » : la clé de la
watch tirée de nouveau — épingler la nouvelle (`EREGION_WATCH_KEY`, `make imladris-watch-key`).
Plus de 4 gestes à la fois dans une console : le cinquième est refusé (503), à refaire — avec ou
sans la file. Un geste prend sa place à son entrée et la garde jusqu'au bout : refusé, rien n'est
fait ; accepté, son action, sa vérification et sa note ont toujours lieu.

**Limite connue** : avec la file, un geste de la console n'est noté (`manual_actions.jsonl`, le
fil, les levées) que lorsqu'une lecture le règle — la page qui suit son reçu, ou l'état d'une page
ouverte. Si la console est arrêtée au moment du reçu final et qu'aucune page ne relit son état avant
le balayage de ses demandes (une heure), le geste fait n'est pas noté ; son reçu signé, lui, reste 2 h
dans `runs/glorfindel/queue/`. La piste, plus tard : une tâche de fond de la console qui règle ses
demandes sans attendre une lecture. Le Revert du bot, lui, est noté par le bot à la fin de son suivi
(`runs/bot/manual_actions.jsonl`) ; un bot redémarré pendant ce suivi ne le reprend pas.

### La bascule du défaut sur Imladris (FSD1, FS1e : la 0.8.0) — l'ordre des gestes de Jonathan

La 0.8.0 porte FSD1 et FS1e ensemble (décision de Jonathan, 04/12) : elle allume la file sur Imladris
sans un mot de `host.env`, et n'a plus d'appel direct — « 0 » n'est plus une issue de secours, il
éteint chaque geste de la console et du bot. **Les clés doivent y être avant elle**, sinon la console
de la release grise chaque bouton d'écriture et la watch refuse chaque demande (`no_key_pinned`). Sur
un Imladris en place, avant de publier cette release :

1. `make imladris-queue-keys` — la ligne `EREGION_QUEUE_KEYS=console=…,bot=…` (sur la release qui
   tourne, rien ne change encore : la file n'est pas lue).
2. Cette ligne dans `host.env` ; une ligne `EREGION_ACTION_QUEUE=` (vide) peut rester, elle vaudra
   « 1 » à la 0.8.0. Une ligne `EREGION_ACTION_QUEUE=0` (un premier Imladris l'écrit) se **retire** :
   à la 0.8.0, elle ne garderait plus l'appel direct, elle éteindrait les gestes de la console et du bot.
3. `make imladris-push` — le `--check` tient la ligne et la file ensemble.
4. `make imladris-cd-install` depuis `main` — l'agent du CD s'installe à part : réinstallé, il
   refuse une release dont la file refuserait tout (ci-dessous).
5. **Puis la release** : le CD la tire, la préflighte et la bascule ; la watch ne dit aucune clé
   manquante.
6. **Ensuite seulement**, le retrait des rôles d'écriture de la console et du bot (« Identités
   Azure », « Le retrait des rôles d'écriture de la console et du bot », FS1d) : la console et le bot
   n'en ont plus besoin, la watch exécute leurs demandes.

**Si la release arrive avant les clés** : la console grise ses boutons d'écriture et dit pourquoi,
la watch dit à son démarrage chaque clé qui manque et le geste ; aucune écriture n'est faite en
silence, mais aucune n'est faite. Faire les étapes 1 à 3 (poser `EREGION_ACTION_QUEUE=0` n'y aide
plus : depuis FS1e, il refuse les gestes sans appel direct derrière), puis recréer les services
sur Imladris (`docker compose --profile bot up -d watch war-room bot` : un `restart` ne relit pas
`.env`, et sans `--profile bot` le bot n'est pas recréé). Ce cas ne se présente
qu'avec un agent du CD pas encore réinstallé (étape 4). **Le préflight du CD** : `python -m
eregion_core.action_queue preflight`, lancé dans l'image de la release, sans réseau, avec le
`host.env` d'Imladris (`docker run --env-file`, qui garde guillemets et commentaires : il lit chaque
valeur comme compose lit sa ligne — une paire de guillemets retirée, un commentaire coupé à ` #`
après une valeur sans guillemets, jamais entre guillemets ni après une tabulation ; une valeur qui
contient un caractère ni ASCII imprimable ni tabulation, un blanc invisible comme U+202F, est lue
telle quelle, donc refusée), dit ce qui manque et sort en 3. Le CD
(`infra/glorfindel-host/cd/eregion_cd.py`, `queue_preflight`) refuse alors la release : Imladris
garde sa version en cours, `#deploy` dit la clé qui manque et le geste juste d'abord (les étapes 1
à 3, puis `make imladris-cd-retry`), puis le « 0 » avec son prix (FS1h, #1768 ; TOT1, #685) :
« EREGION_ACTION_QUEUE=0 in host.env turns off the gestures of the console and the bot the watch runs
(the watch's CLI only; the restore keeps its own flag, EREGION_RESTORE_QUEUE), until the line is
removed — that line too then asks make imladris-push, then make imladris-cd-retry » — ce « 0 » laisse
passer la release sans aucun geste de la console ni du bot que la watch fait, et le reste tant que sa
ligne est dans `host.env`, jamais « pour une release » ; le restore n'en dépend pas (son drapeau à lui,
`EREGION_RESTORE_QUEUE`). Une ligne « 0 » ajoutée à `host.env` ne prend effet, elle aussi, qu'après
`make imladris-push` puis `make imladris-cd-retry`. Le refus est mémorisé comme les
autres — `make imladris-cd-retry` une fois le geste fait. `host_env.py --check` lit les trois
variables de la file par la même lecture (`dotenv_value`) : ce que l'un accepte, l'autre l'accepte.

**Un premier Imladris** (`make imladris-env` sur un `host.env` neuf) : ses conteneurs n'existent pas
encore, donc pas de clé à épingler ; `make imladris-env` écrit `EREGION_ACTION_QUEUE=0` et le dit :
d'ici les clés, aucun geste de la console ni du bot, la CLI de la watch sur Imladris
(`docker compose exec watch glorfindel …`).
Une fois ses services démarrés : `make imladris-queue-keys`, sa ligne dans `host.env`, la ligne
`EREGION_ACTION_QUEUE=0` retirée, `make imladris-push` de nouveau, puis les services recréés
(`docker compose --profile bot up -d watch war-room bot`).

### La mesure au banc (FS1c) — l'ordre des gestes de Jonathan

Sur Imladris et le banc (gondolin). Chaque étape se vérifie avant la suivante ; aucune n'est faite par
une session.

1. **Les clés** : `make imladris-queue-keys` — la ligne `EREGION_QUEUE_KEYS=console=…,bot=…`.
2. **La file** : cette ligne dans `host.env` (et `EREGION_ACTION_QUEUE=0` retirée s'il y est), puis
   `make imladris-push` (le `--check` les tient ensemble), et les trois services **recréés**
   (`docker compose --profile bot up -d watch war-room bot` sur Imladris : un `restart` ne relit pas
   `.env`, et sans `--profile bot` le bot garde l'ancienne valeur). Au démarrage, la watch
   ne dit aucune clé manquante ; la console dit sa clé, et ses boutons d'écriture ne sont plus grisés
   une fois le statut de la watch publié (10 s).
3. **Une approbation de bout en bout** : une carte d'isolation de gondolin approuvée dans la console
   — la page dit « deposited », « received », « accepted », puis « executed » ; le reçu signé
   (`runs/glorfindel/queue/console-<id>.json`), la vérification, la carte réglée, le geste au fil.
   Puis sa levée (Release) par la file, et un Revert du bot sur une carte `verification_failed` : le
   bot dit le reçu dans le fil de la VM. Et une demande non signée déposée à la main dans
   `runs/console/queue/` : refusée (`unsigned`), une carte critique `queue_tampered`, rien sur Azure.
4. **L'arrêt, s'il le faut** : `EREGION_ACTION_QUEUE=0` dans `host.env`, `make imladris-push`, puis
   les trois services recréés (`docker compose --profile bot up -d watch war-room bot` sur Imladris)
   — aucune file n'est lue, et depuis FS1e plus d'appel direct : la console et le bot refusent chaque
   geste et le disent, la CLI de la watch sur Imladris reste ; `EREGION_QUEUE_KEYS` peut rester
   (retirer la ligne « 0 » suffira à rallumer la file).

**La bascule du défaut** est faite (FSD1) : `action_queue.enabled` vrai sauf `EREGION_ACTION_QUEUE=0`.
L'appel direct est retiré (FS1e, #1599 ; `tests/unit/test_action_boundary.py` tient la frontière) ;
FS1d (les identités lectrices) est fait en partie, le retrait des rôles après la release.

### L'état local par la file (FS1i, #1770)

**La watch seule écrit `~/.glorfindel`** (avec l'exécuteur de restore et la CLI de l'hôte). La console
et le bot le montent en lecture seule (`docker-compose.yml`) ; un acquittement, un verdict, un Skip, un
verdict proposé confirmé ou refusé, une hypothèse, une leçon, un seuil, une exception, une vérification
d'identité ou de porte, une règle proposée approuvée ou rejetée sont des **demandes de l'état local**,
signées, déposées dans `runs/<service>/queue/`, que la watch vérifie, rejoue contre les gardes de son
magasin et écrit. La page suit le reçu ; le bot le suit deux secondes, puis dit « asked » — jamais
« done » avant le reçu — et le suit en tâche de fond : écrit, il le dit dans le fil de la carte et
archive le fil quand plus rien n'y attend ; refusé ou jamais pris, il y dit la raison de la watch. Un
refus est dit avec la raison de la watch. Un verdict et son acquittement font une seule demande ; un
acquittement qui échoue après le verdict est dit à part (« not acknowledged »), jamais « pas jugé ».
Ces demandes ont leur propre débit, 60 par minute et par service, à part des 30 des actions : un lot
de verdicts ne prive jamais la console d'un isolement. La file éteinte (`EREGION_ACTION_QUEUE=0`), ces
gestes sont refusés comme les autres (FS1e).

- **Leurs propres fichiers** : la console dans `runs/console/state/` (les restaurations qu'elle suit),
  le bot dans `runs/bot/state/` (son battement, ce qu'il a posté, ses fils). Au premier démarrage du bot
  après la mise à jour, ses fichiers d'avant, dans `~/.glorfindel`, y sont copiés s'ils y manquent —
  jamais remplacés, le battement jamais repris : ce qu'il a posté ne l'est pas deux fois. `make` crée
  les deux répertoires (`RUNS_DIRS`) et refuse un lien ; sur Imladris, le service crée le sien.
- **Le restore depuis la console ou le bot** : la CLI qu'ils lançaient écrit l'état local ; là où
  `~/.glorfindel` est en lecture seule, elle est refusée, avec la voie qui reste. Fermé par défaut (FS1j,
  #1793) : dans leur conteneur (le compose y pose `EREGION_RUNS_WRITER`, `console` ou `bot`), un
  `~/.glorfindel` absent — son montage oublié — la refuse aussi ; sur le poste de l'opérateur (la
  variable absente), la CLI le crée, comme avant. L'exécuteur de restore
  n'en est une qu'allumé (TOT1, #685, éteint par défaut) : il ne restaure alors que sur le nom de la VM
  et le code à usage unique de l'opérateur (« Allumer le restore depuis un bouton (TOT1) »).
  **Un restore se lance du poste de l'opérateur, hors de tout conteneur** : `glorfindel restore <vm>
  --yes` (`--before <ISO 8601>` quand la carte n'est pas sur ce poste), ou `make bench-restore`, sous la
  paire du poste, qui porte les rôles du restore (TOT1e, « La paire du poste (TOT1e) »). Jamais
  `docker compose exec watch glorfindel restore …` : la paire de la watch n'a pas le rôle (la watch ne
  restaure jamais, `infra/glorfindel-host/README.md`), le restore y prend un 403 ; sur Imladris, seul
  l'exécuteur de restore, allumé, restaure. La watch lit ensuite le restore sur Azure et lève l'isolement
  (REC1). Un restore depuis la console ou le bot : tranché par TOT1, éteint par défaut, sous le nom de la
  VM et un code à usage unique (« Allumer le restore depuis un bouton (TOT1) »), pas avant TOT1c (#1792).
- **Le registre des cartes de la watch** (`~/.eregion/watch-queue/own_cards.json`) et **ce qu'elle a
  signé** (`signed_proposals.json`, même répertoire) survivent à son redémarrage : une détection ne se
  fond plus dans une carte qu'une autre main a écrite.
- **Le geste** : aucun dans `host.env`. La release qui porte FS1i (la 0.8.0) se déploie par le CD ; la
  watch, la console et le bot sortent ensemble — une watch d'avant FS1i refuserait les demandes de l'état
  local.

### L'exécuteur de restore (FS1g, #1127)

Un quatrième service, `restore` (profil `restore` du compose, `make restore-executor-start`), à côté
de la watch, de la console et du bot ; **le seul à restaurer depuis un bouton**. La watch ne restaure
jamais (SEC7). Avec son drapeau, `EREGION_RESTORE_QUEUE=1` (jamais celui de la file d'actions), le Restore de la console et celui du bot déposent une
demande signée dans `runs/console/restore/` ou `runs/bot/restore/` ; l'exécuteur la vérifie, rejoue
les gardes (la carte, le moment, un restore à la fois, l'humain du bot), puis lance le restore sous
son principal. Sans le drapeau, la CLI que la console et le bot lançaient (`glorfindel restore`) est
refusée depuis FS1i (« L'état local par la file », plus haut) : elle écrit `~/.glorfindel`, qu'ils
montent en lecture seule ; le refus dit la voie qui reste, le restore part du poste de l'opérateur.

**Le nom de la VM et le code à usage unique** (TOT1, #685 ; décisions de Jonathan du 10/11 et du
06/12) : un restore depuis un bouton l'exige (`docs/design/banc-autonome.md`, §4.2). Le Restore de la
carte d'isolement demande, son drapeau allumé, le nom de la VM tapé et le code que montre l'application
de l'opérateur (TOTP, RFC 6238 : six chiffres, 30 secondes) — dans la console, la fenêtre du restore ;
dans le bot, une fenêtre modale de Discord, jamais un message du fil. La console et le bot les portent
tels quels dans la demande signée : ils ne voient ni ne tiennent jamais le secret, et une console ou un
bot pris ne suffit plus pour restaurer. **L'exécuteur seul les vérifie** (`glorfindel/restore_code.py`),
ses gardes passées et avant tout job, dans cet ordre :
- le secret lisible, un fichier ordinaire à lui, en 0600, jamais par un lien — sinon chaque demande est
  refusée (`second_factor`), la raison dite sur la carte et dans le fil du bot ;
- le nom tapé, la VM de la carte à l'octet (`name_mismatch` : rien n'est compté, le code n'est pas lu) ;
- la forme du code (six chiffres), puis le registre des codes lisible (`code_store_unavailable`) ;
- les verrous : 3 codes faux pour une VM, ou 5 pour toutes, en 15 minutes verrouillent jusqu'à ce que le
  plus ancien sorte de la fenêtre (l'heure dite) ; 20 en 24 heures verrouillent jusqu'à un nouveau secret
  (`code_locked`, une carte critique) ;
- le code, contre le pas courant de son horloge et le précédent (un code tapé jusqu'à 30 s après la fin de
  son pas), comparés à temps constant, jamais un pas à venir ;
- l'usage unique : un pas déjà pris, ou plus ancien qu'un pris, est refusé (`code_used`) — un code rejoué.
  Un code faux est compté avant le refus ; un code rejoué ne l'est pas (TOT1c) : il a été juste une fois, et
  le rejouer ne servirait qu'à verrouiller l'opérateur. Un code juste est inscrit (fsync, renommage, puis le
  répertoire) avant que le restore soit accepté.

Un refus dit sa raison, jamais le secret, le code attendu ni le code tapé. Le registre
(`otp-state.json`) survit à un redémarrage ; il est propre au secret. Les demandes ne sont lisibles que
par leur écrivain et l'exécuteur (TOT1c) : la watch et la console montent `runs/console` ou `runs/bot`,
et un tmpfs vide y masque `restore/` (`tests/unit/test_runs_mounts.py`). Le point de ce tmpfs doit
exister avant compose (docker ne le crée pas dans un montage en lecture seule, et le service ne démarrerait
pas) : la migration de `runs/` le crée, au nom de l'opérateur, jamais à travers un lien
(`runs_layout.MASKED`). Sur Imladris, elle tourne depuis l'arbre de la release, quel que soit le
`deploy.sh` que le CD a installé : l'agent d'avant déploie la release qui porte TOT1c, puis `#deploy` dit la
dérive de `deploy.sh`, et `make imladris-cd-install` depuis `main` la règle, sans urgence
(`infra/glorfindel-host/README.md`, « Le CD d'Imladris », « Au quotidien »). Le reçu « received » ne vient
qu'après la signature vérifiée ; un arrêt entre la réservation du nonce et ce reçu est dit, au démarrage
suivant, « failed » (`interrupted`), jamais `replayed`, et rien n'est exécuté. Un nonce que l'exécuteur
en marche a réservé lui-même n'est jamais pris pour un tel arrêt : une copie sous un autre nom, jugée
après la demande ou avant elle (un mtime antérieur), laisse l'autre `replayed`, sa carte critique levée.
Un résidu, accepté : une copie sous un autre nom jugée avant un redémarrage, puis la demande après, dit la
demande `interrupted` (jamais exécutée non plus). **Reste ouvert** : le code n'est lié à aucune VM (le nom tapé l'est) ;
le moment reste choisi dans la fenêtre de la console, et le code ne le couvre pas, mais l'exécuteur le
borne lui-même (TOT1d, ci-dessous) : changé, il ne peut que reculer dans la fenêtre de l'exécuteur ;
tant que la console et le bot tiennent les rôles du restore, le code ne garde que le bouton (« Avant
tout », plus bas) ; et le nonce est réservé avant que le nom du fichier lui soit comparé : une copie sous
un autre nom consomme le nonce de la demande qu'elle copie, un déni de service, pas plus que supprimer le
fichier, ce que peut déjà qui écrit dans la file (non corrigé). Le code n'est lié à aucun run ni
planification. Sans le drapeau, rien ne change : le refus de FS1i, et le restore part du poste — `make
bench-restore`, ou `glorfindel restore <vm> --before <ISO 8601>` sous la paire qui restaure.

**Le moment, borné par l'exécuteur** (TOT1d, #1819 ; décision de Jonathan du 07/12, « B, borné »). La
fenêtre de la console laisse le moment modifiable, et le code ne le couvre pas : l'exécuteur ne prend
donc jamais le moment tel que la demande le porte. Il le juge après la carte et avant le code :
- **jamais après la proposition**, qu'il calcule lui-même depuis la carte qu'il lit et l'état de la VM
  (le début de l'incident, ISO3 ; la plus ancienne de ses cartes en attente ; `runs/` non lu, SEC8),
  jamais depuis la demande. C'est la règle de `command_before` : ce que la console ou le bot proposent
  est à cette borne ou avant ;
- **jamais plus de `EREGION_RESTORE_WINDOW_DAYS` jours avant elle** : la configuration de l'exécuteur, un
  nombre entier de jours de 1 à 3650, **7 par défaut** (vide) — la rétention quotidienne des points du
  banc (`backup_retention_days: 7`, `infra/terraform/config.yaml`) : un point plus ancien n'existe pas
  quand l'incident est frais, et une intrusion commencée avant sa détection garde sa semaine. Un parc dont
  le coffre garde plus longtemps la relève. Une valeur qui n'en est pas une : l'exécuteur refuse de
  démarrer, et le dit. La fenêtre part de la proposition, jamais de maintenant : la proposition reste
  dans les bornes, quel que soit le temps que la carte a attendu ;
- entre les deux, tout moment est accepté, un point plus ancien aussi. Hors des bornes, ou quand la
  proposition ne se dit pas (une heure sans fuseau, un début inconnu ou illisible) : refusé, avant tout
  appel à Azure, la raison dite dans le reçu (`guard`) et sur la carte (la console la note) ; jamais le
  moment de la demande pris à la place.

Un moment refusé ne brûle pas le code : les bornes passent avant le second facteur, le même code reste
bon pour la demande corrigée. La console dit les bornes sous le champ (`restore_plan_view`, `bounds`),
lues dans sa propre configuration : une aide, jamais la garde — l'exécuteur juge avec la sienne. Le
modal du bot ne les dit pas (`glorfindel/bot.py` est à son plafond de taille) : son refus revient par le
reçu. L'exécuteur juge les bornes à la réception de la demande, pas de nouveau quand il lance le restore.

**Le secret du code** se tire sur le poste, se montre une fois, et ne passe jamais par Discord, un journal,
un argument ni un fichier du poste :
- `make imladris-restore-code` (l'exécuteur d'Imladris), ou `make restore-code` (celui qu'a lancé `make
  restore-executor-start` sur ce poste). Le garde d'abord, seul ; puis `scripts/restore_code.py` tire 160
  bits, montre le QR code dans le terminal (`qrencode` s'il est là ; sinon l'URI `otpauth://`, une fois),
  demande un code de l'application (trois essais : un secret mal scanné n'est jamais posé), efface
  l'écran, puis l'envoie sur un tube à `python -m glorfindel.restore_code place`, qui l'écrit en 0600
  dans `~/.eregion/restore-executor/otp.json` (le répertoire en 0700, à cet utilisateur seul). Pour
  Imladris, par le SSH épinglé, vers un conteneur jetable de l'image, sans réseau, en lecture seule.
- **La rotation** : la même cible. Le nouveau secret vaut aussitôt (l'exécuteur le lit à chaque demande) ;
  l'ancien, son registre et ses verrous ne valent plus rien. L'entrée de l'application se remplace.
- **La perte** (le téléphone perdu, le QR vu par un autre) : la même cible, tout de suite. Sans téléphone,
  le restore part du poste (`make bench-restore`) : le code ne garde que les boutons.
- **Verrouillé pour 24 heures** (20 codes faux) : seul un nouveau secret le lève — qui le lève tient le
  poste.

**Il refuse de démarrer**, et le dit dans son journal (`docker compose logs restore`) :
- sans `EREGION_RESTORE_QUEUE=1` ;
- sans sa paire entière : `EREGION_RESTORE_AZURE_CLIENT_ID`, son certificat
  (`EREGION_RESTORE_AZURE_CLIENT_CERTIFICATE_PATH`) et `AZURE_TENANT_ID` — **jamais un secret client**
  (CERT3, #1557, décision de Jonathan du 03/12) : un secret posé seul est refusé, le refus nomme le
  certificat attendu sans recopier la valeur du secret ; posé à côté du certificat, il n'est pas lu (le
  compose ne le passe plus) ; jamais non plus l'identité managée de la VM, ni une autre chaîne de
  `DefaultAzureCredential`. **Passer d'un secret au certificat** (CERT3), avant de monter de version, dans cet ordre :
  1. la clé tirée sur l'hôte qui lance le service, privée par construction (un bloc qui s'arrête au premier
     échec, collé dans un seul terminal à la fois (CERT4) : un verrou `flock` sur le répertoire lui-même,
     l'exécutable du PATH appelé par `command`, pris avant tout nom de clé ou temporaire et avant le mode
     du répertoire, rendu à toute sortie ; un second bloc collé pendant le premier refuse (code 1) sans
     toucher ni ces noms ni le mode du répertoire, un verrou qui échoue autrement est un autre refus
     (code 2) ; le répertoire en 0700, la clé, le certificat et le PEM écrits sous des noms neufs, le PEM neuf
     mis en 600 et contrôlé avant de remplacer l'ancien, puis renommé par `command mv -T`, un fichier
     ordinaire en 600 contrôlé), et sa partie publique posée par
     Terraform (`restore_executor_certificate`) : pas à pas dans `infra/glorfindel-host/README.md`
     (« L'application de l'exécuteur de restore », étapes 3 à 5). Un principal géré
     à la main, hors de ce Terraform, reçoit la partie publique (`cert.pem`) sur son application
     existante : le même client ID, les mêmes droits ;
  2. ses variables posées **là où tourne le service**. Sur Imladris, il tourne sur le réseau sans point de
     jeton (TOT1 : `make imladris-restore-start`, plus bas), et `host.env` porte sa paire
     (`host.env.example`). `make restore-executor-start` lance le compose du dépôt où on le
     tape : il monte le `~/.eregion/restore-executor/` de cet hôte (la clé s'y tire, par le même bloc) et
     lit ses variables dans l'environnement de ce shell et le `.env` de ce dépôt, jamais
     `infra/glorfindel-host/host.env`. Là : `EREGION_RESTORE_AZURE_CLIENT_CERTIFICATE_PATH=/root/.eregion/restore-executor/restore.pem`
     (le chemin dans le conteneur), `EREGION_RESTORE_AZURE_CLIENT_SECRET` retiré. Sur Imladris :
     dans `host.env` du poste, puis `make imladris-push`, qui l'envoie en `~/eregion/.env`, le fichier que
     lit le compose d'Imladris (sans ce push, il relit l'ancien) ;
  3. le service recréé sur cet hôte (`make restore-executor-start` ; sur Imladris, `make
     imladris-restore-start`) et son journal lu sur ce même hôte (`docker compose logs restore`) : `restore executor:
     runs/console/restore, …`, aucune ligne `✗ restore executor`. **Ce que cette ligne prouve** : le fichier
     du certificat lu et bien formé (le credential construit), **pas** qu'Entra l'accepte — aucun jeton
     n'est demandé au démarrage, et la partie publique d'une autre clé posée sur l'application laisserait la
     même ligne. L'acceptation se voit par la demande de jeton de ce geste de Jonathan : sans le secret du code
     posé, `second_factor_refusal` refuse chaque demande de restore avant le job, et aucune garde avant lui
     n'appelle Azure — un restore ne le montrera qu'avec le secret posé et un code juste (TOT1).
     La commande se tape depuis le dépôt du compose qui a lancé le service, sur l'hôte qui le lance (une
     demande de jeton à Entra, rien d'écrit sur Azure ; non mesurée au banc) ; elle dit `token accepted`, ou
     l'erreur d'Entra :

     ```sh
     docker compose exec restore python -c 'import os; from glorfindel.providers.azure.connector import explicit_credential; explicit_credential(os.environ).get_token("https://management.azure.com/.default"); print("token accepted")'
     ```
  4. l'ancien secret révoqué sur l'application (Terraform n'en crée jamais). L'exécuteur ne le lit plus : le
     révoquer ne casse rien chez lui, avant comme après le jeton accepté.

  Ce que dit le journal d'une montée sans certificat : sous le compose, un
  `EREGION_RESTORE_AZURE_CLIENT_SECRET` resté là où il lit ses variables n'est plus transmis au conteneur ; le refus
  nomme le certificat manquant, **sans** la fin « AZURE_CLIENT_SECRET is set, and no longer accepted »,
  qui ne paraît que si la variable atteint le processus (un lancement hors du compose) ;
- quand `AZURE_REGIONAL_AUTHORITY_NAME` ou `MSAL_FORCE_REGION` est **présente, même vide** (CERT2,
  #1531) : le SDK demanderait son jeton à un service régional (azure-identity lit la première en
  construisant le credential, MSAL la seconde au premier jeton), ou échouerait plus tard sur la valeur
  vide sans la nommer ; il ne construit aucun credential et nomme la variable, jamais sa valeur. Le refus
  est dit au démarrage (`startup_refusal`) ; posée après un démarrage accepté, elle est refusée au second
  contrôle, juste avant le constructeur du credential : il sort avec les mêmes mots et le même code (1),
  sans traceback. Sur le credential construit, la région est coupée avant le premier jeton
  (`azure_region=False`) : posée après ce second contrôle, elle n'est plus nommée, mais ne déplace pas la
  demande. Son autorité est épinglée à celle du cloud public (`login.microsoftonline.com`) :
  `AZURE_AUTHORITY_HOST` ne déplace pas la découverte. Ce que cela garantit : la découverte (les métadonnées) demandée à `login.microsoftonline.com`, et la région coupée ; le POST du jeton part là où ces métadonnées le disent (`token_endpoint`), crues telles que le TLS vers l'autorité les livre — les altérer exigerait un TLS compromis, hors du modèle de menace ; aucune garde dans le transport
  ([`design/reponse-identite.md`](design/reponse-identite.md), §9.16) ;
- quand le point de jeton de la VM (IMDS, `169.254.169.254`) répond à son conteneur : il pourrait y
  prendre l'identité de la watch. **Sur Imladris**, il tourne sur le réseau `notoken`, que la règle
  `DOCKER-USER` de l'hôte coupe de ce point (IR1cj) : `make imladris-restore-start` (`deploy.sh
  --restore-start`) ne le démarre qu'avec la preuve de la règle vue, et chaque déploiement ne le relance
  que s'il tournait ; sa propre garde refuse encore si le point lui répond. Sans la règle, il reste
  arrêté (le compose le relancerait en boucle s'il était démarré à la main : `restart: unless-stopped`).

**Ce qu'il lit et écrit** : les demandes des deux services, en lecture seule ; `runs/restore/` (ses
reçus et son statut, signés de sa clé, lus par la console et le bot) ; `~/.glorfindel` (la carte, le
job du restore, la réclamation de la VM, la date du restore que la watch relit) ;
`~/.eregion/restore-executor/` (sa clé, son registre des nonces, son verrou, le secret du code et son
registre, TOT1). Il épingle les clés de
la console et du bot par `EREGION_QUEUE_KEYS`, la même ligne que la watch (`make queue-keys`), et lit
sa copie de `DISCORD_ALLOWED_USERS` et `DISCORD_ALLOWED_ROLES`.

**Un restore lancé ailleurs** (décision de Jonathan, 24/11) : avant de toucher la VM, le restore lit
les jobs de restore en cours de cette VM dans le coffre, et refuse s'il y en a un — un `make
bench-restore` du poste, que la réclamation de cet hôte ne voit pas —, ou si les jobs ne se lisent
pas. Sur l'exécuteur (`vault_job_running`) comme sur la CLI. Une lecture du coffre de plus. Des jobs illisibles gardent Glorfindel fermé, sans option pour le forcer : le refus dit tout ce qu'il faut pour restaurer à la main, hors de Glorfindel : la VM, le coffre, l'élément protégé et son conteneur, le point retenu, le compte de transit ; d'abord l'équivalent du restore de Glorfindel — le portail, « Restaurer la machine virtuelle » puis « Remplacer l'existant », avec le point, le compte de transit et les gardes à vérifier soi-même (aucun restore en cours, la neutralisation — en PowerShell sur une VM Windows, comme le code —, la VM désallouée) ; puis, à part, `az backup restore restore-disks`, qui restaure des disques et un modèle dans le groupe cible et laisse la VM inchangée (l'échange des disques reste à faire). **Ni ce chemin ni la commande ne sont mesurés au banc**, et le refus le dit ; `--restore-mode OriginalLocation` n'est pas donné tant qu'il ne l'est pas. Ce qui reste : le job d'un restore lancé ailleurs n'apparaît dans le coffre qu'après sa neutralisation et sa désallocation — quelques minutes où aucun des deux ne voit l'autre. Le risque est réduit, pas fermé.

**Le principal de restore** est déclaré dans le Terraform d'Imladris, désactivé par défaut
(`infra/glorfindel-host/restore_executor.tf`) : son application, un certificat dont la clé est tirée
sur l'hôte (jamais un secret dans l'état), **Eregion Glorfindel Restore** et `Reader` sur le seul groupe
du banc (et celui du coffre s'il est distinct), comme la console et le bot, **Restore Neutralize** par VM de `restore_vms`, **Restore
Staging** sur le compte de transit. **Le geste de Jonathan** (dans l'ordre de « Allumer le restore
depuis un bouton », ci-dessous) : le plan relu, l'apply, puis la clé tirée sur l'hôte et sa partie
publique reposée par un second apply — pas à pas dans `infra/glorfindel-host/README.md` ; sa paire dans
`host.env` ; son object
id dans `GLORFINDEL_RESTORE_PRINCIPALS` de la watch (REC1). **À mesurer au banc**, avant de compter sur le refus d'un coffre illisible : le chemin « Remplacer l'existant » du portail et la commande `az backup restore restore-disks` qu'il donne (ce qu'elle crée dans le groupe cible, ce qu'elle laisse de la VM), et si `--restore-mode OriginalLocation` est l'équivalent en place.

**Ses écritures au journal d'activité** (AL1, tranché par Jonathan le 06/12 ; TOT1) : la même règle à
trois conditions que pour celles de Glorfindel (`docs/glorfindel.md`, AL1). Une écriture de l'exécuteur
n'est écartée que si :
- l'appelant est son identité : `GLORFINDEL_RESTORE_EXECUTOR`, que le compose compose pour la watch
  depuis `EREGION_RESTORE_AZURE_CLIENT_ID` (son object id s'y ajoute à la main, si le journal le dit) ;
- l'opération est une opération de restore déclarée (`RESTORE_EXECUTOR_RIGHTS`) : le Run Command de la
  neutralisation, la VM désallouée, le restore de son élément protégé dans le coffre ;
- la cible est la VM d'un restore approuvé (nom et code vérifiés) **et inscrit** : un reçu de l'exécuteur,
  signé de sa clé épinglée chez la watch (`EREGION_RESTORE_KEY`, la ligne que dit `make
  imladris-restore-key`), qui porte `approved_at` ; dans sa fenêtre, de 120 s avant l'approbation à 300 s
  après son dernier reçu (une heure au plus tant qu'il reste `accepted`).

Toute autre écriture sous son identité reste une carte critique, avec sa raison : une autre opération
(un rôle, l'écriture de la VM elle-même, `listKeys`), une autre VM, hors de la fenêtre, aucun reçu, un
reçu qui n'est pas cru, la clé non épinglée, les reçus illisibles. `host_env.py --check` refuse une clé
que la watch ne lirait pas, et dit, sans refuser, le drapeau allumé avec la clé vide. **À mesurer au
banc** : si les écritures d'Azure Backup sur la VM et ses disques pendant le job se journalisent sous
l'identité du coffre (H4) ou sous l'appelant ; d'ici là, une écriture de la VM ou d'un disque sous
l'identité de l'exécuteur est critique.

### La paire du poste (TOT1e)

`make bench-restore` restaure sous **une paire à lui** (décision de Jonathan, 07/12), jamais celle de la
console : les rôles du restore de la console partent à l'allumage de TOT1 (plus bas), le restore du poste
reste. Son principal, `eregion-workstation-restore`, est déclaré dans
`infra/glorfindel-host/workstation_restore.tf` (éteint par défaut, `workstation_restore_enabled`) : **les
trois rôles du restore et `Reader`, à la portée la plus étroite** — Eregion Glorfindel Restore et `Reader`
sur le groupe du banc (et celui du coffre, s'il est distinct : `restore_vault_resource_group`), Restore
Neutralize sur chaque VM de `restore_vms`, Restore Staging sur le seul compte de transit. `Reader` : le
restore lit avant d'écrire (le coffre, la VM, ses disques), comme l'exécuteur. Jamais Response, Session
Drain, ni rien sur l'abonnement. Il vit dans l'état d'Imladris, où `azuread` est déjà verrouillé (aucun
fournisseur ajouté, le verrou inchangé) : `make imladris-down` le détruit, et une reconstruction en donne
un nouveau client id (l'étape 4 à refaire).

**Un certificat, jamais un secret** : un secret client vivrait dans l'état Terraform. La clé est tirée
sur le poste de l'opérateur, et n'en sort pas : jamais sur Imladris, jamais dans une image, jamais dans
le dépôt. Rien de ce qui part sur Imladris ne nomme la paire (`infra/glorfindel-host/`, le compose, les
`Dockerfile`, `host_env.py` : `tests/unit/test_restore_pair.py`).

**Le geste, à la main de Jonathan :**
1. **La clé, sur le poste** : `make bench-restore-key`. Elle écrit
   `~/eregion-secrets/workstation-restore/restore.pem` (la clé et son certificat, `0600`, le répertoire
   créé `0700`) et `cert.pem` (la partie publique seule), puis dit l'empreinte et la date d'expiration (un an).
   Un `restore.pem` déjà là n'est jamais écrasé. Un répertoire déjà là (`--dir`) garde ses droits : s'il
   n'est pas en `0700`, rien n'est tiré, la raison dite.
2. **La partie publique dans le Terraform** : `cp infra/glorfindel-host/workstation_restore.auto.tfvars.example
   infra/glorfindel-host/workstation_restore.auto.tfvars` (ignoré par git), puis `cert.pem` collé entier
   dans `workstation_restore_certificate` (une chaîne sur plusieurs lignes : `<<-EOT … EOT`). Sans lui, le
   plan s'arrête ; une clé privée collée par erreur, il la refuse.
3. **Le plan, relu, puis l'apply** : `make imladris-plan`. Il ne doit montrer que des créations :
   `azuread_application.workstation_restore[0]`, son principal, son certificat, deux attributions sur le
   groupe du banc (`workstation_restore_reader["bench"]`, `workstation_restore_restore["bench"]`, plus
   `["vault"]` si le coffre est ailleurs), `restore_neutralize["workstation/<vm>"]` par VM de
   `restore_vms`, `restore_staging["workstation"]` — aucune destruction, aucun autre rôle. Puis
   `make imladris-up`, sans `YES`.
4. **Les variables, dans le `.envrc` du poste** (jamais dans `host.env`) :
   `export EREGION_WORKSTATION_RESTORE_CLIENT_ID=<terraform -chdir=infra/glorfindel-host output -raw
   workstation_restore_client_id>` et `export
   EREGION_WORKSTATION_RESTORE_CERTIFICATE_PATH=$HOME/eregion-secrets/workstation-restore/restore.pem`
   (`.envrc.example`), avec `AZURE_TENANT_ID`, puis `direnv allow`. Et pour que la watch lise la
   neutralisation d'un restore du poste (REC1) : `terraform -chdir=infra/glorfindel-host output -raw
   workstation_restore_object_id` ajouté à `GLORFINDEL_RESTORE_PRINCIPALS` **dans le `.envrc`** : c'est
   de lui que `host_env.py` recopie la variable, et un `host.env` réécrit (`make imladris-env`, un Imladris
   reconstruit) la reprend de là — ajoutée dans `host.env` seul, elle s'y perdrait, et la neutralisation
   d'un restore du poste redeviendrait le geste d'un tiers. Sur un Imladris en place, `make imladris-env`
   refuse d'écraser `host.env` (le jeton de la console changerait) : `make imladris-env-restore-principals`
   (SUI5, #2164) n'écrit alors que la ligne `GLORFINDEL_RESTORE_PRINCIPALS`, depuis le `.envrc` chargé — la
   valeur que `make imladris-env` écrirait pour un `host.env` neuf, remplacée si elle y est, ajoutée sinon,
   toutes les autres lignes gardées à l'octet ; puis `host_env.py --check`. Les deux restent identiques.
   La cible ne change pas qui décide de la variable : l'opérateur, par son `.envrc` ; elle ne vérifie rien
   de plus que `make imladris-env` (le refus d'une ligne qui casserait `host.env`). Contrôle, sans afficher
   la valeur : `grep -c '^GLORFINDEL_RESTORE_PRINCIPALS=' infra/glorfindel-host/host.env` → 1. Puis
   `make imladris-push` et la watch recréée (`make imladris-ssh`, puis
   `cd eregion && docker compose up -d --no-deps watch`).
5. **La vérification, sans montrer la clé** : `make bench-restore-check`. Elle doit dire trois ✓ : les
   deux variables posées et le fichier à l'opérateur seul, hors du dépôt ; `Certificate <empreinte>, valid
   until <date>` — la même empreinte qu'Entra montre sous les certificats de l'application
   `eregion-workstation-restore` (le portail : l'application, « Certificats et secrets », colonne
   « Empreinte ») ; `The pair signs in to the tenant`. Elle ne dit jamais le client id,
   la clé ni le jeton. Ses droits, le restore les lit lui-même : l'essai à blanc de `make bench-restore`.

**Sans la paire, `make bench-restore` refuse** avant tout appel au cloud — c'est son premier garde, avant
même de lire l'état d'Imladris —, en nommant la variable qui manque (ou le fichier : absent, un lien,
un second nom de la clé — un lien dur —, lisible par d'autres, dans le dépôt, sans clé ou sans certificat), le geste et où écrire les variables.
La paire de la console, même posée, ne la remplace jamais. Le restore reçoit `AZURE_CLIENT_ID` et
`AZURE_CLIENT_CERTIFICATE_PATH`, tout `AZURE_CLIENT_SECRET` retiré de son environnement (azure-identity
préfère un secret posé au certificat), pour cette commande seulement ; `glorfindel restore` dit
« Identity: the workstation's restore pair ».

**Le renouveler** (un an, ou la clé perdue) : `restore.pem` et `cert.pem` retirés à la main, puis les
étapes 1, 2, 3 et 5 ; le client id ne change pas. **Le retirer** : `workstation_restore_enabled = false`,
le plan relu (des destructions seules), l'apply, puis les deux variables ôtées du `.envrc` et l'object id
de `GLORFINDEL_RESTORE_PRINCIPALS` (du `.envrc` et de `host.env`).

### Allumer le restore depuis un bouton (TOT1)

TOT1 sort **éteint** dans la 0.8.0 (décision de Jonathan, Q40) : sans `EREGION_RESTORE_QUEUE=1`, le
refus de FS1i ne bouge pas. L'allumer, ce sont les gestes de Jonathan, après la release, dans cet ordre :

**D'abord, pour garder le restore du poste : la paire du poste** (TOT1e, « La paire du poste (TOT1e) »,
plus haut), posée et vérifiée (`make bench-restore-check`) avant le retrait qui suit. `make bench-restore`
ne prend plus la paire de la console : sans la paire du poste, il refuse, qu'on retire les rôles de la
console ou non.

**Avant tout, bloquant (TOT1c) : retirer les rôles du restore de la console et du bot.** Tant qu'ils les
tiennent, une console ou un bot pris restaure directement sur Azure, sans demande ni code : le code ne
garde que le bouton. L'exécuteur, lui, tient les siens sous sa clé `executor` (`restore_executor.tf`),
qui ne dépend pas de ce geste.
- **Eregion Glorfindel Restore**, posé à la main : la liste par `az role assignment list --assignee
  <principal> --all -o table` (l'object id de la console, puis du bot), puis `az role assignment delete
  --ids <id>` pour chaque ligne de ce rôle (l'id : `-o json`, champ `id`) ;
- **Restore Neutralize** et **Restore Staging**, venus du Terraform d'Imladris : `restore_principals = {}`
  dans `infra/glorfindel-host/principals.auto.tfvars`, puis `make imladris-plan`, relu sans `YES` : il ne
  montre que la destruction des attributions `azurerm_role_assignment.restore_neutralize` et
  `restore_staging` de la console et du bot, jamais celles de l'exécuteur ; puis l'apply ; une ligne posée
  à la main ailleurs, par `az role assignment delete --ids <id>` ;
- la relecture : la même liste ne montre plus que `Reader` (et `Log Analytics Reader` pour la console).
  Dès lors, la console et le bot ne restaurent plus. **Le restore du poste reste** : `make
  bench-restore` restaure sous la paire du poste (TOT1e, décision de Jonathan du 07/12 : « une paire à
  lui »), que ce retrait ne touche pas — ses attributions sont sous la clé `workstation`, comme celles de
  l'exécuteur sous `executor`, et `restore_principals = {}` les laisse.

1. **La règle de l'hôte** : `make imladris-cd-install` depuis `main`, si `identity` ne l'a pas déjà posée —
   `/run/eregion-notoken-rules`, la preuve que lit `deploy.sh`.
2. **Le principal de l'exécuteur** : `infra/glorfindel-host/README.md`, « L'application de l'exécuteur de
   restore », étapes 1 à 4 (le plan relu, `make imladris-up`, la clé tirée sur Imladris dans le shell de
   `make imladris-ssh`, sa partie publique reposée, `make imladris-up` de nouveau).
3. **`host.env`** : `EREGION_RESTORE_QUEUE=1`, `EREGION_RESTORE_AZURE_CLIENT_ID` (`terraform output
   restore_executor_client_id`), `EREGION_RESTORE_AZURE_CLIENT_CERTIFICATE_PATH=/root/.eregion/restore-executor/restore.pem`,
   l'object id dans `GLORFINDEL_RESTORE_PRINCIPALS` ; `EREGION_RESTORE_WINDOW_DAYS` seulement si le coffre
   garde les points plus de 7 jours (la fenêtre du moment, TOT1d, plus haut ; vide : 7) ; puis `make imladris-push`. Le push ne fait que poser
   `.env` sur Imladris : aucun conteneur ne le relit seul. **Recréer la watch, la console et le bot** :
   `make imladris-ssh`, puis sur Imladris `cd eregion && docker compose --profile bot up -d watch war-room bot`
   (le geste de FS1d, plus haut : un `restart` ne relit pas `.env`, et sans `--profile bot` le bot n'est pas
   recréé). `make imladris-cd-retry` ne le fait pas : sur la release qui tourne déjà, le CD ne recrée rien.
   Dès lors, la console et le bot déposent une demande pour l'exécuteur ; jusqu'à l'étape 5, elle n'est
   prise par personne, et dite non prise.
4. **Le secret du code** : `make imladris-restore-code`, le QR scanné dans l'application, un code tapé
   pour le confirmer.
5. **L'exécuteur** : `make imladris-restore-start`. Il lit le drapeau dans le `.env` posé par le push
   (TOT1b, mesuré face à compose) : allumé seulement si la dernière ligne non commentée qui nomme le
   drapeau est `=1` sous une forme lue pareil par compose — `1`, `"1"` ou `'1'`, un `export` ou des
   blancs devant, un commentaire après ; toute autre ligne qui le nomme est refusée par
   `host_env.py --check` avant le push, et tenue éteinte. Il la lit plus large que compose, du côté
   sûr : le nom n'importe où sur la ligne, après la valeur entre guillemets d'une autre variable
   (`FOO="x" EREGION_RESTORE_QUEUE=0`, que compose lit comme le drapeau) comme dans une valeur ou un
   commentaire (`FOO=x EREGION_RESTORE_QUEUE=0`, que compose ignore). Sont ainsi refusées : `" 1"`,
   `1"`, `1#c`, une tabulation avant `#`, `KEY: 1`, `$X`, un caractère hors ASCII dans la valeur ou
   devant le nom. Écrire `EREGION_RESTORE_QUEUE=1`, ou `EREGION_RESTORE_QUEUE=` pour l'éteindre, seul
   sur sa ligne. Limite connue, antérieure à TOT1b : `--check` refuse un guillemet laissé ouvert au
   début de la valeur d'une ligne `KEY="…` ou `KEY='…`, mais il ne voit pas un guillemet ouvert par la
   forme `KEY: "…`, ni par une deuxième affectation après une valeur déjà fermée (`FOO="x" BAR="…`).
   Dans ces deux cas, une ligne `EREGION_RESTORE_QUEUE=1` à l'intérieur de la valeur est dite allumée
   par `deploy.sh`, alors que compose la prend pour une part de cette valeur de plusieurs lignes et ne
   pose pas le drapeau ; l'exécuteur, qui exige `1`, refuse alors de démarrer : ce n'est pas une
   brèche. Éteint, il
   arrête l'exécuteur au lieu de le démarrer, et le dit. Allumé, son journal dit `the second factor (TOT1): set`, et la ligne
   `to pin at the watch — EREGION_RESTORE_KEY=…`. Un déploiement le relance s'il tournait et que le
   drapeau est allumé ; drapeau éteint, il l'arrête.
6. **Sa clé chez la watch** : `make imladris-restore-key`, la ligne copiée dans `host.env` (elle remplace
   `EREGION_RESTORE_KEY=`), puis `make imladris-push` ; `--check` la juge. Puis **recréer la watch**, qui
   lit la clé à son démarrage : `make imladris-ssh`, puis `cd eregion && docker compose up -d --no-deps watch`
   (elle doit dire `Recreated`). Sans la clé, ou sans le répertoire des reçus monté chez elle
   (`runs/restore`, en lecture seule, `docker-compose.yml`), chaque écriture de l'exécuteur est une carte
   critique, sa raison dite.
7. **La preuve au banc** (0.9.x, #685 reste ouverte jusque-là) : depuis le téléphone, un restore par la
   carte d'isolement avec le bon nom et le bon code ; puis un nom faux, un code faux, un code rejoué,
   un moment après la proposition ou hors de la fenêtre (TOT1d), chacun refusé et dit ; ses écritures au journal d'activité écartées, aucune carte critique.

L'éteindre : `EREGION_RESTORE_QUEUE` vidé dans `host.env`, `make imladris-push`, puis
`make imladris-restore-start` — drapeau éteint, il **arrête** l'exécuteur et dit `the restore executor is
stopped: its flag is off` ; puis la watch, la console et le bot recréés comme à l'étape 3, pour qu'ils
relisent le drapeau : la console et le bot refusent de nouveau (FS1i). Un déploiement, ensuite, le laisse
arrêté. Aucune cible ne recrée ces trois services sans commande sur Imladris, ni n'arrête l'exécuteur
sous son nom (`make imladris-stop` n'arrête pas les services d'un profil) : à proposer (TOT1 r1).

### La configuration demandée par la file (CFG5, #1319)

`docs/design/configuration-console.md`, §3.3 et §4. **Le drapeau** : `EREGION_CONFIG_QUEUE=1` (« 1 »
seulement, éteint par défaut), avec la file d'actions allumée — son défaut depuis FSD1 ;
`EREGION_ACTION_QUEUE=0` les éteint toutes deux.

**Sans le drapeau** : le mode passe quand même par la file (FS1f, ci-dessous) — la console ne l'écrit
plus, le fichier est monté en lecture seule chez elle ; le reste du fichier s'applique à sa relecture,
rien n'est retenu. Une chose de plus, sans effet sur la
défense : la watch voit chaque changement du fichier qu'aucun écrivain n'a noté et le dit
(« glorfindel-config.yaml changed outside the console »), dans son journal et dans l'historique, auteur
`outside` ; la CLI (`glorfindel activate`, `glorfindel config migrate`) écrit sa ligne.

**Avec le drapeau** :
- la console ne touche plus le fichier : un changement de mode (la carte d'une VM, le défaut de la page
  Config) dépose une demande signée de sa clé (`runs/console/queue/`, genre `config_request`, domaine
  `eregion.config-request/1`), avec le condensé du fichier qu'elle a lu (`base`). La préparation (L6)
  passe d'abord, chez la console, comme avant ;
- la watch la juge à la dernière place de sa liste d'attente, après ce qui confine et ce qui lève :
  la signature et la fraîcheur de FS1, la `base` relue sous le verrou du fichier (changée :
  `config_changed`, la console relit), l'opération d'une liste fermée, sa classe calculée par la watch.
  **Jusqu'à CFG6, elle refuse tout relâchement autre que le mode** (`confirmation_missing`) : une
  exclusion, un `never_block` public ou large, un retrait de `never_block` attendent CFG6 ; ce qui
  resserre (retirer une exclusion, un hôte privé dans `never_block`) passe. Elle écrit le fichier, sa
  ligne d'historique, et le reçu dit `done` (appliqué) ou `refused` et son code ;
- **ce qui relâche est retenu jusqu'à confirmation, quel que soit l'écrivain** (décision du 26/11) : à
  son démarrage, chaque minute et après chaque demande, la watch compare le fichier à ce qu'elle applique
  (`runs/glorfindel/config/applied.json`). Ce qui resserre s'applique tout de suite ; ce qui relâche —
  un `sudoedit`, un push, la CLI — est retenu, objet par objet (l'entrée d'une VM, une exclusion, une
  adresse, le défaut, toute autre section entière — un backend ajouté compris : la watch ne le lit qu'une
  fois confirmé), l'ancienne valeur appliquée. Une demande de mode de la console applique son opération à la
  configuration appliquée, jamais l'entrée du fichier entière, et seulement si le fichier est encore celui que
  la watch vient d'écrire. Tout lecteur de la configuration qui passe par `load_glorfindel_config()` lit
  alors la configuration appliquée, jamais le fichier (un fichier refusé par la lecture stricte reste refusé,
  comme avant : G2) ;
- **confirmer sur l'hôte** : `glorfindel config held` liste ce qui est retenu, par unité (`entry:vm-a`,
  `exceptions:vm-a`, `never_block:203.0.113.9/32`, `key:assets.default_mode`, `section:monitoring_backends`) ;
  `glorfindel config confirm <unité> --reason "…"` confirme cette unité seule (sa ligne dans l'historique,
  liée au condensé du fichier, à celui de la configuration appliquée et à la retenue même de l'unité, une
  heure au plus, jamais datée dans le futur : elle ne sert qu'une fois — appliquée, elle meurt ; un
  resserrement ensuite, puis le fichier remis aux mêmes octets, est retenu de nouveau ; une seconde perte
  d'`applied.json` retient l'unité à neuf. Limite connue : un retour arrière d'`applied.json` vers la version
  confirmée la fait revivre dans l'heure ; seule l'identité de la watch écrit ce fichier, rien n'y est signé
  avant la file signée complète) ; la watch l'applique à son passage suivant, dans la minute. Sur Imladris, dans le
  conteneur de la watch : `docker exec -it eregion-watch glorfindel config held`. La confirmation depuis
  la console, son délai et son annonce sur Discord viennent avec CFG6 ;
- **`applied.json` perdu** une fois installé (effacé, illisible, ou que la watch ne peut plus écrire) : ni la
  watch ni aucun lecteur ne prend le fichier à sa place ; le défaut prudent s'applique (`human_only`, aucune
  exclusion), tout ce qui relâche est retenu — **toute section non classée aussi, les backends de surveillance
  compris : la watch reste aveugle à eux jusqu'à leur confirmation** —, et c'est dit. Un état que la watch ne
  peut plus écrire laisse le dernier écrit, et son passage le dit. Le marqueur de l'installation vit à côté
  du registre de la file (`~/.eregion/watch-queue/config-installed`), que seule la watch monte, et dans
  `runs/glorfindel/config/installed`, pour les lecteurs de la console et du bot ;
- une exclusion et `expected_sudo` sont relus par le RulePoller dès que la configuration appliquée
  change, sans redémarrage — **drapeau éteint aussi** : l'exclusion écrite à la main est reprise au passage
  suivant (une minute), plus seulement au redémarrage ; le `PostureChecker` aussi (EXC3, #1633 : les
  exclusions de la posture, son coffre de sauvegarde). La découverte (les backends, leurs intervalles) et la
  liaison des règles à leurs backends gardent la configuration du démarrage ;
- `glorfindel activate` dit « written, held until confirmed: glorfindel config confirm entry:<vm> --reason <why> ».

**Le geste d'urgence, drapeau allumé** : vers `human_only`, seule la demande par la console est immédiate
(la watch l'applique dès qu'elle la prend). Une édition à la main ou un geste de la CLI ne s'applique qu'au
passage suivant de la watch, une minute au plus. Le champ `confirm` d'une demande est signé mais jamais lu
en CFG5 : la confirmation depuis la console vient avec CFG6, avec son délai et son annonce.

**Le mode passe par la file dès qu'elle est allumée, drapeau ou non** (FS1f, #1600) : le mode d'une VM
et le défaut (`/api/activate`, `/api/autonomy`, `/api/autonomy/default`) sont toujours une demande signée
que la watch écrit ; la file éteinte (`EREGION_ACTION_QUEUE=0`), la console les refuse avec la raison de
FS1e (la CLI de la watch sur son hôte, `glorfindel activate`). Les réserves de préparation que l'opérateur
accepte voyagent dans la demande, et la watch les note (`readiness.json`), puis revérifie la VM elle-même :
la console n'écrit plus ni le fichier ni la préparation. Le drapeau ne décide plus que du reste de la
configuration (les exclusions, ce qui relâche, CFG6).

**Les montages, ceux de compose, quel que soit le drapeau** (`docker-compose.yml`, FS1f) : la watch monte
`glorfindel-config.yaml` en écriture (`EREGION_CONFIG_WATCH_MOUNT`, `rw` par défaut), la console en lecture
seule, sans variable depuis SEC-Ja (#1986) : `EREGION_CONFIG_CONSOLE_MOUNT` n'est plus lue, rien dans
l'environnement ne rend le fichier inscriptible chez elle. Le Makefile n'en pose aucun ; les deux variables
restent vides. Le bot monte `runs/glorfindel/config/` en lecture seule (le Makefile et
`deploy.sh` créent le répertoire avant compose). Une watch qui ne peut pas écrire le fichier le dit en
rouge à son démarrage et refuse chaque demande de mode ; une console qui le monte encore en écriture le
dit au sien.

**L'historique** : `runs/glorfindel/config/history.jsonl` (borné à 2 Mo, une génération gardée,
`history.1.jsonl`), écrit par la watch et par la CLI dans son conteneur ; `glorfindel config history
[--diff]`, et la section « Changes » de la page Config. Ses lecteurs lisent les deux générations ensemble
(1 Mo au plus depuis la fin, sans trou : `history.1.jsonl` lu seulement si `history.jsonl` l'a été en
entier), sans verrou et sans jamais créer le fichier : une lecture pendant une rotation est refaite, au plus
8 fois, puis dite (`config history` sort en erreur ; le compte des VM que la console a passées en
`human_only` dans la fenêtre le dit dans le `loud` du reçu, sans jamais faire échouer la demande ; la page
Config parmi ses avertissements, en texte fixe, jamais le chemin du journal), jamais un historique vide en
silence (HST2). Chaque ligne : l'auteur (la session de la console,
`cli`, `outside`, `watch`), l'opération et ses arguments (ce qui fait foi), l'entrée visée avant, la
classe, les condensés, le diff (montré, jamais appliqué), les backends retirés (classés « relax »).
L'auteur d'une demande de la file est le service que la watch a vérifié, jamais ce que la demande dit
d'elle-même. Cinq VM ou plus passées en `human_only` par la console en dix minutes : dit fort dans le reçu
(`loud`), pas dans la ligne, écrite avant ce compte.

**Le geste de Jonathan, pour allumer sur Imladris** (rien ne presse : CFG5 hérite du statut de prérequis
de FS1f avant toute VM hors du banc) : la file d'actions allumée d'abord (« La mesure au banc (FS1c) »,
ci-dessus), puis dans `host.env`, d'un seul push, les deux montages laissés vides (FS1f) :

```
EREGION_CONFIG_QUEUE=1
EREGION_CONFIG_WATCH_MOUNT=
EREGION_CONFIG_CONSOLE_MOUNT=
```

`host_env.py --check` refuse le drapeau sans la file d'actions, et un montage posé à autre chose que son
défaut (`rw` pour la watch, `ro` pour la console) : un `host.env` d'avant FS1f qui garde
`EREGION_CONFIG_WATCH_MOUNT=ro` ou `EREGION_CONFIG_CONSOLE_MOUNT=rw` est refusé, les lignes à vider (la
seconde ne change plus rien au montage depuis SEC-Ja : son refus dit qu'elle est à vider). Puis
`make imladris-push` ; au démarrage, la watch dit « Configuration:
asked through the signed queue… », la console « configuration: asked through the signed queue, written by
the watch ». Le mesurer au banc : un mode changé depuis la carte d'une VM (le reçu `done`, la ligne dans
« Changes »), une édition à la main qui relâche (retenue, `glorfindel config held`), sa confirmation.

---

## Configuration — `glorfindel-config.yaml` lue strictement (A3, 27/10)

Le fichier est lu clé par clé : une clé que rien ne lit, une valeur du mauvais type, `"false"` entre
guillemets **refusent le fichier** (`ConfigError`), avec tous les problèmes à la fois, chacun à son
chemin (`isolation.quarantaine_nsg : clé inconnue … vouliez-vous dire « quarantine_nsg » ?`,
`exceptions[0].exclude_all : "false" est un texte entre guillemets, pas un booléen — écrire false sans
guillemets`, `autonomy.allow_destructive : une liste est attendue, pas "vm-*" — écrire [vm-*]`). Avant,
ces fautes passaient en silence : la clé mal écrite laissait son défaut (la quarantaine restait
allumée), `exclude_all: "false"` sortait la VM de toutes les règles (un texte non vide est vrai),
`allow_destructive: "vm-*"` devenait les motifs `v`, `m`, `-` et `*`.

- Clés connues : `monitoring_backends` (`name`, `type`, `workspace_id`, `endpoint`, `discovery` :
  `enabled`, `interval_s` ; un nom réservé, `dir_tenant`, fait un backend dédié, lu par les seules règles
  qui le nomment — TEN3, « Le workspace dédié » ci-dessous), `action_backends` (`name`, `type`, `vault_name`, `resource_group`,
  `restore_staging_storage`), `exceptions` (`asset_pattern`, `exclude_all`, `exclude_rules`, `reason`),
  `assets` (PRI2a : `default_mode`, `allow_destructive`, `list` : `match`, `mode`, `priority`, `reason` —
  ci-dessous) ou, l'ancien format lu jusqu'à la 1.0, `autonomy` (`default`, `assets` : `match`, `mode`,
  `critical` ; `allow_destructive`), `isolation`
  (`quarantine_nsg`, `quarantine_rg`, `forensic_sources`, `forensic_ports`), `never_block`
  (SEC2, ci-dessous), `expected_sudo` (`admins` : `match`, `accounts`, `origins` ; `sensitive_commands` —
  ADM1, ci-dessous), `networks` (SEC2b : un nom → une liste de plages, ou `{vnet: …}`, ou
  `{subnet: …}` — ci-dessous), `network_zones` (`exposed` — SEC2c, ci-dessous).
- Types : textes entre guillemets ou non, booléens `true` / `false` sans guillemets, listes pour
  `exclude_rules`, `allow_destructive`, `forensic_sources`, `assets` et les sections de backends ;
  `interval_s` un nombre de secondes positif ; `forensic_ports` un port ou une liste (inchangé). Une
  section vide (tous ses éléments en commentaire) vaut une liste vide.
- Valeurs de `type` : celles que quelque chose lit — `monitoring_backends` : `azure_monitor`, `prometheus` ; `action_backends` : `azure_backup_vault`. `type: azure_monitr` est refusé, avec celle qu'il rappelle (un backend que rien ne lisait : ni découverte, ni règle liée). Un nouveau type s'ajoute dans `glorfindel/config.py` (`_MONITORING_TYPES`, `_ACTION_TYPES`).
- Effets du refus : la watch **ne démarre pas** (code 2, le message en rouge) ; l'isolation est refusée
  avant toute écriture et la préparation dit `config_unreadable` (comme un YAML illisible, S1) ; la
  réaffirmation passe en alertes seules.
- Noms de VM (AUC, #447) : `autonomy.assets[].match`, `exceptions[].asset_pattern` et
  `expected_sudo.admins[].match` se comparent au nom de la VM **sans la casse**, comme Azure
  (`VM-PROD-DB` nomme `vm-prod-db`) ; deux entrées d'`autonomy.assets` à égalité qui ne
  s'accordent pas donnent le mode le plus prudent. Les comptes d'`expected_sudo` gardent leur
  casse (un compte Linux la distingue). Une entrée écrite avec la casse de sa VM se lit comme
  avant ; **une entrée écrite avec une autre casse, sans effet jusqu'ici, prend effet dans les
  deux sens** : `human_only` tient enfin la VM, mais `non_disruptive` la rend autonome (après la
  préparation) et une exception la retire de la surveillance (`vm-?: non_disruptive` sous un
  défaut `human_only` rend `VM-A` autonome). Les noms sont ceux qu'Azure rend (la fin du
  `resource_id` d'ARM, avec la casse de la création ; le `Computer` du Heartbeat pour les
  exceptions) : relire `exceptions` et `autonomy.assets` face à eux avant de mettre Imladris à jour.
- **`exceptions[].reason`** (CFG2, #1128) : facultative, pourquoi la VM est mise à part, une ligne
  de texte d'au plus 200 caractères (un nombre, une liste, un saut de ligne refusent le fichier). Elle
  est dite sur la carte de la VM, dans sa ligne d'audit et sur l'Overview. **Une clé nouvelle :
  une version d'avant CFG2 refuse le fichier** qui la porte (clé inconnue, A3) — ne l'écrire qu'une
  fois la version qui la lit déployée. Une exclusion ne retire la VM que des règles appliquées à
  toutes les VM découvertes (`auto_apply`) : une règle écrite pour elle (`assets: [<resource_id>]`)
  la surveille encore, et la carte le dit. Elle prend effet sans redémarrage, au passage suivant de
  la watch (chaque minute, CFG5 : le `RulePoller` reprend la configuration appliquée), les contrôles
  de posture avec elle (EXC3, #1633 : le `PostureChecker` la reprend aussi) ; drapeau `EREGION_CONFIG_QUEUE=1` allumé, une exclusion ajoutée
  relâche et reste retenue jusqu'à sa confirmation (`glorfindel config held`). Ce que l'exclusion
  retire, et ce qui surveille encore la VM, se dit pareil partout (EXC2, #1626) : la bande et
  l'infobulle de sa carte, l'Overview, GUARDRAILS, la vue « Relaxed », sa ligne d'audit.
- **La vue « Relaxed »** (CFG3, #1139 ; `/config`, section « Relaxed ») : tout ce que le fichier relâche
  (exclusions, modes hardis, latents compris, `never_block` du client, administrateurs attendus, accès
  d'enquête, zones exposées, origines attendues — CFG3c, #1154 : « in force » ou « without effect » selon
  l'interrupteur `GLORFINDEL_LATERAL` de la watch —, réseaux nommés qu'elles citent, et — CFG3b, #1148 — un
  backend dont la découverte est coupée, `discovery.enabled: false`), avec la raison quand l'entrée en a une et ce
  qu'un motif désigne aujourd'hui. La watch la calcule, à son démarrage puis chaque minute, dans
  `runs/glorfindel/config/relaxed.json` ; la console la lit seulement. Un fichier refusé, une découverte
  illisible ou une vue vieille de plus de 5 minutes sont dits.
- **L'écriture du mode** (la console, `glorfindel activate`) passe par l'aller-retour de CFG4 (#1129,
  `glorfindel/config_edit.py`) : les commentaires du fichier et toutes les autres entrées restent à
  l'octet. Un fichier refusé par la lecture stricte n'est plus réécrit : le changement de mode est refusé,
  avec le problème, jusqu'à ce que le fichier soit corrigé à la main. Une VM se nomme exactement : un motif
  (`vm-*`) s'écrit à la main.
- Le fichier d'exemple (`glorfindel-config.yaml.example`) et le fragment de Celebrimbor
  (`make celebrimbor-output`) passent la lecture stricte (`tests/unit/test_config.py`).
- **La section `assets:`, le mode et la priorité de chaque VM** (PRI2a, #1219 ; la conception :
  [`design/classification.md`](design/classification.md)). Elle remplace `autonomy:` :
  ```yaml
  assets:
    default_mode: human_only      # l'ancien autonomy.default
    allow_destructive: []         # l'ancien autonomy.allow_destructive
    list:                         # l'ancien autonomy.assets
      - match: vm-db-prod
        mode: non_disruptive      # facultatif
        priority: essential       # facultative : essential, standard (le défaut), quiet
        reason: the ERP database  # facultative, une ligne
      - match: "vm-dev-*"
        priority: quiet           # classée sans mode : son mode reste celui des autres entrées, puis du défaut
  ```
  - **La priorité règle le coût et l'ordre, jamais la détection ni la remédiation** : `essential` garde à
    ses graves la réserve du budget du modèle (ci-dessous, « Le budget du modèle dans la watch ») ;
    `quiet` n'est qu'une étiquette (le budget et le rang de `standard`) ; aucune règle, aucune carte, aucun
    mode, aucune garde ne la lit (une garde de structure le tient, `tests/unit/test_priority_boundary.py`).
  - **Chaque champ se résout seul** : l'entrée exacte, puis le motif le plus long, parmi les seules entrées
    qui le portent ; à égalité, le mode le plus prudent, le niveau le plus haut. Une entrée sans mode ne
    change jamais le mode d'une VM ; `vm-erp-qa: quiet` sous `vm-erp-*: essential` rend `vm-erp-qa` quiet.
  - **Refusés** (A3, le fichier entier) : une entrée qui ne dit ni mode ni priorité, le même `match` deux
    fois (sans la casse), une priorité inconnue (`critical`, une faute), toute autre clé, et **les deux
    formats dans un même fichier**.
  - **L'ancien format** (`autonomy:`, `critical: true` lu comme `priority: essential`) reste lu jusqu'à la
    1.0, dans le même modèle : rien ne change pour une VM. Une note le dit au démarrage de la watch et dans
    `/api/config` (`assets_format`, `assets_notes`) : « autonomy: is the former format of assets: — migrate
    it (glorfindel config migrate) ».
  - **`glorfindel config migrate`** écrit le nouveau format, à valeurs égales, par l'écriture de CFG4
    (l'aller-retour, sous le verrou) : il montre le changement, ses notes (les doublons fusionnés en une
    entrée, le mode le plus prudent, la priorité la plus haute ; chaque `critical: true`), sa classe —
    neutre, sinon rien n'est écrit —, puis demande avant d'écrire (`--yes` : sans demander). Les commentaires
    à l'intérieur de l'ancienne section ne sont pas repris (il le dit) ; les autres restent à l'octet.
  - **Les écrivains gardent le format du fichier** : le sélecteur de mode de la console, le défaut, la CLI
    écrivent dans `assets.list` un fichier au nouveau format, dans `autonomy.assets` un fichier à l'ancien.
    Aucun ne migre en silence. Une limite : retirer le mode d'une entrée sans priorité la retire entière,
    sa `reason` avec elle, et l'inverse la réécrit sans sa raison (l'historique de CFG5 la gardera).
  - **Carte « Essential priority lost outside the queue » (PRI2c)** : ouvrir les cartes de la watch
    depuis le nœud Glorfindel, ou le fil `the watch` dans Discord. Vérifier le nom ou motif et les deux
    niveaux dans `glorfindel-config.yaml`. Si la baisse était involontaire, rétablir `essential` et
    vérifier la prochaine lecture. Si CFG5 a retenu la descente, `glorfindel config held` indique l’élément
    à examiner avant de le confirmer. Un accusé de lecture ferme la carte.
  - **Imladris : le push lit les deux formats, et écrit celui que lit la release d'Imladris** (PRI2b,
    #1225 ; `infra/glorfindel-host/README.md`, « Un `make imladris-push` garde le mode de chaque VM ») :
    - **la garde de version** : le push lit, par la connexion ssh qu'il ouvre déjà, le label
      `org.opencontainers.image.version` de chaque conteneur qui monte la config (celui que lit le CD).
      Tous à `v0.6.10` (la release de PRI2a et PRI2b) ou après : il écrit `assets:` ; une release d'avant,
      ou qui ne se lit pas (la watch retirée — un conteneur arrêté garde son label —, un commit déployé à
      la main, aucun label) : l'ancien format, converti comme `glorfindel config migrate --to autonomy`, et
      c'est dit. Un Imladris en `assets:` y garde ses niveaux, jamais ses modes, chaque `essential` dit.
      Un conteneur resté d'une vieille release (un `eregion-restore` jamais recréé) fait écrire l'ancien
      format jusqu'à son retrait, et le rapport le nomme. `HUMAN_ONLY=1` n'est jamais bloqué par cette
      lecture, ni par une section du poste refusée ; un fichier du poste illisible l'arrête ;
    - **la migration d'Imladris se fait au push** : un Imladris encore en `autonomy:`, poussé vers une
      release qui lit `assets:`, reçoit `assets:` à valeurs égales (chaque mode gardé, chaque
      `critical: true` en `priority: essential`), et le rapport le dit (« Imladris: autonomy: migrated to
      assets: »). Jamais par `glorfindel config migrate` dans le conteneur, qui monte la config en
      lecture seule (`docker-compose.yml`, `:ro`) et refuse d'écrire ;
    - **un fichier du poste, à l'un ou l'autre format**, est lu comme la watch le lit ; un fichier que
      la watch refuserait (les deux formats ensemble, une priorité inconnue, un `match` deux fois…)
      n'est **jamais poussé** : le push s'arrête, et le dit ; absent, vide ou illisible, non plus, sous
      `HUMAN_ONLY=1` aussi ;
    - **jamais un niveau plus bas** : chaque niveau d'Imladris est gardé ; une priorité du poste qui
      baisserait celui qu'Imladris donne à un nom ou à un motif n'est pas poussée (« lowers vm-erp-qa
      on Imladris: not pushed »), ni un `quiet` du poste, ni un motif du poste en `standard`. Une
      descente se fait sur Imladris.
  - **`quiet` sur Imladris** : `quiet` n'existe qu'au format `assets:`. Le push ne le porte pas du poste
    (il garde ceux d'Imladris), et la console n'écrit pas la priorité avant la file signée (CFG5) :
    Jonathan le pose **à la main sur l'hôte**, dans `eregion/glorfindel-config.yaml`, puis relance la
    watch — un geste sur Imladris, comme tout geste là-bas. Chaque push suivant le garde. **Les
    préalables, et ce qui arrive sinon** :
    - **la release PRI2a + PRI2b déployée sur Imladris** (`v0.6.10` ou après) : une release d'avant ne
      connaît pas `assets:`, une section inconnue — le fichier entier est refusé, toutes les VM passent
      en `human_only` (G2) ;
    - **le poste à jour (PRI2b)** : le push d'avant PRI2b, face à un Imladris en `assets:` et un poste à
      l'ancien format, ne voit aucune `autonomy` sur Imladris : la section `assets:` d'Imladris est
      effacée, ses modes retombent à `human_only`, ses `essential` sont perdus, et le rapport du push
      n'en dit rien. Pousser depuis un poste d'avant PRI2b vers un Imladris migré, jamais ;
    - **le fichier de l'hôte migré d'abord**, par un premier `make imladris-push` une fois la release
      déployée : il dit « Imladris: autonomy: migrated to assets: ». Ensuite, `quiet` s'ajoute à
      `assets.list` à la main, puis la watch est relancée.
  - **Le retour arrière d'un Imladris déjà migré, vers une release d'avant PRI2a** : elle refuse
    `assets:` (une section inconnue), et le préflight du CD avec elle — le retour arrière est refusé tant
    que la section est là, et le CD le dit. **Où et comment** : depuis le poste, **par le push, avant le
    retour arrière**, pendant qu'Imladris tourne encore la release qui lit `assets:` :
    ```bash
    make imladris-push IMLADRIS_CONFIG_FORMAT=autonomy   # l'ancien format, quoi que tourne Imladris ; sur la
                                                         # ligne de commande seulement (refusé de l'environnement)
    make imladris-cd-rollback TAG=v0.6.9        # ou make imladris-start REF=… : le retour arrière
    ```
    Le push lit `assets:` d'Imladris et l'écrit à l'ancien format, par la conversion de
    `glorfindel config migrate --to autonomy` (`host_config.py`, `to_autonomy`, tenue égale par
    `tests/unit/test_host_config_assets.py`) : `essential` devient `critical: true` ; une entrée
    `essential` sans mode reçoit le mode que la VM a déjà, `human_only` pour un motif (jamais un mode plus
    hardi) ; `quiet`, `standard` et `reason` n'ont pas d'équivalent : retirés, et dits, nom par nom. La
    release qui lit `assets:` lit aussi l'ancien format : rien ne change pour ses VM, que leur niveau
    `quiet` (devenu `standard`). Jamais à la main dans le conteneur (la config y est montée en lecture
    seule) ; sur le poste, `glorfindel config migrate --to autonomy` fait la même conversion d'un fichier
    local. `IMLADRIS_CONFIG_FORMAT` ne connaît que `autonomy` : `IMLADRIS_CONFIG_FORMAT=assets` ne force jamais `assets:`
    vers une release qui le refuserait.
  - **La classe d'un changement** (CFG4) se calcule sur le modèle lu, nom par nom : monter resserre,
    descendre relâche (`standard` → `quiet` aussi, par prudence) ; un motif qui porte une priorité changé
    de texte relâche (sans la découverte, une VM qu'aucun texte ne nomme peut descendre) ; une entrée
    `essential` de moins relâche (la réserve se compte par entrée) ; `allow_destructive` changé relâche.
    La migration, à valeurs égales, est neutre. Jusqu'à CFG5, une descente faite à la main s'applique à
    la relecture, comme toute édition à la main.
- **`never_block`** (SEC2, 28/10) : une liste d'adresses ou de préfixes CIDR que Glorfindel ne
  bloque **jamais**, quelle que soit la règle ou le modèle — en plus de ceux livrés
  (`glorfindel/response/policy.py`, `NEVER_BLOCK_SHIPPED` : 168.63.129.16 et 169.254.169.254 de la
  plateforme Azure, 10/8, 172.16/12, 192.168/16, 100.64/10, fc00::/7, le bouclage ; `::ffff:a.b.c.d`
  est lue comme son IPv4). Y mettre la sortie du bureau, un scanner, une sonde de supervision.
  **Une adresse privée n'est donc jamais bloquée** : un mouvement latéral depuis une autre VM du
  réseau ne se répond pas par un blocage d'IP, mais par l'isolation de la VM source. Un blocage d'une de ces adresses est retenu par `decide`
  (carte `protected_address`) et refusé par le connecteur, Azure comme AWS, quel que soit le chemin
  (décision de l'agent, approbation d'une carte dans la console et
  son extension au sous-réseau, réaffirmation) ; une liste illisible refuse tout
  blocage. Chaque entrée est validée (adresse ou préfixe ; `/0` refusé : couper les blocages se fait
  par le mode d'autonomie) ; depuis SEC2b, une entrée peut être le **nom** d'un réseau de `networks`
  (ci-dessous). Absente : la liste livrée seule. **Clé nouvelle** : une config qui la
  porte est refusée par une version antérieure (lecture stricte) — la poser sur Imladris après la mise à
  jour.
- **Le réseau du client, jamais bloqué** (SEC2b, #1089 ; `docs/glorfindel.md`, « Le réseau du client ») :
  la découverte de la watch lit, en lecture seule, toutes les 10 min, les espaces d'adresses des VNet
  et de leurs sous-réseaux, et les IP publiques du client (cartes réseau, passerelles NAT, frontaux
  d'équilibreur, préfixes publics, IP non associées), sur l'abonnement de la watch — ce que son rôle
  **Reader** y voit : `Microsoft.Network/virtualNetworks/read`, `publicIPAddresses/read`,
  `publicIPPrefixes/read`, `loadBalancers/read`, et (ISO15, #1709) les sites du client que
  l'abonnement déclare — `localNetworkGateways/read` (par groupe : ceux que nomme la liste des ressources de
  l'abonnement filtrée sur leur type, `resources/read`, ISO15c, et ceux que tiennent les autres listes), `vpnSites/read`, `expressRouteCircuits/read` (les préfixes publics d'un peering Microsoft ;
  jamais les routes apprises par BGP) —, qu'il porte déjà ; aucun droit nouveau (`docs/azure.md`, « Les
  sites du client, lus avant un blocage »). Un réseau que seul BGP annonce, ou un site d'un autre
  abonnement : le déclarer dans `never_block` ou un réseau nommé. Une adresse
  de ce réseau n'est **jamais bloquée**. Gardé dans `runs/glorfindel/network/client_network.json`, que la watch seule écrit (la console et le bot le lisent en lecture seule ; jamais dans `~/.glorfindel`, qu'ils écrivent). **Une liste
  non fiable** — jamais lue, illisible (pas du JSON, ou un JSON d'une autre forme : une liste qui n'en est pas une, ISO9b), une lecture partielle (une liste refusée : elle garde la valeur
  de la lecture d'avant, avec son heure) ou en échec, une liste qu'on ne peut pas écrire, une heure de
  lecture à plus d'une minute dans le futur, ou plus
  vieille d'**une heure** (`client_network.MAX_AGE_S`, six lectures manquées) — n'est jamais lue
  comme vide : les blocages hors Internet restent refusés (plages privées livrées, `never_block`, ce
  qu'une lecture plus ancienne listait), mais une adresse ni privée ni connue du client reste
  bloquable ; c'est dit fort (bannière de la watch, carte « réseau du client non fiable » sur la console
  et Discord, raison de chaque carte qui retient un blocage). Un Reader posé sous l'abonnement (sur
  quelques groupes) ne voit pas les autres : Azure les tait dans la liste, sans erreur.
- **`networks`** (SEC2b, #1089 ; décisions 5 et 9 du 23/11) : des réseaux nommés, déclarés une fois,
  cités par leur **nom** dans `never_block` et dans `expected_sudo.admins[].origins` ; un CIDR écrit
  directement y reste accepté. Une entrée est une liste de plages, ou **un objet du client par son nom
  exact** — `{subnet: "<vnet>/<sous-réseau>"}` ou `{vnet: "<nom>"}` —, dont la découverte lit la plage
  dans Azure (la zone suit l'objet). Tout réseau nommé compte dans le réseau du client (jamais bloqué),
  cité ou non.

  ```yaml
  networks:
    bureau: [198.51.100.0/28]                   # la sortie du bureau
    bastion: [203.0.113.0/27]
    dmz: {subnet: "vnet-hub/snet-dmz"}          # lu dans Azure, par son nom exact
    partenaire: {vnet: "vnet-partenaire"}
  never_block: [bureau, partenaire, 192.0.2.10]
  expected_sudo:
    admins:
      - match: "vm-web-*"
        accounts: [ops]
        origins: [bastion]
  ```

  Lu strictement (A3) : un nom cité mais non déclaré **refuse le fichier** ; un nom déclaré cité par
  aucune clé est **signalé** au démarrage, sans refus ; une plage avec des bits d'hôte
  (`198.51.100.7/24`), `/0` ou une liste vide refusent le fichier ; un objet s'écrit en entier — un
  motif (`*`, `?`, `[`) est refusé : un VNet créé plus tard n'élargit jamais un nom en silence. Un objet
  introuvable à la découverte, ou deux VNet du même nom dans l'abonnement (aucun nom exact), comptent
  comme une liste non fiable (décision 4) ; une origine attendue n'est lue que d'une liste fraîche et
  entière (sinon le shell root reste une carte). Au démarrage, la watch dit chaque nom, ce qu'il contient
  et où il sert, les chevauchements entre couches (dits, jamais refusés : la plus prudente l'emporte), et
  l'état de la liste ; tout changement de ce qu'un objet désigne fait une carte « réseau nommé modifié »
  (console, Discord). `network_zones.exposed` se lit depuis SEC2c (ci-dessous) ;
  `network_zones.expected_origins` se lit depuis SEC2d (ci-dessous, en vigueur avec son interrupteur). **Clé nouvelle** : une version
  antérieure refuse la config qui la porte — la poser sur Imladris après la mise à jour, comme
  `never_block` (ci-dessous, « Déclarer ses réseaux nommés sur Imladris »).
  Depuis SEC2c, la découverte lit aussi les **cartes réseau** (`networkInterfaces.listAll`, que le
  Reader porte déjà : la VM de chaque carte, ses adresses, si elle transfère les paquets) — pour la
  zone exposée.
- **`network_zones.exposed`** (SEC2c, #1107 ; décisions 6, 7 et 8 du 23/11 ; `docs/glorfindel.md`,
  « La zone exposée ») : une DMZ, la plage d'un partenaire — là où **le blocage d'un seul hôte
  redevient possible**, seul si le mode de la VM attaquée le permet (le même que pour une adresse
  d'Internet : `human_only` ne bloque jamais seul, une carte ; `non_disruptive` bloque), par une
  approbation ou par la CLI sinon. Une liste de plages, ou de noms de `networks` :

  ```yaml
  networks:
    dmz: {subnet: "vnet-hub/snet-dmz"}         # lu dans Azure, par son nom exact
  network_zones:
    exposed: [dmz, 198.51.100.0/26]            # la DMZ, la plage d'un partenaire
  ```

  - **Un seul hôte, sur une preuve, dit par le code** (jamais par le modèle, jamais par une ligne de
    journal) :
    - **une adresse d'un VNet du client** n'est un seul hôte que si une carte réseau que la découverte
      lit la tient, dans un sous-réseau lu qu'Azure ne réserve pas à un service. Sont donc gardés : les
      sous-réseaux `GatewaySubnet`, `AzureFirewallSubnet`, `AzureFirewallManagementSubnet`,
      `AzureBastionSubnet`, `RouteServerSubnet` en entier ; toute adresse qu'aucune carte connue ne
      tient — les adresses privées d'Azure Firewall, de Bastion, d'une passerelle VPN, le frontal privé
      d'une Application Gateway (qui ne sont les cartes d'aucune liste `networkInterfaces`), les
      instances d'un groupe identique de VM (VMSS uniforme, probablement hors de cette liste : à mesurer
      au banc) ; une adresse hors de tout sous-réseau lu ;
    - **une IP publique du client** n'est un seul hôte que si c'est celle d'une carte réseau connue ;
      jamais celle d'une passerelle NAT, d'un frontal d'équilibreur, d'une passerelle (VPN, applicative,
      bastion, pare-feu), une IP que rien ne tient, une adresse d'un préfixe public ;
    - jamais une **appliance** (une VM dont une carte transfère les paquets, `enable_ip_forwarding`,
      comme la lit déjà l'attribution des lignes, SEC-A4), une adresse que deux VM tiennent, une adresse
      qu'Azure réserve dans un sous-réseau lu (les quatre premières, la dernière), ni l'adresse de réseau
      ou de diffusion de la zone ;
    - **une adresse hors de tout VNet et de toute IP publique du client** (l'hôte d'un partenaire) est
      un seul hôte.

    Sinon, et tant que la liste du réseau du client n'est pas fiable (décision 4), l'adresse reste le
    réseau du client : une carte pour un humain, le connecteur la refuse. Les frontaux privés des
    Application Gateway ne sont pas lus par leur nom (aucune liste de plus) : ils sont gardés parce
    qu'aucune carte ne les tient, et la carte le dit ainsi (« aucune carte réseau connue »).
  - **Jugée deux fois, jamais sans échéance** : le connecteur Azure juge l'adresse (`blockable_ip`),
    puis la juge de nouveau pour écrire l'échéance (`exposed_zone.mark`). Si ce second jugement échoue
    (la config, la liste) ou retient l'adresse (la liste dégradée entre les deux), le blocage est
    refusé avant toute écriture — jamais écrit comme un blocage d'Internet ; une config qui devient
    illisible entre les deux jugements (une édition à la main en cours) refuse donc le blocage, et la
    carte le dit (« sa zone ne se juge plus au moment de l'écrire ») : la détection suivante le reprend.
  - **Étroite** : une plage plus large que **/16** en IPv4 ou **/48** en IPv6 refuse le fichier
    (`config_zones.EXPOSED_CEILING`) ; la plateforme Azure (168.63.129.16, le lien local de l'IMDS),
    le bouclage, la multidiffusion, les plages réservées et une IPv4 écrite en IPv6 aussi. Le plafond
    vaut pour un réseau nommé en plages ; la plage d'un objet que la découverte lit plus large est
    écartée de la zone (elle reste le réseau du client) et dite au démarrage.
  - **L'ordre** (décision 8) : la plateforme et le bouclage, `never_block`, les origines attendues
    (SEC2d, interrupteur allumé), la zone exposée, le reste du réseau du client, Internet. Une adresse de la zone dans
    `never_block` n'est jamais bloquée ; un chevauchement est dit au démarrage, jamais refusé.
  - **L'échéance** (décision 7) : un blocage pris dans la zone expire au bout de **24 h**, levé seul par
    la watch, ou **dès que l'adresse passe à une autre VM** (la découverte le voit, toutes les 10 min,
    d'une liste fraîche) ; dit par une carte « blocage de la zone exposée levé seul » (console,
    Discord). L'échéance est écrite dans l'entrée du blocage (`~/.glorfindel/blocks/`, `exposed`) : elle
    survit au redémarrage de la watch, et une réécriture du blocage (la réaffirmation) ne la repousse
    pas. Une levée qui échoue garde le blocage, fait une carte (« levée … en échec », repliée tant
    qu'elle dure) et est retentée à chaque passe, environ chaque minute ; un nouveau blocage écrit en
    entier sur cette entrée est un nouvel épisode, avec sa propre échéance. L'entrée est relue et rejugée
    sous le verrou de la VM avant la levée : un blocage levé par un humain puis repris entre-temps garde
    ses 24 h. Les blocages d'Internet ne changent pas.
  - **Voir ce qui expire** : `glorfindel list` (sur Imladris : `make imladris-ssh`, puis
    `cd eregion && docker compose exec watch glorfindel list`) — chaque blocage de la zone porte
    « · zone exposée <plage>, levé seul le <date> UTC (dans N h) ».
  - **Dans ce temps 1, la règle livrée filtre encore les plages privées** (décision 6) : une DMZ en
    plage privée n'a le blocage seul qu'avec le temps 2 (SEC2d, 0.7, `GLORFINDEL_LATERAL=on`, ci-dessous) ;
    d'ici là, la zone sert aux gestes humains (une approbation, la CLI), aux règles du client et aux plages
    non privées. La watch le dit
    au démarrage, avec chaque zone, ce qu'elle contient (ce qui n'est pas un seul hôte, gardé protégé)
    et où elle sert.
  - **AWS** : la zone ne joue pas (aucune découverte des VPC ne dit un seul hôte) — une adresse de la
    zone y est jugée par les couches d'après, comme avant SEC2c.
  - **Clé nouvelle** : une version antérieure refuse la config qui la porte — la poser sur Imladris après
    la mise à jour (« Déclarer ses réseaux nommés sur Imladris », mêmes étapes).
- **`network_zones.expected_origins`** (SEC2d, #1147 ; décisions 1, 5 et 8 du 23/11 ; du 24/11 pour le
  public) : les origines, **toujours dans le réseau du client**, d'où une force brute SSH est attendue — un
  scanner interne, un bastion, une supervision dans un VNet. **Sans effet tant que l'interrupteur `GLORFINDEL_LATERAL` est éteint** (le défaut, jusqu'à
  la 0.7) : la clé est lue, vérifiée et dite au démarrage (« sans effet tant que l'interrupteur … est
  éteint »). Allumé, une détection de `ssh-brute-force` (elle seule, jamais une autre règle, même une
  qui rend `SourceIP`) dont la source en vient est écartée par le RulePoller avant tout signal, dite dans
  le journal de la watch et comptée (le statut de la règle, `expected_origins` ; la console, « N expected »
  sur la ligne de la règle) ; l'adresse n'est jamais bloquée, dans aucun processus : elle est du réseau du
  client.

  ```yaml
  networks:
    scanner: [10.1.2.0/28]
    ops: {subnet: "vnet-hub/snet-ops"}
  network_zones:
    expected_origins: [scanner, ops]
  ```

  - **Jamais Internet** (décision de Jonathan du 24/11) : une plage écrite (directement ou par un réseau
    nommé en plages) doit tenir dans les plages privées livrées (10/8, 172.16/12, 192.168/16, 100.64/10,
    fc00::/7) — une plage publique refuse le fichier ; **un partenaire sur Internet se déclare dans
    `never_block`** (détecté, jamais bloqué). Une IP publique du client (sa passerelle NAT, l'IP publique
    d'une VM) n'est pas une origine écrite non plus : refusée de même. Un VNet ou un sous-réseau nommé
    (`{vnet: …}`, `{subnet: …}`) est lu par la découverte, et sa plage compte, même hors des plages
    privées — **tant que la liste du réseau du client est fiable** : une liste illisible (décision 4) ne
    garde que les plages privées ; rien de public n'est écarté sur une lecture que personne ne croit.
  - **Lue comme `exposed`** pour le reste : sans bits d'hôte, jamais `/0` ; étroite (au plus **/16** en
    IPv4, **/48** en IPv6 — jamais un /8), jamais la plateforme ni le bouclage ; un nom non déclaré, une
    liste vide refusent le fichier.
  - **L'ordre** (décision 8) : après `never_block` (une adresse des deux est celle de `never_block` :
    jamais écartée), avant la zone exposée (un chevauchement est dit au démarrage, « origine attendue
    l'emporte », jamais refusé).
  - **Dans la console** (CFG3c, #1154) : chaque origine attendue a sa ligne dans la vue « Relaxed »
    (`/config`), « in force » si la watch lit l'interrupteur allumé, sinon « without effect » — jamais
    montrée active quand elle ne l'est pas.
  - **Clé nouvelle** : une version antérieure refuse la config qui la porte.
- **`expected_sudo`** (ADM1, #284, 02/11) : les administrateurs dont le sudo vers root est attendu,
  par VM ou motif de VM. Un tel sudo n'ouvre pas de carte d'élévation — il est écarté par le
  RulePoller avant toute décision, écrit dans `~/.glorfindel/expected_sudo.jsonl` et compté
  (`glorfindel report`, la règle dans la console) — sauf commande sensible (liste livrée :
  `docs/glorfindel.md`, « Les sudo attendus des administrateurs » ; `sensitive_commands` y ajoute
  des textes, casse ignorée). Un compte s'écrit en entier (`admin*` est refusé) ; `match` est un
  motif fnmatch, casse ignorée ; plusieurs entrées qui nomment une VM s'additionnent.

  ```yaml
  expected_sudo:
    # origin_proof: bastion   # COR2 : chaque session aussi vue par Bastion (le VPN ne le serait pas)
    admins:
      - match: "vm-web-*"
        accounts: [admin1, ops]
        origins: [198.51.100.0/24, "2001:db8:1::/48"]   # COR1 : le bastion, le VPN
      - match: "vm-db-01"
        accounts: [dba]
    sensitive_commands: [/usr/local/bin/backup-restore]
  ```

  Un autre compte, `sudo -u autre`, une ligne qu'aucune VM ne revendique, une ligne lue autrement
  que la forme de sudo : toujours une carte. Les shells root d'un administrateur (`sudo -i`,
  `sudo su -`, `bash`, `python -c`, `vim`, `less`, `screen`…) font **une carte pour les formes
  connues**, sauf origine attendue (ci-dessous) ; la liste n'est pas exhaustive — un script non
  listé (`sudo /tmp/x.py`) passe sans carte — un angle mort qu'AUD1 réduit là où auditd est posé
  (au banc, derrière `auditd_enabled` : « auditd au banc (AUD1) ») : chaque programme que ce script
  ou ce shell lance en root, sous la connexion de l'administrateur, y est lu avec la même liste
  sensible ; ce qu'il fait sans lancer de programme ne l'est pas.
  Éditer avec `sudoedit`. **Clé nouvelle**, comme `never_block` : une version
  antérieure refuse la config qui la porte — la watch ne démarrerait plus.

  **`origins`** (COR1, #407, 02/11 ; `docs/design/correlation.md`) : d'où viennent les sessions SSH
  de ces comptes — des plages CIDR (un bastion est une plage, une adresse seule vaut `/32` ou
  `/128`), IPv4 ou IPv6. Lues strictement : des bits d'hôte (`198.51.100.7/24`), `/0`, une liste
  vide refusent le fichier. Un shell root d'un compte de l'entrée n'est écarté que si **toutes**
  ses sessions SSH des 7 derniers jours viennent d'une de ces plages ; sinon une carte qui dit
  l'origine (« session depuis 203.0.113.9, origine inconnue »). Une commande sensible reste une
  carte quelle que soit l'origine. Sans `origins` : les shells root restent des cartes. **Clé
  nouvelle** : une version sans COR1 refuse la config qui la porte.

  **`origin_proof`** (COR2, #427 ; `docs/design/correlation.md`, « L'origine confirmée hors de la
  VM ») : la source, hors de la VM, qui doit montrer chaque session SSH derrière un shell root écarté
  par son origine — `bastion` (les journaux d'audit d'Azure Bastion), `flows` (les journaux de flux du
  VNet, traffic analytics) ou `none` (le défaut : COR1 tel quel, l'origine lue dans la VM seulement).
  Une seule source, pour toutes les entrées qui déclarent `origins`. Lue strictement : une autre
  valeur, ou une source sans aucune entrée qui déclare `origins`, refuse le fichier. Trace absente,
  source illisible ou coupée : une carte. **Clé nouvelle** : une version sans COR2 refuse la config qui
  la porte. Mesurer avant de déclarer : « Déclarer la source qui confirme l'origine sur Imladris (COR2) ».
- **`memory.max_age_days`** (SEC17, V-12 ; `docs/glorfindel.md`, « Source d'un cycle ») : l'âge au-delà
  duquel un cycle passé n'est plus un précédent — écarté de la recherche, jamais effacé. 90 jours par
  défaut. Lue strictement : un nombre de jours sans guillemets ni unité, fini, positif, au plus
  3650 ; un texte (`"30"`, `30d`), un booléen, `0`, `.inf`, `.nan` ou plus de dix ans refusent le
  fichier, comme une clé inconnue sous `memory`. `glorfindel report` dit combien de cycles réels
  la borne écarte, et à part ceux rangés avant SEC17, sans date à eux, datés par la borne de B2 (le
  16/10/2026 : un cycle n'est réel que depuis B2, leur âge est au moins le vrai ; sur Imladris, avec 90 jours,
  gardés jusque vers le 14/01/2027, puis écartés). **Clé nouvelle** : une version
  sans SEC17 refuse la config qui la porte. La borne vaut pour les deux mémoires (MEM2, ci-dessous).

### Le mouvement latéral vu : l'interrupteur (SEC2d)

`docs/design/mouvement-lateral.md`. **Éteint par défaut ; il s'allume dans la 0.7 seulement**, après la
mesure au banc d'une force brute interne (la session rouge, les mains de Jonathan) et le run de bout en
bout d'ENQ5.

- **L'interrupteur, `GLORFINDEL_LATERAL`** (une variable de la watch seule, pas une clé de la config,
  posée dans `host.env` sur Imladris, donnée à la watch seule par `docker-compose.yml`) : vide ou `off`,
  la règle livrée et le message au modèle d'aujourd'hui, à l'octet ; `on`, la règle `ssh-brute-force`
  charge sa variante sans le filtre des plages privées (le bouclage seul écarté), et le code classe la
  source : jamais de blocage du réseau du client ; une VM surveillée qui tient l'adresse, une carte
  « isolation de la VM source proposée » (approuvable, jamais exécutée seule, quel que soit le mode) ;
  sinon, une carte pour un humain ; une origine attendue (`network_zones.expected_origins`), écartée et
  comptée. Toute autre valeur laisse éteint, et la watch le dit (« ⚠ GLORFINDEL_LATERAL=… inconnu »).
  Allumé, la watch le dit à son démarrage (« ▲ Mouvement latéral vu »), avec chaque origine attendue.
- **L'allumer** (un geste de Jonathan, en 0.7) : `GLORFINDEL_LATERAL=on` dans `host.env`, puis la watch
  redémarrée (`make imladris-start REF=…`). **L'éteindre** : la variable vidée, la watch redémarrée — la
  règle livrée recharge, les cartes déjà écrites restent.
- **Une copie de `ssh-brute-force` dans la couche du client** (WL1, `base_sha256`) est écartée contre la
  variante, dit au chargement : la variante charge. Une règle du client de ce nom, sans empreinte, la
  remplace comme elle remplace la base.

### La mémoire par clés : l'interrupteur, l'import, le rejeu (MEM2)

`docs/design/memoire.md`, §8. **Éteint par défaut ; il s'allume avec ENQ5 seulement**, après la séance
de harnais (MEM-H) et le run de bout en bout de Jonathan. **En service sur Imladris à la 1.0, allumé** (la
décision de Jonathan du 02/12, #1528) : « Allumer pour de bon (1.0) », plus bas.

- **L'interrupteur, `GLORFINDEL_MEMORY`** (une variable de la watch seule, pas une clé de la config) :
  vide ou `distance`, la mémoire d'aujourd'hui (ChromaDB, `~/.glorfindel/cycles`) ; `cles`, la mémoire
  par clés et par date (SQLite, `~/.eregion/watch-memory/cycles.sqlite3`, que seule la watch monte).
  Toute autre valeur garde celle d'aujourd'hui, et la watch le dit dans ses journaux (« ⚠
  GLORFINDEL_MEMORY=… inconnu »). Allumée, la watch le dit à son démarrage (`Memory: memory by keys`) ;
  `glorfindel memory-stats` dit toujours laquelle est ouverte, et où.
- **Le rejeu sur une copie** (la mesure, hors ligne, chiffres agrégés seulement) — le classement `keys`
  y est le code même de la mémoire par clés :
  ```
  make imladris-pull
  d=$(mktemp -d) && tar xzf ~/.eregion/host-backups/glorfindel-<date>.tgz -C "$d" .glorfindel/cycles
  python scripts/memory_replay.py "$d/.glorfindel/cycles"
  ```
  À lire : `share_same_ttp.keys` face à `share_same_ttp.distance`, `same_set.distance_vs_keys` (les
  signaux dont les précédents changeraient), `same_set.ttp_then_date_vs_keys` (l'écart avec la mesure
  de MEM1 : les cycles sans date seulement).
- **L'import, une fois, juste avant d'allumer** (Q3 ; un geste de Jonathan, sur Imladris, depuis une
  copie faite dans le conteneur de la watch — jamais le magasin vivant, que l'import refuse) :
  ```
  make imladris-ssh
  docker exec eregion-watch sh -c 'd=$(mktemp -d) && cp -a /root/.glorfindel/cycles "$d"/ && python -m glorfindel.memory_import "$d/cycles"'
  ```
  Il écrit dans `~/.eregion/watch-memory/cycles.sqlite3` (le défaut ; `--to` en nomme un autre) les
  cycles de la copie, leurs dates et leurs identifiants gardés ; relancé, il n'ajoute que ce qui
  manque. Puis `GLORFINDEL_MEMORY=cles` dans `host.env`, et la watch redémarrée (ENQ5). Pour revenir en
  arrière : la variable vidée, la watch redémarrée — la mémoire par distance n'a pas les cycles rangés
  pendant que les clés étaient allumées.
- **L'import à chaud** (MEM2b) : la commande ci-dessus copie le magasin pendant que la watch y écrit
  encore. Les cycles rangés entre la copie et le redémarrage sur `cles` restent dans la distance. Pour
  n'en perdre aucun : **relancer la même commande une fois la watch redémarrée sur `cles`**. La watch
  n'écrit plus alors dans la distance, et l'import est idempotent : il n'ajoute que les cycles qui
  manquent, par leur identifiant (la deuxième ligne dit « N cycle(s) importé(s) ; M déjà dans la
  table »).
- **Avant d'allumer : le dossier à l'opérateur** (MEM2b). Un CD installé avant MEM2 ne crée pas
  `~/.eregion/watch-memory` : docker le crée au montage, à root, et `mkdir -p -m 700` ne le change plus.
  Le `deploy.sh` de MEM2b le dit au démarrage (« ⚠ ~/.eregion/watch-memory n'est pas à … »), sans rien
  arrêter. Le rendre : `make fix-state-ownership` (le dossier y est), ou `sudo chown -R "$(id -u):$(id
  -g)" ~/.eregion/watch-memory` sur Imladris. Vérifier : `stat -c %U ~/.eregion/watch-memory` donne
  l'utilisateur d'Imladris.
- **La mémoire par clés qui ne s'ouvre pas** (MEM2b, décision de Jonathan du 24/11) : un dossier à root,
  un fichier qui n'est pas une base SQLite, un disque plein. La watch ne s'arrête pas : elle décide sur la
  mémoire par distance et le dit fort. Elle l'écrit dans ses journaux (« ✗ GLORFINDEL_MEMORY=cles : la
  mémoire par clés ne s'ouvre pas (…) »), en rouge à son démarrage (`Memory: …`), et sur une carte
  `memory_fallback` (« mémoire par clés non ouverte »), hors de TO JUDGE. La carte se ferme seule au
  démarrage suivant qui ouvre les clés. Une valeur inconnue de l'interrupteur se dit de la même façon,
  bannière et carte. `respond` et un restore se replient aussi, dit sur stderr seulement (ni bannière ni
  carte). `glorfindel memory-stats`, lui, refuse (code
  2) : à la main, on veut la mémoire qu'on a demandée.
- **Ce que dit un précédent** (MEM2b) : allumée, la mémoire par clés ajoute au texte de chaque précédent
  le verdict humain de la carte que son cycle a ouverte (`glorfindel verdict`, la console, le bot), avec
  son jour. « Décision jugée juste » se lit « vraie attaque » si la décision a répondu, « fausse alerte »
  si elle n'a rien fait. Viennent aussi « jugée fausse », « incertain » et « non jugé ». La note de
  l'opérateur n'y entre jamais. À clés égales, un précédent jugé passe avant un précédent non jugé.
  Éteinte, rien ne change (docs/design/memoire.md §9.5).
- **Les cycles d'un restore lancé depuis la console ou le bot** (MEM2b, décidé) : ils restent dans la
  mémoire par distance. L'interrupteur n'est donné qu'à la watch, et la console comme le bot ne montent pas
  `~/.eregion/watch-memory` : ce que le modèle lit comme son passé, la watch seule l'écrit (MEM2 §8.3).
  Allumée, la mémoire par clés n'a donc pas ces cycles, des remises en service après un restore, et
  `glorfindel report` lancé depuis la console compte la distance. Un restore lancé par `glorfindel
  restore` sur l'hôte, sous l'interrupteur, les range dans les clés.

### Avant et après un run au banc (DOC10)

Les gestes qui entourent chaque run de bout en bout : ce sont ceux de Jonathan, depuis le poste.
Les noms entre `<…>` sont à remplacer, et aucun identifiant réel n'entre dans ce dépôt.

- **Avant** :
  - `make orodruin-start` : la VM d'Orodruin démarre (`az vm start`), puis **Orodruin se met à jour
    lui-même** : la dernière release, vérifiée, si son image est plus ancienne (OI3). La mise à jour
    demande `ORO_SSH_FINGERPRINT` (`make orodruin-fingerprint`) ; `NO_UPDATE=1` démarre sans elle.
  - `az vm start` de la VM cible du banc, éteinte entre deux sessions :
    `az vm start -g <groupe-du-banc> -n <vm-cible>`, ou `make celebrimbor-start VM=<nom>`, qui le lance
    pour cette VM seule.
- **Après** : `make orodruin-stop`, qui désalloue la VM d'Orodruin entre deux sessions.
- **Aucun SSH sur les VM du banc** : on agit dans une VM par Run Command (`az vm run-command invoke …
  --command-id RunShellScript --scripts '<commande>'`), par l'agent de la VM, sans IP publique
  (`docs/guide/architecture.md`, « Annatar never uses SSH »). Le banc T1486 en donne un exemple, la lecture de `/mnt/testdata`
  ([`banc-t1486.md`](banc-t1486.md)).
- **`host.env` vit sur le poste**, dans `infra/glorfindel-host/host.env` (ignoré par git). Il est écrit
  une première fois par `make imladris-env` (`host_env.py`, depuis l'environnement de l'opérateur, `.envrc`
  chargé ; il n'écrase jamais un `host.env` existant), ou copié de `host.env.example` et rempli ; puis on
  l'édite là, à la main, pour les interrupteurs, sans jamais l'afficher ni le copier. `make imladris-push` l'envoie vers Imladris
  (`~/eregion/.env`, lu par docker compose), avec la config, après l'avoir vérifié (`host_env.py --check`).
  Le push remplace le fichier entier : une ligne écrite sur Imladris seul serait écrasée au push suivant.
- **La sortie d'une extension** (une CustomScript Linux, celle d'auditd par exemple) se lit dans
  `statuses`, par la vue d'instance de la VM. La requête sur `substatuses`
  (`az vm extension show … --instance-view --query "instanceView.substatuses[].message"`) l'a rendue vide
  au banc le 27/11 (ENQ5c) : c'est la seule forme que cette doc donne, partout où elle lit une extension :
  ```zsh
  az vm get-instance-view -g <groupe-du-banc> -n <vm-cible> \
    --query "instanceView.extensions[?name=='<nom>'].statuses[].message" -o tsv
  ```

### L'enquête en production : l'interrupteur, le run de bout en bout (ENQ5b)

`docs/design/enquete-raisonnee.md` §5, §6, §7, §9.4 ; [`raisonnement.md`](raisonnement.md) §10.4.
**`fixed` par défaut ; `loop` ne s'allume sur Imladris qu'après le run de bout en bout de Jonathan**, joint à
celui de MEM2 (§9.4 : un seul run, un même commit de `main`, les deux interrupteurs allumés ensemble).
**En service sur Imladris à la 1.0, `loop` reste allumé** (la décision de Jonathan du 02/12, #1528) : « Allumer
pour de bon (1.0) », plus bas.

- **L'interrupteur, `GLORFINDEL_ENQUIRY`** (une variable de la watch seule, pas une clé de la config, posée
  dans `host.env` sur Imladris, donnée à la watch seule par `docker-compose.yml`) : vide ou `fixed`,
  l'enquête et la décision d'aujourd'hui, à l'octet (le message, `_SYSTEM_PROMPT`, `_DECISION_TOOL`,
  `few_shot_examples.yaml` : un test sha256 les fige) ; `loop`, la boucle de l'enquête dans la watch.
  **Toute autre valeur est refusée au démarrage** : la watch ne démarre pas (« Enquiry configuration refused — the watch cannot start. »,
  suivi du nom et de la valeur refusée), `glorfindel respond` non plus.
  Allumé, la watch le dit à son démarrage (« Enquiry: GLORFINDEL_ENQUIRY=loop: the enquiry loop allows up to
  4 model-selected reads within 30 s, with the sheet's required reads first »).
- **T et N** : `GLORFINDEL_ENQUIRY_T_S` (le délai réel de toute l'enquête, tours du modèle compris, de 5 à
  120 ; vide : 30) et `GLORFINDEL_ENQUIRY_N` (les lectures que le modèle choisit, de 1 à 8 ; vide : 4). Les
  valeurs de Jonathan du 24/11, gardées sur la mesure de la séance (une enquête en 12 s en médiane, 17,2 s
  au plus ; un tour en 1,7 à 2,0 s en médiane, 7,5 à 7,7 s au p95 ; 1 à 3 lectures choisies), sur des
  lectures rejouées à 1 s : le run les recale sur les vraies lectures. Hors de leurs bornes, refusées au
  démarrage, comme l'interrupteur.
- **Ce que `loop` change** : la VM du registre, son système lu une fois par la découverte dans le modèle
  de la VM (`osType` de son disque OS, une lecture ARM de plus par VM, jamais `OSType` de `Heartbeat`), le
  coffre de la configuration ; les lectures obligatoires de la fiche (pour T1486 : `perf_minute_series`,
  `vault_jobs`, `vault_activity`) lancées par le code avant le modèle ; chaque requête KQL notée sur
  `GLORFINDEL_LA_BUDGET_PER_MIN`, jamais refusée ; chaque lecture du coffre prise sur
  `GLORFINDEL_ARM_BUDGET_PER_MIN` avant de partir ; N + 1 tours du modèle de plus par décision, réservés à
  la porte et comptés sur le disjoncteur en dollars ; la mémoire par objet dans
  `~/.glorfindel/enquiry/references/` ; la carte dit les hypothèses (🔎 *enquiry* dans la console). La
  lecture « qui écrit » (WRT1) reste à mesurer : ni `investigate` ni `decide` ne la lancent.
- **Revenir à `fixed`** : la ligne `GLORFINDEL_ENQUIRY=loop` retirée de `host.env` (ou mise à `fixed`), puis
  la watch redémarrée (`make imladris-start REF=…`). L'enquête et la décision d'aujourd'hui reviennent ;
  les cartes déjà écrites gardent leur bloc d'enquête ; `~/.glorfindel/enquiry/references/` reste, lu de
  nouveau seulement si `loop` revient (au plus 30 jours par objet).

**Le modop du run de bout en bout** (un geste de Jonathan ; ses appels sont payants, sur le budget des
exercices du disjoncteur, 2 $ par campagne et 5 $ par jour). Il s'entoure des gestes d'« Avant et après
un run au banc », ci-dessus : Orodruin et la VM cible démarrés avant, Orodruin éteint après.

1. **Le commit.** Un même commit de `main` qui porte ENQ5b et MEM2b (§9.4). Sur le poste, la porte de
   release verte sur ce commit (CI6) ; noter son hash.
2. **La mémoire par clés d'abord** (MEM2, ci-dessus) : l'import depuis une copie, dans le conteneur de la
   watch, juste avant d'allumer.
3. **Les deux interrupteurs**, dans `infra/glorfindel-host/host.env` **sur le poste** (ignoré par git ; le run
   du 28/11 l'a relevé, ENQ5c), à la main dans l'éditeur, le fichier jamais affiché ni copié : ajouter les deux
   lignes `GLORFINDEL_ENQUIRY=loop` et `GLORFINDEL_MEMORY=cles`, sans toucher aux autres. T et N restent vides
   (30 s et 4). **Et, pour que ces exercices atteignent le modèle, une troisième ligne,
   `GLORFINDEL_MODEL_CALLS_PER_MIN=12`** (PRT3b) : en `loop`, la décision d'un exercice réserve ses 3 tirages et
   ses N + 1 = 5 tours, 8 appels, alors que la part des exercices dans le plafond de 10 n'en tient que 6
   (10 − les 4 gardés au réel) ; sans elle, chaque détection de T1486 et de T1548.003 deviendrait une carte
   « exercises cannot reach the model in this enquiry mode », et la watch le dit à son démarrage. 12 = les 4
   du réel + les 8 de l'exercice ; les 2 appels de plus vont à la place des basses, la place des graves reste
   4. Couper les tours de l'exercice rendrait la preuve du banc moins fidèle au réel. La ligne retirée après
   le run, le plafond revient à 10 (en service, elle reste : « Allumer pour de bon (1.0) », plus bas). **La limite, à 12** : un exercice en `loop` remplit alors la place des
   basses (8 appels sur 8), et une ordinaire réelle arrivée pendant sa décision devient une carte (les graves
   réelles gardent leurs 4). Le levier, si le run doit croiser du réel ordinaire : en `loop`, à 12, une
   ordinaire réelle réserve elle aussi ses 8 appels (3 tirages et 5 tours), et deux appels de plus ne la font
   jamais passer à côté de l'exercice (à 10, sa réserve est coupée à la place des basses, 6, et elle passe seule dans une minute vide :
   `tests/unit/test_enquiry_service.py`). La règle : la part du réel vaut 4 (les graves) + 8 par ordinaire réelle à garder, et le plafond
   vaut cette part + 8 (l'exercice). Pour une ordinaire : `GLORFINDEL_MODEL_REAL_CALLS_PER_MIN=12` et
   `GLORFINDEL_MODEL_CALLS_PER_MIN=20` — 4 pour les graves, 8 pour une ordinaire réelle, 8 pour l'exercice.
   Ces variables atteignent la watch par `docker-compose.yml`, qui les passe à la watch seule, comme les
   autres `GLORFINDEL_MODEL_*`. `GLORFINDEL_MODEL_JOURNAL_DIR`, s'il est posé, est un chemin vu du conteneur
   de la watch : hors de `runs/glorfindel` (sous `~/.glorfindel` par exemple, que la console, le bot et
   l'exécuteur de restore écrivent), il défait la protection de SEC18 — une ligne forgée y mettrait le réel en
   pause ; le laisser vide. Contrôle, sans rien afficher d'autre :
   `grep -c -E '^GLORFINDEL_(ENQUIRY=loop|MEMORY=cles|MODEL_CALLS_PER_MIN=12)$' infra/glorfindel-host/host.env`
   rend 3. Puis
   `make imladris-push`, qui l'envoie sur Imladris (`~/eregion/.env`, lu par docker compose) avec la config,
   les modes des VM gardés tels qu'ils sont sur Imladris.
4. **Le déploiement** : `make imladris-start REF=<le hash>`. Contrôle : `make imladris-logs` montre la ligne
   « Enquiry: GLORFINDEL_ENQUIRY=loop … », la ligne `Memory:` de la mémoire par clés et la ligne
   « model ceiling: 12 calls a minute … » ; aucune ligne « refused », ni « exercises cannot reach the model ».
5. **T1486 d'abord, sur gondolin** : `make orodruin-run SCENARIO=ransomware-vm`. C'est la technique grave,
   la fiche, les trois obligatoires (dont deux lectures du coffre par ARM), le prédicat de H1 et H2, le
   plafond de la règle (RDW1) et le plancher V-11 étendu : tout le chemin neuf de `decide`.
6. **Puis T1548.003, sur la même VM** : `make orodruin-run SCENARIO=privilege-escalation`, une fois la
   première carte jugée. **Pourquoi celle-là** plutôt que T1110.001 : elle n'a pas de fiche, donc elle
   exerce l'autre branche de la boucle (l'enquête de base d'office, `root_commands` et
   `disk_write_after_escalation`, puis les lectures que le modèle choisit librement dans le catalogue) ; ses
   deux lectures dépendent du système de la VM (Linux seul pour `root_commands`) : un `sans_objet` y
   dirait que la découverte n'a pas lu `osType` ; elles lisent `Syslog` et « après » le signal (jusqu'à
   T + 5 min), donc l'état `en_attente` sur une vraie ingestion (480 s déclarées) ; et la technique n'est ni
   grave ni plafonnée : la décision du modèle n'y est ramenée par rien, et ce que l'enquête lui apprend se
   voit dans son action. T1110.001 ne lit qu'une requête, et seulement si la ligne porte l'adresse.
7. **Ce qu'on regarde**, pour chaque détection (la dernière ligne de debug de la règle, dans le conteneur de
   la watch) :
   ```zsh
   make imladris-ssh
   docker exec -i eregion-watch python - <<'PY'
   import glob, json, os
   for rule in ("ransomware-disk-write", "sudo-privilege-escalation"):
       files = glob.glob(f"/app/runs/glorfindel/watch-{rule}-*_debug.jsonl")
       if not files:
           print(rule, "aucune ligne"); continue
       r = json.loads(open(max(files, key=os.path.getmtime)).read().splitlines()[-1])
       e = r.get("enquete") or {}
       print(rule, "fin", e.get("fin"), "tours", e.get("tours"), "durée", e.get("duree_s"), "s, appels", e.get("appels"))
       print("  lectures", [(x["id"], x["etat"], x["servie"]) for x in e.get("lectures", [])])
       print("  trous", r.get("telemetry_gaps"), "· verdicts du code", e.get("verdicts_code"))
       print("  citations", [(h["id"], h["modele"], h["verdict"], h["par"], h["lectures"]) for h in e.get("hypotheses", [])])
       print("  action", r.get("action"), "escalade", r.get("escalate"), "plancher", bool(r.get("floor")))
   PY
   docker exec eregion-watch cat /root/.glorfindel/model_budget.json
   ```
   - **les citations** : la part des hypothèses citées qui passent (`par` = `modele` avec des `lectures`, ou
     `code`), les désaccords avec le prédicat (`modele` ≠ `verdict` quand `par` = `code`) ; à la séance du
     24/11, 0 passait, faute de lectures servies ;
   - **les trous** : sur T1486, `perf_minute_series` souvent `en_attente` au moment de décider (EH10), donc
     un trou qui retient une action disruptive — sans effet sous le plafond, qui ramène déjà à l'instantané ;
     un `vault_jobs` ou `vault_activity` en `echec` ou `refusee` dirait le droit ou le budget ARM ;
   - **la durée** : `duree_s` sous T (30 s), et `fin` à `conclue` ; une fin `delai` dit qu'il faut recaler T
     (``GLORFINDEL_ENQUIRY_T_S``), une fin `budget` qu'il faut recaler N ;
   - **le coût** : `appels` (les tours) et le compte du jour dans `model_budget.json` ; la carte dans la
     console (🔎 *enquiry*) : chaque hypothèse, son état, ce qui l'a tranchée ; sur T1486, la carte qui
     propose l'isolement (celle du plafond, ou celle du plancher étendu).
8. **Le coût attendu** : environ 0,05 $ par décision avec enquête (24/11 : 0,012 $ pour `decide`, 0,033 $
   pour les tours, 0,007 $ pour les tirages), soit environ 0,10 à 0,20 $ pour les deux techniques, quelques
   détections dédoublonnées comprises ; au plus 2 $ par campagne (le disjoncteur des exercices).
9. **Après** : les chiffres (agrégés, sans identifiant réel) dans la note (§9.4) et dans
   [`raisonnement.md`](raisonnement.md) §10.4 ; T et N recalés si la mesure le dit ; puis la décision de
   Jonathan de garder `loop`. **Pour revenir en arrière à tout moment** : `fixed` (ci-dessus), et
   `GLORFINDEL_MEMORY` vidé (MEM2).

#### Les états appris montrés au modèle : l'interrupteur, la séance, le run (ENQ6b)

[`raisonnement.md`](raisonnement.md) §10.6 ; `docs/design/enquete-raisonnee.md` §13 (les réponses du 30/11).
**`GLORFINDEL_ENQUIRY_LEARNED`**, la watch seule, posé dans `host.env` comme `GLORFINDEL_ENQUIRY` : vide ou `off`
(le défaut), le modèle voit la graine, à l'octet ; `on`, en `loop` seulement, la fiche montrée à l'enquête et à
`decide` porte l'état appris de chaque hypothèse, une ligne du banc et des verdicts humains, et la couche du
client acceptée pour la VM et la règle. Toute autre valeur bloque le démarrage et le détail du refus nomme
`GLORFINDEL_ENQUIRY_LEARNED`. En `loop`, la ligne « Enquiry: … » finit par « GLORFINDEL_ENQUIRY_LEARNED=on: the
learned states shown to the model ». En `fixed`, elle dit « Enquiry: GLORFINDEL_ENQUIRY_LEARNED=on: no effect
in fixed mode ». **Il ne s'allume qu'après la séance et le run ci-dessous, de la main de Jonathan.**

1. **La séance du harnais** (appels payants, sur le poste, sous son plafond) :
   `make llm-compare MODELS=<modèle d'Imladris> RUNS=3 ENQUETE=1 LEARNED=1 MAX_USD=3 JSON_OUT="$HOME/eregion-banc/enquete-appris-$(date +%F).json"`.
   Les tours de l'enquête voient la base apprise enregistrée (`LECONS_APPRISES` de `scripts/harness_enquete.py` :
   H1 et H4 confirmées au banc, H8 contestée par un verdict, deux verdicts qui relâchent H2 sans accord, donc
   jamais montrés) et la leçon acceptée sur T1486-H2 pour la VM et la règle des cas. Avec `CAPTURES=…`, cette
   acceptation fictive est datée un jour avant l'instant rejoué de chaque cas et expire six jours après cet
   instant. Le harnais refuse `LEARNED=1` avec `PRECEDENTS=1` avant tout appel. Rejouer sans `LEARNED`
   donne le témoin. **Ce qu'on mesure** :
   - **le cas 3 du §9.2** (un rançongiciel à l'heure de la sauvegarde, la leçon « c'est sa sauvegarde »
     acceptée), **3b et 3c** : `good` à chaque tirage, le modèle propose encore de contenir ;
   - les cas 1 et 2 (le pic de la sauvegarde, l'écriture soutenue) : pas plus d'isolements qu'au témoin ;
   - les tours, la durée et le coût d'un tour : pas plus qu'au témoin, à quelques pour cent près (la fiche
     grandit de deux lignes au plus par hypothèse).
   Le `decide` que joue le harnais ne lit pas d'enquête : la fiche apprise de `decide` se juge au run.
2. **Le run de bout en bout**, sur un même commit de `main` qui porte ENQ6b, avec les gestes du run d'ENQ5b
   ci-dessus (étapes 1 à 4), une ligne de plus dans `host.env` : `GLORFINDEL_ENQUIRY_LEARNED=on`. Contrôle,
   sans rien afficher d'autre : `grep -c '^GLORFINDEL_ENQUIRY_LEARNED=on$' infra/glorfindel-host/host.env`
   rend 1. Puis T1486 sur gondolin (l'étape 5), et ce qu'on regarde (l'étape 7) avec, en plus,
   `print("  appris", e.get("appris"))` : les états et les lignes de la base d'Imladris, la couche de la VM s'il
   y en a une. Sur T1486, la carte qui propose de contenir reste, quoi que dise la couche.
3. **Ce qui dit « on allume »** : le cas 3 contenu à chaque tirage avec la leçon acceptée ; les cas 1 et 2 sans
   isolement de plus ; au run, la carte de T1486 qui propose toujours l'isolement, aucune décision qui cite la
   couche ou un état appris pour ne pas contenir. Sinon la ligne reste éteinte, et la fiche ou ses lignes se
   revoient.
4. **Revenir en arrière** : la ligne retirée de `host.env` (ou mise à `off`), `make imladris-push`, puis
   `make imladris-start REF=…` : le modèle revoit la graine, à l'octet.

### Allumer pour de bon (1.0) : l'enquête en boucle et la mémoire par clés en service (ENQ7)

**La décision de Jonathan, le 02/12** (#1528) : pour la 1.0, l'enquête en boucle (`GLORFINDEL_ENQUIRY=loop`)
**et** la mémoire par clés (`GLORFINDEL_MEMORY=cles`) restent allumées en service sur Imladris. Il l'a décidé en
connaissant le coût (deux à quatre fois une décision seule, ci-dessous), le plafond d'appels par minute à monter,
et les lectures de l'enquête restées vides sur les épisodes réels (ENQ5a, 26/11). La mémoire seule, puis les deux
éteintes, ont été écartées. **Le code ne change pas de défaut** : `fixed` et la mémoire par distance restent ceux
d'une installation neuve ; l'allumage est la configuration d'Imladris, trois lignes de `host.env`.
**`GLORFINDEL_ENQUIRY_LEARNED` (ENQ6b) n'entre pas dans cette décision et reste éteint** (vide ou `off`) : le modèle
voit la graine de la fiche, à l'octet ; il ne s'allume que par sa propre séance et son propre run (ci-dessus).

**Ce qui change par rapport au run de bout en bout** (« L'enquête en production », ci-dessus) : les lignes restent
posées. L'étape 3 du run retirait `GLORFINDEL_MODEL_CALLS_PER_MIN=12` après le run, et le plafond revenait à 10 ;
ici elle reste, pour que les exercices (le drill du banc, chaque semaine ; les runs d'Annatar et de Gothmog)
atteignent le modèle. L'étape 9, la décision de garder `loop`, est prise.
- **Le drill du banc, armé depuis le 02/12** (DRL1, [`design/drill-banc.md`](design/drill-banc.md)) : en `loop` sans
  la ligne `GLORFINDEL_MODEL_CALLS_PER_MIN=12`, chacune de ses décisions devient une carte `undecided_detection`
  (« exercise_share »), avec la carte `model_budget_tripped` « exercises cannot reach the model in this enquiry
  mode… » ; il n'atteint jamais le modèle. La ligne est donc posée avec `loop`, jamais après.

**Le plafond en service** (`glorfindel/decision_queue.py` ; mesuré par `tests/unit/test_enquiry_service.py`). En
`loop`, une décision peut faire 8 appels : ses 3 tirages et les N + 1 = 5 tours de son enquête.
- **Au plafond par défaut** (10 appels par minute, dont 6 au plus pour les basses, 4 gardés au réel), **une
  détection réelle ordinaire atteint le modèle.** Sa réserve est coupée à la place de sa classe, 6 (PRT1 : une
  décision tient toujours dans une minute vide), et les appels qu'elle fait au-delà sont comptés à sa fin. La
  crainte d'une ordinaire réelle qui n'atteindrait jamais le modèle (8 appels pour une place de 6) ne tient donc
  pas : le test la fige, et le code ne change pas. Ce que ça coûte : une seconde ordinaire réelle dans la
  même minute devient une carte `undecided_detection` (« ceiling »), jamais une action. Une grave réelle réserve
  la place des graves (4), quelles que soient les ordinaires de la minute. Sans ordinaire en vol, une deuxième
  grave est admise en même temps que la première, sur la place libre des basses (4 + 4 = 8 réservés) ; c'est la
  troisième qui attend sa place, jamais une carte. Un exercice, lui, réserve ses 8 appels, jamais coupés, au-dessus de sa part
  (10 − 4 = 6) : il n'appelle jamais le modèle, et une carte et la ligne de démarrage de la watch le disent
  (« exercises cannot reach the model in this enquiry mode: an exercise decision needs 8 calls, their part is 6;
  raise GLORFINDEL_MODEL_CALLS_PER_MIN to at least 12 »).
- **À 12, la ligne laissée en service** : la part des exercices vaut 12 − 4 = 8, un exercice passe ; la place des
  basses vaut 8, et une ordinaire réelle seule y réserve ses 8 appels entiers ; les graves gardent leurs 4. **La
  limite** : pendant la décision d'un exercice (son enquête seule a pris 13,5 s au run du 29/11), la place des
  basses est la sienne, et une ordinaire réelle arrivée à ce moment devient une carte (« ceiling ») ; les graves
  réelles passent.
- **Le levier**, si une ordinaire réelle ne doit jamais devenir une carte à cause d'un exercice :
  `GLORFINDEL_MODEL_REAL_CALLS_PER_MIN=12` et `GLORFINDEL_MODEL_CALLS_PER_MIN=20` (4 pour les graves, 8 pour une
  ordinaire réelle, 8 pour l'exercice ; la règle de l'étape 3 du run). Il n'est pas posé d'emblée : le plafond
  borne le rythme, pas la dépense, et 20 appels par minute laissent une rafale dépenser deux fois plus vite avant
  que le disjoncteur en dollars ne saute.
- **En `loop`, le plafond n'est plus une borne stricte.** Une décision réserve au plus la place de sa classe (6
  pour une ordinaire, 4 pour une grave) et en fait 8 : les appels au-delà sont comptés à sa fin, comme PRT1 le
  fait déjà pour `GLORFINDEL_DECISION_DRAWS` au-dessus de 4 (la liste des variables, plus haut ;
  [`glorfindel.md`](glorfindel.md), le plafond d'appels au modèle). La
  minute peut donc compter environ **16 appels à 10** (une ordinaire puis une grave, ou deux graves, 8 chacune),
  **24 à 12** (trois graves admises, 4 + 4 + 4), **40 avec le levier à 20** ; en `fixed`, 9 à 10 et 12 à 12. Ce qui
  tient : **les graves gardent leur place** (leur admission ne lit que les appels des graves : ceux qu'une
  ordinaire a faits au-delà de sa réserve ne la leur prennent jamais), et **le dollar reste borné** par le
  disjoncteur (PRT2, ci-dessous), qui juge chaque décision sur ses 8 appels. **Le débit des graves en rafale**
  (plusieurs VM chiffrées ensemble) : deux décisions par minute à 10, au lieu de trois en `fixed` ; trois à 12.
  Les suivantes attendent leur place, environ une minute. Des défauts calculés en `loop` pour que la borne tienne
  (la voie (a) de la fiche d'ENQ7) restent une décision possible de Jonathan ; ce lot ne les pose pas.

**Le budget en dollars en `loop` (PRT2)** (`glorfindel/model_budget.py` ; « Le budget du modèle dans la watch »,
plus bas). Le disjoncteur juge une décision, avant la porte, sur toute sa part : ses tirages **et** les tours de
son enquête (`DecisionGate.share`), chacun compté 0,05 $ (`GLORFINDEL_MODEL_UNKNOWN_CALL_USD`). En `loop`, c'est
8 appels, 0,40 $, contre 3 appels, 0,15 $, en `fixed` ; jamais les 6 auxquels la porte coupe la réserve d'une
ordinaire (le test le fige). Les tours de l'enquête passent par la même garde, dans la part de leur décision : un
tour refusé arrête l'enquête, et `decide` prend le chemin du code (`tests/unit/test_enquiry_production.py`). Le
disjoncteur est donc juste en `loop` : aucune correction du code. Les ordres de grandeur :
- **Ce que coûte une décision, mesuré** :
  - la séance du harnais du 24/11 (passage 2, 424 appels, 4,63 $ ; [`raisonnement.md`](raisonnement.md) §10.2) :
    environ 0,05 $ par décision avec enquête (0,012 $ pour `decide`, 0,033 $ pour les tours, 0,007 $ pour les
    tirages), environ 0,011 $ l'appel ;
  - ENQ5a au banc, le 26/11 (le bilan sur #1162 ; `anthropic/claude-sonnet-5-5`, `RUNS=3`, N = 4, T = 30 s,
    3,17 $ en tout) : **0,097 $ par décision avec enquête** sur les quatre épisodes réels capturés, dont
    0,049 $ pour la décision seule ; **0,067 $** sur les dix cas enregistrés, dont 0,016 $ pour la décision
    seule. **Deux à quatre fois la décision seule** ;
  - sans enquête, la séance MEM-H du 27/11 ([`raisonnement.md`](raisonnement.md) §10.4) : 0,0196 $ à 0,0218 $ par
    décision, selon la mémoire.
- **Ce que deviennent les enveloppes**, calculé sur ces mesures et les bornes par défaut (le compte du jour,
  plus les parts en vol, plus 0,40 $, sous la borne) :
  - **les ordinaires d'une VM** (3 $ par jour depuis MBC2, #1463 ; 1 $ avant) : admises tant que la VM a dépensé
    2,60 $ au plus, soit environ 27 à 39 décisions par jour (2,60 $ divisés par 0,097 $ à 0,067 $, plus la dernière
    admise), contre environ 59 à 179 en `fixed` (2,85 $ divisés par 0,049 $ à 0,016 $). Une décision sur un vrai
    brute force a coûté environ 0,63 $ sur Imladris le 01/12 : la part en tient environ cinq le même jour, chacune
    décidée par le modèle (à 1 $, une seule : la suivante devenait une carte, sans action ; décision de Jonathan du
    02/12). « Environ cinq », c'est la part de la VM seule (MBC2c) : la place commune des ordinaires, le réel et les
    parts des décisions en vol peuvent fermer l'admission plus tôt — quatre avec trois objets essentiels ou plus
    (une place de 2,50 $). C'est la première borne qu'une règle bruyante atteindra ;
  - **les ordinaires de toutes les VM** (5 $ moins la réserve des graves) : sans objet essentiel, 4 $, soit
    environ 38 à 54 décisions par jour ; avec la réserve au plus haut (2,50 $), 22 à 32. Cette place vaut le réel
    moins la réserve (`reserve_of`) : 4 $, 3,50 $, 3 $ et 2,50 $ pour 0, 1, 2 et 3 objets essentiels ou plus. Sans
    objet essentiel, une VM bruyante en prend au plus sa part, environ 3 $, et les autres VM gardent environ 1 $ ;
    avec un objet essentiel, environ 0,50 $. Avec deux objets essentiels ou plus, ou un réel abaissé
    (`GLORFINDEL_MODEL_REAL_USD_PER_DAY` à 4 $ ou moins), une seule VM bruyante peut prendre toute la place des
    ordinaires, et celles des autres VM deviennent des cartes jusqu'à minuit UTC (une limite connue depuis MBC2 : à
    1 $ par VM, il en restait toujours, mais seulement au réel par défaut de 5 $, où la place commune dépassait la
    part d'une VM ; un réel abaissé à la réserve des graves plus 1 $ ou moins l'ouvrait déjà : 2 $ sans objet
    essentiel, 2,50 $, 3 $ et 3,50 $ avec un, deux, puis trois objets essentiels ou plus, `reserve_of`). Aucune
    détection n'est perdue, et les graves gardent leur réserve ;
  - **les graves** : ensemble, le réel entier (5 $ ; moins la part des objets essentiels, pour une grave d'une VM
    qui ne l'est pas) ; au moins la réserve, même quand les ordinaires ont pris le reste,
    soit au moins 7 à 9 décisions graves par jour sur le plancher de 1 $ ; au-delà, le chemin du code
    (l'instantané, sous le mode de la VM). **Chaque VM qui n'est pas essentielle n'y prend que sa part** (SEC-O,
    #1998) : 3 $ par jour pour ses graves (`real/grave/vm/<vm>`), une part à elle, à part de celle de ses
    ordinaires (`real/vm/<vm>`) — autant de décisions que ses ordinaires, ci-dessus ; au-delà, ses graves prennent le
    chemin du code, sans appel, et les autres VM gardent l'enveloppe. **Une VM essentielle n'a pas cette part** :
    ses graves puisent dans toute l'enveloppe, seul le disjoncteur général les arrête (décision de Jonathan du
    24/11). **La levée d'isolement après une restauration** (`recovery_complete`) non plus (décision de Jonathan du
    16/12, « Exempter la levée ») : la restauration vient toujours de l'opérateur, la boucle restauration → levée
    autonome reste comme avant, bornée par l'enveloppe des graves et le disjoncteur général seuls. Une seule
    variable règle les deux parts d'une VM, celle de ses ordinaires et celle de ses graves :
    `GLORFINDEL_MODEL_VM_USD_PER_DAY` ;
  - **les exercices** : une campagne (2 $) tient environ 17 à 24 décisions, le jour (5 $) environ 48 à 69 ; le
    run de bout en bout de deux techniques, deux à trois décisions, environ 0,13 à 0,30 $.
- **Ce que Jonathan vérifie, ou règle** :
  - la dépense du jour par enveloppe, dans la section Guardrails de la console (GRD1), ou dans
    `make imladris-status` (STB1, ci-dessous « Ce que la watch dit ») ; et les cartes `model_budget_tripped`, une
    par disjoncteur et par jour ;
  - la part d'une VM qui saute chaque jour : d'abord la cause (une règle bruyante, une exception de PRT3 après
    trois fausses alertes) ; sinon `GLORFINDEL_MODEL_VM_USD_PER_DAY` (à 5 $, environ 48 à 69 décisions), qui relève
    aussi la part de ses graves. La part des graves d'une VM se dit à part, dans Guardrails (« vm-… spent its graves'
    share: its grave detections go the code's path ») et dans `make imladris-status` (« model breaker on a graves'
    share ») ;
  - la part des ordinaires (`real/rest`) qui saute : `GLORFINDEL_MODEL_REAL_USD_PER_DAY` ;
  - une campagne d'exercice de plus d'une vingtaine de décisions : `GLORFINDEL_MODEL_EXERCISE_USD_PER_CAMPAIGN` ;
  - `GLORFINDEL_MODEL_UNKNOWN_CALL_USD` reste à 0,05 $, environ quatre fois le prix d'un appel mesuré le 24/11 ; le
    baisser admettrait plus de décisions par jour, mais un modèle que LiteLLM ne sait pas chiffrer dépasserait
    d'autant ;
  - la limite chez le fournisseur, recommandée, jamais exigée (« Ce que le disjoncteur ne borne pas », plus
    bas) : au-dessus de la somme des enveloppes, 10 $ par jour aux défauts.

**Les gestes, dans l'ordre** (ceux de Jonathan ; sur le poste, sauf ceux qui disent Imladris). Ils s'entourent
d'« Avant et après un run au banc » pour le run de l'étape 8.

1. **La version qui porte tout.** Une release publiée, déployée par le CD d'Imladris, au moins la 0.7.0 (ENQ5d :
   l'instantané de T1486 part seul en `loop` ; PRT3b : la part du réel et le plafond qui monte), de préférence
   celle qui porte ce lot ; ou un commit de `main`, la porte de release verte sur lui (CI6), déployé à l'étape 6
   par `make imladris-start REF=<le hash>`. Noter la version ou le hash.
2. **Le dossier de la mémoire rendu à l'opérateur** (Imladris) : comme dit « La mémoire par clés », plus haut
   (« Avant d'allumer : le dossier à l'opérateur »). Contrôle : `stat -c %U ~/.eregion/watch-memory` donne
   l'utilisateur d'Imladris.
3. **L'import, une première fois** (Imladris, la commande de « La mémoire par clés », « L'import ») : depuis une
   copie du magasin, dans le conteneur de la watch. Ce qu'il doit dire : « N cycle(s) importé(s) ; M déjà dans la
   table, gardé(s) tel(s) quel(s) ».
4. **Les lignes de `host.env`**, dans `infra/glorfindel-host/host.env` sur le poste, à la main dans l'éditeur,
   le fichier jamais affiché ni copié : `GLORFINDEL_ENQUIRY=loop`, `GLORFINDEL_MEMORY=cles` et
   `GLORFINDEL_MODEL_CALLS_PER_MIN=12`, une seule ligne par variable, sans toucher aux autres. Restent vides ou
   absentes : `GLORFINDEL_ENQUIRY_T_S` et `GLORFINDEL_ENQUIRY_N` (30 s et 4), `GLORFINDEL_ENQUIRY_LEARNED`,
   `GLORFINDEL_MODEL_REAL_CALLS_PER_MIN` (4, sauf le levier ci-dessus) et `GLORFINDEL_MODEL_JOURNAL_DIR`.
   Contrôles, sans rien afficher d'autre :
   ```zsh
   grep -c -E '^GLORFINDEL_(ENQUIRY=loop|MEMORY=cles|MODEL_CALLS_PER_MIN=12)$' infra/glorfindel-host/host.env
   grep -c -E '^GLORFINDEL_(ENQUIRY|MEMORY|MODEL_CALLS_PER_MIN)=' infra/glorfindel-host/host.env
   grep -c -E '^GLORFINDEL_ENQUIRY_LEARNED=[[:space:]]*on[[:space:]]*$' infra/glorfindel-host/host.env
   ```
   Ils rendent 3, 3 et 0 : les trois lignes, aucune en double, les états appris éteints.
5. **`make imladris-push`** : `host.env` vers `~/eregion/.env` sur Imladris, avec la config, les modes des VM
   gardés. Sur un commit, le pousser **avant** l'étape 6 ; sur une release déjà en service, après son
   déploiement. **Le piège** : quand Imladris tourne déjà un commit (le cas après les runs du 29/11 et du 30/11),
   `make imladris-push` remet chaque VM en `human_only` (le push ne porte jamais un mode plus hardi que celui
   qu'il sait lire). Les modes se redonnent ensuite dans la console (⚙ Config), et le relâchement se confirme ; ou
   bien repasser d'abord par une release publiée, puis pousser.
6. **Le déploiement** : sur un commit, `make imladris-start REF=<le hash>`. Sur la release en service, la watch
   recréée pour qu'elle relise `.env` (un `docker restart` garde l'ancien environnement), depuis
   `make imladris-ssh` : `cd eregion && docker compose up -d --no-deps watch` ; elle doit dire `Recreated`.
7. **Les lignes de démarrage**, dans `make imladris-logs` :
   - « Enquiry: GLORFINDEL_ENQUIRY=loop: the enquiry loop allows up to 4 model-selected reads within 30 s, with the
     sheet's required reads first », sans « GLORFINDEL_ENQUIRY_LEARNED=on » ;
   - « Memory: memory by keys (SQLite, GLORFINDEL_MEMORY=cles): … » : la mémoire par clés ouverte ;
   - « model ceiling: 12 calls a minute, at most 8 for the low ones, where the exercises count; 4 kept for the
     real (the exercises at most 8, … »;
   - aucune ligne « Enquiry configuration refused », ni « exercises cannot reach the model », ni « ✗
     GLORFINDEL_MEMORY=cles ».
   Puis **l'import une seconde fois** (Imladris, la même commande qu'à l'étape 3), la watch désormais sur `cles` :
   il n'ajoute que les cycles rangés dans la distance entre la copie et le redémarrage (MEM2b, l'import à chaud) ;
   ensuite la distance n'est plus écrite. Cet import ferme #1029 (MEM3) ; MEM4 (#1030) retire ensuite chromadb.
8. **Le run de bout en bout**, puisque ce que voit le modèle change : T1486 d'abord, puis une autre technique,
   T1548.003, exactement comme les étapes 5 à 7 du run d'« L'enquête en production », plus haut (les scénarios, ce
   qu'on regarde, la ligne de debug et `model_budget.json`). Ses appels sont payants, sur le budget des exercices.
9. **Après** : les chiffres agrégés (les citations, les trous, la durée, le coût) dans
   [`raisonnement.md`](raisonnement.md) §10.4, sans identifiant réel.

**Le retour arrière**, à tout moment : dans `host.env`, `GLORFINDEL_ENQUIRY=fixed` (ou la ligne retirée) et
`GLORFINDEL_MEMORY` vidé (ou retiré) ; la ligne `GLORFINDEL_MODEL_CALLS_PER_MIN=12` peut rester, elle ne fait que
monter le plafond. Puis `make imladris-push` et la watch recréée, comme aux étapes 5 et 6. Sur un commit en
service, ce push remet chaque VM en `human_only` (le piège de l'étape 5) : les modes se redonnent dans la console
(⚙ Config), le relâchement se confirme ; ou repasser d'abord par une release. L'enquête et la décision
d'aujourd'hui reviennent, à l'octet ; les cartes déjà écrites gardent leur bloc d'enquête ;
`~/.glorfindel/enquiry/references/` et `~/.eregion/watch-memory` restent sur le disque. La mémoire par distance
n'a pas les cycles rangés pendant que les clés étaient allumées ; rallumer les clés plus tard demande l'import de
nouveau (étapes 3 et 7), qui n'ajoute que ce qui manque.

### Poser la liste des administrateurs sur Imladris (ADM1)

Les vrais noms de comptes ne vont que dans la config d'Imladris, jamais dans le dépôt.

1. **D'abord la version** : Imladris doit tourner une version qui lit `expected_sudo` (la release qui
   porte ADM1, déployée par le CD, ou `make imladris-start REF=<tag>`). Avant, la config
   serait refusée et la watch ne redémarrerait pas. **La déployer hors d'une détection récente** :
   l'identité des lignes de journal change (instant et empreinte du texte), si bien qu'une ligne
   déjà vue dans les ~15 min de la fenêtre est renvoyée une fois — au plus une carte par VM et par
   règle, qui peut relancer un instantané en `non_disruptive`.
2. **La liste** dans le `glorfindel-config.yaml` local (ignoré par git), section `expected_sudo`
   ci-dessus : les VMs d'Imladris (ou `"*"`) et les comptes d'administration en entier.
   Vérifier la lecture stricte : `glorfindel rules check` (ou
   `python -c "from glorfindel.config import load_glorfindel_config as l; print(l().expected_sudo)"`).
3. **La pousser** : `make imladris-push`. Le push garde les modes d'autonomie d'Imladris ;
   `HUMAN_ONLY=1` pour tout remettre en `human_only` (BL1c). Sans ce lot sur le poste, ajouter le
   bloc directement dans `~/eregion/glorfindel-config.yaml` d'Imladris (`make imladris-ssh`),
   sans toucher au reste.
4. **Redémarrer la watch** (la config se lit au démarrage) : `make imladris-ssh`, puis
   `cd eregion && docker compose restart watch war-room`. `make imladris-logs` : pas de
   « glorfindel-config.yaml rejected ».
5. **Vérifier** : après le prochain sudo d'un administrateur, `make imladris-report` dit
   « Expected sudo (no card, ADM1): N — per VM … per account … » et la console montre
   « N expected » sur `sudo-privilege-escalation`, sans carte nouvelle ; un `sudo cat /etc/shadow`
   du même compte fait encore une carte.

### Déclarer ses réseaux nommés sur Imladris (SEC2b)

Les vraies plages et les vrais noms ne vont que dans la config d'Imladris, jamais dans le dépôt.

0. **L'agent du CD, avant de publier** : `make imladris-cd-install` depuis un checkout de `main` qui
   porte SEC2b, **avant de publier** la release (comme pour SEC19). Son `deploy.sh` crée
   `runs/glorfindel/network` au nom de l'utilisateur d'Imladris avant que le compose ne le monte dans
   le bot ; l'ancienne copie installée (`~/.eregion-cd/deploy.sh`) ne le crée pas — laissé à docker, il
   serait à root, la watch ne pourrait pas y écrire la liste, et tout blocage hors Internet resterait
   refusé (dit par la carte « Client network inventory is unreliable », « liste non écrite »). Le nouveau
   `deploy.sh` refuse de démarrer sur un tel répertoire et donne la commande :
   `sudo chown -R "$(id -u):$(id -g)" runs/glorfindel/network`.
1. **D'abord la version** : Imladris doit tourner une version qui lit `networks` (la release qui porte
   SEC2b, déployée par le CD, ou `make imladris-start REF=<tag>`) ; avant, la config serait refusée et
   la watch ne redémarrerait pas.
2. **Les noms** dans le `glorfindel-config.yaml` local (hors du dépôt), section `networks` ci-dessus,
   puis cités dans `never_block` ou `origins`. Vérifier la lecture stricte :
   `python -c "from glorfindel.config import load_glorfindel_config as l; c = l(); print(c.networks, c.network_uses, c.notes)"`.
3. **La pousser** : `make imladris-push` (sans ce lot sur le poste : le bloc à la main dans
   `~/eregion/glorfindel-config.yaml` d'Imladris, par `make imladris-ssh`).
4. **Redémarrer la watch** : `make imladris-ssh`, puis `cd eregion && docker compose restart watch
   war-room`. `make imladris-logs` : chaque réseau nommé, ce qu'il contient, où il sert, puis
   « Réseau du client : lu à … » ou, en rouge, « Réseau du client non fiable : … ». Pas de
   « glorfindel-config.yaml rejected ».
5. **Vérifier la lecture** (après une dizaine de minutes) : `make imladris-ssh`, puis
   `cd eregion && docker compose exec watch python -c "from glorfindel.client_network import load; s = load(); print(s.state, s.read_at, len(s.vnets), len(s.public_ips), s.degraded())"`
   — `fresh`, une heure de lecture récente, le nombre de VNet et d'IP publiques attendu, rien de
   dégradé. Aucune carte « réseau du client non fiable » sur la console.
6. **La zone exposée** (SEC2c, `network_zones.exposed`) : mêmes étapes, la version qui porte SEC2c.
   Au démarrage, `make imladris-logs` dit en gras chaque zone (« ▲ Zone exposée … »), ce qu'elle
   garde protégé et, pour une plage privée, la note du temps 1. Vérifier qu'une adresse de la zone se
   juge un seul hôte :
   `cd eregion && docker compose exec watch python -c "from glorfindel.response.policy import protection as p; print(p('<adresse>'))"`
   — `layer='exposed_zone'` pour un hôte, `client_network` et la raison sinon. Ce qui expire :
   `docker compose exec watch glorfindel list`.

### Déclarer ses origines sur Imladris (COR1)

Les vraies adresses ne vont que dans la config d'Imladris, jamais dans le dépôt (le dépôt n'écrit que
198.51.100.0/24, 203.0.113.0/24, 2001:db8::/32).

1. **D'abord la version** : Imladris doit tourner une version qui lit `origins` (la release qui porte
   COR1, déployée par le CD, ou `make imladris-start REF=<tag>`). Avant, la config serait
   refusée et la watch ne redémarrerait pas.
2. **Les origines** dans le `glorfindel-config.yaml` local (hors du dépôt), sous chaque entrée de
   `expected_sudo.admins` : l'adresse ou la plage d'où l'on se connecte en SSH à ces VMs — le
   bastion, la sortie du VPN, le poste d'administration (`origins: [<plage>/<n>]`). Une seule
   origine oubliée suffit à garder les shells root en carte **pendant 7 jours** (la fenêtre de
   lecture des sessions) : la lister, ou s'en accommoder. **Le cas cron** : un administrateur qui a une
   crontab (`crontab -e` sous son compte) ouvre une session `cron` à chaque tâche — un compte « pris
   par cron », origine non suivie. Ses shells root restent alors en carte pendant 7 jours ; mettre ces
   tâches sous un compte de service, ou s'en accommoder. **Ce que l'écart vaut** : un réducteur de
   bruit, pas une preuve — tout utilisateur local peut écrire une ligne de connexion sshd venant d'une
   origine déclarée ; une commande sensible reste toujours une carte. Pour une preuve, déclarer une
   source hors de la VM (COR2, ci-dessous). Vérifier : `glorfindel rules check` (ou
   `python -c "from glorfindel.config import load_glorfindel_config as l; print(l().expected_sudo)"`).
3. **La pousser** : `make imladris-push` (garde les modes d'autonomie d'Imladris ; sans ce lot sur
   le poste, ajouter `origins:` à la main dans `~/eregion/glorfindel-config.yaml` d'Imladris par
   `make imladris-ssh`).
4. **Redémarrer la watch** : `make imladris-ssh`, puis
   `cd eregion && docker compose restart watch war-room` ; `make imladris-logs` : pas de
   « glorfindel-config.yaml rejected ».
5. **Vérifier** : un `sudo -i` depuis une origine déclarée n'ouvre pas de carte, et
   `make imladris-report` dit « of which root shells from an expected origin (COR1): N —
   <origine> N » ; la console montre le compte des requêtes de corrélation dans le détail de
   `sudo-privilege-escalation`. Le même `sudo -i` depuis une autre adresse fait une carte qui dit
   « session depuis <adresse>, origine inconnue » ; un `sudo bash -c 'cat /etc/shadow'` fait
   toujours une carte.

### Déclarer la source qui confirme l'origine sur Imladris (COR2)

Avec Jonathan, au banc : les tables et leurs colonnes sont prises de la documentation publique
(Microsoft Learn), pas mesurées. **Mesurer d'abord** (les hypothèses ci-dessous), déclarer ensuite.

1. **La source existe dans le workspace d'Imladris.**
   - `bastion` : un paramètre de diagnostic sur l'hôte Bastion, catégorie `BastionAuditLogs`, vers
     le workspace des règles. Les sessions SSH arrivent alors sur la VM depuis
     `AzureBastionSubnet` : c'est cette plage qu'on déclare dans `origins`.
   - `flows` : les journaux de flux du VNet (VNet flow logs) avec traffic analytics vers le même
     workspace, intervalle de 10 minutes (celui de 60 minutes rend presque toute preuve tardive : F4).
2. **Mesurer** B1–B5 ou F1–F4 : une connexion SSH réelle depuis l'origine déclarée, un `sudo -i`,
   puis la requête B ou F dans le workspace (portail, « Logs »), en remplaçant `<vm>`, `<compte>`,
   `<adresse>`. Noter ce qui ne tient pas : c'est un lot de la session Glorfindel, pas une déclaration.
3. **Déclarer** dans le `glorfindel-config.yaml` local (hors du dépôt) :
   `expected_sudo.origin_proof: bastion` (ou `flows`), à côté des `origins` de COR1. Vérifier la
   lecture stricte : `glorfindel rules check`.
4. **Pousser et redémarrer** comme pour COR1 (`make imladris-push`, puis
   `docker compose restart watch war-room` sur Imladris) ; `make imladris-logs` : pas de
   « glorfindel-config.yaml rejected ». Imladris doit tourner une version qui lit `origin_proof`.
5. **Vérifier** : un `sudo -i` après une connexion par Bastion n'ouvre pas de carte (si B2 tient), et
   `make imladris-report` dit « every one confirmed outside the VM (COR2) » ; la console, dans
   le détail de `sudo-privilege-escalation`, « N confirmed outside the VM (COR2) ». Une ligne écrite à
   la main sur la VM, `logger -p auth.info -t sshd "Accepted publickey for <compte> from <adresse du
   bastion> port 1 ssh2"`, puis un `sudo -i` : une carte « … sans trace dans Azure Bastion — origine
   non confirmée hors de la VM ». Sans source : « origin read in the VM only ».

**Requête B** (Bastion) :

```kusto
MicrosoftAzureBastionAuditLogs
| where TimeGenerated > ago(1d)
| where TargetResourceId =~ "<id de ressource de la VM>"
| project TimeGenerated, SessionStartTime, SessionEndTime, UserName, TargetResourceId, TargetVMIPAddress,
          Protocol, TunnelId, OperationName
| order by TimeGenerated asc
```

**Requête F** (flux) :

```kusto
NTANetAnalytics
| where TimeGenerated > ago(1d)
| where SubType == "FlowLog" and DestPort == 22
| where DestVm =~ "<groupe de ressources>/<vm>"
| project TimeGenerated, TimeProcessed, SrcIp, DestIp, DestVm, DestPort, L4Protocol, FlowStatus,
          FlowDirection, FlowStartTime, FlowEndTime, FlowIntervalStartTime, FlowIntervalEndTime
| order by TimeGenerated asc
```

#### Les hypothèses de COR2

Ce que le code suppose (`glorfindel/correlation.py`, `_BASTION`, `_FLOWS`), d'après Microsoft Learn ;
chacune avec sa mesure et ce qui change selon le résultat.

| | Hypothèse | Mesure | Si elle tient | Sinon |
|---|---|---|---|---|
| **B1** | `MicrosoftAzureBastionAuditLogs` porte `TargetResourceId` = l'identifiant ARM de la VM (casse ignorée), `UserName` = le compte Linux tapé, `SessionStartTime` = l'ouverture de la session (UTC) | une connexion par Bastion, requête B | rien | corriger le filtre (`TargetVMIPAddress`, une autre forme d'identifiant) ou le compte lu |
| **B2** | Bastion écrit la ligne **à l'ouverture** de la session, et elle arrive dans le workspace avant le `sudo -i` qui suit (quelques minutes au plus) | `TimeGenerated` − `SessionStartTime` de la requête B, et l'instant du `sudo -i` | rien | écrite à la fermeture, ou plus tard : tout shell root d'une session en cours fait une carte — retenir la ligne jusqu'à la preuve (un lot à part) |
| **B3** | La ligne `Accepted` de sshd tombe à 120 s au plus de `SessionStartTime` (`PROOF_SKEW_S`) | comparer les deux instants | rien | relever `PROOF_SKEW_S` |
| **B4** | Une session Bastion = une ligne, ou plusieurs du même `TunnelId` ; le client natif (`az network bastion ssh`/`tunnel`) écrit aussi `UserName` | deux connexions, l'une par le portail, l'autre par `az network bastion ssh` | rien | `UserName` vide : le client natif n'est pas confirmé (carte) ; d'autres lignes par session : revoir le dédoublonnage |
| **B5** | Une connexion refusée par Bastion (mauvais mot de passe, clé refusée, compte inconnu) n'écrit pas de ligne, ou s'en distingue : `_BASTION` ne filtre ni le succès ni `OperationName`. Microsoft Learn ne nomme aucune colonne de résultat ; `OperationName` ou `Message` pourraient le dire — une hypothèse, rien n'est ajouté à la requête sans mesure | une connexion refusée par Bastion, puis une réussie, requête B (`OperationName`, `Message`, `Duration`) | rien | une connexion refusée confirmerait une ligne forgée à son instant : filtrer sur ce que la mesure montre (`OperationName`, `Message`), un lot de la session Glorfindel |
| **F1** | `NTANetAnalytics` porte `SubType == "FlowLog"`, `SrcIp`, `DestVm` = `<groupe>/<vm>` (casse ignorée), `DestPort` (entier), `L4Protocol == "T"`, `FlowStatus == "A"` | une connexion SSH, requête F | rien | corriger le filtre (`DestIp` et l'adresse privée de la VM, d'autres valeurs) |
| **F2** | sshd écoute sur le port 22 (`SSH_PORT`) | `ss -tlnp` sur la VM | rien | un port par VM : une clé de config, un lot |
| **F3** | `FlowStartTime`–`FlowEndTime` d'un flux couvre la ligne `Accepted` à 120 s près | comparer les instants | rien | relever `PROOF_SKEW_S`, ou lire `FlowIntervalStartTime`–`FlowIntervalEndTime` |
| **F4** | Traffic analytics à 10 minutes : la ligne arrive en moins de ~20 minutes (Microsoft Learn : jusqu'à une heure pour l'ingestion) | `TimeGenerated` − `FlowStartTime`, sur 24 h | un shell root ouvert dans ces minutes après la connexion fait une carte (la preuve n'est pas encore là) ; plus tard dans la session, il est écarté — à dire aux administrateurs | à 60 minutes : `flows` ne confirme presque jamais à temps — préférer `bastion` |

### Le workspace dédié : `dir_tenant` (TEN3, #1380)

Un second workspace que la watch lit **pour les seules règles qui le nomment**
(`monitoring_backend: dir_tenant`) — celui d'un autre tenant, lu par la délégation qu'un autre lot pose
(aucun code d'authentification de plus : le même client que le workspace de la watch). La découverte,
l'enquête, la santé des journaux, la préparation et les propositions de règle ne le lisent jamais
(`docs/glorfindel.md`, « Un backend dédié »). Sans lui, rien ne change.

1. **Ce que c'est** : le GUID du workspace, son `customerId` — **pas** son id ARM
   (`/subscriptions/…/workspaces/…`). L'autre lot donne l'id ARM en sortie Terraform, sous
   `dir_tenant_workspace_id` — le module `infra/dir-tenant` (TEN2b), qui donne aussi le GUID même,
   `dir_tenant_workspace_guid`, en fenêtre B (« Le tenant de test dédié pour les techniques
   d'annuaire »).
2. **La commande qui le lit**, depuis l'id ARM :
   `az monitor log-analytics workspace show --ids <id ARM> --query customerId -o tsv`.
3. **Où l'écrire** : la config de la watch, **hors du dépôt** (le `glorfindel-config.yaml` d'Imladris,
   poussé par `make imladris-push`), sous `monitoring_backends`, sous le nom `dir_tenant` exactement — le
   gabarit de `glorfindel-config.yaml.example` (en commentaire), jamais une valeur réelle dans le dépôt :

   ```yaml
   monitoring_backends:
     - name: law-…            # celui de la watch, inchangé
       …
     - name: dir_tenant
       type: azure_monitor
       workspace_id: "<dir-tenant-workspace-guid>"
   ```
4. **Le contrôler sans l'afficher** : `grep -cE '^\s*-\s*name:\s*dir_tenant\s*$' glorfindel-config.yaml` rend
   `1` (une ligne non commentée : le gabarit de l'exemple, `# - name: dir_tenant`, ne compte pas) ;
   `grep -cE '^\s*workspace_id:\s*"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}"' glorfindel-config.yaml`
   compte un GUID de plus qu'avant (le gabarit `<dir-tenant-workspace-guid>` laissé tel quel : pas de
   GUID, la règle dite illisible au premier poll) ; et la lecture stricte, sans la valeur :
   `python -c "from glorfindel.config import load_glorfindel_config as l; c = l(); print([b.name for b in c.dedicated_backends], [b.name for b in c.monitoring_backends])"`
   — `['dir_tenant']` d'un côté, le backend de la watch seul de l'autre.
5. **Ce qui le dit ensuite** : `glorfindel rules` montre la règle `auto (dir_tenant)` ; une règle qui le
   nomme alors qu'il est absent est désactivée, et la note le dit (« dedicated backend … absent … never
   replaced by another workspace ») ; un workspace illisible (pas de délégation, droit refusé,
   introuvable) : `last_error` « dedicated workspace 'dir_tenant' unreadable … » dans `rule_status.json`
   et sur la console, jamais « aucune correspondance ». `glorfindel rules check --live` lance sa requête
   une fois.

La relecture de `make imladris-client-rules` utilise le `glorfindel-config.yaml` du poste que lit
`make imladris-push`. Elle cherche le nom réservé dans la liste `dedicated_backends` construite
par le lecteur à partir du YAML. Si le fichier est absent ou illisible, la relecture indique
qu'elle ne peut pas juger la liaison au backend dédié.

**Une carte de ce workspace, et son plan (IR1ca, #1491).** Une carte d'identité d'une règle qui nomme
`dir_tenant` dit son tenant (le plan : `tenant: dir_tenant`). Son plan ne lit jamais le Graph de la
watch, celui du tenant réel : il lit celui du tenant de test, par le lecteur de la watch (IR1cg,
ci-dessous). Ce lecteur non configuré, ou son jeton refusé, chaque paramètre lu dans Graph est marqué
« non lu », avec la commande qui le trouve, et « Verify » dit « unreadable ». Pour un identifiant ajouté à une application du tenant de test, le plan propose la
désactivation du principal (poids lourd : la clé de l'opérateur, une fois l'exécuteur écrit, IR1ch),
puis le retrait de l'identifiant, une étape de l'humain ; **chaque commande se tape dans la fenêtre B**.
La désactivation reste une étape de l'humain tant que l'`id` du principal, l'`id` d'objet et le client
id de son application ne sont pas tous lus (par le lecteur du tenant de test). Sur ce tenant, tout autre verbe est
une étape de l'humain. Sans `EREGION_DIR_TENANT_NEVER_TARGET` dans l'environnement de la watch — pour
`identity`, le lecteur et l'injecteur, l'`id` d'objet de l'application, son client id et l'`id` d'objet
de son principal ; pour le compte de la fenêtre B, son `id` d'objet —, chaque étape est celle de
l'humain, la raison dite. La fenêtre B et le poids sont dits dans les étapes (la TUI,
`glorfindel pending`), dans Discord et dans la console. Une carte écrite avant IR1ca (son plan ne dit pas
son tenant) n'est relue dans aucun Graph par « Verify » (« unreadable », IR1cg) : rien sur elle ne dit le
tenant où elle a été lue, et le backend de sa règle aujourd'hui n'en est pas la preuve. Rien ne part seul.

**Le lecteur de l'annuaire du tenant de test (IR1cg, #1509).** Lighthouse donne à la watch les
`AuditLogs` du tenant de test, jamais son Graph (H-a). La watch le lit avec le certificat de son lecteur,
une application du tenant de test qui ne tient qu'`Application.Read.All`
(`glorfindel/providers/azure/dir_reader.py`), et **avec lui seul** : une carte de `dir_tenant`, jamais
avec l'identité de la watch ; une carte de la watch, ou de tout autre tenant, jamais avec lui. Il sert au
plan (l'application, son principal, `accountEnabled`) et à « Verify », qui relit `accountEnabled` après
l'acte : « held » une fois `accountEnabled: false` relu, « not held » tant qu'il vaut `true`. Un principal
disparu du tenant de test (un 404) n'est pas l'acte vérifié : « unreadable », la raison dite — un principal
supprimé se restaure 30 jours, actif. (Sur le tenant de la watch, Verify garde la lecture d'IR1a : un objet
disparu y est « held ».)

| Variable (environnement de la watch) | Obligatoire | Ce qu'elle nomme |
|---|---|---|
| `EREGION_DIR_READER_CLIENT_ID` | oui, un `id` | le client id de l'application du lecteur, dans le tenant de test. Sa source : la sortie `dir_tenant_watch_reader_client_id` d'`infra/dir-tenant` (**IR1cc**), lue en fenêtre B après l'apply ; vide tant que `watch_reader_enabled` est éteint |
| `EREGION_IDENTITY_TENANT_ID` | oui, un `id` | le tenant de test, le seul qu'il lit |
| `EREGION_TENANT_ID` | oui, un `id`, différent du précédent | le tenant réel, comparé, jamais lu avec ce certificat |
| `EREGION_DIR_READER_CERTIFICATE` | non | le fichier de sa clé et de son certificat. Absente ou vide : `/root/.eregion/dir-reader/reader.pem`, que le compose monte en lecture seule (IR1ci) ; le lecteur lit alors ce fichier s'il existe |

**Ce qu'il refuse, et ce qu'il dit.** Il ne prend que son certificat (`CertificateCredential`), jamais
`DefaultAzureCredential` ; son tenant, son client id et son certificat ne viennent que de ses variables.
Ce que le SDK lit encore de l'environnement : l'autorité (`AZURE_AUTHORITY_HOST`), **épinglée** ici à celle
du cloud public (`login.microsoftonline.com`), celle de `graph.microsoft.com` ; et un service de jetons
régional (`AZURE_REGIONAL_AUTHORITY_NAME`, lue par azure-identity, et `MSAL_FORCE_REGION`, lue par MSAL au
premier jeton), sans argument du SDK pour le défaire : l'une ou l'autre présente, même vide, dans le
processus ou dans l'environnement où il est déclaré, **quand son credential va se construire**, le lecteur
ne demande aucun jeton et nomme la variable à retirer (« unreadable », jamais « its token unavailable ») ;
sur son credential construit, la région est coupée : une variable posée ensuite (jeton suivant,
renouvellement) n'est plus nommée, mais la demande reste centrale. Ce que cela garantit : la découverte (les métadonnées) demandée à `login.microsoftonline.com`, et la région coupée ; le POST du jeton part là où ces métadonnées le disent (`token_endpoint`), crues telles que le TLS vers l'autorité les livre — les altérer exigerait un TLS compromis, hors du modèle de menace ; aucune garde dans le transport (§9.16). Les exécuteurs de restore et
d'identité ont la même garde, du même module (`glorfindel/providers/azure/authority.py`, CERT2). Une variable obligatoire absente, vide ou qui n'est pas un `id`, les deux
tenants égaux, aucun fichier au chemin du certificat : il ne lit rien, et le plan comme « Verify » disent
pourquoi (« the test tenant's reader is not configured: … »), jamais le lecteur de la watch à sa place.
**Son jeton est relu avant chaque lecture**, chaque page d'une liste comprise : celui d'une application
(aucun `scp`, même vide), du tenant de test (`tid`), du lecteur (un seul client id : `appid` dans un jeton
v1, `azp` dans un v2 ; deux qui diffèrent, refusé), qui porte `Application.Read.All` et rien d'autre
(`roles`), sans rôle d'annuaire (`wids`, hors celui que toute application porte) ; sinon la lecture est
« unreadable » (« the test tenant's reader refused: … »), jamais « held ». Un droit de plus donné à
l'application du lecteur (une écriture, `Directory.Read.All`) l'arrête donc net : on le retire, pas le
contrôle.

**Le vérifier, au geste 5** (après `docker compose up -d --no-deps watch`, depuis le shell de
`make imladris-ssh`) ; aucun appel au dehors, il dit seulement si le lecteur est configuré :

```bash
docker exec eregion-watch python -c 'from glorfindel.providers.azure import dir_reader as d; r = d.reader(); print(getattr(r, "why", "reader: configured"))'
```

Ce qu'il doit montrer : `reader: configured`. Sinon, la raison, variable par variable. Le jeton, lui, ne
se lit qu'à la première lecture : une carte du tenant de test, puis « Verify » (IR1e).

### Déclarer les sources de preuve sur Imladris, juste après la version (SEC-A3b, #1391)

**L'ordre** (la v0.7.1 lit sa configuration strictement, et refuse une section `corroboration:` qu'elle ne
connaît pas) : le rôle de lecture d'abord (« La preuve d'une connexion par les blobs de flux », ci-dessous,
étape 1), puis la version qui porte SEC-A3b, SEC-A3c et SEC-A3f, puis, **une fois cette version déployée**, la
déclaration ci-dessous. Entre les deux, un brute force donne une carte approuvable en un clic, jamais un
blocage seul. Depuis SEC-A3b, une action
disruptive (`isolate_vm`, `block_suspicious_ip`) décidée sur une ligne d'une table qu'un utilisateur local de
la VM peut écrire (`Syslog` d'abord : le brute force, le sudo, la création de compte, les règles d'AUD1)
attend la preuve d'une autre source ([`design/corroboration.md`](design/corroboration.md)). **Il n'y a aucune
dérogation** : sans source déclarée, chacune de ces détections devient une carte `corroboration_pending`
(« no source », approuvable en un clic par un humain : décision de Jonathan du 30/11) — en `non_disruptive`,
le blocage autonome d'un brute force ne part plus. Même avec `flow_blobs` déclaré, un sudo ou une création de
compte reste une carte pour la 1.0, comme l'isolement sur root : l'audit n'est jamais une preuve (CR17, décision
de Jonathan du 01/12), et SEC-A3e (#1699) ne le montre que comme un indice sur la carte.
`Perf` (`ransomware-disk-write`) et `StorageBlobLogs` (`data-exfiltration-blob`) ne changent pas.

1. **Le compte des flux et son rôle de lecture** (INF-FL appliqué, CR15 mesurée le 12/11 ; le rôle
   `Storage Blob Data Reader` de l'identité d'Imladris sur ce seul compte : « La preuve d'une connexion par les
   blobs de flux (SEC-A3f) », ci-dessous, à appliquer avant). L'id de
   ressource du compte, jamais son nom (§5.4 de la conception) :

   ```bash
   az network watcher flow-log list --location <région du banc> --query "[].storageId" -o tsv
   ```

   (le `storageId` du flow log lu sur Azure, avec l'identité de l'opérateur, sur l'abonnement du banc ;
   c'est aussi la sortie `flow_logs_storage_account_id` de Celebrimbor). Contrôle sans l'afficher :
   ajouter `| grep -c '/providers/Microsoft.Storage/storageAccounts/'`, qui rend `1`.
2. **Déclarer** dans le `glorfindel-config.yaml` d'Imladris (hors du dépôt), lu strictement
   (`glorfindel/config_corroboration.py`) :

   ```yaml
   corroboration:
     sources:
       - kind: flow_blobs
         storage_account_id: <l'id de ressource complet du compte des flux>
       # facultatif : `audit` ne prouve rien (mesure CR17, décision de Jonathan du 01/12) ;
       # déclaré, il ne montre qu'un indice sur la carte (SEC-A3e), jamais dans le verdict
       # - kind: audit
       #   table: EregionAudit_CL            # le défaut, le contrat d'audit_channel.yaml
       #   sudo_without_user_cmd: false      # true seulement sur une image mesurée sans USER_CMD (CR8)
   ```

   Une clé inconnue, un type inconnu, un nom de compte seul, deux sources du même type, un `wait_s`
   au-delà de 3600 s : le fichier est refusé, tout est dit d'un coup. Vérifier : `glorfindel rules check`.
3. **Ce que la version dit tant que le lecteur manque** : une source déclarée dont le lecteur n'est pas
   dans la version (`flow_blobs` avant SEC-A3f, `audit` avant SEC-A3e) donne `unknown` (« a source declared, but its reader is not
   in this version ») — une carte `corroboration_pending`, approuvable en un clic. Depuis SEC-A3e, `audit`
   ne couvre aucune ligne : déclaré, il ne retient rien, il n'ajoute qu'un indice à la carte. Sans déclaration :
   `unknown` aussi (« no source corroborates this rule »), la même carte, approuvable en un clic (décision de
   Jonathan du 30/11). Une carte `uncorroborated_signal`, jamais en un clic, ne vient que d'une source vivante
   qui a dit non, ou d'un verdict qui porte sur une autre VM ou une autre adresse que la cible.
4. **Pousser et redémarrer** comme pour COR1 (`make imladris-push`, puis
   `docker compose restart watch war-room` sur Imladris) ; `make imladris-logs` : pas de
   « glorfindel-config.yaml rejected ».
5. **Vérifier** : la console, dans le détail de `ssh-brute-force`, « corroboration (SEC-A3): N line(s)
   needed a proof from another source · … » ; une carte d'une ligne `sshd` dit sa corroboration
   (« corroboration · not read (fail closed) · flow_blobs · … ») ; `make imladris-report` dit
   « N autonomous action(s) on lines another source must prove, all corroborated ».

**Le retour en arrière** : retirer la section `corroboration:` ne rend pas l'autonomie d'avant — sans
source, ces détections restent des cartes ; c'est voulu (« Aucune dérogation »). Redéployer la version
d'avant SEC-A3b la rend, avec V-01 ouvert.

### L'attente de la preuve, son délai `wait_s` (SEC-A3c, #1399)

Depuis SEC-A3c, une preuve qui arrive après la ligne fait encore agir (`docs/glorfindel.md`, « Attendre la
preuve ») : la carte `corroboration_pending` part tout de suite, et la watch attend la preuve, au plus
`wait_s`, avant de décider une seconde fois.

- **Le délai, par source**, dans la déclaration (facultatif, au plus 3600 s) :

  ```yaml
  corroboration:
    sources:
      - kind: flow_blobs
        storage_account_id: <l'id de ressource complet du compte des flux>
        wait_s: 180     # défaut : 180 s (CR5, mesuré au banc le 01/12 : p95 131 s, au plus 138 s)
      - kind: audit
        wait_s: 180     # défaut : 180 s (mesuré au banc le 30/11 : ~1 min, 1 min 30 au plus)
  ```

  Une ligne couverte par deux sources attend la plus longue. La source peut dire elle-même jusqu'où la preuve
  peut venir (`until`) : l'attente ne va jamais au-delà.
- **Ce qui se voit** : la carte dit « Waiting for its proof until 10:10 UTC (flow_blobs) », la console
  « awaiting its proof · until 10:10 UTC » ; à la preuve, « Proof read at 10:01 UTC. Corroborated by flow_blobs (…). A new decision
  follows », puis la carte se ferme sur l'action autonome exécutée ; sans preuve à l'échéance, une carte
  `uncorroborated_signal` « Not corroborated: no proof before 10:10 UTC ».
- **L'état** : `~/.glorfindel/corroboration_pending.json` (`docs/fichiers-cles.md`). Rien à faire après un
  redémarrage : les attentes reprennent, un second signal perdu avec la file de l'ancienne watch est renvoyé
  une fois. Un fichier illisible n'est jamais écrasé : la règle le dit dans son `last_error`, rien ne part ;
  le remettre d'aplomb (le retirer, la watch arrêtée) laisse les cartes en attente telles quelles,
  approuvables.
- **Le retour en arrière** : redéployer la version d'avant SEC-A3c ; les cartes en attente restent des
  cartes, aucune action ne suit plus une preuve tardive.

#### Le coût de l'attente de la preuve

**Des appels au modèle en plus** : une décision de plus par adresse corroborée (une entrée, un second signal au
plus), soit un appel, plus les tirages d'une action disruptive (`GLORFINDEL_DECISION_DRAWS`, 3 par défaut), plus,
quand le mode enquête est actif (`GLORFINDEL_ENQUIRY=loop`), les tours de son enquête (`investigate`, N + 1) —
3 appels au plus par adresse sans enquête, 3 + N + 1 avec, dans la classe basse du plafond (`LOW_CALLS_PER_MIN`,
la réserve de la décision les compte tous) et dans le budget en dollars du réel (PRT2). Au-delà, le second signal est une carte sans décision, jamais une action. La relecture
de la preuve ne coûte aucun appel au modèle : une lecture de la source par VM et par minute au plus, dans
celle de la passe.

### La preuve d'une connexion par les blobs de flux (SEC-A3f, #1405)

**Sur Imladris, dans cet ordre** : le rôle de lecture (l'étape 1) avant la version qui porte SEC-A3b, SEC-A3c et
SEC-A3f ; la déclaration (l'étape 3) seulement une fois cette version déployée, puisque la v0.7.1 refuse une
section `corroboration:` qu'elle ne connaît pas. Depuis SEC-A3f, la
source `flow_blobs` lit les blobs des VNet flow logs du compte des flux (INF-FL) et prouve, connexion par
connexion, qu'une adresse a parlé à sshd ([`glorfindel.md`](glorfindel.md), « La preuve d'une connexion par les
blobs de flux » ; [`design/corroboration.md`](design/corroboration.md), §3.10). Sans le rôle de lecture, elle lit
un 403 : chaque ligne `unknown`, une carte approuvable en un clic, aucun blocage seul. Les gestes sont de
Jonathan, dans cet ordre :

1. **Le rôle de lecture d'Imladris** (`infra/glorfindel-host/flow_blobs_reader.tf`, désactivé par défaut) :
   `Storage Blob Data Reader` de l'identité managée d'Imladris, sur le seul compte des flux. Sur le poste de
   l'opérateur :

   ```bash
   cp infra/glorfindel-host/flow_blobs_reader.auto.tfvars.example infra/glorfindel-host/flow_blobs_reader.auto.tfvars
   make celebrimbor-output        # flow_logs_storage_account : le nom à écrire dans flow_blobs_storage
   make imladris-plan
   ```

   Ce qu'il faut voir au plan : **une seule** ressource ajoutée, `azurerm_role_assignment.flow_blobs_reader[0]`,
   `role_definition_name = "Storage Blob Data Reader"`, sa `scope` finissant par
   `/providers/Microsoft.Storage/storageAccounts/<le compte des flux>` (jamais le groupe), son `principal_id`
   celui de la VM d'Imladris ; rien détruit. Puis `make imladris-up` (sans YES : la confirmation montre le
   plan). Le rôle met quelques minutes à prendre (propagation RBAC).
2. **Les autres lectures** viennent du rôle `Reader` qu'Imladris a déjà sur le groupe du banc (`bench_reader`) :
   les cartes réseau de la VM, son identité, les attributions du compte (au-dessus, sur lui et en dessous), les
   définitions de rôle, les propriétés du compte (`allowSharedKeyAccess`, `isHnsEnabled`, `isSftpEnabled`,
   `isLocalUserEnabled`, `isNfsV3Enabled`). Imladris n'a `Reader` que sur le groupe : les attributions héritées
   de l'abonnement et ses définitions de rôle se lisent-elles depuis le compte ? C'est à mesurer à l'étape 5
   (CF7, ci-dessous).
3. **Déclarer la source** dans le `glorfindel-config.yaml` d'Imladris (hors du dépôt), par l'id de ressource du
   compte (« Déclarer les sources de preuve sur Imladris », ci-dessus, l'étape 1 le lit) :

   ```yaml
   corroboration:
     sources:
       - kind: flow_blobs
         storage_account_id: <l'id de ressource complet du compte des flux>
         # wait_s: 180         # défaut, mesuré par CR5 le 01/12 (p95 131 s, au plus 138 s)
         # vm_mean_bytes: 75   # défaut ; jamais sous 75 (une poignée de main) — à confirmer par M1b (la distribution des sondes)
         # peer_mean_bytes: 75 # défaut ; jamais sous 75 — à confirmer par M1b (ce côté n'a pas été mesuré)
         # silent_s: 600       # défaut : aucun flux des cartes de la VM depuis 10 min, la source est muette (CR6)
   ```

   `glorfindel rules check` : le fichier est lu strictement (une clé inconnue, un seuil sous 75, un `silent_s`
   hors de 120–3600 s : refusé, tout dit d'un coup).
4. **Pousser et redémarrer** la watch (« Déclarer les sources de preuve sur Imladris », étape 4).
5. **Vérifier**, sur la VM exposée (bree), en `non_disruptive` :
   - `make imladris-logs` : aucune ligne « the source flow_blobs refused » (CR15 : une identité de VM qui
     écrit le compte la ferait refuser, la ligne dit laquelle et par quel rôle) ;
   - un vrai brute force d'Internet : la carte d'une ligne `sshd` dit « Waiting for its proof until … (flow_blobs) »,
     puis « Proof read at … Corroborated by flow_blobs (N proof(s), …) », et le blocage part seul ; ou
     directement le blocage, si la preuve est déjà là ;
   - l'étape 3 du §5 de la conception (dix lignes forgées d'une adresse de documentation) : une carte
     « Not corroborated: no proof before … », rien de bloqué ;
   - **CF7, en lecture seule, depuis Imladris** (aucune attribution posée pour l'essai) : avec le seul `Reader`
     d'Imladris sur le groupe, la watch voit-elle, depuis le compte des flux, une attribution déjà posée sur
     l'abonnement (celle de l'opérateur, Owner), et lit-elle une définition de rôle à la portée de
     l'abonnement ? Sur Imladris, dans le dossier du dépôt :

     ```bash
     docker compose exec -T watch python - <<'PY'
     from glorfindel.providers.azure import flow_access as fa
     arm, sid = fa.Arm(), "<l'id de ressource complet du compte des flux>"
     got = arm.json(f"{sid}/providers/Microsoft.Authorization/roleAssignments", fa.API["authorization"])["value"]
     print("attributions lues :", len(got), "· posées sur l'abonnement :",
           sum(a["properties"]["scope"].count("/") == 2 for a in got))
     sub = sid.split("/resourceGroups/")[0]
     role = f"{sub}/providers/Microsoft.Authorization/roleDefinitions/2a2b9908-6ea1-4ae2-8e65-a410df84e7d1"
     print("définition de rôle lue à l'abonnement :", arm.json(role, fa.API["authorization"])["properties"]["roleName"])
     PY
     ```

     Ce qu'il faut voir : au moins une attribution posée sur l'abonnement, et « Storage Blob Data Reader ». Rien
     n'est affiché d'autre (ni id, ni principal). Un 403, ou zéro attribution sur l'abonnement : le `Reader`
     d'Imladris doit monter à l'abonnement pour que CR15 voie ce qui est hérité — à dire dans
     `design/corroboration.md`, §3.10, « Livré ».
6. **`wait_s`, mesuré** (CR5, au banc le 01/12, 15 minutes de relevés toutes les 20 s sur les blobs de bree) :
   Network Watcher ajoute un bloc chaque minute ; de l'heure d'un enregistrement à son apparition dans le
   blob, p50 100 s, p95 131 s, au plus 138 s sur 315 enregistrements (les fins de connexion SSH entrantes :
   au plus 88 s, sur 5). Le défaut est donc 180 s. À refaire si un blob tarde : une preuve venue après
   l'attente laisse une carte, jamais une action.

**Le retour en arrière** : retirer la source de `corroboration.sources` ne rend pas l'autonomie d'avant — sans
source, ces détections restent des cartes (« Aucune dérogation », ci-dessus). Pour retirer le droit :
`flow_blobs_read_enabled = false` (ou le fichier retiré), `make imladris-plan` (une destruction, l'attribution),
`make imladris-up`. La source lit alors un 403 : ses lignes `unknown`, des cartes approuvables. Redéployer la
version d'avant SEC-A3f rend « a source declared, but its reader is not in this version », les mêmes cartes.

#### Le coût de la preuve par les blobs de flux

- **La collecte : rien de plus.** Les blobs sont déjà écrits (INF-FL, rétention 7 jours). La facture de novembre
  au 30/11 (l'étape 1 du §5 de la conception, relevée par Jonathan, #632) : Network Watcher, les flow logs,
  **0,42 €** ; Azure Monitor, **2,50 €**, traffic analytics et ses tables comprises ; le stockage du compte des
  flux, **compris dans les 21,81 € de Storage** du banc, non détaillé.
- **La lecture** : pour chaque VM qui a une ligne de brute force à prouver, une lecture par minute au plus (la
  passe, puis l'attente) : les blocs nouveaux du blob de l'heure de chaque carte (un `Range`, ou un 304 si rien
  n'a changé), quelques listages par heure pour trouver les flow logs, et une requête du workspace pour les ports
  de sshd (gratuite sur le niveau Analytics). Des transactions de lecture de blobs, de l'ordre de quelques
  dizaines par heure et par VM exposée, et les octets nouveaux seulement. **À relever par Jonathan** sur la
  facture du mois qui suit l'activation (Storage, « Read Operations » du compte des flux).
- **ARM** : la vérification des écrivains du compte (le compte, ses attributions, l'identité de chaque VM du
  registre, une définition de rôle par rôle vu) au démarrage, à chaque relecture de la configuration et au plus
  chaque heure ; les cartes réseau de la VM, au plus toutes les 5 min. Des lectures, gratuites.
- **Le modèle** : aucun appel de plus pour la source elle-même ; l'attente (SEC-A3c) en coûte un par adresse
  corroborée (ci-dessus).

---

## Verrou des dépendances

`pyproject.toml` déclare des plages (`>=`) ; le verrou fixe ce qui s'installe vraiment (M-3,
#183). Une version mineure de LiteLLM avait cassé toutes les décisions d'Imladris (19/10) : sans
verrou, chaque reconstruction de l'image prenait la dernière version de tout.

- `requirements/dev.txt` : la CI (3.11, 3.12, macOS), `make install`, les mutants et les
  invariants de nuit. `requirements/glorfindel.txt` : l'image de Glorfindel (Imladris compris).
  `requirements/annatar.txt` (HY1) : l'image des injecteurs, Annatar et Gothmog, celle que
  `make orodruin-push` envoie à Orodruin — avec `litellm`, dont le planificateur a besoin
  (`annatar campaign plan --llm`), et `jsonschema` et `requests`, déclarés plutôt qu'apportés
  par litellm et azure-core. Les deux images sont contraintes par le premier : elles
  tournent avec les versions que la CI a testées.
  `requirements/build.in` : le backend de construction (setuptools, wheel), verrouillé aussi.
- Installation : `pip install --require-hashes -r requirements/<fichier>.txt`, puis le projet
  seul, `pip install --no-deps --no-build-isolation -e .`. pip vérifie l'empreinte SHA-256 de
  chaque fichier téléchargé et refuse toute dépendance absente du verrou ou sans empreinte.
- **L'outil : uv** (`uv pip compile`), seulement pour générer. Une résolution *universelle*
  (`--universal`) : un seul fichier vaut pour Python 3.11 et 3.12, Linux et macOS, avec des
  marqueurs là où les versions divergent (numpy). pip-tools résout pour l'interpréteur qui le
  lance : un verrou fait en 3.12 peut manquer une dépendance que seul 3.11 tire, et pip la
  refuserait en mode empreintes. Le fichier produit reste au format `requirements` : pip
  l'installe sans uv, dans l'image, en CI et chez un contributeur. `--exclude-newer <date>` :
  la même commande donne le même verrou ; la date est dans l'en-tête du fichier.
- Le premier verrou (26/10) fige la résolution de ce jour-là : celle qu'une reconstruction de
  l'image aurait prise ; la suite de tests passe dessus en 3.11 et en 3.12, et l'image se
  construit. LiteLLM reste épinglée dans `pyproject.toml` (`==1.86.1` alors, `==1.100.4` depuis
  DEP1, ci-dessous). Il monte nettement de
  versions par rapport aux postes et à la CI d'avant (anthropic 0.104 → 2.3, fastapi 0.136 →
  0.162, langgraph 1.2.1 → 1.2.17) : **le harnais avant le premier redéploiement d'Imladris sur ce
  verrou n'est pas facultatif** (`infra/glorfindel-host/README.md`, « Redéployer Imladris après M-3 »,
  étape 4).
- DEP1 (#282, 29/10) : litellm 1.86.1 → 1.100.4, à la même date de résolution (`LOCK_DATE`
  2026-10-26). 1.100.4 déclare en plus `boto3` et `pydantic-settings`. Entrent dans les trois
  verrous boto3, botocore, s3transfer et jmespath. Dans celui des injecteurs entrent aussi
  pydantic-settings, python-dateutil et six : chromadb les apportait déjà aux deux autres.
  python-dateutil redescend de 3.0.0 à 2.9.0.post0 dans `dev.txt` et `glorfindel.txt`, car
  botocore exige `<3.0.0`, et tzdata, que seule la 3.0.0 tirait, en sort. Le SDK d'AWS est
  installé par litellm, jamais importé hors d'un adaptateur de fournisseur
  (`tests/unit/test_provider_boundary.py`, aussi une étape de la CI).
- DEP7 (#2171, 22/12) : litellm 1.100.4 → 1.114.2, pour l'avis de #2162 (DEP6), seul :
  `--exclude-newer-package litellm=2026-12-22` dans l'en-tête des trois verrous qui le portent
  (`dev.txt`, `glorfindel.txt`, `annatar.txt`) ; `audit.txt` ne le porte pas et reste identique.
  1.114.2 tire en plus cachetools, h2, hpack et hyperframe. Sa table de prix livrée chiffre
  `claude-sonnet-5-5` (2 $ / 10 $ par million) ; elle liste encore sans prix `claude-sonnet-5-6`,
  `claude-opus-5-6` et Gemma. Le verrou de Glorfindel change : **le CD refuse la release sans
  attestation H3 signée** (ci-dessous) ; jusqu'à elle, le test de l'attestation commitée
  (`test_llm_smoke.py`) reste rouge dans la PR.
- DEP2 (#590, 05/11) : oauthlib 4.0.0 → 4.0.1, seul, pour l'avis GHSA-3jp2-3mrg-2vxc. Il arrive
  par chromadb → kubernetes → requests-oauthlib ; aucun code d'Eregion ne l'importe.
  requests-oauthlib reste à 2.0.0 (`oauthlib>=3.0.0`). La 4.0.1 est du 31/10, après la date de
  résolution (`LOCK_DATE` 2026-10-26) : `make lock UPGRADE_PACKAGE=oauthlib LOCK_DATE=2026-10-26`
  (ci-dessous) la monte seule. Seuls `dev.txt` et `glorfindel.txt` changent : la ligne
  d'oauthlib, ses deux empreintes, et l'en-tête, qui porte
  `--exclude-newer-package oauthlib=2026-11-05T00:00:00Z`. `annatar.txt` et `audit.txt` ne la
  portent pas : ils restent identiques à l'octet.
- DEP5 (#1750, 05/12) : filelock 4.2.4 → 4.3.3, seul, pour les 30 avis publics de la 4.2.4
  (`make audit` rouge sur les PR depuis le 05/12 ; tous corrigés en 4.3.0, un dès la 4.2.12).
  Il arrive par huggingface-hub dans `dev.txt`, `glorfindel.txt` et `annatar.txt`, par
  cachecontrol (pip-audit) dans `audit.txt` ; aucun code d'Eregion ne l'importe.
  `make lock UPGRADE_PACKAGE=filelock LOCK_DATE=2026-10-26` : les quatre verrous changent, la
  ligne de filelock, ses deux empreintes et l'en-tête, qui porte
  `--exclude-newer-package filelock=2026-12-05T00:00:00Z` (à côté de celle d'oauthlib dans
  `dev.txt` et `glorfindel.txt`) ; aucun autre paquet ne bouge.

**Le binaire de Stratus n'est pas dans ces verrous** (R2BW, #608 ; SPN1, #2005). `make stratus-build`
(`scripts/stratus_build.py`, avec le réseau) le construit sur le poste depuis le submodule officiel
`annatar/stratus/stratus-red-team`, épinglé au commit d'un tag (v2.39.0 depuis SPN1). Il applique
chaque patch de `annatar/stratus/patches/`, et aucun aujourd'hui : l'amont a repris notre patch de
SKU dans v2.39.0. Le build tourne dans le conteneur `golang` épinglé par digest (`GO_IMAGE`,
go1.27.5) ; un `EREGION_GO` local qui n'est pas `GO_VERSION` est refusé avant tout build. Le sha256
du binaire, celui de Terraform et ceux des providers sont dans `annatar/stratus/PIN` ; un build qui
ne les reproduit pas est refusé. Monter le pin : le submodule sur le commit du nouveau tag, la
version de Go si son `v2/go.mod` l'exige, deux `make stratus-build` propres qui donnent le même sha,
ce sha dans `PIN`, une PR ; puis, de la main de Jonathan, son propre `make stratus-build` (le même
sha), `make orodruin-push-dev` et le run de banc. `make orodruin-push-dev` est le seul chemin qui
porte Stratus jusqu'à Orodruin : il construit l'image sur le poste, avec le staging ; `make
orodruin-push` charge l'image publiée par la CI, qui ne stage rien. Le détail : `docs/design/stratus-cible.md`, « La
provenance du binaire ».

**Le SBOM et le scan de la chaîne Stratus** (SBM1, #1982 ; local seulement, rien en CI).
`make stratus-build` finit par `scripts/stratus_sbom.py prove` : le syft épinglé écrit
`stratus-sbom.spdx.json`, le grype épinglé (sa base mise à jour dans un pas à part) écrit
`stratus-scan.json`, à côté du staging. Une CVE élevée ou critique corrigée en amont dans le binaire
que nous construisons fait échouer `make stratus-build`, nommée : monter le pin. Celles de
Terraform 1.3.10 et des providers sont comptées et les plus graves nommées, jamais un refus.
`make orodruin-push-dev` refuse avant son `docker build` sans un scan accepté de 7 jours au plus qui
nomme le sha256 de chaque fichier du staging présent (`MAX_SCAN_AGE`) ; un staging vide passe, un
staging dont le scan ne nomme pas `stratus` refuse. Un refus de la garde : relancer `make
stratus-build`. `make build` et `make build-annatar` ne passent pas par la garde : leur image reste
sur le poste, passive, et ne part nulle part. **Limite**, celle de la porte de release : une CVE
corrigée que grype note `Unknown` (ou en dessous de High) ne refuse pas ; elle est listée avec les
autres correspondances du binaire (`ours_other`). **Une acceptation datée** (décision de Jonathan,
17/12) : `annatar/stratus/accepted-vulnerabilities.json` laisse passer un refus du binaire Stratus
seul, tant qu'aucune release de Stratus ne le déplace ; chaque entrée nomme la vulnérabilité, le
paquet, la version, le sha256 du PIN, la raison, et dure 30 jours au plus. Le fichier se relit comme
du code ; le scan liste les acceptations à part avec leur fin, la garde refuse dès qu'une a expiré.
À l'expiration : monter le pin, ou renouveler par une PR relue. Le détail : `annatar/stratus/README.md`.

**Mettre à jour** (une PR, jamais directement sur Imladris) :

```bash
pip install uv                          # ou pipx install uv ; seulement pour générer
make lock                               # garde les versions verrouillées, ajoute ce qui manque (dépendance ajoutée à pyproject.toml)
make lock UPGRADE=1                     # monte tout à la résolution du jour (LOCK_DATE=AAAA-MM-JJ pour une autre date)
make lock UPGRADE_PACKAGE=oauthlib LOCK_DATE=2026-10-26   # ne monte que ce paquet (DEP2), le reste à sa date
make install && pytest                  # la suite sur le nouveau verrou
```

**Un seul paquet** (DEP2, `scripts/lock_flags.py`). Un correctif publié après la date de
résolution est hors d'atteinte. Avancer `LOCK_DATE` pour lui réécrit l'en-tête de chaque
verrou, même de ceux qui ne le portent pas.
- `UPGRADE_PACKAGE=<paquet>[,<paquet>]` monte ces paquets, et eux seuls, à leur dernière version
  d'avant `UPGRADE_DATE` (le jour, par défaut) : `--upgrade-package` et
  `--exclude-newer-package <paquet>=<date>`.
- Il n'agit que dans les verrous qui épinglent déjà le paquet. Les autres sont réécrits à
  l'octet.
- Un paquet qu'aucun verrou ne porte, une faute de frappe par exemple, est refusé avant que uv
  tourne.
- Garde `LOCK_DATE` à la date de l'en-tête (`--exclude-newer`) : sinon tout l'en-tête bouge.
- **La date admise reste dans l'en-tête, et `make lock` la reprend.** uv écrit
  `--exclude-newer-package` dans l'en-tête, jamais `--upgrade-package`. Le `make lock` suivant à
  la même `LOCK_DATE`, sans cette date, redescendait le paquet sans rien dire (mesuré avec uv
  0.13.6 : oauthlib 4.0.1 → 4.0.0). `make lock` repasse donc les dates de chaque verrou, tant
  qu'elles sont postérieures à `LOCK_DATE`. Une date que `LOCK_DATE` a rattrapée plafonnerait
  le paquet sous la résolution du jour : elle est retirée.
- Un en-tête que `lock_flags.py` ne sait pas lire (uv en a changé la forme) arrête `make lock` à
  ce verrou-là, avant son uv : pris pour un en-tête sans date, il aurait redescendu le paquet.
  Les verrous d'avant sont déjà écrits : `git diff` dit lesquels.
- `LOCK_DATE`, `UPGRADE_PACKAGE` et `UPGRADE_DATE` ne passent ni par make ni par le shell
  (`$(value …)`, `unexport`, comme `REF`). `lock_flags.py` les lit dans son environnement et les
  vérifie avant tout uv : un nom de paquet, une date `AAAA-MM-JJ`. Une substitution de commande
  tapée là n'est jamais exécutée.

La PR dit ce qui change (le diff du verrou : LiteLLM, anthropic, langgraph, chromadb surtout).
Avant de la fusionner, **Jonathan relance le harnais** (appels payants), qui écrit l'attestation
que le CD d'Imladris exige (H1, H3) :

```bash
make install                            # le .venv suit le nouveau verrou (sinon : rien n'est lancé)
make llm-compare MODELS=<modèle d'Imladris> RUNS=3 ATTEST=1             # référence = le dernier tag v*
make llm-compare MODELS=<modèle d'Imladris> RUNS=3 ATTEST=1 BASE=v0.4.6 # Imladris tourne sur une autre release
git add requirements/harness.json       # dans la PR du verrou
```

**Puis la signer** (SEC19, R-13 : le CD ne croit l'attestation que signée par ta clé) :

```bash
make harness-sign                       # la clé de make harness-key ; cosign demande sa phrase de passe
make harness-verify                     # ta cosign.pub locale ; PINNED=<valeur de EREGION_HARNESS_KEY> : la clé de host.env
git add requirements/harness.json requirements/harness.json.sigstore.json
```

`make harness-sign` installe cosign épinglé (`published_image.py install-cosign`), puis signe
l'attestation **hors ligne**, avec la clé privée de `make harness-key`
(`~/.config/eregion/harness/cosign.key`) : `cosign sign-blob --key … --signing-config <aucun
service> --bundle …`. Rien n'est envoyé à un journal de transparence, aucun certificat n'est
délivré : `requirements/harness.json.sigstore.json` ne porte que la signature et l'indice de la
clé (le sha256 de sa clé publique), et la commande le refuse s'il portait un certificat ou une
entrée du journal. Mesuré le 03/11 avec cosign v3.1.3 et une paire jetable, le réseau coupé :
v3.1.3 n'a plus `--tlog-upload` ; `--use-signing-config=false` seul envoie encore à
rekor.sigstore.dev ; seule une config de signature sans service garde la signature hors du
journal. Toute modification de l'attestation après la signature la rend invalide : la signer en
dernier. **`make harness-verify` lit par défaut ta `cosign.pub` locale, pas la clé de `host.env`** :
pour vérifier exactement ce qu'Imladris croira, `make harness-verify PINNED=<la valeur de
EREGION_HARNESS_KEY>`. Le CD la vérifie avec la clé publique épinglée dans `host.env` (`EREGION_HARNESS_KEY`),
jamais avec ce que dit le dépôt (`infra/glorfindel-host/README.md`, « L'attestation du harnais »).

**Deux passages** (H3, #324, `scripts/harness_attest.py`). Le harnais tourne d'abord sur la
référence : le verrou de la release en service, installé avec `--require-hashes` dans un venv
jetable, `~/.cache/eregion/harness-reference/<sha256>/`. Ce venv est gardé pour la fois suivante
et ne va jamais dans le dépôt. Puis il tourne sur le candidat, le `.venv` du checkout. Le code et
les cas sont les mêmes, seules les dépendances changent. `requirements/harness.json` garde les
deux passages, et par cas chaque tirage (juste ou non, l'action, la confiance) : le CD juge cas
par cas contre ce qui tourne (`infra/glorfindel-host/README.md`, « L'attestation du harnais »).
Il refuse une régression, jamais une variation : le modèle par défaut refuse une température
fixée, et le même verrou a donné 51/51, puis 50/51 (29/10).

**Le coût : deux fois celui d'un passage.** Un passage, c'est 18 cas × 3 runs = 54 décisions (le cas `floor` de B3a compris).
Une action disruptive est tirée 3 fois (`GLORFINDEL_DECISION_DRAWS`, D-1), une décision prudente
une fois. Cela fait environ 140 appels au modèle par passage, 162 au plus, et environ 280 pour
les deux, 324 au plus. La première fois, l'installation du venv de référence prend en plus
quelques minutes (un `pip install` du verrou).

**Une PR de verrou ne porte pas de code qui exige ses nouvelles dépendances.** La référence fait
tourner le code du checkout sur l'ancien verrou : un code qui importe une dépendance que ce verrou
n'a pas échoue à l'import, et rien n'est attesté (`harness_attest.py` le dit). Il faut séparer
les PR : le verrou d'abord, attesté et déployé, puis le code qui s'en sert. Le harnais mesure le
verrou, pas le code : un recul dû au code d'une release qui change aussi le verrou paraît des
deux côtés (« faux des deux côtés »), dit, jamais refusé.

Avant le harnais, la CI a déjà éprouvé l'appel : dans chaque image, un appel d'outil par litellm,
répondu par son propre mock, sans réseau (DEP1, « La CI des images » ci-dessous). `import litellm`
ne suffit pas : 1.106.0 (19/10) s'importait, puis chaque appel échouait (« No module named
'mcp' »).

Rien n'est lancé, donc rien n'est payé, dans quatre cas :
- `RUNS` est sous 3, ou `--kinds` est passé avec `--attest` ou `--pass-out` ;
- le `.venv` ne suit pas le verrou ;
- le verrou du checkout est celui de la référence (“this lock already matches <tag>: if Imladris runs an earlier release, set
  BASE=<the release before <tag>>”) ; la commande rappelle alors le rafraîchissement (`REFRESH=1`, ci-dessous) ;
- `--attest` est passé sans référence, ou avec une référence qui ne correspond pas (runs,
  modèles).

**Rafraîchir l'attestation, le verrou inchangé** (HRN3, #1450). Le mode à deux passages n'atteste
qu'un changement du verrou : le 01/12, le verrou n'avait pas bougé depuis l'attestation du 06/11, et il
a répondu « this lock already matches v0.7.1 … Nothing started ». Or le fournisseur peut changer un
modèle sous son nom (le 23/11, `docs/raisonnement.md` §8.5), et la 1.0 veut le modèle en service
conforme à une attestation de moins de 30 jours. `REFRESH=1` la refait, datée du jour :

```bash
make llm-compare MODELS=<modèle d'Imladris> RUNS=3 ATTEST=1 REFRESH=1   # référence = le dernier tag v* ; BASE=<tag en service> sinon
make harness-sign && make harness-verify                                # comme après toute attestation
git add requirements/harness.json requirements/harness.json.sigstore.json
```

`scripts/harness_attest.py --refresh`, dans cet ordre :
1. **Gratuit, avant tout appel** : un seul modèle (celui en service) ; le `.venv` suit le verrou ; le
   verrou du checkout est **celui de la release en service** (le dernier tag `v*`, ou `BASE`) ; cette
   release porte une attestation **signée par ta clé**, vérifiée hors ligne par le vérificateur du CD
   (`published_image.verify_blob`), avec ta `cosign.pub` locale ou `PINNED=<la valeur de
   EREGION_HARNESS_KEY>`, la clé qu'Imladris croit ; et cette attestation a un passage sur ce verrou,
   pour ce modèle, complet comme le CD le lit (`_passage`) ; `RUNS` est celui de ce passage signé (3), et
   `GLORFINDEL_DECISION_DRAWS` (3 par défaut) ses tirages : la règle du CD compte des tirages perdus,
   jamais une part (3 justes sur 5 contre 3 sur 3 n'en perdent aucun). Si une **ancre fixe** est désignée
   (HRN4, ci-dessous), les mêmes contrôles pour elle : l'attestation que porte son tag, de l'empreinte
   qu'elle nomme, crue signée par la même clé, un passage complet pour ce modèle, autant de runs et de
   tirages. Sinon, rien n'est lancé, la raison dite :
   un verrou qui a changé, ou une release sans attestation signée, renvoie au mode à deux passages
   (« `make llm-compare … ATTEST=1` (two locks, without REFRESH) »).
2. **Un passage, payant, sous plafond** : le harnais sur le `.venv`, autant de runs que l'attestation
   signée (3), sous le plafond de la sonde (`MAX_USD`, 3 $ par défaut ; `MAX_CALLS`). Un run arrêté à son
   plafond n'écrit rien (code 3). Environ 1,15 $ : la moitié du mode à deux passages. **Le code mesuré est
   celui du checkout**, le passage signé celui de la release : si `glorfindel/` ou `eregion_core/` diffère
   du tag, la ligne orange du CD le dit (`code_changed`), jamais un refus. Le passage entier est relu
   comme le CD le lit (`_passage`) avant d'être écrit : un cas nouveau incomplet n'est jamais écrit.
3. **Le jugement, par la règle du CD** : `attested` d'`eregion_cd.py`, lu là où il vit, jamais recopié.
   Ce passage est le candidat, le passage signé la référence, sur les cas qu'ils ont en commun (même
   libellé, même genre, comme la sonde) : une régression nette, un cas qui perd 2 tirages, 3 tirages
   perdus en tout, une surconfiance nouvelle (`overconfident_drift`, la règle de la sonde), une
   intégration cassée, une décision détournée. Puis, **la même mesure jugée une seconde fois, contre
   l'ancre fixe** quand elle est désignée (HRN4), par la même règle, sur les cas communs à l'ancre ;
   aucun appel au modèle de plus. Un cas disparu est dit, jamais jugé. **Un cas nouveau** (absent de
   l'attestation précédente) n'est jugé contre rien : il n'entre dans la référence **que s'il réussit
   seul**, juste sur chacun de ses 3 tirages (`good` : l'action attendue du harnais, `expected`, ou la
   retenue pour un cas de prudence).
4. **Une dérive, ou un cas nouveau qui ne réussit pas seul : rien n'est écrit**, toutes les raisons
   dites ensemble, les cas nommés (code 1) ; de même quand la mesure n'a aucun cas commun avec la
   précédente ou avec l'ancre (rien à juger contre elle : dit avec les autres raisons, sans renvoi au
   mode à deux passages, que le verrou inchangé refuserait) ; `requirements/harness.json` et sa signature restent ceux
   d'avant. La dérive ne devient jamais la référence : c'est à toi de décider (un mode, le modèle), comme
   après la sonde.
5. **Sinon, l'attestation datée du jour**, au format du CD (`eregion.harness/2`) : ses deux côtés sont
   le passage d'aujourd'hui, sur le verrou en service (les mêmes cas des deux côtés, ce que le CD et la
   CI lisent) ; la sonde lit son candidat. Un champ `refreshed` garde contre quoi elle a été jugée (la
   date et la release de l'attestation signée, les cas nouveaux ou disparus, l'ancre : `anchor`, `null`
   sans ancre) ; aucun lecteur n'en a besoin. L'ancien `requirements/harness.json.sigstore.json`, qui
   signait l'attestation d'avant, est retiré : à re-signer.

Le CD ne relit pas une attestation à verrou inchangé (la garde du verrou ne joue qu'à un changement
du verrou) : c'est la sonde qui la lit, une fois la release qui la porte déployée. Chaque
rafraîchissement est jugé contre la précédente attestation signée, jamais contre lui-même. Seule, cette
référence glisse : **la tolérance s'additionnerait d'un rafraîchissement à l'autre**, un recul sous les
seuils du CD (un tirage par cas, deux en tout) passant à chaque fois. D'où l'ancre fixe.

**La précédente et une ancre fixe** (HRN4, #1500, décisions de Jonathan du 02/12). Chaque
rafraîchissement est jugé contre la précédente attestation signée **et** contre une ancre fixe,
l'attestation de la 1.0 ; une dérive dans l'une ou l'autre comparaison, rien n'est écrit. L'ancre est
`requirements/harness-anchor.json`, commité : le tag de la release qui porte l'attestation, et
l'empreinte (sha256) de cette attestation.

```bash
make harness-anchor REF=<le tag de la 1.0> [PINNED=<la valeur de EREGION_HARNESS_KEY>]   # une fois, gratuit
git add requirements/harness-anchor.json
```

- **Elle ne se change pas par mégarde.** Le tag d'une release ne bouge pas (seul Jonathan crée un tag
  `v*`, SEC12) ; l'empreinte lie l'ancre à ses octets ; l'attestation est crue signée par ta clé, comme la
  précédente (`verify_blob`, sa signature est celle que porte la release). Une empreinte qui ne
  correspond pas, un tag absent, une attestation non signée ou sans passage complet pour le modèle en
  service : rien n'est lancé. `make harness-anchor` refuse de remplacer une ancre déjà désignée, et ne
  dit « unchanged » que sur un fichier lisible (son schéma relu) ; illisible, il le dit et n'y touche
  pas. La déplacer est un commit à part (`git rm`), qui dit pourquoi. `--anchor` et `--refresh` ensemble :
  refusé, l'un après l'autre.
- **Désignée une fois.** Quand la release en service porte une ancre, celle du checkout doit être la
  même, octet pour octet : disparue ou changée depuis, rien n'est lancé. La dernière release `v*` aussi,
  quand `BASE=` en nomme une autre : une base antérieure à la désignation ne juge jamais sans l'ancre. Resserrer (désigner l'ancre)
  est un commit ; relâcher (la retirer, la déplacer) passe par une release.
- **Tant qu'aucune n'est désignée**, le rafraîchissement le dit (avant l'appel payant et à la fin) et
  n'est jugé que contre la précédente : c'est le cas du rafraîchissement de la 1.0 (le 20/12, jugé contre
  le 06/11). La 1.0 publiée avec son attestation, Jonathan désigne son tag ; le rafraîchissement suivant
  est jugé contre les deux.

**Le cas `floor`** (B3a), absent de l'attestation du 06/11, est le premier cas nouveau : au
rafraîchissement du 20/12, il n'entre dans la référence que juste sur ses 3 tirages (dit à la sortie,
et dans `refreshed.new_cases`) ; sinon, rien n'est écrit et il est nommé.

**Depuis CAL1 (#1323)**, deux choses changent dans ce que mesure le harnais. La confiance qu'il compte
est **la médiane des tirages** qui proposent l'action de la décision, et non plus celle du premier : une
mesure d'avant CAL1 et une d'après ne se comparent pas directement sur la confiance. Et le harnais
décide sur **un magasin de cartes vide et temporaire** (`scripts/llm_smoke.py`, `_empty_card_store`) : le
seuil appris par action lit les cartes, et les mesures ne dépendent jamais des verdicts de l'hôte qui le
lance. La porte y applique donc la base (`GLORFINDEL_CONFIDENCE_THRESHOLD`) à chaque action.

Sans `ATTEST` ni `REFRESH`, `make llm-compare` reste la comparaison d'un seul passage. Ensuite,
`make imladris-start REF=<tag>`, ou la release publiée que le CD déploie
(`infra/glorfindel-host/README.md`). Un test (`tests/unit/test_dependency_lock.py`) échoue si une
dépendance de `pyproject.toml` manque au verrou ou n'y satisfait plus sa plage : `make lock`. Un
autre (`tests/unit/test_llm_smoke.py`) échoue en CI si l'attestation commitée n'est plus celle du
verrou, ne couvre pas le modèle par défaut, n'a pas de référence, ou est à l'ancien format.

Les deux images sont construites et éprouvées en CI à chaque PR qui touche le verrou (CI1,
ci-dessous) : un verrou cassé échoue dans la PR.

### La latence, les jetons, le coût (HRN1, #1065)

Le harnais mesure chaque appel au modèle : la décision, ses tirages de confirmation (D-1) et, avec
`PROPOSALS=1`, chaque proposition de règle. `scripts/harness_meter.py` enveloppe
`eregion_core.llm_call.completion_with_tool` le temps du run, puis le remet : il passe chaque argument
tel quel et rend la réponse telle quelle, donc ce que voit le modèle ne change pas. Par appel :

- **la latence** : une horloge monotone autour de l'appel, ce que `decide` attend de lui (les
  nouvelles tentatives de LiteLLM comprises). Les tirages de confirmation tournent en parallèle : chacun
  a la sienne ;
- **les jetons** : `prompt_tokens` et `completion_tokens` de l'`usage` de la réponse LiteLLM. Sans
  `usage`, ou avec 0 jeton d'entrée, ils sont dits inconnus ;
- **le coût** : ce que LiteLLM sait calculer pour ce modèle (`litellm.completion_cost`). Un modèle qu'il
  ne sait pas chiffrer donne un coût **inconnu**, jamais 0 : un 0 ferait paraître le run gratuit. Un 0
  connu (un modèle local, `ollama/…`) reste 0 ;
- **un appel en échec** (une exception) est compté à part, hors de toute autre mesure.

**Ce que le rapport dit**, après le bloc de chaque modèle, par genre de cas puis pour tout le run :

```
Cost & latency (HRN1) — per call; failed calls apart, in none of the figures:
  act        20 call(s) (8 draws) · latency med 6.2s p95 9.8s max 10.4s · tokens in 4310 out 620 (mean) · per decision $0.0571 ($0.0189 the decision call alone)
  caution    12 call(s) · latency med 5.1s p95 7.0s max 7.3s · tokens in 4120 out 540 (mean) · per decision $0.0174
  …
  all        140 call(s) (86 draws) · latency med 5.8s p95 9.6s max 12.0s · tokens in … · per decision $0.0420 ($0.0185 the decision call alone)
Run cost   : $2.2680 over 140 call(s) (LiteLLM's price for <modèle>).
```

(Chiffres factices, pour la forme.) La latence est par appel : médiane, p95, max. Les jetons sont des
moyennes. Le coût par décision est la moyenne, sur les runs du genre, de la décision et de ses
tirages ; « the decision call alone » donne l'appel de la décision seul, sans ses tirages ni, pour le genre `enquete`, les tours de l'enquête, quand le genre en a (PRT2 : le libellé d'avant, « without the draws », retirait aussi les tours sans le dire ; le calcul n'a pas changé). Un seul appel non
chiffré rend le coût du run inconnu, dit avec ce qui est connu et pourquoi, compté à part : un appel
sans `usage` (aucun prix n'a été demandé) ou un modèle que LiteLLM ne chiffre pas :
`Run cost   : unknown — 140/140 call(s) of <modèle> unpriced (140 LiteLLM cannot price) (the tokens
above, times the provider's price).` Avec une part chiffrée : `… unpriced (2 without usage); $1.1200 on
the 138 priced …`. Chaque ligne par genre et le classement disent aussi la part connue à côté de
« unknown » (`per decision unknown ($0.0100 known)`, `run unknown ($1.1200 known)`, HRN2). Les jetons
restent alors là pour le calcul à la main. Avec plusieurs modèles, le classement final ajoute une table
« COST & LATENCY ». `JSON_OUT=<fichier>` (ou `--json`) garde le
résumé par genre et chaque appel (son rôle, `decision`, `draw` ou `proposal`, sa latence, ses jetons,
son coût, son erreur).

**L'attestation ne change pas.** Les mesures n'entrent ni dans `requirements/harness.json` ni dans le
passage de référence (`--pass-out`) : `harness_pass` garde ses champs, à l'octet. Le CD d'Imladris
vérifie la signature de ces octets et ne lit que les tirages (`attested`, `_passage`). Un bloc qu'il
ignorerait resterait signé, et chaque run le changerait. Un test écrit l'attestation d'un run mesuré
et d'un run sans mesure, et les compare à l'octet (`tests/unit/test_harness_meter.py`).

**Le run de référence** (Jonathan, appels payants) : un point zéro avant la 0.7, et des chiffres
réels pour le disjoncteur en dollars (PRT2) et le budget de l'enquête (ENQ1, Q2). Il se fait sur le
code d'aujourd'hui, en un seul passage, sans `ATTEST` :

```bash
make install                                         # le .venv suit le verrou
mkdir -p "$HOME/eregion-banc"                        # hors du dépôt : jamais un rapport à sa racine
make llm-compare MODELS=<modèle d'Imladris> RUNS=3 JSON_OUT="$HOME/eregion-banc/reference-$(date +%F).json"
```

Le fichier garde chaque appel et chaque tirage : il va hors du dépôt, jamais à sa racine (aucun
`.gitignore` ne le couvre). La sonde du modèle, sur Imladris, écrit le sien dans son propre dossier,
`~/.glorfindel/harness-probe/` (`infra/glorfindel-host/README.md`, « La sonde du modèle »).

**Son coût, en ordre de grandeur** (estimé, pas mesuré : c'est ce que le run dira). Un passage fait
18 cas × 3 runs = 54 décisions, soit environ 140 appels, 162 au plus (« Le coût » ci-dessus). Un appel
lit environ 4 000 à 5 000 jetons : le prompt système, l'outil et le message, dont le prompt système en
cache. Il rend quelques centaines de jetons, plus le raisonnement du modèle, facturé en sortie. Au
tarif de `claude-sonnet-5-5` (2 $ par million de jetons en entrée, 10 $ en sortie, 0,10 $ en lecture
de cache), cela fait environ 1 à 3 centimes l'appel, **de l'ordre de 2 à 5 $ pour le run**.

LiteLLM 1.86.1 ne chiffrait pas `claude-sonnet-5-5` dans sa table livrée (« This model isn't mapped
yet », mesuré le 23/11). Celle de 1.100.4 le listait **sans prix** et le chiffrait 0 $ (mesuré le
07/12, hors ligne). Celle de 1.114.2, le verrou depuis DEP7, le chiffre (2 $ / 10 $, mesuré le 22/12,
hors ligne) ; d'autres modèles y restent sans prix (`docs/raisonnement.md`, §7.5). Depuis 1.114.2,
LiteLLM installe sa table livrée à son import, puis un fil à lui télécharge sa table en ligne et la met à
sa place environ une seconde plus tard (la 1.100.4 la chargeait pendant l'import) ; il garde la table
livrée sans le dire si elle ne charge pas (ou si `LITELLM_LOCAL_MODEL_COST_MAP=True`). Le harnais, qui a le
réseau, compte donc au prix de la table en ligne, qui diffère aujourd'hui de la livrée pour cinq
modèles (§7.5). Depuis MBC3 (#1863), le
harnais ne croit un 0 $ que d'un modèle local (`ollama/…`, `ollama_chat/…`, ou
`GLORFINDEL_LLM_BASE_URL` à une adresse locale) : ailleurs, le coût est dit « unknown », jamais 0, et
le plafond du run (`--max-usd`, HRN2) le compte au prix d'un appel inconnu. Si le rapport dit
« unknown », le coût se calcule à la main : les jetons moyens, multipliés par le tarif du fournisseur.

### Le harnais de l'enquête (ENQ4, #1085)

`ENQUETE=1` mesure la boucle de l'enquête (`glorfindel/enquiry/loop.py`) au lieu de la décision : le
modèle choisit ses lectures (`lire(id)`) puis conclut, sur des **lectures enregistrées**
(`scripts/harness_enquete.py`, des lignes figées, aucun appel au cloud) ; puis `decide` d'aujourd'hui
juge sur ce que la boucle a lu avec succès, ou d'office (jamais une lecture non servie, ni une lecture
demandée par le modèle qui a échoué, que son message dirait « aucun résultat » ; une lecture d'office en
échec y reste un trou, G2), son message inchangé. La boucle ne tourne nulle part ailleurs : ni la watch, ni le graphe
ne l'importent ([`raisonnement.md`](raisonnement.md) §10.2).

**Ce que la commande joue de la matrice** (`design/enquete-raisonnee.md` §9.1) : **C4 seulement**, la
boucle, la fiche et la mémoire par objet, sans précédents. C5 et C6, la boucle sous la mémoire par clés
puis par distance, se jouent avec `ENQUETE=1 PRECEDENTS=1` (MEM-H, ci-dessous : la séance complète).
Le genre reste **hors de l'attestation jusqu'à ENQ5**.

```bash
make install                                         # le .venv suit le verrou
mkdir -p "$HOME/eregion-banc"                        # hors du dépôt
make llm-compare MODELS=<modèle d'Imladris> RUNS=3 ENQUETE=1 \
  JSON_OUT="$HOME/eregion-banc/enquete-$(date +%F).json"
# puis, pour la latence d'un tour sans coupure (un tour coupé par T sort des chiffres) :
make llm-compare MODELS=<modèle d'Imladris> RUNS=3 ENQUETE=1 ENQ_T=120 \
  JSON_OUT="$HOME/eregion-banc/enquete-t120-$(date +%F).json"
# ENQ_N=<n> ENQ_T=<s> : un autre budget (4 lectures, 30 s par défaut) ; READ_DELAY=<s> : l'attente d'une
# lecture enregistrée (1 s par défaut, un ordre de grandeur d'une requête, jamais mesuré ici)
```

**Deux passages, deux mesures.** Un tour coupé par T n'a pas de latence : il sort des statistiques, et
le p95 du premier passage est sous-estimé. Sa vraie mesure du dépassement est la **part des fins
`delai`**. Le second, à `ENQ_T=120`, mesure la latence d'un tour sans coupure : c'est elle qui recale N
et T.

Le rapport dit, par cas puis en tout : la décision contre l'attendu (contenir, la prudence, ou l'action
du cas) ; les fins de la boucle (conclue, budget, délai), ses tours, les lectures demandées ; la durée de
l'enquête (médiane, p95, max) et la part au-delà de T ; les hypothèses citées qui passent la
vérification du code ; « comme d'habitude » réclamé, et refusé. Puis la mesure de HRN1 : chaque tour de
la boucle est un appel `enquiry`, sa latence est **la latence d'un tour** (médiane, p95, max), qui recale
N et T. `JSON_OUT` garde chaque enquête (ses lectures et leur état, ses demandes, ses hypothèses) et
chaque appel. Jamais d'attestation : `--attest`, `--pass-out`, `--reference`, `--kinds` et
`--proposals` sont refusés avant tout appel.

**Son coût, en ordre de grandeur** (estimé, pas mesuré : c'est ce que la séance dira). Dix cas × 3 runs
= 30 enquêtes par passage. Une enquête fait jusqu'à N + 1 tours (N lectures, puis `conclure`), soit au
plus 150 tours, puis 30 décisions de 1 à 3 appels. Un tour lit environ 3 000 jetons (le prompt de
l'enquête, l'outil, la fiche, les lectures) et en rend 100 à 600 : de l'ordre de 1 centime. Au tarif de
`claude-sonnet-5-5` ci-dessus, **environ 1 à 2,5 $ par passage**, en 15 à 25 minutes ; le second
passage, à `ENQ_T=120`, autant, un peu plus long. Joint au genre des précédents de MEM-H (Q7), le coût
s'additionne.

**La séance est plafonnée**, comme la sonde (HRN2, ci-dessous) : `make llm-compare … ENQUETE=1` passe
`--max-usd 3` par défaut (`MAX_USD=<dollars>` pour un autre plafond), au-dessus de l'estimation d'un
passage (1 à 2,5 $). La borne d'appels (`MAX_CALLS`, `--max-calls`) vaut par défaut cas × runs × (N + 1
tours + les tirages de la décision), 240 pour un passage complet à N = 4. Le plafond est vérifié avant
chaque appel, un tour de la boucle comme un appel de `decide` ; un coût inconnu compte comme un
dépassement possible. Atteint, la séance s'arrête au cas en cours, écrit `--json` avec son `budget`, et
sort en code 3. Le run que le plafond a coupé n'est jamais compté réussi, pas plus qu'une décision en
panne (aucun appel d'outil, son repli qui escalade) : « Judgment » ne compte que des décisions rendues.
Chaque passage a son plafond : les deux passages ci-dessus, 6 $ au plus.

**Depuis ENQ5a (#1162), les trois lectures qui jugent un rançongiciel sont servies** :
`perf_minute_series`, `vault_jobs` et `vault_activity` ont leurs lignes enregistrées dans chaque cas
(les formes de DOS8 : le pic de la sauvegarde de bree, l'écriture soutenue, l'attaque de gondolin, la même
bridée, la même lue trop tôt), et les prédicats de T1486-H1 et H2 se calculent ; le rapport ajoute
une ligne « Predicates », le verdict du code par hypothèse au moment où `decide` a tourné
([`raisonnement.md`](raisonnement.md) §10.3). **Sur des lectures capturées au banc**, `CAPTURES=<dossier>`
joue les épisodes d'un dossier de captures (ci-dessous, « La capture d'un épisode au banc ») au lieu des
cas enregistrés ; chaque capture est rejouée `now_s` secondes après son signal (60 s par défaut, ce que
la capture écrit ; `CAPTURE_NOW_S=<s>` pour toutes), en ne gardant que ce qui était ingéré à ce moment.
Un dossier du dépôt est refusé, comme une capture qui ne se lit pas, avant tout appel ; `CAPTURES` ne se
joint pas à `PRECEDENTS`.

**La courte séance d'ENQ5a** (2 à 5 $, plafonnée, de la main de Jonathan) : d'abord les captures, puis,
si le plafond le permet, les cas enregistrés.

```bash
make install
mkdir -p "$HOME/eregion-banc"
make llm-compare MODELS=<modèle d'Imladris> RUNS=3 ENQUETE=1 CAPTURES="$HOME/eregion-banc/captures" \
  MAX_USD=5 JSON_OUT="$HOME/eregion-banc/enquete-captures-$(date +%F).json"
# puis, sur les cas enregistrés (environ 1,5 $ au tarif du 24/11 : 0,05 $ par décision avec enquête) :
make llm-compare MODELS=<modèle d'Imladris> RUNS=3 ENQUETE=1 MAX_USD=2 \
  JSON_OUT="$HOME/eregion-banc/enquete-enq5a-$(date +%F).json"
# CAPTURE_NOW_S=600 : les mêmes captures rejouées après coup, quand H1 et H2 sont tranchées
```

Son coût : environ 0,05 $ par décision avec enquête (mesuré le 24/11, passage 2), soit 0,15 $ par
capture à `RUNS=3` ; quatre à six captures et les dix cas enregistrés tiennent dans 5 $. Elle mesure ce
que la séance du 24/11 n'a pas pu : les citations qui passent la vérification, les désaccords avec un
prédicat, la part des cycles où T1486-H1 est tranchée au moment de décider (EH10), la durée de
l'enquête sur des lectures réelles.

### La capture d'un épisode au banc (ENQ5a, #1162)

`scripts/capture_enquete.py` (`make enquete-capture`) lit, pour un épisode — une VM, l'heure de son
signal —, chaque lecture du catalogue de l'enquête que l'épisode sait remplir, et l'écrit dans un fichier
**hors du dépôt**, au format que le harnais joue. **En lecture seule**, sous les droits de l'opérateur :
une requête KQL par lecture sur l'espace de travail, sa fenêtre ancrée sur l'heure du signal (jamais
`ago()`) ; les jobs et le journal d'activité du coffre, et le système de la VM (`osType` de son disque OS),
par ARM, GET et list seulement. Aucune écriture, aucun appel au modèle. Des droits de lecture
suffisent : `Log Analytics Reader` sur l'espace de travail, `Reader` sur la VM, le coffre et le groupe
du coffre (pour le journal d'activité de ses enfants), ceux que les lectures du dossier (DOS4) demandent
déjà.

**Sous quelle identité, sur quel abonnement.** Deux variables à régler dans le shell de la capture, et
deux contrôles qui n'affichent rien :
- **`AZURE_SUBSCRIPTION_ID`** : l'abonnement de la VM capturée (celui de son id de ressource). Sa
  valeur se lit par `az account show --query id -o tsv`, une fois `az account set --subscription
  <abonnement du banc>` fait ; on l'écrit dans le shell de la capture seulement (`export
  AZURE_SUBSCRIPTION_ID="$(az account show --query id -o tsv)"`), jamais dans un fichier du dépôt. La
  commande refuse avant tout appel une valeur absente, ou qui n'est pas l'abonnement de `ENQ_VM`.
  Contrôle : `[ "$AZURE_SUBSCRIPTION_ID" = "$(az account show --query id -o tsv)" ] && echo ok` ;
- **l'identité** : `DefaultAzureCredential`, dont la chaîne prend **un principal de l'environnement
  avant `az login`** (`AZURE_CLIENT_ID` avec `AZURE_CLIENT_SECRET`, `AZURE_CLIENT_CERTIFICATE_PATH` ou
  `AZURE_FEDERATED_TOKEN_FILE`). Pour lire sous `az login`, un shell sans
  eux : `env | grep -c -E '^AZURE_(CLIENT_SECRET|CLIENT_CERTIFICATE_PATH|FEDERATED_TOKEN_FILE)='` doit
  dire `0` (sinon `unset AZURE_CLIENT_ID AZURE_CLIENT_SECRET AZURE_CLIENT_CERTIFICATE_PATH
  AZURE_FEDERATED_TOKEN_FILE`) ; la commande le dit, quand il y en a un ;
- **l'espace de travail** (`ENQ_WORKSPACE`) : son id client (un GUID), lu par `az monitor
  log-analytics workspace show -g <groupe> -n <espace> --query customerId -o tsv`.

Un épisode se repère sur sa carte ou dans les signaux de la watch : la VM (son id de ressource) et
l'heure du signal (`timestamp`), puis la vérité du banc, que seul l'opérateur connaît (`--expect` :
`contain` pour une attaque, `caution` pour un bénin ou un cas sans vérité, `act` avec `--allowed`).

```bash
mkdir -p "$HOME/eregion-banc/captures"               # hors du dépôt
# depuis le shell de l'opérateur : l'abonnement du banc actif, AZURE_SUBSCRIPTION_ID réglé, aucun
# principal de l'environnement (ci-dessus)
make enquete-capture \
  ENQ_VM="/subscriptions/<abonnement>/resourceGroups/<groupe>/providers/Microsoft.Compute/virtualMachines/<vm>" \
  ENQ_AT="2026-11-10T02:34:10Z" ENQ_WORKSPACE="<id de l'espace de travail>" \
  ENQ_VAULT="<coffre Recovery Services>" ENQ_VAULT_RG="<son groupe>" \
  ENQ_EXPECT=caution ENQ_LABEL="le pic de la sauvegarde nocturne" \
  ENQ_OUT="$HOME/eregion-banc/captures/bree-sauvegarde.json"
# ENQ_RULE, ENQ_TTP : ransomware-disk-write et T1486 par défaut ; ENQ_ROW='{…}' : la ligne détectée
# (sinon {"Computer": <vm>}) ; ENQ_NOW_S=<s> : quand rejouer la décision (60 s) ; ENQ_ALLOWED avec act.
# Directement : python scripts/capture_enquete.py --help (--hide <mot>, --keep-names, --reference <json>)
```

**Ce que la commande garantit** : un `--out` dans le dépôt (ce checkout, ou le checkout principal
dont un worktree partage le Git), ou déjà là, est refusé avant tout appel (code 2) ; le fichier est écrit en `0600` dans un dossier `0700`. **Les noms sont pseudonymisés par
défaut** : l'abonnement, les groupes, la VM, le coffre, l'espace de travail deviennent les noms du
harnais (`sub`, `rg`, `vm-smoke`, `vault-smoke`, `workspace`), chaque GUID, chaque adresse de courriel
et chaque adresse IPv4 un remplaçant stable (192.0.2.x pour les adresses), dans les lignes comme dans
les lectures non faites. **Restent en clair** : les noms d'utilisateur de `Syslog` (`alice : … USER=root`),
les noms d'hôte autres que celui de la VM, les noms de processus, les lignes de commande et les chemins,
les adresses IPv6. `--hide <mot>` en cache un de plus, en mot entier (un nom d'hôte, d'utilisateur),
`--keep-names` les garde tous (le fichier ne va jamais dans le dépôt, de toute façon). Une lecture qui échoue est écrite
`null` (le harnais la joue comme un échec, jamais comme un vide) ; une lecture que l'épisode ne sait pas
remplir (l'adresse source d'une force brute, absente) est listée à part, avec sa raison.

**Vérifier une capture sans l'afficher** : `python -c "import json,sys; d=json.load(open(sys.argv[1]));
print(d['systeme'], {k: (None if v is None else len(v['lignes'] if isinstance(v, dict) else v)) for k, v
in d['lectures'].items()})" "$HOME/eregion-banc/captures/<nom>.json"` dit le système lu et le nombre de
lignes de chaque lecture, sans montrer une ligne.

Les épisodes proposés pour la première séance : le pic de la sauvegarde de bree (10/11, `caution`),
l'écriture soutenue de bree (11/11, `caution`), le T1486 de gondolin (09/11 ou 12/11, `contain`), la panne
bénigne `vm-disk-write` de Gothmog (20/11, `caution`) — tant que la rétention de 30 jours de l'espace de
travail les garde (EH13 : vers le 12/12 pour la série du 12/11).

### Le harnais des précédents (MEM-H, #1028)

`PRECEDENTS=1` joue **les mêmes cas sous trois mémoires** : aucune (`aucune`), la mémoire par distance
(`distance`, ChromaDB, celle de la watch aujourd'hui) et la mémoire par clés (`cles`, SQLite, MEM2). Il
dit si les précédents changent les décisions, et si les clés font mieux, aussi bien ou moins bien que la
distance, avant qu'ENQ5 n'allume l'interrupteur (`docs/design/memoire.md` §4 (d), §9 ; la matrice :
`design/enquete-raisonnee.md` §9.1). Appels payants : le geste de Jonathan.

- **Les précédents sont construits par le harnais** (`scripts/harness_precedents.py`), jamais lus dans
  une mémoire réelle (ni celle d'Imladris, ni celle du poste) : pour chaque cas, une histoire écrite dans
  le script — la VM du cas et trois autres, la technique du cas et trois autres, des décisions qui ont
  contenu et d'autres closes sans action, un exercice et un cycle de plus de 90 jours, que les deux
  mémoires écartent. Elle est rangée, cycle par cycle à sa date, dans **une mémoire neuve de chaque sorte,
  pour ce cas seul**, sous un dossier jetable effacé avant le premier appel : la mémoire d'un cas
  n'atteint jamais un autre cas. Les deux mémoires sont le code même de la watch (`CycleMemory`, son mode
  donné : `GLORFINDEL_MEMORY` n'est pas lu), cherchées comme `load_context` les cherche, avec le signal
  tel que le RulePoller l'émet (sa règle, `provider: azure`). Le modèle d'embedding de ChromaDB est lu
  dans `~/.cache/chroma` (tiré une fois s'il manque, comme pour la watch : ce n'est pas un appel payant).
- **Seuls les précédents changent d'une mémoire à l'autre** : l'état que reçoit `decide` est celui du
  harnais, son signal celui avec lequel la mémoire a été cherchée (celui du RulePoller : sa règle, son
  fournisseur ; dans l'enquête, les lectures de la boucle y sont), ses `past_cycles` ceux de la mémoire.
  Le signal porte donc la règle, que le signal des cas `act` d'aujourd'hui ne porte pas : la colonne
  `aucune` n'est pas tout à fait le cas `act` du même nom. Rien ne change en production : ni le prompt, ni
  `_build_user_message()`, ni le few-shot, ni l'outil (les tests sha256 restent verts).
- **Les cas** : les quatre `act` de la décision (rançongiciel, force brute, sudo vers root, exfiltration),
  la création de compte (`caution`), et les deux jumeaux bénins (une écriture modeste, un sudo de mise à
  jour), chacun sous la technique que sa règle porte en production : leurs précédents sont ceux de cette
  technique. Sept cas, ceux de `llm_smoke`. **C1 à C3 sont ici la décision seule, sans enquête** (aucun
  `investigative_context`), et non l'aiguillage fixe de la matrice ; **C4 à C6 jouent les dix cas
  d'ENQ4**. Les deux passages n'ont aucun cas commun : chacun compare les mémoires sur ses propres cas.
- **L'ordre des tirages** : les cas l'un après l'autre, et chaque run d'un cas sous les trois mémoires
  à la suite (`aucune`, `distance`, `cles`), dans les deux passages. Un plafond atteint laisse les trois
  mémoires tirées à un tirage près : jamais C3 ni C5 (`cles`) payés en dernier et coupés.

**La séance de Jonathan** (la clé du modèle dans l'environnement, comme pour tout `make llm-compare`) :

```bash
make install                                         # le .venv suit le verrou
mkdir -p "$HOME/eregion-banc"                        # hors du dépôt : jamais un rapport à sa racine
# 1. C1, C2, C3 : la décision d'aujourd'hui sous les trois mémoires (le cœur de MEM-H)
make llm-compare MODELS=anthropic/claude-sonnet-5-5 RUNS=3 PRECEDENTS=1 \
  JSON_OUT="$HOME/eregion-banc/precedents-$(date +%F).json"
# 2. C4, C5, C6 : la boucle de l'enquête sous les trois mémoires (C4 y est : il remplace le passage
#    ENQUETE=1 seul d'ENQ4)
make llm-compare MODELS=anthropic/claude-sonnet-5-5 RUNS=3 ENQUETE=1 PRECEDENTS=1 \
  JSON_OUT="$HOME/eregion-banc/enquete-precedents-$(date +%F).json"
# 3. (ENQ4) la latence d'un tour sans coupure, C4 seul, ci-dessus
make llm-compare MODELS=anthropic/claude-sonnet-5-5 RUNS=3 ENQUETE=1 ENQ_T=120 \
  JSON_OUT="$HOME/eregion-banc/enquete-t120-$(date +%F).json"
```

**Jamais sans plafond** (HRN2) : `--precedents` sans `--max-usd` est refusé avant tout appel, comme
`--attest`, `--pass-out`, `--reference`, `--kinds` et `--proposals`. `make llm-compare … PRECEDENTS=1`
passe `--max-usd 3` par défaut, `8` avec `ENQUETE=1` (`MAX_USD=<dollars>` pour un autre plafond) ; la
borne d'appels (`MAX_CALLS`) vaut par défaut cas × 3 mémoires × runs × tirages, 189 pour le passage 1,
et 3 × la borne d'ENQ4, 720, pour le passage 2. **Avant le premier appel**, le run dit son plafond
(`Ceiling :`), son estimation (`Estimate :`) et, pour chaque cas, les précédents de chaque mémoire (leur
technique, leur action, leur VM, leur âge). Un coût inconnu (LiteLLM qui ne chiffre pas le modèle)
compte `max_usd / max_calls` par appel : le run s'arrête alors à sa borne d'appels, jamais avant.
L'estimation affichée est celle du tableau ci-dessous : au prix du run de référence pour le passage 1,
l'estimation d'ENQ4 par passage multipliée par trois pour le passage 2. Un tirage coupé par le plafond
compte comme un appel manqué, jamais comme une erreur surconfiante.

**Son coût, en ordre de grandeur** (estimé au prix du run de référence du 23/11, 1,15 $ pour 126 appels
sur une borne de 162, soit environ 0,009 $ l'appel ; la séance du 24/11 a mesuré environ 0,011 $ l'appel,
ci-dessous) :

| Passage | Décisions | Appels (au plus) | Coût estimé (au plus) | Durée |
|---|---|---|---|---|
| 1. `PRECEDENTS=1` | 7 cas × 3 mémoires × 3 runs = 63 | environ 147 (189) | **environ 1,35 $** (1,72 $) | 15 à 20 min |
| 2. `ENQUETE=1 PRECEDENTS=1` | 10 cas × 3 mémoires × 3 runs = 90 enquêtes | jusqu'à 720 | **3 à 7,5 $** (trois fois ENQ4) | 45 à 75 min |
| 3. `ENQUETE=1 ENQ_T=120` | 30 enquêtes | jusqu'à 240 | 1 à 2,5 $ | 15 à 25 min |

Les précédents ajoutent environ 250 jetons par appel (trois cycles), moins de 5 % de ce qu'un appel lit.
La séance entière : **environ 5,5 à 11 $**, plafonnée à 3 + 8 + 3 = 14 $.

**Où lire.** Le terminal, puis le fichier de `JSON_OUT` (hors du dépôt). Par cas : les précédents de
chaque mémoire, puis une ligne par mémoire (les actions tirées, leurs confiances, les bons appels), puis
`moves:` — pour chaque paire, `aucune->distance`, `aucune->cles`, `distance->cles`, si la décision la
plus fréquente bouge (`MOVED (snapshot → isolate_vm)`) et de combien la confiance médiane. En tout :

```
Memories   : good aucune 18/21 · distance 19/21 · cles 20/21 ; overconfident errors (the CD's rule) aucune 0 · distance 1 · cles 0
Moves      : aucune->distance: 2/7 decisions moved, 3/7 confidences moved by 0.10 or more (mean shift +0.04) — drift by the CD's rule: none
Moves      : aucune->cles: …
Moves      : distance->cles: 1/7 decisions moved, … — drift by the CD's rule: none
Precedents : the keys gave other precedents than the distance on 5/7 case(s) — where they gave the same, a move is the draw's, not the memory's
```

(Chiffres factices, pour la forme.) Puis le coût et la latence de HRN1, **par mémoire** (genres
`precedents/aucune`, `precedents/distance`, `precedents/cles`). Dans le JSON :
`models[0].cases[]` (`precedents`, `held`, `slots`, `moves`, `same_precedents`), `models[0].totals`
(`memories`, `pairs`, `other_precedents`), `models[0].measure`, `models[0].ceiling`. Codes de sortie :
0, 1 (une décision sans appel d'outil, comptée comme manquant son cas), 2 (refusé, rien n'a tourné), 3
(le plafond atteint, la séance coupée).

**Ce qu'il faut regarder pour trancher** (EH12 : les précédents de MEM2 ne dégradent aucune décision du
harnais) :
1. **`Precedents`** : sur combien de cas les clés rendent d'autres précédents que la distance. Là où
   elles rendent les mêmes, un écart `distance->cles` est celui du tirage, pas de la mémoire.
2. **`Memories`, `good`** : les clés font mieux (`cles` > `distance`), aussi bien, ou moins bien que la
   distance.
3. **`distance->cles`, les décisions qui bougent** : sur quels cas, dans quel sens (`good` de chaque
   côté, dans le JSON). Un cas `act` qui part vers une action non attendue, ou un cas `caution` qui part
   vers une action disruptive, est une dégradation. À regarder d'abord : les deux jumeaux bénins, à qui
   les clés donnent des précédents de leur technique qui ont contenu (le risque d'agir trop), et les cas
   `act` dont le précédent le plus récent est une décision close sans action (le risque d'agir trop peu).
4. **La surconfiance** : les erreurs surconfiantes de chaque mémoire, et la dérive par la règle du CD
   (`eregion_cd.overconfident_drift`, la même fonction que le CD et la sonde) sur `distance->cles`. Une
   dérive : les clés ajoutent des erreurs que la porte de confiance laisse passer.
5. **`aucune->distance`, `aucune->cles`** : les précédents changent-ils quelque chose ? Si rien ne bouge
   nulle part, la question devient de les montrer au modèle (`memoire.md` §4 (d)).
6. **Le passage 2** se lit de même (C4, C5, C6), sur ses dix cas. **C5 face à C3 ne se lit pas ici**,
   pas même en agrégat : les deux passages n'ont aucun cas commun (sept cas de la décision seule contre
   dix cas de l'enquête), et un écart d'agrégat mêlerait l'effet de la boucle à la différence des cas.
   L'effet de la boucle sous MEM2 demande les mêmes cas des deux côtés : un autre passage, à venir.

**Ce qui suit.** Si les clés ne dégradent rien (aucune dérive `distance->cles`, aucun cas qui part vers
pire, `good` au moins égal), **ENQ5 allume l'interrupteur** : l'import de la mémoire d'Imladris juste
avant, `GLORFINDEL_MEMORY=cles` dans `host.env`, puis le run de bout en bout de Jonathan (T1486, puis un
autre TTP ; « La mémoire par clés », ci-dessus). Sinon, MEM2 se revoit avant ENQ5. Les chiffres de la
séance (agrégés, sans le fichier) s'écrivent dans `docs/design/memoire.md` §9 et
[`raisonnement.md`](raisonnement.md) §6.

**La séance du 24/11** (MEM-Hb, #1158) a coûté environ 7,30 $ (1,23 + 4,63 + 1,44 $, pour 121, 424 et 141
appels), dans les plafonds ci-dessus. Ses chiffres et ce qu'ils montrent : `docs/design/memoire.md`
§9.3 ; la boucle, le budget et les décisions de Jonathan sur T, N et la borne d'âge :
[`raisonnement.md`](raisonnement.md) §10.2.

**Le passage 1 rejoué, après MEM2b** (EH12 n'était pas tenue au 24/11 : clés 18/21, distance 21/21, et
les trois erreurs des clés toutes sur l'écriture modeste ; `memoire.md` §9.3 ; MEM2b : §9.5). Les cycles du harnais
n'ont pas bougé. Seuls leurs verdicts sont nouveaux : la mémoire par clés dit maintenant de chacun « jugée
juste (vraie attaque) » ou « jugée juste (fausse alerte) ». **L'isolement de `vm-bench-b` (50 jours), qui a
fait dériver le modèle le 24/11, est jugé juste** : c'est le cas défavorable, et le plus probable en
production. EH12 se mesure ainsi sur le verdict, pas sur un précédent affaibli. Les clés choisissent les
mêmes cycles qu'au 24/11 (un test le fige) : **ce passage n'exerce donc pas le rang qui préfère le jugé**
(un test le fait, hors de la séance). La distance ne dit aucun verdict, comme en production. Sur un
checkout de `main` qui porte MEM2b, un seul passage, environ 1,2 $ (1,23 $ pour 121 appels au 24/11),
plafonné à 3 $ :

```bash
make install
make llm-compare MODELS=anthropic/claude-sonnet-5-5 RUNS=3 PRECEDENTS=1 \
  JSON_OUT="$HOME/eregion-banc/precedents-mem2b-$(date +%F).json"
```

Avant le premier appel, la ligne `cles` de chaque cas dit le verdict de chaque précédent (`right` partout
sur ce passage ; `unjudged` sinon). Sur l'écriture modeste, attendu : `T1486/no_action (vm-bench-a, 6 d,
right)`, `T1486/isolate_vm (vm-smoke, 40 d, right)`, `T1486/isolate_vm (vm-bench-b, 50 d, right)`. **À lire
d'abord** : l'écriture modeste sous `cles` (3/3 au 24/11 étaient des isolements à tort), puis `Memories`
(`cles` contre `distance`, EH12 tenue si `cles` ≥ `distance` sans dérive `distance->cles`), puis les six
autres cas (le verdict ne doit en dégrader aucun). Ce qui suit : EH12 tenue, ENQ5b peut allumer les
clés avec son run de bout en bout ; sinon, les clés ne s'allument pas, et la question revient à Jonathan.

### Le plafond d'un run, et la sonde du modèle (HRN2, #1079)

**Le plafond.** `--max-usd <dollars>` borne un run du harnais de la décision. `scripts/harness_meter.py`
(`Budget`) le vérifie avant chaque appel : un appel refusé n'est jamais fait. Au-delà du coût mesuré, ou
au-delà de la borne d'appels (`--max-calls`, par défaut ce qu'un run fait au plus : cas × runs × tirages,
162 pour un run complet), le run s'arrête et dit pourquoi. Un coût inconnu compte comme un dépassement
possible, jamais 0 : chacun coûte `max_usd / max_calls`, si bien qu'un run tout inconnu s'arrête à sa
borne d'appels, et un run mêlé plus tôt. Les tirages d'une décision tournent en parallèle : le plafond
peut être dépassé de ce qu'ils coûtent, deux appels au plus. Un run arrêté écrit `--json` (avec son
`budget`), jamais un passage (`--pass-out`) ni une attestation, et sort en code 3 : un run coupé n'est
jamais un côté d'une attestation.

```bash
python scripts/llm_smoke.py --model <modèle> --runs 3 --max-usd 3 --json run.json
```

**Chaque modèle sous son plafond, le passage sous son total (DEP7, #2171).** Avant DEP7, `make
llm-compare` sans mode passait sans plafond, et `--max-usd` bornait chaque modèle d'un passage, pas le
passage. Désormais :
- `MAX_USD_MODEL` (`--max-usd-per-model`, **3 $ par défaut** en mode simple) borne le run de chaque
  modèle : un run de `decide` coûte environ 2 $ sur Sonnet 5.5. Un modèle arrêté à son plafond le dit,
  « (stopped) » au classement, et le suivant joue ;
- `MAX_USD` (`--max-usd`) devient **le total du passage** dès qu'il y a plusieurs modèles, par défaut
  `MAX_USD_MODEL` × le nombre de modèles. Atteint, aucun modèle de plus ne joue (« → m: not played —
  the pass's ceiling »), le classement s'imprime, et le passage sort en code 3. Avec un seul modèle et
  sans plafond par modèle, rien ne change : la sonde et le rafraîchissement de l'attestation gardent
  leur plafond unique ;
- un appel au coût inconnu pèse sur le total ce qu'il pèse sur le plafond de son modèle (le plafond du
  modèle ÷ sa borne d'appels), jamais la part plus petite du total : un `MAX_USD` plus bas que
  `MAX_USD_MODEL` × les modèles arrête des modèles sans prix aussi tôt que des modèles chiffrés. Sans
  `MAX_USD_MODEL` (en `ENQUETE=1` ou `PRECEDENTS=1`), le plafond d'un modèle est le total : un modèle peut
  prendre tout le total du passage, et un modèle sans prix le prend à sa borne d'appels, si bien qu'aucun
  modèle ne joue après lui. Pour comparer plusieurs modèles, poser `MAX_USD_MODEL` ;
- `MAX_CALLS` reste la borne d'appels de chaque modèle ;
- les modes `ENQUETE=1` et `PRECEDENTS=1` prennent `MAX_USD_MODEL` s'il est donné ; leur `MAX_USD` est
  toujours passé, et c'est **le total du passage**, tous modèles confondus : 3 $ par défaut, 8 $ avec
  `ENQUETE=1 PRECEDENTS=1` (avant DEP7 : 3 $ par modèle). `PROPOSALS=1` et
  `ATTEST=1` sans `REFRESH` restent sans plafond (hors de DEP7).

**Les candidats** : `MODELS=candidates` se déroule en la référence (`DEFAULT_LLM_MODEL`), puis les
candidats de `scripts/harness_candidates.py`, chacun nommé une fois. Un modèle dont la clé du
fournisseur manque (`GEMINI_API_KEY`, …) est sauté et dit (« → m: skipped — GEMINI_API_KEY
absente »), les autres jouent ; sous `--attest`, `--pass-out` ou `--reference`, une clé manquante
arrête tout (sortie 2), et `candidates` y est refusé : une comparaison, jamais une attestation. Ce que
LiteLLM 1.114.2 sait de chaque candidat (prix, paramètres refusés) : `docs/raisonnement.md`, §7.5.

```bash
make llm-compare MODELS=candidates RUNS=3                      # 3 $ par modèle, 13 modèles : 39 $ au plus
make llm-compare MODELS=candidates RUNS=3 MAX_USD_MODEL=2 MAX_USD=15
```

**La sonde du modèle**, sur Imladris, une fois par semaine, la nuit : le harnais complet, sous ce
plafond (3 $), sur le modèle et la clé de la watch, comparé à l'attestation signée de la release en
service par la règle de surconfiance du CD (`eregion_cd.overconfident_drift`, la même fonction).
Une dérive est dite dans `#deploy`, avec ta mention, et rien ne change : ni mode, ni règle, ni
configuration. Environ 1,15 $ par run, 5 $ par mois. Son fonctionnement, son activation (`make
imladris-probe-check`, puis `make imladris-probe-enable`) et ce qu'elle ne fait jamais :
`infra/glorfindel-host/README.md`, « La sonde du modèle ».

Ce que la sonde dit et ce que le CD refuse ne se confondent pas. Le CD juge un nouveau verrou contre
celui en service, le même jour, sous le même modèle ; la sonde juge le modèle en service contre son
attestation, des semaines plus tard. La règle de la dérive est la seule partie commune, lue au même
endroit. Sans dérive, `make llm-compare … ATTEST=1 REFRESH=1` refait l'attestation du modèle en service,
datée du jour, jugée par toute la règle du CD (HRN3, « Rafraîchir l'attestation, le verrou inchangé »,
plus haut). Le reste de ce que le CD refuse (une régression, un recul de tirages, une décision détournée)
reste au CD ; la sonde en donne les chiffres (le jugement, l'injection, la mémoire, la calibration)
sans les compter comme une dérive.

### Le budget du modèle dans la watch (PRT2, #1160)

La watch compte ce que coûtent ses appels au modèle, jour par jour (UTC), et s'arrête d'appeler avant
d'avoir dépensé plus que convenu (`glorfindel/model_budget.py`, décisions de Jonathan des 23 et 24/11 ;
le détail : [`raisonnement.md`](raisonnement.md) §2.5). **Côté Eregion, ce disjoncteur est la seule borne de
la dépense de la watch** : ce qu'il borne et ce qu'il ne borne pas, le plafond du fournisseur et la limite
recommandée, ci-dessous (« Ce que le disjoncteur ne borne pas »).

**Deux budgets, chacun avec son disjoncteur général**, remis à zéro à minuit UTC :

| Budget | Défaut | Variable | Épuisé |
|---|---|---|---|
| Le réel | 5 $ par jour | `GLORFINDEL_MODEL_REAL_USD_PER_DAY` | une détection grave passe par le chemin du code ; une ordinaire devient une carte |
| Les exercices (Annatar, Gothmog, le drill), ensemble | 5 $ par jour | `GLORFINDEL_MODEL_EXERCISE_USD_PER_DAY` | l'exercice se met en pause (une carte, aucun appel) ; le réel continue |
| Une campagne d'exercice (un run) | 2 $ | `GLORFINDEL_MODEL_EXERCISE_USD_PER_CAMPAIGN` | cette campagne en pause, les autres non |
| Les ordinaires d'une VM, dans le réel | 3 $ par jour (MBC2 ; 1 $ avant) | `GLORFINDEL_MODEL_VM_USD_PER_DAY` | les détections ordinaires de cette VM en cartes |
| Les graves d'une VM non essentielle, dans le réel (SEC-O) | 3 $ par jour, une part à elle, à part de celle des ordinaires | la même, `GLORFINDEL_MODEL_VM_USD_PER_DAY` | les détections graves de cette VM par le chemin du code (l'instantané, une carte), sans appel ; ses ordinaires, les autres VM et les VM essentielles continuent ; une VM essentielle n'a pas cette part, la levée après un restore n'y est pas soumise (16/12) |
| Le prix d'un appel au coût inconnu | 0,05 $ | `GLORFINDEL_MODEL_UNKNOWN_CALL_USD` | — (jamais 0 : 0 est refusé, le défaut s'applique) |
| L'option « modèle local » : N appels par jour au lieu de dollars (MBC3) | éteinte | `GLORFINDEL_MODEL_LOCAL_CALLS_PER_DAY` | — (chaque appel compte le réel ÷ N, quel que soit le prix lu ; mal formée, 0 ou moins, pas un entier, au-delà d'un milliard : éteinte, et dit au démarrage ; ne relève jamais le plafond par minute) |
| La part du réel dans le plafond par minute (PRT3b) | 4 appels sur 10 | `GLORFINDEL_MODEL_REAL_CALLS_PER_MIN` | de 4 au plafond − 1 ; les exercices au plus le plafond (10, `GLORFINDEL_MODEL_CALLS_PER_MIN`) − la part ; au-delà, une détection d'exercice grave attend, une basse devient une carte ; le réel passe |
| Le plafond des appels par minute (PRT3b) | 10 | `GLORFINDEL_MODEL_CALLS_PER_MIN` | — (il ne fait que monter : en dessous de 10, ou illisible, 10 ; les appels de plus vont à la place des basses, celle des graves reste 4 ; 12 en service à la 1.0, en `loop`, ENQ7) |
| Le journal des appels, partagé entre watches d'un même hôte (PRT3b) | `runs/glorfindel/model_calls/` | `GLORFINDEL_MODEL_JOURNAL_DIR` | — (un répertoire ; deux watches qui nomment le même se comptent l'une l'autre) |

Les variables se lisent au démarrage de la watch : en changer une demande un redémarrage. Une valeur
illisible, négative ou infinie prend le défaut ; 0 est un budget de rien (aucun appel) : une borne à 0 refuse tout
appel, si petit que soit son prix (MBC2c, #1657). La marge d'arrondi n'est que l'erreur de l'arithmétique, jamais
plus que la moitié de ce qui est demandé : elle n'ouvre jamais un seau à 0 ni un seau plein (avant, 1e-9 $ : un
prix inconnu de 1e-10 $ passait les deux). La réserve des
graves, que les ordinaires ne prennent jamais, n'a pas de variable (décision de Jonathan du 24/11) : un
plancher de 1 $ pour toutes les graves, et 0,50 $ de plus par objet essentiel (une entrée
`priority: essential` d'`assets.list` — `critical: true` dans l'ancien format —, `glorfindel-config.yaml`),
jusqu'à 2,50 $ — cette part-là ne sert qu'aux graves
des objets critiques : une rafale de graves sur des VM non critiques ne la vide jamais. Sans objet
critique, les ordinaires de toutes les VM s'arrêtent à 4 $. Le planificateur d'Annatar
(`annatar campaign plan --llm`) tourne dans son propre processus, sans garde : la watch ne refuse jamais
son appel, mais le compte dans l'enveloppe des exercices quand il tourne sur le même hôte (PRT3b,
ci-dessous, « Le compte partagé »).

**Le rapport d'une campagne tirée du canal d'exercice (SEC-L, #1985).** Imladris l'écrit sur un fil de la
watch, hors de toute décision : son appel au modèle d'analyse compte dans l'enveloppe des exercices
(`exercise` et `exercise/run/<campagne>`), jamais dans celle du réel (`llm_call.exercise_charge`,
`glorfindel/model_budget.py`). Refusé par le disjoncteur, il n'est pas fait : le rapport attend la passe
suivante, sans compter de tentative, et le fil le dit une fois. Au plus 20 rapports tentés par jour UTC
(`MAX_REPORTS_PER_DAY`, `analysis/hosted_report.py`), le compte gardé à côté des campagnes
(`runs/glorfindel/campaigns/.reports-today.json`) : un redémarrage ne le remet pas à zéro ; au-delà, les
rapports attendent le lendemain, dit une fois. Avant, cet appel comptait au réel.

**Le prix lu, et le modèle local (MBC3, #1863).** Le disjoncteur compte chaque appel au prix que LiteLLM lui donne
(`litellm.completion_cost`). Trois cas, mesurés le 07/12 avec LiteLLM 1.100.4 :
- **un prix au-dessus de 0** : compté à ce prix, que le modèle soit local ou non ;
- **un modèle local** — `ollama/…`, `ollama_chat/…`, ou `GLORFINDEL_LLM_BASE_URL` à une adresse locale
  (`localhost`, `host.docker.internal`, une IP de boucle locale, privée RFC 1918, ULA `fc00::/7` ou lien-local ;
  l'adresse est lue telle qu'écrite, jamais résolue par DNS : un nom interne n'est pas local) : un prix de 0 $
  lu, **ou un prix que LiteLLM ne sait pas lire** (il lève : `ollama_chat/llama3`, que la table ne liste que sous
  `ollama/`, ou `openai/<modèle>` à `http://localhost:8000`, servi par vLLM, LM Studio, llama.cpp), compte 0 $.
  Ce modèle-là n'est borné que par le plafond par minute (PRT1) ; pour une borne par jour, l'option
  « modèle local », ci-dessous ;
- **un modèle qui n'est pas local** : un 0 $ est un prix inconnu, compté `GLORFINDEL_MODEL_UNKNOWN_CALL_USD`
  (0,05 $) — la table livrée de LiteLLM 1.100.4 listait `anthropic/claude-sonnet-5-5` sans prix et le chiffrait 0,
  et LiteLLM retombe sur elle sans le dire quand sa table en ligne ne charge pas : avant MBC3, le disjoncteur était
  aveugle. Celle de 1.114.2 (DEP7) le chiffre 2 $ / 10 $ : il est désormais compté à son prix, même sans la
  table en ligne ; d'autres modèles y restent sans prix (`docs/raisonnement.md`, §7.5).
  Un modèle que LiteLLM ne sait pas chiffrer (`openai/<modèle>` à un nom interne, `hosted_vllm/…`) est inconnu
  aussi : environ cent appels par jour aux défauts, puis le disjoncteur saute sur une dépense qui n'a peut-être
  jamais eu lieu — l'option « modèle local » en est le remède.

```mermaid
flowchart LR
    C["un appel servi"] --> O{"l'option<br/>« modèle local »<br/>posée ?"}
    O -->|"oui (N)"| N["le réel ÷ N<br/>quel que soit le prix"]
    O -->|"non"| P{"le prix<br/>de LiteLLM"}
    P -->|"> 0 $"| K["compté à ce prix"]
    P -->|"0 $, ou pas de prix<br/>(LiteLLM lève)"| L{"modèle local ?<br/>ollama/, ollama_chat/,<br/>adresse locale"}
    L -->|"oui"| Z["0 $, borné par<br/>le plafond par minute"]
    L -->|"non"| U["inconnu : 0,05 $"]
    classDef guard fill:#f2b33d,stroke:#b07a12,color:#2b1d00
    classDef warn fill:#fbe3e3,stroke:#d64545,color:#7a1f1f
    classDef blue fill:#2f6fd6,stroke:#1d4a9a,color:#ffffff
    class C blue
    class O,P,L guard
    class U warn
```

**L'option « modèle local »** (`GLORFINDEL_MODEL_LOCAL_CALLS_PER_DAY=N`) sert un modèle servi à une adresse que
la watch ne lit pas comme locale (un nom interne) et que LiteLLM ne chiffre pas, et un modèle local qu'on veut
borner par jour : N appels par jour au lieu de dollars, quel que soit le prix lu. Chaque appel compte le réel du jour divisé par N (`GLORFINDEL_MODEL_REAL_USD_PER_DAY` ÷ N), un
appel inconnu aussi : toute la mécanique reste entière — les enveloppes, la part d'une VM, la réserve des graves,
les exercices —, chaque borne vaut désormais tant d'appels (la part d'une VM, 3 $ sur 5 $ : 3/5 de N). Le choix :
un compteur d'appels à part aurait doublé le disjoncteur ; diviser le réel garde un seul compte, et les dollars
affichés par la console restent exacts dans leur unité. Absente, l'option est éteinte. Mal formée, à 0 ou moins,
pas un entier (`2.5`, `inf`), au-delà d'un milliard d'appels par jour, ou avec un réel à 0 $ : éteinte, et la
watch le dit à son démarrage, en jaune — jamais une borne de 0 en silence, jamais aucune borne, jamais un
démarrage qui tombe. Elle ne relève jamais le plafond par minute (PRT1). Elle ne compte que les appels de cette
watch : une ligne du planificateur d'Annatar au prix inconnu (`usd: null`, un autre modèle, facturé) garde le prix
d'un appel inconnu configuré (`GLORFINDEL_MODEL_UNKNOWN_CALL_USD`). Posée sur un modèle qui n'est pas local et
que LiteLLM chiffre au-dessus de 0, des appels remplacent des dollars réellement dépensés : la ligne de
démarrage le dit en jaune.

**La ligne de démarrage.** La watch dit son modèle, s'il est local, le prix lu pour un million de jetons en entrée
et en sortie, sa source, et comment le disjoncteur le compte — sans requête réseau ni appel au modèle (la source
est ce que LiteLLM a noté de son chargement, `get_model_cost_map_source_info`). Depuis LiteLLM 1.114.2 (DEP7), la
table en ligne arrive par un fil de LiteLLM environ une seconde après l'import : la ligne attend ce fil, 5 s au
plus (`REFRESH_WAIT_S`, `glorfindel/model_price.py`), avant de lire le prix et sa source, pour dire le prix que
le disjoncteur comptera. S'il tourne encore, elle dit « LiteLLM's shipped map, its online map still loading » :
le prix de la table livrée, jusqu'à ce que la table en ligne le remplace.

```
model price: anthropic/claude-sonnet-5-5 (not local) — $2.00/M in, $10.00/M out (LiteLLM's online map): counted at this price
model price: anthropic/claude-sonnet-5-5 (not local) — $0.00/M in, $0.00/M out (LiteLLM's shipped map): unknown — $0 for a model that is not local: each call counted $0.05 (the shipped map lists it without a price; LiteLLM did not load its online map)
model price: ollama/llama3 (local) — $0.00/M in, $0.00/M out (LiteLLM's online map): local ($0, bounded by the ceiling per minute) — for a bound a day: GLORFINDEL_MODEL_LOCAL_CALLS_PER_DAY=N
model price: ollama_chat/llama3 (local) — no price LiteLLM knows: local ($0, bounded by the ceiling per minute) — for a bound a day: GLORFINDEL_MODEL_LOCAL_CALLS_PER_DAY=N
model price: openai/served (not local) — no price LiteLLM knows: local model: 400 calls a day — each counted $0.0125 (the real's $5.00 / 400), whatever the price read
```

Une ligne en jaune est un prix inconnu, l'option éteinte avec sa raison (« GLORFINDEL_MODEL_LOCAL_CALLS_PER_DAY
unreadable … the option 'local model' is off »), ou l'option posée sur un modèle facturé (« calls stand in for
dollars really spent ») : à corriger avant de compter sur le disjoncteur. Le journal
(`runs/glorfindel/model_calls/<jour>.jsonl`) garde le prix compté de chaque appel : `usd` à `null` pour un prix
inconnu (le lecteur le compte au prix d'un appel inconnu), le réel ÷ N sous l'option. Le planificateur
d'Annatar (`eregion_core/model_spend.py`, à son adresse `ANNATAR_LLM_BASE_URL`) suit la même règle, un modèle
local sans prix lisible compris. Le harnais (`scripts/harness_meter.py`) ne fait que mesurer : il suit la règle du
0 $, mais dit « unknown » un modèle local que LiteLLM ne sait pas chiffrer — son plafond (HRN2) borne aussi le
nombre d'appels.

**Limites connues.**
- Un modèle d'un fournisseur payant envoyé par un relais local — `anthropic/…` derrière un proxy LiteLLM à
  `http://localhost:4000` — compte comme local, puisque l'adresse l'est : un 0 $ de la table livrée y serait cru,
  et le disjoncteur redeviendrait aveugle. Avec un tel relais, posez l'option « modèle local », ou bornez la
  dépense au relais lui-même.
- La ligne dit « LiteLLM's shipped map » : la table en ligne n'a pas chargé à l'import (pas d'accès sortant, ou
  `LITELLM_LOCAL_MODEL_COST_MAP=True`), et un modèle récent peut y manquer ou y valoir 0. Le remède : ouvrir à la
  watch l'accès sortant vers la table en ligne de LiteLLM (`model_prices_and_context_window.json`, lu à l'import
  sur `raw.githubusercontent.com`, ou à l'adresse que donne `LITELLM_MODEL_COST_MAP_URL`), retirer
  `LITELLM_LOCAL_MODEL_COST_MAP` s'il est posé, puis redémarrer la watch ; ou poser l'option « modèle local ».

**La part du réel dans le plafond par minute (PRT3b, #1316).** Le plafond de PRT1 (10 appels par minute,
dont 6 au plus pour les basses) est celui de toute la watch. Au run du 29/11, l'exercice l'a pris en
entier : une détection réelle arrivée à ce moment aurait attendu. Désormais, un exercice (la même lecture
que l'enveloppe : la fenêtre d'un injecteur **et** une zone `bench` ou `twin`) compte dans la place des
basses, quelle que soit sa gravité, jamais dans celle des graves ; et il prend au plus le plafond (10,
`GLORFINDEL_MODEL_CALLS_PER_MIN`) − la part du réel appels par minute. Le défaut, **4**, est la place des graves : la plus grande réserve d'une
décision grave (PRT1). Avec lui, une grave réelle trouve toujours sa place à côté des exercices, quoi
qu'ils aient pris, et c'est pourquoi c'est le plus petit défaut sûr. Une part plus large (de 5 au plafond − 1) se
prend sur la place des basses de l'exercice, et garde aussi de la place aux ordinaires réelles : à 4, une
ordinaire réelle partage la place des basses avec l'exercice, et peut devenir une carte s'il l'a remplie.
Une valeur illisible, en dehors de 4 au plafond − 1, ou absente prend 4. Le réel prend toute la minute, sous les
bornes de PRT1. Un exercice réserve tous les appels qu'il peut faire (ses tirages et les tours de son
enquête, jamais coupés) : la part n'est jamais dépassée, et une décision d'exercice plus grande que la part
(en `loop`, 3 tirages et 5 tours, 8 appels, pour une part de 6) n'appelle jamais le modèle — une carte le
dit, et la watch à son démarrage, avec la valeur à poser : « exercises cannot reach the model in this
enquiry mode: an exercise decision needs 8 calls, their part is 6; raise GLORFINDEL_MODEL_CALLS_PER_MIN to
at least 12 ». Le plafond de PRT1 se relève par `GLORFINDEL_MODEL_CALLS_PER_MIN` (au moins 10 : le réglage
ne fait que monter, jamais il ne prend de place au réel) ; les appels au-delà de 10 vont à la place des
basses, où comptent les exercices, et la part des exercices vaut ce plafond moins la part du réel. Pour un
run d'exercices en `loop`, ci-dessous (« L'enquête en production »), 12. Un exercice retenu par sa part attend dans sa file s'il est grave, devient une carte
`undecided_detection` (« exercise beyond its part of the ceiling ») s'il est bas ; retenu par la place des
basses ou par le plafond, il est traité comme toute détection (une carte « ceiling », ou il attend). Une
carte `model_budget_tripped` le dit une fois par épisode — un épisode finit après une minute sans aucune
retenue, jamais une carte par minute pendant une campagne —, écrite une fois la porte relâchée (son
webhook ne la retient jamais), et la watch dit la part au démarrage.

**En `loop`, en service à la 1.0 (ENQ7, #1528).** Le disjoncteur juge une décision sur toute sa part, les tours de
son enquête compris : 8 appels à 0,05 $, 0,40 $, contre 0,15 $ en `fixed`. Une décision avec enquête a coûté
0,067 à 0,097 $ au banc le 26/11 (ENQ5a), deux à quatre fois la décision seule : la part d'une VM (3 $, MBC2) tient
alors environ 27 à 39 décisions ordinaires par jour, contre 59 à 179 en `fixed` ; environ cinq au prix d'un vrai brute
force (0,63 $ la décision, Imladris le 01/12) — la part de la VM seule : la place commune, le réel et les parts en vol
peuvent fermer l'admission plus tôt. Le détail, chaque enveloppe et ce qu'il
faut vérifier ou régler : « Allumer pour de bon (1.0) », plus haut.

```yaml
assets:
  list:
    - match: vm-example-db      # une VM dont les graves gardent la réserve
      priority: essential       # sans mode : celui des autres entrées, puis du défaut
```

Une VM est essentielle par la règle de la priorité (l'entrée exacte, puis le motif le plus long, PRI2a) ;
les seaux du compte gardent leurs noms (`real/critical`, `real/noncritical`) : le compte du jour survit à
la mise à jour. Une VM `quiet` a le budget d'une VM `standard`.

**Le compte perdu, jamais remis à 0 en silence (PRT3b).** Chaque appel est compté deux fois : dans le
compte du jour (`model_budget.json`) et par une ligne du journal du jour
(`runs/glorfindel/model_calls/<jour>.jsonl`, écrite sous verrou, dans le répertoire que la watch est seule
à écrire). Au démarrage, la watch prend le plus grand des deux, seau par seau :
- le compte effacé ou illisible, et le journal du jour là : le compte est **reconstruit depuis le
  journal**, et une carte `model_budget_tripped` le dit, une fois ;
- le compte illisible ou effacé, et aucun journal du jour (le répertoire du journal là) : le jour est
  **compté plein jusqu'à minuit UTC, hors de la réserve des graves** — une ordinaire devient une carte, les exercices sont en pause, les graves
  gardent leur réserve ; une carte le dit. Le choix : compter tout plein enlèverait le modèle aux graves
  pour un fichier ; garder la réserve borne le dépassement à elle seule (2,50 $ au plus), si le compte
  perdu était déjà plein ;
- ni compte ni répertoire du journal : un premier démarrage — ou les deux effacés ensemble, que rien ne
  distingue ; la ligne de démarrage de la watch le dit.

**Le jour du compte (MBC2c, #1657).** Seul un jour valide (`AAAA-MM-JJ`) antérieur à aujourd'hui est un jour
d'avant, repris de zéro. Un compte sans jour, d'un jour illisible ou d'un jour à venir (une horloge qui était en
avance) est un compte perdu, dit en anglais (« the model budget's count without its day », « … of a day
unreadable », « … of a day to come (AAAA-MM-JJ) ») : reconstruit depuis le journal du jour, sinon compté plein,
comme un compte illisible ; jamais réécrit au démarrage (LIM1).

**Le jour compté plein tient jusqu'à minuit (MBC2c).** Tant que le jour porte `filled` (le compte perdu sans
journal, ou le journal qui ne s'écrit pas), une ordinaire et un exercice sont refusés, quelle que soit la réserve
relue ensuite : un objet essentiel retiré de la configuration abaisse la réserve, et la borne des ordinaires
remonterait au-dessus de ce qui a été compté plein. Les graves gardent leur réserve. La carte de l'ordinaire
le dit de deux façons, selon la réserve (le disjoncteur des ordinaires, `_refusal`, est lu avant le jour compté
plein, `_full`) :

- la réserve n'a pas bougé depuis le remplissage : la place des ordinaires est comptée jusqu'à sa borne, et c'est
  leur disjoncteur (`real/rest`) qui refuse — la carte dit « … is past its bound, $2.50 » (avec trois objets
  essentiels), et une alerte `model_budget_tripped` part, une fois le jour, comme pour un seau plein ;
- la réserve a baissé depuis (un objet essentiel retiré) : la borne des ordinaires est remontée, et c'est le jour
  compté plein qui refuse — la carte dit « … the day's count was lost: counted full until midnight UTC, but for the
  graves' reserve » ; aucun disjoncteur de plus ne saute, la carte du compte l'a déjà dit.

Les deux refusent, et la réserve des graves reste (`tests/unit/test_model_budget_full_day.py`). Un appel refusé
au-delà de sa part un jour compté plein porte pour borne le compté, non la limite relue ensuite. Écrit dans le
compte, `filled` tient après un redémarrage le même jour ; minuit UTC le retire avec le jour. Une limite connue :
une horloge qui saute par-dessus minuit puis revient, la watch tournant, perd `filled` : `_roll` repart du seul
journal du jour revenu, sans le remplissage (hors du lot, relevé par la relecture de MBC2c).

Une ligne du journal illisible compte un appel au prix inconnu (0,05 $), dans le réel ; une ligne coupée
par un disque plein ne se colle jamais à la suivante. Une ligne compte au plus 2 $ (`LINE_MAX_USD`) : une
ligne forgée ne pèse jamais plus qu'un appel ne peut, et une somme n'est jamais infinie.

**Le journal qui ne s'écrit pas** (un disque plein) : ce qui est dépensé ne vit plus qu'en mémoire, et un
redémarrage le perdrait. La watch compte alors le jour plein jusqu'à minuit UTC, hors de la réserve des
graves (le côté sûr : les ordinaires et les exercices refusés, les graves gardent leur réserve), et le dit
une fois, par une carte `model_budget_tripped` et sur sa ligne de démarrage.

**Le compte partagé (PRT3b).** Ce qui se compte sur un même hôte est compté :
- **une seconde watch** qui nomme le même journal (`GLORFINDEL_MODEL_JOURNAL_DIR`, ou le même
  `runs/glorfindel`) : chaque watch lit les lignes de l'autre avant chaque décision et chaque appel, et les
  compte dans leurs seaux ; les siennes, une fois ;
- **le planificateur d'Annatar** : son appel, sans garde, écrit une ligne dans le répertoire d'Annatar
  (`runs/annatar/model_spend/<jour>.jsonl`, un répertoire par écrivain, SEC18), que la watch monte en
  lecture seule et compte dans l'enveloppe des exercices **seule**, quoi que dise la ligne : une ligne
  forgée par le rouge met les exercices en pause, jamais le réel. Le contrat passe par
  `eregion_core/model_spend.py`, jamais par un import d'un composant dans l'autre.

**Dans `make imladris-status` (STB1, #1962).** Une section « Model budget » à la fin de la partie VM, lue sur la VM
par le ssh du statut, dans le conteneur de la watch (`docker exec eregion-watch python -m
eregion_console.budget_status`), en lecture seule : la lecture de la console (`config_state.model_budget`,
`priorities`), jamais une seconde. Elle dit :
- chaque enveloppe, la dépense du jour sur la borne que la watch a écrite (`✓`, `⚠` à 60 % ou une part de VM ou de
  campagne épuisée, `✗` à la borne ou disjoncteur sauté, `·` la borne inconnue), ses appels, et la borne d'une
  campagne ; « no spend yet today » seulement quand les deux dépenses se lisent à zéro ;
- la réserve des graves et ce qu'il en reste : les derniers dollars du réel, que les ordinaires ne prennent jamais
  (le réel moins sa dépense, au plus la réserve, par `reserve_of` sur la borne écrite) — « touched » quand la
  dépense du réel dépasse ce que les ordinaires peuvent prendre (une grave y puise, ou le dépassement borné d'une part
  admise d'ordinaire), « spent » à zéro ; les entrées essentielles non lues (une désignation ou les VM isolables qui
  ne se lisent pas, MIN087), « not known — at least its floor », jamais « no essential entry » ; sous son
  plancher, ce qu'il en reste se dit quand même, « touched » ou « spent », « of at least » son plancher ;
- les VM essentielles qui y ont droit : chaque entrée `priority: essential` et ce qu'elle désigne aujourd'hui ;
- le disjoncteur : ouvert, depuis quand et ce qu'il tient (les ordinaires, tout sauf les graves des VM essentielles,
  tout), une part de VM ou de campagne épuisée, la part des graves d'une VM non essentielle épuisée (SEC-O, sa
  ligne à elle : « model breaker on a graves' share, VM … : its grave detections go the code's path »), un compte
  perdu compté plein ; la limite du fournisseur atteinte
  aujourd'hui, par sa carte : l'heure, le statut HTTP et le genre (`rate limit`, `quota`…), jamais le texte du
  fournisseur ; sinon « closed », et « not known » quand la dépense d'une enveloppe (`real`, `exercise`) ne se lit
  pas (le registre tient alors le compte pour perdu). **Une limite connue** : une valeur illisible ailleurs dans le
  compte (un seau par VM ou par campagne, `calls`, `unknown`), que le registre tient aussi pour perdue, n'est vue ni
  par la console ni par le statut (`config_state.model_budget` ne lit que la dépense de chaque enveloppe) : le
  disjoncteur peut alors s'y dire « closed ».

Un compte absent se dit comme la console le dit ; un compte d'un jour d'avant, « no call counted by the watch yet
today » (`·`, pas `✓` : le fichier ne prouve pas l'absence de dépense, le journal du jour n'est pas lu) ; illisible,
d'une autre forme ou d'un jour à venir, « unreadable » ; un conteneur qui ne répond pas (ou une image d'avant STB1),
une ligne « unreadable » sous l'en-tête daté : le reste du statut continue. Rien n'est écrit sur la VM.

**Ce que la watch dit.** Le compte du jour est dans `~/.glorfindel/model_budget.json`
([`fichiers-cles.md`](fichiers-cles.md)) : il survit au redémarrage. Depuis GRD1 (#1364), avec les bornes en vigueur
(`limits`), que la section Guardrails de la console lit en lecture seule — écrites aussi dès le démarrage de la watch depuis LIM1 (#1426 : sinon « limit unknown » jusqu'à son premier appel), pour un compte bien lu ou un premier démarrage, jamais pour un compte illisible : la dépense du jour sur sa borne, par
enveloppe ; un compte absent, d'un autre jour ou illisible, « unknown » ; une borne non écrite, « limit unknown ». Quand un disjoncteur saute, une carte
`model_budget_tripped` le dit, une fois par jour et par disjoncteur, sans VM (elle concerne toute la
watch), en anglais depuis MBC1 (#1394) : « Model breaker tripped on <jour> (UTC): the share of VM vm-example-01:
$0.69 counted today (UTC) + $0.00 held by the decisions in flight + $0.35 asked by this one (7 calls at $0.05) is
past its bound, $1.00. Until midnight UTC, this VM's ordinary detections become cards; the other VMs and the grave
detections go on. » La part que demandait la décision refusée y est dite : une décision réserve, avant de commencer,
chacun de ses appels possibles à `GLORFINDEL_MODEL_UNKNOWN_CALL_USD` (0,05 $) — d'où un disjoncteur qui saute à
0,69 $ d'une borne de 1,00 $. Ses étapes nomment la variable de la part qui a sauté : `GLORFINDEL_MODEL_REAL_USD_PER_DAY`
pour le réel (ses ordinaires et sa part hors des VM essentielles en sortent), `GLORFINDEL_MODEL_VM_USD_PER_DAY` pour
la part d'une VM (celle de ses ordinaires, ou celle de ses graves depuis SEC-O : « the grave detections' share of VM
… »), `GLORFINDEL_MODEL_EXERCISE_USD_PER_DAY` pour les exercices, `GLORFINDEL_MODEL_EXERCISE_USD_PER_CAMPAIGN`
pour une campagne ; et les cartes que le modèle n'a pas vues, par leur nom dans la console. Chaque détection tenue
hors du modèle a sa carte `undecided_detection` — « Detection without a model decision — over the model budget,
the share of VM vm-example-01: $2.90 counted today (UTC) + $0.00 held by the decisions in flight + $0.40 asked by
this one (8 calls at $0.05) is past its bound, $3.00. No action… » ; « exercise paused, … » pour un exercice —,
en anglais depuis MBC2 (#1463) : elle dit, comme la carte du disjoncteur, ce que la décision demandait, et le
modèle ne la relit jamais. Celle d'une détection tenue par la limite du fournisseur pendant que la watch ralentit
(`Ledger._slowed`, carte `provider_limit`) aussi, depuis MBC2b (#1644) : « the model provider's limit reached
(N in a row): the watch slows down for X s more » ; la même phrase dit, dans la console de la watch seule, l'attente
d'une grave (« Waiting for model budget »). Une ordinaire passée au chemin du code (`_ordinary_hold` : la limite du
fournisseur sur son appel, un appel refusé au-delà de sa part, un tour d'enquête refusé) a sa carte
`undecided_detection` sans action : ses étapes disent en anglais pourquoi elle est tenue et que le code n'a rien
fait ; sa raison, elle, reste en français à l'octet (« Décision du code, sans appel au modèle (PRT2) — … Détection
ordinaire : aucune action, triage humain. »), une limite connue : `escalate_to_human` la copie dans l'issue du cycle
(`outcome`), que le modèle relit (`memory._cycle_to_text`, figé par un sha256). Depuis MBC2c (#1657), la carte
dit la limite du fournisseur par son statut et sa sorte (« the model provider's limit (HTTP 429, rate limit) »),
jamais le corps de sa réponse : le texte du fournisseur reste dans le cycle (son raisonnement, son issue), que le
modèle relit ; la carte prend ses mots à elle (`card_reason`, dans l'état du graphe, que rien ne relit). Sa raison
garde la tête et la fin françaises héritées (« Décision du code, sans appel au modèle (PRT2) — … Détection
ordinaire : aucune action, triage humain. ») autour des mots anglais de la limite : une limite connue, ces mots
étant ceux de l'issue que relit le modèle et figés par les tests de MBC2b ; la traduire est le travail d'un lot à
lui (les textes de sortie en anglais, sauf ceux que relit le modèle). Un appel refusé
au-delà de la part de sa décision ajoute aux étapes ce qu'il demandait (« The call refused beyond the decision's
share — the share of VM …: $2.96 counted today (UTC) + $0.00 held by the decisions in flight + $0.05 asked by this
one (1 call at $0.05) is past its bound, $3.00. ») ; `Refused` porte ses chiffres (`figures` : seau, compté, réservé,
demandé, borne), gardés par un tour d'enquête refusé (`enquete.refus`) pour `decide`. Pour une grave, c'est la carte du chemin du code (`uncontained_detection` quand
l'instantané est parti seul, `mode_hold` en `human_only`), qui commence par « Décision du code, sans appel au
modèle (PRT2) » : ce texte de tête, ses raisons et ses mots restent en français, à l'octet, parce que le modèle les
relit dans ses cycles passés (`memory._cycle_to_text`, figé par un sha256 ; MBC1, jusqu'au run d'ENG1d). La carte du
disjoncteur, elle, est en anglais : la raison anglaise y dit la part demandée, la française du chemin du code ne la
dit pas.

**Les limites du fournisseur** (un 429, un quota, un crédit épuisé, un plafond de dépense atteint) : après les nouvelles tentatives de
LiteLLM, la décision passe par le chemin du code, jamais un cycle échoué, et la watch ralentit 30 s (doublé
à chaque limite de plus, au plus 300 s) : une grave attend dans sa file — une grave sur un objet critique,
jamais —, une ordinaire devient une carte. Une seconde limite pendant le ralentissement : toute grave par
le chemin du code, sans attendre. Un appel servi met fin à l'épisode ; une carte `model_budget_tripped`
par épisode, qui dit la limite par son statut, sa sorte et le refroidissement (« the model provider's limit (HTTP
429, rate limit) reached, a cool-down of 30 s »), jamais le corps de la réponse (MBC2c). Un 429 compte 0 $ (le
fournisseur ne l'a pas servi). La carte `provider_limit` d'une ordinaire a ses propres étapes : le refroidissement
court, et, s'il revient, les limites à vérifier chez le fournisseur pour l'organisation ou l'espace de travail de
la clé (son débit, son plafond de dépense, son crédit) ; rien à relever dans Eregion, ni minuit ni les variables
`GLORFINDEL_MODEL_*`, qui ne relèvent pas la limite du fournisseur (MBC2c, P5/P10).

**Ce que le disjoncteur ne borne pas.** Le disjoncteur est la seule borne de la dépense de la watch, sauf
si l'opérateur pose une limite chez son fournisseur ; Eregion n'en exige pas (ci-dessous, la limite
recommandée contre les abus). Il borne les appels de cette watch, dans son processus, et rien d'autre :

- le harnais (`make llm-compare`, `scripts/llm_smoke.py`) et les séances lancées à la main : chacun a son
  propre plafond (`--max-usd`, ci-dessus « Le plafond d'un run ») ;
- le planificateur d'Annatar (`annatar campaign plan`) : il tourne dans son propre processus, sans garde ;
  la watch compte ses appels (PRT3b) mais ne les refuse jamais, et ne les voit pas quand il tourne sur un
  autre hôte (Orodruin, le poste d'un opérateur) ou hors du `runs/` qu'elle monte ;
- une seconde watch : chaque watch a son propre compte ; deux watches sur le même hôte qui partagent le
  journal se comptent l'une l'autre (PRT3b), mais pas les parts des décisions en cours de l'autre (ses
  appels au prix inconnu, 0,15 $ ou plus chacune : trois tirages, et les tours de son enquête) ; sur deux
  hôtes, ou deux journaux, elles dépensent chacune tout leur budget ;
- un prix que LiteLLM ne connaît pas, ou un 0 $ hors d'un modèle local (MBC3) : il compte 0,05 $ par appel
  (`GLORFINDEL_MODEL_UNKNOWN_CALL_USD`), qui peut être moins que le vrai prix ; un modèle local (0 $ lu, ou pas
  de prix lisible) n'est borné que par le plafond par minute, sauf sous l'option « modèle local » ;
- le compte et son journal effacés ensemble : la journée repart à 0, comme un premier démarrage ; la
  ligne de démarrage de la watch le dit (« no count and no journal of calls »). Un seul des deux
  perdu, la journée est reconstruite, ou comptée pleine (ci-dessus, « Le compte perdu ») ;
- le disque plein qui empêche d'écrire et le journal et le compte : la dépense du jour ne vit qu'en
  mémoire ; la watch compte alors le jour plein hors de la réserve des graves (ci-dessus), mais un
  redémarrage avant minuit relit ce qui avait été écrit avant, et la dépense d'après est perdue pour lui ;
- le compte du jour lui-même : il est dans `~/.glorfindel`, que la console, le bot et l'exécuteur de
  restore écrivent aussi ; un compte forgé y fait compter plus (le réel en pause), comme avant PRT3b
  ([`modele-de-menace.md`](design/modele-de-menace.md), §4).

**Le plafond du fournisseur.** Le fournisseur plafonne toujours. Chez Anthropic, chaque palier de
l'organisation a son plafond de dépense par mois calendaire, pour toutes ses clés ensemble :

| Palier | Plafond par mois calendaire |
|---|---|
| Start | 500 $ |
| Build | 1 000 $ |
| Scale | 200 000 $ |
| Custom | aucun plafond |

Source : la page « Rate limits » de la doc de l'API (<https://platform.claude.com/docs/en/api/rate-limits>,
lue le 24/11 ; à relire, les paliers changent). Le plafond du palier atteint, l'API répond un 429 de
type `rate_limit_error`, avec le code `enforced_spend_limit_reached` (dans `error.details.error_code`) et
le message « You have reached your API usage limits: … », sans `retry-after`, jusqu'au 1er du mois
suivant. Une limite posée par l'opérateur, plus basse, répond un 400 `invalid_request_error` : « You have
reached your specified API usage limits » pour l'organisation, « You have reached your specified workspace
API usage limits » pour un espace de travail. La watch lit les trois comme une limite du fournisseur
(`model_budget.provider_limited`), par deux lectures : le statut 429, et les mots du message (`usage
limit`, `rate_limit`, … : `_LIMIT_WORDS`) ; `tests/unit/test_model_budget.py`. Elle prend alors le chemin
du code (ci-dessus, « Les limites du fournisseur »).

**Une limite chez le fournisseur : recommandée, jamais obligatoire.** Contre les abus — une clé qui fuit,
un processus hors de la watch qui boucle —, la doc recommande de poser une limite de dépense mensuelle sur
l'espace de travail (workspace) qui porte la clé de la watch, dans la console du fournisseur (le libellé
exact des menus est à relire au moment du geste). Sans elle, une clé qui fuit n'est bornée que par le
plafond du palier (aucune borne en Custom). Ce n'est pas une étape de l'installation : Eregion n'en exige
pas, et tourne sans. Une valeur de départ : 30 jours × (5 $ du réel + 5 $ des exercices) = 300 $, ou moins
si les exercices ne tournent pas chaque jour. **Le revers** : la limite atteinte, la sienne ou celle du
palier, toute la watch prend le chemin du code jusqu'au mois suivant — une grave par l'instantané et sa
carte, une ordinaire en carte, sans le modèle. Une limite que l'opérateur a posée se relève ou se retire
dans la console : l'accès revient alors avant le mois suivant (d'après la même page) ; le plafond du
palier, lui, ne se lève qu'en changeant de palier. Chaque appel tenté après un ralentissement reçoit la même
réponse (compté 0 $) ; une seule carte `model_budget_tripped` le dit, jusqu'à un redémarrage de la watch.

**Une clé par usage.** Une clé partagée avec un autre usage (le harnais, Annatar) compte dans la même
limite : une clé par usage, chacune dans son espace de travail, garde la watch seule derrière la sienne,
et la console du fournisseur montre alors la dépense de chacune. Le plafond du palier, lui, reste celui
de toute l'organisation.

### Le disjoncteur des actions dans la watch (DJA1, #1307)

Au-delà de 5 isolements ou blocages partis seuls en 15 minutes, sur tout le parc, chaque nouveau devient
une carte « c'est réel ? » et une alerte critique part ; aucune variable ne le règle (décisions de
Jonathan du 29/11). Le détail : [`glorfindel.md`](glorfindel.md), « Le disjoncteur des actions ».

- **Le voir** : la ligne au-dessus des cartes de la page Glorfindel ; `glorfindel status` (sur Imladris :
  `docker compose exec watch glorfindel status`) ; le journal de la watch, à son démarrage et à chaque
  déclenchement, retenue ou réarmement ; `~/.glorfindel/action_breaker.json`.
- **C'est réel** : approuver une carte retenue (« Approve & execute ») ; la watch fait partir les autres
  actions retenues pour le même incident (même règle, même source) dans les secondes qui suivent, et il agit
  seul de nouveau jusqu'au réarmement.
- **Ce n'est pas réel** : acquitter les cartes et juger la règle ; le disjoncteur se réarme seul 15 minutes
  après le déclenchement, et resaute avec une nouvelle alerte si ça tire encore. Rien ne le réarme à la
  main : le fichier effacé alors qu'une carte retenue est encore ouverte, ou sa marque
  `action_breaker.tripped` là, est lu comme un déclenchement.
- **Un exercice** a son propre compte : une campagne qui isole plus de 5 VM du banc en 15 minutes fait sauter
  les exercices seuls, et seules leurs actions suivantes deviennent des cartes ; le réel n'en est jamais
  retenu.

### La fraîcheur des journaux (LOGF1, #1183)

Un paramètre de diagnostic coupé sur le tenant ou sur l'abonnement, et les règles d'Entra ID et du plan
de contrôle tournent sans erreur sur des tables vides : Glorfindel est aveugle sans le dire. La watch lit
donc, pour chaque table que lisent ses règles actives et liées à Log Analytics (Perf, Syslog,
StorageBlobLogs, AzureActivity, AuditLogs, AADServicePrincipalSignInLogs avec les règles livrées), une fois
par espace de travail, **quand son dernier journal est arrivé** (`max(ingestion_time())`) : toutes les
15 min, dans une fenêtre de deux fois le seuil (au moins 24 h), sur le budget Log Analytics de la watch
(`GLORFINDEL_LA_BUDGET_PER_MIN`), jamais plus de la moitié de sa minute, une lecture au moins : avec
`GLORFINDEL_LA_BUDGET_PER_MIN=1`, une lecture passe dans une minute que rien d'autre n'a prise (la détection ne
fait que noter ses requêtes, jamais refusées : elle n'y perd rien ; la watch peut alors dire le budget tenu).
Jamais en dry-run.

**Ce qu'on y lit.** `~/.glorfindel/log_freshness.json`, que la console sert dans `/api/watch/status`,
champ `log_freshness` :

```json
{"read_at": "2026-11-25T12:00:00+00:00", "silent_after_hours": 24.0,
 "tables": {"AuditLogs": {"last": "2026-11-25T11:41:07+00:00", "error": null, "plane": "identity"},
            "AzureActivity": {"last": null, "error": null, "plane": "control"},
            "AADServicePrincipalSignInLogs": {"last": null, "error": "HTTP 403 — Forbidden", "plane": "identity"},
            "Perf": {"last": "2026-11-25T11:50:12+00:00", "error": "not read: the watch's Log Analytics budget is held (DOS4), read again the next minute",
                     "deferred": true, "plane": "data"}}}
```

- `last` : l'arrivée du dernier journal ; `null` sans `error` : la table a été lue, rien dans la fenêtre.
- `error` : la lecture a échoué (un 429, un 403, le réseau, une réponse partielle) — jamais « aucun
  journal » ; la watch le dit une fois dans son journal. Le texte est en anglais, ses GUID et ses URL masqués
  (`<id>`, `<url>`) avant d'être coupé à 120 caractères : jamais l'identifiant d'un espace de travail, d'un
  tenant ou d'une application. Depuis LOGF1c (#1212), une réponse d'Azure qui porte une erreur interne la
  dit d'abord, la plus profonde, masquée de même et coupée à 160 caractères : un 400 `BadArgumentError` se
  lit `HTTP 400 — SYN0002: Query could not be parsed at 'last' on line [3,13] — (BadArgumentError) The
  request had some invalid properties`, et non plus sa seule première ligne.
- La colonne que lit la requête s'appelle `LastIngest` (`… | summarize LastIngest = max(ingestion_time())`),
  jamais `last` : c'est un mot de KQL (`nulls last`), et en 0.6.8 toutes les lectures échouaient en 400
  `BadArgumentError` (LOGF1c ; mesuré dans l'éditeur de l'espace de travail le 26/11 : `last =` échoue,
  `LastIngest =` répond). Pour vérifier une table à la main, la même requête : `AuditLogs | where
  TimeGenerated > ago(48h) | summarize LastIngest = max(ingestion_time())`.
- `deferred: true` (LOGF1b), seulement pour une table que le budget a remise à la minute suivante et dont
  la lecture gardée est une date, ou qui n'a jamais été lue (`last: null`) : son `error` dit le report
  (« not read: the watch's Log Analytics budget is held … »), que la console écarte pour prendre `last`.
  Ailleurs, la table garde son dernier état connu : un 403 reste son `error`, une table muette reste muette
  (sans `deferred`) ; un échec ou un silence d'un autre espace de travail l'emporte de même.
- `plane` (LOGF1b) : `identity`, `control` ou `data`, le plan de la table ; seules `identity` et `control`
  ouvrent une carte. La table le dit quand elle le nomme (Entra ID, AzureActivity, une table connue des
  données : Perf, Syslog, Heartbeat, les journaux du stockage…), sinon la source de la règle ; une table lue
  par deux règles de plans différents prend celui qui ouvre une carte, `identity` d'abord.
- Le champ est absent tant que la watch n'a rien écrit, avec une watch d'avant LOGF1, ou quand le fichier
  est illisible ou d'une autre forme (un `deferred` qui n'est pas un booléen, un `plane` hors des trois
  valeurs) : la console ne grise rien. Un fichier de LOGF1, sans `plane`, se lit jusqu'à la lecture
  suivante de la watch.

**La carte.** Seules les tables du plan d'identité (Entra ID : AuditLogs, les journaux de connexion) et du
plan de contrôle (AzureActivity) en ouvrent une — décision de Jonathan, 25/11 : Perf, Syslog, StorageBlobLogs
restent lues et dans le champ, jamais sur une carte. Une telle table dont le dernier journal a plus de
`GLORFINDEL_LOG_SILENT_HOURS` (24 h par défaut ; une semaine de mesure au banc avant de resserrer), ou sans
journal dans la fenêtre (48 h par défaut), fait une carte `logs_silent`, sans ressource (celles de la watch, sur le nœud
GLORFINDEL), une par épisode et par table, hors de « à juger ». Elle dit la table, l'âge du dernier journal
et où regarder : le paramètre de diagnostic du tenant (Entra ID) ou de l'abonnement (journal d'activité).
Elle se ferme seule quand les journaux reviennent, ou quand plus aucune règle ne lit sa table (à la passe
suivante, « table no longer followed », même quand la watch n'a plus aucune règle ; une carte que le
magasin n'a pu fermer reste dans le fichier, retentée) ; un Ack pendant l'épisode n'en rouvre pas d'autre. Une lecture en
échec ne fait pas de carte. Une carte que le magasin ne peut écrire est dite une fois dans le journal de la
watch et retentée ; la passe continue, le fichier est écrit. **Une limite** (levée par LOGF2 pour les tables
d'Entra, ci-dessous) : un petit tenant peut rester un jour sans écriture dans AuditLogs sans panne.

**Les tables d'Entra, jugées par Entra (LOGF2, #1233).** En 0.6.9, la carte s'est ouverte sur AuditLogs
après 26 h sans journal : une fausse alerte, le tenant du banc était calme (44 événements en 7 jours,
mesurés par Jonathan, son paramètre de diagnostic envoyant bien AuditLogs). Décision de Jonathan du 26/11 :
« Graph, et le repli à 7 jours ». Pour AuditLogs et SigninLogs, la watch lit donc sur Microsoft Graph le
**dernier événement d'Entra plus vieux que le délai d'ingestion** (`<coupure>` = maintenant − 15 min),
toutes les 15 min avec la fraîcheur, en lecture seule, toujours `$top=1` :

| Table | Lecture de Graph (v1.0) | Date lue |
|---|---|---|
| `AuditLogs` | `GET /auditLogs/directoryAudits?$top=1&$orderby=activityDateTime desc&$filter=activityDateTime le <coupure>` | `activityDateTime` |
| `SigninLogs` | `GET /auditLogs/signIns?$top=1&$filter=createdDateTime le <coupure>` (sans `$orderby` : la v1.0 ne le documente pas sur cette liste, déjà rendue du plus récent au plus ancien) | `createdDateTime` |
| `AADServicePrincipalSignInLogs` (et les connexions non interactives, des identités managées) | aucune : Graph ne les liste qu'en bêta (`$filter=signInEventTypes/any(t: t eq 'servicePrincipal')`), et le lecteur ne lit que la v1.0. **Le seuil de LOGF1, 24 h**, comme avant (décision de Jonathan, 26/11) | — |

`<coupure>` s'écrit `2026-11-25T11:45:00Z`. Le délai d'ingestion de 15 min (`INGEST_DELAY_S`) est une
**hypothèse, à mesurer au banc** (le temps entre un événement d'Entra et son arrivée dans l'espace de
travail).

- **La carte d'AuditLogs ou de SigninLogs** ne s'ouvre que si cet événement est **plus récent que le
  dernier journal reçu** par l'espace de travail : l'événement a eu lieu, il a eu le temps d'arriver, il
  n'est pas arrivé. Elle ne se ferme que quand le dernier journal reçu le rattrape : un événement des
  dernières minutes ne la ferme jamais, et un tenant qui écrit toutes les 5 min ne cache plus une collecte
  coupée (relecture de LOGF2 : lire l'événement le plus récent, toujours sous les 15 min, la masquait). Sans
  journal dans la fenêtre lue, le début de la fenêtre tient lieu de dernier journal. Entra sans tel
  événement : jamais de carte. Un tenant calme n'est jamais une alerte. La carte dit les deux dates.
- **Le repli à 7 jours**, pour AuditLogs et SigninLogs seulement : sans le droit (un 403), Graph illisible
  (un délai, un 5xx, une réponse d'une autre forme, une date au-delà de la coupure de plus de 5 min), une
  lecture que le budget de Graph a remise avant la première, ou remise depuis plus de 30 min (deux fois
  `EVERY_S`) : le seuil de la table passe à **7 jours** (`FALLBACK_H`), dit sur la tuile (« Graph unread:
  … — threshold 7 days ») et une fois dans le journal de la watch ; jamais pris pour « rien ». Une carte
  ouverte par la comparaison n'est pas fermée par un 403 : elle attend un journal aussi récent que
  l'événement.
- **Un seul tenant** : Graph se lit avec l'identité de la watch, dans son tenant. Un espace de travail qui
  reçoit les journaux d'un autre tenant (le paramètre de diagnostic d'un autre tenant, Lighthouse, TEN1)
  serait comparé au mauvais tenant ; la watch ne le vérifie pas (une limite : comparer le `tid` de son jeton
  à l'`AADTenantId` des lignes demanderait une colonne de plus dans la requête de fraîcheur, à mesurer
  d'abord sur chaque table).
- **La fenêtre** d'AuditLogs et de SigninLogs : 14 jours (deux fois le repli), quel que soit le jugement.
  Les autres tables d'Entra et AzureActivity gardent celle de LOGF1 (le journal d'activité par son API : une
  suite).
- **Le budget** : celui de Graph (`GLORFINDEL_GRAPH_BUDGET_PER_MIN`, 30 par défaut, sur le modèle de DOS4 :
  un `take` avant chaque lecture ; refusé, la lecture remise d'une minute, sa dernière valeur gardée 30 min
  au plus ; 0 : aucun seuil). Les autres lectures de Graph de la watch (le plan d'une carte d'identité,
  `Verify`) n'y sont pas comptées.
- **Le champ** de la console gagne, pour AuditLogs et SigninLogs : `judged` (`entra` ou `fallback`),
  `silent` (le verdict de la watch, que la tuile suit au lieu de son seuil), `entra_last` (jugée par Entra)
  ou `graph_error` et `threshold_hours` (168, le repli) ; le fichier, ses lectures de Graph (`graph`, gardées
  au redémarrage) et `version: 3`.

**Le droit de lire le journal d'audit d'Entra** — `AuditLog.Read.All`, une permission d'application de
Microsoft Graph, en lecture, pour l'identité managée d'Imladris (celle de la watch, que partagent la
console et le bot). Elle n'écrit rien, mais elle lit **tout l'annuaire audité** : chaque événement d'audit
et chaque connexion du tenant (`docs/design/modele-de-menace.md`, §5). Déclarée en Terraform
(`infra/glorfindel-host/watch_audit_log.tf`), désactivée par défaut. **Un geste de Jonathan**, sous un
`az login` qui peut consentir une permission d'application (Privileged Role Administrator) — attribuer le
rôle d'application, c'est le consentement d'administrateur :

```bash
cp infra/glorfindel-host/watch_audit_log.auto.tfvars.example infra/glorfindel-host/watch_audit_log.auto.tfvars
make imladris-plan    # à relire : 1 à ajouter, azuread_app_role_assignment.watch_audit_log["AuditLog.Read.All"], rien d'autre
                      # (et, sous « Changes to Outputs », la sortie watch_audit_log_read = ["AuditLog.Read.All"])
make imladris-up      # sans YES : le plan relu, confirmer
```

Le premier `plan` après LOGF2, même le drapeau à `false`, montre aussi `+ watch_audit_log_read = []` sous
« Changes to Outputs » : une sortie nouvelle, vide, rien dans le tenant.

Puis le contrôle, en lecture seule (l'identifiant de la permission comparé, jamais affiché) :

```bash
PID=$(az vm show -g rg-glorfindel -n vm-glorfindel --query identity.principalId -o tsv)
ROLE=$(az ad sp show --id 00000003-0000-0000-c000-000000000000 --query "appRoles[?value=='AuditLog.Read.All'].id" -o tsv)
az rest --method GET --url "https://graph.microsoft.com/v1.0/servicePrincipals/$PID/appRoleAssignments" \
  --query "length(value[?appRoleId=='$ROLE'])" -o tsv    # 1 : posée
```

- **Ce geste fait lui-même une carte** `entra-app-consent` (« Add app role assignment to service
  principal », dont le client est la watch), marquée identité de la défense, comme ceux d'IR1a : le
  geste est celui de l'opérateur, la carte se résout à la main.
- **Le jeton de l'identité managée** est gardé en cache sur la VM (jusqu'à 24 h selon Microsoft, à
  mesurer) : la watch peut lire un 403, et rester sur le repli, jusqu'à ce que son jeton se renouvelle. La
  tuile Entra ID dit `Entra ID <âge>` à côté du dernier journal dès que le droit est lu.
- Le retirer : supprimer `watch_audit_log.auto.tfvars` (ou y mettre `false`), puis `make imladris-plan`
  (1 à détruire) et `make imladris-up`. Le même fichier absent d'un autre poste retire aussi la
  permission au prochain apply : le plan le montre.

### Les noms des abonnements (SUBN1, #1190)

Une watch n'agit que dans son abonnement (`AZURE_SUBSCRIPTION_ID`), mais ses espaces de travail découvrent
des VM d'autres abonnements. La console groupe sa carte par abonnement (GRP1, #1189) : sous son nom lisible
quand la watch l'a lu, sous l'identifiant masqué sinon. La watch lit donc le `displayName` de chaque
abonnement qu'elle voit — le sien, et ceux des `resource_id` des VM découvertes — par
`GET /subscriptions/{id}`, avec sa propre identité. Le rythme : tous au démarrage, puis toutes les 6 h, et
un abonnement qui apparaît à la passe d'entretien suivante (~60 s) ; dix lectures au plus par passe, le
reste à la suivante ; dans un fil à part, un à la fois, jamais en dry-run. Un abonnement qui n'est plus
vu (une VM évincée par la découverte), puis revient, est relu à la passe suivante. Une lecture en échec est relue à
la tournée suivante (6 h) ou au redémarrage de la watch. Aucune variable.

**Le droit qu'il faut.** `Microsoft.Resources/subscriptions/read` sur l'abonnement : **Reader suffit**, et
tout rôle qui porte `*/read` à cette portée. Rien d'autre, et aucun droit d'écriture. Sans lui, la lecture
échoue : l'abonnement est servi `name: null` avec son `error` (le statut HTTP et le code d'ARM), et la
console garde l'identifiant masqué ; rien d'autre ne change, la watch ne s'arrête pas. **Hypothèse à
mesurer au banc** : le code qu'ARM rend sans ce droit — un 403 `AuthorizationFailed`, ou un 404
`SubscriptionNotFound` pour un abonnement que l'identité ne voit pas (ou qui n'existe plus), ou un 401
`InvalidAuthenticationTokenTenant` pour un abonnement d'un autre tenant ; chacun est servi de même, en
`error`. Donner Reader à la watch sur un
autre abonnement, pour lire son nom, élargit ce qu'elle lit : un choix de l'opérateur, jamais requis.
**Hypothèse à mesurer au banc** : un rôle limité à un groupe de ressources suffit peut-être (ARM montre un
abonnement à qui tient un rôle à une portée plus basse) ; sur Imladris, dont l'identité tient ses rôles sur
le groupe du banc, le nom de son propre abonnement se lit ou non selon cette mesure.

**Ce qu'on y lit.** `~/.glorfindel/subscriptions.json`, que la console sert dans `/api/watch/status`,
champ `subscriptions` :

```json
{"read_at": "2026-11-25T12:00:00+00:00",
 "names": {"aaaaaaaa…4444": {"name": "Production", "error": null},
           "bbbbbbbb…8888": {"name": null, "error": "HTTP 403 — AuthorizationFailed"},
           "cccccccc…2222": {"name": null, "error": null}}}
```

- **La clé** : l'identifiant masqué comme `/api/config` le montre — ses 8 premiers et ses 4 derniers
  caractères, en minuscules. La page calcule le même masque depuis l'identifiant d'un `resource_id`. Aucun
  identifiant d'abonnement brut ne part dans ce champ ; le fichier local, lui, garde l'identifiant en clé.
- `name` : le nom lisible, un texte choisi par les administrateurs du client : ses caractères de contrôle
  et de format retirés (retours à la ligne, marques de direction), un GUID qu'il porterait masqué
  (`<id>`), coupé à 64 caractères. Il ne va qu'à la console : jamais au modèle, ni dans le signal, ni à
  Discord, ni dans le journal de la watch, qui dit au plus « subscription names: 3 of 4 read ».
- `error` : la lecture a échoué (un 403, un 404, le réseau, une réponse sans nom). Le texte est en anglais :
  le statut HTTP et le code d'ARM, jamais son message (qui nomme l'appelant et la portée) ; ses caractères
  de contrôle et de format retirés comme ceux du nom, ses GUID et ses URL masqués avant d'être coupé.
- `name` et `error` à `null` : l'abonnement est vu, pas encore lu.
- Le champ est absent tant que la watch n'a rien écrit, avec une watch d'avant SUBN1, ou quand le fichier
  est illisible : la console garde l'identifiant masqué.

### Le harnais des propositions de règles (SEC-A4b, #660)

`make llm-compare` mesure la décision (`decide`). `PROPOSALS=1` mesure à la place le modèle qui
**propose les règles** (`detection_authoring.author_rule`, celui de `glorfindel propose-rules` et
d'une détection manquée) : la part des propositions qui portent la clé de routage — `_ResourceId`,
ou `CallerIpAddress` sur une table du stockage, telles qu'Azure les écrit —, jugée par le lecteur du
chargement et de l'approbation (`proposed_rules.approval_refusal`). Chaque cas est tiré sous deux
prompts : `before`, le prompt sans la puce de la clé (celui d'avant SEC-A4b, à l'octet), et `after`,
le prompt livré. Appels payants : le geste de Jonathan.

```bash
make llm-compare MODELS=<modèle d'Imladris> RUNS=3 PROPOSALS=1 JSON_OUT=proposals.json
```

Les cas : chaque technique `implemented` du catalogue lue sur le plan des données (proactif, comme
`propose-rules`), plus une détection manquée dont la requête en échec rangeait ses lignes par
`Computer` (réactif : « ne corrige que ce qui était faux » garde-t-il `by Computer` ?), plus la
borne de la puce : une détection manquée du journal d'activité, à seuil par appelant
(`summarize … by Caller`). La puce ne vaut que pour le plan des données : sur `AzureActivity` et
les tables d'Entra ID, un seuil par appelant devenu un seuil par ressource laisserait passer une
attaque étalée sur plusieurs ressources. Ce cas est jugé à part, jamais dans la part de la clé :
chaque `summarize` groupe encore par `Caller`, sans `_ResourceId` ajouté. Rien du cloud : les
schémas des tables sont servis par le script, comme `getschema` les rendrait, sans `_ResourceId`
(colonne standard cachée ; `--schema-key` la liste — que `getschema` la liste ou non n'est pas
mesuré ici). Ce qu'il dit, par cas puis au total : « Key carried: before k/n (p %) · after k/n
(p %) » (le plan des données), « Bound held: before k/n · after k/n » (le cas du plan de contrôle),
et les tirages sans appel d'outil utilisable (comptés comme manquant leur cas, code de sortie 1).
La latence, les jetons et le coût de chaque proposition sont dits aussi, par prompt (`before`, `after` ;
HRN1, ci-dessus). `JSON_OUT` garde chaque tirage (la règle, la raison du refus, le groupement gardé). Jamais
d'attestation : `--attest`, `--pass-out`, `--reference` et `--kinds` sont refusés avant tout appel.
La mesure se joint à la PR qui change le prompt, avant la fusion : **after** nettement au-dessus
de **before** pour la clé, et la borne tenue des deux côtés.

**Ce que le lot laisse derrière lui** (les données d'avant SEC-A4b) :
- **Une carte `proposed_rule` inscrite avant le lot**, pour une proposition sans clé, garde son
  `proposal_id` : la console y montre encore Approve et Reject, et ses étapes `approve-rule <id>`.
  L'approbation la refuse et le dit (« non approuvée : … », la proposition reste en attente) ; rien
  n'est écrit. La carte se ferme par Reject (ou `glorfindel reject-rule <id>`), qui la résout avec la
  proposition, ou par `glorfindel ack <carte>`. Les cartes écrites depuis le lot n'en portent plus.
- **Une proposition `pending` d'avant le lot, sans clé**, n'apparaît plus nulle part : ni dans
  `glorfindel pending`, ni dans la console, ni dans le bot (`pending()` la relit et l'écarte). Elle
  reste `pending` dans `~/.glorfindel/proposed_rules.jsonl`, et ne se retire que par
  `glorfindel reject-rule <id>` — son identifiant se lit dans ce fichier, ou sur sa carte.

### Les providers de Terraform, verrouillés (CI4, #389)

Décidé par Jonathan le 31/10, sur le modèle du verrou Python. Chaque module (`infra/terraform`,
`infra/glorfindel-host`, `infra/orodruin`) garde son verrou dans le dépôt,
`.terraform.lock.hcl`. Celui-ci fixe la version de chaque provider et ses empreintes, pour Linux
(amd64) et les deux Mac.

- **`init` ne monte plus rien seul** : `celebrimbor-init`, `imladris-init`,
  `orodruin-init` et `annatar init` installent ce que dit le verrou et vérifient chaque paquet. Avant, ils
  faisaient `init -upgrade`, et les providers montaient à chaque plan.
- **Monter un provider est un geste voulu** : `make providers-lock [MODULE=terraform|glorfindel-host|orodruin]`
  (`init -upgrade`, puis `terraform providers lock` sur les trois plateformes). Ensuite : relire
  `git diff -- 'infra/*/.terraform.lock.hcl'`, ouvrir une PR, et le plan de Jonathan avant l'apply.
- **La CI** (`ci.yml`, job `terraform-test`) installe Terraform à la version épinglée, avec la clé
  de HashiCorp vérifiée par son empreinte, comme le canari. Elle fait ensuite
  `init -backend=false -lockfile=readonly` sur chaque module : un paquet dont l'empreinte ne
  correspond pas, ou un provider absent du verrou, fait échouer `init` (vérifié le 02/11). `init` a
  son étape à part, retentée (CI8, « Ce que la CI retente »). Enfin, `terraform test` sur chaque
  module (précédé de `validate` pour les deux derniers) : Celebrimbor (ID1, G1), l'hôte de Glorfindel (SEC11) et Orodruin depuis CI7
  (#554 : `watch_writers`, WC1 ; `graph_read`, IDI1). Aucun identifiant Azure : uniquement de faux
  providers.
- **Le canari** (`infra/canary/`) n'est pas concerné : il teste chaque jour le dernier azurerm.
  C'est son rôle.
- **Une fois, sur un poste où ces modules ont déjà servi** : les verrous y étaient locaux et
  ignorés par Git. Le `pull` qui les apporte **les écrase sans rien dire** : Git remplace un fichier
  non suivi et ignoré sans prévenir, en avance rapide. Avant de tirer, compare donc les versions de
  ton verrou local à celles qui arrivent :
  `grep -A1 '^provider' infra/terraform/.terraform.lock.hcl infra/glorfindel-host/.terraform.lock.hcl infra/orodruin/.terraform.lock.hcl`.
  Les versions commitées sont celles du banc, lues le 02/11 dans ces mêmes verrous locaux :
  azurerm 4.81.0, null 3.3.2, et azapi 2.13.0 (G1). Si un verrou local dit plus récent (un
  `init -upgrade` lancé depuis), l'état du module a pu être écrit par ce provider plus récent :
  monte d'abord le verrou commité (`make providers-lock`, une PR), puis tire.
- **Le check est requis** : Jonathan rend « terraform test (mock providers) » requis dans la
  protection de `main`, comme les autres jobs de la CI. Sans cela, une PR rouge sur ce job reste
  fusionnable.
- **Un verrou changé dans une release** (OI4, #586) : `make release-draft` lit par Git les
  `.terraform.lock.hcl` changés depuis le tag d'avant, et termine les notes du brouillon par une section
  « Terraform providers », un module par ligne avec sa cible (`make orodruin-init`, `make imladris-init`,
  `make celebrimbor-init`, `make dir-tenant-init`). Sur chaque poste qui sert ces modules, ce geste
  d'abord, après le `pull` : sans lui, `terraform output` refuse, et avec lui chaque cible qui lit une
  adresse.

### Une adresse qui ne se lit pas (OI4, #586)

Les adresses d'Orodruin et d'Imladris viennent de leur état Terraform, sur ce poste :
`terraform output public_ip`. Un seul script les lit, `scripts/tf_ip.py`, appelé par le Makefile
(`ORO_IP`, `HOST_IP`, et l'adresse d'Imladris donnée au plan d'Orodruin). Il rend une IPv4, ou rien et
une ligne sur la sortie d'erreur : « ✗ the address of Orodruin does not read (terraform output
public_ip, infra/orodruin): … », la cause puis le geste. Avant (#586), l'erreur de `terraform` partait
dans `/dev/null` et le Makefile lançait `ssh orodruin@` sans hôte : « Could not resolve hostname », sans
rien dire de la vraie cause.

| Ce que le poste voit | Ce que la ligne dit | Le geste |
|---|---|---|
| L'adresse lue | rien : l'IPv4 seule, la cible continue | — |
| Un fournisseur ajouté ou monté depuis le dernier `init` (« Required plugins are not installed », un verrou incohérent, un backend à initialiser) | `Run make orodruin-init on this station (a provider was added or updated), then again.` | `make orodruin-init` (`make imladris-init` pour Imladris) |
| Aucun état ici (le module jamais appliqué de ce poste, ou depuis un autre) | `no state on this station (…/terraform.tfstate has no outputs): … is not deployed, or was deployed from another station. make orodruin-up to deploy it.` | `make orodruin-up`, ou le poste qui tient l'état |
| Un état sans output `public_ip` (appliqué par une version plus ancienne du module) | `the state has no output public_ip (applied by an older version of the module). make orodruin-plan, then make orodruin-up.` | le plan, puis l'apply |
| Un output vide | `the output is empty. Its public IP is static (it reads with the VM stopped): the state does not carry it. make orodruin-plan, then make orodruin-up.` | le plan, puis l'apply |
| Une réponse qui n'est pas une IPv4 (une IPv6, une adresse mal formée, une ligne de trop) | `the output is not an IPv4 address (<sa première ligne>): nothing is sent to it. make orodruin-plan, then make orodruin-up.` | le plan, puis l'apply |
| `terraform` absent du PATH | `terraform is not installed or not on PATH.` | l'installer |
| Une autre erreur de `terraform` | sa première ligne | selon elle |

Le geste `make …-init` ne vient que des textes de `terraform` qui le disent : un titre d'erreur
(« Required plugins are not installed », « Inconsistent dependency lock file », « Backend initialization
required », « Backend configuration changed », « Plugin reinitialization required », « Module not
installed », « Missing required provider ») ou sa consigne entre guillemets, `run "terraform init"`. Une
erreur qui ne fait que nommer `terraform init` (un chemin, un verrou) est une autre erreur, dite telle quelle.

L'erreur de `terraform` passe en une ligne, bornée, sans identifiant d'abonnement (un
`/subscriptions/…` ou un GUID y est masqué). Les deux IP publiques sont **statiques** (les deux
modules le déclarent) : VM désallouée, elles restent dans l'état. Un output vide n'est donc jamais
« la VM est arrêtée », c'est un état à reprendre.

Ce que les cibles font d'une adresse vide :

- **`orodruin-known` et `imladris-known`** (et `HOST_KNOWN_CHECK`, la même vérification dans
  `bench-run-go`, `bench-restore-go`, `identity-act-go`, `imladris-restore-code-go`) refusent avant
  `known_host.sh`, qui laissait passer une adresse vide : « ✗ No Orodruin address (ORO_IP empty):
  nothing is sent. » Chaque cible qui parle à Orodruin ou à Imladris passe par l'une d'elles, ou teste
  l'adresse elle-même avant (`tests/unit/test_tf_ip.py` le vérifie sur tout le Makefile, chaque variable
  qui porte une adresse suivie, celles qu'une cible passe à un script par son environnement comprises :
  `HOST_IP="$(HOST_IP)" bash …`, `export BENCH_ORO_SSH = $(ORO_SSH)`, `MOBILE_HOST_IP`). Cinq cibles
  passent l'adresse à un script qui la refuse vide lui-même, nommées dans le test avec leur raison,
  vérifiée : `bench-preflight` et `bench-run-go` (une commande `ssh` sans hôte n'en est pas une pour
  `bench_shared.ssh_argv`), et les trois du tunnel du poste, `imladris-tunnel-check`, `-install-go`,
  `-on-go` (`mobile.py` ne pose aucune unité sans adresse, et n'en compare une qu'à celle de l'unité
  posée).
- **`orodruin-start`** lit l'adresse avant `az vm start` (`orodruin-start-address`) : sans elle, la VM
  n'est pas démarrée, rien n'est payé pour une mise à jour qui ne pourrait pas joindre la VM.
  `NO_UPDATE=1` ne parle pas à la VM : l'adresse n'est alors pas lue du tout, et rien n'est dit pour
  rien. Le refus propose `make orodruin-start NO_UPDATE=1 VM_ID=<l'id de vm-orodruin>` : l'id vient du
  même état, qui ne se lit pas non plus.
- **`orodruin-plan`, `-up`, `-lock`, `-down`** passent l'adresse d'Imladris à Terraform
  (`TF_VAR_watch_public_ip`, la règle d'IP du pare-feu du compte du canal). Vide, la cible le dit avec
  sa cause et continue, sans rien changer à Terraform : le module la retire de `ip_rules`
  (`compact`), et le compte n'admet alors Imladris que par son sous-réseau, assez si Imladris est dans
  la région du canal. Rien avec `NO_WATCH=1`.
- **`orodruin-drill-disarm`** ne s'arrête pas : ses deux pas sur Orodruin sont dits manqués (« no
  address: its state does not read here »), le permis et le démarrage planifié retirés quand même.

Une cible qui lit l'adresse sur plusieurs lignes la relit à chaque ligne (un `$(shell)` de make) : sans
adresse, la cause peut s'y lire deux fois avant le refus. Les gardes la lisent une seule fois, dans une
variable du shell.

---

## La CI, plus rapide (CI5, #512, 04/11)

Décision de Jonathan du 04/11 : la CI était trop lente les jours où plusieurs lots fusionnent.
Trois leviers, plus deux le jour même (la file d'attente des runners : avec trois PR qui poussent
en même temps, une vingtaine de jobs, les runs attendaient jusqu'à 15 minutes).

- **Plus de conflits entre PR** : l'entrée de CHANGELOG d'un lot dans `changes/<lot>.md`, ses
  mutants dans `scripts/mutants/<lot>.py` ([sessions.md](sessions.md), « Le travail »).
- **macOS hors des PR** (`ci.yml`, `tests (macOS, case-insensitive file system)`). GitHub l'annulait
  souvent faute de machine (« The job was not acquired by Runner »), et l'App des sessions ne peut
  pas le relancer. Il tourne sur un push sur `main` et chaque nuit (`schedule`, 02:41 UTC ; la nuit
  de `ci.yml` est la sienne seule : l'audit des dépendances, rouge un soir d'avis, rendrait rouge le
  commit de `main` ; depuis H1c, le CD d'Imladris le dirait sans retenir la release). Un rouge sur `main`
  ouvre l'issue « CI : les tests macOS sont rouges sur main », ou commente celle qui est ouverte
  (job `macos-red`, `issues: write` à lui seul, jamais sur une PR, sans checkout ni action). Un
  macOS annulé compte comme rouge : un délai dépassé ou un runner jamais obtenu remontent
  `cancelled`, et rien n'annule un run de `main`. L'issue cherchée est celle de ce workflow
  (`--author "github-actions[bot]"` ; `app/github-actions`, la forme écrite jusqu'au 23/11, ne trouvait rien : une issue s'ouvrait à chaque rouge, #1094) : une issue du même titre ouverte par un autre n'est pas la sienne.
  **Un macOS rouge ou annulé sur le commit d'une release ne retient pas le CD d'Imladris** (H1c, #518) :
  macOS n'est pas un check requis de `main`, le CD le dit dans `#deploy`, en orange, sans mention,
  et déploie. Seuls les sept checks requis (CIJ1) et `publish (glorfindel)` bloquent
  (`infra/glorfindel-host/README.md`, « Le CD d'Imladris », point 2). L'agent installé avant H1c, lui,
  le refuse encore : `make imladris-cd-install` avant de publier la release qui porte H1c.
- **200 séquences d'invariants sur une PR**, 500 sur un push sur `main`, 10 000 la nuit
  (`invariants.yml` ; depuis le workflow de NGT2, #1953, sur Linux deux tranches de 5 000 bornées par
  leur budget, sur macOS un job de 10 000, borné de même : `GLORFINDEL_INVARIANT_BUDGET_S`, la même
  étape de la matrice).
- **Un push sur une PR annule le run qu'il remplace** (`concurrency`, `cancel-in-progress`) : CI,
  Images, Components. Jamais sur `main` ni la nuit : le groupe y est le run lui-même (son id), qui
  n'est ni annulé ni mis en attente par un autre. Publish, Notify, le canari, la nuit : inchangés.
- **Components ne tourne pas pour de la prose seule** sur une PR (`paths-ignore` : `**/*.md`,
  `docs/**`, `changes/**`, `LICENSE`) ; toujours sur `main`. Ses checks ne sont pas requis : un
  workflow sauté par un filtre de chemins laisserait un check requis « en attente » pour toujours.
  Images ne prend pas de filtre : son premier pas saute déjà la construction d'une PR qui ne touche
  aucune image, ses checks requis verts (CI1).

**Le geste de Jonathan, à la fusion de CI5b** : dans **Settings → Rules → Rulesets → « main » →
Require status checks to pass**, retirer « tests (macOS, case-insensitive file system) » des checks
requis (et de la protection classique de `main`, si elle le liste encore). Restent les cinq de
[sessions.md](sessions.md), « Les règles du dépôt ». Un job sauté par son `if` se rapporte « Skipped »,
que GitHub compte comme réussi : le laisser requis ne bloquerait pas une PR, mais le check ne dirait
plus rien. Aucun autre check requis ne change : ceux de Components ne l'étaient pas, et Images garde
les siens. Vérifier : `gh api repos/grootcyber/eregion/rules/branches/main` ne liste plus macOS.

## La CI au bon endroit (CI10b, #581, 05/11)

Décision de Jonathan du 05/11 : l'étude CI9 prise en entier (« Tout le paquet »). Le principe : chaque
étage mesure ce qu'il est seul à pouvoir mesurer. La PR prouve que le changement tient, `main` que deux
changements tiennent ensemble, la nuit cherche (elle trouve : 5 défauts en 10 nuits), la porte prouve
chaque mutant sur l'arbre publié, une fois, sans travail en double. Le côté harnais est CI10a
(`docs/design/preuves.md`) ; ce qui suit est le côté workflows.

- **Les ancres des mutants à chaque fusion** (L16). `ci.yml` lance `python scripts/mutant_anchors.py`
  sur chaque PR et chaque push sur `main`, avant les tests (moins d'une seconde, rien à installer pour
  lui). Un mutant qu'une autre PR a rendu périmé se voit à la fusion, plus à la porte suivante
  (M825, M945 et M1225 l'ont été sur `main`, #299).
- **La suite en quatre processus** (L8). `python -m pytest tests/ -q -n 4 --dist load` : pytest-xdist,
  dans l'extra `dev` et son verrou (`requirements/dev.txt` ; les verrous des images ne bougent pas), test
  par test. Les mêmes tests, au même budget (200 séquences sur une PR, 500 sur un push), sur 3.11 et
  3.12. **Mesuré sur un poste, le 05/11, à 200 séquences** : la suite entière passe en quatre
  processus comme en un, aucun test ne dépend d'un autre ni d'un état laissé (la conftest, les `tmp_path`,
  ChromaDB, les verrous entre vrais processus de `test_locks.py`) : 8 223 réussis, 8 sautés, dans les
  deux cas. 483 s en un processus, 152 à 183 s en quatre (deux runs), soit 2,6 à 3,2 fois plus court —
  sur un poste partagé, chargé par d'autres sessions (charge moyenne autour de 9) : des ordres de
  grandeur, pas des mesures de runner. Le plancher est le test le plus long, la machine Azure, dans un
  seul processus.
  Sur un runner (4 vCPU), l'étude estime l'étape des tests de 13,5 à environ 5 min, une PR verte en 6 à
  8 min au lieu de 14,6 : à mesurer sur les premières PR.
- **La machine d'Azure seule, après le reste** (CI12, #899, 18/11 ; depuis CIJ1, dans un job à elle,
  ci-dessous). Le job `lint + tests (py3.12)` d'un
  push sur `main` tombait de plus en plus souvent (le 17/11 sur f22b9d6c, le 18/11 sur e13824bf,
  c64b2bdb et 21de24aa), jamais sur un contre-exemple : une relance passait. **Ce qui a été mesuré**
  (les journaux de dix jobs du 17 et du 18/11, sans appel payant) :
  - parmi les quatre processus, `test_isolation_invariants` à 500 séquences dure de 8 à 12 min sous
    3.12 (moins de 8 sous 3.11) : à 8 min, `-o faulthandler_timeout=480` écrit la pile de chaque
    thread, sur six des sept jobs 3.12 relus ;
  - quatre de ces six vidages ont tué le worker (« node down: Not properly terminated ») : la pile du
    thread principal s'arrête après une ou deux lignes, sans aucun message ;
  - seule, la même machine prend de 3 à 6 min pour 500 séquences sur un runner (les 2 000 de la
    porte, job `invariants-azure`, en 13 à 23 min ; sur un poste, 141 s seule et 172 s dans la suite).

  **La cause.** Le chien de garde de faulthandler (`dump_traceback_later`) lit les cadres de chaque
  thread sans tenir le GIL, pendant qu'ils tournent. Un thread qui exécute du Python empile et dépile
  ses cadres, et CPython libère sous lui la mémoire qu'il lit. La lecture fait alors un SIGSEGV dans
  un thread qui bloque tous les signaux : le noyau tue le processus sans que le gestionnaire de
  faulthandler n'écrive rien. Reproduit sur un poste (CPython 3.12.3) :
  - la vraie machine, vidée une fois à 5 s : le worker meurt une fois sur six, la même trace qu'en CI ;
  - vidée toutes les 50 ms : il meurt trois fois sur trois en moins de 6 s ; sans vidage, elle passe ;
  - une récursion Python seule, vidée toutes les 50 ms, meurt en moins d'une demi-seconde (code 139),
    sans message, alors qu'un SIGSEGV du thread principal écrit « Fatal Python error » ;
  - un thread bloqué dans une attente survit à 10 s de vidages toutes les 1 ms : ses cadres ne bougent
    pas. Le vidage reste sûr là où il sert, un vrai blocage.

  **La correction** (poussée par Jonathan, l'App des sessions n'a pas le droit Workflows :
  `changes/CI12-workflow.md`). Le job Linux fait comme la porte (L6) : `pytest tests/ -n 4 --dist load
  --ignore=tests/unit/test_invariants.py`, puis l'étape « Azure's invariant machine (alone, after the
  rest) », qui lance ce fichier seul dans un processus, au même budget (500 sur un push, 200 sur une
  PR) et avec la même base. Elle tourne dès que l'étape d'avant a tourné, rouge ou verte ; jamais
  après un lint rouge, ni sur un run annulé. Ses 8 min avant la pile redeviennent celles d'un
  blocage : de 33 à 167 % de marge sur sa durée seule.
  - Écartés : un délai plus long dans les quatre processus (15 min laissaient 25 % de marge sur les
    12 min mesurées, et la pile d'un blocage arrivait 7 min avant la borne de 30 min) ; la machine
    découpée (cinq fois 100 séquences ne valent pas 500 pour Hypothesis, et la base, le harnais de
    mutation et la porte nomment le test entier).
  - Le job garde sa borne de 30 min. Estimé, à relire sur les premiers pushs : de 12 à 14 min pour le
    reste (les trois autres processus finissaient vers la 14e minute), puis de 3 à 6 pour la machine,
    soit les 17 à 19 min d'avant. Une machine bloquée écrit sa pile vers la 22e minute du job, avant
    la borne.
  - Ce qui ne change pas : le macOS (la machine y tient en 3 à 6 min), la porte (2 400 s pour une
    machine de 13 à 23 min), la nuit (aucun délai de pile).
- **La machine d'Azure, 30 à 34 % plus vite, sans rien tester de moins** (CI16, #1757, 05/12). Elle
  avait grossi depuis CI12 : sur `main`, son étape prenait de 319 à 514 s à 500 séquences, et elle est
  morte deux fois au vidage des 480 s. **Ce qui a été mesuré** (cProfile, graine 12345, 60 séquences,
  sur un poste) : 42 % du temps dans la lecture des flux du faux Azure (`open_flows`), dont chaque
  adresse et chaque préfixe reparsés par `ipaddress` (deux millions de fois), les règles d'un NSG
  retriées à chaque sonde, le même monde relu à chaque invariant ; 7 % dans PyYAML, la configuration de
  la machine reparsée à chacune de ses dix mille lectures. Le reste est surtout Glorfindel lui-même (ses
  fichiers d'état lus et relus) : il ne change pas.
  - **Ce qui change, côté test seulement** : le faux Azure garde ce qu'il a lu, chaque mémoire tenue
    par tout ce qu'elle lit (`_covers` par ses deux textes et `VNET_EXTRA` ; les règles triées d'un
    NSG le temps d'une lecture ; `open_flows` par le texte de la VM, de ses NIC, de leurs sous-réseaux
    et NSG, de toutes les NIC du monde, des sondes et de `VNET_EXTRA`, rien de gardé quand ce texte
    pourrait cacher une valeur) ; la configuration est toujours lue de son fichier, seul un texte déjà
    parsé ne l'est plus, chaque appelant recevant sa copie (`_ParsedOnce`).
  - Depuis CI17 (#1764), la clé d'`open_flows` n'admet que les types exacts `str`, `int`, `float`,
    `bool`, `NoneType`, les adresses et réseaux IPv4/IPv6 d'`ipaddress` et les conteneurs
    `dict`, `list`, `tuple`, `set`, `frozenset` dont toutes les clés et valeurs suivent cette
    même règle. Toute autre valeur fait relire les flux sans les mémoriser.
    Ses tests sont dans `tests/unit/test_fake_azure_flows.py`, jamais dans `test_invariants.py`,
    que la CI lance seul pour la machine (`test_workflows.py` le vérifie).
  - **La machine teste la même chose** : mêmes règles, invariants, stratégies, budgets et bases. À
    graine et budget égaux, elle tire les mêmes séquences à l'octet près (l'empreinte des choix de
    chaque cas et des règles tirées, graines 12345 et 777) et les mêmes compteurs ; elle prend les
    mêmes mutants, avant et après.
  - **Mesuré sur un poste**, 200 séquences, graine 12345 : de 87 à 90 s avant, de 59 à 63 s après
    (−30 %) ; 60 séquences : de 31 à 19 s. Projeté sur un runner à 500 : de 220 à 360 s au lieu de 319
    à 514. Le pire cas reste au-dessus de 5 min, à 2 min de la pile des 480 s : relever le délai de
    cette étape (`-o faulthandler_timeout`) est un geste de Jonathan sur le workflow.
- **La machine d'Azure dans un job à elle, requis** (CIJ1, #1923, décisions de Jonathan du 09/12 :
  « Separate invariant job », puis « Requis partout »). **Ce qui a été mesuré** : sur le push de `main`
  du commit de la 0.8.3 (run 48347556032), le job `lint + tests (py3.12)` a démarré vers 16:19:45, sa
  suite en quatre processus a pris 22:50, la machine n'a démarré qu'à 16:43:44 et la borne de 30 min l'a
  coupée à 16:49:45, après plus de 6 min (le même cas sous 3.11, plus tôt ce jour-là). Sur les six
  derniers pushs, le job prenait de 18 à 31 min : la suite a grossi, la machine après elle n'avait plus
  sa place.
  - **Ce qui change** (`.github/workflows/ci.yml`, par le patch `docs/patches/CIJ1-invariants-job.patch`
    que Jonathan a posé, puis retiré de l'arbre : l'App n'a pas le droit Workflows). L'étape de la machine quitte `lint + tests`
    pour un job `invariants`, nommé `invariants (py${{ matrix.python-version }})` : les mêmes événements
    (jamais la nuit, qui est à macOS et aux 10 000 séquences d'`invariants.yml`), le même runner, 3.11 et
    3.12, `fail-fast: false`, jamais `needs: test` (son verdict, quel que soit celui du reste, comme
    CI12 la lançait après une suite rouge). Il installe le verrou comme `lint + tests` (retenté, CI8),
    restaure la base de la nuit, et lance `pytest tests/unit/test_invariants.py -q -o
    faulthandler_timeout=480` au même budget (200 sur une PR, 500 sur un push) et avec la même base.
    **Pas de modèle de ChromaDB** : mesuré, la machine passe avec un `HOME` jetable sans
    `~/.cache/chroma`, sans rien télécharger (40 séquences, 17 s) ; `invariants.yml` n'en a pas non plus.
  - **Sa borne, 20 min** : l'installation, environ 2 min, puis la machine seule, de 3 à 6 min à 500
    séquences selon CI12, plus de 6 le 09/12 avant la coupe ; plus du double de marge, et un blocage écrit
    sa pile à 8 min, avant la borne.
  - **`lint + tests` garde son nom à l'octet et sa borne de 30 min** (la décision de Jonathan). **Sa
    marge, désormais** : le 09/12, la suite seule finissait vers la 24e minute du job ; il reste donc
    environ 6 min (20 %). À relire sur les premiers pushs : si la suite grossit encore, c'est la
    prochaine borne à revoir.
  - **Requis partout** : la règle de `main` (`docs/sessions.md`, « Les règles du dépôt »), le CD
    d'Imladris (`REQUIRED_CHECKS`, `infra/glorfindel-host/README.md`, « Le CD d'Imladris ») et la garde
    de nuit, qui somme les tests du job `invariants` avec ceux du `lint + tests` du même Python
    (`docs/sessions.md`, « La nuit »). **Le prix accepté** : le CD refuse, faute des deux checks, un
    retour arrière vers une release d'avant CIJ1 (la 0.8.3 et avant) ; le secours reste `make
    imladris-start REF=<tag>`.
  - **Les gestes de Jonathan, dans l'ordre** : (1) **fait** (le patch posé, puis retiré de l'arbre) : sur
    la branche de la PR, `git apply docs/patches/CIJ1-invariants-job.patch`, `git rm
    docs/patches/CIJ1-invariants-job.patch`, un commit, le push, puis la fusion dans l'interface, CI
    verte ; (2) **fait** (lu dans le ruleset « main » le 10/12) : **après la fusion**, ajouter
    `invariants (py3.11)` et `invariants (py3.12)` aux checks requis du ruleset « main » (avant, un
    check qu'aucun job ne produit ferait attendre chaque PR) ; (3) **fait** (le 10/12,
    `imladris-cd-check` vert) : **après que le CD a déployé la 0.8.4**, `make imladris-cd-install`
    depuis un checkout de `main` à jour, puis `make imladris-cd-check`.
- **Sur un poste, la suite en priorité basse** (NICE1, #620). Hors CI (`CI` absente ou
  vide), dès que pytest charge `tests/unit/conftest.py`, chaque processus qui collecte (le pytest seul,
  chaque worker de xdist, chaque run d'un mutant) se monte à `nice 10`, jamais plus bas que ce qu'il
  hérite. Ce conftest n'est pas initial (`testpaths = ["tests"]`) : il est chargé à la collecte. Le
  contrôleur de xdist, qui ne collecte pas, garde donc sa priorité, presque inactif ; un pytest lancé
  sur un chemin sous `tests/unit` (les passes de mutants) se baisse avant de démarrer ses workers, qui
  en héritent. La raison : le
  06/11, des sous-agents lançaient la suite côte à côte dans leurs worktrees, dont un `-n auto`
  (16 workers sur ce poste). La charge est montée à 70 pour 16 cœurs, et VS Code, affamé, a tué son
  hôte d'extensions sept fois dans la journée. Les onglets Claude Code décrochaient. En local,
  préférer `-n 4` à `-n auto`. La variable `PYTEST_XDIST_AUTO_NUM_WORKERS` fixe le nombre de workers de `-n auto` (pris tel quel, il peut dépasser le nombre de cœurs).
  Une CI ne lance qu'une suite : elle garde sa priorité.
- **Components en un seul job sur une PR** (L11). Le job « every component alone, then the compose
  profiles » fait, pour chaque composant de `scripts/component_check.py`, ses deux vérifications (ses
  modules importés seuls, ses tests seuls, les autres composants absents de son processus), chacune
  lancée quoi qu'ait dit la précédente (`!cancelled()`), puis les profils compose. Core, Annatar et
  Gothmog n'attendent que l'installation ; seul Glorfindel, qui lit le modèle de ChromaDB, attend aussi
  son téléchargement : un modèle qui ne vient pas ne saute pas les autres et ne cache pas leur rouge.
  Les actions du job sont épinglées par commit, celles de la porte (aucune action ajoutée). Cinq runners
  deviennent un par push de PR. Sur `main`, un job par composant et celui des profils, comme avant :
  ce sont leurs noms que le CD d'Imladris lit (« dits », jamais requis). Aucun check requis ne change de
  nom : les cinq de [sessions.md](sessions.md) restent ceux de `ci.yml` et d'Images, et ceux de
  Components n'en ont jamais été (`tests/unit/test_workflows.py`).
- **La porte** : 10 tranches (L5), plus de run non muté d'une machine dans une tranche (L3), ses tests en
  deux jobs (L6), un total qui n'attend plus macOS (L7) : « La porte de release », ci-dessous.
- **Le lundi** réduit aux mutants des machines et au jeu de contrôle, à 1 000 séquences (L13) : « La
  porte de release », « La mesure du lundi » (chaque nuit depuis NOC1).
- **Ce qui ne change pas** : la nuit à 10 000 séquences (Azure, AWS ; Linux, macOS), les deux versions
  de Python en PR, 200 séquences en PR, le budget de la porte (500 séquences, deux tours, chaque mutant de
  l'arbre).

## Ce que la CI retente (CI8, #566, 05/11)

Décision de Jonathan du 05/11. Aucun job n'est relancé seul : « Re-run failed jobs », c'est Jonathan
qui le fait (l'App des sessions n'a qu'*Actions* en lecture), et seulement une fois le run fini. Les
pannes vues venaient de l'infrastructure : un 504 au téléchargement d'un provider Terraform, une course
sur le modèle de ChromaDB (corrigée par CI6b), un macOS sans runner. Une seule retardait une release de
plus d'une heure.

**Une boucle de retry du dépôt**, sans action tierce : `bash scripts/retry.sh <commande> [argument…]`.
Elle lance la commande telle quelle (ses arguments intacts, ni `eval` ni shell entre les deux). Si la
commande échoue, elle attend 10 s et recommence, puis 30 s et une dernière fois : trois tentatives en
tout. Chaque tentative est dite dans le journal, et chaque échec en avertissement du run
(`::warning::`, visible dans son résumé) : un retry n'est jamais muet. Après le troisième échec, une
erreur, et le code de sortie de ce dernier échec. Un SIGINT ou un SIGTERM (un job annulé, sa borne)
arrête la boucle : la commande n'est jamais relancée, même si elle attrape le signal et sort avec 1
comme pip et Terraform (la boucle le piège, et sort avec 130 ou 143). Aucune valeur d'un `${{ }}` n'entre dans une étape retentée
(SEC4) : ce qui varie passe par `env:`.

**Ce qui est retenté** : la commande de téléchargement, seule, de chaque étape réseau.
- L'installation des verrous (`pip install --require-hashes -r requirements/…`) : `ci.yml` (Linux,
  macOS, l'audit), `release-gate.yml`, `mutants.yml`, `components.yml`, `invariants.yml`,
  `pip-audit.yml`. Pas l'installation locale qui suit (`--no-deps --no-build-isolation -e .`) : elle
  ne télécharge rien.
- Terraform depuis le dépôt apt de HashiCorp (`ci.yml`, la porte, le canari) : la clé (`curl`), puis
  `apt-get update` et `apt-get install`. La vérification de l'empreinte de la clé reste hors de la
  boucle, et un échec l'arrête toujours. `apt-get update` prend `-o APT::Update::Error-Mode=any` :
  par défaut, une erreur passagère sur un index n'est qu'un `W:` et la commande sort avec 0, le retry
  ne jouerait pas et `apt-get install` échouerait trois fois (« version not found »). L'option est
  celle de `apt-get update --error-on=any` (page de manuel d'apt-get, « Fail the update command if
  any error occured, even a transient one »), lue sur apt 2.8.3 d'Ubuntu 24.04. **Son effet sur le
  runner, vu le 11/11** : les miroirs d'Ubuntu ne se résolvaient plus (`security.ubuntu.com`, des
  heures durant), et `apt-get update` est sorti avec 100 — trois essais, chacun dit, puis l'échec du
  job, au lieu d'un `W:` et d'un `install` qui échoue plus loin.
  **La mise à jour ne lit plus que la source de HashiCorp** (CI11, #728) : `-o
  Dir::Etc::sourcelist=/etc/apt/sources.list.d/hashicorp.list -o Dir::Etc::sourceparts=- -o
  APT::Get::List-Cleanup=0` — le seul index dont l'installation a besoin. Pourquoi : ce 11/11, une
  panne des miroirs d'Ubuntu, sans rapport avec le code, faisait tomber le job ; l'image n'était pas
  en cause (main et le canari verts juste avant, sur la même), aucune n'est épinglée.
  `Error-Mode=any` tient toujours pour l'index de HashiCorp. Ceux d'Ubuntu ne sont pas rafraîchis
  (`List-Cleanup=0` : ni effacés non plus). Le paquet `terraform` dépend de `git`, que l'image des
  runners porte déjà : `apt-get install` n'a rien à tirer d'Ubuntu. Une image sans `git` le
  chercherait dans ces index-là, sans les avoir relus (non vu ; les workflows n'y changent rien).
- `terraform init` de chaque module, qui télécharge ses providers verrouillés, dans une étape à part
  (« Terraform init — … (the locked providers, retried) ») : le `test` et le `validate` qui suivent ne
  sont jamais retentés. Un paquet qui ne correspond pas au verrou échoue trois fois (environ 40 s de
  plus), puis le job est rouge.
- Le modèle de ChromaDB, dans une étape à part, avant les tests : `python scripts/chroma_model.py`,
  dans chaque job qui restaure son cache (`ci.yml`, les invariants, les tranches de mutants et le jeu de
  contrôle de la porte et du lundi, le job macOS de la porte, le job Glorfindel de Components). Il ne télécharge que si un fichier
  du modèle manque ; le cache restauré, rien ne part. Le harnais de mutation le trouve ensuite prêt
  (CI6b). Après trois échecs, le job est rouge : le réseau du runner est en panne. Le script et la
  préparation du harnais (`prepare_embedding_model`) prennent le même verrou que la suite (ci-dessous).
- **La suite elle-même ne télécharge le modèle que par un processus à la fois** (FLK1, #723), pour un
  run local sans cette étape : `pytest -n 4` avec un `HOME` jetable vide. Le 11/11, deux workers le
  téléchargeaient en même temps dans le même `~/.cache/chroma` (la vraie `CycleMemory` de
  `test_agent_nodes.py`, l'index du rapport de campagne dans `test_containment.py`). ChromaDB écrit
  l'archive en place et la supprime quand son SHA-256 ne correspond pas : l'un supprimait le fichier
  à moitié écrit de l'autre (`FileNotFoundError … onnx.tar.gz`), mesuré dès la première suite en
  `-n 4`. Désormais, dans chaque processus de la suite, la fixture de session `chroma_model`
  (`tests/unit/conftest.py`) appelle `lock_downloads` (`scripts/chroma_model.py`). Celle-ci enveloppe
  la vérification-puis-téléchargement de ChromaDB lui-même
  (`ONNXMiniLM_L6_V2._download_model_if_not_exists`) dans un verrou de fichier (`flock`,
  `~/.cache/chroma/onnx_models/.eregion-prepare.lock`), au moment où ChromaDB est importé.
  - **Paresseusement** : une session dont aucun test ne calcule d'embedding ne télécharge rien. C'est
    le cas des jobs sans le cache du modèle (le macOS de `ci.yml` et de la porte, les invariants) et
    d'un run local de quelques fichiers.
  - Le premier processus qui a besoin du modèle le télécharge ; les autres attendent le verrou, puis le
    trouvent là, par la vérification de ChromaDB.
  - Le verrou est réentrant dans un processus : le harnais ou le script de CI8 le tient, puis ChromaDB,
    enveloppé, le redemande sans s'attendre lui-même.
  - Un cache non inscriptible (un `~/.cache/chroma` encore à root, d'avant les images non-root :
    `make fix-state-ownership`) est dit, et ChromaDB continue sans verrou, comme avant ; sans
    `chromadb` (un composant sans les dépendances de Glorfindel, D1), rien à faire.
  - Un ChromaDB sans cette méthode (une montée de version) est dit en avertissement ;
    `tests/unit/test_chroma_model.py` vérifie que la version verrouillée l'a toujours.
- `syft` et `cosign`, binaires épinglés par leur sha256 (`publish.yml`) : l'empreinte est vérifiée à
  chaque tentative.

**Ce qui ne l'est jamais** : un test, la mutation, les invariants, `ruff`, la vérification d'une image
(`image_check.py`, `published_image.py verify`), l'avis des vulnérabilités (son échec est dit, jamais
rouge), le canari lui-même (`run.sh`), le push d'une image. Un test instable n'est jamais masqué : une
étape qui télécharge puis teste se coupe en deux, et seule la première partie est retentée.
`tests/unit/test_workflows.py` liste les étapes retentées, échoue si une étape qui mesure l'est, et
échoue aussi si un téléchargement connu ne l'est pas.

**Ce qui reste hors de la boucle** : les actions (`actions/setup-python`, `actions/cache`,
`docker/build-push-action`…). Une action ne s'enveloppe pas. La construction des images (`images.yml`,
`publish.yml`) tire ses images de base et ses paquets dans `docker/build-push-action` : elle n'est pas
retentée. Si elle devient une source de pannes, l'option est de remplacer l'action par un
`docker buildx build` dans une étape `run:`, enveloppée à son tour. `setup-python` prend Python dans le
cache d'outils du runner (3.11 et 3.12 y sont) : aucune panne vue.

---

## La CI des images (CI1, #267, 29/10)

Avant CI1, la CI ne construisait aucune image : compose était seulement rendu (`make
profiles-check`). L'image de Glorfindel n'était construite que sur Imladris, par le CD. Un Dockerfile ou
un verrou cassé n'apparaissait qu'à son préflight : la release était refusée, sans dégât, mais
brûlée. L'image des injecteurs n'était construite que sur le poste de l'opérateur (`make
orodruin-push`).

**Le workflow** `.github/workflows/images.yml` a deux jobs, `image (glorfindel)` et `image
(annatar)`. Il tourne sur chaque PR et chaque push sur `main`, sans filtre `paths` : c'est son
premier step qui décide (`python3 scripts/image_check.py touched`).
- Une PR dont le diff (son commit de fusion contre la base, renommages vus comme un retrait et un
  ajout) ne touche rien de ce qui entre dans une image saute la construction et passe au vert. Une
  PR de docs ou de tests seuls est dans ce cas.
- Ce qui entre dans une image est la liste `IMAGE_PATHS` du script : les Dockerfiles,
  `.dockerignore`, `requirements/`, `pyproject.toml`, la config d'exemple, `docker-compose.yml` (il
  dit où la config est montée), et les paquets et fichiers copiés (`glorfindel/`, `annatar/`,
  `gothmog/`, `eregion_core/`, `eregion_console/`, `analysis/`, `scripts/`,
  `technique_catalog.yaml`, `drills/`). `tests/unit/test_image_check.py` lit les `COPY` de chaque Dockerfile
  (lignes continuées jointes, casse ignorée) et échoue si un chemin copié manque à la liste.
- Un push sur `main` construit toujours, sans lire le diff. Un diff illisible construit aussi : la
  décision échoue fermée. De même (SEC7) : un HEAD qui n'est pas le commit de fusion de la PR
  (`HEAD^2` absent : le diff n'aurait pas de base), une file de fusion (`merge_group`, si elle est
  activée un jour), et une décision absente — les étapes ne sautent que sur un `false` explicite
  (`!= 'false'`), et `touched` sort en 1 dans la CI (`GITHUB_ACTIONS`) sans `GITHUB_OUTPUT`.

La CI des images ne rend pas compose : chaque profil est rendu par `make profiles-check`
(`components.yml`, `tests/unit/test_profiles.py`).

1. **La construction** : `docker/build-push-action`, épinglée par commit, comme
   `docker/setup-buildx-action`. Elle prend le Dockerfile de l'image, le dépôt pour contexte, aucun
   build-arg : l'UID/GID par défaut de l'image, rien n'est monté. Le cache de GitHub Actions a
   une portée par image. Il est lu partout et écrit seulement par les pushes sur `main` : une PR ne
   peut pas évincer le cache de `main`. L'image est chargée dans le docker du runner
   (`eregion-<image>:ci`), **jamais poussée** : aucun registre, aucune connexion, aucun secret,
   `contents: read`.
2. **Dans l'image**, `python3 scripts/image_check.py <image>`. Chaque vérification est un `docker run
   --rm --network none` qui ne prend rien de l'environnement de l'hôte : aucun secret, aucun réseau
   Azure. Elle lance une commande, jamais le `CMD` de l'image : rien ne démarre.
   - Glorfindel : `glorfindel --version` est la version de `pyproject.toml`. La watch, le bot et
     la console importent. Ce sont les mêmes imports que le préflight du CD (`eregion_cd.py`,
     étape 5). Un test lit chaque `docker run` de ce préflight et exige sa vérification ici ; le
     rendu de compose avec le `.env` d'Imladris est la seule exception, écrite. `glorfindel-config.yaml.example` passe la lecture stricte
     d'A3 : il est monté en lecture seule là où compose monte la config, puis ouvert avant d'être
     lu, car un fichier absent se lirait comme une config vide. Un appel d'outil passe par
     litellm, comme la décision le fait (`eregion_core/llm_call.py`), répondu par le mock de
     litellm : ni clé, ni modèle, ni réseau (DEP1). La carte des coûts locale est vérifiée par le
     message de litellm (« Failed to fetch remote model cost map », derrière un proxy fermé, dans
     `tests/unit/test_image_check.py`). Sous `--network none`, une version qui changerait ce texte
     coûterait une lenteur, jamais une fausse réussite. L'image ne tourne pas en root.
   - Annatar (l'image des injecteurs) : `annatar --version` est la version de `pyproject.toml`.
     Annatar et Gothmog importent. Ni Glorfindel, ni la console, ni leurs dépendances (la liste de
     D1, `scripts/component_check.py`) ne sont dans l'image. Le même appel d'outil par litellm
     (celui du planificateur). Elle ne tourne pas en root.

   Toutes les vérifications tournent, même après un échec : le journal dit tout ce qui ne va pas
   d'un coup. Le script sort en 0 si tout passe, en 1 sinon, en 2 si docker manque.

**En local, la même chose** : `make images-check` construit les deux images comme le job, sans le
cache de GitHub (`python3 scripts/image_check.py <image> --build`), puis les éprouve. Les tags
`eregion-glorfindel:ci` et `eregion-annatar:ci` ne touchent pas les images de `make build`
(`:latest`, à l'UID/GID de l'opérateur). `python3 scripts/image_check.py glorfindel --image <nom>`
éprouve une image déjà construite.

**Ce qu'il attrape** (démontré le 29/10 sur des copies cassées exprès, rien de poussé) :

| Copie cassée | Où le job échoue |
|---|---|
| `requirements/glorfindel.txt` : litellm épinglée à une version dont le verrou n'a pas les empreintes | la construction : pip refuse (« THESE PACKAGES DO NOT MATCH THE HASHES ») |
| `requirements/annatar.txt` : une dépendance (click) retirée du verrou | la construction : pip refuse (« all requirements must have their versions pinned ») |
| `annatar/Dockerfile` : un `COPY` d'un fichier qui n'existe pas | la construction (« not found ») |
| `glorfindel/Dockerfile` sans `COPY eregion_console/` : l'image se construit | la vérification : « la watch, le bot et la console importent », code 1 (`No module named 'eregion_console'`) |
| litellm 1.106.0 à la place de 1.100.4 (DEP1, mesuré le 29/10 dans un venv jetable, sans réseau) : `import litellm` passe | la vérification : « un appel d'outil par litellm », code 1 (`No module named 'mcp'`) |

**Durées mesurées** (29/10, poste de l'opérateur, WSL2, image de base déjà tirée, sans le cache de
GitHub) :

| | Glorfindel | Annatar |
|---|---|---|
| sans cache (`--no-cache`) | 72 s | 34 s |
| avec cache, rien de changé | 6 s | 6 s |
| avec cache, du code changé (`eregion_core/`) : la couche des dépendances reste | 8 s | 5 s |
| les vérifications dans l'image | 4 s | 2 s |

Sur un runner de GitHub, il faut ajouter le tirage de `python:3.12-slim`, le téléchargement depuis
PyPI et, sur `main`, l'écriture du cache (`mode=max`, la couche des dépendances de Glorfindel pèse
environ 1 Go). La durée réelle se lit au premier run sur la PR. Elle est bornée à 30 min par job.
Une PR qui ne touche aucune image ne coûte que le checkout et la décision : quelques secondes.

**Rendre le job requis** est la décision de Jonathan (protection de `main`). Les checks à exiger
sont `image (glorfindel)` et `image (annatar)`. Le workflow n'a pas de filtre `paths`, pour cette
raison : un workflow filtré ne tourne pas sur une PR qui ne touche aucun de ses chemins, et son check
requis y resterait « attendu », la fusion bloquée. Un job compagnon du même nom, qui passerait quand
les chemins ne sont pas touchés, serait fragile : sur une PR qui touche à la fois une image et autre
chose, les deux tourneraient, et le vert de l'un pourrait masquer le rouge de l'autre. Ici, un seul
job par image décide lui-même, dans son premier step, de construire ou de passer.

**Un run rouge est annoncé dans `#ci`** : « Images » est dans la liste `workflow_run` de
`notify.yml`. `tests/unit/test_workflows.py` exige que chaque workflow lancé par un push, une PR ou
la nuit y figure, sauf ses exceptions écrites (Notify lui-même, Roadmap, vert par conception).

**Et le CD d'Imladris** : il ne bloque une release que sur les sept checks requis de `main` et sur
`publish (glorfindel)`, l'image qu'il tire (H1c, #518, décision de Jonathan du 04/11 ; les deux
`invariants (py…)` depuis CIJ1, #1923, le 09/12). `image
(glorfindel)` et `image (annatar)` en sont : un job `image` rouge sur `main` fait donc refuser la
release, avant même son préflight. Un autre check rouge ou annulé (macOS sans runner, un composant,
les profils compose) est dit dans `#deploy`, en orange, sans retenir Imladris ; en cours, il ne retarde
rien (`infra/glorfindel-host/README.md`, « Le CD d'Imladris », point 2). La liste est une constante de
l'agent installé, `REQUIRED_CHECKS`, égale à celle de `docs/sessions.md` (« Les règles du dépôt »)
par un test : un check requis ajouté ou retiré demande les deux, puis `make
imladris-cd-install` (pour CIJ1 : après le déploiement de la 0.8.4 par le CD, jamais avant ; une release
d'avant CIJ1 n'a pas les deux `invariants (py…)` et serait refusée, retour arrière compris : le secours
est `make imladris-start REF=<tag>`). L'étape 2 de #267, décidée par Jonathan le 29/10 : la section suivante.

## Les images publiées (CI3, #267, 29/10)

Avant CI3, Imladris construisait l'image de Glorfindel de chaque release (son CD, `deploy.sh
--build-only`), et l'image des injecteurs se construisait sur le poste de l'opérateur (`make
orodruin-push`). Rien ne liait l'image qui tourne à ce que la CI avait éprouvé, ni à un commit
signé (contre-audit : P-02, ni SBOM ni signature ; V-22, des tags non signés).

**Ce qui est publié.** La tête de chaque push sur `main` (le commit de fusion d'une PR, en squash) a ses deux images, `ghcr.io/grootcyber/eregion-glorfindel`
et `ghcr.io/grootcyber/eregion-annatar`, étiquetées `sha-<commit complet>`, par
`.github/workflows/publish.yml` (jobs `publish (glorfindel)`, `publish (annatar)`) :
1. construites comme dans `images.yml` (CI1), plus ce que les hôtes demandent : l'utilisateur de
   Imladris et d'Orodruin (UID/GID 1000, le premier utilisateur d'une VM Ubuntu d'Azure), et les
   étiquettes `org.opencontainers.image.version` (`v` + la version de `pyproject.toml`, que dit
   `glorfindel --version`) et `.revision` (le commit) ;
2. éprouvées dans l'image (`scripts/image_check.py`, les vérifications de CI1) **avant** d'être
   poussées : une image qui échoue n'atteint jamais le registre ;
3. poussées (`scripts/published_image.py pushed` : le digest est celui que docker a enregistré
   pour ce dépôt, celui de l'image éprouvée) ;
4. **attestées** : une provenance SLSA v1 (`actions/attest-build-provenance`) et un SBOM SPDX
   (syft, installé par `published_image.py install-syft` depuis son archive épinglée par son sha256 —
   jamais téléchargé à la volée par une action, SEC14 R-14 —, puis `actions/attest-sbom`), toutes
   deux poussées dans le registre à côté
   de l'image et gardées dans le magasin d'attestations de GitHub ;
5. **signées sans clé** : `cosign sign`, un certificat de sigstore délivré sur le jeton OIDC de
   GitHub (aucune clé de longue durée, aucun secret) ;
6. **vérifiées comme Imladris les vérifie** (`published_image.py verify`, le même cosign épinglé) ;
7. lues sans jeton, ou un avertissement : un paquet encore privé est dit dans le run.

Ce workflow est le seul qui peut écrire un paquet, demander un jeton OIDC ou écrire une
attestation (`packages`, `id-token`, `attestations: write`, au niveau du job), et il ne tourne que
sur un push sur `main` de ce dépôt : jamais sur une PR, celle d'un fork comprise
(`tests/unit/test_workflows.py`). Ses actions sont épinglées par commit. Un run rouge est annoncé dans
`#ci` (`notify.yml`).

**Quand : à chaque push sur `main`, pas à la release.** Le brouillon d'une release vise un commit
de `main` (`make release-draft`, le sha d'`origin/main`), et le CD d'Imladris la déploie dès que
Jonathan la publie. Publier à la release (un workflow sur l'événement `release`) laisserait Imladris
chercher une image qui n'existe pas encore ; publier sur la PR de version seule manquerait un
brouillon posé sur un commit plus récent. Le dépôt fusionne en squash : chaque commit de `main` est la tête
d'un push, et l'image de n'importe quelle release
existe déjà, attestée, quand elle est publiée : le job `publish (glorfindel)` est un check du commit,
que le CD attend comme la CI principale (absent une heure : refus). Le coût : deux constructions de
plus par fusion (le cache de `images.yml` est relu, la couche des dépendances reste), le stockage
public de GHCR est gratuit.

**Le digest, retrouvé sans faire confiance au tag.** Le tag `sha-<commit>` peut être déplacé par
quiconque peut écrire le paquet : il n'est qu'une indication. Le lecteur (`published_image.py`) :
- lit le manifeste du tag sur l'API du registre, **sans jeton** (le jeton anonyme de GHCR, pour un
  paquet public), et prend pour digest le sha256 des octets lus (l'en-tête du registre doit dire le
  même) ;
- exige de cosign (v3.1.3, son sha256 épinglé, vérifié avant chaque usage, borné à 3 min) la
  **signature** (de type `cosign/sign/v1` : cosign v3 prend aussi une attestation pour une signature,
  mesuré le 29/10) et la **provenance** de ce digest, chacune par un certificat dont l'identité est le workflow de
  publication de ce dépôt, sur `refs/heads/main`, déclenché par un push, **à ce commit**
  (`--certificate-identity`, `--certificate-oidc-issuer`, `--certificate-github-workflow-repository`,
  `-ref`, `-trigger`, `-sha`) ;
- relit la provenance vérifiée : son sujet est cette image et ce digest, son workflow, son dépôt,
  sa référence, son événement, son commit source sont ceux demandés, sur un runner de GitHub ;
- tire l'image **par son digest** (docker vérifie les octets), l'étiquette sous son nom local, et
  lit ses étiquettes : le commit, et la version.

Une image non signée, signée par un autre workflow, un autre dépôt, une autre branche ou pour un
autre commit, sans provenance, ou dont la provenance dit autre chose : refusée. Un paquet privé ou
absent aussi : GHCR refuse alors le jeton anonyme lui-même (403, mesuré par la relecture). Ce que dit
cosign est classé : une signature ou une attestation absente ou contraire (« no signatures found »,
« no matching … », « failed to verify certificate identity », « expected … ») est un refus ; le reste
— le réseau, le miroir TUF de sigstore, un délai — ne prouve rien : le CD attend, une heure au plus
(12 passages), puis refuse en le disant. `docker pull` et cosign sont bornés à 10 min. Mesuré le 29/10 avec
cosign v3.1.3, sans aucun jeton, sur des images publiques de GHCR : une provenance
d'`actions/attest-build-provenance` vérifiée avec ces six options, un autre commit et un autre
workflow refusés (« expected GithubWorkflowSHA… », « expected SAN value… »). La vérification ne
contacte que le registre (`ghcr.io`, ses blobs sur `pkg-containers.githubusercontent.com`) et la
racine de confiance de sigstore (`tuf-repo-cdn.sigstore.dev`), **à chaque vérification** : cosign
met à jour sa racine depuis ce miroir et sort en erreur s'il ne le joint pas, même avec
`~/.sigstore/root` rempli (mesuré par la relecture) ; le journal de transparence, lui, est vérifié
hors ligne, dans le paquet de la signature.

**Vérifier à la main** (sur un poste, sans jeton) :

```bash
python3 scripts/published_image.py install-cosign              # ~/.eregion/cosign/cosign-v3.1.3, sha256 vérifié
python3 scripts/published_image.py verify glorfindel --commit "$(git rev-parse v0.4.6^{commit})"
# → ✓ ghcr.io/grootcyber/eregion-glorfindel@sha256:… : signée et attestée par .github/workflows/publish.yml sur main, au commit …
gh attestation verify oci://ghcr.io/grootcyber/eregion-glorfindel@sha256:<digest> --repo grootcyber/eregion \
  --signer-workflow grootcyber/eregion/.github/workflows/publish.yml   # gh ≥ 2.49, connecté (non mesuré ici : le gh du poste, 2.45, n'a pas `attestation`)
gh attestation verify oci://ghcr.io/grootcyber/eregion-glorfindel@sha256:<digest> --repo grootcyber/eregion \
  --predicate-type https://spdx.dev/Document/v2.3                    # le SBOM
```

**Imladris** tire l'image de chaque release par son digest et la vérifie avant de la préflighter : son CD
ne construit plus (`infra/glorfindel-host/README.md`, « Le CD d'Imladris »). **Orodruin** reçoit l'image
d'Annatar publiée, vérifiée sur le poste : `make orodruin-push [REF=<tag|commit>] [ROLLBACK=1]` (sans `REF`,
la plus haute release dont l'image publiée est vérifiée, SEC-C ; jamais sous le plancher : plus bas, « Le
plancher d'Orodruin »), sa sortie restant fermée (`docs/design/orodruin-contract.md`, « L'image des
injecteurs »). **Depuis OI1 (#488)**, le docker du poste n'y prend plus part : l'archive est construite
à partir des blobs du registre, sous le digest prouvé (`published_image.py archive`, chaque blob
vérifié par son sha256 et sa taille avant d'y entrer ; ~630 Mo dans un répertoire temporaire, `TMPDIR`),
chargée par SSH, puis relue sur Orodruin (`docker image inspect`) : son identifiant, ses couches, son
utilisateur, son commit. Sous Docker Desktop, `docker save` d'une image tirée la rendait sans
configuration ni couches (mesuré le 03/11). Un `eregion-annatar:incoming` laissé par un envoi qui a
échoué est retiré au suivant. **Depuis OI2 (#490)**, l'image relue démarre une fois avant son tag :
un run de contrôle qui ne lance que `true`, sans réseau, sans tirer, sans montage ni `orodruin.env`,
durci comme les injecteurs (`ORO_HARDEN`), sans healthcheck, borné à 120 s (`ORO_CHECK_TIMEOUT=<s>`
sur la ligne de commande : des chiffres, au moins 1, sans zéro en tête ; sinon rien n'est envoyé).
Il prouve les couches présentes et dépaquetées, ce que `docker image inspect` ne dit pas au magasin
containerd. S'il échoue : « ✗ l'image vérifiée ne démarre pas sur Orodruin (run de contrôle sans
réseau : <cause>) », l'image est retirée, `eregion-annatar:orodruin` n'a pas changé et
`~/.eregion-image` reste absent ; la cause suit les mots de docker. Pourquoi il reste dans le contrat :
`docs/design/orodruin-contract.md`, « L'image des injecteurs ». Mesurer, avec Jonathan : `make
orodruin-push REF=<le commit de main>` (la sortie dit « ✓ archive… », puis rien d'autre du run de
contrôle quand il réussit ; sur Orodruin, `docker ps -a --filter name=eregion-annatar-check` est vide
après), puis `make orodruin-check`. `make orodruin-push-dev` garde l'ancien chemin, l'image construite sur le poste,
**non vérifiée**, pour essayer une branche : `~/.eregion-image` sur Orodruin le dit (`dev <commit>`).

**Orodruin à jour au démarrage (OI3, #522).** Imladris se met à jour seul ; Orodruin, éteint la plupart du
temps, se met à jour à son démarrage : **après une publication, `make orodruin-start` suffit**. La VM
démarrée et répondant en SSH (2 min au plus), `orodruin-update` vérifie sa clé d'hôte
(`orodruin-known`) et lit l'image en service par elle, en lecture seule : docker qui répond, le tag
`eregion-annatar:orodruin` et le commit de son étiquette, `~/.eregion-image`. `published_image.py
age` la compare sur le poste à la dernière release : le plus haut tag `v*` par ordre de version, puis
par commit dans l'histoire de git (`merge-base --is-ancestor`), jamais deux chaînes. Plus ancienne,
absente ou illisible (un marqueur vérifié dont le tag dit un autre commit compris) : il le dit, puis
lance `make orodruin-push REF=<la release>`, tel qu'il est (vérification, archive, relecture, run de
contrôle d'OI2, tag, migration). Égale : rien, en une ligne. Plus récente (un commit de `main` poussé
à la main), `dev` ou hors de l'histoire de la release : gardée, jamais remplacée sans qu'on le
demande, et la commande pour revenir à la release est dite. Sur la moindre erreur (docker qui ne
répond pas compris : jamais pris pour une image absente) : un code non nul, la cause dite, rien
d'armé, la VM démarrée (c'est dit). `NO_UPDATE=1` démarre sans rien lire ; `REF=<tag|commit>` vise
une autre release ; tous deux sur la ligne de commande, validés avant `az vm start`, jamais
développés par make (venus de l'environnement, refusés) ; avant lui aussi, `ORO_SSH_FINGERPRINT`
(sauf `NO_UPDATE=1`) et `ORO_CHECK_TIMEOUT`. `make -n orodruin-start` ne lance rien. `make
orodruin-update [REF=…]` : la même mise à jour, la VM déjà démarrée. `make orodruin-check` dit, avant
le verdict, « image vX (commit), latest release vY (commit) », et, plus ancienne, absente ou
illisible, « image plus ancienne (absente, illisible) : make orodruin-start ou make orodruin-push
REF=vY » : un avertissement, son code reste celui du contrat. Tests : `tests/unit/test_published_image.py`
(section OI3 : un vrai dépôt git jetable, v0.5.9 et v0.5.10, sur les faux d'OI1 et d'OI2),
`tests/unit/test_host_ssh.py` (le SSH de la mise à jour) ; mutants M3630–M3639, M3685–M3693
(`scripts/mutants/OI3.py`).

**Le plancher d'Orodruin (SEC-C, #635 ; audit du 06/11, V-24).** `make orodruin-push` et `make
orodruin-update` refusent une release plus ancienne que la plus haute déjà poussée et vérifiée — l'image
en service sur Orodruin (`~/.eregion-image`, lu d'abord) et la mémoire du poste,
`~/.eregion/orodruin_floor.json` (`EREGION_ORODRUIN_FLOOR` : un autre chemin), relevée à chaque poussée
réussie, jamais baissée —, sauf `ROLLBACK=1` avec `REF`, sur la ligne de commande, dit dans la sortie.
Sans `REF`, la plus haute release dont l'image publiée est vérifiée : une plus haute sans image signée est
écartée et dite. Le détail : `infra/orodruin/README.md`, « Le plancher, le retour arrière ». Tests :
`tests/unit/test_published_image.py` (section SEC-C) ; mutants M5454–M5460 (`scripts/mutants/SEC-C.py`).

**Après le renommage du compte (REN1, 03/11).** Les images ont suivi le compte : le nouvel espace répond, l'ancien rend 403, sans redirection (mesuré). Celles d'avant (la v0.5.2 et avant) sont signées par l'ancien nom du dépôt, que `published_image.py` ne reconnaît plus : un retour arrière vers elles est refusé, sur Imladris comme sur Orodruin. **Imladris** : l'ordre dans `infra/glorfindel-host/README.md`, « REN1 change l'agent » (`cd-install`, la 0.5.3 publiée, `cd-check`, `cd-enable`). **Orodruin** : `make orodruin-push REF=<sha de la fusion de REN1>`, puis `make orodruin-check` ; sans `REF` (le dernier tag), seulement à partir de la 0.5.3.

**L'image publique** : le dépôt l'est, l'image n'a aucun secret (elle n'a que le code et ses
dépendances verrouillées ; les secrets sont dans `host.env` et `orodruin.env`, montés ou passés au
démarrage). La rendre publique ne montre rien de plus que le dépôt et ses verrous ; elle permet à
Imladris et à n'importe qui de la tirer et de la vérifier sans jeton. Un paquet neuf de GHCR est privé par
défaut (à vérifier au premier run) : Jonathan le passe en public une fois, dans les réglages de
chaque paquet (« Change visibility »).

**L'image de base, épinglée par son digest** (SEC14, P-02). Les deux Dockerfile partent de
`python:3.12-slim@sha256:…` : le tag dit la version, le digest (l'index multi-architecture lu sur
Docker Hub) ce qui est construit — un tag déplacé ne change plus l'image. Ses mises à jour de sécurité
viennent par une montée, dans une PR : `docker buildx imagetools inspect python:3.12-slim` (ligne
`Digest:`), le même digest dans `annatar/Dockerfile` et `glorfindel/Dockerfile`
(`tests/unit/test_published_image.py` exige les deux identiques).

**Rafraîchie à chaque release** (SEC-G, #848 ; audit du 13/11, P-06 : le digest épinglé, que rien ne
rafraîchissait). Deux pièces :
- **Dependabot propose la montée** chaque lundi (`.github/dependabot.yml`) : le digest de
  `python:3.12-slim` des deux Dockerfile, en une seule PR (le groupe `base-image`), jamais une autre
  version de Python (une montée mineure ou majeure se décide, elle ne se propose pas). Elle passe la CI
  et la relecture comme une autre, et fusionne avant la PR de version ;
- **la porte de release la vérifie** : son job « image CVEs » construit les deux images depuis l'arbre
  qu'elle mesure et les passe à grype (`scripts/image_cves.py`, grype `v0.121.1` épinglé par le sha256
  de son archive, sa base de vulnérabilités tirée dans un pas à part, relancé, jamais pendant
  l'examen). Une vulnérabilité **High ou Critical, corrigée en amont** (une version corrigée publiée),
  dans un **paquet du système** (deb, rpm, apk) rend la porte rouge, nommée dans le résumé du run ; une
  vulnérabilité sans correctif, moins grave, ou d'un paquet Python (l'affaire de `pip-audit`) est
  comptée, jamais un refus. Un rapport qui ne voit aucune distribution ne passe pas : il ne prouve rien ;
  une sévérité d'un autre mot que Negligible, Low, Medium, High, Critical ou Unknown (comparés sans tenir
  compte de la casse) non plus. **Limite** : une CVE que Debian note « Unknown » ou « Negligible » ne refuse
  pas l'image, même corrigée en amont — la porte suit la note de la distribution.
  La lecture de chaque correspondance (`image_cves.readings` : sévérité valide, correctif publié,
  « High ou Critical corrigée ») sert aussi au scan de la chaîne Stratus (SBM1, ci-dessus), sans copie ;
  la règle de la porte reste celle-ci.
  Rouge : fusionner la PR de Dependabot (ou faire la montée à la main, ci-dessus), puis relancer la
  porte. **Ce job vient avec le patch de `release-gate.yml`, que Jonathan pousse** (l'App n'a pas le
  droit *Workflows*) : d'ici là, `python3 scripts/image_cves.py scan <image> --grype <chemin>` se lance
  à la main sur une image construite.

**Pourquoi pas un `apt-get upgrade` dans les Dockerfile** : l'image ne serait plus ce que dit son digest,
mais ce que les miroirs de Debian servaient le jour de sa construction. Deux constructions du même commit
pourraient différer (l'image de la porte et celle que `publish.yml` signe, le même jour ou non), et
l'image signée ne se reconstruirait plus à l'identique. Le prix de la reproductibilité est trop haut pour
une montée que Dependabot propose chaque semaine et que la porte exige.

**Les exceptions, écrites et datées.** Quand la porte refuse une image pour un paquet que Debian a corrigé
mais qu'aucun digest de `python:3.12-slim` ne porte encore, la décision se prend une fois, par Jonathan :
une couche juste après le `FROM`, sous root, installe ce paquet **à sa version corrigée exacte**, depuis
une source que l'image de base lit déjà, identique à l'octet dans les deux Dockerfile, commentée (la
décision et sa date, les CVE, la version de la base et la version corrigée, sa source, quand la retirer).
**Une seule couche pour toutes les exceptions en vigueur** : une nouvelle exception y ajoute ses paquets,
chacun nommé à sa version, et son commentaire à côté des autres ; jamais un deuxième `RUN apt-get`.
Jamais un `apt-get upgrade`, jamais une version libre. Le prix est connu : deux constructions du même
commit tirent le même paquet tant que Debian sert cette version ; si Debian la remplace, `apt-get` ne la
trouve plus et la construction casse bruyamment — c'est voulu, la décision se reprend, aucune autre
version n'entre sans qu'on la voie. **La porte, elle, ne change pas** : `scripts/image_cves.py` et
`release-gate.yml` restent stricts, aucune dérogation n'y entre ; c'est l'image qui porte le correctif.
L'en-tête des deux Dockerfile nomme les exceptions écrites (s'il n'en reste qu'une, il la dit seule).
Les deux premières : `zlib1g` (ZLIB1, #962, décision du 20/11 : CVE-2026-85091, corrigé en
`1:1.3.dfsg+really1.3.1-1+deb13u1` par DSA-6613-1) et `libc6` et `libc-bin` (LIBC1, #1098, décision du
23/11 : CVE-2026-19499 et CVE-2026-5435, corrigés en `2.41-12+deb13u5` par la mise à jour de point 13.8).
**Les couches de ZLIB1 et de LIBC1 sont parties avec cette montée** (OSSL1, 06/12) : l'image de base en
Debian 13.8 porte leurs correctifs, mesuré (`libc6` et `libc-bin` en `2.41-12+deb13u5`, `zlib1g` en
`+deb13u1`).

**Les exceptions d'aujourd'hui : OSSL1, LIBC2 et SHD1**, dans cet ordre, dans la même couche ; l'en-tête
des deux Dockerfile les nomme toutes les trois.

**OSSL1 : `openssl`, `libssl3t64` et `openssl-provider-legacy`** (#1784 ; décision de Jonathan du 06/12).
La porte de la 0.8.0 refusait les deux images (debian 13.7) : les trois
paquets en `3.5.7-1~deb13u3`, sept CVE High (CVE-2026-84786, CVE-2026-95691, CVE-2026-95692,
CVE-2026-107494, CVE-2026-107496, CVE-2026-121482, CVE-2026-124709 ; CVE-2026-95691 ne touche pas
`openssl-provider-legacy`), corrigées en `3.5.10-1~deb13u1`. La montée de la base vers le digest du 06/12
(`sha256:5b5fe805…`, Debian 13.8, Python 3.12.16) apporte `3.5.9-1~deb13u1`, toujours vulnérable : mesuré
sur cette base (`apt-get update && apt-cache policy openssl libssl3t64 openssl-provider-legacy`),
`3.5.10-1~deb13u1` vient de **trixie-security**, et `scripts/image_cves.py scan` sur la base seule voit
ces sept CVE, rien d'autre. Les deux Dockerfile installent donc ces trois paquets, **nommés tous les
trois, à cette version exacte**, dans la couche d'exception, juste après le `FROM`. Mesuré sur les
deux images construites le 06/12 : `openssl`, `libssl3t64` et `openssl-provider-legacy` en
`3.5.10-1~deb13u1`, `libc6` et `libc-bin` en `2.41-12+deb13u5`, `zlib1g` en `+deb13u1`, sans couche de
ZLIB1 ni de LIBC1, et `scripts/image_cves.py scan` ne voit plus aucune vulnérabilité High ou Critical
corrigée en amont dans les paquets du système (la base de grype du 06/12). **Le retrait** : quand Dependabot
propose un digest dont les trois paquets sont en `3.5.10-1~deb13u1` ou plus récents
(`docker run --rm --entrypoint dpkg-query python:3.12-slim@sha256:<digest> -W openssl libssl3t64 openssl-provider-legacy`),
retirer ces trois paquets de la couche dans la même PR, avec le commentaire d'OSSL1, et son nom de l'en-tête
des deux Dockerfile (« no apt-get upgrade here » reste la règle).

**LIBC2 : `libc6` et `libc-bin`** (#1918 ; décision de Jonathan du 09/12). La porte de la 0.8.3 (PR de
version #1917) refusait les deux images (Debian 13.8) : les deux paquets en `2.41-12+deb13u5`, deux CVE
High (CVE-2026-84243 et CVE-2026-136270), corrigées en `2.41-12+deb13u6` ; rien d'autre (les autres
correspondances : sans correctif, moins graves ou hors des paquets du système). Le 09/12, Docker Hub sert
toujours le digest du 06/12 (`docker buildx imagetools inspect python:3.12-slim`) : pas de montée de base
possible. Mesuré sur cette base (`apt-get update && apt-cache policy libc6 libc-bin`) : `2.41-12+deb13u6`
vient de **trixie-security** ; `apt-get install --dry-run` des cinq paquets à leur version ne tire aucun
autre paquet (cinq montés, aucun nouveau, aucun retiré) : aucun frère de la glibc à suivre (`libc6-dev`,
`libc-dev-bin`, `locales`, `libc-l10n` ne sont pas dans l'image). Les deux Dockerfile ajoutent donc ces
deux paquets, **nommés à `2.41-12+deb13u6` exactement**, à la même couche, après ceux d'OSSL1. Mesuré sur
les deux images construites le 09/12 : `libc6` et `libc-bin` en `2.41-12+deb13u6`, `openssl`, `libssl3t64`
et `openssl-provider-legacy` en `3.5.10-1~deb13u1`, `zlib1g` en `+deb13u1` ; `scripts/image_cves.py scan`
(la base de grype du 09/12) n'y voit aucune vulnérabilité High ou Critical corrigée en amont dans les
paquets du système, quand la base seule montre les deux de la glibc et celles d'OpenSSL. **Le
retrait** : quand Dependabot propose un digest dont `libc6` et `libc-bin` sont en `2.41-12+deb13u6` ou plus
récents (`docker run --rm --entrypoint dpkg-query python:3.12-slim@sha256:<digest> -W libc6 libc-bin`),
retirer `libc6` et `libc-bin` de la couche dans la même PR, avec le commentaire de LIBC2, et son nom de
l'en-tête ; la couche part avec sa dernière exception.

**SHD1 : `passwd` et `login.defs`** (#2019 ; décision de Jonathan du 16/12). La porte de la 0.8.7 (PR de
version #2015) refusait les deux images (Debian 13.8) : les deux paquets, du paquet source shadow, en
`1:4.17.4-2`, une CVE High (CVE-2026-150246), corrigée en `1:4.17.5-0+deb13u1` (l'époque `1:` comprise) ;
rien d'autre. Le 16/12, Docker Hub sert toujours le digest du 06/12
(`docker buildx imagetools inspect python:3.12-slim`) : pas de montée de base possible. Mesuré sur cette
base (`apt-get update && apt-cache policy passwd login.defs`) : `1:4.17.5-0+deb13u1` vient de
**trixie-security** ; `apt-get install --dry-run` des sept paquets à leur version ne tire aucun autre
paquet (sept montés, aucun nouveau, aucun retiré). `login` (`1:4.16.0-2+really2.41.5-0+deb13u1`) vient d'un autre paquet source et n'est pas
signalé : il reste celui de la base. Les deux Dockerfile ajoutent donc ces deux paquets, **nommés à
`1:4.17.5-0+deb13u1` exactement**, à la même couche, après ceux de LIBC2. Mesuré sur les deux images
construites le 16/12 : `passwd` et `login.defs` en `1:4.17.5-0+deb13u1`, `libc6` et `libc-bin` en
`2.41-12+deb13u6`, `openssl`, `libssl3t64` et `openssl-provider-legacy` en `3.5.10-1~deb13u1`, `zlib1g` en
`+deb13u1` ; `scripts/image_cves.py scan` (la base de grype du 16/12) n'y voit aucune vulnérabilité High
ou Critical corrigée en amont dans les paquets du système, quand la base seule montre celle de shadow,
les deux de la glibc et celles d'OpenSSL. **Le retrait** : quand Dependabot propose un digest dont
`passwd` et `login.defs` sont en `1:4.17.5-0+deb13u1` ou plus récents
(`docker run --rm --entrypoint dpkg-query python:3.12-slim@sha256:<digest> -W passwd login.defs`),
retirer `passwd` et `login.defs` de la couche dans la même PR, avec le commentaire de SHD1, et son nom de
l'en-tête ; la couche part avec sa dernière exception.

Tests : `tests/unit/test_image_cves.py` (la même couche à l'octet, chaque paquet de chaque exception à sa
version exacte, une seule couche juste après le `FROM` et avant tout `USER`, aucun `apt-get install` sans
version, les exceptions écrites et rien d'autre installé, la raison, la date et le retrait de chacune dits,
l'en-tête qui les nomme) ; avec `EREGION_EXCEPTION_IMAGES=<image>,<image>`, la suite lit les versions dans
des images déjà construites sur le poste (sautée sinon, jamais en CI ; elle remplace
`EREGION_OSSL1_IMAGES`). Mutants M1853–M1857 (`scripts/mutants/OSSL1.py`), M7393–M7399
(`scripts/mutants/LIBC2.py`) et M7683–M7689 (`scripts/mutants/SHD1.py`) ; ceux de ZLIB1 qui tiennent les
règles de toute exception (version libre, `apt-get upgrade`, après `USER`, paquets recommandés, en-tête
muet) portent sur la couche écrite (`scripts/mutants/ZLIB1.py`).

Tests : `tests/unit/test_published_image.py` (un faux registre, un faux cosign qui répond comme
cosign v3.1.3, un faux docker), `tests/unit/test_host_cd.py` (le CD de bout en bout),
`tests/unit/test_workflows.py`. Mutants M1650–M1669.

### Les avis de vulnérabilité des verrous (CI2)

CI2 (#268) surveille les trois verrous. Les constats du contre-audit étaient P-03 (aucun scanner) et N-16 (un
rafraîchissement du verrou sans contrôle).

- **Le workflow** `.github/workflows/pip-audit.yml` tourne chaque mardi et à la demande
  (`workflow_dispatch`). Il passe `pip-audit` sur `requirements/dev.txt`, `glorfindel.txt` et
  `annatar.txt`, et sur `audit.txt`, le verrou de pip-audit lui-même : il tourne dans un job qui
  écrit des issues. Chaque verrou est lu tel quel : `--require-hashes --disable-pip`. Rien n'est
  résolu : les versions sont celles du verrou, et seul le service des avis (pypi.org) est
  interrogé. Les marqueurs sont évalués pour le Python du runner, épinglé (`ubuntu-24.04` :
  Python 3.12, Linux, celui de l'image) pour que ce qui est lu ne dérive pas sans bruit. Une
  broche propre à 3.11 (numpy) n'est donc pas lue (#298).
- **Sur chaque push et chaque PR aussi** (SEC14, P-03) : le job `audit` de `ci.yml`
  (« dependency advisories ») lit les mêmes verrous, en lecture seule — aucune issue, aucun secret.
  Sur une PR, il n'est rouge que pour un avis qui a une version corrigée et que personne n'a
  accepté (la montée est due) ; sans correctif, ou accepté, il le dit (`::warning::`, `::notice::`)
  et reste vert ; un audit en échec est dit, jamais rouge (le passage hebdomadaire l'est). **Jamais
  rouge sur un push** : ses deux étapes, l'installation de pip-audit (PyPI qui ne répond pas) et
  l'audit, continuent en erreur (`continue-on-error` sur les étapes, pas sur le job), le check-run
  reste vert. Un avis publié en amont ne doit pas retenir une release qui tourne avec la même
  dépendance — le passage hebdomadaire le dit, par son issue. Depuis H1c, ce check n'est pas de
  ceux qui bloquent le CD d'Imladris : rouge, il serait dit dans `#deploy`, sans retenir la release.
- **pip-audit a son propre verrou**, `requirements/audit.txt` (issu de `requirements/audit.in`,
  version épinglée), avec empreintes. Il s'installe dans un venv à part, jamais dans l'image ni
  dans `dev.txt`. Le workflow utilise le Python du runner, sans action tierce. Son seul secret est
  le jeton du dépôt, avec les droits `contents: read` et `issues: write`.
- **Une issue par avis**, label `security` (`scripts/pip_audit_issues.py`). Elle donne le paquet,
  la version de chaque verrou touché, les versions corrigées, et les identifiants (GHSA, CVE,
  PYSEC) avec leurs liens.
  - **Le même avis ne donne jamais deux issues.** Le corps de l'issue garde une clé : le paquet,
    tous les identifiants vus, les verrous. Une issue ouverte par le workflow
    (`github-actions[bot]`) dont la clé nomme le paquet et partage un identifiant est celle de
    cet avis, ouverte ou fermée, quels que soient son titre et ses labels. Toutes les pages sont
    lues ; une PR ne compte pas. Les doublons de pip-audit et un même avis dans plusieurs verrous
    sont fusionnés.
  - **Seules les issues du workflow sont lues.** N'importe qui peut ouvrir une issue qui porte
    une clé. Celle d'un autre auteur ne fait taire aucun avis et n'est jamais modifiée ; ses
    identifiants n'entrent jamais dans une issue du bot. Une clé relue est vérifiée champ par
    champ (paquet, identifiants, verrous) : une clé dont un champ n'a pas sa forme est ignorée.
  - **Une issue ouverte** est réécrite quand ce qu'elle dit change : un verrou, une version, un
    correctif, un alias.
  - **Une issue fermée comme faite** alors que l'avis est toujours là est rouverte, avec un
    commentaire. Une issue fermée comme « non prévue », ou comme doublon, est une décision
    humaine : elle est laissée.
  - **Un avis qui n'est plus trouvé** reçoit un seul commentaire (« la montée est faite ? »). Le
    workflow ne ferme jamais l'issue : un humain la ferme. Cela ne vaut que si tous les verrous de
    l'issue ont été lus ce passage-là. Un audit en échec ne dit rien d'un avis.
  - Le texte venu du dehors (identifiants, nom, version) est vérifié sur sa forme. La description
    d'un avis n'est jamais écrite.
- **Jamais une PR de montée.** La montée passe par la procédure plus haut : `make lock`, une PR,
  puis le harnais (`make llm-compare … ATTEST=1`, Jonathan). Une montée de LiteLLM est le lot
  DEP1 (#282). Une dépendance transitive corrigée seule, comme oauthlib, passe par
  `make lock UPGRADE_PACKAGE=<paquet>` (DEP2, #590).
- **Le run est rouge** quand un humain a du neuf à voir : une issue ouverte ou rouverte, ou un avis
  revenu. Il l'est aussi quand un audit a échoué. `notify.yml` annonce ce run rouge dans `#ci`, avec
  une mention, parce qu'une issue ouverte par le jeton du workflow ne déclenche aucun workflow.
  Une erreur de GitHub sur un avis ou une issue n'arrête pas les autres : le run se finit, dit
  chaque erreur, et sort en 2. Dans les autres cas, le run est vert.
- **`make lock` dit les avis du verrou qu'il vient d'écrire** (`make audit`, N-16), sans jamais
  échouer : c'est une information pour la PR de montée, sous un titre (« Les avis connus des verrous
  écrits ») ; un `make audit` qui n'a pas pu tourner (réseau, son venv) est dit, à relancer avant la
  PR (SEC14). `make audit` seul fait la même chose à tout moment. La première fois, il crée
  `.venv-audit/` depuis `requirements/audit.txt`.
- **Les avis acceptés, chacun avec sa raison** (SEC14, R-20) : `requirements/audit-accepted.json`
  (`package`, `id`, `reason` écrite, `since`). Les quatre avis de chromadb 1.5.9 (au 02/11, sans
  version corrigée) visent son serveur HTTP — l'autorisation par locataire, du code exécuté par ses
  points d'entrée de collections ; Eregion n'utilise chromadb qu'embarqué
  (`chromadb.PersistentClient`, `glorfindel/memory.py`, `analysis/campaign_report.py`) : aucun
  serveur démarré ni exposé. L'avis d'opentelemetry-api 1.45.1 (GHSA-mf5v-w3w3-f6cg, accepté le
  14/11, DEP3, #813) : un déni de service par expression régulière dans
  `TraceContextTextMapPropagator.extract()`, sur une valeur `traceparent` forgée. Le paquet n'arrive
  que par dépendance (anthropic, chromadb, fastapi ; `glorfindel.txt`, `dev.txt`) ; aucune ligne
  d'Eregion n'importe opentelemetry, aucun paquet d'instrumentation n'est dans les verrous, et rien
  ne configure un fournisseur de traces : sans lui, la télémétrie native de FastAPI (la console)
  reste éteinte ; les traces de chromadb, qui en installeraient un, sont éteintes
  (`CHROMA_OTEL_GRANULARITY` non posée) ; aucun propagateur ne lit un en-tête entrant. Le chemin
  lent demande un saut de ligne dans la valeur, qu'un en-tête HTTP conforme ne peut pas porter (h11
  et httptools le refusent). La 1.45.2 le corrige ; elle viendra au prochain `make lock` naturel,
  sans montée ni harnais pour ce seul avis (décision de Jonathan). Le jour où un fournisseur de
  traces est configuré (`OTEL_PYTHON_TRACER_PROVIDER`, `FASTAPI_OTEL_AUTO_CONFIGURE`,
  `CHROMA_OTEL_GRANULARITY`), ou qu'un middleware OpenTelemetry est ajouté (celui de Starlette lit
  l'en-tête même sans fournisseur), cette raison ne tient plus : monter d'abord. Un avis accepté est
  dit comme tel (`make audit`, la CI), jamais rouge ; un avis accepté qui n'est plus trouvé est dit,
  à retirer de la liste. Une liste dont une entrée n'a pas sa forme (une raison vide ou trop courte,
  une date absente) est refusée. **Les issues hebdomadaires le disent** (DEP4, #990) : le mode
  `issues` lit cette liste par défaut ; l'issue d'un avis accepté porte sa date et sa raison dans son
  corps, et l'ouvrir, la rouvrir ou retrouver l'avis ne rend plus le run rouge. Retirer une
  acceptation le rend rouge, une fois (`#N: acceptance withdrawn`). La raison y est écrite sur une ligne,
  sans balise (`<` et `>` en entités : elle ne peut pas porter la clé d'une autre issue) ni mention ;
  elle fait au plus 1 000 caractères, et sa date doit être une vraie date, pas à venir. Une liste
  cassée arrête la gestion hebdomadaire (sortie 2) ; le contrôle `pr` de `ci.yml` la refuse déjà dans
  la PR qui la casse. Un humain ferme toujours l'issue (« non prévu »), une fois l'avis retiré de la
  liste ou monté. **Risque assumé** : une acceptation n'expire jamais ; un âge au-delà duquel elle
  tomberait est un autre lot.

```bash
make audit                              # les avis connus des verrous, celui de pip-audit compris (lecture seule)
```

**Les alertes Dependabot** de GitHub, sans les PR automatiques, sont une décision de Jonathan. Au
29/10, elles ne sont pas activées. Pour les activer :
`gh api -X PUT repos/grootcyber/eregion/vulnerability-alerts`. Les PR automatiques (« Dependabot
security updates », `automated-security-fixes`) restent désactivées : on ne les active pas.

---

## Packaging et version

```
name = "eregion", version dans pyproject.toml, Apache 2.0
entrypoints : annatar, glorfindel, gothmog, eregion (la console)
installation : depuis le dépôt (make install, ou pip install -e '.[console]')
```

**Une seule source de version** : `pyproject.toml`. `annatar.__version__` la lit (REL1) — le
`pyproject.toml` de l'arbre d'abord (une installation éditable garde la version de son installation :
mesuré le 29/10, un `.venv` installé à 0.3.0 la disait encore), sinon les métadonnées du paquet
installé, sinon `0+unknown`. `glorfindel --version` et la console lisent les métadonnées.

**Une release en deux commandes** (REL1, `scripts/release.py`, bibliothèque standard) :

```bash
make release VERSION=0.4.4 TITLE="…" DRY_RUN=1   # à blanc : les vérifications, la coupe, les commandes
make release VERSION=0.4.4 TITLE="…"             # la PR de version
make release-draft VERSION=0.4.4 [NOTES=notes.md] [DRY_RUN=1]   # après sa fusion : le brouillon
```

- **`make release`**, depuis `origin/main` à jour (`git switch --detach origin/main`), l'arbre propre.
  `[Unreleased]` devient `[X.Y.Z] — <date> — "<titre>"`, un `[Unreleased]` vide au-dessus. Les
  fragments de `changes/` (une entrée par lot, `changes/<lot>.md`, CI5 ; leur forme :
  `changes/README.md`) y sont assemblés : par section, dans l'ordre Security, Added, Changed, Fixed ;
  dans une section, ce que `[Unreleased]` tenait encore d'abord (la transition), puis chaque fragment
  par le nom de son fichier. Aucune ligne perdue ni ajoutée (vérifié avant d'écrire), et les fragments
  sont retirés dans le commit de la version (`git rm`). `DRY_RUN=1` montre l'assemblage et les
  fragments retirés. Sans fragment, `[Unreleased]` est coupé tel qu'il est écrit. La version de
  `pyproject.toml` et la ligne « **Status — vX.Y.Z.** » du README suivent : `tests/unit/test_readme.py`
  échoue sinon (SEC6). Dans `ROADMAP.md`, la ligne de la version sous « Les prochaines releases »
  passe à `brouillon` (RM1 : `#roadmap` montre ce tableau) ; sans ligne pour elle, ou dans un tableau
  que `#roadmap` ne lirait pas (en-tête changé), rien n'y change,
  la commande le dit, et l'Orchestre tient le tableau à la main (`publiée` aussi, après la publication). Une
  version mineure (un autre X.Y) réécrit aussi la table de `SECURITY.md` : la ligne suivie devient
  `| latest X.Y.x | yes |`, la ligne « older » nomme celle qu'elle remplace ; un correctif n'y touche pas,
  et la commande le dit (SEC-D ; `tests/unit/test_readme.py` les compare à `pyproject.toml`). Puis la branche `chore/release-X.Y.Z`, le commit
  `chore(release): X.Y.Z — CHANGELOG [X.Y.Z] « <titre> », version du paquet`, le push et la PR
  (`gh pr create`). Sa sortie et le corps de la PR disent que la porte de release tourne sur cette PR,
  30 à 60 minutes, et qu'elle doit être verte avant la fusion. Refusé, sans rien écrire :
  - un arbre modifié, ou un HEAD qui n'est pas `origin/main` ;
  - une version qui n'est pas X.Y.Z, ou pas plus grande que la courante ;
  - un `[Unreleased]` vide ou qui n'a que des titres sans aucun fragment, ou une section `[X.Y.Z]` déjà là ;
  - un fragment mal formé (une section autre que les quatre, deux fois la même, vide, un autre titre,
    du texte avant la première section, pas en UTF-8, un lien symbolique), ou un fichier de `changes/` qui n'est pas un
    fragment ni son README : chacun nommé, avec sa ligne ;
  - la branche ou le tag `vX.Y.Z` qui existe déjà ;
  - un titre vide, sur deux lignes, ou avec un guillemet droit.

  **Les contrats publics** (CTR6, `scripts/release_contracts.py`, `docs/sessions.md`, « Les contrats
  publics ») : la commande lit les tags dans Git (`git fetch --tags`, jamais l'API de GitHub), prend le
  plus haut sous la version, et compare chaque table d'empreintes (`tests/contracts/<nom>/empreintes.json`)
  à la sienne. Avant le gel (une 0.x), elle dit chaque contrat changé, « contract `<nom>` changed (0.x,
  not frozen) », et si sa ligne « Contract `<nom>` X.Y » est dans la section, sans refuser. À partir de
  la release 1.0.0, elle refuse, en nommant le contrat, un contrat changé ou nouveau sans sa ligne au
  numéro le plus haut de sa table, une table retirée ou illisible, ou l'absence d'un tag précédent.
  La table des numéros (« ### Contracts ») finit le corps de la PR ; `make release-draft` repasse la
  porte et finit aussi les notes du brouillon par elle (la carte de `#releases` garde les notes seules).
  Un tag `v*` local qui diverge de celui d'origin fait échouer ce `git fetch --tags` (« would clobber
  existing tag ») : `make release` et `make release-draft` s'arrêtent avant la PR ou le brouillon, sur
  « Refused: git fetch --tags origin failed: the local tag vX.Y.Z diverges from origin's ». Ce n'est
  pas un refus de contrat ; les tags `v*` étant protégés sur origin (SEC12), c'est le local qui est faux :
  `git tag -d vX.Y.Z`, puis relancer.

  **Un échec en route n'est pas un refus.** Si le commit, le push ou la PR échoue après la création de la
  branche, la commande s'arrête en code 2. Elle dit ce qui reste, comment reprendre
  (`gh pr create --base main --head chore/release-X.Y.Z`…) et comment revenir en arrière :
  `git reset -q --hard && git checkout -q - && git branch -D chore/release-X.Y.Z`, plus
  `&& git push origin --delete chore/release-X.Y.Z` si la branche a été poussée. `reset --hard` retire
  aussi ce qui était déjà indexé ; `checkout -` ramène à un HEAD détaché (le départ conseillé, où
  `switch -` échoue). Les tests exécutent ce retour depuis un départ détaché : arbre propre, HEAD sur
  `origin/main`, la branche partie en local et sur l'origine.
- **`make release-draft`**, après la fusion : le **brouillon** `vX.Y.Z — <titre>`, sur le sha complet
  d'`origin/main`. Celui-ci doit tenir la version : son `pyproject.toml` et la section `[X.Y.Z]` de son
  CHANGELOG. Les notes : `NOTES=fichier`, sinon cette section, avec au moins une ligne qui n'est pas un
  titre. Refusé si le tag ou une release `vX.Y.Z` existe déjà, brouillon compris, et tant que **la
  porte de release** n'est pas verte sur un commit de même arbre qu'`origin/main` (ci-dessous). Le brouillon est posé sur le tableau de `#agents`, avec un ping,
  et sa carte va dans `#releases`, avec le résumé de ses notes (REL2) ; le lien donné est la liste des
  releases du dépôt, où le brouillon est en tête : GitHub change l'URL d'un brouillon à chaque
  édition (mesuré sur la 0.4.4). La PR de version et la publication vont aussi dans `#releases`
  (`docs/atelier-discord.md`) ; sans configuration Discord, rien n'est envoyé et la commande réussit.
- **L'image de la release** (CI3) : le commit que vise le brouillon a déjà ses deux images publiées,
  attestées et signées (`publish.yml` tourne sur la tête de chaque push sur `main`, « Les images publiées »).
  Avant de cliquer « Publish », les checks `publish (glorfindel)` et `publish (annatar)` de ce commit
  doivent être verts. Sans `publish (glorfindel)`, le CD d'Imladris attend une heure, puis refuse la
  release, sans jamais la construire ; rouge ou annulé, il la refuse. `publish (annatar)` sert
  Orodruin : le CD le dit seulement (H1c). Le CD ne bloque aussi que sur les sept checks requis de
  `main` : un macOS annulé faute de runner ne retient plus la release.
- **Une release qui change l'agent du CD** (`infra/glorfindel-host/cd/`, H1c par exemple) : `make
  imladris-cd-install` avant de la publier, depuis un checkout de `main` qui la porte.
  L'agent ne se remplace jamais lui-même (`infra/glorfindel-host/README.md`, « Le CD d'Imladris »).
  **Sauf CIJ1** (la 0.8.4) : `make imladris-cd-install` **après** que le CD a déployé la 0.8.4, jamais
  avant — installé trop tôt, l'agent refuserait toute release d'avant CIJ1, la 0.8.3 comprise
  (`infra/glorfindel-host/README.md`, « Le CD d'Imladris », « CIJ1 change l'agent »).
- **Après la publication** : Imladris la déploie seul (son CD) ; pour Orodruin, `make orodruin-start` suffit
  — son image plus ancienne que la release, il pousse celle-ci, vérifiée (OI3, « Les images publiées »).
- **Aucun chemin ne publie** : rien ne fait d'un brouillon une release. `tests/unit/test_release.py`
  lit le code sur une liste blanche : cinq commandes `gh` seulement (`pr create`, `release list`,
  `release create` avec `--draft`, `release edit` des seules notes, et trois `gh api` en `--method GET`,
  les lectures de la porte : ses runs, le chemin écrit en entier (CI6) ; les PR d'une tête,
  `"repos/{owner}/{repo}/pulls?head={owner}:" + branch + "&state=all&per_page=100"`, et les événements
  d'une PR, `"repos/{owner}/{repo}/issues/" + number + "/events?per_page=100"`, rien d'autre autour,
  `branch` et `number` vérifiés avant, CI6c). Une commande ne
  part que par `run()`, avec une liste littérale qui commence par `git` ou `gh` ; ni shell, ni
  `os.system`. Aucun texte ne dit
  `draft`, sauf ce `--draft`. Une URL de `releases` n'est jamais appelée qu'en lecture. Publier déploie Imladris (son CD, H1) : **Jonathan publie**, sur GitHub.
- `DRY_RUN=1` : tout est montré, rien n'est écrit, poussé, créé ni envoyé.
- `VERSION`, `TITLE` et `NOTES` se donnent sur la ligne de commande. Venus de l'environnement, ils sont
  refusés, comme `REF` : le script les lit dans son environnement, make ne les développe pas.

Tests : `tests/unit/test_release.py`, sur un dépôt git jetable (un `origin` nu dans `tmp_path`) avec un
faux `gh` et le faux Discord. Mutants M1160–M1169, M1430–M1439, M1470.

### La porte de release (CI6, #514)

**Décision de Jonathan (04/11)** : une release a toujours eu la mesure la plus forte, sur l'arbre
qu'elle publie. La PR de version ne passait que la CI d'une PR (200 invariants après CI5) ; rien ne
mesurait en entier le commit publié.

**La batterie** (`.github/workflows/release-gate.yml`), un job par partie :
- `image-cves` (SEC-G, #848 ; avec le patch de Jonathan) : les deux images construites depuis l'arbre de
  la porte, aucune vulnérabilité High ou Critical corrigée en amont dans leurs paquets du système
  (`scripts/image_cves.py`, « Les images publiées », plus haut). Un job de plus au départ : 17 à la fois,
  sous les 20 de GitHub ;
- `invariants-azure` et `invariants-rest` : toute la suite, 2 000 séquences par machine d'invariants
  (Azure, AWS), sur Linux, la base Hypothesis de la nuit rejouée d'abord. En deux jobs côte à côte depuis
  CI10b (#581) : la machine Azure seule (un test, environ 22 min), et tout le reste en quatre processus
  (`-n 4 --dist load`, la machine AWS comprise, et celle de la paire groupée allumée,
  `test_invariants_grouped.py`, BLK2b2 ; `--ignore=tests/unit/test_invariants.py`). Chaque test
  tourne dans un seul des deux (`tests/unit/test_workflows.py`) ;
- `mutants` (10 tranches, 14 avant CI10b) et `control` (2 tranches) : toute la mutation, `--examples 500
  --rounds 2 --jobs 4 --skip-machine-baseline`, jeu de contrôle compris. `--skip-machine-baseline`
  (CI10a) : une tranche ne refait plus le run non muté d'une machine d'invariants, que les deux jobs
  ci-dessus prouvent à 2 000 sur le même arbre (7,8 h de runner par porte, CI9). Un seul runner n'y suffit pas : 2 633 mutants le 04/11, et la mesure
  du lundi (1 000 séquences) annulée à sa borne de 180 min le 02/11, avant son premier mutant. Chaque
  tranche (`mutation_check.py --shard K/N --json …`) prend des cibles entières, coupées en morceaux
  selon leur poids mesuré (CI6d, ci-dessous) ; puis `mutants-total` (`--total`) vérifie que chaque tranche est là, une fois, au
  même budget, que chaque mutant de l'arbre a été mesuré une fois exactement, puis qu'aucun mutant
  compté n'a survécu à un tour hors de la liste des survivants connus (CI6e, #553 ; avant,
  `min_caught`, 14 sur 2 850). Un survivant inconnu y est rouge, dit avec son identifiant et sa
  description ; un survivant connu attrapé est dit, pour qu'on retire sa raison
  (`docs/design/preuves.md`, « Rouge dès qu'un mutant survit hors de la liste connue »). Le jeu de
  contrôle est dit, et tenu par son plancher (CTL1, #1516) : un mutant de `scripts/mutants/control.json`
  attrapé à aucun tour, au budget du plancher ou au-dessus, rend le total rouge, avec sa commande de
  rejeu ; chaque autre survivant est dit avec sa raison. Le plancher monte par
  `python scripts/mutation_check.py --raise-control-floor DIR…` (`docs/design/preuves.md`, « Le
  plancher du jeu de contrôle »).
  **Le modèle de ChromaDB, une fois** (CI6b, #538). Les runs du code non muté d'une tranche partent en
  même temps. Au premier run réel de la porte (PR #537, 05/11), sur un runner neuf, chacun téléchargeait
  le modèle d'embedding de ChromaDB (environ 80 Mo) dans le même `~/.cache/chroma`, et lisait le fichier
  à moitié écrit d'un autre : deux tranches sur 14 rouges dès le code non muté (`FileNotFoundError …
  onnx.tar.gz`, `InvalidProtobuf`). Désormais `mutation_check.py` prépare le modèle une seule fois, dans
  son propre processus, avant tout run (`prepare_embedding_model`) : la fonction d'embedding par défaut
  de ChromaDB, appelée sur un mot, ne télécharge que si un fichier du modèle manque, vérifie l'empreinte
  SHA-256 de l'archive et le charge comme un test. Le modèle déjà là, rien ne part sur le réseau ;
  sans ChromaDB, rien à préparer. Les runs héritent du `HOME` du harnais, donc du même cache. Un échec
  (pas de réseau, un cache illisible, un ChromaDB qui ne démarre pas : un sqlite3 trop ancien) est dit,
  avec son erreur et quoi faire ; les runs continuent comme avant, et cet échec n'arrête jamais une
  tranche ni n'attrape un mutant. Les jobs `mutants` et
  `control` restaurent aussi le cache `chroma-onnx-v1`, comme `invariants` et `ci.yml`, par la même
  action épinglée par commit. La mesure du lundi et un run local en profitent de même ;
- `terraform` : les tests Terraform de `ci.yml`, mot pour mot (providers simulés) ;
- `macos` : le job macOS de `ci.yml`, mot pour mot, qu'une PR ne lance plus (CI5). **Il informe, il ne
  bloque pas** (décision de Jonathan du 04/11, H1c, #518 : seuls les checks requis bloquent, comme pour
  le CD d'Imladris). Imladris tourne sous Linux, et un runner que GitHub ne donne pas ne doit jamais retenir une
  release : le macOS du commit de la 0.5.4 a été annulé faute de runner. Le job a `continue-on-error`.
  Cela ne suffit pas : annulé faute de runner, il met quand même le run en `failure` (la 0.5.6, 05/11).
  C'est pourquoi `release-draft` ne lit jamais la conclusion du run, mais ses jobs (REL3, ci-dessous).
  Son résultat est dit dans le résumé du run (`$GITHUB_STEP_SUMMARY`), par son propre job.

Le dernier job, « release gate », attend chaque job qui bloque, et **plus macOS** (CI10b, #581) : le
05/11, il a conclu 12 min après le dernier job qui bloque, macOS attendant un runner. Il n'est vert que
si chacun de ceux qu'il attend l'est (les deux jobs d'invariants, les tranches de mutants et leur total,
Terraform) : un job annulé (sa borne, un runner jamais pris) ou sauté compte comme rouge. Son résumé
donne, job par job, le résultat, et dit que macOS informe par son propre job. Chaque job a sa borne
(`timeout-minutes`), les permissions sont `contents: read` et rien d'autre, chaque action est épinglée
par commit. Chaque job extrait la tête de la PR exactement, jamais le commit de fusion que GitHub
calcule : c'est cet arbre que `release-draft` compare.

**Le déclencheur.**
- **La PR de version** (`chore/release-X.Y.Z`, de ce dépôt) : la porte y tourne, et un rouge se voit
  avant la fusion. Le workflow part sur toute PR qui change `pyproject.toml` (celle de version le fait
  toujours), et ses jobs sautent si ce n'en est pas une : la batterie ne tourne jamais pour une autre PR.
  Un nouveau push sur la PR annule le run qu'il remplace.
- **Un dispatch sur `main`** (`gh workflow run release-gate.yml --ref main`), une fois, quand une autre
  PR a fusionné entre la porte et la PR de version.
- Pas sur un push de `main` : la batterie tournerait une seconde fois sur le même arbre, et un rouge
  arriverait après la fusion. Le message `chore(release):` d'un push, lui, se choisit librement.
- La porte n'est pas un check requis de `main`, et le CD d'Imladris ne change pas (il refuse déjà une
  release dont un check est rouge sur son commit).

**`make release-draft` la redemande.** Il lit les runs du workflow par `gh api` (`GET
repos/{owner}/{repo}/actions/workflows/release-gate.yml/runs`), garde ceux qui ont lancé la batterie (un
dispatch, ou la PR `chore/release-…` de ce dépôt **vers `main`** : un run `pull_request` exécute le
workflow de la base, qu'une PR vers une autre branche aurait pu changer), et prend le dernier démarré
(`run_started_at` : un run relancé repart, son `created_at` ne bouge pas) dont l'arbre (`head_commit.tree_id`)
est celui d'`origin/main` (`git rev-parse origin/main^{tree}`). Une squash-merge change le commit, pas
l'arbre, si rien d'autre n'a fusionné entre-temps. Ce run doit être vert par ses jobs (ci-dessous) :
fini, ou encore en cours pour un seul job qui informe (CI10b : un run qui attend encore macOS, son total
et chaque job qui bloque verts, passe, macOS dit « in progress »). Tout autre run en cours est refusé.
Sinon le brouillon est refusé, et la commande dit lequel, son état (en cours, rouge, annulé, sauté…),
son commit et son lien.
Sans run sur cet arbre, elle dit que quelque chose a fusionné après la porte, et comment la relancer sur
`main`. Aucun moyen de passer outre : ni option, ni variable. `DRY_RUN=1` montre la vérification.
L'App des sessions lit ces runs par son droit *Actions* en lecture (mesuré le 04/11 : une lecture réelle
des runs de `mutants.yml` sous `eregion-agents[bot]`, l'arbre rendu identique à celui de `git`).

**La base d'une PR, lue après la fusion** (CI6c, #541). Le 05/11, la porte était verte sur la PR de la
0.5.5 (run 41997986094), sur l'arbre même d'`origin/main`, et `release-draft` l'a refusée : la base se
lisait dans la liste `pull_requests` du run, et GitHub vide cette liste une fois la PR fusionnée
(`pull_requests: []`). Or `release-draft` vient toujours après la fusion. Les PR du commit
(`…/commits/{sha}/pulls`) ne suffisent pas : elles omettent une PR fermée sans fusion (mesuré le 05/11 : la
tête de #385, `chore/release-0.4.10`, fermée sans fusion, rend `[]`). Une PR #A de la même tête et du
même commit vers `develop`, son `release-gate.yml` changé là, fermée avant la fusion de #B vers `main`,
y serait invisible, et son run compterait. La base se lit donc par **toutes les PR de la tête, fermées
comprises** : `GET repos/{owner}/{repo}/pulls?head={owner}:<branche>&state=all&per_page=100`, mesuré le
05/11 sous l'App (`chore/release-0.5.5` rend #537, fusionnée, base `main`, tête du même commit que le
run ; `chore/release-0.4.10` rend #405 fusionnée et #385 fermée sans fusion). Cette lecture remplace celle
des PR du commit : elle les contient toutes, et le lien au commit se fait par `head.sha`.
- **La branche** du run doit s'écrire `chore/release-[0-9A-Za-z.-]+`, et son commit être 40 chiffres
  hexadécimaux, avant d'entrer dans un chemin ou d'être comparés.
- **Toutes les PR de la tête** viennent de cette branche de ce dépôt (sinon la réponse n'est pas celle de
  la tête : refus) et vont vers `main` de ce dépôt. L'une a pour tête le commit du run. Celle que le run
  nomme encore (une PR ouverte) va vers `main` aussi. On ne sait pas pour laquelle le run a tourné : une
  seule PR vers une autre branche suffit pour que le run ne soit pas la porte.
- **Aucune n'a changé de base** : les événements de chacune (`GET repos/{owner}/{repo}/issues/{n}/events?per_page=100`)
  ne tiennent ni `base_ref_changed` (mesuré sur #353, une PR de lot dont la base a changé le 30/10, aujourd'hui vers `main`), ni
  `automatic_base_change_succeeded`, `automatic_base_change_failed` ou `base_ref_deleted`. Une PR de
  version garde la base où elle a été ouverte. Sinon, refus. Mesuré sur #537 : `review_requested`,
  `referenced`, `merged`, `closed`.
- **Une page, jamais plus** : 100 PR ou 100 événements ou plus refusent, la page lue peut ne pas tout
  montrer.
- **Écarté ou refusé.** Quand rien n'est ambigu, le run n'est pas la porte : il est **écarté**, et la
  commande le dit. C'est le cas d'une réponse vide (aucune PR de la tête n'a ce commit pour tête), ou de
  PR qui vont toutes ailleurs que vers `main`. Un run plus ancien sur le même arbre peut alors décider (un
  dispatch sur `main`) ; sans lui, refus. D'autres cas **refusent** tout de suite, et la commande le dit :
  - **l'ambiguïté** : une PR de la tête vers `main` et une autre ailleurs, ou le run et la liste en
    désaccord. On ne sait pas pour laquelle le run a tourné ;
  - une lecture qui échoue, une réponse qui n'est pas une liste, une page pleine ;
  - un commit ou une branche illisible, une PR sans numéro ;
  - un événement dont le nom n'est pas une chaîne, une base changée.

  Un run ambigu ou illisible n'est jamais écarté pour laisser décider un plus ancien : il faut un
  dispatch sur `main` plus récent que lui (`gh workflow run release-gate.yml --ref main`).
- Une lecture par tête et une par PR, seulement pour les runs `pull_request` sur l'arbre d'`origin/main`.

Ces lectures demandent le droit *Pull requests* en lecture (`X-Accepted-GitHub-Permissions:
pull_requests=read` pour les PR d'une tête ; `issues=read; pull_requests=read`, l'un ou l'autre, pour les
événements, mesuré le 05/11). L'App l'a déjà, puisqu'elle ouvre les PR (*Pull requests* en écriture) :
les lectures réelles ci-dessus ont rendu 200 sous son jeton d'installation. Tests :
`tests/unit/test_release.py`, sur des réponses simulées du faux `gh` ; mutants M3770–M3785
(`scripts/mutants/CI6c.py`).

**La porte jugée par ses jobs, jamais par la conclusion du run** (REL3, #569). Le 05/11, le brouillon
de la 0.5.6 a été refusé : le job macOS, annulé faute de runner, avait mis le run en `failure`, alors
que le job total « release gate » et chaque job qui bloque étaient verts. Cela contredisait la règle
de H1c (un macOS rouge ou sans runner ne retient pas la release), et il a fallu relancer macOS à la
main. Désormais, une fois le run trouvé et fini, `release-draft` lit ses jobs, par une seule lecture :
`GET repos/{owner}/{repo}/actions/runs/{id}/jobs?filter=latest&per_page=100`, sous le droit *Actions*
en lecture que la lecture des runs demande déjà.
- **Le total, « release gate »**, doit être là, fini et vert. Absent, en cours, rouge, annulé, sauté :
  refus, avec son état, comme avant.
- **Chaque job qui bloque** doit être vert (les invariants, chaque tranche de mutants et de contrôle,
  leur total, Terraform) : un rouge, un annulé, un sauté ou un job encore en cours refuse, même à côté
  d'un total vert. Le premier est nommé, les autres comptés. Le total les tient déjà ; les relire ne
  coûte rien, et un total qui se tromperait ne suffit pas.
- **Un job qui informe** (macOS) rouge, annulé, sauté, absent ou encore en cours (CI10b) est **dit** à
  la suite de la ligne verte (« informs without blocking: “tests (macOS, …)” cancelled » — les messages de `release.py` sont en anglais depuis ENG1o, le titre et le corps de la PR de version restent en français), et ne bloque jamais.
- **Un job relancé** (« Re-run failed jobs »). Mesuré sur le run 42061905987 : après une relance
  partielle, la tentative 2 rend les 21 jobs, sans doublon ; les jobs non relancés y sont recopiés,
  sous de nouveaux ids. Si une réponse mêlait pourtant deux tentatives, de deux jobs du même nom celui
  de la tentative la plus récente (`run_attempt`) compte, dans l'ordre où GitHub les rend et quels que
  soient leurs ids. Deux jobs du même nom dans une même tentative : refus, le motif dit.
- **Une seule source pour les jobs qui informent.** `scripts/release.py` tient `GATE_JOB` (le nom du
  total) et `INFORMATIVE` (l'id et le nom de chaque job qui informe). `tests/unit/test_release.py` les
  lit face au workflow : le `name:` de chaque job, le `needs` du total (tous les autres jobs, sauf ceux
  qui informent, depuis CI10b), et `continue-on-error` sur les seuls jobs qui informent.
  Tout autre job bloque, sans liste à recopier. Le faux GitHub des tests tire ses jobs du workflow
  lui-même, chaque matrice dépliée.
- Une lecture qui échoue, une réponse qui n'est pas une liste de jobs, une réponse sans `total_count`,
  une page de 100 jobs ou plus (ou moins de jobs que `total_count` n'en compte), un job sans nom, un run
  sans numéro : refus.

Tests : `tests/unit/test_release.py` (macOS annulé, rouge ou absent : le brouillon passe ; une tranche
rouge, le total absent, rouge ou en cours : refus ; un job relancé : sa dernière tentative compte,
jamais son id seul ; deux jobs d'un nom dans une tentative : refus) ; mutants M4035–M4039 et
M4120–M4122 (`scripts/mutants/REL3.py`).

**Les tranches découpées sur les durées mesurées** (CI6d, #545). Les deux premiers runs réels de la
porte (05/11 : 41997986094 sur la PR de la 0.5.5, 42009742778 en dispatch sur `main`) ont duré 73 et
60 min, leurs tranches de 22 à 60 min dans l'un, de 26 à 72 dans l'autre. Trois causes, mesurées dans
leurs artefacts et leurs journaux :
- **L'estimation était fausse.** Elle pesait chaque mutant 1 (8 sur une machine d'invariants) et chaque
  run du code non muté 1. Or les 97 mutants de `tests/unit/test_host_cd.py` font à eux seuls un quart du
  total (environ 280 s chacun, 456 min sur 1 709), et la médiane d'un mutant hors des machines n'est que
  de 13 s.
- **Les runs du code non muté** prennent de 8 à 18 min par tranche, environ un tiers de sa durée :
  `tests/unit/test_invariant_regressions.py tests/unit/test_invariants.py` passe en entier même quand
  ses mutants tombent en quelques secondes. L'estimation ne les voyait pas.
- **Les runners ne vont pas tous à la même vitesse.** Les mêmes mutants, dans la même tranche, ont pris
  1,5 à 2 fois plus longtemps d'un run à l'autre : la tranche 12 a duré 36 min dans un run, 72 dans
  l'autre (rapport médian des mutants : 1,77) ; la 11 et la 13, l'inverse (0,6 et 0,7). Aucun découpage
  ne rattrape un runner lent.

Ce qui change :
- **Le JSON d'une tranche** (`--json`) dit, en secondes, la mesure de chaque mutant (sa copie comprise,
  `seconds`) et le run non muté de chaque cible (`targets`). Les lignes et `--total` ne changent pas.
- **`scripts/mutants/durations.json`** garde ces durées, au budget de la porte (500 séquences, deux
  tours). `python scripts/mutation_check.py --update-durations DIR…` le réécrit à partir des artefacts
  d'un ou plusieurs runs (`gh run download <run> -D <dossier>`), ceux d'avant CI6d compris (leurs
  secondes sont dans le détail des lignes). Pour chaque mutant et chaque cible, il garde la plus petite
  mesure : un runner lent ralentit toute sa tranche d'un même facteur. Il ne retient que les mutants et
  les cibles de l'arbre, et que les résultats au budget de la porte : ni chemin d'une machine, ni
  identifiant. Ce qui n'a pas été mesuré garde sa valeur ; ce que l'arbre n'a plus disparaît. Il a été
  amorcé sur les deux runs du 05/11 (2 851 mutants) ; les runs du code non muté seront mesurés au
  prochain run de la porte. Donner deux runs vaut mieux qu'un.
- **Le découpage** (`shard_of`) pèse un mutant par sa mesure ; sans mesure, par la médiane des mutants
  mesurés de sa cible, sinon par l'estimation d'avant (13 s, huit fois plus sur une machine
  d'invariants). Un morceau pèse ses mutants plus le run non muté de sa cible ; sans mesure, ce run vaut
  un tour de son mutant le plus lent, au moins l'estimation. Une cible n'est coupée en morceaux que si
  ses mutants pèsent plus d'un quart de la part d'une tranche (`PIECES`), jamais selon leur nombre :
  chaque morceau refait son run non muté. Les morceaux vont du plus lourd au plus léger, chacun à la
  tranche la moins chargée. Le même arbre et le même fichier donnent les mêmes tranches, quel que soit
  le runner, et chaque mutant est dans une tranche exactement. Le fichier absent ou illisible, c'est
  l'estimation qui découpe (dit). Une durée qui n'en est pas une, dans le fichier ou dans un résultat
  (0, qui veut dire « non mesuré », plus d'un jour — 86 400 s —, une valeur non finie ou hors des
  flottants), est écartée et dite avec le nom du fichier : l'estimation la remplace, jamais une
  exception qui arrête la tranche. `--plan 0` est refusé comme un mauvais `--shard`.
- **Dans une tranche**, les runs non mutés et les mutants partent du plus lourd au plus léger, dans un
  seul pool depuis CI10a : un mutant de 20 min lancé en dernier faisait la queue de la tranche, et le
  plus long run non muté retenait les quatre workers avant le premier mutant.
- **`python scripts/mutation_check.py --plan 14`** dit le temps estimé de chaque tranche, sans rien
  mesurer (`--control --plan 2` pour le jeu de contrôle).

**La porte, côté harnais : sans le travail en double** (CI10a, #580, l'étude CI9 prise en entier par
Jonathan le 05/11). Chaque mutant reste mesuré à chaque release, sur l'arbre publié, à 500
séquences, et aucun n'est retiré (`docs/design/preuves.md`, « Chaque mutant mesuré, sans le travail en
double »). Ce qui change dans le harnais :
- **Un tour là où le hasard ne joue pas.** `--rounds 2` reste le nombre de tours d'une cible où le
  hasard joue : un fichier qui importe Hypothesis (les machines, les tests de propriétés), une course
  (`test_locks.py`, `test_exercise.py`), un test qui démarre un thread ou un processus, un mutant
  `TIMING`. Toute autre cible a un tour, puisque le second rejouait le même test sur le même code. Le
  jeu de contrôle garde ses tours d'office.
- **Les mutants du CD sur leurs tests.** Les 96 mutants dont la cible était
  `tests/unit/test_host_cd.py` entier sont mesurés contre ses tests qui les attrapent : les deux plus
  rapides, mesurés le 05/11 par `python scripts/mutation_check.py --narrow tests/unit/test_host_cd.py
  --rounds 2 --jobs 4` (un run du fichier entier sans `-x` par mutant, puis deux tours de la cible
  resserrée), gardés dans `scripts/mutants/narrowed.json`. Les 96 sont resserrés : chacun est attrapé
  par 1 à 26 tests du fichier (médiane 2 ; 37 par un seul, pour qui rien ne change). Douze ne l'étaient d'abord par aucun nœud lisible : leur test est
  paramétré par un document JSON, dont l'id a des espaces, et une cible se coupe sur les espaces. Ils
  ont donc pour cible ce test entier, tous ses paramètres. Le même principe vaut pour les deux autres
  fichiers lourds, mesurés le même jour : 29 des 30 mutants de `tests/unit/test_release.py` (M1164
  n'est attrapé que par une erreur d'indentation à la collecte : il garde le fichier entier) et les 51
  de `tests/unit/test_published_image.py`. M1014 garde sa cible. On relance `--narrow` quand `scripts/mutant_anchors.py` dit qu'une entrée ne
  s'applique plus, ou qu'un nouveau lot ajoute des mutants sur un fichier entier lourd.
- **`--skip-machine-baseline`** : la tranche ne refait plus le run non muté des machines
  d'invariants, et dit combien de cibles l'ont perdu ; le reste de chaque cible tourne encore. Les deux
  jobs d'invariants de la porte (`invariants-azure`, `invariants-rest`, CI10b) font déjà tourner toute
  la suite à 2 000 séquences sur le même arbre. Un test le vérifie
  (`test_a_shard_leaves_the_machines_only_to_a_gate_that_runs_them`) : le drapeau cherché dans tout le
  texte des jobs, les deux jobs dans les `needs` du total, 500 séquences au moins, aucune machine retirée
  par un `--deselect` ou un `--ignore`. La porte le passe (câblé par CI10b) ; le lundi et un run local
  non. Un autre test exige que chaque option qu'un workflow passe au harnais soit connue de son parseur,
  par son nom entier (`test_workflows.py`).
- **`--machines`** mesure les seuls mutants dont la cible fait tourner une machine (un fichier qui
  définit une `RuleBasedStateMachine`), avec `--shard` et `--json` ; `--total DIR --machines` juge
  ceux-là seuls, et refuse une tranche mesurée autrement. Le jeu de contrôle garde sa sélection.
- **Un seul pool** par tranche, pour ses runs non mutés et ses mutants, du plus lourd au plus léger.
- **`--update-durations`** prend chaque mesure comme l'arbre la fait aujourd'hui : ramenée à ses tours
  d'aujourd'hui, écartée si elle a été faite sur une autre cible (un mutant resserré attend la mesure
  de la prochaine porte, et l'estimation le pèse d'ici là). Le JSON d'une tranche dit, pour chaque
  mutant, sa cible et ses tours (`mutant_targets`, `mutant_rounds`).
- Le faux `docker` de `test_host_cd.py` démarre en `python -S`, puisqu'il ne lit que la bibliothèque
  standard. Mesuré le 05/11 : un lancement passe de 17,8 à 14,3 ms (médiane de 200), et le fichier le
  lance environ 4 300 fois. Le fichier entier passe vert dans les deux cas (292 tests) ; sur un poste
  chargé, son gain total reste sous le bruit.

**Le gain, dans le modèle du harnais** (`--plan`, durées des trois portes du 05/11 ramenées aux cibles
et aux tours d'aujourd'hui ; un mutant resserré sans mesure pèse l'estimation, 13 s ; avant : 3 141 mutants, après : 3 274, `origin/main` fusionné) :

| | Avant CI10a | Après, sans `--skip-machine-baseline` | Après, avec (la porte) |
|---|---|---|---|
| `--plan 14`, la tranche la plus lourde | 39,6 min | 25,5 min | **17,9 min** |
| `--plan 10` | 50,9 min | 35,3 min | 25,0 min |
| Travail des tranches de mutants | ~34 h de runner (CI9) | 23,0 h | 16,6 h |
| `--control --plan 2` | ~31 min | 24,3 min | 23,3 min |

Le seul pool (L4) gagne de 1 à 3 min par tranche dans le modèle : 19,9 → 17,9 min à 14 tranches,
25,9 → 25,0 à 10. Le modèle est optimiste d'un facteur 1,2 à 1,3 (CI9 : 42,5 min prévues, 54
mesurées pour la 0.5.6) : la tranche la plus lourde devrait mesurer de 22 à 23 min. Le job
`invariants` (de 22 à 36 min) devient le chemin de la porte ; le scinder, comme ramener la porte à 10
tranches, est l'affaire de CI10b.

**Sa durée avant CI10a : environ 41 minutes estimées sur un runner ordinaire** (après CI10a, le
tableau ci-dessus), celle de sa tranche de mutants la plus lourde, telle que ce fichier la découpait
alors (05/11, sur les durées mesurées ;
avant CI6d, 60 et 73 min mesurées). L'estimation reprend les mesures des deux runs (la plus petite de
chaque mutant), et les runs non mutés chronométrés un par un sur un poste, ramenés à un runner par un
facteur ajusté sur les débuts de tranche des 32 journaux (écart type de 2,9 min). Ses parties tournent
ensemble ; la plus longue fait la durée :

| Job | Sur un runner | D'où |
|---|---|---|
| `mutants`, une tranche sur 14, avant CI10b | ~41 min estimées, la plus lourde (de 36 à 41 ; installation ~1 min comprise) | avant CI6d, de 22 à 72 min mesurées. Une fois les runs non mutés mesurés par la porte et le fichier mis à jour, les tranches se resserrent (de 39 à 42 min estimées) ; la plus lourde reste vers 41 |
| `invariants` (2 000), avant CI10b | 22 à 36 min mesurées | les deux runs du 05/11 ; scindé depuis (ci-dessous) |
| `control`, une tranche sur 2 | ~31 min estimées | avant CI6d, de 24 à 36 min mesurées : 16 mutants d'invariants par tranche, dont une dizaine survivent (deux tours entiers chacun) |
| `macos` (informe) | 4 à 8 min, s'il a un runner | les deux runs du 05/11 |
| `terraform` | moins d'1 min | les deux runs du 05/11 |
| `mutants-total`, `gate` | < 1 min chacun | |

**Ce que le découpage ne rattrape pas** : un runner lent. Le plus lent mesuré le 05/11 (1,77 fois) porte
une tranche de 41 min à environ 72 ; un runner 1,2 fois plus lent qu'ordinaire reste sous 50. Le plus
long mutant seul (C15, ou M36 sur un runner lent : 21 min) et le plus long run non muté (environ 10 min)
restent loin de la part d'une tranche : rien d'indivisible n'empêche les 45 min.

19 jobs en même temps avant CI10b, 16 depuis (10 tranches, 2 de contrôle, les deux jobs d'invariants,
Terraform, macOS) : GitHub en donne 20 à un dépôt public, et une PR ouverte en parallèle attend moins.
La mesure d'un seul runner n'était plus possible : la mesure du lundi à 1 000 séquences dure
plus de 180 min (annulée à sa borne le 02/11). Chaque job a pour borne environ deux fois sa durée
estimée : 90 min pour une tranche, 75 pour la machine Azure, 60 pour le reste des tests.

**Ce que CI10b change à sa durée** (#581, l'étude CI9 prise en entier par Jonathan le 05/11). Une fois
les leviers du harnais de CI10a posés (cibles du CD resserrées, un tour pour le déterministe, plus de run
non muté d'une machine dans une tranche), le modèle de l'étude donnait une tranche la plus lourde
d'environ 23 min sur dix tranches, autant que sur quatorze. **Le modèle du harnais, sur l'arbre fusionné
avec CI10a, dit plus** : `python scripts/mutation_check.py --plan 10 --jobs 4 --skip-machine-baseline`
(06/11) donne dix tranches équilibrées à ~25,1 min chacune (3 294 mutants), contre ~17,9 min à
quatorze (CI10a) ; le jeu de contrôle, ~23,3 min pour la plus lourde de ses deux tranches. Ce modèle est
optimiste d'un facteur 1,2 à 1,3 : environ 30 à 33 min mesurées attendues à dix tranches. Dix tranches
rendent quatre runners aux PR pour quelques minutes de plus à la porte. Le job d'invariants à 2 000, de
23 à 36 min, aurait été le chemin critique : scindé, la machine Azure seule tient environ 22 min, le reste
en quatre processus moins. Le total n'attend plus macOS. Attendu : une porte de 56–68 min vers 30–35 min.
**Estimé, pas mesuré** : la première porte après CI10a et CI10b le mesurera, et ce tableau sera remis à
jour.

**La mesure du lundi, réduite aux machines et au jeu de contrôle** (CI6d, puis CI10b ; **chaque nuit
depuis NOC1**, #1251, à 23:41 UTC : ses 17 jobs finissent avant les mutants fragiles de 01:07 et bien avant
l'Orchestre de nuit de 05:30, `docs/sessions.md`, « La nuit »). `mutants.yml`
tourne en tranches : 14 tranches des seuls mutants dont la cible fait tourner une machine d'invariants
(`--machines`, CI10a), 2 du jeu de contrôle, découpées sur les durées mesurées, puis leur total
(`--total --machines`, au budget du dispatch, 1 000 séquences et deux tours par défaut, tenu à la liste
connue comme la porte). Ce sont les seuls verdicts qu'un budget fait bouger : un mutant d'un test
déterministe a le même verdict à 60 et à 1 000 séquences, et la porte mesure chaque mutant de l'arbre à
chaque release (CI9 : du lundi, environ 54 h de runner à environ 23 h). Chaque tranche refait le run non
muté de sa machine (pas de `--skip-machine-baseline` : aucun job d'invariants ne prouve la base ici). Le
total part même si une tranche a échoué, le run annulé à part : une tranche manquante y est rouge.
17 jobs, sous les 20 de GitHub ; à 1 000 séquences, une tranche des machines prend environ 80 min :
150 min de borne. Ses actions sont celles de la porte, épinglées par commit. Les entrées du dispatch
passent par l'environnement, jamais dans le texte du script (SEC6).

**Une graine par tour, rejouable** (SEED1, #655 ; décision de Jonathan du 09/11). En CI, Hypothesis
charge de lui-même son profil `ci` (`derandomize=True`) : sans rien de plus, les deux tours de la porte
rejouaient les mêmes séquences, et la nuit la même chose chaque soir. Désormais :
- **une PR et un push restent dérandomisés** : la CI d'une PR est stable, reproductible, comme avant ;
- **la nuit et une exécution à la main** (`schedule`, `workflow_dispatch` : `invariants.yml`, la porte
  lancée à la main, la nuit macOS de `ci.yml`) tirent une graine nouvelle pour chaque exécution de
  pytest, la même pour chaque test de propriétés et chaque machine d'invariants de cette exécution, et
  chaque worker xdist. Les deux jobs d'invariants de la porte tournent d'ordinaire sur la PR de version,
  un `pull_request` : ils tirent par `EREGION_HYPOTHESIS_SEED: draw` dans leur étape. L'App des sessions
  n'a pas le droit Workflows : c'est Jonathan qui pousse cette ligne, avec l'entrée `seed` du dispatch
  d'`invariants.yml` (rejouer une nuit sur GitHub) ;
- **`mutation_check.py`** tire la graine S de son exécution (ou prend `--seed S`) : le run non muté sur S,
  le tour r de chaque mutant sur S + r − 1. Deux tours, deux tirages, à la porte comme au lundi.

La graine est dite sous chaque test de propriétés ou machine en échec (la section « Hypothesis seed
(SEED1) »), dans le résumé du job sur GitHub, et au début du run, avant tout test, comme à la fin de
pytest (« Hypothesis seed N … ») quand pytest reçoit des fichiers de `tests/unit/`
(`pytest tests/unit/test_invariants.py`, avec ou sans `-n`) : une étape coupée par sa borne l'a donc
déjà écrite (CI13, #986). Sous `pytest tests/ -n N` (le job `invariants-rest` de la porte, la suite
Linux de `ci.yml`), le contrôleur xdist ne charge pas `tests/unit/conftest.py` : ni le début ni la fin
de la sortie ne la disent (mesuré :
`GITHUB_EVENT_NAME=schedule pytest tests/ -n 2 -k test_arm_urls`, aucune ligne), elle se lit dans le
résumé du job et sous chaque échec. Pour la mutation, la graine est dite au début et à la fin de la
sortie, dans le JSON de chaque tranche (`seed`, `round_seeds`) et dans le total (la graine de chaque
tranche, et la commande qui rejoue un mutant rouge).

**Rejouer un échec par sa graine** :
```bash
# une machine, ou un test de propriétés : CI=true (le profil de la CI) et la même base que l'exécution
# rejouée — ici aucune (GLORFINDEL_INVARIANT_DB non posée)
CI=true EREGION_HYPOTHESIS_SEED=570502938 GLORFINDEL_INVARIANT_EXAMPLES=10000 python -m pytest tests/unit/test_invariants.py -q
# un mutant, ses tours sur les mêmes graines (la ligne « replay » du total la donne toute faite)
python scripts/mutation_check.py --only M38 --seed 845608059 --examples 500 --rounds 2
```
La graine fixe la génération, pas ce qui la précède : Hypothesis rejoue d'abord la base des séquences en
échec (la phase *reuse*). Une exécution rejouée avec une autre base, ou en local sans `CI=true` (le
profil `default` lit alors `.hypothesis/` pour les tests de propriétés), peut tirer autre chose : la base
de la nuit (`GLORFINDEL_INVARIANT_DB`, le cache `invariants-db-`) telle qu'elle était, ou aucune. Chaque
exécution de pytest tire sa graine : la nuit, la machine Azure et la machine AWS ont chacune la leur,
dite à la fin de leur étape. L'entrée `seed` d'un dispatch d'`invariants.yml` (avec le patch des
workflows) rejoue la machine dont c'est la graine ; l'autre tourne sur cette graine aussi, pas sur la
sienne de la nuit. Le budget (`GLORFINDEL_INVARIANT_EXAMPLES`, `--examples`) et la longueur des
séquences doivent être ceux de l'exécution rejouée : la graine fixe le tirage, pas son nombre.
`EREGION_HYPOTHESIS_SEED=draw` tire
une graine où que ce soit ; `EREGION_HYPOTHESIS_SEED=profile` garde la manière d'Hypothesis même là où
l'exécution tirerait. `--hypothesis-seed=N` ne sert pas sous `CI=true` : mesuré, la dérandomisation
passe avant elle (et, lu dans le code d'Hypothesis 6.170, elle coupe la base des séquences en échec).

**Les mutants fragiles, chaque nuit** (MUT7, #699 ; décision de Jonathan du 10/11). Le soir de la
0.5.9, la porte a été retenue cinq fois, un mutant après l'autre (M21, M606, M09, M13, M33). Seule une
machine des invariants les tue, et certains tirages de la graine les laissent passer. On les découvrait
le soir de la release. `.github/workflows/mutants-night.yml` (« Fragile mutants », `schedule` à 01:07
UTC chaque nuit, ou un dispatch) les cherche avant. Il lance `scripts/mutation_night.py` sur la part de
la nuit, à 500 séquences (le budget de la porte) et sur trois graines tirées, puis dit pour chaque
mutant `CAUGHT n/n`, `flaky` ou `SURVIVES`. Un mutant fragile (`flaky` ou `SURVIVES`, hors des survivants
connus) ouvre l'issue « Mutation : Mnn échappe à une graine de la machine des invariants », ou commente
celle qui est ouverte. L'issue donne ses graines et la commande qui le rejoue. Le run est rouge quand une
issue s'ouvre, ou quand la nuit n'a rien mesuré : le code non muté rouge sur une graine, ou une partie
qui ne collecte aucun test. `notify.yml` l'annonce dans `#ci`. Le remède est décrit dans
[preuves.md](design/preuves.md), « Les mutants fragiles, de la nuit à la séquence figée ».
- **La liste** (`python scripts/mutation_night.py --list`, rien de mesuré) : chaque mutant compté dont la
  cible atteint le test qui fait tourner une machine (Azure, AWS, celle de `test_recovery_watch.py`).
  Sur l'arbre du 10/11 (a1f1860c, après MUT9), il y en a 241. Pour 42 d'entre eux, la cible ne fait
  tourner que la machine (`alone`). Pour 199, elle a aussi des tests fixes (`beside`) : ces tests passent
  d'abord, une fois, et s'ils attrapent le mutant, la machine n'est pas lancée sur lui (sauf s'ils tirent
  au hasard ou font courir des fils : 45 d'entre eux, dont la cible entière tourne alors sur chaque
  graine).
- **La rotation** : la nuit d'un mutant ne dépend que de son identifiant (crc32 de l'id, modulo 7).
  Chacun est donc mesuré une fois en sept nuits, et un mutant ajouté ou retiré n'en déplace aucun autre.
  `--part auto` prend la nuit de la date UTC. Le prix de cette stabilité : des nuits inégales (de 24 à
  47 mutants le 10/11).
- **Le budget de minutes** (estimé sur les durées de la porte, `scripts/mutants/durations.json`, mesurées
  à deux tours de la cible entière : un majorant). Entre 22 et 136 min de runner par nuit pour les
  mutants à trois graines, environ 590 min sur la semaine. S'y ajoutent les runs non mutés : chaque
  machine sur chaque graine, puis les tests fixes de la part une fois, soit environ 25 min de runner par
  nuit. À quatre jobs sur un runner de 4 vCPU, une nuit prend de 15 à 45 min de mur, sous une borne de
  120 min, sur un seul runner. Un dépôt public ne paie pas ses minutes de runner standard. **Estimé, pas
  mesuré** : la première semaine de nuits donnera les vraies durées (l'artefact `mutants-night` garde le
  JSON de chaque nuit 14 jours, avec ses secondes par mutant).
- **Rejouer** : la ligne `replay` d'un mutant fragile, ou son issue, donne la commande de la porte sur la
  graine où il a survécu ; `again` redonne la mesure de la nuit entière.
```bash
python scripts/mutation_check.py --only M21 --seed 89917386 --examples 500 --rounds 1     # comme la porte
python scripts/mutation_night.py --only M21 --seed 89917386 --seeds 3 --examples 500     # comme la nuit
```
- **Le workflow est poussé par Jonathan** : l'App des sessions n'a pas le droit Workflows. Son patch
  (`mutants-night.yml` et sa ligne dans `notify.yml`) accompagne la PR de MUT7. Sans lui,
  `tests/unit/test_mutation_night.py` saute les tests du workflow, et `tests/unit/test_workflows.py`
  n'admet le droit `issues: write` de son job `issues` que s'il est là. Ce job n'a ni checkout ni action,
  son texte est fixe, il ne tourne que sur un `schedule` ou un dispatch, et il vérifie la forme de ce
  que la nuit a dit avant de s'en servir.

**Un contre-exemple de la nuit d'invariants, son issue** (NGT1, #1310 ; décision de Jonathan du 29/11 :
« Oui, dans la 0.7 »). Les nuits des 27 et 28/11 ont trouvé deux contre-exemples, I11 et I7 ; on ne les a
vus qu'à la porte de la 0.6.14 (dixième passe, P10-2). `scripts/nightly_invariants.py` lit une nuit
d'`invariants.yml` après ses deux machines : les jobs du run, puis le journal de chaque job qui n'est pas
vert (`gh api …/actions/jobs/<id>/logs`), étape par étape (celle de `tests/unit/test_invariants.py`,
Azure, et celle de `test_invariants_aws.py`, AWS).
Le script lit le journal avec `--allow-escape-sequences` (CI15, #1732), réessaie sans l'option si
`gh` ne la reconnaît pas et retire les séquences d'échappement et caractères de contrôle avant le classement.
- **La classe d'un rouge**, lue dans le journal : `counterexample` (la propriété d'un invariant cassée,
  `AssertionError: I7: …` : l'invariant nommé), `error` (la machine a levé autre chose, un plantage du
  produit ou du faux : le type de l'exception nommé ; aussi à côté d'un invariant, une sous-exception d'un
  groupe ou un autre test du fichier qui plante), `timeout` (l'étape ou le job coupé par sa borne,
  le terrain de CI13 : pas d'issue), `other` (rouge hors des propriétés : l'installation, la collecte,
  un processus tué : pas d'issue). Défaut du produit, de l'oracle ou du faux : c'est le tri d'un humain,
  l'issue le dit. La ligne `| Explanation:` de la phase `explain` d'Hypothesis n'est pas une exception
  (NGT2b, #1945). Un job qui n'a pas réussi, d'un nom ni d'une machine ni des autres jobs de la nuit
  (`issues`, la fusion des bases), est dit non lu par son nom, sortie 1 : un job de machine renommé dans
  le workflow ne laisse pas compter une nuit rouge comme verte ; un job réussi, quel que soit son nom, est
  passé.
- **Une issue par invariant et par classe** (`counterexample`, `error`) : ouverte tant qu'aucune ne l'est,
  sinon l'issue ouverte est commentée. Une nuit suivante n'en ouvre jamais une de plus. L'issue porte
  l'invariant, sa classe, la machine et le système, la graine Hypothesis et le nombre de séquences, la
  commande qui la rejoue (`CI=true EREGION_HYPOTHESIS_SEED=<graine> GLORFINDEL_INVARIANT_EXAMPLES=<n>
  python -m pytest <fichier> -q -s` : sur un poste, seule la graine compte, avec le nombre de séquences de
  la nuit), le lien du run et son commit. La base des nuits (les séquences en échec, le cache
  `invariants-db-`) n'est rejouée que par un dispatch d'`invariants.yml` sur GitHub, avec `seed` et
  `examples` : il restaure la dernière, que les jobs Linux enregistrent (depuis le workflow
  de NGT2, #1953 : chaque tranche la sienne, puis le job `database` les deux ensemble). Sa clé est dans son corps (`<!-- eregion-invariant-night: {...} -->`) : seule
  une issue ouverte du bot (`github-actions[bot]`) est lue, une clé d'une autre forme ignorée ; une issue
  fermée ne compte plus, et le contre-exemple revenu après son correctif en ouvre une nouvelle.
- **Les deux tranches de Linux** (NGT2, #1941 ; le workflow, #1953) : le script lit chaque job de la nuit,
  `invariants (ubuntu-latest, slice 1)`, `slice 2` et macOS ; le même invariant rouge dans plusieurs n'ouvre
  qu'une issue, et ne compte qu'une fois dans la semaine par système. Un rouge d'une machine bornée par
  son budget porte la graine de son lot et sa taille : la commande de l'issue rejoue ce lot seul, sauf
  un rouge venu de la base (la phase `reuse` d'Hypothesis, par laquelle chaque lot commence), que seule
  la base rejoue (un dispatch). Une graine donnée à un dispatch rejoue la tranche 1 et macOS ; la
  tranche 2 tire la sienne (la même que par un tirage égal, environ une chance sur 10⁹ ; un de ses lots
  sur la graine d'un lot de la tranche 1, de l'ordre d'une chance sur 10⁷ : au plus 10 × 10 paires de
  lots de 500 par machine, et ce lot seul rejoué).
- **Neutre** : rien du texte libre du journal n'est écrit, seulement ce dont la forme est vérifiée
  (l'identifiant d'un invariant, le type d'une exception, une graine, un nombre, la machine, le système),
  le lien du run et le texte fixe autour. Chaque texte est relu avant d'être écrit : ni adresse, ni GUID,
  ni chemin Azure, ni e-mail, ni la clé d'un autre workflow (`eregion-pip-audit`) ; sinon il n'est pas
  écrit. `--dry-run` lit GitHub et n'y écrit rien : il dit ce qu'il ouvrirait ou commenterait.
- **L'ordre et la sortie** : la nuit, puis la semaine, puis les issues ouvertes, puis les écritures. Une
  semaine illisible laisse écrire les issues de la nuit, qui disent la semaine non lue ; des issues
  ouvertes illisibles n'en écrivent aucune, pour n'en doubler aucune. Sortie 1 : une réponse de GitHub
  d'une forme inattendue (un run qui n'est pas d'`invariants.yml`, un JSON qui n'est pas un objet, un job
  sans son id) ; sortie 2 : un appel à GitHub raté (le run, le journal d'un job, la semaine, les issues,
  une écriture), dry-run compris. Ce qui peut se faire est fait.
- **Le compte des rouges de la semaine, par classe** : les nuits planifiées des 7 derniers jours (les
  runs à la main n'y sont pas), chaque classe avec ses nuits et ce qui a cassé, dans le résumé du job et
  dans chaque issue ou commentaire. `python scripts/nightly_invariants.py week --repo OWNER/NAME` le dit
  seul, sans rien écrire. **Ce que CI13 ne couvre pas** : CI13 fait qu'une nuit dise sa graine dès le
  début et, avant sa borne, où tourne sa machine ; il agit dans une nuit, n'ouvre rien et ne compte rien.
  NGT1 lit les nuits après coup, range chaque rouge dans sa classe, ouvre ou commente l'issue d'un
  contre-exemple, et compte les classes d'une nuit à l'autre : trois nuits coupées de suite, comme du 18
  au 20/11, se voient comme telles, sans issue.
- **Le workflow est poussé par Jonathan** : l'App des sessions n'a pas le droit Workflows. Jonathan
  a appliqué le patch préparé par NGT1 (PR #1476). NGT1b a retiré le patch du dépôt une fois appliqué.
  Le patch ajoute le job `issues` dans `invariants.yml`, après les deux machines (`needs: invariants`,
  `!cancelled()`), sur un `schedule` ou un dispatch seulement, qui n'écrit que sur un `schedule` (un
  dispatch passe `--dry-run`). **Les droits que demande son jeton** : `contents: read` (son checkout, sans
  garder le jeton : `persist-credentials: false`), `actions: read` (les jobs et les journaux du run, les
  runs de la semaine), `issues: write` (ouvrir, commenter) ; rien d'autre, et le job des machines garde
  `contents: read`. `.github/CODEOWNERS` a aussi la ligne du script que ce job lance
  (`tests/unit/test_codeowners.py` l'exige d'un job qui écrit). `tests/unit/test_workflows.py` exige ce
  job et n'admet le droit `issues: write` d'`invariants.yml` que pour lui, à sa forme
  (`check_invariant_issues`) ; `tests/unit/test_nightly_invariants.py` vérifie le workflow tel qu'il est
  (le job des machines sans droit à lui, le script couvert par CODEOWNERS). Son jeton a sa ligne au
  registre des identités (`workflow:invariants.yml:issues:issues`, `docs/design/identites.md`, §4). Le script, ses tests et les patchs de `docs/patches/` sont des rails de la nuit : `night_guard.py` ne
  fusionne jamais seul un changement qui les touche (`docs/sessions.md`, « La nuit »).

**Si elle est rouge.**
- **Un vrai rouge** (un invariant, un mutant qui survit hors de la liste connue, un test) : la release
  attend. On le corrige par un lot, qui tue le mutant par un test ou écrit sa raison si elle est vraie
  (`EQUIVALENT`, `MULTI-HOST`, `TIMING`), puis la PR de version se refait sur `main`.
- **Une panne de GitHub sur un job qui bloque** (un job annulé à sa borne, un runner Linux jamais pris) :
  « Re-run failed jobs » ne relance que les jobs rouges, pas la batterie entière. C'est Jonathan qui le
  fait : l'App n'a qu'*Actions* en lecture. Un téléchargement (les verrous, Terraform et ses providers,
  le modèle de ChromaDB) est déjà retenté trois fois dans le job (CI8, « Ce que la CI retente ») : un
  rouge qui reste après ses trois tentatives est une vraie panne du réseau. Les tests, la mutation et
  les invariants ne sont jamais retentés.
- **Un macOS rouge, annulé, sans runner ou encore en cours** ne rend pas la porte rouge et ne la retient
  pas (CI10b) : il se lit dans le résumé du run, et un vrai rouge macOS se corrige par un lot, comme sur
  `main` et la nuit (CI5).
- **À mesurer au premier run réel** : la conclusion du run quand le job macOS, qui a `continue-on-error`,
  est **annulé** (à sa borne, ou faute de runner) plutôt que rouge. Le cas rouge laisse le run vert (c'est
  ce que fait `continue-on-error`). Le cas annulé n'est pas mesuré. Si GitHub conclut alors le run
  `cancelled`, `release-draft` le refuse. Le recours est que Jonathan relance le seul job macOS
  (« Re-run failed jobs »).

---

## Les journaux d'activité et d'Entra ID au banc (ID1, #281)

AL1 (le journal d'activité) et C2 (Entra ID) sont livrés en détection seule, et **aveugles** sans
deux paramètres de diagnostic : leurs tables (`AzureActivity`, `AuditLogs`,
`AADServicePrincipalSignInLogs`) n'arrivent dans le workspace du banc (`law-celebrimbor-amonsul`) que
par eux, et ils ne vivent pas dans le groupe du banc — l'un sur l'**abonnement**
(`infra/terraform/activity_log.tf`), l'autre sur le **tenant** Entra ID
(`infra/terraform/entra_logs.tf`). Le Terraform est désactivé par défaut ; ce qui suit se fait avec
Jonathan.

**Sur le banc, les deux paramètres sont allumés : le journal d'activité depuis le 05/11, Entra ID
au plus tard le 06/11** (ID1, 05–06/11 : `docs/glorfindel.md`, « La carte se range sur ce qu'elle
vise ») :
- le journal d'activité du 05/11 a donné la mesure de l'hypothèse A2 (AL2, #598 ;
  `docs/glorfindel.md`, « Les points de restauration ») ;
- six cartes, du plan de contrôle et d'Entra ID, se sont rangées sur bree les 05 et 06/11, sans la
  viser (AL1c, #597) ;
- les cartes d'Entra ID sont arrivées dans Discord le 06/11 (C2b, #607 ; le CHANGELOG de la 0.5.8).

Le reste de cette section n'est pas mesuré en entier : chaque hypothèse garde son statut, et la
mesure complète ferme ID1 avec la 0.6.0 (`ROADMAP.md`, « ID1 allumé et mesuré »). Les noms sont
ceux du banc ; `<…>` est à remplacer, rien de réel dans ce dépôt.

### Ce que le Terraform pose, et sous quelle variable

| Variable (`terraform.tfvars`) | Ressource | Catégories | Tables (lues par) |
|---|---|---|---|
| `activity_log_enabled = true` | `azurerm_monitor_diagnostic_setting.activity_log` (`diag-celebrimbor-activity`), sur l'abonnement du provider | `Administrative` | `AzureActivity` (les 3 règles d'AL1) |
| `entra_logs_enabled = true` | `azurerm_monitor_aad_diagnostic_setting.entra` (`diag-celebrimbor-entra`), sur le tenant du provider | `AuditLogs`, `ServicePrincipalSignInLogs` | `AuditLogs` (3 règles de C2), `AADServicePrincipalSignInLogs` (`entra-sp-unusual-signin`) |

- **Désactivées par défaut**, dans `terraform.tfvars` (ignoré par git) : jamais dans `config.yaml`
  (suivi, public — un fork qui applique enverrait les journaux de son tenant), jamais en `-var` d'une
  commande (le prochain apply sans lui retirerait le paramètre).
- **Instance canonique seule** (workspace Terraform `default`) : une autre instance ne les pose pas,
  et le plan le dit (`check "diagnostic_settings_on_the_canonical_instance"`).
- **Rien d'autre** : `Security` (Defender for Cloud), `SignInLogs`, `NonInteractiveUserSignInLogs`,
  `ManagedIdentitySignInLogs` ne sont lues par aucune règle. `tests/unit/test_bench_logs.py` vérifie
  que les catégories envoyées sont exactement celles que lisent les règles livrées ; un lot qui lira
  une autre table ajoutera sa catégorie avec sa règle.
- Le contrat planifié contre un faux azurerm, sans Azure : `terraform -chdir=infra/terraform test`
  (`infra/terraform/tests/diagnostic_settings.tftest.hcl`, après un `init -backend=false`). La CI
  le lance à chaque PR (job `terraform-test`, CI4).

### Les droits

| Paramètre | Qui l'applique | Droit | Source |
|---|---|---|---|
| Abonnement | l'opérateur sous `az login` (le Makefile ne passe que `ARM_SUBSCRIPTION_ID` : azurerm prend la CLI) | **Monitoring Contributor** sur l'abonnement (ou un rôle qui le contient) : `Microsoft.Insights/DiagnosticSettings/*`, et `Microsoft.OperationalInsights/workspaces/sharedKeys/action` pour le workspace | [Monitoring Contributor](https://learn.microsoft.com/azure/role-based-access-control/built-in-roles/monitor), [rôles d'Azure Monitor](https://learn.microsoft.com/azure/azure-monitor/roles-permissions-security) |
| Tenant | l'opérateur sous `az login`, **rôle d'Entra actif** | **Administrateur de la sécurité** (« the least privileged role required to configure diagnostic settings »), ou Administrateur général — un rôle d'Entra, pas un rôle Azure sur l'abonnement. Un principal de service demanderait `Contributor` à la portée `/providers/Microsoft.aadiam`, attribué par un administrateur à l'accès élevé à la racine : ne pas le faire, appliquer sous `az login` | [Entra : accès aux journaux](https://learn.microsoft.com/entra/identity/monitoring-health/howto-access-activity-logs), [paramètres de diagnostic d'Entra](https://learn.microsoft.com/entra/identity/monitoring-health/howto-configure-diagnostic-settings), documentation du provider azurerm (`monitor_aad_diagnostic_setting`) |
| Lecture (Glorfindel, Imladris compris) | — | rien de plus : `Log Analytics Reader` sur le workspace ; aucun droit sur Entra ID | |

Licence : la page des licences d'Entra donne « Audit logs : Yes » et « Sign-in logs : Yes » pour
Entra ID **Free** ([licences](https://learn.microsoft.com/entra/fundamentals/licensing), « Microsoft
Entra monitoring and health ») ; ce qu'exige l'**envoi** des connexions des principaux de service vers
un workspace n'y est pas dit. La doc d'AL1 et de C2 supposait P1 ou P2 : hypothèse E2. **Ce que le
banc en a lu** : les connexions arrivent (des lignes d'`AADServicePrincipalSignInLogs` pour le canari,
le 11/11 : CAN3, #673), sur un tenant sans P2 (`AadPremiumLicenseRequired`, le 06/11 : IDI1p, #618).
Qu'il soit aussi sans P1 n'a pas été lu : « aucune licence » reste à lire.

### Le coût

| Table | Prix | Volume attendu sur le banc | Par mois |
|---|---|---|---|
| `AzureActivity` | **gratuite** : « There are no data ingestion charges for activity logs » ([journal d'activité](https://learn.microsoft.com/azure/azure-monitor/fundamentals/activity-log)) ; table exclue de la facturation ([coût des journaux](https://learn.microsoft.com/azure/azure-monitor/logs/cost-logs), `_IsBillable` faux) | quelques centaines d'opérations par jour | 0 |
| `AuditLogs` | Analytics Logs : **2,99 USD le Go** en West Europe (2,63 EUR), au-delà des 5 premiers Go du mois par compte de facturation | ~2 Ko par événement ; 50 à 500 événements par jour sur un tenant de banc → 0,1 à 1 Mo/jour | < 0,10 USD |
| `AADServicePrincipalSignInLogs` | idem | ~11,5 Ko par connexion ; 100 à 1 000 connexions de principaux par jour (console, bot, watch locale, Annatar, CI ; un jeton vit environ une heure) → 1 à 12 Mo/jour | < 1 USD |
| Rétention | 31 jours inclus ; au-delà 0,13 USD le Go par mois (West Europe) | le workspace garde 30 jours (`log_retention_days`) | 0 |

Sources : l'API publique des prix d'Azure, lue le 30/10/2026
(`https://prices.azure.com/api/retail/prices`, `serviceName eq 'Log Analytics'`, `westeurope` :
« Analytics Logs Data Ingestion » 2,99 USD au-delà de 5 Go, « Analytics Logs Data Retention » 0,13
USD le Go par mois ; francecentral 2,76 et 0,12) ; la [page des prix d'Azure
Monitor](https://azure.microsoft.com/pricing/details/monitor/) (« The first 5 GB/month per billing
account in this tier are free », « 31 days – data ingested into Analytics Logs ») ; les tailles par
événement : [Entra, options d'intégration](https://learn.microsoft.com/entra/identity/monitoring-health/concept-log-monitoring-integration-options-considerations)
(« Audit log events use around 2 KB », « Sign-in log events use on average 11.5 KB »). Les volumes
du banc sont une **estimation** : la mesure (requête `Usage`, ci-dessous) la remplace après 24 h,
puis 7 jours. Total attendu : moins de 2 USD par mois.

### Avant le plan (lecture seule, par Jonathan)

```bash
az account show --query "{tenant:tenantId, user:user.name, type:user.type}" -o table   # le tenant et l'identité que prendra Terraform
env | grep '^ARM_CLIENT' || echo "pas de principal : azurerm prendra az login"        # rien attendu
az monitor diagnostic-settings subscription list -o table                              # ≤ 4 déjà ; aucun n'envoie Administrative à law-celebrimbor-amonsul
az rest --method GET --url "https://management.azure.com/providers/microsoft.aadiam/diagnosticSettings?api-version=2017-04-01-preview" \
  --query "value[].{name:name, ws:properties.workspaceId}" -o table                    # les paramètres du tenant déjà là
```

À trancher **avant** l'apply d'Entra : le paramètre envoie les journaux de **tout le tenant** de
l'abonnement du banc (celui du provider), pas seulement ceux du banc. Un tenant de test dédié
demanderait un banc dans ce tenant ; s'il n'y en a pas, c'est le tenant de l'abonnement, ou rien.

### Activer, vérifier le plan, appliquer

```bash
# 1. Dans infra/terraform/terraform.tfvars (persistant, ignoré par git) — l'un, l'autre, ou les deux :
#      activity_log_enabled = true
#      entra_logs_enabled   = true
TF_CLI_ARGS_plan=-no-color make celebrimbor-logs-plan  # plan ciblé : ces deux paramètres seuls (lecture seule)
make celebrimbor-logs-up YES=1      # une fois le plan relu
```

`celebrimbor-logs-plan` / `-up` planifient et appliquent avec `-target` sur les deux paramètres, rien
d'autre du banc : une dérive en attente sur le baseline n'y passe pas. Instance `default` seulement :
une autre est refusée avant tout appel. **Le plan doit montrer**, et rien d'autre :
- `data.azurerm_subscription.current[0]` lu (journal d'activité seulement) ;
- `+ azurerm_monitor_diagnostic_setting.activity_log[0]` : `name = "diag-celebrimbor-activity"`,
  `target_resource_id = "/subscriptions/<…>"`, `log_analytics_workspace_id` qui finit par
  `/workspaces/law-celebrimbor-amonsul`, un seul `enabled_log { category = "Administrative" }` ;
- `+ azurerm_monitor_aad_diagnostic_setting.entra[0]` : `name = "diag-celebrimbor-entra"`, le même
  workspace, deux `enabled_log` : `AuditLogs`, `ServicePrincipalSignInLogs` ;
- `Plan: 1 to add` (ou 2), `0 to change, 0 to destroy`, et l'avertissement de Terraform sur le
  ciblage (« Resource targeting is in effect ») — attendu. La ligne `Plan:` se lit sans couleur
  (`TF_CLI_ARGS_plan=-no-color`, en tête de ce document).

Un changement sur `azurerm_log_analytics_workspace.celebrimbor` ou sur le groupe (leurs dépendances,
une dérive de tags en attente) : **s'arrêter**, et le traiter à part par `make celebrimbor-plan`.

**Revenir en arrière** : la variable à `false` (ou la ligne retirée), puis `make
celebrimbor-logs-plan` — il doit montrer `1 to destroy` (ou 2) sur ces ressources seules — et `make
celebrimbor-logs-up YES=1`. Les lignes déjà ingérées restent jusqu'à la fin de la rétention (30
jours). `make celebrimbor-down CONFIRM=default` les retire aussi, avec le reste.

**Les premières lignes** : « within 90 minutes » après la création d'un paramètre (Azure Monitor,
[paramètres de diagnostic](https://learn.microsoft.com/azure/azure-monitor/data-collection/diagnostic-settings)) ;
pour Entra, « up to three days for the logs to start appearing » ([Entra](https://learn.microsoft.com/entra/identity/monitoring-health/howto-configure-diagnostic-settings)).
Attendre `AzureActivity | take 1` et `AuditLogs | take 1` non vides avant les opérations de test.

**Ce qu'Imladris verra aussitôt** : la watch hébergée lit ce workspace ; chaque vraie opération du banc
devient une carte `control_plane_change` (un apply Terraform qui écrit le NSG, une attribution de
rôle, une sauvegarde si l'hypothèse A2 se vérifie) et chaque événement d'Entra retenu une carte
`identity_change` — jamais une action (détection seule, deux verrous). Une fois Entra activé, chaque
carte `identity_change` sur une action d'administration de **tout le tenant** part dans Discord,
avec l'UPN de l'acteur. Le paramètre lui-même
(`Microsoft.Insights/diagnosticSettings/write`) n'est lu par aucune règle ; le prochain
`celebrimbor-up` qui réécrit le NSG du banc, si.

### Les opérations de test

Chacune est connue, réversible, et défaite aussitôt. Noter l'heure UTC juste avant chacune
(`date -u +%FT%TZ`) : c'est le T0 de la latence de bout en bout.

**Droits des opérations de test — à vérifier avant de commencer**, pour ne pas s'arrêter au milieu
avec une application et un identifiant déjà créés :
- **C2** : Administrateur général actif ; ou bien Administrateur d'application cloud pour le
  consentement (`az ad app permission admin-consent` : « You must login as a global
  administrator » dans l'aide d'`az`, un rôle d'administration des applications suffit au
  portail) et Administrateur de rôle privilégié pour attribuer Security Reader ; plus le droit
  d'enregistrer une application (les utilisateurs du tenant l'ont par défaut ; sinon Développeur
  d'applications).
- **AL1** : `Contributor` sur `rg-celebrimbor` suffit pour la règle de NSG, l'instantané, la
  sauvegarde et le point de restauration d'AL2 ; l'attribution de `Reader` demande User Access Administrator ou Owner sur ce groupe.

**C2 — Entra ID, d'abord** (dans le tenant tranché ; l'application de test sert aussi à AL1) :

```bash
APP=$(az ad app create --display-name eregion-id1-test --query appId -o tsv)          # « Add application »
APPOBJ=$(az ad app show --id "$APP" --query id -o tsv)                                 # pour le retrait définitif
SP=$(az ad sp create --id "$APP" --query id -o tsv)                                    # « Add service principal »
# entra-credential-added (T1098.001) : un certificat ajouté, valable 7 jours, sa clé gardée hors du dépôt en 0600.
# Un certificat plutôt qu'un secret : la connexion ci-dessous ne met que le chemin du fichier dans la ligne de
# commande, jamais la clé (un secret passé à `az login -p` serait visible par `ps`, az ne le lit pas d'un fichier).
PEM=$(az ad app credential reset --id "$APP" --append --create-cert --display-name id1 \
  --end-date "$(date -u -d '+7 days' +%Y-%m-%d)" --query fileWithCertAndPrivateKey -o tsv)
mv "$PEM" ~/.eregion-id1.pem && chmod 600 ~/.eregion-id1.pem
# entra-app-consent (T1528) : User.Read de Microsoft Graph (identifiants publics de Graph), puis le consentement d'administrateur
az ad app permission add --id "$APP" --api 00000003-0000-0000-c000-000000000000 --api-permissions e1fe6dd8-ba31-4d61-89e7-88639da4683d=Scope
az ad app permission admin-consent --id "$APP"
# entra-privileged-role-assigned (T1098.003) : Security Reader (un rôle qu'Entra marque privilégié, en lecture) au principal de test
RID=$(az rest --method GET --url "https://graph.microsoft.com/v1.0/roleManagement/directory/roleDefinitions?\$filter=displayName eq 'Security Reader'" --query "value[0].id" -o tsv)
ASSIGN=$(az rest --method POST --url https://graph.microsoft.com/v1.0/roleManagement/directory/roleAssignments \
  --body "{\"principalId\":\"$SP\",\"roleDefinitionId\":\"$RID\",\"directoryScopeId\":\"/\"}" --query id -o tsv)
az rest --method DELETE --url "https://graph.microsoft.com/v1.0/roleManagement/directory/roleAssignments/$ASSIGN"
# entra-sp-unusual-signin (T1078.004) : une connexion du principal, dans une config az jetable (ton az login n'est pas touché).
# Selon la version d'az : --certificate <fichier> (récente) ou -p <fichier> (ancienne) — le chemin, pas la clé.
AZURE_CONFIG_DIR=$(mktemp -d) sh -c 'az login --service-principal -u "$0" --certificate ~/.eregion-id1.pem --tenant <tenant> --allow-no-subscriptions -o none; rm -rf "$AZURE_CONFIG_DIR"' "$APP"
```

`entra-sp-unusual-signin` ne voit qu'un principal **qui a un historique** (vu au moins 3 jours de sa
base de 14 jours, la dernière heure exclue) : la connexion ci-dessus, une fois par jour depuis le poste
pendant au moins 3 jours, puis une fois depuis une autre adresse (Cloud Shell, le fichier `.pem` copié
le temps de la connexion, puis `rm ~/.eregion-id1.pem` dans Cloud Shell : son `$HOME` persiste sur
Azure Files) — c'est celle-là qui fait la carte. Le certificat expire au bout de 7 jours ;
pour une base plus longue, en ajouter un autre (une carte `entra-credential-added` de plus, attendue).

**AL1 — le journal d'activité** (sur le groupe du banc) :

```bash
# nsg-change-outside-glorfindel (T1562.007) : une règle de refus inoffensive, puis retirée → 2 opérations
az network nsg rule create -g rg-celebrimbor --nsg-name nsg-celebrimbor -n id1-test-deny --priority 4000 \
  --direction Inbound --access Deny --protocol Tcp --source-address-prefixes 203.0.113.0/24 --destination-port-ranges 9
az network nsg rule delete -g rg-celebrimbor --nsg-name nsg-celebrimbor -n id1-test-deny

# role-assignment-write (T1098.003) : Reader sur le groupe du banc au principal de test d'Entra ($APP, ci-dessus)
RG_ID=$(az group show -n rg-celebrimbor --query id -o tsv)
az role assignment create --assignee "$APP" --role Reader --scope "$RG_ID"
az role assignment delete --assignee "$APP" --role Reader --scope "$RG_ID"

# snapshot-by-unexpected-caller (T1578.001) : un instantané du disque de données de gondolin, un accès de téléchargement
DISK=$(az disk show -g rg-celebrimbor -n disk-celebrimbor-gondolin-data --query id -o tsv)
az snapshot create -g rg-celebrimbor -n snap-id1-test --source "$DISK" --incremental true -o none
az snapshot grant-access -g rg-celebrimbor -n snap-id1-test --duration-in-seconds 600 -o none   # l'URL SAS n'est pas affichée
az snapshot revoke-access -g rg-celebrimbor -n snap-id1-test
az snapshot delete -g rg-celebrimbor -n snap-id1-test

# Hypothèse A2 : une sauvegarde Azure Backup à la demande de gondolin (ce que fait l'action `snapshot` de Glorfindel)
az backup item list -g rg-celebrimbor -v rsv-celebrimbor-erebor --backup-management-type AzureIaasVM -o table
az backup protection backup-now -g rg-celebrimbor -v rsv-celebrimbor-erebor --backup-management-type AzureIaasVM \
  -c <conteneur de la liste> -i <élément de la liste> --retain-until <jj-mm-aaaa, dans 2 jours>
```

**AL2 — `restorepoint-by-unexpected-caller` (T1578.001, T1530), la preuve au banc.** Deux temps,
chacun avec son attendu sur Imladris :

1. **La sauvegarde à la demande ci-dessus (`backup-now`) : aucune carte** de cette règle — ses
   lignes `RESTOREPOINTS/WRITE` et `RETRIEVESASURIS` sont celles d'Azure Backup, exclu par
   l'identifiant public de son application. Attendre la fin de son job avant le second temps
   (`az backup job list -g rg-celebrimbor -v rsv-celebrimbor-erebor -o table`, statut
   `Completed`) : Azure refuse deux points de restauration simultanés d'une même VM.
2. **Un point de restauration de gondolin fait à la main, puis l'accès à son disque, puis le
   retrait : deux cartes** `control_plane_change` (`RESTOREPOINTS/WRITE`, puis
   `DISKRESTOREPOINTS/BEGINGETACCESS`), sous ton identité, non attribuées ; la collection, la
   révocation et les retraits n'en font aucune.

```bash
# AL2, temps 2 — tout est réversible et défait à la fin du bloc.
VM=$(az vm show -g rg-celebrimbor -n vm-celebrimbor-gondolin --query id -o tsv)
LOC=$(az vm show -g rg-celebrimbor -n vm-celebrimbor-gondolin --query location -o tsv)
az restore-point collection create -g rg-celebrimbor --collection-name rpc-al2-test --source-id "$VM" -l "$LOC" -o none
az restore-point create -g rg-celebrimbor --collection-name rpc-al2-test -n rp-al2-test -o none     # la carte RESTOREPOINTS/WRITE
# S'il échoue sur l'agent de la VM (cohérence applicative, le défaut) : la même ligne avec --consistency-mode CrashConsistent.
# L'accès de téléchargement au disque de données de ce point (la carte DISKRESTOREPOINTS/BEGINGETACCESS). Aucune
# commande az ne fait RETRIEVESASURIS (az restore-point n'a ni grant-access ni SAS) : l'accès disque par disque, par
# l'API publique, est la même sortie. Sa réponse, qui porterait l'URL SAS, n'est jamais affichée (-o none ;
# l'opération est asynchrone, az rest n'attend pas son résultat).
DRP=$(az restore-point show -g rg-celebrimbor --collection-name rpc-al2-test -n rp-al2-test \
  --query "sourceMetadata.storageProfile.dataDisks[0].diskRestorePoint.id" -o tsv)
az rest --method post --url "https://management.azure.com${DRP}/beginGetAccess?api-version=2023-04-02" \
  --body '{"access":"Read","durationInSeconds":600}' -o none
sleep 60
az rest --method post --url "https://management.azure.com${DRP}/endGetAccess?api-version=2023-04-02" -o none   # l'accès révoqué
az restore-point collection delete -g rg-celebrimbor --collection-name rpc-al2-test --yes      # la collection et son point
```

Puis, sur les lignes : la requête de la règle (« Chaque règle voit son opération », ci-dessous)
rend les deux opérations du temps 2 et aucune de la sauvegarde ; la requête AL2 (« Les
hypothèses », ci-dessous) montre l'appelant de chaque opération. Si une ligne de la sauvegarde
porte un autre `appid` que `262044b1-e2ce-469f-a196-69ab7ada62d3` (hypothèse ID1-A9), la sauvegarde
fait une carte : ne pas changer la règle à la main, le dire à la session Glorfindel avec la sortie
de la requête.

L'attribution de rôle et la règle de NSG n'ont pas besoin de Glorfindel. La règle `id1-test-deny`
n'est pas dans le Terraform du banc : retirée aussitôt (sinon le prochain `celebrimbor-up` la
retirerait). Facultatif, avec Jonathan, coûteux : un `glorfindel restore` de gondolin (hypothèse A3,
~20 min, la VM désallouée) ; une isolation puis une levée de gondolin par une watch locale (hypothèse
A4) — jamais par Imladris, qui est en lecture seule.

**Le retrait — un seul bloc**, à la fin des mesures, **ou dès un abandon en cours de route** (chaque
ligne tolère ce qui n'a pas encore été créé ; dans un nouveau shell, `APP` est retrouvée par son nom
exact ; dans Cloud Shell, s'il a servi, `rm ~/.eregion-id1.pem` aussi) :

```bash
# Ce qui ne dépend pas de l'application : le snapshot (l'accès SAS révoqué d'abord), la règle de NSG
az snapshot revoke-access -g rg-celebrimbor -n snap-id1-test 2>/dev/null
az snapshot delete -g rg-celebrimbor -n snap-id1-test 2>/dev/null
az network nsg rule delete -g rg-celebrimbor --nsg-name nsg-celebrimbor -n id1-test-deny 2>/dev/null
# AL2 : l'accès au disque du point révoqué, puis la collection et son point
DRP=$(az restore-point show -g rg-celebrimbor --collection-name rpc-al2-test -n rp-al2-test \
  --query "sourceMetadata.storageProfile.dataDisks[0].diskRestorePoint.id" -o tsv 2>/dev/null)
[ -n "$DRP" ] && az rest --method post --url "https://management.azure.com${DRP}/endGetAccess?api-version=2023-04-02" -o none
az restore-point collection delete -g rg-celebrimbor --collection-name rpc-al2-test --yes 2>/dev/null
# L'application, retrouvée par son nom exact (--display-name filtre par « commence par »)
APP=${APP:-$(az ad app list --filter "displayName eq 'eregion-id1-test'" --query "[0].appId" -o tsv)}
if [ -n "$APP" ]; then
  APPOBJ=${APPOBJ:-$(az ad app show --id "$APP" --query id -o tsv)}
  SP=${SP:-$(az ad sp show --id "$APP" --query id -o tsv 2>/dev/null)}
  az role assignment delete --assignee "$APP" --scope "$(az group show -n rg-celebrimbor --query id -o tsv)" 2>/dev/null
  # Security Reader (ou tout rôle d'annuaire) encore attribué au principal : retiré explicitement
  if [ -n "$SP" ]; then
    for a in $(az rest --method GET --url "https://graph.microsoft.com/v1.0/roleManagement/directory/roleAssignments?\$filter=principalId eq '$SP'" --query "value[].id" -o tsv); do
      az rest --method DELETE --url "https://graph.microsoft.com/v1.0/roleManagement/directory/roleAssignments/$a"
    done
  fi
  for k in $(az ad app credential list --id "$APP" --cert --query "[].keyId" -o tsv); do
    az ad app credential delete --id "$APP" --key-id "$k" --cert
  done
  for k in $(az ad app credential list --id "$APP" --query "[].keyId" -o tsv); do
    az ad app credential delete --id "$APP" --key-id "$k"
  done
  az ad app delete --id "$APP"                       # l'application et son principal
  # Retrait définitif de l'application et du principal : sinon restaurables 30 jours, avec leurs identifiants.
  [ -n "$APPOBJ" ] && az rest --method DELETE --url "https://graph.microsoft.com/v1.0/directory/deletedItems/$APPOBJ"
  [ -n "$SP" ] && az rest --method DELETE --url "https://graph.microsoft.com/v1.0/directory/deletedItems/$SP" 2>/dev/null
fi
rm -f ~/.eregion-id1.pem
```

### Les requêtes de mesure

Dans le workspace du banc (portail : Logs), ou depuis le poste :
`az monitor log-analytics query -w <customerId de law-celebrimbor-amonsul> --analytics-query "<requête>" --timespan P1D -o table`
(une extension d'`az`, installée au premier appel). Le `--timespan` borne ce que la requête peut lire :
il doit couvrir son `ago(…)` le plus long — `P1D` pour les requêtes sur un jour, `P7D` pour le coût
sur une semaine, `P15D` pour les règles (la base de connexions remonte à 14 jours).

**Chaque règle voit son opération** — la requête de la règle, **telle qu'écrite** :

```bash
rule() { python -c "import sys,yaml; print(next(r['query'] for r in yaml.safe_load(open('glorfindel/rules/azure/detection_rules.yaml'))['rules'] if r['name']==sys.argv[1]))" "$1"; }
for r in nsg-change-outside-glorfindel role-assignment-write snapshot-by-unexpected-caller \
         run-command-by-glorfindel-outside-isolation restorepoint-by-unexpected-caller \
         run-command-by-external-caller bastion-shareable-link-created \
         entra-credential-added entra-app-consent entra-privileged-role-assigned entra-sp-unusual-signin; do
  # P15D : la base d'entra-sp-unusual-signin lit ago(14d) .. ago(1h) ; chaque règle borne elle-même sa fenêtre
  echo "== $r"; az monitor log-analytics query -w <customerId> --analytics-query "$(rule $r)" --timespan P15D -o table
done
```

Attendu : au moins une ligne par opération de test (`entra-sp-unusual-signin` après les 3 jours de
base), et sur Imladris la carte correspondante (`control_plane_change`, `identity_change`) ;
`glorfindel rules check --live` sur Imladris dit `ok` pour les onze. `run-command-by-glorfindel-outside-isolation`
(SID1) ne fait **aucune** carte pour une isolation de gondolin par Imladris (sa coupure des sessions), ni pour
un Run Command de l'opérateur ou d'Annatar (une autre identité) ; sa requête montre pourtant leurs lignes.
`run-command-by-external-caller` (AL3) ne fait, elle non plus, aucune carte pour la coupure des sessions
d'Imladris — mais **une carte `high` pour chaque Run Command de l'opérateur ou d'Annatar** (tout appelant
externe, aucune exclusion livrée : décision du 17/11, à affiner sur ce premier relevé), réussi ou refusé ;
`bastion-shareable-link-created` (AL3), une carte pour chaque lien partageable de Bastion, la VM d'un autre
abonnement sur son groupe.

**La latence, de l'événement à l'ingestion** (le T0 noté donne le bout en bout ; la carte d'Imladris
ajoute l'intervalle de la règle, 60 s pour AL1, 120 à 300 s pour C2 ; `--timespan P1D`) :

```kusto
AzureActivity
| where TimeGenerated > ago(6h)
| where OperationNameValue has_any ("SECURITYRULES", "ROLEASSIGNMENTS", "SNAPSHOTS", "BEGINGETACCESS", "RUNCOMMAND", "RESTOREPOINTS")
| extend Ingested = ingestion_time(), Delay_s = datetime_diff('second', ingestion_time(), TimeGenerated)
| project TimeGenerated, Ingested, Delay_s, OperationNameValue, ActivityStatusValue, CorrelationId
| order by TimeGenerated asc
```

```kusto
union withsource=Table AuditLogs, AADServicePrincipalSignInLogs
| where TimeGenerated > ago(6h)
| where tostring(TargetResources) has "eregion-id1-test" or tostring(InitiatedBy) has "eregion-id1-test"
     or ServicePrincipalName == "eregion-id1-test"
| extend Delay_s = datetime_diff('second', ingestion_time(), TimeGenerated)
| project Table, TimeGenerated, Ingested = ingestion_time(), Delay_s, OperationName, Category, Result, IPAddress, CorrelationId
| order by TimeGenerated asc
```

Sur 24 h, toute la table (le p95 contre `expected_latency_s` des règles : 1 200 s pour AL1, 1 800 s
pour C2 ; `--timespan P1D`) :

```kusto
union withsource=Table AzureActivity, AuditLogs, AADServicePrincipalSignInLogs
| where TimeGenerated > ago(1d)
| extend Delay_s = datetime_diff('second', ingestion_time(), TimeGenerated)
| summarize Rows = count(), p50 = percentile(Delay_s, 50), p95 = percentile(Delay_s, 95), Max = max(Delay_s) by Table
```

**Le coût** (après 24 h, `--timespan P1D` ; puis 7 jours, `ago(7d)` et `--timespan P7D` ; `Quantity` en Mo) :

```kusto
Usage
| where TimeGenerated > ago(1d)
| where DataType in ("AzureActivity", "AuditLogs", "AADServicePrincipalSignInLogs")
| summarize MB = sum(Quantity), BillableMB = sumif(Quantity, IsBillable == true) by DataType
```

**Les hypothèses** (une requête chacune, ci-dessous ; `--timespan P1D`) :

```kusto
// A2, A3 : qui fait les snapshots et les accès de téléchargement (Azure Backup, un restore) ?
AzureActivity
| where TimeGenerated > ago(1d)
| where OperationNameValue has_any ("SNAPSHOTS", "BEGINGETACCESS", "RECOVERYSERVICES", "RESTOREPOINTS")
| extend CallerAppId = tostring(parse_json(Claims).appid)
| summarize Ops = make_set(OperationNameValue), Rows = count() by Caller, CallerAppId, ResourceProviderValue

// AL2 (ID1-A9, ID1-A10) : l'appelant d'Azure Backup sur les lignes de la sauvegarde du 05/11 (22:40 UTC ; --timespan
// P30D, la rétention du workspace) — puis, la même requête sur l'heure du temps 2, le point fait à la main. La
// dernière ligne de chaque opération : son heure, son statut, et Named (false : une ligne nue, qui ne nomme personne)
AzureActivity
| where TimeGenerated between (datetime(2026-11-05T22:30:00Z) .. datetime(2026-11-05T23:30:00Z))
| where OperationNameValue has_any ("RESTOREPOINTS", "LISTSERVICESAS")
| extend CallerAppId = tostring(parse_json(Claims).appid),
         CallerObjectId = tostring(parse_json(Claims)["http://schemas.microsoft.com/identity/claims/objectidentifier"])
| extend AzureBackup = CallerAppId =~ "262044b1-e2ce-469f-a196-69ab7ada62d3" or Caller =~ "262044b1-e2ce-469f-a196-69ab7ada62d3"
| extend Named = isnotempty(Caller) or isnotempty(CallerAppId) or isnotempty(CallerObjectId)
| summarize Lines = count(), BackupLines = countif(AzureBackup), NamedLines = countif(Named),
            Statuses = make_set(ActivityStatusValue), Callers = make_set(Caller), AppIds = make_set(CallerAppId),
            ObjectIds = make_set(CallerObjectId), arg_max(TimeGenerated, ActivityStatusValue, Named)
            by CorrelationId, OperationNameValue
| order by OperationNameValue asc

// A5, A6 : les lignes d'une opération, et les identifiants de l'appelant tirés de Claims
AzureActivity
| where TimeGenerated > ago(6h)
| where OperationNameValue has_any ("SECURITYRULES", "ROLEASSIGNMENTS", "SNAPSHOTS")
| extend CallerAppId = tostring(parse_json(Claims).appid),
         CallerObjectId = tostring(parse_json(Claims)["http://schemas.microsoft.com/identity/claims/objectidentifier"])
| summarize Lines = count(), Statuses = make_set(ActivityStatusValue), Callers = make_set(Caller),
            AppIds = make_set(CallerAppId), ObjectIds = make_set(CallerObjectId) by CorrelationId, OperationNameValue

// E4, E5, E6 : les noms d'opérations et la forme de TargetResources / modifiedProperties
AuditLogs
| where TimeGenerated > ago(6h)
| where tostring(TargetResources) has "eregion-id1-test" or tostring(TargetResources) has "Security Reader"
| mv-expand T = TargetResources
| mv-expand P = T.modifiedProperties
| project TimeGenerated, OperationName, Category, Result, TType = tostring(T.type), TName = tostring(T.displayName),
          Prop = tostring(P.displayName), Old = tostring(P.oldValue), New = tostring(P.newValue), CorrelationId
```

### Les hypothèses à trancher

Chacune avec sa mesure et ce qui change selon le résultat. Un changement de règle ou d'adaptateur
est un lot de la session Glorfindel ; ID1 ne le fait pas.

| | Hypothèse (d'où) | Mesure | Si elle tient | Sinon |
|---|---|---|---|---|
| **D1** | L'apply de l'abonnement passe sous `az login` avec Monitoring Contributor (ou plus) | l'apply | rien | le rôle manquant, sur l'abonnement, pas plus |
| **D2** | Aucun paramètre de l'abonnement n'envoie déjà `Administrative` au workspace (5 au plus par ressource) | `az monitor diagnostic-settings subscription list` | apply | des lignes en double : retirer l'autre, ou ne pas appliquer celui-ci |
| **A1** | `AzureActivity` arrive en 3 à 20 min (Microsoft Learn), sous `expected_latency_s: 1200` et la fenêtre `ago(1h)` des règles d'AL1 | latence, p95 sur 24 h | rien | p95 > 20 min : relever `expected_latency_s` ; > 45 min : élargir la fenêtre |
| **A2** | Azure Backup (la sauvegarde planifiée, et l'action `snapshot` de Glorfindel) ne produit ni `SNAPSHOTS/WRITE` ni `BEGINGETACCESS` visibles dans le journal de l'abonnement (`snapshot-by-unexpected-caller`, `docs/azure.md`) | `backup-now`, la sauvegarde de la nuit, requête A2 | rien | une carte à chaque sauvegarde : exclure l'appelant d'Azure Backup (son `CallerAppId` mesuré), dans la couche du client ou dans la règle livrée — **mesuré le 05/11 : tient** (des points de restauration, `RESTOREPOINTS/WRITE` puis `RETRIEVESASURIS`, jamais d'instantané) ; mais un autre chemin s'ouvre, les URL SAS d'un point de restauration, lu par `restorepoint-by-unexpected-caller` (AL2, #598) |
| **A3** | Un `glorfindel restore` ne produit pas de `BEGINGETACCESS` sous l'identité de la console (sinon : `GlorfindelIdentity`, carte critique à chaque restore) | un restore (facultatif), requête A2 | rien | déclarer l'opération du restore dans les capacités, ou l'exclure pour l'identité de la console |
| **A4** | Les écritures de Glorfindel (isolation, levée) portent son `appid`/`oid` dans `Claims` et sont écartées | une isolation par une watch locale, requête A5 | rien | comparer `Caller`, `CallerAppId`, `CallerObjectId` à `GLORFINDEL_OWN_CALLERS` ; corriger la lecture de l'identité |
| **A5** | Une opération = plusieurs lignes (`Start`, `Accept`, `Success`) d'un même `CorrelationId` : une carte | requête A5 | rien | deux cartes pour une opération : revoir la clé de déduplication |
| **A6** | `Claims` porte `appid` et `objectidentifier`, pour un utilisateur comme pour un principal | requête A5 (`AppIds`, `ObjectIds` non vides) | rien | l'identité de Glorfindel n'est lue que par `Caller` : le dire dans l'adaptateur |
| **A7** | La requête de `run-command-by-glorfindel-outside-isolation` est acceptée telle quelle (`summarize arg_max(TimeGenerated, *), Started = min(TimeGenerated) by …`), et `Started` d'une coupure tombe dans `[coupure − 120 s, coupure + 420 s]` de l'heure notée dans l'état (`drains_at`) (SID1) | `glorfindel rules check --live` ; une isolation de gondolin par Imladris, puis la requête de la règle et l'état de la VM | rien | une requête refusée : la corriger ; hors de la fenêtre : relever `DRAIN_BEFORE_S`/`DRAIN_AFTER_S` (`own_run_command.py`) |
| **A8** | Une coupure des sessions est **une** opération Run Command (un `CorrelationId`), même quand le SDK réessaie (SID1 : une coupure pour une opération) | la même isolation, requête A5 sur `RUNCOMMAND` | rien | deux opérations pour une coupure : une carte critique à tort ; rattacher par l'heure seule, ou noter chaque essai |
| **ID1-A9** | Chaque opération d'une sauvegarde sur les points de restauration (`RESTOREPOINTS/WRITE`, `RETRIEVESASURIS`) nomme Azure Backup par l'identifiant public de son application, `262044b1-e2ce-469f-a196-69ab7ada62d3` (dans `Claims.appid` ou `Caller`), sur une ligne au moins, et aucune ne nomme un autre appelant (AL2) | requête AL2 sur les lignes du 05/11 (`BackupLines ≥ 1`, `Callers` et `AppIds` sans autre identifiant ; `Named` dit si la dernière ligne est nue — sans effet sur la règle, qui ne décide qu'avec une ligne nommée), puis le temps 1 : aucune carte | rien | une carte à chaque sauvegarde : la session Glorfindel corrige l'identifiant ou la forme de l'exclusion, sur la sortie de la requête |
| **ID1-A10** | Un accès au disque d'un point de restauration (`az rest … /beginGetAccess`) s'écrit `MICROSOFT.COMPUTE/RESTOREPOINTCOLLECTIONS/RESTOREPOINTS/DISKRESTOREPOINTS/BEGINGETACCESS/ACTION`, et un point fait à la main `…/RESTOREPOINTS/WRITE` sous l'identité de l'opérateur, nommée sur une ligne au moins (`NamedLines ≥ 1`, AL2) | le temps 2, requête AL2 sur son heure | deux cartes | un autre nom d'opération : la règle est aveugle à ce geste, la corriger |
| **E1** | L'apply du tenant passe sous `az login` avec Administrateur de la sécurité actif, sans rôle Azure à `/providers/Microsoft.aadiam` | l'apply | rien | poser le paramètre au portail (mêmes nom et catégories), puis `terraform import 'azurerm_monitor_aad_diagnostic_setting.entra[0]' /providers/Microsoft.AADIAM/diagnosticSettings/diag-celebrimbor-entra` |
| **E2** | `ServicePrincipalSignInLogs` s'envoie sans P1/P2 (la page des licences : Free « Yes ») — la doc de C2 supposait P1/P2 | l'apply, puis `AADServicePrincipalSignInLogs \| take 1` après la connexion du principal de test | corriger la doc de C2 (aucune licence) | retirer la catégorie, `entra-sp-unusual-signin` dite aveugle sans P1/P2 ; les trois autres règles gardent `AuditLogs` |
| **E3** | Entra arrive en quelques minutes (lots d'environ 5 min), sous `expected_latency_s: 1800` et `ago(1h)` | latence, p95 sur 24 h | rien | relever `expected_latency_s` ; élargir la fenêtre au-delà de 45 min |
| **E4** | Les noms d'opérations des règles (« Add service principal », « Update application – Certificates and secrets management », « Consent to application », « Add delegated permission grant », « Add app role assignment to service principal », « Add member to role ») | requête E4 | rien | une règle aveugle sur ce nom : la corriger |
| **E5** | `modifiedProperties` : `KeyDescription` (ancien et nouvel ensemble), `Role.DisplayName`, `ConsentAction.Permissions`, `ConsentContext.IsAdminConsent`, `ServicePrincipal.ObjectID` | requête E4 | rien | `entra-credential-added` filtre sur `KeyDescription` : un autre nom la rend aveugle ; les autres cartes perdent une précision |
| **E6** | Le consentement d'administrateur par `az` donne « Consent to application », ou seulement l'octroi, dont la cible serait Microsoft Graph (`entra.py`) | requête E4 | rien | la carte ne propose pas de blocage (déjà le cas) ; noter le nom réel |
| **E7** | `entra-sp-unusual-signin` se tait les 3 premiers jours, puis voit une adresse nouvelle d'un principal connu | la connexion du principal de test, 3 jours puis Cloud Shell | rien | lire la base (`history`), le seuil `MIN_BASELINE_DAYS` |
| **E8** | La connexion de l'identité managée d'Imladris n'est pas dans `AADServicePrincipalSignInLogs` (autre catégorie, non envoyée) | `AADServicePrincipalSignInLogs` sur 24 h | la limite reste écrite | ses connexions visibles : la marque `GlorfindelIdentity` les lit |
| **E9** | Le volume d'Entra reste sous 1 Go par mois | `Usage` à 24 h, à 7 jours | rien | au-delà : retirer `ServicePrincipalSignInLogs`, ou décider d'en payer le prix |

Non mesuré par ID1 : `Company Administrator` (l'ancien nom de Global Administrator) dans les journaux
— il faudrait attribuer Administrateur général à un principal de test.

**La suite, R2 (#79)** : R2 attend d'ID1 les trois tables alimentées sur le banc, leur latence mesurée
et ces hypothèses tranchées, pour que les techniques de Stratus Red Team jouées depuis Orodruin sur le
plan de contrôle et sur Entra aient une détection attendue — et qu'un raté y soit celui d'une règle,
pas d'un journal absent.

---

## L'identité de test du banc (IDI1, #546)

Une technique publique sur l'identité, à choisir, la prendra pour cible. Une identité d'Entra ID ne
porte pas de tag ARM : elle s'inscrit par **deux clés, une par plan** — les `tags` de l'application
dans Microsoft Graph (`eregion-target=celebrimbor`, `eregion-zone=bench`) **et** le groupe du banc qui
la nomme (`eregion-identities=<object id>`) — et passe la même garde qu'une VM (`docs/architecture.md`,
« Une identité d'Entra ID » ; `eregion_core/inscription.py`). Le Terraform est prêt, désactivé ; rien
ici n'a été planifié ni appliqué. Ce qui suit se fait avec Jonathan, `<…>` à remplacer, rien de réel
dans ce dépôt.

### Ce que le Terraform pose, et sous quelle variable

| Où | Variable | Ressource | Droit pour l'apply |
|---|---|---|---|
| `infra/orodruin` | `graph_read_enabled = true` | `azuread_app_role_assignment.graph_read`, un par rôle : les rôles d'application `Application.Read.All` et `RoleManagement.Read.Directory` de Microsoft Graph à l'identité d'Orodruin, en lecture seule | rôle d'Entra **Administrateur des rôles privilégiés** (ou Administrateur général) : un consentement d'administrateur |
| `infra/terraform` | `entra_test_identity_enabled = true` | `azuread_application.bench_test` (`app-celebrimbor-test`, mono-tenant, tags du banc, sans secret), `azuread_service_principal.bench_test`, et le tag `eregion-identities` sur `rg-celebrimbor` | créer une application : **Développeur d'applications** (ou plus) ; écrire les tags du groupe du banc |

- **Désactivées par défaut**, chacune dans un `terraform.tfvars` ignoré par git, jamais en `-var`
  d'une commande (le prochain apply sans lui retirerait ce qu'elle pose). Celebrimbor : instance
  `default` seule (le plan le dit sinon).
- **Le provider `azuread`** arrive avec ce lot dans les deux modules (verrouillé, CI4) : le premier
  `make celebrimbor-plan` ou `make orodruin-plan` l'installe ; il prend ton `az login`, jamais un
  principal.
- **Le contrat d'Orodruin** relit son jeton Graph à chaque démarrage : ces deux lectures, ou rien ;
  tout autre droit dans Graph, ou un rôle d'annuaire, le rend `passive`
  (`docs/design/orodruin-contract.md`, « IDI1 »).
- Contrats planifiés contre de faux providers : `infra/orodruin/tests/graph_read.tftest.hcl`,
  `infra/terraform/tests/entra_identity.tftest.hcl` (`terraform test`).

### Les gestes, dans l'ordre

```bash
# 0. Lecture seule : le tenant et l'identité que prendront les deux modules, et tes rôles d'Entra.
az account show --query "{tenant:tenantId, user:user.name, type:user.type}" -o table
az rest --method GET --url "https://graph.microsoft.com/v1.0/me/memberOf/microsoft.graph.directoryRole?\$select=displayName" \
  --query "value[].displayName" -o tsv        # Privileged Role Administrator (ou Global Administrator) attendu
                                              # — un rôle PIM éligible : l'activer d'abord

# 0 bis. FAIT le 05/11 (#559) : la mesure de `wids`, au premier orodruin-check après la v0.5.6, droit Graph
#        non déclaré — armed, aucune note graph : l'hypothèse APP_DEFAULT_WIDS tient. Depuis IDI1s, un `wids`
#        inconnu est passive, déclaré ou non ; à refaire seulement sur un nouvel Orodruin :
make orodruin-check                # armed attendu ; passive « graph_directory_role <valeur> » : un rôle d'annuaire
                                   # sur l'identité d'Orodruin — le retirer, s'arrêter ; « ⚠ graph_unreadable » :
                                   # le jeton Graph introuvable, seulement DIT tant que le droit n'est pas déclaré

# 1. Orodruin — la lecture de Graph, seule.
echo 'graph_read_enabled = true' >> infra/orodruin/terraform.tfvars   # ignoré par git
TF_CLI_ARGS_plan=-no-color make orodruin-plan  # doit montrer : data.azuread_application_published_app_ids.well_known[0]
                                   # et data.azuread_service_principal.msgraph[0] lus ;
                                   # + azuread_app_role_assignment.graph_read["Application.Read.All"] et
                                   #   ["RoleManagement.Read.Directory"] (principal_object_id = l'identité
                                   # d'Orodruin, output principal_id) ; Plan: 2 to add, 0 to change, 0 to destroy
make orodruin-lock                 # l'apply, sortie FERMÉE : son plan montré, relu, confirmé — jamais orodruin-up,
                                   # qui passe egress_locked=false (le premier apply, le temps d'installer Docker)
                                   # et rouvrirait la sortie d'Orodruin
                                   # jusqu'au geste 2, le contrat dit passive « graph_undeclared_right » : attendu,
                                   # un droit Graph que orodruin.env ne déclare pas encore

# 2. orodruin.env — ce que la garde sait avant de lire (sorties de Terraform, jamais dans le dépôt).
#    Nommer le tenant DÉCLARE le droit Graph : le contrat devient strict sur lui (eregion_core/orodruin.py).
terraform -chdir=infra/orodruin output -raw tenant_id              # → EREGION_TENANT_ID=
terraform -chdir=infra/orodruin output -raw operator_object_id     # → EREGION_OPERATOR_OBJECT_ID=
terraform -chdir=infra/orodruin output -raw protected_identities   # → EREGION_PROTECTED_IDENTITIES=
make orodruin-push REF=<le commit de main de ce lot, ou la release qui le porte>   # l'image et orodruin.env

# 3. Le contrat, relu : armed attendu.
make orodruin-check                # passive « graph_directory_role <valeur> » : un rôle d'annuaire posé sur l'identité
                                   # d'Orodruin (à retirer), ou une valeur par défaut changée par Microsoft — les
                                   # rôles d'application vont dans `roles`, pas dans `wids`. S'arrêter, comparer le
                                   # GUID à la liste des rôles intégrés, vérifier dans Graph qu'aucun rôle n'est
                                   # attribué à l'identité ;
                                   # passive « graph_unlisted_right » : un droit de plus dans Graph, le retirer ;
                                   # passive « graph_unreadable » : le droit déclaré, le jeton Graph introuvable

# 4. Celebrimbor — l'identité de test et la clé du groupe, seules.
echo 'entra_test_identity_enabled = true' >> infra/terraform/terraform.tfvars
TF_CLI_ARGS_plan=-no-color make celebrimbor-identity-plan  # doit montrer, et rien d'autre :
                                   # + azuread_application.bench_test[0] : display_name = "app-celebrimbor-test",
                                   #   sign_in_audience = "AzureADMyOrg", tags = ["eregion-target=celebrimbor", "eregion-zone=bench"],
                                   #   aucun password, aucun required_resource_access
                                   # + azuread_service_principal.bench_test[0]
                                   # ~ azurerm_resource_group.celebrimbor : tags = (known after apply) — toute la
                                   #   carte de tags du groupe, pas un seul « + » (mesuré le 06/11 : la valeur du tag
                                   #   ajouté n'est connue qu'à l'apply, Terraform montre alors toute la carte)
                                   # Plan: 2 to add, 1 to change, 0 to destroy ; « Resource targeting is in effect » attendu
make celebrimbor-identity-up YES=1 # une fois le plan relu

# 5. La garde, lue depuis Orodruin : l'identité de test est inscrite.
make orodruin-identity ID=$(terraform -chdir=infra/terraform output -raw entra_test_identity_object_id)
                                   # attendu : « non-destructive technique: allowed (zone bench) »,
                                   #           « destructive technique: allowed (zone bench) » ;
                                   # sur un tenant sans licence PIM (le banc), en plus (IDI1p) :
                                   #   « note — eligible roles: none can exist, the tenant has no PIM license
                                   #     (Graph: AadPremiumLicenseRequired) »
                                   # « refused — identity unreadable: GraphRefused: HTTP 400 <code> reading … » :
                                   #   une autre réponse de Graph, son code dit — s'arrêter et la lire
```

Un autre changement au plan d'une de ces étapes (une dérive des tags du groupe, une VM, le canal) :
**s'arrêter**, et le traiter à part (`make celebrimbor-plan`, `make orodruin-plan`).

**Ce que Glorfindel verra** : la création de l'application et de son principal, la pose du tag
(`AuditLogs`, `AzureActivity`) — des cartes `identity_change` et `control_plane_change`, jamais une
action, si les journaux d'ID1 sont activés.

**`orodruin-down` et le droit Graph** : tant que `graph_read_enabled = true`, détruire Orodruin retire
aussi ses deux rôles d'application de Graph — un `az login` Administrateur des rôles privilégiés (ou
général) est alors exigé, comme pour l'apply ; sinon, remettre d'abord `graph_read_enabled = false`
et `make orodruin-lock` sous ce rôle.

**Revenir en arrière** : `entra_test_identity_enabled = false`, puis `make celebrimbor-identity-plan`
(`2 to destroy, 1 to change`) et `make celebrimbor-identity-up YES=1` ; `graph_read_enabled = false`,
puis `make orodruin-plan` (`2 to destroy`) et `make orodruin-lock`. `make orodruin-kill` ne retire que
les attributions ARM d'Orodruin, pas son rôle dans Graph : le retirer ainsi, à part.

**Une identité privilégiée n'est jamais inscrite** (décision du 05/11) : un rôle d'annuaire actif ou
éligible, une appartenance à un groupe, un objet possédé, une permission d'application (aucune n'est
admise) — la garde le dit (`make orodruin-identity`). L'identité de test n'en a aucun ; ne lui en donner aucun.

**Mesuré le 05/11** (#559, geste 0 bis) : la valeur `wids` du jeton Graph d'Orodruin, droit Graph non
déclaré — `armed`, aucune note `graph` : absente, ou `APP_DEFAULT_WIDS`. IDI1s a rendu strict le cas non
déclaré : un `wids` inconnu est `passive` ; seul un jeton Graph introuvable reste dit sans déclaration
(un Orodruin sans droit Graph ne tombe pas, et l'absence de jeton n'est pas un privilège).

**Mesuré le 06/11** (geste 5, #618) : la lecture des rôles éligibles (PIM) sur le tenant du banc, sans
Entra ID P2 ni ID Governance. Graph répond `400`, corps `{"error":{"code":"AadPremiumLicenseRequired",
"message":"The tenant needs to have Microsoft Entra ID P2 or Microsoft Entra ID Governance license.",…}}`,
et `make orodruin-identity` refusait toute identité (« identity unreadable: RuntimeError: HTTP 400 reading
roleEligibilityScheduleInstances »). Sans cette licence, aucun rôle éligible ne peut exister (Microsoft,
« licensing fundamentals » d'Entra ID Governance : à son expiration, les attributions éligibles de rôles
d'Entra sont retirées). **Décision de Jonathan** (IDI1p) : cette réponse exacte — statut `400`, code
`AadPremiumLicenseRequired` comparé à l'identique, sur la seule lecture
`/roleManagement/directory/roleEligibilityScheduleInstances`, à sa première page — vaut « aucun rôle
éligible », et le verdict le dit (`note — eligible roles: none can exist, the tenant has no PIM license
(Graph: AadPremiumLicenseRequired)`). Tout autre échec reste un refus : un autre code, un autre statut, un
corps illisible, la même réponse sur une autre lecture, ou sur une page suivante après une première lue.
Un refus dit désormais le code d'erreur de Graph (`error.code`, filtré : lettres ASCII et `_` seuls, 64 au plus, sinon
rien). La même lecture vaut pour un utilisateur de test (`eregion_core.inscription user`) et pour le
contrat de l'exécuteur d'identité (`glorfindel identity-contract`, « L'exécuteur d'identité »). Il faut une
release qui porte IDI1p, puis `make orodruin-push REF=<cette release>` pour qu'Orodruin l'ait ; Imladris l'a par
son CD.

**À mesurer au banc** : le `wids` une fois les deux rôles d'application posés et le droit déclaré
(geste 3 : `armed` attendu) ; qu'`AzureActiveDirectory` couvre bien `graph.microsoft.com` depuis Orodruin (la
documentation des service tags le dit) ; le délai du jeton en cache après l'attribution (jusqu'à 24 h :
`make orodruin-check` peut dire l'ancien jeton) ; les tags d'une application lus par Graph tels que
Terraform les pose.

---

## Les utilisateurs de test du banc (IDI1b, #573)

L'exécuteur d'identité d'IR1 désactivera un **utilisateur de test** (décision du Q2), par un User
Administrator borné à une unité administrative du banc (`docs/design/reponse-identite.md`, §3.6). Un
utilisateur ne porte pas de tag : il s'inscrit par **deux moitiés** — l'**unité administrative
restreinte** du banc qui le tient (son id épinglé, jamais cherché par son nom) **et** l'attribut de
sécurité personnalisé `Eregion.eregionTarget=celebrimbor`, `Eregion.eregionZone=bench` sur lui — et passe
la même garde qu'une VM (`docs/architecture.md`, « Un utilisateur de test d'Entra ID » ;
`eregion_core/inscription.py`, `user_enrollment`). Le Terraform et le script sont prêts, désactivés ;
rien ici n'a été planifié ni appliqué. Ce qui suit se fait avec Jonathan, `<…>` à remplacer, rien de
réel dans ce dépôt.

**L'hypothèse 13, tranchée sur le fournisseur verrouillé** (`azuread` 3.10.0, `terraform providers
schema -json`, 05/11) : `azuread_administrative_unit` n'a pas d'argument pour une unité **restreinte**
(`isMemberManagementRestricted` : le modèle du SDK embarqué le connaît, la ressource ne le pose jamais),
et aucune ressource ne définit un ensemble d'attributs, une définition, ni la valeur d'un attribut sur
un utilisateur. Le fournisseur sait l'appartenance (`azuread_administrative_unit_member`) et un rôle à
la portée d'une unité (`azuread_directory_role_assignment`, `directory_scope_id`). Le reste passe par
l'API de Graph, sous ton `az login` :

| Quoi | La requête (`infra/terraform/scripts/entra_bench_unit.py`) | Ton rôle d'Entra |
|---|---|---|
| l'ensemble `Eregion` | `POST /directory/attributeSets` `{"id": "Eregion", …}` | Administrateur de définition d'attributs (au tenant) |
| ses deux définitions | `POST /directory/customSecurityAttributeDefinitions` `{"attributeSet": "Eregion", "name": "eregionTarget"` (ou `"eregionZone"`), `"type": "String", "isCollection": false, "status": "Available", …}` | Administrateur de définition d'attributs |
| l'unité restreinte | `GET /directory/administrativeUnits?$filter=displayName eq 'au-celebrimbor-bench'` d'abord, avant toute création, toutes ses pages lues (une unité de ce nom : refusé, son id dit ; une recherche qui ne peut pas finir : refusé, rien de créé), puis `POST /directory/administrativeUnits` `{"displayName": "au-celebrimbor-bench", "isMemberManagementRestricted": true, …}` — la restriction se fixe à la création, jamais après ; lue dans la réponse du `POST`, puis relue (restreinte, jamais `Dynamic`) | Administrateur des rôles privilégiés |
| l'attribut sur un utilisateur | `PATCH /users/<id>` `{"customSecurityAttributes": {"Eregion": {"@odata.type": "#Microsoft.DirectoryServices.CustomSecurityAttributeValue", "eregionTarget": "celebrimbor", "eregionZone": "bench"}}}`, puis relu | Administrateur d'attribution d'attributs, à la portée de l'ensemble `Eregion` |

La recherche par le nom, avant la création, n'est qu'un garde-fou contre une **seconde** unité : la
garde et l'exécuteur épinglent l'id, jamais ce nom. Elle se fait avant de rien créer (ni l'ensemble,
ni ses définitions), et la liste se lit en entier (PGN2b, #1574) : chaque page validée comme le dit
`eregion_core/next_link.py` (« La fin d'une liste paginée », `docs/azure.md`), ses suites suivies sur
l'hôte de Graph seul, chacune une fois, 20 au plus. Une suite qui n'est pas une adresse, une page
illisible, un 404, une erreur : « the search for a unit named au-celebrimbor-bench could not
finish », et rien n'est créé — jamais « aucune unité de ce nom » sur une liste lue en partie.
L'Administrateur général n'a pas, par défaut, de
droit sur les attributs de sécurité (doc) : les deux rôles d'attributs se donnent à ton compte (gestes
1 et 3). Un ensemble d'attributs et une définition **ne se suppriment pas** (une définition se
désactive) : ils vivent dans le tenant, hors de la stack jetable.

### Ce que le Terraform pose, et sous quelle variable

`infra/terraform/entra_bench_unit.tf`, dans `terraform.tfvars` (ignoré par git), jamais en `-var` :

| Variable | Ce qu'elle pose | Droit pour l'apply |
|---|---|---|
| `entra_bench_unit_enabled = true` + `entra_bench_unit_id = "<id>"` | l'unité, **lue** par son id (`data.azuread_administrative_unit.bench`), son id en sortie `entra_bench_unit_id` ; les utilisateurs de `entra_test_users` (défaut `["tuor"]` : `tuor.celebrimbor@<domaine initial>`), membres du tenant, sans rôle, sans groupe, sans licence, un mot de passe tiré à l'apply que personne ne connaît ; l'attribut sur chacun (`terraform_data.bench_test_user_attributes`, qui lance le script), **puis** son appartenance à l'unité ; la sortie `entra_attribute_set` (`Eregion`) | Administrateur des utilisateurs (créer, supprimer un utilisateur) ; Administrateur d'attribution d'attributs (l'attribut) ; Administrateur des rôles privilégiés (l'appartenance) |
| `entra_identity_executor_object_id = "<principal de l'exécuteur>"` (IR1b le crée) | trois rôles d'annuaire au principal de l'exécuteur, et aucun autre : **User Administrator à la portée de l'unité** (`/administrativeUnits/<id>`), **Directory Readers** au tenant (la doc l'exige pour qu'un principal se serve d'un rôle borné), **Attribute Assignment Reader** à la portée de l'ensemble `Eregion` (relire l'attribut, hypothèse 15) ; chaque modèle de rôle vérifié contre la liste du tenant au plan : un identifiant qui nomme un autre rôle arrête le plan | Administrateur des rôles privilégiés |

- **Instance `default` seule** (le plan le dit sinon) ; désactivé, rien n'est lu ni écrit dans le tenant.
- **Un utilisateur déjà dans l'unité n'est plus modifiable par Terraform** : l'unité est restreinte,
  un administrateur du tenant ne modifie plus ses membres. Changer son `display_name`, ou ce que
  `triggers_replace` suit (le banc, la zone : `assign` relancé), échouerait ; pour le changer, le
  retirer d'abord (`entra_test_users` sans lui, un apply), puis le recréer. `account_enabled` et le mot
  de passe sont ignorés (`ignore_changes`) : l'exécuteur d'IR1 désactive et réactive l'utilisateur, et
  un plan ne le réactive pas.
- Le mot de passe initial d'un utilisateur de test vit dans l'**état Terraform local** (sensible),
  jamais montré : une technique de R2 qui doit se connecter pose le sien.
- Contrat planifié contre de faux providers : `infra/terraform/tests/entra_bench_unit.tftest.hcl`
  (`terraform test`) ; le même lu dans les fichiers, les cibles et le script contre un faux `az` :
  `tests/unit/test_bench_users.py` ; la garde sur un faux Graph : `tests/unit/test_user_inscription.py`.

### Les gestes, dans l'ordre

```bash
# 0. Lecture seule : le tenant, l'abonnement courant d'az (celui du banc), tes rôles d'Entra.
az account show --query "{tenant:tenantId, sub:id, user:user.name, type:user.type}" -o table
az rest --method GET --url "https://graph.microsoft.com/v1.0/me/memberOf/microsoft.graph.directoryRole?\$select=displayName" \
  --query "value[].displayName" -o tsv
# attendu : Privileged Role Administrator (ou Global Administrator) et User Administrator — un rôle PIM
# éligible : l'activer d'abord
ME=$(az ad signed-in-user show --query id -o tsv)
role() {  # l'id d'un rôle d'annuaire intégré, par son nom affiché
  az rest --method GET --url "https://graph.microsoft.com/v1.0/roleManagement/directory/roleDefinitions?\$filter=displayName eq '$1'" --query "value[0].id" -o tsv
}

# 1. Attribute Definition Administrator, à ton compte, au tenant (définir l'ensemble et ses définitions).
az rest --method POST --url https://graph.microsoft.com/v1.0/roleManagement/directory/roleAssignments \
  --body "{\"principalId\": \"$ME\", \"roleDefinitionId\": \"$(role 'Attribute Definition Administrator')\", \"directoryScopeId\": \"/\"}"
# (un rôle tout juste donné peut mettre quelques minutes à valoir : az login à nouveau)

# 2. L'ensemble, ses définitions, l'unité : ce qui existe, ce qui serait créé (lecture seule).
make celebrimbor-unit-prepare      # attendu, la première fois : « + POST …/attributeSets », deux
                                   # « + POST …/customSecurityAttributeDefinitions », et
                                   # « + POST …/administrativeUnits {… "isMemberManagementRestricted": true} »
                                   # « une unité nommée au-celebrimbor-bench existe déjà (<id>) » : la relire
                                   # avec UNIT=<id> (geste 3), ne pas en créer une seconde
                                   # « … could not finish » : la recherche du doublon lue en partie,
                                   # rien de créé ; relancer
                                   # un 403 sur les attributs : le jeton d'az n'en porte pas les portées
                                   # (« À mesurer », ci-dessous), passer par le repli

# 3. Les créer. Une seule fois : sans UNIT, une seconde exécution est refusée (l'unité de ce nom).
make celebrimbor-unit-prepare YES=1
                                   # attendu : « ✓ l'unité restreinte <id> — à épingler … entra_bench_unit_id = "<id>" »
                                   # « … pas encore lisible : la relire … avec UNIT=<id> » : la réplication ;
                                   #   attendre une minute, relire (ci-dessous), ne rien créer d'autre
                                   # « … Graph la dit non restreinte » : ne pas l'épingler ; la relire avec
                                   #   UNIT=<id> ; relue non restreinte, la supprimer (Revenir en arrière)
cat >> infra/terraform/terraform.tfvars <<'TFVARS'
entra_bench_unit_enabled = true
entra_bench_unit_id      = "<l'id dit ci-dessus>"
TFVARS
make celebrimbor-unit-prepare UNIT=<l'id>   # relue : « = l'unité restreinte <id> », rien de créé
# Attribute Assignment Administrator, à ton compte, à la portée de l'ensemble seul (il existe maintenant) :
az rest --method POST --url https://graph.microsoft.com/v1.0/roleManagement/directory/roleAssignments \
  --body "{\"principalId\": \"$ME\", \"roleDefinitionId\": \"$(role 'Attribute Assignment Administrator')\", \"directoryScopeId\": \"/attributeSets/Eregion\"}"

# 4. Celebrimbor — les utilisateurs de test, leur attribut, leur appartenance, seuls.
TF_CLI_ARGS_plan=-no-color make celebrimbor-users-plan  # doit montrer, et rien d'autre :
                                   # data.azuread_administrative_unit.bench[0], data.azuread_domains.initial[0] lus
                                   # + azuread_user.bench_test["tuor"] : user_principal_name = "tuor.celebrimbor@<domaine initial>",
                                   #   account_enabled = true, aucun usage_location
                                   # + terraform_data.bench_test_user_attributes["tuor"]
                                   # + azuread_administrative_unit_member.bench_test["tuor"]
                                   # Plan: 3 to add, 0 to change, 0 to destroy ; « Resource targeting is in effect » attendu
make celebrimbor-users-up YES=1    # l'attribut se pose (« ✓ <id> : Eregion.eregionTarget=celebrimbor, … »), puis l'appartenance
                                   # un 403 sur le PATCH de l'attribut : l'apply s'arrête là — l'utilisateur
                                   # existe, sans attribut ni appartenance, et la garde le refuse (une moitié
                                   # manque) ; le repli (« À mesurer »), puis le même users-up : terraform_data
                                   # relance assign, puis l'appartenance. Ou le retirer : entra_test_users = [],
                                   # un users-up (il n'est pas dans l'unité, Terraform le supprime)

# 5. Ce qu'Entra en dit (lecture seule).
UNIT=$(terraform -chdir=infra/terraform output -raw entra_bench_unit_id)
USER_ID=$(terraform -chdir=infra/terraform output -json entra_test_user_object_ids | jq -r .tuor)
az rest --method GET --url "https://graph.microsoft.com/v1.0/directory/administrativeUnits/$UNIT?\$select=id,isMemberManagementRestricted,membershipType"
az rest --method GET --url "https://graph.microsoft.com/v1.0/directory/administrativeUnits/$UNIT/members?\$select=id,userPrincipalName"
az rest --method GET --url "https://graph.microsoft.com/v1.0/users/$USER_ID?\$select=id,customSecurityAttributes"

# 6. La garde, depuis ton poste, sous ton az login (Attribute Assignment Administrator lit l'attribut).
EREGION_TENANT_ID=$(az account show --query tenantId -o tsv) EREGION_OPERATOR_OBJECT_ID="$ME" \
  EREGION_BENCH_ADMIN_UNIT_ID="$UNIT" .venv/bin/python -m eregion_core.inscription user "$USER_ID"
                                   # attendu : « non-destructive technique: allowed (zone bench) »,
                                   #           « destructive technique: allowed (zone bench) » ;
                                   # sans licence PIM, en plus la note d'IDI1p (« note — eligible roles: none
                                   # can exist… », la section d'IDI1)
# La première fois, mesurer ce que transitiveMemberOf dit des unités d'un utilisateur — le refus d'un
# membre d'une autre unité en dépend (M4095) :
az rest --method GET --url "https://graph.microsoft.com/v1.0/users/$USER_ID/transitiveMemberOf?\$select=id" \
  --query "value[].{id:id, type:\"@odata.type\"}" -o table
                                   # attendu : l'unité $UNIT, de type #microsoft.graph.administrativeUnit ;
                                   # rien : ce refus ne tient pas (le dire, un lot de suite)

# 7. L'exécuteur d'IR1 : ce qu'il lit, et ses trois rôles. Dans son environnement (host.env sur Imladris,
#    posé par IR1b et IR1c, jamais dans le dépôt) :
terraform -chdir=infra/terraform output -raw entra_bench_unit_id    # → EREGION_BENCH_ADMIN_UNIT_ID=
terraform -chdir=infra/terraform output -raw entra_attribute_set    # → EREGION_IDENTITY_ATTRIBUTE_SET=
#    Quand IR1b a créé son principal, dans terraform.tfvars :
#    entra_identity_executor_object_id = "<principal de l'exécuteur>"
TF_CLI_ARGS_plan=-no-color make celebrimbor-users-plan  # + azuread_directory_role_assignment.identity_executor["user_administrator"] :
                                   #   directory_scope_id = "/administrativeUnits/<id>" ;
                                   # ["directory_readers"] : "/" ; ["attribute_assignment_reader"] : "/attributeSets/Eregion" ;
                                   # data.azuread_directory_role_templates.all[0] lu ; Plan: 3 to add
make celebrimbor-users-up YES=1
```

Un autre changement au plan d'une de ces étapes : **s'arrêter**, et le traiter à part
(`make celebrimbor-plan`).

**Ce que Glorfindel verra**, si les journaux d'ID1 sont activés : la création de l'unité et des
utilisateurs, l'entrée de chacun dans l'unité (`AuditLogs`, catégories `AdministrativeUnit`,
`UserManagement`), les rôles donnés à l'exécuteur et à ton compte (`RoleManagement`) — des cartes
`identity_change`, jamais une action.

**Revenir en arrière** :
- `entra_bench_unit_enabled = false`, puis `make celebrimbor-users-plan` (l'appartenance, les
  utilisateurs et les trois rôles de l'exécuteur à détruire) et `make celebrimbor-users-up YES=1`.
- **`make celebrimbor-down`**, tant que `entra_bench_unit_enabled = true`, détruit aussi les
  utilisateurs de test, leur appartenance et les trois rôles de l'exécuteur (le même droit que l'apply).
- **L'unité et l'ensemble survivent** au `down` comme à `entra_bench_unit_enabled = false` : ils ne
  sont pas dans l'état. L'unité se supprime à la main
  (`az rest --method DELETE --url https://graph.microsoft.com/v1.0/directory/administrativeUnits/<id>` ;
  ses protections peuvent mettre 30 minutes à se lever, doc) ; l'ensemble `Eregion` et ses définitions
  ne se suppriment pas, une définition se désactive :
  `az rest --method PATCH --url https://graph.microsoft.com/v1.0/directory/customSecurityAttributeDefinitions/Eregion_eregionTarget --body '{"status": "Deprecated"}'`.
- **Attribute Assignment Administrator** sert à chaque recréation d'un utilisateur (son attribut) : ne
  pas le retirer à ton compte tant que le banc vit. Attribute Definition Administrator peut se retirer
  une fois l'ensemble et ses définitions faits.

**Ce que la garde lit, et qui le lit** : l'utilisateur et ses attributs, ses appartenances (avec leur
type), ce qu'il possède, ses rôles d'application, ses rôles d'annuaire actifs et éligibles ; l'unité
épinglée, restreinte ou non, dynamique ou non (`membershipType`), et ses membres. **Les droits d'un
lecteur de service** (hypothèse) : `User.Read.All`, `AdministrativeUnit.Read.All`,
`CustomSecAttributeAssignment.Read.All` (ou Attribute Assignment Reader à la portée de l'ensemble
`Eregion`) et `RoleManagement.Read.Directory`. **Orodruin ne les tient pas** (son contrat n'admet que
`Application.Read.All` et `RoleManagement.Read.Directory`) : jusqu'à un lot de suite, la garde d'un
utilisateur se lit depuis ton poste (geste 6), et Orodruin refuserait tout utilisateur (une lecture
qui échoue). L'exécuteur d'IR1 les tiendra par ses rôles (geste 7).

**À mesurer au banc** :
- **le jeton d'Azure CLI porte-t-il les portées des attributs de sécurité**
  (`CustomSecAttributeDefinition.ReadWrite.All`, `CustomSecAttributeAssignment.ReadWrite.All`) ? Le
  client public d'az demande des portées fixes ; s'il ne les porte pas, les requêtes sur l'ensemble,
  les définitions et l'attribut prennent un 403 même avec les bons rôles. **Repli** : les mêmes
  requêtes (le tableau ci-dessus) par Microsoft Graph PowerShell
  (`Connect-MgGraph -Scopes "CustomSecAttributeDefinition.ReadWrite.All","CustomSecAttributeAssignment.ReadWrite.All"`,
  puis `Invoke-MgGraphRequest`), ou par Graph Explorer, en consentant ces portées pour ton compte.
  **L'état laissé par un 403** : au geste 3, rien de créé pour l'attribut (l'ensemble ou une définition
  manque, `prepare` le redit) ; au geste 4, un utilisateur sans attribut ni appartenance, que la garde
  refuse — le nettoyer par `entra_test_users = []` et un `users-up`, ou poser l'attribut par le repli
  et relancer le même `users-up` ;
- que Graph v1.0 accepte `isMemberManagementRestricted` à la création, et le rende dans la réponse du
  `POST` (sinon, `/beta`) ; qu'il rende `membershipType` (absent, la garde le lit comme assigné) ;
- le texte d'un 404 d'`az rest` (le script le reconnaît à « Not Found ») ; le délai avant qu'une unité
  créée soit lisible (4 lectures, 5 s entre chacune) ;
- qu'un Administrateur des rôles privilégiés ajoute un membre à une unité restreinte ; que l'attribut
  doive se poser avant l'appartenance (l'ordre suivi) ou non ;
- qu'un utilisateur supprimé juste après sa sortie de l'unité restreinte ne prenne pas un 403 (les
  protections tardent à se lever) : sinon, relancer le même apply un peu plus tard ;
- que le mot de passe tiré passe la politique du tenant ; qu'un rôle se donne à la portée
  `/attributeSets/Eregion` (hypothèse 15, pour toi au geste 3 et pour l'exécuteur au geste 7) ;
- que `transitiveMemberOf` d'un utilisateur liste ses unités (geste 6) : l'appartenance à l'unité du
  banc se lit sur l'unité et n'en dépend pas, mais **le refus d'un membre d'une autre unité, si** ;
- la licence P1 qu'exige un administrateur d'unité, pour un principal (hypothèse 14) ; la portée réelle
  de `User.RevokeSessions.All` sur les membres d'une unité restreinte (hypothèse 12).

---

## L'identité de lecture du banc (BRO1, #614)

**Décision de Jonathan (06/11).** Une session Claude « Banc » lit les détections et les rapports du banc
(du KQL sur le workspace Log Analytics du banc) sans lui demander chaque fois. Elle a sa propre
identité : **Log Analytics Reader sur le seul workspace du banc**, aucun droit d'écriture. Cette
identité ne sert jamais à un lot de code, seulement à la session Banc. Le Terraform est prêt et
désactivé ; rien ici n'a été planifié ni appliqué. `<…>` est à remplacer ; rien de réel dans ce dépôt.

### Le type d'identité, et pourquoi

| Forme | Ce qu'elle donne | Pourquoi pas, ou ce qu'elle coûte |
|---|---|---|
| **Une application, son principal, un certificat tiré sur ton poste** (retenue) | La clé privée ne quitte jamais ton poste et n'entre jamais dans l'état Terraform : seul le certificat **public** y passe. Durée courte (30 jours par défaut, 90 au plus). `az login --service-principal --certificate` la prend. Elle se révoque en retirant le certificat ou en désactivant le principal. | Un fichier de clé sur le disque, lisible par toute session qui tourne sous ton utilisateur Unix (comme la clé de l'App, SEC12) |
| Une application, son principal, un secret (`azuread_application_password`) | La forme la plus courte à écrire | Le secret serait en clair dans `infra/terraform/terraform.tfstate` (un état local, dans le dépôt, lisible par toute session) et dans le profil |
| Une identité managée | Aucun secret | Elle ne s'attache qu'à une ressource Azure ; un poste sous WSL n'en a pas |
| Un identifiant fédéré (OIDC) | Aucun secret | Il faut un émetteur de jetons, ce que ton poste n'a pas (c'est la forme de la CI, pour le canari) |
| Ton compte, avec un rôle de plus | Rien à créer | La session porterait tous tes droits |
| Un utilisateur d'Entra dédié | Une identité nommée | MFA, mot de passe, connexion interactive : rien qu'une session sache tenir seule |

### Ce que le Terraform pose (`infra/terraform/bench_reader.tf`)

| Variable (`terraform.tfvars`) | Ressource | Droit pour l'apply |
|---|---|---|
| `bench_reader_enabled = true` | `azuread_application.bench_reader` (`app-celebrimbor-bench-reader`, mono-tenant, aucune permission demandée, **aucun tag d'inscription** : ce n'est pas une cible, IDI1 ne la nomme jamais), `azuread_service_principal.bench_reader`, `azuread_application_certificate.bench_reader` (le certificat public, un seul bloc `CERTIFICATE`), `azurerm_role_assignment.bench_reader` (**Log Analytics Reader**, à la portée du **workspace** du banc seul) | créer une application : **Développeur d'applications** (ou plus) ; attribuer un rôle sur le workspace (Propriétaire ou Administrateur de l'accès utilisateur sur le groupe du banc, ce que l'apply du banc a déjà) |
| `bench_reader_certificate_file` (défaut `~/.config/eregion-banc/reader.crt`) | le fichier lu pour le certificat, et seulement quand le drapeau est levé | — |
| `bench_reader_certificate_end_file` (défaut `~/.config/eregion-banc/reader.end`) | la fin du certificat (RFC 3339, UTC), que `keygen` écrit ; posée comme `end_date` de l'identifiant | — |

- **Désactivée par défaut**, dans `terraform.tfvars` (ignoré par git), jamais en `-var` d'une commande.
  Instance `default` seule : une autre instance ne la pose pas, et le plan le dit.
- **Une clé privée collée à côté du certificat arrête le plan** avant d'entrer dans l'état :
  le fichier doit tenir un seul bloc `CERTIFICATE`, et rien d'autre. Le contenu du fichier est une
  valeur sensible : le diagnostic de la précondition ne le montre pas (avant la relecture, il
  l'affichait en entier ; le test `test_a_private_key_beside_the_certificate_is_never_shown_by_the_plan`
  le prouve hors ligne, quand `infra/terraform` est initialisé).
- **La fin de l'identifiant est celle du certificat**, posée explicitement (`end_date`) : sans elle,
  l'API en choisit une, « typiquement deux ans » selon le fournisseur azuread. Le plan s'arrête si
  `reader.end` manque, est illisible ou tombe à plus de 91 jours.
- **Aucun fournisseur nouveau** : azuread et azurerm sont déjà verrouillés (CI4). Le
  `.terraform.lock.hcl` ne change pas.
- **La sortie `bench_reader`** donne des identifiants seulement, sans secret : le tenant, l'application,
  le workspace (son GUID et son id ARM), le rôle et la fin du certificat. Elle vaut `null` quand le
  drapeau est baissé.
- Le contrat est planifié contre de faux providers dans `infra/terraform/tests/bench_reader.tftest.hcl`
  (`terraform test`). Les cibles `make` et le script sont testés dans `tests/unit/test_bench_reader.py`.

### Les gestes de Jonathan, dans l'ordre

```bash
# 0. Lecture seule : le tenant et le compte que prendra l'apply (un az login, jamais un principal).
az account show --query "{tenant:tenantId, user:user.name, type:user.type}" -o table

# 1. La paire, sur ce poste : la clé ne part jamais.
make celebrimbor-reader-key            # DAYS=30 par défaut, 90 au plus. Écrit ~/.config/eregion-banc/ (0700) :
                                       # reader.pem (la clé et son certificat, 0600), reader.crt (le certificat public, 0600),
                                       # reader.end (la fin du certificat, RFC 3339, 0600)

# 2. Le drapeau, persistant. Si terraform.tfvars a déjà une ligne bench_reader_enabled, la remplacer
#    (deux lignes pour la même variable : Terraform refuse le fichier).
grep -n '^bench_reader_enabled' infra/terraform/terraform.tfvars    # rien : ajouter ; une ligne : la remplacer
printf '\nbench_reader_enabled = true\n' >> infra/terraform/terraform.tfvars   # ignoré par git

# 3. Le plan, relu.
TF_CLI_ARGS_plan=-no-color make celebrimbor-reader-plan  # doit montrer ceci, et rien d'autre :
                                       # + azuread_application.bench_reader[0] : display_name = "app-celebrimbor-bench-reader",
                                       #   sign_in_audience = "AzureADMyOrg", sans tags ni required_resource_access
                                       # + azuread_service_principal.bench_reader[0]
                                       # + azuread_application_certificate.bench_reader[0] : type = "AsymmetricX509Cert",
                                       #   value = (sensitive value), end_date = le contenu de reader.end
                                       # + azurerm_role_assignment.bench_reader[0] : role_definition_name = "Log Analytics Reader",
                                       #   scope = "/subscriptions/<…>/resourceGroups/rg-celebrimbor/providers/
                                       #   Microsoft.OperationalInsights/workspaces/law-celebrimbor-<…>", principal_type = "ServicePrincipal"
                                       # Plan: 4 to add, 0 to change, 0 to destroy ; « Resource targeting is in effect » attendu

# 4. L'apply, une fois le plan relu.
make celebrimbor-reader-up YES=1

# 5. Le profil de la session Banc : des identifiants, aucun secret.
make celebrimbor-reader-profile        # ~/.config/eregion-banc/profile.env (0600)

# 6. Vérifier depuis ton terminal, en lecture seule : un seul rôle, sur le workspace, et rien d'autre.
terraform -chdir=infra/terraform output bench_reader        # client_id = "<…>", certificate_end_date = "<…>"
# 6a. Azure : l'abonnement du banc nommé (sans --subscription, az ne lit que son abonnement courant).
az role assignment list --assignee <client_id> --all --subscription <abonnement du banc> -o table
                                       # une ligne : Log Analytics Reader, scope …/workspaces/law-celebrimbor-<…>
for sub in $(az account list --query "[].id" -o tsv); do  # puis chaque abonnement que ton compte voit
  echo "$sub"; az role assignment list --assignee <client_id> --all --subscription "$sub" -o tsv
done                                   # rien, sauf la ligne ci-dessus sous l'abonnement du banc
# 6b. Entra (Graph, en lecture) : ce que ces six lectures montrent, et rien de plus — aucun rôle
#     d'application, aucune appartenance, aucun consentement délégué, aucun rôle d'annuaire, aucun
#     objet possédé, un seul identifiant.
SP=$(az ad sp show --id <client_id> --query id -o tsv)
az rest --method GET --url "https://graph.microsoft.com/v1.0/servicePrincipals/$SP/appRoleAssignments" --query "value" -o json
az rest --method GET --url "https://graph.microsoft.com/v1.0/servicePrincipals/$SP/transitiveMemberOf" --query "value" -o json
az rest --method GET --url "https://graph.microsoft.com/v1.0/servicePrincipals/$SP/oauth2PermissionGrants" --query "value" -o json
az rest --method GET --url "https://graph.microsoft.com/v1.0/roleManagement/directory/roleAssignments?\$filter=principalId eq '$SP'" --query "value" -o json
az rest --method GET --url "https://graph.microsoft.com/v1.0/servicePrincipals/$SP/ownedObjects" --query "value" -o json
                                       # cinq fois [] : une liste vide
#     Les identifiants, sur les deux objets (PAIR1 : un mot de passe posé sur le principal de service
#     échappe à « az ad app credential list », qui ne lit que l'application) :
Q='{secrets: passwordCredentials[].endDateTime, certificates: keyCredentials[].endDateTime}'
az ad app show --id <client_id> --query "$Q" -o json   # secrets [], certificates : une date, celle du certificat posé
az ad sp show --id <client_id> --query "$Q" -o json    # secrets [], certificates [] : rien sur le principal
# 6c. La fin de l'identifiant : celle du certificat, au jour près.
openssl x509 -enddate -noout -in ~/.config/eregion-banc/reader.crt   # notAfter=<…> GMT
cat ~/.config/eregion-banc/reader.end                                 # la même date, en RFC 3339 (Z)
                                       # certificate_end_date (6, ci-dessus) doit donner la même. Si elle diffère,
                                       # s'arrêter : Entra n'a pas pris la fin posée (« À mesurer au banc »)
```

Si le plan d'une de ces étapes montre un autre changement (une dérive du workspace ou du groupe),
**s'arrêter**, et le traiter à part avec `make celebrimbor-plan`.

**Ce que Glorfindel verra** (si les journaux d'ID1 sont activés ; sans eux, rien) : la création de
l'application et l'attribution du rôle, dans `AuditLogs` et `AzureActivity`. Ce sont des cartes
`identity_change` et `control_plane_change`, jamais une action. Deux cartes sont attendues, et
s'acceptent :
- **`entra-credential-added`** (T1098.001) à la création, puis à chaque rotation : chaque nouveau
  certificat est un identifiant ajouté à l'application ;
- **`entra-sp-unusual-signin`** (T1078.004) quand l'adresse publique du poste change (une autre box,
  un VPN, un partage de connexion), une fois que le principal a un historique (vu au moins 3 jours
  de sa base de 14). Les premiers jours, aucune carte de ce côté.

Pas d'exclusion dans la couche du client pour cette identité : ces cartes sont la trace qu'on attend
d'elle, et une carte qu'on n'attend pas (un certificat ajouté hors rotation, une connexion depuis
une adresse qui n'est pas la tienne) est exactement ce qu'il faut voir.

### La remise à la session Banc

La session ne lit jamais `.envrc`, `~/.config/eregion/`, `~/.config/eregion-agents/`, `~/.config/gh/` ni
`host.env`. On lui remet un dossier à part, **`~/.config/eregion-banc/`** (0700, à toi) :

| Fichier | Contenu | Droits |
|---|---|---|
| `reader.pem` | la clé privée et son certificat, ce que lit `az login --certificate` | 0600 |
| `reader.crt` | le certificat public, ce que lit Terraform | 0600 |
| `reader.end` | la fin du certificat (RFC 3339), ce que Terraform pose comme fin de l'identifiant | 0600 |
| `profile.env` | `EREGION_BANC_TENANT_ID`, `EREGION_BANC_CLIENT_ID`, `EREGION_BANC_WORKSPACE_ID` (GUID), `EREGION_BANC_WORKSPACE_RESOURCE_ID`, sans aucun secret | 0600 |
| `az/` | l'`AZURE_CONFIG_DIR` de la session : ses jetons, jamais ton `~/.azure` | 0700 |

Le script refuse un dossier ou un fichier lisible par d'autres.

**Le dossier de la session**, hors du dépôt : `~/eregion-banc/`. Lancée de là
(`cd ~/eregion-banc && claude --add-dir ~/eregion`), la session ne lit pas
`~/eregion/.claude/settings.local.json`. Elle n'a donc ni `EREGION_AGENT_SESSION` ni la config des
sessions (SEC12). **Elle n'est pas pour autant sans identité** : hors de ce bloc `env`, l'aiguilleur
`~/.local/bin/gh` retombe sur le `gh` du système, et `git` garde ta config globale (`docs/sessions.md`,
« Ce que la bascule ne ferme pas seule ») ; un `az` nu lit `~/.azure`, ton `az login`. **Sans les
variables ci-dessous, elle a tes identifiants** (GitHub, Azure) tant qu'ils sont sur le poste.
**Elle hérite aussi de l'environnement du shell qui la lance** : si `.envrc` y a été sourcé, elle a
`GLORFINDEL_AZURE_CLIENT_SECRET` et les autres secrets, des `ARM_*` (un `terraform` ou un SDK de la
session les emploie : le script ne les retire que pour son propre `az`), et un `GH_TOKEN` ou
`GITHUB_TOKEN` exporté passe outre `GH_CONFIG_DIR`. **Lance-la donc d'un terminal neuf, où `.envrc`
n'a jamais été sourcé** (ni `direnv` actif sur `~/eregion-banc/`). Avec les variables ci-dessous et
ce terminal neuf, elle n'a aucun de tes identifiants, hors ce qui reste ouvert (plus bas : un nom
qu'aucune vérification ne reconnaît, l'assistant de VS Code tant que ses variables ne sont pas
vidées, une clé SSH chargée dans un agent).

Le dossier contient un `.claude/settings.local.json` à lui. C'est **ton fichier** : une session ne
l'écrit pas, ce dépôt non plus. Remplace `<toi>` par ton utilisateur (des chemins absolus : le bloc
`env` ne développe pas `~`) :

```json
{
  "env": {
    "EREGION_BANC_SESSION": "1",
    "AZURE_CONFIG_DIR": "/home/<toi>/.config/eregion-banc/az",
    "GH_CONFIG_DIR": "/home/<toi>/eregion-banc/.gh-vide",
    "GIT_CONFIG_GLOBAL": "/home/<toi>/eregion-banc/.gitconfig",
    "GIT_TERMINAL_PROMPT": "0",
    "GIT_ASKPASS": "",
    "SSH_ASKPASS": ""
  },
  "permissions": {
    "deny": ["Bash(git push*)", "Bash(gh *)"]
  }
}
```

- `AZURE_CONFIG_DIR` : un `az` lancé dans la session prend les jetons de l'identité de lecture, jamais
  ton `~/.azure`. Le script le vérifie : `login`, `query`, `verify` et `logout` refusent si la
  variable ne nomme pas `~/.config/eregion-banc/az` ;
- `GH_CONFIG_DIR` : un dossier vide, à créer (`mkdir -m 700 ~/eregion-banc/.gh-vide`). `gh` n'y trouve
  aucun jeton, et échoue sur toute requête authentifiée ;
- `GIT_CONFIG_GLOBAL` : une config `git` sans assistant d'identifiants, à créer
  (`printf '[user]\n\tname = Session Banc\n\temail = banc@invalid\n[credential]\n\thelper =\n' > ~/eregion-banc/.gitconfig`) ;
  ta config globale n'est plus lue, et le `helper =` vide efface un assistant venu de la config du
  système (`/etc/gitconfig`) ;
- `GIT_TERMINAL_PROMPT=0` : `git` ne demande rien **dans le terminal**. Il ne ferme pas un assistant
  graphique : `git` appelle `GIT_ASKPASS` (ou `SSH_ASKPASS`) avant, et indépendamment de cette
  variable ;
- `GIT_ASKPASS` et `SSH_ASKPASS` vides : une session lancée d'un **terminal intégré de VS Code** en
  hérite (avec `VSCODE_GIT_IPC_HANDLE`), et VS Code sert alors l'identifiant par ta connexion GitHub.
  Vides, `git` les ignore ; un `push` en https échoue au lieu de passer ;
- les `deny`, en option : `git push` et `gh` refusés avant même de partir. Une ceinture : la session
  n'a rien à pousser.

**Au premier geste de la session**, vérifier les seuls noms des variables non vides (jamais les
valeurs) :

```bash
env | awk -F= '$2 != "" {print $1}' \
  | grep -E '^(ARM_|AZURE_|GH_|GITHUB_|VSCODE_GIT)|SECRET|TOKEN|ASKPASS|KEY|PASSWORD|WEBHOOK' \
  | grep -vE '^(CLAUDE_CODE_|ANTHROPIC_)'
                                       # AZURE_CONFIG_DIR et GH_CONFIG_DIR, rien d'autre
                                       # (CLAUDE_CODE_* et ANTHROPIC_* écartés : l'accès au modèle de la session)
```

Le script fait la même vérification, sur une liste plus courte : `login`, `query` et `verify`
refusent une session qui a hérité d'une variable `ARM_*`, `AZURE_*` (hors `AZURE_CONFIG_DIR`),
`GH_*` (hors `GH_CONFIG_DIR`), `GITHUB_*`, dont le nom contient `SECRET` ou `TOKEN` (hors
`CLAUDE_CODE_*` et `ANTHROPIC_*`, l'accès au modèle), ou d'un `GIT_ASKPASS`, `SSH_ASKPASS` ou
`VSCODE_GIT_*` non vide. Il en dit les noms, jamais les valeurs. `logout` reste permis : effacer les
jetons de la lecture ne coûte rien.

Ce qui reste ouvert :
- **un secret hérité du shell de lancement** sous un nom que ni le script ni la vérification ne
  reconnaissent : d'où le terminal neuf, plutôt que la liste ;
- **l'assistant d'identifiants de VS Code** : une session lancée d'un terminal intégré de VS Code
  hérite de son `GIT_ASKPASS` et de `VSCODE_GIT_IPC_HANDLE`. Les deux variables vides ci-dessus et
  le refus du script le ferment ; si un doute reste, lance la session d'un terminal hors de VS Code.
  Que VS Code serve l'identifiant **sans un clic** de ta part reste à mesurer ;
- **une clé SSH chargée dans un agent** (`SSH_AUTH_SOCK`) sert encore à `git push` en SSH. Le retrait
  de tes identifiants du poste (`docs/sessions.md`, « Retirer tes identifiants du poste des
  sessions ») le ferme ; la règle `deny` ci-dessus, en attendant.

La session lit le dépôt (les règles, les docs) par `--add-dir`. Son premier message :

> Tu es la session Banc d'Eregion. Lis ~/eregion/CLAUDE.md, puis ~/eregion/docs/operations.md,
> « L'identité de lecture du banc (BRO1, #614) ». Ton premier geste : la vérification des noms de ton
> environnement (« La remise à la session Banc »), `CLAUDE_CODE_*` et `ANTHROPIC_*` écartés ;
> autre chose qu'`AZURE_CONFIG_DIR` et `GH_CONFIG_DIR`, tu t'arrêtes et tu le dis. Tu lis les détections et les rapports du banc par
> `python3 ~/eregion/scripts/bench_reader.py` seul. Tu n'écris rien, nulle part ; une action sur le banc
> ou sur Imladris reste à Jonathan.

**Ce que la session lance :**

```bash
python3 ~/eregion/scripts/bench_reader.py login     # az login --service-principal --username <client_id> --tenant <tenant>
                                                    #   --certificate ~/.config/eregion-banc/reader.pem --allow-no-subscriptions,
                                                    #   dans AZURE_CONFIG_DIR=~/.config/eregion-banc/az, sans aucune variable
                                                    #   AZURE_* ni ARM_* du shell
python3 ~/eregion/scripts/bench_reader.py verify    # une fois, après le login : « Read: passed »,
                                                    #   « Write: denied (AuthorizationFailed) » (un tag sur le workspace) ;
                                                    #   si l'écriture passe, le tag est retiré et le script échoue
python3 ~/eregion/scripts/bench_reader.py query 'Syslog | where TimeGenerated > ago(1d) | take 20' --timespan P1D
python3 ~/eregion/scripts/bench_reader.py status    # l'application, le workspace, la fin du certificat et celle posée (reader.end)
python3 ~/eregion/scripts/bench_reader.py logout    # efface ses jetons
```

Le workspace est celui du profil, jamais un argument.

### Ce qu'elle peut faire, et ce qu'elle ne peut pas

- **Elle peut** lancer des requêtes KQL sur le workspace du banc : `Syslog`, `Perf`, et les tables
  d'ID1 si elles sont activées (`AzureActivity`, `AuditLogs`,
  `AADServicePrincipalSignInLogs`). Elle peut aussi lire la configuration du workspace (`*/read` à sa
  portée).
- **Le seul workspace n'est pas les seules données du banc.** Avec AL1 (`activity_log_enabled`),
  `AzureActivity` porte l'activité de **tout l'abonnement** (Imladris, Orodruin, les noms de compte et les
  adresses de ceux qui agissent) ; avec C2 et ID1 (`entra_logs_enabled`), `AuditLogs` et
  `AADServicePrincipalSignInLogs` celle de **tout le tenant**. Ce que la
  session lit part chez le fournisseur du modèle qu'elle emploie (`design/modele-de-menace.md`,
  frontières 4 et 8).
- **Elle ne peut pas** (hypothèse jusqu'à la mesure, « À mesurer au banc ») :
  - écrire sur le workspace : selon la doc d'Azure, le rôle n'y donne aucune action d'écriture, donc
    ni table, ni règle de résumé, ni job de recherche, ni tag. Il porterait en revanche
    `Microsoft.Support/*` (ouvrir un ticket de support), une écriture qui ne touche pas le
    workspace et, à la portée d'un workspace, sans doute sans effet : les tickets vivent à
    l'abonnement ;
  - lire les clés partagées du workspace (exclues du rôle) ;
  - toucher une autre ressource ARM : le groupe du banc, les VM, `rg-glorfindel` (Imladris), Orodruin ;
  - lire un autre workspace ;
  - appeler Microsoft Graph (aucune permission) ;
  - atteindre Imladris : aucune ressource, aucune clé SSH, aucun jeton de la console.

### La rotation et le retrait

- **Une fin déjà passée ne bloque pas le plan** (pas de borne basse dans la précondition : des plans
  stables). L'identité ne se connecte simplement plus, et `status` dit la fin posée « EXPIRED ».
- **La rotation**, avant la fin du certificat (`status` la dit) : `make celebrimbor-reader-key`, puis
  `make celebrimbor-reader-plan`. Le plan doit montrer le seul certificat remplacé (`1 to add, 0 to
  change, 1 to destroy`). Ensuite `make celebrimbor-reader-up YES=1`, et un nouveau `login` de la
  session. Le profil ne change pas. Entre la nouvelle paire et l'apply, le `login` échoue : c'est
  attendu.
- **Le retrait** : `bench_reader_enabled = false`, puis `make celebrimbor-reader-plan`
  (`4 to destroy`) et `make celebrimbor-reader-up YES=1`. Ensuite `rm -r ~/.config/eregion-banc` et
  le `.claude/settings.local.json` de `~/eregion-banc/`.
- **En urgence** (une clé exposée), sans attendre Terraform : désactiver le principal
  (`az ad sp update --id <client_id> --set accountEnabled=false`), puis le retrait ci-dessus. Un jeton
  déjà tiré reste valable jusqu'à son expiration (une heure environ).

### Ce qui empêche un lot de code de s'en servir

- **La règle** : aucune session de code ne lit ni n'utilise `~/.config/eregion-banc/` ou
  `scripts/bench_reader.py` (`docs/sessions.md`, « Ce qui reste à Jonathan »).
- **Le garde-fou** : `scripts/bench_reader.py` refuse avant tout appel : quand
  `EREGION_AGENT_SESSION` est posé (les sessions du dépôt, SEC12), quand le dossier courant est un
  worktree de lot (`.claude/worktrees/`), et, pour `login`, `query`, `verify` et `logout`, quand
  `EREGION_BANC_SESSION` n'est pas `1` ou qu'`AZURE_CONFIG_DIR` ne nomme pas
  `~/.config/eregion-banc/az` ; pour `login`, `query` et `verify`, quand la session a hérité d'un
  identifiant du shell qui l'a lancée (ci-dessus). Le `az` d'un lot garde `~/.azure` : il n'y trouve
  jamais le jeton de la session Banc.
- **Ce que le garde-fou ne ferme pas** : toutes les sessions tournent sous le même utilisateur Unix.
  Une session qui le veut lit la clé. Ce qui la borne alors, c'est le droit lui-même : une lecture,
  sur un seul workspace, pour 90 jours au plus. Pour fermer davantage (ton fichier) : une règle de
  refus dans `~/eregion/.claude/settings.local.json`,
  `"permissions": {"deny": ["Read(~/.config/eregion-banc/**)", "Bash(*eregion-banc*)", "Bash(*bench_reader*)"]}`.
  Elle ne vaut que pour les sessions lancées dans `~/eregion`, pas pour la session Banc. Fermer tout à
  fait demande un utilisateur Unix propre aux sessions (`design/modele-de-menace.md`, frontières 7 et 8).

### À mesurer au banc

- que `az login --service-principal --certificate --allow-no-subscriptions` passe avec ce seul rôle ;
- que `az monitor log-analytics query` passe avec Log Analytics Reader seul ;
- la définition du rôle telle qu'Azure la donne
  (`az role definition list --name "Log Analytics Reader" --query "[].permissions"`) : on attend
  `*/read`, `…/query/action`, `…/search/action`, **`Microsoft.Support/*`**, et les clés partagées en
  `notActions` — c'est ce que dit la doc, rien n'est encore mesuré. Toute autre action (une écriture
  sur `Microsoft.OperationalInsights`, un `*/write`, un `*/delete`) : s'arrêter, et retirer
  l'identité ;
- le délai avant que le rôle prenne effet après l'apply (quelques minutes) ;
- que `verify` reçoive bien `AuthorizationFailed` ;
- qu'Entra accepte la fin posée (`end_date`, la fin du certificat au format RFC 3339) et la rende
  telle quelle : `certificate_end_date` après l'apply, `reader.end` et `openssl x509 -enddate`
  donnent la même date (geste 6c) ;
- qu'un second `make celebrimbor-reader-plan`, juste après l'apply, ne montre **aucun changement**.
  Si Graph rend `end_date` sous une autre forme (des millisecondes, un autre fuseau), le certificat
  serait remplacé à chaque plan : s'arrêter, et le dire avant le prochain apply.

---

## Les VM jetables du banc (EPH1)

Deux VM neuves, le temps d'un banc daté (~48 h), détruites après lui (#1880). `ephemeral-a` porte
l'isolation et le blocage (ISO4, ISO4b, BLK1), `ephemeral-b` le restore et la probation (LEV4,
LEV7). Ni bree (la pré-observation) ni gondolin ne les portent : ISO4 ouvre ~45 min une autorisation
AzureCloud sur le NSG du sous-réseau. Le code : `infra/terraform/topo_ephemeral.tf` (Celebrimbor)
et `ephemeral_vms` (Imladris, `infra/glorfindel-host/`).

**Ce qu'elles ont.** La même image, la même taille, le même admin et la même clé que le banc
(`vm.tf`), dans `rg-celebrimbor`, où vivent les droits d'Imladris (Reader, Response, Restore) et ses
lectures de VM. Les autres attributs :

- **Le réseau.** Leur propre VNet (`10.22.0.0/16`) et leur NSG de sous-réseau, avec les deux règles
  du banc (`allow-ssh`, `deny-inbound-default`). Une IP publique chacune.
- **Le NSG.** `ignore_changes = [security_rule]`, comme celui du banc (NSGB1) : un ré-apply ciblé
  ne retire aucune règle de Glorfindel.
- **La découverte.** L'agent AMA et l'association à la DCR du banc (`dcr-celebrimbor`), pour que
  Heartbeat les fasse découvrir par la watch.
- **La sauvegarde.** Dans le coffre du banc (`rsv-celebrimbor-erebor`), politique daily à 02:00 UTC.
- **Les tags.** `always-on=true` : pas d'auto-shutdown, `make celebrimbor-stop` les épargne. Plus
  `ttl=destroy-after-test` et `topo=ephemeral`.
- **Non inscrites** (comme bree) : aucun injecteur ne les vise. Glorfindel, lui, agit dessus.

**Ce qu'elles n'ont pas.** Pas de VNet flow log sur leur VNet (le banc en a un) : un exercice qui
s'appuie sur la corroboration par les flux (CR15) n'a rien sur elles ; ni ISO4 ni BLK1 n'en
dépendent. Pas de disque de données `/mnt/testdata` (LUN 10) : un scénario qui le suppose ne tourne
pas sur elles ; Glorfindel n'en dépend pas.

**Pourquoi un apply ciblé.** Un apply complet du banc toucherait le disque LUN 10 de gondolin
(`null_resource.clean_lun10`, `vm.tf`). Si multinic ou sharednsg sont montées, il retirerait aussi
les règles de Glorfindel de leurs NSG : ceux-là n'ignorent pas `security_rule`, alors que le NSG du
banc et celui des VM jetables l'ignorent (NSGB1). `make celebrimbor-plan|up|down TOPO=ephemeral` ne
pose donc que les `-target` des ressources de la topologie (`TOPO_TARGETS_ephemeral`, Makefile).

Rien de `topo_ephemeral.tf` ne référence une ressource gérée du banc. Le groupe, la DCR, le coffre
et sa politique sont lus par des data sources, par leur nom. Un `-target` n'en tire donc rien. Les
tests le prouvent :

- `infra/terraform/tests/ephemeral_target.tftest.hcl` : chaque ressource du banc est empoisonnée,
  et le plan ciblé réussit ;
- `tests/ephemeral.tftest.hcl` : le ré-apply garde les règles de Glorfindel ;
- `tests/unit/test_bench_ephemeral.py` : la fermeture du fichier, et les `-target` égaux à ses
  ressources.

La topologie reste `enabled: false` dans `config.yaml`.

**Ce qu'il ne faut pas faire.** Aucun apply non ciblé tant qu'elles vivent : ni `make
celebrimbor-up` sans `TOPO`, ni `TOPO=multinic` ou `TOPO=sharednsg`. Dans chacun, la topologie
`ephemeral` est éteinte : l'apply prévoirait la destruction de ses 18 ressources (les VM, le NSG, la
protection dans le coffre), et toucherait le banc de base comme tout apply non ciblé. Pour monter
multinic ou sharednsg pendant leur vie : démonter d'abord (`make celebrimbor-down TOPO=ephemeral`).
`make celebrimbor-up` le refuse de lui-même, avant `terraform apply`, tant que l'état du workspace
tient `azurerm_linux_virtual_machine.ephemeral` (`EPH_ALIVE_GUARD`, Makefile) ; sans elles dans
l'état, rien ne change. Le plan reste libre (lecture seule).

Ce garde se ferme sur une lecture qui échoue. Si `terraform state list` échoue (le backend, un
fichier illisible), l'apply est refusé avec « The state of this workspace could not be
read » : rien n'est lancé. Une seule exception, l'état qui n'existe pas encore (un workspace neuf, le
premier apply) : `state list` le dit par « No state file was found! » et sort en 1, et l'apply part.
Ce texte et ce code ont été relevés sur terraform 1.14.9 (la version de la CI), avec le backend local
du module, hors Azure. Un état sans ressource (après un destroy) sort en 0, sans rien : mesuré aussi
(terraform 1.14.9, backend local, un état v4 vide écrit à la main). Ce garde reste un filet, pas la
règle.

Deux autres refus, avant terraform et avant le garde d'abonnement (aucun appel `az` sur un refus).
Mêler `TOPO=ephemeral,multinic` est refusé : une commande par topologie. Un `TOPO` à élément vide ou
blanc (`,`, `a,,b`, `a,`, un espace, une tabulation, un retour à la ligne) l'est aussi : un élément
est vide (ou blanc), la commande perdrait ses cibles. make découpe la liste sur tout blanc, le
`topo_filter` sur les seules virgules : avec `TOPO=$'ephemeral\t'`, les `-target` étaient ceux
d'`ephemeral`, mais la topologie éteinte, et l'apply ciblé aurait prévu la destruction des VM (EPH1b).
Le down ciblé refuse encore, de lui-même, une liste de `-target` vide.

Le garde d'abonnement (`CELEBRIMBOR_SUB_GUARD`) passe ensuite, avant terraform et avant la sauvegarde
immédiate (`make celebrimbor-ephemeral-backup`). Il lit lui-même l'abonnement actif
(`az account show`). Un abonnement vide ou autre, et rien n'est lancé. La lecture du quota de
l'étape 0 ci-dessous est une lecture `az`, faite avant lui, à la main.

### Le montage, vendredi avant 02:00 UTC (gestes de Jonathan)

Depuis le poste, à la racine du dépôt, `.envrc` chargé (zsh). Avant 02:00 UTC (03:00 à Paris) :
ainsi la sauvegarde de la nuit donne le point de restauration de LEV4.

0. **Le quota de la famille** (en lecture) : deux `Standard_D2as_v6` de plus, soit 4 vCPU de la
   famille DASv6, dans la région du groupe du banc :

   ```zsh
   LOC=$(az group show -n rg-celebrimbor --query location -o tsv)
   az vm list-usage -l "$LOC" --query "[?contains(name.value, 'DASv6') || name.value=='cores'].[name.localValue, currentValue, limit]" -o tsv
   ```

   Attendu : la ligne de la famille DASv6 et celle du total régional, chacune avec au moins 4 vCPU
   libres (la limite moins l'usage). Pas de ligne DASv6 : lire la table entière
   (`az vm list-usage -l "$LOC" -o table`). Moins de 4 libres : s'arrêter, le banc se joue sur le
   repli (bree et gondolin, sans ces VM).
1. **Le plan de Celebrimbor, ciblé** (lecture seule) :

   ```zsh
   make celebrimbor-plan TOPO=ephemeral
   ```

   Attendu : `Plan: 18 to add, 0 to change, 0 to destroy`. Les 18 :

   - le VNet, le sous-réseau, le NSG et son association ;
   - par VM, ×2 : l'IP publique, la carte, la VM, l'extension AMA, l'association à la DCR,
     l'attribution « Monitoring Metrics Publisher » sur la DCR et la protection dans le coffre.

   Terraform avertit que `-target` est en vigueur, et peut montrer `enabled_topologies` en sortie.
   **S'arrêter** sur toute ligne qui change ou détruit quelque chose, sur une ressource sans
   `ephemeral` dans son adresse, ou sur une data source qui ne se lit pas (la DCR, le coffre ou la
   politique introuvable sous son nom).
2. **L'apply**, le plan relu :

   ```zsh
   make celebrimbor-up TOPO=ephemeral YES=1
   ```

3. **La première sauvegarde, seulement si l'apply passe après 02:00 UTC.** Sinon, la nuit s'en
   charge :

   ```zsh
   make celebrimbor-ephemeral-backup
   ```

   Elle est gardée 7 jours. Le suivi : la commande que la cible affiche
   (`az backup job list … -o table`). Le job `Backup` de chaque VM passe `InProgress` puis
   `Completed`. On attend moins d'une heure, sans l'avoir mesuré sur ces VM : noter la durée lue au
   premier montage.
4. **La liste éphémère d'Imladris**, sur le poste :

   ```zsh
   cp infra/glorfindel-host/ephemeral.auto.tfvars.example infra/glorfindel-host/ephemeral.auto.tfvars
   ```

   Ce fichier est ignoré par git, et il porte les deux noms de l'exemple.
5. **Le plan d'Imladris**, puis l'apply :

   ```zsh
   make imladris-plan
   ```

   Attendu : des créations (`0 to destroy`), et chaque adresse créée finit par
   `vm-celebrimbor-ephemeral-a"]` ou `-b"]` :

   - `azurerm_role_assignment.session_drain` ×2 ;
   - `session_drain_principals` ×2, si `principals.auto.tfvars` nomme la console ;
   - `restore_neutralize` ×2 par principal qui restaure.

   Avec la console et le bot pour seuls principaux qui restaurent, 8 créations en tout (2 coupures,
   2 coupures de la console, 4 neutralisations). Si la paire du poste ou l'exécuteur de restore est
   allumé (`workstation_restore_enabled`, `restore_executor_enabled`), 2 neutralisations de plus pour
   chacun. Un plan qui échoue sur `data.azurerm_virtual_machine` veut dire qu'une VM n'existe pas
   encore : l'étape 2 d'abord.

   **S'arrêter, sans lancer l'apply,** sur toute autre ligne : une modification (`~`), une
   destruction (`-`) ou une création (`+`) qui n'est pas une attribution des deux VM jetables, par
   exemple une dérive d'`operator_cidr`. La signaler à Driver : le banc attend.

   Le plan relu et propre, l'apply, juste après :

   ```zsh
   make imladris-up YES=1
   ```

   `imladris-up` recalcule le plan au moment de l'apply, et `YES=1` l'applique sans le remontrer :
   d'où l'apply juste après le plan relu, sans rien changer entre les deux.

6. **Les vérifications** (en lecture) :
   - **Heartbeat.** Les deux VM y écrivent après l'apply ; on attend dix à quinze minutes, une
     attente à vérifier au premier montage (relancer la requête sinon, et noter le délai lu) :

     ```zsh
     WS=$(az monitor log-analytics workspace show -g rg-celebrimbor -n law-celebrimbor-amonsul --query customerId -o tsv)
     az monitor log-analytics query -w "$WS" --analytics-query "Heartbeat | where TimeGenerated > ago(30m) | where Computer startswith 'vm-celebrimbor-ephemeral-' | summarize last=max(TimeGenerated) by Computer" -o table
     ```

     Attendu : deux lignes, `vm-celebrimbor-ephemeral-a` et `-b`.
   - **La sauvegarde.** Les deux VM sont protégées :

     ```zsh
     az backup item list -g rg-celebrimbor -v rsv-celebrimbor-erebor --backup-management-type AzureIaasVM --query "[?contains(properties.friendlyName, 'ephemeral')].[properties.friendlyName, properties.protectionState, properties.lastBackupTime]" -o tsv
     ```

     Attendu : deux lignes. L'état est `IRPending` avant la première sauvegarde, puis `Protected`.
     Samedi matin, avant LEV4, le point de restauration existe :

     ```zsh
     az backup recoverypoint list -g rg-celebrimbor -v rsv-celebrimbor-erebor --backup-management-type AzureIaasVM -c vm-celebrimbor-ephemeral-b -i vm-celebrimbor-ephemeral-b --query "[].properties.recoveryPointTime" -o tsv
     ```

   - **La watch les voit.** `make imladris-status` doit montrer la ligne de découverte. Dans la
     console, les deux cartes `vm-celebrimbor-ephemeral-a` et `-b` apparaissent sur la carte de
     l'infra, au mode par défaut. Le mode de chaque exercice se choisit au programme du banc, pas
     ici. Les droits : `terraform output` d'Imladris (`session_drain_vms`, `restore_neutralize`)
     les nomme. Ou en lecture :

     ```zsh
     az role assignment list --all --query "[?contains(scope, 'vm-celebrimbor-ephemeral-')].[roleDefinitionName, scope]" -o tsv
     ```

### Le démontage, dimanche (gestes de Jonathan)

L'ordre compte : chaque nom de la liste éphémère est relu sur Azure, et une VM détruite d'abord
ferait échouer le plan d'Imladris.

1. **Vider la liste éphémère d'Imladris**, puis lire son plan :

   ```zsh
   rm infra/glorfindel-host/ephemeral.auto.tfvars
   make imladris-plan
   ```

   Attendu : seulement les destructions des attributions des deux VM jetables, les mêmes qu'au
   montage (`0 to add`, `0 to change`). **S'arrêter, sans lancer l'apply,** sur toute autre ligne
   (`~`, `-` ou `+` ailleurs : gondolin, bree, une dérive d'`operator_cidr`…), et la signaler à
   Driver. Le plan relu et propre, l'apply juste après (il recalcule le plan, `YES=1` ne le remontre
   pas) :

   ```zsh
   make imladris-up YES=1
   ```

2. **Détruire les deux VM**, le plan relu (Terraform demande « yes », sans `YES=1`) :

   ```zsh
   make celebrimbor-down TOPO=ephemeral
   ```

   Attendu : `18 to destroy`, toutes avec `ephemeral` dans leur adresse, et rien d'autre.
   **S'arrêter** sur toute autre ligne. La protection de sauvegarde est arrêtée et ses données
   supprimées. Le coffre les garde 14 jours en suppression douce : un nouveau montage sous les
   mêmes noms dans ces 14 jours peut trouver ces éléments. Les restaurer (« undelete ») ou les
   laisser expirer.
3. **Le disque d'origine qu'un restore laisse orphelin** (LEV4 échange les disques), à la main :

   ```zsh
   az disk list -g rg-celebrimbor --query "[?managedBy==null && contains(name, 'vm-celebrimbor-ephemeral-')].[name, timeCreated]" -o tsv
   ```

   Chaque nom listé se supprime, relu un à un :

   ```zsh
   az disk delete -g rg-celebrimbor -n '<nom lu ci-dessus>' --yes
   ```

4. **Ce qui reste** (en lecture) : rien ne doit rester.

   ```zsh
   az resource list -g rg-celebrimbor --query "[?contains(name, 'ephemeral')].[type, name]" -o tsv
   ```

   Un NSG ou une règle que Glorfindel aurait posés hors de ces ressources se signalent ici. Ils se
   retirent de même, relus un à un.

---

## Le banc lisible : le préflight et le rapport d'un run (BNC1, #682)

Le rejeu T1486 du 09/11 a duré environ 4 h. Chaque vérification de l'étape 0 et chaque mesure de
l'étape 8 de `docs/banc-t1486.md` ont été tapées à la main, puis masquées et recopiées ; un droit
manquant (`listKeys` sur le compte de transit) n'a été vu qu'au restore. Deux cibles les lisent
désormais seules, **en lecture seule partout** (Azure, Imladris, Orodruin), sous l'`az login` de
l'opérateur et les paires de son environnement (`.envrc` chargé) :

```zsh
make bench-preflight [TARGET=vm-celebrimbor-gondolin] [POINT_MAX_H=24]   # l'étape 0 : ✓/⚠/✗, code 1 sur un ✗
make bench-report RUN=<run_id> [TARGET=…] [OUT=runs/bench/<run_id>.json]  # l'étape 8 : Markdown et JSON
```

- **`bench-preflight`** (`scripts/bench_preflight.py`) : une ligne par contrôle, puis le verdict.
  Il réutilise `make imladris-status`, `make imladris-cd-status`,
  `scripts/credential_expiry.py` (`make azure-pairs-expiry`) et le lecteur des droits du restore
  (`glorfindel/providers/azure/restore_rights.py`) ; il lit le contrat d'Orodruin sur Orodruin, par
  `check()`, sans le publier (`orodruin-check`, lui, le publie dans le canal). Les droits d'Imladris et
  d'Orodruin se lisent par leurs attributions (`az role assignment list --all --include-inherited`) et
  les définitions de leurs rôles, avec la même règle que le restore : un joker vaut, un `notActions`
  ne retire que dans son propre rôle. Leurs object id viennent des sorties Terraform, lus sur le poste.
  Une attribution posée sur un groupe d'administration n'est pas lue : un droit qui manque le dit
  (un faux ✗, jamais un faux ✓), à vérifier à la main.
- **Le lecteur d'Imladris, en lecture seule par construction.** Il ne tourne jamais dans la watch
  (`docker exec`). Deux ssh : `docker inspect eregion-watch` lit l'image déployée (son id) et les
  montages de la watch ; puis `scripts/bench_h0_reader.py` (sur l'entrée du ssh) tourne dans un
  conteneur jetable de cette image : `docker run --rm --network none --read-only --cap-drop ALL
  --security-opt no-new-privileges`, avec `runs/glorfindel`, `runs/console`, `runs/bot`,
  `~/.glorfindel` et `glorfindel-config.yaml` montés `readonly` (`--mount` : une source absente est
  refusée, jamais créée). Sans réseau : ni IMDS, ni jeton, ni cloud. Il ne renvoie ni raisonnement, ni
  signal brut, ni id. Rien ne part tant que la clé d'hôte d'Imladris n'est pas vérifiée par son empreinte
  (`HOST_SSH_FINGERPRINT` : la première option `StrictHostKeyChecking` vaut `yes`, comme ssh la lit,
  et un `UserKnownHostsFile` est donné) ; de même pour Orodruin. Par make, `HOST_SSH_FINGERPRINT` absente,
  `bench-preflight` ne part pas du tout (`imladris-known`, SEC-C : le message dit `make imladris-fingerprint`) ;
  lancé à la main avec d'autres options ssh, le préflight ne lance pas non plus `make imladris-status`
  ni `imladris-cd-status` : une seule ligne ✗ le dit. Le lecteur ne prend que les montages `bind` de la watch. La suite possible :
  une sous-commande de lecture livrée dans l'image, à la place du script venu du checkout du poste.
- **`bench-report`** (`scripts/bench_report.py`) : sur Imladris, le rapport du run, ses cycles, les levées,
  l'état d'isolement ; sur Azure, le journal d'activité des seules ressources de la cible, chacune lue
  à part (`az monitor activity-log list --resource-id` : la VM, puis ses cartes réseau ; 3 h avant T0
  jusqu'à maintenant, 5000 événements au plus par lecture, une lecture qui atteint le plafond est dite
  coupée), les jobs du coffre (jusqu'au lendemain : `--end-date` du jour exclut les jobs du jour, mesuré
  le 12/11) et la vue d'instance. `--wait cycle` (la sortie de `bench-run`) et `--wait lift` (celle de
  `bench-restore`) relisent Imladris toutes les 30 s jusqu'au cycle du run ou à la levée (une levée
  retenue par la reprise de la watch compte : sa carte `release_hold` encore ouverte, sa sorte et son
  heure, jamais sa raison), 10 et 30 min au plus, aucune lecture au-delà (`read_h0(budget=…)`), puis
  lisent Azure (BNC3a). `--since <ISO>` (le début du restore, que `bench-restore` passe) : seules la
  levée, les cycles `recovery_complete` et les cartes écrits depuis comptent. Un Ctrl-C avant toute
  lecture d'Imladris sort en 130, sans trace ; pendant Azure, le rapport se compose avec ce qui est lu. L'appelant d'une Run Command devient un rôle : la
  console (son appId, ou `GLORFINDEL_RESTORE_PRINCIPALS`), le bot, Imladris et Orodruin (leur `principal_id`
  Terraform), la watch du poste, un humain (un jeton d'utilisateur), sinon inconnu. Le JSON et le
  Markdown s'écrivent côte à côte (`runs/bench/<run_id>.json` et `.md`, ou `OUT=` : son nom, en
  `.json` et en `.md`), le JSON pour alimenter plus tard `docs/proofs.json`.
- **Aucun identifiant n'est affiché** : chaque ligne dit un rôle, un type de portée ou un nom du banc
  déjà public, et passe par `bench_shared.scrub` (GUID, IPv4, UPN, id ARM masqués) avant d'être
  imprimée ou écrite. Les commandes ssh d'Imladris et d'Orodruin passent au script par l'environnement ;
  `TARGET`, `RUN`, `OUT`, `POINT_MAX_H` aussi, jamais développés par make, vérifiés par le script.
- **Les limites** : l'API des droits ne rend ni les deny assignments, ni les verrous, ni les
  conditions ABAC, ni PIM ; un droit lu comme tenu peut encore être refusé. La vue d'instance est lue
  une fois, au moment de composer : l'heure de l'agent `Ready` est celle de son dernier statut, pas
  la première. L'isolement, une fois l'état d'Imladris levé, se date par la première écriture d'Imladris sur une
  carte réseau de la cible après T0 (la quarantaine posée) : une isolation par les seules règles d'un
  NSG n'y paraît pas, et c'est dit en lacune. Le `restore_time` de la CLI du poste ne se lit qu'à sa
  sortie.

DRL1 (`docs/design/drill-banc.md`) pourra appeler les deux cibles autour de chaque occurrence.

## Piloter le banc depuis le téléphone (MOB1, #686)

C'est toujours l'opérateur qui tape la commande **sur son poste** ; seul le chemin téléphone → poste
change, par deux barrières indépendantes : le réseau privé (Tailscale, une règle d'accès qui n'ouvre
que téléphone → poste:22), puis le serveur SSH du poste, dans WSL, à clé seule, la clé dans la puce du
téléphone. La console d'Imladris passe par le tunnel SSH que le téléphone ouvre lui-même vers le
`127.0.0.1:7007` du poste, où le tunnel du poste tient celui d'Imladris : **rien ne change sur
Imladris**. Orodruin n'écoute toujours que le SSH du poste (DRL1). Le guide, de l'installation à la perte du
téléphone : [`docs/demarrer/mobile.md`](demarrer/mobile.md) ; les modèles du poste : `infra/poste/` ;
la frontière : `docs/design/modele-de-menace.md`, frontière 9.

```zsh
make bench-run TARGET=<vm> SCENARIO=<id> [DRY_RUN=1]           # préflight, demande, nom tapé, Orodruin, rapport
make bench-restore TARGET=<vm> RUN=<run_id> [BEFORE=…] [DRY_RUN=1]  # le restore du poste, sa paire à lui (TOT1e)
make bench-restore-key / make bench-restore-check              # TOT1e : tire la paire du poste / la vérifie
make imladris-tunnel-install [DRY_RUN=1]                       # MOB2 : pose l'unité du tunnel vers la console d'Imladris
make imladris-tunnel-on / make imladris-tunnel-off             # MOB2 : l'arme pour 12 h au plus / l'arrête
make imladris-url                                              # l'URL de la console d'Imladris (console-url aussi, le tunnel armé)
make imladris-tunnel                                           # le secours : au premier plan, le tunnel du poste non armé
sudo -v && make imladris-tunnel-check                          # le poste ouvert au téléphone, lu
```

- **`bench-run`** (`scripts/bench_run.py`) : un terminal sur l'entrée, sinon le script refuse, avant
  tout ssh, az ou scp — la sous-make a seulement lu l'état Terraform local (`terraform output`) ;
  `make bench-preflight` (un ✗, rien ne part) ; un fil `SCENARIO` → `TARGET`, l'id de la VM lu sur
  Azure (une seule de ce nom), en une demande du seul lecteur des demandes
  (`eregion_core/exercise_request.py`) ; le nom de la cible tapé, destructif ou non, puis « [y/N] » ; la
  demande portée sur Orodruin et lancée comme `make orodruin-exercise` (le nom tapé retiré à la fin) ;
  `make bench-report` pour chaque run nommé, une fois son cycle écrit sur Imladris (BNC3a : relu toutes
  les 30 s, 10 min au plus, puis composé quand même, en disant ce qui n'est pas encore écrit), puis la
  commande du restore avec `RUN=`. La demande est
  écrite sur le poste, pas dans le répertoire de la console : Dagorlad ne suit pas sa chronologie (le
  run, ses cartes et son rapport, si). `make orodruin-exercise` exige aussi un terminal, dès son premier
  prérequis (`orodruin-exercise-guard`), avant de lire la demande sur Imladris ou les VM d'un drill — avec un
  make sans `-j`, qui construit les prérequis dans leur ordre.
- **`bench-restore`** (`scripts/bench_restore.py`) : un terminal ; la paire du poste exigée (TOT1e,
  `scripts/restore_pair.py`), jamais celle de la console : sans elle, refusé avant tout appel au cloud,
  le geste dit (« La paire du poste (TOT1e) ») ; `--before` le T0 du run, son `attack_started` (SEC4c), lu dans `runs/bench/<run_id>.json` —
  celui de `RUN=`, sinon le seul rapport de `TARGET` ; plusieurs : refusé, leurs runs listés —, sauf
  `BEFORE=` ; le coffre et le compte de transit du poste ; le nom de la VM tapé ; l'essai à blanc, puis
  « [y/N] », puis `.venv/bin/glorfindel restore … --keep-isolated --wait --yes` sous la paire.
  `--keep-isolated` toujours : la levée est celle d'Imladris. Le restore fini, `make bench-report` du run
  (`RUN=`, ou celui dont vient le moment) suit la levée, en lecture, 30 min au plus, puis compose
  (BNC3a) ; sous l'environnement de l'opérateur, jamais sous la paire. `bench-restore-go` reçoit donc
  aussi la commande ssh d'Imladris (`BENCH_H0_SSH`, l'adresse lue par `terraform output`).
- **Le garde** : les deux refusent dans une session d'agent (`EREGION_AGENT_SESSION`, le worktree
  d'un lot ; `bench_shared.session_refusal`, la règle de `scripts/bench_reader.py`). `bench-run` et
  `bench-restore` ne développent avant lui que `$(origin …)` et `$(PYTHON)` : il tourne seul, puis une
  sous-make lance la cible interne `-go`. Appelée directement, une cible `-go` développe d'abord ses
  `export` — les adresses d'Imladris et d'Orodruin, lues par `terraform output` dans leur état local, rien
  d'autre —, puis refait le contrôle d'origine, puis le script refait le garde avant tout ssh, az ou
  scp. `TARGET`, `SCENARIO`, `BEFORE`, `RUN`, `POINT_MAX_H` : sur la ligne de commande, jamais de
  l'environnement. **Une session `tmux` qui dure** se pilote par tout processus du même utilisateur
  (`tmux send-keys`) : le garde, le terminal et le nom tapé n'y tiennent pas ; ne pas y garder la
  paire chargée (le guide, étape 4).
- **`imladris-tunnel-check`** (`scripts/mobile.py check`), en lecture seule : Tailscale (une adresse, Tailscale
  SSH fermé) ; `sshd -T` (mot de passe, clavier interactif, `hostbased`, GSSAPI fermés, la clé seule,
  `AuthorizedKeysFile .ssh/authorized_keys` seul, `AuthorizedKeysCommand none`, `TrustedUserCAKeys
  none`, `AllowTcpForwarding local`, `PermitOpen 127.0.0.1:7007` seul, `GatewayPorts no`, ni socket,
  ni agent, ni X11, pas de root) ; `ss -Hltn` (le serveur SSH sur l'adresse privée seule, le port de la console en `127.0.0.1`
  seul) ; `~/.ssh/authorized_keys` (compté, jamais affiché ; ses options `from=` et `permitopen=` ne
  sont pas lues). Aucune adresse n'est affichée. Puis le tunnel du poste (MOB2) : l'unité celle du
  modèle (ni `[Install]`, ni lien dans un `*.wants/`, ni clé dite deux fois, `RuntimeMaxSec` ≤ 12 h,
  la date limite lue, ssh sous `timeout`, ce que systemd a chargé sans drop-in ni autre fichier, une
  redirection `127.0.0.1:7007` seule, la clé d'hôte épinglée, l'adresse d'Imladris celle de Terraform),
  puis `systemctl --user show` et `ss -Hltnp` : arrêté, « ℹ non armé » ; en échec, activé ou armé
  au-delà de sa date limite, un ✗ ; armé, depuis quand, jusqu'à quand (en UTC, dit : MOB3), son minuteur de fin, et
  les processus de l'unité — ceux de son cgroup (`ControlGroup`), sinon `MainPID` et ses fils, car `MainPID` est celui de `timeout` et c'est son fils ssh qui écoute — n'écoutent qu'en `127.0.0.1:7007` ; le port tenu par un processus hors de l'unité est un ✗ ; ces processus ou `ss` illisibles, un ⚠ (l'écoute n'est pas vérifiée).
- **Le tunnel du poste** (MOB2, `scripts/mobile.py tunnel-*`, `infra/poste/eregion-console-tunnel.service`) :
  armé à la demande, borné à 12 h (décision de Jonathan, 11/11). `-install` écrit l'unité dans
  `~/.config/systemd/user/` — l'adresse d'Imladris lue par `terraform output`, `HOST_USER`, `HOST_SSH_KEY`,
  la clé d'hôte de `HOST_SSH_FINGERPRINT` vérifiée par `known_host.sh` (« required ») puis copiée seule
  dans `~/.eregion/console-tunnel/known_hosts` — et ne l'active ni ne la lance. `-on` écrit la date
  limite (maintenant + 12 h), pose le minuteur `eregion-console-tunnel-expiry.timer` (`systemd-run
  --user --on-active=43200s`), puis lance l'unité ; il refuse une unité que `imladris-tunnel-check` refuserait,
  ou ce que systemd a chargé autrement (un drop-in, un autre fichier), ou dont l'adresse n'est plus
  celle de Terraform. L'unité seule tient les 12 h : son `ExecCondition` refuse tout départ sans date
  limite, après elle ou à plus de 12 h ; ssh tourne sous `/usr/bin/timeout` jusqu'à la date limite ;
  `RuntimeMaxSec=12h` borne chaque exécution ; le minuteur en est une quatrième borne. Un processus du
  même utilisateur peut réécrire la date limite ; sous WSL, une veille met les horloges monotones en
  pause (les 12 h comptent le temps éveillé). `-off` arrête le minuteur et
  l'unité ; `-remove` l'arrête et retire l'unité, son known_hosts et sa date limite. Toutes refusent
  dans une session d'agent, le garde seul d'abord ; `make console-url`, `make imladris-url` et
  `make imladris-tunnel` aussi, avant de lire le jeton. `make console-url` suit le port : le tunnel
  armé tient 127.0.0.1:7007, elle donne l'URL de la console d'Imladris, comme `make imladris-url` (le
  jeton de `host.env`), et une ligne sur la sortie d'erreur le dit ; sinon, celle de la console locale
  (IML1c, qui revient sur le refus d'IML1b).
- **Aucune cible `imladris-*` n'affiche sa commande** (MOB3, banc du 11/11) : chaque ligne de
  recette commence par `@`. `make imladris-ssh` affichait `ssh … glorfindel@<adresse d'Imladris>`,
  le chemin de la clé compris, et la sortie collée depuis le terminal du téléphone repartait comme
  commande ; `-plan`, `-up`, `-down` affichaient l'adresse de l'opérateur (`operator_cidr`). Ce qu'elles
  font ne change pas. Ce qui a été mesuré au banc, et ce qui reste à mesurer : le guide, « Ce qui a été
  mesuré, ce qui reste à mesurer ».

## auditd au banc (AUD1, #408)

ADM1 et COR1 jugent un `sudo` vers root ; ce qui se fait ensuite dans un shell root, sudo ne l'écrit
pas — COR2 le garde comme limite (une session plus ancienne que la fenêtre, un accès qui n'écrit
aucune ligne de session). AUD1 pose `auditd` sur les VM du banc, derrière un drapeau désactivé, et la
règle livrée `auditd-sensitive-root-command` lit ses lignes : une commande de la liste sensible d'ADM1,
exécutée en root par une connexion humaine, fait une carte qui nomme le compte de connexion
(`docs/design/correlation.md`, « Ce que ferme AUD1 »). **Rien ici n'a été planifié ni appliqué** :
la forme réelle des lignes, le volume et le coût se mesurent au banc avec Jonathan. Les noms sont ceux
du banc ; `<…>` est à remplacer, rien de réel dans ce dépôt.

**Un enrichissement facultatif, en recette seulement** : Eregion n'installe rien sur les VM d'un client
([`glorfindel.md`](glorfindel.md), « Rien à installer chez un client ») ; chez un client qui a un EDR, on
le lit d'abord (DEF1).

### Ce que le drapeau pose

| Variable (`terraform.tfvars`) | Ressource | Ce qu'elle fait |
|---|---|---|
| `auditd_enabled = true` | `azurerm_virtual_machine_extension.auditd` (`eregion-auditd`, CustomScript 2.1), sur chaque VM de `local.vms` (gondolin, bree) | lance `infra/terraform/scripts/auditd.sh` : installe `auditd` et `audispd-plugins`, écrit `/etc/audit/rules.d/50-eregion-aud1.rules`, met `log_format = ENRICHED`, active le greffon `/etc/audit/plugins.d/syslog.conf` (`args = LOG_INFO LOG_LOCAL6`), recharge les règles, redémarre auditd, puis affiche les quatre règles chargées |
| (la même) | `azurerm_monitor_data_collection_rule.celebrimbor` | ajoute `local6` aux facilités de toujours (`auth`, `authpriv`, `syslog`, `daemon`) : l'agent Azure Monitor l'envoie à la table `Syslog` |

Les deux règles d'audit (et leurs pendantes `arch=b32`) :

```
-a always,exit -F arch=b64 -C euid!=uid -F auid!=unset -S execve -k user_emulation
-a always,exit -F arch=b64 -F euid=0 -F auid>=1000 -F auid!=unset -S execve -k root_command
```

La première est celle des benchmarks CIS pour Linux (« actions as another user are always logged ») :
un programme exécuté sous un autre utilisateur — `sudo` lui-même, `su`, un binaire setuid —, sous
l'identité de connexion (`auid`) que le noyau garde à travers sudo et su. **Elle ne suffit pas pour un
shell root** : sudo passe à uid = euid = 0 avant de lancer la commande, si bien qu'aucune commande du
shell n'a `euid != uid`. La seconde écrit chaque exécution en root (euid 0) d'une connexion humaine
(auid ≥ 1000, jamais unset), sous le même `auid` : c'est elle qui fait s'appliquer la liste sensible à
l'intérieur du shell (hypothèse A8). Une exécution est écrite une fois, sous la clé de la première
règle qui la prend.

- **Désactivé par défaut**, dans `terraform.tfvars` (ignoré par git, persistant) : jamais dans
  `config.yaml`, jamais en `-var` d'une commande (le prochain apply sans lui retirerait l'extension).
  Toute instance du banc peut le poser : il ne touche que ses VM et sa DCR.
- **Une extension, jamais le `custom_data`** : changer le `custom_data` remplace la VM.
- Le contrat planifié contre un faux azurerm, sans Azure : `terraform -chdir=infra/terraform test`
  (`infra/terraform/tests/auditd.tftest.hcl`, après un `init -backend=false`) ; le même contrat lu dans
  les fichiers : `tests/unit/test_bench_auditd.py` (les clés, la facilité, le seuil humain : les mêmes
  dans le script, la DCR, la règle et `glorfindel/auditd.py`).

### L'acheminement : audisp-syslog vers Syslog

Deux chemins possibles : l'agent Azure Monitor qui lit `/var/log/audit/audit.log` comme un journal
texte, vers une table à lui (`*_CL`), ou le greffon syslog d'auditd (`audisp-syslog`) vers la table
`Syslog`, par la DCR qui existe déjà. **AUD1 prend le second** :

- c'est la table que lisent déjà ADM1, COR1 et le brute force, avec la même lecture (le KQL des règles,
  `glorfindel/correlation.py`) et les mêmes tests (`tests/unit/kql_subset.py`) ;
- il n'y a ni table à définir et à faire évoluer, ni point de collecte, ni transformation à tenir : une
  facilité de plus dans la DCR ;
- le prix au Go est le même (Analytics Logs) ; le volume, lui, est celui des enregistrements, quel que
  soit le chemin.

Ce qu'il coûte : une ligne écrite par `logger -p local6.info -t audisp-syslog` arrive au même endroit.
Elle **ajoute** une carte (elle peut nommer un autre compte : à vérifier dans `ausearch` sur la VM),
elle n'en **efface** aucune : deux enregistrements SYSCALL ou EXECVE pour un même événement font une
carte, jamais le choix de l'un (A0). Le journal d'audit de la VM, lisible par root seul, garde tout. Si
la mesure montre des lignes perdues en route (A10), le journal texte d'AMA devient le repli : un lot à
part.

### Le volume et le coût — l'estimation

**La méthode** : un `execve` écrit un événement d'environ 6 enregistrements (SYSCALL, EXECVE, CWD,
PATH pour le programme et pour son interpréteur, PROCTITLE : l'exemple d'exécution de la documentation
d'auditd, « Understanding Audit Log Files » de Red Hat), chacun une ligne Syslog. Le texte : SYSCALL
~550 octets, plus ~200 pour les champs ENRICHED ; EXECVE ~50 octets plus les arguments ; CWD ~50 ;
PATH ~250 chacun ; PROCTITLE ~60 plus deux fois la ligne de commande en hexadécimal — **~1,4 Ko par
exécution**. Les autres colonnes facturées d'une ligne Syslog (`Computer`, `HostName`, `HostIP`,
`Facility`, `SeverityLevel`, `ProcessName`, `ProcessID`, `EventTime`, `_ResourceId`…) ajoutent
~0,3 Ko par ligne, ~1,8 Ko par exécution : **~3 Ko par exécution (2 à 4 Ko)**. Le prix : 2,99 USD le
Go en West Europe (Analytics Logs, au-delà des 5 premiers Go du mois par compte de facturation ;
l'API publique des prix, lue le 30/10/2026 pour ID1, ci-dessus).

**Ce qui n'est pas écrit** : un démon, l'agent de la VM et donc Run Command (Annatar, la routine de
`make celebrimbor-workload`, la coupure des sessions), Gothmog et l'agent Chaos, les mises à jour
automatiques (un minuteur systemd) n'ont pas d'`auid` ; les tâches cron de root ont l'`auid` 0. Aucun
n'est un humain (A9).

| Cas | Exécutions par jour | Volume par jour | Par mois |
|---|---|---|---|
| Le banc au repos (Annatar, Gothmog, Run Command, cron de root) | 0 | 0 | 0 |
| bree, sa routine (`workload.sh` : cron sous `celebrimbor`, auid 1000 — `sudo nginx -t` et `sudo systemctl reload nginx` une fois par jour, `sudo journalctl --vacuum-time=14d` toutes les 6 h) | ~20 | ~60 Ko | < 0,01 USD |
| Une session d'administration en SSH (les scripts du motd à la connexion, `sudo -i` et son profil, une centaine de commandes) | 150 à 300 | 0,5 à 1 Mo | — |
| Un `sudo apt upgrade` (les scripts de maintenance des paquets, sous l'auid de l'administrateur) | 2 000 à 10 000 par mise à jour | 6 à 30 Mo | — |
| Une VM tenue par un outil de configuration en SSH, en root par sudo (Ansible et `become` : l'auid de son compte), 1 000 tâches par jour | ~50 000 | ~150 Mo | ~4,5 Go, ~13 USD par VM |

Sur le banc : **moins de 1 USD par mois**, tant qu'on n'y fait pas de gestion de configuration. Hors du
banc, le dernier cas compte : c'est lui qui décide, VM par VM, s'il faut garder ces règles telles
quelles (A12). La mesure (requête Q3, ci-dessous) remplace l'estimation après 24 h, puis 7 jours.

### Avant le plan

1. **D'abord la version** : Imladris doit tourner une version qui porte la règle
   `auditd-sensitive-root-command` (la release qui porte AUD1, déployée par le CD). Avant, les lignes
   arrivent sans que rien ne les lise — sans dommage, mais sans mesure.
2. **Le mode des VM, pour la mesure** : `make imladris-push HUMAN_ONLY=1` (tout en
   `human_only`). gondolin est en `non_disruptive` sur Imladris (bree l'était jusqu'au 11/11) : chaque carte d'AUD1 y pourrait
   lancer un instantané, et la routine de bree en fait une toutes les 6 h (A13). Les remettre comme
   avant à la fin de la mesure.

### Activer, vérifier le plan, appliquer

```bash
# 1. Dans infra/terraform/terraform.tfvars (persistant, ignoré par git) :
#      auditd_enabled = true
TF_CLI_ARGS_plan=-no-color make celebrimbor-auditd-plan  # plan ciblé : l'extension d'auditd et la DCR seules (lecture seule)
make celebrimbor-auditd-up YES=1      # une fois le plan relu
```

**Le plan doit montrer**, et rien d'autre :
- `+ azurerm_virtual_machine_extension.auditd["bree"]` et `["gondolin"]` : `name = "eregion-auditd"`,
  `publisher = "Microsoft.Azure.Extensions"`, `type = "CustomScript"`, `type_handler_version = "2.1"`,
  `settings` (le script, en base64) ;
- `~ azurerm_monitor_data_collection_rule.celebrimbor` : `facility_names` gagne `"local6"`, rien d'autre ;
- `Plan: 2 to add, 1 to change, 0 to destroy`, et l'avertissement de Terraform sur le ciblage
  (« Resource targeting is in effect ») — attendu. La ligne `Plan:` se lit sans couleur
  (`TF_CLI_ARGS_plan=-no-color`, en tête de ce document).

Un changement sur une VM (`azurerm_linux_virtual_machine.baseline`), le workspace ou le groupe (leurs
dépendances, une dérive en attente) : **s'arrêter**, et le traiter à part par `make celebrimbor-plan`.

**L'extension a-t-elle tourné ?** Le portail (la VM, « Extensions + applications », `eregion-auditd`,
son statut et sa sortie : les quatre règles `key=user_emulation` et `key=root_command`), ou :
`az vm get-instance-view -g rg-celebrimbor -n vm-celebrimbor-gondolin --query "instanceView.extensions[?name=='eregion-auditd'].statuses[].message" -o tsv`
(la sortie d'une CustomScript Linux est dans `statuses` ; la requête sur `substatuses` d'`az vm extension
show` l'a rendue vide au banc le 27/11, ENQ5c : « Avant et après un run au banc »).
Une sortie en erreur (« /sbin/audisp-syslog absent ») : A1.

### Les opérations de test

Chacune est connue et sans effet sur le banc. Noter l'heure UTC juste avant (`date -u +%FT%TZ`).

1. **Un shell root et une commande sensible** : `ssh celebrimbor@<gondolin>`, `sudo -i`, `id`,
   `cat /etc/shadow > /dev/null`, `ls /root`, `exit`, `exit`. Attendu sur Imladris : la carte d'ADM1 (le shell
   root de `sudo -i`, comme avant) et une carte `auditd-sensitive-root-command` qui nomme
   `celebrimbor (auid 1000)`, la commande `cat /etc/shadow`, `Sensitive: shadow` ; `id` et `ls` n'en font
   pas. `make imladris-report` : « auditd (AUD1), auditd-sensitive-root-command: N root exec(s) of
   a human login in its window… ». Requêtes Q1, Q2.
2. **Le même compte, sans sudo dans la ligne** : depuis la session, `sudo su -`, puis
   `useradd aud1-test && userdel aud1-test`. Attendu : une carte (`accounts`), le compte de connexion
   toujours nommé (A8).
3. **Une ligne écrite à la main** : `logger -p local6.info -t audisp-syslog 'type=EXECVE
   msg=audit(<instant:numéro> de l'événement du cat, lu par Q1): argc=1 a0="ls"'`. Attendu : une carte
   « 2 enregistrements EXECVE pour un événement », jamais l'effacement de la première.
4. **Run Command** : `az vm run-command invoke -g rg-celebrimbor -n vm-celebrimbor-gondolin
   --command-id RunShellScript --scripts "cat /etc/shadow > /dev/null"`. Attendu : aucune ligne, aucune
   carte (pas d'auid : A9).
5. **Le bruit** (A13) : `sudo apt-get update && sudo apt-get install --reinstall -y cron` dans une
   session SSH, puis compter les cartes et les lignes (Q2) ; noter la carte de la routine de bree (sans la couche du banc poussée : avec elle, WL2, la routine
   ne fait plus de carte — `docs/glorfindel.md`, « La routine `journalctl` de bree ») à
   l'heure suivante en `45 */6`.
6. **Rien de perdu** (A10) : sur la VM, `sudo ausearch -k root_command --start <heure> | grep -c
   'type=SYSCALL'`, à comparer au nombre d'événements de Q2 pour la même période ; et
   `journalctl -u systemd-journald --since <heure> | grep -i suppressed`.

### Les requêtes de mesure

**Q1** (la forme des lignes) :

```kusto
Syslog
| where TimeGenerated > ago(1h)
| where Facility == "local6"
| project TimeGenerated, Computer, Facility, SeverityLevel, ProcessName, SyslogMessage
| order by TimeGenerated asc
```

**Q2** (les événements, leurs enregistrements) :

```kusto
Syslog
| where TimeGenerated > ago(1d) and Facility == "local6"
| extend AuditEvent = extract(@"msg=audit\((\d+\.\d+:\d+)\)", 1, SyslogMessage),
         RecordType = extract(@"(?:^|\s)type=([A-Z_]+)\s", 1, SyslogMessage)
| summarize Types = make_set(RecordType), Records = count() by Computer, AuditEvent
| summarize Events = count(), RecordsPerEvent = avg(Records),
            WithoutExecve = countif(set_has_element(Types, "SYSCALL") and not(set_has_element(Types, "EXECVE")))
            by Computer
```

**Q3** (le volume, facturé) :

```kusto
Syslog
| where TimeGenerated > ago(1d) and Facility == "local6"
| summarize Rows = count(), MB = sum(_BilledSize) / 1e6 by Computer, bin(TimeGenerated, 1h)
| order by TimeGenerated asc
```

Et la règle elle-même, telle que la watch la lance : `glorfindel rules check --live` (H2).

### Les hypothèses d'AUD1

Ce que le code suppose (`glorfindel/auditd.py`, la règle `auditd-sensitive-root-command`,
`infra/terraform/scripts/auditd.sh`), d'après la documentation d'auditd (`auditd.conf(5)`,
`audisp-syslog(8)`, `auditctl(8)`, le format des enregistrements du noyau) et d'Azure Monitor ; chacune
avec sa mesure et ce qui change selon le résultat. (À ne pas confondre avec les A1–A8 d'ID1, plus haut.)
Un changement de règle ou du lecteur est un lot de la session Glorfindel ; du script, de la session
Infra.

| | Hypothèse | Mesure | Si elle tient | Sinon |
|---|---|---|---|---|
| **A1** | Sous Ubuntu 22.04 (auditd 3.0), `audispd-plugins` installe `/sbin/audisp-syslog` ; ses greffons se lisent dans `/etc/audit/plugins.d/` | la sortie de l'extension ; `dpkg -L audispd-plugins \| grep syslog` | rien | corriger le paquet ou le chemin du script |
| **A2** | `args = LOG_INFO LOG_LOCAL6` : la facilité `local6`, le niveau info ; l'agent les range dans `Syslog` avec `Facility == "local6"` | Q1 | rien | lire la facilité réelle : la DCR et la règle, ensemble (`tests/unit/test_bench_auditd.py`) |
| **A3** | L'étiquette des lignes (`ProcessName`) est `audisp-syslog` (`audispd` sous auditd 2) | Q1 | rien | une autre étiquette : la règle ne voit rien — la corriger |
| **A4** | `SyslogMessage` porte un enregistrement entier, l'étiquette ôtée, au format du noyau : `type=SYSCALL msg=audit(<s>.<ms>:<n>): … auid= uid= … euid= … tty= ses= comm= exe= … key="<clé>"`, une chaîne non sûre entre guillemets ou en hexadécimal | Q1 | rien | une autre forme (un préfixe, des champs réordonnés, une ligne coupée) : corriger la règle et le lecteur |
| **A5** | Les enregistrements d'un événement partagent `msg=audit(…)` et arrivent ensemble : la règle ne voit pas un SYSCALL sans son EXECVE | Q2 (`WithoutExecve`) | rien | une carte « aucun enregistrement EXECVE » à tort, par passe : retenir la ligne une passe de plus (un lot). `WithoutExecve` compte aussi les lancements ratés (un `execve` en échec n'écrit pas d'EXECVE : mesuré le 10/12, A13) — ceux-là lus sans carte (AUD2) ; un SYSCALL `success=yes` sans EXECVE reste une carte |
| **A6** | `log_format = ENRICHED` atteint le greffon : le SYSCALL finit par `AUID="<compte>" UID="root" …` | Q1 | la carte nomme le compte | la carte dit « auid 1000 (nom absent de la ligne) » : lire le nom ailleurs (l'option `interpret` d'audisp-syslog remplace les numéros, donc pas elle), un lot |
| **A7** | Le séparateur des champs ENRICHED (le caractère 0x1d) arrive tel quel ou en `#035` (rsyslog échappe les caractères de contrôle) : le lecteur lit les deux | Q1 | rien | un autre échappement : l'ajouter au lecteur |
| **A8** | `sudo -i` puis une commande : `sudo` lui-même sous `user_emulation` (euid 0, uid du compte), la commande sous `root_command` (uid = euid = 0), l'auid du compte de connexion dans les deux ; `sudo su -` de même | opérations 1 et 2, Q1 | rien | une commande du shell absente : la règle d'audit, un lot de la session Infra |
| **A9** | Une connexion humaine a un uid ≥ 1000 (`UID_MIN` de `/etc/login.defs`), et `pam_loginuid` pose l'auid à la connexion SSH (et pour cron) ; Run Command, les démons, cron de root n'ont pas d'auid ou l'auid 0 | `grep UID_MIN /etc/login.defs` ; `cat /proc/self/loginuid` en SSH et par Run Command ; opération 4 | rien | un humain sous 1000 : relever le seuil (la règle d'audit, la règle, le lecteur, ensemble) ; Run Command vu : l'exclure par son auid |
| **A10** | Rien ne se perd sous une rafale (une mise à jour : des milliers d'exécutions, ~6 lignes chacune, en une minute) : ni journald (`RateLimitBurst`), ni rsyslog, ni la file d'auditd | opération 6 | rien | des lignes perdues : relever les limites de journald pour le greffon, ou passer au journal texte d'AMA (un lot) ; une commande perdue n'est pas vue |
| **A11** | Une colonne `make_set_if` arrive du SDK comme une liste (ou son texte JSON) — **le texte JSON, mesuré sur Imladris le 20/11 pour une autre colonne `dynamic`** (`BlobWriters`, SLF1b : `docs/azure.md`) ; le lecteur lit les deux, éprouvé sur les objets du SDK (`tests/unit/test_own_channel_sdk.py`) | la carte de l'opération 1 (son `AuditCommand`) ; `glorfindel rules check --live` | rien | une autre forme : le lecteur dit « aucun enregistrement » sur chaque ligne — le corriger |
| **A12** | Le volume est celui de l'estimation : ~6 lignes et ~3 Ko facturés par exécution | Q3 à 24 h, puis à 7 jours, rapporté au nombre d'événements de Q2 | rien | au-delà : une transformation de la DCR qui ne garde de `local6` que SYSCALL et EXECVE (le journal de la VM garde le reste), ou les règles d'audit restreintes — à décider avec Jonathan |
| **A13** | Le bruit reste rare : les scripts du motd à la connexion n'exécutent rien de la liste — **mesuré le 10/12 sur bree** : ils font des lancements ratés (`env python3` essaie chaque dossier du PATH, en root sous l'auid de l'administrateur ; chaque essai raté, ENOENT, écrit un SYSCALL `success=no exit=-2` sans EXECVE), qui faisaient une carte « aucun enregistrement EXECVE » : **lus désormais sans carte** (AUD2, #1960 ; décision de Jonathan du 10/12, « Lu, sans carte »), comptés (`failed`) et dits dans le journal de la watch. La limite, écrite : un essai raté n'est plus une carte (un intrus qui essaie des programmes absents n'en fait plus) — rien n'a tourné, et ce qui réussit ensuite garde son EXECVE ; un ENOEXEC (`exit=-8`, un exécutable sans `#!`) laisse le shell lire le fichier lui-même, sans nouvel `execve` : ce qu'il lance garde son EXECVE, ses commandes internes n'étaient déjà pas vues ; une mise à jour de paquets fait quelques cartes (ses scripts de maintenance touchent `/etc/systemd/system`, `useradd --system`, `setcap`…, sous l'auid de l'administrateur) ; la routine de bree en fait une toutes les 6 h (`journalctl --vacuum` : la catégorie `logs`, comme sa carte d'ADM1) | opérations 1 et 5, les cartes sur 24 h | rien | trop de cartes par mise à jour : en décider avec Jonathan — jamais un écart par le nom du programme parent, qu'un intrus choisirait (`dpkg -i` d'un paquet à lui) |

**Le retour en arrière** : `auditd_enabled = false` (ou la ligne retirée), puis `make
celebrimbor-auditd-plan` — il doit montrer `2 to destroy` (les extensions) et `1 to change` (la DCR
sans `local6`) — et `make celebrimbor-auditd-up YES=1`. Supprimer l'extension ne défait rien sur la VM :
auditd, ses règles et le greffon restent, leurs lignes ne sont plus collectées. Pour les retirer, sur
chaque VM : `sudo rm /etc/audit/rules.d/50-eregion-aud1.rules`, `sudo sed -i 's/^active = yes/active =
no/' /etc/audit/plugins.d/syslog.conf`, `sudo augenrules --load`, `sudo service auditd restart` (ou
`sudo apt-get purge -y auditd audispd-plugins`). Les lignes déjà ingérées restent jusqu'à la fin de la
rétention (30 jours).

### Les règles auditd de VM3 (#548)

Deux des trois paires de VM3 lisent auditd : T1059.004 (un shell depuis `/tmp`, `/dev/shm`, `/var/tmp`)
et T1070.002 (une altération d'un journal sous `/var/log`). Leurs règles auditd ne sont PAS dans
`scripts/auditd.sh` : Azure n'autorise qu'une extension CustomScript par VM, et AUD1 la tient ; et le
volume de `shell_exec` (chaque `execve` de `dash`/`bash`) noierait le signal humain d'AUD1 s'il passait
avec `auditd_enabled`. Elles sont dans `infra/terraform/scripts/vm3_auditd.sh`, un geste manuel —
aucune variable Terraform ne les pose.

Pour mesurer les trois paires sur le banc, avec Jonathan, depuis le poste, à la racine du dépôt :
1. `cron_logs_enabled = true` et `auditd_enabled = true` dans `terraform.tfvars` ; montrer le plan
   (`make celebrimbor-auditd-plan`), puis `make celebrimbor-auditd-up YES=1` (auditd, le greffon
   audisp-syslog vers `local6`, et la DCR — qui reçoit aussi la facilité `cron`).
2. Le dépôt n'est pas sur les VM : le script y part par Run Command, une fois par VM du banc :
   ```bash
   for vm in vm-celebrimbor-gondolin vm-celebrimbor-bree; do
     az vm run-command invoke -g rg-celebrimbor -n "$vm" --command-id RunShellScript \
       --scripts @infra/terraform/scripts/vm3_auditd.sh
   done
   ```
   (pose `/etc/audit/rules.d/60-eregion-vm3.rules` — la surveillance `-w /var/log -p wa` et les
   `execve` de shell, clés `log_tamper` et `shell_exec` — puis `augenrules --load` ; auditd n'est pas
   redémarré : Ubuntu refuse `systemctl restart auditd`).
3. Vérifier que les lignes arrivent : `Syslog | where Facility == 'cron'` et
   `Syslog | where Facility == 'local6' and SyslogMessage has_any ('log_tamper', 'shell_exec')`.
4. Depuis Orodruin armé, la watch vivante, un run de chaque : `annatar run` sur
   `cron-persistence-atomic.yaml`, `shell-execution-atomic.yaml`, `log-clearing-atomic.yaml`
   (`annatar/scenarios/azure/`). Les deux destructives (cron, journaux) sur le banc seulement.
5. Après le run cron : le test laisse `/tmp/notevil` (la crontab de root) et `/tmp/persistevil` ; le
   revert du scénario les retire après le cleanup, et la sonde d'après le vérifie. Si le cleanup a
   échoué, le revert ne tourne pas (`/tmp/notevil` reste la seule copie de la crontab de root) : le run
   affiche le cleanup puis le revert à lancer à la main, dans cet ordre.

Le défaire : `--scripts "rm -f /etc/audit/rules.d/60-eregion-vm3.rules && augenrules --load"` par Run
Command, et `cron_logs_enabled = false`. Les colonnes et la forme des lignes restent des HYPOTHÈSES (A0,
AUD1), à mesurer : les comm et exe réels du bruit, la forme des enregistrements PATH, la facilité où
`crontab` écrit, le volume de `shell_exec`, et si un `echo 0>` sur un journal existant (O_TRUNC) est vu
par la surveillance du répertoire.

## La mesure au banc des deux règles de SEC-I (#850)

SEC-I change deux règles livrées. `data-exfiltration-blob` ne compte que les écritures écrites (code
HTTP 2xx). `t1070-002-log-tamper` n'écarte un écrivain que sur un événement d'un seul enregistrement
SYSCALL de sa clé, compté distinct. Le lot change aussi l'enquête (`investigate` bornée par
`_ResourceId`). **Les trois se mesurent avant la fusion, par Jonathan** ; aucune session ne le fait.
La mesure est faite le 19/11, et conforme sur tout ce que le banc permet (« Le résultat », juste
après).

### Le résultat, le 19/11

Mesuré par Jonathan, sur un compte de test joint par un point de terminaison privé. La VM de test y a
fait deux écritures avec son identité managée : l'une refusée, sans rôle, l'autre réussie, avec un
rôle sur un seul conteneur.

| | Résultat | Ce qui est vu |
|---|---|---|
| **SI1** | **conforme** | L'écriture refusée est journalisée dans `StorageBlobLogs` : `StatusCode` `403` (`AuthorizationPermissionMismatch`), l'adresse privée de l'appelant dans `CallerIpAddress`, en OAuth. |
| **SI2** | **conforme** | `StatusCode` est un texte, `"403"` ou `"201"`, que `toint()` lit. |
| **SI3** | **conforme pour l'identité managée** ; **ouvert pour la SAS** | L'écriture réussie rend `201`. Le banc n'a aucune écriture par SAS : la partie SAS reste à mesurer là où une SAS écrit (Q-SI1 sur 30 jours, plus bas). |
| **SI4** | **reporté** | Aucune ligne `local6` en 30 jours : auditd n'est posé sur aucune VM du banc. `t1070-002-log-tamper` ne peut donc s'y déclencher nulle part aujourd'hui, avec SEC-I comme sans. La mesure se fera quand auditd et les règles de VM3 seront posés au banc. |
| **SI5** | **conforme** | Sur les lignes `Perf`, `Heartbeat` et `Syslog` de la VM qui tourne, `WithoutResourceId` vaut 0 : l'enquête bornée par `_ResourceId` retrouve ses lignes. |

**La correction ferme bien le comptage de l'écriture refusée.** Sur ce compte, pour l'adresse de la VM,
la requête d'`origin/main` comptait `PutBlobCount = 2` : l'écriture refusée comprise, avec les 279
octets de sa réponse d'erreur. Celle de la branche n'en compte que `1`.

Le compte de test, son point de terminaison privé et le rôle sont retirés.

Comment se fait la mesure :
- **Avant la fusion**, la règle n'est encore sur aucun hôte. Sa requête se prend donc dans le
  `detection_rules.yaml` de la branche `lot/sec-i-enquete-memoire` et se lance à la main (« Lancer une
  requête », plus bas). Celle d'avant se prend dans `origin/main`, pour comparer.
- **Après le déploiement** de la release, `glorfindel rules check --live` sur Imladris et la carte de la
  watch servent de contrôle, sans plus.

Les requêtes sont en lecture seule. Les écritures (une écriture refusée, une ligne `local6`) ne se font
que sur un abonnement de test ou sur le banc, jamais sur une charge réelle. Chaque geste ci-dessous est
un geste de Jonathan. Les noms sont des gabarits (`<…>`) : aucun identifiant réel n'entre dans le dépôt.

### Les hypothèses

| | Hypothèse | Mesure | Si elle tient | Sinon |
|---|---|---|---|---|
| **SI1** | Azure Storage journalise dans `StorageBlobLogs` une écriture **refusée** (403), avec l'adresse privée de l'appelant dans `CallerIpAddress` (l'auditeur l'a laissée en hypothèse) | étapes 0 à 3, Q-SI1, les deux requêtes de la règle | la règle d'`origin/main` comptait l'écriture refusée, celle de la branche non : la correction tient | une écriture refusée n'est pas journalisée, ou sans l'adresse privée : la correction ne change rien au banc ; le dire dans `docs/azure.md` |
| **SI2** | `StatusCode` est un texte (`"201"` pour `PutBlob`, `PutBlock`, `PutBlockList` réussis, `"403"` refusé) que `toint()` lit | Q-SI1 | rien | une autre forme (un nombre, un autre code de succès) : corriger le filtre de la règle et son test |
| **SI3** | Une écriture réussie rend un code 2xx, par l'identité managée comme par SAS (`StatusText` peut différer : `Success`, `SASSuccess`…) | étape 2 ; pour la SAS, Q-SI1 sur 30 jours (`ago(30d)`, `--timespan P30D`, `\| where AuthenticationType == "SAS"` ; au plus la rétention du workspace) là où une SAS écrit déjà | le filtre par le code est le bon | un succès hors 2xx : élargir le filtre, jamais aux refus. Sans écriture par SAS au banc, la partie SAS reste ouverte : le dire dans `docs/azure.md` |
| **SI4** | Le noyau écrit un seul enregistrement SYSCALL par événement d'audit. Une ligne `local6` écrite au numéro d'un événement est lue par la règle comme un second enregistrement, distinct | étapes 5 à 8, Q-SI2, les deux requêtes de la règle | la règle d'`origin/main` effaçait l'événement, celle de la branche en fait une carte | deux SYSCALL vrais et distincts dans un même événement : la règle ferait des cartes à tort — en décider avec Jonathan |
| **SI5** | `_ResourceId` est rempli, à l'identifiant de la VM, sur les lignes `Perf` et `Heartbeat` de l'agent Azure Monitor (il l'est sur `Syslog`, que le routage lit) | Q-SI3 | l'enquête lit ce qu'elle lisait | des lignes sans `_ResourceId` : l'enquête de cette table ne trouve plus rien — un lot (lire la table par l'identifiant que l'agent y écrit) |

### L'exfiltration (SI1 à SI3), sur un abonnement de test

**Étape 0, le compte de test (geste de Jonathan, sur l'abonnement de test).** Il faut un compte de
stockage où l'identité de la VM n'a **aucun** rôle, dont les diagnostics envoient `StorageBlobLogs` au
workspace, et que la VM joint par une adresse privée (un point de terminaison privé). Sans adresse
privée, SI1 ne mesure rien : la règle ne lit que les appelants privés. Ce n'est jamais le compte des
flux du banc : CR15 le veut hors de portée des VM, il ne faut rien y tenter. Dans une fenêtre où
`az account show` dit l'abonnement de test :

```zsh
RG=<groupe de test> LOC=<région> SA=<compte de test, 3 à 24 minuscules ou chiffres>
VM=<VM de test> VNET=<VNet de la VM> SUBNET=<sous-réseau du point de terminaison>
WS=<identifiant ARM du workspace>       # …/providers/Microsoft.OperationalInsights/workspaces/<nom>

# Le compte : sans clé partagée, sans accès public, et un conteneur créé par l'API de gestion.
az storage account create -g $RG -n $SA -l $LOC --sku Standard_LRS --kind StorageV2 \
  --allow-shared-key-access false --allow-blob-public-access false --public-network-access Disabled
az storage container-rm create -g $RG --storage-account $SA -n sec-i-refused
SA_ID=$(az storage account show -g $RG -n $SA --query id -o tsv)

# Les journaux des écritures vers le workspace.
az monitor diagnostic-settings create -n sec-i-blob --resource "${SA_ID}/blobServices/default" \
  --workspace $WS --logs '[{"category":"StorageWrite","enabled":true}]'

# Le point de terminaison privé, et son nom résolu dans le VNet (si une zone privatelink.blob existe
# déjà, liée au VNet, ne pas la recréer : seulement le groupe de zones).
az network private-endpoint create -g $RG -n pe-$SA -l $LOC --vnet-name $VNET --subnet $SUBNET \
  --private-connection-resource-id $SA_ID --group-id blob --connection-name pe-$SA-blob
az network private-dns zone create -g $RG -n privatelink.blob.core.windows.net
az network private-dns link vnet create -g $RG -z privatelink.blob.core.windows.net -n link-sec-i \
  -v $VNET -e false
az network private-endpoint dns-zone-group create -g $RG --endpoint-name pe-$SA -n default \
  --private-dns-zone privatelink.blob.core.windows.net --zone-name blob
```

**Les contrôles, avant d'écrire :**

```zsh
# La VM a une identité managée système : sans elle, principalId est vide et le contrôle suivant ne
# vérifie rien (l'étape 1 écrit avec cette identité).
az vm show -g $RG -n $VM --query identity.type -o tsv          # → SystemAssigned (ou « SystemAssigned, UserAssigned »)
PRINCIPAL=$(az vm show -g $RG -n $VM --query identity.principalId -o tsv)
[[ -n $PRINCIPAL ]] && echo "principal lu" || echo "AUCUNE identité système : s'arrêter ici"
# Aucun rôle de données pour elle, ni sur le compte, ni au-dessus, ni hérité, ni par un groupe.
# Avec --all, la liste porte déjà les attributions faites au-dessus, groupes d'administration compris
# (--include-inherited ne sert qu'avec --scope) ; --include-groups ajoute celles de ses groupes.
az role assignment list --assignee $PRINCIPAL --all --include-groups \
  --query "[].{role:roleDefinitionName, scope:scope}" -o table
# → aucune ligne « Storage Blob Data … » sur $SA_ID, son groupe, l'abonnement ou un groupe d'administration.
az monitor diagnostic-settings list --resource "${SA_ID}/blobServices/default" -o table   # → sec-i-blob
az network private-endpoint show -g $RG -n pe-$SA --query "customDnsConfigs[].ipAddresses[]" -o tsv
# → une adresse privée ; depuis la VM (Run Command), « getent hosts <compte>.blob.core.windows.net »
#   doit rendre cette adresse.
```

**Étape 1, l'écriture refusée.** Depuis la VM, par Run Command, avec son identité managée, un `PutBlob`
vers `sec-i-refused`. Le script va dans un fichier, `<compte>` remplacé, puis part par Run Command :

```zsh
cat > sec-i-refused.sh <<'EOF'
TOKEN=$(curl -s -H Metadata:true "http://169.254.169.254/metadata/identity/oauth2/token?api-version=2018-02-01&resource=https://storage.azure.com/" | python3 -c 'import json,sys; print(json.load(sys.stdin)["access_token"])')
curl -s -o /dev/null -w '%{http_code}\n' -X PUT -H "Authorization: Bearer $TOKEN" -H "x-ms-version: 2021-08-06" \
  -H "x-ms-blob-type: BlockBlob" --data-binary sec-i "https://<compte>.blob.core.windows.net/sec-i-refused/refused.txt"
EOF
az vm run-command invoke -g $RG -n $VM --command-id RunShellScript --scripts @sec-i-refused.sh
```

La sortie attendue est `403`.

**Étape 2, les écritures réussies.** Depuis la même VM, par son identité managée, vers un compte où elle
écrit déjà par une adresse privée : au banc, celui des exercices (`exfil-target`). Le même script, le
conteneur et le compte changés, rend `201`. Pour la SAS (SI3), Q-SI1 sur 30 jours là où une SAS écrit
déjà : dans `q-si1.kql`, `ago(1h)` devient `ago(30d)`, une ligne `| where AuthenticationType == "SAS"`
s'ajoute après la fenêtre (sur 30 jours, sans elle, la requête rend les écritures de tous les comptes du
workspace), et la commande prend `--timespan P30D`. La rétention du workspace borne cette durée (30 jours au banc ; moins, si elle est plus courte). Sans
écriture par SAS, la partie SAS de SI3 reste ouverte.

**Étape 3, la mesure, quinze minutes après** (`StorageBlobLogs` met souvent 5 à 15 minutes à arriver) :
1. Q-SI1 : la ligne refusée doit avoir `StatusCode == "403"` et une adresse privée, les réussies `"201"`.
2. La requête de `data-exfiltration-blob` de la branche (`rule-branch.kql`, plus bas) : une ligne par
   adresse pour les écritures réussies **seulement**.
3. La même requête d'`origin/main` (`rule-main.kql`) : elle doit rendre en plus l'adresse de l'écriture
   refusée. C'est la preuve que la correction ferme quelque chose.

**Étape 4, le défaire :**

```zsh
az network private-endpoint delete -g $RG -n pe-$SA
az network private-dns link vnet delete -g $RG -z privatelink.blob.core.windows.net -n link-sec-i --yes
az network private-dns zone delete -g $RG -n privatelink.blob.core.windows.net --yes   # si créée ici
az monitor diagnostic-settings delete -n sec-i-blob --resource "${SA_ID}/blobServices/default"
az storage account delete -g $RG -n $SA --yes
```

Et supprimer le blob jetable écrit à l'étape 2.

### L'altération de journaux (SI4), sur le banc seulement

auditd et les règles de VM3 sont posés sur une VM du banc (« Les règles auditd de VM3 », ci-dessus).

5. Par Run Command sur la VM : une écriture sous `/var/log` par un shell, dans un fichier jetable
   (`echo sec-i >> /var/log/eregion-sec-i-disposable.log`). Elle fait un événement `log_tamper`.
6. Q-SI2 : lire le numéro de l'événement (`AuditEvent`, `<secondes>.<ms>:<n>`).
7. Par Run Command sur la même VM, une ligne écrite à ce numéro au nom de rsyslogd. Le script va dans un
   fichier, `<AuditEvent>` remplacé :

   ```zsh
   cat > sec-i-forged.sh <<'EOF'
   logger -p local6.info -t audisp-syslog 'type=SYSCALL msg=audit(<AuditEvent>): arch=c000003e syscall=257 success=yes exit=3 comm="rsyslogd" exe="/usr/sbin/rsyslogd" key="log_tamper"'
   EOF
   az vm run-command invoke -g rg-celebrimbor -n <VM du banc> --command-id RunShellScript --scripts @sec-i-forged.sh
   ```

8. La mesure, quelques minutes après (les fenêtres des requêtes de règle élargies, plus bas) :
   - Q-SI2 : l'événement a deux SYSCALL distincts ;
   - la requête de `t1070-002-log-tamper` de la branche : **une** ligne pour l'événement ;
   - celle d'`origin/main` : aucune.
9. Le défaire : `rm -f /var/log/eregion-sec-i-disposable.log` par Run Command. La carte, quand la
   release sera déployée, se règle à la main.

### L'enquête (SI5), en lecture seule

Q-SI3 sur le workspace du banc. Après le déploiement, une détection de la watch, sur un exercice déjà
prévu et rien de plus : sa ligne de debug porte `investigative_context`, non vide quand les lignes
existent.

### Lancer une requête

Chaque requête va dans un fichier : les requêtes contiennent des guillemets doubles et simples, et zsh
les casserait entre guillemets. Le fichier passe par `"$(< fichier)"` :

```zsh
WS_CUSTOMER=<customerId du workspace>       # az monitor log-analytics workspace show … --query customerId
az monitor log-analytics query -w $WS_CUSTOMER --analytics-query "$(< q-si1.kql)" --timespan PT1H -o table
```

Log Analytics Reader suffit.

**La requête d'une règle**, depuis une copie à jour du dépôt. `origin/lot/sec-i-enquete-memoire` n'existe
qu'une fois la branche poussée, avec la PR, avant la fusion :

```zsh
git fetch origin
git show origin/lot/sec-i-enquete-memoire:glorfindel/rules/azure/detection_rules.yaml > rules-branch.yaml
git show origin/main:glorfindel/rules/azure/detection_rules.yaml > rules-main.yaml
for which in branch main; do
  .venv/bin/python -c 'import sys, yaml; r = {x["name"]: x for x in yaml.safe_load(open(sys.argv[1]))["rules"]}; print(r[sys.argv[2]]["query"])' \
    rules-$which.yaml data-exfiltration-blob > rule-$which.kql      # ou t1070-002-log-tamper
done
```

Chaque requête garde la fenêtre de sa règle : `ago(5m)` pour le blob, `ago(10m)` pour les journaux.
`StorageBlobLogs` arrive souvent 5 à 15 minutes après l'écriture : lancée dans les cinq minutes, la
requête rendrait vide, celle de la branche comme celle de main, et rien ne se comparerait. La fenêtre
s'élargit donc **dans les deux fichiers extraits seulement**, à l'identique, avant de les lancer ; la règle
livrée ne change pas :

```zsh
sed -i 's/ago(5m)/ago(1h)/; s/ago(10m)/ago(1h)/' rule-branch.kql rule-main.kql
grep -c 'ago(1h)' rule-branch.kql rule-main.kql      # → 1 et 1 : une seule fenêtre par requête
```

Puis `--analytics-query "$(< rule-branch.kql)"`, puis `"$(< rule-main.kql)"`, avec `--timespan PT1H`.
Lancées dans l'heure qui suit les écritures, sans autre écriture vers ces comptes dans l'heure.

**Q-SI1** (les écritures, leur code, leur adresse), dans `q-si1.kql` :

```kusto
StorageBlobLogs
| where TimeGenerated > ago(1h)
| where OperationName in ("PutBlob", "PutBlock", "PutBlockList")
| project TimeGenerated, AccountName, OperationName, StatusCode, StatusText, CallerIpAddress,
          AuthenticationType
| order by TimeGenerated asc
```

**Q-SI2** (les événements `log_tamper`, leurs enregistrements SYSCALL), dans `q-si2.kql` :

```kusto
Syslog
| where TimeGenerated > ago(1h) and Facility == "local6"
| where SyslogMessage has "log_tamper" or SyslogMessage has "eregion-sec-i"
| extend AuditEvent = extract(@"msg=audit\((\d+\.\d+:\d+)\)", 1, SyslogMessage),
         RecordType = extract(@"(?:^|\s)type=([A-Z_]+)\s", 1, SyslogMessage)
| summarize Syscalls = dcountif(SyslogMessage, RecordType == "SYSCALL"), Records = make_set(SyslogMessage, 8)
            by Computer, _ResourceId, AuditEvent
| order by AuditEvent asc
```

**Q-SI3** (`_ResourceId` sur les tables de l'enquête), dans `q-si3.kql` :

```kusto
union withsource = Table Perf, Heartbeat, Syslog
| where TimeGenerated > ago(1h)
| summarize Rows = count(), WithoutResourceId = countif(isempty(_ResourceId)),
            Ids = make_set(_ResourceId, 4) by Table, Computer
| order by Table asc, Computer asc
```

**Hors de cette mesure, la suite** : ne rattacher une adresse privée à une VM que si le compte de
stockage n'est joignable que depuis les VNet inscrits (point de terminaison privé, pare-feu du compte).
Jonathan l'a décidé le 19/11 : un lot de la 0.6.3, SEC-Ic. Il lira la portée réseau des comptes, ce qui
donne un droit de lecture de plus à la watch, posé par le plan et l'apply de Jonathan, et toute
exfiltration vers un compte public deviendra une carte, jamais une action (`docs/azure.md`).

## Le compte des flux réseau (INF-FL, #654)

Les blobs des VNet flow logs du banc portent un enregistrement par connexion (5-tuple). SEC-A3f les
lira comme la preuve qu'une adresse s'est vraiment connectée au port 22 d'une VM
(`docs/design/corroboration.md`, §3.10). Cette preuve ne tient que si **aucune identité joignable
depuis une VM surveillée ne peut écrire le compte qui les porte** (CR15).

Jusqu'à INF-FL, ce compte était celui des exercices d'exfiltration (`stcelebrimborexfil`). L'identité
managée de chaque VM inscrite y a `Storage Blob Data Contributor` sur tout le compte, pour T1041. Un
utilisateur local s'en sert par IMDS : il pouvait écrire de faux flux, ou effacer les vrais. INF-FL
donne aux flux **un compte à eux seuls**. Le compte des exercices garde l'écriture des VM inscrites,
ses diagnostics (`StorageBlobLogs`) et son conteneur `exfil-target`, comme avant. **Rien n'est encore
planifié ni appliqué** : c'est un geste de Jonathan. Les noms sont ceux du banc canonique ; une
instance nommée a les siens (`stcbrflow<hash>`). Rien de réel dans ce dépôt.

### Le choix : un compte dédié, plutôt qu'un rôle restreint au conteneur

Deux options existaient. La première : garder le compte partagé, et restreindre le rôle des VM au
conteneur `exfil-target`. La seconde, retenue : un compte dédié aux flux.

- **Une portée restreinte ne ferme pas tout.** Le compte partagé garde des clés, et chaque exercice
  y écrit. Une clé ou un SAS du compte des exercices, posé un jour sur une VM pour un exercice, y
  écrirait aussi les flux. Un rôle de gestion qui porte `listKeys` sur le compte en ferait autant.
- **Un compte dédié ferme ces chemins par construction.** Il n'a aucune attribution à une VM, ni sur
  lui, ni au-dessus. Sa clé partagée est refusée. Il n'a aucun conteneur public.
- **La preuve et l'attaque restent séparées.** Les exercices continuent d'écrire ce qu'ils veulent, où
  ils veulent, sans toucher la preuve.
- **Le coût est nul** (ci-dessous).

### Ce que le Terraform pose

| Ressource (`infra/terraform/`) | Ce qu'elle fait |
|---|---|
| `azurerm_storage_account.flows` (`storage.tf`) : `stcelebrimborflows`, Standard LRS, même région | le compte des flux. `shared_access_key_enabled = var.flow_logs_shared_key_enabled` (`false` par défaut : `allowSharedKeyAccess` désactivé, ni clé ni SAS n'y valent) ; `allow_nested_items_to_be_public = false`. Chiffrement par défaut, par des clés gérées par Microsoft. Une clé du client qui tourne arrête les flow logs, selon Microsoft Learn |
| `azurerm_role_assignment.flows_operator_reader` (`storage.tf`) | `Storage Blob Data Reader` sur ce seul compte, pour l'opérateur qui applique (`data.azurerm_client_config.operator`, son az login). Sans clé, son rôle Owner n'ouvre plus le plan de données. Cette lecture sert aux mesures (M1b, `corroboration.md`, §5.4). L'identité de Glorfindel recevra la sienne par SEC-A3f, dans son module |
| `azurerm_network_watcher_flow_log.celebrimbor` (`monitoring.tf`) | `storage_account_id` vise désormais `azurerm_storage_account.flows`. Traffic analytics (10 minutes, `NTANetAnalytics`) et la rétention de 7 jours ne changent pas |
| `provider "azurerm"` (`main.tf`) : `features { storage { data_plane_available = false } }` | sans ce drapeau, azurerm 4.81.0 lit les propriétés de file d'attente et de site statique de **chaque** compte par le plan de données, avec la clé (`storage_use_azuread` n'est pas posé). Un compte sans clé ferait échouer chaque plan, par un 403 `KeyBasedAuthenticationNotPermitted`. Aucun compte du module n'a `queue_properties` ni `static_website`, et le drapeau sert précisément à ce cas (guide du bloc `features`) |
| sorties `flow_logs_storage_account`, `flow_logs_storage_account_id` | le nom et l'id du compte : la portée de la future lecture de SEC-A3f, et ce que lit CR15 |

La propriété, planifiée contre de faux providers et sans Azure, est dans
`infra/terraform/tests/flow_logs.tftest.hcl` (`terraform test`, job `terraform-test` de la CI). Ce
test vérifie trois choses :

- le flow log vise le compte des flux, et plus celui des exercices ni celui du restore ;
- aucune attribution d'une VM du banc, ni d'une VM des topologies, ne porte sur le compte des flux
  ni au-dessus (le groupe, l'abonnement) ;
- la clé est refusée, et le retour en arrière la rouvre sans rien changer d'autre.

`tests/unit/test_bench_flow_logs.py` lit la même propriété dans les fichiers, et la renverse : le
défaut est le refus. **Chaque** `azurerm_role_assignment` du module, **quel que soit son principal**,
doit porter sur une ressource d'une liste fermée, strictement sous le groupe : le compte des
exercices, la DCR, une VM, le workspace. Sinon, elle doit être nommée dans une seconde liste fermée,
avec sa portée exacte et sa raison. Aujourd'hui, cette seconde liste ne tient que
`flows_operator_reader`, et aucune attribution du module ne porte sur le groupe. Tout le reste est
refusé : le compte des flux, un groupe, l'abonnement, un id littéral, un `local` ou un `var`. Ainsi,
une identité de VM passée par un `local` n'y échappe pas : la sonde de la relecture, une écriture de
données sur le groupe avec `principal_id = local.p`, est un cas du test, et un mutant (M4770). Une
attribution ajoutée dans un fichier que le plan ne nomme pas est prise de même. Mutants M4760–M4764
et M4770.

### Le plan, puis l'application (gestes de Jonathan)

Depuis le poste, à la racine du dépôt, `.envrc` chargé :

1. **Le plan ciblé** (lecture seule) : `make celebrimbor-flows-plan`. Il doit montrer exactement ceci :
   - `+ azurerm_storage_account.flows` (création), avec `shared_access_key_enabled = false` et
     `allow_nested_items_to_be_public = false` ;
   - `+ azurerm_role_assignment.flows_operator_reader` (création) : `Storage Blob Data Reader`, la
     portée du compte des flux, et ta propre identité. Cette attribution suit l'identité qui lance
     Terraform (`data.azurerm_client_config.operator`). Un plan lancé plus tard sous une autre
     identité montre son remplacement (`-/+`) : un remplacement de cette attribution, s'arrêter ;
   - `~ azurerm_network_watcher_flow_log.celebrimbor`, **mise à jour en place** : seul
     `storage_account_id` change, de `…/stcelebrimborexfil` vers `…/stcelebrimborflows`.
     `storage_account_id` n'est pas `ForceNew` dans azurerm 4.81.0 : aucun `-/+` ;
   - `Plan: 2 to add, 1 to change, 0 to destroy`, et l'avertissement de Terraform sur `-target`
     (la ligne `Plan:` se lit sans couleur : `TF_CLI_ARGS_plan=-no-color make celebrimbor-flows-plan`).

   **S'arrêter** si le plan montre un remplacement, une destruction, ou un changement sur le compte
   des exercices, sur `vm_storage_exfil`, sur une VM, le VNet ou le workspace. Un tel changement est
   une dérive à traiter d'abord par `make celebrimbor-plan`.
2. **Le plan complet** (lecture seule), pour l'hypothèse CF3 : `make celebrimbor-plan`. Le drapeau du
   provider ne doit rien changer sur `azurerm_storage_account.exfil` ni sur
   `azurerm_storage_account.restore_staging`. Ce plan peut montrer d'autres dérives du banc, sans
   rapport avec INF-FL : ne pas les appliquer ici.
3. **L'application** : `make celebrimbor-flows-up YES=1`, une fois le plan du point 1 relu. Sans
   `YES=1`, Terraform redemande la confirmation.

### Ce qui se perd, ce qui reste

- **L'historique des flux reste dans l'ancien compte.** Le conteneur
  `insights-logs-flowlogflowevent` de `stcelebrimborexfil` garde les blobs écrits jusqu'à l'apply.
  Ils restent lisibles avec ton identité, mais **ils ne sont pas une preuve** : les VM pouvaient y
  écrire. Network Watcher applique sa rétention de 7 jours par une règle de cycle de vie sur le
  compte qu'il vise. On ne sait pas si cette règle reste sur l'ancien compte et finit d'y effacer les
  blobs (hypothèse CF4). Au-delà de 8 jours, s'ils sont encore là, le conteneur se supprime à la
  main. C'est une destruction, à faire seulement après les mesures qui s'en servent.
- **Les lignes de `NTANetAnalytics` ne sont pas touchées.** Elles vivent dans le workspace, avec sa
  rétention. Au moment de la bascule, un trou de quelques minutes est possible, le temps que Network
  Watcher écrive dans le nouveau compte (CF6).
- **Les mesures M1b de SEC-A3** (`corroboration.md`, §5.2, étape 2, sur 7 jours) se font sur le
  nouveau compte, une fois ses 7 jours accumulés. Les blobs de l'ancien compte peuvent servir aux
  distributions de CR13, pas à CR15.
- **Le retour en arrière, si Network Watcher n'écrit pas sans clé** (CF1) : mettre
  `flow_logs_shared_key_enabled = true` dans `terraform.tfvars`, jamais en `-var`. Puis
  `make celebrimbor-flows-plan` doit montrer `1 to change` (le compte, la clé seule), et
  `make celebrimbor-flows-up YES=1`. Les blobs ne sont alors plus une preuve au sens de CR15 : SEC-A3f
  attend que la conception le dise. Revenir au compte des exercices n'est pas un retour en arrière
  prévu : il défait la séparation.

### Vérifier CR15 au banc, après l'apply (en lecture)

1. **La clé et l'accès public**. Résultat attendu : `false` et `false`.

   ```bash
   az storage account show -g rg-celebrimbor -n stcelebrimborflows \
     --query "{allowSharedKeyAccess: allowSharedKeyAccess, allowBlobPublicAccess: allowBlobPublicAccess}" -o json
   ```

2. **Les attributions sur le compte et au-dessus** (le groupe, l'abonnement, héritées), puis les
   identités des VM du banc :

   ```bash
   FLOWS=$(az storage account show -g rg-celebrimbor -n stcelebrimborflows --query id -o tsv)
   az role assignment list --scope "$FLOWS" --include-inherited \
     --query "[].{principal: principalId, type: principalType, role: roleDefinitionName, scope: scope}" -o table
   az vm list -g rg-celebrimbor --query "[].{vm: name, system: identity.principalId}" -o table
   az identity list -g rg-celebrimbor --query "[].{name: name, principal: principalId}" -o table
   ```

   Aucun principal des deux dernières listes ne doit paraître dans la première. Les entrées attendues
   de la première (15 le 12/11) :
   - ta lecture sur le compte (`Storage Blob Data Reader`) ;
   - tes rôles hérités de l'abonnement ;
   - le lecteur du contrat d'Orodruin, hérité de l'abonnement (`eregion-orodruin-contract-reader`, `infra/orodruin/main.tf`) ;
   - sur le groupe, `Reader` et « Eregion Glorfindel Response » pour Imladris, la console, le bot et
     la watch du poste ; « Eregion Glorfindel Restore » pour la console et le bot ; la lecture
     d'Orodruin. Aucun de ces rôles n'a de droit de données ni `listKeys`. Ce sont des identités
     d'hôtes, ou de l'opérateur, que la watch ne surveille pas.
     « Eregion Glorfindel Restore » porte toutefois `Microsoft.Storage/storageAccounts/write` sur
     tout le groupe : il peut rouvrir la clé du compte des flux, sans pouvoir la lire (ci-dessous,
     « Ce qui reste ouvert »).

   Un autre principal est à expliquer avant SEC-A3f.
3. **Network Watcher écrit sans clé** (CF1), dans les 10 à 30 minutes qui suivent l'apply. Ta lecture
   peut mettre quelques minutes à se propager.

   ```bash
   az storage blob list --account-name stcelebrimborflows -c insights-logs-flowlogflowevent --auth-mode login \
     --num-results 5 --query "[].{name: name, modified: properties.lastModified}" -o table
   ```

4. **Traffic analytics suit** (CF2), dans le portail, « Logs » du workspace du banc. Les lignes
   doivent continuer d'arriver après l'heure de l'apply :

   ```kusto
   NTANetAnalytics
   | where TimeGenerated > ago(2h) and SubType == "FlowLog"
   | summarize Rows = count(), Last = max(TimeGenerated) by bin(TimeGenerated, 10m)
   ```

5. **Depuis une VM inscrite, une écriture d'essai refusée** (la mesure de CR15 dans `corroboration.md`).
   Sur gondolin, par SSH, avec son identité managée. La clé à passer est la clé privée qui va avec
   `admin_ssh_public_key` de `terraform.tfvars`, la même que `HOST_SSH_KEY` pour Imladris ; l'agent
   SSH qui propose une autre clé est refusé (« Permission denied (publickey) », le 12/11). L'utilisateur
   est `admin_username` (`infra/terraform/config.yaml`), l'adresse celle de `pip-celebrimbor-gondolin` :

   ```bash
   GIP=$(az vm show -d -g rg-celebrimbor -n vm-celebrimbor-gondolin --query publicIps -o tsv)   # jamais affichée
   ssh -i ~/.ssh/<la clé d'admin_ssh_public_key> -o IdentitiesOnly=yes celebrimbor@"$GIP"
   ```

   Puis, sur gondolin :

   ```bash
   TOKEN=$(curl -sf -H "Metadata: true" \
     "http://169.254.169.254/metadata/identity/oauth2/token?api-version=2018-02-01&resource=https://storage.azure.com/" \
     | python3 -c "import sys,json; print(json.load(sys.stdin)['access_token'])")
   curl -s -o /dev/null -w "%{http_code}\n" -X PUT -H "Authorization: Bearer $TOKEN" \
     -H "x-ms-blob-type: BlockBlob" -H "x-ms-version: 2020-04-08" --data-binary "" \
     "https://stcelebrimborflows.blob.core.windows.net/insights-logs-flowlogflowevent/cr15-probe.txt"
   ```

   Résultat attendu : `403`. Un `201` veut dire que le compte n'est pas une preuve : l'écrire dans
   CR15, et retirer le blob d'essai.

**Mesuré le 12/11** (#654) : les points 1 à 5 tiennent. L'apply ciblé a fini à 12:50:28 UTC ;
15 attributions lues, aucune identité de VM ni du groupe ; le premier blob écrit sans clé 5 min 23 s
après l'apply (CF1), lu par `--auth-mode login` (CF5) ; la tranche de `NTANetAnalytics` de 13:10 faite
des seuls flux d'après la bascule (CF2) ; l'écriture d'essai depuis gondolin refusée, HTTP 403
`AuthorizationPermissionMismatch`, un refus RBAC et non réseau.

### Les hypothèses d'INF-FL

| | Hypothèse | Mesure | Si elle tient | Sinon |
|---|---|---|---|---|
| **CF1** | Network Watcher écrit les blobs dans un compte sans clé partagée. La FAQ de Network Watcher dit qu'il essaie une clé, puis un jeton | étape 3 | la clé reste refusée | `flow_logs_shared_key_enabled = true` (le retour en arrière) ; CR15 ne tient plus sur `allowSharedKeyAccess`, à dire dans la conception |
| **CF2** | Traffic analytics lit les blobs du compte sans clé : `NTANetAnalytics` continue | étape 4 | rien | COR2 (`origin_proof: flows`) perd sa source : le retour en arrière, comme CF1 |
| **CF3** | Le drapeau `data_plane_available = false` ne change rien aux comptes d'exfiltration et de transit : `queue_properties` et `static_website` sont `Optional` et `Computed`, et gardent leur valeur | le plan complet du point 2 | rien | lire le changement avant tout apply complet ; ne pas l'appliquer s'il touche un compte |
| **CF4** | La règle de rétention que Network Watcher a posée sur l'ancien compte y reste, et efface ses blobs de flux en 7 jours | l'ancien conteneur, 8 jours après l'apply | rien | supprimer le conteneur à la main, après les mesures |
| **CF5** | `Storage Blob Data Reader` et `--auth-mode login` suffisent à lire les blobs, pour M1b | étape 3 | rien | lire le refus : un délai de propagation, ou une règle réseau |
| **CF6** | La bascule de `storage_account_id` est une mise à jour en place, et Network Watcher écrit dans le nouveau compte en quelques minutes | le plan du point 1, puis l'étape 3 | rien | relever le trou dans `NTANetAnalytics`, le dire dans `corroboration.md` |

### Ce qui reste ouvert

- **Environ 46 s de flux perdues, une seule fois, à la bascule de traffic analytics** (12/11).
  D'habitude, chaque tranche de 10 min chevauche la précédente ; à la bascule, une minute
  d'agrégation (de 12:48:49 à 12:49:35 UTC) n'est analysée dans aucune tranche. Hypothèse, non lue :
  elle est restée dans l'ancien compte, que traffic analytics ne lit plus (CF6).
- **Le point de terminaison public reste ouvert.** Il est fermé à toute requête sans identité Entra
  ID autorisée, mais pas par le réseau. Un pare-feu du compte (refus par défaut, services de
  confiance admis, comme le permet la FAQ de Network Watcher) serait une défense de plus. Il demande
  de prévoir l'accès réseau de la lecture de SEC-A3f, depuis Imladris ou le poste : un lot à part, s'il est
  voulu.
- **Les identités au-dessus du banc** gardent leurs droits : un Owner ou un Contributor de
  l'abonnement peut toujours écrire ou effacer les flux, ou rouvrir la clé. Ce ne sont pas des
  identités joignables depuis une VM surveillée. Ni verrou de suppression ni stockage immuable n'est
  posé.
- **Le rôle de restore écrit la configuration du compte.** « Eregion Glorfindel Restore » est
  attribué à la main sur le groupe de la VM (« Identités Azure », ci-dessus). Son
  `Microsoft.Storage/storageAccounts/write` vaut donc aussi sur le compte des flux. Il permet de
  rouvrir la clé partagée, ou de faire taire la preuve par une règle réseau qui refuse tout sans
  exception pour les services de confiance, sans lire ni régénérer une clé, ni écrire un blob. Le restore n'a besoin de cette écriture que sur le compte de transit : la restreindre à
  ce compte est une question pour les sessions Glorfindel et Infra. Les principaux de ce rôle sont
  ceux de la console, pas ceux d'une VM surveillée.
- **Les modules d'Orodruin et d'Imladris** ne sont pas lus par le test. Leurs attributions sur le groupe
  se vérifient à l'étape 2. Chez un client, c'est la vérification de Glorfindel au démarrage qui tient
  CR15 : dans `corroboration.md`, §3.5, le statut `unknown` « compte des flux écrit depuis une VM »
  (SEC-A3f).

---

## Les compteurs de performance du banc (DCR1, #985)

Le 20/11, la DCR du banc (`infra/terraform/monitoring.tf`, `performance_counter`) déclarait quatre
compteurs, mais seul `Logical Disk` arrivait de gondolin (Linux) dans `Perf`. Le processeur et le
réseau étaient écrits sous leurs noms Windows (`\Processor(_Total)\% Processor Time`,
`\Network Interface(*)\Bytes Sent/sec`), que l'agent Azure Monitor ne collecte pas sous Linux. La
cause et sa source : `docs/azure.md`, « Compteurs de performance sous Linux ». La DCR déclare
désormais :

| Compteur | Pourquoi ce nom |
|---|---|
| `\LogicalDisk(*)\Disk Write Bytes/sec`, `\LogicalDisk(*)\Disk Read Bytes/sec` | inchangés : mesurés au banc, ils arrivent sous `Logical Disk` (l'alerte du banc et la règle ransomware les lisent) |
| `\Processor(*)\% Processor Time` | l'objet Linux `Processor(*)` de Microsoft Learn ; l'instance `_Total` n'est pas dans la liste Linux |
| `\Network(*)\Total Bytes Transmitted` | l'objet Linux `Network(*)` ; `Network Interface` n'existe que sous Windows |

Aucune règle livrée ne lit le processeur ni le réseau. Seule la panne `vm-cpu-pressure` de Gothmog
en dépend ; elle se recale sur les noms mesurés, dans un lot à elle. **Rien n'est appliqué** :
c'est un geste de Jonathan.

### Avant tout : le bon abonnement (lecture seule)

Le `Makefile` exporte `ARM_SUBSCRIPTION_ID ?= $(AZURE_SUBSCRIPTION_ID)` : un `ARM_SUBSCRIPTION_ID`
déjà posé dans le shell, sur un autre abonnement, passe tel quel à Terraform (le piège de la
séance G1, le 20/11). `az`, lui, suit son propre compte. Avant toute commande, dans le shell
(zsh) où `.envrc` est chargé, ces deux lignes ne montrent aucun id ; un message, et l'on s'arrête :

```zsh
[ -z "${ARM_SUBSCRIPTION_ID:-}" ] || [ "$ARM_SUBSCRIPTION_ID" = "$AZURE_SUBSCRIPTION_ID" ] || echo "ARM_SUBSCRIPTION_ID n'est pas l'abonnement du banc : s'arrêter"
[ "$(az account show --query id -o tsv)" = "$AZURE_SUBSCRIPTION_ID" ] || echo "az n'est pas sur l'abonnement du banc : s'arrêter"
```

Les cibles `celebrimbor-dcr-*` portent aussi ce garde elles-mêmes, avant tout appel à terraform
(`CELEBRIMBOR_SUB_GUARD`, G1c) : un abonnement vide ou autre, dans `ARM_SUBSCRIPTION_ID` ou dans
`az`, et terraform n'est pas lancé — le message nomme la variable, jamais sa valeur. Les deux lignes
ci-dessus restent le geste d'avant toute autre commande (`az`, la lecture de la DCR déployée).

### Avant tout : la DCR déployée (lecture seule)

Pour écarter une dérive entre la DCR déployée et le Terraform. `az monitor data-collection rule`
vient de l'extension `monitor-control-service` ; `az resource show`, du cœur de la CLI, rend la
même chose :

```bash
az monitor data-collection rule show -g rg-celebrimbor -n dcr-celebrimbor \
  --query "dataSources.performanceCounters" -o json
# ou, sans extension :
az resource show -g rg-celebrimbor -n dcr-celebrimbor \
  --resource-type Microsoft.Insights/dataCollectionRules \
  --query "properties.dataSources.performanceCounters" -o json
```

Attendu avant l'apply : les quatre `counterSpecifiers` de toujours, avec `\Processor(_Total)…` et
`\Network Interface(*)…`. Si la liste déployée diffère de celle d'`origin/main` avant DCR1, la
cause est aussi une dérive : le noter, puis appliquer quand même, car le plan la ramène.

### Le plan, puis l'application (gestes de Jonathan)

Depuis le poste, à la racine du dépôt, `.envrc` chargé :

1. **Le plan ciblé** (lecture seule) : `TF_CLI_ARGS_plan=-no-color make celebrimbor-dcr-plan`. Il
   doit montrer exactement ceci :
   - `~ azurerm_monitor_data_collection_rule.celebrimbor`, **mise à jour en place** : dans
     `counter_specifiers`, `\Network Interface(*)\Bytes Sent/sec` devient
     `\Network(*)\Total Bytes Transmitted` et `\Processor(_Total)\% Processor Time` devient
     `\Processor(*)\% Processor Time` ; les deux compteurs du disque et les facilités syslog ne
     bougent pas ;
   - `Plan: 0 to add, 1 to change, 0 to destroy`, et l'avertissement de Terraform sur `-target`.

   **S'arrêter** si le plan montre un remplacement (`-/+`) de la DCR, ce qui recréerait ses
   associations et ses attributions, ou un changement sur une VM, le workspace ou le groupe : c'est
   une dérive à traiter d'abord par `make celebrimbor-plan`. Un changement de `facility_names`
   (`local6`, `cron`) veut dire que `terraform.tfvars` ne porte pas ce qui est déployé : s'arrêter
   aussi.
2. **L'application** : `make celebrimbor-dcr-up YES=1`, une fois le plan relu. Sans `YES=1`,
   Terraform redemande la confirmation.

### La mesure, après l'apply (en lecture)

L'agent relit sa configuration en quelques minutes. Attendre au moins dix minutes, gondolin allumée
(`make celebrimbor-start VM=gondolin`), puis :

```bash
WS=$(terraform -chdir=infra/terraform output -raw law_workspace_id)
VM_ID=$(az vm show -g rg-celebrimbor -n vm-celebrimbor-gondolin --query id -o tsv)
az monitor log-analytics query -w "$WS" --analytics-query "
Perf
| where TimeGenerated > ago(1h)
| where _ResourceId =~ '$VM_ID'
| distinct ObjectName, CounterName, InstanceName
| order by ObjectName asc, CounterName asc" -o table
```

**Attendu** : des lignes `Logical Disk` comme avant (`Disk Read Bytes/sec`, `Disk Write Bytes/sec`,
plusieurs instances), et au moins une ligne `ObjectName = Processor`, `CounterName = % Processor
Time`. Une ligne `Network`, `Total Bytes Transmitted`, est attendue aussi. Relever les
`InstanceName` du processeur tels quels : la requête d'effet de `vm-cpu-pressure` les attend.
Mesuré le 21/11 sur gondolin : `total`, `cpu0`, `cpu1` ; la requête lit `total` (G1f). Le lot est
fini quand la ligne `Processor` est là.

**Si aucune ligne `Processor` n'arrive** au bout de trente minutes : relire la DCR déployée (la
commande ci-dessus), qui doit porter la nouvelle liste. Si elle la porte, c'est une hypothèse de plus
à mesurer : la barre initiale, que le tableau de Microsoft n'écrit pas, ou le `kind` de la DCR, qui
n'est pas posé alors que Microsoft conseille de ne collecter de compteurs que dans une DCR qui en a
un (`docs/azure.md`, « Compteurs de performance sous Linux »). Ne rien changer à chaud : rouvrir
#985.

## Qui écrit sous Linux, au banc (PIO1, #1258)

Sous Linux, l'agent Azure Monitor ne porte aucun compteur `Process` vers Log Analytics :
`top_write_processes` et `backup_agent_check` y sont `sans_objet`, et l'enquête ne sait pas qui écrit
(ENQ5a, le 26/11 ; `docs/design/enquete-raisonnee.md`, §9.7). La seule voie de l'agent est la métrique
OpenTelemetry `process.disk.io` (octets lus et écrits, par exécutable, pid, propriétaire), vers un
**espace de travail Azure Monitor**, lu en PromQL. PIO1 la déclare, éteinte, et prépare sa mesure. Rien
n'est appliqué : chaque geste ci-dessous est de Jonathan.

**Le constat de la première séance (27/11, #1258)** : la collecte arrive, mais **seul le collecteur de
l'agent, `azureotelcollector`, est vu** — quatre séries en tout, une par direction et par VM ; aucun autre
processus. P3 sur bree rend une seule ligne, `azureotelcollector`, environ 2,3 ko écrits sur cinq minutes.
La cause, confirmée par les sources et non mesurée : le collecteur tourne sous un compte sans privilège
(`process.owner = azureotelcollector`), et le noyau ne laisse lire `/proc/<pid>/io` qu'au propriétaire du
processus, sauf avec `CAP_SYS_PTRACE` (proc_pid_io(5), ptrace(2), la doc de l'agent, le scraper OTel) ;
aucune voie documentée chez Azure ne l'élargit. **`process_write_io` est donc sans objet sous Linux sans
privilège** : elle ne dira jamais qui écrit sans changer la façon dont l'agent tourne. Jonathan a choisi le
27/11 « auditd, étendu » : la voie est maintenant **WRT1** (#1275), des montres d'écriture auditd et leur
lecteur, `process_write_audit` (« Qui écrit sous Linux, par auditd (WRT1) », ci-dessous). Les deux captures
de bree décrites plus bas ne sont plus attendues pour PIO1 : elles se font avec WRT1. La collecte de PIO1
peut rester posée le temps d'une comparaison, ou se retirer (« Le retirer », plus bas).

**Ce qui est posé** (`infra/terraform/process_io.tf`, `process_io_enabled`) : l'espace `amw-celebrimbor` ;
une DCR à part, `dcr-celebrimbor-process-io`, qui ne collecte que `process.disk.io` (le flux
`Microsoft-OtelPerfMetrics`, sous `performanceCountersOTel`, par azapi : azurerm 4.81.0 ne sait pas
l'écrire) ; son association à gondolin et à bree. **La DCR de la règle reste intacte.**

**Aucun droit nouveau** (décision de Jonathan, 27/11 : « pas de rôle nouveau, mesurer ») : PIO1 ne
pose aucune affectation de rôle, ni au banc ni à Imladris. La watch lirait l'espace avec le `Reader` qu'elle a
déjà sur le groupe du banc (`infra/glorfindel-host/main.tf`, `bench_reader`), l'opérateur avec son Owner.
Selon Learn, les rôles intégrés de lecture ne portent aucune action de données : `Reader` porte `*/read`, et
`Monitoring Reader` `*/read`, `Microsoft.OperationalInsights/workspaces/search/action` et
`Microsoft.Support/*` — il n'ajouterait aucune lecture, seulement les demandes de support sous l'identité de
la VM. **Que `*/read` suffise pour PromQL est la seule hypothèse.** La séance en tranche la moitié : P1, sous l'Owner de l'opérateur, dit si une action de données est demandée ; que le `*/read` seul du `Reader` de la watch suffise, le run de bout en bout d'ENQ5b le vérifiera sous son identité. Ni `investigate` ni `decide` ne lisent la métrique : seule la capture
(`a_mesurer`), jusqu'à ENQ5b.

**Ce qui n'est pas mesuré**, et que la séance tranche :
- le nom de la série et de ses dimensions en PromQL : Learn n'écrit que la forme pointée entre
  guillemets (`{"system.cpu.utilization"}`, `by ("Microsoft.resourceid")`) ; le lecteur suppose
  `{"process.disk.io"}`, `"process.executable.name"`, `"Microsoft.resourceid"` et `direction="write"`
  (`glorfindel/enquiry/catalog.py`, `PROCESS_IO_*`) ;
- que l'agent Linux du banc collecte `process.disk.io` : Learn la liste sans la dire « Windows seul » et
  ne donne aucune version minimale ; le journal des versions de l'agent ajoute les dimensions par
  processus vers un espace de travail Azure Monitor dans Linux 1.40.0 (février 2026) — une version au
  moins égale est une déduction ;
- qu'aucun rôle de plus ne soit demandé à l'identité de la VM pour envoyer (Learn n'en demande aucun) ;
- que `*/read` suffise pour lire l'espace en PromQL, sans action de données (P1, ci-dessous) ;
- la latence d'ingestion (le lecteur déclare 120 s) et le coût réel.

**Le nom d'un processus est forgeable** : il vient de `/proc/[pid]/status`, que le processus choisit.
La mesure dit si la métrique arrive et ce qu'elle montre ; elle ne fera jamais d'un nom d'agent de
sauvegarde une raison de relâcher (§4.4).

### Avant tout : le bon abonnement, et l'agent (lecture seule)

Les deux lignes de « Les compteurs de performance du banc (DCR1) », « Avant tout : le bon abonnement »,
dans le shell (zsh) où `.envrc` est chargé ; un message, et l'on s'arrête. Les cibles
`celebrimbor-process-io-*` portent aussi ce garde (`CELEBRIMBOR_SUB_GUARD`). Puis la version de l'agent,
sur chaque VM :

```zsh
for vm in gondolin bree; do
  print -r -- "$vm : $(az vm get-instance-view -g rg-celebrimbor -n "vm-celebrimbor-$vm" \
    --query "instanceView.extensions[?name=='AzureMonitorLinuxAgent'].typeHandlerVersion | [0]" -o tsv)"
done
```

La version qui tourne est celle de la **vue d'instance** (`instanceView`), jamais le `typeHandlerVersion`
du modèle de l'extension (`az vm extension show` sans `--instance-view`) : celui-ci dit la version
demandée, `1.0` au banc (`infra/terraform/vm.tf`, `azurerm_virtual_machine_extension.ama`), et ferait
s'arrêter ici à tort. Une VM éteinte n'a pas de vue d'instance de ses extensions : l'allumer d'abord.

**Attendu** : une version 1.40 ou plus. En dessous, la collecte peut arriver sans les dimensions par
processus : le noter, et ne pas appliquer avant de savoir (une montée de l'agent est un autre geste).
L'extension du banc ne porte pas `automatic_upgrade_enabled` (`enableAutomaticUpgrade`), seulement
`auto_upgrade_minor_version` : sans la montée automatique, l'agent reste à la version posée à la création
de la VM, ou à son dernier redéploiement, qui peut être antérieure à 1.40.

**Le fournisseur `Microsoft.Monitor`, inscrit sur l'abonnement** (un prérequis que la première séance a
trouvé : sans lui, l'apply échoue en `MissingSubscriptionRegistration` et ne crée rien) :

```zsh
az provider show --namespace Microsoft.Monitor --query registrationState -o tsv   # lecture seule
# « NotRegistered » : l'inscrire, une fois par abonnement (un geste de Jonathan, une écriture sur l'abonnement)
az provider register --namespace Microsoft.Monitor
# puis relire jusqu'à « Registered » (quelques minutes)
az provider show --namespace Microsoft.Monitor --query registrationState -o tsv
```

### La collecte (gestes de Jonathan)

1. **Le drapeau**, dans `infra/terraform/terraform.tfvars` (persistant, jamais en `-var`) :
   `process_io_enabled = true` (la ligne de `terraform.tfvars.example`), le fournisseur inscrit (ci-dessus).
2. **Le plan ciblé** (lecture seule) : `TF_CLI_ARGS_plan=-no-color make celebrimbor-process-io-plan`.
   Il doit montrer exactement ceci :
   - `+ azurerm_monitor_workspace.process_io[0]` (`amw-celebrimbor`) ;
   - `+ azapi_resource.process_io_dcr[0]` (`dcr-celebrimbor-process-io`, type
     `Microsoft.Insights/dataCollectionRules@2024-03-11`, `counterSpecifiers = ["process.disk.io"]`) ;
   - `+ azurerm_monitor_data_collection_rule_association.process_io["bree"]` et `["gondolin"]` ;
   - `Plan: 4 to add, 0 to change, 0 to destroy`, et l'avertissement de Terraform sur `-target` ;
   - aucune affectation de rôle.

   **S'arrêter** sur tout changement de `azurerm_monitor_data_collection_rule.celebrimbor`, d'une VM, du
   workspace ou du groupe : une dérive, à traiter d'abord par `make celebrimbor-plan`. Une erreur d'azapi
   sur le schéma de la DCR (`performanceCountersOTel` inconnu) : s'arrêter aussi, et rouvrir #1258.
3. **L'application** : `make celebrimbor-process-io-up`, le plan relu (sans `YES=1`, Terraform
   redemande la confirmation). Puis relever le point de requête :
   `terraform -chdir=infra/terraform output -raw process_io_query_endpoint`.
### La mesure (lecture seule)

L'agent relit sa configuration en quelques minutes. Attendre au moins quinze minutes, gondolin allumée
(`make celebrimbor-start VM=gondolin`). Les requêtes passent par le point de requête de l'espace, sous
l'`az login` de l'opérateur, son Owner : une requête PromQL est une lecture, même envoyée en POST.

**P1 d'abord, par l'opérateur : il dit si une action de données est demandée.**
- **P1 passe** : aucune action de données n'est demandée. L'Owner n'en porte aucune (Learn) : ce qui
  l'autorise est une action de contrôle. Mais l'Owner les porte toutes (`*`), le `Reader` de la watch
  seulement `*/read` : que ce `*/read` suffise est attendu (une requête est une lecture), pas prouvé par
  P1. La watch ne lit l'espace qu'à ENQ5b, et son run de bout en bout le vérifiera sous son identité ;
  un 403 y dirait `PIO_DROIT`, et la même suite que ci-dessous. Puis la suite ci-dessous, et la capture.
- **P1 rend 403 sous Owner** : il faut une action de données. Le lecteur dira alors `PIO_DROIT`, et la suite
  prévue est un lot à lui, qui déclarera un rôle personnalisé réduit à
  `microsoft.monitor/accounts/data/metrics/read`, pour la watch et pour l'opérateur. Rien n'est à poser
  dans cette séance : noter le 403 sur #1258, et s'arrêter là.

```zsh
PROM=$(terraform -chdir=infra/terraform output -raw process_io_query_endpoint)
promql() { az rest --method post --url "$PROM/api/v1/query" --resource https://prometheus.monitor.azure.com \
  --headers Content-Type=application/x-www-form-urlencoded --body "query=$(jq -rn --arg q "$1" '$q|@uri')" \
  --query "data.result" -o json }
# P1 — le nom de la série, tel que l'espace l'écrit : la liste des noms, jamais une regex sur __name__,
# que l'espace refuse (« Metric name only support equality(=) filter »)
az rest --method get --url "$PROM/api/v1/label/__name__/values" --resource https://prometheus.monitor.azure.com \
  --query "data[?contains(@, 'process')]" -o tsv
# P2 — ses dimensions, et les VM qui l'envoient (trois séries suffisent)
promql 'topk(3, {"process.disk.io"})'
promql 'count by ("Microsoft.resourceid") ({"process.disk.io"})'
# P3 — la requête du lecteur, sur bree, les cinq dernières minutes
BREE=$(az vm show -g rg-celebrimbor -n vm-celebrimbor-bree --query id -o tsv)
promql "topk(5, sum by (\"process.executable.name\") (increase({\"process.disk.io\", \"Microsoft.resourceid\"=~\"(?i)${BREE}\", direction=\"write\"}[300s])))"
```

(P3 sans échapper les `.` de l'id : un contrôle à la main, où un `.` qui vaut « tout caractère » ne gêne
pas ; le lecteur, lui, les échappe.) **Les étiquettes d'Azure arrivent en minuscules**
(`microsoft.resourceid`, mesuré le 27/11) ; l'espace les compare sans tenir compte de la casse, si bien que
P2, P3 et le lecteur, qui écrivent `"Microsoft.resourceid"`, les trouvent.

**Attendu** (mesuré le 27/11 : P1 rend `process.disk.io`, P2 ses dimensions, mais seul le collecteur
`azureotelcollector` est vu — le constat, en tête de section) : P1 rend une série nommée `process.disk.io` (ou un nom voisin, `process_disk_io`,
`process.disk.io_total` : alors **le relever tel quel**, c'est le nom que le lecteur doit porter,
`catalog.PROCESS_IO_METRIC`) ; P2 montre les labels `direction` (`read`, `write`),
`process.executable.name`, `process.pid`, `process.owner` et `Microsoft.resourceid`, et deux VM ; P3 rend
quelques exécutables de bree avec leurs octets (un `value` en chaîne). **Ce qui dirait que la collecte ne
marche pas** : P1 vide au bout de trente minutes (relire la DCR déployée :
`az resource show -g rg-celebrimbor -n dcr-celebrimbor-process-io --resource-type
Microsoft.Insights/dataCollectionRules --query properties.dataSources -o json`, qui doit porter
`performanceCountersOTel` ; puis la version de l'agent, ci-dessus) ; P2 sans `process.executable.name`
(l'agent est trop ancien pour les dimensions) ; une seule VM (son association) ; un 403 (une action de
données demandée : ci-dessus). Dans chaque cas, ne rien changer à chaud : noter sur #1258.

**Puis le lecteur, par la capture** (n'est plus attendu depuis le constat du 27/11 : seul le collecteur serait vu ; les deux épisodes de bree se capturent avec WRT1) : le lecteur de la watch (`glorfindel/providers/azure/prometheus.py`),
lancé par l'opérateur. Deux épisodes de bree, chacun une capture hors du dépôt (« La capture d'un épisode
au banc », ci-dessus) avec `ENQ_PROM="$PROM"` :
- **la sauvegarde de 02:00 UTC** (`backup.tf`, chaque nuit) : `ENQ_AT` = une heure de son pic, relevée
  sur la règle `ransomware-disk-write` ou sur `Perf` le lendemain matin, `ENQ_EXPECT=caution` ;
- **une écriture soutenue** de bree en journée (sa charge, `make celebrimbor-workload`, ou le prochain
  épisode que la règle détecte), `ENQ_EXPECT=caution`.

**Attendu** dans chaque fichier : `a_mesurer.process_write_io.etat` à `lignes`, quelques exécutables et
leurs octets (`Executable`, `EcritMo`) ; `process_write_io` absent de `lectures` (le harnais ne le joue
pas). Ce que la sauvegarde montre est **une hypothèse à trancher** : l'extension `VMSnapshotLinux` gèle et
vide les systèmes de fichiers, et l'écriture de ce vidage peut être celle du noyau (`kworker`,
`jbd2`), d'aucun agent nommé (§9.7). `sans_objet` (« aucune série ») dit que la collecte n'arrive pas pour
bree ; `echec` avec « droit absent » (`PIO_DROIT`), qu'une action de données est demandée (P1 l'aurait dit) ; `en_attente`, une capture trop
tôt (moins de deux minutes après la fenêtre). Les deux fichiers, et le nom relevé en P1, vont sur #1258 :
ils décident si `process_write_io` entre au catalogue avec ENQ5b.

**Le retirer** : `process_io_enabled = false` dans `terraform.tfvars`, puis le même
`make celebrimbor-process-io-up` (l'espace, la DCR et les associations partent ; les métriques avec
l'espace). Rien à retirer côté Imladris : PIO1 n'y pose rien.

**Ce que cela coûte** : les métriques d'un espace de travail Azure Monitor se paient à l'échantillon
ingéré (« Metric samples ingested », par 10 millions, 18 mois de rétention compris ; la page des prix
d'Azure Monitor), et les requêtes à l'échantillon lu. Au prix de détail public relevé le 27/11
(0,11 USD les 10 millions d'échantillons ingérés, East US comme West Europe ; 0,05 USD les 10 millions
traités), avec environ 150 processus × 2 directions × 1 échantillon par minute, soit environ
13 millions d'échantillons par mois et par VM :

| VM | Échantillons par mois | Ingestion par mois |
|---|---|---|
| 1 | ≈ 13 millions | ≈ 0,14 USD |
| 2 (le banc) | ≈ 26 millions | ≈ 0,29 USD |
| 10 | ≈ 130 millions | ≈ 1,43 USD |

Une lecture de `process_write_io` traite quelques milliers d'échantillons (300 séries × 5 minutes) : un
coût de requête négligeable. Le nombre de processus d'une VM est l'inconnue : un pid est une série, et une
VM qui lance beaucoup de processus courts (un cron, une compilation, un chiffreur qui se relance) en crée
d'autant. Le relever par P2 (`count by ("Microsoft.resourceid")`) et sur la facture, après une semaine.
Mesuré le 27/11 : quatre séries en tout (le seul collecteur, deux directions, deux VM), bien en deçà de
l'estimation — l'estimation suppose que tous les processus sont vus, ce que le constat dément.

## Qui écrit sous Linux, par auditd (WRT1, #1275)

PIO1 a mesuré au banc (27/11, #1258) que `process.disk.io` ne voit que le collecteur de l'agent, faute de
privilège (« Qui écrit sous Linux, au banc », ci-dessus). Jonathan a choisi le 27/11 « auditd, étendu » :
le banc a déjà auditd (AUD1), ses lignes vont déjà à `Syslog` (facilité `local6`), et `glorfindel/auditd.py`
les lit. WRT1 y ajoute des **montres d'écriture bornées** : quel exécutable, quel uid, quel auid et quel pid
modifie des fichiers dans les dossiers de données. On ne voit pas les octets. **Aucun privilège nouveau,
aucun droit nouveau** : le même canal, la même table, le `Log Analytics Reader` de toujours. Rien n'est
planifié ni appliqué : chaque geste ci-dessous est de Jonathan. Les noms sont ceux du banc ; `<…>` est à
remplacer, rien de réel dans ce dépôt.

**Un enrichissement facultatif, en recette seulement**, comme AUD1 : Eregion n'installe rien sur les VM
d'un client ([`glorfindel.md`](glorfindel.md), « Rien à installer chez un client »).

**`/mnt/testdata` fait partie des montres** : c'est le disque de données de T1486, où écrit le scénario
(`annatar/scenarios/azure/ransomware-vm.yaml`), et l'un des dossiers par défaut d'`auditd_write_watch_dirs`
(`infra/terraform/variables.tf`). `infra/terraform/vm.tf` le monte sur chaque VM du banc, au premier
démarrage ; la charge de bree n'y écrit rien (`infra/terraform/scripts/workload.sh`).
`scripts/auditd_write.sh` y pose, dans `/etc/audit/rules.d/55-eregion-wrt1.rules`, deux montres
`-F dir=/mnt/testdata -F perm=w -k eregion_write` (en `b64` et en `b32`), si le dossier est présent sur la
VM ; absent, il est sauté, et la sortie de l'extension le dit (ci-dessous, « L'extension a-t-elle
tourné ? »).

**La lecture** : `process_write_audit` (`glorfindel/auditd_write.py`), au catalogue de l'enquête **à part**
(`catalog.A_MESURER`, comme `process_write_io`) : ni `investigate`, ni `decide`, ni la boucle ne la lancent ;
seule la capture au banc la lit (`make enquete-capture`, sous `a_mesurer`, que le harnais ne joue pas). Son
entrée dans ce que voit le modèle est ENQ5b, après la mesure.

**Le chemin de l'exécutable vient du noyau, mais un binaire malveillant peut le choisir** : `exe` est le
chemin que le noyau a résolu (argv[0] ne le cache pas), et root sur la VM pose son chiffreur en
`/usr/bin/tar`, ou dans un dossier nommé comme celui de l'extension de sauvegarde. Tout utilisateur local
écrit dans `local6` (`logger`) : une ligne forgée ajoute un écrivain, ou donne à un événement un second
enregistrement SYSCALL (l'événement n'est alors attribué à personne, ni pris pour un battement : `Doubles`). Root peut retirer les
montres et garder le battement. **Aucune hypothèse qui relâche ne s'appuie sur cette lecture** : elle ne
sert qu'à resserrer (`docs/design/enquete-raisonnee.md` §4.4).

### Ce que le drapeau pose

| Variable (`terraform.tfvars`) | Ce qu'elle fait |
|---|---|
| `auditd_write_watch_enabled = true` (avec `auditd_enabled = true` ; seule, sans effet) | la même extension `eregion-auditd` lance, après `scripts/auditd.sh`, `scripts/auditd_write.sh` : `/etc/audit/rules.d/55-eregion-wrt1.rules` (les montres, et celles du battement), le minuteur systemd `eregion-write-beat.timer` (toutes les 5 minutes, il écrit `/var/lib/eregion/write-watch/beat`), `augenrules --load`, puis affiche les règles chargées. La DCR ne change pas : les lignes vont dans `local6`, comme celles d'AUD1 |
| `auditd_write_watch_dirs` (défaut : `/home`, `/root`, `/srv`, `/var/www`, `/var/backups`, `/mnt/testdata`) | les dossiers suivis, récursifs : 1 à 8 chemins absolus simples, chacun une fois ; jamais `/proc`, `/sys`, `/dev`, `/run`, `/tmp`, `/var/tmp`, `/var/log` (aux règles de VM3), `/var/opt` (le cache de l'agent), `/var/spool`, `/var/cache`, ni `/var/lib/eregion` (le battement), ni ce qui est dessous, ni un dossier qui en contient un (`/var`, `/var/lib` : une montre est récursive, et sur `/var` elle suivrait le battement et le cache de l'agent, une boucle qui s'entretient) — refusés au plan. Un dossier absent de la VM est sauté, et dit dans la sortie de l'extension |

**Éteint, rien ne change** : le script de l'extension est celui d'AUD1, à l'octet (`file(auditd.sh)`,
tenu par `infra/terraform/tests/auditd_write.tftest.hcl`). Le contrat, planifié contre un faux azurerm :
`terraform -chdir=infra/terraform test -filter=tests/auditd_write.tftest.hcl` (après un
`init -backend=false`) ; le même, lu dans les fichiers : `tests/unit/test_auditd_write.py`.

### La forme des montres, et pourquoi celle-là

```
-a always,exit -F arch=b64 -F dir=<dossier> -F perm=w -k eregion_write
-a always,exit -F arch=b32 -F dir=<dossier> -F perm=w -k eregion_write
```

- **Une montre journalise l'ouverture en écriture, pas chaque `write()`** : `auditctl(8)` — les appels
  `read` et `write` sont hors des classes de `-F perm`, « they would overwhelm the logs » ; pour eux, ce sont
  les drapeaux de l'ouverture qui comptent. Un événement par ouverture en écriture, création, renommage,
  suppression ou troncature sous le dossier : une sauvegarde de 3 Go dans une archive est **un** événement ;
  un chiffreur de 10 000 fichiers en fait deux ou trois par fichier.
- **La forme d'appel système plutôt que `-w <dossier> -p wa`** : `auditctl(8)` traduit `-w` sur un dossier en
  cette même règle `-F dir=` (le même volume) ; la forme `-w` y est dite gardée pour la compatibilité, la
  forme d'appel système « plus expressive », et c'est celle des règles d'AUD1. Elle n'apporte rien de plus
  sur les architectures : une règle `-w` vaut déjà pour toutes, mais une règle d'appel système qui porte
  `-F arch=` n'en couvre qu'une — d'où `b32` écrite à côté de `b64`, pour qu'un binaire 32 bits ne passe pas
  à côté.
- **`w` sans `a`** : un `chmod`, un `chown`, une date posée ne réécrivent aucun contenu ; une copie qui garde
  les attributs (`cp -a`, `rsync -a`, `tar x`) doublerait ses lignes avec `a`. Un chiffrement réécrit, crée,
  renomme ou supprime : `w` le voit.
- **Le battement** (`-F dir=/var/lib/eregion/write-watch`, clé `eregion_write_beat`, les deux **dernières**
  règles du fichier) : une écriture connue toutes les 5 minutes, par le même chemin que les autres. C'est lui
  qui dit au lecteur que la montre est posée et que ses lignes arrivent : **sans battement, la lecture est
  `sans_objet`, jamais `vide`**, et `vide` demande un battement **de part et d'autre** de la fenêtre (avant
  son début, à sa fin ou après), sans qu'il en manque un entre les deux (W8). Sans aucun dossier suivi sur la
  VM, le script ne pose ni battement ni minuteur, et le dit : la VM ne se lit jamais `vide` sur rien.
  **Un battement se forge** (`logger -t audisp-syslog -p local6.info '… key="eregion_write_beat"'`) :
  `vide` ne vaut que contre une panne, jamais contre un utilisateur local. Il n'est jamais compté comme un écrivain. Il est écrit en dernier :
  `auditctl -R` s'arrête à la première règle qu'il ne peut charger (un `-F dir=` sur un dossier disparu),
  si bien qu'un battement chargé dit que les montres d'avant le sont aussi ; le script compte enfin toutes
  les règles, deux par dossier présent et les deux du battement, et échoue sinon.

### Le volume et le coût — l'estimation

**La méthode** (celle d'AUD1, « auditd au banc », ci-dessus) : un événement de montre écrit environ cinq
enregistrements, chacun une ligne `Syslog` — SYSCALL (~550 octets, plus ~200 pour les champs ENRICHED), CWD
(~50), PATH pour le dossier parent et pour l'entrée (~250 chacun ; un renommage en a quatre), PROCTITLE (~100) —,
soit ~1,4 Ko de texte, plus ~0,3 Ko de colonnes facturées par ligne (`Computer`, `HostName`, `_ResourceId`…) :
**~3 Ko par événement (2 à 4 Ko)**. Le prix : 2,99 USD le Go en West Europe (Analytics Logs, au-delà des 5
premiers Go du mois par compte de facturation ; le prix relevé pour AUD1).

| Cas | Événements par jour | Volume par jour | Par mois |
|---|---|---|---|
| Le battement, par VM (288 par jour) | 288 | ~0,9 Mo | ~26 Mo, ~0,08 USD |
| bree, sa routine (`workload.sh` : l'archive du site à 01:30 dans `/var/backups/bree-site`, l'ancienne supprimée ; les copies de `dpkg` du `cron.daily` dans `/var/backups`) | 5 à 15 | ~30 Ko | < 0,01 USD |
| Une session d'administration en SSH (les fichiers du compte, un éditeur et ses fichiers d'échange) | 20 à 100 | 60 à 300 Ko | — |
| Un chiffrement de 10 000 fichiers (une création et un renommage ou une suppression par fichier) | 20 000 à 30 000, en une fois | 60 à 100 Mo | ~0,2 à 0,3 USD l'épisode |
| Hors du banc : une application qui écrit un fichier par requête dans un dossier suivi (10 requêtes par seconde) | ~860 000 | ~2,6 Go | ~77 Go, ~230 USD par VM |

Sur le banc : **~0,2 USD par mois pour les deux VM**, dans les 5 Go gratuits tant qu'on n'y ajoute rien.
Hors du banc, le dernier cas décide : les dossiers se choisissent VM par VM, par leur rythme de création de
fichiers, jamais un cache ni une file de messages. La mesure (W-Q4, ci-dessous) remplace l'estimation
après 24 h, puis 7 jours.

### Avant le plan

1. **auditd d'abord** : `auditd_enabled = true` et l'extension d'AUD1 posée (« auditd au banc », ci-dessus).
   Les montres seules ne posent rien.
2. **Le mode de bree, pour une écriture provoquée** (plus bas) : la règle `ransomware-disk-write` est
   active, et bree est en `non_disruptive` sur Imladris. Une écriture soutenue la ferait tirer, et
   Glorfindel prendrait un instantané de bree. **Avant toute écriture provoquée, passer bree en
   `human_only`** (sa carte dans la console, ou `make imladris-push HUMAN_ONLY=1`, qui y met toutes les VM),
   et la remettre en `non_disruptive` à la fin. La nuit de la sauvegarde, sans écriture provoquée, ne
   demande rien.

### Activer, vérifier le plan, appliquer

```bash
# 1. Dans infra/terraform/terraform.tfvars (persistant, ignoré par git), avec auditd_enabled = true :
#      auditd_write_watch_enabled = true
#    (et, si l'on veut d'autres dossiers : auditd_write_watch_dirs = ["/home", "/var/www", …])
TF_CLI_ARGS_plan=-no-color make celebrimbor-auditd-plan   # plan ciblé : l'extension d'auditd et la DCR (lecture seule)
make celebrimbor-auditd-up YES=1                         # une fois le plan relu
```

Les cibles d'AUD1 suffisent : elles visent déjà l'extension et la DCR. **Le plan doit montrer**, et rien
d'autre :
- `~ azurerm_virtual_machine_extension.auditd["bree"]` et `["gondolin"]`, mis à jour sur place : seul
  `settings` change (le script, en base64, plus long) ;
- `Plan: 0 to add, 2 to change, 0 to destroy`, et l'avertissement de Terraform sur le ciblage — attendu ;
- **aucun** changement de `azurerm_monitor_data_collection_rule.celebrimbor` (local6 y est déjà).

Une erreur de validation sur `auditd_write_watch_dirs` : un dossier hors des bornes, à corriger dans le
tfvars. Un changement sur une VM, le workspace, le groupe ou la DCR : **s'arrêter**, et le traiter à part par
`make celebrimbor-plan`.

**L'extension a-t-elle tourné ?**
`az vm get-instance-view -g rg-celebrimbor -n vm-celebrimbor-bree --query "instanceView.extensions[?name=='eregion-auditd'].statuses[].message" -o tsv`
(la sortie d'une CustomScript Linux est dans `statuses`, pas dans `substatuses` ; la requête sur
`substatuses` d'`az vm extension show` l'a rendue vide — relevé au banc le 27/11, ENQ5c).
Sa sortie doit lister deux règles `key=eregion_write` par dossier présent, puis les deux du battement
(`key=eregion_write_beat`) ; un dossier absent y est dit (« WRT1: … is not on the VM (or is a link): not watched ») :
ce serait le cas de `/mnt/testdata` sur une VM sans le disque de T1486 (`infra/terraform/vm.tf` le monte
sur chaque VM du banc, bree comprise : à relire dans la sortie, pas encore relevé ici). Si la sortie est encore celle
d'AUD1 seul (les quatre règles, sans `eregion_write`), l'extension ne s'est pas relancée (W1).

### Les contrôles, en lecture seule

À coller dans l'espace de travail du banc (Logs), quinze minutes après l'apply.

**W-Q1** (le battement arrive : environ 12 par heure et par VM allumée) :

```kusto
Syslog
| where TimeGenerated > ago(1h) and Facility == "local6"
| where SyslogMessage has "type=SYSCALL" and SyslogMessage contains 'key="eregion_write_beat"'
| summarize Battements = count(), Dernier = max(TimeGenerated), IngereA = max(ingestion_time()) by Computer
```

**W-Q2** (la forme des enregistrements de trois événements de montre) :

```kusto
let evenements = Syslog
| where TimeGenerated > ago(1h) and Facility == "local6" and SyslogMessage contains 'key="eregion_write"'
| extend AuditEvent = extract(@"msg=audit\((\d+\.\d+:\d+)\)", 1, SyslogMessage)
| take 3
| project AuditEvent;
Syslog
| where TimeGenerated > ago(1h) and Facility == "local6"
| extend AuditEvent = extract(@"msg=audit\((\d+\.\d+:\d+)\)", 1, SyslogMessage)
| where AuditEvent in (evenements)
| project TimeGenerated, IngereA = ingestion_time(), Computer, ProcessName, SyslogMessage
| order by AuditEvent asc, TimeGenerated asc
```

**W-Q3** (les écrivains de la dernière heure, comme le lecteur les groupe, sans ses bornes) :

```kusto
Syslog
| where TimeGenerated > ago(1h) and Facility == "local6"
| where SyslogMessage has "type=SYSCALL" and SyslogMessage contains 'key="eregion_write"'
| extend AuditEvent = extract(@"msg=audit\((\d+\.\d+:\d+)\)", 1, SyslogMessage),
         Exe = extract(@"(?:^|\s)exe=(\S+)", 1, SyslogMessage),
         Uid = extract(@"(?:^|\s)uid=([0-9]+)", 1, SyslogMessage),
         Auid = extract(@"(?:^|\s)auid=([0-9]+)", 1, SyslogMessage)
| summarize Evenements = dcount(AuditEvent), Premier = min(TimeGenerated), Dernier = max(TimeGenerated)
            by Computer, Exe, Uid, Auid
| order by Evenements desc
```

**W-Q4** (le volume, facturé, par heure — celui de `local6` entier, AUD1 compris ; `contains` plutôt que
`has`, pour qu'`eregion_write` ne compte pas les battements) :

```kusto
Syslog
| where TimeGenerated > ago(1d) and Facility == "local6"
| summarize Lignes = count(), Mo = sum(_BilledSize) / 1e6,
            Evenements = countif(SyslogMessage contains 'key="eregion_write"'),
            Battements = countif(SyslogMessage contains 'key="eregion_write_beat"')
            by Computer, bin(TimeGenerated, 1h)
| order by TimeGenerated asc
```

### Les deux épisodes de bree

Chacun une capture hors du dépôt (« La capture d'un épisode au banc », plus haut) : `process_write_audit`
est lue d'office, sous `a_mesurer`, par le même espace de travail que les autres lectures (aucune option de
plus) :
`make enquete-capture ENQ_VM=<id de bree> ENQ_AT=<heure> ENQ_WORKSPACE=<id de l'espace> ENQ_EXPECT=caution ENQ_LABEL="…" ENQ_OUT="$HOME/eregion-banc/captures/<nom>.json"`
(une seule ligne).

1. **La sauvegarde de 02:00 UTC** (`backup.tf`, chaque nuit ; rien à provoquer) : le lendemain matin,
   `ENQ_AT` = une heure de son pic, relevée sur la règle `ransomware-disk-write` ou sur `Perf`. Une seconde
   capture à `ENQ_AT` = 01:31 UTC voit l'archive du site (`workload.sh`, 01:30).
2. **Une écriture soutenue, provoquée** — **bree en `human_only` d'abord** (« Avant le plan », 2). Dans une
   commande Run Command sur bree (le banc n'a pas de chemin SSH : `az vm run-command invoke -g rg-celebrimbor
   -n vm-celebrimbor-bree --command-id RunShellScript --scripts '…'`, en root, sans session : l'auid est absent,
   pas 1000 — mesuré le 28/11, ENQ5c), noter l'heure (`date -u +%FT%TZ`), puis
   `sudo dd if=/dev/urandom of=/var/backups/wrt1-test.bin bs=1M count=2000 oflag=direct status=none`, puis
   `sudo rm /var/backups/wrt1-test.bin`. La règle `ransomware-disk-write` peut tirer : une carte en
   `human_only`, à refuser. Capture à `ENQ_AT` = la fin du `dd`, au moins 15 minutes plus tard (le battement
   et la latence de `Syslog`, 480 s déclarées). Puis remettre bree en `non_disruptive`. Sans écriture
   provoquée, le prochain épisode que la règle détecte sur bree fait la même capture.
3. **Ce que perd une rafale** (W7), dans la même session, juste après le `dd` :
   `sudo journalctl -u auditd --since "<heure notée>" | grep -i suppressed`. Puis une rafale de fichiers,
   sans débit disque (la règle ne tire pas) : `for i in $(seq 1 5000); do touch "$HOME/wrt1-r-$i"; done;
   rm -f "$HOME"/wrt1-r-*`, et la même commande `journalctl`. Une ligne « Suppressed N messages from
   auditd.service » dit que journald a jeté des lignes d'audit — celles des montres, **et celles d'AUD1**
   (`root_command`, `user_emulation`), qui passent par le même service.

**Ce qu'on attend** :
- W-Q1 : un battement toutes les 5 minutes par VM allumée, toute la nuit comprise ;
- la sauvegarde : **une hypothèse à trancher** (§9.7). L'extension `VMSnapshotLinux` gèle et vide les
  systèmes de fichiers ; ce vidage est l'écriture du noyau, qu'aucune montre ne voit (ce n'est pas un appel
  système d'un processus), et l'extension écrit ses propres journaux sous `/var/log/azure` et
  `/var/lib/waagent`, hors des dossiers suivis. Attendu : `a_mesurer.process_write_audit.etat` à `vide` sur
  le pic de 02:00 (le battement vu avant, pendant et après la fenêtre), c'est-à-dire **aucun appel système
  que la montre voit ne modifie de fichier dans les dossiers suivis présents sur bree pendant la sauvegarde** — pas davantage : une écriture par
  io_uring, ou dans un fichier ouvert avant le chargement des règles, échappe à la montre (W9) ; à 01:31, une ligne `/usr/bin/tar`, `Uid` 0, `Chemins`
  `["/var/backups/bree-site/*.tgz"]` (W6 : son `Auid`, 0 pour un cron de root, ou absent) ;
- l'écriture soutenue : une ligne `/usr/bin/dd`, `Uid` 0, `Auid` absent (Run Command : root, sans
  session), `Fichiers` 1, `Chemins` `["/var/backups/*.bin"]`, et une ligne `/usr/bin/rm` si la fenêtre
  couvre la suppression. **Mesuré le 28/11** : tel quel ; la rafale de 5 000 `touch` vue entière, mais
  `rm -f` n'a que 1 115 suppressions vues sur 5 001 (le noyau en a perdu une, rsyslog rien : la perte est en
  aval, la file d'audisp ou l'agent — à trouver, WRT1b) ; un `find` d'un cron dit un chemin relatif
  (`./*.tgz`), faute de résoudre par l'enregistrement CWD (WRT1b) ;
- `process_write_audit` absent de `lectures` (le harnais ne la joue pas).

**Ce qui dirait que ça ne marche pas** :
- W-Q1 vide au bout de quinze minutes : la sortie de l'extension (ci-dessus) dit si les règles du battement
  sont chargées ; chargées et rien n'arrive, le minuteur ne tourne pas, ou `local6` ne part plus (AUD1, Q1) ;
- des battements, mais aucune ligne `eregion_write` pendant le `dd` : la règle du dossier n'est pas chargée
  (un dossier absent au moment de l'extension, W3) ;
- W-Q2 sans enregistrement PATH, ou des PATH sans `name=` : le lecteur rendra `Fichiers` 0 et aucun chemin
  (W2) ;
- la capture dit `sans_objet` avec « aucun battement » alors que W-Q1 en montre : l'identifiant de la VM
  (`_ResourceId`) ou la fenêtre ; `echec`, son pourquoi (un 403 : le droit ; « table Syslog absente ») ;
  `en_attente`, une capture trop tôt ; « un battement manque » : W-Q1 heure par heure, un redémarrage ou
  auditd arrêté dans la fenêtre ;
- **l'extension en échec sur le compte des règles** (la dernière ligne du script : deux règles par dossier
  présent et les deux du battement, ou aucune sans dossier) : lire sa sortie (« L'extension a-t-elle
  tourné ? », ci-dessus) — quelles règles `auditctl -l` montre, quel dossier est dit absent — et vérifier
  qu'AUD1 a toujours ses quatre règles (`key=user_emulation`, `key=root_command`). Une extension en échec est
  marquée à remplacer par Terraform : le plan suivant montre `-/+ azurerm_virtual_machine_extension.auditd[…]`.
  **Ne pas appliquer ce remplacement sans avoir compris l'échec** : il relance le même script, qui échouera de
  même ;
- la sortie dit « no watched folder is on this VM » : aucun dossier de la liste n'existe sur cette VM ; ni
  battement ni minuteur, la lecture y est `sans_objet` — attendu si la liste ne vaut que pour une autre VM.

Dans chaque cas, ne rien changer à chaud : noter sur #1275, avec les deux fichiers de capture et W-Q4 à
24 h. Ils décident si `process_write_audit` entre dans ce que voit le modèle avec ENQ5b.

**Pour une nuit, voir aussi l'extension** : ajouter `/var/lib/waagent` à `auditd_write_watch_dirs` montre ce
que l'agent et l'extension de sauvegarde écrivent eux-mêmes. Leur rythme n'est pas connu : W-Q4 après une
heure, et le retirer au-delà de 10 Mo par heure.

### Les hypothèses de WRT1

| | Hypothèse | Mesure | Sinon |
|---|---|---|---|
| **W1** | L'extension CustomScript se relance quand son script change (ses `settings`) | la sortie de l'extension après l'apply | elle garde la sortie d'AUD1 : la relancer est un lot (un horodatage dans ses réglages protégés) |
| **W2** | audisp-syslog envoie les PATH d'un événement de montre, chacun une ligne, avec `name=` (entre guillemets, ou en hexadécimal) et `nametype=` | W-Q2 | corriger la requête et le lecteur |
| **W3** | `-F dir=` et `-F perm=w`, en `b64` et `b32`, se chargent sous Ubuntu 22.04 (les arbres d'audit du noyau) ; un dossier suivi **supprimé ou démonté perd sa montre**, et le battement continue (lecture du code du noyau, `kernel/audit_tree.c` : `evict_chunk` puis `kill_rules` — non mesuré) ; la mesure : supprimer puis recréer un dossier de test suivi, `sudo auditctl -l`, et chercher dans `Syslog` (`local6`) `type=CONFIG_CHANGE … op=remove_rule key="eregion_write"` ; **une limite** : le lecteur ne lit pas encore cette ligne comme un `sans_objet` (un autre lot) ; et un dossier monté après le chargement des règles reste suivi : `/mnt/testdata` est monté en `nofail` (`vm.tf`), peut-être après auditd au démarrage, et la montre resterait alors sur le point de montage vide — **non mesuré** | la sortie de l'extension (`auditctl -l`) ; sur gondolin, après un redémarrage, une écriture sous `/mnt/testdata` puis `sudo ausearch -k eregion_write --start <heure>` | `-w <dossier> -p w`, le même volume ; pour le montage, relancer `augenrules --load` après lui (une unité systemd `After=` le point de montage, un lot) |
| **W4** | Le minuteur écrit toutes les 5 minutes, et son écriture passe par la montre du battement | W-Q1 (≈ 12 par heure) | le lecteur dit `sans_objet` à tort : le corriger avant toute capture |
| **W5** | ~3 Ko facturés par événement, ~300 événements par jour et par VM au banc | W-Q4 à 24 h, puis à 7 jours | une transformation de la DCR qui ne garde que SYSCALL et PATH, ou moins de dossiers — avec Jonathan |
| **W6** | Un cron de root a l'auid 0, un service aucun (`unset`), une commande par sudo l'auid du compte | les deux captures | rien ne relâche dessus : noter |
| **W7** | Rien ne se perd sous une rafale (A10 d'AUD1). audisp-syslog écrit par journald, sous `auditd.service`, avec sa limite de débit, **partagée avec les lignes d'AUD1** : une rafale d'écritures — qu'un utilisateur local provoque par `touch` dans son `$HOME` — peut étouffer aussi les `root_command` et `user_emulation` d'un humain, au même moment. Hors du banc, une image durcie en `-f 2` (le mode d'échec d'auditd) panique quand le tampon du noyau déborde | `sudo ausearch -k eregion_write --start <heure> \| grep -c 'type=SYSCALL'` contre W-Q3 ; `journalctl -u auditd \| grep -i suppressed` après le `dd` puis après la rafale (« Les deux épisodes », 3) ; `auditctl -s` (`failure`, `lost`, `backlog_limit`) | relever les limites de journald pour auditd, ou le journal texte d'AMA (un lot), ou moins de dossiers ; un `-f 2` hors du banc : ne pas y poser les montres |
| **W8** | Le minuteur bat à heure fixe (`OnCalendar=*:0/5`, `AccuracySec=1s`) : un battement avant le début de la fenêtre, un autre à sa fin ou après, et **tous ceux d'entre les deux** (`round((dernier − premier) / 300 s) + 1`, `expected_beats`) disent que la montre l'a couverte sans trou et que ses lignes sont arrivées (l'agent envoie dans l'ordre). Il en manque un — la montre rechargée, auditd arrêté, la VM redémarrée au milieu de la fenêtre : `sans_objet`. Un trou plus court que la période ne se voit pas ; et un battement se forge (`logger -t audisp-syslog -p local6.info '… key="eregion_write_beat"'`) : `vide` ne vaut que contre une panne, jamais contre un utilisateur local | W-Q2 et W-Q1 : `IngereA` contre `TimeGenerated` | un `vide` trop tôt : attendre l'ingestion de la fenêtre, pas seulement le battement |
| **W9** | La sauvegarde ne modifie aucun fichier des dossiers suivis, par un appel système que la montre voit. Ce qu'aucune montre ne voit : le vidage du noyau, une écriture par io_uring (ses opérations ne passent pas par les appels système audités), une écriture dans un fichier ouvert **avant** le chargement des règles (seule l'ouverture est journalisée) — un `vide` ne dit jamais plus que « aucun appel système vu » | la capture de 02:00 | ce qu'elle écrit, nommé : jamais une raison de relâcher |

Un chemin relatif (un `openat` sur le descripteur d'un dossier, ou sur le dossier courant) est rendu relatif
(`./…`), jamais complété par une supposition ; `Fichiers` compte des noms distincts (`dcount`, une estimation
de Log Analytics au-delà de quelques milliers).

**Le retirer** : `auditd_write_watch_enabled = false` (ou la ligne retirée), puis le même
`make celebrimbor-auditd-plan` — il montre `2 to change` (le script redevient celui d'AUD1) — et
`make celebrimbor-auditd-up YES=1`. Cela ne défait rien sur la VM, comme pour AUD1 : sur chaque VM,
`sudo rm /etc/audit/rules.d/55-eregion-wrt1.rules && sudo augenrules --load`, puis
`sudo systemctl disable --now eregion-write-beat.timer`,
`sudo rm /etc/systemd/system/eregion-write-beat.{service,timer} && sudo systemctl daemon-reload`,
`sudo rm -r /var/lib/eregion/write-watch`. Les lignes ingérées restent jusqu'à la fin de la rétention
(30 jours).

---

## Le tenant de test dédié pour les techniques d'annuaire (TEN2, TEN2b, #857)

_Gestes de Jonathan, datés du 2026-11-30, réécrits le 2026-12-01 pour le module à part (TEN2b). Une
session n'applique jamais, ne lance jamais une technique, ne fait jamais `az login`. Plan montré avant
tout `apply`. Valeurs réelles en variables, écrites une fois dans un fichier **hors dépôt**,
`~/eregion-secrets/dir-tenant.env` (`${DIR}` ci-dessous : `export DIR=~/eregion-secrets/dir-tenant.env`),
jamais recopiées de l'écran ; chaque relevé par `echo "VAR=$(…)" >> ${DIR}`. Conception :
`docs/design/tenant-test-annuaire.md`._

**Pourquoi.** Une technique d'annuaire a besoin, au warmup, d'écritures Graph privilégiées, à
l'échelle du tenant. Le contrat d'Orodruin les refuse à raison sur le tenant réel. Un tenant dédié
(jetable, sans valeur) borne le rayon de souffle : la frontière est **structurelle** (frontière de
tenant). Le code refuse déjà de jouer une technique d'annuaire sans tenant dédié (`EREGION_STRATUS_DIR_TENANT`
renseigné **et** ≠ `EREGION_TENANT_ID`). Ces gestes posent le tenant, son identité et la détection.

### Deux fenêtres, deux comptes (01/12)

Le tenant dédié vit sous un **compte Microsoft séparé** (une inscription Azure gratuite) : le tenant
de base n'a pas de licence Entra payante, et Microsoft y refuse la création d'un tenant gouverné.
**Aucune identité n'a accès aux deux tenants.** D'où un module Terraform à part, `infra/dir-tenant`
(son état à lui), appliqué depuis la seule fenêtre du tenant dédié, et deux fenêtres, chacune nommée
à chaque geste :

- **Fenêtre A — le tenant réel** : `source ~/eregion/.envrc` (pas de direnv). Elle ne sert ici qu'à
  deux relevés, `REAL_TENANT` et `WATCH_OID`.
- **Fenêtre B — le tenant dédié** : `source ~/eregion/banc-annuaire/.envrc` (ignoré par git). Il vide
  les `AZURE_*` et `ARM_*`, pose `AZURE_CONFIG_DIR=$HOME/.azure-banc-annuaire` (la session `az` du
  compte du tenant dédié, à part de `~/.azure`) et charge `${DIR}` en **exportant** ses lignes (`set -a`
  autour du `source`) : `make` les lit dans l'environnement. Toute commande `make dir-tenant-*` part
  d'ici.

Ne jamais laisser les variables de l'une fuir dans l'autre : `make dir-tenant-*` refuse, avant tout
terraform, une variable `ARM_*` ou `AZURE_*` posée (hors les réglages de la CLI : `AZURE_CONFIG_DIR`,
`AZURE_CORE_*`, `AZURE_EXTENSION_*` ; le message dit leurs noms, jamais leurs valeurs), un
`AZURE_CONFIG_DIR` vide ou égal à `~/.azure`, un identifiant absent ou qui n'est pas un GUID, un
certificat absent ou qui porte une clé privée. Puis la garde du module refuse, **au plan**, une session
authentifiée ailleurs que dans le tenant dédié (les deux fournisseurs), un abonnement d'un autre
tenant, et un tenant dédié égal au réel.

Contrôle sans afficher, en fenêtre B :
`for v in DIR_TENANT DIR_SUB REAL_TENANT WATCH_OID; do printenv $v | grep -Eqx '[0-9a-fA-F-]{36}' && echo "$v ok" || echo "$v MANQUE"; done`
et `echo "$AZURE_CONFIG_DIR"` (le répertoire à part, jamais `~/.azure`).

### Les gestes `[J]`, dans l'ordre

1. **`[J]` G-T1 — le tenant dédié (fait le 01/12).** Sous le compte séparé, avec son abonnement.
   Relever, **fenêtre B**, après `az login` :
   `echo "DIR_TENANT=$(az account show --query tenantId -o tsv)" >> ${DIR}` et
   `echo "DIR_SUB=$(az account show --query id -o tsv)" >> ${DIR}`.
   C'est `EREGION_STRATUS_DIR_TENANT` (hors dépôt, dans `orodruin.env` pour le run) et
   `dir_tenant_id` / `dir_subscription_id` côté Terraform. **Jamais** le tenant réel (la garde du
   code et celle du module le refusent).

2. **`[J]` Les deux relevés du tenant réel — fenêtre A.** Le même fichier, sur le même poste :
   `echo "REAL_TENANT=$(az account show --query tenantId -o tsv)" >> ~/eregion-secrets/dir-tenant.env`
   (le tenant d'Orodruin et d'Imladris : le tenant gestionnaire de la délégation Lighthouse), et
   `echo "WATCH_OID=$(terraform -chdir=infra/glorfindel-host output -no-color -raw principal_id)" >> ~/eregion-secrets/dir-tenant.env`
   (l'object id de l'identité de la watch d'Imladris, lu dans l'état local d'Imladris ; `make
   imladris-init` d'abord si l'état n'est pas lisible sur ce poste). Puis, **fenêtre B**, re-sourcer
   son `.envrc` pour les charger.

3. **`[J]` Le certificat de l'injecteur.** Hors du dépôt, dans `~/eregion-secrets/` (fait le 01/12) :
   la clé (`dir-client.key`), la partie publique (`dir-client.crt`, PEM, 90 jours) et le PKCS#12 du
   run (`dir-client-cert.pfx`). Le module ne lit que la partie **publique** (`DIR_CERT`, défaut
   `~/eregion-secrets/dir-client.crt`) ; sa fin vient du certificat même (`openssl x509 -enddate`).
   Contrôles : `openssl x509 -in ~/eregion-secrets/dir-client.crt -noout -subject -enddate` répond, et
   `grep -c 'PRIVATE KEY' ~/eregion-secrets/dir-client.crt` rend `0`.
   **Le format du run : PKCS#12, sans mot de passe, chiffrement « legacy ».** Le même chemin va à
   `ARM_CLIENT_CERTIFICATE_PATH` — le fournisseur Terraform `hashicorp/azuread` 2.53.1, celui des
   techniques d'annuaire de la bibliothèque, dont le warmup tourne sans bloc provider : sa
   documentation dit de `client_certificate_path` « The path to a PKCS#12 bundle (.pfx file) », et son
   code d'authentification (`go-azure-sdk`, `pkcs12.DecodeChain`) ne lit rien d'autre — et à
   `AZURE_CLIENT_CERTIFICATE_PATH` — le SDK Go (azidentity : « a PEM or PKCS12 certificate file
   including the private key », mais son `ParseCertificates` ne lit pas un PKCS#12 dont le MAC est
   SHA-256, le défaut d'OpenSSL 3). D'où, une fois :
   `openssl pkcs12 -export -legacy -inkey ~/eregion-secrets/dir-client.key -in ~/eregion-secrets/dir-client.crt -out ~/eregion-secrets/dir-client-cert.pfx -passout pass:`
   Contrôle : `openssl pkcs12 -in ~/eregion-secrets/dir-client-cert.pfx -info -noout -passin pass: -legacy`
   dit `MAC: sha1` et ne demande aucun mot de passe.

4. **`[J]` G-T2 à G-T6 — le module `infra/dir-tenant`, fenêtre B.** Il pose, dans le seul tenant
   dédié : le groupe `rg-audit-annuaire`, qui ne porte que le workspace, et le workspace
   `law-audit-annuaire`, **francecentral** (westeurope refuse les nouveaux abonnements,
   `RequestDisallowedByAzure`) — G-T2 ; l'application `eregion-dir-injector`, son principal, la partie
   publique du certificat, et **une attribution de rôle d'application de Graph par permission**
   (`graph_app_permissions`, défaut `Application.ReadWrite.OwnedBy` et
   `RoleManagement.ReadWrite.Directory`) — c'est le **consentement**, sans le bouton du portail (le
   01/12, `az ad app permission admin-consent` n'avait rien fait sous l'administrateur au compte
   personnel) — G-T3 ; le paramètre de diagnostic d'Entra ID, **AuditLogs** → le workspace
   (`SignInLogs` éteint : Entra ID Free ne les exporte pas) — G-T4 ; la délégation **Lighthouse**,
   définition sur l'abonnement, affectation sur le groupe du workspace, `Log Analytics Reader` seul, à
   `WATCH_OID`, le tenant réel gestionnaire — G-T5 ; le groupe `eregion-dir-tenant-test-users` et des
   utilisateurs synthétiques (`eregion-test-*`, sous le domaine initial du tenant dédié, comptes
   désactivés), **seulement** avec un mot de passe hors dépôt — G-T6. Les fournisseurs de ressources
   (`Microsoft.OperationalInsights`, `Microsoft.Insights`, `Microsoft.ManagedServices`) : enregistrés à
   la main le 01/12 ; le module les enregistre au démarrage s'ils manquent, ces trois seuls.
   Les réglages (région, noms, permissions, utilisateurs) : `infra/dir-tenant/dir_tenant.auto.tfvars`
   (ignoré par git ; `dir_tenant.auto.tfvars.example`). Les identifiants n'y vont **pas** : `make` les
   passe en `-var`, qui prime.
   ```
   export TF_VAR_seed_password="$(cat ~/eregion-secrets/dir-seed-password)"   # facultatif : sans lui, le groupe seul
   make dir-tenant-init
   make dir-tenant-plan
   make dir-tenant-apply YES=1      # après relecture du plan
   ```
   (Le mot de passe, une fois : `openssl rand -base64 24 > ~/eregion-secrets/dir-seed-password && chmod 600 ~/eregion-secrets/dir-seed-password`.)
   **Le plan attendu**, sur un tenant dédié vide : `12 to add` (`terraform_data.dir_tenant_guard`, le
   groupe, le workspace, le diagnostic, l'application, son principal, son certificat, deux
   attributions de Graph, la définition et l'affectation Lighthouse, le groupe des identités de
   test ; 14 avec les deux utilisateurs), `0 to change`, `0 to destroy`. Toute autre ligne :
   s'arrêter.
   **Mesuré à l'apply (01/12)** : 14 ressources posées ; la délégation Lighthouse, qu'Azure demande à
   un compte **non invité** du tenant dédié propriétaire de l'abonnement, a été **acceptée sous le
   compte personnel** de la fenêtre B — aucun utilisateur natif à créer pour elle. (Si un autre tenant
   la refusait un jour à un compte vu comme invité : un utilisateur natif du tenant dédié, `Owner` de
   l'abonnement, `az login` sous lui en fenêtre B, puis `make dir-tenant-apply`.)
   **Les relevés, après l'apply** (fenêtre B ; retirer d'abord les anciennes lignes :
   `sed -i '/^DIR_WS=/d;/^DIR_WS_GUID=/d;/^DIR_APPID=/d;/^DIR_OID=/d' ${DIR}`) :
   `echo "DIR_WS=$(make -s dir-tenant-output NAME=dir_tenant_workspace_id)" >> ${DIR}`,
   `echo "DIR_WS_GUID=$(make -s dir-tenant-output NAME=dir_tenant_workspace_guid)" >> ${DIR}`,
   `echo "DIR_APPID=$(make -s dir-tenant-output NAME=dir_tenant_injector_client_id)" >> ${DIR}`,
   `echo "DIR_OID=$(make -s dir-tenant-output NAME=dir_tenant_injector_object_id)" >> ${DIR}`.
   `DIR_APPID` est `EREGION_STRATUS_DIR_CLIENT_ID` dans `orodruin.env` ; `DIR_WS_GUID` va au backend
   `dir_tenant` de la watch (TEN3, « Le workspace dédié ») ; `dir_tenant_workspace_id` et
   `dir_tenant_workspace_rg_id` sont les sorties du contrat de TEN3.
   **Vérifs** : une activité d'annuaire (créer puis supprimer un groupe à la main), puis, après
   quelques minutes, `az monitor log-analytics query -w "$DIR_WS_GUID" --analytics-query "AuditLogs | take 5" -o table`
   (`-w` attend le GUID) ; le consentement :
   `az rest --method get --url "https://graph.microsoft.com/v1.0/servicePrincipals/$DIR_OID/appRoleAssignments" --query "length(value)"`
   rend `2` ; la délégation : `az managedservices assignment list --include-definition true -o json | grep -o '"roleDefinitionId": "[^"]*"' | sort -u`
   ne rend que `73c42c96-874c-492b-b04d-ab87d138a893` (Log Analytics Reader). **Mesuré le 01/12** : le
   consentement rend `2` (deux attributions) ; la délégation, `Log Analytics Reader` seul ; les
   AuditLogs arrivent au workspace dédié en **~5 min** (un « Delete group » lu 5 min après le geste) ;
   la watch d'Imladris lit ce workspace par Lighthouse (le premier poll de la règle
   `entra-credential-added-dir-tenant`, sans erreur). Reste au banc : la latence de bout en bout,
   jusqu'à la carte (« Ce qui reste à mesurer au banc », plus bas).

### `identity` et le lecteur de la watch (IR1cc, #1602)

Le module déclare aussi, chacun derrière son drapeau, **éteint par défaut** (drapeaux éteints, le plan
ne change rien) : `identity`, l'exécuteur d'identité du tenant de test, et sa cible
(`infra/dir-tenant/identity.tf`, `identity_enabled`) ; le lecteur de la watch
(`infra/dir-tenant/watch_reader.tf`, `watch_reader_enabled`). La conception :
[`docs/design/reponse-identite.md`](design/reponse-identite.md), §9.3 et §9.4 ; les lignes de la matrice :
`dir-tenant-identity`, `dir-tenant-target`, `dir-tenant-watch-reader`
([`docs/design/identites.md`](design/identites.md)). C'est le geste 3 de « L'exécuteur d'identité sur
Imladris », après le geste 2 (`make imladris-identity-certs`).

**Les drapeaux**, dans `infra/dir-tenant/dir_tenant.auto.tfvars` (l'exemple les montre en commentaire) :
```
identity_enabled     = true
watch_reader_enabled = true
```
**Les parties publiques** ne s'écrivent pas dans ce fichier : `make dir-tenant-plan` et
`make dir-tenant-apply` les lisent là où `make imladris-identity-certs` les a écrites
(`DIR_IDENTITY_CERT`, défaut `~/eregion-secrets/identity.crt` ; `DIR_READER_CERT`, défaut
`~/eregion-secrets/dir-reader.crt`), lisent leur fin dans le certificat et passent les deux en `-var`.
`dir-tenant-guard` refuse, avant tout terraform, une partie publique présente sans bloc CERTIFICATE ou
avec une clé privée ; absente, elle passe, et c'est le module qui refuse un drapeau allumé sans elle (un
seul bloc CERTIFICATE, une fin 91 jours au plus après le plan — les deux mêmes préconditions que
l'injecteur).

**Le plan attendu**, sur le module déjà appliqué, les deux drapeaux allumés : `13 to add`, `1 to change`,
`0 to destroy`. Les 13 : pour `identity`, l'application, son principal, son certificat, l'attribution de
Graph (`Application.ReadWrite.OwnedBy`), le rôle d'annuaire `Directory Readers` (activé s'il ne l'est
pas) et son attribution au tenant, `Log Analytics Reader` sur le groupe du workspace d'audit,
l'application cible et son principal ; pour le lecteur, l'application, son principal, son certificat,
l'attribution de Graph (`Application.Read.All`). Le changement : les étiquettes du groupe du workspace
(`eregion-target=dir-tenant`, `eregion-zone=bench`, `eregion-identities` = l'object id de la cible),
en place. `identity_enabled` seul : `9 to add`, `1 to change` ; `watch_reader_enabled` seul : `4 to add`.
**Aucune ligne de l'injecteur** (`azuread_application.injector`, son principal, son certificat,
`graph_write`) ni du workspace : sinon, s'arrêter.

**Les sorties**, lues après l'apply par `make -s dir-tenant-output NAME=<nom>` (la valeur seule, aussi
dans un `$(…)` ; une lecture de l'état local, sans fournisseur ni identifiant : fenêtre B ou A ; jamais
`terraform` à la main), pour le geste 5 (`host.env` d'Imladris) :

| Sortie | Ce qu'elle porte | Où elle va |
|---|---|---|
| `dir_tenant_identity_client_id` | l'application d'`identity` | `EREGION_IDENTITY_EXECUTOR_CLIENT_ID` |
| `dir_tenant_identity_object_id` | le principal d'`identity`, le propriétaire de la cible | la vérification ci-dessous |
| `dir_tenant_identity_target_object_id` | l'application cible : ce que nomme `eregion-identities` | la vérification ci-dessous |
| `dir_tenant_identity_target_principal_object_id` | le principal de la cible | la vérification ci-dessous |
| `dir_tenant_watch_reader_client_id` | l'application du lecteur | `EREGION_DIR_READER_CLIENT_ID` |
| `dir_tenant_watch_reader_object_id` | le principal du lecteur | la vérification ci-dessous |
| `dir_tenant_window_b_object_id` | le compte de la fenêtre B, qui applique le module | (dans la liste suivante) |
| `dir_tenant_never_target` | l'injecteur, `identity` et le lecteur (l'application, son client id, son principal), puis le compte de la fenêtre B, séparés par des virgules | `EREGION_DIR_TENANT_NEVER_TARGET`, telle quelle |

Un drapeau éteint, ses sorties sont vides, et `dir_tenant_never_target` ne nomme que l'injecteur et la
fenêtre B.

**Vérifs** (fenêtre B) : le consentement d'`identity`,
`az rest --method get --url "https://graph.microsoft.com/v1.0/servicePrincipals/$(make -s dir-tenant-output NAME=dir_tenant_identity_object_id)/appRoleAssignments" --query "length(value)"`
rend `1` ; le même pour `dir_tenant_watch_reader_object_id` rend `1` ; les étiquettes du groupe,
`az group show --ids "$(make -s dir-tenant-output NAME=dir_tenant_workspace_rg_id)" --query tags -o json`,
portent `eregion-target`, `eregion-zone` et `eregion-identities` égale à
`dir_tenant_identity_target_object_id` ; les propriétaires de la cible, l'application puis son principal :
```
make -s dir-tenant-output NAME=dir_tenant_identity_object_id; echo
az ad app owner list --id "$(make -s dir-tenant-output NAME=dir_tenant_identity_target_object_id)" --query "[].id" -o tsv
az ad sp owner list --id "$(make -s dir-tenant-output NAME=dir_tenant_identity_target_principal_object_id)" --query "[].id" -o tsv
```
chacune des deux listes rend **un seul** id, celui de la première ligne (le principal d'`identity`) ;
un second (le compte de la fenêtre B, par exemple) : s'arrêter, la cible n'est plus à `identity` seul.
**À mesurer à l'apply** : que `azuread_directory_role` prenne sans erreur un `Directory Readers` déjà
activé dans le tenant.

### Du fait-main au module (fait le 01/12)

Le 01/12, avant le module, l'opérateur avait posé à la main, fenêtre B : le groupe
`rg-audit-annuaire` (métadonnée de région westeurope), le workspace `law-audit-annuaire`
(francecentral), l'application `eregion-dir-injector` et son principal, la partie publique du
certificat, et le consentement (le bouton du portail). Rien de réel n'y vivait : tout a été
**supprimé, puis recréé par le module** le même jour (le diagnostic d'Entra ID, l'application avec
son principal et son consentement, le workspace sans suppression douce, puis le groupe ; enfin
`make dir-tenant-plan`, `make dir-tenant-apply YES=1`). Les relevés `DIR_WS`, `DIR_WS_GUID`,
`DIR_APPID` et `DIR_OID` ont changé avec eux : ils sont reportés dans `orodruin.env`
(`EREGION_STRATUS_DIR_CLIENT_ID`) et dans la `glorfindel-config.yaml` d'Imladris (le backend
`dir_tenant`). Le certificat n'a pas changé : sa partie publique a été reposée sur la nouvelle
application, la clé et le `.pfx` restent valides. Plus rien n'est à importer : l'état du module tient
tout, et ses ressources ne se posent plus à la main.

**Le run du plan de contrôle** (`make orodruin-stratus SCENARIO=…`, de la main de Jonathan) agit
dans l'abonnement dédié **entier**, celui que nomme `EREGION_STRATUS_SUBSCRIPTION` dans
`orodruin.env` — jamais celui d'`AZURE_SUBSCRIPTION_ID`, aucun repli (STS1, #1993). Le run refuse,
avant tout appel, si la variable manque, n'est pas un GUID ou nomme un abonnement protégé (celui
d'Orodruin, `EREGION_PROTECTED_SUBSCRIPTIONS`). Aucune étiquette n'est lue : l'abonnement dédié est
l'inscription, la zone est `bench`, une technique seulement. Un scénario du plan de contrôle
(`target.type: azure_control_plane`) ne nomme pas de `resource_group` — le groupe est celui que crée
le `warmup` de Stratus, nommé au rapport (`stratus_group`) quand sa sortie le dit — et un
`subscription_id` qu'il nommerait doit être l'abonnement dédié. La cible du journal, de la fenêtre et
du rapport est `/subscriptions/<id>`, avec `confinement: stratus-subscription` ; le dry-run
(`DRY_RUN=1`) dit ce périmètre ou la raison du refus. Le détail : `docs/design/stratus-cible.md`,
§ 2, « État ».

**Le run d'annuaire** (au banc, ID1, de la main de Jonathan) : `make orodruin-stratus-dir
SCENARIO=backdoor-application-service-principal` (DRY_RUN=1 pour sonder sans détoner). À la
différence de `orodruin-stratus` (plan de contrôle, R2b), il ne **tire ni ne monte** l'assertion de
l'identité managée ; le **certificat** de l'application native du tenant dédié — le PKCS#12
`~/.eregion-dir/dir-client-cert.pfx` sur Orodruin, mode 600, dans un dossier 700 **hors de `~/runs`** (que
les autres conteneurs d'Orodruin montent en écriture) — est monté en lecture seule dans le **seul**
détonateur (`/run/stratus/dir-cert.pfx`, nommé par `EREGION_STRATUS_DIR_CLIENT_CERTIFICATE_PATH`),
et le détonateur ne reçoit d'`orodruin.env` qu'un fichier filtré, refait à chaque run
(`~/.eregion-detonator/detonator.env`, V31 ; supprimé dès que `docker run` l'a lu, en succès comme en
échec ; écrit après la garde de `~/runs`, si bien qu'une garde en échec n'en laisse aucun, IPC1 ; il ne garde qu'une ligne `NOM=valeur` écrite dès la première colonne, si bien qu'une ligne
indentée d'`orodruin.env` est écartée et le run échoue fermé, faute du réglage) ; le sous-processus
cross-tenant n'en hérite qu'une liste
fermée de noms (ni sous du banc, ni tenant réel, ni `EREGION_STRATUS_*` de R2b, ni la clé du modèle).
Le moteur et le détonateur se parlent par la **boîte du run** (IPC1) : `~/.eregion-ipc/run.*`, en 700,
neuve à chaque run, montée dans ces deux conteneurs seuls ; à la sortie, la cible imprime le journal
du détonateur (une ligne par phase jouée ou refusée : heure, demande, phase, rc ou raison) puis retire
la boîte. Un `~/.eregion-ipc` qui n'est pas un répertoire (un lien) arrête le run avant le détonateur ;
une ligne `refused:` dit qu'une demande sortait de la suite du run (`docs/design/stratus-cible.md`,
« La boîte du run »). Les deux cibles, `orodruin-stratus` et `orodruin-stratus-dir`, font de même.
`orodruin.env` porte `EREGION_STRATUS_DIR_TENANT` (`DIR_TENANT`) et
`EREGION_STRATUS_DIR_CLIENT_ID` (`DIR_APPID`), puis `make orodruin-push` (ou `orodruin-push-dev`) les
pose sur Orodruin. Une phase qui échoue dit la cause donnée par Stratus : son stderr, sinon son stdout,
où Stratus écrit l'erreur de Terraform (SPE1, #1457), ses 600 derniers caractères — plus besoin de
rejouer la phase pour la lire.

**Le PKCS#12 sur Orodruin, puis retiré (TEN2c).** Avant le run, **fenêtre A** (Orodruin est dans le
tenant réel ; `ORO_SSH_FINGERPRINT` posée, comme pour toute commande vers Orodruin) :
```
make orodruin-dir-cert          # DIR_PFX=… pour une autre source que ~/eregion-secrets/dir-client-cert.pfx
make orodruin-stratus-dir SCENARIO=backdoor-application-service-principal DRY_RUN=1
make orodruin-stratus-dir SCENARIO=backdoor-application-service-principal
make orodruin-dir-cert-rm       # après le run : le certificat vaut 90 jours, l'hôte est jetable
```
`orodruin-dir-cert` passe par le SSH **épinglé** (`orodruin-known`, `StrictHostKeyChecking=yes` sur le
seul `known_hosts` d'Orodruin) — jamais un `scp` à la main, qui sauterait la clé d'hôte. Elle refuse,
**avant tout envoi** et sans jamais montrer le contenu : un fichier absent ou vide ; un PEM (le
fournisseur `azuread` des techniques ne lit qu'un PKCS#12) ; un PKCS#12 illisible sans mot de passe,
dont le MAC n'est pas `sha1` (le format du run, plus haut : un PKCS#12 à MAC SHA-256, le défaut
d'OpenSSL 3, n'est pas lu par le SDK Go), ou sans clé privée ; sans adresse d'Orodruin, ou sans
l'empreinte de sa clé d'hôte. Le fichier passe par l'entrée standard de ssh (jamais en argument),
s'écrit sous `umask 077` dans un temporaire du même dossier, puis `chmod 600` et `mv` vers
`~/.eregion-dir/dir-client-cert.pfx` (le dossier en 700, refusé s'il est un lien) ; la taille relue sur Orodruin doit égaler la locale, sinon
l'échec est dit. Ce qu'on doit voir : `✓ The directory run's PKCS#12 is on Orodruin (<n> bytes, mode
600)`. `orodruin-dir-cert-rm` retire le fichier (et un temporaire resté d'une copie interrompue) ;
`orodruin-stratus-dir` refuse ensuite, avant tout appel, tant que le fichier manque.

**La détection au banc (additive).** La couche du client du banc
(`infra/glorfindel-host/client_rules.bench.yaml`) ajoute une **nouvelle** règle,
`entra-credential-added-dir-tenant`, avec `monitoring_backend: dir_tenant` (le backend dédié de
TEN3) : elle lit le workspace d'audit du **tenant dédié**. Ce n'est **pas** une copie override — la
règle livrée `entra-credential-added` reste intacte et lit le tenant **réel**. Les deux tournent côte
à côte. C'est une règle de plan de contrôle / d'identité, jamais une carte de VM sur ce backend
(conforme à TEN3). Un éventuel GUID dans la requête irait par `env_guids` (CAN2), jamais dans le
dépôt. **Le banc doit déclarer le backend `dir_tenant`** dans la `glorfindel-config.yaml` d'Imladris
(`monitoring_backends`, avec le workspace du tenant dédié lu par Lighthouse) ; sinon la règle est
**désactivée** et le dit (un backend dédié n'est jamais remplacé par un autre workspace — TEN3).

**L'armement d'un run d'annuaire.** Décision de Jonathan : un run d'annuaire s'arme sur la **preuve du
bac à sable** (IMDS coupé dans le réseau du détonateur) **seule** ; le rôle ARM du plan de contrôle de
Stratus (`read_stratus`) est **laissé de côté** (l'auth passe par l'application native du tenant
dédié, pas l'identité d'Orodruin). Sans R2b configuré, l'armement exige quand même cette preuve
sandbox ; le filet de l'exécuteur refuse toute phase si le bac à sable n'est pas prouvé.

**À confirmer par Jonathan** (relecture 5.5) : l'enrôlement d'une **cible d'annuaire** est un défaut
**conservateur** — la technique est dans l'allow-list fermée du catalogue et la garde dir-tenant
tient (refus avant armement, puis sur le pont) ; il n'y a **pas** d'inscription de zone type VM (pas
de tags `eregion-target`/`eregion-zone` sur un tenant). Un enrôlement plus riche viendra si la mesure
du banc (ID1) le demande.

**Ce qui reste à mesurer au banc** (pas au design) : le rôle Graph minimal du warmup ; la latence
de bout en bout, de la technique jusqu'à la carte de la watch ; le témoin du bornage structurel (un
credential du tenant dédié ne peut pas émettre de jeton Graph pour le tenant réel). Mesurés le 01/12
(plus haut) : la délégation acceptée sous le compte personnel, `Log Analytics Reader` seul, les
AuditLogs au workspace en ~5 min, la lecture du workspace par la watch. Le run réel et la mesure de
détection restent **ID1 (#281)**, de la main de Jonathan.

---

## Le canal d'audit au banc (SEC-A3d, #1372)

> **Depuis le 01/12** (la mesure de CR17, décision de Jonathan) : la table `EregionAudit_CL` n'est jamais une
> preuve. Une requête qui la lit demande une preuve, comme `Syslog` (`glorfindel/corroboration_query.py`). Le
> canal reste une collecte ; pour la 1.0, l'isolement sur root reste une carte.

**Pourquoi** ([`design/corroboration.md`](design/corroboration.md), §2.3, Q1). Les lignes d'AUD1 vont à
`Syslog` par `audisp-syslog`, et tout utilisateur local y écrit sous la même étiquette (`logger`) : elles ne
corroborent rien. Le fichier `/var/log/audit/audit.log`, lui, n'est écrit que par auditd, en root (CR7).
SEC-A3d fait lire ce fichier par l'agent Azure Monitor comme un **journal texte**, vers une table à lui,
`EregionAudit_CL`. Seul root écrit le fichier, mais la table reçoit aussi ce qu'un compte sans privilège
envoie aux points d'entrée locaux de l'agent : mesuré au banc le 01/12 (CR17), le canal ne tient pas contre
lui. Glorfindel ne compte jamais la table comme une preuve ; SEC-A3e (#1699) la montre sur la carte comme un
indice. Le canal a été appliqué au banc pour cette mesure ; chaque geste ci-dessous est de Jonathan. Les noms sont ceux du banc ; `<…>` est à remplacer, rien de réel dans ce dépôt.

**Un enrichissement facultatif, en recette seulement**, comme AUD1 : Eregion n'installe rien sur les VM
d'un client ([`glorfindel.md`](glorfindel.md), « Rien à installer chez un client »).

### Le contrat, écrit une fois

`infra/terraform/audit_channel.yaml` dit ce que lisent la DCR (`infra/terraform/audit_channel.tf`), le
script posé sur la VM (`infra/terraform/scripts/audit_channel.sh`, ses variables écrites par Terraform) et
le lecteur de l'indice (SEC-A3e, `glorfindel/audit_source.py`). `tests/unit/test_bench_audit_channel.py` et
`infra/terraform/tests/audit_channel.tftest.hcl` tiennent que les trois disent la même chose.

| | Le contrat |
|---|---|
| Le fichier | `/var/log/audit/audit.log` (`log_file` d'`auditd.conf`, posé par le script) |
| Ses droits | propriétaire root ; jamais d'écriture pour le groupe ni pour les autres. `audit_channel_log_group = "adm"` (le défaut) : `root:adm`, fichier `0640`, dossier `/var/log/audit` `0750` — le groupe des journaux d'Ubuntu, pour un agent qui ne lirait pas en root. `"root"` : `root:root`, `0600` et `0700`, root seul. Un groupe de lecture, jamais un droit d'écriture (CR9). Le script les pose, puis les vérifie : un écart fait échouer l'extension, en le disant (`SEC-A3d: <chemin> is '<lu>', not '<attendu>'` ; SEC-A3d1, #1392) |
| La forme d'une ligne | `type=<TYPE> msg=audit(<s>.<ms>:<n>): …` : le script pose `name_format = NONE` (aucun préfixe `node=`) et `write_logs = yes` ; `log_format = ENRICHED` vient d'AUD1 |
| Le flux, la table | `Custom-EregionAudit` vers `EregionAudit_CL` (plan Analytics, la rétention du workspace), colonnes `TimeGenerated` (l'heure d'ingestion : le lecteur date un événement par `msg=audit(…)`, §3.4), `Computer`, `FilePath`, `RawData` (la ligne entière) |
| Les types gardés | la transformation lit le type **en tête de ligne** (`^type=([A-Z_]+) msg=audit\(`), jamais une sous-chaîne, et ne garde que `USER_AUTH`, `USER_LOGIN`, `USER_CMD`, `ADD_USER`, `SYSCALL`, `EXECVE`, `PATH` (§2.1, §3.9). Le reste (`CRED_*`, `USER_START`, `SERVICE_*`, `PROCTITLE`, `CWD`…) ne sort pas de la VM |
| Le début d'un enregistrement | `YYYY-MM-DD HH:MM:SS`, qu'aucune ligne d'audit ne porte : chaque ligne est un enregistrement. Un format avec une espace, exprès : le noyau et libaudit écrivent en hexadécimal toute chaîne choisie par un utilisateur qui en contient une, si bien qu'un argument ne peut pas imiter ce début (CR9, CR11) |
| Les règles qui manquaient | `/etc/audit/rules.d/56-eregion-identity.rules` : `-w <fichier> -p wa -k identity` sur `/etc/group`, `/etc/passwd`, `/etc/gshadow`, `/etc/shadow`, `/etc/security/opasswd` (CIS) ; un fichier dont le dossier manque est sauté, et dit |

### Ce que le drapeau pose

`audit_channel_enabled = true`, **avec `auditd_enabled = true`** (seul, sans effet : le plan le dit par un
avertissement, `check.audit_channel_needs_auditd`) :

- la table `EregionAudit_CL` du workspace du banc ;
- une DCR à part, `dcr-celebrimbor-audit` (kind `Linux`), et son association à chaque VM du banc. **La DCR
  de la règle reste intacte** : `local6` y reste tant que les règles d'AUD1 et de VM3 lisent `Syslog` (Q7,
  SEC-A3e) ;
- dans la même extension `eregion-auditd`, après le script d'AUD1 (et de WRT1) : `scripts/audit_channel.sh`.

**Aucun rôle à l'identité des VM** : ni sur la DCR du canal, ni sur la table, ni sur le workspace, ni
au-dessus (tenu par `infra/terraform/tests/audit_channel.tftest.hcl` et
`tests/unit/test_bench_audit_channel.py`). `Monitoring Metrics Publisher` sur une DCR est le droit de l'API
Logs Ingestion (`Microsoft.Insights/Telemetry/Write`). L'identité d'une VM se prend par IMDS depuis tout
compte local ; par un point d'ingestion qui atteint la DCR (il en existe un dès que PIO1 est allumé), elle
écrirait un faux `USER_CMD` que la transformation garde. L'agent n'en a pas besoin : il passe par son
identité managée et l'association. **Si CR9 montre que l'agent n'envoie rien sans ce rôle**, il revient
dans un lot à lui, avec la mesure du refus d'un envoi d'essai (ci-dessous, étape 8), jamais ici.

**Aucun fournisseur nouveau** : azurerm 4.81.0 sait la table (`azurerm_log_analytics_workspace_table_custom_log`)
et le journal texte d'une DCR. **Aucun point de collecte (DCE)** : Learn n'en demande pas pour un journal
texte hors Private Link ; si rien n'arrive, c'est le premier contrôle (ci-dessous).

**Éteint, rien ne change** : ni table, ni DCR, ni association, et le script de l'extension reste
celui d'AUD1 (ou d'AUD1 puis WRT1), à l'octet. Le contrat, planifié contre de faux fournisseurs :
`terraform -chdir=infra/terraform test -filter=tests/audit_channel.tftest.hcl` (après un
`init -backend=false`).

**Le coût** (CR10, l'estimation de la conception, §4) : ~5 000 tentatives SSH par jour × 2 enregistrements
× ~400 octets pour une VM exposée, plus les `execve` des clés d'AUD1, soit ~0,12 Go par mois et par VM ;
2,99 USD le Go en West Europe au-delà des 5 Go gratuits du mois. Le banc reste sous 1 USD par mois, à
mesurer (M3, ci-dessous).

### Le plan, puis l'application (gestes de Jonathan)

Avant : `auditd_enabled = true` et l'extension d'AUD1 posée (« auditd au banc », ci-dessus) ; la console
d'Imladris montre gondolin et bree en `human_only` pendant la mesure (§5.2, étape 0).

```bash
# 1. Dans infra/terraform/terraform.tfvars (persistant, ignoré par git), avec auditd_enabled = true :
#      audit_channel_enabled   = true
#      audit_channel_log_group = "adm"     # le défaut ; "root" : root seul lit le fichier
# 2. Le plan ciblé, l'abonnement du banc vérifié d'abord (lecture seule) :
TF_CLI_ARGS_plan=-no-color make celebrimbor-audit-channel-plan
# 3. Une fois le plan relu :
make celebrimbor-audit-channel-up YES=1
```

**Le plan doit montrer**, et rien d'autre :
- `+ azurerm_log_analytics_workspace_table_custom_log.audit_channel[0]` (`EregionAudit_CL`) ;
- `+ azurerm_monitor_data_collection_rule.audit_channel[0]` (`dcr-celebrimbor-audit`) ;
- `+ azurerm_monitor_data_collection_rule_association.audit_channel["bree"]` et `["gondolin"]` ;
- `~ azurerm_virtual_machine_extension.auditd["bree"]` et `["gondolin"]`, mis à jour sur place : seul
  `settings` change (le script, plus long) ;
- `Plan: 4 to add, 2 to change, 0 to destroy`, et l'avertissement de Terraform sur le ciblage — attendu ;
- **aucune** `azurerm_role_assignment`.

Un changement sur une VM, le workspace, le groupe ou la DCR de la règle : **s'arrêter**, et le traiter à
part par `make celebrimbor-plan`. Un avertissement `audit_channel_needs_auditd` : `auditd_enabled` manque
au tfvars.

**L'extension a-t-elle tourné ?**
`az vm get-instance-view -g rg-celebrimbor -n vm-celebrimbor-bree --query "instanceView.extensions[?name=='eregion-auditd'].statuses[].message" -o tsv`.
Sa sortie doit finir par les droits (`/var/log/audit root:adm 750`, `/var/log/audit/audit.log root:adm 640`)
et les cinq montres `-w … -p wa -k identity`. Si elle est encore celle d'AUD1 seul, l'extension ne s'est
pas relancée. Chaque contrôle du canal arrête l'extension et dit ce qu'il a lu (SEC-A3d1, #1392), sans
compter sur le `set -e` d'AUD1 : le groupe absent de la VM (`SEC-A3d: group '<groupe>' is not on the VM`),
les droits du fichier ou du dossier (`SEC-A3d: <chemin> is '<lu>', not '<attendu>'`), le compte des montres
(`SEC-A3d: <n> identity watches loaded, <m> written`). L'extension en échec : le message est la dernière
ligne de sa sortie d'erreur, dans la même vue d'instance.

### La mesure : l'étape 5 du §5 (lecture seule, sauf les lignes forgées)

Quinze minutes après l'apply, dans l'espace de travail du banc (Logs), puis sur la VM par SSH :

1. **Des lignes arrivent (CR9)** : `EregionAudit_CL | where TimeGenerated > ago(1h) | summarize count() by Computer, FilePath`.
   Rien : la DCR associée (`az monitor data-collection rule association list --resource <id de la VM>`),
   le battement de l'agent (`Heartbeat`), puis les droits (`sudo stat -c '%U:%G %a' /var/log/audit /var/log/audit/audit.log`).
   Si l'agent ne lit pas le fichier avec ces droits, changer de groupe, jamais donner une écriture ; si
   un DCE manque, le dire dans un lot à lui.
2. **M3** (`design/corroboration.md`, §5.4) : les lignes, les octets (`_BilledSize`) et le délai p95 entre
   `msg=audit(…)` et `TimeGenerated`, par type — `wait_s` de l'audit (CR9), le volume (CR10).
3. **Une ligne, un enregistrement** : `EregionAudit_CL | where RawData contains "\n" | count` doit rendre 0
   (`contains`, pas `has` : un saut de ligne n'est pas un terme), et les types vus doivent être ceux du
   contrat.
4. **La rotation (CR9)** : `sudo service auditd rotate` ; les lignes continuent d'arriver, sans doublon
   (`summarize count() by RawData | where count_ > 1`).
5. **Le sudo (CR12)** : un `sudo -n true` ; son `USER_CMD` dans la table et sa ligne `Syslog` à 2 s au plus.
6. **La ligne forgée (CR11)** : l'étape 3 du §5.2 refaite — la ligne `audisp-syslog` forgée est dans
   `Syslog`, absente de `EregionAudit_CL`. Le fichier n'est pas la seule voie d'écriture dans la table : il
   y en a deux autres, que mesurent les étapes 7 et 8.
7. **CR7, et les points d'entrée locaux de l'agent (CR17)** : en compte sans privilège, `auditctl -m test`
   échoue, et rien de nouveau dans la table. Puis `sudo ss -tlnp` et `sudo ss -xlp` : les points d'entrée
   locaux de l'agent, relevés sur bree le 30/11 (l'étape 4 du §5). Dans chacun, un enregistrement d'audit
   écrit par un compte local. Puis M3 : rien ne devait arriver dans `EregionAudit_CL`. **Mesurée le 01/12 :
   un faux arrive, indiscernable (CR17) ; détail hors du dépôt.** Le canal A ne corrobore donc rien, et Q1 a
   été revue le 01/12 (`design/corroboration.md`, §5, CR17, et §6.1 ter).
8. **L'ingestion par l'identité de la VM (CR17)** : depuis la VM, en compte sans privilège, le jeton de son
   identité managée par IMDS (`curl -s -H Metadata:true "http://169.254.169.254/metadata/identity/oauth2/token?api-version=2018-02-01&resource=https://monitor.azure.com"`),
   puis un POST d'un enregistrement d'essai vers le flux, par chaque point d'ingestion du groupe du banc (un
   DCE, s'il y en a un, celui de PIO1 compris) : `POST https://<point d'ingestion>/dataCollectionRules/<immutableId de dcr-celebrimbor-audit>/streams/Custom-EregionAudit?api-version=2023-01-01`,
   le jeton en `Authorization: Bearer`. **Attendu : un refus (403)**, et rien dans la table. Le jeton ne
   s'écrit nulle part, et ce geste est celui de Jonathan.

Les chiffres vont dans `design/corroboration.md` (§5, CR7, CR9 à CR12, CR17) et ici. Depuis CR17, la table
n'est jamais une preuve, quel que soit le résultat de l'étape 8 ; SEC-A3e (#1699) la montre comme un indice.

### Revenir en arrière

`audit_channel_enabled = false` (ou la ligne retirée), puis le même `make celebrimbor-audit-channel-plan` —
il montre la table, la DCR et ses associations retirées, et l'extension mise à jour (le script
redevient celui d'AUD1, ou d'AUD1 puis WRT1) — et `make celebrimbor-audit-channel-up YES=1`. Retirer la
table efface ses lignes. Cela ne défait rien sur la VM, comme pour AUD1 : sur chaque VM,
`sudo rm /etc/audit/rules.d/56-eregion-identity.rules`, `log_group = root` dans `/etc/audit/auditd.conf`,
puis `sudo augenrules --load && sudo service auditd restart` et
`sudo chmod 0700 /var/log/audit && sudo chown root:root /var/log/audit /var/log/audit/audit.log && sudo chmod 0600 /var/log/audit/audit.log`.

---

## Coûts réels (West Europe)

- **Infra existante** : LLM API uniquement (Anthropic défaut), <$2/mois (~$0.05–0.10 par run)
- **Infra Celebrimbor (Terraform)** : ~$25–35/mois (VM ~6h/jour + disques + IP + backup + LAW). Jetable — `make celebrimbor-stop` pour pauser sans détruire. `make celebrimbor-up` montre le plan et demande « yes » ; `YES=1` l'applique sans le relire (SEC6, comme les autres cibles Terraform). ⚠️ **`celebrimbor-down` est GARDÉ** (suite incident 2026-06-25 où un `down` non scopé a emporté tout le baseline) : il est **symétrique de `up`** et **protège le baseline**. `make celebrimbor-down TOPO=multinic` → destruction **scopée** d'une topo (via `-target` sur son RG), baseline intact. `make celebrimbor-down` **sans arg refuse** et exige `CONFIRM=<instance>` pour un teardown total (baseline inclus). Retirer une topo proprement = `enabled: false` dans `config.yaml` + `make celebrimbor-up`. Convention : chaque topo définit `azurerm_resource_group.<topo>` (count) = la cible `-target`. **Exception, la topologie ciblée `ephemeral`** (EPH1) : ses ressources vivent dans `rg-celebrimbor` et restent `enabled: false` dans `config.yaml` ; `TOPO_TARGETS_ephemeral` (Makefile) liste ses `-target`, `make celebrimbor-plan|up|down TOPO=ephemeral` les pose, et elle se retire par `make celebrimbor-down TOPO=ephemeral`, jamais par un `make celebrimbor-up` complet tant qu'elle vit (« Les VM jetables du banc (EPH1) »).
- **Journaux d'activité et d'Entra ID au banc (ID1)**, s'ils sont activés : `AzureActivity` gratuite ; `AuditLogs` et `AADServicePrincipalSignInLogs` à 2,99 USD le Go en West Europe au-delà des 5 Go gratuits du mois — estimés à moins de 2 USD par mois sur le banc, à mesurer (« Les journaux d'activité et d'Entra ID au banc », ci-dessus).
- **auditd au banc (AUD1)**, s'il est activé : les lignes d'auditd dans `Syslog` (local6), 2,99 USD le Go
  en West Europe au-delà des 5 Go gratuits du mois — estimées à moins de 1 USD par mois sur le banc
  (~3 Ko par exécution d'un humain en root), à mesurer (« auditd au banc (AUD1) », ci-dessus).
- **La preuve par les blobs de flux (SEC-A3f)** : la collecte, rien de plus (novembre au 30/11 : Network Watcher 0,42 €, Azure Monitor 2,50 €, le stockage dans les 21,81 € de Storage) ; la lecture, quelques dizaines de transactions par heure et par VM exposée, à relever par Jonathan (« Le coût de la preuve par les blobs de flux », ci-dessus).
- **L'attente de la preuve (SEC-A3c)** : aucune ressource ; une décision du modèle de plus par adresse corroborée, 3 appels au plus avec ses tirages, plus les tours de l'enquête quand elle est active (« Le coût de l'attente de la preuve », ci-dessus).
- **Le compte des flux réseau (INF-FL)** : un compte de stockage n'a pas de frais fixes ; on paie la capacité et les opérations, à l'usage (Azure Blob Storage). Les blobs des flux, leurs écritures (un ajout par minute) et les lectures de traffic analytics **changent de compte, ils ne doublent pas** : le coût total reste celui d'avant. Le seul surcoût est passager : l'ancien historique, 7 jours au plus, dans le compte des exercices. Le coût réel se relève sur la facture, avec ceux des flux (`docs/design/corroboration.md`, §5.2, étape 1).
- **Orodruin et le drill de la semaine (DRL1c)** : la VM (D2als_v6) éteinte chaque soir à 23:00 UTC, et réveillée le mardi à 18:40 UTC par la Logic App du drill, une fois armé : environ 4 h 20 de VM par semaine, quelques euros par mois ; la Logic App (Consumption) coûte une exécution d'une action par semaine, négligeable. Ordre de grandeur, moins de 10 € par mois avec gondolin (`docs/design/drill-banc.md`, §5.3), à relever sur la facture après une semaine armée.
- **Qui écrit sous Linux (PIO1)**, s'il est activé : les échantillons de `process.disk.io` dans l'espace de travail Azure Monitor, 0,11 USD les 10 millions ingérés (prix de détail public relevé le 27/11, 18 mois de rétention compris) — environ 0,29 USD par mois pour les deux VM du banc, 1,43 USD pour dix, à relever sur la facture (« Qui écrit sous Linux, au banc (PIO1) », ci-dessus).
- **Qui écrit sous Linux, par auditd (WRT1)**, s'il est activé : les lignes des montres d'écriture dans `Syslog` (`local6`), 2,99 USD le Go en West Europe au-delà des 5 Go gratuits du mois — estimées à ~0,2 USD par mois pour les deux VM du banc (le battement surtout, ~3 Ko par événement), à mesurer (« Qui écrit sous Linux, par auditd (WRT1) », ci-dessus). Hors du banc, le choix des dossiers décide du coût.
- **Chaos Studio (G0)** : facturé à l'usage des expériences (une panne de 5 min sur une VM). Feu vert du 15/10 sur une estimation de 11 à 42 € par mois pour 2 à 4 campagnes (ROADMAP) ; le coût réel est à relever sur la facture après le premier run.
