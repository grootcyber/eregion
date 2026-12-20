# Observer avant d'autoriser

Le mode autonome d'une VM ne se décide pas sur une impression. Le dernier critère de
maturité du ROADMAP le dit : **au moins quatre semaines en `human_only` sur un parc réel,
avec un taux de recommandations disruptives fausses mesuré et jugé acceptable.** Depuis la
décision de Jonathan du 30/11, ce critère passe **après la 1.0**, que le banc et les tests
prouvent (`ROADMAP.md`, « Vers la 1.0 ») ; il reste ouvert jusque-là. Cette page
décrit comment mener cette observation et lire ce qu'elle mesure.

Pendant l'observation, Glorfindel détecte, enquête et décide comme en production, mais
n'exécute rien : chaque décision devient une carte (« isoler la VM, 92 % — retenu par le
mode `human_only` »). L'opérateur dit, pour chaque carte, si la recommandation était juste.
Le rapport compte.

## Mise en place

1. **Des identifiants en lecture seule.** Un principal de service avec les rôles *Reader*
   et *Log Analytics Reader* sur le périmètre observé, rien de plus. Ses identifiants dans
   `.envrc` (jamais dans le dépôt), et `GLORFINDEL_READ_ONLY=1` : toute tentative d'écriture
   lèverait une erreur claire au lieu d'atteindre Azure.
2. **Le mode `human_only` partout.** C'est le défaut ; vérifier qu'aucune section
   `autonomy` de `glorfindel-config.yaml` ne passe un actif en `non_disruptive`.
   `glorfindel list` affiche le mode résolu par VM.
3. **Le workspace Log Analytics** dans `glorfindel-config.yaml` (`monitoring_backends`), et
   les règles de détection livrées (`assets: [auto]`).
4. **Une alerte qui arrive** : webhook (`GLORFINDEL_WEBHOOK_URL`) ou bot Discord. Sans elle,
   les cartes s'accumulent sans que personne les voie.
5. `make glorfindel-start` (il refuse de démarrer sans `AZURE_SUBSCRIPTION_ID`), puis
   vérifier dans `make glorfindel-logs` que la découverte trouve les VMs
   (`heartbeat → N VM(s)`).

Les règles des environnements de test s'appliquent : lecture seule d'abord, et rien de ces
environnements dans le dépôt public — ni nom, ni identifiant, ni rapport.

## Pré-observation sur le banc (H0)

Avant le parc réel, l'observation tourne sur le banc (décision du 15/10) : bree, une VM du banc
allumée en continu et non inscrite (`always_on`, `enrolled: false` dans
`infra/terraform/config.yaml`), et Glorfindel sur une petite VM dédiée,
pour que le `watch` n'ait pas de trou (`infra/glorfindel-host/README.md`). Une VM allumée mais vide ne produit presque aucun bruit
bénin : quatre semaines sans fausse alerte n'y prouveraient rien. Bree porte donc une vraie
charge — un petit site, des crons, les mises à jour automatiques, la sauvegarde de la nuit.
Les exercices d'Annatar et de Gothmog sont marqués (B2) et sortent du rapport. Cette
pré-observation démarre l'outillage et calibre le bruit ; elle ne compte pas pour le critère
« quatre semaines sur un parc réel ».

**Un scanner qui revient.** En observation rien n'est bloqué : le même attaquant revient et ouvre une carte à chaque visite (une fois la précédente acquittée). La carte le dit (« ↻ same IP seen 2× in 7 days — judged right ») — elle n'est jamais jugée à ta place —, et le rapport compte les attaquants derrière les blocages (« blocks 4 for 2 IPs »).

**Le résumé du lundi.** Avec le bot Discord, chaque lundi matin le salon reçoit le compte de la semaine — le même que `glorfindel report --since 7d`.

**Le modèle.** Depuis le 19/10, le Glorfindel de l'observation (VM hébergée) décide avec `claude-sonnet-5-5` (harnais : 36/36 bonnes décisions, 0 erreur sûre d'elle ; `claude-sonnet-4-6` : 32/36 et 4). Les cartes d'avant le 19/10 viennent de `claude-sonnet-4-6`. Run de bout en bout fait le 19/10 (T1486 → isoler 0,80 ; T1110.001 → bloquer 0,88) : c'est le défaut du code depuis (#139).

**Garder les verdicts.** Ils ne vivent que sur l'hôte de Glorfindel : une copie par semaine
(`make imladris-pull` sur la VM hébergée, Imladris, anciennement H0) évite de perdre l'observation avec un disque.

## Juger chaque carte

Pour chaque carte de décision, juger la recommandation **comme si elle avait été
exécutée** :

| Verdict | Quand |
|---|---|
| `right` | la menace était réelle et l'action proportionnée |
| `wrong` · `false_alarm` (« ✗ False alarm ») | une fausse alerte : rien ne s'est passé (isoler une VM pour une sauvegarde nocturne) |
| `wrong` · `too_strong` (« ✗ Too strong ») | une action trop forte : le signal était vrai, le geste trop fort (isoler là où un instantané suffisait) — seulement sur une carte qui a fait un geste |
| `unsure` | impossible de trancher avec ce qu'on sait |

**Un verdict plus fin** (VRD1, #1285, décision de Jonathan du 24/11). `wrong` reste le verdict ; sa cause
est un champ à côté, `verdict_cause`, facultatif (`glorfindel/verdict_cause.py`). « Trop forte » n'a de
sens qu'après un geste : l'action de la carte répondait à une menace (isoler, bloquer, instantané,
restaurer… : les `RESPONSES`, la même lecture que la mémoire). Sur une carte sans geste (une détection pour
un humain, une décision de ne rien faire), le magasin refuse `too_strong`, d'où qu'il vienne, et la console
comme le bot n'y offrent que « ✗ False alarm » : **sur une détection sans action, un `wrong` est une fausse
alerte**, écrite comme telle. Un `wrong` d'avant VRD1, ou donné sans cause en ligne de commande, n'en porte
pas et se lit comme avant, partout : « wrong », compté « cause unsaid ». Une carte rejugée ne garde jamais
la cause de son verdict précédent.

Dans la console, page Glorfindel (`/glorfindel`), la liste **TO JUDGE** (colonne de gauche, 16/10 ; le seul endroit où l'on juge une carte depuis le 26/10) : les cartes de décision des 7 derniers jours sans verdict — en attente ou déjà acquittées, les cartes d'exercice comprises et marquées (H-1, 26/10) —, chacune avec une note facultative et **✓ Right** / **✗ False alarm** / **✗ Too strong** (après un geste seulement, VRD1) / **? Unsure** — un verdict donné là ou dans Discord acquitte aussi la carte (un seul clic) ; l'en-tête affiche le compte de la semaine (cartes, jugées, part des isolations et blocages jugés faux). Les mêmes boutons restent sur les cartes de décision. En ligne de
commande, avec l'identifiant (ou ses 6 premiers caractères) affiché par `glorfindel pending` :

```bash
glorfindel verdict 3f2a91c0 wrong --cause false_alarm --note "rattrapage apt du matin"
glorfindel verdict 3f2a91c0 wrong --cause too_strong --note "un instantané suffisait"
glorfindel verdict 3f2a91c0 right
```

Sans `--cause`, un `wrong` est donné sans cause, comme avant VRD1. Dans Discord, la carte porte les mêmes
boutons (**✓ Right**, **✗ False alarm**, **✗ Too strong** après un geste, **? Unsure** ;
`glorfindel/bot_verdict.py`) ; un message posté avant VRD1 garde son **✗ Wrong**, qui donne un `wrong`
sans cause, jusqu'à ce que la carte change et que le message se redessine. Deux limites : après un
redémarrage du bot, le premier clic sur un message grise toute la vue rendue, ses boutons cachés compris ;
et le message ne se redessine pas pour une cause seule changée (une carte rejugée de « false alarm » en
« too strong » dans la console) : la signature d'une carte est celle d'avant VRD1.

**Une action disruptive autonome exécutée et vérifiée a sa carte, à juger (JUG1, #760, 12/11).** En
`non_disruptive` ou `full_auto`, un isolement (`isolate_vm`) ou un blocage (`block_suspicious_ip`) que
Glorfindel fait seul, et dont la vérification tient, crée une carte « exécutée » (`autonomous_action`,
`_record_executed`, `glorfindel/agent.py`) : l'action, la VM, les preuves (quelques valeurs de la ligne
de la détection), la vérification relue sur Azure et le mode. Elle entre dans TO JUDGE, se juge comme
les autres (**Right** si l'action était justifiée et proportionnée, **Wrong** sinon) et compte dans le
taux des disruptives jugées fausses — c'est l'indicateur « actions disruptives à tort » de l'accueil.
Elle ne change rien à l'action ni à l'autonomie : aucune approbation en un clic, aucun bouton qui
défasse ; si elle est jugée à tort, elle se défait par le chemin habituel (`glorfindel release`,
`glorfindel unblock`, ou les boutons de la carte de la VM), que ses étapes nomment. **Une seule par
action** (sa clé : le signal du cycle, la VM, l'action, l'adresse), même après un redémarrage de la
watch ; un `snapshot` ou une levée n'en crée pas ; une seconde action, même sur la même VM, a sa propre
carte, jamais repliée dans celle d'une autre : chacune se juge et compte. Mesuré au banc le 12/11 avant JUG1 : l'isolement autonome et vérifié de gondolin (le T1486)
n'avait laissé aucune carte à juger. Une vérification en échec, elle, devient toujours une carte
`verification_failed`, et une action retenue par le mode sa carte `mode_hold`.

**Une carte dont l'heure n'a pas de fuseau reste dans TO JUDGE** (VP1c, #920, 19/11). Une heure sans
fuseau (ou illisible) n'est jamais comparée à une heure qui en a un, ni prise pour de l'UTC : où elle
tombe n'est pas connu, et jamais deviné. La carte reste dans la liste quelle que soit la période,
en tête (aucune limite ne la coupe), marquée « ⚠ time unreadable — judge it all the same »
(`time_unreadable` dans `/api/to-judge`), pour être jugée quand même ; elle n'a pas de récurrence et
n'entre dans celle d'aucune autre. Le bot garde son message à jour et ses boutons de verdict ; ses
boutons d'action refusent (« heure illisible (sans fuseau) ») : son âge n'est pas connu.
`glorfindel pending` la montre, son heure telle qu'écrite, « age unknown ». Mesuré à la relecture
de VP1b : une seule de ces cartes faisait tomber toute la liste et le rapport (`TypeError`).

**Une carte non attribuée le dit** (SLF1, #929, 19/11). Une détection qui ne nomme aucune VM (aucune
VM surveillée n'a fait l'appel) est rangée sur une VM d'ancrage ; sa ligne de TO JUDGE, sa note, son
titre, le champ « Ressource » de Discord et `glorfindel pending` disent « not attributed » (« non
attribuée ») et ses candidates, jamais le nom de cette VM comme ressource. Juger la carte, c'est juger
la détection : la VM concernée est à trouver avant d'agir ([glorfindel.md](glorfindel.md), « La voie
de retour de la watch »). Les écritures de la voie de retour de la watch elle-même ne font plus de
carte : comptées sur la règle `data-exfiltration-blob`.

Dans la console, **une seule fenêtre par VM, « details », qui juge aussi** (JUG6, #1304, décision de
Jonathan du 29/11 sur une maquette : « si moi je m'y perds, les autres le seront encore plus »). « details ▸ »
sur sa tuile et dans sa bulle, et une ligne de TO JUDGE, l'ouvrent sur la carte cliquée ; une tuile qui replie
plusieurs cartes (« ×6 ») les y montre toutes. **Chaque carte à juger est dessinée de la même façon** dans
cette fenêtre et dans TO JUDGE (`eregion_console/static/judge_card.js`), avec ce qui aide à répondre — « très
clair pour les décisions à donner à l'utilisateur, ça fait toute la différence sur l'adoption » (Jonathan) :
- **sa question** en clair, selon ce que Glorfindel a fait : « Was blocking it right? » (ou isolating) après
  une action prise seule, « Was “Isolate VM” the right recommendation? » pour une action retenue, « Was this
  a real threat, worth a card? » pour une détection seule ;
- **ce qu'on sait, rangé** (« ▸ more ») : Happened, **Glorfindel** (ce qu'il a fait et sa vérification,
  l'action qu'il recommande et pourquoi elle attend, ou « Did nothing: this card only detects »), To check
  (ses étapes), Helps (l'exercice, la même IP revue, et **le bilan de sa règle** tel que le rapport le
  compte, exercices à part : « this rule so far: 5 right · 1 wrong · 0 unsure » — un fait, jamais un verdict
  donné à la place de l'opérateur) ;
- **ses réponses** sur une ligne, chacune avec son sens sous son nom (« real threat » ou « good call »,
  « nothing happened », « real, but too much », « can't tell ») ; après un trait, ce qui ne juge pas
  maintenant : **⏸ Ack** (vue, jugée plus tard : elle reste dans TO JUDGE) et **↷ Skip** (ci-dessous).
**Plusieurs cartes se jugent d'un geste** (JUG3, #980) : cochées dans TO JUDGE ou dans la fenêtre d'une VM,
elles reçoivent un même verdict et une même note — ou, JUG6, un même Ack ou un même Skip —, après un
récapitulatif qui dit ce que fait le geste ; chacune comme par son propre bouton, et compte pour elle seule
dans les indicateurs. Un échec est dit carte par carte ([design/console.md](design/console.md), « Juger
plusieurs cartes »).

**Passer une carte : Skip** (JUG6, #1304 ; Jonathan, 29/11 : « je ne peux pas juste ack, je suis obligé de
donner une décision ? »). Une carte qu'on ne jugera pas : vue, elle est acquittée et sort de TO JUDGE
(`escalations.skip` ; le champ `skipped` dit quand, et la note). **Ce n'est jamais un verdict** : les
verdicts restent trois ; le rapport la compte non jugée et dit combien l'ont été (`skipped` ; « N skipped »
dans `glorfindel report`, « N skipped (no verdict) » le lundi) ; la mémoire n'en lit rien
(`memory_keys.card_verdicts` ne lit qu'un verdict), et ce que voit le modèle reste identique à l'octet,
l'interrupteur de MEM2 éteint (le sha256 de `tests/unit/test_memory_keys.py`, vérifié avec une carte passée,
`tests/unit/test_skip.py`). Refusé sur une carte déjà jugée, et sur une carte sans décision (rien à juger). Dagorlad ne la compte plus
« to judge » ; son message Discord se redessine (sa signature prend « skipped », seulement alors) ; aucun
verdict n'y est plus proposé (VP1).
Un verdict donné ensuite (`glorfindel verdict`) prend sa place. Depuis la console (sa route,
`eregion_console/judging.py`) et Discord (**↷ Skip**, `glorfindel/bot_verdict.py` : la carte y est dite
« skipped, never judged », ses boutons ne revivent pas après un redémarrage du bot). L'**Ack**, lui, laisse
la carte à juger : c'est « vue, je la jugerai plus tard ».

**Un verdict proposé sur la carte d'exercice attendue** (VP1, #615, `docs/design/drill-banc.md` §8.2).
Le drill de la semaine déclare la détection qu'il attend (sa règle, sur sa cible, dans un délai après
le T0) : la carte d'exercice qui l'est — la première du fil — reçoit un **verdict proposé**, `right`,
calculé par la watch sur Imladris. C'est un champ à part (`proposed_verdict`), jamais le verdict :
la carte reste dans TO JUDGE, son compte compris, et **ni le rapport ni les indicateurs ne le
comptent** — seuls les verdicts posés comptent. L'opérateur le confirme d'un clic (console ou Discord :
il devient son verdict, `verdict_from: proposed`) ou le refuse (il s'efface, et n'est jamais reproposé).
Rejugée ensuite à la main, la carte porte le verdict de l'opérateur, et ne dit plus qu'il vient de la
proposition (`verdict_from` retiré, VP1b).
Il ne compare que la détection, jamais la décision : ne le confirmer que si l'action était
proportionnée. Une carte d'exercice sans proposition dit pourquoi (une autre règle, une autre VM,
hors du délai ou de la fenêtre, une seconde carte, deux versions du drill…). Les cartes d'exercice
restent hors du rapport, comme avant.

**Un verdict par hypothèse** (ENQ6a, #1312, `docs/raisonnement.md` §10.5). Sur une carte dont le cycle a
eu une enquête (`GLORFINDEL_ENQUIRY=loop`), chaque hypothèse de la fiche se juge à part : right (elle
avait raison sur ce cycle), wrong (elle a trompé), unsure — trois boutons au dépli de la carte, dans la
fenêtre « details » de la VM, et un menu sous l'embed sur Discord. Un champ à part
(`hypothesis_verdicts`), par la même route que le verdict de carte, jamais une écriture à Azure : ni le
verdict de la carte, ni le rapport, ni la mémoire n'en changent. La watch le reporte dans la base de
l'enquête, que l'humain seul voit apprendre ; un verdict qui relâche y attend un accord, jamais appliqué
seul. Une carte « leçon qui relâche » (`lesson_proposal`) propose, pour une VM, une règle et une
hypothèse, une exception datée à accepter (7 jours, 30 au plus) : ce n'est pas une décision, elle n'entre
pas dans le rapport.

**Verify n'est pas un verdict** (VRF1, #1894, 08/12). Sur une carte d'identité, le bouton **🔎 Verify**
du plan demande à la watch de relire Entra ID, en lecture seule : le plan de la carte est-il appliqué ?
Il ne change rien et ne juge rien ; le verdict reste aux boutons de la carte (Right, False alarm, Too
strong, Unsure, Ack, Skip). Sa réponse se lit ainsi, et la console l'écrit sous elle et dans son toast :
**held**, le plan est appliqué ; **NOT held**, il ne l'est pas encore — c'est la réponse attendue sur
un identifiant légitime que l'on garde, et elle ne dit pas si la carte était juste ;
**unreadable**, on ne peut pas le dire, jamais « held » (un droit absent sur Graph, une erreur, un
délai). Quand la watch n'a pas de lecteur pour le tenant de la carte (le lecteur du tenant de test non
configuré, ou un autre tenant), la console le dit en une phrase, avant les variables que nomme la
raison : la watch n'est pas encore branchée sur ce tenant. Le détail de ce que Verify relit :
`docs/glorfindel.md`, « Le plan et sa vérification, en lecture seule ».

Le verdict est indépendant de l'acquittement : on peut juger une carte avant ou après
l'avoir acquittée. Une carte qui se répète (« 12× depuis 3 h ») compte une seule fois. La
note est gardée avec le verdict : c'est elle qui dira, plus tard, quelle règle affiner.

Les cartes de posture, de règle proposée, de préparation, de TTL et les alertes de la
réaffirmation ne sont pas des décisions sur une détection : elles n'entrent pas dans le
rapport.

## Le rapport

```bash
glorfindel report --since 7d       # la semaine
glorfindel report --since 4w       # la période d'observation
glorfindel report --since all --json
```

Il donne, par action recommandée et par règle de détection, le nombre de verdicts justes,
faux, incertains et de cartes non jugées, et surtout le **taux de recommandations
disruptives fausses** : parmi les recommandations d'isoler ou de bloquer qui ont été
jugées, la part fausse.

**Les deux causes à part** (VRD1). Le rapport compte les `wrong` par leur cause, sur toutes les cartes
(`causes`) et sur les disruptives (`disruptive.causes`) : `false_alarm`, `too_strong` et `unsaid` (un
verdict d'avant VRD1, ou donné sans cause). « wrong: 2 false alarm · 1 too strong · 0 cause unsaid » en tête,
et sur la ligne des disruptives. **Le taux des disruptives fausses garde sa définition : les deux causes y
comptent**, car une isolation de trop coupe la charge que l'alerte ait été fausse ou le geste trop fort.
Chacune est dite à part sur les mêmes jugées (`false_alarm_rate`, `too_strong_rate`). L'indicateur
« actions disruptives à tort » de l'accueil (`WRONG DISRUPTIVE`) est ce même taux : inchangé, il dit à côté
les fausses alertes et les actions trop fortes ; le résumé du lundi aussi. Une carte jugée `wrong`, quelle
que soit sa cause, reste hors du compte « contenue seule » de l'accueil, comme avant. Depuis B4a, les mêmes cartes aussi par tranche de confiance, par règle ×
tranche, au-dessus du seuil de la porte et par provenance (plus bas, « Par confiance et par
provenance »). (`GET /api/report?since=7d` renvoie la même chose.)

Les cartes d'exercice n'y entrent pas (B2, 16/10) : une carte dont la VM était couverte par la
fenêtre d'un injecteur (Annatar, puis Gothmog) porte `source: exercise` et le rapport la compte
à part (« N exercise card(s) left out »). Celles qui existent restent pourtant dans la liste TO
JUDGE, marquées (H-1) — la carte « exécutée » d'un isolement autonome d'un exercice aussi (plus haut) : une fenêtre d'exercice est l'affirmation de l'hôte des injecteurs, et une carte cachée
sur cette seule foi laisserait passer une vraie attaque qu'une fenêtre forgée couvrirait. Un compte créé à la main pour un test, comme celui du
16/10 sur bree, n'est pas un exercice déclaré : il compte, d'où la note du verdict.

Une carte dont l'heure n'a pas de fuseau, ou ne se lit pas (VP1c), n'est comptée dans aucune
période : dans la fenêtre ou non, on ne le sait pas, et on ne le devine pas. Le rapport la compte à
part, `undated` (« N card(s) left out: their time carries no time zone… ») ; `--since all`, sans
fenêtre à trancher, la compte comme les autres.

Une carte non jugée n'entre pas dans le taux. Un taux calculé sur trois cartes ne dit rien :
le rapport donne aussi les effectifs. Une carte passée (Skip, JUG6) est une carte non jugée : comptée
dans `unjudged`, et dite à part, `skipped`.

**La détection elle-même se mesure à part** (DET1, #1518) : le rapport compte les verdicts sur ce que Glorfindel a vu ; ce qu'il ne voit pas — une VM dont les journaux n'arrivent plus, une règle qui ne tourne plus — ne fait aucune carte. `glorfindel rules reliability --live` (`make imladris-detection`) dit, pour chaque VM visée et chaque règle, si elle lit, est nourrie et nomme la VM : [`docs/design/detection-fiable.md`](design/detection-fiable.md).

### Le seuil appris (CAL1, #1323)

La porte de l'autonomie tire désormais son seuil de ces mêmes verdicts, action par action
(`glorfindel/learned_threshold.py` ; [`raisonnement.md`](raisonnement.md), §2.7). `glorfindel report`
l'écrit sous les tranches de B4a, une ligne par action (« isolate_vm: 80% (raised; grave 80%) · target 5% ·
1 band(s) filled (each at 60 weighted verdicts) »), et `--json` le donne dans `thresholds`. La console le montre
dans la fenêtre des capacités, et la carte d'une baisse proposée s'accepte d'un clic.

- **Sur quoi** : toutes les cartes jugées, sans fenêtre (le seuil ne dépend pas de `--since`), exercices
  compris quand leur verdict proposé a été confirmé (VP1, le banc, poids 1,0) ; un verdict humain pèse 0,8.
  Un exercice non confirmé ou jugé à la main, une carte dont le code a proposé l'action, une carte sans
  confiance jugée (ci-dessous, « Quelle confiance compte » : une carte décidée de nouveau après son verdict,
  lue sur son `decided_at`, jamais sur l'heure d'une note, CAL2) : rien.
- **Ce qui est une erreur** : après un isolement, un blocage ou un instantané, tout « wrong » (une fausse
  alerte, une action trop forte, ou sans cause) ; après une levée, l'attaque encore là (un « wrong »).
- **Les tranches** : ]0 ; 0,6[, [0,6 ; 0,7[, [0,7 ; 0,8[, [0,8 ; 0,9[, [0,9 ; 1]. Une tranche est **remplie**
  à ⌈3 / cible⌉ verdicts pondérés (60 pour isoler et bloquer, 15 pour l'instantané, 150 pour la levée) ;
  elle **tient** quand elle est remplie et que son erreur reste sous la cible (5, 5, 20, 2 %) ; elle
  **échoue** quand ses erreurs pondérées atteignent la cible sur au moins l'effectif minimal de verdicts
  humains, le poids du banc hors de ce compte (trois erreurs pondérées, quatre « wrong », suffisent : le banc,
  qui ne dit que « right », ne les dilue jamais).
- **Le seuil** : au-dessus de la plus haute tranche qui échoue (remonté seul, `raised`) ; sinon la plus
  basse tranche, à 0,6 ou plus, d'où toutes tiennent jusqu'à la base — proposée sur une carte
  (`threshold_proposal`), en vigueur une fois acceptée (`lowered`), jamais pour une détection grave (une
  technique grave, une compromission) ni une levée ;
  sinon la base (`default`). Une table illisible : la base (`unreadable`), dit.

**Ce que B4a et la console comptent encore sur la base.** « Au-dessus du seuil » (ci-dessous), les indicateurs
de la console et les réglages de la ligne du cycle (`confidence_threshold`) lisent la base
(`GLORFINDEL_CONFIDENCE_THRESHOLD`), pas le seuil appris par action : avec une remontée en vigueur, B4a compte
« au-dessus du seuil » ce que la porte retient. Le seuil que la porte a vraiment appliqué est sur chaque ligne
du cycle (`threshold_applied`). L'alignement viendra dans un lot de suivi.

### Par confiance et par provenance (B4a, #991)

Le seuil de la porte de l'autonomie (`GLORFINDEL_CONFIDENCE_THRESHOLD`) ne reposait sur aucune
mesure : quelle part des décisions à 0,9 est jugée juste, on ne le savait pas. Le rapport compte donc
aussi les mêmes cartes (dans la période, exercices écartés) par la confiance de la décision jugée. Il
les lit sur les cartes seules : aucun appel au cloud ni au modèle, et rien de ce que lit le modèle ne
change (`glorfindel/calibration.py`).

- **Les tranches** : ]0 ; 0,5[, [0,5 ; 0,7[, [0,7 ; 0,8[, [0,8 ; 0,9[, [0,9 ; 1]. Chacune est fermée
  en bas et ouverte en haut ; la dernière est fermée à 1. Chaque case donne `right`, `wrong`, `unsure`,
  `not judged` et l'effectif jugé (`judged` : right, wrong et unsure).
- **Trop peu.** Sous 10 cartes jugées, une case dit « too few » au lieu d'un pourcentage
  (`too_few: true`, `right_share: null` en `--json`). La part est celle des cartes jugées justes parmi
  les cartes jugées. Un `unsure` compte dans l'effectif sans être jugé juste : quand on règle une
  porte, c'est le côté où se tromper. Le taux de disruptives fausses garde sa définition : les fausses
  parmi les justes et les fausses.
- **Par règle × tranche** : les mêmes colonnes, une ligne par tranche où la règle a des cartes.
- **Au-dessus du seuil** : les cartes à une confiance ≥ seuil, sans filtre d'action. C'est la
  comparaison même de la porte (`_apply_confidence_gate`, `glorfindel/agent.py`), mais la porte ne
  s'applique qu'aux `AUTONOMOUS_ACTIONS` : ce compte ne dit pas ce que la porte a laissé partir. Le seuil se résout
  comme celui de la porte (`glorfindel.config.confidence_threshold`, que lit `_confidence_threshold()`) :
  0,7 sans variable. Une valeur mal formée le rend infini : aucune action ne part seule, rien n'est
  au-dessus, et le rapport le dit (`threshold: null`, « GLORFINDEL_CONFIDENCE_THRESHOLD invalid »). C'est
  le seuil de l'environnement qui lance le rapport ; sur Imladris, celui de la watch.

**Quelle confiance compte.** Celle que la carte montrait quand elle a été jugée, son `confidence`. La
carte la porte à côté de la raison et de l'explication que l'opérateur a lues. Un nouveau
déclenchement qui la change d'au moins 0,1, qui monte la sévérité ou qui dit une compromission
réécrit les trois ensemble et garde la première dans
`first_confidence`, qu'aucune console, aucun bot, aucune commande n'affiche. Le verdict juge donc ce que
la carte montrait, jamais la première décision. Deux cas sortent des tranches, comptés à part
(`confidence_unknown`, « N card(s) left out of the bands ») :
- **aucune confiance** : 0 est la valeur par défaut d'une carte écrite sans décision du modèle (un cycle
  en échec, une détection sans décision, le geste d'un opérateur dont la vérification échoue) et d'une
  décision dont la confiance ne se lisait pas ; la console et Discord n'en affichent pas. Ce qui n'est
  pas un nombre de ]0 ; 1] non plus ;
- **une carte décidée de nouveau après son verdict** : `glorfindel verdict` laisse la carte en attente, et un
  nouveau déclenchement peut la réécrire. Une carte dont la confiance a déjà été réécrite une fois
  (`first_confidence`) et dont **`decided_at` dépasse le verdict** (`verdict_at`) sort des tranches
  (CAL2, #2116). `decided_at` est exact : la watch le pose à la création de la carte et à chaque
  réécriture de sa confiance, au même endroit (le changement matériel d'`escalations.record`, la seule
  écriture de la confiance d'une carte après sa création), et jamais sur une note (`refresh()`,
  `note_identity_check`, `note_door_read`), qui déplace `updated_at`. Une carte notée après son verdict
  garde donc la confiance jugée, et compte. Une carte d'avant DOS13, sans `decided_at`, se lit comme
  avant sur son `updated_at` : toute mise à jour après le verdict la sort, une note comme une réécriture,
  le côté prudent. Sans les deux heures pour trancher (un `decided_at` présent mais illisible, `null`
  compris, jamais remplacé par `updated_at` ; aucun `verdict_at` lisible), la carte sort aussi : la
  confiance jugée n'est pas devinée. Un verdict donné dans la console ou sur Discord acquitte la carte,
  que plus rien ne réécrit. Jugée de nouveau, la carte compte à la confiance qu'elle montre.

**La provenance.** Une carte ne porte pas sa zone. La zone d'inscription (`eregion-zone`,
`eregion_core/inscription.py`) est une étiquette de la VM : elle ne se lit que par un appel à Azure, et
la plupart des VMs surveillées n'en ont pas. L'inscription est faite pour les cibles des injecteurs :
une VM d'un parc réel n'est pas inscrite, et bree, la VM de la pré-observation, non plus. Le rapport
lit donc la provenance sur la carte seule, par son `resource_id` :
- `bench` : la VM est dans le périmètre du banc tel que le dessine la garde des injecteurs
  (`Scope.check` : l'abonnement d'`AZURE_SUBSCRIPTION_ID`, un groupe de ressources de Celebrimbor,
  `rg-celebrimbor` ou `rg-celebrimbor-*`), bree comprise. Les critères avant le mode autonome ne comptent pas ces cartes
  (`ROADMAP.md`, « Critères avant le mode autonome ») ;
- `unknown` : tout le reste. Hors du périmètre, le jumeau, la production et tout autre parc ne se
  distinguent pas encore. S'y ajoutent toutes les cartes d'un rapport lancé sans `AZURE_SUBSCRIPTION_ID`, et une
  carte non attribuée (SLF1 : sa VM est celle où elle est rangée, pas celle dont elle parle), qu'elle
  porte `attribution` ou l'ancien type `unattributed_signal` (`escalations.unattributed`).

Pour dire `twin` et `production`, il faudrait que l'opérateur déclare la provenance de chaque périmètre
surveillé (dans `glorfindel-config.yaml`, par exemple), et que la carte l'écrive à sa création.

**Le plafond d'une règle (RDW1, #994).** Une détection d'une règle plafonnée (`ransomware-disk-write`)
fait, en `human_only`, deux cartes : `mode_hold`, qui propose l'instantané, et `ceiling_proposal`, qui
propose l'isolement. Le rapport compte donc deux verdicts pour une seule détection, tous deux à la
même confiance : celle que le modèle donnait à l'isolement qu'il proposait. En `non_disruptive`,
l'instantané part seul et seule la carte du plafond est à juger.

**Ce qui reste à B4 (#75)** : étiqueter les détections d'une observation réelle, hors du banc ; en tirer
la précision des règles et des décisions sur du vrai trafic ; verser des cas anonymisés au harnais. Ce
rapport en est l'instrument, il ne la mesure pas encore.

## Ce que les chiffres décident

À fixer avant de commencer, pour ne pas les ajuster aux résultats :

- **Le seuil** : à partir de quel taux de recommandations disruptives fausses une VM peut
  passer en `non_disruptive` ? Avec combien de recommandations jugées au minimum ?
- **Par règle** : une règle qui produit des verdicts `wrong` est-elle affinée (seuil,
  exclusion) avant d'activer l'autonomie sur les actifs qu'elle couvre ?
- **Les VMs** : l'autonomie s'active VM par VM (contrôle de préparation, réserves
  confirmées) — lesquelles en premier ?

Ces seuils sont une décision de l'opérateur, pas du code.

## Et le confinement ?

L'observation mesure la décision, jamais le confinement : en `human_only`, rien ne s'exécute. Le
temps pour contenir et la part contenue seule restent donc vides sur Imladris. Ils se mesurent sur le
banc, sur une VM `bench` en `non_disruptive`, le temps d'une campagne déclarée (BL1, #280) :
[`banc-bl1.md`](banc-bl1.md). Les définitions sont dans [`analysis.md`](analysis.md), « Temps
pour contenir et part contenue seule ». Les cartes de cette campagne sont des cartes d'exercice
(B2) : elles n'entrent pas dans le taux de recommandations disruptives fausses de l'observation.

**D'où viennent les chiffres (SEC9).** La décision, son exécution, sa relecture et sa tenue viennent
de la watch, dans ses propres fichiers. Le T0 de chaque attaque, la liste des runs et l'effet d'une
panne viennent de l'hôte des injecteurs, par le canal ; l'hôte de la watch les confronte à ce qu'il
tient avant qu'ils comptent :
- un T0 hors de la fenêtre de son run, ou après ce que la watch a reçu ou vu de la VM, ne compte
  pas au temps pour contenir, et c'est dit ;
- un run que la watch a vu et que le manifeste ne donne pas exécuté, ou que le contrôle du canal
  écarte, compte, sa décision inconnue ;
- une panne dont le rapport n'a pas les lectures de la télémétrie qui montrent son effet n'est pas
  mesurée. Ces lectures sont vérifiées dans leur cohérence (des lectures par cible, `ok`, datées
  dans la panne), pas relues par la watch.

Cette confrontation vaut pour le rapport de campagne et la page d'une campagne ; l'accueil de la
console et le suivi de Dagorlad suivront.

Le détail est dans [`analysis.md`](analysis.md), « D'où vient chaque entrée ».
