# Le rythme du drill, réglable (DRL2, conception)

> **État :** note de conception (DRL2, #1901). Les questions (§11) sont tranchées depuis le 08/12, toutes
> sur la recommandée. Les lots de code (§12) viennent dans une 0.8.x, avant la 0.9 ; DRL2a (l'image,
> #1909), DRL2b (l'armement et la Logic App, #1910) et DRL2c (la watch et la console, #1911) sont
> faits, pour la même release.
>
> **La décision de Jonathan (08/12) :** « ce que je veux c'est pouvoir configurer le rythme, que ce soit
> pour moi ou un autre utilisateur » ; « Note, puis code avant la 0.9 ».
>
> **Lire d'abord :** [`drill-banc.md`](drill-banc.md) (DRL1), surtout « En bref », §2.1–2.4, §3.1,
> §5. Ce document n'en change que le rythme : la semaine, figée aujourd'hui.

## En bref

- **Le rythme passe dans l'armement** (option A, §3) :
  `make orodruin-drill-arm DRILL=banc-hebdo TARGETS=VM_NAME DAYS=tue,fri AT=19:00`.
  L'armement décide déjà, et seul l'opérateur l'écrit. La console et le canal n'y changent rien.
- **Sa forme** (§4) : des jours de la semaine, une heure UTC, la même pour tous les jours. Le plus
  grand écart entre deux créneaux vaut donc au plus 7 jours : le permis, la rétention du canal et
  l'alarme « Orodruin silencieuse » restent justes sans changer.
- **L'image garde un plafond** (§5) : au plus une occurrence par jour, un écart d'au moins 23 h,
  vérifiés par le code de l'image à chaque occurrence, pas par la commande d'armement. Un armement
  faux ne fait jamais jouer le minuteur deux fois en moins de 23 h, ni deux fois le même créneau. Le plafond borne le minuteur, pas
  root sur Orodruin : root lance déjà tout injecteur sous le contrat, et le registre est sur son
  disque (frontière 10, « Ce qui reste, assumé »).
- **La Logic App** (§6) suit le rythme par sa variable Terraform, qui prend une liste de jours.
  L'armement garde son refus « apply first » si elle ne réveille pas Orodruin 20 min avant chaque
  créneau armé.
- **Imladris (anciennement H0)** (§7) lit le rythme attendu dans le permis, recoupé avec le pouls. Il ne peut
  qu'alerter.
- **Une occurrence sautée** (§8) compte toujours comme jouée. La suivante vient au créneau suivant,
  sans rattrapage.
- **Pour un autre utilisateur** : la même commande, avec ses jours et son heure. La console montre le
  rythme et la prochaine occurrence. Elle n'écrit jamais sur Orodruin (§10).

```
opérateur ── make orodruin-drill-arm DAYS= AT= ──▶ ~/drill/armed.json (Orodruin, 600)  ── décide
    │                                        └──▶ orodruin/drill-permit.json (canal)  ── refuse seulement
    └── terraform (drill_autostart_at = "tue,fri 18:40") ─▶ Logic App : réveille Orodruin
                                                              │
   image vérifiée : plafond (1/jour, ≥ 23 h, ±30 min) ◀───────┤ minuteur (OnCalendar=Tue,Fri … 19:00)
                                                              ▼
                                           scheduled_drill ─▶ orodruin/drill.json (pouls, rythme publié)
                                                                     │
                     Imladris : rythme du permis, recoupé avec le pouls ─▶ alerte seulement (not_run…)
```

---

## 1. Aujourd'hui : où la semaine est figée

Chaque ligne est un endroit que les lots de code (§12) devront toucher. Les numéros de ligne sont
ceux de `main` au 08/12 (09c9c7628, après DRL1h).

### 1.1 Le drill et l'image d'Orodruin

| Où | Ce qui suppose la semaine |
|---|---|
| `drills/banc-hebdo.yaml:7` | `schedule: {day: tue, at: "19:00", max_injections: 6, max_run_s: 1800}` : **un** jour, dans le fichier du drill, donc dans l'image et dans son empreinte |
| `eregion_core/drill.py:51-52` | `SCHEDULE_FIELDS = ("day", "at", …)` et `DAYS` : un seul jour lu |
| `eregion_core/drill.py:91-126` | `Schedule` : `weekday` (l.104), `on_calendar()` (`Tue *-*-* 19:00:00 UTC`), `occurrence()` qui recule de 7 jours (l.121-122), `next()` = occurrence + 7 jours (l.124-126) |
| `eregion_core/drill.py:188-211` | `read_schedule` : champs exacts, `day` dans `DAYS`, `at` en HH:MM, plafonds de l'image |
| `eregion_core/scheduled_drill.py:65` | `WINDOW_S = 30 min` : une occurrence part dans les 30 min de son heure, sinon `off_schedule` |
| `eregion_core/scheduled_drill.py:67` | `MIN_GAP_S = 6 jours` : au plus une occurrence en 6 jours (`too_soon`) |
| `eregion_core/scheduled_drill.py:525-529` | `self.planned = drill.schedule.occurrence(now)`, et le refus `off_schedule` qui cite `day at` |
| `eregion_core/scheduled_drill.py:544-549` | `too_soon` face à `MIN_GAP_S` (message « one in 6 days at most »), puis `_mark_played()` « this week is played » |
| `eregion_core/scheduled_drill.py:349-371` | le registre `played.jsonl` : `_last_played` lit la dernière date jouée ; `_mark_played` écrit `drill`, `sha256`, `occurrence`, `played` |
| `eregion_core/scheduled_drill.py:607` | `_end` publie le pouls avec `next = schedule.next(at)` |
| `eregion_core/scheduled_drill.py:634-663` | `fingerprint` rend `day`, `at`, `on_calendar` ; `check` dit la prochaine occurrence |
| `eregion_core/drill_arming.py:26-29` | `ARMED_FIELDS`, `PERMIT_FIELDS`, `PULSE_FIELDS` : aucun champ de rythme ; les lecteurs sont exacts (l.103-156) |
| `eregion_core/runs_layout.py:32` | « the drill of the week » : la docstring qui range `drill.json` et `drills/played.jsonl` |
| `drills/banc-hebdo.yaml:4`, `expectations/banc-hebdo.yaml:4` | le nom `banc-hebdo` dit la semaine. Cosmétique : le renommer changerait l'empreinte (`drill_changed`, un réarmement) et la copie d'Imladris. DRL2 garde le nom |

### 1.2 L'armement, depuis le poste de l'opérateur

| Où | Ce qui suppose la semaine |
|---|---|
| `Makefile:2464-2498` | le bloc du drill : `DRILL` et `TARGETS` sur la ligne de commande seulement (`ORO_DRILL_ORIGIN`, l.2493) ; aucun rythme |
| `Makefile:366-367` | l'aide : « Le drill de la semaine (DRL1) », et les deux commandes sans `DAYS` ni `AT` |
| `infra/orodruin/drill_ops.py:59` | `LEAD_MIN = 20` : le réveil, 20 min avant l'heure |
| `infra/orodruin/drill_ops.py:132-151` | `autostart_at` : la Logic App doit être hebdomadaire, **un** jour, une heure, une minute |
| `infra/orodruin/drill_ops.py:172-176` | `expected_at` : le jour et l'heure du drill moins 20 min, sur une semaine |
| `infra/orodruin/drill_ops.py:187-215` | `_crosses_shutdown` et `shutdown_guard` : la garde des 23:00, calculée sur un seul jour de la semaine |
| `infra/orodruin/drill_ops.py:232-234` | l'unité `eregion-drill.timer` : « the drill of the week », `OnCalendar={schedule.on_calendar()}` |
| `infra/orodruin/drill_ops.py:406-428` | `_schedule(fp)` lit le rythme de l'empreinte de l'image ; `_read_start` refuse « apply first » si la Logic App ne réveille pas au jour et à l'heure du drill moins 20 min |
| `infra/orodruin/drill_ops.py:559, 570` | le pouls « armed » et le message final : `next = schedule.next(now())` |

### 1.3 La Logic App et Terraform

| Où | Ce qui suppose la semaine |
|---|---|
| `infra/orodruin/variables.tf:257-268` | `drill_autostart_at`, défaut `"tue 18:40"`, validé par une expression d'**un** jour |
| `infra/orodruin/drill_autostart.tf:33, 59` | `autostart_at = split(" ", …)`, puis le paramètre `weekDay` d'un seul jour |
| `infra/orodruin/drill_autostart.json:17, 52-57` | le paramètre `weekDay` (une chaîne) ; le déclencheur `frequency: Week`, `interval: 1`, `weekDays: [weekDay]` |
| `infra/orodruin/drill_autostart.json:43` | créée `Disabled` : un redéploiement la remet à `Disabled`, donc un réarmement suit chaque apply qui la touche |
| `infra/orodruin/drill_autostart.tf:108` | l'extinction DevTest d'Orodruin, chaque jour à `"2300"` UTC (pas de la semaine, mais la garde du §5 en dépend) |

### 1.4 Le canal : le permis et sa rétention

| Où | Ce qui suppose la semaine |
|---|---|
| `infra/orodruin/variables.tf:60-69` | `channel_retention_days`, 9 jours (au moins 8) |
| `infra/orodruin/main.tf:528` | la règle de cycle de vie : un blob non réécrit depuis 9 jours est supprimé. Le permis, réécrit à chaque occurrence (`scheduled_drill.py:319-347`), expire donc après 9 jours sans occurrence : une semaine et deux jours |

### 1.5 Imladris et la console

| Où | Ce qui suppose la semaine |
|---|---|
| `glorfindel/drill_watch.py:65` | `NOT_RUN_AFTER_S = 2 h` : pas de statut 2 h après l'heure, `not_run` |
| `glorfindel/drill_watch.py:67, 387` | `SILENT_AFTER_S = 8 jours` : Orodruin silencieuse au-delà |
| `glorfindel/drill_watch.py:82, 498` | `HISTORY = 12` : douze occurrences gardées, soit douze semaines |
| `glorfindel/drill_watch.py:300-303` | l'occurrence et la suivante, tirées de **la copie du drill d'Imladris** (`copy.schedule`) |
| `glorfindel/drill_watch.py:362-381` | les chemins `rearm_expected` (`drill_changed`, `no_permit`, `fingerprint`) |
| `glorfindel/drill_watch.py:401-406, 423` | `_own_word` compare l'occurrence du registre à celle de la copie ; `_previous` recule de 7 jours |
| `eregion_console/api.py:3174-3186` | `GET /api/dagorlad/drill`, `weekly_drill()` : « Weekly drill », six occurrences d'historique |
| `eregion_console/static/dagorlad.js:951-975` | la ligne « WEEKLY DRILL » (dernière, prochaine, armement) |
| `eregion_console/static/overview.js:157` | « from the weekly drill » sur la tuile de la dernière preuve |
| `glorfindel/bot.py:47, 1775-1784` | « the drill of the week » dans les commentaires et le fil du bot (le texte posté vient de `drill_watch`) |

### 1.6 Ce qui ne suppose pas la semaine

- `RuntimeMaxSec=3600`, `TimeoutStopSec=120`, `docker stop --time 90` (`drill_ops.py:66`) : par
  occurrence.
- Le verrou d'Orodruin, le juge (`exercise_runner`), V1, la zone `bench` : par occurrence.
- Le budget du modèle : par jour (`glorfindel/model_budget.py`, `EXERCISE_USD` 5 $ par jour pour tous
  les exercices, `CAMPAIGN_USD` 2 $ par run). Une occurrence par jour au plus y tient.
- L'âge de la dernière preuve (frais sous 21 jours, vieillissant de 21 à 30) : tout rythme d'au moins
  une fois par semaine le tient frais.

---

## 2. L'invariant à garder

« En bref » de `drill-banc.md` : **trois entrées décident d'une occurrence**, et seules elles peuvent
la déclencher. Ce sont l'image vérifiée (qui porte le drill), l'armement sur le disque d'Orodruin
(écrit par l'opérateur) et l'horloge. **Tout le reste ne peut que refuser** : V1, le permis du canal,
les tags et l'état des cibles.

Le rythme doit donc vivre dans l'une des trois entrées. Il ne doit pas en ajouter une quatrième.

| Option | Où vit le rythme | L'invariant |
|---|---|---|
| A | l'armement, borné par un plafond dans l'image | **tenu** : le rythme est une partie de l'armement (entrée 2) ; le plafond est du code de l'image (entrée 1) ; l'heure reste l'horloge (entrée 3). Le permis en porte une copie qui ne peut que refuser (`permit_mismatch`). Le pouls le publie, et personne sur Orodruin ne le relit |
| B | le fichier du drill | **tenu** : le rythme reste dans l'image. Mais il ne répond pas au besoin (§3) |
| C | la configuration de l'instance, ou la console | **cassé** s'il passe par le canal : le canal deviendrait une entrée qui décide. Tenu seulement s'il passe par l'armement, donc par A |

**Ce que vérifie la recommandation (A).**

- `scheduled_drill` écrit le pouls `drill.json`, et ne le lit jamais (`scheduled_drill.py:206`, seul
  `publish_pulse`). Le rythme publié ne peut donc rien lancer.
- Le permis est lu pour refuser seulement (`_permit`, `scheduled_drill.py:319-347`). Un permis au
  rythme différent de l'armement donnera `permit_mismatch`, comme une autre empreinte aujourd'hui.
- Le minuteur systemd n'est pas une entrée. Un `OnCalendar` réécrit, ou un lancement à la main, ne
  joue rien hors d'un créneau armé (`off_schedule`, `WINDOW_S`) ni trop tôt (`too_soon`).
- **Ce qui change** : celui qui écrit l'armement choisit désormais aussi la fréquence. Ce n'est pas
  un pouvoir neuf. Celui qui écrit `~/drill/armed.json` choisit déjà le drill de l'image et ses cibles.
  Le plafond de l'image borne ce qu'il ajoute : au plus une occurrence par jour, au lieu d'une par
  semaine (§5).
- **Ce que la frontière 10 doit dire autrement.** Sa décision assumée (`modele-de-menace.md`,
  « Décisions assumées », et la ligne D de son tableau) dit « une fois par semaine » et « le
  calendrier est public (le `schedule` est dans le dépôt) ». Avec un rythme armé, c'est **une fois
  par jour au plus**, et le calendrier n'est plus forcément public : seul le rythme par défaut reste
  dans le dépôt ; un rythme armé se lit dans le permis, le pouls et la console. Ce que fait la cible
  à une heure armée reste lu d'abord comme un exercice, jusqu'à environ une heure par jour au lieu
  d'une par semaine, toujours sur le banc seul. Les lots de code mettent ces deux phrases à jour
  (§12).

---

## 3. Où vit le rythme

### (A) Dans l'armement, borné par un plafond dans l'image — recommandée

- `make orodruin-drill-arm DRILL=… TARGETS=… DAYS=tue,fri AT=19:00`. `DAYS` et `AT` viennent de la
  ligne de commande seulement, comme `DRILL` et `TARGETS` (`ORO_DRILL_ORIGIN` refuse
  l'environnement).
- Le rythme est écrit dans `~/drill/armed.json` et dans le permis (`orodruin/drill-permit.json`). Il
  est publié dans le pouls `orodruin/drill.json`.
- L'image lit le rythme dans l'armement, avec son lecteur exact. Elle le juge face à son plafond à
  chaque occurrence. Un rythme hors plafond refuse.
- Un autre utilisateur fait la même chose : il donne ses jours et son heure à la même commande. Il
  n'a besoin ni d'une PR ni d'une image.
- Changer de rythme, c'est réarmer, après un apply de la Logic App qui réveille Orodruin aux
  nouveaux jours et à la nouvelle heure (§6).

### (B) Dans le fichier du drill (une liste de jours)

- `schedule: {days: [tue, fri], at: "19:00", …}` dans `drills/banc-hebdo.yaml`.
- L'invariant est tenu au mieux : le rythme est dans l'image vérifiée, sous son empreinte.
- Chaque changement demande une PR, une release, l'image d'Orodruin et un réarmement.
- **Un autre utilisateur ne peut pas le régler sans une PR** au dépôt public. Le drill livré est le
  même pour tous. Un drill d'instance ne se planifie pas en v1 (`drill-banc.md`, « Ce que ce document
  ne décide pas »). B ne répond donc pas au besoin de Jonathan.

### (C) Dans la configuration de l'instance, ou la console (CFG1, FS1)

- Orodruin ne tire rien et n'écoute rien (`drill-banc.md` §2.2). Une valeur posée dans la console,
  ou dans la configuration de la watch, ne peut atteindre Orodruin que par le canal.
- Si Orodruin la lisait dans le canal, le canal deviendrait une entrée qui décide : la frontière 10
  du modèle de menace tomberait.
- Une demande signée (FS1) ne change rien à cela : la watch signe, mais elle ne décide pas pour
  Orodruin.
- C se réduit donc à A : la console peut montrer la commande d'armement à lancer, et rien de plus.

### Recommandation

**A.** C'est la seule option qui donne le réglage à « moi ou un autre utilisateur » sans PR, et
sans ouvrir de voie de déclenchement. L'esquisse que Jonathan a vue tient. Le code n'a montré aucune
voie qu'elle ouvre, à une condition : **le plafond doit être jugé par l'image, à chaque occurrence**.
Un plafond vérifié seulement par `drill_ops.py`, sur le poste de l'opérateur, ne bornerait pas un
`armed.json` réécrit sur Orodruin.

**Le rythme du fichier du drill.** `schedule.day` et `schedule.at` restent le rythme **par défaut** :
`DAYS` et `AT` omis, l'armement prend celui du fichier (Q-R4). L'armement écrit toujours le rythme
en clair dans `armed.json` et dans le permis. L'image ne lit le rythme qu'à un seul endroit.

---

## 4. Sa forme

| Forme | Pour | Contre |
|---|---|---|
| **Des jours de la semaine, une heure UTC** (`DAYS=tue,fri AT=19:00`) — recommandée | systemd la prend telle quelle (`OnCalendar=Tue,Fri *-*-* 19:00:00 UTC`) ; la Logic App aussi, dans un seul déclencheur (`weekDays: [Tuesday, Friday]`, une heure, une minute ; d'après son schéma, à mesurer, §6.1) ; la garde des 23:00 est la même pour chaque jour (§5) ; le plus grand écart vaut au plus 7 jours, donc le permis, la rétention et l'alarme « silencieuse » restent justes (§7) | pas de « toutes les deux semaines » : le plus lent est une fois par semaine |
| Tous les N jours | couvre « tous les 3 jours », « toutes les 2 semaines » | systemd n'a pas d'« un jour sur N » ancré proprement ; il faut une date d'origine, et `occurrence()` devient un calcul neuf ; au-delà de 7 jours, le permis (9 jours) expire entre deux occurrences et l'alarme « silencieuse » (8 jours) sonne à tort ; une preuve de plus de 21 jours devient « vieillissante » |
| Une expression cron | tout | trop large pour une garde : deux syntaxes à traduire (cron vers `OnCalendar`, cron vers la Recurrence), plusieurs heures par jour possibles, donc un plafond plus dur à juger |
| Une heure par jour (mardi 19:00, vendredi 07:00) | souple | la Recurrence d'une Logic App applique ses heures à **tous** ses jours (`hours` × `minutes` pour chaque `weekDays`) : il faudrait un déclencheur par jour, et `autostart_at` lit aujourd'hui un seul déclencheur ; la garde des 23:00 se juge jour par jour |

**Recommandée : des jours de la semaine et une heure UTC.** C'est la plus simple qui couvre « pour moi
ou un autre utilisateur ». Elle va d'une fois à sept fois par semaine, et chaque utilisateur choisit
ses jours et son heure.

Règles de lecture proposées :
- `DAYS` : des jours en trois lettres (`mon` … `sun`), séparés par des virgules, sans doublon, au
  moins un. Ils sont rangés dans l'ordre de la semaine à l'écriture : deux armements au même rythme
  écrivent le même `armed.json`.
- `AT` : `HH:MM` sur 24 h, UTC, comme `schedule.at` aujourd'hui.

---

## 5. Le plafond dans l'image

Le plafond ne dit pas le rythme. Il borne tout rythme armé, même faux. Il vit dans le code de
l'image, et `scheduled_drill` le juge à chaque occurrence. Il borne le minuteur, pas root sur
Orodruin (« En bref »).

| Garde | Aujourd'hui | Proposé |
|---|---|---|
| Écart minimum entre deux occurrences jouées (`MIN_GAP_S`, `too_soon`) | 6 jours | **23 h** |
| Nombre d'occurrences par semaine | 1 (par `MIN_GAP_S`) | **au plus 7**, une par jour (Q-R3 : un plafond plus bas, par exemple 3, est possible) |
| Fenêtre autour du créneau (`WINDOW_S`, `off_schedule`) | 30 min après l'heure du jour du drill | 30 min après l'heure, **un jour armé seulement** |
| Un créneau joué deux fois | impossible par `MIN_GAP_S` | refusé par **`already_played`** : le champ `occurrence` du registre comparé au créneau ; l'écart de 23 h (`too_soon`) le couvre en plus (DRL2d) |
| La fenêtre, revérifiée sous le verrou | — | **`off_schedule`** : une seule lecture de l'horloge, une fois le verrou pris, sert la fenêtre, les 23 h et l'heure écrite au registre ; une occurrence ne s'inscrit jamais hors de la fenêtre de son créneau (DRL2d) |
| La garde des 23:00 (`shutdown_guard`) | sur le jour du drill | la même, une fois : l'heure est la même tous les jours, et l'extinction aussi |
| `RuntimeMaxSec` (3600 s), `TimeoutStopSec` (120 s) | par occurrence | inchangés |
| Le rythme lui-même, à la lecture de l'armement | — | des jours valides, sans doublon ; une heure valide ; refusé sinon (`disarmed`, la raison dite) |

**Pourquoi 23 h.** Deux créneaux voisins (lundi et mardi à 19:00) sont à 24 h l'un de l'autre. Une
occurrence peut jouer jusqu'à 30 min après son heure (`WINDOW_S`), et la suivante partir à l'heure
pile (`AccuracySec=1min`). Leur écart réel vaut donc au moins 23 h 29. Avec 23 h, il reste près
d'une demi-heure de marge : deux occurrences restent à 23 h d'écart au moins, et un créneau n'est
jamais rejoué.

**La garde des 23:00.** Orodruin et la cible s'éteignent chaque jour à 23:00 UTC. L'heure étant la
même tous les jours, `shutdown_guard` se juge une seule fois : elle refuse une heure dont le budget
déclaré (`max_run_s`) traverse 23:00, et avertit si seule la borne du service la traverse. L'armement
la juge (c'est son rôle aujourd'hui). L'image n'a pas à la refaire : une occurrence coupée par
l'extinction est un échec dit, pas une boucle.

**Ce que vaut le registre.** `runs/orodruin/drills/played.jsonl` reste la mémoire des occurrences
jouées, écrite sous le verrou, avant le jugement. Il ne déduit rien du rythme : il dit seulement
quand la dernière occurrence a joué. Deux gardes le lisent :
- **le créneau déjà joué** (`already_played`), face au champ `occurrence` : une ligne pour ce
  créneau, et l'occurrence refuse. C'est la garde qui tient « un créneau joue une fois », même si un
  rythme plus serré venait un jour ;
- l'écart minimum (`too_soon`), face à la dernière date jouée, comme aujourd'hui. Il couvre aussi le
  créneau rejoué, en plus, et seul pour une ligne sans `occurrence` (écrite à la main, par exemple).

Un `occurrence` présent mais illisible (vide, `null`, un nombre, un texte qui n'est pas une heure)
rend le registre illisible : l'occurrence refuse (`too_soon`), elle ne le lit jamais comme absent
(DRL2d). Une ligne sans la clé joue comme avant.

Le registre ne dépend pas du rythme armé : un réarmement à un autre rythme ne le vide pas. Si
l'opérateur arme lundi soir un rythme qui joue mardi 19:00, et qu'une occurrence a joué lundi à
21:00, celle de mardi refuse (`too_soon`, 22 h d'écart). C'est voulu : le plafond tient quel que
soit l'armement.

**Une limite** : « une par jour » se lit comme 23 h d'écart, pas comme un jour civil ; après un
réarmement à une autre heure (`at=00:00` joué, puis réarmé `at=23:30`), deux occurrences peuvent
tomber le même jour UTC, à plus de 23 h d'écart. L'extinction de 23:00, que l'armement juge depuis
DRL2b (`shutdown_guard`), le rend presque inatteignable, pas inatteignable : elle refuse toute heure
de 23:00 à 23:20 (le réveil, l'heure moins 20 min, précède l'extinction, et le budget la passe) ;
une heure après 23:20 est réveillée après l'extinction et reste armable. Il faut alors deux
gestes de Jonathan : une occurrence jouée avant 01:00, puis un réarmement à une heure après 23:20
le même jour.

---

## 6. La Logic App

### 6.1 Ce que permet le modèle ARM de DRL1c

`infra/orodruin/drill_autostart.json` déclare un seul déclencheur `Recurrence` : `frequency: Week`,
`interval: 1`, `timeZone: UTC`, `schedule: {weekDays: [<un jour>], hours: [<h>], minutes: [<m>]}`.

Le schéma de la Recurrence prend **des tableaux** : plusieurs `weekDays`, plusieurs `hours`, plusieurs
`minutes`. Les heures et les minutes s'appliquent à chaque jour. « Des jours et une heure » tient donc
dans le même déclencheur, avec `weekDays` à plusieurs valeurs. Il faut que le paramètre `weekDay`
(une chaîne aux valeurs permises) devienne `weekDays` (un tableau), et que
`drill_autostart_at` prenne une liste de jours (`"tue,fri 18:40"`).

**À mesurer au banc** (lecture de doc, donc hypothèse) :
- une Recurrence à deux jours réveille Orodruin à chacun des deux, à l'heure dite ;
- ce que rend la lecture du workflow (`GET …/workflows/<nom>`), pour que `autostart_at` lise une
  liste ;
- un réveil la veille, quand l'heure moins 20 min passe minuit (`AT=00:10` réveille à 23:50 la
  veille) : `expected_at` reporte le jour, chaque jour de la liste reculé d'un jour.

### 6.2 Qui l'écrit

| Voie | Ce qu'elle demande | Gestes à chaque changement de rythme |
|---|---|---|
| **(i) Terraform, la variable `drill_autostart_at` à liste de jours** — recommandée | rien de neuf : le module la déploie déjà. L'armement garde son refus « apply first » : il lit la Logic App et compare ses jours et son heure aux jours armés, moins 20 min | changer `drill_autostart_at` (dans le `.tfvars` de l'utilisateur), `make orodruin-plan`, `make orodruin-lock` (l'apply), puis réarmer avec `DAYS` et `AT` (l'apply remet la Logic App à `Disabled`) |
| (ii) L'armement réécrit le déclencheur, par l'identité de l'opérateur | le droit `Microsoft.Logic/workflows/write` pour l'opérateur (aujourd'hui l'armement lit, et appelle `enable` et `disable`). Un `PUT` du workflow hors de Terraform. Terraform suit le déploiement, pas le workflow : sa dérive ne se voit pas au plan (à mesurer), et le prochain redéploiement du modèle remet le rythme de la variable et l'état `Disabled` | réarmer seulement |
| (iii) Un réveil chaque jour ; l'armement choisit les jours | rien de neuf | aucun pour changer les jours, tant que l'heure (`AT`) ne change pas : le réveil est à `AT` moins 20 min, et une autre heure demande l'apply. Orodruin est allumée chaque soir pour rien : environ 4 h 20 par jour (§9). **Écartée** |

**Recommandée : (i).** Le rythme est alors écrit à deux endroits (la variable et l'armement), mais
l'armement refuse s'ils diffèrent : rien de faux ne passe sans être dit. L'opérateur n'a aucun droit
de plus. Terraform reste la seule écriture de la Logic App, comme pour toute l'infra du module. Un
autre utilisateur déploie déjà Orodruin par Terraform : c'est son `.tfvars`.

Le défaut de `drill_autostart_at` reste `"tue 18:40"`, celui de `banc-hebdo`.

---

## 7. Le permis et l'alarme d'absence

### 7.1 Le permis

- Aujourd'hui, le permis vit tant qu'une occurrence le réécrit au moins tous les 9 jours
  (`channel_retention_days`). Sans occurrence pendant 9 jours, il est supprimé, et le drill ne joue
  plus sans réarmement : fermé par défaut.
- Avec la forme du §4, le plus grand écart entre deux créneaux vaut **au plus 7 jours** (un seul jour
  armé). La rétention de 9 jours reste juste pour tout rythme : **elle ne change pas**.
- Le permis porte le rythme (`days`, `at`), pour qu'Imladris sache quand une occurrence est attendue
  (7.2). `permit_of(armed)` le recopie de l'armement. Un permis à un autre rythme que l'armement
  refuse (`permit_mismatch`).
- Une garde de cohérence, côté armement : refuser un rythme dont le plus grand écart, **plus 1 jour**,
  dépasse la rétention lue. Un jour suffit : deux réécritures du permis sont au plus à l'écart du
  rythme plus 30 min (`WINDOW_S`), et la règle ne supprime qu'un blob non réécrit depuis **plus** de
  N jours (`delete_after_days_since_modification_greater_than`, `main.tf:528`). Il reste donc
  environ 23 h 30 de marge. Avec 2 jours, la garde refuserait le drill hebdomadaire d'aujourd'hui sur une rétention de
  8 jours, que Terraform accepte (`variables.tf:66`) et qui marche.
- **Limite connue de cette marge** : elle suppose que chaque occurrence atteigne `_permit` ; une
  occurrence non réveillée, ou refusée avant `_permit`, ne réécrit pas le permis, qui expire alors
  après 9 jours sans réécriture (fermé par défaut, comme aujourd'hui).
- Avec la forme du §4, elle ne refuse jamais : le plus grand écart vaut au plus 7 jours, et la
  validation de Terraform exige une rétention d'au moins 8 (7 + 1 = 8). Elle protège une forme future
  plus lente.
- **Comment l'armement lit la rétention.** Par une sortie Terraform neuve, `channel_retention_days`,
  dans le même `terraform output -json` que le Makefile lit déjà pour `drill_autostart_id`
  (`Makefile:2484`, `drill_ops.py autostart-id`) : aucun appel à Azure, aucun droit de plus. Sortie
  absente (un module appliqué avant DRL2b) : la garde prend le plancher de la validation, 8 jours,
  que tout état appliqué respecte, et le dit. État illisible : refus, comme `unreadable` pour le
  démarrage planifié aujourd'hui.

### 7.2 Ce qu'Imladris lit pour savoir quand une occurrence était attendue

Aujourd'hui, Imladris tire l'occurrence attendue de **sa propre copie** du drill
(`drill_watch.py:300-303`). Avec A, le rythme n'est plus dans le drill : sa copie ne le connaît plus.

| Source | Écrite par | Ce qu'elle vaut |
|---|---|---|
| **Le permis** (`orodruin/drill-permit.json`) — recommandée comme source | l'opérateur, en armant ; réécrit à l'identique par Orodruin à chaque occurrence (If-Match) | le rythme armé tel que l'opérateur l'a donné |
| Le pouls (`orodruin/drill.json`) | Orodruin, et l'opérateur en armant et désarmant | le rythme publié ; recoupé avec le permis : s'ils diffèrent, `rearm_expected` (une raison neuve, `rhythm`) |
| La copie du drill d'Imladris | la release d'Imladris | le rythme par défaut seulement ; n'est plus lu pour l'attente |

**Vérifié : le rythme publié ne peut que faire alerter.** Imladris ne lance rien : il lit le canal et
juge. `scheduled_drill` n'en lit pas le pouls. L'identité d'Orodruin peut écrire le permis (elle le
réécrit à chaque occurrence). Une Orodruin compromise pourrait donc y changer le rythme. Elle ne ferait
que changer quand Imladris attend une occurrence : taire un `not_run`, ou en faire sonner un à tort.
Ce n'est pas un pouvoir neuf : elle peut déjà publier un faux statut. La session « Banc » reste le
témoin indépendant.

### 7.3 L'alarme d'absence

| Seuil | Aujourd'hui | Proposé |
|---|---|---|
| `not_run` : pas de statut après l'heure | 2 h | 2 h, inchangé (par occurrence) |
| Orodruin silencieuse (`SILENT_AFTER_S`) | 8 jours | **le plus grand écart du rythme armé, plus 1 jour** : 8 jours pour un jour par semaine (inchangé), 2 jours pour un rythme quotidien |
| `_previous` (l'occurrence d'avant) | l'occurrence moins 7 jours | le créneau armé précédent |
| `HISTORY` (les états gardés) | 12 occurrences | **par âge** : les occurrences des 90 derniers jours (12 semaines aujourd'hui, environ 90 pour un rythme quotidien), la console en montrant six |
| Le canal du drill illisible (`channel_unread`) : sa mention | 8 jours (`UNREAD_MENTION_S`, fixe) | **le même délai que le silence** : `silent_after_s` du rythme lu (le permis, sinon le fichier du drill ; jamais celui du pouls seul), 8 jours sans rythme lisible (décision du 09/12, DRL2d) |
| `rearm_expected` | `drill_changed`, `no_permit`, `fingerprint` | les mêmes, et `rhythm` (le permis et le pouls d'occurrence diffèrent), `arming_rhythm` (le pouls d'armement porte un autre rythme que son permis, DRL2d) |

Un permis absent laisse l'attente sans rythme : c'est le chemin `no_permit` d'aujourd'hui, qui dit
déjà « réarmement attendu ».

**Un désaccord se dit tout de suite** (DRL2d). Le rythme, l'empreinte ou `drill_changed` qui ne
concordent pas rendent `rearm_expected` dès le jugement qui le voit, même quand une occurrence a
joué au créneau commun aux deux rythmes. Le résultat de ce créneau n'est pas perdu : la watch le
garde dans son historique, la console le montre sous « before: » (« before: 11-17 proof »), et la
raison le dit (« — this slot's occurrence: proof (…) »). `rearm_expected` passe devant parce que
c'est le geste attendu de l'opérateur ; la preuve reste vraie et reste lisible. Les trois contrôles
se traitent de la même façon. Avant DRL2d, un désaccord ne se disait qu'au créneau suivant que seul
le permis attendait (pour le créneau du vendredi, d'un permis `tue,fri` sous un pouls `tue`).

---

## 8. Une occurrence sautée

Aujourd'hui, le créneau est marqué joué **avant** le jugement (`scheduled_drill.py:549`). Une
occurrence refusée après le verrou (`not_placed`, une cible `not_ready`) compte donc comme jouée. Il
n'y a pas de rattrapage avant la semaine suivante. Le 08/12, un `not_ready` à tort a coûté la semaine
(DRL1h, #1897, le corrige).

**Ce que le rythme change.** Le créneau suivant vient plus tôt : 3 ou 4 jours avec mardi et vendredi,
24 h avec un rythme quotidien. Un rattrapage perd l'essentiel de son intérêt.

**Recommandée : garder le choix d'aujourd'hui.** Le créneau est marqué avant le jugement, et sauté
s'il échoue. Sans rattrapage.
- Un rattrapage serait une voie de déclenchement de plus : une occurrence hors créneau armé, que le
  plafond devrait laisser passer. C'est ce que `WINDOW_S` et `too_soon` interdisent.
- Marquer après le jugement rouvrirait la boucle qu'empêche le registre : un drill qui échoue tôt
  rejouerait à chaque réveil du minuteur.
- Qui veut plus de chances choisit un rythme plus serré. C'est le réglage qu'apporte DRL2.

---

## 9. Le coût d'une occurrence de plus

Ordres de grandeur de `drill-banc.md` §5.3 (à mesurer). La deuxième colonne compte par occurrence ;
les trois dernières comptent **par semaine**, selon le rythme. Seule la ligne de l'instantané compte
autre chose : les points gardés à la fois (30 jours).

| Poste | Par occurrence | Par semaine, à une par semaine | Par semaine, à deux par semaine | Par semaine, à une par jour |
|---|---|---|---|---|
| Orodruin allumée (D2als_v6), du réveil à l'extinction de 23:00 | environ 4 h 20 avec `AT=19:00` | 4 h 20 | 8 h 40 | environ 30 h |
| La cible (gondolin, D2as_v6), si elle était éteinte | environ 4 h | 4 h | 8 h | environ 28 h |
| L'instantané que la watch déclenche, gardé 30 jours | un point à la demande | 4 à 5 à la fois | 8 à 9 à la fois | environ 30 à la fois |
| L'appel au modèle, sur Imladris | un appel, dans le budget des exercices (`EXERCISE_USD`, 5 $ par jour ; `CAMPAIGN_USD`, 2 $ par run) | 1 | 2 | 7 |
| La carte à juger, par Jonathan | une | 1 | 2 | 7 |

- **Tout le §5.3 :** moins de 10 € par mois pour une occurrence par semaine. Le coût croît à peu près
  linéairement : de l'ordre de 20 € par mois pour deux par semaine, jusqu'à 70 € pour une par jour.
  À mesurer.
- **L'heure pèse aussi.** Orodruin reste allumée du réveil (`AT` moins 20 min) à l'extinction de
  23:00. `AT=09:00` la garde allumée 14 h 20 par occurrence, contre 4 h 20 à 19:00. L'armement le dit
  (une ligne « Orodruin up ~N h per occurrence »), sans refuser : c'est un coût, pas une garde.
- **À mesurer :** combien de points de sauvegarde à la demande Azure Backup accepte par jour et par
  élément protégé, avant un rythme quotidien ; l'effet de 30 points gardés sur le coût du coffre.
- **La carte à juger** est le vrai coût humain : sept par semaine, c'est sept verdicts à donner.

---

## 10. La console

**Ce qu'elle montre** (Dagorlad, la ligne du drill, et l'aperçu) :
- le rythme armé, lu dans le permis par la watch (« tue, fri 19:00 UTC ») ;
- la dernière occurrence, son état, et la prochaine ;
- l'écart au plafond, quand il compte : « next allowed after … » si un réarmement récent fait
  refuser le prochain créneau (`too_soon`) ;
- le libellé « DRILL » au lieu de « WEEKLY DRILL » (« from the drill » sur la tuile de la dernière
  preuve).

**Ce qu'elle ne fait jamais** : écrire sur Orodruin, dans l'armement ou dans le permis. Elle n'a pas
de bouton pour régler le rythme. Orodruin n'écoute rien (§3, C).

**Comment un autre utilisateur règle son rythme :**
- aujourd'hui et après DRL2 : la commande d'armement, depuis son poste, avec `DAYS` et `AT`. La
  console peut afficher la commande à copier, avec les jours et l'heure choisis, et dire que c'est
  au terminal qu'elle se lance ;
- plus tard (Q-R7) : une demande signée (FS1) ne peut pas atteindre Orodruin, pour la raison du §3.
  Une demande « réglée dans la console » resterait une commande à lancer par l'opérateur. Ce n'est
  pas un lot de la 0.8.

---

## 11. Les questions à Jonathan

### Décisions (08/12, ~21:50 UTC)

Jonathan a répondu aux sept questions, chaque fois par l'option recommandée :

| Question | Décision |
|---|---|
| Q-R1 | Le rythme vit dans l'armement, borné par un plafond codé dans l'image. |
| Q-R2 | Des jours de la semaine et une heure UTC commune (`DAYS=tue,fri AT=19:00`), d'une à sept fois par semaine ; rien de plus lent qu'une fois par semaine. |
| Q-R3 | Au plus une occurrence par jour : 23 h d'écart au moins, un créneau jamais joué deux fois, jugé à chaque occurrence. |
| Q-R4 | Le rythme du fichier du drill (`banc-hebdo.yaml`, mardi 19:00) est le rythme par défaut ; `DAYS` et `AT` omis, l'armement le prend ; un `armed.json` ou un permis de DRL1, sans rythme, se lit à ce rythme. |
| Q-R5 | Terraform écrit la Logic App, par `drill_autostart_at` à liste de jours (DRL2b). |
| Q-R6 | Pas de rattrapage : le créneau sauté compte comme joué. |
| Q-R7 | La console montre seulement (DRL2c). |

### Décision (09/12, ~08:03 UTC) : la mention du canal illisible

« Suivre le rythme armé » (l'option recommandée). La mention de `channel_unread` vient au délai de
`silent_after_s` du rythme que la watch lit (le permis, sinon le fichier du drill ; jamais le pouls
seul) : 8 jours pour mardi seul (comme DRL1), 5 jours pour `tue,fri`, 2 jours pour tous les jours.
`UNREAD_MENTION_S` disparaît ; sans rythme lisible, le délai reste `SILENT_AFTER_S` (8 jours). Fait
par DRL2d.

Les questions suivent telles qu'elles ont été posées.

Dans l'ordre où elles se posent : chacune suppose la réponse recommandée aux précédentes.

### Q-R1 — Où vit le rythme ?

**Ce qu'on sait.** Trois entrées décident d'une occurrence (l'image, l'armement, l'horloge). Le
rythme doit vivre dans l'une d'elles. Seul l'opérateur écrit l'armement. Orodruin n'écoute rien : la
console ne peut l'atteindre que par le canal, qui ne fait que refuser.

**Options :**
1. **Dans l'armement, borné par un plafond dans l'image (recommandée).** Le rythme se donne à
   `make orodruin-drill-arm … DAYS=tue,fri AT=19:00`. Moi ou un autre utilisateur, sans PR ni
   image. Changer de rythme, c'est un apply de la Logic App (Q-R5), puis le réarmement.
2. **Dans le fichier du drill.** Chaque changement demande une PR, une release, l'image et un
   réarmement. Un autre utilisateur ne peut pas régler son rythme sans une PR au dépôt public.
3. **Dans la console ou la configuration de l'instance.** Le canal deviendrait une entrée qui décide :
   la frontière 10 tombe. Écartée, sauf à passer par l'armement, ce qui revient à l'option 1.

### Q-R2 — Sous quelle forme ?

**Ce qu'on sait.** systemd prend tels quels des jours de la semaine avec une heure commune. La Logic
App aussi, d'après le schéma de sa Recurrence : c'est à mesurer au banc (§6.1). Avec une seule heure, la garde des 23:00 se juge une fois. Le plus grand écart vaut au plus
7 jours : le permis (9 jours) et l'alarme « silencieuse » (8 jours) restent justes.

**Options :**
1. **Des jours de la semaine et une heure UTC, la même pour tous (recommandée).** `DAYS=tue,fri
   AT=19:00`. D'une fois à sept fois par semaine. Rien de plus lent qu'une fois par semaine.
2. **Tous les N jours.** Couvre « toutes les deux semaines ». Il faut un calcul d'occurrence neuf et
   une date d'origine. Au-delà de 7 jours, le permis, la rétention du canal et l'alarme
   « silencieuse » doivent grandir, et la preuve vieillit.
3. **Une expression cron.** Il faut deux traductions (vers systemd et vers la Logic App) et un plafond
   plus dur à juger.
4. **Une heure par jour.** Il faut un déclencheur de Logic App par jour, et une garde des 23:00 jour
   par jour.

### Q-R3 — Quel plafond dans l'image ?

**Ce qu'on sait.** Le plafond borne tout armement, même faux : le minuteur ne joue jamais au-delà.
Il ne borne pas root sur Orodruin, qui lance déjà tout injecteur sous le contrat. L'image le juge à
chaque occurrence. Aujourd'hui, c'est une occurrence en 6 jours. Une occurrence par jour tient dans le
budget du modèle (5 $ par jour pour les exercices). Coût : environ 10 € par mois par occurrence
hebdomadaire, et une carte à juger chacune.

**Options :**
1. **Au plus une par jour : un écart d'au moins 23 h, un créneau jamais joué deux fois
   (recommandée).** Le rythme quotidien est permis. Le pire armement joue une fois par jour.
2. **Au plus une par jour, et au plus N par semaine** (par exemple 3). Le pire armement joue trois
   fois par semaine. Un rythme de quatre jours ou plus est refusé à l'armement et par l'image.
3. **Garder une par semaine.** Seul le jour et l'heure se règlent. Le besoin « configurer le rythme »
   n'est couvert qu'à moitié.

### Q-R4 — Que devient le rythme du fichier du drill ?

**Ce qu'on sait.** `drills/banc-hebdo.yaml` porte `day: tue`, `at: "19:00"`. Il est dans l'empreinte
du drill. Un armement d'aujourd'hui (`armed.json` sans rythme) reste sur Orodruin jusqu'au
réarmement. **Un réarmement viendra de toute façon** : le modèle de la Logic App change (`weekDays`
en tableau, DRL2b), et le prochain `orodruin-lock`, quel qu'il soit, le redéploie et remet la Logic
App à `Disabled` (§12, geste 4). Les deux options ne diffèrent donc pas par le réarmement, mais par
le moment où il devient obligatoire, et par le nombre de sources du rythme.

**Options :**
1. **Il devient le rythme par défaut (recommandée).** `DAYS` et `AT` omis, l'armement prend celui du
   fichier, et l'écrit en clair dans `armed.json` et le permis. Un `armed.json` de DRL1, sans rythme,
   se lit comme armé au rythme du fichier : la nouvelle image ne casse pas le mardi déjà armé. Il
   joue jusqu'à l'apply de la Logic App, que Jonathan place quand il veut, suivi du réarmement. Deux
   sources : le fichier par défaut, l'armement qui l'écrit toujours en clair.
2. **Il est retiré : `DAYS` et `AT` deviennent obligatoires à l'armement.** Une seule source. Mais
   l'empreinte du drill change (`drill_changed`), et la nouvelle image refuse l'armement en place dès
   qu'elle est sur Orodruin : l'image et le réarmement se font avant le prochain créneau (le même
   jour, au plus simple ; l'apply juste avant, pour ne réarmer qu'une fois), sinon le mardi saute. Le réarmement lui-même est le même qu'avec
   l'option 1.

### Q-R5 — Qui écrit la Logic App ?

**Ce qu'on sait.** La Logic App réveille Orodruin 20 min avant le créneau. Son modèle ARM prend
plusieurs jours dans un seul déclencheur (à mesurer au banc). Aujourd'hui Terraform l'écrit, et
l'armement l'active ou la désactive seulement. Un apply qui la touche la remet à `Disabled`.

**Options :**
1. **Terraform, par la variable `drill_autostart_at` à liste de jours (recommandée).** Changer les
   jours, c'est un plan, un apply, puis le réarmement. L'armement refuse « apply first » si la Logic
   App ne réveille pas aux jours armés. Aucun droit de plus. Changer seulement l'heure, sans les
   jours, demande aussi l'apply.
2. **L'armement réécrit le déclencheur, par l'identité de l'opérateur.** Un seul geste. Il faut le
   droit `workflows/write`, un `PUT` hors de Terraform, et le prochain redéploiement efface le rythme
   (dérive à mesurer).
3. **Un réveil chaque jour, l'armement choisit les jours.** Aucun apply pour changer les jours, tant
   que l'heure (`AT`) ne change pas : une autre heure déplace le réveil, donc demande l'apply.
   Orodruin est allumée environ 4 h 20 chaque soir pour rien. Écartée.

### Q-R6 — Une occurrence sautée : rattrapée ou non ?

**Ce qu'on sait.** Le créneau est marqué joué avant le jugement. Une occurrence qui échoue tôt ne
rejoue donc pas. Le 08/12, un `not_ready` à tort a coûté la semaine (DRL1h, #1897, le corrige). Avec un
rythme plus serré, le créneau suivant vient en 1 à 4 jours.

**Options :**
1. **Pas de rattrapage : le créneau sauté compte comme joué (recommandée).** Aucune voie de
   déclenchement de plus. Qui veut plus de chances arme plus de jours.
2. **Un rattrapage le lendemain, à la même heure.** Il faut un créneau hors rythme, que le plafond
   devra laisser passer, et un état « à rattraper » dans le registre. C'est une voie de plus à
   prouver.
3. **Marquer le créneau après le jugement.** Un drill qui échoue tôt rejouerait à chaque réveil, et
   le registre ne serait plus une garde. Écartée.

### Q-R7 — La console règle-t-elle un jour le rythme ?

**Ce qu'on sait.** Orodruin n'écoute rien. Une demande signée (FS1) passe par le canal, qui ne fait
que refuser. Tout réglage finit par la commande d'armement.

**Options :**
1. **La console montre seulement : le rythme, la prochaine occurrence, l'écart au plafond, et la
   commande d'armement à copier (recommandée).** Le lot DRL2c.
2. **Une page de réglage qui prépare la commande** (des cases pour les jours, un champ pour l'heure,
   le coût estimé). Elle n'écrit toujours rien. C'est un lot console de plus, après DRL2c.
3. **Un réglage écrit depuis la console.** Il faudrait qu'Orodruin lise le canal pour décider.
   Écartée : la frontière 10 tombe.

---

## 12. Les lots de code qui suivent

Les ID `DRL2a`, `DRL2b`, `DRL2c` sont libres (`git grep` du 08/12 dans `scripts/mutants/`,
`changes/`, `CHANGELOG.md`, `docs/manuel/modules.yaml` : aucun `DRL2`). Ils supposent les réponses
recommandées. Une autre réponse change le lot qu'elle touche. Chaque lot a ses tests et ses mutants
(une plage à demander à l'Orchestre), et met à jour `drill-banc.md` (§2.1, §2.4, §3.1, §5, §6.1),
`orodruin-contract.md` et la frontière 10 du modèle de menace.

```
DRL2a (l'image : le rythme armé, le plafond)
   ├──▶ DRL2b (l'armement, la Logic App, le Makefile)
   └──▶ DRL2c (Imladris et la console)
```

### DRL2a — l'image lit le rythme dans l'armement, et le borne

- `eregion_core/drill.py` : `Schedule` porte des jours (`days`) et une heure ; `occurrence()` et
  `next()` parcourent les jours armés ; `on_calendar()` les liste ; le rythme du fichier devient le
  défaut (Q-R4).
- `eregion_core/drill_arming.py` : `ARMED_FIELDS` et `PERMIT_FIELDS` gagnent `days` et `at` ;
  `PULSE_FIELDS` les publie ; un `armed.json` ou un permis de DRL1, sans rythme, se lit au rythme
  du fichier.
- `eregion_core/scheduled_drill.py` : `planned` tiré du rythme armé ; `MIN_GAP_S` à 23 h ; le
  créneau déjà joué (champ `occurrence` du registre) ; le rythme jugé face au plafond ; les messages
  sans « week » ; `fingerprint` et `check`.
- Le plafond en constantes de l'image, ses refus nommés, et des mutants qui l'affaiblissent (l'écart,
  le créneau rejoué, le rythme hors plafond, un permis au rythme différent).

**Fait (DRL2a, #1909).** Ce qui diffère du plan ci-dessus :
- `days` et `at` ne s'ajoutent pas à `ARMED_FIELDS` ni à `PERMIT_FIELDS` : ce sont deux champs
  facultatifs (`RHYTHM_FIELDS`), tous les deux ou aucun, pour qu'un document de DRL1 se lise
  encore (Q-R4).
- Le pouls ne les publie pas à plat, car son champ `at` est déjà son heure : il porte un objet
  `rhythm` (`{"days": [...], "at": "HH:MM"}`), absent quand l'armement n'a pas de rythme.
- Un créneau déjà inscrit au registre refuse sous le code `already_played`, distinct de
  `too_soon` (écart de moins de 23 h, ou registre illisible).
- `fingerprint` garde `day` et ajoute `days`. `check` prend `--days` et `--at`.
- Le plafond est `drill.read_rhythm` (au plus `MAX_DAYS_PER_WEEK` = 7 jours, chacun une fois, dans
  l'ordre de la semaine, et une heure `HH:MM`) avec `MIN_GAP_S` = 23 h, dans `scheduled_drill`.

### DRL2b — l'armement donne le rythme, la Logic App le suit

- `Makefile` : `DAYS` et `AT` sur la ligne de commande seulement (`ORO_DRILL_ORIGIN` les ajoute).
- `infra/orodruin/drill_ops.py` : lire `DAYS` et `AT` ; les écrire dans `armed.json` et le permis ;
  `autostart_at` lit plusieurs jours ; `expected_at` les recule de 20 min ; `shutdown_guard` une
  fois ; l'`OnCalendar` à plusieurs jours ; la ligne de coût (§9) ; la garde du permis face à la
  rétention (§7.1).
- `infra/orodruin/drill_autostart.json`, `drill_autostart.tf`, `variables.tf` : `weekDays` en
  tableau, `drill_autostart_at` à liste de jours (`"tue,fri 18:40"`), défaut `"tue 18:40"`.
- `infra/orodruin/outputs.tf` : la sortie `channel_retention_days`, que le Makefile passe à
  l'armement (§7.1).
- `infra/orodruin/README.md`, `docs/operations.md` : la commande et ses deux variables.
- `check` à blanc dit le rythme de l'armement : sans `--days`, `scheduled_drill check` dit celui du
  fichier, même quand `armed.json` en porte un autre, et `drill_ops.py` ne lui passe que
  `--targets`. Lui passer `--days` et `--at` lus dans l'armement, ou faire lire `armed.json` à
  `check` (relevé à la relecture de DRL2a).
- À mesurer au banc, avant de dire que ça marche : la Recurrence à deux jours (§6.1).

**Fait (DRL2b, #1910).** Ce qui diffère du plan ci-dessus, ou le précise :
- `DAYS` et `AT` vont ensemble, pour l'armement comme pour le check : l'un sans l'autre est refusé
  (« both, or neither »). Hors du plafond de l'image, le refus est celui de `drill.read_rhythm` (ou
  de `drill_arming.parse_days`), mot pour mot, avant toute écriture. Sans eux, l'armement de DRL1
  tel quel : ni rythme dans `armed.json`, ni dans le permis, ni dans le pouls.
- Le check passe `--days` et `--at` au check de l'image : ceux donnés, sinon ceux de `armed.json`
  quand il arme le même drill (l'armement d'un autre drill ne lui passe rien), et rien sans rythme
  (une image d'avant DRL2a se vérifie encore). Il dit le rythme jugé et d'où il vient (« given: DAYS=,
  AT= », « the arming's », « the drill file's »).
- À l'armement, la raison d'un rythme hors plafond vient du `read_rhythm` de la copie de l'opérateur ;
  le check, lui, interroge l'image. Si les deux divergent, le défaut reste fermé : l'image refuse
  ensuite chaque occurrence (`disarmed`, sa raison dite), et le check le dit avant.
- Les unités systemd gardent leur texte de DRL1 (« the drill of the week ») : sans `DAYS`, rien de ce
  que l'armement écrit ne change.
- Le désarmement ne lit ni `DAYS`, ni `AT`, ni `RETENTION` : une variable exportée dans le shell ne
  l'arrête jamais (M6157). Sa garde d'origine gardait encore `DRILL` et `TARGETS`, qu'il ne lit pas non
  plus : DRL2e la retire (plus bas).
- Une image d'avant DRL2a (son empreinte sans `days`) refuse un rythme : `make orodruin-push`
  d'abord. Sans rythme, elle s'arme comme avant.
- « apply first » dit la valeur à poser : `drill_autostart_at = "tue,fri 18:40"`.
- `shutdown_guard` juge l'heure une fois, sur un mardi : l'heure est la même chaque jour armé, et
  l'extinction a lieu chaque jour.
- La rétention : `RETENTION=<jours>` sur la ligne de commande quand l'état Terraform ne se lit pas,
  comme `AUTOSTART=`. Sortie absente (un module d'avant DRL2b) : jugée au plancher de 8 jours, et dit.
  DRL2b laissait `RETENTION=` passer devant la sortie lue, et disait « une valeur fausse ne peut que
  fermer » : elle fermait sans le dire. Une valeur trop haute armait un permis que le canal supprimait
  avant le créneau suivant, et l'occurrence refusait (`no_permit`) sans que l'armement l'ait dit.
  DRL2e met la sortie d'abord (plus bas).
- Le coût se dit à l'armement et au check (« · cost: Orodruin up ~4 h 20 per occurrence … »),
  jamais un refus.
- Le paramètre ARM `weekDay` devient `weekDays` (un tableau, ses valeurs permises sur chaque
  élément) : le modèle change, donc le prochain `orodruin-lock` redéploie la Logic App et la remet
  `Disabled` (geste 4, plus bas). `drill_autostart_at` gagne une seconde validation : chaque jour une
  fois.
- À mesurer au banc, toujours : la Recurrence à deux jours (§6.1), et les valeurs permises d'un
  paramètre `Array` jugées élément par élément (lecture de la doc d'ARM : une hypothèse). Le test
  Terraform du module ne fait qu'un plan.
- Mutants M6147–M6151 et M6157. M5899 (DRL1c) suit la nouvelle validation de `drill_autostart_at`.

### DRL2c — Imladris et la console suivent le rythme armé

- `glorfindel/drill_watch.py` : le rythme lu dans le permis, recoupé avec le pouls (`rearm_expected`,
  raison `rhythm`) ; `occurrence`, `next` et `_previous` par le rythme ; `SILENT_AFTER_S` = le plus
  grand écart + 1 jour ; `HISTORY` par âge (90 jours).
- Les lecteurs d'Imladris acceptent le pouls et le permis de DRL1 et ceux de DRL2 : Imladris est mis
  à jour avant Orodruin (gestes 1 puis 2, plus bas).
- `eregion_console/api.py` (`/api/dagorlad/drill`), `static/dagorlad.js`, `static/overview.js` : le
  rythme, la prochaine occurrence, l'écart au plafond ; « DRILL » au lieu de « WEEKLY DRILL ».
- `glorfindel/bot.py`, et `drill_watch.bot_message` : les textes du fil du drill.

**Fait (DRL2c, #1911).** Ce qui diffère du plan ci-dessus :
- Le rythme suivi est celui du permis ; sans rythme dans le permis, celui du fichier ; sans permis
  listé, celui du fichier aussi (« réarmement attendu », `no_permit`), jamais celui du pouls seul. Le
  verdict le porte (`rhythm` : `days`, `at`, `from` = `permit` ou `file`).
- Le recoupement avec le pouls tolère le pouls de l'armement sans rythme : `drill_ops.py` écrit le
  pouls d'armement sans `last` depuis DRL1, et sans `rhythm` jusqu'à DRL2b ; depuis DRL2b, il porte
  `rhythm` quand l'armement en porte un, et le recoupement le tient à celui du permis (un autre
  rythme : `rearm_expected`, raison `arming_rhythm` depuis DRL2d, jamais celle d'un pouls
  d'occurrence). Un pouls qui dit une occurrence sans rythme, sous
  un permis qui en porte un, est « réarmement attendu » (`rhythm`) ; un pouls dont le rythme n'est pas
  celui du permis aussi. Une occurrence déjà dite par le pouls reste jugée (son état d'abord).
- `SILENT_AFTER_S` reste la constante de DRL1 (8 jours) ; `silent_after_s(schedule)` donne le plus
  grand écart du rythme plus un jour (5 jours pour mardi et vendredi, 2 pour chaque jour).
  `UNREAD_MENTION_S` (le canal illisible, avec mention) restait à 8 jours ; DRL2d le retire : la
  mention suit `silent_after_s` du rythme lu (décision du 09/12, §11).
- `HISTORY` (12) devient `HISTORY_DAYS` (90) ; l'API en montre toujours les six derniers.
- « L'écart au plafond » se dit « next allowed after … » : quand le prochain créneau vient moins de
  23 h 30 (`MIN_GAP_S` + la fenêtre) après le dernier créneau marqué joué (l'historique d'Imladris ou
  le dernier mot du pouls), le moment à partir duquel l'image jouera. C'est une borne prudente, tirée
  de l'heure planifiée (`allowed` = créneau + `WINDOW_S` + `MIN_GAP_S`) : le `too_soon` de l'image
  compte 23 h depuis l'heure jouée, et peut permettre un peu plus tôt. Depuis DRL2d, la marque
  « créneau joué » se garde à part du dernier verdict du créneau (`marked` dans l'historique) : un
  refus `already_played` du même créneau ne l'efface plus. Les constantes de l'image sont
  recopiées dans `drill_watch` (un composant n'importe pas le runner d'Orodruin), un test les tient
  égales.
- `already_played` est dit avec mention (`REFUSED_MENTION`), comme `too_soon`.
- La console montre aussi le rythme suivi (« armed » ou « the drill file's ») et les commandes
  à copier (`make orodruin-drill-check … DAYS=… AT=…`, puis `make orodruin-drill-arm` ; depuis DRL2f,
  l'apply de la Logic App entre les deux pour un autre rythme, et le même rythme sous
  `rearm_expected` seulement, le check disant si l'apply vient d'abord : plus bas, « DRL2f » et
  « DRL2g »), au rythme suivi,
  `TARGETS=VM_NAME` à remplir : Imladris ne connaît pas les cibles (`<vm>` jusqu'à DRL2d, qu'un
  zsh lisait comme une redirection). Aucun champ, aucun bouton qui arme,
  aucune route qui écrit (Q-R7). Les noms `weeklyLine`, `#weekly` et `weekly_drill()` restent.
- Le bot dit le rythme armé à côté de la prochaine occurrence ; au rythme du fichier, son texte est
  celui de DRL1. `bot.py` ne change que ses commentaires.
- Les lecteurs (`eregion_core/drill_arming.py`) lisaient déjà les deux formes depuis DRL2a : DRL2c
  le prouve par le tirage du canal, sans y toucher.

DRL2b et DRL2c peuvent partir ensemble après DRL2a. Tous trois dans la même release : une image
d'Orodruin qui lit le rythme sans Imladris pour le suivre laisserait l'alarme d'absence sur la
semaine (fausses alertes `not_run` les jours armés hors mardi).

### DRL2d — les restes (#1915)

**Fait.** Ce que les relectures croisées de DRL2a à DRL2c ont relevé :
- l'image : un `occurrence` illisible au registre ferme ; la fenêtre revérifiée sous le verrou, une
  seule lecture de l'horloge pour la fenêtre, les 23 h et l'heure inscrite ; un jour vide dans `DAYS`
  refusé, dit (§5) ;
- Imladris : un désaccord dit dès le créneau commun, le résultat du créneau gardé (§7.3) ;
  `arming_rhythm` ; la marque d'`allowed` gardée à part (`marked`) ; l'historique jamais tenu vers
  le futur ; le canal illisible mentionné au délai du silence du rythme (§11, décision du 09/12) ;
- la console : `TARGETS=VM_NAME` dans les commandes à copier, qui se collent telles quelles dans zsh.
- Mutants M6158–M6160, M6384–M6385, M7696–M7700. Rien ne change pour Jonathan : les gestes
  ci-dessous restent les mêmes.

### DRL2e — l'armement et le désarmement, durcis

**Fait (DRL2e, #1916)**, avant le premier réarmement à deux jours (relecture croisée de DRL2b) :
- **Le désarmement ne lit ni `DRILL` ni `TARGETS`**, ni le rythme, ni la rétention : aucune ne l'arrête.
  `make orodruin-drill-disarm TARGETS=all`, un `DRILL=` qui n'est pas un nom, `DRILL` ou `TARGETS`
  exportés dans le shell : le permis est retiré, le démarrage planifié coupé, le minuteur arrêté. Le
  Makefile ne lui passe plus ces variables et ne lui garde plus leur origine ; `drill_ops.py disarm`
  ne les valide plus (M7691 ; M6157 suit : son mutant redonne la garde de l'armement au désarmement).
- **Un armement qui échoue après l'écriture d'`armed.json`** arrête le minuteur (`systemctl disable
  --now eregion-drill.timer`) avant de dire l'armement partiel, puis la commande du désarmement.
  C'est le cas d'un réarmement de DRL1 à `DAYS=tue,fri AT=19:00` dont le permis prend un 403 :
  l'ancien minuteur tournait sur un `armed.json` neuf et un permis ancien. L'image refusait déjà
  (`permit_mismatch`), le minuteur arrêté ne la lance plus du tout. Si l'arrêt échoue, c'est dit
  après le premier échec, jamais à sa place (« the timer not stopped: … make orodruin-drill-disarm
  now »). L'ordre des pas ne change pas ; un échec de l'écriture d'`armed.json` lui-même laisse
  l'armement précédent entier (son écriture passe par un renommage), minuteur compris (M7692). Deux
  cas limites restent : une connexion perdue juste après le renommage fait voir un échec à ce pas,
  qui n'arrête pas le minuteur, et laisse l'`armed.json` neuf à côté de l'ancien minuteur et de
  l'ancien permis (l'image refuse, `permit_mismatch`, et la sortie donne la commande du
  désarmement) ; un Ctrl-C en plein armement n'arrête rien non plus (`KeyboardInterrupt`) :
  `make orodruin-drill-disarm`, ou réarmer. Arrêter le minuteur à ce pas casserait l'armement
  précédent quand l'écriture a vraiment échoué, sans pouvoir distinguer les deux.
- **La rétention : la sortie d'abord.** Le Makefile passe la sortie `channel_retention_days` lue
  (`DRILL_RETENTION`) et `RETENTION=` à part (`DRILL_RETENTION_GIVEN`) ; `retention_guard` ne prend
  `RETENTION=` que si l'état Terraform ne se lit pas. L'état lu, un `RETENTION=` différent est dit
  (« not taken »), jamais jugé : sortie à 7 jours et `RETENTION=999999999999999999`, un rythme
  hebdomadaire est refusé (M7693). Une valeur en chiffres non ASCII (`RETENTION=²`, que
  `str.isdigit` accepte et `int` non) est refusée avec la raison de `RETENTION=0`, jamais une
  exception (M7694).
- **`MAKEFLAGS` exporté.** Un `MAKEFLAGS='-- DAYS=tue,fri AT=19:00'` exporté dans le shell donne ses
  affectations à make comme si elles étaient tapées (`$(origin)` dit « command line ») : la garde
  d'origine ne le voyait pas. GNU Make lit aussi `GNUMAKEFLAGS`, de la même façon. La garde du check
  et de l'armement lit maintenant l'environnement que make a reçu (`/proc/<pid de make>/environ`) et
  refuse si son `MAKEFLAGS` ou son `GNUMAKEFLAGS` porte l'une de `DRILL`,
  `TARGETS`, `DAYS`, `AT`, `RETENTION` (depuis DRL2f, une affectation : plus bas). Elle laisse passer un `MAKEFLAGS` de drapeaux seuls (`-s`,
  `-j2`), `make -C`, `make -n` (rien n'est exécuté). Ses limites, écrites dans le Makefile : Linux
  seulement (sans `/proc`, elle ne voit rien et laisse passer) ; un make appelé par un autre make
  (`MAKELEVEL` > 0) n'est pas jugé, son `MAKEFLAGS` venant de son parent, et un `MAKELEVEL` exporté
  dans le shell la désactive de même : make ne distingue pas les deux. Le désarmement n'en lit
  aucune.
- Les gardes d'origine et le message de l'armement sont en anglais (S8 abaissé), et l'aide comme les
  refus donnent le gabarit `TARGETS=VM_NAME` : zsh lit `<vm>` comme une redirection. La watch et la
  console, c'est DRL2d.
- `weekDays` déclaré `Array` est vérifié dans le modèle lu (`tests/unit/test_drill_autostart.py` :
  chaque valeur rendue au modèle est jugée contre la déclaration de son paramètre) et dans le
  `template_content` planifié (`drill_autostart.tftest.hcl`) ; déclaré `String`, les deux échouent
  (M7695).
- Sans `DAYS`, l'armement reste celui de DRL1, à l'octet : `armed.json`, les deux unités, le permis
  et le pouls, à horloge fixe, ont les empreintes de ceux d'`origin/main` avant DRL2b, figées par
  `test_without_days_the_arming_writes_drl1_s_bytes` (l'empreinte du fichier du drill masquée).

### DRL2f — les mineurs du drill (#1929)

**Fait.** Ce que les relectures de DRL2c à DRL2e ont laissé :
- **Le fil du bot poste le résultat du créneau.** Sous « re-arm expected », dit dès le désaccord, le
  créneau joué encore en attente se réglait sans que le fil le dise : la clé du message (`key()`) ne
  portait que l'état et le code du réarmement. Elle porte maintenant l'état et le code du créneau
  (`slot`) une fois réglé (`OCCURRENCE_STATES`) : un message de plus quand sa preuve ou son `missed`
  arrive, jamais un par code d'attente (`status_unread`, puis `not_finished`).
- **Un `missed` sous un désaccord est rouge.** La puce de la console passe en `c-bad` (l'orange
  reste au réarmement seul) ; le bot met « ❌ missed on this slot » en tête, la mention reste celle
  du créneau (DRL2d).
- **La console dit l'apply.** Pour un autre rythme, les commandes à copier sont le check, l'apply de
  la Logic App (`make orodruin-plan`, puis `make orodruin-lock`, `drill_autostart_at` posé dans le
  `.tfvars` comme le check le dit), puis l'armement, au gabarit `TARGETS=VM_NAME` ; jamais
  `terraform` lui-même. Au même rythme, les commandes ne changent pas, à l'octet : le check puis
  l'armement (`rearm` de la réponse). La ligne qui les montre est nouvelle (« the same rhythm,
  re-armed: … ») : avant DRL2f, une seule ligne (« another rhythm … ») donnait ces deux commandes
  pour tout réarmement ; celle-ci ne se montre que sous
  `rearm_expected` (relecture r1 : sous une preuve, rien n'attend de réarmement, la ligne se lisait
  comme une consigne). Elle disait « no apply » : DRL2g la corrige, le check dit si l'apply vient
  d'abord.
- **La garde de `MAKEFLAGS`, une affectation refusée.** Une affectation venue de la ligne de commande, ou
  d'un `MAKEFLAGS` exporté, passe devant les valeurs du Makefile : `DRILL_RETENTION=999` y passait
  devant la sortie Terraform, `ORO_TF=` ou `PYTHON=` devant la commande, et `ORO_DRILL_ORIGIN=:` ou
  `MAKELEVEL=1` devant la garde elle-même (relecture r1, mesuré). La garde de `MAKEFLAGS` et
  `GNUMAKEFLAGS` exportés (DRL2e) refuse donc une affectation qu'ils portent — un nom qui finit par
  un blanc échappé compris (`DRILL_RETENTION\ =999` : make en fait l'affectation de
  `DRILL_RETENTION`, ses mots `DRILL_RETENTION\` et `=999` ; relecture r2, mesuré, M5393), un saut de
  ligne (la garde lisait ligne à ligne et n'en voyait pas la suite ; elle en fait un blanc, M5394) ou un `$` (un `$(…)` dans le nom, M5395 ; relecture r3, mesuré) ;
  `DRILL_VMS=` aussi, le nom public d'`orodruin-exercise` : un refus prudent. Elle est un `override` (ni la ligne de commande, ni `MAKEFLAGS`, ni `-e` ne la remplacent) ;
  un `MAKELEVEL` n'en dispense que s'il vient de l'environnement (un vrai make récursif) ; `make -e`
  (l'environnement devant le Makefile) et `--eval` (du Makefile en plus) sont refusés, d'où qu'ils
  viennent. `make -C`, `make -n` et les drapeaux seuls passent toujours. Elle protège d'un accident ;
  contre un environnement hostile, ce n'est pas une frontière : un `MAKEFILES` exporté change le Makefile avant elle, un `SHELL=`
  ou un `MAKELEVEL=` venus de `MAKEFLAGS` entrent dans sa ligne avant son refus.
- Le test d'octets de DRL1 nomme la commande qu'il ne tient pas (une assertion, plus un
  `StopIteration`) ; la déduplication « une ligne par borne » de l'image (`_ready`, `_dropped`) est
  tenue par un test sur toute l'attente.
- Mutants M7762–M7770, M5393 (relecture r2), M5394 et M5395 (relecture r3). Rien ne change pour Jonathan : les gestes ci-dessous restent les mêmes.

### DRL2g — la garde sous `make -i`, et l'apply au même rythme (#1931)

**Fait.** Ce que la relecture croisée de DRL2f a trouvé :
- **La garde de l'armement tient sous `make -i`.** La recette du check et de l'armement avait trois
  lignes : la garde d'origine (`ORO_DRILL_ORIGIN`), puis `DRILL` et `TARGETS` exigés, puis l'appel à
  `drill_ops.py`. Sous `make -i` (tapé, ou un `i` dans un `MAKEFLAGS` ou un `GNUMAKEFLAGS` exporté),
  make ignore l'erreur d'une ligne de recette et lance la suivante : le `exit 1` de la garde était
  ignoré, et `drill_ops.py` partait avec les valeurs qu'elle refusait (un `DAYS` exporté, une
  affectation de `MAKEFLAGS`, un armement sans `TARGETS`). Le trou datait de DRL2b. Les trois sont
  maintenant une seule ligne, un seul shell : la garde, puis `DRILL` et `TARGETS`, puis l'appel, chaînés ;
  un `exit` arrête l'appel, et `make -i` ne fait que sortir en 0. Les messages, le sens et l'`override`
  restent ; le désarmement, sans garde, n'est pas touché. Mesuré sous make 4.3 (le poste) et 4.4.1 (la
  CI, l'image `python:3.12`) : avant, l'appel partait dans les quinze cas refusés ; après, aucun, et
  `-i`, `-j4`, `-k`, `-s`, `-C`, `-n` légitimes passent comme avant (M5396, M5397). Depuis MKI1
  (#1933), `make -i` est refusé à la lecture du Makefile, en tête, pour toutes les cibles, avant tout
  prérequis et tout `$(shell)` de lecture, et un `MAKEFLAGS` ou un `GNUMAKEFLAGS` affecté sur la ligne
  de commande, qui cachait `-i` à ce refus, est refusé avant lui : la ligne unique reste, défense en
  profondeur, et ses tests la mesurent sur une copie du Makefile sans ces deux blocs de tête
  (`tests/unit/test_drill_ops.py`, `_without_mki1`).
- **Au même rythme, la console ne promet plus « no apply ».** La Logic App peut ne pas réveiller
  Orodruin les jours du permis (un permis `tue,fri 19:00`, une Logic App du mardi seul) : le check
  répond alors « apply first, drill_autostart_at = … » (`drill_ops._read_start`). La console ne
  connaît pas la Logic App : la ligne du même rythme dit que le check dit si l'apply vient d'abord, et
  le nomme (`make orodruin-plan`, puis `make orodruin-lock`). Les commandes restent celles de DRL2c, à
  l'octet (M5398).
- La section DRL2f dit que l'identité à l'octet porte sur les commandes, et que la ligne qui les montre
  au même rythme est nouvelle.
- Mutants M5396–M5398. Rien ne change pour Jonathan.

### Les gestes de Jonathan, après les trois lots

Le rythme du banc ne change pas tant qu'il ne réarme pas avec `DAYS`. L'apply du geste 4 coupe
le drill jusqu'au réarmement du geste 5 : les deux se font ensemble.

1. Relire la release (porte de release, relecture Opus 5.5), puis la publier : Imladris suit par
   son CD.
2. Mettre Orodruin sur la release : `make orodruin-push REF=<la release>`. Avec Q-R4 « par défaut »,
   le mardi déjà armé continue de jouer, jusqu'à l'apply du geste 4.
3. Mettre la copie du dépôt de l'opérateur sur la release (`git fetch --tags`, puis
   `git switch --detach <la release>`). Les gestes 4 et 5 se lancent depuis elle : le plan et l'apply
   lisent son module Terraform, l'armement son `Makefile` et son `drill_ops.py`. Une copie plus
   ancienne appliquerait l'ancien modèle de la Logic App et ne connaîtrait ni `DAYS` ni `AT`.
4. Appliquer la Logic App, son plan relu : `make orodruin-plan`, puis `make orodruin-lock`. Pour
   garder le mardi, ce n'est pas nécessaire tout de suite : l'occurrence ne lit jamais la Logic App,
   et l'ancienne (`weekDays: ["Tuesday"]`, activée) continue de réveiller Orodruin. Mais le modèle
   ARM change (`weekDays` en tableau) : le prochain `orodruin-lock`, quel qu'il soit, le redéploie et
   remet la Logic App à `Disabled`. Le faire maintenant, suivi du réarmement (geste 5), plutôt qu'au
   détour d'un apply sans rapport qui couperait le drill. Pour un autre rythme, l'apply est
   nécessaire, `drill_autostart_at = "tue,fri 18:40"` dans le `.tfvars` d'abord.
5. Réarmer : `make orodruin-drill-check DRILL=banc-hebdo TARGETS=VM_NAME DAYS=tue,fri AT=19:00`, à
   blanc, puis `make orodruin-drill-arm` avec les mêmes arguments (`VM_NAME` : le nom exact de la VM
   inscrite).
6. La première occurrence au nouveau rythme : celle du minuteur, à son heure, Jonathan présent
   (`make orodruin-kill` à portée), comme pour DRL1.
7. À mesurer au banc : le réveil à chaque jour de la liste, le pouls « armed » avec son rythme, la
   ligne du drill dans la console, l'alarme `not_run` d'un jour armé hors mardi.

Pour un autre utilisateur, les mêmes gestes, sur son Orodruin, avec sa copie du dépôt sur la release
(geste 3), son `.tfvars` et ses jours.

---

## Ce que ce document ne décide pas

- Rien n'est mesuré : la Recurrence à plusieurs jours, la dérive d'un `PUT` hors de Terraform, la
  limite des sauvegardes à la demande d'Azure Backup sont des hypothèses, à prouver au banc.
- La rotation de plusieurs drills, un drill propre à un client (couche `instance`) : hors DRL2,
  comme dans `drill-banc.md`.
- Le créneau daté (BNC2, [`banc-autonome.md`](banc-autonome.md)) garde son registre à part
  (`slots.jsonl`, `already_played`) : le plafond de DRL2 s'applique au drill planifié seul, et un
  créneau ne consomme pas une occurrence du rythme.
- Orodruin éteinte juste après son occurrence, pour payer moins qu'un réveil jusqu'à 23:00 : une
  suite possible, hors DRL2.
