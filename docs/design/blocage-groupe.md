# Le blocage groupé par VM (BLK2a, #1822) — conception

_Note de conception, sans code, 07/12. Elle prépare BLK2b, le code : une paire de règles par VM bloquée
au lieu d'une paire par adresse, la borne 100–999 de Q29 comprise, en 0.8.2, avant BLK1 au banc
(`plan.md`, BLK2b). Ce qui est écrit « tranché ici » a une réponse d'usage : la note la prend et dit
pourquoi. Les cinq questions du §15 restent au mainteneur. Rien n'est mesuré au banc : chaque fait
d'Azure cite sa source, ou porte le mot « hypothèse ». Aucune règle de sûreté en place n'est renversée
ici : là où la paire groupée la touche (ISO9, les levées retenues, la CLI d'un autre hôte), la note la
garde et dit comment._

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
    A4["6 règles, 3 numéros pris<br/>la 81e paire du NSG sort de 100–999 (R-B07)"]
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
| Ce qui prouve qu'une règle est à nous | la marque de la carte dans le nom | la même |
| Où vit ce qu'on sait d'une adresse | l'état local, une entrée par adresse | le même, inchangé |
| L'interface du fournisseur | `block_suspicious_ip(ip, …)`, `unblock_ip(ip, …)` | la même, par adresse (CTR1, gelée à la 1.0.0) |

### 0.2 Les mots

- **Paire** : les deux règles d'un blocage, l'entrée (`In`, l'attaquant vers la VM) et la sortie
  (`Out`, la VM vers l'attaquant, nom suffixé `-out`). Elles s'écrivent l'une après l'autre : rien
  n'écrit les deux d'un coup.
- **Carte** : la carte réseau (NIC) d'une VM. Une VM peut en avoir plusieurs ; chacune a ses adresses
  privées et son NSG, ou celui de son sous-réseau. Ici, « carte » ne veut jamais dire la carte d'escalade
  de la console : celle-là s'écrit « carte d'escalade ».
- **Marque** : l'empreinte de l'identifiant de la carte, 32 caractères hexadécimaux de SHA-256
  (`_nic_mark`, `nsg.py:204`, SEC-H), à la fin du nom de chaque règle de la carte. Un nom qui la porte est
  à nous, quoi qu'il couvre (`_nic_owns`, `nsg.py:291`). La marque d'une carte qu'aucune carte de
  l'abonnement ne porte plus fait une règle orpheline (U1, `sweep.py:290`).
- **Levée** : le retrait d'un blocage, demandé (`glorfindel unblock`, la console, la file signée) ou
  par expiration. Par `unblock_ip` (`unblock.py`), toujours sous le verrou de la VM.
- **Expiration** : la levée seule par la watch, 7 jours après la dernière détection d'une adresse
  d'Internet (BLK1, `internet_blocks.py`, `internet_seen.EXPIRY_S`), 24 h depuis la pose dans la zone
  exposée (SEC2c). Jamais un blocage posé à la main (`placed_by: manual`, BLK1c).
- **Périmètre** : le blocage d'une adresse pour tout un sous-réseau, sur le NSG du sous-réseau, nom
  `glorfindel-block-<adresse>` sans VM ni marque (`_block_ip_subnet`, `blocks.py:370`). Un geste de
  l'opérateur seul (`--scope subnet`, « Extend to subnet »), jamais autonome.
- **Règle retournée** : une règle à nous qu'un tiers a passée en `Allow`. Elle laisse passer ce que
  notre refus fermait. Gardée et dite par la levée (I4B, I5Q, `turned.py`) ; une levée retenue ainsi rend
  `kept` et la levée par expiration se repose 5 min, puis le double, jusqu'à 1 h (ISO26).

### 0.3 Ce qui est déjà décidé et borne cette note

- **La portée VM** (question 1 de [`module-isolation-iac.md`](module-isolation-iac.md), tranchée) : un
  blocage vise la VM par défaut, c'est la seule portée que Glorfindel prend seul ; le périmètre est un
  geste de l'opérateur.
- **BLK1** (#1479, décision du 02/12) : une adresse d'Internet levée 7 jours après sa dernière
  détection, chaque détection la renouvelle ; plafond de garde de **200 blocages par NSG**
  (`CAP_PER_NSG`), les plus anciens d'Internet levés au-delà, jamais ceux de la zone exposée ni ceux posés
  à la main.
- **BLK2** (décision du 07/12) : regrouper les blocages d'adresses en **une paire par VM bloquée**,
  avant la 1.0, une note d'abord. Cette note précise « par VM » en « par carte » (§1) : c'est la même
  chose pour une VM à une carte.
- **Q29** (ISO21, décision du 07/12), telle qu'elle a été posée et tranchée : « Un lot : les 200
  blocages tiennent dans 100–999, ou le blocage de trop est refusé et le dit. » Elle partait du constat
  qu'« au 81e blocage sur un même NSG, la priorité calculée passe 1000 », dans la forme d'une paire par
  adresse. BLK2 absorbe cette borne : pas de lot ISO21b à part (§6 dit ce qu'elle devient avec la paire
  groupée).
- **ISO9** (#1678, R-B06) : un blocage tenu dont l'adresse est devenue protégée depuis (mise dans
  `never_block`, devenue une adresse du client) n'est **jamais levé seul** ; à chaque passe de la
  réaffirmation, il est rejugé et dit sur une carte `protected_block`, la levée laissée à un humain
  (`glorfindel/reassert_protected.py`) ; seul un blocage de la zone exposée garde son expiration (ISO9b).
  La paire groupée garde cette règle (§9).
- **CMD1** (14/11) : la CLI de l'opérateur (`glorfindel block`, `unblock`, `reset`) écrit sur Azure
  depuis l'hôte où elle tourne, dans l'état de cet hôte ; sur un poste sans watch vivante, c'est **dit,
  pas empêché** (`_state_here_said`, `cli.py:443` ; [`modele-de-menace.md`](modele-de-menace.md),
  « Deux écrivains d'une même VM sur deux hôtes »). La paire groupée change ce que ce second état coûte
  (§2, BLK2-Q5).
- **Q30** : la levée d'une VM supprimée retire les règles marquées pour elle. Un lot à part, ISO22b ;
  cette note dit seulement ce que la paire groupée lui change (§7).
- **Les gardes d'adresse** (SEC2, SEC2b, SEC2c) : `blockable_ip` (`policy.py:419`) refuse tout ce qui
  n'est pas une seule adresse, et toute adresse protégée (plateforme, `never_block`, réseau du client).

---

## 1. La forme de la règle : son nom, sa marque, ce qu'elle porte

**Aujourd'hui.** `_block_ip_vm` (`blocks.py:217`) écrit une paire par adresse et par carte. Le nom se
fait en deux temps : `_block_rule_name` (`network.py:354`) donne le préfixe de l'adresse
(`block_rule_prefix`, `block_names.py`), puis `_placement_rule_base` (`network.py:360`) y ajoute la VM, la
carte et la marque, et coupe le nom de la VM pour tenir dans les 80 caractères avec `-out`. Une IPv6 est
nommée par un jeton de 26 caractères et la marque, sans nom de VM (ISO19). Un second nom existe pour
chaque paire (`_second_base`, I4A) : il sert quand la première paire est tenue par une règle retournée
qui vise une autre VM. Les noms plus anciens (empreintes SHA-1 de 6 ou 8 caractères, noms sans marque)
ne sont plus que lus. Ce qu'on sait d'une adresse (quand elle a été bloquée, par qui, sur quel port,
dans quelle zone, ses placements) vit dans `~/.glorfindel/blocks/<vm>.json`, une entrée par adresse
(`_save_block_state`, `state.py`).

**Avec une paire par carte (tranché ici).**

- **L'unité est la carte : la précision de « une paire par VM ».** La décision du 07/12 dit « une paire
  par VM bloquée ». Pour une VM à une carte (le cas courant), c'est une paire, comme décidé. Elle ne se
  dit autrement que pour une VM à plusieurs cartes : chacune derrière son NSG, une paire sur chaque NSG,
  comme aujourd'hui une paire par adresse y est posée carte par carte ; deux cartes derrière le même NSG,
  deux paires sur ce NSG, au lieu d'une. La marque est celle de la carte ; la règle vise ses adresses
  privées ; le balayage des orphelines et la levée d'une VM supprimée raisonnent par carte. Raison : garder
  la preuve de propriété telle qu'elle est (une marque, une carte), sans rien changer aux lecteurs qui en
  dépendent ; une paire par VM sur un NSG partagé par deux de ses cartes demanderait une marque de VM,
  que rien ne lit aujourd'hui. Le coût : un numéro de plus par carte supplémentaire derrière un même NSG.
- **Le nom : `glorfindel-block-vm-<vm>-<marque>`**, `-out` pour la sortie, le second nom en
  `glorfindel-block-vm-<vm>-b-<marque>` (la forme de `_second_base`).
  - Il garde le préfixe `glorfindel-block-` : le garde des règles retournées (`_TURNED_NAMES`,
    `turned.py`), les balayages et ce qui écarte nos propres règles du calcul d'ombre (`_dropped_first`)
    le voient sans changement.
  - Après le préfixe, `vm-` : jamais un chiffre, jamais un jeton IPv6. Le jeton commence par `0` à `f` et
    ne porte aucun tiret sur 26 caractères ; le nom IPv4 commence par un chiffre. Aucun des motifs de
    `block_names.py` (`_PLAIN_BLOCK`, `_VM_V4`, `_VM_V6`) ne lit un nom groupé comme celui d'une
    adresse, ni l'inverse.
  - Longueur : 20 caractères pour `glorfindel-block-vm-`, 33 pour `-<marque>`, 4 pour `-out` : il reste
    23 caractères au nom de la VM (21 avec `-b`), coupé comme aujourd'hui.
  - Si Azure refuse IPv4 et IPv6 dans une même règle (hypothèse, §12, mesure M5), une seconde paire
    `glorfindel-block-vm6-<vm>-<marque>` porte les IPv6 de la carte. Rien d'autre ne change.
- **Ce que porte la règle : les adresses, rien d'autre.** Entrée : `source_address_prefixes` = les
  adresses bloquées, `destination_address_prefixes` = les adresses privées de la carte (ou `*` sur un NSG
  qui ne gouverne que cette carte, comme aujourd'hui). Sortie : l'inverse. `_put_deny_rule`
  (`network.py:35`) passe déjà ces listes (les « augmented rules »). La description reste vide : 140
  caractères (§10) ne tiennent pas 200 adresses, et une donnée qui vit à deux endroits finit par
  diverger.
- **Ce qu'on sait d'une adresse reste dans l'état local**, une entrée par adresse, ses champs
  inchangés (`blocked_at`, `placed_by`, `threat_port`, `exposed`, `perimeter_subnet`, `placements`,
  `partial`, les marques `unblock_failed`, `unblocking_at`, `drift_*`). Le placement d'une adresse nomme
  la règle groupée où elle est écrite. L'heure de la dernière détection reste dans `internet_seen.json`.

**Si on se trompe.** Un nom qu'un motif d'adresse lit comme une adresse : `sweep_vm_rules` ou
`_block_names_for_target` retirent la paire de toute la VM en croyant lever une adresse, ou la gardent
en croyant qu'elle est à une autre. Un nom sans marque : la paire n'est plus prouvée à nous, un balayage
la laisse, une orpheline n'est plus vue. Une donnée par adresse portée par la règle : un tiers qui
édite la règle édite l'état de Glorfindel.

## 2. Ajouter ou retirer une adresse : lire, modifier, écrire

**Aujourd'hui.** Bloquer une adresse écrit une paire neuve ; lever l'adresse la supprime. Aucune paire
n'est réécrite par une autre adresse. Les écrivains d'une VM sont sérialisés par `_vm_lock`
(`locks.py:86`) : un verrou de fil et un `flock` dans `~/.glorfindel/locks/`, partagé avec la console et
la CLI, réentrant (L27). Le choix d'un numéro sur un NSG prend en plus `_nsg_lock`, un NSG à la fois
(`OneNsgAtATime`, ISO17). L'écriture est un PUT aveugle : `begin_create_or_update`, sans ETag ni
`If-Match`. Une écriture qui a levé une exception est relue (`put_counted`, `landed.py`, PRB2) : posée
malgré l'erreur (un 429 après l'écriture), elle est comptée, l'entrée écrite `partial`. Entre
l'écriture de l'entrée et celle de la sortie, un crash ou un 429 laisse une demi-paire : dite
`partial`, reposée par la réaffirmation.

**Avec une paire par carte.** Chaque ajout et chaque retrait réécrit une règle qui porte d'autres
adresses. Ce qui est tranché ici :

- **La liste écrite vient de l'état local, jamais de la règle lue.** Sous `_vm_lock`, l'état de la VM
  est relu ; la liste d'une paire est l'ensemble des adresses dont un placement nomme cette paire, plus
  celle qu'on ajoute, moins celle qu'on lève. La règle lue sur Azure ne sert qu'à vérifier et à dire ce
  qui a dérivé. Raison : c'est déjà ainsi que la réaffirmation repose une paire (depuis l'état), et une
  adresse qu'un tiers glisserait dans notre règle ne devient pas un blocage de Glorfindel sans passer par
  ses gardes (voir aussi la question BLK2-Q3).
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
- **L'intention s'écrit avant l'écriture à Azure, dans les deux sens.** Un retrait marque déjà
  l'entrée `unblocking_at` avant d'écrire (`unblock.py:118`). Un ajout doit faire de même (un champ
  `placing_at` dans l'entrée de la nouvelle adresse) : sans lui, une paire réécrite avec B, puis un crash
  avant que l'état ne nomme B, et la réécriture suivante (l'ajout de C) écrit la liste de l'état, sans B.
  B est levée sans que rien ne le dise.
- **Un `placing_at` périmé** (un crash entre l'intention et la fin de l'écriture) **est résolu par la
  réaffirmation**, comme elle résout aujourd'hui un `unblocking_at` périmé (`reassert.py:418`, `_stale`),
  sous le verrou de la VM. Le côté sûr, tranché ici : l'adresse reste dans l'état et dans chaque liste
  écrite (un blocage décidé ne se perd pas en silence). La relecture de la paire dit si elle y est : déjà
  écrite des deux côtés, le placement est noté et la marque ôtée, sans carte ; absente ou d'un seul côté,
  c'est une paire incomplète, reposée ou dite comme tout manque (une fois hors `human_only`, sinon une
  carte qui dit la pose interrompue et la commande `glorfindel unblock` si elle n'est plus voulue).
- **Entrée puis sortie, la même liste.** Un crash ou un 429 entre les deux laisse deux listes
  différentes. La relecture de PRB2 s'applique à chacune ; la réaffirmation repose la paire depuis
  l'état, et les deux listes convergent. Le résultat dit `partial` pour l'adresse qui a changé, pas pour
  les autres, qui restent tenues des deux côtés.
- **La relecture après écriture vérifie chaque adresse.** `_block_pair_state` (`block_pair.py`) lit la
  paire par son contenu avec `_names_every` (`nsg_addresses.py:241`), qui lit déjà une liste de
  préfixes : chaque adresse de l'état est cherchée dans la liste écrite. Une adresse qui manque est une
  dérive de cette adresse, pas de la paire entière.
- **ETag et `If-Match` : une hypothèse, pas une base.** La règle de sécurité a un `etag` (« A unique
  read-only string that changes whenever the resource is updated », §10). La page de l'API REST ne liste
  aucun en-tête `If-Match` pour son PUT. Que l'ARM refuse (412) un PUT dont l'`If-Match` ne correspond
  plus est à mesurer (M4). La sérialisation reste `_vm_lock` : seul Glorfindel écrit cette paire, et ses
  écrivains d'un même hôte passent tous par ce verrou. Si M4 confirme, BLK2b ajoute l'`If-Match` en plus,
  contre deux écritures **simultanées** d'un second hôte ou d'un tiers. Il ne protège pas d'un écrasement
  **l'un après l'autre** (ci-dessous) : un hôte qui relit l'ETag juste avant d'écrire sa liste écrase
  quand même ce que l'autre a posé avant.
- **La watch et la CLI en même temps, sur le même hôte.** Les deux prennent `_vm_lock`, `flock` compris :
  la seconde attend (`writer_wait_s`, 900 s), relit l'état sous le verrou, et écrit une liste qui tient
  compte de la première. Deux VM ne partagent jamais une paire : le verrou d'une VM suffit.
- **Deux hôtes, deux états : la liste écrasée l'un après l'autre.** Seule la watch écrit-elle sur le NSG ?
  Non. Depuis FS1e et FSD1 (#1599, #1597), la console et le bot n'écrivent plus sur Azure : ils déposent
  une demande signée que la watch exécute ([`file-actions-signee.md`](file-actions-signee.md)). Mais la
  CLI de l'opérateur garde l'appel direct, « l'issue de secours » (§2.12 de la même note) : `glorfindel
  block`, `unblock` et `reset` écrivent sur le NSG avec le principal de la watch, dans l'état de l'hôte où
  elle tourne (`gestures.contain`, `gestures.py:164`). Lancée sur un poste pendant que la watch tourne sur
  Imladris, elle tient un second état, et c'est **dit, pas empêché** (`_state_here_said`, `cli.py:443` ;
  [`modele-de-menace.md`](modele-de-menace.md), « Deux écrivains d'une même VM sur deux hôtes » : aucun
  verrou commun, assumé). Aujourd'hui, ce second état pose ses propres paires, une par adresse : il
  n'efface jamais celles de l'autre hôte. Avec la paire groupée, il l'efface : Imladris tient [A, B] pour
  `web-01`, le poste bloque X et écrit la liste de son état, [X] ; A et B ne sont plus refusées. La
  réaffirmation d'Imladris voit A et B manquer, repose sa liste [A, B] une fois et le dit (X effacée à
  son tour, sans que le poste le relise), puis, au second retrait, ne fait plus que le dire (« deux
  retraits ont l'air voulus », `reassert.py`) ; en `human_only`, elle ne repose rien et le dit.
  C'est la question BLK2-Q5 ; la recommandation y est de refuser l'écriture groupée d'un hôte sans watch
  vivante quand la paire porte une adresse que son état ne connaît pas.

**Si on se trompe.** Une liste lue sur Azure plutôt que dans l'état : un tiers ajoute `0.0.0.0/0` à
notre règle, et Glorfindel le réécrit à chaque ajout. Une liste calculée hors du verrou : deux écrivains
lisent [A], l'un écrit [A, B], l'autre [A, C] ; B est perdue (« lost update »), sans que rien ne le dise.
Une intention non notée avant l'écriture : une adresse posée à Azure, absente de l'état, effacée par la
réécriture suivante. Une adresse en levée retenue ou partielle ôtée de la liste : la réécriture suivante
lève ce que le garde des règles retournées venait de retenir. Un second hôte qui écrit sa liste : les
adresses de l'autre levées jusqu'à la passe suivante de sa réaffirmation, puis pour de bon au second
retrait, dites seulement.

## 3. La levée et l'expiration : la dernière adresse retirée

**Aujourd'hui.** `unblock_ip` (`unblock.py`) supprime la paire de l'adresse, sur ses placements, puis
la règle enregistrée, puis balaie les NSG des cartes de la VM par les noms de l'adresse
(`_sweep_block`, `_block_names_for_target`). L'expiration (`internet_blocks.py`) passe par la même
levée, sous le verrou (`internet_lift.py`), après une lecture de tout ce qu'elle touche
(`lift_unreadable`, BLK1c). Le résultat : `unblocked`, `not_found` ou `unblock_partial` (avec `kept`).

**Avec une paire par carte.** Lever A, c'est réécrire la paire sans A. Lever la dernière adresse,
c'est supprimer la paire.

- **Tranché ici : la paire vide est supprimée, pas de sentinelle.** La sentinelle de L8
  ([`module-isolation-iac.md`](module-isolation-iac.md), « une sentinelle quand elle est vide ») existe
  parce que la règle de liste y est déclarée par Terraform : la supprimer ferait une dérive. Notre paire
  n'est déclarée par personne d'autre. Une sentinelle (une adresse de documentation) serait une règle à
  nous qui ne bloque rien, qu'il faudrait exclure de chaque lecteur, du compte de BLK1 et du balayage des
  orphelines. Raison : moins d'états possibles, et une paire absente se lit déjà comme « rien de bloqué ».
- **Le balayage par les noms d'une adresse ne suffit plus.** Une adresse dans une paire groupée n'a pas
  de nom à elle. `_sweep_block` doit aussi lire les paires groupées de chaque carte (par la marque) et
  retirer l'adresse de leurs listes. Une adresse trouvée dans une paire groupée sans entrée d'état
  (l'état perdu) se retire comme aujourd'hui une paire sans état : sous le verrou, dite.
- **BLK1 lit la paire comme l'unité partagée, et la paire groupée la tromperait.** Aujourd'hui,
  `internet_blocks._pairs` (`internet_blocks.py:136`) donne les paires d'une entrée par (NSG, nom de la
  règle) ; `_unit` (`:153`) lève ensemble tous les blocages qui nomment une même paire (un périmètre,
  BLK1c) ; `over_cap` (`:170`) compte les paires par NSG ; `internet_lift._shared_with`
  (`internet_lift.py:213`) retient la levée d'un blocage tant qu'un autre qui nomme sa paire n'est pas
  dû. Avec une paire groupée, ces quatre lectures, laissées telles quelles, font trois erreurs :
  - **le plafond compte des cartes**, pas des adresses : 200 cartes à 50 adresses chacune passent sous
    « 200 blocages par NSG », soit 10 000 adresses, au-delà de la limite de 6,000 préfixes (§10) ;
  - **l'expiration de A est retenue par B** : B, de la même carte, nomme la même paire et n'est pas dû,
    donc `_shared_with` dit « its rules shared with the block of B, not yet due », et A ne tombe jamais
    tant que la carte est attaquée par une autre adresse ;
  - **le plafond lève toute la carte** : `_unit` ramasse chaque adresse de la paire, et la plus vieille
    adresse d'une carte emporte les autres.
- **Tranché ici, dans BLK2b1 : une paire groupée n'est pas une paire partagée.** L'unité de BLK1 et son
  compte restent l'adresse : la clé de `_pairs` devient (NSG, nom de la règle, adresse) pour une paire
  groupée, ce qui laisse `_unit` et `_shared_with` ne réunir que les détenteurs d'une même adresse sur une
  même règle. Le partage reste un sujet de périmètre seulement (§8), où une paire a plusieurs
  détenteurs. « 200 blocages par NSG » reste 200 adresses ; le texte de `CAP_PER_NSG` (« 400 règles ;
  Azure en tient 1000 ») est à reprendre par BLK2b2 (§10). Un mutant de BLK2b1 garde la clé sans
  l'adresse (§13) ; un test de BLK2b1 fait expirer A seule sur une carte qui tient A et B, et fait
  passer le plafond à une carte de trois adresses.

**Si on se trompe.** Une levée qui supprime la paire au lieu de la réécrire lève toutes les adresses de
la VM. Une réécriture sans la dernière adresse avec une liste vide : Azure refuse peut-être une règle sans
préfixe (hypothèse), ou l'accepte avec `*` (le pire : un refus de tout), d'où la suppression. Un
balayage qui ne lit que les noms d'adresse laisse A dans la liste : la console dit « levé », Azure le
bloque encore. BLK1 qui lit la paire groupée comme partagée : une adresse qui n'expire jamais tant que la
carte en voit une autre, un plafond qui laisse passer dix fois plus d'adresses, une carte levée entière
pour une seule adresse trop vieille.

## 4. Une règle retournée par un tiers (ISO26)

**Aujourd'hui.** Une règle à nous passée en `Allow` laisse passer une adresse. Le garde
`_held_by_turned` (`turned.py`, I4B, I5Q) retient la suppression d'un refus quand une règle à nous,
retournée, attend derrière lui pour la VM qui porte l'adresse. La levée rend alors `kept` ; l'expiration
se repose 5 min, puis le double, jusqu'à 1 h (ISO26, R-C08). La réaffirmation repose la règle de la VM
qu'un tiers a retournée (RB1). Le second nom (I4A) sert quand la première paire est tenue par une règle
retournée qui vise une autre VM.

**Avec une paire par carte.**

- **Une paire retournée ouvre toutes les adresses de la carte d'un coup.** Aujourd'hui, retourner une
  paire ouvre une adresse. Demain, elle en ouvre N. La carte d'escalade doit nommer les N adresses, pas
  seulement la règle (tranché ici : c'est ce qui change pour l'opérateur, et il le doit savoir).
- **Ce que tente la watch** : la réaffirmation repose la paire depuis l'état, comme aujourd'hui (RB1) ;
  rien ne change à ce chemin, sauf que la liste reposée est celle de l'état (§2). Ses deux bornes
  restent, et pèsent N fois plus : elle ne repose rien sur une VM en `human_only` (`reassert.py:11`,
  `:503`), elle le dit seulement ; et elle ne repose qu'une fois, puis, au second retrait, ne fait plus
  que le dire. Dans ces deux cas, **les N adresses de la carte restent ouvertes jusqu'à ce qu'un humain
  agisse**, là où aujourd'hui une seule l'était. La carte d'escalade le dit en ces mots.
- **La levée d'une adresse pendant que la paire est retournée** n'a pas de réponse d'usage. Réécrire la
  paire sans A la remet en refus pour toutes les autres (ce que la réaffirmation ferait), mais c'est une
  écriture sur une règle qu'un tiers vient de changer, hors du chemin de la réaffirmation. C'est la
  question BLK2-Q2.
- **Une règle retournée tient-elle désormais toutes les adresses de la VM ?** Oui, pour la levée par
  expiration : une paire retenue par le garde retient chaque adresse qu'elle porte, plus seulement une.
  Le repos de 5 min à 1 h d'ISO26 s'applique alors à chaque adresse de la paire, et la carte d'escalade
  dit pourquoi (une seule fois pour la paire, pas une fois par adresse).
- **Le second nom (I4A) reste par carte** : `glorfindel-block-vm-<vm>-b-<marque>`. Quand la première
  paire est tenue par une règle retournée qui vise une autre VM, la liste entière va sous le second nom.

**Si on se trompe.** Une carte d'escalade qui dit « une règle retournée » sans les adresses :
l'opérateur sous-estime ce qui est ouvert, et en `human_only` personne ne le referme. Un garde jugé par
paire et non par adresse : la levée de A
retenue parce qu'une règle retournée couvre B, ou l'inverse, A levée alors qu'une règle retournée la
laisse passer derrière.

## 5. L'ordre face aux allow du client (I4D), l'ombre, le port de la menace

**Aujourd'hui.** `_plan_block` (`blocks.py:70`) juge chaque adresse : `_shadowing_rules`
(`nsg.py:36`) cherche les allow placées avant le numéro choisi qui laissent passer l'attaquant vers la
carte (entrée) ou la carte vers lui (sortie), sur le port de la menace s'il est connu (`threat_port`).
Une allow qui ouvre ce port est un contournement (`bypassed`) ; une qui en ouvre un autre est dite comme
exposition. Un contournement certain envoie la paire sur le NSG du sous-réseau (`alt_nsg`, ISO4b) ; un
incertain est dit (`precedence_unknown`). `_allows_passed_by_its_replacement` (`nsg.py:251`, I4D) refuse
qu'une réécriture fasse passer une allow qu'une règle plus ancienne arrêtait. `_report_block_shadowing`
dit tout cela dans le résultat. Tout est **par adresse**.

**Avec une paire par carte (tranché ici).** Le plan reste par adresse ; le regroupement se fait à
l'écriture.

- Chaque adresse ajoutée est jugée comme aujourd'hui, au numéro de la paire de sa carte sur ce NSG.
  Une adresse contournée sur le NSG de la carte va dans la paire groupée de la carte **sur le NSG du
  sous-réseau** : une carte peut avoir une paire sur chaque NSG qui la gouverne, chacune avec ses
  adresses. Le placement de l'adresse dans l'état dit laquelle.
- Le port de la menace reste dans l'entrée de l'adresse. La règle groupée refuse tous les ports, comme
  aujourd'hui ; le port ne sert qu'au jugement d'ombre de son adresse.
- Le résultat de `block_suspicious_ip` reste celui d'une adresse (`bypassed`, `drop_to`,
  `precedence_unknown`) : l'interface ne change pas, les appelants (`agent.py`, `action_breaker.py`,
  `gestures.py`, `queue_watch.py`, `cli.py`, `exposed_blocks.py`, `internet_lift.py`, la réaffirmation)
  non plus.
- **Une réécriture ne fait jamais descendre la paire derrière une allow.** `_pair_priorities` garde le
  numéro d'une règle à nous s'il est plus petit, dans sa direction (I5R) : la paire réécrite sous le même
  nom ne peut que garder son numéro ou monter (un numéro plus petit), jamais passer derrière une allow
  qu'elle précédait. Le jugement d'ombre de chaque adresse se refait à chaque écriture, au numéro écrit,
  ce qui ne coûte rien de plus que de le faire pour l'ajoutée.
- **Le vrai risque est ailleurs : une adresse qui change de règle.** Quand une adresse quitte une règle
  pour une autre, d'un autre nom, placée plus loin, ce qui passait entre les deux numéros passe. Cela
  arrive dans trois chemins : la migration (§7, sa paire par adresse remplacée par la paire groupée) ; le
  second nom (I4A, la liste qui passe sous `-b-`) ; le NSG du sous-réseau (`alt_nsg`, l'adresse qui part
  du NSG de la carte). C'est le cas qu'I4D a trouvé (graine 1618) et que
  `_allows_passed_by_its_replacement` (`nsg.py:251`) juge, **règle ancienne par règle ancienne** : une
  ancienne règle placée avant une allow que la nouvelle suit reste en place et c'est dit (`before_allow`,
  `blocks.py:108`). BLK2b1 garde ce jugement pour chacun des trois chemins, pour chaque ancienne règle
  que l'écriture remplace, pas pour la paire groupée comme un tout.

**Si on se trompe.** Un jugement par paire : une allow du client pour 198.51.100.0/24 placée avant la
paire, et l'adresse 192.0.2.10 dite contournée, ou 198.51.100.7 dite tenue alors qu'elle passe. Une
adresse qui passe de sa paire par adresse en 210 à la paire groupée en 250, une allow du client en 230
entre les deux, et l'ancienne paire supprimée : l'adresse passe par l'allow, sans que rien ne le dise.

## 6. Les priorités, et la borne 100–999 de Q29

**Aujourd'hui.** `_pair_priorities(rules, in, out, start, step, taken)` (`nsg.py:221`) prend le premier
numéro libre dans `range(start, 4000, step)` ; un blocage part de 200 par pas de 10 (`blocks.py:101`, et
`:395` pour le périmètre). Aucune raison n'est écrite pour ce pas, ni dans le code, ni dans `docs/`. Une
règle à nous garde son numéro s'il est plus petit, dans sa direction (I5R) ; notre `-out` retournée en
`Inbound` ne libère pas le sien (RB1). L'isolement prend déjà le premier numéro libre à partir de 100,
par pas de 1 (`isolation.py:449`). Le registre (R-B07) dit : au 81e blocage d'un NSG au plus tard, le
numéro passe 1000, hors de la plage 100–999 que `docs/azure.md` promet à Glorfindel, là où vont les allow
du client. Q29 (§0.3), mot pour mot : « Un lot : les 200 blocages tiennent dans 100–999, ou le blocage
de trop est refusé et le dit. »

**Avec une paire par carte (tranché ici).**

- Un numéro par carte et par NSG, plus un par adresse. Sur le NSG d'une carte, une paire de blocage en
  tout. Sur le NSG d'un sous-réseau, une paire par carte derrière lui qui a un blocage, plus une par
  adresse de périmètre.
- **Un changement de convention : le pas passe de 10 à 1, de 200 à 999.** Ce n'est pas Q29 qui
  l'impose : avec la paire groupée, 80 numéros (200 à 990 par pas de 10) tiendraient 80 cartes, et les
  200 blocages de Q29 tiendraient dès qu'ils viennent de moins de 80 cartes. Le pas de 1 sert deux cas
  que le pas de 10 ne tient pas : le périmètre reste par adresse (BLK2-Q4, option 1), un numéro par
  adresse sur le NSG du sous-réseau ; et un NSG de sous-réseau peut gouverner plus de 80 cartes
  bloquées. Par pas de 1, 800 numéros, pour les paires groupées et les périmètres ensemble. Le pas de 10
  ne gardait de place à personne : les allow du client restent au-delà de 999 (`docs/azure.md`), et
  l'isolement prend déjà ses numéros par pas de 1. Ce qui change pour qui lit un NSG : les numéros de nos
  blocages ne sont plus des dizaines. `docs/azure.md` le dit avec BLK2b1.
- **Au-delà de 999 : refusé et dit, jamais écrit à 1000 ou plus.** Le résultat dit
  `priority_range_full` avec le NSG ; la carte d'escalade le dit ; aucune règle n'est écrite. C'est la
  seconde branche de Q29, et elle ne tombe qu'au 801e détenteur d'un même NSG.
- Combien de VM tiennent sur un NSG : 800 cartes bloquées derrière un même NSG de sous-réseau (moins les
  périmètres, moins ce que l'isolement prend au-dessus de 199). Le nombre d'adresses par carte ne
  compte pas ici : il est borné par §10.
- La même borne s'applique aux paires par adresse encore en place pendant la migration (§7) : chacune
  garde son numéro jusqu'à ce qu'elle parte.

**Si on se trompe.** Un pas de 10 gardé : 200 blocages venus de 200 cartes derrière un même NSG de
sous-réseau ne tiennent plus dans la plage, la 81e carte est refusée, et Q29 n'est pas tenue.
Un numéro écrit à 1000 ou plus : la paire passe derrière une allow du client, et « dit contourné » ne
l'empêche pas. Une borne appliquée aux adresses et non aux paires : des refus sans raison sur une VM qui a
beaucoup d'adresses.

## 7. Migrer les paires déjà posées par adresse

**Aujourd'hui.** Rien à migrer : une seule forme écrite. Les formes plus anciennes de noms (SHA-1,
sans marque) sont lues seulement, par chaque lecteur : `_older_rule_bases`, `_legacy_rule_base`
(`network.py`), `sweep_vm_rules` (`sweep.py:38`, `reset --from-azure`), `find_orphan_rules`
(`sweep.py:290`), `unblock_ip` et ses balayages, la levée d'une VM supprimée (`_gone_vm_blocks`).

**Avec une paire par carte.** Au déploiement de BLK2b, les NSG portent des paires par adresse (le banc :
60 paires de blocage sur un même NSG, signalé le 07/12). Chaque lecteur doit lire les deux formes tant
qu'une paire par adresse existe :

- **la console** lit l'état local, une entrée par adresse : rien ne change pour elle, sinon la carte
  d'escalade d'une paire retournée (§4) ;
- **`glorfindel unblock`** passe par `unblock_ip` : il lève l'adresse de la paire groupée, ou supprime sa
  paire par adresse, selon ce qu'il trouve ;
- **`reset --from-azure`** (`_do_reset_from_azure`, `cli.py:1565`) balaie par les noms : il doit
  reconnaître `glorfindel-block-vm-…-<marque>` par sa marque, comme il reconnaît aujourd'hui les noms
  par l'adresse ;
- **le balayage des orphelines** lit la marque à la fin du nom : un nom groupé la porte au même endroit,
  à vérifier par un test de BLK2b ; une orpheline groupée coupe N adresses vers la VM qui a repris
  l'adresse privée, et sa carte d'escalade le dit ;
- **la levée d'une VM supprimée** (Q30, ISO22b) cherche les règles marquées pour ses cartes : un nom
  groupé est marqué, rien à ajouter sinon le lire.

Ce que la migration fait, quel que soit son moment (tranché ici) :

- **Écrire d'abord, retirer ensuite, sous `_vm_lock`** : la paire groupée avec toutes les adresses de
  l'état (§2), puis les paires par adresse, une par une.
- **I4D juge chaque ancienne paire** (§5) : `_allows_passed_by_its_replacement` compare son numéro à
  celui de la paire groupée ; une ancienne paire placée avant une allow du client que la paire groupée
  suit **reste en place, et c'est dit** (`before_allow`, comme `_plan_block` le fait déjà pour `drop`,
  `blocks.py:98`). Elle part plus tard, avec la levée de son adresse.
- **C'est une écriture neuve, pas une réaffirmation.** La réaffirmation repose ce qui manque ; la
  migration change la forme de ce qui est en place. Elle ne prend aucune décision de blocage neuve
  (chaque adresse migrée était déjà bloquée), mais elle écrit sur Azure. Qu'elle passe aussi sur une VM
  en `human_only`, et quand, c'est ce que BLK2-Q1 tranche.

Le moment de la migration n'a pas de réponse d'usage : c'est la question BLK2-Q1.

**Si on se trompe.** Un lecteur qui ne lit qu'une forme : `reset --from-azure` laisse les paires
groupées, ou une levée dit « levé » sur la paire par adresse alors que l'adresse reste dans la paire
groupée. Une migration qui supprime avant d'écrire : un trou, où l'adresse passe. Une migration hors du
verrou de la VM : une expiration qui court en même temps lève une adresse que la migration réécrit. Une
migration qui retire une ancienne paire sans I4D : l'adresse passe par l'allow du client que l'ancienne
paire précédait (§5).

## 8. Le périmètre du sous-réseau : par adresse, ou une liste par NSG

**Aujourd'hui.** `_block_ip_subnet` (`blocks.py:370`) écrit une paire `glorfindel-block-<adresse>`
(sans VM ni marque) sur le NSG du sous-réseau, de l'attaquant vers `*`. Plusieurs VM peuvent la nommer :
elle ne tombe qu'avec tous ses détenteurs (BLK1c). La promotion d'un blocage de VM en périmètre
(`replace=True`, « Extend to subnet ») écrit d'abord le périmètre, puis retire le blocage de la VM
(`_promote`, I4P) : jamais de trou. Chaque écriture de périmètre est notée dans
`perimeter_writes.jsonl` (`pair_journal.py`, L1W).

**Avec une paire par carte.** Deux formes possibles : garder une paire par adresse, ou une liste par
NSG, comme la règle de L8 en 101. C'est la question BLK2-Q4. Quoi qu'elle réponde, la promotion change
d'une seule façon : elle écrit le périmètre, puis **réécrit** la paire groupée de la VM sans l'adresse
(au lieu de supprimer une paire), toujours dans cet ordre.

**Si on se trompe.** Une liste par NSG faite sans regarder BLK1c : une paire partagée par plusieurs
détenteurs devient une liste partagée par plusieurs adresses et plusieurs détenteurs chacune, et la
levée d'une adresse réécrit une règle que d'autres VM tiennent. Une promotion qui réécrit la paire de la
VM avant d'écrire le périmètre : un trou.

## 9. Le garde : jamais ce qui coupe trop

**Aujourd'hui.** Chaque blocage passe par `blockable_ip` (`policy.py:419`) avant toute écriture :
`single_host_ip` refuse `*`, `any`, un préfixe plus large qu'une adresse, une étiquette de service
(`Internet`, `VirtualNetwork`…) ; `protection` refuse la plateforme, `never_block`, le réseau du client
(SEC2), une origine attendue ; la zone exposée est bloquable, 24 h (SEC2c). Une liste `never_block`
illisible refuse tout.

**Avec une paire par carte (tranché ici).** La paire groupée garde la règle d'ISO9 telle qu'elle est ;
elle distingue ce qui n'a jamais pu être un blocage de ce qui l'était et est devenu protégé.

- **L'adresse ajoutée est jugée par `blockable_ip`, comme aujourd'hui** : refusée, elle n'entre pas
  dans la liste, et le résultat le dit. Rien ne change pour l'ajout.
- **Le garde de forme juge chaque adresse de chaque écriture.** Avant chaque PUT, la liste écrite passe
  par la forme de `single_host_ip` et par les adresses de la carte, adresse par adresse : jamais `*`,
  `any`, `0.0.0.0/0`, `::/0`, `Internet`, `VirtualNetwork`, `AzureLoadBalancer` ou toute étiquette, un
  préfixe plus large qu'une adresse, une adresse privée de la carte ou de son VNet. Une telle entrée n'a
  jamais pu passer le garde à son ajout : elle vient d'un état édité ou abîmé. Elle n'est pas écrite, et
  c'est dit sur la carte d'escalade de la VM (l'adresse, la raison) ; le reste de la liste s'écrit.
  Raison : une liste réécrite cent fois porte les entrées d'avant, et une seule entrée de cette sorte
  coupe la VM de tout Internet à chaque réécriture.
- **Une adresse devenue protégée depuis son blocage reste dans la liste (ISO9, R-B06).** Mise dans
  `never_block`, devenue une adresse du client (SEC2), de la plateforme ou une origine attendue : la
  couche de `protection` (`policy.refuses_block`) ne la retire pas de la liste écrite. Elle reste
  refusée ; la réaffirmation la rejuge à chaque passe et le dit une fois par fait sur une carte
  `protected_block` (`glorfindel/reassert_protected.py`, la marque `protected_said` sur son entrée),
  qui donne la levée par la CLI ; elle n'est **jamais levée seule**, seul un humain la lève. Seul un
  blocage de la zone exposée garde son expiration, protégé ou non (ISO9b). Raison : c'est la règle
  tranchée par ISO9, et la paire groupée n'y change rien ; la renverser en silence lèverait une adresse
  qu'un attaquant tient peut-être encore, sur le seul fait qu'une liste a changé. La renverser se
  poserait comme une question au mainteneur ; cette note ne la pose pas.
- **Une liste vide n'est jamais écrite** (§3).
- La destination de l'entrée (les adresses privées de la carte) se calcule comme aujourd'hui
  (`_scope_to_nic`, `_ip_scoped`) : le garde porte sur la source.

**Si on se trompe.** Un garde de forme qui ne juge que l'adresse ajoutée : un `0.0.0.0/0` glissé dans
l'état devient un refus de tout Internet pour la VM, réécrit à chaque blocage. Une liste vide écrite comme
`*` : la VM coupée de tout. La couche de `protection` appliquée à la réécriture : une adresse qu'on vient
de mettre dans `never_block` est levée à la prochaine écriture sur la carte, sans carte `protected_block`,
contre ISO9 ; un mutant de BLK2b1 la retire ainsi (§13).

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

- **Un écart à dire** : le code et la doc disent qu'Azure tient 1000 règles par NSG
  (`internet_blocks.py:5`, `CAP_PER_NSG` ; R-B07 ; `docs/azure.md`, BLK1). La page lue le 07/12 dit
  2,000. Ni l'un ni l'autre n'est mesuré (M3). Avec la paire groupée, la limite de règles cesse de
  compter : 800 numéros (§6) font au plus 1600 règles de blocage. C'est la limite de 6,000 adresses par
  NSG qui compte désormais, de chaque côté : à l'entrée, la source porte les adresses bloquées de
  toutes les paires ; la destination, les adresses privées des cartes. À la sortie, l'inverse.
- **Aucun chiffre par règle** n'est publié sur ces deux pages : à mesurer (M1). BLK2b refuse et dit
  au-delà du chiffre mesuré, comme pour la plage (§6) ; avant la mesure, il refuse au-delà de 200
  adresses par paire, le plafond de BLK1 par NSG.
- **Le mélange IPv4 et IPv6** dans une même règle n'est dit nulle part sur ces pages : à mesurer (M5).
- **Une adresse ajoutée à une paire ne coupe pas une session déjà ouverte** depuis elle : c'est déjà
  vrai d'une paire neuve, la source le dit des deux. La paire groupée ne change rien ici ; la coupure des
  sessions reste le travail de l'isolement.

## 11. La machine à invariants

**Aujourd'hui.** `tests/unit/test_invariants.py` (I1–I12, L1–L4, U1), sur `tests/unit/fake_azure.py`.
Ses oracles viennent du journal du test, jamais des marqueurs du code (A0). Un seul attaquant :
`ATTACKER = "192.31.196.7"` (`fake_azure.py:1174`), essayé sur douze chemins (`ATTACKER_WAYS`,
`fake_azure.py:1185` : entrée et sortie, ports 22, 443 et 8080, TCP et UDP). La règle de blocage de la
machine appelle `block_suspicious_ip(ATTACKER, rid, scope="vm", threat_port=port)`. Le faux Azure lit
déjà plusieurs préfixes par règle (`_side`), refuse deux règles à la même priorité dans la même direction
(`SecurityRuleConflict`) et applique la règle de nom (80 caractères, en hypothèse). Il n'applique ni
limite de règles par NSG, ni limite de préfixes, ni plage 100–4096, ni ETag.
`tests/unit/test_invariant_regressions.py` : 355 séquences figées, 144 dont le nom parle de blocage, de
périmètre ou de levée, 147 lignes qui citent `glorfindel-block-`. 37 fichiers `test_*.py` de
`tests/unit` citent ce préfixe (40 avec les trois corps du SDK de `tests/unit/sdk_bodies/`).

**Avec une paire par carte (tranché ici, pour BLK2b).**

- **Au moins trois attaquants** : `ATTACKERS`, trois adresses (une IPv4, une seconde IPv4, une IPv6),
  bloquées et levées dans n'importe quel ordre. Avec un seul, une liste n'a jamais deux éléments, et
  aucune propriété ne voit une adresse perdue par une réécriture.
- **Une propriété de plus, tirée du journal** : à tout moment, chaque adresse que le journal dit bloquée
  pour une VM (ni levée, ni expirée, ni refusée à l'ajout) est refusée sur les douze chemins
  d'`ATTACKER_WAYS`, rapportés à cette adresse, vers et depuis cette VM ; une adresse devenue protégée
  depuis son blocage le reste (ISO9) ; chaque adresse que le journal dit levée passe à nouveau, sauf si
  un autre blocage la tient. Son nom est donné par BLK2b1, à la suite de la docstring.
- **Ce que le faux Azure doit apprendre** : la plage 100–4096 (refus au-delà) ; un plafond de préfixes
  par règle et par NSG, réglé sur la mesure (M1, M2), refusé comme Azure le refuse ; le mélange IPv4 et
  IPv6, accepté ou refusé selon M5 ; l'ETag et `If-Match`, seulement si M4 le confirme. Chacun avec la
  mention « mesuré au banc le … » ou « hypothèse », comme le reste de sa docstring.
- **Les oracles qui changent** : ceux qui cherchent une règle de blocage par son nom d'adresse. Ils
  lisent le contenu (la source porte l'adresse), plus le nom. Les oracles qui jugent un flux, par
  l'évaluation des NSG, ne changent pas.
- **Les séquences figées** : leurs pas restent ; les assertions qui citent un nom de règle sont
  réécrites. Chaque séquence est rejouée avant et après, et celles qui changent d'issue sont dites dans
  la PR, une par une. Celles qui mènent par une paire par adresse déjà posée deviennent les tests de la
  migration (§7).

**Si on se trompe.** Un seul attaquant gardé : la perte d'une adresse par réécriture, le défaut le plus
probable de BLK2b, n'est jamais tirée. Un faux Azure plus permissif qu'Azure : la machine passe, le banc
échoue. Des oracles qui lisent le nom : ils prouvent la forme, pas le blocage.

## 12. La mesure au banc, avec BLK1

Chaque mesure dit ce qui la confirme et ce qui l'infirme. Aucune ne se lance sans Jonathan (une
écriture sur le NSG du banc). Elles se font sur un NSG jetable du banc, sans VM derrière, sauf M6 et M7.

| | Ce qu'on mesure | Confirme | Infirme |
|---|---|---|---|
| M1 | Une règle `Deny` dont la source porte 2, 200, 1000, puis 4000 adresses (documentation et plages réservées) | chaque PUT accepté, relu à l'identique ; le premier refusé donne le chiffre et le code d'erreur | un refus à 200 ou moins : la paire groupée doit se couper en plusieurs règles |
| M2 | Plusieurs paires sur un NSG, jusqu'à dépasser 6,000 adresses en source | le refus tombe au-delà de 6,000, de ce côté seul | un refus plus tôt, ou aucun : le chiffre de la page est faux pour ce cas |
| M3 | Des règles sur un NSG jetable, jusqu'au refus | le refus tombe après la 2,000e | un refus après la 1,000e : le code avait raison, la page est fausse |
| M4 | Un PUT avec `If-Match` et un ETag périmé, puis à jour | 412 sur le périmé, succès sur le bon | succès sur le périmé : l'en-tête est ignoré, `_vm_lock` reste seul |
| M5 | Une règle dont la source porte une IPv4 et une IPv6 | le PUT accepté, les deux filtrées | refusé : une seconde paire `vm6` par carte (§1) |
| M6 | La VM du banc, une paire groupée à deux adresses ; on lève l'une, l'autre reste ; une sonde depuis chaque adresse (deux sources de sonde à tenir au banc) | la levée n'ouvre que l'adresse levée ; l'autre reste refusée sur les deux sens | l'autre passe, même un instant : la réécriture n'est pas atomique côté Azure, et la levée doit passer par une paire de transition |
| M7 | Le temps entre le PUT d'une liste et l'effet sur une sonde, pour une adresse ajoutée à une paire et pour une paire neuve | les deux du même ordre | la réécriture beaucoup plus lente : le délai du blocage autonome grandit |
| M8 | Un nom de 80 caractères (la VM coupée), un de 81 | le premier accepté, le second refusé | une autre borne : le calcul de `_placement_rule_base` est à revoir |
| M9 | L'expiration de BLK1 sur une paire groupée : trois adresses, une vue il y a plus de 7 jours | la passe lève celle-là seule, la paire réécrite, les deux autres tenues ; l'état et `internet_lifts.jsonl` le disent | la paire supprimée, ou rien levé |

M1 à M5 et M8 se mesurent sans VM, par l'API seule ; M6, M7 et M9 sont des mesures de BLK1 au banc,
avec la VM du banc. Le carnet du banc reçoit chacune, avec sa date.

## 13. Le découpage de BLK2b

**Tranché ici : deux lots, l'un après l'autre.** Raison : 37 fichiers de tests citent le préfixe (40 avec
les corps du SDK), et les
modules touchés sont à quelques lignes du plafond de 500 (`blocks.py` 496, `unblock.py` 494,
`network.py` 499, `sweep.py` 493 ; `test_actions_split.py`, `test_file_sizes.py`) : chacun devra se
découper en chemin. Un lot seul serait une PR trop large pour une relecture.

- **BLK2b1, l'écriture groupée.** Le nom (§1) ; la liste depuis l'état, sous le verrou, l'intention
  notée avant, les levées retenues ou partielles et les `placing_at` dans la liste, un `placing_at`
  périmé résolu par la réaffirmation (§2) ; la levée par réécriture, la suppression de la paire vide, et
  BLK1 qui compte et lève par adresse, pas par paire (`_pairs`, `_unit`, `over_cap`, `_shared_with`,
  §3) ; le garde de forme sur chaque adresse, ISO9 gardée (§9) ; le jugement d'ombre par adresse, I4D
  par ancienne règle (§5) ; le pas de 1 et le refus au-delà de 999 (§6) ; chaque lecteur lit les deux
  formes (§7) ; la carte d'escalade d'une paire retournée nomme ses adresses, et dit qu'elles restent
  ouvertes en `human_only` (§4). La machine : trois attaquants, la propriété neuve (§11).
  **Mutants : 13 à réserver**, un par défaut le plus probable :
  1. la liste lue sur Azure au lieu de l'état ;
  2. une adresse en `placing_at` (périmé compris) hors de la liste ;
  3. une adresse en levée retenue ou partielle (`unblocking_at`, `unblock_failed`) ôtée de la liste ;
  4. une adresse devenue protégée ôtée de la liste (ISO9 renversée) ;
  5. une entrée mal formée (`single_host_ip`) écrite quand même ;
  6. la paire supprimée au lieu de réécrite ;
  7. la liste vide écrite ;
  8. l'ombre jugée par paire ;
  9. le pas de 10 ;
  10. un numéro ≥ 1000 écrit ;
  11. le balayage par les noms d'adresse seuls ;
  12. BLK1 qui lit la paire groupée comme partagée (la clé de `_pairs` sans l'adresse) ;
  13. le plafond de BLK1 qui compte des paires, pas des adresses.
- **BLK2b2, la migration et les limites.** La migration selon BLK2-Q1, écrite avant de retirer, sous le
  verrou, I4D par ancienne paire (§7) ; la réponse de BLK2-Q2 (§4), de BLK2-Q3 (§2), de BLK2-Q4 (§8) et
  de BLK2-Q5 (§2) ; le faux Azure réglé sur la mesure (§11), avec les chiffres de M1 à M5 ; le texte de
  `CAP_PER_NSG` et de R-B07 repris. **Mutants : 8 à réserver** : la migration qui retire avant d'écrire ;
  la migration qui retire une ancienne paire qu'une allow du client sépare de la paire groupée (I4D) ; la
  migration hors du verrou ; la réponse de BLK2-Q2 renversée ; celle de BLK2-Q3 ; celle de BLK2-Q5 ; la
  promotion qui réécrit la paire de la VM avant le périmètre (§8) ; une limite du faux Azure relâchée.

**Ce qui a changé depuis la première version de cette note** : 10 et 6 mutants sont devenus 13 et 8.
Dans BLK2b1, « le garde sur l'ajoutée seule » et « l'adresse refusée écrite quand même » se fondent en
un seul (5, l'entrée mal formée écrite), « l'intention absente » devient le 2 (`placing_at` hors de la
liste), et quatre viennent de la relecture : les levées retenues dans la liste (3), ISO9 gardée (4),
BLK1 lu par adresse (12, 13). Dans BLK2b2, deux de plus : I4D dans la migration et BLK2-Q5.

La plage de mutants est donnée par l'Orchestre au lancement de chaque lot, jamais choisie ici.

## 14. Ce que la note tranche, en une ligne chacun

- L'unité est la carte, pas la VM : la marque et les lecteurs qui en dépendent restent tels quels.
- Le nom `glorfindel-block-vm-<vm>-<marque>` : le préfixe garde les gardes, `vm-` ne se lit jamais
  comme une adresse.
- La règle ne porte que des adresses, la description reste vide : une donnée à un seul endroit.
- La liste écrite vient de l'état, sous `_vm_lock` : la réaffirmation fait déjà ainsi.
- L'intention d'un ajout notée avant l'écriture : sinon une réécriture lève une adresse en silence.
- Une adresse dont la levée n'a pas abouti (retenue, partielle) reste dans la liste : seule l'adresse
  qu'on lève en sort, un refus de trop vaut mieux qu'une levée que le garde venait de retenir.
- Un `placing_at` périmé se résout par la réaffirmation, comme un `unblocking_at`, l'adresse gardée dans
  la liste.
- La CLI d'un second hôte écrit sa liste sur la même paire : le risque est dit, la réponse est BLK2-Q5.
- ETag et `If-Match` à mesurer, pas à supposer : la page n'en dit rien pour ce PUT.
- La paire vide supprimée, sans sentinelle : la sentinelle de L8 n'existe que pour Terraform.
- Une paire groupée n'est pas une paire partagée : BLK1 compte, retient et lève par adresse, son plafond
  reste 200 adresses par NSG ; le partage reste au périmètre.
- Une paire retournée nomme ses N adresses sur la carte d'escalade, et dit qu'elles restent ouvertes en
  `human_only` ou après la première remise : l'opérateur doit savoir ce qui est ouvert.
- Le jugement d'ombre reste par adresse, une carte peut avoir une paire par NSG : le plan ne change pas ;
  I4D juge chaque ancienne règle qu'une écriture remplace (migration, second nom, NSG du sous-réseau).
- La migration écrit avant de retirer, sous le verrou, et garde une ancienne paire qu'une allow sépare
  de la nouvelle : c'est une écriture neuve, son moment et son passage en `human_only` sont BLK2-Q1.
- Le pas passe à 1 de 200 à 999, refusé et dit au-delà : un changement de convention, pour le périmètre
  par adresse et les NSG de sous-réseau à plus de 80 cartes ; la borne de Q29 tenue.
- Le garde de forme juge chaque adresse de chaque écriture, l'entrée mal formée retirée et dite ; une
  adresse devenue protégée reste dans la liste, dite par `protected_block`, jamais levée seule : ISO9
  gardée.
- Avant la mesure M1, 200 adresses au plus par paire : le plafond de BLK1.
- La machine à trois attaquants : sans liste à deux éléments, la perte par réécriture n'est jamais
  tirée.
- Deux lots, 13 et 8 mutants (10 et 6 dans la première version) : les modules touchés sont au plafond
  de 500 lignes, la PR d'un seul serait trop large pour une relecture.

## 15. Questions au mainteneur

Une à la fois, dans l'ordre. L'option recommandée vient en premier. Chaque question se lit seule.

**BLK2-Q1. Quand migrer les paires déjà posées par adresse, et sur quelles VM ?**

Ce qu'on sait : au déploiement de BLK2b, les NSG portent des paires par adresse (60 sur le NSG du banc).
Une paire par adresse posée à la main n'expire jamais (BLK1c). Chaque lecteur doit lire les deux formes
tant qu'une paire par adresse existe (§7) ; chaque forme lue en plus est un chemin de plus à tester.
Quelle que soit la réponse, la migration écrit la paire groupée avant de retirer les anciennes, sous le
verrou de la VM, et une ancienne paire qu'une allow du client sépare de la paire groupée reste en place,
dite (I4D, §5, §7). La migration ne décide aucun blocage : chaque adresse migrée l'était déjà. Mais
c'est une écriture neuve sur Azure, pas une réaffirmation, et la réaffirmation ne touche jamais une VM en
`human_only`.

1. **Une passe de migration de la watch, `human_only` compris** (recommandé). Au démarrage de la watch
   puis à chaque passe de la réaffirmation, tant qu'une VM porte une paire par adresse, la watch la
   migre sous son verrou, et le dit dans son journal et sur la carte de la VM. Coût : deux PUT par carte
   et par NSG, et deux DELETE par adresse, une fois (le NSG du banc : 120 DELETE) ; une vague
   d'écritures au déploiement, à mesurer au banc ; Glorfindel écrit sur une VM en `human_only` sans
   qu'un humain l'ait demandé, pour une forme, pas pour un blocage. La lecture des deux formes peut
   partir dans une version suivante, sauf pour les anciennes paires gardées par I4D.
2. **La même passe, hors `human_only` seulement.** Les VM en `human_only` gardent leurs paires par
   adresse jusqu'à la levée de chaque adresse, ou un geste de l'opérateur. Coût : aucune écriture sans
   humain sur ces VM ; mais leurs blocages posés à la main n'expirent jamais, donc les deux formes vivent
   tant que ces VM vivent, et chaque lecteur les lit aussi longtemps.
3. **Coexistence jusqu'à l'expiration.** Les nouvelles adresses vont dans la paire groupée, les anciennes
   restent jusqu'à leur levée. Coût : aucune écriture de plus ; les deux formes vivent pour toujours
   (les blocages posés à la main), et une carte peut tenir une adresse dans sa paire groupée et une autre
   sous son ancienne paire, à deux numéros.
4. **Une commande de l'opérateur** (`glorfindel blocks migrate`), lancée par Jonathan après le
   déploiement ; la watch n'écrit la forme groupée qu'après. Coût : un geste de plus, et tant qu'il n'est
   pas fait, BLK2b n'apporte rien.

**BLK2-Q2. La levée d'une adresse quand la paire de sa carte est retournée (`Allow`) ?**

Ce qu'on sait : une paire retournée laisse passer toutes ses adresses (§4). La réaffirmation la repose en
refus à sa prochaine passe, dans la minute (RB1), mais avec deux bornes : jamais sur une VM en
`human_only` (elle le dit seulement), et une fois seulement (au second retrait, elle ne fait plus que le
dire). Dans ces deux cas, les N adresses de la carte restent ouvertes jusqu'à ce qu'un humain agisse ;
aujourd'hui, une seule l'était. Aujourd'hui, la levée d'une adresse dont la règle est tenue par une
règle retournée rend `kept`, et l'expiration se repose 5 min, puis le double, jusqu'à 1 h (ISO26).

1. **La levée attend, `kept`, comme aujourd'hui** (recommandé). Elle se repose (ISO26) ; la carte
   d'escalade dit la paire retournée, ses adresses, et, en `human_only` ou après la première remise,
   qu'elles restent ouvertes jusqu'à un geste humain ; la réaffirmation reste seule à remettre la paire
   en refus. Coût : l'adresse due reste dans la liste de quelques minutes à une heure de plus ; en
   `human_only` ou après la première remise, les N adresses restent ouvertes jusqu'à un humain, la
   levée n'y change rien ; aucun chemin neuf n'écrit sur une règle qu'un tiers vient de changer.
2. **La levée réécrit la paire en refus, sans l'adresse.** Les autres adresses sont refermées tout de
   suite, sans attendre la réaffirmation, `human_only` compris. Coût : une écriture neuve sur une règle
   changée par un tiers, hors du chemin qui le dit aujourd'hui, et, en `human_only`, une écriture que la
   réaffirmation s'interdit ; un tiers qui retourne la règle exprès (un dépannage) se la voit reprendre
   par une levée, sans carte qui le dise d'abord.
3. **La levée déplace les autres adresses sous le second nom (I4A)** et laisse la paire retournée telle
   quelle. Coût : la paire retournée continue d'ouvrir ses adresses jusqu'à ce qu'un humain la retire ;
   deux paires par carte à lire ; et le même écart à `human_only` que l'option 2.

**BLK2-Q3. Une adresse qu'un tiers a ajoutée à notre paire groupée ?**

Ce qu'on sait : la liste écrite vient de l'état (§2) ; une adresse ajoutée par un tiers dans notre règle
n'est dans aucune entrée. Aujourd'hui, la même adresse ajoutée à une paire par adresse y reste jusqu'à la
levée de l'adresse de la paire, qui la supprime avec elle, sans rien dire.

1. **Retirée à la prochaine écriture, et dite** (recommandé). La carte d'escalade de la VM nomme
   l'adresse, dit qu'elle était dans notre règle sans être un blocage de Glorfindel, et qu'elle n'est plus
   refusée. Coût : un refus qu'un tiers voulait cesse ; mais il est dit, et sa place est dans une règle à
   lui.
2. **Gardée, et dite.** Elle est réécrite à chaque écriture, sans entrée d'état, jugée par le garde
   (§9). Coût : un blocage que rien ne lève (ni l'expiration, ni la levée, qui ne la connaissent pas) ; et
   Glorfindel réécrit une décision qui n'est pas la sienne.
3. **Adoptée** : une entrée d'état est créée pour elle, `placed_by: foreign`, jamais levée seule. Coût :
   un champ d'état de plus, et un tiers qui sait écrire notre règle décide de ce que Glorfindel tient.

**BLK2-Q4. Le périmètre du sous-réseau : une paire par adresse, ou une liste par NSG ?**

Ce qu'on sait : le périmètre est un geste de l'opérateur, rare ; une paire de périmètre peut avoir
plusieurs détenteurs, et ne tombe qu'avec tous (BLK1c) ; son écriture est notée dans
`perimeter_writes.jsonl` (L1W). Le module d'isolation compatible IaC (L8, pas construit) propose une liste
de blocage par NSG, en priorité 101, déclarée par Terraform. Chaque adresse de périmètre prend un numéro
de la plage 200–999 (§6).

1. **Une paire par adresse, comme aujourd'hui** (recommandé). BLK2b ne touche pas au périmètre, sauf la
   promotion (§8). Coût : un numéro par adresse de périmètre ; rien de neuf à prouver sur les détenteurs
   partagés. La liste par NSG reste à L8, si L8 se fait.
2. **Une liste par NSG, la nôtre** (`glorfindel-block-perimeter-<empreinte du NSG>`), toutes les
   adresses de périmètre du NSG. Coût : un numéro pour tout le NSG ; mais la levée d'une adresse réécrit
   une règle que plusieurs VM tiennent, pour plusieurs adresses chacune : BLK1c et L1W sont à refaire.
3. **La règle de L8, déclarée par le client**, Glorfindel n'en écrit que le contenu. Coût : dépend de L8,
   qui n'est pas construit ; rien avant.

**BLK2-Q5. La CLI lancée sur un second hôte, quand la paire groupée porte les adresses d'un autre ?**

Ce qu'on sait : seule la watch écrit pour la console et le bot (FS1e, FSD1), mais la CLI de l'opérateur
(`glorfindel block`, `unblock`, `reset`) garde l'appel direct, avec le principal de la watch, dans l'état
de l'hôte où elle tourne (§2). Sur un poste sans watch vivante, c'est dit, jamais refusé
(`_state_here_said`, `cli.py:443`), et il n'y a aucun verrou commun aux deux hôtes (le modèle de menace
l'assume). Aujourd'hui, le poste pose ses propres paires et n'efface jamais celles d'Imladris. Avec la
paire groupée, il écrit la liste de son état : Imladris tient [A, B] sur une carte, le poste bloque X et
écrit [X], A et B ne sont plus refusées. La réaffirmation d'Imladris les repose une fois (X effacée à
son tour), puis ne fait plus que le dire ; en `human_only`, elle ne repose rien. Le chemin de secours,
watch arrêtée, se lance sur l'hôte de la watch (`docker compose run --rm watch glorfindel …`, §2.13 de
[`file-actions-signee.md`](file-actions-signee.md)) : là, l'état lu est celui de la watch.

1. **Refuser l'écriture groupée d'un hôte sans watch vivante, quand la paire sur Azure porte une
   adresse que son état ne connaît pas** (recommandé). Avant le PUT, la CLI relit la paire (une lecture,
   jamais la source de la liste) ; une adresse inconnue de son état, et pas de watch vivante ici : le
   geste est refusé, et le refus nomme les adresses et le chemin juste (`docker exec -it eregion-watch
   glorfindel …` sur Imladris). Coût : une lecture de plus par geste de la CLI ; un refus là où
   aujourd'hui tout est dit et permis. Le chemin de secours tient : sur l'hôte de la watch arrêtée,
   l'état connaît les adresses de la paire, rien n'est refusé.
2. **Refuser tout geste d'écriture de la CLI sur un hôte sans watch vivante.** Coût : le chemin de
   secours casse (`docker compose run --rm watch glorfindel …`, watch arrêtée, n'a pas de watch
   vivante), contre CMD1, « dit, jamais refusé » : une watch arrêtée est le moment où une main est
   nécessaire.
3. **Lire la liste sur Azure et la fusionner avec l'état** avant d'écrire. Coût : la liste ne vient
   plus de l'état seul (§2) : une adresse qu'un tiers a ajoutée à notre règle se réécrit à chaque
   geste de la CLI, contre BLK2-Q3, et une adresse que l'autre hôte vient de lever revient.
4. **Laisser comme aujourd'hui, dit et pas empêché.** Coût : un geste de poste lève en silence, jusqu'à
   la passe suivante d'Imladris, les adresses que la watch tient ; en `human_only`, jusqu'à un geste
   humain.

---

_Fin de la note. Les réponses à BLK2-Q1 à Q5 s'écrivent ici, sous chaque question (« Décision de
Jonathan (date) : … »), comme dans [`configuration-console.md`](configuration-console.md)._
