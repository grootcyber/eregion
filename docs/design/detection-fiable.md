# La détection fiable sur les VM visées : la mesure (DET1, #1518)

_Le critère 5 de la 1.0 (`ROADMAP.md`, « Critères avant le mode autonome ») : « Détection fiable sur les
VMs visées ». Avant DET1, il disait ce qui était fait (l'attribution, L21 ; la couverture visible, P4) et
« reste à la constater sur le parc visé », sans dire comment. Cette page dit la mesure, la commande qui
la calcule, et le geste de Jonathan qui la lance sur Imladris (anciennement H0). Le parc visé, pour la 1.0, est le banc
(décision du 30/11). Code : `glorfindel/detection_reliability.py`, la commande dans
`glorfindel/detection_reliability_cli.py` ; tests : `tests/unit/test_detection_reliability.py` ;
mutants M9219–M9226, M9255–M9260 (après la première relecture, 02/12), M9269 (après la seconde)._

## 1. La mesure

**Les VM visées** : chaque VM que la découverte de la watch tient (`~/.glorfindel/discovered_assets.json`,
son Heartbeat), plus chaque VM qu'une règle nomme par son id. Jamais celles d'un backend dédié (un autre
tenant, TEN3). `--vm NOM` restreint la mesure à une VM. Une instance de scale set n'est pas mesurée, elle
est comptée à part.

**Les règles qui concernent une VM** : chaque règle chargée comme la watch la charge (la base livrée, puis
la couche du client), qui routerait une ligne vers cette VM, comme `RulePoller._targets` la route : une
règle `assets: [auto]` concerne les VM que la découverte tient **sur le backend qu'elle nomme** (une règle
`auto` sans backend, la forme qu'une approbation écrivait avant P1, n'en concerne aucune : elle est dite à
la fin, « Rules that route a line to no targeted VM ») ; une règle écrite pour l'id d'une VM concerne cette
VM. Une VM que seule une règle nomme, absente de la découverte, n'est concernée que par cette règle : le
registre ne la liste pas, aucune règle `auto` ne lui route de ligne. Une règle d'Entra ID concerne le tenant,
pas une VM : elle est listée à part, hors de la mesure. Une VM exclue d'une règle (`exceptions[]`) a cette
case **écartée** : c'est le choix de l'opérateur, il est dit, et il ne compte jamais comme surveillé. Une
règle de la base que la couche du client éteint est dite (« its technique is detected on no VM »).

**Une case (VM × règle)** se lit sur cinq questions :

| Question | Où elle se lit | Les états |
|---|---|---|
| **La règle lit-elle ?** | `rule_status.json` (la watch l'écrit à chaque passage) | `ok` ; `degraded` (sa requête a tourné, une étape de lecture après elle a échoué : les lignes lues telles quelles) ; `error` (sa dernière requête a échoué) ; `stalled` (aucun passage depuis trois de ses intervalles, cinq minutes au moins : la watch, ou son fil, s'est arrêtée) ; `never` ; `unbound` (aucun workspace : elle n'interroge rien) |
| **Est-elle nourrie ?** | pour une table que la VM envoie elle-même (le plan des données routé par `_ResourceId` : Perf, Syslog), **la dernière ligne de cette VM**, lue par `--live` ; pour une table que la VM n'envoie pas (le journal d'activité, les journaux du stockage), la fraîcheur de la watch (`log_freshness.json`, LOGF1) | `fresh` ; `silent` ; `unknown` (la lecture a échoué) ; `unverified` (non lue : sans `--live`) |
| **Nomme-t-elle la VM sans ambiguïté ?** | les clés que sa requête prouve (`proven_keys`, SEC-A4) | `resource` (chaque ligne nomme sa VM par l'id qu'Azure a écrit) ; `address` (par l'adresse privée de l'appelant ; une adresse que deux VM portent n'est celle d'aucune : non attribuée, dite, L21) ; `none` (ses lignes ne nomment aucune VM) |
| **Quand a-t-elle tiré ?** | les cartes (`escalations.jsonl`) : sa dernière carte sur cette VM, hors exercice | une date, ou jamais |
| **Est-elle prouvée ?** | sa dernière carte sur cette VM **dans une fenêtre d'exercice déclarée** (B2, `source: exercise`) : la règle a tiré sur une injection, et la watch l'a écrit | son âge en jours, face aux 30 jours de l'indicateur |

**Ce qui fait « aveugle »** : une case est **aveugle** quand la règle ne peut router aucune ligne vers la
VM (`none`), n'interroge pas (`error`, `stalled`, `never`, `unbound`), ou lit une table muette pour cette
VM (`silent`). Elle est **inconnue** quand sa nourriture n'a pas pu être lue (`unknown`), ou ne l'a pas été
(`unverified`). Elle est **surveillée** sinon. Le seuil : une ligne de la VM dans l'heure (`--fresh-hours`,
1 par défaut, la fenêtre de l'audit P4) ; pour une table du workspace, le seuil de la watch
(`GLORFINDEL_LOG_SILENT_HOURS`, 24 h).

**Ni la dernière détection ni la preuve ne rendent une case aveugle** : une VM calme ne tire rien, et
c'est juste. Elles sont dites, pour qu'on voie ce qui n'a jamais été éprouvé ; l'âge de la dernière preuve
reste l'indicateur 5 de la finalité (la matrice de couverture, C1).

**Une VM** est :

- **sans Heartbeat** depuis plus de 15 minutes : « sans Heartbeat » ne dit pas « éteinte ». Une VM
  allumée se tait aussi quand son agent tombe ou que sa DCR lui est retirée, et c'est la panne qu'une VM
  aveugle doit révéler. **Décision de Jonathan du 02/12 : « lire l'alimentation ».** Avec `--live`, la
  mesure lit l'état d'alimentation de chaque VM visée, dans sa vue d'instance (l'adaptateur Azure,
  `vm_power`, en lecture seule : le droit `Microsoft.Compute/virtualMachines/instanceView/read` du rôle
  Reader, que la watch d'Imladris tient déjà) :
  - arrêtée ou désallouée (`stopped`, `deallocated`) : **éteinte** (`off`), dite à part, jamais fiable,
    jamais aveugle ;
  - en marche (`running`) : **aveugle**, « running, no Heartbeat: its agent or its DCR stopped » (ou la
    découverte de la watch ne lit plus le Heartbeat) ;
  - illisible (une erreur, un 403, une vue sans état) ou entre deux états (`starting`, `stopping`…) :
    **inconnue** — la mesure au mieux inconnue, code 3, jamais fiable.

  Sans `--live`, l'alimentation n'est pas lue : la VM est **inconnue**, « off, or its agent / its DCR
  stopped: run with --live to tell », et la mesure au mieux inconnue (code 3) ;
- **aveugle** : elle n'a pas d'id de ressource (aucune règle ne lui route une ligne), c'est une machine Arc
  (`microsoft.hybridcompute/machines` : le RulePoller ne route une ligne que par l'id d'une VM Azure,
  SEC-A4), aucune règle ne la surveille (chacune écartée, ou aucune), ou une de ses cases est aveugle ;
- **inconnue** : une case est inconnue ;
- **fiable** sinon.

**La mesure** est **fiable** quand au moins une VM visée est allumée et que chaque VM allumée est fiable ;
**rien** (`nothing`) quand aucune n'est allumée. Code de sortie : 0 fiable, 3 inconnue seulement, 1
sinon (aveugle, rien de mesuré, une VM demandée introuvable, la config que la watch refuse).

## 2. Ce qu'elle lit, et pourquoi une lecture de Log Analytics

Tout ce que la mesure peut tirer de la watch, elle le tire de ses fichiers : l'état des règles, la
découverte, la fraîcheur, les cartes. Aucun modèle, aucune action, rien d'écrit.

**Une seule chose n'y est pas** : si **cette VM**, et non le workspace, envoie les lignes que ses règles
lisent. La fraîcheur de la watch (LOGF1) est par table et par workspace : une ligne Syslog de bree garde
Syslog frais, même si gondolin n'envoie plus rien. L'audit d'une VM (P4) le lit, mais à la demande, et ne
le garde pas. `--live` lance donc **une requête par table et par workspace** (Perf et Syslog sur la base
livrée : deux requêtes), écrite par le code, en lecture seule :

```kusto
Syslog
| where TimeGenerated > ago(24h)
| summarize LastIngest = max(ingestion_time()) by ResourceKey = tolower(_ResourceId)
```

La date est celle de l'arrivée de la ligne (son ingestion), comme LOGF1. Chaque requête a son délai
(`--query-timeout`, 30 s) ; une lecture qui échoue ou ne répond pas est une erreur, jamais « aucune
ligne ». Sans `--live`, la mesure ne peut pas être fiable : une case d'une table de la VM est
`unverified`.

**L'alimentation, aussi, n'est pas dans les fichiers de la watch** : `--live` lit la vue d'instance de
chaque VM visée, une lecture par VM, par l'adaptateur (`vm_power`, déclaré dans l'interface de fournisseur,
CTR5 ; `glorfindel/providers/azure/power.py`), avec le même délai. Une lecture qui échoue est une erreur,
jamais « arrêtée ». La lecture passe par la garde d'abonnement de l'adaptateur (`_same_subscription`,
comme `verify_isolation`) : une VM d'un autre abonnement que celui de la watch n'est jamais lue, car son
homonyme désalloué dans l'abonnement de la watch la ferait dire éteinte alors qu'elle tourne aveugle ; elle
est refusée, donc inconnue (relecture du 02/12, M9269).

## 3. Ses limites

- **Surveillée n'est pas détectée.** Une case surveillée dit que la règle lit des lignes de la VM qu'elle
  sait lui attribuer ; elle ne dit pas que sa requête attrape la technique. Ça, c'est la preuve (sa carte
  dans un exercice) et la matrice de couverture.
- **La preuve, ici, c'est la carte** d'un exercice sur la VM, pas le run d'Annatar : la matrice (C1) est
  par technique et vit dans la console, qu'un composant ne lit pas (D1). Une carte d'un bruit bénin tombé
  dans la fenêtre d'un exercice passe pour une preuve : c'est dit, et l'âge reste un indicateur.
- **L'ambiguïté d'une adresse** (L21) n'est pas relue en direct : la règle d'exfiltration est dite
  `address`, et ses lignes non attribuées de la fenêtre comptées (`unattributed_rows`).
- **Les règles d'Entra ID** concernent le tenant : leur fraîcheur est celle de la watch (LOGF1, LOGF2), la
  carte `logs_silent` les dit ; la mesure les liste sans les juger.
- **Une VM silencieuse depuis plus de 8 heures disparaît de la mesure.** La découverte garde une VM sortie
  du Heartbeat `GLORFINDEL_DISCOVERY_RETENTION_H` heures (8 par défaut), puis l'évince : la mesure ne la
  voit plus, et dit « N targeted VM(s) » sans elle. Le critère 5 se lit donc avec la liste des VM : bree et
  gondolin, chacune nommée dans la sortie.
- **Une machine Arc** (`microsoft.hybridcompute/machines`) est dite aveugle : le RulePoller ne lui route
  aucune ligne (il ne lit l'id que d'une VM Azure), et son alimentation ne se lit pas par une vue
  d'instance — la mesure ne la lit pas. Le banc n'en a pas.

## 4. Le geste de Jonathan, sur Imladris

```bash
make imladris-detection                 # toutes les VM visées
make imladris-detection VM=<une VM>     # une seule
make imladris-detection JSON=1          # en JSON
```

Soit, sur la VM : `docker exec eregion-watch glorfindel rules reliability --live`.

**Ce qu'il doit voir** : une ligne par VM visée, son verdict en tête (`RELIABLE`, `BLIND`, `UNKNOWN`,
`OFF`), son dernier Heartbeat et son alimentation (`power running`) ; sous elle, la raison de la VM quand
elle en a une (« running, no Heartbeat: its agent or its DCR stopped », « power state deallocated: off,
said apart »), puis une ligne par règle (son état, sa lecture, sa table et sa nourriture, « this VM » ou
« workspace », son attribution, sa dernière détection, l'âge de sa preuve), et sous une case aveugle ou
inconnue, la raison. À la fin : les règles d'Entra ID, hors mesure ; les règles qui ne routent vers
aucune VM visée, s'il y en a ; puis le total, `Detection RELIABLE — 2 targeted VM(s): 2 reliable, 0 blind,
0 unknown, 0 off — each VM's own lines and power state read (--live)`. Code de sortie 0.

Si la commande échoue sur l'alimentation (« its power state unreadable (HTTP 403 …) »), l'identité de la
watch n'a pas `instanceView/read` sur la VM : le rôle Reader sur son groupe le donne.

**Ce qui coche le critère 5** : sur le banc, la mesure **fiable** (code 0) avec `--live`, bree et gondolin
allumées, chacune mesurée (aucune `OFF`) ; la sortie gardée dans la PR qui coche le critère, avec sa date.
Une VM aveugle se corrige (sa DCR, une règle en erreur, une exclusion), puis la mesure se relance.

## 5. Ce que Jonathan tranche

Le code prend une option sur chaque choix, la recommandée ; chacune se change en une ligne.

1. **Les VM visées** : toutes celles que la découverte tient (recommandé : c'est ce que la watch dit
   surveiller ; `--vm` restreint) — ou seulement celles qui ont un mode dans `assets:`, ou les inscrites.
2. **Le seuil d'une VM** : une ligne dans l'heure (recommandé : la fenêtre de l'audit P4, et Perf arrive
   chaque minute) — un Syslog calme pourrait mentir sur une VM sans cron ; le banc en a.
3. **Une VM éteinte** : dite à part, hors du verdict (gondolin s'éteint chaque soir). **Tranché le 02/12 :
   « lire l'alimentation »** — éteinte veut dire arrêtée ou désallouée, lue dans sa vue d'instance ; une
   VM qui tourne sans Heartbeat est aveugle ; une alimentation illisible, ou non lue (sans `--live`), rend
   la mesure au mieux inconnue (§1).
4. **La preuve** : dite, sans cocher (recommandé : l'âge de la preuve est l'indicateur 5) — ou exiger une
   preuve de moins de 30 jours pour chaque case.
5. **Une VM exclue de toutes ses règles** : aveugle (recommandé : rien ne la surveille, que ce soit voulu
   ou non) — ou dite à part, comme une éteinte.
