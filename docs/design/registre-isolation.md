# Le registre des constats du chemin d'isolation

_ISO2 (#1517), 02/12, sur `main` à `65d32dad` (après la 0.7.3 en brouillon). Un relevé de chaque
constat connu sur le chemin d'isolation, d'où qu'il vienne, et une relecture adverse du code du jour.
Ce registre tient le critère 4 de la 1.0, « Aucun constat haut ouvert sur le chemin d'isolation (U1,
U2 et leurs successeurs) » (`ROADMAP.md`, « Critères avant le mode autonome »). Les renvois vers
`nsg.py` sont recalés sur `main` à `04e58c87` (16/12, DOC24), le nom de la fonction d'abord ; les lectures
d'adresses (`_prefix_covers`, `_side_covers`, `_side_is_any`, `_names_every`) sont depuis dans
`nsg_addresses.py`._

**Règle d'écriture (dépôt public).** Comme le [modèle de menace](modele-de-menace.md) : un constat
ouvert est dit de façon neutre, par ce que le produit affirme et ce qui tient vraiment, avec la
correction, jamais la façon de s'en servir. Signaler une faille : [`SECURITY.md`](../../SECURITY.md).

## 1. Le chemin, l'échelle, les états

**Le chemin d'isolation** : isoler une VM (le NSG de quarantaine, ou le repli par règles quand il est
refusé), bloquer une adresse (les règles `glorfindel-block-*`), lever l'un et l'autre (`release_isolation`,
`unblock`, `reset --from-azure`), la vérification après chaque action, la réaffirmation (ce qu'un tiers
défait, remis ou dit), les règles orphelines (U1), la carte détachée (U2), la levée après un restore
(REC1), la coupure des sessions, et l'exclusion des écritures de Glorfindel lui-même dans le journal
d'activité (OWN2). La porte d'une action autonome (corroboration, plafond, disjoncteur) en fait partie
pour ce qu'elle laisse partir sur ce chemin.

**Les sources relevées** : le modèle de menace (chaque « ouvert »), [`preuves.md`](preuves.md) (ses
limites et ses survivants), la docstring de `tests/unit/test_invariants.py` (I1–I12, L1–L4, U1), le
[guide Azure](../azure.md), l'[historique](../historique.md) (U1, U2), les conceptions de la
[réaffirmation](reaffirmation.md), de la [levée en probation](levee-probation.md), de la
[corroboration](corroboration.md) et de l'[isolation compatible IaC](module-isolation-iac.md), les issues
ouvertes et fermées du dépôt, les audits du 06/11 et du 13/11 et les contre-analyses des passes 10 et 11
(hors du dépôt public). Puis deux relectures du code, une relecture adverse d'ISO2 et une relecture croisée de Codex, faite à part
(sur `main` à `8f198d0e`) puis rapprochée de ce registre : `glorfindel/providers/azure/` (isolation,
quarantaine, réseau, NSG, blocages, vérification, levée, restore, balayage, journal d'activité),
`glorfindel/response/`, `glorfindel/reassert.py`, `glorfindel/recovery_watch.py`,
`glorfindel/restore_plan.py`, `glorfindel/corroboration_query.py`.

**L'échelle** (celle des audits du dépôt, rendue précise ici) :

| Sévérité | Ce qu'elle veut dire |
|---|---|
| **Haute** | Une isolation ou un blocage dit tenu (ou vérifié) qui ne l'est pas, une action qui touche ce qu'elle ne doit pas, ou une levée à tort ; **atteignable par un geste ordinaire ou une configuration courante**, sans double faute, et sans que rien ne le dise au moment où ça arrive. |
| **Moyenne** | Un de ces trois effets, mais qui exige une double faute (un état perdu et un geste d'un tiers), une configuration rare, ou que dit une carte, la préparation ou la vérification ; ou une dégradation réelle du chemin (une action qui échoue, dite). |
| **Basse** | Défense en profondeur, une carte de trop du côté prudent, un trou de la preuve sans défaut connu, la doc. |

**Les états** : **ouvert** (avec son issue, ou « sans issue ») ; **fermé** par tel lot, avec sa preuve
(PR fusionnée, test, mutant, séquence figée) ; **accepté** par telle décision (qui, quand). Un constat
« à mesurer » est ouvert : il repose sur une hypothèse d'Azure que seul le banc tranche.

**La confiance** : « code » veut dire vérifié dans le code du jour ; « Azure » veut dire une hypothèse sur
la plateforme, documentée par Microsoft, jamais mesurée au banc.

## 2. Le bilan

| | Ouverts | Acceptés | Fermés |
|---|---|---|---|
| **Haute** | **1** | 0 | 15 familles, regroupées au §5 ; R-D17 et R-D18 (ISO5) ; R-E02 (ISO3) ; R-B01 (ISO4, côté prudent) ; R-E01 (LEV3 et LEV4, le banc reste) |
| Moyenne | 18 | 14 | 17 (R-D01, ISO5 ; R-B13, HLD1 ; R-B18, ISO12 ; R-A07, R-A09, R-C02, ISO7a ; R-E03 et R-E10, ISO8 ; R-B05 et R-B06, ISO9 ; R-C16, ISO13, côté écrasement ; R-E11, ISO14 ; R-C04, ISO16 ; R-C15, ISO22 ; R-C09, ISO29, ISO31 et ISO32 ; R-C18, ISO31 ; R-A10, ISO10b) |
| Basse | 12 | 14 | 13 (R-C12, côté « dire » ; R-E08, PGN1 ; R-A12, ISO7a ; R-F11, ISO13 ; R-B16, ISO15 ; R-A13 et R-A14, ISO17 ; R-B14, ISO19 ; R-C08, ISO26 et ISO27 ; R-C14 et R-D19, ISO20 ; R-C17, ISO23 ; R-D20, ISO34) |

94 lignes au registre (§4), un seul état chacune, plus les familles fermées du §5. Recompté par script
sur les lignes du §4 par ISO21 (05/12), de nouveau par ISO32 (inchangé), puis par ISO34 (R-D20, nouvelle et fermée), puis par ISO10b (R-A10, d'ouvert à fermé) : la sévérité est **H** quand la colonne le dit, M ou B sinon ;
l'état est fermé quand il commence par « Fermé », accepté quand il commence par « Accepté » ou « Voulu »
(R-C13, ainsi compté depuis la première version), ouvert sinon — « Dit », « Dits » et « Ouvert, en
partie » restent ouverts.

R-A10 (moyen) est **fermé** par ISO10b (#1829), sur la décision de Jonathan du 07/12 (Q14 B) : la source forensique du
signal est retirée de l'accès forensique de cette isolation seule, la coupure ne l'épargne plus, la levée la rend.
R-A11 (moyen) est **dit** par ISO10a (#1691), puis par la note d'ISO10b, et reste compté ouvert : un drain qui voit au-delà du TCP de l'hôte reste à faire.
R-C06 (bas) est **dit** par ISO30 (#1741) et reste compté ouvert : les anciens noms d'une autre carte, dits au geste, ne sont pas retirés ; les dire en note et non en échec est tranché A par Jonathan le 07/12.

**Le haut ouvert** (§3) : une connexion déjà établie qui survit à un blocage dit tenu (R-B17) ; le code le traite depuis ISO6b (décision du 07/12 : couper si la connexion a été vue réussie, sinon le dire) ; mesuré pour Azure le 08/12 (ISO6, #1535 : les sessions ouvertes survivent, les neuves sont refusées), la coupure d'ISO6b reste à prouver au banc, au second passage.
La levée après le restore d'un incident réel, seule, sans probation ni porte (R-E01) est fermée par LEV3
(PR #1547) et LEV4 (PR #1583), relue dans le code par ISO21 : une porte qui n'est pas lue fermée retient la
levée avec une carte, sinon la levée part en probation, sa règle des ports posée avant ; l'exercice au
banc (LEV7) et le vocabulaire (LEV8) gardent #690 ouverte. Une étiquette de service d'une règle du client jamais comptée devant un blocage
(R-B01) est fermée côté prudent par ISO4 (#1533) : pour une adresse publique, toute étiquette autre que
`VirtualNetwork` peut la couvrir ; la mesure au banc d'une allow `AzureCloud` devant un blocage reste. Le début de l'incident qui reculait à chaque isolement (R-E02) est fermé par ISO3 (#1532) : il
s'écrit une fois dans l'état d'isolement, jamais avancé. R-D17 (un refus de Glorfindel
réduit à des ports source toujours dit tenu) et R-D18 (un groupe de sécurité d'application, ou l'absence de
préfixe, pris pour la preuve d'un refus) sont fermés par ISO5 (#1534) : nos refus, du repli, d'un blocage
et de la quarantaine, se lisent strictement ; la vérification par le contenu, filet de R-D11, tient sur ces
deux dimensions, et R-D11 redevient moyen accepté.

**Ce que les relectures du code ajoutent** (les lignes « Nouveau », la relecture adverse d'ISO2 puis la relecture croisée de Codex, puis ISO22) : 5 hauts, 12 moyens, 10 bas, dont plusieurs que la machine à
invariants ne pouvait pas voir, parce que le faux Azure (`tests/unit/fake_azure.py`) partage
l'approximation du code (les étiquettes de service, `VirtualNetwork` lu comme RFC 1918, des adresses
privées uniques entre VNets, les ports source et les groupes de sécurité d'application de nos refus, l'état d'une
connexion établie).

**Ce qui tient, relu** : la garde des adresses avant d'écrire (plateforme, plages privées, `never_block`,
réseau du client, échec fermé sur une configuration illisible) ; un placement par carte, toutes les
cartes ; la quarantaine qui refuse DNS et IMDS (L17) ; la marque de 128 bits des orphelines et rien de
retiré sur un état illisible ; OWN2, qui exige l'identité, l'opération et la cible enregistrée, jamais
un nom `glorfindel-*` seul ; la réaffirmation refusée sur un autre NSG (RSM3) ; le disjoncteur.

## 3. Les hauts ouverts, et l'issue proposée pour chacun

### R-E01 — La levée après le restore d'un incident réel part seule, sans probation ni porte

- **Ce qui casse** (avant LEV3, tel que relevé le 02/12). En `non_disruptive`, dès que le restore en place et la neutralisation sont prouvés
  sur Azure, la watch lève seule la quarantaine (REC1, REC1b ; `glorfindel/recovery_watch.py`), et
  `restore --wait` aussi : sans probation, et sans juger la porte d'entrée. Les faits de la porte (LEV2,
  `glorfindel/providers/azure/door.py`) ne sont qu'une information ; la précondition de levée
  (`glorfindel/agent.py:1502`) ne lit que l'attestation du signal et la neutralisation. Or la décision
  de Jonathan du 10/11 (LEV1, #690 ; [`levee-probation.md`](levee-probation.md), « Décisions de
  Jonathan » et §0) veut cette levée **en probation**, et **retenue** quand la porte d'entrée est prouvée
  encore ouverte (la quarantaine reste alors, avec une carte) ; seul l'exercice prouvé par le plan de
  contrôle lève seul comme aujourd'hui. Un restore remet un état propre, il ne ferme pas le vecteur
  d'entrée.
- **Pourquoi haute.** Le chemin ordinaire d'un incident réel en `non_disruptive` : une levée que la
  décision retiendrait quand la porte est ouverte, et que rien ne surveille ensuite ; rien ne le dit au
  moment de la levée. Borné : le restore reste un geste humain, et la neutralisation est prouvée par le
  plan de contrôle.
- **État.** **Fermé par LEV3 (PR #1547) et LEV4 (PR #1583)**, relu dans le code de `main` à `30408818`
  (ISO21, 05/12) ; LEV5 (#1655), LEV5b (#1662), LEV5c (#1826), LEV6 (#1668) et LEV6b (#1677) l'entourent
  (ce que voit l'humain, la porte illisible au geste, la porte lue au-delà d'une retenue — Q5 tranchée A le
  07/12 —, l'exercice levé comme un incident réel). #690 reste ouverte pour
  LEV7 (l'exercice au banc, avec Jonathan) et LEV8 (le vocabulaire). Écartées le 02/12 : une carte
  humaine provisoire pour la 1.0, et l'acceptation de la levée d'avant LEV3 au banc. Fermé sur le code,
  la mesure au banc restant dans #690 : tranché A par Jonathan le 07/12 (la règle de R-B01), plutôt que
  rouvert jusqu'à LEV7.
- **Ce qui le ferme, ligne par ligne.**
  - *La règle de levée sur les faits de la porte* (LEV3) : tenu. `glorfindel/response/lift.py:173-175`
    (`lift_verdict`, cas 5) : une porte qui n'est pas lue « closed » — prouvée ouverte, illisible ou non
    lue — retient la levée, avec la carte `lift_door_open` ; seule une porte fermée mène à la probation
    (cas 8, `lift.py:183`). La watch juge par cette règle (`glorfindel/recovery_watch.py:514`,
    `lift_facts.judge`), une retenue de cette règle devient une carte (`:534`) ; la précondition de levée
    (`glorfindel/release_precondition.py:97`, `_apply_noted_verdict`) ne laisse passer qu'un verdict noté
    qui lève, et le geste relit la porte par la même règle sous le verrou de la VM (`door_again`, `:249`,
    `:282`). `restore --wait` ne lève plus (`glorfindel/cli.py:862`). Le 400 `AadPremiumLicenseRequired`
    de PIM vaut « aucune éligibilité possible » sur ce code exact, à la première page seulement
    (`glorfindel/providers/azure/door_rights.py:51-57`) : `test_lift.py::test_the_400_of_a_tenant_without_pim_is_none_on_that_exact_code`,
    `::test_the_400_of_pim_on_a_page_after_the_first_is_unreadable`. Preuves :
    `test_lift.py::test_the_door_closed_open_or_unreadable`, `test_lift_door.py` ; LV1 et LV3
    (`test_invariants_lift.py::test_lv1_and_lv3_hold_on_the_machine`) ; mutants M5946–M5960,
    M9291–M9305, M9316–M9335 (`scripts/mutants/LEV3.py`).
  - *La probation après la levée* (LEV4) : tenu. La précondition prépare la probation et pose la règle
    des ports **avant** la levée ; une pose qui échoue abandonne et laisse la VM isolée (`LiftHeld`,
    `release_precondition.py:268`, `:274`). La réisolation au premier signal dans l'invité est décidée par
    le code, sans modèle (`glorfindel/probation_decision.py`, en tête de `decide`) ; la fin, la
    réaffirmation de la règle et la réinfection sont codées (`levee-probation.md`, « Ce que LEV4 a
    posé »). Preuves : LV2, LV4 à LV9 (`test_invariants_probation.py::test_lv2_lv4_to_lv8_hold_on_the_machine`),
    `test_probation_ports.py`, `test_probation_decision.py`, `test_probation_end.py`,
    `test_rule_probation.py` ; mutants M5961–M5980, M9396–M9397, M9588–M9601 (`scripts/mutants/LEV4.py`).
  - *Les disques d'origine gardés pour l'enquête* (le titre de #690) : tenu côté code, hors du risque
    de R-E01. Ils sont notés à l'isolement (`disks_at_isolation`, LEV2) et nommés dans chaque verdict de
    levée, avec la commande qui les verrouille (`lift.py`, `_disks_said`) ; Glorfindel ne les écrit
    jamais (LV6, `lv6_the_original_disk_stays`).
- **Ce qui reste** (aucun ne rouvre la levée seule sans porte ni probation) : l'exercice au banc (LEV7,
  H8 sur gondolin) ; le vocabulaire (LEV8) ; aucune règle livrée ne porte encore `assets: [probation]` ni
  `probation_query` (la surveillance renforcée existe, sans règle ; toute détection dans l'invité, datée
  après le restore, la réisole par le code, aux gardes de `decide` près ; le plan de contrôle donne une
  carte) ; la porte n'est pas relue pendant la probation ; une probation `not_needed` n'est plus
  relue ; les limites écrites de LEV3 (C1 à C6, B5, B6, T3-2, T3-3, T3-5) et de LEV5 (C3 n'est pas fait),
  toutes dans [`levee-probation.md`](levee-probation.md), en tête. B6 et T3-5 (une carte absente des
  placements, que la porte ne lit pas) demandent une double faute : un état perdu ou une réponse
  d'écriture perdue.

### R-E02 — Le début de l'incident recule à chaque isolement

- **Ce qui casse.** `isolated_at` est réécrit à chaque `isolate_vm`, réussi ou partiel
  (`glorfindel/providers/azure/isolation.py:199`, `:387` ; `glorfindel/dossier.py:329` le dit déjà). Le
  début de l'incident (`incident_start`, `glorfindel/restore_plan.py:188`) est le plus tôt de cet instant et
  de la première détection d'une carte **encore en attente**. Une isolation faite après la détection
  (une carte approuvée plus tard, qui n'est alors plus en attente ; un second isolement d'une VM déjà
  isolée) recule ce début jusqu'à l'isolement. La garde « point antérieur à l'incident »
  (`recovery_watch.py:337`, `point_after`) et `proposed_moment` admettent alors un point de restauration
  postérieur à la détection, qui peut porter l'attaque ; avec R-E01, la levée qui suit part seule.
- **Pourquoi haute.** Des gestes ordinaires (approuver une carte retenue, réisoler) faussent la seule garde
  machine sur le point restauré ; rien ne le dit. Confiance : code ; la chaîne complète reste à rejouer
  en test.
- **État.** **Fermé par ISO3** (#1532, PR #1569) : l'état d'isolement porte `incident_started_at`
  (`glorfindel/response/incident.py`), fusionné par son seul écrivain (`_save_isolation_state`) à chaque
  écriture — le plus tôt de la première isolation et de la première détection des cartes en attente
  (celle qu'on approuve l'est encore pendant son action) ; une ré-isolation, partielle comprise, ne
  l'avance jamais, une détection plus ancienne ne peut que le reculer. Une seule borne pour tous les
  lecteurs (`restore_plan.incident_bound`, second tour) : le plus tôt du début noté, de l'isolation, de
  chaque carte en attente de la VM et de la carte ouverte ; `proposed_moment`, `moment_warning`,
  `points_before`, `exercise_moment`, la garde de `recovery_watch` et la fenêtre d'exercice de la levée la
  lisent. Un début qui ne se date pas (une carte indatable à l'isolation, un état illisible mis de côté, une
  valeur présente mais illisible) s'écrit `"unknown"` jusqu'à la levée complète : rien n'est proposé, la
  garde refuse ; seule l'absence du champ est un état d'avant ISO3, qui garde la règle d'avant et le dit.
  Il part avec l'état (levée complète, balayage, `reset`) : l'incident suivant repart d'un nouveau début.
  Troisième tour (relecture croisée) : une ré-isolation garde aussi l'isolement de l'état précédent (un
  début noté après son propre isolement ne se perd plus) ; l'exercice reçoit la borne déjà calculée ;
  l'état illisible est copié à côté et reste en place, sous son nom (l'ancien `<vm>.json` compris), jusqu'à
  ce que le nouvel état le remplace (une écriture qui échoue ne date rien) — sauf un état que le processus
  ne peut pas lire (droits, un dossier à son nom) : il ne se copie pas, il est déplacé comme avant, et
  l'écriture passe ; une carte en attente sans date à l'isolement rend le début inconnu ; la fenêtre d'une
  levée tire son droit au repli de l'état actif, présent même vide (`{}`), la copie de la levée seulement
  quand l'état est absent ; les commandes à copier (bot, TUI, CLI, console) écrivent le moment du plan
  commun (`restore_plan.command_before`) : la borne commune, qui peut être la première détection
  normalisée de la carte quand c'est elle la plus ancienne ; `<ISO8601>` quand il n'y en a pas, ni pour une
  carte qui ne nomme aucune ressource ; elles lisent l'état en silence (quatrième tour).
  Tests : `tests/unit/test_incident_start.py` (un test par chemin, et une machine Hypothesis dont l'oracle
  est le journal du test, bornée dans les deux sens) et `tests/unit/test_incident_bound.py` ; mutants
  M9520–M9556 (M9520 réécrit le début à chaque isolement).
- **Limites connues** (chacune hors d'ISO3) :
  - une carte acquittée ou résolue avant une isolation manuelle faite plus tard ne compte pas ;
  - une carte périmée restée en attente fixe le début jusqu'à la levée complète et peut dater l'incident
    suivant de la VM : le sens strict (un point plus ancien demandé), au prix de la vivacité ; c'était déjà
    la règle des cartes en attente avant ISO3 ;
  - la migration des anciens noms de fichiers d'état ne fusionne pas les débuts de deux fichiers ;
  - la levée par la CLI (`release_needed`) vérifie puis efface l'état sans le verrou de l'isolation : c'est
    antérieur à ISO3, un lot à part ;
  - une carte arrivée entre la garde de la reprise et le geste de levée n'est pas revue par ce geste ;
  - un isolement autonome sans carte est daté à l'isolation ;
  - une carte publiée juste après une isolation peut porter une première détection antérieure à
    `isolated_at` : l'heure est prise avant la publication (de l'ordre de la centaine de millisecondes).
    Tant que la carte attend, elle date l'incident ; acquittée, l'isolement redevient la borne. Un point
    pris dans cet intervalle passerait alors la garde. Le tenir demande de coordonner le verrou de
    publication des cartes et celui de l'isolation : hors d'un lot de correctifs. Une date écrite à la main
    sur une carte ne compte, de même, que tant que la carte est en attente ;
  - un état écrit avant ISO3 et ré-isolé reste sans début noté (la règle d'avant), même si une carte en
    attente ne se date pas : seule une isolation qui note un début rend le début inconnu ;
  - la fenêtre d'une levée lit le début puis l'état actif en deux lectures : une écriture entre les deux
    reste possible, le cas d'une copie plus ancienne de l'état est fermé ;
  - les commandes à copier ne lisent pas `runs/` (le bot l'évitait déjà) : pour une carte d'exercice, elles
    proposent la borne commune, la console et `glorfindel restore` le moment de l'exercice ;
  - un `--before` donné à la main après le début est dit, pas refusé (`moment_warning`) ;
  - l'avertissement et les marques « pendant l'incident » ne comptent pas la carte ouverte quand elle
    n'est plus en attente (le moment proposé la compte) ;
  - un début inconnu ne marque que les points pris après l'isolement : l'avertissement le dit, et aucun
    moment n'est proposé ;
  - les cartes de posture (`posture_gap`) rattachées à la VM datent l'incident comme une détection : le
    sens strict, au prix de la vivacité de la reprise ;
  - un fichier d'état illisible bloque le moment proposé, même quand une carte le daterait ;
  - un état que le processus ne peut pas lire (droits, un dossier) est déplacé dans `aside/` avant
    l'écriture, faute de pouvoir le copier : si cette écriture échoue, la VM reste sans état et l'isolement
    suivant note un nouveau début (la copie reste listée par `unreadable_states`) — le trou du deuxième
    tour, rouvert pour ce seul cas ;
  - une coupure du processus entre l'écriture du nouvel état et le retrait de l'ancien nom, dans la mise de
    côté, laisse un doublon jusqu'à l'écriture suivante : le nom court se lit illisible (le sens prudent :
    balayage suspendu, aucun moment proposé) ;
  - la lecture silencieuse de `restore_plan._isolation_state` vide le tampon d'une capture de `_console`
    que l'appelant aurait ouverte dans le même fil ; aucun appelant n'en ouvre aujourd'hui.
- **Issue proposée** — **ISO3 : le début de l'incident ne recule jamais ; un isolement plus tardif ne fait
  plus passer un point de restauration postérieur à la détection.**
  - *Ce qui casse* : ci-dessus.
  - *La correction* : un `incident_started_at` dans l'état d'isolement, écrit une fois et gardé à chaque
    réisolement (partiel compris) : le plus tôt du premier isolement et de la première détection de la
    carte d'origine, approuvée ou non. `incident_start`, `proposed_moment`, `during_incident` et
    `recovery_watch` le lisent ; un état sans lui garde la règle d'aujourd'hui, et le dit.
  - *Fini quand* : un test par chemin (carte approuvée plus tard ; réisolement ; isolement partiel), un
    mutant qui réécrit le début à chaque isolement, la doc (`docs/glorfindel.md`, REC1).

### R-B01 — Une étiquette de service d'une règle du client n'est jamais comptée devant un blocage

- **Ce qui casse.** `_prefix_covers` (`glorfindel/providers/azure/nsg_addresses.py:28`) ne sait lire que `*`,
  `Internet` et `VirtualNetwork` ; toute autre étiquette de service (`AzureCloud`, ses variantes par
  région, `Storage`…) est lue comme ne couvrant aucune adresse. Son hypothèse (« jamais l'adresse d'une
  VM ») vaut pour l'isolation ; pour un blocage, l'adresse jugée est publique, et ces étiquettes nomment
  des plages publiques. Une allow du client qui nomme une telle étiquette, avant le refus de Glorfindel,
  n'est donc pas vue : le blocage (`blocks.py:108`) se dit `blocked`, sa vérification
  (`verify_block.py:191`, `_precedence`) le dit vérifié, alors que la règle du client le précède. Le
  blocage est l'action autonome de la 1.0.
- **Pourquoi haute.** « Un blocage dit vérifié qui ne l'est pas », sur une configuration d'entreprise
  ordinaire (des allow par étiquette sont courantes, surtout en sortie). Le faux Azure a le même angle
  mort (`tests/unit/fake_azure.py:1154`) et le catalogue des règles client des invariants n'en tire
  aucune : I3 ne pouvait pas le voir. Confiance : code ; le contenu des étiquettes, Azure (à mesurer au
  banc). Si une allow seulement sortante est jugée moindre, le constat descend en moyenne pour ce sens.
- **État.** **Fermé côté prudent par ISO4** (#1533). `_prefix_covers` compte toute étiquette autre que
  `VirtualNetwork` (et `*`, `Internet`, déjà lues) comme pouvant couvrir une adresse publique, jamais une
  privée ; les étiquettes de la plateforme (`AzureLoadBalancer`, `AzurePlatformDNS`, `AzurePlatformIMDS`,
  `AzurePlatformLKM` : 168.63.129.16 et 169.254.169.254, jamais un attaquant) n'en couvrent aucune — la sonde
  du répartiteur des subnets d'Application Gateway ou d'AKS ne fait dire contourné aucun blocage (M9579,
  M9580). Une allow du client par étiquette avant notre refus est un contournement possible, dit au
  blocage (`bypass`, ou `exposure` si elle ne laisse passer que d'autres ports en entrée), à sa
  vérification (`verified: false`, la règle nommée) et à la préparation (le contrôle « NSG precedence »).
  Seuls les côtés d'une allow lisent ainsi (`_side_covers(…, tags=True)`, depuis `_shadowing_rules`) ; un
  refus du client (`_drops_all_of`) et l'appartenance d'une règle à une carte (`_deny_applies`) restent lus
  strictement. Le faux Azure résout `AzureCloud` en une plage qui tient l'adresse de l'attaquant et
  `Storage` en une autre (`SERVICE_TAGS`), et la machine pose une allow par étiquette sur tous ses NSG
  (`tag_allow`) : I3 la voit (M9573) ; son oracle accepte « plus bloquée » ou « l'IP les atteint » quand une
  allow du client par étiquette précède notre refus de périmètre (un fait des règles du faux, A0), le sens
  « dit tenu, l'attaquant passe » restant strict. Reste : la mesure au banc d'une allow `AzureCloud` devant
  un blocage (Jonathan), qui ferme l'issue — avec une adresse publique réelle de la plage `AzureCloud`, jamais
  203.0.113.x ni une autre plage de documentation, que Python lit comme privées (la mesure n'y prouverait
  rien) ; le bruit (une allow sortante vers `Storage` ou `AzureMonitor`, courante,
  fait dire contourné tout blocage qu'elle précède) dira si la résolution par l'API des étiquettes de
  service, hors du lot, vaut son appel.
- **ISO4b** (#1582, la relecture croisée d'ISO4). La lecture « une étiquette peut tenir l'adresse » ne vaut
  plus que **du côté de l'attaquant** (`_attacker_reach`, `nsg_addresses.py`) : le côté de la carte, et toute
  l'isolation, gardent la lecture d'avant ISO4 — une carte en `11.0.0.4` (VNet dans une plage publique)
  derrière une allow vers `Storage` reste isolée, vérifiée. **La condition de port** : une allow par étiquette
  avant notre refus, sur le port de la menace (ou une allow sortante, ou un port inconnu), n'est plus un
  contournement certain — l'appartenance de l'adresse à l'étiquette n'est pas lue : la préparation, le blocage
  et sa vérification disent tous `precedence_unknown`, la règle nommée (`maybe_shadowed_by`), jamais `bypass`
  ni `verified: false`, jamais `true` ; sur un autre port en entrée, une exposition, le blocage tenu ; une
  allow explicite qui couvre l'adresse reste un contournement certain. `VirtualNetwork` côté attaquant se lit
  par les espaces d'adresses connus (la découverte, déjà lue par le garde d'entrée) : liste jamais lue,
  périmée ou illisible, préséance inconnue. Un refus du client ne compte comme coupure, du côté de la carte,
  que sur une preuve explicite (une adresse, un préfixe qui la tient, `*`, `VirtualNetwork` : `_holds_card`,
  partagée avec la probation de LEV4) — jamais `Internet` sur une carte d'une plage publique, ni une étiquette,
  ni un groupe ; du côté de l'attaquant, `*` ou un préfixe qui le tient seulement, jamais une étiquette, même
  `VirtualNetwork` (`_names_the_address`). 100.64.0.0/10 est interne pour une carte comme pour un attaquant (`_internal`, une seule
  fonction). L'exemption de l'oracle d'I3 ne vaut plus que si l'allow tient le port de l'opération et une
  adresse de la NIC, et nomme une étiquette qui n'est pas de la plateforme (`_tag_before_perimeter`) ; la
  machine lit `VirtualNetwork` par les espaces que le faux tient (`known_spaces`). Le faux Azure résout
  `AzureCloud.WestEurope` (couvrante) et `Storage.WestEurope` (disjointe). Deux suites trouvées par la
  machine : un blocage contourné à coup sûr sur le NSG de la NIC passe sur celui du sous-réseau quand il n'y
  reste qu'une préséance inconnue (`blocks.py`, mieux qu'un contournement certain) ; une vérification de
  préséance inconnue dont la paire de périmètre a disparu le dit (`verified: false`, `held_missing`) — sous
  l'inconnu seul, la paire disparue n'était ni dite ni remise (L1). **La relecture r1** : les lecteurs disent
  la préséance inconnue, jamais « contourné » — la promotion au périmètre derrière une telle allow ne dit plus
  « tout le subnet » (`_promotion_said`), la note du blocage de périmètre ne dit plus « refusée pour TOUTES les
  VM », la tuile affiche « ⚠ precedence unknown » (`_state_flags`), `glorfindel list` le dit
  (`_state_warnings`), la réaffirmation ne lève pas de carte « contourné » (`_bypassing`) ; l'exemption d'I3 se
  tire des règles du faux, carte par carte, camarades du périmètre compris, et du NSG de la carte pour le
  blocage d'une VM (`_tag_before`), jamais du mot `precedence_unknown` du code — un code qui dirait toute allow
  incertaine est pris par la machine (M9604, M9605 : survivants de l'ancien oracle, A0). **Limites connues,
  non corrigées** : (a) côté carte, antérieur au lot, `VirtualNetwork` ne tient une carte que par `_internal`
  (`_prefix_covers`) : une carte dans une plage publique qu'un VNet admet, derrière une allow
  `* → VirtualNetwork` placée avant l'isolation, n'est pas vue (l'isolation dite vérifiée, le port ouvert),
  alors que `_holds_address` tient `VirtualNetwork` pour cette carte du côté d'un refus ; (b) côté attaquant,
  `VirtualNetwork` reste inconnu tant que la découverte manque, a plus d'une heure (`MAX_AGE_S`) ou est
  partielle (`_vnet_reach`) : la préparation signale alors toute allow `VirtualNetwork` — du bruit, pas un trou.
  Reste : la mesure au banc (Jonathan), et les VNet appairés ou les préfixes sur site que la découverte ne
  liste pas.
- **Issue proposée** — **ISO4 : une étiquette de service devant un blocage compte comme pouvant couvrir
  l'adresse ; un blocage précédé n'est plus dit vérifié.**
  - *Ce qui casse* : ci-dessus.
  - *La correction* : d'abord le côté prudent, sans appel neuf : pour une adresse publique, une étiquette
    autre que `VirtualNetwork` compte comme couvrant (`precedence_unknown`, ou contournement), au blocage,
    à sa vérification et à la préparation ; puis, en option, la résolution des étiquettes par l'API des
    étiquettes de service (lecture, en cache) pour ne garder que les vraies. Le faux Azure résout une
    étiquette en une plage qui contient l'adresse d'un test, et le catalogue des invariants en tire.
  - *Fini quand* : les tests du blocage, de sa vérification et de la préparation, la propriété I3 avec
    une allow par étiquette, un mutant qui rend l'étiquette à « ne couvre rien », la mesure au banc d'une
    allow `AzureCloud` devant un blocage (Jonathan).

### R-D17 — Un refus de Glorfindel réduit à des ports source reste dit tenu (fermé, ISO5)

- **Ce qui cassait.** Les deux prédicats qui jugent nos refus par leur contenu, `_deny_isolates` et
  `_deny_blocks` (`glorfindel/providers/azure/nsg.py:352`, `:391`), ne lisent que les ports de
  destination ; la signature des règles du NSG de quarantaine (`_rule_signature`, `nsg.py:369`) aussi.
  Un refus de Glorfindel, du repli, d'un blocage ou de la quarantaine, que quelqu'un réduit à une plage
  de ports source, reste lu comme entier : la vérification le dit tenu, la réaffirmation n'a rien à
  remettre, alors que le trafic hors de cette plage n'est plus refusé (dans la quarantaine, il tombe sur
  les règles par défaut d'Azure). Le code connaît déjà ce piège pour les refus du client (`_drops_all_of`
  exige tous les ports source, I3P), pas pour les siens. Le faux Azure ne porte pas cette dimension.
- **Pourquoi haute.** Une isolation ou un blocage dit tenu qui ne l'est pas, après une seule écriture
  d'un tiers sur un état intact, et rien ne le dit : la classe des relectures Q6 et S2, que le §5 range
  dans les familles hautes fermées. Trouvé par la relecture croisée de Codex (H1), vérifié dans le code.
- **État.** **Fermé par ISO5** (#1534, PR #1548, avec R-D18). `_deny_isolates` et `_deny_blocks` exigent tous les
  ports source (`_every_source_port`, comme `_drops_all_of`), et la signature des règles de la quarantaine
  (`_rule_signature`) les lit : un refus réduit à une plage n'est plus dit tenu, la vérification le dit
  (`uncovered_nics`, `missing_rules`, `quarantine_altered`), la réaffirmation le remet entier. Le faux Azure
  porte les ports source de ses règles et essaie chaque sonde depuis deux ports source (`SOURCE_PORTS`) ; la
  machine à invariants réduit nos refus à des ports source (`_narrowed_at_its_source`, la règle
  `a_deny_narrowed_at_its_source`). Tests : `tests/unit/test_strict_denies.py` (le repli, le blocage, la
  quarantaine, les prédicats) ; mutants M9281–M9283. **La relecture (Opus, relecture croisée de Codex)** a
  étendu la correction : la vérification sans état d'un blocage ne garde qu'une paire prouvée par son
  contenu (avant : la première présente par son nom, altérée ou non ; R-D01, fermé avec) ; le périmètre seul
  et le chemin sans état lisent leur préséance sur la liste où ils ont jugé la paire (une seconde liste
  donnait le numéro d'un refus rétréci entre les deux) ; le faux Azure sonde depuis chaque bord des plages
  qu'une règle nomme, et l'oracle lit l'union de ces plages, jamais deux ports ; l'oracle du périmètre
  (`_behind_our_perimeter`) lit les ports source (la graine 144700772, figée dans
  `test_invariant_regressions.py`). Tests : `tests/unit/test_strict_denies_review.py` ; mutants
  M9360–M9363, M9366–M9368.

### R-D18 — Un groupe de sécurité d'application, ou l'absence de préfixe, pris pour la preuve d'un refus (fermé, ISO5)

- **Ce qui cassait.** `_side_covers` (`nsg_addresses.py:54`) rend « couvre » pour un groupe de sécurité
  d'application (ASG) et pour un côté sans préfixe ; `_side_is_any` (`nsg_addresses.py:235`) lit un côté sans
  préfixe comme « toute adresse ». Ce choix est prudent pour une allow du client (mieux vaut dire un
  contournement possible) ; il est à l'envers pour nos refus, que les mêmes fonctions jugent. Un refus de
  Glorfindel dont un côté devient un ASG est dit bloquant ou isolant, alors qu'un ASG ne contient jamais
  l'adresse publique d'un blocage, et qu'il peut ne tenir qu'une partie des cartes. Le faux Azure lit lui
  aussi l'absence de préfixe comme universelle et n'évalue pas les ASG (`tests/unit/fake_azure.py:1162`).
- **Pourquoi haute.** Même effet et même condition que R-D17 : une seule écriture d'un tiers, un état
  intact, une vérification qui dit tenu. Codex (H2), vérifié dans le code. C'est l'erreur inverse de
  R-B01.
- **État.** **Fermé par ISO5** (#1534, PR #1548, avec R-D17). Deux lectures distinctes : « peut couvrir »
  (`_side_covers`, `_side_is_any`), inchangée pour une allow du client (un contournement possible, dit) et
  pour l'appartenance d'une règle à une carte (`_deny_applies`) ; « couvre toutes les adresses requises »
  (`_names_every`), pour nos refus : `*`, `any` ou un préfixe explicite qui tient l'adresse, jamais une
  étiquette ni un côté sans préfixe ; un groupe sur le côté laisse la preuve indéterminée, lue « non tenue »
  (la réaffirmation réécrit notre règle sous sa forme explicite). La signature de la quarantaine lit aussi
  les groupes. Le faux Azure évalue un groupe par les ip-configs qui le portent (`add_vm`, `asgs`) ; chaque
  carte du monde des invariants en porte un à elle, et la machine met un groupe à la place d'un préfixe (le
  sien, ou celui d'aucune carte : la règle `a_deny_made_a_group`). Une allow du client garde son traitement, figé par
  `test_a_customer_allow_by_group_or_with_no_prefix_still_may_cover`. Mutants M9284–M9290.
  **Hypothèse d'Azure, à mesurer au banc** : un groupe dans une règle tient les adresses des ip-configs
  qui le portent, et seulement elles ; Azure refuse un côté sans préfixe ni groupe, et un côté qui porte
  les deux (le code lit l'un et l'autre du côté prudent). **La relecture** : « tout pair » d'un refus
  d'isolement est `*` ou `any`, ou `0.0.0.0/0` (`::/0`) seulement quand chaque adresse de la carte est de
  cette famille — une carte double pile atteignait IPv6 derrière un `0.0.0.0/0` dit isolant ; le côté
  universel d'un blocage de périmètre, `*` ou `any` (M9364, M9365). Le faux Azure porte les groupes par
  ip-config (`asgs` en `{ip: [ids]}`) et les résout dans le VNet du flux : une adresse reprise dans une
  autre VNet ne prête pas les siens. I4 (`_scoped`) admet un groupe à la place des adresses seulement si
  ses membres sont la carte que la règle nomme (M9369). **Limite, hors du lot** : `_drops_all_of` (I3P), qui
  prend le refus d'un client pour preuve, lit encore son côté propre en « peut couvrir » (un côté sans
  préfixe compté comme tout le monde ; les groupes, eux, écartés par `_dropped_first`) ; Azure refuse un
  tel côté (hypothèse), donc non joignable. ISO4 (#1533) n'y étend pas « peut couvrir » aux étiquettes
  (`tags=False`, M9576) ; le côté sans préfixe reste tel, non joignable.

### R-B17 — Une connexion déjà établie survit à un blocage dit tenu (mesuré pour Azure, la coupure à prouver)

- **Ce qui casse.** Le blocage pose ses refus et la vérification les juge par leur contenu ; rien, dans
  `glorfindel/providers/azure/blocks.py`, ne coupe ni ne compte une connexion déjà établie avec
  l'adresse (le drain n'existe que pour l'isolement, `isolation.py:294`). D'après la documentation
  d'Azure, une règle neuve s'applique aux connexions neuves : une session ouverte avant le blocage
  continuerait, alors que le résultat dit `blocked`. Le faux Azure jugeait chaque sonde comme une décision
  neuve, et ne pouvait pas le voir ; il tient depuis ISO6 les sessions ouvertes (ci-dessous).
- **La mesure du 08/12** (Jonathan, au banc : une VM en `non_disruptive`, une adresse bloquée à la main
  par la CLI, le blocage vérifié). Les connexions neuves de l'adresse refusées 6 fois sur 6 (une
  expiration), de 90 s à 7 min 46 s après le blocage ; deux sessions ouvertes avant lui, l'une active,
  l'autre inactive (le keepalive de sshd, 120 s), intactes plus de 9 min après ; la levée vérifiée.
  L'hypothèse d'Azure tient : **un blocage ne coupe pas une session déjà ouverte**. Un blocage posé à la
  main par la CLI n'en coupe jamais (la décision du 07/12 ne coupe qu'après une connexion réussie vue,
  autonome ou à l'approbation d'une carte qui l'annonce, ci-dessous).
  **Ce qui n'a pas été mesuré** : la coupure d'ISO6b (un login vu, un brute force réussi, puis le
  blocage et son `ss -K`) — le second passage au banc, après ISO6b. **Mesuré le 10/12 sur bree** (le
  `ss` de l'image du banc, iproute2 5.15.0) : la lecture d'une adresse IPv4 sur une socket double pile —
  `dst a.b.c.d` nomme aussi la socket double pile `::ffff:a.b.c.d`, `dst [::ffff:a.b.c.d]` est compris
  et ne nomme que la socket double pile, le filtre de la coupure montre les deux ; la même lecture qu'en
  local (iproute2 6.1.0, la boucle locale).
- **Pourquoi haute.** Le blocage est l'action autonome de la 1.0, et son verdict ne disait pas
  cette limite. Comme R-E04 : haute tant que l'hypothèse d'Azure tient ; moyenne si le verdict dit tout de
  suite « connexions neuves seulement ». Codex (H4) ; l'hypothèse sur Azure, mesurée le 08/12 : elle tient.
- **La décision du 07/12** (Jonathan, Q1, option 3, « couper si vu réussi »). Deux branches, selon ce que
  la watch a vu :
  - **une connexion réussie vue** depuis l'adresse (une ligne sshd « Accepted », la marque de la
    corrélation COR1 sur la ligne du brute force : `Correlation`, `SuccessfulLogins`) : le blocage coupe
    aussi les sessions de cette adresse sur la VM (`ss -K`, l'adresse seule et sa forme IPv4-dans-IPv6,
    validée comme un hôte avant le shell : `providers/azure/block_drain.py`). La coupure part dans le mode
    du blocage : autonome là où il l'est, annoncée sur la carte en `human_only` et lancée à son
    approbation (la file, le disjoncteur), jamais par un autre geste (`contain`, la réaffirmation) ;
  - **rien de vu** : le blocage seul, et la carte, le fil et la doc le disent : « Blocked: new
    connections only; a session already open is not cut. », puis ce que l'isolement couperait, selon le
    système de la VM (ISO6c, #1925) : Linux, « Isolating the VM cuts its host TCP sessions (Linux). » ;
    Windows, « Isolating the VM does not cut it either (Windows). » ; inconnu (ni la coupure ni l'enquête
    ne le disent ; le cas par défaut, l'enquête ne tournant qu'avec `GLORFINDEL_ENQUIRY=loop`), « Isolating
    the VM cuts its host TCP sessions under Linux only, not under Windows. ».

  La preuve se lit dans ce que la watch tient déjà (la ligne du signal), aucune requête de plus ; une
  lecture des connexions illisible (`LoginCheck` « unchecked ») n'est pas une preuve : pas de coupure, et
  la carte le dit. La preuve qu'annonce une carte est tenue en mémoire par la watch, par l'id de la carte,
  jamais lue sur la carte du magasin (SEC-B) ; une preuve que la watch ne tient plus (redémarrée depuis, ou
  la preuve expirée ou écartée) : l'approbation bloque sans couper, et le blocage est dit non vérifié
  (`lost`). Une coupure `pending` occupe encore la Run Command de la VM : un isolement décidé ensuite
  pourrait voir sa coupure refusée en conflit (à mesurer avec ISO6). La coupure se vérifie comme celle de
  l'isolement (L7) : des sessions restantes, un Run Command refusé (le rôle « Session Drain »), Windows,
  une coupure encore en cours après sa première attente (jamais suivie : elle ne remplace pas celle de
  l'isolement) — le blocage reste, non vérifié, dit sur la carte. L'heure de la coupure s'écrit sur
  l'entrée du blocage (`drains_at`) : la garde des Run Command de Glorfindel (SID1) la lit comme une
  coupure de la VM. Code : `glorfindel/block_cut.py` ; tests : `tests/unit/test_block_cut.py`, M2520–M2524.
- **Le faux Azure** (ISO6, #1535) tient l'état « connexion établie » (`tests/unit/fake_sessions.py`) : une
  session s'ouvre quand les NSG la laissent entrer, aucune règle ne la ferme, seul un `ss -K` lancé dans
  la VM le fait, lu selon son filtre comme `ss` le lit (`and` et `or` au même rang, de gauche à droite,
  mesuré sur iproute2 6.1.0). La machine à invariants en tire (`someone_logs_in`,
  `block_after_a_login_seen`) et juge deux propriétés sur les sessions du monde du test (A0) : I3K, ce que
  la coupure compte de restant est ce qui reste (aucune quand elle se dit faite), un blocage sans connexion
  vue se dit « new connections only » ; I4K, la coupure ne ferme que les sessions de l'adresse sur sa VM.
  La lecture la plus stricte de la double pile : `dst a.b.c.d` ne nomme que la socket IPv4,
  `dst [::ffff:a.b.c.d]` que la socket double pile (mesuré en local, puis le 10/12 sur bree, iproute2
  5.15.0 : `ss` est plus large, `dst a.b.c.d` nomme aussi la socket double pile) ; le filtre du code
  nomme les deux, donc tient sous l'une ou l'autre lecture. Tests : `tests/unit/test_fake_sessions.py` ; mutants M5683–M5685.
- **État.** Traité dans le code par **ISO6b** (#1824) ; **mesuré pour Azure seul** le 08/12 (ISO6, #1535) ;
  ouvert : la coupure d'ISO6b au banc, au second passage.
- **Ce qui le ferme.** Le second passage au banc : une session ouverte après un brute force réussi,
  coupée par le blocage (la forme qu'écrit `ss` d'une adresse IPv4 sur une socket double pile, mesurée
  le 10/12 sur bree : le filtre de la coupure la nomme).

## 4. Le registre

Chaque ligne : l'identifiant (R-…), le constat, sa source, ce qui casse, l'état, la sévérité et sa
raison. « Nouveau » : trouvé par la relecture adverse du 02/12.

### A. Isoler, la quarantaine

| # | Constat | Source | Ce qui casse | État | Sév. |
|---|---|---|---|---|---|
| R-A01 | Les couches au-dessus du NSG (règles d'administration d'Azure Virtual Network Manager, routes, pare-feu) ne sont pas lues | `preuves.md` (« Couches au-dessus du NSG ») ; `docs/azure.md` (Phase B) ; `glorfindel/readiness.py:294` | Une règle d'administration qui laisse passer contourne la quarantaine ; l'isolement est dit vérifié | Ouvert, sans issue (Phase B au backlog) ; proposé : **ISO11** | M : une configuration de l'administrateur du client, dite « non vérifiée » par la préparation, jamais au moment d'agir |
| R-A02 | Le repli par règles ne refuse ni DNS ni IMDS | `docs/azure.md` (« DNS/IMDS ») | Ces deux voies restent ouvertes quand la quarantaine est refusée | Accepté (Jonathan, 19/10) ; dit sur la carte (`platform_open`) | M : dit |
| R-A03 | Première carte nue, quarantaine désactivée : rien n'est posé | `docs/azure.md` | La VM n'est pas isolée | Accepté ; le cas de la carte suivante est fermé (ISO1, #1194, M7681–M7682) | M : dit, l'action échoue |
| R-A04 | Windows : la coupure des sessions n'est pas faite | `docs/azure.md` ; `glorfindel/response/policy.py:127` | Une session déjà ouverte survit à l'isolement | Ouvert, dit sur la carte | M : dit |
| R-A05 | Un NSG à règles en ligne sous Terraform : un `apply` défait l'isolement ou le blocage | `module-isolation-iac.md` ; #1484 (NSGB1, le NSG du banc) | La réaffirmation remet une fois, puis alerte | Ouvert : #1484 (NSGB1, le NSG du banc) ; chez un client, la limite de la conception L5 | M : dit, pas tenu |
| R-A06 | Quarantaine détachée par un tiers d'une carte dont l'état est perdu | `reaffirmation.md` (§3.4, E9) | Personne ne le lit, ni le code ni l'oracle | Accepté (E9) ; la limite est écrite dans `docs/azure.md` (« Isolation JIT par NSG de quarantaine », DOC20, #1685) | M : double faute, mais silence |
| R-A07 | Nouveau. `VirtualNetwork` lu comme les plages RFC 1918, dans le code et le faux Azure | `_prefix_covers`, `nsg_addresses.py:44` ; `tests/unit/fake_azure.py:1130` | Sur un VNet hors RFC 1918, une allow `VirtualNetwork` placée avant le refus du repli n'est pas vue ; l'isolement est dit vérifié | **Fermé par ISO7a** (#1690) : la vérification de l'isolement lit `VirtualNetwork` comme tenant les adresses de la carte, quelle que soit leur plage (`own_vnet`, `nsg_addresses._side_covers`, la même lecture de préséance) : contourné, jamais vérifié ; le plan et les blocages gardent leur lecture (`tests/unit/test_fallback_said.py`, M321) | M : repli seul et adressage peu courant |
| R-A08 | Nouveau. Le repli borne un refus aux adresses de la carte ; un NSG compare des adresses sans leur VNet | `_scope_to_nic` (`nsg.py:183`) ; `isolation.py:157` | Derrière un NSG partagé par deux VNets qui se recouvrent, le refus coupe aussi la VM d'une autre VNet qui porte la même adresse, sans le dire | **Dit par ISO7a** (#1690) : une fois le refus borné écrit (la lecture ne retarde jamais la mise en confinement), le NSG lu une fois, et les cartes de l'abonnement listées dès qu'il gouverne une autre carte que celles de la VM, du même VNet comprise, ou un sous-réseau d'un autre VNet ; une carte d'un autre VNet à la même adresse est dite (`same_address`, la note de la notification et de la carte « executed », la raison de la carte `verification_failed`, le journal), les deux VM nommées ; la liste illisible, « pas connu » (`same_address_unread`). Limite **gardée par ISO28** (#1738) : l'état d'isolement (`isolation.py:212`, `response/same_address.py` ; un état d'avant sans le champ se lit comme avant, un champ d'une autre forme « pas connu », jamais « aucune autre VM » ; la levée l'efface avec l'état), l'approbation (`approval.py:341-343`, `verify_approved` : la réponse, la raison de la carte `verification_failed`, la carte « executed » du disjoncteur, `action_breaker.py:689`), la réaffirmation (la carte de remise en place la redit, lue dans l'état, une fois par remise, `reassert.py:359`) et la tuile de la console (`/api/state`, la puce « ⚠ same address », échappée) ; ni `glorfindel list`, ni le bot, ni une isolation partielle (`_record_partial_isolation`), ni une remise en place en échec ne la disent (`tests/unit/test_same_address_kept.py`, M441–M445). Le placement inchangé : **tranché B par Jonathan le 07/12** (garder le placement et dire le fait, plutôt que refuser ce placement ou chercher un NSG qui ne gouverne que la carte), ce que font ISO7a et ISO28 ; rien à coder ; Azure (à mesurer) (`tests/unit/test_fallback_said.py`, M197, M198, M252). Le même mécanisme, non dit, sur le deny d'ISO10b (R-A10) : borné aux adresses de la carte sur le NSG de quarantaine régional, il retire aussi la source forensique d'une VM en quarantaine d'un autre VNet à la même adresse (il ne fait que resserrer ; écrit comme limite) | M : repli, NSG partagé et plages recouvrantes à la fois |
| R-A09 | Nouveau. Le repli ne couvre que les adresses de la carte : une carte qui fait suivre le trafic (IP forwarding) ou un frontal à IP flottante | `isolation.py:157` | Un trafic dont l'adresse n'est pas celle de la carte n'est pas refusé ; l'isolement est dit vérifié | **Fermé par ISO7a** (#1690), côté « dire » : une carte qui fait suivre le trafic (`enable_ip_forwarding`, lu comme l'attribution le lit) tenue par un refus borné est dite partielle (`fallback_gaps`, `verified: false`), sur un NSG partagé comme sur le sien ; seule une paire any/any la couvre ; aucune écriture de plus ; l'IP flottante d'un frontal : à mesurer (`tests/unit/test_fallback_said.py`, M322) | M : repli seul |
| R-A10 | Nouveau. L'accès forensique garde ouverte une source déclarée, et le drain l'épargne | `quarantine.py:384` ; `isolation.py:332` ; ISO10b : `forensic_withhold.py` | Si l'incident vient d'une source forensique, l'isolement est dit tenu sans l'être pour elle ; rien ne compare la source du signal aux sources forensiques | Fermé (ISO10b, #1829) sur la réponse du mainteneur du 07/12 (Q14 B, « Retirer l'adresse ») : l'adresse exacte que la configuration nomme sûrement est retirée de l'accès forensique de cette isolation seule — un deny vers les adresses de la NIC avant l'allow forensique, sur le NSG de quarantaine (`forensic_withhold.py`), l'allow partagé intact : les autres sources forensiques et les autres VM en quarantaine gardent leur accès (sauf une VM d'un autre VNet qui porte une même adresse derrière ce NSG, voir « Restent ») ; la coupure n'épargne plus ses sessions ; l'état la retient pour toute ré-isolation (une isolation restée partielle note les adresses demandées), la levée la rend (un retrait refusé rend la levée partielle) ; le repli par règles n'a rien à retirer (sa paire de deny tient déjà) ; rien retiré sur une NIC : dit, « there the isolation does not hold against it » ; la carte avant le clic dit le retrait et comment le défaire, le résultat dit où et comment la rendre avant la levée ; un « peut-être » ne retire rien ; un préfixe n'est jamais retiré (le signal ne nomme que des adresses exactes) ; un fournisseur sans le crochet `isolate_withholding` (AWS) isole comme avant et le dit. **La priorité mesurée (QPR1, #2153)** : au banc le 21/12/2026, Azure refuse une règle à 90 (« Allowed range 100-4096 ») — l'accès forensique posé à 90 faisait échouer l'isolement par quarantaine dès qu'une source forensique était déclarée. Nouvelle disposition, décidée le 21/12 (`quarantine_layout.py`) : entrant, les deny retirés à 100–119, l'allow forensique à 120, le refus de tout à 130 ; sortant inchangé (100, DNS 110, IMDS 111) ; ce qui ouvre la quarantaine jugé par sens ; une quarantaine déjà posée (refus entrant à 100, sans allow forensique) lue intacte, les sources forensiques y coupées, réécrite en place à sa prochaine application ; le faux Azure n'épargne plus ces règles (`tests/unit/test_quarantine_layout.py`, M7265–M7270). Reste à mesurer au banc : une isolation avec une source forensique, la réécriture d'une quarantaine posée. Restent, hors de cette ligne : le reset, le balayage des orphelins et la levée d'une VM supprimée à l'état perdu (ISO22b) ne retirent pas un deny retenu (laissé, il ne fait que resserrer) ; des VNets qui se recouvrent derrière le NSG de quarantaine régional : le deny, borné aux adresses de la NIC, coupe aussi l'adresse retirée d'une VM en quarantaine d'un autre VNet qui porte une même adresse, sans le dire (le mécanisme de R-A08, rattaché à sa question ; il ne fait que resserrer) ; une NIC double pile (un deny qui mêle IPv4 et IPv6, peut-être refusé, alors dit « not withdrawn ») ; la fenêtre brève entre la pose de la quarantaine et l'écriture du deny. Avant : dits (ISO10a, #1691) : chaque adresse du signal comparée aux sources forensiques au moment d'isoler (un préfixe compte, une configuration illisible vaut « peut-être ») ; une adresse avec son port, ou un IPv4 mappé en IPv6, comparée sous sa forme d'adresse IPv4 ; une comparaison qui échoue vaut « peut-être », jamais un isolement dit échoué ; le résultat (`forensic_signal_sources`, `forensic_note`), le journal, la carte exécutée, l'annonce et la carte d'une vérification qui échoue le disent ; **la carte à approuver le dit avant le clic (ISO10c, #1698)** : la carte qui propose `isolate_vm` à un humain (mode qui la retient, confiance trop basse, disjoncteur, preuve attendue, plafond) porte les mêmes champs et « the signal's source <ip> is a declared forensic source: isolating will not hold against it », dits par la console (la tuile et sa fenêtre « details »), le bot, le webhook et `glorfindel pending` ; une carte repliée garde ce qu'elle disait, la carte qui devient `uncorroborated_signal` aussi ; la carte, son type, sa clé et l'approbation restent ceux de main | M : l'exception voulue d'I1, jamais dite au moment de l'incident |
| R-A11 | Nouveau. Le drain ne voit que l'espace réseau de l'hôte, et ne compte que TCP | `isolation.py:336` | Une session d'un conteneur, d'un tunnel du noyau ou en UDP n'est ni coupée ni comptée ; la carte dit « sessions coupées » | Dits (ISO10a, #1691) : le résultat du drain porte `scope: "host TCP"` et `not_seen` ; la clôture, la carte, le dossier, la console et le bot disent « host TCP sessions cut; containers, kernel tunnels and UDP not seen » (« host TCP cut: <statut> » dans la vérification de la carte exécutée, console et bot, ISO10c) ; la note de l'isolation qui retire la source forensique du signal dit ce que la coupure a coupé et ne voit pas, telle qu'elle a fini (ISO10b, #1829) ; un drain qui parcourt les espaces réseau : à faire. Ouvert pour la part « faire » ; Azure (la persistance de l'UDP, à mesurer) | M : le drain complète les règles, mais son résultat est affirmé |
| R-A12 | Nouveau. Seul le sous-réseau de la première ip-config d'une carte est lu | `network.py:227` | Si une carte a des ip-configs dans deux sous-réseaux, le repli ne couvre que le premier | **Fermé par ISO7a** (#1690), côté « dire » : les ip-configs lues toutes (`ip_subnets`) ; plus d'un sous-réseau et un refus sur un NSG de sous-réseau, l'isolement est dit partiel (`fallback_gaps`) ; sur le NSG de la carte, qui les gouverne toutes, vérifié ; aucune écriture sur un autre NSG ; limite, côté prudent : deux sous-réseaux qui portent le même NSG sont dits partiels aussi, alors que le refus les couvre tous deux ; Azure (le cas est-il permis ? à mesurer) (`tests/unit/test_fallback_said.py`, M195, M196) | B : hypothèse sur Azure |
| R-A13 | Nouveau. Deux isolements par repli de deux VM sur un même NSG prennent la même priorité | `isolation.py:438` (verrou par VM, aucun par NSG) | L'un échoue, dit par une escalade | **Fermé par ISO17** (#1713) : le repli lit les règles du NSG, choisit la priorité et écrit sa paire sous le verrou de ce NSG (`_nsg_lock`, un verrou de fil et un flock, comme celui de la VM), pris après celui de la VM, un NSG à la fois : le NSG de rechange se prend après avoir lâché le premier, et le retour au premier le relit ; attendu `GLORFINDEL_VM_LOCK_WAIT_S` au plus, puis refusé en nommant le NSG, rien d'écrit dessus. Le blocage par règles (`_block_ip_vm`, `_block_ip_subnet`) prend le même verrou ; aucune écriture de plus. **Reste** : le refus par Azure de deux règles d'un sens à une même priorité est prouvé sur le faux Azure, jamais mesuré au banc ; trois autres choix de priorité ne prennent pas ce verrou : la règle des ports de probation (`probation_ports.free_priority`, un autre calcul, qui revient à « tenue » sur un échec), la remise d'une règle déplacée par une ancienne version (`network._restore_bumped`, à sa priorité notée, pas un choix libre) et le NSG de quarantaine (déjà sous `_quarantine_lock`) ; une écriture d'un tiers (Terraform, le portail) entre la lecture et l'écriture reste possible : Azure la refuse alors, dit par l'escalade, comme avant (`tests/unit/test_isolation_shared_nsg.py`, M371, M372) | B : dit |
| R-A14 | Nouveau. `isolate_vm` et `release_isolation` prennent le dernier segment de tout identifiant comme nom de VM | `glorfindel/response/ids.py` | Un identifiant qui n'est pas celui d'une VM viserait une VM du même nom ; l'amont filtre déjà | **Fermé par ISO17** (#1713) : l'isolement, la levée, le blocage, sa levée, le drain et le balayage (`sweep_vm_rules`) refusent un identifiant qui n'est pas celui d'une VM autonome avant toute lecture, toute écriture et tout verrou (`standalone_vm_id`, la forme `/subscriptions/<s>/resourceGroups/<g>/providers/Microsoft.Compute/virtualMachines/<nom>`, casse ignorée, une barre finale tolérée et retirée ; `NotAVmId`, en anglais) : une instance de groupe identique, une carte, un disque, une extension ; `_parse_vm_resource_id` inchangé. Un identifiant de VM passe comme avant, sa barre finale aussi (sur main, elle nommait une VM vide). **Reste**, gardé tel quel (tranché A par Jonathan le 07/12 : garder le refus qui dit le geste, pas de lot de suite) : un état noté par une version antérieure sous un tel identifiant (seulement par un geste qui l'aurait donné ; l'amont le filtre) ne se lève plus sous cet identifiant : le refus le dit et donne le geste, la levée par l'identifiant de la VM, qui lit ses règles sur Azure et retire celles de Glorfindel ; l'état ancien reste, et sa réaffirmation échoue en le disant (une alerte, `reassert.py`), sans réisoler ; les lectures (`verify_isolation`, `verify_block_ip`) et le dry-run ne sont pas gardés (`tests/unit/test_isolation_shared_nsg.py`, M373–M375) | B : défense en profondeur |
| R-A15 | Nouveau. Une carte double pile : une seule règle du repli mêle IPv4 et IPv6 | `isolation.py:157` | Si Azure refuse le mélange, l'isolement échoue sur cette carte, dit | Ouvert, à mesurer au banc (hors d'ISO7a) ; Azure (à mesurer) | B : dit |
| R-A16 | L'agent invité retenu sous la quarantaine (hypothèse de #677) | `docs/azure.md` | La coupure attend plus de 300 s ; la session reste ouverte pendant ce temps, dit | Ouvert, hypothèse non départagée | M : dit |

### B. Bloquer une adresse

| # | Constat | Source | Ce qui casse | État | Sév. |
|---|---|---|---|---|---|
| R-B01 | Nouveau. Une étiquette de service d'une allow du client n'est jamais comptée devant un blocage | `_prefix_covers` (`nsg_addresses.py:28`) ; `blocks.py:108` ; `verify_block.py:191` ; `fake_azure.py:1154` | §3 | **Fermé côté prudent par ISO4** (#1533), resserré par ISO4b (#1582 : côté attaquant seul, préséance inconnue, condition de port) ; la mesure au banc reste | **H** (§3) |
| R-B02 | Une ligne forgée peut nommer, au bon port et au bon moment, une adresse vraiment connectée | `corroboration.md` (« Ce que le rapprochement vaut ») ; modèle de menace | Le blocage corroboré part seul sur une adresse légitime | Ouvert, assumé par la conception ; #632 | M : le fait d'un compte déjà dans la VM, une seule adresse qui parle à cette VM, réversible, dit sur la carte ; `never_block` protège les adresses déclarées |
| R-B03 | Les seuils de la preuve par les flux (2 paquets, 75 octets) ne sont mesurés que sur de vraies connexions | `corroboration.md` (« Les seuils ») | Une sonde pourrait passer pour une connexion | Ouvert, à mesurer (M1b) ; #632 | M : borné par la garde des adresses |
| R-B04 | Les écrivains du compte des flux, par un groupe | modèle de menace | Un écrivain légitime du groupe pourrait écrire la preuve | Ouvert, planifié : #632 | M : un droit d'écriture sur le compte |
| R-B05 | Nouveau. Une table jugée sûre dispense de la preuve par les flux, y compris pour une action qui nomme une adresse | `glorfindel/corroboration_query.py:36` (`SAFE_TABLES`) | Pour une table des flux agrégés, l'adresse source n'est pas une preuve d'origine (`corroboration.md`, §3.10) ; un blocage pourrait partir seul sur une adresse qui n'a pas parlé | **Fermé par ISO9** (#1678) : une action qui nomme une adresse (`corroboration.ADDRESS_ACTIONS`) ne passe que sur un verdict dont la source tient `flow_blobs` ; `not_required`, ou corroboré sans les flux, c'est `unknown`, une carte approuvable en un clic (`corroboration.address_unproven`), jugé après le plafond de la règle (`corroboration.address_guard` : un blocage ramené à l'instantané garde son instantané seul) ; la relecture du disjoncteur demande la même chose, sur cette adresse (`corroboration.passes`) ; l'isolation sur une table sûre part seule comme avant (M290–M292 ; `test_corroboration_address.py`). ISO9b (#1701) : une carte repliée dont le verdict change (son statut, sa source, son adresse) dit la raison du verdict qu'elle porte, la première gardée dans `first_reason` (`escalations._verdict_changed`, M331) | M : aucune règle livrée ne lit cette table ; disjoncteur |
| R-B06 | Nouveau. Rien ne rejuge un blocage tenu dont l'adresse est devenue protégée | `blocks.py:54` (la garde à l'écriture seule) ; `reassert.py:510` | Une adresse réattribuée au client, ou déclarée ensuite dans `never_block`, reste bloquée sans carte | **Fermé par ISO9** (#1678) : à chaque passe de la réaffirmation, sous le verrou de la VM, chaque blocage tenu est rejugé par la règle de la garde à l'écriture (`policy.refuses_block`), sur la config et le réseau du client lus sur le disque ; protégée, une carte `protected_block` sans bouton qui dit la plage, la couche et la levée à la main, une fois tant que le fait dure ; jamais levé par la protection (`glorfindel/reassert_protected.py`, M293–M295 ; `test_reassert_protected.py`). ISO9b (#1701) : un blocage de la zone exposée garde son expiration (SEC2c, inchangée) ; sa carte dit l'échéance, et la levée par l'expiration ferme la carte encore en attente avec sa raison, la cause dite par la levée elle-même, jamais cherchée dans un texte qui nomme des VM (M329, M330, M334) ; une liste du réseau du client d'une autre forme, ou dont ses lecteurs ne lisent pas les valeurs, est illisible (décision 4) : les couches de la config restent jugées, la découverte suivante la réécrit (M332, M333) | M : rare, mais aucune escalade |
| R-B07 | Les blocages d'Internet n'expirent pas ; leurs priorités franchissent la plage promise ; le NSG a une borne de règles | `_pair_priorities` (`nsg.py:221`) ; `blocks.py:99`, `:394` ; `internet_blocks.py` ; `docs/glorfindel.md` ; `docs/azure.md` ; #1479 | Après de nombreux blocages, le suivant est écrit derrière une allow du client (dit contourné), puis l'écriture échoue | Ouvert, en partie (relu par ISO21). **L'expiration, fermée** par BLK1 (#1479, PR #1614) et BLK1c (#1623, PR #1632) : un blocage d'Internet levé 7 jours après la dernière détection de son adresse (`internet_seen.py:62`, `EXPIRY_S`), retenu dans le doute ; `test_internet_blocks.py::test_a_block_of_the_internet_expires_7_days_after_its_last_detection`, `test_internet_lift_held.py` ; M9735–M9740, M9764–M9771, M9828–M9837, M9858–M9861, M9881–M9882. **La borne de règles, fermée** par les mêmes : au-delà de 200 blocages sur un NSG (400 règles ; la page des limites d'Azure lue le 07/12 en dit 2,000 par NSG, non mesuré — « 1000 » jusqu'à BLK2b4), les plus anciens d'Internet levés à la passe suivante (`internet_blocks.py:79`, `CAP_PER_NSG`) ; `test_past_the_cap_the_oldest_block_of_the_nsg_is_lifted` ; M9740, M9766. Reste ouvert : ceux que la borne ne lève jamais (posés à la main, de la zone exposée) sont seulement dits au journal. **La plage, ouverte, sans issue** : un blocage prend la première priorité libre de 200 à 3990 par pas de 10 (`blocks.py:99`) ; au 81e blocage d'un NSG au plus tard, il est écrit à 1000 ou au-delà, hors de la plage 100–999 que `docs/azure.md` promet à Glorfindel, là où vont les allow du client : dit contourné s'il passe derrière l'une d'elles, jamais tu. La borne de 200 ne l'empêche pas | M : chaque échec est dit |
| R-B08 | La liste du réseau du client : une lecture fausse ou en panne tait une adresse publique du client | modèle de menace (SEC2b) | Cette adresse redevient bloquable | Accepté (décision 4 du 23/11), dit | M : borné (plages privées, `never_block`, la lecture d'avant gardée) |
| R-B09 | La configuration (`never_block`, `networks`) est écrite par la console | modèle de menace | Une console prise retire une protection | Ouvert ; planifié : #413 (FS1), #851 | M : une console compromise d'abord |
| R-B10 | Sous un rôle Reader borné, des VNets hors de portée sont tus dans la liste du réseau du client | modèle de menace | Leurs adresses publiques deviennent bloquables | Accepté, limite dite | M : dit |
| R-B11 | `block --scope subnet` touche les voisines de la VM nommée | modèle de menace (CMD1b) | Un geste humain qui coupe plus que la VM | Accepté (14/11) : dit, jamais refusé | M : geste humain, dit |
| R-B12 | Le disjoncteur laisse partir 5 actions avant de sauter, et peut servir de levier | modèle de menace (DJA1) | Une vraie réponse devient une carte pendant 15 minutes | Accepté (23/11, 29/11, 30/11) | M : dit |
| R-B13 | HLD1 : le titre d'un groupe dit « blocked » alors que ses cartes sont retenues | #1486 | Un libellé dit bloqué ce qui ne l'est pas ; chaque carte dit « held » | **Fermé par HLD1** (#1486, PR #1619) : le titre d'un groupe de cartes retenues dit « — held » (`escTitle` par `_heldTitle`, comme `escalations.action_label`), jamais « Suspicious IP blocked ×3 » ; un groupe ne mêle jamais une carte retenue et une action partie (M9806, M9815, M9816 ; `test_console_rule_titles.py`) | M : le libellé ment, la carte non |
| R-B14 | Nouveau. Une adresse IPv6 garde ses `:` dans le nom de règle | `blocks.py:479` ; `network.py:359` | Si Azure refuse ce nom, le blocage échoue, dit (`action_failed`) | **Fermé par ISO19** (#1717) : le nom d'une adresse IPv6 est un jeton de 26 caractères (l'adresse entière en base32hex, ni `:` ni `-`) — `glorfindel-block-<jeton>` sur un NSG de sous-réseau, `glorfindel-block-<jeton>-<marque de la carte>` sur une carte (76 caractères, 80 avec `-out`, sans le nom de la VM), le second nom (I4A) le jeton décalé de 2^128 ; deux adresses n'ont jamais un nom commun, un nom IPv6 ne se lit jamais comme un nom IPv4 ni l'inverse ; un nom IPv4 reste le même à l'octet, `::ffff:a.b.c.d` garde le nom de son IPv4 (SEC2b) et la vérification le lit comme le déblocage ; la vérification, le déblocage, le reset, la promotion, les règles d'une carte nue, d'une VM supprimée (dites, jamais retirées sans preuve) et le balayage des orphelines lisent cette forme ; le plafond et les 7 jours de BLK1 la comptent comme l'IPv4 (`tests/unit/test_block_ipv6.py`, M386–M389, M394). La règle d'Azure sur un nom de règle, **mesurée le 10/12 sur le NSG du banc (Q26)** : un deux-points refusé (`InvalidResourceName` : caractères de mot, `.`, `-`, `_` ; 80 au plus ; commencer par un caractère de mot, finir par un caractère de mot ou `_`), celle de la documentation, que le faux Azure tient — aucune règle de l'ancienne forme n'a pu être posée, close (décision du 07/12 : refusée, c'est clos). Reste : un bloc IPv6 sur une carte ne nomme pas sa VM : celui d'une VM supprimée, son entrée perdue, se rattache par l'adresse et une marque qu'aucune carte ne porte | B : dit |
| R-B15 | Nouveau. Le port de la menace est deviné à 22 dès qu'une règle ou une ligne nomme SSH | `glorfindel/agent.py:2038` | Une allow du client sur un autre port SSH est lue comme exposition, pas comme contournement | Ouvert, sans issue | B : chemin humain seul ; la preuve par les flux est sur le port prouvé |
| R-B16 | Nouveau. Le réseau du client ne lit ni les passerelles VPN locales ni ExpressRoute | `providers/azure/client_network.py:88` | L'adresse d'un site du client reste bloquable sauf `never_block` | **Fermé par ISO15** (#1709) : la découverte lit, en lecture seule, les passerelles de réseau local (par groupe de ressources : ceux que tiennent les autres listes), les sites VPN d'un Virtual WAN et les préfixes publics qu'annonce un peering Microsoft d'ExpressRoute ; leurs adresses sont le réseau du client, jamais bloquées, la source nommée (« local network gateway … », « VPN site … », « ExpressRoute circuit … ») ; l'adresse d'un équipement de site, même dans la zone exposée, n'est pas un seul hôte ; un groupe refusé, ou des groupes laissés inconnus par une liste non lue, sont dits (lecture partielle), la liste d'avant gardée, ce que la lecture a lu ajouté ; une liste écrite avant ISO15 se lit encore, sans hôte vérifiable dans la zone jusqu'à la lecture suivante (`tests/unit/test_client_sites.py`, M358–M362). **Puis ISO15b** (#1715, la relecture r1 d'ISO15) : la note de démarrage de la zone exposée nomme l'équipement d'un site et les préfixes ExpressRoute qui y tombent, chacun par sa source ; la ligne d'inventaire compte les sites (`tests/unit/test_client_sites_said.py`, M376–M378) ; `docs/azure.md` dit le coût de la lecture par groupe (G + 2 appels toutes les 10 min ; un groupe refusé ou disparu rend la lecture partielle, la zone inactive jusqu'à la lecture entière suivante). Reste : les routes apprises par BGP d'un peering privé ne sont pas lues (Reader ne les liste pas) ; ~~une passerelle seule dans un groupe qu'aucune autre liste ne nomme n'est pas lue~~ — **fermé par ISO15c** (#1831, Q23 tranchée C par Jonathan le 07/12) : la liste des ressources de l'abonnement filtrée sur le type `Microsoft.Network/localNetworkGateways` (azure-mgmt-resource, Reader, une requête par lecture) nomme les groupes qui en portent une, lus avec ceux des autres listes ; cette liste refusée, en 429 ou sans paquet est dite (lecture partielle, passerelles d'avant gardées, carte ouverte), jamais une adresse rendue bloquable en silence ; le coût passe à G + 3 appels (`tests/unit/test_client_sites_by_type.py`, M2555–M2559) ; reste le délai de la liste d'ARM après la création d'une passerelle, non mesuré (ses groupes déjà connus restent lus par les autres listes) ; **l'abonnement de connectivité d'une landing zone n'est pas lu** (les passerelles, les sites d'un Virtual WAN, les circuits y vivent souvent) : l'adresse d'un équipement déclaré dans un autre abonnement reste bloquable — ce qui le fermerait : ajouter cet abonnement à la watch (MSUB1) ; un site connu par son seul FQDN n'a pas d'adresse lue ; la forme réelle des objets se mesure au banc (tranché A par Jonathan le 07/12 : mesure au banc à faire, une passerelle de réseau local puis un site VPN dans un Virtual WAN sans hub ; ExpressRoute non mesuré) | B : défense en profondeur |
| R-B17 | Nouveau (Codex, H4). Une connexion déjà établie survit à un blocage dit tenu | `blocks.py` (aucun drain) ; `isolation.py:294` | §3 | **Traité par ISO6b** (#1824, décision du 07/12) : coupée seulement si une connexion réussie de l'adresse a été vue (COR1), l'adresse seule, vérifiée comme L7 ; sinon « new connections only » dit sur la carte et le fil (`block_cut.py`, `block_drain.py`, M2520–M2524), avec ce que l'isolement couperait selon le système de la VM (ISO6c, #1925, M8648–M8653 ; la raison d'une vérification abaissée aussi, sans promesse quand le système est inconnu). **Mesuré pour Azure le 08/12** (ISO6, #1535) : neuves refusées, sessions ouvertes intactes > 9 min ; le faux Azure tient les sessions (M5683–M5685). Ouvert : la coupure d'ISO6b au banc, second passage | **H** (mesuré pour Azure, la coupure à prouver, §3) |
| R-B18 | Nouveau (Codex, H3). Dans une entrée fusionnée (la VM et le périmètre), la paire du périmètre n'est relue que par son contenu, jamais par sa préséance | `verify_block.py:222` (le chemin du périmètre seul, lui, la vérifie : `:290`) | Une allow du client posée avant la paire rouvre les voisines ; le verdict reste vrai, la réaffirmation ne voit pas la dérive | **Fermé par ISO12** (#1686) : la paire du périmètre lue entière est jugée par sa préséance, par la même lecture que le périmètre seul (`verify_block.py` `_pair_precedence`, sur la liste où son contenu a été lu : aucun appel de plus), et dite à part du verdict de la VM (`perimeter_bypassed`, les allows nommées ; `perimeter_precedence_unknown` ; `perimeter.py` `_pair_precedence_said`) ; le verdict de la VM reste le sien ; la carte de contournement de la réaffirmation le dit, une fois tant que ça dure, et se ferme quand la paire tient (`reassert_cards._bypassing`) ; rien d'écrit ; la carte lit le blocage de la VM et la paire chacun de son côté : sur un seul NSG de sous-réseau, une même allow avant les deux, elle dit la VM atteinte, nommée, et le périmètre contourné (relecture r1) ; `tests/unit/test_perimeter_precedence.py`, M315–M318, M216–M217. **Puis ISO12c** (#1694, une relecture croisée d'ISO12) : la paire dite comme vont les flux, sur l'entrée fusionnée et sur le périmètre seul (`perimeter.py` `_pair_precedence`, une lecture pour les deux) — une allow qu'un refus du client, avant elle et dans son sens, coupe déjà en entier n'est plus dite la contourner (`_dropped_first`, la preuve d'I3P) ; une allow vers aucune adresse du sous-réseau protégé non plus (celui que note l'entrée, ses plages lues une fois, `_in_subnet`, `_subnet_space`) ; ses plages illisibles, l'allow reste dite, inconnue (`scope_unknown`), jamais tenue ; la priorité du `-out` illisible n'est plus prise de l'entrant : `perimeter_precedence_unknown`, sauf un contournement que l'entrant prouve ; la carte de contournement suit les deux côtés — la VM tenue ou atteinte, le périmètre contourné ou non — par sa forme (`said_shape`, `reassert_cards._shape`) : une seule carte, son texte rafraîchi quand un côté bouge, rien d'écrit vers Azure ; les valeurs du dehors (règle, ports, NSG, VM) y passent par `terminal.one_line` ; le côté du périmètre inconnu (les plages illisibles sur un 429, la priorité du `-out` illisible) se lit comme sous `verified: None` : la carte en attente n'est ni fermée en « tenu », ni amputée du périmètre tant que la VM reste atteinte (relecture r1, `reassert_cards._perimeter_unknown`) ; `tests/unit/test_perimeter_said_true.py`, M253–M257, M342–M343. **Puis ISO12b** (#1830, décision de Jonathan du 07/12, Q16 A « dans la carte existante ») : sous `verified: None` (la VM ne se lit pas), un contournement certain du périmètre (`perimeter_bypassed`) est dit par une phrase de plus sur la carte « unverified » déjà écrite — « The perimeter pair on <NSG> is bypassed: the other VMs of the subnet are reached. » (`reassert_cards._perimeter_said_unverified`, `say_unverified`, `reassert.py` lui passe la vérification) ; jamais sur un « peut-être » (`perimeter_precedence_unknown`, une allow par étiquette) ; la carte en attente gagne ou perd la phrase quand le périmètre vient ou part (`unverified_perimeter`), son erreur gardée ; aucune carte de plus, rien d'écrit ; `tests/unit/test_perimeter_said_true.py` (section 4), M2550–M2552. **Reste** : aucune carte neuve pour `perimeter_precedence_unknown`, et une carte ouverte n'est pas fermée (la clé est dans le verdict, rien ne la dit ; la portée ou la priorité du `-out` non lues non plus) ; une carte « unverified » acquittée reste muette jusqu'à ce que la vérification repasse, même quand le périmètre est contourné depuis (SEC13, comme avant ISO12b) ; un refus plus étroit que tout le trafic de l'attaquant n'écarte pas une allow (côté prudent : elle reste dite) ; les appartenances aux ASG restent approchées et le protocole du blocage n'est pas stocké (TCP et UDP supposés) ; un autre sous-réseau derrière le même NSG n'est pas compté protégé par la paire ; une carte d'avant ISO12c déjà acquittée (sans forme) n'est pas redite quand un côté bouge | M : le périmètre est un geste humain (`--scope subnet`), la VM visée reste bloquée |

### C. Lever, `reset`, les orphelines

| # | Constat | Source | Ce qui casse | État | Sév. |
|---|---|---|---|---|---|
| R-C01 | La carte « intraçable » : état et tags perdus, carte nue | `test_invariants.py` (`_untraceable`, `_untied`) ; `preuves.md` (I8F) | La levée dit `released` et laisse la carte sans son NSG d'origine | Accepté depuis I8F (27/10) ; resserré par INV8 (#1105) | M : double faute (état et tags perdus) |
| R-C02 | La garde « liste partielle » des orphelines ne lit que les NSG attachés aux cartes | `preuves.md` (VNets qui se recouvrent) ; `glorfindel/providers/azure/sweep.py` | Derrière un NSG de sous-réseau, une règle encore voulue peut être prise pour orpheline et retirée | **Fermé par ISO7a** (#1690) : derrière un NSG de sous-réseau, les cartes du sous-réseau lues sur le sous-réseau (une fois chacun) ; une qui manque à la liste des cartes, ou un sous-réseau illisible, et la règle reste, dite (`kept`) ; les cartes d'un groupe identique (`…/virtualMachineScaleSets/…`, un pool de nœuds AKS) hors de la comparaison : la liste des cartes de l'abonnement ne les rend jamais, et Glorfindel n'isole qu'une VM autonome (`response/ids.py`, `_is_backupable_vm`), elles ne portent donc jamais une de nos règles ; sans cela, l'orpheline restait pour toujours et la levée légitime ne partait plus ; tests unitaires seuls (`tests/unit/test_fallback_said.py`, M199, M251) | M : liste partielle, état perdu et VNets recouvrants à la fois |
| R-C03 | La liste des NSG, sous un rôle borné à des groupes, peut omettre un NSG sans erreur (I1S) | `docs/azure.md` ; `preuves.md` ; #231 | `released` ou `unblocked` dits alors qu'une règle reste hors de vue | Ouvert, à mesurer : #231 | M : côté fermé, mais le statut ment |
| R-C04 | Une carte dont le NSG a été remplacé, pas retiré | `docs/azure.md` ; `preuves.md` | La règle laissée sur l'ancien NSG n'est ni cherchée ni dite ; ce NSG remis plus tard coupe la VM | **Fermé par ISO16** (#1712). Le cas tel qu'écrit ne se produisait pas : la levée défait chaque placement par ses noms sur le NSG qu'il nomme, où que soit la carte. Ce qui se produisait : le balayage de la levée, le filet de ce que l'état ne nomme pas (une coupure entre l'écriture d'Azure et celle de l'état, l'autre paire qu'I4B n'a pas pu retirer), ne lisait que les NSG qui gouvernent la carte aujourd'hui ; une paire de la carte restée sur l'ancien NSG sous un nom qu'aucun placement ne tient, `released`, l'état effacé. Maintenant les NSG que nomment les placements par règles de l'état, qui ne gouvernent plus aucune carte de la VM, sont lus par leur identifiant (`away.py`, `_left_quarantine_rules`, `_nsgs_left`) : les règles prouvées de la carte retirées avec les gardes du balayage (`_held_by_turned`, `stuck`), celle d'un autre jamais touchée, une retournée gardée et dite, une liste illisible `release_partial` qui nomme le NSG (en anglais), un 404 rien là ; ce NSG gardé pour la reprise (`nsgs_left`), lu aussi par `verify_release` et le reset ; une carte encore dans notre quarantaine ne le lit pas (il revient avec elle). `reset --from-azure` suivait déjà (I3V). **Reste** : un état sans placement (perdu, ou d'avant les placements) ne nomme aucun ancien NSG, rien n'y est cherché ; la mesure au banc (un vrai remplacement de NSG par un tiers) (`tests/unit/test_release_left_nsg.py`, M366–M370). La forme des clés de la reprise est validée depuis ISO18 (#1719) : `quarantines_left` (carte → [groupe, nom]) et `nsgs_left` (carte → une liste de [groupe, nom]), absentes ou de la forme qu'écrit Glorfindel, se lisent comme avant ; d'une autre forme, que leurs lecteurs laissaient tomber sans rien dire (« vérifié », `released`, la paire restée), l'état est illisible, dit (`unreadable_states`), jamais `released` (`_readable_shape`, M381–M385) ; l'autre VM isolée par le NSG quitté sur son sous-réseau et un blocage de la VM sur ce NSG ne bougent pas à la levée (deux tests, verts avant comme après) | M : une VM vivante coupée en silence, après un geste d'un tiers |
| R-C05 | `reset --from-azure` : ne cherche pas sur la quarantaine qu'il fait quitter ; laisse la paire d'une autre carte ; ne voit pas les anciens noms | `docs/azure.md` ; `preuves.md` ; #392 ; #1466 (INV2) | Il dit `swept` avec une règle laissée et l'état effacé | Ouvert, en partie (relu par ISO21) : les anciens noms (R-C06, #1466). **La paire d'une autre carte, fermée** par INV2 (#1466, PR #1606) : sur un NSG qu'il lit pour une carte, le reset retire aussi les paires des autres cartes de la VM que ce NSG ne gouverne plus (`sweep.py:182`, `_mates_swept` de `release.py:107`), la garde des règles retournées demandée ; `test_invariant_regressions.py::test_inv2_reset_takes_off_a_nics_pair_on_an_nsg_it_read_for_another_nic`, M9711, la machine qui juge le `swept` comme le `released` ; et celle d'une carte encore dans la quarantaine, que la lecture hors de vue d'une autre (I3V) y retirait : fermée par ISO24 (relecture, M430). La quarantaine qu'il fait quitter, pas cherchée (#392) : **fermée par ISO24** (M422–M425 ; la recherche sur tout l'abonnement, comme la levée, tranché A par Jonathan le 07/12) — une carte qu'il lève vers « aucun » cherchée loin d'elle comme une carte nue (D80), sa paire sur la quarantaine quittée retirée une fois sortie, jamais `swept` avec une règle gardée. Reste : les anciens noms d'une autre carte sur un tel NSG (d'avant SEC-H et d'avant L24), que seule l'empreinte de 128 bits fait prendre (`release.py:78`, `_mates_iso_rules`, la limite d'INV1) : **dits par ISO30** (#1741, R-C06), jamais retirés | M : geste manuel, côté fermé |
| R-C06 | INV1 : sur un NSG qui ne gouverne plus la carte, seuls les noms à empreinte de 128 bits sont pris | `docs/azure.md` ; `release.py:78` ; `older_names.py` (`mates_left`) ; #1466 (INV2, fermée) ; #1741 | Les noms d'avant SEC-H et d'avant L24 restent, sans être dits | **Dit par ISO30** (#1741) : à la levée et au `reset --from-azure`, l'ancien nom d'une autre carte de la VM (d'avant SEC-H, d'avant L24) sur un NSG lu pour une carte et qui ne gouverne plus l'autre est dit une fois par geste — le NSG, la règle, la carte qu'il nomme, « not proven to be this VM's » et la commande à la main —, dans le résultat (`older_left`), une fois au journal (pas pour l'aperçu), par la CLI ; une levée qui ne trouve rien d'autre à lever le dit aussi : `verify_release` le rend (`older_left`, sur les NSG qu'il lit déjà, `verified` inchangé, jamais au journal : il suit aussi chaque levée), `release_needed` le dit une fois (journal, « No active isolation » de la CLI, reçu `nothing_to_release` de la file, donc de la console) ; une règle qu'une vue de la même levée retire ou juge (y compris la sortie de quarantaine) n'est jamais dite (relecture r1) ; jamais retiré, le verdict inchangé (`released`, `swept`) ; un nom à empreinte toujours pris (INV1, INV2), jamais dit ; un NSG qui gouverne encore l'autre carte laissé à sa passe ; aucune lecture ni écriture Azure de plus (`tests/unit/test_older_names_mates.py`, M465–M469, M480). La part « faire » (les dire `failed`, comme les anciens noms de la carte elle-même, ce qui rendrait le verdict partiel et garderait l'état) : **tranché A par Jonathan le 07/12**, une note, pas un échec : la levée reste `released`, la règle nommée une fois avec le geste à la main, ce que fait ISO30. Reste aussi : le nom à suffixe de VM d'avant L24 (`glorfindel-iso-<vm>`) et les noms fixes, d'une seule autre carte, sur un tel NSG ; les noms de blocage d'une autre carte ; deux cartes de la VM au même nom court (deux groupes) partagent le nom d'avant L24 : depuis la vue d'une troisième, une telle paire qui vise une autre adresse est dite au nom de celle que ce NSG ne gouverne plus, alors qu'elle peut être celle de l'autre, qu'il gouverne encore — « not proven to be this VM's », rien n'est retiré ; la retrancher la rendrait muette, la passe de l'autre ne disant pas un nom d'avant L24 qui vise ailleurs (`test_namesakes_a_pair_aimed_elsewhere_is_said_once_never_taken`) ; la file et la console ne le disent que par leur reçu, que la page de la console n'affiche pas (`glorfindel.js` ne lit pas `older_left`) (le reste fermé par INV1, #1459, M9040–M9044) | B |
| R-C07 | La levée d'une VM supprimée, sans état | `docs/azure.md` ; `preuves.md` | Une règle nommée pour une de ses cartes reste sans être dite | Ouvert : retirée par la levée (ISO22b), dit dans son résultat ; la CLI le dit une ligne par règle, `left` aussi sur une levée partielle (ISO23b), la file d'actions le rend dans son reçu, brut (ISO23, #1728, R-C17 : une VM prouvée supprimée va à la levée par l'une et l'autre) ; le reset ne le dit pas. Le fait tenait (sans état, `_known_nics` ne nomme aucune carte, `released` sans un mot). ISO22 : la levée lit les NSG de l'abonnement une fois et dit chaque règle `glorfindel-iso-<vm>-<carte>[-b]-<empreinte>` dont l'empreinte prouve une carte de la VM (l'id refait dans son groupe, haché ; un homonyme jamais). **Décision de Jonathan du 07/12** (Q30 B, Q31 A) : ISO22b les **retire** par le chemin d'I7S (la carte lue d'abord, la garde des règles retournées, la suppression), dit `taken_off` ; `left` ne garde que ce qui n'a pu partir (carte sur une VM du même nom ou illisible, « kept by the guard of turned rules », refus d'Azure ; un état illisible : rien retiré avant sa réparation) ; le statut reste `released` (I7 de la machine ; la machine joue la séquence, `deleted_unknown_then_released`, et juge chaque règle à l'empreinte retirée ou dite, aucune d'une autre carte retirée). Mesure au banc à faire (une VM isolée sur un NSG partagé, supprimée, son état perdu, levée). **Reste** : une carte dans un autre groupe que sa VM, un nom coupé à 80 caractères, les noms d'avant SEC-H ; `left` et `taken_off` mis en forme par la console (la file les rend bruts ; la CLI les dit une ligne chacun depuis ISO23b), et dits par le reset, qui ne garde que `failed` et `status` ; le reset et le déblocage d'une VM supprimée sans état ne cherchent pas ces règles (`tests/unit/test_lift_says_kept.py`, `test_gone_rules_taken_off.py`, M415, M416, M2560–M2564, M3829) | B : U1 la retrouve si elle coupe une VM vivante |
| R-C08 | Ce que le déblocage garde n'a pas de carte à lui | `docs/azure.md` (I4B) | Dit dans le résultat et la CLI seulement ; la levée par expiration (BLK1) le disait « failed » et le retentait chaque minute, la liste des NSG de l'abonnement relue | **Fermé par ISO26** (#1735) : le déblocage nomme chaque règle que sa garde garde (`kept`), sur une VM vivante comme sur une VM supprimée (`_gone_vm_rules`) ; la levée par expiration la dit `kept` sur une carte à elle (`internet_block_rule_kept`, une fois par ensemble de règles gardées, la règle, pourquoi, le geste, neutre d'abord : vrai en I4B comme en I5Q ; tranché A par Jonathan le 07/12 : `kept`, une carte à part, niveau `unknown`), le blocage se repose (5 min, doublé, une heure au plus, en mémoire : tranché A par Jonathan le 07/12), l'échéance et le plafond passent sur lui ; la file dit la règle gardée et le geste ; un vrai échec reste « failed ». La zone exposée (`exposed_blocks`, son chemin à elle) **aussi, par ISO27** (#1737) : sa levée gardée exprès dite `kept` sur une carte à elle (`exposed_block_rule_kept`), au repos de même, ses repos à part, la carte d'une levée en échec fermée (`tests/unit/test_exposed_lift_kept.py`, M436–M440). Reste : la CLI (dit dans son résultat) ; le repos en mémoire (`tests/unit/test_internet_lift_kept.py`, M431–M435) | B |
| R-C09 | Les orphelines après un magasin d'escalades vidé | `preuves.md` | `orphan_alerts.json` les tient pour dites : jamais redites | **Fermé par ISO29** (#1740) : au balayage, une orpheline dite, toujours là, dont la carte n'est plus du tout dans le magasin (ni en attente, ni résolue : le magasin vidé ou supprimé) est redite une fois — une carte neuve, du même type et du même niveau, les mêmes mots et « the escalation store no longer holds its card » ; la carte neuve la tient pour dite. La carte se reconnaît par l'identifiant qu'`orphan_alerts.json` garde pour la règle, jamais par son texte ; un identifiant qui ne se lit pas compte présent. Une carte résolue par un humain ou encore en attente n'est jamais redite ni doublée ; une orpheline partie ne fait rien de plus ; aucune lecture ni écriture neuve à Azure (`tests/unit/test_orphan_said_again.py`, M446–M449, M464). **ISO31** (#1745) : la passe qui la saute, une écriture en cours sur la VM coupée (`busy`), la garde à redire — la suivante la redit et nomme encore la VM partie sans preuve ; une carte que la watch retire elle-même ne dit jamais « Said again » (`tests/unit/test_orphan_busy_pass.py`, M470, M471). **ISO32** (#1746) : une règle dont la carte, encore au magasin, est à remplacer (U1O, I5Q), sautée occupée, garde l'état qu'elle avait au début de la passe — la carte reste en attente tant qu'aucune carte de la passe ne prend sa place, ce qu'elle disait couper est gardé, la passe suivante la remplace et nomme encore la VM partie sans preuve, une fois ; une carte déjà fermée par une autre écriture de la passe ne la tient pas : redite à la suivante ; aucune écriture de plus à Azure (`tests/unit/test_orphan_replaced_busy.py`, M475–M479). Reste : un magasin qui ne se lit pas en entier (une ligne qui n'est pas une carte, une lecture refusée) ne vaut jamais « vidé » — rien n'est redit tant qu'il reste, dit au journal une fois ; un redémarrage de la watch le redit au journal ; une ligne abîmée qui tenait la carte garde la VM muette jusqu'à sa réparation | M : en `human_only`, une VM coupée qui reste muette |
| R-C10 | La transition SEC-H : une isolation d'avant, état perdu, se retire à la main ; deux homonymes dont l'empreinte se rencontre retiennent la levée l'un de l'autre | modèle de menace | Une levée retenue, dite | Accepté (Jonathan, 19/11) | B : jamais une règle d'homonyme retirée |
| R-C11 | Le tag de notre groupe de quarantaine l'emporte sur « aucun » (I8S) | modèle de menace ; #245 | À la levée, une carte peut recevoir un NSG de plus, jamais un de moins | Accepté (#245, SEC-H) | B |
| R-C12 | L'ancienne paire à noms fixes sur un NSG qui ne gouverne rien | `docs/azure.md` ; `preuves.md` | Dite, jamais retirée seule | Fermé côté « dire » par ORPH2 (#1113, décision du 23/11) | B |
| R-C13 | Le NSG d'origine supprimé | `docs/azure.md` (ISU, #264) | La levée échoue et le dit | Voulu ; l'erreur d'Azure à mesurer | B |
| R-C14 | Nouveau. Un retrait d'orpheline par la watch elle-même s'escalade comme une écriture d'un autre | `sweep.py:451` ; `providers/azure/activity.py:244` | Une carte critique de trop par retrait | **Fermé par ISO20** (#1720) : le retrait est noté parmi les écritures du processus avant l'appel à Azure (`sweep.py:496`, `providers/azure/own_removal.py`), et sa ligne n'est écartée que sous l'identité de Glorfindel, pour la suppression d'une règle de sécurité seule, sur la règle exacte notée, dans la fenêtre du retrait (5 min avant la note, 30 min après), dans les 2 h de la mémoire de l'exclusion (`providers/azure/activity.py:263`, `is_own_removal`) ; une autre règle du même NSG, une écriture de cette règle, une ligne hors fenêtre ou sans heure, une note illisible, un autre appelant : la carte reste ; aucune écriture de plus à Azure (`tests/unit/test_own_writes_sweep.py`, M395–M398). Reste : le resserrement d'une orpheline (U1G, une écriture) n'est pas noté et s'escalade, de même la suppression par un `reset` d'une règle que la watch n'a pas notée ; à l'inverse, dans la fenêtre, toute suppression de la règle notée sous l'identité de Glorfindel est écartée, quel que soit le processus (un `reset`, la console) ou qui tient l'identifiant, même après un appel qui a échoué (la note précède l'appel) : une ligne ne dit pas quel processus l'a faite, et son effet est le retrait que la watch voulait, sur une règle qu'elle venait de juger retirable — la même propriété qu'OWN2 ; un redémarrage oublie, comme OWN2 ; la fenêtre de 5 min avant et 30 min après est gardée, tranché A par Jonathan le 07/12 : la forme réelle des lignes, mesure au banc à faire, puis resserrer si elle le permet | B : côté prudent |
| R-C15 | La carte d'une levée qui garde un refus total d'une ancienne version | #390 (relecture de D79) | Elle ne dit pas que ce refus coupe, sur tous les ports, la VM qui tient l'adresse | **Fermé par ISO22** (#1725, #390) : la raison de la garde (`_turned_guard`, pour un refus sur toute adresse, `_cuts_all`) dit en plus, en anglais, que le refus reste, qu'il refuse l'adresse sur tous les ports de son sens (ou ceux qu'il nomme, jamais « every port » pour un refus resserré) tant qu'aucune règle avant lui n'autorise, la VM qui la tient aujourd'hui, lue à la liste des cartes que la garde fait déjà (ou qu'elle n'a pu être lue), qu'il vaut pour toutes les cartes que gouverne son NSG, et le geste qui le retire ; sur la carte (`release_failed`), le résultat et la CLI ; rien d'écrit de plus (`kept_cut.py` ; `tests/unit/test_lift_says_kept.py`, M412–M414) | M : une VM coupée, mais une carte existe |
| R-C16 | Nouveau (Codex, M2). La remise du NSG d'origine sur une carte nue passe `expect=None` | `providers/azure/release.py:250` ; `network.py:238` | Une autre écriture intercalée entre la lecture « carte nue » et la remise est écrasée, et la relecture confirme la valeur de Glorfindel | **Fermé par ISO13** (#1706), côté écrasement : la remise ne s'écrit que sur une carte encore nue (`_put_back_bare`, `expect=BARE_NIC`), à la levée par l'état, au balayage sans état et au `reset --from-azure` ; un NSG qui n'est pas le nôtre posé depuis est gardé et l'origine oubliée, comme quand la levée le trouve à sa première lecture (le reset le dit, « kept ») ; notre NSG de quarantaine revenu, ou la carte de nouveau illisible : rien d'écrit, dit dans `failed`, le placement gardé ; aucune écriture de plus. **Reste** : la fenêtre entre la relecture de `_set_nic_nsg` et le PUT de la carte (le SDK n'a pas d'If-Match sur une carte), dite dans sa docstring ; la machine à invariants n'atteint pas l'écriture intercalée (l'autre hôte n'écrit qu'après une écriture de Glorfindel) (`tests/unit/test_release_bare_nic.py`, M347–M349) | M : une carte déjà détachée de la quarantaine et une écriture concurrente |
| R-C17 | Nouveau (ISO22). Le geste que donne la carte d'une VM supprimée échoue | `gestures.py:27` (`release_needed`) ; `providers/azure/verify.py:305` | La carte `vm_gone` dit « La lever : `glorfindel release <rg>/<vm> --yes` » ; la question préalable (« y a-t-il quelque chose à lever ? ») lit les cartes de la VM, qui répond 404 : la CLI sort en 1 sur un `ResourceNotFoundError`, la file répond `failed`, avant `release_isolation`, le seul qui sait lever une VM supprimée ; la carte reste, son geste en échec | **Fermé par ISO23** (#1728) : une VM prouvée supprimée (son propre GET, 404 : `vm_gone`) va à la levée, par la CLI et par la file ; un 403, un 429, un 404 d'une carte d'une VM présente, une VM recréée sous son nom prennent le chemin d'avant ; la porte (LEV5) inchangée, un état illisible gardé (I3U) ; la vérification de la file dit « the VM no longer exists », la carte `verification_failed` reste (tranché A par Jonathan le 07/12 : garder la carte, une levée non vérifiée n'est jamais muette) ; ce que la levée laisse : R-C07 (ISO22). `unblock` ne la demandait pas : il levait déjà. `tests/unit/test_gone_vm_release.py`, M417–M421. **ISO23b** (#1833, Q33 B du 07/12) : cette levée n'ouvre plus de probation (« VM deleted: no probation », le reçu, la carte et la CLI ; le reset de même), une VM recréée sous le même id n'en hérite pas ; tout ce qui n'est pas la preuve garde la probation (`tests/unit/test_gone_vm_no_probation.py`, M2565–M2569) | B : côté fermé, une carte qui reste et un geste qui échoue |
| R-C18 | Un identifiant de carte d'une autre forme, une carte sans identifiant | `preuves.md` | `orphan_alerts.json` qui tient, pour une règle, un identifiant de carte qui n'est pas une chaîne (une liste, un objet : une édition à la main, une autre version), faisait tomber tout le balayage des orphelines, chaque minute (`orphans: pass failed`) : aucune autre orpheline dite ni retirée. Une carte sans identifiant dans le magasin d'escalades : résolue, elle faisait tomber la passe ; en attente, le balayage la fermait à tort | **Fermé par ISO31** (#1745) : l'identifiant d'une autre forme compte présent, comme un identifiant illisible (ISO29) — aucune carte neuve, même le magasin vidé ; la valeur reste telle quelle dans le fichier, le journal le dit une fois ; une carte sans identifiant n'est la carte d'aucune règle ; la passe continue pour les autres orphelines (`tests/unit/test_orphan_busy_pass.py`, M472–M474). Reste : le journal le redit après un redémarrage de la watch ; la règle tenue reste muette jusqu'à la réparation du fichier, comme un identifiant illisible | M : un balayage arrêté, chaque VM coupée par une orpheline nouvelle reste muette |

### D. La vérification et la réaffirmation

| # | Constat | Source | Ce qui casse | État | Sév. |
|---|---|---|---|---|---|
| R-D01 | Le chemin sans état de `verify_block_ip` : le repli sur la première paire trouvée | `verify_block.py:345` ; #390 (point 3) | Sans état ni placements, une paire retouchée (un refus réduit à un autre port) peut être dite vérifiée | **Fermé par ISO5** (#1534, PR #1548, la relecture croisée de Codex) : seule une paire prouvée par son contenu compte, sa préséance lue sur la même liste ; illisible, `None` ; `tests/unit/test_strict_denies_review.py`, M9360–M9362 (les points 1, 2 et 4 de #390 restent : R-D02) | M : double faute (état perdu et règle retouchée par un tiers), comme R-C01 |
| R-D02 | #390, points 1, 2 et 4 : une carte de contournement de trop pendant une passe, un oracle aveugle aux cartes fausses, un refus du client ignoré | #390 | Des cartes fausses du côté prudent | Ouvert : #390 | B |
| R-D03 | L'oracle d'une isolation ne lit que les sondes (TCP sur des ports fixes, DNS en UDP) (E10, I3Xc) | `reaffirmation.md` ; `preuves.md` | Un défaut sur une autre voie ne serait pas vu par I1 ni I3 | Ouvert, sans issue | B : un trou de la preuve, aucun défaut connu |
| R-D04 | L1G : la réaffirmation compare à la référence resserrée | `preuves.md` | Une règle revenue sous une carte en attente, acquittée, puis d'autres parties : silence | Accepté (relecture Opus 5.5 de L1G : une double faute, pas une régression) | M : un blocage défait qui n'est plus dit |
| R-D05 | Un échec de nuit jamais reproduit : « the block … vanished; the reassertion neither put it back nor said so » | `preuves.md` | Peut-être un blocage disparu, tu | Ouvert : aucune graine ne le retrouve | M : non reproduit |
| R-D06 | Une isolation dite ne se redit pas quand elle empire (E6) | `reaffirmation.md` | La carte n'est pas mise à jour | Accepté (Jonathan, 21/11, pas de RSM4) | B : la carte dit déjà moins isolé |
| R-D07 | Sept situations sans invariant (`unverified`, passes sautées, levée ou déblocage périmés, configuration illisible, `rule_left`, quarantaine détachée sans état, passe sous faute) (E9) | `reaffirmation.md` | Rien ne les juge dans la machine | Accepté ; tests unitaires pour cinq | B |
| R-D08 | La promesse de la carte d'une paire reportée n'a pas d'oracle | `reaffirmation.md` (§6) | Rien ne juge ce qu'elle promet | Ouvert, sans issue | B |
| R-D09 | Les limites de RSM3b (une carte primaire déplacée lue `replaced` ; `moved` prouvé par des tests unitaires seuls) | `docs/azure.md` | Côté prudent : rien n'est écrit | Accepté (relecture du 30/11) | B |
| R-D10 | Une isolation en échec de vérification n'appelle aucune suite (pas de recommandation de restore) | `docs/glorfindel.md` | L'échec est dit, la suite manque | Ouvert, « à décider » (touche le graphe et le prompt) | M : dit |
| R-D11 | Une écriture sous l'identité de Glorfindel, d'une règle qu'un état nomme, est écartée du journal d'activité ; un `CorrelationId` repris décide aussi | `docs/glorfindel.md` (« Limite ») ; modèle de menace | Un secret de Glorfindel volé défait une isolation sans carte du journal d'activité | Accepté de nouveau, relu par ISO5 (#1534) : l'acceptation reposait sur la vérification par le contenu, puis la réaffirmation ; leurs deux trous (R-D17, R-D18) sont fermés — une isolation ou un blocage défait sous cette identité, par une règle retirée, tournée, réduite à des ports source ou à un groupe, est dit et remis | M : il faut d'abord un secret de Glorfindel ; le filet du contenu tient, y compris sur ces deux dimensions |
| R-D12 | Les limites d'OWN2 : un redémarrage oublie ce qui est à Glorfindel ; une pose puis une levée par un autre processus entre deux relevés ; la borne de 1 024 écritures | `docs/glorfindel.md` ; `changes/OWN2.md` (archivé au CHANGELOG) | Des cartes critiques de trop | Accepté (« une carte de plus, jamais une de moins ») | B |
| R-D13 | Un état sans abonnement lisible donne une clé `groupe/NSG/règle` | `docs/glorfindel.md` | La même règle d'un autre abonnement est prise pour la sienne | Accepté, dit | B |
| R-D14 | Le faux Azure partage les approximations du code (étiquettes de service, `VirtualNetwork`, adresses uniques entre VNets) et ses hypothèses non mesurées (I1S, `InvalidResourceReference`, refus sous Windows) | `fake_azure.py:1130`, `:1154` ; `preuves.md` | La machine ne peut pas voir R-B01, R-A07, R-A08 | Ouvert ; avec ISO4 et ISO7 (les ports source et les groupes de nos refus : portés depuis ISO5, un groupe évalué par ses ip-configs, une hypothèse d'Azure). ISO7a : le faux Azure porte des ip-configs sur plusieurs sous-réseaux, chacune lue derrière le NSG de son sous-réseau, `enable_ip_forwarding`, deux VNets à la même adresse derrière un NSG partagé, les ip-configs d'un sous-réseau ; `VirtualNetwork` hors RFC 1918 (ISO4b) ; la machine à invariants ne les tire pas encore | M : c'est ce qui a laissé passer R-B01 |
| R-D15 | Les exemptions qui lisent le code (A0) : `_went_in_bare` (INV8), `_held` des orphelines ; le filtre « inconnu » d'`_open_said` inerte ; MUT15 (les anciens noms tirés du code) ; M1645 | `preuves.md` ; `test_invariants.py` | Un défaut qui efface ces marques gagnerait l'exemption | Accepté par les relectures | B |
| R-D16 | AWS : 16 hypothèses non mesurées ; l'adaptateur dit `released` sur un état illisible (I3U) | `preuves.md` | Un faux `released` côté AWS | Ouvert (MC2) | B : AWS n'est pas servi |
| R-D17 | Nouveau (Codex, H1). Les ports source d'un refus de Glorfindel ne sont jamais lus | `_deny_isolates`, `_rule_signature`, `_deny_blocks` (`nsg.py:352`, `:369`, `:391`) | §3 | **Fermé par ISO5** (#1534, PR #1548) : `tests/unit/test_strict_denies.py`, `test_strict_denies_review.py`, l'invariant `a_deny_narrowed_at_its_source`, M9281–M9283, M9360–M9363, M9366–M9368 | **H** (§3) |
| R-D18 | Nouveau (Codex, H2). Un ASG, ou l'absence de préfixe, pris pour la preuve d'un refus | `_side_covers`, `_side_is_any` (`nsg_addresses.py:54`, `:235`) ; `fake_azure.py:1162` | §3 | **Fermé par ISO5** (#1534, PR #1548) : `tests/unit/test_strict_denies.py`, `test_strict_denies_review.py`, l'invariant `a_deny_made_a_group`, M9284–M9290, M9364, M9365, M9369 | **H** (§3) |
| R-D19 | Nouveau (Codex, B1). OWN2 prend la liste des cibles avant l'attente d'une requête | `providers/azure/activity.py:394` ; `providers/azure/monitor.py:52` | Une pose et une levée du même processus pendant l'attente laissent une ligne légitime dans les résultats | **Fermé par ISO20** (#1720) : `poll_alert` (`providers/azure/activity.py:478`) lit ce que le processus a écrit à chaque ligne de son identité qu'il juge, plus une seule fois avant l'attente ; les trois conditions d'OWN2 restent exigées (un autre appelant, une autre opération, une note hors de la mémoire de 2 h : détectés). `run_query` lisait déjà après sa requête (`tests/unit/test_own_writes_sweep.py`, M399) | B : une carte de trop, côté prudent |
| R-D20 | Nouveau (la machine, graine 888876539, #1751). La repose d'une isolation dont la quarantaine fut refusée (une Azure Policy) réécrit les refus du NSG de quarantaine de la région avant de retenter l'attache, refusée de nouveau | `providers/azure/isolation.py:88` ; `providers/azure/quarantine_refusal.py:30` (ISO36 : déplacée de `quarantine.py:63`) | Deux règles écrites pour personne : la VM n'est jamais dans ce NSG, son état ne les nomme pas ; à côté d'une VM supprimée qui y était, E8 les lit écrites pour elle | **Fermé par ISO34** (#1751) : la repose garde les règles de l'isolation, telles que placées (`refused_here`), et le refus reste dit ; le NSG de quarantaine n'est ni lu ni réécrit pour une VM qu'il ne tient pas. Une isolation qu'une levée commencée ou laissée, ou une coupure, tient (jamais reposée) retente la quarantaine quand elle est isolée de nouveau ; une politique levée entre deux reposes n'est retentée qu'à un isolement après la levée, l'état effacé, jamais par une repose ni par une isolation debout redemandée (voulu). `tests/unit/test_invariant_regressions.py` (la séquence figée), `tests/unit/test_glorfindel.py`, M484–M488. Le refus relu, jamais retenté, n'est plus daté comme un essai d'aujourd'hui (ISO36, #1758) : la réserve de préparation garde la date du dernier essai et dit la quarantaine non retentée par la dernière isolation, la réponse de la mise en place et la carte de la repose la disent non retentée tant que l'isolation tient ; un vrai essai refusé de nouveau, après la levée ou après un refus relu, est daté de nouveau. `tests/unit/test_glorfindel.py`, `test_readiness.py`, `test_reassert.py`, M489–M493, M496 | B : rien d'ouvert ni de tu, une écriture inutile |

### E. La levée après un restore

| # | Constat | Source | Ce qui casse | État | Sév. |
|---|---|---|---|---|---|
| R-E01 | La levée après le restore d'un incident réel part seule, sans probation ni porte | `recovery_watch.py:514` ; `release_precondition.py` ; `response/lift.py` ; `levee-probation.md` ; #690 | §3 | **Fermé par LEV3 (PR #1547) et LEV4 (PR #1583)**, relu par ISO21, fermé sur le code tranché A par Jonathan le 07/12 : une porte qui n'est pas lue fermée retient la levée avec une carte (`lift.py:173-175`), sinon la levée part en probation, sa règle des ports posée avant (`release_precondition.py:268-279`) ; LV1, LV3 (`test_invariants_lift.py`), LV2, LV4–LV9 (`test_invariants_probation.py`) ; M5946–M5960, M9291–M9305, M9316–M9335, M5961–M5980, M9396–M9397, M9588–M9601. Reste (§3) : le banc (LEV7) et LEV8, #690 ouverte ; aucune règle de probation livrée ; la porte non relue pendant la probation | **H** (§3) |
| R-E02 | Nouveau. Le début de l'incident recule à chaque isolement | `isolation.py:199`, `:387` ; `restore_plan.py:188` ; `recovery_watch.py:337` | §3 | **Fermé par ISO3** (#1532, PR #1569) : `tests/unit/test_incident_start.py`, `test_incident_bound.py`, M9520–M9556 ; limites connues au §3 | **H** (§3) |
| R-E03 | Nouveau. `recovery_complete` n'est lié à aucune isolation précise | `recovery_watch.py:194` ; `glorfindel/cli.py:257` | Un signal ancien rejoué, ou une isolation neuve entre l'émission et le traitement, fait lever l'isolation d'un autre incident | **Fermé par ISO8** (#1681). Déjà tenu avant lui (LEV3) : un signal sans verdict noté par la watch, le verdict d'une autre VM, une isolation changée depuis le verdict (`isolated_at` comparé à la décision et au geste). ISO8 ajoute, à la décision et au geste sous `_vm_lock` (`release_precondition.recheck`) : un job commencé avant l'isolation en cours refusé ; le `recovery_complete` marqué consommé sous le verrou avant toute écriture (`recovery_watch.consume`), un rejeu refusé (« this recovery_complete was already acted on ») — y compris après une levée partielle (une règle non retirée) : retenu au geste, la watch rejuge le job et en émet un neuf ; retenu à la décision, la VM reste isolée et attend un humain, sur la carte. Le refus ne lève rien, est dit au journal et sur une carte, n'en retire aucune : `tests/unit/test_recovery_lift_tie.py`, M302–M304. **ISO8b** (#1702, décisions de Jonathan du 05/12) : un registre des verdicts qui ne se lit pas (son verrou pris au-delà de 30 s, son `.lock` ou son fichier illisible) n'est jamais « aucun verdict » : à la décision comme au geste, la carte et le journal disent « the recoveries' record cannot be read (…): lift held » (sa marque « acted on » illisible aussi, ISO8b r1), et la watch rejuge le job à sa passe suivante (un rejugement qui ne s'écrit pas est retenté à chaque passe, dans le processus seul : la watch redémarrée le perd, la levée attend un humain ; la décision rejuge même en `dry_run`) ; rien ne se lève sans la preuve. Une émission sautée parce que le verrou de la VM est pris laisse une ligne au rapport de la passe. Un `recovery_complete` que la watch garantit et qu'elle retient elle-même (cas 1, la neutralisation non prouvée) porte sur sa carte la raison du verdict, en anglais. La levée faite ne ferme que les retenues auxquelles elle répond (ISO8b r1) : la carte d'un autre `recovery_complete` de la même isolation, émis par la watch dans ce processus, retenu pour un rejeu, un registre illisible ou le cas 1, où rien d'autre ne s'est replié, « Lifted by <signal> » ; jamais la carte d'un signal que Glorfindel n'a pas émis (un indice) ni d'une autre retenue ; leur trace reste au journal et dans l'historique de la carte. Limite : la garantie d'un signal ne vit que dans le processus (après un redémarrage, un humain ferme les cartes d'avant) et la levée reconnaît ses retenues au texte de la carte (`tests/unit/test_recovery_lift_tie.py`, M335–M337, M341, M548, M551–M553). **ISO8c** (#1767, relecture d'ISO8b) : le rejugement lit le registre strictement — illisible, la demande est gardée et retentée à chaque passe, jamais « rien à rejuger » ; le cas 1 dont le registre ne se lit pas à la décision prend le chemin de Q17 ; au geste, la dernière lecture avant la marque est stricte (la raison de Q17, jamais « no recovery noted »), et le verrou du registre pris au-delà de son attente ou son `.lock` illisible au moment de la marque donnent la même raison, sa carte le rejugement, et la levée qui suit la ferme (ISO8c r1 ; seule l'écriture qui échoue dit « cannot be marked acted on ») ; un champ `consumed` présent mais qui n'est pas un objet de textes rend le registre illisible (levée retenue, rejugement gardé sans boucle) ; la levée reconnaît ses retenues à la tête de la raison que le code écrit, jamais à une marque d'un champ interpolé. Limites : une carte peut se replier entre la sélection et la fermeture (P7) ; sur un repli, elle garde sa première raison, celle de Q17 est au journal (P8) ; un `consumed` mal formé retient toute levée jusqu'à la réparation du fichier par un humain (`tests/unit/test_recovery_rejudge.py`, `tests/unit/test_locks.py`, M554–M556, M529) | M : un rejeu humain ou une course étroite (`_emit` relit l'état sous verrou) ; Codex le classe haut (H8), la relecture Opus le garde moyen |
| R-E04 | L'origine de l'`operationId` d'un refus de la plateforme n'est pas mesurée | modèle de menace (REC1b) | Si trois conditions se rencontrent, la neutralisation est lue vraie à tort | Ouvert, à mesurer | M (haute si l'hypothèse tombe) |
| R-E05 | Ce que la porte ne voit pas : un vecteur dans l'invité, l'identité de la VM, les connexions d'Entra, Bastion | `levee-probation.md` | Une levée avec un accès encore présent | Accepté (Jonathan, 10/11) ; seule la probation le couvre, codée depuis LEV4 (PR #1583 : la réisolation par le code au premier signal dans l'invité, `probation_decision.py`), sans règle de probation livrée encore (§3, R-E01) | M |
| R-E06 | La frontière de REC1 tient autant que les identités qui restaurent | modèle de menace | Une identité qui restaure, volée, fait lever | Accepté | B |
| R-E07 | Les faits de la porte (`door/`) sont écrits par tout écrivain de `~/.glorfindel` | modèle de menace (LEV2) | Ils ne trompent que la lecture humaine de la carte | Accepté (information seule) | B |
| R-E08 | Une fin de liste mal formée prise pour la fin d'une lecture paginée du journal d'activité | `providers/azure/recovery.py:396` ; #1501 (PGN1) | REC1 pourrait manquer une Run Command | Fermé par PGN1 (#1508, 02/12) : toute autre fin qu'absente, nulle ou vide lève (`eregion_core/next_link.py`) | B : ARM est de confiance |
| R-E09 | Le rôle de restore attribué au groupe entier | #851 (SEC-J) | Une écriture sur toute VM et tout disque du groupe | Ouvert, planifié : #851 | B |
| R-E10 | Nouveau (Codex, M1). La neutralisation vaut pour toute Run Command réussie de l'identité qui restaure | `recovery_watch.py:173` ; `providers/azure/recovery.py:347` | Une commande de diagnostic de cette identité tient lieu de neutralisation, et un appel ultérieur de la même identité ne la défait pas | **Fermé par ISO8** (#1681) pour ce que le journal d'activité rattache, sans lecture ni droit de plus : la commande ne compte que suivie, dans les 300 s et avant le job, de la désallocation de la VM par la même identité (ce que fait `glorfindel restore` : la commande inoffensive, puis la désallocation, puis le coffre ; 3 s d'écart au banc du 09/11), lue dans la même lecture du journal ; toute Run Command après elle, de cette identité aussi, quel que soit son statut hors refus de la plateforme (REC1b), est rejugée. **ISO8b** (#1702, B1a, B1b, B2 de la relecture d'ISO8) : la désallocation qui rattache est une opération de désallocation entière, lue par son `operationId` (sans identifiant, elle ne rattache rien), de l'identité qui a neutralisé et d'elle seule (ARM n'écrit qu'un demandeur par opération : une opération qui nomme aussi un autre appelant ne rattache rien — une autre opération de l'identité le peut —, et sans elle la levée attend un humain, ISO8b r1) : un `Succeeded` (un `Accepted` ou un `Started` seul n'est pas une désallocation faite), aucun `Failed` parmi ses événements (lu sans tenir compte de la casse), son premier événement au plus tôt à l'instant de la neutralisation, chacun avant le job, et un événement de l'identité elle-même dans les 300 s qui suivent la neutralisation (`DEALLOCATE_AFTER_S` ; l'événement d'un autre, ou sans appelant, n'ouvre pas la fenêtre) ; un statut non mesuré au banc (écrit autrement que `Started`, `Accepted`, `Succeeded`, `Failed`, avec la majuscule) : cette opération ne rattache rien — une autre opération de l'identité le peut —, et sans elle la levée attend un humain jusqu'à la mesure (ISO8b, décision de Jonathan du 05/12) ; jamais une levée sur une preuve plus faible qu'avant. **ISO8c** (#1767, B2, P9) : l'adaptateur garde les événements de désallocation sans date lisible (`at` vide, ils ne rattachent rien) et porte le demandeur brut de chaque événement (`caller`, replié), qui ne sert qu'à délier : un événement sans identifiant SEC-H de l'identité mais qui nomme un demandeur (un UPN) est un autre appelant, l'opération ne rattache rien ; l'événement de l'identité ne compte jamais comme un autre par son demandeur ; la preuve reste SEC-H. Les champs du journal interpolés dans une raison sont montrés, jamais obéis (`tests/unit/test_recovery_rejudge.py`, M557). **LEV3c** (#1884, le journal de deux restaurations du banc relu le 08/12, Q19) : une opération asynchrone écrit son `Started` et son `Accepted` sous un `operationId` A, son `Succeeded` sous un `operationId` B qui lui est propre, dont le `correlationId` est A. La lecture demande le `correlationId` ; la désallocation qui a un `Succeeded` se lit avec les événements de son `correlationId`, chacun tenu aux conditions ci-dessus (un `Started` sous A commencé avant la neutralisation, ou d'un autre appelant, ne rattache rien), le `Succeeded` et l'événement de l'identité dans les 300 s lus sur ses seuls événements : une condition de plus, jamais une de moins (`test_recovery_lift_tie.py`, M5695) ; le `Started` et l'`Accepted` ainsi lus ne sont plus relus seuls à côté, la carte ne dit plus « has no Succeeded » d'une opération qui en a un sous B (relecture 1). La porte de la levée (§4.2 de `levee-probation.md`) excuse de même la neutralisation entière, du principal qui l'a faite et de lui seul : sous l'`operationId` de son `Succeeded`, ce `Succeeded` seul ; sous celui que son `correlationId` nomme, son `Started` et son `Accepted` seuls, entre l'isolement et ce `Succeeded` (un `Failed`, ou un geste hors de cette fenêtre, reste un geste), les identifiants lus sans tenir compte de la casse (M5693, M5694, M5696, M5697). **Limite assumée**, tranché A par Jonathan le 07/12 (R-E10 fermé, la limite écrite ici et au modèle de menace, rien de plus à coder) : le rattachement est la séquence, pas un identifiant d'opération — le journal ne donne ni le corps de la commande ni un identifiant commun avec le job du coffre ; une commande de l'identité qui restaure suivie de sa propre désallocation, puis d'un restore, ne se distingue pas de la neutralisation (il faut cette identité, elle restaure déjà). La forme des événements de désallocation vient du journal du banc du 09/11 ; **la remesurer au prochain banc est un geste de Jonathan** (l'`operationId`, les statuts et leur casse, l'écart au `Succeeded`, et que chaque événement de l'identité porte son `oid` : sinon un restore lancé par un utilisateur dont l'événement porte son UPN dans `caller` sans claim `oid` compte comme un autre appelant, la levée retenue — le sens sûr, plus disruptif qu'avant ISO8c dans ce cas ; et, depuis LEV3c, non mesuré : l'ordre entre le `Started` de la désallocation et le `Succeeded` de la commande de neutralisation — les « 3 s d'écart » du 09/11 ne disent pas quels événements ont été comparés ; s'il est inversé, chaque levée est retenue, raison « begins before the command's success », le sens sûr, que LEV4 et LEV7 montreraient au banc du 12/12 ; de même l'ordre, dans l'opération de la commande, de son `Started` et de son `Accepted` face à son `Succeeded` : datés après lui, la porte n'excuse plus la neutralisation, se dit « open », et la levée est retenue). `tests/unit/test_recovery_lift_tie.py`, `test_recovery_watch.py`, M305–M306, M338–M340, M549–M550 | M : il faut que l'identité qui restaure serve aussi à autre chose |
| R-E11 | Nouveau (Codex, M3). Une règle remaniée sur un NSG partagé est jugée sur son seul nouveau contenu dans les faits de la porte | `providers/azure/door.py:317` ; `door_rules.py:67` | Le retrait d'une couverture qui touchait la VM sort des faits ; une suppression se juge sur un instantané d'isolement qui a pu vieillir | **Fermé par ISO14** (#1707) : sur un NSG partagé, une écriture de règle se juge aussi sur ce que la règle couvrait avant elle, une suppression sur son dernier contenu connu avant elle, jamais sur un instantané vieilli (`door_rules.rule_before`) : le dernier contenu connu avant le geste l'emporte : la dernière opération antérieure de la règle dans la fenêtre déjà lue (`rule_ops`), ou la liste notée à l'isolement, sûre seulement lue dans la fenêtre et avant le geste (`@listed_at`, 120 s de marge), plus récente qu'une opération plus ancienne qu'elle : une liste qui dit « couvrait » ou illisible l'emporte sur elle, une liste qui dit « ne couvrait pas » ne retire aucun geste (dans la marge, le plus prudent des deux) ; une entrée d'une autre forme dans une liste sûre est illisible ; rien de sûr, c'est inconnu, et ça compte ; la carte le dit (« covered the VM before it was rewritten », échappé) ; aucune lecture ni écriture Azure de plus (`tests/unit/test_door_rewritten_rule.py`, M351–M354, M363–M365). **Reste** : un état d'isolement d'avant ISO14 (sans `@listed_at`) rend l'avant inconnu, compté ; un corps de requête n'est jamais pris pour l'ancien contenu (à mesurer au banc) ; le coût sur un cas courant (un pipeline qui réécrit chaque jour une règle d'un NSG partagé, visant ailleurs) : **tranché A par Jonathan le 07/12**, l'inconnu compte (ce qui est codé ; le pipeline se déclare dans `lift.expected_callers`), et son ampleur dépend d'une mesure du banc : si le journal porte le corps de requête de chaque écriture (`docs/banc-lev2.md`, geste 11, pas mesuré), seule sa première écriture de la fenêtre avant l'isolement compte ; sans corps, chaque écriture du pipeline compte, aussi après l'isolement ; la levée retenue dans les deux cas, sauf `lift.expected_callers` | M : les faits de la porte comptent depuis LEV3 : un geste de plus retient la levée (`lift_door_open`) |

### F. La coupure des sessions, l'identité de Glorfindel, l'état local

| # | Constat | Source | Ce qui casse | État | Sév. |
|---|---|---|---|---|---|
| R-F01 | Un redémarrage perd le suivi de la coupure ; une clôture due se perd si la VM est levée avant | `docs/glorfindel.md` | « Jamais aboutie » à tort | Accepté | B : le journal d'activité garde l'issue |
| R-F02 | La fenêtre de SID1 (420 s) suppose la première ligne présente | `docs/glorfindel.md` | Une carte critique `outside_drain` à tort | Accepté, dit | B |
| R-F03 | Une notice forgée peut taire ou doubler une clôture | `docs/glorfindel.md` | Une clôture tue ou dite deux fois | Fermé pour la console et le bot (FS1i, #1770 : `~/.glorfindel` en lecture seule chez eux) ; reste un écrivain de `~/.glorfindel` (la watch, l'exécuteur de restore, la CLI de l'hôte) | B |
| R-F04 | Les coupures de Glorfindel reconnues comme siennes (AL3) | #867 | Code fusionné (#870), la preuve au banc reste | Ouvert : #867 | B |
| R-F05 | SID1 rattache par l'état local qu'écrivent la watch, la console et le bot ; il dit après coup | modèle de menace | Un conteneur pris lance une commande sur une VM du banc, vu en retard | Accepté (02/11) | M |
| R-F06 | Deux hôtes (le poste et Imladris (anciennement H0)) : le verrou est par hôte | modèle de menace ; `preuves.md` | Des écritures croisées : I11 ne tient plus entre hôtes | Accepté (le geste se fait dans le conteneur d'Imladris) | M |
| R-F07 | L'état local est monté en écriture hors de la watch | modèle de menace | Un état d'isolement forgé, que lisent OWN2, SID1 et la réaffirmation | Ouvert, planifié : #851 | M |
| R-F08 | La console et le bot tiennent encore le rôle d'écriture ; la file signée est éteinte par défaut | #413, #571, #1127 | Isoler, lever, débloquer hors de la watch | Accepté sur le banc (31/10, 02/11) ; prérequis avant toute VM hors du banc | M |
| R-F09 | La CLI attend le verrou sans borne ; la zone `production` est dite, jamais refusée | modèle de menace | Une attente muette ; un geste humain sur une charge réelle reste possible | Accepté (14/11) | B |
| R-F10 | Un état d'isolement illisible est montré au modèle comme « Isolée : NON » | `glorfindel/agent.py` (zone protégée) | Le modèle peut proposer d'isoler une VM déjà isolée | Ouvert, sans issue | B : l'action refaite est sans effet |
| R-F11 | `GLORFINDEL_ISOLATION_TTL_H=inf` est accepté | relecture du 14/11 ; `glorfindel/reassert.py` (`ttl_alerts`) | Une isolation ancienne n'appelle plus la carte qui demande à un humain de la lever ou de la garder | **Fermé par ISO13** (#1706) : une valeur infinie (`inf`, `Infinity`, `1e999`) est refusée (`TTLRefused`, `config.isolation_ttl_h`), pour la variable comme pour `check-ttl --ttl` (code 1, rien d'escaladé) ; la watch le dit et garde 4 h (`tests/unit/test_isolation_ttl.py`, M350) | B : rien ne se lève, une carte de moins |

## 5. Ce qui est fermé, avec sa preuve

Chaque famille ci-dessous était haute à son origine, et chaque correctif a son test, son mutant ou sa
séquence figée.

| Famille | Ce qui cassait | Fermé par |
|---|---|---|
| **U1**, une règle orpheline coupe une VM vivante | une règle d'une VM supprimée appliquée à celle qui reçoit son adresse | A3 (#241), U1O (#383), U1G (#474), ORPH2 (#1116), ORPH2b (#1130), INV1 (#1464) ; M28 ; la propriété `orphans_are_reported` |
| **U2**, une carte détachée perd son NSG d'origine | la levée laissait la carte sans NSG en disant `released` | L28, I8 (#246), I8S (#259), I3F (#294), D80 (#391), SEC-Hb (#948), INV7 (#1102), INV8 (#1108), ISO1 (#1197) ; M26, M29 |
| Une isolation ou une levée dite faite à tort | une VM dite isolée et joignable ; une levée dite faite | I1 (#230), I3R (#439), I3U (#454), I3V (#464), I3N (#751) |
| Une opération qui coupe ou ouvre une autre VM | un refus posé ou retiré sur la mauvaise carte | I4 (#240), I4B (#346), I4E (#367), I4D (#374), I4G (#468), I5 (#320), I5Q (#339), I7 (#318), D79 (#398), I7b (#1266), I7c (#1294) |
| La réaffirmation muette ou fausse | un blocage ou un isolement défait, tu ou mal remis | L1B (#373), L1C (#377), L1G (#475), L1N (#866), L1V (#865), I9A (#825), RW2 (#578), RW3 (#587), RSM3 (#1059), RSM6 (#1264), INV3 (#1469) |
| Le déblocage | un déblocage qui laissait ou retirait à tort | U3F (#306), U7D (#382), ISU (#278) |
| OWN2 | un blocage posé puis levé vite, dit écrit par un autre | #1487 (M9052–M9055, M9064, M9065) |
| SEC-H | la levée et l'état relus par un nom court ; REC1 par l'appid ; la pagination | #849, #901 ; mesuré au banc le 19/11 |
| SEC-B | la file et les verrous entre processus | #634, #859 (M5426–M5445) |
| SEC-E | le plancher qui imposait l'isolement et le renouvelait après une levée humaine | #846, #888 (décision du 15/11) |
| SEC-A4, SEC-A4b | une isolation routée par le nom d'hôte ; une appliance qui fait la traduction d'adresses isolée | #666, #887 |
| La ligne forgée qui faisait agir seul | une action disruptive tirée d'un journal de l'invité | SEC-A3b, SEC-A3c, SEC-A3f (#1391, #1399, #1405), publiés dans la 0.7.2 ; le reste : R-B02, #632 |
| RDW1 | une écriture de sauvegarde qui isolait seule | #1000 : la règle ne propose plus qu'un instantané et une carte |
| REC1, REC1b | une levée après restore sans preuve sur Azure | #675, #683 ; la suite : R-E01 (fermé par LEV3 et LEV4, #1547, #1583), R-E02 (ISO3), R-E03 (ISO8) ; restent R-E04 (à mesurer) et R-E05 (accepté) |
| Multi-NIC, préséance, DNS et IMDS dans la quarantaine | une seconde carte ouverte ; une allow du client avant le refus ; les voies de la plateforme | Phase A (mesurée au banc le 25/06), L3, L17 |

## 6. Les autres issues proposées (moyennes)

Elles ne bloquent pas le critère 4 ; elles regroupent les constats moyens nouveaux. Les issues des hauts
(ISO6 ; ISO5 et ISO3 fermées, ISO4 côté prudent, R-E01 fermé par LEV3 et LEV4, #690 ouverte pour le
banc) sont au §3.

| Issue proposée | Constats | La correction |
|---|---|---|
| **ISO7 : le repli par règles et les VNets qui se recouvrent** | R-A07, R-A08, R-A09, R-A12, R-A15, R-C02 | `VirtualNetwork` compté comme couvrant toute adresse de la carte (côté prudent) ; avant un refus borné, les cartes que gouverne le NSG listées, et un placement refusé si une autre porte la même adresse ; `bypass` dit quand la carte fait suivre le trafic ; un sous-réseau et une famille d'adresses par ip-config ; la garde « liste partielle » des orphelines étendue aux NSG de sous-réseau ; le faux Azure avec des VNets qui se recouvrent — **ISO7a** (#1690) a fait la part « dire » : R-A07, R-A09, R-A12 et R-C02 fermés, R-A08 dit (le placement gardé et dit : tranché B par Jonathan le 07/12, écrit à R-A08), R-A15 à mesurer au banc |
| **ISO8 : `recovery_complete` lié à l'isolation qu'il lève, et à sa neutralisation** (fermée : #1681) | R-E03, R-E10 | le signal porte l'instant de l'isolement et le job ; sous le verrou de la VM, refusé si l'état a changé ou si le job a commencé avant l'isolement en cours ; le fichier marqué consommé ; la neutralisation liée à l'opération du job, et tout appel ultérieur non attesté rejugé ; ISO8b (#1702) : les cartes disent vrai (un registre illisible n'est jamais « aucun verdict », la raison du verdict, les seules retenues auxquelles la levée répond, fermées par elle) et la désallocation se lit par opération entière, comme le banc l'a mesurée |
| **ISO9 : un blocage n'a qu'une preuve d'adresse, et il est rejugé** (fermée, #1678) | R-B05, R-B06 | une action qui nomme une adresse exige la preuve des flux, même sur une table sûre ; à chaque lecture du réseau du client, les blocages tenus croisés avec ce qui est protégé, et une carte avec la commande de levée |
| **ISO10 : l'accès forensique et le drain disent ce qu'ils laissent** | R-A10, R-A11 | une source du signal dans les sources forensiques, dite au moment d'agir et jamais épargnée par le drain ; le drain qui parcourt les espaces réseau, ou qui dit ce qu'il n'a pas vu. **Dits par ISO10a (#1691)** : la source forensique du signal et le périmètre du drain ; **la carte à approuver le dit avant le clic (ISO10c, #1698)** ; **la source retirée de l'isolation, la coupure ne l'épargnant plus (ISO10b, #1829 : R-A10 fermé)** ; reste le drain des autres espaces réseau (R-A11) |
| **ISO12 : la préséance de la paire du périmètre, dans l'entrée fusionnée** (fermée, #1686) | R-B18 | la préséance de la paire du périmètre vérifiée pour toute sa portée, à part de la couverture de la VM ; la dérive du périmètre dite à la réaffirmation |
| **ISO11 : les règles d'administration au-dessus du NSG, lues ou dites** | R-A01 | la lecture des règles d'administration effectives d'Azure Virtual Network Manager sur la VNet de la VM, et une isolation dite `bypass` quand une règle qui laisse passer la couvre ; à mesurer au banc |

## 7. Les écarts relevés dans la doc

Relevés au passage, laissés à un lot de doc (ils ne changent aucun constat). Les cinq sont corrigés par
DOC20 (#1685) :

1. `CLAUDE.md` annonce « 15 propriétés (I1–I12, L1, L2, U1) » ; la docstring de
   `tests/unit/test_invariants.py` en tient 17 (L1 à L4). Corrigé par DOC20 (#1685) : « 17 propriétés
   (I1–I12, L1–L4, U1) ».
2. Le modèle de menace (§2) dit encore « planifié : #849 » (SEC-H, livré) et « #275 » (SEC4b, livré le
   29/10) ; seul un reste de SEC-H y est assumé. Corrigé par DOC20 (#1685) : les deux entrées quittent
   « Ouvert » ; SEC-H entre au §2 (« Ce qui la tient »), SEC4a au §4 (la réponse du modèle, la ligne
   `attack_started`), SEC4b tenait déjà au §2 ; le reste de SEC-H garde sa place.
3. `module-isolation-iac.md` garde le statut et les « décisions ouvertes » du 05–07/10 ; la portée du
   blocage est tranchée depuis RB1. Corrigé par DOC20 (#1685) : le statut dit l'état du 05/12, la
   portée du blocage est tranchée (la VM par défaut et seule autonome, le subnet un geste de
   l'opérateur depuis le 16/06 ; RB1 fait relire et reposer carte par carte l'entrée que partagent les
   deux blocages d'une VM), les autres
   décisions restent ouvertes.
4. `reaffirmation.md` (E9) demande d'écrire dans `docs/azure.md` la limite « quarantaine détachée sans
   état » (R-A06) ; elle n'y est pas. Corrigé par DOC20 (#1685) : la limite est écrite dans la section
   de la quarantaine (« Isolation JIT par NSG de quarantaine »), et `reaffirmation.md` y renvoie.
5. La cadence de `preuves.md` dit encore « rouge sous 14 attrapés » ; CI6e a retiré `--min-caught`.
   Corrigé par DOC20 (#1685) : la nuit est rouge sur un survivant sans raison (CI6e) ou un recul du
   jeu de contrôle (CTL1).

## 8. Ce qui coche le critère 4, et qui tient ce registre

**Le critère se coche** quand aucune ligne haute n'est « ouverte » : chacune est **fermée** par une PR
fusionnée, avec son test et son mutant (ou sa propriété), ou **acceptée** par une décision écrite de
Jonathan, citée dans sa ligne. Au 05/12 (ISO21), un haut est ouvert (§3) : R-B17 (ISO6, à mesurer) ; au 08/12, mesuré pour Azure, la coupure d'ISO6b à prouver au banc.
R-E01 est fermé par LEV3 (#1547) et LEV4 (#1583), le banc reste (LEV7, #690) ; R-D17 et R-D18 sont fermés
par ISO5 (#1534), R-E02 par ISO3 (#1532), R-B01 côté prudent par ISO4 (#1533, la mesure au banc reste). La relecture croisée de Codex (#1517) a relu le même chemin à part, sur `main` à `8f198d0e` ;
ses constats sont entrés ici (les lignes « Codex »), avec la sévérité de la relecture Opus quand elle
diffère.

**Qui le tient.** Un lot qui ferme un constat de ce registre fait passer sa ligne à « fermé », avec sa
PR. Un constat neuf sur ce chemin (une nuit d'invariants, une relecture, un audit, le banc) y entre avec
sa sévérité, justifiée selon le §1. Le modèle de menace reste la page des frontières ; ce registre, celle
des constats d'un seul chemin.
