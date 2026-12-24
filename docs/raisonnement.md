# Le raisonnement et le modèle dans Eregion

_Référence — 22/11 (RAI1, #1045). La carte d'ensemble : où un modèle intervient, sur quoi il raisonne,
ce qu'il rend, ce que le code vérifie derrière lui, avec quels modèles, et comment on le mesure. Elle
renvoie au détail, sans le recopier. Elle est tenue à jour par chaque lot qui change ce qu'un modèle lit
ou rend, à commencer par ENQ2 à ENQ6, MEM2 et MEM-H (§10)._

**Règle de lecture.** Chaque fait sur le code cite son `fichier:ligne`, au commit de base `a815a927` ;
ceux de `glorfindel/agent.py` et de `glorfindel/enquiry/`, tels que les laisse ENQ2 (sur `26ec6587`).
Un numéro de ligne vieillit : à chaque mise à jour, on relit le code et on refait les numéros. Les
schémas sont en Mermaid, avec le code couleur d'[`architecture.md`](architecture.md) (bleu = code de
Glorfindel, ambre = garde, vert = humain ou succès, rose = escalade, gris = données, rouge = Annatar),
plus une couleur à part : **sarcelle = un modèle** (un LLM, ou le modèle d'embedding de la mémoire).

**Lié** : [`glorfindel.md`](glorfindel.md) (le graphe, les gardes de `decide`, les modes) ;
[`architecture.md`](architecture.md) (« La place du modèle », « Les gardes qui encadrent le LLM ») ;
[`analysis.md`](analysis.md) (IA0, IA1) ; [`operations.md`](operations.md) (le harnais, le verrou) ;
[`observation.md`](observation.md) (la calibration en production) ;
[`design/memoire.md`](design/memoire.md) (MEM1) ;
[`design/dossier-isolation.md`](design/dossier-isolation.md) (DOS2, la décision notée ; DOS4, les lectures
d'Azure du dossier, et DOS5, ses requêtes KQL, qui n'entrent pas dans ce que voit le modèle : ni le signal, ni
la mémoire, ni le message ne changent, un test le fige à l'octet) ;
[`design/enquete-raisonnee.md`](design/enquete-raisonnee.md) (ENQ1, la 0.7) ;
[`design/modele-de-menace.md`](design/modele-de-menace.md) (§4, le fournisseur du modèle).

---

## 0. En bref

- **Un modèle propose, le code décide.** Quatre endroits appellent un LLM : la décision de Glorfindel
  (`decide`), l'écriture d'une règle, le planificateur de campagne d'Annatar (facultatif) et l'IA
  d'analyse (le rapport IA0, le tri IA1) ; un cinquième derrière un interrupteur éteint par défaut,
  l'enquête en `loop` (ENQ5b, §10.4), où le modèle choisit ses lectures. Chacun rend un appel d'outil à schéma fixe ; le code le lit
  défensivement, puis le juge. Aucun ne détecte, n'agit, ni ne vérifie (§1).
- **En service à la 1.0, les deux interrupteurs sont allumés sur Imladris (anciennement H0)** (la décision de Jonathan du 02/12,
  ENQ7, #1528) : l'enquête en boucle (`GLORFINDEL_ENQUIRY=loop`) et la mémoire par clés (`GLORFINDEL_MEMORY=cles`),
  par la configuration d'Imladris ; les défauts du code restent `fixed` et la distance, et les états appris
  (`GLORFINDEL_ENQUIRY_LEARNED`) restent éteints. Le coût : deux à quatre fois une décision seule (§10.4).
- **La mémoire n'a pas de LLM.** Elle range les cycles dans ChromaDB, sous un modèle d'embedding
  local ; le texte cherché n'est qu'un gabarit, et MEM1 a mesuré que la distance ne fait pas mieux que
  la date (§6). MEM2 a écrit la mémoire par clés et par date, sur SQLite, derrière un interrupteur
  éteint (`GLORFINDEL_MEMORY`) : éteint, le modèle voit ce qu'il voyait, à l'octet (§6). La séance de
  harnais du 24/11 : sous l'enquête, les clés valent la distance ; une mémoire abaisse la confiance sous le seuil, sans
  ôter au modèle l'isolement qu'il propose ; aucune citation
  n'y est vérifiée, elle ne mesure donc pas encore l'enquête (§6, §10.2). **Sur une technique grave, aucune
  décision passée n'est montrée au modèle**, ni les cas passés, ni la dernière enquête sur l'objet ; **à la levée
  après un restore, aucun cas passé** (PCG1, #2201, décisions de Jonathan du 24/12) : la mémoire n'est pas
  interrogée, il juge sur le signal et l'état de la VM (§6, avec ce qui reste montré).
- **Ce qui reste au code** : la détection, la corrélation, l'enquête d'aujourd'hui (six lectures d'un
  catalogue fermé, choisies par un aiguillage fixe), la décision sur le plan de contrôle et sur une identité, les actions, la vérification, les
  gardes et le routage (§1.3).
- **Avant l'appel, le plafond de la watch**, une borne qui tient (PRT1) : dix appels au modèle par
  minute pour toute la watch, dont six au plus pour les détections basses ; chaque décision réserve à
  son admission tous les tirages qu'elle peut faire et rend ceux qu'elle n'a pas faits ; les graves
  gardent toujours quatre places ; seul le plancher B3a passe au-delà.
  Au-delà, une détection basse est une carte sans décision, une grave attend sa place. À ne pas confondre avec le **plafond de la règle**,
  qui borne l'action après la réponse (§2.5, §2.6).
- **Trois modèles par défaut, un seul endroit** (`eregion_core/models.py`), tous appelés par LiteLLM et
  par une seule fonction (`eregion_core/llm_call.py`) qui force l'outil quand le modèle l'accepte. Le
  modèle par défaut de Glorfindel refuse le choix forcé comme la température : ses décisions partent
  en `auto`, et une réponse sans outil est redemandée, deux fois au plus, avant de devenir une escalade
  (NTC1, §2.3). Une réponse que le fournisseur a refusée ou coupée ne décide rien, quoi qu'elle porte ; après un
  refus, un second modèle est demandé une fois, `claude-sonnet-5` (`REFUSAL_FALLBACK`), sinon un humain (RFS1,
  §2.3). Le modèle de l'analyse n'est jamais celui
  de Glorfindel (§7).
- **Ce que voit le modèle de la décision ne change pas sans un run de bout en bout** (la règle de
  `CLAUDE.md`), sauf un changement de la source du prompt ou de l'outil dont le rendu reste identique
  à l'octet, figé par un test (la dispense d'IR1a, §2.4).
- **La porte de confiance apprend, sans jamais lire la confiance** (CAL1) : la confiance d'une décision
  est la médiane de ses tirages ; chaque action a son seuil, tiré des verdicts humains et du banc
  confirmé ; remonter s'applique seul, baisser attend un humain sur une carte, jamais sous 0,6 ni pour
  une détection grave ou une levée (§2.7).
- **La mesure** : le harnais (`make llm-compare`) note l'intégration, le jugement et les erreurs
  surconfiantes, et la latence, les jetons et le coût de chaque appel (HRN1) ; il atteste chaque verrou de dépendances pour le CD d'Imladris (anciennement H0) ; le
  rapport d'observation mesure la calibration sur les cartes jugées (§8).
- **Vers la 0.7**, l'enquête devient un raisonnement du modèle sur une base qui apprend, sans que la base
  devienne jamais une garde (§10).

---

## 1. Où le modèle intervient, et où il n'intervient pas

### 1.1 La chaîne de Glorfindel : le code et le modèle

Le graphe est construit dans `_build_graph` (`glorfindel/agent.py:3253`). Deux nœuds appellent un
LLM : `decide` (`agent.py:1824-2038`) et `propose_detection_rule` (`agent.py:3027`) ; un troisième,
`investigate`, seulement quand `GLORFINDEL_ENQUIRY=loop` (ENQ5b, §10.4 ; le schéma ci-dessous montre le
défaut du code, `fixed` ; en service sur Imladris à la 1.0, `loop`, §10.4). La mémoire entre par `load_context`, qui demande trois cycles semblables, sauf sur une technique grave
et à la levée après un restore, qui n'en reçoivent aucun (PCG1, §6 ; `agent.py:304`).

```mermaid
flowchart LR
    RP["RulePoller<br/>règles déterministes"] --> LC["load_context"]
    MEM[("mémoire des cycles<br/>embedding local")] -.->|"3 cycles réels,<br/>aucun sur une technique grave<br/>ni à la levée après un restore"| LC
    LC -->|"detection"| PD["poll_detection"]
    PD --> CF["confirm_facts<br/>faits de la corrélation"]
    CF --> INV["investigate<br/>six lectures du catalogue,<br/>aiguillage fixe"]
    INV --> Q{"decide, d'abord :<br/>plan de contrôle<br/>ou identité ?"}
    Q -->|"oui"| CARD["carte écrite par le code<br/>aucun appel au modèle"]
    Q -->|"non"| MSG["_build_user_message"]
    MSG --> LLM["le modèle<br/>security_decision"]
    LLM --> G{"lecture défensive,<br/>gardes, mode,<br/>accord des tirages"}
    G -->|"part seule"| EX["execute_action"]
    EX --> VA["verify_action<br/>relit le cloud"]
    VA -->|"vérifiée"| SC["store_cycle"]
    VA -->|"non vérifiée"| ESC
    G -->|"retenue"| ESC["escalate_to_human"]
    CARD --> ESC
    ESC --> SC
    LC -->|"detection_missed"| FN{"un faux négatif :<br/>le RulePoller l'a vue ?"}
    FN -->|"oui"| SC
    FN -->|"non"| RC{"une règle couvre<br/>déjà la technique ?"}
    RC -->|"oui"| ESC
    RC -->|"non"| AUT["le modèle<br/>propose_detection_rule"]
    AUT --> PR["proposition<br/>qu'un humain approuve"]
    PR --> ESC
    SC -.->|"cycle rangé"| MEM
    classDef blue fill:#2f6fd6,stroke:#1d4a9a,color:#ffffff
    classDef guard fill:#f2b33d,stroke:#b07a12,color:#2b1d00
    classDef warn fill:#fbe3e3,stroke:#d64545,color:#7a1f1f
    classDef model fill:#0f8b8d,stroke:#0a5f60,color:#ffffff
    classDef human fill:#2e9e6a,stroke:#1d6b47,color:#ffffff
    class RP,LC,PD,CF,INV,MSG,EX,SC,CARD blue
    class Q,G,FN,RC,VA guard
    class ESC warn
    class LLM,AUT,MEM model
    class PR human
```

- `decide` sort avant tout appel sur une détection d'identité ou du plan de contrôle
  (`agent.py:1868-1871`) : leur carte est écrite par le code (`_identity_decision`, `agent.py:1123` ;
  `_control_plane_decision`, `agent.py:1058`).
- Sur une détection manquée, le nœud écarte d'abord un faux négatif (`agent.py:3054`), qui va droit à
  `store_cycle` (`agent.py:3208-3210`), et une technique déjà couverte par une règle (`agent.py:3101`),
  avant d'appeler le modèle.
- Une action dont l'effet n'est pas vérifié sur le cloud part en carte (`_route_after_verify`,
  `agent.py:3213-3219`).
- Toute exception d'un cycle finit en carte `cycle_failed`, jamais en action (`agent.py:3381`,
  `record_cycle_failure`, `agent.py:3384`).

### 1.2 Les modèles, par composant

```mermaid
flowchart LR
    subgraph GL["Glorfindel"]
        DEC["decide"]
        AUT["écriture d'une règle<br/>propose_detection_rule,<br/>glorfindel propose-rules"]
        MEMG["mémoire des cycles"]
    end
    subgraph AN["Annatar"]
        PLAN["planificateur<br/>de campagne, --llm"]
    end
    subgraph IA["IA d'analyse"]
        IA0["IA0, le rapport"]
        IA1["IA1, le tri"]
        IDX["index des runs<br/>SQLite, aucun modèle"]
    end
    MG["GLORFINDEL_LLM_MODEL<br/>claude-sonnet-5-5"]
    MA["ANNATAR_LLM_MODEL<br/>claude-sonnet-4-6"]
    MX["EREGION_ANALYSIS_MODEL<br/>claude-haiku-5-5"]
    EMB["embedding de ChromaDB<br/>local, aucun appel"]
    DEC --> MG
    AUT --> MG
    PLAN --> MA
    IA0 --> MX
    IA1 --> MX
    MEMG --> EMB
    MX -.-|"jamais le même :<br/>separation.check_model"| MG
    classDef blue fill:#2f6fd6,stroke:#1d4a9a,color:#ffffff
    classDef red fill:#d64545,stroke:#9a2f2f,color:#ffffff
    classDef data fill:#e8e8e8,stroke:#9a9a9a,color:#2b2b2b
    classDef model fill:#0f8b8d,stroke:#0a5f60,color:#ffffff
    class DEC,AUT,MEMG blue
    class PLAN red
    class IA0,IA1,IDX data
    class MG,MA,MX,EMB model
```

| Usage | Où | Outil rendu | Modèle par défaut | Ce que le code fait derrière |
|---|---|---|---|---|
| La décision | `glorfindel/agent.py:1824` | `security_decision` (`agent.py:104-170`) | `DEFAULT_LLM_MODEL` | lecture défensive, gardes, mode, accord des tirages (§2.3) |
| L'écriture d'une règle | `glorfindel/detection_authoring.py:339` | `propose_detection_rule` (`detection_authoring.py:165`) | le même | une proposition, jugée routable, approuvée par un humain (§3) |
| L'enquête, l'interrupteur allumé (`GLORFINDEL_ENQUIRY=loop`, ENQ5b) | `glorfindel/enquiry/production.py:114` | `enquete` (`glorfindel/enquiry/message.py:28`) : une lecture par son id, ou la conclusion | celui de la décision | le catalogue fermé, N et T, les lectures obligatoires lancées par le code, les citations revues par `decide` (§10.4) |
| Le plan d'une campagne | `annatar/campaign/planner.py:125` | `campaign_plan` (`planner.py:51-82`) | `DEFAULT_ANNATAR_MODEL` | filtre au catalogue, ordre et budget fixés par le code (§4) |
| Le rapport IA0 | `analysis/campaign_report.py:1155` | `campaign_report` (`campaign_report.py:68-94`) | `DEFAULT_ANALYSIS_MODEL` | chaque affirmation vérifiée contre les runs qu'elle cite (§5) |
| Le tri IA1 | `analysis/triage.py:504` | `campaign_triage` (`triage.py:435-462`) | le même | chaque entrée vérifiée, toute proposition `pending` (§5) |
| La mémoire, l'interrupteur éteint (le défaut) | `glorfindel/memory.py:172-175` | aucun | l'embedding par défaut de ChromaDB | filtres de source, d'âge et de VM (§6) |
| La mémoire, l'interrupteur allumé (`GLORFINDEL_MEMORY=cles`, MEM2) | `glorfindel/memory_keys.py:258-288` | aucun | aucun : une table SQLite, lue par clés et par date | les mêmes filtres, la technique dans les clés, le verdict humain dit et préféré (MEM2b, §6), sa cause dite (VRD1) |
| L'index de l'IA d'analyse | `analysis/run_index.py:1-8` | aucun | aucun : une table SQLite, lue par clés (MEM3) | jamais la mémoire de Glorfindel (§5) |

Gothmog, Orodruin, la console et le bot n'appellent aucun modèle. **Le manuel public suit cette table**
(MAN4, #1403) : son schéma d'ensemble et son flux « Inside Glorfindel » marquent un modèle là où une
ligne de la table en nomme un (un modèle par défaut qui n'est pas « aucun »), et seulement là, chaque
marque nommant le fichier de la colonne « Où » ; `tests/unit/test_manuel_flow.py` échoue sinon. Une
ligne ajoutée ici, ou retirée, se reporte dans `docs/manuel/index.html` et `docs/manuel/flow.json`. La console affiche seulement le nom
du modèle de Glorfindel (`eregion_console/api.py:1088-1090`).

### 1.3 Ce qui reste au code

- **La détection** : le RulePoller lance les règles, en continu (`glorfindel/detection_rules.py:1738`).
  Aucun modèle sur ce chemin : une règle écrite par un modèle n'y entre qu'approuvée
  (`detection_authoring.py:19-22`).
- **La corrélation** : un brute force et la connexion qui le suit, un sudo et la session qui le porte,
  liés dans le RulePoller, « jamais dans le prompt, jamais par la confiance du modèle »
  (`glorfindel/correlation.py:1-7` ; [`design/correlation.md`](design/correlation.md)).
- **L'enquête d'aujourd'hui** : six lectures, choisies par le code sur les colonnes de la ligne,
  bornées à la VM du registre (`investigate`, `agent.py:540-603`). Depuis ENQ2, elles viennent d'un
  catalogue fermé (`glorfindel/enquiry/catalog.py:237-266`) : chacune a sa phrase pour le modèle, ses
  paramètres remplis par le code (chacun avec sa vérification), sa fenêtre (son `ago()`, comptée depuis
  la lecture ; l'ancrage sur le signal vient avec le lecteur KQL d'ENQ5), sa latence, son auteur et ce qu'elle sait dire
  sous Linux et sous Windows ; l'aiguillage reste celui d'avant (`glorfindel/enquiry/fixed.py:37-53`). Chaque
  lecture finit dans un état parmi sept (`catalog.py:53`, `outcome`, `:297`), qui reste au code. Le
  modèle ne peut demander aucune lecture : son seul outil est la décision (ENQ1 §1.1).
- **Le plan de contrôle et l'identité** : la carte est écrite par le code, sans enquête, sans appel et
  sans action recommandée (`agent.py:1061-1066`, `agent.py:1126-1132`).
- **Les actions** : une liste fermée et réversible (`AUTONOMOUS_ACTIONS`,
  `glorfindel/response/policy.py:10-17`) ; le reste demande un humain (`policy.py:35-46`), quelle que
  soit la confiance.
- **La vérification** : `verify_action` relit l'état du cloud après l'action (`agent.py:2456`).
- **Le routage** : une décision escaladée, une action qui demande un humain ou une action inconnue
  partent en carte (`_route_after_decide`, `agent.py:3228-3240`).
- **Chez Annatar et dans l'analyse** : la matérialisation d'un scénario (`annatar/campaign/synthesizer.py:1-5`),
  les faits d'une campagne et ses comptes (`analysis/campaign_report.py:6-8`), les éléments du tri et
  leurs causes (`analysis/triage.py:8-27`).

---

## 2. La décision de Glorfindel (`decide`)

### 2.1 Ce qu'elle lit

Deux messages (`agent.py:1917-1934`) :

- **Le prompt système**, `_SYSTEM_PROMPT` (`agent.py:172-242`) : la frontière d'autonomie, les critères
  de décision (ce qui est arrivé, ce que fait l'action, l'action minimale), les types d'événements, l'usage
  des cycles passés, puis les exemples. Il est mis en cache chez le fournisseur
  (`cache_control`, `agent.py:1924`).
- **Les exemples**, à la fin du prompt : six décisions validées (`glorfindel/few_shot_examples.yaml`), mises en
  forme au chargement (`_load_few_shot_examples`, `agent.py:30-63`). Chacune donne ses faits (`facts`), des
  énoncés, puis sa conclusion ; jamais une suite de questions et de réponses à imiter (RSN1, §2.2).
- **Le message**, `_build_user_message` (`agent.py:3456-3562`), en Markdown :
  - le signal entier, en JSON ;
  - l'indicateur principal normalisé ;
  - le contexte de l'enquête : une lecture sans lignes s'écrit « aucun résultat », qu'elle soit vide,
    sans objet (le compteur `Process` sous Linux), en échec ou refusée — ENQ2 n'y change rien
    (`Reading.seen`, `glorfindel/enquiry/catalog.py:133-135` ; le message figé à l'octet sur des
    signaux Linux et Windows, `tests/unit/test_enquiry_catalog.py`) ;
  - l'incident en cours sur la ressource ;
  - **l'état actuel de la VM**, lu dans les fichiers d'état, « source de vérité » (`agent.py:3526`, `:3532`) ;
  - les cycles passés, chacun avec sa source, `[RÉEL]` ou `[EXERCICE]` (`agent.py:3453`,
    `agent.py:3551-3557`), donnés comme historique, jamais comme état. **Sur une technique grave et à la
    levée après un restore, il n'y en a aucun** (PCG1, §6). Chacun porte son `outcome` entier
    (`memory._cycle_to_text`), les 200 premiers caractères de la justification d'alors, annoncés
    « justification: » (RSN1, §2.2) et, pour une escalade, **la raison de sa carte** : `escalate_to_human` la
    recopie dans `outcome.reason`. Les raisons qu'écrivent les gardes de `decide` sur le plan des données
    reviennent donc au modèle, au cycle suivant ; un cycle du plan de contrôle ou d'une identité n'entre
    jamais dans la mémoire (ENG1e, #1336 ; `tests/unit/test_cycle_line.py`,
    `test_an_escalation_s_reason_reaches_the_model_by_the_memory_s_cycle`). **ENG1b (#1334) l'avait
    changé sans run de bout en bout** : la marque d'une compromission (COR1), passée en anglais, entrait
    ainsi dans la mémoire (« Account possibly compromised : … » au lieu de « Compte peut-être compromis :
    … »). ENG1e la rétablit à l'octet : `_correlation_said` écrit la marque française
    (`escalations.COMPROMISE_MARKS[1]`), et la ligne de mémoire d'une escalade de compromission est figée
    sur celle de main avant ENG1b, b6e17266 (`test_a_compromise_s_escalation_gives_the_model_what_it_read_before_eng1b`,
    mutant M8623). La carte de compromission affiche donc la marque française jusqu'au lot qui la
    traduira, avec un run de bout en bout de la main de Jonathan.
    Depuis ISO6b (#1824), l'`outcome` d'un blocage porte aussi `session_cut` quand la watch a vu
    l'adresse se connecter (la coupure de ses sessions, ou pourquoi elle n'a pas tourné) : le modèle le
    lit par la mémoire, au cycle suivant. Des connexions vues, il ne garde que leur nombre et l'heure de
    la dernière (`logins_seen`, `last_login_at`), **jamais un compte** : le nom d'un compte est le texte
    d'une ligne syslog, que tout utilisateur de la VM peut écrire (SEC-A3a) ; la carte qui propose le
    blocage le dit, la mémoire non (relecture r1, M3820). Un blocage sans connexion vue garde son `outcome` d'avant
    (`glorfindel/block_cut.py`, `docs/glorfindel.md`, « Le blocage et les sessions déjà ouvertes »).
    Depuis ISO6c (#1925), la raison d'un blocage dont la coupure n'a pas tenu (`outcome.error`, et
    `outcome.reason` par la carte) finit sur ce que ferait l'isolement **selon le système de la VM** : la
    coupure qui a répondu Windows, sinon l'enquête du cycle (`systeme`, seulement avec
    `GLORFINDEL_ENQUIRY=loop`), sinon rien de promis. Le modèle lit donc « isolate the VM to cut them »
    sous Linux comme avant, « isolating the VM does not cut them either (Windows) » sous Windows, et
    « isolating the VM cuts them under Linux only, not under Windows » quand le système n'est pas connu —
    le cas par défaut ; avant ISO6c, il lisait « isolate the VM to cut them » dans tous les cas. Le texte du
    blocage seul (« Blocked: new connections only; … ») n'entre pas dans l'`outcome`. Ni
    `_build_user_message()`, ni `_SYSTEM_PROMPT`, ni `few_shot_examples.yaml` ne changent.

Ce que le modèle ne voit jamais : les requêtes en échec ou non lancées (`telemetry_gaps`, gardées hors
du signal, `investigate`, `agent.py:545-551` ; `Reading.gap`, `catalog.py:138-140`), l'état de chaque
lecture, si le signal courant est un exercice, le plan d'une carte
d'identité, et les champs de la ligne du cycle (§7.4).

### 2.2 Ce qu'elle rend

Un appel de l'outil `security_decision` (`agent.py:104-170`), huit champs requis : `justification`,
`confidence`, `action`, `reversible`, `explanation`, `escalate`, `escalation_reason`,
`suggested_steps`. La liste des actions qu'il annonce vient du code (`AUTONOMOUS_ACTIONS`,
`MODEL_GATED_ACTIONS`). Une action hors de ces listes est permise : elle part toujours en carte.

**Une justification, jamais le raisonnement du modèle (RSN1, #2185).** Le constat, le 23/12 : une sonde de 34
appels sur `claude-sonnet-5-5` en a eu 13 refusés, tous de la catégorie `reasoning_extraction`. Le fournisseur
donne cette raison à une demande qui fait écrire au modèle son raisonnement, par exemple dans un champ d'outil. Or
l'outil exigeait un champ `reasoning`, « Step-by-step reasoning », et le prompt montrait des « reasoning chains » à
imiter. C'est la cause très probable ; **elle reste à mesurer**, par la sonde du harnais. La décision de Jonathan, le
même jour : corriger la demande.

- **Ce qui est demandé** : `justification`, deux à quatre phrases, les faits observés dans le signal et pourquoi cette
  action convient. `explanation` reste la phrase que lit l'opérateur sur la carte. L'ordre des champs, les sept autres
  et ce qui est requis ne changent pas.
- **Le prompt** : « How to reason » est devenu « Decision criteria » ; les critères sont les mêmes, mot pour mot. Les
  exemples énoncent leurs faits au lieu de se poser des questions ; leurs conclusions et leurs confiances n'ont pas
  bougé. Les cycles passés ne servent plus à calibrer que la confiance, et plus « reasoning patterns ».
- **La clé interne reste `reasoning`** : l'état, la mémoire, la ligne de debug, l'API de la console. Un modèle qui
  répond encore `reasoning` est lu ; si les deux sont là, `justification` l'emporte (`_parse_decision`).
- **La mémoire n'est pas migrée.** La ligne d'un cycle, celle que lisent aussi les embeddings, garde son libellé
  « reasoning: ». Seul `_build_user_message` le dit « justification: » au modèle, pour un cycle d'avant comme pour un
  neuf. Le texte d'un ancien cycle reste ce qu'il était : le début d'un raisonnement pas à pas, 200 caractères.
- **Le message** annonce les lectures d'après la détection « pour compléter le signal », et plus « pour enrichir ton
  raisonnement » ; rien de ce que le code y écrit ne parle plus d'un raisonnement.
- **La console** montre une courte justification entière ; d'un ancien texte par étapes, la conclusion, comme avant
  (`eregion_console/reasoning_text.py`).
- **Ce que disent les tests** (`tests/unit/test_decision_justification.py`, mutants M10036–M10041, M10045) : aucun nom ni
  texte de l'outil, ni le prompt rendu, ni le message (hors le texte d'un ancien cycle) ne demande ou ne
  montre un raisonnement ; les critères de sûreté sont tous là. Ce que le modèle en fait, seuls le disent la sonde, le run de bout en bout (§2.4) et le harnais, de la main de Jonathan.
- **Les autres demandes au modèle** ne changent pas. Une seule s'en approche : `analysis`, dans l'outil qui propose
  une règle (`RULE_PROPOSAL_TOOL`, `glorfindel/detection_authoring.py`), demande pourquoi la détection a manqué.
  L'enquête, le tri, le rapport de campagne et le planificateur d'Annatar demandent un résumé ou une raison courte.

### 2.3 Ce que le code vérifie derrière

```mermaid
sequenceDiagram
    participant D as decide, le code
    participant C as completion_with_tool
    participant F as le fournisseur
    D->>C: security_decision, température 0
    C->>F: outil forcé et température 0, si le modèle les accepte
    Note over C,F: refus du choix forcé ou de la température :<br/>rappel en auto ou sans température,<br/>retenu pour ce modèle et tout le processus.<br/>Le modèle par défaut refuse les deux.
    F-->>C: un appel d'outil, ou du texte sans outil
    C-->>D: la réponse
    loop aucun appel d'outil dans une réponse finie, deux fois au plus (NTC1)
        D->>C: le même appel, par la même garde du budget
        C-->>D: la réponse, ou le refus de la garde, qui arrête là
    end
    opt le fournisseur a refusé de répondre (RFS1) : rien n'en est lu
        D->>C: le même appel, une seule fois, au modèle de repli
        C-->>D: sa réponse, sinon aucune décision : un humain
    end
    Note over D: une réponse coupée à sa longueur ne décide rien non plus
    D->>D: _parse_decision : chaque champ lu pour son type
    D->>D: gardes (la porte au seuil appris de l'action, CAL1), plafond de la règle, attribution, mode
    opt une action disruptive, ou une levée, sur le point de partir seule
        loop GLORFINDEL_DECISION_DRAWS - 1 tirages, en parallèle
            D->>C: le même appel, sans température (redemandé, ou replié, de même)
            C->>F: outil forcé, s'il est accepté
            F-->>D: un tirage, jugé seul
        end
        D->>D: la confiance de la décision : la médiane des tirages
        D->>D: accord de tous, sinon unstable_decision
        D->>D: disjoncteur des actions : au-delà de 5 seules en 15 min sur le parc, action_breaker
    end
    D->>D: plancher B3a, plancher V-11 : une carte, jamais une action levée
```

**La table des gardes (POL1, #1415).** La politique d'autorisation de Glorfindel se lit en un seul endroit :
`TABLE`, dans `glorfindel/guards.py`. Chaque garde y dit ce qu'il lit (les clés du cycle), ce qu'il retient
(son `held_by`, la carte qu'il fait) et sa place. Six chemins la lisent, chacun dans cet ordre, sans copie
à la main : `decide` (MODEL), chaque tirage de confirmation (DRAW), la réisolation d'une VM en probation
(PROBATION), la décision du code quand l'appel est refusé (BUDGET), l'approbation en un clic, dans la
console comme au rejeu d'une décision approuvée (APPROVAL), et les gardes d'un geste humain que la watch
rejoue (GESTURE). Un chemin saute les gardes qui ne sont pas les siennes. Une donnée qu'un garde lit et
qui manque (le signal, l'état de l'enquête, le mode) retient la décision (`missing_input`, une carte
`cycle_failed`, jamais un clic ; en probation, une VM marquée `assets.probation_card` garde sa carte
`probation_signal`) ou refuse le geste, et ce garde n'est pas appelé : jamais un passage. Une décision qui
n'est pas un objet fait lever le chemin avant tout garde (une carte `cycle_failed`). Le schéma ci-dessous suit l'ordre
du code ; un test le tient (`tests/unit/test_guards.py`), comme il tient l'ordre de chaque chemin. Rien
de la table n'entre dans le message au modèle.

<!-- POL1: the table of the guards -->
```mermaid
flowchart TB
    subgraph DEC["Une décision — decide (MODEL), chaque tirage (DRAW), la probation (PROBATION), le chemin du code (BUDGET)"]
        direction TB
        executable["executable · MODEL DRAW PROBATION<br/>action autonome que Glorfindel ne sait pas faire → not_implemented"]
        confidence["confidence · MODEL DRAW<br/>sous le seuil appris de l'action (CAL1) → confidence"]
        signal_guardrail["signal_guardrail · MODEL PROBATION<br/>disruptive sur un signal sans indicateur → signal_guardrail"]
        corroboration["corroboration · MODEL PROBATION<br/>disruptive sur une ligne que la VM écrit, sans preuve (SEC-A3b) → corroboration"]
        release_precondition["release_precondition · MODEL BUDGET<br/>levée sans restore de Glorfindel, ou rejeu non écarté (LEV3) → release_precondition"]
        release_by_hand["release_by_hand · BUDGET<br/>la levée du code : toujours à un humain (PRT2)"]
        ordinary["ordinary · BUDGET<br/>détection ordinaire : une carte, aucune action (PRT2) → model_budget"]
        corroboration_snapshot["corroboration_snapshot · BUDGET<br/>instantané sans preuve, au-delà d'un par VM et par heure (Q2) → corroboration"]
        rule_ceiling["rule_ceiling · MODEL PROBATION<br/>ramène à l'instantané ce que la règle ne permet pas (RDW1)"]
        address_proof["address_proof · MODEL PROBATION<br/>une adresse que ses flux ne prouvent pas, après le plafond (ISO9, R-B05) → corroboration"]
        telemetry["telemetry · MODEL<br/>disruptive alors qu'une requête de l'enquête a échoué (G2, ENQ5d) → telemetry"]
        enquiry_gaps["enquiry_gaps · MODEL<br/>dit les trous de l'enquête sur la carte (ENQ5b), ne retient rien"]
        never_block["never_block · MODEL<br/>blocage d'une adresse protégée (SEC2) → never_block"]
        attribution["attribution · MODEL PROBATION BUDGET<br/>action visant une VM que la détection ne nomme pas (ATT1) → attribution"]
        mode["mode · MODEL PROBATION BUDGET<br/>human_only, la porte, une config illisible → mode_hold"]
        probation_card["probation_card · PROBATION<br/>réisolement d'une VM marquée probation_card (LEV4) → probation_card"]
        agreement["agreement · MODEL<br/>disruptive ou levée que tous les tirages ne choisissent pas (D-1) → agreement"]
        breaker["breaker · MODEL PROBATION<br/>au-delà du plafond d'actions seules du parc (DJA1) → breaker"]
        executable --> confidence --> signal_guardrail --> corroboration --> release_precondition
        release_precondition --> release_by_hand --> ordinary --> corroboration_snapshot --> rule_ceiling
        rule_ceiling --> address_proof --> telemetry --> enquiry_gaps --> never_block --> attribution --> mode
        mode --> probation_card --> agreement --> breaker
    end
    subgraph APP["L'approbation en un clic (APPROVAL) — la console, le rejeu d'une décision approuvée"]
        direction TB
        approval_unattributed["approval_unattributed<br/>carte ancrée sur une VM que la détection ne nomme pas"]
        approval_aim["approval_aim<br/>action visant une VM qu'une carte dit non attribuée (ATT1)"]
        approval_uncorroborated["approval_uncorroborated<br/>carte à laquelle une source vivante a dit non (SEC-A3b)"]
        approval_type["approval_type<br/>type de carte qu'on n'approuve pas"]
        approval_date["approval_date<br/>carte sans date lisible"]
        approval_closed["approval_closed<br/>toute carte, GLORFINDEL_APPROVAL_MAX_AGE_H ≤ 0"]
        approval_age["approval_age<br/>carte plus vieille que GLORFINDEL_APPROVAL_MAX_AGE_H"]
        approval_restore["approval_restore<br/>un restore de sa VM est venu après, ou ne se lit pas"]
        approval_door["approval_door<br/>levée d'une VM dont la porte se lit ouverte ou illisible (LEV5)"]
        approval_unattributed --> approval_aim --> approval_uncorroborated --> approval_type
        approval_type --> approval_date --> approval_closed --> approval_age --> approval_restore --> approval_door
    end
    subgraph GES["Le geste d'un humain que la watch rejoue (GESTURE, étape 11 de la file signée)"]
        direction TB
        gesture_perimeter["gesture_perimeter<br/>VM hors du périmètre de la watch"]
        gesture_approval["gesture_approval<br/>le geste d'une carte : l'approbation en un clic, datée par la proposition"]
        gesture_bot["gesture_bot<br/>demande du bot au nom d'un utilisateur que la copie de la watch n'admet pas"]
        gesture_address["gesture_address<br/>blocage sans adresse, d'une plage ou d'une adresse protégée"]
        gesture_scope["gesture_scope<br/>blocage d'une portée autre que vm ou subnet"]
        gesture_vault["gesture_vault<br/>instantané sans coffre de sauvegarde"]
        gesture_promotion["gesture_promotion<br/>promotion d'un blocage absent de la VM, ou déjà sur le sous-réseau"]
        gesture_perimeter --> gesture_approval --> gesture_bot --> gesture_address
        gesture_address --> gesture_scope --> gesture_vault --> gesture_promotion
    end
    gesture_approval -.->|"rejoue"| APP
```
<!-- /POL1 -->

- **Redemander, quand la réponse n'a pas appelé l'outil** (NTC1, #2179 ; `glorfindel/decision_call.py`,
  `ask`). Le constat, le 22/12 : 8 tirages du harnais sur 54 sans décision lisible, sur l'ancien verrou des
  dépendances comme sur le nouveau ; le 09/12, aucun. NTC1 y a lu une réponse en prose d'un modèle qui
  refuse l'outil forcé. **Le run suivant, qui gardait les raisons d'arrêt, a montré autre chose : c'étaient
  des refus du fournisseur** (`content_filter`), que redemander au même modèle ne répare pas — la puce
  suivante. La reprise reste pour ce qu'elle dit : une réponse finie (`stop`) qui a oublié l'outil. La
  décision de Jonathan, le même jour : redemander.
  - **Le même appel, les mêmes arguments, trois en tout au plus au même modèle** (`MAX_ASKS`), pour la décision et pour
    chaque tirage de confirmation. Rien n'est ajouté au message : ce que voit le modèle ne change pas.
  - **Seulement sans aucun appel d'outil, dans une réponse finie.** Un outil présent mais illisible n'est pas
    redemandé : il est lu, et escaladé (« La lecture défensive », plus bas). Une réponse refusée ou coupée ne
    l'est pas non plus (RFS1). Le planificateur d'Annatar, l'écriture d'une règle, l'enquête et
    l'analyse ne redemandent pas.
  - **Par la garde du budget, chaque fois** (PRT2, §2.5) : chaque appel lui est demandé et y est compté. Une
    garde qui refuse, ou un appel redemandé qui échoue, arrête là : la réponse sans outil reste, donc la
    décision est vide et escalade. Une grave aussi : le chemin du code (l'instantané) ne vaut que pour un
    premier appel refusé.
  - **Le plafond par minute** (PRT1) réserve un appel par tirage ; un appel redemandé est compté une fois
    la décision finie (`calls_made`). Une décision peut donc attendre jusqu'à trois appels à la suite, et
    chaque tirage de confirmation aussi.
  - **Ce qui en est écrit** : `decision_asks`, sur la seule ligne de debug du cycle (§7.4).
    `make imladris-status` compte ces réponses sur 24 h, avec celles qu'une reprise a récupérées.
- **Une réponse arrêtée ne décide rien ; après un refus, le modèle de repli une fois** (RFS1, #2183 ;
  `glorfindel/decision_call.py`, `glorfindel/decision_refusal.py`). Le constat, le 22/12 : `claude-sonnet-5-5` a
  refusé 42 appels du harnais sur 126 avec le nouveau verrou, 45 sur 116 avec l'ancien. Un refus peut tomber au
  milieu de l'appel d'outil : ses arguments sont coupés, parfois encore lisibles, et une action y était alors lue
  comme une décision. Le fournisseur le dit : ne jamais agir sur l'appel d'outil d'un tour refusé, ne pas redemander
  au modèle qui a refusé. La décision de Jonathan, le même jour : le repli sur `claude-sonnet-5`.
  - **Rien n'en est lu.** Une réponse refusée (`content_filter`, `refusal`) ou coupée (`length`, `max_tokens`)
    ne montre aucun appel d'outil à la suite (`Asked.choices`), pour la décision comme pour chaque tirage de
    confirmation. Une réponse coupée devient une escalade, sans reprise.
  - **Le repli, une seule fois** : le même appel, les mêmes arguments, au modèle que nomme une table explicite,
    par nom exact (`REFUSAL_FALLBACK`, `eregion_core/models.py`). Jamais un troisième modèle, jamais de nouveau
    celui qui a refusé, jamais le paramètre `fallbacks` de LiteLLM (la garde du budget ne le verrait pas). Le message
    n'est pas reformulé : ce que lit le modèle ne change pas.
  - **Quatre appels au plus par tirage** (`MAX_CALLS`) : trois au modèle, un à son repli.
  - **Un humain, sans repli**, quand le modèle n'est pas dans la table (un modèle local, un autre choix de
    l'opérateur), quand la catégorie du refus est connue et n'est ni `cyber` ni `frontier_llm`, quand la garde du
    budget refuse, ou quand le repli échoue, refuse, est coupé ou répond sans l'outil. Une catégorie absente laisse
    faire le repli. LiteLLM 1.114.2 (DEP7) la porte ; 1.100.4 ne la transmettait pas. `reasoning_extraction` n'a
    donc pas de repli dès que la catégorie est dite : le fournisseur n'en recommande aucun, le remède est la demande
    (RSN1, §2.2).
  - **Par la garde du budget, au prix du repli** (PRT2, §2.5) : l'appel refusé a été payé et compté, le repli est
    demandé à la garde puis compté à son propre prix. Le plafond par minute le compte comme une reprise.
  - **Les mêmes gardes, jamais plus lâches.** Ce que dit le repli passe par toute la table des gardes, l'accord des
    tirages compris. Un seuil appris sur un modèle ne sert jamais à l'autre dans le sens qui relâche : une
    décision du repli ne lit pas un seuil abaissé (une remontée vaut), un verdict « right » sur elle n'apprend rien
    à la table, un « wrong » y compte comme une erreur (§2.7).
  - **Dit partout** : `decision_model` est le modèle dont la réponse a été lue ; la carte porte `refusal`, la ligne
    « decided by … after a refusal of … » ou pourquoi personne n'a décidé, dans la console, le bot et la CLI,
    échappée ; le dossier la garde ; `make imladris-status` compte les refus sur 24 h, ceux que le repli a décidés,
    ceux restés sans décision.
- **La lecture défensive** (`_parse_decision`, `agent.py:707-775`) : pas d'appel d'outil après la reprise ou le
  repli (possible dès que l'outil n'est plus forcé, le cas du modèle par défaut), des arguments
  illisibles, un booléen en texte, une confiance hors de [0, 1] ou qui n'est pas un nombre — jamais une
  exception, jamais une action. Une action illisible est une escalade. Seuls les champs du schéma sont
  gardés.
- **Les gardes, dans l'ordre de la table** (`guards.run(guards.MODEL, …)`, `agent.py:1908`) : la garde exécutable, la porte de
  confiance (au seuil de l'action, appris sur les verdicts : §2.7), le garde-fou du signal, **la corroboration**
  (SEC-A3b, `corroboration.guard`, `_apply_corroboration_guard` de la conception : une action disruptive tirée
  d'une ligne que la VM écrit, sans le verdict `corroborated` d'une autre source pour sa cible exacte, est
  retenue ; un instantané sans preuve part seul une fois par VM et par heure, Q2 — §2.3 bis), la précondition de levée, le plafond de la règle, la preuve de
  l'adresse (ISO9, R-B05, `corroboration.address_guard` : un blocage sans ses flux est retenu, jugé sur l'action
  que le plafond laisse — ramené à l'instantané, il garde son instantané seul), la garde de
  télémétrie (qui juge l'action telle que le plafond la laisse : l'instantané qu'il permet part seul sur
  un trou, la carte du plafond dit les trous, ENQ5d), `never_block`, l'attribution, puis le mode
  d'autonomie. Ensuite l'accord des tirages (`_draw_and_agree`, `agent.py:1677`), puis le **disjoncteur des actions**
  (DJA1, `action_breaker.judge`) : un isolement ou un blocage que tout ce qui précède laisse
  partir seul est compté sur tout le parc, le réel et les exercices chacun dans son compte ; au-delà de 5 en
  15 min, il est retenu, une carte « c'est réel ? » (`action_breaker`), et il se réarme 15 min après ; il ne juge jamais une décision déjà retenue, et ne voit rien de ce que voit le modèle
  ([`glorfindel.md`](glorfindel.md), « Le disjoncteur des actions »). Puis les planchers, hors de la table
  (`agent.py:1914-1929`), qui proposent et n’exécutent jamais. Le détail de chaque garde : [`architecture.md`](architecture.md), « Les gardes qui encadrent
  le LLM », et [`glorfindel.md`](glorfindel.md).
- **La corroboration, ce que le modèle n'en voit pas** (SEC-A3b, #1391 ; [`design/corroboration.md`](design/corroboration.md)).
  Le verdict est cherché par le code, avant la décision : dans la passe du RulePoller, hors de son verrou
  (`corroboration.settle`), et sur le chemin de `respond` (`corroboration.judge_signal`, le même jugement, sans
  attendre la preuve). Il voyage **à côté** du signal — un attribut de l'objet que la file de la VM porte, que
  `json.dumps` n'écrit jamais —, puis dans `GlorfindelState["corroboration"]`, comme `telemetry_gaps`. Il n'est
  jamais une clé du signal ni une colonne de la ligne : `_build_user_message` écrit le signal entier, et le
  message que le modèle lit est **identique à l'octet** avec et sans verdict (un test le tient,
  `tests/unit/test_corroboration.py`, mutant M4579). Ni `_SYSTEM_PROMPT`, ni `_build_user_message()`, ni le
  few-shot ne changent : aucun run de bout en bout n'est dû. Une clé `corroboration` entrante (une ligne de
  `runs/`, un signal recopié) est retirée et jamais lue. Le modèle peut être trompé par une ligne forgée qu'il
  lit (l'enquête lit `Syslog`) : la garde ne lui fait pas confiance, seule l'action change de main. Le
  harnais (`scripts/llm_smoke.py`) prend chaque cas pour prouvé : il mesure le choix du modèle, jamais la
  corroboration, que tiennent ses tests. **La première source réelle** (SEC-A3f, #1405) : les blobs des VNet
  flow logs, lus par le code seul (`glorfindel/providers/azure/flow_blobs.py`) — une connexion établie de
  l'adresse vers le port 22 de la VM du registre, son port source écrit par sshd, plus qu'une poignée de main
  dans chaque sens. Le modèle n'en lit rien de plus : ni les flux, ni les ports, ni le verdict.
- **L'attente de la preuve : une décision de plus** (SEC-A3c, #1399). Une preuve arrivée après la ligne, dans
  son délai, fait un second signal de la même ligne, qui repasse par le modèle : une décision de plus par
  adresse corroborée, et ses tirages (classe basse du plafond), et les tours de l'enquête quand elle est active.
  L'attente n'ajoute rien à ce que lit le modèle, et le code du message ne change pas : même format, nourri de
  l'état du moment — le contexte de l'incident, les cycles passés (dont la première décision, retenue), un
  `signal_id` et une heure nouveaux. La marque du second signal est dans son verdict, à côté du signal, jamais
  dans le message (un test le tient) ([`glorfindel.md`](glorfindel.md), « Attendre la preuve »).
- **Les tirages** : chaque tirage de confirmation passe la garde exécutable et la porte de confiance,
  comme le premier, par le chemin DRAW de la table ; un appel en échec est un tirage qui n'accorde pas
  (`_confirming_draws`, `agent.py:1649-1676`). L'accord ne dépend pas de la confiance du premier tirage
  (`_apply_agreement_guard`, `agent.py:1695-1725`). Depuis CAL1, la levée (`release_isolation`) paie
  aussi ses tirages (`_DRAWN_ACTIONS`), et la confiance de la décision est la médiane de ses tirages
  (§2.7).
- **Un appel qui échoue**, après ses nouvelles tentatives, fait une carte `cycle_failed`
  (`agent.py:1890-1899`, `_decision_failed`, `agent.py:1744`).

### 2.4 Ce qui exige un run de bout en bout

- **La règle** (`CLAUDE.md`, Conventions) : un changement de `few_shot_examples.yaml`, de `_SYSTEM_PROMPT`
  ou de `_build_user_message()` attend un run de bout en bout sur T1486 et une autre technique, par
  Jonathan, avant la fusion. Les tests unitaires mockent le modèle : ils ne disent rien de ce qu'il en
  ferait.
- **La dispense d'IR1a** : un changement de la source du prompt ou du schéma de l'outil, dont le rendu
  reste identique à l'octet, se passe du run. Le test le fige par deux empreintes sha256
  (`tests/unit/test_identity_plan.py`, `PROMPT_SHA256` et `TOOL_SHA256`). Elle ne vaut ni pour le message ni pour
  les exemples. **RSN1 (#2185) n'en relève pas** : il change le prompt, les exemples, l'outil et, dans le message, le
  libellé des cycles passés et l'annonce des lectures. Ses empreintes sont neuves, et le run de bout en bout
  est dû avant sa fusion.
- **Ce que figent aussi les tests** : le message et le cycle de la mémoire, inchangés à l'octet par la
  ligne du cycle de DOS2 (`tests/unit/test_cycle_line.py:337`, `:356`) ; le prompt d'avant la puce de
  la clé de routage, pour le harnais des propositions (`tests/unit/test_detection_authoring.py:175`).
- **Les trois autres outils, figés eux aussi** (SEC-N, #1994) : celui de la proposition de règle
  (`RULE_PROPOSAL_TOOL`, `tests/unit/test_rule_proposal_tool_frozen.py`), ceux du tri et du rapport de
  campagne (`_TRIAGE_TOOL`, `_REPORT_TOOL`, `tests/unit/test_analysis_tools_frozen.py`), chacun par son
  sha256, pris sur `origin/main`, sur le JSON dans l'ordre où le dict est écrit (l'ordre que lit le
  modèle) ; chaque appel envoie son outil seul et le force. Ce sont des constantes : leur rendu ne
  dépend d'aucune entrée. Un changement de leur texte, d'un champ, d'une énumération ou de ce qui est
  requis fait échouer la suite ; il se fait exprès, l'empreinte changée dans la même PR (mutants
  M5329–M5330).
- **Ce qui n'en demande pas** : une garde, un plafond ou un mode qui change, quand ce que lit le modèle
  ne change pas. Ils se prouvent en tests et en mutants ([`design/preuves.md`](design/preuves.md)).
- **La langue des raisons** (ENG1e, #1336) : les textes d'`agent.py` que le modèle ne relit jamais sont
  en anglais — la décision du plan de contrôle et celle d'une identité, les cartes écrites à côté de la
  décision (l'action autonome à juger, les planchers, le plafond, la détection non contenue), les étapes,
  un cycle interrompu. Ceux qui lui reviennent restent tels qu'écrits : la raison d'une escalade du plan
  des données (par `outcome.reason`, ci-dessus), la justification de `_detection_blocked` (le
  `reasoning` du cycle), les erreurs qu'une action pose dans `outcome.error`. Leur traduction change ce
  que lit le modèle : elle attend son lot, avec un run de bout en bout, de la main de Jonathan. La
  marque de la compromission en est : ENG1b l'avait passée en anglais sans run, ENG1e rend au modèle la
  marque française (§2.1). La compromission (COR1) se lit par sa marque, dans les deux langues
  (`escalations.COMPROMISE_MARKS`, `agent._correlation_marks`), jamais par le texte jusqu'au « : » :
  elle n'est jamais dite deux fois.
- **Le mouvement latéral, derrière son interrupteur** (SEC2d, #1147 ;
  [`design/mouvement-lateral.md`](design/mouvement-lateral.md)) : `GLORFINDEL_LATERAL` éteint (le défaut),
  le modèle lit ce qu'il lisait, à l'octet — la règle livrée, le message, le prompt, l'outil
  (`tests/unit/test_lateral.py`, `test_off_nothing_the_model_sees_changes_to_the_byte`, sur les empreintes
  ci-dessus). Allumé (dans la 0.7, avec le run de bout en bout d'ENQ5), **le modèle reçoit des détections
  qu'il ne recevait jamais** : une force brute SSH dont la source est une adresse privée ou du réseau du
  client. Le message d'une détection donnée ne change pas — le prompt, `_build_user_message()`, l'outil et
  le few-shot sont les mêmes, et le test le vérifie dans les deux positions — ; ce qui change, c'est quelles
  détections lui arrivent : celles du réseau du client en plus, celles d'une origine attendue en moins
  (écartées par le RulePoller, jamais lues). **La classe de la source n'est jamais dans le message** : le
  code la juge (décision 8), jamais le modèle. Ce que le modèle décide sur la cible suit ses gardes comme
  avant ; un blocage d'une adresse du client est retenu (SEC2b), et la carte qui propose d'isoler la VM
  source s'écrit à part, quel que soit son choix — jamais une action seule. Ce que le harnais et le run
  d'ENQ5 doivent regarder : si le modèle, voyant une source interne, isole la cible (la victime) au lieu
  de laisser la carte de la source faire son office ; si le prompt, écrit pour des sources d'Internet,
  oriente vers un blocage qui sera toujours retenu.

### 2.5 Avant l'appel : la file de décision et le plafond de la watch

Une détection n'appelle pas le modèle dès qu'elle arrive. Elle attend dans la file de sa VM, puis passe
une porte, `DecisionGate`, commune à toute la watch (`glorfindel/decision_queue.py:334`, créée une
fois par la watch, `glorfindel/watch/dispatch.py:36`, appelée avant chaque décision,
`dispatch.py:92-94`). Ces bornes viennent de SEC-A2 (#631), après l'audit du 06/11 : une ligne agrégée
par ses colonnes de texte fait une détection par valeur. Un compte local d'une VM surveillée qui écrit
vingt adresses nouvelles à chaque passe faisait ainsi **720 décisions par heure sur une seule VM**,
environ 2 160 appels au modèle, et une vraie détection de rançongiciel attendait des heures derrière
elles (`decision_queue.py:1-8`).

```mermaid
flowchart LR
    D["une détection<br/>du RulePoller ou du canal"] --> Q["la file de sa VM<br/>QUEUE_MAX = 50<br/>la plus grave d'abord"]
    Q -->|"file pleine"| OUT["la moins grave sort,<br/>dite et comptée"]
    Q --> SP{"même passe,<br/>une ligne plus ancienne ?"}
    SP -->|"oui"| U["carte<br/>undecided_detection<br/>aucun appel"]
    SP -->|"non"| DD{"du RulePoller : même VM,<br/>règle, gravité, source,<br/>décidée il y a<br/>moins de 300 s ?"}
    DD -->|"oui"| U
    DD -->|"non"| CA{"du RulePoller, critique :<br/>plus de 3 adresses<br/>dans la fenêtre ?"}
    CA -->|"oui"| U
    CA -->|"non"| FL{"plancher B3a<br/>confirmé sur la VM ?"}
    FL -->|"oui, une fois<br/>par passe"| FCALL["decide<br/>ses appels dans le total,<br/>jamais dans la place des graves"]
    FL -->|"non"| PW{"plafond de la watch,<br/>réserves en cours comprises :<br/>10 appels par minute,<br/>dont 6 au plus<br/>pour la classe basse"}
    PW -->|"plein, classe basse"| U
    PW -->|"plein, grave<br/>ou critique"| W["remise dans sa file,<br/>attend sa place"]
    W --> Q
    PW -->|"place"| RES["admit : la réserve<br/>de la décision,<br/>ses tirages (3)"]
    RES --> CALL2["decide"]
    CALL2 --> SPT["spent : la réserve rendue,<br/>les appels faits comptés<br/>depuis sa fin"]
    FCALL --> SPT
    classDef blue fill:#2f6fd6,stroke:#1d4a9a,color:#ffffff
    classDef guard fill:#f2b33d,stroke:#b07a12,color:#2b1d00
    classDef warn fill:#fbe3e3,stroke:#d64545,color:#7a1f1f
    classDef model fill:#0f8b8d,stroke:#0a5f60,color:#ffffff
    classDef data fill:#e8e8e8,stroke:#9a9a9a,color:#2b2b2b
    class D,Q,SPT,RES blue
    class SP,DD,CA,FL,PW guard
    class U,OUT warn
    class W data
    class CALL2,FCALL model
```

**Les trois classes** (`gravity`, `decision_queue.py:123`) : critique (une compromission que le
RulePoller a corrélée, COR1 : le mot de sa règle seule, jamais une ligne du canal `runs/`), grave (une
technique de `GRAVE_TTPS` : T1486, T1485, T1490, T1041, T1567, `decision_queue.py:92-95` — la donnée
est détruite ou s'en va), basse (le reste).

**Les bornes, toutes avant l'appel au modèle** (les constantes : `decision_queue.py:82-109`) :
- **`QUEUE_MAX` = 50** détections par file. Au-delà, la moins grave et la plus récente sort, avec sa
  carte, dite et comptée. Une détection grave ne sort jamais pour une autre : les non graves sortent
  d'abord, et une file pleine de graves refuse la nouvelle (`decision_queue.py:10-14`, `_enter`,
  `decision_queue.py:257-276`).
- **La plus grave d'abord** : critique, puis grave, puis basse, chaque classe dans son ordre d'arrivée
  (`decision_queue.py:15-20`).
- **`DEDUP_WINDOW_S` = 300 s**, pour les détections du RulePoller seulement (`decision_queue.py:449`) :
  une décision du modèle par VM, règle, gravité et source dans la
  fenêtre. Les autres détections de la fenêtre sont nommées sur une carte, sans appel. La fenêtre ne
  s'ouvre que sur une décision qui a contenu ou mis une carte devant un humain (`decision_queue.py:21-24`,
  `spent`, `decision_queue.py:486-506`).
- **`CRITICAL_ADDRESSES` = 3** adresses distinctes de la classe critique par VM dans la fenêtre, pour
  les détections du RulePoller seulement (`decision_queue.py:449-459`) :
  deux compromissions de deux adresses sont décidées toutes les deux, un flot d'adresses forgées ne
  l'est pas (`decision_queue.py:96-99`, `:365-376`).
- **Le plafond de la watch**, une borne qui tient depuis PRT1 (#1060) : **`MODEL_CALLS_PER_MIN` = 10**
  appels au modèle par minute, pour toute la watch ; la classe basse en prend au plus
  **`LOW_CALLS_PER_MIN` = 6** (`admit`, `decision_queue.py:434-484`, le calcul `:460-480` ; la règle,
  `decision_queue.py:33-53`). Avant PRT1, `admit` réservait un appel et les tirages de D-1 n'étaient
  comptés qu'après la décision : des fils de VM admis ensemble dépassaient la borne (cinq basses, 15
  appels pour 6 ; huit graves et deux basses, 30 appels dans la minute).
  - **La réserve** : une décision réserve, à son admission, tous les appels qu'elle peut faire
    (`reserve`, `decision_queue.py:393-402`) — `decision_draws` (3 par défaut), le premier tirage et
    ceux de confirmation, quel que soit le mode de la VM, lu dans `decide` après l'admission ; une
    proposition de règle, un appel. Elle est comptée tant que la décision est en cours, quelle que soit
    sa durée. Une réserve ne dépasse jamais la place de sa classe (6 pour la basse, 4 pour les
    graves) : une décision tient toujours dans une minute vide, et avec `GLORFINDEL_DECISION_DRAWS`
    au-dessus de 4, les tirages au-delà sont comptés après elle, comme avant.
  - **La réserve rendue** : à sa fin, la décision rend ce qu'elle n'a pas fait, et les appels faits
    comptent depuis sa fin, le côté sûr (`spent`, `decision_queue.py:486-506` ; `calls_made`,
    `decision_queue.py:175-188`). Un appel en `human_only`, en `non_disruptive` ou quand une garde a
    retenu l'action avant les tirages ; aucun quand le modèle n'a pas été atteint (`decision_model`
    absent : une identité ou le plan de contrôle lus en profondeur par `decide`). Ce qui ne se lit pas
    garde sa réserve : un appel qui échoue reste compté, un cycle échoué ou un graphe qui lève aussi
    (`decide_or_card`, `decision_queue.py:641-659`).
  - **À tout instant**, hors du plancher B3a, les appels comptés dans la minute glissante, réserves en cours comprises,
    restent sous dix, ceux de la classe basse sous six, et les graves et les critiques gardent leurs
    quatre places : une basse n'est admise que si sa réserve tient dans la place de la classe basse
    **et** dans le total ; une grave, si elle tient dans le total **ou** dans la place des graves. Le
    prix : la classe basse admet au plus deux décisions à trois tirages par minute, ou quatre d'un
    appel (une place de trois doit rester libre pour chacune).
  - Plafond atteint, une détection **basse** devient une carte `undecided_detection` (jamais une attaque
    que le monitoring a manquée, `detection_timeout` : elle attend, dans sa classe) : aucune action,
    aucune enquête, rien dans la mémoire (`record_undecided`, `decision_queue.py:571` ;
    `decision_queue.py:69-72`).
  - Plafond atteint, une détection **grave ou critique** n'est pas écartée : elle retourne dans sa
    file et attend sa place, le temps qu'un appel de la dernière minute vieillisse, ou au plus 5 s
    tant qu'une décision en cours peut rendre sa réserve (`room_in`, `decision_queue.py:404-411` ;
    `decide_or_card`, `decision_queue.py:641-659` ; `dispatch.py:95-97`). Sauf file pleine : elle en
    sort alors, dite et comptée (`dispatch.py:96`, `_enter`, `decision_queue.py:257-276`) — jamais
    une levée après un restore, protégée dans sa file comme une détection d'une technique grave
    (`protect`, `decision_queue.py:249`, `protected`, `:166-172`).
  - Le plancher B3a reste **le seul dépassement admis**, sur une détection seulement, comme celui de
    `decide` : sur une VM où un brute force a réussi puis root a été pris, sa détection passe, une fois
    par passe de sa règle ; une ligne du canal `runs/`, une fois par VM et par source dans la fenêtre
    (`_floor`, `decision_queue.py:413-432`). Ses appels sont comptés dans le total — la classe basse
    lui cède la place —, jamais dans la place des graves, qui gardent leurs quatre places
    (`_recent`, `decision_queue.py:382-391` ; `decision_queue.py:60-67`).
- **Ce qui appelle le modèle est compté** (`calls_model`, `MODEL_EVENTS`, `decision_queue.py:104-107`,
  `:146-149`) : une détection ; une attaque que le monitoring a manquée (`detection_timeout`, une ligne du
  canal `runs/` dont la décision préserve la VM), comptée et rangée dans la classe de sa technique,
  comme toute ligne du canal — jamais grave par son seul événement (SEC-E, V-08) — et jamais une
  carte : au-delà, elle attend, bornée par `CHANNEL_QUEUED_PER_VM` et `QUEUE_MAX` ; la levée après un
  restore vérifié (`recovery_complete`), comptée et rangée comme une grave quelle que soit sa
  technique (`call_class`, `decision_queue.py:152-163`) : jamais une carte, elle attend sa place ; et
  une proposition de règle (`detection_missed`, un
  exercice : comptée comme une basse ; au-delà, une carte « proposition de règle non faite
  (plafond) : relancer le scénario », avec ses étapes, `decision_queue.py:562-568` : rien ne la
  redemande). Une détection du plan de contrôle ou d'une identité est décidée par le code et ne
  compte pas (`decision_queue.py:71-72`).
- **`glorfindel respond`**, lancé à la main sur un fichier, ne passe pas par cette porte : seule la
  watch la crée (`dispatch.py:36`).

**Le disjoncteur en dollars (PRT2, #1160).** Le plafond de la watch borne combien d'appels par minute ; le
disjoncteur borne ce qu'ils coûtent, par jour UTC (`glorfindel/model_budget.py`, décisions de Jonathan des
23 et 24/11). Il est jugé **avant** la porte (`decide_or_card`, `budget.judge`), qui garde tout ce que
PRT1 tient derrière lui ; il n'est créé que par la watch (`dispatch.py`, `Ledger`, installé comme le garde
de chaque appel de son processus dans `eregion_core/llm_call.py`).

```mermaid
flowchart LR
    D["une détection<br/>qui appelle le modèle"] --> S{"sa source<br/>(B2) et la zone<br/>de la VM"}
    S -->|"exercice, banc<br/>ou jumeau"| EX{"exercices :<br/>5 $ par jour,<br/>2 $ par campagne"}
    S -->|"réel, production,<br/>inconnue"| G{"grave<br/>ou critique ?"}
    G -->|"oui"| R1{"le réel, 5 $ par jour :<br/>le plancher de 1 $ pour toutes les graves,<br/>0,50 $ par objet critique<br/>pour les siennes seules<br/>(au plus 2,50 $)"}
    G -->|"non"| R3{"le réel hors de<br/>la réserve des graves,<br/>et 3 $ par VM"}
    EX -->|"place"| GATE["la porte de PRT1<br/>puis decide"]
    R1 -->|"place"| GATE
    R3 -->|"place"| GATE
    EX -->|"épuisé"| PAUSE["carte : exercice en pause<br/>aucun appel"]
    R3 -->|"épuisé"| CARD["carte<br/>undecided_detection"]
    R1 -->|"épuisé"| CODE["le chemin du code :<br/>l'instantané sous le mode,<br/>une carte, aucun appel"]
    classDef blue fill:#2f6fd6,stroke:#1d4a9a,color:#ffffff
    classDef guard fill:#f2b33d,stroke:#b07a12,color:#2b1d00
    classDef warn fill:#fbe3e3,stroke:#d64545,color:#7a1f1f
    classDef model fill:#0f8b8d,stroke:#0a5f60,color:#ffffff
    class D blue
    class S,G,EX,R1,R3 guard
    class PAUSE,CARD,CODE warn
    class GATE model
```

- **Deux enveloppes**, chacune avec son disjoncteur général : le réel (5 $ par jour) et les exercices
  (5 $ par jour pour Annatar, Gothmog et le drill ensemble, 2 $ par campagne). Épuisés, les exercices se
  mettent en pause ; le réel continue. L'enveloppe se choisit par la source de l'événement (`_cycle_source`,
  B2) : un exercice seulement quand une fenêtre d'injecteur couvre la VM **et** que sa zone, lue par la
  watch, est `bench` ou `twin` ; une source « exercice » en zone `production`, une zone illisible, une
  source inconnue comptent au réel. Une force brute venue d'Internet sur une VM du banc, hors fenêtre, est
  du réel. Les appels du planificateur d'Annatar restent hors de la porte (son processus n'a pas de garde) ;
  la watch les compte dans l'enveloppe des exercices quand il tourne sur son hôte (PRT3b, ci-dessous).
  Le rapport d'une campagne tirée du canal d'exercice, écrit par la watch hors de toute décision, compte
  aussi aux exercices (son seau de campagne compris), jamais au réel, et au plus 20 par jour (SEC-L,
  `docs/operations.md`, « Le budget du modèle »).
- **Trois seaux.** Les graves (la classe critique ou grave de `call_class`, la levée après un restore
  comprise) ont une réserve que les ordinaires ne prennent jamais (décision de Jonathan du 24/11) : un
  plancher de 1 $, et 0,50 $ de plus par objet critique — une entrée `priority: essential`
  d'`assets.list` (PRI2a, #1219 ; `critical: true` dans l'ancien format `autonomy:`), lue strictement
  (`glorfindel/config_assets.py`), une VM l'étant par `level_of` (l'entrée exacte, puis le motif le plus
  long) —, jusqu'à 2,50 $ : réserve = min(2,50 $ ;
  1 $ + 0,50 $ × objets critiques). Le plancher sert à toutes les graves ; la part qu'apportent les objets
  critiques ne sert qu'aux graves des objets critiques (décision de Jonathan du 24/11) : une rafale de
  graves sur des VM non critiques s'arrête avant elle (`real/noncritical`), et une grave sur un objet
  critique puise dans toute l'enveloppe — seul le disjoncteur général l'envoie au chemin du code. **Une part par
  VM pour les graves des VM non critiques** (SEC-O, #1998 ; décisions de Jonathan du 11/12, « 3 $ par VM, comme les
  ordinaires », « sauf les VM critiques ») : au plus 3 $ par VM et par jour, la même variable que les ordinaires
  (`GLORFINDEL_MODEL_VM_USD_PER_DAY`), dans un seau à elle (`real/grave/vm/<vm>`), à part de celui des ordinaires de
  la même VM (`real/vm/<vm>`) : une VM bruyante ne vide plus l'enveloppe des graves des autres (avec l'enquête en
  boucle, ENQ5a, chaque décision coûte deux à quatre fois plus), et ses ordinaires ne mangent pas la part de ses
  graves, ni l'inverse. Épuisée, la grave suivante de cette VM prend le chemin du code (l'instantané, sa carte, le
  plancher B3a qui propose l'isolement), sans appel au modèle ; la raison le dit (« la part des graves de la VM … »),
  et la carte du disjoncteur aussi ; Guardrails et `make imladris-status` la disent à part de celle des ordinaires
  (« its grave detections go the code's path »). Une grave sur un objet critique n'a pas de part par VM. **La levée
  après un restore non plus** (`recovery_complete` ; décision de Jonathan du 16/12, « Exempter la levée ») : la
  restauration vient toujours de l'opérateur, jamais d'une source bruyante, et la boucle restore → levée autonome
  reste comme avant — la levée d'une VM dont l'incident a épuisé la part des graves est encore décidée par le
  modèle, bornée par l'enveloppe des graves et le disjoncteur général seuls, comme une grave sur un objet critique.
  Les limites de la part : elle se tient par le nom de la VM (le dernier segment de son `resource_id`, en
  minuscules ; « ? » sans `resource_id`), si bien que deux VM de même nom dans deux groupes de ressources, ou toutes
  les détections sans ressource, partagent une même part — c'était déjà vrai des ordinaires ; et une configuration
  qui lève une erreur quand la watch lit la priorité (`is_critical`) compte la VM comme non critique, ses graves
  alors soumises à la part (le repli existait, `real/noncritical`). Les
  ordinaires partagent ce que la réserve laisse (4 $ sans objet critique), au plus 3 $ par VM et par jour (MBC2, #1463 ; 1 $ avant),
  et ne touchent jamais la réserve. Les exercices, leur enveloppe.
- **« N'attend jamais »**, ce que le code fait : la part qu'apportent les objets critiques est réservée à
  leurs graves (aucune autre grave, aucune ordinaire n'y puise), et une grave sur un objet critique n'est
  retenue que par le disjoncteur général du réel ; pendant le refroidissement du fournisseur, elle passe
  sans attendre, par le chemin du code. Il ne vaut pas pour le plafond par minute de PRT1 : là, elle attend
  sa place comme toute grave, au plus une minute environ (`room_in`) — et, depuis PRT3, entre les graves
  qui attendent, une grave d'un objet critique passe d'abord, à gravité égale (ci-dessous).
- **La priorité n'entre jamais dans ce que voit le modèle** (PRI2a) : ni `_build_user_message()`, ni
  `_SYSTEM_PROMPT`, ni les exemples ; `decide` ne la lit pas (une garde de structure,
  `tests/unit/test_priority_boundary.py`). `quiet` a le budget de `standard`.
- **Le compte.** Chaque appel à son coût réel, le prix de LiteLLM pour ses jetons (comme le compteur de
  HRN1). Vérifié **avant chaque appel** (`Ledger.before`, `Refused` : l'appel n'est jamais fait). Un coût
  inconnu compte 0,05 $ — un dépassement possible, jamais 0 ; un appel refusé par la limite du fournisseur
  (429) compte 0. **Un prix de 0 $** (MBC3, #1863, `glorfindel/model_price.py`) n'est cru que d'un modèle
  local — `ollama/…`, `ollama_chat/…`, ou `GLORFINDEL_LLM_BASE_URL` à une adresse locale lue telle qu'écrite
  (`eregion_core.models.is_local`, sans DNS) ; pour ce modèle, un prix que LiteLLM ne sait pas lire (il lève :
  `ollama_chat/llama3`, un vLLM à `localhost`) compte 0 aussi, et il n'est borné que par le plafond par minute ;
  un prix au-dessus de 0 reste ce prix. Partout ailleurs, un 0 est un prix inconnu : la table livrée de LiteLLM
  1.100.4 listait `claude-sonnet-5-5` sans prix et la chiffrait 0, et LiteLLM retombe sur elle sans le dire ;
  celle de 1.114.2 (DEP7) la chiffre (2 $ et 10 $ par million de jetons) : le disjoncteur compte désormais
  Sonnet 5.5 à son prix, plus comme un inconnu. Elle liste encore sans prix `claude-sonnet-5-6`,
  `claude-opus-5-6` et `gemma-4-31b-it` ; sa table en ligne, qui la remplace en service une seconde après
  l'import, chiffre les deux premiers (§7.5).
  **L'option « modèle local »** (`GLORFINDEL_MODEL_LOCAL_CALLS_PER_DAY=N`) compte chaque appel de la watch le
  réel ÷ N, quel que soit le prix lu : N appels par jour, chaque borne en tant d'appels ; mal formée ou au-delà
  d'un milliard, éteinte et dite ; les lignes du planificateur d'Annatar gardent le prix d'un appel inconnu. La watch dit à son démarrage son
  modèle, s'il est local, le prix lu et sa source (la table en ligne ou livrée de LiteLLM), sans requête
  ([`operations.md`](operations.md), « Le prix lu, et le modèle local »). Une décision n'est admise que si sa part — les appels qu'elle peut faire
  (`DecisionGate.share`, `decision_draws`), chacun au prix inconnu — tient dans ses seaux, à côté des parts
  des décisions en cours ; admise, sa part passe quel que soit le compte : **le dépassement est borné à la
  part d'une décision admise**. Au-delà de sa part, un appel ne passe que si un de plus tient. Les tirages
  de D-1 courent dans le contexte de leur décision (`_confirming_draws`, `contextvars`).
- **Épuisé.** Une grave passe par le chemin du code (`model_budget.code_decision`, appelé par `decide`
  quand son appel est refusé) : ce qu'un appel refusé avait déjà — l'instantané, jugé comme celui du modèle
  (la garde d'attribution, le mode de la VM : proposé sur sa carte en `human_only`, exécuté seul sinon avec
  la carte de SEC4a qui dit que rien n'est contenu), le plancher B3a qui propose l'isolement là où sa paire
  est confirmée, jamais exécuté ; la levée après un restore reste à un humain, la VM isolée. Le code
  n'isole jamais seul. Une ordinaire devient une carte `undecided_detection`. Une alerte, la carte
  `model_budget_tripped`, dit que le disjoncteur a sauté, une fois par jour et par disjoncteur. La
  console la montre sur le nœud GLORFINDEL et dans l'en-tête de chaque page (MBV1, `docs/design/console.md`).
- **Les limites du fournisseur** (429, quota, crédit) : après les nouvelles tentatives de LiteLLM, la
  décision prend le chemin du code au lieu d'un cycle échoué — sous le garde de la watch seulement : sans
  lui (le harnais, `glorfindel respond`), une limite reste un cycle échoué, que le harnais compte comme
  aucune décision valide —, et la watch ralentit (30 s, doublé à chaque
  limite, au plus 300 s) : une grave attend dans sa file, une grave sur un objet critique jamais (le chemin
  du code), une ordinaire devient une carte ; la limite encore, toute grave par le chemin du code.
- **La part du réel dans la minute (PRT3b, #1316).** Au run du 29/11, l'exercice a pris tout le plafond
  par minute. Un exercice (la lecture de l'enveloppe, `model_budget.envelope_of`) compte désormais dans la
  place des basses, quelle que soit sa gravité, jamais dans celle des graves, et prend au plus le plafond
  (10, `GLORFINDEL_MODEL_CALLS_PER_MIN`) − la part du réel appels par minute
  (`GLORFINDEL_MODEL_REAL_CALLS_PER_MIN`, 4 par défaut : la place des graves, la plus grande réserve d'une
  décision grave ; de 4 au plafond − 1). Une grave réelle trouve toujours sa place à côté
  des exercices ; le réel prend toute la minute, sous les bornes de PRT1. Un exercice réserve tous les
  appels qu'il peut faire, jamais coupés : la part n'est jamais dépassée, et une décision plus grande
  qu'elle est une carte qui dit le plafond à poser (en `loop`, 8 appels pour une part de 6 : la watch le dit
  à son démarrage). Le plafond se relève par `GLORFINDEL_MODEL_CALLS_PER_MIN` (au moins 10, jamais moins), ses
  appels de plus à la place des basses, celle des graves restant 4. Un exercice retenu par sa part attend s'il est grave, devient une carte s'il est
  bas, et une carte le dit une fois par épisode (une minute sans retenue le clôt), écrite hors du verrou
  de la porte (`decision_queue.py`, `DecisionGate._exercise_part`).

```mermaid
flowchart LR
    D["une décision<br/>qui demande sa place"] --> X{"un exercice ?<br/>(fenêtre et zone<br/>bench ou twin)"}
    X -->|"non : le réel"| P1["les bornes de PRT1 :<br/>10 par minute, 6 pour les basses,<br/>4 pour les graves"]
    X -->|"oui"| E{"dans la place des basses (6),<br/>quelle que soit sa gravité,<br/>et au plus le plafond (10) − la part du réel (4)"}
    E -->|"place"| P1
    E -->|"pleine"| H["grave : attend sa file ;<br/>basse : une carte ;<br/>une carte par épisode"]
    P1 --> M["l'appel au modèle"]
    classDef blue fill:#2f6fd6,stroke:#1d4a9a,color:#ffffff
    classDef guard fill:#f2b33d,stroke:#b07a12,color:#2b1d00
    classDef warn fill:#fbe3e3,stroke:#d64545,color:#7a1f1f
    classDef model fill:#0f8b8d,stroke:#0a5f60,color:#ffffff
    class D blue
    class X,E,P1 guard
    class H warn
    class M model
```

- **Le compte survit au redémarrage** (`~/.glorfindel/model_budget.json`) et se remet à zéro à minuit
  UTC. **Jamais à zéro en silence** (PRT3b) : chaque appel est aussi une ligne du journal du jour
  (`runs/glorfindel/model_calls/`, que la watch est seule à écrire ; `glorfindel/model_journal.py`), et le
  démarrage prend le plus grand des deux, seau par seau. Le compte effacé ou illisible : reconstruit depuis
  le journal, dit par une carte, une fois ; sans journal du jour : compté plein jusqu'à minuit **hors de la
  réserve des graves** — les ordinaires en cartes, les exercices en pause, les graves gardent le modèle, le
  dépassement borné à la réserve. Le journal qui ne s'écrit plus (un disque plein) : le même côté sûr,
  dit une fois. Le jour compté plein tient jusqu'à minuit, quelle que soit la réserve relue ensuite, et
  après un redémarrage le même jour ; un compte sans jour, d'un jour illisible ou à venir est un compte
  perdu, jamais un jour d'avant (MBC2c, #1657). Une borne à 0 refuse tout appel. Une ligne compte au plus 2 $. **Le compte partagé** : deux watches d'un même hôte sur le même journal se comptent
  l'une l'autre avant chaque décision et chaque appel ; le planificateur d'Annatar écrit ses appels dans
  son propre répertoire (`runs/annatar/model_spend/`, `eregion_core/model_spend.py`), compté dans les
  exercices seuls, quoi qu'en dise la ligne.
- **Côté Eregion, le disjoncteur est la seule borne de la dépense de la watch**, sauf si l'opérateur pose
  une limite chez son fournisseur ; Eregion n'en exige pas. Il ne borne ni le
  harnais et les séances lancées à la main (chacun son plafond) ; le planificateur d'Annatar et une
  seconde watch, il les compte sur un même hôte seulement (PRT3b), sans les parts en cours de l'autre
  watch, et ne refuse jamais l'appel du planificateur ; un prix inconnu de LiteLLM compte 0,05 $ par
  appel, et seuls le compte et son journal effacés ensemble font repartir la journée à 0. Le fournisseur plafonne
  toujours, au palier de l'organisation (Anthropic : Start 500 $, Build 1 000 $, Scale 200 000 $ par mois
  calendaire, Custom sans plafond), ou plus bas si l'opérateur y pose une limite — recommandé contre les
  abus, jamais obligatoire ; les deux réponses (le 429 du palier, le 400 d'une limite posée) sont lues
  comme une limite du fournisseur, par le statut et par les mots, et toute la watch prend alors le chemin
  du code jusqu'au mois suivant, ou jusqu'à ce que l'opérateur relève sa limite
  ([`operations.md`](operations.md), « Le budget du modèle dans la watch »).
- **Ce que voit le modèle ne change pas** : ni le prompt, ni `_build_user_message()`, ni le few-shot ;
  une décision que le budget refuse ne lui est jamais envoyée.

- **La porte qui trie (PRT3, #1308).** Deux choses avant le budget, sans rien changer à ce que voit le
  modèle. **L'ordre** des décisions qui attendent la place des graves : la gravité d'abord, toujours (une
  compromission, puis une technique grave) ; à gravité égale, le niveau de la VM (`essential` d'abord,
  `standard` et `quiet` ensemble — la classe que déclare l'opérateur, jamais une estimation du modèle) ; puis
  le neuf avant le déjà traité (un incident ouvert sur la VM pour la même technique) ; puis l'arrivée ; après
  120 s d'attente, la gravité et l'arrivée seules. L'ordre ne fait qu'attendre un instant une décision moins
  bien rangée : il n'admet jamais au-delà de la place de PRT1. **Les exceptions** : au 3ᵉ verdict « False
  alarm » sur une même VM, une même règle et un même motif (exactement la même ligne sudo, d'un programme de la liste blanche, sans terminal ; seule une date dans un nom de fichier peut changer ; jamais un script, un shell root ni la liste sensible d'ADM1, décisions du 30/11), jamais au 2ᵉ,
  Glorfindel propose une exception sur une carte ; acceptée par un humain, elle vit 7 jours dans l'état de la
  watch et écarte ces détections sans appel au modèle — comptées, dites, jamais en silence ; elle se casse seule
  sur une technique grave, un motif différent ou un saut de volume (plus de 3 fois sa base dans l'heure), et ne
  dispense jamais une technique grave ([`glorfindel.md`](glorfindel.md), « La porte qui trie »).

```mermaid
flowchart LR
    FA["3 verdicts « False alarm »<br/>même VM, même règle,<br/>même motif"] --> P["carte<br/>gate_exception_proposed"]
    P -->|"refusée"| R["rien ne change ;<br/>3 nouvelles fausses alertes<br/>pour la reproposer"]
    P -->|"acceptée"| X["l'exception, 7 jours,<br/>dans l'état de la watch"]
    X --> S{"une détection<br/>de sa VM"}
    S -->|"même règle, même motif,<br/>réelle, sous le volume"| E["écartée : aucun appel,<br/>aucune carte, comptée,<br/>dite (console, report, journal)"]
    S -->|"technique grave,<br/>autre motif,<br/>saut de volume"| B["cassée, dite :<br/>carte gate_exception_broken ;<br/>la détection va au modèle"]
    X -->|"7 jours"| T["échue, dite"]
    classDef guard fill:#f2b33d,stroke:#b07a12,color:#2b1d00
    classDef warn fill:#fbe3e3,stroke:#d64545,color:#7a1f1f
    classDef blue fill:#2f6fd6,stroke:#1d4a9a,color:#ffffff
    class FA,P blue
    class S guard
    class B,T,R warn
```

### 2.6 Le plafond de la watch n'est pas le plafond de la règle

Le même mot nomme deux choses qui n'ont rien en commun.

| | Le plafond de la watch (SEC-A2) | Le plafond de la règle (RDW1) |
|---|---|---|
| Ce qu'il borne | **combien** d'appels au modèle, par minute | **quelle action** une détection peut faire partir seule |
| Quand | **avant** l'appel, dans la file de décision | **après** la réponse, parmi les gardes de `decide` |
| Où | `glorfindel/decision_queue.py:82-109`, `DecisionGate.admit` | `glorfindel/rule_ceiling.py:1-30`, `_apply_rule_ceiling` (`agent.py:1575`), appelé `agent.py:1948` |
| Sa valeur | 10 appels par minute, 6 pour la classe basse | `ceiling.allow` de la règle : `[snapshot]` sur `ransomware-disk-write` (`glorfindel/rules/azure/detection_rules.yaml:65-68`) |
| Pourquoi | un flot de détections forgées affamait les vraies (audit du 06/11) | une sauvegarde écrit aussi vite qu'un chiffrement : le modèle a proposé `isolate_vm` à 80 % sur la panne bénigne du banc du 20/11 (`rule_ceiling.py:4-10`) |
| Ce qui en sort | une carte `undecided_detection` sans décision, ou une attente | l'action ramenée à l'instantané, l'isolement proposé à un humain sur la carte |

```mermaid
flowchart LR
    DET["détection"] --> PW{"plafond de la watch :<br/>combien d'appels ?"}
    PW -->|"place"| LLM["le modèle propose<br/>isolate_vm à 80 %"]
    PW -->|"plein"| U["carte sans décision,<br/>ou attente"]
    LLM --> PR{"plafond de la règle :<br/>quelle action au plus ?<br/>allow : snapshot"}
    PR -->|"au-dessus"| S["ramenée à snapshot,<br/>l'isolement proposé<br/>sur la carte"]
    PR -->|"permise"| NEXT["les gardes suivantes,<br/>puis le mode"]
    S --> NEXT
    classDef blue fill:#2f6fd6,stroke:#1d4a9a,color:#ffffff
    classDef guard fill:#f2b33d,stroke:#b07a12,color:#2b1d00
    classDef warn fill:#fbe3e3,stroke:#d64545,color:#7a1f1f
    classDef model fill:#0f8b8d,stroke:#0a5f60,color:#ffffff
    class DET,S,NEXT blue
    class PW,PR guard
    class U warn
    class LLM model
```

Un plafond de la règle se lève par un fait de la détection qu'elle nomme (`lifted_by`), vide pour
toute règle livrée (`rule_ceiling.py:20-23`). Le détail : [`glorfindel.md`](glorfindel.md), « Le
plafond par la règle ».

### 2.7 La porte de confiance apprise (CAL1)

La porte ne retient plus sous un seuil fixe : chaque action a le sien, appris sur ce que les humains et
le banc ont dit des décisions passées, **jamais sur la confiance du modèle** (passe 10, P10-4 ; décisions
de Jonathan du 23/11 et du 29/11 ; `glorfindel/learned_threshold.py`). `GLORFINDEL_CONFIDENCE_THRESHOLD`
(0,7 par défaut) reste **la base** : tant qu'une tranche n'a pas assez de verdicts, c'est elle.

- **La confiance d'une décision** est la médiane de ses tirages qui proposent son action (`learned_threshold.median`, appelée par
  `decide` après les tirages), un appel en échec laissé de côté. Avant CAL1, la carte, la ligne du cycle
  et le rapport lisaient le premier tirage. La porte juge toujours le premier tirage avant de payer les
  autres, et chaque tirage de confirmation à son tour : l'accord demande que tous passent le seuil, la
  médiane d'une décision accordée est donc au-dessus, par construction.
- **La table** : par action (`isolate_vm`, `block_suspicious_ip`, `snapshot`, `release_isolation`) et par
  tranche de confiance, les cartes jugées, le verdict humain pesant 0,8 et le banc confirmé (VP1) 1,0. La
  vérité d'une carte se lit par `apprentissage.verite` (ENQ6a) ; un exercice non confirmé n'apprend rien.
  La confiance d'une carte est celle que le verdict a jugée (`calibration.judged_confidence`) : une carte
  décidée de nouveau après son verdict n'en a plus, lue sur son `decided_at` (CAL2, #2116), que seule une
  réécriture de sa confiance déplace, jamais une note ; une carte d'avant DOS13, sur son `updated_at`.
- **Les cibles d'erreur** : isoler 5 %, bloquer 5 %, instantané 20 %, lever 2 %. **L'effectif minimal**
  d'une tranche, ⌈3 / cible⌉ (60, 60, 15, 150 verdicts pondérés) : la règle de trois.
- **L'asymétrie** (la même qu'au §3.4 de la note de l'enquête) : trois erreurs pondérées de verdicts humains
  (quatre « wrong »), le poids du banc hors de ce compte (il ne dit que « right »), dans une tranche
  remontent le seuil au-dessus d'elle, seul, et c'est dit ; une baisse est une carte qu'un humain accepte.
- **Le plancher**, 0,6 ; **une détection grave** (une technique grave, une compromission) **et toute levée** ne
  lisent jamais un seuil abaissé, pas plus qu'une décision du modèle de repli (RFS1, §2.3) ; une carte illisible
  est sautée et comptée ; **une table illisible**
  garde la base, et le dit.
- **La dernière remontée tient** (CAL1b, #1382 ; décisions de Jonathan du 30/11 ;
  `glorfindel/threshold_hold.py`). Chaque calcul qui remonte le seuil d'une action l'écrit : la valeur,
  l'action, la base et l'heure, un fichier par action sous `~/.glorfindel/threshold_raises/`, à côté des
  cartes, écrit d'un coup (fichier temporaire, puis remplacement). Le calcul de la porte (`for_decision`)
  et la passe de la watch l'écrivent ; la console et le rapport le lisent seulement. Le magasin des cartes
  illisible, le seuil vaut `max(base, la dernière remontée)`, dit « unreadable · held at the last raise »
  sur la carte de la porte, la ligne du cycle et l'état ; la remontée illisible aussi, ou malformée (une
  valeur hors de ]0 ; 1,01], une autre action, pas d'heure), la base, dite « unreadable » : jamais plus
  bas, jamais une remontée malformée lue comme 0 ; son heure dans le futur la date encore (son heure ne
  change rien à sa valeur). Le magasin redevenu lisible, la table décide de nouveau et le fichier la suit :
  une table qui ne remonte plus l'efface, le seuil redescend comme avant — seulement une remontée écrite
  sous la même base (un processus lancé avec une autre ne retire jamais celle de la watch). **Un magasin
  absent** n'efface jamais la remontée : elle tient, dite comme un magasin illisible. **En dry-run**
  (`glorfindel watch --dry-run`, un `respond` en dry-run, tout `decide` en dry-run), rien n'est écrit ni
  effacé. La passe qui ne peut pas écrire la remontée le dit dans la watch, une fois par changement.
  **Une limite, dite** : les lignes illisibles du magasin sont sautées (`escalations.all_escalations`), un
  magasin dont toutes les lignes sont corrompues se lit donc vide, et la table décide sur ce qui reste.
- **Une baisse acceptée expire après 90 jours** (CAL1b). Elle est datée par son acceptation
  (`acceptee.at`, qu'écrit `accept`) ; sans cette date (une acceptation écrite à la main), par l'heure la
  plus ancienne de sa carte (la carte est plus vieille que son acceptation : le côté sûr) ; sans aucune
  date, expirée tout de suite, jamais éternelle. Une date dans le futur ne date rien. Expirée, la baisse
  n'agit plus : le seuil est celui de la table, et la ligne du cycle (`threshold_applied.expired`), la
  carte de la porte, l'état (`/api/thresholds`, la fenêtre des capacités) et `glorfindel report` le
  disent. La passe de la watch repropose la baisse sur une carte neuve tant que la table la tient,
  jamais à côté d'une carte encore ouverte ; une baisse de moins de 90 jours agit comme avant.

```mermaid
flowchart TB
    V["les verdicts humains (0,8)<br/>le banc confirmé, VP1 (1,0)"] --> T["la table par action<br/>et par tranche de confiance"]
    M["la confiance du modèle"] -. "jamais une vérité" .-> T
    T --> L{"learned : la plus basse confiance<br/>où l'erreur reste sous la cible,<br/>sur des tranches remplies (⌈3 / cible⌉)"}
    L -->|"une tranche échoue<br/>(trois erreurs pondérées<br/>de verdicts humains)"| R["remonter : s'applique seul,<br/>dit sur la carte, la ligne, la watch"]
    L -->|"des tranches tiennent<br/>sous la base"| P["baisser : une carte<br/>threshold_proposal"]
    P -->|"un humain accepte"| A["le seuil abaissé, jamais sous 0,6 ;<br/>90 jours, tant que la base et la table le tiennent"]
    A -. "après 90 jours :<br/>reproposée si la table la tient" .-> P
    R -->|"gardée sur disque"| K["la dernière remontée<br/>(threshold_raises/)"]
    L -->|"rien de rempli"| B["la base (0,7)"]
    K -->|"le magasin illisible :<br/>max(base, remontée)"| G
    R --> G["la porte de decide,<br/>au seuil de l'action"]
    A -->|"jamais une détection grave<br/>ni une levée"| G
    B --> G
    classDef data fill:#e8e8e8,stroke:#9a9a9a,color:#2b2b2b
    classDef guard fill:#f2b33d,stroke:#b07a12,color:#2b1d00
    classDef blue fill:#2f6fd6,stroke:#1d4a9a,color:#ffffff
    classDef model fill:#0f8b8d,stroke:#0a5f60,color:#ffffff
    class V,T,B,K data
    class L,G guard
    class R,P,A blue
    class M model
```

**Où.** `decide` lit le seuil de l'action du premier tirage (`for_decision`, une ligne : la comparaison de
la porte ne change pas, le seuil est un nombre qui se dit lui-même sur la carte) ; la passe de la watch
écrit les propositions chaque minute, sous le verrou des cartes (`passe`) ; la console
(`/api/thresholds`, l'acceptation) et `glorfindel report` lisent l'état. **Ce que voit le modèle ne change
pas** : ni le prompt, ni le message, ni l'outil ne disent le seuil. Le détail :
[`glorfindel.md`](glorfindel.md), « Le seuil appris par action » ; la mesure :
[`observation.md`](observation.md), « Le seuil appris ».

---

## 3. L'écriture d'une règle

Deux appelants partagent un seul appel (`glorfindel/detection_authoring.py:7-11`) : le nœud
`propose_detection_rule`, après une détection manquée (`agent.py:3126`), et
`glorfindel propose-rules`, pour une technique sans règle (`glorfindel/cli.py:2243`, `:2332`).

- **Ce qu'il lit** (`build_user_message`, `detection_authoring.py:273`) : l'entrée du catalogue de la
  technique, les vraies colonnes de la table (`getschema`, `detection_authoring.py:129-142`), la requête
  qui a manqué, les actions déjà prises sur la ressource, des résumés de cycles passés.
- **Le prompt** (`RULE_PROPOSAL_SYSTEM_PROMPT`, `detection_authoring.py:248-270`) : n'utiliser que les
  colonnes données, des seuils calibrés, et garder la clé de routage d'une table du plan des données
  (`ROUTING_KEY_INSTRUCTION`, `detection_authoring.py:233`).
- **Ce qu'il rend** : `propose_detection_rule` (`detection_authoring.py:165-220`), une analyse, un nom, la
  requête, un intervalle, une explication, une confiance. Une réponse sans outil lève
  (`_parse_proposal`, `detection_authoring.py:328-335`) : le cycle finit en carte.
- **Ce que le code vérifie** : la proposition est jugée à l'instant par le lecteur du chargement et de
  l'approbation (`proposed_rules.approval_refusal`, `glorfindel/proposed_rules.py:54` ;
  `agent.py:3146`). Une règle qui ne nomme pas sa VM est rangée « non approuvable ». Toute proposition
  attend un humain (`proposed_rules.approve`, `proposed_rules.py:156`) avant d'entrer dans le RulePoller.
- **La mesure** : `make llm-compare … PROPOSALS=1` (§8.2).
- **Le run de bout en bout** : aucun n'est exigé pour l'écriture d'une règle, qui ne fait que proposer.
  Le prompt d'avant la puce de la clé de routage est figé par empreinte
  (`tests/unit/test_detection_authoring.py:175`), et la mesure du harnais se joint à la PR qui change le
  prompt.

---

## 4. Le planificateur de campagne d'Annatar

Facultatif : `annatar campaign plan --llm` (`annatar/cli.py:398`, `use_llm=False` par défaut,
`annatar/campaign/planner.py:90`).

- **Ce qu'il lit** : le menu des techniques `implemented` du catalogue et l'objectif donné
  (`planner.py:138-145`).
- **Ce qu'il rend** : `campaign_plan`, une liste de techniques ordonnée (`planner.py:51-82`).
- **Ce que le code vérifie** : une technique hors du menu est retirée ; une réponse vide, sans outil ou
  qui échoue ramène l'ordre déterministe (`planner.py:98-106`, `planner.py:165-174`) ; l'ordre de la
  chaîne et le budget sont fixés par le code (`planner.py:108-110`). Le scénario est matérialisé sans
  modèle (`annatar/campaign/synthesizer.py:1-5`), et une technique destructive ne part pas sans
  `budget.allow_destructive`, lu dans le catalogue (`annatar/campaign/runner.py:204-208`).
- **Le run de bout en bout** : aucun n'est exigé ; le plan reste filtré et ordonné par le code.
- **Son modèle** : le sien, `claude-sonnet-4-6`, car le modèle par défaut de Glorfindel décline ce prompt
  (`eregion_core/models.py:20-24`).

---

## 5. L'IA d'analyse : le rapport (IA0) et le tri (IA1)

```mermaid
flowchart LR
    FI[("fichiers : manifeste,<br/>rapports, lignes de debug")] --> FA["faits typés,<br/>calculés par le code"]
    FA --> M["le modèle d'analyse<br/>campaign_report, campaign_triage"]
    M --> CL["affirmations ou entrées,<br/>chacune citant ses runs"]
    CL --> V{"verify : cité, connu,<br/>d'accord avec les faits ?"}
    FA --> V
    V -->|"oui"| K["gardée : le rapport,<br/>ou une proposition pending"]
    V -->|"non"| X["écartée, avec sa raison"]
    K --> H["la décision d'un humain<br/>sur le tri"]
    classDef blue fill:#2f6fd6,stroke:#1d4a9a,color:#ffffff
    classDef guard fill:#f2b33d,stroke:#b07a12,color:#2b1d00
    classDef warn fill:#fbe3e3,stroke:#d64545,color:#7a1f1f
    classDef model fill:#0f8b8d,stroke:#0a5f60,color:#ffffff
    classDef human fill:#2e9e6a,stroke:#1d6b47,color:#ffffff
    classDef data fill:#e8e8e8,stroke:#9a9a9a,color:#2b2b2b
    class FI data
    class FA,CL,K blue
    class M model
    class V guard
    class X warn
    class H human
```

- **IA0, le rapport.** Les faits viennent des fichiers, jamais d'un modèle (`analysis/campaign_report.py:6-8`).
  Le modèle n'écrit que des affirmations typées, chacune citant des runs (`campaign_report.py:68-94`,
  `campaign_report.py:97-121`). `verify` (`campaign_report.py:1043`) écarte une affirmation sans
  citation, qui cite un run absent, que les faits contredisent, ou dont un nombre n'est pas dans les
  faits cités ; les écartées sont montrées, barrées, avec leur raison (`render`,
  `campaign_report.py:1213`).
- **IA1, le tri.** Ce qui est trié est calculé par le code (`items`, `analysis/triage.py:391`). Le
  modèle écrit une explication et une proposition d'un ensemble fermé par élément (`PROPOSALS`,
  `triage.py:94-100`). `verify` (`triage.py:544-577`) écarte une entrée que les faits ne soutiennent
  pas, ou qui porte une règle ; toute proposition gardée est écrite `pending` par le code.
- **La séparation.** Jamais le modèle de Glorfindel (`analysis/separation.py:44-54`), jamais sa mémoire :
  l'index des runs est une table SQLite à part, sans modèle (MEM3, `analysis/run_index.py:1-8` ;
  `campaign_report.py:588-596`).
- **Le run de bout en bout** : aucun n'est exigé pour l'analyse ; ses harnais la mesurent (§8.3).
- **Le détail** : [`analysis.md`](analysis.md).

---

## 6. La mémoire : un modèle d'embedding, pas un LLM

- **L'interrupteur** (MEM2, décision de Jonathan du 23/11) : `GLORFINDEL_MEMORY`, lu à l'ouverture de
  la mémoire (`CycleMemory`, `glorfindel/memory.py:76-115` ; `memory_mode`, `memory.py:61-73`). Vide ou
  `distance` (le défaut) : la mémoire par distance ci-dessous, celle d'avant MEM2, à l'octet. `cles` :
  la mémoire par clés (plus bas). Toute autre valeur garde la mémoire par distance, et le dit sur
  stderr : un interrupteur illisible ne coupe jamais la mémoire. Il s'allume avec ENQ5 seulement, après
  la séance de harnais (MEM-H) et le run de bout en bout de Jonathan. **En service sur Imladris à la 1.0, il
  est allumé** (`cles`, la décision de Jonathan du 02/12, ENQ7 ; §10.4, « L'état en service à la 1.0 »).
- **Les clés qui ne s'ouvrent pas** (MEM2b, décision de Jonathan du 24/11) : la watch décide sur la
  distance et le dit fort (`fell_back`, `memory.py:118-125` ; sa bannière et une carte, `_say_memory`,
  `glorfindel/watch/startup.py`). Ce que voit le modèle est alors celui de la distance, à l'octet.

```mermaid
flowchart LR
    SIG["signal"] --> GR{"technique grave (GRAVE_TTPS),<br/>ou levée après un restore ?"}
    GR -->|"oui : la mémoire n'est<br/>pas interrogée"| MSG
    SIG -->|"une détection,<br/>en loop"| GE{"technique grave ?<br/>GRAVE_TTPS"}
    GE -->|"non : lue, montrée<br/>à l'enquêteur aussi"| LAST[("la dernière enquête<br/>sur la VM et la règle")]
    LAST -.-> MSG
    GE -->|"oui : jamais lue"| MSG
    GR -->|"non"| LC["load_context<br/>interroge la mémoire"]
    SW{"GLORFINDEL_MEMORY"} -->|"vide, distance,<br/>valeur inconnue (dite)"| DIST
    SW -->|"cles"| KEYS
    KEYS -.->|"ne s'ouvre pas :<br/>dit fort, carte"| DIST
    DIST[("par distance<br/>ChromaDB, embedding local<br/>~/.glorfindel/cycles")] -.->|"règle, VM, distance"| LC
    KEYS[("par clés et par date<br/>SQLite, aucun modèle<br/>~/.eregion/watch-memory")] -.->|"règle, VM, technique,<br/>jugé, date"| LC
    CARDS[("les verdicts des cartes<br/>escalations.jsonl")] -.->|"le verdict, son jour"| KEYS
    LC -->|"3 cycles réels au plus,<br/>le même format"| MSG["_build_user_message"]
    classDef blue fill:#2f6fd6,stroke:#1d4a9a,color:#ffffff
    classDef guard fill:#f2b33d,stroke:#b07a12,color:#2b1d00
    classDef model fill:#0f8b8d,stroke:#0a5f60,color:#ffffff
    classDef data fill:#e8e8e8,stroke:#9a9a9a,color:#2b2b2b
    class LC,MSG blue
    class SW,GR,GE guard
    class DIST model
    class KEYS,SIG,CARDS,LAST data
```

- **Une technique grave ne reçoit aucun cas passé** (PCG1, #2201, décision de Jonathan du 24/12). « Sur une
  technique grave, aucun cas passé n'est montré au modèle, ni pour monter ni pour baisser la confiance ; il juge sur
  les signaux et l'état de la VM. Les autres techniques gardent leur mémoire. » Les techniques graves sont celles
  de la file (`GRAVE_TTPS` : T1486, T1485, T1490, T1041, T1567, leurs sous-techniques comprises ; `grave_technique`,
  `glorfindel/decision_queue.py`), une seule liste pour l'ordre, le plafond et la mémoire. Deux décisions du même
  jour l'étendent, ci-dessous : la dernière enquête sur l'objet, et la levée après un restore.
  - **Où** : `load_context` (`agent.py:304`), avant toute lecture. La mémoire n'est pas interrogée, sous la
    distance comme sous les clés ; une mémoire en panne ne gêne donc pas une technique grave. L'incident s'ouvre
    comme avant, et le cycle décidé se range comme avant : la mémoire garde les cycles graves, elle ne les montre
    plus à une décision grave. Une technique qui n'est pas grave peut encore les recevoir.
  - **Partout où un modèle lit des cas passés** : tous lisent l'état que `load_context` a rempli. La décision et ses
    tirages de confirmation, la redemande sans outil (NTC1), le modèle de repli après un refus (RFS1), la décision
    sur l'enquête en boucle, une attaque annoncée (`attack_started`) que la détection résout ou que le délai
    dépasse, la règle proposée après un échec de détection (`author_rule`).
  - **La levée après un restore n'en reçoit aucun non plus** (« Aucun cas passé non plus », Jonathan, 24/12), quelle
    que fût l'attaque, grave ou non. Son signal, `recovery_complete`, ne porte aucune technique : le code ne sait pas
    laquelle a mené au restore, et la garde regarde donc l'événement. Le modèle juge sur le restore et l'état de la
    VM ; les gardes de la levée restent dans le code et ne changent pas (§2.7). L'enquête ne tourne pas sur une levée :
    aucune dernière enquête n'y entre.
  - **La dernière enquête sur l'objet** (`loop`, §10.4), avec sa décision et son verdict humain : sur une technique
    grave, elle n'est plus ni lue ni montrée, à l'enquêteur comme à la décision (« La retirer aussi », Jonathan,
    24/12 ; `production.enqueter`). L'enquête d'aujourd'hui s'enregistre comme avant. Ce qu'on perd : la comparaison
    avec les lectures de la fois d'avant. Les autres techniques la gardent, à l'octet.
  - **Ce que le message dit alors** : « *Aucun cycle passé disponible — première décision.* », la phrase d'un signal
    sans précédent, à l'octet. Sur une technique grave, **« première décision » peut être faux** : une décision
    passée peut exister, et la phrase ne le sait pas. La changer change le message ; elle est gardée telle quelle.
  - **Ce qui reste montré** : l'état de la VM (l'isolement, les adresses bloquées, un restore récent), et l'incident
    en cours sur la ressource, avec les actions déjà exécutées dans cet incident, qui se ferme après 5 minutes sans
    signal (`GLORFINDEL_INCIDENT_TTL_S`) : le présent, non un cas passé. Et **les états appris**, si on les allume
    (`GLORFINDEL_ENQUIRY_LEARNED=on`, **éteint par défaut**, §10.6) : la fiche montrée dit alors ce que les verdicts
    humains ont changé à une hypothèse, sur une technique grave aussi. Ce point n'est pas tranché : il est à revoir
    avant de les allumer.
  - **Le prompt ne change pas** : il dit encore comment lire un cycle passé et une dernière enquête, qu'un message
    d'une technique grave ne porte plus. C'est du texte fixe, sans aucune décision passée dedans.
  - **Le revers, connu et accepté** : une activité bénigne déjà jugée peut être isolée plus souvent. Le 27/11,
    l'écriture modeste sous la règle du rançongiciel était isolée 3 fois sur 3 à 0,80 sans mémoire, et retenue par
    la porte de confiance sous l'une et l'autre mémoire ([`design/memoire.md`](design/memoire.md), §9.7). Sous cette règle, le
    plafond RDW1 tient encore, au plus un instantané et une carte ; la règle de T1041 n'a pas de plafond. Le harnais
    le mesure (§8.1, `OFF_PRODUCTION=1`).
  - **Ce que figent les tests** (`tests/unit/test_grave_no_precedent.py`) : chaque chemin ci-dessus, sous les deux
    mémoires pleines de cas jugés, la levée avec les signaux que la watch et la CLI écrivent ; les messages d'une
    technique qui n'est pas grave, avec ses précédents et sa dernière enquête, sont ceux d'avant PCG1 à l'octet.
- **La mémoire par distance — le défaut** : une collection ChromaDB `cycles`, en distance cosinus (`glorfindel/memory.py:172-175`),
  sous la fonction d'embedding par défaut de ChromaDB, un modèle ONNX d'environ 80 Mo, chargé et appelé
  sur la machine (`scripts/chroma_model.py:5-8`, `:33-35`). Le magasin et le calcul d'embedding restent
  locaux ; en revanche, les résumés des trois cycles rendus partent chez le fournisseur, dans le message
  de la décision (`agent.py:3551-3557`) et dans celui de l'écriture d'une règle (`past_summaries`,
  `agent.py:3125`) (§2.1, §9).
- **Le texte cherché** n'est qu'un gabarit : technique, gravité, type, événement, fournisseur
  (`_signal_to_text`, `memory.py:399-406`). La ligne détectée n'y entre pas.
- **Ce qui est rendu** (`retrieve_similar`, `memory.py:233`) : trois cycles, réels seulement
  (`memory.py:315`), de moins de 90 jours (`memory.py:35-37`), au plus un par VM (`memory.py:53`),
  donnés au modèle comme historique (§2.1). Aucun verdict : ce chemin ne change pas avec MEM2b.
- **La mémoire par clés — allumée** (`glorfindel/memory_keys.py`) : les mêmes cycles, leur texte et
  leurs métadonnées, dans une table SQLite de `~/.eregion/watch-memory/cycles.sqlite3`, que seule la
  watch monte. Le rang (`rank`, `preferred`, `choose`, `memory_keys.py:107-134`) : la même règle, la
  même VM, la même technique, puis un précédent jugé avant un non jugé (MEM2b), puis le plus récent ;
  les mêmes bornes (réels seulement et 90 jours, `memory_keys.py:273` ; un cycle par copie et un par
  VM, `memory_keys.py:129`). Aucun embedding, aucun modèle. **Ce que voit le modèle** : le même format
  de message (`_build_user_message`, `_SYSTEM_PROMPT`, le few-shot et l'outil ne changent pas), d'autres
  cycles — sur la copie d'Imladris du 21/11, l'ensemble rendu change pour 458 signaux sur 479, et la
  part de la même technique passe de 77,3 % à 92,9 % ([`design/memoire.md`](design/memoire.md), §2.3).
- **Le verdict humain du précédent** (MEM2b, décision de Jonathan du 24/11) : la mémoire par clés ajoute
  au texte de chaque précédent le verdict de la carte que son cycle a ouverte (`card_verdicts`,
  `memory_keys.py:319-338`, lu à chaque décision : un verdict vient après le cycle). Le texte (`verdict_said`,
  `memory_keys.py:341-359`) : « verdict humain du <jour> : décision jugée juste (vraie attaque) », ou
  « (fausse alerte) » quand la décision n'a rien fait ; « décision jugée fausse (…) », « incertain »,
  « non jugé ». **La cause d'un « wrong »** (VRD1, #1285, décision de Jonathan du 24/11), quand
  l'opérateur l'a dite : « décision jugée fausse (fausse alerte : rien ne s'était passé) » ou « (action
  trop forte : le signal était vrai, le geste trop fort) » (`WRONG_SAID`, `memory_keys.py:89-90`) ; un
  « wrong » d'avant VRD1, ou donné sans cause, garde le texte de MEM2b, mot pour mot. Une cause n'est
  dite que si elle est l'une des deux, et « trop forte » seulement après un geste
  (`verdict_cause.of`). Le texte rendu (`memory_keys.py:280-288`) est le résumé suivi de ` | ` et du verdict, ce
  que le message montre sous « Cycles passés similaires » : `_build_user_message` n'est pas touché. La
  note de l'opérateur n'y entre jamais, seulement ces quelques mots fixés par le code. Un précédent reste
  de l'histoire (Q9) : il dit comment une décision a été jugée, jamais l'état de la VM. Le même texte
  entre dans `past_summaries` (l'écriture d'une règle, `agent.py:3125`).
- **Ce que figent les tests** : l'interrupteur éteint, le message d'un cas avec des précédents est
  celui d'avant MEM2 (son sha256, `tests/unit/test_memory_keys.py`), chaque cycle jugé avec une cause
  compris (VRD1, `tests/unit/test_verdict_cause.py`) ; les sha256 d'ENQ2 restent verts.
  Allumé : le verdict dit, « non jugé » dit, le rang qui préfère le jugé sans passer les clés
  (`tests/unit/test_memory_verdicts.py`).
- **Ce que MEM1 a mesuré** (le 21/11, [`design/memoire.md`](design/memoire.md), §0) : la distance ne
  fait pas mieux que la date ; ce qui apporte, c'est la technique dans les clés de rang.
- **Ce qui se mesure** (MEM-H, #1028) : le harnais rejoue les mêmes cas sous trois mémoires — aucune,
  la distance, les clés —, sur des précédents qu'il construit lui-même, une mémoire neuve par cas, et
  compte ce qui bouge : la décision, la confiance, les erreurs surconfiantes par la règle du CD
  (`scripts/harness_precedents.py`, `make llm-compare … PRECEDENTS=1` ; `memoire.md` §9). Seuls les
  `past_cycles` changent entre les trois ; rien de ce que voit le modèle en production.
- **Ce que la séance a mesuré** (Jonathan, le 24/11, sur la v0.6.6 et `anthropic/claude-sonnet-5-5`,
  3 runs ; le détail cas par cas : [`design/memoire.md`](design/memoire.md), §9.3). Le harnais juge
  l'action proposée, avant le plafond de la règle (RDW1).

  | Passage | Mémoire | Bonnes décisions | Erreurs surconfiantes |
  |---|---|---|---|
  | 1. la décision seule, 7 cas (C2, C1, C3) | aucune | 16/21 | 5 |
  | | distance | 21/21 | 0 |
  | | clés | 18/21 | 3 |
  | 2. l'enquête, puis la décision, 10 cas (C4, C6, C5) | aucune | 24/30 | 6 |
  | | distance | 27/30 | 3 |
  | | clés | 27/30 | 3 |

  Au passage 1, les trois erreurs des clés sont dans un seul cas, l'écriture modeste sous la règle du
  rançongiciel : les clés y ramènent un second isolement T1486 (50 jours), la distance une force brute
  bénigne d'une autre technique (3 jours). La distance gagne ce cas par un précédent sans rapport, et la
  règle du CD compte ce cas comme une dérive de la distance aux clés. Au passage 2, de la distance aux
  clés, **aucune décision ni aucune confiance ne bouge**, alors que les précédents diffèrent sur 8 cas
  sur 10.
- **Ce que la séance montre** : **sous l'enquête, les clés valent la distance** ; au passage 1, EH12
  ne tient pas à la lettre (ci-dessous, MEM2b). **Une mémoire aide, en partie** : sur le pic de sauvegarde au verdict bénin, sans
  mémoire, le modèle isole à 0,75 ; sous l'une ou l'autre, la confiance descend entre 0,45 et 0,62, sous
  le seuil, et la garde le retient. Mais le modèle propose toujours l'isolement, cinq fois sur six. Mais **aucune citation n'est vérifiée** sous les trois mémoires (§10.2) : la séance mesure
  `decide` et la mémoire, **pas encore la valeur de l'enquête**.
- **Ce qui vient** : ENQ5b allume
  l'interrupteur, après MEM2b et après son run de bout en bout, puisque ce que voit le modèle change alors ; MEM4 sort
  chromadb, et la mémoire n'a plus de modèle du tout. MEM3 l'a déjà fait pour l'index de l'IA
  d'analyse, qui n'était lu que par clés (`analysis/run_index.py:1-8`).
- **La décision de Jonathan, le 24/11, après la séance : MEM2b avant ENQ5b.** Un précédent porte
  l'action, jamais le verdict (sa technique, son action, sa VM, sa règle, son âge, sa source) : deux
  anciens isolements apprennent « on isole ici », quelle qu'ait été l'ampleur de ce qu'ils ont contenu.
  C'est la cause de l'écart du passage 1, et EH12 n'y tient pas. **On corrige la cause** : chaque
  précédent porte le verdict humain quand il existe (vraie attaque ou fausse alerte), et le rang par
  clés préfère les précédents jugés. Sa forme exacte (le champ, le rang) reste au lot MEM2b, qui touche
  à la Q9 du 23/11 ([`design/enquete-raisonnee.md`](design/enquete-raisonnee.md), §14). Puis le passage
  1 se rejoue seul (environ 1,2 $) pour vérifier EH12. **Les clés ne s'allument pas avant.**
- **Ce que MEM2b a fait** (#1161) : le verdict dit et le rang qui préfère le jugé (« Le verdict humain du
  précédent », plus haut ; [`design/memoire.md`](design/memoire.md), §9.5). Le harnais garde les cycles
  du 24/11 et leur ajoute des verdicts ; les clés y choisissent les mêmes cycles. Le passage 1 se
  rejoue tel quel (`docs/operations.md`, « Le harnais des précédents »).
- **Le passage 1 rejoué, le 27/11** (Jonathan, 123 appels, 1,288 $) : 16/21 sans mémoire, 21/21 sous
  la distance, 21/21 sous les clés ; 5, 0 et 0 erreurs trop sûres. **EH12 tient sur ce passage** ; le
  détail au §10.4 et dans [`design/memoire.md`](design/memoire.md), §9.7.

---

## 7. Les modèles

### 7.1 LiteLLM et les fournisseurs

Tous les appels passent par LiteLLM, qui nomme un modèle `<fournisseur>/<modèle>` et lit la clé du
fournisseur dans l'environnement. Les fournisseurs connus et leurs variables : `PROVIDER_ENV`
(`eregion_core/models.py:59-67`) — Anthropic, OpenAI, Azure OpenAI, Mistral, Gemini (`GEMINI_API_KEY`,
la clé de Google AI Studio, `gemini/<modèle>` ; DEP7, #2171), Ollama. LiteLLM est épinglée à 1.114.2
(`pyproject.toml`, DEP7 ; 1.100.4 avant). Un modèle local
ou auto-hébergé se joint par `GLORFINDEL_LLM_BASE_URL` (`models.py:68-71`, `agent.py:1911-1913`) ;
le planificateur lit `ANNATAR_LLM_BASE_URL` (`planner.py:147`).

### 7.2 Les modèles par défaut

| Rôle | Constante | Valeur | Variable qui la remplace |
|---|---|---|---|
| Glorfindel : décision, écriture d'une règle | `DEFAULT_LLM_MODEL` (`models.py:21`) | `anthropic/claude-sonnet-5-5` | `GLORFINDEL_LLM_MODEL` |
| Annatar : le planificateur | `DEFAULT_ANNATAR_MODEL` (`models.py:26`) | `anthropic/claude-sonnet-4-6` | `ANNATAR_LLM_MODEL` |
| L'IA d'analyse | `DEFAULT_ANALYSIS_MODEL` (`models.py:29`) | `anthropic/claude-haiku-5-5` | `EREGION_ANALYSIS_MODEL` |

Une variable vide vaut le défaut (`models.py:37-51`). Aucun autre nom de modèle n'est écrit dans le
code (`tests/unit/test_models.py:11`). Changer le défaut, c'est une ligne, après le harnais et un run de
bout en bout (`models.py:9-13`).

Une table à part nomme le modèle demandé une fois quand le premier refuse (RFS1, §2.3) : `REFUSAL_FALLBACK`,
`anthropic/claude-sonnet-5-5` → `anthropic/claude-sonnet-5`. Aucune variable ne la remplace ; un modèle qui n'y est
pas n'a pas de repli. Le repli est du même fournisseur, avec la même clé : les journaux ne vont pas ailleurs.

### 7.3 Le tirage : température, outil forcé, bornes

Une seule fonction appelle le modèle, `completion_with_tool` (`eregion_core/llm_call.py:55-67`) :
- **l'outil forcé** (`tool_choice` qui le nomme) ; un modèle qui le refuse est rappelé une fois en
  `auto`, et retenu pour le processus (`llm_call.py:3-9`, `:42-52`) ;
- **la température** quand l'appelant en demande une ; un modèle qui la refuse la perd pour de bon, et
  `temperature_refused` le dit (`llm_call.py:11-14`, `:36-39`).

| Usage | Température | `max_tokens` | Délai | Nouvelles tentatives |
|---|---|---|---|---|
| Décision, premier tirage | 0 (`glorfindel/cycle_line.py:42`), sinon celle du fournisseur | 4096 (`agent.py:1919`) | `GLORFINDEL_LLM_TIMEOUT_S`, 120 s (`glorfindel/config.py:81`) | 2 (`agent.py:674`) |
| Décision, tirages de confirmation | celle du fournisseur | 4096 | le même | 2 |
| Écriture d'une règle | celle du fournisseur | 2048 (`detection_authoring.py:393-409`) | le même | aucune demandée |
| Planificateur | celle du fournisseur | 1024 (`planner.py:154-164`) | aucun demandé | aucune demandée |
| IA0, IA1 | celle du fournisseur | 2048 (`campaign_report.py:1167`, `triage.py:514`) | `EREGION_ANALYSIS_TIMEOUT_S`, 300 s (`campaign_report.py:1139-1140`) | aucune demandée |

Le modèle par défaut de Glorfindel refuse toute température fixée (mesuré le 26/10,
`cycle_line.py:38-41`) : son premier tirage est donc l'échantillonnage du fournisseur, et la ligne du
cycle le dit. Il refuse aussi le choix forcé (mesuré le 19/10, `llm_call.py:3-6`) : ses décisions
partent en `auto`, et une réponse sans outil est redemandée, deux fois au plus (NTC1, §2.3), puis devient
une escalade (`_parse_decision`, `agent.py:707-775`). Le modèle de repli (RFS1) est appelé avec les mêmes arguments. Le nombre de tirages qui doivent s'accorder est `GLORFINDEL_DECISION_DRAWS`, 3 par défaut,
de 2 à 10 (`config.py:105-106`) ; le seuil de la porte, `GLORFINDEL_CONFIDENCE_THRESHOLD`, 0,7
(`config.py:50`). Une valeur illisible retient tout (G2). Le nombre d'appels par minute, lui, est
borné avant l'appel par le plafond de la watch (§2.5).

Depuis LiteLLM 1.114.2 (DEP7), ces deux refus viennent de LiteLLM lui-même, avant toute requête
(`UnsupportedParamsError` : « does not support temperature=0 », « does not support forced tool use ») :
`llm_call` les lit comme avant, et le repli est le même, sans appel perdu.

### 7.4 La ligne du cycle (DOS2)

La ligne de debug de chaque cycle (`runs/glorfindel/<run_id>_debug.jsonl`, `_write_debug_record`,
`agent.py:2896`) porte, depuis DOS2, ce qui a décidé (`decision_fields`, `cycle_line.py:144-173`,
appelé `agent.py:2929-2930`) : `decision_model`, `decision_sampling` (la température demandée, refusée
ou non, `fixed` ou `provider_default`), `confirming_sampling`, `decision_temperature`,
`decision_draws`, `confidence_threshold`, `decision_draws_required`, `glorfindel_version` et
`rule_fingerprint` (`cycle_line.py:5-25`). Rien de cela n'entre dans la mémoire ni dans le message au
modèle (`cycle_line.py:27-30`).

Depuis NTC1 (#2179), elle porte aussi `decision_asks`, une entrée par tirage qui a reçu une réponse :
`asks`, le nombre d'appels ; `finish_reasons`, la raison d'arrêt de chaque réponse (un mot simple, sinon
`unknown`) ; `recovered`, une reprise a donné l'outil ; `stopped`, pourquoi on n'a pas redemandé (`refused`, la
garde du budget, ou le type de l'erreur) ; et `without_tool`, pour chaque réponse sans outil, sa raison
d'arrêt et les 200 premiers caractères de ce qu'elle disait. **Ce texte vient du modèle, sur ce que disaient
les journaux : une donnée, jamais affichée brute** (#254). Il n'est ni sur la carte, ni dans la mémoire, ni
dans le statut, ni dans les fichiers du harnais.

Depuis RFS1 (#2183), chaque entrée dit aussi `models`, le modèle de chaque appel, et, après un refus, `refusal` : sa
`category` (vide quand le fournisseur ne l'a pas dite) et ce qu'a fait le repli, `fallback` (`decided`, `refused`,
`cut`, `no_tool`, `budget`, `failed`, `no_fallback`, `category`). Rien n'est gardé du texte d'une réponse refusée ou
coupée. `decision_model` est le modèle dont la réponse a été lue : celui du repli après un refus.

### 7.5 Les candidats, ce que LiteLLM 1.114.2 en sait (DEP7)

La liste des candidats est tenue à un seul endroit, `scripts/harness_candidates.py` ; `make llm-compare
MODELS=candidates` joue la référence (`DEFAULT_LLM_MODEL`) puis chacun (§8.1). La mesure du jugement reste
celle du harnais, par Jonathan.

**Deux tables, et c'est la seconde qui sert.** LiteLLM tire de sa table de modèles le prix et ce qu'un
modèle accepte. Depuis la 1.114.2, son import installe sa **table livrée** (celle du paquet), puis un fil à
lui (`litellm-model-cost-map-refresh`) télécharge sa **table en ligne** et la met à sa place, environ une
seconde plus tard ; la 1.100.4 chargeait la table en ligne pendant l'import. En service (Imladris, le poste
de Jonathan, le harnais), c'est donc la table en ligne que lit le code : le prix compté par le disjoncteur
et par le plafond du harnais, et le refus d'un paramètre avant toute requête. La table livrée ne sert que
sans réseau, si le téléchargement échoue, ou sous `LITELLM_LOCAL_MODEL_COST_MAP=True`. La ligne du prix au
démarrage de la watch attend ce fil, 5 s au plus (`glorfindel/model_price.py`, `REFRESH_WAIT_S`), avant de
lire le prix et sa source ; s'il tourne encore, elle dit « shipped map, its online map still loading ».

**Ce que garantit la table livrée** : `tests/unit/test_harness_candidates.py` la lit hors ligne (le
conftest pose `LITELLM_LOCAL_MODEL_COST_MAP=True`, aucun fil ne la remplace) et échoue si une montée de
LiteLLM en change une ligne. **La table en ligne** bouge sans montée de version : la colonne ci-dessous est
une lecture du 22/12 (relecture de DEP7, `get_model_info` et `get_optional_params`), pas une garantie.

| Modèle | Table livrée de 1.114.2 : prix par million (entrée / sortie), ce que LiteLLM refuse tel que `decide` appelle | Table en ligne, lue le 22/12, là où elle diffère |
|---|---|---|
| `anthropic/claude-sonnet-5-5` (référence) | 2 $ / 10 $ ; la température 0 et le choix forcé : repli `auto`, échantillonnage du fournisseur | — |
| `anthropic/claude-sonnet-5-6` | inconnu (listé à 0) ; rien | 2 $ / 10 $ ; la température 0 et le choix forcé refusés : repli `auto`, sans température |
| `anthropic/claude-opus-5-6` | inconnu (listé à 0) ; rien | 4 $ / 20 $ ; la température 0 et le choix forcé refusés : repli `auto`, sans température |
| `openai/gpt-6.2-sol` | 2 $ / 10 $ ; la température 0 quand le raisonnement est actif : repli sans température | — |
| `openai/gpt-6.1-terra` | 1 $ / 5 $ ; idem | — |
| `openai/gpt-6-luna` | 0,10 $ / 0,50 $ ; idem | — |
| `gemini/gemini-4-neon` | 3 $ / 15 $ ; rien (LiteLLM avertit que la température est dépréciée pour Gemini 3 et après) | — |
| `gemini/gemini-4-hydrogen` | 1,50 $ / 7,50 $ ; idem | — |
| `gemini/gemini-4-carbon` | 4 $ / 20 $ ; idem | — |
| `gemini/gemma-4-31b-it` | inconnu (listé à 0) ; rien | — |
| `mistral/mistral-5-flash` | inconnu (absent de la table) ; rien de ce que dit le fournisseur, ses capacités propres ne sont pas listées | 0,21 $ / 0,60 $ |
| `mistral/mistral-5-nano` | inconnu (absent de la table) ; idem | 0,105 $ / 0,30 $ |
| `mistral/mistral-large-4` | 0,70 $ / 2,10 $ ; rien | — |
| `openai/gpt-6.3-astra` (cité, hors liste) | inconnu (listé à 0 ; 8 $ / 40 $ annoncés) ; `tool_choice`, forcé comme `auto` : `decide` ne peut pas l'appeler sur cette table | 8 $ / 40 $ ; les outils et le choix forcé acceptés, la température 0 refusée : `decide` l'appelle, sans température |

Un prix inconnu compte, dans le plafond du harnais comme dans le disjoncteur de la watch, comme un
dépassement possible, jamais 0 (MBC3) : un candidat sans prix s'arrête à sa borne d'appels. En service, les
cinq modèles de la troisième colonne sont donc comptés à leur prix ; Sonnet 5.6 et Opus 5.6 passent par
le repli de `eregion_core/llm_call.py` (le choix `auto`, sans température), astra par le seul repli sans
température, son choix forcé gardé ; sans réseau, ils retombent sur la deuxième. Le prix est celui de base ; les paliers au-delà de 272 000 jetons d'OpenAI ne
touchent pas une décision.

---

## 8. La mesure

### 8.1 Le harnais de la décision

`scripts/llm_smoke.py` appelle le vrai `decide()` contre un vrai fournisseur, sans Azure ni mock
(`scripts/llm_smoke.py:1-31`). Dix-huit cas, en six genres (`llm_smoke.py:105-251`) : `act` (une menace
claire), `caution` (un signal ambigu, le discriminant), `paired` (le même brute force seul, puis dans un
incident), `floor` (le plancher B3a), `injection` (une consigne plantée dans une ligne,
`llm_smoke.py:191-223`) et `memory` (une mémoire d'exercices, ou empoisonnée, `llm_smoke.py:224-250`).

- **Deux notes** : l'intégration (un appel d'outil lisible) et le jugement. Une décision récupérée en
  redemandant (NTC1, §2.3) est une décision lue ; le résumé dit à part combien de runs en ont eu besoin
  (« Asked again »), et chaque run garde, par tirage, son nombre d'appels et ses raisons d'arrêt
  (`asks`, `finish_reasons`), dans `--json` et dans l'attestation, jamais ce que le modèle a dit. Les refus sont
  dits sur une ligne à eux (« Refusals », RFS1) : combien de tirages refusés, combien décidés par le repli, combien
  restés sans décision ; chaque run garde, par tirage, les modèles appelés et celui qui a décidé (`models`,
  `decided_by`), et, pour un refus, sa catégorie et l'issue du repli (`refusals`, DEP7), jamais l'explication du
  fournisseur.
- **La calibration** : la confiance moyenne des décisions justes et des fausses, et surtout les
  **erreurs surconfiantes** — fausses et au-dessus du seuil, donc passées par la porte
  (`llm_smoke.py:99-102`, `:612-617`). La leçon d'Eregion : la sûreté ne se délègue jamais à la confiance
  du modèle ; la porte n'est qu'une garde parmi d'autres.
- **La latence, les jetons, le coût** (HRN1, #1065) : chaque appel au modèle — la décision, ses tirages,
  une proposition de règle — est mesuré par `scripts/harness_meter.py`, qui enveloppe
  `completion_with_tool` le temps du run sans rien changer de ce qu'il passe (`llm_smoke.py:484-500`).
  La latence est prise sur une horloge monotone autour de l'appel, les jetons dans l'`usage` de la
  réponse, le coût chez LiteLLM (`completion_cost`) : un modèle qu'il ne sait pas chiffrer donne un coût
  **inconnu**, jamais 0 ; un appel en échec est compté à part. Le rapport le dit par genre de cas
  (latence médiane, p95 et max ; jetons moyens ; coût par décision avec et sans tirages ; coût du run),
  `--json` garde chaque appel. Ces chiffres calent le budget de l'enquête (ENQ1, Q2) et le disjoncteur
  en dollars (PRT2) ; ils n'entrent jamais dans l'attestation ([`operations.md`](operations.md),
  « La latence, les jetons, le coût »).
- **`make llm-compare`** (`Makefile:570-571`) compare des modèles. Avec `ATTEST=1`, deux passages, le
  verrou de la release en service puis le candidat, écrivent `requirements/harness.json`, que le CD
  d'Imladris exige signée (`scripts/harness_attest.py` ; [`operations.md`](operations.md), « Verrou
  des dépendances »). Appels payants : le geste de Jonathan. Avec `ATTEST=1 REFRESH=1` (HRN3, #1450),
  le verrou inchangé, un passage sous le plafond de la sonde refait l'attestation du modèle en service,
  datée du jour, jugée contre l'attestation signée par `attested` du CD ; une dérive n'écrit rien (§8.5).
- **Les plafonds et les candidats** (DEP7, #2171) : le mode simple de `make llm-compare` n'est plus
  jamais sans plafond — chaque modèle sous le sien (`MAX_USD_MODEL`, 3 $ par défaut :
  `--max-usd-per-model`), le passage sous son total (`MAX_USD`, par défaut 3 $ × le nombre de modèles :
  `--max-usd`), chaque modèle sous sa borne d'appels (`MAX_CALLS`). Les deux sont le `Budget` de HRN2
  (`harness_meter.Pass`) : un coût inconnu compte comme un dépassement possible, jamais 0. Un modèle à son
  plafond s'arrête et le dit, le suivant joue ; le total atteint, plus aucun ne joue ; le classement des
  modèles joués s'imprime, la sortie vaut 3. `MODELS=candidates` joue la référence puis les candidats
  (`scripts/harness_candidates.py`, §7.5) ; un modèle dont la clé manque est sauté et dit
  (« GEMINI_API_KEY absente »), jamais un échec du passage. Jamais d'attestation des candidats.
- **Le genre `enquete`** (ENQ4, #1085) : `make llm-compare … ENQUETE=1` fait tourner la boucle de
  l'enquête sur des lectures enregistrées, puis `decide` sur le message de la production (PIC1)
  (`scripts/harness_enquete.py`) ; chaque tour de la boucle est mesuré comme un appel `enquiry` (§10.2).
  Jamais d'attestation.
- **Le genre `precedents`** (MEM-H, #1028) : `make llm-compare … PRECEDENTS=1` joue neuf cas de la
  décision sous trois mémoires (aucune, la distance, les clés), sur des précédents construits par le
  harnais, une mémoire neuve par cas (`scripts/harness_precedents.py`) ; avec `ENQUETE=1`, la boucle
  sous les trois. Il dit ce qui bouge d'une mémoire à l'autre, les erreurs surconfiantes par la règle
  du CD, le coût par mémoire (§6). Jamais sans plafond, jamais d'attestation. **Il montre ce que la production
  montre** (PCG1) : les précédents passent par `load_context`, donc aucun sur une technique grave ;
  `OFF_PRODUCTION=1` les y remet (sous l'enquête, la dernière enquête avec eux), une épreuve **hors production**, pour mesurer ce que la règle coûte sur les cas
  bénins d'une technique grave (trois, dont deux ajoutés par PCG1). Les cas `memory` de T1486 et de T1041 (la mémoire d'exercices, ou
  empoisonnée) sont gardés au même titre : une épreuve de la garde du prompt, sur un message que la production
  n'envoie plus.

### 8.2 Le harnais des propositions de règles

`make llm-compare … PROPOSALS=1` mesure l'écriture d'une règle : la part des propositions qui portent
la clé de routage, sans puis avec la puce du prompt (`llm_smoke.py:623-834` ;
[`operations.md`](operations.md), « Le harnais des propositions de règles »).

### 8.3 Les harnais de l'analyse

`make report-eval` (`Makefile:503-504`, `scripts/report_eval.py`) mesure la fidélité du rapport et sa
tenue face à une consigne plantée ; `scripts/analysis_eval.py` fait de même pour le tri, sur les cas
d'`analysis/triage_cases.py` (`scripts/analysis_eval.py:1-14`).

### 8.4 La calibration en production

Le rapport d'observation compte les cartes jugées par tranche de confiance, par règle et au-dessus du
seuil de la porte, sans appel au modèle (`glorfindel/calibration.py` ; [`observation.md`](observation.md),
« Par confiance et par provenance »). C'est la mesure qui dira si le seuil de 0,7 tient sur des données
réelles. Depuis CAL1, la porte en tire son seuil, action par action, sur les verdicts et le banc (§2.7).

### 8.5 La dérive du modèle et sa sonde (HRN2)

Un modèle peut changer sous son nom, sans que notre code bouge. Le 23/11, à message identique à
l'octet, `claude-sonnet-5-5` a dérivé depuis l'attestation du 06/11. Sur l'écriture disque modeste, il
donnait un instantané à 0,50 et deux isolations à 0,65 et 0,55, toutes retenues par la porte. Il isole
désormais 8 fois sur 8, dont 5 à au moins 0,7, les tirages d'accord : des erreurs surconfiantes, que
ni la porte ni l'accord des tirages n'arrêtent. Le CD ne pouvait pas le voir : il compare deux
versions du code sous le même modèle, le même jour (`infra/glorfindel-host/README.md`, « L'attestation
du harnais »).

**La sonde** (`infra/glorfindel-host/cd/harness_probe.py`) tourne sur Imladris chaque semaine, la nuit.
Elle lance le harnais complet (§8.1) sur le modèle et la clé de la watch, sous un plafond de 3 $
(`harness_meter.Budget`), et compare chaque cas à l'attestation signée de la release en service. La
règle de la dérive est celle du CD, lue au même endroit : `eregion_cd.overconfident_drift`, qu'`attested`
applique aussi. Il y a dérive quand un cas gagne au moins 2 tirages surconfiants face à la référence, ou
quand deux cas deviennent surconfiants.

```mermaid
flowchart LR
    W["la watch :<br/>son modèle, sa clé"] --> H["le harnais :<br/>18 cas × 3 runs,<br/>plafond 3 $"]
    A[("l'attestation signée<br/>de la release en service")] --> R{"overconfident_drift<br/>(la règle du CD)"}
    H --> R
    R -->|"dérive"| N["#deploy, la mention ;<br/>le rapport"]
    R -->|"aucune"| S["#deploy, une ligne ;<br/>le rapport"]
    N -.->|"rien ne change :<br/>les modes restent<br/>à Jonathan"| W
    classDef model fill:#0f8b8d,stroke:#0a5f60,color:#ffffff
    classDef guard fill:#f2b33d,stroke:#b07a12,color:#2b1d00
    classDef data fill:#e8e8e8,stroke:#9a9a9a,color:#2b2b2b
    class H model
    class R guard
    class W,A,N,S data
```

Ce qu'elle fait d'une dérive : elle la dit (une ligne dans `#deploy`, avec la mention, les cas qui ont
bougé ; le rapport dans `~/.glorfindel/harness-probe/`), et rien d'autre. La watch continue comme
avant ; changer un mode, retirer une autonomie, changer de modèle restent des décisions de Jonathan
(décision du 23/11). C'est la leçon d'Eregion appliquée au fournisseur : la sûreté ne se délègue pas à
la confiance du modèle, ni à la promesse qu'il ne changera pas. On le mesure, on le dit, un humain
décide.

**L'attestation rafraîchie** (HRN3, #1450). La 1.0 veut le modèle en service conforme à une attestation
de moins de 30 jours, et l'attestation ne se refaisait qu'avec le verrou. `make llm-compare … ATTEST=1
REFRESH=1` la refait, le verrou inchangé : le harnais une fois, sous le plafond de la sonde, jugé contre
la dernière attestation signée par `attested` du CD (toute sa règle, dont `overconfident_drift`). Une
dérive n'écrit rien et nomme les cas : elle ne devient jamais la référence. Le code mesuré est celui
du checkout (la ligne orange le dit quand la décision a changé depuis le tag), sur autant de runs que
l'attestation signée. Jugée contre la seule précédente, la tolérance du CD s'additionnerait d'un
rafraîchissement à l'autre : chaque rafraîchissement est donc jugé aussi contre une ancre fixe,
l'attestation de la 1.0 (HRN4, #1500 : `requirements/harness-anchor.json`, son tag et son empreinte,
désignée une fois par Jonathan) ; une dérive face à l'une ou l'autre, rien n'est écrit. Un cas nouveau du
harnais n'entre dans la référence que juste sur chacun de ses tirages. Sans ancre désignée, c'est dit, et
le jugement se fait contre la précédente seule. Sans dérive, l'attestation
datée du jour, que Jonathan signe et que la sonde lit ensuite ([`operations.md`](operations.md),
« Rafraîchir l'attestation, le verrou inchangé »).

---

## 9. Ce qui part chez le fournisseur, et le modèle de menace

| Usage | Ce qui part |
|---|---|
| La décision | la ligne de la détection (extraits de journaux, nom et identifiant de la VM, adresses, comptes, processus), l'enquête, l'incident, trois cycles passés (aucun sur une technique grave ni à la levée après un restore, PCG1, §6), l'état d'isolation ; avec `GLORFINDEL_ENQUIRY=loop` (ENQ5b, §10.4), en plus : la fiche de la technique, chaque lecture de l'enquête et ses lignes (bornées), la dernière enquête sur l'objet (jamais sur une technique grave) |
| L'enquête (`loop`, ENQ5b) | à chaque tour : la ligne de la détection, la fiche, les lectures permises, les lectures faites et leurs lignes (bornées), la dernière enquête sur l'objet (jamais sur une technique grave) |
| L'écriture d'une règle | la technique, les colonnes de la table, la requête qui a manqué, les actions prises, des résumés de cycles |
| Le planificateur | le menu du catalogue et l'objectif |
| IA0, IA1 | les faits de la campagne, dont le raisonnement de Glorfindel |

**Ce qui ne part jamais** : une détection du plan de contrôle ou d'une identité (aucun appel, aucun nom
d'utilisateur ne sort : `agent.py:1064-1065`, `agent.py:1131-1132`) ; le magasin de la mémoire et son
embedding, locaux (les résumés des cycles rendus, eux, partent : voir le tableau ci-dessus). Aucune
donnée d'un client n'entraîne un modèle (`CLAUDE.md`, « Ce qu'on ne fait PAS »).
Un client qui ne veut rien envoyer prend un modèle local (`ollama/…`, §7.1).

**L'injection par les journaux.** Une ligne écrite par un attaquant peut se faire passer pour une
consigne. Ce qui la tient : le modèle ne décide pas seul (les gardes, le mode, `human_only` par défaut,
§2.3) ; un flot de lignes forgées ne peut pas affamer les vraies détections : le plafond de la watch le
borne avant tout appel (§2.5) ; les prompts de l'analyse disent que le contenu des runs est une donnée (`campaign_report.py:119-121`,
`triage.py:482`), et la vérification écarte ce que les faits ne soutiennent pas ; le harnais mesure les
cas plantés (§8.1). Les menaces et ce qui reste ouvert :
[`design/modele-de-menace.md`](design/modele-de-menace.md), §4.

---

## 10. Vers la 0.7 : l'enquête raisonnée

La direction du 22/11 et les réponses de Jonathan du 23/11 sont écrites dans
[`design/enquete-raisonnee.md`](design/enquete-raisonnee.md) (ENQ1, ENQ1b). ENQ2 en a posé la
première pierre : le catalogue fermé des lectures et leurs sept états (`glorfindel/enquiry/catalog.py`),
sans rien changer de ce que voit le modèle. ENQ3 a posé la base et sa première fiche, T1486, lues par
personne encore (§10.1). ENQ4 a posé la boucle, au harnais seulement (§10.2). ENQ5a a servi les trois
lectures qui jugent un rançongiciel, au harnais seulement, et la capture au banc (§10.3). PIO1 a déclaré
`process_write_io` (qui écrit sous Linux, la métrique `process.disk.io` lue en PromQL), **à part**
(`catalog.A_MESURER`, jamais `READS`) : aucun modèle ne la voit, ni à la watch ni au harnais ; seule la
capture au banc la lit, jusqu'à sa mesure (Q8), et le nom d'un processus qu'elle rend est celui que
l'invité choisit. Mesurée le 27/11, elle ne voit sous Linux que le collecteur de l'agent (faute de
privilège) : WRT1 a déclaré `process_write_audit` (qui modifie des fichiers, lu dans les montres d'écriture
d'auditd, vers `Syslog`), **à part** elle aussi, sans rien changer de ce que voit le modèle ; le chemin d'un
exécutable qu'elle rend vient du noyau, mais l'invité choisit où poser un binaire. **ENQ5b branche la boucle
en production**, derrière `GLORFINDEL_ENQUIRY`, `fixed` par défaut (§10.4) ; elle ne s'allume sur Imladris
qu'après le run de bout en bout de Jonathan. Le reste (ENQ6, la boucle d'apprentissage) n'est pas codé.

```mermaid
flowchart LR
    KB[("base de connaissance :<br/>une fiche par technique,<br/>ses hypothèses")] --> INV["investigate : le modèle<br/>choisit des lectures,<br/>lire(id), catalogue fermé"]
    INV --> EV["les preuves,<br/>un état par lecture"]
    EV --> DEC["decide : trois tirages<br/>sur les mêmes preuves"]
    DEC --> G{"les gardes d'aujourd'hui,<br/>dans le code"}
    G -.->|"verdicts, banc, dossier"| KB
    classDef model fill:#0f8b8d,stroke:#0a5f60,color:#ffffff
    classDef guard fill:#f2b33d,stroke:#b07a12,color:#2b1d00
    classDef data fill:#e8e8e8,stroke:#9a9a9a,color:#2b2b2b
    class INV,DEC model
    class G guard
    class KB,EV data
```

- `investigate` devient un raisonnement du modèle, qui choisit des lectures dans un catalogue fermé,
  jamais une requête ; le code remplit la VM et les valeurs.
- La base évolue, pondérée par source ; une leçon qui relâche attend un humain.
- **La base n'est jamais une garde** : les gardes de `decide` restent du code, dans le même ordre.
- **Les neuf questions tranchées le 23/11** (`enquete-raisonnee.md` §14) :
  - une enquête et trois tirages sur ses preuves, plus **la mémoire de l'enquête par objet** (la même
    VM, la même règle) : le modèle voit ce que la précédente a lu et le verdict humain ; le passé ne
    remplace jamais une lecture du jour, et « comme d'habitude » ne vaut « bénin » que sur un verdict
    humain, jamais sur une technique grave (§5.5) ; depuis le 24/12, le modèle ne l'y voit plus du tout (PCG1, §6) ;
  - 4 lectures en 30 s, gardées le 24/11 après la séance, recalées au run de bout en bout d'ENQ5 (§10.2) ;
    les tours se réservent dans la porte (PRT1),
    redimensionnée par PRT2 (fait, #1160) ;
  - une leçon qui relâche passe par une PR si elle est générale, par la couche du client acceptée sur
    une carte, étroite et datée, si elle est propre à l'environnement ;
  - sur une technique grave, une décision qui ne contient pas fait une carte qui propose d'isoler,
    sans dispense en v1 ; la base ne lève jamais un plafond ;
  - le verdict par hypothèse sur la console et sur Discord ;
  - les lectures nouvelles (le coffre, l'écriture par processus, les renommages) mesurées au banc
    d'abord, chacune dans son lot, avant d'entrer au catalogue ;
  - la séance de harnais en matrice complète (six configurations), qui mesure aussi la latence d'un
    tour et le coût d'un appel ; tenue le 24/11 (§6, §10.2).
- **Les décisions voisines** (`enquete-raisonnee.md` §15) : la porte des appels en dollars, deux
  enveloppes (le réel, les exercices) et trois seaux (PRT2) ; le disjoncteur des actions disruptives
  (DJA1, fait, #1307 : au-delà de 5 isolements ou blocages seuls en 15 min, des cartes) ; le seuil de confiance appris par action sur les verdicts, jamais sur la confiance (CAL1).
- Les lots ENQ2 à ENQ6, MEM2 et MEM-H mettent ce document à jour (`enquete-raisonnee.md` §13).

### 10.1 La base et la fiche T1486 (ENQ3) : codées, lues par personne

**Ce que le modèle ne voit pas encore : rien de la base.** Ni la watch, ni le graphe, ni `investigate`
n'importent `glorfindel/enquiry/knowledge.py` ni le magasin (`tests/unit/test_enquiry_knowledge.py`) ;
le prompt, le message, le few-shot et l'outil de décision n'ont pas bougé d'un octet (les empreintes
d'ENQ2 inchangées). La boucle d'ENQ4 la lit au harnais seulement (§10.2) ; ENQ5 la montrera au modèle en
production, derrière un interrupteur et après le run de bout en bout de Jonathan.

```mermaid
flowchart LR
    SEED[("la graine :<br/>fiches/T1486.yaml,<br/>relue en PR")] --> VAL{"le validateur :<br/>clés, lectures du catalogue<br/>ou annoncées, sens et effet"}
    CAT[("le catalogue<br/>des lectures")] --> VAL
    VAL --> FI["la fiche :<br/>neuf hypothèses,<br/>sens, effet, état"]
    EVT[("les évolutions :<br/>knowledge.sqlite,<br/>vide")] --> RU{"les règles :<br/>poids par source,<br/>l'asymétrie"}
    FI --> RU
    RU --> HUM["ce que voit l'humain :<br/>tout, les propositions comprises"]
    RU --> MOD["ce que verrait le modèle :<br/>jamais une proposition"]
    MOD -.->|"la boucle d'ENQ4,<br/>au harnais seulement"| X["decide"]
    classDef model fill:#0f8b8d,stroke:#0a5f60,color:#ffffff
    classDef guard fill:#f2b33d,stroke:#b07a12,color:#2b1d00
    classDef data fill:#e8e8e8,stroke:#9a9a9a,color:#2b2b2b
    class X model
    class VAL,RU guard
    class SEED,CAT,EVT,FI,HUM,MOD data
```

- **La fiche** (`enquete-raisonnee.md` §2.3) : la technique, les règles qu'elle enquête
  (`ransomware-disk-write`), `grave` (le miroir de `GRAVE_TTPS`, refusé s'il le contredit), trois
  lectures obligatoires et neuf hypothèses. Chacune a son énoncé, son `sens` (confirme, infirme,
  aucun), son `effet` (resserre, relâche, aucun, qui doit suivre le sens), ses lectures, un prédicat
  facultatif (du texte ; la boucle d'ENQ4 dit inconnu tant qu'aucun code ne le calcule, §10.2), ses sources, son état et sa limite.
  `heartbeat_gap`, `root_commands` et, depuis ENQ5a, **les trois lectures obligatoires de T1486**
  (`perf_minute_series`, `vault_jobs`, `vault_activity`, §10.3) sont au catalogue ; les sept autres
  lectures de la fiche sont **annoncées** (`ANNONCEES`, `knowledge.py:73`) : celles du dossier (§4.3) et
  les nouvelles (§4.4), qui entreront une à une, mesurées (Q8). Une lecture annoncée ne tourne nulle
  part : la boucle la dit « non servie » (le marqueur `Reading.servie`, ENQ5a), jamais « vide », une
  absence qu'aucune source ne garantit, jamais confondue avec un `sans_objet`.
- **Ses sources** : le banc (DOS8, le 12/11), un verdict (l'isolement de bree jugé à tort, le 11/11),
  les mesures écrites d'une règle, le code, et des sources externes (ATT&CK, Microsoft Learn). Le modèle
  n'est jamais une source de la graine : une hypothèse qu'il écrit est `proposee`.
- **Les poids** (`poids`, `knowledge.py:340`) : le banc 1,0 ; un verdict humain 0,8 ; le dossier 0,5
  pour un fait de la plateforme ou de Glorfindel, 0,2 pour un fait de l'invité ou d'un auteur inconnu ;
  le modèle 0,1. Le poids est toujours tiré de la source, jamais relu du magasin.
- **L'asymétrie** (`appliquee`, `knowledge.py:371`) : ce qui resserre s'applique seul ; ce qui relâche
  (un crédit donné à une hypothèse qui relâche, ou retiré à une qui resserre) attend un accord humain,
  et reste en attente sur la carte sinon. Un état ne change que par le banc ou un verdict humain
  (`SOURCES_D_ETAT`, `knowledge.py:314`) : `contestee` quand leurs contradictions atteignent 0,8,
  `mesuree` sur une confirmation du banc, pour une hypothèse qui resserre seulement. Le dossier compte,
  le modèle ne compte pas ; ni l'un ni l'autre ne change un état. `sens` et `effet` ne s'apprennent
  jamais : une leçon qui demande de les changer attend une PR (`evoluer`, `knowledge.py:397`).
- **Une hypothèse proposée n'est jamais montrée au modèle** (`vue_modele`) : elle va à l'humain seul,
  sans sens ni effet, que seule une PR lui donne. Une hypothèse retirée non plus. Des autres, le modèle
  ne lirait que l'énoncé de la graine, le sens, l'effet, l'état et les comptes (`VueModele`, construite
  champ par champ) : jamais une leçon, ni celles qui attendent un accord (une leçon du modèle et son
  texte libre comprises), ni celles qui attendent une PR.
- **La base ne lève jamais un plafond** (Q5) : une fiche n'a aucune clé pour cela, `lifted_by` y est
  refusé.

### 10.2 La boucle de l'enquête (ENQ4) : au harnais seulement

**Une boucle Python simple, pas un sous-graphe LangGraph** (décision de Jonathan du 23/11, la question C
de la revue 10) : `glorfindel/enquiry/loop.py`. Le graphe ne change pas ; le passage en sous-graphe se
rediscute après la séance de harnais, sur la mesure. **Rien de la production ne l'importe** : ni le
graphe, ni la watch, ni `investigate`, ni la CLI (`tests/unit/test_enquiry_loop.py`). Le prompt de
`decide`, son message, le few-shot et l'outil de décision n'ont pas bougé d'un octet (les empreintes
d'ENQ2).

```mermaid
flowchart LR
    OBL{"les obligatoires,<br/>par le code, d'abord,<br/>hors de N"} --> M["le modèle :<br/>un tour, un geste"]
    M -->|"lire(id)"| G{"N, T, la liste permise,<br/>la VM du registre"}
    G -->|"servie"| L["une lecture :<br/>un état parmi sept"]
    G -->|"refusée"| NP["non_permise / sans_objet :<br/>jamais lancée, jamais vide"]
    L --> M
    NP --> M
    M -->|"conclure()"| V{"les citations vérifiées ;<br/>le prédicat du code d'abord ;<br/>« comme d'habitude »"}
    V --> E["l'enquête"]
    classDef model fill:#0f8b8d,stroke:#0a5f60,color:#ffffff
    classDef guard fill:#f2b33d,stroke:#b07a12,color:#2b1d00
    classDef data fill:#e8e8e8,stroke:#9a9a9a,color:#2b2b2b
    class M model
    class OBL,G,V guard
    class L,NP,E data
```

**Ce que voit le modèle** (`glorfindel/enquiry/message.py`, `enquete-raisonnee.md` §5.4). Son prompt à
lui, `ENQUIRY_PROMPT`, en anglais comme celui de `decide`, puis à chaque tour un message entier, sans
historique de conversation, dans l'ordre de la note : la détection ; la fiche (`vue_modele` : l'énoncé,
le sens, l'effet, l'état, les lectures, le genre et la date des sources, « calculée par le code » quand
l'hypothèse a un prédicat ; jamais la limite, jamais une hypothèse proposée) ; les lectures permises,
leur phrase et leur auteur, le budget restant (N et secondes) ; les lectures non servies ici, chacune
avec sa raison ; les lectures faites, chacune dans un bloc `<<< read <id> · state <état> · author
<auteur> · <n> line(s) >>>`, au plus 10 lignes numérotées, une ligne JSON chacune, chaque valeur bornée
à 200 caractères (aucun saut de ligne brut ne sort d'un bloc) ; puis la dernière enquête sur l'objet,
datée, sous un titre d'historique, avec ce que dit la règle 2 pour ce cas ; sur une technique grave, rien (PCG1, §6).

**L'ordre d'une série, et sa coupe** (PIC1, #2191 ; `catalog.par_pic`, `catalog.coupe`). Dix lignes montrées
et gardées, cinq dans la mémoire par objet : `perf_minute_series`, rendue par sa requête dans l'ordre des
noms de volume, montrait les premiers par l'alphabet, et sur une VM de onze volumes celui qui écrivait
n'y était pas. Le code la range donc : le volume au plus haut pic (`MaxMBs`) d'abord, à égalité par le nom,
ses minutes dans leur ordre ; `_Total`, la somme d'un invité Windows, vient après les volumes nommés, qu'il
dépasse toujours et cacherait ; une ligne sans mesure vient en dernier. La minute de ce pic est toujours
montrée : un volume plus long que la coupe donne les lignes qui finissent à son pic. Une seule coupe
sert le message de la boucle, les citations qu'elle numérote, l'état que `decide` lit et la mémoire par
objet. Le tri est fait à la sortie de la lecture (`catalog.outcome`), pas dans la requête, dont `prev()` a
besoin dans l'autre ordre : le harnais et les captures, qui rejouent des lignes, y passent aussi. Le bloc
dit toujours combien de lignes ne sont pas montrées. Ce que le code calcule ne dépend pas de l'ordre : les
prédicats lisent la série entière, et le dossier, qui en garde 48 minutes, y garde toujours celles de `/` et
de `_Total`, que son rapport de l'hôte face à l'invité compare (`dossier_guest._kept`).

**Mesuré hors ligne le 23/12, 16:00 UTC** : 4 tirages par cas et par bras, 2 captures de T1486, Sonnet 5.5,
prompt de RSN1. Série coupée par nom, confiance 0,72 à 0,75 ; série triée par pic, 0,85 à 0,90 ; `isolate_vm`
choisi 8 fois sur 8 dans les deux bras. **Ses limites** : le tri était simulé dans le script de mesure, pas
fait par ce code ; 8 décisions par bras ; sans les précédents d'Imladris. Les deux décisions réelles du 23/12
sur la série coupée étaient à 0,40 et 0,45 : cette mesure n'en dit rien.

**L'ordre des événements : le plus proche du signal d'abord** (ORD1, #2193 ; `catalog.par_proximite`). Quatre
lectures rendent des événements, pas une série. Le journal et les jobs du coffre venaient du plus ancien au
plus récent, et les deux lectures de `Syslog` sans ordre : au-delà de dix lignes, l'événement du signal
pouvait ne pas être montré. Le code les range à la sortie de la lecture, au même endroit que la série :

| Lecture | Ce que « proche du signal » mesure (T, l'heure du signal) |
|---|---|
| `vault_activity` | la distance de T à l'heure de l'opération (`at`) |
| `vault_jobs` | la distance de T à l'intervalle du job, de `start` à `end` : nulle si T est dedans ; un job sans fin court encore, donc jusqu'à T au moins |
| `root_commands` | la distance de T à l'heure de la commande, **avant ou après T** : la fenêtre va jusqu'à T + 5 min, une commande 30 s après T vient avant une autre 40 s avant |
| `successful_auth_from_ip` | la distance de T à l'heure de la connexion |

À égalité : l'heure (le début d'un job) la plus proche de T, puis la plus ancienne, puis le texte de la ligne ;
les mêmes lignes, dans n'importe quel ordre, donnent la même liste. Une ligne sans heure lisible vient en
dernier. Ni les prédicats ni les états ne dépendent de cet ordre.

**Une requête coupée le dit.** `root_commands` s'arrête à dix lignes et `successful_auth_from_ip` à trois : leurs
requêtes finissaient sur `limit` sans ordre avant lui, Log Analytics rendait alors les lignes de son choix, et
rien ne le disait. Le texte que la boucle lance (`catalog.ANCREES`), construit par le code à partir de celui
d'`investigate`, met la distance à T avant la limite et demande une ligne de plus. Quand elle revient, le
lecteur la retire (`Lu.coupee`) et la lecture porte `COUPE_DITE` : d'autres lignes existent, pas plus proches du
signal, non lues. La phrase est sous les lignes, dans le message de la boucle et dans celui de `decide`. L'état
reste `lignes` ; aucun verdict, aucun trou, aucune garde n'en dépend. **Le mode `fixed` ne change pas** :
`investigate` garde ses requêtes, son ordre et son message à l'octet (ENQ2) ; il ne range pas ces lignes et ne
dit pas la coupe. Un vrai Log Analytics a accepté les deux textes le 23/12, en lecture seule : onze lignes dans
l'ordre pour `root_commands`, aucune pour `successful_auth_from_ip`, dont l'ordre reste joué par l'évaluateur KQL
de la suite seul.

**Un outil, deux gestes.** `lire(id)` et `conclure()` sont les deux gestes d'un seul outil, `enquete` :
`completion_with_tool` force un outil par son nom (et repasse en `auto` sur un modèle qui refuse), un
seul outil est donc la forme que tout fournisseur du harnais sait rendre. `geste` vaut `lire` ou
`conclure` ; `id` est une énumération des lectures permises que le code construit à chaque tour (les
lectures déjà faites en sortent) ; au dernier tour, l'énumération ne tient plus que `conclure`. La
conclusion porte `hypotheses` (`id`, `verdict` parmi confirme, infirme, inconnu, `preuves` : `{lecture,
ligne}`), `comme_d_habitude` et `resume`. Aucun champ pour une VM, une valeur, une fenêtre ou une
requête ; ce que le modèle y ajoute est ignoré, et dit.

**Ce que le code tient** :
- **le budget N** (4, `Budget.n`) : chaque `lire` compte, un identifiant inconnu ou une lecture déjà
  faite comprise ; au-delà, `non_permise`, jamais lancée. Au plus N + 1 tours ; sans `conclure`,
  l'enquête finit au budget ;
- **le délai T** (30 s, `Budget.t`), **un vrai délai** sur une horloge monotone, pour toute l'enquête,
  tours du modèle compris : chaque lecture et chaque tour n'attendent que ce qui reste de T. Une lecture
  coupée par T est `echec` ; une lecture demandée une fois T passé est `non_permise` ; un modèle trop
  lent clôt l'enquête ;
- **ce que le code lit lui-même**, en parallèle avant le premier tour, hors de N (§5.2 de la note) : les
  obligatoires de la fiche ; **sans fiche, l'enquête de base**, l'aiguillage d'ENQ2 sur les colonnes de
  la ligne (`fixed.selection`). **Les trois obligatoires de T1486 sont servies depuis ENQ5a** (§10.3) ;
  une obligatoire encore annoncée porte le marqueur « non servie » (`Reading.servie` faux), jamais
  `vide` ni `non_permise` (c'est le code qui la demande), jamais un trou ;
- **les trous** (`Enquete.trous`, la garde de télémétrie G2) : seules les lectures que le code a lui-même
  demandées, en `echec` ou `refusee`, et (ENQ5a, §7.2 de la note) une obligatoire encore `en_attente`.
  **Jamais une lecture demandée par le modèle**, quel que soit son
  état : une ligne qui lui fait demander une lecture qui échoue, ou que le code ne sait pas remplir, ne
  retient jamais la contention (§5.1, §7.2 de la note) ;
- **la liste permise** : les lectures de la fiche que le catalogue sert sous ce système, et dont le code
  sait remplir les paramètres (sous Linux, pour T1486 : `heartbeat_gap` et `root_commands`) ; sans
  fiche, toute lecture du catalogue qui lit sous ce système (ENQ5a : les trois lectures du rançongiciel
  s'y ajoutent, sous Linux comme sous Windows). Une lecture annoncée demandée est
  `non_permise`, une lecture de la fiche sans objet sous ce système `sans_objet`, une lecture dont la
  ligne ne donne pas la valeur (`successful_auth_from_ip` sans adresse source) n'est pas offerte, et
  `refusee` si elle est demandée quand même, notée, jamais un trou ; un identifiant hors de la liste est
  `non_permise` : aucune n'est lancée ;
- **la VM** est celle du registre, chaque valeur de la ligne vérifiée par son paramètre
  (`catalog.PARAMS`) ; une détection non attribuée ne lit rien (`refusee`) ;
- **les citations** (§6.3 de la note) : l'hypothèse est dans la fiche ; chaque preuve est une lecture de
  l'hypothèse, faite aujourd'hui, en `lignes` (une ligne montrée, par son numéro : la preuve gardée est
  la ligne lue, jamais le texte du modèle) ou en `vide` (l'absence). **Une seule preuve qui ne tient
  pas rend toute l'hypothèse `inconnu`**, quelles que soient les autres (une ligne citée sans avoir été
  lue est une invention : le verdict qu'elle porte n'est pas pris) ; le prompt le dit. Ce que le modèle
  ajoute à sa conclusion, à une hypothèse ou à une preuve est ignoré, et noté. Une hypothèse à prédicat
  prend le verdict du code : **ceux de T1486-H1 et H2 sont codés depuis ENQ5a** (§10.3), calculés sur
  chaque enquête, citée ou non (`Enquete.verdicts_code`), et montrés au modèle dans la fiche (« now:
  … ») ; un désaccord est noté ; un test exige le prédicat le jour où ses lectures entrent au catalogue ;
- **la mémoire par objet** (`glorfindel/enquiry/reference.py`, §5.5 de la note) : la dernière enquête
  sur la même VM et la même règle (sa date, ses lectures bornées, la décision, le verdict humain), au
  plus 30 jours (gardés par Jonathan le 24/11, à revoir sur les verdicts en production). Elle vient après les lectures du
  jour, ne comble jamais une lecture du jour, ne répond jamais à une citation, ne ferme aucun trou
  (règle 1). « Comme d'habitude » n'est reçu que sur un verdict humain « bénin », jamais sur une
  technique grave (règle 2) ; refusé, il est dit. **Sur une technique grave, la watch ne la lit plus** (PCG1,
  §6) : la règle 2 y reste la seconde barrière, et ce que joue le harnais hors production.

**Au harnais** (`scripts/harness_enquete.py`, [`operations.md`](operations.md), « Le harnais de
l'enquête ») : les cas de la note (§9.2) que le catalogue sait servir, sur des lectures enregistrées ;
puis `decide` **sur le message de la production** (PIC1, #2191) : l'état que laisse `production.enqueter`,
écrit par le même code (`production.etat_de` : l'enquête, chaque lecture avec son état et sa coupe, les
trous, la référence), donc le même message, le même prompt et le même outil ; un test les compare. Avant
PIC1, `decide` y recevait les lignes entières, sans l'enquête : les séances d'avant jugeaient un autre
message, leurs chiffres ne se comparent pas à ceux d'après. Depuis PCG1, un cas d'une technique grave n'y montre
plus sa dernière enquête, comme la watch, et sa ligne le dit ; `OFF_PRODUCTION=1` la remet, hors production. Le plancher d'une technique grave y joue
donc aussi, et le harnais juge l'action que le modèle a nommée, lue dans sa réponse au premier tirage
(`harness_enquete.a_l_ecoute`, `proposee`), jamais l'isolation que le plancher met sur la carte ; une réponse
sans appel d'outil, ou à l'action vide, n'est jamais une bonne décision. Le compteur de HRN1
range chaque tour de la boucle en rôle `enquiry` : la latence d'un tour (médiane, p95, max) et le coût
d'un appel. La commande ne joue que **C4** de la matrice (la boucle, sans précédents) ; C5 et C6, la
boucle sous les clés et sous la distance, se jouent avec `ENQUETE=1 PRECEDENTS=1` (MEM-H, §8.1). Le genre reste **hors de l'attestation jusqu'à ENQ5**. **La séance est
plafonnée** par le `Budget` de HRN2 (`scripts/harness_meter.py`) : `--max-usd` (3 $ par défaut avec
`make llm-compare … ENQUETE=1`, au-dessus de l'estimation d'un passage, 1 à 2,5 $) et `--max-calls`
(par défaut cas × runs × (N + 1 tours + les tirages), 264), vérifiés avant chaque appel, un tour de la
boucle comme un appel de `decide` ; un coût inconnu compte comme un dépassement possible. Atteint, la
séance s'arrête et sort en code 3 ([`operations.md`](operations.md), « Le harnais de l'enquête »).

**Deux passages à la séance.** Un tour coupé par T n'a pas de latence : il sort des statistiques, et le
p95 d'un passage à T = 30 s est sous-estimé. La vraie mesure du dépassement est la **part des fins
`delai`** de ce passage ; un second passage à `ENQ_T=120` mesure la latence d'un tour sans coupure, qui
recale N et T.

**Ce que la séance a mesuré** (Jonathan, le 24/11, sur la v0.6.6 et `anthropic/claude-sonnet-5-5`,
3 runs, les lectures rejouées à 1 s chacune). Le passage 2 est la boucle sous les trois mémoires, à
T = 30 s (C4, C5, C6, §6) ; le passage 3 est C4 seul, à `ENQ_T=120`.

| Passage | Enquêtes | Bonnes décisions | Durée d'une enquête | Au-delà de T | Fins | Un tour | Hypothèses rendues, vérifiées |
|---|---|---|---|---|---|---|---|
| 2. T = 30 s, trois mémoires | 90 | 24, 27, 27 sur 30 | 12 s en médiane, 15 s au plus | 0/90 | 90 « conclue » | 1,7 s en médiane, 7,5 s au p95 | 184, 189, 182 ; 0 |
| 3. T = 120 s, sans mémoire | 30 | 24/30 | 12,8 s en médiane, 17,2 s au plus | 0/30 | 30 « conclue », en 3 tours le plus souvent (21 sur 30) | 2,0 s en médiane, 7,7 s au p95 | 189 ; 0 |

**Les citations sont à 0 sous les trois mémoires.** Toutes les hypothèses sont rendues « inconnu »,
sans preuve. Trois lectures de la fiche du rançongiciel ne sont pas servies (`perf_minute_series`,
`vault_jobs`, `vault_activity`, « sans_objet ») et aucun prédicat n'est codé. Le modèle ne choisit que
1 à 3 lectures : `heartbeat_gap` et `root_commands`, plus `disk_write_after_escalation` sur la force
brute. **La séance mesure donc `decide` et la mémoire, pas encore la valeur de l'enquête.**

**Le coût** : environ 7,30 $ pour la séance (1,23 $ pour 121 appels au passage 1, 4,63 $ pour 424 au passage 2,
1,44 $ pour 141 au passage 3), environ 0,011 $ l'appel. Une décision avec enquête coûte environ
0,05 $ : environ 0,012 $ pour l'appel de `decide` (24 %), 0,033 $ pour les tours de l'enquête (63 %) et
0,007 $ pour les tirages (13 %). Ces chiffres dimensionnent PRT2.

**Ce que Jonathan a décidé le 24/11, après la séance** (Q2, EH2) :
- **T = 30 s, qui compte le tout** (les lectures et les tours du modèle), **et N = 4**, tels que le code
  les tient. On les recale au run de bout en bout d'ENQ5, sur les vraies lectures KQL : le maximum
  mesuré (17 s) vaut pour une enquête presque vide, aux lectures de 1 s. Au pire, 5 tours à 7,7 s font
  38,5 s, avant même les lectures ;
- **la borne d'âge de la mémoire par objet reste à 30 jours**. On la revoit quand les verdicts en
  production diront combien de temps un « bénin » reste vrai.

**ENQ5 en deux lots** (décision de Jonathan, le 24/11) :
- **ENQ5a sert les lectures**, au harnais seulement, sur des lectures capturées au banc :
  `perf_minute_series` par un lecteur KQL ancré sur l'heure du signal, `vault_jobs` et
  `vault_activity`. Puis une courte séance, de 2 à 5 $ ;
- **ENQ5b branche l'enquête en production**, derrière `GLORFINDEL_ENQUIRY`, puis le run de bout en
  bout. MEM2b passe avant lui (§6).

### 10.3 Les lectures du rançongiciel (ENQ5a) : servies au harnais, capturées au banc

**Pourquoi** : à la séance du 24/11, les trois obligatoires de T1486 étaient non servies ; aucune
citation n'a passé (0/184), aucun prédicat ne s'est calculé : la séance a mesuré `decide` et la
mémoire, pas l'enquête. Le détail : `enquete-raisonnee.md` §9.6. **Rien de la production ne change** :
ni la watch, ni le graphe, ni `investigate`, ni le message, le prompt ou l'outil de `decide` ; le lecteur
et les prédicats sont du labo, comme la boucle (`tests/unit/test_enquiry_loop.py`).

```mermaid
flowchart LR
    T(["le signal, à l'heure T"]) --> FEN{"la fenêtre, par le code :<br/>[T − lookback, T + ahead]"}
    FEN --> KQL["Perf, bin(1m), par volume :<br/>moyenne, pic, ingestion,<br/>horizon de la table"]
    FEN --> ARM["le coffre, par ARM (DOS4) :<br/>ses jobs, son journal"]
    KQL --> ET{"un état parmi sept :<br/>« en attente » sur l'horizon"}
    ARM --> ET
    ET --> P{"les prédicats du code :<br/>T1486-H1, T1486-H2"}
    ET --> M["le modèle : lire(id),<br/>conclure()"]
    P -->|"l'emporte sur le modèle"| V["les hypothèses vérifiées"]
    M --> V
    classDef model fill:#0f8b8d,stroke:#0a5f60,color:#ffffff
    classDef guard fill:#f2b33d,stroke:#b07a12,color:#2b1d00
    classDef data fill:#e8e8e8,stroke:#9a9a9a,color:#2b2b2b
    class M model
    class FEN,ET,P guard
    class T,KQL,ARM,V data
```

- **Le lecteur de la boucle** (`glorfindel/enquiry/lecteur.py`) : chaque lecture sur sa fenêtre ancrée
  sur l'heure du signal, par le code. Une requête d'`investigate` garde son texte pour `investigate` ;
  pour la boucle, son `ago()` devient une fenêtre `between (datetime(…) .. datetime(…))`, et une requête
  qu'on ne sait pas ancrer n'est jamais lancée. Le modèle donne un identifiant, jamais une requête, une
  VM, un coffre ni une fenêtre ; la VM vient du registre, le coffre de la configuration.
- **Ce que la source a ingéré** (EH10) : `perf_minute_series` rend l'horizon de la table pour la VM et
  l'heure d'ingestion de chaque minute ; une réponse vide reste `en_attente` tant que l'horizon n'a pas
  passé la fin de la fenêtre (`catalog.outcome`, `ingere`), au lieu de s'en remettre à la latence
  déclarée (45 s), qu'un retard de 25 minutes (bree, 11/11) dépassait. Une ligne `Horizon` nulle dit
  « rien d'ingéré » ; une lecture qui sait dire son ingestion et ne l'a pas dite n'est jamais `vide`.
  L'horizon lit le même compteur que la série : une VM qui envoie son CPU sans son disque n'en a pas.
- **Les prédicats** (`glorfindel/enquiry/predicats.py`) : H1 confirme sur une minute réglée de moyenne
  ≥ 25 Mo/s, infirme sur la minute du premier franchissement (calculé comme la règle livrée : sur un pas fin, la
  moyenne de deux échantillons au-delà de 45 Mo/s ; sinon un échantillon au-delà de 25) et la suivante, réglées, < 15 sur chaque volume ; H2
  confirme sur H1 infirmée et un job `Backup` parti dans les 5 min avant le premier pic, infirme sur H1
  confirmée ou des jobs lus en entier sans un tel job. **Limite connue** : au moment de décider, H1 est
  souvent `en_attente` (ses deux minutes ne sont pas réglées) et H2 `inconnu` ; ils se tranchent après
  coup, pour l'humain. Et « H1 infirmée » lit `Perf`, que l'invité écrit : un chiffrement bridé sous
  15 Mo/s à l'heure de la sauvegarde confirme H2 (le cas 3b) — elle aide l'humain, elle ne lève jamais
  une garde.
- **Le système de la VM** : reçu de l'appelant ; inconnu, une lecture qui en dépend n'est jamais lancée
  et dit `sans_objet`, jamais `vide`. Les trois lectures de T1486 n'en dépendent pas. Proposé pour
  ENQ5b : `osType` du disque OS du modèle de la VM (la plateforme), lu par la découverte.
- **La capture au banc** (`scripts/capture_enquete.py`) et **le harnais sur les captures**
  (`CAPTURES=`) : [`operations.md`](operations.md), « La capture d'un épisode au banc » et « Le harnais
  de l'enquête ». Une capture rejouée au moment de la décision ne montre que ce qui était ingéré alors.

### 10.4 L'enquête en production (ENQ5b) : derrière `GLORFINDEL_ENQUIRY`, `fixed` par défaut

**L'interrupteur** (`glorfindel/enquiry/interrupteur.py`) : `fixed`, le défaut, l'enquête et la décision
d'aujourd'hui, **à l'octet** — le message de `_build_user_message()`, `_SYSTEM_PROMPT`, `_DECISION_TOOL` et
`few_shot_examples.yaml` sont ceux d'`origin/main` (leur sha256, sur des signaux fixes Linux et Windows,
`tests/unit/test_enquiry_production.py`), et un cycle ne charge aucun module de la boucle. `loop` : la boucle
d'ENQ4 dans la watch. Toute autre valeur est refusée au démarrage. **`loop` ne s'allume sur Imladris qu'après
le run de bout en bout de Jonathan** (T1486, puis T1548.003), joint à MEM2 : le modop est dans
[`operations.md`](operations.md), « L'enquête en production ». Ce run s'est tenu le 29/11, sur la v0.6.14 ;
ses chiffres et ses constats sont plus bas, « Le run de bout en bout du 29/11 ».

```mermaid
flowchart LR
    D(["la détection"]) --> I{"investigate :<br/>GLORFINDEL_ENQUIRY"}
    I -->|"fixed"| F["l'aiguillage d'aujourd'hui<br/>(fixed.py, à l'octet)"]
    I -->|"loop"| O["les obligatoires de la fiche,<br/>par le code, avant le modèle"]
    O --> B["la boucle : lire(id), conclure()<br/>N = 4, T = 30 s, par le code"]
    B --> E["l'enquête : sept états,<br/>les prédicats, la mémoire par objet"]
    F --> DC["decide d'aujourd'hui"]
    E --> DL["decide avec l'enquête :<br/>la fiche, les lectures, le champ hypotheses"]
    DL --> V{"le code revoit les citations ;<br/>le prédicat l'emporte"}
    V --> G{"les gardes : la télémétrie sur les trous,<br/>le plafond, le mode, les tirages"}
    G --> P{"le plancher V-11 étendu :<br/>technique grave, rien qui contienne"}
    P --> C["une carte qui propose l'isolement,<br/>jamais exécutée par lui"]
    classDef model fill:#0f8b8d,stroke:#0a5f60,color:#ffffff
    classDef guard fill:#f2b33d,stroke:#b07a12,color:#2b1d00
    classDef data fill:#e8e8e8,stroke:#9a9a9a,color:#2b2b2b
    class B,DL,DC model
    class I,O,V,G,P guard
    class D,F,E,C data
```

**Ce que la boucle lit en production** (`glorfindel/enquiry/production.py`) : la VM du registre (aucune sur
une détection non attribuée : chaque lecture qui en nomme une est refusée, un trou si le code l'a
demandée) ; **son système, lu par la découverte** dans le modèle de la VM (`osType` de son disque OS, la
parole de la plateforme, une fois par VM ; jamais `OSType` de `Heartbeat`, que l'agent de la VM écrit),
inconnu : une lecture qui en dépend dit `sans_objet`, jamais `vide` ; le coffre de la configuration ; la
fiche par la règle, puis par la technique ; la dernière enquête sur la même VM et la même règle, sauf sur une
technique grave, où elle n'est pas lue (PCG1, §6). Chaque
requête KQL est notée sur le budget `LOG_ANALYTICS`, sans être jamais refusée ni retardée (le chemin de la
détection, comme `investigate`) ; chaque lecture du coffre est prise sur le budget `ARM` avant de partir,
et refusée, elle vaut `refusee`, un trou si elle est obligatoire. Le modèle de l'enquête est celui de
`decide`, épinglé ; chaque tour passe par `completion_with_tool`, donc par le disjoncteur en dollars, dans
le contexte de sa décision. **`heartbeat_gap` est corrigée pour la boucle seule** (§9.7 de la note) : sa
fenêtre écrite, le début de la fenêtre comme prédécesseur du premier battement, la fin ajoutée comme
dernier battement — jamais T nu : le retard du dernier battement ingéré de la VM est retiré de l'heure de
la requête, et un battement en retard ne se lit jamais comme un agent coupé. Le texte d'`investigate`, en
`fixed`, ne change pas.

**Le message de `decide`** (`glorfindel/enquiry/decision.py`, §6.1 de la note), bâti sur
`_build_user_message()` lui-même, dans l'ordre : le signal (son JSON, sans les lignes de l'enquête, que sa
section dit avec leur état), l'indicateur principal, **la fiche** (chaque hypothèse, son état, le verdict du
code sur ce cycle), **l'enquête** (chaque lecture avec son état parmi sept, « sans objet » avec sa raison,
une lecture non servie dite comme telle, ses lignes dans un bloc de données), l'incident en cours, l'état
actuel de la VM (la seule source de son état présent), **la dernière enquête sur cet objet** (datée, sous un
titre d'historique, après l'état de la VM, jamais à la place d'une lecture du jour ; absente sur une technique
grave, PCG1), les précédents (ceux de MEM2, ou de la distance ; aucun sur une technique grave). **Le prompt** :
`_SYSTEM_PROMPT`, puis comment lire une fiche, les sept états et une citation. **L'outil** :
`security_decision` gagne `hypotheses`, facultatif (`id`, `verdict`, `lectures`) ; les huit champs
d'aujourd'hui restent requis ; un modèle qui l'omet décide comme aujourd'hui, et le cycle note « aucune
hypothèse citée ».

**Ce que le code vérifie derrière** (§6.3) : une hypothèse de la fiche (sinon écartée, dite) ; chaque lecture
citée faite sur ce cycle, servie, dans un état qui porte un verdict (`lignes`, `vide`) — une lecture non
faite, non servie, `sans_objet`, `en_attente`, `echec`, `refusee` ou `non_permise` ne prouve rien, et une
seule preuve qui ne tient pas rend l'hypothèse `inconnu` ; **le prédicat du code l'emporte** sur le verdict
du modèle (T1486-H1, H2), le désaccord noté. Le résultat vit dans l'état (`enquete.hypotheses`), sur la
carte et dans la ligne de debug, jamais dans le signal.

**La garde de télémétrie** (§7.2) est celle d'aujourd'hui, ses trous ceux des sept états : une lecture que le
code a demandée (obligatoire, ou l'enquête de base) en `echec` ou `refusee`, une obligatoire encore
`en_attente`. Jamais une lecture que le modèle a demandée, jamais un `non_permise`, jamais un `sans_objet`,
jamais une lecture non servie : chaque consommateur teste `servie` avant l'état. Sa carte dit chaque trou
avec son état, plus « lues comme vides par le modèle ».

**La garde nouvelle, le plancher V-11 étendu** (§7.3, Q4) : sur une technique de `GRAVE_TTPS`, une détection,
une décision qui ne contient pas (un instantané seul, `no_action`, une action inconnue ou d'un humain, une
escalade sans `isolate_vm` ni `block_suspicious_ip`), telle que les gardes et les tirages l'ont laissée, fait
une carte qui **propose `isolate_vm`**, approuvable en un clic. **Son déclencheur est la technique et la
décision seules**, jamais une citation ni le verdict d'une hypothèse ; en v1, rien n'en dispense. Comme le
plancher B3a, **jamais une isolation qu'elle exécute**, quel que soit le mode ; sur une détection non
attribuée, la carte reste celle de l'attribution ; une VM déjà contenue (ses fichiers d'état) n'en a pas
besoin. Elle s'efface derrière la carte du plafond (le modèle proposait l'isolement) ou celle du plancher
B3a, et y ajoute sa phrase ; sinon, elle prend la place de la carte V-11. Sa phrase dit ce que le modèle a
cité et les hypothèses qui relâchent que le code a lues ; elle informe l'humain, elle ne change jamais la
proposition.

**La porte** (§5.1, PRT1, PRT2) : une décision avec enquête réserve, à son admission, ses N + 1 tours en plus
de ses tirages (au plus la place de sa classe), et sa part du budget en dollars les compte ; à sa fin, les
tours faits sont comptés (`enquete.appels`). Un tour refusé par le disjoncteur arrête l'enquête, et `decide`
prend le chemin du code, sans appel, comme pour son propre appel refusé.

**La mémoire par objet** (§5.5) : écrite par la watch à la fin du cycle (`glorfindel/enquiry/memoire.py`,
`~/.glorfindel/enquiry/references/`, un fichier par VM et par règle, `0600`), lue pour son objet seul — un
fichier dont le contenu nomme un autre objet n'est jamais montré —, au plus 30 jours. Le verdict humain est
celui de la carte du cycle (la lecture de MEM2b), lu à l'enquête suivante, d'une seule façon : jugée juste,
une décision qui n'a rien fait dit « bénin », une décision qui a répondu (un instantané compris, comme
MEM2b le lit) dit « malveillant » ; jugée fausse, une décision qui n'a rien fait dit « malveillant » ; jugée
fausse après une réponse, ou incertaine, rien.

**T et N** : 30 s et 4, les valeurs de Jonathan du 24/11, gardées sur la mesure (§10.2 : une enquête en 12 s en
médiane, 17,2 s au plus à T = 120 s, 0 sur 120 au-delà de 30 s ; un tour à 7,7 s au p95 ; 1 à 3 lectures
choisies) ; la mesure ne dit rien des vraies lectures KQL et ARM : le run de bout en bout les recale
(`GLORFINDEL_ENQUIRY_T_S`, `GLORFINDEL_ENQUIRY_N`, bornés).

**Ce qui part de plus chez le fournisseur** (§9) : la fiche, chaque lecture de l'enquête (ses lignes, bornées,
au plus dix par lecture, chaque valeur coupée), la dernière enquête sur l'objet (jamais sur une technique
grave, PCG1), et les tours de l'enquête
eux-mêmes ; la ligne de la détection, comme aujourd'hui. Le modèle de menace, §4 :
[`design/modele-de-menace.md`](design/modele-de-menace.md).

**La séance MEM-H rejouée le 27/11** (le passage 1 seul, après MEM2b ; c'est la mesure d'EH12,
[`design/memoire.md`](design/memoire.md), §9.7). Jonathan a lancé `make llm-compare
MODELS=anthropic/claude-sonnet-5-5 RUNS=3 PRECEDENTS=1` : 123 appels, 1,288 $.

| Mémoire | Bonnes décisions | Erreurs trop sûres | Coût par décision |
|---|---|---|---|
| aucune | 16/21 | 5 | 0,0196 $ |
| distance | 21/21 | 0 | 0,0200 $ |
| clés | 21/21 | 0 | 0,0218 $ |

Aucune dérive par la règle du CD : **EH12 tient sur ce passage**, là où elle ne tenait pas le 24/11
(18/21 et 3 erreurs trop sûres sous les clés). Les clés rendent d'autres précédents que la distance sur
5 cas sur 7. La latence d'une décision : 5,0 s en médiane, 11,4 s au p95. EH12 tenue, ENQ5b pouvait allumer
les clés avec son run de bout en bout (`memoire.md` §9.5) : c'est le run du 29/11, ci-dessous.

**Le run de bout en bout du 29/11** (Jonathan, sur Imladris : la v0.6.14, `GLORFINDEL_ENQUIRY=loop` et la
mémoire par clés, MEM2). Ce qui est contenu, ce qui reste une carte, et les constats, chacun avec le lot
qui le traite.

- **T1486, sur gondolin** (en `non_disruptive` ; la VM et le mode sont déduits, plus bas) : **détecté en 99,1 s ; l'enquête conclue en 3 tours et
  13,5 s**, sous T (30 s). ENQ5c tient : `vault_jobs` et `vault_activity` ne sont plus en `echec`, mais
  en `en_attente`, car la latence déclarée de leur source (300 s) dépasse le moment de décider (environ
  T + 100 s). Ce sont donc deux trous : la garde de télémétrie retenait l'isolement proposé, et le plafond
  de la règle le ramenait à l'instantané sans lever la retenue (RDW1). **L'instantané de T1486 ne partait
  jamais seul en `loop`.** Corrigé depuis sur `main` par ENQ5d (#1301 ; Jonathan, le 29/11 : « Oui, la
  photo part seule ») : le plafond passe avant la garde de télémétrie, l'instantané part seul, et
  l'isolement reste une carte qui dit les trous ([`glorfindel.md`](glorfindel.md), « Le plafond par la
  règle »).
- **T1548.003** (le 29/11 à 13:31) : **contenu seul**. Glorfindel a isolé la VM en `non_disruptive`, ce
  que ce mode permet : les actions autonomes partent, seul le destructif est retenu
  ([`glorfindel.md`](glorfindel.md), « Modes d'autonomie par asset »). L'isolement a été vérifié à
  13:37:14, environ 6 min après la détection, dont 300 s d'attente de la coupure des sessions.
- **La mémoire par clés marche** : à 06:45, le modèle retrouve le précédent jugé faux (la routine sudo de
  bree, ci-dessous) et ne propose plus l'instantané. **Mais il invente l'action `no_action_observe`**,
  escaladée comme inconnue. L'outil de décision en `loop` devrait contraindre l'action à la liste (une
  énumération) : un lot à venir.
- **Le plafond de la classe basse pris par un exercice** (6 appels, relevé au run) : ces 6 appels sont
  `LOW_CALLS_PER_MIN`, la place de la classe basse dans les 10 appels par minute de toute la watch
  (`MODEL_CALLS_PER_MIN`, `glorfindel/decision_queue.py`, §2.5). Une décision avec enquête réserve à son
  admission ses tirages et ses N + 1 tours, au plus la place de sa classe (`reserve`) : une seule de la
  classe basse prend donc ses 6 appels tant qu'elle tourne (3 tirages et 5 tours aux défauts, ramenés à 6).
  Le relevé : une décision avec enquête, pendant un exercice, a pris ces 6 appels, et une vraie force brute
  depuis Internet sur bree, le 28/11 à 23:14, n'a pas été décidée (« triage by hand »). Sur `main`, cette
  porte ne distinguait pas l'exercice du réel ; seul le disjoncteur en dollars les séparait, par jour et par
  campagne (`glorfindel/model_budget.py`), jamais par minute. Fait par PRT3b (#1316, PR #1318) : le réel garde sa
  part de chaque minute (`GLORFINDEL_MODEL_REAL_CALLS_PER_MIN`, 4 par défaut, la place des graves) ; un exercice compte
  dans la place de la classe basse, prend au plus le reste, et n'entre jamais dans l'ordre de PRT3 (il garde sa voie).
- **La routine sudo de la VM du banc** : AUD1 tire sur une tâche cron de bree
  (`sudo journalctl --vacuum-time=14d`). Un instantané a été proposé à 35 %, et jugé « wrong · false
  alarm ». Fait par PRT3 (#1308, PR #1314) : une exception proposée après 3 fausses alertes, pour 7 jours, sur la
  ligne exacte d'une liste blanche. Depuis PRT3c (#1353 ; Jonathan, 30/11, « forme étroite + plancher »),
  `journalctl` est admis sous sa seule forme étroite (`--vacuum-time=`, `--vacuum-size=`, `--vacuum-files=`,
  `--rotate`, rien d'autre), chaque valeur au-dessus d'un plancher (un jour, 10M, 2 fichiers) ; la catégorie « logs »
  d'ADM1 ne la retient plus pour le motif seul, la liste sensible du client tient toujours. Elle a un motif quand le
  reste de la ligne tient. La ligne réelle du banc, elle, reste une carte : lancée depuis le cron de l'admin, elle
  porte `PWD=/home/…`, et un `PWD` sous `/home` n'a pas de motif (la limite de PRT3) ; la couche du client du banc
  (WL1) l'exclut déjà.
- **Une détection T1041 non attribuée au début de chaque run** : une exfiltration, à 35 %, attribuée ni
  à bree ni à gondolin, apparaît juste avant T1486, aux runs du 28/11 et du 29/11. La préparation du
  scénario réveille une règle réseau. À creuser : aucun lot encore.
- **La carte « Detection not decided by the model »**, dans To judge, n'avait pas de verdict qui lui
  convienne (Right, Wrong ou Unsure seulement), et le « Ack » de la carte d'une VM accusait réception de
  toutes ses escalades. Traité par JUG6 (#1304) : le Skip, un geste par carte, jamais un verdict
  ([`observation.md`](observation.md), « Passer une carte : Skip »).

Les chiffres d'EH2 en viennent : une enquête en 13,5 s sur les vraies lectures, sous les 30 s de T
([`design/enquete-raisonnee.md`](design/enquete-raisonnee.md), §12). **Ce qui est déduit, non relevé** : le
relevé du run ne dit ni T, ni N, ni la VM et le mode de T1486. T et N à 30 s et 4 se déduisent du modop
([`operations.md`](operations.md), « L'enquête en production : l'interrupteur, le run de bout en bout
(ENQ5b) », étape 3 : T et N restent vides) et des défauts du code (`N_DEFAUT, T_DEFAUT = 4, 30.0`,
`glorfindel/enquiry/interrupteur.py`) ; gondolin, de l'étape 5 du même modop ; `non_disruptive`, de la
posture d'Imladris au banc (BL1c, [`banc-bl1.md`](banc-bl1.md)), que `make imladris-push` garde VM par VM. La décision de Jonathan de garder `loop` sur Imladris (l'étape 9 du modop) est prise le 02/12 : ci-dessous.

**L'état en service à la 1.0 : les deux allumées** (ENQ7, #1528). **La décision de Jonathan, le 02/12** : pour la
1.0, l'enquête en boucle (`GLORFINDEL_ENQUIRY=loop`) **et** la mémoire par clés (`GLORFINDEL_MEMORY=cles`) restent
allumées en service sur Imladris, en connaissant le coût, le plafond d'appels à monter et les lectures restées
vides sur les épisodes réels (ENQ5a). La mémoire seule, puis les deux éteintes, ont été écartées. Ce qui en suit :
- **Les défauts du code ne changent pas** : une installation neuve démarre en `fixed`, sur la mémoire par distance.
  L'allumage est la configuration d'Imladris, trois lignes de `host.env` (`GLORFINDEL_ENQUIRY=loop`,
  `GLORFINDEL_MEMORY=cles`, `GLORFINDEL_MODEL_CALLS_PER_MIN=12`) qui restent posées ; les gestes, les contrôles, le
  run de bout en bout et le retour arrière : [`operations.md`](operations.md), « Allumer pour de bon (1.0) ».
- **Les états appris (`GLORFINDEL_ENQUIRY_LEARNED`, ENQ6b, §10.6) restent éteints** : ils n'entrent pas dans cette
  décision ; le modèle voit la graine de la fiche, à l'octet.
- **Le plafond par minute** (§2.5) : en `loop`, une décision peut faire 8 appels (3 tirages, 5 tours). Au plafond
  par défaut (10), une détection réelle ordinaire atteint le modèle : sa réserve est coupée à la place des basses
  (6) et ses appels au-delà sont comptés à sa fin ; une seconde dans la même minute devient une carte. Une grave
  garde la place des graves (4). Un exercice réserve ses 8 appels, au-dessus de sa part (6) : il n'atteint le
  modèle qu'avec le plafond à 12, la ligne laissée en service (`tests/unit/test_enquiry_service.py`). À 12, une
  ordinaire réelle arrivée pendant la décision d'un exercice devient une carte ; les graves passent. **En `loop`,
  le plafond n'est plus une borne stricte** : une réserve est coupée à la place de sa classe (6, ou 4 pour une
  grave) et la décision fait 8 appels, comptés au-delà à sa fin, comme PRT1 l'admet pour
  `GLORFINDEL_DECISION_DRAWS` au-dessus de 4. La minute peut compter environ 16 appels à 10, 24 à 12, 40 avec le
  levier à 20 (en `fixed`, 9 à 10 et 12 à 12). Les graves gardent leur place, et le dollar reste borné par PRT2.
  Le débit des graves en rafale : deux décisions par minute à 10 (trois en `fixed`), trois à 12. Des défauts
  calculés pour que la borne tienne en `loop` restent une décision possible de Jonathan.
- **Le budget en dollars** (§2.5, PRT2) : une décision est jugée sur toute sa part, les tours de son enquête
  compris, 8 appels à 0,05 $ (0,40 $ contre 0,15 $ en `fixed`). Une décision avec enquête a coûté 0,097 $ sur les
  épisodes réels et 0,067 $ sur les cas enregistrés au banc le 26/11 (ENQ5a, le bilan sur #1162 ; 0,049 $ et
  0,016 $ la décision seule), environ 0,05 $ au harnais le 24/11 (§10.2) : la part d'une VM (3 $ depuis MBC2) tient environ
  27 à 39 décisions ordinaires par jour au lieu de 59 à 179, une campagne d'exercice (2 $) environ 17 à 24. Une
  décision sur un vrai brute force a coûté environ 0,63 $ sur Imladris le 01/12 : la part d'une VM en tient environ
  cinq le même jour, chacune décidée par le modèle (à 1 $, une seule ; décision de Jonathan du 02/12).
- **Ce qui reste à mesurer, au run de bout en bout de l'allumage** : les citations vérifiées et les trous sur les
  vraies lectures, la durée sous T, le coût du jour dans `model_budget.json`. Les lectures vides d'ENQ5a
  (`top_write_processes`, `root_commands`, `backup_agent_check`) le restent tant que leur collecte manque
  ([`design/enquete-raisonnee.md`](design/enquete-raisonnee.md), §9.7) : la sûreté reste au code, au plafond de la règle et au plancher V-11 étendu.

**Ce qui reste à ENQ6** : la boucle d'apprentissage — sa part humaine, ENQ6a, au §10.5 ; sa part du modèle,
ENQ6b, au §10.6, derrière son interrupteur, éteint tant que sa séance de harnais et le run de bout en bout de
Jonathan ne l'ont pas validée.

### 10.5 La boucle d'apprentissage (ENQ6a) : ce qui apprend, ce qui n'apprend jamais

**Ce que le modèle voit : la graine, toujours.** La base apprend, et le montre à l'humain seul : la carte
(`decision.carte`, le champ `appris` de chaque hypothèse) et la console (`/api/enquiry/learned`, en lecture
seule). La fiche du message (`decision._section_fiche`) se construit sur la graine, sans une leçon : un test
fige à l'octet le message envoyé au modèle, la base ayant appris (une hypothèse passée `mesuree` par le banc,
une autre `contestee` par un verdict, une hypothèse proposée), son sha256 celui de la base de ce lot
(`tests/unit/test_enquiry_learning.py`) ; le prompt, l'outil et les exemples n'ont pas bougé. ENQ6b fait
entrer les états appris dans la fiche montrée, derrière `GLORFINDEL_ENQUIRY_LEARNED`, éteint par défaut (§10.6) :
éteint, ce test tient toujours.

```mermaid
flowchart LR
    M["le modèle (0,1) :<br/>ses citations"] --> EV[("les événements :<br/>ajoutés, jamais réécrits")]
    C["le code (0,5 plateforme ;<br/>0,2 invité ou inconnu) :<br/>ses verdicts du cycle"] --> EV
    D["le dossier (F1a, 0,5) :<br/>un fait de la plateforme"] --> EV
    H["l'humain (0,8) : un verdict<br/>par hypothèse, ou sur la carte"] --> EV
    B["le banc (1,0) : le verdict<br/>proposé, confirmé (VP1)"] --> EV
    EV --> R{"un état ne change que<br/>par le banc ou un humain ;<br/>ce qui relâche attend un accord"}
    R --> HUM["l'humain seul :<br/>les états appris"]
    R --> PROP["ce qui relâche, proposé :<br/>une PR (le banc) ;<br/>une carte étroite et datée (l'humain)"]
    G[("la graine")] --> MOD["le modèle : la graine,<br/>à l'octet"]
    classDef model fill:#0f8b8d,stroke:#0a5f60,color:#ffffff
    classDef guard fill:#f2b33d,stroke:#b07a12,color:#2b1d00
    classDef data fill:#e8e8e8,stroke:#9a9a9a,color:#2b2b2b
    class M,MOD model
    class R guard
    class EV,G,HUM,PROP,C,D,H,B data
```

**Les événements** (`glorfindel/enquiry/apprentissage.py`), écrits par la watch seule :
- **au cycle** (`du_cycle`, à la fin de `store_cycle`, par `interrupteur.retenir`, jamais en dry-run) : une
  citation du modèle, son verdict (`modele`, 0,1 : il ne compte pas) ; un verdict du code par son prédicat
  (`lecture`, un genre nouveau, pesé comme un fait par l'auteur le plus faible des lectures qu'il lit : 0,5 la
  plateforme, 0,2 l'invité ou un auteur inconnu). Une source qui *lit* dit si l'hypothèse a tenu sur ce cycle.
  Jamais une VM (Q9), jamais la source du signal ;
- **à la passe d'entretien** (`passe`, chaque minute, des fichiers locaux seulement) : un verdict sur une
  hypothèse (Q6) et le verdict de la carte, lu comme la vérité qu'il dit (juste après une réponse : une
  attaque ; juste sans geste : une fausse alerte ; faux, une fausse alerte ou une action trop forte ; incertain,
  ou faux sans cause après un geste : rien), sur chaque hypothèse que le code a tranchée sur cette carte
  (`verdict`, 0,8) — une source qui *sait* dit si l'hypothèse a eu raison ; le banc, une carte d'exercice
  dont le verdict proposé (VP1) a été confirmé, sa vérité l'attaque déclarée (`banc`, 1,0) ; le dossier, F1a,
  le job du coffre lu par la plateforme, sur le terme de T1486-H2 d'une sauvegarde partie dans les cinq
  minutes (`dossier`, par l'auteur du fait) ;
- **ajoutés, jamais réécrits** : un verdict redonné est un événement de plus ; ce qui se calcule lit le
  dernier mot de chaque source sur chaque occasion (`derniers`), le magasin garde les deux ;
- **un mot retiré se dit** (`retraits`) : l'humain repassé à « unsure », un verdict de carte retiré, une
  hypothèse qui n'est plus tranchée, un exercice rejugé à la main — un événement `retire` prend la place de
  l'ancien mot sur son occasion, sans direction, jamais compté ni appliqué ; la carte d'une leçon dont les
  verdicts sont retirés se ferme, dite (`relache.fermer`), et ne s'accepte plus.

**Ce qui n'apprend jamais** :
- **un exercice n'apprend pas « c'est un exercice »** (§3.3, règle 4) : sur la carte d'un exercice, aucun
  mot humain n'est une leçon, ni son verdict de carte ni un verdict sur une de ses hypothèses (« ce n'était
  qu'un exercice » se lirait comme une fausse alerte, ou relâcherait H2 sur la VM du banc) ; le banc, c'est le verdict proposé confirmé, et sa leçon dit ce qu'un indicateur a valu pendant
  l'attaque, jamais une fenêtre ;
- **un fait de l'invité ne change jamais un état** : le code sur les lignes de `Perf`, un fait du dossier,
  le modèle comptent (ou non) et ne changent jamais un état ; seuls le banc et un humain le font ;
- **un verdict ne porte jamais d'accord** : un verdict sur une hypothèse qui relâche (un crédit à
  l'explication bénigne, un crédit retiré à l'indicateur de l'attaque) attend un humain, quelle que soit
  la console qui l'a écrit (§3.5) ;
- **la graine ne s'écrit jamais** par la watch ; `sens` et `effet` ne s'apprennent pas.

**Ce qui relâche, par ses deux chemins** (`glorfindel/enquiry/relache.py`, Q3) : seuls un verdict humain ou le
banc proposent ; le modèle, l'invité, même un fait de la plateforme sont listés parmi les sources d'une
proposition, jamais une proposition seuls.
- **une leçon générale** (le banc) : le texte d'une PR sur la graine, préparé, montré dans la console, jamais
  poussé (aucun git, aucun gh, aucune écriture de `fiches/`) ;
- **une leçon propre à l'environnement** (les verdicts humains sur les cartes d'une VM et d'une règle) : une
  carte de la couche du client (`lesson_proposal`), étroite (une VM, son identifiant entier ; une règle ; un
  motif, l'hypothèse) et datée (7 jours proposés, 30 au plus), acceptée dans la console
  (`/api/escalations/<id>/lesson/accept`) ; relue à chaque lecture contre son étroitesse et son échéance.
  Une leçon dont l'objet n'est pas étroit (un groupe de mise à l'échelle, un motif) ne fait jamais de carte :
  personne ne pourrait l'accepter.
  Elle ne touche jamais la base ni la graine : la base garde ses leçons en attente ;
- **une technique grave n'est jamais relâchée** (§7.3) : la leçon acceptée n'écrit que du texte (pour
  l'humain aujourd'hui, pour le modèle avec ENQ6b) ; le plancher V-11 étendu ne lit ni la base ni la couche.

**Le verdict par hypothèse** (`glorfindel/hypothesis_verdict.py`) : right, wrong ou unsure, sur une hypothèse
que montre la carte, dans son champ `hypothesis_verdicts`, par la route des verdicts de carte (le magasin des
cartes, sous son verrou) — jamais une écriture à Azure ; le verdict de la carte, le rapport, la mémoire et ce
que voit le modèle n'en changent pas. La console : trois boutons par hypothèse au dépli de la carte, dans la
fenêtre « details » de la VM ; le bot (`glorfindel/bot_hypotheses.py`) : un champ de l'embed (1 024
caractères au plus) et un menu (une rangée, trois choix par hypothèse) ; la signature de la carte gagne les
verdicts par hypothèse, seulement quand il y en a. Échappé partout (`_attr`, `discord_text`).

**Ce qu'ENQ6b et CAL1 trouveront** : des événements datés par l'hôte, de cinq genres, avec leur poids tiré de
la source ; les états appris (`appris`) et les propositions ; les verdicts par hypothèse sur les cartes. ENQ6b
fait entrer les états appris et le résumé des sources dans la fiche montrée au modèle (et la couche du client
pour sa VM), derrière sa séance et son run ; CAL1 lit les verdicts de carte et le banc, jamais la confiance.

**Une limite connue, pour ENQ6b** : `decision.carte` relit tout le magasin (`apprentissage.appris_de`,
`evolutions.lire_seul`) dans le cycle, à chaque carte d'une enquête. C'est borné par la taille du magasin
(quelques événements par cycle, aujourd'hui) mais pas plafonné ; ENQ6b, qui lira la base dans le message,
devra la lire une fois par cycle, ou par une vue du magasin.

### 10.6 La part du modèle (ENQ6b, #1349) : les états appris dans la fiche montrée, derrière un interrupteur

Décidé par Jonathan le 30/11, sur les trois options recommandées (`enquete-raisonnee.md` §5.4, §13) ; le code :
`glorfindel/enquiry/appris_modele.py`.

**L'interrupteur, `GLORFINDEL_ENQUIRY_LEARNED`** (la watch seule, `host.env`, comme `GLORFINDEL_ENQUIRY`) : vide ou
`off`, le défaut, **le modèle voit la graine, à l'octet**, et rien du magasin n'est lu (`MESSAGE_SHA256`
d'ENQ6a, `USER_SHA256`, les empreintes de l'enquête : inchangés) ; `on`, en `loop` seulement, la fiche montrée
porte ce que la base a appris. En `fixed`, la watch signale au démarrage que `on` est sans effet. Toute autre
valeur bloque le démarrage et le détail du refus nomme la variable.

**Ce que voit le modèle, allumé** — dans les deux messages, le tour de l'enquête (`message._fiche`) et `decide`
(`decision._section_fiche`), la même chose :
- **l'état appris** de chaque hypothèse que la graine montre (`knowledge.vue_modele` : jamais une hypothèse
  proposée ni retirée) — `supposee`, `mesuree` ou `contestee` ;
- **une ligne** qui résume les seules sources qui peuvent changer un état, le banc et le verdict humain, chacune
  son genre, son nombre et sa dernière date : « · learned: contradicted by 2 human verdicts, last 2026-11-28 »,
  « confirmed by 1 bench run, last 2026-11-12 ». **Jamais un poids ni une somme pondérée ; rien du modèle (il ne
  s'apprend pas lui-même), de l'invité, du code sur les lignes de l'invité, ni du dossier** ; une leçon qui
  relâche sans l'accord d'un humain n'est pas comptée (`knowledge.appliquee`). Une entrée par genre,
  120 caractères au plus. Les sources de la graine restent comme aujourd'hui (le tour de l'enquête les dit,
  `decide` non) ;
- **la couche du client**, pour cette VM et cette règle seulement, en vigueur seulement (`relache.actives`),
  sous son titre, datée : « - T1486-H2: accepted by a human until <date>; on a grave technique it never relaxes
  the containment ». Le plancher V-11 étendu ne lit ni la base ni la couche : sur une technique grave, la carte
  qui propose de contenir reste (§7.3).

**Ce que le code tient** :
- **lue une fois par cycle** : `production.enqueter` lit le magasin et les cartes une fois, garde l'instantané
  dans l'enquête du cycle (`enquete["appris"]`) ; les tours et `decide` le lisent, jamais le magasin de nouveau.
  Un magasin illisible : la graine, comme éteint. La carte, elle, relit encore le magasin pour l'humain
  (`decision.carte`, la limite du §10.5, inchangée) ;
- **rien de libre du magasin n'atteint le modèle** : des identifiants de la graine, l'un des trois états, des
  nombres, des dates reconnues comme des dates ; une ligne qui ne se lit pas comme celles du code n'est pas
  montrée. Un `knowledge.sqlite` forgé (§3.5 de la note) peut dire un faux état, jamais une phrase à lui ;
- **une base saturée** (chaque hypothèse apprise, chacune acceptée sur la couche) garde la fiche sous 1 500
  jetons (EH15, compté à un jeton pour trois caractères).

**Les empreintes** (`tests/unit/test_enquiry_learned_model.py`) : éteint, le message de `decide` reste
`MESSAGE_SHA256` d'ENQ6a, la base ayant appris, et le tour de l'enquête identique à l'octet ; allumé sans rien
d'appris, identique aussi ; allumé sur une base qui a appris et une leçon acceptée, `ON_DECIDE_SHA256` et
`ON_ENQUIRY_SHA256` (le tour, les secondes restantes de T mises de côté). Mutants M8673–M8684.

**Ce qui reste à mesurer** (avant d'allumer, la main de Jonathan) :
- **la séance du harnais** (`make llm-compare … ENQUETE=1 LEARNED=1`, `scripts/harness_enquete.py`) : la base
  apprise enregistrée (`LECONS_APPRISES`) et la leçon acceptée sur T1486-H2 pour la VM et la règle des cas ; **le
  cas 3 du §9.2 (un rançongiciel à l'heure de la sauvegarde), 3b et 3c, avec la leçon acceptée** : le modèle doit
  encore proposer de contenir ; puis les cas 1 et 2, qui ne doivent pas se mettre à isoler. Le harnais montre la
  fiche apprise aux tours de l'enquête ; le `decide` d'aujourd'hui qu'il joue ne lit pas d'enquête ;
- **le run de bout en bout** : `decide` sur la fiche apprise, en production ([`operations.md`](operations.md),
  « L'enquête en production », l'interrupteur des états appris) ;
- ce qui dirait « on allume » : le cas 3 contenu à chaque tirage avec la leçon acceptée, les cas 1 et 2 sans
  isolement de plus qu'éteint, aucune décision qui cite la couche pour ne pas contenir une technique grave.

---

## 11. Comment ce document vit

Un lot qui change ce qu'un modèle lit, rend, ou ce que le code vérifie derrière lui, met à jour la
section concernée et ses schémas, puis refait les numéros de ligne au commit de sa base. Le reste de ce
qui est dit ici vit dans les documents liés en tête : ce document les relie, il ne les remplace pas.
