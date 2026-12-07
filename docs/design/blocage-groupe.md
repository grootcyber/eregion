# Le blocage groupé par VM (BLK2a, #1822) — conception

_Note de conception, sans code, 07/12. Elle prépare BLK2b, le code : une paire de règles par VM bloquée
au lieu d'une paire par adresse, la borne 100–999 de Q29 comprise, en 0.8.2, avant BLK1 au banc
(`plan.md`, BLK2b). Ce qui est écrit « tranché ici » a une réponse d'usage : la note la prend et dit
pourquoi. Les quatre questions du §15 restent au mainteneur. Rien n'est mesuré au banc : chaque fait
d'Azure cite sa source, ou porte le mot « hypothèse »._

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
- **Q29** : tenir 200 blocages dans la plage **100–999**, ou refuser et le dire. BLK2 absorbe cette
  borne : pas de lot ISO21b à part.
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

- **L'unité est la carte, pas la VM.** La marque est celle de la carte ; la règle vise ses adresses
  privées ; le balayage des orphelines et la levée d'une VM supprimée raisonnent par carte. Une VM à une
  carte (le cas courant) a donc une paire. Une VM à deux cartes derrière le même NSG en a deux. Raison :
  garder la preuve de propriété telle qu'elle est (une marque, une carte), sans rien changer aux lecteurs
  qui en dépendent.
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
- **L'intention s'écrit avant l'écriture à Azure, dans les deux sens.** Un retrait marque déjà
  l'entrée `unblocking_at` avant d'écrire. Un ajout doit faire de même (un champ `placing_at` dans
  l'entrée de la nouvelle adresse) : sans lui, une paire réécrite avec B, puis un crash avant que l'état
  ne nomme B, et la réécriture suivante (l'ajout de C) écrit la liste de l'état, sans B. B est levée sans
  que rien ne le dise. Une adresse « en pose » compte dans la liste écrite ; une adresse « en levée » n'y
  compte plus.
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
  contre un second hôte ou un tiers ; s'il infirme, rien ne change.
- **La watch et la CLI en même temps.** Les deux prennent `_vm_lock`, `flock` compris : la seconde
  attend (`writer_wait_s`, 900 s), relit l'état sous le verrou, et écrit une liste qui tient compte de la
  première. Deux VM ne partagent jamais une paire : le verrou d'une VM suffit.

**Si on se trompe.** Une liste lue sur Azure plutôt que dans l'état : un tiers ajoute `0.0.0.0/0` à
notre règle, et Glorfindel le réécrit à chaque ajout. Une liste calculée hors du verrou : deux écrivains
lisent [A], l'un écrit [A, B], l'autre [A, C] ; B est perdue (« lost update »), sans que rien ne le dise.
Une intention non notée avant l'écriture : une adresse posée à Azure, absente de l'état, effacée par la
réécriture suivante.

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
- **Le plafond de BLK1 compte toujours des adresses.** « 200 blocages par NSG » reste 200 adresses (des
  préfixes), plus 400 règles : avec la paire groupée, le nombre de règles d'un NSG dépend du nombre de
  cartes, pas d'adresses. La borne reste utile contre la limite de préfixes par NSG (§10). Le texte de
  `CAP_PER_NSG` (« 400 règles ; Azure en tient 1000 ») est à reprendre par BLK2b.
- **Une paire partagée** reste un sujet de périmètre seulement (§8) : une paire groupée n'a qu'un
  détenteur, la carte.

**Si on se trompe.** Une levée qui supprime la paire au lieu de la réécrire lève toutes les adresses de
la VM. Une réécriture sans la dernière adresse avec une liste vide : Azure refuse peut-être une règle sans
préfixe (hypothèse), ou l'accepte avec `*` (le pire : un refus de tout), d'où la suppression. Un
balayage qui ne lit que les noms d'adresse laisse A dans la liste : la console dit « levé », Azure le
bloque encore.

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
  rien ne change à ce chemin, sauf que la liste reposée est celle de l'état (§2).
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
l'opérateur sous-estime ce qui est ouvert. Un garde jugé par paire et non par adresse : la levée de A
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
- Un numéro choisi pour la paire peut changer à une réécriture (I5R : jamais plus bas). Si la paire
  monte, chaque adresse qu'elle porte est jugée à nouveau au numéro neuf, pas seulement l'ajoutée.
  `_allows_passed_by_its_replacement` s'applique à la paire entière.

**Si on se trompe.** Un jugement par paire : une allow du client pour 198.51.100.0/24 placée avant la
paire, et l'adresse 192.0.2.10 dite contournée, ou 198.51.100.7 dite tenue alors qu'elle passe. Une
paire qui monte sans rejuger ses adresses : une adresse tenue hier passe derrière une allow aujourd'hui,
sans que rien ne le dise.

## 6. Les priorités, et la borne 100–999 de Q29

**Aujourd'hui.** `_pair_priorities(rules, in, out, start, step, taken)` (`nsg.py:221`) prend le premier
numéro libre dans `range(start, 4000, step)` ; un blocage part de 200 par pas de 10 (`blocks.py:101`, et
`:395` pour le périmètre). Une règle à nous garde son numéro s'il est plus petit, dans sa direction
(I5R) ; notre `-out` retournée en `Inbound` ne libère pas le sien (RB1). L'isolement prend le premier
numéro libre à partir de 100. Le registre (R-B07) dit : au 81e blocage d'un NSG au plus tard, le numéro
passe 1000, hors de la plage 100–999 que `docs/azure.md` promet à Glorfindel, là où vont les allow du
client.

**Avec une paire par carte (tranché ici).**

- Un numéro par carte et par NSG, plus un par adresse. Sur le NSG d'une carte, une paire de blocage en
  tout. Sur le NSG d'un sous-réseau, une paire par carte derrière lui qui a un blocage, plus une par
  adresse de périmètre.
- **Le pas passe de 10 à 1, de 200 à 999.** Par pas de 10, 80 numéros (200 à 990) : Q29 demande d'en
  tenir 200, l'arithmétique le refuse. Par pas de 1, 800 numéros, pour les paires groupées et les
  périmètres ensemble. Les allow du client restent au-delà de 999 (`docs/azure.md`) : le pas de 10 ne
  laissait de place à personne d'autre que nous.
- **Au-delà de 999 : refusé et dit, jamais écrit à 1000 ou plus.** Le résultat dit
  `priority_range_full` avec le NSG ; la carte d'escalade le dit ; aucune règle n'est écrite. C'est la
  seconde branche de Q29, et elle ne tombe qu'au 801e détenteur d'un même NSG.
- Combien de VM tiennent sur un NSG : 800 cartes bloquées derrière un même NSG de sous-réseau (moins les
  périmètres, moins ce que l'isolement prend au-dessus de 199). Le nombre d'adresses par carte ne
  compte pas ici : il est borné par §10.
- La même borne s'applique aux paires par adresse encore en place pendant la migration (§7) : chacune
  garde son numéro jusqu'à ce qu'elle parte.

**Si on se trompe.** Un pas de 10 gardé : la 81e carte d'un NSG est refusée, bien avant les 200 de Q29.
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

Le moment de la migration n'a pas de réponse d'usage : c'est la question BLK2-Q1.

**Si on se trompe.** Un lecteur qui ne lit qu'une forme : `reset --from-azure` laisse les paires
groupées, ou une levée dit « levé » sur la paire par adresse alors que l'adresse reste dans la paire
groupée. Une migration qui supprime avant d'écrire : un trou, où l'adresse passe. Une migration hors du
verrou de la VM : une expiration qui court en même temps lève une adresse que la migration réécrit.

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

**Avec une paire par carte (tranché ici).**

- **Le garde juge chaque adresse de chaque écriture**, pas seulement l'adresse ajoutée. La liste écrite
  est filtrée par `blockable_ip` adresse par adresse, au moment de l'écriture, avec la politique
  rechargée. Raison : une liste réécrite cent fois porte les adresses d'avant ; un état local édité à la
  main, ou une politique qui a changé depuis (une adresse ajoutée à `never_block`), ne doivent pas
  passer parce qu'ils étaient déjà là.
- **Une adresse refusée à la réécriture n'est pas écrite, et c'est dit** : la carte d'escalade de la VM
  nomme l'adresse, la couche qui la protège, et dit qu'elle n'est plus bloquée. Le reste de la liste
  s'écrit. Raison : refuser toute l'écriture laisserait une adresse protégée bloquer le blocage de toutes
  les autres.
- **Jamais** dans une liste écrite : `*`, `any`, `0.0.0.0/0`, `::/0`, `Internet`, `VirtualNetwork`,
  `AzureLoadBalancer` ou toute étiquette, un préfixe plus large qu'une adresse, une adresse privée de la
  VM ou de son VNet, une adresse du réseau du client. Une liste vide n'est jamais écrite (§3).
- La destination de l'entrée (les adresses privées de la carte) se calcule comme aujourd'hui
  (`_scope_to_nic`, `_ip_scoped`) : le garde porte sur la source.

**Si on se trompe.** Un garde qui ne juge que l'adresse ajoutée : un `0.0.0.0/0` glissé dans l'état
devient un refus de tout Internet pour la VM, réécrit à chaque blocage. Une liste vide écrite comme `*` :
la VM coupée de tout. Une adresse protégée gardée parce qu'elle était déjà là : `never_block` ne protège
plus.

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
`ATTACKER = "192.31.196.7"` (`fake_azure.py:1174`), essayé sur six chemins (`ATTACKER_WAYS` : entrée et
sortie, ports 22, 443, 8080, TCP et UDP). La règle de blocage de la machine appelle
`block_suspicious_ip(ATTACKER, rid, scope="vm", threat_port=port)`. Le faux Azure lit déjà plusieurs
préfixes par règle (`_side`), refuse deux règles à la même priorité dans la même direction
(`SecurityRuleConflict`) et applique la règle de nom (80 caractères, en hypothèse). Il n'applique ni
limite de règles par NSG, ni limite de préfixes, ni plage 100–4096, ni ETag.
`tests/unit/test_invariant_regressions.py` : 355 séquences figées, 144 dont le nom parle de blocage, de
périmètre ou de levée, 147 lignes qui citent `glorfindel-block-`. 37 fichiers de `tests/unit` citent ce
préfixe.

**Avec une paire par carte (tranché ici, pour BLK2b).**

- **Au moins trois attaquants** : `ATTACKERS`, trois adresses (une IPv4, une seconde IPv4, une IPv6),
  bloquées et levées dans n'importe quel ordre. Avec un seul, une liste n'a jamais deux éléments, et
  aucune propriété ne voit une adresse perdue par une réécriture.
- **Une propriété de plus, tirée du journal** : à tout moment, chaque adresse que le journal dit bloquée
  pour une VM (ni levée, ni expirée, ni refusée) est refusée sur les six chemins vers cette VM ; chaque
  adresse que le journal dit levée passe à nouveau, sauf si un autre blocage la tient. Son nom est donné
  par BLK2b, à la suite de la docstring.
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

**Tranché ici : deux lots, l'un après l'autre.** Raison : 37 fichiers de tests citent le préfixe, et les
modules touchés sont à quelques lignes du plafond de 500 (`blocks.py` 496, `unblock.py` 494,
`network.py` 499, `sweep.py` 493 ; `test_actions_split.py`, `test_file_sizes.py`) : chacun devra se
découper en chemin. Un lot seul serait une PR trop large pour une relecture.

- **BLK2b1, l'écriture groupée.** Le nom (§1) ; la liste depuis l'état, sous le verrou, l'intention
  notée avant (§2) ; la levée par réécriture, la suppression de la paire vide (§3) ; le garde sur chaque
  adresse (§9) ; le jugement d'ombre par adresse (§5) ; le pas de 1 et le refus au-delà de 999 (§6) ;
  chaque lecteur lit les deux formes (§7) ; la carte d'escalade d'une paire retournée nomme ses adresses
  (§4). La machine : trois attaquants, la propriété neuve (§11). **Mutants : 10 à réserver**, un par
  défaut le plus probable (la liste lue sur Azure, l'intention absente, la paire supprimée au lieu de
  réécrite, le garde sur l'ajoutée seule, l'ombre jugée par paire, le pas de 10, un numéro ≥ 1000 écrit,
  le balayage par les noms d'adresse seuls, l'adresse refusée écrite quand même, la liste vide écrite).
- **BLK2b2, la migration et les limites.** La migration selon BLK2-Q1 (§7) ; la réponse de BLK2-Q2 (§4),
  de BLK2-Q3 (§2) et de BLK2-Q4 (§8) ; le faux Azure réglé sur la mesure (§11), avec les chiffres de M1 à
  M5 ; le texte de `CAP_PER_NSG` et de R-B07 repris. **Mutants : 6 à réserver.**

La plage de mutants est donnée par l'Orchestre au lancement de chaque lot, jamais choisie ici.

## 14. Ce que la note tranche, en une ligne chacun

- L'unité est la carte, pas la VM : la marque et les lecteurs qui en dépendent restent tels quels.
- Le nom `glorfindel-block-vm-<vm>-<marque>` : le préfixe garde les gardes, `vm-` ne se lit jamais
  comme une adresse.
- La règle ne porte que des adresses, la description reste vide : une donnée à un seul endroit.
- La liste écrite vient de l'état, sous `_vm_lock` : la réaffirmation fait déjà ainsi.
- L'intention d'un ajout notée avant l'écriture : sinon une réécriture lève une adresse en silence.
- ETag et `If-Match` à mesurer, pas à supposer : la page n'en dit rien pour ce PUT.
- La paire vide supprimée, sans sentinelle : la sentinelle de L8 n'existe que pour Terraform.
- Le plafond de BLK1 compte toujours des adresses : c'est la limite de préfixes qui compte désormais.
- Une paire retournée nomme ses N adresses sur la carte d'escalade : l'opérateur doit savoir ce qui est
  ouvert.
- Le jugement d'ombre reste par adresse, une carte peut avoir une paire par NSG : le plan ne change pas.
- Le pas passe à 1 de 200 à 999, refusé et dit au-delà : Q29 l'impose, le pas de 10 en tient 80.
- Le garde juge chaque adresse de chaque écriture, l'adresse refusée retirée et dite : rien ne passe
  parce qu'il était déjà là.
- Avant la mesure M1, 200 adresses au plus par paire : le plafond de BLK1.
- La machine à trois attaquants : sans liste à deux éléments, la perte par réécriture n'est jamais
  tirée.
- Deux lots, 10 et 6 mutants : les modules touchés sont au plafond de 500 lignes, la PR d'un seul
  serait trop large pour une relecture.

## 15. Questions au mainteneur

Une à la fois, dans l'ordre. L'option recommandée vient en premier. Chaque question se lit seule.

**BLK2-Q1. Quand migrer les paires déjà posées par adresse ?**

Ce qu'on sait : au déploiement de BLK2b, les NSG portent des paires par adresse (60 sur le NSG du banc).
Une paire par adresse posée à la main n'expire jamais (BLK1c). Chaque lecteur doit lire les deux formes
tant qu'une paire par adresse existe (§7) ; chaque forme lue en plus est un chemin de plus à tester.

1. **À la première écriture sur la VM, sous son verrou** (recommandé). Le premier blocage, la première
   levée ou la première réaffirmation de la VM écrit la paire groupée avec toutes les adresses de l'état,
   puis supprime les paires par adresse, dans cet ordre : jamais de trou. Une VM sans écriture garde ses
   paires jusqu'à sa prochaine écriture ; la réaffirmation passe sur chaque VM bloquée en une minute,
   donc en pratique la migration se fait dans la minute qui suit le déploiement. Coût : deux PUT et deux
   DELETE par adresse, une fois ; la lecture des deux formes peut partir dans une version suivante.
2. **Coexistence jusqu'à l'expiration.** Les nouvelles adresses vont dans la paire groupée, les anciennes
   restent jusqu'à leur levée. Coût : aucune écriture de plus ; mais les blocages posés à la main
   n'expirent jamais, donc les deux formes vivent pour toujours, et chaque lecteur les lit pour toujours.
3. **Une commande de l'opérateur** (`glorfindel blocks migrate`), lancée par Jonathan après le
   déploiement ; la watch n'écrit la forme groupée qu'après. Coût : un geste de plus, et tant qu'il n'est
   pas fait, BLK2b n'apporte rien.

**BLK2-Q2. La levée d'une adresse quand la paire de sa carte est retournée (`Allow`) ?**

Ce qu'on sait : une paire retournée laisse passer toutes ses adresses (§4). La réaffirmation la repose en
refus à sa prochaine passe, dans la minute (RB1). Aujourd'hui, la levée d'une adresse dont la règle est
tenue par une règle retournée rend `kept`, et l'expiration se repose 5 min, puis le double, jusqu'à 1 h
(ISO26).

1. **La levée attend, `kept`, comme aujourd'hui** (recommandé). Elle se repose (ISO26) ; la carte
   d'escalade dit la paire retournée et ses adresses ; la réaffirmation reste seule à remettre la paire en
   refus. Coût : l'adresse due reste dans la liste quelques minutes de plus ; aucun chemin neuf
   n'écrit sur une règle qu'un tiers vient de changer.
2. **La levée réécrit la paire en refus, sans l'adresse.** Les autres adresses sont refermées tout de
   suite, sans attendre la réaffirmation. Coût : une écriture neuve sur une règle changée par un tiers, hors
   du chemin qui le dit aujourd'hui ; un tiers qui retourne la règle exprès (un dépannage) se la voit
   reprendre par une levée, sans carte qui le dise d'abord.
3. **La levée déplace les autres adresses sous le second nom (I4A)** et laisse la paire retournée telle
   quelle. Coût : la paire retournée continue d'ouvrir ses adresses jusqu'à ce qu'un humain la retire ;
   deux paires par carte à lire.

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

---

_Fin de la note. Les réponses à BLK2-Q1 à Q4 s'écrivent ici, sous chaque question (« Décision de
Jonathan (date) : … »), comme dans [`configuration-console.md`](configuration-console.md)._
