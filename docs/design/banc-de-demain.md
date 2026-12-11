# Celebrimbor, le banc de demain (CEL1, #1996) — conception

> **État :** note de conception, sans code ni Terraform, 11/12. **Rien n'est décidé** : la note propose,
> et pose neuf questions à Jonathan (§12, Q-C1 à Q-C9), une à la fois. Aucun lot ne part avant ses
> réponses. Elle absorbe BPAR (le banc parallèle) et précise J4 et J3. Écrite par Fable 5.2 en
> autonomie, à relire en Opus 5.5 avant toute fusion.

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
  de `main` peut décaler les lignes).
- **Proposé** : ce que la note avance. Rien de proposé n'existe.
- **Hypothèse (H-n)** : une affirmation sur Azure ou Terraform qui n'a pas été mesurée au banc. Elle
  est dite comme telle, numérotée, et le §11 dit comment la mesurer. Aucun lot ne s'appuie sur une
  hypothèse avant sa mesure.

Les montants sont des **ordres de grandeur**, tirés des deux seuls prix écrits au dépôt (D2as_v6,
environ 71 € par mois en continu, soit environ 0,10 € l'heure ; `ROADMAP.md`, « Plan complet »). Aucun
n'est une facture.

---

## 0. En bref

Le 11/11, Jonathan a posé deux classes de cibles : la **persistante** et la **JIT**. La note en
compte **trois**, parce que deux questions étaient mêlées dans le mot « JIT » :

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
| La jetable datée | oui (EPH1, #1880) | une mesure sur une VM neuve | le restore d'un point ancien, la durée | aucune identité nouvelle ; l'oubli |
| La cible à la demande | non | la même, plus vite et à plusieurs | des temps comparables à ceux d'un run seul | **une identité qui crée des VM** |

Ce que la note propose, en six phrases :

1. **« Pas de JIT en V1 » n'a pas été enfreinte par EPH1** : EPH1 a rendu la cible *jetable*, pas *à la
   demande*. Le coût de sûreté que la décision écartait (une identité qui crée des VM) reste entier
   (§3, Q-C1).
2. **Avant la 1.0, le banc n'a besoin d'aucune machine qui forge.** Il a besoin que la jetable devienne
   une classe ordinaire : inscriptible, avec un âge qui se voit, et plus tard dans son groupe (§5, Q-C2,
   Q-C3, Q-C9).
3. **Le restore d'un point ancien demande une référence à elle**, qu'aucun autre run ne restaure, et
   une rétention qui dépasse la semaine (§4, Q-C4).
4. **Le banc parallèle se paie dans le contrat d'Orodruin** (un verrou, un plafond, des droits par VM),
   pas dans Celebrimbor. Son besoin se mesure avant de le construire (§7, Q-C5).
5. **Si une machine forge un jour**, le chemin le moins cher en sûreté est le **râtelier** : cinq cibles
   forgées d'avance par Jonathan, que la machine ne sait que démarrer, remettre à neuf et éteindre (§6,
   Q-C1, Q-C6).
6. **Le premier jumeau peut être celui du banc lui-même** : il prouve J4 et J3 sans aucun client (§8,
   Q-C7).

---

## 1. Le banc tel qu'il est

### 1.1 Les pièces (lu)

| Pièce | Ce qu'elle est | Où |
|---|---|---|
| **Celebrimbor** | une configuration (`config.yaml`), lue par `locals.tf` ; une instance = un workspace Terraform (`INSTANCE=`), un groupe `rg-celebrimbor-<instance>`, et pour O0 **un autre banc** | `infra/terraform/` |
| **gondolin** | la cible inscrite : elle porte les exercices, la panne d'arrêt et le bruit bénin de Chaos Studio ; éteinte à 23:00 UTC (`vm_shutdown_time: "2300"`) | `config.yaml:46`, `:80`, `:87`, `:110` |
| **bree** | non inscrite, en continu : la pré-observation ; aucun injecteur ne la vise | `config.yaml:52-55` |
| **Les topologies** | neuf formes, `enabled: false`, montées par `TOPO=` et détruites ; huit ont leur propre groupe, la neuvième (`ephemeral`) vit dans `rg-celebrimbor` | `config.yaml:126-173` |
| **La sauvegarde** | coffre du banc, un point par jour à 02:00 UTC, **gardé 7 jours** | `config.yaml:106-107`, `backup.tf` |
| **Orodruin** | l'hôte des injecteurs, état Terraform séparé ; son identité **lit le groupe du banc et n'écrit que sur chaque VM inscrite et chaque expérience** | `infra/orodruin/main.tf:362-391`, [`orodruin-contract.md`](orodruin-contract.md) |
| **Imladris (anciennement H0)** | l'hôte de Glorfindel : Reader, Response et Restore sur le groupe du banc ; la coupure des sessions et la neutralisation avant un restore se donnent **VM par VM, par une liste explicite** | `infra/glorfindel-host/README.md` |
| **Le drill** | une Logic App réveille Orodruin ; trois entrées décident (l'image, l'armement, l'horloge), le reste ne peut que refuser | [`drill-banc.md`](drill-banc.md), [`drill-rythme.md`](drill-rythme.md) |

### 1.2 Quatre règles que le banc de demain ne touche pas

- **La règle de production** : jamais de panne ni d'action destructive sur une charge réelle. Le
  destructif et les pannes restent sur `bench` ou `twin` (`docs/architecture.md`, « Les trois zones »).
- **Un injecteur n'agit que depuis un Orodruin armé**, et **jamais sans Glorfindel** (V1).
- **Les gestes restent à Jonathan** : un `apply`, un armement, une attaque ou une panne lancée au banc
  (`CLAUDE.md`, « Jamais seule »). Le drill en est l'exception cadrée : c'est son armement qui est le
  geste.
- **L'extinction de 23:00 UTC reste.** Rien de ce qui est proposé ne garde une cible allumée la nuit.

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
| **Sûreté** | rien de nouveau ; une VM exposée qui dure | aucune identité nouvelle ; l'oubli (une VM payée et exposée) ; la cohabitation avec le banc (§5) | une identité qui crée des VM ; la frontière d'Orodruin qui bouge (§6, §7) |
| **Argent** | bree : ~71 €/mois ; gondolin : ses heures allumées | deux VM × 48 h ≈ 10 € la session | cinq VM × 2 h ≈ 1 € le run ; plus le repos (§6.4) |

Une réserve vaut pour les deux classes jetables : **« aucun résidu » a deux côtés.** La VM est neuve,
mais ce que le reste du monde retient d'elle ne l'est pas forcément. Une VM recréée **sous le même
nom** reprend le même identifiant de ressource : l'état local de Glorfindel par VM
(`~/.glorfindel/isolation/<vm>.json`), sa mémoire des cycles passés et, **H-10**, les lignes du
workspace des trente derniers jours (`log_retention_days: 30`) parlent encore de la précédente.
`ephemeral-a` et `ephemeral-b` portent un nom fixe. Une mesure vraiment propre demande donc un nom
neuf par forge, ou une requête bornée à la fenêtre de l'exercice ; la note le laisse au lot (§13,
CEL1a), mais le dit ici parce que la preuve en dépend.

---

## 3. « Pas de JIT en V1 » : ce qui a changé, ce que la décision devient

### 3.1 Ce que la décision écartait

Le 11/11, la raison posée était un coût de sûreté : une identité qui crée des VM, à borner par un groupe
à part, une Azure Policy (le SKU, le nombre) et une durée de vie tenue autrement que par un tag. La
décision écartait donc **la machine qui forge**, pas la VM qui vit peu.

### 3.2 Ce qui a changé depuis

| Fait | Ce qu'il change |
|---|---|
| **EPH1** (#1880) : deux VM jetables, forgées et détruites par Jonathan ; la fiche du lot dit qu'elles ont servi le 11/12 | la moitié « durée de vie » du JIT existe ; elle a été obtenue **sans aucune identité nouvelle** |
| **Le montage d'EPH1 coûte six étapes** et gèle les applies du banc | le prix de l'absence d'une machine est connu : c'est du temps de Jonathan, pas un risque |
| **Stratus** a ses garde-fous au dépôt (conçus le 06/11, en Terraform depuis le 16/11, #863 ; `infra/orodruin/stratus_guardrails.tf`) : régions, types de ressources et SKU de VM permis par Policy, refus d'une IP publique sur une NIC, budget et alerte, rôle fermé, identité fédérée « seulement depuis Orodruin » | une identité qui crée des ressources n'est plus une inconnue : il existe un patron, relu, dont une forge reprendrait les pièces |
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

---

## 5. La jetable datée, rendue ordinaire

EPH1 a été écrite pour un banc daté. Pour devenir une classe, il lui manque quatre choses.

| Ce qui manque | Lu aujourd'hui | Proposé |
|---|---|---|
| **L'inscription** | non inscrites : « aucun injecteur ne les vise » ; Glorfindel agit dessus, rien ne les attaque | un drapeau d'inscription à la forge, et un `make orodruin-lock YES=1` au montage (le geste existe, il reste à Jonathan). Une technique ajoutée ou modifiée se prouve alors sur une VM neuve, sans salir la référence (Q-C2) |
| **Un lieu à elle** | dans `rg-celebrimbor`, parce que les droits d'Imladris y vivent ; d'où l'apply ciblé, `EPH_ALIVE_GUARD`, et dix-huit ressources mêlées au banc | à terme, un groupe à part : démonter, c'est vider un groupe ; plus aucun apply du banc ne peut les détruire. Le prix : Imladris et Orodruin doivent recevoir leurs droits sur ce second groupe, et le contrat d'Orodruin change. Pas avant la 1.0 (Q-C3) |
| **Un âge qui se voit** | un tag `ttl=destroy-after-test`, que rien ne lit ; la destruction tient à la mémoire de Jonathan | une lecture, pas un destructeur : « jetables vivantes depuis N heures », dite là où Jonathan regarde déjà (Q-C9) |
| **Ce qu'EPH1 n'a pas** | ni flow log sur leur VNet, ni disque de données (LUN 10) | les ajouter en option de la topologie, pour qu'une jetable puisse porter ce que gondolin porte |

Sur le lieu, une précision qui pèse dans Q-C3. Pour O0, un groupe `rg-celebrimbor-<nom>` est aujourd'hui
**un autre banc** : son identifiant est tiré du nom du groupe, et Orodruin ne lit qu'un groupe
(`var.bench_resource_group`, `infra/orodruin/main.tf:365-367`). Un groupe à part est donc soit un second
groupe du même banc, soit un second banc. Dans les deux cas, Orodruin change : c'est le vrai coût du
groupe à part, et il est côté contrat.

---

## 6. À la demande : la machine qui forge

Cette section ne vaut que si Q-C1 ouvre un cran. Elle existe pour que la décision se prenne en
connaissant le prix.

### 6.1 Où la machine ne vit pas

**Jamais sur Orodruin.** Son contrat tient en une phrase : l'identité lit le groupe et n'écrit que sur
chaque VM inscrite ; « une écriture sur le groupe entier = manque », et l'hôte devient passif. Donner à
l'hôte qui exécute des bibliothèques publiques d'attaque le droit de créer du calcul, c'est réunir les
deux pouvoirs que le banc sépare. La machine qui forge est une **identité dédiée**, tenue hors
d'Orodruin, que l'arrêt d'urgence révoque avec le reste.

### 6.2 Le râtelier (cran 1)

Jonathan forge cinq cibles d'avance, par un apply, comme il forge EPH1. Elles dorment, éteintes. La
machine reçoit trois droits sur ces cinq VM, et rien d'autre : démarrer, remettre à neuf, éteindre.

```mermaid
flowchart TB
  J["Jonathan<br/>un apply, une fois"] -->|"forge 5 cibles,<br/>les inscrit, relit Orodruin"| R["LE RÂTELIER<br/>5 VM éteintes, identifiants stables"]
  M["La machine<br/>identité dédiée, hors d'Orodruin"] -->|"démarre · remet à neuf · éteint<br/>aucun droit de créer"| R
  O["Orodruin<br/>un droit par VM inscrite (inchangé)"] -->|"injecte, run par run"| R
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
  Une VM créée par un run n'a pas d'identifiant d'avance. Trois issues, toutes un changement de
  contrat : un droit d'Orodruin sur le lieu entier (ce que le contrat appelle aujourd'hui un manque) ;
  une forge qui pose elle-même l'attribution (un droit d'écrire des rôles, le plus dangereux de tous,
  même borné) ; un `orodruin-lock` par forge (donc un geste de Jonathan, et plus rien n'est « à la
  demande »).
- **Les listes d'Imladris**, écrites VM par VM, deviennent elles aussi un droit sur un lieu.
- **Le vol de l'identité** donne du calcul à nos frais, dans les bornes ci-dessus : d'où le budget et
  son alerte (patron Stratus), et l'identité qui vide le lieu, distincte de celle qui crée.

### 6.4 Où vit le lieu à part

Jonathan a dit « un groupe à part ». Stratus, lui, a reçu un **abonnement** dédié. Les deux se
défendent, et ils ne coûtent pas la même chose :

| | Un groupe à part, dans l'abonnement du banc | Un abonnement dédié (patron Stratus) |
|---|---|---|
| **Le périmètre du banc** | tenu : `rg-celebrimbor-*` est déjà dans la garde d'O0 (`SANDBOX_RG_PATTERNS`, `eregion_core/inscription.py:98`) et dans celle de la watch (« son abonnement, les groupes `rg-celebrimbor*` ») | **à rouvrir** : les deux gardes ne connaissent qu'un abonnement. Y ajouter le second, c'est toucher une garde de sûreté |
| **Le nombre** | par les droits ou les noms (**H-2**) ; le quota est partagé avec le banc | par le quota de l'abonnement (**H-3**), le mur le plus net |
| **L'argent** | un budget filtré sur le groupe | un budget d'abonnement, déjà écrit pour Stratus |
| **L'arrêt d'urgence** | révoquer, puis vider le groupe | révoquer, puis vider l'abonnement |

Q-C6 pose le choix ; il ne se pose que si Q-C1 ouvre le cran 2.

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
    L1["un verrou pour l'hôte<br/>jamais attendu"] --> R1["un run"] --> C1["un plafond par demande<br/>20 injections, 2 h, 16 cibles"]
  end
  subgraph DEM["Proposé"]
    L2["un verrou par cible :<br/>un run tient ses cibles,<br/>une cible n'a qu'un run"] --> R2["run A · run B · … (5 au plus)"]
    R2 --> C2["un plafond pour l'hôte,<br/>partagé par tous les fils"]
  end
  AUJ -.->|"un changement de contrat,<br/>donc une conception à part"| DEM
```

| Pièce | Lu | Ce que le parallèle demande |
|---|---|---|
| **Le verrou** | exclusif, pour l'hôte entier (`exercise_runner.py:228`) | un verrou par cible : deux runs ne partagent jamais une VM. C'est la moitié de la raison écrite du verrou (« overlap on a VM ») |
| **Le plafond** | par demande : `CEILING_INJECTIONS = 20` (`orodruin.py:148`), `MAX_DURATION_S` 2 h (`exercise.py:81`), `MAX_TARGETS = 16` (`exercise.py:110`) | un compte **partagé** : cinq fils ne font pas cinq plafonds. C'est l'autre moitié (« double Orodruin's cap ») |
| **Les droits** | par VM inscrite, posés à l'apply | inchangés avec le râtelier ; un changement de contrat avec la forge (§6.3) |
| **L'arrêt d'urgence** | révoquer, puis tout arrêter | le même, pour tous les fils ; il révoque aussi la machine qui forge |

Le journal d'audit (une ligne avant chaque appel) et les fenêtres d'exercice (une par run) sont déjà
par run ; la note suppose, sans l'avoir vérifié ligne à ligne, qu'ils tiennent à plusieurs fils. La
conception de BPAR le vérifiera.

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

Ces gabarits existent déjà : ce sont les topologies de Celebrimbor (`multinic`, `subnet_nsg`,
`mix_nsg`, `multiip`, `vault_cross_rg`, `two_law`, `two_rsv`, `sharednsg`), écrites une à une pour
valider Glorfindel sur chaque forme.

```mermaid
flowchart LR
  D["La découverte<br/>(l'inventaire de Glorfindel)"] --> K["Les gabarits présents<br/>et leur part du parc"]
  K --> M["Un membre par gabarit :<br/>une topologie de Celebrimbor"]
  M --> T["LE JUMEAU<br/>zone twin, jetable"]
  K --> E["LE RAPPORT D'ÉCART (J3)<br/>gabarits couverts, part du parc,<br/>contrôles de posture des deux côtés"]
  T --> E
```

« Un jumeau sans code d'infrastructure » (le « Fini quand » de J4) devient alors précis : la
découverte ne produit pas de Terraform, elle produit **une liste de gabarits à allumer**. Et la
représentativité devient un nombre : la part des VM du parc dont le gabarit a un membre dans le jumeau.
Ce nombre ouvre le rapport d'écart.

Ce que le jumeau ne réplique pas, et que le rapport dit : les données, les charges, l'échelle, le code
d'infrastructure du client. Un gabarit que Celebrimbor n'a pas est un **écart nommé**, pas une
topologie inventée à la volée.

### 8.2 Par où commencer

J4 passe avant J3 (décision du 21/10), et aucun parc réel n'est branché. **Proposé** : le premier jumeau
est **celui du banc**. La découverte lit `rg-celebrimbor`, J4 en compose le jumeau dans une instance à
part, J3 mesure l'écart entre les deux. Tout se prouve sans client, et la règle « rien d'un
environnement de client dans le dépôt public » n'est jamais approchée. Quand un parc réel vient, la
liste de gabarits qu'il produit reste hors du dépôt, comme la liste éphémère d'Imladris aujourd'hui
(Q-C7).

Un jumeau est une cible **jetable** : il se forge pour une preuve et se détruit. Tant que Q-C1 garde
le cran 0, c'est Jonathan qui le forge.

---

## 9. Le test sur événement

Le banc ne tourne pas en continu ; il répond à trois événements.

| Événement | Ce qui existe | La classe qui le sert | Ce qui manque |
|---|---|---|---|
| **Le drill de la semaine** | DRL1, DRL2 : le minuteur d'Orodruin, un rythme armé, une occurrence par jour au plus | la référence : la même VM, semaine après semaine, c'est ce qui rend les semaines comparables | rien |
| **Après chaque release déployée** | le CD d'Imladris déploie ; rien ne lie un drill à une release | la référence | savoir si la release qui tourne a été drillée (Q-C8) |
| **Après chaque technique ajoutée ou modifiée** | SCN1 (au plan) : une technique ne passe `implemented` que si le catalogue cite le run qui l'a prouvée | la jetable inscrite : une VM neuve, et la référence n'est pas salie | la jetable inscriptible (Q-C2) |

Sur le deuxième événement, une prudence. Le drill tient à un principe : **trois entrées décident,
le reste ne peut que refuser**. Un déclencheur « après une release » serait une quatrième entrée qui
décide. **Proposé** : ne rien déclencher, **mesurer**. La question « la release qui tourne a-t-elle été
drillée, et depuis quand » se lit dans ce qui existe déjà (la date du déploiement, la date du dernier
drill). Un « non » se voit ; Jonathan arme un jour de plus s'il le veut. Le rythme armé reste la seule
chose qui fait jouer.

L'extinction de 23:00 UTC borne tout : un événement qui arrive le soir se joue le lendemain.

---

## 10. Ce que chaque choix coûte

| Choix | Sûreté | Argent (ordre de grandeur) | Preuve gagnée | Preuve perdue ou à nuancer |
|---|---|---|---|---|
| **La jetable inscrite** (§5) | un `orodruin-lock` de plus par montage ; une VM neuve attaquée, dans la zone `bench` | ≈ 10 € la session de 48 h à deux VM | une technique prouvée sur une VM neuve | aucune |
| **Un groupe à part pour les jetables** (§5) | Imladris et Orodruin reçoivent des droits sur un second groupe, et le contrat d'Orodruin change ; en échange, plus aucun apply du banc ne peut détruire une jetable | nul | un démontage qui se vérifie : le groupe est vide | aucune |
| **Une seconde référence** (§4.3) | une VM de plus, exposée comme les autres quand elle est allumée | quelques euros par mois éteinte (**H-7**) ; ~71 €/mois si elle restait allumée | le restore d'un point ancien, pour la première fois | aucune ; gondolin garde son rôle |
| **Une rétention plus longue** (§4.3) | aucune | quelques euros par mois et par VM (**H-7**) | « restore d'un point de J−k », k jusqu'à la rétention | aucune |
| **Le râtelier** (§6.2) | une identité de machine qui ne crée rien ; cinq cibles inscrites en permanence | 5 à 10 € par mois au repos (**H-7**), ≈ 1 € le run | le parallèle, sans toucher aux droits d'Orodruin | « aucun résidu » vaut ce que vaut la remise à neuf (**H-5**) |
| **La forge** (§6.3) | **une identité qui crée des VM** ; le contrat d'Orodruin change (droits sur un lieu) ; une seconde identité qui vide | ≈ 1 € le run, rien au repos ; le risque d'une dérive bornée par le budget | des VM vraiment neuves, des noms neufs | aucune, mais le contrat SEC5 perd son « un droit par VM » sur ce lieu |
| **Le parallèle dans Orodruin** (§7) | le verrou et le plafond sont réécrits : les deux gardes de R-10 | le modèle sert plusieurs incidents à la fois | le catalogue reprouvé en une journée | les temps ne se comparent plus à ceux d'un run seul |
| **Le jumeau du banc** (§8.2) | aucune : tout reste dans le périmètre du banc | les topologies allumées le temps de la preuve | J4 et J3 prouvés sans client | il ne dit rien d'un vrai parc |
| **Mesurer « release drillée »** (§9) | aucune : une lecture | nul | l'âge de la preuve, par release | aucune |

---

## 11. Les hypothèses, et comment les mesurer

Aucune n'a été mesurée. Chacune se mesure au banc, de la main de Jonathan, et seulement si la réponse
à sa question la rend utile.

| N° | L'hypothèse | Sert à | La mesure |
|---|---|---|---|
| H-1 | Azure Policy juge une ressource à la fois et ne sait pas refuser « la sixième VM » | §6.3 | la lecture de la doc de Policy, puis un essai dans un groupe vide |
| H-2 | Le nombre de VM se borne par les droits (cinq NIC forgées d'avance, aucun droit d'en créer) ou par une liste fermée de noms refusée par Policy | §6.3 | l'essai : la sixième création échoue, et par quel refus |
| H-3 | Le quota de cœurs d'un abonnement dédié se tient à dix (cinq D2) et borne le nombre | §6.4 | la lecture du quota d'un abonnement neuf, et une demande de baisse |
| H-4 | La date de création d'une VM, tenue par Azure, se lit et ne se réécrit pas par celui qui a créé la VM | §6.3 | la lire sur une VM du banc ; tenter de l'écrire |
| H-5 | Remettre à neuf une VM à disque managé la ramène à son image, garde son identifiant, et l'agent de télémétrie revient seul ; en combien de temps | §6.2 | une jetable, un témoin posé, la remise à neuf, le témoin absent, le battement revenu |
| H-6 | Le coffre sauvegarde à 02:00 une VM éteinte | §4.3 | un point daté d'une nuit où la VM était éteinte |
| H-7 | Un disque de 32 Go au repos coûte de l'ordre de 1 à 2 € par mois ; trente jours de points sur une VM du banc, quelques euros par mois | §4.3, §6.2 | la facture du banc, filtrée par ressource |
| H-8 | Un droit donné sur un groupe vaut aussitôt pour une VM créée ensuite dans ce groupe | §6.3 | créer une VM, lire les droits effectifs |
| H-9 | Un rôle peut permettre de créer une VM sans permettre de créer une carte réseau ni une IP publique | §6.3 | l'essai, avec le rôle fermé |
| H-10 | Une VM recréée sous le même nom reprend, dans le workspace, les lignes de la précédente | §2.2 | détruire et recréer une jetable, lire son battement des 30 derniers jours |

Une mesure n'est pas une hypothèse d'Azure, mais manque tout autant : **combien d'incidents à la fois
la watch tient sans changer ses temps** (§7.3). Elle se fait au premier run parallèle, pas avant.

---

## 12. Les questions à Jonathan

Une à la fois, dans cet ordre : Q-C1 décide de la portée de presque tout le reste. Pour chacune, la
première option est celle que la note recommande ; aucune n'est tranchée ici.

### Q-C1 — « Pas de JIT en V1 » : où passe la limite, et jusqu'à quand ?

**Ce qu'on sait.** La décision du 11/11 écartait une identité qui crée des VM. EPH1 a rendu la cible
jetable sans créer cette identité (§3). « V1 » se lit de deux façons. La 1.0 se prouve au banc.

**Options :**

1. **La décision tient, précisée : aucune machine ne forge avant la 1.0 ; la jetable de la main de
   Jonathan est une classe ordinaire.** Partent les lots de la jetable (§5), de la seconde référence et
   du jumeau du banc. Le râtelier, la forge et BPAR attendent la 1.0, et rien n'est mesuré pour eux.
2. **La limite passe au cran 1 : le râtelier est permis.** S'ajoutent la mesure H-5 et, si elle tient,
   le râtelier. Une identité de machine apparaît au banc, qui ne crée rien.
3. **La décision est levée : la forge se conçoit maintenant.** S'ajoutent une conception à part (le
   contrat d'Orodruin, Q-C6), les mesures H-1 à H-4, H-8, H-9. Une identité qui crée des VM apparaît
   avant la 1.0.

### Q-C2 — Une jetable peut-elle être inscrite, donc attaquée ?

**Ce qu'on sait.** Celles d'EPH1 ne le sont pas : Glorfindel y agit, rien ne les vise. Inscrire une VM,
c'est un tag, puis `make orodruin-lock YES=1` (le geste reste à Jonathan). La zone `bench` y permet le
destructif.

**Options :**

1. **Oui, par un drapeau à la forge et un `orodruin-lock` au montage.** Une technique ajoutée ou
   modifiée se prouve sur une VM neuve ; SCN1 cite ce run. Le montage gagne une étape.
2. **Non : les jetables restent à Glorfindel seul.** Toute technique se prouve sur gondolin, avec les
   gardes de BNC2. Rien ne change dans Orodruin.

### Q-C3 — Où vivent les jetables ?

**Ce qu'on sait.** Aujourd'hui dans `rg-celebrimbor`, parce que les droits d'Imladris y sont. D'où
l'apply ciblé et `EPH_ALIVE_GUARD`. Un groupe à part demande des droits d'Imladris et d'Orodruin sur un
second groupe, et Orodruin n'en lit qu'un (§5).

**Options :**

1. **Dans `rg-celebrimbor` jusqu'à la 1.0 ; un groupe à part ensuite, conçu avec le contrat
   d'Orodruin.** Aucun droit nouveau d'ici la 1.0 : une jetable inscrite reçoit son droit comme
   gondolin, par `orodruin-lock`. L'apply ciblé et le garde restent la règle. Le groupe à part devient
   une conception d'après la 1.0.
2. **Dans un groupe à part, dès qu'une jetable est inscrite.** Le jour où Q-C2 les inscrit, elles
   partent dans leur groupe, et Orodruin apprend à lire un second groupe : une note de contrat avant
   la 1.0.
3. **Dans un groupe à part, tout de suite.** Le démontage devient « vider un groupe » dès le prochain
   banc daté ; les droits d'Imladris sur un second groupe sont à écrire d'abord.

### Q-C4 — Le restore d'un point ancien : sur quelle référence, avec quelle rétention ?

**Ce qu'on sait.** La rétention est de sept jours. gondolin est restaurée par BNC2 et par le drill, ce
qui gêne un cas qui doit dormir plusieurs jours (§4.3). Les montants sont des hypothèses (H-6, H-7).

**Options :**

1. **Une seconde référence, réservée aux runs longs, avec une rétention de trente jours pour elle
   seule.** Le cas dormant se joue jusqu'à trois ou quatre semaines, sans toucher au drill. Une VM de
   plus au banc, éteinte hors de ses événements.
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

**Ce qu'on sait.** Jonathan a dit « un groupe à part » ; Stratus a un abonnement. Le groupe reste dans
le périmètre que les gardes connaissent ; l'abonnement borne mieux le nombre et l'argent, mais rouvre
deux gardes de sûreté (§6.4).

**Options :**

1. **Un groupe à part, dans l'abonnement du banc.** Les gardes d'O0 et de la watch ne bougent pas. Le
   nombre se tient par les droits (H-2, à mesurer).
2. **Un abonnement dédié, comme Stratus.** Le quota et le budget font le mur, les garde-fous de Stratus
   se reprennent. O0 et la watch apprennent un second abonnement.

### Q-C7 — Le premier jumeau : celui du banc ?

**Ce qu'on sait.** J4 passe avant J3 (21/10). Aucun parc réel n'est branché. La fiche de J3 dit que son
jumeau est « à fournir autrement ».

**Options :**

1. **Oui : J4 compose le jumeau du banc depuis sa découverte, J3 mesure l'écart entre les deux.** Les
   deux lots se prouvent sans client ; le format de la liste de gabarits est figé avant le premier
   parc.
2. **Attendre un parc réel.** J4 et J3 restent en 0.x, sans travail d'ici là.

### Q-C8 — Après une release : un déclencheur, ou une mesure ?

**Ce qu'on sait.** Le drill n'a que trois entrées qui décident. Rien ne lie aujourd'hui un drill à une
release. Le rythme armé peut aller jusqu'à une occurrence par jour (DRL2).

**Options :**

1. **Une mesure : « la release qui tourne a été drillée, depuis quand ».** Aucune entrée nouvelle. Un
   « non » se voit ; Jonathan arme un jour de plus s'il le veut.
2. **Un déclencheur : le déploiement demande une occurrence.** Une quatrième entrée qui décide, à
   concevoir dans le contrat du drill.
3. **Rien : le rythme de la semaine suffit.** Une release attend au plus le prochain jour armé, sans
   que rien ne le dise.

### Q-C9 — Qui tient la durée de vie d'une jetable forgée par Jonathan ?

**Ce qu'on sait.** Un tag que rien ne lit, et le démontage du dimanche, de mémoire. Une jetable
oubliée coûte environ 5 € par jour à deux VM, et garde une adresse publique ouverte.

**Options :**

1. **Une alarme, pas un destructeur : l'âge des jetables se lit et se dit.** Une lecture, aucun droit
   nouveau. La destruction reste un geste de Jonathan.
2. **Une identité qui vide à heure fixe.** Plus d'oubli possible. Un droit de supprimer apparaît, qui
   n'a de sens que dans un groupe à part (Q-C3).
3. **Rien de plus qu'aujourd'hui.**

---

## 13. Les lots qui en découlent

Les noms sont provisoires : l'Orchestre donne les identifiants et les plages. Aucun lot ne part avant la
réponse dont il dépend.

| Lot (provisoire) | Ce qu'il fait | Dépend de | Sessions | Avec Jonathan |
|---|---|---|---|---|
| **CEL1a** — la jetable ordinaire | l'inscription en option, le flow log et le disque de données en option, un nom neuf par forge (§2.2) | Q-C2 | Infra | le montage, `orodruin-lock` |
| **CEL1b** — l'âge des jetables | la lecture « vivantes depuis N heures », dite là où Jonathan regarde | Q-C9 | Infra, Console | non |
| **CEL1c** — les jetables dans leur groupe (conception) | le groupe à part ; les droits d'Imladris ; Orodruin lit un second groupe : une note de contrat d'abord | Q-C3, CEL1a | Infra, Orodruin | non (les applies viendront avec ses lots) |
| **CEL1d** — la seconde référence | une VM réservée aux runs longs, sa rétention ; H-6 et H-7 mesurées | Q-C4 | Infra | l'apply, les mesures |
| **CEL1e** — poser le cas du point ancien | ce que le banc doit offrir pour le jouer (le témoin, la fenêtre) ; ce que Glorfindel fait du point reste un lot de produit | CEL1d | Tests, Glorfindel | le run |
| **CEL1f** — le relevé K × T | les durées lues dans les rapports des runs, face à une journée de banc | Q-C5 | Orchestre | non |
| **CEL1g** — les mesures du râtelier | H-5, H-10 | Q-C1 (cran 1) | Infra | les mesures |
| **CEL1h** — le râtelier | cinq cibles forgées d'avance, l'identité qui démarre, remet à neuf, éteint | CEL1g | Infra, Orodruin | les applies |
| **CEL1i** — la forge (conception) | une note à part : le lieu, les bornes, le contrat d'Orodruin ; H-1 à H-4, H-8, H-9 | Q-C1 (cran 2), Q-C6 | Infra, Orodruin | les mesures |
| **BPAR-a** — le parallèle dans Orodruin (conception) | le verrou par cible, le plafond partagé, l'arrêt d'urgence à plusieurs fils | Q-C5, CEL1h ou CEL1i | Orodruin | non |
| **BPAR-b** — rapports et cartes par run | le nombre de fils dans le rapport ; la carte d'une cible détruite ; Dagorlad à plusieurs runs | BPAR-a | Console | non |
| **J4** — le jumeau du banc | les gabarits lus dans la découverte, la liste à allumer, le jumeau dans une instance à part | Q-C7 | Infra, Glorfindel | l'apply |
| **J3** — le rapport d'écart | les mêmes contrôles des deux côtés ; la part du parc couverte ; sert aussi à lire la dérive (§4.2) | J4 | Glorfindel, Infra | la lecture |
| **SCN1** — la porte des scénarios | déjà au plan ; la jetable inscrite lui donne sa cible | CEL1a | Annatar, Tests | le run |
| **DRL-r** — « release drillée » | la mesure du §9 | Q-C8 | Orodruin, Console | non |

```mermaid
flowchart LR
  QC1{{"Q-C1"}} --> G["CEL1g mesures"] --> H["CEL1h râtelier"]
  QC1 --> I["CEL1i forge (conception)"]
  QC6{{"Q-C6"}} --> I
  QC2{{"Q-C2"}} --> A["CEL1a jetable ordinaire"]
  A --> S["SCN1"]
  QC3{{"Q-C3"}} --> C["CEL1c groupe à part"]
  A --> C
  QC9{{"Q-C9"}} --> B["CEL1b âge"]
  QC4{{"Q-C4"}} --> D["CEL1d seconde référence"] --> E["CEL1e point ancien"]
  QC5{{"Q-C5"}} --> F["CEL1f relevé K × T"] --> PA["BPAR-a (conception)"] --> PB["BPAR-b"]
  H --> PA
  I --> PA
  QC7{{"Q-C7"}} --> J4["J4 jumeau du banc"] --> J3["J3 rapport d'écart"]
  QC8{{"Q-C8"}} --> R["DRL-r"]
```

Avec les réponses recommandées, six lots partent avant la 1.0 (CEL1a, CEL1b, CEL1d, CEL1e, CEL1f,
DRL-r), J4 et J3 suivent, CEL1c et tout ce qui forge attendent la 1.0, et aucune identité nouvelle
n'apparaît au banc.

---

## 14. Ce que ce document ne décide pas

- **Rien de ce qui est une question** (§12) : elles sont à Jonathan.
- **Aucune technique, aucun scénario.** La note parle de la forme du banc. Le cas du point ancien est
  décrit par ce que le banc doit offrir, jamais par ce qu'on y joue.
- **Ce que Glorfindel fait devant un point sale** (§4.3) : une question de produit.
- **Le contrat d'Orodruin.** Le parallèle et la forge le changent ; chacun demande sa propre note de
  contrat, relue comme telle. Rien ici ne vaut modification de
  [`orodruin-contract.md`](orodruin-contract.md).
- **La console.** Les cartes et Dagorlad à plusieurs runs sont à la session Console.
- **Les montants.** Des ordres de grandeur ; le premier lot qui dépense les remplace par une mesure.
- **Le calendrier.** Les releases sortent quand elles sont prêtes.
