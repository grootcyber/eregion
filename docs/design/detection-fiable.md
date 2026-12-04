# La détection fiable sur les VM visées : la mesure (DET1, #1518)

_Le critère 5 de la 1.0 (`ROADMAP.md`, « Critères avant le mode autonome ») : « Détection fiable sur les
VMs visées ». Avant DET1, il disait ce qui était fait (l'attribution, L21 ; la couverture visible, P4) et
« reste à la constater sur le parc visé », sans dire comment. Cette page dit la mesure, la commande qui
la calcule, et le geste de Jonathan qui la lance sur Imladris (anciennement H0). Le parc visé, pour la 1.0, est le banc
(décision du 30/11). Code : `glorfindel/detection_reliability.py`, la commande dans
`glorfindel/detection_reliability_cli.py` ; tests : `tests/unit/test_detection_reliability.py`,
`tests/unit/test_detection_reliability_review.py`, `tests/unit/test_detection_reliability_uncovered.py` et
`tests/unit/test_detection_reliability_coverage.py` ; mutants M9219–M9226, M9255–M9260 (après la première
relecture, 02/12), M9269 (après la seconde), M9306–M9315 et M9336–M9343 (après les deux relectures croisées, DET1b, #1537 : §6),
M9414–M9417, M9422, M9423 (DET1c, #1556), M9436–M9441 (DET1d, #1561 : la couverture calculée, §6 ; ses tours suivants jusqu'à M9500)._

## 1. La mesure

**Les VM visées** : chaque VM que la découverte de la watch tient (`~/.glorfindel/discovered_assets.json`,
son Heartbeat), plus chaque VM qu'une règle nomme par son id. Jamais celles d'un backend dédié (un autre
tenant, TEN3). `--vm NOM` restreint la mesure à une VM. Une instance de scale set n'est pas mesurée, elle
est comptée à part. **La découverte se lit en entier** (DET1b) : la lecture de la watch s'arrête à la
première entrée illisible, sans le dire, et garde celles d'avant ; la mesure lit le fichier elle-même
(`read_strict`) et dit l'entrée illisible, le fichier illisible ou absent. Un périmètre lu en partie, ou
une VM demandée par `--vm` et absente, rend la mesure **au mieux inconnue** : le périmètre mesuré n'est
pas celui qu'on a demandé.

**Les règles qui concernent une VM** : chaque règle chargée comme la watch la charge (la base livrée, puis
la couche du client), qui routerait une ligne vers cette VM, comme `RulePoller._targets` la route : une
règle `assets: [auto]` concerne les VM que la découverte tient **sur le backend qu'elle nomme** (une règle
`auto` sans backend, la forme qu'une approbation écrivait avant P1, n'en concerne aucune : elle est dite à
la fin, « Rules that route a line to no targeted VM ») ; une règle écrite pour l'id d'une VM concerne cette
VM. **Une VM que la découverte tient deux fois** (`id/` sur un backend, `id` sur un autre : le registre les
garde à part, et le RulePoller vise chacune telle qu'écrite) : une règle `auto` se calcule sur **chacune**
des entrées qu'elle vise (son backend, le nom de l'entrée, les exclusions de cette entrée), jamais sur la
première seule ; sa case n'est écartée que quand chaque entrée l'est (DET1d). La VM reste au mieux
inconnue : son périmètre ne se dit pas (§6). Une VM que seule une règle nomme, absente de la découverte, n'est concernée que par cette règle : le
registre ne la liste pas, aucune règle `auto` ne lui route de ligne. Une règle d'Entra ID concerne le tenant,
pas une VM : elle est listée à part, hors de la mesure. Une VM exclue d'une règle (`exceptions[]`) a cette
case **écartée** : c'est le choix de l'opérateur, il est dit, et il ne compte jamais comme surveillé. Une
règle de la base que la couche du client éteint est dite (« its technique is detected on no VM »).

**Une case (VM × règle)** se lit sur cinq questions :

| Question | Où elle se lit | Les états |
|---|---|---|
| **La règle lit-elle ?** | `rule_status.json` (la watch l'écrit à chaque passage, avec l'empreinte de l'espace de travail et de la requête qui ont tourné, `ran`, DET1b) | `ok` ; `degraded` (sa requête a tourné, une étape de lecture après elle a échoué : les lignes lues telles quelles) ; `error` (sa dernière requête a échoué) ; `stalled` (aucun passage depuis trois de ses intervalles, cinq minutes au moins : la watch, ou son fil, s'est arrêtée) ; `never` ; `unbound` (aucun workspace : elle n'interroge rien) ; `unmatched` (l'état est celui d'une autre requête ou d'un autre espace de travail : la règle remplacée sous son nom, ou une watch d'avant DET1b ; inconnu jusqu'à son propre passage) |
| **Est-elle nourrie ?** | pour une table que la VM envoie elle-même (le plan des données routé par `_ResourceId` : Perf, Syslog), **la dernière ligne de cette VM**, lue par `--live` ; pour une table que la VM n'envoie pas (le journal d'activité, les journaux du stockage), la fraîcheur de la watch (`log_freshness.json`, LOGF1), **lue pour l'espace de travail de la règle** (sa lecture brute du couple espace de travail et table, DET1b ; jamais la vue fusionnée par table, où la lecture d'un espace tient lieu d'un autre jamais lu) | `fresh` ; `silent` ; `unknown` (la lecture a échoué, ou le couple n'a pas encore été lu) ; `unverified` (non lue : sans `--live`) |
| **Nomme-t-elle la VM sans ambiguïté ?** | les clés de routage que portent ses lignes : pour le plan des données, celles que sa requête prouve (`proven_keys`, SEC-A4) ; pour le plan de contrôle (le journal d'activité), les colonnes que sa requête laisse à chaque ligne, écrites ou non (`carried_columns`, DET1d : le RulePoller lit ses lignes telles qu'elles viennent, AL1c ; chaque table lue porte les trois colonnes de routage ; une requête de plusieurs résultats, `A; B` : inconnues, la règle du chargement, DET1e) ; la table d'une règle est la source de son seul résultat, jamais celle d'un `let` qui la précède (un nom de `let` en source se lit à travers), et une source de plusieurs tables distinctes (une union, quand ses clés de sortie sont établies et non vides : étape 1 de la règle du routage) ou que le texte ne dit pas (une fonction, `datatable`, un joker) se lit `unknown` (DET1d, tour 3) ; puis **le RulePoller lui-même** (`RowAttribution`, DET1b), par la règle du routage (ci-dessous), sur chaque cible qu'il tient (l'id que la découverte a écrit, pour chaque entrée visée, ou celui de la règle) et la carte des adresses privées qu'il lit (`private_ip_owners`, lue par `--live`) | `resource` (chaque ligne nomme sa VM par l'id qu'Azure a écrit, `_ResourceId` ou `ResourceId`) ; `address` (par l'adresse privée de l'appelant ; une adresse que deux VM portent n'est celle d'aucune : non attribuée, dite, L21) ; `none` (ses lignes ne portent aucune clé : un `summarize … by OperationNameValue`, une règle d'Entra ID) ; `unknown` (le texte de sa requête ne dit pas ses colonnes : un opérateur ou une source que la lecture ne suit pas, une clé écrite qu'elle perd, un nom entre crochets, collé à son opérateur ou non — `['_ResourceId']`, `project-away['x']` —, sur l'un ou l'autre plan, DET1d, tour 4 ; préfixé ou en plusieurs chaînes — `[h'_ResourceId']`, `['_Resource' 'Id']` —, dans `parse … with`, `parse-where`, `mv-expand` aussi, tour 6, et, au tour 7, même collé à un identifiant ou à une parenthèse fermante (`kind=array[h'x']`, `Properties[h'a']`, `[@'a']` compris : un index s'y lit comme un nom, plus strict) ; une chaîne seule collée à la fin des options d'un opérateur — `mv-expand`, `mv-apply`, `parse`, `parse-where`, `parse-kv`, `summarize`, `make-series` suivis d'options `nom=valeur` dont la valeur est un identifiant : `mv-expand kind=array['x']`, `with_itemindex=i['x']`, `parse kind=regex flags=U['x']` —, tour 7 (une valeur numérique, `summarize hint.num_partitions=10['x'] = …`, `mv-expand bagexpansion=1['x'] = …`, n'en finit pas les options : le crochet n'y est pas lu comme un nom, mais la lecture des colonnes ne suit pas la forme — clés inconnues sur le plan de contrôle, la règle refusée au chargement sur celui des données ; jamais éteinte, tour 8) ; un opérande de `project`, `project-away`, `project-keep` ou `project-rename` que la lecture ne lit pas en entier — `tostring(_ResourceId)`, une chaîne —, tour 5). Et `routed`, par la règle du routage (ci-dessous) : `yes`, un chemin atteint la VM ; `no`, chaque chemin essayé est établi, et aucun ne l'atteint ; `unknown`, aucun chemin ne l'atteint et l'un reste inconnu, ou la lecture n'établit pas ses clés ou sa source ; vide quand ses lignes ne portent aucune clé (`none`) |
| **Quand a-t-elle tiré ?** | les cartes (`escalations.jsonl`) : sa dernière carte sur cette VM, hors exercice | une date, ou jamais |
| **Est-elle prouvée ?** | sa dernière carte sur cette VM **dans une fenêtre d'exercice déclarée** (B2, `source: exercise`) : la règle a tiré sur une injection, et la watch l'a écrit | son âge en jours, face aux 30 jours de l'indicateur |

### La règle du routage

`routed()` (`glorfindel/detection_reliability.py:205-270`) suit la lecture du RulePoller (`RowAttribution`,
`glorfindel/detection_rules.py:1802-1840`), dans cet ordre, jusqu'à la première issue :

1. **Les clés et la source** (l.221-229). Les clés de sortie (`route_keys`, l.167-177) sont, sur le plan de
   contrôle, les colonnes que la requête laisse à chaque ligne (`carried_columns`) ; sur celui des données,
   celles qu'elle prouve (`proven_keys`), non établies dès qu'un nom entre crochets s'y lit (`names_in_brackets`,
   l.175). La lecture ne les établit pas : `unknown`, aucun chemin essayé.
   Établies mais vides : l'attribution `none`, aucun chemin. Sinon, une source de plusieurs tables distinctes, ou
   que le texte ne dit pas (`source_table` à `None`) : `unknown`. Sur le plan des données, une règle sans clé
   prouvée est refusée au chargement (`routing_refusal`, par `load_config`, `detection_rules.py:1002`) : la
   mesure ne la lit jamais. Le chargement lit les noms entre crochets comme la mesure (SEC-A4c,
   `_bracket_names`) : une clé de routage nommée entre crochets, dans toute forme et toute casse (`[h'…']`,
   `[@'…']`, `['…' '…']`, collée à une option ou à un mot), où qu'elle soit (un `let`, l'autre côté d'un `join`
   compris), et un nom entre crochets qui n'est pas un identifiant simple, refusent la règle. Le chargement ne
   prend pas pour un nom les éléments d'un littéral (`dynamic(['10.0.0.4'])`) ni l'indice d'une expression collé
   à sa `)` ou à son `]` (`parse_json(x)[@'user-name']`, toute forme) : une valeur, jamais une colonne (la mesure,
   elle, dit inconnus le littéral et l'indice préfixé, verbatim ou en plusieurs chaînes ; un indice simple collé,
   `parse_json(x)['a']`, elle ne l'a jamais lu comme un nom) ; un indice précédé d'une espace (`Properties ['a
   b']`) se lit comme un nom. Un `join`, un `lookup` se lisent comme la mesure les lit (`_joined`) : gardés quand
   leur sorte ne garde que les lignes de gauche (`leftanti`, `leftsemi`), ou, `inner`, `innerunique`, `leftouter`
   (la sorte d'un `lookup` par défaut), quand leur autre côté, lu, ne porte aucune clé ; refusés sinon — une autre
   sorte (`fullouter`, `rightouter`…), un autre côté qui peut apporter une clé, une table entière (elle porte
   `_ResourceId`). Le remède, dit par le refus : pour une autre sorte, les sortes lues (« use inner, innerunique,
   leftouter, leftanti or leftsemi », `leftouter or inner` pour un `lookup`) ; sinon, projeter l'autre côté sans
   clé de routage (`(Heartbeat | project Computer, OSType)`). Enfin, une requête de plus d'une expression de
   résultat (`T1 | …; T2 | …`) est refusée : la watch lit toutes les tables de la réponse, la lecture n'en prouve
   qu'une ; les `let` et les formes réelles de `set` (`set <option>`, rien ou `=` ensuite), `declare` (`declare
   query_parameters(…)`, `declare pattern`) et `alias` (`alias database`) n'en sont pas — toute autre instruction
   en est une, `alias | take 1` après un `let` nommé `alias` comprise (tour 3).
   - Une clé écrite puis perdue de la projection (`AzureActivity | extend CallerIpAddress = '' | project
     _ResourceId`) : les clés non établies, `unknown`, même quand la ligne porte l'id de la VM.
2. **Le chemin par id** (l.233-240). Essayé seulement si une clé d'id (`_ResourceId` ou `ResourceId`) fait
   partie des clés de sortie, et que la source n'est pas une table du stockage (`by_storage`, l.273-279). Il
   atteint la VM quand le RulePoller route une ligne qui porte l'id de la VM tel qu'Azure l'écrit (`own_id`)
   vers une cible qu'il tient (`target_of`, l.194-197 : l'id de la règle, ou, pour une règle `auto`, celui de
   chaque entrée visée de la découverte) : `yes`.
   - Une table du stockage, sur l'un ou l'autre plan (derrière un `let` d'AzureActivity aussi) : sa
     `_ResourceId` nomme le compte, ce chemin n'est pas essayé.
   - Une cible écrite avec un « / » final (`…/vm-x/`) n'est jamais atteinte par ce chemin : le reste suit
     l'étape 3.
3. **Le chemin par adresse** (l.241-267). Essayé seulement si `CallerIpAddress` fait partie des clés de
   sortie ; sinon, `no`. Il reste inconnu, et la mesure rend `unknown`, quand la requête écrit
   `CallerIpAddress` autrement qu'en ôtant le port (forme lue en entier) ou que par le complément d'un texte
   livré, reconnu par l'empreinte de son texte entier normalisé, quelle que soit la règle qui le porte (`address_rewritten`, l.246-249 ; `SHIPPED_ADDRESS_FILLS`,
   chaque littéral avec sa notation, lié au YAML par un test ; la copie du banc lue par son texte d'avant le
   GUID de CAN2, `query_as_written`) ; ou quand la carte des adresses privées n'est pas lue (sans `--live`)
   ou est illisible (l.250-253). Sinon, chaque adresse de la carte est routée telle que la requête la laisse :
   quand la requête ôte le port (`strips_port` : la forme admise, n'importe où dans le texte), l'adresse est
   coupée à son premier « : » (l.256-258). `RowAttribution` prend le propriétaire de l'adresse dans la carte,
   écarte celui d'une appliance, et compare son id, en minuscules sans autre normalisation, à chaque cible
   tenue (`detection_rules.py:1836-1839`). Une adresse atteint ainsi la VM : `yes`.
   - `extend CallerIpAddress = chr(65)`, ou le port ôté suivi d'une comparaison (`… == ""`, `in (…)`), puis
     `| project CallerIpAddress`, sur le plan de contrôle : le chemin inconnu.
   - `fd00::4`, coupée, devient `fd00`, qu'aucune VM ne tient ; une IPv4 reste entière.
   - Un `let` que la requête n'utilise pas, et qui ôte le port, suffit à couper.
   - Une adresse portée par deux VM est hors de la carte (L21) ; celle d'une appliance ne nomme personne.
   - Une cible en `B/` n'est atteinte par ce chemin que si la carte tient son propriétaire écrit de même
     (une carte synthétique `10.0.0.5 → B/` : `yes`).
4. **Sinon, `no`** (l.261-270).

Une règle dit son `routed` ; le verdict d'une VM vient des règles qui la couvrent (« Une VM est », plus bas).

**Ce qui fait « aveugle »** : une case est **aveugle** quand la règle ne peut router aucune ligne vers la
VM (`none`, ou `routed: no`), n'interroge pas (`error`, `stalled`, `never`, `unbound`), ou lit une table
muette pour cette VM (`silent`). Sinon (un motif d'aveuglement passe d'abord : `cell()`,
`detection_reliability.py:491-497`), elle est **inconnue** quand sa nourriture n'a pas pu être lue (`unknown`),
ou ne l'a pas été (`unverified`), quand son routage ne se dit pas (`routed: unknown`, dont des colonnes que
le texte de sa requête ne dit pas), ou quand son état est
celui d'une autre requête (`unmatched`). Elle est **surveillée** sinon. Le seuil : une ligne de la VM dans l'heure (`--fresh-hours`,
1 par défaut, la fenêtre de l'audit P4) ; pour une table du workspace, le seuil de la watch
(`GLORFINDEL_LOG_SILENT_HOURS`, 24 h).

**Ni la dernière détection ni la preuve ne rendent une case aveugle** : une VM calme ne tire rien, et
c'est juste. Elles sont dites, pour qu'on voie ce qui n'a jamais été éprouvé ; l'âge de la dernière preuve
reste l'indicateur 5 de la finalité (la matrice de couverture, C1).

**Une VM** est :

- **aveugle d'abord** quand aucune règle ne la couvre, qu'elle ait un Heartbeat ou non, et même lue
  arrêtée ou désallouée (DET1b, DET1c, DET1d) : chaque règle écartée (`exceptions[]`), dont les lignes ne
  nomment aucune VM (`none`), que le RulePoller ne route pas vers elle (`routed: no`) ou qui n'interroge pas
  (`unbound`, `error`, `stalled`, `never` : DET1d, « Aveugle, les 4 cas »), ou aucune règle — un seul
  critère (`covers`). Le défaut de couverture passe avant la dérogation de l'arrêt (le choix 5 avant le
  choix 3) : éteinte ou pas, rien ne la surveillera quand elle repartira. Le message dit « no rule watches
  it », puis la raison de chaque règle (une règle écartée : « excluded from this VM (exceptions[]) »),
  puis son alimentation à côté, sans le verdict qu'elle n'a pas (« no Heartbeat for 2 h in the discovery;
  power state stopped », jamais « off, said apart »). Une VM arrêtée dont aucune règle qui la couvre n'a
  à la fois un routage et un état qui se disent (`routed: unknown`, étapes 1 et 3 de la règle du
  routage ; `unmatched` : l'état d'une autre requête) est
  **inconnue**, jamais éteinte : on ne sait pas si une règle la surveillera (DET1c, DET1d) ;
- **sans Heartbeat** depuis plus de 15 minutes : « sans Heartbeat » ne dit pas « éteinte ». Une VM
  allumée se tait aussi quand son agent tombe ou que sa DCR lui est retirée, et c'est la panne qu'une VM
  aveugle doit révéler. **Décision de Jonathan du 02/12 : « lire l'alimentation ».** Avec `--live`, la
  mesure lit l'état d'alimentation de chaque VM visée, dans sa vue d'instance (l'adaptateur Azure,
  `vm_power`, en lecture seule : le droit `Microsoft.Compute/virtualMachines/instanceView/read` du rôle
  Reader, que la watch d'Imladris tient déjà) :
  - arrêtée ou désallouée (`stopped`, `deallocated`), quand une même règle qui la couvre a à la fois un
    routage et un état qui se disent : **éteinte** (`off`), dite à part, jamais fiable, jamais aveugle ;
    aucune telle règle (un routage ou un état non dit), ou la VM tenue par deux entrées de la découverte :
    inconnue ; aucune règle ne la couvre (ou aucune n'interroge) : aveugle (ci-dessus), même tenue par deux entrées — le défaut de couverture passe avant tout le reste ;
  - en marche (`running`) : **aveugle**, « running, no Heartbeat: its agent or its DCR stopped » (ou la
    découverte de la watch ne lit plus le Heartbeat) ;
  - illisible (une erreur, un 403, une vue sans état) ou entre deux états (`starting`, `stopping`…) :
    **inconnue** — la mesure au mieux inconnue, code 3, jamais fiable.

  Sans `--live`, l'alimentation n'est pas lue : la VM est **inconnue**, « off, or its agent / its DCR
  stopped: run with --live to tell », et la mesure au mieux inconnue (code 3) ;
- **aveugle** : elle n'a pas d'id de ressource (aucune règle ne lui route une ligne), c'est une machine Arc
  (`microsoft.hybridcompute/machines` : le RulePoller ne route une ligne que par l'id d'une VM Azure,
  SEC-A4), ou une de ses cases est aveugle ;
- **inconnue** : une case est inconnue ;
- **fiable** sinon.

**La mesure** est **fiable** quand au moins une VM visée est allumée, que chaque VM allumée est fiable, et
que le périmètre est celui qu'on a demandé (la découverte lue en entier, chaque VM de `--vm` trouvée) ;
**inconnue** au mieux sinon ; **rien** (`nothing`) quand aucune n'est allumée. Code de sortie, tiré du seul
verdict (le texte, le JSON et le code concordent) : 0 fiable, 3 inconnue seulement, 1 sinon (aveugle, rien
de mesuré, la config que la watch refuse).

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
est refusée, donc inconnue (relecture du 02/12, M9269). La vue d'instance se lit par l'id propre de la VM
(un « / » final retiré, sa casse gardée : la lecture prend le dernier segment de l'id, vide après un « / »,
DET1b).

**La carte des adresses privées**, enfin (DET1b) : `--live` la lit une fois, si une règle qui concerne
au moins une VM choisie admet le chemin par adresse, par l'adaptateur
(`private_ip_owners`, la liste des interfaces de l'abonnement, la lecture que le RulePoller fait déjà ; le
rôle Reader suffit), avec le même délai. Une règle par adresse (l'exfiltration vers le stockage, L21) ne
surveille une VM que si une adresse de cette carte est routée vers elle par la lecture même du RulePoller
(`RowAttribution`) : une adresse portée par deux VM est hors de la carte, celle d'une appliance ne nomme
personne. Une lecture qui échoue est une erreur, jamais une carte vide.

## 3. Ses limites

- **Surveillée n'est pas détectée.** Une case surveillée dit que la règle lit des lignes de la VM qu'elle
  sait lui attribuer ; elle ne dit pas que sa requête attrape la technique. Ça, c'est la preuve (sa carte
  dans un exercice) et la matrice de couverture.
- **La preuve, ici, c'est la carte** d'un exercice sur la VM, pas le run d'Annatar : la matrice (C1) est
  par technique et vit dans la console, qu'un composant ne lit pas (D1). Une carte d'un bruit bénin tombé
  dans la fenêtre d'un exercice passe pour une preuve : c'est dit, et l'âge reste un indicateur.
- **L'ambiguïté d'une adresse** (L21) se lit dans la carte de la watch (DET1b) : une VM dont aucune
  adresse n'est routée, la carte lue, a `routed: no` pour la règle d'exfiltration ; la carte non lue ou
  illisible, `unknown` (étape 3 de la règle du routage). La carte dit l'instant de la lecture : une
  adresse réattribuée depuis, la watch la relit toutes les 5 minutes. Les lignes non attribuées de la
  fenêtre restent comptées (`unattributed_rows`).
- **Le plan de contrôle se calcule sur le texte de sa requête** (DET1d), pas sur ses opérations : `routed:
  yes` dit qu'une ligne nommant cette VM lui parviendrait, pas que les opérations de la règle nomment des
  VM (une opération sur une NSG nomme la NSG). La règle de la NSG du banc compte donc comme une
  couverture de chaque VM de son backend, bien que ses lignes nomment la NSG. Chaque table lue est prise
  pour porter les trois colonnes de routage. Seule l'écriture de `CallerIpAddress` est tolérée : le port
  ôté, ou complétée d'une autre ligne par un texte livré reconnu entier (DET1d, tour 5 : la même forme
  dans un texte normalisé absent de `SHIPPED_ADDRESS_FILLS`, une règle livrée retouchée dont la nouvelle empreinte en est absente comprise, rend le
  chemin par adresse inconnu, comme toute autre écriture de `CallerIpAddress` : étape 3 de la règle du
  routage (étape 1 quand la clé écrite est perdue de la projection ou écrite dans une union) ; tour 6 : chaque
  littéral avec sa notation, `@"Success"` n'est pas `"Success"` ; la copie du banc lue par son texte d'avant
  le GUID que CAN2 y pose, `query_as_written` — retouchée, elle sort de l'ensemble et un test rougit) ; une requête qui écrit `_ResourceId` ou `ResourceId` n'est jamais lue comme Azure
  l'écrit : inconnue. Un nom entre crochets (`['_ResourceId']`, collé à son opérateur ou non :
  `project-away['x']`) laisse les clés inconnues, sur les deux plans (DET1d, tour 4 : KQL peut décoder le nom ;
  au chargement, sur le plan des données, le même nom refuse la règle s'il est une clé ou pas un identifiant
  simple, SEC-A4c — sauf les éléments d'un littéral `dynamic(…)` et l'indice collé à une `)` ou à un `]`, que
  le chargement ne prend pas pour un nom) ; un nom préfixé ou en plusieurs chaînes (`[h'_ResourceId']`,
  `['_Resource' 'Id']`) aussi — `parse … with`, `parse-where`, `mv-expand` —, et il se lit comme ses chaînes
  jointes (DET1d, tour 6) ; tour 7 : un crochet préfixé (`h`, `H`, `@`) ou à plusieurs chaînes est un nom même
  collé à un identifiant ou à une parenthèse fermante (`mv-expand kind=array[h'x']`, mais aussi
  `Properties[h'a']`, un index ainsi écrit : plus strict, aucune règle livrée ni du banc n'en écrit), et une
  chaîne seule collée à la fin des options d'un opérateur (`mv-expand kind=array['x']`) aussi ;
  un opérande d'une projection que la mesure ne lit pas en entier
  (`project tostring(_ResourceId)`, `project-away @'x'`) aussi (DET1d, tour 5) ; un index collé à son
  expression (`Properties['appid']`, `split(x, '/')[0]`) n'est pas un nom, un index précédé d'une espace
  (`Properties ['appid']`) se lit comme un nom : inconnu (plus stricte, §6). `arg_max(_ResourceId, …)` garde la colonne qu'il maximise ; une jointure dont le côté droit peut
  apporter une clé, une union dont les opérandes ne portent pas les mêmes clés (ou qui écrit une clé) :
  inconnue, jamais `none` (DET1d, tour 2). Sa source est celle de son seul résultat, un `let` lu à
  travers ; une union de plusieurs tables ou une source que le texte ne dit pas : inconnue (DET1d, tour 3).
  Une requête de plusieurs résultats (`A; B` : le RulePoller lit chaque table, leurs lignes à la suite) a ses
  clés et sa source inconnues, jamais celles de sa dernière expression : la règle même du chargement
  (`_one_result`, `eregion_core/rule_routing.py` ; un `let` et les seules formes réelles de `set`, `declare` et
  `alias` ne sont pas un résultat ; DET1e).
  Une fonction appelée (`f()`) se lit inconnue ; un nom sans parenthèses se lit comme une table (§6). Les
  littéraux `~~~…~~~` sont masqués comme les ```` ```…``` ```` : leur `;` ou leur `//` ne coupent rien
  (DET1d, tour 4). La règle est du stockage quand la table de sa source l'est (`by_storage`), quel que soit le
  plan de sa source déclarée (étape 2 de la règle du routage ; DET1d, tour 4). Une règle du plan de contrôle dont les
  lignes ne nomment aucune VM (un agrégat écrit par le client) a l'attribution `none` (étape 1).
- **Le repli du RulePoller pour une règle écrite pour une VM** (ses lignes non attribuées données à la VM
  de la règle) n'est pas modélisé : la mesure peut dire `routed: no` là où la watch attribue (plus stricte,
  §6).
- **Un id écrit avec un « / » final** (une règle écrite pour une VM, `resource_id: …/vm-x/`) : la watch ne
  lui route aucune ligne par son id, et la mesure le dit (étape 2 de la règle du routage) ; le reste suit le
  chemin par adresse (étape 3). La watch, elle, ne normalise pas encore la cible
  (un lot de Glorfindel, hors de la mesure).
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

**Le code de sortie et Make** : `make` rend 0 quand la mesure rend 0, mais **2** quand la recette échoue,
qu'elle ait rendu 1 (aveugle) ou 3 (inconnue) : la cible ne relaie pas ces deux codes. Le verdict se lit
dans la sortie (sa dernière ligne, `Detection …`, ou `"verdict"` avec `JSON=1`) ; le code lui-même, sur la
VM (`make imladris-ssh`, puis la commande ci-dessus suivie de `echo $?`).

**Ce qu'il doit voir** : une ligne par VM visée, son verdict en tête (`RELIABLE`, `BLIND`, `UNKNOWN`,
`OFF`), son dernier Heartbeat et son alimentation (`power running`) ; sous elle, la raison de la VM quand
elle en a une (« running, no Heartbeat: its agent or its DCR stopped », « power state deallocated: off,
said apart »), puis une ligne par règle (son état, sa lecture, sa table et sa nourriture, « this VM » ou
« workspace », son attribution, sa dernière détection, l'âge de sa preuve), et sous une case aveugle ou
inconnue, la raison. À la fin : les règles d'Entra ID, hors mesure ; les règles qui ne routent vers
aucune VM visée, s'il y en a ; puis le total, `Detection RELIABLE — 2 targeted VM(s): 2 reliable, 0 blind,
0 unknown, 0 off — reads attempted (--live): each VM's own lines, its power state, the address map — a
failed one said on what it touches`. Code de sortie 0. Une alimentation illisible se montre sur sa VM
(`power unreadable (HTTP 403 …)`), même quand un Heartbeat récent la rend sans effet.

Si la commande échoue sur l'alimentation (« its power state unreadable (HTTP 403 …) »), l'identité de la
watch n'a pas `instanceView/read` sur la VM : le rôle Reader sur son groupe le donne.

**Ce qui coche le critère 5** : sur le banc, la mesure **fiable** (code 0) avec `--live`, bree et gondolin
allumées, chacune mesurée (aucune `OFF`) ; la sortie gardée dans la PR qui coche le critère, avec sa date.
Les deux VM se demandent par leur nom (`--vm bree --vm gondolin`, sur la VM) : sans filtre, une VM évincée
de la découverte (§3) n'est plus visée, et la mesure pourrait être fiable sur l'autre seule ; demandée et
absente, la mesure est au mieux inconnue (DET1b).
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
   ou non) — ou dite à part, comme une éteinte. **Croisé avec le choix 3** (DET1b) : une VM exclue de
   toutes ses règles et lue arrêtée reste aveugle, son alimentation dite à côté ; le défaut de couverture
   passe avant la dérogation de l'arrêt. **Tranché le 03/12 (DET1c, #1556) : « aveugle dans les deux
   cas »** — une VM arrêtée qu'aucune règle ne couvre compte dans le verdict, qu'elle soit exclue, non
   routée (`routed: no`) ou que les lignes de ses règles ne nomment aucune VM (`none`) ; la dérogation de
   l'arrêt ne vaut que pour une VM qu'au moins une règle couvre. **Tranché le 03/12 aussi (DET1d, #1561) :
   « Aveugle, les 4 cas »** — une règle `unbound`, `error`, `stalled` ou `never` ne couvre rien : une VM
   arrêtée dont aucune règle qui la couvre n'interroge est aveugle, comme une VM allumée ; un état qui ne
   se dit pas (`unmatched`) la rend inconnue, jamais éteinte ; une règle `ok` à côté d'une `error` suffit
   à la dire éteinte. L'arrêt n'excuse que l'absence de lignes de la VM, pas une règle qui ne tourne pas.

## 6. Après la relecture croisée (DET1b, #1537)

La relecture croisée de DET1 a trouvé huit cas où la mesure pouvait dire « fiable » sans savoir. Chacun a
d'abord été reproduit sur le code de `origin/main`, puis corrigé dans le sens prudent, ou dit infondé :

| Le cas | Avant | Après | Mutant |
|---|---|---|---|
| La découverte lue en partie (une entrée illisible) | les VM d'avant l'entrée, seules, fiables | l'entrée dite, la mesure au mieux inconnue | M9306, M9307 |
| Une VM de `--vm` absente | JSON `reliable`, code 1 | `unknown`, code 3, « Detection UNKNOWN » | M9306 |
| La fraîcheur d'un espace de travail | la vue fusionnée : un espace B jamais lu prenait la date de A | le couple espace de travail et table ; manquant : inconnu | M9308 |
| Exclue de toutes ses règles, lue arrêtée | éteinte, hors du verdict | aveugle, l'alimentation dite à côté | M9309 |
| Lue arrêtée, aucune règle ne la route (`routed: no`, ou `none`, sur chaque case ; DET1c, #1556) | éteinte, hors du verdict | aveugle, la raison de chaque règle et l'alimentation dites ; son routage non dit (la carte non lue) : inconnue, jamais éteinte | M9414–M9417, M9422, M9423 |
| Le plan de contrôle (DET1d, #1561) : une règle du journal d'activité | `resource` d'office, couvrait toujours : une VM lue arrêtée, découverte sous `id/` ou couverte d'un agrégat qui ne nomme aucune VM, était éteinte, la mesure fiable (code 0) | la règle du routage (§1), sur les colonnes que sa requête laisse (`carried_columns`) : l'agrégat, `none` ; `id/`, jamais atteinte par l'id (étape 2) ; un texte qui ne dit pas ses colonnes, `unknown` | M9436, M9437 |
| Deux entrées de la découverte pour une VM (`id/`, puis `id` ; DET1d) | la case calculée sur la première seule : aveugle à tort | chaque entrée visée, ses exclusions propres ; la VM au mieux inconnue (son périmètre) | M9438 |
| Une règle de données à deux clés (`_ResourceId` et `CallerIpAddress` ; DET1d) | essayée par l'id seul : `routed: no` | la règle du routage (§1) : l'id d'abord, hors du stockage (étape 2), puis l'adresse (étape 3) | M9439 |
| Une forme d'adresse admise suivie d'un opérateur (`… == ""`, `in (…)`), un littéral `~~~`, un nom entre crochets, une règle du stockage après un `let` d'AzureActivity (DET1d, tour 4) | `routed: yes`, la VM lue arrêtée éteinte | une forme lue en entier ou rien : la forme d'adresse non lue rend inconnu le chemin par adresse (étape 3 de la règle du routage) ; un nom entre crochets, les clés inconnues ; jamais éteinte à tort ; le stockage par sa table | M9477, M9481–M9484 |
| Un complément de l'adresse qui ne complète rien (tour 4 : des conditions littérales, `take_anyif(…, false)`, `iif(true, …)` ; XR-DET1d4 : `… and false`, un nom posé à `true` avant, un `mv-expand` ou un `lookup` entre les deux), un opérande de projection non lu en entier (`[h'x']`, `['a' 'b']`, Opus r4 ; DET1d, tour 5) | la forme du complément admise, quelle que soit la règle ; l'opérande passé, la clé lue gardée ou ôtée | le complément admis pour les seules règles livrées, sur leur texte entier normalisé ; l'opérande non lu : clés inconnues, sur les deux plans | M9478–M9480, M9485–M9488 |
| Un nom entre crochets préfixé ou en plusieurs chaînes hors d'une projection (`parse … with [h'x']`, `mv-expand ['a' 'b'] = …`), un littéral d'une règle livrée réécrit dans une autre notation (`@"Success"`), la copie du banc chargée avec son GUID (Opus r5 ; DET1d, tour 6) | `routed: yes`, la VM lue arrêtée éteinte ; le texte retouché reconnu livré ; la copie du banc, son GUID posé, lue inconnue | un nom hors d'une projection aussi (pas encore collé à un identifiant : tour 7), ses chaînes jointes : clés inconnues ; l'empreinte garde chaque littéral tel qu'écrit ; la copie lue par son texte d'avant le GUID | M9489–M9494 |
| Un nom entre crochets collé à la fin des options d'un opérateur (`mv-expand kind=array[h'_ResourceId'] = pack_array('not-a-vm')`, `with_itemindex=i[…]`, `parse kind=regex[…]` ; XR-DET1d6 ; DET1d, tour 7) ; le texte d'avant le GUID donné à une autre entrée du client de même nom dont la requête exécutée est la même | le crochet pris pour un index, le préfixe `h` le cachant au repli : `routed: yes`, B arrêtée éteinte, code 0, sur les deux plans ; `CallerIpAddress` ainsi écrit non vu | un crochet préfixé (`h`, `@`) ou à plusieurs chaînes est un nom même collé à un identifiant ou à une parenthèse fermante ; une chaîne seule collée aux options, un nom : clés inconnues, l'adresse écrite ; le texte d'avant le GUID tenu par l'entrée elle-même, jamais par son nom | M9494–M9498 |
| Le port ôté d'une adresse IPv6 par une règle qui ne route que par adresse (`extend CallerIpAddress = tostring(split(CallerIpAddress, ":")[0])` puis `project CallerIpAddress`, B n'ayant que `fd00::4` ; XR-DET1d7 ; DET1d, tour 8) | la mesure routait l'adresse brute de la carte : `routed: yes`, B arrêtée éteinte, la mesure fiable, code 0, alors que le RulePoller lit `fd00` et ne route la ligne vers aucune VM | chaque adresse routée telle que la requête la laisse (étape 3 de la règle du routage) : `fd00`, que la raison dit, n'atteint pas B, `routed: no` et, aucune autre règle ne couvrant B, aveugle, code 1 ; une IPv4 et une IPv6 qu'aucune requête ne coupe restent atteintes ; le chemin par id n'en dépend pas (étape 2) | M9499, M9500 |
| Une requête de plusieurs résultats sur le plan de contrôle (`AzureActivity \| project OperationNameValue; AzureActivity \| project _ResourceId` ; DET1e, #1576) | lue par sa dernière expression : `resource`, la case surveillée, une VM lue arrêtée éteinte, la mesure fiable (code 0), alors que le RulePoller laisse les lignes de la première sans VM ; une dernière expression sans clé : `none`, aveugle à tort | ses clés et sa source inconnues, la règle du chargement (`_one_result`) : la case et la VM inconnues, jamais éteinte ni fiable | M9581–M9584 |
| Lue arrêtée, ses règles n'interrogent pas (`unbound`, `error`, `stalled`, `never` ; DET1d) | éteinte, hors du verdict | aveugle (« Aveugle, les 4 cas ») ; `unmatched` : inconnue ; une `ok` à côté : éteinte | M9440, M9441 |
| Un id cible terminé par « / » | fiable (la ligne arrivait), la watch ne routait rien | jamais atteint par l'id, demandé au RulePoller lui-même (étape 2 de la règle du routage), le reste par l'adresse (étape 3) ; la vue d'instance lue par l'id propre | M9310, M9311 |
| Une règle par adresse | surveillée dès que le workspace recevait des lignes | l'étape 3 de la règle du routage : `yes` seulement si une adresse de la carte est routée vers la VM | M9312, M9313 |
| Une règle remplacée sous son nom | l'état de l'ancienne | l'empreinte de ce qui a tourné (`ran`) ; sans concordance : inconnue | M9314 |
| Le Heartbeat absent | — | **non reproduit** : une VM que seule une règle nomme, ses lignes arrivant, n'est pas aveugle ; muette, aveugle ; non lue, inconnue | — |

Et les mineurs : le texte dit les lectures **tentées** ; une alimentation illisible se montre ; une date
fraîche à côté d'une erreur reste inconnue (M9219) ; un délai dépassé sur l'alimentation va jusqu'au
verdict, inconnu (M9315) ; Make ne relaie pas les codes 1 et 3 (§4).

**Ce qui reste** : le plan de contrôle se calcule sur le texte de sa requête, pas sur ses opérations
(§3) ; sans `--live`, une VM que
seules des règles du plan de contrôle surveillent peut être fiable (le choix 2 ne demande une ligne de la
VM que pour les tables qu'elle envoie) ; la watch ne normalise pas un id cible terminé par « / » ;
`vm_os` n'a pas la garde d'abonnement (un lot de l'adaptateur).

### La seconde relecture croisée (DET1b, mutants M9336–M9343)

Corrigé, chaque cas reproduit d'abord sur la tête d'alors :

- **Une règle reciblée sous son nom** (même requête, même espace de travail, écrite pour une autre VM, ou
  une règle `auto` passée sur un autre backend) prenait l'état de l'ancienne. `ran` couvre désormais la
  source et le ciblage tel que `RulePoller._targets` le lit : `auto`, le backend nommé, l'id exact d'une
  règle écrite pour une VM, et pour une règle `auto` les motifs des exceptions qui l'écartent d'une VM. Une
  exception ajoutée ou retirée rend la règle inconnue jusqu'à son prochain passage (M9336, M9337).
- **Deux entrées de la découverte pour une même VM** (`id/` sur un backend, `id` sur un autre : le
  registre les tient à part, et le RulePoller vise chacune telle qu'écrite) étaient fusionnées par la
  mesure, qui gardait la dernière. Elles sont dites (`aliases`) : la VM, et la mesure, sont au mieux
  inconnues (M9338, M9339). Depuis DET1d, chaque règle se calcule entrée par entrée (M9438) ; l'incertitude
  du périmètre reste.
- **L'empreinte ne lève jamais** : ses parties sont sérialisées en ASCII (une demi-paire de substitution,
  qu'un `"\uD800"` de YAML charge, échappée) ; l'erreur d'un passage s'écrit toujours (M9341). Les trois
  chemins d'écriture de la watch posent chacun leur `ran` (M9342, M9343).
- **Un poller en simulation** (`dry_run`) écrit son état au même endroit que la watch : c'était déjà le cas
  avant DET1b. Son `ran` est désormais marqué (`dry_run:`), et la mesure ne le prend jamais pour un passage
  de la watch (M9340).

**Limites connues, dites et non corrigées** :

- **Une règle à deux clés de routage** (`_ResourceId` et `CallerIpAddress` projetés, sur une table du
  stockage) : depuis DET1d, son routage passe par l'adresse seule, comme le RulePoller (étapes 2 et 3 de la
  règle du routage, §1). La table du stockage est la source du seul résultat de sa requête.
  Si la requête rend plusieurs résultats, sa source est inconnue. Avec `--live`, la mesure lit la carte.
  Sa nourriture se lit encore par la VM (une ligne au nom de son id) : la mesure peut la
  dire muette alors que des lignes par adresse arrivent (plus stricte). Aucune règle livrée n'a cette
  forme.
- **Une règle écrite pour une VM, par adresse** : une ligne dont l'adresse n'a pas de propriétaire dans la
  carte part dans le groupe non attribué, puis la watch la donne à la VM de la règle (son affectation
  déclarée). La mesure, elle, exige une adresse de la carte routée vers la VM : elle est **plus stricte que
  la watch**, et peut dire aveugle ou inconnue une VM à laquelle la watch attribue des lignes.
- **Le plan de contrôle** (§3) : corrigé par DET1d, la mesure demande au RulePoller si une ligne nommant la
  VM rejoint sa cible (`id/` : jamais atteinte par l'id, étape 2 de la règle du routage). La règle de la NSG du banc compte comme une couverture de chaque
  VM de son backend, bien que ses lignes nomment la NSG. Une projection qui garde la clé sous deux noms
  (`project …, _ResourceId, ResourceId = _ResourceId`) se lit inconnue : plus stricte que la watch.
- **Deux entrées de la découverte pour une VM, après DET1d** : son Heartbeat est celui de la première entrée
  lue (celui de l'autre n'est pas lu), et la VM est au mieux inconnue, jamais fiable ni éteinte, aveugle
  quand aucune entrée n'est couverte ; `--vm` la trouve par chacun de ses noms, avec toutes ses entrées.
- **Les sources que la mesure ne lit pas** (DET1d, tour 3) : une `union` après un `|`, ou de plusieurs
  tables distinctes dont les clés de sortie sont établies et non vides (établies et vides : `none`), une source qui est une fonction appelée (`f()`), un `datatable` ou un joker ; un nom entre crochets,
  sur l'un ou l'autre plan (tour 4) ; un opérande de projection que la mesure ne lit pas en entier (tour 5).
  Toutes se lisent inconnues : plus stricte que la watch, jamais `off` ni fiable à tort. Une écriture de
  `CallerIpAddress` que l'étape 3 de la règle du routage (§1) n'admet pas rend inconnu le **chemin par
  adresse** (tours 4 et 5). Les deux ordres livrés de la complétion restent admis
  (`iif(Fill, NamedIp, CallerIpAddress)` et `iif(OtherCaller, CallerIpAddress, NamedIp)`), chacun par le
  texte entier normalisé de sa règle livrée, quelle que soit la règle qui le porte : un texte qui porte ce
  complément et dont l'empreinte est absente de `SHIPPED_ADDRESS_FILLS` a son chemin par adresse inconnu, une règle livrée retouchée comprise (un
  commentaire, ou des blancs que la normalisation absorbe, n'y changent rien).
- **Ce que le tour 4 laisse ouvert** :
  - **un nom sans parenthèses en source** se lit comme une table : une fonction stockée de l'espace de
    travail (`StorageFunc | project _ResourceId, CallerIpAddress`) est prise pour une table de ce nom, ses
    colonnes présumées ; le texte ne distingue pas une fonction stockée d'une table, et une VM arrêtée peut
    être dite éteinte ;
  - **une table de données hors du stockage dont la `_ResourceId` ne nomme aucune VM** (AzureDiagnostics, la
    sortie d'une fonction stockée ; antérieur à DET1d) est présumée porter des lignes de VM : une VM arrêtée
    peut être dite éteinte, une VM en marche reste dite aveugle par sa fraîcheur propre (`--live`) ;
  - **les instructions `A; B`** se lisaient par la dernière (`B`), alors que la watch lit toutes les tables du
    résultat : fermé par DET1e, qui a trouvé un `off` à tort sur le plan de contrôle (§6) ; au chargement (plan
    des données), une requête de plus d'une expression de résultat est refusée depuis SEC-A4c (§1, étape 1) ;
  - **les crochets lus au chargement** (`explain`, SEC-A4, plan des données) : fermé par SEC-A4c (§1, étape 1),
    le chargement refuse ce que la mesure dit inconnu par ses crochets quand le nom est une clé.
- **Ce que le tour 5 laisse ouvert** :
  - **la mesure lit la forme d'une règle, pas la valeur de ses filtres** : une règle qui ne garde que des
    lignes sans adresse (`where isempty(CallerIpAddress)`, sans complément) reste lue par son chemin
    d'adresse, alors qu'aucune de ses lignes n'en porte (antérieur à DET1d) ;
  - **un index précédé d'une espace** (`Properties ['appid']`) se lit comme un nom entre crochets : les
    clés inconnues, là où la watch lit un index (plus stricte) ; au chargement de même (SEC-A4c), la règle
    refusée si ce nom est une clé ou n'est pas un identifiant simple (`['a b']`) : l'indice collé se charge ;
  - **un complément de la forme livrée dans un texte normalisé absent de `SHIPPED_ADDRESS_FILLS`** rend
    inconnu le chemin par adresse, même quand il complète vraiment l'adresse : la mesure ne prouve pas le
    complément, elle reconnaît les textes livrés ; une règle livrée modifiée sur place par le client, sa nouvelle empreinte absente de `SHIPPED_ADDRESS_FILLS`, de même.
- **Ce que le tour 6 laisse ouvert** :
  - **un nom entre crochets dans un `summarize … by`** (`by [h'_ResourceId']`, `by ['_Resource' 'Id']`) laisse
    les clés inconnues : une VM lue arrêtée qu'une telle règle seule couvre est dite inconnue (code 3), là où
    la même règle sans crochets la dit éteinte, la mesure fiable (code 0) — plus stricte ;
  - **un littéral `dynamic(["sshd"])`** se lit comme un nom entre crochets (une chaîne seule entre crochets
    après une parenthèse) : clés inconnues, plus stricte ; `dynamic(["sshd", "x"])` n'en est pas un ; le
    chargement, lui, n'y lit aucun nom (SEC-A4c) : la règle se charge, `dynamic(['_ResourceId'])` compris ;
  - **la valeur d'un filtre**, **l'index précédé d'une espace**, **le complément d'une règle du client**
    (tour 5), **la fonction stockée sans parenthèses** et **les instructions `A; B`** restent ouverts tels que
    dits ci-dessus (les crochets lus au chargement : fermés par SEC-A4c) ;
  - **retoucher une règle livrée qui complète l'adresse, ou la copie du banc**, exige de mettre à jour
    `SHIPPED_ADDRESS_FILLS` (huit empreintes) : un test lie l'ensemble aux textes et rougit sinon.
- **Ce que le tour 7 laisse ouvert** :
  - **le retrait du port entre parenthèses** (`let L = (AzureActivity | extend CallerIpAddress =
    tostring(split(CallerIpAddress, ":")[0])); L | project CallerIpAddress`) : la parenthèse qui ferme le
    pipeline empêche de reconnaître la fin de l'affectation, le chemin par adresse se lit inconnu même avec une
    carte univoque — plus strict ;
  - **les espaces Unicode** (une espace insécable…) : l'empreinte les réduit comme des blancs, deux textes qui
    n'en diffèrent que par là ont la même empreinte ; Kusto les refuserait (la règle en `error`, la VM
    aveugle) ou les lirait comme des blancs — aucun `off` à tort, non mesuré sur Kusto ;
  - **une copie du banc renommée** (même texte, autre nom, avec `env_guids`) est reconnue comme livrée : sans
    danger, le texte exécuté est le même ;
  - **un index préfixé, verbatim ou en plusieurs chaînes** (`Properties[h'a']`, `x[@'a']`, `x['a' 'b']`) se
    lit comme un nom : clés inconnues, plus strict (aucune règle livrée ni du banc n'en écrit) ; au chargement
    (SEC-A4c), collé à une `)` ou à un `]` (`parse_json(x)[@'a-b']`), il n'est pas un nom : la règle se charge ;
    collé à un mot (`Properties[h'a']`), il en est un, refusé s'il est une clé ou pas un identifiant simple ;
  - **les crochets préfixés lus au chargement** : fermé par SEC-A4c — `explain` voit l'ouverture d'un nom entre
    crochets sous toutes ses formes dans les étapes qui écrivent (`_OPEN`, le fragment de la mesure), et refuse
    toute clé nommée entre crochets, sauf les éléments d'un littéral `dynamic(…)` et l'indice collé à une `)` ou
    à un `]`, qui ne nomment aucune colonne (§1, étape 1).
- **Ce que le tour 8 laisse ouvert** :
  - **les limites du tour 7 restent** telles que dites, sauf les crochets lus au chargement (SEC-A4c) ;
  - **le découpage du port se fait dès que la forme admise est quelque part dans le texte**, même dans un
    `let` que la requête n'utilise pas : une IPv6 y est coupée (étape 3 de la règle du routage), et ce chemin n'atteint
    plus à tort la VM qui n'a qu'elle ; le chemin par id n'en dépend pas (étape 2) — plus strict : une
    fausse alarme possible, jamais un `off` à tort ;
  - **`[h "x"]`** (une espace entre le préfixe et la chaîne) se lit comme un nom : plus large que KQL, donc
    plus strict ;
  - **relevées par la relecture Opus du tour 7** : `_OPTIONS_END` peut prendre pour un nom un index qui suit
    une affectation dans `mv-expand` ou `summarize` (`summarize x=y['a']`), sans effet sur un verdict ;
    `dynamic(['x'])` se lit comme un nom (plus strict, antérieur) ; `summarize hint.strategy=shuffle
    arg_max(…) by …` n'est pas lu (clés inconnues, plus strict) ; une valeur d'option numérique n'achève pas
    les options (§1 : inconnue ou refusée au chargement) ; `as hint.materialized=true['…']`, `sort by … desc['…']`
    et `top 10['…']` se lisent comme des index, `routed: yes` — juste : aucun n'écrit la colonne.
- **Ce que le tour 9 laisse ouvert** (doc et témoins seuls, aucun changement de la mesure) :
  - **un appelant IPv6 avec son port dans une table de stockage** : `_caller_ip` (`glorfindel/detection_rules.py`,
    RulePoller) n'ôte le port que d'une valeur à un seul « : ». Si une table de stockage écrit l'appelant IPv6
    avec son port (`[fd00::4]:443`), la watch ne route pas cette valeur ; la mesure, pour une règle de stockage
    du client qui n'ôte pas le port, route l'IPv6 brute de la carte et dit `yes`. Antérieur au lot ; la règle
    livrée (`data-exfiltration-blob`) ne garde que les appelants IPv4 privés et n'est pas touchée ; le format
    qu'Azure écrit pour un appelant IPv6 n'est pas mesuré : à mesurer au banc, un lot à part. Le commentaire
    de `_caller_ip` (« IPv6 isn't routed by this column ») est inexact — une IPv6 nue y est routée telle
    quelle — ; antérieur, il n'est pas corrigé ici ;
  - **une union dont un opérande ôte le port** : `address_rewritten` la dit vraie (la forme admise, lue en
    entier, ne tient pas devant la `)` qui ferme l'opérande) : le chemin par adresse inconnu — plus strict ; et
    l'union, qui écrit une clé, ne dit pas ses colonnes : toute la lecture inconnue (étape 1 de la règle du
    routage).
- **L'attribution affichée** (`resource`) d'une règle à deux clés dont seul le chemin par adresse est
  essayé (le stockage) : la colonne dit la clé que la requête garde, pas le chemin que la mesure a lu.
- **La fraîcheur d'une règle qui commence par un `let`** (`log_freshness`, hors de la mesure) suit encore
  la table du `let` (`table_of` lit la première table de la première instruction) : un lot de la watch.
- **La carte des adresses** que lit la commande est une photographie d'Azure à l'instant de la mesure, pas
  celle que la watch tient en cache (5 minutes, la précédente gardée quand Azure refuse) : leur
  concordance n'est pas mesurée. Une carte illisible pour la commande dit inconnu le chemin par adresse alors que la watch route
  encore sur son cache ; une interface toute neuve peut faire dire `yes` avant que la watch ne la voie.
