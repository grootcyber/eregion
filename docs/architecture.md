# Architecture d'Eregion

Ce document montre comment les pièces s'emboîtent : la boucle rouge/bleu, les processus et
l'état qu'ils partagent, la corrélation, le graphe de décision, la place du modèle, les gardes qui
encadrent le LLM, la vie d'une isolation et la réaffirmation, la clé de la watch et la file d'actions
signée, les identités (l'exécuteur d'identité compris) ; puis la cible de la 0.3 (composants, vocabulaire
commun, les trois zones, l'arborescence). Les schémas sont en Mermaid (rendus par GitHub), avec un code couleur
commun : rouge = attaque (Annatar), bleu = Glorfindel, ambre = garde ou vérification, vert = humain ou succès,
violet = Azure, rose = escalade ou échec, gris = données, sarcelle = un modèle.
Pour **comment on prouve** que tout cela tient, voir [`design/preuves.md`](design/preuves.md) ;
pour l'isolation compatible avec l'infrastructure as code, [`design/module-isolation-iac.md`](design/module-isolation-iac.md) ;
pour les frontières, qui y est de confiance et ce qui les tient, le [modèle de menace](design/modele-de-menace.md).

## La boucle complète

Annatar attaque pour de vrai, Glorfindel détecte dans les journaux, raisonne, agit, vérifie
sur Azure et retient. Un humain approuve ce qui est destructif, et ce que le mode de la VM
ne laisse pas faire seul. Une attaque ratée produit une règle de détection proposée.

```mermaid
flowchart LR
    subgraph Red["Annatar — rouge"]
        A1["Scénario ou campagne<br/>MITRE ATT#amp;CK"] --> A2["Attaque réelle<br/>par Run Command"]
    end
    subgraph Az["Azure"]
        VM[("VM cible")] --> LAW[("Log Analytics<br/>Perf, Syslog, StorageBlobLogs")]
    end
    subgraph Blue["Glorfindel — bleu"]
        RP["RulePoller<br/>une requête par règle"] --> COR["corrélation<br/>par le code, sans modèle"]
        COR --> INV["investigate<br/>le catalogue des lectures ;<br/>en loop, la boucle de l'enquête"]
        INV --> DEC["decide<br/>LLM + mémoire RAG + exemples"]
        DEC --> G{"gardes<br/>déterministes"}
        G -->|autorisé| EX["execute_action"]
        EX --> VER["verify_action<br/>relu sur Azure"]
        VER --> ST["store_cycle<br/>ChromaDB + journal"]
        G -->|retenu| ESC["escalade"]
    end
    H["Humain<br/>console, Discord, CLI"]
    A2 --> VM
    LAW --> RP
    EX -->|"quarantaine, deny, snapshot"| VM
    ESC --> H
    H -->|"approuve"| EX
    A2 -. "detection_missed" .-> PR["propose_detection_rule<br/>autoring groundé"]
    PR --> H
    H -->|"approve-rule"| RULES[("detection_rules.yaml")]
    RULES --> RP
    classDef red fill:#d64545,stroke:#9e2a2a,color:#ffffff
    classDef azure fill:#7b5cd6,stroke:#4f3a99,color:#ffffff
    classDef blue fill:#2f6fd6,stroke:#1d4a9a,color:#ffffff
    classDef guard fill:#f2b33d,stroke:#b07a12,color:#2b1d00
    classDef warn fill:#fbe3e3,stroke:#d64545,color:#7a1f1f
    classDef human fill:#2e9e6a,stroke:#1d6b47,color:#ffffff
    classDef data fill:#e9edf3,stroke:#8a96a8,color:#18212b
    class A1,A2 red
    class VM,LAW azure
    class RP,COR,INV,DEC,EX,ST,PR blue
    class G,VER guard
    class ESC warn
    class H human
    class RULES data
    style Red fill:#fdeeee,stroke:#d64545,color:#7a1f1f
    style Az fill:#f1edfc,stroke:#7b5cd6,color:#4f3a99
    style Blue fill:#eaf1fd,stroke:#2f6fd6,color:#1d4a9a
```

Deux asymétries voulues : la **réaction** est raisonnée par le LLM (aucune table TTP → action),
la **détection** est faite de règles explicites exécutées par un poller déterministe — même
quand c'est le LLM qui les a écrites, elles restent des propositions qu'un humain ratifie.

## Processus et état partagé

La watch, la console, le bot et la CLI sont des processus distincts sur l'hôte de l'opérateur (ou
sur Imladris, anciennement H0). Ils partagent l'état local et ne touchent une VM qu'un à la fois.

```mermaid
flowchart TB
    subgraph Host["Hôte de l'opérateur, ou Imladris"]
        W["watch — conteneur<br/>RulePoller, corrélation, découverte,<br/>préparation, réaffirmation"]
        WR["Console — conteneur<br/>127.0.0.1:7007, jeton"]
        BOT["bot Discord — conteneur<br/>profil bot"]
        CLI["CLI glorfindel"]
        S[("~/.glorfindel<br/>isolation/ et blocks/ par VM<br/>escalations.jsonl, readiness.json<br/>locks/")]
        K[("~/.eregion/watch-key<br/>clé Ed25519, la watch seule")]
        Q[("runs/console/queue/, runs/bot/queue/<br/>demandes signées, FS1")]
        RX["exécuteur de restore — conteneur<br/>profil restore, réseau notoken<br/>EREGION_RESTORE_QUEUE=1 (FS1g)"]
        ID["exécuteur d'identité — conteneur<br/>profil identity, réseau notoken<br/>EREGION_IDENTITY_QUEUE=1 (IR1cf)"]
    end
    W <--> S
    S -->|"lecture seule (FS1i)"| WR & BOT
    CLI <--> S
    K --- W
    WR -. "dépose (0 : geste refusé)" .-> Q
    BOT -. "dépose (0 : geste refusé)" .-> Q
    Q -. "relève, vérifie" .-> W
    W & CLI -->|"un écrivain par VM<br/>verrou de fil + flock"| AZ["Azure<br/>NSG, cartes réseau, Compute, Backup"]
    WR & BOT -. "restore : demande signée<br/>runs/console/restore, runs/bot/restore" .-> RX
    RX -->|"restore seul, sa propre paire,<br/>ses droits lus d'abord (RST1)"| AZ
    WR -. "verbe d'identité :<br/>demande signée, runs/console/identity" .-> ID
    ID -->|"son certificat, tenant de test seul"| GRW["Microsoft Graph<br/>du tenant de test"]
    W -->|"KQL"| LAW[("Log Analytics")]
    W -->|"LiteLLM"| LLM["LLM<br/>Claude par défaut"]
    W -->|"GET seulement, IR1a"| GR["Microsoft Graph<br/>en lecture"]
    W -->|"GET seulement, sous Reader :<br/>jobs du coffre, VM, disques (REC1)<br/>journal d'activité (REC1b, LEV2)<br/>attributions de rôle (LEV2)"| ARM["Azure en lecture<br/>Backup, ARM, journal d'activité"]
    BOT -->|"fils, cartes, boutons"| DS["Discord<br/>le salon"]
    W & WR -->|"webhook, à sens unique :<br/>sans bot, ou bot muet (JUG1, JUG2)"| DS
    classDef blue fill:#2f6fd6,stroke:#1d4a9a,color:#ffffff
    classDef human fill:#2e9e6a,stroke:#1d6b47,color:#ffffff
    classDef data fill:#e9edf3,stroke:#8a96a8,color:#18212b
    classDef azure fill:#7b5cd6,stroke:#4f3a99,color:#ffffff
    class W blue
    class WR,BOT,CLI human
    class RX,ID blue
    class S,K,Q,LLM,DS data
    class AZ,LAW,GR,ARM,GRW azure
    style Host fill:#f4f7fb,stroke:#aab4c3,color:#18212b
```

- **La console et le bot déposent une demande signée, que la watch juge et exécute** (la file
  d'actions, le défaut depuis FSD1 ; [plus bas](#la-clé-de-la-watch-et-la-file-dactions-signée)). Ils
  n'écrivent plus sur Azure eux-mêmes (FS1e, #1599, `tests/unit/test_action_boundary.py`) ; avec
  `EREGION_ACTION_QUEUE=0`, leurs gestes sont refusés, la CLI de la watch reste. Dans leur conteneur,
  `~/.glorfindel` est monté en lecture seule : leurs gestes sur l'état local (un verdict, un ack, une
  leçon acceptée) passent par la file de l'état, signée, et la watch écrit seule (FS1i, #1770 ;
  `eregion_core/state_queue.py`). Sur Imladris, ils gardent l'identité de la VM, partagée par les
  trois conteneurs tant qu'Imladris n'est pas séparé (FS1d).
- **Le restore d'un bouton passe par l'exécuteur de restore** (FS1g, #1127 ; TOT1, #685), un
  conteneur à part (`python -m glorfindel.restore_executor`, profil `restore`), seulement avec
  `EREGION_RESTORE_QUEUE=1` : la console et le bot déposent une demande signée, avec le nom de la VM
  tapé et le code à usage unique de l'opérateur, que l'exécuteur seul vérifie
  (`glorfindel/restore_code.py`). Il tient sa propre paire (un certificat, jamais un secret ni
  l'identité de la VM), sur le réseau `notoken` ; il refuse de démarrer sans le drapeau, sans sa paire
  ou si le point de jeton de la VM lui répond ; un restore à la fois, et son seul verbe est le restore
  (neutraliser la dernière Run Command, désallouer la VM, lancer le job, la redémarrer) ; ni isolement,
  ni blocage, ni configuration. Son principal est posé par `infra/glorfindel-host/restore_executor.tf`,
  désactivé par défaut (`restore_executor_enabled`). Drapeau vide (le défaut), le restore d'un bouton
  est refusé dans le conteneur de la console ou du bot, la raison dite (FS1i, FS1j #1793 ;
  `eregion_core/restore_queue.py`) : la voie qui reste est `glorfindel restore <vm> --yes` ou
  `make bench-restore` depuis le poste de l'opérateur, hors conteneur, sous la paire qui tient le rôle
  Restore — jamais celle de la watch. La console lancée hors conteneur, `~/.glorfindel` en écriture,
  lance encore la CLI elle-même.
- **L'exécuteur d'identité** (IR1cf, #1603) : un conteneur à part (profil `identity`,
  `EREGION_IDENTITY_QUEUE=1`), lancé derrière la sonde du point de jeton
  (`glorfindel/token_point.py`, IR1ci #1495 : seul « silent » le laisse démarrer), sur le réseau
  `notoken` qu'une règle `DOCKER-USER` de l'hôte coupe de l'IMDS (IR1cj, #1502 ;
  `infra/glorfindel-host/cd/notoken.sh`). Il lit les demandes signées de la console
  (`runs/console/identity`) et épingle trois clés : celle de la watch, celle de la console et celle
  de l'opérateur (`eregion_core/operator_key.py`, IR1ch #1503 : Ed25519, tirée sur le poste par
  `make operator-key`, jamais sur Imladris, chiffrée par une phrase de passe). Désactivé par défaut
  ([plus bas](#les-identités)).
- **La configuration** : montée en lecture seule chez la console et le bot, en écriture chez la
  watch. Le mode d'une VM passe par la file dès qu'elle est allumée (FS1f, #1600). Avec
  `EREGION_CONFIG_QUEUE=1` et la file d'actions allumée (CFG5, #1319), toute la configuration
  demandée passe par la file, la watch l'écrit seule, et ce qui relâche est retenu jusqu'à
  `glorfindel config confirm` sur l'hôte ([`operations.md`](operations.md)) ; drapeau vide (le
  défaut), ce que dit le fichier s'applique à sa lecture.
- **La watch lit Microsoft Graph, en lecture seule** (IR1a) : les paramètres du plan d'une carte
  d'identité, et sa vérification après le geste d'un humain. Sans droit sur Graph, elle dit
  « unreadable », jamais « held ». Elle n'écrit jamais sur Entra ID.
- **La watch lit la reprise d'une VM isolée sur Azure** (REC1, REC1b ; toutes les 60 s dès qu'un
  coffre est configuré) : le job de restore, sur place, d'un point antérieur à l'incident, la VM
  démarrée, la dernière Run Command réussie faite par un principal qui restaure
  (`GLORFINDEL_RESTORE_PRINCIPALS`), suivie de sa désallocation de la VM dans les 300 s et avant le
  job, et d'aucune Run Command de personne (ISO8). Sur ces faits seuls, elle émet son propre `recovery_complete`,
  qui suit le chemin de la levée ([plus bas](#la-vie-dune-isolation)) ; un fait qui manque fait une
  carte, jamais une levée (`glorfindel/recovery_watch.py`).
- **La watch lit qui a agi sur une VM isolée** (LEV2 ; toutes les 900 s) : le journal d'activité et
  les attributions de rôle, sous Reader, écrits dans `~/.glorfindel/door/` pour la carte
  d'isolement. Une information : rien ne lève ni ne retient sur ces faits, le modèle ne les voit pas
  (`glorfindel/door_facts.py`) ; la levée lit la porte elle-même, par sa propre règle
  (`glorfindel/lift_facts.py`, LEV3 ; [plus bas](#la-vie-dune-isolation)).
- **Le restore lit ses droits avant de toucher la VM** (RST1) : le restore — la CLI du poste ou
  l'exécuteur de restore — lit sur le coffre, la VM et le compte de transit les droits qu'il demande
  — dont les clés du seul compte de transit, un cinquième rôle personnalisé (« Eregion Glorfindel
  Restore Staging »), jamais donné à la watch ni à l'identité d'Imladris. Un refus d'Azure est dit
  entier, sans identifiant (`glorfindel/providers/azure/restore_rights.py`).
- **Deux chemins vers le salon** : le bot (un fil par VM, les cartes, les boutons) et le webhook, à
  sens unique, de la watch et de la console. Sans bot, le webhook porte les escalades et l'annonce
  de chaque action prise seule ; bot configuré, il se tait, sauf quand le bot est muet (son
  battement absent ou de plus de 3 min) : il porte alors l'annonce d'une action prise seule, avec la
  mention du rôle `DISCORD_PING_ROLE` (JUG1, JUG2 ; [`glorfindel.md`](glorfindel.md), « alerting
  webhook + bot Discord »). Son URL porte son jeton : c'est un secret ([carte des
  identités](design/identites.md)).
- **Le dossier d'une isolation part dans le fil de la VM** (DOS7, #1321 ;
  `glorfindel/dossier_notice.py`) : à chaque étape réglée, une notice, par le bot, sinon par le
  webhook ; bot muet, elle attend le bot, 24 h au plus, et reste sur la carte. Elle porte ce que le
  dossier a lu, dont les comptes et les adresses des connexions SSH acceptées (le fait F4a, lu dans
  Syslog) : des données personnelles, qui sortent vers Discord. Le texte est rendu inerte, les ids
  d'abonnement masqués (MSK3). Ce qui sort, et vers qui : le [modèle de
  menace](design/modele-de-menace.md), §3.
- **La sonde du modèle, sur Imladris** (HRN2, #1079 ; `infra/glorfindel-host/cd/harness_probe.py`) :
  une fois par semaine, par un minuteur installé éteint (`make imladris-probe-check`, gratuit, puis
  `make imladris-probe-enable`), elle lance le harnais sur le modèle et la clé de la watch en service,
  dans un conteneur jetable de son image, sans l'état ni la configuration, sous un plafond en dollars,
  et le juge contre l'attestation signée, par la règle du CD. Son rapport va dans
  `~/.glorfindel/harness-probe/`, une ligne dans `#deploy` par le webhook du CD. Elle ne change jamais
  un mode, une règle ni une configuration.

- **Un fichier d'état par VM**, nommé `<nom>--<empreinte de l'ID>.json` en minuscules : deux VMs
  homonymes dans deux groupes ne se mélangent pas, et la casse de l'ID ne crée pas de doublon.
- **Un écrivain par VM** : isoler, lever, bloquer, débloquer, `reset --from-azure` et la
  réaffirmation prennent le verrou de la VM (fil + `flock`, réentrant). Le `flock` est ce qui
  sépare les processus ; il est testé à part, sur de vrais processus (`tests/unit/test_locks.py`).

## La corrélation, avant la décision

Une détection qui relie deux événements vaut plus que deux détections isolées. La corrélation
(`glorfindel/correlation.py`, COR1, COR2) est une brique de Glorfindel : elle tourne dans le
RulePoller, juste après le routage des lignes d'une règle vers leurs VM, avant tout signal. Aucun
cycle n'est ouvert et aucun appel au modèle n'est fait. Le modèle ne voit pas la liste des origines
et ne tranche pas l'écart : la ligne ne porte que le fait établi par le code (`SessionOrigin`, ou
`Correlation` et `SuccessfulLogins`), et c'est elle qui part au modèle, ces champs compris (le
[modèle de menace](design/modele-de-menace.md), §4).

```mermaid
flowchart LR
    R["lignes d'une règle<br/>routées vers leur VM"] --> C{"corrélation<br/>par le code"}
    SY[("Syslog auth, authpriv de la VM<br/>7 jours, ou la fenêtre<br/>de la règle pour le brute force")] --> C
    SRC[("source hors de la VM<br/>Bastion ou flux, COR2")] -.-> C
    C -->|"shell root d'un admin attendu,<br/>toutes ses sessions d'une origine déclarée"| OK["écarté, journalisé"]
    C -->|"origine inconnue, non suivie,<br/>hors des origines, lecture coupée"| CARD["carte : SessionOrigin"]
    C -->|"brute force puis connexion<br/>réussie de la même adresse"| CRIT["signal critique :<br/>Correlation, SuccessfulLogins"]
    classDef blue fill:#2f6fd6,stroke:#1d4a9a,color:#ffffff
    classDef guard fill:#f2b33d,stroke:#b07a12,color:#2b1d00
    classDef warn fill:#fbe3e3,stroke:#d64545,color:#7a1f1f
    classDef human fill:#2e9e6a,stroke:#1d6b47,color:#ffffff
    classDef data fill:#e9edf3,stroke:#8a96a8,color:#18212b
    class R blue
    class C guard
    class CARD,CRIT warn
    class OK human
    class SY,SRC data
```

- **Deux usages** : qualifier le shell root d'un administrateur attendu par l'origine de sa session
  SSH (ADM1), et marquer un brute force SSH suivi d'une connexion réussie de la même adresse.
- **Inconnu, donc carte** (A0) : une requête qui échoue, une lecture coupée, une ligne qui ne nomme
  pas sa VM, aucune session trouvée, le plafond de requêtes atteint — le shell root reste une carte,
  qui dit pourquoi. Une commande sensible reste une carte, quelle que soit l'origine.
- **L'origine** est lue dans la VM ; avec une source déclarée (`expected_sudo.origin_proof`,
  COR2), chaque session doit avoir sa trace hors de la VM. auditd (AUD1) ajoute les commandes d'un
  shell root. Ce qu'elle lit, ses limites : [`design/correlation.md`](design/correlation.md).

## Le graphe de décision

```mermaid
flowchart LR
    LC["load_context"] -->|"tout autre<br/>événement"| PD["poll_detection"]
    LC -->|"detection_missed"| PDR["propose_detection_rule"]
    PD --> CF["confirm_facts"]
    CF --> INV["investigate"]
    INV -->|"GLORFINDEL_ENQUIRY : fixed (le défaut du code) ;<br/>loop : la boucle de l'enquête, dans investigate<br/>(en service sur Imladris à la 1.0)"| DEC["decide"]
    DEC -->|"action autonome<br/>autorisée"| EX["execute_action"]
    DEC -->|"retenue, identité,<br/>approbation, inconnue"| ESC["escalate_to_human"]
    EX -->|"écrite"| VA["verify_action"]
    EX -->|"write_blocked,<br/>action_failed"| ESC
    VA -->|"vérifiée, ou<br/>rien à relire"| SC["store_cycle"]
    VA -->|"non vérifiée"| ESC
    PDR -->|"proposition,<br/>détection bloquée"| ESC
    PDR -->|"faux négatif écarté"| SC
    ESC --> SC
    classDef blue fill:#2f6fd6,stroke:#1d4a9a,color:#ffffff
    classDef guard fill:#f2b33d,stroke:#b07a12,color:#2b1d00
    classDef warn fill:#fbe3e3,stroke:#d64545,color:#7a1f1f
    class LC,PD,CF,INV,DEC,EX,SC,PDR blue
    class VA guard
    class ESC warn
```

La boucle de l'enquête est une fonction, pas un nœud (décision de Jonathan du 23/11) : `investigate`
l'appelle quand l'interrupteur dit `loop` (ENQ5b, « L'enquête en production », ci-dessous) ; le graphe ne
change pas.

Toute exception d'un cycle finit en escalade (`action_failed`, `cycle_failed`), jamais en
ligne de console : une menace détectée n'est pas perdue parce qu'un appel a échoué. Plus
largement, une dépendance qui tombe (modèle, API du cloud, télémétrie, configuration) fait
échouer Glorfindel **fermé** : rien de disruptif ne part seul (G2,
[`glorfindel.md`](glorfindel.md), « Pannes des dépendances »).

## L'enquête, et son catalogue de lectures

`investigate` lit avant `decide`. Depuis ENQ2, ses lectures viennent d'un **catalogue fermé**
(`glorfindel/enquiry/catalog.py`) : chaque lecture a son identifiant, sa phrase pour le modèle, sa
requête, ses paramètres remplis par le code (chacun déclaré avec sa vérification, que l'enquête
applique), sa fenêtre, sa latence déclarée, son auteur et ce qu'elle sait dire sous Linux et sous
Windows. La fenêtre est celle de la requête : son `ago()`, compté depuis l'heure de la lecture, pas
depuis celle du signal ; l'ancrage sur le signal est codé dans le lecteur de la boucle (ENQ5a, au
harnais et à la capture ; la watch à ENQ5b).
L'aiguillage reste celui d'avant
(`glorfindel/enquiry/fixed.py`) : les colonnes de la ligne choisissent les lectures. Le message au
modèle est le même, à l'octet (`tests/unit/test_enquiry_catalog.py`).

```mermaid
flowchart LR
    ROW["la ligne détectée,<br/>ses colonnes"] --> SEL["l'aiguillage d'avant<br/>fixed.selection"]
    CAT[("le catalogue :<br/>six lectures")] --> SEL
    REG[("la VM du registre,<br/>jamais le Computer")] --> RUN
    SEL --> RUN{"chaque valeur<br/>vérifiée par son paramètre,<br/>en littéral KQL,<br/>bornée par _ResourceId"}
    RUN --> ST["une lecture,<br/>un état parmi sept"]
    ST -->|"ses lignes,<br/>sinon []"| MSG["investigative_context :<br/>ce que lit le modèle"]
    ST -->|"echec, refusee"| GAP["telemetry_gaps :<br/>la garde de télémétrie"]
    classDef blue fill:#2f6fd6,stroke:#1d4a9a,color:#ffffff
    classDef guard fill:#f2b33d,stroke:#b07a12,color:#2b1d00
    classDef data fill:#e9edf3,stroke:#8a96a8,color:#18212b
    class ROW,SEL,ST,MSG blue
    class RUN,GAP guard
    class CAT,REG data
```

- **Les sept états**, jamais confondus : `lignes`, `vide`, `sans_objet` (le compteur `Process` sous
  Linux), `en_attente`, `echec`, `refusee`, `non_permise`. Ce que voit le modèle ne change pas : les
  lignes, ou `[]`. La garde ne compte que ce qu'elle comptait (un échec, une lecture non lancée).
- **La suite** (la 0.7) : le modèle choisit ses lectures dans ce catalogue, au harnais d'abord (la
  boucle, ENQ4, ci-dessous) ; en production, sur une fenêtre ancrée sur l'heure du signal, et les
  états lui seront dits (ENQ5). La conception : [`design/enquete-raisonnee.md`](design/enquete-raisonnee.md),
  §4 et §13.

**La base, à côté du catalogue (ENQ3).** Une fiche par technique, ses hypothèses, leurs états et leur
effet (`glorfindel/enquiry/knowledge.py`). La graine est dans l'image, relue en PR
(`glorfindel/enquiry/fiches/T1486.yaml`, la première) ; validée sur le catalogue au chargement, une
fiche qui ne tient pas est refusée et dite, et sa règle garde l'enquête d'aujourd'hui. Les évolutions
vivent dans l'état de la watch (`~/.glorfindel/enquiry/knowledge.sqlite`), un magasin d'événements
ajoutés, jamais réécrits ; la watch seule l'écrit depuis ENQ6a (« La boucle d'apprentissage », ci-dessous).
ENQ4 lit la base au harnais, ENQ5b en production derrière son interrupteur — la graine seule, montrée au
modèle.

```mermaid
flowchart LR
    CAT[("le catalogue :<br/>six lectures")] --> VAL
    SEED[("la graine, dans l'image :<br/>fiches/T1486.yaml")] --> VAL{"le validateur :<br/>refusée et dite,<br/>jamais une base vide"}
    VAL --> BASE["la base :<br/>une fiche par technique"]
    STORE[("l'état de la watch :<br/>enquiry/knowledge.sqlite,<br/>vide, jamais réécrit")] --> BASE
    BASE -.->|"aucun lecteur :<br/>ENQ4 au harnais,<br/>ENQ5 derrière un interrupteur"| INV["investigate, decide"]
    classDef blue fill:#2f6fd6,stroke:#1d4a9a,color:#ffffff
    classDef guard fill:#f2b33d,stroke:#b07a12,color:#2b1d00
    classDef data fill:#e9edf3,stroke:#8a96a8,color:#18212b
    class BASE,INV blue
    class VAL guard
    class CAT,SEED,STORE data
```

- **Les poids et l'asymétrie** sont des fonctions pures : le banc pèse plus que le verdict humain, le
  verdict plus que le dossier, le dossier plus que le modèle ; ce qui resserre s'applique seul, ce qui
  relâche attend un accord humain ; une hypothèse proposée n'est jamais montrée au modèle ; `effet` ne
  s'apprend pas. Le détail : [`raisonnement.md`](raisonnement.md) §10.1.

**La boucle, au labo (ENQ4).** Le modèle choisit ses lectures, `lire(id)`, puis conclut, `conclure()`
(`glorfindel/enquiry/loop.py`). C'est une boucle Python simple, pas un sous-graphe LangGraph : le
graphe ne change pas (décision de Jonathan du 23/11, à revoir sur la mesure de la séance de harnais).
**Elle ne tourne qu'au harnais** (`make llm-compare … ENQUETE=1`), sur des lectures enregistrées ; ni
le graphe, ni la watch, ni `investigate`, ni la CLI ne l'importent (un test). ENQ5 la portera en
production, derrière un interrupteur.

```mermaid
flowchart LR
    SIG["la détection,<br/>la VM du registre"] --> OBL{"les obligatoires<br/>de la fiche :<br/>par le code, d'abord"}
    FI[("la fiche,<br/>vue_modele")] --> MOD
    OBL --> MOD["le modèle :<br/>lire(id) ou conclure()"]
    REF[("la dernière enquête<br/>sur l'objet : datée,<br/>après les lectures du jour")] --> MOD
    MOD -->|"lire(id)"| GATE{"le code : N, T,<br/>la liste permise,<br/>la VM du registre"}
    GATE -->|"servie"| LEC["une lecture,<br/>un état parmi sept"]
    GATE -->|"au-delà, hors liste,<br/>annoncée"| NP["non_permise, sans_objet :<br/>jamais lue, jamais vide"]
    LEC --> MOD
    MOD -->|"conclure()"| VER{"les citations<br/>vérifiées par le code ;<br/>« comme d'habitude » :<br/>verdict humain, jamais grave"}
    VER --> OUT["l'enquête : ses lectures,<br/>ses hypothèses vérifiées"]
    OUT -.->|"au harnais seulement :<br/>decide d'aujourd'hui"| DEC["decide"]
    classDef blue fill:#2f6fd6,stroke:#1d4a9a,color:#ffffff
    classDef guard fill:#f2b33d,stroke:#b07a12,color:#2b1d00
    classDef data fill:#e9edf3,stroke:#8a96a8,color:#18212b
    class SIG,MOD,LEC,OUT,DEC,NP blue
    class OBL,GATE,VER guard
    class FI,REF data
```

- **Le code tient tout** : le budget N (4 lectures choisies), le délai T (30 s pour toute l'enquête,
  un vrai délai), les obligatoires, la liste permise (la fiche et le système), la VM du registre, la
  vérification des citations, la mémoire par objet (`glorfindel/enquiry/reference.py`). Le modèle ne
  donne qu'un identifiant.
- **ENQ5a** : les trois obligatoires de T1486 sont servies (`perf_minute_series` par KQL, les jobs et le
  journal d'activité du coffre par ARM, le code du dossier), chaque fenêtre ancrée sur l'heure du signal
  par le lecteur de la boucle (`glorfindel/enquiry/lecteur.py`) ; « en attente » se calcule sur ce que la
  source a ingéré, une obligatoire en attente est un trou, et les prédicats de T1486-H1 et H2 se
  calculent (`glorfindel/enquiry/predicats.py`). Toujours au labo : sur des lectures enregistrées, ou
  capturées au banc par l'opérateur (`scripts/capture_enquete.py`). Le détail :
  [`raisonnement.md`](raisonnement.md) §10.2, §10.3.

**L'enquête en production (ENQ5b), derrière `GLORFINDEL_ENQUIRY`, `fixed` par défaut.** `fixed` : l'aiguillage
d'aujourd'hui et `decide` d'aujourd'hui, à l'octet (un test sha256) ; aucun module de la boucle n'est chargé.
`loop` : `investigate` lance la boucle sur ce que la watch sait, puis `decide` lit l'enquête. Elle ne s'allume
sur Imladris qu'après le run de bout en bout de Jonathan. **En service à la 1.0, elle est allumée sur Imladris,
avec la mémoire par clés** (la décision de Jonathan du 02/12, ENQ7) ; le défaut du code reste `fixed`
([`operations.md`](operations.md), « Allumer pour de bon (1.0) »).

```mermaid
flowchart LR
    SW{"GLORFINDEL_ENQUIRY :<br/>fixed, loop ;<br/>autre : la watch ne démarre pas"} -->|"loop"| PROD
    REG[("la VM du registre ;<br/>son système, lu par la découverte<br/>dans son modèle (osType)")] --> PROD["production.py :<br/>la boucle dans la watch"]
    CFG[("le coffre<br/>de la configuration")] --> PROD
    MEMO[("la mémoire par objet :<br/>enquiry/references/,<br/>écrite par la watch, non lue<br/>sur une technique grave")] --> PROD
    PROD -->|"KQL : noté sur LOG_ANALYTICS ;<br/>coffre : pris sur ARM d'abord"| LEC["les lectures,<br/>un état parmi sept"]
    LEC --> GAPS{"les trous : ce que le code a lancé,<br/>en échec, refusé, ou obligatoire en attente"}
    LEC --> MSG["decide : la fiche, l'enquête,<br/>la dernière enquête sur l'objet ;<br/>le champ hypotheses"]
    MSG --> CHK{"les citations revues par le code ;<br/>le prédicat l'emporte"}
    GAPS --> GUARD{"la garde de télémétrie"}
    CHK --> FLOOR{"le plancher V-11 étendu :<br/>technique grave, rien qui contienne ;<br/>jamais exécuté"}
    GUARD --> FLOOR
    FLOOR --> CARD["la carte : les hypothèses,<br/>leur état, ce qui les a tranchées"]
    GATE{"la porte : les N + 1 tours<br/>réservés, puis comptés"} -.-> PROD
    classDef blue fill:#2f6fd6,stroke:#1d4a9a,color:#ffffff
    classDef guard fill:#f2b33d,stroke:#b07a12,color:#2b1d00
    classDef data fill:#e9edf3,stroke:#8a96a8,color:#18212b
    class PROD,LEC,MSG,CARD blue
    class SW,GAPS,CHK,GUARD,FLOOR,GATE guard
    class REG,CFG,MEMO data
```

- **Ce que le code tient, en plus d'ENQ4** : le système de la VM, lu une fois par la découverte dans le
  modèle de la VM (`DiscoveredAsset.os`), jamais dans `Heartbeat` ; les budgets des lectures ; les tours de
  l'enquête réservés à la porte (PRT1) et comptés sur le disjoncteur en dollars (PRT2) ; la mémoire par
  objet, lue pour son objet seul ; `heartbeat_gap` corrigée pour la boucle (sa fenêtre écrite, sa fin
  bornée par ce que la table a livré). La lecture « qui écrit » (WRT1) reste à mesurer, hors de la boucle.
- Le détail : [`raisonnement.md`](raisonnement.md) §10.4 ; l'interrupteur et le run de bout en bout :
  [`operations.md`](operations.md), « L'enquête en production ».

**La boucle d'apprentissage, sa part humaine (ENQ6a, #1312).** La base apprend de ce qui s'est passé, et le
montre **à l'humain seul** : le modèle voit toujours la graine (un test fige son message à l'octet, la base
ayant appris). La watch seule écrit le magasin, des événements ajoutés et jamais réécrits ; la console le
lit en lecture seule. Ce qui relâche est proposé, par deux chemins ; ce qui resserre s'applique seul.

```mermaid
flowchart LR
    CYC["store_cycle : l'enquête du cycle"] -->|"les citations du modèle (0,1) ;<br/>les verdicts du code,<br/>par l'auteur de leurs lectures (0,5 / 0,2)"| EVT
    HV["la console, le bot :<br/>un verdict par hypothèse"] -->|"la route des verdicts,<br/>jamais Azure"| CARDS[("les cartes :<br/>escalations.jsonl")]
    CARDS -->|"la passe d'entretien :<br/>le verdict humain (0,8)"| EVT
    VP1["un exercice, son verdict proposé<br/>confirmé (VP1)"] -->|"le banc (1,0) :<br/>la vérité, l'attaque déclarée"| EVT
    DOS[("le dossier : F1a,<br/>le job du coffre")] -->|"un fait, par son auteur"| EVT
    EVT[("knowledge.sqlite :<br/>ajouté, jamais réécrit")] --> RU{"les règles :<br/>un état ne change que<br/>par le banc ou un humain"}
    SEED[("la graine")] --> RU
    RU --> HUM["l'humain : la carte, la console<br/>(les états appris)"]
    RU -->|"ce qui relâche, général :<br/>le banc"| PR["le texte d'une PR<br/>sur la graine,<br/>jamais poussée"]
    RU -->|"ce qui relâche, propre<br/>à l'environnement"| LAY["une carte de la couche du client :<br/>une VM, une règle, une hypothèse,<br/>une échéance (30 jours au plus)"]
    SEED --> MOD["le modèle : la graine seule,<br/>GLORFINDEL_ENQUIRY_LEARNED éteint (le défaut)"]
    RU -->|"allumé (ENQ6b) : l'état appris,<br/>une ligne du banc et des verdicts,<br/>lus une fois par cycle"| MOD
    LAY -->|"acceptée, en vigueur :<br/>cette VM, cette règle, datée"| MOD
    classDef blue fill:#2f6fd6,stroke:#1d4a9a,color:#ffffff
    classDef guard fill:#f2b33d,stroke:#b07a12,color:#2b1d00
    classDef data fill:#e9edf3,stroke:#8a96a8,color:#18212b
    class CYC,HV,VP1,HUM,PR,LAY,MOD blue
    class RU guard
    class CARDS,DOS,EVT,SEED data
```

- **La part du modèle (ENQ6b, #1349), derrière `GLORFINDEL_ENQUIRY_LEARNED`, éteint par défaut** : éteint, le
  modèle voit la graine, à l'octet, et rien du magasin n'est lu ; allumé (en `loop` seulement), la base est lue
  une fois par cycle (`glorfindel/enquiry/appris_modele.py`), et les tours de l'enquête comme `decide` voient la
  même fiche : l'état appris de chaque hypothèse, une ligne du banc et des verdicts humains (leur nombre, leur
  dernière date ; jamais un poids, rien du modèle, de l'invité ni du dossier), la couche du client acceptée pour
  cette VM et cette règle. Allumé après la séance du harnais et le run de bout en bout de Jonathan
  ([`raisonnement.md`](raisonnement.md) §10.6).
- **Ce qui n'apprend jamais** : un exercice n'apprend pas « c'est un exercice » (sa carte jugée à la main
  n'enseigne rien de son verdict de carte ; le banc, c'est le verdict proposé confirmé, et sa vérité est
  l'attaque déclarée) ; un fait de l'invité, le modèle ou un verdict du code sur les lignes de l'invité ne
  changent jamais un état ; un verdict ne porte jamais d'accord ; une technique grave n'est jamais relâchée
  (le plancher V-11 étendu ne lit ni la base ni la couche du client).
- Le détail : [`raisonnement.md`](raisonnement.md) §10.5 ; la conception :
  [`design/enquete-raisonnee.md`](design/enquete-raisonnee.md) §3.3, §3.4, §8.

## La place du modèle

Un LLM intervient en quatre endroits de la boucle, et chacun ne fait que proposer : le plan d'une
campagne (facultatif), la décision de Glorfindel, l'écriture d'une règle, l'IA d'analyse (le rapport
et le tri) ; la mémoire n'a qu'un modèle d'embedding, local — et aucun quand l'interrupteur de MEM2
l'allume par clés (`GLORFINDEL_MEMORY=cles` : éteint par défaut, allumé sur Imladris à la 1.0, ENQ7). Le reste est du code : la détection,
la corrélation, l'enquête, les gardes, l'action, la vérification, la vérification des citations.

```mermaid
flowchart LR
    subgraph AN["Annatar"]
        PL["planificateur<br/>de campagne, facultatif"]
        SY["scénario,<br/>matérialisé par le code"]
    end
    subgraph GL["Glorfindel"]
        DT["détection, corrélation,<br/>enquête"]
        DE["decide"]
        GA{"gardes, mode,<br/>accord des tirages"}
        AC["action,<br/>vérification"]
        AU["écriture d'une règle"]
        ME[("mémoire par distance<br/>embedding local, le défaut du code")]
        MK[("mémoire par clés<br/>SQLite, MEM2 ; éteinte par défaut,<br/>allumée sur Imladris à la 1.0")]
        CV[("verdicts des cartes<br/>MEM2b")]
    end
    subgraph IA["IA d'analyse"]
        RE["rapport IA0,<br/>tri IA1"]
        VE{"vérification<br/>des citations"}
    end
    HU["un humain<br/>approuve"]
    PL --> SY --> DT --> DE --> GA --> AC
    GA -->|"retenue"| HU
    DT -->|"détection manquée"| AU --> HU
    ME -.->|"précédents,<br/>aucun sur une technique grave"| DE
    MK -.->|"les mêmes, si GLORFINDEL_MEMORY=cles"| DE
    CV -.->|"le verdict de chaque précédent"| MK
    MK -.->|"ne s'ouvre pas : repli dit fort"| ME
    AC --> RE --> VE --> HU
    classDef red fill:#d64545,stroke:#9a2f2f,color:#ffffff
    classDef blue fill:#2f6fd6,stroke:#1d4a9a,color:#ffffff
    classDef guard fill:#f2b33d,stroke:#b07a12,color:#2b1d00
    classDef go fill:#2e9e6a,stroke:#1d6b47,color:#ffffff
    classDef model fill:#0f8b8d,stroke:#0a5f60,color:#ffffff
    class SY red
    class DT,AC blue
    class GA,VE guard
    class HU go
    class PL,DE,AU,RE,ME model
    classDef data fill:#e8e8e8,stroke:#9a9a9a,color:#2b2b2b
    class MK,CV data
```

**La mémoire des précédents** (MEM2, [`design/memoire.md`](design/memoire.md) §8) : derrière un
interrupteur de la watch, `GLORFINDEL_MEMORY`. Éteint (le défaut, vide ou `distance`), la mémoire par
distance d'aujourd'hui (ChromaDB, `~/.glorfindel/cycles`), et le message au modèle reste le même à
l'octet ; allumé (`cles`), une table SQLite que seule la watch monte (`~/.eregion/watch-memory`), lue
par la règle, la VM, la technique, puis la date. Une valeur inconnue garde la première, et le dit.
Allumée, chaque précédent dit le verdict humain de sa carte, ou « non jugé », et un précédent jugé passe
d'abord à clés égales ; la mémoire par clés qui ne s'ouvre pas laisse la distance à sa place, dite à la
bannière et par une carte (MEM2b, [`design/memoire.md`](design/memoire.md) §9.5). **Sur une technique
grave, et à la levée après un restore, aucune des deux n'est interrogée** ; sur une technique grave, la dernière
enquête sur l'objet n'est pas lue non plus : le modèle juge sur le signal et l'état de la VM (PCG1, #2201 ;
[`raisonnement.md`](raisonnement.md) §6).

Ce que chaque modèle lit et rend, ce que le code vérifie derrière lui, les modèles par défaut, les
tirages, le harnais et ce qui part chez le fournisseur : [`raisonnement.md`](raisonnement.md).

## Les gardes qui encadrent le LLM

Le LLM propose ; une suite de gardes déterministes décide si l'action part seule. Une action
destructive n'est jamais autonome, quel que soit le mode. Chaque garde qui retient une action
autonome donne son propre type d'escalade, que la console affiche. Une VM retenue parce
qu'elle n'est pas prête reçoit en plus, du contrôle de préparation, une carte `readiness_hold`.
Leur ordre et ce que chacune lit sont dans une seule table, `glorfindel/guards.py` (POL1), que
lisent la décision, les tirages, la probation, le chemin du code, l'approbation et la watch qui
rejoue un geste : le schéma de la table est dans [`raisonnement.md`](raisonnement.md), §2.3.

```mermaid
flowchart LR
    LLM["Réponse du LLM<br/>tool call"] --> P{"décision<br/>lisible ?"}
    P -->|non| E0["escalade forcée"]
    P -->|oui| K{"quelle<br/>action ?"}
    K -->|"destructive<br/>restore, delete…"| E7["destructive_action<br/>jamais autonome"]
    K -->|"inconnue"| E1["proposed_action"]
    K -->|"autonome"| X{"implémentée ?"}
    X -->|non| E1
    X -->|oui| C{"confiance<br/>≥ 0,7 ?"}
    C -->|non| E2["low_confidence"]
    C -->|oui| S{"isoler, bloquer :<br/>signal caractérisé ?"}
    S -->|non| E3["uncharacterized_signal"]
    S -->|oui| CO{"isoler, bloquer :<br/>une ligne que la VM écrit<br/>prouvée par une autre source,<br/>pour cette VM et cette adresse ?"}
    CO -->|"pas encore, illisible,<br/>aucune source"| ECP["corroboration_pending<br/>(SEC-A3b, un clic)"]
    CO -->|"une source dit non,<br/>une autre cible"| ECR["uncorroborated_signal<br/>(jamais en un clic)"]
    ECP -.->|"pas encore : l'attente,<br/>au plus wait_s (SEC-A3c)"| W{"la preuve<br/>avant l'échéance ?"}
    W -.->|"oui : un second signal,<br/>classe basse, tout le chemin"| LLM
    W -.->|"non"| ECR
    CO -->|"oui, ou aucune<br/>preuve requise"| A{"isoler, bloquer :<br/>attribué à cette VM ?"}
    A -->|non| E4["unattributed_signal"]
    A -->|oui| T{"isoler, bloquer :<br/>télémétrie lue ?"}
    T -->|"requête d'enquête<br/>en échec"| E8["telemetry_gap"]
    T -->|oui| R{"lever : un recovery_complete<br/>émis par Glorfindel,<br/>neutralisation prouvée ?"}
    R -->|non| E5["release_hold"]
    R -->|oui| M{"mode effectif<br/>de la VM"}
    M -->|"human_only, ou VM<br/>pas encore prête"| E6["mode_hold"]
    M -->|"non_disruptive"| D{"isoler, bloquer :<br/>les tirages s'accordent ?"}
    D -->|non| E9["unstable_decision"]
    D -->|oui| B{"isoler, bloquer :<br/>moins de 5 partis seuls<br/>en 15 min, sur le parc ?"}
    B -->|"non : sauté"| E11["action_breaker<br/>c'est réel ?"]
    B -->|oui| GO(("exécuter"))
    GO -.->|"instantané seul,<br/>détection caractérisée"| E10["uncontained_detection<br/>carte sans action"]
    classDef blue fill:#2f6fd6,stroke:#1d4a9a,color:#ffffff
    classDef guard fill:#f2b33d,stroke:#b07a12,color:#2b1d00
    classDef warn fill:#fbe3e3,stroke:#d64545,color:#7a1f1f
    classDef go fill:#2e9e6a,stroke:#1d6b47,color:#ffffff
    class LLM blue
    class P,K,X,C,S,A,T,R,M,D,B,W guard
    class E0,E1,E2,E3,E4,E5,E6,E7,E8,E9,E10,E11 warn
    class GO go
```

**L'attente de la preuve** (SEC-A3c, `glorfindel/corroboration_wait.py`) : une carte `corroboration_pending`
sur une preuve qui peut encore venir attend, au plus le `wait_s` de sa source. La preuve à temps fait un second
signal au plus par (VM, règle, adresse), qui repasse par le modèle et toutes les gardes ; l'échéance passée, la
carte devient `uncorroborated_signal`. Une carte qu'un humain a prise avant annule l'attente
([`glorfindel.md`](glorfindel.md), « Attendre la preuve »).

**Le disjoncteur des actions** (DJA1, `glorfindel/action_breaker.py`) : la dernière garde sur ce qui part
seul. Au-delà de 5 isolements ou blocages autonomes en 15 minutes, sur tout le parc, objets critiques
compris, chaque nouveau devient une carte `action_breaker` (« c'est réel ? »), une alerte critique part ;
l'instantané part toujours seul. Le réel et les exercices ont chacun leur compte. L'approuver rend
l'autonomie à son incident seul (la règle et la source) ; il se réarme 15 minutes après le déclenchement,
et resaute avec une nouvelle alerte si ça tire encore ([`glorfindel.md`](glorfindel.md)).

Le mode configuré n'est qu'une intention : une VM ne devient autonome qu'une fois contrôlée
**prête** (droits, préséance des règles, coupure des sessions possible), ou après que ses
réserves ont été montrées et acceptées.

```mermaid
flowchart LR
    J["la décision,<br/>telle que les gardes<br/>l'ont jugée"] --> FL{"plancher B3a, en dernier :<br/>brute force réussi et root<br/>confirmés sur la VM ?"}
    FL -->|"non, ou la décision<br/>isole déjà"| KEEP["la décision<br/>telle que jugée"]
    FL -->|"oui, la détection<br/>ne nomme pas la VM"| ATT["la carte de l'attribution,<br/>rien en un clic"]
    FL -->|"oui, l'action du modèle<br/>part seule"| APART["elle part comme jugée ;<br/>une carte à part<br/>propose isolate_vm"]
    FL -->|"oui, sinon"| FLOOR["floor_proposal :<br/>isolate_vm proposée,<br/>jamais exécutée,<br/>quel que soit le mode"]
    classDef blue fill:#2f6fd6,stroke:#1d4a9a,color:#ffffff
    classDef guard fill:#f2b33d,stroke:#b07a12,color:#2b1d00
    classDef warn fill:#fbe3e3,stroke:#d64545,color:#7a1f1f
    classDef go fill:#2e9e6a,stroke:#1d6b47,color:#ffffff
    class J blue
    class FL guard
    class ATT,APART,FLOOR warn
    class KEEP go
```

**Le plancher B3a, appliqué en dernier** (`glorfindel/agent.py`, `_root_compromise_floor`, après la
table des gardes ; SEC-E, #846) : il ne joue que sur une détection, quand la corrélation a confirmé
sur la VM — par cette détection ou par celles que son incident garde — un brute force SSH suivi
d'une connexion réussie et une élévation vers root. Il ne lance jamais l'isolement, quel que soit le
mode (décision du 15/11) : il le propose à un humain. Si l'action du modèle part seule (autonome, que
rien n'a retenue), elle part comme ses gardes l'ont jugée, et une carte à part propose `isolate_vm`.
Sinon, la carte de la décision devient celle du plancher (`floor_proposal`) : elle propose
`isolate_vm` à la place du choix du modèle, nommé avec sa confiance ; une action qui demande un
humain (un restore…) n'est pas perdue, sa raison la dit (`displaced`). Une décision illisible reste
une escalade forcée, qui propose alors `isolate_vm`. Sur une détection qui ne nomme pas la VM, la
carte reste celle de l'attribution : rien ne s'y approuve en un clic. Les gardes, et l'accord des
tirages, jugent le choix du modèle, jamais une action élevée par le plancher. Après lui viennent la
carte du plafond de la règle (RDW1), le plancher des techniques graves de l'enquête (ENQ5b) et la carte d'une
détection qu'un instantané seul contient (V-11), une seule carte en tout. Le chemin du code, quand le
modèle n'est pas appelé (`glorfindel/model_budget.py`), applique le même plancher, sauf sur une levée
ou un signal ordinaire. Ces deux faits
sont lus dans des lignes Syslog que la VM écrit : ce qui reste ouvert, et ce qui est planifié, est
au [modèle de menace](design/modele-de-menace.md), §4.

## La vie d'une isolation

```mermaid
stateDiagram-v2
    state "Libre" as Free
    state "En quarantaine" as Q
    state "Isolée par règles" as Rules
    state "Partielle" as Partial
    state "Levée en cours" as Releasing
    state "Levée partielle" as RelPartial

    [*] --> Free
    Free --> Q: isolate_vm
    Free --> Rules: isolate_vm, échange refusé
    Free --> Partial: isolate_vm, une carte échoue
    Q --> Releasing: release_isolation
    Rules --> Releasing: release_isolation
    Partial --> Releasing: release_isolation
    Releasing --> Free: released, relu sur Azure
    Releasing --> RelPartial: release_partial
    RelPartial --> Releasing: l'opérateur corrige
    Q --> Q: réaffirmation
    Rules --> Rules: réaffirmation
    classDef human fill:#2e9e6a,stroke:#1d6b47,color:#ffffff
    classDef blue fill:#2f6fd6,stroke:#1d4a9a,color:#ffffff
    classDef guard fill:#f2b33d,stroke:#b07a12,color:#2b1d00
    classDef warn fill:#fbe3e3,stroke:#d64545,color:#7a1f1f
    class Free human
    class Q,Rules blue
    class Releasing guard
    class Partial,RelPartial warn
```

- **Partielle** : une carte a échoué ; ce qui est posé reste posé et enregistré.
  **Levée en cours** : l'intention est notée (`releasing_at`) avant de toucher Azure.
  **Levée partielle** : quelque chose n'a pas pu être défait ou vérifié ; l'état est gardé.
- **Quarantaine** : chaque carte porte, le temps de l'isolation, le NSG de quarantaine de
  Glorfindel à la place du sien. Le NSG du client reste intact et revient à la levée.
  L'original est noté dans l'état **et** en tag sur le NSG de quarantaine, pour qu'une levée
  sans état sache quoi remettre ; s'il est inconnu, la carte reste en quarantaine et la levée
  le dit. Le NSG de quarantaine refuse aussi le DNS et l'IMDS d'Azure.
- **Par règles** (repli quand une politique ou les droits refusent l'échange) : un deny entrant
  et sortant qui vise toujours les IP de la carte, sur le NSG de la carte, ou sur celui du
  subnet si une allow du client passe avant. Ce repli ne peut pas refuser le DNS et l'IMDS à
  une seule VM : il le déclare (`platform_open`).
- **La levée balaie toujours** : elle défait ce que l'état connaît, puis relit chaque carte et
  retire ce que l'état ignore (crash, réponse perdue, ancienne adresse d'une carte).
- **Qui lève** : une seule règle, pour tous les chemins (LEV3, #690 ; `glorfindel/response/lift.py`).
  Après un restore, elle lit, dans l'ordre, et s'arrête au premier cas qui s'applique : un fait de
  REC1 manquant (retenue) ; une détection sur la VM après le restore (retenue, levée par un humain
  seul) ; la VM marquée pour une levée humaine, ou une retenue posée (retenue) ; un exercice prouvé,
  en zone `bench` ou `twin` (levée sans probation) ; la porte non prouvée fermée — un tiers a agi sur
  la VM et ses droits sont lus tenus, ou illisibles (retenue, relue à chaque passe) ; une
  réinfection pendant une probation (retenue) ; la règle des ports à poser et pas posée (retenue) ;
  sinon, la levée, puis la probation (LEV4). Aucun verdict avant la fin du job plus 900 s
  (`log_settle_s`) : le journal d'activité est en retard. La règle donne le verdict ; le mode décide
  qui le porte : la watch seule en `non_disruptive`, un humain en `human_only`. Le verdict est noté à
  côté du signal, jamais dedans : le modèle ne le voit pas (`glorfindel/recovery_watch.py`). Un
  humain qui lève (la CLI, la console, le bot) passe par la même règle (`glorfindel/human_lift.py`) :
  il lit lui-même le restore sur le cloud ; ce qu'il ne lit pas en entier lève en probation ; une VM
  prouvée supprimée lève sans probation (ISO23b, #1833). Les faits de la porte (LEV2) sont aussi
  montrés sur la carte d'isolement : [`design/levee-probation.md`](design/levee-probation.md).

## La réaffirmation

Toutes les 60 secondes, le watch relit sur Azure chaque isolation et chaque blocage
enregistrés, sous le verrou de la VM.

```mermaid
sequenceDiagram
    participant W as watch, toutes les 60 s
    participant L as verrou de la VM
    participant S as état local
    participant A as Azure
    W->>L: prendre, 30 s au plus
    W->>S: relire l'état
    alt levée en cours, partielle ou en échec
        W-->>W: rien, c'est à l'opération en cours
    else
        W->>A: vérifier, règles lues par leur contenu
        alt en place
            W->>S: verified_at
        else disparue
            alt human_only
                W-->>W: une alerte par disparition
            else première fois
                W->>A: réappliquer une fois
                W-->>W: alerte « reposée »
            else de nouveau
                W-->>W: alerte seule, sans se battre
            end
        end
    end
    W->>L: rendre
```

Une isolation retirée par un `terraform apply` ou à la main est reposée une fois, puis
Glorfindel alerte sans insister : il ne se bat pas contre un pipeline ou une décision humaine.

## La clé de la watch et la file d'actions signée

La watch tient une paire Ed25519 que seul son service monte (`~/.eregion/watch-key/`, jamais sous
`~/.glorfindel` ni sous `runs/` ; `eregion_core/watch_key.py`). Une clé, trois usages, chacun signé
sous son propre domaine : un battement ne se lit jamais comme une détection, ni comme une pièce de
la file, ni l'inverse.

```mermaid
flowchart LR
    subgraph Watch["watch"]
        WK[("clé Ed25519<br/>~/.eregion/watch-key")]
    end
    subgraph Front["console, bot"]
        SK[("clé du service<br/>~/.eregion/console, ~/.eregion/bot")]
    end
    WK -->|"eregion.watch-beat/1"| HB[("battement<br/>injecteurs, canal retour")]
    WK -->|"eregion.watch-detection/1"| DET[("détection d'un run<br/>canal retour")]
    WK -->|"eregion.action-queue/1"| PROP[("proposition d'une carte,<br/>reçu, statut")]
    HB & DET --> INJ{"injecteur : clé épinglée<br/>EREGION_WATCH_KEY"}
    INJ -->|"tient"| ACT["agit (V1) ;<br/>compte la détection"]
    INJ -->|"ne tient pas"| REF["refus avant tout appel ;<br/>run unknown, jamais missed"]
    SK -->|"eregion.action-request/1"| REQ[("demande<br/>runs/console/queue/, runs/bot/queue/")]
    REQ --> WV{"watch : clé épinglée EREGION_QUEUE_KEYS,<br/>fraîcheur, nonce, verbe du service,<br/>proposition signée, gardes rejouées"}
    PROP --> WV
    WV -->|"tient"| EXE["exécute sous le verrou de la VM,<br/>reçu signé"]
    WV -->|"ne tient pas"| CRIT["reçu refused ;<br/>carte critique pour un refus grave,<br/>une par service et par heure au plus"]
    classDef blue fill:#2f6fd6,stroke:#1d4a9a,color:#ffffff
    classDef guard fill:#f2b33d,stroke:#b07a12,color:#2b1d00
    classDef warn fill:#fbe3e3,stroke:#d64545,color:#7a1f1f
    classDef human fill:#2e9e6a,stroke:#1d6b47,color:#ffffff
    classDef red fill:#d64545,stroke:#9e2a2a,color:#ffffff
    classDef data fill:#e9edf3,stroke:#8a96a8,color:#18212b
    class WK,SK,HB,DET,PROP,REQ data
    class INJ,WV guard
    class ACT red
    class EXE blue
    class REF,CRIT warn
    style Watch fill:#eaf1fd,stroke:#2f6fd6,color:#1d4a9a
    style Front fill:#eef8f2,stroke:#2e9e6a,color:#1d6b47
```

- **Le battement** (SEC19) : la garde « jamais sans Glorfindel » ne croit qu'un battement signé par
  la clé que l'injecteur épingle de son côté (`EREGION_WATCH_KEY`, jamais lue dans le canal), dont
  le compteur monte. Il porte le périmètre de la watch, et la liste des détections qu'il couvre
  (SEC21b).
- **Les détections** (SEC21) : un injecteur ne compte une détection pour « vue » que signée par la
  clé épinglée, pour son run et son signal. Un `missed` ne se conclut que sur un battement signé ;
  sinon, le run est `unknown`. Détail : [`design/watch-key.md`](design/watch-key.md).
- **La file d'actions signée** (FS1a à FS1c ; le défaut depuis FSD1 ; le seul chemin de la console et du bot depuis FS1e, `EREGION_ACTION_QUEUE=0` l'éteint et refuse leurs gestes ; le mode par la file depuis FS1f, l'état local depuis FS1i) :
  la console et le bot déposent une demande signée par la clé de leur service, chacun dans son
  répertoire de `runs/` ; la watch la vérifie avant tout appel au cloud (la clé épinglée de ce
  répertoire, `EREGION_QUEUE_KEYS`, dans son seul environnement ; la fraîcheur ; le nonce ; un verbe
  d'une liste fermée, permis à ce service ; une proposition qu'elle a elle-même signée sur la carte),
  rejoue les gardes du geste et exécute avec son propre code. Le reçu est signé par la watch. Le
  restore suit sa propre file, vers l'exécuteur de restore (FS1g en partie, TOT1 ; [plus
  haut](#processus-et-état-partagé)), la configuration la sienne (CFG5). Ce qui reste avant que
  seule la watch tienne le rôle d'écriture : la séparation des identités lectrices de la console et
  du bot (FS1d, fait en partie ; ses quatre questions tranchées le 07/12, trois pas encore codées), puis le
  retrait de leurs rôles, geste de Jonathan : [`design/file-actions-signee.md`](design/file-actions-signee.md),
  §13, et le [modèle de menace](design/modele-de-menace.md), §5.

## Les identités

Chaque service a l'identité de ce que son code appelle ; sur Imladris, la watch, la console et le bot
partagent celle de la VM (le [modèle de menace](design/modele-de-menace.md), §5).

**La carte complète** (IDM1, #687) — chaque identité d'Azure, d'Entra ID, de GitHub, de Discord, du poste et
du téléphone, où vit son secret, ses droits, ce qu'elle ne peut pas, sa rotation, et les schémas de
leurs liens : [`design/identites.md`](design/identites.md). Un test la tient aux déclarations du dépôt.

| Identité | Ce qu'elle tient | Ce qu'elle ne tient jamais |
|---|---|---|
| la watch | la lecture des journaux, la réponse sur les groupes inscrits ; Microsoft Graph en lecture (IR1a, quatre permissions à poser à la main, pas encore posées, `docs/operations.md`) | une écriture sur Entra ID, le restore |
| la console, le bot | une demande signée, que la watch juge et exécute (la file, le défaut depuis FSD1) ; leur identité d'écriture tant que ses rôles ne sont pas retirés (FS1d, geste de Jonathan ; sur Imladris, celle de la VM) | le restore depuis leur conteneur (refusé, FS1i, FS1j : il passe par l'exécuteur de restore ou par la CLI du poste) ; l'écriture de `~/.glorfindel` dans leur conteneur ; le bot : la coupure des sessions (il n'isole pas) |
| l'exécuteur de restore (FS1g, TOT1) | sa propre application, un certificat ; « Eregion Glorfindel Restore » et Reader sur le groupe du banc (et celui du coffre s'il est distinct), « Restore Neutralize » par VM de `restore_vms`, « Restore Staging » sur le seul compte de transit ; **désactivé par défaut** (`infra/glorfindel-host/restore_executor.tf`) | l'identité de la VM, un secret client, l'abonnement entier, un autre verbe que le restore |
| l'exécuteur d'identité (IR1b) | son application, deux permissions de Graph (`Application.ReadWrite.OwnedBy`, `User.RevokeSessions.All`) ; User Administrator sur la seule unité administrative du banc, Directory Readers au tenant, Attribute Assignment Reader sur l'ensemble d'attributs d'Eregion ; Log Analytics Reader sur le workspace ; **désactivé par défaut** | l'identité de la VM (son propre certificat seulement), un droit hors de son contrat |
| le tenant de test dédié (`infra/dir-tenant/`, TEN2b #857) | l'injecteur des techniques d'annuaire, natif à ce tenant seul : par défaut `Application.ReadWrite.OwnedBy` et `RoleManagement.ReadWrite.Directory` de Graph, un certificat public de 91 jours au plus ; derrière leurs drapeaux, éteints par défaut (IR1cc, #1602), `identity` (`Application.ReadWrite.OwnedBy`, Directory Readers, Log Analytics Reader sur le groupe du workspace d'audit) et le lecteur de la watch (`Application.Read.All` seule) ; la watch du tenant réel y lit le workspace d'audit par Lighthouse, Log Analytics Reader seul | le tenant réel : le module refuse de s'appliquer si le tenant dédié est le tenant réel, si la session `az` n'est pas celle du tenant dédié ou si l'abonnement n'en est pas |
| Orodruin | la lecture du groupe du banc, l'écriture sur chaque VM inscrite et chaque expérience ; Graph en lecture (IDI1), désactivé par défaut ; jamais l'identité d'un run Stratus : le détonateur, dans son bac à sable sans IMDS, échange l'assertion d'Orodruin contre l'identité fédérée de Stratus, sur l'abonnement dédié seul (R2b, R2c, STG1) | une écriture sur le groupe entier ; le jeton d'un run Stratus |

**Plusieurs abonnements** (MSUB1, en conception, tranchée le 25/11, MSUB1b) : aujourd'hui, chaque identité de Glorfindel agit dans l'abonnement de la watch seul. Pour une watch par client, une seule identité pour la watch, avec dans chaque abonnement ajouté les rôles qu'elle tient dans le sien, déclarés en Terraform, et un abonnement qui n'est en portée que déclaré et ses droits lus. Un abonnement en portée se traite comme celui de la watch : la console et le bot y écrivent comme dans le sien, et sur Imladris, où ils partagent l'identité de la VM, leur rayon s'étend à chaque abonnement en portée jusqu'à l'identité par conteneur ; rien ne s'écrit hors d'un abonnement en portée : [`design/watch-multi-abonnement.md`](design/watch-multi-abonnement.md).

**L'exécuteur d'identité** répondra à une identité volée d'Entra ID — retirer un identifiant ajouté,
désactiver puis réactiver un principal, révoquer des sessions —, toujours sur l'approbation d'un
humain, jamais seul ; la watch n'écrit jamais sur Entra ID. Son application est posée par
`infra/glorfindel-host/identity_executor.tf`, désactivée par défaut. Son contrat est lu à son
démarrage (`glorfindel/providers/azure/identity_contract.py`) : son jeton, puis ses droits relus
dans Graph contre une liste fermée ; tout droit de plus le rend passif, et passif, il refuse de
démarrer. Son premier verbe (IR1cf, `glorfindel/identity_executor.py`) : désactiver, dans le tenant de
test seul, le principal d'une application inscrite, puis le réactiver — sur une demande signée de la
console, la proposition signée de la watch et, pour l'aller, l'approbation de l'opérateur ; son registre
prend le verbe avant Graph, un verbe par carte et un par heure pour le tenant. Il tourne dans le
service `identity` du compose (profil `identity`, `EREGION_IDENTITY_QUEUE=1`), lancé derrière la sonde
du point de jeton (`glorfindel/token_point.py`), sur le réseau `notoken` que l'hôte coupe de l'IMDS ;
Docker ne le relance jamais seul. L'approbation de l'opérateur est signée par sa propre clé
(`eregion_core/operator_key.py`), tirée sur le poste et épinglée chez `identity` seul. Dans le tenant
de test, son application est posée par `infra/dir-tenant/` (`identity_enabled`, IR1cc), éteinte par
défaut. Conception : [`design/reponse-identite.md`](design/reponse-identite.md), §9.14.

## Vers la 0.3 : composants, vocabulaire et zones

Cette section décrit la cible de la huitième passe (13/10, voir [`ROADMAP.md`](../ROADMAP.md),
« Vers la 1.0 ») ; le code l'adopte lot par lot — l'inscription et la zone avec O0, l'expérience
avec E1, Orodruin avec O1, Gothmog avec G0. Les schémas ci-dessus décrivent le code d'aujourd'hui.

### Les composants

Glorfindel est le produit ; le reste est l'atelier qui l'éprouve.

| Composant | Rôle | Où | État |
|---|---|---|---|
| Glorfindel | détecter, enquêter, répondre ; son IA est l'IA sous test | `glorfindel/` | existe |
| Annatar | attaques : ses scénarios, et deux adaptateurs vers des bibliothèques publiques, appelées par identifiant — Atomic Red Team dans une VM (R1), Stratus Red Team sur le plan de contrôle Azure (R2a ; le binaire, construit sur le poste depuis le submodule épinglé, entre dans l'image d'Orodruin par `make orodruin-push-dev` seul, avec son SBOM et son scan, SBM1 ; pas encore prouvé au banc ; ci-dessous, « Stratus sur Orodruin ») | `annatar/`, interface d'injecteur dans `annatar/executors/`, adaptateurs dans `annatar/engines/` | existe, évolue |
| Gothmog | pannes déclarées en code, exécutées par un moteur public (Chaos Studio d'abord) | `gothmog/` ; l'expérience dans `infra/terraform/chaos.tf` | G0 ✅ (19/10, arrêt de VM mesuré sur le banc) |
| Orodruin | hôte d'exécution jetable des injecteurs : identité limitée, sortie réseau limitée, contrat vérifié au démarrage, arrêt d'urgence | `infra/orodruin/`, état Terraform séparé | O1 |
| Celebrimbor | construit et inscrit les cibles du banc | `infra/terraform/` | existe |
| Inscription et périmètre | un seul garde-fou de cible pour tout injecteur, présent ou futur | `eregion_core/inscription.py` | existe (O0) |
| Schéma d'expérience | une même description pour une technique et pour une panne | `schemas/`, `technique_catalog.yaml` | E1 |
| IA d'analyse | explique, trie, rapporte ; chaque affirmation cite son run ; n'écrit pas de règle, n'agit pas ; chaque proposition attend un humain | collection ChromaDB distincte, autre modèle, refusés s'ils sont ceux de Glorfindel (`analysis/separation.py`) ; tri `analysis/triage.py` | IA0, IA1 |

### Stratus sur Orodruin

Le moteur de plan de contrôle d'Annatar tourne sur Orodruin armé, en deux conteneurs de la même image
(détail : [`design/stratus-cible.md`](design/stratus-cible.md)) :

- **le moteur** (`ORO_RUN_ENGINE`, sur le bridge) relit la porte V1 avant chaque étape et seul dépose
  une demande de phase ; il ne lance pas le code tiers ;
- **le détonateur** (`ORO_RUN_DETONATOR`, `annatar/executors/stratus_detonator.py`) lance le binaire
  Stratus dans un **bac à sable** : le réseau `eregion-stratus-sandbox`, où l'IMDS est refusé, un
  environnement fermé et un fichier filtré d'`orodruin.env` (V31). Il agit sous l'**identité fédérée de
  Stratus**, obtenue en échange de l'assertion d'Orodruin lue sur l'hôte, jamais sous l'identité
  d'Orodruin (une technique d'annuaire : l'application native du tenant de test dédié, TEN2b) ; sans
  détonateur, rien ne part (STG1) ;
- **la boîte du run** (IPC1) : `~/.eregion-ipc/run.*`, en 700, hors de `~/runs`, montée dans ces deux
  conteneurs seuls, retirée à la sortie ; le détonateur ne joue que la suite `warmup`, `detonate`,
  `revert`, `cleanup` ;
- **le périmètre** (STS1) : la cible d'une technique est l'abonnement dédié
  (`EREGION_STRATUS_SUBSCRIPTION`), jamais celui du banc ni un abonnement protégé, en zone `bench` ;
- **la provenance** (R2BW, SBM1) : le binaire est construit depuis le submodule officiel épinglé, son
  sha256 revérifié avant chaque phase ; `make stratus-build` en écrit le SBOM et le scan, et
  `make orodruin-push-dev`, seule commande qui porte Stratus jusqu'à Orodruin, refuse sans un scan
  frais et accepté ([`annatar/stratus/README.md`](../annatar/stratus/README.md)).

### Le vocabulaire commun

Le framework ne parle qu'avec ces mots ; la correspondance par cloud passe par l'interface de
fournisseur (MC0, livrée avec A1 le 26/10, `glorfindel/providers/interface.py`). Chaque fournisseur
a un adaptateur, seul à importer son SDK, et y déclare ses capacités dans ces mots : le contrôle
réseau en `network_quarantine` (isoler par un groupe de quarantaine) et `network_rules` (isoler par
règles, bloquer), `session_drain` (couper les sessions déjà ouvertes), `restore_point`, chacune avec
les droits qu'elle demande. La préparation de Glorfindel lit ces droits. Azure est le seul
adaptateur qui tourne (`glorfindel/providers/azure/`). Un second, AWS (`glorfindel/providers/aws/`,
MC1, 26/10), est écrit contre un monde simulé et ne tourne sur aucun compte avant MC2 : il déclare
`network_quarantine` (un groupe de sécurité de quarantaine par VPC) et `network_rules` pour les seuls
blocages (ACL réseau du sous-réseau) — ni isolation par règles, ni `session_drain`, ni
`restore_point`. Ce que les mots veulent dire sur AWS, et les hypothèses à mesurer :
[`design/monde-aws.md`](design/monde-aws.md).

| Concept | Sens |
|---|---|
| Cible | ressource qu'on a le droit d'éprouver |
| Inscription | marque posée à la construction (tags `eregion-target=<banc>` et `eregion-zone` sur la cible et son groupe ; pour une identité d'Entra ID, deux clés : ses tags Graph et `eregion-identities` sur le groupe du banc, IDI1 ; pour un utilisateur de test, deux moitiés : l'unité administrative restreinte du banc qui le tient et l'attribut `Eregion` sur lui, IDI1b) ; sans elle, aucun injecteur n'agit ; elle porte la zone de la cible |
| Zone | `bench`, `twin` ou `production` — ce qu'une expérience a le droit d'y faire |
| Contrôle réseau | ce qui autorise ou refuse le trafic : isoler, bloquer, lever |
| Télémétrie | où arrivent les logs et les métriques |
| Requête de détection | règle dans le langage de la télémétrie |
| Point de restauration | sauvegarde ou instantané pour revenir à un état connu |
| Moteur d'injection | outil public qui exécute une technique ou une panne, par identifiant |
| Expérience | une technique (`kind: technique`) ou une panne (`kind: fault`), décrite par le même schéma |
| Identité d'exécution | l'identité d'Orodruin, limitée aux cibles inscrites, révocable |
| Mode ombre | Glorfindel décide sur le vrai trafic sans agir ; on mesure ses décisions (`human_only` + verdicts) |
| VM sentinelle | une VM vide dans le réseau de production, inscrite, pour éprouver la chaîne complète |
| Jumeau | réplique de la topologie du client, depuis son code ou la découverte, avec son rapport d'écart |
| Banc de référence | nos topologies types (Celebrimbor), sur lesquelles nous publions nos preuves |
| Glorfindel de base | le produit livré par versions : surface surveillée, règles de base, actions, garde-fous |
| Glorfindel adapté | la couche du client : ses règles, sa mémoire, sa retenue, ses marches ; une mise à jour ne l'écrase jamais |

### Les trois zones

Règle de production : **jamais de panne ni d'action destructive sur une charge réelle.**

| Zone | Ce qui y tourne | Refusé |
|---|---|---|
| `bench` | techniques, destructif, pannes, reprise | — |
| `twin` | idem, avec le rapport d'écart au client | — |
| `production` | mode ombre ; techniques `destructive: false` sur VM inscrites ; chaîne complète sur la VM sentinelle | toute panne, toute expérience destructive |

Seule la zone `bench` sert en 0.3 ; les deux autres sont codées et testées (O0, `eregion_core/inscription.py`) : tout ce qui est inconnu est refusé — pas de tag, identifiant de banc vide, valeur dans une autre casse (Azure garde les valeurs telles qu'écrites, compare les noms sans casse), zone absente ou hors des trois, groupe et cible en désaccord, caractère destructif non déclaré en production. Pendant la migration, l'ancien tag `annatar-test=true` (posé seulement sur Celebrimbor) vaut zone `bench`. La feuille de
route 1.0 envisage, en production, des pannes des seules dépendances de Glorfindel (modèle,
télémétrie, configuration), jamais des charges du client : O0 les refuse comme toute panne ; une
exception, si elle vient, viendra par un lot explicite.

La watch tient la même garde avant qu'une fenêtre d'exercice marque une carte « exercice »
(SEC-A1b, #642 ; `eregion_core/exercise.py`, `zone_allows`). Toute fenêtre, une panne comme une
technique, destructive ou non, ne marque qu'une VM du périmètre du banc (son abonnement, les
groupes `rg-celebrimbor*`) : celui où `check_target` tient chaque injecteur quand il agit. Une VM
hors de ce périmètre, quels que soient ses tags, aucun injecteur n'y touche ; aucune fenêtre ne la
marque (SEC-L, #1985) — la sentinelle en `production` et un `twin` vivent donc dans un groupe
`rg-celebrimbor-*`. Puis, pour toutes : la zone écrite
exactement `bench`, `twin` ou `production` (une autre casse, une espace : rien n'est marqué), et
en `production` une technique non destructive seulement.

#### Une identité d'Entra ID (IDI1, #546)

Une identité d'Entra ID ne porte pas de tag ARM. Elle s'inscrit par **deux clés, une par plan**,
comme une VM l'est par son groupe et par elle-même (`identity_enrollment`, `eregion_core/inscription.py`) :

| Clé | Où | Ce qu'elle dit | Qui peut l'écrire |
|---|---|---|---|
| Entra | les `tags` de l'**application** (Microsoft Graph) | `eregion-target=<banc>`, `eregion-zone=<zone>` | ses propriétaires (tout membre peut inscrire une application), les administrateurs d'applications |
| ARM | le groupe du banc | `eregion-identities=<object id de l'application …>`, sa zone `eregion-zone` | qui écrit sur le groupe du banc — les mêmes que pour inscrire une VM |

Une clé seule n'ouvre rien : une marque posée dans Entra ne suffit pas, et les deux zones doivent
concorder. La garde refuse aussi : un tenant que le périmètre ne nomme pas (`EREGION_TENANT_ID`) ; un
jeton du lecteur ou une application d'un autre tenant (`tid`, `appOwnerOrganizationId`) ; une
application multi-tenant (elle atteint d'autres tenants) ; un principal qui n'est pas celui d'une
application. **Jamais une cible**, la liste partagée d'`eregion_core/never_target.py` (que lira aussi
l'exécuteur d'IR1) : l'identité de Glorfindel, celle d'Orodruin, celle d'Annatar, les opérateurs, les
applications de Microsoft et de tout autre tenant, le principal d'une ressource (une identité managée,
une API qui expose des rôles ou que d'autres appellent), une application dont le principal possède
l'une d'elles ; sans opérateur nommé (`EREGION_OPERATOR_OBJECT_ID`), ou une liste mal écrite, toute
identité. **Jamais une identité privilégiée** (décision du 05/11 : l'exécuteur d'IR1 deviendra
propriétaire des identités inscrites, et être propriétaire d'une application, c'est pouvoir agir comme
elle) : un rôle d'annuaire, actif ou éligible, à toute portée ; une appartenance à un groupe (un groupe
peut porter un rôle) ; un objet possédé (posséder un groupe ou un principal à rôle, c'est le tenir) ;
une permission d'application — aucune n'est admise tant qu'une technique de R2 n'en exige pas. En `production`, la
zone décide comme pour une VM : une technique non destructive seule. Une lecture qui échoue refuse.
Celebrimbor crée et inscrit une identité de test du banc (`infra/terraform/entra_identity.tf`,
désactivée par défaut) ; Orodruin la lit avec `Application.Read.All` et `RoleManagement.Read.Directory`,
rien d'autre dans Graph (`infra/orodruin`, `graph_read_enabled`). Un utilisateur de test s'inscrit
autrement (IDI1b, ci-dessous) ; ici, une application seule.

**Limite acceptée au banc** (Jonathan, 05/11) : la garde ne lit ni les rôles Azure (RBAC) de
l'identité hors du groupe du banc, ni ses consentements délégués (`oauth2PermissionGrants`).
L'identité de test de Celebrimbor n'en a aucun. IDI2 (#556) devra lever cette limite avant d'inscrire
toute identité qui ne vient pas de Celebrimbor.

**Pourquoi cette forme** (D, deux clés), plutôt que :

| Option | Ce qui l'a écartée |
|---|---|
| les attributs de sécurité personnalisés d'Entra seuls | la marque la mieux cloisonnée (seul un Administrateur de l'attribution les écrit), mais deux rôles d'Entra de plus pour Jonathan, un droit Graph de plus pour le lecteur, et un provider Terraform qui ne les gère pas (hypothèse) |
| les `tags` du seul principal de service | ce sont l'union des siens et de ceux de son application : le tenant d'origine d'une application multi-tenant les écrit ; et tout propriétaire d'application aussi |
| une unité administrative (restreinte) | elle ne prend pas les principaux de service, seulement utilisateurs, groupes et appareils — retenue pour les utilisateurs de test (IDI1b) |
| une liste en configuration (orodruin.env) | une marque qui ne vit pas avec l'identité ni avec le banc : rien ne la relie à ce que Celebrimbor a construit, et une coquille inscrit une identité de production |

La clé ARM porte la confiance (qui écrit sur le groupe du banc peut déjà y inscrire une VM) ; la clé
Entra porte la zone et dit, sur l'identité elle-même, qu'elle est au banc.

#### Un utilisateur de test d'Entra ID (IDI1b, #573)

Un utilisateur n'a pas de `tags`. Il s'inscrit par **deux moitiés**, la même forme que pour une VM
(`user_enrollment`, `eregion_core/inscription.py`) :

| Moitié | Où | Ce qu'elle dit | Qui peut l'écrire |
|---|---|---|---|
| l'unité | l'**unité administrative restreinte** du banc le tient ; son `id` est épinglé (`EREGION_BENCH_ADMIN_UNIT_ID`, la sortie `entra_bench_unit_id` de Celebrimbor), jamais cherché par son nom | l'utilisateur est au banc, en zone `bench` (l'unité est celle de Celebrimbor) | un Administrateur des rôles privilégiés ou général, ou un administrateur à la portée de l'unité ; chaque entrée s'écrit dans `AuditLogs` |
| l'attribut | un attribut de sécurité personnalisé de l'ensemble `Eregion`, sur l'utilisateur | `Eregion.eregionTarget=<banc>`, `Eregion.eregionZone=<zone>` (un nom d'attribut n'admet pas le tiret : la garde fait la correspondance avec `eregion-target`) | un Administrateur d'attribution d'attributs seulement : ni User Administrator, ni l'Administrateur général par défaut |

Une moitié qui manque, deux moitiés qui ne s'accordent pas (un autre banc, une zone qui n'est pas celle
de l'unité), une unité qui n'est pas restreinte, qui est dynamique ou qui n'est pas celle qui est épinglée, des attributs que le
lecteur ne peut pas lire : refusé. La garde refuse aussi : un invité (un utilisateur d'un autre
tenant) ; un membre d'une autre unité administrative ; une identité de `never_target` (un opérateur,
un compte de secours, le lecteur) ; **un utilisateur privilégié** — un rôle d'annuaire actif ou
éligible, une appartenance à un groupe ou à un rôle, un objet possédé, un rôle d'application. Une
lecture qui échoue refuse.

**Pourquoi restreinte** : dans une unité restreinte, seuls les administrateurs à sa portée gèrent ses
membres ; une permission de Graph large ne les touche pas. L'exécuteur d'IR1 y tient User
Administrator, borné à l'unité, et ne peut ni inscrire ni désinscrire un utilisateur : il n'écrit ni
l'appartenance ni l'attribut. Le fournisseur `azuread` 3.10.0 ne sait pas créer une unité restreinte,
ni un ensemble d'attributs (hypothèse 13 de `docs/design/reponse-identite.md`, tranchée sur le schéma
du fournisseur verrouillé) : Celebrimbor les crée par l'API de Graph
(`infra/terraform/scripts/entra_bench_unit.py`, `make celebrimbor-unit-prepare`), puis Terraform pose
les utilisateurs, leur attribut, leur appartenance et les rôles de l'exécuteur
(`infra/terraform/entra_bench_unit.tf`, désactivé par défaut).

### Le cycle d'une expérience

Une même boucle pour une technique et pour une panne.

| Étape | Eregion aujourd'hui | Bibliothèques d'attaque | Moteurs de chaos |
|---|---|---|---|
| Préparer | `eregion_core/inscription.py` (périmètre, inscription, zone), préflight ; `gothmog preflight` (cibles relues dans l'expérience) | Stratus `warmup` | cible inscrite auprès du moteur (`chaos.tf`) |
| État normal | `glorfindel/posture.py`, `glorfindel/readiness.py` ; `gothmog/probes.py` (avant, pendant, après) | — | Chaos Toolkit `steady-state-hypothesis` |
| Injecter | `annatar/executors/` ; `gothmog/engines/chaos_studio.py` | Stratus `detonate`, test Atomic, capacité Caldera | expérience ou objet de panne |
| Observer | `annatar/collectors/`, signaux (`attack_started` ; `fault_started` dans `runs/gothmog/`, hors de ce que la watch lit et hors du contrat des signaux, CTR3) | — | sondes pendant l'expérience |
| Revenir | `annatar clean`, `glorfindel release` ; retour d'une panne vérifié par sonde, repli `start_vm` | Stratus `revert`, `cleanup` | Chaos Toolkit `rollbacks` |
| Verdict | le run au format commun (`eregion_core/run_report.py`, C1), `annatar report`, `gothmog report`, la console (Annatar, Gothmog) et sa matrice de couverture | — | — |

**Le run, unifié (C1, #80, 30/10).** Une attaque et une panne écrivent le même rapport,
`runs/<injecteur>/<run_id>.json` : les sept clés de toujours (`scenario`, `run_id`, `mitre`, `result`,
`metrics`, `thresholds`, `checks`), une seule classe dans le cœur partagé
(`eregion_core/run_report.RunReport` ; Annatar et Gothmog n'en gardent que l'affichage). Le
rapport dit ce qu'il est, dans `metrics` : `run_format` (1), `kind` (`technique` ou `fault`),
`injector`, `experiment_id` (l'identifiant ATT&CK ou celui de la panne, comme le catalogue et
les fenêtres le nomment), et pour une attaque `resource_id` (la VM visée : la décision de la
watch n'est rattachée que sur elle). Ajout compatible : un rapport d'avant se lit comme avant, le schéma
(`schemas/run_report.schema.json`) admet les autres champs, et le contrat des signaux
(`eregion_core/signals.py`) ne change pas. Un seul lecteur, `read_run`, donne la vue que la
console partage (indicateurs, matrice) : la date (le T0 de l'attaque, le début de la panne), ce
que le run a mesuré lui-même (détection, latence) ; `timeline` y joint l'enregistrement de la
watch qui a décidé, et donne les temps d'un incident : attaque, détection, décision, action
vérifiée (`outcome.verified_at` quand la watch l'écrit, sinon l'heure de l'enregistrement) —
ce sur quoi BL1 mesure le temps pour contenir. Le temps pour contenir de l'accueil et celui de
la matrice passent tous deux par `timeline`, seul endroit à étendre ; elle ne voit qu'un
enregistrement : un incident contenu à un cycle suivant (une action approuvée ensuite, une
isolation au cycle d'après) n'y a pas de `contain_s` (BL1).

**La matrice de couverture** (`eregion_console/coverage.py`) en tire, pour chaque technique du
catalogue et chaque panne déclarée, la dernière preuve, son âge et l'état de la ligne
(`regressed`, `fresh`, `aging`, `stale`, `unproven`, `never` ; « proven » reste le statut du catalogue, FRS1), et l'évolution semaine par
semaine ; elle nourrit la couverture et l'âge de la dernière preuve (`docs/glorfindel.md`,
« Matrice de couverture »). Tout est lu dans les fichiers de l'hôte : aucun appel au cloud.

### L'arborescence visée

```
glorfindel/              le produit (existe)
annatar/                 attaque (existe) ; executors/ l'interface d'injecteur (R1), engines/ les adaptateurs Atomic (R1) et Stratus (R2a)
gothmog/                 pannes (G0) : moteur Chaos Studio, sondes, exécuteur, signaux, rapport
eregion_core/            inscription et périmètre (O0) ; validation des schémas d'expérience et du catalogue (E1) ; le run au format commun (C1) ; existent
schemas/                 experiment.schema.json (E1, appliqué au run, CTR4) + technique_catalog.schema.json (E1 ; son majeur lu par chaque lecteur, CTR4) ; scenario.schema.json, un renvoi
technique_catalog.yaml   techniques (existe) + pannes (E1)
infra/terraform/         Celebrimbor (existe) ; pose eregion-target (O0), inscrit les cibles Chaos Studio (G0, chaos.tf)
infra/orodruin/          Orodruin, état Terraform séparé (O1, fait) : VM, identité, sortie fermée, canal des fenêtres et canal retour (#159)
infra/canary/            canary azurerm (existe)
CLAUDE_ORODRUIN.md       session Orodruin (O1, O2)
CLAUDE_GOTHMOG.md        session Gothmog (G0 à G4)
```
