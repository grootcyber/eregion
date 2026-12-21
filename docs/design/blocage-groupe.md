# Le blocage groupé par VM (BLK2a, #1822) — conception

_Note de conception, sans code, 07/12. Elle prépare BLK2b, le code : une paire de règles par VM bloquée
au lieu d'une paire par adresse, la borne 100–999 de Q29 comprise, en 0.8.2, avant BLK1 au banc
(`plan.md`, BLK2b). Ce qui est écrit « tranché ici » a une réponse d'usage : la note la prend et dit
pourquoi. Les six questions du §16 restent au mainteneur. Rien n'est mesuré au banc : chaque fait
d'Azure cite sa source, ou porte le mot « hypothèse ». La note garde les règles de sûreté en place (ISO9,
les levées retenues, I5 et le contrat `human_only`) ; une recommandation en restreint une et le dit :
BLK2-Q5 refuse, depuis un hôte sans watch vivante, une écriture que CMD1 dit sans l'empêcher aujourd'hui,
avec une échappée nommée. Aucune paire groupée n'est écrite avant que les exigences du §13 soient tenues :
BLK2b1 l'écrit derrière un interrupteur éteint par défaut (§14). Hors du §5, un renvoi `fichier:ligne`
vaut au jour où son paragraphe a été écrit ou repris (la note, le 07/12, à `a37321b2` ; ses suites, de
BLK2b à INV13) ; le §5, et les définitions de `_block_ip_vm` et `_block_ip_subnet` partout, sont recalés
sur `main` à `04e58c87` (16/12, DOC24). Une fonction se retrouve d'abord par son nom._

---

## 0. En bref

### 0.1 Aujourd'hui et la cible, sur un NSG

Une VM `web-01`, une carte `nic0` (10.0.1.4), derrière le NSG de son sous-réseau `nsg-app`. Trois
adresses d'Internet sont bloquées pour elle (adresses de documentation).

```mermaid
flowchart LR
  subgraph AUJ["Aujourd'hui : une paire par adresse et par carte"]
    direction TB
    A1["200 In  Deny 192.0.2.10 → 10.0.1.4<br/>200 Out Deny 10.0.1.4 → 192.0.2.10<br/>glorfindel-block-192-0-2-10-web-01-nic0-‹marque›, -out"]
    A2["210 In  Deny 198.51.100.7 → 10.0.1.4<br/>210 Out Deny 10.0.1.4 → 198.51.100.7<br/>glorfindel-block-198-51-100-7-web-01-nic0-‹marque›, -out"]
    A3["220 In  Deny 203.0.113.9 → 10.0.1.4<br/>220 Out Deny 10.0.1.4 → 203.0.113.9<br/>glorfindel-block-203-0-113-9-web-01-nic0-‹marque›, -out"]
    A4["6 règles, 3 numéros pris<br/>sur un NSG libre au départ, la 81e paire sort de 100–999,<br/>plus tôt si des numéros sont déjà pris (R-B07)"]
    A1 --- A2 --- A3 --- A4
  end
  subgraph CIB["Cible : une paire par carte, toutes ses adresses bloquées"]
    direction TB
    B1["200 In  Deny [192.0.2.10, 198.51.100.7, 203.0.113.9] → 10.0.1.4<br/>200 Out Deny 10.0.1.4 → [les trois]<br/>glorfindel-block-vm-web-01-‹marque›, -out"]
    B2["2 règles, 1 numéro pris, quel que soit le nombre d'adresses<br/>une adresse de plus : la paire réécrite, pas une paire neuve"]
    B1 --- B2
  end
  AUJ ~~~ CIB
```

| | Aujourd'hui | Cible |
|---|---|---|
| Une adresse bloquée pour la VM | une paire neuve, un numéro neuf | la paire de la carte réécrite, une adresse de plus dans ses listes |
| Une adresse levée | sa paire supprimée | la paire réécrite sans elle ; supprimée avec la dernière |
| Numéros pris sur un NSG | un par adresse et par carte | un par carte |
| Ce qui prouve qu'une règle est à nous | un nom complet attendu, qui finit par la marque de la carte | le même principe, un nom groupé |
| Où vit ce qu'on sait d'une adresse | l'état local, une entrée par adresse | le même, inchangé |
| L'interface du fournisseur | `block_suspicious_ip(ip, …)`, `unblock_ip(ip, …)` | la même, par adresse (CTR1, gelée à la 1.0.0) |

### 0.2 Les mots

- **Paire** : les deux règles d'un blocage, l'entrée (`In`, l'attaquant vers la VM) et la sortie
  (`Out`, la VM vers l'attaquant, nom suffixé `-out`). Elles s'écrivent l'une après l'autre : rien
  n'écrit les deux d'un coup.
- **Carte** : la carte réseau (NIC) d'une VM. Une VM peut en avoir plusieurs ; chacune a ses adresses
  privées et son NSG, ou celui de son sous-réseau. Ici, « carte » ne veut jamais dire la carte d'escalade
  de la console : celle-là s'écrit « carte d'escalade ».
- **Marque** : l'empreinte de l'identifiant de la carte, 32 caractères hexadécimaux de SHA-256 de
  l'identifiant normalisé (`_nic_mark`, `nsg.py:204`, SEC-H), à la fin du nom de chaque règle de la carte.
  La marque seule ne suffit pas : une règle est à la carte quand son nom est l'un des noms complets que
  l'appelant attend pour elle (`_nic_owns`, `nsg.py:332` : l'appartenance au jeu `hashed` qu'il fournit).
  Le balayage des orphelines (U1, `find_orphan_rules`, `sweep.py:290`) ne lit que les deny à nos préfixes
  dont la marque n'est d'aucune carte connue ni vivante, et consulte l'état, les VM tenues, les règles
  retournées et l'abonnement avant de dire une règle retirable ; un nom sans marque ne passe pas son
  filtre.
- **Levée** : le retrait d'un blocage, demandé (`glorfindel unblock`, la console, la file signée) ou
  par expiration. Par `unblock_ip` (`unblock.py:97`), qui ne prend lui-même aucun verrou. Les deux
  expirations le prennent avant de l'appeler (`internet_lift.py`, `exposed_blocks._lift`) ;
  `glorfindel unblock` (`cli.py:348-369`) et la boucle des blocages de `glorfindel reset`
  (`gestures.reset_apply`, `gestures.py:95-99`) l'appellent sans `_vm_lock` ; `reset --from-azure` a son
  propre chemin (`engage`, `cli.py:1565`).
- **Expiration** : la levée seule par la watch.
  - Une adresse d'Internet (BLK1, `internet_blocks.py`) : 7 jours après le plus tard de sa pose et de sa
    dernière détection, avec le plancher du registre des détections (`internet_blocks.py:112-133`,
    `internet_seen.EXPIRY_S`). Jamais, par ce chemin, un blocage posé à la main : `placed_by: manual`,
    écrit par `gestures.contain` (`gestures.py:203-219`), pas par une approbation de la console.
  - Une adresse de la zone exposée (SEC2c, `exposed_blocks.py`) : 24 h depuis la pose, ou plus tôt si
    l'adresse passe à une autre VM (`exposed_blocks.due`). Ce chemin ne lit pas `placed_by`
    (`exposed_blocks.marked`) : un blocage posé à la main d'une adresse de la zone expire comme les
    autres. Il prend le verrou de la VM, mais ne fait pas la prélecture `lift_unreadable` de BLK1c.
- **Périmètre** : le blocage d'une adresse pour tout un sous-réseau, sur le NSG du sous-réseau, nom
  `glorfindel-block-<adresse>` sans VM ni marque (`_block_ip_subnet`, `blocks.py:278`). Un geste de
  l'opérateur seul (`--scope subnet`, « Extend to subnet »), jamais autonome.
- **Règle retournée** : une règle à nous qu'un tiers a passée en `Allow`. Elle laisse passer, dans son
  sens, les flux qu'elle couvre, si le reste de la chaîne des NSG les laisse passer. Le garde (`turned.py`,
  I4B, I5Q) ne retient pas toute levée à cause d'elle ; il retient deux suppressions : celle d'une allow
  retournée qui ouvre une autre carte vivante (`_opens_another`, `turned.py:260`), et celle d'un deny à
  nous qui retient, derrière lui, une de nos règles retournée attendant une autre carte (`_behind_turned`,
  `turned.py:88`). Une allow retournée sur la seule carte visée se supprime. Retenue, la levée rend
  `unblock_partial` avec la liste `kept` ; l'expiration se repose 5 min, puis le double, jusqu'à 1 h
  (`KEPT_WAIT_S`, `KEPT_WAIT_MAX_S`, `internet_lift.py:62-63`, ISO26).

### 0.3 Ce qui est déjà décidé et borne cette note

- **La portée VM** (question 1 de [`module-isolation-iac.md`](module-isolation-iac.md), tranchée) : un
  blocage vise la VM par défaut, c'est la seule portée que Glorfindel prend seul ; le périmètre est un
  geste de l'opérateur.
- **BLK1** (#1479, décision du 02/12) : une adresse d'Internet levée 7 jours après sa dernière
  détection, chaque détection la renouvelle ; plafond de garde de **200 blocages par NSG**
  (`CAP_PER_NSG`), compté sur toutes les paires des blocages enregistrés du NSG, posées à la main et de la
  zone exposée comprises ; au-delà, les plus anciens d'Internet sont levés, jamais ceux de la zone
  exposée ni ceux posés à la main.
- **BLK2** (décision du 07/12) : regrouper les blocages d'adresses en **une paire par VM bloquée**,
  avant la 1.0, une note d'abord. Cette note précise « par VM » en « par carte » (§1) : c'est la même
  chose pour une VM à une carte, en IPv4, derrière un seul NSG.
- **Q29** (ISO21, décision du 07/12), telle qu'elle a été posée et tranchée : « Un lot : les 200
  blocages tiennent dans 100–999, ou le blocage de trop est refusé et le dit. » Elle partait du constat
  qu'« au 81e blocage sur un même NSG, la priorité calculée passe 1000 », dans la forme d'une paire par
  adresse. BLK2 absorbe cette borne : pas de lot ISO21b à part (§6 dit ce qu'elle devient avec la paire
  groupée).
- **ISO9** (#1678, R-B06) : un blocage tenu dont l'adresse est devenue protégée depuis (mise dans
  `never_block`, devenue une adresse du client) n'est **jamais levé seul** ; à chaque passe de la
  réaffirmation, il est rejugé, et dit sur une carte `protected_block` quand le fait de protection change,
  la levée laissée à un humain (`glorfindel/reassert_protected.py`). La carte n'écrit rien sur Azure et
  ne prouve pas l'état des flux. Seul un blocage de la zone exposée garde son expiration (ISO9b). La paire
  groupée garde cette règle (§9).
- **CMD1** (14/11) : la CLI de l'opérateur (`glorfindel block`, `unblock`, `reset`) écrit sur Azure
  depuis l'hôte où elle tourne, dans l'état de cet hôte. `glorfindel block` passe par `gestures.contain`,
  sous `_vm_lock`, et, sur un hôte sans watch vivante, c'est **dit, pas empêché** (`_state_here_said`,
  `cli.py:443` ; [`modele-de-menace.md`](modele-de-menace.md), « Deux écrivains d'une même VM sur deux
  hôtes »). `glorfindel unblock` appelle `unblock_ip` directement, sans verrou ni ce mot
  (`cli.py:348-369`). La paire groupée change ce que ce second état coûte (§2, BLK2-Q5).
- **Q30** : la levée d'une VM supprimée retire les règles marquées pour elle. Un lot à part, ISO22b ;
  cette note dit seulement ce que la paire groupée lui change (§7).
- **Les gardes d'adresse** (SEC2, SEC2b, SEC2c, SEC2d) : `blockable_ip` (`policy.py:419`) refuse tout ce
  qui n'est pas une seule adresse, et toute adresse protégée : la plateforme, `never_block`, le réseau du
  client, une origine attendue (SEC2d). Une adresse de la zone exposée (SEC2c : un hôte d'un VNet du client,
  un seul, sur une preuve) reste bloquable, 24 h.

---

## 1. La forme de la règle : son nom, sa marque, ce qu'elle porte

**Aujourd'hui.** `_block_ip_vm` (`blocks.py:125`) écrit une paire par adresse et par carte. Le nom se
fait en deux temps : `_block_rule_prefix` (`block_rule_prefix`, `block_names.py`) donne le préfixe de
l'adresse, puis `_placement_rule_bases` y ajoute la VM, la carte et la marque (`blocks.py:226-235`), sans
passer par `_block_rule_name` (`network.py:354`). Le nom de la VM est coupé pour tenir dans les 80
caractères avec `-out` ; la coupe peut enlever le nom de la carte entier (`network.py:374-384`). Une IPv6
est nommée par un jeton de 26 caractères et la marque, sans nom de VM (ISO19, `block_names.py:42-82`).
Un second nom existe pour chaque paire (`_second_base`, I4A) : il sert quand la première paire est tenue
par une règle retournée qui vise une autre VM, quand le deny du premier nom retient une allow retournée
derrière lui, ou quand la lecture ne permet pas de trancher (`blocks.py:86-96,119-174`). Les noms plus
anciens (empreintes SHA-1 de 6 ou 8 caractères, noms sans marque) ne sont plus que lus, chacun avec ses
propres preuves selon le lecteur (§7). Ce qu'on sait d'une adresse (quand elle a été bloquée, par qui, sur
quel port, dans quelle zone, ses placements) vit dans `~/.glorfindel/blocks/`, un fichier par VM résolu
depuis son identité, une entrée par adresse (`_save_block_state`, `state.py:358-466`).

**La destination, aujourd'hui : les adresses privées de la carte, même sur un NSG qui ne gouverne
qu'elle.** `_scope_to_nic` (`nsg.py:183-191`) rend vrai dès qu'une adresse privée existe ; `_block_ip_vm`
adresse alors l'entrée aux adresses de la carte et la sortie depuis elles (`blocks.py:249,271-289`). Le
joker `*` n'est que le repli d'une carte sans adresse privée lue, sur un NSG qu'elle ne partage pas. La
raison est L24 : un NSG lu comme dédié pendant que la carte d'une autre VM était en quarantaine prenait un
`*`, et cette autre VM se trouvait coupée au retour de sa quarantaine.

**Avec une paire par carte (tranché ici).**

- **L'unité est la carte : la précision de « une paire par VM ».** La décision du 07/12 dit « une paire
  par VM bloquée ». Pour une VM à une carte, en IPv4, derrière un seul NSG (le cas courant), c'est une
  paire, comme décidé. Elle se dit autrement dans trois cas, que §16 soumet au mainteneur comme une
  précision de la décision :
  - une VM à plusieurs cartes : chacune derrière son NSG, une paire sur chaque NSG ; deux cartes derrière
    le même NSG, deux paires sur ce NSG, au lieu d'une ;
  - une carte peut avoir une paire sur chaque NSG qui la gouverne (le NSG de la carte et celui du
    sous-réseau, quand une allow contourne la première, §5) ;
  - si Azure refuse IPv4 et IPv6 dans une même règle (M5), une seconde paire `vm6` (ci-dessous).

  La marque est celle de la carte ; la règle vise ses adresses privées ; le balayage des orphelines et la
  levée d'une VM supprimée raisonnent par carte. Raison : garder la preuve de propriété telle qu'elle est
  (une marque, une carte) ; une paire par VM sur un NSG partagé par deux de ses cartes demanderait une
  marque de VM, que rien ne lit aujourd'hui. Le coût : un numéro de plus par carte supplémentaire derrière
  un même NSG.
- **Le nom : `glorfindel-block-vm-<vm>-<marque>`**, `-out` pour la sortie, le second nom en
  `glorfindel-block-vm-<vm>-b-<marque>` (la forme de `_second_base`).
  - Il garde le préfixe `glorfindel-block-` : le garde des règles retournées (`_TURNED_NAMES`,
    `turned.py`), les balayages et `_dropped_first` (qui écarte nos propres deny comme preuve qu'une allow
    est sans effet) le voient sans changement.
  - Après le préfixe, `vm-` : jamais un chiffre, jamais un jeton IPv6. Le jeton commence par `0` à `f` et
    ne porte aucun tiret sur 26 caractères ; le nom IPv4 commence par un chiffre. Aucun des motifs de
    `block_names.py` (`_PLAIN_BLOCK`, `_VM_V4`, `_VM_V6`) ne lit un nom groupé comme celui d'une
    adresse, ni l'inverse.
  - Longueur : 20 caractères pour `glorfindel-block-vm-`, 33 pour `-<marque>`, 4 pour `-out` : il reste
    23 caractères au nom de la VM, 21 avec `-b`. Pour `glorfindel-block-vm6-` (21 caractères), 22 et 20.
    Le nom de la VM est coupé comme aujourd'hui.
  - Si Azure refuse IPv4 et IPv6 dans une même règle (hypothèse, §12, mesure M5), une seconde paire
    `glorfindel-block-vm6-<vm>-<marque>` porte les IPv6 de la carte. Rien d'autre ne change.
- **La clé d'une liste : (NSG, carte, nom, famille).** Le même nom peut exister sur deux NSG (la carte
  et son sous-réseau) : une liste se désigne par le NSG qui la porte, la carte dont elle porte la marque,
  son nom (premier ou second) et sa famille (IPv4, ou IPv6 si M5 l'impose). Chaque placement d'une adresse
  dans l'état nomme cette clé.
- **Ce que porte la règle : les adresses, rien d'autre.** Entrée : `source_address_prefixes` = les
  adresses bloquées, `destination_address_prefixes` = les adresses privées de la carte. Sortie :
  l'inverse. Le joker `*` reste le repli d'aujourd'hui seulement (une carte sans adresse privée, sur un
  NSG qu'elle ne partage pas), et la garde de L24 vaut dans les deux sens : la destination de l'entrée et
  la source de la sortie. `_put_deny_rule` (`network.py:35`) passe déjà ces listes (les « augmented
  rules »). La description reste vide : 140 caractères (§10) ne tiennent pas 200 adresses, et une donnée
  qui vit à deux endroits finit par diverger.
- **Ce qu'on sait d'une adresse reste dans l'état local**, une entrée par adresse, ses champs
  inchangés (`blocked_at`, `placed_by`, `threat_port`, `exposed`, `perimeter_subnet`, `placements`,
  `partial`, les marques `unblock_failed`, `unblocking_at`, `drift_*`). Le placement d'une adresse nomme
  la clé de la liste où elle est écrite. L'heure de la dernière détection reste dans `internet_seen.json`.

**Si on se trompe.** Un nom qu'un motif d'adresse lit comme une adresse : `sweep_vm_rules` ou
`_block_names_for_target` retirent la paire de toute la VM en croyant lever une adresse, ou la gardent
en croyant qu'elle est à une autre. Un nom sans marque : la paire n'est plus prouvée à nous, un balayage
la laisse, une orpheline n'est plus vue. Une donnée par adresse portée par la règle : un tiers qui
édite la règle édite l'état de Glorfindel. Un `*` du côté de la carte sur un NSG lu dédié : L24 revient,
la VM qui sort de quarantaine se trouve coupée des adresses d'une autre.

## 2. Ajouter ou retirer une adresse : lire, modifier, écrire

**Aujourd'hui.**

- Bloquer une adresse écrit une paire neuve ; lever l'adresse la supprime. Aucune paire n'est réécrite
  par une autre adresse.
- **Les verrous.** `_vm_lock` (`locks.py:86`) est un verrou de fil et un `flock` dans
  `~/.glorfindel/locks/`, réentrant (L27). La pose par l'opérateur (`gestures.contain`,
  `gestures.py:188-200`, `writer_wait_s()`, 900 s par défaut) et les deux expirations
  (`internet_lift.py:83`, `exposed_blocks._lift`) le prennent. `unblock_ip` ne le prend pas
  (`unblock.py:97-118`), ni `glorfindel unblock` (`cli.py:348-369`), ni la boucle des blocages de
  `glorfindel reset` (`gestures.py:95-99`). Le choix d'un numéro sur un NSG prend en plus `_nsg_lock`, un
  NSG à la fois (`OneNsgAtATime`, ISO17, `locks.py:141`, `blocks.py:243-265`).
- **L'écriture est un PUT aveugle** : `begin_create_or_update`, sans ETag ni `If-Match`.
- **Ce que PRB2 relit, et ce qu'il ne relit pas.** `put_counted` (`landed.py:28-40`) relit par son nom
  une règle absente du plan (`existing`), et seulement quand le PUT a levé une exception dans le
  processus ; présente ou illisible, elle compte comme posée, l'entrée écrite `partial`. Il ne relit pas
  un ancien nom ; le périmètre appelle `_put_deny_rule` directement (`blocks.py:395-401`), sans cette
  relecture. Une exception sur une règle déjà nommée peut ressortir sans écrire `partial`
  (`blocks.py:302-321`). Un arrêt du processus après le PUT et avant `_save_block_state` ne laisse aucun
  état : la règle est sur Azure, aucune entrée ne la nomme.
- **Ce que la réaffirmation reprend, et ce qu'elle ne reprend pas.** Sa passe ordinaire saute une entrée
  `partial`, `unblock_failed` ou `unblocking_at` (`_held_by_an_operation`, `reassert.py:266`, `:428`).
  Un `unblocking_at` de plus de 30 min est dit une fois (`_stale`, `stale_alerted_at`, `reassert.py:418-424`) :
  la levée n'est pas terminée, l'intention pas effacée. Une demi-paire dite `partial` n'est donc pas
  reposée par la réaffirmation ; elle reste jusqu'au geste suivant sur l'adresse.

**Avec une paire par carte.** Chaque ajout et chaque retrait réécrit une règle qui porte d'autres
adresses. Ce qui est tranché ici :

- **La liste écrite vient de l'état local ; une adresse lue sans entrée n'en est jamais ôtée en
  silence.** Sous `_vm_lock`, l'état de la VM est relu ; la liste d'une paire est l'ensemble des adresses
  dont un placement nomme cette paire, plus celle qu'on ajoute, moins celle qu'on lève. La règle lue sur
  Azure sert à vérifier, à dire ce qui a dérivé, et à trouver les adresses qu'aucune entrée ne nomme : un
  état perdu, ou un ajout d'un tiers. Ce qu'on en fait est BLK2-Q3 ; aucune réécriture ne les retire
  avant sa réponse (§13, E1). Raison : c'est déjà depuis l'état que la réaffirmation repose une paire, et
  une adresse qu'un tiers glisserait dans notre règle ne devient pas un blocage de Glorfindel sans passer
  par ses gardes ; mais un fichier d'état perdu ne doit pas lever les adresses qu'il tenait.
- **Ce qui compte dans la liste écrite : toute adresse dont la levée n'a pas abouti.** Une entrée ne
  quitte l'état que quand sa levée a abouti (`_clear_block_state`, `unblock.py`) ; tant qu'elle y est, son
  adresse est écrite dans chaque liste de sa paire, quelle que soit la marque qu'elle porte :
  `unblocking_at` (une levée commencée, peut-être coupée), `unblock_failed` (une levée partielle, ou
  retenue par le garde des règles retournées, I4B, I5Q : `kept`, ISO26), `protected_said` (devenue
  protégée, gardée par ISO9, §9), `placing_at` (en pose, ci-dessous). **Une seule adresse en est ôtée :
  celle que la levée en cours retire**, dans l'écriture de cette levée. Tranché ici, et c'est le défaut
  sûr : une adresse retenue reste refusée jusqu'à ce qu'une levée la retire pour de bon. Sinon, la
  réécriture suivante (l'ajout d'une autre adresse) retirerait l'adresse que le garde venait de retenir,
  ou une adresse dont la levée a échoué à moitié, sans que rien ne le dise. Le coût : une levée coupée
  laisse son adresse bloquée jusqu'à la levée suivante, comme aujourd'hui une paire qu'une levée n'a pas
  pu supprimer.
- **L'intention s'écrit avant l'écriture à Azure, dans les deux sens, et elle est persistée.** Un retrait
  marque déjà l'entrée `unblocking_at` avant d'écrire (`unblock.py:118`). Un ajout doit faire de même :
  un champ `placing_at` dans l'entrée de la nouvelle adresse, écrit sur le disque avant le premier PUT.
  Sans lui, une paire réécrite avec B, puis un crash avant que l'état ne nomme B, et la réécriture
  suivante (l'ajout de C) écrit la liste de l'état, sans B : B est levée sans que rien ne le dise. Le
  point où l'écriture est validée, et la reprise étape par étape, sont au §13 (E2).
- **Un `placing_at` périmé** (un crash entre l'intention et la fin de l'écriture) **demande une reprise
  neuve**. Aujourd'hui, la réaffirmation ne résout pas un `unblocking_at` périmé : elle le dit une fois
  (`stale_alerted_at`, `reassert.py:418-424`). Ici, elle doit aller plus loin, sous le verrou de la VM :
  relire la paire par son contenu exact (§13, E4). Déjà écrite des deux côtés, le placement est noté et la
  marque ôtée, sans carte. Absente des deux côtés, ou d'un seul : rejugée par la politique courante ou
  abandonnée, c'est BLK2-Q6 ; d'ici sa réponse, l'adresse reste dans l'état et dans chaque liste écrite (un
  blocage décidé ne se perd pas en silence), et en `human_only` rien n'est reposé : une carte dit la pose
  interrompue et la commande `glorfindel unblock` si elle n'est plus voulue.
- **Entrée puis sortie, la même liste.** Un crash ou un 429 entre les deux laisse deux listes
  différentes. La relecture de PRB2 s'applique à chacune, par contenu (E4), pas par nom. La reprise par
  contenu de E2 les fait converger depuis l'état ; sans elle, elles restent différentes jusqu'à la
  prochaine écriture sur la carte. Le résultat dit `partial` pour l'adresse qui a changé, pas pour les
  autres, qui restent tenues des deux côtés.
- **La relecture après écriture compare les ensembles exacts.** `_block_pair_state` (`block_pair.py`)
  appelle aujourd'hui `_deny_blocks` pour une adresse, et `_names_every` (`nsg_addresses.py:241`) accepte
  une couverture par un préfixe ou un joker : la présence d'une adresse ne prouve pas que la liste est
  celle qu'on a écrite (§13, E4).
- **ETag et `If-Match` : une hypothèse, pas une base.** La règle de sécurité a un `etag` (« A unique
  read-only string that changes whenever the resource is updated », §10). La page de l'API REST ne liste
  aucun en-tête `If-Match` pour son PUT. Que l'ARM refuse (412) un PUT dont l'`If-Match` ne correspond
  plus est à mesurer (M4). La sérialisation reste `_vm_lock`, sur un même hôte. Si M4 confirme, BLK2b
  ajoute l'`If-Match` en plus, contre deux écritures **simultanées** d'un second hôte ou d'un tiers. Il
  ne protège ni d'une paire absente que deux écrivains créent chacun, ni d'un écrasement **l'un après
  l'autre** (ci-dessous) : un hôte qui relit l'ETag juste avant d'écrire sa liste écrase quand même ce
  que l'autre a posé avant.
- **Toute levée qui réécrit une paire groupée prend le verrou de la VM (tranché ici).** Aujourd'hui, la
  levée de la CLI ne le prend pas, et c'est sans effet sur les autres adresses : chaque levée supprime ses
  propres règles. Avec une paire groupée, c'est une perte, dans les deux ordres :
  - la CLI lit [A, B] et prépare [B] ; la watch pose C et écrit [A, B, C] ; la CLI écrit [B] : C est
    ouverte ;
  - la watch lit [A, B] et prépare [A, B, C] ; la CLI lève A et écrit [B] ; la watch écrit [A, B, C] : A
    est ressuscitée.

  BLK2b1 prend `_vm_lock` dans `unblock_ip` (il est réentrant : les appelants qui le tiennent déjà
  passent), donc pour `glorfindel unblock`, la boucle de `reset` et toute levée à venir. Deux tests
  d'entrelacement tiennent ces deux ordres. Deux VM ne partagent jamais une paire groupée : le verrou d'une
  VM suffit sur un hôte.
- **Deux hôtes, deux états : la liste écrasée l'un après l'autre.** Seule la watch écrit-elle sur le NSG ?
  Non. Depuis FS1e et FSD1 (#1599, #1597), la console et le bot n'écrivent plus sur Azure : ils déposent
  une demande signée que la watch exécute ([`file-actions-signee.md`](file-actions-signee.md)). Mais la
  CLI de l'opérateur garde l'appel direct, « l'issue de secours » (§2.12 de la même note) : `glorfindel
  block`, `unblock` et `reset` écrivent sur le NSG avec les droits de l'hôte où elle tourne, dans l'état de
  cet hôte. Lancée sur un poste pendant que la watch tourne sur Imladris (anciennement H0), elle tient un second état ; pour
  `block`, c'est **dit, pas empêché** (`_state_here_said`, `cli.py:443` ;
  [`modele-de-menace.md`](modele-de-menace.md), « Deux écrivains d'une même VM sur deux hôtes » : aucun
  verrou commun, assumé). Aujourd'hui, deux hôtes qui ajoutent des adresses différentes posent des paires
  de noms différents : ils ne s'effacent pas. Mais une même adresse et une même carte donnent le même nom
  des deux hôtes : un `unblock A` depuis un poste sans état retrouve la paire d'A par son nom et la
  supprime (`_sweep_block`, `unblock.py:163-167,237-328`), et `reset --from-azure` balaie par VM
  (`sweep.py:140-176`). Avec la paire groupée, un ajout d'un hôte réécrit la liste de l'autre : Imladris
  tient [A, B] pour `web-01`, le poste bloque X et écrit la liste de son état, [X] ; A et B ne sont plus
  refusées. La réaffirmation d'Imladris voit A et B manquer, repose sa liste [A, B] une fois et le dit (X
  effacée à son tour, sans que le poste le relise), puis, au second retrait, ne fait plus que le dire
  (« deux retraits ont l'air voulus », `reassert.py`) ; en `human_only`, elle ne repose rien et le dit.
  La règle de E1 (aucune adresse lue sans entrée n'est ôtée en silence) ôte l'écrasement l'un après
  l'autre, pas l'écriture simultanée. Qui écrit une paire groupée, et comment, se tranche avant la
  première activation : BLK2-Q5 (§13, E6).

**Si on se trompe.** Une liste lue sur Azure et réécrite telle quelle : un tiers ajoute `0.0.0.0/0` à
notre règle, et Glorfindel le réécrit à chaque ajout. Une liste qui ôte ce qu'elle ne connaît pas : un
état perdu lève toutes les adresses de la carte au premier ajout. Une liste calculée hors du verrou : deux
écrivains lisent [A], l'un écrit [A, B], l'autre [A, C] ; B est perdue (« lost update »), sans que rien ne
le dise. Une intention non persistée avant l'écriture : une adresse posée à Azure, absente de l'état,
effacée par la réécriture suivante. Une adresse en levée retenue ou partielle ôtée de la liste : la
réécriture suivante lève ce que le garde des règles retournées venait de retenir. Un second hôte qui
écrit sa liste : les adresses de l'autre levées jusqu'à la passe suivante de sa réaffirmation, puis pour
de bon au second retrait, dites seulement.

## 3. La levée et l'expiration : la dernière adresse retirée

**Aujourd'hui.** `unblock_ip` (`unblock.py`) supprime la paire de l'adresse, sur ses placements, puis
la règle enregistrée, puis balaie les NSG des cartes de la VM par les noms de l'adresse
(`_sweep_block`, `_block_names_for_target`). L'expiration d'Internet (`internet_blocks.py`) passe par la
même levée, sous le verrou de la VM et de l'adresse (`internet_lift.py`), après une lecture de tout ce
qu'elle touche (`lift_unreadable`, BLK1c, `internet_lift.py:194-203`, `unblock.py:195-236`), la politique
rechargée et le plafond recompté sous ces verrous. L'expiration de la zone exposée prend le verrou de la
VM, relit et rejuge l'entrée, sans cette prélecture (`exposed_blocks.py:143-162`). Le résultat :
`unblocked`, `not_found` ou `unblock_partial` (avec la liste `kept`).

**Avec une paire par carte.** Lever A, c'est réécrire la paire sans A. Lever la dernière adresse,
c'est supprimer la paire.

- **Tranché ici : la paire vide est supprimée, pas de sentinelle.** La sentinelle de L8
  ([`module-isolation-iac.md`](module-isolation-iac.md), « une sentinelle quand elle est vide ») existe
  parce que la règle de liste y est déclarée par Terraform : la supprimer ferait une dérive. Notre paire
  n'est déclarée par personne d'autre. Une sentinelle (une adresse de documentation) serait une règle à
  nous qui ne bloque rien, qu'il faudrait exclure de chaque lecteur, du compte de BLK1 et du balayage des
  orphelines. Raison : moins d'états possibles, et une paire absente se lit déjà comme « rien de bloqué ».
- **Le balayage par les noms d'une adresse ne suffit plus.** Une adresse dans une paire groupée n'a pas
  de nom à elle. `_sweep_block` doit aussi lire les paires groupées de chaque carte (par leur nom complet
  attendu, §0.2) et retirer l'adresse de leurs listes, sur les NSG hors des placements aussi (VM
  supprimée comprise, §7). Une adresse trouvée dans une paire groupée sans entrée d'état se retire quand
  c'est elle qu'on lève, comme aujourd'hui une paire sans état : sous le verrou, dite ; les autres
  adresses sans entrée restent (E1).
- **BLK1 lit la paire comme l'unité partagée, et la paire groupée la tromperait.** Aujourd'hui,
  `internet_blocks._pairs` (`internet_blocks.py:136`) donne les paires d'une entrée par (NSG, nom de la
  règle) ; `_unit` (`:153`) parcourt la composante des détenteurs éligibles d'une même paire et les lève
  ensemble (un périmètre, BLK1c) ; `over_cap` (`:170`) compte les paires par NSG, posées à la main et de la
  zone exposée comprises ; `internet_lift._shared_with` (`internet_lift.py:213`) retient la levée d'un
  blocage tant qu'un autre qui nomme sa paire n'est pas dû, est posé à la main, ou n'est plus d'Internet.
  Avec une paire groupée, ces lectures, laissées telles quelles, font trois erreurs :
  - **le plafond compte des cartes**, pas des adresses : 200 cartes à 50 adresses chacune passent sous
    « 200 blocages par NSG », soit 10 000 adresses, au-delà de la limite de 6,000 préfixes (§10) ;
  - **l'expiration de A est retenue par B** : B, de la même carte, nomme la même paire et n'est pas dû,
    donc `_shared_with` dit « its rules shared with the block of B, not yet due », et A ne tombe jamais
    tant que la carte est attaquée par une autre adresse ;
  - **le plafond lève toute la carte** : `_unit` ramasse chaque adresse de la paire, et la plus vieille
    adresse d'une carte emporte les autres.
- **Tranché ici, dans BLK2b1 : une paire groupée n'est pas une paire partagée, et trois clés se
  séparent** (§13, E5) : l'unité que BLK1 compte et lève est le blocage logique, (VM, adresse) ; la clé de
  détention partagée reste (NSG, nom de la règle), pour le périmètre seul (§8) ; les placements à nettoyer
  sont (NSG, carte, nom, famille). « 200 blocages par NSG » reste 200 adresses. Le texte de `CAP_PER_NSG`
  (« 400 règles ; Azure en tient 1000 ») est repris par BLK2b4 : 2,000 selon la page lue le 07/12, non
  mesuré (§10). Un test de BLK2b1 fait expirer
  A seule sur une carte qui tient A et B, et fait passer le plafond à une carte de trois adresses.

**Si on se trompe.** Une levée qui supprime la paire au lieu de la réécrire lève toutes les adresses de
la VM. Une réécriture sans la dernière adresse avec une liste vide : Azure refuse peut-être une règle sans
préfixe (hypothèse), ou l'accepte avec `*` (le pire : un refus de tout), d'où la suppression. Un
balayage qui ne lit que les noms d'adresse laisse A dans la liste : la console dit « levé », Azure le
bloque encore. BLK1 qui lit la paire groupée comme partagée : une adresse qui n'expire jamais tant que la
carte en voit une autre, un plafond qui laisse passer dix fois plus d'adresses, une carte levée entière
pour une seule adresse trop vieille.

## 4. Une règle retournée par un tiers (ISO26)

**Aujourd'hui.** Une règle à nous passée en `Allow` laisse passer, dans son sens, les flux qu'elle
couvre, si le reste de la chaîne des NSG les laisse passer. La levée demande au garde si une suppression
changerait les flux d'une autre carte (`unblock.py:132-146,171-186`) :

- **une allow retournée qui ouvre une autre carte vivante** (`_opens_another`, `turned.py:260`, avec
  une plage ou une étiquette gardée) : sa suppression est retenue ;
- **un deny à nous qui retient, derrière lui, une de nos règles retournée attendant une autre carte**
  (`_behind_turned`, `turned.py:88`, `_turned_guard`, `:137`) : sa suppression est retenue ;
- une allow retournée sur la seule carte visée se supprime.

Retenue, la levée rend `unblock_partial` avec la liste `kept` ; l'expiration se repose 5 min, puis le
double, jusqu'à 1 h (ISO26, R-C08, `internet_lift.py:126-155`). La réaffirmation repose la règle de la VM
qu'un tiers a retournée (RB1). Le second nom (I4A) sert quand la première paire est tenue par une règle
retournée qui vise une autre VM, ou que son deny en retient une (§1).

**Avec une paire par carte.**

- **Une paire retournée ouvre toutes les adresses de la carte d'un coup**, dans son sens. Aujourd'hui,
  retourner une paire ouvre une adresse. Demain, elle en ouvre N. La carte d'escalade doit nommer les N
  adresses, pas seulement la règle (tranché ici : c'est ce qui change pour l'opérateur, et il le doit
  savoir).
- **Ce que tente la watch** : la réaffirmation repose la paire depuis l'état, comme aujourd'hui (RB1) ;
  rien ne change à ce chemin, sauf que la liste reposée est celle de l'état (§2). Ses deux bornes
  restent, et pèsent N fois plus : elle ne repose rien sur une VM en `human_only` (`reassert.py:11`,
  `:503-513`), elle le dit seulement ; et elle ne repose qu'une fois, puis, au second retrait, ne fait plus
  que le dire. Dans ces deux cas, **les N adresses de la carte restent ouvertes jusqu'à ce qu'un humain
  agisse**, là où aujourd'hui une seule l'était. La carte d'escalade le dit en ces mots. Le droit de remise
  se compte par paire, plus par adresse (§13, E3).
- **Deux cas à ne pas confondre.** (a) Notre paire groupée elle-même retournée : elle ouvre ses N
  adresses. (b) Notre deny groupé qui retient, derrière lui, une autre de nos règles retournée qui attend
  une autre carte : retirer A de ce deny ouvre A vers cette carte si la règle retournée la couvre. Le garde
  juge alors par trafic retiré, adresse par adresse et sens par sens : A reste dans la liste (`kept`) si
  son retrait ouvre une autre carte, les autres adresses ne sont pas retenues pour elle.
- **Écrire sur une paire groupée retournée n'a pas de réponse d'usage.** Le garde d'aujourd'hui juge une
  suppression ; réécrire une règle retournée est un geste nouveau. Lever A en réécrivant la paire sans A la
  remet en refus pour toutes les autres (ce que la réaffirmation ferait), mais c'est une écriture sur une
  règle qu'un tiers vient de changer, hors du chemin de la réaffirmation ; et un ajout de B sur la même
  carte la réécrirait de même. C'est une politique nouvelle : la question BLK2-Q2.

**Si on se trompe.** Une carte d'escalade qui dit « une règle retournée » sans les adresses :
l'opérateur sous-estime ce qui est ouvert, et en `human_only` personne ne le referme. Un garde jugé par
paire et non par adresse : la levée de A retenue parce qu'une règle retournée couvre B, ou l'inverse, A
levée alors qu'une règle retournée la laisse passer derrière. Un ajout qui réécrit en refus une paire que
le mode ou la remise laissaient retournée : une décision de l'opérateur reprise sans qu'il le sache.

## 5. L'ordre face aux allow du client (I4D), l'ombre, le port de la menace

**Aujourd'hui.** `_plan_block` (`blocks.py:71`) juge chaque adresse. Quatre distinctions :

- **Contournement et exposition** (`_shadowing_rules`, `nsg.py:36`, `:67-95`). Une allow placée avant le
  numéro choisi qui laisse passer l'attaquant vers la carte est un contournement si elle ouvre le port de
  la menace (`threat_port`, ou tout port s'il est inconnu), une exposition sinon. **En sortie, toute allow
  qui laisse passer la carte vers l'attaquant est un contournement, quel que soit le port.** Une allow qui
  porte un nom de Glorfindel est examinée comme les autres (`nsg.py:73-78,98-114`) ; seuls nos deny sont
  écartés comme preuve qu'une allow est sans effet (`_dropped_first`).
- **Le repli sur le NSG du sous-réseau** (`alt_nsg`, ISO4b, `_block_ip_vm`, `blocks.py:159-175`). Il est
  essayé quand le plan est contourné, d'un contournement certain ou incertain, et qu'un autre NSG existe.
  La paire y va seulement si son plan y est meilleur : ni incertain, et (le premier plan certain, ou celui-ci sans
  contournement). Sinon, le premier NSG est relu sous son verrou, et la paire y reste.
- **Ce que dit le résultat** : `bypass`, `exposure` et `precedence_unknown` selon le cas
  (`nsg.py:144-165`, `_report_block_shadowing`, appelée par `blocks.py:273` et `:396`). `bypassed` et
  `drop_to` sont des données du plan (`_plan_block`, `blocks.py:101-122`), pas du résultat.
- **I4D ne refuse pas le PUT.** `_allows_passed_by_its_replacement` (`nsg.py:251-293`) garde en place un
  ancien deny candidat à la suppression, qui tient une adresse actuelle de la carte, quand une allow de
  même sens s'intercale entre lui et son remplaçant, même sans chevauchement de trafic prouvé, ou quand
  un numéro est illisible (`before_allow`, `blocks.py:106-115`). La graine 1618 qui l'a trouvé concernait
  l'isolation (`_plan_isolation`, `isolation.py:447-463`), qui partage cette fonction. **Un ancien deny
  qui tient l'adresse d'une autre carte de la VM** (cette carte a repris l'ancienne adresse) n'a pas de remplaçant pour elle
  quand le blocage, ciblé sur les adresses de la carte (`covers`), est réécrit : toute allow placée
  après lui compte, au-delà du numéro du remplaçant, et il reste (INV11, #2000 : sans cela, l'allow
  443 du sous-réseau et celle du NSG de l'autre carte rouvraient la VM bloquée). Le blocage par carte
  seul passe `covers` ; l'isolation et le blocage groupé l'appellent encore sans. `covers` ne vérifie pas
  que ce NSG gouverne l'autre carte : un deny peut rester, dit gardé, là où rien ne s'ouvrait, jusqu'au
  déblocage ; cela n'ouvre rien.
- **La réécriture en place (#2009) : limite d'INV11, levée par INV13.** La garde ne voit que les deny de
  l'autre paire de noms, écartés par `drop`. Sans règle retournée, la paire de la carte est réécrite sous
  ses propres noms (un PUT) : le deny qui tenait l'adresse de l'autre carte disparaissait sans passer par
  `drop`. Sur la VM à deux cartes de la séquence d'INV11, blocage → l'adresse de la première carte change
  → celle de la seconde change → blocage rouvrait le 443 de la seconde (I5), en entrée comme en sortie ;
  de même avec deux isolements (rouge dès v0.5.0). Depuis INV13, la paire réécrite en place tient les
  adresses de la carte et toute adresse de la VM que son deny tenait déjà, de son côté (`_rewrite_holds`,
  `nsg.py:296`, appelée par `blocks.py:120` et `isolation.py:468`) ; une adresse qui
  n'est plus à la VM part, comme avant, et rien d'une autre VM n'est gardé. Comme `beyond`,
  `_rewrite_holds` ne vérifie pas que ce NSG gouverne l'autre carte ; c'est sans danger : l'adresse gardée
  est celle de la VM, rien d'une autre VM n'est ouvert, ni coupé de plus qu'avant la réécriture (R-A08, la
  troisième limite ci-dessous). **Limites connues, qui restent** :
  - la paire groupée (BLK2b, derrière son interrupteur) écrit encore son côté carte sur les seules
    adresses de la carte (`_grouped_lists`, `nic_side`) ; la même séquence la met en défaut (INV13b, à
    venir) ;
  - la garde d'I4D reçoit `covers` réduit aux adresses de la carte (`blocks.py:105-110`), pas ce que la
    remplaçante tient vraiment : une remplaçante déjà là peut tenir l'adresse gardée, et l'ancien deny
    reste alors, dit gardé ; c'est conservateur, donc sûr ;
  - `note_same_address` (`fallback_reach.py:76`, appelée par `isolation.py:169`) ne redit pas R-A08
    pour l'adresse gardée : si elle coupe aussi une carte d'un autre VNet à la même adresse, ce n'est
    pas dit ; la coupure existait déjà avant la réécriture, ce n'est pas une régression.

Tout est **par adresse**.

**Avec une paire par carte (tranché ici).** Le plan reste par adresse ; le regroupement se fait à
l'écriture.

- Chaque adresse ajoutée est jugée comme aujourd'hui, au numéro de la paire de sa carte sur ce NSG.
  Une adresse contournée sur le NSG de la carte va dans la paire groupée de la carte **sur le NSG du
  sous-réseau**, selon la même règle de repli : une carte peut avoir une paire sur chaque NSG qui la
  gouverne, chacune avec ses adresses. Le placement de l'adresse dans l'état dit laquelle.
- Le port de la menace reste dans l'entrée de l'adresse. La règle groupée refuse tous les ports, comme
  aujourd'hui ; le port ne sert qu'au jugement d'ombre de son adresse, en entrée (la sortie juge tous les
  ports).
- Le résultat de `block_suspicious_ip` reste celui d'une adresse (`bypass`, `exposure`,
  `precedence_unknown`) : l'interface ne change pas, les appelants (`agent.py`, `action_breaker.py`,
  `gestures.py`, `queue_watch.py`, `cli.py`, `exposed_blocks.py`, `internet_lift.py`, la réaffirmation)
  non plus.
- **Une réécriture ne fait jamais descendre la paire derrière une allow.** `_pair_priorities` garde le
  numéro d'une règle à nous s'il est plus petit, **dans sa direction** (I5R) : la paire réécrite sous le
  même nom ne peut que garder son numéro ou monter (un numéro plus petit), jamais passer derrière une allow
  qu'elle précédait, dans chaque sens pris seul. Le jugement d'ombre de chaque adresse se refait à chaque
  écriture, au numéro écrit, sur une seule lecture du NSG ; son coût croît avec le nombre d'adresses et de
  règles.
- **Le vrai risque est ailleurs : une adresse qui change de règle.** Quand une adresse quitte une règle
  pour une autre, d'un autre nom ou sur un autre NSG, placée plus loin, ce qui passait entre les deux
  numéros passe. Cela arrive dans quatre chemins : la migration (§7, sa paire par adresse remplacée par la
  paire groupée) ; le second nom (I4A, la liste qui passe sous `-b-`) ; le NSG du sous-réseau (`alt_nsg`,
  l'adresse qui part du NSG de la carte) ; la promotion en périmètre (§8). I4D juge chacun, **ancienne
  règle par ancienne règle**, dans chaque sens : une ancienne règle placée avant une allow que la nouvelle
  suit reste en place, et c'est dit (`before_allow`). BLK2b1 garde ce jugement pour chaque ancienne règle
  que l'écriture remplace, pas pour la paire groupée comme un tout.

**Si on se trompe.** Un jugement par paire : une allow du client pour 198.51.100.0/24 placée avant la
paire, et l'adresse 192.0.2.10 dite contournée, ou 198.51.100.7 dite tenue alors qu'elle passe. Une
adresse qui passe de sa paire par adresse en 210 à la paire groupée en 250, une allow du client en 230
entre les deux, et l'ancienne paire supprimée : l'adresse passe par l'allow, sans que rien ne le dise.
Une non-descente jugée sur un seul sens : la sortie passe derrière une allow sortante que l'entrée ne
voyait pas.

## 6. Les priorités, et la borne 100–999 de Q29

**Aujourd'hui.** `_pair_priorities(rules, in, out, start, step, taken)` (`nsg.py:221-245`) prend le
premier numéro libre dans `range(start, 4000, step)`, dans chaque direction ; elle peut donc rendre deux
numéros différents pour l'entrée et la sortie. Une règle à nous garde son numéro s'il est plus petit, dans
sa direction (I5R) ; notre `-out` retournée en `Inbound` compte comme un numéro pris (RB1). Un blocage part
de 200 par pas de 10 (`blocks.py:101`, et `:395` pour le périmètre). Aucune raison n'est écrite pour ce
pas, ni dans le code, ni dans `docs/`. L'isolement prend le premier numéro libre à partir de 100, par pas
de 1 (`isolation.py:449`). Le registre (R-B07) dit : au 81e blocage d'un NSG, le numéro passe 1000, hors de
la plage 100–999 que `docs/azure.md` promet à Glorfindel, là où vont les allow du client. C'est vrai de 81
paires qui prennent chacune un numéro neuf sur un NSG libre au départ ; des numéros déjà pris (l'isolement,
d'autres paires, une règle du client dans la plage) avancent ce point. Q29 (§0.3), mot pour mot : « Un
lot : les 200 blocages tiennent dans 100–999, ou le blocage de trop est refusé et le dit. »

**Avec une paire par carte (tranché ici).** Trois choses à ne pas confondre : la borne des numéros neufs,
le nombre de numéros libres (les « places »), et le nombre de paires.

- **Un changement de convention : le pas passe de 10 à 1, de 200 à 999.** Ce n'est pas Q29 qui
  l'impose : avec la paire groupée, 80 numéros (200 à 990 par pas de 10) tiendraient 80 cartes, et les
  200 blocages de Q29 tiendraient dès qu'ils viennent de moins de 80 cartes. Le pas de 1 sert deux cas
  que le pas de 10 ne tient pas : le périmètre reste par adresse (BLK2-Q4, option 1), un numéro par
  adresse sur le NSG du sous-réseau ; et un NSG de sous-réseau peut gouverner plus de 80 cartes
  bloquées. Le pas de 10 ne gardait de place à personne : les allow du client restent au-delà de 999
  (`docs/azure.md`), et l'isolement prend déjà ses numéros par pas de 1. Ce qui change pour qui lit un
  NSG : les numéros de nos blocages ne sont plus des dizaines. `docs/azure.md` le dit avec BLK2b1.
- **La borne des numéros neufs : 200 à 999, refusé et dit au-delà, jamais écrit à 1000 ou plus.** Le
  résultat dit `priority_range_full` avec le NSG ; la carte d'escalade le dit ; aucune règle n'est écrite.
  C'est la seconde branche de Q29.
- **Les places : 800 au plus, souvent moins.** 800 est un maximum théorique, sur un NSG où rien d'autre
  ne prend de numéro entre 200 et 999. Chaque numéro déjà pris en retire une, dans sa direction : une
  isolation au-delà de 199, une règle du client dans la plage malgré la promesse, une paire dont l'entrée
  et la sortie ont pris deux numéros différents. Le refus peut donc tomber avant le 801e détenteur.
- **Les paires** : un numéro par carte et par NSG pour les blocages, plus un par adresse de périmètre.
  Sur le NSG d'une carte, une paire de blocage en tout (deux avec le second nom, ou une paire `vm6`). Sur
  le NSG d'un sous-réseau, une paire par carte derrière lui qui a un blocage, plus une par adresse de
  périmètre. Le nombre d'adresses par carte ne compte pas ici : il est borné par §10.
- **L'historique garde ses numéros.** I5R garde le numéro plus petit d'une règle à nous : une paire peut
  donc ressortir sous 200 si une règle à nous y était déjà, et une ancienne paire par adresse posée à 1000
  ou plus (au-delà de la 80e) reste à son numéro pendant la coexistence, jusqu'à ce qu'elle parte. La borne
  vaut pour les numéros neufs ; la migration (§7) remplace une ancienne paire hors de la plage par la
  paire groupée dans 200–999, qui monte, jamais ne descend.

**Si on se trompe.** Un pas de 10 gardé : 200 blocages venus de 200 cartes derrière un même NSG de
sous-réseau ne tiennent plus dans la plage, la 81e carte est refusée, et Q29 n'est pas tenue.
Un numéro écrit à 1000 ou plus : la paire passe derrière une allow du client, et « dit contourné » ne
l'empêche pas. Une borne appliquée aux adresses et non aux paires : des refus sans raison sur une VM qui a
beaucoup d'adresses. « 800 places » promis comme une capacité : un refus plus tôt, que rien n'annonçait.

## 7. Migrer les paires déjà posées par adresse

**Aujourd'hui.** Rien à migrer : une seule forme écrite. Les formes plus anciennes de noms (SHA-1,
sans marque) sont lues seulement, et chaque lecteur a sa preuve :

- `_older_rule_bases`, `_legacy_rule_base` (`network.py`) : la levée d'une adresse les lit par leur nom ;
- `sweep_vm_rules` (`sweep.py:38`, `reset --from-azure`) balaie par VM ;
- `find_orphan_rules` (`sweep.py:290`) ne lit que les deny à nos préfixes portant une marque, et
  consulte l'état, les VM tenues, les règles retournées et l'abonnement avant de dire une règle
  retirable (`sweep.py:290-307,349-399`) : un nom sans marque ne passe pas son filtre ;
- la levée d'une VM supprimée (`_gone_vm_blocks`, `unblock.py:388-405`) filtre par le **préfixe de
  l'adresse** (`_block_rule_prefix(ip)`), même quand les cartes de la VM sont connues.

**Avec une paire par carte.** Au déploiement de BLK2b, les NSG portent des paires par adresse (le banc :
60 paires de blocage sur un même NSG, signalé le 07/12). Chaque lecteur doit lire les deux formes tant
qu'une paire par adresse existe :

- **la console** lit l'état local, une entrée par adresse : rien ne change pour elle, sinon la carte
  d'escalade d'une paire retournée (§4) ;
- **`glorfindel unblock`** passe par `unblock_ip` : il lève l'adresse de la paire groupée, ou supprime sa
  paire par adresse, selon ce qu'il trouve, sous le verrou de la VM (§2) ;
- **`reset --from-azure`** (`_do_reset_from_azure`, `cli.py:1565`) balaie par VM : il doit reconnaître
  `glorfindel-block-vm-…-<marque>` par son nom complet attendu, comme il reconnaît aujourd'hui les noms
  par l'adresse ;
- **le balayage des orphelines** lit la marque à la fin du nom : un nom groupé la porte au même endroit,
  à vérifier par un test de BLK2b ; une orpheline groupée coupe N adresses vers la VM qui a repris
  l'adresse privée, et sa carte d'escalade le dit ;
- **la levée d'une VM supprimée** (Q30, ISO22b) filtre aujourd'hui par le préfixe de l'adresse : une
  adresse dans une paire groupée n'y a pas de nom. Elle doit lire le contenu, adresse par adresse, sur les
  NSG hors des placements aussi. Et elle ne supprime jamais une paire groupée qui protège encore une
  carte vivante : une carte survit à sa VM et peut être rattachée à une autre ; sa marque est alors celle
  d'une carte vivante, et la paire protège la nouvelle VM. Même règle pour le balayage de `reset`.

Ce que la migration fait, quel que soit son moment (tranché ici) :

- **Écrire d'abord, retirer ensuite, sous `_vm_lock`, par étapes reprises** : l'intention notée, avec les
  placements source et cible ; chaque moitié de la paire groupée écrite avec ce qu'Azure y tient, relu
  moitié par moitié, plus l'adresse migrée — jamais les membres de l'état rejugés (§2 ; F1 de la relecture
  de BLK2b4, ci-dessous) ; relue par son contenu exact, des deux côtés ; le placement neuf persisté ; puis les paires par adresse retirées,
  une par une (§13, E2).
- **I4D juge chaque ancienne paire** (§5) : `_allows_passed_by_its_replacement` compare son numéro à
  celui de la paire groupée ; une ancienne paire placée avant une allow du client que la paire groupée
  suit **reste en place, et c'est dit** (`before_allow`, comme `_plan_block` le fait déjà pour `drop`,
  `blocks.py:98`). Elle part plus tard, avec la levée de son adresse.
- **Un NSG plein peut empêcher d'écrire avant de retirer**, même quand le résultat final tiendrait : la
  paire groupée a besoin d'un numéro et de ses préfixes avant que les anciennes libèrent les leurs. Les
  anciennes paires restent alors, et c'est dit ; la migration réessaie à la passe suivante.
- **C'est une écriture neuve, pas une réaffirmation.** La réaffirmation repose ce qui manque ; la
  migration change la forme de ce qui est en place. Elle ne prend aucune décision de blocage neuve
  (chaque adresse migrée l'était déjà), mais elle écrit sur Azure. Sur une VM en `human_only`, elle
  dérogerait à I5 et au contrat de ce mode : c'est BLK2-Q1.

Le moment de la migration, et son passage en `human_only`, n'ont pas de réponse d'usage : c'est la
question BLK2-Q1.

**Livré par BLK2b4 (éteint)** — BLK2-Q1 « Watch partout » : avant chaque passe de réaffirmation, la watch
migre les paires par adresse de chaque VM vers sa paire groupée (`migrate_pass`,
`glorfindel/response/grouped_migration.py`, appelée par `_watch_reassert_pass`), dans **tous les modes,
`human_only` compris** : une dérogation nommée à I5 et au contrat de ce mode, la forme seule, dite dans le
journal de la watch et sur une carte `grouped_migrated` par ensemble (sévérité basse, ce n'est pas une
décision). Jamais sur une configuration illisible (la watch n'alerte alors que, U4). Le connecteur
(`migrate_grouped`, `glorfindel/providers/azure/grouped_migrate.py`), sous `_vm_lock` (`_one_writer`), un
verrou de NSG à la fois (ISO17) :
- n'écrit aucune adresse dont l'ancienne paire n'est pas un refus entier sur Azure : une paire absente, une
  moitié seule ou une paire retournée (I4B) restent telles quelles, rien n'est écrit, c'est dit ; la
  réaffirmation, selon le mode, en juge (M2591) ;
- ne change que la forme (relecture r1, F1) : chaque moitié de la paire groupée reçoit ce qu'**Azure** y
  tient maintenant, moitié par moitié, plus l'adresse migrée, à son numéro — jamais les membres de l'état
  rejugés (un membre qu'Azure ne tient plus n'est pas réécrit : ce serait un blocage, M5613) ni l'union des
  deux moitiés (une adresse étrangère tenue dans un seul sens le reste, M5614) ; les numéros des moitiés
  présentes sont gardés, la paire groupée n'est jamais remontée au-dessus d'une allow (M5615) ; une paire
  groupée dont quelqu'un a changé la forme (un protocole, un port de destination ou de source) n'est jamais
  réécrite à tous les ports : rien n'est écrit, la réaffirmation en juge selon le mode (relecture r2, N2,
  M5622) ;
- note l'intention (`migrating_from`, E2), écrit la paire groupée avec l'admission du §10, la relit des
  deux côtés, **persiste le placement groupé à côté de l'ancien** (M2588), puis seulement retire l'ancienne
  paire (M2570) ;
- juge chaque ancienne paire par I4D, sous le premier nom de la carte comme sous le second (le défaut
  d'origine de M2516 : M2571, M5565), et dans l'autre sens avant d'écrire : une paire groupée de numéro plus
  petit dont une allow la sépare de l'ancienne garde l'ancienne, rien n'est écrit (M5616) ; une forme ou un
  côté de carte changés aussi ; gardée, elle reste dans l'entrée, elle n'est ni comptée migrée (M5617) ni
  choisie de nouveau aux passes suivantes (M5618), et c'est dit (`before_allow`) ;
- une adresse que la garde refuse maintenant (`blockable_ip`) est migrée quand même — tenue sur Azure, le
  refus en vigueur reste (ISO9) — et c'est dit sur la carte `grouped_migrated` (M5620) ;
- tourne dans son propre `try`, avant celui de la réaffirmation : une exception de la migration ne saute
  jamais la réaffirmation (M5619) ;
- migre là où est l'ancienne paire : le NSG de la carte, ou celui du sous-réseau (`alt_nsg`, ISO4b) ;
- se reprend : une écriture refusée laisse l'ancienne paire et la marque, un crash entre le placement et
  le retrait laisse les deux placements ; la passe suivante finit (`_migrate_done` : l'ancien placement
  ôté, le miroir de l'entrée déplacé vers la paire groupée, la marque effacée) — seulement derrière une
  paire groupée qui bloque encore l'adresse entière dans les deux sens (`_deny_blocks` : protocole `*`,
  tous ports, côté de carte) ; rétrécie par quelqu'un entre-temps, l'ancienne paire reste et rien n'est
  écrit (relecture r2, N1, M5621).

**Complété par BLK2b4b (éteint)** — trois cas où, la voie groupée allumée dans les tests, la migration ou la
promotion ouvrait un flux (le tri d'une relecture croisée de BLK2b4), et les gardes de l'appel :
- **une ancienne paire qui déborde de la carte reste** (On1, `_old_half_why`) : chaque moitié n'est reprise
  que si son côté carte (la destination entrante, la source sortante) ne nomme que des adresses que la carte
  porte **maintenant**. Sur un NSG partagé, une adresse passée d'une VM à une autre laisse l'ancienne paire
  bloquer l'attaquant pour la nouvelle : migrée, la paire groupée ne la couvre plus et le retrait ouvrirait ce
  flux. Elle reste, et c'est dit (« spills past the NIC's addresses now »), la reprise comprise (M5623). Les
  anciennes paires du périmètre (BLK2b3) n'ont pas cette faille : leur côté carte doit déjà être `*` ;
- **seuls les noms jugés sont retirés** (On2) : la migration ne supprime que le nom du placement et son
  `-out`, ceux que `_kept_why` a jugés, jamais le second nom de la carte (`…-b-…`) ni un nom qu'elle n'a pas
  lu (M5624). La levée (`unblock_ip`) garde son comportement ;
- **la promotion se prouve sur l'état d'aujourd'hui** (On4, `grouped_cover.py`) : la couverture du
  périmètre se juge sur les adresses de la carte relues maintenant et le côté carte de la paire groupée relu
  chez Azure, jamais sur les adresses notées dans le placement (M5625). La carte illisible : rien n'est
  prouvé, l'adresse reste dans la paire groupée, c'est dit ;
- **l'appel lit ses gardes avant le verrou** (Off1, On3, `_migration_gate`, `connector.py`) : l'interrupteur
  éteint, `migrate_grouped` rend `off` sans prendre le verrou de la VM ni rien lire (sur main, chaque appel,
  M5626) ; en `dry_run`, de même ; loin de la watch (`grouped_host` posé par la CLI), il refuse, rien de lu ni
  d'écrit : la migration n'appartient qu'à la watch (BLK2-Q5, M5627) ;
- **la liste du périmètre se rejuge sur la lecture d'où elle s'écrit** (limite 1 de la relecture r5 de
  BLK2b3, `perimeter_list.py`) : la migration `form_only` relit la paire avant de l'écrire ; cette lecture-là
  est jugée de nouveau (`list_form_why`, son sens et ses seules adresses). Une règle retournée par un tiers
  entre les deux lectures n'est jamais écrite en membre `*` : rien n'est écrit, c'est dit (M5629).

**Si on se trompe.** Un lecteur qui ne lit qu'une forme : `reset --from-azure` laisse les paires
groupées, ou une levée dit « levé » sur la paire par adresse alors que l'adresse reste dans la paire
groupée. Une migration qui supprime avant d'écrire : un trou, où l'adresse passe. Une migration hors du
verrou de la VM : une expiration qui court en même temps lève une adresse que la migration réécrit. Une
migration qui retire une ancienne paire sans I4D : l'adresse passe par l'allow du client que l'ancienne
paire précédait (§5). Une levée de VM supprimée qui supprime par la marque seule : la VM qui a repris la
carte perd ses blocages.

## 8. Le périmètre du sous-réseau : par adresse, ou une liste par NSG

**Aujourd'hui.** `_block_ip_subnet` (`blocks.py:278`) écrit une paire `glorfindel-block-<adresse>`
(sans VM ni marque) sur le NSG du sous-réseau, de l'attaquant vers `*`. Plusieurs VM peuvent la nommer :
elle ne tombe qu'avec tous ses détenteurs (BLK1c). La promotion d'un blocage de VM en périmètre
(`replace=True`, « Extend to subnet ») écrit d'abord le périmètre, puis retire le blocage de la VM
(`_promote`, `perimeter.py:305-359`, I4P). Elle garde les placements de la VM hors du périmètre, illisibles,
retenus par le garde ou en échec (`blocks.py:374-390,404-419`). Mais le calcul d'ombre du périmètre suit
la promotion (`blocks.py:405-410,447-450`) : il ne juge pas, avant le retrait, que le périmètre couvre ce
que la paire de la VM refusait. Une allow du client peut donc déjà précéder le deny neuf du périmètre.
Chaque écriture de périmètre est notée dans `perimeter_writes.jsonl` (`pair_journal.py`, L1W).

**Avec une paire par carte.** Deux formes possibles : garder une paire par adresse, ou une liste par
NSG, comme la règle de L8 en 101. C'est la question BLK2-Q4. Quoi qu'elle réponde, la promotion change
d'une seule façon : elle écrit le périmètre, puis **réécrit** la paire groupée de la VM sans l'adresse
(au lieu de supprimer une paire), toujours dans cet ordre, et **seulement après la preuve de couverture**
(tranché ici) : le périmètre relu, et jugé dans chaque sens comme une nouvelle règle qui remplace
l'ancienne (I4D, §5). Exemple : A est refusée par la paire de la carte en 210 sur le NSG du sous-réseau,
le périmètre est posé en 250, une allow du client pour A en 230 ; si la réécriture retire A de la paire en
210, A passe. Avec la preuve, A reste dans la paire de la carte, et c'est dit. Les placements hors de la
portée du périmètre, ou dans le doute, restent ; le résultat est partiel s'il en reste un nécessaire.

**Si on se trompe.** Une liste par NSG faite sans regarder BLK1c : une paire partagée par plusieurs
détenteurs devient une liste partagée par plusieurs adresses et plusieurs détenteurs chacune, et la
levée d'une adresse réécrit une règle que d'autres VM tiennent. Une promotion qui réécrit la paire de la
VM avant d'écrire le périmètre, ou sans juger sa couverture : un trou.

**Q4 tranchée → périmètre en liste dans BLK2b3, verrou par NSG ; M2591 (Q1) redécrit par BLK2b4, M2592 (Q4) par BLK2b3.** BLK2b1 ne touche au périmètre que pour la promotion (elle sort l'adresse de la paire
groupée de la carte au lieu de supprimer une paire, `_promote`, `perimeter.py`) et pour le pas de 1 (§6) ;
la preuve de couverture avant la réécriture reste à BLK2b2, comme aujourd'hui pour la paire par adresse.

**Livré par BLK2b4 (éteint)** : la preuve de couverture avant la réécriture (`uncovered`,
`glorfindel/providers/azure/grouped_cover.py`, M2576). Les deux règles du périmètre relues, chacune un refus
de l'adresse dans son sens, tout port, toutes les adresses de la carte (`_deny_blocks` ; depuis BLK2b4b,
celles que la carte porte maintenant et le côté carte de la paire groupée relu chez Azure, jamais celles
notées dans le placement : On4, M5625 ; la carte illisible, rien n'est prouvé) ; sur le NSG de la
paire groupée, aucune allow entre la règle groupée et celle du périmètre (I4D, la règle groupée jugée comme
une ancienne que le périmètre remplace) ; sur un autre NSG, aucune allow du NSG du périmètre avant son refus
(`_shadowing_rules`, préséance inconnue comprise). Sans preuve (une règle illisible, absente, retournée ou
réduite, une allow entre), l'adresse reste dans la paire groupée, c'est dit dans `guarded`, et la promotion
est partielle. Un membre abandonné ou gardé dans un seul sens par le rejugement de la réécriture figure
aussi dans le résultat (la limite (a) de BLK2b2).

**Livré par BLK2b3 (éteint ; BLK2-Q4 « Liste par NSG, la nôtre »)** — `glorfindel/providers/azure/perimeter_list.py`,
mutants M2592, M5577 à M5584, M5663 à M5669, M5672 à M5675, `tests/unit/test_perimeter_list.py`. Rien n'est allumé : interrupteur éteint,
`_block_ip_subnet` écrit la paire par adresse d'aujourd'hui, et rien ne change sur `main`.
- **La liste.** Une paire par NSG, `glorfindel-block-perimeter-<empreinte>` et `-out`
  (`glorfindel-block-perimeter6-` pour IPv6). L'empreinte : 16 caractères hexadécimaux du SHA-256 de
  « rg/nom » en minuscules, aucun nom d'infra (`grouped_names.perimeter_base`). Aucun lecteur d'un nom
  d'adresse ne la lit comme une adresse, ni comme la paire groupée d'une VM. Ses membres se réécrivent
  depuis l'état (les entrées qui la détiennent), sous le verrou du NSG. Une liste vide est supprimée,
  jamais écrite vide.
- **BLK1c refait.** Une adresse ne sort de la liste que quand tous ses détenteurs l'ont lâchée
  (`_lift_perimeter_list`, M2592). Un fichier de blocage illisible garde l'adresse : ses détenteurs sont
  inconnus. La levée d'un détenteur parmi d'autres répond `unblocked` et dit `perimeter_kept`.
- **Le verrou par NSG (L27, BLK2-Q5).** Un verrou de fil plus un `flock` par NSG, à côté de `_vm_lock`.
  L'ordre : le verrou de la VM d'abord, puis un NSG à la fois (`OneNsgAtATime`), donc pas d'interblocage.
  Il est relâché pendant la promotion, qui prend le sien, puis repris pour sauver l'entrée (M5579).
- **L1W refait.** Chaque réécriture est notée dans `perimeter_writes.jsonl` (`note_pair_write`) : avant,
  après, l'adresse ajoutée ou retirée, et les détenteurs (M5577). Ses lecteurs suivent. La mémoire de la
  réaffirmation (`_written_since`) et le contrôle des écritures non notées lisent une écriture de la liste
  comme celle d'une adresse seulement là où elle la tient (`rg/nsg/règle|adresse`, M5578).
- **L'intention avant le PUT.** `perimeter_on` est sur le disque avant l'écriture de la liste (M5580). Un
  refus avant tout PUT la retire. Un PUT qui a levé la garde, et l'adresse reste détenue : une carte de
  plus, jamais une adresse sans détenteur.
- **La promotion.** Elle écrit d'abord dans la liste, puis réécrit la paire de la VM sans l'adresse. La
  preuve de couverture (`uncovered`) se juge sur la liste (M5581).
- **La migration.** Une paire de périmètre par adresse passe dans la liste par la voie de BLK2b4
  (`migrate_grouped`, `perimeter_movable`). La liste est écrite, l'entrée persistée avec `perimeter_from`,
  puis seulement l'ancienne paire retirée. I4D : une allow entre l'ancienne paire et la liste la garde, et
  c'est dit (M5582). Un crash à sa suppression la laisse notée, et la passe suivante finit. La forme
  seule, jamais un flux (relectures r1 à r4) :
  - la liste reçoit ce qu'Azure y tient maintenant, moitié par moitié, plus l'adresse déplacée, jamais
    les membres de l'état (`form_only`, comme `_migrate_lists` de BLK2b4). Un membre qu'Azure a perdu
    reste perdu, dans tous les modes : c'est à la réaffirmation de le juger, selon le mode de sa VM
    (M5668) ;
  - une liste rétrécie par quelqu'un (un protocole, un port, ou son autre côté : la destination en entrée,
    la source en sortie, plus `*`) n'est jamais réécrite par la migration : la migration l'écrirait dans
    la forme entière de Glorfindel (protocole `*`, tous ports, `*` de l'autre côté) et fermerait un flux,
    dans tous les modes. La liste reste telle quelle, rien n'est écrit, et c'est dit (une ligne `kept` :
    « the list's form changed by someone », à la réaffirmation de la juger ; `list_form_why`, le
    `_whole_form` de BLK2b4, relecture r3, M5672). Un blocage ou une levée d'une autre adresse qui
    réécrit une liste rétrécie la remet entière, comme une réaffirmation (L1W, hors de la migration) ;
  - plus largement, la migration ne remet aucun attribut de la liste qu'un tiers a changé (relecture r4,
    comme `_kept_why` de BLK2b4) : chaque règle présente se lit comme la migration l'écrirait, sinon une
    ligne `kept`, rien d'écrit. Son sens : une règle retournée (l'entrante passée en sortie, ou l'inverse)
    lirait son autre côté, `*`, comme ses membres ; la migration écrirait une deny de `*` et fermerait tous
    les flux de ce côté derrière le NSG du sous-réseau, `human_only` compris (« the list's direction
    turned by someone », M5673). Ses membres : `*`, `any`, une plage, une étiquette ou un groupe de
    sécurité d'application ne sont jamais des membres (le PUT perdrait le groupe ; « the list holds
    something else than addresses », M5674). Son numéro : déplacé par quelqu'un après une allow du client
    dans son sens, la réécriture le remonterait avant elle et fermerait ce qu'elle laisse passer (« the
    list's number moved by someone after an allow », M5675). Ce qui n'ouvre ni ne ferme rien n'est pas comparé :
    son nom est celui de la liste, sa description n'est pas écrite. Une règle absente est réécrite avec
    l'adresse déplacée seule, que son ancienne paire bloque déjà ; une règle tournée en allow est refusée
    avant toute écriture (BLK2-Q2, un échec dit, retenté) : aucun flux ne change ;
  - une ancienne paire qui couvre plus que son adresse (une source ajoutée, un /24) ou rétrécie (un port,
    un protocole) n'est ni reprise ni supprimée : gardée telle quelle, et c'est dit (`old_pair_why`,
    M5663). Le même contrôle se refait juste avant la suppression (`_retire_old_perimeter`, M5664) : la
    reprise sur `perimeter_from` et le chemin du blocage le passent aussi ;
  - une allow du client entre le numéro prévu de la liste, avant l'ancienne paire, et l'ancienne paire :
    déplacée, elle fermerait plus. L'ancienne paire est gardée, et c'est dit (`closes_more`, M5665) ;
  - hors de l'hôte de la watch, une adresse que l'état ne connaît pas dans l'ancienne paire refuse sa
    suppression, comme à toute levée (BLK2-Q5, M5667).
- **Les gardes.** `blockable_ip` sur chaque adresse, forme seule (§9). Avant d'écrire, un membre est
  rejugé ; un membre que le garde refuse maintenant et qu'Azure a perdu est abandonné, et c'est dit
  (BLK2-Q6, M5584). L'abandon vaut pour tous ses détenteurs, sans jamais écrire l'état d'une autre VM :
  l'état d'une VM ne s'écrit que sous son verrou (`_vm_lock`), et le rédacteur ne tient que le sien
  (relecture r2). Chaque autre VM qui le tenait dans la liste est dite (`held_elsewhere`, sa carte
  `protected_block`) ; son entrée reste jusqu'à son propre chemin, sous son verrou : sa prochaine
  écriture de la liste l'abandonne (le rejugement), sa levée la retire, et la passe d'ISO9 la dit.
  Aucun détenteur ne réécrit le membre tant que le garde le refuse : chaque écriture le rejuge, et
  chaque blocage passe par `blockable_ip` (M5666, M5669). Une adresse d'un tiers dans la liste est
  gardée et dite (BLK2-Q3). Une liste
  retournée en allow n'est jamais réécrite par un ajout (`ListTurned`, BLK2-Q2) : la réaffirmation la
  remet (`putting_back`). Hors de l'hôte de la watch, une adresse que l'état ne connaît pas refuse
  l'ajout (BLK2-Q5).
- **L'admission et BLK1.** La liste est comptée une fois dans l'admission (§10). BLK1 compte chaque
  adresse de la liste comme sa propre paire, une seule fois quel que soit le nombre de détenteurs (M5583).
- **La machine à invariants** tourne avec la liste (`test_invariants_grouped.py`). Ses oracles lisent la
  liste du NSG là où ils lisaient la paire de l'adresse (`_perimeter_list`, `_perimeter_names`, par le
  contenu, A0), et ceux de BLK2b2 tiennent. Éteint, ils ne changent rien. F1 n'est pas tiré par la
  machine (r1) ; F2 l'est depuis BLK2b4c :
  - F1 : la machine ne sonde qu'un attaquant, et une paire élargie à d'autres adresses ne change pas
    ses flux. Il faudrait une seconde adresse sondée dans tous les oracles.
  - F2 : la règle candidate de la relecture r1 (une paire de périmètre par adresse, poussée après les
    allows du client, puis migrée : `perimeter_per_address`, `an_old_perimeter_pair_past_an_allow`)
    est dans la machine groupée depuis BLK2b4c. Sans `closes_more`, son oracle de `migrate` échouait en
    200 séquences. Elle avait fait sortir un échec d'I7 (graine `3400…6703`) : une paire groupée de VM
    laissée après une levée qui répond `not_found`. Rejouée par BLK2b4c, la cause n'est ni la règle ni
    une paire retournée d'une autre carte, comme BLK2b4b le supposait : c'est bien `_unplaced_blocks`.
    La carte qui porte la paire (db-nic-1) n'a pas de NSG à elle, son entrée est perdue, et le NSG du
    sous-réseau (nsg-subnet) lui est retiré. La levée cherchait sur chaque NSG ses noms par adresse,
    jamais sa paire groupée. Elle la cherche aussi, par son contenu (`_sweep_grouped`), et la graine
    passe à 200 avec la règle (§14, BLK2b4c).

  F1 et F2 restent tenus aussi par les tests du lot (M5663, M5664, M5665).
- **Limites, hors du lot et non aggravées** : C4, `drop_failed`, une adresse seule, `-b` sur une allow,
  `*` dans une liste (BLK2b4, §14).
- **Ce qui reste ouvert.**
  - Une migration qui a écrit la liste en partie garde `perimeter_on`. `perimeter_movable` ne la reprend
    qu'à la levée : elle reste bloquée sans le dire (`migrate_grouped` répond `nothing`) jusqu'à une
    levée de l'adresse. Rien n'est ouvert ni fermé : l'ancienne paire reste, la moitié de liste tient
    l'adresse. BLK2b5 la dira (une ligne `kept` de la passe).
  - Une liste se réécrit depuis l'état : écrite pour une autre adresse, par un blocage ou une levée,
    elle remet les membres qu'Azure a perdus et que l'état tient encore (L1W : « réécrite, elle
    revient »), quel que soit le mode du détenteur. Jamais la migration, qui ne fait que la forme. Le
    rejugement (BLK2-Q6) les juge d'abord ; un membre que le garde refuse maintenant est abandonné.
  - L'entrée d'un autre détenteur d'un membre abandonné reste jusqu'à son propre chemin (ci-dessus). Si
    sa protection est levée avant, c'est un blocage tenu comme un autre, celui d'ISO9 : la prochaine
    écriture de la liste le remet (L1W), et la réaffirmation le juge selon le mode de sa VM.
  - Le plafond compte l'ancienne paire et la liste pendant une coexistence.
  - Une ancienne paire sur un autre NSG que celui de la liste est gardée, et c'est dit.

## 9. Le garde : jamais ce qui coupe trop

**Aujourd'hui.** Chaque blocage passe par `blockable_ip` (`policy.py:419`) avant toute écriture :
`single_host_ip` refuse `*`, `any`, un préfixe plus large qu'une adresse, une étiquette de service
(`Internet`, `VirtualNetwork`…) ; `protection` refuse la plateforme, `never_block`, le réseau du client
(SEC2), une origine attendue (SEC2d) ; la zone exposée est bloquable, 24 h (SEC2c : un hôte d'un VNet du
client). Une liste `never_block` illisible refuse tout.

**Avec une paire par carte (tranché ici).** La paire groupée garde la règle d'ISO9 telle qu'elle est ;
elle distingue ce qui n'a jamais pu être un blocage de ce qui l'était et est devenu protégé.

- **L'adresse ajoutée est jugée par `blockable_ip`, comme aujourd'hui**, forme et protection : refusée,
  elle n'entre pas dans la liste, et le résultat le dit. Un hôte interne syntaxiquement valide (hors du
  VNet de la carte, dans le réseau du client) reste refusé par la couche `protection` à l'ajout (SEC2) ;
  la forme seule ne le refuserait pas. Rien ne change pour l'ajout.
- **Le garde de forme juge chaque adresse de chaque écriture, et seulement la forme.** Avant chaque
  PUT, chaque adresse de la liste passe par la forme de `single_host_ip` et n'est pas une adresse de la
  carte elle-même : jamais `*`, `any`, `0.0.0.0/0`, `::/0`, `Internet`, `VirtualNetwork`,
  `AzureLoadBalancer` ou toute étiquette, un préfixe plus large qu'une adresse, une adresse privée de la
  carte. Le côté des adresses bloquées est jugé dans les deux sens : la source de l'entrée et la
  destination de la sortie. Une telle entrée n'a jamais pu passer le garde à son ajout : elle vient d'un
  état édité ou abîmé. Elle n'est pas écrite, et c'est dit sur la carte d'escalade de la VM (l'adresse,
  la raison) ; le reste de la liste s'écrit. Raison : une liste réécrite cent fois porte les entrées
  d'avant, et une seule entrée de cette sorte coupe la VM de tout Internet à chaque réécriture.
- **Le VNet de la carte et le réseau du client ne sont pas jugés par le garde de forme**, mais par la
  couche `protection`, qui ne retire rien d'une liste (ci-dessous). Une adresse de la zone exposée est
  dans un VNet du client, souvent celui de la carte : bloquée à son ajout, elle doit rester dans la liste
  quand une autre est ajoutée. Un test de BLK2b1 le tient : une adresse de la zone exposée, dans le VNet
  de la carte, reste dans la liste après l'ajout d'une autre.
- **Une adresse devenue protégée depuis son blocage reste dans la liste (ISO9, R-B06).** Mise dans
  `never_block`, devenue une adresse du client (SEC2), de la plateforme ou une origine attendue : la
  couche de `protection` (`policy.refuses_block`) ne la retire pas de la liste écrite. Elle reste
  refusée ; la réaffirmation la rejuge à chaque passe et le dit quand le fait change, sur une carte
  `protected_block` (`glorfindel/reassert_protected.py`, la marque `protected_said` sur son entrée),
  qui donne la levée par la CLI ; elle n'est **jamais levée seule**, seul un humain la lève. Seul un
  blocage de la zone exposée garde son expiration, protégé ou non (ISO9b). Raison : c'est la règle
  tranchée par ISO9, et la paire groupée n'y change rien ; la renverser en silence lèverait une adresse
  qu'un attaquant tient peut-être encore, sur le seul fait qu'une liste a changé.
- **Garder un refus ISO9 effectif n'est pas en recréer un disparu.** Aujourd'hui, la réaffirmation d'une
  adresse devenue protégée repasse par `blockable_ip` (`blocks.py:58`) et échoue : une paire disparue n'est
  pas reposée. Avec une liste, l'adresse reviendrait par la réparation d'une autre adresse ou par la
  migration : un refus neuf sur un pair devenu interne. Que faire d'un refus ISO9 disparu est BLK2-Q6.
- **Une entrée attestée n'est pas une entrée sans provenance.** Une adresse qui a une entrée d'état a
  passé `blockable_ip` à son ajout ; une adresse lue dans notre règle sans entrée n'a rien passé (BLK2-Q3).
- **Une liste vide n'est jamais écrite** (§3).
- La destination de l'entrée (les adresses privées de la carte) se calcule comme aujourd'hui
  (`_scope_to_nic`, `_ip_scoped`, §1) : le joker n'est que le repli d'une carte sans adresse privée.

**Si on se trompe.** Un garde de forme qui ne juge que l'adresse ajoutée : un `0.0.0.0/0` glissé dans
l'état devient un refus de tout Internet pour la VM, réécrit à chaque blocage. Un garde de forme qui juge
aussi le VNet : l'adresse d'un hôte de la zone exposée qui attaque une VM du même VNet est retirée de la
liste à chaque réécriture, une levée hors de son expiration de 24 h. Une liste vide écrite comme `*` : la
VM coupée de tout. La couche de `protection` appliquée à la réécriture : une adresse qu'on vient de mettre
dans `never_block` est levée à la prochaine écriture sur la carte, sans carte `protected_block`, contre
ISO9 ; un mutant de BLK2b1 la retire ainsi (§14).

## 10. Les limites d'Azure

Lues le 07/12/2026. Chaque ligne cite sa source telle qu'elle est écrite. Ce qui n'y est pas est à
mesurer (§12).

| Limite | Ce que dit la source | Source |
|---|---|---|
| Nom d'une règle | « A unique name within the network security group. The name can be up to 80 characters long. It must begin with a word character, and it must end with a word character or with `_`. The name can contain word characters, `.`, `-`, or `\_`. » | [Network security groups overview](https://learn.microsoft.com/en-us/azure/virtual-network/network-security-groups-overview) |
| Priorité | « A number between 100 and 4096. Rules are processed in priority order, with lower numbers processed before higher numbers… Once traffic matches a rule, processing stops. » | même page |
| Même priorité | « You can't create two security rules with the same priority and direction. » | même page |
| Plusieurs adresses dans une règle | « Augmented security rules allow specifying multiple individual IP addresses and ranges in a single rule. However, you can't specify multiple service tags or application groups in a single rule. » | même page |
| Combien d'adresses dans une règle | « There are limits to the number of addresses, ranges, and ports that you can specify in a security rule. » — renvoie à la page des limites, qui ne donne pas de chiffre par règle | même page |
| Connexions en cours | « New or updated rules in a network security group apply exclusively to new connections, leaving existing connections unaffected by the changes. » | même page |
| Règles par NSG | « NSG rules per NSG \| 2,000 » | [Azure subscription and service limits](https://learn.microsoft.com/en-us/azure/azure-resource-manager/management/azure-subscription-service-limits), « Networking limits - Azure Resource Manager », par région et par abonnement |
| Adresses par NSG | « IP addresses and ranges specified for source or destination in a security group (The limit applies separately to source and destination) \| 6,000 » | même page |
| NSG par abonnement | « Network Security Groups \| 5,000 » | même page |
| Description | « A description for this rule. Restricted to 140 chars. » | [Security Rules - Create Or Update](https://learn.microsoft.com/en-us/rest/api/virtualnetwork/security-rules/create-or-update), api-version 2026-03-01 |
| Priorité (API) | « The value can be between 100 and 4096. The priority number must be unique for each rule in the collection. » | même page |
| ETag | « A unique read-only string that changes whenever the resource is updated. » Aucun en-tête `If-Match` n'est listé pour le PUT. | même page |

Ce que la note en tire :

- **Deux phrases sur l'unicité des numéros.** La vue d'ensemble dit « same priority and direction » ;
  la page de l'API, « unique for each rule in the collection ». Le code suit la première
  (`_pair_priorities` cherche un numéro libre par direction), et le faux Azure aussi. Si la seconde était
  vraie au sens strict, une paire dont l'entrée et la sortie ont le même numéro serait refusée : à
  confirmer par M3, avec la paire telle qu'on l'écrit.
- **Un écart à dire, sur le nombre de règles.** Le commentaire historique de `CAP_PER_NSG`
  (`internet_blocks.py:5`), repris par R-B07 et `docs/azure.md` (BLK1), disait qu'Azure tient 1000 règles
  par NSG. La page des limites lue le 07/12 dit 2,000. Ni l'un ni l'autre n'est mesuré (M3). BLK2b4 a
  repris les trois textes : 2,000 selon la page, non mesuré. **La limite de
  règles compte encore** avec la paire groupée : 800 numéros font au plus 1 600 règles de blocage, et le
  NSG porte aussi les règles du client, de l'isolement et des périmètres ; 1 600 règles de blocage et 401
  autres passent 2,000. L'admission compte toutes les règles du NSG.
- **La limite de 6,000 adresses par NSG compte de chaque côté.** Elle s'applique séparément à la source
  et à la destination, pour toutes les règles du NSG, entrée et sortie ensemble : à l'entrée, la source
  porte les adresses bloquées et la destination les adresses privées des cartes ; à la sortie, l'inverse.
  Chaque côté compte donc les adresses bloquées d'une direction et les adresses de cartes de l'autre, plus
  les préfixes des règles du client, de l'isolement, des périmètres, et le recouvrement de la migration
  (§7).
- **Une admission par NSG et par direction, sous `_nsg_lock`** (tranché ici) : avant d'écrire, le
  nombre de règles et de préfixes de chaque côté est recompté sur la lecture du NSG, règles du client et
  anciens placements compris ; au-delà, refusé et dit. Elle ne prend qu'un verrou de NSG à la fois (ISO17,
  `blocks.py:243-267`). Elle ne passe jamais avant le plafond de BLK1 (§13, E5).
- **Aucun chiffre par règle** n'est publié sur ces deux pages : à mesurer (M1). BLK2b refuse et dit
  au-delà du chiffre mesuré, comme pour la plage (§6) ; avant la mesure, il refuse au-delà de 200
  adresses par paire. Ce 200 est une borne du produit, provisoire, reprise du plafond de BLK1 par NSG ;
  pas une capacité d'Azure attestée.
- **Le mélange IPv4 et IPv6** dans une même règle n'est dit nulle part sur ces pages : à mesurer (M5).
- **Livré par BLK2b4 (éteint)** : l'admission (`admit`, `glorfindel/providers/azure/grouped_limits.py`),
  appelée par l'ajout, la migration et la remise avant tout PUT, sur la lecture du NSG que tient le plan
  (sous son verrou de NSG) : le NSG tel qu'il sera, nos deux règles remplacées, au plus 2,000 règles
  (`nsg_full`) ; chaque côté (sources, destinations) au plus 6,000 adresses, un `*` et une étiquette de
  service non comptés (`nsg_full`) ; au plus 200 adresses par règle de la paire (`pair_full`), **moins la
  place que BLK1 peut faire** : les membres que BLK1 lèverait (hors zone exposée, pas posés à la main)
  comptés d'abord (`liftable`, E5, M5571). Au-delà, rien n'est écrit, et le refus le dit. Une coexistence
  (une ancienne paire et la paire groupée d'un même NSG) compte pour une adresse dans le plafond de BLK1
  (`internet_blocks._pairs`, M2595).
- **Une adresse ajoutée à une paire ne coupe pas une session déjà ouverte** depuis elle : c'est déjà
  vrai d'une paire neuve, la source le dit des deux. La paire groupée ne change rien ici ; la coupure des
  sessions reste le travail de l'isolement.

## 11. La machine à invariants

**Aujourd'hui.** `tests/unit/test_invariants.py` (I1–I12, L1–L4, U1, `:22-98`), sur
`tests/unit/fake_azure.py`. Ses oracles viennent du journal du test, jamais des marqueurs du code (A0).
Un seul attaquant : `ATTACKER = "192.31.196.7"` (`fake_azure.py:1174`), essayé sur douze chemins
(`ATTACKER_WAYS`, `fake_azure.py:1185` : entrée et sortie, ports 22, 443 et 8080, TCP et UDP), chacun
depuis deux ports source (`SOURCE_PORTS`, `:1193`). La règle de blocage de la machine appelle
`block_suspicious_ip(ATTACKER, rid, scope="vm", threat_port=port)` (`test_invariants.py:1747-1756`) ; le
périmètre a sa propre opération (`:1817-1825`). Le faux Azure lit déjà plusieurs préfixes par règle
(`_side`, `:1271-1280`), refuse deux règles à la même priorité dans la même direction
(`SecurityRuleConflict`, `:679-696`) et applique la règle de nom (80 caractères, en hypothèse). Il
n'applique ni limite de règles par NSG, ni limite de préfixes, ni plage 100–4096, ni ETag.
`tests/unit/test_invariant_regressions.py` : 355 séquences figées ; 144 dont le nom de la fonction répond
à `def test_.*(block|perimet)`, 149 à `def test_.*(block|perimeter|unblock|lift)` ; 147 lignes qui citent
`glorfindel-block-`. 37 fichiers `test_*.py` de `tests/unit` citent ce préfixe (40 avec les trois corps
du SDK de `tests/unit/sdk_bodies/`).

**La voie groupée allumée (BLK2b2).** La même machine, l'interrupteur allumé du premier pas à la fin de
sa remise en état (I7) : `tests/unit/test_invariants_grouped.py`, sa propre fabrique
(`GroupedIsolationMachine`, sa propre clé dans la base d'Hypothesis), ses oracles ceux de
`test_invariants.py`, qui acceptent « gardée » comme « kept: » (`_KEPT`). Un fichier à part : celui de la
machine Azure ne tient qu'un test (CI10b, CI12, `tests/unit/test_workflows.py`). Elle tourne avec le
reste de la suite, pas la nuit (§14, BLK2b2). Elle coûte ce que coûte la machine Azure, que CI12 a
mesurée, parmi quatre processus à 500 séquences, au-delà des 480 s de faulthandler (des workers tués) :
dans un worker de xdist (`PYTEST_XDIST_WORKER` posé), son budget est plafonné à 200 séquences
(`XDIST_CAP`, `grouped_settings()`), quoi que demande `GLORFINDEL_INVARIANT_EXAMPLES` ; seule, hors
xdist, elle prend le budget entier. Le budget entier en CI attend une étape de workflow, un geste de
Jonathan (§14).

**Avec une paire par carte (tranché ici, pour BLK2b).**

- **Au moins trois attaquants** : `ATTACKERS`, trois adresses (une IPv4, une seconde IPv4, une IPv6),
  bloquées et levées dans n'importe quel ordre. Avec un seul, une liste n'a jamais deux éléments, et
  aucune propriété ne voit une adresse perdue par une réécriture. Les tests à une adresse restent.
- **Une propriété de plus, tirée du journal, pas « à tout moment ».** Une propriété qui dirait « à tout
  moment, chaque adresse bloquée est refusée » échouerait à bon droit : pendant une dérive d'un tiers, une
  pose incomplète, une préséance déclarée (`precedence_unknown`), une remise consommée, une VM en
  `human_only`. Elle se construit depuis les événements du journal : pour chaque carte, chaque direction,
  chaque port de destination et de source et chaque protocole, ce qui doit être refusé (un refus écrit et
  intact), ce qui peut être ouvert et doit être dit (une dérive, une pose partielle, une préséance dite,
  une paire laissée retournée en `human_only`), et ce que tiennent d'autres protections (un autre blocage,
  une isolation, un périmètre). Une adresse que le journal dit levée ne passe que si le réseau du client
  la laisse passer aussi. Une adresse devenue protégée depuis son blocage reste refusée (ISO9). Son nom
  est donné par BLK2b1, à la suite de la docstring ; I1–I12, L1–L4 et U1 restent tels quels.
- **Ce que le faux Azure doit apprendre** : la plage 100–4096 (refus au-delà) ; un plafond de préfixes
  par règle et par NSG, de chaque côté, réglé sur la mesure (M1, M2), refusé comme Azure le refuse ; le
  plafond de règles par NSG (M3) ; le mélange IPv4 et IPv6, accepté ou refusé selon M5 ; l'ETag et
  `If-Match`, seulement si M4 le confirme. Chacun avec la mention « mesuré au banc le … » ou
  « hypothèse », comme le reste de sa docstring.
  **Livré par BLK2b4** : le faux Azure refuse (400), à l'écriture par le SDK, une priorité hors de
  100–4096, la 2,001e règle d'un NSG, et la 6,001e adresse d'un côté (`_over_limits`, `fake_azure.py`),
  chacun en HYPOTHÈSE (les chiffres de la page, à mesurer : M2 à M4) ; un oracle indépendant, ses chiffres
  écrits à part, atteint chaque limite (`test_the_fake_refuses_past_each_limit_of_azures_page`, M2577).
  Ce qu'une séquence de la machine sème sans le SDK (une règle d'un tiers posée directement) n'est pas
  borné. Le plancher épargnait les règles forensiques de la quarantaine (`UNDER_THE_FLOOR`, 90 et
  70–89) : **mesuré au banc le 21/12/2026** (M4), Azure refuse 90 (« Allowed range 100-4096 ») ;
  QPR1 retire l'épargne et pose ces règles dans la plage (R-A10,
  [`registre-isolation.md`](registre-isolation.md)). La machine allumée gagne
  deux règles : un blocage par adresse (l'interrupteur éteint pour lui seul), et la migration sous la
  faute tirée, dont l'oracle lit les flux de l'attaquant sur le faux Azure : ni plus ouverts ni plus
  fermés après qu'avant, sur chaque VM vivante (la forme seule, BLK2-Q1). BLK2b4c y ajoute F2 (§8).
  La machine ne retire jamais une adresse d'une carte sans la remplacer : le débordement d'une ancienne
  paire (On1, §7) n'y est pas tiré, seulement par son test (`test_grouped_form_only.py`, M5623) — un
  mouvement du monde à ajouter (BLK2b5, §14).
- **Les oracles qui changent** : ceux qui cherchent une règle de blocage par son nom d'adresse. Ils
  lisent le contenu (la source porte l'adresse), plus le nom. Les oracles qui jugent un flux, par
  l'évaluation des NSG, ne changent pas.
- **Les séquences figées** : leurs pas restent ; les assertions qui citent un nom de règle sont
  réécrites. Chaque séquence est rejouée avant et après, et celles qui changent d'issue sont dites dans
  la PR, une par une. Celles qui mènent par une paire par adresse déjà posée deviennent les tests de la
  migration (§7).

**Si on se trompe.** Un seul attaquant gardé : la perte d'une adresse par réécriture, le défaut le plus
probable de BLK2b, n'est jamais tirée. Un faux Azure plus permissif qu'Azure : la machine passe, le banc
échoue. Des oracles qui lisent le nom : ils prouvent la forme, pas le blocage. Une propriété « à tout
moment » : des échecs légitimes, puis une propriété affaiblie pour les faire taire.

## 12. La mesure au banc, avec BLK1

Chaque mesure dit ce qui la confirme et ce qui l'infirme. Aucune ne se lance sans Jonathan (une
écriture sur le NSG du banc). M1 à M4 et M8 se font sur un NSG jetable du banc, sans VM derrière ; M5,
M6, M7 et M9 demandent la VM du banc.

| | Ce qu'on mesure | Confirme | Infirme |
|---|---|---|---|
| M1 | Une règle `Deny` dont la source porte 2, 200, 1000, puis 4000 adresses (documentation et plages réservées), puis, après le premier refus, une recherche par moitiés entre la dernière taille acceptée et la première refusée | chaque PUT accepté, relu à l'identique ; le premier refusé donne le chiffre et le code d'erreur | un refus à 200 ou moins : la paire groupée doit se couper en plusieurs règles |
| M2 | Plusieurs paires sur un NSG, jusqu'à dépasser 6,000 adresses en source, puis en destination, chaque côté compté seul | le refus tombe au-delà de 6,000, du côté dépassé seul | un refus plus tôt, ou aucun : le chiffre de la page est faux pour ce cas |
| M3 | Des règles sur un NSG jetable, jusqu'au refus, dont des paires à même numéro dans les deux sens ; le code d'erreur dit si c'est le quota du NSG ou un quota régional | le refus tombe après la 2,000e, au quota du NSG ; les paires à même numéro acceptées | un refus après la 1,000e : le commentaire du code avait raison, la page est fausse ; une paire à même numéro refusée |
| M4 | Un PUT avec `If-Match` et un ETag périmé, puis à jour ; la même chose pour une création et une suppression | 412 sur le périmé, succès sur le bon | succès sur le périmé : l'en-tête est ignoré, `_vm_lock` reste seul |
| M5 | Une règle dont la source porte une IPv4 et une IPv6, dans les deux sens, avec la VM derrière | le PUT accepté, les deux familles filtrées dans les deux sens | refusé : une seconde paire `vm6` par carte (§1) |
| M6 | La VM du banc, une paire groupée à deux adresses ; on lève l'une, l'autre reste ; des connexions **nouvelles** depuis chaque adresse, pendant la réécriture (deux sources de sonde à tenir au banc) | la levée n'ouvre que l'adresse levée ; l'autre reste refusée dans les deux sens | l'autre passe, même un instant : la réécriture n'est pas atomique côté Azure, et la levée doit passer par une paire de transition |
| M7 | Le temps entre le PUT d'une liste et l'effet sur une sonde, pour une adresse ajoutée à une paire et pour une paire neuve | les deux du même ordre | la réécriture beaucoup plus lente : le délai du blocage autonome grandit |
| M8 | Un nom de 80 caractères (la VM coupée), un de 81 | le premier accepté, le second refusé | une autre borne : le calcul de `_placement_rule_base` est à revoir |
| M9 | L'expiration de BLK1 sur une paire groupée : trois adresses, une vue il y a plus de 7 jours | la passe lève celle-là seule, la paire réécrite, les deux autres tenues ; l'état et `internet_lifts.jsonl` le disent | la paire supprimée, ou rien levé |

Le carnet du banc reçoit chacune, avec sa date.

**Limites connues de ces mesures et de la propriété** (une phrase chacune) :

- M1 donne un seuil entre deux tailles essayées, pas plus fin que sa recherche, et peut mêler la limite
  par règle et celle par NSG si on ne les sépare pas.
- M2 ne vaut que pour le côté qu'il remplit : chaque côté se mesure seul.
- M3 dépend du contexte (région, abonnement, quotas déjà pris), et ce contexte est noté avec le chiffre.
- M4 ne dit rien des écritures simultanées de deux hôtes au-delà de l'en-tête lui-même.
- M5 ne prouve le filtrage qu'avec la VM derrière ; l'API seule ne dit que l'acceptation.
- M6 sans fuite fixe la résolution de la mesure (l'intervalle des sondes), pas une atomicité générale.
- M7 est un ordre de grandeur sur le banc, pas une borne.
- M8 ne dit que la longueur, pas les caractères refusés.
- M9 se fait avec la VM du banc et avec BLK1 ; il ne dit rien de la zone exposée.
- La propriété neuve de la machine (§11) ne vaut que pour les événements que le journal du test porte,
  et sur un faux Azure réglé sur ces mesures.

## 13. Les exigences avant d'écrire une paire groupée

La relecture croisée de cette note (07/12) a trouvé six chemins que le code d'aujourd'hui confirme, et
que la paire groupée casse si BLK2b ne les tient pas. Chacun est une exigence : **BLK2b ne laisse écrire
aucune paire groupée tant qu'elle n'est pas tenue** (l'interrupteur de BLK2b1, §14). Pour chacun : le
chemin, ce qui casse, ce qui le tient. Ce qui demande un arbitrage est une question du §16.

- **E1. Perte d'état, ou absence de blocage.**
  - Chemin : la liste écrite vient de l'état (§2) ; un fichier d'état se résout depuis l'identité de la
    VM, et peut manquer ou être mis de côté (`state.py:378,450-466`) ; la levée sans état existe pour ça
    (`unblock.py:163-167,251-328`).
  - Ce qui casse : A et B dans la paire, le fichier perdu ; la watch ajoute C et écrit [C], ou
    l'opérateur lève A et écrit [] : B est levée. Réécrire la liste lue sur Azure à la place pérenniserait
    un préfixe large, une étiquette ou une adresse interne qu'un tiers y aurait mis.
  - Ce qui le tient : aucune écriture n'ôte de la liste lue une adresse sans entrée d'état, sauf
    l'adresse qu'on lève ; le reste suit la réponse de BLK2-Q3. La même règle pour la watch, la CLI et la
    migration. Un test : état perdu, A et B dans la paire, ajout de C : B toujours refusée. Mutant de
    BLK2b2 (M2594).
- **E2. Le point de validation d'un ajout, d'une levée, d'une migration.**
  - Chemin : `put_counted` (`landed.py:28-40`), `unblocking_at` (`unblock.py:118,171-188`), sa reprise qui
    ne fait que dire (`reassert.py:418-430`).
  - Ce qui casse : lever A sur [A, B], l'entrée [B] écrite, la sortie en 429 ; les deux PUT ont en fait
    abouti, mais le processus tombe avant d'effacer l'état : l'ajout de C remet A des deux côtés. Migrer
    A : la paire groupée écrite, l'ancienne supprimée, un crash avant d'enregistrer le nouveau placement :
    l'ajout suivant ne trouve plus A dans la liste à écrire. Ou l'ancien deny supprimé après un seul des
    deux PUT groupés : A ouverte dans l'autre sens.
  - Ce qui le tient : avant le premier PUT, l'intention persistée avec les placements source et cible,
    par (NSG, carte, nom, direction) ; après chaque PUT, le contenu exact relu des deux côtés (E4) et la
    préséance jugée (§5) ; le nouveau placement persisté **avant** toute suppression d'un ancien ; un
    ancien encore nécessaire gardé (I4D). La reprise refait chaque étape de façon idempotente, y compris
    la dernière adresse retirée (la paire supprimée), une réponse 429 ambiguë, un état qui ne s'écrit pas
    (disque plein : rien n'est supprimé), un ancien deny gardé par I4D. Mutants de BLK2b1 : l'intention
    persistée après le PUT (M2513), la relecture par présence après un 429 (M2514), le placement noté
    avant la relecture qui le confirme (M2515) ; de BLK2b2 : l'ancien retiré avant que le nouveau
    placement soit persisté (M2588).
- **E3. La réaffirmation d'une adresse et le droit d'une autre.**
  - Chemin : la réaffirmation juge chaque entrée, sa remise unique (`reasserted_at`) et le mode de la VM
    (`reassert.py:503-513`), puis réécrit par `block_suspicious_ip` (`reassert.py:524-558`).
  - Ce qui casse : A a déjà consommé sa remise, B vient de perdre sa couverture, la paire est passée en
    `Allow` ; la remise de B réécrit aussi A en refus, contre « deux retraits ont l'air voulus ». À
    l'inverse, ne laisser réparer que par A peut laisser B ouverte sans remise. Et un ajout ou une
    expiration de B réécrit en refus une paire que BLK2-Q2 ou le mode laissaient retournée.
  - Ce qui le tient (tranché ici, défaut sûr) : le droit de remise se compte **par paire**, plus par
    adresse ; une paire groupée retirée ou retournée est remise une fois, hors `human_only`, puis seulement
    dite ; une adresse ajoutée depuis ne rend pas un droit neuf à la paire. Une réécriture vérifie chaque
    adresse et chaque sens après coup (E4). Ce que fait un ajout sur une paire retournée est BLK2-Q2 ; ce
    que devient une adresse ISO9 dont le refus a disparu est BLK2-Q6. Mutant de BLK2b2 (M2589).
- **E4. La présence d'une adresse ne prouve pas l'égalité du filtre.**
  - Chemin : `_block_pair_state` appelle `_deny_blocks` pour une adresse (`block_pair.py:16-32`,
    `nsg.py:391-405`) ; `_names_every` accepte une couverture par un préfixe ou un joker
    (`nsg_addresses.py:241-254`).
  - Ce qui casse : une règle changée en `0.0.0.0/0`, ou en [A, une adresse du client], est dite présente à
    la reprise de A, et continue à couper un trafic de plus.
  - Ce qui le tient : sur une lecture fraîche, comparer pour chaque règle de la paire les deux ensembles
    canoniques exacts (sources, destinations), le sens, l'action, les ports et le protocole, à ce qui a été
    écrit ; un écart est une dérive, dite, et réécrite selon E1 et E3. Mutant de BLK2b1 (M2514).
- **E5. Placement physique, blocage logique, détention partagée : trois clés.**
  - Chemin : `internet_blocks._pairs`, `_unit`, `over_cap`, leurs déstructurations
    (`internet_blocks.py:180-181,188,245`), la relecture du plafond (`internet_lift.py:189-198`),
    `_shared_with` (`internet_lift.py:213`).
  - Ce qui casse : une clé (NSG, règle, adresse) compte A deux fois pendant une coexistence (un ancien deny
    gardé par I4D, le second nom, un réessai, une promotion qui garde un placement) ; au 200e blocage
    logique, ce 201e placement lève une autre adresse due au seul plafond. Une clé (NSG, adresse)
    fusionnerait deux VM. Une admission (§10) qui refuse le 201e avant que BLK1 ait levé ses plus anciens
    empêche le plafond de faire place sur une carte saturée.
  - Ce qui le tient : l'unité de BLK1 est (VM, adresse), comptée une fois quel que soit le nombre de ses
    placements ; la détention partagée reste (NSG, nom), pour le périmètre seul ; les placements à
    nettoyer sont (NSG, carte, nom, famille). Chaque consommateur est repris, une carte à deux cartes sur un
    même NSG comprise. BLK1 lève ses plus anciens avant que l'admission ne juge. Mutants de BLK2b1 (M2511,
    M2512) et de BLK2b2 (M2595).
- **E6. Une autorité par VM, ou une coordination.**
  - Chemin : la CLI d'un autre hôte (§2), `_state_here_said` (`cli.py:443-456`), le battement local et
    `_vm_lock` (`locks.py:86`), qui ne valent que pour l'hôte qui les tient
    ([`modele-de-menace.md`](modele-de-menace.md), « Deux écrivains d'une même VM sur deux hôtes »).
  - Ce qui casse : deux hôtes avec une watch vivante passent un contrôle par le battement ; deux écrivains
    voient la paire absente et écrivent chacun leur liste ; un ETag relu avant le PUT ne protège ni
    l'absence ni un état incomplet. Une lecture qui ne regarde que l'entrée ou le premier nom manque la
    sortie ou le second nom. Pendant le déploiement, une CLI d'une version antérieure ne connaît pas la
    paire groupée (son `unblock` dit `not_found` sur une adresse groupée).
  - Ce qui le tient : la réponse de BLK2-Q5, en place avant l'activation : une autorité unique par VM,
    ou une coordination qui couvre la création, la réécriture, la suppression et la reprise ; chaque
    lecture porte sur les deux sens et les deux noms. Mutant de BLK2b2 (M2575).

## 14. Le découpage de BLK2b

**Tranché ici : deux lots, l'un après l'autre, et BLK2b1 n'active rien.** Raison : 37 fichiers de tests
citent le préfixe (40 avec les corps du SDK), et les modules touchés sont à quelques lignes du plafond de
500 (`blocks.py` 496, `unblock.py` 494, `network.py` 499, `sweep.py` 493 ; `test_actions_split.py`,
`test_file_sizes.py`) : chacun devra se découper en chemin. Un lot seul serait une PR trop large pour une
relecture. Mais les gardes qui décident (BLK2-Q5, Q6, la coexistence sûre, les refus de capacité, et ce
qui reste de Q2 et de Q3) sont dans BLK2b2 : **BLK2b1 n'écrit une paire groupée que derrière un
interrupteur éteint par défaut** (`grouped_names.GROUPED`, une constante fausse : aucune configuration ne
la lit, `glorfindel-config.yaml` refuse `block_grouped` comme toute clé inconnue, seuls ses tests
l'allument). Éteint, le code écrit la paire par adresse d'aujourd'hui ; ses chemins de levée (la levée, son
balayage, le reset, la promotion, BLK1) lisent les deux formes, et rien d'autre : la vérification, la
réaffirmation et les lecteurs de la console (`readers.py`) ne lisent que la paire par adresse (BLK2b2).
**Décision de l'Orchestre (07/12) : ce que la note donnait à BLK2b2 se coupe en trois lots**, pour
qu'une relecture puisse tenir chacun ; l'interrupteur reste éteint jusqu'au dernier :
- **BLK2b2** : les gardes qui décident et les reprises (BLK2-Q2, Q3, Q5, Q6, E1, la réaffirmation sur le
  contenu groupé) ; **il n'allume rien** ;
- **BLK2b4** : la migration (BLK2-Q1), I4D par ancienne paire et au second nom, la promotion avec sa
  preuve de couverture, l'admission par NSG et par direction, le faux Azure réglé sur les limites ;
  toujours éteint ;
- **BLK2b5** : l'activation, après la mesure M1 à M9 au banc (§12, un geste de Jonathan), puis le retrait
  de l'interrupteur ;
- **BLK2b3** : le périmètre en liste par NSG (BLK2-Q4), qui reprend M2592 ; **livré, éteint** (§8 :
  M2592, M5577 à M5584).

- **BLK2b1, l'écriture groupée, éteinte.** Ce qui est livré : le nom et la clé (§1) ; la liste depuis
  l'état, sous le verrou, l'intention persistée avant, les levées retenues (`unblock_failed`, ou
  `unblocking_at` seul) et les `placing_at` dans la liste (§2) ; une adresse lue sur Azure sans entrée
  d'état gardée et dite (`foreign`) si le garde de forme et la couche `protection` la laissent, sinon pas
  réécrite et dite (`members_dropped`), à l'ajout, à la levée et à la promotion (BLK2-Q3) ; `_vm_lock` dans
  `unblock_ip` ; la levée par réécriture, après la lecture des deux règles de la paire (une illisible :
  rien d'écrit, `unblock_partial`), la suppression de la paire vide, une règle retournée gardée et dite
  (`kept`, ISO26, la moitié levée de BLK2-Q2) ; un nom groupé lu par son contenu à l'étape 2 de la levée
  et à la promotion, jamais supprimé par ses deux noms ; le balayage par le contenu (`A` et `A/32` la même
  adresse, une moitié manquante : rien d'écrit, `unblock_partial`) ; le reset qui garde une paire visant
  une adresse que la carte ne porte plus ou qu'une autre entrée place, jamais sur la marque seule ; BLK1
  qui compte et lève par adresse (§3, E5) ; le garde de forme sur chaque adresse, forme seule, ISO9
  gardée (§9) ; le jugement d'ombre par adresse, I4D au retrait de la paire par adresse (§5) ; le pas de 1,
  chaque sens à son numéro le plus tôt (I5R), et le refus au-delà de 999 (§6) ; la relecture par contenu
  exact des deux règles avant le placement, après une exception aussi (E4). Un test : l'interrupteur
  absent de la config, rien de groupé n'est écrit. Un test : une adresse de documentation de la zone
  exposée (203.0.113.0/26, dans le VNet de la carte) reste dans la liste après l'ajout d'une autre, et une
  adresse du même VNet hors de la zone, sans entrée, n'est pas réécrite (§9, SEC2 ;
  `test_an_address_of_the_exposed_zone_stays_in_the_list`).
  **Mutants : 30**, tels que livrés (`scripts/mutants/BLK2b1.py`, mesurés par
  `tests/unit/test_grouped_block.py` et `tests/unit/test_grouped_lift.py`, 30/30 pris) : M2500–M2519
  sans M2516 (19), M3837–M3839 (3) et M5534–M5541 (8). Pour chacun, l'écart avec le cahier d'origine
  quand il y en a un (M2516 garde sa ligne, sans mutant) :
  1. M2500 : la liste prise sur la règle lue sur Azure, jamais sur l'état (une adresse que l'état place et
     qu'Azure a perdue n'est pas réécrite). Écart : l'origine disait « l'adresse d'un tiers écrite, jamais
     dite » ; un tiers est maintenant gardé et dit (Q3), l'oracle est l'adresse de l'état perdue ;
  2. M2501 : une adresse en cours de pose (son intention, aucun placement encore) hors de la liste
     suivante : levée en silence par l'ajout d'une autre ;
  3. M2502 : une adresse dont la levée n'a pas abouti (`unblocking_at` seul, ou `unblock_failed`) ôtée de
     la liste par l'ajout d'une autre ; les deux cas sont testés ;
  4. M2503 : la couche `protection` jugée sur chaque membre : une adresse devenue protégée levée par
     l'ajout d'une autre (ISO9 renversée) ;
  5. M2504 : aucun garde de forme sur un membre : l'adresse de la carte écrite dans son propre refus ;
  6. M2505 : la levée supprime la paire (B levée avec A) ;
  7. M2506 : la dernière levée écrit une liste vide au lieu de supprimer la paire ;
  8. M2507 : l'ombre jugée pour chaque membre (l'allow d'une autre adresse lue comme un contournement de
     l'adresse ajoutée) ;
  9. M2508 : le pas de 10 (80 places de 200 à 999 au lieu de 800) ;
  10. M2509 : aucun refus au-delà de 999 ;
  11. M2510 : le balayage de la levée par le nom d'une règle groupée seul (une adresse qu'elle ne porte pas
      la réécrit quand même) ;
  12. M2511 : BLK1 qui clé une paire groupée par sa VM seule : A due, B posée à la main dans la même paire,
      la levée de A retenue pour B (oracle de scénario, la levée) ;
  13. M2512 : BLK1 qui compte les placements, pas les adresses : deux adresses d'une paire comptées une,
      une adresse sur deux paires comptée deux (oracle de scénario, le plafond) ;
  14. M2513 : l'intention persistée après les PUT (une coupure entre les deux : l'adresse dans la liste
      sur Azure, dans aucune entrée) ;
  15. M2514 : la relecture par la présence de la règle (un 429 avant l'écriture confirmé par la règle
      de A déjà là) ;
  16. M2515 : le placement noté avant la relecture des deux règles : la sortante refusée, l'adresse placée
      sur sa moitié entrante seule (le défaut d'origine) ;
  17. M2516 : sans ID livré. Son défaut d'origine, I4D sauté au second nom ou à la migration `alt_nsg`, n'a
      pas de code dans BLK2b1 (ni second nom, ni migration) : reporté à BLK2b2, ci-dessous ;
  18. M2517 : le numéro jugé sur un seul sens : la sortante écrite au numéro de l'entrante, descendue
      derrière ce qu'elle précédait (I5R, le défaut d'origine) ;
  19. M2518 : le joker du côté de la carte sur son propre NSG (L24) ;
  20. M2519 : la couche `protection` sautée quand la paire groupée est appelée directement (SEC2) ;
  21. M3837 : aucune relecture après une exception (un 429 dont l'écriture a abouti lu comme un échec).
      Écart : livré d'abord sous M2515, gardé sous un ID neuf ;
  22. M3838 : I4D sauté au retrait de la paire par adresse, malgré une allow entre elle et la paire
      groupée. Écart : livré d'abord sous M2516, gardé sous un ID neuf ; il ne couvre ni le second nom ni
      l'`alt_nsg` ;
  23. M3839 : la levée réécrit le côté de la carte depuis le mauvais côté (la destination devient les
      attaquants). Écart : livré d'abord sous M2517, gardé sous un ID neuf ;
  24. M5534 : la levée n'écrit que les membres de l'état : B, sur Azure sans entrée, ôtée avec A (BLK2-Q3,
      Codex X1) ;
  25. M5535 : une règle de la paire illisible lue comme absente : l'autre moitié écrite seule (Codex X1) ;
  26. M5536 : une règle retournée dite comme un échec, jamais comme gardée exprès (BLK2-Q2, ISO26) ;
  27. M5537 : l'étape 2 de la levée supprime une règle groupée par son nom : toutes les adresses de la
      paire levées avec elle (Codex X2) ;
  28. M5538 : la promotion supprime une règle groupée nommée sans placement par ses deux noms (Codex X2) ;
  29. M5539 : le balayage lit `A/32` comme une autre adresse que A : la paire qui la porte laissée telle
      quelle (Codex X3) ;
  30. M5540 : le balayage réécrit une moitié de paire seule : `unblocked` dit, l'autre moitié inconnue
      (Codex X3) ;
  31. M5541 : le reset prend une paire groupée sur sa seule marque : une paire qui vise une adresse qu'une
      autre carte porte peut-être maintenant, retirée (Codex X4).

  Aucun mutant propre au garde de la règle retournée dans le reset (`_grouped_reset_hold`, `sweep.py`) :
  il est tenu par les tests du reset.

  **Limites connues de BLK2b1** (rien n'est actif : l'interrupteur est éteint ; chacune est à lever avant
  d'allumer). **Levées par BLK2b2** : la moitié de paire coupée (la reprise de `placing_at`), l'adresse
  étrangère de la promotion dite sous `foreign`, la paire retournée réécrite par l'ajout (M2573), la moitié
  absente à la levée (M5566). Restent : l'audit des numéros, une lecture instantanée (BLK2b4, avec
  l'admission) ; les placements `_gone` de la branche partielle ; le pas de 1 du périmètre (BLK2b3, BLK2b5) :
  - un 429 (ou un crash) avant le PUT de la règle sortante laisse une moitié de paire sur Azure, la
    nouvelle adresse dans le refus entrant seul : l'intention persistée la retrouve, l'adresse n'est pas
    placée (M2515), mais rien ne reprend l'écriture seul ;
  - l'audit des numéros (de 200 à 999 par pas de 1, allumé) reste une lecture instantanée : rien ne
    réserve un numéro entre la lecture et l'écriture ; la preuve que le périmètre remplace le refus de la
    carte à la promotion est à BLK2b2 ;
  - à l'ajout, la branche partielle de l'écriture groupée ne retire pas de l'entrée les placements par
    adresse `_gone` ;
  - allumé, `block_step()` fait passer aussi le périmètre au pas de 1 (conforme au §6), à noter pour
    l'activation ; la liste de périmètre est à BLK2b3 ;
  - à la promotion, une adresse étrangère gardée n'est dite que dans `guarded` et `kept_rules`, pas sous
    `foreign` ;
  - jusqu'à BLK2b2 (M2573), l'ajout réécrit encore en refus une paire groupée qu'un tiers a retournée en
    allow, sans le dire : `_write_grouped` (`grouped_block.py`) écrit les deux règles sans lire leur
    `access`. Une adresse qu'un tiers a ajoutée à cette paire retournée disparaît à la réécriture (la
    lecture des adresses étrangères, `listed`, ne lit qu'un refus). C'est une fermeture, pas un
    relâchement, et c'est inatteignable tant que l'interrupteur est éteint ;
  - à la levée, face à une moitié de paire absente (404), `_lift_grouped` (`grouped_lift.py`) compte
    l'adresse levée pour `ip`, réécrit l'autre moitié sans elle et ne dit rien de la moitié manquante ;
    le balayage, lui, retient une demi-paire (rien n'est écrit, `unblock_partial`).

  **Reporté à BLK2b2** (avant d'allumer) ; ce que BLK2b2 en a fait est dit plus bas, sous son lot :
  - la reprise automatique d'une écriture groupée coupée (un 429 avant le PUT sortant, une intention sans
    placement), et la réaffirmation qui la voit ;
  - le numéro de la paire groupée dans les lecteurs de la console (`readers.py`) ;
  - le défaut d'origine de M2516 : I4D sauté au second nom ou à la migration `alt_nsg` (aucun code dans
    BLK2b1 ; BLK2b2 le numérote dans sa plage) ;
  - les deux tests d'entrelacement (une levée et un ajout concurrents, une expiration pendant une
    écriture) : le faux Azure vit dans un seul processus, et `tests/unit/test_locks.py` lance de vrais
    processus sans lui ; le verrou lui-même est prouvé (`unblock_ip` réécrit la liste sous `_vm_lock`,
    tenu par `_one_writer` de `connector.py`, test `test_the_unblock_holds_the_vms_lock_while_it_rewrites`) ;
  - la carte d'escalade d'une paire retournée qui nomme ses adresses (§4), et celle d'une adresse
    étrangère avec ses deux gestes (BLK2-Q3) ;
  - la machine à trois attaquants et la propriété neuve (§11) ;
  - le second nom à l'ajout sur une paire retournée (l'autre moitié de BLK2-Q2, M2573) : jusque-là,
    l'ajout réécrit la paire retournée en refus sans le dire, et une adresse qu'un tiers y a ajoutée
    disparaît (inatteignable, l'interrupteur éteint) ;
  - la moitié absente d'une paire à la levée, dite comme telle, ou la levée retenue comme au balayage ;
  - la vérification et la réaffirmation sur le contenu groupé, et une intention coupée sans placement vue
    par la réaffirmation ; la mesure IPv6 (M5) ; la carte rattachée à une autre VM (M2590) ; un périmètre
    `partial` terminé par la réaffirmation ; la relecture après un 429 sans exception.

- **BLK2b2, les gardes et les reprises, éteint** (#1822). Ce qui est livré, derrière l'interrupteur :
  - **BLK2-Q2** : l'ajout lit l'`access` des deux règles avant d'écrire ; une paire retournée en allow
    n'est jamais réécrite, l'adresse va sous le second nom, seule, jugée pour l'ombre, et c'est dit
    (`turned`) ; les deux noms retournés : rien n'est écrit, dit ; la carte d'escalade nomme les adresses
    de la paire ; seule la réaffirmation remet la paire en refus (`glorfindel/reassert_grouped.py`) ;
  - **BLK2-Q3 et E1** : une adresse lue sans entrée d'état, gardée à l'ajout (dans les deux règles), à la
    levée, au balayage (les autres adresses de la paire restent, sans être dites : une limite, ci-dessous)
    et à la promotion (`foreign`) ; une carte par ensemble, qui porte `unblock` et `block` pour chacune
    (`glorfindel/response/grouped_cards.py`) ;
  - **BLK2-Q5** : la CLI marque son connecteur (`glorfindel/grouped_host.py`) : sur l'hôte d'une watch
    vivante, rien ne change ; ailleurs, la paire est relue (les deux sens, les deux noms) avant toute
    écriture, et une adresse inconnue de l'état de cet hôte refuse le geste groupé
    (`AwayFromTheWatch`, rien n'est écrit), avec `docker exec -it eregion-watch glorfindel …` et
    `--merge-azure-list` ; ce drapeau écrit l'union, dite (`merged`). La levée et le reset gardent une paire
    qui porte une adresse inconnue ici, et le disent ; le reset ne fusionne jamais. La liste de périmètre
    du NSG est à BLK2b3 ;
  - **BLK2-Q6** : un membre dont le refus n'est pas sur Azure est rejugé par `blockable_ip` avant
    d'être écrit ; refusé, il est abandonné, son entrée close, sa carte `protected_block` ; un refus ISO9
    encore effectif reste ;
  - **la réaffirmation et la vérification sur le contenu groupé** : le droit de remise est celui de la
    paire (une remise consommée par une adresse la rend « dite », pas réécrite, pour les autres) ; une
    pose coupée sans placement (`placing_at`) est reprise une fois, dite en `human_only`, abandonnée si la
    politique la refuse ; la vérification lit le contenu de la paire ; la préparation juge au numéro de
    la paire (`_grouped_number`, `readers.py`) ;
  - **le reset et la levée** : une paire dont la carte est maintenant celle d'une autre VM n'est jamais
    réécrite ni supprimée (M2590) ; une levée ne réécrit jamais une moitié seule (M5566) ; le balayage du
    reset ne prend jamais la paire groupée d'une autre carte pour un blocage de périmètre (M5567) ; une
    moitié seule qui ne tient que l'adresse levée est supprimée (M5568, M5569) ;
  - **la relecture r1 (07/12)** : la reprise d'une pose coupée n'écrit jamais par-dessus une levée humaine
    en échec ou en cours (`unblock_failed`, `unblocking_at` : la levée attend, la reprise aussi, M5533) ;
    `glorfindel respond` écrit par un connecteur marqué comme ceux de `block`, `unblock` et `reset`, jamais
    fusionné (`grouped_host.connector_here`, M5587) ; la levée d'une adresse rejuge les autres membres
    avant d'écrire, comme l'ajout, et dit les abandonnés (`abandoned`, M5599) ; la levée du miroir d'une
    entrée (`nsg`/`rule`) passe la carte d'un placement qui porte sa marque, pour la garde de M2590 ; la
    remise d'une paire retournée dit, sur sa carte et au rapport, les adresses que l'allow nommait sans
    entrée ici, non reportées dans le refus (`not_carried`, BLK2-Q3).
  **Mutants : 14**, M2573, M2574, M2575, M2589, M2590, M2593, M2594 (les définitions ci-dessous), M5566
  (la moitié seule réécrite par la levée), M5567 à M5569 (le balayage, la moitié seule) et, de la relecture
  r1, M5533, M5587, M5599, dans `scripts/mutants/BLK2b2.py`, mesurés par `tests/unit/test_grouped_guards.py`.
  **La machine allumée** : `tests/unit/test_invariants_grouped.py`, la machine de `test_invariants.py`
  telle quelle (ses oracles, tirés du journal, A0), l'interrupteur allumé par sa propre fabrique
  (`GroupedIsolationMachine`) : sa propre clé dans la base d'Hypothesis, et `test_invariants.py` ne tient
  que la machine Azure (CI10b, CI12). Elle tourne avec le reste de la suite, sous xdist à quatre
  processus (`ci.yml`, `invariants-rest` de la porte) : là, son budget est plafonné à 200 séquences
  (`XDIST_CAP`, figé par `test_its_budget_is_capped_under_xdist_and_whole_alone`), car elle coûte ce que
  coûte la machine Azure et CI12 a mesuré celle-ci, parmi quatre processus à 500, au-delà des 480 s de
  faulthandler. Seule, hors xdist, elle prend le budget de l'environnement. L'étape Azure de la nuit
  (`invariants.yml`) ne lance que `test_invariants.py` (une autre étape lance `test_invariants_aws.py`).
  **Le budget entier en CI attend une étape de workflow, un geste de Jonathan** (l'App des sessions n'a
  pas la permission Workflows) : ce fichier seul, après le reste, comme CI12, avec un
  `--ignore=tests/unit/test_invariants_grouped.py` dans l'étape du reste (`ci.yml`, et
  `invariants-rest` de la porte) ; en option, une étape de nuit.
  **Limites connues de BLK2b2** (rien n'est actif : l'interrupteur est éteint ; relevées par la relecture
  r2, chacune portée par le lot qui la lève) :
  - **à BLK2b4** (la promotion) : à la promotion, un membre abandonné par le rejugement a sa carte
    `protected_block` et son entrée close, mais ne figure pas dans le résultat de la promotion
    (`perimeter.py`, `q3`) ;
  - **à BLK2b4** (la migration, les résidus d'avant) : le miroir d'une entrée sans placement qui porte sa
    marque (un résidu ancien ou U7D) se lève sans carte connue : `_mirror_nic` rend `""`, et la garde de
    M2590 ne juge alors rien, comme avant la r1 ;
  - **à BLK2b5** (la liste de contrôle de l'activation) : un membre dont la levée n'a pas abouti reste
    dans la liste (§2) : la remise d'un autre membre l'y réécrit. C'est le statu quo de l'état (son entrée
    dit encore bloqué, sa carte `unblock_failed` redemande la levée, `pair_words` le nomme), pas une
    reprise ; mais la voie par adresse, elle, ne remet pas la paire de ce membre. À cocher avant
    d'allumer : dans `_rejudge`, laisser de côté un membre marqué `unblock_failed` ou `unblocking_at` dont
    Azure ne tient plus le refus.
  **Relevées par une relecture croisée (07/12)**, chacune portée par le lot qui la lève ; l'interrupteur
  éteint, aucune ne se produit, sauf sur un nom groupé forgé par un tiers qui écrit déjà le NSG (le
  balayage, ci-dessous, comme sur main) :
  - **à BLK2b5** : la reprise d'une pose coupée (`resume_placing`, appelée par `reassert.py`) ne lit pas
    l'interrupteur : une intention groupée (`placing_at`) persistée voie allumée, puis l'interrupteur
    éteint (un retour arrière, une release antérieure), est finie par une pose par adresse, et
    `placing_at` reste dans l'entrée : une escalade de trop. `placing_at` ne naît que voie allumée.
    Correction prévue : ne reprendre que voie allumée (`grouped_on()`), ou effacer l'intention après une
    finition par adresse ; un test, éteint, sur une intention persistée ;
  - **à BLK2b5** (une précision de BLK2-Q5) : loin de la watch, la levée relit la paire qu'elle écrit, pas
    les deux noms comme l'ajout : A levée alors qu'une adresse inconnue de cet hôte occupe le second nom,
    la paire de A est supprimée, et rien d'inconnu n'est ôté (le second nom n'est pas écrit). Correction
    prévue : le dire au §16 ;
  - **à BLK2b4 s'il retouche `grouped_block.py` et `grouped_lift.py`, sinon à BLK2b5** : le rejugement de
    BLK2-Q6 (`_rejudge`, à l'ajout et à la levée) se fait sur l'union des deux sens, et la même liste est
    écrite dans les deux règles : un membre dont le refus ne manque que dans un sens, devenu protégé, est
    écrit de nouveau dans le sens où il manquait, et sa reprise ferme son entrée et dit « plus bloqué »
    quand une moitié le refuse encore. Correction prévue : la présence sur Azure et la protection jugées
    sens par sens, un refus ISO9 déjà en place gardé, l'entrée gardée tant qu'une moitié tient ;
  - **à BLK2b4 s'il retouche `grouped_lift.py`, sinon à BLK2b5** : le balayage de la levée, sans état
    (`_sweep_grouped`), choisit la paire par la marque de la carte, sans lire à qui la carte est
    rattachée ni les adresses que la paire vise : sur un NSG de sous-réseau partagé, une paire à la marque
    d'une carte qui vise l'adresse privée d'une autre VM est supprimée par l'unblock de la première. Seul
    un tiers qui écrit déjà le NSG forge ce nom ; le code est celui de main, et la voie par adresse a le
    même défaut. Correction prévue : avant tout PUT ou DELETE du balayage, moitié seule comprise, la garde
    de la carte rattachée ailleurs (`_nic_elsewhere`) et un contrôle « vise hors des adresses de la VM »,
    comme `_grouped_reset_hold` au reset ;
  - **à BLK2b5** : la remise consommée de la paire (`pair_spent`, `reassert_grouped.py`) vaut aussi pour
    finir une pose coupée : A déjà remise, une pose de B coupée après son PUT entrant n'est pas finie, B
    reste sans refus sortant, et c'est dit (une escalade, jamais le silence). Correction prévue : distinguer
    finir une intention récente sur une paire encore en refus de remettre une paire disparue ou
    retournée, les gardes de mode, de levée et de protection gardées ;
  - **à BLK2b5, avant l'allumage** : l'oracle de BLK2-Q2 de la machine allumée
    (`_grouped_turned_put_back`, `test_invariants.py`) choisit ses cas après l'appel qu'il juge (une
    règle encore en allow après) et reconnaît un nom groupé par le code (`is_grouped_name`), contre A0 :
    une levée fautive peut faire sortir son propre cas du contrôle. Aucun oracle d'avant n'est affaibli,
    et BLK2-Q2 à la levée est tenu hors de la machine (M5536). Correction prévue : l'ensemble attendu formé
    avant l'appel, depuis le journal du test et une expression propre au test ; après, chaque règle
    encore en allow, identique, et dite `kept` ;
  - **à BLK2b5** : le balayage de l'unblock garde une adresse étrangère de la paire (BLK2-Q3), mais ne la
    dit pas : ni `foreign`, ni carte (le code est celui de BLK2b1). Correction prévue : les adresses
    gardées par le balayage remontées à `_said_foreign` (`unblock.py`), et le test de M2594 étendu à la
    carte.
  **Ce qu'il renvoie** : le second nom et I4D (le défaut d'origine de M2516), la migration, la promotion
  avec sa preuve de couverture, l'admission, le faux Azure réglé sur les limites : BLK2b4 ; les deux tests
  d'entrelacement (un seul processus) : restent une limite, le verrou prouvé par `_one_writer` ; le verrou
  par NSG à la levée : BLK2b3, avec la liste de périmètre ; la mesure IPv6 (M5) : le banc, avant BLK2b5.
  Le contrat `fournisseur` 1.0 est réécrit avant le gel : `grouped_host` hors contrat
  ([`contrats-publics.md`](contrats-publics.md)).

- **BLK2b4, la migration, les limites, toujours éteint** (#1822). Ce qui est livré, derrière
  l'interrupteur : BLK2-Q1 « Watch partout », sa dérogation à I5 dite (§7) ; la migration écrite avant de
  retirer, par étapes reprises, sous le verrou, I4D par ancienne paire et au second nom, vers l'`alt_nsg`
  aussi (§7) ; la promotion avec sa preuve de couverture, et la limite (a) de BLK2b2 (§8) ; l'admission par
  NSG et par direction, BLK1 d'abord, et la coexistence comptée une fois (§10) ; le faux Azure réglé sur
  les chiffres de la page, en hypothèse, et deux règles de plus dans la machine allumée (§11) ; le texte de
  `CAP_PER_NSG`, de `docs/azure.md` et de R-B07 repris (2,000, non mesuré). Et deux limites de la relecture
  croisée de BLK2b2, puisque le lot retouche `grouped_guards.py` et `grouped_lift.py` :
  - **le rejugement sens par sens** (C3) : un membre devenu protégé dont une moitié seule tient encore le
    refus reste dans cette moitié seule (ISO9), n'est jamais écrit dans l'autre sens, son entrée gardée,
    et c'est dit (`one_way`) ; à la levée, une moitié qui ne garde que ce membre de l'autre sens est
    supprimée (`Held`, `grouped_lift.py`) ;
  - **la garde du balayage** (C4, en partie) : avant tout PUT ou DELETE du balayage de la levée, moitié
    seule comprise, une carte rattachée à une autre VM depuis la lecture (`_nic_elsewhere`, relue) garde
    la paire, rien n'est écrit, c'est dit (`_sweep_hold`). L'autre moitié de C4, garder une paire qui vise
    hors des adresses actuelles de la VM, n'est pas livrée : elle contredit I4C et I7 (notre deny n'en est
    jamais un ; retiré, il ne rend que ce qu'il coupait, sauf une allow retournée derrière lui, jugée
    avant), et la machine allumée l'a trouvé (une adresse changée, puis la levée de la fin : paire gardée,
    I7). La trancher change cet oracle : question au mainteneur, à BLK2b5.
  **Mutants : 23**, M2570, M2571, M2572, M2576, M2577, M2588, M2591, M2595 (définitions ci-dessous), M5565
  (le défaut d'origine de M2516 : I4D au premier nom seul), M5570 (la passe saute `human_only`), M5571
  (l'admission refuse avant que BLK1 ait fait place), M5572 (C3 : le refus d'un seul sens abandonné), M5573
  (C4 : le balayage réécrit une paire dont la carte est à une autre VM), et ceux de la relecture r1 :
  M5613 (la migration réécrit les membres de l'état), M5614 (l'union des deux moitiés), M5615 (la paire
  groupée renumérotée), M5616 (I4D dans l'autre sens sauté), M5617 (une paire gardée comptée migrée), M5618
  (une paire gardée choisie de nouveau), M5619 (la migration dans le `try` de la réaffirmation), M5620
  (l'adresse protégée non dite), et ceux de la relecture r2 : M5621 (la reprise derrière une paire groupée
  rétrécie), M5622 (une paire groupée rétrécie réécrite à tous les ports), dans `scripts/mutants/BLK2b4.py`,
  mesurés par `tests/unit/test_grouped_migrate.py`, 23/23 pris. M2570 et M2591 ont changé d'ancre à r1, leur défaut gardé
  (le retrait avant l'écriture ; la paire gardée écrite quand même).
  **Limites connues de BLK2b4** (rien n'est actif : l'interrupteur est éteint ; chacune à cocher avant
  BLK2b5) :
  - la marque de migration (`migrating_from`) est dans l'entrée de l'adresse, pas dans un fichier par VM :
    une entrée perdue perd sa marque (la passe suivante relit alors Azure et l'état, et reprend ce qui y
    est) ;
  - une entrée sans placement (un résidu ancien, U7D : le miroir seul) et une entrée de périmètre ne sont
    pas migrées : la première attend sa levée, la seconde BLK2b3 ;
  - la migration ne déplace jamais une paire vers un autre NSG : elle groupe là où l'ancienne paire est ;
  - la paire groupée de la migration est jugée pour l'ombre au port de menace de l'entrée, son numéro
    planifié sans port (`threat_port` absent du plan, comme pour une réécriture) ;
  - à l'ajout, la branche partielle retire l'ancienne paire avant `_save_block_state` (la limite de
    BLK2b1, `_gone`), inchangée ;
  - l'admission lit le NSG du plan, une lecture instantanée sous le verrou du NSG de cet hôte : un autre
    écrivain du NSG (le client) peut le remplir entre la lecture et le PUT ; Azure refuse alors, et le
    refus est dit comme une écriture refusée ;
  - les limites du faux Azure ne bornent que les écritures par le SDK ; les chiffres restent ceux de la
    page jusqu'à M2 à M4 ;
  - la preuve de couverture lisait les adresses de la carte dans le placement (`ips`) : une adresse gagnée
    par la carte depuis n'y était pas (On4 du tri) ; BLK2b4b la juge sur la carte relue et la paire groupée
    relue chez Azure (§7) ;
  - la garde du reset (`_grouped_reset_hold`, BLK2b2) garde encore une paire qui vise hors des adresses
    de la VM : la même question que la moitié non livrée de C4, à trancher ensemble à BLK2b5 ;
  - BLK1 (`_pairs`) réunit à une paire groupée toute paire qui partage son NSG, paires exposées et de
    périmètre comprises : pour le compte et l'affichage, et pour `over_cap`, qui choisit les levées de la
    borne par NSG : le compte par NSG et les blocages levés ensemble, parce qu'ils partagent une paire, en
    dépendent (r1, F6 ; la limite Off3 de BLK2b4b, ci-dessous) ;
  - la machine allumée n'a qu'une adresse d'attaquant : le cas d'un autre membre qu'Azure ne tient plus
    (F1) n'y arrive pas, seuls les tests unitaires le prennent (M5613, M5614) ;
  - ce qui est repris, et ce qui ne l'est jamais (relecture r2, N3). Une ancienne paire gardée **avant
    toute écriture** (`_kept_why` : une allow dans l'autre sens, sa forme ou celle de la paire groupée
    changées, un côté de carte changé, une moitié seule, une paire retournée) n'inscrit rien : elle est
    relue à chaque passe, et migrée quand la condition tombe. Une ancienne paire laissée **par un
    placement groupé** (`left` : I4D au retrait, I4A, `drop_failed`, un 429 passager au DELETE compris)
    n'est jamais reprise d'elle-même : elle reste par adresse, sans changer aucun flux, jusqu'à sa levée
    ou un geste ;
  - le coût de cette relecture (r2, N4) : pour chaque VM qui porte un cas de `_kept_why`, à chaque passe,
    une lecture de ses cartes et une liste des règles de son NSG, une ligne INFO, aucune écriture, aucune
    carte ;
  - une adresse que la garde refuse maintenant est dite sur la carte quand la migration écrit la paire
    groupée ; la reprise qui ne fait que retirer l'ancienne paire ne le redit pas (r2, nit de F5) ;
  - restent à BLK2b5 : les limites (b) et (c) de BLK2b2 (le miroir sans carte connue ; un membre en levée
    réécrit) et les autres limites de sa relecture croisée.
- **BLK2b4b, la forme seule** (#1878, réf. #1822 ; derrière l'interrupteur, éteint) : le tri d'une relecture
  croisée de BLK2b4 a trouvé, la voie allumée dans les tests, trois cas où la migration ou la promotion
  ouvrait un flux (On1, On2, On4), plus les gardes de l'appel (Off1, On3) ; et la limite 1 de la relecture
  r5 de BLK2b3 (la liste écrite depuis une lecture non rejugée). Livré, éteint (§7) : une ancienne paire qui
  déborde des adresses de sa carte gardée, la reprise comprise ; seuls les noms jugés retirés ; la promotion
  prouvée sur la carte relue et la paire groupée relue ; l'interrupteur, `dry_run` et l'hôte lus avant le
  verrou ; la liste rejugée sur la lecture d'où elle s'écrit.
  **Mutants : 6**, M5623 (On1), M5624 (On2), M5625 (On4), M5626 (Off1), M5627 (On3), M5629 (la liste),
  dans `scripts/mutants/BLK2b4b.py`, mesurés par `tests/unit/test_grouped_form_only.py`, 6/6 pris ; M5628
  rendu (ci-dessous). La lecture illisible de la carte, à la promotion, a son test, pas de mutant.
  **Limites connues de BLK2b4b** (rien n'est actif ; chacune à cocher avant BLK2b5, aucune n'a de code ici) :
  - **Off2** : la promotion (`uncovered` avant la levée) et le balayage de la levée (`_sweep_hold`) gardent
    plus qu'avant sur un état groupé déjà là. Inatteignable sur main (rien n'y écrit de paire groupée) ;
    atteignable après un retour arrière allumé → éteint. Les deux gardent un blocage, n'ouvrent rien ;
  - **Off3** : la réunion de BLK1 (`_pairs`) agit l'interrupteur éteint dès qu'une entrée porte un placement
    groupé : elle change le compte par NSG et les blocages qu'`over_cap` lève, pas seulement l'affichage.
    Inatteignable sur main ; atteignable après un retour arrière. À écrire : un cas d'`over_cap` près de la
    borne, un placement groupé à côté d'une paire de périmètre de la même entrée ;
  - **On5** : l'admission (§10) juge paire par paire, pas le plan entier : deux cartes d'une VM sur un NSG
    presque plein donnent la paire de la première écrite et celle de la seconde refusée par notre admission.
    Le blocage est partiel, dit (`partial`), rien n'est ouvert. Une pré-validation par plan reste à faire ;
  - **la paire groupée laissée après un état perdu (I7)** (trouvée par la machine allumée, avec la règle
    F2 alors hors de l'arbre) : BLK2b4b la lisait comme la paire retournée d'une autre carte de la VM.
    Rejouée par BLK2b4c, c'est la paire d'une carte sans NSG à elle, que la levée ne cherchait que par
    ses noms par adresse (`_unplaced_blocks`). Corrigé par BLK2b4c (ci-dessous). M5628 est rendu ;
  - **On1 dans la machine** : la machine allumée ne retire jamais une adresse d'une carte sans la
    remplacer ; une carte qui en gagne une garde déjà l'ancienne paire par le jugement de forme
    (`_deny_blocks` sur les adresses de la carte). Le débordement n'y est donc pas tiré : seul son test
    le prend (M5623). Un mouvement du monde « une adresse ôtée d'une carte », mesuré contre M5623, reste
    à écrire ;
  - inchangées : les limites de BLK2b4 ci-dessus (C4 non livré, `drop_failed` jamais repris, un seul
    attaquant, `-b` sur une moitié tournée en allow, `*` dans une liste non mesuré).
- **BLK2b4c, le balayage après un état perdu** (#1881, réf. #1822 ; derrière l'interrupteur, éteint, sauf
  U1) : la machine groupée échouait à 200 exemples sur main (U1), et I7 sortait avec F2. Livré :
  - **U1, un écart de main, l'interrupteur éteint aussi** (graine `2596…4057`). rg-app1/web bloquée, puis
    supprimée avec sa carte ; son adresse donnée à rg-app2/web, remise en service par la CLI, en
    probation. Le balayage des orphelines (`find_orphan_rules`, `_held_reason`, `sweep.py`) gardait la
    règle de blocage de la carte supprimée, qui coupe rg-app2/web : depuis LEV4, une probation comptait
    comme tenant toute règle qui coupe sa VM. Une probation ne tient que sa propre règle de ports
    (`_held_vms(probation=…)` : vraie pour un nom `PROBATION_PREFIX`, fausse pour les autres). C'est le
    seul changement du lot sur la voie éteinte ([`levee-probation.md`](levee-probation.md), LEV4) ;
  - **la forme d'une paire réécrite** (une sonde de Codex, réelle) : une levée, une promotion ou le
    balayage de la levée qui retire une adresse d'une paire groupée la réécrivait entière, son protocole
    et ses ports remis à `*` : une paire qu'un tiers avait restreinte à un port fermait les autres ports
    des autres adresses. La réécriture garde la forme lue (`_form`, `_put_grouped(form=…)`), et la
    relecture la vérifie (`_grouped_reads_back`) ;
  - **I7** (graine `3400…6703`, F2 dans la machine) : une carte sans NSG à elle, son entrée perdue, le NSG
    de son sous-réseau retiré : la levée cherche aussi sa paire groupée sur chaque NSG, par son contenu
    (`_unplaced_blocks` appelle `_sweep_grouped`), au lieu de ses seuls noms par adresse. Seule la marque
    de la carte est lue : jamais la paire d'une autre carte. Aucun appel à Azure de plus : la liste des
    NSG est déjà lue là ;
  - **les sondes de Codex** : `test_promotion_rewrites_narrowed_peer` réelle (ci-dessus) ;
    `test_second_perimeter_read_rechecks_precedence` déjà corrigée par BLK2b4b (M5629) ;
    `test_former_ip_off_perimeter` est le comportement de main, interrupteur éteint et levée simple
    compris : la moitié non livrée de C4 (I4C, I7 ci-dessus), une limite déjà écrite.

  **Mutants : 5**, M5686 et M5687 (U1), M5688 et M5689 (la forme), M5690 (I7), dans
  `scripts/mutants/BLK2b4c.py`. Les séquences U1 et I7 sont figées (`test_invariant_regressions.py`,
  `test_b4c_*`). La relecture de la forme a son test, pas de mutant.
  **Limites connues de BLK2b4c** :
  - l'ajout d'une adresse à une paire restreinte la réécrit encore entière : écrite restreinte, elle
    laisserait la nouvelle adresse ouverte sur les autres ports. Comme la liste (§8), à BLK2b5 ;
  - la levée d'une VM supprimée (`_gone_vm_rules`, `_gone_vm_blocks`) ne cherche pas les noms groupés :
    une liste de plus décalerait les fautes de la voie éteinte. À BLK2b5 ;
  - la relecture de la forme n'a pas de mutant (un de plus demande une plage).
- **BLK2b5, l'activation**, après M1 à M9 au banc (§12) : l'interrupteur allumé, puis retiré.

  **Les mutants de la note, rangés par lot** (la plage d'origine, M2570–M2577 et M2588–M2595, aucune place
  libre : un mutant de plus demande une plage à l'Orchestre). BLK2b2 : M2573, M2574, M2575, M2589, M2590,
  M2593, M2594 ; BLK2b4 : M2570, M2571, M2572, M2576, M2577, M2588, M2591, M2595 ; BLK2b3 : M2592 :
  1. M2570 : la migration qui retire avant d'écrire (vu par un crash ou par le journal des écritures) ;
  2. M2571 : la migration qui retire une ancienne paire qu'une allow du client sépare de la paire
     groupée (I4D) ;
  3. M2572 : la migration hors du verrou (une expiration concurrente ressuscitée, rendue déterministe) ;
  4. M2573 : la réponse de BLK2-Q2 renversée (paire retournée : levée, ajout) ;
  5. M2574 : celle de BLK2-Q3 (un ajout d'un tiers et un état perdu, chacun) ;
  6. M2575 : celle de BLK2-Q5 : un ajout loin de la watch sur une paire qui porte une adresse inconnue de
     cet hôte est refusé, rien n'est écrit ; deux écrivains simultanés restent hors de portée (§16,
     option 1 ; `If-Match` selon M4) ;
  7. M2576 : la promotion qui réécrit la paire de la VM avant le périmètre, ou sans preuve de couverture
     (une allow entre les deux, une carte hors du sous-réseau) ;
  8. M2577 : une limite du faux Azure relâchée, vue par un oracle indépendant qui atteint la limite
     choisie ;
  9. M2588 : l'ancien placement retiré avant que le nouveau soit persisté (un crash après la validation) ;
  10. M2589 : la réaffirmation collective : la remise de B réécrit A au-delà de son droit (remise
      consommée, ou `human_only`) ;
  11. M2590 : le reset, ou la levée d'une VM supprimée, qui supprime une paire groupée protégeant encore
      une carte vivante (une carte rattachée à une autre VM) ;
  12. M2591 : la forme seule de BLK2-Q1 renversée (la migration écrit une paire groupée alors que
      l'ancienne paire a disparu d'Azure ou s'est retournée : un blocage, plus la forme) ; le saut de
      `human_only` (la réponse de BLK2-Q1 renversée) est M5570 ;
  13. M2592 : la réponse de BLK2-Q4 renversée (un périmètre levé sans attendre tous ses détenteurs) ;
  14. M2593 : la réponse de BLK2-Q6 renversée (une pose périmée écrite sans rejuger la politique, ou un
      refus ISO9 disparu recréé) ;
  15. M2594 : E1 : une adresse lue sans entrée d'état ôtée par la réécriture d'une autre (état perdu) ;
  16. M2595 : E5 : un blocage compté deux fois pendant une coexistence, ou l'admission qui refuse avant que
      BLK1 ait fait place.

**Q4 tranchée → périmètre en liste dans BLK2b3, verrou par NSG ; M2591 (Q1) redécrit par BLK2b4, M2592 (Q4) par BLK2b3.** BLK2b3 : la liste de périmètre `glorfindel-block-perimeter-<empreinte du NSG>`,
BLK1c et L1W (`perimeter_writes.jsonl`) refaits pour elle, un verrou par NSG à côté de `_vm_lock`.
**Livré, éteint** (§8) : M2592 (la levée qui attend tous les détenteurs), plus M5577 à M5584 (le journal,
le verrou du NSG, l'intention avant le PUT, la promotion, I4D à la migration, BLK1, le rejugement), et
M5663 à M5667 (relecture r1 : une ancienne paire qui couvre plus, une allow avant elle, l'abandon chez
tous les détenteurs, hors de l'hôte de la watch), M5668 et M5669 (relecture r2 : la migration à la forme
seule, aucun état d'une autre VM hors de son verrou), M5672 (relecture r3 : la migration ne réécrit
jamais une liste rétrécie), M5673 à M5675 (relecture r4 : une règle de la liste retournée, un membre qui
n'est pas une adresse, un numéro déplacé après une allow ; la migration ne remet aucun attribut changé par un tiers).

**Ce qui a changé depuis les versions précédentes de cette note** : 10 et 6 mutants sont devenus 13 et 8
à la relecture r1, puis 20 et 16 à la relecture croisée. BLK2b1 garde ses 13 (le 5 restreint à la forme,
le 13 compté en blocages logiques) et reçoit sept défauts que la relecture croisée a trouvés sans mutant
(M2513 à M2519) ; BLK2b2 garde ses 8 et reçoit E2, E3, E1 et E5 côté gardes, le reset d'une carte
vivante, Q1, Q4 et Q6 (M2588 à M2595). Les plages sont celles que l'Orchestre a données. À la correction
de la relecture r1 et de celle de Codex, BLK2b1 passe à 30 : M2515 et M2517 reviennent à leur défaut
d'origine, M2516 n'a pas de code dans BLK2b1 (reporté), les trois définitions livrées d'abord sont gardées
(M3837–M3839), et huit mutants tiennent les correctifs de Codex et la règle retournée (M5534–M5541).

## 15. Ce que la note tranche, en une ligne chacun

- L'unité est la carte, pas la VM : la marque et les lecteurs qui en dépendent restent tels quels ;
  la liste se désigne par (NSG, carte, nom, famille).
- Le nom `glorfindel-block-vm-<vm>-<marque>` : le préfixe garde les gardes, `vm-` ne se lit jamais
  comme une adresse ; 23 caractères pour la VM (21 avec `-b`, 22 et 20 en `vm6-`).
- La règle ne porte que des adresses, la description reste vide : une donnée à un seul endroit ; la
  destination reste les adresses de la carte, le joker seulement en repli (L24).
- La liste écrite vient de l'état, sous `_vm_lock` ; une adresse lue sans entrée n'en est jamais ôtée en
  silence : gardée et dite si le garde de forme et `protection` la laissent, sinon pas réécrite, sa carte
  porte `unblock` et `block` (E1, BLK2-Q3).
- L'intention d'un ajout persistée avant l'écriture, le placement persisté avant de retirer l'ancien :
  sinon une réécriture lève une adresse en silence (E2).
- Une adresse dont la levée n'a pas abouti (retenue, partielle) reste dans la liste : seule l'adresse
  qu'on lève en sort, un refus de trop vaut mieux qu'une levée que le garde venait de retenir.
- Toute levée qui réécrit une paire groupée prend le verrou de la VM, CLI et `reset` compris.
- La relecture compare des ensembles exacts, pas la présence d'une adresse (E4).
- ETag et `If-Match` à mesurer, pas à supposer : la page n'en dit rien pour ce PUT.
- La paire vide supprimée, sans sentinelle : la sentinelle de L8 n'existe que pour Terraform.
- Une paire groupée n'est pas une paire partagée : BLK1 compte, retient et lève par blocage logique,
  son plafond reste 200 adresses par NSG, et passe avant l'admission ; le partage reste au périmètre (E5),
  qui devient une liste par NSG sous un verrou par NSG (BLK2-Q4, BLK2b3).
- Une paire retournée nomme ses N adresses sur la carte d'escalade, et dit qu'elles restent ouvertes en
  `human_only` ou après la remise ; la remise se compte par paire (E3).
- Le jugement d'ombre reste par adresse, une carte peut avoir une paire par NSG : le plan ne change pas ;
  I4D juge chaque ancienne règle qu'une écriture remplace, dans chaque sens (migration, second nom, NSG du
  sous-réseau, promotion).
- La migration écrit avant de retirer, par étapes reprises, sous le verrou, et garde une ancienne paire
  qu'une allow sépare de la nouvelle ; la watch migre partout, `human_only` compris : une dérogation
  nommée à I5, la forme seule, jamais un blocage, dite au journal et sur la carte (BLK2-Q1).
- Une paire groupée retournée : la levée attend (`kept`, ISO26), un ajout va sous le second nom (I4A),
  seule la réaffirmation la remet en refus (BLK2-Q2).
- Le balayage de `reset --from-azure` ne prend jamais une paire groupée pour un blocage de périmètre :
  sur un NSG que deux cartes lisent, la passe de l'une la laisse à la passe de l'autre (trouvé par la
  machine allumée, BLK2b2, `sweep.py`).
- Une moitié seule qui ne tient que l'adresse levée (un crash entre les deux moitiés d'un premier blocage)
  est supprimée par la levée et par le balayage : rien d'autre n'y est ; une moitié seule qui tient d'autres
  adresses n'est jamais réécrite, et c'est dit (BLK2b2, `grouped_lift.py`).
- La watch fait autorité : sur son hôte, la CLI écrit sous son verrou, dans son état ; ailleurs, elle relit
  la paire (deux sens, deux noms, la liste de périmètre du NSG) et refuse le geste groupé si une adresse
  manque à l'état de cet hôte, en nommant `docker exec -it eregion-watch glorfindel …` et
  `--merge-azure-list` : une restriction de CMD1, dite comme telle (BLK2-Q5). `glorfindel respond` aussi :
  son connecteur est marqué comme celui des gestes, jamais fusionné (r1 de BLK2b2).
- Une adresse dont le refus n'est pas effectif est rejugée par `blockable_ip` avant d'être écrite ;
  refusée, elle part et c'est dit ; un refus ISO9 encore effectif reste, un refus ISO9 disparu n'est pas
  recréé, l'entrée close, la carte `protected_block` (BLK2-Q6). La levée d'une adresse rejuge de même les
  autres membres avant d'écrire, et dit ceux qu'elle abandonne (r1 de BLK2b2).
- Une levée humaine en échec ou en cours n'est jamais défaite par la reprise d'une pose coupée : la
  reprise attend la levée (BLK2-Q2, r1 de BLK2b2).
- La remise d'une paire retournée en refus dit les adresses que l'allow nommait sans entrée ici : elles ne
  sont pas reportées dans le refus, `glorfindel block` en adopte une (BLK2-Q3, r1 de BLK2b2).
- La promotion ne réécrit la paire de la VM qu'après la preuve que le périmètre couvre ce qu'elle
  refusait.
- Le pas passe à 1 de 200 à 999, refusé et dit au-delà : un changement de convention ; 800 places au plus,
  souvent moins ; l'historique garde ses numéros ; la borne de Q29 tenue.
- Le garde de forme juge chaque adresse de chaque écriture, la forme seule et les adresses de la carte ;
  le VNet, le réseau du client et la zone exposée restent à la couche `protection`, qui ne retire rien ;
  une adresse devenue protégée reste dans la liste, jamais levée seule : ISO9 gardée.
- La limite de règles compte encore ; les 6,000 adresses se comptent de chaque côté ; une admission par
  NSG et par direction ; avant M1, 200 adresses au plus par paire, une borne du produit.
- La machine à trois attaquants, et une propriété tirée du journal, pas « à tout moment ».
- Cinq lots : BLK2b1 (30 mutants) et BLK2b2 (14, les gardes et les reprises) derrière un interrupteur
  éteint ; BLK2b4, la migration et les limites, éteint ; BLK2b3, le périmètre en liste par NSG (BLK2-Q4) ;
  BLK2b5 l'allume, après la mesure au banc (le découpage de l'Orchestre, 07/12).

## 16. Questions au mainteneur

Une à la fois, dans l'ordre. L'option recommandée vient en premier. Chaque question se lit seule.

Une précision, pas une question : la décision du 07/12 dit « une paire par VM bloquée ». La note la tient
pour une VM à une carte, en IPv4, derrière un seul NSG. Ailleurs, elle compte une paire par carte et par
NSG : deux cartes d'une VM derrière un même NSG en prennent deux ; une carte contournée sur son NSG a aussi
une paire sur celui de son sous-réseau ; et, si Azure refuse IPv4 et IPv6 dans une même règle, une paire
`vm6` de plus (§1).

**BLK2-Q1. Quand migrer les paires déjà posées par adresse, et sur quelles VM ?**

Ce qu'on sait : au déploiement de BLK2b, les NSG portent des paires par adresse (60 sur le NSG du banc).
Une paire par adresse posée à la main n'expire jamais par BLK1 (une adresse d'Internet) ; dans la zone
exposée, elle expire à 24 h comme les autres. Chaque lecteur doit lire les deux formes tant qu'une paire
par adresse existe (§7) ; les paires posées à la main, sans état, illisibles ou gardées par I4D les
imposent longtemps de toute façon. I4D, en une phrase : une ancienne règle de refus placée avant une allow
du client que sa remplaçante suivrait reste en place, et c'est dit. Quelle que soit la réponse, la
migration écrit la paire groupée avant de retirer les anciennes, par étapes reprises, sous le verrou de la
VM (§7). Elle ne décide aucun blocage : chaque adresse migrée l'était déjà. Mais c'est une écriture neuve
sur Azure, et I5 dit que la réaffirmation n'écrit rien sur une VM en `human_only`
(`tests/unit/test_invariants.py:43-54`, `reassert.py:503-513`) : l'appeler « migration » ne lève pas
cette règle, surtout si l'écriture remet une moitié manquante ou fait passer en tête un refus qu'une allow
masquait. Coût commun à toutes les options : un pic de capacité pendant la migration (la paire groupée
écrite avant que les anciennes partent : deux règles de plus par carte, et les adresses comptées deux
fois dans les 6,000 par côté, §10) ; un marqueur de migration par VM dans l'état, pour reprendre après un
crash (E2).

1. **La watch migre hors `human_only` ; en `human_only`, un geste humain** (recommandé). Au démarrage de
   la watch puis à chaque passe, tant qu'une VM hors `human_only` porte une paire par adresse, la watch la
   migre sous son verrou, et le dit dans son journal et sur la carte de la VM. Une VM en `human_only` est
   migrée par l'opérateur (`glorfindel blocks migrate <vm>`), ou au premier geste humain sur ses blocages
   (un blocage, une levée) ; d'ici là, les deux formes coexistent sur elle, lues toutes les deux. Coût :
   deux PUT par carte et par NSG, deux DELETE par ancienne paire, plus les lectures et les reprises (le
   NSG du banc : 120 DELETE) ; une vague d'écritures au déploiement, à mesurer au banc ; les deux lecteurs
   gardés tant qu'une VM en `human_only` n'est pas migrée. Ne renverse rien : I5 tenu.
2. **La watch migre partout, `human_only` compris.** Coût : une dérogation nommée à I5 et au contrat de
   `human_only` (Glorfindel écrit sur une telle VM sans qu'un humain l'ait demandé, pour une forme, pas
   pour un blocage) ; I5 et sa machine à reprendre pour cette exception ; la lecture des deux formes peut
   partir plus tôt, sauf pour les anciennes paires gardées par I4D.
3. **Coexistence jusqu'à l'expiration.** Les nouvelles adresses vont dans la paire groupée, les anciennes
   restent jusqu'à leur levée. Coût : pas de passe de migration, mais les ajouts et les levées écrivent
   leurs paires groupées comme ailleurs ; les deux formes vivent pour toujours (les blocages posés à la
   main d'Internet), et une carte peut tenir une adresse dans sa paire groupée et une autre sous son
   ancienne paire, à deux numéros.
4. **Une commande de l'opérateur pour toutes les VM** (`glorfindel blocks migrate`), lancée par Jonathan
   après le déploiement ; la watch n'écrit la forme groupée qu'après. Coût : un geste de plus, et tant
   qu'il n'est pas fait, BLK2b n'apporte rien.

**Décision de Jonathan (07/12) :** option 2, « Watch partout ». La watch migre partout,
`human_only` compris. Ce n'est pas l'option recommandée ; son coût est accepté et dit : une **dérogation
nommée à I5 et au contrat de `human_only`** — Glorfindel y écrit la forme, jamais un blocage —, dite dans
le journal et sur la carte de la VM ; I5 et sa machine sont repris pour cette exception ; I4D tenu (une
ancienne paire qu'une allow sépare de la nouvelle reste). Réalisée par BLK2b4 (M2591, à redécrire).

**BLK2-Q2. Écrire sur une paire groupée qu'un tiers a retournée (`Allow`) : la levée d'une adresse, et
l'ajout d'une autre ?**

Ce qu'on sait : une paire groupée retournée laisse passer, dans son sens, toutes ses adresses, si le reste
de la chaîne des NSG les laisse passer (§4). Ce n'est pas le même cas qu'un deny à nous qui retient,
derrière lui, une autre de nos règles retournée attendant une autre carte : là, le garde juge par trafic
retiré, adresse par adresse, et c'est tranché (§4). La réaffirmation repose une paire retournée en refus à
sa prochaine passe (la cadence nominale est d'une minute), avec deux bornes : jamais sur une VM en
`human_only` (elle le dit seulement), et une fois seulement par paire (au second retrait, elle ne fait plus
que le dire, E3). Dans ces deux cas, les N adresses de la carte restent ouvertes jusqu'à ce qu'un humain
agisse ; aujourd'hui, une seule l'était. Aujourd'hui, le garde juge une suppression ; réécrire une règle
retournée n'a jamais été fait : toute réponse est une politique nouvelle.

1. **La levée attend, `kept` ; un ajout va sous le second nom** (recommandé). La levée de A sur la paire
   retournée rend `kept` et se repose (5 min, puis le double, jusqu'à 1 h, ISO26) ; la carte d'escalade
   dit la paire retournée, ses adresses, et, en `human_only` ou après la remise, qu'elles restent ouvertes
   jusqu'à un geste humain. Un ajout de B sur la même carte ne réécrit pas la paire retournée : B va sous
   le second nom (I4A), seul, jugé pour l'ombre comme toute adresse (une allow retournée qui ne nomme pas B
   ne la laisse pas passer), et c'est dit. La réaffirmation reste seule à remettre la paire en refus.
   Coût : l'adresse due peut rester dans la liste indéfiniment, les essais espacés d'une heure au plus ;
   en `human_only` ou après la remise, les N adresses restent ouvertes jusqu'à un humain ; deux paires à
   lire sur la carte ; aucun chemin neuf n'écrit sur une règle qu'un tiers vient de changer. Étend le garde
   d'aujourd'hui (la levée de la dernière adresse d'une carte comprise), sans renverser de décision.
2. **La levée et l'ajout réécrivent la paire en refus.** Les autres adresses sont refermées tout de
   suite, sans attendre la réaffirmation, `human_only` compris. Coût : une écriture neuve sur une règle
   changée par un tiers, hors du chemin qui le dit aujourd'hui ; en `human_only`, une écriture que la
   réaffirmation s'interdit (une dérogation à I5) ; une expiration gagne un pouvoir qu'elle n'avait pas ;
   un tiers qui retourne la règle exprès (un dépannage) se la voit reprendre par une levée ou un ajout,
   sans carte qui le dise d'abord.
3. **La levée déplace les autres adresses sous le second nom (I4A)** et laisse la paire retournée telle
   quelle. Condition : ne ferme leurs flux que si le deny neuf est évalué avant l'allow retournée dans ce
   sens (un numéro plus petit, ou un NSG plus tôt dans la chaîne) ; sinon l'allow retournée, qui nomme
   encore ces adresses, passe d'abord, et le second nom ne garantit rien. Écartée telle quelle, sauf si
   cette condition est prouvée à chaque écriture. Coût en plus : la même dérogation en `human_only` que
   l'option 2.

**Décision de Jonathan (07/12) :** option 1, la recommandée. La levée sur une paire groupée retournée
attend (`kept`, ISO26) ; un ajout va sous le second nom (I4A) ; seule la réaffirmation remet la paire en
refus. Dans BLK2b1, derrière l'interrupteur, la levée et son balayage ne réécrivent jamais une règle lue
autre qu'un refus : ils gardent la paire et le disent (`kept`, ISO26). L'ajout, lui, ne lit pas encore le
sens de la paire : il la réécrit en refus, sans le dire (§14, limites) ; l'ajout sous le second nom et la
carte d'escalade sont à BLK2b2 (M2573). **Réalisée par BLK2b2**, derrière l'interrupteur : l'ajout lit
le sens des deux règles ; une paire retournée n'est jamais réécrite, l'adresse va sous le second nom, seule,
dit (`turned`) ; la carte nomme les adresses de la paire ; la réaffirmation seule la remet en refus.

**BLK2-Q3. Une adresse lue dans notre paire groupée, qu'aucune entrée d'état ne nomme ?**

Ce qu'on sait : la liste écrite vient de l'état (§2). Une adresse lue dans notre règle sans entrée a deux
origines possibles, que la règle seule ne distingue pas : un ajout d'un tiers (qui n'a passé ni le garde
de forme ni SEC2), ou un état perdu ou écrit ailleurs (un fichier perdu, un second hôte, §2) — et dans ce
cas l'adresse était un blocage décidé. Aujourd'hui, une adresse qu'un tiers ajoute à une paire par adresse
y reste tant que la paire n'est pas réécrite : un reblocage de l'adresse ou la réaffirmation la réécrivent
au format par adresse et l'effacent (`blocks.py:281-289`, `reassert.py:551-555`), la levée la supprime avec
la paire ; rien ne le dit.

1. **Ni retirée, ni adoptée : gardée et dite, tant que les gardes la laissent** (recommandé). Elle reste
   dans chaque liste écrite si elle passe le garde de forme et la couche `protection` ; sinon elle n'est
   pas réécrite (un blocage interne jamais repris sans preuve, SEC2), et c'est dit. La carte d'escalade de
   la VM nomme l'adresse, dit les deux origines possibles et les deux gestes : `glorfindel unblock <ip>`
   pour la retirer (la levée sans état existe), `glorfindel block <ip>` pour l'adopter. Coût : un refus
   que rien ne lève seul (ni l'expiration, ni la levée, qui ne la connaissent pas) tant qu'un humain n'a
   pas tranché ; Glorfindel réécrit un refus qu'il n'a peut-être pas décidé, mais seulement d'un hôte
   externe unique. Ne renverse rien : un état perdu ne lève plus rien.
2. **Retirée à la prochaine écriture, et dite.** La carte d'escalade nomme l'adresse et dit qu'elle n'est
   plus refusée. Coût : sûr seulement après une identification positive d'un ajout d'un tiers, que la
   règle ne donne pas ; un état perdu lève alors tous les blocages de la carte au premier ajout, dits mais
   levés.
3. **Adoptée** : une entrée d'état est créée pour elle, `placed_by: foreign`, jamais levée seule. Coût :
   une écriture d'un tiers sur Azure ne prouve ni une décision ni le passage par SEC2 ; un tiers qui sait
   écrire notre règle décide de ce que Glorfindel tient. Écartée telle quelle.

**Décision de Jonathan (07/12) :** option 1, la recommandée. Une adresse lue sur Azure
sans entrée d'état est gardée et dite si les gardes la laissent (forme et `protection`) ; sinon elle
n'est pas réécrite. Sa carte porte `unblock` et `block`. BLK2b1, derrière l'interrupteur, la garde et la
dit (`foreign`) à l'ajout et à la levée, la garde à la promotion (dite dans `guarded`) ; refusée par un
garde, elle n'est pas réécrite et c'est dit (`members_dropped`). La carte qui la nomme avec ses deux gestes
est à BLK2b2 (M2574, M2594). **Réalisée par BLK2b2** : gardée à l'ajout dans les deux règles, au
balayage avec les autres adresses de la paire, dite sous `foreign` à la promotion aussi ; une carte par
ensemble, qui porte `unblock` et `block` pour chacune.

**BLK2-Q4. Le périmètre du sous-réseau : une paire par adresse, ou une liste par NSG ?**

Ce qu'on sait : le périmètre est un geste de l'opérateur, rare, jamais autonome ; une paire de périmètre
peut avoir plusieurs détenteurs, et ne tombe qu'avec tous (BLK1c) ; son écriture est notée dans
`perimeter_writes.jsonl` (L1W). Le module d'isolation compatible IaC (L8, pas construit) propose une liste
de blocage par NSG, en priorité 101, déclarée par le Terraform du client : la règle est à lui, Glorfindel
n'en change que le contenu, et une sentinelle la garde non vide. Chaque adresse de périmètre prend un
numéro de la plage 200–999 (§6).

1. **Une paire par adresse, comme aujourd'hui** (recommandé). BLK2b ne touche pas au périmètre, sauf la
   promotion (§8) et le pas de 1 (§6). Coût : un numéro par adresse de périmètre, dans la borne de Q29 ;
   rien de neuf à prouver sur les détenteurs partagés. La liste par NSG reste à L8, si L8 se fait. Ne
   renverse rien : le périmètre reste un geste de l'opérateur, BLK1c tenu.
2. **Une liste par NSG, la nôtre** (`glorfindel-block-perimeter-<empreinte du NSG>`), toutes les
   adresses de périmètre du NSG. Coût : un numéro pour tout le NSG ; mais la levée d'une adresse réécrit
   une règle que plusieurs VM tiennent, pour plusieurs adresses chacune : BLK1c et L1W sont à refaire,
   et les détenteurs et le contenu doivent se sérialiser au niveau du NSG, entre VM et entre hôtes.
3. **La règle de L8, déclarée par le client**, Glorfindel n'en écrit que le contenu. Coût : dépend de L8,
   qui n'est pas construit ; la règle est au Terraform du client, une suppression est une dérive, d'où la
   sentinelle ; rien avant.

**Décision de Jonathan (07/12) :** option 2, « Liste par NSG, la nôtre ». La règle se nomme
`glorfindel-block-perimeter-<empreinte du NSG>`. Ce n'est pas l'option recommandée ; son coût est accepté et
dit : BLK1c et L1W (`perimeter_writes.jsonl`) sont à refaire, un verrou par NSG à côté de `_vm_lock`. Un lot
à part, BLK2b3 ; BLK2b1 ne touche au périmètre que pour la promotion (§8) et le pas de 1 (§6).
**Réalisée par BLK2b3, éteinte** (§8) : la liste par NSG, une adresse levée seulement quand tous ses détenteurs
l'ont lâchée (M2592), le verrou par NSG (M5579), L1W refait avec ses lecteurs (M5577, M5578).

**BLK2-Q5. Qui écrit une paire groupée quand deux hôtes peuvent l'écrire ?**

Ce qu'on sait : seule la watch écrit pour la console et le bot (FS1e, FSD1), mais la CLI de l'opérateur
(`glorfindel block`, `unblock`, `reset`) garde l'appel direct, avec les droits de l'hôte où elle tourne,
dans l'état de cet hôte (§2). CMD1 : sur un hôte sans watch vivante, c'est dit, jamais refusé
(`_state_here_said`, `cli.py:443`, « a watch stopped is when a hand is needed », `cli.py:445`), et FS1
(§2.12 de [`file-actions-signee.md`](file-actions-signee.md)) fait de la CLI d'un poste une issue de
secours. Il n'y a aucun verrou commun aux deux hôtes (le modèle de menace l'assume). Aujourd'hui, deux
hôtes qui ajoutent des adresses différentes posent des paires différentes. Avec la paire groupée, un
second hôte réécrit la liste du premier : la règle d'E1 (aucune adresse lue sans entrée ôtée en silence)
ôte la perte l'un après l'autre, mais pas deux écritures simultanées, ni deux écrivains qui voient la
paire absente et la créent chacun, ni une levée faite par l'un que l'autre ressuscite. Deux hôtes à watch
vivante passent tout contrôle par le battement. Le chemin de secours, watch arrêtée, se lance sur l'hôte
de la watch (`docker compose run --rm watch glorfindel …`, §2.13 de la même note) : là, l'état lu est
celui de la watch. Cette question se tranche avant la première activation des écritures groupées.

1. **La watch, autorité de la VM ; une échappée nommée pour les autres hôtes** (recommandé). Sur l'hôte
   d'une watch vivante, la CLI écrit sous son verrou, dans son état. Ailleurs, avant le PUT, la CLI relit
   la paire, les deux sens et les deux noms (une lecture, jamais la source de la liste) ; si elle porte
   une adresse que l'état de cet hôte ne connaît pas, le geste groupé est refusé, et le refus nomme les
   adresses, le chemin juste (`docker exec -it eregion-watch glorfindel …` sur l'hôte de la watch) et une
   échappée : `--merge-azure-list`, qui écrit l'union de la liste lue sur Azure et de l'état local, le dit
   sur la carte d'escalade de la VM, et note l'écart à BLK2-Q3 (une adresse de provenance inconnue
   réécrite). Coût : **restreint CMD1** (un refus là où tout est aujourd'hui dit et permis), une dérogation
   à dire comme telle ; une lecture de plus par geste de la CLI ; l'échappée garde une voie quand l'hôte
   de la watch est perdu (une VM tombée, un hôte détruit), au prix d'un état local peut-être périmé qui
   remet une adresse que la watch venait de lever ; deux watches vivantes sur une même VM sortent du
   modèle (une watch par client) et ne sont couvertes que par l'`If-Match`, si M4 le confirme.
2. **Une coordination commune sur Azure** (un bail par VM, posé avant d'écrire, qui couvre la création,
   la réécriture, la suppression et la reprise). Coût : un mécanisme neuf, des écritures de plus à chaque
   geste, un bail laissé par un crash à rendre ; rien de tel n'existe, pas dans la 0.8.2.
3. **Refuser tout geste d'écriture de la CLI sur un hôte sans watch vivante.** Coût : le chemin de
   secours casse (`docker compose run --rm watch glorfindel …`, watch arrêtée, n'a pas de watch vivante) ;
   renverse CMD1 entièrement. Écartée telle quelle.
4. **Laisser comme aujourd'hui, dit et pas empêché**, avec la règle d'E1. Coût : deux écritures
   simultanées perdent une liste, une levée d'un hôte est ressuscitée par l'autre, en silence jusqu'à la
   passe suivante d'Imladris ; en `human_only`, jusqu'à un geste humain. Ne renverse rien.

**Décision de Jonathan (07/12) :** option 1, « La watch fait autorité ». Sur l'hôte d'une
watch vivante, la CLI écrit sous son verrou, dans son état. Ailleurs, la CLI relit la paire avant le PUT :
les deux sens, les deux noms, et la liste de périmètre du NSG (BLK2-Q4). Une adresse inconnue de l'état de
cet hôte refuse le geste groupé ; le refus nomme les adresses, le chemin
`docker exec -it eregion-watch glorfindel …` et `--merge-azure-list`. Cela **restreint CMD1**
(`_state_here_said`, maintenant `glorfindel/grouped_host.py`) : une dérogation, dite comme telle.
**Réalisée par BLK2b2** (M2575) : la CLI marque son connecteur (`grouped_host`) ; ailleurs que sur l'hôte
d'une watch vivante, une adresse inconnue refuse le geste groupé (`AwayFromTheWatch`, rien n'est écrit) ;
`--merge-azure-list` écrit l'union, dite (`merged`) ; la levée et le reset gardent la paire et le disent,
le reset ne fusionne jamais. La liste de périmètre relue est à BLK2b3, **livrée éteinte** (§8) : hors de
l'hôte de la watch, une adresse de la liste que l'état ne connaît pas refuse l'ajout. Hors de la voie groupée (éteinte),
CMD1 ne change pas : le geste par adresse reste dit, jamais refusé.

**BLK2-Q6. Une pose interrompue, ou un refus ISO9 qui a disparu : rejuger avant d'écrire un refus ?**

Ce qu'on sait : une pose groupée note son intention (`placing_at`) avant d'écrire (§2, E2). Un crash peut
laisser cette intention sans PUT confirmé : la relecture ne trouve l'adresse dans la paire d'aucun côté,
ou d'un seul. Entre-temps, l'adresse a pu devenir protégée (`never_block`, le réseau du client). De même,
une adresse devenue protégée (ISO9) reste refusée tant que son refus tient, et seul un humain la lève ;
mais si la paire qui la portait a disparu (supprimée par un tiers), la réparation d'une autre adresse ou la
migration la réécriraient depuis la liste : un refus neuf sur un pair désormais interne. Aujourd'hui, la
réaffirmation d'une adresse protégée repasse par `blockable_ip` et échoue (`blocks.py:58`) : un refus
disparu n'est pas reposé.

1. **Rejuger toute adresse dont le refus n'est pas effectif, avant de l'écrire** (recommandé). Une pose
   périmée sans PUT confirmé est rejugée par la politique courante (`blockable_ip`) : refusée, elle est
   abandonnée, son entrée retirée et c'est dit ; acceptée, elle est écrite. Un refus ISO9 encore effectif
   reste (§9) ; un refus ISO9 disparu n'est pas recréé : l'entrée est close, et la carte `protected_block`
   le dit. Coût : une lecture de la politique par reprise ; une adresse dont la pose a été coupée et qui
   est devenue protégée n'est jamais bloquée, ce qui est la règle d'un ajout. Ne renverse rien : ISO9
   garde ce qui tient, SEC2 juge ce qui serait neuf.
2. **Tenir la décision : la pose reprise telle qu'elle a été décidée**, et un refus ISO9 disparu reposé
   depuis la liste. Coût : un refus neuf écrit sur une adresse que la politique refuse aujourd'hui de
   bloquer (une adresse interne, contre SEC2).
3. **Abandonner toute pose périmée sans PUT confirmé**, dite. Coût : un blocage décidé perdu après un
   crash, même quand la politique l'accepterait encore ; l'attaquant revient sans refus jusqu'à la
   détection suivante.

**Décision de Jonathan (07/12) :** option 1, « Rejuger avant d'écrire », la recommandée. Une
adresse dont le refus n'est pas effectif est rejugée par `blockable_ip` : refusée, elle est abandonnée,
son entrée retirée, et c'est dit. Un refus ISO9 encore effectif reste ; un refus ISO9 disparu n'est pas
recréé : l'entrée est close, la carte `protected_block`. **Réalisée par BLK2b2** (M2593), derrière
l'interrupteur : à l'ajout d'une autre adresse comme à la reprise d'une pose coupée.

---

_Fin de la note. Les réponses à BLK2-Q1 à Q6 s'écrivent ici, sous chaque question (« Décision de
Jonathan (date) : … »), comme dans [`configuration-console.md`](configuration-console.md)._
