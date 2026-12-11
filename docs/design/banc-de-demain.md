# Celebrimbor, le banc de demain (CEL1, #1996) — conception

> **État :** note de conception, sans code ni Terraform, 11/12. **Rien n'est décidé** : la note propose,
> et pose onze questions à Jonathan (§12, Q-C1 à Q-C11), une à la fois. Aucun lot ne part avant ses
> réponses. Elle absorbe BPAR (le banc parallèle) et précise J4 et J3. Écrite par Fable 5.2 en
> autonomie, à relire en Opus 5.5 avant toute fusion. Une première relecture (11/12) a trouvé deux
> faits faux sur l'existant et un précédent omis : les topologies (§1.1, §8.1), l'extinction des
> jetables (§1.2, §5, Q-C10) et la cible de Stratus (§6.1, §6.4, Q-C6, Q-C11) ont été relus dans le
> code et corrigés. Une seconde relecture (11/12) a trouvé un troisième fait faux : Orodruin tient
> déjà le droit de démarrer toute VM inscrite. Le §6.2, le §6.5 et Q-C11 sont corrigés, et ce que
> l'option recommandée de Q-C11 sépare vraiment est redit.

**Lié** : [`orodruin-contract.md`](orodruin-contract.md) (les sept garanties, SEC5 : un droit par VM
inscrite) ; [`drill-banc.md`](drill-banc.md) et [`drill-rythme.md`](drill-rythme.md) (le drill, ses
trois entrées, son rythme) ; [`banc-autonome.md`](banc-autonome.md) (BNC2 : le point propre, « restore
d'abord », un créneau à la fois) ; [`stratus-cible.md`](stratus-cible.md) (une identité qui crée des
ressources, et ses garde-fous) ; [`modele-de-menace.md`](modele-de-menace.md) (les hôtes) ;
[`docs/architecture.md`](../architecture.md) (« Les trois zones ») ;
[`docs/operations.md`](../operations.md) (« Les VM jetables du banc (EPH1) ») ;
[`ROADMAP.md`](../../ROADMAP.md) (la règle de production, J3, J4).

**Règle de lecture.** Trois registres, jamais mêlés :

- **Lu** : ce qui est dans le dépôt, avec son fichier, au commit `2d9a6a7f1` (une fusion plus récente
  de `main` peut décaler les lignes). Un fait est lu dans le fichier qui le porte (le `.tf`, le
  `Makefile`, le `.py`). Quand sa seule source est une doc, un commentaire ou une fiche de lot hors
  du dépôt, la note le dit.
- **Proposé** : ce que la note avance. Rien de proposé n'existe.
- **Hypothèse (H-n)** : une affirmation sur Azure ou Terraform qui n'a pas été mesurée au banc. Elle
  est dite comme telle, numérotée, et le §11 dit comment la mesurer. Aucun lot ne s'appuie sur une
  hypothèse avant sa mesure.

Les montants sont des **ordres de grandeur**, tirés des prix écrits au dépôt (`ROADMAP.md`, « Plan
complet » : une D2as_v6 en continu, environ 71 € par mois, soit environ 0,10 € l'heure ; une D2als_v6,
environ 61 € par mois ; le banc de développement entier, 55 à 130 € par mois). La note n'emploie que
le premier. Aucun n'est une facture.

---

## 0. En bref

Le 11/11, Jonathan a posé deux classes de cibles : la **persistante** et la **JIT** (fiche du lot,
hors du dépôt : §3.1). La note en compte **trois**, parce que deux questions étaient mêlées dans le
mot « JIT » :

- **combien de temps vit la cible** (des mois, ou quelques heures) ;
- **qui la forge** (Jonathan, par un apply ; ou une machine, à la demande d'un run).

```mermaid
flowchart LR
  subgraph OP["Forgée par l'opérateur : un plan, un apply, de la main de Jonathan"]
    REF["LA RÉFÉRENCE<br/>gondolin, bree<br/>vit des mois"]
    JET["LA JETABLE DATÉE<br/>ephemeral-a, ephemeral-b (EPH1)<br/>vit environ 48 h"]
  end
  subgraph MA["Forgée par une machine : une identité qui crée des VM"]
    DEM["LA CIBLE À LA DEMANDE<br/>une par run, 5 au plus<br/>n'existe pas"]
  end
  REF --> P1["Preuves de durée<br/>points empilés, dérive,<br/>restore d'un point ancien"]
  JET --> P2["Preuves propres<br/>une VM neuve, aucun résidu"]
  DEM --> P3["Preuves propres, en parallèle"]
```

| Classe | Existe ? | Ce qu'elle prouve | Ce qu'elle ne prouve pas | Son coût de sûreté |
|---|---|---|---|---|
| La référence | oui (gondolin, bree) | la durée : une VM qui a une histoire | une mesure sans interférence des runs d'avant | aucun nouveau |
| La jetable datée | oui (EPH1, #1880) | une mesure sur une VM neuve | le restore d'un point ancien, la durée | aucune identité nouvelle ; l'oubli ; **allumée la nuit** (§5) |
| La cible à la demande | non | la même, plus vite et à plusieurs | des temps comparables à ceux d'un run seul | **une identité qui crée des VM** |

Ce que la note propose, en six phrases :

1. **« Pas de JIT en V1 » n'a pas été enfreinte par EPH1** : EPH1 a rendu la cible *jetable*, pas *à la
   demande*. Le coût de sûreté que la décision écartait (une identité qui crée des VM) reste entier
   (§3, Q-C1).
2. **Avant la 1.0, le banc n'a besoin d'aucune machine qui forge.** Il a besoin que la jetable devienne
   une classe ordinaire : inscriptible, avec un âge qui se voit, et plus tard dans son groupe (§5, Q-C2,
   Q-C3, Q-C9). Aujourd'hui elle reste allumée la nuit, hors de la règle de 23:00 : c'est à dire, et à
   décider (Q-C10).
3. **Le restore d'un point ancien demande une référence à elle**, qu'aucun autre run ne restaure, et
   une rétention qui dépasse la semaine (§4, Q-C4).
4. **Le banc parallèle se paie dans le contrat d'Orodruin** (un verrou, un plafond, des droits par VM),
   pas dans Celebrimbor. Son besoin se mesure avant de le construire (§7, Q-C5).
5. **Si une machine forge un jour**, le chemin le moins cher en sûreté est le **râtelier** : cinq cibles
   forgées d'avance par Jonathan, que la machine ne sait que démarrer, remettre à neuf et éteindre (§6,
   Q-C1, Q-C6). Où vit son identité, et qui la coupe, reste à décider (Q-C11).
6. **Le premier jumeau peut être celui du banc lui-même** : il prouve J4 et J3 sans aucun client, une
   fois écrits les gabarits qui manquent (deux formes sur huit ont leur Terraform ; §8, Q-C7).

---

## 1. Le banc tel qu'il est

### 1.1 Les pièces (lu)

| Pièce | Ce qu'elle est | Où |
|---|---|---|
| **Celebrimbor** | une configuration (`config.yaml`), lue par `locals.tf` ; une instance = un workspace Terraform (`INSTANCE=`), un groupe `rg-celebrimbor-<instance>`, et pour O0 **un autre banc** (`eregion-target=celebrimbor-<instance>`) ; toute instance porte `eregion-zone=bench` | `infra/terraform/locals.tf:14`, `:40-41` |
| **gondolin** | la cible inscrite : elle porte les exercices, la panne d'arrêt et le bruit bénin de Chaos Studio ; éteinte à 23:00 UTC (une extinction planifiée par VM, active sauf `always_on`) | `config.yaml:46`, `:80`, `:87`, `:110` ; `vm.tf:104-118` |
| **bree** | non inscrite, en continu (`always_on`) : la pré-observation ; aucun injecteur ne la vise | `config.yaml:52-55` |
| **Les topologies** | neuf clés déclarées, `enabled: false`, activées par `TOPO=` ; **trois seulement ont leur Terraform** : `multinic` et `sharednsg`, chacune dans son groupe (`rg-celebrimbor-multinic`, `rg-celebrimbor-sharednsg`), et `ephemeral`, dans `rg-celebrimbor`. Les six autres (`subnet_nsg`, `mix_nsg`, `multiip`, `vault_cross_rg`, `two_law`, `two_rsv`) ne sont que des clés : `local.topo_enabled` n'est lu que par les trois fichiers et par une sortie, et `TOPO=two_law` ne crée rien | `config.yaml:126-173` ; `locals.tf:92-96` ; `topo_multinic.tf:12`, `topo_sharednsg.tf:14`, `topo_ephemeral.tf:34` |
| **La sauvegarde** | coffre du banc, un point par jour à 02:00 UTC, **gardé 7 jours** ; elle protège les VM de base, gondolin comprise | `config.yaml:106-107`, `backup.tf:11-32` |
| **Orodruin** | l'hôte des injecteurs, état Terraform séparé ; son identité **lit le groupe du banc et n'écrit que sur chaque VM inscrite et chaque expérience** | `infra/orodruin/main.tf:362-391`, [`orodruin-contract.md`](orodruin-contract.md) |
| **Imladris (anciennement H0)** | l'hôte de Glorfindel : son identité a Reader sur le groupe du banc, posé par son Terraform, et « Eregion Glorfindel Response » sur ce même groupe, **attribué à la main, hors de l'état Terraform** (un geste de Jonathan : sa source est le README et un commentaire, aucun `.tf` ne le pose) ; jamais le restore (il est à un autre principal, l'exécuteur de restore) ; la coupure des sessions et la neutralisation avant un restore se donnent **VM par VM, par une liste explicite**, que les jetables rejoignent le temps de leur vie (`ephemeral_vms`) | Reader : `infra/glorfindel-host/main.tf:203-207` ; Response : `infra/glorfindel-host/README.md:14`, `:20-23` (et le commentaire de `main.tf:224-225`) ; les listes : `main.tf:234-235` |
| **Le drill** | une Logic App réveille Orodruin ; trois entrées décident (l'image, l'armement, l'horloge), le reste ne peut que refuser | [`drill-banc.md`](drill-banc.md), [`drill-rythme.md`](drill-rythme.md) |

### 1.2 Quatre règles que le banc de demain ne touche pas

- **La règle de production** : jamais de panne ni d'action destructive sur une charge réelle. Le
  destructif et les pannes restent sur `bench` ou `twin` (`docs/architecture.md`, « Les trois zones »).
- **Un injecteur n'agit que depuis un Orodruin armé**, et **jamais sans Glorfindel** (V1).
- **Les gestes restent à Jonathan** : un `apply`, un armement, une attaque ou une panne lancée au banc
  (`CLAUDE.md`, « Jamais seule »). Le drill en est l'exception cadrée : c'est son armement qui est le
  geste.
- **L'extinction de 23:00 UTC reste.** Elle a aujourd'hui deux exceptions, écrites au dépôt : bree
  (`always_on`, la pré-observation) et **les jetables d'EPH1**, qui portent `always-on=true`, n'ont
  aucune extinction planifiée et que `make celebrimbor-stop` épargne
  (`infra/terraform/topo_ephemeral.tf:26-27`, `:167` ; `Makefile:1364`). La note ne propose aucune
  exception de plus ; elle demande si la seconde doit durer (§5, Q-C10).

### 1.3 Cinq frottements, lus dans le dépôt

Ce sont eux que le banc de demain doit réduire. Chacun a une source.

1. **gondolin persiste, donc elle se salit.** Les gardes de BNC2 (le point propre, « restore d'abord »,
   le calme de dix minutes) n'existent que pour cela ([`banc-autonome.md`](banc-autonome.md), §3).
2. **Un run à la fois.** Le verrou des demandes est exclusif et ne s'attend jamais : « two requests side
   by side would overlap on a VM and double Orodruin's cap » (`eregion_core/exercise_runner.py:228`).
3. **Un droit par VM inscrite, posé par un apply.** Une VM inscrite après l'apply d'Orodruin n'a aucun
   droit tant que `make orodruin-lock YES=1` ne l'a pas relue : « les attributions portent l'id de la
   VM » (`infra/orodruin/main.tf:362-364`).
4. **Un point ancien a sept jours au plus** (`backup_retention_days: 7`).
5. **La jetable se monte en six étapes de la main de Jonathan** (quota, plan ciblé, apply, sauvegarde
   immédiate, liste éphémère d'Imladris, plan et apply d'Imladris), puis se démonte dans l'ordre
   inverse. Tant qu'elle vit, aucun apply non ciblé n'est permis sur le banc : il prévoirait la
   destruction de ses 18 ressources (`docs/operations.md`, « Les VM jetables du banc (EPH1) » ;
   `EPH_ALIVE_GUARD`, `Makefile:973`).

---

## 2. Trois classes de cibles

### 2.1 Les deux axes

|  | Forgée par Jonathan | Forgée par une machine |
|---|---|---|
| **Vit des mois** | la référence | sans objet : rien ne justifie une machine pour une VM qui dure |
| **Vit quelques heures** | la jetable datée | la cible à la demande |

Le vocabulaire proposé, pour ne plus mêler les deux axes :

- **jetable** dit la durée de vie : la cible est détruite après son usage ;
- **à la demande** dit qui forge : une identité de machine, sans geste de Jonathan ;
- **« JIT »** n'est plus employé pour une cible. Le mot est déjà pris dans le dépôt par l'isolation
  (« Isolation JIT par NSG de quarantaine », `docs/azure.md`, lot L4).

### 2.2 Ce que chaque classe permet d'affirmer

C'est le cœur du choix : une classe se juge à la phrase qu'elle permet d'écrire dans un rapport.

| | La référence | La jetable datée | La cible à la demande |
|---|---|---|---|
| **On peut affirmer** | « contenu et restauré sur une VM qui a des semaines d'histoire » ; « restore d'un point de J−k vérifié » (k ≤ la rétention) ; « tient dans la durée » (règles accumulées, agents montés en version) | « contenu en N secondes sur une VM neuve, que rien n'a touchée avant » | la même phrase, pour plusieurs runs joués ensemble |
| **On ne peut plus affirmer** | que les runs d'avant n'ont pas influencé la mesure ; qu'une semaine se compare à la suivante si la VM a dérivé | le restore d'un point ancien (son plus vieux point a quelques heures) ; la tenue dans la durée | que ses temps se comparent à ceux d'un run seul : la watch et le modèle servent plusieurs incidents à la fois (§7.3) |
| **Sûreté** | rien de nouveau ; une VM exposée qui dure | aucune identité nouvelle ; l'oubli (une VM payée et exposée) ; la cohabitation avec le banc (§5) ; **allumée jour et nuit**, SSH ouvert à toute source et une adresse publique (§5, Q-C10) | une identité qui crée des VM ; la frontière d'Orodruin qui bouge (§6, §7) |
| **Argent** | bree : ~71 €/mois ; gondolin : ses heures allumées | deux VM × 48 h ≈ 10 € la session, **en continu, nuits comprises** : c'est ce qu'EPH1 fait aujourd'hui ; moins si elles suivaient l'extinction (Q-C10) | cinq VM × 2 h ≈ 1 € le run ; plus le repos (§6.2) |

Une réserve vaut pour les deux classes jetables : **« aucun résidu » a deux côtés.** La VM est neuve,
mais ce que le reste du monde retient d'elle ne l'est pas forcément. Une VM recréée **sous le même
nom** reprend le même identifiant de ressource : l'état local de Glorfindel par VM
(`~/.glorfindel/isolation/<vm>.json`), sa mémoire des cycles passés et, **H-10**, les lignes du
workspace des trente derniers jours (`log_retention_days: 30`) parlent encore de la précédente.
`ephemeral-a` et `ephemeral-b` portent un nom fixe. Deux autres mémoires tiennent au nom :

- **le coffre** : au démontage, il garde 14 jours en suppression douce les éléments de sauvegarde, et
  un nouveau montage sous les mêmes noms dans ces 14 jours peut les trouver (`docs/operations.md`,
  « Les VM jetables du banc (EPH1) » ; `backup.tf:1-9` ne règle pas la suppression douce, c'est le
  défaut du fournisseur, et la durée vient de la doc) ;
- **les droits** : une attribution de rôle porte l'identifiant de la VM. **H-11** : elle ne se pose
  pas avant que la VM existe et disparaît avec elle, si bien qu'une VM recréée sous le même nom n'a
  aucun droit d'Orodruin avant un nouvel `orodruin-lock`, alors que l'état Terraform d'Orodruin, lui,
  croit encore tenir l'ancienne (§5).

Une mesure vraiment propre demande donc un nom neuf par forge, ou une requête bornée à la fenêtre de
l'exercice ; la note le laisse au lot (§13, CEL1a), mais le dit ici parce que la preuve en dépend.

---

## 3. « Pas de JIT en V1 » : ce qui a changé, ce que la décision devient

### 3.1 Ce que la décision écartait

Le 11/11, la raison posée était un coût de sûreté : une identité qui crée des VM, à borner par un groupe
à part, une Azure Policy (le SKU, le nombre) et une durée de vie tenue autrement que par un tag. La
décision écartait donc **la machine qui forge**, pas la VM qui vit peu.

**La source de ces décisions (fiche du lot, hors du dépôt).** Tout ce que la note attribue au 11/11
(les deux classes de cibles, « pas de JIT en V1 », l'identité dédiée et ses trois bornes, le banc
parallèle, « l'extinction de 23:00 reste ») vient de la fiche du lot CEL1, que tient l'Orchestre. Ni
`ROADMAP.md` ni `docs/` ne les portent : un lecteur du dépôt ne peut pas les relire. Les deux
événements du §9 viennent, eux, du plan de l'Orchestre (lot SCN1), hors du dépôt lui aussi.

### 3.2 Ce qui a changé depuis

| Fait | Ce qu'il change |
|---|---|
| **EPH1** (#1880) : deux VM jetables, forgées et détruites par Jonathan ; la fiche du lot dit qu'elles ont servi le 11/12 | la moitié « durée de vie » du JIT existe ; elle a été obtenue **sans aucune identité nouvelle** |
| **Le montage d'EPH1 coûte six étapes** et gèle les applies du banc | le prix de l'absence d'une machine est connu : c'est du temps de Jonathan, pas un risque |
| **Stratus** a ses garde-fous au dépôt (conçus le 06/11, en Terraform depuis le 16/11, #863 ; `infra/orodruin/stratus_guardrails.tf`, éteints par défaut) : régions, types de ressources et SKU de VM permis par Policy, refus d'une IP publique sur une NIC, budget et alerte, rôle fermé, identité fédérée « seulement depuis Orodruin » | une identité qui crée et détruit du calcul existe déjà au dépôt : il y a un patron, relu, dont une forge reprendrait des pièces. Mais il vit dans un **abonnement dédié**, choisi le 06/11 après qu'une relecture a refusé le groupe dans l'abonnement du banc, et son identité s'obtient **depuis Orodruin** (§6.1, §6.4) |
| **Le drill tourne par le minuteur d'Orodruin**, à un rythme armé (DRL1, DRL2) | le test sur événement a son premier événement ; il vise la référence |
| **La 1.0 se gagne par la preuve au banc** (0.9.x) | le banc porte la preuve de la 1.0 : ce n'est pas le moment d'y ajouter une identité neuve |

Ce que la note **n'a pas pu établir** : le dépôt ne porte aucune mesure du montage du 11/12 (sa durée
réelle, son coût, ce qui a accroché). Aucun chiffre de ce jour-là n'est donc employé ici.

### 3.3 Ce que la décision devient

« V1 » se lit de deux façons : la 1.0 du produit, ou la première version du banc de demain. La note ne
choisit pas. Elle constate que la décision, relue avec les deux axes du §2, se découpe en trois crans,
du plus sûr au plus ouvert :

```mermaid
flowchart LR
  A["Cran 0 — aujourd'hui<br/>Jonathan forge et détruit<br/>aucune identité nouvelle"]
  B["Cran 1 — le râtelier<br/>Jonathan forge cinq cibles<br/>une machine les démarre,<br/>les remet à neuf, les éteint"]
  C["Cran 2 — la forge<br/>une machine crée et détruit<br/>dans un groupe à part"]
  A -->|"une identité qui ne crée rien"| B
  B -->|"une identité qui crée des VM"| C
```

La décision du 11/11 interdit le cran 2 sans ambiguïté. Elle ne disait rien du cran 1, qui n'était pas
sur la table. **Q-C1** demande à Jonathan où il place la limite, et jusqu'à quand.

---

## 4. La référence : la durée, la dérive, le point ancien

### 4.1 Ce qu'elle seule peut prouver

Tout ce qui demande du temps : des points de restauration empilés, des règles de Glorfindel qui
s'accumulent sur un NSG, des agents qui montent en version, une VM qui ne ressemble plus à son image.
Une vraie VM est sale ; la référence est la seule cible du banc qui lui ressemble sur ce point.

### 4.2 La dérive : une valeur, à condition de la lire

La dérive est à la fois ce que la référence apporte et ce qui la rend difficile à comparer d'une
semaine à l'autre. **Proposé** : ne pas la combattre, la **mesurer**. Le rapport d'écart de J3 (« mêmes
contrôles de posture et de préparation » sur deux ensembles) sert tel quel à comparer la référence
d'aujourd'hui à une jetable forgée du jour, depuis la même image. Le même outil dit alors deux choses :
l'écart du jumeau à la production (son premier rôle), et l'écart de la référence à son état neuf.

### 4.3 Le restore d'un point ancien

Le cas posé par Jonathan : une charge compromise depuis des jours, qui ne se déclare que plus tard.
Les derniers points de restauration sont alors tous sales ; seul un point d'avant la compromission est
bon. Personne ne teste ce cas aujourd'hui.

```mermaid
flowchart LR
  A["J0<br/>point propre"] --> B["J1<br/>un témoin bénin, daté,<br/>est posé sur la VM"]
  B --> C["J2 … Jk<br/>un point par jour :<br/>tous portent le témoin"]
  C --> D["Jk<br/>l'incident se déclare"]
  D --> E["Restore<br/>le dernier point est sale ;<br/>seul un point ≤ J0 est propre"]
  E --> F["Vérifié : le témoin est absent<br/>de la VM restaurée"]
```

Le témoin est un fichier daté, sans aucun effet : il marque « ce point est d'après », rien de plus. La
note ne décrit ni technique ni scénario ; elle dit ce que **la forme du banc** doit permettre.

Trois choses manquent, toutes lues :

1. **La rétention.** Sept jours : k ne peut pas dépasser six. Un cas dormant de trois semaines ne se
   joue pas.
2. **Une référence qu'on laisse tranquille.** gondolin porte le drill de la semaine (non destructif) et
   les runs destructifs de BNC2, dont la garde « restore d'abord » la ramène à un point propre. Un
   restore joué entre J1 et Jk ramène gondolin soit avant le témoin (le scénario est perdu), soit
   après (rien de perdu, mais ce n'est pas garanti). Un cas qui dort plusieurs jours gèle donc les
   runs destructifs de gondolin pendant tout ce temps.
3. **Le choix du point.** `glorfindel restore` déduit aujourd'hui la date limite des signaux (`CLAUDE.md`,
   « Architecture — boucle complète »). Dans le cas dormant, le signal date de Jk, pas de J1 : le point
   choisi d'office peut être sale. Ce que Glorfindel doit faire alors est une question de produit, hors
   de cette note ; le banc doit seulement pouvoir **poser le cas**.

**Proposé** : une **seconde référence**, réservée aux runs longs, que ni le drill ni BNC2 ne visent, avec
sa propre rétention. Éteinte hors de ses événements, elle coûte un disque et ses points, soit quelques
euros par mois (**H-7**) ; **H-6** : sa sauvegarde de 02:00 se fait VM éteinte. Q-C4 pose la question, et
l'alternative (réserver gondolin pendant la fenêtre, donc y geler les runs destructifs).

Sur H-6, le dépôt porte **deux suppositions contraires**, et aucune n'est une mesure. gondolin est
éteinte à 23:00 et sa sauvegarde est planifiée à 02:00 (`vm.tf:104-118`, `backup.tf:26-32`) : le banc
suppose donc qu'une VM éteinte se sauvegarde. Les jetables d'EPH1, elles, restent allumées parce que
« la sauvegarde de 02:00 UTC doit les trouver allumées » (`topo_ephemeral.tf:26-27`). La mesure ne
demande aucun essai nouveau : les points de gondolin la donnent. Un point daté de chaque nuit, et H-6
tient ; des nuits sans point, et c'est gondolin qui n'est pas protégée comme on le croit.

---

## 5. La jetable datée, rendue ordinaire

EPH1 a été écrite pour un banc daté. Pour devenir une classe, il lui manque cinq choses.

| Ce qui manque | Lu aujourd'hui | Proposé |
|---|---|---|
| **L'inscription** | non inscrites : « aucun injecteur ne les vise » ; Glorfindel agit dessus, rien ne les attaque | un drapeau d'inscription à la forge, et un `make orodruin-lock YES=1` au montage (le geste existe, il reste à Jonathan). Une technique ajoutée ou modifiée se prouve alors sur une VM neuve, sans salir la référence (Q-C2) |
| **Un lieu à elle** | dans `rg-celebrimbor`, parce que les droits d'Imladris y vivent ; d'où l'apply ciblé, `EPH_ALIVE_GUARD`, et dix-huit ressources mêlées au banc | à terme, un groupe à part : démonter, c'est vider un groupe ; plus aucun apply du banc ne peut les détruire. Le prix : Imladris et Orodruin doivent recevoir leurs droits sur ce second groupe, et le contrat d'Orodruin change. Pas avant la 1.0 (Q-C3) |
| **Un âge qui se voit** | un tag `ttl=destroy-after-test`, que rien ne lit ; la destruction tient à la mémoire de Jonathan | une lecture, pas un destructeur : « jetables vivantes depuis N heures », dite là où Jonathan regarde déjà (Q-C9) |
| **La nuit** | `always-on=true`, aucune extinction planifiée (les deux autres topologies écrites en ont une : `topo_multinic.tf:162`, `topo_sharednsg.tf:130`), et `make celebrimbor-stop` les épargne. La raison écrite : « la sauvegarde de 02:00 UTC doit les trouver allumées » (`topo_ephemeral.tf:26-27`, `:167`). Une jetable passe donc ses nuits allumée, avec une règle `allow-ssh` ouverte à toute source et une adresse publique (`:99-109`, `:135-143`) | la raison écrite est l'hypothèse H-6, que les points de gondolin mesurent sans essai (§4.3). Si elle tombe, la jetable suit l'extinction de 23:00 comme gondolin ; si elle tient, l'exception reste, bornée et dite. À Jonathan de choisir (Q-C10) |
| **Ce qu'EPH1 n'a pas** | ni flow log sur leur VNet, ni disque de données (LUN 10) | les ajouter en option de la topologie, pour qu'une jetable puisse porter ce que gondolin porte |

Sur la nuit, ce que l'inscription change. Une jetable inscrite (Q-C2) reste une VM du banc exposée la
nuit, mais aucun injecteur ne tourne alors : Orodruin, lui, s'éteint à 23:00
(`infra/orodruin/drill_autostart.tf:104-108`). Ce que la note ne sait pas : si le banc daté du 11/12
avait besoin de ses nuits pour autre chose que la sauvegarde (un exercice long, une probation). Le
dépôt ne le dit pas.

Sur le lieu, trois faits qui pèsent dans Q-C3.

1. **Un second groupe du même banc existe déjà.** `rg-celebrimbor-multinic` et
   `rg-celebrimbor-sharednsg` sont créés par l'instance par défaut et portent ses tags, donc
   `eregion-target=celebrimbor` (`topo_multinic.tf:13-21`, `topo_sharednsg.tf:16-24`, `locals.tf:40`).
   Pour O0, ce sont deux groupes du banc, pas un autre banc ; sa garde admet `rg-celebrimbor-*`
   (`eregion_core/inscription.py:98`). Un « autre banc », c'est une autre **instance**
   (`eregion-target=celebrimbor-<instance>`).
2. **Orodruin ne les lit pas.** Il ne connaît qu'un groupe, celui de `var.bench_resource_group` : ses
   VM inscrites sont cherchées là et nulle part ailleurs (`infra/orodruin/main.tf:56-58`, `:369-373`),
   et son contrat tient pour un manque toute attribution de son identité dans un autre groupe
   (`orodruin-contract.md:57-60` ; `eregion_core/orodruin.py:319-326`, `identity_outside_bench`). Une VM
   de `multinic` porte donc les tags de l'inscription, et aucun injecteur d'Orodruin n'a de droit sur
   elle.
3. **Imladris non plus** : ses listes de VM sont lues par leur nom dans le seul groupe du banc
   (`infra/glorfindel-host/main.tf:238-242`).

Un groupe à part pour les jetables n'est donc à inventer ni dans Celebrimbor ni dans O0 : le précédent
est là. Ce qui manque est côté hôtes : Orodruin et Imladris doivent apprendre un second groupe, et le
contrat d'Orodruin change. C'est le vrai coût du groupe à part.

Sur le démontage, enfin. L'état Terraform d'Orodruin porte une attribution par VM inscrite, indexée par
son nom (`infra/orodruin/main.tf:386-391`). Une jetable inscrite puis détruite y reste jusqu'au
prochain `make orodruin-lock YES=1` : le démontage gagne lui aussi une étape, comme le montage (Q-C2).

---

## 6. À la demande : la machine qui forge

Cette section ne vaut que si Q-C1 ouvre un cran. Elle existe pour que la décision se prenne en
connaissant le prix.

### 6.1 Sous quelle identité, et le précédent de Stratus

**Jamais sous l'identité d'Orodruin.** Son contrat tient en une phrase : l'identité lit le groupe et
n'écrit que sur chaque VM inscrite ; « une écriture sur le groupe entier = manque », et l'hôte devient
passif. Donner à cette identité le droit de créer du calcul, c'est réunir les deux pouvoirs que le
banc sépare. La machine qui forge est une **identité dédiée**.

Le dépôt a déjà une identité dédiée qui crée et détruit du calcul : celle de Stratus. Trois faits,
lus, qu'une forge ne peut pas ignorer :

1. **Elle ne s'obtient que depuis Orodruin.** Son credential fédéré a pour sujet l'identité managée
   d'Orodruin : le bac à sable échange le jeton de l'hôte contre le sien
   (`infra/orodruin/stratus_guardrails.tf:320-342`). « Dédiée » n'a donc pas voulu dire « hors
   d'Orodruin » : l'identité est distincte, l'hôte est le même.
2. **Son rôle fermé écrit et détruit** des VM, des cartes réseau, des adresses publiques, des
   réseaux, des hôtes Bastion et des groupes de ressources ; il **détruit des disques sans pouvoir en
   écrire** (`disks/delete` et `disks/read`, aucun `disks/write` : `:228`, `:255`) et lance Run Command
   sur ses VM (`:231`). Aucune action sur les rôles, à la portée de l'abonnement dédié seul
   (`:218-276`). Le contrat d'Orodruin la range hors de ses sept garanties :
   « Deux frontières voisines ne sont pas tenues par ces garanties » (`orodruin-contract.md:44-47`).
3. **L'arrêt d'urgence d'Orodruin ne la coupe pas de lui-même.** Il révoque les attributions de
   l'identité d'Orodruin. Une identité tierce n'est coupée que si l'opérateur donne son identifiant à
   `kill.py` (`--stratus-oid`, `--stratus-subscription`), et la cible `make orodruin-kill` ne le passe
   pas (`Makefile:2528-2530`).

« Une identité dédiée » ne dit donc ni sur quel hôte elle vit, ni qui la coupe. Le §6.5 donne les
candidats, et Q-C11 pose la question.

### 6.2 Le râtelier (cran 1)

Jonathan forge cinq cibles d'avance, par un apply, comme il forge EPH1. Elles dorment, éteintes. La
machine reçoit trois droits sur ces cinq VM, et rien d'autre : démarrer, remettre à neuf, éteindre.

Des trois, **« démarrer » n'est pas un droit nouveau au banc** (lu). Le rôle `injector_vm` d'Orodruin
porte `virtualMachines/start/action` et `runCommand/action`, et il est attribué à chaque VM inscrite
(`infra/orodruin/main.tf:333-336`, `:386-391`). L'exécuteur s'en sert déjà : il rallume une cible
arrêtée avant d'y lancer son script (`annatar/executors/azure_vm.py:50-57`). Les cinq VM du râtelier
sont inscrites, et `orodruin-lock` les relit à la forge (une attribution porte l'identifiant de sa
VM, `main.tf:360-364`) : Orodruin peut donc les démarrer, que la machine le fasse ou non. Ce que le
râtelier ajoute au banc, ce sont **deux gestes** : remettre à neuf et éteindre. Orodruin n'a ni l'un
ni l'autre, et la machine peut laisser « démarrer » à l'hôte qui l'a déjà ; la conception du
râtelier (CEL1h) le dira. **Proposé**, à peser par elle : si les cinq VM reçoivent l'extinction
planifiée des VM de base (`infra/terraform/vm.tf:104-118`), une horloge les éteint chaque soir sans
aucune identité, et le seul geste vraiment neuf est la remise à neuf.

```mermaid
flowchart TB
  J["Jonathan<br/>un apply, une fois"] -->|"forge 5 cibles,<br/>les inscrit, relit Orodruin"| R["LE RÂTELIER<br/>5 VM éteintes, identifiants stables"]
  M["La machine<br/>identité dédiée<br/>(son hôte : Q-C11)"] -->|"démarre · remet à neuf · éteint<br/>aucun droit de créer"| R
  O["Orodruin<br/>un droit par VM inscrite (inchangé) :<br/>démarrer, Run Command"] -->|"démarre déjà, injecte,<br/>run par run"| R
  I["Imladris<br/>listes de VM explicites (inchangées)"] -->|"défend"| R
```

Ce que le râtelier tient **par construction**, sans Policy :

- **« 5 au plus »** : il y en a cinq, et la machine ne sait pas en créer.
- **Le SKU** : celui de l'apply.
- **La frontière d'Orodruin** : les identifiants sont stables, donc un seul `orodruin-lock` à la forge,
  et les listes d'Imladris écrites une fois. Le frottement n° 3 du §1.3 disparaît.

Ce qu'il ne tient pas, ou pas encore :

- **« Aucun résidu »** repose sur la remise à neuf. **H-5** : remettre à neuf une VM à disque managé la
  ramène à son image, garde son identifiant, et son agent de télémétrie revient seul. C'est la mesure
  qui décide du râtelier ; sans elle, il ne vaut rien.
- **Ce qui entoure la VM n'est pas remis à neuf** : son NSG garde les règles que Glorfindel y a écrites,
  et les noms fixes gardent leur histoire (la réserve du §2.2).
- **Le repos se paie** : cinq disques éteints, de l'ordre de 5 à 10 € par mois (**H-7**).

### 6.3 La forge (cran 2)

Une identité qui crée et détruit des VM, dans un lieu à elle. C'est ce que Jonathan a décrit le 11/11.
Ses trois bornes, et ce que la note sait de chacune :

| Borne posée le 11/11 | Ce qu'on sait | Par quoi la tenir (proposé, à mesurer) |
|---|---|---|
| **Le SKU, par Azure Policy** | le patron existe : Stratus l'emploie à la portée d'un abonnement (`stratus_allowed_vm_skus`) | la même politique intégrée, à la portée du lieu de la forge |
| **5 au plus** | **H-1** : Azure Policy juge une ressource à la fois et ne compte pas. « 5 au plus » ne s'écrit donc pas comme une politique de nombre | trois moyens, aucun mesuré : cinq NIC forgées d'avance et aucun droit d'en créer (**H-2**, le nombre tenu par les droits) ; une liste fermée de cinq noms refusée au-delà par Policy (**H-2**, mais les noms fixes gardent leur histoire) ; le quota de cœurs d'un abonnement dédié (**H-3**) |
| **Une durée de vie tenue autrement que par un tag** | un tag se réécrit par quiconque écrit la ressource ; `ttl=destroy-after-test` ne retient rien aujourd'hui | **l'horloge et le lieu** : une seconde identité, qui ne sait que supprimer, vide le lieu à heure fixe (« rien ne passe la nuit ici »), sans lire ni tag ni état. Variante : l'âge lu dans la date de création que tient Azure (**H-4**) |

Ce que la forge coûte de plus que le râtelier :

- **Les droits d'Orodruin sur des VM qui n'existent pas encore.** SEC5 les donne par identifiant de VM.
  Avec un nom neuf par forge, l'identifiant n'est pas connu d'avance. Avec une liste fermée de noms, il
  l'est (§2.2), mais **H-11** : l'attribution ne se pose pas avant la VM et disparaît avec elle. Dans
  les deux cas, le droit est à poser après chaque forge. Trois issues, toutes un changement de
  contrat : un droit d'Orodruin sur le lieu entier (ce que le contrat appelle aujourd'hui un manque) ;
  une forge qui pose elle-même l'attribution (un droit d'écrire des rôles, le plus dangereux de tous,
  même borné) ; un `orodruin-lock` par forge (donc un geste de Jonathan, et plus rien n'est « à la
  demande »).
- **Les listes d'Imladris**, écrites VM par VM, deviennent elles aussi un droit sur un lieu.
- **Ce qu'une cible prend au banc.** Une jetable d'aujourd'hui lit le groupe, la règle de collecte, le
  coffre et sa politique du banc, s'associe à la règle de collecte, reçoit un rôle sur elle et entre
  dans le coffre (`topo_ephemeral.tf:43-65`, `:204-229`). C'est Jonathan qui écrit tout cela, par son
  apply. Une forge qui fait de même écrit **dans le banc**, et l'une de ces écritures est une
  attribution de rôle (§6.4).
- **Le vol de l'identité** donne du calcul à nos frais, dans les bornes ci-dessus. Le budget ne le
  retient pas : pour Stratus, il est écrit que l'alerte n'est « qu'une notification », évaluée avec
  plusieurs heures de retard, et que la Policy « en est le vrai plafond » (`stratus-cible.md`, « La
  décision »). D'où la Policy d'abord, et l'identité qui vide le lieu, distincte de celle qui crée.

### 6.4 Où vit le lieu à part

Jonathan a dit « un groupe à part ». Stratus, lui, a reçu un **abonnement** dédié, et pas par défaut.
Le 06/11, la première conception de sa cible était « le groupe dans l'abonnement du banc partagé », et
une relecture `blocking` l'a refusée. La raison écrite : « sous l'identité d'Orodruin, créer/détruire
un groupe dans l'abonnement partagé demandait des droits qui atteignaient tout le banc, et un "droit
de tag étroit" ne bornait rien ». La décision qui l'a remplacée : un abonnement de test dédié, « où
rien d'autre ne vit » (`stratus-cible.md`, « La décision »).

Une forge n'est pas Stratus. Ce qui diffère, point par point :

| | Stratus (06/11) | Une forge |
|---|---|---|
| **Le groupe** | créé et détruit par l'identité elle-même : un droit à la portée de l'abonnement (`resourceGroups/write` et `delete`, `stratus_guardrails.tf:218-276`) | posé d'avance par un apply de Jonathan : les droits de la forge peuvent s'arrêter au groupe, sans droit d'en créer un (**H-8**, **H-9**). La première moitié de la raison du 06/11 ne vaut plus telle quelle. La seconde (le « droit de tag étroit ») se pèse à part : l'inscription lit le tag du groupe **et** celui de la VM (`eregion_core/inscription.py:208-223`). Le groupe porte le sien, posé par Jonathan ; une VM forgée reçoit le sien à sa création, dans ce groupe, sans droit de tag à part (**H-13**). La forge inscrit donc elle-même ce qu'elle crée, mais rien hors de son groupe |
| **Ce que la ressource créée prend ailleurs** | rien : l'abonnement est vide, et son journal part à sens unique vers le workspace du banc (`:142-152`) | la télémétrie et la sauvegarde, que les jetables prennent aujourd'hui **dans le banc** (§6.3). Si la forge les y prend, elle écrit hors de son groupe, attribution de rôle comprise : la raison du 06/11 revient sous une autre forme. **H-12** : tout cela peut être posé d'avance dans le groupe |
| **Les garde-fous** | Policy, budget et rôle fermé, écrits à la portée d'un abonnement (`:84-135`, `:175`) | à la portée d'un groupe, **rien n'est écrit au dépôt** : la Policy et le budget d'un groupe sont à concevoir et à mesurer |
| **Qui doit y agir** | personne d'autre : la watch voit sans aucun droit, « Imladris n'a rien sur l'abonnement dédié » (`:9-11`) | Glorfindel doit **y répondre** (isoler, bloquer, restaurer) et Orodruin y injecter : c'est ce que le banc prouve. Dans un abonnement dédié, ce sont des droits d'écriture d'Imladris et d'Orodruin hors de leur abonnement, que Stratus n'a jamais demandés |

Les deux lieux se comparent alors ainsi :

| | Un groupe à part, dans l'abonnement du banc | Un abonnement dédié |
|---|---|---|
| **Le précédent** | le choix refusé pour Stratus, pour une identité qui créait son groupe. La forge ne le crée pas ; elle retombe dans le même défaut si elle écrit dans le banc (**H-12**) | le choix retenu pour Stratus. Mais le sien est celui « où rien d'autre ne vit » : y loger la forge défait cette phrase, et un abonnement à elle est un troisième abonnement |
| **Le périmètre du banc** | tenu côté O0 : `rg-celebrimbor-*` est dans sa garde (`SANDBOX_RG_PATTERNS`, `eregion_core/inscription.py:98`). La doc dit la même chose de la watch (« son abonnement, les groupes `rg-celebrimbor*` », `docs/architecture.md`, « Les trois zones » ; la note n'a pas relu ce code). Orodruin et Imladris ne lisent qu'un groupe (§5) | **à rouvrir** : le périmètre d'O0 ne nomme qu'un abonnement (`Scope.for_bench`, `inscription.py:94`, `:124-130`, vérifié à `:149-162`), la watch aussi selon la même doc. Un précédent **de conception** nuance ce coût : `stratus-cible.md` (« La garde — zone `bench` réservée », « La fenêtre ») prévoit déjà un second `Scope`, disjoint, borné à l'abonnement dédié, qui laisse `Scope.for_bench()` inchangé, et une fenêtre d'exercice qui nomme un abonnement, que la watch tient de sa propre configuration. Ce n'est pas du code, tel que la note l'a lu : le chemin de Stratus garde un groupe par ses tags, avec le `Scope` du banc (`annatar/runner/engine.py:803-813`, `inscription.py:264`), et une fenêtre ne compare que des identifiants exacts (`eregion_core/exercise.py:795-802`). Y loger une forge, ce serait donc poser un périmètre à côté du premier plutôt que rouvrir celui d'O0 ; il reste deux gardes de sûreté à écrire, en plus des droits d'Imladris et du contrat d'Orodruin |
| **Ce qu'un vol atteint** | le groupe, et ce que la forge écrit dans le banc si H-12 ne tient pas. Le reste du banc est dans le même abonnement : une erreur de portée l'atteint | rien du banc, sauf ce qu'on a donné exprès |
| **Le nombre** | par les droits ou les noms (**H-2**) ; le quota est partagé avec le banc, donc une forge qui déborde prend des cœurs à gondolin | par le quota de l'abonnement (**H-3**), le mur le plus net |
| **L'argent** | une Policy et un budget à la portée du groupe, à écrire | une Policy et un budget d'abonnement, déjà écrits pour Stratus |
| **L'arrêt d'urgence** | révoquer, puis vider le groupe | révoquer, puis vider l'abonnement |

Q-C6 pose le choix ; il ne se pose que si Q-C1 ouvre le cran 2.

### 6.5 Où vit l'identité, et qui la coupe

Le râtelier comme la forge demandent une machine : quelque chose qui tient l'identité dédiée et s'en
sert. Quatre candidats, dont deux ont un précédent au dépôt.

| Candidat | Précédent, lu | Ce que cela donne | Qui la coupe |
|---|---|---|---|
| **Une Logic App à identité propre** | le démarrage planifié du drill : une identité qui n'a qu'une action (démarrer une VM), sur une seule VM, celle d'Orodruin, créée désactivée, activée par l'armement (`infra/orodruin/drill_autostart.tf:72-101`) | une machine sans système ni bibliothèque, qui ne sait faire que ses gestes. Elle garde hors de l'hôte des bibliothèques d'attaque, même par un échange de jeton, trois gestes : remettre à neuf et éteindre une cible (le râtelier), en créer une (la forge). **Pas « démarrer »** : Orodruin tient déjà ce droit sur chaque VM inscrite (`infra/orodruin/main.tf:333-336`). Pour le râtelier, deux actions nouvelles sur cinq VM ; pour la forge, un déploiement entier, donc bien plus | l'opérateur : l'arrêt d'urgence désactive déjà la Logic App du drill, juste après la révocation (`Makefile:2524-2530`, `kill.py`) |
| **Orodruin, par une identité fédérée** | Stratus : on ne devient Stratus que depuis le bac à sable d'Orodruin (`stratus_guardrails.tf:320-342`) | un run obtient ses cibles sans rien attendre d'ailleurs. Mais l'hôte qui attaque peut devenir celui qui remet à neuf et éteint (le râtelier) ou celui qui crée (la forge) : les pouvoirs ne sont séparés que par l'identité. Le dépôt l'a accepté pour Stratus, dans un abonnement où rien d'autre ne vit | l'opérateur, en donnant l'identifiant de l'identité à `kill.py` ; la cible make ne le passe pas aujourd'hui |
| **Imladris** | aucun : son identité a Reader et Response sur le banc | à écarter : l'hôte qui défend préparerait ses propres cibles, et la preuve ne serait plus indépendante | sans objet |
| **Le poste de Jonathan** | EPH1 | ce n'est plus une machine : c'est le cran 0 | sans objet |

**Un fait borne ce tableau (lu).** Orodruin tient déjà, sur chaque VM inscrite,
`virtualMachines/start/action` et `runCommand/action` : c'est son rôle `injector_vm`, attribué VM par
VM (`infra/orodruin/main.tf:333-336`, `:386-391`). Le Terraform du drill le rappelle en commentaire :
« son droit `start` sur une cible est déjà au contrat » (`drill_autostart.tf:26-27`). Aucun des quatre
candidats ne retire donc « démarrer » à l'hôte des bibliothèques d'attaque. Ce qu'un hôte séparé garde
hors de lui se ramène à trois gestes : **remettre à neuf** et **éteindre** pour le râtelier, **créer**
(et détruire) pour la forge.

Ce que cela pèse n'est pas le même aux deux crans :

- **pour le râtelier, la séparation est mince** : deux gestes, sur cinq cibles qu'Orodruin démarre
  déjà et où il exécute déjà des commandes ;
- **pour la forge, elle est entière** : créer du calcul est le pouvoir que la décision du 11/11
  voulait borner.

Le même fait pose une question que la note ne tranche pas : pourquoi une identité de plus pour le
râtelier, plutôt que deux actions de plus à Orodruin ? Deux choses lues s'y opposent aujourd'hui. Son
contrat tient pour un manque toute action d'un rôle hors de sa liste fermée : sur une VM, `start`,
`runCommand` et ses lectures (`eregion_core/orodruin.py:68-71`, `:95-102`). Et `injector_vm` va à
chaque VM inscrite, gondolin comprise, que la remise à neuf ramènerait à son image si H-5 tient : la
référence y perdrait son histoire. Les donner aux seules VM du râtelier resterait un changement de
contrat. La conception du râtelier (CEL1h) part de là.

Ce que la note ne sait pas : ce qui déclenche une Logic App à la demande d'un run (celle du drill n'a
qu'une horloge) ; si un rôle peut se limiter à remettre à neuf et à éteindre (le rôle d'une seule
action du drill est lui-même noté comme une hypothèse à mesurer, `drill_autostart.tf:72-76`).

**Proposé**, quel que soit l'hôte : l'arrêt d'urgence coupe cette identité dans le même geste, sans
identifiant à retrouver. Sinon, « révoquer, puis tout arrêter » laisse vivante la seule identité du
banc qui sait créer.

---

## 7. Le banc parallèle (BPAR)

L'idée de Jonathan : des cibles par run, cinq au plus, plusieurs fils à la fois dans Orodruin, des
rapports et des cartes par run.

### 7.1 À quoi il sert vraiment

L'indicateur « âge de la dernière preuve » veut chaque technique prouvée depuis moins de trente jours.
Le drill en rejoue une partie, non destructive, à son rythme ; le reste du catalogue vieillit. Le rejouer en entier
chaque mois coûte, en série, K runs de T minutes l'un derrière l'autre, dans la journée (l'extinction
de 23:00 reste). À cinq fils, cinq fois moins. **Le parallèle sert à tenir les trente jours quand le
catalogue grandit** ; il ne sert à rien d'autre que la série ne fasse déjà.

K et T ne sont pas dans cette note : ils se lisent dans les rapports des runs. **Proposé** : les lire
avant de construire quoi que ce soit (Q-C5). Si K × T tient dans une journée, BPAR attend.

### 7.2 Ce qu'il change dans Orodruin

Rien de BPAR ne se joue dans Celebrimbor seul. Quatre pièces d'Orodruin sont écrites pour un run à la
fois :

```mermaid
flowchart TB
  subgraph AUJ["Aujourd'hui"]
    L1["un verrou pour l'hôte<br/>jamais attendu"] --> R1["un run"] --> C1["un plafond déclaré à l'armement,<br/>compté par demande :<br/>20 injections et 2 h au plus"]
  end
  subgraph DEM["Proposé"]
    L2["un verrou par cible :<br/>un run tient ses cibles,<br/>une cible n'a qu'un run"] --> R2["run A · run B · … (5 au plus)"]
    R2 --> C2["un plafond pour l'hôte,<br/>partagé par tous les fils"]
  end
  AUJ -.->|"un changement de contrat,<br/>donc une conception à part"| DEM
```

| Pièce | Lu | Ce que le parallèle demande |
|---|---|---|
| **Le verrou** | exclusif, pour l'hôte entier, jamais attendu : c'est R-10, « un run à la fois » (`exercise_runner.py:227-230` ; `orodruin-contract.md`, « Un run à la fois ») | un verrou par cible : deux runs ne partagent jamais une VM. C'est la moitié de la raison écrite du verrou (« overlap on a VM ») |
| **Le plafond** | une autre garantie que le verrou : **déclaré à l'armement** (`EREGION_MAX_INJECTIONS`, `EREGION_MAX_RUN_S`), il ne peut pas dépasser `CEILING_INJECTIONS = 20` ni `CEILING_RUN_S`, soit 2 h (`orodruin.py:146-149`, `read_cap`), et une demande le compte pour tous ses fils (`exercise_runner.py:491-493`). `MAX_TARGETS = 16` n'en fait pas partie : c'est ce qu'une fenêtre d'exercice peut nommer (`exercise.py:107-110`) | un compte **partagé** : cinq fils ne font pas cinq plafonds. C'est l'autre moitié de la raison du verrou (« double Orodruin's cap ») |
| **Les droits** | par VM inscrite, posés à l'apply | inchangés avec le râtelier ; un changement de contrat avec la forge (§6.3) |
| **L'arrêt d'urgence** | révoquer l'identité d'Orodruin, puis tout arrêter | le même, pour tous les fils ; il doit aussi couper la machine du râtelier ou de la forge, ce qu'il ne fait pas de lui-même pour une identité tierce (§6.1, Q-C11) |

Le journal d'audit (une ligne avant chaque appel) et les fenêtres d'exercice (une par run) sont déjà
par run ; la note suppose, sans l'avoir vérifié ligne à ligne, qu'ils tiennent à plusieurs fils. La
conception de BPAR le vérifiera.

**Un lien que cette conception doit tenir : X1.** « L'attaque pendant une panne » (`ROADMAP.md`, X1,
en 1.x) demande l'inverse du verrou par cible : une technique et une panne **sur la même VM, en même
temps**. La règle d'aujourd'hui l'interdit en toutes lettres : « une panne et une technique ne se
chevauchent jamais sur une VM » (`docs/design/console.md`, « Les trois phases » ;
`orodruin-contract.md` le reprend). Un verrou qui dit « une cible n'a qu'un run » ferme X1 ; un verrou
qui laisse deux fils d'un même run sur une cible l'ouvre. BPAR-a dit donc ce qu'il laisse à X1, ou les
deux se conçoivent ensemble.

### 7.3 Ce qu'il change dans la preuve

Cinq runs ensemble, c'est cinq incidents ensemble pour **une** watch et **un** budget de modèle. Les
temps mesurés sont ceux de Glorfindel sous charge, pas ceux d'un incident seul. Ce n'est pas un défaut
(un vrai parc a plusieurs incidents à la fois), mais c'est **une autre mesure**. **Proposé** : un run
parallèle porte dans son rapport le nombre de fils joués avec lui, et ses temps n'entrent pas dans
l'indicateur « temps pour contenir » sans cette mention.

### 7.4 Rapports et cartes par run

Les rapports sont déjà par run (`runs/annatar/<run_id>.json`, `runs/gothmog/<run_id>.json`,
`eregion_core/runs_layout.py`). Les cartes de la console sont par VM. Si une cible n'a qu'un run (le
verrou par cible), une carte par VM est une carte par run. Reste, pour la session Console : que
devient la carte d'une cible détruite, et comment Dagorlad montre cinq runs à la fois. La note ne
dessine pas la console.

---

## 8. Le jumeau (J4) et le rapport d'écart (J3)

### 8.1 Ce que « représentatif » veut dire

Jonathan : un client répliquera un **sous-ensemble représentatif** de sa production, par classes de VM,
tiré de la découverte. **Proposé** : une classe est une **forme** qui change ce que Glorfindel fait ou
peut prouver : le nombre de cartes réseau, la place du NSG (carte, sous-réseau, les deux, partagé), le
nombre d'adresses, la sauvegarde et la place de son coffre, le ou les workspaces. Ce ne sont pas les
niveaux de PRI1 ([`classification.md`](classification.md)), qui règlent un coût et un ordre de file ;
pour ne pas mêler les deux, la note dit **gabarit**.

Ces gabarits ont déjà leurs noms : ce sont les topologies déclarées de Celebrimbor (`multinic`,
`subnet_nsg`, `mix_nsg`, `multiip`, `vault_cross_rg`, `two_law`, `two_rsv`, `sharednsg`). **Deux
seulement sont écrites** (`topo_multinic.tf`, `topo_sharednsg.tf`). Les six autres ne sont que des
clés de `config.yaml`, sans Terraform : les activer ne crée rien (§1.1). Un jumeau ne peut donc
compter aujourd'hui que deux formes, plus celle de la VM de base. Écrire les formes qui manquent est
du Terraform, relu puis appliqué par Jonathan, forme par forme : c'est l'essentiel du coût de J4, et
la note le compte dans son lot (§13).

```mermaid
flowchart LR
  D["La découverte<br/>(l'inventaire de Glorfindel)"] --> K["Les gabarits présents<br/>et leur part du parc"]
  K --> M["Un membre par gabarit :<br/>une topologie de Celebrimbor<br/>(2 écrites sur 8)"]
  M --> T["LE JUMEAU<br/>une instance à part, jetable"]
  K --> E["LE RAPPORT D'ÉCART (J3)<br/>gabarits couverts, part du parc,<br/>contrôles de posture des deux côtés"]
  T --> E
```

« Un jumeau sans code d'infrastructure » (le « Fini quand » de J4) devient alors précis : la
découverte ne produit pas de Terraform, elle produit **une liste de gabarits à allumer**. Et la
représentativité devient un nombre : la part des VM du parc dont le gabarit a un membre dans le jumeau.
Ce nombre ouvre le rapport d'écart.

Ce que le jumeau ne réplique pas, et que le rapport dit : les données, les charges, l'échelle, le code
d'infrastructure du client. Un gabarit que Celebrimbor n'a pas est un **écart nommé**, pas une
topologie inventée à la volée. Aujourd'hui, six des huit formes déclarées seraient des écarts nommés.

Sur la zone. Toute instance de Celebrimbor porte `eregion-zone=bench` (`locals.tf:41`). La zone `twin`
est codée dans O0 (`eregion_core/inscription.py:87`), mais aucun Terraform du dépôt ne la pose. Le
jumeau du banc reste donc en `bench` ; le jumeau d'un parc réel doit porter `twin`, la zone qui exige le rapport d'écart
(`docs/architecture.md`, « Les trois zones »). Poser la zone est un changement que J4 porte.

### 8.2 Par où commencer

J4 passe avant J3 (décision de Jonathan du 21/10, lue dans les fiches des deux lots, hors du dépôt ;
`ROADMAP.md` ne donne pas cet ordre), et aucun parc réel n'est branché. **Proposé** : le premier jumeau
est **celui du banc**. La découverte lit `rg-celebrimbor`, J4 en compose le jumeau dans une instance à
part, J3 mesure l'écart entre les deux. Tout se prouve sans client, et la règle « rien d'un
environnement de client dans le dépôt public » n'est jamais approchée. Quand un parc réel vient, la
liste de gabarits qu'il produit reste hors du dépôt, comme la liste éphémère d'Imladris aujourd'hui
(Q-C7).

Ce que ce premier jumeau prouve, et pas plus : **la chaîne** (la découverte, la liste, le jumeau, le
rapport d'écart), sur les formes écrites. Le banc seul ne montre qu'une forme, la VM de base, tant
qu'aucune topologie n'est montée à côté. Il ne prouve pas la couverture des huit formes.

Un jumeau est une cible **jetable** : il se forge pour une preuve et se détruit. Tant que Q-C1 garde
le cran 0, c'est Jonathan qui le forge.

---

## 9. Le test sur événement

Le banc ne tourne pas en continu ; il répond à trois événements.

| Événement | Ce qui existe | La classe qui le sert | Ce qui manque |
|---|---|---|---|
| **Le drill de la semaine** | DRL1, DRL2 : le minuteur d'Orodruin, un rythme armé, une occurrence par jour au plus | la référence : la même VM, semaine après semaine, c'est ce qui rend les semaines comparables | rien |
| **Après chaque release déployée** | le CD d'Imladris déploie ; rien ne lie un drill à une release | la référence | savoir si la release qui tourne a été drillée (Q-C8) |
| **Après chaque technique ajoutée ou modifiée** | SCN1 (au plan de l'Orchestre, hors du dépôt) : une technique ne passe `implemented` que si le catalogue cite le run qui l'a prouvée | la jetable inscrite : une VM neuve, et la référence n'est pas salie | la jetable inscriptible (Q-C2) |

Sur le deuxième événement, une prudence. Le drill tient à un principe : **trois entrées décident,
le reste ne peut que refuser**. Un déclencheur « après une release » serait une quatrième entrée qui
décide. **Proposé** : ne rien déclencher, **mesurer**. La question « la release qui tourne a-t-elle été
drillée, et depuis quand » se lit dans ce qui existe déjà (la date du déploiement, la date du dernier
drill). Un « non » se voit ; Jonathan arme un jour de plus s'il le veut. Le rythme armé reste la seule
chose qui fait jouer.

Cette proposition **modifie ce que Jonathan a posé**, elle ne l'applique pas. Le 11/11, l'événement
était dit ainsi : « un drill après chaque release déployée » (le plan de l'Orchestre, lot SCN1, hors
du dépôt ; il porte aussi « un run au banc pour toute technique ajoutée ou modifiée »). Une mesure ne
joue pas ce drill : elle dit qu'il manque. Q-C8 le dit, et garde le déclencheur en option.

L'extinction de 23:00 UTC borne les runs : Orodruin s'éteint chaque soir
(`infra/orodruin/drill_autostart.tf:104-108`), et un événement qui arrive le soir se joue le
lendemain. Elle ne borne pas les jetables, qui restent allumées (§5, Q-C10).

---

## 10. Ce que chaque choix coûte

| Choix | Sûreté | Argent (ordre de grandeur) | Preuve gagnée | Preuve perdue ou à nuancer |
|---|---|---|---|---|
| **La jetable inscrite** (§5) | un `orodruin-lock` de plus au montage, un autre au démontage ; une VM neuve attaquée, dans la zone `bench` ; allumée la nuit tant que Q-C10 ne change rien | ≈ 10 € la session de 48 h à deux VM, en continu | une technique prouvée sur une VM neuve | aucune |
| **La jetable suit l'extinction** (§5, Q-C10) | plus de jetable exposée la nuit ; la règle de 23:00 n'a plus que bree pour exception | moins que les 10 € de la session | aucune ; H-6 est lue au passage, pour gondolin aussi | un point par nuit seulement si H-6 tient ; un exercice qui a besoin de la nuit ne se joue plus sur une jetable |
| **Un groupe à part pour les jetables** (§5) | Imladris et Orodruin reçoivent des droits sur un second groupe, et le contrat d'Orodruin change ; en échange, plus aucun apply du banc ne peut détruire une jetable | nul | un démontage qui se vérifie : le groupe est vide | aucune |
| **Une seconde référence** (§4.3) | une VM de plus, exposée comme les autres quand elle est allumée | quelques euros par mois éteinte (**H-7**) ; ~71 €/mois si elle restait allumée | le restore d'un point ancien, pour la première fois | aucune ; gondolin garde son rôle |
| **Une rétention plus longue** (§4.3) | aucune | quelques euros par mois et par VM (**H-7**) | « restore d'un point de J−k », k jusqu'à la rétention | aucune |
| **Le râtelier** (§6.2) | une identité de machine qui ne crée rien, dont l'hôte et la coupure sont à décider (Q-C11) ; deux gestes nouveaux au banc (remettre à neuf, éteindre), « démarrer » étant déjà à Orodruin ; cinq cibles inscrites en permanence | 5 à 10 € par mois au repos (**H-7**), ≈ 1 € le run | le parallèle, sans toucher aux droits d'Orodruin | « aucun résidu » vaut ce que vaut la remise à neuf (**H-5**) |
| **La forge** (§6.3) | **une identité qui crée des VM** ; le contrat d'Orodruin change (droits sur un lieu) ; une seconde identité qui vide ; des écritures dans le banc si H-12 ne tient pas | ≈ 1 € le run, rien au repos ; une dérive que la Policy borne, pas le budget (une notification) | des VM vraiment neuves, des noms neufs | aucune, mais le contrat SEC5 perd son « un droit par VM » sur ce lieu |
| **Le parallèle dans Orodruin** (§7) | le verrou (R-10) et le plafond sont réécrits : deux garanties du contrat ; X1 à tenir en vue | le modèle sert plusieurs incidents à la fois | le catalogue reprouvé en une journée | les temps ne se comparent plus à ceux d'un run seul |
| **Le jumeau du banc** (§8.2) | aucune : tout reste dans le périmètre du banc | les topologies allumées le temps de la preuve ; avant cela, le Terraform de six formes à écrire | la chaîne de J4 et de J3 prouvée sans client, sur les formes écrites | il ne dit rien d'un vrai parc, ni de la couverture des huit formes |
| **Mesurer « release drillée »** (§9) | aucune : une lecture | nul | l'âge de la preuve, par release | aucune |

---

## 11. Les hypothèses, et comment les mesurer

Aucune n'a été mesurée. Chacune se mesure au banc, de la main de Jonathan, et seulement si la réponse
à sa question la rend utile. Une exception : H-6 se lit dans des points de restauration déjà pris.

| N° | L'hypothèse | Sert à | La mesure |
|---|---|---|---|
| H-1 | Azure Policy juge une ressource à la fois et ne sait pas refuser « la sixième VM » | §6.3 | la lecture de la doc de Policy, puis un essai dans un groupe vide |
| H-2 | Le nombre de VM se borne par les droits (cinq NIC forgées d'avance, aucun droit d'en créer) ou par une liste fermée de noms refusée par Policy | §6.3 | l'essai : la sixième création échoue, et par quel refus |
| H-3 | Le quota de cœurs d'un abonnement dédié se tient à dix (cinq D2) et borne le nombre | §6.4 | la lecture du quota d'un abonnement neuf, et une demande de baisse |
| H-4 | La date de création d'une VM, tenue par Azure, se lit et ne se réécrit pas par celui qui a créé la VM | §6.3 | la lire sur une VM du banc ; tenter de l'écrire |
| H-5 | Remettre à neuf une VM à disque managé la ramène à son image, garde son identifiant, et l'agent de télémétrie revient seul ; en combien de temps | §6.2 | une jetable, un témoin posé, la remise à neuf, le témoin absent, le battement revenu |
| H-6 | Le coffre sauvegarde à 02:00 une VM éteinte. Le dépôt suppose oui pour gondolin (éteinte à 23:00, sauvegardée à 02:00) et non pour les jetables (`topo_ephemeral.tf:26-27`) | §4.3, §5, Q-C10 | sans essai : les points de gondolin, un par nuit où elle était éteinte, ou des nuits sans point |
| H-7 | Un disque de 32 Go au repos coûte de l'ordre de 1 à 2 € par mois ; trente jours de points sur une VM du banc, quelques euros par mois | §4.3, §6.2 | la facture du banc, filtrée par ressource |
| H-8 | Un droit donné sur un groupe vaut aussitôt pour une VM créée ensuite dans ce groupe | §6.3, §6.4 | créer une VM, lire les droits effectifs |
| H-9 | Un rôle peut permettre de créer une VM sans permettre de créer une carte réseau ni une IP publique | §6.3, §6.4 | l'essai, avec le rôle fermé |
| H-10 | Une VM recréée sous le même nom reprend, dans le workspace, les lignes de la précédente | §2.2 | détruire et recréer une jetable, lire son battement des 30 derniers jours |
| H-11 | Une attribution de rôle à la portée d'une VM ne se pose pas avant que la VM existe, et disparaît avec elle : une VM recréée sous le même nom n'hérite d'aucun droit | §2.2, §5, §6.3 | détruire et recréer une jetable inscrite sans relancer `orodruin-lock` ; lire les attributions à sa portée, et ce que dit le plan d'Orodruin |
| H-12 | Une cible forgée reçoit sa télémétrie et sa sauvegarde sans que la forge écrive hors de son groupe (règle de collecte, coffre et identité de VM posés d'avance par Jonathan dans le groupe) | §6.4, Q-C6 | forger une VM avec un rôle borné au groupe ; son battement arrive, un point se prend, et le journal d'activité ne montre aucune écriture ailleurs |
| H-13 | Une VM créée avec ses tags les reçoit par le seul droit d'écrire la VM, sans droit de tag à part (`Microsoft.Resources/tags/write`) ; ce droit ne laisse taguer aucune ressource hors du groupe | §6.4, Q-C6 | forger une VM taguée avec le rôle borné au groupe, sans droit de tag ; lire ses tags ; tenter de taguer une ressource d'un autre groupe |

Une mesure n'est pas une hypothèse d'Azure, mais manque tout autant : **combien d'incidents à la fois
la watch tient sans changer ses temps** (§7.3). Elle se fait au premier run parallèle, pas avant.

---

## 12. Les questions à Jonathan

Une à la fois, dans cet ordre : Q-C1 décide de la portée de presque tout le reste. Deux questions
ajoutées après la première relecture gardent leur numéro mais se posent plus tôt : Q-C10 avec Q-C2 ;
Q-C11 avec Q-C6 si celle-ci se pose (Q-C1, option 3), sinon juste après Q-C1 (option 2). Pour
chacune, la première option est celle que la note recommande ; aucune n'est tranchée ici.

### Q-C1 — « Pas de JIT en V1 » : où passe la limite, et jusqu'à quand ?

**Ce qu'on sait.** La décision du 11/11 écartait une identité qui crée des VM. EPH1 a rendu la cible
jetable sans créer cette identité (§3). « V1 » se lit de deux façons. La 1.0 se prouve au banc.

**Options :**

1. **La décision tient, précisée : aucune machine ne forge avant la 1.0 ; la jetable de la main de
   Jonathan est une classe ordinaire.** Partent les lots de la jetable (§5), de la seconde référence et
   du jumeau du banc. Le râtelier, la forge et la construction de BPAR attendent la 1.0, et aucune
   mesure d'Azure n'est faite pour eux (H-1 à H-5, H-8, H-9, H-12, H-13). Le relevé K × T de Q-C5, qui
   ne lit que des rapports, peut partir quand même.
2. **La limite passe au cran 1 : le râtelier est permis.** S'ajoutent la mesure H-5 et, si elle tient,
   le râtelier. Une identité de machine apparaît au banc, qui ne crée rien ; son hôte est à décider
   (Q-C11).
3. **La décision est levée : la forge se conçoit maintenant.** S'ajoutent une conception à part (le
   contrat d'Orodruin, Q-C6, Q-C11), les mesures H-1 à H-4, H-8, H-9, H-12, H-13 (et H-11, si une
   jetable inscrite ne l'a pas déjà lue). Une identité qui crée des VM apparaît avant la 1.0.

### Q-C2 — Une jetable peut-elle être inscrite, donc attaquée ?

**Ce qu'on sait.** Celles d'EPH1 ne le sont pas : Glorfindel y agit, rien ne les vise. Inscrire une VM,
c'est un tag, puis `make orodruin-lock YES=1` (le geste reste à Jonathan). La zone `bench` y permet le
destructif. L'état Terraform d'Orodruin garde l'attribution d'une VM détruite jusqu'au `orodruin-lock`
suivant (§5). Une jetable est aujourd'hui allumée la nuit (Q-C10).

**Options :**

1. **Oui, par un drapeau à la forge et un `orodruin-lock` au montage.** Une technique ajoutée ou
   modifiée se prouve sur une VM neuve ; SCN1 cite ce run. Le montage gagne une étape, et le démontage
   aussi : un second `orodruin-lock`, après la destruction.
2. **Non : les jetables restent à Glorfindel seul.** Toute technique se prouve sur gondolin, avec les
   gardes de BNC2. Rien ne change dans Orodruin.

### Q-C3 — Où vivent les jetables ?

**Ce qu'on sait.** Aujourd'hui dans `rg-celebrimbor`, parce que les droits d'Imladris y sont. D'où
l'apply ciblé et `EPH_ALIVE_GUARD`. Un second groupe du même banc existe déjà pour deux topologies
(`rg-celebrimbor-multinic`, `rg-celebrimbor-sharednsg`, tagués `eregion-target=celebrimbor`), et la
garde d'O0 l'admet. Mais ni Orodruin ni Imladris ne lisent un autre groupe que celui du banc, et le
contrat d'Orodruin tient pour un manque un droit de son identité hors de ce groupe (§5). Le coût d'un
groupe à part est donc tout entier côté hôtes. Tant que les jetables ne sont pas inscrites, seul
Imladris est concerné ; Orodruin ne l'est que le jour où Q-C2 les inscrit.

**Options :**

1. **Dans `rg-celebrimbor` jusqu'à la 1.0 ; un groupe à part ensuite, conçu avec le contrat
   d'Orodruin.** Aucun droit nouveau d'ici la 1.0 : une jetable inscrite reçoit son droit comme
   gondolin, par `orodruin-lock`. L'apply ciblé et le garde restent la règle. Le groupe à part devient
   une conception d'après la 1.0.
2. **Dans un groupe à part, dès qu'une jetable est inscrite.** Le jour où Q-C2 les inscrit, elles
   partent dans leur groupe, et Orodruin apprend à lire un second groupe : une note de contrat avant
   la 1.0.
3. **Dans un groupe à part, tout de suite.** Le démontage devient « vider un groupe » dès le prochain
   banc daté ; les droits d'Imladris sur un second groupe sont à écrire d'abord (Reader et Response
   sur ce groupe, ses listes de VM lues là).

### Q-C4 — Le restore d'un point ancien : sur quelle référence, avec quelle rétention ?

**Ce qu'on sait.** La rétention est de sept jours. gondolin est restaurée par les runs destructifs de
BNC2 (« restore d'abord ») ; le drill, non destructif, ne la restaure pas, mais y laisse ses traces.
Les deux gênent un cas qui doit dormir plusieurs jours (§4.3). Les montants sont une hypothèse (H-7).
Qu'une VM éteinte se sauvegarde en est une autre (H-6), que les points de gondolin mesurent.

**Options :**

1. **Une seconde référence, réservée aux runs longs, avec une rétention de trente jours pour elle
   seule.** Le cas dormant se joue jusqu'à trois ou quatre semaines, sans toucher au drill. Une VM de
   plus au banc, éteinte hors de ses événements si H-6 tient ; sinon allumée chaque nuit pour sa
   sauvegarde, et son coût se rapproche de celui de bree.
2. **gondolin, pendant une fenêtre réservée.** Aucune VM nouvelle. Aucun run destructif sur gondolin
   pendant la fenêtre (le drill, non destructif, continue, et ses traces se mêlent au cas) ; k reste
   sous sept jours si la rétention ne change pas.
3. **Pas maintenant.** Le cas reste non testé ; la note garde la trace du manque, et la 1.0 le dit.

### Q-C5 — Le banc parallèle : le construire, ou d'abord en mesurer le besoin ?

**Ce qu'on sait.** Il réécrit le verrou et le plafond d'Orodruin (§7.2) et change ce que les temps
mesurent (§7.3). Son seul gain est de tenir les trente jours quand le catalogue grandit ; K et T ne
sont pas relevés.

**Options :**

1. **Mesurer d'abord : K runs de T minutes, face à une journée de banc.** Un relevé, sans code. Si la
   série tient, BPAR attend ; sinon, sa conception part avec un chiffre.
2. **Concevoir BPAR maintenant.** Une note de contrat pour Orodruin (verrou par cible, plafond
   partagé), puis ses lots. Suppose que Q-C1 a ouvert au moins le cran 1.
3. **Y renoncer.** Le catalogue se reprouve en série, sur plusieurs jours s'il le faut.

### Q-C6 — Si une machine forge : un groupe à part, ou un abonnement dédié ?

*Ne se pose que si Q-C1 choisit l'option 3.*

**Ce qu'on sait.** Jonathan a dit « un groupe à part ». Pour Stratus, le 06/11, ce choix (le groupe dans
l'abonnement du banc) a été refusé en relecture et remplacé par un abonnement dédié « où rien d'autre
ne vit ». La raison écrite du refus a deux moitiés (`stratus-cible.md`, « La décision ») : sous
l'identité d'Orodruin, créer et détruire un groupe dans l'abonnement partagé demandait des droits qui
atteignaient tout le banc ; et « un "droit de tag étroit" ne bornait rien ».

Une forge diffère de Stratus sur quatre points (§6.4) :

- **son groupe est posé d'avance par Jonathan**, donc ses droits peuvent s'y arrêter. La première
  moitié du refus tombe. La seconde est bornée, pas effacée : le groupe porte le tag d'inscription de
  Jonathan, et une VM forgée reçoit le sien à sa création, dans ce groupe (H-13). La forge inscrit
  donc elle-même ce qu'elle crée, et rien hors de son groupe ;
- **ses cibles prennent aujourd'hui leur télémétrie et leur sauvegarde dans le banc** : si la forge
  les y prend, elle écrit hors de son groupe (H-12) ;
- **ses garde-fous ne sont pas écrits** : ceux de Stratus le sont à la portée d'un abonnement, aucun
  à la portée d'un groupe ;
- **ses cibles doivent être défendues par Glorfindel et visées par Orodruin**, ce que Stratus n'a
  jamais demandé. Dans un groupe, deux frontières bougent (les droits d'Imladris et le contrat
  d'Orodruin, sur un second groupe). Dans un abonnement dédié, quatre : les mêmes, plus les périmètres
  d'O0 et de la watch, qui ne nomment qu'un abonnement. Pour ces deux-là, `stratus-cible.md` a déjà
  conçu la pièce (un second `Scope`, disjoint, borné à l'abonnement dédié ; une fenêtre d'exercice
  par abonnement), mais la note ne l'a pas trouvée dans le code (§6.4) : le coût est d'écrire ce qui
  est conçu, pas de rouvrir la garde d'O0.

Ce qu'on ne sait pas : si une cible forgée peut avoir sa télémétrie et sa sauvegarde sans que la forge
écrive dans le banc (H-12) ; si des droits bornés à un groupe suffisent à créer une VM (H-8, H-9) et à
la taguer (H-13).

**Options :**

1. **Un groupe à part, posé d'avance par Jonathan, à une condition : la forge n'écrit rien hors de
   lui.** C'est le choix refusé pour Stratus. La note le garde en premier parce que la première moitié
   de la raison du refus (créer son groupe) n'y est plus, que la seconde (le tag) s'arrête au groupe,
   et que les périmètres d'O0 et de la watch ne bougent pas. La condition se mesure avant tout lot
   (H-8, H-9, H-12, H-13). Si la mesure montre que la forge doit écrire dans le banc, cette option
   tombe et la réponse devient la seconde. Le nombre se tient par les droits (H-2) ; la Policy et le
   budget d'un groupe sont à écrire.
2. **Un abonnement dédié, comme Stratus.** Le quota fait le mur, les garde-fous de Stratus se
   reprennent, un vol n'atteint rien du banc. O0 et la watch apprennent un second abonnement (la pièce
   est conçue dans `stratus-cible.md`, pas écrite), Imladris et Orodruin y reçoivent des droits
   d'écriture. Et c'est soit l'abonnement de Stratus, qui cesse d'être celui où rien d'autre ne vit,
   soit un troisième.

### Q-C7 — Le premier jumeau : celui du banc ?

**Ce qu'on sait.** J4 passe avant J3 (décision du 21/10, lue dans les fiches des lots, hors du dépôt).
Aucun parc réel n'est branché. Sur les huit formes déclarées, deux ont leur Terraform (`multinic`,
`sharednsg`) ; les six autres sont à écrire, et c'est du Terraform que Jonathan applique. Toute
instance porte la zone `bench` ; rien ne pose `twin` (§8.1).

**Options :**

1. **Oui, avec les formes écrites : J4 compose le jumeau du banc depuis sa découverte, J3 mesure
   l'écart entre les deux.** Les deux lots prouvent leur chaîne sans client ; le format de la liste de
   gabarits est figé avant le premier parc. Les six formes qui manquent s'écrivent ensuite, une à une,
   quand un parc en a besoin ; d'ici là, le rapport les nomme comme des écarts.
2. **Oui, mais les six formes d'abord.** J4 couvre les huit formes avant son premier jumeau. Six
   topologies à écrire, à monter et à détruire : le lot grossit d'autant, et aucun parc ne dit encore
   lesquelles servent.
3. **Attendre un parc réel.** J4 et J3 restent en 0.x, sans travail d'ici là.

### Q-C8 — Après une release : un déclencheur, ou une mesure ?

**Ce qu'on sait.** Le 11/11, Jonathan a posé « un drill après chaque release déployée » (le plan de
l'Orchestre, lot SCN1, hors du dépôt). Rien ne lie aujourd'hui un drill à une release. Le drill n'a
que trois entrées qui décident. Le rythme armé peut aller jusqu'à une occurrence par jour (DRL2).

**Options :**

1. **Une mesure : « la release qui tourne a été drillée, depuis quand ».** Aucune entrée nouvelle. Un
   « non » se voit ; Jonathan arme un jour de plus s'il le veut. **Cette réponse modifie la décision
   du 11/11** : le drill d'après release n'est plus joué d'office, il est dit manquant jusqu'au
   prochain jour armé.
2. **Un déclencheur : le déploiement demande une occurrence.** C'est la décision du 11/11 à la lettre.
   Une quatrième entrée qui décide, à concevoir dans le contrat du drill.
3. **Rien : le rythme de la semaine suffit.** Une release attend au plus le prochain jour armé, sans
   que rien ne le dise. La décision du 11/11 est abandonnée.

### Q-C9 — Qui tient la durée de vie d'une jetable forgée par Jonathan ?

**Ce qu'on sait.** Un tag que rien ne lit, et le démontage du dimanche, de mémoire. Une jetable
oubliée coûte environ 5 € par jour à deux VM, et garde une adresse publique ouverte, jour et nuit :
elle ne s'éteint pas à 23:00 (Q-C10).

**Options :**

1. **Une alarme, pas un destructeur : l'âge des jetables se lit et se dit.** Une lecture, aucun droit
   nouveau. La destruction reste un geste de Jonathan.
2. **Une identité qui vide à heure fixe.** Plus d'oubli possible. Un droit de supprimer apparaît, qui
   n'a de sens que dans un groupe à part (Q-C3).
3. **Rien de plus qu'aujourd'hui.**

### Q-C10 — Une jetable suit-elle l'extinction de 23:00 ?

*À poser avec Q-C2 : une jetable inscrite rend la réponse plus pressante.*

**Ce qu'on sait.** Jonathan a dit le 11/11 : « L'extinction de 23:00 reste. » Les jetables d'EPH1 y
échappent : `always-on=true`, aucune extinction planifiée, et `make celebrimbor-stop` les épargne.
La raison écrite est une supposition : « la sauvegarde de 02:00 UTC doit les trouver allumées » (H-6).
Le banc suppose l'inverse pour gondolin, éteinte à 23:00 et sauvegardée à 02:00 ; ses points disent
qui a raison, sans essai. Une jetable allumée la nuit, c'est une règle SSH ouverte à toute source et
une adresse publique ; aucun injecteur ne tourne alors, Orodruin étant éteint.

Ce qu'on ne sait pas : si un banc daté a besoin de ses nuits pour autre chose que la sauvegarde.

**Options :**

1. **Elle suit l'extinction, si les points de gondolin montrent qu'une VM éteinte se sauvegarde.**
   D'abord la lecture de H-6. Si elle tient, la jetable reçoit l'extinction planifiée des autres VM et
   perd `always-on` ; Jonathan la rallume le matin. La règle de 23:00 n'a plus que bree pour
   exception. Si H-6 tombe, c'est l'option 2 qui s'applique, et gondolin a un défaut de sauvegarde à
   traiter à part.
2. **Elle reste allumée, et l'exception est dite.** Rien ne change dans le Terraform. La règle devient
   « rien ne passe la nuit, sauf bree et les jetables d'un banc daté », écrite là où la règle est
   écrite ; l'âge des jetables (Q-C9) compte aussi leurs nuits.
3. **Au choix à chaque montage.** Un réglage de la topologie, éteint la nuit par défaut ; un banc daté
   qui a besoin de ses nuits le dit au montage. Un réglage de plus à tenir.

### Q-C11 — Si une machine apparaît : sur quel hôte vit son identité, et qui la coupe ?

*Ne se pose que si Q-C1 choisit l'option 2 ou 3. À poser avec Q-C6 si celle-ci se pose (Q-C1,
option 3) ; sinon juste après Q-C1.*

**Ce qu'on sait.** Le dépôt a deux précédents (§6.5). Stratus : une identité distincte, obtenue depuis
le bac à sable d'Orodruin ; l'arrêt d'urgence ne la coupe que si l'opérateur donne son identifiant.
Le drill : une Logic App à identité propre, une action sur une VM (celle d'Orodruin), que l'arrêt
d'urgence désactive déjà.

Orodruin tient déjà, sur chaque VM inscrite, le droit de la démarrer et d'y lancer Run Command
(`infra/orodruin/main.tf:333-336`, `:386-391`). Aucune réponse ne lui retire donc « démarrer ». Ce
qu'une machine hors d'Orodruin garde loin de l'hôte des bibliothèques d'attaque se ramène à trois
gestes : **remettre à neuf** et **éteindre** pour le râtelier, **créer** pour la forge.

La note garde l'option 1 en premier, pour deux raisons qui ne doivent rien à « démarrer » :

- **la coupure** : l'arrêt d'urgence désactive déjà la Logic App du drill dans son geste, et la cible
  make lui en passe l'identifiant (`--drill-autostart`, `Makefile:2528-2530`, `kill.py:555`, `:594`).
  Pour l'identité fédérée de Stratus, il sait révoquer (`--stratus-oid`, `kill.py:557`, `:592`), mais
  la cible make ne passe pas l'identifiant : l'opérateur le donne. Couper une machine nouvelle reste
  à câbler dans les deux cas ; le patron de la Logic App est celui qui tient déjà d'un bout à l'autre ;
- **la forge** : créer du calcul est le pouvoir que la décision du 11/11 voulait borner. Hors
  d'Orodruin, l'hôte qui attaque ne l'a jamais à sa portée.

**Cette recommandation pèse moins pour le râtelier seul.** La séparation n'y porte plus que sur deux
gestes, sur cinq cibles qu'Orodruin démarre déjà et où il exécute déjà des commandes. Si
Q-C1 s'arrête au cran 1, l'écart entre les options 1 et 2 est mince, et les deux inconnues de
l'option 1 pèsent autant que lui : l'option 3 se défend alors aussi bien.

Ce qu'on ne sait pas : ce qui déclencherait une Logic App à la demande d'un run ; si ses droits peuvent
se limiter aux gestes du râtelier.

**Options :**

1. **Hors d'Orodruin : une Logic App à identité propre, que l'arrêt d'urgence coupe dans le même
   geste.** L'hôte qui exécute les bibliothèques d'attaque ne peut jamais, même par un échange de
   jeton, remettre à neuf, éteindre ni créer une cible. Il garde le droit de démarrer une VM
   inscrite, qu'il a déjà. Un déclencheur est à concevoir, des droits à mesurer ; pour une forge,
   c'est un déploiement entier qu'on lui confie.
2. **Sur Orodruin, par une identité fédérée et un bac à sable (le patron de Stratus).** Les pièces
   existent et ont été relues ; un run obtient ses cibles lui-même. L'hôte qui attaque peut devenir
   celui qui remet à neuf et éteint (le râtelier : deux gestes de plus, sur des VM qu'il démarre et
   commande déjà) ou celui qui crée (la forge) : la séparation ne tient qu'à l'identité. L'arrêt
   d'urgence doit apprendre à la couper sans identifiant donné à la main.
3. **Ne pas choisir ici : la conception du râtelier ou de la forge compare les deux, mesures en
   main.** Rien n'est fixé ; cette conception porte la décision, relue comme un changement de contrat.

---

## 13. Les lots qui en découlent

Les noms sont provisoires : l'Orchestre donne les identifiants et les plages. Aucun lot ne part avant la
réponse dont il dépend.

| Lot (provisoire) | Ce qu'il fait | Dépend de | Sessions | Avec Jonathan |
|---|---|---|---|---|
| **CEL1a** — la jetable ordinaire | l'inscription en option, le flow log et le disque de données en option, un nom neuf par forge (§2.2) ; l'`orodruin-lock` du montage et celui du démontage ; H-11 lue au premier démontage | Q-C2 | Infra | le montage, le démontage, `orodruin-lock` |
| **CEL1b** — l'âge des jetables | la lecture « vivantes depuis N heures », dite là où Jonathan regarde | Q-C9 | Infra, Console | non |
| **CEL1c** — les jetables dans leur groupe (conception) | le groupe à part ; les droits d'Imladris ; Orodruin lit un second groupe : une note de contrat d'abord | Q-C3, CEL1a | Infra, Orodruin | non (les applies viendront avec ses lots) |
| **CEL1d** — la seconde référence | une VM réservée aux runs longs, sa rétention ; H-7 mesurée (H-6 : CEL1j) | Q-C4 | Infra | l'apply, les mesures |
| **CEL1e** — poser le cas du point ancien | ce que le banc doit offrir pour le jouer (le témoin, la fenêtre) ; ce que Glorfindel fait du point reste un lot de produit | CEL1d | Tests, Glorfindel | le run |
| **CEL1f** — le relevé K × T | les durées lues dans les rapports des runs, face à une journée de banc | Q-C5 | Orchestre | non |
| **CEL1g** — les mesures du râtelier | H-5, H-10 ; H-11, si CEL1a ne l'a pas lue | Q-C1 (cran 1) | Infra | les mesures |
| **CEL1h** — le râtelier | cinq cibles forgées d'avance, l'identité qui remet à neuf et éteint, en partant de ce qu'Orodruin tient déjà sur une VM inscrite (démarrer, Run Command : §6.2, §6.5) ; son hôte, et l'arrêt d'urgence qui la coupe | CEL1g, Q-C11 | Infra, Orodruin | les applies |
| **CEL1i** — la forge (conception) | une note à part : le lieu, l'hôte, les bornes, le contrat d'Orodruin ; H-1 à H-4, H-8, H-9, H-12, H-13 | Q-C1 (cran 2), Q-C6, Q-C11 | Infra, Orodruin | les mesures |
| **CEL1j** — la nuit des jetables | H-6 lue sur les points de gondolin ; puis, selon Q-C10, l'extinction planifiée des jetables ou l'exception écrite | Q-C10 | Infra | la lecture des points, l'apply |
| **BPAR-a** — le parallèle dans Orodruin (conception) | le verrou par cible, le plafond partagé, l'arrêt d'urgence à plusieurs fils ; ce qu'il laisse à X1 | Q-C5 (par CEL1f, sauf si Q-C5 choisit de concevoir tout de suite) ; CEL1h ou CEL1i | Orodruin, Gothmog | non |
| **BPAR-b** — rapports et cartes par run | le nombre de fils dans le rapport ; la carte d'une cible détruite ; Dagorlad à plusieurs runs | BPAR-a | Console | non |
| **J4** — le jumeau du banc | les gabarits lus dans la découverte, la liste à allumer, le jumeau dans une instance à part ; la zone `twin` à poser ; le Terraform des six formes qui manquent, forme par forme, quand Q-C7 le demande | Q-C7 | Infra, Glorfindel | les applies |
| **J3** — le rapport d'écart | les mêmes contrôles des deux côtés ; la part du parc couverte ; sert aussi à lire la dérive (§4.2) | J4 | Glorfindel, Infra | la lecture |
| **SCN1** — la porte des scénarios | déjà au plan de l'Orchestre (hors du dépôt), avec les tests sur événement du 11/11 ; la jetable inscrite lui donne sa cible | CEL1a | Annatar, Tests | le run |
| **DRL-r** — « release drillée » | la mesure du §9. Elle modifie la décision du 11/11 que SCN1 porte (« un drill après chaque release déployée ») : les deux lots s'accordent sur la réponse à Q-C8 | Q-C8 | Orodruin, Console | non |

```mermaid
flowchart LR
  QC1{{"Q-C1"}} --> G["CEL1g mesures"] --> H["CEL1h râtelier"]
  QC1 --> I["CEL1i forge (conception)"]
  QC6{{"Q-C6"}} --> I
  QC11{{"Q-C11"}} --> H
  QC11 --> I
  QC10{{"Q-C10"}} --> N["CEL1j nuit des jetables"]
  QC2{{"Q-C2"}} --> A["CEL1a jetable ordinaire"]
  A --> S["SCN1"]
  QC3{{"Q-C3"}} --> C["CEL1c groupe à part"]
  A --> C
  QC9{{"Q-C9"}} --> B["CEL1b âge"]
  QC4{{"Q-C4"}} --> D["CEL1d seconde référence"] --> E["CEL1e point ancien"]
  QC5{{"Q-C5"}} --> F["CEL1f relevé K × T"] --> PA["BPAR-a (conception)"] --> PB["BPAR-b"]
  QC5 -.->|"concevoir tout de suite"| PA
  H --> PA
  I --> PA
  QC7{{"Q-C7"}} --> J4["J4 jumeau du banc"] --> J3["J3 rapport d'écart"]
  QC8{{"Q-C8"}} --> R["DRL-r"]
```

Avec les réponses recommandées, sept lots partent avant la 1.0 (CEL1a, CEL1b, CEL1d, CEL1e, CEL1f,
CEL1j, DRL-r), J4 et J3 suivent, CEL1c et tout ce qui forge attendent la 1.0 (Q-C6 et Q-C11 ne se
posent alors pas), et aucune identité nouvelle n'apparaît au banc.

---

## 14. Ce que ce document ne décide pas

- **Rien de ce qui est une question** (§12) : elles sont à Jonathan.
- **Aucune technique, aucun scénario.** La note parle de la forme du banc. Le cas du point ancien est
  décrit par ce que le banc doit offrir, jamais par ce qu'on y joue.
- **Ce que Glorfindel fait devant un point sale** (§4.3) : une question de produit.
- **Le contrat d'Orodruin.** Le parallèle, la forge et un second groupe pour les jetables le
  changent ; chacun demande sa propre note de contrat, relue comme telle. Rien ici ne vaut
  modification de
  [`orodruin-contract.md`](orodruin-contract.md).
- **La console.** Les cartes et Dagorlad à plusieurs runs sont à la session Console.
- **Les montants.** Des ordres de grandeur ; le premier lot qui dépense les remplace par une mesure.
- **Le calendrier.** Les releases sortent quand elles sont prêtes.
