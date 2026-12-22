# La carte des identités

_IDM1 (#687), 11/11, pour la 0.6.0. Demandée par Jonathan le 10/11 : un schéma d'architecture, et les droits entre toutes les identités — Azure, Entra ID, GitHub, Discord, les bots, le poste, le téléphone, Orodruin et Imladris (anciennement H0)._

**Règle d'écriture (dépôt public).** Aucun identifiant réel : des rôles, des portées par type (« le groupe du banc », « chaque VM inscrite »), des noms génériques. Les noms techniques restent ceux du dépôt : `make imladris-*`, `infra/glorfindel-host/`, les variables, la ressource Azure de l'hôte. Un point encore ouvert est dit de façon neutre, comme au [modèle de menace](modele-de-menace.md).

**Pourquoi un document à part**, et non une section de [`docs/architecture.md`](../architecture.md) : la carte est une référence que l'on relit ligne à ligne, et un test la tient (§4). `architecture.md` dit les concepts et le vocabulaire ; il y renvoie. Un document à part garde aussi ce que le test lit à une seule page.

**Ce qu'elle dit, et d'où.** Chaque ligne de la matrice (§3) est tirée des déclarations du dépôt : les rôles de `infra/identities/`, les attributions Terraform (`infra/terraform/`, `infra/glorfindel-host/`, `infra/orodruin/`, Entra ID compris), l'environnement que le compose et les fichiers d'exemple donnent à chaque conteneur, les secrets et permissions des workflows. Ce qui n'est pas dans le dépôt (la liste du bot, la règle du réseau privé, le compte du mainteneur) est déclaré à la main, et marqué comme tel. `python3 scripts/identity_map.py check` relit le tout, et `tests/unit/test_identity_map.py` échoue si une déclaration apparaît sans sa ligne (§4).

**Sommaire** : [1. Les composants](#1-les-composants) · [2. Les schémas](#2-les-schémas) · [3. La matrice](#3-la-matrice) · [4. D'où vient chaque ligne](#4-doù-vient-chaque-ligne) · [5. L'écart avec le banc réel](#5-lécart-avec-le-banc-réel) · [6. Ce que la carte ne dit pas](#6-ce-que-la-carte-ne-dit-pas)

---

## 1. Les composants

| Composant | Ce qu'il est | Ce qui y tourne |
|---|---|---|
| **Le poste** | la machine de l'opérateur (WSL) | `make`, `az`, `terraform`, la CLI ; une watch et une console locales s'il les lance ; les sessions d'agents ; le serveur SSH que joint le téléphone |
| **Le téléphone** | l'appareil de l'opérateur | un client SSH, sa clé dans la puce sécurisée ; un navigateur pour la console, par son propre tunnel |
| **Le réseau privé** | un tailnet Tailscale | une seule règle : le téléphone vers le port 22 du poste |
| **Imladris** | la VM où Glorfindel tourne en continu (`infra/glorfindel-host/`, groupe à lui) | trois conteneurs : la watch, la console (service `war-room`), le bot Discord ; le CD (un minuteur systemd, hors conteneur) |
| **Orodruin** | la VM des injecteurs (`infra/orodruin/`, état à part) | Annatar et Gothmog, lancés à la demande dans un conteneur durci ; le canal (un compte de stockage) ; plus tard, le minuteur du drill (DRL1, en conception) |
| **Le banc** | Celebrimbor (`infra/terraform/`) : le groupe du banc, ses VM, son workspace, son coffre, ses expériences Chaos | les VM inscrites, et une VM non inscrite qui reçoit de vraies attaques ; leur agent Azure Monitor |
| **Entra ID** | le tenant | les principaux d'Eregion, l'identité et les utilisateurs de test du banc (IDI1, IDI1b) |
| **Discord** | deux usages séparés | la défense (le bot de Glorfindel, ses cartes, son salon) ; l'atelier (le bot Eregion, ses webhooks : CI, lots, releases, déploiement) |
| **GitHub** | le dépôt, ses releases, GHCR | `main` protégée, tags `v*` réservés au mainteneur ; les images signées |
| **La CI** | les workflows de `.github/workflows/` | tests, mutants, images, publication, canari, notifications |

**Orodruin, armé ou passif.** Son identité managée est une seule identité. « Armé » n'en est pas une seconde : c'est le verdict du contrat, relu à chaque démarrage, quand cette identité ne tient que ce que les injecteurs demandent (`eregion_core/orodruin.py`, [`orodruin-contract.md`](orodruin-contract.md)). Tout droit en trop la rend `passive` : l'injecteur refuse avant tout appel au cloud.

**Imladris, trois conteneurs, une identité.** La watch, la console et le bot y partagent l'identité managée de la VM : le point de jeton de la VM répond à chacun d'eux, une identité par conteneur ne s'y sépare pas ([`docs/operations.md`](../operations.md), « Identités Azure »). Sur un poste, chaque service a sa paire (V-17).

---

## 2. Les schémas

Quatre schémas plutôt qu'un seul illisible : le réseau, les identités de la défense, celles du rouge et du banc, l'atelier. **Chaque lien porte ce qui le traverse, puis, après « · », sous quelle identité.**

### 2.1 Le réseau : qui joint qui

```mermaid
flowchart LR
  subgraph TEL["Le téléphone"]
    PH["client SSH<br/>clé dans la puce"]
    NAV["navigateur"]
  end
  subgraph POSTE["Le poste (WSL)"]
    SSHD["serveur SSH<br/>adresse privée seule"]
    CLI["make, az, terraform, CLI"]
    TUN["127.0.0.1:7007<br/>tunnel vers la console"]
    SES["sessions d'agents"]
  end
  subgraph IML["Imladris"]
    W["watch"]
    C["console"]
    B["bot"]
    CD["CD (minuteur)"]
    HOSTI["l'hôte : sshd, docker"]
  end
  subgraph ORO["Orodruin"]
    INJ["injecteurs<br/>Annatar, Gothmog"]
    CHAN["canal : conteneurs<br/>exercises et watch"]
  end
  BENCH["le banc"]
  ARM["Azure : ARM, Entra ID, Graph"]
  DISC["Discord"]
  GH["GitHub, GHCR"]
  LLM["fournisseur du modèle"]

  PH -->|"SSH, port 22 par le tailnet · clé matérielle du téléphone"| SSHD
  NAV -->|"HTTP dans la redirection locale du téléphone · jeton de la console"| TUN
  TUN -->|"SSH, IP de l'opérateur · clé SSH de l'opérateur, clé d'hôte épinglée"| C
  CLI -->|"SSH, IP de l'opérateur · clé SSH de l'opérateur, empreinte exigée"| INJ
  CLI -->|"SSH, IP de l'opérateur, make imladris-* · clé SSH de l'opérateur, clé d'hôte épinglée"| HOSTI
  CLI -->|"HTTPS · az login de l'opérateur, paires du poste"| ARM
  W -->|"HTTPS · identité managée d'Imladris"| ARM
  C -->|"HTTPS · même identité"| ARM
  B -->|"HTTPS · même identité"| ARM
  INJ -->|"HTTPS · identité managée d'Orodruin"| ARM
  ARM -->|"lectures ; écritures bornées par le rôle"| BENCH
  INJ -->|"blobs, Entra ID seul · identité d'Orodruin"| CHAN
  W -->|"blobs, sous-réseau admis · identité d'Imladris"| CHAN
  B -->|"passerelle et API · jeton du bot"| DISC
  W -->|"HTTPS · URL du webhook"| DISC
  W -->|"HTTPS · clé du modèle"| LLM
  INJ -->|"HTTPS, le planificateur de campagne · clé du modèle"| LLM
  CD -->|"API publique, sans jeton"| GH
  CD -->|"webhook du salon de déploiement"| DISC
  SES -->|"HTTPS · jeton d'installation de l'App"| GH
```

Ce qui n'y passe pas : aucune entrée sur Imladris ni sur Orodruin hors du SSH depuis l'IP de l'opérateur (leurs NSG) ; la console n'écoute que sur `127.0.0.1` d'Imladris ; Imladris n'a aucun peering avec le banc (il parle aux API d'Azure, pas aux VM) ; la sortie d'Orodruin est fermée sauf ARM, Entra ID, l'API du modèle, DNS, IMDS et la règle `storage` : le service tag du stockage en 443, pour le canal, qui ouvre **tout compte de stockage de la région** — une sortie bornée à la région, à resserrer par un point de terminaison privé si Orodruin quitte le banc (`infra/orodruin/main.tf`) ; le téléphone ne joint que le port 22 du poste ; Orodruin ne tire ni n'écoute rien d'autre que ce SSH.

### 2.2 Les identités de la défense : Imladris et les paires du poste

```mermaid
flowchart LR
  MIH["identité managée d'Imladris<br/>watch, console, bot"]
  PW["paire de la watch<br/>(poste, équipe)"]
  PC["paire de la console"]
  PB["paire du bot"]
  RG["le groupe du banc"]
  VMD["chaque VM défendue"]
  VMR["chaque VM que le restore défend"]
  ST["le compte de transit du restore"]
  LAW["le workspace du banc"]
  CX["conteneur exercises"]
  CW["conteneur watch"]
  GR["Microsoft Graph"]

  MIH -->|"Reader ; Response : à la main"| RG
  MIH -->|"Session Drain"| VMD
  MIH -->|"Log Analytics Reader"| LAW
  MIH -->|"Blob Data Reader"| CX
  MIH -->|"Blob Data Contributor"| CW
  MIH -.->|"quatre lectures IR1a : à poser, pas posées"| GR
  PW -->|"Reader, Response : à la main"| RG
  PW -->|"Session Drain : à la main"| VMD
  PW -->|"Log Analytics Reader : à la main"| LAW
  PW -.->|"WC1, sans Imladris"| CX
  PW -.->|"WC1, sans Imladris"| CW
  PC -->|"Reader, Response, Restore : à la main"| RG
  PC -->|"Session Drain"| VMD
  PC -->|"Restore Neutralize"| VMR
  PC -->|"Restore Staging"| ST
  PC -->|"Log Analytics Reader : à la main"| LAW
  PB -->|"Reader, Response, Restore : à la main"| RG
  PB -->|"Restore Neutralize"| VMR
  PB -->|"Restore Staging"| ST
```

Un trait plein : posé par le Terraform d'Imladris ou de Celebrimbor, sauf « à la main » (les commandes de [`docs/operations.md`](../operations.md), « Identités Azure »). Un pointillé : optionnel ou pas encore posé. La watch ne restaure jamais : aucune flèche de Restore, Restore Neutralize ni Restore Staging ne part de l'identité d'Imladris ni de la paire de la watch (le plan d'Imladris refuse son identité parmi les principaux qui restaurent).

### 2.3 Les identités du rouge et du banc

```mermaid
flowchart LR
  MIO["identité managée d'Orodruin"]
  OP["az login de l'opérateur"]
  EXP["identités des expériences Chaos"]
  AG["identité de l'agent Chaos<br/>(sans rôle)"]
  VMB["identités des VM du banc"]
  RDR["lecteur du banc (BRO1)<br/>certificat"]
  EXE["exécuteur d'identité (IR1b)<br/>désactivé par défaut"]
  TST["identité et utilisateurs de test<br/>(IDI1, IDI1b), sans droit"]
  CAN["canari eregion-canary<br/>(OIDC)"]
  DIA["injecteur du tenant dédié (TEN2b)<br/>certificat, dans le seul tenant dédié"]
  STR["identité de Stratus (R2c)<br/>fédérée, sans secret"]

  RG["le groupe du banc"]
  VMI["chaque VM inscrite"]
  XP["chaque expérience"]
  LAW["le workspace du banc"]
  CX["conteneur exercises"]
  CW["conteneur watch"]
  SUB["l'abonnement :<br/>lire les attributions"]
  GR["Microsoft Graph"]
  AU["l'unité administrative du banc"]
  DCR["la règle de collecte"]
  EXF["le compte d'exfiltration"]
  RGC["le groupe du canari"]
  FLW["le compte des flux réseau<br/>(INF-FL)"]
  DGR["Graph du tenant dédié<br/>(annuaire jetable)"]
  SDS["l'abonnement dédié de Stratus<br/>(vide, STS1)"]

  MIO -->|"lecture d'Orodruin"| RG
  MIO -->|"démarrer, Run Command"| VMI
  MIO -->|"démarrer, annuler"| XP
  MIO -->|"Log Analytics Reader"| LAW
  MIO -->|"Blob Data Contributor"| CX
  MIO -->|"Blob Data Reader"| CW
  MIO -.->|"option contract_reader"| SUB
  MIO -.->|"deux lectures, option IDI1"| GR
  OP -->|"Blob Data Contributor : l'arrêt d'urgence"| CX
  OP -->|"Blob Data Reader : les mesures au banc"| FLW
  EXP -->|"éteindre, démarrer ; Reader"| VMI
  VMB -->|"Monitoring Metrics Publisher"| DCR
  VMB -->|"Blob Data Contributor, VM inscrites"| EXF
  RDR -->|"Log Analytics Reader"| LAW
  EXE -.->|"deux permissions d'application"| GR
  EXE -.->|"User Administrator"| AU
  EXE -.->|"Log Analytics Reader"| LAW
  TST -.->|"inscrits, aucun rôle"| AU
  CAN -->|"Network Contributor : à la main"| RGC
  DIA -->|"deux permissions d'application, consenties par Terraform"| DGR
  MIO -.->|"assertion échangée par le détonateur, sans IMDS"| STR
  STR -->|"rôle fermé : les actions mesurées"| SDS
  MIO -.->|"lire ses attributions (AUTHZ_READ_ONLY)"| SDS
```

Le contrat d'Orodruin n'accepte hors du banc que deux attributions : la lecture des siennes (`contract_reader`) et le canal (`EREGION_CHANNEL_SCOPE`, `EREGION_WATCH_CHANNEL_SCOPE`, ce dernier en lecture seule). Une VM du groupe qui n'est pas inscrite reste hors d'atteinte : l'écriture porte sur chaque VM inscrite, une attribution à la portée de la VM.

### 2.4 L'atelier : GitHub, la CI, le CD, Discord

```mermaid
flowchart LR
  J["le mainteneur<br/>son compte GitHub"]
  S["les sessions d'agents<br/>(poste)"]
  APP["l'App des sessions"]
  REPO["le dépôt<br/>main protégée, tags v* réservés"]
  WF["les workflows"]
  CANJ["job canari<br/>environnement canary"]
  PUB["job publish<br/>push sur main"]
  NOT["notify, roadmap"]
  GHCR["GHCR<br/>images signées, attestées"]
  ENTRA["Entra ID"]
  SIG["Sigstore"]
  CD["le CD d'Imladris"]
  DISC["Discord : l'atelier"]

  S -->|"jeton d'installation, une heure · clé privée de l'App"| APP
  APP -->|"Contents, PR, Issues en écriture ; jamais Workflows"| REPO
  J -->|"tags v*, releases, workflows, secrets, environnements"| REPO
  REPO --> WF
  WF -->|"GITHUB_TOKEN par job, contents: read par défaut"| REPO
  CANJ -->|"jeton OIDC, sujet : l'environnement canary · eregion-canary"| ENTRA
  PUB -->|"jeton OIDC · signature sans clé"| SIG
  PUB -->|"GITHUB_TOKEN, packages: write"| GHCR
  NOT -->|"secrets : jeton du bot de l'atelier, webhooks"| DISC
  S -->|"hooks d'elrond · jeton du bot de l'atelier, webhook agents"| DISC
  CD -->|"API publique, sans jeton"| REPO
  CD -->|"image par digest, sans jeton · signature vérifiée"| GHCR
  CD -->|"webhook du salon de déploiement"| DISC
```

Le CD d'Imladris ne tient aucune identité GitHub : il lit l'API publique et tire l'image publique, puis vérifie sa signature (l'émetteur OIDC de GitHub, ce workflow, `main`, ce commit). Le bot de l'atelier ne va jamais sur Imladris ; le seul secret de l'atelier qui y vit est le webhook du salon de déploiement ([`docs/atelier-discord.md`](../atelier-discord.md)).

---

## 3. La matrice

Une ligne par identité. Les colonnes : **où elle vit** ; **son secret**, ou l'absence de secret ; **qui s'en sert** ; **ses droits** — rôle, portée par type, actions qui comptent ; **ce qu'elle ne peut pas** ; **sa rotation et son expiration** ; **la frontière** du [modèle de menace](modele-de-menace.md) qui la tient (§1 la console, §2 `runs/`, §3 Discord, §4 le fournisseur du modèle, §5 les hôtes, §6 la CI et le CD, §7 les sessions, §8 la session Banc, §9 le téléphone) ; **déclarée** : `dépôt` (Terraform, un fichier de rôle, un workflow), `code` (tirée à l'exécution par le code d'Eregion), `à la main` (hors du dépôt ; le dépôt n'en porte au plus que la variable), `prévue` (rien ne la déclare encore).

### 3.0 Les rôles, action par action

Un rôle se lit par ses actions, pas par son usage : ce que le code en fait est borné par le code ; ce que l'identité **peut** faire est borné par ces actions et leur portée. Chaque action d'un fichier de `infra/identities/` et de chaque définition de rôle Terraform est nommée ici, et le test l'exige (§4). Les rôles d'Eregion (`infra/identities/`) sont créés une fois par tenant ; leur nom complet est « Eregion Glorfindel … ».

**Eregion Glorfindel Response** — attribué sur **chaque groupe** qui tient une VM inscrite (ses NIC, NSG, VNet) et sur celui du coffre. L'usage : isoler, lever, bloquer, débloquer, un instantané. Le droit est plus large que l'usage : sur tout le groupe, **ce rôle peut rendre une VM plus joignable**.

| Rôle | Action | Ce qu'elle permet, sur toute ressource de la portée |
|---|---|---|
| **Response** | `Microsoft.Network/networkInterfaces/write` | réécrire **toute carte réseau du groupe** : son NSG, ses configurations d'IP, son sous-réseau, ses ASG, ses pools d'équilibreur |
| **Response** | `Microsoft.Network/virtualNetworks/subnets/join/action` | joindre une carte à **tout sous-réseau** du groupe |
| **Response** | `Microsoft.Network/networkSecurityGroups/write` | créer ou réécrire **tout NSG** du groupe, ses règles en ligne comprises |
| **Response** | `Microsoft.Network/networkSecurityGroups/join/action` | associer un NSG du groupe à une carte |
| **Response** | `Microsoft.Network/networkSecurityGroups/securityRules/write` | écrire **toute règle** de tout NSG du groupe, une autorisation entrante comprise |
| **Response** | `Microsoft.Network/networkSecurityGroups/securityRules/delete` | supprimer toute règle de tout NSG du groupe, un refus du client compris |
| **Response** | `Microsoft.Network/publicIPAddresses/join/action` | attacher **toute IP publique** du groupe à une carte |
| **Response** | `Microsoft.Network/applicationSecurityGroups/joinIpConfiguration/action` | placer une configuration d'IP dans tout ASG du groupe |
| **Response** | `Microsoft.Network/loadBalancers/backendAddressPools/join/action` | placer une carte dans tout pool d'équilibreur du groupe |
| **Response** | `Microsoft.Network/loadBalancers/inboundNatRules/join/action` | lier une carte à toute règle NAT entrante du groupe |
| **Response** | `Microsoft.RecoveryServices/Vaults/backupFabrics/protectionContainers/protectedItems/backup/action` | déclencher une sauvegarde à la demande de tout élément protégé du coffre |

Response n'a pas Run Command, ni restore, ni suppression d'une ressource autre qu'une règle de NSG, ni aucune action `Microsoft.Authorization`.

**Eregion Glorfindel Session Drain** et **Eregion Glorfindel Restore Neutralize** — attribués **VM par VM**, jamais sur un groupe.

| Rôle | Action | Ce qu'elle permet |
|---|---|---|
| **Session Drain**, **Restore Neutralize** | `Microsoft.Compute/virtualMachines/runCommand/action` | lancer **toute commande, en root**, sur la VM de la portée. Le rôle ne borne pas la commande : c'est le code qui l'écrit (`ss -K`, la neutralisation), jamais le modèle |

**Eregion Glorfindel Restore** — attribué sur **le groupe de la VM** (sur le banc : le groupe du banc), celui du coffre et celui du compte de transit. L'usage : un restore en place qu'un humain a approuvé. Le droit, lui, porte sur tout le groupe.

| Rôle | Action | Ce qu'elle permet, sur toute ressource de la portée |
|---|---|---|
| **Restore** | `Microsoft.Compute/virtualMachines/deallocate/action` | désallouer **toute VM** du groupe |
| **Restore** | `Microsoft.Compute/virtualMachines/start/action` | démarrer toute VM du groupe |
| **Restore** | `Microsoft.Compute/virtualMachines/write` | réécrire **toute VM** du groupe : son profil, sa taille, ses disques attachés (le disque système compris), ses `userData`, son identité système |
| **Restore** | `Microsoft.Compute/disks/write` | créer ou réécrire **tout disque** managé du groupe |
| **Restore** | `Microsoft.RecoveryServices/Vaults/backupFabrics/protectionContainers/protectedItems/recoveryPoints/restore/action` | restaurer tout point de restauration du coffre |
| **Restore** | `Microsoft.Storage/storageAccounts/write` | réécrire la **configuration de tout compte de stockage** du groupe : son pare-feu, l'accès par clé partagée, l'accès public — dont le compte des flux réseau (INF-FL), qui tient tant qu'aucune identité joignable depuis une VM n'y écrit ; ni ses clés, ni ses données |

Restore n'a pas Run Command (sorti par SEC17). Mais réécrire une VM et ses disques, puis la démarrer, revient à **en remplacer le disque système** : sur toute VM du groupe, un droit aussi fort qu'une commande root.

**Eregion Glorfindel Restore Staging** — attribué sur **le seul compte de transit** du restore.

| Rôle | Action | Ce qu'elle permet |
|---|---|---|
| **Restore Staging** | `Microsoft.Storage/storageAccounts/listKeys/action` | lire les clés du compte, donc **toutes ses données** |

**Les rôles sur mesure de Terraform** (`azurerm_role_definition`), chacun assignable sous le seul groupe du banc, sauf `contract_reader`, ceux de Stratus (l'abonnement dédié) et `drill_autostart` (le seul groupe d'Orodruin).

| Rôle | Action | Ce qu'elle permet |
|---|---|---|
| **la lecture d'Orodruin** (`injector_read`, sur le groupe) | `Microsoft.Resources/subscriptions/resourceGroups/read`, `Microsoft.Compute/virtualMachines/read`, `Microsoft.Network/networkSecurityGroups/read`, `Microsoft.Network/networkInterfaces/read`, `Microsoft.Network/virtualNetworks/subnets/read`, `Microsoft.Chaos/experiments/read`, `Microsoft.Chaos/experiments/executions/read` | lire le groupe, ses VM, NSG, cartes, sous-réseaux et expériences |
| **l'injecteur de VM** (`injector_vm`, VM inscrite par VM inscrite) | `Microsoft.Compute/virtualMachines/start/action`, `Microsoft.Compute/virtualMachines/runCommand/action` | démarrer la VM ; y lancer **toute commande, en root** |
| **l'injecteur de Chaos** (`injector_chaos`, expérience par expérience) | `Microsoft.Chaos/experiments/start/action`, `Microsoft.Chaos/experiments/cancel/action` | démarrer et annuler l'expérience |
| **la lecture du contrat** (`contract_reader`, sur l'abonnement, en option) | `Microsoft.Authorization/roleAssignments/read`, `Microsoft.Authorization/roleDefinitions/read` | lire toutes les attributions et définitions de rôle de l'abonnement |
| **l'arrêt de G0** (`chaos_vm_shutdown`, VM par VM) | `Microsoft.Compute/virtualMachines/read`, `Microsoft.Compute/virtualMachines/powerOff/action`, `Microsoft.Compute/virtualMachines/start/action` | lire, éteindre et démarrer la VM ; pas la supprimer |
| **le rôle fermé de Stratus** (`stratus_closed`, sur le seul abonnement dédié, R2BGc) | `Microsoft.Compute/disks/delete`, `Microsoft.Compute/virtualMachines/delete`, `Microsoft.Compute/virtualMachines/write`, `Microsoft.Compute/virtualMachines/runCommand/action`, `Microsoft.Network/bastionHosts/write`, `Microsoft.Network/bastionHosts/delete`, `Microsoft.Network/bastionHosts/createShareableLinks/action`, `Microsoft.Network/bastionHosts/getShareableLinks/action`, `Microsoft.Network/bastionHosts/deleteShareableLinks/action`, `Microsoft.Network/networkInterfaces/write`, `Microsoft.Network/networkInterfaces/delete`, `Microsoft.Network/publicIPAddresses/write`, `Microsoft.Network/publicIPAddresses/delete`, `Microsoft.Network/virtualNetworks/write`, `Microsoft.Network/virtualNetworks/delete`, `Microsoft.Network/virtualNetworks/subnets/write`, `Microsoft.Network/virtualNetworks/subnets/delete`, `Microsoft.Resources/subscriptions/resourceGroups/write`, `Microsoft.Resources/subscriptions/resourceGroups/delete`, `Microsoft.Resources/subscriptions/resourceGroups/read`, `Microsoft.Network/virtualNetworks/read`, `Microsoft.Network/virtualNetworks/subnets/read`, `Microsoft.Network/networkInterfaces/read`, `Microsoft.Network/publicIPAddresses/read`, `Microsoft.Network/bastionHosts/read`, `Microsoft.Compute/virtualMachines/read`, `Microsoft.Compute/disks/read`, `Microsoft.Insights/diagnosticSettings/read`, `Microsoft.Network/virtualNetworks/subnets/join/action`, `Microsoft.Network/networkInterfaces/join/action`, `Microsoft.Network/publicIPAddresses/join/action` | les 31 actions mesurées des deux techniques (écritures, suppressions, lectures que le journal ne trace pas, join) ; liste fermée, sans joker ni action de contrôle d'accès |
| **la lecture du contrat sur l'abonnement de Stratus** (`stratus_contract_reader`, R2BGc) | `Microsoft.Authorization/roleAssignments/read`, `Microsoft.Authorization/roleDefinitions/read` | lire les attributions et définitions de rôle de l'abonnement dédié, pour prouver que rien n'y traîne (M5) |
| **le démarrage planifié du drill** (`drill_autostart`, assignable dans le seul groupe d'Orodruin, attribué à la VM d'Orodruin seule, DRL1c) | `Microsoft.Compute/virtualMachines/start/action` | démarrer la VM d'Orodruin, et aucune autre ; ni la lire, ni l'éteindre, ni y lancer une commande |

### 3.1 Imladris

| Identité | Où elle vit | Son secret | Qui s'en sert | Ses droits | Ce qu'elle ne peut pas | Rotation, expiration | Frontière | Déclarée |
|---|---|---|---|---|---|---|---|---|
| `imladris-mi` — l'identité managée d'Imladris | la VM d'Imladris (identité système) | aucun : un jeton du point de jeton de la VM, quelques heures | la watch, la console et le bot, ensemble ; tout processus de la VM (le point de jeton répond à chacun) | `Reader` sur le groupe du banc et `Log Analytics Reader` sur son workspace (Terraform) ; **Eregion Glorfindel Response** sur le groupe (à la main, hors de l'état, BL1c) : réécrire toute carte réseau, tout NSG et toute règle du groupe, y attacher toute IP publique — de quoi rendre une VM plus joignable (§3.0) ; **Eregion Glorfindel Session Drain** sur chaque VM défendue (`session_drain_vms`) : toute commande en root sur elle ; dans le canal : lire `exercises`, écrire `watch` ; dans Graph : quatre lectures pour IR1a, **à poser (pas posées)**, à la main : `Application.Read.All` (les applications et les principaux de service du tenant), `DelegatedPermissionGrant.Read.All` (les consentements délégués du tenant), `RoleManagement.Read.Directory` (les attributions de rôles d'annuaire, actives et éligibles), `User.Read.All` (**tout l'annuaire** des utilisateurs), hors de l'état d'Imladris ; **`AuditLog.Read.All`** (LOGF2, #1233 : **tout le journal d'audit et des connexions** d'Entra, dont la watch ne lit que la date du dernier événement), déclaré en Terraform (`watch_audit_log.tf`), **désactivé par défaut**, posé par l'apply de Jonathan ; **`Storage Blob Data Reader` sur le seul compte des flux du banc** (SEC-A3f, #1405 : les blobs des VNet flow logs, la preuve d'une connexion ; jamais sur le groupe, jamais une écriture), déclaré en Terraform (`flow_blobs_reader.tf`), **désactivé par défaut**, posé par l'apply de Jonathan ; dans le **tenant dédié** (TEN2b, #857) : `Log Analytics Reader` sur le seul groupe du workspace d'audit, par une délégation Azure Lighthouse dont le tenant réel est le gestionnaire (`infra/dir-tenant`, appliqué depuis la fenêtre B ; son fournisseur de ressources, `Microsoft.ManagedServices`, enregistré dans l'abonnement dédié — un enregistrement, pas un droit) — sans identité invitée ni secret dans ce tenant | restaurer (ni Restore, ni Restore Neutralize, ni Restore Staging : le plan d'Imladris refuse son identité) ; écrire sur Entra ID ; Run Command hors des VM défendues ; agir hors du groupe du banc, sauf le canal d'Orodruin (lire `exercises`, écrire `watch`) et la lecture du workspace d'audit du tenant dédié ; écrire les fenêtres d'exercice | sans expiration ; se révoque en retirant ses attributions, ou en détruisant la VM (l'identité part avec elle) | §5 (§1, §3) | dépôt, à la main |

### 3.2 Orodruin

| Identité | Où elle vit | Son secret | Qui s'en sert | Ses droits | Ce qu'elle ne peut pas | Rotation, expiration | Frontière | Déclarée |
|---|---|---|---|---|---|---|---|---|
| `orodruin-mi` — l'identité managée d'Orodruin, « armée » quand son contrat tient | la VM d'Orodruin (identité système) | aucun : un jeton par IMDS ; l'environnement (`orodruin.env`) n'a ni `AZURE_CLIENT_ID` ni secret | les injecteurs (Annatar, Gothmog) dans leur conteneur durci ; jamais le binaire de Stratus : le détonateur, privé de l'IMDS, n'en reçoit que l'assertion, échangée contre l'identité `stratus` (R2c) | la lecture d'Orodruin sur le groupe du banc (VM, NSG, NIC, sous-réseaux, expériences) ; démarrer et Run Command (toute commande, en root) sur chaque VM inscrite ; démarrer et annuler chaque expérience Chaos ; `Log Analytics Reader` ; écrire `exercises`, lire `watch` ; en option, lire **toutes les attributions et définitions de rôle de l'abonnement** (`contract_reader`) et deux lectures de Graph (`Application.Read.All`, `RoleManagement.Read.Directory`, IDI1) | écrire sur une VM non inscrite, sur le groupe entier ; écrire `watch` (ce que dit la watch) ; tenir un autre droit, un joker, une action de données : le contrat la rend `passive` ; un rôle d'annuaire ; agir sans watch vivante (V1) | sans expiration ; `make orodruin-kill` retire ses attributions depuis le poste ; une VM inscrite après l'apply n'a pas de droit avant `make orodruin-lock` | §5 | dépôt |
| `orodruin-reveil-mi` — l'identité managée de la Logic App du démarrage planifié (DRL1c) | la Logic App `logic-orodruin-drill`, dans le groupe d'Orodruin (identité système, posée par le modèle ARM `infra/orodruin/drill_autostart.json`) | aucun : un jeton que Logic Apps prend pour elle | la Logic App seule, une fois par semaine (`drill_autostart_at`), quand l'opérateur l'a activée en armant le drill | démarrer la VM d'Orodruin (`drill_autostart`, à la portée de `vm-orodruin` seule, §3.0) | démarrer une autre VM, le banc compris ; lire, éteindre ou réécrire Orodruin ; y lancer une commande ; s'activer elle-même — l'armement l'active, le désarmement et le kill la désactivent, par l'`operateur-az`, et aucun apply ne l'active | sans expiration ; part avec la Logic App (`make orodruin-down`) ; le kill ne la révoque pas, il désactive la Logic App | §5 (et §10, ligne E) | dépôt |
| `stratus` — l'identité de Stratus Red Team (R2, R2c), le plan de contrôle | un principal à part, créé à la main dans le tenant réel ; il agit dans l'abonnement de test dédié, vide (STS1 : la cible d'une technique est cet abonnement entier, jamais le banc) | aucun : une fédération (workload identity, `stratus_from_orodruin`, `infra/orodruin/stratus_guardrails.tf`) dont le sujet est l'identité managée d'Orodruin ; le détonateur échange l'assertion d'Orodruin, lue sur l'hôte et montée en lecture seule, contre son jeton (R2c) ; pendant la mesure, un secret à expiration courte | le binaire de Stratus, et lui seul, dans le détonateur : le bac à sable d'Orodruin (réseau `eregion-stratus-sandbox`, l'IMDS refusé), la boîte du run (IPC1), le binaire dont le SBOM et le scan frais ont passé la garde de `make orodruin-push-dev` (SBM1) ; sans détonateur, rien ne part (STG1) ; l'identité d'Orodruin y gagne la lecture de ses attributions (`AUTHZ_READ_ONLY`) sur cet abonnement ; la watch lit ses ids (`EREGION_STRATUS_OBJECT_ID`, `EREGION_STRATUS_CLIENT_ID`) pour reconnaître ses gestes dans sa fenêtre, sans jamais s'en servir (WSUB1) | un rôle fermé, sur le seul abonnement dédié : les actions mesurées de chaque technique ([`stratus-cible.md`](stratus-cible.md)) | agir sur le banc ; une action `Microsoft.Authorization` ; écrire ou supprimer ses paramètres de diagnostic (`Microsoft.Insights/diagnosticSettings/write`, `Microsoft.Insights/diagnosticSettings/delete`) ; toucher la facturation (`Microsoft.Consumption/*`, `Microsoft.CostManagement/*`) ; poser ou retirer un credential fédéré (`Microsoft.ManagedIdentity/userAssignedIdentities/federatedIdentityCredentials/write`, `Microsoft.ManagedIdentity/userAssignedIdentities/federatedIdentityCredentials/delete`) — la ceinture not_actions du rôle fermé ; s'armer tant qu'elle tient autre chose que le rôle fermé (`orodruin-check` reste passif) | le kill la coupe seule | §5 | dépôt, à la main |

### 3.3 Le poste et ses paires

| Identité | Où elle vit | Son secret | Qui s'en sert | Ses droits | Ce qu'elle ne peut pas | Rotation, expiration | Frontière | Déclarée |
|---|---|---|---|---|---|---|---|---|
| `operateur-az` — le `az login` de l'opérateur | le poste (le cache de `az`) | la session d'Entra ID de son compte | l'opérateur : chaque `terraform apply`, `orodruin-kill`, `bench-preflight`, `azure-pairs-expiry` | ce que tient son compte (le propriétaire de l'abonnement : tout, rôles et identités compris) ; écrire `exercises` (`channel_operator`, l'arrêt d'urgence ferme les fenêtres) ; lire les blobs du compte des flux réseau du banc (`Storage Blob Data Reader`, INF-FL : les mesures au banc ; sans clé partagée, son rôle de propriétaire n'ouvre pas le plan de données) ; son object id est dans la liste de ce qui n'est jamais une cible (`EREGION_OPERATOR_OBJECT_ID`) | jamais une watch : le plan d'Orodruin refuse son object id parmi les rédacteurs de `watch` ; jamais une cible d'un injecteur ni de l'exécuteur | celle de son compte ; hors du dépôt | §5 | dépôt, à la main |
| `paire-watch` — la paire de la watch d'un poste ou d'une équipe | le poste : `.envrc` (`GLORFINDEL_AZURE_CLIENT_*`, et `AZURE_CLIENT_*` pour le venv), ou le `team.env` d'une équipe | un secret client, dans `.envrc` | la watch du compose ; la CLI lancée depuis le venv | `Reader`, `Log Analytics Reader`, **Eregion Glorfindel Response** sur les groupes inscrits : toute carte réseau, tout NSG, toute règle, toute IP publique de ces groupes (§3.0) ; **Eregion Glorfindel Session Drain** sur chaque VM défendue (à la main) : toute commande en root sur elle ; sans Imladris, lire `exercises` et écrire `watch` (WC1, `watch_principal_ids`) ; dans Graph, si la watch du poste lit les identités : les mêmes quatre lectures d’IR1a, **à poser (pas posées)**, à la main : `Application.Read.All` (les applications et les principaux de service du tenant), `DelegatedPermissionGrant.Read.All` (les consentements délégués du tenant), `RoleManagement.Read.Directory` (les attributions de rôles d'annuaire, actives et éligibles), `User.Read.All` (**tout l'annuaire** des utilisateurs) | restaurer : ni Restore, ni Restore Neutralize, ni Restore Staging ; écrire sur Entra ID ; être prise en repli par un autre service (aucun repli, SEC11) ; pour l'instance d'une équipe (`Reader` seul) : écrire | 90 jours, `make pair-rotate PAIR=watch` (ROT1 : le nouveau ajouté et vérifié, puis l’ancien retiré ; la date notée sur Imladris, rappelée dans `#deploy` à J-14, J-7, J-1 et le jour même) ; `make azure-pairs-expiry` avertit à moins de 14 jours | §5 | dépôt, à la main |
| `paire-console` — la paire de la console | le poste : `.envrc` (`EREGION_CONSOLE_AZURE_CLIENT_*`) ; sur Imladris, vide (l'identité de la VM) | un secret client | la console du poste ; le téléphone par le terminal du poste (le restore du poste a sa paire à lui depuis TOT1e, `paire-poste-restore`) | `Reader`, `Log Analytics Reader`, **Eregion Glorfindel Response** et **Eregion Glorfindel Restore** sur les groupes inscrits (à la main) : avec Response, toute carte réseau, tout NSG, toute règle, toute IP publique de ces groupes ; avec Restore, désallouer, démarrer et **réécrire toute VM** du groupe (profil, disques attachés, `userData`, identité système), réécrire **tout disque**, réécrire la **configuration de tout compte de stockage** du groupe (pare-feu, clé partagée, accès public), dont le compte des flux réseau, restaurer depuis le coffre (§3.0) ; **Eregion Glorfindel Session Drain** sur chaque VM défendue (`session_drain_principals`) : toute commande en root sur elle ; **Eregion Glorfindel Restore Neutralize** sur chaque VM que le restore défend : toute commande en root sur elle ; **Eregion Glorfindel Restore Staging** sur le seul compte de transit : ses clés, donc ses données (Terraform d'Imladris) ; son id dans `GLORFINDEL_RESTORE_PRINCIPALS` et `GLORFINDEL_SERVICE_PRINCIPALS` (jamais une cible de la réponse d'identité, marqué dans les journaux), sorti de `GLORFINDEL_OWN_CALLERS` depuis FS1d ; **FS1d (#1598) : à ne garder que `Reader` et `Log Analytics Reader`, plus Restore, Restore Neutralize et Restore Staging tant que le restore n'a pas d'autre chemin (TOT1)** — Response et Session Drain se retirent, le geste dans [`operations.md`](../operations.md), « Identités Azure » ; tant qu'il n'est pas fait, l'audit de la console le dit (« still writes »), les droits du restore à part (information) ; sur Imladris, sans paire à elle, rien à retirer : l'identité est celle de la watch, l'audit le dit | Run Command hors des VM défendues et de celles que le restore défend — mais réécrire une VM et ses disques puis la démarrer vaut une commande root, sur toute VM du groupe ; les clés et les données d'un compte autre que celui de transit ; un rôle (aucune action `Microsoft.Authorization`) | 90 jours, `make pair-rotate PAIR=console`, mêmes rappels, même avertissement ; une paire vide ne fait pas échouer le restore, qui dit son identité (`Identity :`) | §5 (§1) | dépôt, à la main |
| `paire-poste-restore` — la paire du poste, sous laquelle `make bench-restore` restaure (TOT1e, #1820) | l'application `eregion-workstation-restore` dans Entra ID (Terraform d'Imladris, `workstation_restore.tf`, désactivée par défaut, `workstation_restore_enabled`) ; sa clé sur le poste de l'opérateur seul (`~/eregion-secrets/workstation-restore/restore.pem`, 0600), jamais sur Imladris, dans une image ni dans le dépôt ; ses variables dans le `.envrc` du poste (`EREGION_WORKSTATION_RESTORE_CLIENT_ID`, `EREGION_WORKSTATION_RESTORE_CERTIFICATE_PATH`), jamais dans `host.env` | un certificat, la clé tirée sur le poste (`make bench-restore-key`), la partie publique seule dans Terraform — jamais un secret dans l'état | `make bench-restore` (`scripts/bench_restore.py`, `scripts/restore_pair.py`), pour la commande `glorfindel restore` qu'il lance seulement, le secret client de la watch retiré de son environnement ; jamais la console, le bot ni Imladris | **Eregion Glorfindel Restore** sur le seul groupe du banc, avec `Reader` sur les mêmes groupes, et sur celui du coffre s'il est distinct (`restore_vault_resource_group`) : toute VM, tout disque, la configuration de tout compte de stockage de ces groupes (§3.0) ; **Restore Neutralize** sur chaque VM de `restore_vms` ; **Restore Staging** sur le seul compte de transit (sous la clé `workstation` des principaux qui restaurent) ; son object id à poser dans `GLORFINDEL_RESTORE_PRINCIPALS` (REC1), que la watch lit aussi pour nommer l'appelant d'une carte du plan de contrôle, « a principal that restores » (WHO6) | Response, Session Drain : isoler, bloquer, couper une session ; l'abonnement ; un rôle ; être prise en repli de la console, ni la console en repli d'elle (le code refuse sans elle, TOT1e) ; servir à une session de code (le script refuse) | un an : un nouveau tirage sur le poste (`make bench-restore-key`, l'ancien retiré à la main), sa partie publique reposée par Terraform ; `make bench-restore-check` dit l'empreinte et la date ; `make imladris-down` la détruit, une reconstruction donne un nouveau client id | §5 | dépôt, à la main |
| `paire-bot` — la paire du bot d'un poste | le poste : `GLORFINDEL_BOT_AZURE_CLIENT_*` ; sur Imladris, vide | un secret client | le bot du compose, et la CLI que lancent ses boutons (Restore ; Revert, une demande signée depuis FSD1) | **FS1d (#1598) : à ne garder que `Reader`, plus Restore, Restore Neutralize et Restore Staging tant que le restore n'a pas d'autre chemin (TOT1)** — Response se retire (le geste, [`operations.md`](../operations.md), « Identités Azure ») ; son id dans `GLORFINDEL_SERVICE_PRINCIPALS` (jamais une cible, marqué dans les journaux) ; jusque-là : `Reader`, **Eregion Glorfindel Response**, **Eregion Glorfindel Restore** (à la main) : les mêmes droits de groupe que la console (§3.0) — toute carte réseau, tout NSG, toute IP publique ; réécrire toute VM, tout disque, la configuration de tout compte de stockage du groupe, dont le compte des flux réseau ; **Eregion Glorfindel Restore Neutralize** sur chaque VM que le restore défend : toute commande en root sur elle ; **Eregion Glorfindel Restore Staging** sur le seul compte de transit (Terraform d'Imladris) | Session Drain : le code ne coupe pas les sessions sous son identité — mais Neutralize est Run Command, et réécrire une VM vaut une commande root sur toute VM du groupe ; les clés et les données d'un compte autre que celui de transit ; un rôle | 90 jours, `make pair-rotate PAIR=bot`, mêmes rappels | §5 (§3) | dépôt, à la main |
| `executeur-restore` — l'exécuteur de restore, son application et son principal (FS1g, #1127) | l'application `eregion-glorfindel-restore-executor` dans Entra ID (Terraform d'Imladris, `restore_executor.tf`, désactivée par défaut) ; sa clé sur l'hôte, dans `~/.eregion/restore-executor/` que seul son conteneur monte ; le conteneur `restore` du compose, et lui seul (profil `restore`) | un certificat (`EREGION_RESTORE_AZURE_CLIENT_CERTIFICATE_PATH`), la clé tirée sur l'hôte, la partie publique seule dans Terraform — jamais un secret dans l'état ; sur un poste aussi, son certificat seul (`EREGION_RESTORE_AZURE_CLIENT_ID` et `EREGION_RESTORE_AZURE_CLIENT_CERTIFICATE_PATH`, posés à la main) — jamais un secret client (CERT3, #1557) | l'exécuteur de restore (`glorfindel/restore_executor.py`), sur une demande signée de la console ou du bot, ses gardes rejouées, puis le nom de la VM tapé et le code à usage unique de l'opérateur, qu'il vérifie seul (TOT1, #685 ; éteint par défaut, `EREGION_RESTORE_QUEUE`) | **Eregion Glorfindel Restore** sur le seul groupe du banc, avec `Reader` sur les mêmes groupes, et sur celui du coffre s'il est distinct (`restore_vault_resource_group`) : toute VM, tout disque, la configuration de tout compte de stockage de ces groupes (§3.0) ; **Restore Neutralize** sur chaque VM de `restore_vms` ; **Restore Staging** sur le seul compte de transit (son object id parmi `restore_principals`) | être la watch : elle ne restaure jamais (SEC7) ; l'abonnement ; isoler, bloquer, écrire une configuration (le code n'appelle que le restore) ; démarrer quand IMDS répond à son conteneur, ou sans paire entière | le certificat se renouvelle par un nouveau tirage sur l'hôte, sa partie publique reposée par Terraform | §5 | dépôt, à la main |
| `paire-annatar` — la paire d'Annatar sur un poste | le poste : `ANNATAR_AZURE_CLIENT_*` | un secret client | les conteneurs d'Annatar et de Gothmog lancés du poste, qui y restent passifs | `Reader` sur le banc, pour valider, lister, `--dry-run`, `gothmog preflight` | écrire sur Azure (`Reader` seul) ; et, par le code, agir hors d'un Orodruin armé (un injecteur y reste passif) ; prendre `AZURE_CLIENT_*` (jamais, `x-injector`) | un an par défaut ; `az ad sp credential reset --id <appId>`, à la main : `make pair-rotate` ne la fait pas tourner | §5 | à la main |
| `operateur-ssh` — la clé SSH de l'opérateur | sa moitié privée sur le poste (ou son agent SSH, `HOST_SSH_KEY`) ; sa moitié publique sur Imladris, Orodruin et les VM du banc | la clé privée | l'opérateur, et `make` (imladris-*, orodruin-*, bench-*) ; le tunnel du poste vers la console d'Imladris (`eregion-console-tunnel.service`, MOB2), armé 12 h au plus, qui doit l'ouvrir sans demande (`BatchMode`) | un shell sur Imladris, sur Orodruin, sur une VM du banc ; leur NSG n'admet le SSH que depuis l'IP de l'opérateur (`operator_cidr`) | joindre une VM depuis une autre adresse ; servir sans la clé d'hôte attendue (§ suivante) | aucune date ; la changer passe par `admin_ssh_public_key`, dont le plan dit l'effet sur chaque VM (à relire avant l'apply) | §5 (§9) | dépôt, à la main |
| `cles-hote` — les clés d'hôte d'Imladris et d'Orodruin, épinglées | sur chaque VM ; leurs empreintes dans l'environnement de l'opérateur (`HOST_SSH_FINGERPRINT`, `ORO_SSH_FINGERPRINT`) | la clé privée d'hôte, sur la VM | le client SSH du poste (`known_host.sh`, un `known_hosts` dédié) ; le tunnel du poste (MOB2), son propre `~/.eregion/console-tunnel/known_hosts`, la seule clé de l'empreinte `HOST_SSH_FINGERPRINT`, nommée par l'unité | prouver au poste qu'il parle à la bonne VM | être remplacée sans que le poste refuse ; sans empreinte, rien ne part vers Imladris ni vers Orodruin (jamais `accept-new` ; SEC14, SEC-C) | la VM recréée, une nouvelle clé : relire l'empreinte par Azure (`make imladris-fingerprint`, `make orodruin-fingerprint` : Run Command, jamais par SSH), la poser, retirer le `known_hosts` dédié | §5 | à la main |
| `lecteur-banc` — l'identité de lecture de la session Banc (BRO1) | une application mono-tenant et son principal ; la clé sur le poste (`~/.config/eregion-banc/`, 0600) | un certificat ; la clé privée n'entre jamais dans l'état | la seule session Claude « Banc », lancée hors du dépôt | `Log Analytics Reader` sur le seul workspace du banc | écrire ; un autre workspace, le groupe, l'abonnement, Imladris ; Graph, un rôle d'annuaire ; servir à une session de code (le script refuse) | 30 jours par défaut, 90 au plus (le plan refuse plus de 91) ; `make celebrimbor-reader-key` | §8 | dépôt |
| `cle-modele` — les clés des fournisseurs du modèle | Imladris : `host.env`, puis `~/eregion/.env` (0600) ; le poste : `.envrc` ; Orodruin : `orodruin.env`, si le planificateur s'en sert | une clé d'API par fournisseur ; aucune pour Ollama | la watch seule (décisions, rapport de campagne) ; le planificateur d'Annatar | appeler l'API du modèle | entrer dans la console ou le bot (le compose ne la leur donne pas) ; décider seule : la décision passe les gardes du code | celle du fournisseur ; hors du dépôt | §4 | à la main |

### 3.4 Le banc et Entra ID

| Identité | Où elle vit | Son secret | Qui s'en sert | Ses droits | Ce qu'elle ne peut pas | Rotation, expiration | Frontière | Déclarée |
|---|---|---|---|---|---|---|---|---|
| `vm-banc-mi` — les identités managées des VM du banc | chaque VM du banc (identité système) | aucun | l'agent Azure Monitor de la VM ; une technique d'exfiltration jouée sur la VM | `Monitoring Metrics Publisher` sur la règle de collecte ; `Storage Blob Data Contributor` sur le compte d'exfiltration, pour les VM inscrites | écrire ailleurs ; une VM non inscrite n'a pas l'exfiltration | sans expiration ; part avec la VM | §5 | dépôt |
| `chaos-experiences` — les identités des expériences Chaos Studio | chaque expérience du banc (identité système) | aucun | Chaos Studio, quand Orodruin démarre l'expérience | le rôle sur mesure de G0 (lire, éteindre, démarrer) sur sa seule VM ; `Reader` sur elle pour les fautes à agent | supprimer une VM ; agir sur une autre VM que la sienne | sans expiration ; part avec l'expérience | §5 | dépôt |
| `chaos-agent` — l'identité de l'agent Chaos | une identité assignée par l'utilisateur, portée par chaque VM du bruit bénin | aucun | l'agent Chaos de la VM, pour s'authentifier auprès de Chaos Studio | aucun rôle | toute action ARM : elle ne sert qu'à authentifier l'agent auprès de Chaos Studio | sans expiration ; part avec la stack | §5 | dépôt |
| `entra-test-app` — l'identité de test du banc (IDI1) | une application mono-tenant et son principal, taguée au banc | aucun : ni secret, ni certificat, ni identifiant fédéré (une technique en ajoute un, que la règle voit) | les techniques d'identité (R2), comme cible | aucun rôle Azure, aucun rôle d'annuaire, aucun consentement | être une identité d'Eregion : la garde refuse l'identité de Glorfindel, d'Orodruin et de l'opérateur | part avec la stack, ou `entra_test_identity_enabled` remis à faux | §5 | dépôt |
| `entra-test-users` — les utilisateurs de test (IDI1b) | des membres du tenant, dans l'unité administrative restreinte du banc, l'attribut d'inscription posé | un mot de passe que personne ne connaît, dans l'état local seul | les verbes d'IR1 (désactiver, réactiver, révoquer les sessions), comme cible | aucun rôle, aucun groupe, aucune licence | se faire inscrire par l'exécuteur : `User Administrator` n'écrit ni l'attribut ni l'appartenance à l'unité restreinte (à la portée de l'unité, il peut, lui, le désactiver, réinitialiser son mot de passe, le supprimer) | tiré à l'apply, jamais montré | §5 | dépôt |
| `dir-tenant-test` — les identités de test synthétiques du **tenant dédié** (TEN2, TEN2b, #857 ; `azuread_group`/`azuread_user` `seed` d'`infra/dir-tenant`) | un groupe de sécurité et des utilisateurs natifs du tenant dédié jetable (son domaine initial), jamais le tenant réel ; posés par le module à part `infra/dir-tenant`, appliqué depuis la fenêtre B ; les utilisateurs seulement avec un mot de passe hors dépôt, comptes désactivés par défaut | un mot de passe fourni hors dépôt à l'apply (`TF_VAR_seed_password`), jamais montré ; il vit dans l'état local du module | du contexte pour les journaux d'audit du tenant dédié (une technique d'annuaire s'y voit) | aucun rôle Azure, aucun rôle d'annuaire, aucune licence | sortir du tenant dédié ; être invité (B2B) vers le tenant réel ; se connecter tant que `seed_accounts_enabled` est faux | posés à l'apply, retirés par un `seed_password` vide | §5 | dépôt |
| `dir-tenant-injector` — l'application native de l'injecteur d'annuaire, dans le **tenant dédié** (TEN2b, #857 ; `eregion-dir-injector`) | une application mono-tenant et son principal, natifs du tenant dédié jetable (un compte Microsoft séparé : aucune identité n'a accès aux deux tenants) ; posés par `infra/dir-tenant`, appliqué depuis la fenêtre B | un certificat : la clé et le PKCS#12 sans mot de passe du run (`dir-client-cert.pfx`) hors du dépôt (`~/eregion-secrets/`), puis sur Orodruin le temps d'un run (`~/.eregion-dir/dir-client-cert.pfx`, mode 600, hors de `~/runs` que montent les autres conteneurs : copié par `make orodruin-dir-cert`, par le SSH épinglé et vérifié avant l'envoi, retiré après le run par `make orodruin-dir-cert-rm`, TEN2c), monté en lecture seule dans le seul détonateur d'un run d'annuaire ; la partie publique seule dans Terraform ; aucun secret | le binaire de Stratus et le Terraform de ses techniques d'annuaire (warmup, détonation), dans le bac à sable d'Orodruin, sur un run d'annuaire (`make orodruin-stratus-dir`) | les permissions d'application de Microsoft Graph de `graph_app_permissions`, chacune consentie par une attribution : par défaut `Application.ReadWrite.OwnedBy` (**créer des applications dans le tenant dédié**, écrire celles qu'il possède) et `RoleManagement.ReadWrite.Directory` (**attribuer tout rôle d'annuaire du tenant dédié**, Administrateur général compris) ; élargir à `Application.ReadWrite.All` est la mesure du banc ; aucun rôle Azure | émettre un jeton pour le tenant réel (la frontière de tenant, structurelle) ; lire ou écrire l'abonnement du tenant dédié (aucun rôle Azure) ; servir hors d'un run d'annuaire d'Orodruin (la garde de run refuse un tenant dédié égal au réel) | le certificat, 90 jours ; sa fin posée telle quelle, 91 jours au plus après le plan ; un nouveau certificat : `make dir-tenant-apply` repose sa partie publique | §5 | dépôt |
| `executeur-identite` — l'exécuteur d'identité (IR1b) | une application mono-tenant et son principal, dans le tenant réel ; **gardée éteinte, jamais appliquée pour la 1.0** (Q9.6, 02/12, [`reponse-identite.md`](reponse-identite.md), §9.4) : la base de l'exécuteur chez un client, qui n'a qu'un tenant ; pour la 1.0, l'exécuteur vit dans le tenant de test (`dir-tenant-identity`, §3.9) | un certificat, sa clé tirée sur Imladris dans un répertoire que lui seul monte (chez un client, à fixer) ; aucun secret dans l'état | lui seul, sur une demande signée rattachée à une proposition signée par la watch, après un humain | deux permissions de Graph : `Application.ReadWrite.OwnedBy` — **créer des applications dans le tenant**, et écrire (identifiants, état) celles qu'il possède ; `User.RevokeSessions.All` — révoquer les sessions de **tout utilisateur du tenant**, que le code borne aux utilisateurs inscrits (hypothèse 4 de [`reponse-identite.md`](reponse-identite.md)) ; `Log Analytics Reader` ; `User Administrator` à la portée de l'unité du banc (y désactiver, réactiver, réinitialiser, supprimer un utilisateur) ; `Directory Readers` au tenant (lire l'annuaire) ; `Attribute Assignment Reader` sur l'ensemble Eregion ; tout désactivé par défaut | désactiver un utilisateur hors de l'unité (`User Administrator` y est borné) | la fin du certificat, chez un client, à fixer | §5 | dépôt |
| `dir-tenant-identity` — `identity`, l'exécuteur d'identité du **tenant de test** (IR1cc, IR1ci, IR1cf ; [`reponse-identite.md`](reponse-identite.md), §9.3 ; sa place : [`operations.md`](../operations.md), « L'exécuteur d'identité sur Imladris ») | une application mono-tenant et son principal, natifs du tenant de test, déclarés dans `infra/dir-tenant/identity.tf` (IR1cc, `eregion-identity`) derrière `identity_enabled`, éteint par défaut, appliqués depuis la fenêtre B ; sans propriétaire nommé ; son processus, le conteneur `eregion-identity` d'Imladris (le service `identity` du compose, profil `identity`), sur le réseau `notoken`, déclaré par IR1ci ; coupé du point de jeton par la règle `DOCKER-USER` de l'hôte (IR1cj, #1502 : posée en root par `eregion-notoken.service`, reposée chaque minute par son timer), dont la preuve est lue avant la sonde du réseau à chaque démarrage (`make imladris-identity-start`, et `deploy.sh` au redéploiement) ; il ne démarre que si le point de jeton se tait aussi depuis ce réseau au moment de cette sonde et de la garde de son entrée (`glorfindel/token_point.py`), un verdict d'un instant (IR1ck) ; rien n'arrête un `identity` déjà lancé si la règle est retirée ([`modele-de-menace.md`](modele-de-menace.md), la ligne de l'exécuteur d'identité) | un certificat, sa clé tirée sur Imladris par `make imladris-identity-certs` dans `~/.eregion/identity/` (`EREGION_IDENTITY_EXECUTOR_CERTIFICATE`), montée dans son seul conteneur ; aucune variable `AZURE_*` ni `ARM_*` ; la partie publique seule dans Terraform | à venir (IR1cd, IR1ch, IR1cf) : lui seul, sur une demande signée par la console, approuvée par la signature de l'opérateur, rattachée à une proposition signée par la watch | `Application.ReadWrite.OwnedBy` dans le tenant de test (**créer des applications dans ce tenant**, écrire celles qu'il possède : l'application cible) ; `Directory Readers` au tenant ; `Log Analytics Reader` sur le seul groupe du workspace d'audit (IR1cb vérifie au démarrage qu'il n'y tient rien d'autre : il ne peut pas écrire les étiquettes du groupe) ; seul propriétaire de l'application cible et de son principal (`dir-tenant-target`) ; son verbe : désactiver puis réactiver le principal de la cible (Q9.1) | tenu une fois IR1cf, IR1cj et IR1d livrés et déployés : émettre un jeton pour le tenant réel (la frontière de tenant) ; joindre le point de jeton d'Imladris ; agir sans la signature de l'opérateur pour un verbe lourd ; écrire sans être vue : une écriture d'Entra sous son identité sans reçu est une carte critique (IR1d) | 90 jours pour le certificat (`make imladris-identity-certs`) ; sa fin posée telle quelle, 91 jours au plus après le plan (le module refuse au-delà) ; un nouveau certificat : `make dir-tenant-apply` repose sa partie publique | §5 | dépôt |
| `dir-tenant-watch-reader` — le lecteur de la watch dans le **tenant de test** (IR1cc, IR1ci, IR1cg ; [`reponse-identite.md`](reponse-identite.md), §9.3) | une application mono-tenant et son principal, natifs du tenant de test, déclarés dans `infra/dir-tenant/watch_reader.tf` (IR1cc, `eregion-dir-reader`) derrière `watch_reader_enabled`, éteint par défaut, appliqués depuis la fenêtre B ; sans propriétaire nommé ; son certificat, dans le conteneur de la watch d'Imladris | un certificat, sa clé tirée sur Imladris par `make imladris-identity-certs` dans `~/.eregion/dir-reader/` (`EREGION_DIR_READER_CERTIFICATE`), montée dans le seul conteneur de la watch, en lecture seule ; son application, `EREGION_DIR_READER_CLIENT_ID` ; la partie publique seule dans Terraform | la watch (IR1cg, `glorfindel/providers/azure/dir_reader.py`), pour écrire le plan d'une carte du tenant de test et vérifier l'acte (`accountEnabled` relu) ; son jeton relu avant chaque lecture : le tenant de test, le lecteur, `Application.Read.All` seul | `Application.Read.All` dans le tenant de test : lire ses applications et ses principaux ; aucun rôle d'annuaire, aucun rôle Azure | tenu une fois le module appliqué et IR1cg déployé : écrire ; émettre un jeton pour le tenant réel (la frontière de tenant) ; servir si son jeton porte autre chose que le tenant de test et `Application.Read.All` | 90 jours pour le certificat (`make imladris-identity-certs`) ; sa fin posée telle quelle, 91 jours au plus après le plan (le module refuse au-delà) ; un nouveau certificat : `make dir-tenant-apply` repose sa partie publique | §5 | dépôt |
| `dir-tenant-target` — l'application cible d'`identity` dans le **tenant de test** (IR1cc ; [`reponse-identite.md`](reponse-identite.md), §9.3) | une application mono-tenant et son principal, natifs du tenant de test, déclarés dans `infra/dir-tenant/identity.tf` (`eregion-dir-target`) derrière `identity_enabled` ; le principal d'`identity` en est le seul propriétaire, de l'application et du principal ; ses étiquettes `eregion-target=dir-tenant` et `eregion-zone=bench` (la moitié d'Entra de l'inscription), son object id dans l'étiquette `eregion-identities` du groupe du workspace d'audit (la moitié d'ARM) | aucun : ni secret, ni certificat, ni identifiant fédéré ; au banc, l'opérateur y ajoute un secret depuis la fenêtre B, que la règle voit | le verbe d'`identity`, comme cible : désactiver puis réactiver son principal (Q9.1) | aucun rôle Azure, aucun rôle d'annuaire, aucune permission de Graph, aucune API exposée | être une identité d'Eregion : la liste never_target du tenant (`dir_tenant_never_target`) nomme `identity`, le lecteur, l'injecteur et le compte de la fenêtre B, jamais elle ; écrire quoi que ce soit | part avec `identity_enabled` remis à faux | §5 | dépôt |

### 3.5 GitHub, la CI, le CD

| Identité | Où elle vit | Son secret | Qui s'en sert | Ses droits | Ce qu'elle ne peut pas | Rotation, expiration | Frontière | Déclarée |
|---|---|---|---|---|---|---|---|---|
| `mainteneur-github` — le compte GitHub du mainteneur | GitHub | son compte, son jeton dans son propre terminal (jamais lu par une session) | Jonathan seul | administrer le dépôt ; créer un tag `v*` (règle du dépôt) ; publier une release, donc déployer Imladris ; changer un workflow, un secret, un environnement | rien n'est délégué de ces gestes à une session | celle de son compte ; hors du dépôt | §6 (§7) | à la main |
| `app-sessions` — l'App des sessions (`eregion-agents`) | GitHub, installée sur ce seul dépôt ; sa clé sur le poste (`~/.config/eregion-agents/`, 0600) | une clé privée RSA, dont `scripts/agent_token.py` tire un jeton d'installation d'une heure | les sessions d'agents, par les emballages de `gh` et de `git` | Contents, Pull requests et Issues en écriture — *Contents* en écriture crée, modifie et supprime une **release en brouillon** ; Actions, Checks, Commit statuses et Metadata en lecture | Workflows (une branche qui touche `.github/workflows/` est refusée à son push) ; administration, secrets, environnements, paquets ; un tag `v*`, donc publier une release : la règle du dépôt les réserve à Jonathan ; un autre dépôt | le jeton expire en une heure ; la clé se révoque dans les réglages de l'App | §7 | à la main |
| `github-token` — le jeton de chaque job (`GITHUB_TOKEN`) | chaque run de workflow | le jeton du run, qui expire avec lui | le job, et lui seul | `contents: read` par défaut, partout ; `issues: write` pour les issues de la CI rouge sur macOS, des mutants fragiles, des contre-exemples de la nuit d'invariants (NGT1) et de l'audit des dépendances ; `packages: write` et `attestations: write` pour publish seul | écrire le code, un tag, une release ; donner une écriture à un job qui ne la déclare pas (`tests/unit/test_workflows.py`) | la fin du run | §6 | dépôt |
| `publish-oidc` — la signature sans clé des images | le job publish, sur un push vers `main` de ce dépôt seul | aucun secret durable : un jeton OIDC du job, certifié par Sigstore | publish seul (`id-token: write`) | signer et attester les images de GHCR, au nom de ce workflow, sur `main`, à ce commit | signer depuis une PR, un fork, un autre ref (le job est gardé par son dépôt et son ref) | le certificat vit minutes ; chaque image a la sienne | §6 | dépôt |
| `canari` — le principal du canari azurerm (`eregion-canary`) | Entra ID ; son identifiant fédéré ne fait confiance qu'à l'environnement `canary` de ce dépôt, qui ne déploie que depuis `main` | aucun secret durable : le jeton OIDC du job, échangé contre un jeton d'Entra ID ; ses ids sont des secrets de l'environnement | le job du canari seul | `Network Contributor` sur un seul groupe, créé une fois par Jonathan (à la main). Son appid (`EREGION_RULE_CANARY_APPID`) est retiré de deux règles de la couche du client du banc, `nsg-change-outside-glorfindel` (CAN2) et `entra-sp-unusual-signin` (CAN3) : ses écritures dans son groupe et ses connexions fédérées n'y lèvent pas de carte | créer ou supprimer un groupe ; agir hors de ce groupe ; servir un autre job (son sujet nomme l'environnement) | le jeton vit minutes ; l'identifiant fédéré n'expire pas, il se retire | §6 | dépôt, à la main |

### 3.6 Discord

| Identité | Où elle vit | Son secret | Qui s'en sert | Ses droits | Ce qu'elle ne peut pas | Rotation, expiration | Frontière | Déclarée |
|---|---|---|---|---|---|---|---|---|
| `discord-bot` — le bot de Glorfindel | une application Discord ; son jeton dans le `host.env` d'Imladris (le conteneur du bot seul) | le jeton du bot | le bot, un seul par jeton ; la watch et la console ne voient que `GLORFINDEL_DISCORD_BOT=1`, jamais sa valeur | poster les cartes et leurs fils dans le salon ; ses boutons lancent la CLI (Restore, Revert) sous l'identité Azure de son conteneur | par le code, agir pour un clic hors de la liste des autorisés ; par le compose, recevoir la clé du modèle ou le jeton de la console | aucune date ; se régénère dans le portail de Discord, puis `make imladris-push` | §3 | à la main |
| `discord-autorises` — qui peut cliquer les boutons | `DISCORD_ALLOWED_USERS`, `DISCORD_ALLOWED_ROLES` : des ids Discord, dans le `host.env` (le bot, et une copie pour la watch) | aucun : des ids | le bot, qui juge chaque clic ; la watch, qui relit l'humain qu'une demande du bot nomme | un clic accepté | vides, tous les boutons refusent (fermé par défaut) | à la main, à chaque changement d'équipe | §3 | à la main |
| `discord-admin` — le compte administrateur du serveur Discord | Discord : le compte qui administre le serveur des salons d'Eregion | son compte Discord | l'opérateur, ou qui administre le serveur | donner et retirer les rôles du serveur, donc ceux de `DISCORD_ALLOWED_ROLES` : qui reçoit l'un d'eux peut cliquer **Restore** et **Revert** ; gérer les salons, leurs webhooks, les applications invitées | rien sur Azure : un clic passe encore les gardes du bot et de la CLI, sous l'identité Azure du conteneur du bot | celle de son compte ; hors du dépôt | §3 | à la main |
| `discord-webhook` — le webhook des escalades | son URL dans le `host.env` (la watch, la console) ou le `.envrc` | l'URL porte un jeton | la watch et la console. Sans bot : chaque escalade, l'annonce de chaque action prise seule et la clôture d'une coupure (JUG2b). Bot configuré mais muet (son battement absent ou de plus de 3 min, JUG2) : l'annonce d'une action prise seule, avec la mention du rôle `DISCORD_PING_ROLE`, et la clôture d'une coupure, sans mention. Bot qui bat : une annonce que le bot n'a pas postée part quand même par le webhook une fois plus vieille que 10 min (`CONFIRM_S`, `glorfindel/vm_notices.py`) — un battement forgé frais ne fait que retarder ; le reste passe par le bot | poster dans un salon, mentions comprises, pour qui tient l'URL ; Glorfindel n'y mentionne que le rôle `DISCORD_PING_ROLE` (sur un webhook Discord, par son point d'entrée propre, JUG2) | lire, cliquer | aucune date ; se recrée dans les paramètres du salon | §3 | à la main |
| `atelier-bot` — le bot Eregion de l'atelier | une application Discord ; son jeton dans les secrets du dépôt et sur le poste (`~/.config/eregion/`) | le jeton du bot, et les ids de ses salons | `notify.yml`, `roadmap.yml`, les hooks d'elrond sur le poste | le forum des lots, le message de la feuille de route, le tableau des agents | aller sur Imladris (jamais) ; être donné à l'événement d'un fork | aucune date ; se régénère dans le portail de Discord, puis les secrets | §3 (§6) | à la main |
| `atelier-webhooks` — les webhooks de l'atelier | les secrets du dépôt (CI, agents, releases) ; le webhook du salon de déploiement dans la configuration du CD d'Imladris | chaque URL porte un jeton | `notify.yml` ; le CD d'Imladris, pour le salon de déploiement seul | poster dans son salon | le webhook des releases n'est donné qu'à un événement `release` ou à la PR de version du dépôt | aucune date ; se recrée dans les paramètres du salon | §3 (§6) | à la main |

### 3.7 Les clés et jetons d'Eregion

| Identité | Où elle vit | Son secret | Qui s'en sert | Ses droits | Ce qu'elle ne peut pas | Rotation, expiration | Frontière | Déclarée |
|---|---|---|---|---|---|---|---|---|
| `console-jeton` — le jeton de la console | `EREGION_CONSOLE_TOKEN` (ou son ancien nom) dans le `host.env`, sinon tiré au premier démarrage dans `~/.eregion/console/`, que seul son service monte | le jeton ; puis un cookie de session de 12 heures | l'opérateur, par le tunnel SSH (le poste, le téléphone) | chaque route de la console : voir, approuver, demander un exercice | servir sous un nom qui n'est pas de la boucle locale, hors `EREGION_CONSOLE_HOSTS` ; être lu par la watch ou le bot | à la main : le changer, redémarrer ; après la perte du téléphone | §1 | code |
| `cle-watch` — la clé Ed25519 de la watch | sa moitié privée dans `~/.eregion/watch-key/` (0600), monté par la watch seule ; sa moitié publique épinglée chez les injecteurs et la console (`EREGION_WATCH_KEY`) | la moitié privée | la watch, qui signe son battement et ses détections | faire croire aux injecteurs qu'une watch vit (V1) et ce qu'elle détecte | signer depuis un autre conteneur ; être crue d'une autre clé, ou rejouée | à la main : effacer, laisser la watch en tirer une, réépingler (`make imladris-watch-key`) | §5 (§2) | code |
| `cles-file` — les clés de la file d'actions (FS1) | la console (`~/.eregion/console`) et le bot (`~/.eregion/bot`), chacun la sienne ; leurs moitiés publiques épinglées chez la watch (`EREGION_QUEUE_KEYS`) | les moitiés privées | la console et le bot, qui signent chaque demande | déposer une demande que la watch juge et exécute | être crue dans le répertoire de l'autre ; exécuter elle-même | à la main : retirer, redémarrer, réépingler (`make imladris-queue-keys`) | §2 | code |
| `cle-harnais` — la clé de l'attestation du harnais (SEC19) | sa moitié privée sur le poste (`cosign.key`, tirée par `make harness-key`) ; sa moitié publique dans le `.env` d'Imladris (`EREGION_HARNESS_KEY`), lue par le CD seul | la clé privée cosign | le mainteneur, qui signe l'attestation d'un nouveau verrou ; le CD, qui la vérifie | faire accepter au CD une release qui change `requirements/glorfindel.txt` | entrer dans un conteneur ou dans le dépôt ; signer d'une autre clé | `make harness-key` dans un autre répertoire, la nouvelle ligne poussée, l'attestation re-signée ; révoquer : vider la variable | §6 | code |
| `cle-operateur` — la clé Ed25519 de l'opérateur (IR1ch, [`reponse-identite.md`](reponse-identite.md), §9.13) | sa moitié privée sur le poste seul (`~/.eregion/operator/operator_ed25519`, tirée par `make operator-key`, jamais sur Imladris), chiffrée par sa phrase de passe ; sa moitié publique épinglée chez `identity` seul (`EREGION_OPERATOR_KEY`, le `host.env` d'Imladris) | la moitié privée, et sa phrase | l'opérateur, qui approuve un verbe lourd d'identité (`make identity-act`) ; `identity`, qui vérifie l'approbation | avec le nom de la cible tapé, approuver une demande de la console, une fois, par son empreinte, 5 minutes | être tirée ou servir sur Imladris, dans une session d'agent ou sans terminal ; être ouverte sans sa phrase ; approuver une autre demande, ou rejouée ; agir elle-même | à la main : effacer la clé du poste, `make operator-key` (une phrase neuve), réépingler sa ligne (`make imladris-push` ; l'ancienne : `unknown_key`) ; révoquer : vider la variable | §7 (§5) | code |
| `cle-identity` — la clé Ed25519 d'`identity`, qui signe ses reçus (IR1cf ; crue par la watch depuis IR1d, [`reponse-identite.md`](reponse-identite.md), §9.17 ; lue par la console depuis IR1ce, §9.14) | sa moitié privée dans `~/.eregion/identity/identity_ed25519` (0600) sur Imladris, tirée au premier démarrage d'`identity`, montée chez lui seul ; sa moitié publique épinglée chez la watch et chez la console (`EREGION_IDENTITY_KEY`, le `host.env` d'Imladris), jamais chez `identity` lui-même | la moitié privée | `identity`, qui signe le reçu et le statut de chaque demande (`runs/identity/`, domaine `eregion.identity-executor/1`) ; la watch, qui accorde chaque écriture d'Entra sous l'identité d'`identity` à son reçu ; la console, qui les vérifie avant de dire l'état d'une demande sur la carte | faire passer une écriture d'`identity` pour juste : un reçu `done` du même verbe et du même principal, dans sa fenêtre, tait sa carte ; dire ce qu'`identity` a fait d'une demande : reçue, faite, refusée, et pourquoi | être crue sous un autre domaine (une autre clé d'Eregion) ; couvrir deux écritures d'un reçu ; être crue de la watch sans être épinglée (chaque écriture une carte) ; signer une demande, une approbation ou une action ; être crue de la console sans être épinglée (sans `EREGION_IDENTITY_KEY` lisible, la console ne croit aucun reçu et le dit) | à la main : effacer la clé, laisser `identity` en tirer une, réépingler sa ligne (`make imladris-identity-key`, puis `make imladris-push` ; `host_env.py --check` refuse une clé illisible) ; révoquer : vider la variable (chaque écriture une carte) | §5 (§2) | code |
| `cle-restore` — la clé Ed25519 de l'exécuteur de restore, qui signe ses reçus (FS1g ; crue par la watch depuis TOT1, AL1) | sa moitié privée dans `~/.eregion/restore-executor/restore_ed25519` (0600), tirée au premier démarrage de l'exécuteur, montée chez lui seul ; sa moitié publique épinglée chez la watch (`EREGION_RESTORE_KEY`, le `host.env` d'Imladris), jamais chez l'exécuteur lui-même | la moitié privée | l'exécuteur, qui signe le reçu et le statut de chaque demande (`runs/restore/`, domaine de l'exécuteur) ; la watch, qui n'écarte une écriture de l'exécuteur au journal d'activité qu'à un reçu signé de cette clé pour la VM approuvée (nom et code), dans sa fenêtre | faire passer une écriture de restore de l'exécuteur pour juste : une opération de restore déclarée, sur la VM approuvée, de 120 s avant l'approbation à 300 s après le dernier reçu (une heure au plus) | être crue sous un autre domaine ; écarter une écriture sur une autre VM, d'une autre opération ou hors de sa fenêtre ; être crue de la watch sans être épinglée (chaque écriture de l'exécuteur une carte critique) ; signer une demande | à la main : effacer la clé, laisser l'exécuteur en tirer une, réépingler sa ligne (`make imladris-restore-key`, puis `make imladris-push`) ; révoquer : vider la variable (chaque écriture une carte critique) | §5 (§2) | code |
| `totp` — le secret à usage unique du restore (TOT1, #685) | `~/.eregion/restore-executor/otp.json` (0600) à côté de l'exécuteur, que lui seul monte, et l'application d'authentification de l'opérateur ; jamais chez la console, le bot ou la watch, jamais dans un argument, un fichier du poste, un journal, Discord | un secret TOTP de 160 bits (RFC 6238, SHA-1, 6 chiffres, 30 s), tiré sur le poste par `make restore-code` ou `make imladris-restore-code`, montré une fois (un QR code), confirmé par un code tapé | l'opérateur, au restore depuis la console ou le bot (le nom de la VM tapé et le code, portés tels quels dans la demande signée) ; l'exécuteur, qui seul les vérifie | avec le nom tapé, le second facteur d'un restore depuis un bouton : un code vaut une fois, pour le restore seul | servir deux fois ; valoir pour une autre action ; être deviné : 3 mauvais codes en 15 min verrouillent la VM, 5 tous les restores, 20 en 24 h tous jusqu'à un nouveau secret ; sans secret posé, chaque restore depuis un bouton est refusé, et le dit | la même cible tire un nouveau secret : l'ancien ne vaut plus, ses verrous non plus (rotation, perte, téléphone changé) | §1 (§9) | code |

### 3.8 Le téléphone et le réseau privé

| Identité | Où elle vit | Son secret | Qui s'en sert | Ses droits | Ce qu'elle ne peut pas | Rotation, expiration | Frontière | Déclarée |
|---|---|---|---|---|---|---|---|---|
| `telephone-cle` — la clé SSH du téléphone | la puce sécurisée du téléphone, non exportable ; sa moitié publique dans l'`authorized_keys` du poste | la clé, débloquée par biométrie | l'opérateur, son téléphone déverrouillé | un terminal sur le poste, **sous l'utilisateur du poste** : avec lui son `az login`, ses paires (si `.envrc` est chargé), sa clé SSH vers Imladris et Orodruin, la clé de l'App des sessions ; et une redirection locale vers `127.0.0.1:7007` seule (la console, par le tunnel du poste) | un mot de passe, une autre redirection, un agent, une socket ; joindre Imladris ou Orodruin depuis le téléphone (depuis le terminal du poste, oui : c'est l'opérateur) | à la main : retirer sa ligne d'`authorized_keys`, ou l'appareil du tailnet | §9 | à la main |
| `tailscale` — le compte Tailscale et la règle d'accès | le compte de l'opérateur, avec MFA ; la règle collée dans sa console d'administration (le modèle : `infra/poste/tailscale-acl.hujson`) | la session du compte ; la clé de chaque appareil | le téléphone et le poste | le téléphone vers le port 22 du poste, rien d'autre ; Tailscale SSH fermé | admettre un autre appareil, un autre port ; entrer sans la clé du téléphone | celle des appareils de Tailscale, un réglage de son compte (hors du dépôt) | §9 | à la main |

### 3.9 Prévues

Marquées comme telles : rien ne les déclare encore. Chacune dit le lot qui la posera.

| Identité | Où elle vit | Son secret | Qui s'en sert | Ses droits | Ce qu'elle ne peut pas | Rotation, expiration | Frontière | Déclarée |
|---|---|---|---|---|---|---|---|---|
| `graph-dediee` — l'identité Graph dédiée (0.6.2) | à fixer à la 0.6.2 ; jamais l'identité d'Imladris | à fixer | la lecture des appartenances aux groupes, pour la levée de la probation ([`levee-probation.md`](levee-probation.md), Q11) | des lectures de Graph, à fixer | écrire ; être l'identité de la watch ou de la VM | à fixer | §5 | prévue |

---

## 4. D'où vient chaque ligne

Le registre : chaque déclaration du dépôt, et les lignes de la matrice qu'elle nourrit. `scripts/identity_map.py` la tire du dépôt et la compare à ce tableau ; `tests/unit/test_identity_map.py` échoue :
- si une déclaration n'a pas sa ligne ici — un rôle de `infra/identities/` ; une ressource Terraform (`.tf` ou `.tf.json`) qui est une identité ou un droit : une attribution ou une définition de rôle, de tout type qui le dit (`role_assignment`, `role_definition` : azurerm, azuread, PIM, Cosmos DB…), une identité assignée, un identifiant fédéré, une politique d'accès d'un coffre de clés, une ressource azapi de type `Microsoft.Authorization/roleAssignments` ou `roleDefinitions`, toute ressource `azuread_*` ; une ressource qui porte un bloc `identity`, `admin_ssh_key` ou `access_policy`, `dynamic` ou non, à toute profondeur, ou un `admin_password` ; une étiquette de ressource avec ou sans guillemets ; une variable d'identité du compose ou d'un fichier d'environnement d'exemple ; un secret (`secrets.X`, `secrets['X']`), un `secrets: inherit` ou une permission d'écriture d'un workflow (`.yml`, `.yaml`) ;
- si **le rôle, la portée ou le principal d'une attribution change** : la clé d'une attribution (toute ressource dont le type contient `role_assignment`) porte son rôle, l'expression de sa portée et celle de son principal (`… [<rôle> @ <portée> → <principal>]`) ; une clé changée est une déclaration nouvelle, sans sa ligne ;
- si **les actions d'un rôle**, dans les tableaux de §3.0 (`| **<rôle>** | `<action>` |`), ne sont pas exactement celles de son fichier de `infra/identities/` (Actions et DataActions) ou de sa définition Terraform (`actions`, `data_actions`, le joker `"*"` compris), rôle par rôle : une action ajoutée à un rôle échoue, même nommée ailleurs ;
- si une NotAction, une permission de Graph ou un rôle d'annuaire qu'un `.tf` nomme **n'est nommé nulle part dans la matrice** (§3, entre accents graves) ;
- si une ligne d'ici ne vit plus dans le dépôt, ou nomme une ligne absente de la matrice ;
- si une ligne `dépôt` de la matrice n'est nourrie par aucune déclaration, ou une ligne `prévue` l'est déjà ;
- si un rôle n'est nommé sur aucune de ses lignes, si une ligne n'a pas ses neuf colonnes ou sa frontière.

Une **variable d'identité** : un nom qui dit un principal, un identifiant, un secret, une clé ou la portée d'un droit (`CLIENT_ID`, `SECRET`, `PASSWORD`, `TENANT_ID`, `OBJECT_ID`, `_TOKEN`, `API_KEY`, `_KEY`, `_KEYS`, `SAS`, `CONNECTION_STRING`, `FINGERPRINT`, `CERT`, `WEBHOOK`, `ALLOWED_USERS`, `ALLOWED_ROLES`, `PRINCIPAL`, `IDENTIT`, `OWN_CALLERS`, `APPID`, `APP_ID`, `AUTHKEY`, `PASSPHRASE`, `CREDENTIAL`, `_PAIR`, `_SCOPE` ; lue dans le compose sous ses deux formes, `KEY: valeur` et `- KEY=valeur` ; `IDENTITY_VAR` dans le script).

### Les rôles

| Déclaration | Lignes |
|---|---|
| `infra/identities/glorfindel-response.json` | `imladris-mi`, `paire-watch`, `paire-console`, `paire-bot` |
| `infra/identities/glorfindel-session-drain.json` | `imladris-mi`, `paire-watch`, `paire-console` |
| `infra/identities/glorfindel-restore.json` | `paire-console`, `paire-bot`, `paire-poste-restore` |
| `infra/identities/glorfindel-restore-neutralize.json` | `paire-console`, `paire-bot`, `paire-poste-restore` |
| `infra/identities/glorfindel-restore-staging.json` | `paire-console`, `paire-bot`, `paire-poste-restore` |

### Terraform : Imladris (`infra/glorfindel-host/`)

| Déclaration | Lignes |
|---|---|
| `infra/glorfindel-host:azurerm_linux_virtual_machine.host#identity` | `imladris-mi` |
| `infra/glorfindel-host:azurerm_linux_virtual_machine.host#admin_ssh_key` | `operateur-ssh` |
| `infra/glorfindel-host:azurerm_role_assignment.bench_reader [Reader @ data.azurerm_resource_group.bench → azurerm_linux_virtual_machine.host.identity[0].principal_id]` | `imladris-mi` |
| `infra/glorfindel-host:azurerm_role_assignment.bench_logs_reader [Log Analytics Reader @ data.azurerm_log_analytics_workspace.bench → azurerm_linux_virtual_machine.host.identity[0].principal_id]` | `imladris-mi` |
| `infra/glorfindel-host:azurerm_role_assignment.session_drain [Eregion Glorfindel Session Drain @ each.value → azurerm_linux_virtual_machine.host.identity[0].principal_id]` | `imladris-mi` |
| `infra/glorfindel-host:azuread_app_role_assignment.watch_audit_log [data.azuread_service_principal.watch_audit_log_msgraph[0].app_role_ids[each.value] @ data.azuread_service_principal.watch_audit_log_msgraph[0].object_id → azurerm_linux_virtual_machine.host.identity[0].principal_id]` | `imladris-mi` |
| `infra/glorfindel-host:azurerm_role_assignment.flow_blobs_reader [Storage Blob Data Reader @ data.azurerm_resources.flow_blobs[0].resources[0] → azurerm_linux_virtual_machine.host.identity[0].principal_id]` | `imladris-mi` |
| `infra/glorfindel-host:azurerm_role_assignment.session_drain_principals [Eregion Glorfindel Session Drain @ data.azurerm_virtual_machine.session_drain[each.value.vm] → each.value.principal]` | `paire-console` |
| `infra/glorfindel-host:azurerm_role_assignment.restore_neutralize [Eregion Glorfindel Restore Neutralize @ data.azurerm_virtual_machine.restore[each.value.vm] → each.value.principal]` | `paire-console`, `paire-bot`, `executeur-restore`, `paire-poste-restore` |
| `infra/glorfindel-host:azurerm_role_assignment.restore_staging [Eregion Glorfindel Restore Staging @ data.azurerm_resources.restore_staging[0].resources[0] → each.value]` | `paire-console`, `paire-bot`, `executeur-restore`, `paire-poste-restore` |
| `infra/glorfindel-host:azuread_application.restore_executor` | `executeur-restore` |
| `infra/glorfindel-host:azuread_service_principal.restore_executor` | `executeur-restore` |
| `infra/glorfindel-host:azuread_application_certificate.restore_executor` | `executeur-restore` |
| `infra/glorfindel-host:azurerm_role_assignment.restore_executor_restore [Eregion Glorfindel Restore @ each.value → azuread_service_principal.restore_executor[0].object_id]` | `executeur-restore` |
| `infra/glorfindel-host:azurerm_role_assignment.restore_executor_reader [Reader @ each.value → azuread_service_principal.restore_executor[0].object_id]` | `executeur-restore` |
| `infra/glorfindel-host:azuread_application.workstation_restore` | `paire-poste-restore` |
| `infra/glorfindel-host:azuread_service_principal.workstation_restore` | `paire-poste-restore` |
| `infra/glorfindel-host:azuread_application_certificate.workstation_restore` | `paire-poste-restore` |
| `infra/glorfindel-host:azurerm_role_assignment.workstation_restore_restore [Eregion Glorfindel Restore @ each.value → azuread_service_principal.workstation_restore[0].object_id]` | `paire-poste-restore` |
| `infra/glorfindel-host:azurerm_role_assignment.workstation_restore_reader [Reader @ each.value → azuread_service_principal.workstation_restore[0].object_id]` | `paire-poste-restore` |
| `infra/glorfindel-host:azuread_application.identity_executor` | `executeur-identite` |
| `infra/glorfindel-host:azuread_service_principal.identity_executor` | `executeur-identite` |
| `infra/glorfindel-host:azuread_app_role_assignment.identity_executor [data.azuread_service_principal.identity_executor_msgraph[0].app_role_ids[each.value] @ data.azuread_service_principal.identity_executor_msgraph[0].object_id → azuread_service_principal.identity_executor[0].object_id]` | `executeur-identite` |
| `infra/glorfindel-host:azuread_application_certificate.identity_executor` | `executeur-identite` |
| `infra/glorfindel-host:azurerm_role_assignment.identity_executor_logs_reader [Log Analytics Reader @ data.azurerm_log_analytics_workspace.bench → azuread_service_principal.identity_executor[0].object_id]` | `executeur-identite` |

### Terraform : Orodruin (`infra/orodruin/`)

| Déclaration | Lignes |
|---|---|
| `infra/orodruin:azurerm_linux_virtual_machine.host#identity` | `orodruin-mi` |
| `infra/orodruin:azurerm_linux_virtual_machine.host#admin_ssh_key` | `operateur-ssh` |
| `infra/orodruin:azurerm_role_definition.injector_read` | `orodruin-mi` |
| `infra/orodruin:azurerm_role_definition.injector_vm` | `orodruin-mi` |
| `infra/orodruin:azurerm_role_definition.injector_chaos` | `orodruin-mi` |
| `infra/orodruin:azurerm_role_definition.contract_reader` | `orodruin-mi` |
| `infra/orodruin:azurerm_role_assignment.bench_reader [azurerm_role_definition.injector_read @ data.azurerm_resource_group.bench → azurerm_linux_virtual_machine.host.identity[0].principal_id]` | `orodruin-mi` |
| `infra/orodruin:azurerm_role_assignment.vm_injector [azurerm_role_definition.injector_vm @ each.value → azurerm_linux_virtual_machine.host.identity[0].principal_id]` | `orodruin-mi` |
| `infra/orodruin:azurerm_role_assignment.experiment_injector [azurerm_role_definition.injector_chaos @ each.value → azurerm_linux_virtual_machine.host.identity[0].principal_id]` | `orodruin-mi` |
| `infra/orodruin:azurerm_role_assignment.bench_logs_reader [Log Analytics Reader @ data.azurerm_log_analytics_workspace.bench → azurerm_linux_virtual_machine.host.identity[0].principal_id]` | `orodruin-mi` |
| `infra/orodruin:azurerm_role_assignment.contract_reader [azurerm_role_definition.contract_reader[0] @ data.azurerm_subscription.current → azurerm_linux_virtual_machine.host.identity[0].principal_id]` | `orodruin-mi` |
| `infra/orodruin:azurerm_role_assignment.channel_writer [Storage Blob Data Contributor @ azurerm_storage_container.exercises → azurerm_linux_virtual_machine.host.identity[0].principal_id]` | `orodruin-mi` |
| `infra/orodruin:azurerm_role_assignment.watch_channel_reader [Storage Blob Data Reader @ azurerm_storage_container.watch → azurerm_linux_virtual_machine.host.identity[0].principal_id]` | `orodruin-mi` |
| `infra/orodruin:azuread_app_role_assignment.graph_read [data.azuread_service_principal.msgraph[0].app_role_ids[each.value] @ data.azuread_service_principal.msgraph[0].object_id → azurerm_linux_virtual_machine.host.identity[0].principal_id]` | `orodruin-mi` |
| `infra/orodruin:azurerm_role_definition.drill_autostart` | `orodruin-reveil-mi` |
| `infra/orodruin:azurerm_role_assignment.drill_autostart [azurerm_role_definition.drill_autostart @ azurerm_linux_virtual_machine.host → local.autostart_outputs.principalId.value]` | `orodruin-reveil-mi` |
| `infra/orodruin:azurerm_role_definition.stratus_closed` | `stratus` |
| `infra/orodruin:azurerm_role_assignment.stratus_closed [azurerm_role_definition.stratus_closed[0] @ /subscriptions/${terraform_data.stratus_guard.output} → var.stratus_principal_id]` | `stratus` |
| `infra/orodruin:azurerm_role_definition.stratus_contract_reader` | `orodruin-mi` |
| `infra/orodruin:azurerm_role_assignment.stratus_contract_reader [azurerm_role_definition.stratus_contract_reader[0] @ /subscriptions/${terraform_data.stratus_guard.output} → azurerm_linux_virtual_machine.host.identity[0].principal_id]` | `orodruin-mi` |
| `infra/orodruin:azuread_application_federated_identity_credential.stratus_from_orodruin` | `stratus` |
| `infra/orodruin:azurerm_role_assignment.channel_operator [Storage Blob Data Contributor @ azurerm_storage_container.exercises → data.azurerm_client_config.operator.object_id]` | `operateur-az` |
| `infra/orodruin:azurerm_role_assignment.channel_watch_reader [Storage Blob Data Reader @ azurerm_storage_container.exercises → var.watch_principal_id]` | `imladris-mi` |
| `infra/orodruin:azurerm_role_assignment.watch_channel_writer [Storage Blob Data Contributor @ azurerm_storage_container.watch → var.watch_principal_id]` | `imladris-mi` |
| `infra/orodruin:azurerm_role_assignment.channel_station_watch_reader [Storage Blob Data Reader @ azurerm_storage_container.exercises → each.value]` | `paire-watch` |
| `infra/orodruin:azurerm_role_assignment.watch_channel_station_writer [Storage Blob Data Contributor @ azurerm_storage_container.watch → each.value]` | `paire-watch` |

### Terraform : le tenant de test dédié (`infra/dir-tenant/`)

Un module à part (TEN2b, #857), appliqué depuis la fenêtre B, dans le seul tenant dédié. La délégation Lighthouse qu'il pose (`azurerm_lighthouse_definition.watch_reader` : `Log Analytics Reader` à l'identité de la watch, sur le groupe du workspace d'audit) n'est pas d'un type que le registre lit : elle est dite sur la ligne `imladris-mi`. `identity`, sa cible et le lecteur de la watch (IR1cc : `identity.tf`, `watch_reader.tf`) y sont déclarés, chacun derrière son drapeau, éteint par défaut.

| Déclaration | Lignes |
|---|---|
| `infra/dir-tenant:azuread_application.injector` | `dir-tenant-injector` |
| `infra/dir-tenant:azuread_service_principal.injector` | `dir-tenant-injector` |
| `infra/dir-tenant:azuread_application_certificate.injector` | `dir-tenant-injector` |
| `infra/dir-tenant:azuread_app_role_assignment.graph_write [data.azuread_service_principal.msgraph.app_role_ids[each.value] @ data.azuread_service_principal.msgraph.object_id → azuread_service_principal.injector.object_id]` | `dir-tenant-injector` |
| `infra/dir-tenant:azuread_application.identity` | `dir-tenant-identity` |
| `infra/dir-tenant:azuread_service_principal.identity` | `dir-tenant-identity` |
| `infra/dir-tenant:azuread_application_certificate.identity` | `dir-tenant-identity` |
| `infra/dir-tenant:azuread_app_role_assignment.identity_graph [data.azuread_service_principal.msgraph.app_role_ids["Application.ReadWrite.OwnedBy"] @ data.azuread_service_principal.msgraph.object_id → azuread_service_principal.identity[0].object_id]` | `dir-tenant-identity` |
| `infra/dir-tenant:azuread_directory_role.directory_readers` | `dir-tenant-identity` |
| `infra/dir-tenant:azuread_directory_role_assignment.identity_directory_readers [azuread_directory_role.directory_readers[0].template_id @ / → azuread_service_principal.identity[0].object_id]` | `dir-tenant-identity` |
| `infra/dir-tenant:azurerm_role_assignment.identity_log_reader [Log Analytics Reader @ azurerm_resource_group.audit → azuread_service_principal.identity[0].object_id]` | `dir-tenant-identity` |
| `infra/dir-tenant:azuread_application.identity_target` | `dir-tenant-target` |
| `infra/dir-tenant:azuread_service_principal.identity_target` | `dir-tenant-target` |
| `infra/dir-tenant:azuread_application.watch_reader` | `dir-tenant-watch-reader` |
| `infra/dir-tenant:azuread_service_principal.watch_reader` | `dir-tenant-watch-reader` |
| `infra/dir-tenant:azuread_application_certificate.watch_reader` | `dir-tenant-watch-reader` |
| `infra/dir-tenant:azuread_app_role_assignment.watch_reader_graph [data.azuread_service_principal.msgraph.app_role_ids["Application.Read.All"] @ data.azuread_service_principal.msgraph.object_id → azuread_service_principal.watch_reader[0].object_id]` | `dir-tenant-watch-reader` |
| `infra/dir-tenant:azuread_group.seed` | `dir-tenant-test` |
| `infra/dir-tenant:azuread_user.seed` | `dir-tenant-test` |

### Terraform : le banc et Entra ID (`infra/terraform/`)

| Déclaration | Lignes |
|---|---|
| `infra/terraform:azurerm_linux_virtual_machine.baseline#identity` | `vm-banc-mi`, `chaos-agent` |
| `infra/terraform:azurerm_linux_virtual_machine.multinic#identity` | `vm-banc-mi` |
| `infra/terraform:azurerm_linux_virtual_machine.sharednsg#identity` | `vm-banc-mi` |
| `infra/terraform:azurerm_linux_virtual_machine.ephemeral#identity` | `vm-banc-mi` |
| `infra/terraform:azurerm_linux_virtual_machine.baseline#admin_ssh_key` | `operateur-ssh` |
| `infra/terraform:azurerm_linux_virtual_machine.multinic#admin_ssh_key` | `operateur-ssh` |
| `infra/terraform:azurerm_linux_virtual_machine.sharednsg#admin_ssh_key` | `operateur-ssh` |
| `infra/terraform:azurerm_linux_virtual_machine.ephemeral#admin_ssh_key` | `operateur-ssh` |
| `infra/terraform:azurerm_role_assignment.ama_dcr [Monitoring Metrics Publisher @ azurerm_monitor_data_collection_rule.celebrimbor → azurerm_linux_virtual_machine.baseline[each.key].identity[0].principal_id]` | `vm-banc-mi` |
| `infra/terraform:azurerm_role_assignment.multinic_ama_dcr [Monitoring Metrics Publisher @ azurerm_monitor_data_collection_rule.celebrimbor → azurerm_linux_virtual_machine.multinic[0].identity[0].principal_id]` | `vm-banc-mi` |
| `infra/terraform:azurerm_role_assignment.sharednsg_ama_dcr [Monitoring Metrics Publisher @ azurerm_monitor_data_collection_rule.celebrimbor → azurerm_linux_virtual_machine.sharednsg[each.key].identity[0].principal_id]` | `vm-banc-mi` |
| `infra/terraform:azurerm_role_assignment.ephemeral_ama_dcr [Monitoring Metrics Publisher @ data.azurerm_monitor_data_collection_rule.ephemeral_bench[0] → azurerm_linux_virtual_machine.ephemeral[each.key].identity[0].principal_id]` | `vm-banc-mi` |
| `infra/terraform:azurerm_role_assignment.vm_storage_exfil [Storage Blob Data Contributor @ azurerm_storage_account.exfil → azurerm_linux_virtual_machine.baseline[each.key].identity[0].principal_id]` | `vm-banc-mi` |
| `infra/terraform:azurerm_role_assignment.flows_operator_reader [Storage Blob Data Reader @ azurerm_storage_account.flows → data.azurerm_client_config.operator.object_id]` | `operateur-az` |
| `infra/terraform:azurerm_chaos_studio_experiment.shutdown#identity` | `chaos-experiences` |
| `infra/terraform:azurerm_chaos_studio_experiment.disk#identity` | `chaos-experiences` |
| `infra/terraform:azurerm_chaos_studio_experiment.cpu#identity` | `chaos-experiences` |
| `infra/terraform:azurerm_chaos_studio_experiment.restart#identity` | `chaos-experiences` |
| `infra/terraform:azurerm_role_definition.chaos_vm_shutdown` | `chaos-experiences` |
| `infra/terraform:azurerm_role_assignment.chaos_vm_shutdown [azurerm_role_definition.chaos_vm_shutdown[0] @ azurerm_linux_virtual_machine.baseline[each.key] → azurerm_chaos_studio_experiment.shutdown[each.key].identity[0].principal_id]` | `chaos-experiences` |
| `infra/terraform:azurerm_role_assignment.chaos_disk_read [Reader @ azurerm_linux_virtual_machine.baseline[each.key] → azurerm_chaos_studio_experiment.disk[each.key].identity[0].principal_id]` | `chaos-experiences` |
| `infra/terraform:azurerm_role_assignment.chaos_cpu_read [Reader @ azurerm_linux_virtual_machine.baseline[each.key] → azurerm_chaos_studio_experiment.cpu[each.key].identity[0].principal_id]` | `chaos-experiences` |
| `infra/terraform:azurerm_role_assignment.chaos_restart [azurerm_role_definition.chaos_vm_shutdown[0] @ azurerm_linux_virtual_machine.baseline[each.key] → azurerm_chaos_studio_experiment.restart[each.key].identity[0].principal_id]` | `chaos-experiences` |
| `infra/terraform:azurerm_user_assigned_identity.chaos_agent` | `chaos-agent` |
| `infra/terraform:azuread_application.bench_reader` | `lecteur-banc` |
| `infra/terraform:azuread_service_principal.bench_reader` | `lecteur-banc` |
| `infra/terraform:azuread_application_certificate.bench_reader` | `lecteur-banc` |
| `infra/terraform:azurerm_role_assignment.bench_reader [local.bench_reader_role @ azurerm_log_analytics_workspace.celebrimbor → azuread_service_principal.bench_reader[0].object_id]` | `lecteur-banc` |
| `infra/terraform:azuread_application.bench_test` | `entra-test-app` |
| `infra/terraform:azuread_service_principal.bench_test` | `entra-test-app` |
| `infra/terraform:azuread_user.bench_test` | `entra-test-users` |
| `infra/terraform:azuread_administrative_unit_member.bench_test` | `entra-test-users` |
| `infra/terraform:azuread_directory_role_assignment.identity_executor [local.entra_role_templates[each.value.role] @ each.value.scope → var.entra_identity_executor_object_id]` | `executeur-identite` |

### L'environnement (le compose, `host.env.example`, `orodruin.env.example`, `.envrc.example`, `team.env.example`)

| Déclaration | Lignes |
|---|---|
| `env:AZURE_CLIENT_ID` | `paire-watch`, `paire-console`, `paire-bot`, `paire-annatar`, `paire-poste-restore` |
| `env:AZURE_CLIENT_SECRET` | `paire-watch`, `paire-console`, `paire-bot`, `paire-annatar` |
| `env:AZURE_TENANT_ID` | `paire-watch`, `paire-console`, `paire-bot`, `paire-annatar`, `paire-poste-restore` |
| `env:GLORFINDEL_AZURE_CLIENT_ID` | `paire-watch` |
| `env:GLORFINDEL_AZURE_CLIENT_SECRET` | `paire-watch` |
| `env:EREGION_CONSOLE_AZURE_CLIENT_ID` | `paire-console` |
| `env:EREGION_CONSOLE_AZURE_CLIENT_SECRET` | `paire-console` |
| `env:GLORFINDEL_BOT_AZURE_CLIENT_ID` | `paire-bot` |
| `env:GLORFINDEL_BOT_AZURE_CLIENT_SECRET` | `paire-bot` |
| `env:EREGION_RESTORE_AZURE_CLIENT_ID` | `executeur-restore` |
| `env:EREGION_RESTORE_AZURE_CLIENT_CERTIFICATE_PATH` | `executeur-restore` |
| `env:EREGION_WORKSTATION_RESTORE_CLIENT_ID` | `paire-poste-restore` |
| `env:EREGION_WORKSTATION_RESTORE_CERTIFICATE_PATH` | `paire-poste-restore` |
| `env:AZURE_CLIENT_CERTIFICATE_PATH` | `executeur-restore`, `paire-poste-restore` |
| `env:GLORFINDEL_AZURE_PAIR` | `paire-console`, `paire-bot` |
| `env:GLORFINDEL_OWN_CALLERS` | `paire-watch` |
| `env:GLORFINDEL_SERVICE_PRINCIPALS` | `paire-console`, `paire-bot` |
| `env:GLORFINDEL_RESTORE_PRINCIPALS` | `paire-console`, `paire-bot`, `paire-poste-restore` |
| `env:ANNATAR_AZURE_CLIENT_ID` | `paire-annatar` |
| `env:ANNATAR_AZURE_CLIENT_SECRET` | `paire-annatar` |
| `env:EREGION_CHANNEL_SCOPE` | `orodruin-mi` |
| `env:EREGION_WATCH_CHANNEL_SCOPE` | `orodruin-mi` |
| `env:EREGION_TENANT_ID` | `orodruin-mi`, `dir-tenant-identity`, `dir-tenant-watch-reader` |
| `env:EREGION_OPERATOR_OBJECT_ID` | `operateur-az` |
| `env:EREGION_PROTECTED_IDENTITIES` | `orodruin-mi`, `imladris-mi`, `paire-watch`, `executeur-identite` |
| `env:EREGION_ORODRUIN_PRINCIPAL_ID` | `orodruin-mi` |
| `env:GLORFINDEL_INJECTOR_PRINCIPALS` | `orodruin-mi` |
| `env:EREGION_INJECTOR_OBJECT_ID` | `orodruin-mi` |
| `env:EREGION_IDENTITY_EXECUTOR_CLIENT_ID` | `executeur-identite`, `dir-tenant-identity` |
| `env:EREGION_IDENTITY_EXECUTOR_CERTIFICATE` | `dir-tenant-identity` |
| `env:EREGION_IDENTITY_TENANT_ID` | `dir-tenant-identity`, `dir-tenant-watch-reader` |
| `env:EREGION_IDENTITY_SUBSCRIPTION_ID` | `dir-tenant-identity` |
| `env:EREGION_IDENTITY_RG` | `dir-tenant-identity` |
| `env:EREGION_IDENTITY_QUEUE` | `dir-tenant-identity` |
| `env:EREGION_DIR_READER_CLIENT_ID` | `dir-tenant-watch-reader` |
| `env:EREGION_DIR_READER_CERTIFICATE` | `dir-tenant-watch-reader` |
| `env:EREGION_STRATUS_CLIENT_ID` | `stratus` |
| `env:EREGION_STRATUS_OBJECT_ID` | `stratus` |
| `env:EREGION_RULE_CANARY_APPID` | `canari` |
| `env:ANTHROPIC_API_KEY` | `cle-modele` |
| `env:OPENAI_API_KEY` | `cle-modele` |
| `env:MISTRAL_API_KEY` | `cle-modele` |
| `env:GEMINI_API_KEY` | `cle-modele` |
| `env:AZURE_API_KEY` | `cle-modele` |
| `env:DISCORD_BOT_TOKEN` | `discord-bot` |
| `env:GLORFINDEL_DISCORD_BOT` | `discord-bot` |
| `env:DISCORD_ALLOWED_USERS` | `discord-autorises` |
| `env:DISCORD_ALLOWED_ROLES` | `discord-autorises` |
| `env:GLORFINDEL_WEBHOOK_URL` | `discord-webhook` |
| `env:EREGION_CONSOLE_TOKEN` | `console-jeton` |
| `env:GLORFINDEL_WARROOM_TOKEN` | `console-jeton` |
| `env:EREGION_WATCH_KEY` | `cle-watch` |
| `env:EREGION_QUEUE_KEYS` | `cles-file` |
| `env:EREGION_OPERATOR_KEY` | `cle-operateur` |
| `env:EREGION_IDENTITY_KEY` | `cle-identity` |
| `env:EREGION_RESTORE_KEY` | `cle-restore` |
| `env:EREGION_HARNESS_KEY` | `cle-harnais` |

### Les workflows (`.github/workflows/`)

| Déclaration | Lignes |
|---|---|
| `workflow:canary-azurerm.yml:canary:id-token` | `canari` |
| `workflow:canary-azurerm.yml:secrets.CANARY_AZURE_CLIENT_ID` | `canari` |
| `workflow:canary-azurerm.yml:secrets.CANARY_AZURE_TENANT_ID` | `canari` |
| `workflow:canary-azurerm.yml:secrets.CANARY_AZURE_SUBSCRIPTION_ID` | `canari` |
| `workflow:publish.yml:publish:id-token` | `publish-oidc` |
| `workflow:publish.yml:publish:attestations` | `publish-oidc`, `github-token` |
| `workflow:publish.yml:publish:packages` | `github-token` |
| `workflow:publish.yml:secrets.GITHUB_TOKEN` | `github-token` |
| `workflow:ci.yml:macos-red:issues` | `github-token` |
| `workflow:invariants.yml:issues:issues` | `github-token` |
| `workflow:mutants-night.yml:issues:issues` | `github-token` |
| `workflow:pip-audit.yml:*:issues` | `github-token` |
| `workflow:notify.yml:secrets.EREGION_DISCORD_BOT_TOKEN` | `atelier-bot` |
| `workflow:notify.yml:secrets.EREGION_DISCORD_LOTS_FORUM` | `atelier-bot` |
| `workflow:notify.yml:secrets.EREGION_DISCORD_WEBHOOK_AGENTS` | `atelier-webhooks` |
| `workflow:notify.yml:secrets.EREGION_DISCORD_WEBHOOK_CI` | `atelier-webhooks` |
| `workflow:notify.yml:secrets.EREGION_DISCORD_WEBHOOK_RELEASES` | `atelier-webhooks` |
| `workflow:roadmap.yml:secrets.EREGION_DISCORD_BOT_TOKEN` | `atelier-bot` |
| `workflow:roadmap.yml:secrets.EREGION_DISCORD_LOTS_FORUM` | `atelier-bot` |
| `workflow:roadmap.yml:secrets.EREGION_DISCORD_ROADMAP_CHANNEL` | `atelier-bot` |

**Ajouter une identité.** Une attribution, un rôle, une variable ou un secret nouveau : sa ligne dans la matrice (ou la ligne existante qu'il élargit), puis sa ligne ici. `python3 scripts/identity_map.py check` dit ce qui manque, `list` ce que le dépôt déclare.

---

## 5. L'écart avec le banc réel

La matrice dit ce que le dépôt déclare ; le banc peut dire autre chose. Le 09/11, un rôle Restore d'avant SEC17 tenait encore Run Command sur des groupes entiers : seul le restore l'a montré. `make bench-preflight` (BNC1, `scripts/bench_preflight.py`) lit déjà, sous le `az login` de l'opérateur, les attributions de l'identité d'Imladris et de celle d'Orodruin (leurs ids lus dans les sorties Terraform locales) et la définition de leurs rôles, et dit deux dérives connues : un rôle Restore qui tient encore `runCommand/action`, un rôle Restore Staging absent du compte de transit.

**La suite proposée (non codée ici)** : une vérification « l'écart à la carte », dans `bench-preflight`, en lecture seule.
1. **Ce qu'on attend**, tiré du dépôt et non d'une liste à part : pour chaque principal connu (l'identité d'Imladris, celle d'Orodruin, les paires de la console et du bot, le lecteur du banc), les couples (rôle, type de portée) que son Terraform déclare (`identity_map.py` connaît déjà ces ressources) et ceux que la matrice dit « à la main » (Reader et Response sur le groupe du banc pour Imladris). Il faut pour cela une forme lisible par la machine de ces couples : une colonne « attendu » au registre, ou les adresses Terraform relues avec leur `role_definition_name` et leur portée.
2. **Ce qui est**, une lecture par principal : `az role assignment list --all --assignee <id>`, les définitions des rôles personnalisés (ce que `bench_preflight` fait déjà pour Imladris et Orodruin).
3. **La comparaison**, par (rôle, type de portée) — jamais un id affiché : une attribution vivante absente de la carte est un ✗ (« plus que la carte ») ; une attribution de la carte absente du banc est un ⚠ (« moins que la carte », un geste en attente) ; une définition de rôle qui diffère de son fichier de `infra/identities/` est un ✗ (le cas du 09/11).

Pourquoi pas maintenant : elle demande de lire les paires de la console et du bot par leur propre login ou par Graph, une forme machine des attendus « à la main », et ses tests sur un faux `az` ; ce n'est pas un petit pas, et `bench-preflight` tient déjà les deux dérives qui ont coûté. À ouvrir comme un lot à part, après la 0.6.0.

---

## 6. Ce que la carte ne dit pas

- **Le vivant.** Elle dit ce que le dépôt déclare, et ce que l'opérateur a déclaré à la main ; elle ne lit pas le banc (§5).
- **Les valeurs.** Aucun identifiant, aucune valeur de secret, aucun nom de compte : le dépôt est public.
- **Les droits intégrés d'Azure en détail.** `Reader`, `Log Analytics Reader`, `Network Contributor`, `Monitoring Metrics Publisher`, `Storage Blob Data …` sont des rôles intégrés : leur définition est celle d'Azure, à mesurer où elle compte (`Log Analytics Reader` porterait `Microsoft.Support/*`, [§8 du modèle de menace](modele-de-menace.md#8-la-session-banc-et-lidentité-de-lecture-du-banc)).
- **Les comptes d'Azure qui ne sont pas d'Eregion** : le tenant de l'opérateur, ses autres principaux, l'ancien principal partagé (`Contributor`) là où il traînerait encore ([`docs/operations.md`](../operations.md), « Retirer l'ancien principal partagé »).
- **Le minuteur du drill** (DRL1a) : il tourne sous l'identité d'Orodruin, sans droit de plus ; son permis d'armement s'écrit sous celle de l'opérateur. Seule la Logic App qui réveille Orodruin a son identité (`orodruin-reveil-mi`, DRL1c), posée par un modèle ARM : la carte la tient par l'attribution de son rôle, pas par le modèle, qu'elle ne lit pas (ci-dessous) ([`drill-banc.md`](drill-banc.md)).
- **Les variables qui ne disent pas une identité** (un abonnement, un workspace, l'URL d'un canal) : hors du registre, par la règle de `IDENTITY_VAR`. Un nom d'identité qui ne suit pas cette règle échappe au test ; le test le dit pour les noms connus, pas pour un nom neuf.
- **Ce que le test ne lit pas, et pourquoi** :
  - **ce qui s'attribue hors de Terraform** : les rôles posés à la main (les commandes de [`docs/operations.md`](../operations.md), « Identités Azure » ; Response sur le groupe du banc pour Imladris), un `az role assignment create` dans le `Makefile` ou un script, l'attribut d'inscription posé par `scripts/entra_bench_unit.py` (un `local-exec`). Ils sont dans la matrice, marqués « à la main », mais aucune clé ne les tient : seul le banc les montre (§5) ;
  - **les ressources qui donnent un droit sans être d'un type lu** : un déploiement de modèle ARM (`azurerm_*_template_deployment`), une ressource azapi d'un autre type que les attributions et définitions de rôle, une ressource `azapi_update_resource` : leur corps est du JSON libre, le lire serait deviner ;
  - **un rôle ou une portée qui passe par une variable ou un `local`** : la clé porte l'expression (`local.bench_reader_role`, `each.value`), pas sa valeur. Changer la valeur d'un `local` ne change pas la clé ; changer l'expression, si. Une permission de Graph n'est exigée que si elle est écrite en clair dans un `.tf` et a la forme `<Ressource>[.<Sous>].<Verbe>…[.<Portée>]` (le verbe : `Read`, `ReadWrite`, `Write`, `Send`, `Manage`, `Revoke`, `Invite`, `Create`, `Export`, `Import`, `Delete`, `Access`) ; un rôle d'annuaire, que s'il est écrit en clair face à l'id de son modèle ;
  - **un rôle intégré élargi par Azure** : la clé dit son nom, pas ses actions ;
  - **la forme du Terraform** : le lecteur va ligne à ligne, il ne parse pas le HCL. Une ressource écrite sur une seule ligne est vue, mais ses attributs ne sont pas lus (sa clé d'attribution dit `?`) ; un bloc ou une liste d'actions dont l'accolade ou le crochet n'est pas sur la ligne attendue, une chaîne qui porte une accolade sans guillemet, un `.tf.json` pour les actions de ses définitions de rôle : hors de portée ;
  - **les secrets d'un workflow** : `secrets.X`, `secrets['X']`, `secrets[<expression>]`, `toJSON(secrets)` et `secrets: inherit` sont lus ; un secret passé par une autre fonction, ou lu par une action tierce sans apparaître dans le fichier, ne l'est pas ;
  - **le `Makefile`** : les empreintes (`HOST_SSH_FINGERPRINT`, `ORO_SSH_FINGERPRINT`) et la clé SSH (`HOST_SSH_KEY`) y sont des variables de `make`, pas de l'environnement des conteneurs ; elles ont leur ligne, déclarée « à la main » ;
  - **les réglages de GitHub et de Discord** : règles du dépôt, environnements, droits de l'App, rôles du serveur. Ils n'existent pas dans le dépôt.

**Où c'est** : ce document ; `scripts/identity_map.py` ; `tests/unit/test_identity_map.py` ; les renvois : le [modèle de menace](modele-de-menace.md), [`docs/architecture.md`](../architecture.md), [`docs/operations.md`](../operations.md) (« Identités Azure »).
