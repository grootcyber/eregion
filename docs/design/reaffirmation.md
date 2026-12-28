# La réaffirmation, écrite une fois : ce qu'elle repose, dit et laisse (RSM1, #1018) — conception

_Conception — 21/11 (RSM1, #1018) — statut : **sémantique écrite, écarts ouverts** (§5, §7). Suite de la
dixième passe de revue (P10-2). Aucun code ne change, aucun mutant. Les lots qui suivraient (§6) attendent
les réponses de Jonathan._

_22/11 (RSM2a, #1033) : Jonathan a répondu à Q1, Q2, Q4 et Q7 (§7). L'oracle lit la tenue une fois, dans le
monde du test (E1, E2, E5, E7 faits, §5) ; L1Nc est re-mesurée (§1.1)._

_24/11 (RSM3, #1036, #1057) : E7 et E8 corrigés dans le code. Une paire de périmètre sur un NSG qui ne gouverne plus aucune carte de la VM est lue partie, dite sur une carte du blocage, jamais reposée ; une VM supprimée a sa carte à elle (Q6) ; l'excuse `_known_1057` est retirée de l'oracle (§3, §5)._

_30/11 (RSM3b, #1329) : la limite connue de RSM3 (un NSG sur deux sous-réseaux de la VM, ôté d'un seul) est corrigée. Un blocage de périmètre note à la pose le sous-réseau qu'il protège (`perimeter_subnet`) ; sa paire est partie dès que son NSG n'y est plus, et sa carte dit la cause (ôté, remplacé, la VM partie du sous-réseau). La machine tire ce monde, et juge la carte d'une VM supprimée (E8 fait pour l'oracle, §5)._

_30/11 (DEL1, #1388) : l'oracle d'E8 (RSM3b) comptait comme une écriture « pour » une VM supprimée la réduction d'une de ses règles par le balayage des orphelines (U1G), qui libère une VM vivante donnée une de ses adresses — ce que la propriété du balayage exige (A3) et ce que la table lui donne (§3.3 : « sa paire, par le balayage des orphelines » ; E8 : « hors du balayage des orphelines »). Le code ne change pas ; l'oracle lit cette écriture dans le monde du test (`_freed_by_the_sweep`, §4, E8)._

_30/11 (DEL1b, #1393) : l'exemption de DEL1 resserrée, sur les trois constats de sa relecture. Chaque adresse ôtée est celle d'une carte vivante que ce NSG gouverne, d'une VM que Glorfindel ne tient pas (`_held()` au début de la passe) : une réduction à l'envers, l'adresse de la VM tenue ôtée, est une écriture pour la VM supprimée. Et la règle n'est écrite qu'une fois dans la passe (ses écritures et ses retraits du journal du test depuis le début de la passe) : E8 ne juge plus le seul effet net, une écriture fautive suivie de la réduction n'est plus lue comme la réduction. Les renvois de section de DEL1 corrigés (§3.3, §4). Le code ne change pas ; mutants M8879–M8883 (§4, E8)._

_30/11 (ENG1c, #1337) : les cartes de la réaffirmation sont écrites en anglais ; aucune sémantique ne change.
Les mots cités entre « » dans les tables sont ceux d'avant, en français : « a disparu » se lit “is gone
from”, « reposée une fois » “put back once”, « une deuxième fois » “a second time”, « reste bloquée »
“stays blocked”, « n'est plus bloquée » “is no longer blocked”, « contourné » “bypassed”, « non vérifiée »
“unverified”. L'oracle lit chaque affirmation dans les deux langues (`tests/unit/test_invariants.py`,
`_GONE_WORDS` et voisins) : les textes des fournisseurs qu'une carte porte restent français jusqu'à ENG1n.
Les références `fichier:ligne` du code tiennent : les traductions n'ont déplacé aucune ligne citée ; les
`inv:` restent celles d'`ec1745e3`._

_27/11 (RSM2b, #1034) : Q3 tranchée (§7). Les exemptions de L1, L3 et du contournement se lisent dans le
journal du test, jamais dans les marques du code (E3 fait, §5). RSM2b ajoute des lignes à
`tests/unit/test_invariants.py` : seules les références que RSM2b ajoute (`_iso_held`, `_held_by`,
`_block_held`) sont lues sur sa tête ; toutes les autres `inv:`, celles de ces deux lignes du §3 comprises
(une isolation disparue, une levée en cours), restent celles d'`ec1745e3`._

_27/11 (RSM5, #1037) : **cette table est la référence de la réaffirmation** (Q1). Les §2 à §4 sont relus sur
le code d'`ec1745e3`, chaque ligne avec son `fichier:ligne` ; ce que RSM3 et REL068b ont ajouté y est
écrit (la paire reportée faute de lecture, la repose refusée sur un autre NSG, la marque `perimeter_off_said`).
`docs/glorfindel.md` n'en garde qu'un résumé ; l'histoire, lot par lot, est dans
[`docs/historique.md`](../historique.md), « La réaffirmation, lot par lot »._

_27/11 (RSM6, #1263) : la réaffirmation tient sa promesse. La paire reportée quand rien n'a été écrit est
reposée une fois, à la première passe qui la lit (§3.1 R3, §3.6) ; la carte « réaffirmation sautée » se
ferme à la première passe qui relit la VM, même après un redémarrage, ou quand la VM est levée (§3.2). Les
cases qui changent citent leurs lignes sur la branche de RSM6, marquées « RSM6 » ; les autres restent au
commit `ec1745e3`._

_27/11 (I3Xb, #1035) : E4 fait (§5). L'oracle d'un blocage tenu (`_attacker_flows`) lit chaque voie vers
l'attaquant et depuis lui (`ATTACKER_WAYS`), et une règle composée de la machine fabrique l'état qu'elle
juge. Seules les références qu'I3Xb ajoute (`_attacker_flows`, `a_way_narrowed_then_turned`) sont lues sur
sa tête ; les autres `inv:` restent celles d'`ec1745e3`._

**La règle (Q1, 21/11).** Un changement de la réaffirmation, de son code (`glorfindel/reassert*.py`, les
lectures qu'elle fait dans `glorfindel/providers/`, `glorfindel/orphans.py`) ou de son oracle
(`tests/unit/test_invariants.py`, `tests/unit/invariant_hold.py`), met cette table à jour dans la même PR :
la case qui change, son texte et son `fichier:ligne`. Un écart entre le code et un oracle se tranche d'abord
ici : la règle écrite, puis le code ou l'oracle. La règle est aussi dans `CLAUDE_GLORFINDEL.md` et
`CONTRIBUTING.md`.

**Lié** : [`docs/glorfindel.md`](../glorfindel.md) (le résumé de la réaffirmation) ;
[`docs/historique.md`](../historique.md) (son histoire, paragraphe par paragraphe, lot par lot) ; [`docs/azure.md`](../azure.md) (la préséance, la quarantaine, les blocages, les contournements) ;
[`preuves.md`](preuves.md) (la machine à invariants, et les sections I3N, I3Q, I3W, L1N, I9A, I3X, L1V) ;
[`modele-de-menace.md`](modele-de-menace.md) (l'état local illisible) ; [`memoire.md`](memoire.md) (le
modèle de cette note).

**Règle de lecture.** Ce qui est lu dans le dépôt est une affirmation, avec son fichier et sa ligne : au
commit `ec1745e3` pour les §2 à §4 (RSM5), au commit `7a74a120` pour les §1 et §5, qui gardent les lignes de
leur constat. Un chemin sans dossier est dans `glorfindel/` (`reassert*.py`, `orphans.py`) ou
dans `glorfindel/providers/azure/` (`verify.py`, `verify_block.py`, `quarantine.py`, `perimeter.py`,
`nsg.py`, `gone.py`, `isolation.py`, `blocks.py`) ; `response/state.py` est `glorfindel/response/state.py` ; `inv:` renvoie à `tests/unit/test_invariants.py`. Cinq comportements ont été mesurés sur le faux Azure par une sonde
temporaire, hors du commit (§2.4) : le texte cité est celui que la passe a écrit. Le reste est une
hypothèse, et le texte le dit. Aucun appel à Azure ni au modèle. Seule exception à ces commits : les renvois
vers `nsg.py`, recalés sur `main` à `04e58c87` (16/12, DOC24), le nom de la fonction d'abord, et ceux
vers `perimeter.py`, recalés le 28/12 (N1228b, #2206), avec toute la ligne « lecture impossible » du §3.6 ; les lectures
d'adresses (`_names_every`, `_side_covers`, `_side_is_any`, `_prefix_covers`) sont depuis dans
`glorfindel/providers/azure/nsg_addresses.py`.

---

## 0. En bref

- **Trois gestes.** La réaffirmation **repose** ce qui a disparu, une fois par tenue, hors `human_only`.
  Elle **dit** ce qui a changé : une carte par épisode et par sorte, sa marque posée après la carte. Elle
  **laisse** le reste : ce qu'une opération tient, ce qu'on ne sait pas lire, ce qu'un tiers a écrit.
- **Quatre objets, dix situations** : la table du §3. Le code est cohérent, mais au 21/11 sa sémantique
  n'était écrite nulle part en un seul endroit. Elle tenait dans cinq paragraphes de `docs/glorfindel.md`
  (29 Ko, plus de trente lots nommés), six modules et les docstrings de la machine. Depuis RSM5 (27/11),
  ces paragraphes sont dans `docs/historique.md` et la table est la référence.
- **Les trois défauts d'oracle sûrs de la période ont la même forme.** L'oracle redéfinissait un mot que
  le code tranchait déjà autrement : « la levée est finie » (I9A), « le périmètre coupe » (I3X), « la
  tenue est contournée » (L1V). Un quatrième, L1Nc (« une règle a disparu depuis l'acquittement »), a été
  re-mesuré le 22/11 (§1.1) : son récit (« le produit dit le contournement ») était faux, sur la nuit comme
  sur sa séquence figée, et Q2 renverse sa règle (RSM2a). Les deux défauts du produit (L1N,
  L1Nd) relèvent de la règle de lecture d'A0 : une règle dite partie sans avoir été lue. Le §2.3 définit
  ces mots.
- **Les écarts restants** (§5) :
  - « disparue » a quatre définitions dans l'oracle, et aucune n'est celle du code ;
  - les exemptions de L1 lisent les marques du code (A0) — fait par RSM2b, 27/11 : du journal du test ;
  - `_attacker_flows` lisait les seules sondes — fait par I3Xb, 27/11 : chaque voie vers l'attaquant ;
    l'oracle d'une isolation (`_open`) lit encore les sondes (E10, I3Xc) ;
  - la disparition d'une isolation n'est jugée que dans deux règles composées ;
  - une isolation dite ne se redit pas quand elle empire ;
  - un NSG ôté du sous-réseau est dit « autre subnet » (mesuré ; corrigé par RSM3, 24/11) ;
  - rien ne juge ce que la passe dit d'une VM supprimée (mesuré, avec un « de le blocage » ; sa carte à elle et « du blocage » depuis RSM3, 24/11) ;
  - sept situations n'ont aucun invariant.
- **La recommandation** (§6, §7) : cette table devient la référence. L'oracle passe ensuite par un seul
  classement de la tenue, lu dans le monde du test (RSM2), avant tout correctif de produit. Les deux
  changements de produit sont petits : les textes de ce qui n'est plus là (RSM3) et, si Jonathan le
  choisit, l'isolation redite quand elle empire (RSM4).

---

## 1. Le constat

### 1.1 Les contre-exemples des nuits, du 10 au 20/11

La revue en compte huit distincts. Ils tiennent dans sept issues, et #795 en porte trois causes, sur deux
nuits.

| Lot (issue) | Nuit | Propriété | La réaffirmation ? | Défaut | Ce qui a changé |
|---|---|---|---|---|---|
| AWS1b (#708) | 10/11, macOS | I3, une levée sur le faux AWS | non | oracle | une origine que plus rien ne tient n'est plus une fausse alarme ; l'excuse bornée au moment où les tags ont été perdus (#713) |
| I3N (#746) | 12/11, macOS | I3, la réponse de `block_perimeter` | non (la vérification d'un blocage, que la passe lit aussi) | produit | un blocage de périmètre interrompu par un 429 dit ses cartes non lues, jamais ouverte une carte qu'un autre périmètre coupe (#751) ; même famille : I3Q (#776), I3W (#781), N1228b (#2206) |
| L1N (#795) | 13/11, ubuntu et macOS | L1 | oui | produit | un blocage dit disparu parce que son NSG ne gouverne plus la carte est relu là, pour `rules_seen` seulement : ses règles supprimées après l'acquittement sont dites de nouveau (#796 ; #809 en fige deux placements) |
| L1Nc (#795) | 15/11, ubuntu | L1 | oui | oracle, **sa règle renversée par Q2** (RSM2a) | `_ack_holds` jugeait l'acquittement sur les octets des règles ; L1Nc l'a fait tenir tant qu'aucune règle vue présente n'a disparu (#843). Re-mesurée le 22/11 (plus bas) : la deny de la nuit visait déjà une ancienne adresse, partie avant l'acquittement ; RSM2a lit la tenue par son contenu, et une deny retournée est partie |
| L1Nd (#795) | 15/11, macOS | L1 | oui | produit | derrière une quarantaine qu'on ne sait pas juger, les règles du blocage hors de la carte sont lues ; parties, le blocage est dit disparu, la carte laissée inconnue (#866) |
| I9A (#823) | 14/11, ubuntu | I9 | oui | oracle | le journal du test ne finissait une levée que sur une isolation qui avait écrit sur Azure ; il la finit aussi sur une isolation qui a écrit l'état de la VM (#825) |
| I3X (#824) | 14/11, macOS | I3, une carte de la réaffirmation | oui | oracle | `_perimeter_cuts` jugeait « coupée sur tous les ports » sur des sondes toutes TCP ; il lit chaque voie vers l'attaquant (`ATTACKER_WAYS`) (#826) |
| L1V (#864) | 16/11, ubuntu | L1, un contournement | oui | oracle | `_bypass_comes_back` comptait tout flux qu'ouvre l'allow ; il ne compte plus que ceux que les denies de la tenue ferment (#865) |
| SEC-Hb (#947) | 18 et 19/11 | I7 | non | produit (le message) et oracle | le refus de SEC-H donne une sortie qui existe ; l'oracle d'I7 la suit, et un second oracle (I3 d'un déblocage) est corrigé (#948) |

Compté par issue, comme la revue : la réaffirmation en touche quatre (L1N, I9A, I3X, L1V), dont trois
défauts d'oracle. Compté par cause : six, dont trois d'oracle sûrs (I9A, I3X, L1V), deux du produit (L1N,
L1Nd), et L1Nc, d'oracle aussi, re-mesurée le 22/11.

**L1Nc, à re-mesurer.** Son lot l'a classé défaut d'oracle : le produit aurait dit le retournement par sa
carte « contourné », et l'ancien oracle, qui comparait les octets, aurait réclamé à tort une seconde carte
« a disparu » (`preuves.md`, « L'oracle précisé, cette fois (L1Nc, #795) » ; `CHANGELOG.md`, [0.6.0]). La
relecture de cette note a rejoué sa séquence figée sur `7a74a120`, et la sonde de la note l'a refait, à
l'identique : `_l1nc_block_perimeter_gone_acknowledged`, puis la deny de `db-nic-1` retournée, puis une
passe en `human_only`. Le produit écrit alors **une nouvelle carte « a disparu »**, qui nomme la deny
retournée avec la paire de périmètre (« … a disparu d'Azure (glorfindel-block-…-db--01-1226…,
glorfindel-block-192-31-196-7, glorfindel-block-192-31-196-7-out) — l'IP n'est plus bloquée sur db-nic-0,
db-nic-1 »). La carte « contourné » de la même passe porte sur `allow-https` (priorité 100, `nsg-subnet`),
une règle d'un tiers, pas sur notre deny retournée. Sur cette séquence, aujourd'hui, le récit ne tient donc
pas, et l'ancien oracle passerait. Deux lectures restent ouvertes, et aucune n'est mesurée :
- la nuit du 15/11 tirait un autre chemin que la séquence figée, sur lequel le produit se taisait ; ou le
  produit a changé depuis (L1Nd, #866, fusionné le lendemain, touche la même vérification). La graine est
  à rejouer sur 7a049aca (L1Nc) et sur `main` ;
- le code et l'oracle ne lisent pas le même mot : pour le code, une deny retournée entre dans ce qui est
  parti, par son nom (§1.2) ; pour `_ack_holds` depuis L1Nc, elle n'a pas disparu (E1, Q2).

**L1Nc, re-mesurée (RSM2a, 22/11).** La nuit du 15/11 (run 43706627533, ubuntu,
`EREGION_HYPOTHESIS_SEED=733034525`, 10 000 exemples) a été rejouée pas à pas, telle qu'Hypothesis l'a
imprimée : 29 pas, chaque `@invariant` après chaque pas, par une sonde hors du commit, sur b5c10b29 (le code
de la nuit), sur 7a049aca (L1Nc) et sur `main` (199dc806). Entre les trois, seuls les noms des règles
changent (la marque de carte de SEC-H, 128 bits) : la sonde les retrouve par leur carte et leur sens.
- Sur b5c10b29, L1 échoue au pas 29, comme la nuit.
- Sur 7a049aca et sur `main`, le même chemin, les mêmes cartes, et L1 tient. La dernière passe n'écrit rien
  sur Db--01, et ce n'est pas un contournement qui la fait taire : la seule carte « contourné » en attente
  vise `allow-ssh` (priorité 100, `nsg-db-nic-1`), une règle d'un tiers, écrite au pas 18. La deny retournée
  au pas 29 visait déjà une ancienne adresse. Au pas 22, la seconde IP de db-nic-1 est passée de 10.0.0.8 à
  10.0.0.20, et 10.0.0.8 à une VM neuve (batch). La carte du pas 23 disait donc déjà db-nic-1 parti
  (« a disparu d'Azure une deuxième fois (…, …-db--01-…, …-out, …) — l'IP n'est plus bloquée sur db-nic-0,
  db-nic-1 »), et l'opérateur l'a acquittée au pas 27. Retourner cette deny n'ajoute rien à ce qui est
  parti : le produit se tait, à juste titre. L'oracle d'avant L1Nc comparait les octets, et lisait une
  règle « présente » à l'acquittement qui avait changé.
- La séquence figée de L1Nc, construite à la main, n'est pas ce chemin : la deny y est en vigueur à
  l'acquittement. Rejouée sur 7a049aca même, comme sur `main`, la passe écrit une nouvelle carte
  « a disparu » qui la nomme ; sa carte « contourné » vise `allow-https` (`nsg-subnet`), d'un tiers.

Les 29 pas sont figés, tels qu'imprimés, dans `test_the_night_of_15_11_turns_a_deny_already_gone`
(`tests/unit/test_invariant_regressions.py`) : L1 tient, la deny est lue partie à l'acquittement, et la
dernière passe ne dit rien de plus sur Db--01.

*Ce que cela tranche.* Les deux lectures ouvertes tenaient chacune en partie. La nuit tirait un autre
chemin que la séquence figée, et le produit n'a pas changé sur ce point entre 7a049aca et `main`. Le récit
de L1Nc (« le produit dit le contournement ») était faux sur les deux. Avec Q2, le nouvel oracle lit la
deny de la nuit partie dès l'acquittement (ancienne adresse) : la séquence de la nuit passe. Celle de L1Nc
change, l'acquittement rompu et la carte exigée
(`test_a_block_deny_turned_after_an_acknowledged_perimeter_loss_is_said_again`, 22/11).

### 1.2 Ce qu'ils ont en commun

**Les défauts d'oracle.** Chacun a redéfini, dans le test, un mot que le code tranchait déjà. La
dernière ligne est celle de L1Nc, qui se discute (§1.1) : même après son correctif, le code et l'oracle y
lisent le mot autrement.

| Mot | Ce que fait le code | Ce que lisait l'oracle | Contre-exemple |
|---|---|---|---|
| la levée est **finie** | une isolation entière réécrit l'état de la VM sans `releasing_at` ni `release_failed` : la levée est remplacée, la passe suivante tient l'isolation pour la courante (`_held_by_an_operation`, `reassert.py:227-228`, `:259`) | une levée finie seulement par une écriture sur Azure, ou une réponse `isolated` (`inv:1165-1177`, avant I9A) | I9A |
| le périmètre **coupe** | le modèle de la préséance : une allow sortante avant notre `-out` laisse joindre l'attaquant sur tout port et tout protocole | les sondes du faux Azure, toutes TCP, aucune vers l'attaquant sur 22 | I3X |
| la tenue est **contournée** | une allow d'un tiers évaluée avant une deny à nous qui refuse encore, pour les adresses de la carte (`_bypassing`, `_own_bypassing`, `reassert_cards.py:269-282`, `:309-319`) ; une deny qui vise une ancienne adresse ne tient plus rien : la carte est non couverte, la tenue disparue (`verify.py:83-84`, `:88-105`) ; une autre carte de la VM, sa paire entière contournée, est dite contournée à côté (INV15, `_held_precedence`, `verify.py:149-186`) | tout flux qu'ouvre l'allow, quoi qui le fermait (`_bypass_comes_back`, avant L1V) | L1V |
| une règle a **disparu** depuis l'acquittement | `_worse` (`reassert_said.py`) a trois clauses. **Par le nom** : une règle nouvellement dans ce qui est parti (`set(now["gone"]) - set(said.get("gone") or [])`) ; une deny retournée y entre, `altered` (`_block_pair_state`, `verify_block.py`). **Par la signature** : une règle lue à la carte puis absente (`rules_seen`, `_read_both`). **Par NSG** (INV3) : une règle lue partie sur son propre NSG, que la carte ne disait pas partie (`rules_gone`, noté par `_block_pair_state` — le côté présent mais retourné d'une paire à côté d'un côté absent compris, `altered_sides` —, gardé en `gone_at`) : une entrée fusionnée nomme une même règle sur deux NSG. Une carte d'avant INV3, sans `gone_at`, est lue par les noms seuls, jamais « rien de parti par NSG » | avant L1Nc, les octets des règles (`_block_rules_now(vm) != seen`) ; de L1Nc à RSM2a, la seule présence : une deny retournée n'avait pas disparu. Depuis RSM2a, le contenu : une règle lue intacte à l'acquittement, partie depuis (Q2) | L1Nc (re-mesurée, renversée) |

**Les défauts du produit.** L1N et L1Nd ont la même forme, et c'est la règle de lecture d'A0 : ce qui n'a
pas été lu n'est ni présent ni absent. L1N disait des règles « parties » sans lire le NSG où elles étaient.
L1Nd ne lisait rien derrière une quarantaine qu'on ne sait pas juger.

**Pourquoi la sémantique s'est éparpillée.** Chaque contre-exemple a eu son lot, et chaque lot a écrit sa
règle là où il la touchait : dans le code (une docstring), dans l'oracle (une autre docstring), dans
`docs/glorfindel.md` (un paragraphe de plus). Aucun lot n'avait pour objet de les tenir ensemble. Quand un
nouveau cas tombait entre deux règles, le code et l'oracle le tranchaient chacun de son côté.

---

## 2. La réaffirmation, lue dans le code

### 2.1 Où elle tourne

- **La cadence.** `Housekeeping._reassert` (`watch/housekeeping.py:101-112`) lance une passe toutes les
  `GLORFINDEL_REASSERT_INTERVAL_S` (60 s par défaut, et quand la valeur ne se lit pas : `interval_s`,
  `watch/passes.py:18-25`), dans son propre fil (`Solo`, `watch/passes.py:28-41`), jamais deux à la
  fois (`housekeeping.py:109-110`). Elle ne tourne jamais en dry-run, ni avec un intervalle à 0 ou moins,
  ni avec un connecteur en lecture seule (`housekeeping.py:105`).
- **Le mode.** `_watch_reassert_pass` (`watch/passes.py:44-78`) relit la configuration à chaque passe.
  Illisible, l'autonomie est `None` : alerte seule, jamais une écriture (`:60-67`, U4), dite une fois par
  erreur (`:64-67`). Le mode d'une VM est son mode effectif : la préparation peut la retenir en
  `human_only`, et une autonomie illisible ou qui lève vaut `human_only` (`_mode`, `reassert.py:107-115`).
- **L'ordre d'une passe** (`reassert_pass`, `reassert.py:177-189` ; `_pass`, `:192-200` ; `reassert_active`,
  `:128-174` ; `_whatever_the_state`, `:203-223`) :
  1. les isolations enregistrées, chacune sous le verrou de sa VM, son état relu (`:139-156`) ;
  2. les paires de périmètre à reposer, toutes (le premier temps, `reassert_perimeters.py:53-116`) ;
  3. les blocages, ceux qui tiennent un périmètre d'abord (`_perimeters_first`, `reassert.py:118-125`), puis
     chaque entrée finie (le second temps, `:157-172`) ;
  4. puis, quel que soit l'état local : les fichiers d'état illisibles, les cartes « non vérifiées » et
     « VM supprimée » des tenues levées depuis, les NSG de quarantaine et les règles orphelines (A3), sur
     un seul listage des NSG, et les coupures de sessions (DRN1) (`:210-223`). Sans aucune tenue
     enregistrée, seule cette quatrième étape tourne (`_pass`, `:196-200`).
- **Ce qui est dit** part en file vers le webhook, jamais attendu pendant la passe (JUG2c,
  `reassert.py:185-189`).

### 2.2 Les quatre objets

| Objet | Ce que l'état enregistre | Comment il est relu |
|---|---|---|
| **L'isolation par règles** d'une carte | une paire de deny sur le NSG de la carte ou de son sous-réseau, adressée aux IP de la carte (`placements`) | `verify_isolation` (`providers/azure/verify.py:25-186`), par contenu, pour les adresses actuelles ; la préséance de chaque allow avant |
| **La quarantaine** | la carte porte notre NSG de quarantaine (un par région et par groupe, partagé) | par contenu : nos règles exactement, et l'accès forensique de la configuration (`_quarantine_state`, `providers/azure/quarantine.py:402-431`) ; une quarantaine à l'ancienne forme (le refus entrant à 100, sans accès forensique, avant QPR1) lue intacte, les sources forensiques y coupées, une note au journal (`_legacy_layout`, `:433-437`), réécrite en place à sa prochaine application ; le NSG lui-même relu à chaque passe, que l'état le nomme ou non (`reassert_quarantine.py:46-184`) |
| **Le blocage d'une IP sur une VM** | une paire par carte, sur le NSG qui la gouverne, adressée à ses IP ; le port de la menace | `verify_block_ip` (`providers/azure/verify_block.py:26-362`), carte par carte, pour ses adresses actuelles (L26) ; une carte en quarantaine, par la quarantaine (`:117-150`) |
| **Le blocage de périmètre** | une paire par IP et par sous-réseau, sur le NSG du sous-réseau de la carte primaire, sans adresse de destination ; seul, ou fusionné avec le blocage de la VM (`scoped: false`) | un périmètre seul : la paire lue sur le NSG que nomme l'entrée (`verify_block.py:307-316`) ; illisible, `unverified` ; puis si ce NSG gouverne encore une carte de la VM (`_pair_at_home`, `providers/azure/perimeter.py:334-362`, appelé `verify_block.py:318-320`), avant son contenu et sa préséance (`:321-332`) ; puis les cartes de la VM hors de ce sous-réseau, chacune demandée à son périmètre (`_off_perimeter`, `perimeter.py:241-258` ; `verify_block.py:333-352`). Une entrée fusionnée : ses cartes lues d'abord, puis si une d'elles est sur le NSG de la paire (`_pair_off`, `perimeter.py:288-322`, appelé `verify_block.py:242`), puis la paire (`:243-257`), son contenu, puis, entière, sa préséance par la même lecture que le périmètre seul (`_pair_precedence`, `perimeter.py:176-200`), dite à part du verdict de la VM (`perimeter_bypassed`, `perimeter_precedence_unknown` ; `_pair_precedence_said`, `perimeter.py`, ISO12, R-B18). Cette lecture suit les flux (ISO12c) : une allow qu'un refus du client coupe déjà avant elle, ou tournée vers aucune adresse du sous-réseau protégé (`_in_subnet`), ne contourne pas ; ses plages illisibles, ou la priorité du `-out` illisible : inconnue, jamais tenue |

### 2.3 Les mots

| Mot | Ce qu'il veut dire dans le code |
|---|---|
| **tenue** | ce que Glorfindel a posé et que l'état local enregistre : une isolation, un blocage |
| **intacte** | relue par son contenu, pour les adresses actuelles de la carte, sur un NSG qui la gouverne, rien avant elle qui laisse passer : `verified: True` |
| **disparue** | une règle de la tenue absente ; ou présente mais qui ne refuse plus ce qu'elle doit : retournée, rétrécie, visant une adresse que la carte n'a plus (`altered`, `_block_pair_state`, `verify_block.py:433-447`, « put back like missing », `:178`) — rétrécie à des ports source, ou un côté fait groupe de sécurité d'application, étiquette ou sans préfixe, compris : nos refus se lisent strictement, tous les ports source et des adresses explicites, et un groupe laisse la preuve indéterminée, lue non tenue (ISO5, R-D17, R-D18 ; `_deny_isolates`, `nsg.py:352-366` ; `_names_every`, `nsg_addresses.py:241-254` ; `_deny_blocks`, `nsg.py:391-405`) ; ou posée sur un NSG qui ne gouverne plus la carte (`verify_block.py:161-169`), et, pour une paire de périmètre, sur un NSG qui ne gouverne plus aucune carte de la VM, quel que soit son contenu (`perimeter_off`, RSM3, `perimeter.py:288-322`, `:334-362`) ; ou une carte sans rien de la tenue (`uncovered_nics`) ; les règles de sa paire qui manquent au NSG qui la gouverne sont dites avec elle (`missing_rules`, INV17, `verify.py:94-99`) : un refus tourné vers un groupe, puis la paire ôtée, est une disparition de plus, redite (`_iso_gone`, `reassert_cards.py:184-186`) ; une carte sous notre quarantaine altérée aussi, pour une paire que l'état enregistre dans ce NSG même — écrite quand son tag était ôté, lu comme le NSG de la carte (N1220c, `_recorded_gone`) ; les refus propres de la quarantaine restent lus par leur contenu (`quarantine_altered`), jamais dits partis. Une deny à notre nom retournée en autorisation est une disparition **pour son placement** (mesuré, §2.4 M4, et sur la séquence de L1Nc, §1.1). Deux nuances, lues et non mesurées : `_shadowing_rules` tient une allow « nommée comme les nôtres » pour la règle d'un tiers (`providers/azure/nsg.py:73-74`), donc la deny retournée peut aussi contourner une autre de nos denies placée derrière elle ; et sur une carte où un autre placement tient, elle n'est pas dite partie du tout (le `break` de `verify_block.py:189-200`) |
| **contournée** | la tenue intacte, mais une règle **d'un tiers**, évaluée avant elle, laisse passer (`shadowed_by`) ; pour un blocage, seulement ce qui laisse passer la menace (le port de la menace, ou une sortie vers l'IP : `threat_port_open`), le reste est de l'exposition, non dite (`_bypassing`, `reassert_cards.py:269-282`). Une paire de périmètre sur un NSG ôté du sous-réseau n'est jamais contournée : « contourné » suppose la tenue intacte (`_own_bypassing`, `:311-313`, RSM3). La paire de périmètre d'une entrée fusionnée contournée (`perimeter_bypassed`) l'est aussi : sa carte dit le périmètre contourné et les autres VM du sous-réseau atteintes, la VM elle-même encore bloquée par ses propres règles quand elle l'est (ISO12, R-B18). Le blocage de la VM et la paire sont lus chacun de son côté (`_own_bypassing`, `_perimeter_bypassing`), jamais une liste coupée en deux : sur un seul NSG de sous-réseau, une même allow avant les deux, la carte dit la VM atteinte, nommée, et le périmètre contourné ; l'allow ne compte qu'une fois dans l'identifiant de la carte. La carte suit l'état des deux côtés (ISO12c) : sa forme (`said_shape` : la VM contournée ou non, le périmètre contourné ou non, la VM tenue ou non) est gardée sur la carte ; un côté qui bouge sous le même identifiant rafraîchit son texte, une seule carte ouverte, rien d'écrit vers Azure ; une carte d'avant ISO12c en attente reçoit sa forme sans être redite, une acquittée reste telle quelle. Ses valeurs du dehors passent par `terminal.one_line` (un saut de ligne dans un nom ne forge pas une ligne). Le côté du périmètre inconnu (`perimeter_precedence_unknown` sans contournement prouvé : les plages du sous-réseau illisibles, un 429, ou la priorité du `-out` illisible) se lit comme sous `verified: None` (relecture r1 d'ISO12c, `_perimeter_unknown`, `:293-299`, le garde `:357-358`) : la carte en attente n'est pas fermée (jamais « No longer bypassed: Glorfindel's deny holds again » sur un 429) ; une carte qui disait la VM atteinte et le périmètre contourné, la VM toujours atteinte, reste telle quelle (`_says_both`, `:302-306`) ; une carte qui disait la VM tenue suit la VM. Sous `verified: None` (la VM elle-même ne se lit pas), un contournement **certain** du périmètre (`perimeter_bypassed`) est dit sur la carte « unverified » déjà écrite, par une phrase de plus : « The perimeter pair on <NSG> is bypassed: the other VMs of the subnet are reached. » (ISO12b, #1830, décision de Jonathan du 07/12, Q16 A ; `_perimeter_said_unverified`, `say_unverified`) ; jamais sur un « peut-être » (`perimeter_precedence_unknown`) ; aucune carte de plus, rien d'écrit ; la carte en attente gagne ou perd la phrase quand le périmètre vient ou part (`unverified_perimeter`), son erreur gardée. **Reste** : `perimeter_precedence_unknown` n'a pas de carte neuve, et une carte ouverte n'est pas fermée ; une carte « unverified » acquittée reste muette jusqu'à ce que la vérification repasse, même quand le périmètre est contourné depuis |
| **inconnue** | une lecture a échoué, ou la configuration ne permet pas de juger (`verified: None`) : jamais présente, jamais absente, nommée (A0) |
| **tenue par une opération** | une levée ou un déblocage qui a noté son intention (`releasing_at`, `unblocking_at`), qui a échoué (`release_failed`, `unblock_failed`), une écriture que le fournisseur a dite partielle (`partial`), ou le verrou de la VM pris par un autre écrivain |
| **épisode** | une disparition, de sa première carte jusqu'à ce que la tenue relue tienne de nouveau, ou qu'une écriture de Glorfindel la réécrive (L1O, L1Q, L1G, L1W) |

### 2.4 Ce qui a été mesuré

Une sonde temporaire, hors du commit, a joué la machine (`IsolationMachine`, le monde de `_net`,
`invariant_env`, donc hermétique) le 21/11, sur `7a74a120`. La sonde modifiait parfois le monde sans
passer par les règles de la machine : ses fins de séquence (la levée de tout) ne valent rien. Seules les
cartes et les écritures de la passe sont lues.

| | Cas | Écritures | Ce que la passe a dit |
|---|---|---|---|
| M1 | une isolation (par règles, ou en quarantaine), la VM supprimée, deux passes, les deux modes | aucune | `unverified` : « La vérification de l'isolation de web échoue ((ResourceNotFound) virtualMachines/web was not found.) : tant qu'elle échoue, la réaffirmation ne sait pas s'il tient encore — rien n'est reposé ni levé. » Par règles, en plus : une carte `orphan_rule` pour sa paire (« laissée par une carte qui n'existe plus … Gardée : ne coupe aucune carte vivante »). Cette carte ne vient que parce que la machine supprime la VM avec ses cartes réseau (`_delete_vm`) ; sur Azure, supprimer une VM laisse sa carte réseau par défaut, et la paire n'est alors pas orpheline |
| M2 | un blocage, la VM supprimée, ses règles en place | aucune | `unverified` : « La vérification de le blocage de 192.31.196.7 sur web échoue (blocage non vérifiable : cartes illisibles ((ResourceNotFound) …)) … » ; et la carte `orphan_rule`, à la même condition que M1 (la carte réseau supprimée avec la VM) |
| M3 | le même, ses règles parties | aucune | en `human_only` : « Le blocage de … sur web a disparu d'Azure (…) — on ne sait pas si l'IP est encore bloquée : cartes illisibles … » ; hors de lui : « … a disparu d'Azure ; le reposer a échoué : (ResourceNotFound) virtualMachines/web was not found. » |
| M4 | un blocage, sa deny d'entrée (à notre nom, visant l'adresse de la carte) retournée en autorisation | `human_only` : aucune ; hors : les deux règles réécrites | en `human_only` : « … a disparu d'Azure (glorfindel-block-…) — l'IP n'est plus bloquée sur web-nic. Glorfindel ne le repose pas … » ; hors : « … avait disparu d'Azure : reposé une fois. » Aucune carte de contournement |
| M5 | un blocage de périmètre, puis le NSG ôté du sous-réseau | aucune | les deux modes : « Le blocage de périmètre de … ne couvre pas web-nic de web : non couverte(s) depuis le blocage (autre subnet), l'IP les atteint. Bloquer aussi la VM (scope vm) : … » |

---

## 3. La sémantique, en tables

### 3.1 Les règles communes

| | Règle | Où |
|---|---|---|
| R1 | **Lire avant d'écrire**, sous le verrou de la VM, l'état relu : une levée en cours finit d'abord, et son état effacé dit qu'il n'y a rien à reposer. Le verrou pris plus de 30 s : la VM est sautée et relue à la passe suivante | `reassert.py:139-152`, `:226` ; `reassert_perimeters.py:69-75` |
| R2 | **N'écrire que ce qui manque, et que ce qui est à nous** : jamais la règle d'un tiers (I2), jamais pour une VM sans état (I5), jamais en `human_only` (le mode effectif), jamais ce qui est contourné ou inconnu | `reassert.py:286-309`, `:438-460` ; `reassert_cards.py:322-326` |
| R3 | **Une fois par tenue.** Une repose écrite pose `reasserted_at`, que la tenue revienne entière ou non. La disparition suivante est dite « une deuxième fois », sans écriture. Une nouvelle isolation ou un nouveau blocage écrits en entier effacent la marque (L1Q). Une repose qui a échoué ne compte pas : elle est retentée une fois après un redémarrage. Une paire de périmètre retenue faute de lecture de l'endroit où elle se reposerait est **reportée, pas dépensée** : les règles de la VM reposées une fois, la paire seule l'est une fois à la première passe qui la lit, sur son propre NSG (RSM3, §3.6). Y compris quand rien n'a été écrit (RSM6) : la paire reportée est marquée aussi, et rien n'est dépensé ; une entrée fusionnée dont les règles de la VM ont échoué les reçoit avec la paire, une fois. **Tant que la cause est une lecture refusée** (`PairUnread`), la paire reste reportée (décision de Jonathan du 27/11, RSM6) : une lecture par passe, rien d'écrit tant qu'on ne sait pas où, une seule repose sur son propre NSG dès que la lecture passe, les règles de la VM jamais réécrites entre-temps ; sa carte mise à jour, jamais une neuve à chaque passe. Une autre cause d'échec à l'essai (l'écriture refusée, un autre NSG) le dépense : essayé une fois | `reassert.py:296`, `:315-316`, `:451`, `:510-517` ; `reassert_gone.py:63-82` ; RSM6 : `reassert.py:487`, `:502`, `:522-525`, `:561-578` ; `reassert_gone.py:80-113` ; `reassert_perimeters.py:94-101` |
| R4 | **Relire après écrire.** « Reposée une fois » ou « reposé une fois » seulement si la relecture tient entière et que le fournisseur n'a rien dit de partiel ; sinon la carte dit ce qui ne tient pas et ne promet rien (RW1–RW3). Une relecture qui tient par la paire d'une carte posée sur un NSG au nom de notre quarantaine sans notre tag ne tient pas entière : ses deny de DNS et d'IMDS ne sont pas jugés (N1220a, §3.4) | `reassert.py:322-339`, `:518-545` ; N1220a : `reassert.py:736-740`, `verify.py:138-147` |
| R5 | **Une carte par épisode et par sorte.** La marque est posée après la carte (L1F). Une nouvelle carte ferme l'ancienne dans la même écriture (L1A). La passe se tait sur une marque seulement si sa carte attend, ou si le dernier mot sur ce changement est celui de l'opérateur, et, pour une disparition, si ce processus a vu l'épisode ouvert (L2Q, L2C). Après un redémarrage, elle redit une fois. Un blocage dit est redit s'il empire ; une isolation, non (§5, E6) | `reassert_cards.py:135-157`, `:257-266` ; `reassert_said.py:87-99`, `:170-184` |
| R6 | **Un inconnu n'est ni présent ni absent** (A0) : ce qui n'a pas été lu n'est jamais dit parti, ni tenu, ni « plus bloqué ». Il est dit inconnu, et nommé | `verify_block.py:132-166`, `:266-276` ; `reassert_said.py:39-47` |
| R7 | **L'id d'une carte est en minuscules**, et toute recherche se fait sans casse (I3C) | `reassert.py:48-57` ; `reassert_cards.py:33-42` |
| R8 | **Une passe ne s'arrête pas** sur un état qu'elle ne peut pas écrire (« état local non écrit »), ni sur une carte qu'elle ne peut pas écrire : elle passe à la VM suivante | `reassert.py:153-156`, `:171-172` ; `reassert_cards.py:230-239`, `:418-429` |

### 3.2 Ce qui est dit, et sur quelle carte

| Ce qui est dit | `escalation_type` | `action` | Id de la carte | Elle se ferme | Où |
|---|---|---|---|---|---|
| une disparition ; une levée ou un déblocage interrompus ; une carte que le périmètre ne couvre pas | `verification_failed` | `isolate_vm`, `block_suspicious_ip` | `reassert-<vm>-<hash>[-<ip>]` | remplacée par la suivante de la même tenue ; acquittée | `reassert.py:48-85` |
| un contournement | `bypassed` | `review_bypass` | `reassert-bypass-{iso,block}-…-<empreinte des allows>` | quand la deny tient de nouveau ; un autre contournement la remplace | `reassert_cards.py:322-409` |
| une vérification qui échoue ou ne conclut pas | `unverified` | `review_unverified` | `reassert-unverified-…` | quand elle repasse, quand la tenue n'est plus enregistrée, ou quand la carte `vm_gone` de la tenue s'écrit | `reassert_cards.py:432-529` ; `reassert_gone.py:149-151` |
| les règles qu'un blocage a laissées, qui visent une autre adresse (I4A) | `rule_left` | `review_left_rule` | `reassert-left-…-<empreinte>` | un autre ensemble la remplace | `reassert_cards.py:536-579` |
| un état local illisible | `state_unreadable` | `repair_local_state` | `state-unreadable-<empreinte>` | quand tout se lit | `reassert_cards.py:607-664` |
| une VM sautée `GLORFINDEL_REASSERT_SKIPS_SAID` passes de suite (5 par défaut), son verrou tenu (SEC-H) | `verification_failed` | `reassert_skipped` | `reassert-busy-…` | à la fin de la première passe qui relit la VM, même après un redémarrage : la carte est lue dans le magasin des cartes, plus dans le compte en mémoire ; quand la VM n'est plus enregistrée (levée ou débloquée pendant qu'elle était sautée), sauf tant qu'un état ne se lit pas (SEC4b) ; jamais tant que la VM reste sautée. « Levée » se lit dans ce qui est enregistré (`active_isolations`, `active_blocks`, comme `gone_released`), jamais de « ni relue ni sautée » : un verrou qui lève une `OSError` (« état local non écrit ») laisse la VM ni relue ni sautée, toujours enregistrée, et sa carte en attente (relecture de RSM6). Les cartes sont relues dans le magasin à la fin de la passe (`new_pass`), pas dans le cache de la passe : une carte acquittée pendant la passe n'est jamais refermée par-dessus la note de l'opérateur. Une suite de passes sautées que la passe ne continue pas est finie : la VM ré-isolée plus tard compte de nouveau depuis un (RSM6). **Limite** : une passe coupée par une exception autre qu'une `OSError` n'arrive pas à `settle` ; ses cartes se règlent à la passe suivante, une passe en retard, du côté sûr (jamais fermées trop tôt). Avant RSM6, la carte d'avant un redémarrage, ou d'une VM levée, restait en attente jusqu'à l'acquittement | `reassert_skipped.py:26-121` ; RSM6 : `reassert_skipped.py:82-121` (`_held`, `settle`), `reassert.py:179`, `:206` |
| un NSG de quarantaine altéré qui porte des cartes | `quarantine_altered` | `restore_quarantine_nsg` | `reassert-quarantine-<hash>-<changement>` | entier, vide, ou disparu (relu par son id) | `reassert_quarantine.py:117-184` |
| une paire de périmètre sur un NSG qui ne gouverne plus aucune carte de la VM (RSM3) | `perimeter_off` | `block_suspicious_ip` | `reassert-off-<vm>-<hash>-<ip>` | quand la paire est relue sur le NSG du sous-réseau, sa marque posée ou non ; sa marque (`perimeter_off_said`) part quand le blocage est réécrit entier, un nouvel épisode, mais la repose des règles de la VM par la réaffirmation la remet : elle laisse la paire où elle est (REL068b et sa relecture) | `reassert_gone.py:188-237` (`say_perimeter_off`) ; `response/state.py:359-363` ; `reassert.py:491-509` (`_rewrite_block`) |
| une VM supprimée dont une isolation ou un blocage est enregistré (Q6, RSM3) | `vm_gone` | `review_gone_vm` | `reassert-gone-{iso,block}-…` | à la levée ou au déblocage ; fermée par l'opérateur, elle ne revient pas tant que la tenue est enregistrée | `reassert_gone.py:141-185` (`say_vm_gone`, `gone_released`) |
| une règle orpheline (U1, A3) | `orphan_rule` | `remove_orphan_rule` | `orphan-…` | quand elle n'est plus orpheline | `orphans.py:1-21`, `:333-386` (écriture), `:416-421` (fermeture) ; `orphan_replaced.py` (les cartes à remplacer, U1O et I5Q, ISO33) |
| un blocage tenu dont l'adresse est devenue protégée depuis (`never_block`, le réseau du client ; ISO9, R-B06) : jamais levé seul par la protection, sans bouton, la levée à la main dite ; un blocage de la zone exposée (SEC2c) garde son expiration, et sa carte dit son échéance lue dans l'entrée, ou « à la prochaine passe » quand elle ne se lit pas (ISO9b, #1701) | `protected_block` | `none` | `protected-block-<hash>-<ip>` | un autre fait (une autre plage, une autre couche) la remplace ; l'expiration de la zone exposée la ferme, encore en attente, avec sa raison (l'échéance atteinte, ou l'adresse passée à une autre VM), et la carte de la levée le dit (`exposed_blocks._said_lifted`, ISO9b) ; sinon l'humain qui l'acquitte : la levée à la main (`glorfindel unblock`) ne la ferme pas, aucune carte ne se ferme au déblocage (`cli.py:390`), seule sa marque (`protected_said`) part avec l'entrée du blocage ; la marque part aussi quand l'adresse n'est plus protégée, la carte restant à acquitter ; une carte acquittée n'est jamais rouverte | `reassert_protected.py` (`Reading.judge`, `_record`, `_lift_words`) ; `reassert.py` (`reassert_active`) ; `exposed_blocks.py` (`_protected_closed`) |
| la règle des ports d'une probation partie, et non reposée (en `human_only`, déjà reposée une fois, ou sa repose refusée) (LEV4, #690) | `verification_failed` | (aucune) | `reassert-probation-<vm>-<hash>` | à la fin de la probation, ou acquittée ; dite une fois par probation (`ports_rule.alerted_at`) ; une repose refusée laisse sa règle `held`, relue et dite comme une `placed` (PRB3) | `reassert_probation.py:108-120` |

Le rapport de la passe (ce que la watch affiche) porte un `outcome` par tenue : `reapplied`, `partial`,
`failed`, `escalated`, `bypassed`, `unverified`, `skipped`, `protected` (ISO9, R-B06), et `quarantine_unowned`
(QUN1 : une isolation tenue sur un NSG au nom de notre quarantaine sans notre tag, dite une fois par liste). Un même blocage
peut porter deux lignes : celle de sa vérification, puis celle de son adresse devenue protégée (ISO9b). La watch
affiche chaque ligne en « reassert <sorte> <VM>[ <adresse>] → <outcome> » ; pour `quarantine_unowned`, que nulle
carte ne porte, elle affiche aussi, sur la ligne d'en dessous, la phrase de la ligne (`detail`), échappée : elle
nomme ce qu'Azure a nommé, une carte et son NSG (`watch/passes.py:81-93`, `_reassert_row_said`).

### 3.3 L'isolation par règles d'une carte

| Situation | Geste | Ce qui est dit | Pourquoi | Où |
|---|---|---|---|---|
| intacte | laisse | rien ; `verified_at` noté, la marque de dérive ôtée ; une carte de contournement ou « non vérifiée » en attente se ferme. Tenue par sa paire sur un NSG au nom de notre quarantaine sans notre tag (`quarantine_unowned`, §3.4) : la liste gardée dans l'état (`quarantine_unowned`), dite au rapport une fois tant qu'elle ne change pas (comparée sans ordre ; une valeur qui n'est pas une liste, dans la vérification ou l'état, n'en est aucune), jamais une carte, rien reposé (QUN1, #2120). La watch affiche « reassert isolation X → quarantine_unowned », puis en dessous, échappée : « The isolation of X holds by its rules; web-nic (nsg-glorfindel-quarantine-…): on an NSG named as Glorfindel's quarantine but without its tag managed-by: glorfindel, its denies of Azure's DNS and IMDS not judged. » | elle tient ; ses deny de DNS et d'IMDS ne sont pas jugés, une note seulement | `reassert.py:319-326`, `:705-725` (`_unowned_kept`) ; `watch/passes.py:81-93` ; `reassert_cards.py:359-364`, `:505-511` |
| disparue, la première fois, hors `human_only` | **repose** (`isolate_vm`), puis relit | « L'isolation de X avait disparu d'Azure (modification hors Glorfindel) : reposée une fois. Si elle disparaît encore, Glorfindel alertera sans la reposer. » Relue sans tenir : « … reposée, elle ne tient pas en entier : … » (`partial`). En échec : « … la reposer a échoué : … » | R3, R4 | `reassert.py:310-351` |
| disparue, en `human_only` ou déjà reposée | dit | « L'isolation de X a disparu d'Azure (règles ou NSG de quarantaine retirés) [une deuxième fois (déjà reposée le …)] — la VM n'est plus isolée. … Glorfindel ne les repose pas », et qui a écrit la carte (journal d'activité) | R2, R3 | `reassert.py:295-309` |
| disparue, déjà dite dans cet épisode | laisse | rien, même si une carte de plus perd son isolation | R5 | `reassert.py:290-294` |
| contournée par une règle du client | laisse | `bypassed`, une fois par changement ; avec des règles parties à côté (L1B, L1C), les deux cartes, et la repose de ce qui manque ; une carte contournée à côté d'une carte non couverte (quarantaine altérée, paire partie) l'est aussi, les deux cartes (INV15) | R2 : la règle d'un tiers n'est jamais retirée | `reassert.py:277` ; `verify.py:88-105`, `:117-131`, `:149-186` |
| une levée en cours, en échec, ou une écriture partielle | laisse | rien ; une levée commencée depuis plus de 30 min : une fois « La levée de l'isolation de X a été interrompue … » ; une isolation `partial` n'est plus relue avant une isolation entière ou une levée, et la carte de sa repose le dit | I9 ; l'opérateur tient la VM | `reassert.py:253-263`, `:636-641` |
| lecture impossible (429, 403, une lecture qui lève) | laisse | `unverified` : « La vérification de l'isolation de X échoue (…) : … rien n'est reposé ni levé », une carte tant que ça dure, son texte suivant la dernière erreur | R6 | `reassert.py:264-274` ; `reassert_cards.py:451-494` |
| NSG partagé (le sous-réseau, un NSG de tier) | comme une isolation seule | comme une isolation seule ; si le refus borné coupe aussi une carte d'un autre VNet à la même adresse (R-A08), la carte de remise en place le redit, lu dans l'état que la remise vient d'écrire, une fois par remise (ISO28) | la paire est adressée aux IP de la carte, réécrite à sa place (I5R), jamais plus bas qu'une allow (I4D) ; le placement inchangé (Q13) | `_scope_to_nic` (`nsg.py:183-191`) ; `isolation.py:131`, `:212` ; `reassert.py:359` ; `response/same_address.py` ; `docs/azure.md`, I5R, I4D |
| NSG détaché ou supprimé | comme « disparue » | comme « disparue » | une deny sur un NSG qui ne gouverne plus la carte ne tient rien : la carte est non couverte | `verify.py:63-84` |
| VM supprimée | laisse | depuis RSM3 (Q6) : sa carte à elle, `vm_gone` (« web n'existe plus sur Azure (VM supprimée) : son isolation … ne peut plus être vérifiée ni remise — rien n'est écrit. La lever : `glorfindel release …` »), fermée à la levée ; la carte « non vérifiée » se ferme ; sa paire, par le balayage des orphelines (M1). Avant : `unverified` (« (ResourceNotFound) … ») | elle ne peut pas être relue ; lue partie sur le 404 de la VM seule (`vm_gone`), jamais sur un 429 (A0) | `reassert.py:265`, `:269-270` ; `reassert_gone.py:122-169` ; `gone.py:36-50` ; `orphans.py` |
| IP réattribuée | comme « disparue » : reposée pour l'adresse actuelle, ou dite | comme « disparue » ; ce que la réécriture laisse parce qu'il vise une autre VM est dit sur la carte (I4B) | la paire visait l'ancienne adresse | `reassert.py:317-318` |

### 3.4 La quarantaine

| Situation | Geste | Ce qui est dit | Pourquoi | Où |
|---|---|---|---|---|
| intacte | laisse | rien ; une carte `quarantine_altered` en attente se ferme (« entier de nouveau ») | elle tient | `verify.py:45-53` ; `reassert_quarantine.py:123-146` |
| altérée ou vidée (une règle à nous retirée, retournée, rétrécie — à des ports source, ou un côté fait groupe, compris : sa signature les lit, ISO5, `nsg.py` `_rule_signature` ; cette signature, aussi l'empreinte des règles d'un blocage dans `rules_seen`, change une fois de forme à la mise à jour : une paire de périmètre dite partie puis tenue de nouveau peut se lire « réécrite » une fois, `_back`, du côté qui en dit plus), la VM a un état | **repose**, par l'isolation de la VM (§3.3), qui réécrit le NSG pour toutes ses cartes | comme une isolation disparue ; le passage par NSG, après les isolations, ne dit plus rien s'il relit le NSG entier. En `human_only`, rien n'est reposé : deux cartes, celle de l'isolation et celle du NSG | la carte en quarantaine altérée est non couverte | `verify.py:77-81` ; `reassert.py:221` |
| altérée, aucun état ne la nomme (état perdu) | laisse | `quarantine_altered` : « Le NSG de quarantaine N ne porte plus les règles de Glorfindel (…) … Glorfindel ne le repose pas seul pour des cartes dont il n'a pas l'état », une carte par NSG et par changement | I5 : sans état, ni la VM ni son mode | `reassert_quarantine.py:160-182` |
| contournée | sans objet | une allow ajoutée dans notre NSG de quarantaine, avant notre dernier refus de son sens (entrant 130, sortant 111 : QPR1), est une **altération** (`_opens_quarantine`), pas un contournement | le NSG n'a que nos règles | `quarantine.py:429-430`, `quarantine_layout.py` |
| détachée de la carte, la VM a un état | comme « disparue » | comme une isolation disparue | la carte nue n'a rien de l'isolation | `verify.py:63-84` |
| sans notre tag `managed-by: glorfindel` (ôté par une politique, un `az tag update --operation replace` ; hors de vue, I1S), la VM a un état | lue comme le NSG propre de la carte : notre paire n'y est pas, la carte non couverte, **repose** par ses règles dans ce NSG (§3.3), puis relit | la relecture tient par la paire, mais nomme la carte et son NSG (`quarantine_unowned`) : `partial`, « … reposée, elle ne tient pas en entier : read again, web-nic-0 (nsg-glorfindel-quarantine-…): on an NSG named as Glorfindel's quarantine but without its tag managed-by: glorfindel, its denies of Azure's DNS and IMDS not judged », jamais « reposée une fois » (N1220a, #2104). Un homonyme du client est dit de même, du côté sûr. Tenue sans repose (la paire déjà là), la passe le dit au rapport une fois par liste (§3.3, « intacte ») ; l'annonce d'une isolation autonome, l'approbation d'un humain et la carte d'une action rejouée par le disjoncteur le disent aussi, dans les mêmes mots (QUN1, #2120) | une paire par règles ne refuse ni DNS ni IMDS (Q15) : sur ce NSG, seuls ses deny de `*` les ferment, et sans notre tag le code ne les juge pas. Avant N1220a, la carte disait « reposée une fois » alors que la VM joignait l'IMDS, le deny d'IMDS de ce NSG retourné (I3, le run Mutants du 20/12, graine 390228638) ; un défaut vu depuis la relecture de RW3 (v0.5.7). **Limite** : la repose écrit encore sa paire dans ce NSG, et ne remet ni le tag ni les deny de la quarantaine. Le groupe configuré changé depuis (`isolation.quarantine_rg`), la repose met la carte dans la quarantaine du nouveau groupe ; l'ancienne n'est jamais écrite comme son original, celui déjà enregistré tient (N1224a, #2197) | `network.py:161` (`_managed_by_glorfindel`) ; `verify.py:138-147` ; `reassert.py:736-740` ; `isolation_note.py:15-25` (QUN1) |
| détachée, aucun état ne la nomme | laisse | **rien** : le NSG ne la porte plus, aucun état ne la nomme | rien ne la lit (§5, E9) | `quarantine.py:431-455` |
| une levée en cours | comme §3.3 | comme §3.3 | l'isolation est tenue par l'opération, quelle que soit sa méthode | `reassert.py:253-263` |
| qu'on ne sait pas juger (la configuration illisible, nos deny intacts : l'accès forensique inconnu) | laisse | l'isolation : `unverified` ; le passage par NSG : sa carte reste, aucune nouvelle | R6 ; le mode est aussi `human_only` | `quarantine.py:410-427` ; `reassert_quarantine.py:123-128` ; `watch/passes.py:60-67` |
| lecture impossible | laisse | le NSG illisible : `unverified`. La liste des NSG en échec : aucune carte de quarantaine ne se ferme. Absent de la liste n'est pas disparu : il est relu par son id ; un 404 ferme la carte, tout le reste la garde ; un NSG d'un autre abonnement garde sa carte, dit une fois au journal (I1S, ISU) | R6 | `reassert_quarantine.py:67-116` |
| partagée par plusieurs VM | repose pour celle qui a un état, ce qui vaut pour toutes ; dit une carte par NSG, toutes ses cartes nommées | | I5 l'admet pour une VM en `human_only` (`_shut_shared`) | `inv:1906-1933` |
| VM supprimée | comme §3.3 | comme §3.3 ; le NSG vide se ferme | | `reassert_quarantine.py:123-128` |
| IP réattribuée | sans objet | | la quarantaine n'est adressée à aucune IP : ses deny vont de `*` à `*` | `quarantine.py:359-371` |
| refusée à la carte (une Azure Policy), l'isolation repliée sur ses règles | repose par ses règles, telles que placées ; le NSG de quarantaine de la région n'est ni lu ni réécrit pour une VM qu'il ne tient pas (ISO34) | le refus, comme à la pose (`quarantine_refused`), dit non retenté tant que l'isolation tient : la réponse (`quarantine_not_retried`, `quarantine_note`), la carte de la repose ; la réserve de préparation garde la date du dernier essai et le dit non retenté par la dernière isolation (la marque reste après une levée, jusqu'à l'isolation suivante) ; son correctif : une fois que l'incident le permet, lever, l'isolation suivante la retente (ISO36) | ses refus réécrits avant l'attache, refusée de nouveau, l'étaient pour personne — à côté d'une VM supprimée qui y était, pour elle (E8, R-D20) ; une politique levée n'est retentée qu'à un isolement après la levée, l'état effacé, jamais par une repose ni par une isolation debout redemandée ; une isolation qu'une levée ou une coupure tient, jamais reposée, la retente quand elle est isolée de nouveau ; un essai refusé de nouveau est daté de nouveau, même quand il suit un refus relu (une carte qui porte déjà notre NSG de quarantaine, ISO36 r1) ; une VM à plusieurs cartes, un refus relu sur l'une et un essai refusé sur l'autre : l'enregistrement est daté de l'essai, la réponse nomme la carte non retentée (limite connue) | `isolation.py:88`, `:102`, `:130`, `:260-261` ; `quarantine_refusal.py:13-27` (`_remember_quarantine_outcome`), `:30-38` (`refused_here`), `:41-46` (`refusal_noted`), `:49-57` (`refusal_said`) ; `readiness.py:172-185`, `:446-454` |

### 3.5 Le blocage d'une IP sur une VM

| Situation | Geste | Ce qui est dit | Pourquoi | Où |
|---|---|---|---|---|
| intact | laisse | rien ; `verified_at` noté, `drift_alerted_at` et `uncovered_said` ôtés (`drift_said` reste, sans effet sans `drift_alerted_at`) ; une carte de contournement, « non vérifiée » ou `perimeter_off` en attente se ferme | il tient | `reassert.py:405-418` ; `reassert_cards.py:359-364` ; `reassert_gone.py:198-209` |
| disparu (absent, retourné, rétréci — à des ports source, ou un côté fait groupe, compris, ISO5 —, visant une ancienne adresse), la première fois, hors `human_only` | **repose** (scope `vm`), puis relit | « Le blocage de IP sur X avait disparu d'Azure : reposé une fois. S'il disparaît encore, Glorfindel alertera sans le reposer. » (mesuré, M4). Sinon « … ses règles réécrites une fois (…), il ne tient pas en entier — … », ou « … le reposer a échoué : … » | R3, R4 | `reassert.py:461-565` |
| disparu, en `human_only` ou déjà reposé | dit | « Le blocage de IP sur X a disparu d'Azure [une deuxième fois] (règles) — » puis, carte par carte : « l'IP n'est plus bloquée sur … », « reste bloquée sur … par la règle de périmètre … », « on ne sait pas si l'IP est encore bloquée sur … » (aussi quand une allow à un groupe de sécurité d'application passe avant le périmètre : ses membres ne sont pas lus ; la carte nomme alors l'allow et le groupe, N1228b) ; « Glorfindel ne le repose pas » | R2, R3, R6 | `reassert.py:451-460` ; `reassert_said.py:16-75` ; `perimeter.py:92-132` (`_perimeter_holds`, `group` ; `_group_words`) |
| disparu, déjà dit | laisse, sauf si c'est pire | rien tant que ce n'est pas pire que la référence (plus bloqué du tout, une règle de plus partie par ce qu'Azure tient, une carte de plus ouverte ou inconnue) et, carte acquittée, qu'aucune de ses règles n'a été réécrite depuis ; sinon une carte nouvelle | R5 | `reassert.py:396-404`, `:442-450` ; `reassert_said.py:87-184` |
| ses règles parties derrière la quarantaine (`held_missing`) | **repose**, ou dit | « … a disparu d'Azure en partie — l'IP reste bloquée … » | avant que la levée n'ouvre la carte (A0) | `verify_block.py:119-131` ; `reassert.py:38-45` |
| contourné par une règle du client | laisse | `bypassed`, pour la menace seulement ; avec des règles parties, les deux cartes | R2 | `verify_block.py:182-200`, `:249-257` |
| un déblocage en cours, en échec, ou partiel | laisse | rien ; commencé depuis plus de 30 min : une fois « Le déblocage de IP sur X a été interrompu … » ; un blocage réécrit en entier efface ces marques (L1B) | l'opérateur tient la VM | `reassert.py:375-387`, `:644-650` |
| la carte en quarantaine, une quarantaine qu'on ne sait pas juger | laisse, ou dit | ses règles hors de la carte sont lues, qu'un autre placement gouverne la carte ou non (L1Nd, INV5) ; parties ou altérées, « a disparu », la carte « on ne sait pas » (L1Nd) — ou, la carte prouvée bloquée par un placement qui la gouverne, « a disparu d'Azure en partie » (`held_missing`, INV5) ; présentes : `unverified`. La paire d'un placement qui la gouverne partie ou contournée : dite partie (`missing_rules`) ou contournée (`shadowed_by`), la carte « on ne sait pas » (« quarantaine illisible »), jamais « n'est plus bloquée » — sauf si un périmètre la tient (INV5b) | R6 | `verify_block.py:142-167`, `:220-223` ; `_stand`, `:87-104` |
| lecture impossible | laisse | des règles illisibles, ou un NSG de sous-réseau illisible (I3N) : `unverified`. Une carte illisible parmi des règles qui manquent : le manque est dit, la carte « on ne sait pas » (I3P) | R6 | `verify_block.py:50-57`, `:151-160`, `:258-265` |
| NSG partagé | comme un blocage seul | comme un blocage seul | la paire est adressée aux IP de la carte (I4) | `_scope_to_nic` (`nsg.py:183-191`) ; `blocks.py:242` |
| NSG détaché | comme « disparu » : reposé sur le NSG qui gouverne maintenant | « … (… ne gouverne plus X) … » ; le NSG détaché est lu quand même, pour `rules_seen` seulement (L1N) | une règle d'un NSG qui ne gouverne plus la carte ne bloque rien | `verify_block.py:161-169` |
| VM supprimée | laisse | depuis RSM3 (Q6) : ses règles en place ou parties, sa carte `vm_gone`, avec `glorfindel unblock …`, fermée au déblocage ; aucune repose tentée. Avant : `unverified` (« La vérification de le blocage … »), ou « le reposer a échoué : (ResourceNotFound) … » (M2, M3). Depuis RSM3b (30/11), la VM est demandée partie dès que la vérification conclut sans avoir lu ses cartes (`nics_unread`) : une règle retournée avant la suppression, la passe disait « contourné » d'une VM qui n'existe plus (la machine, E8). Limite : une entrée d'une ancienne version (une règle, sans placement) n'est pas lue partie. Ses règles qui coupent une VM vivante, donnée une de ses adresses depuis, vont au balayage des orphelines (U1, A3), dans la même passe : retirées, ou réduites aux adresses d'une VM que Glorfindel tient (U1G), sur la carte `orphan_rule` — une écriture qui libère cette VM, jamais une repose ; « rien n'est écrit » de la carte `vm_gone` est celui de la réaffirmation (DEL1) | elle ne peut pas être relue | `reassert.py:404-405` ; `reassert_gone.py:161-178` (`checked`), `:181` (`say_vm_gone`) ; `verify_block.py:50-57` ; `orphans.py:315` ; `providers/azure/narrow.py:49` (`_narrow_rule`) |
| IP réattribuée | comme « disparu », relu pour l'adresse actuelle ; une règle à son nom qui vise désormais une autre VM : laissée | `rule_left` : « Le blocage de IP sur X a laissé telles quelles des règles à son nom qui visent une adresse qui n'est plus celle de X … », une carte par ensemble, jamais une écriture (I4A) | la réécrire changerait les flux de l'autre VM | `reassert_cards.py:536-579` ; `reassert.py:374` |

### 3.6 Le blocage de périmètre

| Situation | Geste | Ce qui est dit | Pourquoi | Où |
|---|---|---|---|---|
| intact | laisse | rien ; une carte hors de ce sous-réseau, qu'un autre de nos périmètres coupe, est tenue (L1Qs) | | `verify_block.py:296-316` |
| la paire disparue | **repose** au premier temps, avant tout blocage de VM, décidé comme le second le déciderait ; marquée `reasserted_at` aussitôt. Le second temps lit l'entrée et la finit : les règles de la VM pour une entrée fusionnée, la relecture, la carte | comme §3.5 ; une paire écrite partielle par une passe coupée : « sa règle de périmètre réécrite à la passe précédente » (RW2) | une paire coupe toutes les VM du sous-réseau : lue avant, une VM était dite ouverte à tort (L1Qr, L1Qs) | `reassert_perimeters.py:24-116` ; `reassert.py:365-373`, `:464-565` |
| la paire réécrite pour une autre VM | finit l'épisode acquitté de l'entrée qui la nomme | ce qui reste parti est reposé, ou dit de nouveau | une paire par IP et par sous-réseau, nommée par toutes les entrées ; le journal de nos écritures de paire le montre quand aucune lecture ne le peut (L1W) | `reassert_said.py:111-167` |
| jamais couverte (une carte de la VM sur un autre sous-réseau) | laisse | une fois par ensemble de cartes : « Le blocage de périmètre de IP ne couvre pas … de X : non couverte(s) depuis le blocage (autre subnet), l'IP les atteint. Bloquer aussi la VM (scope vm) » ; à côté, une carte dont le périmètre est passé par une allow à un groupe : « Whether the IP reaches … is not known », l'allow et le groupe nommés (N1228b) ; sa propre marque | reposer la paire ne couvre rien de plus (RB1). Seulement pour des cartes vraiment sur un autre sous-réseau depuis RSM3 : la paire dont le NSG ne gouverne plus aucune carte de la VM est dite à part (ligne suivante) | `reassert.py:419-437` |
| contourné | laisse | `bypassed` | R2 | `verify_block.py:285-293` |
| la paire levée par le déblocage d'une voisine | comme « disparue », pour l'entrée qui la nomme encore | comme « disparue » | L1Q : la paire est une par IP et par sous-réseau, toutes les entrées de cette IP et de ce sous-réseau la nomment ; seule la vérification de l'entrée dit si elle tient | `verify_block.py:272-277`, `:321-325` ; `reassert_perimeters.py:24-50` |
| lecture impossible | laisse | la paire illisible : `unverified`, jamais « denied for ALL VMs » (I3W). Un périmètre seul dont les cartes de la VM, ou le sous-réseau de l'une, ne se lisent pas : `unverified` (« blocage non vérifiable : cartes illisibles (…) »), avant tout jugement de la paire ; le périmètre d'une carte hors du sous-réseau illisible, ou passé par une allow à une étiquette : `unverified` aussi (« … périmètre de X illisible ») ; passé par une allow à un groupe de sécurité d'application, tout est lu sauf ses membres : `unverified`, « block not verifiable: on X, … », l'allow, son NSG et le groupe nommés, avec le blocage de la VM (scope vm) et ce qu'il vaut (N1228b). Dans ces cas la paire elle-même est en place : son épisode de dérive se clôt (`_unknown_in_place`), et une nouvelle disparition est redite (N1228b). Avant RSM5, la table disait « on ne sait pas » pour ce dernier cas : ce texte est celui d'une entrée fusionnée (§3.5), pas d'un périmètre seul, dont la vérification rend `verified: None` | R6 | `verify_block.py:319-322`, `:323-326`, `:338-364` ; `perimeter.py:92-132`, `:349-353` ; `reassert.py:55-71`, `:469-473` ; `reassert_cards.py:451-462` |
| la paire à reposer, mais illisible là où elle se reposerait : les cartes de la VM, leur sous-réseau ou la liste de son NSG (`nics_unread`, `pair_unread`), ou le NSG du sous-réseau illisible au moment de l'écrire (`PairUnread`) (RSM3, ses deuxième et troisième relectures) | **reporte**, jamais une écriture sur une inconnue. Pour une entrée fusionnée, les règles de la VM sont reposées une fois (`reasserted_at`), la paire marquée `pair_deferred` ; à la première passe qui la lit, le premier temps la repose seule, une fois, sur son propre NSG, quoi qu'il réponde, puis ôte la marque, sauf une lecture refusée (`PairUnread`) : la marque reste (RSM6). Jamais en `human_only` ; jamais une paire lue entière sur son NSG (`pair_whole`), ni un NSG hors du sous-réseau (`perimeter_off` : une décision), ni deux fois | la carte de la repose : « Sa règle de périmètre n'a pas été reposée, faute de lecture de l'endroit où elle est : elle le sera, une fois, à la passe suivante si la lecture le permet, sinon à la première qui le permet, sur son propre NSG seulement. », après un point quand la phrase d'avant n'en a pas (« … — rien n'est posé. Sa règle … ») ; reposée ensuite : « … sa règle de périmètre reposée une fois, reportée faute de lecture … », ou « reposé une fois ». **Rien d'écrit, la promesse tient aussi** (RSM6, #1263) : un périmètre seul dont l'écriture lève `PairUnread`, ou une entrée fusionnée dont la paire lève `PairUnread` et dont les règles de la VM échouent — toutes les écritures en échec —, marque `pair_deferred` comme une repose écrite ; rien n'est dépensé (`reasserted_at` reste vide). Le premier temps de la première passe qui lit la repose une fois, sur son propre NSG, quoi que dise la carte de dérive ; une entrée fusionnée reçoit alors aussi les règles de sa VM, une fois (`unspent` : ce n'est pas la paire seule). Refusée encore à cet essai faute de lecture (`PairUnread`, le NSG du sous-réseau toujours illisible), elle **reste reportée** (décision de Jonathan du 27/11, à la relecture de RSM6, qui change la règle « essayée une fois » de la troisième relecture de RSM3) : le premier temps relit le NSG du sous-réseau une fois par passe, n'écrit rien tant qu'il ne se lit pas, et garde `pair_deferred` ; le second ne réécrit pas les règles de la VM (`pair_only`), et sa carte est mise à jour en place (`refresh_deferred`, la même carte : aucune nouvelle à chaque passe ; acquittée, elle le reste), elle dit toujours la promesse, ce que la passe lit (les règles de la VM, `_block_drift`) et la levée (« Glorfindel ne les réécrit pas de nouveau : `glorfindel unblock …` ») ; la lecture revenue, la paire est reposée une fois, sur son propre NSG. Le premier temps garde la marque à lui seul quand le second ne tourne pas (le verrou de la VM pris entre les deux temps, la passe coupée). **Limites** : une carte acquittée reste muette tant que la lecture est refusée, la repose venant quand même ; une lecture refusée pour toujours (un 403 sur le sous-réseau) laisse la paire jamais reposée et sa carte, acquittée, muette — la carte d'avant l'acquittement l'a dit, rien ne le redit. « Sinon à la première qui le permet » est vrai. Une autre cause d'échec à l'essai (l'écriture refusée, un autre NSG que celui de l'entrée) ôte la marque : essayée une fois. Toute carte d'un échec de repose finit par son point (`_sentence`). Avant RSM6 (mesuré à la relecture de RSM5, 27/11) : `pair_deferred` n'était pas posée, la marque de dérive faisait taire la passe suivante, et la paire n'était retentée qu'après un redémarrage | A0 : rien n'est posé où rien n'a été lu ; dépensée, une lecture refusée en passant (un 429) perdait la paire pour de bon, les autres VM du sous-réseau atteintes | `reassert_gone.py:50-98` ; `reassert_perimeters.py:38-42`, `:89-96` ; `reassert.py:476-477`, `:489-490`, `:502`, `:510-517`, `:544-549` ; RSM6 : `reassert_gone.py:80-137` (`defer_marks`, `pair_alone`, `deferred_again`, `refresh_deferred`, `_sentence`, `deferred_said`) ; `reassert_perimeters.py:94-101` ; `reassert.py:61-79` (`_alert`, `refreshed`), `:487`, `:502`, `:522-525`, `:561-578` |
| NSG partagé | voulu | | le périmètre coupe l'IP pour toute VM du sous-réseau : la décision de l'opérateur ; pour une voisine en `human_only`, seuls les flux de l'attaquant que la paire ferme (I5S) | `inv:1906-1933` |
| le NSG partagé par deux sous-réseaux de la VM, ôté de celui que la paire protège (RSM3b, #1329 ; la relecture de RSM3, 25/11) | laisse : comme la ligne suivante, rien n'est écrit | depuis RSM3b, une carte `perimeter_off`, sa cause dite, en anglais (ENG1a) : « The perimeter rule of the block of … is gone from the subnet app it protects: its NSG … was taken off the subnet app by the customer. That NSG no longer holds it for the VMs of app … » ; « … the customer put another NSG than … » s'il est remplacé ; la VM partie du sous-réseau, qui le porte toujours : « … is gone from …: the VM left the subnet app … It still covers the other VMs there ». L'entrée d'avant RSM3b garde la carte de RSM3, en français. Avant : rien, la vérification `True` pour une entrée fusionnée (la carte de data derrière le même NSG) | partie pour le sous-réseau qu'elle protège, noté à la pose (`perimeter_subnet`) ; lu par les cartes de la VM qui y sont, ou, aucune n'y étant plus, par le sous-réseau lui-même ; illisible : inconnue (A0). Une entrée d'avant RSM3b, sans ce champ : le critère de RSM3 (la ligne suivante), rien n'est réécrit en masse | `perimeter.py:260-286` (`_home_cause`), `:288-322` (`_pair_off`), `:334-362` (`_pair_at_home`), `:22-41` (`off_error`, `off_note`) ; `response/state.py:334-342` ; `blocks.py:369-371`, `:401` ; `reassert_gone.py:228-257` (`_off_reason`) |
| le NSG ôté du sous-réseau, ou remplacé (RSM3, #1057, la nuit n° 50) | laisse : jamais reposée, ni sur ce NSG, ni sur celui que le sous-réseau porte maintenant ; les règles de la VM d'une entrée fusionnée, parties aussi, sont reposées seules. En défense : toute repose d'une paire demande d'abord le NSG que porte le sous-réseau, et refuse tout autre que celui que l'entrée enregistre (« refusé : le sous-réseau porte … », sur la carte de la repose) | une carte du blocage à elle (`perimeter_off`) : « La règle de périmètre du blocage de … a disparu du sous-réseau de … : son NSG rg/nom ne gouverne plus aucune carte de … — ôté du sous-réseau par le client, remplacé par un autre, ou la VM a changé de sous-réseau. Elle ne couvre plus … Ôté ou remplacé, ce NSG ne la fait plus tenir pour les autres VM du sous-réseau ; la VM déplacée, elle les couvre encore. Glorfindel ne la repose pas … » (relecture de RSM3, 25/11), une fois par NSG, sa marque `perimeter_off_said` posée après la carte ; fermée dès que la paire est relue sur le NSG du sous-réseau, marque posée ou non (le NSG remis, ou le blocage écrit de nouveau sur celui que le sous-réseau porte : REL068b) ; un blocage écrit de nouveau en entier ôte la marque, un nouvel épisode, et la paire toujours hors du sous-réseau est redite ; la repose des règles de la VM par la passe remet la marque (REL068b) ; une carte de contournement d'avant se ferme. Avant : « ne couvre pas … (autre subnet) » (M5), « contourné » avec une allow (#1057), rien pour une entrée fusionnée | partie pour l'endroit où elle est (§2.3) ; le sous-réseau d'une carte illisible, aucune gouvernée : inconnue (A0) | `perimeter.py:288-322` (`_pair_off`), `:324-332` (`perimeter_nsg_now`), `:334-362` (`_pair_at_home`) ; `reassert_gone.py:140-158` (`refused_elsewhere`), `:260-299` ; `reassert_perimeters.py:34-35`, `:84` ; `reassert.py:413`, `:476`, `:495-509` ; `reassert_cards.py:311-313` ; `response/state.py:359-363` |
| VM supprimée | comme §3.5 : rien d'écrit au premier temps, la carte `vm_gone` au second | comme §3.5 | le premier temps lit la VM par `checked` comme le second | `reassert_perimeters.py:76-81` ; `reassert.py:388-395` |
| IP réattribuée | sans objet pour la paire | | elle n'est adressée qu'à l'IP bloquée, sans adresse de destination | `verify_block.py:286-291` |

### 3.7 La règle des ports d'une probation (LEV4, #690)

Lue comme un blocage, à chaque passe, quel que soit l'état des isolations (`reassert.py:232-233`,
`reassert_probation.py`). Seule une probation `active` dont la règle est `placed`, ou `held` — une repose
refusée l'a laissée, nommée par l'état (PRB3, #1806) —, est lue ; une probation `pending` (sa levée court),
`ending` (sa règle se retire) ou `suspended` (la quarantaine couvre la VM) ne l'est pas. Le détail de la règle : [`levee-probation.md`](levee-probation.md), §7.

| Situation | Geste | Ce qui est dit | Pourquoi | Où |
|---|---|---|---|---|
| intacte sur chacun de ses placements | laisse | rien ; `ports_rule.verified_at` noté, `alerted_at` ôté | elle tient | `reassert_probation.py:77-80` |
| partie (un `terraform apply` d'un NSG à règles en ligne, une main sur le portail), la première fois, hors `human_only` | **repose** : l'intention d'abord (`ports_reasserted`, jamais deux fois), puis la pose et sa relecture, comme avant la levée | rien quand elle tient ; la pose refusée (une allow étroite après une large, une priorité libre introuvable, une relecture qui échoue) : « The probation's ports rule was gone and could not be placed again: … », qui nomme le placement manquant (`<rg>/<nsg>`), une fois (`ports_rule.alerted_at`) ; **rien de ce qu'elle a posé n'est retiré** (la VM est hors quarantaine : la règle remise sur une carte y reste, nommée, statut `held`, relue aux passes suivantes ; PRB3) | R3, L5 : une fois, jamais une lutte avec le Terraform du client | `reassert_probation.py:96-107`, `probation_rule.py` (`_probation_lifted`, `_probation_rollback`) |
| partie, en `human_only` ou déjà reposée | dit, une fois | « The probation's ports rule is gone from its NSG — the VM's mode is human_only: an alert only. » ou « … again, after it was put back once: never a fight (L5). » ; `ports_rule.alerted_at` posé | R2, R3 | `reassert_probation.py:108-120` |
| en place mais **déplacée** (`displaced`) : une allow large posée avant elle, une source étroite de la chaîne passée après elle (LEV4 r1) ; une adresse de la carte changée ou ajoutée, la carte passée dans un autre sous-réseau ou sous un autre NSG qui ne porte plus le placement, une carte ajoutée qu'Internet atteint sur un port d'administration sans règle (LEV4 r2) | laisse : jamais reposée ni déplacée | « The probation's ports rule is still on its NSG but no longer in its place: … Never moved by Glorfindel: an alert only. », une fois ; `ports_rule.displaced_at` posé, ôté quand elle revient à sa place | R2, R3 ; couper un bureau n'est jamais à Glorfindel | `reassert_probation.py:81-91`, `probation_rule.py` (`_probation_precedence`, `_card_precedence`) |
| illisible | laisse | une ligne `unreadable` dans le rapport de la passe, rien d'écrit | R6 | `reassert_probation.py:92-95` |
| le verrou de la VM tenu plus de 30 s | laisse | rien ; relue à la passe suivante | R1 | `reassert_probation.py:50-54` |
| VM réisolée par un autre chemin | laisse | rien : la probation est lue suspendue (`probation.reisolated`) | la quarantaine couvre la VM | `reassert_probation.py:71-73` |

**Ce qui reste** : une probation dont la règle n'était pas nécessaire (`not_needed`) n'est pas relue ;
une carte retirée de la VM pendant la probation se lit `unknown` (une ligne `unreadable`, rien d'écrit).

---

## 4. Les invariants qui la tiennent

La machine juge la réaffirmation surtout dans la règle `reassert` (`inv:1765-1881`), après une passe sans
faute, et dans des règles composées qui fabriquent un cas rare. Sous une faute, seuls I5, I9 et I10 sont
jugés.

| Situation | Ce qui la tient | Où la machine le juge | Ce qui manque |
|---|---|---|---|
| intacte | I3 : une carte « reposée une fois », « reposé une fois » ou « reste bloquée » dit vrai ; une vérification `True` est vraie. I3 encore : aucune carte de dérive pour un blocage dont chaque règle est telle que Glorfindel l'a écrite (RB1). I5 : rien d'ouvert | `_isolation_cards_true` (`inv:2063-2081`), `_block_cards_true` (`:2129-2179`), `every_claim_is_true` (`:4096-4127`), `_no_drift_on_untouched` (`:2021-2038`), après chaque passe (`:1801-1806`) | pour un blocage, rien depuis I3Xb (27/11) : `_attacker_flows` (`inv:1611`) lit chaque voie vers l'attaquant (§5, E4) ; l'oracle d'une isolation (`_open`) lit encore les sondes (§5, E10) |
| disparue, un blocage | L1 et L3 | après chaque passe sans faute : `_block_vanished` (`inv:1705`, jugé `:1819-1821`) ; la carte acquittée : `_ack_holds` (`:1989`, `:1817-1818`) ; une carte hors du graphe : L3 (`:1824-1829`) | depuis RSM2a (22/11), par le **contenu** (`invariant_hold`) : une règle retournée ou visant une ancienne adresse compte partie (E1, fait). Reste : la L1 d'un blocage n'exige rien tant qu'une de ses règles tient |
| disparue, une isolation | L1 et L3 | depuis RSM2a, après chaque passe sans faute (`_isolations_said`, `inv:2040`, E5) ; et dans deux règles composées, `_gone_comes_back` (`:2832`) et `graph_card_before_a_disappearance` (`:3436`) | depuis RSM2b, les exemptions se lisent dans le journal du test (E3, fait) : `_iso_held` (`inv:768`), nourri par `_held_by` (`:747`) |
| la quarantaine altérée | L2 : entière, ou dite ; dite, elle le reste hors de la liste (I1S) | après chaque passe sans faute (`inv:1830-1848`) ; `quarantine_altered_then_reasserted`, `quarantine_change_comes_back` (`:2767-2814`) | détachée, sans état : rien (§5, E9) |
| contournée | L1 et L2 (L2C) : un contournement est dit, et le reste tant qu'il tient | seulement dans `_bypass_comes_back` (`inv:2962`) | `bypassed()` ne lit plus que les règles que le classement lit intactes (E2, fait) ; la règle reste jugée dans une seule règle composée |
| une levée en cours | I9 : une levée commencée n'est jamais défaite, du journal du test | après chaque passe, faute ou non (`inv:1865-1866`) | depuis RSM2b, les exemptions de L1, L3 et du contournement se lisent dans le journal du test (§5, E3, fait : `_iso_held`, `inv:768` ; `_block_held`, `:2351`) ; la carte d'une levée périmée : aucun oracle |
| quarantaine qu'on ne sait pas juger | I10 (aucune quarantaine écrite) ; L2 (une altération reste dite) ; L1 pour un blocage derrière (les cas figés de L1Nd) | `config_changes` (`inv:3684`), `quarantine_change_comes_back` (`:2797`) | le mode « alerte seule » d'une configuration illisible n'est pas atteint : la machine remplace `_mode` (`inv:4624`) |
| lecture impossible | I3 : une lecture qui échoue donne un inconnu, jamais un oui | `verify` (`inv:1752-1763`), chaque API en 429 tour à tour | la carte `unverified` : aucun oracle ; une passe sous faute ne doit rien dire |
| NSG partagé | I4 (`scoped_on_a_shared_nsg`) ; I5 par VM (`_shut_shared`, I5S) | à chaque pas (`inv:4076`) ; après chaque passe (`inv:1867-1880`) | |
| NSG détaché ou supprimé | L1 pour un blocage (les cas figés de L1N, L1Nb), et pour une isolation (E5) ; I1 l'excuse pour une carte nue | `customer_deletes_nsg` (`inv:2470`), `someone_detaches_the_quarantine` (`:2680`), `customer_changes_subnet_nsg` (`:2478`) (le NSG d'un sous-réseau ôté, remplacé ou remis : E7, RSM2a) | le texte « autre subnet » : `tests/unit/test_reassert_gone.py` (RSM3), pas d'oracle ; la machine n'excuse plus rien de cette famille. Depuis RSM3b (30/11), elle tire un NSG partagé par les sous-réseaux app et data (`data_shared`), Db--01 avec une carte sur chacun, et lit la paire partie dès que son NSG n'est plus sur le sous-réseau où elle a été posée (`invariant_hold.block_pieces`) |
| VM supprimée | I3 de sa levée (I7S) ; U1 pour ses règles (`orphans_are_reported`, `inv:4865`), et A3 : le balayage les ôte ou les réduit pour la VM vivante qu'elles coupent (`orphan_sweep`, `inv:4817`) ; depuis RSM3b (30/11), E8 : sa carte `vm_gone`, dite une fois, rien d'écrit de ce que son état nomme, fermée à la levée — hors, depuis DEL1 (30/11), la réduction d'une de ses règles par le balayage qui libère une VM vivante, lue dans le monde du test (`_freed_by_the_sweep`, `inv:2220` : une deny avant et après, rien de changé que ses adresses de son côté, moins nombreuses et pas aucune ; depuis DEL1b, chaque adresse ôtée celle d'une carte vivante que ce NSG gouverne, d'une VM hors `_held()` au début de la passe (`_gone_rules_now`, `:2212`), et la règle écrite une seule fois dans la passe, ses écritures et retraits du journal du test) | après chaque passe sans faute (`_deleted_vm_said`, `inv:2253`, ses exemptions `_deleted_vm_due`, `:2203`) | la VM supprimée se lit dans le journal du test (`deleted`), jamais dans les marques du code ; une tenue qu'une opération tient (levée, déblocage, verrou, partielle) n'exige pas sa carte (l'oracle demande moins) |
| IP réattribuée | I4 (I4A, I4B) ; U1 ; L1 pour un blocage, par le contenu depuis RSM2a : une règle qui vise une adresse que la carte n'a plus compte partie (`_block_vanished`, `inv:1705-1725`). Avant RSM5, la table disait « par les noms », ce qu'était L1 avant RSM2a | `address_reused` (`inv:2570`), `address_reused_under_a_turned_rule` (`:3140`), `turned_then_address_reused` (`:3122`) | la carte `rule_left` : aucun oracle |
| verrou tenu | L1 et L3 attendent la passe suivante (`_is_busy`, `inv:4585`, lu `:1782`) | `reassert_by_vm` (`inv:3504`) | la carte des passes sautées (SEC-H) : aucun oracle ; sa fermeture (après un redémarrage, une VM levée, jamais tant qu'elle reste sautée) : des tests unitaires (`tests/unit/test_reassert_promise.py`, RSM6) |

---

## 5. Les écarts

Les quatre premiers répondent aux contre-exemples d'oracle de la période, les trois sûrs (I9A, I3X, L1V)
et L1Nc, qui se discute (§1.1) : chacun est un mot du §2.3 que l'oracle définit autrement que le code.
Pour chacun, la proposition dit où corriger : le code, l'oracle, ou la règle écrite.

**E1 — « Disparue » a quatre définitions dans l'oracle, et aucune n'est celle du code (L1Nc).**
- *Le code.* Par contenu, pour les adresses actuelles, sur un NSG qui gouverne la carte : absente ou
  `altered` (§2.3). Entre deux passes, `_worse` compte pire une règle de plus partie par son nom, ou lue
  là puis absente par sa signature (§1.2). Une deny à notre nom retournée en autorisation est dite
  disparue et réécrite, pour son placement (mesuré, M4 ; après un acquittement, sur la séquence de L1Nc,
  §1.1), avec les deux nuances du §2.3.
- *L'oracle.*
  - Pour un blocage, L1 se juge par les noms : toutes les règles nommées absentes (`_block_vanished`,
    `inv:1575-1596`). Une deny retournée, ou qui vise une ancienne adresse, y compte présente.
  - Pour une isolation, par les flux : ce qui s'ouvre depuis que le test a ôté nos règles (`_gone_said`,
    `_said_on_its_own`).
  - Pour un blocage dans `turned_perimeter_left_out`, par les flux de l'attaquant (`_open_said`,
    `inv:3425-3436`).
  - Pour l'acquittement, par la présence de ce qui était présent (`_ack_holds`, depuis L1Nc).
- *La conséquence.* L1 d'un blocage est plus faible que le produit. Un blocage dont toutes les denies
  ont été retournées n'est pas « disparu » pour L1 : si la réaffirmation cessait de le dire, aucun
  invariant ne le verrait (`_open_said` ne juge que les voisines d'un périmètre retourné, dans une règle
  composée ; `_bypass_said`, que les règles d'un tiers). Et quatre définitions voisines
  font que le prochain oracle en écrira une cinquième.
- *Proposition.* Écrire la règle (§2.3, ce document). Puis **corriger l'oracle** : un seul classement de
  la tenue, lu dans le monde du test et jamais dans la vérification du code (A0). Carte par carte, la
  tenue est intacte, partie (absente, retournée, visant ailleurs, sur un NSG qui ne gouverne plus),
  contournée ou inconnue (une faute jouée). L1, L3, `_ack_holds`, `_open_said` et `bypassed()` le lisent
  (RSM2a).
- *Fait (RSM2a, 22/11).* `tests/unit/invariant_hold.py` lit chaque règle d'une tenue dans le monde du faux
  Azure, par son contenu : une deny de tout protocole et de tout port ; l'attaquant (un blocage) ou
  n'importe qui (une isolation) de son côté ; chaque adresse actuelle de la carte de l'autre (n'importe qui,
  pour une paire de périmètre) ; sur un NSG qui gouverne la carte. Inconnue : un NSG illisible
  (`fake.unreadable`, I1S). Deux indulgences, chacune dans le sens sûr (l'oracle exige moins, jamais plus) :
  derrière notre quarantaine, les règles d'un blocage se lisent où qu'elles soient, comme le code les lit
  pour la levée à venir ; et l'isolation d'une carte est n'importe laquelle de nos denies d'isolation qui la
  coupe par son contenu. `_block_vanished`, `_ack_holds` (Q2 : la règle de L1Nc renversée, §1.1), `_open_said`
  (une carte inconnue n'y est pas jugée) et `bypassed()` le lisent. La L1 d'un blocage garde sa forme
  faible : toutes ses règles parties, ou sa paire de périmètre.
- *L'indulgence de la quarantaine, à l'acquittement (la nuit du 25/11, RSM3, run 45570501748, graine
  290857850, verte sur ubuntu, rouge sur macOS).* Les cartes de Db--01 en quarantaine, le NSG de quarantaine
  vidé : le code ne lit les règles du blocage derrière la quarantaine que tant qu'elle bloque
  (`_quarantine_blocks` « blocks », `verify_block.py:117-131`) ; sinon il les dit parties (« ne gouverne
  plus », `:160-168`), et l'opérateur acquitte cette carte. L'oracle les lisait pourtant intactes à
  l'acquittement, par l'indulgence ci-dessus ; une deny retournée ensuite était « pire », et il exigeait une
  carte de plus que le produit avait déjà donnée. *Corrigé* : à l'acquittement (`_acked_at`,
  `block_rules(at_ack=True)`), l'indulgence ne vaut que si la quarantaine coupe encore l'attaquant — entière
  (`_quarantine_intact`) et sans qu'aucune de ses règles, l'accès forensique compris, ne le laisse passer
  (`_quarantine_cuts_attacker`). Le correctif proposé d'abord, l'indulgence levée à chaque acquittement,
  cédait plus : une règle derrière une quarantaine encore entière, lue partie à l'acquittement, puis
  retournée ou supprimée, n'était plus une disparition pire. *Ce que l'oracle exige encore* : derrière une
  quarantaine qui tient, une règle lue intacte à l'acquittement et partie depuis est dite à nouveau ; hors de
  l'acquittement, l'indulgence reste entière (L1 exige moins, jamais plus). Une limite reste, dans le sens de
  trop exiger : la configuration forensique changée sans que la quarantaine soit réécrite (le code lit alors
  « altered ») n'est pas lue par le test. Figés :
  `test_the_night_of_25_11_an_acknowledged_loss_behind_an_emptied_quarantine` (la nuit, cinq pas),
  `test_an_acknowledged_block_behind_a_quarantine_turned_since` et
  `test_behind_a_quarantine_the_ack_reads_the_block_as_the_code_does` ; M7572, M7573, M7574.
- *Ce que la proposition renverse.* Lire « retournée » comme « partie » (Q2, option 1) **renverse la
  règle que L1Nc a écrite dans `_ack_holds`** : « A named rule still present but turned into an allow has
  NOT vanished ». Le cas figé `test_a_block_deny_turned_after_an_acknowledged_perimeter_loss_is_no_worse`
  vérifie l'inverse (`m._ack_holds(DB) is True` juste après le retournement,
  `test_invariant_regressions.py:8325`). Avec RSM2a, ce test et la séquence figée de L1Nc changent : ils
  ne passent pas tels quels. C'est aussi pourquoi L1Nc est à re-mesurer avant (§1.1).

**E2 — « Contournée » n'a de définition que dans une docstring de l'oracle (L1V).**
- *Le code.* Une allow d'un tiers avant une deny à nous qui refuse encore, pour les adresses de la carte.
  Pour un blocage, seulement ce qui laisse passer la menace. Dans notre NSG de quarantaine, une allow est
  une altération.
- *L'oracle.* Depuis L1V, les flux que les denies de la tenue ferment, évaluées en premier
  (`inv:2776-2791`). C'est juste, mais écrit à un seul endroit, pour une seule règle composée.
- *Proposition.* Écrire la règle (§2.3, §3) et la mettre dans le classement d'E1. Le code ne change pas.
- *Fait (RSM2a, 22/11).* `bypassed()` ne remonte en tête que les règles de la tenue que le classement lit
  intactes : une deny rétrécie, retournée ou qui vise ailleurs relève de la disparition, jamais du
  contournement.

**E3 — « Tenue par une opération » se lit tantôt dans le journal du test, tantôt dans les marques du code
(I9A).**
- *Le code.* Une marque d'intention, d'échec ou de partiel retient la passe (`_held_by_an_operation`,
  `reassert.py:227-228`). Une isolation ou un blocage écrits en entier effacent ces marques.
- *L'oracle.* I9 lit le journal du test (`self.releasing`), fini depuis I9A aussi par une écriture
  d'état. L1B a fait de même pour le déblocage (`reblocked`). Mais les exemptions de L1, L3 et du
  contournement lisent encore les marques du code : `partial`, `release_failed`, `releasing_at`
  (`inv:2709-2711`, `:2840-2843`, `:3267-3270`) ; `_block_held` lit `partial`, et `unblock_failed` ou
  `unblocking_at` tant que le test n'a pas réécrit le blocage (`:2112-2119`).
  A0 l'interdit : un défaut qui pose une marque à tort ferait taire L1, L3 et le contournement pour cette
  tenue, et aucun oracle ne le verrait.
- *Proposition.* **Corriger l'oracle** : la machine note chaque opération qu'elle a vue coupée ou
  partielle (la faute qui a joué, la réponse `release_partial` ou `unblock_partial`, une isolation
  partielle), et les exemptions lisent ce journal (RSM2b). Écrire la règle : ce qui commence une levée en
  cours, ce qui la finit, et ce que veut dire `partial` (plus relue avant une tenue entière ou une levée,
  et dit une fois, sur la carte de l'écriture).
- *Fait (RSM2b, 27/11 ; Q3 : 1).* La machine enveloppe les cinq opérations du connecteur qui posent ou
  effacent une marque (`isolate_vm`, `release_isolation`, `sweep_vm_rules`, `block_suspicious_ip`,
  `unblock_ip`), d'où qu'elles viennent : une règle, la réaffirmation, une course, la CLI (`_journaled`).
  De chacune, elle note ce qu'elle a vu : sa réponse, son erreur, et les écritures de l'état de la VM qui
  ont abouti, par le journal des écritures du test (`chaotic_write`), jamais par leur contenu (`_held_by`).
  La règle, écrite une fois :
  - **ce qui commence une tenue** : une opération coupée (une erreur levée) ou partielle (une réponse qui
    n'est pas entière : `release_partial`, `unblock_partial`, `swept_partial`, une isolation ou un blocage
    partiel, levés en `PartialActionError`), une fois qu'une écriture de l'état de sa VM a abouti — le
    seul endroit où le code écrit ses marques. Rien n'a abouti : rien ne change, ce qui tenait tient. Une
    faute seule ne commence rien : une faute que le code avale, suivie d'une réponse entière, finit la
    tenue ; et il n'en faut aucune, une isolation partielle d'elle-même (ISO1) tient (M7053) ;
  - **ce qui la finit** : la même tenue vue écrite en entier ou levée (`isolated` ; `released` ; `swept`,
    les deux ; `blocked` ; `unblocked`, `not_found`), ou l'état détruit par le test (`_lose_state`) ;
  - **ce que veut dire `partial`** : une écriture coupée, dite dans la réponse. Le `blocked_partial` d'un
    blocage de périmètre nomme des cartes hors de son sous-réseau, jamais une écriture coupée : il finit la
    tenue, comme le code, qui l'écrit entière — que sa portée vienne par son nom ou en troisième argument,
    comme `queue_watch` et `gestures` la passent (M8127).
  `_iso_held` (L1 d'une isolation, `_gone_said`, `_said_on_its_own`, `_bypass_said`) lit ce journal et
  celui d'I9 (`releasing`) ; `_block_held` (`_block_vanished`, `_open_said`, les mêmes) lit ce journal et
  `unblocking`. `reblocked` disparaît : un blocage écrit en entier finit la tenue lui-même. Deux
  indulgences, dans le sens sûr (l'oracle exige moins, jamais plus) :
  - **coupée après une écriture entière** : une isolation qui a écrit son état entier, ou un blocage son
    entrée entière, puis est coupée (un crash juste après cette écriture, ou dans la coupure de sessions)
    tient aussi, sans aucune marque dans le code : le test ne distingue pas un état entier d'un état
    partiel sans lire la marque. Elle dure jusqu'à la prochaine écriture entière ou la prochaine levée de
    cette tenue ; en `human_only`, où rien n'est réécrit, c'est souvent le reste de la séquence ;
  - **dans une course**, l'ordre des opérations est celui des verrous, inconnu du test : ce qui finit une
    tenue s'applique d'abord, ce qui la commence ensuite.
  **La limite, écrite (relecture de RSM2b, 27/11).** C'est une limite, pas un trou : une coupure après
  l'écriture entière est toujours un `Crash` (le code avale un 429 et un disque plein après cette écriture :
  la coupure de sessions n'en lève pas, les écritures qui suivent sont sous `try/except`) ; chaque état
  qu'elle laisse, une suite sans erreur l'atteint aussi (un disque plein sur l'écriture d'`asked()` ou sur
  la dernière), et L1 l'y juge ; la relecture n'a trouvé aucun mutant du produit qui ne passe que par cette
  fenêtre (ceux qui posent une marque sur le seul chemin du crash passaient déjà avec l'ancien oracle). Ce qui est perdu, c'est de
  l'échantillonnage : une VM coupée ainsi n'est plus jugée par L1, L3 ni le contournement jusqu'à sa
  prochaine écriture entière, quand l'ancien oracle la jugeait. *Une suite possible, non prise* : pour
  `isolate_vm`, finir la tenue quand l'erreur n'est pas une `PartialActionError` et que l'écriture qui a
  abouti couvre toutes les cartes du monde du test. Elle n'est pas sûre telle quelle : une ré-isolation
  partielle garde les placements de l'isolation d'avant (`_merge_isolation_placements`) et peut donc
  couvrir toutes les cartes ; coupée par un crash juste après son écriture (une isolation partielle
  d'elle-même, comme ISO1, puis la faute à cette écriture), elle serait lue entière, et L1 exigerait ce que
  le code laisse à raison. Il faudrait lire, en plus de la structure, que chaque placement a été écrit par
  cette opération : le journal des écritures du faux le dirait, au prix d'un lien entre les placements et
  les règles écrites.
  Mesuré dans `tests/unit/test_invariant_journal.py` : une marque posée par un défaut n'exempte rien, une
  tenue que le produit garde à raison est exemptée par le journal (ISO1, une levée coupée après son
  intention), une tenue écrite en entier depuis est jugée, un périmètre au troisième argument la finit ;
  M7050–M7053, M8127. Et la datation de `_loose` (le constat B de la relecture de RSM2a), gardée par
  `test_a_rule_written_after_the_loss_stays_in_reach_once_its_entry_is_gone` : une règle écrite après la
  perte de l'état, hors d'une opération où une faute a joué, reste à la portée de la levée une fois son
  entrée retirée (M8126). Le constat A de cette relecture (`_known_1057` reconnu par une sous-chaîne) est
  fermé par RSM3, qui a retiré l'excuse, pas par RSM2b.

**E4 — « Coupée » se juge encore sur les sondes dans `_attacker_flows` (I3X, I3Xb).**
- *Le code.* Le modèle de la préséance : en entrée, le port de la menace (tous s'il est inconnu) ; en
  sortie, tout port et tout protocole.
- *L'oracle.* `_perimeter_only` lit `ATTACKER_WAYS` depuis I3X. `_attacker_flows` (`inv:1405-1409`) lit
  toujours les sondes, toutes TCP, la sortie vers l'attaquant sur 443 seulement. C'est le juge de
  « reposé une fois », « reste bloquée », `verify_block_ip` vrai et `_open_said`. Une allow sortante sur
  22 ou en UDP avant notre `-out` y échappe (`preuves.md`, « Resté ouvert (I3Xb) »). Ici l'oracle est plus
  faible que le produit : il laisserait passer une carte « reste bloquée » fausse.
- *Proposition.* **Corriger l'oracle** (I3Xb) : `_attacker_flows` sur `ATTACKER_WAYS`. Le coût en temps
  de la machine est à mesurer : douze voies au lieu de trois sondes.
- *Fait (I3Xb, 27/11).* `_attacker_flows` (`inv:1611`) évalue `ATTACKER_WAYS` sur les NSG du monde du test
  (`open_flows`) : en entrée, le port de la menace (tous s'il est inconnu), TCP et UDP ; en sortie, tout port
  et tout protocole. Il ne lit jamais la vérification du code (A0), et l'attaquant n'a aucun accès
  d'investigation. C'est le juge de `blocked`, « reposé une fois », « reste bloquée », `verify_block_ip`
  vrai et `_open_said`. Seul, il ne suffisait pas : la machine ne rencontrait pas l'état (deux retouches
  d'une même règle, après un blocage des deux portées, sur une carte dont le NSG du sous-réseau tient les
  deux paires). Une règle composée, `a_way_narrowed_then_turned`, le fabrique : la VM bloquée pour elle, puis
  sur son sous-réseau, puis pour elle de nouveau (le port de la menace remis dans l'entrée, que le blocage
  de périmètre avait effacé) ; une de nos deny rétrécie au port 22, passée en UDP ou laissée entière, puis
  retournée en autorisation ; les affirmations relues, une passe.
  Mesuré : M5331 attrapé par la machine seule, sans les cas figés, sur 4 graines sur 4 à 200 exemples (1, 2,
  3, 6), contre 3 sur 6 avant (2, 4, 5). M7054–M7056 (une sortie sur 22, une sortie en UDP, une entrée en
  UDP sur le port de la menace, lues fermées par le code) passent sur l'ancien oracle, la règle composée
  comprise, et rougissent sur le nouveau : la séquence de la règle, figée, à chaque fois ; la machine seule,
  sur une partie des graines (M7054 3 sur 4 : 1, 2, 3 et non 11 ; M7055 1 sur 2 ; M7056 1 sur 3, ni 1 ni
  11). Le critère tient par la séquence figée, pas par la machine seule. Le coût : sur quatre graines à 200
  exemples, 277 s avant, 281 s après (+1 % ; de −24 % à +29 % d'une graine à l'autre, la règle changeant les
  séquences) ; l'oracle lui-même pèse moins de 1 % d'une passe (0,44 s sur 62 s, 1 642 appels). Pas de
  parade nécessaire.
- *Corrigé à la relecture d'I3Xb (27/11).* `bypassed()` (`_bypass_comes_back`, L1V) recopiait l'ancienne
  formule pour un blocage : des flux des sondes, à cinq champs, ôtés de ceux d'`_attacker_flows`, à six (le
  protocole). La soustraction n'ôtait plus rien, et M5491 revenait côté blocage (M5495 et M5496 n'étaient
  plus attrapés que par la variante `[isolation]`). Une seule source désormais : `_attacker_flows(vm, port,
  world=first)`. Les TESTS de M5495 et M5496 nomment `[block]`. Aucun autre endroit ne mêle les deux formes :
  partout ailleurs, `_attacker_flows` est comparé à lui-même ou lu par carte (`f[0]`).
- *Limite (relecture d'I3Xb).* `_tamper_with_our_rule(how="access")` note comme état d'avant la deny telle
  qu'elle est. Après un rétrécissement, c'est la deny déjà rétrécie : le démontage remet une deny rétrécie,
  pas celle que Glorfindel a écrite. La règle composée rend ce cas fréquent. Rien n'est changé ici.

**E5 — La disparition d'une isolation n'est jugée que dans deux règles composées.**
- *Le code.* Une isolation disparue est reposée une fois ou dite, après chaque passe, quelle qu'en soit la
  cause.
- *L'oracle.* La L1 d'un blocage est jugée après chaque passe sans faute ; celle d'une isolation, jamais.
  Une isolation défaite par un `terraform_apply`, un `customer_changes_ip`, un NSG détaché ou une
  quarantaine ôtée de la carte, tirés seuls, n'est jamais exigée dite. I1 excuse la carte laissée nue
  (`inv:3797-3804`), « jusqu'à ce que la levée ou la réaffirmation y remette quelque chose » : rien ne
  vérifie que la réaffirmation le fait.
- *Proposition.* **Corriger l'oracle** : L1 d'une isolation après chaque passe sans faute, par les flux
  du monde, comme `_gone_said`, à travers le classement d'E1 (RSM2a). C'est un durcissement : il peut
  faire rougir la machine sur des défauts anciens du produit. Il se mesure à 2 000 exemples et sur une
  nuit avant la fusion.
- *Fait (RSM2a, 22/11).* `_isolations_said`, après chaque passe sans faute : une VM dont l'isolation est
  enregistrée, qu'aucune opération ne tient (les exemptions de `_gone_said`, que RSM2b déplace), et dont une
  carte a perdu son isolation dans le monde du test, a une carte de la réaffirmation à elle (jamais celle du
  graphe). Une carte acquittée (`_gone_comes_back`) tient pour son épisode : jusqu'à ce que le test isole de
  nouveau la VM, ou qu'une passe sans faute commence avec l'isolation tenue (Q5 : une carte par épisode).
  À 500 et à 2 000 exemples, elle n'a trouvé aucun défaut du produit.

**E6 — Une isolation dite ne se redit pas quand elle empire ; un blocage, si.**
- *Le code.* Pour un blocage : `still_said` et `_worse` (`reassert_said.py:170-184`) redisent une
  disparition pire que la carte (RB1, quatrième relecture). Pour une isolation : `drift_said` seul
  (`reassert.py:285-289`), et sa carte ne nomme pas ses cartes réseau (`:292-299`).
- *L'oracle.* Aucun invariant ne juge le pire d'une isolation.
- *Proposition.* **Écrire la règle** telle qu'elle est (Q5) : la carte d'une isolation dit déjà le pire
  (« la VM n'est plus isolée »). L'aligner sur les blocages est l'autre option (RSM4).

**E7 — Le NSG ôté du sous-réseau d'un périmètre est dit « autre subnet » (mesuré, M5).**
- *Le code.* La paire est présente sur un NSG qui ne gouverne plus aucune carte de la VM. Toutes ses
  cartes sont donc « hors du périmètre » (`_off_perimeter`), et la branche « jamais couverte » les dit
  « non couverte(s) depuis le blocage (autre subnet) ». La moitié de la phrase est vraie (l'IP les
  atteint), l'autre fausse : elles étaient couvertes, et elles sont sur ce sous-réseau. Rien n'est écrit,
  et c'est juste (la paire est là, à nous, sur un NSG que le client a ôté). Mais la carte invite à
  « bloquer aussi la VM » au lieu de dire ce qui est lu.
- *L'oracle.* Le monde de la machine ne retirait jamais le NSG d'un sous-réseau.
- *Proposition.* **Corriger le code** : la branche dit ce qu'elle lit (le NSG de la paire ne gouverne
  plus le sous-réseau de la carte), et propose de le remettre ou de bloquer la VM (RSM3). **Corriger
  l'oracle** : le monde tire le NSG ôté ou remplacé sur un sous-réseau (RSM2a).
- *Fait, pour l'oracle (RSM2a, 22/11).* `customer_changes_subnet_nsg` ôte le NSG d'un sous-réseau, en met un
  autre du client à sa place (ses règles, jamais les nôtres), ou remet celui qu'il a ôté ; la conception
  suit le client (I1, I2). Ce qui reste sur le NSG ôté — une paire de périmètre, un placement sur le
  sous-réseau — ne gouverne plus rien : parti. La machine y a trouvé deux fois la même limite de l'oracle,
  pas du produit : nos règles sur le NSG du sous-réseau, ce NSG ôté, et rien qui les trace — l'état de la VM
  perdu par le test (une isolation, à 500 exemples), ou un blocage coupé par une faute avant d'écrire son
  entrée (à 2 000). La levée ou le déblocage sans trace ne peuvent plus lire ces règles, que rien ne lie plus
  à la VM, et I3 puis I7 les jugeaient laissées à tort (`_loose`, comme `_untied` pour le NSG propre d'une
  carte, I8F ; `test_a_rule_nothing_records_on_a_subnets_nsg_taken_off_is_out_of_reach`). Avec sa trace, la
  levée les lit où ses placements les ont posées, et les retire (mesuré). Resserrée après la relecture : seul
  un NSG qu'aucune trace actuelle ne nomme (l'état, les entrées de blocage), et seules des règles écrites
  avant que le test perde l'état (daté dans le journal du faux) ou par une opération du test où une faute a
  joué (`test_a_rule_its_entry_still_names_stays_in_reach`, M7078). Le texte « autre subnet » reste à
  RSM3.
- *La nuit du 24/11 (graine 439290643, tête de la PR).* Deux contre-exemples I3, de l'oracle encore : le test
  ne gardait qu'un NSG ôté par sous-réseau (celui que « back » remet), et un « remplacé » suivi d'un « ôté »
  oubliait le premier, que `_loose` ne connaissait plus. Le test garde désormais tous les NSG ôtés
  (`subnet_nsgs_off`), pour `_loose` comme pour l'excuse de #1057, qui reste celle d'un défaut connu et
  ouvert du produit (`test_a_release_is_not_failed_for_our_rules_on_a_subnet_nsg_replaced_then_taken_off`,
  M7463).
- *La nuit du 25/11 (RSM3, run 45570501748, graine 290857850, verte sur ubuntu, rouge sur macOS).* Deux
  contre-exemples I3, de l'oracle de RSM2a (reproduits sur Linux, sur 72a24a87 comme sur 3fd9b76a) : Db--01
  isolée par règles sur nsg-subnet, bloquée là (son entrée de blocage nomme nsg-subnet), ce NSG ôté du
  sous-réseau par le client, l'état d'isolation perdu. La levée dit `released` et laisse les règles
  d'isolation de db-nic-1 (son propre NSG sur elle) sur nsg-subnet : elle ne va qu'aux NSG que son état
  enregistre, à ceux qui gouvernent une carte et, pour une carte sans aucun NSG, à tous ceux de
  l'abonnement (`_away_split`) ; elle lit une entrée de blocage pour les noms de ses règles, jamais pour où
  les chercher. `_loose` comptait l'entrée de blocage comme une trace de la levée. *Corrigé* :
  `_loose(vm, kind)` — la levée (`"iso"`, `_released`) ne compte que l'état d'isolation, le déblocage
  (`"block"`, I7) garde les deux traces. *Ce que l'oracle exige encore* : la levée retire ce que son état
  enregistre, ce qui est sur un NSG qui gouverne encore une carte, ce qui a été écrit après la perte de
  l'état hors d'une opération où une faute a joué — et, resserré en passant, toute règle nommée pour une
  carte laissée sans NSG, où qu'elle soit : la levée la cherche partout (cette nuit, celles de db-nic-0 sont
  parties ainsi ; l'exemption les couvrait jusqu'ici quand l'état était perdu). Figés :
  `test_the_night_of_25_11_a_block_entry_is_not_the_releases_trace` (29 pas réduits à quatre),
  `test_the_night_of_25_11_a_release_after_the_quarantine_is_judged_the_same` (22 à cinq) et
  `test_the_night_of_25_11_a_bare_nics_rules_stay_the_releases` (la levée rendue oublieuse du balayage
  d'une carte nue) ; M7571, M7575. Le L1 de la même nuit : E1, l'indulgence de la quarantaine.
- *La porte de la 0.6.8 (25/11, run 45684580730, 2 000 séquences, sur `main` 69eb2a17 ; REL068).* Deux
  contre-exemples I7, rejoués sur Linux depuis leur `@reproduce_failure`, réduits pas à pas. *Le premier,
  de l'oracle de RSM2a* : le NSG du sous-réseau de web remplacé, web bloquée sur ce NSG de remplacement, le
  blocage coupé par une faute avant son entrée, une nouvelle VM (api) qui reçoit ce NSG sur sa propre carte,
  puis ce NSG ôté du sous-réseau de web. Les deux règles de web y restent ; rien de web ne nomme ce NSG,
  aucune de ses cartes ne le porte : le déblocage n'y va jamais. `_loose` exigeait d'un NSG ôté qu'il ne
  gouverne plus rien du tout, et celui-ci gouverne la carte d'api. *Corrigé* : un NSG ôté d'un sous-réseau
  est hors de portée pour une VM quand il ne gouverne plus aucune de ses cartes ; une carte de la VM sans
  aucun NSG garde le jugement strict (le déblocage peut chercher ses règles sur tous les NSG,
  `_unplaced_blocks`). Figés : `test_the_068_gate_a_crashed_blocks_rules_on_an_nsg_given_to_another_vm_are_out_of_reach`
  (29 pas réduits à quatre) et `test_the_068_gate_a_bare_nics_rules_on_an_nsg_given_to_another_vm_stay_the_unblocks`
  (le déblocage rendu oublieux de ce balayage) ; M7712, M7713. *Le second, du produit* : web bloquée sur
  nsg-subnet, ce NSG remplacé sur son sous-réseau, puis `reset --from-azure` — le reset dit `swept`, ne retire
  rien et efface l'entrée de blocage qui nommait nsg-subnet ; les deux règles y restent, que plus rien ne
  trace (23 pas réduits à trois). Le déblocage, lui, les retire (il lit l'entrée) ; le reset n'allait qu'aux
  NSG des cartes et aux placements de l'état d'isolation (I3V), jamais à ceux d'une entrée de blocage. Le même
  sur 57f0cde7 et sur 93fc9efa (le NSG changé à la main : leur machine n'ôte jamais le NSG d'un sous-réseau) :
  le défaut est plus ancien que RSM2a, qui l'a rendu atteignable. *Corrigé (décision de Jonathan, 25/11, avant
  la 0.6.8)* : le reset lit aussi le NSG que nomme un placement d'entrée de blocage hors de la vue de la carte
  (`docs/azure.md`, REL068). Figé : `test_the_068_gate_a_reset_takes_off_the_block_its_entry_names_on_an_nsg_taken_off` ;
  M7714.
- *La CI de #1455 (01/12, run 46756016047, 200 séquences ; INV1, #1459).* Trois contre-exemples, après
  `quarantine_altered_then_reasserted`, rejoués à l'identique sur `main` 44de4f27 et jusqu'à la v0.6.14,
  réduits pas à pas (la réaffirmation et ses fautes n'y sont pour rien). Le monde : nsg-subnet sur le
  sous-réseau d'app et, partagé, sur celui de data (db-nic-1). *Du produit, les trois* ; l'oracle est
  juste (ce que `_loose` exige encore, ci-dessus : ce qui est sur un NSG qui gouverne encore une carte de la
  VM, ce qu'une trace de la VM y place). *I3 et U1, la levée* (`release.py`, `_sweep_isolation`) : elle
  lit, carte par carte, les NSG qui gouvernent cette carte et n'y retire que les règles de cette carte.
  Db--01 isolée par règles sur nsg-subnet, nsg-subnet ôté du sous-réseau d'app (db-nic-0), il gouverne
  encore db-nic-1, l'état perdu : la levée lit nsg-subnet pour db-nic-1, retire la paire de db-nic-1,
  laisse celle de db-nic-0 — à l'empreinte de db-nic-0, sur un NSG qu'elle vient de lire — et dit
  `released` (I3). U1 est la même levée, plus tôt : l'adresse de db-nic-0 passe ensuite à une VM derrière
  nsg-subnet, le NSG de data est ôté à son tour, la paire ne se rattache plus à rien (`_loose`) et coupe
  cette VM — la règle d'une carte vivante, pas une orpheline pour le balayage. *Corrigé* : sur un NSG
  qu'elle lit pour une carte, la levée retire aussi les paires nommées à l'empreinte d'une autre carte de
  la VM, quand ce NSG ne gouverne plus cette autre carte (`_mates_iso_rules`) ; la même garde
  (`_held_by_turned`) pour une règle qui vise une autre adresse. *I7, le déblocage* (`unblock.py`,
  `_sweep_block`) : web bloquée sur nsg-subnet, sa première règle retournée en allow et gardée à la levée
  (I7c, l'entrée perdue), bloquée de nouveau sous le second nom (I4B), puis nsg-subnet remplacé sur le
  sous-réseau d'app. Le déblocage va sur nsg-subnet pour les noms de son entrée (son étape 1) et son
  balayage ne lit que les NSG que la carte porte : la première règle reste, `unblocked` est dit.
  *Corrigé* : le balayage du déblocage lit aussi le NSG où l'entrée place la carte, hors de sa vue
  (`_entry_nsgs_away`), comme le reset (REL068), lu comme un NSG partagé et une seule fois. *La relecture
  (02/12)* : `verify_release` gardait la tache aveugle — une levée coupée par un 429 sur la paire de
  l'autre carte, sa reprise par la CLI, la console ou la file lisait « vérifiée », effaçait l'état, la
  paire restée ; il lit maintenant ces paires (`_mates_iso_rules`, en lecture seule). Figés :
  `test_inv1_release_i3_a_release_takes_off_a_nics_pair_on_an_nsg_it_read_for_another_nic`,
  `test_inv1_release_u1_a_live_nics_pair_left_by_its_release_never_cuts_a_new_vm`,
  `test_inv1_unblock_i7_an_unblock_looks_where_its_entry_places_the_nic` et
  `test_inv1_release_verify_a_partial_release_is_never_verified_with_the_other_nics_pair_left` ; la garde
  du NSG partagé et la lecture unique, dans `test_release_away.py` ; M9040–M9044. *Limites connues* : sur
  un tel NSG, seule l'empreinte de 128 bits d'une autre carte est prise — ses noms d'avant SEC-H (6 ou
  8 hex) et d'avant L24 y restent, sans être dits. *INV2 (#1466, 04/12)* : `reset --from-azure`
  (`sweep_vm_rules`) avait le même défaut — dans le monde de I3, nsg-subnet lu pour db-nic-1, la paire de
  db-nic-0 laissée, `swept` dit ; il retire maintenant ces paires sur un NSG qu'il lit (`_mates_swept`, par
  `_mates_iso_rules`), la même garde (`_held_by_turned`), et la machine juge son `swept` comme le `released`
  de la levée (`_released`). Figé : `test_inv2_reset_takes_off_a_nics_pair_on_an_nsg_it_read_for_another_nic` ;
  M9711.
- *La porte de release de la 0.7.3 (02/12, #1467, run 46782588280, graine 797519177, 2 000 séquences ; INV3,
  #1468).* L1, rejoué à l'identique sur `main` f0d067b8 et jusqu'à la v0.7.0, réduit pas à pas à six pas.
  *Du produit* ; l'oracle est juste (`_ack_holds` demande, règle par règle et NSG par NSG, que ce que la
  carte lisait intact tienne encore : Azure applique les règles d'un NSG, quoi qu'un autre NSG tienne sous
  le même nom). api isolée par quarantaine, bloquée sur le NSG de sa carte (nsg-api-nic), ses règles ôtées
  par un `apply` ; bloquée de nouveau, le blocage passe sur le NSG du sous-réseau (nsg-edge, `moved_from`) :
  une entrée fusionnée qui nomme la même règle sur les deux NSG. Sa deny entrante retournée sur nsg-edge, la
  passe dit le blocage parti — `r` et `r-out` par leur nom, absents de nsg-api-nic —, l'opérateur acquitte.
  Puis la `-out` de nsg-edge, intacte à la carte, retournée à son tour : le relevé de la carte ne gardait
  que les noms (`_situation`), `r-out` y était déjà ; les cartes ouvertes, les mêmes ; sa signature changée
  mais lue les deux fois (`_read_both` ne compte qu'une suppression). « Pas pire », le silence
  (`still_said`), et rien de reposé hors de human_only. *Corrigé* : la vérification dit les règles qu'elle
  lit parties, par NSG (`rules_gone`, `gone_by_nsg.py`, noté par `_block_pair_state`) ; la carte
  les garde (`gone_at`) ; une règle de plus partie sur son NSG est pire (`_worse`), dite de nouveau, ou
  reposée une fois hors de human_only ; `drift_meet` garde ce qui l'était des deux côtés ; `rules_gone` reste
  à la réaffirmation (`_REASSERTION_ONLY`, ce que voit le modèle ne change pas). Une entrée d'avant, sans
  `gone_at` : par les noms, comme avant. Figé :
  `test_inv3_a_rule_turned_on_one_nsg_said_gone_on_the_other_by_its_name_is_put_back_or_said` (les deux
  modes) ; M9045–M9048. *La relecture (02/12)* : à côté d'un côté absent, `_block_pair_state` rend « absent » d'abord, et l'autre
  côté, présent mais retourné, n'était pas noté parti : noté maintenant (`altered_sides`, ce que rend la fonction
  inchangé), M9049. Une carte d'avant, sans `gone_at`, ne se redit pas parce qu'une vérification dit maintenant
  `rules_gone` (les deux modes), M9050. *Un choix, face à MUT3 (M3282)* : `_read_both` ne compte que les règles lues
  les deux fois — une règle que la vérification de la carte n'a pas lue (son NSG illisible) n'est pas « supprimée »
  quand elle manque ensuite. `gone_at`, lui, compte toute règle lue partie maintenant que la carte ne disait pas
  partie, lue ou non à la carte : une règle illisible à la carte, puis lue partie, est « pire », et la carte est
  redite. L'asymétrie est voulue (l'Orchestre, 02/12) : redire sur une information nouvelle, une carte de trop,
  plutôt que se taire sur un inconnu ; MUT3 garde l'autre sens, ne pas dire supprimé ce qu'on n'a pas relu.
- *Un défaut du produit trouvé (RSM2a, 22/11, #1057).* À 2 000 exemples : une paire de périmètre sur le NSG
  ôté du sous-réseau, une règle d'autorisation ajoutée sur ce NSG détaché — la passe dit le blocage
  « contourné » par elle, n'écrit rien, et ne dit ni la disparition ni la carte non couverte, alors que la
  carte n'a plus aucun NSG. La table le dit parti ; « contournée » suppose la tenue intacte. Non corrigé ici
  (la famille de RSM3) : figé en `xfail` strict
  (`test_a_perimeter_on_an_nsg_taken_off_its_subnet_is_not_said_bypassed`, ses préconditions vérifiées hors
  du `xfail`), et excusé par la machine, lui seul (`_known_1057` : la seule paire de périmètre, partie pour
  sa seule place sur un NSG ôté d'un sous-réseau, et une carte « contourné » qui nomme ce NSG), jusqu'au
  correctif. M7048 et M7049 gardaient l'excuse contre un élargissement (`test_the_excuse_of_1057_is_1057_alone`).
  **Corrigé (RSM3, #1036, 24/11)** : la vérification d'un périmètre seul demande d'abord si le NSG de sa paire gouverne encore une carte de la VM (`_pair_at_home`, avant le contenu et la préséance) ; sinon, la paire est partie, dite sur une carte du blocage (`perimeter_off`), jamais reposée. Le `xfail` passe, il est devenu un test normal (les deux modes) ; `_known_1057` est retiré de l'oracle, M7048 et M7049 avec lui (`test_no_excuse_is_left_for_an_nsg_taken_off` : l'oracle n'excuse plus rien de cette famille).
- *Un autre défaut du produit, la même famille (la nuit n° 50, 24/11, graine 511946931, tête de la PR).* Une
  VM bloquée sur son sous-réseau et pour elle-même (une entrée fusionnée, sa carte sur son propre NSG), puis le
  NSG du sous-réseau ôté : la paire reste, intacte, sur un NSG qui ne gouverne plus rien, et les autres VM du
  sous-réseau sont de nouveau atteintes. La vérification lit la paire fusionnée par son contenu, sur le NSG
  qu'elle nomme, sans demander s'il gouverne encore le sous-réseau (`verify_block.py`, la paire de
  `_merged_perimeter`) ; la VM tient par sa propre règle, le contrôle dit `True`, la passe ne dit rien. De même
  sur `main` (le produit n'est pas touché par RSM2a ; sa machine n'ôte jamais le NSG d'un sous-réseau). Onze
  pas la nuit, quatre à la main : figé en `xfail` strict
  (`test_a_merged_perimeter_on_an_nsg_taken_off_its_subnet_is_said`, ses préconditions hors du `xfail`).
  Non corrigé ici, ni excusé par la machine : RSM3 (#1036) le corrige, avant RSM2b et I3Xb (décision de Jonathan
  du 24/11), et RSM2a fusionne après la nuit verte de RSM3.
  **Corrigé (RSM3, #1036, 24/11)** : la paire d'une entrée fusionnée est lue partie quand son NSG ne gouverne aucune des cartes que la vérification lit (`_pair_off`) ; la VM tenue par ses propres règles, la vérification reste `True` et porte `perimeter_off`, comme `perimeter_gone` (I3W) ; la passe le dit sur une carte du blocage, n'écrit rien, et ne repose que les règles de la VM si elles sont parties aussi. Le `xfail` passe, devenu un test normal (les deux modes).
- *La relecture de RSM3 (25/11).* Une écriture sans lecture restait : les cartes de la VM illisibles à la vérification (un 429), la paire était lue « chez elle » et, partie, reposée sur le NSG de remplacement que portait le sous-réseau à l'écriture. Corrigé : les cartes illisibles, une paire entière est non lue (`pair_unread`) ; aucune repose n'écrit la paire sur `perimeter_off`, `pair_unread` ou `nics_unread` (`_pair_not_home`) — faute de lecture, elle est reportée, jamais dépensée : les règles de la VM reposées une fois (`reasserted_at`), la paire seule notée (`pair_deferred`), reposée une fois sur son propre NSG par la passe suivante qui lit, la marque effacée quoi qu'il réponde ; dans un épisode, la VM au plus une fois, la paire au plus une fois de plus (seconde et troisième relectures, 25/11) ; et une repose refuse un autre NSG que celui que l'entrée enregistre (`refused_elsewhere`, `perimeter_nsg_now`). La carte dit les trois causes possibles (ôté, remplacé, la VM changée de sous-réseau), et « les autres VM du sous-réseau ne sont plus couvertes » seulement sous les deux premières. La limite connue du 25/11 (relecture de RSM3 : un NSG partagé par deux sous-réseaux de la VM, ôté d'un seul, gardait la paire lue chez elle tant qu'une carte de la VM restait derrière lui, sur l'autre sous-réseau ; les VM du sous-réseau d'où il avait été ôté n'étaient plus couvertes, et rien ne le disait) est **corrigée** (RSM3b, #1329, 30/11, décision de Jonathan du 25/11 : un lot de suite) : l'entrée note à la pose le sous-réseau que la paire protège (`perimeter_subnet`), et la paire est partie dès que son NSG n'y est plus ; sa cause est dite (`perimeter_cause` : `removed`, `replaced`, `moved` — la VM partie d'un sous-réseau qui le porte toujours, un cas à lui). Une entrée d'avant, sans ce champ, garde le critère de RSM3 ; rien n'est réécrit en masse. La machine tire ce monde (`data_shared`) ; l'oracle lit la paire partie hors du sous-réseau où elle a été posée. Relecture de RSM3b (30/11) : le sous-réseau noté supprimé (un 404) retombe sur le critère de RSM3 et ses mots, jamais « illisible » sans fin ni `moved` (troisième relecture) ; une repose garde le sous-réseau noté (le même NSG, le même périmètre) ; il est tiré de la lecture de la carte primaire. Limites connues : la primaire partie sur un sous-réseau qui porte aussi le NSG de la paire, le sous-réseau noté en recevant un autre, est dite `replaced` — la VM lue non couverte alors que la paire la couvre encore là où elle est, prudent, rien n'est écrit ; la machine ne déplace aucune carte d'un sous-réseau à l'autre : `moved` n'est prouvé que par des tests unitaires ; une entrée sans le champ (d'une version antérieure) garde la limite de RSM3.

**E8 — Rien ne juge ce que la passe dit d'une VM supprimée (mesuré, M1–M3).**
- *Le code.* Une isolation : la carte « non vérifiée » (« (ResourceNotFound) … »), jusqu'à la levée.
  Un blocage : la même carte, ou « a disparu ; le reposer a échoué : (ResourceNotFound) … ». Rien n'est
  écrit. Et le texte de la carte d'un blocage dit « La vérification **de le** blocage »
  (`reassert_cards.py:320`, `:352` au commit `7a74a120`, la règle de lecture du §5 : `say_unverified`, qui
  compose « le blocage de … », et `_unverified_reason`, « La vérification de … »).
- *L'oracle.* `live` exclut une VM supprimée (`inv:723-725` au commit `7a74a120`, la propriété `live`) ;
  `_block_cards_true` et `_isolation_cards_true` sautent ses cartes ; I5 ne la regarde pas.
- *Proposition.* **Corriger le code** (Q6) : une carte à elle, « la VM n'existe plus », avec la commande
  de levée (qui sait lever une VM partie, I7S), fermée à la levée ; et « du blocage » (RSM3). **Corriger
  l'oracle** : une carte de la passe sur une VM supprimée ne dit jamais « reposé » ni « reste bloquée »,
  et aucune écriture ne vise ses règles hors du balayage des orphelines.
- *Fait, pour le code (RSM3, #1036, 24/11).* Sa carte à elle (`vm_gone`, action `review_gone_vm`), avec la commande de levée ou de déblocage, fermée à la levée ; la carte « non vérifiée » se ferme ; aucune repose tentée, rien n'est écrit. La VM n'est lue partie que sur son propre 404 (`vm_gone`), et seulement là où la vérification lève, ne conclut pas, ou dit des règles parties sans avoir lu les cartes. « du blocage » corrigé. L'oracle reste à écrire : la machine supprime une VM, mais aucune propriété ne juge encore la carte (tests unitaires seuls, `tests/unit/test_reassert_gone.py`).
- *Fait, pour l'oracle (RSM3b, #1329, 30/11).* Après chaque passe sans faute, `_deleted_vm_said` : une VM que le test a supprimée, son isolation ou son blocage encore enregistré, a sa carte `vm_gone`, une seule quelles que soient les passes ; rien n'est écrit de ce que son état nomme (hors ce qu'une VM vivante nomme aussi : une paire de périmètre partagée) ; levée, sa carte est fermée. Une tenue qu'une opération tient n'exige pas sa carte : elle se lit dans le journal du test (`_iso_held`, `_block_held`, RSM2b ; relecture de RSM3b), jamais dans les marques du code. Limite : « levé » se lit encore dans l'état du code (l'isolation ou l'entrée de blocage absente), pas dans le journal des levées — un état effacé à tort ferait taire l'exigence de la carte (I8 et la cohérence de l'état le jugent à part). Sa première trouvaille, à 200 séquences : une règle de la VM retournée en allow avant sa suppression, la vérification lisait le contournement sur les placements seuls, sans les cartes, et la passe disait « contourné » d'une VM qui n'existe plus. Corrigé : la VM est demandée partie dès que la vérification conclut sans avoir lu ses cartes (`reassert_gone.checked`). Tests : `test_invariant_regressions.py` (RSM3b).
- *L'oracle corrigé (DEL1, #1388, 30/11).* La nuit du 30/11 (13:46) a trouvé E8 en conflit avec A3 : Db--01 bloquée (une règle par carte sur le NSG du sous-réseau), supprimée, son blocage toujours enregistré ; Azure donne les deux adresses de db-nic-1 à deux VM neuves, l'une isolée par Glorfindel, l'autre tenue pour rien. La passe, en `non_disruptive`, réduit la règle de db-nic-1 à l'adresse de la VM isolée et libère l'autre (U1G) : ce que la propriété du balayage exige (`orphan_sweep`, le démontage ; sans la réduction, « U1: live VMs still cut off by orphan rules after the sweep »), et ce que la proposition d'E8 et la table (§3.3) donnaient déjà au balayage. L'oracle de RSM3b ne comptait pas un retrait (un `rule.delete`), mais comptait la réduction (un `rule.write`). **L'oracle avait tort, pas le code** : il lit maintenant cette écriture dans le monde du test (`_freed_by_the_sweep`), jamais dans les marques du code — une deny avant et après la passe, rien de changé que ses adresses de son côté, moins nombreuses et pas aucune, chacune ôtée tenue par une carte vivante ; une règle de la VM réécrite en entier, élargie, retournée ou changée sur son autre côté reste une écriture pour elle (M8864, M8865). Tests : `test_invariant_regressions.py` (DEL1).
- *L'oracle resserré (DEL1b, #1393, 30/11).* La relecture de DEL1 a trouvé l'exemption plus large que le balayage. Une réduction à l'envers (l'adresse de la VM tenue ôtée, celle de la VM tenue pour rien gardée) passait : « chaque adresse ôtée tenue par une carte vivante » ; la passe suivante retirait le reste, et E8 ne le disait jamais. Et E8 jugeait l'effet net de la passe : une écriture fautive de la règle (élargie à toutes les adresses), puis sa réduction dans la même passe, se lisait comme la réduction seule. L'exemption demande maintenant que chaque adresse ôtée soit celle d'une carte vivante que ce NSG gouverne (la sienne ou celle de son sous-réseau), d'une VM hors `_held()` au début de la passe — ce que le balayage lit (`_held_vms`) —, et que la règle n'ait qu'une écriture, et aucun retrait, dans la passe (le journal du test depuis son début). Les mutants : M8879 (la réduction à l'envers), M8881 (élargie puis réduite), M8883 (une carte lue coupée par un NSG qui ne la gouverne pas), que l'oracle de DEL1 laissait passer ; M8880 et M8882, la réaffirmation qui réécrit les règles d'un blocage ou d'une isolation d'une VM supprimée, pour la clause « rien d'écrit ». Tests : `test_invariant_regressions.py` (DEL1b).

**E9 — Sept situations n'ont aucun invariant.**
- la carte `unverified` (une vérification qui échoue est dite) ;
- la carte des passes sautées (SEC-H) ;
- la carte d'une levée ou d'un déblocage périmés (`time_passes` avance l'horloge, et seul I9 juge) ;
- l'alerte seule d'une configuration illisible, et le mode retenu par la préparation (la machine
  remplace `_mode`, `inv:4375`) ;
- la carte `rule_left` (I4A) ;
- une quarantaine détachée d'une carte dont l'état est perdu : ni le code ni l'oracle ne la lisent ;
- une passe sous faute ne doit rien dire : seuls I5, I9 et I10 y sont jugés.

Des tests unitaires tiennent les cinq premières (`tests/unit/test_reassert.py`,
`test_reassert_verified.py`, `test_reassert_status.py`, `test_watch_loop.py`, `test_glorfindel.py`). *Proposition* : écrire la
règle, c'est-à-dire cette table, et ne pas ajouter d'oracle pour elles. Pour la quarantaine détachée sans
état, c'est une limite à écrire, pas un oracle : sans état, rien ne dit que la carte était la nôtre (I5).
Elle se dit dans [`docs/azure.md`](../azure.md#détails-azure-à-connaître) (« Isolation JIT par NSG de
quarantaine », la limite R-A06, écrite par DOC20, #1685) ; la limite connue d'I1S est à la levée, plus haut dans la même liste.

**E10 — « Coupée » se juge encore sur les sondes pour une isolation (relecture d'I3Xb, 27/11).**
- *Le code.* Une isolation coupe la carte de tout, en entrée et en sortie, sur tout port et tout protocole ;
  sa vérification lit nos deny dans les NSG du client et le modèle de préséance, comme pour un blocage.
- *L'oracle.* `_open` lit les sondes (`PROBES`, `tests/unit/fake_azure.py`) : toutes en TCP, sauf le DNS, et
  sur des ports fixés (22 et 443 en entrée, 443, 445, 53 et 80 en sortie). Une deny d'isolation passée en UDP
  puis retournée en autorisation, ou une autorisation sortante vers Internet sur 22, échappe à toutes les
  sondes. I1 (« jamais plus ouverte que sa conception ») et I3 (« reposée une fois », une vérification
  `True`) sont jugés sur elles : la ligne « intacte » du §4 est encore plus faible que le produit pour une
  isolation.
- *Proposition.* **Corriger l'oracle** (I3Xc, une suite possible) : les voies d'une isolation sur des voies
  écrites comme `ATTACKER_WAYS` (chaque pair, entrée et sortie, des ports nommés et un autre, TCP et UDP),
  avec la même garde que celle d'I3X (elles couvrent chaque port et protocole que la machine écrit). Le coût
  est à mesurer : `_open` sert à presque chaque invariant, bien plus souvent qu'`_attacker_flows`.

---

## 6. Les lots qui suivraient

**Où ils en sont (27/11).** RSM2a (#1033) et RSM3 (#1036, #1057) ont fusionné ensemble le 25/11 (PR #1059),
puis REL068b (#1209) a corrigé la marque `perimeter_off_said` le 26/11. RSM4 ne se fait pas (Q5 = 1). RSM2b
(#1034) est fait le 27/11, I3Xb (#1035) aussi (E4). RSM5 (#1037) : le résumé de `docs/glorfindel.md`, l'histoire dans
`docs/historique.md`, la table relue sur le code. RSM3b (#1329, 30/11) : le sous-réseau de la paire noté à la pose, la limite connue
de RSM3 corrigée ; la machine juge la carte d'une VM supprimée (E8).

Dans l'ordre, si Q1, Q2, Q3, Q4 et Q7 prennent l'option recommandée. Les mutants sont estimés ;
l'Orchestre donne les plages. RSM2a, RSM2b et I3Xb touchent tous `tests/unit/test_invariants.py` : ils se
suivent, sans se chevaucher. Les autres options changent le plan :
- **Q2 = 2** (retournée = contournée, la règle de L1Nc gardée) : RSM2a garde `_ack_holds` tel quel et ne
  lit plus la deny retournée comme partie ; son mutant « une deny retournée lue présente » tombe. C'est
  alors le produit qui change : la deny retournée dite sur la carte `bypassed`, plus réécrite ni redite
  « a disparu ». Ce lot de produit est à cadrer ;
- **Q3 = 2** (les marques gardées) : RSM2b ne se fait pas, et ses trois mutants tombent ; l'exception à A0
  s'écrit dans la docstring de la machine ;
- **Q4 = 2** (pas de L1 d'une isolation après chaque passe) : RSM2a perd cette partie, et son mutant
  « L1 d'une isolation coupée » tombe ;
- **Q5 = 1** : RSM4 ne se fait pas ;
- **Q1 = 2** : RSM5 ne se fait pas, et la table reste une photo du 21/11.

| Lot | Session | Contenu | Ce qu'il prouve | Taille | Mutants |
|---|---|---|---|---|---|
| **RSM2a** — la tenue lue une fois, dans le monde du test | Glorfindel (tests) | un classement par carte (intacte, partie, contournée, inconnue), du monde du faux Azure ; L1 d'un blocage par contenu ; L1 d'une isolation après chaque passe ; `_ack_holds`, `_open_said`, `bypassed()` sur lui ; le monde tire le NSG ôté d'un sous-réseau (E1, E2, E5, E7) | L1Nc re-mesurée d'abord (sa graine du 15/11 rejouée sur 7a049aca et sur `main`) ; les séquences figées de L1N, L1Nb, L1Nd, L1V, I3X et I9A passent ; celle de L1Nc et `test_a_block_deny_turned_after_an_acknowledged_perimeter_loss_is_no_worse` changent avec Q2 ; 2 000 exemples ; une nuit verte | M | **5** : une deny retournée lue présente ; une ancienne adresse lue tenue ; L1 d'une isolation coupée ; le classement lu dans la vérification du code ; le NSG du sous-réseau jamais tiré |
| **RSM2b** — les exemptions du journal du test | Glorfindel (tests) | la machine note les opérations qu'elle a vues coupées ou partielles ; `_block_held`, `_gone_said`, `_bypass_said`, `_said_on_its_own` le lisent, jamais les marques (E3) | M13 et M5321 restent attrapés ; 2 000 exemples | S–M | **3** : une marque `partial` du code qui exempte ; `releasing_at` lu dans l'état ; le journal jamais fini |
| **I3Xb** — les voies de l'attaquant dans `_attacker_flows` | Glorfindel (tests) | `ATTACKER_WAYS` pour « reposé une fois », « reste bloquée », `verify_block_ip` vrai, `_open_said` ; le coût mesuré (E4) | M5331 attrapé par la machine seule, pas seulement par ses cas figés | S | **2** : une sortie sur 22 lue fermée ; une sortie en UDP lue fermée — 3 faits (M7054–M7056) |
| **RSM3** — ce que la passe dit de ce qui n'est plus là | Glorfindel | la VM supprimée (Q6) ; « du blocage » ; la branche « jamais couverte » qui dit le NSG de la paire hors du sous-réseau ; `docs/azure.md` (E7, E8) | les tests unitaires ; la machine, sur une VM supprimée puis sur un NSG ôté du sous-réseau | S | **3** : la carte « non vérifiée » d'une VM partie revenue ; « autre subnet » revenu ; une repose tentée pour une VM partie |
| **RSM4** — si Q5 = 2 : une isolation redite quand elle empire | Glorfindel | `_worse` pour une isolation, la carte nomme ses cartes réseau | les tests unitaires ; L1 d'une isolation (RSM2a) | S | **2** : le pire ignoré ; la carte qui ne nomme rien |
| **RSM5** — la section de `docs/glorfindel.md` autour de cette table | Glorfindel ou General | les cinq paragraphes (29 Ko) deviennent un résumé et un lien ; l'histoire, lot par lot, va dans `docs/historique.md` | `scripts/check_paragraphs.py` : rien de perdu | S | **0** |

Aucun de ces lots ne touche `_SYSTEM_PROMPT`, `_build_user_message()` ni `few_shot_examples.yaml`, et
aucun ne demande de run de bout en bout. Aucun ne touche le banc.

**Une suite possible, après RSM6 (non codée).** La promesse de la carte d'une paire reportée n'a pas
d'oracle : L1 est tenue par la carte « le reposer a échoué » en attente, et aucune propriété ne lit ce
qu'elle promet ; lire son texte serait lire une marque du code (A0). Le relecteur de RSM6 propose un oracle
tiré du journal du test : après une passe dont le seul défaut est une lecture refusée (un 429 sur le
sous-réseau au moment de l'écriture) et qui n'a rien écrit, une passe suivante sans faute, hors
`human_only`, écrit la paire sur le NSG de l'entrée, une fois. Il jugerait le geste, pas le texte. À
cadrer en lot, avec sa plage de mutants.

---

## 7. Les questions à Jonathan

Posées une à une par l'Orchestre. L'option recommandée vient en premier, avec sa raison. Rien n'est décidé
à sa place.

**Les réponses de Jonathan (21/11), écrites par RSM2a.** Q1 : 1 (la table est la référence). Q2 : 1 (une
deny retournée est disparue, comme le code le fait ; la règle de L1Nc renversée, après sa re-mesure). Q4 : 1
(la disparition d'une isolation jugée après chaque passe, par les flux du monde). Q7 : 1 (l'oracle d'abord :
RSM2a, RSM2b, I3Xb, RSM3, RSM5). Q3, Q5 et Q6 n'ont pas de réponse écrite ici ; RSM2a suit la règle telle
qu'elle est pour Q5 (une carte par épisode). _(RSM5, 27/11)_ : les sept réponses sont dans le commentaire de clôture de
#1018, le 21/11 entre 20:36 et 20:42 UTC, chaque fois l'option 1 : Q3 (les exemptions de L1 du journal du
test, RSM2b), Q5 (une carte par épisode, pas de RSM4) et Q6 (une carte à elle pour une VM supprimée, faite
par RSM3) comprises.

**Q1 — Cette table devient-elle la référence de la réaffirmation ?** (§3, §5)
1. **Oui (recommandée).** Un changement de la réaffirmation, du code ou de l'oracle, la met à jour dans la
   même PR, comme la doc aujourd'hui. Un écart entre le code et un oracle se tranche d'abord dans la
   table : la règle écrite, puis le code ou l'oracle. C'est ce qui a manqué aux trois défauts d'oracle, et
   ce qui laisse L1Nc en débat.
2. Non : la table reste une photo du 21/11, et la doc garde ses paragraphes par lot.

**Q2 — Une deny à notre nom retournée en autorisation, sur un blocage : disparue ou contournée ?** (§2.3,
E1)
1. **Disparue, comme le code le fait (recommandée).** C'est ce que le code fait, et c'est mesuré : M4, et
   après un acquittement, sur la séquence de L1Nc (§1.1). La règle est à notre nom : la réécrire ne touche
   rien du client (I2). La carte « contourné » reste aux règles d'un tiers, que Glorfindel ne retire
   jamais. L'oracle la compte disparue (RSM2a). **Cette option renverse la règle que L1Nc a écrite dans
   `_ack_holds`** (une deny retournée n'a pas disparu) : son cas figé change avec RSM2a, après la re-mesure
   de L1Nc.
2. Contournée, comme L1Nc l'a écrit dans l'oracle : le code la dirait sur la carte `bypassed`, ne la
   réécrirait plus et ne la redirait plus « a disparu ». C'est un changement de produit : celui qui
   retourne notre règle garderait la main sur elle.

**Q3 — Les exemptions de L1 (une opération qui tient la tenue) : du journal du test, ou des marques du
code ?** (E3)
1. **Du journal du test, comme I9 et L1B (recommandée).** A0 entier : un défaut qui pose une marque à
   tort ne fait plus taire L1, L3 et le contournement.
2. Garder les marques, et écrire l'exception à A0 : une marque fausse fait taire ces trois oracles pour
   sa tenue.

**Q4 — La disparition d'une isolation jugée après chaque passe ?** (E5)
1. **Oui, comme celle d'un blocage, par les flux du monde (recommandée).** Mesurée à 2 000 exemples et sur
   une nuit avant la fusion. L'Orchestre sait d'avance que la machine peut rougir sur des défauts anciens
   du produit, et que chacun aura son issue.
2. Non : les deux règles composées et les cas figés suffisent.

**Q5 — Une isolation dite, qui empire (une carte de plus sans isolation) ?** (E6)
1. **Écrire la règle telle qu'elle est : une carte par épisode (recommandée).** Sa carte dit déjà le pire
   (« la VM n'est plus isolée ») ; une carte de plus n'apprendrait rien à l'opérateur.
2. La redire, comme un blocage, et que la carte nomme ses cartes réseau (RSM4).

**Q6 — Ce que la passe dit d'une VM supprimée ?** (E8)
1. **Une carte à elle, « la VM n'existe plus », avec la commande de levée, fermée à la levée
   (recommandée).** Rien n'est écrit. La carte « non vérifiée » et « le reposer a échoué :
   (ResourceNotFound) » ne la disent plus à mots couverts. La levée d'une VM partie existe déjà (I7S).
2. Garder la carte « non vérifiée », qui dit l'erreur sans nommer la cause ; seul « du blocage » est
   corrigé.

**Q7 — Dans quel ordre ?** (§6)
1. **L'oracle d'abord (RSM2a, RSM2b, I3Xb), puis les textes (RSM3), puis la doc (RSM5) (recommandée).**
   Un oracle qui dit la table trouve les écarts du produit avant qu'on les corrige un par un.
2. Les textes d'abord : ils sont petits, et c'est ce que l'opérateur voit.
