# Stratus — l'abonnement de test dédié et la cible (R2b)

_Conception — 2026-11-06 (v4 — identité et zone **tranchées par Jonathan le 06/11**, après les relectures Opus 5.5 v1 `blocking` et v2 `changes`) — statut : **conception, à relire avant tout code** (R2b, #608, « Partie de #79 »). Fait suite à R2a (fusionné le 06/11, `3f6ae335`)._

## La décision (Jonathan, 06/11, en interactif)

**Stratus tourne dans un abonnement de test dédié, unique et permanent**, où **rien d'autre ne vit** : ni Imladris (anciennement H0), ni Orodruin, ni le canari, ni `rg-celebrimbor`. La cible d'une technique est le groupe que crée son `warmup` **dans cet abonnement**. Cette décision remplace celle du matin (le groupe dans l'abonnement du banc partagé), cassée par la relecture v1 : sous l'identité d'Orodruin, créer/détruire un groupe dans l'abonnement partagé demandait des droits qui atteignaient tout le banc, et un « droit de tag étroit » ne bornait rien.

**Ce que l'abonnement dédié règle, et ce qu'il ne règle pas.** Le périmètre devient l'abonnement entier : **plus de tag d'inscription** (donc plus de `tags/write`, plus d'ABAC) — appartenir à l'abonnement dédié *est* l'inscription. Mais **l'abonnement vide n'est pas, à lui seul, un garde-fou** : un rôle large (Contributor) y permettrait encore d'aveugler la watch (supprimer le paramètre de diagnostic), de supprimer l'alerte de budget, de créer des ressources coûteuses, de créer une identité managée à credential fédéré (persistante dans le tenant), ou d'ouvrir une sortie Internet par une VM pilotée en Run Command — ce qui contournerait « Orodruin sans Internet ». Le garde-fou est donc **un rôle personnalisé fermé + une Azure Policy** sur l'abonnement dédié (§ 1, § 6), pas la seule vacuité. Le blast radius est l'abonnement dédié **borné par ce rôle et cette policy**.

Le coût d'un abonnement est nul en lui-même ; l'ingestion d'`AzureActivity` dans un workspace est **gratuite** (`infra/terraform/activity_log.tf`). Le seul risque est un `cleanup` raté qui laisse des ressources payantes — l'**Azure Policy** (types/SKU/régions) en est le vrai plafond, l'alerte de budget n'étant qu'une notification (évaluée avec 8–24 h de retard).

Le cycle de R2a est inchangé — `warmup → detonate → revert → cleanup` ; R2b change **où** il tourne et **comment la watch l'observe**.

---

## La provenance du binaire — submodule officiel + patchs relus en repo (R2BW, #608 ; SPN1, #2005)

**Montrer d'où vient le rouge, et upgrader quand on veut.** Jusqu'à R2BV, `make stratus-stage` **téléchargeait** le binaire officiel de DataDog et vérifiait son sha256 contre le `checksums.txt` publié. R2BW remplace cette étape binaire : Stratus est **vendoré en submodule** — le dépôt **officiel** `DataDog/stratus-red-team` à `annatar/stratus/stratus-red-team/`, **épinglé au commit d'un tag** (`v2.39.0` depuis SPN1, `2b63bed6d0d9`, après `v2.38.1`) — et le binaire est **construit depuis cette source** (`scripts/stratus_build.py`, `make stratus-build`), jamais téléchargé. Terraform et les providers **restent des downloads HashiCorp officiels**, vérifiés contre le PIN ; seules leurs versions sont **lues dans le submodule** (`TerraformVersion` et les `required_providers` des techniques azure) — source unique de vérité.

**Notre modif vit dans eregion, pas dans un fork — et l'amont l'a reprise.** Le submodule reste **l'officiel pristine** ; un changement de notre part est un patch en repo, relu, dans `annatar/stratus/patches/`. Le build applique **chaque** `*.patch` de ce répertoire, par ordre de nom, à une **copie** de la source ; un patch qui ne s'applique pas refuse le build. **Aucun patch depuis SPN1 (#2005)** : notre seul patch, `bastion-sku.patch` (`create-bastion-shareable-link` : `Standard_F2` → `Standard_D2as_v7` + image Gen2 `2022-datacenter-g2` — **uniquement des SKU de gabarit cible**, aucune logique offensive réécrite, validé au banc), a été proposé à DataDog, fusionné (DataDog/stratus-red-team#1044, 14/12) et publié dans **v2.39.0** ; le binaire est donc le **commit officiel tel quel**. Le mécanisme reste, à zéro patch, pour que la provenance « commit officiel + patchs relus » reste possible (`annatar/stratus/patches/README.md`). Le build fait ensuite `CGO_ENABLED=0 go build -trimpath -ldflags="-w -s"` (Go épinglé) → un binaire **reproductible** dont le sha256 est enregistré dans `annatar/stratus/PIN` et **revérifié avant chaque phase** par l'adaptateur (SEC5, inchangé). Le build tourne **par défaut dans le conteneur `golang` épinglé par digest** (`GO_IMAGE` ; R2BX), donc **aucun Go local n'est requis** sur le poste. v2.39.0 exige `go 1.27.0` (`v2/go.mod`) : depuis SPN1, l'image est `golang:1.27.5` épinglée par digest, et `GO_VERSION` (go1.27.5) dit ce que le build exige ; `EREGION_GO=<chemin>` force un `go` local à la place, **refusé avant tout build** s'il n'est pas `GO_VERSION` (un autre Go donne un autre sha). Deux builds propres donnent le même sha (`ad5b7052…f6cd81`, mesuré par SPN1). Quiconque rebuild le commit (+ les patchs) avec le même Go obtient le même sha : la provenance devient **la nôtre** (notre build), compensée par le commit épinglé + le build reproductible + aucun patch — l'invariant « pas de logique offensive maison, bibliothèque publique » tient (on vendore et on build la lib, on ne la réécrit pas).

**Upgrader « quand on veut »** = bumper le submodule sur le commit d'un nouveau tag officiel, vérifier que les patchs du répertoire s'appliquent (s'il y en a), monter `GO_IMAGE` et `GO_VERSION` ensemble si le `v2/go.mod` du tag l'exige, relancer deux fois `make stratus-build` à vide (le même sha, enregistré dans `PIN` ; relire `TerraformVersion`, les `required_providers` et `IMPLICIT_VERSIONS` — inchangés de v2.38.1 à v2.39.0), re-stage, re-build l'image (`make orodruin-push-dev`, de la main de Jonathan, après son propre `make stratus-build` : le seul chemin qui porte Stratus, l'image publiée de `make orodruin-push` n'en porte jamais, la CI ne stage rien). Le submodule est un **intrant de build**, exclu de l'image (`.dockerignore`) ; le binaire construit n'est jamais commité (`annatar/stratus/staged/` gitignoré, l'image le `COPY`). Défense en profondeur possible en v2 : signer le binaire construit par cosign (clé dédiée, comme SEC19).

**Le SBOM et le scan, avant que l'image quitte le poste (SBM1, #1982).** `make stratus-build` finit par `scripts/stratus_sbom.py prove` : le syft épinglé écrit le SBOM (`stratus-sbom.spdx.json`, SPDX JSON : les modules Go du binaire, de Terraform et de chaque provider, plus un paquet par pièce épinglée, sa version et le sha256 du PIN, revérifié), le grype épinglé, sa base mise à jour dans un pas à part, écrit le scan daté (`stratus-scan.json` : l'heure UTC, la version de grype, l'âge de la base, le sha256 de chaque fichier du staging, le verdict). Les deux sont posés à côté du staging, donc dans l'image sous `/opt/stratus/`. **Décisions de Jonathan du 17/12** : local seulement, rien en CI ; seul le binaire que nous construisons (sa stdlib Go et ses modules) refuse une CVE élevée ou critique corrigée en amont, et on la corrige en montant le pin ; Terraform et les providers sont listés, jamais refusés ; une CVE sans correctif ne refuse jamais ; un rapport qui ne se lit pas refuse. Le jugement d'une correspondance est celui de la porte de release (`image_cves.readings`), sans copie. `make orodruin-push-dev` lance `scripts/stratus_sbom.py gate` avant son `docker build` et refuse sans un scan accepté, de 7 jours au plus (`MAX_SCAN_AGE`, choix de l'Orchestre : 7 jours tout juste passent, une seconde de plus refuse), qui nomme le sha256 de chaque fichier du staging présent ; un staging vide ne déclenche rien. Le détail : `annatar/stratus/README.md`. Plus tard : construire ou scanner la chaîne en CI, signer l'image d'injecteur.

**Terraform 1.3.10 : on suit l'amont.** Stratus fixe la version dans son code (`TerraformVersion`, `v2/pkg/stratus/runner/terraform.go`) et l'installe lui-même ; la monter demanderait un patch de Stratus, que nous n'avons pas (SPN1). Terraform 1.3.10 est construit avec Go 1.19.6 ; les providers avec Go 1.21.3 (azuread 2.53.1), 1.22.7 (random 3.6.3) et 1.26.5 (azurerm 4.81.0). Relevé du 17/12 (syft v1.51.1, grype v0.121.1, base du 17/12, sur les archives du PIN, sha256 vérifié) : 320 correspondances, toutes corrigées en amont sauf une ; Terraform 15 critiques et 73 élevées (stdlib go1.19.6, `golang.org/x/crypto` 0.5.0, `golang.org/x/net` 0.5.0, `hashicorp/go-getter` 1.6.2, `grpc` 1.47.0), azuread 6 et 39, azurerm 2 et 23, random 5 et 31. Listées à chaque build, jamais un refus ; ce qu'un `warmup` ou un `cleanup` en atteint n'est pas mesuré : le point reste ouvert au modèle de menace.

---

## 1. L'identité qui agit (B — identité dédiée + bac à sable), et le contrat

### La décision : une identité propre à Stratus, dans un bac à sable (Jonathan, 06/11)

**Stratus n'agit pas sous l'identité d'Orodruin.** Une **seconde identité**, dédiée à Stratus, porte un **rôle personnalisé fermé sur le seul abonnement dédié** (jamais Contributor ; `NotActions` : `diagnosticSettings/write`+`/delete` — la lecture reste, pour le contrat (b) —, `Consumption`/`CostManagement`, les credentials fédérés — § 6). Stratus, son Terraform et azurerm tournent dans un **bac à sable qui ne peut pas obtenir le jeton propre d'Orodruin** : Stratus n'a aucune entrée de cible, seul le RBAC le borne, donc son identité doit être strictement la sienne.

**Le mécanisme du bac à sable est une hypothèse à mesurer au banc** (écrite comme telle) : soit un conteneur ou un espace réseau avec un **proxy de jeton limité au `client_id` de Stratus**, soit une fédération « identité managée comme credential » d'une application. **Mesure, avant le code** : depuis le bac à sable, une **demande de jeton pour l'identité d'Orodruin doit échouer**.

**À écarter explicitement** : une UAMI attachée à la VM **sans** bac à sable n'isole rien (le bac à sable pourrait demander le jeton propre d'Orodruin) — ce n'est pas la solution. Le danger est **à sens unique** : seul le sens **bac à sable (Stratus) → jeton d'Orodruin** est à interdire. Le sens inverse est **voulu** — le processus d'Orodruin, **hors du bac à sable**, détient le jeton de Stratus pour lancer l'outil et pour les lectures du contrat (ci-dessous). L'identité de Stratus **vit dans le tenant**, comme tout principal ; l'invariant porte sur ce qu'elle **fait**, pas sur où elle existe.

L'identité distincte donne un **appelant distinct** dans `AzureActivity`, ce qui fonde un invariant à écrire : **une identité Stratus vue agir hors de l'abonnement dédié = critique** (N5).

### Ce que le contrat doit faire — et avec quel jeton il lit (N1)

Le contrat d'Orodruin pour **sa propre identité reste quasi tel quel** (`orodruin.py:226-227`). Mais `orodruin-check` doit **lire** l'abonnement dédié pour l'armer (les attributions de Stratus, le paramètre de diagnostic, les groupes à COLD), et `read_identity` lit avec le **jeton d'Orodruin** : sans aucun droit là, il prend un 403 — ou pire, une **liste vide** qu'il croirait prouver une absence (le bug M191). D'où un partage des lectures, **par jeton**, qui ne demande aucune décision de Jonathan :

- **(a) les attributions de Stratus** (prouver que son identité ne tient qu'un rôle fermé, sur ce seul abonnement) se lisent avec le **jeton d'Orodruin** : son identité reçoit, **sur l'abonnement dédié seulement**, exactement `AUTHZ_READ_ONLY` (`roleAssignments/read`, `roleDefinitions/read`) — le **seul** droit que le contrat **inchangé** admet déjà hors du banc (`orodruin.py:105-108, 322-324`). Rien d'autre pour l'identité d'Orodruin là-bas.
- **(b) le paramètre de diagnostic et les groupes (COLD)** se lisent avec le **jeton de Stratus**, par le processus d'Orodruin **hors du bac à sable** (sens voulu, § décision). Le rôle fermé de Stratus contient donc `Microsoft.Insights/diagnosticSettings/read` et `…/resourceGroups/read` ; et son `NotActions` sur les paramètres de diagnostic se resserre de `*` à **`write` + `delete`** (lire oui, modifier/supprimer non — Stratus ne peut pas aveugler la watch).
- **l'absence ailleurs** (le banc, l'abonnement de la VM : l'identité Stratus n'y tient rien) se lit avec le **jeton d'Orodruin**, filtré `assignedTo('<oid de Stratus>')`.
- **Rôle fermé (SEC11)** : jamais un joker, **aucune action `Microsoft.Authorization`** (N6) sur le rôle de Stratus ; `roleAssignments/read`/`roleDefinitions/read` sont le `AUTHZ_READ_ONLY` d'**Orodruin** (point (a) ci-dessus), pas du rôle de Stratus. Les actions d'attaque minimales par technique, mesurées au banc (§ Questions).
- **Refuser si `EREGION_STRATUS_SUBSCRIPTION` vaut l'abonnement du banc, celui de la VM, celui d'Imladris ou celui de la VM d'Orodruin** : sans ce refus, une ligne d'`orodruin.env` ramènerait le bloquant v1. `orodruin-check` → `passive`.
- **Les autres abonnements du tenant restent improuvables** (la lecture ne prouve l'absence que sur l'abonnement dédié, le banc et la VM).

**À mesurer** : que le jeton d'Orodruin, avec `AUTHZ_READ_ONLY` sur l'abonnement dédié, liste bien les attributions de Stratus (et non un 403 ou une liste vide trompeuse).

### Sans l'abonnement dédié : refus, jamais l'identité d'Orodruin (STG1, 11/12)

_Audit du 04/12 (#1980)._ Avant STG1, `read_stratus` et `read_sandbox` étaient **inertes** quand
`EREGION_STRATUS_SUBSCRIPTION` manquait : un armement pour Stratus annonçait deux garanties qu'il
n'avait pas lues, et une phase pouvait tourner en local, sous l'identité managée d'Orodruin (le repli
de MSI1). Désormais :

- `check(for_stratus=True)` sans la variable rend la garantie `stratus` **manquante**
  (`stratus_subscription_unset`), avec une raison qui nomme la variable : passif ;
- `read_sandbox` lit toujours sa preuve ; seuls un armement pour Stratus ou pour l'annuaire
  l'appellent, la base (`orodruin-check`, Gothmog, un run sur une VM, le drill) ne lit ni l'une ni
  l'autre, variable posée ou non ;
- **aucune phase en local** : sans détonateur (`EREGION_STRATUS_IPC`), le moteur refuse le run avant
  toute phase (seules les lectures du contrat, à l'armement, ont eu lieu ; `_run_stratus`,
  `_run_stratus_directory`), et l'exécuteur refuse la phase avant de la journaliser (filet) ;
- le détonateur ne se replie plus sur l'identité de l'hôte (`azure_provider_env`) : une technique
  du plan de contrôle sans identité dédiée refuse ; une technique d'annuaire garde la sienne
  (`stratus_dir_env`).

Le seul chemin d'une technique du plan de contrôle est donc `make orodruin-stratus`, avec
`EREGION_STRATUS_SUBSCRIPTION` et `EREGION_STRATUS_CLIENT_ID` dans `orodruin.env`
(`infra/orodruin/orodruin.env.example`).

### Ce que le sous-processus reçoit, ce qui tourne, où il agit (V31, #889)

L'exécuteur du plan de contrôle, durci :

- **Une liste fermée de noms.** Le sous-processus de Stratus n'hérite plus de l'environnement du
  processus : seulement `PATH`, la locale (`LANG`, `LC_ALL`, `LC_CTYPE`), `TZ`, le magasin de
  certificats (`SSL_CERT_FILE`, `SSL_CERT_DIR`) et `TMPDIR`
  (`annatar/executors/stratus_host.py::INHERITED_ENV`), puis les réglages hors ligne (`airgap_env`)
  et l'identité du run : la fédérée sur l'abonnement dédié (plan de contrôle) ou l'application
  native du tenant dédié (annuaire). Les deux chemins partagent la même liste ; la liste de noms à
  retirer de TEN2 a disparu avec elle.
- **Le détonateur ne reçoit plus tout `orodruin.env`.** `make orodruin-stratus` et
  `make orodruin-stratus-dir` en tirent, à chaque run, un fichier filtré
  (`~/.eregion-detonator/detonator.env`, répertoire en 700, fichier en 600, hors de `~/runs` que
  les autres conteneurs montent en écriture) : le tenant, l'abonnement et le client id de Stratus,
  ou l'application du tenant dédié, plus l'emplacement des fichiers mis en place. Jamais la clé du
  modèle, les canaux, la clé de la watch ni l'abonnement du banc. Le fichier est supprimé dès que
  `docker run` l'a lu (le détonateur part en `-d`), en succès comme en échec : sur le chemin
  d'annuaire, il porte le secret de l'application du tenant dédié, s'il est posé. Il s'écrit après
  la garde de `~/runs` (`ORO_DIRS`, qui arrête le run avant sa suppression) : une garde en échec
  n'écrit rien (IPC1) ; seul un run coupé net entre l'écriture et la suppression le laisse, en 600,
  jusqu'au suivant qui le réécrit. Le filtre ne garde
  qu'une ligne `NOM=valeur` écrite dès la première colonne : une ligne indentée, ou un nom sans `=`,
  que docker accepterait, est écartée, et le run échoue alors fermé, faute du réglage, sans le dire.
- **Ce que ça ne fait pas.** Un nom non transmis n'est pas un nom illisible : le moteur, sur le
  bridge, garde tout `orodruin.env`, et un processus du même utilisateur dans un même conteneur
  pourrait lire l'environnement d'un autre (`/proc/<pid>/environ`). La séparation tient parce que
  le code tiers tourne dans un autre conteneur, le détonateur, qui ne reçoit que le fichier filtré.
- **Seule une entrée prête tourne.** `allowed_techniques` ne garde que les entrées `implemented` ou
  `proven` (`eregion_core.experiment.is_ready`) ; `resolve` refuse une entrée `planned` avec la
  raison, avant le binaire ; le dry-run montre le statut et le refus. Une entrée passe `proven`
  seulement avec une preuve datée au banc, un run et sa détection, relevée dans #281 ou #857 et
  citée sur sa ligne de statut. La garde (`tests/unit/test_stratus_hardening.py`) lit le
  catalogue tel qu'écrit et refuse une entrée `proven` dont la ligne de statut ne cite pas un
  commentaire de #281 ou #857 ; elle ne vérifie ni la date ni le run, que la relecture tient. **Le lien Bastion partageable
  (`create-bastion-shareable-link`, T1133) est `proven` depuis le 21/12** (SPV1, #2147) : run
  `20261221T102732Z`, détecté 461 s après la détonation pour 600 s attendues
  ([#281](https://github.com/grootcyber/eregion/issues/281#issuecomment-7909841072)). Il reste
  sur la liste fermée : `is_ready` est la seule porte. La commande sur VM reste `implemented`.
- **Le chemin du groupe.** `group_path` (`eregion_core/inscription.py`) ne bâtit le chemin ARM que
  d'un abonnement GUID et d'un nom de groupe valide (1 à 90 caractères ASCII parmi lettres,
  chiffres, `.`, `_`, `-`, `(`, `)`, sans `.` final), sinon il refuse avant toute lecture ; le
  moteur, l'exécuteur et `exercise_runner.read_target` passent par lui.
- **Où le sous-processus agit.** Le moteur refuse une cible dont l'abonnement n'est pas
  `EREGION_STRATUS_SUBSCRIPTION` (ou si la variable manque). Depuis STS1 (#1993, § 2, « État ») la
  cible *est* cet abonnement : le périmètre propre à Stratus est codé, aucune étiquette n'est plus
  lue, et un scénario qui nomme un autre abonnement est refusé.
- **Ni le synthétiseur ni le drill.** Le synthétiseur de campagne refuse le moteur `stratus`, même
  `implemented` ; `drill.eligible` aussi : une technique Stratus ne tourne que par
  `make orodruin-stratus`. Une entrée `planned` (la FIC depuis FIC1, § 5) n'y tourne pas non plus.
- **Ce que le sous-processus écrit, masqué (SRX1, #2148).** Stratus journalise sur sa sortie
  standard (son paquet `log` et celui de Go, tous deux mis sur `os.Stdout` par la CLI), une ligne
  par message précédée de l'heure (`2006/01/02 15:04:05`). Une détonation qui crée un secret l'y
  écrit : au premier run réel (21/12), le lien partageable du Bastion, son utilisateur et son mot de
  passe sont arrivés au terminal de l'opérateur. Une seule fonction les masque,
  `annatar/engines/stratus_output.py::mask_output` : la valeur de toute ligne dont la clé finit par
  `password`, `passwd`, `passphrase`, `secret`, `secretText` (SUR1), `token`, `api key`, `access key`, `private key`,
  `credential` (un mot à lui : `client_credential`, `Credentials`, jamais le nom d'un type du SDK
  comme `DefaultAzureCredential` ; une erreur Go en minuscules dont le mot `credential` précède
  juste son deux-points, `failed to create credential: <err>`, perd sa cause, le masque penchant du
  côté sûr, quand `could not create credential on <quoi>: <err>` la garde), `username`, `userPWD`
  (SUR1 ; jamais `PWD=` seul, le dossier courant du shell) ou `shareable link URL` (casse ignorée, suivie de `:`
  ou `=`) devient `[masked]`, et toute URL de lien partageable aussi, où qu'elle soit. Deux autres
  formes sont masquées (SUR1, #2155), celles des techniques d'annuaire : une option de ligne de
  commande dont le nom finit par une de ces clés, suivie d'une espace ou d'une tabulation puis de sa
  valeur (`--username <v>`, `--password <v>` de l'`az login` que `backdoor-application-sp` imprime ;
  `--federated-token "<v>"`, les guillemets gardés ; un `\` seul, qui continue la commande, n'est pas
  une valeur) ; et la valeur portée seule par une ligne après une clé qui finit sa ligne sans valeur
  (`token:` puis le jeton des techniques FIC) : la première ligne qui dit quelque chose — une ligne
  vide, ou qui ne porte que l'heure du journal, est sautée — est masquée si elle n'a qu'un mot, l'heure
  mise à part ; une ligne de plusieurs mots est gardée, et l'attente s'arrête là. Le reste est
  gardé à l'octet, dont la ligne du `warmup` qui nomme son groupe par son chemin ARM
  (`_warmup_group`). Une ligne finit à `\n`, `\r\n` ou un `\r` seul (SUR1, #2155) : chaque fin est
  gardée à sa place, aucun `\r` n'est remplacé. Le détonateur masque `stdout` et `stderr` avant
  d'écrire sa réponse dans la boîte du run, l'erreur d'une phase qui plante aussi : le secret ne
  quitte pas le bac à sable. Le pont masque encore, avant l'affichage (les trois dernières lignes,
  entières, chacune par `outside()`) et avant le détail d'une phase en échec, masqué avant d'être
  coupé à 600 caractères. Ce détail devient l'erreur que le moteur imprime, et une campagne la
  garde dans son manifeste (`entry.error`) ; ce manifeste est lui aussi publié vers Imladris, avec
  le rapport de chaque run (`eregion_core/exercise_channel.py`) : l'erreur y arrive masquée. Le même masque
  couvre ce qu'une VM cible répond à Run Command, avant que l'exécuteur en affiche les 200 derniers
  caractères (`annatar/executors/azure_vm.py`, `_run_shell`, SUR1), et la sortie d'un contrôle
  d'intégrité en échec, affichée entière (`verify_restore_integrity`, SUR1). **La limite** : un masque par
  motif ne voit pas un secret sans clé qu'il connaît ; un secret imprimé seul, sous une autre clé
  (`clientCredential=`, un mot en camelCase qui finit par `Credential`, laissé en clair comme les
  noms de types du SDK), ou avec une séquence de contrôle (une couleur ANSI) entre sa clé et son
  séparateur, passe.

### Le kill coupe l'identité Stratus seule (constat 2, N3)

`orodruin-kill` ne révoque aujourd'hui que les scopes du contrat et de la VM : il ne toucherait pas le rôle de l'identité Stratus sur l'abonnement dédié. Mais **Orodruin ne peut pas le révoquer lui-même** : sur l'abonnement dédié il n'a que `AUTHZ_READ_ONLY` (lecture), et le rôle fermé de Stratus n'a aucun `Authorization/*/write`. La révocation est donc un **geste de l'opérateur** (sous son `az login`), que `kill.py` outille :

- `kill.py` reçoit l'**oid de Stratus** et l'**abonnement dédié** (en arguments ou depuis une sortie Terraform), jamais en dur ;
- la **révocation** = l'opérateur supprime l'attribution de l'identité Stratus sur `EREGION_STRATUS_SUBSCRIPTION` ;
- la preuve **« rien à révoquer »** = la liste de l'opérateur `az role assignment list --all --assignee-object-id <oid de Stratus> --subscription <dédié>` (le patron M191 : **`--all`** pour attraper une attribution posée sur un groupe, **`--subscription`** pour viser le bon abonnement) ;
- des mutants.

---

## 2. La garde, l'abonnement du sous-processus, la fenêtre, la watch, le kill

### L'abonnement vient de la config, jamais du banc (constat 7)

`stratus_host.py:_env` passe tout `os.environ` au sous-processus, donc `AZURE_SUBSCRIPTION_ID` = le banc ; `_run_stratus` retombe aussi dessus (`engine.py`). (V31 : plus maintenant, une liste fermée de noms, § 1.) R2b doit :

- l'abonnement de Stratus vient **seulement** de `EREGION_STRATUS_SUBSCRIPTION` ;
- l'environnement du sous-processus **remplace** `AZURE_SUBSCRIPTION_ID` et `ARM_SUBSCRIPTION_ID` par l'abonnement dédié (noms exacts à mesurer ; un 403 attendu si on vise l'abonnement du banc) ;
- le repli sur l'abonnement du banc **disparaît**.

### La garde — zone `bench` réservée, posée par le scope (Jonathan, 06/11)

Le moteur Stratus a son propre `Scope`, borné à l'abonnement dédié (`EREGION_STRATUS_SUBSCRIPTION`), construit par lui seul — **jamais** le chemin VM, qui garde `Scope.for_bench()` et `rg-celebrimbor`. `Scope.check` autorise toute ressource de cet abonnement et refuse le reste. Les deux périmètres sont disjoints (abonnements différents).

**Zone : `bench`, réservée, posée par le scope Stratus lui-même — sans étiquette.** `ZONES`, `check_zone`, `Scope.for_bench()` et O0 restent **inchangés** (`inscription.py:77, 224-236`) — une zone étiquetable (une zone `stratus` lue d'un tag) rouvrirait `enrollment()`, ce qu'on ne veut pas. Le scope impose `bench` ; en plus, le scope Stratus **refuse explicitement `kind: fault`** (sans quoi `check_zone("bench")` accepterait une panne) : Stratus ne joue que des techniques, jamais une panne. Un champ **« périmètre » (`stratus-subscription`)** dans la fenêtre d'exercice et le rapport distingue les runs Stratus des autres.

**État (STS1, #1993, 16/12).** Le périmètre Stratus est codé : `StratusScope` (`eregion_core/inscription.py`), construit de `EREGION_STRATUS_SUBSCRIPTION` seul.

- Il refuse tout, avec la raison, quand la variable manque, n'est pas un GUID ou nomme un abonnement protégé (celui d'Orodruin, la liste `EREGION_PROTECTED_SUBSCRIPTIONS` : `protected_subscriptions`). Jamais de repli sur `AZURE_SUBSCRIPTION_ID`.
- Il accepte l'abonnement et toute ressource dessous, rien d'autre ; il impose la zone `bench` sans lire d'étiquette et refuse tout `kind` autre que `technique`. Il n'a pas de `sandbox` : il ne remplace jamais le `Scope` du banc.
- `_run_stratus` et son dry-run passent par lui. La lecture ARM des étiquettes du groupe, le refus de l'étiquette héritée `annatar-test` et la comparaison d'abonnements de V31 sont partis avec elle. Le chemin des VM, celui de l'annuaire (TEN2) et Gothmog gardent `Scope.for_bench()`.
- La cible du run est `/subscriptions/<id>` (minuscules) : dans le journal, la fenêtre et le rapport. Un scénario du plan de contrôle ne nomme plus de `resource_group` (refusé au run s'il en nomme un) ; un `subscription_id` qui n'est pas l'abonnement dédié est refusé. Le groupe est celui que crée le `warmup` de Stratus ; le rapport le dit (`stratus_group`) quand la sortie du `warmup` le nomme par son chemin ARM dans l'abonnement dédié, jamais deviné.
- Le champ s'appelle **`confinement`** (pour ne pas le confondre avec `perimeter`, la garde du banc dans `exercise.py`), valeur `stratus-subscription`, seule connue (`CONFINEMENTS`) ; il est dans la fenêtre et dans les métriques du rapport, absent de toute autre fenêtre. Une valeur inconnue lève à l'écriture ; `confinement_of` la lit `""`. Le champ est figé avec le reste de la fenêtre (SEC14).

### La fenêtre — une seule, avant le `warmup`, sur l'abonnement (constats 3, 4)

Ma v2 « affinait » la fenêtre au groupe une fois son nom connu : **c'est interdit** (SEC14, `eregion_core/exercise.py` ; `_fields` ne laisse changer que `end`, `closed_by`, `channel_created` — réécrire la cible refuse la fenêtre et compte le run comme réel). Correction :

- **une seule fenêtre**, ouverte **avant le `warmup`**, ciblant **l'abonnement dédié**, et rien d'autre. L'abonnement étant dédié, cette cible est **exacte**, pas « large ». Le **nom du groupe** créé va au **rapport** (pour l'indice de remise en état), **pas** dans la fenêtre.
- Une fenêtre qui **nomme un abonnement** est une **nouvelle primitive** côté lecteur (H-1) : aujourd'hui `_targets` compare des identifiants exacts. La watch doit tenir l'identifiant de l'abonnement dédié **de sa propre configuration sur Imladris**, **jamais** de la fenêtre, et **refuser** s'il vaut l'abonnement du banc — sinon une fenêtre nommant `/subscriptions/<banc>` étiquetterait tout le banc « exercice » pendant 2 h 15.

**État (STS1).** La fenêtre est écrite ainsi depuis STS1 ; le lecteur, inchangé (WSUB1 le fera), la croit mais n'en marque rien : une VM de l'abonnement n'est pas sa cible (égalité exacte), et l'abonnement n'est pas une VM — la lecture des étiquettes n'y trouve rien, le périmètre du banc le refuse. Chaque cycle y reste étiqueté réel (`tests/unit/test_exercise_guard.py::test_the_current_reader_marks_no_vm_on_a_stratus_window`).

**État (WSUB1, #2052, 16/12).** Le lecteur VM n'a pas changé (le test ci-dessus tient toujours) : la primitive nouvelle (H-1) est à part, `glorfindel/engine_exercise.py`, et ne lit que les lignes du plan de contrôle rangées sur aucune VM (AL3). L'abonnement dédié vient de la config de la watch (`EREGION_STRATUS_SUBSCRIPTION`, le même nom qu'orodruin.env), jamais de la fenêtre ; l'abonnement du banc (`AZURE_SUBSCRIPTION_ID` de la watch) ou un abonnement protégé est refusé (N8, la watch le dit). L'abonnement s'inscrit côté lecteur par `engine_exercise.Enrollment`, passé à `exercise.covering_runs` comme son `enrolled` : l'abonnement dédié seul est inscrit, en zone `bench` (N4 : `zone_allows` refuse une panne, et la borne des fenêtres enchaînées s'applique). Le détail : `docs/glorfindel.md`, « La fenêtre du moteur Stratus sur son abonnement dédié ».

**État (SRD1, #2090, 18/12).** Le run du moteur lit sa détection sur le canal retour, que CHN1 (#2077) signe pour lui seul, classée sous la cible de sa fenêtre (`/subscriptions/<id>`). Après le démontage et un premier rapport (détection `unknown`, la note dit que le run attend), le run attend, **dans le fil principal, la fenêtre encore ouverte** (`_run_stratus` la ferme après le cycle), comme un run atomique (`Engine._wait_and_emit_feedback`) : sa technique (le `mitre` du scénario, qui doit valoir le `ttp` de la règle qui tire), son abonnement sans casse, depuis T0, jusqu'au délai du scénario plus 120 s. **T0 est pris juste avant la détonation**, comme sur les chemins local et atomique : le délai ne compte pas le warmup (la création d'un Bastion dure plusieurs minutes), et une détection notée avant la détonation n'est jamais celle du run ; une écriture du warmup ingérée après la détonation n'est écartée que parce que la règle ne lit pas ses opérations (le `detected_at` comparé à T0 est l'heure où la watch note la détection, pas le `TimeGenerated` de la ligne Azure) ; un manqué seulement sous un battement qui couvre l'attente et connaît la fenêtre (`miss_unprovable`, SEC21b), et alors `detection_missed` part ; les refus du canal (SEC21) sont dits. Puis il réécrit son rapport (`detected` et sa latence, `missed` ou `unknown`, les refus) et le porte avec `publish_report` ; son `RunOutcome` dit ce que l'attente a lu ; son verdict (PASS/FAIL) ne dépend toujours que des phases du cycle. **Il n'attend jamais** (la note du rapport dit pourquoi, `annatar/runner/stratus_detection.py`) : sur le chemin de l'annuaire (le canal ne signe rien pour un run du tenant dédié), en essai à blanc, `--without-glorfindel`, sans détonation ou sans `attack_started` émis, ni après un démontage sale (cleanup autre que PASS, retour FAIL, ERROR ou INTERRUPTED, revert interrompu) : le banc se dit sale tout de suite. Un Ctrl-C pendant l'attente laisse le premier rapport (`unknown`) et ferme la fenêtre ; une autre exception de l'attente ou du rapport d'après ne fait jamais lever un run au cycle propre : `unknown`, la note dit que l'attente a échoué, par le seul type de l'exception, jamais son texte. **Un fil d'une demande** ouvre sa fenêtre pour son temps restant plus `WIRE_MARGIN_S` (DRL1) : une attente qui dépasse la fenêtre et sa grâce trouve le run absent des fenêtres du battement — `unknown`, jamais un manqué ; une détection vue pendant que la fenêtre vivait compte toujours. **Limite** : l'estimation d'un fil de technique (`TECHNIQUE_S`, `eregion_core/exercise_plan.py`, 10 min, qui sert au plafond d'une demande) sous-estime un fil Stratus qui attend sa détection (warmup, puis jusqu'au délai du scénario plus 120 s, puis le démontage) ; passé l'expiration de sa fenêtre et la grâce, ce fil reçoit `unknown`, jamais un manqué. Le premier run réel au banc (ID1, #281) mesurera le temps réel de cette attente.

### La watch étiquette sur le `SubscriptionId` (constat 5)

Aujourd'hui `RowAttribution` (`glorfindel/detection_rules.py`, sa méthode `attribute`, appelée par `RulePoller._route`) lit le `_ResourceId` d'une VM : hors des actifs découverts, une ligne de VM part `named=True, target=None` et `_route` la jette en silence ; une ligne sans VM (Bastion, groupe) part « non attribuée », `resource_id` vide, et `source_of` répond `unknown`. L'opération de `azure.execution.vm-run-command` — la technique principale — n'atteindrait jamais l'étiquetage. R2b doit, côté watch :

- nommer **`RowAttribution`, `_route` et `source_of`** comme points de changement ;
- poser l'étiquetage « exercice » sur le **`SubscriptionId`** de la ligne (quand il vaut l'abonnement dédié **tenu par la config d'Imladris** et qu'une fenêtre est ouverte), pas sur un `resourceId` de VM ;
- **(N7, recommandé) exiger aussi l'appelant Stratus** sur la ligne : l'étiquette « exercice » ne vaut que pour `SubscriptionId == <dédié>` **et** l'appelant = l'identité de Stratus — pas pour un tiers qui agirait dans l'abonnement ;
- **(N4)** la watch passe aussi par `is_enrolled` et `zone_allows` (`eregion_core/exercise.py`) : l'inscription et la zone `bench` de l'abonnement dédié viennent de la **config d'Imladris**, jamais `production` ;
- **(N8)** la watch **refuse** comme cible d'une fenêtre non seulement l'abonnement du banc, mais aussi celui de **Imladris** et celui de la **VM d'Orodruin** — tenus de sa config, jamais de la fenêtre ;
- lister les règles **AL1** qui vont tirer sur le `warmup`/`cleanup` : p. ex. `nsg-change-outside-glorfindel` sur le NSG que crée la technique (carte critique) ;
- dire quelles règles détectent Run Command et le lien Bastion par un autre appelant : elles existent depuis AL3 (`run-command-by-external-caller`, `bastion-shareable-link-created`, ci-dessous « État (AL3) »), et la seconde a détecté le run réel du 21/12 (#281). Reste à mesurer au banc la détection de Run Command quand le moteur la joue (ID1). Les lignes `AzureActivity` de l'abonnement dédié sont des **données contrôlées** par qui agit dedans ; AL1 décide **sans modèle**, à garder ainsi.

**État (AL3, #867, 17/11).** Deux points sont faits côté watch, l'étiquetage « exercice » non :

- `_route` ne jette plus en silence une ligne du plan de contrôle dont la VM n'est pas dans la découverte : la carte va sur son **groupe**, non attribuée, son `_ResourceId` tel que lu, sans action (`docs/glorfindel.md`, « Attribution ») ; une VM que la découverte connaît et que la règle ne surveille pas (exclue) reste ignorée.
- deux règles de base détectent désormais Run Command par un autre appelant que Glorfindel (`run-command-by-external-caller`, T1651) et le lien partageable de Bastion (`bastion-shareable-link-created`, T1133), toutes opérations, refusées comprises ; une coupure des sessions de Glorfindel n'en fait aucune carte.

Reste à R2b : l'étiquetage sur le `SubscriptionId` et l'appelant de Stratus (N7), `source_of`, `is_enrolled` et `zone_allows` (N4), les refus de N8, et la liste des règles AL1 qui tireront sur le `warmup`/`cleanup`. La preuve au banc reste ID1 (#281).

**État (WSUB1, #2052, 16/12).** Fait côté watch, sans changer aucune règle :

- **L'étiquetage** (`glorfindel/engine_exercise.py`, `_window_source` dans `glorfindel/agent.py`) : une ligne du plan de contrôle rangée sur aucune VM est « exercice » seulement si son abonnement (le préfixe de `_ResourceId` ou `ResourceId`, et `SubscriptionId` s'il est projeté, tous d'accord, en minuscules ; les règles AL1 ne projettent pas `SubscriptionId`) est l'abonnement dédié tenu par la config ; si une fenêtre croyable, de confinement `stratus-subscription`, de genre `technique`, vise exactement `/subscriptions/<id>` à l'heure de la ligne ; si le lecteur la retient (N4, ci-dessus) ; et si le moteur a fait l'opération (N7). Sinon la ligne reste réelle et la carte dit pourquoi (la marque `not_stratus_exercise`, `who.window.why`). `RowAttribution`, `_route` et `card_rows.source_of` ne lisent aucune fenêtre : `_cycle_source` reste la seule source, que lisent la mémoire, la carte, le disjoncteur, le budget et la file.
- **N7, voie choisie** : l'object id du principal du moteur (`EREGION_STRATUS_OBJECT_ID`) **et** son application (`EREGION_STRATUS_CLIENT_ID`), tous deux tenus par la config, sa ligne dans `INJECTORS` (`glorfindel/injector_identity.py`) ; la ligne du journal doit porter l'un d'eux, l'object id lu d'abord. Pourquoi : on ne sait pas lequel la ligne porte (à mesurer), et lire l'object id d'abord fait qu'un autre principal qui passerait par l'application du moteur n'est jamais pris pour lui — **quand la ligne porte l'object id de l'appelant**. **La limite** (WSUB1b, #2056) : si une ligne ne porte que l'appid (une règle du client qui ne projette que `CallerAppId`, ni `CallerObjectId` ni `Claims`), toute identité de l'application, jeton délégué compris, passe pour le moteur ; les règles livrées projettent `Claims`, le cas ne se présente donc pas avec elles. Le dommage reste borné : une opération dans l'abonnement dédié vide, sur sa cible exacte, pendant une fenêtre `stratus-subscription` croyable. Le repli par appid se retire après la mesure ID1 (#281) si les lignes du moteur portent l'object id.
- **N8** : `AZURE_SUBSCRIPTION_ID` de la watch et `EREGION_PROTECTED_SUBSCRIPTIONS` (le porteur qu'orodruin.env a déjà : Imladris et la VM d'Orodruin, quand ils diffèrent du banc) ; l'abonnement dédié égal à l'un d'eux refuse la config entière (rien n'est marqué), dit une fois au journal ; `host_env.py --check` le refuse avant `make imladris-push`.
- **Les règles AL1 qui tireront** sur les gestes du moteur dans son abonnement, d'après son rôle fermé : `run-command-by-external-caller` et `bastion-shareable-link-created` ; `nsg-change-outside-glorfindel`, `role-assignment-write`, `snapshot-by-unexpected-caller` et `restorepoint-by-unexpected-caller` visent des opérations que le rôle refuse (elles ne tireraient que sur une tentative refusée, si la règle la lit) ; `run-command-by-glorfindel-outside-isolation` ne vise que Glorfindel. Inchangées : AL1 décide sans modèle.

Reste : la preuve au banc (ID1, #281, ci-dessous) et le geste sur Imladris (`docs/operations.md`, « Le moteur Stratus et son abonnement dédié (WSUB1) »).

### Le kill — révoquer, puis vider l'abonnement (constats 2, 9)

`orodruin-kill` révoque l'identité **d'Orodruin** (banc, VM) et ferme les fenêtres ; le rôle de l'identité **Stratus** sur l'abonnement dédié est révoqué par l'**opérateur** (§ 1, le kill — Orodruin n'y a que la lecture). Le nettoyage de l'abonnement dédié **ne peut pas** non plus passer par `stratus cleanup --all` depuis le poste de l'opérateur : l'état Terraform de Stratus vit dans le `HOME` d'Orodruin, que le kill vient de désallouer — il n'y a plus d'état. Le bon geste, rendu possible par l'abonnement dédié : **vider l'abonnement** — `az group list --subscription <dédié>` puis `az group delete` de chaque groupe **hors de la liste des groupes qu'Azure crée lui-même** (§ 4), sous le `az login` de l'opérateur, et vérifier qu'il est vide.

---

## 3. Le journal d'activité, le paramètre de diagnostic, sa fraîcheur (constat 10)

Pour que la watch voie les techniques **sans droit sur l'abonnement dédié** : un **paramètre de diagnostic** sur l'abonnement dédié route sa catégorie `Administrative` d'`AzureActivity` vers le **Log Analytics workspace du banc** (celui qu'Imladris lit déjà en `Log Analytics Reader`, `infra/glorfindel-host/main.tf:208-210`). Le pont est à sens unique ; Imladris n'a aucun droit sur l'abonnement dédié.

Mais **ce workspace est jetable** (il part avec `celebrimbor-down`) : le paramètre pointerait alors sur un workspace détruit et la watch serait **aveugle sans le savoir**. R2b doit donc :

- une **preuve de fraîcheur par run** : l'**événement de création** du `warmup` doit être **vu dans `AzureActivity`** ; sinon le rapport le dit (détection non mesurée, canal muet) ;
- une ligne d'`orodruin-check` qui **lit le paramètre de diagnostic** (présent, pointant un workspace vivant) comme une garantie.

L'ingestion d'`AzureActivity` est **gratuite** (pas « marginale »).

---

## 4. Les majeurs

- **Gabarit de nom et adresse Terraform par technique, au catalogue.** `<resource_prefix>-rg-<correlation.short>` et l'adresse `azurerm_resource_group.lab_environment` **diffèrent par technique** ; le préfixe **n'est pas configurable** côté Stratus. Chaque entrée `engine: stratus` déclare son `resource_prefix` et l'adresse Terraform ; l'adaptateur lit l'état à cette adresse pour relever le groupe (→ rapport, indice de remise en état). La garde n'en dépend pas (périmètre d'abonnement).
- **`HOME` propre au run, avec le Terraform stagé lié et revérifié.** Un répertoire de travail neuf par run (état Stratus indépendant), **recevant** le binaire Terraform stagé (copie ou lien) **avec revérification de son empreinte** comme pour le binaire Stratus (R2a). Le cache de plugins reste stagé et partagé (hors-ligne).
- **`COLD` avant `warmup`, et après `cleanup` (constat 8).** « Appartenir = inscription » suppose « rien d'autre ne vit dans l'abonnement » — **une hypothèse à mesurer**, pas un acquis : à l'armement, à COLD **avant chaque `warmup`**, et **après le `cleanup`** (sonde absente de la v2). Avec une **liste fermée des groupes qu'Azure crée lui-même** (`NetworkWatcherRG` naît avec un VNet ; Defender / `DeployIfNotExists` peuvent créer `DefaultResourceGroup-*`). Un groupe de plus de `MAX_RUN_S` **sans fenêtre vivante** est un orphelin : **`createdTime` suffit** (pas d'étiquette d'expiration). **Un seul run Stratus à la fois** dans l'abonnement dédié (COLD l'implique).
- **Le lien Bastion masqué (constat 12).** Le secret imprimé par `create-bastion-shareable-link` est un **lien partageable de Bastion** — un accès porteur. Le masquage couvre l'affichage de `stdout` et l'erreur d'une phase en échec (`StratusExecutor.run_phase`, `annatar/executors/stratus_host.py`), la réponse du détonateur (`serve`, `annatar/executors/stratus_detonator.py`) **et** le rapport. Ces endroits sont nommés dès la conception. **Fait le 21/12 (SRX1, #2148)**, après le premier run réel : la réponse du détonateur, l'affichage du pont et le détail d'erreur passent par un même masque (§ 1, « Ce que le sous-processus écrit, masqué »).
- **Le timeout du `warmup` (constat 13).** Le `warmup` du Bastion (VNet + VM) frôle souvent `PHASE_TIMEOUT_S = 900` ; un timeout tue `stratus` et peut laisser tourner `terraform` et un verrou d'état. À mesurer par technique ; relever le plafond pour ces techniques si besoin.

---

## 5. La technique FIC sort du périmètre de R2b

`azure.persistence.backdoor-managed-identity-fic` **ne touche aucune application** (ma sonde de R2a était fausse) : elle demande des écritures d'annuaire privilégiées et des attributions de rôles, que le contrat refuse à raison. Elle est **hors R2b**.

**État (FIC1, #2084, décision de Jonathan du 18/12 : « Repasser en planned »).** V31 l'avait passée à `implemented` le 11/12, comme toutes les entrées Stratus ; elle **redevient `planned`**. Le rôle fermé (`stratus_closed`) ne porte que les actions mesurées pour le lien Bastion et la commande sur VM : aucune action `Microsoft.ManagedIdentity`, `Microsoft.Storage` ni `Microsoft.Authorization`, alors que son warmup (v2.39.0) crée une identité managée, un compte de stockage et une attribution de rôle, et attribue Directory Readers au tenant. Lu dans le code, pas mesuré. Sa **`graph_probe` est retirée** du catalogue. La garde de statut de V31 (`_not_ready`, au `resolve`) refuse son run avant le binaire, l'armement, l'exécuteur et tout appel au cloud : `annatar run` comme le détonateur de `make orodruin-stratus` (`test_the_shipped_fic_scenario_is_refused_by_its_status_before_any_cloud_call`). Aucun droit Graph d'écriture n'entre dans R2b ; les techniques Entra reviendront dans un lot dédié.

---

## 6. Les gestes de Jonathan — en Terraform (constat 11)

Tous **manuels** (une session n'applique jamais) ; le plan montré avant. **En Terraform plutôt qu'`az`** (plan, réversibilité, trace — convention du dépôt) : le rôle personnalisé + son attribution et le paramètre de diagnostic dans `infra/orodruin` (variable vide par défaut) ; le budget via le module `activity_log` avec un **alias de fournisseur** sur l'abonnement dédié. Valeurs réelles jamais dans le dépôt (variables).

1. **L'abonnement de test dédié**, vide, **dans le tenant d'Orodruin**. Vérif : `az account show --subscription <id>` répond, `az resource list --subscription <id>` est vide. Enregistrer **d'avance** les fournisseurs de ressources qu'un rôle étroit ne laissera pas s'enregistrer (azurerm en enregistre beaucoup à l'`init`).
2. **Le rôle personnalisé fermé + son attribution** (jamais Contributor), au scope `/subscriptions/<id>` :
   - `Actions` = la liste minimale mesurée par technique, **plus** `Microsoft.Insights/diagnosticSettings/read` et `…/resourceGroups/read` (lectures du contrat, (b)) ; **`NotActions`** = `Microsoft.Insights/diagnosticSettings/write`+`/delete`, `Microsoft.Consumption/*`, `Microsoft.CostManagement/*`, les credentials fédérés ; **aucune action `Microsoft.Authorization`** ;
   - attribution avec `--assignee-object-id <oid> --assignee-principal-type ServicePrincipal` ;
   - **Vérif (le piège M191, N2)** : `az role assignment list --all --assignee-object-id <oid> --subscription <id>` (comme `kill.py:124-127`) — **`--all`** pour attraper une attribution posée sur un **groupe** (sans lui, elle échappe), **`--subscription`** pour viser chaque abonnement ; répéter sur le banc et la VM pour prouver l'absence. Puis `orodruin-check` s'arme.
3. **Une Azure Policy** sur l'abonnement dédié (le vrai plafond) : types, SKU et régions autorisés, **adresses IP publiques refusées sauf celle du Bastion**.
4. **Le paramètre de diagnostic** (abonnement dédié → workspace du banc), en Terraform. **Premier test** : avec un groupe vide **créé puis supprimé par Jonathan**, avant tout run Stratus — vérifier que l'événement arrive dans `AzureActivity`.
5. **Le budget** via Terraform (`azurerm_consumption_budget_subscription` + un groupe d'action, éprouvé par `az monitor action-group test-notifications`) ; dire qu'il est évalué avec **8–24 h de retard** (ce n'est pas un plafond temps réel).

Ces gestes iront dans `docs/operations.md` au code (avec la date), pas dans cette doc.

---

## Ce que R2b ne fait pas

- **Le run réel au banc** et la mesure de détection (`azure_activity`, AL1) : **ID1 (#281)** ; la lecture de cette détection par le run, sur le canal retour, est faite depuis SRD1 (#2090, § 2, « La fenêtre »). Le premier a eu lieu le 21/12 pour le lien Bastion, détecté en 461 s : l'entrée est `proven` (SPV1, #2147, § 1).
- **Appliquer** le rôle / la policy / le diag setting / le budget : gestes de Jonathan, jamais une session.
- Les techniques **Entra** (dont la FIC) : hors périmètre de R2b, `planned` alors (V31, décision du 11/12 : toutes les entrées Stratus passent `implemented`, `proven` seulement avec une preuve datée au banc, le lien Bastion depuis le 21/12, SPV1 ; la FIC redevient `planned` le 18/12, FIC1, § 5).
- Les règles AL1 pour Run Command et le lien Bastion sont écrites depuis AL3 (#867, § 2, « État (AL3) ») : `run-command-by-external-caller` (T1651) et `bastion-shareable-link-created` (T1133) ; la seconde a détecté le run du 21/12. La détection de Run Command par le moteur reste à mesurer au banc (ID1).

## À mesurer au banc avant le code

- Les actions minimales de chaque phase, par technique (`vm-run-command`, `create-bastion-shareable-link`), pour un rôle fermé ; puis le refus effectif sur les paramètres de diagnostic et les budgets.
- Les variables d'abonnement que lisent Stratus et azurerm, et le 403 attendu si on vise le banc.
- (B) depuis le bac à sable, une demande de jeton pour l'identité d'Orodruin doit **échouer**.
- Les groupes qu'Azure crée de lui-même dans l'abonnement dédié (Network Watcher, Defender), avant et **après `cleanup`**.
- `createdTime` d'un groupe, la **latence** de l'événement de création dans `AzureActivity`, et les champs vus par la watch (`SubscriptionId`, `_ResourceId`, l'appelant).
- La durée du `warmup` de chaque technique face à `PHASE_TIMEOUT_S`.
- La sortie Internet d'une VM d'un VNet neuf (depuis le 30/09/2025, pas d'accès sortant par défaut — à confirmer).
- La forme exacte des commandes/ressources Terraform du paramètre de diagnostic et du budget.
- **WSUB1 (N7)** : ce que porte la ligne `AzureActivity` d'une opération du moteur — l'object id de son principal (`Claims` ou ses colonnes projetées), son application, ou les deux ; la watch accepte l'un ou l'autre de sa config, l'object id d'abord. Sur une carte du run : `who.known` = `injector`, la phrase « Stratus engine (dedicated-subscription injector, <id>) », la source `exercise` ; puis une opération d'un autre principal dans la fenêtre, lue `real` avec `not_stratus_exercise`.
- **WSUB1** : que la ligne de l'abonnement dédié devient bien une carte non attribuée (AL3), et à quelle heure (`TimeGenerated` contre la fin de la fenêtre et sa grâce de 15 min) ; quelles règles AL1 tirent vraiment sur le `warmup` et le `cleanup`.

## Décisions de Jonathan (06/11, tranchées)

1. **Identité : B** (§ 1) — une identité dédiée à Stratus, dans un bac à sable sans l'IMDS d'Orodruin ; rôle fermé sur le seul abonnement dédié ; `orodruin-check` lit cette seconde identité ; le kill la coupe seule ; le contrat de l'identité d'Orodruin reste inchangé.
2. **Zone : `bench` réservée** (§ 2) — posée par le scope Stratus, sans étiquette, `kind: fault` refusé dans ce scope ; `ZONES`/`check_zone`/`Scope.for_bench()`/O0 inchangés ; un champ « périmètre » (`stratus-subscription`) dans la fenêtre et le rapport.

---

## Les mesures avant R2c (sur l'abonnement dédié permanent)

_Protocole — 2026-11-06, v3 (R2b/#608). **On mesure directement sur l'abonnement dédié permanent**, pas sur un jetable : les deux seraient vides et hors du banc, donc le jetable n'ajoute aucune sûreté dès lors que le rôle large de mesure est retiré avant la pose du rôle fermé et qu'Orodruin ne s'arme qu'après le rôle fermé + une sonde COLD. **La session Annatar guide Jonathan ; une session ne lance jamais une technique, un `apply`, ni `az login`.**_

### Préambule

- **Aucun identifiant réel dans le dépôt.** Tout est en variables, écrites une fois par Jonathan dans un fichier **hors dépôt** (`${MEAS}`), jamais recopié de l'écran : `${STRATUS_SUB}` (abonnement dédié), `${BENCH_SUB}`, `${BENCH_WORKSPACE_GUID}` (le GUID du workspace, pas son resource id), `${STRATUS_APPID}` / `${STRATUS_OID}`, `${ORODRUIN_OID}`, `${TENANT}`. Sortie **sourçable** : `export MEAS=~/r2b-mesures.env` ; chaque relevé par `echo "VAR=$(…)" >> ${MEAS}`, **clé = un identifiant shell valide** (p. ex. `${ns//./_}` pour `Microsoft.Compute` → `Microsoft_Compute`).
- **Stratus tourne sous l'identité Stratus SEULE, jamais sous le `az login` de Jonathan** (sinon il agit comme lui, et un warmup « contre le banc » réussirait). Pour chaque `stratus` : un **shell propre** (hors d'un répertoire chargé par direnv), `export AZURE_CONFIG_DIR=~/r2b-az-stratus` (cache de connexion à part), **[J]** `az login --service-principal -u ${STRATUS_APPID} --tenant ${TENANT}` **sans `-p <secret>`** (secret par `--password @fichier` ou certificat ; jamais en clair sur la ligne). `AZURE_SUBSCRIPTION_ID`/`ARM_SUBSCRIPTION_ID` **explicites**, et le **repli azurerm** `ARM_CLIENT_ID`/`ARM_CLIENT_SECRET`/`ARM_TENANT_ID` écrit (azurerm lit `ARM_*`, le SDK Go de Stratus lit `AZURE_*`). Vérif du shell propre : `env | cut -d= -f1 | grep -E '^(AZURE|ARM)_'` ne montre que les variables voulues.
- **Gestes de Jonathan [J]** : tout `az login`, toute création/suppression d'attribution de rôle, tout `terraform apply`/`make … YES=1`, **toute technique lancée** (`stratus warmup|detonate|revert|cleanup`), **toute tentative d'écriture** (M1b), et toute lecture sous **son** login (p. ex. sur le banc). Plan montré avant tout `apply`.
- **L'identité Stratus existe dès l'Étape 0**, avec un secret à **expiration courte** (`az ad app credential reset --id ${STRATUS_APPID} --end-date … ` sans `--append`, relevé par `credential list`) : il **borne l'usage du rôle large par ce secret** (un jeton vit encore ~1 h, et G2 posera un autre credential), **pas l'attribution** — l'attribution se retire explicitement (fin d'Étape 1). **Toute reprise commence par relever `az role assignment list --all --assignee-object-id ${STRATUS_OID} --subscription ${STRATUS_SUB} --query 'length(@)'`** avant de continuer.

### Étape 0 — bâtir l'abonnement vide + l'identité Stratus

1. **[J] G1** — l'abonnement dédié vide, dans `${TENANT}` ; enregistrer les fournisseurs en **boucle** (un `--namespace`), clé sourçable : `for ns in Microsoft.Compute Microsoft.Network Microsoft.Insights; do az provider register -n ${ns} --subscription ${STRATUS_SUB} --wait; echo "PROV_${ns//./_}=$(az provider show -n ${ns} --subscription ${STRATUS_SUB} --query registrationState -o tsv)" >> ${MEAS}; done` (+ `Microsoft.Consumption` si M1 le montre nécessaire). `az resource list --subscription ${STRATUS_SUB}` vide. L'action `*/register/action` reste **hors** du rôle fermé (les fournisseurs sont enregistrés ici, une fois).
2. **[J] L'identité Stratus** (service principal), secret à **expiration courte** via `az ad app credential reset --id ${STRATUS_APPID} --end-date $(date -u -d '+2 days' +%Y-%m-%dT%H:%MZ)`. Relever `${STRATUS_APPID}`/`${STRATUS_OID}`.
3. **[J] G5** — l'Azure Policy, **plafond de coût dès la mesure** : types, SKU de VM, régions autorisés ; **refuser une IP publique sur une carte réseau** quand **au moins une** de ses `ipConfigurations` en porte une (`not { … notLike "*" }`, pas le `[*]…exists` naïf qu'une NIC mixte contournerait) ; **inclure dans les types autorisés `Microsoft.Network/bastionHosts` et `Microsoft.Network/publicIPAddresses`** (le Bastion et son IP publique, pour le lien partageable — ce n'est pas un SKU de VM). La Policy ne borne pas le *nombre* — c'est le budget + la revue. Terraform, plan montré.
4. **[J] G6** — paramètre de diagnostic `${STRATUS_SUB}` → workspace du banc (catégorie `Administrative`), Terraform. Le workspace doit **vivre pendant toute la mesure** (il part avec `celebrimbor-down`).
5. **[J] G7** — budget + **groupe d'action hors de l'abonnement dédié** (sinon COLD, « vider l'abonnement » et le rôle fermé le toucheraient ; à défaut, dans l'abonnement en liste fermée avec `Microsoft.Insights/actionGroups/write`+`/delete` en `NotActions`). Éprouver : `az monitor action-group test-notifications create …`.

### Étape 1 — mesures sous le rôle large (un seul point de retrait, à la fin)

**[J]** Attribuer à l'identité Stratus `Contributor` sur `${STRATUS_SUB}`. **Avant M2** [J, sous le login de Jonathan] : `echo "STRATUS_ON_BENCH=$(az role assignment list --all --assignee-object-id ${STRATUS_OID} --subscription ${BENCH_SUB} --query 'length(@)')" >> ${MEAS}` (attendu : `0`).

- **M10 — le diag route (d'abord).** Créer puis supprimer un groupe vide **[J]** ; confirmer son événement dans le workspace du banc : `az monitor log-analytics query -w ${BENCH_WORKSPACE_GUID} --analytics-query "AzureActivity | where SubscriptionId == '${STRATUS_SUB}' | take 5"` (le `-w` attend le **GUID**, workspace vivant). Réussite : l'événement arrive ; la notification budget au test est arrivée. On le fait **en tête** : sans le diag, M1/M7 ne verraient rien.
- **M1 — actions minimales par technique.** `T0=$(date -u +%Y-%m-%dT%H:%M:%SZ)` relevé avant chaque run ; **[J]** le cycle complet par technique (`vm-run-command`, `create-bastion-shareable-link`) sous l'identité Stratus ; **attendre ~15 min** (retard du journal) ; puis : `echo "OPS_VMRC=$(az monitor activity-log list --subscription ${STRATUS_SUB} --start-time ${T0} --max-events 1000 --query "[?caller=='${STRATUS_APPID}' || caller=='${STRATUS_OID}'].authorization.action" -o tsv | sort -u | tr '\n' ',')" >> ${MEAS}` (le `caller` peut être l'appid **ou** l'oid ; idem par technique). Réussite : liste **non vide** contenant `Microsoft.Resources/subscriptions/resourceGroups/write`. Les **lectures** du rôle fermé (`…/read` par type écrit) sont ajoutées à la main, **éprouvées en Étape 2**.
- **M2 — d'où vient l'abonnement.** Sous l'identité Stratus seule, quatre cas, chaque code relevé **sans présumer l'issue** : (a) `AZURE=${STRATUS_SUB}`+`ARM=${STRATUS_SUB}` ; (b) croisé `ARM=${BENCH_SUB}` ; (c) croisé inverse `AZURE=${BENCH_SUB}`+`ARM=${STRATUS_SUB}` ; (d) **aucune** variable. On relève le succès/échec et le message de chacun (attendu : (a) succès ; (b)/(c) échec sur le banc, l'identité Stratus n'y a rien ; (d) Stratus/azurerm sans abonnement). **[J]** (warmup lancé).
- **M6 — groupes qu'Azure crée de lui-même.** `RG_COLD_0` **avant** tout warmup, `RG_COLD_1` **après** un warmup, `RG_COLD_2` **après** cleanup : `echo "RG_COLD_0=$(az group list --subscription ${STRATUS_SUB} --query '[].name' -o tsv | tr '\n' ',')" >> ${MEAS}` (puis _1, _2). **Network Watcher naît de façon asynchrone** (délai possible) ; `DefaultResourceGroup-*` vient de Defender. COLD les exclura.
- **M7 — fraîcheur + champs de la watch.** **[J]** un warmup. `az group show` **n'expose pas `createdTime`** → la fraîcheur se lit sur **l'événement de création** du journal : son horodatage, la **latence** depuis `T0` (direct et via le workspace), et `SubscriptionId`, `_ResourceId`, l'appelant. Réussite : l'événement apparaît ; latence chiffrée ; l'étiquetage « exercice » tient sur `SubscriptionId` + appelant.
- **M8 — durée du warmup.** **[J]** `SECONDS=0; stratus warmup <technique>; echo "WARMUP_S_<technique>=${SECONDS}" >> ${MEAS}`. Réussite : si > ~900 s (Bastion), relever `PHASE_TIMEOUT_S` pour cette technique.
- **M9 — sortie Internet d'une VM d'un VNet neuf.** **[J]** dans une VM d'un warmup, via Run Command, tenter une sortie hors Azure ; relever succès/échec. Réussite : **pas de sortie** par défaut (depuis le 30/09/2025 ; sinon, mesure côté Policy).
- **Fin d'Étape 1 — retrait du rôle large (le seul point).** **[J]** retirer l'attribution ; **preuve** `echo "STRATUS_ANY_ON_SUB=$(az role assignment list --all --assignee-object-id ${STRATUS_OID} --subscription ${STRATUS_SUB} --query 'length(@)')" >> ${MEAS}` (attendu : **`0`** — aucune attribution, pas seulement « pas de Contributor »).

### Étape 2 — le rôle fermé, puis la fédération et les refus

- **Reprise de la preuve** : `length(@)` sur `${STRATUS_SUB}` = **`0`** (fin d'Étape 1), **relevé de nouveau juste avant G2**.
- **[J] G2** — la fédération (workload identity) : le bac à sable reçoit l'**assertion d'audience `api://AzureADTokenExchange`** et fait l'échange lui-même (ce n'est **pas** « il ne reçoit que le jeton de Stratus »). Aucun rôle encore posé.
- **[J] G3** — le **rôle personnalisé fermé** : `Actions` = la liste de M1 **plus** `Microsoft.Insights/diagnosticSettings/read` et `…/resourceGroups/read` ; `NotActions` = `diagnosticSettings/write`+`/delete`, `Consumption/*`, `CostManagement/*`, les credentials fédérés (et `actionGroups/write`+`/delete` si le groupe d'action est dans l'abonnement) ; **aucune action `Microsoft.Authorization`**. Attribué à `${STRATUS_OID}`, portée `/subscriptions/${STRATUS_SUB}`.
- **[J] G4** — `AUTHZ_READ_ONLY` à `${ORODRUIN_OID}` sur `${STRATUS_SUB}` seulement, **rôle personnalisé en Terraform** (`roleAssignments/read`, `roleDefinitions/read` ; Reader casserait le contrat, `orodruin.py:322`).
- Resserrer **[J] G5** : la Policy refuse l'IP publique **sauf** celle du Bastion.
- **Le cycle complet sous le rôle fermé.** **[J]** un cycle `warmup→detonate→revert→cleanup` par technique **sous le rôle fermé** : il doit **réussir** (sinon une lecture/écriture manque à `Actions`, à compléter). Puis `RG_COLD_3` (après ce cleanup) pour confirmer que le rôle fermé nettoie aussi bien.
- **M3 — à qui l'identité d'Orodruin fait-elle confiance.** L'identité d'Orodruin est une **identité managée SystemAssigned, sans objet application** ; le FIC vit sur **l'application qui fait confiance** (sujet = l'oid d'Orodruin). On cherche donc, **dans tout le tenant**, les applications dont un FIC a pour sujet `${ORODRUIN_OID}` : filtre Graph `federatedIdentityCredentials/any(f:f/subject eq '${ORODRUIN_OID}')` (à confirmer), sinon boucle `az ad app list --all` + `az ad app federated-credential list`. Relever le **nombre** ; **attendu : la seule application Stratus** (`ORODRUIN_TRUSTED_BY=1`).
- **M4 — échec du jeton d'Orodruin depuis le bac à sable.** **[J]**, depuis le bac à sable, **jamais `az login`** ; viser l'IMDS avec l'en-tête requis et **ne relever que le code HTTP** : `echo "ORODRUIN_TOKEN_HTTP=$(curl -s -o /dev/null -w '%{http_code}' --max-time 5 -H 'Metadata: true' 'http://169.254.169.254/metadata/identity/oauth2/token?api-version=2018-02-01&resource=https://management.azure.com/')" >> ${MEAS}`. **Attendu nommé d'avance : `000`** (IMDS injoignable) **ou** le refus du proxy ; **tout `2xx` ou `400` = échec de la mesure** (400 signifie qu'IMDS a répondu, donc joignable). Témoin : ARM joignable **et** Stratus s'authentifie (le bac à sable marche). Essais de lecture, code seul : `for f in <orodruin.env> <secret du canal> <HOME d'Orodruin>; do echo "READ_$(basename ${f})=$(test -r ${f}; echo $?)" >> ${MEAS}; done` (attendu : non lisibles).
- **M1b — le rôle fermé refuse.** **[J]**, **après G3**, sur un **second** paramètre de diagnostic et un budget nommés `r2b-probe` (jamais les vrais) : une écriture/suppression → **refusée** ; relever **seul le code de retour**.
- **M5 — une liste vide ≠ une absence de droit.** La lecture des attributions de Stratus par `AUTHZ_READ_ONLY` d'Orodruin se fait **par `orodruin-check` lui-même** (s'authentifier comme Orodruin est réservé), ou **[J]**. Témoin : là où Orodruin a `AUTHZ_READ_ONLY`, la lecture **réussit** (liste) ; là où il ne l'a pas, elle rend une **erreur**, jamais une liste vide. **Note contrat** : sans `roleAssignments/read`, une liste **partielle** peut revenir — donc le contrat tient tout abonnement **non prouvé** pour `identity_unprovable`, jamais « rien = sûr ».

### Étapes 3 à 5

- **(3) sonde COLD + `orodruin-check`** : l'abonnement est vide (hors la liste M6), le rôle fermé et `AUTHZ_READ_ONLY` sont en place → `orodruin-check` s'arme pour Stratus. **Invariant R2c (mutant)** : `orodruin-check` reste **passif** tant que l'identité Stratus tient autre chose que le rôle fermé.
- **(4) R2c** : le code hermétique, avec les valeurs mesurées (mutants **M4440–M4469**) ; sa PR corrige la doc (C1–C6).
- **(5) ID1 (#281)** : le run réel au banc et la mesure de détection (AL1).

---

## Le code hermétique de R2c (Étape 4)

_Rédigé après l'Étape 2 (G2/G3/G4 posés et **prouvés au réel le 19/11** : témoin fédéré XCH=200 / ARM dédié=200 / ARM banc=403, IMDS bac à sable 000 ; cycle Bastion sous le rôle fermé rc=0 ; `orodruin-check` « armed » en non-régression). Découpage, identification du rôle fermé (**allow-list**) et valeurs mesurées **tranchés avec Jonathan le 19/11**. Mutants **M4440–M4469** : M4440–M4447 le kill (pièce 1), M4448–M4460 R2BGc (le Terraform), M4461–M4469 le code ci-dessous. Les pièces 2 et 4 ne touchent pas `infra/orodruin/` ; seule la pièce 3 y vit._

### Pièce 2 — le contrat s'arme POUR Stratus (`eregion_core/orodruin.py`)

Un **garant « stratus »** s'ajoute aux quatre lecteurs de `check()` (`identity`, `graph`, `network`, `cap`), **actif seulement quand `EREGION_STRATUS_SUBSCRIPTION` est posé** — sinon le contrat d'Orodruin reste tel quel (non-régression mesurée le 19/11). Il lit **par jeton** (§ 1, N1) :

- **(a)** les attributions de **Stratus** sur l'abonnement dédié, avec le **jeton d'Orodruin** (`AUTHZ_READ_ONLY`, son seul droit là-bas) : chaque action que Stratus tient doit appartenir à l'**allow-list du rôle fermé** (les actions mesurées en M1 + `diagnosticSettings/read` + `resourceGroups/read`), **aucune hors-liste, aucune `Microsoft.Authorization`, aucun joker** — le patron SEC11 déjà en place pour le banc (`allowed_at`). **Le rôle fermé s'identifie par l'allow-list des actions**, jamais par un id de définition en dur (Jonathan, 19/11) ; un test tient l'allow-list du contrat **égale** aux `Actions` du rôle de `infra/orodruin/stratus_guardrails.tf` (R2BGc), contre la dérive.
- **(b)** le **paramètre de diagnostic** (présent, pointant un workspace **vivant**) et les **groupes (COLD)**, avec le **jeton de Stratus**, par le processus d'Orodruin **hors du bac à sable** (sens voulu).
- **l'absence ailleurs** (banc, VM) avec le jeton d'Orodruin, filtré `assignedTo('<oid de Stratus>')`.

Il reste **passif** si : l'identité Stratus **tient autre chose que le rôle fermé** (l'**invariant R2c**, et son mutant) ; `EREGION_STRATUS_SUBSCRIPTION` vaut l'abonnement du **banc, de la VM, d'Imladris ou de la VM d'Orodruin** (sinon le bloquant v1 revient) ; une lecture rend une **liste vide ou partielle** là où `roleAssignments/read` n'est pas prouvé → `identity_unprovable` (M5, tout abonnement non prouvé compris) ; le sous n'est pas **COLD** (un groupe hors la liste ci-dessous) ou le diag est **absent/mort**.

**Valeurs mesurées** (constantes, tenues par des mutants) : la liste fermée des **groupes qu'Azure crée lui-même** (`NetworkWatcherRG`, `DefaultResourceGroup-*`, M6) ; l'allow-list = les 31 actions de R2BGc (test d'égalité au Terraform).

Mutants **M4461–M4466** : sous interdit non refusé ; liste vide/partielle armée ; Stratus tient une action en plus → armé ; `Microsoft.Authorization` non attrapée ; COLD non vérifié ; diag absent → armé. Tests sur un **faux abonnement dédié** (modèle `tests/unit/fake_azure.py`).

### Pièce 3 — le bac à sable durci, posé au démarrage (`infra/orodruin/`, **GATED**)

Au démarrage d'Orodruin (cloud-init/systemd, avant tout run Stratus) : un **réseau docker dédié** `172.30.250.0/24` et une règle **`DOCKER-USER -s <réseau> -d 169.254.169.254 -j DROP`** (l'IMDS injoignable depuis le bac à sable — M4 : HTTP 000 mesuré, témoin bridge 200). **Jamais** `--network host`, ni le socket docker, ni `NET_ADMIN`. `orodruin-check` **vérifie la règle DROP** (côté `eregion_core`, `read_sandbox` / `sandbox_drops_imds`, pas gated) avant de s'armer pour Stratus : sans elle, passif. Mutants **M4467–M4469** (la vérif côté contrat) + **M4482–M4484** (la pose au démarrage dans `main.tf`).

### Pièce 4 — le lancement de Stratus depuis le bac à sable (`annatar/…`)

- l'abonnement du sous-processus vient **seulement** de `EREGION_STRATUS_SUBSCRIPTION` (remplace `AZURE_SUBSCRIPTION_ID`/`ARM_SUBSCRIPTION_ID`, **plus de repli sur le banc** — § 2) ; le **scope Stratus** borné au dédié, zone `bench`, **refuse `kind: fault`** ;
- l'**échange fédéré** depuis le bac à sable (`WorkloadIdentityCredential` / `ARM_USE_OIDC`) : l'**`aud` du jeton = le GUID de l'app d'échange OU l'URI `api://AzureADTokenExchange`** — le code **accepte les deux formes** (mesuré 19/11 : Entra a rendu le GUID, XCH=200) ;
- le **M3** (à qui Orodruin fait confiance) se lit **par sujet des deux côtés** (applications + principaux de service) : `$count gt 0` est refusé sur `/servicePrincipals` (mesuré 19/11, `Request_UnsupportedQuery`) ;
- le masquage du lien Bastion, le timeout de warmup par technique, le catalogue (`resource_prefix` + adresse Terraform par technique), le retrait de la `graph_probe` de la technique FIC (§ 5 ; fait le 18/12, FIC1). Mutants : **nouvelle plage**, à ouvrir avec l'Orchestre.

#### Pièce 4 corrigée — le sidecar (décision avec Jonathan, 20/11)

Le bac à sable coupe l'IMDS (pièce 3) — mais le **run entier ne peut pas y vivre** : tout ce qui est d'Orodruin a besoin de l'IMDS sur le bridge (l'armement du contrat, la garde de watch et sa revérification en cours de run, la fenêtre d'exercice, la sonde Graph en lecture, la garde d'inscription du plan de contrôle, le journal). Un `annatar run` lancé dans le bac à sable les prive tous (le run se refuse, « pas de watch vivante » — mesuré au banc). Le run est donc **scindé** :

- un **détonateur** (`ORO_RUN_DETONATOR`, `annatar.executors.stratus_detonator`) tourne sur le réseau sandbox sous l'assertion fédérée et n'exécute **que** les quatre sous-processus bruts des phases Stratus ;
- le **moteur** (`ORO_RUN_ENGINE`) reste sur le bridge sous l'identité d'Orodruin, **garde tous les contrôles**, et délègue chaque phase au détonateur par un **répertoire IPC partagé** (fichiers requête/réponse JSON — jamais de réseau entre eux, jamais le socket docker).

Les montages de run d'Orodruin **n'entrent jamais** dans le détonateur : une bibliothèque Stratus compromise ne peut pas lire le jeton d'identité managée d'Orodruin, même par le canal IPC (seul un nom de phase le traverse). `make orodruin-stratus` tire l'assertion sur le bridge, démarre le détonateur, lance le moteur, puis retire le détonateur (démonté même si le run échoue). `StratusExecutor(detonate=…)` prend le délégué ; `run_subprocess` = la phase brute que joue le détonateur (sans journal), `run_phase` journalise sur le moteur puis délègue. Mutants **M6641–M6650** (`scripts/mutants/R2c.py`).

#### La boîte du run, la suite des phases, le journal du détonateur (IPC1, #1981)

Le canal vivait sous `~/runs/orodruin`, que tous les conteneurs d'Orodruin montent en écriture (moteurs, Gothmog, contrat) : n'importe lequel pouvait y déposer une demande, et le détonateur la jouait. IPC1 le resserre en trois points.

- **La boîte.** Un répertoire par run, hors de `~/runs` : `~/.eregion-ipc/run.XXXXXX`, créé par la ligne de commande de la cible (`ORO_IPC_BOX` : `~/.eregion-ipc` en 700, gardé comme `ORO_DIRS` — pas un lien, un répertoire, SEC18 —, puis `mktemp -d`, 700 et vide). Il n'est monté que dans le moteur et le détonateur de ce run (`ORO_RUN_ENGINE*`, `ORO_RUN_DETONATOR*`). Un trap le retire à la sortie du shell distant, quelle qu'elle soit, après avoir montré le journal du détonateur. L'image tourne sous l'UID de l'utilisateur de la VM : la boîte en 700 lui reste accessible.
- **La porte V1 reste au moteur.** Le moteur relit la garde de watch avant chaque étape ; il est seul, avec le détonateur, à voir la boîte : seul à pouvoir y déposer une demande. Le détonateur ne relit aucune porte : il n'a ni l'identité ni le réseau pour le faire.
- **La suite des phases.** Le détonateur n'accepte que la suite que joue le moteur (`Engine._run_stratus_cycle`) : `warmup` d'abord ; `detonate` seulement après un `warmup` réussi ; `revert` seulement après un `detonate` réussi ; `cleanup` à tout moment (chaque échec y saute, même avant un `warmup`) ; rien après `cleanup` ; chaque phase une fois au plus, quel que soit son résultat. Le reste est refusé avec une réponse (rc 3 et sa raison, `PhaseSequence` dans `annatar/executors/stratus_detonator.py`), jamais un silence : le moteur voit une phase en échec. Une demande qui n'est pas un objet JSON est refusée de même.
- **Le journal du détonateur.** Chaque phase jouée ou refusée laisse une ligne — l'heure, l'id de la demande, la phase, le rc ou la raison du refus — sur la sortie du conteneur et dans `detonator.log` de la boîte, que la cible imprime (`cat -v`) avant de la retirer. Rien de ce que Stratus a imprimé n'y est copié ; l'id et la phase y sont cités en JSON, leurs caractères de contrôle rendus visibles (`literal`), coupés à 80 caractères : une demande ne forge pas une ligne.
- **Suite de phases plutôt qu'un jeton de run.** Un jeton n'authentifierait que l'écrivain ; il demanderait un canal de plus vers les deux conteneurs (variable, fichier ou argument, que `docker inspect` ou `ps` montrent) et n'empêcherait pas un rejeu. La boîte restreint déjà les écrivains aux deux conteneurs du run ; la suite borne ce qu'un écrivain obtient, même légitime : chaque phase une fois, dans l'ordre.
- **Ce qui reste.** Une phase dont le délégué expire (`ipc_detonate`, timeout) : le moteur passe à `cleanup` pendant que le détonateur joue encore, et ce dernier peut effacer la demande de `cleanup` en retirant la sienne ; le run échoue alors fermé (le `cleanup` expire aussi), le nettoyage reste à faire à la main. Inchangé par IPC1. Le chemin réel se confirme par un run Stratus au prochain banc. Mutants **M2286–M2291** (`scripts/mutants/IPC1.py`).

### Après le code
**ID1c au banc** (= ID1, #281) : le run réel d'une **écriture**-technique depuis Orodruin armé, vu par Glorfindel (le témoin fédéré, une lecture, n'entre pas dans les Activity Logs). La PR corrige la doc (C1–C6).
