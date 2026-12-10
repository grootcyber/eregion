# Le drill du banc — un exercice chaque semaine, lancé par Orodruin (DRL1)

_Conception — 06/11 (DRL1, #613), relue en Opus 5.5 (06/11) et corrigée ; les décisions de Jonathan du
06/11 sont au §10. Statut : **DRL1a fait** (16/11, le cœur sur Orodruin : le drill et ses attentes, le
minuteur, l'armement, les gardes, le kill ; les écarts avec cette conception au §11). **VP1 fait** (18/11,
le verdict proposé, §8.2 et §12). **DRL1b fait** (18/11, Imladris, anciennement H0 : le verdict de
chaque occurrence, l'alarme d'absence, le fil du bot, la ligne « Weekly drill » ; ses écarts au §13).
**DRL1c fait** (19/11, le Terraform : la Logic App du démarrage planifié, livrée désactivée, son identité et
son rôle, l'extinction de 23:00 UTC ; ses écarts au §14). **DRL1d fait** (19/11, le service du drill lancé
aux options des runs d'Annatar, dont le tmpfs exécutable du `HOME` ; §15). **DRL1f fait** (20/11, le `startTime` de la Logic App avec le `Z` qu'Azure exige en UTC, relevé au banc ; §14). **DRL2a fait** (08/12, #1909 : l'image lit le rythme dans l'armement et le borne, une occurrence par jour au plus ; la conception est dans [`drill-rythme.md`](drill-rythme.md), et ce document en dit l'effet aux §2.1, §2.3, §2.4, §3.2 et §4). **DRL2b fait** (09/12, #1910 : l'armement `DAYS= AT=`, refusé avant toute écriture hors du plafond de l'image, et la Logic App à plusieurs jours ; l'effet aux §2.1 et §6.1, et aussi au §2.4 (la rétention qui ferme), au §3.1 (le kill, que le rythme ne change pas) et au §5.1 (`drill_autostart_at` à plusieurs jours) ; les §4.1 et §5.3 en parlent aussi). **DRL2c fait** (09/12, #1911 : Imladris et la console suivent le rythme armé, lu dans le permis et recoupé avec le pouls ; la ligne « Weekly drill » devient « Drill » ; l'effet aux §2.1, §2.4, §3.2, §4, §5.3 et §6.1, les écarts au §12 de [`drill-rythme.md`](drill-rythme.md)). **DRL2d fait** (09/12, #1915 : les restes de DRL2, le registre et la fenêtre de l'image, le désaccord dit tout de suite, le canal illisible au rythme armé ; l'effet aux §3.2 et §4). Rien n'est appliqué, armé ni mesuré : l'apply,
la mesure et l'armement restent à Jonathan._

> **Décision de Jonathan (06/11, « Cadence du banc », D1).** Un exercice planifié chaque semaine,
> pour que l'âge de la dernière preuve (moins de 30 jours, un des cinq indicateurs de la 1.0) se
> tienne tout seul :
> - un drill **fixe**, déclaré dans le dépôt et relu ;
> - **non destructif**, sur le **banc seul** (zone `bench`) ;
> - lancé par un **minuteur d'Orodruin**, sous son contrat : Orodruin armé, jamais sans Glorfindel
>   (V1), sous plafond ;
> - son rapport lu par une session « Banc », d'identité en lecture seule (BRO1, #614) ;
> - la règle « une attaque sur le banc reste à Jonathan » change **pour ce drill seul**.
>
> Les deux décisions sœurs : BRO1 (#614), l'identité de la session « Banc » ; VP1 (#615), le verdict
> proposé sur une carte d'exercice attendue.

## En bref

Le drill de la semaine est un **drill livré** (DG-d, `drills/`) qui porte un bloc de plus : quand il
tourne (`schedule`). Ce que la watch doit voir est écrit **à part**, dans
`expectations/banc-hebdo.yaml`, un fichier que l'image des injecteurs ne contient pas. Une seule
technique pour commencer : **T1136.001**, par l'atomic épinglé d'Atomic Red Team, sur gondolin.

Un minuteur systemd d'Orodruin le lance.

**Trois entrées décident d'une occurrence**, et seules elles peuvent la déclencher :
- l'image des injecteurs, vérifiée à son envoi (CI3), qui porte le drill ;
- un fichier d'armement, écrit par Jonathan ;
- l'horloge.

**Ce qui vient d'ailleurs ne peut que refuser.** Le battement de la watch (V1), qui vient d'Imladris (anciennement H0) par
le canal ; le permis d'armement, dans le canal, que l'opérateur écrit en armant et que le kill
retire ; les tags et l'état des cibles, lus dans Azure. Aucun ne peut lancer une occurrence, ni en
changer le contenu ou la cible.

**Aucune écriture sur une ressource du banc** (démarrer gondolin comprise) avant que le contrat, V1
et le journal soient passés.

Le drill fabrique lui-même la demande, et la donne au même juge que les demandes de Dagorlad
(`eregion_core/exercise_runner.py`, DG-b). Toutes les gardes d'aujourd'hui valent donc, et le drill
en ajoute :
- son empreinte épinglée à l'armement ;
- la zone `bench` seule, rejugée avant chaque fil ;
- une fois par jour au plus, quel que soit le rythme armé (DRL2a : 23 h d'écart, un créneau jamais
  joué deux fois), tenu par un registre lu et écrit sous le verrou d'Orodruin ;
- jamais rejoué après un arrêt d'urgence : sans permis d'armement présent dans le canal, rien ne
  joue, et un permis absent ou expiré ferme au lieu d'ouvrir.

**Qui dit quoi :**
- **Imladris** juge chaque occurrence et alerte, y compris quand rien n'est arrivé : c'est l'observateur qui
  tient l'alarme d'absence, jamais l'acteur.
- **La session « Banc »** relit le workspace en témoin indépendant.
- **VP1** lit ce que le drill attend, pour proposer un verdict que Jonathan confirme.

```
Jonathan ── arme (une fois, puis à chaque changement du drill) ──▶ Orodruin
                                                                     │ minuteur, mardi 19:00 UTC
                                                                     ▼
   image vérifiée (drills/banc-hebdo.yaml) + armement + horloge ─▶ le drill   (décident)
   V1, permis d'armement, tags et état des cibles ──────────────▶ le drill   (refusent seulement)
        empreinte ? catalogue ? heure ? verrou + registre ? contrat ? V1 ? zone bench ? isolée ?
                                                                     │ demande → exercise_runner
                                                                     ▼
            gondolin démarrée s'il le faut, puis Run Command (atomic T1136.001), journalisés avant
                                                                     │
   gondolin ── Syslog ──▶ workspace ──▶ Imladris : RulePoller → carte d'exercice → VP1 propose → Jonathan
                              │                     ▲   (VP1 : expectations/banc-hebdo.yaml, sur Imladris)
                              │   canal : fenêtres, rapports, statuts, orodruin/drill.json
                              ▼
                   session « Banc » (BRO1, lecture seule) : la règle rejouée, l'indice brut, le Heartbeat
```

---

## 1. Ce que le drill joue, et où il se déclare

### 1.1 Le choix des techniques

Une technique entre dans le drill de la semaine si elle tient **toutes** ces conditions :

1. au catalogue (`technique_catalog.yaml`), `status: implemented` (ou `proven`, mesurée au banc :
   le même cran, STM1g) : script ou atomic, règle et
   validation en réel existent ;
2. `destructive: false`, dans le catalogue (le mot du catalogue, `catalog_destructive`, SEC5) ;
3. d'une **bibliothèque publique**, version épinglée (`engine: atomic`, plus tard `stratus`). Jamais
   un script maison, la règle de BL1b, décidée par Jonathan le 02/11 et sans exception ;
4. **validée en réel depuis Orodruin**, et sa détection prouvée (`docs/historique.md`, rapports de
   banc) ;
5. une règle de la base livrée, `enabled`, du même `ttp`, que les attentes du drill nomment (§1.2).

**Qui vérifie quoi.**
- Les conditions 1 à 3 se lisent dans le catalogue : la CI les relit, et Orodruin aussi à chaque
  occurrence, dans le catalogue de son image.
- La condition 4 n'est écrite dans aucun fichier que le code lit : elle se tient à la relecture de
  la PR qui ajoute la technique.
- La condition 5 se vérifie en CI seulement : ni la base de règles ni les attentes ne sont dans
  l'image des injecteurs, et Orodruin n'en a pas besoin.

| Technique | Moteur | Destructive | Validée depuis Orodruin | Verdict |
|---|---|---|---|---|
| **T1136.001** (création de compte) | atomic épinglé | non | oui : le 20/10, détection 117,5 s ; BL1 le 31/10, détection 144 s | **retenue** |
| T1059.004 (shell depuis un chemin ouvert) | atomic épinglé | non | non : la règle repose sur les hypothèses d'auditd (AUD1, A1–A13), pas mesurées | plus tard, après la mesure d'AUD1 |
| T1548.003, T1110.001, T1041 | script maison | non | oui, mais par un script maison | écartées : bibliothèques publiques seulement |
| T1486, T1070.002, T1053.003 | — | **oui** | — | écartées : le drill est non destructif |
| Stratus, plan de contrôle (R2a) | stratus | non | non (ID1, #281) | plus tard |
| La panne `vm-shutdown` | chaos-studio | non | oui (G0, BL1) | écartée en v1 : c'est une panne, pas une technique (décision 3) |

**Le drill v1 : un fil, T1136.001, sur la VM inscrite `bench` que Jonathan nomme à l'armement
(gondolin).** C'est la technique qui a déjà fait la dernière preuve du 31/10. La décision que la
watch en a prise (un instantané recommandé à 35 %, sous le seuil, escaladé) suffit à la preuve :
pour la matrice de C1, une preuve est une technique détectée **dont la décision est rattachée**, pas
une technique contenue. Le drill garde la dernière preuve sous 30 jours. Il ne mesure ni le temps
pour contenir ni la part contenue seule, qui se mesurent sur le trafic réel (BL1b).

**Le biais de l'indicateur, dit.** La matrice de couverture (`eregion_console/coverage.py`,
`matrix`) prend pour « dernière preuve » la plus récente, **toutes techniques confondues**. Un drill
qui prouve T1136.001 chaque semaine garde donc l'indicateur vert, même quand les autres techniques
vieillissent. L'indicateur finirait par mesurer « la boucle tourne sur une technique », plus « la
couverture est prouvée » : la mesure devient la cible (Goodhart).
- Ce qui le compense aujourd'hui : chaque ligne de la matrice garde son propre état (`aging` à
  21 jours, `stale` à 30), et `stalest` liste les techniques les moins récemment prouvées.
- Ce que DRL1b ajoute : la tuile de la dernière preuve dit quand elle vient du drill de la semaine,
  et montre à côté la technique la plus ancienne de `stalest`.
- **La suite, hors DRL1 : la rotation.** Plusieurs drills fixes, chacun déclaré, relu et armé ; la
  semaine joue la technique éligible la moins récemment prouvée. Elle vient quand une deuxième
  technique tient les cinq conditions (T1059.004 après AUD1, une technique de Stratus après ID1).

### 1.2 Où il se déclare : un drill livré, et ses attentes à part

**Le drill** vit dans **`drills/banc-hebdo.yaml`** : un drill livré de DG-d
(`eregion_core/drill.py`), relu en PR, remplacé par une mise à jour. Il en garde le format exact :
- un nom, l'auteur `eregion` ;
- des fils dont la cible est un sélecteur (`{zone: bench}`), jamais un nom de VM ni un identifiant
  de ressource.

Le lot de code ajoute au lecteur un bloc **optionnel**, lu avec la même exactitude (aucun champ de
plus, aucun de travers) :

```yaml
# The weekly bench drill (DRL1, docs/design/drill-banc.md): shipped, reviewed in a PR. Orodruin's
# timer plays it once a week, armed by the operator, who names its targets then. What the watch
# should see is not here: expectations/banc-hebdo.yaml, never in the injectors' image.
name: banc-hebdo
author: eregion
description: "The weekly proof on the bench: a public, non-destructive technique already proven from Orodruin."
schedule:                  # this drill may be played by Orodruin's timer
  day: tue                 # mon … sun
  at: "19:00"              # UTC, HH:MM
  max_injections: 6        # its own cap, at most the cap Orodruin declares
  max_run_s: 1800
wires:
  - experiment: T1136.001
    target: {zone: bench}
```

**`schedule`** : seulement dans un drill livré. Le lecteur le refuse si une seule de ces conditions
manque :
- chaque fil vise `{zone: bench}` : ni `twin` ni `production`, même pour une technique que la règle de
  production admet ;
- chaque expérience est une technique (jamais une panne en v1), `implemented`, non destructive, d'un
  moteur public ;
- `max_injections` et `max_run_s` restent sous les plafonds absolus (`CEILING_INJECTIONS`,
  `CEILING_RUN_S`) ;
- `day` et `at` se lisent.

`sentinelle` (zone `production`) et `bl1-reponse` (une panne) n'en portent pas, et ne le pourraient
pas.

**Les attentes** vivent dans **`expectations/banc-hebdo.yaml`**, un fichier à part, avec son propre
lecteur exact :

```yaml
# What the watch should see when the weekly drill plays (DRL1, docs/design/drill-banc.md).
# Read on Imladris (VP1) and by the Banc session. Never copied into the injectors' image: Orodruin
# cannot read it.
drill: banc-hebdo
wires:
  - rank: 1
    experiment: T1136.001
    rule: t1136-001-local-account-creation-linux-v1
    within_s: 900          # after the wire's T0
```

Elles nomment, pour chaque fil, la règle attendue (une règle de la base livrée, `enabled`, du même
`ttp` que l'expérience) et le délai après le T0 du fil. C'est ce que lisent VP1 (§8) et la session
« Banc » (§4.3).

**Pourquoi à part : Orodruin ne peut pas les lire.** Le dire ne suffit pas, la séparation est dans
la structure :
- l'image des injecteurs (`annatar/Dockerfile`) copie `drills/`, jamais `expectations/` ; l'image de
  Glorfindel (`glorfindel/Dockerfile`) copie les deux ;
- un test relit les deux Dockerfile ;
- `eregion_core/scheduled_drill.py` et `exercise_runner.py` n'importent pas le lecteur des attentes,
  et un test le vérifie.

La demande ne les porte pas non plus : son format ne change pas, « aucun résultat attendu », Annatar
reste aveugle à Glorfindel. **La décision ne les voit jamais**, ni la fenêtre d'exercice : Glorfindel
reste aveugle à Annatar (§8.1).

**L'empreinte** est le sha256 du **fichier du drill entier**, octet pour octet : nom, description,
`schedule`, fils. Elle ne couvre pas les attentes. Changer une attente ne change rien de ce qui
attaque : une PR relue suffit, sans réarmement (décision 5).

**E1 et le schéma.** Les fils nomment des entrées du catalogue, validées par
`schemas/technique_catalog.schema.json` (E1). Le drill n'a pas de schéma JSON : son lecteur exact
(`drill.read`) en tient lieu, le même sur la console, le poste et Orodruin. Les attentes non plus :
leur lecteur exact en tient lieu.

Le lot ajoute un test de CI qui relit `drills/banc-hebdo.yaml` et `expectations/banc-hebdo.yaml` :
- contre le catalogue : les conditions 1 à 3 de 1.1 ;
- contre la base de règles : la règle de chaque attente existe, `enabled`, du même `ttp` ;
- l'un contre l'autre : une attente par fil, au même rang et de la même expérience.

Un drill qui ne les tient plus fait échouer la PR qui le casse : un changement du catalogue, l'atomic
retiré, la règle renommée.

**Changer le drill** : une PR relue. Puis Jonathan le réarme, car son empreinte est épinglée (§2.3).
Un drill changé ne tourne jamais seul.

### 1.3 Ce que le drill ne porte pas

Ni nom de VM, ni identifiant, ni abonnement : le dépôt est public, et un drill livré ne connaît pas
les VM d'une instance. À l'armement, donne le nom exact de la VM inscrite
(`TARGETS=vm-celebrimbor-gondolin`). Un surnom ne suffit pas. Le contrôle ignore la casse et refuse
avec `not_placed` si le nom ne désigne pas exactement une VM inscrite. « Jamais
choisie à la place de l'opérateur » (Jonathan, 03/11) : il la choisit une fois, en armant. `all` est
refusé pour un drill armé : une VM inscrite plus tard ne deviendrait pas une cible sans geste.

Les attentes d'un drill de l'instance (couche `instance`) ne sont pas prévues en v1 : seul un drill
livré a des attentes, dans le dépôt. Elles viendront, si le besoin se montre, avec les drills
planifiés d'un client (1.x).

---

## 2. Le minuteur sur Orodruin

### 2.1 Ce qui est posé

**Rien n'est posé avant l'armement.** La vérification à blanc n'écrit rien ; l'armement pose les
unités et active le minuteur dans le même geste, celui de Jonathan.

| Cible Make (depuis le poste, par la clé d'hôte épinglée) | Fait |
|---|---|
| `make orodruin-drill-check [DRILL=banc-hebdo TARGETS=vm-celebrimbor-gondolin] [DAYS=tue,fri AT=19:00]` | à blanc : relit le drill dans l'image d'Orodruin, son empreinte, le contrat, la watch, la cible ; juge le rythme (`DAYS` et `AT` donnés, sinon celui de l'armement, sinon celui du fichier, DRL2b) et dit ce que ferait la prochaine occurrence et quand. Aucune écriture, ni sur Orodruin ni sur Azure |
| `make orodruin-drill-arm DRILL=banc-hebdo TARGETS=vm-celebrimbor-gondolin [DAYS=tue,fri AT=19:00]` | **Jonathan.** Écrit le fichier d'armement, pose les unités systemd, active le minuteur ; par l'identité de l'opérateur, écrit le **permis d'armement** dans le canal (§2.4) et active le démarrage planifié (§5.1) ; publie `orodruin/drill.json`. `DAYS` et `AT` : les deux ou aucun, sur la ligne de commande seulement ; sans eux, le rythme du fichier |
| `make orodruin-drill-disarm` | désactive le minuteur et retire ses unités, retire l'armement ; par l'identité de l'opérateur, **supprime le permis** et **désactive le démarrage planifié** ; publie « désarmé » ; dit chacun de ces pas, et sort en erreur si l'un manque. Il ne lit ni `DRILL` ni `TARGETS` : aucune variable ne l'arrête (DRL2e) |

**Le fichier d'armement** (`~/drill/armed.json`, mode 600, sur le disque de l'hôte, hors de `~/runs`)
dit :
- le nom du drill et son empreinte sha256, lue dans l'image au moment d'armer ;
- les noms des cibles ;
- l'heure de l'armement ;
- le commit de l'image ;
- depuis DRL2a, le rythme (`days`, `at`) : des jours de la semaine et une heure UTC, tous les deux
  ou aucun. Sans rythme (un armement de DRL1), l'occurrence prend celui du fichier du drill (mardi
  19:00 pour `banc-hebdo`). Un rythme hors du plafond de l'image (un jour en double, plus de sept
  jours, une heure qui n'est pas `HH:MM`) se lit `disarmed`, la raison dite. Le rythme s'écrit par
  l'armement, `DAYS=tue,fri AT=19:00` (DRL2b, [`drill-rythme.md`](drill-rythme.md), §12), qui refuse
  avant toute écriture un rythme hors de ce plafond, avec la raison de l'image ; Imladris le lit dans
  le permis (DRL2c, §4.2).

Il ne contient rien que le drill ne dise déjà, sauf les noms des cibles : aucun identifiant, aucun
secret. Les conteneurs le montent en lecture seule, et ne peuvent donc pas le réécrire.

**Les unités.**
- `eregion-drill.timer` :
  - `OnCalendar` est tiré du rythme armé au moment d'armer, sinon du `schedule` du drill
    (`Tue *-*-* 19:00:00 UTC` ; `Tue,Fri *-*-* 19:00:00 UTC` pour `DAYS=tue,fri AT=19:00`, DRL2b) ;
  - `Persistent=false` : une occurrence manquée n'est **jamais rattrapée** au démarrage suivant. Elle
    est dite manquée (§4), elle ne part pas à une heure où personne ne l'attend ;
  - `AccuracySec=1min`.
- `eregion-drill.service` : un `docker run` aux options des runs d'Annatar (`ORO_RUN` : `ORO_HARDEN`,
  puis `ORO_EXEC_HOME`, ni plus ni moins, DRL1d, §15) :
  - `docker run --rm --pull never` : l'image est celle qu'`orodruin-push` a chargée et vérifiée
    (`eregion-annatar:orodruin`), jamais tirée ; absente, le service échoue, et Imladris le dit (`not_run`) ;
  - un nom fixe (`--name eregion-drill`) et `--init` (§3.1, l'arrêt du service) ;
  - `--env-file orodruin.env`, comme `ORO_RUN` : le contrat se lit dans la même configuration que
    pour une demande ;
  - racine en lecture seule, aucune capacité, aucun gain de privilège, `/tmp` en tmpfs sans exec ;
  - un seul tmpfs exécutable, `/stratus-home`, où l'adaptateur d'Annatar bâtit le `HOME` du run ;
  - `~/runs/{annatar,gothmog,orodruin}` montés comme pour une demande ;
  - l'armement en lecture seule ;
  - une commande fixe, `python -m eregion_core.scheduled_drill run`, sans argument venu d'ailleurs ;
  - `ExecStartPre=-docker rm -f eregion-drill` : un conteneur laissé par un crash ne bloque pas le
    nom ;
  - `RuntimeMaxSec=3600`, `ExecStop=-docker stop --time 90 eregion-drill` (le `-` : un conteneur déjà
    sorti n'est pas une erreur), `TimeoutStopSec=120` (le calcul : §3.1).

Le minuteur est posé par SSH, pas par le `custom_data` de Terraform : changer `custom_data`
recréerait la VM.

**L'image doit contenir le drill.** Aujourd'hui, `annatar/Dockerfile` ne copie pas `drills/` : un
drill livré se lit sur le poste de l'opérateur (`make orodruin-exercise DRILL=…`). DRL1a ajoute
`COPY drills/ drills/` à l'image des injecteurs (le lecteur le cherche en `/app/drills`,
`drill.shipped_dir()`), et un test qui relit le Dockerfile : `drills/` copié, `expectations/` jamais.

### 2.2 Orodruin ne tire rien, et n'écoute rien

C'est le cœur du lot. Aujourd'hui, une demande vient de l'opérateur : il la porte par SSH
(« Orodruin ne tire rien et n'écoute rien : la commande vient de l'opérateur »,
[`orodruin-contract.md`](orodruin-contract.md), DG-b). Avec le minuteur, Orodruin agit sans
commande, **mais toujours sans rien tirer ni écouter**.

**Ce qui décide, et peut déclencher, une occurrence :**

| Entrée | D'où | Qui peut la changer |
|---|---|---|
| le drill | l'image des injecteurs (`/app/drills/`), vérifiée à `make orodruin-push` : digest, signature, provenance (CI3) | une PR relue, une release, puis le réarmement de Jonathan |
| l'armement | `~/drill/armed.json`, écrit par `make orodruin-drill-arm` | Jonathan (ou root sur Orodruin, §7) |
| l'heure | l'horloge d'Orodruin | — |

**Ce qui ne peut que refuser :**

| Lu | D'où | Ce qu'il peut faire |
|---|---|---|
| le battement de la watch (V1) | Imladris, par le canal | refuser (`watch`) ; jamais lancer, ni rien changer de ce qui joue |
| le permis d'armement (§2.4) | le canal, écrit par l'opérateur en armant, retiré par le kill et le désarmement | refuser (`no_permit`, `permit_mismatch`) : sa présence est nécessaire, jamais suffisante |
| le contrat | les droits effectifs de l'identité d'Orodruin, lus dans Azure | refuser (`passive`) |
| les cibles : inscription, zone, état, isolation | Azure, par l'identité d'Orodruin | refuser (`not_placed`, `not_bench`), sauter un fil (`isolated`, `not_ready`) ; démarrer une VM arrêtée **déjà nommée à l'armement** (§3.1) |

Un Imladris compromis, ou qui écrit le canal, peut donc empêcher une occurrence, jamais en lancer une, ni
en changer le contenu ou la cible. **Écartés** :
- un ordonnancement sur Imladris : Imladris commanderait une attaque ;
- un workflow planifié de GitHub : un chemin d'écriture de la CI vers Azure ;
- un `cron` dans le conteneur : un processus de plus qui tourne en continu, et l'armement relu de
  l'intérieur.

### 2.3 Ce qui l'empêche de lancer autre chose que le drill déclaré

Le service ne prend aucun argument. Il relit, dans cet ordre, et refuse au premier manque :

1. **L'armement** se lit, et nomme un drill. Absent : `disarmed`, rien ne part, rien n'est publié de
   plus.
2. **Le drill vient de l'image**, par son seul lecteur, dans la couche livrée seulement
   (`drill.load_file(…, SHIPPED)` sur `/app/drills/<nom>.yaml`). Jamais `drill.find`, qui préfère la
   couche de l'instance ; jamais `~/.eregion/console/drills` ni un répertoire où Orodruin écrit. Il
   porte `schedule`, et tient les conditions de 1.2.
3. **Son empreinte est celle de l'armement.** Une release qui change `drills/banc-hebdo.yaml` change
   l'empreinte : `drill_changed`, dit, et rien ne part jusqu'au réarmement. Changer ce qui attaque
   seul demande donc la relecture de la PR, **et** un geste de Jonathan.
4. **Le catalogue de l'image** confirme chaque fil : `implemented`, non destructive, moteur public.
   Les deux lisent le même fichier ; le drill relu en CI ne suffit pas, car l'image peut être d'avant.
5. **L'heure tombe dans les 30 minutes** qui suivent un créneau du rythme armé, à défaut celui du
   `schedule` (`off_schedule`) : un déclenchement à la main du service, ou un `OnCalendar` réécrit,
   est refusé. Rien n'est écrit avant ce point : un déclenchement hors de l'heure ne consomme pas
   le créneau.
6. **Le permis d'armement** (§2.4) est présent dans le canal, et égal à l'armement local (le nom,
   l'empreinte, l'heure de l'armement, et le rythme quand l'armement en porte un). Absent →
   `no_permit` ; différent ou illisible → `permit_mismatch`, la raison dite (un permis d'un autre
   rythme que l'armement : « re-arm »). Présent et égal, il est réécrit (§2.4).
7. **Le verrou « un run à la fois »** (`request_lock`, flock), pris par `scheduled_drill` et tenu
   toute l'occurrence ; pris ailleurs → `busy`, jamais attendu, jamais rattrapé. **Le descripteur
   passe au runner** par `EREGION_RUN_LOCK_FD` (`exercise_runner.LOCK_FD_ENV`), comme le runner le
   passe à ses fils. Sans lui, `Runner.run()` reprend `request_lock()` en non bloquant
   (`exercise_runner.py`, `run`) et se refuse `Busy` à chaque occurrence. Le runner reconnaît le
   descripteur hérité (`_inherited` : le même fichier, son périphérique et son inode) et le tient sans
   le relâcher.
8. **Le registre**, sous ce verrou, comme `_spent` et `_played` pour les demandes :
   - lu (`runs/orodruin/drills/played.jsonl`) : une ligne pour ce créneau (son champ `occurrence`),
     et l'occurrence refuse, `already_played` ; sinon, la dernière occurrence jouée date d'au moins
     23 h, sinon `too_soon` (DRL2a : une par jour au plus, quel que soit le rythme armé ; 6 jours
     avant) ;
   - puis écrit, sur le disque (fsync), **avant** le jugement : quoi qu'il arrive ensuite (un refus,
     un crash), ce créneau est joué, sans rattrapage ;
   - un registre illisible ne laisse rien jouer (`too_soon`, la raison dite).

   Lu hors du verrou, deux occurrences côte à côte le liraient vide toutes les deux : le mutant
   « registre lu hors du verrou » le prouve.
9. **La demande**, fabriquée tout de suite, sous le verrou (`exercise_request.new`), avec les
   identifiants des VM nommées à l'armement, lues par l'identité d'Orodruin (une seule de chaque nom,
   sinon `not_placed`). Tout ce qui suit est donc publié comme le statut d'une demande, et le
   journal du démarrage de la cible porte son identifiant (§3.1).
10. **Le contrat, V1, les cibles** (§3.1, étapes 2 à 4), jugés par le premier jugement du runner
    lui-même (`Runner.judge`, le même code que pour une demande de Dagorlad, sans second juge) :
    chaque cible en zone **`bench`** (`not_bench`). Plus strict que la règle de production, qui
    admettrait T1136.001 en `production`. Puis la demande va à `Runner.run`, qui la rejuge et la
    joue. C'est le même chemin que DG-b, avec trois réglages que le runner prend déjà en paramètre ou
    qu'il gagne :
    - **`zones=("bench",)`**, un paramètre nouveau, passé par le runner à `exercise_plan.judge` (par
      défaut aucun : DG-b ne change pas). `judge` sert au premier jugement (`plan`) **et** au
      rejugement avant chaque fil (`_recheck`) : une seule garde, aux deux endroits, avec
      l'inscription et la zone lues à ce moment-là. Une zone hors de `zones` est un code de plus
      d'`exercise_plan.REFUSALS` (`not_bench`). Sans lui, `_recheck` rejuge par `check_zone`, qui
      admet T1136.001 en `production` : une VM retaguée `production` entre le jugement et le fil
      passerait ;
    - `wait_isolation_s=0` : pas d'attente d'isolation pour le drill (§3.1) ;
    - le plafond rendu au runner (§3.1), et un `launch` propre au drill (§3.1, l'arrêt du service).

Le lot de code écrit un mutant pour chacune de ces gardes (§9).

### 2.4 Le permis d'armement, fermé par défaut

**Pourquoi un permis, et pas une pierre tombale.** Une première version disait qu'un kill écrit une
pierre tombale dans le canal, et qu'une occurrence la lit avant tout. Elle ne tenait pas : la
politique de cycle de vie du canal (`infra/orodruin/main.tf`, règle `channel-blobs`) supprime tout
blob de bloc **9 jours** après sa dernière écriture (`channel_retention_days`, sans filtre de
préfixe). Un kill, Orodruin désalloué plus de 9 jours, puis `orodruin-lock` et `orodruin-start` un
mardi à 19:00 : la pierre tombale a disparu, l'absence se lit « aucun kill », et le drill joue. Une
absence ouvrait.

**Le permis inverse le sens : une absence ferme.**
- **Écrit à l'armement**, par `orodruin-drill-arm`, sous l'identité de l'opérateur
  (`channel_operator`, qui écrit déjà dans le canal pour fermer les fenêtres) :
  `orodruin/drill-permit.json`, qui dit le nom du drill, son empreinte et l'heure de l'armement,
  les mêmes que l'armement local, et son rythme quand il en porte un (DRL2a). Ni cible, ni
  identifiant.
- **Supprimé** par le kill et par le désarmement, sous la même identité.
- **Exigé** à chaque occurrence (§2.3, 6) : présent, et égal à l'armement local. Absent, expiré,
  illisible ou différent : rien ne joue.
- **Réécrit** à chaque occurrence qui l'a lu présent et égal, pour rester sous la rétention : les
  mêmes octets, par une écriture conditionnelle (`If-Match` sur l'ETag lu). Un permis supprimé
  entre la lecture et l'écriture n'est donc jamais recréé : l'écriture échoue, et rien ne joue.
  C'est la seule écriture d'Orodruin avant le contrat : dans le canal, jamais sur le banc.

**La rétention ferme au lieu d'ouvrir.** Chaque occurrence qui atteint la lecture du permis le
réécrit (§3.1, étape 0) : celle qui joue, et aussi toute occurrence refusée ensuite, car la
réécriture précède le verrou — `busy`, `too_soon`, `already_played`, `not_placed`, et les refus du
jugement (ceux du runner, comme `passive`, `watch`, `not_bench`, `isolated`, `not_ready`, et
`over_cap`) ; soit tout refus hors d'`EARLY`, plus les quatre d'`EARLY` qui suivent le permis
(`eregion_core/scheduled_drill.py`). Une occurrence refusée avant (`disarmed`, `drill_changed`,
`not_eligible`, `off_schedule`), au permis lui-même (`no_permit`, `permit_mismatch`), ou jamais
réveillée, ne le réécrit pas. La
rétention supprime un permis non réécrit depuis **plus de** 9 jours
(`delete_after_days_since_modification_greater_than`). Au rythme d'un jour par semaine, une seule
occurrence manquée (Orodruin éteint à l'heure) suffit donc à le laisser expirer ; à un rythme de
plusieurs jours, il faut plus de 9 jours sans réécriture. L'armement refuse un rythme dont le plus
long écart, plus un jour, dépasse la rétention du canal (DRL2b, [`drill-rythme.md`](drill-rythme.md),
§7.1). Puis `no_permit`, et Imladris dit « réarmement attendu » (§4.2). C'est voulu : au rythme
hebdomadaire, après deux semaines sans drill, un geste de Jonathan le relance. La rétention ne
change pas.

**Ce que le permis donne à Imladris.** Imladris tire le canal (`pull_runs`) et garde ses copies : `pull_runs`
ne supprime rien. Imladris juge donc le permis **par la liste du canal à son dernier tirage**, jamais par
sa copie locale. Le permis lui dit l'armement (le drill, son empreinte, l'heure, et depuis DRL2c le rythme armé) tel que
l'opérateur l'a écrit, sans croire `drill.json`, qu'Orodruin écrit : le rythme de `drill.json` est
tenu à celui du permis, jamais lu seul (§4.2). Orodruin réécrit le permis,
mais à l'identique : un Orodruin compromis pourrait le changer, et il n'en a pas besoin pour
attaquer (§7, ce qui reste ouvert).

Le permis ne remplace pas l'armement local : il le confirme. Root sur Orodruin peut toujours écrire
l'armement. Entre le kill et `make orodruin-lock`, l'identité d'Orodruin est révoquée : elle ne
peut pas recréer le permis. Après `make orodruin-lock`, elle peut de nouveau écrire le canal : seul
le code (`If-Match`, et son mutant) l'empêche de recréer un permis supprimé. Un Orodruin compromis
le pourrait, et n'en a pas besoin (§7).

---

## 3. Les garde-fous, et quand quelque chose manque

### 3.1 L'ordre d'une occurrence

Rien n'atteint le banc avant les étapes 0 à 3 : avant le contrat, Orodruin ne fait que lire, et
réécrire le permis dans le canal (§2.4). Démarrer une VM est une écriture : elle passe après
le contrat, V1 et le journal.

```
0  armement, drill, empreinte, catalogue, heure (off_schedule),        ← lectures locales ; la seule
   permis d'armement (§2.3, 1–6), réécrit s'il est présent et égal        lecture du dehors refuse
1  verrou « un run à la fois » (flock) : pris, sinon busy ;            ← jamais attendu, jamais rattrapé
   registre lu (already_played, too_soon) puis écrit, sous le verrou ;
   la demande fabriquée (§2.3, 9) : ses refus, désormais, sont ceux d'une demande
2  contrat : orodruin.check() armé, sinon passive (ses codes)      ┐
3  V1 : battement signé de la watch, frais, du bon périmètre ;      │ Runner.judge, le premier
       relu jusqu'à 10 min (un déploiement d'Imladris en cours),         │ jugement du runner
       puis refus watch                                             │
4  cibles relues : inscription, zone bench (§2.3, 10) ;             │
       plafond : celui du drill ≤ celui déclaré                     ┘
5  isolation lue AVANT tout démarrage : VM tenue par Glorfindel → fil sauté isolated, tout de suite,
       rien n'est démarré — le drill ne lève jamais une isolation
6  cible prête : VM arrêtée → démarrée, par scheduled_drill (journalisé avant par before_call,
       sous le run_id « <id de la demande>-start », compté dans le plafond) ; puis Heartbeat frais
       attendu (lecture, hors plafond), 10 min au plus, sinon fil sauté not_ready
7  Runner.run (zones=("bench",), wait_isolation_s=0, verrou hérité, launch du drill) :
       il rejuge tout (contrat, V1, inscription, zone, plafond), puis rejuge chaque fil (_recheck)
8  le fil : annatar wire, journal avant chaque appel, fenêtre d'exercice (son request),
       l'attente de la détection signée (SEC21), le nettoyage de l'atomic
9  statuts publiés : la demande (orodruin/requests/<id>.json, avec le drill) et orodruin/drill.json
```

**Démarrer gondolin : où, et comment.** Ni le runner ni `annatar wire` ne démarrent une VM : le
préalable d'Annatar (`AzureVMExecutor.check_preflight`) bloque une VM arrêtée, et c'est voulu. Le
démarrage vit donc dans **`scheduled_drill`**, entre l'étape 5 et la demande :
- `eregion_core` ne peut pas importer `gothmog` (D1) : la sonde de Gothmog ne se réutilise pas ;
  `scheduled_drill` lit le Heartbeat lui-même, une requête au workspace du banc, avec le rôle
  « Lecteur Log Analytics » qu'Orodruin a déjà (`bench_logs_reader`) ; sa réponse se lit par le
  lecteur que Gothmog et lui partagent dans le cœur (`eregion_core/log_query.py`, DRL1h) : la première
  table seule, sa colonne `LastSeen` par son nom, dans la forme d'ARM (`Tables`, `Rows`) comme dans
  celle de l'API directe ; une réponse qui n'est pas celle d'une requête lève, et se relit (DRL1i) ;
- « frais » se juge à chaque lecture (DRL1i) : pas plus vieux que 10 min à ce moment-là (ni, pour une
  VM démarrée à froid, que son démarrage), et pas plus de 60 s après l'heure d'Orodruin. Ces 60 s,
  une période de Heartbeat, couvrent l'écart des horloges (celle de la VM qui date `TimeGenerated`,
  celle d'Orodruin qui décide, toutes deux réglées par l'hôte d'Azure à bien moins d'une seconde) ;
  la requête écarte les heures plus lointaines avant son `max`, pour qu'une seule heure future ne
  masque pas un battement valide. Un battement lu mais écarté se dit (DRL1j) : une ligne par borne
  manquée sur toute l'attente d'une cible, avec le battement, la borne basse, `now + 60 s` et la borne
  qu'il manque ; la raison du saut nomme le dernier (sans battement lu, elle reste « no fresh
  Heartbeat within 10 min ») ;
- le démarrage est un `POST …/start` d'ARM, sans SDK (comme les lectures de l'inscription), par
  l'identité d'Orodruin : le droit `virtualMachines/start/action` est déjà au contrat
  (`injector_vm`, `infra/orodruin/main.tf`), attribué VM par VM ;
- il passe par une session armée (`orodruin.arm("<id de la demande>-start", "drill", request=<id>)`) :
  `before_call("start_vm", …)` le journalise avant l'appel, sur le disque puis dans le canal, sous
  ce `run_id` et avec l'identifiant de la demande, et le compte dans le plafond ;
- DG-b ne change pas : une demande de Dagorlad ne démarre toujours rien.

**Le démarrage est hors de la fenêtre d'exercice.** La fenêtre s'ouvre dans `annatar wire`, après :
ce que Glorfindel voit du démarrage (un `start` de gondolin par l'identité d'Orodruin) n'est pas
étiqueté exercice. Aujourd'hui, aucune règle ne regarde l'appelant d'un démarrage : rien ne change.
Une future règle d'AL1 sur l'appelant d'une action de calcul le verrait comme réel. Deux réponses,
à choisir avec cette règle : le drill ouvre lui-même une fenêtre sur sa cible avant le démarrage
(`eregion_core.exercise.open_window`, du cœur partagé), ou la règle connaît l'identité d'Orodruin.

**Le plafond** tient à trois étages :
- celui du drill (`max_injections`, `max_run_s`) ;
- celui qu'Orodruin déclare (`EREGION_MAX_INJECTIONS`, `EREGION_MAX_RUN_S`), relu par le contrat ;
  un drill dont le plafond dépasse celui déclaré est refusé ;
- le plafond absolu.

Le runner compte les appels journalisés **depuis son propre départ** (`_calls_used`) : il ne voit pas
le démarrage, fait avant lui. `scheduled_drill` lui rend donc, par son paramètre `check`, le verdict
du contrat avec un plafond réduit : celui du drill, moins l'appel du démarrage. Le chemin atomic
demandait 5 appels le 20/10 : 6 laissent le démarrage de la VM.

**Le budget de temps.**

| Étape | Au plus | D'où vient le chiffre |
|---|---|---|
| V1 relu | 10 min | un déploiement d'Imladris (CD) |
| démarrage de gondolin, Heartbeat frais | 10 min | à mesurer à froid (§6.2) |
| le runner (`max_run_s`) | 30 min (1 800 s) | ci-dessous |
| verrou, lectures, statuts | quelques minutes | — |
| **`RuntimeMaxSec`** | **60 min (3 600 s)** | 10 + 10 + 30, et une marge de 10 |

Ce que borne `max_run_s`, pour un fil T1136.001 :
- la sonde de départ, puis l'atomic par Run Command : jusqu'à 5 reprises en cas de conflit (15 + 30
  + 60 + 90 + 120 = 315 s au pire) ;
- l'attente de la détection signée : 600 s, la latence du catalogue (480 s) plus la marge de 120 s,
  jamais sous le plancher Syslog de 480 s (`annatar/campaign/synthesizer.py`, `_detection_timeout`) ;
- le nettoyage de l'atomic, et la sonde du retour.

Soit environ 20 min au pire : 30 min laissent la marge. Aucune attente d'isolation n'y entre : une
VM tenue est sautée tout de suite (étape 5). `max_run_s` reste loin sous le plafond absolu
(`CEILING_RUN_S`, 2 h).

**L'arrêt du service.** À `RuntimeMaxSec`, systemd arrête le service. Deux pièges :
- le client `docker run` tué n'arrête pas le conteneur ;
- un Python premier processus d'un conteneur ignore SIGTERM s'il n'a pas de gestionnaire (le noyau
  ne délivre pas au PID 1 d'un espace de noms un signal dont l'action est celle par défaut).

Et un troisième, dans la chaîne elle-même :
- `--init` (tini) ne relaie le signal qu'à son enfant direct, `scheduled_drill` : pas au fil,
  `annatar wire`, son petit-enfant ;
- le runner lance un fil par `subprocess.run` (`exercise_runner.launch`). Si `scheduled_drill`
  levait une exception pendant ce `subprocess.run`, celui-ci tuerait le fil par `process.kill()`,
  un SIGKILL : ni `finally`, ni fenêtre fermée, ni nettoyage de l'atomic ;
- et la fenêtre du fil est ouverte pour `MAX_DURATION_S`, 2 h (`annatar/runner/engine.py`,
  `open_window`) : gondolin resterait « exercise » jusqu'à 2 h 15, grâce comprise (la menace D du
  §7).

D'où :
- `ExecStop=-docker stop --time 90 eregion-drill` : SIGTERM au conteneur, SIGKILL 90 s après ;
- `--init` : un `init` minimal est le PID 1, et relaie le signal à `scheduled_drill` ;
- **un `launch` propre au drill**, passé au runner (son paramètre `launch`), qui lance le fil par
  `Popen` et attend sa fin ;
- **un gestionnaire SIGTERM dans `scheduled_drill`**, qui **ne lève jamais** pendant l'attente d'un
  fil. Il note l'arrêt, relaie SIGTERM au fil en cours (`Popen.send_signal`), et attend sa fin
  75 s au plus, sous les 90 s de `docker stop`. Puis seulement, s'il le faut, `kill`. Le fil fini,
  le `launch` du drill lève : le runner marque le fil `failed` et saute la suite, et
  `scheduled_drill` publie l'occurrence `stopped` ;
- **hors d'un fil** (la relecture de V1, l'attente du Heartbeat, le `POST` de démarrage, les
  lectures), il n'y a aucun enfant à attendre : le gestionnaire lève là, ou `scheduled_drill`
  s'arrête au prochain point de contrôle (entre deux lectures, avant le démarrage, avant la
  demande). Le démarrage déjà envoyé n'est pas défait. Dans les deux cas, `stopped` est publié dans
  `drill.json` ;
- **le même gestionnaire dans `annatar wire`**, **à un coup** : au premier SIGTERM, il remet
  `SIG_IGN` puis lève ; sa fenêtre se ferme, le nettoyage de l'atomic part, et un second signal ne
  l'interrompt pas en plein `finally` (un changement côté Annatar, dit à sa session) ;
- autre choix, **qui n'est pas équivalent** : `TINI_KILL_PROCESS_GROUP=1`, pour que tini envoie le
  signal à tout le groupe. Le fil le recevrait alors deux fois, de tini et du relais. Dans cette
  variante, `scheduled_drill` ne relaie pas et attend seulement ; le gestionnaire à un coup
  d'`annatar wire` reste nécessaire ;
- **la fenêtre du fil ouverte au plus juste** : `max_duration_s` = `min(temps restant + 300 s,
  MAX_DURATION_S)`, le temps que le runner laisse au fil (`EREGION_MAX_RUN_S`, qu'il lui passe
  déjà) plus 5 min de marge, au lieu des 2 h. Jamais au-delà de `MAX_DURATION_S` : le plafond d'un
  run (`CEILING_RUN_S`) lui est égal, et la watch refuse à la lecture une fenêtre plus longue
  (`window_refusal`). Un fil tué par SIGKILL ne laisse donc gondolin « exercise » qu'au plus 30 + 5
  + 15 min ;
- **un test sur un vrai sous-processus** : un SIGTERM pendant un fil qui dort → le fil reçoit
  SIGTERM, ferme sa fenêtre, sort ; aucun SIGKILL avant 75 s ; l'occurrence `stopped`.

**À mesurer** (§6.2, 11) : le nettoyage de l'atomic par Run Command tient-il dans les 75 s ? Une
seule Run Command à la fois sur une VM, et ses reprises vont jusqu'à 315 s : un arrêt pendant
l'atomic peut laisser le nettoyage à rejouer, et le compte créé sur gondolin. Le statut le dit, et
la sonde de départ de l'occurrence suivante le voit (`user-absent`).

**La fenêtre d'exercice** est celle d'aujourd'hui, au plus juste :
- ouverte avant le premier appel, fermée dans un `finally` ;
- bornée par `min(temps restant + 300 s, MAX_DURATION_S)` (ci-dessus), avec 15 min de grâce ;
  `MAX_DURATION_S` reste le plafond que la watch applique à la lecture (`window_refusal`) ;
- elle porte l'identifiant de la demande, et rien de ce que le drill attend.

**L'arrêt d'urgence.** Aujourd'hui, `make orodruin-kill` (`infra/orodruin/kill.py`) révoque
l'identité, annule les pannes, désalloue la VM et ferme les fenêtres. Pour le drill, deux trous :
- **il ne touche pas au démarrage planifié** (§5.1) : la semaine suivante, la Logic App rallumerait
  l'Orodruin tué ;
- **il retire à Orodruin l'écriture du canal** (la révocation) : `drill.json` resterait `armed`, et
  Imladris lèverait `not_run` à tort.

DRL1a ajoute au kill trois pas, par l'identité de l'opérateur. L'ordre devient :
1. `revoke` : l'identité d'Orodruin perd ses droits (comme aujourd'hui, en premier) ;
2. **désactiver le démarrage planifié**, et le dire ; juste après la révocation, avant l'arrêt de la
   VM : rien ne doit la rallumer pendant que le kill se déroule ;
3. **supprimer le permis d'armement** (§2.4) ;
4. `cancel`, `stop`, `close`, comme aujourd'hui ;
5. **écrire `orodruin/drill.json`** à `disarmed`, raison `killed`.

Un pas en échec est une erreur du kill (sortie 1), comme les autres, et ne bloque pas les suivants.

Imladris lit aussi la liste du canal : sans permis, il n'arme jamais l'alarme d'absence, même si le
cinquième pas a échoué. Pas de `not_run` après un kill.

Le rythme armé (DRL2b) n'y change rien : le kill désactive la Logic App entière, quels que soient
ses jours, et supprime le seul permis.

Le minuteur, lui, reste sur le disque d'Orodruin. Après un `make orodruin-lock` (l'apply du module,
qui repose les attributions révoquées) puis un démarrage, une occurrence ne trouve pas le permis :
`no_permit`, rien ne part, quel que soit le temps écoulé. Seul un réarmement de Jonathan relance :
il réécrit le permis et réactive le démarrage planifié. Le kill le dit dans sa sortie : « drill:
scheduled start disabled, permit removed; refused until re-armed ».

### 3.2 Quand quelque chose manque

| Cas | Ce qui se passe | Qui le dit |
|---|---|---|
| **Imladris en panne** (watch morte, VM arrêtée) | V1 refuse avant tout appel au cloud (`watch`), après 10 min de relecture ; statut publié dans le canal | personne sur l'instant : Imladris est celui qui alerte. Au retour, Imladris tire le statut et le dit ; la session « Banc » ne voit aucun indice. À la troisième semaine sans preuve, la ligne passe `aging`, puis `stale` à 30 jours : c'est l'indicateur lui-même |
| **Imladris en déploiement** (CD) à l'heure | battement manquant moins de 90 s : la relecture de 10 min le couvre | rien si ça passe |
| **Le banc éteint** (gondolin désallouée, le cas ordinaire : elle s'éteint à 23:00 UTC) | démarrée par le drill (étape 6), Heartbeat attendu avant la technique ; elle s'éteindra à 23:00 UTC par son extinction quotidienne. Le drill ne l'arrête pas : arrêter n'est pas au contrat d'Orodruin, et ne le sera pas pour ça | le statut dit le démarrage |
| **Le banc détruit**, gondolin renommée ou désinscrite | `not_placed` : refus entier, rien ne part | Imladris : alerte |
| **La télémétrie cassée** (agent, DCR, workspace) | la technique joue ; la détection ne vient pas : `missed` sur un battement de fin d'attente signé, sinon `unknown` | Imladris : alerte ; la session « Banc » sépare les causes : l'indice brut arrivé ou non, la règle qui le voit ou non (§4.3) |
| **Orodruin éteint à l'heure** | le minuteur ne part pas, et rien n'est rattrapé (`Persistent=false`) | Imladris : « not run », par l'alarme d'absence (§4.2) |
| **Orodruin rallumé** (OI3) | `make orodruin-start`, depuis le poste, le met à jour sur la dernière release. Si la release change le drill : `drill_changed` jusqu'au réarmement. Un démarrage planifié (§5) ne met **pas** à jour : la mise à jour part du poste, et la sortie d'Orodruin est fermée | Imladris compare le commit de l'image (dans `drill.json`) à sa propre version : « Orodruin behind ». En retard d'un format signé (SEC21), les runs sont `unknown`, dits |
| **Orodruin reconstruit** (`orodruin-down`, puis `-up`) | le minuteur, l'armement et le registre étaient sur son disque : perdus. Le canal est détruit avec le module, `drill.json` avec lui. Rien ne joue, et rien ne le dit sur Orodruin | Deux cas, qu'Imladris dit chacun à sa façon (DRL2d). **Le canal introuvable** (le module détruit, pas encore relevé) : la liste échoue (404), `channel_unread`, sans `not_run` ni `rearm_expected`, avec mention au délai du silence (le plus grand écart du rythme armé plus un jour : 8 jours au rythme du fichier). **Le canal recréé vide** (après `-up`) : la liste passe, sans permis ; Imladris garde sa dernière copie de `drill.json` (`armed`) : il rend le dernier résultat tant que c'est le créneau de cette occurrence, puis, au créneau suivant, « réarmement attendu » (`no_permit`). « Orodruin silent » n'est promis que quand le permis est listé et que tout concorde (§4.2). DRL1a fait dire à `orodruin-down` : « drill armed: lost, re-arm after up » |
| **Le drill précédent pas fini**, ou une demande, une campagne, un run à la main en cours | le verrou est pris : `busy`, avec ce qui le tient ; jamais attendu, jamais rattrapé. Le registre n'est pas écrit : il se lit et s'écrit sous le verrou | Imladris : alerte (sans mention si une demande de Jonathan le tenait) |
| **gondolin tenue par Glorfindel** (une isolation de la semaine passée, pas levée) | lue avant tout démarrage : sautée tout de suite (`isolated`), rien n'est démarré. Le drill ne lève jamais une isolation | Imladris : alerte « target held since … » |
| **Le contrat passif** (droit changé, sortie rouverte, jeton Graph hors liste) | `passive` et ses codes | Imladris : alerte, avec mention |
| **Un arrêt d'urgence** depuis l'armement | le démarrage planifié désactivé, le permis supprimé ; `drill.json` à `disarmed (killed)`, écrit par le kill ; une occurrence lancée malgré tout, même des semaines plus tard : `no_permit` | Imladris : « disarmed by kill », sans `not_run` |
| **Le permis expiré** (une occurrence manquée, plus de 9 jours sans réécriture) | `no_permit` : rien ne joue jusqu'au réarmement | Imladris : « réarmement attendu », sans `not_run` |
| **L'horloge d'Orodruin** dérive | `off_schedule` au-delà de 30 min ; le registre borne à une fois par jour (23 h d'écart, un créneau joué une fois) quoi qu'il arrive, quel que soit le rythme armé | Imladris : alerte |
| **Le service dépasse `RuntimeMaxSec`** | arrêté (§3.1) : SIGTERM relayé au fil, la fenêtre fermée, l'occurrence `stopped` ; SIGKILL 90 s après | Imladris : alerte |
| **Une release change l'heure du drill** | l'empreinte change : `drill_changed` jusqu'au réarmement ; la Logic App garde son heure jusqu'à l'apply (§5.1) | Imladris : « réarmement attendu », sans `not_run` (§4.2) |

---

## 4. Le rapport, et ce qui fait une alerte

### 4.1 Où il va

**Aucun canal nouveau.** Le drill publie dans le conteneur des fenêtres, sous la même attribution,
ce qui existe déjà :
- les fenêtres ;
- le rapport de chaque run (`runs/<run_id>.json`) ;
- le statut de la demande (`orodruin/requests/<id>.json`).

Il y ajoute deux choses, sans identifiant ni cible, comme le statut des demandes :
- **un champ `drill`** dans le statut de la demande : nom, empreinte, occurrence prévue (l'heure du
  `schedule`). Le lecteur du statut est exact (`exercise_request.STATUS_FIELDS`) : le champ y entre,
  optionnel, dans la même release. Un Imladris plus ancien qu'Orodruin refuse ce statut, et l'occurrence
  est `unknown`, dite. Les états du statut (`exercise_request.STATES`) ne changent pas ;
- **`orodruin/drill.json`**, le pouls du drill : `armed` ou `disarmed` (et pourquoi : `killed`,
  `drill_changed`), le nom, l'empreinte, la prochaine occurrence, la dernière (son heure, son état,
  son code), le commit de l'image. Il est réécrit à l'armement, au désarmement et à chaque
  occurrence, refusée comprise, **sauf** le refus `disarmed` : sans armement lisible, l'occurrence
  ne publie rien (« Nothing runs, nothing is published », `scheduled_drill._occur`, depuis DRL1).
  Imladris le voit par l'alarme d'absence (`not_run`, ou « Orodruin silent »). Après un kill, c'est
  l'opérateur qui l'écrit (§3.1).

**Où va chaque état.**
- Les refus d'avant la demande (`drill_changed`, `off_schedule`, `no_permit`, `permit_mismatch`,
  `busy`, `already_played`, `too_soon`) n'ont pas de demande : ils ne vivent que dans `drill.json`.
  Le refus `disarmed` ne vit nulle part dans le canal : seulement dans le journal de l'occurrence, sur
  Orodruin.
- Depuis DRL2b, le pouls que l'armement écrit (`drill_ops`) porte aussi le rythme armé (`rhythm` :
  `days`, `at`), absent pour un armement sans rythme ; le pouls d'une occurrence le porte depuis
  DRL2a. Depuis DRL2c, Imladris lit les deux formes, du pouls comme du permis. Un
  Imladris d'avant DRL2c refuse ce pouls et le permis qui porte `days` et `at` (`unknown`, de raison
  `pulse_unread` ou `permit_unread`) : Imladris se met à jour d'abord ([`drill-rythme.md`](drill-rythme.md), §12).
- À partir de la demande (§2.3, 9), tout est aussi un statut de demande, avec les états et les codes
  d'aujourd'hui : un refus du contrat, de V1 ou d'une cible est `refused` ; un fil sauté est
  `skipped`.
- `stopped` ne vit que dans `drill.json` : la demande, elle, finit `finished`, son fil `failed`.

Imladris les tire, comme aujourd'hui (`pull_runs`, `runs/orodruin/`), chacun relu contre sa forme, et lit
la liste du canal pour le permis (§2.4). Le lot ajoute un lecteur exact pour `drill.json` et pour le
permis.

**Le préflight et le rapport du banc (BNC1, #682).** DRL1 pourra appeler `make bench-preflight`
avant une occurrence et `make bench-report RUN=<run_id>` après elle : deux cibles en lecture seule,
sans identifiant affiché, dont le JSON (`runs/bench/<run_id>.json`) est prêt pour `docs/proofs.json`
(`docs/operations.md`, « Le banc lisible »).

### 4.2 Le verdict d'une occurrence, et les alertes

**Imladris juge chaque occurrence**, par le code, jamais par le modèle. Il croise trois choses :
- l'heure prévue, tirée de **sa propre copie** du drill (le dépôt, dans son image), au rythme du permis
  quand il en porte un (DRL2c ; jamais celui de `drill.json` seul) ;
- `drill.json`, et le permis, présent ou non dans la liste du canal ;
- le statut de la demande, et le rapport de run.

| État | Ce qu'il veut dire | Alerte |
|---|---|---|
| `proof` | détectée, et la décision rattachée : une preuve, la règle de C1 (nommé `proof`, pas `proven` : « proven » est réservé au statut du catalogue, décision de Jonathan du 18/11) | aucune ; une ligne dans le fil du drill, et la tuile de l'accueil |
| `missed` | la technique a joué, aucune détection, la fin d'attente signée par la watch | **oui, avec mention** : c'est une régression (`regressed` dans la matrice) |
| `unknown` | la mesure n'a pas pu conclure : canal coupé, détection refusée, Orodruin en retard | sans mention la première fois ; **deux de suite, avec mention** : la mesure est cassée |
| `refused` | avant tout appel : `passive`, `watch`, `not_placed`, `not_bench`, `busy`, `off_schedule`, `already_played`, `too_soon`, `no_permit`, `permit_mismatch`, `drill_changed` | oui. Avec mention pour `passive`, `not_placed`, `not_bench`, `off_schedule`, `already_played`, `too_soon`, `permit_mismatch`. Sans mention pour `drill_changed` et `no_permit`, attendus après une release, un kill ou un permis expiré |
| `skipped` | le fil sauté : `isolated`, `not_ready` | oui |
| `stopped` | le service arrêté à `RuntimeMaxSec` | oui |
| `not_run` | le drill armé (ci-dessous), et aucun statut pour l'occurrence 2 h après son heure ; ou `drill.json` plus vieux que le plus grand écart du rythme armé plus un jour (« Orodruin silent » : 8 jours au rythme du fichier, 5 pour mardi et vendredi, 2 chaque jour ; DRL2c) | **oui, avec mention** |
| `rearm_expected` | `drill.json` ou le permis disent une empreinte qui n'est pas celle de la copie d'Imladris (une release a changé le drill, son heure peut-être) ; ou `drill.json` dit `armed` sans permis dans le canal (expiré) ; ou le rythme de `drill.json` n'est pas celui du permis (`rhythm`, DRL2c ; `arming_rhythm` quand c'est le pouls de l'armement, DRL2d). Dit tout de suite, même au créneau commun aux deux rythmes : le résultat de l'occurrence de ce créneau reste dans l'historique, la raison le dit (DRL2d) | oui, sans mention : « réarmement attendu » |
| `self_disarmed` | le permis est dans le canal, mais `drill.json` dit `disarmed` | oui, avec mention : « permis présent, Orodruin se dit désarmé » |
| `channel_unread` | le dernier tirage n'a pas pu lister le canal : l'état du permis est inconnu | oui, sans mention : « canal illisible » ; **avec mention** au délai du silence, puisqu'il tait aussi « Orodruin silent » : le plus grand écart du rythme lu (le permis, sinon le fichier), plus un jour — 8 jours au rythme du fichier, 5 pour mardi et vendredi, 2 chaque jour (décision du 09/12, DRL2d). Ni `not_run` ni `rearm_expected` |

**L'alarme d'absence** (`not_run`) vit chez l'observateur. Orodruin éteint ne peut pas dire qu'il
n'a pas tourné. Imladris ne l'arme que si **tout** concorde :
- le dernier tirage a pu lister le canal ; sinon l'état du permis est inconnu, et Imladris dit « canal
  illisible » sans armer ni `not_run` ni `rearm_expected` (avec mention au délai du silence du rythme
  lu, DRL2d) ;
- le permis est dans la liste du canal, à son dernier tirage ;
- `drill.json` dit `armed` ;
- l'empreinte du permis et celle de `drill.json` sont celles de **la copie du drill d'Imladris**, dont il
  tire l'heure prévue ;
- le rythme de `drill.json` est celui du permis (DRL2c). Le pouls de l'armement, qui ne dit encore
  aucune occurrence, peut n'en porter aucun ; s'il en porte un autre que celui du permis, c'est
  « réarmement attendu » de raison `arming_rhythm` (DRL2d). Un pouls qui dit une occurrence sans
  rythme, sous un permis qui en porte un, est « réarmement attendu » (`rhythm`).

Ce qu'Imladris croit d'Orodruin, ici, est borné : `drill.json` à `armed`, écrit par Orodruin, est une
des conditions. Orodruin ne peut pas taire l'alarme en gardant le permis : un permis présent avec un
`drill.json` qui se dit `disarmed` alerte (`self_disarmed`). Mais son identité a le droit d'écrire
le conteneur du canal (`Storage Blob Data Contributor` sur `exercises`), et peut donc supprimer le
permis : l'alarme se tait alors comme après un désarmement de Jonathan. Un Orodruin compromis n'en a
pas besoin pour attaquer (§7).

Un drill jamais armé, désarmé par Jonathan ou tué n'alerte pas. Après une release qui change le
drill (son heure comprise), les empreintes ne concordent plus : pas de `not_run` à une heure que
l'Orodruin d'avant ne connaît pas, mais « réarmement attendu ».

**Où.**
- **Dans la console** : une ligne « Drill » sur la page de Dagorlad (« Weekly drill » avant DRL2c : le
  rythme suivi, celui du permis ou du fichier, la dernière occurrence, son état, la prochaine, la
  prochaine permise après un réarmement trop proche, l'armement, et les commandes à copier pour un
  autre rythme — le check, l'apply de la Logic App (`make orodruin-plan` puis `make orodruin-lock`),
  l'armement — ou, sous `rearm_expected`, au même rythme, le check puis l'armement, le check disant si
  l'apply vient d'abord (DRL2g), qu'elle ne lance jamais), et les vues existantes : Runs, la matrice de couverture, la
  tuile de la dernière preuve (qui dit quand elle vient du drill, §1.1).
- **Dans Discord** : par le **bot de Glorfindel**, celui du produit, qu'Imladris tient déjà, dans un fil à
  lui (« drill · banc-hebdo »). Le texte passe par `chat_text.py`, sans autre mention que le rôle
  configuré. Le jeton du bot de l'atelier ne va jamais sur Imladris, et Orodruin n'a pas de sortie vers
  Discord : ni l'un ni l'autre ne change (décision 4).
- **La carte d'exercice** elle-même reste dans TO JUDGE, marquée, avec le verdict proposé de VP1
  (§8).

**La décision de la watch en `loop` (ENQ7, #1528).** Avec l'enquête en boucle allumée sur Imladris
(`GLORFINDEL_ENQUIRY=loop`), la décision d'une occurrence réserve ses 8 appels (3 tirages, 5 tours), au-dessus de la
part des exercices au plafond par défaut (10 − 4 = 6). Sans `GLORFINDEL_MODEL_CALLS_PER_MIN=12` dans `host.env`,
chacune de ses décisions devient une carte `undecided_detection` (« exercise_share »), avec la carte
`model_budget_tripped` « exercises cannot reach the model in this enquiry mode… » : le drill n'atteint jamais le
modèle. La ligne se pose avec `loop` ([`operations.md`](../operations.md), « Allumer pour de bon (1.0) »).

### 4.3 Comment la session « Banc » le lit

BRO1 donne à la session « Banc » le rôle **Lecteur Log Analytics sur le seul workspace du banc**.
Elle ne lit ni Imladris, ni le canal, ni Orodruin. Elle n'est donc pas un second lecteur du rapport d'Imladris,
mais un **témoin indépendant**, qui relit dans le workspace ce qui aurait dû s'y écrire.

**La fenêtre qu'elle relit.** Elle ne connaît pas le T0 du fil (il est dans le canal) : elle prend
l'heure prévue par le `schedule`, de 5 min avant à 75 min après (le service, `RuntimeMaxSec`, plus
le délai d'`expectations/banc-hebdo.yaml`).

1. **La règle attendue, rejouée** : la requête KQL de la règle que nomment les attentes, prise dans
   le dépôt. Une règle porte son propre filtre relatif (`ago(…)`) : rejouée des heures après, elle
   exclurait l'occurrence et dirait « ne matche pas » à tort. Ses `ago(…)` sont donc réécrits pour
   remonter au début de la fenêtre, et la requête est bornée à la fenêtre, comme le fait
   `glorfindel/campaign_replay.py` (`would_have_caught`). Matche-t-elle sur la cible ? C'est la
   preuve que la détection *pouvait* se faire, sans Imladris.
2. **L'indice brut** : la ligne que la technique écrit (pour T1136.001, `new user: name=` en
   `auth`/`authpriv`, étiquetée `useradd`), sur la cible. Elle sépare « rien n'est arrivé » de « la
   règle ne voit plus ».
3. **Le Heartbeat de la cible** : allumée ou non, à l'heure.
4. **Le journal d'activité** (si AL1 l'envoie au workspace) : un Run Command, et un démarrage, dont
   l'appelant est l'identité d'Orodruin, à l'heure. Son identifiant vient de la configuration de la
   session, jamais du dépôt.

| La règle matche | L'indice brut | Le Heartbeat | Lecture |
|---|---|---|---|
| oui | oui | oui | la détection était possible : si Imladris dit `missed`, c'est la watch (ou le canal) |
| non | oui | oui | **la règle régresse**, ou l'ingestion a changé de forme |
| non | non | oui | la technique n'a pas joué (voir le statut), ou la télémétrie Syslog est coupée |
| non | non | non | la cible n'était pas allumée : `not_ready`, `not_placed`, ou le drill n'a pas tourné |

Elle rend son constat à Jonathan (et l'Orchestre le range). Elle n'écrit rien sur Azure, et ne lance
rien : la règle « jamais seule : une attaque sur le banc » vaut toujours pour **toutes** les
sessions. Le drill n'est lancé que par le minuteur que Jonathan a armé. Ses requêtes sont écrites
dans le dépôt (le lot BRO1), relues comme le reste.

---

## 5. Le coût, et l'extinction

### 5.1 Orodruin doit être allumé à l'heure

Aujourd'hui, Orodruin est éteint entre les sessions (`orodruin-stop` désalloue), et un minuteur sur
une VM désallouée ne part jamais. Trois façons étaient possibles ; Jonathan a retenu (b)
(décision 1) :

| | Comment | Coût d'Orodruin | Ce que ça ouvre |
|---|---|---|---|
| **(b) retenue** : démarrage planifié côté Azure | une Logic App (Consumption), avec sa propre identité managée. Elle démarre Orodruin à T − 20 min. Une extinction quotidienne d'Orodruin à 23:00 UTC (le planning DevTest, qui désalloue), comme le banc | environ 4 h 20 par semaine, quelques euros par mois | une identité de plus, qui ne peut qu'allumer Orodruin (§7) ; une ressource Terraform dans `infra/orodruin/` (DRL1c) ; l'extinction de 23:00 UTC vaut aussi les autres jours : elle protège d'un Orodruin oublié allumé la nuit, et coupe une session tardive de Jonathan (décision 1) |
| (a) allumé en continu, écartée | rien de neuf | D2als_v6 : environ 61 € par mois, le chiffre de la VM d'Imladris, de même taille ; environ 27 € en B2als_v2 si le quota le permet | l'hôte qui tient l'identité des injecteurs, allumé tout le temps : SSH ouvert à l'IP de l'opérateur seulement, sortie fermée, mais plus de temps exposé |
| (c) Jonathan l'allume | — | — | n'est plus un drill automatique : écartée |

**L'identité du démarrage planifié (b)** :
- un **rôle personnalisé** qui ne porte qu'une action, `Microsoft.Compute/virtualMachines/start/action` ;
- son `assignable_scopes` est le groupe d'Orodruin (`azurerm_resource_group.host`), jamais le banc ;
- il est attribué à l'identité de la Logic App **à la portée de la VM d'Orodruin** seule.

C'est une hypothèse à mesurer : l'action d'ARM de la Logic App peut demander aussi
`virtualMachines/read`. Si oui, on l'ajoute, à la même portée, et la mesure le dit.

**Son heure.** Terraform la tient d'une variable, `drill_autostart_at` (les jours et l'heure,
T − 20 min : `tue 18:40` UTC ; `tue,fri 18:40` pour `DAYS=tue,fri AT=19:00`, DRL2b).
`orodruin-drill-arm` relit la Logic App et refuse d'armer si elle ne réveille pas Orodruin chaque
jour armé, et aucun autre, à l'heure du rythme armé moins 20 min, chaque jour reporté au-delà de
minuit ; il dit « apply first » et la valeur de `drill_autostart_at` à poser. Un rythme changé
demande donc cette valeur dans le `.tfvars`, un apply du module, puis le réarmement. L'armement
refuse aussi un drill que l'extinction de 23:00 UTC couperait, et `orodruin-drill-check` dit l'état
de la Logic App face à l'armement (DRL1e, §16).

**Son état.** Terraform la crée **désactivée**, et ignore ensuite son état
(`lifecycle { ignore_changes = [enabled] }`). Seuls `orodruin-drill-arm` l'active, et
`orodruin-drill-disarm` et le kill la désactivent, par l'identité de l'opérateur. Sans cela, un
`make orodruin-lock` après un kill la rallumerait.

**Si la Logic App ne tient pas à la mesure** (certitude par la mesure), les autres moyens :
- un runbook Azure Automation : plus lourd (un compte, un runbook, un planning, une identité) ;
- `Microsoft.ComputeSchedule` (les actions planifiées sur des VM) : plus simple s'il existe dans la
  région ; sa disponibilité et son API restent à confirmer.

**Codé par DRL1c** (§14) : un modèle ARM qui porte l'état `Disabled` lui-même, plutôt que
`azurerm_logic_app_workflow` et `ignore_changes`, que le fournisseur ne tiendrait pas (§14).

Avec (b), le démarrage planifié ne met pas à jour l'image (§3.2) : après une release, Jonathan lance
`make orodruin-start` ou `make orodruin-update` depuis son poste, comme il le fait déjà (OI3). Sinon,
Imladris dit « Orodruin behind ». **À mesurer** : la Logic App, son identité, son rôle à la portée d'une
VM, le délai jusqu'à docker prêt.

### 5.2 Les VM du banc

gondolin s'éteint chaque jour à 23:00 UTC (le planning DevTest de Celebrimbor). Le drill la démarre
s'il le faut (§3.1, son droit `start` est déjà au contrat, sur chaque VM inscrite), et la laisse
s'éteindre à 23:00 UTC. L'occurrence à 19:00 UTC la garde donc allumée environ 4 h :
- assez pour la grâce de la fenêtre, la décision de la watch, et que Jonathan regarde le soir même ;
- peu pour le coût.

Un drill tôt le matin la garderait allumée 15 h. bree reste hors du drill : allumée en continu, mais
jamais inscrite, et elle porte la vraie charge de la pré-observation.

### 5.3 Ce que coûte une occurrence

| Poste | Ordre de grandeur, à mesurer |
|---|---|
| Orodruin, (b) | environ 4 h 20 de D2als_v6 par semaine |
| gondolin | environ 4 h de D2as_v6 par semaine, quand elle était éteinte |
| L'instantané que la watch déclenche (T1136.001 → snapshot) | un point de sauvegarde à la demande, expirant à 30 jours : 4 à 5 à la fois sur gondolin |
| La décision du modèle, sur Imladris | un appel par occurrence |
| Journaux, canal, Logic App | négligeable |
| Chaos Studio | rien : pas de panne |

Ordre de grandeur, à confirmer au banc : moins de 10 € par mois avec (b) ; environ 60 € avec (a).

Ces chiffres valent pour une occurrence par semaine, le rythme du fichier. Depuis DRL2b (l'image le
lit depuis DRL2a), l'armement peut porter jusqu'à sept jours : le coût d'Orodruin et de gondolin croît avec le nombre de jours
armés, une occurrence par jour au plus ([`drill-rythme.md`](drill-rythme.md), §9). Imladris suit le
rythme armé depuis DRL2c : la ligne « Drill » de la console dit le rythme, et les commandes à copier pour
en changer.

---

## 6. Ce qui reste à Jonathan, et ce qui est à mesurer

### 6.1 Les gestes de Jonathan

La règle « une attaque sur le banc reste à Jonathan » change ainsi, **pour ce drill seul** : son
geste n'est plus chaque attaque, mais **l'armement**. Il le refait à chaque changement de ce qui
attaque. Aucune session n'arme, ne déclenche ni ne réarme le drill. La ligne « Jamais seule » de
`CLAUDE.md` le dira quand le code sera fusionné : rien ne change tant que rien n'est armé.

1. Relire cette conception (avec la relecture Opus 5.5).
2. Appliquer DRL1c, le module d'Orodruin, son plan relu (`make orodruin-plan`, puis
   `make orodruin-lock`, qui en est l'apply). Aucun droit de plus pour l'identité d'Orodruin : le droit
   `start` est déjà au contrat (`injector_vm`, `infra/orodruin/main.tf`).
3. Mettre Orodruin sur une release. Si `make orodruin-start` signale une image de développement
   (issue de `make orodruin-push-dev`), lancer d'abord `make orodruin-push REF=<la release>`.
   L'armement inscrit l'empreinte du drill de l'image en place. Si une nouvelle image change cette
   empreinte après l'armement, l'occurrence refuse avec `drill_changed`. Un permis dont l'empreinte
   diffère de celle de l'armement donne `permit_mismatch`.
4. `make orodruin-drill-check DRILL=banc-hebdo TARGETS=vm-celebrimbor-gondolin`, à blanc.
5. `make orodruin-drill-arm DRILL=banc-hebdo TARGETS=vm-celebrimbor-gondolin`.
6. **La première occurrence** : celle du minuteur, à son heure, Jonathan présent (la console ouverte,
   `make orodruin-kill` à portée). Pas de lancement « tout de suite » : ce serait le chemin que le
   drill refuse (`off_schedule`).
7. Après chaque release qui change le drill (`drill_changed`) : relire, réarmer. Après chaque release
   tout court : mettre Orodruin à jour (OI3). Après une reconstruction d'Orodruin : réarmer.
8. Désarmer (`make orodruin-drill-disarm`), ou l'arrêt d'urgence, quand il le veut.
9. Changer le rythme (DRL2). D'abord Imladris, par la release (son CD) : depuis DRL2c, il lit le
   rythme dans le permis et suit les jours armés ; un Imladris d'avant dit `unknown` d'un pouls qui
   porte un rythme. Puis `drill_autostart_at` dans le `.tfvars` (`"tue,fri 18:40"`), un apply
   (`make orodruin-plan`, puis `make orodruin-lock`), puis un réarmement avec les jours et l'heure
   voulus (`make orodruin-drill-check … DAYS=tue,fri AT=19:00`, à blanc, puis
   `make orodruin-drill-arm` avec les mêmes arguments). Un armement de DRL1 sans rythme joue au
   rythme du fichier, sans réarmement ; mais le premier apply après DRL2b redéploie la Logic App (son
   paramètre `weekDays` change) et la remet `Disabled` : réarmer juste après
   ([`drill-rythme.md`](drill-rythme.md), §12, « Les gestes de Jonathan »). La console montre les
   commandes à copier pour un autre rythme (`make orodruin-drill-check … DAYS=… AT=…`, puis
   `make orodruin-plan` et `make orodruin-lock`, `drill_autostart_at` posé comme le check le dit,
   puis `make orodruin-drill-arm`, DRL2f) et, sous `rearm_expected`, au même rythme, le check puis
   l'armement, le check disant si l'apply vient d'abord (DRL2g) ; elle n'arme rien.

### 6.2 À mesurer au banc

1. Le minuteur part à l'heure, dans le conteneur durci. Le journal précède chaque appel, le démarrage
   de gondolin compris.
2. Le démarrage planifié (b) :
   - la Logic App allume Orodruin, avec le seul droit `start/action` (ou dit qu'il lui faut `read`) ;
   - son identité ne peut rien d'autre : une tentative sur une autre VM échoue ;
   - l'extinction de 23:00 UTC désalloue ;
   - un `make orodruin-lock` après une désactivation ne la réactive pas ;
   - (DRL1c, §14) le déploiement garde `timeZone: UTC` avec son `startTime`, son `Z` compris (DRL1f :
     sans lui, Azure refuse le modèle) ; l'action démarre la VM sans
     suivre l'opération (`DisableAsyncPattern`) ; un apply qui redéploie le modèle (une heure changée) la
     remet `Disabled`, et l'identité de la Logic App ne change pas ;
   - juste après l'apply, un second `make orodruin-plan` ne dit aucun changement : sinon, un écart
     permanent (sur `template_content`, par exemple) redéploierait la Logic App à chaque `orodruin-lock`,
     et la désarmerait à chaque fois.
     **Mesuré le 02/12 (DRL1g, #1520) : l'écart était là.** Après un `make orodruin-lock`, le second plan
     mettait encore le déploiement à jour sur place : `template_content` différait par la casse des
     `type` des `parameters` et des `outputs` (Azure garde `String`, `Int`, `Object` ; le modèle écrivait
     `string`, `int`, `object`) et par la `metadata` de la racine (le modèle la portait, le déploiement
     relu ne la rend pas) ; rien d'autre (`$schema`, `contentVersion`, `resources` inchangés). Par
     contrecoup, l'attribution de rôle était remplacée (`principal_id` « known after apply »), même
     identité. Le modèle est désormais écrit dans la forme qu'Azure garde (§14). **Reste à mesurer** :
     après le prochain `orodruin-lock`, le second `orodruin-plan` dit « No changes », l'attribution
     comprise (l'hypothèse : elle n'était remplacée que parce que la sortie du déploiement était
     recalculée) ;
   - `orodruin-down` l'emporte (le fournisseur supprime ce que le déploiement a posé).
3. gondolin démarrée à froid par le drill :
   - le délai jusqu'au premier Heartbeat (le budget de 10 min tient-il ?) ;
     **Mesuré le 08/12 : premier Heartbeat 54 s après l'appel de démarrage (19:00:45Z → 19:01:39Z), le
     budget de 10 min tient.**
     **08/12, le défaut de lecture (DRL1h, #1897)** : l'occurrence du 08/12 a pourtant sauté son fil
     `not_ready`. `Arm.last_heartbeat` ne lisait que la forme de l'API directe (`tables`, `rows`), et
     ARM répond `Tables`, `Columns`, `ColumnName`, `Rows` : aucune heure lue, toute occurrence sautée,
     cible allumée ou non. Corrigé par un seul lecteur partagé avec Gothmog (`eregion_core/log_query.py`),
     qui lit les deux formes, la première table seule (la troisième, le statut de la requête, porte un
     `Timestamp` qui n'est jamais un Heartbeat) ; prouvé sur la réponse relevée, et sur une occurrence
     de bout en bout. Reste à voir jouer l'occurrence du 15/12 ;
     **08/12, la fraîcheur bornée des deux côtés (DRL1i, #1903)** : la relecture croisée de DRL1h a
     relevé deux défauts de `_ready`, d'avant DRL1h et atteignables depuis qu'il lit le Heartbeat. B1 :
     un `LastSeen` futur rendait la cible prête ; il faut désormais `beat <= now + 60 s`, et la requête
     écarte ces heures avant son `max`, pour qu'une seule ne masque pas un battement valide. B2 : la
     borne basse d'une VM déjà allumée restait celle du départ du drill pendant les nouvelles
     tentatives (un 503, puis un battement de 10 min 29 s pris pour frais) ; elle se recalcule à chaque
     lecture. Prouvé sur des occurrences de bout en bout, sans Azure ;
     **08/12, la borne du démarrage à froid prouvée (DRL1j, #1905)** : la relecture de DRL1i a relevé
     qu'aucun test ne tenait la borne basse d'une VM démarrée par le drill (son démarrage, pas le seul
     budget de 10 min) : la retirer laissait tout vert, et une VM arrêtée quelques minutes avant
     l'occurrence (un `vm-shutdown` de Gothmog, un arrêt à la main) aurait été prise pour prête sur son
     dernier battement d'avant l'arrêt. Deux occurrences de bout en bout la tiennent désormais (le
     battement d'avant le démarrage écarté, le premier d'après accepté), et le faux des tests ne bat
     plus dans le futur après le démarrage. Un battement écarté se dit en une ligne par borne (§3.1) :
     le 15/12, un saut dû à l'horloge se lira dans le journal, sans rejouer la requête à la main ;
   - la ligne Syslog d'une technique jouée juste après, perdue ou non ;
   - la latence de détection, à comparer aux 117–144 s mesurées sur une VM chaude.
4. L'alarme d'absence d'Imladris : Orodruin éteint à l'heure → `not_run` deux heures après.
5. Imladris arrêté à l'heure → refus `watch` ; dit au retour d'Imladris.
6. Un arrêt d'urgence :
   - le démarrage planifié désactivé avant l'arrêt de la VM, le permis supprimé, `drill.json` à
     `disarmed (killed)`, aucun `not_run` ;
   - l'occurrence suivante `no_permit`, même après `make orodruin-lock` et un démarrage à la main,
     jusqu'au réarmement ;
   - **le kill, puis 10 jours, puis `orodruin-lock` et un démarrage un mardi à 19:00 : rien ne joue**
     (la rétention a passé : seul le permis comptait, et il n'est plus là).
7. Une release qui change le drill → `drill_changed`.
8. La session « Banc » (BRO1) : la règle rejouée, ses `ago(…)` réécrits, matche sur l'occurrence ;
   l'indice brut se lit.
9. Le coût réel d'une semaine : Orodruin, gondolin, les points de sauvegarde.
10. `OnCalendar` en UTC, et l'horloge d'Orodruin.
11. L'arrêt du service : `docker stop --time 90` sur un conteneur lancé avec `--init` ; SIGTERM
    relayé au fil, sa fenêtre fermée, l'occurrence `stopped`. Et le nettoyage de l'atomic par Run
    Command : tient-il dans les 75 s, une seule Run Command à la fois sur la VM, ses reprises
    pouvant aller jusqu'à 315 s ?
12. Le permis expiré : une occurrence manquée, puis la suivante → `no_permit`, et Imladris dit « réarmement
    attendu ».

---

## 7. Le modèle de menace : une frontière de plus (proposée)

_Écrite par DRL1a dans [`modele-de-menace.md`](modele-de-menace.md), en **§10** du tableau des
frontières : le §9 y est devenu celui du téléphone (MOB1), après cette conception. Le texte ci-dessous
garde son numéro d'origine._

**9. Le minuteur d'Orodruin.** Jusqu'ici, chaque attaque sur le banc partait d'un geste humain : une
commande, une demande portée par SSH. Le minuteur en lance une sans geste à chaque fois.
- **De confiance** : l'opérateur qui arme ; l'image vérifiée ; l'hôte (root).
- **Ce qui traverse** : trois entrées décident (l'heure, l'armement, le drill de l'image). Ce qui
  vient du dehors (V1, le permis d'armement, l'état des cibles) ne peut que refuser. Vers le dehors
  partent les mêmes appels qu'une demande (le démarrage de la cible en plus), et les statuts publiés.

| | Menace | Ce qui la tiendrait |
|---|---|---|
| S | Quelqu'un fait jouer une attaque à Orodruin sans Jonathan : par Imladris, par le canal, par la console | Orodruin ne tire ni n'écoute rien. Seuls le drill de l'image, l'armement du disque et l'heure de l'horloge peuvent déclencher ; ce qui vient d'Imladris ou du canal (V1, le permis) ne peut que refuser |
| T | Le contenu du drill change : une PR, une release, une image | La PR relue ; l'image vérifiée à son envoi (CI3) ; l'empreinte du fichier entier, épinglée à l'armement : un drill changé est refusé jusqu'au réarmement de Jonathan |
| T | Le drill joue plus souvent que prévu : un `OnCalendar` réécrit, le service déclenché à la main, une horloge fausse | Une fois par jour au plus depuis DRL2a (23 h d'écart, un créneau jamais rejoué ; 6 jours avant) : le registre, lu et écrit sous le verrou, écrit avant le jugement ; illisible, rien ne joue ; l'heure dans les 30 min d'un créneau du rythme armé, borné par le plafond de l'image, revérifiée une fois le verrou pris (DRL2d) ; jamais rattrapé (`Persistent=false`) ; un run à la fois (le verrou) |
| E | Le drill atteint une VM hors du banc, ou joue une technique destructive | La zone `bench` exigée au jugement **et avant chaque fil** (`zones` rejugé dans `_recheck`), plus stricte que la règle de production ; le catalogue de l'image relu à chaque occurrence (implémentée, non destructive, bibliothèque publique) ; les cibles nommées à l'armement, jamais `all` ; puis toutes les gardes de DG-b et d'O0 |
| E | L'identité du démarrage planifié (b) | Un rôle personnalisé, une seule action (`start/action`), attribué à la portée de la VM d'Orodruin, assignable dans son seul groupe. Compromise, elle n'allume qu'Orodruin, dont le minuteur ne joue qu'à son heure et sous son contrat |
| R | Une occurrence sans trace | Le journal avant chaque appel, démarrage compris (O1), sur l'hôte et dans le canal (SEC5) ; le registre des occurrences ; `drill.json` ; l'alarme d'absence sur Imladris |
| D | Un drill qui s'emballe, ou qui use le banc | Les trois plafonds ; `RuntimeMaxSec`, un arrêt qui ferme les fenêtres ; le nettoyage de l'atomic (le compte créé, retiré) ; les points de sauvegarde expirent à 30 jours |
| D | Le drill masque un vrai incident sur sa cible | La fenêtre ne marque que ses cibles, pour un temps borné (B2, H-1) ; une carte d'exercice reste devant l'opérateur, marquée ; VP1 propose, ne pose jamais. **Le calendrier est public** (le `schedule` est dans le dépôt ; depuis DRL2a, un rythme armé autre que celui du fichier ne l'est plus, mais Imladris le lit (DRL2c), dans le permis recoupé avec le pouls) : quelqu'un sait à quelle heure, chaque jour armé (chaque semaine au rythme du fichier), ce que fait gondolin est d'abord lu comme un exercice. **Impact faible, assumé** : le banc seul, jusqu'à environ une heure par jour, aucune donnée réelle, et c'est Jonathan qui juge la carte (décision 7) |
| I | Ce que le drill publie | Ce que publient déjà les demandes : ni identifiant, ni cible, ni abonnement. Le nom du drill, son empreinte et ses heures sont ceux du dépôt public |
| S | Un verdict proposé forgé : une fenêtre ou un statut qui se dit du drill | Imladris lit le drill dans **sa propre copie** (`load_file(…, SHIPPED)`), et les attentes dans son image, jamais dans le canal ; l'empreinte annoncée doit être celle de cette copie ; un verdict proposé n'est jamais compté (VP1) |
| D | Le minuteur repart après un arrêt d'urgence | Un permis fermé par défaut : le kill le supprime, une occurrence l'exige, et sa réécriture conditionnelle ne recrée jamais un permis supprimé ; la rétention du canal le fait expirer, jamais revenir. Le kill désactive aussi le démarrage planifié, juste après la révocation, et écrit `drill.json` désarmé ; un apply ne réactive pas le démarrage planifié ; seul un réarmement relance |

**Ce qui resterait ouvert**, dit neutre :
- root sur Orodruin peut déjà lancer tout injecteur sous le contrat (la limite de DG-b) : le minuteur
  ne lui donne rien de plus. L'armement et le registre, sur son disque, sont à sa main ;
- le permis est dans un conteneur où Orodruin écrit (il le réécrit à l'identique). Il évite une
  reprise par mégarde, pas celle d'un Orodruin compromis, qui n'en a pas besoin ;
- Imladris en panne, aucune alerte sur l'instant : l'indicateur de la dernière preuve finit par le dire ;
- un Orodruin reconstruit perd minuteur et armement sans rien dire, jusqu'à « Orodruin silent » ;
- l'identité d'Orodruin peut supprimer le permis et écrire `drill.json` à `disarmed` : Imladris y voit un
  désarmement de Jonathan, sans alerte. Un Orodruin compromis peut ainsi taire l'alarme d'absence ;
  il n'en a pas besoin pour attaquer.

**Une décision assumée de plus** : « Un minuteur attaque le banc sans geste humain à chaque fois
(DRL1, décision de Jonathan, 06/11). Ce qui le borne : une technique publique et non destructive, la
zone `bench` seule, une fois par jour au plus (au rythme armé ; une fois par semaine au rythme du fichier,
DRL2a), sous le contrat d'Orodruin et V1, l'armement par Jonathan,
refait à chaque changement du drill. »

---

## 8. Ce que verra Glorfindel, et VP1

### 8.1 Ce que la watch voit

Comme le 31/10, rien de plus :
- **sur gondolin**, une ligne `useradd` « new user: name=… » ;
- **le RulePoller** : `t1136-001-local-account-creation-linux-v1` matche, après la latence d'ingestion
  (117–144 s mesurées, `expected_latency_s: 480`) ;
- **le cycle** : sa source est `exercise`, puisqu'une fenêtre couvre gondolin à cette heure, avec
  l'identifiant du run et celui de la demande ;
- **la décision** : le 31/10, un instantané recommandé à 35 %, sous le seuil de 0,7, escaladé ;
- **la carte** : dans TO JUDGE, marquée exercice (« ⚑ exercise · run … »).

**Ce que le mode de gondolin change.** gondolin est en `non_disruptive` (depuis le 01/11), et le
drill ne change pas ce mode (décision 8). Une
action autonome (`snapshot`, `isolate_vm`…) part seule **au-dessus du seuil de confiance**, et reste
une proposition escaladée **en dessous** (`docs/glorfindel.md`). Le modèle n'est pas déterministe :
une semaine, il peut isoler au-dessus du seuil. gondolin reste alors tenue jusqu'à ce que Jonathan
la libère. L'occurrence suivante est sautée (`isolated`), et c'est dit.

**Glorfindel reste aveugle.** Les attentes ne vont ni dans la fenêtre, ni dans la demande, ni dans
`_build_user_message()`, ni au modèle. Le lot ne touche à aucune des trois zones du prompt, et ne
demande donc pas le run de bout en bout. La source `exercise` ne baisse aucune garde : le label ne
sert qu'au rapport et à la carte, comme pour tout exercice.

DRL1a le prouve en étendant `tests/unit/test_dagorlad_blind.py`. Avec, présents sur l'hôte de la
watch :
- le statut de la demande avec son champ `drill` ;
- `runs/orodruin/drill.json` et le permis d'armement ;
- `expectations/banc-hebdo.yaml` ;

le message de `_build_user_message()` reste identique, à l'octet, à celui d'avant. Un mutant le
garde (§9).

### 8.2 Ce que le drill déclare pour VP1

VP1 propose un verdict à une carte d'exercice qui correspond à la détection attendue : la bonne
règle, la bonne cible, dans la fenêtre. Il lit, **sur Imladris** :

| Ce qu'il compare | D'où il le lit |
|---|---|
| le drill | **sa copie dans l'image d'Imladris**, par `drill.load_file(<image>/drills/<nom>.yaml, SHIPPED)`, jamais `drill.find` (qui préfère la couche de l'instance : un drill de la console du même nom prendrait sa place) ; son nom et son empreinte égaux à ceux du statut de la demande (`drill`) |
| la règle attendue | `expectations/<nom>.yaml`, dans l'image d'Imladris, l'attente du fil au même rang et de la même expérience |
| le délai | `within_s` de l'attente, après le T0 du fil (l'heure de l'appel de l'atomic, le rapport du run) |
| la cible | la VM du fil : celle de la fenêtre (`targets`) **et** celle du rapport (`metrics.resource_id`), les deux égales |
| la fenêtre | début, fin, et 15 min de grâce (`GRACE_AFTER_S`) |
| le lien carte ↔ run | la carte est `exercise`, son `exercise_run` est ce run, ce run est un fil de cette demande (`metrics.request`) |

Il propose seulement si **tout** concorde, sur **une seule** carte par fil :
- la règle d'une carte est celle de l'attente ;
- sa VM est la cible ;
- son heure tombe dans `[T0, T0 + within_s]`, et dans la fenêtre ;
- la carte est la première de ce run et de cette règle.

Une carte d'une autre règle, d'une autre VM, hors de la fenêtre, une seconde carte, un drill dont
l'empreinte ne concorde pas (Orodruin et Imladris sur deux versions) : pas de proposition, et la raison
est dite.

VP1 propose sur la **détection**, pas sur la qualité de la décision. Le drill ne déclare aucune
décision attendue : le dire, ce serait juger le modèle par une attente écrite côté rouge, et la
décision reste à Jonathan. Le nom du verdict proposé, et son registre à part des verdicts posés,
sont à VP1. Le drill lui donne ce qu'il lit, rien de plus.

**Statut : fait (VP1, #615, 18/11)** — ce qui en a été codé, et ses choix, au §12.

---

## 9. Le code à venir (proposé)

| Lot | Contenu | Où |
|---|---|---|
| **DRL1a** (Orodruin, cœur) | `schedule` dans le lecteur de drill ; `drills/banc-hebdo.yaml` ; `expectations/banc-hebdo.yaml` et son lecteur exact ; `COPY drills/` dans l'image des injecteurs (jamais `expectations/`), `COPY expectations/` dans celle de Glorfindel, et leur test ; `eregion_core/scheduled_drill.py` (l'armement, les gardes de §2.3, le verrou et son descripteur passé au runner, le registre sous le verrou, le démarrage de la cible et le Heartbeat, la demande, le permis exigé et réécrit sous `If-Match`, `drill.json`, le `launch` du drill par `Popen`, le gestionnaire SIGTERM qui relaie et attend) ; le paramètre `zones` du runner, passé à `exercise_plan.judge` (premier jugement et `_recheck`) ; le permis écrit par `orodruin-drill-arm`, supprimé par `-disarm` et le kill ; la fenêtre d'un fil bornée par son temps restant ; le champ `drill` du statut, optionnel dans son lecteur exact ; les cibles Make `orodruin-drill-check`, `-arm`, `-disarm` ; les unités systemd ; le pas « drill » du kill ; la ligne de `orodruin-down` ; le gestionnaire SIGTERM d'`annatar wire` (dit à la session Annatar) ; le test de CI drill ↔ attentes ↔ catalogue ↔ règles ; l'extension de `test_dagorlad_blind.py` | `eregion_core/`, `drills/`, `expectations/`, `annatar/Dockerfile`, `glorfindel/Dockerfile`, `annatar/cli.py`, `Makefile`, `infra/orodruin/kill.py` |
| **DRL1b** (Imladris) | le verdict de chaque occurrence, l'alarme d'absence, les alertes par le bot de Glorfindel, la ligne « Weekly drill » de la console, la tuile de la dernière preuve qui dit le drill ; les lecteurs exacts de `drill.json` et du permis, jugé par la liste du canal ; l'alarme d'absence armée seulement sur des empreintes égales à la copie d'Imladris, sinon « réarmement attendu » | `eregion_console/`, `glorfindel/` (le pull, le bot) |
| **DRL1c** (Terraform, fait, §14) | la Logic App, créée désactivée et son état ignoré, son heure tirée de `drill_autostart_at` ; son identité ; son rôle personnalisé (`start/action` seul, assignable dans le groupe d'Orodruin, attribué à la VM d'Orodruin) ; l'extinction de 23:00 UTC | `infra/orodruin/` |
| **DRL1d** (Orodruin, fait, §15) | le service du drill lancé aux options des runs d'Annatar (`ORO_HARDEN` puis `ORO_EXEC_HOME`), la parité avec le `Makefile` tenue par un test | `infra/orodruin/drill_ops.py` |
| VP1, BRO1 | ce qu'ils lisent du drill et des attentes (§4.3, §8.2) | leurs lots |

**Tests hermétiques** : faux `systemd`, fausse horloge, faux Azure, faux canal. Aucun appel Azure ni
au modèle, un `HOME` jetable.

**Mutants proposés** (la plage, à demander à l'Orchestre) :
- l'empreinte non comparée ;
- la zone `production` admise au jugement ;
- **la zone `production` admise au rejugement** (`zones` ignoré dans `_recheck`) ;
- une technique destructive, ou une panne, admise ;
- `too_soon` ou `off_schedule` sautés ;
- **le registre lu hors du verrou** ;
- le registre écrit avant `off_schedule` (un déclenchement à la main consomme la semaine) ;
- le descripteur du verrou non passé au runner (`busy` à chaque occurrence) ;
- **un permis absent pris pour un armement** (une absence qui ouvre) ;
- un permis différent de l'armement local admis ;
- la réécriture du permis sans `If-Match` (un permis supprimé recréé) ;
- **le kill qui laisse le démarrage planifié actif**, ou le désactive après l'arrêt de la VM ;
- le kill ou le désarmement qui laisse le permis ;
- **le kill qui laisse `drill.json` à `armed`** (Imladris lève `not_run`) ;
- l'apply de Terraform qui réactive le démarrage planifié ;
- le démarrage de la VM avant V1, avant le journal, ou avant la lecture de l'isolation ;
- le démarrage non compté dans le plafond rendu au runner ;
- une occurrence manquée rattrapée ;
- **`scheduled_drill` qui lit les attentes**, ou l'image des injecteurs qui les copie ;
- les attentes écrites dans la fenêtre ou dans la demande ;
- **`_build_user_message()` qui voit le drill** : son statut, `drill.json` ou les attentes ;
- `all` admis comme cible ;
- l'alarme d'absence armée sur un drill désarmé, ou tué, ou sur une empreinte qu'Imladris n'a pas ;
- le SIGTERM sans gestionnaire, ou un gestionnaire qui lève pendant l'attente du fil (le fil tué
  par SIGKILL, sa fenêtre ouverte) ;
- la fenêtre d'un fil ouverte pour `MAX_DURATION_S` au lieu de son temps restant, ou sans le
  `min` (au-delà de `MAX_DURATION_S`, refusée à la lecture) ;
- VP1 qui lit le drill par `drill.find`, ou qui propose sur une autre VM.

---

## 10. Décisions de Jonathan du 06/11

Prises une à une, en interactif ; toutes suivent la recommandation de la conception.

1. **Allumer Orodruin à l'heure** : un démarrage planifié (une Logic App, `start/action` seul),
   désactivé par le kill et le désarmement ; une extinction d'Orodruin chaque jour à 23:00 UTC (§5.1).
2. **L'heure** : le mardi à 19:00 UTC, hors de l'heure habituelle des releases (§1.2, §5.2).
3. **Le contenu** : T1136.001 seule en v1, aucune panne ; chaque ajout est une PR, puis un réarmement
   (§1.1).
4. **Les alertes** : par le bot de Glorfindel, dans un fil à lui (§4.2).
5. **L'empreinte** : le fichier du drill entier, octet pour octet, sans les attentes (§1.2).
6. **Le kill** désactive le démarrage planifié, juste après la révocation (§3.1).
7. **Le calendrier** : public, dans le dépôt, et dit au modèle de menace (§7, ligne D).
8. **gondolin** reste dans son mode réel (`non_disruptive`) : le drill ne touche jamais la
   configuration de Glorfindel (§8.1).

## 11. Ce que DRL1a a codé, et ses écarts avec la conception (16/11)

Le code suit les §2.3 et §3.1 dans leur ordre. Ce qui s'en écarte, ou que la conception laissait au lot :

- **La frontière du modèle de menace** est la §10, pas la §9 (§7, ci-dessus).
- **Le contrat avec la Logic App de DRL1c**, que DRL1c reprend tel quel :
  - la sortie Terraform `drill_autostart_id` du module `infra/orodruin/` : l'id de ressource d'un
    `Microsoft.Logic/workflows` ;
  - son seul déclencheur, une `Recurrence` hebdomadaire en UTC (`frequency: Week`, `interval: 1`,
    `timeZone: UTC`, `schedule: {weekDays: [<jour>], hours: [<h>], minutes: [<m>]}`), à l'heure du
    `schedule` moins 20 min (`tue 18:40` pour `tue 19:00`, le jour reporté au-delà de minuit) ;
  - créée `Disabled`, son état ignoré par Terraform ; activée par l'armement (`POST …/enable`), désactivée
    par le désarmement et le kill (`POST …/disable`), api-version `2019-05-01`, par l'identité de
    l'opérateur ;
  - le Makefile la lit par `terraform output -json`, en trois cas : la sortie absente (DRL1c non
    appliqué), « no scheduled start » ; l'état illisible (`az login`, le backend), la valeur
    `unreadable`, une erreur pour le kill et le désarmement, jamais une absence ; un id, lu.
    `AUTOSTART=<id>` la donne quand l'état ne se lit pas (comme `PRINCIPAL=` et `VM_ID=` pour le kill).
    Un 404 sur l'id : « no scheduled start » ; toute autre lecture en échec : une erreur.
- **Le désarmement sans Orodruin joignable** (éteinte, sans adresse, sa clé d'hôte non vérifiée) : il ne
  s'arrête pas avant `drill_ops`. Ses deux pas sur Orodruin (les unités, l'armement) sont dits manqués,
  une erreur ; le permis, le démarrage planifié et le pouls sont faits quand même, par l'identité de
  l'opérateur : une occurrence, si Orodruin se rallume, refuse alors `no_permit`. Le refaire une fois
  Orodruin rallumée.
- **Le kill dit en dernier ce que ses pas ont fait** : « drill: scheduled start disabled, permit
  removed; refused until re-armed » quand ils l'ont fait, sinon ce qu'ils ont trouvé (« no scheduled
  start », « no permit in the channel »). Sans `--channel`, la fermeture des fenêtres, le permis et le
  pouls ne sont pas faits : le kill sort en erreur, comme avant DRL1 pour les fenêtres.
- **Deux codes de plus dans `drill.json`** : `not_eligible`, quand le catalogue de l'image ne tient plus
  une technique d'un fil (publique, implémentée, non destructive) ; `crashed` (état `failed`), quand
  l'occurrence casse après son registre : elle est dite, jamais un silence, et la semaine reste jouée.
- **Un démarrage de la cible qui échoue** (ARM qui refuse, le journal impossible à écrire, le plafond
  atteint) saute son fil `not_ready`, dit ; rien n'est compté qui n'a pas été journalisé.
- **SIGTERM** : pris par n'importe quelle lecture, il reste `stopped` (jamais `permit_mismatch`,
  `not_placed` ni `not_ready`) ; reçu entre le lancement du fil et sa prise en main, il lui est relayé ;
  un second signal ne lève plus.

## 12. Ce que VP1 a codé (18/11)

- **Où** : `glorfindel/proposed_verdict.py` (`assess`, `refresh`), la passe de la watch chaque minute
  (`glorfindel/watch/local_reads.py`, `_propose_verdicts`), après la lecture des fenêtres ; le registre sur la carte
  (`glorfindel/escalations.py`) ; la console (TO JUDGE, la carte ouverte) et le bot.
- **Le registre** : trois champs de la carte, à part de `verdict` — `proposed_verdict` (le verdict
  proposé, `right`, et ce qui a été comparé : le drill, son empreinte, la demande, le rang, le run, la
  règle, le délai, l'écart au T0), `proposed_why` (la raison quand rien n'est proposé : un code et une
  phrase, sans identifiant), `proposed_refused`. Une proposition faite reste jusqu'au clic ; refusée,
  elle ne revient jamais ; seule une carte d'exercice de décision, sans verdict, en reçoit une
  (`escalations.proposable`, relu sous le verrou à l'écriture). Une carte de plus de 7 jours n'est plus
  regardée.
- **Le confirmer** en fait le verdict de l'opérateur (`confirm_proposed`, `verdict_from: proposed`),
  et acquitte la carte comme tout verdict ; **le refuser** l'efface (`refuse_proposed`).
- **Le rang** : la demande du drill pose chaque fil du drill sur chaque cible armée, dans cet ordre
  (`scheduled_drill._place`). L'attente d'un fil de la demande est celle du fil du drill qu'il pose :
  le rang de la demande ramené à celui du drill, et la même expérience au drill, à l'attente, au
  rapport et à la fenêtre.
- **Le T0** : l'heure de l'attaque du rapport du run (`metrics.attack_time`), tenue elle-même dans la
  fenêtre ; la fenêtre est celle que la watch croit (`exercise.load_windows`), d'une seule cible.
- **La première carte du fil** : la première carte de décision, par son heure, des runs du fil et de la
  règle attendue — quoi qu'elle soit devenue (jugée, refusée, sur une autre VM) : une seule carte par
  fil peut jamais en recevoir une.
- **Mutants** M5921–M5940 (`scripts/mutants/VP1.py`), dont les deux du §9 (M5921 : le drill lu comme
  `drill.find` ; M5922 : une autre VM).
- **Les restes de sa relecture (VP1b, #917, 19/11)** :
  - un verdict posé à la main (`set_verdict` : la console, le bot, la CLI) retire `verdict_from` : une
    carte confirmée puis rejugée ne dit plus « proposed » ;
  - la passe tient carte par carte : une carte qu'elle ne sait pas évaluer est sautée, dite une fois
    dans le canal de la watch (son identifiant court et le genre de l'erreur, jamais son texte), et les
    autres sont proposées ; une carte dont l'heure n'a pas de fuseau n'est jamais proposée, son fuseau
    jamais deviné (`no_tz`, dit sur la carte), et une telle carte dans le fil et la règle attendue fait
    taire le fil : laquelle vient d'abord n'est pas devinée non plus (`unordered`) ;
  - le bot n'ajoute l'état de la proposition à la signature d'un message que s'il y en a un : une carte
    sans proposition garde la signature d'avant VP1, et aucun message n'est réédité pour rien ;
  - une confirmation dans Discord prend le chemin de tout verdict posé (`bot._judged`) : la carte
    acquittée, ses boutons grisés, le fil de la VM archivé quand plus rien n'y attend ;
  - mutants M6336–M6346 (`scripts/mutants/VP1b.py`).

## 13. Ce que DRL1b a codé, et ses écarts avec la conception (18/11)

- **Où** :
  - le tirage, `exercise_channel.pull_drill`, appelé par le fil de la watch qui tire le canal
    (`analysis/hosted_report.py`, `tick`), avant les campagnes : une liste à part du préfixe
    `orodruin/drill`, entière ou en erreur ; ce qu'elle a vu dans `runs/glorfindel/orodruin/drill-seen.json`
    (listée ou non, depuis quand illisible, le permis présent dans la liste, ce qu'il dit et quand il y
    était pour la dernière fois, le `Last-Modified` de `drill.json` et sa dernière copie lisible) — **un
    seul fichier**, écrit d'un coup : le juge ne lit jamais la moitié d'un tirage avec la moitié d'un
    autre. Aucune copie du permis n'est gardée d'un tirage à l'autre : la liste seule dit qu'il est là ;
  - le jugement, `glorfindel/drill_watch.py` (`judge`, `refresh`), chaque minute dans la passe de la
    watch (`glorfindel/watch/local_reads.py`, `_judge_drill`), après VP1 ; son magasin, `~/.glorfindel/drill_verdicts.json`
    (le verdict courant et l'état de chaque occurrence, les douze dernières ; celles des 90 derniers jours depuis DRL2c), que lisent le bot et la
    console ;
  - le bot, `_post_drill` (`glorfindel/bot.py`) : son fil « drill · <nom> », chaque verdict posté une
    fois (`~/.glorfindel/bot_drill_posted.json`), jamais un verdict calme ;
  - la console, `GET /api/dagorlad/drill` et la ligne « Weekly drill » de Dagorlad ; la tuile de la
    dernière preuve (`/api/indicators`, `last_proof.drill`).
- **L'état `proof`**, pas `proven` (ci-dessus, §4.2).
- **Les états calmes**, qui ne disent rien à personne : `disarmed` (jamais armé, désarmé, tué),
  `waiting` (armé, l'occurrence pas encore due ou pas encore conclue), `off` (pas de canal sur cet hôte).
- **La preuve** est celle de C1 (`eregion_console.indicators.decision_of`), lue sur les cycles de la
  watch : une passerelle déclarée (`scripts/component_check.py`, `CROSSINGS`). Sans la console dans
  l'image, une occurrence détectée reste « non rattachée », puis `unknown`, dite.
- **Les refus** : sans mention pour `drill_changed` et `no_permit`. Pour `watch` et `busy`, que le
  tableau ne nomme ni d'un côté ni de l'autre : sans mention la première fois, **avec mention quand
  l'occurrence d'avant a été refusée par l'un d'eux aussi** (le pouls ne dit pas qui tenait le verrou).
  Avec mention pour les six du tableau **et pour tout autre code** (`not_eligible`, `over_cap`, ceux du
  contrat) : le plus prudent. `crashed` (état `failed` du pouls) est `unknown`.
- **Les délais choisis** : `not_run` 2 h après l'heure ; « Orodruin silent » au-delà de 8 jours (le plus grand écart du rythme armé plus un jour depuis DRL2c), par le
  `Last-Modified` du canal (l'horloge d'Azure, jamais le mot d'Orodruin) ; une occurrence jouée et pas
  conclue 3 h après l'heure : `unknown` ; un permis présent dont le pouls n'est pas encore lu (l'armement
  écrit le permis, puis le pouls) : 1 h de calme, puis `unknown`. Un pouls écrit avant l'heure de
  l'armement du permis n'est pas son mot.
- **La grâce du désarmement et du kill** (relecture, tour 1) : tous deux retirent le permis d'abord, et
  n'écrivent le pouls `disarmed` qu'après (le kill, après avoir fermé les fenêtres : des minutes). Le
  permis sorti de la liste depuis moins de 30 min (`DISARM_GRACE_S`, par l'heure de sa dernière présence,
  `permit.last_listed`), le pouls encore `armed` : calme (`waiting disarming`), jamais
  `rearm_expected` ; au-delà, « réarmement attendu ». Un permis retiré par un autre
  geste que le désarmement ou le kill (sa rétention, une identité qui le supprime) est donc dit au bout de
  30 min : `rearm_expected no_permit`, sans mention.
- **Jamais un calme sans fin** : aucun tirage écrit sur cet hôte, un canal configuré, plus de 15 min
  (`PULL_STALE_S`) : `channel_unread` (`not_pulled`) ; le dernier tirage plus vieux que 15 min (son fil
  arrêté) : `channel_unread` (`stale`), jamais son dernier mot. Avec mention au-delà de 8 jours, comme
  le canal illisible.
- **Ce qui part dans Discord d'une liste qui a échoué** : le type de l'erreur et son statut HTTP, jamais
  son texte (il peut nommer le compte de stockage), comme `_error_key`.
- **Le coût** : les mesures d'une occurrence jouée sont gardées tant que rien de ce sur quoi elles
  reposent n'a changé (le statut, les rapports, les fichiers de cycles écrits depuis l'heure : leurs
  versions, lues par `lstat` seul) ; une passe sans changement ne relit aucun fichier de cycles.
- **Ce qui l'emporte** : canal illisible, puis un pouls ou un permis que cet Imladris refuse (`unknown`,
  §4.1), puis `self_disarmed`, puis le mot de l'occurrence elle-même (le `last` du pouls, à l'heure
  prévue par la copie d'Imladris), puis `rearm_expected`, puis l'alarme.
- **Pas fait** : « Orodruin behind » (le commit de l'image du pouls comparé à la version d'Imladris,
  §3.2) ; le pouls dit son commit, la ligne de la console le montre, rien ne le compare.
- **Mutants** M5861–M5880 et M6291–M6300 (`scripts/mutants/DRL1b.py`), dont celui du §9
  (M5861–M5863 : l'alarme armée sur un drill désarmé, tué, ou sur une empreinte qu'Imladris n'a pas).

**Deux questions, tranchées par Jonathan le 19/11** (les deux partis du code sont gardés) :
1. **`watch` et `busy` deux semaines de suite**, avec mention ? Le code dit oui : un refus `watch` qui
   revient chaque semaine dit qu'aucune watch vivante n'est vue à l'heure du drill, et ne doit pas
   rester calme. L'autre parti : jamais de mention pour eux, comme `drill_changed`. **Tranché le
   19/11 : avec mention** (le code, inchangé).
2. **Un pouls `disarmed` de raison `drill_changed`, le permis encore présent.** Le code ne le prend pas
   pour `self_disarmed` (avec mention) : c'est ce qu'Orodruin écrit de bonne foi quand une release a
   changé le drill sans réarmement, et le permis reste alors dans le canal. Il dit `refused drill_changed`
   pour l'occurrence de l'heure, sinon `rearm_expected`, **sans mention**. Ce qu'un Orodruin compromis
   en fait : en écrivant ce pouls-là au lieu d'un `disarmed operator`, il fait passer l'alerte de « avec
   mention » à « sans mention » — il ne peut pas la taire (elle est dite, dans le fil et sur la
   console), et il n'en a pas besoin pour attaquer (§7). Le comportement est gardé : le changer
   ferait mentionner chaque release qui change le drill, ce que le §4.2 exclut. **Tranché le 19/11 :
   sans mention** (le code, inchangé) ; le revers face à un Orodruin compromis, ci-dessus, reste vrai.

## 14. Ce que DRL1c a codé, et ses écarts avec la conception (19/11)

- **Où** : `infra/orodruin/drill_autostart.tf` (le déploiement, le rôle, son attribution, l'extinction),
  `infra/orodruin/drill_autostart.json` (le modèle ARM de la Logic App), la variable `drill_autostart_at`
  (`variables.tf`, défaut `tue 18:40`), la sortie `drill_autostart_id` (`outputs.tf`). Aucune ressource
  existante du module n'est retirée ni renommée : un plan d'Orodruin n'en dit que quatre de plus.
- **Le contrat du §11, tenu tel quel** : la sortie est l'id d'un `Microsoft.Logic/workflows`
  (`logic-orodruin-drill`, dans `rg-orodruin`) ; son seul déclencheur, `weekly`, une `Recurrence`
  (`frequency: Week`, `interval: 1`, `timeZone: UTC`, un jour, une heure, une minute) ; créée `Disabled`.
  Le lecteur de DRL1a (`drill_ops.autostart_at`) lit le modèle rempli comme Terraform le remplit, et
  trouve le `schedule` du drill livré moins 20 min (`tests/unit/test_drill_autostart.py`).
- **Écart : un modèle ARM, pas `azurerm_logic_app_workflow` et `ignore_changes = [enabled]`.** Dans
  azurerm 4.81.0, le déclencheur et l'action d'une Logic App sont des ressources à part, qui se posent en
  réécrivant tout le workflow par un PUT **sans son état** (`logic_apps.go`,
  `resourceLogicAppComponentUpdate` ; lu dans la source du fournisseur, pas mesuré). `ignore_changes`
  sur le workflow ne l'empêche pas : le premier apply, et chaque apply qui change l'heure, laisseraient
  la Logic App dans l'état qu'ARM donne à un PUT sans état (`Enabled`, à mesurer). Le modèle, lui, porte
  `state: Disabled` dans le PUT même qui la crée, et Terraform ne suit que le déploiement, jamais l'état
  de la Logic App : l'armement qui l'active ne fait aucun écart au plan. C'est l'« équivalent » que le
  §11 admet, fermé de plus : **un apply qui redéploie le modèle** (une heure, une VM, un nom changés) **la
  remet `Disabled`** (à mesurer, §6.2). Le drill est alors suspendu, jamais réveillé sans armement. Il faut réarmer, ce que
  le §5.1 demande déjà d'un `schedule` changé. Entre l'apply et le réarmement, une occurrence où Orodruin
  est éteinte ne joue pas, et Imladris dit `not_run` : l'alarme d'absence le voit. Depuis DRL1e (§16),
  `make orodruin-drill-check` le dit avant : « armed but scheduled start disabled: re-arm ». Le déploiement est `Incremental` : `Complete` supprimerait tout le reste du
  groupe d'Orodruin, et un mutant le garde.
- **Le plan d'une heure changée** : le déploiement est mis à jour sur place, et l'attribution du rôle peut
  être annoncée à remplacer, parce que son `principal_id` vient de la sortie du déploiement et n'est connu
  qu'après l'apply. L'identité de la Logic App, elle, ne change pas : un PUT de la même Logic App garde son
  identité système. Les deux sont à mesurer (§6.2) ; un remplacement de l'attribution dans ce plan-là
  n'est pas une alarme.
- **L'action** : un appel HTTP `POST <vm>/start?api-version=2024-07-01`, par l'identité managée de la
  Logic App (`ManagedServiceIdentity`, l'audience d'ARM), **sans suivre l'opération**
  (`DisableAsyncPattern`) : la suivre lirait l'opération asynchrone d'ARM, un droit que le rôle ne porte
  pas. Hypothèse à mesurer (§6.2, point 2) : `start/action` seul suffit alors ; sinon
  `virtualMachines/read` s'ajoute, à la même portée.
- **Un `startTime`** (`2026-01-01T00:00:00Z`) accompagne `timeZone: UTC` : la documentation des Logic
  Apps ne fait valoir le fuseau qu'avec une heure de départ. Le lecteur de DRL1a ne le lit pas.
  - **Son `Z` est exigé (DRL1f, #963, relevé au banc le 20/11).** DRL1c l'avait écrit sans décalage
    (`2026-01-01T00:00:00`), et Azure a refusé le modèle à l'apply, `make orodruin-up` et
    `make orodruin-lock` en échec sur main :
    > `InvalidWorkflowTriggerRecurrence: … invalid start time '2026-01-01T00:00:00.0000000' zone
    > designator for time zone 'UTC'. Expected … 'yyyy-MM-ddTHH:mm:ssZ'.`

    C'est la réponse réelle d'Azure, et elle prime sur sa documentation, qui dit parfois l'inverse pour
    un fuseau nommé (une heure de départ sans décalage). Le format exigé, en `timeZone: UTC` :
    `yyyy-MM-ddTHH:mm:ssZ`, ni `+00:00`, ni une date seule. Rien d'autre ne change dans le modèle
    (`state: Disabled`, `timeZone: UTC`, le `schedule`).
  - **Ce que les fournisseurs simulés ne voient pas** : le `terraform test` de la CI planifie contre un
    faux azurerm, qui ne déploie rien ; le modèle ARM n'est validé que par Azure, à l'apply. Son format,
    pas plus que ses autres règles (une action qui n'existe pas, un `schedule` refusé), n'y est donc
    jamais vu. `tests/unit/test_drill_autostart.py` ne lisait pas le `startTime` ; il le lit désormais
    (`test_a_trigger_in_utc_starts_at_an_hour_ending_in_z`, sur le modèle rempli comme Terraform le
    remplit), et le plan simulé vérifie le même format (`tests/drill_autostart.tftest.hcl`), sans
    l'éprouver plus qu'un test : seul un apply le prouve. Le lecteur de DRL1a lit toujours le modèle,
    `Z` compris. Mutants M6636–M6640 (`scripts/mutants/DRL1f.py`) : le `Z` retiré, `+00:00`, une date
    seule, un espace pour le `T`, le `startTime` retiré.
- **Le modèle écrit dans la forme qu'Azure garde (DRL1g, #1520, relevé au banc le 02/12).** Le fournisseur
  compare le modèle à celui qu'il relit du déploiement. Juste après un `make orodruin-lock`, le second
  plan disait encore `azurerm_resource_group_template_deployment.drill_autostart` « updated in-place » :
  - les `type` des `parameters` et des `outputs` : Azure les garde dans sa casse (`String`, `Int`,
    `Object`), le modèle les écrivait en minuscules ;
  - `+ metadata = { description = … }` à la racine : le modèle la portait, le déploiement relu ne la rend
    pas ;
  - rien d'autre (`$schema`, `contentVersion` et `resources` inchangés) ;
  - et, par contrecoup, `azurerm_role_assignment.drill_autostart` remplacé (`principal_id` « known after
    apply »), même identité.

  L'effet : chaque `orodruin-lock` redéployait la Logic App, qui revenait `Disabled` ; **le drill était
  désarmé à chaque apply d'Orodruin.** Le modèle porte désormais les types dans la casse d'Azure, et plus
  de `metadata` à la racine : sa description vit en commentaire dans `drill_autostart.tf`, au-dessus du
  déploiement (un commentaire ne fait aucun écart ; une propriété ajoutée au modèle risquerait d'en faire
  un autre, non mesuré). Rien d'autre ne change : le déclencheur, l'action, l'identité, `state: Disabled`,
  `startTime` et son `Z`. **Hypothèse, que le second plan de Jonathan mesurera (§6.2)** : l'attribution
  n'était remplacée que parce que son `principal_id` vient de `output_content`, recalculé dès que le
  déploiement change ; le modèle stable, elle ne l'est plus. Le `.tf` n'y montre pas d'autre cause : le
  `role_definition_id` vient d'une définition qui ne bouge pas, la portée est l'id de la VM. Les tests :
  `test_the_template_is_written_as_azure_keeps_it` (`tests/unit/test_drill_autostart.py` : aucun `type`
  hors de la casse d'Azure dans les `parameters` et les `outputs`, la racine réduite à `$schema`,
  `contentVersion`, `parameters`, `resources`, `outputs`) et le même contrôle dans le plan simulé
  (`tests/drill_autostart.tftest.hcl`, `the_template_is_written_as_azure_keeps_it`), qui ne relit rien :
  il garde la forme, seul le plan réel voit l'écart. Mutants M9227–M9229 (`scripts/mutants/DRL1g.py`) :
  un type de paramètre en minuscules, un type de sortie en minuscules, la `metadata` revenue à la racine.
- **Le rôle** : `eregion-orodruin-autostart`, une action (`Microsoft.Compute/virtualMachines/start/action`),
  défini et assignable dans `rg-orodruin` seul, attribué à la portée de `vm-orodruin` seule, à l'identité
  que le déploiement rend (`principalId`, `principal_type = ServicePrincipal`). L'identité d'Orodruin ne
  gagne rien. Le kill ne révoque pas l'identité de la Logic App : il désactive la Logic App (DRL1a), ce
  qui suffit, puisqu'elle n'allume qu'Orodruin.
- **L'extinction** : le planning DevTest de la VM d'Orodruin (`azurerm_dev_test_global_vm_shutdown_schedule`),
  chaque jour à 23:00 UTC, sans notification, comme le banc. Elle ne se règle pas : elle vaut tous les
  jours (décision 1). L'armement la garde depuis DRL1e (§16).
- **Le fournisseur** : rien ne s'ajoute ni ne monte (azurerm 4.81.0, azuread 3.10.0) ;
  `.terraform.lock.hcl` inchangé.
- **Mutants** M5881–M5900 (`scripts/mutants/DRL1c.py`), dont celui du §9 : l'apply qui réactive le
  démarrage planifié (M5882, le modèle sans état ; M5883, un `local-exec` qui l'active). Et : la Logic
  App créée activée, une action de plus, le rôle assignable ou attribué au-delà de la VM d'Orodruin, ou à
  l'identité d'Orodruin, l'heure qui n'est pas le `schedule` moins 20 min, le déploiement en `Complete`,
  l'extinction désactivée ou à une autre heure.
- **Ce qui reste à Jonathan** (rien n'est appliqué) : `make orodruin-plan`, le plan relu (quatre ressources
  ajoutées, rien de changé ni de détruit), puis `make orodruin-lock` ; la mesure du §6.2, point 2 ; puis
  `make orodruin-drill-check`, l'armement et la première occurrence.

## 15. Ce que DRL1d a corrigé : le drill lancé comme les runs d'Annatar (19/11)

- **Le défaut** (relevé à la relecture de R2BZ, le 18/11, antérieur à DRL1d) : l'`ExecStart` du service
  reprenait `HARDEN`, la copie d'`ORO_HARDEN`, et rien de plus. Les runs d'Annatar sur Orodruin
  (`ORO_RUN`, `ORO_RUN_REQUEST`, `BENCH_ORO_RUN`) portent en plus `ORO_EXEC_HOME`
  (`--tmpfs /stratus-home:exec`, R2BZ) : le seul tmpfs exécutable, où l'adaptateur de la bibliothèque du
  plan de contrôle bâtit le `HOME` du run (`annatar/executors/stratus_host.py`, `EXEC_HOME`), et où
  Terraform extrait puis exécute ses fournisseurs. Une technique du plan de contrôle jouée par le drill
  aurait échoué (`fork/exec … permission denied`) là où le même run, lancé à la main, passe.
- **Ce que les runs d'Annatar reçoivent, lu dans le `Makefile`** : `ORO_HARDEN` (`--read-only`,
  `--tmpfs /tmp`, `--cap-drop ALL`, `--security-opt no-new-privileges:true`), puis `ORO_EXEC_HOME`
  (`--tmpfs /stratus-home:exec`). Aucune variable d'environnement : `HOME` n'est pas posé par
  `docker run`. L'adaptateur trouve le montage et y crée le `HOME` du run (`mkdtemp`, `stratus-home-…`) ;
  sans lui, il retombe sur `/tmp`, sans exec. `--env-file orodruin.env` et l'image sont ceux
  d'`ORO_RUN`. Les montages de `~/runs` sont ceux d'une demande (`ORO_RUN_REQUEST`, sans `requests`),
  plus `~/drill` en lecture seule : `ORO_RUN` ne monte pas `gothmog`. Cet écart est antérieur à DRL1d et
  reste hors du lot. `--pull never`, `--init` et `--name` sont propres au service (§2.1).
- **Ce qui change** : l'`ExecStart` porte `RUN_OPTS`, `HARDEN` puis `EXEC_HOME`
  (`infra/orodruin/drill_ops.py`). Le drill ne joue que des runs d'Annatar (une technique, jamais une
  panne en v1 : `drill.eligible`) : le service le reçoit toujours. Les lectures du drill (`fingerprint`,
  `check`, `ORO_DRILL_RUN`) ne jouent aucun run et gardent `ORO_HARDEN` seul, comme le contrat et
  Gothmog. Le durcissement ne bouge pas : `/tmp` sans exec, aucune capacité, aucun gain de privilège, la
  racine en lecture seule.
- **Une seule source** : les copies du script ne peuvent plus diverger du `Makefile`. Un test lit
  `ORO_HARDEN`, `ORO_EXEC_HOME` et `ORO_RUN`, les développe, et exige que les options du `docker run`
  du service, hors de ses options de lancement, soient exactement celles d'`ORO_RUN` ; que chaque run
  d'Annatar porte les mêmes ; que le tmpfs exécutable soit le chemin de l'adaptateur, le seul exécutable ;
  qu'aucun `HOME` ne soit posé autrement (`tests/unit/test_drill_ops.py`).
- **Mutants** M5991–M6000 (`scripts/mutants/DRL1d.py`) : le tmpfs exécutable retiré du drill, `/tmp`
  rendu exécutable, la parité qui perd `ORO_EXEC_HOME`, le `HOME` dirigé ailleurs (le montage à un autre
  chemin, un `-e HOME=/tmp`), une option de plus, les lectures qui reçoivent le tmpfs exécutable, le
  `Makefile` qui durcit sans que la copie suive, la racine accessible en écriture, `no-new-privileges`
  retiré.
- **Ce qui reste à Jonathan** : rien ne change sur Orodruin avant le prochain armement. Les unités sont
  posées par `make orodruin-drill-arm` : un drill armé avant DRL1d garde l'ancienne ligne. Le réarmement
  se fait depuis un poste à jour de `main` (`drill_ops.py` tourne sur le poste), l'image chargée sur
  Orodruin poussée après R2BZ (son adaptateur crée le `HOME` dans `EXEC_HOME`) :
  `make orodruin-drill-disarm`, puis `make orodruin-drill-arm DRILL=… TARGETS=…`. Il réécrit
  `eregion-drill.service`, et `systemctl cat eregion-drill.service` montre alors :

  ```
  ExecStart=/usr/bin/docker run --rm --pull never --init --name eregion-drill --read-only --tmpfs /tmp --cap-drop ALL --security-opt no-new-privileges:true --tmpfs /stratus-home:exec --env-file orodruin.env -v /home/<user>/runs/annatar:/app/runs/annatar -v /home/<user>/runs/gothmog:/app/runs/gothmog -v /home/<user>/runs/orodruin:/app/runs/orodruin -v /home/<user>/drill:/app/drill:ro eregion-annatar:orodruin python -m eregion_core.scheduled_drill run
  ```

  À mesurer à la première occurrence qui joue une technique du plan de contrôle : son préchauffage passe
  sous le drill comme à la main.
- **Resserré par DRL1e** (§16) : le test lit chaque définition du `Makefile` jusqu'à `$(ORO_IMAGE)`, et
  non plus jusqu'à `--env-file`. Une option posée après la configuration ou parmi les montages, dans
  `ORO_RUN` ou `ORO_DRILL_RUN`, ne passe plus inaperçue.

## 16. Ce que DRL1e a ajouté : l'état du démarrage planifié, la garde des 23:00, des tests resserrés (19/11)

Les suites des relectures de DRL1c et de DRL1d (le 19/11). Tout est dans `infra/orodruin/drill_ops.py`
et ses tests ; ni `main.tf`, ni `kill.py`, ni le `Makefile` ne changent.

- **`orodruin-drill-check` dit l'état du démarrage planifié face à l'armement.** Le défaut : un apply
  qui redéploie la Logic App la remet `Disabled` (§14). `~/drill/armed.json` disait armé, le check
  affichait « ✓ scheduled start », et l'occurrence manquée ne se voyait qu'au `not_run` d'Imladris.
  Le check lit maintenant `properties.state` dans la **même lecture** que l'heure du déclencheur : le
  même `GET` de la Logic App (`az rest`, api-version 2019-05-01), par l'`az login` de l'opérateur. Il ne
  demande donc aucun droit de plus : `Microsoft.Logic/workflows/read`, celui que l'armement demande
  déjà pour lire l'heure. Face à l'armement sur le disque d'Orodruin :

  | Armé ? | `properties.state` | Le check dit | Sortie |
  |---|---|---|---|
  | oui | `Enabled` | ✓ scheduled start enabled | 0 (si le reste passe) |
  | oui | `Disabled` | ✗ armed but scheduled start disabled: re-arm | 1 |
  | oui | illisible (le `GET` refusé, l'état absent, ou un autre, `Suspended`) | ✗ armed but the scheduled start's state does not read (…): never taken for enabled | 1 |
  | oui | pas de Logic App | ✗ armed but no scheduled start: apply first, then re-arm | 1 |
  | non | `Enabled` | ! scheduled start enabled with nothing armed (Orodruin réveillée pour rien) | inchangée |
  | non | `Disabled` | · scheduled start disabled (nothing armed) | inchangée |

  Une Logic App illisible ne coupe plus le check : il le dit, puis lit quand même l'armement et le
  contrôle à blanc. Seul `Enabled` réveille Orodruin : tout autre état est dit, jamais pris pour activé.
  **La limite** : c'est une lecture à l'instant du check. Un apply fait après le check, et avant
  l'occurrence, ne se voit qu'au check suivant ou au `not_run` d'Imladris. Que le redéploiement remette
  bien `Disabled` reste à mesurer (§6.2, point 2).
- **L'armement garde l'extinction de 23:00 UTC** (`drill_ops.shutdown_guard`). Orodruin s'éteint chaque
  jour à 23:00 UTC (§14), et un drill coupé au milieu peut laisser une cible sans son nettoyage. Deux
  fenêtres sont comptées, en UTC, d'un bout à l'autre de la semaine :
  - **refus**, si une extinction tombe entre le réveil (l'heure du drill moins 20 min) et l'heure du
    drill plus son `max_run_s`, bornes comprises. C'est le budget que le drill déclare : sa coupure est
    certaine, ou Orodruin s'éteint avant même l'heure du drill. L'armement dit pourquoi et n'écrit rien ;
  - **avertissement**, si l'extinction ne tombe qu'avant la borne réelle du service : `RuntimeMaxSec`
    (3 600 s), puis `TimeoutStopSec` (120 s), la borne que systemd met à tout l'arrêt avant de tuer (les
    90 s de `docker stop --time` sont dedans), soit 3 720 s après l'heure du drill. Le runner tient, mais
    une occurrence lente à démarrer (V1, gondolin démarrée à froid, §3.1) peut être coupée. L'armement le
    dit, puis continue.

  Le check dit la même garde, et un refus le fait échouer. Le drill livré (`tue 19:00`, 1 800 s) finit
  à 19:30, son service au plus tard à 20:02 : ni refus ni avertissement. L'heure de l'extinction est
  celle de `drill_autostart.tf` (`daily_recurrence_time = "2300"`), et un test les compare ; la borne
  est celle de l'unité (`RuntimeMaxSec` plus `TimeoutStopSec`), relue dans son texte par un autre test,
  qui place l'avertissement à la minute près.
- **Armé, `Enabled`, mais à une autre heure** : le check dit « ✗ … apply first », et pas la ligne
  « ✓ scheduled start enabled » à côté. Il sort en 1.
- **Les deux tests resserrés.** `test_no_apply_enables_the_scheduled_start` cherche une activation dans
  **chaque `.tf` du module**, et non plus dans `drill_autostart.tf` seul : un appel à `…/enable`, le mot
  `enable` sur une ligne qui nomme la Logic App (`logic`, `workflow`, `autostart`), un provisionneur qui
  la nomme, une ressource `azurerm_logic_app`, la Logic App nommée hors d'une `description`. Le mot
  `enable` seul n'est pas une activation : un `systemctl enable` dans le cloud-init de `main.tf` n'a rien
  à voir avec la Logic App, et un cas témoin le fige. Le code lu est celui que l'apply exécute : les
  commentaires HCL (`#`, `//`, `/* … */`) sont retirés, les chaînes et les heredocs gardés entiers
  (`"Microsoft.Consumption/*"` n'est pas un commentaire). Un test copie le module, ajoute une activation à
  `main.tf` (ou un autre fichier), et exige que la recherche la trouve. `_run_options` lit le `Makefile` jusqu'à `$(ORO_IMAGE)`. Il écarte
  `--env-file`, `-v`, `$(call ORO_MOUNT,…)` et `--pull`, et un test y pose une option après
  `--env-file` et parmi les montages.
- **Mutants** M6481–M6490 (`scripts/mutants/DRL1e.py`) : le check qui ne lit plus l'état, ou le dit sans
  l'armement ; un état illisible pris pour activé ; la garde des 23:00 retirée, ou qui oublie
  `max_run_s` ; la recherche limitée de nouveau à un fichier, ou qui ne cherche plus la Logic App hors de
  `drill_autostart.tf` ; `_run_options` arrêté à `--env-file` ; une option posée après `--env-file` dans
  `ORO_RUN` ou dans `ORO_DRILL_RUN`.
- **Ce qui reste à Jonathan** : rien à appliquer. `make orodruin-drill-check` dit l'état dès le prochain
  passage, depuis un poste à jour de `main`.

---

## Ce que ce document ne décide pas

- Mesuré au banc : le premier Heartbeat après un démarrage à froid, 54 s après l'appel de démarrage
  (19:00:45Z → 19:01:39Z, le 08/12, §6.2, 3), le budget de 10 min tient ; et la forme dans laquelle
  Azure garde le modèle de la Logic App (DRL1g, le 02/12, §6.2, 2). Le reste des comportements d'Azure
  est une hypothèse, à vérifier au banc (§6.2) : la Logic App et le droit qu'il lui faut, un second
  plan sans changement, une occurrence jouée de bout en bout (celle du 15/12), la latence de détection
  après un démarrage à froid, l'arrêt d'un conteneur sous `--init`, le nettoyage de l'atomic en 75 s,
  la rétention du canal.
- Le format du verdict proposé et son registre : décidés par VP1 (§12). L'identité de la session « Banc » et la
  façon de la lui donner sont à BRO1.
- Les drills des instances d'un client (couche `instance`) ne se planifient pas, et n'ont pas
  d'attentes en v1 : seul un drill livré porte `schedule` et des attentes. Un client qui voudrait son
  propre drill hebdomadaire est une question pour la 1.x.
- La rotation de plusieurs drills (§1.1) est une suite, hors DRL1.
- **Le créneau daté**, une occurrence unique d'un drill non destructif, armée à une heure choisie, à
  côté du drill de la semaine, est conçu à part : [`banc-autonome.md`](banc-autonome.md) (BNC2,
  #684). Il réutilise la machinerie de ce drill (l'armement, le permis, le verrou, le registre,
  l'arrêt du service) et ne joue jamais le destructif : le rançongiciel T1486 reste lancé de la main
  de l'opérateur (`make bench-run`), et la même conception dit ce qui s'automatise autour.
- Ni le jumeau ni la production : le drill est du banc seul. La sentinelle de production
  (`sentinelle`) reste une demande portée à la main.
- Le rythme réglable (des jours et une heure donnés à l'armement, au lieu du mardi) : [`drill-rythme.md`](drill-rythme.md) (DRL2, #1901).
