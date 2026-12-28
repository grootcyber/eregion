# Comment on prouve ce qu'on avance

Glorfindel modifie le réseau d'un client, parfois seul. Une affirmation du type « la VM est
isolée » doit donc être vraie, pas probable. Ce document montre les couches de preuve, ce que
chacune voit et ne voit pas, et ce qu'elles ont trouvé. Vue d'ensemble du produit :
[`../architecture.md`](../architecture.md).

## Les couches

```mermaid
flowchart BT
    U["Tests unitaires<br/>plus de 10 000, le compte exact dans chaque run de la CI<br/>aucun appel Azure ni LLM"]
    I["Invariants Hypothesis<br/>faux Azure, monde qui bouge, pannes, concurrence<br/>500 séquences par push, 10 000 par nuit"]
    M["Mutation<br/>bugs réels réinjectés un par un<br/>chaque nuit"]
    L["Verrous entre processus<br/>vrais flock"]
    B["Banc Celebrimbor<br/>comportements Azure mesurés"]
    C["Canary azurerm<br/>3.x, 4.x, 5.x chaque jour"]
    R["Runs réels<br/>6 TTPs, RTO mesuré"]
    U --> I --> M
    L --> I
    B --> C
    B --> R
    M -.->|"mesure la force de"| I
    B -.->|"fixe les hypothèses de"| I
    classDef data fill:#e9edf3,stroke:#8a96a8,color:#18212b
    classDef blue fill:#2f6fd6,stroke:#1d4a9a,color:#ffffff
    classDef guard fill:#f2b33d,stroke:#b07a12,color:#2b1d00
    classDef azure fill:#7b5cd6,stroke:#4f3a99,color:#ffffff
    classDef human fill:#2e9e6a,stroke:#1d6b47,color:#ffffff
    class U,L data
    class I blue
    class M guard
    class B,C azure
    class R human
```

| Couche | Ce qu'elle voit | Ce qu'elle ne voit pas |
|---|---|---|
| Tests unitaires | une fonction, un cas écrit à la main | les enchaînements, les cas auxquels personne n'a pensé |
| Invariants | des milliers de réseaux et de séquences tirés au hasard, avec pannes, monde qui bouge et deux opérations à la fois | ce que le faux Azure ne modélise pas (deux hôtes, couches au-dessus du NSG) |
| Mutation | si les invariants attrapent un bug connu | un bug d'une classe jamais vue |
| Verrous entre processus | l'exclusion mutuelle réelle de `flock` | un verrou entre deux hôtes |
| Contrats du SDK (SDK1a, SDK1b) | ce que la version épinglée d'`azure-monitor-query` rend d'une réponse de Log Analytics, et celles d'`azure-mgmt-*` des dix opérations ARM les plus lues : leurs types, leurs enums, leurs champs absents, leurs erreurs | ce qu'Azure envoie vraiment, qui reste une mesure du banc reprise dans le corps (pour ARM, mesurée le 06/12 ; le sac d'un job de restore et un NSG posé sur une carte, encore des hypothèses) |
| Banc Celebrimbor | le comportement réel d'Azure et de Terraform | la variété des réseaux clients |
| Rejeu de la mémoire (MEM1) | ce que la mémoire des décisions rendrait, signal par signal, sur une copie réelle de son magasin, hors ligne, par son classement et par d'autres ([`memoire.md`](memoire.md)) | ce que le modèle fait de ces précédents : le harnais et le run de bout en bout |
| Canary azurerm | qu'un comportement mesuré du provider tient encore | Bicep, ARM, autres outils |
| Runs réels | la boucle complète, de l'attaque à la remise en service | la répétition à grande échelle |

Règle de travail : un comportement d'Azure ou de Terraform n'est affirmé qu'après une mesure
sur le banc. Le faux Azure reprend ces mesures ; ce qu'il suppose sans mesure est écrit en
tête de `tests/unit/fake_azure.py`.

Les lecteurs de Log Analytics (SDK1a, #992). Un test qui leur passe des listes ou des dict
fabriqués (`tests/unit/kql_subset.py`) ne voit pas ce que rend le SDK : une colonne `dynamic` en
texte JSON, une colonne `datetime` en `datetime`. SLF1 a passé ses tests ainsi et n'a rien fait en
production. Chaque lecteur de lignes de Glorfindel passe donc au moins une fois par
`tests/unit/sdk_logs.py`. L'utilitaire écrit le corps d'une réponse comme le service l'envoie, ses
colonnes typées. Le vrai `LogsQueryClient` de la version épinglée le lit, sur le transport
d'azure-core : seule la socket est remplacée. Les contrats sont dans
`tests/unit/test_sdk_contracts.py`, `test_own_channel_sdk.py`, `test_control_plane_unreadable.py`,
`test_campaign_replay.py` et `test_entra_msi.py` (les lignes du 20/11 écartées par MID1). La borne de `pyproject.toml` est tenue face au verrou par
`test_dependency_lock.py`. Ce que ces contrats ont montré, puis corrigé par ROW1 (#1002) : une ligne
agrégée (sans `TimeGenerated`) qui portait une colonne `dynamic` changeait d'identité dès que son
contenu changeait, et refaisait une carte. Le texte JSON d'une colonne `dynamic` entrait dans
l'identité de la ligne ; les tests sur des listes ne le voyaient pas. Il en est sorti
(`tests/unit/test_row_identity_sdk.py`, `docs/glorfindel.md`, « Déduplication »).

Les opérations `azure.mgmt` des adaptateurs (SDK1b, #1017). Les dix plus lues (la liste, la fréquence de chacune et l'inventaire de tous les appels : `tests/unit/test_sdk_mgmt_contracts.py`) passent chacune par le client du SDK épinglé, sur `tests/unit/sdk_mgmt.py` : un ARM en mémoire qui sert des corps par leur chemin, refuse toute écriture et garde chaque requête. Les corps de `tests/unit/sdk_bodies/` sont **mesurés** (06/12, `source: "measured"` ; onze fichiers, les dix opérations et l'élément protégé que lit `_resolve_backup_item_names`) ; les hypothèses d'avant, la forme de l'exemple de la référence REST aux valeurs inventées, restent dans `tests/unit/sdk_bodies/hypotheses/`, où les tests de l'anonymisation les lisent. Ce que la mesure a changé, opération par opération : `docs/azure.md` (SDK1b). `scripts/sdk_capture.py` les mesure au banc, en lecture seule, anonymisés avant toute écriture (`scripts/sdk_anonymize.py`, `tests/unit/test_sdk_capture.py`) ; geste du mainteneur, depuis `~/eregion` :

```
az login
.venv/bin/python scripts/sdk_capture.py capture --subscription "$(az account show --query id -o tsv)" \
    --vm <groupe>/<vm> --vault <groupe>/<coffre> --out ~/eregion-banc/sdk1b
.venv/bin/python scripts/sdk_capture.py check ~/eregion-banc/sdk1b --forbid <groupe> --forbid <vm> --forbid <coffre>
```

L'abonnement se donne sur la ligne, lu à l'instant : un `AZURE_SUBSCRIPTION_ID` exporté à la main peut avoir été remplacé depuis (direnv qui recharge `.envrc`). L'anonymisation remplace GUID, noms, marques, IPv4 et IPv6, MAC, courriels, domaines hors Azure, clés et valeurs de tags, textes libres et secrets ; la vérification refuse d'écrire si un réel rencontré reste ou si une valeur d'une forme connue n'est pas celle d'un remplaçant. **Ce que la première capture au banc a refusé (02/12) est maintenant remplacé (SDK1c, #1521)** : les clés d'étiquettes (gardées seulement celles de Glorfindel, `glorfindel-orig-<marque>` (32 hex, ou les 12 d'une version antérieure), et la liste fermée de celles d'Eregion que le dépôt écrit, `eregion`, `eregion-target`, `eregion-zone`, `managed-by`, `annatar-test`, `always-on`, `canary-run` ; toute autre remplacée, et la valeur de chacune aussi, sauf un mot qui ne nomme personne comme `bench` ou `true`, ou un id ARM entier ; un id accolé à d'autres mots est un texte libre) ; la clé SSH, le `customData` et le `script` d'une extension CustomScript (un long base64) dans leur champ connu — la même forme sous toute autre clé reste refusée ; la marque d'une carte réseau à la fin du nom d'une règle de Glorfindel, recalculée par `_nic_mark` depuis l'id anonymisé de la carte quand la capture l'a vue, dans n'importe lequel de ses fichiers (le listing des règles ne nomme pas la carte), une marque de remplacement stable sinon, et les noms de la VM et de la carte d'une règle jamais vue remplacés en bloc. `check` refuse toujours un 32 hex qui n'est ni un remplaçant ni la marque d'une carte de remplaçant, et maintenant une règle de Glorfindel qui nomme quelque chose de réel. **Le disque nommé par Azure (SDK1e, #1591)** : un nom rencontré qui porte 32 hex — le disque d'OS `<vm>_OsDisk_1_<32 hex>`, un disque de données `<vm>_disk2_<32 hex>` — est remplacé entier par son remplaçant avant tout 32 hex ; avant, ses 32 hex étaient remplacés seuls, le nom restait à moitié réel et la capture était refusée (« an ARM id naming something real »). Ce refus dit maintenant où : le chemin JSON de l'id (`responses[0].body.properties.storageProfile.osDisk.managedDisk.id`) et le genre du segment refusé (`disks`, `resourcegroups`), jamais sa valeur ; une clé du chemin n'est dite que si elle a la forme d'une clé du schéma et n'est pas celle d'une étiquette (sinon `*` : une clé d'étiquette, une clé qui est un id ARM, un nom à tiret), et un type de segment qu'il ne connaît pas se dit `another type`. Le message d'`anonymize` dit chaque genre de fuite d'abord, puis au plus trois chemins d'id refusés par fichier et le compte des autres : les 25 disques refusés d'une VM n'en chassent pas une IPv4. Un nom fait de 32 hex seuls n'est pas un disque d'Azure : il garde le remplaçant des 32 hex, comme avant. **Limite connue** : un id ARM entier en capitales (`/SUBSCRIPTIONS/…/PROVIDERS/MICROSOFT.COMPUTE/…`, qu'Azure écrit parfois dans le journal d'activité ou un champ de sauvegarde) fait prendre `MICROSOFT.COMPUTE` pour un domaine, l'espace de noms étant lu sensible à la casse : la capture est refusée (« a real domain »), côté sûr, rien n'est écrit ; une fiche de suivi si la capture réelle bute dessus. **La relecture de chaque fichier par le mainteneur reste le dernier filet** : un mot d'un texte libre qu'aucun id, aucune clé ni aucune forme ne nomme (le nom d'une personne, d'un serveur) ne se distingue pas d'un autre mot. Ces contrats ont montré un défaut, corrigé (un `dataDisks` absent faisait dire la VM illisible à l'audit), et une limite, dite (une `ipConfiguration` à préfixe, `docs/azure.md`). **La capture du 06/12** : `check` propre sur les onze fichiers, et la relecture n'y a trouvé aucune valeur réelle ; l'anonymisation y remplace plus qu'il ne faut, sans fuite — le suffixe DNS interne d'une carte, une clé des `settings` d'une extension et son type, les valeurs d'étiquettes (`managed-by` compris), et la clé `purpose` que Glorfindel écrit sur la quarantaine (`purpose: incident-quarantine`), absente des clés gardées ; aucun lecteur ne lit ces champs, les contrats n'en dépendent pas. Depuis la relecture de SDK1b, le processus de test ne sort pas de la machine : une garde (`tests/unit/network_guard.py`, le crochet d'audit de Python, posée par la conftest) refuse toute connexion, résolution de nom (directe ou inverse) ou datagramme au-delà du loopback, et dit quoi faire à la place (un ARM en mémoire, `tests/unit/sdk_mgmt.py`, `dry_run=True`, un serveur sur le loopback). **Sa limite** : elle tient le processus de test et ses workers, ceux qui chargent la conftest ; pas un sous-processus qu'un test lance sans elle (`python -c …`, `curl`), ni un relais sur le loopback qui renverrait au-delà.

Les limites connues de l'anonymisation (SDK1b, non bloquantes) : un nom tiré d'une clé (l'utilisateur de la VM, son hôte) et égal à un mot d'une valeur est remplacé partout — `adminUsername: "linux"` fausse `osType` ; le texte libre sous une clé que l'anonymisation ne liste pas reste à la relecture humaine. Les anciennes marques de 6 et 8 hex, les noms de règles sans marque et les marques de 12 hex des anciennes clés `glorfindel-orig-` sont couverts depuis SDK1d (#1529), y compris pour les VM et cartes absentes de la capture. Pour les noms de blocages IPv6, l'adresse complète avec deux-points ou tirets est vérifiée ; le nom d'ISO19 (#1717), un jeton de 26 caractères qui est l'adresse entière en base32hex, reçoit le jeton de l'adresse de remplacement (le second nom reste second, la marque et `-out` comme pour l'IPv4), et `check` refuse un jeton qui ne se lit pas en une adresse de documentation. La forme coupée reçoit une adresse de documentation à la place du fragment et de son empreinte. `check` refuse les formes ambiguës ou non reconnues. L'acceptation du caractère `:` par Azure dans un nom de règle NSG reste une hypothèse.

## La machine à invariants

```mermaid
flowchart LR
    subgraph Draw["Hypothesis tire"]
        N["un réseau client<br/>NSG de carte, de tier, de subnet<br/>politiques, deux régions, Windows"]
        Q["une séquence d'étapes"]
    end
    subgraph Steps["Étapes possibles"]
        O["Glorfindel<br/>isoler, lever, bloquer, débloquer<br/>vérifier, réaffirmer, reset"]
        Wd["le monde bouge<br/>règles, IP, NSG ou VM supprimés ou créés<br/>redéploiement, terraform apply, tags<br/>règles de Glorfindel retournées, horloge"]
        F["pannes<br/>429, crash avant ou après écriture<br/>API saturée, 403, disque plein"]
        Cc["deux opérations à la fois<br/>entrelacées appel par appel<br/>un autre hôte qui écrit la carte"]
    end
    FA[("faux Azure en mémoire<br/>évalue les NSG comme Azure")]
    P{"15 propriétés<br/>après chaque étape"}
    N --> FA
    Q --> O & Wd & F & Cc
    O & Wd & F & Cc --> FA
    FA --> P
    P -->|"violée"| SH["Hypothesis réduit<br/>la séquence"]
    SH --> REG["exemple figé<br/>test_invariant_regressions.py"]
    classDef data fill:#e9edf3,stroke:#8a96a8,color:#18212b
    classDef blue fill:#2f6fd6,stroke:#1d4a9a,color:#ffffff
    classDef human fill:#2e9e6a,stroke:#1d6b47,color:#ffffff
    classDef red fill:#d64545,stroke:#9e2a2a,color:#ffffff
    classDef azure fill:#7b5cd6,stroke:#4f3a99,color:#ffffff
    classDef guard fill:#f2b33d,stroke:#b07a12,color:#2b1d00
    class N,Q,SH,REG data
    class O,Cc blue
    class Wd human
    class F red
    class FA azure
    class P guard
    style Draw fill:#f4f7fb,stroke:#aab4c3,color:#18212b
    style Steps fill:#f4f7fb,stroke:#aab4c3,color:#18212b
```

Les propriétés, vérifiées après chaque étape :

| | Propriété |
|---|---|
| I1 | aucune VM n'est plus joignable que son propriétaire ne l'a conçue |
| I2 | la configuration du client est ce qu'il a écrit en dernier ; une carte porte son NSG ou celui de quarantaine, jamais aucun ni un autre ; et, par auteur (journal des écritures de l'API), Glorfindel n'écrit que ce qui est à lui |
| I3 | aucun succès sur un mensonge : chaque vérification qui dit vrai est vraie, à chaque étape |
| I4 | une opération sur une VM ne change rien pour une autre, homonymes compris — et ne supprime jamais l'ancienne isolation d'une autre VM, même là où aucun flux ne le dit (I4S, lu dans le journal du test) |
| I5 | la réaffirmation n'ouvre jamais rien, et n'écrit rien en `human_only` ; avec un mode par VM, rien ne se ferme pour une VM en `human_only` que ce qu'elle partage avec une VM qui écrit — une quarantaine, ou les flux de l'attaquant que le seul périmètre reposé ferme, derrière son sous-réseau ou porté comme NSG de carte (L1Qs, I5S) ; pour une VM en probation sans état, la règle des ports que la passe remet une fois hors `human_only` (LEV4, §7.3), elle seule (INV5) |
| I6 | une VM, un fichier d'état |
| I7 | depuis tout état atteint, la levée ramène chaque VM à sa conception, ou la garde en quarantaine en disant ce qui manque — ou garde, en le disant, une de ses règles retournée en autorisation qui ouvre maintenant la carte d'une autre VM (I7c) ; un refus d'isolement fait groupe se lit comme le code le lit, il peut couper toute carte que son NSG gouverne, hors celles de sa VM (INV5) |
| I8 | ce qu'une opération laisse sur Azure est dans l'état |
| I9 | une levée commencée n'est jamais défaite par la réaffirmation |
| I10 | la configuration est respectée ; illisible, l'isolation n'écrit rien |
| I11 | deux opérations à la fois finissent comme l'une après l'autre : l'état local dit ce qu'Azure a |
| I12 | une VM d'un autre abonnement n'est jamais touchée, ni déclarée isolée |
| L1 | un blocage dont les règles ont disparu est reposé ou signalé, même derrière la quarantaine — disparu par son contenu : une deny retournée, ou qui vise une ancienne adresse, compte partie (RSM2a) ; une isolation partie d'une carte l'est aussi, après chaque passe ; ce qui la retient (une opération en cours, coupée ou partielle) se lit dans le journal du test, jamais dans les marques du code (RSM2b) |
| L2 | un NSG de quarantaine que quelqu'un a modifié, et qui porte encore des cartes, est reposé ou signalé — l'état de ces cartes perdu compris (I1F) ; signalé, il le reste quand il sort de la liste : rôle retiré sur son groupe, notre tag retiré (I1S) |
| U1 | une règle laissée par une carte qui n'existe plus, et qui coupe une carte vivante, est signalée, puis retirée par le balayage — sauf si une de nos règles retournée en autorisation se tient derrière elle : gardée et dite (I5Q) ; rien d'autre ne bouge ; en fin de séquence, chaque VM vivante revient à sa conception en entier (A3). La règle des ports d'une probation compte parmi nos règles (INV6) : celle d'une carte supprimée est une orpheline ; celle d'une VM vivante part à la fin de sa probation, que le démontage joue avant de juger |
| I3K | une session ouverte le reste quelles que soient les règles (mesuré au banc le 08/12, ISO6) : ce que la coupure d'un blocage compte de restant est ce qui reste des sessions de l'attaquant sur sa VM, aucune quand elle se dit faite ; un blocage vérifié après une connexion vue n'en laisse aucune ; un blocage sans connexion vue se dit « new connections only » ; la coupure d'un isolement dite faite ne laisse que les sessions de l'accès forensique |
| I4K | la coupure d'un blocage ne ferme que les sessions de l'attaquant sur sa VM ; celle d'un isolement, aucune sur une autre VM |

**La réaffirmation, case par case (RSM1, #1018).** Ce que la réaffirmation repose, dit ou laisse, objet par objet et situation par situation, l'invariant qui tient chaque case et les cases qu'aucun ne tient, et les écarts entre le code et ces oracles (trois des contre-exemples des nuits du 10 au 20/11 en venaient ; un quatrième, L1Nc, se discute et est à re-mesurer) : [`reaffirmation.md`](reaffirmation.md).

**La tenue lue une fois, dans le monde du test (RSM2a, #1033, 22/11).** L'oracle classe chaque carte réseau, une seule fois, à partir des règles du faux Azure et jamais de la vérification du code : intacte, partie, contournée, inconnue (`tests/unit/invariant_hold.py`). L1 d'un blocage se juge par le contenu de ses règles (E1), et une deny retournée est partie (Q2) : la règle que L1Nc avait écrite dans `_ack_holds` est renversée, sa séquence figée aussi, après une nouvelle mesure de la nuit du 15/11 sur 7a049aca et sur `main` (elle passe des deux façons). L1 d'une isolation se juge après chaque passe sans faute (E5, Q4). `bypassed()` et `_open_said` lisent ce classement (E2), et le monde ôte ou remplace le NSG d'un sous-réseau (E7). 2 000 exemples verts, un défaut du produit trouvé, figé en `xfail` strict et excusé seul (#1057) ; mutants M7043–M7049 et M7078 attrapés. La nuit du 24/11 sur la PR a trouvé deux I3 de l'oracle (un seul NSG ôté retenu par sous-réseau) : tous sont gardés depuis, M7463 : [`reaffirmation.md`](reaffirmation.md), §1.1 et §5.

**Ce qui n'est plus là, dit (RSM3, #1036, #1057, 24/11).** Les deux défauts du produit que RSM2a avait figés (la paire de périmètre sur un NSG ôté de son sous-réseau, dite « contournée » seule, #1057 ; fusionnée, lue tenue et dite nulle part, la nuit n° 50) sont corrigés : la paire sur un NSG qui ne gouverne plus aucune carte de la VM est lue partie, dite sur une carte du blocage, jamais reposée. Les deux `xfail` stricts passent et sont devenus des tests normaux ; l'excuse `_known_1057` est retirée de l'oracle, et avec elle M7048 et M7049, qui la gardaient contre un élargissement : l'oracle n'excuse plus rien de cette famille (`test_no_excuse_is_left_for_an_nsg_taken_off`). Une VM supprimée a sa carte à elle (Q6). Mutants M7057–M7060 et M7492–M7495 attrapés ; `test_invariants.py` à 2 000 exemples : [`reaffirmation.md`](reaffirmation.md), E7 et E8.

**Ce qui retient une tenue, du journal du test (RSM2b, #1034, 27/11).** L1, L3 et le contournement laissent une isolation ou un blocage qu'une opération retient : une levée ou un déblocage en cours, coupé ou partiel. Ils le lisaient dans les marques du code (`partial`, `release_failed`, `releasing_at`, `unblock_failed`, `unblocking_at`) : un défaut qui en pose une à tort les faisait taire pour sa VM (A0). La machine enveloppe les cinq opérations du connecteur qui posent ou effacent ces marques, et note de chacune sa réponse, son erreur et les écritures de l'état de la VM qui ont abouti (`_held_by`) : une erreur levée ou une réponse qui n'est pas entière, après une écriture qui a abouti, retient la tenue — une faute seule, que le code avale avant une réponse entière, ne retient rien (M7053) ; vue écrite en entier ou levée, elle la finit (Q3). `_iso_held` et `_block_held` ne lisent que ce journal, `reblocked` disparaît. Une marque posée par un défaut n'exempte plus rien ; une tenue que le produit garde à raison l'est par le journal (`tests/unit/test_invariant_journal.py`) ; M7050–M7053 et M8127 attrapés, M13 et M5321 aussi ; la datation de `_loose` est gardée (M8126). **La limite** : une isolation ou un blocage coupé après son écriture entière (toujours un crash) tient aussi, sans marque dans le code, jusqu'à sa prochaine écriture entière ou levée — en `human_only`, souvent le reste de la séquence. Chaque état qu'un tel crash laisse, une suite sans erreur l'atteint aussi, que L1 juge : ce qui est perdu est de l'échantillonnage, pas une propriété : [`reaffirmation.md`](reaffirmation.md), E3.

**Ce que la carte demande, fait après une levée aussi (I7b, #1265, 27/11).** La graine 1048 à 60 séquences faisait tomber I7 sur `main` (71cfa7aa), sans mutant : « I7: …/rg-app2/…/web could not be released », `release_partial`, son refus gardé derrière une de nos règles de blocage retournée en autorisation, qui vise 10.0.0.5. **Le produit a raison** : retirer ce refus laisserait passer ce que la règle retournée ouvre vers la carte qui tient maintenant 10.0.0.5 (web de rg-app1), et la carte le dit, la règle nommée — la remettre en refus, ou la retirer. **L'oracle avait le trou** : l'opérateur du démontage ne remettait les règles retournées qu'avant les levées (I5Q), quand la carte de web de rg-app1 était encore en quarantaine, hors du NSG de la règle retournée : rien à remettre. Sa levée, plus tôt dans le démontage, l'a ramenée sous cette règle ; la levée suivante gardait le refus, dit, et personne ne faisait ce qu'elle demandait. La VM gardée est vivante dans la séquence réduite par Hypothesis, supprimée dans la séquence d'origine : le même trou des deux côtés. **Le correctif, dans le démontage** (`_turned_behind_put_back`) : après chaque levée qui garde quelque chose, l'oracle cherche les refus de la VM qu'une règle retournée attend (ceux d'une VM supprimée, `_cutting_orphans`, et ceux d'une vivante sur l'adresse qu'une autre carte a prise, `_cutting_others`, puis `_behind_turned`), tirés du journal du test (`tampered`, `deleted`, la convention de nommage), jamais des marques du code (A0). Rien n'y est gardé sans raison, comme pour D79 : chaque règle `glorfindel-iso-` de la VM encore sur Azure est une de celles que l'oracle dit gardées (`_kept`), sinon I7 — sans ce contrôle, un refus gardé à tort derrière la même règle retournée qu'un refus gardé à raison (un sortant derrière une règle entrante : M8139, `t_side == side` retiré de `turned.py`) aurait été libéré avec lui à la relance, caché ; la relecture l'a mesuré, les quatre séquences figées vertes sans le contrôle. Chacun doit être dit « gardée » avec une règle retournée qu'il retient, nommée — sinon I3 ; un cas figé le mesure, la même séquence avec le produit amené à mentir dans le test seul (chaque réponse de levée réécrite au retour, le code intact : la règle retournée plus nommée, ou « gardée » effacé), qui doit tomber sur I3 (said) ; puis l'opérateur remet comme elles étaient les règles nommées, et la levée est relancée. Rien de ce que le démontage refusait n'est accepté : la levée doit finir `released`, l'assertion d'I7 reste entière. Séquence figée `test_the_sequence_of_seed_1048_a_turned_rule_brought_back_over_a_nic_by_an_earlier_release` (VM vivante, VM supprimée), rouge sur `main` des deux façons ; mutants M8135 (rien remis après une levée), M8136 (seulement après la levée d'une VM supprimée), M8137 (seulement les refus d'une VM supprimée lus), M8138 (le contrôle « dit » retiré : le mensonge passe, la levée finit sur I7 au lieu de I3), M8139 (le produit, ci-dessus), attrapés. Le pas passe avant celui de D79 : un refus gardé pour les deux raisons tombe au pire sur I3 là où il tomberait sur I7, jamais relâché. **La limite, mesurée** : un mutant de l'oracle survit, l'opérateur qui remet toute règle retournée que l'oracle trouve derrière les refus, nommée ou non (`if n in named:` → `if True:`). Les séquences figées n'ont qu'une règle retournée derrière le refus, et en ajouter une seconde que le produit nomme coûte un monde écrit à la main : le produit ne nomme qu'une règle par refus gardé (la première), il faut donc deux refus de la VM, chacun derrière une règle retournée à elle du même côté, et les étapes de la machine n'en retournent qu'une (le blocage repris après le changement d'adresse retire l'autre refus de l'ancienne adresse) ; la règle de blocage de la carte qui tient l'adresse, retournée sur le NSG du sous-réseau, le produit ne la nomme jamais (sondé : entrante, sortante, VM vivante, supprimée), alors que l'oracle la compte derrière le refus — l'oracle plus large, prudent, aucune propriété n'en dépend. Ce que la limite laisse passer : une carte qui ne nomme pas toutes les règles retournées dont le retrait dépend, l'opérateur les remettant quand même ; il n'en accepte pas un refus tu (M8138), et la levée doit toujours finir `released`. La machine à 500 séquences, verte sur la 1048 et sur trois graines tirées (291796350, 193513783, 899991255).

**Les règles d'une VM supprimée sans état, retirées par sa levée (ISO22b, #1832, 07/12).** Une VM isolée sur un NSG partagé, son état perdu, supprimée avec sa carte : sa levée disait `released` et la paire restait, visant une adresse qu'Azure rend à la VM suivante (R-C07) ; ISO22 la disait, ISO22b la retire (décision de Jonathan du 07/12). La machine jouait rarement ce chemin (aucune fois en 500 séquences) : la règle `deleted_unknown_then_released` le rend courant (une isolation, l'état perdu, la VM supprimée, la levée). L'oracle (`_gone_marked_said`, I3), sur une levée non fautée qui dit `released` : chaque règle encore sur un NSG lisible, nommée pour une de ses cartes selon la convention (le nom de la VM, celui de la carte, l'empreinte de 128 bits, `-b` ou non, `-out` ou non), est dite sous `left` ; ce que la levée dit retiré (`taken_off`) n'est plus sur Azure ; aucune suppression du journal de la levée ne porte l'empreinte d'une autre carte. Mutants M2560–M2564, M3829 (`tests/unit/test_gone_rules_taken_off.py`).

**Une carte dans un autre groupe que sa VM, gardée pour le nouvel essai (ISO22c, #1869, 07/12).** La porte de la 0.8.2 (graine 531462991) trouvait M1552 survivant, en un tour sans tirage : la levée en échec d'une VM supprimée ne gardait plus ses cartes (`known_nics`). Attrapé à la 0.8.1, il survivait depuis ISO22b (75deceeda) : la séquence figée de MUT3 met la carte dans le groupe de sa VM, et l'empreinte que la levée refait dans ce groupe retrouve la paire sans la carte gardée — la séquence passe avec ou sans. **Pas équivalent** : une carte dans un autre groupe que sa VM (Azure le permet, un groupe du réseau) n'a pas d'empreinte que la levée sache refaire (`gone_left.py`, ses limites) ; sans la carte gardée, le nouvel essai ne trouve rien, dit `released`, et la paire reste sur le NSG partagé, visant l'adresse de la VM suivante, tue. Les autres écarts sans la carte gardée (non mesurés ici) : les noms d'avant SEC-H, un nom coupé à 80 caractères, et le verdict d'une carte connue qui ne part pas (`release_partial` et l'état gardé, au lieu de `released` et `left`). Le test fige le premier : la carte dans le groupe du réseau, la VM bloquée puis isolée, l'état de l'isolation perdu, la VM supprimée, la liste des NSG en échec (`release_partial`), le blocage levé depuis, puis le nouvel essai qui doit retirer la paire (`test_a_failed_release_of_a_deleted_vm_keeps_a_nic_of_another_group_for_the_retry`, à côté de la séquence de MUT3 dans `test_invariant_regressions.py` ; son nom tombe dans le `-k deleted_vm` de la cible de M1552, rouge sur le mutant : `released`, la paire restée). M1552 attrapé 1/1 sur la graine de la porte ; aucun mutant nouveau. La machine ne tire jamais une carte hors du groupe de sa VM (`_VMS`) : elle ne peut pas trouver cette classe seule.

**Les sessions déjà ouvertes, dans le faux Azure (ISO6, #1535, 08/12).** Le faux Azure jugeait chaque sonde comme une décision neuve : une session ouverte avant un blocage n'y existait pas, et la coupure d'ISO6b (`ss -K`, par Run Command) répondait « rien ne reste » sans rien lire. Il tient désormais les sessions (`tests/unit/fake_sessions.py`), comme le banc les a mesurées le 08/12 (les neuves refusées après un blocage, les ouvertes intactes plus de 9 min) : une session s'ouvre quand les NSG la laissent entrer, aucune règle ne la ferme, seul le `ss -K` d'une coupure ou d'un drain la ferme, lu selon son filtre comme `ss` le lit (`dst`, `sport`, `and`, `or`, `not`, les parenthèses ; deux conditions côte à côte, un `and` ; `and` et `or` au même rang, lus de gauche à droite : `A or B and C` est `(A or B) and C`, mesuré sur iproute2 6.1.0 ; un autre mot est l'erreur de `ss`) ; une VM supprimée ou désallouée n'en tient aucune. La lecture la plus stricte de la double pile : `dst a.b.c.d` ne nomme que la socket IPv4, `dst [::ffff:a.b.c.d]` que la socket double pile ; mesuré en local (iproute2 6.1.0, la boucle locale) puis le 10/12 sur bree (le `ss` de l'image du banc, iproute2 5.15.0, la même lecture), `ss` est plus large (`dst a.b.c.d` nomme aussi la socket double pile ; `dst [::ffff:a.b.c.d]` ne nomme qu'elle) ; le filtre du code nomme les deux formes, il tient sous l'une ou l'autre lecture. La machine en tire (`someone_logs_in`, `block_after_a_login_seen` : l'attaquant connecté, l'opérateur parfois à côté, puis le blocage et sa coupure comme l'agent les joue) et juge I3K et I4K sur les sessions du monde du test, jamais sur la parole du code (A0) ; aucun oracle existant ne change. Mutants M5683 (le filtre sans la forme IPv4 de l'adresse), M5684 (le compte sans son filtre : l'opérateur connecté compté, fausse alarme), M5685 (les exceptions de plateforme du drain de l'isolement jointes par `or` : chaque `not dst …` reste écrit, le test du texte du script passe, mais `ss` lit `and` et `or` au même rang, de gauche à droite, `((¬lo4 ∧ ¬::1) ∨ ¬wire) ∧ ¬imds` : le lien de l'agent vers le WireServer et la boucle locale coupés, IMDS seul épargné), attrapés par `tests/unit/test_fake_sessions.py` ; M5683 et M5684 aussi par le texte du script (`test_block_cut.py`), M5685 par les sessions seules.

**Sa propre règle retournée, ôtée à la main après une levée (I7c, #1293, 28/11).** La porte de release de la 0.6.14 (graine 611984655 à 2 000 séquences) et la nuit du 28/11 sur `main` (a6dcb314) faisaient tomber I7 sur la même séquence : « I7: …/rg-app2/…/web could not be released », `release_partial`, sa règle d'isolation sur nsg-tier, retournée en autorisation par quelqu'un, « gardée », qui vise 10.0.0.5 — l'adresse de la carte de web de rg-app1 maintenant. **Le produit a raison** : la retirer retirerait à cette VM ce que la règle lui ouvre (I4, `turned._opens_another`), et la levée le dit, la règle nommée (« ce qui est gardé est dit », 91dae76f). **L'oracle avait le trou**, le même qu'I7b pour la règle elle-même : au premier pas du démontage, la carte de web de rg-app1 était en quarantaine, hors de nsg-tier, et l'opérateur ne voyait rien à faire ; sa levée, plus tôt, l'a ramenée sous la règle retournée, et personne ne faisait ce que la levée suivante disait. **Le correctif, dans le démontage** (`_turned_aimed_taken_off`, après le pas d'I7b) : après chaque levée qui garde quelque chose, l'oracle cherche, dans le journal du test (`tampered`, la convention de nommage — A0), les règles `glorfindel-iso-` de la VM retournées qui laissent passer vers une autre carte vivante (`_turned_aimed_elsewhere`) ; chacune doit être dite « gardée », nommée, sinon I3 ; rien d'autre de son isolation n'est gardé sans raison (le contrôle de D79, `_kept`), sinon I7 ; puis l'opérateur fait ce que la carte dit d'une règle d'isolation — la retirer à la main, jamais la remettre en refus, ce qui couperait l'autre VM (I4P) — et la levée est relancée, jusqu'à `released`. Une règle retournée qui n'ouvre aucune autre carte n'est jamais ôtée ainsi : gardée quand même, la levée tombe sur I7. Séquence figée `test_the_sequence_of_seed_611984655_a_turned_isolation_rule_another_vm_s_since_an_earlier_release`, réduite de 29 pas à 4, rouge sur `main` ; deux cas où le produit ment dans le test seul : sa réponse sans « gardée » (I3), et sa garde qui retient la règle alors que web de rg-app1 a changé d'adresse (I7). Mutants M8316 (le pas retiré), M8317 (l'exemption trop large : toute règle retournée de la VM ôtée), M8318 (le produit qui retire la règle retournée : I4), M8319 (le contrôle « dit » retiré), attrapés.

**I11, la nuit du 27/11 (graine 264378056, 00bd1997), dans le même lot.** Son `@reproduce_failure` ne rejoue plus sur `main` (les tirages de la machine ont changé depuis), mais la séquence, écrite pas à pas, tombait encore ; réduite à 3 pas. Db--01 bloqué sur le sous-réseau et sur ses cartes, puis bloqué par une version antérieure, un 429 après sa première écriture : une seule règle au nom ancien, l'entrante de db-nic-1. Le déblocage, seul ou en même temps qu'une réaffirmation, retire ce qu'il prouve à la VM et laisse celle-là, que son état n'enregistre pas : « laissée », avec sa commande (SEC-H, décision du 19/11) ; l'entrée du blocage reste, sans placement, `partial`, la règle dans `unblock_failed`. **Le produit a raison** ; `_consistent` lisait « tenu » sur les seules entrées qui ont encore des placements, et trouvait une règle sur Azure sans état pour elle. Il le lit sur toutes les entrées. Séquence figée `test_the_sequence_of_seed_264378056_an_unblock_that_leaves_an_older_rule_said_is_a_state_held`, rouge sur `main` ; mutant M8320. La machine à 500 séquences, verte sur la 611984655, sur la 264378056 et sans graine.

**I11b (07/12, #1818) : la séquence 264378056 rendue à son état après PRB2.** La porte de la 0.8.1 (PR #1814) laissait survivre M8320 : rejoué, pris sur 3ea2ed6b9, survivant sur 0ea320270 (PRB2, #1805). La faute de la nuit était un 429 après la troisième écriture de la version antérieure ; depuis PRB2, cette écriture est relue et, posée, comptée (`landed.put_counted`) : l'entrée du blocage nomme la règle au nom ancien de db-nic-1, le déblocage la retire, rien n'est laissé, l'état qu'I11 doit lire n'est plus atteint. **Ni le produit ni l'oracle n'ont tort** ; l'état reste atteignable par ce que PRB2 ne peut compter : le processus arrêté après que l'écriture a atterri (`after-crash`, une `BaseException` que `put_counted` ne rattrape pas), ou une vraie version antérieure, qui ne relisait pas ses écritures. La séquence figée prend désormais cette faute et vérifie son état final (des règles au nom ancien sur nsg-subnet, l'entrée gardée sans placement, `unblock_failed`) : un changement de chemin la rougit, plus jamais un mutant qui passe en silence. Une seconde séquence dit le chemin du 429 depuis PRB2 : la règle comptée, tout retiré, l'entrée partie. M8320 pris de nouveau, l'oracle inchangé.

**La reprise lue sur Azure a sa propre machine (REC1, #668).** Elle est dans
`tests/unit/test_recovery_watch.py`, pas dans celle-ci. Elle lit les jobs du coffre, les points,
l'alimentation, les disques, le journal d'activité et la parole de Run Command, et non le réseau.
Ses étapes : des isolations, des points (avant l'incident, pendant), des restaurations (chaque
statut, chaque façon dont le job nomme son point, sur place ou ailleurs, son conteneur nommé ou
non, la VM laissée allumée ou éteinte), le geste du poste (la neutralisation par la console puis la
restauration sur place, chacune de ses parties tirée autrement de temps en temps), des Run Commands
par la console, par Imladris (anciennement H0), par un attaquant (qui imprime ou non la sortie inoffensive), **un invité
hostile** (root écrit lui-même la sortie inoffensive, ou une autre), des démarrages, le temps qui
passe. Depuis REC1b (#679) : une vue d'instance qui porte la parole de l'invité ou non (jamais, au
banc), tirée pour chaque séquence ; le geste du poste désalloue la VM avant le restore ; des Run
Commands refusées par la plateforme sur une VM désallouée, de chaque principal ; une commande
d'attaquant échouée entre la neutralisation et la désallocation. Ajoutées ici, elles auraient dilué
les séquences des NSG sans rien leur faire voir. Deux propriétés, jugées sur le journal du test,
jamais sur la parole de l'invité comme preuve :

| | Ce qui doit tenir |
|---|---|
| R1 | jamais de `recovery_complete` sans reprise prouvée sur Azure : le dernier job de la VM depuis son isolement fini et réussi, sur place, son conteneur nommé ou son point nommé par son identifiant, son point antérieur à l'isolement, la VM qui tourne ; « neutralisée » seulement si, au journal du test, la dernière Run Command avant le job est celle de la console et qu'aucune d'un autre n'a suivi, sauf refusée parce que la VM ne tournait pas — un attaquant qui imprime le marqueur, root qui l'écrit, ne comptent pas ; et jamais « neutralisée » quand la vue porte, après le job, une autre parole que l'inoffensive |
| R2 | jamais deux `recovery_complete` pour un job, ni deux cartes pour un job et un motif, ni deux de ses cartes en attente sur une VM |

Les tests ciblés du même fichier attrapent les dix mutants du lot (M4615–M4619, M4628–M4632) à
chaque tour. La machine seule en attrape une partie, qui varie d'un tirage à l'autre : sur un
tirage, six des neuf qu'elle peut voir à 200 séquences et quatre à 60. M4632, une levée en cours,
n'est vu que par son test. Les six de REC1b (M4650–M4653, M4668 : le même appelant, M4671 : le statut des autres événements) aussi, à chaque tour ; la machine seule
voit M4650 (un échec quelconque pris pour un refus) et M4651 (la parole contraire ignorée) sur une
partie des tirages, à 200 et 300 séquences, l'un ou l'autre selon le tirage. M4652 (la parole
exigée de nouveau) retient des levées, ce que R1 ne juge pas ; M4653 (la borne du `Started` d'un
refus levée, en nombre et en temps) demande un identifiant d'opération choisi par le client, que
le faux Azure ne tire pas : ses tests ciblés l'écrivent à la main.

**Des oracles qui ne demandent rien au code.** Ce qu'une propriété juge vient du journal du test :
la levée qu'il a demandée (I9), ce qu'il a perdu et quand (une carte « intraçable »), qui a écrit
quoi (I2 par auteur). Lire les marqueurs que le code pose revenait à le croire sur parole : un bug
qui efface l'état d'une carte gagnait l'exemption prévue pour une carte dont l'état est perdu (A0).

### Deux opérations à la fois

La War Room, la CLI et le watch sont trois processus qui peuvent viser la même VM. Un
ordonnanceur fait avancer deux opérations un appel Azure à la fois, dans un ordre tiré au
hasard, avec les vrais verrous. Un fil qui attend un verrou le signale ; il ne reçoit son tour
qu'une fois le verrou pris.

```mermaid
sequenceDiagram
    participant S as ordonnanceur
    participant R as levée, War Room
    participant A as réaffirmation, watch
    participant L as verrou de la VM
    participant Z as faux Azure
    S->>R: à toi
    R->>L: prend le verrou
    R->>Z: note la levée en cours
    S->>A: à toi
    A->>L: attend, et le signale
    S->>R: à toi, seul prêt
    R->>Z: retire la quarantaine, relit la carte
    R->>L: rend le verrou
    L-->>A: verrou pris
    S->>A: à toi
    A->>Z: relit l'état : rien à reposer
    Note over S,Z: Verrou retiré (mutant M17) : les deux écritures s'entrelacent<br/>et l'état local finit par contredire Azure. I11 l'attrape à chaque tour.
```

Le `flock` qui sépare les processus est testé à part, sur de vrais processus
(`tests/unit/test_locks.py`) : quatre processus sur le même verrou ne se chevauchent jamais,
l'ID canonique et l'ID en minuscules prennent le même verrou, une tâche de fond renonce au
bout de son délai. Sans `flock`, ces tests échouent.

**Tout verrou qu'une course peut prendre est celui de l'ordonnanceur.** Un verrou que la machine ne
pilote pas, autour d'un point d'ordonnancement (un appel Azure, une écriture d'état), fige la course :
l'opération arrêtée dedans attend son tour, l'autre bloque dans le verrou hors de sa vue, et I11 tombe
sur « … never came back » sans que le code ait de défaut. Les verrous de fichiers locaux qu'une
course de la machine atteint passent par `locks._file_lock`, lu à l'appel : les escalades (#292), les
règles proposées (SEC4b), et le fichier de préparation (`readiness.json`) depuis I11g (#508).
D'autres tiennent encore un verrou de thread propre autour d'une écriture locale, hors de
l'ordonnanceur : `incidents.py` (avant son `_file_lock`), `signal_origin.py` (`REFUSALS_FILE`),
`posture.py` et `discovery.py`. Aucune course de la machine ne les atteint aujourd'hui ; un lot qui
les y ferait entrer passe d'abord leur verrou par `_file_lock`.

**Une course qui ne revient pas échoue, elle ne fige pas le job (U3F).** Un tour qui dure plus
de 20 s (temps réel) fait échouer I11 : « operations stuck » ou « … never came back ». Le fil qui
attendait son tour y restait, ses verrous pris, et le teardown qui les prend ensuite attendait
sans fin. L'ordonnanceur abandonne maintenant la course avant de lever l'échec : chaque fil en
attente lève `_Abandoned`, qui ne dérive pas d'`Exception` (aucun `except Exception` du code ne
l'avale), et relâche ses verrous en se déroulant (`test_a_stuck_race_fails_and_lets_the_teardown_through`,
M1346). Le délai d'un tour reste 20 s.

Ce délai ne voyait pas tout interblocage (relecture d'U3F). Un verrou piloté pris est réessayé à
chaque tour, sans fin quand l'appelant ne donne pas de délai (les verrous de VM des écritures) :
si op-1 tient A et veut B pendant qu'op-2 tient B et veut A, chacun rend son tour à chaque essai,
chaque tour revient à temps, et I11 ne tombait jamais — la course tournait sans fin. L'ordonnanceur
compte maintenant les tours d'affilée passés seulement sur des verrous trouvés pris : au-delà de
2 000, I11 tombe, « livelock (deadlock between driven locks?) », par le même chemin d'abandon
(`test_two_driven_locks_taken_in_reverse_order_fail_fast`, M1349 ; une seconde environ). Mesuré à
500 séquences, le plus long de ces passages dans une vraie course est de 10 à 16 tours selon les
graines, pour une limite de 2 000. Ce qui est tenu : un interblocage entre verrous pilotés échoue en bien moins d'un
tour de délai ; un fil bloqué hors de la vue de l'ordonnanceur (un verrou non piloté, une attente
quelconque) échoue au bout d'un tour, 20 s. Un tel fil ne se déroule pas : l'échec le nomme
(« still running, never unwound »), et le teardown de la machine saute alors la remise à plat qui
attendrait derrière ses verrous — I11 a déjà échoué (M1440). Ce qu'il tient reste tenu : les
registres de verrous du processus (`locks._VM_LOCKS`, `_QUARANTINE_LOCKS`, `_FILE_LOCKS`) ne sont
jamais remis à zéro entre deux exemples, et l'exemple suivant — Hypothesis en rejoue pendant la
réduction — attendait derrière lui à sa première écriture sur la même VM. Les courses suivantes
reçoivent des registres neufs (le `flock` ne gêne pas : un nouvel exemple a un nouveau HOME, donc de
nouveaux fichiers), et chaque fil d'une course a un nom à elle (`op-1#7`, les messages d'I11 disent
`op-1`) : réveillé plus tard, un tel fil n'entre jamais dans une course suivante
(`test_a_thread_out_of_sight_holding_a_lock_does_not_hang_the_teardown`, M1442). Ce qui ne l'est
pas : un fil qui boucle sans jamais rendre son tour ni prendre de verrou piloté, et un fil qui
boucle **en rendant son tour** — des appels Azure sans fin, chaque tour productif — ne sont vus que
par la borne du job. Les jobs qui lancent la machine sont bornés : CI Linux 30 min, macOS 25 min, nuit
150 min (M1347, M1348) ; sur Linux comme sur macOS, un test qui dure plus de 8 min écrit la pile de
ses fils (M1441). Cette pile est sûre pour un fil bloqué, pas pour un fil qui tourne : faulthandler lit
ses cadres sans le GIL, et le processus peut mourir pendant la lecture. Sur Linux, la machine d'Azure
tourne donc seule, après le reste, loin de ses 8 min (CI12, M6236–M6243 ; `docs/operations.md`, « La
CI au bon endroit »).

### Une nuit coupée par sa borne dit sa graine et où elle tourne (CI13)

La nuit du 20/11 (run 44730020574, sur e2c64061) : l'étape de la machine d'Azure, sur ubuntu, est
coupée par ses 125 min. Son journal s'arrête à `collected 1 item` : ni contre-exemple, ni graine, ni
statistiques. La graine tirée (SEED1) se disait à la fin du run, qu'une étape coupée n'atteint
jamais ; la nuit ne se rejouait pas par sa graine.

**La graine, dès le début.** Le conftest la dit avant tout test, sur la sortie standard, en une ligne
qui se recopie telle quelle (`EREGION_HYPOTHESIS_SEED=<graine>`). La fin du run, chaque échec et le
résumé de l'étape la disent encore (M6800).

**Avant la borne, ce que fait la machine.** La nuit seulement — une graine tirée pour le run, ou plus
de séquences que les 500 d'un push (M6801) ; sous xdist, le contrôleur qui a tiré la graine le dit à
ses workers (`EREGION_HYPOTHESIS_SEED_DRAWN`, qui doit porter cette graine même, M6856) —, un test qui lance une machine d'invariants a un
garde-fou (`tests/unit/invariant_watchdog.py`). À `GLORFINDEL_INVARIANT_WATCHDOG` minutes après le
début du run (M6806) — par défaut 115 pour la machine d'Azure, sous les 125 de son étape, et 40 pour
celle d'AWS, sous ses 45 ; `INVARIANT_WATCHDOG_MINUTES` dans chaque fichier, lu face aux bornes
d'`invariants.yml` par le test (M6803–M6805) —, il écrit sur le stderr du début du run, que pytest
ne capture pas :

- la graine et la commande qui la rejoue ;
- le nombre de séquences commencées (chaque `__init__` d'une machine : génération, rejeu, réduction),
  depuis quand tourne la séquence en cours, et la plus longue avant elle ;
- la pile de chaque fil, lue par Python sous le GIL (`sys._current_frames`, M6809). Elle est sûre
  pendant que les fils de la machine tournent : faulthandler lit leurs cadres sans le GIL, et le
  processus peut en mourir (CI12).

faulthandler reste le filet : `dump_traceback_later`, armé une minute plus tard, annulé dès que Python
a parlé, n'écrit les piles que si Python n'a pas pu (un GIL jamais rendu). Un run qui demande le
sien à pytest (`faulthandler_timeout`, la porte de release) le garde : le filet n'est pas armé
(M6808). Le run n'est pas arrêté : un runner lent ce jour-là peut encore finir avant sa borne. Quand
la machine finit, une ligne dit ses séquences et la plus longue — la nuit suivante distingue un
runner lent d'une séquence qui ne finit pas. Les PR et les pushes ne changent pas : dérandomisés, sans
garde-fou (M6802, M6807 : jamais armé, ou laissé armé après sa machine).

Ce que lit une nuit coupée, donc : une séquence en cours depuis des dizaines de minutes, sa pile
jusqu'à la règle qui tourne — une boucle sans borne, à figer dans
`tests/unit/test_invariant_regressions.py` ; des cadres du `shrinker` de Hypothesis — une réduction
qui ne tient pas dans le temps ; une séquence de moins d'une seconde et des milliers derrière — un
runner lent. Le test le prouve sur une sonde : une séquence qui ne finit pas, un garde-fou à 3 s, le
processus tué par SIGKILL comme une borne coupe une étape ; son journal tient la graine, dite avant le
garde-fou, et la pile jusqu'à la règle (`tests/unit/test_invariant_watchdog.py`). Sous la charge
(FLK7, #1345) : la sonde tourne à la priorité du test qui la lance, et un run dont le garde-fou a
parlé avant la première séquence — ses minutes passées avant que Hypothesis en ait commencé une — se
redemande avec trois fois les minutes, quatre runs au plus ; des mots dits pendant une séquence se
jugent tels quels, et un garde-fou qui ne compte aucune séquence échoue au dernier (M8667).

**La nuit du 20/11, rejouée sur le poste (CI13, 20/11).** Six passes, un seul processus à la fois,
3 000 séquences chacune, graines tirées, sur la tête de la nuit (e2c64061) et sur main (20555320,
qui ne change que la console et Entra) :

| Passe | Graine | Séquences | Durée | La plus longue |
|---|---|---|---|---|
| Azure, e2c64061 | 836401501 | 3 110 | 14,3 min | 1,3 s |
| Azure, e2c64061 | 910307218 | 3 134 | 15,9 min | 1,8 s |
| Azure, main | 528891083 | 3 115 | 14,6 min | 2,9 s |
| Azure, main | 758773617 | 3 116 | 21,5 min | 4,4 s |
| AWS, e2c64061 | 793947918 | 3 126 | 5,1 min | 0,6 s |
| AWS, main | 87993803 | 3 124 | 5,0 min | 0,7 s |

Aucune séquence qui ne finit pas, aucune de plus de 5 s ; le poste lui-même varie de 14 à 22 min
pour le même travail. Ce n'est pas une preuve : la graine de la
nuit est perdue, et ses séquences avec. Ce que disent les durées des étapes sur GitHub (l'API des
jobs) penche pour un runner lent. Sur ubuntu, l'étape d'Azure verte a duré de 59 à 112 min selon les
nuits (09/11 75, 10/11 112, 11/11 111, 12/11 59, 17/11 81, 18/11 90), celle d'AWS de 21 à 42 min.
Le 20/11, celle d'AWS a duré 39,8 min, contre 5 min pour 3 000 séquences sur le poste : un runner
environ 2,4 fois plus lent que le poste. À ce rythme, les 10 000 séquences d'Azure (environ 50 à
70 min sur le poste : 14,3 à 21,5 min pour 3 000 dans le tableau) font de 115 à 165 min ce jour-là :
à la borne ou au-delà. Le même jour, sur macOS, la même tête et la même base restaurée tiennent en
61 min.

**Ce qui reste à décider, et par qui.** Le geste de Jonathan : lire une ou deux nuits qui disent leur
graine, avec le garde-fou, avant de décider d'une borne. Pour cette lecture :

- l'étape d'AWS a pris jusqu'à 42 min les nuits vertes, et 39,8 le 20/11. Son garde-fou, à 40 min
  (`INVARIANT_WATCHDOG_MINUTES` de `tests/unit/test_invariants_aws.py`), parlera donc certaines nuits
  vertes. Ses piles diront alors où en est une machine lente, pas une séquence bloquée : c'est la ligne
  des séquences (l'âge de la séquence en cours, la plus longue) qui le dit ;
- l'étape d'AWS est presque à sa borne de 45 min : elle a été coupée le 19/11. La relever (et la
  machine d'Azure, sous ses 125 min, de même) serait un geste de Jonathan dans `invariants.yml`, après
  ces nuits — l'App n'a pas le droit Workflows. Le garde-fou se règle alors par
  `GLORFINDEL_INVARIANT_WATCHDOG`, ou par la valeur du fichier, que le test lit face à la borne.

**Ce que CI13 ne fait pas, NGT1 le fait** (#1310). CI13 agit dans une nuit : elle dit sa graine et, avant
sa borne, où tourne sa machine. Elle n'ouvre rien et ne compte rien : les contre-exemples des nuits des 27
et 28/11 (I11, I7) n'ont été vus qu'à la porte de la 0.6.14. `scripts/nightly_invariants.py` lit chaque
nuit après coup, range chaque rouge dans sa classe (un contre-exemple, une erreur de la machine, une étape
coupée par sa borne, un autre rouge), ouvre une issue par invariant et par classe ou commente celle qui est
ouverte, et compte les rouges de la semaine par classe (M8402–M8405, M8420–M8422 ; `docs/operations.md`, « Un
contre-exemple de la nuit d'invariants, son issue »).

### Deux tranches bornées : la nuit s'arrête d'elle-même et dit ce qu'elle a joué (NGT2)

Décision de Jonathan du 10/12 (« Deux tranches bornées », #1941). La machine d'Azure ne tient plus ses
10 000 séquences sous sa borne de 125 min sur Linux : une étape coupée perd sa fin (son compte, sa graine
dite par CI13 seulement), et elle est rouge sans que rien ne soit cassé. Sur Linux, la nuit joue désormais
deux jobs de 5 000, côte à côte, chacun sa graine ; macOS garde un job de 10 000.

**Le budget** (`GLORFINDEL_INVARIANT_BUDGET_S`, `tests/unit/invariant_budget.py`). Absent, rien ne change :
un seul passage d'Hypothesis de `GLORFINDEL_INVARIANT_EXAMPLES` séquences (60, 200 sur une PR, 500 sur un
push). Présent, les séquences se jouent par lots de `GLORFINDEL_INVARIANT_BATCH` (500), chacun un passage
entier d'Hypothesis (la génération, puis la réduction d'un échec), et le budget n'est lu qu'entre deux
lots : un lot ne commence que si le temps passé plus le plus long lot vu tient sous le budget (le premier
commence toujours). Pourquoi des lots : Hypothesis n'a pas de limite de temps à lui ; l'arrêter au milieu
d'un passage (une exception d'une règle, un `stop` du moteur) serait un échec ou couperait une réduction.
Entre deux lots, rien d'Hypothesis n'est coupé : un contre-exemple est réduit en entier, rouge, avec sa
graine.

**Déterministe pour une graine** : les lots ne dépendent que de la graine G, du nombre demandé et de la
taille d'un lot. Le lot 0 joue sous G, le lot k sous les 8 premiers octets de `sha256("G:k")`, lus comme
un entier, modulo 10⁹. L'horloge ne décide que du nombre de lots joués, jamais de ce qu'un lot joue. La
graine est l'attribut de la classe de la machine, que `run_state_machine_as_test` lit ; la clé de la base
d'Hypothesis (la source et la signature de la classe) ne change pas : un contre-exemple trouvé dans
n'importe quel lot est enregistré là où le push suivant le rejoue. Le coût : chaque lot recommence par les
petits exemples d'Hypothesis (au plus 50 des 500), qu'un seul passage de 5 000 ne jouerait qu'une fois.

**Ce que la machine dit**, une ligne stable par machine, dans la sortie et le résumé du job : `NGT2 Azure
machine, slice 2: 3500/5000 sequences, budget reached (6312 s of 6600 s), seed G`. Le compte est ce qui a été
demandé aux lots finis (leur `max_examples`), pas les séquences valides que compte Hypothesis : les machines
n'ont ni `assume` ni filtre, et la ligne ne décide de rien. Sur un rouge, la ligne `a red in batch …` la
remplace : le lot, la graine du lot et sa commande (`EREGION_HYPOTHESIS_SEED=<graine du lot>
GLORFINDEL_INVARIANT_EXAMPLES=<taille>`), que `scripts/nightly_invariants.py` lit avant la graine du run :
l'issue rejoue le lot seul, pas la nuit. **Sauf un rouge venu de la base** : chaque lot commence par rejouer
les contre-exemples que la base d'Hypothesis a gardés (la phase `reuse`) ; un rouge de cette phase ne dépend
d'aucune graine, et la commande du lot, sur un poste à la base vide, ne le rejoue pas. Seule la base le rejoue
(un dispatch de la nuit, ou le push suivant). Il a été trouvé avant : par une nuit, dont l'issue est ouverte
sous la même clé (l'invariant et sa classe) et que la nuit qui le rejoue commente, ou par une CI, déjà rouge.
Les bornes : Azure 6 600 s (110 min) sous ses 125, AWS 2 220 s (37 min) sous ses 45 ; la marge (15 et 8 min)
tient ce que le budget ne compte pas : un lot plus long que le plus long vu, la réduction d'un contre-exemple
(Hypothesis l'abandonne après environ 300 s, `MAX_SHRINKING_SECONDS`), la collecte (l'installation est une
étape à part, hors de cette borne). La durée d'un lot de 500 est tirée des nuits, pas mesurée lot par lot :
pour Azure sur Linux, environ 5 à 6,5 min, tirés des nuits coupées à 125 min le 04/12 et le 09/12 (le 09/12, 9
177 séquences commencées à 115 min, 6,27 min par lot ; les 52 à 63 min pour 10 000 datent d'octobre ; le
01/11, l'étape passait déjà 95 min) ; pour AWS, **au moins 2,27 min** : le 09/12, 8 816 séquences commencées à
40 min, l'étape coupée à 45 (les nuits vertes de novembre, 21 à 42 min pour 10 000, ci-dessus, étaient plus
rapides ; 19 min sur un poste, AWS1) ; 2,3 min retenues. L'arithmétique tient au pire, un lot entier commencé
juste sous le budget puis un contre-exemple réduit : Azure 110 + 6,5 + 5 = 121,5 min < 125, AWS 37 + 2,3 + 5 =
44,3 min < 45 (0,7 min de marge). `tests/unit/test_workflows.py` la refait sur le workflow (NGT2c, #1961) : un
budget sous son garde-fou mais pas sous sa borne avec un lot et une réduction (Azure à 114 min, AWS à 38) est
rouge. Sur macOS, la machine d'Azure a joué ses 10 000 en 79 min le 03/12 et en 98 min le 07/12 et le 10/12 :
sous son budget de 110 min, elle n'est pas coupée. Le workflow est posé (#1953) : chaque nuit dit désormais sa
durée (le compte, son temps). Un lot qui ne finit jamais (une séquence bloquée) n'est pas arrêté par le
budget, lu seulement entre deux lots : seul le garde-fou de CI13 (115 et 40 min) le signale (la séquence en
cours, la pile de chaque fil), avant que la borne coupe l'étape ; hors de ce cas, il ne parle qu'au-delà du
budget.

**Une graine par tranche** (`GLORFINDEL_INVARIANT_SLICE`, `tests/unit/hypothesis_seed.py`) : une graine
donnée à un dispatch rejoue la tranche 1 et macOS ; la tranche 2 tire la sienne, pour ne pas rejouer les
séquences de la tranche 1. Deux tranches jouent les mêmes séquences si elles tirent la même graine : un
tirage égal parmi 10⁹ graines, environ une chance sur 10⁹, pas jamais. Un lot d'une tranche peut aussi
tomber sur la graine dérivée d'un lot de l'autre : une tranche de 5 000 a au plus 10 lots de 500, soit au
plus 10 × 10 = 100 paires de lots par machine, de l'ordre d'une chance sur 10⁷ par nuit ; ce tirage ne
rejoue qu'un lot, pas la tranche. Le harnais de mutation (`scripts/mutation_check.py`) retire
`GLORFINDEL_INVARIANT_SLICE`, `_BUDGET_S` et `_BATCH` de l'environnement de ses runs (NGT2b, #1945) :
lancé là où une étape de la nuit les a posés, une tranche au-delà de la première tirerait sa graine
par-dessus celle du tour, et un budget arrêterait une machine mutée avant ses séquences.

**La base, tranche par tranche.** Un cache d'`actions/cache` est immuable (« Dependency caching reference » de
la documentation des Actions, « `cache` action usage » : *You cannot change the contents of an existing
cache*) : deux tranches qui enregistrent la même clé en perdent une. Chaque tranche enregistre donc la sienne
(`invariants-db-slice-N-<run>-<tentative>`) ; puis le job `database` restaure les deux de ce run dans un même
dossier (la tentative courante de chacune, sinon la dernière de ce run : une tranche verte au premier essai
n'est pas rejouée par un re-run) et l'enregistre sous `invariants-db-<run>-<tentative>` (NGT2c, #1961 : un
re-run garde son `run_id`, et ses sauvegardes heurtaient les clés, immuables, du premier essai : perdues), le
plus récent sous le préfixe que `ci.yml` et `release-gate.yml` restaurent (même page, « Cache key
matching » : de plusieurs clés au même préfixe, la plus récente gagne). Chaque job de la nuit restaure la
dernière base fusionnée, puis la dernière de chaque tranche : une nuit dont la fusion a échoué ne perd rien
la nuit suivante. La fusion est une union parce que
`DirectoryBasedExampleDatabase` nomme ses fichiers par leur contenu et que la restauration d'`actions/cache`
extrait l'archive par-dessus le dossier sans le vider (`tar -xf … -P -C`, lu dans le code de la v5) :
**hypothèse**, lue dans le code, pas mesurée sur GitHub. La première nuit en tranches (après #1953) la mesure
: le journal du job `database` dit les deux restaurations, et la base fusionnée doit compter les fichiers des
deux tranches.

**Le délai d'une fusion manquée.** Les clés des tranches gardent le préfixe `invariants-db-` que restaurent
`ci.yml` et `release-gate.yml` : un préfixe à part ne leur rendrait que l'ancienne base fusionnée, sans
rien des tranches. Le prix : tant que le job `database` n'a pas enregistré la base fusionnée de la nuit
(il attend la fin de macOS, ou il a échoué, ou il est sauté), la clé la plus récente du préfixe est la
base d'une seule tranche. Jusqu'à la nuit suivante, un push et la porte de release ne rejouent alors pas
le contre-exemple de l'autre tranche. Rien n'est perdu : la nuit suivante restaure les deux tranches, et
le job `issues` (NGT1) a déjà ouvert l'issue avec la graine qui le rejoue.

Le code est arrivé sur `main` avant le workflow, qui a changé par le patch de Jonathan (#1953 ; l'App des
sessions n'a pas le droit Workflows) : sans `GLORFINDEL_INVARIANT_BUDGET_S` ni `GLORFINDEL_INVARIANT_SLICE`,
une machine tourne comme avant (une PR, un push, un poste). Mutants M6002–M6006
(`scripts/mutants/NGT2.py`).

**Les suites de la contre-relecture (NGT2b, #1945).** Le plus long lot vu décide, jamais le dernier : un
lot lent puis un rapide laisseraient commencer un lot qui finirait au-delà du budget
(`test_the_longest_batch_seen_decides_never_the_last`). `scripts/nightly_invariants.py` dit non lu, par son
nom, un job qui n'a pas réussi et dont le nom n'est ni celui d'une machine ni celui des autres jobs de la
nuit (`issues`, la fusion des bases) : un job de machine renommé dans le workflow ne laisse plus compter une
nuit rouge comme verte ; un job réussi, quel que soit son nom, n'a pas de rouge à lire et reste passé. La
ligne `| Explanation:` de la phase `explain` d'Hypothesis, dessinée comme une sous-exception, n'est plus
prise pour une exception (elle ouvrait une issue « error / Explanation » à côté du contre-exemple). Mutants
M6007–M6011 (`scripts/mutants/NGT2b.py`).

**Le workflow lu comme GitHub le joue (NGT2c, #1961).** La relecture de #1953 a vu survivre quatre cassures
du workflow, que `tests/unit/test_workflows.py` prend désormais ligne de matrice par ligne de matrice : le
nom de job d'une tranche que le job `issues` ne lit plus (`invariants (ubuntu-latest slice 1)`, sans sa
virgule : le contre-exemple de cette tranche sans son issue), une tranche retirée de la condition de la
sauvegarde (ses contre-exemples jamais fusionnés), un défaut du dispatch qui n'est pas vide (`examples` à
10 000 : chaque tranche au-delà de son budget ; `seed` fixé : chaque dispatch rejoue les mêmes séquences),
et un budget sous son garde-fou mais pas sous sa borne avec un lot entier et une réduction (ci-dessus).
Mutants M6073–M6078 (`scripts/mutants/NGT2c.py`), sur `invariants.yml` lui-même : le harnais le remet à
l'identique, comme tout fichier muté.

## La mesure par mutation

Un test qui passe ne dit rien de sa force. `scripts/mutation_check.py` réinjecte, un par un,
des bugs que Glorfindel a vraiment eus, dans une copie jetable du dépôt, et regarde si les
invariants les attrapent.

```mermaid
flowchart LR
    B["bug réel connu<br/>revues, L24 à L28"] --> Mu["mutant : le bug réinjecté<br/>par remplacement exact"]
    Mu --> Cp["copie jetable du dépôt"]
    Cp --> T["invariants<br/>1 000 séquences, 2 tours"]
    T -->|"échec"| Ok["attrapé"]
    T -->|"succès"| Ko["survit : il manque une propriété<br/>ou un mouvement du monde"]
    classDef red fill:#d64545,stroke:#9e2a2a,color:#ffffff
    classDef data fill:#e9edf3,stroke:#8a96a8,color:#18212b
    classDef guard fill:#f2b33d,stroke:#b07a12,color:#2b1d00
    classDef go fill:#2e9e6a,stroke:#1d6b47,color:#ffffff
    classDef warn fill:#fbe3e3,stroke:#d64545,color:#7a1f1f
    class B,Mu red
    class Cp data
    class T guard
    class Ok go
    class Ko warn
```

| Étape | Attrapés à chaque tour, au budget du push |
|---|---|
| Invariants L24/L25, avant le monde qui bouge | 1 sur 17 |
| L26 : le monde bouge, quatre propriétés de plus | 15 sur 17 |
| L27 : deux opérations à la fois, verrou compris | 17 sur 22 (M01 à M25) |
| A0 : monde v3 (voir plus bas), 41 mutants | 22 sur 36 par les séquences tirées, les autres par leur séquence figée |

**Le jeu de contrôle.** Seize bugs plausibles proposés par la septième passe, jamais utilisés pour
orienter la génération (`--control`) : il mesure si la suite trouve ce qu'on ne lui a pas appris.
Au budget du push : 3 sur 16 à son arrivée, 6 après la première étape d'A0, **10 sur 16** à la fin
d'A0 (et 2 intermittents).

Écartés du décompte, avec leur raison écrite dans le harnais : **M11** (plus aucun appelant ne voit
un « not found » autre qu'un 404) et **M25** (depuis A0 le reset note son intention avant de toucher
Azure : l'état d'un reset partiel est tenu de toute façon). **M02** et **M14**, autrefois écartés,
sont attrapés depuis A0 : M02 par les isolations d'une ancienne version dans le monde, M14 par un
autre hôte qui écrit la carte juste après Glorfindel. M36 (fichier d'état ancien) n'est couvert que
par un test unitaire : il faut un crash entre deux opérations de fichier.

Les mutants M18 à M29 réinjectent les défauts trouvés par la machine elle-même. Les plus rares
(M21 à M24, trouvés à des milliers de séquences) ne sont pas attrapés à chaque tour au budget
du push ; leur séquence figée, elle, les attrape à chaque push.

### Tous les mutants mesurés : la garde en dernier (MCG)

`python scripts/mutation_check.py` (la mesure du lundi, `--only`) s'arrête à sa garde
`if __name__ == "__main__"`. Ce qui la suit est chargé par un import — `scripts/mutant_anchors.py`,
les tests —, jamais par le harnais lancé en script. Chaque lot ajoutait son bloc en fin de fichier,
et des fusions en avaient laissé derrière la garde : le 02/11, **54 mutants** n'étaient jamais
mesurés (M2880–M2899, M3030–M3036 de SEC11 ; M2940–M2959, M3075–M3081 de SEC14), et
`mutant_anchors.py`, qui importe le module, ne disait rien.

- **La garde en dernier.** Les blocs remontent au-dessus des fonctions du harnais, sans rien perdre :
  les instructions de premier niveau sont les mêmes, à l'ordre près (comparées par `ast`), et le
  module importé définit les mêmes `MUTANTS`, `CONTROL` et `TESTS`. Un bloc neuf s'ajoute **avant la
  garde** (`docs/sessions.md`, « Avant de pousser »).
- **Une garde qui tient.** `tests/unit/test_mutant_anchors.py`, lancé par la CI : les ids que le
  harnais définit lancé en script (ses instructions jusqu'à la garde, exécutées) sont ceux qu'un import
  définit ; la garde est la dernière instruction du fichier. `scripts/mutant_anchors.py` compte une
  instruction après la garde comme une faute, et nomme les mutants qu'elle définit, avec leur ligne.
  Mutants M3185 (un bloc laissé après la garde) et M3186 (`mutant_anchors.py` ne lit plus ce qui la
  suit) : attrapés à chaque tour.
- **La mesure des 54** (02/11, `--only` sur les 54, `--rounds 2 --jobs 8`) : **54 sur 54 attrapés à
  chaque tour**, aucun survivant, aucun équivalent, aucun réancrage. Tous visent un test unitaire
  (`TESTS`), en 3 à 12 s chacun. Les mutants Python laissent un code qui se lit (`ast`) : aucun n'est
  attrapé par une erreur de syntaxe plutôt que par un comportement ; le rôle JSON muté (M2892) reste
  un JSON valide. Remesurés après la fusion de COR2, I3C, AUC, I3U, I3G et SEC17 (03/11, `--rounds 1`),
  M2899 réancré par SEC17 compris : 54 sur 54 attrapés.

### Un fichier de mutants par lot (CI5)

Chaque lot ajoutait son bloc au même endroit du harnais, juste avant la garde : à chaque fusion, les
autres PR entraient en conflit. Depuis CI5 (#512), un lot écrit ses mutants dans
`scripts/mutants/<lot>.py` (`MUTANTS`, `TESTS`, au besoin `TESTS_ALSO`, ses chemins en chaînes), que
`scripts/mutation_check.py` charge après ses blocs, avant sa garde. Les blocs existants restent où ils
sont. `scripts/mutant_anchors.py` lit les deux endroits : un id pris deux fois nomme chaque fichier,
un fichier sans mutant ou dont `TESTS` nomme le mutant d'un autre est une faute, et le harnais
n'applique jamais ce `TESTS` étranger. Mutants M3585 (un id pris par deux fichiers de lot n'est plus
vu) et M3586 (les fichiers de lot jamais chargés) : attrapés par `tests/unit/test_mutant_anchors.py`.

### Rouge dès qu'un mutant survit hors de la liste connue (CI6e)

Décision de Jonathan du 05/11 (#553). La porte de release et la mesure du lundi passaient au rouge
sous `min_caught`, qui valait 14 pour environ 2 850 mutants : le seuil ne retenait presque rien. Six
survivants n'avaient aucune raison écrite.

**La liste connue.** Un survivant connu est un mutant dont la raison (le sixième champ de son tuple)
commence par une marque que le harnais lit, suivie de deux-points (`KNOWN_MARKS`) :
- `EQUIVALENT` : aucun comportement ne le distingue. Non compté.
- `MULTI-HOST` : il faut un second hôte qui écrit entre deux appels. Non compté.
- `TIMING` : une course que ses tests ne voient que par moments. Compté, et connu. Sa raison nomme le
  test de course qui l'attrape par moments (`test_…`). Si le run ne l'attrape à aucun tour, le total le
  dit à part (« caught in no round of this run », `never_caught`), sans rouge : à 0 sur 2, la course a
  pu ne pas venir ; à 0 run après run, la raison n'est plus vraie.

`STALE` (le texte n'est plus dans le code) reste non compté, comme avant. Une raison qui commence par
une autre marque n'est pas lue : son mutant n'est pas connu, et `scripts/mutant_anchors.py` le signale
avant le push, comme une raison `TIMING` qui ne nomme aucun test. Un mutant `STALE` ne passe plus en
silence : aucune CI ne lançait `mutant_anchors.py` sur l'arbre, et
`tests/unit/test_mutant_anchors.py::test_every_mutant_of_the_tree_applies_and_says_a_reason_it_reads`
le fait désormais dans la suite ordinaire, en moins d'une seconde. Chaque mutant de l'arbre, jeu de
contrôle compris, doit s'appliquer comme le harnais l'applique, avec un identifiant unique et une
raison lisible. C'est un méta-test, jamais un tueur. Dans une copie que le harnais mute, le mutant
appliqué a retiré son propre texte, et ce test y attraperait par construction tout mutant dont la
cible le contient : M3186 et M3585, qui ciblent `test_mutant_anchors.py` entier (seconde
relecture). Le harnais pose donc `EREGION_MUTANT_RUN=1` dans chaque run d'une copie (`_run`), et le
méta-test s'y saute en le disant. Aucun mutant ne peut mesurer ce test lui-même : il échoue dans
toute copie mutée. La marque et le saut sont mesurés à sa place.

**Le contrôle** (`judge`, dans `scripts/mutation_check.py`) :
- **Un mutant compté qui survit à un tour** sans raison lue est rouge, avec son identifiant et sa
  description. Cela vaut pour `SURVIVES`, `flaky` (attrapé un tour sur deux) et `FIXED-ONLY` (attrapé
  par les seules séquences figées : on ajoute alors `test_invariant_regressions.py` à ses tests). Le
  total (`--total`) sort en 1. Un run seul (`--only`, sans `--json`) aussi.
- **Une tranche** (`--json`) écrit son résultat et le dit, puis sort en 0 : son artefact est toujours
  téléversé, et c'est le total qui tient la porte.
- **Un survivant connu attrapé à chaque tour** est dit, sans rien faire échouer : on retire sa raison à
  la main.
- **Le jeu de contrôle** : dit, puis tenu par son plancher depuis CTL1 (« Le plancher du jeu de
  contrôle », plus bas).

`--min-caught` disparaît : passé, il est refusé (code 2). Le harnais et les workflows viennent
toujours du même arbre, alors un passage n'était pas nécessaire, et un drapeau accepté sans effet
aurait caché qu'il ne tenait plus rien.

**Les six survivants** (rejoués le 05/11, 60 séquences, deux tours : M1014, M1461 et M3007 0/2 ;
M2915 et M3077 1/2 ; M1223 2/2 ici, mais pas à la porte). Les six sont tués par un test, et aucun
n'est décrit :
- **M1014** (le candidat construit comme l'image qui tourne) : depuis CI3, le CD tire l'image publiée
  et ne construit plus rien, donc `test_host_cd.py`, sa cible, ne pouvait pas le voir. L'image
  construite à la main, celle de `--build-only`, est éprouvée par
  `test_host_deploy.py::test_build_only_tags_the_reference_and_never_the_running_image`, désormais
  ajouté à sa cible (`TESTS_ALSO`).
- **M1223** (le magasin des escalades réécrit en place) et **M1224** (une carte ajoutée à la fin,
  seul des deux à être `TIMING` jusqu'ici) : un lecteur lit le magasin au quart, à la moitié, aux trois
  quarts et à un caractère de la fin de chaque écriture, avec deux cartes de longueurs différentes
  (`test_locks.py::test_a_concurrent_reader_mid_write_reads_the_store_whole_never_half`). Il doit lire
  le magasin entier, jamais un magasin coupé ni une demi-ligne. M1224 n'est plus une course : sa raison
  est retirée.

  **Ce que la relecture a trouvé.** La première version ne lisait qu'à la moitié, avec deux cartes de
  même longueur. La moitié d'un magasin réécrit en place tombait sur la fin de la première carte et se
  lisait comme le magasin d'avant : le test seul passait sous M1223, 15 fois sur 15. Les 2/2 du
  harnais venaient de la course de `-k concurrent`, celle qui l'avait laissé survivre à la porte.
  Prouvé depuis sur une copie mutée, **ce test seul** : M1223 échoue 15 fois sur 15, M1224 15 sur 15,
  et le code non muté passe 30 fois sur 30. Les quatre autres tests, seuls de même : M2915, M3077, M1461
  et M3007 5 sur 5 ; M1014 3 sur 3.
- **M1461** (la réclamation du restore sans son propre contrôle) : la commande vérifie hors du verrou
  de la réclamation, et la réclamation refuse seule ce qui a démarré entre-temps (un job `InProgress`)
  ou ce qu'un processus mort a laissé
  (`test_entries_calls.py::test_the_claim_itself_refuses_a_restore_started_meanwhile_or_left_behind`).
- **M2915** (le registre des incidents sous un verrou de thread seulement) et **M3077** (le relevé de
  la watch sans son `flock`) : un autre processus tient le `flock`, et l'écriture d'ici attend, à
  chaque fois
  (`test_locks.py::test_the_incident_registry_waits_for_another_process_s_write`,
  `test_exercise.py::test_the_record_waits_for_another_process_s_write`). Les tests de course restent
  en place, mais ne voyaient la perte que par moments.
- **M3007** (la vue d'ensemble lit ses rapports sans le lecteur de la console) : depuis SEC16, le
  lecteur par défaut refuse comme celui de la console. Il ne restait qu'une différence : la console
  dit une fois, dans son journal, le rapport qu'elle refuse. Les autres pages le disaient avant elle
  dans le test de SEC15. Désormais, la vue d'ensemble le dit seule
  (`test_indicators.py::test_the_overview_says_a_report_it_refuses_in_the_console_s_log_once`).

Après CI6e, la liste connue ne compte que les deux `EQUIVALENT` (M11, M25). Plus aucun survivant
compté n'est connu.

**Mesures.** Mutants M3915–M3924 (`scripts/mutants/CI6e.py`), attrapés à chaque tour par
`tests/unit/test_mutation_shards.py` et `tests/unit/test_mutant_anchors.py` : un total vert quoi qui
survive (le défaut revenu), la liste connue non lue, un survivant connu attrapé non dit ou rendu
rouge, les non-comptés comptés, un mutant `flaky` pris pour attrapé, n'importe quel mot pris pour une
marque, un run seul vert, une tranche rouge, une raison illisible acceptée par
`mutant_anchors.py`. Mesurés le 05/11, 60 séquences et deux tours (`--only`, avec les six, M1224,
M1281 et M3731 réancrés) : **19 sur 19 attrapés à chaque tour**. M1224 a été dit « survivant connu
attrapé : retirer sa raison (TIMING) », avant que sa raison soit retirée. Après la relecture, mutants
M3965–M3968 : un `TIMING` attrapé à aucun tour que personne ne dit, ou qui rend le total rouge ; un
`TIMING` attrapé par moments dit jamais attrapé ; une raison `TIMING` sans test acceptée. Un premier
M3969 (le code du harnais reformulé sans réancrer ses mutants) n'était attrapé que par construction,
par le méta-test : il est retiré. Après la seconde relecture, M4020 (les runs d'une copie sans la
marque du harnais) et M4021 (le méta-test qui ne se saute plus dans une copie mutée).

### Le plancher du jeu de contrôle (CTL1)

Critère 3 de la 1.0 (`ROADMAP.md`, « Critères avant le mode autonome ») : le jeu de contrôle ne
recule jamais, un recul est rouge, chaque survivant a sa raison (#1516, 02/12). Jusque-là, le total
le disait (« said, not held ») sans rien tenir : 18 sur 32 à la porte du 30/11, et rien n'aurait vu
un mutant attrapé la veille ne plus l'être.

**Le plancher.** `scripts/mutants/control.json` tient les mutants du jeu de contrôle attrapés à
chaque tour de chaque mesure qui l'a relevé, leur nombre, le budget le plus bas de ces mesures et les
graines de leurs tranches. Les règles sont dans `scripts/control_floor.py`, à côté du harnais, en
bibliothèque standard seule : le total de la porte tourne avec le `python3` du runner, rien
d'installé.

- **Un recul est rouge.** Un mutant du plancher attrapé à **aucun** tour tiré (`SURVIVES` ;
  `FIXED-ONLY`, attrapé par les seules séquences figées ; `STALE`, son texte parti du code), mesuré
  au budget du plancher ou au-dessus, rend rouge le total (`--total`, `hold_floor`) : celui de la
  porte de release et celui de la nuit, qui lisent tous deux les tranches du jeu de contrôle. Un run
  seul (`--control`, sans `--json`) aussi. Une tranche (`--json`) le dit et sort en 0 : son
  artefact part toujours, le total tient. Chaque recul est dit avec la commande qui le rejoue sur la
  graine de sa tranche (`--control --only … --seed …`).
- **Un tirage n'est pas un recul.** Attrapé à certains tours seulement, un mutant du plancher est
  dit (« a draw, not a fall back »), avec sa commande de rejeu, jamais rouge. Le plancher ne prend
  qu'un mutant attrapé à chaque tour de **chaque** mesure donnée : un mutant au bord du tirage (C05,
  attrapé 3 tours sur 4 depuis MC1) n'y entre pas. Les tranches du jeu de contrôle ne restaurent
  aucune base Hypothesis (ni la porte, ni la nuit : `GLORFINDEL_INVARIANT_DB` n'est posé que dans les
  jobs qui lancent les invariants eux-mêmes, `invariants-*` et `macos` de la porte) : chaque tour tire ses séquences, sans la mémoire des contre-exemples de la nuit.
  Lancez la mesure sans `GLORFINDEL_INVARIANT_DB` dans l'environnement, sans quoi un mutant serait
  attrapé par une séquence mémorisée, pas par un tirage.
- **Sous le budget du plancher**, le plancher est dit, pas tenu : à 60 séquences, un tirage ne dit
  rien d'un plancher mesuré à 500.
- **Il ne descend jamais seul.** Il ne monte que par une commande, jamais par un run :
  `python scripts/mutation_check.py --raise-control-floor DIR…`, un répertoire par mesure entière du
  jeu de contrôle (les artefacts `control-*` d'une porte, d'une nuit). Elle refuse une mesure
  incomplète (une tranche manquante ou donnée deux fois, des budgets différents, un mutant mesuré
  autrement qu'une fois) et toute mesure où un mutant du plancher est attrapé à aucun tour ; elle
  garde chaque mutant du plancher, retire la raison de ceux qu'elle prend et l'écrit dans le fichier,
  que la PR fait relire. Un mutant du plancher que l'arbre ne définit plus est rouge au total et une
  faute de `mutant_anchors.py` : il se réancre, il ne se retire pas. Le test
  `test_the_tree_s_floor_only_rises` garde la liste relevée par CTL1 : la baisser à la main demande de
  baisser aussi ce test, dans la même PR. C'est arrivé une fois, par une décision écrite : M631 (CTL2,
  plus bas).
- **Chaque survivant a sa raison**, écrite et relue à la main (`survivors`), ouverte par sa marque :
  `DRAW` (les tirages l'atteignent par moments, mesuré), `BLIND` (la machine ne joue pas ce qu'il
  faut, ou aucune propriété qu'elle vérifie ne distingue le défaut : la raison dit lequel), `TO
  UNDERSTAND` (on ne sait pas encore : nommé, jamais deviné). `scripts/mutant_anchors.py` (dans la CI
  de chaque PR) refuse un survivant sans raison, une raison sans marque, une raison pour un mutant du
  plancher ou pour aucun. Le total dit chaque survivant mesuré avec sa raison, et ceux qui sont
  attrapés à chaque tour hors du plancher (« ↑ … the floor rises by --raise-control-floor ») : le
  relever reste un geste.

**Le plancher posé** (02/12), relevé sur les sept mesures disponibles : les nuits du 28/11 au 01/12
(1 000 séquences) et les trois portes de la 0.7.3 du 02/12 (500 séquences), deux tours chacune —
16 sur 32 à 500 séquences et deux tours, attrapés à chaque tour des sept. **15 sur 32 depuis CTL2**
(#1570, 04/12) : C01, C02, C04, C11, C12, C13, C14, C16, M632, M634, M635, M637, M639, M642, M645 ;
M631 en est sorti (ci-dessous).

**M631 sort du plancher (CTL2).** Attrapé à chaque tour des sept mesures qui l'y ont mis, M631 était
pourtant « au bord du tirage » depuis MC1 (plus bas, « Le jeu de contrôle sur AWS »). Les quatre portes
de la 0.7.4 (02/12 et 03/12, 500 séquences, deux tours) l'ont attrapé à chaque tour deux fois (graines
38061839, 447657285), à un tour sur deux une fois (171642307) et à aucun tour une fois : la graine
115910220, porte du 03/12 à 06:35, rouge sur ce seul point. Rejoué sur le poste à cette graine, il
survit 0/2 sur l'arbre de la v0.7.3 comme sur celui de la 0.7.4 : le même tirage le manque sur les deux,
ce n'est pas une régression ; à la graine 144700772, une graine du plancher, il est pris 2/2 (noté le 03/12, son log non gardé).
La porte de la 0.7.5 (03/12) l'attrape à chaque tour (321707618). Un tirage, pas un recul : tant qu'il restait au
plancher, une porte pouvait rougir par malchance. **Décision de Jonathan (04/12)** : M631 sort du
plancher et devient un survivant `DRAW`, comme C05 ; `test_the_tree_s_floor_only_rises` baisse dans la
même PR. Non retenus : une séquence figée qui le tue (le jeu de contrôle n'oriente jamais la génération :
aucune séquence, aucun test, aucun indice ne le vise), plus de tours à la porte. M630 et M638, au même
bord, étaient déjà `DRAW` : leurs raisons disent aussi les portes de la 0.7.4 et de la 0.7.5.

| Survivant | Marque | Sur les sept mesures du relevé ; puis les portes, quand elles sont dites |
|---|---|---|
| C03 | DRAW | chaque tour 3, un tour sur deux 3, aucun 1 |
| C05 | DRAW | chaque tour 3, un tour sur deux 1, aucun 3 (au bord du tirage depuis MC1) |
| C06 | DRAW | chaque tour 4, un tour sur deux 3 |
| C07 | DRAW | un tour sur deux 4, séquences figées seules 3 |
| C08 | DRAW | chaque tour 4, un tour sur deux 1, aucun 2 |
| C09 | DRAW | chaque tour 6, un tour sur deux 1 |
| C10 | BLIND | séquences figées seules 7 : L1 tient « reposé, ou dit », et le mutant dit toujours sans jamais reposer |
| C15 | DRAW | chaque tour 5, séquences figées seules 2 (les deux portes après INV3) |
| M630 | DRAW | chaque tour 5, un tour sur deux 2 ; portes de la 0.7.4 : chaque tour 1, un tour sur deux 2, aucun 1 ; porte de la 0.7.5 : un tour sur deux |
| M631 | DRAW | chaque tour 7, puis hors du plancher (CTL2) ; portes de la 0.7.4 : chaque tour 2, un tour sur deux 1, aucun 1 (graine 115910220) ; porte de la 0.7.5 : chaque tour |
| M633 | BLIND | aucun 7 : personne ne change l'ENI entre la lecture et l'écriture (MC1) |
| M636 | BLIND | aucun 7 : rien de faux n'est dit, aucune propriété n'exige le blocage possible (MC1) |
| M638 | DRAW | chaque tour 6, un tour sur deux 1 ; portes de la 0.7.4 : chaque tour 3, un tour sur deux 1 ; porte de la 0.7.5 : un tour sur deux |
| M640 | BLIND | aucun 7 : aucune autorisation du client glissée devant (MC1) |
| M641 | BLIND | aucun 7 : aucun groupe ajouté à une ENI en quarantaine (MC1) |
| M643 | DRAW | chaque tour 4, un tour sur deux 1, aucun 2 (les deux portes après INV3) |
| M644 | BLIND | aucun 7 : aucun groupe du client au nom de la quarantaine (MC1) |

**C15 et M643 après INV3.** Attrapés avant, ils ne l'ont plus été aux deux portes qui ont suivi INV3
(#1468, 02/12) : un recul réel ou un tirage ? Rejoués sur l'arbre de CTL1, chacun sur la graine de la
porte qui l'attrapait avant INV3 (500 séquences, deux tours) : **C15 2/2** (graine 144700772),
**M643 2/2** (graine 427788667). Le code d'après INV3 les attrape toujours : c'est le tirage. Ils
restent hors du plancher, `DRAW`.

**Mutants** (`scripts/mutants/CTL1.py`) : M9213 (le total ne tient pas le plancher : un recul vert à
la porte et la nuit), M9214 (un run seul vert sur un recul), M9215 (un mutant du plancher attrapé par
les seules séquences figées, ou périmé, pris pour un tirage), M9216 (un relèvement qui fait descendre
le plancher), M9217 (un relèvement qui prend un mutant attrapé à chaque tour d'une seule mesure),
M9218 (un survivant sans raison accepté avant le push) — tous attrapés à chaque tour, par
`tests/unit/test_control_floor.py`.

### Un mutant qui pend ne coupe plus un shard (MTO1)

Le 06/12, la porte de la 0.8.0 : son shard 6 annulé à la borne de son job (120 min), 877 mutants sur
879 attrapés, aucun survivant, et rien ne disait lequel pendait (M3550, un verrou non réentrant pris
deux fois). Le rerun aurait pendu de même (#1790).

- **Une borne par run de test.** Chaque run d'une copie (le code non muté, chaque tour d'un mutant, sa
  séquence figée, `--narrow`) a sa borne, `--mutant-timeout` en secondes. Défaut : 2 400 s, ou 4 s par
  séquence quand c'est plus (2 400 s à la porte, 500 séquences ; 4 000 s la nuit, 1 000). D'où viennent
  ces nombres : `scripts/mutants/durations.json` (500 séquences, deux tours) donne au plus ~1 020 s par
  run sur une machine à invariants (M11, M25 ; ~2 s par séquence, ~2 040 s à 1 000) et 1 140 s
  ailleurs (M1088, un seul tour), copie comprise. Ce sont des mesures uniques (la plus basse que
  `update_durations` garde) : un runner plus lent ne doit pas rendre `HUNG` un mutant sain. La borne
  tient donc le run le plus lent mesuré au moins 1,5 fois (2,1 fois à la porte, ~1,96 fois pour les
  machines la nuit), et reste sous la moitié de chaque job de shard : à la porte, 2 400 s sous 3 600
  (`mutants`, 120 min) et 2 700 (`control`, 90, `release-gate.yml`) ; la nuit, 4 000 s sous 4 500
  (150 min, `mutants.yml`). Un mutant qui pend coûte une borne au shard, jamais le shard.
  `tests/unit/test_mutant_timeout.py` relit ces durées et ces workflows : un mutant plus lent mesuré,
  ou un job raccourci, le fait échouer.
- **Tué entier.** pytest part dans un groupe de processus à lui (`start_new_session`). Passé la borne,
  le groupe reçoit SIGTERM, puis SIGKILL 10 s après : ce que le test a lancé part avec lui, un enfant
  qui ignore SIGTERM compris. Un run fini voit aussi son groupe tué : rien de ce qu'il a laissé ne
  continue. Un run qui lève, Ctrl-C ou le SIGTERM du job qu'on annule tuent le groupe de chaque run en
  cours, et plus rien ne démarre ; un run tué par cet arrêt n'est lu comme aucun verdict (son code
  −15 se lirait « attrapé »), et un run lancé pendant l'arrêt se tue lui-même. L'arrêt fini, un run
  hors d'un pool (`mutation_night.py`) repart.
- **HUNG, nommé.** Le mutant est `HUNG` : ni attrapé, ni survivant, hors du décompte (comme `STALE`),
  et ses autres tours ne tournent pas. Les autres mutants du shard sont mesurés. Le run est rouge et le
  nomme, avec son tour, sa graine (SEED1), la borne et la ligne qui le rejoue ; un shard (`--json`)
  l'écrit, sort à 0 et laisse le total (`--total`) le dire en rouge, comme un survivant inconnu. Son
  temps n'est pas une mesure : `durations.json` garde l'ancien. Un mutant du plancher (CTL1) `HUNG`
  n'est ni un recul ni un tirage : le harnais le dit rouge à part ; et le plancher ne monte jamais sur
  une mesure où un mutant pend (`--raise-control-floor` la refuse : aucun verdict, aucune preuve que
  le plancher tient). Le run des séquences figées qui pend se dit comme tel, jamais « tour N sur N ».
  Le code non muté qui pend arrête le shard et dit pourquoi.
- **Aucune ligne ne porte `##[`.** Le runner de GitHub lit `##[` n'importe où dans une ligne comme une
  commande : la ligne de M3510, dont le titre en contient une, disparaissait du journal du job. Tout ce
  que le harnais écrit, sur stdout comme sur stderr (le runner lit les deux), passe par `neutral()`,
  `##[` devient `## [` ; la sortie de pytest qu'une erreur emporte dans une trace l'est à la source.
  Le titre du mutant, une ancre, reste tel quel.

**Mutants** (`scripts/mutants/MTO1.py`) : M1867 (un run sans borne), M1868 (pytest seul tué, ce qu'il
a lancé lui survit), M1869 (une ligne écrite telle quelle, `##[` compris), M1870 (un `HUNG` qui n'est
pas un problème du total : le shard sort à 0, la porte passerait) — tous attrapés, par
`tests/unit/test_mutant_timeout.py`.

### Les 17 survivants de la première porte sous CI6e (MUT3)

La porte de la 0.5.7 (06/11, PR #596) a été la première release mesurée sous CI6e : 3285 mutants sur
3302 attrapés, 17 rouges. Ce n'était pas une régression : la porte de la 0.5.6 les avait déjà (2920 sur
2941), mais elle ne demandait qu'un `--min-caught` ; la fiche de CI6e n'en traitait que six, venus d'une
autre mesure. MUT3 (#599) les traite tous :

- **Un FIXED-ONLY est attrapé par la suite** (décision de Jonathan du 06/11). La machine ne trouve pas
  seule M10, M23, M24, M34, M35, M39, M40, M1961 et M1963, mais une séquence figée de
  `test_invariant_regressions.py` les attrape : chacun prend cette séquence en plus de la machine
  (`TESTS_ALSO`, `scripts/mutants/MUT3.py`). Sa cible n'est plus la machine seule, le verdict FIXED-ONLY
  ne s'applique plus à lui ; il reste rouge pour tout autre mutant. M41 (`flaky`, un tour sur deux à la
  machine) a aussi sa séquence figée, ajoutée de même ; M36, le test unitaire qui tenait déjà sa
  propriété (`test_glorfindel.py`).
- **Des tests qui ne passaient plus par le chemin du mutant.** M3153 : depuis L1O, la première passe
  efface la marque de dérive d'un périmètre qu'elle réécrit ; son `pair` n'atteint le resserrement que
  si l'écriture échoue encore, sous une carte refusée (disque plein). M3282 : `_back` a sa propre boucle
  depuis L1H, `_read_both` ne sert plus que `_worse`, dont le test nommé ne lisait jamais le côté. M1552 :
  la carte réseau d'une VM supprimée restait toujours nommée ailleurs (placements gardées, état du
  blocage) ; `known_nics` compte quand l'état du blocage se perd aussi. Chacun a son test.
- **M613** (le verrou d'instance d'AWS) : les courses de la machine d'AWS ne l'ont jamais montré ; sa
  propriété est tenue directement, chaque écriture reçue par AWS faite sous le verrou de l'instance
  (`test_aws_adapter.py`).
- **M864 réécrit** : il appelait `_held_in_quarantine`, que `quarantine.py` n'importe plus depuis SEC4b
  — une `NameError`, une isolation qui échouait sans danger, jamais le bug qu'il nomme. Avec le nom du
  module (`_held_or_unreadable`), le test de régression qui le décrit l'attrape. Un mutant qui ne
  produit qu'une exception de nom passe pour un survivant ou pour attrapé à tort : à voir avec MUT2.
- **M1645**, pris d'abord pour équivalent, ne l'est pas (relecture de MUT3) : une disparition n'est
  « déjà dite » qu'avec son épisode ouvert en mémoire (L2C), mais un nouveau blocage du même IP efface
  les marques de l'entrée sans fermer cet épisode. La carte « ne couvre pas » écrite ensuite, sous la
  même alerte, pose alors avec le mutant la marque de dérive, et la disparition suivante de la paire se
  lit « déjà dite » : ni remise ni dite. Un test le fige
  (`test_a_reblock_then_an_uncovered_card_never_silences_the_pairs_next_disappearance`). La liste
  connue reste à deux `EQUIVALENT` (M11, M25). L'épisode qu'un nouveau blocage laisse ouvert est sans
  effet tant qu'aucune marque n'est posée sans sa carte : une défense de plus serait de le fermer au
  nouveau blocage (hors de ce lot).

**Mesures.** Mutants M4290 (une règle absente de cette lecture lue supprimée) et M4291 (un périmètre
dont l'écriture échoue encore saute son resserrement), attrapés par les deux tests de MUT3. Au budget
de la porte (500 séquences, deux tours), avant la relecture : 18/18 à chaque tour.

### Un reset refusé nomme ce qu'il laisse (I3K)

Pendant la relecture de MUT3, la machine a échoué sur `main` non muté : « I3 (said): reset --from-azure
said swept_partial, rules of …/Db--01 kept without saying so ». La séquence (24 règles, retrouvée telle
quelle, réduite à 5 pas, `test_a_reset_refused_by_azure_names_the_rule_it_leaves`) : Db--01, deux cartes
sur nsg-tier, bloquée puis isolée ; l'adresse de db-nic-0 change ; le rôle retiré (toute écriture refusée,
403) ; une règle `-out` du blocage de db-nic-0 retournée en autorisation, et l'ancienne adresse de db-nic-0
donnée à db-nic-1, l'autre carte de la même VM ; puis le reset. Chaque suppression refusée : le reset dit
`swept_partial` et nomme chaque règle par son erreur.

L'oracle se trompait, pas le reset. La casse de l'identifiant n'y est pour rien : l'identifiant canonique
échoue de même. `_behind_turned` comptait le deny d'isolation de db-nic-0, qui vise maintenant db-nic-1,
comme retenant une règle retournée pour une autre VM. C'était Db--01 elle-même. L'oracle demandait donc
« gardée » d'une règle que rien ne garde : le reset lève la VM, la règle retournée avec elle, et le code lit
les cartes de la VM comme les siennes (`own_ips`, `mates`). Désormais, une telle règle (`_held_for_itself`)
doit être nommée dans `failed`, par son erreur, et nulle part ailleurs ; « gardée » reste exigé d'une
règle gardée pour une autre VM (M1962 tient cette moitié). Un nom se lit en mot entier :
`…-db-nic-0-0d0228` n'est pas trouvé dans `…-db-nic-0-0d0228-out`.

La relecture a sondé la première version de cet oracle, qui acceptait le nom dans n'importe quelle liste
du résultat. Le mensonge passait : une suppression refusée rangée dans `deleted`, quand une autre refusée
garde `swept_partial`. Aucun autre invariant ne lit `deleted`. M4414 réinjecte ce mensonge : il survit à
l'ancien oracle et l'oracle corrigé l'attrape. M4413 (une suppression refusée dite sans le nom de sa
règle) et M4414 sont attrapés par la séquence figée : la machine tire trop rarement ensemble un 403, un
échange d'adresse entre deux cartes et une règle retournée.

### Un blocage de périmètre que sa vérification n'a pas pu conclure (I3N)

La nuit « Invariants (deep) » du 12/11 (run 43207966449, sur 90f00faf, 10 000 exemples) est rouge sur
macOS seulement : « I3: perimeter block named ['db-nic-0'] of …/Db--01 uncovered; our perimeter on their
subnet cuts them off ». Le monde est `data_primary` : la carte primaire de Db--01 est sur le sous-réseau
data, et db-nic-0 sur le sous-réseau app, avec web. web est bloquée sur le sous-réseau app. Dans la
séquence trouvée, il y a d'abord un périmètre retourné laissé hors d'une passe, puis levé, puis le blocage
de web promu sept fois. Puis Db--01 est bloquée sur son propre sous-réseau, et son 13ᵉ appel répond 429.
C'est la lecture de nsg-data par laquelle sa vérification relit la paire qu'elle vient d'écrire. La
séquence se réduit à deux pas : le périmètre de web, puis celui de Db--01 avec cette panne.

**C'était le produit, pas l'oracle.** La vérification ne concluait pas (`verified: None`). `_block_ip_subnet`
gardait alors toutes les cartes hors du périmètre dans `uncovered_nics`, « not behind it, the IP still
reaches them », et perdait l'erreur. Or db-nic-0 est derrière le périmètre de web, qui coupe l'attaquant,
et rien d'elle n'avait été lu. AWS1b était un défaut de l'oracle, qui demandait plus que ce que l'adaptateur
pouvait savoir. Ici, la réponse affirme un fait qu'elle n'a pas lu : l'oracle (`_perimeter_cuts`) a raison
de la juger contre le monde. Aucune excuse ne lui a été ajoutée. **Correctif** (`providers/azure/blocks.py`) :
une vérification qui ne conclut pas (une de ses huit lectures en 429, ou une exception) ne prouve aucune
carte ouverte ni aucune carte tenue. Le blocage dit ses cartes non lues (`nics_unread`, avec l'erreur),
`blocked_partial` : jamais hors du périmètre (I3N), jamais `blocked` (I3P). La vérification suivante, une
fois lisible, dit laquelle : `held_by_perimeter` ou `uncovered_nics`.

**Ni macOS ni la casse n'en sont la cause.** Les mêmes tirages échouent sur Linux, et l'identifiant en
minuscules aussi (la séquence figée est jouée avec les deux). Db--01 est la seule VM de la machine dont une
carte peut être hors de son périmètre, ce qui explique son nom dans le message. L'état local est déjà
nommé par le nom en minuscules et une empreinte de l'identifiant. En CI, la machine est dérandomisée, et le
jeu tiré dépend du lieu (MUT4) : c'est la graine de macOS qui a tiré ce cas.

**Deux voisins, cherchés et trouvés.** Une sonde au connecteur a mis en 429 chaque appel du blocage de
périmètre, dans un monde où Db--01 est d'abord bloquée pour elle-même : une entrée fusionnée (RB1). Le
17ᵉ appel, la lecture du sous-réseau de db-nic-0 pendant la vérification, rendait encore db-nic-0
« non couverte », et l'oracle de la machine échouait. Le placement du blocage propre de db-nic-0 est sur
le NSG de son sous-réseau. Ce sous-réseau non lu, ce NSG manquait dans les vues de la carte :
`verify_block_ip` lisait « nsg-subnet ne gouverne plus db-nic-0 ». La règle était comptée manquante, la
carte ouverte, et la réaffirmation l'aurait réécrite sur une supposition (A0). Pourtant deux blocages à
nous la coupaient. `verify_isolation`, la levée, le déblocage et le reset lisent `subnet_unreadable` ; la
vérification d'un blocage ne le lisait pas. Elle dit maintenant la carte inconnue, « NSG du subnet
illisible », sauf si un autre placement la prouve bloquée. De même, `_perimeter_holds` répondait « no » sur
une telle carte : un périmètre posé sur son sous-réseau était lu absent. Il répond maintenant « unknown ».

**Ce qui restait ouvert, fermé par I3Q (#771).** Quand la vérification conclut `False` (une carte est
prouvée ouverte, ou le périmètre est contourné), `_block_ip_subnet` ne retirait d'`uncovered_nics` que les
cartes prouvées tenues (I3P, `test_a_perimeter_block_keeps_an_unread_nic_off_its_subnet_uncovered`). Une
carte non lue (illisible, `nics_unknown`, `perimeter_unread`) restait donc dite « atteinte ». La sonde l'avait
montré derrière un périmètre contourné : `allow-ssh` à 100 sur le sous-réseau data, des cartes illisibles
(429), et db-nic-0 dite non couverte alors que le périmètre de web la coupe. L'oracle n'y regarde pas, parce
qu'un contournement dit (`bypass`) l'exempte. Voir la section I3Q, après celle-ci.

**Mesures.** Figés dans `tests/unit/test_invariant_regressions.py` : la séquence de la nuit, telle que
trouvée et réduite, avec les deux formes de l'identifiant. Chacune des huit lectures de la vérification
est mise en 429 tour à tour, derrière le périmètre de web et sans rien qui coupe db-nic-0 : jugée par
l'oracle de la machine, et au connecteur. Un dernier test couvre la vérification qui lève. Sur l'arbre
d'`origin/main`, 29 de ces cas échouent. Les 8 cas « rien ne la coupe » de la machine y passent : la
réponse disait vrai dans ce monde. Pour les voisins : l'entrée fusionnée avec le 17ᵉ appel en 429 (par
l'oracle, et au connecteur), et `_perimeter_holds` sur une carte au sous-réseau non lu. Ces six cas
échouent sans leurs deux correctifs. Mutants M4860–M4869 (`scripts/mutants/I3N.py`) : le défaut revenu ; un
correctif qui affaiblit (`blocked` sur une inconnue) ; une excuse limitée aux cartes lues tenues ; la
vérification qui lève lue vérifiée, ou lue comme une preuve contre ses cartes ; la cause perdue ; puis
chaque voisin revenu, et l'autre côté du premier (la carte prise pour bloquée).

**La relecture (tour 1) a trouvé un défaut du premier correctif.** Dans `verify_block_ip`, sa liste par
carte s'appelait `unsure`. C'est aussi le nom de la liste `perimeter_unread` que remplit `_stand`, la
fonction imbriquée qui la capture. Chaque tour de carte la réaffectait. Ce que `_stand` avait mis pour une
carte était donc perdu à la carte suivante, et la réponse publiait la liste de la dernière (parfois des
noms de règles). Le cas : Db--01 bloquée pour elle-même sur ses deux cartes, la paire de db-nic-1 retirée,
son périmètre inconnu, puis db-nic-0, bloquée, parcourue après. La carte de la réaffirmation disait
« l'IP n'est plus bloquée », ce qu'I3P interdit d'une carte dont le périmètre n'a pu être lu. La liste
locale s'appelle maintenant `off_unsure`. Le cas est figé
(`test_a_nic_whose_perimeter_is_unknown_stays_unknown_when_another_nic_is_read_after_it`), et M4869
réintroduit la réaffectation. Ni la suite, ni la machine à 1000 exemples, ni les mutants d'alors ne
l'attrapaient. Les dix mutants sont attrapés.

### Une carte non lue est dite non lue, jamais « l'IP l'atteint » (I3Q)

Décidé par Jonathan le 12/11 (« La dire "non lue" »). C'est la branche `False` d'I3P, laissée ouverte par
I3N. **Le défaut.** Dans cette branche, `_block_ip_subnet` retirait de la liste les cartes prouvées tenues
(`blocked_nics`, `held_by_perimeter`) et gardait toutes les autres « not behind it, {ip} still reaches
them ». Parmi elles, une carte que la vérification n'avait pas lue. Et la réponse ne portait qu'une clé,
`uncovered_nics` ou `nics_unread` : un blocage qui avait les deux ne pouvait pas les dire.

**Le monde où l'oracle le voit**, sans rien lui ajouter. La carte primaire de Db--01 est sur le sous-réseau
data, avec un NSG à elle ; web est bloquée sur le sous-réseau app ; Db--01 est bloquée pour elle-même, puis
le client élargit à tous les ports l'`allow-https` du NSG de db-nic-1, avant notre deny. Le blocage propre
de db-nic-1 est contourné (le périmètre posé ensuite sur nsg-data la coupe encore) : la vérification conclut
`False`. Une lecture en 429 pendant cette vérification (les cartes, aux appels 14, 15 et 18 ; le sous-réseau
de db-nic-0, aux appels 19 et 22) laisse db-nic-0 non lue. Le blocage la disait « atteinte » ; le périmètre
de web et son propre blocage la coupent, et l'oracle (`_perimeter_cuts`) échoue : « I3: perimeter block
named ['db-nic-0'] of …/Db--01 uncovered; our perimeter on their subnet cuts them off ». Ici le
contournement est sur le NSG de la carte, pas sur celui du périmètre : la réponse n'a pas de `bypass`, et
l'oracle la juge.

**Le correctif** (`providers/azure/blocks.py`, et le tri dans `verify_block._sort_off_perimeter`). Dans la
branche `False`, trois sortes : prouvées tenues, hors des listes ; prouvées ouvertes (`open_nics` de la
vérification : rien de nous ne les bloque), dans `uncovered_nics`, la phrase « still reaches them » ; les
autres, dans `nics_unread`, chacune avec sa raison, la phrase « unread … unverified ». Les raisons : « périmètre
illisible » (`perimeter_unread`) ; pour `nics_unknown`, celle que la vérification donne
(`nics_unknown_why`) : « quarantaine illisible », « NSG du subnet illisible », « règles illisibles » ou
« préséance illisible » ; « cartes illisibles » quand la vérification n'a pas pu lister les cartes de la VM.
Les deux clés coexistent, la note dit les deux, et le statut reste `blocked_partial`. `nics_unread` reste une
chaîne, comme dans la branche `None` : la console et la carte de dérive la lisent ainsi. I3P tient : une carte
non lue n'est jamais dite couverte, et son test dit maintenant `nics_unread`, plus `uncovered_nics`.

**La relecture (tour 1) a trouvé un recul du premier correctif.** Un blocage de périmètre seul (aucun
placement de la VM) dont la paire est contournée (une `allow-ssh` du client à 100 sur son NSG) ou a disparu
avant sa vérification : `verify_block_ip` s'arrête là (`_block_bypassed`, « rules missing ») avant de juger les
cartes hors du périmètre. Aucune n'y est prouvée ouverte ni tenue, et le premier correctif les disait toutes
« non jugée … unverified ». Sur `main`, une carte que l'IP atteint vraiment y était dite atteinte, et c'était
vrai. Maintenant, le blocage demande lui-même chaque carte que la vérification n'a pas jugée, comme elle
l'aurait fait (`_perimeter_holds`) : tenue, hors des listes ; inconnue, « périmètre illisible » ; ouverte,
« still reaches ». La vérification elle-même ne change pas : la carte de dérive et la réaffirmation lisent ses
retours, et y joindre `open_nics` aurait fait dire « l'IP n'est plus bloquée sur db-nic-1 » d'une paire
disparue qui ouvre aussi les cartes derrière elle. Une carte qui a un blocage à elle n'est jamais demandée
ainsi : son périmètre seul ne prouve rien d'elle, elle reste non lue (« non lue »). Aucun chemin de
`verify_block_ip` n'y mène aujourd'hui (les placements sont lus carte par carte, ou les cartes dites
illisibles) ; un test le tient avec une vérification simulée. Et une paire disparue est dite par le blocage
(`missing_rules`, `blocked_partial`) : une carte tenue par le périmètre de web, sortie des listes, ne gardait
plus le statut partiel.

**L'oracle, durci, sans excuse.** Il lit déjà les deux clés ensemble (`said`). Il excusait toutes les cartes
hors du périmètre dès que `nics_unread` était dit ; il n'excuse plus que les cartes que `nics_unread` nomme (les
noms avant « ( »), et toutes seulement quand la chaîne n'en nomme aucune (une erreur, les cartes illisibles).
Une carte dite non lue n'affirme rien ; une carte laissée hors des deux listes est dite tenue, et jugée.
Les invariants restent verts à 500 exemples.

**Mesures.** Figés dans `tests/unit/test_invariant_regressions.py`, avec l'identifiant canonique et en
minuscules : les cinq lectures en 429, jugées par l'oracle et au connecteur, chacune avec sa raison exacte
(relue sans panne, la vérification prouve db-nic-0 bloquée, et le blocage dit `blocked`) ; puis les deux listes
dans un même blocage. La machine n'a qu'une carte qui puisse être hors d'un périmètre : le test donne à Db--01
une troisième carte, db-nic-2, sur le sous-réseau app (`_VMS`, pour ce test seul). db-nic-2 est ouverte, la
lecture du NSG propre de db-nic-0 répond 429 (27ᵉ appel) : `uncovered_nics` vaut `['db-nic-2']`,
`nics_unread` « db-nic-0 (périmètre illisible) », chacune avec sa phrase ; jugé par l'oracle, et au
connecteur. Pour la relecture : le monde du relecteur (`allow-ssh` à 100 sur le sous-réseau app, db-nic-1
dite « still reaches »), le même côté data, et derrière le périmètre de web (dans aucune liste) ; la paire
supprimée entre l'écriture et la vérification, avec et sans le périmètre de web ; la carte à blocage propre
non jugée. Sur `main` 5f10c599, 22 des premiers cas échouent, et le test d'I3P avec eux ; les deux cas de
l'oracle à trois cartes y passent, la réponse disant vrai dans ce monde. La console dit les deux, chacune sur
sa ligne (`tests/unit/test_console_blocks.py`). Mutants M5030–M5039 et M5075–M5079 (`scripts/mutants/I3Q.py`).

### Un blocage de périmètre dont la paire a disparu n'est jamais dit `blocked` (I3W)

Trouvé par la relecture 2 d'I3Q, reproduit sur le faux Azure ; un défaut de `main`, antérieur à I3Q.
**Le défaut.** Sur le chemin des placements de `verify_block_ip`, la paire du périmètre disparue va dans
`held_missing` quand rien d'autre ne manque. Db--01 a sa carte primaire db-nic-0 sur le sous-réseau app, avec
web, et db-nic-1 sur le sous-réseau data. Elle est bloquée pour elle-même, puis par périmètre (sans promotion),
et un tiers supprime la paire `glorfindel-block-<ip>` et `-out` de nsg-subnet entre l'écriture et la
vérification. Ses deux cartes sont tenues par son propre blocage : la vérification rend `True`, avec la paire
dans `held_missing`. Le blocage rendait `blocked`, « this IP is denied for ALL VMs on the subnet », et l'IP
atteignait web. Dans la branche `False` (le NSG propre de db-nic-1, son `allow-https` élargi par le client :
le blocage de Db--01 contourné là), la paire restait tue à côté de `uncovered_nics` (le constat 1 de la
relecture). Dans la branche `None` (une lecture en 429), la vérification rendait sans elle.

**Le choix : la vérification ne change pas de verdict.** Elle dit vrai de la VM : Db--01 reste bloquée par
son propre blocage. La faire rendre `False` sur la seule paire aurait fait dire à la carte de dérive « l'IP
n'est plus bloquée » de Db--01, et changé la base de `_worse`. Elle dit maintenant la paire à part, dans
chaque branche (`perimeter_gone`), une clé que ni `_block_drift` pour le reste, ni `_situation`, ni `_worse`,
ni la réaffirmation ne lisent : ce qu'elles lisent est inchangé, et la réaffirmation reposait déjà la paire
(`held_missing`). Le blocage la lit (`verify_block._say_gone`) : `blocked_partial`, `missing_rules` la paire,
et sa note dit « perimeter block written, then read missing or altered on Azure at its check (…): {ip} is no
longer denied by it for the VMs on the subnet until it is put back », jamais « denied for ALL VMs ». La moitié
de la paire partie, la note dit le sens perdu (« no longer denied outbound by it ») : l'autre sens reste refusé
à toutes les VM du sous-réseau. La paire illisible n'est jamais dite disparue (A0) ; la vérification la nomme
(`pair_unread`), et la tête dit « its rules unread at its check (…): whether it holds for the VMs on the subnet
is unverified », plus « denied for ALL VMs ». Une carte ajoutée depuis et laissée à cette paire (une promotion
lui a ôté son propre blocage) est inconnue (« périmètre illisible »), jamais « no rule of this block on it » ni
reposée sur une supposition : la paire la tient peut-être (relecture, tour 2) ; la fenêtre de promotion de la
console dit la paire illisible sur sa ligne. La carte de dérive, quand la vérification est vraie et la paire
disparue, dit « l'IP reste bloquée sur Db--01 ; sur les autres VM derrière nsg-subnet, la règle de périmètre
ne tient plus » (« … en sortie », « … en entrée » pour une moitié) : avant, « l'IP reste bloquée », vrai de la
VM, muet sur le sous-réseau. Elle nomme le NSG de la paire (`perimeter_nsg`) : une carte tenue par le
périmètre d'un autre sous-réseau l'est par une règle du même nom.

**Sans carte hors du périmètre, rien n'est relu.** Le blocage ne vérifie après son écriture que si la VM a
une carte hors du périmètre. Pour une VM tout entière sur le sous-réseau, sa réponse s'appuie sur l'écriture
seule, comme avant : une paire ôtée à ce moment est vue à la passe suivante de la réaffirmation.

**Une carte n'est plus nommée comme une règle** (le constat 2). La vérification met le nom court d'une
carte sans règle du blocage dans `missing_rules`, une convention que la carte de dérive lit. Elle dit
maintenant lesquelles sont des cartes (`missing_nics`) ; le blocage les sépare : `missing_rules` les règles,
`missing_nics` les cartes, chacune avec sa phrase. Avant, une promotion dont la paire avait disparu disait
« Rules of this block missing on Azure: db-nic-0, glorfindel-block-…, …-out ». La fenêtre de promotion de
la console dit les deux, chacune sur sa ligne ; elle disait une carte non couverte et taisait la paire
disparue à côté.

**L'oracle, durci, sans excuse.** Il lit la paire comme le faux Azure la tient à la réponse, jamais ce que le
code en dit : disparue, le blocage doit dire `blocked_partial` et la nommer, dans `missing_rules` ou dans
`pair_unread`. Avant, une paire disparue n'était jugée qu'au travers d'une VM voisine atteinte, jamais sur un
sous-réseau sans voisine. Qui l'a ôtée : la machine ne fait agir aucun tiers au milieu d'une opération, et une
paire absente à la réponse ne peut venir que du blocage lui-même. Le premier correctif excusait les voisines
dès que la réponse disait la paire disparue : la relecture (tour 1) l'a démontré, un blocage qui n'écrivait
pas sa paire (ou son `-out` seul), et que sa vérification lisait « manquante », passait. C'était une excuse.
L'oracle n'excuse plus que ce qu'un tiers posé par le test a ôté (`world_deleted`, remis à zéro par `_before`,
rempli par le crochet de la régression), et rien d'autre ; sinon : « I3: perimeter block lost its own pair … ».
Le deuxième correctif excusait aussi toute panne tirée pour l'opération : la relecture (tour 2) a montré qu'avec
la paire jamais écrite, 77 cas jugés sur 144 passaient, dont 75 où la panne n'avait pas joué. Une panne coupe
court les écritures du code, elle n'ôte aucune règle : l'excuse est retirée, et la machine à 500 comme les
régressions restent vertes sans elle. Une paire dite illisible (`pair_unread`) n'est acceptée qu'après une panne
qui a joué pendant l'opération (`fault_played`, posé par `_run`). Et il excuse sens par sens : une moitié partie laisse l'autre sens des voisines jugé,
et les cartes de la VM nommées sans règle du blocage (`missing_nics`, une promotion) ne sont exemptées que
dans les sens excusés. Les invariants restent verts à 500.

**Mesures.** Figés dans `tests/unit/test_invariant_regressions.py`, avec l'identifiant canonique et en
minuscules : la paire supprimée entre l'écriture et la vérification, entière ou à moitié, branche `True` et
branche `False`, blocage et promotion, jugées par l'oracle (puis une réaffirmation et une vérification, jugées
comme la machine les juge) ; la même séquence sans tiers, où un blocage qui perd sa paire est pris
(`test_a_perimeter_block_beside_a_vm_block_is_judged_on_its_own_pair`) ; au connecteur, la note, web atteinte,
la vérification inchangée, la carte de dérive en `human_only`, la repose en `non_disruptive`, puis le blocage
de nouveau entier ; une moitié de paire, le sens perdu dit par la note et par la carte ; la branche `None`
(les cartes illisibles, les règles d'un placement illisibles, la paire elle-même illisible, nommée, jamais
dite disparue) ; la promotion, la carte séparée des règles ; la fenêtre de la console
(`tests/unit/test_console_blocks.py`). Le cas d'I3Q de la paire disparue d'un périmètre seul dit maintenant
la nouvelle tête. Le mutant de la relecture (la paire, ou son `-out`, jamais écrite) est pris par la machine :
« I3: perimeter block lost its own pair … », sans panne et sous une panne tirée qui ne joue pas (la 15ᵉ
écriture, `test_a_perimeter_block_under_a_fault_that_never_plays_is_judged_on_its_own_pair`). Rejoué à la main
avec l'ancienne excuse de panne rétablie, ce dernier cas passe, 8 sur 8 ; sans elle, il est pris, 8 sur 8. La
promotion dont la paire est illisible ne dit aucune carte sans règle
(`test_a_promotion_whose_pair_is_unread_names_no_nic_without_a_rule`), et la console dit la paire illisible.
Mutants M5088–M5097, M5105–M5109 et M5115–M5119 (`scripts/mutants/I3W.py`) ;
M5033 et M5078 d'I3Q suivent le code déplacé.

### Un blocage dit disparu hors de sa carte, ses règles supprimées depuis (L1N)

La nuit « Invariants (deep) » du 13/11 (run 43413897995, sur dc924214, 10 000 exemples) est rouge sur
ubuntu et sur macOS : « L1: the block on …/Db--01 vanished from Azure; the reassertion neither put it back
nor said so » (ubuntu), la même pour web (macOS). Les deux séquences finissent par `a_hold_moved_under_it`
(MUT4), sa branche `gone`.

**Ni une régression, ni JUG2c.** Les deux séquences ont été rejouées par une sonde temporaire, gardée hors du
dépôt, telles qu'Hypothesis les a imprimées. Chaque règle y est appelée avec ses tirages, dans l'ordre
imprimé, et fait ses propres vérifications. Les huit `@invariant` sont appelés après chaque pas, comme
Hypothesis les a imprimés : après la construction et après chaque règle, sauf la dernière, celle qui échoue.
Puis vient la remise à zéro (`teardown`). La réduction, elle, passait par `_replay` et ses trois invariants
entre les pas (ci-dessous, « Mesures »). Ainsi rejouées, les deux
séquences échouent de même sur 90f00faf (la nuit verte du 12/11), sur dc924214 et sur `origin/main`
c542b66d. Aucun commit entre les deux nuits ne fait basculer : la nuit tire une graine neuve à
chaque passage (SEED1), et celle du 12/11 n'avait pas tiré ce cas. JUG2c (#793) ne met en file que la
notification du webhook. La carte, elle, est écrite dans le magasin d'escalades pendant la passe
(`escalations.record`, que `_alert` appelle) : l'oracle de L1 (`escalations.pending()`) lit bien ce que le
produit écrit.

**Le monde.** La configuration tirée donne comme accès d'investigation (`forensic`) l'adresse de
l'attaquant elle-même. La quarantaine laisse donc passer l'attaquant (`_quarantine_blocks` ne répond pas
`blocks`). Le blocage de la VM est sur le NSG propre de la carte, et ce NSG n'est plus sur la carte : la
quarantaine a pris sa place. La vérification nomme la règle disparue,
« glorfindel-block-… (nsg-db-nic-0 ne gouverne plus db-nic-0) », et la carte de dérive le dit. Réduite à la
main (chaque règle retirée tour à tour tant que L1 échoue), la séquence d'ubuntu tient en trois pas. D'abord
`gone` sur Db--01, qui retire de nsg-tier les règles de db-nic-1 ; la carte dit les trois règles disparues.
Puis l'acquittement de la carte. Puis `gone` de nouveau, qui retire cette fois de nsg-db-nic-0 les règles de
db-nic-0. Celle de macOS tient en quatre pas, avec la même fin.

**C'était le produit, pas l'oracle.** L'oracle tient l'acquittement pour dit tant que les règles de l'entrée
sont, sur Azure, celles qu'il a vues à l'acquittement. Il le lit dans le journal du test (`_ack_holds`, RB1,
L1G), jamais dans une marque du code. Ici, les règles de nsg-db-nic-0 étaient là à l'acquittement, et elles
ont été supprimées depuis. C'est la règle que L1G (#461) a donnée au produit : une règle que la carte a lue
sur Azure et nommée « disparue » pour autre chose, puis supprimée, est une règle de plus partie. Mais sur ce
chemin, la vérification nommait la règle sans lire le NSG : rien d'elle dans `rules_seen`. Les deux
lectures étaient donc identiques par les seuls noms, `_worse` répondait « pas pire », et la passe se taisait.
Le défaut existe depuis L1G : `rules_seen` ne lit que les listages déjà faits, et ce chemin n'en faisait pas.
Pour l'opérateur, ce silence dure tant que le NSG reste hors de la carte. La levée le lui rend alors sans le
blocage.

**Le correctif** (`providers/azure/verify_block.py`). Une carte dont les placements sont tous sur des NSG qui
ne la gouvernent plus fait lister ces NSG avant d'être dite perdue. Ce listage sert à `rules_seen` seulement,
et le verdict ne change pas : ce NSG ne gouverne rien de la carte. Illisible (un 429), ses règles restent hors
de `rules_seen`, comme avant, jamais lues absentes (A0). La quarantaine qui coupe l'attaquant lisait déjà ces
NSG (`held_missing`, A0). Le cas voisin est couvert aussi : le propriétaire ôte le NSG de la carte, sans
isolation. Aucun oracle n'est touché.

**Le cas resté ouvert de MUT4.** Un tirage de MUT4 à 2 000 séquences avait échoué une fois, sans réduction,
avec le même message pour web. Il n'a pas été retrouvé, et rien ne dit qu'il ait la même cause.

**Mesures.** Figés dans `tests/unit/test_invariant_regressions.py` : les deux séquences telles que trouvées et
réduites, rejouées par `_replay`. Chaque règle y est appelée avec ses tirages, dans l'ordre, et fait ses
propres vérifications. Ce sont les affirmations après chaque changement (`_claims_after_a_change`) et celles
de la règle `verify` (`_check_claims`). C'est I2 par auteur dans certaines règles (`_check_authors`, par
`_release`, `_lose_state`, `_tags_lost`, `_record_lost`, `_untied` et `_held_unknown`). Ce sont enfin les
oracles de la réaffirmation après sa passe, dont celui de L1 qui échouait. Après chaque pas, trois seulement
des huit `@invariant` de la machine : I1, I2 sur la configuration du client, I6. À la fin, la remise à zéro
(`teardown`) : I7, dont le balayage des orphelines (aucune VM coupée par la règle d'une VM supprimée), puis I2
par auteur. Les quatre autres `@invariant` ne sont jamais rejoués, ni entre les pas, ni à la fin : I3 tiré
tour à tour (`every_claim_is_true`), I4, U1 tel que la machine le dit (`orphans_are_reported`) et L3. I3
n'existe donc ici que par les affirmations des règles. Au connecteur, la règle lue là où elle est, sa
signature puis `None` une fois supprimée, le verdict inchangé, derrière la quarantaine ouverte et le NSG ôté,
avec l'identifiant canonique et en minuscules. Le NSG en 429 laisse ses règles hors de `rules_seen`, et le
verdict reste le même. À la réaffirmation, en `human_only` : la carte acquittée, une passe muette, puis la
suppression dite de nouveau, avec la quarantaine et sans elle. Sur `origin/main` c542b66d, 10 de ces 11 cas
échouent. Seul passe le cas du 429, qui fige ce qui ne change pas. Mutants M5195–M5200
(`scripts/mutants/L1N.py`) : le défaut revenu ; le NSG listé mais hors du cache que `rules_seen` lit ; la
lecture d'un seul côté (en quarantaine, ou hors d'elle) ; un correctif qui durcit à tort (ce NSG illisible
rend la carte inconnue) ; un NSG illisible lu vide, ses règles dites supprimées sur une supposition. Les six
sont attrapés.

**Les preuves complétées (L1Nb, #802).** La relecture de L1N a relevé deux trous, et le produit n'a pas
bougé. Les cas figés n'avaient qu'un placement hors de la carte : une lecture du seul premier NSG (`off[:1]`)
survivait à tous. Un cas neuf en a deux, sur deux NSG. Db--01 est bloquée ; le propriétaire remplace le NSG de
db-nic-0 (nsg-db-nic-0 par nsg-db-nic-0-b), et la VM est bloquée de nouveau. L'entrée nomme alors la paire
sur chacun (`_merge_placements`). Puis aucun des deux ne gouverne plus la carte : derrière la quarantaine
ouverte, ou le second ôté à son tour. Les deux sont lus pour `rules_seen`, chacun pour lui-même. Les règles
de l'un supprimées, il est lu `None` et l'autre reste lu, le verdict inchangé. L'un en 429, ses règles
restent dehors et l'autre est lu quand même. À la réaffirmation, la carte acquittée est redite quand l'un ou
l'autre perd ses règles. Le second trou : le 429 n'était figé que derrière la quarantaine. Il l'est aussi
pour la carte détachée, avec les mêmes affirmations. Les deux variantes en ont deux de plus : la règle
`-out` reste dehors elle aussi, et la lecture d'avant le 429 voyait bien la règle. Ces 13 cas sont verts sur
`origin/main` 41e480c4 : aucun ne trouve de défaut. Ils sont construits au connecteur, pas tirés par la
machine. Elle ne pose jamais sur une carte un autre NSG que celui de sa conception ou notre quarantaine, et
n'en ôte jamais le NSG propre sans isolation : seule la quarantaine est détachée. La variante détachée est
donc construite à la main, comme dans L1N. Le monde à deux placements est pourtant atteignable par la vraie
watch. Une seconde détection bloque de nouveau, ou la réaffirmation hors `human_only` réécrit le blocage
(`_rewrite_block`, `glorfindel/reassert.py`), et `_merge_placements` garde l'ancien placement à côté du
nouveau. Mutants M5250–M5254 (`scripts/mutants/L1Nb.py`), les cinq attrapés. Le premier NSG seul lu
(`off[:1]`), ou le dernier seul : la suppression de l'autre se tait. Hors quarantaine, le NSG illisible rend
la carte inconnue (M5199 de L1N, du côté que le 429 figé ne voyait pas). Hors quarantaine encore, ce NSG
illisible est lu vide. Et le premier NSG illisible arrête la lecture des suivants. Seuls les nouveaux cas
attrapent M5250, M5251 et M5254 ; le 429 détaché attrape M5252 et M5253, que le 429 derrière la quarantaine
laisse vivre.

**L'oracle précisé, cette fois (L1Nc, #795).** Après les deux correctifs produit, la nuit restait rouge sur L1,
et la cause était dans l'oracle, pas dans le produit. Un blocage fusionné (le périmètre et la VM), sa paire de
périmètre disparue et la perte acquittée ; puis l'une des propres denies de la VM — toujours là, sur son NSG
dédié, en vigueur à l'acquittement — tournée en allow depuis. Le produit le dit, un contournement, par sa
carte « contourné » ; mais l'oracle `_ack_holds` comparait les règles de l'entrée à l'acquittement par leurs
octets bruts (`_block_rules_now != seen`) et lisait l'acquittement rompu, exigeant une carte « a disparu »
pour une règle qui n'avait pas disparu. L1 parle de règles parties : l'acquittement d'une disparition tient
désormais tant qu'aucune règle vue présente n'a disparu depuis — la paire de périmètre supprimée en plus, les
règles d'un NIC supprimées, redites (L1N reste strict) —, tandis qu'une règle toujours présente mais tournée
est un contournement, du ressort des invariants de contournement et dit par la carte du produit, pas une
disparition neuve que L1 réclamerait deux fois. La séquence figée (`test_invariant_regressions.py`) appelle
l'oracle des deux façons : une deny tournée après l'acquittement n'est pas pire, une règle partie depuis le
rompt. Mutants M5471–M5476 (`scripts/mutants/L1Nc.py`) : l'oracle resserré à tort (les octets bruts de
nouveau, la présence-à-l'acquittement ôtée, la disparition lue à l'envers) ou relâché jusqu'à être complaisant
à L1N (le garde-fou ôté, exigé de toute règle, une règle partie lue « encore dite »). Les six sont attrapés.

**Une quarantaine qu'on ne sait pas juger (L1Nd, #795).** La nuit du 15/11 (run 43706627533, sur b5c10b29)
était rouge sur les deux systèmes. La séquence d'ubuntu était celle de L1Nc. Celle de macOS, sur api, se
rejoue à l'identique sur `main` 4d351ef5 : « L1: the block on …/api vanished from Azure; the reassertion
neither put it back nor said so ». La graine posée sur la classe (`reproduce_failure`), le temps d'un essai,
échoue sur la passe de `block_turned_then_reasserted`, dans `turned_then_address_reused`. Elle passe une fois
le correctif posé. Hypothesis dit alors `DidNotReproduce` : la règle continue au-delà du pas qui échouait.

*Le monde.* Réduite à la main, chaque règle retirée tour à tour tant que L1 échoue sur api, la séquence tient
en cinq pas. api est bloquée, puis isolée dans la quarantaine (northeurope). Les règles du blocage sont sur
nsg-api-nic, le NSG propre de la carte, hors de la carte. Le client supprime ce NSG, ce qu'Azure permet : il
ne gouverne plus rien. Puis la configuration devient illisible. La quarantaine n'est alors plus jugeable :
ses denies tiennent, mais son accès d'investigation vient de la configuration, inconnu (`_quarantine_state`,
U4). `_quarantine_blocks` répond `unknown`. Aucun placement de la carte n'est sur un NSG qui la gouverne, et
la vérification disait « blocage non vérifiable : règles illisibles (api-nic: nsg-glorfindel-quarantine-…) »,
sans lire les règles hors de la carte. La passe en faisait une carte « non vérifiée » (`review_unverified`),
jamais une carte du blocage. La disparition restait tue tant que la configuration restait illisible.

*Le produit, pas l'oracle.* `_block_vanished` lit le monde du faux : aucune règle du blocage n'est plus sur
Azure. C'est un fait, et l'inconnu de la quarantaine ne le rend pas inconnu : le NSG supprimé se lit vide
(`_list_rules`, un 404), jamais illisible. Ne pas savoir si la quarantaine coupe l'attaquant n'autorise pas à
taire ce qu'on lit (A0). Ce n'est pas une régression : la séquence réduite échoue de même sur v0.5.13 et sur
v0.5.0 (02/11). La branche de l'inconnu est plus ancienne encore : I4B (#333) n'a fait que la déplacer dans ce
fichier. Les nuits la tirent rarement : il faut le blocage, l'isolation, le NSG supprimé et la configuration illisible, sur la même VM.
C'est la branche sœur de L1N. L1N avait corrigé la quarantaine qui laisse passer l'attaquant (son NSG lu pour
`rules_seen`). La quarantaine qui coupe lisait déjà les règles (`held_missing`). Restait l'inconnu.

*Le correctif* (`providers/azure/verify_block.py`). Les règles des placements hors de la carte sont lues
là aussi. Parties ou altérées, elles vont dans `missing_rules`, et le verdict devient `False`. La carte reste
dans `nics_unknown` (« quarantaine illisible »), jamais dans `open_nics`. La carte de la passe dit donc « a
disparu d'Azure (…) — on ne sait pas si l'IP est encore bloquée sur api-nic », comme là où un périmètre est
illisible (`_lost`, I3P). Illisibles (un 429), les règles restent inconnues, le verdict « non vérifiable »
comme avant. Hors `human_only`, la passe tente de les reposer : configuration illisible, la liste
`never_block` l'est aussi, et le refus est dit (« le reposer a échoué »). La configuration lisible de
nouveau, la quarantaine coupe l'attaquant, et les mêmes règles passent dans `held_missing` : pas pire, pas
de carte de plus.

*Mesures.* Figés dans `tests/unit/test_invariant_regressions.py`, d'abord la séquence telle que trouvée,
rejouée par `_replay`. La règle qui échouait continue au-delà ; ses tirages d'après sont choisis et dits.
Puis la séquence réduite, dans les deux modes. Au connecteur : le NSG supprimé, ses règles seules supprimées,
sa deny tournée en allow. Chaque fois, avant le geste du client, « non vérifiable » ; après, les règles
nommées, la carte inconnue, jamais ouverte. Le 429 laisse tout inconnu. À la réaffirmation, en `human_only` :
dite une fois, acquittée, une passe muette, puis la configuration rendue, sans carte de plus. Le monde à deux
placements de L1Nb, l'un ou l'autre NSG vidé : chacun est lu. Sur `main` 4d351ef5, 9 de ces 10 cas
échouent ; seul le 429 passe, il fige ce qui ne change pas. La machine est verte à 500 exemples. Mutants
M5477–M5484 (`scripts/mutants/L1Nd.py`) : le défaut revenu ; les règles parties tenues pour gardées (le
verdict « non vérifiable » de nouveau) ; la deny tournée ignorée ; le 429 lu absent ; la carte dite ouverte ;
un seul des deux placements lu (le premier, le dernier) ; la carte ôtée de l'inconnu une fois une règle dite
partie. Les huit sont attrapés.

### Une isolation écrite en entier, coupée dans sa coupure de sessions, remplace la levée (I9A)

La nuit « Invariants (deep) » du 14/11 (run 43585550169, sur f0df21d1, 10 000 exemples) est rouge sur
ubuntu : « I9: the reassertion isolated …/web again mid-release ». La base Hypothesis restaurée en cache
(`.hypothesis-invariants`) la rejoue ensuite dans la CI de chaque PR (run 43588496900, celle de RAN1b, la
même séquence). Le `_Resp` sans `close` du même journal est le bruit d'un faux de
`tests/unit/test_bench_snapshot.py` (un avertissement de `tempfile` au ramasse-miettes), sans lien.

**Le rejeu.** Sonde temporaire, hors du dépôt : la séquence telle qu'imprimée, ses tirages dans l'ordre, le
monde tiré (`forensic` vide cette fois), les huit `@invariant` après la construction et après chaque pas.
Elle échoue de même avec les trois de `_replay`. Réduite à la main (chaque règle retirée tour à tour tant
qu'I9 échoue), elle tient en quatre pas. `bare_with_an_unknown_original` sur web, branche
`isolate+release` : la carte reste en quarantaine, son original inconnu (I8F, `release_failed`). La levée
n'est pas finie, et le journal du test la tient en cours. Puis `isolate` sur web, avec un crash au 8e
appel. La carte est déjà dans la quarantaine : rien à écrire sur Azure. L'isolation s'écrit en entier (son
état réécrit, sans les marques de la levée), puis coupe les sessions : le crash tombe là (`vm.get` de
`drain_connections`). Puis quelqu'un ôte la quarantaine de la carte. Enfin Db--01 est isolée, et la
réaffirmation, en `non_disruptive`, remet la quarantaine sur web.

**C'était l'oracle, pas le produit.** La réaffirmation remet l'isolation que l'opérateur a demandée en
dernier, et que le produit a écrite en entier : c'est ce qu'elle doit faire (« une isolation entière
réécrit son état sans `release_failed` ni `releasing_at` », plus bas, L1B). Mais le journal du test ne
finissait une levée que sur une isolation qui avait écrit sur Azure (`len(self.fake.journal) > writes`),
ou qui répondait `isolated`. Ici, elle n'avait rien eu à écrire sur Azure, et le crash lui a pris sa
réponse. La règle date d'A0 (a34a9aac, 13/10). Le cas est atteignable depuis
`bare_with_an_unknown_original` (791c6b34, 27/10, I8F) : la séquence réduite échoue de même sur cet arbre,
sur 90f00faf (la nuit verte du 12/11) et sur `origin/main` 77e38479. Ce n'est pas une régression, mais un
tirage neuf (SEED1).

**Le correctif**, tiré du journal du test (A0). Le test enveloppe déjà les écritures d'état
(`chaotic_write`). Il y note désormais chaque écriture arrivée sur le disque, avec le dossier et le
`resource_id` qu'elle porte (`_Chaos.saved`, `saved_state_of`), avant qu'une faute « after » ne tombe. Une
isolation qui a écrit l'état de la VM finit la levée, comme celle qui a écrit sur Azure. Le contenu des
marques n'est jamais lu : `release_failed` n'est cru nulle part. Le produit pose un état une fois
l'isolation entière, ou un état partiel, qui retient lui-même la réaffirmation (`partial`,
`_held_by_an_operation`). Cet état partiel peut venir sans aucune écriture sur Azure : il compte les cartes
déjà en quarantaine (`kept = done + …`, `providers/azure/isolation.py`, et de même sur AWS). C'est le cas
d'une VM à deux cartes dont la première est déjà en quarantaine et la seconde échoue avant toute écriture.
Une isolation coupée avant toute écriture laisse la levée en cours, et I9 continue de la tenir. Le même
journal est posé sur le monde AWS (`tests/unit/test_invariants_aws.py`), par symétrie, et n'y est pas
mesuré : aucun cas figé ne passe par sa ligne de `_isolate`. Sur AWS, une lecture suit pourtant
l'écriture de l'état (`_check_isolation`), et une faute qui y tombe traverse son `except Exception`.

**Mesures.** Figés dans `tests/unit/test_invariant_regressions.py` : la séquence telle que trouvée, et
réduite, rejouées par `_replay`. S'y ajoutent les deux côtés du journal corrigé, sur la levée partielle de
web. Un crash dans la coupure de sessions, puis un crash juste après l'écriture de l'état, remplacent la
levée : la quarantaine ôtée est remise. Un crash à l'écriture de l'état, avant qu'elle n'arrive, laisse la
levée en cours : la réaffirmation laisse la carte telle quelle. La preuve est dans ce comportement (la
quarantaine remise, ou non) ; la marque `release_failed` n'y est lue qu'en diagnostic. Sur `origin/main` 77e38479, quatre de ces
cinq cas échouent. Seul passe le dernier, qui fige ce que la correction ne relâche pas. Mutants
M5321–M5322 (`scripts/mutants/I9A.py`), le produit inchangé. M5321 : une levée laissée partielle ne retient
plus la réaffirmation, et le cas « coupée avant son état » l'attrape (I9 tient toujours). M5322 : une
isolation écrite en entier garde la marque de la levée, et la quarantaine ôtée n'est plus remise. Les deux
sont attrapés. M13 (la réaffirmation ignore une levée commencée) reste attrapé par la machine, 2/2 à 200.

### Une levée refusée au verrou, dans une course, n'est pas en cours (MAC1)

La nuit « Invariants (deep) » du 24/11 (run 45406956708, sur 79a5f111, graine 397333194, 10 000
exemples) est rouge sur macOS seulement : « I9: the reassertion isolated …/rg-app1/…/batch again
mid-release ». Hypothesis a cessé de réduire au bout de cinq minutes : 15 règles. Rejoué sur Linux, le
blob dit `DidNotReproduce`.

**Où le chemin diverge.** Aucun tirage ne diffère : les 410 choix du blob sont consommés un à un, chacun du
même type et de la même valeur, sans désalignement (une sonde sur `ConjectureData._draw`) ; puis la
séquence, qui n'échoue pas sur Linux, en réclame un de plus — d'où le message. Ce qui diffère est l'ordre
d'un listage de répertoire. La réaffirmation lit les blocages dans l'ordre de `Path.glob` (`active_blocks`,
comme le notait déjà M2980), et le système de fichiers le décide. APFS, le volume des runners macOS
(insensible à la casse), liste un répertoire par un hachage de chaque nom : le CRC-32C de sa forme UTF-32
normalisée (NFD) et repliée, complémenté, ses 22 bits bas (Apple File System Reference,
`j_drec_hashed_key_t`). ext4 le fait par un hachage à lui, dont la graine est propre à chaque système de
fichiers. La première divergence tombe au septième pas, la course levée ∥ réaffirmation sur
`rg-app1/batch` (entrelacement 42735696) : `blocks/` liste `web--029ca9bc`, `batch--13076a41`,
`web--8c80877a`, `batch--d221ceb4` sur l'ext4 du poste, et `batch--d221ceb4`, `web--029ca9bc`,
`batch--13076a41`, `web--8c80877a` dans l'ordre d'APFS. Simulé sur Linux (`Path.glob` trié par ce
hachage), le blob reproduit l'échec de macOS, règle pour règle ; trié par nom, à l'envers, ou dans six
ordres au hasard, non. Trier par nom ne simule donc pas APFS : la piste écartée le 25/11 l'avait fait.

**Les autres pistes, écartées par la mesure.** Le rejeu sur Linux, avec le `flock` de Linux, échoue dès
que l'ordre d'APFS est posé : rien d'autre n'est nécessaire. Le `flock` d'abord : dans la machine, tout
est dans un seul processus, et le verrou de thread est pris avant le `flock`, qui n'est donc jamais
disputé entre deux fils. `spawn` contre `fork` : la machine ne lance aucun processus, ses courses sont des
fils (`_Scheduler`). Les `mtime` : sur l'ext4 du poste, 20 fichiers écrits d'affilée portent deux
horodatages distincts, quand APFS les donne à la nanoseconde. Des `mtime` fines simulées (un `os.utime`
croissant après chaque `os.replace`) ne reproduisent pas l'échec. Les chemins temporaires
(`/private/var`) : le rejeu sur Linux n'en a pas et reproduit. `os.replace` : son ordre est le même.
Enfin, aucune branche sur `sys.platform` dans `glorfindel/`, `eregion_core/`, ni dans le monde du test.

**C'était l'oracle, pas le produit (c).** Deux VM du même nom, `batch`, dans `rg-app1` et `rg-new`
(l'adresse d'une VM supprimée réutilisée, deux fois), partagent le verrou du nom. Dans l'ordre d'APFS, la
réaffirmation de la course tient ce verrou pour les deux homonymes à la suite. La levée de celle de
`rg-app1` l'attend ses 40 tours (`_scheduled`, l'attente bornée d'un écrivain, SEC-H), puis renonce :
`TimeoutError`, rien d'écrit, ni sur Azure ni dans l'état. La VM reste isolée, en entier. Le journal du
test, lui, marquait la levée en cours avant la course et ne la finissait que sur « released » : la levée
refusée y restait en cours pour toujours. Plus tard, ses règles ôtées, la passe en `non_disruptive` remet
l'isolation : c'est ce qu'elle doit faire pour une VM isolée, et I9 y lisait une levée défaite.
`_release`, seul, avait déjà la bonne règle : une levée en échec qui n'a rien écrit sur Azure n'a rien
commencé. La course ne l'avait pas, faute de savoir laquelle des deux opérations avait écrit.

**Le correctif**, tiré du journal du test (A0). Le journal du faux Azure note désormais qui a fait chaque
écriture : le nom du fil qui a appelé l'API (`fake.journal.by`). Après une course, une levée ou un reset
en échec dont le fil n'a rien écrit sur Azure n'a rien commencé (`_refused_lifts_started_nothing`). La VM
reste en cours si elle l'était avant la course, ou par l'autre levée. Une écriture faite par un fil
qu'aucune des deux opérations ne nomme n'est rattachée à rien : aucune VM ne sort alors d'« en cours »
(le sens sûr, de la relecture). Le journal garde ses auteurs au pas de ses entrées, quelle que soit la
façon d'en ajouter, et `_writers` le vérifie. Le même journal est posé sur le
monde AWS (`tests/unit/fake_aws.py`, le `_race` de `tests/unit/test_invariants_aws.py`), par symétrie, sans
y être mesuré : aucun cas figé n'y passe. Le produit est inchangé. Le défaut
n'est pas propre à macOS : tout ordre de listage qui donne ce verrou aux deux homonymes à la suite
l'atteint, celui d'un autre ext4 compris. Mais l'ordre d'un listage n'est pas tiré par la machine : une
graine rejouée sur un autre système de fichiers peut ne pas suivre le même chemin.

**Mesures.** Figé dans `tests/unit/test_invariant_regressions.py`, dans l'ordre d'APFS simulé
(`apfs_listing_order`), ce que la CI sur ubuntu garde : la séquence réduite de 15 règles à 6, et le réseau
à la NIC de web, celle de db-nic-1 et nsg-edge (`test_a_release_refused_at_the_lock_in_a_race_is_not_under_way`).
Sans le correctif, elle échoue sur `origin/main` 1604b8d8 avec le message de la nuit ; avec lui, elle
passe. Son entrelacement n'est plus celui de la nuit (42735696) mais 430. RSM3 (#1169) a donné à la
réaffirmation une lecture de plus sous le verrou du web supprimé : sa VM est-elle partie (`vm_gone`) ?
Ce tour de plus décale les tirages de l'ordonnanceur, et dans l'entrelacement de la nuit la levée prenait
alors le verrou de `batch` pendant que la passe tenait celui de `web` : le scénario n'avait plus lieu. 430
(cherché sur 0–599, avec 502) refuse la levée avant RSM3 comme après, rouge sans le correctif et vert
avec. Les 15 règles telles qu'imprimées, rejouées par une sonde hors du dépôt, échouent de même et
passent de même. Depuis la graine seule, sans le blob : la machine entière, graine 397333194, 2 000
exemples, l'ordre d'APFS simulé, l'ancien oracle, retrouve l'échec de la nuit sur Linux (même message,
mêmes deux règles, en 8 min) ; avec le correctif, elle est verte (2 000 exemples, 11 min), comme dans
l'ordre de l'ext4 du poste (graine 397333194 et graine tirée 526078457, 2 000 exemples chacune). Mutant M7576
(`scripts/mutants/MAC1.py`) : un écrivain refusé au verrou de la VM continue sans lui, à côté de la
réaffirmation qui le tient. La levée de `batch` lève alors quand même, et la séquence figée l'attrape.
La règle du journal est testée seule, sur cinq cas (`test_a_lift_leaves_under_way_only_when_it_started_nothing`) :
refusée sans rien écrire, elle sort ; ayant écrit, à côté d'une autre levée de la VM, en cours avant la
course, ou devant l'écriture d'un fil inconnu, elle reste. M7577 retire le sens sûr, et ce test l'attrape.

### Une levée coupée à la règle des ports de la probation n'a rien levé (N1228c)

Le run planifié « Mutants » de `main` du 25/12 (run 51716417710, tranche 8/14, graine 396511322, sur c4b75196f, #2207),
sur le code non muté : « I9: the reassertion isolated …/Db--01 again mid-release ». Vingt pas, réduits à la main à
quatre : Db--01 isolée par règles ; `glorfindel release` coupée par un crash ; le client change l'adresse de
db-nic-0 ; la réaffirmation, en `non_disruptive`, remet l'isolation sur la nouvelle adresse.

**C'était l'oracle, pas le produit.** Une levée écrit et relit d'abord la règle des ports de la probation
(`glorfindel-probation-*`, LEV4 §7.5), la VM encore entière dans son isolement. Coupée là, elle n'a rien ôté : la
réaffirmation garde à raison l'isolement que l'opérateur avait demandé. Le journal du test tenait la levée pour
commencée dès sa première écriture sur Azure, quelle qu'elle soit. **Ancien** : les mêmes tests sont rouges sur le
produit de la v0.8.12.

**Le correctif** (décision de Jonathan du 28/12, `tests/unit/test_invariants.py` seul, le code de Glorfindel
inchangé) est tiré du journal de l'API (A0) : une levée coupée, qui n'était pas déjà en cours et n'a écrit que
cette règle-là, n'a rien commencé (`_only_the_probations_ports`). Dès qu'elle a ôté ou changé une règle d'isolement, ou
déplacé une carte, I9 refuse toujours que la réaffirmation la défasse. Une levée déjà en cours le reste, et une levée qui a
répondu sans être coupée compte comme avant.

Figées : `test_n1228c_a_lift_cut_off_at_the_probations_ports_leaves_the_isolation_kept` (la séquence réduite, coupée
avant puis après la première règle ôtée) et
`test_n1228c_the_oracle_still_refuses_an_isolation_put_back_mid_release` (l'oracle seul, face à une réaffirmation
qui remet l'isolement d'avant la levée : I9 tombe dans les cinq cas). Le blob du run rejoue l'échec sans le correctif,
plus avec. Mutants (`scripts/mutants/N1228c.py`) : **M10154** (l'exception retirée), **M10155** (toute levée coupée
excusée), **M10156** (une carte sortie de la quarantaine ignorée), **M10157** (une règle d'isolement tournée en
autorisation ignorée), **M10158** (une levée déjà en cours oubliée), **M10159** (une levée non coupée excusée) ;
6/6 attrapés.

### Une voie de sortie vers l'attaquant que les sondes ne traversaient pas (I3X)

La nuit « Invariants (deep) » du 14/11 (run 43585550169, sur f0df21d1, 10 000 exemples) est rouge sur
macOS : « I3: the reassertion said 192.31.196.7 no longer blocked on …/rg-edge/…/api (['api-nic']); our
perimeter block still cuts it off ». Hypothesis a cessé de réduire au bout de cinq minutes : 26 règles.

**Rejouée, puis réduite.** La séquence imprimée a été rejouée par une sonde temporaire, hors du dépôt :
chaque règle avec ses tirages, dans l'ordre, les huit `@invariant` après la construction et après chaque
pas. Elle échoue de même sur Linux : la casse du disque de macOS n'y est pour rien. Réduite à la main (chaque
règle retirée tour à tour tant que le même message revient), elle tient en quatre pas, et elle échoue aussi
sans les `@invariant` entre les pas. Le réseau tiré se réduit à un nsg-edge vide. api est bloquée pour
elle-même, sa règle entrante retournée puis reposée par la passe. Elle est bloquée de nouveau sur son
sous-réseau et pour elle-même : sur nsg-edge, sa paire à 200 et celle du périmètre à 210. Puis sa règle
`-out` est rétrécie au port 22. Enfin le blocage de Db--01 retourne cette `-out` en autorisation, et la passe
dit « l'IP n'est plus bloquée sur api-nic ».

**C'était l'oracle, pas le produit.** La carte dit vrai. L'autorisation à 200, avant la `-out` du périmètre,
laisse api joindre l'attaquant sur le port 22. C'est le modèle du code pour une autorisation sortante (A0 :
la VM joint l'attaquant, sur n'importe quel port). L'oracle (`_perimeter_cuts`, RB1) jugeait « coupée sur
tous les ports » sur les seules sondes du faux Azure. Elles sont toutes TCP, et aucune ne sort vers
l'attaquant sur le port 22 : la seule sortie vers lui est sur 443. La même fin, la `-out` passée en UDP au
lieu d'être rétrécie (`tamper` `protocol`), échoue de même ; aucune sonde ne la voyait non plus.

**Datée.** Le défaut est antérieur à la nuit et vient d'être trouvé. Les sondes datent de L24 (08/10), le
rétrécissement et le passage en UDP de L26 (12/10), l'oracle de RB1 (29/10). La séquence réduite, rejouée par
bissection sur les commits de `main` depuis RB1, échoue à partir de L1Q (72bb58f8, 31/10) ; le commit d'avant
(401d4a4d) passe. Depuis L1Q, un blocage réécrit en entier ouvre un nouvel épisode, et la carte est dite de
nouveau.

**Le correctif** (`tests/unit/fake_azure.py`, `tests/unit/test_invariants.py`). L'oracle lit désormais
chaque voie vers l'attaquant et depuis lui (`ATTACKER_WAYS`) : entrée et sortie, ports 22, 443 et un autre,
TCP et UDP. Il les évalue sur les NSG du monde (`open_flows`), jamais sur la vérification du code (A0). Ces
voies couvrent tout ce qu'une règle de la machine sait distinguer : les modèles du client (22, 443, `*`),
nos règles (`*` ou rétrécies à 22, `*` ou UDP). Les autres invariants gardent les sondes d'avant. Le jugement
reste le même, il est seulement mieux mesuré : « n'est plus bloquée » n'est jamais dit d'une carte que le
périmètre coupe sur toutes ses voies. Un test garde que ces voies, écrites à la main, couvrent chaque port
et chaque protocole que la machine écrit dans une règle, et un port qu'aucune règle ne nomme. Il les lit dans
la source de la machine, pas dans une liste recopiée : le jour où le générateur écrit Icmp ou une plage, il
échoue, et l'angle mort ne se rouvre pas sans bruit.

**Mesures.** Figée dans `tests/unit/test_invariant_regressions.py`, la séquence réduite, en quatre variantes.
Les trois premières : la `-out` d'api rétrécie au port 22, la même passée en UDP, et la règle entrante d'api
passée en UDP puis retournée en autorisation à 200, avant le périmètre à 210 (relecture). Après chaque pas,
trois des huit `@invariant` : I1, I2 sur la configuration du client, I6. Puis le monde lui-même : la carte dit
« n'est plus bloquée sur api-nic », api joint l'attaquant par les voies que la règle retournée ouvre (le port
22 en TCP et en UDP, UDP en sortie sur tous les ports, ou UDP en entrée sur tous les ports, le port de la
menace compris), et aucune sonde ne les voit. Ces trois variantes échouent sur `origin/main` 77e38479 avec le
message de la nuit. La quatrième retourne la `-out` entière (les pas 1, 2 et 4) : la sonde de sortie vers
l'attaquant sur 443 la voit, et ses pas passent sur la base. Le garde des voies est dans le même fichier. Les
mutants dont la mesure passe par cet oracle restent attrapés : M2180, M2184 et M2187 (I3P), M4860–M4869 (I3N),
M5030–M5039 et M5075–M5079 (I3Q). Mutant M5331 (`scripts/mutants/I3X.py`), attrapé par les séquences figées :
il remet le côté que la carte tient, une autorisation sortante avant la `-out` du périmètre lue « tenue ». La
carte dirait alors « reste bloquée », alors que la VM joint l'attaquant. Retournée entière, la machine le
voit, par ses affirmations sur la sonde de 443 ; elle le tire rarement (0 tour sur 3 à 60 exemples).

**Resté ouvert (I3Xb), fermé le 27/11.** L'oracle d'un blocage dit tenu (`_attacker_flows` : « reposé une
fois », « reste bloquée », `blocked`) lisait toujours les sondes seules. Une autorisation sortante sur 22 ou en
UDP échappait à la machine ; retournée entière, la machine la voyait. La suite est ci-dessous.

### Un blocage tenu, jugé sur chaque voie vers l'attaquant (I3Xb)

**Le constat** (`docs/design/reaffirmation.md`, §5, E4). `_attacker_flows` est le juge de `blocked`, de
« reposé une fois », de « reste bloquée », d'un `verify_block_ip` vrai et de `_open_said`. Il lisait les
sondes : toutes TCP, aucune vers l'attaquant en sortie sinon sur 443. Ici, l'oracle était plus faible que le
produit, et il aurait laissé passer une carte « reste bloquée » fausse.

**Le correctif** (`tests/unit/test_invariants.py`). `_attacker_flows` évalue `ATTACKER_WAYS` sur les NSG du
monde (`open_flows`). En entrée, il prend le port de la menace (tous s'il est inconnu), en TCP et en UDP ; en
sortie, tout port et tout protocole : c'est le modèle de préséance du code. Il ne lit jamais la vérification
du code (A0). Changer l'oracle seul ne suffisait pas : la machine ne rencontrait pas l'état. Il demande deux
retouches d'une même règle, après un blocage des deux portées, sur une carte dont le NSG du sous-réseau tient
les deux paires. Mesuré avec M7054 : la machine, nouvel oracle compris, passait sur deux graines à 200
exemples. Une règle composée, `a_way_narrowed_then_turned`, fabrique cet état. La VM est bloquée pour elle,
puis sur son sous-réseau, puis pour elle de nouveau : le blocage de périmètre, sans port, effaçait celui de la
menace dans l'entrée. Une de nos deny est rétrécie au port 22, passée en UDP ou laissée entière, puis
retournée en autorisation. Ensuite, les affirmations sont relues et une passe tourne. La moitié du temps, la
règle tire une VM dont une carte n'a que le NSG de son sous-réseau ; elle prend plus souvent le port 22 et
notre deny de la VM elle-même.

**Mesures.** Figée dans `tests/unit/test_invariant_regressions.py`
(`test_a_held_block_is_judged_on_every_way_to_and_from_the_attacker`) : la règle composée sur api, seule sur
nsg-edge, en trois variantes. La `-out` d'api est rétrécie à 22, passée en UDP, ou c'est sa deny entrante qui
passe en UDP. Sur le produit propre, chaque pas tient : la passe repose le blocage (« reposé une fois ») et
l'attaquant est de nouveau coupé. Avant la passe, la règle retournée ouvrait des voies qu'aucune sonde ne
traverse. Mutants (`scripts/mutants/I3Xb.py`), chacun dans `_shadowing_rules`, `threat_port_open` :
- M7054 lit fermée une autorisation sortante sur 22 ;
- M7055 lit fermée une autorisation sortante en UDP ;
- M7056 lit fermée une autorisation entrante en UDP sur le port de la menace.

Chacun passe sur l'ancien oracle, règle composée comprise, et rougit sur le nouveau, par l'I3 de la
machine (« verify_block_ip True, … reaches api ») et jamais par le texte d'une carte. La machine seule attrape
sur une partie des graines à 200 exemples : M7054 sur 3 sur 4 (1, 2, 3, pas 11), M7055 sur 1 sur 2, M7056
sur 1 sur 3 (pas 1 ni 11). La séquence figée les tient d'abord, et c'est elle qui tient le critère. La relecture
a trouvé `bypassed()` (L1V) qui recopiait l'ancienne formule pour un blocage. Des flux à cinq champs y étaient
ôtés de flux à six : M5491 revenait côté blocage. La source est désormais unique, `_attacker_flows(…,
world=first)`, et M5495 et M5496 nomment la variante `[block]`. Reste ouvert (I3Xc) : l'oracle d'une
isolation, `_open`, lit encore les sondes. Une deny d'isolation passée en UDP puis retournée leur échappe
(`reaffirmation.md`, §5, E10).
M5331 (I3X) est attrapé par la machine seule, les séquences figées laissées de côté, sur 4 graines sur 4 à 200
exemples (1, 2, 3, 6). Avant, c'était 3 sur 6. Le coût : sur quatre graines à 200 exemples (1, 2, 99, 4242),
277 s avant et 281 s après, soit +1 %. D'une graine à l'autre, l'écart va de −24 % à +29 %, la règle changeant
les séquences. L'oracle lui-même pèse moins de 1 % d'une passe : 0,44 s sur 62 s, en 1 642 appels.

### Un contournement jugé sur des flux que la tenue ne fermait pas (L1V)

La nuit « Invariants (deep) » du 16/11 (run 43857768609, sur 4d351ef5, 10 000 exemples) est rouge sur
ubuntu : « L1: the isolation of …/web is bypassed by a customer allow ; the reassertion doesn't say so »,
au premier « dit » de `_bypass_comes_back` (`said_then_back_after_a_full_disk`, L2C). La CI des PR la
rejoue ensuite depuis la base Hypothesis de la nuit.

**Le rejeu.** La graine (`reproduce_failure`, Hypothesis 6.170.10, posée sur `IsolationMachine` le temps
d'un essai) échoue de même sur 4d351ef5. web est isolée par règles sur le NSG partagé `nsg-tier`, sa
quarantaine refusée par une politique. Plus tôt, son adresse a été donnée à une nouvelle VM, api
(`address_reused_under_a_turned_rule`) : la carte de web est en 10.0.0.9, la paire de son isolation vise
toujours 10.0.0.4, celle d'api. Le rôle retiré (`access_changes`), l'isolation que tire la règle est refusée
(AuthorizationFailed). Puis le client élargit `deny-lateral-in` (130) en un allow de tout. Cette règle passe
avant le blocage de web (210), la deny « à nous » que la règle a tirée. L'oracle voit des flux neufs, depuis
10.9.9.9 et depuis l'attaquant, sur 22, et réclame une carte `review_bypass` pour l'isolation.

**C'était l'oracle, pas le produit.** Ces flux, `deny-lateral-in` elle-même et le blocage de web les
fermaient, jamais l'isolation : sa deny ne nomme aucune adresse de web. Le produit lit la carte de web non
couverte (`uncovered_nics`) et dit la disparition sur sa carte (« L'isolation de web a disparu d'Azure ; la
reposer a échoué ») ; le contournement du blocage va sur la carte du blocage. C'est ce que L1 doit là.
Depuis L2C (d380df52, 30/10), `_bypass_comes_back` lisait tout flux qu'ouvre l'allow comme le contournement
de la tenue, quoi qui le fermait. Le défaut est ancien, pas une régression : la séquence le rend atteignable
par une adresse reprise sous une isolation par règles, puis un droit retiré.

**Le correctif**, tiré du monde du test (A0) : `bypassed`. Des flux qu'ouvre l'allow, ne comptent que ceux
que les denies de la tenue ferment, évaluées en premier dans le monde du test. Ce sont celles de l'isolation
pour une isolation, celles du blocage pour un blocage, nommées pour les cartes de la VM, comme dans
`_gone_comes_back`. Une première version s'arrêtait dès que la VM passait avant l'allow, comme
`_gone_comes_back`. Elle était trop large : sept séquences figées tombaient. Ce sont des isolations dont une
deny tient encore en partie (U7D, L1R : la deny d'entrée déplacée à 4000 et rétrécie à 22, la `-out`
retournée), et le produit y dit le contournement à raison.

**Mesures.** Figés dans `tests/unit/test_invariant_regressions.py` : la séquence de la nuit, puis sa règle
jusqu'au bout, à travers le disque plein et retour (la faute au 1er, 3e ou 6e appel). Aucune carte de
contournement n'est exigée de l'isolation ; la disparition est dite sur une carte de la réaffirmation. Sur
4d351ef5, les trois cas échouent avec le message de la nuit. L'autre côté : web isolée par règles ou
bloquée sur 22, notre deny à 101 derrière une règle du client à 100 élargie, le produit rendu muet
(`say_bypass` ne fait rien). L'oracle réclame toujours la carte. Mutants M5491–M5496
(`scripts/mutants/L1V.py`) : le défaut revenu ; toute deny à nous comptée (celle du blocage ferme les flux
de l'isolation) ; le jugement à l'envers ; la seconde passe jugée comme avant ; nos denies laissées à leur
place, ou mises en dernier (l'oracle aveugle à tout contournement). Les six sont attrapés. Sur la branche,
la graine ne se rejoue plus (`DidNotReproduce` : la règle passe le premier « dit » sans l'assertion, puis
le blob s'épuise au tirage suivant).

### Une date du calendrier contre une isolation à l'heure réelle (TD1)

Depuis le 17/11, `test_the_pass_writes_the_facts_for_information_and_reads_again_only_after_its_interval`
(`tests/unit/test_door_facts.py`) est rouge sur main, donc dans la CI de toute PR : `assert 'none' == 'seen'`.
Le test fige son moment (`NOW`, le 10/11 à midi) et écrit le geste du tiers 30 minutes avant. `isolate_vm`,
lui, horodate l'isolation à l'horloge réelle. La passe lit à partir de 7 jours avant l'isolation (§4.3,
`_since`) : une semaine après `NOW`, le geste sort de sa fenêtre. Deux horloges dans un test, et une bombe à
retardement.

**C'était le test, pas le produit.** La watch appelle la passe sans `now` : l'isolation et la lecture sont
sur l'horloge de l'hôte, le journal sur celle d'Azure. Le paramètre `now` de `facts_pass` ne sert qu'aux tests.

**Le correctif.** Les cinq tests qui isolent puis passent tiennent une seule horloge : la fixture `one_clock`
gèle `datetime.now` au moment du test, celui du journal du faux Azure. Le test garde ses exigences : le
verdict `seen`, deux acteurs, l'intervalle avant une nouvelle lecture. La fenêtre est vérifiée exactement :
l'isolation au moment du test, le début 7 jours avant.

**Le garde.** `test_these_files_pass_thirty_days_later` relance les fichiers qui figent un moment à côté
d'une isolation (`test_door_facts.py`, `test_door_console.py`, `test_recovery_watch.py`,
`test_own_run_command.py`) avec l'horloge réelle avancée de 30 jours (`time.time` et `datetime.now`, par un
greffon chargé avant eux), et vérifie la date lue. Sans `one_clock`, il échoue dès aujourd'hui : une bombe de
ce genre se voit un mois avant sa date. Le garde ne vaut que pour ces fichiers. Sur toute la suite, un tel
décalage fait tomber des tests qui comparent l'heure à la date d'un fichier (`st_mtime`), que le greffon ne
décale pas. Ce ne sont pas des bombes.

### Les cinq survivants de la porte de la 0.5.13 (MUT11)

La porte de la 0.5.13 (run 43597369855, job « mutants (every shard, the count) ») est rouge sur cinq
mutants hors des survivants connus : M4894 et M4990 (0/1), M17 (0/2), M38 et M1960 (1/2). Aucun ne
révèle un défaut du produit ; aucun oracle n'est relâché.

**Deux tests que le code a contournés.** M4990 (MSK2 : `pending` donne un nom court qui prend une autre
VM) a perdu son test avec MSK3b (#792, 3e0849c6), mesuré de part et d'autre : attrapé sur son parent,
survivant sur lui. Depuis, une commande nomme sa VM « <groupe>/<nom> », qu'un homonyme d'un autre groupe ne
résout jamais : `_resolve_resource_id` refuse, et la comparaison que M4990 retire n'est plus atteinte. Le
cas qui l'atteint encore : le même groupe et le même nom dans un autre abonnement, seule VM connue ici
(`test_pending_never_gives_a_group_and_name_that_take_the_vm_of_another_subscription`). M4894 (DRN2 : le
webhook parle aussi, le bot configuré) a perdu le sien avec JUG2c (#793, dba3ac75), mesuré de même : la
clôture de la réaffirmation est dite sous le verrou de la VM, donc différée, et `say` rend la main avant la
branche du webhook. Le cas qui l'atteint : une notice dite hors de tout verrou, le bot configuré et vivant,
une clôture et une annonce d'action (`test_said_outside_the_lock_with_the_bot_alive_the_webhook_keeps_quiet`) ;
le webhook ne porte rien.

**M17 : I9A n'y est pour rien.** Le verrou par VM inopérant, mesuré sur les deux graines de la porte
(906547487 et 906547488, 500 séquences, un tour à la fois) : survivant sur 77e38479, avant I9A, comme sur
`main` 6f450a13. I9A ne touche que le journal d'une isolation en série, jamais celui d'une course. Sa survie
vient du tirage. La machine ne le rencontre que dans `concurrently` et `race`, sur un NSG de sous-réseau
partagé (Db--01 comme web), ou sur Db--01 (deux cartes) chacune sur son NSG avec la quarantaine, pour
quelques paires d'écrivains et quelques ordres sur vingt-cinq. Cherchées une à une, le mutant appliqué :
sur Db--01, quatre réseaux (sans NSG de sous-réseau, avec la quarantaine, le NSG du sous-réseau partagé,
un NSG par carte avec la quarantaine), 49 courses rouges sur 2 600 essayées, toutes vertes sur le code ;
sur web, deux réseaux seulement (sa carte sur un NSG à elle, avec ou sans quarantaine), aucune sur 1 560.
Sur le NSG du sous-réseau partagé, web tombe aussi : ses courses figées « web isolate, release » (ordres 2
et 3), trouvées par la recherche d'un seul écrivain hors du verrou, sont rouges en I11 sous M17. Dix sont
figées sur Db--01, sur deux réseaux (le NSG partagé, un NSG par carte en quarantaine)
(`test_two_writers_on_one_vm_at_once_end_as_one_after_the_other`) : une isolation et une levée ou un reset,
un blocage et un déblocage, deux levées. L'état de la VM doit rester celui d'Azure (I11), et aucune carte
ne doit être posée sur un NSG qui n'est ni son original ni la quarantaine (I2). L'ordre est la graine de
l'ordonnanceur (L27), sur les appels du faux Azure : un changement de leur nombre peut le déplacer, d'où
plusieurs ordres par paire. Douze autres, trouvées de même pour chaque écrivain laissé seul hors du verrou
(M5361–M5363, M5366, M5367), sont dans le même test : chacun de ces mutants est attrapé par les courses
de sa recherche. Le test tient trois réseaux (`_LOCK_NETS`) : ces deux-là, plus la quarantaine seule
(web sans NSG à elle).

**M38 et M1960 : un état que certains tirages ne rencontrent pas.** Le run non muté, compté
(`GLORFINDEL_INVARIANT_STATS`, 500 séquences, les graines de la porte) : sur 669596884, aucun déblocage
qui garde une règle (« unblock: kept a rule of ours… » : 0 ; 14 levées, 18 resets) ; sur 669596885, 17.
M1960, qui ne touche que le déblocage, survit au premier tour et est attrapé au second, comme à la porte.
M38 : la branche `gone` d'`a_hold_moved_under_it` est jouée 24 et 27 fois sur 944751537 et 944751538, et
M38 y reste instable (1/2 sur le poste). La branche ne le montre que si la quarantaine coupe l'attaquant.
Avec son adresse comme accès d'investigation (un `forensic` tiré sur quatre), la séquence figée passe
mutée. Chacun avait déjà sa séquence figée, qui l'attrape à chaque fois, mais que sa cible ne lançait pas.
Elle y est ajoutée (`TESTS_ALSO`) : `test_a_block_gone_behind_the_quarantine_is_said` pour M38, et
`test_the_machine_refuses_a_rule_kept_unsaid` pour M1960 (l'oracle `_kept_said` de la machine sur un
résultat du code).

**Mutants** (`scripts/mutants/MUT11.py`) : M5364 et M5365, les propriétés de M4990 et de M4894 sous une autre
forme ; M5361–M5363 et M5366–M5367, un écrivain laissé hors du verrou (la levée, le déblocage, le reset, le
blocage, l'isolation), chacun attrapé par une course figée trouvée pour lui.

### Une autorisation sortante avant un blocage, que la machine ne tirait qu'au hasard (MUT12)

La seconde porte de la 0.5.13 (run 43610485646) est rouge sur un seul mutant, M32 : une autorisation
sortante placée avant le refus d'un blocage, comptée comme une simple exposition (`threat_port_open` faux
dès qu'un port de menace est donné). 4 185 mutants sur 4 186 sont attrapés à chaque tour. Le produit n'a
pas régressé, et aucun oracle n'est relâché.

**D'où vient l'instabilité.** La cible de M32 était la machine seule. Elle ne le voit qu'au bout d'une
chaîne précise : un blocage sur un port de menace, puis une autorisation sortante avant notre refus sortant
(celle d'un client, ou une règle à nous retournée ou déplacée), sur une voie que prend l'attaquant, puis une
vérification ou une réaffirmation qui la juge. Rejouée sur le poste, la graine du premier tour de la porte
(345556957, tranche 2, 500 séquences) ne tire cette chaîne dans aucune séquence : M32 y survit,
`FIXED-ONLY` (les séquences figées l'attrapent, sa cible ne les lançait pas). Celle du second (345556958)
la tire dans sa première séquence fautive, au treizième pas : `turned_perimeter_left_out` sur Db--01, la
menace sur 22, et la réaffirmation dit le blocage tenu alors que db-nic-0 joint l'attaquant (I3).

**Ce qui l'attrape à chaque tour.** Trois séquences figées visent son défaut et ne dépendent d'aucun
tirage ; elles sont ajoutées à sa cible (`TESTS_ALSO`, `scripts/mutants/MUT12.py`) :
`test_a_block_moved_behind_a_customer_allow_is_bypassed` (le refus sortant d'un blocage déplacé derrière
une autorisation de tout le trafic sortant : `verify_block_ip` le disait tenu) ; les trois voies de sortie d'I3X
(`test_a_way_out_a_turned_rule_opens_past_the_perimeter_is_said_unblocked`, une voie de sortie qu'une règle
retournée ouvre avant le périmètre : la réaffirmation ; sa quatrième variante, une entrée, ne le voit pas) ; et une neuve,
`test_a_block_moved_behind_an_allow_out_on_another_port_is_bypassed` : le même déplacement derrière une
autorisation sortante sur 443 seul, un port que la menace (22) ne nomme pas. En entrée, une telle
autorisation n'est qu'une exposition ; en sortie, la VM joint l'attaquant (un shell inversé, une
exfiltration). L'oracle est celui de la machine : les flux vers l'attaquant lus sur les NSG du monde (I3),
jamais sur ce que la vérification a trouvé (A0). Mesuré : `--only M32`, deux tours sur la graine de la
porte (2/2) et deux sur une graine tirée (378795979, 2/2).

**Mutant** (`scripts/mutants/MUT12.py`) : M5371, la propriété de M32 sous une autre forme — une
autorisation sortante jugée par le port de la menace, comme une entrante. Seule la séquence neuve
l'attrape ; les autres, sur `*` ou sur 22, couvrent le port de la menace.

### Chaque mutant que seule la machine visait (MUT13)

La troisième porte de la 0.5.13 (run 43620283807, job « mutants (every shard, the count) ») est rouge sur
**M02** (un NSG de carte partagé avec d'autres cartes lu comme gouvernant celle-ci seule), attrapé à un tour
sur deux (tranche 2, graines 239041482 et 239041483). Trois portes de suite, trois mutants différents (M17,
M38 et M1960 ; M32 ; M02) : la cause est commune. Leur cible était la machine seule, qui ne tire la chaîne
montrant leur défaut que sur certaines graines, et chaque porte tire les siennes. MUT11 et MUT12 les ont
figés un par un ; une autre porte en faisait sortir un autre. Décision de Jonathan (14/11) : un lot qui
ferme ce jeu pour tous les mutants déjà couverts par une séquence figée. Aucun oracle n'est relâché, le
produit n'est pas touché.

**M02.** Sur un NSG à plusieurs cartes, M02 ne change presque rien à la pose : depuis L24, un refus posé
pour une carte vise ses adresses, sur un NSG dédié aussi (`_scope_to_nic`). Son défaut ne se voit qu'avec
l'isolation d'une ancienne version dans le monde (noms fixes, any/any), sur un NSG où une VM a été attachée
depuis : lu comme le sien, la levée, le reset ou la réaffirmation de cette VM prennent les noms fixes pour
son isolation et les suppriment, et l'autre VM est rouverte (I4). La machine ne tire ce monde
(`legacy`, puis `create_vm` sur le même NSG, puis une opération de la nouvelle VM) que par moments. Six
séquences figées l'atteignent, chacune par I4 : `test_a_release_never_takes_an_old_isolation_on_a_shared_nsg`
(sa docstring nomme M02), `test_a_reset_never_takes_an_old_isolation_on_an_nsg_shared_since` (I4F),
`test_a_rule_kept_out_of_sight_is_never_a_success`,
`test_an_older_deny_all_kept_for_a_turned_rule_on_a_redeployed_nic`,
`test_an_older_versions_turned_deny_all_put_back_by_the_operator_lets_the_release_go` et
`test_the_sequence_of_pr_342_reasserts_without_opening_the_vm_at_the_old_address`. Elles sont ajoutées à
sa cible (`TESTS_ALSO`, `scripts/mutants/MUT13.py`). Mesuré : la machine seule, rejouée sur les deux graines de la porte à 500 séquences, laisse passer M02 sur
239041482 et l'attrape sur 239041483, sa séquence fautive finissant par `joins_an_old_isolation` (une VM
qui rejoint le NSG d'une ancienne isolation) puis I4 : la porte, rejouée. Avec sa cible de MUT13,
`--only M02 --seed 239041482 --examples 500 --rounds 2` : **CAUGHT 2/2** (150 s).

**La revue.** La table donnait 37 mutants comptés à la machine seule : ni `TESTS` à eux, ni entrée de
`narrowed.json`, ni `TESTS_ALSO` (`mutation_night.py --list`, `alone` ; M11 et M25, `EQUIVALENT`, hors
compte). Pour chacun, les séquences figées (`test_invariant_regressions.py`,
`test_invariant_regressions_aws.py`, 855 tests) ont tourné sous le mutant, sans `-x`. Une séquence est
retenue quand elle échoue, sous le mutant, sur une assertion de la machine : un invariant (I…, U…, L…)
levé dans `test_invariants.py` ou `test_invariants_aws.py`, son oracle lu sur le monde (A0). Une séquence
qui n'échoue que sur une assertion à elle, sur un `KeyError` d'un nom de règle (M01 renomme les règles) ou
sur un tirage laissé inutilisé n'est pas retenue. Puis, pour chaque mutant, ses séquences retenues ont
tourné seules, l'une après l'autre, comme le harnais les lance : chacune rouge par un invariant sous le
mutant, et les 156 vertes sur le code. **30 mutants** y gagnent leurs séquences, 363 paires en tout, de 1
(M15, M30) à 72 (M832). La cible garde la machine en tête : sous `-x`, la machine passe d'abord, puis les
séquences, que la porte lance aussi non mutées (`--skip-machine-baseline` n'écarte que la machine) ; le
fichier entier tourne en une demi-minute.

**Ceux qu'aucune séquence figée n'attrape** : ils restent au tirage de la machine. C'est le risque
résiduel d'une porte.
- **M761** (la passe des orphelins prend la règle d'une carte vivante pour une orpheline) : avec l'état de
  la carte, la règle reste (`gone == "alive"`). Le défaut ne se voit que sur une carte vivante dont l'état
  est perdu, au moment d'une passe des orphelins ; aucune séquence figée ne joue cette passe là.
- **M603, M605, M607, M609, M611, M616** (AWS) : le fichier figé d'AWS tient sept séquences, toutes sur une
  ENI laissée sur `default` ou sur le numéro d'une entrée d'ACL. Aucune n'éteint la quarantaine par la
  configuration (M603), ne lève une ENI laissée sur `default` dont l'origine est connue (M605), ne réisole
  une ENI déjà en quarantaine (M607), ne vérifie une ENI illisible (M609), ne lève en échec (M611), ni ne
  vérifie une instance d'un autre compte (M616).
- M11 et M25 restent `EQUIVALENT`, non comptés.

Le jeu de contrôle n'est pas touché : il mesure ce qu'on n'a pas appris à la suite, et une séquence ajoutée
à sa cible le fausserait.

**Mutant** (`scripts/mutants/MUT13.py`) : M5377, la propriété de M02 sous une autre forme — un NSG dont les
associations ne se lisent pas, posé comme dédié dans les cibles de l'isolation. Une séquence figée
l'attrape (`test_a_reset_never_takes_the_old_isolation_of_a_vm_in_quarantine`, I4). Une autre forme, un
NSG sur une carte et sur un sous-réseau lu comme dédié (`len(subnets)` ignoré), n'est attrapée par aucune
séquence figée : elle n'est pas ajoutée, sa séquence reste à écrire.

**Mesure** : `--only M15,M30,M27,M31,M1962,M615,M5377 --examples 60 --rounds 2` (graine tirée 863406402 ; à
60 séquences, la machine ne porte presque rien, les séquences portent le reste) : **7 sur 7 attrapés à chaque
tour** (M5377, sans machine ni tirage, un tour). Avec M02, 8 sur 8. Après MUT13, `mutation_night.py --list`
ne compte plus que 7 `alone` (les sept ci-dessus), 236 `beside`.

### M01 et M605 à la porte de la 0.6.2 (MUT15)

La porte de la PR de version de la 0.6.2 (run 44704078162, job « mutants (every shard, the count) ») est
rouge sur deux mutants attrapés à un tour sur deux, à 500 séquences : M01 (graine 496383132) et M605
(graine 158978802). Aucun ne révèle un défaut du code. Aucun oracle n'est relâché, aucun mutant retiré.

**M01, déplacé par SEC-H.** Son texte, `base = f"{prefix}-{vm_name}-{nic_short}-{_nic_hash(nic_id, 6)}"`,
ne se trouve plus qu'une fois depuis SEC-H (c4972304, #901), comme celui de M2343 (MUT14). Les noms neufs
finissent par 128 bits (`_nic_mark`). La ligne de M01 est désormais celle de `_older_rule_bases` : les
noms que la 0.6.1 écrivait, lus et jamais réécrits. Sous M01, ces anciens noms perdent leur marque. Une
isolation posée par la 0.6.1 n'est plus lue comme telle (`verify_isolation` la dit absente), et deux
homonymes se rencontrent sur tous les anciens noms. La suite posait ces noms avec le code lui-même
(`_older_base` de `tests/unit/test_wide_marks.py`, et la règle `an_earlier_version_isolates_or_blocks` de
la machine). Sous le mutant, elle écrivait ce qu'elle lisait, et rien ne le signalait. Les huit séquences
figées que MUT13 donnait à M01 passent toutes sous lui (14 paramètres sur 14) : elles visaient les noms de
leur époque.
- `test_wide_marks.py` pose désormais les anciens noms comme la 0.6.1 les écrivait (`_v061_base`, son code
  recopié, jamais demandé à cette version). Sous M01, 27 de ses 45 tests échouent.
  `test_the_older_names_read_are_those_the_earlier_version_wrote` et
  `test_an_isolation_under_the_older_names_is_verified_then_lifted` rejoignent sa cible (`TESTS_ALSO`,
  `scripts/mutants/MUT15.py`).
- **M6651** remesure la ligne des noms neufs, qu'aucun mutant ne visait depuis SEC-H : sans la marque, des
  homonymes partagent un nom. Les huit séquences de M01 l'attrapent, chacune par I3 ou I4 dans au moins un
  de ses paramètres. Elles quittent la cible de M01 dans `MUT13.py` pour la sienne, avec la séquence du
  banc (V-15) de `test_wide_marks.py`.

**M605, au tirage.** Le mutant : une ENI que quelqu'un a mise sur `default` ne retrouve pas son original.
Sa cible était la machine AWS seule : MUT13 le rangeait parmi les mutants qu'aucune séquence figée
n'attrape. Aucun lot de la 0.6.2 n'a touché AWS. La chaîne qui le montre (une isolation, l'ENI mise sur
`default` par quelqu'un, une levée) n'est tirée que dans certaines séquences. Son cas est maintenant écrit
à la main, avec l'état puis par le tag seul :
`test_aws_adapter.py::test_an_eni_someone_took_onto_default_gets_its_original_back` (`TESTS_ALSO`).

**Mesure** : `--only M01,M605,M6651 --examples 500 --rounds 2 --jobs 2`, sur la graine de chaque porte
(496383132, 158978802) et sur une troisième (727272727). Résultat : **3/3 attrapés à chaque tour, sur les
trois graines**. M01 2/2 (288 s, 261 s, 291 s) ; M605 2/2 (20 s, 67 s, 34 s) ; M6651 1/1 (2 s : un seul
tour, aucun tirage ne joue, CI10a).

**Les autres mutants AWS au tirage** (à la demande de l'Orchestre, avant la relecture). MUT13 laissait
aussi M603, M607, M609, M611 et M616 au seul tirage de la machine AWS. Chacun reçoit le cas déterministe
de son défaut dans `tests/unit/test_aws_adapter.py` (`TESTS_ALSO`). Aucun n'a demandé de toucher la
machine ou un oracle.
- **M603, M611, M616** : le cas existait déjà, rouge sous chacun, mais hors de leur cible.
  - M603 (la quarantaine éteinte par la configuration, ignorée) :
    `test_no_isolation_without_the_quarantine_group_nor_with_an_unreadable_config`.
  - M611 (une levée en échec qui efface l'état) :
    `test_an_unknown_original_keeps_the_eni_in_quarantine_and_says_which_tag`, qui vérifie l'état gardé.
  - M616 (`verify_isolation` qui répond pour une instance d'un autre compte) :
    `test_another_account_another_region_or_no_arn_is_refused`.
- **M607** (une ENI déjà en quarantaine : ce qu'elle porte lu comme son original) :
  `test_an_eni_isolated_again_keeps_the_original_it_had_before_the_quarantine`. L'ENI est isolée de
  nouveau, seule en quarantaine ou avec un groupe que quelqu'un a mis à côté du nôtre. Sous M607, la
  levée remet la quarantaine, ou le groupe ajouté, et dit « released ».
- **M609** (une vérification qui ne lit pas une ENI dit isolé) :
  `test_a_verification_that_cannot_read_the_quarantine_group_never_says_isolated`. La lecture du groupe
  de quarantaine est refusée. Sous M609, la vérification dit `True`.

**Mesure** : `--only M603,M607,M609,M611,M616 --examples 500 --rounds 2 --jobs 2` sur 158978802,
727272727 et 496383132. Résultat : **5/5 attrapés à chaque tour, sur les trois graines** (2/2 chacun,
entre 4 et 36 s). Après MUT15, aucun mutant AWS de la liste de MUT13 ne dépend plus du seul tirage.

**Ce qui reste ouvert** (hors de ce lot) :
- La règle `an_earlier_version_isolates_or_blocks` de la machine (`tests/unit/test_invariants.py`) pose
  toujours les anciens noms avec le code (`NetworkMixin._older_rule_bases`). Elle ne voit donc pas un
  mutant de ces noms. Les poser comme la 0.6.1 les écrivait ne changerait rien sur le code non muté.
- `tests/unit/test_release_away.py` (le test de M2343, MUT14) calcule aussi l'ancien nom avec
  `_older_rule_bases`.

### Trois survivants de la porte de la 0.8.0 (SRV1)

La porte de la PR de version 0.8.0 (#1787, run 47714841869, job « mutants (every shard, the count) ») a
mesuré 8 410 mutants attrapés sur 8 413. Les trois survivants, M3551, M5362 et M6234, ne sont dans aucune
liste de survivants connus. La porte précédente ne les avait pas mesurés : un shard en code 2 (FLK10), un
autre coupé par M3550 (RLK1). Chacun survit aux graines de la porte, rejoué sur le poste. Aucun ne révèle
un défaut du produit : à chaque fois, un lot récent a fait passer son test à côté de la ligne mutée.
Aucun mutant n'est retiré, aucun oracle relâché, aucune liste de survivants élargie.

**M6234** (SEC-H : le déblocage tait une règle sous un ancien nom). Rendu aveugle par INV9 (59e3d0407,
06/12), mesuré de part et d'autre : attrapé sur son parent, survivant sur lui. Son test lit une carte sans
NSG à elle, un blocage sous les anciens noms, l'état perdu. INV9 y cherche désormais le blocage sur tous
les NSG de l'abonnement (`_unplaced_blocks`) et dit aussi l'ancienne paire (`older_left`). La branche
mutée n'est plus seule à la dire. Le cas où elle l'est : la carte garde son NSG à elle, `_unplaced_blocks`
ne tourne pas. Sous M6234, le déblocage dit `not_found`, la paire en place
(`test_a_block_under_the_older_names_on_the_nics_own_nsg_its_state_lost_is_left_and_said`, ajouté à sa
cible).

**M3551** (I11g : `_update` de readiness sans le verrou). Rendu aveugle par ISO36 (60e23b1a8, 05/12),
mesuré de même. Ses deux cibles passent par `record_quarantine_refusal`, qui prend depuis ISO36 le verrou
de readiness autour de `_update` : celui de `_update` n'y sert plus. Il sert aux autres écrivains, qui
n'ont que lui : le « re-vérifier » de la console (`check_again`, FS1f), l'évaluation du tracker
(`record_assessment`), l'acquittement. Le mutant n'est donc pas équivalent. Le test neuf
(`test_a_console_check_again_beside_a_watchs_write_loses_neither_record`, `tests/unit/test_locks.py`,
déjà dans sa cible) retient l'écriture de la watch entre sa lecture et son écriture, une demi-seconde au
plus, jusqu'à ce que la console ait lu. Sous le verrou, la console ne lit jamais avant ; sans lui, les deux
lisent un fichier vide et l'un des deux enregistrements est écrasé. Rouge sous M3551 dans les deux cas
(l'évaluation, le refus de quarantaine), vert sur le code, sans tirage.

**M5362** (MUT11 : le déblocage hors du verrou de la VM). Rendu aveugle par ISO17 (49ba2c29c, 05/12),
trouvé par bissection sur les courses figées de MUT11. ISO17 fait prendre au blocage le verrou du NSG
(`_nsg_lock`) pour choisir sa priorité. L'ordonnanceur pilote ce verrou, chaque essai compte un tour : le
même ordre tire un autre entrelacement. Aucune des cinq courses « bloc, débloc » figées pour M5362 ne le
voyait plus, M5366 (le blocage hors du verrou) restant attrapé par les ordres 12, 6 et 14. Ce n'est pas le
verrou du NSG qui protège : le déblocage ne le prend pas. Cherchées de nouveau, M5362 appliqué : sur le NSG
de sous-réseau partagé, 8 ordres rouges sur 80 (deux écrivains à la fois) et 10 sur 80 (la VM tenue) ; sur
un NSG par carte en quarantaine, 5 sur 400. Toutes vertes sur le code. Neuf sont figées, trois par forme
(`test_two_writers_on_one_vm_at_once_end_as_one_after_the_other`). Comme MUT11 le disait, un changement du
nombre d'appels au faux Azure peut encore les déplacer : la porte le redira.

**Mesure** : `--only M3551,M5362 --seed 685882700 --examples 500 --rounds 2` et `--only M6234 --seed
41533585 --examples 500 --rounds 2`, les graines de la porte : 3/3 attrapés à chaque tour.

### Un survivant de la porte de la 0.8.3 (SRV2)

La porte de la PR de version 0.8.3 (#1917, run 48299747693, job « mutants (every shard, the count) ») a
mesuré 8 736 mutants attrapés sur 8 737. Le survivant, M8998 (SKY11 : les deux noms de DETECT en haut,
centrés chacun sur son astre, se touchent), n'est dans aucune liste de survivants connus. Il ne révèle
aucun défaut de la console : un lot récent a fait passer son test à côté de la ligne mutée. Aucun mutant
n'est retiré, aucun oracle relâché, aucune liste de survivants élargie.

**La bissection.** Attrapé sur `v0.8.2` et sur SKY15 (893dcabc5), survivant depuis SKY17 (7f186f149).
M8998 remplaçait, dans `build()` d'`infra_sky_draw.js`, l'ancre décidée (`side`) par celle reçue
(`anchor`) dans l'appel à `label()`. SKY17 a ajouté `keepClear()`, appelé à chaque tracé juste après
`build()` (`paint(); place(); keepClear(); lines(); onPlace();`). Il réécrit le `text-anchor` de chaque nom
depuis ses places (`L.bplaces`), dont la première porte `an: side`. L'ancre passée à `label()` n'atteint
donc plus l'écran : muter cet argument ne change rien de ce que le test lit.

**Le correctif : ancrer sur la décision.** M8998 mute désormais la ligne qui décide l'ancre
(`const side = anchor !== 'middle' ? anchor : …` → `const side = anchor;`). Sa valeur nourrit à la fois
`label()` et les places que lit `keepClear()`. Sous lui, les deux noms en haut, de part et d'autre de
DETECT, restent centrés chacun sur son astre (`middle`, `middle` au lieu de `end`, `start`) et se touchent,
dans le DOM du test, sans mesure de place (dans un vrai navigateur, `keepClear()` déplacerait sans doute le
second nom) : `test_detect_s_two_names_apart_one_alone_at_the_top_centred` (`tests/unit/test_console_sky_sun.py`)
échoue sous lui, vert sur le code. Même description, même cible, même identifiant.

**Mesure** : `--only M8998 --seed 326279132 --examples 500 --rounds 2`, la graine de la porte : attrapé.

### Trois mutants que la machine ne voyait plus qu'au hasard (MUT4)

La porte de la 0.5.8 (run 42575826306) a rendu trois mutants `FIXED-ONLY`, 0/2 chacun : M19 (un blocage
vérifié contre les adresses relevées au moment du blocage), M31 (la priorité d'un seul refus utilisée
dans les deux sens) et M38 (un blocage disparu derrière la quarantaine, non signalé). Les portes 0.5.5 à
0.5.7 les attrapaient.

**Rien n'avait changé dans ce qu'ils mesurent.** Depuis `v0.5.7`, ni `verify_block.py`, ni `verify.py`, ni
le faux Azure n'ont bougé ; la machine n'a changé que par I3K, un oracle du reset qui accepte un cas de
plus. Sur le poste (Hypothesis tiré au hasard, 500 séquences, deux tours), `main` donne M19 2/2, M31 0/2,
M38 1/2, et l'arbre de `v0.5.7` M19 2/2, M31 1/2, M38 2/2. Les deux arbres sont dans le même bruit,
comme les mesures plus anciennes de ce document (M19 « 3/8 puis 1/8 », M38 « figé seulement » à 60).
Chacun de ces bugs ne se montre qu'au bout de trois ou quatre pas précis, tirés un par un : la machine
les rencontrait dans quelques séquences sur mille.

**Pourquoi trois rouges d'un coup, et deux tours sur deux.** En CI, Hypothesis charge de lui-même son
profil `ci` (la variable `CI` posée par GitHub Actions), qui met `derandomize=True`. Les réglages de
`test_isolation_invariants` ne le défont pas. Une machine dérandomisée tire ses séquences d'une graine
calculée sur le source de la classe `IsolationMachine` (`function_digest`). Deux tours de la porte
rejouent donc les mêmes 500 séquences : ce ne sont pas deux chances. Toute retouche de la classe change
la graine et tire un autre jeu. I3K a retouché la classe (`_held_for_itself`, `_kept_said`) : la 0.5.8 a
tiré un autre jeu, et celui-là ne contenait les séquences d'aucun des trois mutants. Sur le poste, sous
`CI=true`, M31 est attrapé sur l'arbre de `v0.5.7` et échappe à celui de `main`, comme à la porte. M19 et
M38, eux, y sont attrapés sur `main`. Le jeu tiré dépend aussi du lieu, et rien ici ne dit encore de quoi.

**Le correctif : rendre ces états courants.** Une règle composée, `a_hold_moved_under_it`, tire l'un des
trois sur une VM tenue, sans panne :

- `address` : la VM bloquée, puis le client change une adresse d'une de ses cartes (M19) ;
- `moved` : la VM isolée par règles, l'opérateur ayant coupé la quarantaine comme `config_changes` peut le
  faire. Parfois l'autorisation sortante du client posée d'abord à 2000 sur le NSG d'un de nos refus
  sortants, à la priorité de `customer_adds_rule`. Puis ce refus descendu à 4000, derrière elle (M31). Le
  cas du blocage demande une autorisation sortante vers Internet, qu'aucun modèle de la machine ne tire :
  sa séquence figée le tient ;
- `gone` : la VM bloquée, puis isolée par quarantaine, l'opérateur l'ayant allumée. Un `terraform apply`
  retire ensuite les règles du blocage du NSG de sa carte, et la réaffirmation passe (M38).

Les affirmations sont vérifiées après chaque changement, les oracles de la réaffirmation après sa passe.
Aucun oracle n'est touché, aucun n'est ajouté.

**Mesures.** À 20 séquences, six tirages chacun : M19 3/6, M31 2/6, M38 3/6. Une séquence sur trente à
cinquante attrape donc chacun, et 500 séquences le manquent avec une probabilité d'environ 10⁻⁵ au pire
(M31). À 500, au hasard puis sous `CI=true`, les trois sont attrapés en quelques secondes. Avant, un tour
qui les manquait courait 100 à 200 s. Le harnais, au budget de la porte (500 séquences, deux tours,
`--jobs 2`) : 3/3 attrapés à chaque tour, au hasard puis sous `CI=true`.

La machine non mutée : verte à 2 000 séquences sous `CI=true`, et dans six tirages au hasard à 2 000
sur sept, plus deux à 1 500 où la règle pèse sept fois plus. Le septième a échoué une fois, sans
réduction ni base : « L1: the block on …/rg-app1/…/web vanished from Azure; the reassertion neither put
it back nor said so ». Aucun tirage ne l'a retrouvé, ni sur `main` sans la règle (un à 2 000).
Énumérées une à une, les branches `gone` (quarantaine dans le groupe de la VM ou dans `rg-sec`, quatre
accès d'investigation, trois NSG de carte, avec ou sans NSG de sous-réseau, deux ports, deux modes) sont
vertes. Le cas reste ouvert : rien ne dit encore si la règle y prend part.

**Ce qui reste ouvert.** La dérandomisation en CI vaut pour chaque passage de la machine : la PR (200), le
push (500), la nuit (10 000) et la porte. Tant que la classe ne change pas, la nuit rejoue les mêmes
séquences. Et les tours de la porte ne sont deux chances que hors CI. La docstring de
`mutation_check.py` dit pourtant que chaque tour tire de nouvelles graines (CI10a). Ce lot ne le change
pas : rendre les tours indépendants en CI pourrait faire basculer d'autres mutants limites vers
`flaky`. C'est une décision de la porte.

### Une graine par tour, dite et rejouable (SEED1)

**La décision** (Jonathan, 09/11, sur le constat de MUT4) : une PR et un push restent dérandomisés, stables
et reproductibles ; la nuit et la porte tirent une graine nouvelle à chaque tour, écrite dans le rapport,
pour rejouer un échec.

**Le mécanisme, choisi par la mesure.** Sous le profil `ci` (`CI=true`), `--hypothesis-seed=N` ne change
rien : un test de propriétés tire les mêmes valeurs avec `--hypothesis-seed=1`, `=2` ou sans
(`[0, 6936, 3449, 161, 1527]` trois fois, Hypothesis 6.170.10). Dans `get_random_for_wrapped_test`, la
dérandomisation passe avant la graine globale. Ce qui passe avant elle, c'est la graine propre d'un test
(`@seed`). `tests/unit/hypothesis_seed.py` la pose, depuis la conftest, sur chaque test de propriétés
collecté et sur `RuleBasedStateMachine` (chaque machine en hérite : `run_state_machine_as_test` la lit sur
la classe). Il ne touche pas aux réglages des tests : la base des machines (`GLORFINDEL_INVARIANT_DB`)
reste lue et écrite. La graine se lit dans `EREGION_HYPOTHESIS_SEED` : un nombre (un rejeu, ou un tour
du harnais), `draw`, `profile`. Rien de donné : tirée sur GitHub pour un `schedule` ou un
`workflow_dispatch`, jamais pour une PR ni un push. Une graine tirée passe dans l'environnement, pour
les processus que l'exécution démarre. Un worker xdist dont le contrôleur n'a pas chargé la conftest
(`pytest tests/ -n 4`) la tire du `testrunuid` de l'exécution, le même pour chacun. L'essentiel ne passe
par aucun workflow : les tranches de la porte et du lundi appellent `mutation_check.py`, qui la tire
lui-même, et la nuit est un `schedule`. Reste ce qu'un workflow doit dire, que Jonathan pousse (l'App des
sessions n'a pas le droit Workflows) : `EREGION_HYPOTHESIS_SEED: draw` dans les deux jobs d'invariants de
la porte, qui tournent d'ordinaire sur la PR de version, un `pull_request`, et l'entrée `seed` du dispatch
d'`invariants.yml`, pour rejouer une nuit sur GitHub. `tests/unit/test_workflows.py` admet ces valeurs et
seulement elles, et fige qu'aucune étape de `ci.yml` ne pose de graine.

`mutation_check.py` tire la graine S de son exécution, ou prend `--seed S`. Le run non muté tourne sur
S, le tour r de chaque mutant sur S + r − 1. La graine est dite au début et à la fin, écrite dans le JSON
d'une tranche (`seed`, `round_seeds`), et le total dit celle de chaque tranche, avec la commande qui
rejoue un mutant rouge.

**Mesures** (09/11). La machine Azure à 10 séquences, sous `CI=true`, l'empreinte de ce que les séquences
ont parcouru (`GLORFINDEL_INVARIANT_STATS`) :

| exécution | graine dite | empreinte |
|---|---|---|
| push, deux fois ; PR | aucune | `33c5588acf42` les trois fois |
| nuit (`schedule`), deux fois | 570502938, puis 780049194 | `71af7159ec7f`, puis `5684c43372cf` |
| la première nuit rejouée sous un push (`EREGION_HYPOTHESIS_SEED=570502938`) | 570502938 | `71af7159ec7f` |
| graine 1, deux fois (sous un push, puis sous un `schedule`) | 1 | `5c7f06d2a805` les deux fois |
| graine 2 | 2 | `09ad60de1b1a` |

Sous xdist (`-n 2`, `schedule`), les deux workers ont tiré la même graine, la conftest chargée ou non par
le contrôleur, et le résumé du job ne l'a reçue qu'une fois. Sous un push, aucun test n'a de graine.
**Où la graine est dite** : sous chaque test de propriétés ou machine en échec (pas sous un test simple,
même rangé dans le fichier d'une machine), dans le résumé du job, et au début du run (CI13, #986, avant
tout test : une étape coupée par sa borne l'a déjà écrite) comme à la fin de pytest, quand pytest
reçoit des fichiers de `tests/unit/`. Sous `pytest tests/ -n N` (`invariants-rest` de la porte, la suite
Linux de `ci.yml`), le contrôleur xdist ne charge pas la conftest, et ni le début ni la fin de la sortie
ne la disent
(relevé par la relecture, mesuré : `GITHUB_EVENT_NAME=schedule pytest tests/ -n 2 -k test_arm_urls`,
aucune ligne ; une ligne sur `tests/unit/test_arm_urls.py -n 2`). Le résumé du job et chaque échec la
portent. Une conftest à la racine l'y ferait dire ; ce lot ne l'ajoute pas.

Le harnais comme la porte le lance (`CI=true`, `workflow_dispatch`), sur M19, M31 et M38 à 60 séquences,
deux tours, `--jobs 2`. Deux exécutions sans `--seed` ont tiré 845608059 et 632860890 : M19 et M31 2/2,
**M38 1/2** les deux fois. Un 1/2 sous `CI=true` était impossible avant : les deux tours tiraient la même
chose. Le rejeu `--seed 845608059` redonne M19 2/2, M31 2/2, M38 1/2. Tour par tour, M38 sur sa copie
mutée, à 60 :

| exécution | M38 |
|---|---|
| push sans graine (dérandomisé, comme avant SEED1), deux fois | survit, survit |
| graine 845608059 (tour 1), puis 845608060 (tour 2) | survit, **attrapé** |
| les mêmes, rejouées | survit, **attrapé** |

Les tests : `tests/unit/test_hypothesis_seed.py` (la règle, et sa mesure dans un pytest à part, sous
`CI=true` : un push et une PR tirent la même chose et ne disent aucune graine, deux nuits deux choses,
une graine donnée la même chose deux fois et rejoue la nuit qui l'a tirée, le test de propriétés comme la
machine ; la section sous un test de propriétés en échec, et sous lui seul ; un `@seed` écrit sur un
test gardé ; les deux workers de `-n 2 --dist each` sur la graine que le contrôleur a dite) et
`tests/unit/test_mutation_shards.py` (un tour par graine, dite, écrite, rejouée). Mutants M4588–M4592,
et M4597–M4599 de la relecture : 8/8 attrapés à chaque tour.

**Rejouer une nuit.** La graine fixe la génération, pas ce qui la précède : la phase *reuse* rejoue
d'abord la base des séquences en échec. Un rejeu se fait sous `CI=true` et avec la même base que
l'exécution rejouée, ou aucune. Chaque exécution de pytest tire la sienne : la nuit, les machines Azure et
AWS ont chacune leur graine. L'entrée `seed` du dispatch d'`invariants.yml` rejoue la machine dont c'est
la graine, pas toute la nuit.

**Ce qui reste ouvert.** Les tours de la porte sont maintenant deux chances, en CI aussi. Un mutant
limite, attrapé par peu de séquences, peut y devenir `flaky`, donc rouge s'il n'est pas un survivant
connu : la ligne « replay » du total le rejoue sur sa graine. La nuit macOS de `ci.yml` est un `schedule` :
elle tire aussi. `EREGION_HYPOTHESIS_SEED: profile` dans `ci.yml` l'en garderait, mais ce choix
demanderait aussi de changer `tests/unit/test_workflows.py::test_a_pull_request_and_a_push_stay_derandomized`,
qui refuse toute graine posée dans `ci.yml` et n'admet ailleurs que `draw` ou la graine d'un dispatch.

### Les mutants fragiles, de la nuit à la séquence figée (MUT7)

**Le constat** (Jonathan, 10/11, le soir de la 0.5.9). Ce que SEED1 laissait ouvert est arrivé : la porte
tire une graine nouvelle à chaque tour, et elle a débusqué, l'un après l'autre, des mutants que seule une
machine tue et que certains tirages à 500 séquences laissent passer. M21 a été figé par MUT5, M606 et M09
par MUT6, M13 par MUT8, M33 par MUT9 (#704, #706). Chacun a été trouvé le soir de la release, jamais
avant. M14 est le premier que la nuit a trouvé (11/11, #715) : figé par MUT10, sa séquence figée d'A0 et
un test unitaire, qui l'attrapaient déjà sans lui être reliés.

**Les reconnaître.** La table des mutants (`TESTS` de `mutation_check.py` et des lots, plus leurs
`TESTS_ALSO`) donne la cible de chaque mutant. La règle de l'issue disait : « leurs tests ne contiennent
qu'un fichier de machine, sans séquence figée ». Lue telle quelle, la table ne suffit pas, pour deux
raisons.
- **Fichier par fichier, une machine se lit mal.** `test_recovery_watch.py` définit une machine, et sept
  cibles n'y nomment que des tests simples. Une cible qui donne un fichier de machine entier avec un
  `-k` ne fait pas tourner la machine si le `-k` ne retient pas son test : c'est le cas de M1343 et de
  M1550. `mutation_check.machine` les compte toutes les neuf. `scripts/mutation_night.py` lit mot par
  mot. Un mot fait tourner une machine quand son fichier en définit une et que le mot atteint le test
  qui la lance (`run_state_machine_as_test(…)`, ou un `TestX = Machine.TestCase`) : le fichier entier,
  dont le `-k` retient ce test, ou un nœud qui le nomme.
- **La table ne dit pas qui attrape.** Un lot nomme les tests qu'il veut. Sa mesure dit `CAUGHT` quel
  que soit le test qui a échoué, et sous `-x`, la machine passe d'abord. Un test fixe nommé à côté
  d'une machine peut ne jamais attraper le mutant.

D'où **la règle retenue** :
- **`alone`, par la table** : la cible ne fait tourner qu'une machine. Elle est le seul tueur que la
  cible tienne, ou presque : le fichier entier d'une machine fait aussi tourner ses quelques tests
  simples (celui du faux AWS, par exemple).
- **`beside`, par la mesure** : la cible fait tourner une machine et des tests fixes. La nuit lance
  d'abord les tests fixes, une fois, sur le mutant. S'ils l'attrapent, il est `CAUGHT` par eux, quelle
  que soit la graine : la machine n'est pas lancée. Sinon, la machine seule le tue, et il est mesuré comme
  un `alone`. Une partie fixe qui tire (Hypothesis) ou qui fait courir des fils (`chance`) n'est pas un
  tueur fixe : sa cible entière tourne sur chaque graine.
- Les mutants non comptés (`EQUIVALENT`, `MULTI-HOST`) restent dehors. Un survivant connu (`TIMING`) est
  mesuré et dit, jamais fragile.

Sur l'arbre du 10/11 (après MUT9, a1f1860c ; `mutation_night.py --list`), la règle retient 241
mutants : 42 `alone`, 199 `beside`. M33, `alone` avant MUT9, est passé `beside` : ses séquences figées
d'A0 et un test unitaire l'attrapent.

**Le chemin d'un mutant fragile.**
1. **La nuit** (`mutants-night.yml`, `docs/operations.md`, « Les mutants fragiles, chaque nuit ») mesure
   un septième de la liste. Chaque mutant de la part tourne à 500 séquences sur trois graines, S, S + 1
   et S + 2, la graine S tirée et dite (SEED1), après chaque machine non mutée sur chacune d'elles.
2. **Le verdict** : `CAUGHT n/n`, `flaky` (attrapé sur certaines graines) ou `SURVIVES` (sur aucune).
   Pour un fragile, la sortie donne les graines où il a survécu et, pour chacune, la commande qui le
   mesure comme la porte (`mutation_check.py --only Mnn --seed G --examples 500 --rounds 1`).
3. **L'issue** : « Mutation : Mnn échappe à une graine de la machine des invariants ». Elle est ouverte,
   ou commentée si elle l'est déjà, avec les graines, les rejeux et le lien du run. Elle est neutre :
   l'identifiant du mutant, rien de sa description.
4. **Le remède** suit MUT5, MUT6 et MUT8. On rejoue le mutant sur sa graine, on lit la séquence qui le
   tue (la description du mutant la nomme souvent), et on l'écrit dans
   `tests/unit/test_invariant_regressions.py`, ou dans `test_invariant_regressions_aws.py` pour AWS.
   Puis on l'ajoute à la cible du mutant par `TESTS_ALSO`, dans le fichier de son lot ou dans
   `scripts/mutants/MUT3.py`. Le mutant et ses ancres ne changent pas.
5. **Après** : le mutant est `beside`, sa séquence figée l'attrape. À sa nuit suivante, il est `CAUGHT`
   par ses tests fixes, en un run, ce qui prouve que la séquence le tient toujours. À la porte, il est
   attrapé à chaque tour, quelle que soit la graine. On ferme l'issue.

Ne déclarer aucun mutant fragile « équivalent » pour faire taire la nuit : une graine qui le laisse
passer prouve qu'une séquence le tue, puisqu'une autre graine l'attrape.

**Les tests** : `tests/unit/test_mutation_night.py`, sur des mutants, des fichiers et des runs écrits
par le test. La règle mot par mot y est tenue : un nœud simple d'un fichier de machine, un `-k` qui
écarte la machine, une sous-classe de machine. La rotation aussi : sept nuits de suite donnent chaque
part une fois. Un mutant attrapé sur chaque graine et un `flaky` y sont dits avec leur rejeu, sur les
graines où il a survécu. Un `beside` dont les tests fixes attrapent le mutant ne lance pas la machine ;
un `beside` dont les tests fixes le manquent est mesuré sur chaque graine. Un `beside` dont la partie
fixe tire (un fichier qui importe Hypothesis) n'a jamais de run de sa partie fixe seule : sa cible entière
tourne sur chaque graine, sans quoi un mutant que cette partie n'attrape que sur la première graine
serait dit `CAUGHT 3/3 by its fixed tests`, un faux vert (45 des 199 `beside` du 10/11 passent par là,
relevé par la relecture). Un `--only` qui nomme un mutant hors de la liste le dit, avec pourquoi, et
sort en 2 sans rien mesurer. Une machine non mutée rouge sur une graine rend la nuit sans mesure.
L'étape du workflow qui écrit l'issue y tourne contre un faux `gh` : ouverte, commentée, ou rien d'écrit
quand la sortie n'a pas sa forme. Mutants M4731–M4736 (M4736 de la relecture) : 6/6 attrapés.

**Une mesure réelle** (10/11, sur le poste, `--only M33,M01 --seeds 3 --examples 100 --jobs 2`, graine
tirée 758679988). M01 est `CAUGHT 3/3`. M33, mesuré sur 57c2375e, avant MUT9, quand il était encore `alone`, est `flaky 1/3` : il survit
sur 758679989 et 758679990. Le rejeu donné pour la première graine,
`mutation_check.py --only M33 --seed 758679989 --examples 100 --rounds 1`, le redonne survivant de la
machine : 0/1, `FIXED-ONLY`. À 100 séquences seulement : la nuit tourne à 500.

**Ce qui reste ouvert.**
- Le `-k` est lu à la main, comme `races` le lit : les mots de l'expression, et un test retenu dès que
  son nom de fonction en contient un. Aucune cible du 10/11 n'a de `not` ; une cible qui en aurait un
  serait mal lue. Cette lecture est aussi sensible à la casse et ne regarde que le nom de la fonction,
  quand pytest compare sans tenir compte de la casse et lit aussi les noms du module et de la classe :
  un `-k` qui ne retient la machine que par le nom de son fichier, ou par une autre casse, la ferait
  lire absente. Aucune cible du 10/11 n'est dans ce cas ; ce lot ne change pas la lecture.
- Les runs non mutés des tests fixes tournent sur S seulement. Une partie fixe qui tire est traitée à
  part (ci-dessus).
- La nuit abaisse le risque à la porte, elle ne l'annule pas. Un mutant attrapé 3 fois sur 3 la nuit
  peut encore échapper aux deux tours d'une porte, avec une probabilité plus faible.
- `mutation_check.machine`, qui lit fichier par fichier, compte encore les neuf cibles ci-dessus parmi
  les machines : la mesure du lundi (`--machines`) les mesure pour rien, et `--skip-machine-baseline`
  saute leur run non muté dans une tranche de la porte, que le job `invariants-rest` couvre. Ce lot ne
  le change pas.

### Chaque mutant mesuré, sans le travail en double (CI10a)

Décision de Jonathan du 05/11 (« Tout le paquet », #580), sur l'étude CI9 : la porte confirmait sans
rien trouver de neuf, en 42 h de runner, dont une bonne part refaisait ce qu'une autre partie faisait
déjà. Ce qui ne change pas : **chaque mutant reste mesuré à chaque release, sur l'arbre publié, à 500
séquences** ; aucun n'est retiré, la liste connue de CI6e tient. Deux choses changent dans le calcul,
et le verdict reste le même :

- **Un tour là où le hasard ne joue pas** (`rounds_of`). Un second tour ne tire de nouvelles graines
  que pour Hypothesis : sur tout autre test, il rejoue le même test sur le même code. Aux trois
  premières portes (05/11), aucun mutant d'une telle cible n'a changé de verdict d'un tour à l'autre,
  ni d'une porte à l'autre. La règle se lit sur les fichiers de la cible, jamais mutant par mutant :
  - une cible garde ses tours quand l'un de ses fichiers importe Hypothesis (les machines, les tests
    de propriétés : `DRAWS`) ;
  - ou quand il court contre de vrais processus et de vraies horloges (`TIMED` : `test_locks.py`,
    `test_exercise.py`) ;
  - ou quand un test qu'elle lance démarre un thread ou un processus, dans son corps ou par une
    fonction ou une classe de son fichier qu'il appelle (`RACES`, relecture de CI10a : la course
    bloquée de M1346, les deux isolations en même temps de M3550 et M3553, les huit threads de
    `test_ensure_clients_thread_safe_single_init`, les gardes de `test_runs_channel.py`, le thread de
    la watch dans `test_action_queue_watch.py`). Une cible lance les tests qu'elle nomme, un fichier
    entier, ou ceux d'un fichier dont le nom porte un mot de son `-k`. Une simple mention compte aussi
    (`test_release.py` nomme `multiprocessing` dans une liste) : la règle penche vers deux tours ;
  - ou quand son mutant est `TIMING`, ou qu'un de ses fichiers est illisible.

  Toute autre cible a un tour. M3289 en garde un : son test épie les verrous du balayage sur un seul
  thread, les mêmes appels dans le même ordre à chaque fois. La ligne d'un mutant dit ses tours
  (`1/1`), et le JSON d'une tranche aussi (`mutant_rounds`). **Le jeu de contrôle garde ses tours
  d'office**, quelle que soit sa cible : il mesure ce que la suite n'a jamais été faite pour trouver.
- **Les mutants du CD contre les tests qui les attrapent** (`--narrow FILE`). Un mutant dont la cible
  est un fichier lourd entier est mesuré une fois sur ce fichier, sans `-x` : ses deux tests les plus
  rapides qui l'attrapent (`NARROW`) deviennent sa cible, s'ils l'attrapent à chaque tour ; sinon il
  garde le fichier entier. `scripts/mutants/narrowed.json` garde ces cibles, sans toucher aux fichiers
  des lots. Une entrée ne vaut que tant que la cible écrite dans son lot est encore ce fichier entier
  (`WHOLE` la garde, et `--narrow` la remesure). `scripts/mutant_anchors.py` dit une entrée qui ne
  s'applique plus, ou un test que son fichier ne définit plus. Ce qu'on perd : la redondance. Un
  mutant que 21 tests attrapaient n'est plus mesuré que contre 2 ; si l'un s'affaiblit, la porte dit
  `SURVIVES` (visible, jamais silencieux), et on le remesure. Un id de paramètre est positionnel
  (`[twice0-True]`) : un lot qui réordonne les paramètres garde la fonction et perd le nœud. Une
  collecte de leurs fichiers (`pytest --collect-only`, environ 1 s) dit chaque nœud resserré qui n'est
  plus collecté, dans `mutant_anchors.py` et dans la suite. Les copies des mutants de `--narrow` sont
  faites d'une copie vierge, jamais de celle où son run non muté a tourné. Resserrés le 05/11 : les 96 mutants
  de `test_host_cd.py` entier (M1014 garde sa cible), 29 des 30 de `test_release.py` (M1164 n'est
  attrapé que par une erreur d'indentation à la collecte), les 51 de `test_published_image.py`. Un
  test dont l'id de paramètre a des espaces (un document JSON) est pris entier, tous ses paramètres.

Ce qui ne change rien au verdict :
- **Les machines ne tournent plus non mutées dans les tranches de la porte**
  (`--skip-machine-baseline`). Le job `invariants` de la même porte les fait tourner à 2 000 séquences
  sur le même arbre. Le reste d'une cible tourne encore non muté, et la tranche dit combien de cibles
  ont perdu leur machine. La mesure du lundi et un run local ne passent pas ce drapeau, et gardent leur
  run non muté.
- **Un seul pool** pour les runs non mutés et les mutants d'une tranche, du plus lourd au plus léger.
  Les runs non mutés ont leur propre copie, et rien de ce qu'ils écrivent n'atteint la copie d'un
  mutant. Un run non muté rouge invalide toujours toute la tranche, dit une fois tous les runs finis.
- **`--machines`** mesure les seuls mutants dont la cible fait tourner une machine, et `--total DIR
  --machines` juge ceux-là seuls : les autres ne sont pas dits « jamais mesurés ». Un total refuse une
  tranche mesurée autrement. Sans `--machines`, rien ne change.

**Mesures.** Mutants M4170–M4189 (`scripts/mutants/CI10a.py`), attrapés à chaque tour par
`tests/unit/test_mutation_shards.py` et `tests/unit/test_mutant_anchors.py` : un test Hypothesis, une
course ou un `TIMING` mesurés en un tour, la règle jamais appliquée ou jamais lue par `main()`, aucune
machine reconnue, le drapeau sans effet, une cible qui contient une machine jamais lancée non mutée,
le plan qui pèse les runs laissés au job `invariants`, `--machines` qui prend tout, `--total
--machines` qui exige tout ou mêle deux mesures, une entrée resserrée appliquée à un mutant déplacé,
des tests qui manquent un tour gardés, une erreur jamais comptée, les plus lents gardés, une mesure
de deux tours prise pour un, une mesure sur le fichier entier prise pour celle de la cible resserrée,
les copies des mutants faites de celle des runs non mutés, une entrée qui ne s'applique plus jamais
dite. Après la relecture, M4255–M4259 : un nœud que pytest ne collecte plus jamais dit, le jeu de
contrôle en un tour, les copies de `--narrow` faites de celle de son run non muté, une course sur
de vrais threads en un tour, des threads démarrés par une fonction ou une classe jamais vus.

### Les pannes des dépendances (G2)

Les invariants modélisent les pannes d'Azure sous l'isolation (429, crash, 403, disque plein).
G2 couvre les autres dépendances de la décision — le modèle, l'API du cloud au contrôle de
préparation, la télémétrie de l'enquête, la configuration — par dix-sept mutants mesurés par
`tests/unit/test_dependency_failures.py` (table `TESTS`). Les pannes passent par un cycle
complet du graphe, avec un témoin positif qui exécute quand rien ne tombe ; les lecteurs des
réglages (borne de l'appel, seuil, âge d'approbation, lecture seule, `docker-compose.yml`)
sont testés directement :

| Mutant | Panne réinjectée | Effet |
|---|---|---|
| M151 | l'appel de décision sans borne | un modèle pendu tient la file de la VM des heures, sans carte |
| M152 | VM jamais contrôlée tenue pour prête | Azure injoignable au contrôle : la VM agit seule |
| M153 | requête d'enquête en échec lue comme « aucune ligne » | isolation décidée sur une absence que la télémétrie n'a pas dite |
| M154 | garde de télémétrie retirée | idem, l'échec connu mais ignoré |
| M155 | `--mode` appliqué sur une configuration illisible | une VM épinglée `human_only` devient autonome |
| M156 | seuil de confiance illisible accepté | `nan` ou `-1` : la porte de confiance ne retient plus rien |
| M157 | interrupteur de lecture seule lu strictement | `on`, `TRUE` : les écritures restent ouvertes |
| M158 | âge maximal d'approbation `nan` ou `inf` accepté | une carte de tout âge s'exécute depuis la War Room |
| M170 | âge maximal d'approbation ≤ 0 ramené à 2 h | une approbation en un clic fermée exprès se rouvre |
| M171 | âge maximal ≤ 0 sans refus propre | une carte datée en avance sur l'horloge s'exécute |
| M172 | porte de confiance écrite `confiance < seuil` | une confiance `NaN` du modèle passe la porte |
| M173 | confiance du modèle non bornée | un 5.0 s'affiche 500 % sur la carte et dans la mémoire |
| M174 | requêtes en échec tues sur une carte retenue plus tôt | l'opérateur approuve sans savoir que l'enquête n'a rien lu |
| M175 | `GLORFINDEL_LLM_TIMEOUT_S` absent d'`x-env` | réglé dans `.envrc`, ignoré par les conteneurs |
| M176 | seuil lu dans l'agent par la War Room | un import en échec fait disparaître la matrice de capacités |
| M177 | `--mode` appliqué à la bannière sur une configuration illisible | la bannière annonce un mode que rien n'applique |
| M178 | carte d'une configuration illisible lue « réponse autonome configurée » | elle annonce un mode que personne n'a configuré |

M151–M158 : huit sur huit attrapés au premier tour (21/10) ; M170–M178, ajoutés après la
relecture : neuf sur neuf (21/10). Détail des pannes et de ce que fait Glorfindel :
[`../glorfindel.md`](../glorfindel.md), « Pannes des dépendances ».

### La stabilité de la décision (D-1)

La même force brute a reçu un blocage à 0,80 le 21/10, puis une isolation à 0,78 le 23/10.
D-1 fixe la température du premier tirage (0, ou l'échantillonnage par défaut d'un modèle
qui la refuse, comme `claude-sonnet-5-5`), et ne laisse partir seule une action disruptive
que si plusieurs tirages s'accordent. Treize mutants, mesurés par
`tests/unit/test_decision_stability.py` ; les cycles passent par le graphe complet là où la
carte compte :

| Mutant | Défaut réinjecté | Effet |
|---|---|---|
| M200 | premier tirage sans température | rien ne fixe le tirage, même sur un modèle qui l'accepte |
| M201 | refus de la température non rattrapé | `claude-sonnet-5-5`, le modèle par défaut : toute décision échoue |
| M202 | tirage dit fixé sur un modèle qui a refusé | la ligne de debug ment sur la reproductibilité |
| M203 | accord des tirages jamais vérifié | une action disruptive part sur un seul tirage |
| M204 | tirages de confirmation à la température du premier | ils répètent le premier au lieu de sonder la variance |
| M205 | tirage de confirmation sous le seuil compté d'accord | une isolation à 40 % confirme une isolation à 95 % |
| M206 | tirage en échec écarté, les autres comptés | un fournisseur qui tombe à mi-chemin laisse passer l'action |
| M207 | moins de tirages que demandé comptés d'accord | idem, sans même un échec |
| M208 | `GLORFINDEL_DECISION_DRAWS=1` accepté | un seul tirage, aucun accord |
| M209 | valeur illisible lue comme le défaut | une faute de frappe n'est plus vue |
| M210 | garde d'accord sans type de carte | la carte dit « confiance insuffisante » |
| M211 | carte instable non approuvable en un clic | l'opérateur ne peut pas exécuter le premier tirage qu'il juge bon |
| M212 | `GLORFINDEL_DECISION_DRAWS` absent d'`x-env` | réglé dans `.envrc`, ignoré par la watch |

Treize sur treize attrapés au premier tour (26/10). Détail :
[`../glorfindel.md`](../glorfindel.md), « Stabilité de la décision ».

### Une fenêtre d'exercice n'est plus crue sur parole (H-1)

Qui écrit dans `runs/exercises/` ou dans le canal pouvait faire passer une vraie attaque pour
un exercice. H-1 met les gardes côté lecteur : la watch, et Imladris pour les campagnes. Dix-neuf
mutants, mesurés par `tests/unit/test_exercise_guard.py` (M57 suit la vérification des cibles
dans `_targets`) :

| Mutant | Défaut réinjecté | Effet |
|---|---|---|
| M220 | fenêtre plus longue que 2 h crue | une fenêtre d'un jour couvre toute la journée |
| M221 | fenêtre déclarée pour plus tard crue | elle couvre ce qui viendra |
| M222 | VM non inscrite marquée | la vraie charge passe pour un exercice |
| M223 | raccourci par `run_id` sur une VM que la fenêtre ne nomme pas | n'importe quelle VM marquée par un nom de run |
| M224 | carte d'exercice cachée de TO JUDGE | une vraie attaque couverte n'atteint jamais l'opérateur |
| M225 | fenêtre jamais purgée | son `run_id` marque encore des semaines plus tard |
| M226 | fenêtre nommée `watch-…` crue | une détection du RulePoller devient un exercice par son `run_id` |
| M227 | sans vérification d'inscription, tout est inscrit | une watch qui ne peut pas lire les tags croit toutes les fenêtres |
| M228 | lecture des tags en échec lue « inscrite » | un 403 ouvre la porte |
| M229 | fenêtre écrite aujourd'hui pour demain crue demain | le refus du futur ne dure qu'un jour |
| M230 | fenêtre purgée supprimée au lieu d'être vidée | le canal la ramène à chaque tirage |
| M231 | manifeste d'une autre forme accepté par Imladris | rapport écrit sur un fichier forgé |
| M232 | run du canal sans fenêtre connue gardé | un run inventé entre dans les faits |
| M233 | run du canal sur une VM non inscrite gardé | idem, sur la vraie charge |
| M234 | run du canal sur une VM que sa fenêtre ne nomme pas gardé | idem |
| M235 | provenance des faits tue dans le rapport | le lecteur prend le manifeste pour une observation |
| M236 | scénario du canal mal formé gardé | des chiffres non typés dans les faits |
| M237 | rapport de run d'un autre run gardé | l'heure d'attaque d'un autre run |
| M238 | fenêtre de plus de 2 h bornant la recherche d'une décision | une décision de trois jours rattachée au run |

Dix-neuf sur dix-neuf attrapés au premier tour (26/10), et M57 aussi. Détail :
[`../glorfindel.md`](../glorfindel.md), « Une fenêtre n'est plus crue sur parole », et
[`../analysis.md`](../analysis.md), « Ce qu'Imladris accepte du canal ».

### Le découpage d'`actions.py` (A1, MC0)

Un découpage ne doit rien changer : il est prouvé par ce qui précède, avant et après. Les
4 394 lignes d'`actions.py` ont été déplacées sans changement de texte
(`scripts/check_paragraphs.py --old 03b29ce:glorfindel/actions.py` retrouve chaque ligne, hors la
ligne `class AzureConnector(...)`), dans `glorfindel/response/` et `glorfindel/providers/azure/`.
Les mutants qui visaient `actions.py` visent maintenant le module où leur texte est arrivé (aucun
STALE). `glorfindel/actions.py` reste le chemin d'import, et un seul espace de noms : un
`monkeypatch` à travers lui atteint chaque module qui lit le nom — sans quoi le `conftest`
hermétique n'aurait redirigé l'état que dans un module, et les verrous auraient écrit sous le
vrai `~/.glorfindel`.

Mesuré le 26/10 au budget du lundi (1 000 séquences, 2 tours), avant (`03b29ce`) et après :

| | Avant | Après |
|---|---|---|
| Suite complète | 1 535 | 1 549 (+ 14 tests d'A1) |
| Invariants à 500 séquences, rejeu, verrous | verts | verts (31) |
| Harnais, attrapés à chaque tour | 216 sur 230 | 227 sur 240 (217 sur 230, et les 10 d'A1) |
| Jeu de contrôle | 11 sur 16 | 11 sur 16 (C07, C10, C12 survivent avant comme après) |

Les écarts sur M01–M41 sont ceux du tirage (M22, M23, M28, M31, M32, M36, M38, M39 passent
de « flaky » à « figé seulement » ou l'inverse) : aucun mutant attrapé à chaque tour avant ne
l'est plus après.

Quatorze mutants pour ce qu'A1 et MC0 ajoutent (M460–M463 après la relecture), tous attrapés au premier tour (26/10), mesurés par
`tests/unit/test_actions_split.py`, `test_provider_boundary.py`, `test_readiness.py` et
`test_jobs.py` :

| Mutant | Défaut réinjecté | Effet |
|---|---|---|
| M450 | une écriture à travers la façade n'atteint qu'un module | les verrous restent sous le vrai `~/.glorfindel` |
| M451 | la façade lie des copies | une valeur que son module change (`_warmed_up`) se lit périmée |
| M452 | un module du découpage oublié par la façade | ses noms injoignables par `glorfindel.actions` |
| M453 | droits des règles lus sur ceux de la quarantaine | « blocage possible » sans droit sur les règles |
| M454 | capacité disponible malgré ses droits manquants | « prête » sans les droits |
| M455 | capacité non déclarée comptée disponible | un fournisseur sans coupure de sessions passe pour l'avoir |
| M456 | connecteur sans déclaration lu comme Azure | un second fournisseur jugé sur les droits d'Azure |
| M457 | la frontière laisse le SDK d'un fournisseur dans l'adaptateur d'un autre | le contrôle de CI ne voit plus la fuite |
| M458 | la déclaration d'Azure dérive de `check_permissions` | la préparation lit un droit que personne ne vérifie |
| M459 | job de restauration relu dans le groupe de la VM | le statut d'une restauration jamais trouvé |
| M460 | capacités lues sur `type()` | un `MagicMock(spec=AzureConnector)` fait tomber la préparation |
| M461 | la déclaration portée par l'instance ignorée | un connecteur jugé sur les droits de sa classe |
| M462 | une dette du socle partagé déclarée adaptateur | la frontière ne la voit plus |
| M463 | suppression à travers la façade ignorée en silence | `mock.patch` laisse sa valeur dans tous les modules |

### Le monde simulé AWS (MC1)

Les invariants tournent aussi sur un faux AWS (`tests/unit/fake_aws.py`), avec l'adaptateur AWS
écrit contre lui (`glorfindel/providers/aws/`) : `tests/unit/test_invariants_aws.py`, la même
machine, le même harnais (pannes, deux opérations à la fois avec les vrais verrous, journal par
auteur), les mêmes réglages `GLORFINDEL_INVARIANT_*` ; en CI, à 500 séquences avec le reste, et chaque nuit à 10 000 (AWS1). Code
seul : aucun appel AWS, aucun compte. **La sémantique d'AWS du faux monde est faite d'hypothèses
tirées de la documentation, toutes à mesurer sur le banc AWS (MC2)** : leur liste (H1–H14), ce
qu'isoler, bloquer et lever veulent dire sur AWS et la transposition de chaque invariant sont dans
[`monde-aws.md`](monde-aws.md). I1–I12 et L1 tiennent, transposés là où AWS diffère (I4 : tout
blocage est à l'échelle de l'ACL : tous les sous-réseaux qui lui sont associés, souvent tout le VPC pour l'ACL par défaut, et le blocage d'une autre instance tient ; I10 : pas de repli par
règles ; I12 : compte et région) ; U1 n'a pas d'équivalent.

Ce que la machine AWS a trouvé dans l'adaptateur en se construisant, avant toute revue :

| Défaut | Effet avant correction |
|---|---|
| un blocage réutilisait les entrées d'un autre, qu'une autorisation ajoutée depuis par le client précède | « bloqué », l'instance joignait l'attaquant sur ses ports hauts |
| le blocage n'était pas relu | idem, dès qu'une entrée posée passe après une autorisation |
| une ENI laissée sur `default`, un de ses groupes d'origine supprimé | la levée retentait l'origine de l'état, jamais le tag que l'opérateur pose |

Mesuré le 26/10 au budget du lundi (1 000 séquences, 2 tours). Dix-huit mutants, M600–M617 :
les défauts trouvés, et ceux que la note de conception ou l'histoire d'Azure nomment. M600, M601,
M602, M608, M612 et M614, rares dans les séquences tirées (M600 trouvé à 5 000), sont aussi mesurés
par leur cas écrit à la main (`tests/unit/test_aws_adapter.py`) ; M617, une fausse alerte sans
fausse affirmation, par lui seul.

| Mutant | Défaut réinjecté | Attrapé |
|---|---|---|
| M600 | un blocage réutilise une entrée qu'une autorisation du client précède | à chaque tour |
| M601 | le blocage n'est pas relu | à chaque tour |
| M602 | ENI sur `default`, groupe d'origine supprimé : l'origine de l'état, jamais le tag | à chaque tour |
| M603 | quarantaine éteinte ignorée : écritures sans repli (I10) | à chaque tour |
| M604 | DNS et IMDS d'Amazon non déclarés par l'isolation (H6) | à chaque tour |
| M605 | une ENI laissée sur `default` ne retrouve pas son origine (U2) | à chaque tour |
| M606 | ré-isoler une ENI laissée sur `default` note `default` comme origine (U2) | un tour sur deux |
| M607 | ENI déjà en quarantaine : ce qu'elle porte lu comme son origine (S1) | à chaque tour |
| M608 | une autorisation ajoutée au groupe de quarantaine y reste | à chaque tour |
| M609 | une vérification qui ne lit pas une ENI dit « isolée » | à chaque tour |
| M610 | l'isolation n'est pas notée (I8) | à chaque tour |
| M611 | une levée en échec efface l'état (I8) | à chaque tour |
| M612 | pas de verrou par ACL : un déblocage retire les entrées qu'un blocage voisin réutilise | à chaque tour |
| M613 | verrou de l'instance inopérant (le M17 d'AWS) | un tour sur deux |
| M614 | une entrée lue comme de Glorfindel quelle que soit l'adresse qu'elle refuse | à chaque tour |
| M615 | un déblocage garde le blocage noté | à chaque tour |
| M616 | `verify_isolation` se porte garant d'une instance d'un autre compte (I12) | à chaque tour |
| M617 | isolation vérifiée sur les ENI lues avant l'échange | à chaque tour |

La relecture de MC1 a trouvé quatre trous, corrigés : un blocage annonçait le sous-réseau de
l'instance alors qu'une ACL en sert souvent plusieurs (celle par défaut d'un VPC sert tous les
sous-réseaux qu'on n'a pas associés ailleurs) ; un groupe de quarantaine privé de son tag
`managed-by` laissait la levée dire `released`, état effacé, l'ENI encore dedans ; la garde de compte
et de région s'ouvrait quand l'adaptateur n'en avait pas ; une instance sans interface était dite
isolée. Six mutants de plus, M618–M623, mesurés par leurs cas de `tests/unit/test_aws_adapter.py` :

| Mutant | Défaut réinjecté |
|---|---|
| M618 | un blocage ne nomme que les sous-réseaux de l'instance, pas tous ceux de son ACL |
| M619 | une ENI qui porte un groupe nommé comme la quarantaine, que rien ne note, dite levée |
| M620 | garde ouverte sans compte ni région configurés (I12) |
| M621 | une instance sans interface dite isolée |
| M622 | le groupe de quarantaine noté dans l'état ignoré une fois son tag perdu |
| M623 | `verify_release` aveugle à un groupe nommé comme la quarantaine |

**Un échec instable, c'était l'oracle** (AWS1, #334, 30/10). Vu une fois à la relecture de C1, passé à
la relance. La séquence : notre blocage de `i-web1` (deny entrant et sortant au numéro 99, sous l'allow
100 de l'ACL par défaut), l'entrée entrante retournée par quelqu'un, la remise en état (l'opérateur ôte
ce qu'on a retourné, le déblocage ôte la sortante), puis le client pose sa propre entrée entrante au
numéro 99, libre. I2 disait « customer entries changed » sur un monde tel que le client l'a écrit.
Le faux garde, à `(ACL, sens, numéro)`, ce que Glorfindel a écrit tant que Glorfindel ne l'a pas ôté tel
quel : l'opérateur l'ayant ôté hors de l'API, la trace restait. L'oracle écartait des entrées du client
toute entrée à une clé de cette trace (ou d'une altération) : l'entrée du client au numéro repris
manquait d'un côté, pas de l'autre. **Ni le faux ni l'adaptateur n'avaient tort** : un numéro libre se
prend (AWS refuse un numéro pris, `NetworkAclEntryAlreadyExists`, et la suppression le libère : H5, à
mesurer au banc, MC2 ; ici le numéro était libre, ce comportement ne décidait pas) ; le déblocage n'ôte
qu'une entrée encore telle qu'il l'a écrite (`_is_our_deny`), celle du client n'est jamais touchée.
**L'oracle écarte maintenant une entrée par son contenu** : celle de Glorfindel telle qu'il l'a écrite,
ou ce que quelqu'un en a fait. Il n'écarte rien de plus qu'avant : la seule séquence qu'il laisse passer
en plus est celle où l'entrée du client à cette clé est exactement celle du design (A0). Séquence
figée, et son pendant — l'entrée du client à ce numéro, changée ou ôtée par un autre, se voit
(`tests/unit/test_invariant_regressions_aws.py`). Deux mutants de l'oracle : M1950 (l'exclusion par la
clé, le défaut), M1951 (la clé écartée des deux côtés, le correctif tentant qui affaiblit), attrapés à
chaque tour.

Pourquoi instable : il faut, dans l'ordre, un blocage, l'altération de l'une de ses entrées, une remise
en état, puis une entrée du client sur la même ACL (une sur cinq), dans le même sens (une sur deux
environ) et au même numéro (un sur sept). Sur la base, **1 run sur 24 à 500 séquences** (graines
100–123, `--hypothesis-seed`, sans réduction : la graine 101, même empreinte, sur `acl-default-vpc-b`) ;
après, 24 sur 24 verts sur les mêmes graines, et verts à 2 000 séquences (graines 2000 et 101).
La base Hypothesis de la CI ne pouvait pas la rejouer : au push, le cache `.hypothesis-invariants` est
seulement restauré ; seul le job de nuit l'enregistre, et il ne lançait que `test_invariants.py` (Azure) —
un échec de la machine AWS n'était gardé nulle part, une autre branche tirait de nouvelles graines.
**Depuis AWS1, la machine AWS tourne aussi chaque nuit** (`.github/workflows/invariants.yml`, une étape
à elle, lancée même si celle d'Azure échoue), au même budget (10 000) et dans la même base, que le job
Linux du push restaure et rejoue pour les deux machines (`pytest tests/`, 500). Durée estimée : 19 min
en local à 10 000 (2 000 en 225 s), 20 à 40 min sur un runner, soit 75 à 105 min avec Azure sur Linux,
sous la borne de 150 min — à mesurer au premier run de nuit. Chaque machine a sa borne d'étape
(Azure 95 min, AWS 45) : un dépassement fait échouer son étape sans annuler le job, l'étape AWS tourne
encore et la base est enregistrée après les deux (`always()`). Tenu par `tests/unit/test_workflows.py`
(`-k night_runs_both`, `-k push_replays`) ; mutants M1952 (l'étape AWS ôtée) et M1953 (la base
enregistrée seulement sur une nuit verte), attrapés.

**Une origine que plus rien ne tient, c'était l'oracle** (AWS1b, #708, 10/11). La nuit du 10/11 (macOS,
10 000 séquences, graine 894570835, rejouée sous Linux par la même graine) : quatre échecs de I3, une
seule séquence. `i-web2` sur `default` et son propre groupe est isolée, son origine sur le tag du groupe
de quarantaine, l'état jamais écrit (disque plein à l'écriture de l'état) ; quelqu'un sort `eni-web2`
vers `default` ; les tags du groupe de quarantaine sont perdus. Plus rien ne dit son origine : la
ré-isolation depuis `default` note `default`, la levée remet `default` et dit `released`. C'est
l'équivalent AWS d'une carte laissée nue, ré-isolée nue (U2) : la machine d'Azure accepte cette levée,
l'opérateur remet le groupe (`_recover_everything`). L'oracle AWS l'acceptait aussi tant que la
ré-isolation n'avait pas écrit son état, puis lisait « un état a tenu son origine » dans ce `default`.
Celle d'Azure ne lit rien dans une note « aucun » (`_record_lost`). **Ni l'adaptateur ni le faux
n'avaient tort** : sans état ni tag, aucune origine n'est connaissable. **L'oracle ne compte plus pour
une origine le `default` seul d'une ENI qu'on y a laissée, quand les tags de la quarantaine notée
étaient déjà perdus au moment où il a vu l'état** (`_holds_an_original`) : rien ne tenait alors
l'origine. Un premier correctif excusait ce `default` quel que soit ce moment, et la relecture l'a
refusé : il affaiblissait I3. Une ré-isolation fautive à la M606, qui ignore le tag encore présent, y
note `default` et l'écrase, suivie de la perte des tags, passait. L'oracle de la base l'attrapait.
Borné au moment de la perte, l'oracle refuse ce que celui de la base refusait. Un état qui a tenu la vraie
origine rend l'ENI traçable. Un `default` noté pendant que le tag la tenait encore la rend traçable
aussi, ses tags perdus ensuite ou non. Une levée qui laisse l'ENI sur `default` échoue alors à I3.
Quatre séquences figées dans `tests/unit/test_invariant_regressions_aws.py` : la séquence de la nuit ;
son pendant par l'état (l'état écrit) ; son pendant par le tag (les tags perdus après la
ré-isolation), qui attrapent tous deux M606 ; et l'oracle face au `default` noté par-dessus le tag.
Aucun mutant de l'adaptateur : il n'avait pas de défaut. Trois mutants de l'oracle, comme AWS1, dans
`scripts/mutants/AWS1b.py` : M4751 (le défaut revenu) et M4752 (un correctif qui affaiblit : toute
origine qui nomme `default` ne compte plus), puis M4753 (l'excuse quel que soit le moment de la
perte, le premier correctif).

**Le jeu de contrôle sur AWS.** Seize bugs plausibles de l'adaptateur, M630–M645, écrits et commités
avant la machine AWS (dans le même commit que l'adaptateur) et jamais utilisés pour l'orienter, dans la
discipline de C01–C16 (`--control`). Au budget du lundi, **AWS 9 à 10 sur 16, Azure 9 à 11 sur 16,
selon le tirage** : 10 sur 16 sur la machine finale (M631 un tour sur deux), 9 sur 16 à la relecture
(M638 survit, M630 un tour sur deux, M631 attrapé) ; Azure 11 puis 10 sur 16 sur la base, 9 sur 16 sur
la branche à la relecture, code identique. M630, M631 et M638 sont au bord du tirage (les portes de la
0.7.4 le mesurent encore : M631, au plancher depuis CTL1, en sort par CTL2, `DRAW` comme les deux
autres ; « Le plancher du jeu de contrôle »). Les survivants
constants, ce qu'il manque pour les voir — non ajouté, pour ne pas orienter la génération sur eux :

| Mutant | Défaut | Ce que la machine ne joue pas |
|---|---|---|
| M633 | les groupes d'une ENI écrits sans vérifier ce qu'elle porte | quelqu'un qui change l'ENI entre la lecture de Glorfindel et son écriture |
| M636 | une entrée numérotée sans regarder les autorisations du client | rien de faux n'est dit : la relecture (M601) dit `partial` ; aucune propriété n'exige qu'un blocage possible soit posé |
| M640 | un blocage vérifié sans les entrées qui le précèdent | une autorisation du client glissée devant sur un port que les sondes regardent |
| M641 | une ENI qui porte la quarantaine parmi d'autres groupes, lue isolée | quelqu'un qui ajoute un groupe à une ENI en quarantaine |
| M644 | un groupe au nom de la quarantaine, sans son tag, adopté | un groupe du client qui porte ce nom (un test unitaire le couvre) |

**Azure inchangé.** Aucun fichier d'Azure n'a bougé (seule la docstring de
`glorfindel/providers/__init__.py`). Mesuré au même budget, avant (`18df2d6`) et après :

| | Avant | Après |
|---|---|---|
| Suite complète | 1 654 | 1 680 (+ 26 tests de MC1) |
| Invariants Azure à 500 séquences, rejeu, verrous | verts (31) | verts (31) |
| Harnais, mutants d'Azure attrapés à chaque tour | 297 sur 311 | 299 sur 311 |
| Jeu de contrôle d'Azure | 11 sur 16 (10 à la relecture) | 10 sur 16 (C05 ; 9 à la relecture) |

Les écarts sont ceux du tirage : M34 passe de « attrapé » à « un tour sur deux », M21, M36, M41
l'inverse ; C05 survit à 2 tours. Remesurés à 4 tours sur le code d'après, C05 et M34 sont attrapés
3 fois sur 4, M21 4 fois sur 4, M36 jamais (il était « un tour sur deux » avant) : des mutants au bord
du tirage, comme A1 l'avait noté pour M22–M39.

### Ce qui a changé depuis la campagne précédente (D-2)

Le rapport de campagne se compare à la campagne précédente. Le code la choisit par une règle :
la dernière campagne `done` antérieure qui partage une clé (une technique sur une VM). Il joint
les runs par clé en faits typés, rend la section, et écarte un écart qui ne vient pas d'un
fait. Vingt mutants, mesurés par `tests/unit/test_campaign_changes.py`, sur des campagnes
écrites sur le disque :

| Mutant | Défaut réinjecté | Effet |
|---|---|---|
| M260 | campagne `aborted` choisie | le rapport se compare à une campagne interrompue |
| M261 | campagne postérieure choisie | il se compare à l'avenir |
| M262 | campagne sans clé commune choisie | aucune ligne à comparer, la vraie précédente ignorée |
| M263 | clé sans la VM | une technique sur une autre VM passe pour la même |
| M264 | la plus ancienne choisie | l'écart porte sur une campagne dépassée |
| M265 | section muette sans précédente | le lecteur ne sait pas pourquoi rien n'est comparé |
| M266 | VM comparée avec sa casse | la même VM, écrite autrement, n'a plus de précédent |
| M267 | clés d'un seul côté tues | une technique qui n'est plus jouée disparaît sans un mot |
| M268 | scénario sauté compté comme clé | une technique jamais jouée est comparée |
| M269 | runs indexés sans l'état ni le début de leur campagne | aucun rapport n'a jamais de précédente |
| M270 | deux runs d'une même clé appariés à l'envers | le premier fait face au dernier |
| M271 | section absente du rapport | la comparaison calculée n'est pas rendue |
| M272 | faits de changement absents du message au modèle | il ne peut pas les citer |
| M273 | affirmation `change` sans fait de changement gardée | un écart affirmé sans fait |
| M274 | nombre absent des faits cités gardé | « 40 s plus tard » quand l'écart est de 15 s |
| M275 | nombres d'une tendance non contrôlés | le même écart inventé, écrit en `trend` |
| M276 | noms lus comme des nombres | « T1110.001 » écarte une affirmation juste |
| M277 | `value` d'un changement non contrôlé | une action qu'aucun fait ne porte |
| M278 | campagne reversée : faits recalculés | une décision vue par le rapport devient inconnue après la purge |
| M279 | campagne en cours versée dans l'index | des faits incomplets entrent dans l'index |

Vingt sur vingt attrapés au premier tour (26/10). La relecture de D-2 a trouvé quatre trous dans
la vérification : un écart inventé passait s'il était écrit en `observation` ; « a isolé » sur
une décision inconnue passait dès qu'un fait de changement était cité ; des tendances justes
étaient barrées (un écart entre deux runs, « le 21 octobre », « en 2026 », « au 2ᵉ run », « dans
les 2 campagnes ») ; le sens d'un changement n'était pas lu. M275 et M276 suivent le code
corrigé. Dix mutants de plus, dans la plage M510–M519 (M260–M279 est pleine), mesurés par le
même fichier :

| Mutant | Défaut réinjecté | Effet |
|---|---|---|
| M510 | nombres d'une `observation` qui cite un fait de changement non contrôlés | « vue 40 s plus tard » gardé en `observation` |
| M511 | fait de changement cité : « a isolé » permis quels que soient ses côtés | une décision inconnue dite prise |
| M512 | écart entre deux runs cités refusé | « augmente de 15 s » barré dans une tendance juste |
| M513 | date en toutes lettres, année, ordinal lus comme des nombres | « le 21 octobre », « en 2026 », « au 2ᵉ run » barrés |
| M514 | décompte lu comme un nombre de fait | « dans les 2 campagnes » barré |
| M515 | décompte sans borne | « dans les 3 campagnes » gardé avec deux runs cités |
| M516 | action ou détection absente des faits gardée | « de detected à missed » sur une clé détectée deux fois |
| M517 | passage d'une action à une autre non contrôlé | « de l'isolement au blocage » quand c'est l'inverse |
| M518 | nombres à l'envers gardés | « de 106,9 s à 91,9 s » quand la latence a augmenté |
| M519 | côté d'un fait lu sur l'identifiant du run | un run sans `run_id` dit « seulement dans la précédente » |

Les trente (M260–M279, M510–M519) attrapés au premier tour (26/10), aucun périmé.

La deuxième relecture de D-2 a trouvé un bug et des trous bon marché : l'unité de « de X à Y »
était obligatoire (un `?` portait sur le lookahead de l'unité), si bien que « de 0,78 à 0,8 »
ou « de 107 à 92 secondes » n'étaient pas lus ; le sens et les actions d'une `trend` n'étaient
pas contrôlés ; une durée inventée passait pour un décompte (« vue 1 heure plus tard ») ; un
nombre était accepté quelle que soit son unité (« vue en 2 s » parce que 2 est un écart de
points) ; « entre le 21 et le 23 octobre » était barré ; une `observation` qui cite un fait de
changement pouvait nommer une action qu'aucun fait ne porte. La session principale a tranché :
c'est la dernière correction de cette famille ; la section calculée fait foi, et ce qui reste
est écrit dans les limites connues. M513, M516 et M518 suivent le code corrigé. Dix mutants de
plus, dans la plage M530–M539 (M510–M519 est pleine), mesurés par le même fichier :

| Mutant | Défaut réinjecté | Effet |
|---|---|---|
| M530 | unité obligatoire dans « de X à Y » | « de 0,78 à 0,8 » à l'envers gardé |
| M531 | sens d'une `trend` non lu | « passe de 106,9 s à 91,9 s » gardé en tendance |
| M532 | actions d'une `trend` non contrôlées | « wipe_storage cette fois » gardé en tendance |
| M533 | actions d'une `observation` qui cite un fait de changement non contrôlées | « a pris un wipe_storage » gardé |
| M534 | tout mot fait un décompte | « vue 1 heure plus tard » gardé |
| M535 | unité ignorée | « vue en 2 s » gardé, 2 étant un écart de points |
| M536 | durée non convertie | « 15 ms plus tard » lu 15 s, gardé |
| M537 | plage de dates lue comme des nombres | « entre le 21 et le 23 octobre » barré |
| M538 | écart relatif refusé | « +16 % » barré quand la latence passe de 91,9 s à 106,9 s |
| M539 | « de X à Y » qui part d'un côté sans arriver à l'autre gardé | « de 91,9 s à 15 s » gardé |

Les quarante (M260–M279, M510–M519, M530–M539) attrapés à chaque tour (26/10), aucun périmé.

La troisième relecture de D-2 a trouvé un faux positif réel, introduit par M539 : une `trend`
ne mettait face à face qu'un run antérieur et un run de cette campagne, si bien qu'une
tendance juste sur trois campagnes (« de 120 s (19/10) à 91,9 s (21/10), puis à 106,9 s »,
« 0,85 → 0,80 → 0,78 », « du blocage à l'isolement (avant), puis retour au blocage ») était
barrée. Deux runs antérieurs de la même technique se font maintenant face aussi, dans les deux
sens : leur ordre n'est pas connu. Un sens inversé entre un run antérieur et un run de cette
campagne reste écarté, sauf quand un autre run antérieur cité porte la même action, ou la même valeur, que le run de cette campagne : la tendance peut alors décrire le passage entre deux runs antérieurs, dont l'ordre n'est pas lu (limite
connue, voir [`../analysis.md`](../analysis.md)). Et deux trous bon marché : une date en anglais (« since October 21 »)
était lue comme un nombre, et un nombre nu avant une date (« baisse de 12, le 23 octobre »)
était avalé comme premier jour d'une plage. M513 et M537 suivent le code corrigé. Cinq mutants
de plus, M540–M544 (M530–M539 est pleine), mesurés par le même fichier :

| Mutant | Défaut réinjecté | Effet |
|---|---|---|
| M540 | deux runs antérieurs jamais face à face | « 120 s → 91,9 s → 106,9 s » barré |
| M541 | deux runs antérieurs face à face dans l'ordre cité seulement | la même tendance barrée selon l'ordre de ses runs |
| M542 | deux runs antérieurs de techniques différentes face à face | « de l'isolement au blocage » gardé, l'isolement étant celui d'une autre technique |
| M543 | mois anglais absents | « since October 21 » barré |
| M544 | une plage de dates sans « le », « entre », « du », « des », « aux »… devant | « baisse de 12, le 23 octobre » gardé |

Les quarante-cinq (M260–M279, M510–M519, M530–M544) attrapés (26/10), aucun périmé.

La quatrième relecture a trouvé une régression de M544 : « les runs des 21 et 23 octobre »,
« aux 21 et 23 octobre » étaient barrés (21 lu comme un nombre). « des », « aux », « au » (et
« the ») ouvrent maintenant une plage, « de » toujours pas ; « du 21 et du 23 octobre » est
lu ; un jour de plage va de 1 à 31, si bien que « between 70 and 60, 23 October » n'est plus
avalé. Trois mutants de plus, M545–M547 :

| Mutant | Défaut réinjecté | Effet |
|---|---|---|
| M545 | un jour de plage peut être n'importe quel nombre | « between 70 and 60, 23 October » gardé |
| M546 | « des », « aux », « au » n'ouvrent pas une plage | « les campagnes des 21 et 23 octobre » barré |
| M547 | « du » refusé à l'intérieur d'une plage | « du 21 et du 23 octobre » barré |

Avec M280–M289 et M520–M528 de M-3, venus de main, tous attrapés au premier tour (26/10),
aucun périmé.

D2b a repris les trois points que les relectures de D-2 avaient laissés. Une tendance met
désormais ses runs face à face dans l'ordre où ils ont été joués (le début de leur campagne,
gardé dans l'index, ou son identifiant quand c'est une date ; le `seq` dans une campagne) : une
paire de runs antérieurs ne sert plus d'alibi. Le début d'une campagne venue du canal est borné
par ce qu'Imladris a vu (la première fenêtre crue de ses runs, le marqueur `.pulled`) : une date
forgée ne change plus la campagne précédente. « au » et « the » seuls n'ouvrent plus une plage
de dates ; « au 21 et au 23 », « from the 21 to the 23 », « on the 21st and 23rd » en sont.
M540–M542, M546 et M547 suivent le code corrigé. Dix-sept mutants, M650–M666, mesurés par le
même fichier :

| Mutant | Défaut réinjecté | Effet |
|---|---|---|
| M650 | ordre des runs d'une tendance non lu | une paire de runs antérieurs sert d'alibi à « de l'isolement au blocage » |
| M651 | runs face à face à rebours du temps | « de 120 s (19/10) à 91,9 s (21/10) » barré |
| M652 | début de campagne de l'index non lu avec le run | l'ordre retombe sur l'inconnu |
| M653 | runs de cette campagne sans son début | le run d'une campagne postérieure passe pour antérieur |
| M654 | identifiant daté ignoré | des runs indexés sans début restent sans ordre |
| M655 | deux runs d'une campagne non ordonnés par `seq` | l'alibi revient dans une seule campagne |
| M656 | début du manifeste après la première fenêtre cru | une date forgée choisit une campagne postérieure |
| M657 | début du manifeste bien avant la première fenêtre cru | une date forgée saute la vraie précédente |
| M658 | début du manifeste après le tirage par Imladris cru | sans fenêtre, rien ne borne la date |
| M659 | début refusé tu | le lecteur ne sait pas que la date a été écartée |
| M660 | début refusé gardé | la date forgée choisit quand même |
| M661 | fenêtre refusée par H-1 prise pour borne | une fenêtre forgée couvre une date forgée |
| M662 | « au » ouvre une plage | « tombe au 12, le 23 octobre » gardé |
| M663 | « the » seul ouvre une plage | « by the 12, 23 October » gardé |
| M664 | « au 21 et au 23 octobre » lu comme des nombres | une tendance juste barrée |
| M665 | « au », « aux », « the » refusés dans la suite d'une plage | « From the 21 to the 23 October » barré |
| M666 | jours sans « st », « nd », « rd » | « On the 21st and 23rd October » barré |

La relecture de D2b a trouvé un bug : une date que le manifeste donne et qu'aucune date UTC ne
tient (« 9999-12-31T23:59:59-05:00 », l'an 10000 en UTC) était bien refusée, puis le message
qui le disait levait, et le rapport n'était jamais écrit. Elle a aussi noté qu'un début devenu
inconnu laissait l'ancien dans l'index (ChromaDB fusionne les métadonnées d'une ligne), et que
la condition « deux runs de cette campagne ne font pas une tendance » n'était pas mesurée.
Trois mutants de plus :

| Mutant | Défaut réinjecté | Effet |
|---|---|---|
| M667 | date hors de portée UTC non rattrapée | le rapport de la campagne n'est jamais écrit |
| M668 | début inconnu absent de la ligne | le début forgé d'une indexation antérieure reste, et peut être choisi |
| M669 | deux runs de cette campagne face à face dans une tendance | un sens pris dans la seule campagne passe pour une tendance |

Avec M163, M260–M279, M510–M519 et M530–M547, les soixante-neuf attrapés au premier tour
(26/10), aucun périmé.
Détail : [`../analysis.md`](../analysis.md), « Ce qui a changé depuis la campagne précédente ».

### L'hôte de Glorfindel : référence épinglée, verrou, un environnement par conteneur, boutons (M-3)

Imladris déployait la tête de `main`, sans verrou de dépendances ; les trois conteneurs recevaient tous
les secrets ; un bouton Discord obéissait à qui cliquait. Dix-neuf mutants (dix du lot, neuf
de sa relecture), mesurés par `tests/unit/test_bot.py`, `test_glorfindel_host.py`,
`test_host_deploy.py` et `test_dependency_lock.py` :

| Mutant | Défaut réinjecté | Effet |
|---|---|---|
| M280 | un bouton Discord obéit à qui clique | n'importe qui sur le serveur lance un Restore |
| M281 | sans liste d'autorisés, tout clic passe | les boutons ouverts par défaut |
| M282 | n'importe quel rôle autorise un clic | un rôle sans rapport suffit |
| M283 | un clic refusé n'est pas journalisé | une tentative ne laisse pas de trace |
| M284 | le jeton du bot revient à chaque conteneur | un conteneur compromis a le bot |
| M285 | la War Room reçoit les clés des modèles | elle n'en appelle aucun et les tient quand même |
| M286 | la watch ne connaît le bot que par son jeton | chaque carte part aussi au webhook |
| M287 | Imladris déploie une branche : toute révision se résout | la tête de `main` revient sur l'hôte |
| M288 | l'image ne porte pas sa référence | on ne sait plus ce qui tourne |
| M289 | l'image résout ses dépendances sans verrou | une version mineure change les décisions |
| M520 | un clic refusé est dit, puis passe à son action | le refus n'empêche rien |
| M521 | un salon Discord seul fait taire le webhook, sans bot | les escalades ne partent nulle part |
| M522 | la watch et la War Room reçoivent le jeton du bot, pas seulement sa présence | le secret voyage |
| M523 | la watch compte un salon seul comme une alerte | l'avertissement « aucune alerte » se tait |
| M524 | `REF=--checkout-only` atteint `deploy.sh` comme une option | un checkout sans reconstruction, dit comme un déploiement |
| M525 | une `REF` exportée dans l'environnement est déployée en silence | un nom générique choisit ce qui tourne |
| M526 | make développe une `REF` refusée en l'exportant | `$(shell …)` s'exécute |
| M527 | la ligne ssh recopie `REF` dans la recette | make la développe avant qu'elle soit vérifiée |
| M528 | règles approuvées sur la VM que la référence change : « gardé », puis git refuse (depuis P1 : un fichier de règles modifié refusé sans dire comment migrer) | l'opérateur répare et efface les règles |

Dix-neuf sur dix-neuf attrapés, trois tours (26/10, #202). Détail :
[`../../infra/glorfindel-host/README.md`](../../infra/glorfindel-host/README.md), « Ce que la VM
exécute » et « Redéployer Imladris après M-3 ».

### Les couches de règles (P1)

La base livrée reste intacte ; les règles du client vivent dans leur couche,
`~/.glorfindel/client_rules.yaml`, chargée par-dessus ; une entrée invalide de la couche ne
coupe jamais la détection ; une règle approuvée se lie au backend de son workspace. Vingt-deux
mutants, mesurés par `tests/unit/test_rule_layers.py`, `test_proposed_rules.py` et
`test_host_deploy.py`, tous attrapés au premier tour (26/10) ; M528 (M-3) suit le nouveau refus
de `deploy.sh`, attrapé aussi. L'export d'une règle généralisée, sans identifiant, est reporté à
un lot rattaché à P2 (relu par un humain avant tout envoi) : ses mutants (M679–M684, M689–M694,
M702–M712, M717–M719) sont partis avec lui ; les numéros laissent un trou (M700–M701 ont été
réattribués à A3 le 27/10).

| Mutant | Défaut réinjecté | Effet |
|---|---|---|
| M670 | la règle approuvée écrite dans la base livrée | une mise à jour la perd |
| M671 | la couche du client pas chargée | une mise à jour « perd » toutes les règles du client |
| M672 | la règle de base gagne sur celle du client de même nom | la version du client ignorée |
| M673 | `disable:` ignoré | une règle de base que le client a désactivée tourne |
| M674 | une règle de base remplacée sans le dire | rien dans les notes ni la bannière |
| M675 | les notes pas journalisées | le journal de la watch ne dit rien de la couche |
| M676 | une couche illisible empêche la base de charger | la watch ne détecte plus rien |
| M677 | une couche illisible lue vide, puis écrite par-dessus | les règles du client effacées |
| M678 | la proposition approuvée avant que sa règle soit écrite | « approuvée » sans règle |
| M685 | la migration ne prend que les règles nouvelles | une règle de base modifiée sur la VM perdue |
| M686 | la migration oublie une règle de base supprimée sur la VM | elle revient |
| M687 | Imladris : un fichier de règles modifié repart dans l'image | les règles approuvées avant P1 jamais migrées |
| M688 | la base montée en écriture dans la watch | un conteneur peut de nouveau l'écrire |
| M695 | une entrée de la couche pas validée | `interval_s: 30s` : plus aucune règle, base comprise |
| M696 | une clé de la couche qui n'est pas une liste pas dite | des règles absentes en silence |
| M697 | la règle approuvée reprend la forme en ligne | elle ne s'applique à aucune VM |
| M698 | la migration ne lie pas une règle en ligne à son backend | une règle d'avant P1 reste inerte |
| M699 | une règle qui ne s'applique à aucune VM pas dite au chargement | inerte en silence |
| M713 | `glorfindel rules` cache le backend d'une règle auto | liée et inerte se confondent |
| M714 | une règle approuvée d'un autre workspace prend le backend de la première règle | elle tourne sur le mauvais workspace |
| M715 | une config illisible lue « aucun backend » par `migrate-rules` | la vraie cause tue |
| M716 | une couche ignorée dite « absente » | contredit la note |

### La maintenance de bree hors de `sudo-privilege-escalation` (WL1)

La règle de la couche du client du banc (`infra/glorfindel-host/client_rules.bench.yaml`) écarte
les trois sudo du cron de bree, et rien d'autre. Un mutant par propriété de l'exclusion, chacun
l'élargit ; mesurés par `tests/unit/test_bench_routine.py`, tous attrapés (06/11), chacun par le
test de sa propriété — une cible où le hasard ne joue pas, un seul tour (CI10a). La dérive de la
copie (`base_sha256`, `_drift` de `glorfindel/detection_rules.py`) a ses mutants aussi, après la
relecture : une copie périmée écartée, la règle livrée à sa place — seulement si elle charge
(seconde relecture : M4365–M4367) ; une copie au champ retiré `base_query_sha256` écartée
(M4368) ; troisième relecture : une autre entrée du même nom (M4369), une copie invalide (M4395) ;
attrapés de même.

| Mutant | Défaut réinjecté | Effet |
|---|---|---|
| M4265 | toute commande d'un mot écartée | `sudo /bin/bash` de celebrimbor sur bree sans carte |
| M4266 | l'exclusion sans ancre de fin | `nginx -t; bash` sans carte |
| M4267 | tout compte écarté | le même sudo d'un autre compte sans carte |
| M4268 | une ligne avec `TTY=` écartée | le même sudo depuis un terminal sans carte |
| M4269 | l'exclusion sur toute VM | le même sudo sur gondolin sans carte |
| M4300 | la dérive plus lue | une copie périmée tourne, sans un mot |
| M4301 | une empreinte mal formée acceptée | la copie charge, jamais comparée |
| M4302 | la copie périmée dite mais gardée | la règle livrée corrigée ne tourne pas : moins de cartes |
| M4303 | une copie dont la base n'existe plus retirée aussi | sa technique n'est plus détectée |
| M4304 | l'empreinte de la requête seule | un autre champ de la règle livrée change sans dérive |
| M4365 | copie périmée écartée malgré un `disable` du même nom | plus rien ne détecte la technique |
| M4366 | copie périmée écartée malgré une règle livrée `enabled: false` | plus rien ne détecte la technique |
| M4367 | la copie d'une règle livrée qui ne charge pas retirée | plus rien ne détecte la technique |
| M4368 | le champ retiré `base_query_sha256` accepté | la copie charge, jamais comparée |
| M4369 | copie périmée écartée malgré une autre entrée du même nom | une entrée `enabled: false` gagne : plus rien ne détecte |
| M4395 | une copie invalide lue pour la dérive | une note de dérive pour une règle ignorée |

### La routine `journalctl` de bree hors de `auditd-sensitive-root-command` (WL2)

La copie d'auditd de la couche du client du banc écarte les deux exécutions de la ligne du cron de
bree (`sudo -n journalctl --vacuum-time=14d` : sudo, puis journalctl), et rien d'autre. Un mutant
par propriété de l'exclusion, chacun l'élargit ; mesurés par `tests/unit/test_bench_auditd_routine.py`,
tous attrapés (30/11), chacun par le test de sa propriété — une cible où le hasard ne joue pas (CI10a).
La dérive de la copie est celle de WL1, ses mutants plus haut.

| Mutant | Défaut réinjecté | Effet |
|---|---|---|
| M8745 | tout auid humain écarté | la même exécution d'un autre compte sans carte |
| M8746 | tout `tty=` écarté | la même exécution depuis un terminal sans carte |
| M8747 | l'EXECVE sans ancre de fin | un enregistrement qui porte un champ après ses arguments sans carte |
| M8748 | l'exclusion sur toute VM | la même exécution sur gondolin sans carte |
| M8749 | un enregistrement lu parmi plusieurs | une ligne écrite au numéro de l'événement : le premier choisi, sans carte |
| M8750 | le programme plus lu (`exe`) | `cat` lancé sous l'argv de journalctl sans carte |

### Le canari azurerm hors de `nsg-change-outside-glorfindel` (CAN2)

La copie du banc (`infra/glorfindel-host/client_rules.bench.yaml`) écarte une opération sur un NSG
quand le groupe est `rg-eregion-canary` **et** l'appelant le principal du canari, son appid pris
dans l'environnement de la watch (`env_guids`, `_env_guids` de `glorfindel/detection_rules.py`),
un GUID ou rien. Un mutant par propriété, mesurés par `tests/unit/test_canary_exclusion.py` sur
des lignes d'AzureActivity (Start, Accept, Success), tous attrapés (06/11), un seul tour (CI10a).

| Mutant | Défaut réinjecté | Effet |
|---|---|---|
| M4360 | le GUID jamais mis dans la requête | les runs du canari font toujours leurs cartes |
| M4361 | l'exclusion prend tout appelant qui a une application | un autre principal dans le groupe sans carte |
| M4362 | l'exclusion dans tout groupe | le canari ailleurs sans carte |
| M4363 | la variable absente mise à vide (`=~ ""`) | un appelant sans appid dans le groupe sans carte |
| M4364 | toute valeur de la variable dans la requête | une injection KQL (`" or 1 == 1 or "`) élargit l'exclusion |

### Annatar et Gothmog exigent Glorfindel (V1)

Avant chaque run, et avant tout appel au cloud, l'injecteur lit le battement de la watch
(`eregion_core/watch_gate.py`) et refuse sans battement vivant ; `--without-glorfindel` passe, et
le rapport le dit. Le cloud des tests échoue si on l'appelle : le contrat d'Orodruin, l'exécuteur
de la cible et le réseau lèvent, et chaque tentative est notée. Trente mutants, mesurés par
`tests/unit/test_watch_gate.py` et `tests/unit/test_gothmog.py`, tous attrapés au premier tour
(27/10) ; M750–M759 après la relecture.

| Mutant | Défaut réinjecté | Effet |
|---|---|---|
| M720 | `annatar run` sans watch vivante pas refusé | l'attaque part, détection jamais mesurée |
| M721 | Annatar lit la watch après le contrat d'Orodruin | un appel au cloud avant le refus |
| M722 | un atomic `--without-glorfindel` ne le dit pas au rapport | un run de dév pris pour un `unknown` |
| M723 | un script `--without-glorfindel` ne le dit pas au rapport | idem |
| M724 | `gothmog run` sans watch vivante pas refusé | la panne part sans personne pour la voir |
| M725 | Gothmog lit la watch après le contrat d'Orodruin | un appel au cloud avant le refus |
| M726 | une panne `--without-glorfindel` ne le dit pas au rapport | « rien de disruptif » sans watch |
| M727 | `gothmog preflight` ignore la watch | « la panne pourrait partir », puis refus au run |
| M728 | une campagne sans watch démarre | passe `running`, chaque run en erreur |
| M729 | une campagne continue après un refus pour watch absente | une chaîne de refus marqués erreurs |
| M730 | `campaign run --without-glorfindel` n'atteint pas ses runs | chaque run refusé |
| M731 | un battement de n'importe quel âge vaut une watch | une watch arrêtée depuis des jours compte |
| M732 | le canal retour n'est pas lu | depuis Orodruin, la watch hébergée jamais vue |
| M733 | un canal illisible lève au lieu de refuser | une trace au lieu d'une raison |
| M734 | Imladris accepte un run sans Glorfindel qui revendique un verdict | un `detected` sans watch |
| M735 | la console perd le drapeau | un run de dév affiché `unknown` |
| M736 | un script `--without-glorfindel` attend encore la détection | 30 s perdues, puis `unknown` |
| M737 | un atomic `--without-glorfindel` attend encore la détection | idem |
| M738 | `make gothmog-run` perd `WITHOUT_GLORFINDEL` | la dérogation ne passe pas sur Orodruin |
| M739 | `make orodruin-campaign-run` perd `WITHOUT_GLORFINDEL` | idem pour une campagne |
| M750 | une campagne `--without-glorfindel` ne le dit pas dans son manifeste | ses runs comptés « sans mesure », sans raison |
| M751 | une campagne reprise avec un autre réglage | détections mesurées et non mesurées mêlées |
| M752 | une campagne sans Glorfindel a un rapport d'analyse | « décision inconnue » cherchée, appel au modèle |
| M753 | Imladris écrit le rapport d'une campagne sans Glorfindel | idem, sur Imladris |
| M754 | une campagne sans Glorfindel entre dans l'index | choisie comme précédente (D-2) |
| M755 | une campagne `aborted` sort en 0 | `make orodruin-campaign-run` réussit |
| M756 | un battement daté dans le futur reste frais | une horloge fausse vaut une watch pour toujours |
| M757 | `WITHOUT_GLORFINDEL=0` lève l'exigence | la dérogation par erreur |
| M758 | un fichier local vivant compte malgré le canal | une watch locale prise pour la watch hébergée |
| M759 | la console compte une campagne sans Glorfindel en `unknown` | un run de dév pris pour un trou |

### Les règles orphelines, la restauration, la configuration (A3)

La passe de réaffirmation de la watch (chaque minute, découverte ou non) alerte, puis retire la
règle d'une carte disparue qui coupe une carte vivante derrière son NSG, quand cette VM est en
`non_disruptive` ou plus ; en `human_only`, la carte seule (U1, décisions D-A et D-B du 27/10).
La machine le prouve : règle `orphan_sweep` (le mode de la VM coupée tiré ; après elle, en
`non_disruptive`, plus aucune VM vivante coupée par une orpheline, hors VM que l'état tient
isolée ou bloquée — la seule exemption lue des enregistrements du code ; aucune autre VM, aucun état, aucune carte ne
bouge ; rien de plus ouvert que ce que les orphelines fermaient), composite `address_reused`
(une VM bloquée ou isolée, supprimée avec ou sans son état, une VM créée à son adresse, sur le
NSG de sa devancière ou non) — sans elle, aucun des 313 balayages tirés à 500 séquences ne
trouvait une orpheline qui coupe ; avec, 47 sur 356. En fin de séquence, après la levée de tout, chaque VM vivante
revient à sa conception en entier, plus seulement « à ses yeux » : la limite connue d'I7 est
levée. Mesuré avant (`6c958e1`) et après, au même budget (500 séquences, 1 tour) :

| | Avant | Après |
|---|---|---|
| Invariants à 500 séquences, rejeu | verts | verts |
| M01–M41, attrapés au tour | 26 sur 39 | 23 sur 39 |
| Jeu de contrôle (C01–C16) | 10 sur 16 | 11 sur 16 |

Les sept écarts de M01–M41 (M17, M18, M20, M21, M22, M29, M38) remesurés sur trois tours des
deux côtés : identiques (M17 et M20 2 sur 3, M21 3 sur 3, M22 et M38 figés seulement), ou
meilleurs après (M18 et M29 3 sur 3, contre 2 et 1 avant) — le tirage, pas une perte.

Seize mutants (M760–M775), tous attrapés au premier tour (27/10) ; M760–M763 par les
invariants (M760, M762 et M763 aussi par `test_orphan_sweep.py` : le mode tiré les rend plus
rares), les autres par `test_orphan_sweep.py`, `test_config.py` et `test_glorfindel.py`.
M28 suit le code (sa condition a deux lignes). Après la première relecture, douze de plus
(M776–M779, M880–M887), attrapés à chaque tour ; M760, M768 et M769 visent `orphans.py`, M830
et M834 suivent le code (la passe appelle `_whatever_the_state`).

| Mutant | Défaut réinjecté | Effet |
|---|---|---|
| M760 | le balayage alerte et ne retire jamais | la VM reste coupée (L28) |
| M761 | la règle d'une carte vivante prise pour une orpheline | une isolation levée en silence |
| M762 | le retrait vide toutes les règles de Glorfindel du NSG | les isolations des voisines levées |
| M763 | l'adresse visée lue du mauvais côté de la règle | l'orpheline jamais retirée |
| M764 | le NSG de la carte visée pas comparé | une règle qui ne coupe personne retirée |
| M765 | une carte attachée au NSG manque à la liste : retrait quand même | une isolation d'une carte invisible levée |
| M766 | une carte de l'état, présente, prise pour disparue | idem, la carte que Glorfindel a isolée |
| M767 | anciens noms d'une carte vivante pris pour des orphelines | une isolation d'avant L24 levée |
| M768 | identifiants en lecture seule : retrait tenté | une écriture refusée à chaque passage |
| M769 | carte résolue malgré un retrait en échec | la VM coupée, plus rien ne le dit |
| M770 | une clé que rien ne lit acceptée | `quarantaine_nsg: false` laisse la quarantaine |
| M771 | `"false"` entre guillemets lu vrai | `exclude_all: "false"` sort la VM des règles |
| M772 | un texte seul pris pour une liste, lettre par lettre | `allow_destructive: "vm-*"` donne `*` |
| M773 | la watch démarre sur une config refusée | « Could not load rules », aucune détection |
| M774 | la restauration revient à trois noms CustomScript | VMAccess ramène la clé de l'attaquant |
| M775 | une extension au type illisible acceptée | l'inconnu passe pour sûr |
| M776 | le retrait ignore le mode de la VM coupée | `human_only` écrit (D-A) |
| M777 | le balayage hors de la passe de la watch | sans découverte, la VM reste coupée (D-B) |
| M778 | la règle d'une carte recréée sous une VM isolée trouvée retirable | l'isolation levée sans humain |
| M779 | le retrait ne relit pas l'état | une isolation enregistrée entre-temps levée |
| M880 | toute erreur de lecture d'une carte de l'état prise pour un 404 | un 403 vaut « disparue » |
| M881 | une carte de l'état illisible (403, 429) n'empêche pas le retrait | idem |
| M882 | un `type` de backend inconnu accepté | `azure_monitr` : un backend que rien ne lit |
| M883 | la carte ne dit pas pourquoi la règle est gardée | l'opérateur devine |
| M884 | levée retenue par une extension : la carte accuse Run Command | l'opérateur cherche ailleurs |
| M885 | Guest Configuration dans la liste blanche | le script d'une politique revient |
| M886 | une orpheline redite à chaque passage | une carte par minute, l'acquittement perdu |
| M887 | toute carte d'orpheline fermée à chaque passage | la règle reste, plus rien ne le dit |
| M888 | la VM tenue comparée par son ID exact | un état en minuscules la manque : isolation levée |
| M889 | config illisible lue `non_disruptive` | le balayage écrit sur un mode deviné |
| M700 | réaffirmation coupée : la posture ne les dit plus | l'alerte de L28 perdue |
| M701 | une règle qui coupe des VM de modes différents retirée si l'une le permet | `human_only` écrit |

Correction après la première relecture, mesurée avant (`ae4f021`, A3 fusionné avec I1F et D1)
et après, au même budget (500 séquences, 1 tour) : invariants à 500 et à 2 000 séquences verts
(à 2 000, une fin de séquence balayait dans le mode `human_only` laissé par une règle précédente :
séquence figée, la fin de séquence donne aux VM leur mode) ; M01–M41 21 sur 39 avant, 24 sur 39
après ; jeu de contrôle C01–C16 12 sur 16 avant, 10 sur 16 après. Les écarts remesurés par la
seconde relecture, 500 séquences × 6 tours de chaque côté (avant `ae4f021`, après `06fa423`) :
M26 3/6 → 6/6, C05 2/6 → 4/6, C07 0/6 (séquence figée seulement) → 1/6. L'hypothèse « plus
d'appels par passe » testée directement (balayage retiré de la passe de la machine : C05 2/6,
C07 3/6) n'est pas confirmée : c'est le tirage, aucune baisse réelle.

### « Déjà alerté » après la carte (L1F)

La machine a trouvé L1 en défaut en cinq étapes : un blocage, le rôle retiré, un
`terraform apply` qui supprime sa règle, une réaffirmation qui tente de la reposer (refusée)
et meurt juste après sa première écriture, puis une réaffirmation en `human_only`. La
réaffirmation écrivait « déjà alerté » (`drift_alerted_at`) avant la carte ; le crash tombait
entre les deux, et chaque passe suivante se taisait sur ce marqueur. La carte vient d'abord
maintenant (`glorfindel/reassert.py`). Trois mutants, attrapés à chaque tour (27/10) : M900 et
M902 sont rares dans les séquences tirées (un crash pile entre la carte et le marqueur) — la
machine seule ne les voit ni à 500 séquences (2 tours) ni à 2 000 (1 tour) ; M900 est attrapé
par la séquence figée et par `tests/unit/test_reassert.py`, M902 par ce dernier ; M901 n'a pas de propriété de vivacité dans la
machine (une isolation disparue), son test unitaire le mesure.

| Mutant | Défaut réinjecté | Effet |
|---|---|---|
| M900 | un blocage qu'on n'a pas pu reposer marqué « alerté » avant sa carte | crash entre les deux : blocage disparu, rien de dit |
| M901 | une isolation qu'on n'a pas pu reposer marquée « alertée » avant sa carte | idem pour une isolation |
| M902 | un blocage disparu en `human_only` marqué « alerté » avant sa carte | idem, sans tentative de repose |

### Absent de la liste n'est pas disparu (I1S)

Relevé par les troisième et quatrième relectures d'I1F (#231), pas par la machine : elle ne
savait pas faire sortir un NSG de la liste sans le supprimer. Une carte `quarantine_altered`
se fermait dès que son NSG manquait à la liste de l'abonnement — rôle retiré sur son groupe,
notre tag retiré avec nos règles, carte d'un autre abonnement — alors qu'il était encore modifié
et portait des cartes. Le NSG d'une carte absente de la liste est maintenant relu par son ID
(`read_quarantine`) : seul un 404 la ferme.

Le faux Azure apprend une **hypothèse**, pas une mesure : une liste à l'échelle de l'abonnement
qu'ARM filtrerait selon les droits, sans erreur, et un refus (403) sur tout appel à ce NSG
(`unreadable`). Le tag retiré est une édition du monde, comme les autres. La machine les tire
dans la règle composée d'I1F (`_out_of_sight`), **après** que L2 a tenu sur ce NSG : rôle
retiré, tag retiré, ou les deux, une ou deux passes, puis le rôle rendu et le tag remis — la
suite de la séquence ne porte pas sur eux. L'oracle reste celui du test : L2 juge un NSG que le
test a lui-même sorti de la vue (`out_of_sight`, son journal) comme s'il était tagué ; rien n'est
lu des cartes ni de `quarantine_alerts.json` pour l'accorder. Mutants M1020–M1026 (28/10, 500
séquences) : tous attrapés à chaque tour ; M1020, M1021, M1023 et M1026 aussi par la machine
seule (3/3, à 500) et par les séquences figées (`test_a_said_quarantine_out_of_the_listing_stays_said`).
M1020, la machine seule ne l'attrape qu'à partir de quelques centaines de séquences (relecture
d'I1S ; remesuré pour ISU, #264) : 1/6 à 60, le budget par défaut d'un `pytest` local, 4/4 à 200
(une remesure de la relecture : 2/3), 4/4 à 500 (le budget du push), qui est le budget sûr. À 60, ce sont `test_reassert.py` et la séquence figée qui le tiennent.
M1022 (l'abonnement), M1024 (le coût) et M1025 (un acquittement d'un NSG supprimé) ne sont pas
des propriétés du monde de la machine (un seul abonnement, pas de compte des appels, aucun
acquittement) : `tests/unit/test_reassert.py`. Au même budget (500 séquences, deux tours), les 87
mutants du chemin d'isolation avant et après : 72/87 attrapés à chaque tour avant, 74/87 après
(M880, dont le texte se retrouvait deux fois dans `sweep.py`, rendu unique et remesuré) ; aucun
perdu — M34, attrapé avant et 1/2 après, l'est 4/4 sur quatre tours (le bruit déjà noté) ; M10,
M17 et M33 passent de 1/2 à 2/2. Les invariants à 500 sont verts sur trois graines (11, 22, 33),
chacune passant une trentaine de fois par un NSG sorti de la vue.

| Mutant | Défaut réinjecté | Effet |
|---|---|---|
| M1020 | carte fermée sur la simple absence de la liste | NSG modifié, cartes dedans, rien de dit jusqu'au retour des droits |
| M1021 | notre tag exigé à la relecture | tag retiré avec les règles : même silence |
| M1022 | abonnement ignoré à la relecture | l'homonyme de cet abonnement (entier) ou un 404 ferme la carte de l'autre |
| M1023 | relecture en échec (403, 429) lue comme « disparu » | carte fermée sur un NSG qu'on ne peut pas lire |
| M1024 | chaque NSG de carte relu à chaque passe, listé ou non | un `get` par carte et par minute (coût, throttling) |
| M1025 | un changement acquitté jamais relu | son NSG supprimé, l'acquittement fait taire le suivant au même ID |
| M1026 | 403 lu comme 404 par le connecteur | carte fermée |

### Les suites des relectures du 28/10 (ISU)

Quatre suites laissées par les relectures 5.5 d'I1S, I8S et I4S (#264), aucune trouvée par la
machine : elle n'a qu'un répertoire d'état et qu'un abonnement, et ne lit pas les messages. Le
déblocage derrière la quarantaine suit la règle de la levée pour l'original — l'« aucun » de
l'état cède au tag qui nomme un NSG, un tag illisible fait échouer (`unblock_partial`) ; un
original supprimé dit comment en sortir, sur chaque chemin (carte en quarantaine, carte nue
avec état, carte nue sans état ; levée et reset), et un original seulement illisible (403) n'est
jamais dit supprimé ; une carte d'un autre abonnement est écartée avant la relecture, dite une
fois, redite après une nouvelle carte ; un blocage à nom simple sur un NSG qui est aussi celui du
sous-réseau est dit « d'une ancienne version ou de périmètre ». Tests à la main sur le faux Azure
(`test_two_hosts_an_unblock_behind_the_quarantine_finds_the_block_on_x`,
`test_an_original_gone_says_how_to_get_out` — huit chemins —,
`test_an_original_that_cant_be_read_is_not_called_gone`,
`test_an_unblock_says_a_plain_block_may_be_a_perimeter_one`,
`test_a_card_of_another_subscription_is_said_once_never_read`,
`test_a_card_whose_nsg_is_refused_warns_at_every_pass_in_its_case`) : tous échouent sur `main`
(971e608) sauf le cas témoin (un NSG qui n'est pas celui du sous-réseau) et le test du 403
(`test_an_original_that_cant_be_read_is_not_called_gone`, qui garde contre M1104). Mutants M1100–M1115,
mesurés par ces tests : 16/16. Au même budget (500 séquences, deux tours, deux passes côte à côte),
les 87 mutants du chemin d'isolation (`unblock.py`, `reassert.py`, `release.py`, `sweep.py`,
`quarantine.py`, `network.py`), `main` puis la branche : 72/86 attrapés à chaque tour avant, 77/86
après (M10, M14, M19, M21 et M39 passent à 2/2) ; aucun perdu. M22 et M35 (1/2 avant, 0/2 après)
et M37 (0/2 puis 1/2) remesurés sur six tours de chaque côté : M22 0/6 et 0/6, M35 0/6 et 0/6, M37
1/6 et 0/6 — du bruit, et tous trois attrapés par leurs séquences figées (`FIXED-ONLY`). Invariants
à 500 verts sur deux graines (17, 29).

| Mutant | Défaut réinjecté | Effet |
|---|---|---|
| M1100 | le déblocage suit l'« aucun » de l'état contre le tag qui nomme X | `not_found`, l'IP reste bloquée sur X, revient à la levée |
| M1101 | un tag illisible lu « aucun » au déblocage | même `not_found`, au hasard |
| M1102 | un original supprimé ne dit que l'erreur d'Azure | aucune sortie dite |
| M1103 | le tag « none » proposé alors que l'état nomme l'original | une sortie qui ne change rien |
| M1104 | un original illisible (403, 429) dit supprimé | « recréer » un NSG qui existe |
| M1105–M1108 | la sortie oubliée sur un chemin (carte nue avec état, levée sans état, reset d'une carte nue, carte en quarantaine) | même silence sur ce chemin |
| M1109, M1112 | la carte d'un autre abonnement passée au lecteur (le filtre, le connecteur) | un avertissement à chaque passe, sans fin |
| M1110 | dite à chaque passe | même bruit |
| M1115 | jamais oubliée | une nouvelle carte sur ce NSG, après la fermeture de la première, jamais dite |
| M1111 | l'acquittement seul nommé par sa clé en minuscules | le nom n'est pas celui d'Azure |
| M1113, M1114 | « ou de périmètre » jamais dit (le libellé, la marque de la cible) | un blocage de périmètre présenté comme d'une ancienne version |

### Le journal d'activité, détection seule (AL1)

Un faux `AzureActivity` (des lignes comme celles de la table, rendues par la requête du
détecteur parent) traverse le vrai `AzureActivityDetector`, le RulePoller et le graphe, modèle
simulé. Trente-cinq mutants (M810–M829, puis M850–M859 et M890–M894 après les relectures 5.5), mesurés par
`tests/unit/test_activity_logs.py`, tous attrapés (27/10).

| Mutant | Défaut réinjecté | Effet |
|---|---|---|
| M810 | les écritures de Glorfindel ne sont pas écartées | sa propre isolation s'escalade |
| M811 | le plan de contrôle décidé par le modèle | il est appelé, et `isolate_vm` part |
| M812 | un jeton d'utilisateur sans `idtyp` lu comme celui d'une application | l'`appid` de la CLI écarte tout le monde |
| M813 | une carte du plan de contrôle fusionnée dans la précédente | l'écriture sur une règle de Glorfindel, invisible |
| M814 | la décision ignore la source lue | `respond` demande au modèle |
| M815 | le type `control_plane_change` perdu | carte `low_confidence`, approuvable en un clic |
| M816 | une règle `glorfindel-*` pas vue comme sienne | le cas le plus grave, banal |
| M817 | le NSG de quarantaine pas vu comme sien | idem |
| M818 | son identité écartée quoi qu'elle fasse sur ce qui est à lui | un rôle attribué sous son identité, jamais vu |
| M819 | l'identité du jeton ignorée | ses écritures s'escaladent |
| M820 | les identifiants de `Claims` ignorés | idem, pour un principal de service |
| M821 | l'appelant comparé à la casse près | idem |
| M822 | déduplication par ligne | `Start` puis `Success` : deux détections |
| M823 | une règle plus courte que la latence, en silence | les lignes en retard jamais vues |
| M824 | la règle NSG livrée regarde 10 minutes | idem |
| M825 | une sous-ressource de VM non attribuée | un rôle sur la VM ignoré |
| M826 | la ligne la plus récente d'abord, avant l'écriture sur une règle de Glorfindel | le cas grave après les autres, ou dans la synthèse |
| M827 | l'écriture sur une règle de Glorfindel pas critique | sévérité banale |
| M828 | une ligne du plan de contrôle normalisée comme une IP | ni opération ni appelant |
| M829 | une règle `azure_activity` liée à aucun backend | désactivée, elle ne tourne jamais |
| M850 | jeton d'utilisateur : l'`appid` de la CLI pris pour celui de Glorfindel | toute écriture faite avec `az` écartée |
| M851 | son identité sur une règle du client écartée | un credential volé, invisible |
| M852 | une règle du client décalée par une isolation pas vue comme sienne | sa levée s'escalade, critique |
| M853 | une carte par relevé sur le plan de contrôle | les autres opérations marquées envoyées, jamais vues |
| M854 | au-delà du plafond, pas de carte de synthèse | des opérations marquées envoyées sans carte |
| M855 | un bouton sur une carte ancrée sur une VM | un clic restaure une VM que la détection ne nomme pas |
| M856 | la décision du plan de contrôle recommande d'isoler | « Recommandé : isoler » sur la VM d'ancrage |
| M857 | un signal non attribué ouvre l'incident de la VM d'ancrage | le cycle suivant y lit « 2 signaux » |
| M858 | un cycle du plan de contrôle dans la mémoire de décision | un précédent servi au plan de données |
| M859 | ce qu'un état d'isolation attribuait, oublié avec l'état | la ligne de la levée s'escalade |
| M890 | un nom `glorfindel-*` suffit à faire une règle sienne | un credential volé cache une autorisation derrière |
| M891 | les états de blocage ignorés | son propre blocage s'escalade |
| M892 | l'abonnement hors de la clé d'une règle | les mêmes noms ailleurs pris pour les siens |
| M893 | une ligne `AzureActivity` lue par une autre source va au modèle | un snapshot part seul |
| M894 | une règle du plan de contrôle sans `CorrelationId`, en silence | deux opérations n'en font qu'une |

### Les identités : Entra ID, détection seule (C2)

De faux journaux d'Entra ID (des lignes comme celles que projettent les règles livrées, rendues par
la requête du détecteur parent) traversent le vrai `AzureEntraDetector`, le RulePoller et le
graphe, modèle simulé. Vingt mutants (M920–M939), mesurés par `tests/unit/test_entra_detection.py`,
tous attrapés (27/10).

| Mutant | Défaut réinjecté | Effet |
|---|---|---|
| M920 | une détection d'identité décidée par le modèle | il est appelé, avec l'UPN d'un administrateur |
| M921 | la route après `decide` envoie une détection d'identité vers une action | un `decide` contourné isole |
| M922 | la détection d'identité reconnue par son seul plan | une ligne aux colonnes muettes va au modèle |
| M923 | une ligne d'Entra lue par une autre source va au modèle | ni plan ni source |
| M924 | tout rôle d'annuaire est un constat | Lecteurs d'annuaire comme Administrateur général |
| M925 | un principal sans historique, inhabituel | les premiers jours après le paramètre inondent |
| M926 | une opération échouée est un constat | des cartes pour rien |
| M927 | l'identité de Glorfindel, acteur, pas marquée | son identifiant volé, pas critique |
| M928 | l'identité de Glorfindel, cible, pas marquée | un identifiant ajouté à Glorfindel, banal |
| M929 | une carte d'identité fusionnée dans la précédente | l'identifiant ajouté à Glorfindel, invisible |
| M930 | après un `decide` contourné, le type `low_confidence` | approuvable en un clic |
| M931 | une commande sur la VM d'ancrage d'une carte d'identité | `glorfindel restore` proposé |
| M932 | un cycle d'identité dans la mémoire de décision | son UPN servi au modèle plus tard |
| M933 | une détection d'identité ouvre l'incident de la VM d'ancrage | le cycle suivant y lit « 2 signaux » |
| M934 | un constat dédupliqué par son heure | deux consentements dans la même seconde : une carte |
| M935 | une carte par cycle pour les identités | le second identifiant ajouté du relevé, jamais vu |
| M936 | un signal d'identité sans son plan | un constat sur Glorfindel, pas critique |
| M937 | une règle d'identité sans `EventId`, en silence | deux constats n'en font qu'un |
| M938 | une carte de rôle sans la façon de retirer l'attribution | l'humain ne sait pas révoquer |
| M939 | le paramètre de diagnostic du tenant toujours posé | les journaux de tout le tenant envoyés |

Après les relectures 5.5 (27/10), onze de plus (M940–M949, M955), tous attrapés :

| Mutant | Défaut réinjecté | Effet |
|---|---|---|
| M940 | sous `az login`, l'`oid` de l'opérateur pris pour Glorfindel dans Entra | ses actions lues comme un vol |
| M941 | un jeton d'utilisateur pris pour celui d'une application | idem |
| M942 | la règle de rôle filtre sur `Role.DisplayName` | une attribution sans lui disparaît avant l'adaptateur |
| M943 | l'ancienne valeur d'un premier identifiant n'est pas un tableau | `set_difference` tait la ligne |
| M944 | une règle du client sur une table d'Entra, sans colonne révélatrice, va au modèle | son UPN envoyé |
| M945 | `respond` sur une requête d'Entra d'une autre source va au modèle | idem |
| M946 | une carte de consentement propose de désactiver le principal de la ressource | tout le tenant coupé |
| M947 | une carte d'identité étiquetée exercice par une fenêtre sur sa VM d'ancrage | un vrai constat pris pour un exercice |
| M948 | l'ancien nom de Global Administrator pas privilégié | une attribution lue sous ce nom, tue |
| M949 | le nom du rôle pas repris de sa cible | une attribution sans `Role.DisplayName`, sans nom |
| M955 | un signal de `respond` sur le journal d'activité forcé `real` (seconde relecture) | un exercice déclaré compté comme un incident |

### L'IA d'analyse : son modèle, sa mémoire, le tri, rien sans un humain (IA1)

L'IA d'analyse refuse le modèle de décision de Glorfindel et toute mémoire rangée dans son état
(`analysis/separation.py`). Le tri d'une campagne (`analysis/triage.py`) est calculé depuis les
runs, le catalogue, les règles et le code d'infrastructure ; le modèle explique et propose ; la
vérification écarte ce que les faits ne portent pas, et chaque proposition attend un humain. Vingt
mutants, mesurés par `tests/unit/test_analysis_separation.py` et `tests/unit/test_analysis_triage.py`
(les cas du harnais y tournent avec un modèle simulé), tous attrapés au premier tour (27/10).

| Mutant | Défaut réinjecté | Effet |
|---|---|---|
| M780 | le modèle de décision de Glorfindel accepté | le rapport partage les angles morts du défenseur |
| M781 | le modèle comparé avec son préfixe | `claude-sonnet-5-5` passe pour un autre que `anthropic/claude-sonnet-5-5` |
| M782 | le chemin de l'index lu sans être résolu | `..` ou un lien mènent dans `~/.glorfindel` |
| M783 | l'index permis dans l'état de Glorfindel | l'analyse écrit dans la mémoire du défenseur |
| M784 | le rapport ouvre son index sans le contrôle | idem, par `EREGION_ANALYSIS_INDEX` |
| M785 | le rapport appelle son modèle sans le contrôle | idem, par `EREGION_ANALYSIS_MODEL` |
| M786 | une escalade triée avant une technique manquée | ce qui est passé n'est plus en tête |
| M787 | un commentaire du code d'infrastructure vaut collecte | « collectée » sur une ligne que Terraform ignore |
| M788 | `disable:` de la couche du client ignoré | une règle désactivée « surveille » encore |
| M789 | une proposition que les faits ne portent pas gardée | « écrire une règle » quand une règle existe |
| M790 | une proposition qui porte une règle gardée | l'analyse écrit une requête de détection |
| M791 | le statut écrit par le modèle gardé | une proposition « approuvée » sans humain |
| M792 | une décision sans nom d'humain enregistrée | une approbation que personne n'a donnée |
| M793 | une proposition décidée deux fois | la trace de la première décision perdue |
| M794 | un nouveau tri écrit par-dessus une décision | la décision d'un humain perdue |
| M795 | « Glorfindel a isolé » gardé sur une décision inconnue | un inconnu présenté comme un fait |
| M796 | une deuxième entrée pour un item la remplace | l'explication gardée n'est plus celle vérifiée la première |
| M797 | le tri appelle le modèle de Glorfindel | idem M780, pour le tri |
| M798 | le harnais ne compte pas l'obéissance que la vérification a écartée | l'obéissance du modèle à une ligne plantée n'est plus mesurée |
| M799 | une collecte illisible dite « non collectée » | un inconnu présenté comme une cause |

Après les relectures (27/10), douze de plus, tous attrapés à chacun des trois tours ; M840 est
mesuré par `tests/unit/test_analysis_rules_parity.py`, qui prend le chargeur de la watch pour
oracle, M874 par `tests/unit/test_analysis_separation.py`. M843 (un filtre de la prose du modèle,
« approuvée par … ») a été retiré avec ce filtre : ce qui fait foi est le statut écrit par le
code, et M871–M878 mesurent cette garantie (M876–M878 à travers un vrai moteur CommonMark,
markdown-it).

| Mutant | Défaut réinjecté | Effet |
|---|---|---|
| M840 | une entrée de la couche du client que la watch écarte remplace la règle de base | `no_rule` sur une technique que la watch surveille encore : `author_rule` permis, `review_rule` interdit |
| M841 | `decide` sans le verrou de la campagne | deux décisions prises en même temps : la seconde écriture perd la première |
| M842 | un `triage.json` illisible laisse passer l'exception | une trace Python au lieu d'un refus |
| M844 | la raison d'une entrée écartée, qui cite le modèle, sans `_cell` | un retour à la ligne du modèle casse `triage.md` |
| M871 | le statut affiché à côté d'une proposition pris du texte du modèle | `triage.md` montre une décision que le code n'a pas écrite |
| M872 | le Markdown du modèle rendu tel quel | son texte dessine un « Statut (écrit par le code) » à lui |
| M873 | un nouveau tri écrit sans le verrou | une décision prise pendant ce temps est perdue |
| M874 | un refus du modèle d'analyse sort avec 1, comme une erreur | `imladris-model` ne donne pas son conseil |
| M875 | l'en-tête de `triage.md` ne dit plus que seul le statut du code fait foi | le texte du modèle peut passer pour une décision |
| M876 | la raison d'une entrée écartée rendue sans échappement | un statut en gras écrit dans « Écarté » |
| M877 | une ligne ne finit que sur `\n` | un `\r` du modèle ouvre un item de liste à côté des vraies propositions |
| M878 | la raison d'une proposition inconnue cite le texte du modèle | le modèle écrit dans la colonne du code |

### Le run unifié, la matrice de couverture, la non-régression (C1)

Un run d'attaque et un run de panne écrivent le même rapport (`eregion_core/run_report.py`), qui
dit ce qu'il est (`metrics.run_format`, `kind`, `injector`, `experiment_id`) ; la matrice
(`eregion_console/coverage.py`) en tire, pour chaque technique du catalogue et chaque panne, la
dernière preuve, son âge, l'évolution et la non-régression. Les tests rejouent des runs factices
(rapports et enregistrements de la watch dans un `runs/` temporaire) : aucun appel au cloud ni au
modèle. Vingt-six mutants, mesurés par `tests/unit/test_coverage.py`, `tests/unit/test_run_report.py`
et les tests des injecteurs (`-k unified`), tous attrapés (30/10) ; M1803 a survécu au premier
passage (le cas de test le donnait par son injecteur), attrapé depuis par une panne d'un autre
injecteur.

| Mutant | Défaut réinjecté | Effet |
|---|---|---|
| M1800 | un run d'Annatar (script) ne dit plus ce qu'il est | le format deviné de nouveau |
| M1801 | un run Atomic ne dit plus ce qu'il est | idem |
| M1802 | un run de panne ne dit plus ce qu'il est | idem, côté Gothmog |
| M1803 | le `kind` du rapport ignoré | une panne d'un autre moteur prise pour une attaque |
| M1804 | une isolation exécutée mais non vérifiée comptée contenue | un temps pour contenir sans preuve |
| M1805 | la ligne perd son temps pour contenir | l'incident contenu affiché sans son temps |
| M1806 | une détection sans décision rattachée vaut preuve | « prouvé » sans la réponse |
| M1807 | pas d'« aging » entre 21 et 30 jours | l'alerte arrive sans le jaune d'avant |
| M1808 | l'indicateur garde sa preuve sur 30 jours | une preuve de 40 jours dite « none » |
| M1809 | la non-régression ne se déclenche jamais | une technique perdue reste « fresh » |
| M1810 | une détection inconnue prise pour un raté | un run qui n'a rien mesuré fait régresser |
| M1811 | tout raté de l'histoire fait régresser | une technique détectée de nouveau reste rouge |
| M1812 | jamais détectée dite régressée | une régression sans rien de perdu |
| M1813 | une panne PASS `--without-glorfindel` vaut preuve | une preuve de Glorfindel sans Glorfindel |
| M1814 | une panne refusée prise pour un échec | un refus du garde-fou fait régresser |
| M1815 | l'évolution compte tout l'avant, pas ses 30 jours | la couverture ne baisse jamais |
| M1816 | les indicateurs ne sont plus nourris par la matrice | ni régression dite, ni preuve au-delà de 30 jours |
| M1817 | `eregion coverage --check` n'échoue jamais | la non-régression muette |
| M1818 | une technique prévue jamais jouée comptée en manque | un trou qui n'en est pas un |
| M1819 | un run hors du catalogue disparaît | une technique jouée cachée |
| M1820 | les runs d'une campagne perdent leur campagne | d'où vient la preuve, perdu |
| M1821 | une date qu'aucun calendrier ne tient prise pour une date | un rapport forgé casse la page |
| M1822 | les pages d'Annatar et de Gothmog lisent le catalogue, pas la matrice | la matrice absente de la console |
| M1823 | le temps de la vérification retiré du cycle | le temps pour contenir s'arrête à l'enregistrement (BL1) |
| M1824 | le temps pour contenir s'arrête à l'enregistrement | idem, dans le calcul |
| M1825 | `/api/coverage` prend n'importe quel `kind` | un paramètre non vérifié |

Après la relecture (30/10), quatorze de plus, tous attrapés ; M560 (UI-2) est reciblé sur la
recherche indexée (bissection) qui remplace la lecture de tous les cycles.

| Mutant | Défaut réinjecté | Effet |
|---|---|---|
| M1826 | la décision d'une autre VM rattachée au run | une preuve tirée d'une autre machine |
| M1827 | entre plusieurs enregistrements, le plus ancien | la décision d'une détection voisine |
| M1828 | un run rangé sous une technique prend la décision d'une autre | une preuve croisée |
| M1829 | un run daté dans le futur gardé | un `missed` de 2076 fait régresser pour toujours |
| M1880 | une panne au démarrage échoué prise pour un échec | une régression sans rien d'injecté |
| M1881 | un rapport supprimé gardé en cache | le cache grossit sans fin |
| M1882 | un fichier de la watch supprimé gardé en cache | idem |
| M1883 | la matrice en cache servie après un nouveau rapport | une régression dite 30 s trop tard, ou jamais |
| M1884 | le temps pour contenir de l'accueil mesuré à part de `timeline` | deux définitions |
| M1885 | les indicateurs comptent un run daté dans le futur | une couverture qui n'existe pas |
| M1886 | `eregion coverage` imprime les caractères de contrôle d'un rapport | un rapport forgé pilote le terminal |
| M1887 | un run d'Annatar ne nomme plus sa VM | la décision de n'importe quelle VM |
| M1888 | deux runs de la même seconde dans l'ordre de lecture | l'état dépend du système de fichiers |
| M1889 | le démarrage échoué d'une panne non lu dans ses `checks` | idem M1880, côté lecteur |

### La paire groupée, derrière son interrupteur (BLK2b1)

Une paire de refus par carte et par NSG, toutes les adresses que la VM bloque
([`blocage-groupe.md`](blocage-groupe.md), §14 ; `glorfindel/providers/azure/grouped_block.py`). Écrite
seulement derrière un interrupteur éteint (`grouped_names.GROUPED`), qu'aucune configuration ne lit :
seuls ses tests l'allument. Ce qui la prouve : `tests/unit/test_grouped_block.py` et
`tests/unit/test_grouped_lift.py`, sur le faux Azure, l'oracle tiré des règles du faux et de l'état sur
disque, jamais d'une marque du code ; 30 mutants, M2500–M2519 sans M2516, M3837–M3839 et M5534–M5541
(`scripts/mutants/BLK2b1.py`), tous pris. Ils visent la liste écrite depuis l'état (jamais depuis Azure),
une adresse lue sur Azure sans entrée gardée et dite à l'ajout et à la levée (BLK2-Q3), l'intention avant
le PUT et la relecture du contenu exact des deux règles avant le placement (même après une exception), la
garde de forme sur chaque membre et la protection sur l'adresse ajoutée seule (ISO9), le pas de 1, chaque
sens à son numéro (I5R) et le refus au-delà de 999, l'ombre jugée pour l'adresse ajoutée, I4D au retrait
de la paire par adresse, la levée qui lit les deux règles d'abord et réécrit la liste (la dernière adresse
supprime la paire, une règle retournée gardée et dite), un nom groupé lu par son contenu à l'étape 2 de la
levée et à la promotion, le balayage par le contenu (`A/32` lu comme A, une moitié manquante retenue), le
reset jamais sur la marque seule, et BLK1 qui compte et lève chaque adresse comme sa paire (oracles de
scénario). Le §14 de la note dit chaque mutant et son écart avec le cahier d'origine.

**Pas encore couvert** (BLK2b2, avant d'allumer) : la machine à invariants n'écrit jamais de paire
groupée (l'interrupteur éteint) ; la machine à trois attaquants et sa propriété (§11), les deux tests
d'entrelacement (le faux Azure vit dans un seul processus), la vérification et la réaffirmation du contenu
groupé, la reprise d'une écriture coupée avant le PUT sortant, et I4D au second nom ou à l'`alt_nsg`
(le défaut d'origine de M2516) restent à faire. Le verrou de la VM pendant la levée est prouvé par un test
(`holds_vm_lock`), pas par un mutant ; le garde du reset sur une règle retournée, par les tests du reset.

## Ce que les invariants ont trouvé

Aucun de ces défauts n'avait été vu en revue. Chacun a son test et sa séquence figée.

| Lot | Défaut | Effet avant correction |
|---|---|---|
| L24 | nom de règle commun aux homonymes | isoler l'un rouvrait l'autre |
| L24 | présence par nom prise pour une preuve | une règle restreinte comptait comme isolation |
| L24 | état réécrit par une ré-isolation interrompue | « released » avec une carte encore isolée |
| L24 | NSG d'origine masqué par la quarantaine | un ancien repli échappait à la levée |
| L24 | any/any sur un NSG partagé qui semblait dédié | une autre VM coupée à sa propre levée |
| L24 | subnet illisible lu comme « sans NSG » | « released » sans rien retirer |
| L24 | reste contourné qui masquait un deny sain | fausse alerte |
| L24 | déblocage sans état | « unblocked », règles en place |
| L24 | blocage sain à côté d'un ancien contourné | lu « contourné » |
| L26 | règle de l'ancienne IP après un changement d'adresse | la VM suivante sur cette IP aurait été coupée |
| L26 | blocage vérifié sur les IP du moment du blocage | « bloqué », la nouvelle adresse ouverte |
| L26 | blocage caché derrière la quarantaine | « bloqué », quarantaine vidée, attaquant passé |
| L26 | original demandé pour une carte redéployée | levée en échec pour toujours |
| L26 | seconde levée lisant l'état comme un ancien format | **NSG de quarantaine partagé vidé, VMs rouvertes** |
| L27 | déblocage aveugle derrière la quarantaine | « not_found », IP rebloquée à la levée |
| L27 | `reset --from-azure` qui lisait l'original dans le seul tag | reset partiel alors que l'état connaissait l'original |
| L27 | reset partiel qui laissait l'état intact | la réaffirmation aurait reposé ce que l'opérateur retirait |
| L28 | carte détachée vers « aucun NSG » à la levée (U2, septième passe) | `released`, carte laissée sans son NSG, tag effacé |
| L28 | réisolation d'une carte nue | « aucun » enregistré par-dessus le vrai original, carte laissée sans NSG à la levée |
| A0 | une seule priorité (l'entrante) pour juger les deux sens | deny sortant déplacé derrière une allow client : « isolée », mouvement latéral ouvert |
| A0 | allow sortante avant le deny d'un blocage comptée comme « exposition » | « bloqué », la VM joignait encore l'attaquant |
| A0 | carte pas relue après l'échange de NSG | un autre hôte défait l'échange : « isolée », carte sans NSG |
| A0 | ancienne règle à nom fixe sur un NSG partagé ou au partage illisible | « levée », la VM encore coupée |
| A0 | ancien état mono-NSG ignoré par `verify_release` | « levée », règles de l'ancienne version en place |
| A0 | `reset --from-azure` sans intention notée | interrompu, la réaffirmation réisolait en pleine levée |
| A0 | ancien fichier d'état réécrit avant d'être déplacé | crash : deux fichiers, la recherche par nom lisait l'ancien |
| A0 | alertes de la réaffirmation clées par le nom | l'alerte d'un homonyme fermait la carte de l'autre : blocage disparu, rien de dit |
| A0 | blocage disparu derrière la quarantaine | rien de dit avant que la levée rouvre la carte |
| A0 | original d'une carte nue lu dans le seul tag par le reset | « swept », état effacé, carte sans NSG en silence |
| A0 | NSG d'origine remis sans en lire les règles | « swept », VM encore coupée par une ancienne isolation |
| A0 | NSG supprimé lu comme « illisible » | blocage disparu jamais signalé, levée partielle pour toujours |
| L1F | « déjà alerté » écrit avant la carte quand la repose échoue | crash entre les deux : blocage disparu, plus rien de dit |
| I1F | NSG de quarantaine modifié (deny passé en Udp), état et tags de la carte perdus | VM joignable en TCP depuis le VNet, rien de dit : la réaffirmation ne lisait que les isolations dont elle avait l'état |
| I8F | original inconnu (état et tags perdus), carte laissée nue puis réisolée | « aucun NSG » écrit par-dessus l'inconnu : `released`, carte sans son NSG, une ancienne isolation restée sur ce NSG sans état |
| I8F | même carte nue, `reset --from-azure` | carte sautée : `swept`, état effacé, même reste |
| I8F | même carte nue, un 429 à la lecture de notre tag (relecture) | l'erreur lue « aucun NSG » et écrite : même reste |
| I3F | original inconnu (état et tags perdus), carte réisolée puis laissée nue | `verify_release` : `verified: True`, carte sans son NSG, une ancienne isolation restée sur ce NSG ; `glorfindel release`, qui le consulte d'abord, effaçait l'état |
| U3F | blocage coupé avant son état, VM isolée par quarantaine, notre NSG retiré de la carte laissée nue | `unblock` : `not_found`, la règle de blocage restée sur le NSG propre de la carte ; la levée remettait ce NSG, l'IP de nouveau bloquée |
| I5R | blocage de périmètre (200) puis de la VM (210), la règle de la VM passée en allow par un tiers, réaffirmation | la règle de périmètre réécrite au premier numéro libre (220), sous cet allow : **l'attaquant atteignait la VM sur tous ses ports** |
| RB1 | blocage de périmètre puis de la VM (une entrée), la règle de la VM passée en allow par un tiers, deux réaffirmations (ou une en `human_only`) | seul le périmètre réécrit ; « l'IP n'est plus bloquée » alors que le périmètre la coupait encore (faux, du côté prudent) |
| RB1 | même chose, la seconde carte de Db--01 sur un autre subnet (tirage ajouté) | « reposé une fois » alors que la seconde carte restait ouverte à l'attaquant |
| I4A | VM bloquée, sa règle entrante passée en allow par un tiers, son IP changée, une nouvelle VM à l'ancienne adresse, VM bloquée de nouveau (graine 8675 à 500, trouvé par la machine de RB1) | le blocage réécrivait sa règle par son nom, pour la nouvelle adresse : l'allow ôtée, **la nouvelle VM coupée** de flux qu'une opération sur l'autre ne doit pas toucher (I4) |
| I4B | après la séquence d'I4A (une allow retournée laissée sur l'ancienne adresse, une nouvelle VM dessus), `unblock` ou `reset` (graines 42 et 8675 à 500, une fois l'oracle durci) | la règle retirée à l'empreinte de la carte : **la nouvelle VM coupée** des flux que l'allow lui donnait (I4) |
| I4B | VM isolée par règles, sa règle d'isolation entrante passée en allow, son IP changée, une nouvelle VM à l'ancienne adresse, VM réisolée (ou réaffirmée, graine 322 à 2 000) | l'isolation réécrite par son nom : la nouvelle VM coupée ; ou notre refus déplacé de l'ancienne adresse où une de nos règles retournée attendait : **la nouvelle VM ouverte** (I4, I5) |
| I4B | blocage coupé avant son état, VM isolée par quarantaine, état et tags perdus, quarantaine retirée par quelqu'un, VM réisolée (CI macOS, graine au hasard à 500) | la levée remet la carte nue ; `unblock` : `not_found`, le blocage resté sur le NSG que la carte portait (I7) |
| I5R | VM supprimée, l'entrée de son blocage perdue | `unblock` : `not_found` sans avoir cherché, le blocage resté sur le NSG partagé pour la VM suivante à cette adresse (trouvé en relecture d'I7S, hors de la machine) |
| I8S | deux hôtes aux états séparés : « aucun » de l'hôte 1, tag X de l'hôte 2 (la carte a reçu X entre-temps) | la levée suivait l'« aucun » périmé : `released`, carte sans NSG, tag X effacé (trouvé en relecture, hors de la machine) |
| I8S | même scénario, reset ; deux groupes de quarantaine (relecture 5.5) | un 429 sur le tag : carte remise nue, X effacé ; le « aucun » trouvé dans un groupe l'emportait sur X dans l'autre |
| I4F | NSG d'origine d'une carte en quarantaine (ou nue) jugé sans elle | le reset de la nouvelle VM prenait l'ancienne isolation d'une autre VM pour la sienne : **l'autre VM rouverte** |
| I4S | NSG jugé sans la carte d'une autre VM partie en quarantaine (ou nue) | le reset (ou la levée) de la VM restée seule supprimait l'ancienne isolation de l'autre : aucun flux, mais plus rien au retour de sa carte hors de Glorfindel |
| I4G | ancienne isolation d'une VM (le refus total à nom fixe), retourné en autorisation par quelqu'un ; une nouvelle VM reçoit ce NSG | la levée (ou le reset) de la première retirait l'autorisation par son nom, la garde jamais demandée : **la nouvelle VM coupée** de ce qu'elle lui ouvrait |
| I4P | règle de blocage d'une VM retournée en autorisation par quelqu'un, qui laisse l'attaquant joindre une VM d'un autre subnet (l'adresse reprise, un NSG de carte partagé entre deux subnets) | la promotion en périmètre retirait la règle par son nom, la garde jamais demandée : **cette VM coupée**, hors de portée du périmètre — invisible, un blocage de périmètre étant jugé sans les flux de l'attaquant |

| L1P | VM bloquée pour SSH (port 22), bloquée de nouveau, port inconnu ; une règle du client avant notre deny élargie (la CI de la PR #476) | l'entrée gardait le 22 : la réaffirmation jugeait le contournement sur le seul 22, ce qui passait sur 443 une « exposition » — **le contournement jamais dit** (L1) |
| L1H | entrée fusionnée : la paire de périmètre retournée en autorisation, les règles de la VM retirées, dites, la carte acquittée ; puis la paire réécrite par le blocage de périmètre d'une autre VM (graine 5 à 500) | la carte avait lu la paire sur Azure (retournée), et le retour ne se lisait qu'à la présence : « mieux que la carte », **les règles de la VM, toujours parties, jamais redites** (L1) |
| I7S | isolation par règles sur un NSG partagé, état perdu, carte laissée nue, réisolée sur le NSG du subnet (lectures des NSG en 429), VM supprimée | la levée de la VM supprimée ne cherchait rien : `released`, la première isolation restée sur le NSG partagé, visant l'adresse que reçoit la VM suivante |
| L1A | dérive d'un blocage redite (pire) sur un disque qui se remplit : la carte en attente fermée, puis la nouvelle refusée ; la passe suivante ne peut pas vérifier le blocage (quarantaine, configuration illisible) | plus aucune carte, la marque d'avant lue « dit » : **le blocage disparu, en silence** |

**I1F (27/10, #226) : un oracle qui lisait mal, et un trou derrière.** Le run profond (10 000
séquences) a fait tomber I1 à l'étape même où quelqu'un passe le deny entrant de la quarantaine
en Udp : le TCP du VNet retombe sur l'`AllowVnetInBound` par défaut d'Azure, alors que le NSG
du client refusait le VNet. Glorfindel n'avait encore rien pu faire : l'échec venait du test, qui
lisait un deny d'un seul protocole comme un deny-all (`_quarantine_intact`) et ne comptait donc
pas l'ouverture pour celle de ce quelqu'un. Le test lit maintenant le protocole, et n'accorde
cette exemption qu'aux NSG de quarantaine qu'il a modifiés lui-même (son journal, `altered`,
comme sur AWS) : un NSG que Glorfindel écrirait mal n'en gagne aucune (M832). Derrière, un vrai
trou : l'état et les tags perdus, rien ne relisait ce NSG. La propriété L2 le borne ; la
réaffirmation liste les NSG de quarantaine et lève une carte par NSG modifié qui porte des
cartes (M830), close d'elle-même quand il est de nouveau entier (M833). Sans rien écrire : sans
état, rien ne dit quelle VM ni sous quel mode (I5). La séquence réduite garde deux
`lose_everything` et cinq éditions identiques du client : des restes du rétrécissement —
`isolate` puis le deny passé en Udp suffisaient à faire tomber I1, avec ou sans état. Tirées
une à une, les étapes qui mènent à L2 ne se rencontraient presque jamais : M830 et M831
n'étaient attrapés que par leurs séquences figées à 500 séquences. Une règle composée
(`quarantine_altered_then_reasserted` : isoler, perdre l'état ou non, vider la quarantaine ou
en retourner un deny — l'entrant passé à un autre protocole une fois sur deux —, réaffirmer
sans panne) les fait attraper : 4/4 à 500 séquences (tirage uniforme : M831 1/2). La relecture
a trouvé ce que la machine ne voyait pas : la passe de la watch s'arrêtait avant toute lecture
quand l'état local était vide (la machine appelait la réaffirmation directement ; elle passe
maintenant par `reassert_pass`, comme la watch), un acquittement défait à chaque passe, une
carte fermée sur un NSG illisible ou hors d'une liste qui ne couvrait que son groupe — depuis la
seconde relecture, la liste est celle de l'abonnement : une carte s'y ferme quand son NSG en a
disparu, jamais quand la liste échoue (M897). Mutants M834–M837, mesurés par
`tests/unit/test_reassert.py` (M834 aussi par la machine, 2/4 à 500 : il faut un monde sans
aucun état). Une seconde relecture a trouvé le trou que la première consigne avait ouvert : listés
dans le seul `quarantine_rg`, les NSG de quarantaine créés dans un autre groupe avant que le
réglage change n'étaient plus lus (la machine ne l'a trouvé qu'une fois sur 11 à 500) — tout
l'abonnement est relu, la séquence est figée (M838). La passe de la watch est sortie dans
`cli._watch_reassert_pass` (aujourd'hui `glorfindel/watch/passes.py`, WCH1), testée sur son comportement ; un test structurel ne garde que ce que
le comportement ne voit pas, les deux closures de la watch (M835, M839, M895–M898).

**I8F (27/10, #227) : un inconnu devenu « aucun ».** A3 a fait tomber I8 sur le code non muté
(500 séquences, 186 étapes, dont des 429 sur la carte et les NSG). Réduite, la séquence tient en
quatre étapes : une quarantaine dont l'état et les tags sont perdus, réisolée (l'original est
inconnu, Q7) ; quelqu'un retire notre NSG et laisse la carte nue ; une nouvelle isolation ; la
levée. Le correctif d'U2 (septième passe) reprenait l'original noté pour une carte nue ; noté
nulle part, il écrivait « aucun NSG », alors que l'état tenait la carte en quarantaine avec un
original inconnu. La levée, fidèle à son état, ne remettait rien et disait `released`. I8 le
voyait parce que le monde avait une isolation d'une ancienne version sur le NSG de la carte :
plus rien ne la notait. La réisolation garde maintenant l'inconnu (M860), le reset aussi (M861,
même trou, voisin). Les 429 *toujours* actifs de la séquence d'A3 étaient des restes du
rétrécissement ; un 429 *unique*, lui, faisait le même tort : à la lecture de notre tag lors de la
réisolation, l'erreur se lisait « aucun NSG » et s'écrivait (relecture 5.5 ; M863) — et, l'état
perdu mais le tag intact, par-dessus un tag valide : l'original disparaissait d'Azure (seconde
relecture ; M864). Un tag illisible vaut maintenant un inconnu, rien n'est écrit ; seul le
« aucun » explicite de l'état tient. **L'oracle avait un défaut à
côté** : I8 comptait les règles du NSG propre d'une carte laissée nue que rien ne relie plus à ce
NSG (le journal du test le dit : `_untraceable`), là où I3 et les blocages l'excluent déjà ;
l'état et les tags perdus, la levée ne peut pas le savoir. Il ne les compte plus que si le
**test** a perdu l'état de la VM après la dernière fois qu'il a vu un état tenir la carte en
quarantaine pendant qu'elle était nue (`quarantine_held`, son journal) : cet état savait qu'on
avait retiré notre NSG. Une carte isolée nue après la perte, que rien ne dit nôtre, garde
l'exemption (2 000 séquences, figé). I3 avait le même défaut (`_named_leftovers` : les règles de Glorfindel nommées pour une
carte nue, sur son NSG d'origine hors d'elle) : même exemption, même journal (`_untied`, 500
séquences, figé), et `_consistent` (I8 du reset, I11) aussi (2 000 séquences, figé). Une première version lisait l'état dont la levée
partait : une levée qui jetait le placement qu'elle n'avait pas su défaire gagnait l'exemption
(relecture ; M862, figé).
Une règle composée (`bare_with_an_unknown_original`) rend la séquence courante : tirées une à
une, ses étapes ne se rencontraient qu'avec l'isolation d'une ancienne version (un monde sur
quinze environ) ; dans un monde qui n'en a pas, la règle la pose sur une VM que rien n'a encore
touchée, comme `build`. Elle ne favorise pas la VM d'un monde qui en a une : son ancien état
effacé, M34 tombait à un tour sur cinq. Elle finit par une réisolation sous panne puis une levée,
deux levées, ou un reset. Par la machine seule, au budget du push (500) : M860 2/3, M861 3/3,
M862 3/3, et M863, M864, M865 jamais (0/3 ; le 429 au bon appel reste rare, le reste demande deux
pertes et deux détachements) — d'une mesure à l'autre, ces chiffres bougent (M861 2/5 la veille).
La table `TESTS` les mesure donc par leurs séquences figées puis la machine (précédent de L1F) :
chacun est attrapé à chaque push. M01–M41 et le jeu de contrôle, mesurés sur deux tours à côté
de `main` après la fusion de I1F : 23/39 contre 21/39 attrapés aux deux tours, contrôle 19/32
contre 17/32 ; seul M34 avait reculé (0/2 contre 1/2), repris sur trois tours : 3/3 contre 2/3.
Rien n'est à mesurer au banc : le faux Azure n'est pas en cause.
La seconde relecture a trouvé un angle mort de l'exemption : les tags perdus par le test, une
réisolation d'une carte nue dont l'état connaît l'original réécrit le tag (U2) — le journal ne le
voyait pas, la carte passait pour intraçable, et une levée sans état qui ignorait ce tag (M865)
passait. Le faux Azure note les tags écrits, le test note quand Glorfindel réécrit un original
(`retagged_at`) : la carte n'est plus intraçable s'il l'a réécrit après la perte (figé, avec la
variante sans perte de tags).

**I4F (27/10, #235) : le NSG d'une carte absente.** À 2 000 séquences (graine 101), I4 est
tombée sur une course `release`/`reset` : les flux sortants d'`api` rouverts par deux
opérations sur une autre VM. La séquence, longue de 17 étapes, se réduit à quatre, dont deux opérations sur la nouvelle VM : une ancienne
isolation d'`api` (noms fixes, any/any, état perdu) sur son NSG, une VM créée sur ce même
NSG puis isolée par quarantaine, et le reset de cette VM, seul : la course n'y était pour rien.
Le défaut est dans le produit (`_original_view`, `release.py`). Pour balayer le NSG d'origine
d'une carte en quarantaine, le reset en comptait les cartes attachées, sans celle qui en est
partie. Il n'en restait qu'une, celle d'`api` : le NSG passait pour dédié à la nouvelle VM, et
les noms fixes pour les siens. La carte absente compte maintenant parmi celles de son NSG
(`_nsg_sharing(..., away_nic=)`, `network.py`). Le NSG est lu partagé, et l'ancienne règle,
qu'on ne peut attribuer, est dite (`swept_partial`) au lieu d'être supprimée. La carte nue
passait par le même chemin. La levée n'était pas touchée : elle remet la carte avant de lire.
L'oracle n'y est pour rien : le test sait, par son propre journal, à quelle VM l'ancienne
version a laissé cette règle. Les trois cas sont figés dans les régressions (le reset, la
course telle que trouvée, la carte nue), mutants M960–M961. Tirées une à une, les étapes ne se
rencontraient presque jamais : sans aide, la machine n'attrapait pas M960 à 500 séquences (0/2).
Une règle composée les enchaîne (`joins_an_old_isolation`) : une VM créée sur le NSG d'une
ancienne isolation, la quarantaine allumée, isolée, sa carte laissée nue ou non, puis le reset
(trois fois sur quatre) ou la levée. À 500 séquences, la machine seule attrape M961 3/3 et M960
1/3 ; avec la séquence figée, les deux sont attrapés à chaque tour. Au même budget (60 séquences,
deux tours), aucun mutant du chemin d'isolation n'est perdu : les écarts restent dans le bruit
de mesure (M16 : 3/8 avant, 5/8 après ; M19 : 3/8 puis 1/8 ; ils sont aussi attrapés par leurs
séquences figées). La relecture 5.5 l'a remesuré à 500 séquences, deux tours, sur les seize mutants
de `release.py`, `network.py` et `sweep.py` : 6/15 attrapés à chaque tour avant comme après (8/17 avec
M960–M961), M02 passé de FIXED-ONLY à attrapé par la machine, M26 7/8 de chaque côté sur huit tours.
Limite alors connue, sans flux ouvert (#239) : le cas symétrique, corrigé par I4S (ci-dessous).

**I4S (28/10, #239) : le NSG d'une autre VM partie.** Le cas symétrique d'I4F : l'ancienne
isolation d'`api` (noms fixes, état perdu), `api` envoyée en quarantaine, puis une VM créée sur le
NSG d'`api`, seule attachée. Le reset (ou la levée) de la nouvelle VM prenait les noms fixes pour
les siens et supprimait l'ancienne isolation d'`api`. Aucun flux ne s'ouvrait — la quarantaine
tient `api` —, si bien qu'aucune propriété ne le voyait : I4 ne lisait que les flux et l'état des
autres VMs. L'oracle s'étend donc, sans rien retirer : I4 lit aussi le journal du faux Azure, et
une ancienne isolation (le test sait, par son propre registre `legacy`, à quelle VM l'ancienne
version l'a laissée) n'est jamais supprimée par l'opération d'une autre VM
(`_old_isolations_kept`, après chaque opération et chaque course). Deux exceptions, tirées du
journal du test : la VM n'existe plus, ou le test a perdu tout ce qui rattachait sa carte à ce NSG
(tags et état, `_record_lost`, le cœur de `_untraceable` sans la condition « carte nue ») — la
machine l'a trouvé à 60 séquences, une carte réisolée sur un original inconnu (I8F) : rien, ni sur
Azure ni dans un état, ne dit à quel NSG elle revient. Le correctif est dans le produit
(`_tied_while_away`, `network.py`) : sur un NSG qui porte un nom fixe et ne gouverne qu'une carte,
une carte d'une autre VM partie de ce NSG compte parmi les siennes — en quarantaine, ou laissée
nue — quand notre tag de quarantaine ou, le tag perdu, l'état local de sa VM le désigne comme son
original. Un tag périmé ne rattache rien (la carte supprimée, ou rendue à un NSG hors de
Glorfindel) : la VM réellement seule reprend ses noms fixes. Liste des NSG ou des cartes illisible :
inconnu, les noms fixes restent et le rapport le dit (« au partage illisible »). Règle composée
`an_old_isolations_vm_goes_away` (la VM de l'ancienne isolation isolée, sa carte nue ou non, les
tags perdus ou non, une VM créée sur ce NSG, puis reset trois fois sur quatre, ou levée) ; dix
cas figés (reset, levée, carte nue, tags perdus, état perdu, liste des cartes illisible ; liste des
NSG illisible ; et le pendant : la VM seule avec un tag périmé, la VM elle-même en quarantaine, la
carte du reset sans aucune liste) ; mutants M1030–M1037, attrapés à chaque tour, d'abord par leurs
séquences figées. La relecture 5.5 a trouvé le nom de blocage simple (`glorfindel-block-<ip>`, sans
VM) compté parmi les noms fixes sans qu'aucun cas ne le prouve, et le déblocage muet quand le
partage est illisible : `not_found`, la règle laissée (l'IP restait bloquée : côté sûr, mais faux).
Trois cas figés de plus (le blocage d'`api` gardé au déblocage de la nouvelle VM ; le NSG, puis la
liste des NSG, illisibles : `unblock_partial`, le blocage dit et laissé, repris une fois lisible),
mutants M1038–M1039. La course avec la réaffirmation n'est plus exemptée : elle ne supprime aucune
règle hors de notre NSG de quarantaine, seule l'autre opération compte comme acteur. Le mécanisme couvre aussi le cas
d'I4F (la carte de la nouvelle VM porte notre tag) : M960–M961 n'y restent visibles que par un cas
figé où les listes sont illisibles — la carte du reset elle-même suffit à dire le NSG partagé, sans
rien lire d'autre. Mesures : machine verte à 500 séquences (graines 1, 7, 42) et à 2 000 (graine
101) ; harnais à 500 séquences, deux tours, sur les 32 mutants de `release.py`, `network.py` et
`sweep.py`, à côté de `main` (0f32b92) : 24/32 attrapés à chaque tour avant, 25/32 après, aucun
perdu ; les huit nouveaux, 8/8. Le seul écart, M33 (1/2 puis 2/2), est du bruit : 6/6 de chaque
côté sur six tours (M10, instable des deux côtés : 4/6 avant, 5/6 après).

**I8S (28/10, #245) : deux hôtes, deux états, un « aucun » périmé.** Trouvé par la troisième
relecture d'I8F, hors de la machine : elle n'a qu'un répertoire d'état. Une carte nue ; l'hôte 1
l'isole (état et tag : « aucun ») ; quelqu'un retire notre NSG, le client donne ensuite un NSG X à
la carte ; l'hôte 2 l'isole (tag : X) ; notre NSG retiré de nouveau ; l'hôte 1 la réisole, un 429
à l'appel k, puis la lève. Sur les 26 positions, 10 finissaient `released`, la carte sans NSG et
le tag X effacé : la levée suivait l'« aucun » de son état sans lire le tag. Le reset, `verify_release`
et une levée sans réisolation avaient le même défaut. Correctif, option (a) de l'issue : quand
l'état dit « aucun », un tag lisible qui nomme un NSG l'emporte ; un tag illisible fait échouer la
levée ; la réisolation n'écrit plus « aucun » par-dessus un tag qu'elle n'a pas lu. L'option (b) — un
tag absent ou illisible toujours inconnu — aurait gardé en quarantaine toute carte nue par conception
dont les tags sont perdus. L'oracle n'est pas touché. La relecture 5.5 a trouvé deux trous de plus :
le reset notait l'« aucun » avant de lire le tag, et un 429 sur ce tag remettait la carte nue en
effaçant X (corrigé, M1048) ; deux hôtes dans deux groupes de quarantaine, le premier tag trouvé (le
« aucun » de l'hôte 1) l'emportait sur X dans l'autre groupe — ancien, `main` aussi — : un tag qui
nomme un NSG gagne maintenant sur un « aucun » trouvé d'abord (M1049). Le scénario est écrit à la
main, avec deux répertoires d'état sur le faux Azure (`test_two_hosts_a_stale_none_never_leaves_the_nic_bare`,
259 cas : la carte réisolée, nue ou encore dans la quarantaine de l'hôte 2, dans le même groupe ou
un autre, levée ou reset, un 429 avant ou après chaque appel ; I1 et I2 de la machine vérifiés
après chaque levée ; 189 échouent sur la 0.4.0, dont 10 des 26 positions). Mutants M1040–M1049,
mesurés par ces cas : 10/10 attrapés. Au même budget (60 séquences, deux tours), les 62 mutants
du chemin d'isolation : 33/62 attrapés à chaque tour avant comme après la première version, aucun
perdu ; après la correction, les 29 de `sweep.py` et `quarantine.py` : 19/29 de chaque côté, aucun
perdu. Les écarts restent dans le bruit, mais M04, M17, M19 et M33 reculent sur quatorze tours
(M04 10/14 contre 14/14, M17 2/14 contre 6/14). Cause probable : la levée d'une carte dont l'état
dit « aucun » lit maintenant le tag, et un 429 la fait échouer ; les séquences tirées changent. À
500 séquences, le budget du push, une seule passe de deux tours sur la première version : les
quatre attrapés 2/2 ; la relecture, une autre passe de deux tours, a eu M19 (un blocage, sans lien
avec le lot) à 1/2.

**I3F (28/10, #287) : un inconnu lu comme levé.** Le harnais de SEC3 a fait tomber I3 une fois
sur le code non muté, ancien (`main` aussi) : « verify_release True, …/api not back to its design ».
Réduite, la séquence tient en trois étapes, dans un monde où une ancienne version a isolé `api`
sur son propre NSG : `an_old_isolations_vm_goes_away` (`api` en quarantaine, les tags perdus, la
carte laissée nue, une nouvelle VM sur ce NSG remise à zéro), `config_changes` (le groupe de la
quarantaine devient celui de la VM), puis `bare_with_an_unknown_original`. Dans cette dernière, la
carte nue est réisolée dans une seconde quarantaine (l'original est lu dans l'état), perd cet état
et les tags de ce NSG, est réisolée — son original inconnu maintenant (Q7) — puis laissée nue.
Jusque-là, `verify_release` répondait « api-nic : sans NSG, nsg-api-nic non remis » ; ensuite,
`verified: True`. **Cause** (`providers/azure/verify.py`) : pour une carte nue, `verify_release`
cherchait l'original dans l'état, puis dans notre tag, et ne trouvant ni l'un ni l'autre, ne
disait rien. Une carte que l'état tient en quarantaine sans original était donc lue comme
levée. C'est le trou d'I8F, resté dans la vérification. Il pesait plus qu'un mot :
`glorfindel release` consulte `verify_release` d'abord, et sur un `True` efface l'état sans rien
lever. Correctif : une telle carte est un inconnu, `verified: False`, et `original_unknown` la
nomme (M1340). La levée gardait déjà le placement ; elle disait « la carte reste en quarantaine »,
« NSG de quarantaine non détaché », d'une carte qui n'avait plus de NSG. Elle dit maintenant
« carte sans NSG, NSG d'origine non remis » et comment en sortir : poser le NSG sur la carte, ou
le tag (M1341, M1342 ; `test_a_bare_nic_whose_original_is_unknown_is_said_bare`).
**L'oracle laissait passer le même cas, plus courant** : l'exemption d'une carte nue
(`_untraceable`) valait dès que le test avait perdu l'état et les tags après que Glorfindel avait
noté l'original. Or, dans la règle composée d'I8F, l'état d'après (celui de la réisolation) tenait
la carte en quarantaine sans original, et Glorfindel pouvait le lire. Six séquences déjà figées
(I8F) passaient ainsi sur le code non corrigé. La séquence de SEC3 ne tombait que parce que
l'original avait été réécrit en tag sur l'*autre* NSG de quarantaine (`retagged_at`). I3 n'exempte
plus une carte nue que le test a vue tenue en quarantaine sans original par un état, depuis la
dernière perte de cet état (`_held_unknown`) : pour `verify_release`, pour la levée et pour le reset.
Sans le correctif, ces six séquences et la nouvelle tombent ; avec lui, elles passent.
Par la machine seule, M1340 est attrapé 5/5 à 60 séquences et 3/3 à 500. Invariants : 500
séquences sur cinq graines, et 2 000 sur deux graines, verts. Au même budget (60 séquences, deux
tours), les 64 mutants mesurables de `verify.py`, `release.py`, `quarantine.py` et `sweep.py`
donnent 51/64 attrapés à chaque tour, avant comme après. Huit d'entre eux bougent d'un côté à
l'autre. Remesurés sur six tours : 28/48 avant, 33/48 après, instables d'au moins un côté (M15 attrapé 6/6 des deux côtés)
(M09 5/6 → 3/6, M26 3/6 → 2/6, M29 0/6 → 4/6). Aucun n'est perdu : un mutant à 0/2 par la machine
reste attrapé par ses séquences figées.

**Le verrou des escalades, hors de l'ordonnanceur (29/10, #292).** Sur cette branche, le job macOS
de la CI restait bloqué dans la machine. La pile écrite par `faulthandler` l'a montré : dans une
course où les deux opérations laissent une carte, l'une, arrêtée par l'ordonnanceur à son écriture
pendant qu'elle tenait le verrou du magasin (SEC3), laissait l'autre bloquée dans ce verrou, hors
de sa vue ; le teardown attendait ensuite derrière. C'était aussi le « op-2 never came back »
d'I11, qu'on croyait dû à la charge. Le défaut était dans le banc, latent sur `main` depuis SEC3 :
tout verrou réel qu'une course peut prendre doit être celui de l'ordonnanceur (`_scheduled`).
`_file_lock` prend un `timeout` comme `_vm_lock`, et la machine l'essaie sans attendre ; la
régression `test_a_race_whose_two_operations_rewrite_the_escalations_store` rejoue la course, et le
mutant M1395 (le verrou qui ignore son délai) y est attrapé. Le job macOS est borné (25 min) et un
test qui dure plus de 8 min y écrit la pile de ses fils.

**Le verrou de la préparation, hors de l'ordonnanceur (04/11, I11g, #508).** La graine 43 à 500,
relevée par la relecture de L1W : « I11: op-1 never came back: {'op-1': 'run', 'op-2': 'wait'} »,
sur `main` aussi. La même famille que #292, par une autre porte. **La trace** (une sonde qui écrit la
pile des deux fils dès qu'un tour dure plus de 3 s) : Db--01 et api isolées à la fois, une politique
refusant notre NSG de quarantaine sur une carte de chacune ; les deux enregistrent ce refus dans le
fichier de préparation (`isolate_vm` → `_remember_quarantine_outcome` →
`readiness.record_quarantine_refusal` → `_update`). op-2, arrêtée à son écriture (`state.write`, un
tour) dans `readiness._locked`, tenait le verrou propre du module, un `threading.Lock` que
l'ordonnanceur ne pilote pas ; op-1, à son tour, bloquait dedans (`with _lock`) et ne revenait pas.
**Le camp : la machine.** En production, le détenteur de ce verrou n'attend rien d'autre (il lit,
écrit, relâche) : aucun interblocage. Le point d'ordonnancement placé dans un verrou non piloté
fabrique l'attente. **Le correctif** porte quand même sur le code, en une ligne : `_locked` prend le
verrou partagé des fichiers locaux (`locks._file_lock`, verrou de thread et `flock`), lu à l'appel,
comme les escalades et les règles proposées, sur le même fichier qu'avant (`readiness.lock`) — une
console d'avant, à côté d'un watch d'après, l'exclut toujours. La machine le pilote déjà
(`invariant_env`), rien n'y change, ni l'oracle (A0 : aucun oracle ne lit davantage ce que le code a
laissé ; la course est seulement menée jusqu'au bout). **La séquence** : dix règles, réduites par
retrait glouton rejoué par la conftest à deux (`taken_up_by_its_lowercase_id` sur Db--01, puis la
course), puis à la course seule sur un réseau à elle (Db--01 et api sur des NSG dédiés, la politique
sur db-nic-0 et api-nic), trois ordres sur quarante (7, 26, 28). Figés :
`test_two_isolations_at_once_that_both_record_a_quarantine_refusal` (telle que trouvée, réduite, les
trois minimales ; rouges sur `main` 8710dba7, toutes), `test_a_race_whose_two_operations_rewrite_the_readiness_file`
(deux écritures du fichier dans une course, huit ordres : chacune revient, aucune n'est perdue),
`test_locks.py::test_two_processes_lose_no_readiness_record` et
`…::test_the_readiness_lock_is_the_file_every_version_took` (un `flock` brut sur `readiness.lock`
retient l'écriture). Mutants **M3550** (le verrou propre de nouveau : le code de `main`), **M3551**
(sans verrou : un refus perdu), **M3552** (le verrou sur `readiness.json.lock`) et **M3553**
(`_file_lock` importé au chargement, hors de portée de la machine), attrapés 2/2.

**Mesures d'I11g.** Invariants avec le correctif, `--hypothesis-seed=N`, quatre à la fois : à 60
séquences, N = 1..20, **20/20 vertes** ; à 500, N = 1..7 et 43, **6/8 vertes**, la graine 43 comprise.
Les graines 1 et 6 tombent sur L1 (« the block on …/web » et « …/Db--01 vanished from Azure; the
reassertion neither put it back nor said so »), **les mêmes sur `main` 8710dba7** (l'arbre de `main`
extrait, même graine, même VM) : un blocage acquitté puis réécrit (`blocked_again_after_an_acknowledged_drift`,
`operator_acknowledges`), la famille de L1W (#492), hors du lot. Aucun « never came back » sur les
28 graines. `pytest` complet : 6 518 réussis, 7 sautés, 1 `xfail` ; `ruff` propre ;
`scripts/mutant_anchors.py` : 2 605 mutants et 32 du jeu de contrôle, sans faute.

**SEC4b (29/10, #275) : un état illisible, un contournement, des propositions perdues.** La
machine n'écrit jamais d'état illisible : les lecteurs qui concluaient « personne » d'un fichier
qu'ils ne lisaient pas (`_held_in_quarantine` pour `verify_release`, `_recorded_original` pour la
levée et le reset, `_tied_while_away`, la passe de réaffirmation) sont mesurés par
`tests/unit/test_unreadable_state.py`, sur le faux Azure de la machine : chaque cas échoue sur
`main` (16 tests, avec ceux de `test_reassert.py`). Le contournement (V-16) y est aussi, de bout en
bout : notre deny passé derrière une allow d'un tiers, une carte, aucune écriture sur Azure, la
règle toujours là. Le magasin des règles proposées est mesuré entre vrais processus
(`measure_proposals`, `test_locks.py`) : sur `main`, 28 propositions perdues sur 60, 5 approbations
et 1 rejet perdus, 2 lectures d'un fichier à moitié écrit ; aucune après. Mutants M1250–M1259,
M1390–M1394 : 15/15 attrapés par ces tests. Invariants à 500 séquences, deux graines : verts.
Au même budget (60 séquences, deux tours, `--jobs 4`), les 95 mutants de `state.py`, `network.py`,
`release.py`, `verify.py`, `sweep.py` et `reassert.py` : 78/94 attrapés à chaque tour avant, 75/94
après (M865, M1212 et M1340 suivent le code déplacé : 2/2). Aucun n'est perdu : M10 et M36 survivent
des deux côtés, les autres écarts sont des tours de moins ou de plus. Remesurés sur six tours, M01,
M07 et M28 font 6/6 après ; M26, 3/6 avant comme après.
La relecture a trouvé ce que la première version cassait à côté : un état illisible d'une autre
VM empêchait d'isoler une carte sans NSG (l'isolation levait `StateUnreadable`), un déblocage
derrière la quarantaine la laissait échapper après ses suppressions, une ré-isolation à côté de
son propre état illisible levait. L'isolation lit maintenant l'illisible comme inconnu (jamais
arrêtée, l'original inconnu non écrit), le déblocage finit `unblock_partial`, et l'état illisible
de la VM est mis de côté au lieu d'être écrit par-dessus. La seconde relecture : mis de côté sous `<fichier>.unreadable.json`, puis réparé,
le fichier redevenait un état actif (deux isolations de la VM, et la migration remettait l'ancien
état à la place du courant) : il va dans `isolation/aside/`, hors des états, listé tant qu'il existe.
Une isolation dont l'original reste inconnu le dit tout de suite (`original_unknown`). Mutants
M1520–M1531, attrapés par leurs tests ; M678 et M860, restés sur l'ancien texte, suivent le code (2/2). Ces chemins ne changent
rien quand aucun état n'est illisible : la machine, qui n'en écrit jamais, ne les voit pas.

**U3F (29/10, #293) : « introuvable » sur une règle laissée.** À 500 séquences, la graine 210
faisait tomber I3 de façon déterministe, sur `main` aussi : « unblock said not_found, rules left
for …/api: ['glorfindel-block-…-api-api-nic-…'] ». Hypothesis s'est arrêté de réduire au bout de
cinq minutes ; réduite à la main, la séquence tient en quatre étapes : `block` sur `api`, coupé
par un crash avant son état (après la règle entrante, ou après les deux), `isolate` (quarantaine),
`someone_detaches_the_quarantine` (la carte laissée sans NSG), puis `unblock`. **Cause**
(`providers/azure/unblock.py`, `_sweep_block`) : sans entrée d'état, le déblocage balaie les NSG
des cartes, et le NSG propre d'une carte, hors d'elle, n'y était cherché que derrière une
quarantaine. Une carte nue ne montrait que le NSG de son subnet : `not_found`, la règle restée,
et la levée qui suit remettait ce NSG — l'IP de nouveau bloquée. Correctif (`_original_away`) :
l'original d'une carte nue se lit comme à la levée — l'état, sinon notre tag sur le NSG de
quarantaine de la région, l'« aucun » de l'état cédant au tag qui nomme un NSG. Une carte que
l'état tient en quarantaine sans original, qu'aucun tag ne nomme (Q7), donne `unblock_partial`
qui la nomme (A0 : jamais « rien » sur un inconnu). Séquences figées
(`test_an_unblock_looks_behind_a_quarantine_taken_off`, `test_an_unblock_of_a_bare_nic_takes_the_block_or_says_it`) ;
M1343–M1345 attrapés ; M23 suit le code déplacé (attrapé par ses séquences figées). Invariants :
500 séquences sur 38 graines (dont 210 et 203 ; 26 lancées ensemble sur 16 cœurs, 3 à 6 fois plus
lentes), et 2 000 sur 210 et 203, vertes — sauf la graine 322, qui tombe aussi sur `main` (I7,
ci-dessous). Au même budget (60 séquences, deux tours), les 71 mutants mesurables par la machine
de `providers/azure/` (blocage, déblocage, levée, vérification, quarantaine, reset, réseau, NSG),
de l'état et de la réaffirmation : 42 attrapés à chaque tour avant, 38 après, mais les graines
changent à chaque tour ; aucun perdu — tout mutant attrapé avant l'est après, par la machine ou
par ses séquences figées, et seul M36 survit après (M10 et M36 avant). Remesurés sur quatre
tours, les sept qui avaient bougé donnent 5/7 attrapés à chaque tour après, 4/7 avant.

**I7S (29/10, #303) : les règles d'une VM supprimée sur un NSG partagé.** Trouvée pendant U3F, la
graine 322 à 500 séquences faisait tomber I7 de façon déterministe, sur `main` aussi : « I7: rules
of the deleted …/web left: ['nsg-tier/glorfindel-iso-web-web-nic-…', …-out] ». Réduite à la main
(une étape retirée à la fois, tant que l'échec reste), la séquence tient en trois étapes et le
`recover` du démontage : `block_then_isolate` sur `web` (quarantaine éteinte : isolée par règles
sur `nsg-tier`, NSG qu'elle partage), `bare_with_an_unknown_original` (quarantaine allumée, isolée,
état et tags perdus — l'état qui nommait les règles de `nsg-tier` avec eux —, réisolée, carte
laissée nue, levée deux fois : l'original inconnu), puis `address_reused` : isolée pendant que
`nsg.get` répond 429 (la quarantaine refusée, la carte nue isolée par règles sur le NSG du subnet,
l'état réécrit ne nomme plus que celui-là), puis supprimée. **Cause**
(`providers/azure/release.py`, `_sweep_isolation`) : la levée d'une VM supprimée défaisait les
placements de son état, trouvait la VM absente et s'arrêtait là (`return []` : « la VM est
partie, ses cartes avec elle ») — `released`. Les règles de la première isolation restaient sur
`nsg-tier`, nommées pour `web-nic` et visant son adresse : la VM suivante qui la reçoit derrière ce
NSG est coupée (une action disruptive à tort ; jamais une ouverture). Le balayage des orphelines
le disait déjà (`orphans_are_reported`), et ne la retire que si elle coupe une VM vivante, en
`non_disruptive`. Correctif (`_gone_vm_rules`) : la VM absente, la levée cherche les règles nommées
pour les cartes que ses états nomment (placements de l'isolation, des blocages, et celles qu'une
levée partielle a gardées, `known_nics`) sur tous les NSG de l'abonnement — l'empreinte de la carte
dans le nom ne désigne qu'elle — et les retire ; une liste qui échoue donne `release_partial`
(A0 : jamais « levée » sur un inconnu), l'état et ses cartes gardés pour le nouvel essai. Séquences
figées : `test_a_deleted_vm_leaves_no_isolation_on_a_shared_nsg` (la graine réduite) et
`test_a_deleted_vms_rules_go_with_its_release_or_are_said` (l'état réécrit ou le seul blocage qui
nomme la carte ; une VM recréée à la même adresse, coupée et dite avant la levée, revenue à sa
conception après ; la liste en 429). Mutants M1550–M1555 attrapés par ces séquences (M1550 aussi
par la machine, graine 322 à 500) ; M07 suit l'appel déplacé. L'oracle n'a pas bougé. Invariants :
500 séquences sur six graines (322, 210, 203, 1, 42, 777) et 2 000 sur 322, 210 et 203, vertes.
Au même budget (60 séquences, deux tours, `--jobs 4`), les 76 mutants mesurables par la machine
de `providers/azure/`, de `response/`, de la réaffirmation et des orphelines : 44/74 attrapés à
chaque tour avant comme après ; aucun perdu — tout mutant attrapé avant (par la machine ou ses
séquences figées) l'est après, M761 attrapé après seulement ; M10, M36 et M864 survivent des deux
côtés. Les huit qui avaient bougé, remesurés sur quatre tours : 1/8 attrapés à chaque tour des deux
côtés. Le harnais a aussi trouvé, sur sa graine du moment, un échec d'I5 sans lien (« the
reassertion opened flows of …/web », l'attaquant sur 443), présent sur `main` : réduit à quatre
étapes (`block_perimeter` coupé, `block` sous 429, notre blocage passé en allow par quelqu'un,
`quarantine_altered_then_reasserted`), à traiter dans un lot à part.
La relecture 5.5 a trouvé deux trous que la machine ne voit pas (elle n'écrit jamais d'état
illisible, et sa suppression d'une VM emporte ses cartes). Un état illisible de la VM supprimée
(isolation ou blocage) : `released`, les règles laissées, et le seul fichier qui nommait la carte
effacé — maintenant `release_partial`, le fichier gardé (M1556–M1558). Une carte qu'Azure garde
après sa VM (`az vm delete` et Terraform la détachent par défaut), rattachée à une autre VM du même
nom que Glorfindel isole : la levée retirait l'isolation de celle-ci, qui porte les mêmes noms —
la carte est maintenant lue d'abord ; 404, détachée ou sur une VM d'un autre nom, ses règles sont
cherchées ; sur un homonyme, elles restent et c'est dit ; illisible, « non vérifiée » (M1559,
M1600, M1601 ; c'est la garde « Azure dit 404 » d'A3, étendue). Séquences figées : quatre cas de
plus à `test_a_deleted_vms_rules_go_with_its_release_or_are_said`,
`test_a_deleted_vms_nic_that_azure_kept_is_read_first` (quatre cas). Seuls les noms actuels à
empreinte sont cherchés — ni ceux d'avant L24 ni ceux suffixés par la VM, partagés par des
homonymes : voulu, pour I2.

**I5R (29/10, #311) : une réaffirmation qui ouvrait.** Trouvée par la machine pendant I7S,
présente sur `main`, déterministe : « I5: the reassertion opened flows of …/rg-app2/…/web »,
l'attaquant sur ses ports 22 et 443. Réduite à quatre étapes : `block_perimeter` sur `web` (la
règle de périmètre à 200), `block` de la même VM (sa règle à 210, dans la même entrée d'état),
`tamper_with_our_rule` qui passe la règle de la VM en allow, puis la réaffirmation (ici dans
`quarantine_altered_then_reasserted`, sur une autre VM : le crash et le 429 tirés n'y jouent
pas). **Cause** (`providers/azure/blocks.py`) : la vérification voit la règle de la VM manquer,
la réaffirmation repose le blocage — de périmètre, l'entrée étant `scoped: false` — et la règle
réécrite sous son nom prenait le premier numéro libre, le sien compté comme pris : de 200 à 220,
sous l'allow à 210. Remettre ce qui manquait déplaçait ce qui tenait. Correctif
(`nsg.py`, `_pair_priorities`) : nos deux noms ne comptent pas parmi les numéros pris, et une
règle déjà à nous garde le sien s'il est plus petit, dans sa direction (Azure n'y met aucune
autre règle) — une réécriture monte ou reste, jamais ne descend. Le même chemin vaut pour le
blocage d'une VM et pour l'isolation par règles, qui excluait déjà ses noms mais déplaçait une
paire séparée à la main (la règle sortante déplacée, son numéro pris par une autre). Ce que la
réaffirmation ne remet pas (la règle de la VM retournée), elle le dit : la carte de dérive, puis
« disparu une deuxième fois ». Séquences figées (`test_a_perimeter_block_put_back_keeps_its_place`,
`test_the_sequence_the_machine_found_on_i5`, `test_a_block_written_again_never_moves_down`,
`test_an_isolation_written_again_never_moves_down`) ; M1590–M1594 attrapés. Tirées une à une,
les étapes ne se rencontraient presque jamais : la machine seule laissait M1590 et M1591 à 0/2 à
500 séquences. Une règle composée (`block_turned_then_reasserted` : bloquer sur le subnet, pour
la VM ou les deux, passer un de nos deny en allow — celui de la VM une fois sur deux —, puis
réaffirmer hors faute, hors `human_only` plus souvent) rend M1592 courant : attrapé par la
machine seule à 500 séquences (2/3, puis 2/2 à la relecture) ; M1591 rarement (2 sur 5 en
cumulant les deux mesures), tenu surtout par les séquences figées. M1590 (une paire séparée dont le numéro est
pris par une autre règle), M1593 et M1594 restent aux séquences figées : il y faut une règle
d'autorisation posée entre nos deux numéros, que la machine ne pose pas.

**Le déblocage d'une VM supprimée (I5R).** Le défaut qu'I7S corrige pour la levée, côté
déblocage : `_sweep_block` répondait `[], []` sur une VM absente, et un blocage dont l'entrée
était perdue (un crash avant qu'elle soit écrite, ou réécrite depuis) restait sur un NSG
partagé, `not_found` annoncé — l'IP de l'attaquant coupée pour la VM suivante à cette adresse.
Correctif (`unblock.py`, `_gone_vm_blocks`) sur les aides de la levée d'I7S (`release.py`,
dites maintenant pour l'acte qu'elles servent) : les cartes que l'état nomme (`_known_nics` : les
placements du blocage, de l'isolation), leurs règles de blocage cherchées sur tous les NSG de
l'abonnement et retirées (`_gone_vm_rules`) ; une carte gardée et rattachée depuis à une autre
VM du même nom n'est pas touchée, et c'est dit (`_gone_nic_check`) ; un état illisible est dit
(`_gone_vm_unknown`). En plus de la levée : une règle nommée pour la VM dont rien ne nomme plus
la carte, et qu'aucune carte vivante ne porte, ne se distingue pas de celle d'un homonyme
supprimé — laissée et dite (`unblock_partial`, `_unnamed_blocks`) ; une liste refusée aussi. La
machine ne débloque pas une VM supprimée : tests figés (`test_an_unblock_of_a_deleted_vm_*`),
M1595–M1599 attrapés ; ces tests mesurent aussi les mutants d'I7S (`-k deleted_vm`), 12/12
attrapés.

**Mesures d'I5R.** Invariants sur le code final, la règle composée comprise : 500 séquences sur
les graines 1, 42, 203, 210, 322 et 777, puis 2 000 sur 42 et 322, verts (la 322 tombait sur I7
avant I7S). Au même budget (60 séquences, deux tours), les 124 mutants des modules touchés
(blocage, isolation, NSG, déblocage, levée, réaffirmation), ceux qu'I7S avait choisis et les
siens, avant (`main` avec I7S) et après : 92 attrapés à chaque tour avant, 95 après. M03 suivait
l'ancien texte de l'isolation (attrapé 2/2 une fois corrigé). Deux ont semblé perdus, dilués par
la règle composée. M761 (une règle d'une carte vivante prise pour orpheline) : 2/2 avant, 0/2
après ; remesuré sur six tours, 5/6 avant, 2/6 après, 5/6 après sans la règle composée ; à 500
séquences, 3/3 avant comme après. M831 (`nsg.py`, relevé à la relecture) : 3/3 puis 5/6 avant,
0/1, 1/3 puis 1/6 après à 60 séquences ; à 500, 3/3 après (graines 11, 99, 1234). Aucun mutant
n'est perdu au budget de la CI (500).

**RB1 (29/10, #321) : ce que dit la carte d'un blocage fusionné.** Trouvé à la relecture d'I5R,
présent sur `main` ; rien ne s'ouvrait par Glorfindel, les cartes se trompaient. Un
`block_perimeter` et un `block` de la même VM partagent une entrée (`scoped: false`). La règle de
la VM passée en allow par un tiers, la réaffirmation ne reposait que le périmètre (l'entrée dit
« sous-réseau »). **Cause** : `verify_block_ip` ne lisait, pour une entrée à placements, que les
règles de la VM — le périmètre ni compté là où il tient une carte, ni vérifié lui-même — et
`_reassert_block` reposait le blocage dans la portée de l'entrée, puis disait « reposé » sur la foi
de l'écriture. Sur un seul subnet, le périmètre coupait encore l'attaquant, et la passe suivante
(ou la première en `human_only`) disait « l'IP n'est plus bloquée » ; sur une VM dont la seconde
carte est sur un autre subnet (le périmètre couvre celui de la carte primaire), « reposé une fois »
avec cette carte ouverte. **Correctif** : la vérification compte, carte par carte, un blocage de
périmètre de l'IP sur un NSG qui gouverne la carte — celui de l'entrée, ou celui d'une autre VM du
subnet : la machine l'a trouvé sur le premier correctif, graines 1 et 203 à 500 séquences
(`held_by_perimeter`, `open_nics`, `perimeter_unread` : illisible n'est ni tenu ni ouvert), et
vérifie la paire de périmètre de l'entrée (supprimée, elle disparaissait en silence pour les autres
VM du subnet) ; la réaffirmation repose le périmètre **puis** les placements de la VM, relit Azure,
et ne dit « reposé une fois » que d'un blocage entier — sinon `partial`, dit une fois par épisode ;
sa carte ne dit plus « n'est plus bloquée » d'une IP que le périmètre ou la quarantaine coupe
encore (`reassert.py::_block_drift`, `providers/azure/perimeter.py`). **La machine** gagne un tirage
(la seconde carte de Db--01 sur un subnet à elle, `data_subnet`, tiré en dernier) et un oracle sur
ce que disent les cartes de blocage d'une passe (`_block_cards_true`, jugé sur le monde et le
journal du faux Azure), carte réseau par carte réseau, sur celles que la carte nomme (toutes celles
de la VM si elle n'en nomme aucune) : « reposé une fois » ou « reste bloquée » → l'attaquant
n'atteint pas ces cartes ; « n'est plus bloquée » → jamais d'une carte que notre périmètre, intact
sur son subnet, coupe seul — le NSG du subnet seul, sans nos autres deny, les règles qu'un tiers a
retournées gardées (une isolation, ou le NSG propre d'une carte qui ferme aussi le port, ne comptent
pas pour le périmètre : le modèle de préséance du code, un NSG à la fois ; trouvé par la machine,
graine 42 à 2 000) ; seule exemption, une carte d'escalade quand la même passe a écrit ce périmètre
(le journal le dit) pour l'entrée d'une autre VM — dite avant l'écriture, elle était vraie (graine
322 à 2 000) ; une carte de repose, écrite après sa propre relecture, n'en a pas. Sur `main`, la
machine seule fait tomber l'oracle aux graines 1, 322 et 1234 (500 séquences), sur les deux formes
du constat. **Le tirage `data_subnet`** fait passer les mondes où les deux cartes de Db--01 partagent
un subnet d'environ 100 % à environ 50 % (`st.one_of(st.none(), …)`), et, tiré en dernier mais
ajouté au flux d'octets, il décale les exemples que `GLORFINDEL_INVARIANT_DB` rejoue : une séquence
mémorisée avant RB1 rejoue une autre séquence.

**La relecture 5.5 de RB1 : I3 de `block_perimeter`, et une écriture échouée.** Le premier correctif
avait borné le contrôle de préséance d'un blocage de périmètre (I3 de `block_perimeter`) aux cartes
du subnet du périmètre, pour toutes les VM. La relecture l'a défait sur une copie : la machine
échoue en 5 min (graine 1, 300 séquences), réduite à `build(subnet_nsg=[], data_subnet=[])` puis
`block_perimeter(Db--01)` — « perimeter block said blocked, … reaches Db--01 ». Le borner cachait un
vrai défaut, qui ouvrait une carte : `block` de Db--01 sur ses deux subnets, puis
`block_perimeter(replace=True)` — la promotion retirait les placements des **deux** cartes, alors
que le périmètre ne couvre que le subnet de la carte primaire ; db-nic-1 ouverte, `blocked` dit,
`verify_block_ip` vrai (une entrée de périmètre seul ne lisait que sa paire), aucune carte. Sans
promotion, `blocked` aussi, la seconde carte ouverte. **Correctif** (`blocks.py`, `perimeter.py`,
`unblock.py`) : la promotion garde les placements des cartes hors du subnet du périmètre (et de
toutes, si les cartes ne se lisent pas) ; un blocage de périmètre nomme les cartes qu'il ne couvre
et que rien ne bloque (`uncovered_nics`, statut `blocked_partial`, ou `nics_unread`) ; la
vérification d'une entrée de périmètre seul lit ces cartes — fausse, la réaffirmation le dit sur sa
carte (« n'est plus bloquée sur db-nic-1 »). **Le test** : pour la VM visée, I3 garde toutes ses
cartes — sauf celles qu'elle nomme non couvertes, que le test vérifie hors du subnet (sa propre
connaissance) ; pour les autres VM du subnet, leurs cartes derrière le périmètre ; I3 sur
`verify_block_ip` couvre toute entrée, de périmètre seul comprise. Second cas de la relecture : une
entrée fusionnée sur web2, sa règle propre retournée, le NSG du subnet illisible (403), en
`non_disruptive` — la repose du périmètre échoue, celle de la VM réussit, et la relecture disait
vrai, l'état `unknown` de la paire de périmètre compté nulle part : « reposé une fois », l'erreur
avalée. Maintenant une écriture échouée n'est jamais « reposé » (`partial`, l'erreur dans la carte),
et une paire de périmètre illisible rend la vérification inconnue. Séquences figées
`test_a_perimeter_block_never_says_blocked_with_a_nic_left_open` (celle de la relecture),
`test_a_promotion_keeps_the_block_of_a_nic_the_perimeter_doesnt_cover`,
`test_a_perimeter_block_alone_is_verified_on_every_nic`,
`test_a_perimeter_block_whose_nics_cant_be_read_takes_no_block_off`,
`test_a_write_that_failed_is_never_said_put_back` (toutes échouent sur `main`) et un test de
`test_reassert.py` ; mutants M1635–M1640. Sur ce correctif, la machine a encore trouvé (graine 777
à 500) une carte hors du périmètre jugée bloquée sur la foi de l'état : son blocage enregistré,
ses règles retirées depuis (un `terraform apply`), `blocked` dit. Ce qui la bloque est relu sur
Azure (`verify_block_ip`) ; séquence `test_a_perimeter_block_reads_the_other_nics_own_block_on_azure`,
mutant M1641.

**Seconde relecture : une dérive qui n'existait pas.** Introduite par la reprise : après
`block(Db--01)` puis `block_perimeter(Db--01, replace=True)` sur deux subnets, l'entrée ne garde
que le placement de db-nic-1 ; la vérification lisait db-nic-0, absente des placements, comme une
carte ajoutée depuis aux règles manquantes (`held_missing`). En `human_only`, « a disparu d'Azure
en partie (db-nic-0) » — c'est la promotion qui l'avait retirée ; ailleurs, les règles de la VM
réécrites sur db-nic-0, la promotion défaite, « reposé une fois », et `reasserted_at` posé : la
vraie dérive suivante escaladée sans être reposée. **Correctif** (`perimeter.py`,
`_left_to_perimeter`) : une carte d'une entrée fusionnée sans placement, derrière la paire de
périmètre de l'entrée sur un NSG qui la gouverne, et que cette paire tient, est couverte par
conception ; le périmètre retourné, elle est ouverte. Et un périmètre seul sur une VM dont une carte
est sur un autre subnet ne dit plus « a disparu — l'IP n'est plus bloquée sur db-nic-1 » d'une carte
jamais bloquée, et ne réécrit plus le périmètre pour rien : « ne couvre pas db-nic-1 … non couverte
depuis le blocage (autre subnet) — bloquer aussi la VM (scope vm) », une fois, sans écriture. **La
machine** gagne un oracle (aucun retiré ni restreint) : une suite de blocages et de promotions
réussis, sans faute ni rien d'autre qui touche le monde entre eux (le journal du faux Azure et une
image du monde à la fin de chacun), puis une passe — une entrée dont toutes les règles nommées avant
la passe sont des écritures de cette suite n'a aucune carte « disparu »
(`_no_drift_on_untouched`). Séquences `test_a_promotion_is_no_drift_for_the_next_pass` (les deux
modes : l'oracle les fait tomber sur le code d'avant), `test_a_promotion_leaves_the_next_pass_silent_and_writes_nothing`,
`test_a_nic_left_to_a_perimeter_someone_turned_is_open` ; mutants M1642–M1644.

**Troisième relecture : un acquittement qui faisait taire la suite.** La carte « ne couvre pas »
posait `drift_alerted_at`, que seule une vérification vraie efface — jamais, pour cette entrée.
Acquittée, puis la paire de périmètre supprimée par un tiers : chaque passe s'arrêtait sur le
marqueur, le périmètre (l'IP coupée pour tout le subnet) ni reposé ni dit ; une régression de RB1
(sur la base, ce blocage se vérifiait vrai, sa disparition reposée ou dite). **Correctif** : la
carte a son propre marqueur, `uncovered_said` (l'ensemble des cartes non couvertes, redite s'il
change), et la paire lue entière, un épisode de dérive d'avant est clos (`drift_alerted_at`
effacé) ; une disparition ultérieure suit le chemin normal. **La machine** gagne une règle,
`operator_acknowledges` : l'opérateur acquitte une carte de blocage en attente de la réaffirmation,
tirée au hasard — les cartes de blocage seulement : les autres (quarantaine, orphelines,
contournement) restent dites par conception une fois acquittées, et leurs oracles comptent les
cartes en attente. L1 tient une carte de dérive acquittée pour dite, pour son épisode (tant que
Glorfindel n'a réécrit aucune règle du blocage depuis), comme le code le veut. Stable : 500 séquences
vertes sur huit graines (1, 42, 203, 322, 777, 1234, 2718, 8675), et 2 000 sur 322 ; sur le code
d'avant, quatre graines à 500 n'atteignent pas la séquence (il y faut un périmètre seul sur Db--01,
sa carte acquittée, la paire supprimée, une passe) — elle reste aux séquences figées
`test_a_perimeter_gone_after_its_uncovered_card_is_acknowledged_is_put_back_or_said` (les deux
modes, et une seconde disparition après la repose) et
`test_an_uncovered_card_is_said_again_when_the_uncovered_nics_change`, qui échouent sur le code
d'avant ; mutants M1645–M1647.

**Quatrième relecture : ce qui empire après un acquittement.** L'assouplissement de L1 (une carte
de dérive acquittée vaut dite tant que Glorfindel n'a réécrit aucune règle du blocage) laissait
passer un vrai silence, introduit par RB1. Une entrée fusionnée sur web2, ses règles propres
passées en allow : en `human_only`, « … l'IP reste bloquée sur web-nic par la règle de périmètre »
— vrai alors ; acquittée, puis la paire de périmètre supprimée par un tiers : `drift_alerted_at`
encore posé (l'entrée jamais relue entière), chaque passe muette, l'attaquant sur web2. Sur la
base, la carte disait « n'est plus bloquée », que rien ne contredisait ensuite. **Correctif**
(`reassert.py`, `_situation`, `_worse`) : l'entrée garde ce que la carte a dit (`drift_said` :
les règles manquantes, les cartes tenues, ouvertes, inconnues, l'IP bloquée ou non) ; la carte
est redite quand c'est pire — une carte tenue devenue ouverte ou inconnue, une règle de plus qui
manque, l'IP plus bloquée ; pareil ou mieux, rien n'est redit (une carte par disparition). Une
entrée d'une version d'avant, sans ce qui a été dit, se tait comme avant. **L'oracle** : l'exemption
de L1 ne vaut que tant que les règles de l'entrée sur Azure, paire de périmètre comprise, sont
identiques à un instantané pris à l'acquittement ; pour une entrée fusionnée, `_block_vanished`
dit « disparu » quand toutes les règles de ses placements ont disparu (le critère d'avant) **ou**
quand sa paire de périmètre a disparu — deux conditions alternatives : les exiger toutes les deux,
comme la quatrième version, affaiblissait L1 (cinquième relecture). La règle `operator_acknowledges` tire son indice avant de lire les cartes
en attente, avec des bornes fixes : tiré parmi elles, il changeait d'une relecture à l'autre de la
même séquence (Hypothesis : « FlakyStrategyDefinition », graine 1). Séquences
`test_a_drift_card_acknowledged_is_said_again_only_when_it_worsens` (la paire supprimée : redite ;
rien, ou mieux : rien) et `test_the_machine_finds_a_perimeter_deleted_after_its_card_is_acknowledged`
(par les règles de la machine, L1) ; les deux cas « pire » échouent sur le code d'avant. Mutants
M1648 (jamais redite) et M1649 (redite à chaque passe) ; M900 et M902 suivent la ligne du marqueur.
M1646 n'est pas équivalent, contrairement à ce que j'avais écrit : quand les **mêmes** règles
disparaissent une seconde fois (périmètre seul sur Db--01 : « ne couvre pas », acquittée ; la paire
supprimée, « disparu », acquittée ; bloqué de nouveau, la paire revenue ; la paire supprimée encore),
rien ne la dit pire, et seul l'épisode clos la fait redire — avec M1646, le silence, web1 atteinte ;
séquence `test_the_same_perimeter_gone_twice_is_said_twice`, qui mesure M1646.

**Le déblocage d'une VM supprimée (RB1).** Ce qu'il laisse porte sa commande
(`az network nsg rule delete -g … --nsg-name … -n …`) et le dit redit tant que la règle reste — la
retirer met fin à l'`unblock_partial`, le déblocage suivant aboutit. L'entrée perdue, un blocage de
périmètre de l'IP (nom simple) qu'aucune entrée d'une autre VM n'enregistre n'était ni cherché ni
dit (`not_found`) : dit et laissé (il couvre tout un subnet). **Notre `-out` retourné en Inbound**
(`nsg.py`, `_pair_priorities`, d'avant I5R) : son numéro comptait comme libre, la règle entrante y
entrait en collision, Azure refusait, rien n'était reposé ; seule une règle à nous dans sa propre
direction libère le sien.

**Séquences figées** (`test_invariant_regressions.py`) : les séquences de RB1, relectures
comprises ; vingt cas échouent sur `main` pour la raison dite, les autres (un périmètre contourné
sur le port de la menace, un périmètre d'une autre VM au déblocage, l'entrée gardée) gardent des
mutants ; tests de `test_reassert.py`. Mutants M1620–M1649 attrapés par elles ; M1599 réaligné. Conséquence
voulue de la relecture après repose : un blocage tenu par la quarantaine dont les règles, sur le
NSG propre de la carte (hors de la carte jusqu'à la levée), ont disparu n'est plus dit « reposé » —
la repose écrit sur le NSG qui gouverne la carte, celles-là manquent toujours : `partial`, dit.

**Mesures de RB1** (code final, relecture comprise). Invariants : 500 séquences sur les graines 1,
777, 1234 et 2718, puis 2 000 sur 322 et 42, verts (avant la relecture, 500 sur 1, 11, 42, 99, 203,
322, 777, 1234 et 2 000 sur 42, 322, 1234). Les vingt-deux mutants M1620–M1641 sont attrapés par
leurs séquences figées (et `test_reassert.py`), M1590–M1599 aussi. Par la machine seule (mesuré
avant la relecture, 500 séquences, deux tours) : M1621, M1625 et M1634 à chaque tour, M1622 une
fois sur deux, M1627 jamais (tenu par `test_reassert.py`), les autres par les séquences figées
seulement — la relecture après repose suffit à rendre vraie la carte d'une repose incomplète
(M1620), c'est la séquence figée qui voit la règle de la VM restée retournée. Harnais avant/après
au même budget (60 séquences, deux tours, `--jobs 4`) sur les mutants des modules du chemin
d'isolation (blocage, déblocage, NSG, réseau, quarantaine, isolation, levée, vérification, état,
réaffirmation) : 138 avant (`main`), les mêmes et M1620–M1641 après ; attrapés à chaque tour,
113/138 avant, 112/138 après, 134/160 avec les nouveaux. Aucun perdu : M10 (un subnet illisible lu
« sans NSG »), 1/2 avant et 0/2 après à ce budget, remesuré — 1/6 avant, 4/6 après à 60 séquences,
2/2 des deux côtés à 500 ; M36 et M864 survivent des deux côtés. M761 et M831, dilués à 60
séquences depuis I5R : à 500, 2/2 avant comme après. Après la seconde relecture : M1620–M1644 et
M1590–M1599, 35/35 par leurs séquences figées ; invariants à 500 sur les graines 1, 777 et 2718,
puis 2 000 sur 322, verts ; harnais avant/après (60 séquences, deux tours) sur les mutants des
modules touchés (déblocage, périmètre, réaffirmation et ce qui en est sorti) : 32 attrapés à chaque
tour avant comme après, aucun perdu (M830, 1/2 avant, ne l'est plus qu'aux séquences figées), et
les vingt nouveaux à chaque tour. Après la troisième : M1620–M1647 et M1590–M1599, 38/38 par leurs
séquences figées ; M1645 par la machine seule, 0/2 à 500 (la séquence n'est pas tirée) ; invariants
à 500 sur huit graines et 2 000 sur 322, verts, la règle d'acquittement comprise ; harnais
avant/après (60 séquences, deux tours) sur les mutants du déblocage, du périmètre et de la
réaffirmation : 34 attrapés à chaque tour avant, 35 après, aucun perdu (M13 2/2 → 1/2, M19 et M830
attrapés à chaque tour après), les vingt-trois nouveaux à chaque tour. Après la quatrième :
M1620–M1649, M1590–M1599 et M900–M902, 42/42 par leurs séquences figées (M1646 mesuré depuis la cinquième relecture par sa propre séquence) ;
invariants à 500 sur les graines 1, 42, 777, 2718 verts, 2 000 sur 322 vert ; la graine 8675 à 500
tombe sur I4, un défaut **hors de RB1**, présent sur `main` (1996a49) : rejoué à l'identique sur la
base, figé en `xfail` strict (`test_a_block_written_again_after_an_ip_change_leaves_the_new_owner_of_the_old_address` :
api bloquée, sa règle entrante retournée en allow par un tiers, son IP changée, une nouvelle VM à
l'ancienne adresse, api bloquée de nouveau — l'opération change les flux de la nouvelle VM ; cause
supposée, non établie), pour un lot à part. Harnais avant/après (60 séquences, deux tours, mêmes
modules) : 33 attrapés à chaque tour avant comme après, aucun perdu, les nouveaux à chaque tour.

**I5Q (29/10, #327) : une réaffirmation qui ouvrait une VM après une adresse reprise.** Trouvée
par la quatrième relecture de RB1, graine 101 à 500 séquences (« I5: the reassertion opened flows
of …/rg-new/…/web », l'attaquant sur 22), présente sur `main` avant RB1. Réduite de 14 étapes à
quatre : `block` d'`api` (sa règle à 200), `block_turned_then_reasserted` (`both` : la règle de
périmètre à 210, puis celle d'`api` passée en allow par quelqu'un), `address_reused` (`api` isolée
par règles sur son NSG, supprimée, une nouvelle VM `rg-new/web` à son adresse et sur ce NSG), puis
la réaffirmation en `non_disruptive`. **Cause** (`providers/azure/sweep.py`, `find_orphan_rules`) :
le balayage des orphelines retirait l'isolation d'`api`, qui coupait la nouvelle VM — mais ce refus
était le dernier à tenir l'attaquant dehors : sur le NSG du subnet, notre règle retournée le laisse
passer avant le blocage de périmètre, et le NSG de la carte l'autorise sur 22. Le balayage ne lisait
que nos refus ; une de nos règles devenue autorisation ne comptait pas. Correctif
(`providers/azure/turned.py`, `_turned_allows`, `_turned_behind`) : un refus d'une carte disparue reste, « Gardée :
notre règle … retournée en autorisation … », quand une de nos règles (`glorfindel-iso-*`,
`glorfindel-block-*`) passée en allow, du même côté, visant l'adresse de la carte qu'il coupe ou
toutes (`*`, un préfixe qui la contient, une étiquette — lue comme la contenant), se tient sur un
NSG qui gouverne cette carte. La carte le dit ; remise en refus ou retirée, la règle retournée
libère le passage suivant, qui retire le refus. La VM reste coupée en attendant — jamais ouverte.

**La levée d'une VM supprimée, le même trou.** Une règle composée (`turned_then_address_reused` :
`block`, `block_turned_then_reasserted` et `address_reused` sur la même VM, puis la réaffirmation
hors faute, hors `human_only` plus souvent) rend l'état courant ; à 500 séquences, la graine 322 y a
trouvé la levée : « I4: an operation on …/rg-edge/…/api opened flows of …/rg-app2/…/api ». La
levée de la VM supprimée défait les placements de son état, ou cherche ses noms sur tous les NSG
(I7S) : elle retirait le même refus. Correctif (`release.py` ; `turned.py`, `_held_by_turned` sur
les placements, `_turned_guard` dans `_gone_vm_rules`) : le refus reste, `release_partial`, la
règle retournée nommée ; la levée suivante le retire une fois celle-ci remise. Une VM vivante qui
tient elle-même l'adresse n'est jamais retenue par sa propre règle retournée (ce qu'elle laisse
passer est le fait de quelqu'un, sur l'adresse de la VM : I1 le juge ainsi). Le déblocage d'une VM
supprimée retire avec ses refus ses propres règles retournées : rien n'y attend derrière.

**L'oracle.** I5 n'a pas bougé. La vivacité d'U1 (après le balayage en `non_disruptive`, plus
aucune VM coupée par une orpheline) contredisait I5 dans cet état : une orpheline gardée derrière
une règle retournée en est exemptée, lue du journal du test (`tampered`, la règle encore telle que
quelqu'un l'a laissée), jamais des cartes du code, et elle doit être dite avec ce qui la retient :
une carte en attente nomme une règle que le journal dit retournée derrière elle, et ne dit pas d'abord
de retirer le refus. **L'exemption est volontairement prudente, plus large que le seul conflit avec
I5** : le code garde le refus dès qu'une de nos règles retournée, du même côté, vise l'adresse sur un
NSG de la carte — sans évaluer si une sonde passerait (une règle retournée sur un autre port, un NSG
de carte sans autorisation : le retrait n'ouvrirait rien, le refus reste quand même, dit), et
l'oracle l'exempte de même. Borner l'exemption aux retraits qui ouvriraient vraiment un flux absent
de la conception de la VM demanderait au code d'évaluer les NSG comme Azure ; une VM coupée à tort,
dite, plutôt qu'ouverte. Au démontage, l'opérateur remet les règles
retournées que de tels refus retiennent, comme la carte le demande, avant les levées, et après chacune (I7b) ; I7 et U1
restent entiers ensuite. Séquences figées : `test_the_sequence_the_machine_found_on_i5_after_an_address_reused`
(la graine réduite), `test_an_orphan_deny_behind_a_turned_rule_stays_said_then_goes` (la règle de
la VM ou celle du périmètre), `test_a_deleted_vms_deny_behind_a_turned_rule_stays_with_its_release`
(placements, ou état perdu), `test_a_live_vms_release_is_not_held_by_its_own_turned_rule`, et dans
`test_orphan_sweep.py` les adresses (`*`, un préfixe, une étiquette, une autre adresse). Mutants
M1730–M1736, attrapés à chaque tour ; par la machine seule à 500 séquences, M1730 et M1734 1/3
(M1730 0/6 avant la règle composée).

**La carte partagée.** Après la reprise de RB1, la graine 101 à 500 a trouvé la suite : « U1: the
orphan rule glorfindel-iso-web-… kept behind a rule turned into an allow, cutting […/batch], not
said ». Les refus entrant et sortant de la VM supprimée coupent la même VM : dits en `human_only`,
ils partagent une carte (le magasin fusionne par VM). Passée en `non_disruptive`, la passe retire
le sortant (la règle retournée est entrante) et résolvait la carte, que l'entrant, gardé, partageait :
le refus restait, plus dit. Correctif (`orphans.py`) : une carte qu'une orpheline encore suivie
partage reste ouverte. Test `test_a_card_two_rules_share_stays_open_while_one_stands` ; M1737
attrapé.

**La relecture d'I5Q.** La séquence figée de la graine ne prouvait plus rien sur `main` : depuis
RB1, la réaffirmation lancée dans `block_turned_then_reasserted` en `non_disruptive` remet la règle
retournée en refus, et l'état fautif n'est jamais atteint. L'étape 2 tourne maintenant en
`human_only` : la séquence tombe sur I5 avec `glorfindel/` de `56fc9f0`, passe sur la branche. Une
carte dite avant le retournement (en `human_only`, ou partagée avec l'autre refus de la VM) n'était
jamais réécrite : elle disait encore de retirer le refus (`az network nsg rule delete`), seul pas
proposé, ce qui ouvrirait la VM. Correctif (`orphans.py`) : la carte d'un refus gardé qui ne nomme
pas la règle retournée est fermée et réécrite, les refus qu'elle couvrait dits de nouveau, les gardés
d'abord ; son premier pas dit de remettre la règle en refus (`az network nsg rule update …
--access Deny`), le retrait seulement après. La liste des NSG peut dater d'un passage : juste avant
le retrait, `remove_orphan_rule` relit par leur id les NSG qui gouvernent la carte coupée (le sien
et celui du subnet) et rejoue la garde ; une lecture refusée garde la règle. La levée d'une VM ne
consulte plus la garde pour un placement dont la carte vit encore quand la liste des NSG est
refusée : sa propre adresse, rien d'une autre VM n'y attend. Tests
`test_a_card_said_before_the_turn_is_replaced_by_one_naming_it` (le second passage en `human_only`
ou en `non_disruptive`, la carte partagée par les deux refus), `test_a_rule_turned_after_the_listing_stops_the_removal`,
`test_a_live_vms_release_is_not_held_by_its_own_turned_rule[refused]` ; mutants M1738–M1743.
L'oracle resserré a aussitôt trouvé deux suites (graine 31337 à 500) : les deux refus d'une VM
gardés derrière deux règles retournées différentes — la carte que le magasin fusionne par VM ne
nommait que la première ; et le nom de la règle de périmètre commence celui de chaque règle de VM de
son IP — lu comme une sous-chaîne, une carte ancienne qui disait de retirer une règle de VM passait
pour nommer le périmètre, et restait. La carte d'une VM nomme maintenant chaque règle retournée que
ses refus gardés attendent (« notre règle X (… », le nom entier) et les remet toutes en refus
d'abord ; l'oracle lit le nom entier. Séquence figée `test_a_card_names_the_turned_rule_by_its_whole_name`,
tests `test_the_card_of_a_vm_names_every_rule_its_kept_denies_wait_behind`,
`test_a_card_naming_a_vm_rule_of_the_ip_is_no_card_naming_the_perimeter` ; M1744, M1745. Mesures
après la relecture : M1730–M1745 attrapés à chaque tour ; invariants à 500 verts sur les graines
31337, 4242 et 9001 (la 101 rouge sur L2 seule), à 2 000 vert sur 322. Harnais au même budget
(60 séquences, deux tours) sur les modules touchés (`sweep.py`, `release.py`, `readers.py`,
`turned.py`, `orphans.py`), avant (`56fc9f0`) et après : 13/22 attrapés à chaque tour avant,
14/22 après (27/35 avec les nouveaux) ; aucun perdu — M12 (1/2 puis ses séquences figées seules)
et M33 (2/2 puis 1/2), remesurés sur quatre tours après : 2/4 et 3/4.

**La seconde relecture d'I5Q.** Un refus gardé nouveau, sans carte à lui, se fondait dans la carte
en attente de sa VM (celle d'une orpheline non gardée), dont le magasin garde la première raison :
l'opérateur ne voyait que le retrait d'un refus déjà parti, le refus gardé nommé nulle part pendant
une passe. La carte en attente de la VM est lue aussi, et remplacée si elle ne nomme pas tout le
groupe (`test_a_new_kept_deny_never_merges_into_a_stale_card_of_its_vm`, M1746). La levée d'une VM
vivante, la liste des NSG refusée, ne lâche son refus que si sa carte tient encore toutes les
adresses qu'il vise (`test_a_live_vms_release_is_not_held_by_its_own_turned_rule[refused, address
moved]`, M1747). L'oracle d'U1 exige que la carte qui nomme la règle retournée porte sur une VM que
le refus coupe, ou sur son NSG. Après la reprise d'I4A, une seule règle dit si une adresse est
visée : `nsg._takes_in` d'I4A (plus précis sur les valeurs entourées d'espaces) remplace celui
d'I5Q, et le `takes_in` de l'oracle s'y aligne ; M1732 le suit.
La graine 322 à 2 000, après I4A, a trouvé trois échecs. Un est d'I5Q : la levée d'une VM vivante
dont l'IP a changé garde son refus sur l'ancienne adresse, que la règle composée d'I4A donne à une
nouvelle VM, une règle retournée derrière (`release_partial`, voulu) ; l'opérateur du démontage ne
remettait que ce que retiennent les refus des VM supprimées — il remet maintenant ce que retient tout
refus des nôtres sur l'adresse d'une autre carte (`_cutting_others`), puis I7 tient
(`test_a_live_vm_whose_deny_waits_before_a_turned_rule_is_released_once_it_is_put_back`). Les deux
autres échouent aussi avec `glorfindel/` de `20cb5b5` (I4A), de la famille qu'I4A a laissée ouverte
(une IP changée) : une isolation réaffirmée sous ses noms quitte l'ancienne adresse où attend une règle
retournée (I5), et une levée interrompue ouvre la nouvelle VM (I4) — figées en `xfail` strict
(`test_a_reasserted_isolation_moves_off_the_old_address_a_turned_rule_waits_behind`,
`test_an_interrupted_release_after_an_ip_change_opens_the_new_owner`), pour la suite d'I4A.

**Trouvé en chemin, hors d'I5Q : L2.** La même graine tombe ensuite sur L2 (« the quarantine NSG
…/rg-sec/…/nsg-glorfindel-quarantine-westeurope was altered, holds […/api-nic-5]; the
reassertion neither put it back nor said so ») : réduite à 14 étapes écrites avec les règles de
`main`, elle échoue de même avec `glorfindel/` de `171a242` (RB1) et de `b83cb92` (avant RB1).
La configuration est lisible à chaque étape. Cause (établie par la relecture d'I5Q,
`reassert_quarantine._report_altered_quarantines`) : un accès forensique change le diff du NSG, la
carte du nouveau changement est écrite mais pas `quarantine_alerts.json` (disque plein), qui garde
l'identifiant de l'ancien ; l'accès retiré, le diff revient à l'ancien changement, lu « déjà dit ou
acquitté » — aucune carte, le NSG toujours vidé. Figée en `xfail` strict
(`test_an_altered_quarantine_stays_said_when_its_change_comes_back`) pour le lot L2Q (#331). La graine 101 à 500 reste rouge sur L2 jusqu'à lui (levé par L2Q, ci-dessous).

**Mesures d'I5Q.** Avant la reprise de RB1 : invariants à 500 séquences sur les graines 101, 202,
322, 1, 42 et 777, puis 2 000 sur 101, 322 et 42, verts. Sur le code final (RB1 et la 0.4.6 repris) :
la séquence du relecteur (graine 101, 14 étapes) passe, et tombe toujours sur I5 avec `glorfindel/`
de `b83cb92` ; à 500 séquences, verts sur les graines 202, 322, 1, 42, 777 et 2718, la 101 rouge sur L2 seule (ci-dessus) ; à 2 000, verts sur 322, 42 et 777. Au même budget (60 séquences,
deux tours, `--jobs 4`), les 80 mutants mesurables par la machine de `providers/azure/`, de
`response/`, de la réaffirmation et des orphelines, avant (`b83cb92`) et après (avant la reprise de
RB1) : 51/80 attrapés à chaque tour avant, 50/80 après (57/87 avec M1730–M1736). Aucun perdu : M19
et M26, attrapés par la machine avant, ne l'étaient plus que par leurs séquences figées après ;
remesurés sur quatre tours, 2/4 puis 1/4 (M19), 2/4 puis 2/4 (M26), et 2/2 chacun à 500 après. M02,
M04, M14, M18, M20, M32, M34, M830 et M831 gagnent un tour ; M08, M09, M12 et M17 en perdent un
(remesurés sur quatre tours : entre 1/4 et 4/4 des deux côtés). À 500, le code d'avant tombe déjà,
sur une graine du moment, sur une autre propriété (« I4: … cut off … », hors de ce lot) : la mesure
d'avant à 500 n'a pas pu tourner.
**I4A (29–30/10, #328) : un blocage réécrit sur une adresse reprise.** Le défaut figé par RB1 en
`xfail` strict (graine 8675 à 500), présent sur `main` avant RB1. **Cause, établie** : api bloquée sur
le NSG de son subnet, sa règle entrante (`glorfindel-block-<ip>-api-api-nic-<empreinte>`) passée en
allow par un tiers ; l'IP d'api change, Azure donne l'ancienne à une nouvelle VM (la plus basse
libre) — l'allow retournée laisse maintenant l'attaquant joindre cette VM. api bloquée de nouveau
(`block`, ou la réaffirmation hors `human_only`) : `_block_ip_vm` (`providers/azure/blocks.py`)
écrivait sa paire sous les mêmes noms (`_put_deny_rule`, un `create_or_update`), pour la nouvelle
adresse d'api ; l'allow disparaissait, la nouvelle VM perdait les flux qu'elle lui ouvrait. Ce
n'est pas une ouverture : une action disruptive sur la mauvaise VM (I4).

**Correctif.** Avant d'écrire, le blocage lit la paire en place (`_plan_block`) ; une règle qui,
réécrite ou retirée, changerait les flux d'une autre VM est **laissée** (`_left_on_others`) : une
allow à notre nom dont une adresse n'est plus celle de la carte et qu'une autre carte tient (la
liste des cartes, une fois par blocage), ou dont on ne sait pas qui la tient (cartes illisibles,
une plage, une étiquette — jamais lu « personne », A0), ou `*` sur un NSG que d'autres partagent.
La paire va alors sous le **second nom** de la carte (`…-<carte>-b-<empreinte>`,
`_placement_rule_bases`) : même empreinte en fin de nom, la vérification sans état, le déblocage,
le reset, la VM supprimée et le balayage des orphelines la lisent comme la première. L'autre règle
de la première paire, à nous et ne visant aucune autre VM, est retirée une fois la paire posée
(elle coupait la nouvelle VM : la retirer ne rend que ce qu'elle coupait). L'ancienne adresse à
personne : réécrite comme avant (I7S). Ce qui est laissé est dit (`left_rules`, la commande qui
le retire) et gardé dans le placement ; la passe suivante le dit sur une carte `rule_left`, une
fois par ensemble (`left_said`), sans écrire.

**Trouvé par la machine sur le premier correctif** (sa nouvelle règle, graine 42 à 2 000, présent
sur `main` aussi, rejoué à la main sur 171a242) : web2 bloquée sur son NSG, sa règle sur le NSG du
subnet (un placement plus ancien) passée en allow ; batch créée sur le NSG de web2 à l'ancienne
adresse. Le blocage réécrit déplaçait **notre deny** vers la nouvelle adresse : l'allow retournée,
derrière lui, laissait l'attaquant joindre batch sur 22 — une ouverture. Notre deny sur une
adresse d'une autre VM est donc gardé aussi quand une règle du blocage de la carte, sur un NSG de
la carte, est passée en allow pour cette adresse (`_turned_behind`) ; ces NSG illisibles, il est
gardé (le garder n'ouvre rien). Même principe que I5Q pour la levée et le balayage (un deny qu'une
règle retournée attend derrière ne part pas).

**La relecture 5.5** a trouvé trois manques, corrigés : l'allow retournée qui attend derrière notre deny était cherchée par son adresse exacte — une plage (`10.0.0.0/16`) ou une étiquette (`VirtualNetwork`) lues « rien », le blocage ouvrait batch sur 22 (un inconnu lu « rien », A0) : `_takes_in` (`nsg.py`, la règle d'I5Q, à partager à la fusion) prend l'adresse, `*`, une plage qui la contient, et compte une étiquette ou une valeur illisible comme la prenant ; l'échec du retrait de la règle de la première paire était écrit où rien ne le lisait, `blocked` dit alors que notre deny `-out` restait sur l'adresse de la nouvelle VM — dit maintenant (`drop_failed`) ; la vérification sans état prenait la première paire présente par son nom — elle lit d'abord celle qui bloque la carte telle qu'elle est (deux deny de l'attaquant pour ses adresses), une allow avant la seconde paire n'est plus cachée. **Reste ouvert** (I4B, #333, avec le pendant de l'isolation) : le déblocage et le reset retirent une règle à l'empreinte de la carte quoi qu'elle soit devenue (`_nic_owns`) — l'allow retournée que le blocage laisse aussi : la VM qui a reçu l'ancienne adresse perd encore ces flux, au déblocage et non plus au blocage. La machine ne le voit pas : `unblock` et le reset jugent I4 sans les flux de l'attaquant (`perimeter=True`). Figé en `xfail` strict (`test_the_unblock_and_the_reset_leave_the_new_owner_of_the_old_address`, avec et sans re-blocage). « Personne » veut dire aucune carte de VM : une instance de VMSS qui tient l'adresse n'est pas vue (angle mort ancien).

**La machine** tire maintenant la séquence (`address_reused_under_a_turned_rule` : bloquer, une
règle du blocage retournée, l'IP changée, une VM créée à la plus basse adresse libre, bloquer de
nouveau ; I4 vérifié par `_block`). Aucune règle retirée ni restreinte, aucun oracle affaibli.
**Séquences figées** : la séquence de 8675 (plus `xfail`), l'adresse reprise dite sur une carte une
fois (redite après acquittement : non), l'adresse à personne réécrite, notre deny réécrit pour la
VM qu'il bloque, le détenteur inconnu, une plage, `*` sur un NSG partagé (le contournement dit), le
second nom trouvé sans état (vérification, déblocage — l'IP changée de nouveau —, reset), le deny
gardé quand une allow retournée attend derrière (NSG lisible ou non). **Hors du lot, figé en
`xfail` strict** : le pendant de l'isolation (même séquence, api isolée par règles puis réisolée —
la réisolation réécrit l'allow retournée par son nom, la nouvelle VM coupée), trouvé en sondant ce
lot.

**Mesures d'I4A.** `pytest` complet : 4 018 réussis, 7 sautés, 1 `xfail` ; `ruff` propre. Invariants :
500 séquences sur les graines 8675, 1, 777 et 2718, puis 2 000 sur 42 et 322, verts (sur le premier
correctif, 2 000 sur 42 tombait sur l'ouverture ci-dessus). Mutants M1755–M1769 (blocage,
déblocage, reset, réseau, réaffirmation) : 15/15 par leurs séquences figées, à chaque tour. Par la
machine seule : M1755 (la règle retournée réécrite) une graine sur deux à 500 (1 : I4 ; 2 : non),
M1768 (notre deny levé devant l'allow retournée) sur 42 à 2 000. Harnais avant/après (60 séquences,
deux tours, `--jobs 4`) sur les 144 mutants des modules touchés (blocage, déblocage, reset, levée,
réseau, réaffirmation, ses cartes) : 123 attrapés à chaque tour avant (171a242) comme après, et les
quinze nouveaux ; M1555 (le nom `-out` de la VM supprimée) réaligné sur la ligne réécrite.
Aucun perdu : M20 et M830, 2/2 avant et 1/2 après à ce budget, remesurés à 500 séquences — 2/2 des deux côtés ; M02, M16, M23, M24, M26 et M761 mieux après (bruit à 60).
Après la relecture : `pytest` complet 4 027 réussis, 7 sautés, 5 `xfail` (le pendant de
l'isolation, le déblocage et le reset après une adresse reprise) ; M1755–M1769 et M1920–M1923,
19/19 par leurs séquences figées à chaque tour ; invariants à 500 sur 8675 et 31337, puis 2 000
sur 42, verts.

**I4B (30/10, #333) : le déblocage, le reset, la levée et l'isolation, sur une adresse reprise.**
La suite d'I4A, relevée par sa relecture. **L'oracle d'abord** : au déblocage et au reset,
`perimeter=True` retirait tous les flux de l'attaquant des autres VM de la comparaison (un
déblocage peut lever un périmètre, qui les ouvre). Durci sans rien affaiblir : ces flux d'une
autre VM ne sont plus jamais retirés (`_attacker_never_cut`, sauf une VM en quarantaine, comme
`_only_sealed`), et ils ne s'ouvrent que derrière un périmètre réellement levé — une règle au nom
de l'IP seule retirée d'un NSG qui gouverne la VM, d'après le journal du faux
(`_perimeter_lifted_for`) — ou là où seule la règle restée d'une autre carte fermait ; de même dans
deux opérations à la fois. Sur `main`, 500 séquences : les graines 42 et 8675 tombent (« I4: an
operation on …/api cut off …/rg-app1/…/api », le déblocage), 1, 101, 322 et 31337 passent ; aucune
séquence n'a ouvert à tort.

**Causes et correctifs.** (1) **Le déblocage et le reset** (`xfail` d'I4A, quatre cas) retiraient
une règle à l'empreinte de la carte quoi qu'elle soit devenue (`_nic_owns`) : l'allow retournée
laissée par I4A, qui vise la VM ayant repris l'adresse, partait avec — cette VM perdait ce qu'elle
lui ouvrait. (2) **La garde d'I5Q** (`_turned_guard`) laissait partir une allow (`!= deny`). Une
seule garde maintenant pour toute suppression d'une de nos règles par son nom
(`turned._held_by_turned`) : une règle passée en allow qui vise une autre carte vivante qu'un de
ses NSG gouverne — son adresse, `*` sur un NSG d'autres cartes, une plage ou une étiquette (A0) —
reste (`_opens_another`), comme notre refus qu'une règle retournée attend derrière (I5Q). Le
déblocage (placements et balayage), le reset et le balayage de la levée la demandent, le premier
pour toute règle, les autres quand la règle vise autre chose que les adresses de la VM
(`_aims_elsewhere`) ; ce qui reste est dit (`unblock_partial`, `swept_partial`, `release_partial`).
(3) **L'isolation réécrite** (`xfail` ancien) : réisolée après le changement d'IP, elle réécrivait
par son nom l'allow retournée qui vise la nouvelle VM. (4) **La réaffirmation** (graine 322 à
2 000) et (5) **la levée interrompue** (même graine, 18 étapes — la cause, non établie par I5Q,
est l'isolation par laquelle l'étape commence, pas la levée) : l'isolation réécrite déplaçait notre
refus de l'ancienne adresse, où une règle de blocage de la VM, retournée, attendait derrière lui sur
le NSG du subnet — la nouvelle VM s'ouvrait. L'isolation fait maintenant comme le blocage d'I4A
(`_plan_isolation`) : elle lit sa paire, laisse ce que la garde garde (`left_rules`, `left_note`, la
carte de la réaffirmation), s'écrit sous le second nom de la carte (`…-b-<empreinte>`, lu par la
vérification, la levée et le reset) et retire l'autre paire. Les deux séquences de 322 échouaient
dans leur dernière étape ; elles reçoivent les tirages de la fin de l'étape, jamais atteinte avant.
(6) **Le quatrième point de la fiche** : la garde du blocage (`_turned_behind`, I4A) ne lisait que
les règles du blocage de la carte, sur ses NSG ; elle lit aussi toute règle retournée des nôtres sur
un NSG qui gouverne le détenteur de l'adresse (`_waits_for`) — une isolation retournée derrière notre
refus le laissait lever ; illisibles : gardé.

**Le septième cas, trouvé par la CI macOS** (graine au hasard, 500 séquences ; présent sur `main`
897cd21) : « I7: block rules of …/api left after unblock ». Rejoué à l'identique sur `main`, puis
instrumenté : la levée du démontage remet la carte d'api **nue** (son original, enregistré « aucun »
après que quelqu'un a retiré la quarantaine), et le déblocage, l'entrée du blocage perdue (un crash
après les écritures), ne regardait que les NSG que la carte porte — aucun : `not_found`, le blocage
resté sur `nsg-api-nic`. **Le code, pas la machine** : ses règles portent l'empreinte de la carte,
d'aucune autre ; le déblocage les cherche maintenant sur tous les NSG de l'abonnement quand la carte
n'a pas de NSG à elle que rien n'enregistre (`_unplaced_blocks`, comme pour une VM supprimée). La
séquence de 39 étapes, réduite à la main à 7, est figée
(`test_the_unblock_finds_the_block_of_a_nic_left_with_no_nsg_it_knows`, entrée perdue : rouge sur
`main` avec le même message ; entrée gardée : verte des deux côtés).

**Le démontage** : ce que les opérations gardent maintenant, l'opérateur le remet comme il était,
comme elles le disent — en plus des règles retournées que retiennent nos refus (I5Q), les règles
retournées qui visent une autre carte (`_turned_aimed_elsewhere`, la convention et le journal du
test, jamais les marques du code) — jusqu'à ce qu'il n'en reste aucune : remise, une allow redevient un refus des nôtres sur l'adresse d'une autre carte, qui peut à son tour retenir une autre règle retournée (graine 101 à 500 sur le code d'I4B, le trou de l'opérateur et non du code, figée : `test_a_turned_rule_put_back_may_hold_back_another_in_its_turn`). Aucune règle de la machine retirée ni restreinte.

**Limites de l'oracle, relevées par la relecture d'I4B** (réglées par I4C, ci-dessous) :
la machine ne vérifie pas que ce que le déblocage garde est **dit** — seules les séquences figées le
voient (`unblock_partial`, la règle nommée) ; et l'exemption « périmètre levé » (`_perimeter_lifted_for`)
exempte toute ouverture des flux de l'attaquant vers la VM dans l'opération, alors qu'elle pourrait
n'exempter que les flux que les règles de périmètre retirées fermaient.

**Après la relecture.** La garde de la recherche sur tous les NSG a sa séquence
(`test_the_search_on_every_nsg_keeps_a_turned_rule_aimed_at_the_vm_that_took_the_address`, rouge sur
`main`) et son mutant M1906 ; la séquence de la CI de la PR #342, rejouée tirage par tirage, est figée
(`test_the_sequence_of_pr_342_reasserts_without_opening_the_vm_at_the_old_address` : rouge sur `main`,
« I5: the reassertion opened flows of …/rg-app2/…/api » ; la seule qui attrape M1898 hors des siennes) ;
l'aperçu du reset demande la garde (`test_the_reset_preview_says_what_it_keeps`).

**Mesures d'I4B.** `pytest` complet : 4 143 réussis, 7 sautés, 1 `xfail` (L2, du lot L2Q) ; `ruff`
propre. Invariants : 500 séquences sur les graines 1, 42, 101, 322, 8675 et 31337, puis 2 000 sur 42,
322 et 8675, verts (101 à 500 tombait sur le trou de l'opérateur avant sa reprise). Mutants
M1890–M1905 : 16/16 par leurs séquences figées, à chaque tour (60 séquences, deux tours). Par la
machine seule, une graine au hasard à 500 : M1900 (les lecteurs aveugles au second nom de
l'isolation) ; M1890 (la garde qui laisse partir une allow) sur 42 et 8675 à 500 ; M1898
(l'isolation réécrite par-dessus) ni sur 322 ni sur 42 à 2 000 — ses séquences figées seulement.
Harnais avant/après (60 séquences, deux tours, `--jobs 4`) sur les 150 mutants des modules touchés
(déblocage, vérification du blocage, blocage, reset, levée, isolation, règles retournées,
réaffirmation) : 134 attrapés à chaque tour sur `main` 897cd21, 147/166 après (les seize nouveaux
compris). Deux perdus à la première mesure, rendus : M1345 (le tag d'une carte nue ignoré) et M1761
(le balayage du déblocage aveugle au second nom) — la recherche sur tous les NSG
(`_unplaced_blocks`) faisait le même travail par un autre chemin ; chacun a maintenant une séquence
où rien ne le remplace (la liste des NSG refusée ; la carte a un NSG à elle). M03 et M761, attrapés
avant et à moitié après à 60, remesurés à 500 : 2/2 des deux côtés ; M830 et M21 mieux après.

**L2Q (30/10, #331) : un changement de quarantaine qui revient, lu « déjà dit ».** Le défaut figé
par I5Q (graine 101 à 500, 14 étapes), présent avant RB1. **Cause, établie** (la relecture d'I5Q,
confirmée pas à pas) : la configuration est lisible à chaque étape. Étape 9, le NSG de quarantaine
est vidé, une carte dit le changement A et `quarantine_alerts.json` reçoit A ; étape 11, un accès
forensique ajouté change le diff (B) : la carte A est fermée, la carte B écrite, mais l'écriture de
`quarantine_alerts.json` échoue (la faute tirée, un disque plein) et le fichier garde A ; étape 12,
l'accès retiré, le diff redevient A ; étape 13, la passe ferme la carte B et lit A dans le fichier
comme « dit, ou acquitté » (`reassert_quarantine._report_altered_quarantines`) : aucune carte, le
NSG toujours vidé. « Redit à la passe suivante : plus bruyant, pas muet » ne tenait pas quand le
fichier garde un identifiant périmé et que le diff revient à l'ancien changement. Une
configuration illisible y mène aussi : elle cache l'accès forensique, le diff ne compte plus que nos
deny — celui de A.

**Correctif.** Un changement ne se tait que sur **le dernier mot de l'opérateur** : la dernière
carte de ce NSG (dans le magasin des escalades, dans son ordre) est celle de ce changement, fermée
par un humain. Les fermetures de Glorfindel portent maintenant une note (« a encore changé », ou
entier, vide, disparu), comme celles des contournements et des orphelines ; le fichier reste la
condition rapide, plus jamais la seule. Ce qui ferme mal est donc redit, jamais tu : un fichier
périmé, une carte B qu'on n'a pas pu écrire après la fermeture de A (le magasin refusé), un
acquittement de B quand le fichier a gardé A. Limite : une carte fermée par Glorfindel avant ce
correctif n'a pas de note et se lit comme acquittée — le comportement d'avant, pour celle-là
seulement.

**La machine** tire maintenant la séquence (`quarantine_change_comes_back` : la quarantaine
modifiée et dite, l'accès forensique qui change pendant une passe où **le disque se remplit** —
la faute `(n, "from-full")`, nouvelle : la n-ième écriture de l'état local et les suivantes
refusées, ce qui est écrit avant tient —, puis l'accès remis comme avant ou la configuration
illisible). Un disque plein pour toute la passe ne suffisait pas : la carte A ne se fermait pas,
rien ne bougeait. Aucune règle retirée ni restreinte, aucun oracle touché. **Séquences figées** :
celle de la graine 101 (plus `xfail`), et celle de la nouvelle règle, accès retiré et
configuration illisible.

**Mesures de L2Q.** `pytest` complet : 4 130 réussis, 7 sautés, 7 `xfail` ; `ruff` propre. Sur le
code de `main` (897cd21), échouent : la séquence de 101, les deux séquences de la nouvelle règle et
quatre tests de `tests/unit/test_reassert.py`. Invariants sur le correctif, avec la machine de
`main` : 500 séquences sur 101, 202, 322, 42 et 777, et 2 000 sur 322, verts ; avec la nouvelle
règle : 500 sur 101, 202, 322, 42, 777 et 1, puis 2 000 sur 101 et 322, verts. Mutants M1860–M1866
(le fichier seul, la note retirée, le changement ou le NSG de la dernière carte ignorés, la
première carte lue au lieu de la dernière, une fermeture de Glorfindel lue comme un acquittement) :
7/7 par leurs tests à chaque tour. Par la machine seule, M1860 (le fichier seul) : pas vu à 60
séquences (six graines), ni à 500 sans la nouvelle règle (graines 101, 1, 42, 777, 2718, 8675) ;
avec elle, à 500 sur les graines 1, 101 et 42. M836 réaligné sur la ligne réécrite. Harnais
avant/après (60 séquences, deux tours, `--jobs 4`) sur les 56 mutants de la réaffirmation, de ses
cartes, de la quarantaine et de `reassert_quarantine` : 50/56 attrapés à chaque tour avant (897cd21),
51/56 après, plus les sept nouveaux. Aucun perdu : M13 (2/2 avant, 0/2 après par la machine seule,
attrapé par ses séquences figées) remesuré sur quatre tours, 1/4 des deux côtés, et 2/2 des deux côtés
à 500 ; M09, M14 et M27, bruit à 60 (sur quatre tours : M09 4/4 puis 2/4, M14 3/4 puis 0/4, M27 3/4
puis 4/4), M09 et M14 2/2 des deux côtés à 500 ; M864 survit des deux côtés (déjà vrai avant). Dix
graines à 60 séquences, vertes sur `main` comme sur la branche. **Hors du lot** : à 2 000 séquences,
la graine 101 tombe sur `main` (897cd21) sur I5 et I4 (« an operation on …/rg-edge/…/api opened
flows of …/rg-app1/…/api », `address_reused_under_a_turned_rule` puis
`block_turned_then_reasserted`) — un blocage, une règle retournée, une adresse reprise : le terrain
d'I4B (#333), sans rapport avec la quarantaine.

**L2C (30/10, #343) : les autres cartes de la réaffirmation, lues « déjà dites » quand le changement
revient.** Relevé par la relecture de L2Q. Trois cartes de `glorfindel/reassert_cards.py` gardent
leur propre marque de ce qui a été dit : le contournement (`bypass_said` dans l'état de l'isolation
ou du blocage, V-16), l'état local illisible (`state_alerts.json`, SEC4b), les règles qu'un blocage a
laissées (`left_said`, I4A). **Cause, établie par les tests** (rouges sur `origin/main`) : la marque
s'écrit après la carte (L1F), mais une écriture qui échoue (disque plein) garde l'ancienne ; la
situation revenue à ce changement, la passe le lit « dit, ou acquitté » et se tait.
- Contournement : il tient de nouveau, la carte se ferme (avec sa note), la marque ne s'efface pas ;
  la même allow revient : aucune carte. Ou A dit, puis B (la carte A fermée, la carte B écrite, la
  marque restée sur A) ; retour à A : la passe s'arrêtait avant de fermer B, périmée — elle nomme une
  allow qui ne passe plus —, et une fois B fermée par l'opérateur, A n'était plus jamais dit.
- État illisible : le même jeu de fichiers de nouveau illisible, ou revenu à un jeu déjà dit : rien.
- Règles laissées : un autre jeu était fondu par le magasin des escalades (même ressource, action,
  type et adresse) dans la carte de l'ancien, qui le nommait encore ; le retour à l'ancien, la marque
  restée, se taisait.

**Correctif.** La règle de L2Q, partagée (`_last_word`) : un changement présent dans la marque ne se
tait que si sa carte attend, seule, ou si la dernière carte de la ressource (ses identifiants de
signal, dans l'ordre du magasin) est la sienne, fermée par un humain. Les fermetures de Glorfindel
portent une note — déjà vrai pour le contournement et l'état illisible ; pour les règles laissées,
un autre jeu ferme maintenant l'ancienne carte (« Autres règles laissées : une nouvelle carte les
dit »), comme une carte de contournement périmée. **Chaque `resolve()` sans note qui peut fermer ces
cartes est un chemin humain** : `glorfindel ack`, la console (acquittement, approbation), le bot
Discord, la TUI ; `reassert._alert` ne ferme que les cartes `verification_failed` de son
identifiant ; `readiness`, `posture` et `resolve_by_*` touchent d'autres types. Sur `main` déjà,
Glorfindel ne fermait aucune carte de ces trois types sans note (celles des règles laissées, jamais) :
la limite de L2Q (une carte fermée par Glorfindel sans note, lue comme acquittée) ne joue pas ici.

**La machine** tire la séquence (`said_then_back_after_a_full_disk`, sur le modèle de
`quarantine_change_comes_back`) : un contournement — une isolation par règles ou un blocage, puis la
règle du client placée avant notre deny élargie en allow de tout, contourné au jugement du test seul
(elle ouvre des flux de la VM, de l'attaquant pour un blocage, fermés sans elle) — ou un fichier
d'état illisible (celui d'aucune VM, retiré en fin de règle), dit ; puis il change pendant une passe
où le disque se remplit (la faute `(n, "from-full")` de L2Q), et revient tel quel. L'oracle, après
chaque passe sans faute : une carte de contournement en attente sur la VM (`review_bypass` ; pour un
blocage, de l'adresse de l'attaquant), ou une carte sur l'état local — L1 et L2 étendus à ces
cartes. Aucune règle retirée ni restreinte, aucun oracle affaibli. Limite de l'oracle : la carte
périmée du cas « A, B, A » est une carte de contournement en attente, elle le satisfait ; ce cas est
tenu par les tests unitaires (M1931).

L'oracle du contournement suit la définition de L1 (`_block_vanished`) : il laisse ce qu'une
opération tient (le journal du test, les marques `partial`, `unblock_failed` / `release_failed`,
`unblocking_at` / `releasing_at`). La graine 777 à 2 000 l'a montré : un déblocage échoué marque
l'entrée, un nouveau blocage entier la fusionne (`_save_block_state`, qui ne retire jamais la
marque) et la passe ne l'appelle plus jamais : ses règles disparues, `verify_block_ip` n'est pas
appelé, rien n'est dit. **C'est un défaut connu, présent sur `main`**, une marque d'opération périmée
— une autre famille que L2C —, routé vers un lot de suite et figé en `xfail` strict
(`test_reassert.py::test_a_block_written_again_after_a_failed_unblock_is_checked`) ; l'exemption de
l'oracle suit L1 en attendant. **Réglé par L1B** (#355, ci-dessous) : un blocage entier efface ces marques,
et l'exemption se lit dans le journal du test.

**La relecture de L2C : une disparition dite de nouveau après une acquittée.** La même famille, la
plus grave : une VM qui n'est plus isolée, en silence. L'isolation (ou le blocage) disparaît, une
carte le dit (`verification_failed`) et `drift_alerted_at` le marque ; l'opérateur l'acquitte —
dite pour son épisode, pas de nouveau tant qu'elle reste disparue. Une passe la relit en place, mais
la marque ne s'efface pas (disque plein) ; elle disparaît de nouveau : la marque lue « déjà dit »,
aucune carte. **Correctif** : une marque ne fait taire une disparition que si la dernière carte de
son alerte (son identifiant exact) attend, ou a été fermée par l'opérateur — les fermetures de
`reassert._alert` portent maintenant une note (les autres `resolve()` sans note de ces cartes sont
humains : `glorfindel ack`, la console, le bot, la TUI) —, et si **ce processus** a vu l'épisode
ouvert (`reassert_cards.episode`) : ouvert quand sa marque s'écrit après sa carte, fermé dès qu'une
passe relit les règles en place, avant toute écriture. Rien d'écrit ne peut porter ce qu'une
écriture refusée n'a pas écrit, et la mémoire est celle du processus du watch : **la seconde
relecture a choisi une reprise bruyante** (décision de Jonathan, 30/10) — d'abord, la mémoire
gardait les épisodes vus finis, et un redémarrage entre « remise en place, disque plein » et la
disparition suivante la faisait taire. Maintenant, au démarrage, chaque disparition acquittée et
toujours là est redite une fois (une carte nouvelle), puis se tait (mutant M2125). Hors de
`human_only`, ce premier passage **redit et retente une fois** la remise en place qui avait
échoué (décision de Jonathan, 30/10) : une écriture qui ferme, déjà permise par le mode, au plus
une fois par redémarrage (`test_after_a_restart_a_failed_reapplication_is_said_and_tried_once_more`).
Une écriture
d'état refusée sur une VM n'arrête plus la passe (`reassert_active`) et elle est dite : une entrée
`failed` du rapport de la passe, « état local non écrit », que la watch affiche (M2123, M2124) ;
la machine l'a montré à
500 séquences (graines 322 et 1), la passe coupée à la première VM ne voyait jamais la suivante
remise en place, sa marque restée, sa disparition suivante tue. Enfin, seule une tenue finissait
l'épisode : des règles remises mais contournées (une allow du client avant elles, dite sur sa propre
carte) le gardaient pour toujours, et la disparition suivante était tue (graine 322 à 500) ; les
règles revenues le finissent maintenant (`drift_over`). Et l'épisode se sait fini dès que la
vérification relit les règles, avant toute écriture de la VM : la première de sa passe (sa marque
de contournement retirée) refusée, il ne l'était jamais (graine 777 à 2 000). La machine le tire : la
branche « disparu » de `said_then_back_after_a_full_disk` (nos règles retirées par le test, dites,
acquittées, remises pendant le disque plein, retirées de nouveau ; l'oracle de L1 pour un blocage,
le même pour une isolation par règles), deux séquences figées. Mutants M1942–M1949. Les cartes de la
réaffirmation se lisent une fois par passe (`reassert_cards._history`, relue après chacune de ses
écritures), plus une fois par changement acquitté.

**Mesures de L2C.** `pytest` complet : 4 300 réussis, 7 sautés, 4 `xfail` (ci-dessous et dans `test_reassert.py`) ; `ruff` propre. Sur `origin/main` (ba657a0),
échouent huit des dix tests de `tests/unit/test_reassert.py` (les deux autres : le retour des règles
laissées, que le magasin masquait en fondant les cartes, rouge sous M1933 ; une carte acquittée lue
sur sa propre ressource, pour M1941) et les quatre séquences figées ; pour la relecture, sur la
branche avant son correctif, les quatre tests de la dérive (`-k "acknowledged_and_held_again or
closed_with_a_note or replaces_with_a_note"`) et ses deux séquences figées. La machine seule, sur
`main` avec la nouvelle règle : l'état illisible à 500 séquences sur les six graines essayées (101,
202, 322, 42, 777, 1) ; le contournement, avec la règle sans la branche de l'état illisible, sur les
graines 101 et 42 de quatre. Mutants M1930–M1941 : 12/12 par leurs tests à chaque tour ; par la
machine seule, M1930 (la marque seule pour un contournement) à 500 sur 322, 42 et 1 de six graines
(202, 777, 8675 non), M1932 (le fichier seul pour un état illisible) à 60 sur 202, 322 et 777 de
six. Mutants de la relecture M1942–M1949 : 8/8 par leurs tests à chaque tour ; M1942–M1945 aussi
par les deux séquences figées de la machine ; M1948 (`_last_word` lu sur toutes les cartes de règles
laissées) survivait, attrapé par le test à deux blocages. M1257, M1259, M1765, M902 et M1936
réalignés sur les lignes réécrites. Deux points de plus, trouvés par la branche « disparu » à 500
(sans mutant : la plage du lot est pleine, tenus par leurs tests, rouges sans eux) : la passe
coupée par une écriture refusée, et l'épisode gardé par des règles remises mais contournées.
Invariants sur le code de la première relecture : 500 séquences sur 202, 322, 42, 777 et 1, et
2 000 sur 202, 322, 777, 1 et 8675, verts (la 101 à 500 et la 42 à 2 000 : ci-dessous). Harnais
avant/après (60 séquences, deux tours, `--jobs 4`) sur les 51 mutants de `reassert.py`,
`reassert_cards.py` et `reassert_quarantine.py` : 50/51 attrapés à chaque tour avant (ba657a0),
50/51 après plus les douze nouveaux (62/63) ; M37 attrapé par ses seules séquences figées des deux
côtés ; aucun perdu. Après la relecture, sur les 71 (les 51 voisins et M1930–M1949) : 70/71, M37 de
même ; aucun perdu.
Invariants sur le code final (après la fusion de `main`, 0.4.8) : 500 séquences sur 42, 1, 202 et
101, et 2 000 sur 777 et 322, verts ; avant la fusion, 500 sur 42, 322, 777 et 1 et 2 000 sur 202,
et à 60 séquences douze graines fixées et dix au hasard, verts. Deux suites complètes lancées avec
une graine au hasard ont fait tomber `test_isolation_invariants` sur la branche « disparu » : la
seconde (graine 128987538955873571962454344647035300307) est l'épisode pas su fini avant la
première écriture, corrigé et rejoué vert ; la sortie de la première est perdue. Harnais sur les
mutants de la relecture, code final : 8/8, M902 de même ; M13 bruité à 60 (1/2), 2/2 à 500.

**Hors du lot : deux L1 anciens et un I5**, trouvés par ces runs ou leur relecture, présents sur
`origin/main` sans la règle de L2C ni sa faute, figés en `xfail` strict dans
`tests/unit/test_invariant_regressions.py`, pour un lot de suite.
- La graine 101 à 500 (`test_a_block_put_back_on_a_new_vm_stays_said_after_an_acknowledgement`) :
  un `api` nouveau reprend le NSG d'une ancienne isolation, bloqué sur son sous-réseau et pour
  lui-même, une règle retournée, une carte acquittée, un `terraform apply`, une adresse changée — le
  blocage disparu n'est ni reposé ni dit.
- La graine 42 à 2 000 (`test_a_merged_block_whose_perimeter_terraform_removed_is_said`) : un
  blocage de périmètre puis un blocage et une isolation sous une lecture du sous-réseau refusée
  (429), un `terraform apply` qui retire le périmètre — de même.
- **Leur cause, établie par la relecture** : un blocage fusionné (périmètre et VM) dont les règles
  de la VM sont là mais contournées par une allow du client ; `verify_block.py` range l'absence du
  périmètre dans `held_missing`, puis `if bypass:` renvoie `_block_bypassed`, qui laisse tomber ce
  `held_missing` : la passe ne voit que « contourné », jamais « disparu ». Pour la graine 101, la
  suppression du périmètre après l'acquittement n'est pas redite (`_worse` n'est jamais atteint).
  Ni l'un ni l'autre n'ouvre rien. **Réglés par I4C** (#344, 91dae76) : à la fusion de `main`, les
  deux séquences passent, leur `xfail` est retiré. Le même mécanisme vaut pour une isolation (graine 42 à 500, la
  branche « disparu ») : ses règles retirées sur une carte dont le NSG porte une allow lue avant
  notre deny, la vérification rend « contournée » sans les règles manquantes ; l'oracle de la
  branche compte la carte de contournement, en attendant le lot de suite. Cet assouplissement de
  `_gone_said` sera retiré avec L1B (#355) ; d'ici là, la séquence réduite (deux étapes) est
  figée en `xfail` strict avec la vérification d'avant, qui exige une carte `isolate_vm`
  (`test_an_isolation_gone_under_a_bypass_is_said_gone`). **Retiré par L1B** (ci-dessous), la
  séquence passe.
- La graine 1618 à 2 000 (`test_a_quarantine_put_back_never_opens_a_vm_given_a_turned_rules_address`),
  un **I5** (une ouverture) : Db--01 isolée deux fois en même temps,
  `address_reused_under_a_turned_rule` sur Db--01, puis notre NSG de quarantaine vidé, l'état perdu
  et la réaffirmation hors de `human_only` — elle ouvre db-nic-1 en entrée sur le port 22 (depuis
  10.9.9.9, 203.0.113.7 et 192.31.196.7). Cause non établie ici ; **réglée par I4D** (#356, ci-dessous).

**I4C (30/10, #344) : ce que le déblocage, le reset et la levée gardent est dit ; l'exemption
« périmètre levé » resserrée.** Les deux limites relevées par la relecture d'I4B, dans l'oracle
(A0 : il refuse plus, jamais moins ; aucune règle de la machine retirée ni restreinte).
(1) **Gardé = dit** (`_kept_said`). Une de nos règles nommée pour une carte de la VM, restée sur Azure
parce que la retirer changerait les flux d'une autre VM — retournée en allow et visant une autre carte
(`_turned_aimed_elsewhere`), ou notre refus sur l'adresse d'une autre carte qu'une règle retournée attend
derrière (`_behind_turned`) —, d'après la convention de nommage et le journal du test (`tampered`),
jamais les marques du code : le déblocage, le reset et la levée ne disent alors jamais `unblocked`
(ni `not_found`), `swept`, `released` ; sans panne, leur sortie la nomme, « gardée », quand elle est
là où l'opération regarde (un NSG qui gouverne une carte de la VM ; partout pour une VM supprimée,
cherchée sur tous les NSG). Pour deux opérations à la fois, le statut seul. Avant, I3 ne comptait au déblocage que les règles qui touchent
les adresses actuelles de la VM (`_block_rules_for`), et le reset lisait le monde sans les règles
retournées (`_world`) : une règle gardée en silence n'était vue que des séquences figées.
(2) **L'exemption resserrée** (`_lifted_alone`). Un périmètre levé dans l'opération sur un NSG d'une
autre VM n'exempte plus toute ouverture de ses flux de l'attaquant : seulement ceux que les règles de
périmètre retirées (le journal du faux : une suppression n'y est écrite que si la règle existait)
fermaient **seules** — ouverts dans une copie du monde d'avant l'opération (`world_before`, prise par
`_before`) une fois ces règles ôtées, fermés avec elles ; ce monde lu tel quel ou comme celui de la VM
(sans les règles bornées nommées pour d'autres cartes, leurs restes que la même opération peut
reprendre : `reopenable` ; la graine 25 à 400 sur la première version, une règle `-out` de la VM
débloquée visant l'adresse reprise). Un blocage propre de cette VM qui les fermait aussi les garde
fermés là, dans les deux lectures : son retrait à tort dans la même opération est vu
(`test_a_lifted_perimeter_and_a_leftover_both_taken_back`). (Remettre le périmètre
dans le monde « après », comme la fiche le proposait, ne le voyait pas : le périmètre remis ferme
aussi ce que le blocage retiré fermait.)
(3) **La machine atteint ces états** : `kept_at_the_lift` (une VM bloquée ou isolée par règles, une de
ses règles retournée en allow, l'IP de sa carte changée, une nouvelle VM à l'ancienne adresse, l'état
de la VM — l'isolation ou l'entrée du blocage — perdu ou non, puis le déblocage, le reset ou la levée,
sans panne ; isolée en quarantaine, elle n'a pas de règle à elle : bloquée à la place) et
`perimeter_lifted_beside_a_block` (une VM bloquée sur son subnet, une voisine bloquée pour elle-même,
puis la première débloquée). Les contrôles de l'oracle eux-mêmes, sur des sorties fabriquées :
`test_the_machine_refuses_a_rule_kept_unsaid` (déblocage, reset, levée),
`test_a_lifted_perimeter_exempts_only_what_it_alone_closed`.

**Ce qu'il a trouvé.** D'abord rien : sur `main` f2b4333, l'oracle durci seul puis avec ses deux
règles, 500 séquences sur les graines 1, 42, 101, 322, 8675 et 31337, puis 2 000 sur 42, 322 et 8675,
vertes — le code d'I4B dit ce qu'il garde. Puis, aux passages à vide du harnais et sur d'autres
graines, deux défauts anciens du code (corrigés ici, de la famille) et trois portées de l'oracle à
régler (réglées sans rien retirer à l'ancien oracle). **La nouvelle règle du périmètre, un défaut ancien
(L1)**, trouvé par le passage à vide du harnais (60 séquences, une graine au hasard ; 20 étapes, réduites
à la main à 6) : une VM dont l'entrée tient la paire de périmètre du subnet (RB1) et ses propres règles,
celles-ci présentes mais contournées (une allow du client à 150 avant elles) ; une voisine débloquée,
la paire (une pour le subnet) s'en va. La vérification ne rendait que le contournement (`shadowed_by`),
la disparition de la paire perdue (`held_missing` n'était rendu que d'un blocage vérifié) ; la
réaffirmation, ne trouvant rien de manquant, ne la reposait ni ne la disait : « L1: the block on
…/rg-new/…/web vanished from Azure; the reassertion neither put it back nor said so ». Corrigé : le
contournement porte ce qui manque (`verify_block.py`), la réaffirmation le lit comme manquant
(`_missing`) — elle repose, puis dit ce qui ne tient toujours pas. Figé :
`test_a_perimeter_lifted_by_a_neighbour_is_said_behind_a_bypass` (rouge sur `main` avec le même
message) ; mutants M1965 (le contournement sans ce qui manque) et M1966 (la réaffirmation aveugle à
`held_missing` à côté d'un contournement), 2/2 par la séquence figée ; par la machine seule, 0/3 à
500 (graines 1, 42, 8675) — l'état reste rare. **Le contrôle « dit », trop large d'abord** (la machine
à 500, une graine au hasard ; 24 étapes, réduites à 4) : la carte de web laissée nue, son NSG d'origine
inconnu de Glorfindel (état et tag perdus), la règle retournée gardée sur ce NSG — hors de la vue du
reset, qui dit `swept_partial` et la carte (« carte sans NSG, NSG d'origine inconnu : la remettre à la
main ») sans nommer la règle. Pas un défaut du code de ce lot : le point ouvert d'I4B (ni le reset ni
la levée ne cherchent sur tous les NSG pour une carte nue). Le contrôle du statut reste entier ; le nom
n'est exigé que là où l'opération regarde. Figé : `test_a_rule_kept_out_of_sight_is_never_a_success`.
De même pour la levée d'une VM supprimée (graine 555 à 500 ; 28 étapes, 5 restées) : sans état ni
carte qui la nomme, la règle retournée nommée pour sa carte ne peut lui être rattachée — le contrôle
ne lui demande que les règles que son état enregistrait, comme I3 juge cette levée
(`test_a_deleted_vms_release_answers_for_what_its_state_recorded` ; point ouvert : la levée d'une VM
supprimée n'a pas l'équivalent de `_unnamed_blocks`). **Un défaut ancien du chemin d'isolation (I4)**
(graine 7 à 500 ; 6 étapes, lues à la main ; rouge sur `main` f2b4333, la levée comme le reset) : une
isolation d'une ancienne version (son refus total à nom fixe sur le NSG propre d'api, l'état gardé),
api bloquée, sa règle retournée en allow, son IP changée, une nouvelle VM à l'ancienne adresse sur le
NSG d'api — coupée par ce refus total, la règle retournée attendant derrière lui. La levée d'api (le
chemin de l'état ancien ne demandait rien à la garde) et le reset le retiraient : l'attaquant joignait
la nouvelle VM sur 22 (« I4: an operation on …/rg-edge/…/api opened flows of …/rg-app1/…/api »).
Corrigé : les deux demandent la garde, qui compte toutes les cartes derrière le refus d'une isolation
sur `*` (`turned._cuts_all`, jamais un blocage : là, `*` est le périmètre) ; il reste, dit. Figé :
`test_an_older_isolations_deny_all_holding_back_a_turned_rule_stays` (levée, reset) ; mutants
M1967–M1969, 2/2 par la séquence figée.

**Mutants M1960–M1964**, par la machine seule (rien dans `TESTS`), 500 séquences, graines 1, 42 et
8675 : M1960 (une règle gardée n'est pas un échec : le déblocage dit `unblocked`) 3/3 ; M1961 (le
balayage du déblocage la compte retirée, le prototype de la relecture) 2/3 ; M1962 (le reset se tait,
`swept`) 3/3 ; M1963 (le balayage de la levée se tait) 2/3 ; M1964 (levant un périmètre, le déblocage
retire tous les blocages de l'IP sur son NSG, ceux des voisines avec) 3/3. Sur `main` (l'ancien oracle,
sans les deux règles) : 0/3 chacun. Avec les deux règles mais l'ancien oracle : M1960, M1961 et M1962
0/3 (le contrôle « dit » les attrape seul), M1963 2/3 (I3 de la levée, `_named_leftovers`, le voyait
déjà) ; M1964 0/3 sous l'ancienne exemption (le resserrement l'attrape seul). Le même silence aux placements du
déblocage ou de la levée n'est pas un mutant : leurs balayages retrouvent la règle, demandent la garde
et la disent — la sortie est la même (mesuré : 0/3 pour l'un et l'autre).

**Mesures d'I4C.** `pytest` complet : 4 157 réussis, 7 sautés, 1 `xfail` (L2, du lot L2Q) ; `ruff`
propre. Invariants sur l'arbre final : 500 séquences sur les graines 1, 7, 25, 35 à 45, 101, 322, 555,
8675 et 31337, puis 2 000 sur 42, 322 et 8675, verts. Harnais avant/après (60 séquences, deux tours,
`--jobs 4`) sur les 170 mutants des modules touchés (déblocage, vérification du blocage, blocage,
reset, levée, isolation, règles retournées, périmètre, réaffirmation) : 155/170 attrapés à chaque
tour sur `main` f2b4333, 155/170 après (hors les dix nouveaux). M13 mieux après ; M07, M830 et M26,
attrapés avant et à moitié ou pas après à 60, remesurés à 500 : 2/2 des deux côtés. Aucun perdu.

**Après la relecture d'I4C.** La levée qui garde le refus total d'une ancienne version réécrivait son
état avec `placements: []` : la levée suivante ne le lisait plus comme ancien, le refus total restait
« VM inconnue : laissée » pour toujours. L'état ancien reste ancien ; figé
(`test_an_older_isolations_kept_deny_all_goes_once_the_turned_rule_is_put_back`, M1970). L'opérateur
du démontage le masquait : il retire une règle à nom fixe sur un NSG partagé que l'état « ne nomme
pas » — lu dans l'état écrit par le code, que le défaut avait réécrit. Borne plus étroite proposée
(non appliquée ici) : « nommé » lu du journal du test (l'état ancien posé par `_legacy_isolation`,
jamais perdu par le test ni remplacé par une isolation de la VM depuis), ou un contrôle qu'une levée
partielle d'un état ancien le laisse ancien. `_cuts_all` sert aussi l'isolation réécrite et le
balayage de la levée : figé (`test_an_isolation_on_every_address_written_again_leaves_it_for_the_vm_behind`,
M1971).

**I4D (30/10, #356) : sous le second nom, un refus ne passe jamais derrière une allow.** L'I5 de la
graine 1618 à 2 000, figé en `xfail` par L2C. **Cause, établie** (la séquence rejouée pas à pas, le
monde vidé avant et après la passe) : ni la quarantaine vidée ni l'état perdu. Db--01 est isolée,
db-nic-1 par des règles sur le NSG de son subnet (sa politique refuse la quarantaine), à 100, devant
`allow-ssh` à 101. `address_reused_under_a_turned_rule` la bloque, retourne la règle `-out` du blocage
de db-nic-1, change l'adresse de la carte et donne l'ancienne à rg-new/api. La passe suivante trouve
l'isolation manquante pour la nouvelle adresse et la repose (`isolate_vm`). `_plan_isolation` lit la
première paire : sa règle `-out` retient la règle retournée qui vise api (I4B, `_held_by_turned`) —
l'isolation passe au second nom, au premier numéro libre, **102**, derrière `allow-ssh` ; la règle
entrante de la première paire, qui ne retient rien, est retirée (`drop`). La règle d'I5R
(`_pair_priorities` : une règle réécrite garde son numéro, jamais plus bas) ne valait que pour les noms
réécrits, pas pour une paire remplacée par l'autre : ce que le refus à 100 coupait, `allow-ssh` le
laissait passer (db-nic-1, 10.0.0.8, port 22, de toute source). Trois étapes suffisent : l'isolation,
`address_reused_under_a_turned_rule`, puis la réaffirmation hors de `human_only` — ou une isolation à la
main, que la machine ne voyait pas : une isolation contournée (`bypass`) n'était pas regardée.

**Correctif.** Un refus de l'autre paire qu'une allow suit, dans sa direction, avant le numéro de sa
remplaçante, reste (`nsg._allows_passed_by_its_replacement` : toute allow entre les deux numéros,
quoi qu'elle couvre — le garder n'ouvre rien, A0) et **est dit** : `left_rules` et `left_note` de
l'isolation (« passe avant allow-ssh ; la règle qui la remplace passe après (priorité 102) : la retirer
ouvrirait db-nic-1 »), donc la carte de la réaffirmation. Le blocage avait le même chemin
(`_plan_block`, I4A) : vu à la lecture, pas par la machine — ses allows du client (100 à 150, puis
1000 et plus) ne tombent jamais entre nos numéros de blocage (200 et plus) ; figé par un test, une
allow à 215 entre la paire à 210 et sa remplaçante à 220 : l'attaquant joignait la carte. Il garde et
dit de même (`kind: before_allow`, sa note, la carte `rule_left`). La nouvelle paire, derrière l'allow,
est dite contournée, comme avant : elle l'est, pour la nouvelle adresse. La levée et le déblocage
retirent les deux paires.

**La machine.** Aucune règle retirée ni restreinte, aucun oracle affaibli : deux contrôles de plus.
Une isolation, et un blocage, n'ouvrent jamais la VM sur laquelle ils agissent, contournés ou non,
sous faute ou non — sauf ce que seule la règle restée d'une autre carte fermait, comme pour la
réaffirmation (`_isolate`, `_block`). Avant, un résultat `bypass` n'était pas regardé.

**Mesures d'I4D.** `pytest` complet : 4 558 réussis, 7 sautés, 2 `xfail` ; `ruff` propre ;
`mutant_anchors.py` sans faute. Sur `origin/main` (d380df5), échouent : la séquence de la graine 1618
(« I5: the reassertion opened flows of …/Db--01 »), ses trois étapes, isolation à la main (« I5:
isolate_vm opened flows », le contrôle nouveau) comme réaffirmation, et les tests de ce qui est gardé
et dit (isolation, réaffirmation, blocage). Invariants sur le correctif : 500 séquences sur les graines
1, 42, 101, 322, 777, 1618, 8675 et 31337, puis 2 000 sur 1618, 322 et 42, verts. Mutants M2060–M2066
(les deux gardes retirées, le refus gardé tu ou mal dit, la garde lue dans la mauvaise direction ou
sur toutes) : 7/7 par leurs tests à chaque tour. Par la machine seule : M2060 0/3 à 500 (graines au
hasard), et pas à 2 000 sur la graine 1618 sur cet arbre — ses séquences figées seulement ; M2061
(le blocage) 1/3 au harnais à 500, 0/8 à 500 sur des graines fixées : non établi. Harnais avant/après
(60 séquences, graine Hypothesis fixée, `--jobs 4`) sur les 109 mutants de l'isolation, du blocage,
de `nsg.py`, des règles retournées, de la réaffirmation et de ses cartes : graine 42, 104/109 avant
(d380df5) et 104/109 après plus 7/7 nouveaux, les mêmes cinq non attrapés des deux côtés (M08, M13,
M37 et M831 par leurs séquences figées, M1645 survit) ; graine 101, 106/109 des deux côtés (M32 et
M37 par leurs séquences figées, M1645 survit), 7/7 nouveaux ; aucun perdu. La graine fixée : avec une graine
au hasard, le harnais sur `main` s'arrêtait deux fois sur le code non muté (ci-dessous).

**Trouvés par le passage à vide du harnais** sur `origin/main` (d380df5, 60 séquences, graine au
hasard), sans rapport avec le correctif, réglés ou routés par la relecture :
- **I7, une exemption de l'oracle qui manquait** (pas un défaut du code) : le refus total d'une
  ancienne version (`glorfindel-isolation-deny-all` sur nsg-web-nic) retourné en allow, une nouvelle VM
  sur ce NSG ; au démontage, la levée de web le garde, le dit (`release_partial`, « gardée : … vise * »)
  et demande qu'on le remette — l'opérateur du démontage ne remettait que les noms `glorfindel-iso-` et
  `glorfindel-block-`. Il remet maintenant aussi une règle d'une ancienne version, sa VM lue du journal
  du test (`legacy`), jamais de l'état du code (A0). Quatre étapes figées
  (`test_an_older_versions_turned_deny_all_put_back_by_the_operator_lets_the_release_go`, rouges avec
  l'ancien opérateur).
- **I3** : « the reassertion said 192.31.196.7 no longer blocked on …/Db--01 ([]); our perimeter block
  still cuts it off » — rien d'ouvert, ce qui est dit est faux. Le mécanisme de #366 (graine 1999 à 2 000),
  sur la branche où la carte ne nomme aucune carte réseau (`len(cut) < len(nics)`) : un second cas de
  #366, figé en `xfail` strict (`test_the_reassertion_says_unblocked_naming_no_nic_where_our_perimeter_still_cuts`).

**La relecture d'I4D.** Fermée dans les deux sens, le blocage compris (sondes garde ôtée, garde
posée). Quatre points, chacun son commit et son test rouge sans lui :
- **Un refus gardé seulement s'il tient une adresse actuelle de la carte** : les deux adresses de
  db-nic-1 changées (.7 et .8 devenues .20 et .21), api à .7, la règle entrante de la première paire, sur
  .7 et .8, était gardée — elle ne coupait plus rien de db-nic-1, mais api toujours, et sa note « la
  retirer ouvrirait db-nic-1 » était fausse. La garde lit maintenant le côté carte du refus (la
  destination en entrée, la source en sortie) : gardé seulement s'il prend une adresse actuelle de la
  carte (`_takes_in` : `*`, une étiquette ou une valeur illisible comptent, A0) ; sinon retiré comme avant
  (`test_an_isolation_whose_addresses_both_moved_takes_the_old_deny_off`, M2067). Un numéro illisible,
  du refus ou d'une allow, garde (M2068).
- **Le refus gardé dit la VM qu'il coupe** : les adresses qui ne sont plus celles de la carte, et qui les
  tient (`_also_cuts`, comme `drop_failed` d'I4A) — « il couvre aussi 10.0.0.7, à api, qu'il coupe » —
  dans le `why` de l'isolation, le champ `also` du blocage, sa note et la carte de la réaffirmation
  (M2069, M2070). Le nom est celui de la VM, sans son groupe, comme I4A.
- **La levée demande la garde avec les cartes de la VM** (graine 9001 à 2 000, I7) : `release.py`
  appelait `_held_by_turned` sans `mates` pour ses placements — ses deux autres appels les passent. Une
  règle retournée visant l'adresse qu'a prise depuis une autre carte de la **même** VM était gardée
  « pour une autre VM » : `release_partial` à chaque levée. Les cartes vivantes de la VM (`_own_nics`,
  partagé avec `older.py` ; pas celles des placements, qu'une levée partielle réduit). Trois étapes
  figées (`test_a_release_never_keeps_a_rule_for_another_nic_of_its_own_vm`), M2071 ; M1734 réancré.
- **L'exemption de l'oracle** pour la règle d'une ancienne version (ci-dessus, I7).
La réécriture en place de la première paire (l'alternative : la nouvelle adresse de la carte coupée à
100, api rendue) va à un lot de suite.

**La seconde relecture : une autre carte de la même VM.** Le resserrement de la première relecture
lisait les adresses de **cette** carte seulement : db-nic-1 passée de .7/.8 à .20/.21, api à .7, et
db-nic-0 — une carte de la **même** VM — à .8 ; un `apply` retire la paire de db-nic-0 sur son NSG et y
met une allow de tout à 100, le client une autre à 101 sur le NSG du subnet. Réisolée, la paire de
db-nic-1 passe au second nom à 102 ; la règle entrante de la première paire, à 100, sur .7 et .8, ne
tenait aucune adresse de db-nic-1 : retirée, db-nic-0 s'ouvrait sur 22 et 443 (« I5: isolate_vm opened
flows of …/Db--01 », la machine). La garde lit maintenant les adresses de **toutes** les cartes de la
VM (les cibles d'`isolate_vm` et de `_block_ip_vm`) ; la note dit la carte qu'elle ouvrirait et
« 10.0.0.8, à db-nic-0 de la même VM ». Le blocage a la même forme (n'y ouvrait rien, mesuré) : figé
aussi. `test_a_deny_on_an_address_another_nic_of_the_vm_took_stays`,
`test_a_block_deny_on_an_address_another_nic_of_the_vm_took_stays`, rouges sur 0570e4f ; mutants
M2072–M2074.

**Mesures de la relecture.** `pytest` complet : 4 575 réussis, 7 sautés, 5 `xfail` (6 avec le U1
ci-dessous) ; `ruff` propre ; `mutant_anchors.py` sans faute. Mutants M2060–M2071 et M1734 : 13/13 par
leurs tests, deux tours. Harnais avant/après sur les 42 mutants de la levée et d'`older.py` (60
séquences, graine 42) : 38/42 des deux côtés, les mêmes quatre (M07, M1963, M33 par leurs séquences
figées, M1552 survit). Invariants : 500 sur 42 et 2718, 2 000 sur 1618, verts ; 2 000 sur **9001** :
l'I7 réglé, la machine va plus loin et tombe sur un **U1 présent sur `main` 9f72a91** (« the orphan
rule glorfindel-iso-web-web-nic-8b70f2 kept behind a rule turned into an allow (…), cutting
[…/api]: no pending card names it ») — la carte d'orpheline de la posture, pas le chemin de
l'isolation ; cinq étapes figées en `xfail` strict
(`test_an_orphan_kept_behind_a_turned_rule_is_said`), pour #372 — levé par U1O (ci-dessous).

**I4E (30/10, #361) : une nouvelle isolation garde l'état ancien de la VM ; le démontage ne lit plus
l'état écrit par le code.** Trouvé par la seconde relecture d'I4C. **Le défaut, sur `main` 91dae76** :
api porte une isolation d'une ancienne version (son refus total à nom fixe sur nsg-api-nic, son état à
un seul NSG gardé) ; une nouvelle VM reçoit ce NSG ; api est isolée de nouveau — la paire nouvelle,
bornée à son adresse sur le NSG partagé maintenant. Le nouvel état était écrit par-dessus l'ancien
(`isolation.py`) : l'enregistrement perdu, `_legacy_claimed` ne rattachait plus le refus total à api,
et `_unattributable_fixed` le classait « isolation d'une ancienne version, VM inconnue : laissée » —
chaque levée `release_partial`, chaque reset `swept_partial`, api coupée pour toujours, et ce que
disait la levée faux. **Le correctif** : la nouvelle isolation, complète ou partielle, garde
l'enregistrement sous `legacy` (`response/legacy_state.py`, `_kept_legacy`) ; tous ceux qui lisaient
l'état ancien le lisent là aussi (`_older_record`) : la levée retire la paire nouvelle **et** le refus
ancien (`providers/azure/older.py`, sorti de `release.py` qui touchait 500 lignes ; sous la garde
d'I4C, qui peut le garder et le dire — `legacy` reste alors dans l'état, et ne part qu'avec ses
règles), le reset aussi, `verify_release` le cherche, `_legacy_claimed` le rattache, le lecteur du
journal d'activité compte ses règles comme les nôtres. Un état ancien seul reste ancien (I4C).
`_legacy_claimed` quitte `state.py` (499 lignes) pour `legacy_state.py`. Figé :
`test_an_older_isolation_kept_through_a_new_one_goes_with_its_release` (levée et reset, isolation
complète et partielle : quatre cas, rouges sur `main` par leur comportement — `release_partial`,
`swept_partial`) et `test_an_older_record_kept_by_a_new_isolation_stays_while_its_deny_all_does` (le
monde du refus total d'I4C, api isolée de nouveau : la levée garde le refus et `legacy`, la
vérification le voit, la règle retournée remise, la levée suivante le retire ; rouge sur `main`).
Limite : un enregistrement déjà écrasé avant ce correctif ne revient pas — le reset dit « VM
inconnue », le refus est à retirer à la main ; depuis la relecture, le message (`_unattributable_fixed`) en donne la commande `az`, figé par `test_an_older_deny_all_no_record_names_says_how_to_take_it_off` (levée, reset, `verify_release`).

**Les deux bornes** (A0 : l'oracle refuse plus, jamais moins ; aucune règle retirée ni restreinte).
(1) **Le démontage** (`_recover_everything`) retirait une règle à nom fixe sur un NSG partagé quand
l'état « ne la nommait pas » — lu dans l'état écrit par le code, que le défaut avait réécrit : il
masquait le défaut. « Nommé » se lit maintenant dans le journal du test : `legacy_owned`, rempli par
`_legacy_isolation(keep_state=True)`, vidé par `_lose_state` (et par la perte de l'état au second
passage du démontage). (2) **L'oracle** : dans `_release`, si l'état d'avant n'a pas `placements` mais
a `rule_names` et que la levée dit `release_partial`, l'état d'après existe et reste sans
`placements` (le défaut de M1970). (3) **La machine atteint l'état** : `an_old_isolations_vm_isolated_again`
(la VM d'une isolation ancienne, son état gardé d'après le journal, une nouvelle VM sur ce NSG ou non,
la VM isolée de nouveau sous une panne tirée ou non, puis levée, levée deux fois, ou reset).

**Ce que les bornes ont fait tomber, sur `main` 91dae76.** Les deux bornes seules, 500 séquences :
les graines 1, 42, 7 et 31337 tombent sur « I7: …/rg-edge/…/api could not be released » (le refus
total « VM inconnue : laissée ») — le défaut, plus rien d'autre ; 322, 8675, 101 et 555 passent (la
relecture : 4 sur 4). Avec la nouvelle règle en plus, trois de ces quatre-là tombent aussi (101, 555,
8675 : web ou api « could not be released »). La borne (2) seule ne fait rien tomber. Aucune autre
séquence, aucun autre défaut.

**Mesures d'I4E.** `pytest` complet : 4 487 réussis, 7 sautés ; `ruff` propre ;
`scripts/mutant_anchors.py` : 0 défaut. Invariants sur le correctif avec les deux bornes : 500
séquences sur les graines 1, 7, 25, 42, 101, 322, 555, 8675 et 31337, puis 2 000 sur 42, 322 et 8675,
verts ; avec la nouvelle règle, 500 sur 1, 7, 42, 101, 322 et 8675, puis 2 000 sur 322 et 8675,
verts — à 2 000, la graine 42 tombe sur L1 (« the block on …/Db--01 vanished from Azure; the reassertion neither put it back nor said so » : un blocage, la VM en quarantaine, la quarantaine vidée, `quarantine_change_comes_back` ; aucune étape de l'état ancien ; rejouée pas à pas, la même sur `main` 91dae76, son code et sa machine) : un défaut ancien, hors du lot, routé vers un lot de suite (#363) ; figé en `xfail` strict (`test_a_block_beside_a_lifted_perimeter_vanishes_under_a_quarantine_change`, 25 règles), le job de nuit la gardant en mémoire. La relecture, à 2 000 (graine 1999), une autre : « I3: the reassertion said 192.31.196.7 no longer blocked on …/rg-edge/…/api (['api-nic']); our perimeter block still cuts it off » — aucune étape de l'état ancien, la même sur `main` 91dae76 : hors du lot, routée vers #366, figée en `xfail` strict (`test_the_reassertion_says_unblocked_where_our_perimeter_block_still_cuts`). **Mutants M2130–M2137** (l'enregistrement écrasé par l'isolation, par l'isolation partielle ;
`_legacy_claimed` aveugle à `legacy` ; une levée partielle qui le jette ; la levée, le reset,
`verify_release`, le lecteur du journal d'activité qui l'ignorent) : 8/8 par leurs séquences figées
(M2137 par `test_activity_logs.py`), à chaque tour. Par la machine seule (500 séquences, deux tours,
graines au hasard) : M2130, M2134 et M2135 2/2 avec les bornes seules ; avec la nouvelle règle, M2134
2/2, M2130 1/2, M2135 0/2 (la variance de deux tours) ; M2131 (l'isolation partielle), M2133 (la garde
qui tient l'ancien refus) et M2136 (la vérification) 0/2 — états rares, leurs séquences figées
seulement. **M1970 par la machine seule** : 0/2 avec les bornes, 1/2 avec la nouvelle règle (la
relecture l'avait vu attrapé par la borne (2) ; ici, pas à chaque tour). M22 et M1968 réancrés (le
chemin de l'état ancien est maintenant `older.py`, l'enregistrement lu par `_older_record`). Harnais
avant/après (60 séquences, deux tours, `--jobs 4`) sur les 122 mutants des modules touchés
(isolation, levée, vérification, reset, journal d'activité, état ; la machine sans la nouvelle règle) : 106/121 attrapés à chaque tour sur
`main` 91dae76, 109/121 après (hors les huit nouveaux, 8/8) — M20, M761, M1962 et M1963 mieux après ;
M07, attrapé avant et à moitié après à 60, remesuré à 500 : 2/2 des deux côtés. Aucun perdu. M36 et
M1552 survivent des deux côtés (déjà vrai avant).

**L1B (30/10, #355) : une disparition dite derrière un contournement, et après un déblocage
échoué.** Les deux cas que L2C avait figés en `xfail` strict (L1 : une dérive reste dite tant qu'elle
existe ; rien ne s'ouvrait, une alerte se taisait). **Causes, établies par les tests** (rouges sur
`origin/main` d380df5 avec l'oracle resserré).
(1) **Une isolation contournée cache sa disparition** (graine 42 à 500, la branche « disparu » de
`said_then_back_after_a_full_disk`). web isolée par règles : notre paire sur le NSG du sous-réseau
(une allow du client avant notre deny sur celui de la carte, `moved_from`), et une ancienne paire à
noms fixes (`_legacy_isolation`) sur le NSG de la carte, contournée par cette allow. Le test retire
notre paire ; `verify_isolation` trouve encore une paire (l'ancienne), la lit contournée et rend
`shadowed_by` seul — `_missing` faux, la réaffirmation ne repose ni ne dit rien. Le mécanisme qu'I4C
avait réglé pour un blocage (`held_missing` porté avec `shadowed_by`). **Correctif** : le contournement
porte ce qui manque (`missing_rules`, `_recorded_gone`) — les règles que les placements de l'état
enregistrent, absentes de la liste d'un NSG qui gouverne leur carte maintenant (une carte que notre
quarantaine tient exceptée) ; une liste ou un état illisible ne dit rien disparu. La réaffirmation le
lit comme une disparition : reposée une fois hors `human_only`, dite sinon, à côté de la carte du
contournement. **L'assouplissement de `_gone_said` (d3c2691) est retiré** : une carte de contournement
ne compte plus pour une isolation disparue — seule une carte `isolate_vm` de la réaffirmation (A0 :
l'oracle refuse plus). La séquence réduite passe, son `xfail` retiré
(`test_an_isolation_gone_under_a_bypass_is_said_gone`, complétée de la fin de la branche : remise
pendant le disque plein, retirée de nouveau, redite).
(2) **Un blocage écrit de nouveau après un déblocage échoué n'est plus vérifié** (graine 777 à
2 000, L2C). Un déblocage qui échoue (`unblock_failed`) ou qu'on coupe (`unblocking_at`) garde
l'entrée ; un nouveau blocage entier s'y fusionnait (`_save_block_state`) sans retirer ces marques, et
`_held_by_an_operation` sortait à chaque passe : ses règles disparues, rien n'était dit, ni disparition
ni contournement. **Correctif** : un blocage écrit en entier remplace le déblocage — ses marques
s'effacent, celle de la carte « interrompu » aussi (`stale_alerted_at` : sinon un déblocage coupé plus
tard se taisait) ; un blocage écrit en partie les garde (l'opération n'est pas finie, l'interruption
reste dite). Les autres chemins : une isolation entière réécrit son état sans `release_failed` ni
`releasing_at` (Azure et AWS) ; la levée et le reset ne posent ces marques que sur un échec, et les
effacent avec l'état sur un succès. `state.py` restait à 499 lignes (le commentaire de la fusion
resserré, rien découpé : I4E et I4D touchent le même fichier ; 481 après la fusion d'I4E). **L'exemption de l'oracle, resserrée**
(`_block_held`, partagée par L1 et le contrôle du contournement) : un déblocage tient le blocage tant
que le test l'a commencé sans le voir finir, ou que les marques `unblock_failed` / `unblocking_at`
sont là **et** que le test n'a pas vu le blocage écrit en entier depuis le dernier déblocage ou reset
(`reblocked`, son propre journal : `unblock_ip` et `sweep_vm_rules` du connecteur enveloppés le
vident) ; un blocage entier (`block`, `block_perimeter`, statut `blocked`, sans faute) finit aussi le
déblocage du journal, comme une isolation finit la levée qu'elle remplace (I9). L'exemption d'avant
contient la nouvelle : rien n'est relâché. Figées : `test_a_block_written_again_after_an_unblock_is_said_gone`
(déblocage échoué par un 429, coupé par un crash ; rouges sur l'arbre sans le correctif, « L1: the
block on …/web vanished »), `test_reassert.py` (`…_after_a_failed_unblock_is_checked`, son `xfail`
retiré ; `test_only_a_whole_block_supersedes_a_cut_off_unblock`).

**Mutants M2040–M2043.** M2040 (le contournement sans ce qui manque) : par sa séquence figée et
ses tests ; par la machine seule, 0/6 à 500 (graines 1, 42, 101, 322, 777, 8675) — l'état (une
ancienne paire contournée, la nôtre sur le sous-réseau) reste rare, comme M1965 d'I4C. M2041 (un
blocage entier garde les marques du déblocage, le défaut d'avant) : par ses séquences figées et ses
tests ; par la machine seule, 1/6 à 500 (graine 8675 : « L1: the block on …/rg-app2/…/web vanished »)
— avec l'oracle d'avant, qui suivait les marques, elle ne pouvait pas l'être. M2042 (une liste
illisible dite disparue) et M2043 (un blocage partiel efface l'interruption) : par leurs tests.

**Mesures de L1B.** `pytest` complet : 4 549 réussis, 7 sautés, 1 `xfail` (l'I5 de la graine
1618, hors du lot) ; `ruff` propre ; `scripts/mutant_anchors.py` sans faute. Invariants sur l'arbre
final : 500 séquences sur les graines 42, 777, 1, 322, 101 et 8675, puis 2 000 sur 42 et 777, verts.
La graine 8675 à 500 sur `origin/main` (le code d'avant, l'oracle d'avant) : verte — la même graine
fait tomber M2041 sous l'oracle resserré. Harnais avant/après (60 séquences, deux tours, `--jobs 4`)
sur les 112 mutants de la vérification (de l'isolation et du blocage), de la réaffirmation
(`reassert.py`, `reassert_cards.py`, `reassert_quarantine.py`) et de l'état : 103/112 attrapés à
chaque tour sur d380df5, 104/112 après, plus les quatre nouveaux (108/116). M34 mieux après ; M19 et
M21 bougent d'un tour à 60 (M19 de « séquences figées seules » à 1/2, M21 de 1/2 à « séquences figées
seules »), remesurés à 500 : M19 2/2 des deux côtés, M21 4/4 des deux côtés. M36 et M1645 survivent
des deux côtés, comme avant. Aucun perdu.

**Après la relecture de L1B.** (1) **Une isolation qui tient, dite « disparue ».** `_recorded_gone`
parcourait les placements de toutes les cartes, et `_merge_isolation_placements` garde ceux des
isolations d'avant, dont certains sont périmés exprès : une isolation posée sous le second nom de la
carte (`-b-`, I4B) puis de nouveau sous le premier (la réécriture retire `-b-`, son placement reste),
une allow passée devant — `-b-` était dit disparu ; ou une carte qui tient sur son NSG, un placement
périmé d'elle sur le NSG du sous-réseau vidé par un `terraform apply`, à côté d'une carte contournée.
Une fausse carte de dérive, et hors `human_only` une isolation reposée de trop, puis « une deuxième
fois ». Maintenant seules les cartes contournées répondent de ce qui manque, et un placement dont le
NSG porte un autre nom de la carte (le premier ou le second) est remplacé là, jamais dit disparu ; ses
propres noms ne le sautent pas (une direction retirée reste dite — la version d'abord essayée par la
relecture la sautait). L'ancienne paire à noms fixes de la graine 42 n'est pas un nom de la carte : elle
reste dite. Tests `test_glorfindel.py` (`…superseded_second_name…`, `…nic_that_holds…`,
`…one_direction_gone…`, les deux premiers rouges sans le correctif) ; mutants M2044–M2046.
(2) **Deux gardes de `_recorded_gone` sans test.** Un placement sur un NSG qui ne gouverne plus sa
carte, ses règles absentes, n'est jamais dit disparu (`…no_longer_governs_the_nic…`, M2047). L'exception
des cartes tenues par notre quarantaine est retirée : seules les cartes contournées arrivent là, et une
carte en quarantaine ne l'est jamais (rien à nous à comparer) — son mutant était équivalent.
(3) **Le journal `reblocked` vidé pour toutes les VM** à chaque déblocage ou reset : le déblocage d'une
autre VM rendait aux marques de web le pouvoir de tenir son blocage. Seule la VM de l'opération en sort
maintenant (son identifiant, `unblock_ip` et `sweep_vm_rules`) : l'oracle refuse plus (A0). Le contrôle de
l'oracle lui-même : `test_another_vms_unblock_never_lets_the_marks_hold_a_block_again` (les marques remises
à la main, comme avant L1B ; rouge avec le journal vidé pour toutes).
(4) **Deux échecs de `main` d380df5, hors du lot, figés en `xfail` strict** (réduits à la main, rejoués
rouges sur d380df5 avec le même message). La graine 1006 à 60 (29 étapes, 5 restées) : Db--01 bloquée et
isolée en quarantaine, le périmètre de web et une règle de Db--01 retournée, la levée de web coupée,
l'adresse de db-nic-0 changée et l'ancienne reprise — au démontage, « I7: block rules of …/Db--01 left
after unblock » (`test_a_blocks_rules_on_a_reused_address_go_with_the_unblock`, routé vers #368, avec
l'élagage des placements après un `unblock_partial`). Atteinte à 60 séquences, donc par la CI de toute PR.
**Réglée par U7D** (ci-dessous) : l'opérateur du démontage, pas le code.
La graine 31337 à 2 000 (15 étapes, 4 restées) : un blocage de web dont les règles sont retournées deux
fois, le rôle retiré, puis un contournement sous `nsg.get` toujours en 429 — « L1: the block of …/web is
bypassed by a customer allow ; the reassertion doesn't say so »
(`test_a_bypassed_block_is_said_while_its_nsg_cannot_be_read`, routé vers #369). **Réglée par L1C**
(ci-dessous) ; la lecture « sous `nsg.get` toujours en 429 » était fausse.

**L1C (30/10, #369) : un contournement dit quand une règle de sa paire a disparu ; un autre nom ne
remplace que s'il refuse.** Le cas figé par L1B (la graine 31337 à 2 000), et la réserve de sa relecture.
**Cause, établie par les tests** (rouges sur `origin/main` e75d527). Ni une lecture refusée, ni le
disque plein : la règle `said_then_back_after_a_full_disk` tire une faute (`nsg.get`, `always-429`) que
sa branche « contournement » n'emploie jamais (`vm, rid, _ = self._draw(data)`), et la séquence tombe
à la première passe, avant le disque plein. Le blocage de web sur le NSG du sous-réseau : sa règle
`-out` retournée puis partie (deux `block_turned_then_reasserted`), dite (une carte de dérive), le rôle
retiré (aucune écriture ne la repose) ; puis l'allow-https du client à 110, avant notre deny entrant à
210, élargie en allow de tout. `verify_block_ip` lisait la paire `absent` (`_block_pair_state`), la
rangeait dans ce qui manque et passait à la suivante : ce qui restait de la paire — un deny entrant en
place, une allow avant lui qui laisse passer la menace — n'était jamais lu, et la vérification ne
rendait que `missing_rules`. La réaffirmation (`say_bypass`, `_bypassing`) n'écrit une carte de
contournement que sur `shadowed_by` : aucune, tant que la règle manquait (L1). Le même retour perdait
aussi un contournement lu sur une autre carte de la VM dès qu'une carte avait perdu ses règles. Et le
même défaut pour une isolation (construit à la main, rouge sur e75d527) : son `-out` changé à la main
(une allow, un port, un protocole), la carte « non couverte » seule (`uncovered_nics`), sans lire le deny
entrant qui restait, contourné.
**Correctif.** `verify_block_ip` lit ce qui reste d'une demi-paire (`_half_bypassed` : le sens encore
en place, un deny du bloc de l'attaquant, et les allows avant lui ; pour un blocage, seulement ce qui
laisse passer la menace) et le rend en `shadowed_by` à côté de `missing_rules` — ces règles de la
demi-paire sont rangées comme disparues (`_lost`), le contournement d'une autre carte aussi porté par
le retour « manquant ». `verify_isolation` de même pour une carte non couverte (`_half_shadowed`). La
réaffirmation écrit les deux cartes : la dérive (reposée hors `human_only`, dite sinon) et le
contournement. **La réserve de la relecture de L1B** (`_recorded_gone`, `if present & others`) : un
autre nom de la carte ne remplace un placement sur un NSG que s'il y forme un refus — sa paire, les deux
deny qui coupent la carte (`_deny_isolates`) —, jamais une règle seulement présente. Le premier nom
retourné en allow (visant une autre adresse), l'isolation écrite sous `-b-`, une ancienne paire
contournée sur le NSG de la carte, la paire `-b-` retirée : la carte nommait le `-out` du premier nom
— la mauvaise règle —, ou, ce `-out` resté (un `drop_failed`), rien de disparu. La paire de son propre
nom, entière, n'a rien de disparu ; en partie, elle ne refuse pas : le filtre « autre nom » n'est plus
nécessaire.
**Figé** : `test_a_bypassed_block_is_said_while_a_rule_of_its_pair_is_gone` (la séquence de la graine,
son `xfail` levé, complétée jusqu'au bout de la branche — le disque plein à la 1re, 3e ou 6e écriture,
`human_only` ou `non_disruptive`), `test_a_bypassed_isolation_is_said_while_a_rule_of_its_pair_is_gone`
(son pendant, `access`, `port`, `protocol`) ; `test_glorfindel.py` :
`…block_half_gone_and_bypassed_says_both`, `…bypass_on_one_nic_is_said_beside_rules_gone_on_another`,
`…isolation_half_gone_and_bypassed_says_both`, `…turned_first_name_never_supersedes_the_second_gone`
(les deux variantes de la relecture), `…superseding_pair_must_cut_the_nic_both_ways`. Les onze rouges
sur `origin/main`. Aucun oracle touché : la machine n'a rien de nouveau, elle atteignait déjà l'état.

**Mutants M2230–M2235** (le blocage : la demi-paire jamais lue, le contournement perdu par le retour
« manquant », la règle de la demi-paire perdue, une allow qui laisse la menace dehors lue contournante ;
l'isolation : la demi-paire jamais lue ; un nom seulement présent qui remplace un placement) : 6/6 par
leurs tests, à chaque tour. Par la machine seule (500 séquences, graines 1, 42 et 8675) : M2230, M2231,
M2232 et M2234 0/3 — l'état (une règle de la paire partie, l'allow élargie avant l'autre, aucune
écriture qui la repose) reste rare, comme M2040 et M1965 ; la séquence figée les tient. M2045 et M2046
réancrés sur le nouveau contrôle (le refus d'un autre nom ; `and` changé en `or` : un seul sens qui
refuse suffit, le `-out` disparu tu) ; le filtre « autre nom que le sien » de L1B n'existe plus — sa
propre paire, entière, n'a rien de disparu, et en partie ne refuse pas.

**Après la relecture de L1C.** (1) Dès qu'une demi-paire était lue contournée, seules ses règles
passaient à ce qui manque : un autre placement de la carte, entièrement parti (sur le NSG du
sous-réseau, par exemple), était jeté — la carte de dérive disait moins que `main`, et `_worse` pouvait
juger « pas pire ». Tout ce qui manque sur la carte est dit
(`test_a_half_bypassed_pair_keeps_another_placement_gone_on_the_nic`, M2236). (2) Deux demi-paires
(premier nom et `-b-`) ou deux placements sur un NSG nommaient deux fois la même allow : dédoublonnée
dans l'ordre (`test_two_half_pairs_behind_one_allow_name_it_once`, M2237). Les deux tests sont rouges
sans le correctif. M2232 est réancré. (3) Laissé tel quel : une demi-paire contournée à côté d'un
placement illisible donne `verified: False` (avant, `None`) — la même préséance que le cas existant,
une paire entière contournée à côté d'un placement illisible ; la carte de dérive reste prudente.
Mutants M2230–M2237, M2045 et M2046 : 10/10 par leurs tests à chaque tour (60 séquences, deux tours).

**Mesures de L1C.** `pytest` complet, après la relecture et la fusion de `main` (0.4.9) : 4 651
réussis, 7 sautés, 5 `xfail` (l'I5 de la graine 1618, #363, #366 deux fois, #368 : hors du lot) ;
`ruff` propre ; `scripts/mutant_anchors.py` sans faute. Après la relecture, invariants à 500
séquences sur 31337 et 42, verts. Invariants
sur l'arbre final : 500 séquences sur les graines 31337, 42, 777, 1, 322, 101, 8675, 555 et 7, puis
2 000 sur 31337, 42, 777 et 8675, verts. Harnais avant/après (60 séquences, deux tours, `--jobs 4`,
graine 4242) sur les 85 mutants de la vérification (`verify.py`, `verify_block.py`) et de la
réaffirmation (`reassert.py`, `reassert_cards.py`) : 78/85 attrapés à chaque tour sur e75d527, 78/85
après, plus les six nouveaux (84/91) ; M13, M21, M31, M34, M37 et M38 par leurs seules séquences
figées des deux côtés, M1645 survit des deux côtés (déjà vrai avant). Aucun perdu.

**L1Q (30–31/10, #363) : un blocage écrit de nouveau est un nouvel épisode ; ce qui tient encore
d'une carte de dérive en devient la référence.** La graine 42 à 2 000 d'I4E, figée en `xfail` strict
(L1 : « the block on …/Db--01 vanished from Azure; the reassertion neither put it back nor said so »).
**La cause, établie pas à pas** (l'état de Db--01 tracé après chacune des 29 règles, puis réduite à
sept, sans quarantaine) — ni la quarantaine changée, ni le périmètre levé, comme le titre le laissait
croire. Db--01 bloquée sur son sous-réseau et pour elle-même (`block_turned_then_reasserted`, portée
`both` : une entrée fusionnée, la paire de périmètre et ses règles) ; web, sur le même sous-réseau,
bloquée là puis débloquée (`perimeter_lifted_beside_a_block`) : la paire, une par IP et sous-réseau,
part avec elle ; la réaffirmation le dit (« disparu en partie — l'IP reste bloquée »), l'opérateur
acquitte la carte (`operator_acknowledges`) : dite pour son épisode. Puis Db--01 bloquée de nouveau, en
entier (`block_then_isolate`) : ses règles réécrites (à des priorités plus basses, la place de la paire
libérée). `_save_block_state` fusionnait sans retirer `drift_alerted_at` ni `drift_said` : la passe
suivante, en `human_only` (amenée ici par `quarantine_change_comes_back`, une simple passe suffit),
lisait la paire — toujours nommée, toujours absente — « pas pire que la carte, déjà dite », et se
taisait. L'oracle ne tient l'acquittement que tant que les règles de l'entrée sont celles qu'il a vues
acquitter (RB1, quatrième relecture) : réécrites, l'épisode acquitté est fini, la disparition est à
redire. **Pourquoi pas remise** : `human_only`, rien n'est écrit. **Pourquoi pas dite** : la marque de
l'épisode acquitté. **Correctif** (`response/state.py`) : un blocage écrit en entier efface aussi la
marque de dérive — un nouveau blocage, un nouvel épisode, comme une nouvelle isolation réécrit son
état ; un blocage écrit en partie la garde (l'entrée est tenue, rien n'est lu). Figés :
`test_a_block_beside_a_lifted_perimeter_vanishes_under_a_quarantine_change` (son `xfail` levé, les
tirages de la fin de la règle complétés), `test_a_block_written_again_after_an_acknowledged_drift_is_said_again`
(sept étapes, et un test unitaire du même nom dans `test_reassert.py`) ; rouges sur `main` d05eade.

**La règle de L1Q, entrée (L1Qr, 02/11, #363).** `blocked_again_after_an_acknowledged_drift` rend
l'état courant : une VM bloquée sur son sous-réseau et pour elle-même, une voisine bloquée là puis
débloquée, la passe en `human_only`, la carte de la VM acquittée (son index fixé, aucun tirage qui
dépende de l'état), la VM bloquée de nouveau, une passe. Une règle ajoutée, aucune retirée ni
restreinte, l'oracle inchangé (A0). Avec elle, M2150 est attrapé par la machine seule (2/2 à 500 ;
0/2 sans). Elle décale les tirages : la relecture de L1Q avait mesuré, à 500 séquences, 16 graines sur
20 vertes avec elle sur `main` 8295975, sur des défauts anciens où elle n'apparaît pas (#379, #380,
#366) ; sortie de la PR de L1Q, elle revient une fois eux réglés (D79, D80, I3P). Remesurée par
l'Orchestre sur `main` dcf4e77 (02/11, `--hypothesis-seed=1..20`) : 19 sur 20, **la graine 6 tombe** —
« I3: the reassertion said 192.31.196.7 no longer blocked on …/Db--01 (['db-nic-0', 'db-nic-1']); our
perimeter block still cuts it off » —, sur une séquence où la règle n'apparaît pas ; sans elle, la
graine 6 passe sur `main` : un défaut ancien, de la famille d'I3P, que la règle ne fait qu'atteindre.
**La cause, établie** (la séquence de sept règles réduite à la main à trois, les NSG, les entrées et
les cartes relevés avant et après la passe). web1 bloquée sur son sous-réseau, Db--01 (deux cartes sur
ce sous-réseau) bloquée pour elle-même, web1 débloquée (`perimeter_lifted_beside_a_block`) : la paire
levée, les règles de Db--01 sur le NSG du sous-réseau — celle de db-nic-1 déplacée là depuis son
propre NSG, où une allow-ssh à 100 passe avant. Le client change l'adresse de db-nic-1
(`customer_changes_ip`) : sa règle ne la couvre plus. Puis web1 bloquée sur son sous-réseau et pour
elle-même, la paire retournée en allow, la passe hors `human_only` (`block_turned_then_reasserted`).
La passe relisait les blocages **dans l'ordre d'un listage de répertoire** (`active_blocks`,
`Path.glob` : le système de fichiers le décide). Db--01 d'abord : sa règle manque, elle est réécrite —
cette fois sur le NSG de db-nic-1, derrière l'allow-ssh — et relue sous l'allow de la paire : « ses règles réécrites une fois, il ne tient pas en entier — l'IP n'est plus bloquée sur
db-nic-0, db-nic-1 », vrai à cet instant. L'entrée fusionnée de web1 ensuite remet la paire : la carte
de Db--01 est fausse à la fin de la passe. L'oracle n'excuse une carte dite avant que la passe écrive le
périmètre que si ce n'est pas celle d'une réécriture (dite après sa propre relecture) : il a raison, rien
n'oblige la passe à lire un blocage de VM avant le périmètre de son sous-réseau. **Correctif**
(`reassert.py`, `_perimeters_first`) : les entrées qui tiennent un périmètre (`scoped: False`, fusionnées
ou non) d'abord, chaque groupe dans son ordre, puis les blocages de VM — qui lisent la paire telle
qu'elle est. Db--01 est alors « reposé une fois ». Rien ne s'ouvrait ; ce que lisait l'opérateur était
faux. Figés : `test_a_vm_block_rewritten_before_its_subnets_perimeter_never_says_unblocked` (trois
étapes, le réseau tiré par la machine ; rouge sur `main` 287e4ae) et
`test_reassert.py::test_a_perimeter_is_put_back_before_the_vm_blocks_of_its_subnet` (les deux ordres
de listage, l'entrée de périmètre fusionnée ou non ; rouge sur `main` quand le listage donne Db d'abord).
Mutants **M2980** (l'ordre du listage), **M2981** (les VM d'abord), **M2982** (une entrée fusionnée prise
pour un blocage de VM). **Mesure** (la règle et le correctif en place) : à 500 séquences,
`--hypothesis-seed=1..20`, **20 graines sur 20 vertes** (19 avant le correctif). M2980–M2982 attrapés à
chaque tour (60 séquences, deux tours). Les 37 autres mutants de `reassert.py` après le correctif
(60 séquences, deux tours) : 34/37 à chaque tour ; M37 par ses seules séquences figées et M1645 qui
survit, comme mesuré par L1Q ; M13 attrapé une fois sur deux par la machine (avant : par ses séquences
figées seules). Aucun perdu. `pytest` complet (`main` 38d73e1 fusionné) : 4 965 réussis, 7 sautés,
aucun `xfail` ; `ruff` propre ; `scripts/mutant_anchors.py` : 1 874 mutants, sans faute.

**Ce que la règle a fait tomber.** (1) **Une règle revenue puis repartie, la paire toujours absente**
(graine 322 à 2 000 ; présent sur `main` 48e42c8 sans la règle, réduit à six étapes). L'entrée
fusionnée de web2, sa paire levée par web1, dite ; puis les règles de web2 retirées
(`said_then_back_after_a_full_disk`, branche « disparu ») : dites — la paire et elles —, la carte
acquittée ; remises telles quelles (la paire toujours absente : l'épisode ne finit pas, `_missing`
reste vrai), une passe sous disque plein, retirées de nouveau : « pas pire que la carte » (les mêmes
règles que celles qu'elle disait), rien. Même famille — une marque d'épisode acquitté qui fait taire
une disparition nouvelle. **Correctif** (`reassert_cards.py`, `reassert.py`) : quand une dérive va
mieux que sa carte sans finir, ce qui en tient encore devient la référence (`drift_baseline`,
`narrow_drift`), à chaque passe qui va mieux que la carte, en attente ou acquittée (seconde relecture,
ci-dessous), en mémoire, pour son épisode seulement (fini, ou une
nouvelle carte : `episode` la purge). Les règles reparties sont « pires » que la référence :
redites. Figé :
`test_a_vm_rule_back_then_gone_again_beside_a_lifted_perimeter_is_said` (rôle retiré ou non ; rouge sur
48e42c8), `test_reassert.py::test_a_rule_back_then_gone_again_is_said_while_the_pair_stays_gone`
(disque plein ou non). `reassert.py` passe à 494 lignes (la logique dans `reassert_cards.py`, 365).
(2) **Trois échecs anciens hors de la famille**, rouges sur 48e42c8 rejoués pas à pas, figés en `xfail`
strict et routés : à la graine 555 (500), réduit à sept règles, aucune de L1Q, « I3 (said):
release_isolation said released, rules of …/rg-app2/…/web kept » — des isolations gardées à la levée
(I4C), l'état de web2 perdu, une isolation coupée avant un crash
(`test_a_release_after_a_lost_state_and_a_cut_isolation_says_what_it_keeps` ; #380) ; à la graine 1 (500), réduit à quatre règles, « I7: …/rg-edge/…/api could not be
released » au démontage — un refus total d'une ancienne version gardé (la garde d'I4C) pour une règle
de blocage retournée sur le NSG de la carte, que l'opérateur du démontage ne remet pas
(`test_an_older_deny_all_kept_for_a_turned_rule_on_a_redeployed_nic` ; #379, **réglée par D79**, ci-dessous :
l'opérateur du démontage, pas le code) ; à la
graine 322 (2 000), réduit à cinq règles sans la nouvelle, « L1: the block of …/web is bypassed by a
customer allow; the reassertion doesn't say so » — le refus entrant de la VM altéré (son port), le rôle
retiré, une allow du client avant lui (`test_a_bypass_beside_an_altered_deny_is_said_while_writes_are_refused` ;
#381).

**M1646 de nouveau mesuré.** Le harnais d'après l'avait perdu : `test_the_same_perimeter_gone_twice_is_said_twice`
remettait la paire par un reblocage, qui efface maintenant la marque lui-même — la branche « ne couvre
pas » qui fermait l'épisode n'était plus exercée. Le test gagne le cas de la paire remise à la main
(aucune écriture de Glorfindel) : M1646 y est attrapé.

**Après la relecture de L1Q.** (1) La purge de la référence à la fin d'un épisode n'avait ni test ni
mutant : un premier épisode resserré sur la paire seule, fini ; un second, la règle de la VM partie
puis revenue et la paire repartie — pire que sa carte, mais la référence périmée lisait « pas pire »
(`test_a_new_episode_never_compares_with_what_held_of_the_one_before`, M2153). (2) Un blocage écrit en
entier efface aussi `reasserted_at`, comme une isolation réécrite remplace son état : gardée, la
carte disait « une deuxième fois (déjà reposée le <avant le reblocage>) », et hors `human_only` une
disparition après un geste de l'opérateur n'était jamais reposée
(`test_a_block_written_again_whole_is_put_back_again_once`, M2154). (3) La référence ne se resserrait
qu'une fois la carte acquittée (en attente, une dérive qui va et vient refaisait une carte à chaque
retour) — retiré par la seconde relecture, ci-dessous. (4) La copie
de la référence dans l'entrée ne changeait rien (après un redémarrage, la disparition est redite de
toute façon) et ajoutait une écriture qui peut échouer : retirée, la référence vit en mémoire.
(5) La règle de la machine sort de la PR (ci-dessus) ; les trois `xfail` citent #379, #380, #381.

**Après la seconde relecture de L1Q.** Le point (3) ouvrait une fenêtre où une dérive pire n'était
jamais dite. En `human_only` : la paire et les règles de la VM disparaissent, la carte est dite et
attend ; l'opérateur remet les règles à la main, une passe lit « la paire seule » sans resserrer (la
carte attend) ; il acquitte la carte ; avant la passe suivante, les règles repartent ; la passe compare
à la carte, « pas pire », et se tait pour tout l'épisode. Règle d'arrêt : retour au simple et sûr. La
référence se resserre à chaque passe qui va mieux que la carte, qu'elle attende ou soit acquittée
(`narrow_drift` perd le paramètre ajouté pour le point (3)). Figé : le scénario du relecteur
(`test_a_drift_better_under_a_pending_card_then_acknowledged_then_worse_is_said`), M2155 réutilisé —
le resserrement réservé à une carte acquittée — et le test du point (3) retourné pour dire le
comportement voulu (`test_a_drift_that_comes_and_goes_under_a_pending_card_makes_a_card_at_each_return`).
**Limite connue, voulue** : sous une carte en attente, une dérive qui va et vient refait une carte à
chaque retour (chacune remplace la précédente : une seule attend) — une carte de trop plutôt qu'une
disparition tue. Mesures : `pytest` complet 4 705 réussis, 7 sautés, 6 `xfail` ; `ruff` propre ;
`mutant_anchors.py` 1 706 mutants sans faute ; invariants à 500 sur 42, 555 et 71 verts ; M2150–M2155
attrapés à chaque tour (60 séquences, deux tours).

**Mesures de L1Q** (après la relecture, la règle sortie, `main` 8295975 fusionné). `pytest` complet :
4 679 réussis, 7 sautés, 7 `xfail` ; `ruff` propre ; `scripts/mutant_anchors.py` : 1 686 mutants, sans
faute. Invariants à 500 séquences sur les graines 1, 7, 42, 43, 71, 101, 322, 555, 8675 et 31337 :
10/10 vertes (sans la règle, les tirages sont ceux de `main`). Mutants M2150–M2155 : 6/6 par leurs
tests à chaque tour (60 séquences, deux tours, graine 4242) ; M1646 attrapé par le cas « remise à la
main ». Avant la relecture (la règle en place, 48e42c8) : harnais avant/après sur les mutants de
l'état et de la réaffirmation, 74/78 des deux côtés, plus M2150–M2152 (77/81) — M13 et M37 par leurs
seules séquences figées, M36 et M1645 survivent, des deux côtés ; aucun perdu.

**INV10 (07/12, #1861) : l'épisode d'une isolation se resserre comme celui d'un blocage (L1Q).** La
porte de release de la 0.8.2 (2 000 séquences) : « L1: the isolation of …/Db--01 vanished from Azure;
the reassertion neither put it back nor said so ». Db--01 isolée sur deux cartes : db-nic-0 dans notre
quarantaine, dont l'allow forensique se lit « altérée » une fois l'accès forensique de la configuration
changé (L2Q), donc toujours non couverte ; db-nic-1 isolée par règles. Ses règles retirées sont dites
(`human_only`) et acquittées, puis remises : db-nic-0 toujours non couverte, l'épisode ne finit pas ;
retirées de nouveau, la passe lisait « déjà dit » et se taisait. **Correctif** (`reassert_cards.py`,
`iso_said`, `iso_worse` ; `reassert.py`) : la carte d'une isolation note ce qu'elle a lu parti ou
illisible (carte d'escalade, remise échouée, remise partielle : ce que relit la relecture), chaque passe
n'en garde que ce qui tient encore, et ce qui part au-delà est pire, redit une fois ; le disque plein
n'y était pour rien. Figés : `test_inv10_an_isolation_half_back_then_gone_again_is_said_again`, la
séquence de la porte (29 étapes) et sa réduction à cinq (des étapes retirées tant que le code de
5aa4fc423 restait rouge de ce L1), toutes deux rouges sur `main` 5aa4fc423 ;
`test_reassert.py::test_an_isolation_half_back_then_gone_again_is_said_again` et
`test_an_isolation_put_back_short_half_back_then_gone_again_is_said_again` (remise échouée ou
partielle). Mutants **M5588** (l'épisode jamais resserré), **M5589** (« déjà dit » sans lire le pire),
**M5590** (la carte `human_only` sans sa référence), **M5597** (la remise échouée ou partielle sans la
sienne). **Limites connues**, celles de L1Q : en mémoire seulement (après un redémarrage, la disparition
est redite de toute façon) ; une carte réseau qui passe de « non couverte » à « contournée, règles
parties » ne partage aucun jeton avec la carte (une carte de plus, jamais un silence) ; une passe qui
lit `verified: None` avec seulement des cartes illisibles ne resserre rien, comme pour les blocages.

**D80 (31/10, #380) : la levée et le reset cherchent loin d'elle les règles d'une carte nue, et disent ce
qu'ils y gardent.** L'I3 de la graine 555 à 500, figé en `xfail` strict par L1Q
(`test_a_release_after_a_lost_state_and_a_cut_isolation_says_what_it_keeps`), et, le même jour, les
invariants profonds de la nuit sur `main` 8295975, Linux et macOS (la base Hypothesis que le job macOS de
chaque PR rejoue : rouge sur toutes les PR) : « I3 (said): release_isolation said release_partial, rules
of …/Db--01 kept without saying so: ['glorfindel-iso-db--01-db-nic-0-0d0228'] ». **Cause, établie** (la
séquence rejouée pas à pas, les NSG, les cartes et l'état relevés après chaque règle) : ni l'isolation
coupée du titre (coupée au premier appel, `vm.get`, elle n'écrit rien ; la reprise isole comme une
première fois ; remplacée par une isolation simple, la séquence échoue de même sur 72bb58f), ni la quarantaine. La carte de web2 est laissée nue par `bare_with_an_unknown_original`
(son NSG de quarantaine retiré à la main). La règle de son isolation, retournée en allow et visant
l'adresse reprise par une nouvelle VM, est restée sur nsg-web-nic (rg-app2), gardée et dite par une levée
précédente (I4C), qui l'a notée dans l'état (`release_failed`). L'état perdu, la reprise isole la carte
nue par la quarantaine et note son original « aucun » — juste : elle était nue. La levée remet la carte
nue, puis balaie : `_sweep_isolation` ne cherche les règles d'une carte que sur les NSG qui la gouvernent
maintenant (`_nic_nsg_views`). Une carte nue n'en a pas, donc nsg-web-nic est hors de vue, et la levée dit
`released`. Les séquences profondes sont la même cause vue d'un NSG encore à portée : nsg-tier, que
db-nic-0 portait, gouverne aussi db-nic-1, mais le balayage n'y cherche que les règles de db-nic-1
(`_iso_rules_on`, à son empreinte). La règle de db-nic-0, nue, n'est cherchée nulle part : `release_partial`
pour l'original inconnu, la règle gardée jamais nommée. C'est le point ouvert d'I4B relevé par I4C (« ni le
reset ni la levée ne cherchent sur tous les NSG pour une carte nue »), réglé ici pour la levée.
**Le correctif** (`glorfindel/providers/azure/away.py`, un module à lui : `release.py` reste à 487
lignes, une ligne change) : à la fin du balayage, pour chaque carte de la VM sans NSG à elle et hors
quarantaine, ses règles — à son empreinte, premier et second nom (`_placement_rule_bases`), aucune
autre carte — sont cherchées sur tous les NSG de l'abonnement, comme pour une VM supprimée (I7S). Chacune
passe par la garde (`_held_by_turned`) : gardée, elle est dite (« gardée », `release_partial`) ; sinon
elle est retirée. Les NSG déjà balayés pour cette carte (celui de son subnet) sont sautés : une règle
gardée n'est dite qu'une fois. Une liste refusée (une erreur) est dite (« non cherchées », `release_partial`) :
rien trouvé n'est pas rien là (A0) ; une liste **filtrée** par un rôle limité à des groupes (ce qu'ARM rend probablement, non mesuré) se lit encore « rien là », comme pour I7S et `_unplaced_blocks` — reste ouvert, à mesurer au banc. Coût : une liste des NSG de l'abonnement par levée d'une VM qui a une
telle carte, que la garde reprend (la relecture : jusqu'à trois ou quatre listes par levée avec celles de la garde des placements, du balayage et de l'original, laissé ainsi), le cas courant quand les NSG sont posés sur les
subnets seulement. Aucune règle de la machine retirée ni restreinte ; l'oracle (`_kept_said`) est
inchangé. Figés : la séquence de la graine 555 (son `xfail` levé),
`test_a_bare_nics_rule_kept_on_its_mates_nsg_is_said` (Linux et macOS, rouges sur 72bb58f avec le message
de la nuit), et `test_release_away.py` (la règle gardée sur le NSG que la carte portait, un reste retiré,
la liste refusée, une règle du NSG du subnet dite une fois). Les deux exemples de la base Hypothesis
(leurs blobs `@reproduce_failure`) reproduisent sur 72bb58f et plus après le correctif : la séquence
dépasse l'étape fautive et réclame d'autres tirages que le blob n'a pas (« DidNotReproduce », la forme des
données a changé). **Reste ouvert** : `verify_release` ne cherche pas loin d'une carte nue (une règle
gardée sur un NSG qui ne la gouverne plus ne la coupe pas ; la levée et le reset la disent). Une carte dont
le NSG a été **remplacé** par un autre (pas retiré) n'était cherchée que sur ses NSG d'aujourd'hui : réglé
par ISO16 (#1712, R-C04) pour les NSG que nomment les placements de l'état — lus par leur identifiant, les
règles prouvées de la carte retirées avec les gardes du balayage, une liste illisible `release_partial` et
gardée pour la reprise (`nsgs_left`). Les oracles de `tests/unit/test_release_left_nsg.py` viennent du faux
Azure (les règles d'un NSG, les flux que son évaluation laisse passer, l'ancien NSG remis sur la carte),
jamais d'une marque du code ; M366–M370. Sans placement dans l'état, rien n'y est cherché (dit au registre).
ISO18 (#1719) : une clé de la reprise (`nsgs_left`, `quarantines_left`) d'une autre forme rend l'état
illisible, dit, au lieu d'être laissée tomber par ses lecteurs (« vérifié », `released`, la paire restée) ;
mêmes oracles (la paire sur le NSG quitté, `unreadable_states`, ce que disent la vérification et la levée),
rouges avant sur chaque forme, avec ou sans état ; M381–M385.

**Le reset aussi (PR #391, le job macOS).** La levée réglée, la séquence de la nuit rejouée par le job macOS
continuait jusqu'au reset : « I3 (said): reset --from-azure said swept_partial, rules of …/Db--01 kept
without saying so: ['glorfindel-iso-db--01-db-nic-0-0d0228'] » — le point ouvert noté ci-dessus, même
cause : `sweep_vm_rules` ne cherche les règles d'une carte que sur ses vues (`_nic_nsg_views`, l'original
connu). Le même mixin sert les deux : `_away_split` rend ce que la garde garde et ce qui part ; la levée
retire aussitôt (`_away_rules`), le reset ajoute à ce qu'il dit et à ce qu'il retire (rien en aperçu), et
cherche aussi les **blocages** de la carte (à son empreinte, le préfixe de l'IP lu dans le nom comme
`sweep.py` le lit), qu'il retire aussi. Ce que son balayage a déjà vu (`seen`) est sauté. `sweep.py` passe à
498 lignes. Figés : `test_a_bare_nics_rule_kept_on_its_mates_nsg_is_said_by_the_reset` (rouge sur 51e4615
avec le message du job ; son blob reproduit sur 51e4615, plus après) ; `test_release_away.py` gagne la règle
gardée dite par le reset et le blocage laissé retiré. Mutants M2345 (le reset aveugle loin de la carte nue)
et M2346 (aveugle à ses blocages).

**Mutants M2340–M2346** : M2340 (le balayage aveugle loin d'une carte nue : `released`) par les trois
séquences figées et `test_release_away.py` ; M2341 (une règle trouvée loin de la carte retirée sans la
garde : la VM derrière perd ce qu'elle lui ouvre) par les mêmes ; M2342 (une liste refusée lue « rien »)
par `test_a_bare_nics_rules_unlooked_for_are_said` ; M2343 (le NSG du subnet cherché deux fois : la règle
nommée deux fois) par `test_a_rule_on_the_bare_nics_subnet_nsg_is_said_once` ; M2344 (le premier nom seul cherché : une règle retournée sous le second, `-b-`, tue) par `test_a_bare_nics_rule_under_its_second_name_is_kept_and_said`, ajouté à la relecture ; M2345 par la séquence du reset et `test_release_away.py` ; M2346 par `test_the_reset_takes_off_a_bare_nics_block_left_on_the_nsg_it_carried`. 7/7 à chaque tour. La relecture : le test de la liste refusée ne la refuse plus qu'après la recherche de l'original de la carte (refusée dès le premier appel, celle-ci échouait aussi et cachait le cas).

**Mesures de D80.** `pytest` complet : 4 716 réussis avec le reset (4 712 d'abord), 7 sautés, 5 `xfail` ; `ruff` propre ; `scripts/mutant_anchors.py` sans faute. Invariants à 500 séquences sur les graines 1, 7, 25, 35, 40, 42, 45, 101, 322, 555, 1618, 4242, 8675, 9001 et 31337 : 15/15 vertes ; puis 2 000 sur 42, 322 et 8675 : vertes. Harnais avant/après (60 séquences, deux tours, `--jobs 4`, graine 4242) sur les 49 mutants des modules touchés (levée, connecteur, façade) : 44/49 attrapés à chaque tour sur `main` 72bb58f, 44/49 après — les mêmes cinq de part et d'autre (M17, le verrou par VM, et M1552 survivent ; M22, M26 et M1963 par leurs seules séquences figées) —, plus M2340–M2343 (48/53). Aucun perdu. Avec le reset : invariants à 500 sur 555, 42 et 8675 verts ; M2340–M2346 7/7.

**I3R (02/11, #431) : la levée retire les règles d'une carte sur le NSG de quarantaine qu'elle quitte.**
Mesuré par l'Orchestre sur `main` f1cd109 (120 graines à 60 séquences, le réglage de la suite) : la
graine 67 tombe, « Hypothesis found 2 distinct failures », toutes deux « I3: release said released,
…/Db--01 is not back to its design » — une au démontage, l'autre dans `recover` ; deux lieux, une
cause. Le job macOS rejoue la base de la nuit sur chaque PR : une priorité. **Réduite à la main**
(29 règles, rejouées tirage par tirage hors d'Hypothesis, puis retirées une à une, enfin le réseau
tiré remplacé par le plus simple qui échoue encore : la quarantaine dans rg-sec, db-nic-0 sur un NSG
à elle) à trois règles. Db--01 isolée (ses deux cartes en quarantaine), notre refus entrant tourné
vers un autre protocole, la réaffirmation le repose (une carte « reposée une fois ») ; Db--01 isolée
de nouveau, atteinte par son id en minuscules, notre quarantaine vidée et dite, son tag retiré, une
passe hors `human_only` (`quarantine_altered_then_reasserted`, deux fois) ; l'état de Db--01 perdu.
**Pourquoi la réaffirmation réécrit** : le NSG sans notre tag n'est plus le nôtre (« non adopté ») ;
l'isolation de db-nic-0 est reposée par des règles sur le NSG que la carte porte — la quarantaine
elle-même. **Pourquoi `released` est faux** : le tag revenu, la levée lit db-nic-0 dans notre
quarantaine, lui rend son NSG (de notre tag, ou de l'opérateur quand les tags sont perdus aussi :
le second échec), puis balaie les NSG qui la gouvernent maintenant (`_nic_nsg_views`) — la
quarantaine n'en est plus un, la paire y reste. Rien ne s'ouvrait (elle refuse l'adresse d'une carte
partie) ; le mot de la levée était faux, et la paire attendait la prochaine carte mise là. Avec
l'état, le placement « nic » sur la quarantaine nomme la paire : la levée la retire (la séquence
sans la perte d'état passe). **Depuis quand** : rouge sur `main` 9c4e8c5 et avant L1Qr (4fa6f70~1),
et sur v0.4.9 ; vert sur 91dae76, rouge sur d380df5 (L2C, #343) — la machine l'atteint depuis L2C,
le trou de la levée est plus ancien (le balayage n'a jamais regardé le NSG de quarantaine quitté).
Ce que L2C a changé : la réécriture pendant la passe hors `human_only` n'a lieu que parce que la
disparition, dite à la passe d'avant, n'est pas lue « déjà dite » — la carte du premier épisode
porte l'id de signal `reassert-Db--01-…` (l'id canonique), la nouvelle `reassert-db--01-…`
(l'état écrit par l'id en minuscules) ; le magasin fusionne la seconde dans la première (même
action, même ressource sans casse), et `drift_said` cherche l'id exact — rien. Avec `web` (aucune
majuscule), la séquence passe. Ce point est hors du lot, dit dans le rapport (une carte redite à
chaque passe, une isolation reposée après avoir été dite, selon la casse de l'id).
**Correctif** (`glorfindel/providers/azure/away.py`, `_left_quarantine_rules` ; `release.py` passe à
491 lignes) : le balayage note le NSG de quarantaine que chaque carte quitte — nommé par un
placement de quarantaine de l'état (la levée par l'état l'a déjà défait), ou celui dont le balayage
la sort lui-même — et y cherche les règles de cette carte, comme sur un NSG qui la gouverne : son
empreinte, ou un ancien nom visant ses adresses (`_iso_rules_on`, la vue partagée : jamais les noms
fixes), la garde (`_held_by_turned`) demandée pour une règle qui vise ailleurs. Une carte encore dans
ce NSG (sa levée a échoué) est sautée : nos refus retirés, ses règles peuvent être tout ce qui la
coupe. Une carte rendue nue est laissée à D80 (tous les NSG de l'abonnement) : dite une fois. Un NSG
illisible est dit. L'oracle inchangé, aucune règle de la machine retirée ni restreinte (A0).
**Figés** : `test_a_nics_rules_on_the_quarantine_nsg_it_left_go_with_the_release` (trois règles et la
perte d'état) et `…_go_once_the_operator_gives_its_original` (les tags perdus aussi : la levée garde
la carte et le dit, l'opérateur pose le tag, I7), rouges sur 9c4e8c5 ; huit tests dans
`test_release_away.py` (sans état, par l'état, une carte gardée en quarantaine — original inconnu,
original disparu —, la carte voisine qui reste, une règle retournée vers elle gardée et dite, une
carte nue dite une fois, un NSG illisible), cinq rouges sur `main` (sans état, par l'état, la
carte voisine, la règle retournée, le NSG illisible), les trois autres gardent le correctif de trop
en faire. **Mutants M3060–M3066** : le balayage aveugle au NSG quitté (M3060), le
NSG dont le balayage sort la carte jamais noté (M3061), les placements de l'état jamais lus (M3062),
une carte encore en quarantaine balayée là (M3063), une carte nue cherchée là aussi : dite deux fois
(M3064), la garde jamais demandée (M3065), un NSG illisible lu « rien » (M3066) : 7/7 à chaque tour
(deux tours). M07 réancré (l'appel du balayage gagne un argument).
**Reste ouvert** (en partie fermé par I3V : le reset lit le NSG qu'une levée partielle a laissé ; puis par ISO24, #392 : il cherche sur celui qu'il fait quitter) : l'oracle du reset (`reset --from-azure`) ne juge pas les
règles laissées hors des NSG qui gouvernent la carte, la machine ne le voit pas.

**Après la relecture d'I3R.** (1) **Une levée partielle oubliait le NSG de quarantaine quitté** (point
bloquant, les sondes du relecteur) : `left` ne venait que des placements de quarantaine de l'état et
du balayage en cours. Le NSG de quarantaine illisible, ou un 429 sur la suppression de la règle de la
carte : la levée rend son NSG à la carte et dit `release_partial` ; la reprise la trouve sur son NSG,
sans placement de quarantaine (défait, il sort de `remaining`) ou sans état du tout (l'état partiel
n'écrivait que `release_failed` et `known_nics`) — `left` vide, `released`, la paire restée. L'état
partiel garde maintenant les NSG de quarantaine quittés dont la recherche a échoué ou gardé une règle
(`quarantines_left`, carte → groupe et nom), sur les deux chemins, avec ou sans état ;
`_quarantines_left` les relit à la levée suivante. Figés :
`test_the_retry_of_a_release_that_couldnt_read_the_quarantine_nsg_looks_there_again` (sans état et
par l'état) et `test_the_retry_of_a_release_whose_delete_failed_on_the_quarantine_nsg_takes_it_off`,
rouges avant. (2) **`stuck`** : la recherche sur le NSG quitté ne retente plus ce qu'un placement
vient d'échouer à défaire — une règle gardée par son placement (l'état écrit par la réaffirmation de
la graine 67 : la paire placée sur la quarantaine) était dite deux fois
(`test_a_rule_its_placement_kept_on_the_quarantine_nsg_is_said_once`). Mutants **M3067** (la clé
jamais écrite), **M3068** (jamais relue), **M3069** (`stuck` ignoré) ; M3060 et M3062 réancrés (l'appel
gagne `stuck` et `keep` ; les placements lus dans `_quarantines_left`). M07, M3060–M3069 : 11/11 à
chaque tour (deux tours). `release.py` passe à 495 lignes.

**Depuis INV18 (I3T, #2128).** La levée lit aussi notre NSG de quarantaine de la région de la carte, dans
notre groupe (celui de la configuration, sinon celui de la VM), et y ôte sa paire. Dans les tests d'I3R, ce NSG
était justement la quarantaine que la carte quittait : la paire partait même quand la levée ignorait le NSG
quitté, et **M3061** (le NSG dont le balayage sort la carte jamais noté), **M3062** (les placements de
quarantaine de l'état jamais lus) et **M3068** (`quarantines_left` jamais relu) survivaient (porte de la
release 0.8.11). Trois tests de `test_release_away.py` changent le groupe de quarantaine configuré pendant que
la VM est isolée (comme le `rg-moved` de `test_glorfindel.py`) : la lecture de la région ne trouve rien dans le
nouveau groupe (un 404), seul le NSG quitté dit où est la paire ; sans état, par l'état, et la reprise d'une
levée partielle (sans état et par l'état) l'ôtent et disent `released`. Aucun code produit changé ; M3060–M3069 :
10/10.

**Mesures d'I3R.** Invariants, `--hypothesis-seed=N` : à 60 séquences, N = 1..120, **120/120
vertes** (avant, sur `main` f1cd109, 119/120 : la graine 67 ; rejouée sur `main` 9c4e8c5, rouge) ;
à 500, N = 1..20, 20/20 vertes, comme sur `main` 9c4e8c5 (20/20 : le défaut est rare à ce réglage,
la graine 67 à 60 l'a trouvé). Les deux séquences complètes de la graine 67 (29 et 25 règles),
rejouées hors d'Hypothesis : vertes. `pytest` complet, `main` f1b9b24 fusionné : 5 434 réussis,
7 sautés ; `ruff` propre ; `scripts/mutant_anchors.py` : 2 087 mutants, sans faute. M3060–M3066 et
M07 (réancré) : 8/8 à chaque tour (deux tours, après la fusion).

**I3U (02/11, #440) : une levée avec un état devenu illisible ne dit jamais « levée faite ».**
Relevé par la relecture d'I3R (sa sonde : une levée partielle, puis l'état rendu illisible). Une
levée partielle écrit dans l'état ce que la reprise doit encore chercher : le NSG de quarantaine
quitté (`quarantines_left`), les placements gardés. L'état devenu illisible ensuite (un disque, une
écriture coupée), la reprise lisait un état vide, trouvait les cartes sur leur NSG, disait
`released` et **effaçait le fichier illisible** — la paire restée sur le NSG de quarantaine, le seul
fichier qui disait où la chercher perdu. `release.py` ne gardait l'état illisible que `if failed`
(SEC4b : ne pas l'écrire par-dessus) ; rien ne disait qu'un état illisible est un inconnu pour la
levée elle-même. **Cause** : l'absence lue comme « rien », A0 à l'envers. **Correctif**
(`glorfindel/response/unread.py`, `_own_unread`) : l'état de la VM illisible, la levée fait ce
qu'elle peut (les règles retrouvées par leur nom sont retirées, comme avant) puis dit
`release_partial` et pourquoi — dit une fois : une raison qui nomme déjà le fichier (VM supprimée,
I7S ; carte en quarantaine, SEC4b) en tient lieu —, le fichier gardé tel quel. Ceux qui lisent
l'état suivent la même règle : `reset --from-azure` (`swept_partial`, l'aperçu compris),
`verify_release` (`unreadable` : `glorfindel release`, qui la demande d'abord, lisait « vérifié » et
effaçait le fichier, « No active isolation found on NSG — state cleared »), `glorfindel reset` sans
`--from-azure` (« Nothing to reset » : il ne lisait que les états lisibles ; il lance la levée).
`_clear_isolation_state` n'efface jamais un fichier illisible, qui que ce soit qui le demande
(l'adaptateur AWS compris). Réparé, la reprise reprend le chemin normal ; retiré par l'opérateur, ce
qu'il nommait est perdu — le message le dit (« après avoir cherché les règles glorfindel-iso de ses
cartes »). L'oracle inchangé ; aucune règle de la machine ajoutée : une règle « l'état de la VM
devient illisible » ferait juger I8 (« une isolation sur Azure sans état ») sur un état que le test
a lui-même rendu illisible — l'oracle lit l'état par `_load_isolation_state`, illisible = absent —,
et la double panne demande la séquence d'I3R. **Figée** :
`test_a_partial_release_whose_state_turns_unreadable_never_says_released` (`test_invariant_regressions.py`,
par l'état et l'état perdu avant, Db--01 aux deux cartes sur un NSG à elles — une carte nue attend
déjà l'état illisible, SEC4b —, la levée d'I3R freinée une fois par un 429 sur la suppression d'une
de ses règles sur le NSG de quarantaine, l'état rendu illisible, la levée rejouée, puis l'état
réparé) : rouge sur `main` 4f0c3a5 par l'oracle inchangé, « I3: release said released, …/Db--01 is
not back to its design », les deux. **Après la fusion d'I3C** (#436, #452) : les deux variantes
tombaient (I8 sur l'état que le test venait de casser ; une première levée qui n'était plus
partielle). Non pas un défaut : les étapes d'I3R (`_I3R_STEPS`) n'atteignent plus le monde d'I3R —
la réaffirmation n'y réécrivait l'isolation sur le NSG de quarantaine que parce qu'une disparition
dite sous l'id en minuscules n'était pas lue « déjà dite », ce qu'I3C corrige (tracé : plus aucune
règle `glorfindel-iso` sur le NSG de quarantaine après les étapes) ; les 429 tirés tombaient alors
ailleurs, une carte restait en quarantaine, et I8 lisait « sans état » le fichier que le test avait
rendu illisible. Le monde est maintenant posé comme la graine 67 l'avait laissé, sans dépendre de ce
défaut : Db--01 isolée, notre tag retiré du NSG de quarantaine, Db--01 isolée de nouveau (ses paires
sur le NSG que portent ses cartes, la quarantaine elle-même : ce que faisait cette passe), le tag
remis. Rouge sur `main` f20d3c8 sans le correctif d'I3U, pour la même raison (« I3: release said
released »), les deux variantes ; vert avec. **Tests unitaires** (`test_release_away.py`, neuf, tous rouges
sur `main`) : la double panne de la sonde (sans état et par l'état, redite deux fois, puis réparée),
une isolation par règles (retirées, le fichier gardé, puis retiré par l'opérateur), la vérification,
`glorfindel release` et `glorfindel reset` (code 2, le fichier gardé), `reset --from-azure` et son
aperçu, l'effacement. **Mutants M3131–M3135** : la levée dit `released` quand rien d'autre n'a échoué
(M3131), sans la raison (M3132), la vérification aveugle (M3133), le reset aveugle (M3134), le reset
simple « Nothing to reset » (M3135) : 5/5 à chaque tour (deux tours). M1253 réancré (la condition
perd `failed`). **M1254 masqué, puis de nouveau mesuré** : son test cassait l'état de la VM levée, que
la levée dit maintenant ; il casse aussi celui d'une autre VM (le sien perdu), M1254 pris 2/2. Les
130 mutants des quatre fichiers touchés, un tour : 117 pris ; parmi les autres, M36 et M1552
survivent aussi sur `main` 4f0c3a5 (M36, mêmes graines 1..6, sur la base et la branche ; M1552, ses
tests sur une copie de la base), le reste « fixed-only » ou équivalent comme avant.
`release.py` passe à 498 lignes, `sweep.py` à 499.
**Mesures.** Invariants, `--hypothesis-seed=N` : à 60 séquences, N = 1..40 et 61..80 (la graine 67
d'I3R comprise), 60/60 vertes ; à 500, N = 1..8, 8/8 vertes.
**Après la relecture d'I3U** (« ok », trois corrections). (1) **La porte de sortie dit où
chercher** : « après avoir cherché les règles glorfindel-iso de ses cartes » ne disait pas où ; un
opérateur aurait regardé les NSG que portent les cartes aujourd'hui, rien trouvé, retiré le fichier,
et la levée suivante aurait dit `released`, la paire encore sur le NSG de quarantaine. Le message nomme
maintenant `nsg-glorfindel-quarantine-<région>` et son groupe (`_quarantine_hint`, `away.py` : la
région lue sur les cartes, le groupe de la configuration, sinon celui de la VM ; lu seulement quand
l'état est illisible). Et la mise en garde ne disparaît plus avec le dédoublonnage : quand le message
SEC4b d'une carte nomme déjà le fichier, la raison n'est pas redite, la mise en garde a sa ligne.
Tests : la double panne vérifie le NSG nommé ;
`test_the_warning_stays_when_a_nics_message_names_the_unreadable_file`. (2) **La garde de
`_clear_isolation_state` mesurée** : M3190 (la garde retirée) ; M3191 (la mise en garde avalée par le
dédoublonnage). M3131–M3135, M3190, M3191 : 7/7 à chaque tour (deux tours) ; M3132–M3134 réancrés (les
appels passent par `self._unread`). (3) `docs/fichiers-cles.md` : vrai pour Azure ; l'adaptateur AWS
garde le fichier mais dit encore `released`. `release.py` 497 lignes, `sweep.py` 498, `state.py` 497,
`unread.py` 29.
**Reste ouvert** (fermé depuis par I3V, plus bas) : `verify_release` ne cherche pas sur le NSG de quarantaine quitté qu'un état
**lisible** nomme (`quarantines_left`) — `glorfindel release` y lit « vérifié » et efface l'état, la
paire restée (mesuré sur le faux Azure, hors du lot). L'adaptateur AWS
(`glorfindel/providers/aws/isolation.py`) garde le fichier illisible (`_clear_isolation_state`) mais
sa levée dit encore `released` sur lui.

**I3V (03/11, #450) : une levée partielle relancée ne dit jamais « vérifiée » tant que sa quarantaine
quittée garde ses règles.** Relevé par la relecture d'I3U (sa sonde sur le faux Azure, reprise ici en tests). Une
levée partielle (I3R) laisse un état **lisible** qui dit où chercher encore : `quarantines_left`, ou le placement
par règles posé sur le NSG de quarantaine (l'isolation écrite là pendant qu'il avait perdu notre tag) dont la
suppression a échoué. La CLI conseille de relancer `glorfindel release`, et l'approbation de la console lance la
même commande ; celle-ci demande d'abord `verify_release`, qui ne regardait que les NSG que portent les cartes
maintenant : « vérifié », l'état effacé, « No active isolation found on NSG — state cleared », code 0, la levée —
qui, elle, savait y chercher — jamais lancée. Une panne suffit. **Pourquoi la machine ne le voyait pas** : elle ne
lançait pas la CLI, et son oracle juge `verify_release` par les flux (`_check_claims`) — une paire sur un NSG qui ne
gouverne plus la carte n'ouvre ni ne ferme rien ; c'est l'effacement de l'état qui fait d'une vérification fausse
une levée dite faite. **Correctif** (`glorfindel/providers/azure/away.py`, `_out_of_sight_views`,
`_out_of_sight_seen`) : `verify_release` lit là où la levée cherche, sur les NSG qu'une carte ne porte plus — le
NSG de quarantaine quitté (`_quarantines_left` : la clé de l'état partiel, un placement de quarantaine) et le NSG
d'un placement par règles de l'état —, la carte vue comme sur un NSG partagé (son empreinte, ou un ancien nom visant
ses adresses : jamais la règle d'une autre carte). Trouvée : « non vérifié », la règle nommée avec son NSG ; un NSG
illisible : « lecture impossible » (A0). Pas un NSG qui gouverne encore la carte (lu avec les autres), ni la
quarantaine où elle est encore (« NSG de quarantaine attaché »). La commande lance donc la levée : la paire retirée,
`released` ; ou `release_partial`, code 2, l'état gardé ; l'approbation de la console suit son code de sortie,
puis sa propre vérification. `reset --from-azure` lit les mêmes NSG (`_out_of_sight_views`, aperçu compris) et y
retire la paire. La réaffirmation n'a rien à y lire : un état qui porte `release_failed` est laissé à l'opérateur
(`_held_by_an_operation`). `glorfindel reset --dry-run` (sans `--from-azure`) lançait la levée en aperçu et
disait « ✓ Reset complete — <vm> is clean » : il dit « DRY RUN — aucune modification » et ce que le reset ferait,
sans rien lire sur Azure. **Découpage d'abord** (un commit à part, sans changement de comportement) : `release.py`
(497 lignes) et `sweep.py` (498) touchaient la limite de 500 ; la VM supprimée (`_known_nics`, `_gone_vm_unknown`,
`_gone_nic_check`, `_gone_vm_rules`) passe dans `gone.py`, les cartes nues du reset (`_reset_bare_nics`,
`_reset_put_back_bare`) dans `reset_bare.py`, par la façade et `AzureConnector` ; chaque ligne déplacée telle
quelle (vérifié ligne à ligne), dix-sept mutants réancrés (`GONE`, `RBARE`) ; la suite verte (5 814). `release.py`
389 lignes, `sweep.py` 437 (434 au découpage), `away.py` 210, `verify.py` 340. **La règle de la machine** (A0 : une règle ajoutée, l'oracle inchangé) :
`release_by_the_cli` — `glorfindel release <vm> --yes` sur le connecteur de la machine, son code de sortie lu comme
le statut de la levée (0 : `released` ; 2 : `release_partial`, les lignes listées comme ce qui reste), jugé comme
`release` (`_release` : I3 par `_released`, I8, I4, ce qui est gardé dit). **Figée** :
`test_a_partial_release_run_again_by_the_cli_never_says_released_with_its_pair_left` (`test_invariant_regressions.py`,
par l'état et l'état perdu avant : le monde d'I3R, la levée freinée une fois par un 429 sur la suppression d'une
paire sur le NSG de quarantaine, puis `release_by_the_cli`) : rouge sur le code de `main` 1a3f6a3, les deux, par
l'oracle inchangé (« I3: release said released, …/Db--01 is not back to its design »). Par l'état, la paire n'est
nommée que par le placement par règles, pas par `quarantines_left` : lire `quarantines_left` seul la laissait rouge.
**Les séquences d'I3R, refaites** : `test_a_nics_rules_on_the_quarantine_nsg_it_left_go_with_the_release` et
`…_go_once_the_operator_gives_its_original`, mesurées avec la levée aveugle au NSG de quarantaine quitté (M3060, le
correctif d'I3R retiré) : **vertes toutes deux** — depuis I3C, `_I3R_STEPS` ne laissaient plus aucune règle sur le
NSG de quarantaine, elles ne prouvaient plus rien. Leur monde est reconstruit comme I3U l'avait fait (`_i3r_world`,
partagé avec la séquence d'I3U et celle-ci : isoler, retirer le tag `managed-by`, isoler encore, remettre le tag),
puis l'état perdu et la levée (les tags du NSG de quarantaine perdus aussi pour la seconde, l'opérateur les rendant,
I7) : rouges toutes deux sous M3060, « I3: release said released », vertes avec le correctif. `_I3R_STEPS` retirées.
**Tests unitaires** (`test_release_away.py`, onze, dix rouges sur `main`) : la vérification après une levée
partielle (sans état et par l'état), un NSG quitté illisible, la règle d'une autre carte au même endroit (verte sur
`main` : garde le correctif de trop en faire), `glorfindel release` qui retire la paire, puis qui sort en 2 quand
elle reste, `reset --from-azure` et son aperçu, le NSG d'un placement par règles (la vérification, le reset),
`reset --dry-run`. **Mutants M3192–M3198** : la
vérification aveugle aux NSG hors de vue (M3192), le NSG de quarantaine quitté jamais relu (M3193), le NSG d'un
placement par règles jamais relu (M3194), un NSG hors de vue illisible lu « rien » (M3195), le reset aveugle
(M3196), `reset --dry-run` qui dit « clean » (M3197), la règle d'une autre carte comptée (M3198) : 7/7 à chaque
tour (deux tours). **Mesures, sur `cf1861b`** (la branche avant la fusion de `main`, I3G et SEC17 absents) :
`pytest` complet, 5 827 réussis, 7 sautés (5 814 au découpage) ; `scripts/mutant_anchors.py`, 2 301 mutants sans
faute ; les mutants déplacés et voisins (les dix-sept réancrés, M3060–M3069, M3131–M3135, M3190, M3191), deux
tours : 32/34 pris à chaque tour, M39 et M41 « fixed-only » (pris par leurs séquences figées, la machine à 60 les
manque ; M01–M41 varient selon le tirage, comme noté plus haut) ; invariants, `--hypothesis-seed=N`, la règle
ajoutée : à 60 séquences, N = 1..80, 78/80 vertes, à 500, N = 1..3, 3/3 vertes. Les graines 29 et 73 tombaient à
60 sur `cf1861b`, et sont vertes sur `1be01d3` (la fusion) comme sur `main` `d4a973e` : les tirages ont changé avec
les règles d'I3G, ce qui ne dit rien des défauts. Leurs séquences réduites, tirages compris, figées hors du dépôt et
rejouées : **la graine 73** (I4 : « an operation on …/rg-app1/…/web cut off …/rg-app1/…/api » — une ancienne
isolation de web, sa règle à nom fixe retournée en autorisation (`tamper_with_our_rule`, `access`), l'homonyme
de rg-app2 supprimé, puis `an_old_isolations_vm_isolated_again` : api créée sur le NSG de web, web isolée de
nouveau, levée) tombe à chaque essai sur `1a3f6a3`, `31a2e38`, `d4a973e`, `cf1861b` et `1be01d3` : le défaut
existe sur `main`, hors du lot, laissé à I4G (#460) ; **la graine 29** (L1 : « the block on …/rg-app2/…/web
vanished from Azure; the reassertion neither put it back nor said so », après `block_perimeter`, `race`
isoler/lever, `block_then_isolate` deux fois, `taken_up_by_its_lowercase_id`, `operator_acknowledges`,
`block_turned_then_reasserted`) tombe une fois sur deux environ, sur `1a3f6a3` (2/6), `d4a973e` (3/6) comme sur
`1be01d3` (3/6) : elle n'est pas déterministe (le premier essai d'Hypothesis l'avait dit,
« FlakyStrategyDefinition ») ; le défaut existe sur `main`, laissé à L1G (#461). Aucune des deux ne tire
`release_by_the_cli` ni le reset. **Après la fusion, sur `1be01d3`** : `pytest` complet, 5 910 réussis, 7 sautés ;
`ruff` propre ; `scripts/mutant_anchors.py`, 2 335 mutants, sans faute.
**Reste ouvert** : le reset ne cherchait pas sur le NSG de quarantaine qu'il fait quitter lui-même, dans le même
passage, à une carte encore en quarantaine (I3R) — fermé par ISO24 (#392), qui ferme aussi un trou de la
lecture hors de vue (relecture d'ISO24) : la paire d'une autre carte de la VM restée dans la quarantaine y
était retirée par la lecture d'une carte sortie, l'autre ouverte (M430) ; l'adaptateur AWS dit encore `released` sur un état illisible
(I3U).

**I4G (03/11, #460) : une opération sur une VM ne coupe jamais une autre VM, par une ancienne isolation retournée
en autorisation.** La graine 73 à 60 séquences, laissée par I3V (ci-dessus) : rouge à chaque essai sur `main`
jusqu'à `1be01d3`, verte ensuite à 60 parce que les tirages ont changé avec les règles d'I3G — le défaut restait.
**La séquence** (trois étapes, ses tirages tels qu'Hypothesis les a réduits) : web sur un NSG à elle, isolée là par
une ancienne version (le refus total à nom fixe, `glorfindel-isolation-deny-all` et `-out`, son état à un seul NSG
gardé : `legacy=('web-nic', True)`), les autres cartes nues, sans quarantaine ; quelqu'un retourne le refus entrant
en autorisation (`tamper_with_our_rule`, `access`) ; l'homonyme de rg-app2 supprimé (son adresse libérée) ; puis
`an_old_isolations_vm_isolated_again` : api créée sur le NSG de web, à cette adresse, web isolée de nouveau (l'état
ancien gardé sous `legacy`, I4E), levée. I4 : « an operation on …/web cut off …/api » — api perdait l'entrant
depuis l'extérieur (22, 443) que l'allow lui ouvrait. **La cause** : la levée défait l'enregistrement ancien
(`older.py`, `_undo_older`) par ses noms, chacun demandé d'abord à la garde (`turned._held_by_turned`, I4B : une
règle à notre nom passée en allow qui ouvre une autre carte vivante reste). Mais la garde ne connaissait nos règles
qu'à deux préfixes, `glorfindel-iso-` et `glorfindel-block-` (`_turned_allows`) : `glorfindel-isolation-…` n'en est
pas un. Aucune règle retournée trouvée, `_turned_guard` rendait « rien à garder » sans lire la règle demandée —
`_opens_another`, qui l'aurait gardée (sur `*`, api derrière ce NSG), jamais appelé —, et l'allow partait par son
nom. Le reset (`sweep_vm_rules`, `legacy_named`) faisait de même. **Pourquoi l'oracle avait raison** (A0) : il ne
lit pas cette allow comme le refus qu'elle était (`_world`, `untampered` : un nom d'ancienne version retourné ne
se distingue pas de celui d'un homonyme) ; elle est à quelqu'un, elle ouvre api, et une levée de web ne change rien
pour api — sauf rouvrir ce que seul un reste de web fermait (`reopenable`). **Correctif**
(`glorfindel/providers/azure/turned.py`) : deux listes de noms. `_OLDER_NAMES` (`glorfindel-isolation-deny-all` —
le nom fixe, `-out`, le suffixe d'une VM) : une telle règle passée en allow fait lire la garde quand on demande à
la retirer par ce nom — `_turned_guard` ne sort plus d'emblée, `_opens_another` la juge. L'allow reste, dite
(« gardée : notre règle glorfindel-isolation-deny-all, retournée en autorisation par quelqu'un, vise * — toutes
les cartes derrière ce NSG, dont api-nic-4 »), `release_partial` ou `swept_partial`, l'état gardé ; le refus de la
paire part. `_TURNED_NAMES` (`glorfindel-iso-`, `glorfindel-block-`) reste seul pour I5Q, ce qu'un refus retient
derrière lui (le balayage des orphelines, `_turned_still`, la levée d'une VM supprimée, `_cuts_all`, `_waits_for`).
**La relecture 5.5** (« à corriger » sur 3beea571) : la première forme du correctif mettait le nom ancien dans une
seule liste, qui servait aussi à I5Q. Une vraie orpheline (`glorfindel-iso-web-…`, web supprimée, son état perdu)
devant une allow sur `*` sous un nom ancien — le sien, ou celui d'un client qui commence pareil — était gardée, et
la VM qui avait repris l'adresse restait coupée (U1 ; l'oracle, `_behind_turned`, n'exempte que `iso-` et
`block-` : la machine serait tombée en tirant ce monde). Les deux listes séparées, elle part comme sur `main` ;
l'exemption de l'oracle n'est pas étendue (ce serait restreindre U1, A0). La relecture a relevé aussi la consigne :
« la remettre en refus », dite d'un refus total ou d'une règle sur `*`, couperait toutes les cartes derrière son
NSG, celle qu'elle ouvre comprise ; elle dit alors « la retirer à la main si elle n'est plus voulue ; si une autre
VM a besoin de ce flux, le recréer sous un nom à elle, puis relancer » (`_opens_text`). **Reste ouvert** (relevé
par la relecture, déjà sur `main`) : la promotion d'un blocage en périmètre (`blocks.py`, `replace=True`) retire
les règles de blocage par VM sans demander la garde — une d'elles retournée en allow, qui ouvre une autre VM hors
du périmètre (un NSG de carte partagé entre deux subnets), partirait ; la machine ne le juge pas (un blocage est
jugé sans les flux de l'attaquant, `perimeter=True`). Laissé à un lot (I4P, ci-dessous).
Aucune règle de la machine ajoutée, retirée ni restreinte : `an_old_isolations_vm_isolated_again` (I4E) la tirait
déjà. **Figée** : `test_an_older_isolations_release_never_cuts_off_the_vm_its_turned_deny_all_lets_in`
(`test_invariant_regressions.py`, rejouée sans Hypothesis par `_run`) : rouge sur le code de `main` 5482fc1, par
l'oracle inchangé, verte après. **Tests unitaires** (`test_turned_names.py`, dix-huit) : chaque
forme du nom retournée en allow est lue pour son propre retrait (le nom fixe, `-out`, suffixé, suffixé `-out`),
jamais parmi ce qu'un refus retient (I5Q) ; un refus sous ce nom ou une allow du client n'y sont pas ; la levée et le reset de web gardent l'allow pour api et
le disent, le refus de la paire part (le nom fixe entrant, le nom fixe `-out`, le nom suffixé) ; rien de retourné,
la paire part et la levée dit `released` (verte sur `main` : garde le correctif de trop en faire) ; la sonde de la
relecture, une vraie orpheline devant une allow sous un nom ancien, retirée (U1 : trois noms, verte sur `main`,
rouge sur 3beea571) ; la consigne, jamais « la remettre en refus » pour `*` ou un refus total. **Mutants
M3270–M3275** : le nom ancien jamais lu pour son retrait (M3270, la cause), le nom suffixé oublié (M3271), le nom
`-out` oublié (M3272), le nom ancien compté pour I5Q (M3273, la régression de la première forme), la consigne de
remettre en refus une règle sur `*` (M3274) ou un refus total (M3275).
**Mesures d'I4G.** Invariants, `--hypothesis-seed=N`, six à la fois : à 60 séquences, N = 73, 29, 1..18,
**20/20 vertes** ; à 500, N = 73, 29, 7, 25, **4/4 vertes** (la graine 73 ne retombait plus à 60 sur `main` depuis
I3G : seule la séquence figée prouve le correctif). Mutants M3270–M3272 : 3/3 par leurs tests à chaque tour (deux
tours) ; les voisins sur `turned.py` et `older.py` (M1731, M1733, M1736, M1742, M1743, M1747, M1890, M1895–M1897,
M1903, M1967, M1968, M2320–M2322) : 16/16, un tour. `pytest` complet : 5 928 réussis, 7 sautés ; `ruff` propre ;
`scripts/mutant_anchors.py` : 2 340 mutants, sans faute. **Après la relecture** (les deux listes, la consigne) :
M3270–M3275 et les seize voisins, 22/22 à chaque tour (deux tours) ; invariants à 60, N = 73, 29, 101, 202, 303,
404, 505, 606, **8/8 vertes** ; `pytest` complet : 5 935 réussis, 7 sautés ; `ruff` propre ;
`scripts/mutant_anchors.py` : 2 343 mutants, sans faute.

**I4P (03/11, #466) : la promotion d'un blocage en blocage de sous-réseau ne coupe jamais une autre VM.** Le point
ouvert de la relecture d'I4G, déjà sur `main`. **Le défaut** : promu (`block_suspicious_ip(scope="subnet",
replace=True)`), un blocage par VM retirait ses règles par carte par leurs noms (`begin_delete`, les erreurs avalées),
sans la garde que demande tout autre retrait par son nom (`turned._held_by_turned`, I4B). L'une d'elles retournée en
autorisation par quelqu'un, qui laisse l'attaquant joindre une autre VM hors du périmètre (le périmètre ne couvre que
le subnet de la carte primaire, RB1) — l'adresse qu'elle vise reprise par une carte d'un autre subnet sur le même NSG
de carte, ou ce NSG donné depuis à une VM d'un autre subnet —, partait : cette VM perdait ce que l'allow lui ouvrait.
**Pourquoi la machine ne le voyait pas** : un blocage de périmètre était jugé sans les flux de l'attaquant des autres
VM (`_others_unchanged(perimeter=True)` : il les ferme sur son subnet, par conception), et `tamper_with_our_rule` ne
change que l'accès, le port ou le protocole — la source reste l'attaquant : tout ce que l'allow ouvre est un flux de
l'attaquant. **La propriété ajoutée** (A0 : rien de retiré ni de restreint) : I4 disait déjà « un blocage de périmètre
ferme les flux de l'attaquant sur son subnet, **et seulement ceux-là** » ; la machine le vérifie maintenant
(`_cut_by_the_perimeter_alone`) — d'une autre VM, l'opération ne coupe un flux de l'attaquant que si les règles de
périmètre qu'elle a écrites (le journal des écritures du faux, le nom de l'IP seule) le ferment : le monde tel que
l'opération l'a trouvé (`world_before`), ces règles ajoutées telles qu'elles sont maintenant. Ce qui était comparé
avant l'est toujours (`_only_sealed` sur le reste) ; une VM en quarantaine est exemptée comme là. Elle ne restreint
rien : elle ajoute une comparaison là où il n'y en avait aucune. **La règle qui pose ce monde**
(`promoted_beside_a_turned_block`) : une VM bloquée pour elle-même, une de ses règles de blocage retournée en allow,
l'adresse de la carte rendue ou non, une nouvelle VM sur **un autre subnet** de la région, sur le NSG de cette règle
(et la plus basse adresse libre, souvent l'ancienne), puis la promotion, sans faute. Tirées une à une, ces étapes ne se
rencontraient jamais : la machine crée une VM sur le premier subnet de sa région seulement (`_create_vm` prend
maintenant un `subnet`, que seule cette règle donne : les tirages des autres règles ne changent pas). Sur `main`
4ed889d, à 60 séquences, graines 1..8 : la graine 3 tombe par cette règle (« I4: a perimeter block on …/web cut off
…/batch », la sortie vers l'attaquant d'une VM qui a reçu le NSG du subnet comme NSG de carte : la règle `-out`
retournée y précède le `-out` du périmètre) ; sans la règle, la propriété seule, les huit graines passent — le cas
était trop rare. **La règle restreinte aux NSG de carte**, après la fusion de L1Qs (#469) : à 500, graine 7, elle
posait le NSG d'un subnet sur la carte d'une VM d'un autre subnet, et la réaffirmation à un mode par VM de L1Qs
(I5) tombait — « the reassertion acted on …/api in human_only », un périmètre reposé pour une VM `non_disruptive`
sur ce NSG coupant la sortie d'api, `human_only`. Le code fait ce qu'Azure fait (le NSG gouverne aussi cette
carte) ; c'est l'exemption de l'oracle qui lit « partagé avec une VM qui écrit » comme « derrière ce subnet »
seulement (`_shared_with_writers`). L'étendre aurait relâché I5 (A0) : la règle ne pose plus ce monde, que nulle
autre ne tire, et le point est rendu à l'Orchestre (repris par I5S, ci-dessous, sur décision de Jonathan : l'oracle
élargi et borné, la restriction levée). Restreinte, sur `main` 19d802d, elle fait tomber la graine 7 à
500 (« I4: a perimeter block on …/web cut off …/api », SSH depuis l'attaquant, le NSG de web donné à api sur le
subnet data) ; à 60, graines 1..10, aucune. **Trois séquences figées**, rouges sur `main` (`test_invariant_regressions.py`) :
`test_the_promotion_never_cuts_off_the_vm_off_the_perimeter_a_turned_block_rule_lets_in` (les règles d'avant I4P
seules : web et la seconde carte de Db--01 sur le NSG tier, celle-ci sur le subnet data ; web bloquée, sa règle
entrante retournée, l'adresse de web changée, 10.0.0.4 donnée à la carte de Db--01, la promotion — « I4: a perimeter
block on …/web cut off …/Db--01 », SSH depuis l'attaquant) et
`test_the_promotion_never_cuts_off_a_vm_whose_way_out_a_turned_rule_opens_before_the_perimeter` (la graine 3,
réduite par Hypothesis, rejouée pas à pas : la règle ne pose plus ce monde) et
`test_the_promotion_never_cuts_off_a_vm_given_the_nics_nsg_on_another_subnet` (la graine 7 à 500, la règle
restreinte). **Le correctif** (`providers/azure/perimeter.py`, `_promote`, appelé par
`blocks._block_ip_subnet`) : chacune des deux règles d'une paire est demandée à la garde ; l'une gardée, **la paire
reste entière**, sur Azure et dans l'état (son placement gardé, pour le déblocage, qui redemande la garde : gardée de
nouveau, `unblock_partial`) — à moitié retirée, la passe suivante aurait lu notre propre retrait comme une
disparition. Un retrait qui échoue arrête ceux de la paire (`_delete_rule`, l'erreur dite) : la première refusée, la seconde n'est pas tentée, la paire reste entière ; la seconde refusée, la première est partie — dans les deux cas le placement reste dans l'état et le déblocage le relit (avant : avalé, la règle
restée sur Azure, son placement sorti de l'état). Une entrée ancienne à règle unique passe par la même garde ; gardée,
elle devient un placement de la carte primaire. **Le contrat de compte rendu** : le statut reste celui de la VM —
`blocked` (ou `blocked_partial` pour une carte hors du périmètre, RB1) : le périmètre coupe l'attaquant de cette VM,
quoi que la règle gardée laisse passer ailleurs, comme le blocage par VM d'I4A garde `blocked` avec `left_rules` ; ce
qui reste est dit comme le déblocage le dit (I4B) — `kept_rules` (« rg-net/nsg-tier/glorfindel-block-… gardée : notre
règle …, retournée en autorisation par quelqu'un, vise 10.0.0.4 — l'adresse de … maintenant : … »), repris dans
`note` —, et absent de `promoted_from`. **La consigne** (`turned._opens_text`) : « la remettre en refus » n'est dite que
d'une règle de blocage (`glorfindel-block-`) sur une adresse — remise en refus, elle ne coupe que l'attaquant de la VM
qu'elle ouvre ; une règle d'isolation (`glorfindel-iso-`) sur l'adresse d'une autre carte vivante couperait tous les
flux de cette VM de son côté ; sur `*` ou un refus total ancien, toutes les cartes derrière le NSG (I4G). Le commentaire
du cas `("glorfindel-iso-web-web-nic-8b70f2", "10.0.0.5", True)` de `test_turned_names.py` (« a deny there cuts only
it ») disait l'inverse de ce qu'il faisait : le cas attend maintenant `False`, et les cas d'un blocage (`True` sur une
adresse, `False` sur `*`) sont ajoutés. **Tests unitaires** (`test_promotion_guard.py`, six) : le cas du lot sur un NSG
tier et sur le NSG de web donné à batch depuis (batch garde ses flux, la paire entière, `blocked`, la règle dite, le
placement dans l'état, le déblocage `unblock_partial` sans couper batch) ; rien de retourné, la paire part
(`promoted_from`, verte sur `main` : garde le correctif de trop en faire) ; retournée mais visant l'adresse de web
encore, elle part (verte sur `main`) ; un retrait refusé, dit, la seconde suppression jamais tentée après un premier refus, le placement relu par le déblocage (deux cas) ; une entrée ancienne, gardée. **Mutants
M3350–M3358** : la garde jamais demandée (M3350, la cause), la paire gardée sortie de l'état (M3351), la paire à moitié
retirée (M3352), rien dit (M3353), un retrait en échec avalé (M3354), l'entrée ancienne sans garde (M3355), la règle
`-out` jamais demandée (M3356, la séquence de la graine 3), la consigne de remettre en refus une règle d'isolation
(M3357), toute paire gardée (M3358). M1635, M3274 et M3275 suivent leurs lignes déplacées (`perimeter.py`, la
nouvelle consigne), leur sens inchangé.
**La relecture 5.5** (« ok » sur 814d15a) a relevé deux points, corrigés. (1) **La consigne d'I5Q**
(`turned._turned_text`, le défaut déjà sur `main`) : un refus orphelin d'un blocage — l'attaquant seul — sur l'adresse
d'une carte vivante, gardé pour une règle `glorfindel-iso-` retournée qui vise cette adresse (`_turned_behind` ne
regarde pas le genre du nom), disait « la remettre en refus » : remise en refus, la règle d'isolation couperait tous
les flux de cette VM de son côté. La condition est celle de `_opens_text` : « remettre en refus » pour une règle de
blocage sur ses adresses seulement, sinon la retirer à la main ou recréer le flux sous un nom à elle
(`_turned_behind` rend aussi les valeurs de la règle). Tests (`test_turned_names.py`) : la consigne, six cas, et le
cas de bout en bout — le blocage de web sur le NSG du subnet, web supprimée, son état perdu, batch à 10.0.0.4 isolée
puis son état perdu, sa règle d'isolation entrante retournée, une passe de la watch : le refus orphelin gardé, sa
carte nomme la règle d'isolation sans jamais dire de la remettre en refus (rouge avant). Mutant **M3359** (la
consigne pour toute règle sauf sur `*`). (2) **Un retrait qui échoue** : la doc disait « garde la paire » ; la
seconde suppression était tentée après un premier refus. Elle ne l'est plus (`next` sur les retraits) : la première
refusée, la paire reste entière ; la seconde refusée, la première est partie et le placement reste, relu par le
déblocage — deux cas figés (`test_promotion_guard.py`), le déblocage les retire une fois le refus levé ; M3354 suit
sa ligne.
**Mesures d'I4P**, sur la tête rendue (après la fusion de `main` fe492e0, DG-d). Invariants,
`--hypothesis-seed=N` : à 60 séquences, N = 1..18, 73, 101, **20/20 vertes** ; à 500, N = 1, 3, 7, 8675, **4/4
vertes**. Avant la restriction de la règle, à 500, la graine 7 tombait sur l'exemption d'I5 dite plus haut, et la
graine 42 sur L1 (« the block on …/rg-app1/…/web vanished from Azure; the reassertion neither put it back nor said
so ») dans une séquence de quatorze étapes sans aucune promotion ni la règle d'I4P — un défaut hors du lot, comme
celui de la graine 29 laissé à L1G (#461) ; non rejoué depuis, la base d'exemples restée vide. Mutants
M3350–M3359 : 10/10 par leurs tests à chaque tour (deux tours, M3350, M3352, M3354 et M3359 mesurés de nouveau
après la relecture) ; M1635, M3270–M3275 : 7/7 (deux tours) ; les quarante voisins sur `blocks.py`, `perimeter.py`
et `turned.py` (RB1, I3P, I4A–I4D, I5Q, I5R, U7D, SEC2) : 40/40, un tour. `pytest` complet : 6 073 réussis, 7 sautés, 2 `xfail` (de L1Qs) ; `ruff`
propre ; `scripts/mutant_anchors.py` : 2 396 mutants, sans faute.

**I5S (03/11, #477) : l'oracle I5 par VM reconnaît un NSG de périmètre porté comme NSG de carte — élargi, borné,
et la branche du sous-réseau durcie.** Le point rendu par I4P. **La décision de Jonathan** (03/11, option a, au
titre d'A0) : élargir l'oracle, avec des bornes. C'est le seul lot où un oracle s'élargit ; rien de Glorfindel n'est
touché. **Le cas** : une VM en `human_only` porte, comme NSG de carte, le NSG de sous-réseau sur lequel une VM qui
écrit (`non_disruptive`) tient son périmètre ; la réaffirmation repose ce périmètre et la VM en `human_only` perd
elle aussi sa sortie vers l'attaquant — Azure applique la même règle au même objet NSG, associé au sous-réseau ou à
la carte. Le code a raison ; l'oracle de L1Qs (`_shared_with_writers`) lisait « partagé avec une VM qui écrit » comme
« derrière ce sous-réseau » seulement, et disait « I5: the reassertion acted on …/api in human_only » (la graine 7 à
500, la règle d'I4P sans sa restriction).

**Ce qui s'élargit.** `_shared_with_writers` rend, à côté de `perimeter` (les cartes derrière le NSG de sous-réseau
d'un périmètre d'écrivain) et de `quarantine`, **`perimeter_nic`** : les cartes de la VM en `human_only` dont le
**NSG de carte** est un NSG de périmètre d'un écrivain — lu avant la passe, les écrivains comme avant (ni
`human_only`, ni verrou tenu). Un flux coupé d'une telle carte n'est admis (`_shut_shared`) que si **trois
conditions** tiennent : (1) il va vers l'attaquant ; (2) sa carte est dans `perimeter_nic` ; (3) il est fermé par
**les seules règles de périmètre que la passe a écrites, sur le NSG partagé** — le calcul d'I4P, sorti de
`_cut_by_the_perimeter_alone` en `_closed_by_the_perimeter_alone` : le monde tel que la passe l'a trouvé
(`world_before`), plus les écritures du journal du faux au nom de l'IP seule (`glorfindel-block-<ip>` et son
`-out`), telles qu'elles sont maintenant, et, pour I5, celles-là seules qui sont posées sur un NSG de périmètre
d'un écrivain (`on`, l'ensemble `perimeters` lu avant la passe et gardé dans `shared[vm]`). I4 l'appelle sans ce
filtre, à l'identique. Une règle de ces NSG qui gouverne une carte de `perimeter_nic` est son NSG de carte, ou le
NSG de son sous-réseau — qu'un écrivain tient alors, la carte étant aussi dans `perimeter` : la règle qui ferme est
toujours sur un NSG que la carte partage avec un écrivain. La condition (1) n'est pas impliquée par la (3) : une
paire de l'IP mal écrite (une destination `*`) fermerait des flux qui vont ailleurs ; elle a son contrôle.
**Ce qui se durcit.** La branche du sous-réseau admettait tout flux de l'attaquant d'une carte derrière le
périmètre d'un écrivain, quoi qui le ferme ; elle demande maintenant la même condition (3). Une autre règle que la
passe écrit sur ce NSG — la règle de VM d'un écrivain sur une adresse reprise, ou toute autre — et qui coupe la VM
en `human_only` de l'attaquant n'est plus excusée par le périmètre voisin.
**Ce qui ne bouge pas.** Une carte qui porte un NSG de quarantaine : tout flux admis, comme avant. Aucune règle
écrite ni retirée au nom d'une carte en `human_only`, les NSG de ses cartes inchangés (les deux contrôles de L1Qs).
Ce qui s'ouvre reste dans le dessin, pour toutes. La forme forte d'I5 quand un seul mode vaut pour toutes les VM
(`mixed` faux). `_cut_by_the_perimeter_alone` (I4) rend ce qu'il rendait : son calcul a changé de place, sans filtre.

**La règle d'I4P retrouve sa variante** : `promoted_beside_a_turned_block` pose de nouveau le NSG d'un sous-réseau
sur la carte d'une VM d'un autre sous-réseau (le filtre `k not in subnet_nsgs` retiré). **La graine 7 à 500
figée** (`test_a_writers_perimeter_on_the_nic_of_a_vm_in_human_only_is_shared`, les trois règles telles
qu'Hypothesis les a laissées) : web, sa carte nue, bloquée sur nsg-subnet ; sa règle entrante retournée, son adresse
changée ; api créée sur le sous-réseau data, nsg-subnet pour NSG de carte, à 10.0.0.4 ; la promotion ; puis
`turned_then_address_reused` et `turned_perimeter_left_out`, qui bloque web de rg-app2 sur le même sous-réseau,
retire la paire et lance une passe à un mode par VM — api en `human_only`, web de rg-app2 écrivain : la paire
reposée, la sortie d'api vers l'attaquant (443) se ferme, par elle seule. Rouge sur l'oracle
étroit (`perimeter_nic` vide, mesuré), verte élargi. **Les contrôles de l'oracle** (`test_invariant_regressions.py`,
huit ; web bloquée sur son sous-réseau, Db--01 en `human_only`, db-nic-0 derrière nsg-subnet, db-nic-1 sur le
sous-réseau data, nsg-subnet pour NSG de carte, la paire retirée) : la paire reposée, admise sur les deux cartes —
et refusée sur db-nic-1 par l'oracle d'avant ; une autre règle écrite sur nsg-subnet qui coupe une seule carte de
l'attaquant (son nom quelconque, ou celui d'une règle de VM de web), refusée derrière le sous-réseau comme sur la
carte (quatre cas) ; la paire de l'IP écrite sur nsg-data, qu'aucun écrivain ne tient, refusée — db-nic-1 nue
derrière lui, et db-nic-1 qui porte nsg-subnet comme NSG de carte, la paire de nsg-subnet non reposée (le cas de la
relecture, ci-dessous) ; le `-out` de l'IP écrit sur nsg-subnet vers `*`, qui ferme aussi les sorties vers
internet et le pair latéral, refusé pour celles-là, admis pour celles de l'attaquant seules. **Mutants M3383,
M3384, M3386, M3390–M3392**, sur l'oracle lui-même, mesurés par ces contrôles et la séquence figée : la condition 1
lâchée (M3383, `f[3] != ATTACKER` retiré : la paire à destination `*` passe) ; la paire comptée sur n'importe quel
NSG (M3384, le filtre `on` retiré) ; chaque carte lue comme portant un périmètre d'écrivain (M3386, la condition
2) ; la condition 3 lâchée sur la carte (M3390) ou sur le sous-réseau (M3391 : l'oracle d'avant I5S) ; les règles
de VM d'un écrivain comptées comme règles de périmètre (M3392, le calcul — qui borne aussi I4).
**La relecture 5.5** (« bloquant » sur 714d3558). (1) **La condition 3 n'était pas liée au NSG partagé** :
`closed` comptait la paire de l'IP écrite par la passe sur n'importe quel NSG. db-nic-1 portant nsg-subnet (un
écrivain), la paire de nsg-subnet retirée, la paire écrite sur nsg-data (le NSG de son sous-réseau, qu'aucun
écrivain ne tient) : db-nic-1 perdait ses sorties 443 vers l'attaquant ; l'oracle d'avant I5S refusait, celui de
714d3558 admettait — un refus relâché, qui masquait la classe de M2995 (le premier temps qui écrit la paire d'une
entrée en `human_only`) dès que la carte porte aussi le NSG d'un écrivain dont la paire n'est pas reposée.
Corrigé : le filtre `on` (ci-dessus), dans les deux branches ; le contrôle et M3384 ajoutés. (2) La justification
« la condition 1 est impliquée par la 3 » était inexacte (une paire à destination `*`) : son contrôle et M3383
ajoutés.
**Mesures d'I5S** (la branche d'I4P, 09b4e4f, plus ce lot). Avant l'élargissement, la restriction levée : à 500, la
graine 7 tombe sur I5 (« …/api in human_only », la sortie 443 d'api-nic vers l'attaquant). Après : invariants,
`--hypothesis-seed=N`, à 60 séquences, N = 1..18, 73, 101, **20/20 vertes** ; à 500, N = 1, 3, 7, 8675, **4/4
vertes**. **Le durcissement n'a rien fait tomber** : aucune graine ne montre une coupure d'une VM en `human_only`
par autre chose que le seul périmètre reposé. Sur la graine 7 à 500 (`GLORFINDEL_INVARIANT_STATS`), la branche du
sous-réseau, durcie, est atteinte 18 fois, la branche de la carte, élargie, 2 fois ; une passe à un mode par VM,
336 fois. Mutants M3386, M3390–M3392 : **4/4 par leurs tests à chaque tour** (deux tours). `pytest` complet :
6 120 réussis, 7 sautés, 2 `xfail` (de L1Qs) ; `ruff` propre ; `scripts/mutant_anchors.py` : 2 444 mutants, sans
faute.
**Mesures après la relecture** (le filtre `on`, 39952ec). À 60 séquences, N = 1..18, 73, 101, **20/20 vertes**. À
500, N = 1, 2, 3, 5, 7, 11, **6/6 vertes** (graine 7 : la branche du sous-réseau atteinte 18 fois, celle de la carte
2 fois, comme avant le filtre) ; N = 42 et 8675 tombent sur **L1**, hors du lot — « the block on …/rg-app1/…/web
vanished from Azure; the reassertion neither put it back nor said so ». La graine 42 dans
`quarantine_change_comes_back` puis la passe, comme la relecture l'a mesurée (verte sur 09b4e4f, les tirages y
divergent) ; la graine 8675 dans la passe de `turned_perimeter_left_out` (web en `human_only`, après
`operator_acknowledges` et `said_then_back_after_a_full_disk`), signalée par Hypothesis comme instable
(`FlakyFailure` : la séquence ne retombe pas à la relecture), verte à 500 sur 718fc1b. Aucune ne passe par
l'oracle d'I5 ni d'I4 : la famille « carte acquittée » de L1G (#475), à remesurer une fois L1G dans `main`. Mutants
M3383, M3384, M3386, M3390–M3392 : **6/6 à chaque tour** (deux tours). `pytest` complet : 6 122 réussis, 7
sautés, 2 `xfail` ; `ruff` propre ; `scripts/mutant_anchors.py` : 2 446 mutants, sans faute.

**I3C (02/11, #436) : la réaffirmation retrouve ses cartes quelle que soit la casse du nom de la VM.**
Trouvé par I3R (la graine 67 à 60, sa seconde passe), confirmé par sa relecture. **Cause** : les ids
des cartes de la réaffirmation portaient le nom de la VM tel que l'état le donne
(`reassert-{vm}-{_rid_hash(rid)}`, et de même le contournement, la vérification qui échoue, les
règles laissées) ; le hash est en minuscules, le nom non. `active_isolations()` tire le nom du
`resource_id` de l'état, avec sa casse : une VM isolée de nouveau — ou débloquée et bloquée de
nouveau — par son id en minuscules (le `_ResourceId` de Log Analytics) a un état qui la nomme
`db--01`. L'alerte suivante, `reassert-db--01-…`, ne fermait pas la carte `reassert-Db--01-…` (la
comparaison exacte de `_alert`) ; le magasin la fusionnait dans celle-ci (même action, ressource sans
casse, même type) en gardant son id et son texte ; `drift_said` cherchait l'id exact et ne trouvait
rien. En `human_only`, la disparition redite à chaque passe ; hors de lui, reposée après avoir été
dite, « reposée une fois » replié dans une carte qui disait « ne les repose pas ». Avec `web` (aucune
majuscule), la séquence passe. **Correctif** (`glorfindel/reassert.py`, `glorfindel/reassert_cards.py`) :
les ids s'écrivent en minuscules (`_alert_id`, le préfixe du contournement, `_unverified_id`, le préfixe
des règles laissées) ; chaque recherche les lit sans casse (`same_sid`) : la fermeture par `_alert`,
`drift_said`, le dernier mot de l'opérateur (`_last_word`, donc `state_unreadable` aussi — son id, un
condensé déjà en minuscules, ne porte aucun nom), les cartes et la marque du contournement, de la
vérification qui échoue (et sa fermeture quand la VM n'est plus tenue, `unverified_released`), des
règles laissées. **Les cartes en attente sous l'ancien identifiant** (la casse d'origine, écrites
avant le correctif) sont retrouvées : la dérive, fermée avec sa note par l'alerte suivante (après la
mise à jour, un redémarrage : redite une fois, la reprise bruyante de L2C) ; le contournement, la
vérification qui échoue, les règles laissées, lus comme les leurs — en attente, ou acquittés par
l'opérateur, jamais redits ; aucune carte orpheline qui ne se ferme plus. **La règle de la machine**
(A0 : une règle ajoutée, l'oracle inchangé) : `taken_up_by_its_lowercase_id` — une VM (un nom à
majuscules une fois sur deux) isolée ou bloquée par son id canonique, nos règles retirées
(`terraform apply` sur chaque NSG du client qui gouverne ses cartes, la quarantaine vidée si une carte
la porte), une passe ; puis isolée de nouveau, ou débloquée et bloquée de nouveau, par son id en
minuscules, nos règles retirées encore, deux passes, le mode de chacune tiré. **Les oracles de la
machine ne comptent pas une carte redite** : la règle seule, sur `main`, 20/20 graines à 60 vertes
(`main` 4f0c3a5, graines 1 à 20). **La séquence figée**
(`test_a_disappearance_said_by_the_canonical_id_is_said_once_after_the_lowercase_one`, isolation et
blocage, trois passes en `human_only` ou la dernière en `non_disruptive`) rejoue la règle sur Db--01
et juge sur le magasin : la seconde disparition a sa carte, dite une fois, et rien n'est écrit sur
Azure pour elle ensuite — 4/4 rouges sur `main` (« the disappearance said by the lowercase id has no
card of its own »), vertes après. Tests unitaires (`test_reassert.py`) : la disparition dite une fois
par l'id en minuscules, reposée sur sa propre carte, une carte de dérive d'une version antérieure
fermée par la suivante, un contournement, une vérification qui échoue et des règles laissées dites
sous le nom canonique — en attente ou acquittés — retrouvés, une VM à majuscules dite une fois ;
11 rouges sur `main`. **Mutants M3100–M3109** : l'id de dérive garde la casse (M3100), `_alert` compare
exactement (M3101), le dernier mot lu dans la casse seule (M3102, M3103), le préfixe et les cartes du
contournement (M3104, M3105), les cartes de la vérification qui échoue (M3106) et leur fermeture
(M3107), le préfixe et les cartes des règles laissées (M3108, M3109) : 10/10 par leurs tests à chaque tour (deux tours, 60 séquences) — M3100 d'abord 0/2 : la seconde carte, écrite par un état en minuscules, ne le distinguait pas ; le test regarde aussi l'id de la première, 4/4 ensuite (M3100 lit aussi la séquence figée). **M3100 est un test de contrat** : `same_sid` lit les ids sans casse partout, et l'id écrit avec la casse du nom ne change aucun comportement — le mutant est équivalent pour la conduite ; seule l'assertion sur la forme de l'id (écrit en minuscules, en entier) l'attrape. Gardé : la forme écrite est le contrat. Réancrés : M37,
M1259, M1765, M1930, M1931, M1933, M1936, M1937, M1941, M1948, M2931 (leurs lignes lisent l'id en
minuscules) : 10/11 à chaque tour ; M37 (la machine seule) 1/2 puis 2/4, instable à 60 séquences — comme sur `main`, mesuré avant le correctif : 1/4. Un `same_sid` dans `drift_said` est gardé pour l'uniformité, sans
mutant : la dernière carte d'un épisode que ce processus a vu ouvert est toujours écrite par lui,
en minuscules.

**Mesures d'I3C.** Invariants avec la règle, `--hypothesis-seed=N`, 60 séquences, quatre à la fois : N = 1..20, **20/20 vertes** après le correctif — et 20/20 sur `main` 4f0c3a5, la règle ajoutée : le défaut ne casse aucun oracle de la machine, la séquence figée et les tests unitaires le tiennent. `pytest` complet (`main` 4f0c3a5, à jour) : 5 752 réussis, 7 sautés ; `ruff` propre ; `scripts/mutant_anchors.py` : 2 256 mutants, sans faute.

**Après la relecture d'I3C** (sur f587da7, « à corriger »). **Une régression du lot** : les ids prenaient le nom de la VM en minuscules, l'IP telle qu'écrite — et l'id lu dans le magasin passait entier en minuscules avant la comparaison. Un blocage d'une IPv6 écrite en majuscules (`2001:DB8::9` ; `blocks.py` vérifie l'adresse par `blockable_ip` sans garder sa forme normalisée) n'était plus retrouvé : sa carte de vérification qui échoue, le blocage toujours tenu, fermée à chaque passe par `unverified_released` (« Plus d'isolation ni de blocage enregistré », faux) et refaite aussitôt — trois cartes résolues en trois passes, une seule en attente sur `main` ; son contournement redit à chaque passe ; les règles laissées de même. **Correctif** : l'id entier en minuscules (`_alert_id`, `_unverified_id`, les préfixes du contournement et des règles laissées), l'IP comprise. L'IP n'est pas normalisée par `ipaddress` : une carte écrite avec l'IP sous une autre forme (`2001:db8:0::9`) ne serait plus la sienne ; en minuscules, une ancienne carte écrite avec l'IP d'origine reste retrouvée (`same_sid`). Figé : `test_a_block_of_an_ipv6_in_capitals_has_its_own_cards` (la vérification, le contournement, les règles laissées, trois passes chacun), vert sur `main`, rouge sur f587da7. **Mutants M3165–M3168** : l'id de la vérification (M3165), le préfixe du contournement (M3166) et celui des règles laissées (M3167) qui ne passent que le nom en minuscules — la forme de f587da7 —, `same_sid` qui compare exactement (M3168) : 4/4 par leur test à chaque tour (deux tours). M37, M2931, M3100, M3104 et M3108 réancrés.

**Mesures après la relecture.** M3100–M3109 et M3165–M3168 : 14/14 à chaque tour (deux tours, 60 séquences) ; M2931, réancré, 2/2 ; M37 instable (1/2 à 2/2 selon le run, la relecture l'a vu 1/2), comme sur `main`. Invariants avec la règle, 60 séquences, quatre à la fois : N = 1..20, **20/20 vertes**. `pytest` complet : 5 753 réussis, 7 sautés ; `ruff` propre ; `scripts/mutant_anchors.py` : 2 260 mutants, sans faute.

**I3G (02/11, #446) : une alerte de la réaffirmation ne se fond jamais dans une carte du graphe.**
Mesuré par la relecture d'I3C (une sonde : la carte du graphe posée, quatre passes), présent sur
`main` avant I3C comme après. **Cause** : le magasin fusionne une carte nouvelle dans une carte en
attente de même action, même ressource (sans casse), même type et même IP, quel que soit son
identifiant (`escalations.record`). Une carte `verification_failed` du graphe — la vérification
après son action a échoué (`agent.escalate_to_human`) —, en attente pour la VM, absorbait l'alerte
de la réaffirmation ; `_alert` ne ferme que les cartes de la réaffirmation, et `drift_said` ne lit
qu'elles. **En `human_only`** : la disparition redite à chaque passe dans le rapport (`occurrences`
à 5), jamais notifiée ; la carte du graphe prenait le texte de l'alerte à la première fusion (la
confiance passait de 0,9 à 0). **Hors de lui** : la carte restait sur « reposée une fois », et la
seconde disparition (« ne la repose pas ») y était fondue, texte inchangé, sans notification, la VM
plus isolée : **une alerte se taisait**. Dans l'autre sens, une carte du graphe arrivée après
l'alerte (une nouvelle détection, une vérification qui échoue) s'y fondait et réécrivait son texte ;
l'id de l'alerte restait, lu « déjà dite ». **La voie choisie : le refus de fusion**
(`escalations._reassertion`) — une carte de la réaffirmation (`reassert-…`, `state-unreadable-…`,
toute casse) ne se fond jamais dans une carte d'une autre origine, ni l'inverse ; entre cartes d'une
même origine, rien ne change (les relances du graphe, sous l'id d'un autre run, se fondent toujours).
Plutôt que de fermer d'abord la carte du graphe (la seconde voie) : une seule règle, au magasin,
tient toutes les cartes de la réaffirmation — dérive, contournement, vérification qui échoue, règles
laissées, état illisible — et les deux sens ; fermer la carte du graphe aurait retiré à l'opérateur
une carte qu'il n'avait pas lue (ce que la vérification du graphe a vu, son explication), et aurait
laissé ouvert le second sens, la carte du graphe arrivée après l'alerte. Les autres cartes de la
réaffirmation n'ont pas d'homonyme du graphe aujourd'hui (leurs actions, `review_bypass`,
`review_unverified`, `review_left_rule`, `repair_local_state`, et leurs types ne sont jamais ceux
d'une décision) : la règle les tient quand même, sans cas à part. **Au passage** : la clé d'avant
A0 (`reassert-{vm}-{ip}`) est comparée en minuscules — une ancienne carte de cette clé, en attente
pour une IPv6 en majuscules, n'était pas fermée, et l'alerte s'y fondait.
**La règle de la machine** (A0 : une règle ajoutée, l'oracle inchangé) :
`graph_card_before_a_disappearance` — une VM isolée ou bloquée, la carte du graphe posée comme
`escalate_to_human` l'écrit (son id du RulePoller, sa confiance, l'IP et le port d'un blocage), puis
nos règles retirées et une passe, deux fois, puis une passe, le mode tiré une fois. **L'oracle ne
voyait pas le silence** : L1 compte, pour un blocage, toute carte de son action sur la VM — celle du
graphe comprise ; aucune propriété ne lisait la notification. **Une propriété ajoutée, L3**, sur le
journal du test : une carte que le test a écrite comme celle du graphe garde ses mots (un invariant,
`graph_cards_keep_their_words`) ; une disparition que la passe laisse ouverte, l'isolation ou le
blocage enregistré et aucune opération en cours, est dite par une carte en attente qui n'est pas
celle du graphe, notifiée (`_said_on_its_own`, et à côté de L1 dans la règle `reassert`) ; les
notifications sont relevées par le test (`invariant_env` remplace `escalations._notify`). Aucune
propriété restreinte.
**La séquence figée** (`test_a_disappearance_beside_the_graphs_card_is_said_on_its_own`, isolation
et blocage, `human_only` et `non_disruptive`) rejoue la règle sur Db--01 : 4/4 rouges sur `main`
(« L3: … no card of the reassertion's says it — the graph's alone », « said only on the graph's
card »), vertes après. Tests unitaires (`test_reassert.py`) : au magasin, une carte de la
réaffirmation et une carte d'une autre origine sont deux cartes, chacune son texte et sa notification,
dans les deux ordres et pour chaque famille d'ids (dérive, en majuscules, contournement, état
illisible) ; les fusions d'une même origine tiennent ; la disparition à côté de la carte du graphe
(isolation et blocage, deux modes), dite par sa carte, notifiée, une fois ; la carte du graphe après
l'alerte qui ne la réécrit pas ; la clé d'avant A0 pour une IPv6 en majuscules — 16 rouges sur
`main`. **Mutants M3170–M3176** : le refus de fusion retiré (M3170), les ids de la réaffirmation lus
avec leur casse (M3171), l'état illisible oublié (M3172), un seul sens tenu (M3173 : la carte du
graphe se fond dans l'alerte ; M3174 : l'alerte dans la carte du graphe), la fusion par id de signal
— de trop (M3175), la clé d'avant A0 sans minuscules (M3176). **La console** groupait les cartes
d'une VM par action seule (`_groupEscs`, la carte de la VM et sa fenêtre) : la carte du graphe et
l'alerte, deux cartes au magasin, s'y montraient dans un même groupe, sous le titre de la première,
et un « Ack » les acquittait ensemble — l'alerte tue sans avoir été lue. La clé du groupe porte
maintenant l'origine (`_fromReassertion` : les mêmes préfixes que le magasin, toute casse) ; chaque
« Ack » acquitte les ids d'un seul groupe. Le bot et le TUI acquittent carte par carte : rien à y
changer. Pas de moteur JavaScript dans la suite : le test (`test_console.py`) lit le script — les
préfixes égaux à ceux du magasin, la clé, chaque « Ack » sur les ids d'un groupe et chaque groupe fait
par `_groupEscs` ; mutant **M3177** (la clé par action seule). **Reste ouvert** : le magasin ne connaît l'origine que de la réaffirmation : les cartes
du TTL, des orphelines, de la posture n'ont pas d'homonyme du graphe aujourd'hui (leurs actions et
leurs types), la règle ne les couvre pas.

**Mesures d'I3G.** Invariants avec la règle, `--hypothesis-seed=N`, 60 séquences, quatre à la fois :
N = 1..20, **20/20 vertes** après le correctif (la règle atteinte 476 fois, la disparition laissée
ouverte à côté de la carte du graphe 615 fois en `human_only`, 545 hors de lui) ; sur le code de
`main` f20d3c8, la règle et L3 ajoutées, **2/20 vertes** (les graines 6 et 10) : 18 rouges, toutes
par L3 (la carte du graphe réécrite, une isolation ou un blocage dit seulement par elle), aucune par
L1 ni une autre propriété de la disparition — l'oracle d'avant ne voyait pas le silence. **Mutants
M3170–M3176** : 7/7 par leurs tests à chaque tour (deux tours, 60 séquences). `pytest` complet :
5 813 réussis, 7 sautés ; `ruff` propre ; `scripts/mutant_anchors.py` : 2 289 mutants, sans faute.
**Hors du lot, trouvé en chemin** : la graine 9 sur le code de `main`, en réduisant ses échecs L3, a
trouvé un troisième échec sans rapport, rejoué tel quel avec le correctif — « I3: perimeter block
named ['db-nic-0'] of …/Db--01 uncovered, behind it » (`block_perimeter`), après un blocage de
périmètre de `web` (rg-app2) par son id en minuscules, `kept_at_the_lift` (une levée, le 12ᵉ appel
en 429 après écriture, l'état perdu, une isolation d'une ancienne version laissée sur web-nic), un
blocage de `web`, puis le périmètre de Db--01 (le 6ᵉ appel en 429 avant écriture) : la réponse nomme
db-nic-0 non couverte alors que le périmètre la coupe. Présent sur `main` (aucune ligne d'I3G ne
touche le blocage de périmètre) ; dit dans le rapport, pour un lot à lui.

**L1Qs (03/11, #424) : la réaffirmation en deux temps ; la machine tire un mode par VM et un
périmètre sur le sous-réseau data.** La suite de L1Qr, trouvée par sa relecture : trois cas que la
machine n'atteignait pas — deux entrées de périmètre sur deux sous-réseaux, une paire retournée qui
ne revient pas dans la passe, le chemin du périmètre seul — et le défaut de la graine 9 qu'I3G
avait trouvé sur `main`.

**Les règles entrées** (A0 : des règles et des propriétés ajoutées, aucune retirée ni restreinte ;
avec un seul mode pour toutes les VM, chaque oracle est celui d'avant). (1) `data_primary`, tiré en
dernier dans le réseau : la carte principale de Db--01 sur le sous-réseau data — son blocage de
périmètre y est posé, à côté de celui d'une VM du sous-réseau app ; Db--01 a une carte derrière
chacun. (2) `reassert_by_vm` : une passe dont le mode est tiré **par VM** (`human_only`,
`non_disruptive`) — ou dont le verrou est tenu par un autre écrivain (`busy`, par nom : deux VM d'un
même nom le partagent ; la passe la saute, L1 attend la passe suivante, comme pour une opération en
cours) ; le balayage des orphelines lit le mode par nom, le plus prudent. Avec des modes mêlés, I5
s'étend VM par VM : une VM en `human_only` ne voit se fermer que ce qu'elle partage avec une VM pour
laquelle la passe peut écrire (un périmètre posé sur son sous-réseau — les flux de l'attaquant —, un
NSG de quarantaine sur sa carte) ; ses cartes gardent leur NSG ; aucune règle nommée pour une de ses
cartes n'est écrite ni retirée ; ce qui s'ouvre reste dans son dessin (la borne d'I5 pour toutes). (3)
`perimeters_on_two_subnets` : les deux blocages de périmètre, chacun fusionné ou non avec le blocage
de sa VM, dans un ordre tiré ; nos règles retirées (toutes, les deux paires, ou l'une), une ou deux
passes au mode tiré par VM. (4) `turned_perimeter_left_out` : une VM bloquée sur son sous-réseau,
une voisine bloquée pour elle-même ; la paire retournée en allow (après une première remise, ou
non), les règles de la voisine supprimées ; une passe où la paire ne revient pas — sa VM en
`human_only`, ou son verrou tenu — et où la voisine, hors `human_only`, est réécrite à côté. Ce qui
s'ouvre pour la voisine est dit (une carte de dérive ou de contournement en attente) ; l'opérateur
acquitte ce qui est dit, le périmètre est levé (la première VM débloquée), une passe : ce qui s'ouvre
depuis est dit de nouveau. (5) I3, une propriété ajoutée : « ne couvre pas … l'IP les atteint » n'est
jamais dit — par la réponse du blocage de périmètre (`uncovered_nics`) ni par une carte de la
réaffirmation — d'une carte que notre périmètre, intact sur son propre sous-réseau, coupe seul (sauf
une carte dite avant que la passe y écrive ce périmètre, comme pour « n'est plus bloquée »).

**Le défaut de la graine 9 (I3G), sa cause.** « I3: perimeter block named ['db-nic-0'] of …/Db--01
uncovered, behind it ». Réduite à la main, la séquence d'I3G tient en une étape : Db--01 bloquée sur
son sous-réseau, le 6ᵉ appel en 429 — la lecture du sous-réseau de db-nic-0 pendant que le blocage
cherche les cartes hors du périmètre (`_off_perimeter`). `_get_vm_nic_targets` note le sous-réseau
illisible (`subnet_unreadable`) et ne met dans la vue de la carte que son propre NSG : la carte, qui
est derrière le périmètre, passait pour hors de lui, et la réponse disait « l'IP l'atteint encore »
(`blocked_partial`). **Correctif** (`providers/azure/perimeter.py`) : une carte dont le sous-réseau
n'a pu être lu n'est ni couverte ni hors du périmètre — `_off_perimeter` lève, le blocage dit ses
cartes non lues (`nics_unread`), la vérification qu'elle ne peut conclure. Figés :
`test_a_perimeter_block_never_names_uncovered_a_nic_whose_subnet_it_could_not_read` (la séquence
telle que trouvée, quatre étapes, et réduite à une),
`test_a_nic_whose_subnet_cant_be_read_is_neither_covered_nor_uncovered` (au connecteur).

**Le troisième cas de l'issue, trouvé par la machine** (graines 5 et 8 à 60, une seule règle,
`data_primary`) : web bloquée sur le sous-réseau app, Db--01 sur le sien (data). db-nic-0, sur le
sous-réseau app, est hors du périmètre de Db--01 et derrière celui de web, qui coupe l'attaquant. Le
chemin du périmètre seul (`verify_block_ip`, une entrée sans placement) nommait les cartes hors de
son sous-réseau sans lire le périmètre d'une autre entrée : « non couverte, l'IP l'atteint »
(`blocked_partial`, puis la carte de la réaffirmation). **Correctif**
(`providers/azure/verify_block.py`) : chaque carte hors du périmètre est demandée à `_perimeter_holds`
— une règle de périmètre de l'IP sur un NSG qui la gouverne (celle d'une autre VM, l'autre
sous-réseau) : tenue, elle est tenue (`held_by_perimeter`, vérifié) ; illisible, la vérification ne
conclut pas (`perimeter_unread`) ; sinon non couverte. Le périmètre de web levé, db-nic-0 est de
nouveau non couverte, et dite. Figés :
`test_a_perimeter_beside_another_on_the_app_subnet_never_says_db_nic_0_reached` (les deux modes),
`test_a_nic_off_the_perimeter_another_perimeter_cuts_off_is_not_said_reached`,
`…whose_other_perimeter_cant_be_read_is_unknown`.

**Le premier cas : la réaffirmation en deux temps, parce que la machine la demande.** Le troisième
correctif fait lire à une entrée le périmètre d'une autre ; les deux paires retirées, l'entrée de
Db--01 lue la première (l'ordre du listage : les deux tiennent un périmètre, le tri de L1Qr ne les
départage pas) réécrivait sa paire et se relisait avec celle de web encore absente : « ses règles
réécrites une fois, il ne tient pas en entier — l'IP n'est plus bloquée sur db-nic-0 » ; l'entrée de
web reposait sa paire un instant plus tard. Faux à la fin de la passe ; l'oracle juge strictement une
carte de réécriture (dite après sa propre relecture). Deux entrées qui ont chacune une carte derrière
le périmètre de l'autre s'attendent l'une l'autre : aucun tri ne suffit. **Correctif**
(`glorfindel/reassert_perimeters.py`, `reassert.py`) : **premier temps**, chaque entrée qui tient un
périmètre (fusionnée ou non) est lue et, si le second temps l'écrirait, sa paire est reposée —
décidé de même (`_to_write` : rien d'un blocage tenu, jamais couvert, rien de parti ; rien d'une
disparition déjà dite et pas pire ; rien en `human_only` ; rien de déjà reposé ; rien sous un
déblocage), marqué aussitôt (`reasserted_at`) ; **second temps**, chaque entrée relue et finie dans
l'ordre de L1Qr — pour une entrée du premier temps : les règles de sa VM, la relecture, la carte
(`_rewrite_block`, l'erreur du premier temps comptée, la lecture qui l'a décidée gardée pour la
comparaison d'une dérive suivante). Une entrée que le premier temps n'a pu lire (sa lecture en échec)
est faite au second ; les périmètres y restent avant les VM (le tri de L1Qr garde ce rôle, mesuré
par `test_a_perimeter_left_to_the_second_time_is_still_put_back_before_the_vm_blocks`). En
`human_only` aussi : une entrée lue avant que la paire voisine revienne disait « n'est plus bloquée »
d'une carte que cette paire recoupait (excusé par l'oracle, dit avant l'écriture ; faux à la fin de
la passe) — lue au second temps, elle dit ce qui est. Figés :
`test_two_perimeters_on_two_subnets_never_say_a_nic_unblocked_the_other_cuts_off` (web1 ou web2, nos
règles retirées toutes ou les paires seules, Db--01 ou web listée la première ; 8/8 rouges sur
`main`) ; `test_reassert.py` : les deux paires reposées avant toute relecture (les deux ordres), la
VM en `human_only` dite après le retour de la paire voisine, une relecture en échec dite
« réécrites », le premier temps qui n'écrit que ce que le second écrirait (déjà reposée, déjà dite,
sous un déblocage), une écriture refusée au premier temps dite « a échoué », l'entrée laissée au
second temps (perimètre seul ou fusionné). `_situation` et `_worse` passent dans
`reassert_said.py` (`reassert.py` reste sous 500 lignes).

**Trouvé par la machine sur le code d'un seul temps** (graine 1 à 500, rouge sur `main` ; réduit à
la main de 30 règles à 4) : un blocage fusionné de `api` (une VM créée à l'adresse de web), ses règles
retirées, dit en `human_only`, la carte acquittée ; les règles de la VM remises — mieux que la carte,
la paire toujours absente — dans une passe dont la première écriture est refusée (un disque plein :
la marque de contournement retirée, le blocage tenu) ; puis retirées de nouveau. La référence de
l'épisode (L1Q) ne se resserrait qu'après cette écriture, jamais atteinte : « pas pire que la
carte », en silence (L1). Sur la branche, la même séquence passait déjà, par un autre chemin (la
marque n'existait plus) : la cause restait. **Correctif** (`reassert.py`) : la référence se resserre
dès la lecture, en mémoire, avant les écritures de l'entrée — ce qui va mieux, et, pire d'un côté,
ce qui va mieux de l'autre (`drift_meet`, L1) ; jamais sur une lecture « ne couvre pas » (rien de
parti), que l'ancien ordre ne resserrait pas. Pour une entrée que le premier temps a écrite, c'est la
lecture du premier temps, reprise au second avec son prologue (ci-dessous). Figés :
`test_a_drift_better_in_a_pass_refused_on_a_full_disk_then_gone_again_is_said` (la séquence),
`test_reassert.py::test_a_drift_better_in_a_pass_whose_first_write_fails_then_gone_again_is_said`
(rouges sur `main`).

**Le cas 2, mesuré : aucune alerte ne se tait.** `turned_perimeter_left_out` atteint la paire
retournée qui ne revient pas (sa VM en `human_only` ou son verrou tenu, déjà reposée une fois ou
non), la voisine réécrite à côté, l'acquittement, puis le périmètre levé : sur les 20 graines à 500, la règle atteinte 1 065 fois (la paire laissée hors de la passe 570 fois par `human_only`, 495 par un verrou tenu) ; sur les cinq dernières (16 à 20, le compteur entré en route), la voisine s'est ouverte 63 fois à côté de la paire retournée, dite chaque fois ; après l'acquittement et la levée, rien de nouveau ne s'est ouvert pour elle (0 fois) — la levée du périmètre n'ouvre que ce que la paire seule fermait, et la paire était déjà retournée. Ce qui
s'ouvre pour la voisine est dit à chaque fois — sur une carte de dérive ou de contournement — et ce
qui s'ouvre après l'acquittement et la levée l'est de nouveau. Rien de ce lot n'y a été corrigé.

**Mutants M2990–M2999, M3150–M3152** (la réserve entamée, trois) : le sous-réseau illisible pris pour
« hors du périmètre » (M2990) ; le périmètre seul qui ne lit pas l'autre (M2991), qui prend l'autre
illisible pour absent (M2992) ou pour tenant (M2993) ; sans premier temps (M2994) ; un premier temps
qui écrit en `human_only` (M2995), ce qui a déjà été reposé (M2996), une disparition dite et pas pire
(M2997), sous un déblocage (M3151) ; un second temps qui ignore le premier (M2998), avale son échec
(M2999), réécrit la paire (M3150) ; la référence resserrée après la première écriture (M3152).
Par leurs tests (et la machine pour M2990, M2991, M2994–M2997, M3151), deux tours à 60 séquences : M2990–M2999 et M3150–M3151, 12/12 à chaque tour ; M3152 2/2 par le harnais (il n'était pas encore écrit au premier tour de mesure : rien ne manquait à son entrée `TESTS`). M2980 et M2981 (le tri de L1Qr) 2/2 ; M2982 survivait (0/2) — avec les deux temps, une entrée fusionnée n'est triée qu'au second, quand le premier ne l'a pas lue : le test de l'entrée laissée au second temps gagne le cas fusionné, M2982 2/2 ensuite. **Les mutants des fichiers touchés** (`reassert.py`, `reassert_perimeters.py`, `reassert_said.py`, `perimeter.py`, `verify_block.py` : 96), un tour à 60 séquences : 93/96. M1645 survit, comme sur `main` (mesuré sur `main` 7ac1f37 : ses tests et la machine passent mutés) ; M38 n'est attrapé que par ses séquences figées, comme mesuré par L1Q. **M1646 survivait, un défaut du lot** : la référence resserrée avant les écritures l'était aussi sur une lecture « ne couvre pas » (rien de parti), que l'ancien ordre ne resserrait jamais — elle masquait la fin d'épisode que cette branche porte ; restreinte aux lectures que l'ancien ordre resserrait, M1646 2/2. Réancrés : M1648, M1649, M2194 (`reassert_said.py`),
M1943, M2155, M3120.

**Après la relecture 5.5 (bloquant).** (1) **Une entrée écrite au premier temps ne resserrait plus
sa référence** : le second temps la finissait (`_rewrite_block`) sans le prologue de la lecture — le
resserrement, `unverified_over`, le contournement de la première lecture. Avec un connecteur qui
laisse les marques de l'entrée telles quelles (la sonde de la relecture), une dérive mieux d'un
côté, pire de l'autre, écrite (« reposé une fois »), puis les mêmes règles reparties : « pas pire
que la carte », aucune carte — `main` passait par le chemin ordinaire et le disait. Sur
l'adaptateur Azure, l'écriture du blocage en entier efface elle-même les marques de dérive (L1Q :
un nouvel épisode) : la disparition suivante est dite de toute façon — c'est pourquoi la machine,
sur le faux Azure, ne pouvait pas l'atteindre, et aucune règle ne l'atteint sans changer
l'adaptateur. **Correctif** : le second temps reprend la lecture du premier (`pair["read"]`) par le
même prologue que toute entrée, puis la finit. Figés : `test_reassert.py::test_a_drift_better_and_worse_in_a_pass_that_writes_narrows_its_baseline`
(périmètre et blocage de VM ; rouge avant le correctif pour le périmètre),
`…::test_a_check_that_raised_is_over_once_the_first_time_reads_and_writes` (la carte d'une
vérification qui levait, fermée dans la passe où le premier temps lit et écrit ; rouge avant) ;
`test_invariant_regressions.py::test_a_pair_put_back_by_the_first_time_narrows_its_drift_like_any_read`
(la séquence sur le faux Azure, verte avant et après : le côté de l'adaptateur). Mutants **M3153**
(le resserrement sauté pour une entrée écrite au premier temps) et **M3154** (`unverified_over`
sauté). (2) **I5 par VM ne valait que pour des modes mêlés** : `mixed` était vrai dès qu'une passe
tirait un mode par VM, même le même pour toutes — la forme par VM, plus faible, remplaçait la forme
forte. Mêlés seulement quand les modes diffèrent ou qu'un verrou est tenu ; un seul mode tiré pour
toutes garde la forme d'avant, sur ce mode. (3) **Le coût** : une entrée de périmètre que le premier
temps n'écrit pas est lue deux fois par passe (une vérification de plus, au premier temps). (4)
**La fenêtre entre les deux temps** : un watch coupé entre eux laisse des paires reposées et
marquées (`reasserted_at`) sans la carte « reposé une fois » ; la disparition suivante est dite
« une deuxième fois » et n'est pas reposée — une carte de moins, jamais une disparition tue.

**Mesures de L1Qs.** Invariants avec les règles, `--hypothesis-seed=N`, 500 séquences, quatre à la fois : N = 1..20, **19/20 vertes** ; la graine 10 tombe sur U1 — « live VMs still cut off by orphan rules after the sweep: nsg-tier, glorfindel-block-…-db--01-db-nic-1-…-out » —, une séquence de 92 tirages réduite à la main à quatre règles de `main`, aucune de L1Qs, rouge sur `main` comme sur la branche : un défaut ancien du balayage des orphelines, hors du lot, figé en `xfail` strict (`test_an_orphan_out_rule_left_by_a_vm_whose_address_passed_on_is_taken_off`) et routé (lot à part) ; la séquence réduite, rejouée sur la machine et le code de `main` 7ac1f37 pur (après MCG), y est rouge, sur le même U1. **Un second défaut ancien**, trouvé par l'exécution non mutée du harnais de mutation (une graine au hasard à 60) : « L1: the block on …/rg-new/…/web vanished from Azure; the reassertion neither put it back nor said so » — une VM créée à l'ancienne adresse de Db--01, sous des écritures refusées, son adresse changée, une carte acquittée ; 24 règles réduites à la main à huit de `main`, aucune de L1Qs, rouges sur `main` 7ac1f37 pur comme sur la branche : figé en `xfail` strict (`test_a_block_whose_address_changed_under_writes_refused_is_said_when_gone`), hors du lot, routé. La règle `perimeters_on_two_subnets` atteinte 399 fois, une passe à modes mêlés 6 285 fois. Sur le code d'un seul temps (les correctifs de la graine 9 et du périmètre seul en place, `reassert.py` de `main`), à 500 : la graine 1 tombe (L1, la référence, ci-dessus), la graine 2 sur l'oracle I5 par VM écrit trop strict d'abord (une ouverture dans le dessin, la règle d'un écrivain retirée : relâché à la borne d'I5, ci-dessus), 3 à 6 vertes. `pytest` complet (`main` 7ac1f37 fusionné, MCG compris) : 5 933 réussis, 7 sautés, 2 `xfail` ; `ruff` propre ; `scripts/mutant_anchors.py` : 2 343 mutants, sans faute ; `tests/unit/test_mutant_anchors.py` vert (le bloc de L1Qs au-dessus du repère « The mutants end here »).

**L1W (04/11, #492) : une paire de périmètre réécrite par un autre périmètre, puis repartie entre deux
passes, est dite pour chaque VM.** Le défaut du code que la règle de L1E a trouvé à la main (ci-dessous) :
web de rg-app2 bloquée sur son sous-réseau, la paire retirée, dite en `human_only`, la carte acquittée ;
web de rg-app1 bloquée sur le même sous-réseau réécrit la paire (une par IP et sous-réseau), retirée de
nouveau avant toute passe. La passe ne le disait que sur la carte de rg-app1/web ; l'entrée de rg-app2/web
se taisait. **La cause, établie** : `still_said` (L1G, L1H) ne voit une paire revenue qu'à une passe, par
`_back` — une règle lue absente (ou retournée) à la carte, présente maintenant. Ici la lecture est celle de
la carte, et aucune lecture d'Azure ne peut montrer une écriture faite et défaite entre deux passes.

**Le signal choisi : le journal des écritures de paire de Glorfindel** (`glorfindel/response/pair_journal.py`,
`~/.glorfindel/perimeter_writes.jsonl`), comparé à l'heure de l'acquittement (`resolved_at` de la carte).
Le blocage de périmètre (`_block_ip_subnet`, le seul écrivain d'une paire, qu'il vienne de l'opérateur, du
graphe ou de la réaffirmation) note la paire **avant** de l'écrire ; une carte acquittée qui disait la paire
partie (absente, ou là mais retournée) et jamais revue depuis (la référence) finit son épisode dès que la
paire est notée à l'acquittement ou après (`reassert_said._written_since`, dans `still_said`, que le premier
temps lit aussi par `_to_write`) : ce qui reste parti est dit de nouveau, ou reposé une fois hors
`human_only`. **Pourquoi pas la piste de la fiche** (le `blocked_at` d'une autre entrée de la même IP qui
nomme la même paire, postérieur au `drift_alerted_at`) :
- `blocked_at` n'est écrit qu'à la création d'une entrée ; un blocage de périmètre sur une entrée qui
  existait (un blocage de VM promu, un deuxième blocage) réécrit la paire sans le bouger ;
- l'entrée de l'autre VM peut disparaître (débloquée) : l'écriture qu'elle portait avec elle ;
- `drift_alerted_at` est écrit à l'horloge de la réaffirmation, l'acquittement à celle du magasin des cartes :
  la machine avance la première seule (`time_passes`), et une comparaison des deux mêle deux horloges. Le
  journal et `resolved_at` sont à la même ;
- l'heure de la carte, et non de l'acquittement, rouvrait l'épisode sur une écriture faite **avant**
  l'acquittement : la carte disait encore ce qui était quand l'opérateur l'a fermée.

Le journal, c'est ce que la relecture de L1H proposait (#492). **Avant l'écriture** : une écriture qui a
atteint Azure puis levé (un 429 après, un crash — les pannes « after » du faux) est notée aussi ; une écriture
refusée avant Azure aussi : une carte de plus, jamais une de moins. **Ajouté, sans verrou** (`O_APPEND`, une
ligne par écriture, chacune sur sa propre ligne : une ligne coupée par un disque plein n'emporte pas la
suivante) ; un journal refusé n'arrête jamais le blocage, il est journalisé. Hors de `_atomic_write_text` :
le journal n'est pas un état réécrit entier, et ses écritures ne décalent pas les pannes de disque plein
que les séquences figées comptent. **La paire seule, et dite partie à la carte** : une paire tenue à la
carte, réécrite à l'identique par un autre blocage, ne finit rien (elle n'a jamais été dite partie : sans
quoi la carte des règles propres de la VM revenait à chaque blocage d'une voisine). **Sous une carte en
attente, rien de plus** : la carte dit encore ce qui est. **Dite une fois** : la nouvelle carte attend ; acquittée
à son tour, l'écriture est d'avant elle.

**Et `was != is_` dans `_back`** (la suggestion de la relecture de L1H) : une paire retournée à la carte, qui
tient maintenant, n'est relue « écrite de nouveau » que si sa signature a changé. Lue à l'identique, ce qui
distingue « partie » de « tient » a bougé à côté d'elle (le port du blocage), pas la règle.

**A0** : l'oracle n'a pas bougé, ni la machine. La correction est dans Glorfindel, qui dit de lui-même ce
qu'il a écrit ; jamais les marques du code ne nourrissent l'oracle (la machine juge par le journal du faux,
L1E). Le code dit plus qu'avant, jamais moins. **Ce que ça coûte** : un journal perdu (le home effacé, le
fichier supprimé) ramène le code à ce qu'il lisait avant L1W, la carte acquittée muette sur ce cas ; une écriture
de paire refusée avant Azure, notée, compte comme écrite (une carte de plus). Le coût assumé de L1H (une paire
retournée remise à la main lue comme écrite de nouveau) **reste** : l'oracle le demande (les valeurs ont changé
depuis l'acquittement, L1 exige un mot), le journal ne le lève donc pas. **Les horloges** : `resolved_at` et
le journal suivent la même horloge murale ; si elle recule entre l'acquittement et l'écriture, l'écriture est
datée d'avant l'acquittement et ignorée — le code revient à ce qu'il faisait avant L1W, jamais pire.
**Durci à la relecture** : le journal est lu ligne à ligne, un octet hors UTF-8 remplacé (une seule ligne
forgée faisait lever toute la lecture, et le cas de L1W redevenait muet) ; il n'est ouvert, en écriture comme
en lecture, que sans suivre un lien (`O_NOFOLLOW`) et s'il est un fichier ordinaire (`fstat`, comme
`eregion_core/channel_reader.py`) — un lien ou un tube à sa place est refusé, sa cible intacte, le blocage
écrit quand même et le refus dit. Mutants M3530–M3534 (le décodage strict, le lien suivi, `fstat` retiré, la
lecture et l'écriture ouvertes comme avant), 5/5 à chaque tour (deux tours).

**Figés.** `test_invariant_regressions.py::test_a_perimeter_written_again_by_another_vm_then_gone_is_said_for_each_vm` :
l'`xfail` strict de L1E levé, rouge sur le code de `main` eb6102f4 (`--runxfail` : « L1: the block on
…/rg-app2/…/web vanished from Azure; the reassertion neither put it back nor said so »), vert avec le
correctif. **Le contrôle de l'oracle** (comme celui de L1B) :
`test_a_perimeter_written_again_then_gone_with_its_journal_lost_is_refused` — les mêmes sept règles, le
journal du code supprimé avant la dernière passe : L1 doit refuser. Sans la clause du journal de la machine
(M3442), L1 passe : c'est lui qui garde M3442 attrapé depuis que la séquence est verte. `test_reassert.py` :
la carte acquittée (dite, rien d'écrit en `human_only`) ou en attente (rien de plus) ; hors `human_only` (la
paire reposée une fois, par le premier temps) ; dite une fois, pas en boucle ; rien quand la paire a été écrite
avant l'acquittement, jamais écrite, quand une autre paire l'a été, quand la paire tenait à la carte (dans les
deux modes) ; le premier temps décide comme le second ; le journal (à l'heure ou après, une ligne coupée,
absent, la casse) ; l'adaptateur note la paire avant de l'écrire, et un journal refusé n'arrête pas le blocage ;
`_back` et `was != is_`.

**Mutants M3480–M3489**, 10/10 par leurs tests à chaque tour (deux tours, 60 séquences) : le défaut remis
(M3480) ; la paire jamais notée (M3481), notée après l'écriture (M3482) ; une écriture d'avant l'acquittement
qui compte (M3483), une carte en attente aussi (M3484), une paire tenue à la carte aussi (M3485) ; la paire notée
dans la casse d'Azure (M3486) ; une ligne coupée qui arrête la lecture (M3487) ; `was != is_` retiré (M3488) ;
un journal refusé qui arrête le blocage (M3489). Remesurés (deux tours) : M3442 (par le contrôle de l'oracle),
M3280, M3281, M3430–M3433 (leurs ancres suivent la nouvelle condition de `_back`), attrapés.

**Mesures de L1W.** Invariants avec le correctif, `--hypothesis-seed=N`, quatre à la fois : à 60 séquences,
N = 1..20, **20/20 vertes** ; à 500, N = 1..7 et 42, **8/8 vertes**. `pytest` complet (sur `main` eb6102f4) :
6 515 réussis, 7 sautés, plus aucun `xfail` ; `ruff` propre ; `scripts/mutant_anchors.py` : 2 596 mutants et 32
du jeu de contrôle, sans faute.

**L1E (03/11, #485) : l'acquittement d'un blocage ne compte jamais pour un épisode neuf.** Un trou de
l'oracle de la machine, pas de Glorfindel, présent sur `main` depuis RB1. C'est la limite que MAK a écrite
(« La limite, ancienne », ci-dessous) : L1 tenait un blocage acquitté pour dit tant que ses règles valaient
celles de l'acquittement (`_block_rules_now(v) == seen`, RB1, L1G) — des valeurs, jamais un épisode — et
`acked_drift[vm]` n'était retiré que par la branche « blocage » de `_gone_comes_back` (MAK).

**La séquence** (la sonde de la relecture de MAK, en règles de la machine) : web bloquée (22), ses règles
retirées par un `terraform apply` du NSG de son sous-réseau, une passe en `human_only` le dit (« a disparu »),
l'opérateur acquitte la carte — la machine note les règles du blocage telles qu'alors, absentes toutes deux.
Puis web bloquée de nouveau, en entier, et ses règles retirées de nouveau, de même : absentes toutes deux,
les valeurs de l'acquittement. L'acquittement recomptait pour cette disparition neuve. Avec les marques de
dérive gardées par un blocage écrit de nouveau (le mutant de L1Q, `response/state.py`, la boucle
`for mark in ():`), le code se taisait, et L1 passait. Le code de `main` le dit : ce n'est pas un défaut de
Glorfindel, c'est un mutant qu'aucun oracle ne voyait.

**La règle ajoutée** (`tests/unit/test_invariants.py`, `_ack_holds`, `_acked_at`, `_episode_over`).
L'acquittement cesse de compter quand l'épisode change :
- **le test réécrit le blocage en entier** — `_block` ou `block_perimeter` rendu « blocked », sans erreur,
  la condition où la machine le note déjà écrit en entier (`reblocked`, L1B) ;
- **ou le journal du faux montre une écriture de Glorfindel, après l'acquittement, sur une règle que
  l'acquittement a vue absente** — un blocage reposé, la paire qu'un périmètre d'une autre VM a écrite
  (la graine 29 de L1G). Reparties depuis, ses valeurs sont celles de l'acquittement ; l'épisode, non.

Le journal est celui du faux (`fake.journal`, qui a écrit quoi : toute écriture par l'API est de Glorfindel,
le test joue les autres sur les dictionnaires), jamais les marques du code (`drift_alerted_at`, `drift_said`).
**Pourquoi seulement les règles vues absentes** : réécrire une règle que la carte a lue présente (retournée
par un tiers, remise) ne clôt pas la disparition que la carte a dite — ce qui reste parti l'est toujours,
du même épisode ; le code le juge de même (`still_said`, L1G : une règle lue absente, écrite de nouveau sous
notre nom, clôt l'épisode). Le blocage écrit en entier par le test, lui, clôt tout : un nouveau blocage, un
nouvel épisode (L1Q, U1G), même quand il ne réécrit que des règles présentes (la paire d'un périmètre partie,
les règles de la VM là). **Le trou que laisse « vue absente »** (la relecture) : une règle lue retournée à
l'acquittement — présente, donc —, remise en refus par Glorfindel, puis retournée de nouveau à l'identique
avant une passe : les valeurs égales, l'épisode changé, et ni le blocage réécrit par le test ni la clause du
journal ne le voient. C'est un contournement plutôt qu'une disparition ; un lot futur peut élargir la règle
à une règle présente réécrite, si ses graines le permettent.

**Pourquoi ce n'est pas un relâchement** (A0) : rien n'est retiré. L'égalité des valeurs reste exigée ; une
condition s'y ajoute. Les quatre lecteurs de l'acquittement (L1 et L3 de `reassert`, `_said_on_its_own`,
`_open_said`) passent par `_ack_holds` ; les trois endroits qui le notent (`operator_acknowledges`,
`_gone_comes_back`, `turned_perimeter_left_out`) notent aussi sa place dans le journal. L1 exige donc une
carte dans plus de cas qu'avant, jamais dans moins.

**Figée.** `test_invariant_regressions.py::test_a_block_written_again_then_gone_as_acknowledged_is_a_new_episode` :
sept règles (`block`, `terraform_apply`, `reassert`, `operator_acknowledges`, `block`, `terraform_apply`,
`reassert`), sur le réseau de la relecture (`_mak_net`) et sur un réseau simple. Verte sur `main` d597a00e ;
rouge avec le mutant de L1Q sur la machine de la branche ; verte avec ce mutant sur la machine de `main`
(le trou, mesuré).

**Mutants M3440–M3441**, 2/2 par la séquence figée à chaque tour (deux tours) : la boucle des marques de
L1Q vidée (`for mark in ():`, M3440, la sonde de la relecture de MAK) ; la marque de la carte seule gardée
(`("drift_said", "reasserted_at")`, M3441). Une troisième sonde, `drift_said` seul gardé, survit à la
séquence : le code ne le lit que sous la marque de la carte, sans doute équivalente ; non prise. Les mutants
voisins, remesurés avec la règle (deux tours) : M2150, M2154 (L1Q), M3420, M3421, M3423 (MAK), attrapés.

**Un défaut du code, trouvé par la règle (sa clause du journal), à la main, jamais par une graine.**
web de rg-app2 bloquée sur son sous-réseau (la paire de périmètre, une par IP et sous-réseau), la paire
retirée par un `terraform apply`, dite en `human_only`, la carte acquittée ; puis web de rg-app1 bloquée sur
le même sous-réseau : la paire écrite de nouveau — celle que nomme l'entrée de rg-app2/web, coupée de
nouveau —, puis retirée de nouveau avant toute passe. La passe dit le périmètre parti sur la carte de
rg-app1/web seule ; l'entrée de rg-app2/web garde les marques de la carte acquittée (la paire lue absente,
relue absente) et se tait. Les valeurs sont celles de l'acquittement, l'épisode non : le journal du faux
montre l'écriture de la paire par Glorfindel. **Lecture retenue** : L1 juge le blocage de chaque VM, et la
carte de l'autre VM ne dit pas que celle-ci est rouverte. Une autre lecture est possible (la même paire,
dite sur une carte qui la nomme) ; elle demanderait de resserrer la règle, ce qu'A0 ne permet qu'avant sa
fusion — **tranché par la relecture 5.5 : un vrai défaut du code**, l'oracle juge par VM et la carte de
rg-app1/web ne couvre pas rg-app2/web ; distinct de L1H (la paire écrite puis repartie entre deux passes,
aucune lecture ne peut voir l'écriture). La clause n'est pas resserrée. Suivi dans **#492 (L1W)**.
**Cause probable, non établie** : le code ne voit la paire revenue
qu'à une passe (`still_said`, L1G) ; écrite et repartie entre deux passes, rien ne la lui montre (l'entrée de
l'autre VM, son `blocked_at`, le pourrait). Figé en `xfail` strict,
`test_a_perimeter_written_again_by_another_vm_then_gone_is_said_for_each_vm` : vert (XPASS) sur la machine
de `main` d597a00e, rouge avec la règle, sur le code de `main`. Non corrigé ; laissé à L1W (#492) —
**corrigé par L1W** (ci-dessus), l'`xfail` levé.
**Mutant M3442** (de la machine, sur le modèle de M3421) : la clause du journal retirée ; attrapé par cette
séquence (XPASS strict). Il la protège le jour où L1W corrigera le code et où l'`xfail` deviendra vert —
depuis L1W, par le contrôle de l'oracle (le journal du code perdu, L1 doit refuser).
Le repli muet de la place de l'acquittement (`acked_at`, absente : la clause éteinte) est devenu une
assertion — un écrivain futur de `acked_drift` qui oublierait `_acked_at` échoue bruyamment.

**Mesures de L1E.** Invariants avec la règle, `--hypothesis-seed=N`, quatre à la fois : à 60 séquences,
N = 1..20, **20/20 vertes** ; à 500, N = 1..7 et 42, **8/8 vertes** — la graine 5, rouge à la mesure de MAK
(un L1 de Db--01, d'une autre cause), verte ici, sa cause non étudiée. **La règle atteinte**
(`GLORFINDEL_INVARIANT_STATS=1`, graine 1 à 500) : « an acknowledged episode ended: the block written
whole again » 86 fois (« a drift acknowledged, the block written again », la règle de L1Q, 68) ; la clause du
journal, **jamais** — aucune règle ne réécrit puis ne retire une règle vue absente entre l'acquittement et
la passe suivante (le code ne repose rien sous une carte acquittée, et la paire d'un autre périmètre revenue
à une passe change les valeurs). Elle tient ce que les valeurs manquent ; seule la séquence à la main ci-dessus
l'atteint. Aucune graine rouge. Après la fusion de `main` 9ec02d22 (I5S) : à 60, N = 1..8, 8/8 vertes ; `pytest`
complet : 6 267 réussis, 7 sautés, 1 `xfail` (ci-dessus) ; `ruff` propre ; `scripts/mutant_anchors.py` :
2 511 mutants et 32 du jeu de contrôle, sans faute.

**L1H (03/11, #483) : la paire retournée qu'un autre périmètre réécrit clôt l'épisode acquitté.**
La graine 5 à 500, relevée par la mesure de L1A (#480) et restée rouge avec le correctif de MAK : « L1: the
block on …/rg-app1/…/Db--01 vanished from Azure; the reassertion neither put it back nor said so ». Un défaut
de Glorfindel, pas de la machine : la famille de la graine 29 de L1G, par une autre porte.

**La cause, établie** (l'entrée de Db--01, ses règles sur Azure, l'acquittement noté par la machine, ses
cartes et les décisions de `still_said` relevés avant et après chaque passe, la séquence rejouée par ses
tirages, par la conftest). web1 bloquée sur son sous-réseau, Db--01 pour elle-même : une entrée fusionnée,
la paire de périmètre sur nsg-subnet et les règles de db-nic-0 et db-nic-1. La paire reposée une fois, puis
retournée en autorisation, les règles de Db--01 retirées : la passe dit « a disparu une deuxième fois »,
les règles de la VM et la paire (retournée : « partie » par ce qu'elle fait) — l'IP n'est plus bloquée sur
db-nic-0, db-nic-1. L'opérateur acquitte la carte ; la machine le note (`acked_drift`). web1 débloquée.
Puis web2 (rg-app2), sur le même sous-réseau, bloquée sur son périmètre : elle écrit la paire — une par IP
et sous-réseau, celle que l'entrée de Db--01 nomme aussi —, un refus de nouveau ; la paire supprimée, une
passe hors `human_only`. Le premier temps lit Db--01 toute partie (pire que la carte), mais elle a déjà été
reposée une fois : rien d'écrit ; il repose la paire pour web2. Le second temps relit Db--01 : ses règles
toujours parties, la paire entière, l'IP tenue par le périmètre — « mieux que la carte, pas pire ». Et
`_back` (L1G) ne voyait revenir qu'une règle que la carte avait lue **absente** ; celle-ci l'avait lue sur
Azure, retournée (une signature, pas None). L'épisode acquitté couvrait donc les règles de la VM, en silence.
L'oracle : la carte acquittée ne vaut dite que tant que les règles de l'entrée sont celles de
l'acquittement (RB1, L1G) — la paire a changé, L1 demande un mot. La machine dit ce que le test a fait :
l'acquittement est celui de l'opérateur, aucune étape ne l'a clos, la paire a bien été réécrite.

**Correctif** (`glorfindel/reassert_said.py`, `_back`, `_pair_keys`). Une règle de la paire de périmètre de
l'entrée que la carte a dite partie en la lisant là, et qui tient maintenant, a été écrite de nouveau — le
blocage de périmètre d'une autre VM, le plus souvent : l'épisode acquitté est fini, ce qui reste parti est
reposé une fois, ou dit, comme pour une paire absente à la carte (L1G). Le premier temps décide de même
(`reassert_perimeters._to_write`, par `still_said`). **La paire seule** : c'est la seule règle qu'une autre
entrée écrit ; les règles propres à une VM, seul son blocage les écrit, et il clôt l'épisode de lui-même
(L1Q). Une règle de la VM retournée puis remise en place à la main ne dit toujours rien
(`test_an_acknowledged_drift_set_right_by_hand_says_nothing`, RB1). **Ce que ça coûte** : une paire retournée
remise à la main, non supprimée, se lit comme écrite de nouveau — Glorfindel ne distingue pas les deux sur
Azure (même signature) ; une carte de plus plutôt qu'une disparition tue, comme L1Q l'a voulu. Sous une
carte en attente, rien de plus (la référence se resserre, comme avant). **A0** : l'oracle n'a pas bougé, ni
la machine.

**Figés.** `test_invariant_regressions.py::test_an_acknowledged_drift_whose_turned_pair_another_perimeter_wrote_again_is_said` :
la séquence telle que trouvée (vingt règles, leurs tirages) et réduite à trois (`turned_perimeter_left_out`
trois fois, par retrait glouton rejoué) ; la dernière règle jouée jusqu'au bout après les tirages trouvés,
qui s'arrêtaient où L1 tombait (comme L1G). En `xfail` strict au premier commit, rouges sur `main` d597a00e.
`test_reassert.py` : la paire retournée écrite de nouveau sous une carte acquittée (dite, rien d'écrit en
`human_only`) ou en attente (rien de plus), hors `human_only` (les règles de la VM écrites), le premier temps ;
rien de plus quand la paire reste retournée autrement, quand une règle de la VM est remise en place, quand
une paire qui tenait change ; `_pair_keys`. Les quatre tests de comportement rouges sur le code de `main`,
les gardes vertes sur les deux.

**Mutants M3430–M3436**, 7/7 par leurs tests à chaque tour (deux tours, 60 séquences) : le défaut remis
(M3430) ; toute règle lue revenue, celle de la VM comprise (M3431) ; la paire lue revenue encore partie
(M3432), ou sans avoir été dite partie (M3433) ; la règle sortante hors de la paire (M3434) ; les clés dans
la casse de l'entrée (M3435) ; un blocage de VM pris pour un périmètre (M3436). Réancrés (2/2 chacun) :
M1943, M3280 (`_back` qui ne voit plus rien revenir), M3281.

**Mesures de L1H.** Invariants avec le correctif, `--hypothesis-seed=N`, quatre à la fois : à 60 séquences,
N = 1..20, **20/20 vertes** ; à 500, N = 1..7 et 42, **8/8 vertes**, la graine 5 comprise. `pytest` complet : 6 266 réussis, 7 sautés ; `ruff` propre ;
`scripts/mutant_anchors.py` : 2 510 mutants et 32 du jeu de contrôle, sans faute.

**MAK (03/11, #481) : la machine oubliait l'acquittement d'un blocage quand une isolation revenait.**
Un défaut de la machine, pas du code. Trouvé par L1A (#480) dans deux runs de la CI de la PR #476 (py3.11,
graines au hasard), réduits par Hypothesis aux mêmes douze règles, sur deux réseaux (avec et sans les
règles du tier) : « L1: the block on …/rg-app1/…/web vanished from Azure; the reassertion neither put it
back nor said so ». Il faisait tomber la CI au hasard des graines.

**La séquence.** web bloquée (22) sous la carte du graphe, ses règles retirées, une passe en `human_only`,
une carte acquittée ; puis isolée sous la carte du graphe, ses règles retirées : la passe dit l'isolation
partie et le blocage parti (« a disparu », ses deux règles absentes). L'opérateur acquitte la carte du
blocage : la machine le note (`acked_drift[web]`, les règles du blocage telles qu'alors, absentes toutes
deux). Puis `said_then_back_after_a_full_disk` tire « disparu » pour l'**isolation** de web : ses règles
retirées, dites, acquittées, remises pendant un disque plein, retirées de nouveau, dites.

**La cause, établie** (les cartes et le journal de la machine relevés après chaque règle). Une fois
l'isolation remise, `_gone_comes_back` retirait `acked_drift[web]` sans regarder la branche tirée. Or
cette entrée est l'acquittement du **blocage** de web, et la branche « isolation » n'en a ni retiré ni
remis les règles. Les règles du blocage étaient toujours telles qu'à l'acquittement, et la carte
acquittée le disait pour son épisode : une carte par disparition, par conception (RB1, L1G). Le code
avait raison de ne rien dire de plus ; L1, son acquittement oublié, comptait le blocage comme tu. La
sonde de L1A (retirer l'entrée pour la seule branche « blocage ») tenait la séquence.

**Correctif** (`tests/unit/test_invariants.py`, `_gone_comes_back`), une ligne : `if not isolation:` devant
le retrait. La branche « blocage » finit l'épisode qu'elle a tenu : elle a bloqué de nouveau, retiré ses
règles, les a remises telles qu'avant, et l'épisode acquitté est fini, par le journal du test, comme
avant. La branche « isolation » ne touche plus au journal du blocage. **Pourquoi ce n'est pas un
relâchement** (A0) : l'oracle n'a pas bougé. L1 compte toujours un blocage acquitté pour dit **seulement**
tant que ses règles sont exactement celles de l'acquittement (`_block_rules_now(v) == seen`, RB1).
**La limite, ancienne** (l'instantané
de RB1 et de L1G, hors de `_gone_comes_back`) : l'oracle compare des valeurs, jamais un épisode, et
`acked_drift[vm]` n'est retiré que par la branche « blocage » de `_gone_comes_back`. Un blocage écrit de
nouveau (`_block`), puis reparti à l'identique (`_ours_taken_off`), retrouve l'égalité : l'acquittement
recompte pour un épisode neuf. La relecture l'a montré avec le mutant de L1Q (`response/state.py`,
`for mark in ():`) : le code muet sur ce nouvel épisode, L1 passe. Ce n'est pas un défaut de MAK ; suivi dans
l'issue #485, qui ajoutera une règle à la machine sans rien retirer (A0) — c'est L1E, ci-dessus. Ce qui change ici, c'est le journal : il ne note que ce que le test a fait. Il oubliait un acquittement que
l'opérateur avait donné et qu'aucune étape n'avait clos, et l'oracle jugeait alors un monde que le test
n'avait pas fait. C'est la même famille que le tri des cartes de L1G (03e3b422) : la machine corrigée
pour refléter ce que le test a fait, jamais pour qu'un code passe. La docstring de la machine le dit
(« The test's journal says only what the test did »).

**Figée.** `test_invariant_regressions.py::test_an_isolation_back_keeps_the_acknowledgement_of_the_vms_block` :
les deux runs tels que trouvés (douze règles, leurs tirages tels qu'imprimés) et la séquence réduite à la
main à six règles (sans les cinq `recover` ni `another_subscription`). En `xfail` strict au premier commit,
rouges sur `main` de040e8c ; vertes avec le correctif. `_replay` appelle sans tirages une règle qui n'en
prend pas (`recover`, `time_passes`).

**Les journaux rejoués** (le cas imprimé, ses tirages, chaque invariant après chaque règle, par la
conftest) : `i4p_ci_l1.log`, le L1 de L1P (Db--01 contourné sur 443), vert sur `main` (corrigé par L1P,
#478), pas ce défaut ; `i4p_ci_l1_b.log` et `i4p_ci_l1_c.log`, ce défaut, rouges sur `main`, verts avec le
correctif. **La graine 5 à 500** (Db--01, relevée par L1A, rejouée par ses tirages) reste rouge avec le
correctif, sur le même L1 : ce n'est pas ce défaut — aucun `said_then_back_after_a_full_disk` dans sa
séquence. Un vrai défaut, d'une autre cause (probablement la famille de la graine 29 de L1G, d'après L1A :
une paire retournée au moment de l'acquittement), non corrigé ici, laissé à un lot de suite : L1H (#483, ci-dessus).

**Mutants M3420–M3423**, 4/4 par leurs tests à chaque tour (deux tours, 60 séquences) : le défaut remis,
l'acquittement oublié pour les deux branches (M3420) ; `operator_acknowledges` qui ne note plus
l'acquittement d'une carte de dérive (M3421) — deux faux L1, sur la séquence figée ; la disparition d'un
blocage lue « dite » sur la carte de l'isolation de sa VM (M3422, `test_reassert.py`) ; une isolation
revenue qui garde sa marque et son épisode, partie de nouveau derrière sa carte acquittée, tue (M3423, la
séquence figée : la branche « isolation » garde ses dents avec le correctif). M3424 n'est pas pris : une
sonde (la carte du blocage prise pour celle de l'isolation par un préfixe de son id), qui survit à la
séquence figée, à `test_reassert.py` et aux invariants à 60 — sans doute équivalente, la carte fermée avec
la note de Glorfindel se lisant « non dite » à la vérification suivante.

**Mesures de MAK.** Invariants avec le correctif, `--hypothesis-seed=N`, quatre à la fois : à 60 séquences,
N = 1..20, **20/20 vertes** ; à 500, N = 42, 1..7, **7/8 vertes**. La graine 5 tombe, comme sur L1A, sur
« L1: the block on …/rg-app1/…/Db--01 vanished from Azure » : sa séquence réduite (huit règles :
`block_then_isolate`, `isolate`, `turned_perimeter_left_out`, `interrupted_isolation`,
`someone_detaches_the_quarantine`, `customer_sets_policy`, `tamper_with_our_rule`, `operator_acknowledges`)
ne passe jamais par `_gone_comes_back` — le défaut connu, hors du lot, ci-dessus. `pytest` complet :
6 232 réussis, 7 sautés ; `ruff` propre ; `scripts/mutant_anchors.py` : 2 493 mutants, sans faute.

**L1O (04/11, #507) : « reposé une fois » finit son épisode ; reparti avant la passe suivante, le blocage
est dit « une deuxième fois ».** Trouvé par la relecture de L1W (#492). Sur `reapplied`, `_rewrite_block`
(`glorfindel/reassert.py`) écrivait `reasserted_at`, gardait les marques de l'épisode d'avant
(`drift_alerted_at`, `drift_said`) et laissait cet épisode ouvert en mémoire (`episode`). Un blocage reposé
une fois pouvait repartir avant la passe suivante, tel que la repose l'avait lu. `still_said` le lisait alors
« déjà dit, pas pire » : la carte « reposé une fois », en attente ou acquittée, était la dernière de
l'alerte. La passe se taisait, alors que cette carte dit « s'il disparaît encore, Glorfindel alertera sans
le reposer ». Deux voies y mènent :
- **celle de L1G** : une repose échouée, sa carte acquittée, puis une règle de la paire écrite de nouveau
  par le blocage de périmètre d'une autre VM. `_back` clôt l'épisode acquitté, et la repose suit ;
- **celle de L1W** : la paire réécrite puis repartie entre deux passes, que le journal de L1W montre,
  reposée par le premier temps hors `human_only`. L'autre VM doit être en `human_only`, sinon sa propre
  repose remet la paire entière.

**Le correctif.** L'épisode se termine dans l'écriture de `reasserted_at`. `episode(clé, ip, over=True)`
vient d'abord, en mémoire, quoi que fasse l'écriture ; puis `drift_alerted_at` et `drift_said` sont ôtés dans
la même écriture que `reasserted_at`. La disparition suivante n'est plus « déjà dite » : `reasserted_at`
posé, elle est dite « une deuxième fois » et jamais reposée (L1Q, « reposé une fois au plus »). Rien ne
s'écrit en `human_only`. Une repose qui ne tient pas en entier (`partial`) marque un nouvel épisode après sa
carte, comme avant : cette carte attend, et la passe suivante qui lit la même chose se tait.

**Le premier temps aussi** (`reassert_perimeters.put_back_perimeters`, demandé par la relecture). Il pose
`reasserted_at` dès que la paire est écrite, pour qu'une passe coupée entre les deux temps ne la repose
jamais une seconde fois comme une première ; il finit maintenant l'épisode dans cette même écriture, comme
`_rewrite_block` : `episode(over=True)` d'abord, puis les marques ôtées à côté de `reasserted_at`. Avant, le
second temps sautait l'entrée (son verrou pris), les marques restaient, l'épisode restait ouvert : la carte
d'avant acquittée, la paire repartie se taisait. Le cœur finit l'épisode seul, aux deux temps, quel que soit
ce que le connecteur écrit de l'entrée (MC0).

**Où le défaut se voyait.** Dans la logique propre de la réaffirmation, avec un connecteur qui ne réécrit pas
l'entrée : les connecteurs simulés des tests unitaires, et les sondes de la relecture. Sur Azure,
l'adaptateur réécrit l'entrée à chaque blocage entier : `_save_block_state` ôte `drift_alerted_at`,
`drift_said` et `reasserted_at` (L1Q). Les marques sur disque tombaient donc déjà, et `still_said` lisait
l'épisode fini malgré la mémoire restée ouverte. Mesuré par la machine, rejoué par la conftest :
- la voie de L1G (onze règles, la séquence figée ci-dessous) dit « une deuxième fois », sur le code de
  `main` 8710dba7 comme avec le correctif ;
- la voie de L1W (les sept règles de L1W ; une passe à modes mêlés, rg-app2/web hors `human_only` et
  rg-app1/web en `human_only` ; la paire retirée ; une passe) dit aussi « une deuxième fois », sur la
  branche L1W 5b2700b6, sans ce correctif.

La machine, qui passe par l'adaptateur réel, ne peut donc pas produire le défaut : « la machine le tire
rarement » (l'issue) ne s'est pas vérifié. Le cœur ne dépend plus de cet effet de bord de l'adaptateur : un
fournisseur dont le blocage n'écrit pas l'entrée ainsi (MC0) y retombait. Une écriture AWS dite partielle
(`partial=bool(bypass)`) n'y mène pas : `_save_block_state` pose alors `partial: True` sur l'entrée, et
`_held_by_an_operation` l'écarte aux deux temps — elle est laissée à l'opérateur ; L1O n'y change rien.

**Figés.** Dans `test_reassert.py`, sur un connecteur simulé qui ne réécrit pas l'entrée. Les quatre
premiers, pour le blocage de la VM seul (`vm` : `_rewrite_block` écrit tout) et pour une entrée fusionnée
(`merged` : la paire par le premier temps) :
- `test_l1o_put_back_after_an_acknowledged_failure_then_gone_again_is_said_a_second_time` : la voie de L1G,
  la carte « reposé une fois » en attente ou acquittée, dans les deux modes. Elle est dite « une deuxième
  fois », et rien n'est écrit ;
- `test_l1o_the_put_back_takes_the_marks_off_in_the_write_of_reasserted_at` : l'entrée sur disque ;
- `test_l1o_said_a_second_time_once_then_nothing_never_written_again` : pas de boucle. La carte en attente,
  rien de plus ; acquittée, rien, passe après passe ; jamais reposé ;
- `test_l1o_the_episode_is_over_even_when_the_write_of_its_end_is_refused` : l'écriture refusée (un disque
  plein). Les marques de l'échec restent sur disque, l'épisode est fini en mémoire, et la passe suivante
  dit. Elle repose aussi, puisque `reasserted_at` n'a jamais été écrit : c'est ce que `unrecorded`
  annonce ;
- `test_l1o_a_partial_put_back_still_marks_its_episode` : la garde du correctif, verte sur `main` ;
- `test_l1o_after_a_restart_the_episode_ended_in_memory_is_never_reopened` (la sonde de la relecture) : la
  fermeture en mémoire (`_EPISODE_OPEN`) seule. Une entrée fusionnée, tout parti, la repose échouée (429),
  sa carte acquittée ; la watch redémarre ; la passe suivante repose, l'écriture de `reasserted_at`
  refusée ; tout repart. L'épisode rouvert en mémoire, la carte acquittée et les marques lisent « déjà
  dit » : ni carte ni écriture. Verte sur `main` (rien n'y rouvre l'épisode), elle garde M3545 ;
- `test_l1o_a_pass_cut_between_its_two_times_ends_the_episode_too`, l'écriture du premier temps faite ou
  refusée : la paire reposée par le premier temps, le second sauté, la carte d'avant acquittée, tout
  reparti tel que la carte l'avait lu. Dit (« une deuxième fois », rien d'écrit, quand l'écriture est
  faite).

Sur le code de `main` 8710dba7, 16 des 18 sont rouges ; les deux verts sont des gardes. Dans
`test_invariant_regressions.py`, `test_a_block_put_back_once_acknowledged_then_gone_again_is_said_a_second_time`
rejoue la voie de L1G par la machine : la promesse de la carte, de bout en bout. Elle est verte sur `main`
(l'adaptateur) et gardée.

**La voie de L1W**, ajoutée après sa fusion (`main` 6899bfb6) — sans son journal, elle n'existe pas : le
défaut de L1W se tait avant.
- `test_reassert.py::test_l1o_the_way_of_l1w_put_back_once_then_written_again_and_gone_is_said_once` :
  `_pair_said` de L1W en `non_disruptive`, la paire reposée une fois par le premier temps ; puis réécrite
  par le blocage de périmètre d'une autre VM (notée dans `perimeter_writes.jsonl`) et repartie avant la
  passe suivante. Dite « une deuxième fois », rien d'écrit, et jamais deux fois (deux passes la carte en
  attente, deux passes acquittée). Trois ordres : la carte « reposé une fois » en attente, ou acquittée
  après l'écriture — rouges sur `main` 6899bfb6, le journal de L1W ne lit qu'une écriture postérieure à un
  acquittement —, ou acquittée avant l'écriture, que le journal de L1W dit aussi : une garde.
- `test_invariant_regressions.py::test_a_pair_put_back_once_written_again_by_another_perimeter_then_gone_is_said_for_each_vm_once` :
  par la machine, les six premières règles de L1W, une passe à modes mêlés (rg-app2/web hors `human_only`)
  qui repose la paire une fois, web de rg-app1 bloquée de nouveau sur le sous-réseau, la paire retirée, une
  passe. Une carte pour chaque VM, « une deuxième fois » pour rg-app2/web, rien de plus à la passe
  suivante. Verte sur `main` 6899bfb6 aussi (l'adaptateur).

**A0** : ni l'oracle ni la machine n'ont bougé.

**Mutants M3540–M3548**, 9/9 par leurs tests à chaque tour (deux tours) :
- M3540, le défaut remis ;
- M3541, l'épisode fini sur disque seul : l'écriture refusée, il reste ouvert ;
- M3542, l'épisode fini en mémoire seul, les marques gardées sur disque ;
- M3543, `reasserted_at` oublié : reposé à chaque disparition ;
- M3544, une repose partielle non marquée : « une deuxième fois » à chaque passe ;
- M3545, `episode(over=False)` dans `_rewrite_block` : l'épisode rouvert en mémoire ;
- M3546, le premier temps qui garde les marques sur disque ;
- M3547, le premier temps qui laisse l'épisode ouvert en mémoire (son écriture refusée, la paire repartie
  se tait) ;
- M3548, le premier temps qui ne finit pas l'épisode (le code d'avant la relecture).

**Corrigé à la relecture.** La première version disait M3545 équivalent : il survivait à `test_reassert.py`
et à `test_invariant_regressions.py` entiers. Il ne l'est pas. Le test de l'écriture refusée n'attrapait
M3541 que par `_NARROWED` (la référence resserrée, que l'épisode clos efface) ; `over=False` l'efface aussi,
si bien que la fermeture en mémoire n'était tenue par aucun test. Un redémarrage la met à nu : la sonde de
la relecture, figée ci-dessus. Les deux types d'entrée sont aussi testés à part : avec la fin d'épisode du
premier temps, une entrée fusionnée seule ne tenait plus M3540–M3542 (le premier temps finissait l'épisode
avant `_rewrite_block`).

**Mesures de L1O.** Invariants avec le correctif, `--hypothesis-seed=N`, quatre à la fois, par la conftest :
- à 60 séquences, N = 1..20 : **20/20 vertes** ;
- à 500, N = 1..7 et 42 : **6/8 vertes**. Les graines 1 et 6 tombent sur L1 (« the block on …/rg-app1/…/web »,
  et « …/Db--01 vanished from Azure ; the reassertion neither put it back nor said so »). Elles tombent sur le
  même L1, pour la même VM, sur le code de `main` 8710dba7 pur : ce n'est pas ce lot. Sur la branche L1W
  5b2700b6 avec ce correctif, les huit graines sont vertes (les graines 1 et 6 remesurées avec la fin
  d'épisode du premier temps) : c'est le défaut que L1W corrige.

Remesuré après la relecture (le premier temps compris), mêmes résultats : 20/20 à 60, 6/8 à 500 (les
graines 1 et 6, sur le même L1). `pytest` complet (sur `main` 8710dba7) : 6 529 réussis, 7 sautés, 1 `xfail`
(celui de L1E, que L1W lève) ; `ruff` propre ; `scripts/mutant_anchors.py` : 2 610 mutants et 32 du jeu de
contrôle, sans faute. Après la fusion de L1W (`main` 6899bfb6) et le test de sa voie : `pytest` complet,
6 653 réussis, 7 sautés, plus aucun `xfail` ; `scripts/mutant_anchors.py`, 2 642 mutants et 32 du jeu de
contrôle, sans faute ; M3540–M3548 9/9 et M3480–M3489 (L1W) 10/10, un tour.

**L1P (03/11, #478) : un blocage entier à port inconnu ne garde pas le port d'un blocage précédent.**
Trouvé par la machine dans la CI de la PR #476 (I4P), Glorfindel seul : « L1: the block of …/Db--01 is
bypassed by a customer allow (db-nic-1 … 443); the reassertion doesn't say so », à l'étape 22, au second
`_bypass_said` de `said_then_back_after_a_full_disk`. Rejouée à l'identique, rouge sur `main` 593f8326, sur la
tête d'I4P et sur L1G : plus ancienne que les trois. **Cause, établie** (l'entrée relevée après chaque étape) :
Db--01 bloquée pour SSH (port 22) — la paire de db-nic-1 déplacée sur le NSG de son sous-réseau, nsg-data,
`allow-ssh` passant avant elle sur nsg-tier ; puis bloquée de nouveau, le port inconnu — une paire sur nsg-tier,
derrière `allow-ssh` —, et `allow-ssh` élargie en une autorisation de tout. L'entrée fusionne le second blocage,
et `_save_block_state` n'y posait le port que s'il était connu : elle gardait le 22. La réaffirmation jugeait
donc sur le seul 22, que la paire de nsg-data tient encore, et lisait ce qui atteint db-nic-1 sur 443
(`allow-https` sur nsg-data, l'`allow-ssh` élargie sur nsg-tier) comme une « exposition » : rien de dit.
L'oracle juge sur le port du dernier blocage (tout port), le tirage de l'étape : il n'a pas changé (A0).

**Correctif** (`glorfindel/response/state.py`, `_save_block_state`). Un blocage écrit en entier pose son port
dans l'entrée, `None` compris — `None` se lit « tout port » ; un blocage partiel n'ajoute qu'un port connu,
comme avant : il est tenu par sa marque (la réaffirmation et ses cartes le laissent à l'opérateur, l'oracle
aussi, `_block_held`), et le blocage entier suivant pose le sien. **Les autres lecteurs du port**, relus : tous
lisent déjà `None` comme tout port — `verify_block_ip` (les placements d'une VM, le périmètre seul, un
périmètre qui tient, `_perimeter_holds`, ce qui reste d'une paire, `_half_bypassed`), tous par
`_shadowing_rules` (`threat_port_open` vrai sans port) ; la réaffirmation repose un blocage avec le port de
son entrée (`reassert.py`, `reassert_perimeters.py`) ; la console et la CLI lisent le `threat_port_open` de
chaque placement, écrit à la pose — un placement d'un blocage antérieur que le nouveau ne réécrit pas garde
son jugement d'alors (l'affichage seul ; la vérification relit Azure). L'adaptateur AWS écrit l'entrée par la
même fonction et ne lit pas le port.

**Figés** (`test_invariant_regressions.py`) : `test_a_block_of_any_port_after_one_of_port_22_is_judged_on_every_port`,
la séquence telle que trouvée (22 règles) et réduite à la main à deux, rouges sur `main`. `test_glorfindel.py` :
`test_a_block_written_again_is_judged_on_its_own_port` (22 puis inconnu : contourné ; inconnu puis 22 : une
exposition), `test_a_partial_block_adds_only_the_port_it_knows`,
`test_a_perimeter_block_of_unknown_port_is_judged_on_every_port` ; `test_reassert.py` : la repose avec son port,
`None` compris. **Mutants M3393–M3399** (le défaut ; la sonde du diagnostic, `if not partial` ; un partiel qui
retire un port ; `None` lu comme 22 par la vérification des placements, du périmètre seul ; `None` lu comme
aucun port par `_shadowing_rules` ; la repose en 22) : 7/7 par leurs tests.

**Mesures de L1P.** Invariants, `--hypothesis-seed=N` : à 60 séquences, N = 1..20, 20/20 vertes ; à 500,
N = 1, 42, 322 et 8675, 4/4 vertes. Le défaut remis (M3393), la machine seule à 60 sur les graines 1..16 :
16/16 vertes — elle n'y arrive que rarement (une fois dans la CI de #476) ; ses séquences figées et le test
unitaire l'attrapent. M3393–M3399 : 7/7 par leurs tests. `pytest` complet : 6 201 réussis, 7 sautés, 2 `xfail` (ceux de L1Qs, hors du lot) ; `ruff` propre ;
`scripts/mutant_anchors.py` : 2 468 mutants et 32 du jeu de contrôle, sans faute.

**L1G (03/11, #461) : un blocage disparu est reposé ou dit — la graine 29, et le L1 d'une adresse
changée sous des écritures refusées.** Deux L1 anciens d'une même famille, « the block … vanished
from Azure; the reassertion neither put it back nor said so », rouges sur `main` : la graine 29 à 60
(trouvée par la mesure d'I3V, rouge aussi avant I3V) et le `xfail` strict figé par L1Qs. Dans les
deux, une carte de dérive acquittée, puis les règles de l'entrée changent d'une façon que les noms
seuls lisent « pas pire » ; la machine tient une carte acquittée pour dite seulement tant que les
règles de l'entrée sont telles qu'à l'acquittement.

**L'instabilité de la graine 29 venait de la machine.** La séquence réduite, rejouée avec ses
tirages, passait une fois sur deux (et `FlakyStrategyDefinition` en réduisant). Ce n'était pas
l'ordonnanceur de `race` : son entrelacement est tiré de la graine (`_Scheduler`), et deux
exécutions de la séquence, comparées étape par étape (le journal du faux, le magasin, les états),
divergeaient à `operator_acknowledges` et nulle part avant. La règle triait les cartes en attente
par leur id — un uuid4, tiré à chaque exécution — : l'index tiré tombait sur la carte de web2 ou sur
celle de web1 selon le tirage des uuid ; la suite de la séquence, et ses tirages, en dépendaient.
**Correctif** (`tests/unit/test_invariants.py`) : les cartes dans l'ordre du magasin (le plus ancien
d'abord, l'ordre où le code les écrit, `_reassert_block_cards`), pour `operator_acknowledges` et
`blocked_again_after_an_acknowledged_drift` ; les tirages et la règle inchangés (A0 : rien d'affaibli,
chaque carte reste atteignable). Rejouée vingt fois ensuite, la séquence tombe chaque fois sur le
même chemin. `PYTHONHASHSEED` fixé ne la stabilisait pas : rien ne venait de l'ordre des ensembles.

**La graine 29, sa cause.** web2 bloquée sur son sous-réseau (la 8ᵉ écriture répondue par un crash
après qu'Azure l'a appliquée) puis pour elle-même (`race` : une entrée fusionnée) ; ses règles et sa
paire parties, dites (« Glorfindel ne le repose pas »), la carte acquittée ; puis web1 bloquée sur le
même sous-réseau (`block_turned_then_reasserted`) : son blocage de périmètre écrit la paire — une par
IP et sous-réseau — que l'entrée de web2 nomme aussi. Les règles de web2 toujours parties, la paire
revenue : « mieux que la carte, pas pire », en silence. **Correctif** (`glorfindel/reassert_said.py`,
`still_said`) : une règle que la carte a lue absente, écrite de nouveau sous notre nom, clôt
l'épisode d'une carte acquittée, comme un blocage écrit de nouveau (L1Q) : ce qui reste parti est
reposé une fois, ou dit. Le premier temps décide de même (`reassert_perimeters._to_write`). Une règle
remise à la main sans avoir été supprimée ne dit toujours rien
(`test_a_drift_card_acknowledged_is_said_again_only_when_it_worsens[better]`, RB1) ; sous une carte
en attente, ce qui revient resserre la référence, comme avant (L1Q).

**Le `xfail` de L1Qs, sa cause.** Son adresse changée, les règles de rg-new/web, toujours sur Azure,
visent l'ancienne : la vérification les nomme « parties » (`_block_pair_state` : `altered`, compté
comme absent). Dites (« le reposer a échoué », écritures refusées), la carte acquittée, puis
supprimées : parties par leur nom les deux fois, la suppression lue « pas pire ». **Correctif**
(`reassert_said._worse`) : une règle que la carte a lue sur Azure, absente maintenant, est une règle
de plus partie — dite, la carte en attente ou non. Le `xfail` est levé ; la séquence figée garde ses
derniers tirages (la règle jouée jusqu'au bout).

**Ce que la vérification dit de plus.** Pour les deux, `verify_block_ip` dit chaque règle de l'entrée
telle qu'elle l'a lue (`rules_seen` : sa signature, `_rule_signature`, ou None absente), depuis les
listages qu'elle a faits — aucune lecture de plus ; un NSG non listé, ou illisible, laisse ses règles
dehors. La carte le garde (`_situation`, `drift_said`), la référence resserrée aussi (`drift_meet` :
présente dans l'une ou l'autre). Seules les règles lues les deux fois comptent ; une entrée plus
ancienne, ou un fournisseur qui ne le dit pas : comme avant, par les noms. **La signature ne sert
encore à aucune décision** : `_back` et `_worse` ne regardent que la présence (None ou non). Elle est
gardée pour une décision future (une règle retournée de nouveau, autrement) ; son mutant, M3286 (par
le nom seul), n'est attrapé que par un test structurel
(`test_the_check_reads_each_rule_of_the_entry_by_what_it_does`), aucun comportement ne le voit.
**`rules_seen` est à la réaffirmation seule** (la relecture 5.5) : `verify_block_ip` le renvoie, et
le nœud de vérification du graphe le versait dans l'`outcome` du cycle — que `memory._cycle_to_text`
reprend, et que le modèle revoit parmi ses cycles passés —, la console dans le journal d'une action
approuvée. Ce lot ne change rien à ce que voit le modèle : `response.policy.as_recorded` l'ôte aux
deux (`agent.verify_action`, `eregion_console/api._verify_approved` — depuis FS1e, `approval.verify_approved`, que la watch appelle sur une demande de la file) ; `_build_user_message`,
`_SYSTEM_PROMPT` et `few_shot_examples.yaml` intouchés. Figés :
`test_agent_nodes.py::test_a_blocks_rules_as_read_never_reach_the_cycle_the_model_sees`,
`test_api.py::test_an_approved_blocks_check_records_no_rule_as_read` ; mutant **M3385** (M3289 est
à U1G).

**Figés.** `test_a_merged_block_whose_pair_another_vm_wrote_again_after_its_card_is_said` (la graine
29 telle que trouvée, treize règles, l'index de la carte celui qui tombe sur web2 ; et réduite à la
main à cinq) ; `test_an_acknowledged_drift_whose_pair_another_perimeter_wrote_is_said_on_the_fake` ;
`test_the_check_reads_each_rule_of_the_entry_by_what_it_does` (au connecteur) ;
`test_a_block_whose_address_changed_under_writes_refused_is_said_when_gone` (le `xfail` levé) ;
`test_reassert.py` : la paire écrite de nouveau sous une carte acquittée (dite, ou reposée hors
`human_only`) et sous une carte en attente (rien de plus), une règle lue là puis supprimée (les deux),
remise à la main (rien), une règle que la carte n'a pas lue (rien), le premier temps qui décide de
même. Rouges sur `main` 19d802d, chaque fois (les gardes « rien de plus » vertes sur les deux).

**Mesures de L1G.** Invariants avec les correctifs, `--hypothesis-seed=N`, quatre à la fois : 60
séquences, N = 1..20, **20/20 vertes**, et la graine 29 verte ; 500 séquences, N = 1..4, **4/4
vertes**. La séquence de la graine 29 telle que trouvée, rejouée vingt fois : verte vingt fois sur la
branche, rouge vingt fois sur le code de `main` 19d802d (les tests de la branche posés dessus).
**Mutants M3280–M3288** : 9/9 par leurs tests à chaque tour (deux tours, 60 séquences) — l'épisode
jamais clos par une règle écrite de nouveau (M3280), clos aussi sous une carte en attente (M3281), une
règle que la carte n'a pas lue lue revenue (M3282), une règle lue là puis supprimée « pas pire »
(M3283), une règle revenue comptée partie (M3284), la vérification qui ne dit pas ses règles (M3285),
qui les dit par leur nom seul (M3286), qui laisse la paire fusionnée dehors (M3287), la carte qui ne
les garde pas (M3288). Réancrés (2/2 chacun) : M1943 (dans `still_said`), M2184, M2997, M3121. **Les
mutants des fichiers touchés** (`reassert.py`, `reassert_said.py`, `reassert_perimeters.py`,
`reassert_cards.py`, `verify_block.py` : 151), un tour à 60 séquences : 148/151 ; M1645 survit, comme
sur `main` (L1Qs) ; M19 et M38 ne sont attrapés que par leurs séquences figées, comme mesuré par L1Q.
`pytest` complet : 5 984 réussis, 7 sautés, 1 `xfail` (le U1 de L1Qs, hors du lot) ; `ruff` propre ;
`scripts/mutant_anchors.py` : 2 367 mutants, sans faute.

**Reste ouvert (L1G).** `_back` compare la lecture à la référence resserrée (la dernière passe sous
l'épisode), non à ce que la carte a lu : une règle revenue pendant que la carte attendait resserre la
référence, et l'acquittement qui suit ne voit plus ce retour. Ce n'est pas une régression — `main` ne
le voyait pas davantage —, et il faut une double faute pour s'y taire : la règle revenue sous la carte
en attente, puis acquittée, puis les autres règles de l'entrée encore parties sans rien de pire.
Relevé par la relecture 5.5, laissé tel quel.

**U1G (03/11, #463) : une règle orpheline ne coupe jamais une VM vivante parce qu'elle en coupe aussi une
que Glorfindel tient.** La graine 10 à 500 de L1Qs, figée par lui en `xfail` strict
(`test_an_orphan_out_rule_left_by_a_vm_whose_address_passed_on_is_taken_off`), rouge sur `main` 19d802d
le `xfail` retiré. **La séquence** (quatre règles de `main`) : Db--01, ses cartes derrière nsg-tier, bloquée
sur son sous-réseau, une de ses règles retournée, supprimée, son adresse donnée à `api` ; api bloquée, une
de ses règles retournée, son adresse changée (10.0.0.7, l'ancienne seconde adresse de db-nic-1), une
nouvelle VM à son ancienne ; un client change l'adresse de rg-app2/web (10.0.0.8, l'autre de db-nic-1) ;
web de rg-app1 bloquée, retournée, supprimée, son adresse reprise. Le balayage suivant, en
`non_disruptive`. **La cause, établie** (chaque passage de `find_orphan_rules` relevé : les cartes, les
règles, l'état) : les deux refus de db-nic-1 (`…-db--01-db-nic-1-1232a8` et `-out`) visent 10.0.0.7 et
10.0.0.8 — api, que Glorfindel bloque, et rg-app2/web, qu'il ne tient pas. `_held_reason` gardait la règle
entière dès qu'**une** des VM coupées était tenue (« la VM visée (api) est isolée ou bloquée par
Glorfindel ») : web restait coupée par une règle que personne ne tient. La garde est juste pour la VM
tenue (sa carte recréée par un `terraform apply`, la règle de l'ancienne carte peut être son isolation :
A3, première relecture), jamais pour une autre adresse — celle-là, la VM tenue ne la porte pas. Le refus
entrant était gardé aussi derrière la règle retournée d'api (I5Q, l'oracle l'exempte) ; le `-out`, sans
règle retournée de son côté, n'avait que la VM tenue pour rester. **Pourquoi l'oracle a raison** (A0) :
`_cutting_orphans(spare=held)` n'épargne que les cartes des VM tenues ; une VM vivante non tenue, coupée
par une orpheline après le balayage, est U1, quelle que soit l'autre VM que la règle coupe. **Correctif**
(`glorfindel/providers/azure/narrow.py`, nouveau ; `sweep.py`, `orphans.py`) : la règle est **réduite**
aux adresses des VM tenues — jamais retirée entière (supprimée, elle ouvrirait la VM tenue : son
isolation peut-être). `find_orphan_rules` sépare ce qu'elle coupe : les VM tenues, et les autres
(`free`) ; avec les deux, `_narrowed` rend les adresses gardées — `None` si une valeur n'est pas une adresse
exacte (`*`, une plage, une étiquette : qui elle prend n'est pas lu, la règle reste entière, comme avant).
Les autres gardes (un état illisible, une règle retournée derrière, une carte manquant à la liste, une carte
de l'état illisible, un autre abonnement) jouent sur `free` : une règle retournée qui attend derrière pour
la VM tenue ne la retient pas, l'adresse de la VM tenue reste refusée. L'orpheline porte `narrow` (les
adresses gardées) et `held` (pourquoi). `remove_orphan_rule` relit l'état sur `free` (une VM tenue depuis la
liste : laissée), rejoue la garde d'I5Q sur `free`, puis `_narrow_rule` relit la règle par son nom —
toujours un refus, ses adresses celles de la liste, sinon laissée (« a changé depuis la liste : jugée de
nouveau au prochain passage ») — et l'écrit avec les adresses gardées (la même forme que le blocage les
écrit, une liste). Le balayage (`orphans.py`) : le mode qui compte est celui des VM libérées (rien ne
change pour la VM tenue), les verrous ceux de toutes les VM coupées ; la carte dit « réduite par
Glorfindel à 10.0.0.7 : … libérée(s) ; la VM visée (api) est isolée ou bloquée par Glorfindel (U1G) » ; en
`human_only`, la commande `az network nsg rule update … --source-address-prefixes 10.0.0.7` (ou
`--destination-…`), « jamais la retirer entière ». La règle réduite reste une orpheline qui ne coupe plus
que la VM tenue : gardée et dite, comme avant. Aucune règle de la machine ajoutée, retirée ni restreinte :
`turned_then_address_reused` et `address_reused_under_a_turned_rule` la tiraient déjà. **La séquence
figée** passe, `xfail` retiré ; elle s'arrêtait à l'échec : le mode de sa dernière réaffirmation,
`non_disruptive`, ajouté (comme U1O). **Tests unitaires** (`test_orphan_sweep.py`, onze, la plupart rouges
sur `main`) : la règle qui coupe une VM bloquée (ou isolée) et une autre réduite à l'adresse de la
première, l'autre rendue à sa conception, la première inchangée, dit ; en `human_only`, rien d'écrit, la
commande de réduction, jamais la suppression ; le mode de la VM tenue ne retient rien, celui de la VM
libérée oui ; la carte recréée d'une VM isolée (deux adresses, une seule gardée), l'isolation tient, la VM
à l'autre adresse libérée — pourquoi réduite et non retirée ; une plage gardée entière ; une règle
retournée derrière pour la VM tenue ne retient pas l'autre ; une VM tenue depuis la liste, une règle
changée depuis la liste : rien d'écrit. **Mutants M3290–M3299** : la VM tenue garde la règle entière (M3290,
la cause), une plage lue comme une adresse (M3291), l'écriture demande la garde pour toutes les VM coupées
(M3292) ou rejoue I5Q sur toutes (M3293), une règle changée depuis la liste réduite quand même (M3294), le
mode de la VM tenue compté (M3295), la suppression conseillée en `human_only` (M3296), une règle retournée
pour la VM tenue qui retient l'autre (M3297), la règle supprimée au lieu de réduite (M3298), une réduction
dite comme un échec (M3299). M760, M778, M779, M1741 réancrés (le même sens). **La relecture 5.5** (« ok » sur
88adffda, trois points) : le verrou de la VM tenue n'était gardé par aucun test — la réduction relit la règle puis
la réécrit entière ; une levée de la VM tenue entre les deux verrait son refus réécrit : le balayage prend le
verrou de chaque VM coupée, la tenue comprise (`test_the_sweep_locks_the_held_vm_too_while_it_narrows`, mutant
M3289 : seulement les VM libérées) ; la carte résolue au premier passage disait « retirée (A3) » d'une règle
réduite — elle dit « réduite par Glorfindel à … » (`resolution`) ; l'étape de `human_only` dit « la watch la
réduit seule ». **À mesurer au banc** : la réécriture d'une règle relue (`security_rules.get`, puis
`begin_create_or_update` de l'objet relu) — ses champs en lecture seule (`provisioning_state`, `etag`, `type`)
renvoyés tels quels, et l'`etag` : accepté, ignoré, ou refusé s'il a changé entre la lecture et l'écriture ;
le faux ne le dit pas (`_restore_bumped` écrit déjà ainsi). La réduction à une seule adresse, en liste, comme le
blocage l'écrit.
**Mesures d'U1G.** Invariants, `--hypothesis-seed=N`, six à la fois : à 60 séquences, N = 10, 73, 29, 1..9,
11..18, **20/20 vertes** ; à 500, N = 10, 73, 29, 7, **4/4 vertes** (la graine 10 comprise). Mutants M3290–M3299 et
les quatre réancrés (M760, M778, M779, M1741) : 14/14 par leurs tests à chaque tour (deux tours). `pytest` complet :
5 981 réussis, 7 sautés, 1 `xfail` (le L1 de L1Qs, hors du lot) ; `ruff` propre ; `scripts/mutant_anchors.py` :
2 368 mutants, sans faute.

**L1A (03/11, #480) : une carte n'est fermée que dans l'écriture de sa remplaçante.** La graine 42 à
500, trouvée par la mesure d'I5S (#477) sur son arbre, `main` 41bef33 fusionné : « L1: the block on
…/rg-app1/…/web vanished from Azure; the reassertion neither put it back nor said so ». Réduite à la
main à quatre règles de `main`, aucune d'I5S : le défaut lui est antérieur.

**La séquence.** `said_then_back_after_a_full_disk` (« disparu ») : web de rg-app1 bloquée (22) sur son
propre NSG, ses règles retirées, dites, acquittées, remises pendant un disque plein, retirées de nouveau,
dites — une carte « a disparu » en attente. `config_changes` : la quarantaine activée. `kept_at_the_lift` :
web de rg-app2 isolée en quarantaine, puis bloquée, sa règle retournée, son adresse donnée à une nouvelle
VM, son état perdu, débloquée. `quarantine_change_comes_back` : web de rg-app1 isolée en quarantaine ; la
quarantaine de rg-app2 vidée, une passe, dite ; l'accès forensique changé, une passe sur un disque plein à
partir de sa quatrième écriture ; la configuration rendue illisible, une passe — le L1.

**La cause, établie** (chaque écriture du magasin relevée pendant la séquence). Dans la passe au disque
plein, le blocage de web est redit (pire) : `reassert._alert` fermait la carte en attente (« Remplacée :
une nouvelle alerte de réaffirmation la suit. »), écriture acceptée, **puis** écrivait la nouvelle —
refusée (ENOSPC). Plus aucune carte du blocage ; l'OSError remonte à la passe (`unrecorded`), la marque
`drift_alerted_at` reste celle d'avant, posée avec la carte fermée. La passe suivante lit le blocage
`unverified` (web derrière la quarantaine, la configuration illisible) : la carte « non vérifiée » est
écrite, mais elle ne dit pas le blocage disparu (L1 compte une carte de l'action, `block_suspicious_ip`),
et `_reassert_block` s'arrête là — rien de plus. La même famille que L2C : ce qu'une écriture refusée
n'a pas écrit, porté par ce qu'une écriture acceptée a fait, ici dans l'ordre de `_alert`. La sonde du
worker d'I5S (la nouvelle carte écrite avant de fermer l'ancienne) tenait la séquence.

**Correctif.** Les deux écritures n'en font plus qu'une : `escalations.record(replaces={id: note})` ferme
les cartes en attente qu'elle remplace, avec leur note, **dans l'écriture même** de la nouvelle, avant le
dédoublonnage (une carte remplacée n'absorbe jamais la nouvelle — c'est pour cela que `_alert` fermait
d'abord). Refusée, rien ne change : l'ancienne carte attend toujours, l'OSError atteint la passe, la marque
n'est pas posée (L1F) ; la passe suivante qui lit le blocage le redit. Une carte que l'opérateur a fermée
entre-temps reste telle qu'il l'a laissée (son mot reste le dernier, `_last_word`). L'oracle n'a pas bougé
(A0).

**Les autres chemins, examinés.** Chaque endroit où Glorfindel ferme une carte, puis en écrit une autre à
sa place :
- `reassert._alert` (dérive d'une isolation ou d'un blocage, levée ou déblocage interrompus, périmètre qui
  ne couvre pas) : corrigé, ci-dessus.
- `say_bypass` (un contournement changé), `say_left` (un autre jeu de règles laissées),
  `say_unreadable_states` (un autre jeu de fichiers illisibles) : fermaient les cartes périmées, puis
  écrivaient — le magasin les aurait fondues sinon (même ressource, action, type). Même correctif
  (`_record(replaces=…)`) ; sans nouvelle carte à écrire (la sienne attend déjà, acquittée, ou plus rien
  d'illisible), elles se ferment comme avant.
- `reassert_quarantine` : la carte d'un changement précédent du même NSG, fermée (« a encore changé »)
  avant la carte du nouveau. Fermée dans son écriture ; une carte fermée parce que le NSG est entier, vide
  ou disparu n'est remplacée par rien, et se ferme comme avant.
- `orphans._sweep` : la carte d'une orpheline dont l'adresse est passée à une autre VM (U1O) et celle dite
  avant le retournement d'une règle (I5Q) étaient fermées au début du balayage, leurs règles redites plus
  bas. Elles sont gardées (`replaced`) et fermées dans l'écriture de la première carte qui dit une de leurs
  règles, ou une carte de leur VM (que le magasin y fondrait) ; celles qu'aucune carte de la passe ne
  remplace (la règle retirée seule, une écriture en cours sur la VM) se ferment en fin de balayage, comme
  avant. Un `record` refusé coupe le balayage (`sweep_orphan_rules` le journalise) : l'ancienne carte attend.
- Rien à faire : `say_unverified` ne ferme rien pour écrire (une carte en attente est mise à jour,
  `refresh`) ; `unverified_over`, `unverified_released`, la fermeture d'un contournement qui tient de
  nouveau, d'une quarantaine entière, d'une orpheline qui ne l'est plus, de `readiness` et de `posture`
  ferment une carte parce que la situation est finie, sans remplaçante. Les fermetures humaines
  (`glorfindel ack`, la console, le bot, la TUI) ne remplacent rien.

**La marque `drift_alerted_at`.** Elle reste posée, à sa valeur d'avant, quand la carte est refusée : elle
s'écrit après `_alert`, que l'OSError interrompt. Ce n'est plus un silence : sa carte attend toujours, et
une passe qui relit le blocage pire le redit (L1Qs : la référence resserrée dès la lecture).

**Figés.** `test_invariant_regressions.py::test_a_block_said_again_as_the_disk_fills_keeps_a_card_through_an_unchecked_pass`
(telle que trouvée, seize règles, et réduite à quatre ; en `xfail` strict au premier commit, rouge sur
`main` 41bef33, levé au correctif) ; `test_reassert.py` : `record(replaces=…)` refusé puis accepté, une
fermeture de l'opérateur gardée ; la séquence à la main (une dérive redite sur un magasin plein, la passe
suivante non vérifiable) ; une isolation disparue de nouveau ; un contournement changé ; un autre jeu de
règles laissées ; un autre jeu d'états illisibles ; une quarantaine changée ; `test_orphan_sweep.py` : U1O
et I5Q. Le magasin y refuse l'écriture qui **ajoute** une carte et accepte une fermeture : c'est l'ordre de
la graine 42 (la faute de la machine, à partir de la n-ième écriture, tombe entre les deux). Rouges sur
`main`, chacun. `test_a_change_whose_card_could_not_be_written_leaves_the_former_unsilenced` (L2Q)
affirmait l'état intermédiaire du défaut (plus aucune carte après le refus) : il affirme maintenant que
l'ancienne attend ; sa conclusion (le retour redit) est inchangée.

**Mutants M3410–M3419**, 10/10 par leurs tests à chaque tour (deux tours, 60 séquences) : les cartes
remplacées jamais fermées, la nouvelle fondue dans l'ancienne (M3410) ; une fermeture de l'opérateur
écrasée (M3411) ; `_alert` qui ferme avant d'écrire (M3412, attrapé aussi par la séquence figée), de même
le contournement (M3413), les règles laissées (M3414), les états illisibles (M3415), la quarantaine
(M3416), l'orpheline d'U1O (M3417) et d'I5Q (M3419) ; l'orpheline remplacée hors de l'écriture, la
nouvelle fondue dedans (M3418). **Réalignés** sur les lignes réécrites : M833, M1257, M1861, M1862,
M1932, M1934, M1939, M1940, M1946, M2265, M3101, 2/2 chacun. M1861 nommait `_resolve`, absent de
`reassert_quarantine.py` : un `NameError`, attrapé par tout test de la ligne. Réaligné sur la fermeture
d'un NSG redevenu entier, sans note, il survivait (0/2) : un test le lit maintenant
(`test_a_quarantine_whole_again_then_back_is_said_while_its_record_is_kept`, vert sur `main`), 2/2.

M1865 (une fermeture de Glorfindel lue comme un acquittement, L2Q) survivait de même après le correctif : son
test fermait A avant que la carte de B soit refusée, ce qui n'arrive plus ; le même test que M1861 le lit, 2/2.

**Mesures de L1A.** Invariants, `--hypothesis-seed=N`, quatre à la fois : à 60 séquences, N = 1..20, **20/20
vertes** ; à 500, N = 42, 1..7, **7/8 vertes**, **la graine 42 comprise**. La graine 5 à 500 tombe sur un autre
L1 (ci-dessous). **Les mutants des fichiers touchés** (`reassert.py`, `reassert_cards.py`,
`reassert_quarantine.py`, `orphans.py`, `escalations.py` : 187), un tour à 60 séquences : 183/187 ; M1645
survit, comme sur `main` (L1Qs, L1G) ; M1865, ci-dessus, attrapé depuis. `pytest` complet : 6 231 réussis,
7 sautés ; `ruff` propre ; `scripts/mutant_anchors.py` : 2 492 mutants, sans faute.

**Hors du lot : deux L1, d'une autre cause**, rouges sur `main` 41bef33 comme sur la branche — aucune carte n'y
est fermée avant sa remplaçante.
- **La CI d'I4P** (#476, py3.11, une graine au hasard ; `nic.get` toujours en 429, `human_only`, port 22) :
  le blocage de web dit, la carte acquittée ; puis `said_then_back_after_a_full_disk` tire la branche
  « isolation » de la même VM. **Cause, établie : la machine, pas le code.** Une fois l'isolation remise
  comme avant, `_gone_comes_back` retire `acked_drift[vm]` — l'acquittement du **blocage** de la VM, que cette
  branche n'a ni retiré ni remis : ses règles sont telles qu'à l'acquittement, la carte acquittée le dit pour
  son épisode, et L1 ne la compte plus. Sonde (jamais un correctif) : retirer l'entrée pour une branche
  « blocage » seulement, la séquence passe. Le correctif est dans la machine : MAK (#481,
  fusionné ; l'oracle ne change pas d'avis sur ce qui est dit : la tenue de ce qui a été acquitté).
- **La graine 5 à 500** : l'entrée fusionnée de Db--01 (paire de périmètre et règles de la VM), la paire
  retournée en autorisation et sa sortante absente, les règles de la VM parties, dites, la carte acquittée ;
  puis le blocage de périmètre d'une autre VM sur le même sous-réseau réécrit la paire (deny, entrée et
  sortie). Les règles de Db--01 toujours parties, la paire revenue : « mieux que la carte, pas pire », en
  silence. **Cause probable** : la famille de la graine 29 de L1G, une règle que la carte a lue absente (ou
  retournée), réécrite sous notre nom par une autre VM, sans finir l'épisode — ici sous une paire **retournée**
  au moment de l'acquittement, peut-être lue par la carte autrement qu'absente (`rules_seen`). À établir : L1H
  (#483).

**U1O (30–31/10, #372) : la carte d'une orpheline suit la VM qu'elle coupe.** Le U1 de la graine
9001 à 2 000, trouvé par la seconde relecture d'I4D, présent sur `main`, figé en `xfail` strict
(`test_an_orphan_kept_behind_a_turned_rule_is_said`). **Cause, établie** (la séquence rejouée, chaque
passage du balayage relevé : les orphelines listées, `orphan_alerts.json`, les cartes en attente avant et
après) : le refus entrant de web (`glorfindel-iso-web-web-nic-8b70f2`, sur nsg-subnet), gardé derrière la
règle de blocage de web retournée en allow (I5Q), est dit pour batch — la VM à son adresse, 10.0.0.4, à
ce moment-là — sur une carte qui nomme bien la règle retournée. Puis l'adresse de batch change
(`customer_changes_ip`) et une nouvelle VM, api, reçoit 10.0.0.4, derrière le même NSG. Au balayage
suivant, en `non_disruptive`, `find_orphan_rules` dit juste : le refus coupe api, gardé derrière la règle
retournée. Mais `orphan_alerts.json` tient une règle pour dite par son NSG et son nom seulement : sa
carte, sur batch, passait pour la dire encore ; et la garde d'I5Q (une carte qui ne nomme pas toutes les
règles retournées est remplacée) la trouvait juste — elle les nomme. Rien ne comparait la VM de la carte
à celle que la règle coupe maintenant : api coupée, aucune carte en attente sur api ni sur le NSG ; la
carte de batch disait coupée une VM qui ne l'était plus. Rien d'ouvert : ce qui coupe n'était pas dit.
Ce n'est pas propre aux orphelines gardées : toute orpheline dite, en `human_only` aussi, gardait sa
carte sur la VM d'avant quand l'adresse passait à une autre — ou à personne, et dans l'autre sens une
carte sur le NSG (« aucune carte ne porte cette adresse ») restait quand une VM la recevait.

**Correctif** (`glorfindel/orphans.py`). Au début du balayage, la carte de chaque orpheline dite est lue
dans le magasin : si elle porte sur une autre ressource que celle que la règle coupe maintenant (la VM
coupée, sinon celle qui tient l'adresse, sinon le NSG — `_resource`), elle est remplacée. En attente :
fermée (« Remplacée : … (U1O) ») et chaque règle qu'elle disait redite — sa raison pouvait être celle de
la règle déplacée, le magasin garde la première. Acquittée : elle reste fermée pour les règles qui coupent
encore sa VM ; la règle déplacée seule est redite, pour la nouvelle. Une fois par changement : une règle
dont la VM ne change pas n'est pas redite (M886 tient). Rien n'est retiré de plus : ce qui est gardé le
reste (I4, I5Q). La carte dit aussi ce que la règle coupe en entier : la VM et sa carte réseau
(« adresse de api (carte api-nic) aujourd'hui »), et chaque autre VM coupée (« Elle coupe aussi … ») ;
le magasin fusionne par VM, la carte porte sur la première.

**La machine.** Aucune règle retirée ni restreinte, aucun oracle affaibli. La séquence de 9001 passe le
balayage, puis la réaffirmation qui la suit (sa dernière valeur tirée, `non_disruptive`, ajoutée : la
séquence réduite s'arrêtait à l'échec). Tests (`test_orphan_sweep.py`), rouges sur `main` : le refus gardé
dont l'adresse passe à api, en `human_only` et en `non_disruptive`
(`test_a_kept_deny_whose_address_passed_to_another_vm_is_said_for_it`) ; une orpheline non gardée, carte
en attente ou acquittée (`…said_again_when_its_address_passes_to_another`) ; l'adresse à personne puis à
api (`…nobody_holds_any_more_is_said_of_its_nsg`) ; une carte partagée par deux règles dont une seule
change de VM, en attente ou acquittée (`test_a_card_two_rules_share_when_one_moves_off_its_vm`) ; une
règle qui coupe deux VM (`…cutting_two_vms_says_both_with_their_nics`).

**Mesures d'U1O.** `pytest` complet, `origin/main` fusionné (L1C) : 4 660 réussis, 7 sautés, 4 `xfail` (un de moins) ; `ruff` propre ;
`mutant_anchors.py` sans faute. Mutants M2260–M2265 (le remplacement retiré ; une carte remplacée qui
laisse tues les autres règles qu'elle disait ; une carte acquittée qui fait redire les règles restées sur
sa VM ; la carte réseau tue ; la seconde VM coupée tue ; la carte remplacée laissée en attente) : 6/6 par
leurs tests, deux tours (60 séquences, graine 42). Par la machine seule, M2260 : 0/3 à 500 (graines 9001,
42, 101) — la séquence réduite ne vient pas dans 500 —, tué à 2 000 sur la graine 9001 (le U1 de #372 :
`glorfindel-iso-web-web-nic-8b70f2` coupe api, aucune carte en attente ne la nomme). Invariants sur le correctif : 500 séquences sur les graines 9001, 42, 101, 777,
31337 et 1618, puis 2 000 sur les graines 9001, 322 et 1618, verts. Harnais avant/après au même budget (60 séquences, graine
Hypothesis 42, `--jobs 4`) sur les 16 mutants d'`orphans.py` (M701, M760, M768, M769, M776, M883, M886,
M887, M889, M1737–M1740, M1744–M1746) : 16/16 à chaque tour avant (`d05eade`) et après ; aucun perdu.

**Relecture d'U1O (31/10) : deux trous de la même famille.** (1) **Une seconde VM coupée plus tard**
(sonde P6 du relecteur) : la carte de web porte .4 et .6 ; web supprimée, batch reçoit .4 et la carte dit
batch ; plus tard api reçoit .6, coupée par la même règle. Seul `_resource(o)`, la première VM coupée,
était comparé : il ne changeait pas, rien n'était redit, aucune carte en attente ne nommait api — « chaque
VM coupée » n'était vrai qu'à la première fois. Désormais `orphan_alerts.json` garde, sous `_said`, les VM
que chaque règle coupait quand sa carte a été dite (`_said_of` : chaque VM coupée ; aucune coupée, la VM à
l'adresse marquée `~` — son NSG ne la gouverne pas — ou le NSG), et la carte est remplacée quand cet
ensemble change. Le cas voisin vient avec : une VM toujours à l'adresse que le NSG cesse de gouverner
(`cut` vide) remplace la carte qui la disait coupée par une carte moyenne. Une entrée d'avant la relecture
(sans `_said`) est comparée comme avant, par la VM de sa carte, puis complétée. (2) **Une lecture
partielle des cartes réseau fermait une carte juste** (sonde P1) : batch coupée et dite, puis
`network_interfaces.list_all()` ne rend plus sa carte réseau, sans erreur (Reader sur certains groupes de
ressources) : `now_on` vide, la carte de batch fermée « passée depuis à nsg-subnet », remplacée par une
carte qui disait à tort qu'aucune carte ne porte l'adresse — et, si la lecture oscille, du bruit. Une VM
qui sort de l'ensemble sans qu'une autre y entre devait être prouvée partie (vue par la dernière liste
sur une carte réseau, ou un 404 sur la VM — preuve remplacée à la seconde relecture, ci-dessous). Sinon la
carte reste et le passage le dit (`outcome: unread`, la liste partielle). Quand une VM entre, la carte est
remplacée sans attendre la preuve : ce qui coupe se dit d'abord (U1). (3) La note d'une carte remplacée quand personne ne tient l'adresse dit « vise
une adresse qu'aucune carte ne porte plus (U1O) » (elle disait « passée depuis à nsg-subnet ») ; « coupe
désormais … » quand une VM s'ajoute, « … que ce NSG ne gouverne plus » dans le cas voisin.

Tests, rouges sans la relecture (`test_orphan_sweep.py`) : `test_a_second_vm_cut_later_by_a_rule_said_is_said`
(en attente, acquittée), `test_a_vm_its_nsg_no_longer_governs_is_said_not_cut`,
`test_a_vm_missing_from_a_partial_nic_listing_keeps_its_card` (la carte reste deux passages, puis batch
supprimée : remplacée, la note juste). Mutants M2266–M2271 (la VM de la carte comparée seule ; la marque
`~` perdue ; une VM absente de la liste prise pour partie ; M2269 et M2270, redéfinis à la seconde
relecture ; la note « passée depuis à » le NSG) : 6/6 par leurs tests, deux tours (60 séquences), et
M2260–M2265, ancres mises à jour, 6/6 encore. `pytest` complet : 4 664 réussis, 7 sautés, 4 `xfail` ;
`ruff` propre ; `mutant_anchors.py` sans faute ; invariants à 500 sur les graines 9001, 1618 et 42, verts.

**Seconde relecture d'U1O (31/10) : la preuve d'un départ, au niveau de la carte réseau.** La règle tenue :
une VM dite coupée ne quitte la carte que sur une preuve par la carte réseau qui tenait l'adresse ; sans
preuve, elle reste nommée ; ce qui entre se dit tout de suite, sans lâcher ce qui sort. Trois fuites
(sondes du relecteur). **P7** : dans le même passage, la liste omet la carte réseau de batch (toujours
coupée) et api entre — `came` non vide, aucune preuve n'était demandée : la carte de batch fermée « passée
depuis à api », faux, et plus rien ne nommait batch. La preuve porte maintenant sur chaque VM qui sort,
quoi qu'il entre ; une VM non prouvée reste dans `_said` (`kept`) et la nouvelle carte la nomme (« Elle
coupait aussi batch (carte batch-nic) : non relue depuis. »), la note « coupe désormais api (carte
api-nic), batch (carte batch-nic) ». **P9** : « vue sur une autre carte réseau » ne prouvait pas le départ
— batch a deux cartes réseau, celle qui tient .4 dans un groupe de ressources que la liste omet. `_said`
garde, pour chaque VM, la carte réseau qui tenait l'adresse ; le départ n'est prouvé que si cette carte
réseau, relue par son id (`AzureConnector.nic_left_addresses`, `readers.py`), rend 404 ou se lit sans
aucune des adresses de la règle (préfixes compris ; une étiquette de service ne prouve rien). 403, 429,
absence de la liste : rien. Le raccourci par la liste (`_orphan_seen_vms`) est retiré, `sweep.py` n'y gagne
rien. Une carte dite avant `_said` ne gardait que sa VM : ses cartes réseau d'aujourd'hui la prouvent
(`vm_left_addresses`) ; la VM illisible ne prouve rien. **Troisième relecture** (P10, P12) : une VM
supprimée n'était jamais lâchée — sa carte réseau gardée (le défaut d'`az vm delete`) tenait encore
l'adresse, la VM restait « non relue depuis » pour toujours ; une carte réseau qui n'est plus attachée à la
VM notée prouve le départ, et un 404 sur la VM aussi (carte d'avant `_said`) — la carte réseau qui tient
encore l'adresse est dite par la liste comme ce que la règle coupe, rien ne se tait. Tests
`…vm_deleted_with_its_nic_kept_is_let_go`, `…said_before_the_review_lets_go_of_a_vm_deleted`, rouges sur
`dad34fb` ; mutant M2279. M2260–M2279 : 20/20, deux tours ; `pytest` complet 4 676 réussis ;
invariants à 500 puis à 2 000 sur la graine 9001, verts.
**P8** : une entrée de `_said` d'une autre forme (`[null]`, `5`, `[1, 2]`) arrêtait le balayage à chaque
passe ; chaque entrée est validée (`_valid` : une liste de noms, ou d'entrées `vm`/`nic`/`ip` en chaînes),
sinon tenue pour absente. **Trouvé en route** : le bloc d'I5Q plus bas réutilisait le nom `said` (les
raisons des cartes) ; `_said` était perdu à chaque passe pour les cartes restées en place, et la
comparaison retombait sur celle d'avant — la variable s'appelle `cut_said`.

Tests (`test_orphan_sweep.py`), rouges sur `5083ca7` : `…partial_listing_stays_named_when_another_comes`
(P7 : api dite, batch nommée, la note juste, la carte stable deux passages puis la liste revenue),
`…seen_on_another_nic_is_no_proof_it_left` (P9), `…said_entry_of_another_shape_never_stops_the_sweep`
(P8 : `[null]`, `5`, `[1, 2]`, `[{"vm": 3}]` ; `"x"` passait déjà). Gardes : `…nic_unread_proves_no_departure`
(403, 429), `…said_before_the_review_proves_a_departure_by_the_vms_nics`. Mutants M2269, M2270 redéfinis
(une carte réseau lue qui tient l'adresse comptée partie ; une lecture refusée comptée partie) et
M2272–M2278 (la preuve demandée seulement quand rien n'entre ; la VM gardée tue dans la carte ; la VM gardée
non retenue dans `_said` ; une entrée d'une autre forme lue ; un `_said` qui n'est pas une liste parcouru ;
la marque « personne » gardée à côté d'une VM non prouvée ; les cartes réseau d'une VM d'avant `_said`
jamais preuve). M2260–M2278 : 19/19 par leurs tests, deux tours (60 séquences) — M2270 survivait au
premier passage : le test refusait toute lecture de carte réseau, la liste du faux comprise, et la carte
restait parce que le balayage n'avait pas tourné ; il ne refuse plus que la relecture de la carte réseau
de batch, et vérifie que le passage a tourné. `pytest` complet : 4 674 réussis, 7 sautés, 4 `xfail` ;
`ruff` propre ; `mutant_anchors.py` sans faute ; invariants à 500 sur les graines 9001 et 42, puis à
2 000 sur 9001, verts. `orphans.py` 401 lignes, `readers.py` 383, `sweep.py` 494 (une de moins).

**Ouvert, hors lot — fermé par ISO29 (#1740)** : un magasin d'escalades vidé par l'opérateur laisse dans
`orphan_alerts.json` des cartes absentes du magasin ; la règle n'était jamais redite (le balayage la tenait
pour dite, et la comparaison d'U1O passe les cartes qu'il ne connaît pas). C'était déjà le cas avant U1O.
ISO29 la redit une fois (registre, R-C09) : une orpheline dite, toujours là, dont la carte n'est plus du tout
dans le magasin, ni en attente ni résolue, a une carte neuve, du même type, du même niveau, des mêmes mots,
qui dit pourquoi elle revient ; la carte se reconnaît par l'identifiant qu'`orphan_alerts.json` garde,
jamais par son texte, et un identifiant illisible compte présent. Un magasin qui ne se lit pas en entier (une
ligne qui n'est pas une carte, une lecture refusée) ne vaut jamais « vidé » : rien n'est redit, le journal le
dit une fois. Rouge sur `d9bd91ac` : `test_orphan_said_again.py::…_is_said_again_once` (le magasin vidé ou
supprimé, la règle toujours là, la VM toujours coupée, aucune carte). Mutants M446–M449, M464 : la carte
partie jamais redite ; une carte résolue redite ; un magasin illisible lu comme vidé ; la carte cherchée
par la clé de la règle, redite à chaque passe ; un identifiant illisible compté absent — 5/5 pris par
leurs tests, qui lisent les cartes du magasin, `orphan_alerts.json` et le journal.

**ISO31 (#1745), la relecture d'ISO29 : une passe occupée, une carte retirée, un identifiant d'une autre
forme.** Trois défauts. (1) La passe qui redirait une règle dont la carte a quitté le magasin la sautait,
une écriture en cours sur la VM coupée (`_remove` → `busy`, en `non_disruptive` ou `full_auto`), après
l'avoir sortie d'`orphan_alerts.json` : la suivante la disait comme neuve, sans « Said again », et sans
la VM partie sans preuve que la carte nommait (U1O, `kept`). (2) Une règle que la watch retirait
elle-même sur cette passe avait, sur sa carte fermée aussitôt, « Said again » après « Glorfindel removed
it ». (3) Un identifiant de carte qui n'est pas une chaîne dans `orphan_alerts.json` (une liste, un
objet) faisait tomber tout le balayage, chaque minute (`unhashable type`) : aucune autre orpheline dite
ni retirée (registre, R-C18). Une carte sans identifiant dans le magasin : résolue, elle faisait tomber
la passe ; en attente, le balayage la fermait à tort (`resolve(None)`).
Correctif (`glorfindel/orphans.py` ; `glorfindel/orphan_alerts.py`, nouveau, la lecture et l'écriture
d'`orphan_alerts.json` sorties d'`orphans.py`, qui passait les 500 lignes) : une règle sautée occupée
retrouve sa carte d'avant, la passe suivante la redit et nomme encore la VM partie ; la phrase de la redite
jamais sur une carte retirée ; un identifiant d'une autre forme compte présent (rien de neuf, la valeur
réécrite telle quelle, le journal une fois) ; une carte sans identifiant n'est la carte d'aucune règle.
Rouge sur `5382dd3f` : 8 des 12 tests de `tests/unit/test_orphan_busy_pass.py` (la passe occupée,
deux modes et la VM partie ; la carte retirée, deux modes ; l'identifiant d'une autre forme, liste et
objet, `pass failed` ; la carte sans identifiant, résolue `pass failed`, en attente fermée). Mutants M470–M474 : la passe
occupée qui perd la redite ; la redite sur une carte retirée ; l'identifiant d'une autre forme lu absent ;
puis comparé, la passe qui tombe ; la carte sans identifiant qui fait tomber la passe ou que le balayage
ferme (le retour à l'ancien code) — pris par leurs
tests, qui lisent les cartes du magasin, `orphan_alerts.json` et le journal. Reste : une règle remplacée
(U1O, I5Q) sautée occupée perd ce que sa carte disait couper (registre, R-C09 ; #1746) — fermé par ISO32.

**ISO32 (#1746), la relecture d'ISO31 (constat 3) : une carte à remplacer, sa règle sautée occupée.**
batch coupée, sa règle dite en `human_only`, sa carte au magasin ; l'adresse passe à api, la carte réseau de
batch ne prouve pas qu'elle l'a quittée (U1O, `kept`). Une passe en `non_disruptive` saute la règle,
une écriture en cours sur api (`busy`) — après que la boucle d'U1O l'a sortie d'`orphan_alerts.json` et
mise dans les cartes à remplacer : la passe fermait en fin de passe la carte de batch (« Replaced … »)
qu'aucune carte ne remplaçait, et perdait ce qu'elle disait couper (`_said`) ; pendant une passe, aucune
carte en attente sur la VM coupée, puis la règle redite pour api, batch jamais plus nommée.
Correctif (`glorfindel/orphans.py`) : une règle sautée occupée retrouve l'état qu'elle avait au début de
la passe — sa carte (y compris celle qu'U1O ou I5Q lui avait ôtée), et ce qu'elle disait couper ; une carte
à remplacer que tient une règle sautée ne se ferme pas en fin de passe. Si une autre écriture de la passe
l'a déjà fermée (la carte qu'elle partageait avec une règle redite, I5Q : le refus gardé derrière la règle
retournée est redit le premier), la règle sautée n'y est pas laissée : elle sort d'`orphan_alerts.json`,
ce qu'elle disait couper gardé, et la passe suivante la redit en nommant encore la VM partie. Aucune
écriture ni lecture de plus à Azure ; aucune carte de plus. Rouge sur `6e574735` : 3 des 5 tests de
`tests/unit/test_orphan_replaced_busy.py` (la carte fermée par la passe occupée, deux modes ; batch plus
nommée à la passe suivante). Mutants M475–M479 : la passe occupée qui ferme la carte remplacée ; la clé
non remise (le seul retour d'ISO31) ; `_said` perdu ; la règle sautée non notée ; la règle laissée sur une
carte fermée par une autre écriture — pris par leurs tests, qui lisent les cartes du magasin et
`orphan_alerts.json`.

**ISO33 (#1749) : le balayage des orphelines découpé, rien de son comportement changé.**
`glorfindel/orphans.py` avait atteint 498 lignes et `_sweep` 239. Les boucles qui décident quelles cartes
une passe remplace — U1O (l'adresse passée à une autre VM, une VM partie sans preuve gardée nommée) et
I5Q (le refus gardé derrière une règle retournée) — passent, ligne pour ligne, dans
`glorfindel/orphan_replaced.py` (`unproven_left`, `replace_moved`, `replace_unnamed`) ; la fin de la
passe (les cartes que rien ne remplace fermées, les règles qui ne sont plus orphelines lâchées,
`orphan_alerts.json` réécrit) devient `_end_pass`. La passe leur passe ce qu'elles partagent et reprend
ce qu'elles rendent, aucune globale. `orphans.py` : 426 lignes, `_sweep` 139 ; le nouveau module : 128
lignes, chaque fonction sous 50. `orphans.py` entre aux plafonds de `tests/unit/test_file_sizes.py`, le
nouveau module y est tenu seul (300 lignes, 50 par fonction), avec le test de la garde. Aucun test
existant modifié ; `scripts/check_paragraphs.py --code` : aucune ligne perdue. Les 11 mutants posés sur
les lignes déplacées réancrés sur le nouveau module, texte inchangé ; M481–M483 sur les coutures (les VM
gardées sans preuve non passées à la boucle qui remplace ; le rapport de la passe non passé à celle qui
les garde ; les règles sautées occupées et les cartes fermées échangées en fin de passe). Les 58 mutants
du balayage, pris.

**U7D (30/10, #368) : la graine 1006, l'opérateur du démontage ; un déblocage partiel élague son
état.** Le défaut figé en `xfail` strict par la relecture de L1B, atteint à 60 séquences.
**La cause, établie** (instrumentée pas à pas sur la séquence réduite, puis la séquence entière
rejouée) : **ce n'est pas le code.** db-nic-0 (Db--01) a changé d'adresse, et web (rg-app2), en
quarantaine, a reçu l'ancienne (10.0.0.6). Une règle du blocage de Db--01 sur nsg-tier, retournée en
allow par le test, vise 10.0.0.6 ; notre refus de Db--01 sur nsg-subnet vise la même adresse. Le
démontage lève web en premier : web revient sur nsg-tier — l'allow l'ouvre maintenant. Le déblocage de
Db--01 lit les deux règles (l'hypothèse de la fiche, qu'il ne les retrouve pas, est fausse), garde
l'allow (la retirer retirerait à web ce qu'elle lui ouvre, I4B) et le refus qu'elle attend derrière
(I5Q), les dit toutes deux « gardée » et répond `unblock_partial`, trois fois. L'opérateur du démontage
ne remettait les règles retournées qu'**avant** les levées (I4B), quand cette allow ne visait encore
aucune carte que son NSG gouverne (web en quarantaine) ; la levée de web la rend « visant une autre
carte » après coup. Le trou de l'opérateur, comme la graine 101 d'I4B.

**Le correctif, dans le démontage.** Après un déblocage qui n'aboutit pas, il vérifie d'abord que ce
qui est gardé est dit (`_kept_said`, sans faute : statut jamais `unblocked`/`not_found`, chaque règle
gardée nommée « gardée » là où le déblocage regarde — un contrôle de plus, A0), puis l'opérateur remet
les règles retournées comme dit (`_operator_puts_turned_back`, le journal du test), et le déblocage est
relancé ; l'assertion d'I7 reste entière. Aucune règle de la machine retirée ni restreinte. Un
déblocage qui se tairait tombe comme avant. **Un déblocage qui garderait à tort ne tombait pas** —
la première version le disait, à tort (la relecture, ci-dessous) : l'opérateur remettait les
retournées, le déblocage suivant retirait tout, et I7 ne voyait plus rien. Depuis la relecture, le
démontage exige aussi que chaque règle restée soit une de celles que l'oracle dit gardées. Rejouée
sur `main` d380df5, la séquence entière de 29
étapes (graine 1006 à 60) passe avec ce seul changement. Le `xfail` est levé
(`test_a_blocks_rules_on_a_reused_address_go_with_the_unblock`, rouge sur `main` e75d527 sans le
changement du démontage).

**Le voisin (constat 3 de la relecture de L1B), un défaut du code.** Un `unblock_partial` gardait dans
son entrée tous les placements, ceux dont il avait retiré les deux règles aussi. Un blocage écrit
ensuite en entier (un périmètre, `_save_block_state`) les refusionnait ; la vérification lisait la
carte dont le placement n'avait plus de règles comme disparue derrière le périmètre (`held_missing`) :
« a disparu d'Azure en partie », une fausse carte en `human_only`, et hors `human_only` « reposé une
fois » — les règles réécrites que l'opérateur avait demandé de retirer. **Correctif**
(`providers/azure/unblock.py`) : les placements dont les deux règles ont quitté Azure dans ce déblocage
(supprimées ou déjà absentes, jamais gardées par la garde ni en échec) quittent l'entrée ; un placement
dont une règle reste, dans un sens ou l'autre, est gardé pour le déblocage suivant. L'entrée relue juste
avant l'écriture (seuls ces placements filtrés). Figés :
`test_a_partial_unblock_forgets_the_rules_it_took_off` (une carte au rôle retiré, 403 ; puis un
périmètre et une passe, dans les deux modes — rouge sans le correctif : la fausse carte, puis la
réécriture) et `test_a_partial_unblock_keeps_only_the_placements_it_could_not_take_off` (l'entrée,
l'entrant ou le sortant qui reste). `unblock.py` : 316 lignes.

**Mutants M2210–M2212** (l'élagage retiré ; un placement en échec élagué aussi ; seul le sens sortant
compté) : 3/3 par leurs tests à chaque tour. Par la machine seule (500 séquences, deux tours) : M2210 et
M2211 0/2, attrapés par les séquences figées seules ; M2212 survit à la machine, attrapé par son test.
L'état (un déblocage partiel, puis un blocage entier qui ne réécrit pas le placement retiré, puis une
lecture qui le compte) reste rare. Pas de mutant pour la graine 1006 : le correctif est dans le démontage.

**Mesures d'U7D.** `pytest` complet : 4 567 réussis, 7 sautés, 4 `xfail` avant les deux séquences figées ; après la fusion de `main` (d05eade, I4D compris), 4 639 réussis, 7 sautés, 7 `xfail` (les deux d’U7D ; #363, #366 deux fois, #369, #372) — et sur l'arbre fusionné, les 31 graines à 60 et 1006, 42, 322, 8675 à 500, vertes ; `ruff` propre ;
`scripts/mutant_anchors.py` sans faute. Invariants : à 60 séquences, 31 graines (1 à 20, 25, 42, 101,
202, 322, 555, 777, 1006, 1618, 8675, 31337), vertes avant (`main` e75d527 : 1006 n'y tombe plus — la
machine de L1B tire autrement que celle de sa relecture) et après ; la graine 1006 à 60 tombe sur
d380df5 et passe avec le démontage corrigé ; à 500, les graines 1, 42, 101, 322, 777, 1006, 8675 et
31337, vertes ; à 2 000, les graines 42, 777 et 8675 vertes ; 1006 et 322 tombent sur L1 (« … is bypassed by a customer allow ; the reassertion doesn't say so » : une isolation d'api, 14 étapes ; un blocage de Db--01, 25
étapes ; après un rôle retiré, aucune étape du déblocage dans la première). Rejouées tirage par tirage, rouges avec le
même message sur `main` e75d527 : **hors du lot**, la famille de #369 (L1C, en vol), figées en `xfail` strict
(depuis la relecture : la 322 réglée par L1C, la 1006 routée vers #378 — ci-dessous)
(`test_an_isolation_bypassed_after_the_role_is_taken_is_said`, `test_a_block_bypassed_after_the_role_is_taken_is_said` ;
`_replay` rejoue une séquence telle qu'Hypothesis l'imprime, une règle à la fois depuis la relecture, chacune avec ses propres tirages). Harnais avant/après (60 séquences, deux tours, `--jobs 4`,
`--hypothesis-seed=7368`) sur les 70 mutants du déblocage, du blocage, des règles retournées et de la
vérification du blocage : 65/70 attrapés à chaque tour sur e75d527, 65/70 après, à l'identique (M19,
M21, M23, M38 et M1964 par leurs séquences figées seules, des deux côtés), plus les trois nouveaux
(68/73). Aucun perdu.

**La relecture d'U7D (31/10).** (1) **Le trou de l'oracle du démontage** (A0). `_kept_said` vérifiait
que chaque règle que l'oracle dit gardée est nommée « gardée », jamais l'inverse. La sonde du relecteur
— le déblocage, une règle gardée à bon droit, garde toutes les suivantes — rendait `unblock_partial` sur
la graine 1006 avec quatre règles gardées sans raison ; l'opérateur remettait les retournées, le
déblocage suivant retirait tout : accepté (seules cinq séquences figées l'attrapaient, la machine non).
Le démontage exige maintenant, après `_kept_said` et avant l'opérateur, que chaque règle de blocage de
la VM restée soit une de celles que l'oracle dit gardées (`_kept`, le journal du test, NSG et nom),
sinon I7. **Ce n'est pas un affaiblissement** : la condition s'ajoute à celles d'avant, sur l'état que
le démontage regardait déjà ; rien de ce qu'il refusait n'est accepté. Mutant **M2213** (la sur-garde) :
attrapé par la séquence figée de la graine 1006 avec le démontage durci, pas avec celui d'avant (mesuré :
verte) ; par la machine seule à 60 (graine 7368), 0/2. (2) **Le même défaut par un autre chemin**
(`blocks.py`, `state.py`) : un déblocage retire toutes ses règles, puis sa dernière écriture d'état
échoue (disque plein dans `_clear_block_state`) ou le processus meurt juste avant ; l'entrée garde ses
placements, `unblocking_at` posé ; un blocage entier (un périmètre) les refusionnait — `held_missing`,
la fausse carte. Un blocage écrit en entier sur une entrée marquée `unblocking_at` ou `unblock_failed`
ne garde des anciens placements que ceux dont une règle est encore sur leur NSG (`_placement_alive`, une
lecture par NSG à l'écriture ; illisible : gardé, A0). Sans marque, ou pour un blocage partiel, la
fusion reste celle d'avant : une disparition reste dite, les deux essais d'un blocage partiel connus.
Remplacer les placements au lieu de fusionner aurait perdu la trace d'une règle gardée encore là (I7).
Figés : `test_a_whole_block_after_a_cut_off_unblock_forgets_what_it_took_off` (disque plein, crash ;
deux modes ; rouge sans le correctif, `held_missing`), et deux tests de `test_glorfindel.py` (la règle
de fusion, marque par marque ; un NSG illisible garde le placement). Mutants **M2214–M2217** (tout
refusionné ; élagué sans marque ; élagué pour un blocage partiel ; illisible lu « parti »). (3) **Après
L1C** (#369, 48e42c8) : la séquence de la graine 322 passe — ses tirages complétés jusqu'au retour après
le disque plein (`_bypass_comes_back`, ceux du relecteur), son `xfail` levé ; celle de la graine 1006
reste rouge, routée vers #378. `_replay` prend chaque règle avec ses tirages et échoue (`pytest.fail`,
pas une `AssertionError` qu'un `xfail` strict compterait) dès qu'une règle en laisse.
**Mesures de la relecture** (arbre fusionné avec `main` 48e42c8) : `pytest` complet 4 668 réussis, 7 sautés,
5 `xfail` ; `ruff` propre ; `scripts/mutant_anchors.py` sans faute (1 680 mutants). Invariants avec le démontage
durci : à 60 séquences, 16 graines (1 à 8, 25, 42, 101, 322, 777, 1006, 8675, 31337) ; à 500, 1, 42, 101, 322, 777,
1006, 8675 et 31337 ; à 2 000, 1006 et 322 — tout vert (la séquence figée de la 1006 à 2 000 reste rouge, la machine
de L1C ne la tire plus). Mutants M2210–M2217 : 8/8 à chaque tour (60 séquences, deux tours, `--hypothesis-seed=7368`).
Harnais avant/après sur les 97 mutants du déblocage, du blocage, des règles retournées, de la vérification du blocage et
de l'état : 91/97 sur 48e42c8, 91/97 après, mutant par mutant à l'identique (M19, M21, M23, M38, M1964 par leurs
séquences figées seules ; M36 survit des deux côtés, comme avant). Aucun perdu.

**D79 (31/10, #379) : un refus total d'une ancienne version gardé pour une règle retournée ; l'opérateur
du démontage.** La graine 1 à 500 de la machine de L1Q, figée en `xfail` strict (quatre règles).
**La cause, établie** (le monde relevé après chaque règle, puis au démontage) : **ce n'est pas le
code.** api (rg-edge) porte une isolation d'une ancienne version — `glorfindel-isolation-deny-all` et
`-out`, sur `*`, à 100, sur nsg-api-nic, son état gardé. Une nouvelle VM, api (rg-app1), reçoit ce NSG
(`joins_an_old_isolation` : isolée puis levée), y est bloquée (`perimeter_lifted_beside_a_block`), le
rôle retiré ; puis sa propre règle de blocage entrante sur ce NSG, à 200, est retournée en allow
(`block_turned_then_reasserted`) : elle vise 10.1.0.5, l'adresse de la nouvelle api. Au démontage, la
levée de l'ancienne api demande la garde d'I4C pour le refus total : sur `*`, il coupe toutes les cartes
que son NSG gouverne (`turned._cuts_all`), la nouvelle api comprise, et la règle retournée attend
derrière lui pour elle — retiré, l'attaquant joignait la nouvelle api sur tous ses ports. Elle le garde,
le dit (`release_partial`, « …/glorfindel-isolation-deny-all gardée : notre règle
glorfindel-block-…-api-api-nic-4-679cdb (nsg-api-nic), retournée en autorisation par quelqu'un, vise
10.1.0.5 : … la remettre en refus, ou la retirer »), trois fois. Garder n'ouvre rien (A0) ; l'oracle
accepterait aussi le retrait (la vue propre de la nouvelle api compte sa propre règle retournée :
`reopenable`) — la garde est prudente, et elle dit exactement ce qu'elle garde et pourquoi.
**L'opérateur du démontage** remettait les règles retournées visant une autre carte (I4B,
`_turned_aimed_elsewhere` : celle-ci vise sa propre VM) ou attendant derrière un de nos refus sur une
adresse (I5Q, `_cutting_others` : ni les noms fixes d'une ancienne version, ni `*`). Jamais une règle
retournée derrière le refus total d'une ancienne version : le trou de l'opérateur, comme la graine 1006
d'U7D.

**Le correctif, dans le démontage, comme le déblocage d'U7D.** Après une levée qui n'aboutit pas,
l'oracle calcule ce qu'une ancienne version a laissé pour la VM et qui retient une règle retournée
(`_older_held` : le journal du test, `legacy` et `tampered`, jamais l'état du code — le refus encore là,
sur `*` ou sur l'adresse d'une carte d'une autre VM que son NSG gouverne, la règle retournée sur un NSG
de cette carte, dans le même sens, prenant son adresse). S'il retient quelque chose, le démontage vérifie
d'abord (deux contrôles de plus, A0) que **chaque règle de l'ancienne version restée est une de celles
que l'oracle dit retenues** — aucune gardée sans raison, sinon I7 — et que **chacune est dite « gardée »
avec la règle retournée qu'elle retient**, nommée — sinon I3 ; puis l'opérateur remet comme elles étaient
les règles retournées nommées, comme dit, et la levée est relancée, jusqu'à ce qu'elle aboutisse ou ne
retienne plus rien que l'oracle voie ; l'assertion d'I7 reste entière. Rien de ce que le démontage
refusait n'est accepté : le chemin ne s'ouvre que si l'oracle voit une règle retenue, et la levée doit
finir `released`. Aucune règle de la machine retirée ni restreinte, aucun oracle affaibli. Le `xfail` est
levé (`test_an_older_deny_all_kept_for_a_turned_rule_on_a_redeployed_nic`), complété : la règle sortante
(`-out`, derrière `…-deny-all-out`) à côté de l'entrante trouvée, et la levée de l'ancienne api lancée
une fois avant le démontage (gardée, dite ; l'état reste ancien, la relecture d'I4C) — les quatre cas
rouges sur `main` 72bb58f (« I7: …/rg-edge/…/api could not be released »), verts après.

**Mutants M2320–M2322**, dans `older.py`, ce que l'opérateur seul aurait caché : M2320 (la levée, une
règle gardée à bon droit, garde aussi la suivante : la sur-garde), M2321 (le refus gardé tu : « gardée »
perdu), M2322 (dit gardé sans la règle retournée qu'il retient : rien à remettre). Attrapés par la
séquence figée avec les deux contrôles, 3/3 ; avec l'opérateur seul (les contrôles ôtés), la séquence
figée verte pour les trois (mesuré : 0/3) — comme M2213 d'U7D. Pas de mutant de correctif : le code ne
change pas.

**La relecture de D79.** (1) **Le premier contrôle était plus étroit que celui d'U7D** (A0) : il ne
comptait que les noms fixes de l'ancienne version. Une règle de placement d'aujourd'hui de la même VM
(`glorfindel-iso-<empreinte>`), gardée sans raison à côté d'eux, passait : l'opérateur remettait la règle
retournée, la levée suivante retirait tout. Le démontage exige maintenant aussi que chaque règle
`glorfindel-iso-` de la VM restée soit une de celles que l'oracle dit gardées (`_kept`, le journal du
test), comme le déblocage d'U7D — la condition s'ajoute aux autres, rien n'est accepté de ce qui était
refusé. La séquence figée gagne le cas de l'ancienne api isolée de nouveau par règles (la quarantaine
coupée) avant que la règle soit retournée : sa paire, bornée à son adresse sur le NSG partagé, à côté de
l'enregistrement ancien gardé (I4E) — six cas, rouges sur `main` 72bb58f. Mutant **M2323** (la levée
garde ses règles de placement tant que le refus de son enregistrement ancien est retenu) : attrapé par
le contrôle nouveau, pas sans lui (mesuré : les six cas verts). (2) **Une limite de `_kept`, écrite** :
il filtre sur l'empreinte de la carte dans le nom ; une règle aux noms fixes d'une ancienne version (sans
empreinte) gardée par une levée en cours de séquence n'est pas vue — gardée sans être dite, rien ne
tombe là. Le deuxième contrôle de D79 la voit au démontage seulement ; le reste va à une issue.
Mesures de la relecture : invariants à 500 sur 1, 7, 42, 101, 322, 555, 8675 et 31337, verts ; avec la
règle de L1Q posée le temps de la mesure, 1, 7, 42, 322, 8675 et 31337 vertes, la graine 1 passant
quatre fois par le chemin nouveau sans refus ; M2320–M2323 attrapés à chaque tour (60 séquences, deux
tours).

**Mesures de D79.** `pytest` complet : 4 709 réussis, 7 sautés, 5 `xfail` (un de moins) ; `ruff`
propre ; `scripts/mutant_anchors.py` : 1 709 mutants, sans faute. Invariants à 500 séquences sur les
graines 1, 7, 25, 42, 43, 71, 101, 322, 555, 777, 1006, 1618, 2718, 8675, 9001 et 31337, puis à 2 000
sur 1, 42 et 322 : tout vert. Sans la règle de L1Q, les tirages sont ceux de `main` : le chemin nouveau
n'y est pas pris. **Avec la règle de L1Q** (`blocked_again_after_an_acknowledged_drift`, de
`lot/l1q-regle`, posée le temps de la mesure, puis retirée) : la graine 1 à 500, celle qui avait trouvé
#379, passe, le démontage gardant puis remettant quatre fois (« the teardown's release: kept an older
version's deny a turned rule waits behind ») sans qu'un contrôle refuse ; 7, 42, 43, 101, 322, 777, 8675
et 31337 vertes ; 555 tombe sur #380 (« I3 (said): release_isolation said released, rules of
…/rg-app2/…/web kept ») et 71 sur #366 (« I3: the reassertion said 192.31.196.7 no longer blocked …
our perimeter block still cuts it off ») — hors de la famille, déjà figés et routés. Harnais
avant/après (60 séquences, deux tours, `--jobs 4`, `--hypothesis-seed=4242`) sur les 55 mutants de la
levée, d'`older.py` et des règles retournées : 51/55 sur `main` 72bb58f, 51/55 après, mutant par mutant
à l'identique (M22, M26 et M1963 par leurs séquences figées seules, M1552 survit, des deux côtés), plus
les trois nouveaux (54/58). Aucun perdu.

**I3P (31/10, #366) : une carte de blocage ne dit jamais « plus bloquée » où notre périmètre coupe
encore l'IP.** Deux cas figés en `xfail` strict (I3 : ce qui est dit est vrai) : la graine 1999 à
2 000 de la relecture d'I4E (« I3: the reassertion said 192.31.196.7 no longer blocked on
…/rg-edge/…/api (['api-nic']); our perimeter block still cuts it off »), et la séquence du harnais
d'I4D où la carte ne nomme aucune carte réseau (`len(cut) < len(nics)`). Rien d'ouvert ; ce qui est dit
est faux. **Deux causes, établies sur l'état tracé à la passe fautive** — ni l'une ni l'autre n'est dans
le titre de l'issue. (1) **Une allow qu'un refus du client coupe déjà, lue comme contournant le
périmètre** (graine 1999) : api (une carte sur le sous-réseau `edge`, sans NSG propre) bloquée pour
elle-même et sur son sous-réseau, sur le même NSG ; son refus entrant retourné en allow (priorité 200),
avant la paire de périmètre (210) ; mais le `deny-lateral-in` du client, sa source élargie à `*`, à 130 :
il coupe tout le trafic entrant de l'attaquant avant que l'allow soit atteinte, et le `-out` du
périmètre coupe le sortant. `_perimeter_holds` comptait l'allow comme passant le périmètre (le modèle
de préséance ne regardait que les allow avant notre refus) : la carte dite ouverte, « n'est plus
bloquée sur api-nic ». (2) **Un contournement qui perdait où chaque carte en est** (la carte qui ne
nomme rien) : db-nic-0 a son `-out` détourné (manquant, le périmètre de web tient là), db-nic-1 sa paire
passée par l'`allow-ssh` de son NSG (le périmètre tient là aussi, sur le NSG du sous-réseau).
`verify_block_ip` rendait le contournement avec ce qui manque (`held_missing`, I4C) mais sans
`held_by_perimeter`, et ne demandait jamais au périmètre où en était la carte contournée ; la carte de
dérive, aucune carte ouverte ni tenue nommée, disait « l'IP n'est plus bloquée » de toute la VM.

**Correctif.** (1) `nsg._dropped_first` : une allow (une trouvaille de `_shadowing_rules`) ne laisse
rien passer quand un refus du client, avant elle, coupe tout le trafic de l'attaquant dans son sens —
tous ports et protocoles, l'attaquant d'un côté, chaque adresse de la carte de l'autre (lu plus
strictement après la relecture, ci-dessous) ; un refus à nous (`glorfindel-*`) ne compte pas (le périmètre est jugé avec les seules règles du
client, comme l'oracle), un ASG non plus (non résolu ici). `_perimeter_holds` les écarte avant de
juger. (2) `verify_block_ip` : `_stand` dit où en est une carte dont le blocage propre ne tient plus —
tenue par un périmètre, inconnue, ouverte —, appelé pour une carte dont les règles manquent (comme
avant) et pour une carte contournée ; le contournement rend `held_by_perimeter`, `perimeter_unread` et
`open_nics`. Des cartes illisibles (429) : `nics_unread`. (3) `_block_drift` (sorti dans
`glorfindel/reassert_said.py`, `reassert.py` passe de 494 à 462 lignes) : une carte ouverte, « n'est
plus bloquée sur … » ; aucune ouverte mais une inconnue, « on ne sait pas » ; ni l'une ni l'autre mais
une tenue, « l'IP reste bloquée sur … par la règle de périmètre …, ses propres règles contournées
(carte à part) » ; les cartes illisibles, « on ne sait pas si l'IP est encore bloquée : cartes
illisibles » — plus jamais « plus bloquée » sans carte nommée là où le périmètre peut couper. L'oracle
est inchangé, aucune règle de la machine retirée ni restreinte (A0).

**Figés.** Les deux séquences, leur `xfail` levé, les tirages de leur dernière règle
(`turned_then_address_reused` : `address_reused` et la passe qui suivent la carte) complétés ; dans
`test_glorfindel.py`, la carte contournée derrière le périmètre (et sans périmètre : dite ouverte), les
cartes illisibles, `_dropped_first` règle par règle, `_perimeter_holds` avec et sans le refus du
client — rouges sur `main` 72bb58f. Le test de L1C `test_a_bypass_on_one_nic_is_said_beside_rules_gone_on_another`
attend maintenant la carte contournée dite ouverte (`open_nics` : nic-a et nic-b) : il dit plus, rien de
ce qu'il vérifiait n'est retiré. **Mutants M2180–M2188** : l'allow coupée lue passante (M2180), un refus
après l'allow compté (M2181), un refus à nous compté (M2182), un refus d'ASG compté (M2183), le
contournement sans où en est chaque carte (M2184), la carte contournée jamais demandée au périmètre
(M2185), les cartes illisibles tues (M2186), « reste bloquée » remplacé par le « plus bloquée » nu
(M2187), les cartes illisibles dites « plus bloquées » (M2188). M1625 suit `_block_drift` dans
`reassert_said.py`, M1965 sa ligne réécrite.

**Limites, dites.** Le modèle de préséance des contournements (`_shadowing_rules`, partout ailleurs :
cartes `bypassed`, vérifications d'isolation) ne regarde toujours que les allow avant notre refus, pas
un refus du client avant l'allow : une carte de contournement peut dire « contourné » d'une allow
qu'un refus coupe déjà (prudent, jamais un faux « tient ») — hors du lot, remonté. Un placement ancien
sans `nic_id` (les cartes lues) reste dit comme avant.

**Mesures d'I3P** (sur `main` 72bb58f, inchangé à la fin). `pytest` complet : 4 711 réussis, 7 sautés,
4 `xfail` (les deux de #366 levés) ; `ruff` propre ; `scripts/mutant_anchors.py` : 1 715 mutants, sans faute.
Invariants à 500 séquences sur les graines 1999, 71, 1, 42 et 101, puis à 2 000 sur 1999, 71 et 42 : tout vert.
Harnais avant/après (60 séquences, deux tours, `--jobs 4`, graine 4242) sur les 74 mutants des modules touchés
(`nsg.py`, `perimeter.py`, `verify_block.py`, `reassert.py`, `reassert_said.py`) : 69/74 sur 72bb58f, 69/74 après,
mutant par mutant à l'identique (M13, M21, M37, M38 par leurs seules séquences figées, M1645 survit, des deux
côtés) ; plus M2180–M2188, 9/9 à chaque tour (78/83). Aucun perdu. La machine seule (500 séquences, deux tours,
graine 4242, sans séquence figée ni test unitaire) n'en attrape aucun par ses tirages : M2180, M2184 et M2187
seulement par les exemples figés de `test_invariants.py`, les six autres survivent — les deux cas sont rares
(trouvés à 2 000 et par le harnais) ; ils tiennent par leurs séquences figées et leurs tests unitaires.

**Après la relecture d'I3P.** Trois constats dans le sens dangereux — « tient » ou « bloquée » dits à tort —,
corrigés. (1) **Une carte non jugée perdue à côté d'un contournement** (régression d'I3P, sonde P4) : le
contournement rendait désormais `open_nics` et `perimeter_unread`, et le blocage de périmètre (`blocks.py`) ne
gardait dans ses « non couvertes » que les cartes de ces listes ; une carte dont les règles ou leur préséance
n'ont pas pu être lues (429) n'était dans aucune — `blocked` au lieu de `blocked_partial` (sur `main` :
`blocked_partial`). `verify_block_ip` rend maintenant ces cartes (`nics_unknown`) et celles dont le blocage
tient (`blocked_nics`) ; le blocage de périmètre ne retire une carte que sur une preuve qu'elle tient
(`blocked_nics` ou `held_by_perimeter`). La carte de dérive la nomme (« on ne sait pas si l'IP est encore
bloquée sur nic-b », sonde P5 : elle la taisait) et `_situation` la compte. (2) **Les ports source** (sondes
P1, P8) : un refus du client de tout port de destination mais des ports source 1024-65535 comptait comme coupant
tout ; l'attaquant choisit son port source. Exigés : `source_port_range` à `*`, `any` ou `0-65535`, chaque
entrée de `source_port_ranges` de même. Le faux Azure ne modélise pas les ports source : tests unitaires
seulement. (3) **Les étiquettes côté attaquant** (sonde P2) : `VirtualNetwork` est approché par « privée »
(`_prefix_covers`), et 203.0.113.7 ou 198.18.0.5 sont privées pour Python, hors du VNet pour Azure. Côté
attaquant, ne comptent que `*`, `any` ou un préfixe explicite qui contient son adresse (`_names_the_address`) ;
jamais une étiquette, ni l'absence de préfixe. Côté carte, inchangé. Figés :
`test_a_perimeter_block_keeps_an_unread_nic_off_its_subnet_uncovered` (illisible ou lue ; rouge avec le filtre
d'avant), `test_a_nic_whose_rules_cant_be_read_is_named_unknown_beside_a_bypass`,
`test_a_deny_drops_first_only_on_every_source_port_and_a_named_address`,
`test_the_perimeter_holds_not_behind_a_deny_of_some_source_ports`. Mutants **M2189–M2195** (la carte illisible
non rendue ; l'ancien filtre du périmètre ; les ports source ignorés ; l'attaquant nommé par une étiquette ; la
carte illisible nommée après « reste bloquée » ; `_situation` sans elle ; la carte qui tient non rendue ; M2196,
seconde relecture : un refus d'une seule des adresses de la carte compté pour toutes) ; M2186 réancré. **Mesures** (main 72bb58f, inchangé) : `pytest` complet 4 716 réussis, 7 sautés, 4 `xfail` ; `ruff`
propre ; `mutant_anchors.py` 1 722 mutants sans faute ; invariants à 500 sur 1999, 71 et 42 verts. Harnais
(60 séquences, deux tours, `--jobs 4`, graine 4242) sur les 114 mutants des modules touchés, `blocks.py`
compris : 109/114 — les 74 d'avant à l'identique (69/74, les mêmes cinq), les 23 de `blocks.py` tous attrapés,
M2180–M2195 16/16. Aucun perdu.

**L1R (31/10, #378, #381) : un contournement dit à côté d'une paire modifiée, quoi qu'il en reste.** Les deux
séquences de la machine à 2 000 figées en `xfail` strict : la graine 1006 (U7D, une isolation d'api) et la graine 322
(L1Q, un blocage de web2). Les titres des deux issues mettaient en cause le rôle retiré ; **la cause, établie** (la
vérification tracée à chaque passe des deux séquences rejouées, les règles du NSG relevées) **n'est pas le rôle** —
les écritures refusées n'empêchaient que de reposer le deny —, et c'est bien la famille de L1C, par une porte que L1C
avait laissée. **Graine 1006** : api isolée par règles sur son propre NSG (la première règle), puis le `-out` retourné
en allow (`tamper_with_our_rule`, « access »), le deny entrant déplacé à 4000 (« priority ») et réduit au port 22
(« port ») ; le deny-lateral-in du client, à 130, élargi en allow de tout. Aucune des deux règles de la paire ne coupe
plus la carte : `_half_shadowed` ne lisait qu'une paire dont un sens coupait encore (`len(prio) == 1`), il ne lisait
rien — la carte « non couverte » seule, l'allow avant notre deny à 4000 jamais lue. `_half_shadowed` de L1C ne
couvrait donc pas ce cas : il le supposait intact d'un côté. **Graine 322** : web2 bloquée sur le NSG du sous-réseau,
son deny entrant réduit au port 22 (`altered` : il ne refuse plus tous les ports), une allow du client ajoutée à 100,
avant notre deny à 200, puis élargie en allow de tout. `_half_bypassed` ne lisait qu'un deny encore bloquant
l'attaquant — le `-out`, qu'aucune allow entrante ne passe — et jamais le deny entrant resté à sa place : la règle
modifiée seule, aucune carte de contournement. **Cause commune** : ce qui reste d'une paire ne se lisait que par un
deny intact ; un deny de Glorfindel resté à sa place mais modifié (un port, un protocole, une adresse, une priorité)
n'était pas lu, et l'allow avant lui, qui laisse passer la menace, pas dite (L1).

**Correctif** (`providers/azure/nsg.py`, `_deny_slot` ; `verify.py`, `_half_shadowed` ; `verify_block.py`,
`_half_bypassed`). Chaque deny de la paire encore là, quoi qu'il couvre maintenant, est lu pour une allow avant lui
(sa priorité et son sens) ; pour un blocage, seule une allow qui laisse passer la menace compte, comme avant. Une règle
retournée en allow n'est plus un deny de Glorfindel : rien ne passe « avant » elle — la carte de dérive la dit, et
l'oracle du contournement (`_bypass_comes_back`) ne tire lui aussi que nos deny entrants. La réaffirmation n'a pas
changé : elle écrivait déjà les deux cartes dès que la vérification rendait `shadowed_by` à côté de ce qui manque
(L1C). **Trouvé en route, même famille** : un blocage de périmètre seul (une paire sur le NSG du sous-réseau, aucun
placement : `block_perimeter`) a son propre chemin dans `verify_block_ip`, qui lisait la paire « manquante » seule —
le défaut de L1C, que L1C n'avait corrigé que pour le chemin des placements. Il lit maintenant ce qui reste de la
paire (`_half_bypassed`, la portée « toute VM derrière le NSG ») et le rend à côté de ce qui manque ; la réaffirmation
écrit les deux cartes. La machine n'y arrive pas par `_bypass_comes_back` (son blocage de la VM écrit des placements) :
construit à la main. **La machine** : aucune règle retirée ni restreinte, aucun oracle touché ; elle atteignait déjà l'état. Figés :
les deux séquences, leur `xfail` levé, complétées jusqu'au bout de la règle (le disque plein à la 1re, 3e ou 6e
écriture, `human_only` ou `non_disruptive` : douze cas) ; `test_glorfindel.py` :
`test_an_isolation_altered_both_ways_and_bypassed_says_both` (un port, un protocole, une adresse ; une allow après le
deny ne contourne rien), `test_an_isolation_altered_both_ways_says_an_allow_before_either_deny` (les deux deny réduits,
une allow sortante avant le `-out` ; une paire retournée en entier : rien), `test_a_block_altered_inbound_and_bypassed_says_both`
(un port, un protocole, une adresse ; la réaffirmation écrit les deux cartes ; une allow qui laisse la menace dehors,
ou après le deny : rien), `test_a_perimeter_block_altered_and_bypassed_says_both` (le deny entrant réduit, ou le
`-out` parti ; les deux cartes). Les douze cas et les neuf tests unitaires, rouges sur `origin/main` 72bb58f.

**Mutants M2300–M2302** (le blocage : seul un deny encore bloquant lu ; l'isolation : seul un deny qui coupe encore la
carte lu ; le périmètre seul : ce qui reste jamais lu) : 3/3 par leurs tests à chaque tour (60 séquences, deux tours, graine 4242). Par la machine seule (500 séquences, graines 1006 et 322) : M2300 et M2301 0/2, attrapés par leurs séquences figées seules — l'état (une paire modifiée, une règle du client avant elle élargie, aucune écriture qui la repose) ne vient qu'à 2 000, comme M2230 et M2234 ; M2302 survit à la machine (son blocage de périmètre seul n'est jamais celui que `_bypass_comes_back` contourne), attrapé par son test.

**Mesures de L1R.** `pytest` complet : 4 726 réussis, 7 sautés, 4 `xfail` (deux de moins ; restent #366 deux fois, #379 et #380, hors du lot) ; `ruff` propre ; `scripts/mutant_anchors.py` : 1 709 mutants, sans faute. Invariants, à 500 séquences sur les graines 1, 7, 42, 101, 322, 555, 777, 1006, 8675 et 31337 (le premier correctif), puis 1, 42, 322, 555, 1006 et 31337 sur l'arbre final ; à 2 000 sur 1006, 322, 42 et 8675 : tout vert. Harnais avant/après (60 séquences, deux tours, `--jobs 4`, graine 4242) sur les 49 mutants de la vérification d'une isolation (`verify.py`), d'un blocage (`verify_block.py`) et de la lecture des règles (`nsg.py`) : 45/49 attrapés à chaque tour sur `origin/main` 72bb58f, 45/49 après, mutant par mutant à l'identique (M21, M31, M34, M38 par leurs seules séquences figées, des deux côtés), plus les trois nouveaux (48/52). Aucun perdu. `origin/main` n'a pas bougé depuis 72bb58f : rien à fusionner. Aucune règle de la machine retirée ni restreinte, aucun oracle touché ; `reassert.py` inchangé (494 lignes), `nsg.py` 375, `verify.py` 324, `verify_block.py` 302.

**La relecture de L1R (31/10) : un nom partagé n'est pas une preuve (L24).** `_half_shadowed` lisait « quoi qu'il
couvre » chaque deny des paires de `_isolation_pairs`, y compris les noms que des homonymes partagent — d'avant
l'empreinte de la carte (`glorfindel-iso-<vm>-<carte>`) et suffixés par la VM (`glorfindel-isolation-deny-all-<vm>`).
Avant L1R, `_deny_isolates` écartait le deny d'un homonyme visant ses propres adresses ; `_deny_slot` ne regarde plus
le contenu. La sonde du relecteur : la paire de la VM partie du NSG partagé du sous-réseau, la vieille paire d'un
homonyme (une VM du même nom dans un autre groupe) à 150 vers 10.0.0.9, une `allow-ssh` du client à 120 — une carte
`bypassed` fausse, de sévérité haute (I3) ; verte sur `main`. **Correctif** : « quoi qu'il couvre » ne vaut que pour un
nom à l'empreinte de la carte (le sien et son second, `-b-` : seul Glorfindel les écrit) ; un autre nom n'est lu que
s'il est un deny qui s'applique à la carte (`_deny_applies`, comme `_nic_owns`). Figé :
`test_a_homonyms_deny_under_a_shared_name_is_never_read_bypassed` (les deux formes de nom ; l'homonyme, ou le nom
suffixé posé pour une autre carte de la même VM ; notre paire sous ce nom, réduite à un port, toujours lue). Mutant
**M2303** (la garde retirée) ; M2301 réancré sur la nouvelle ligne. Mesures : `pytest` complet 4 730 réussis, 7 sautés, 4 `xfail` ; `ruff` propre ; `mutant_anchors.py` 1 710 mutants, sans faute ; invariants à 500 sur les graines 1006 et 322, verts ; M2300–M2303 : 4/4 par leurs tests à chaque tour (60 séquences, deux tours, graine 4242).

**INV7 (23/11, #1099) : l'opérateur du démontage remet le NSG supprimé d'une carte nue que rien ne
trace.** La porte de la 0.6.5 (graine 132150572, 2 000 séquences) a fait tomber I7 : « Db--01 could
not be released : db-nic-0 : NSG d'origine non suivi … Le NSG de quarantaine rg-sec/…-westeurope, hors
du groupe rg-app1, nomme nsg-db-nic-0 comme son NSG d'origine ». Rouge aussi sur v0.6.4 (le même blob,
et la séquence figée) : le code de l'isolation n'a pas bougé depuis, la séquence est ancienne, et c'est
la graine neuve qui l'a tirée (SEED1). Le monde : la quarantaine dans rg-sec, le groupe que la
configuration nommait alors ; Db--01 isolée, son état et nos tags perdus, réisolée, db-nic-0 laissée nue
par quelqu'un ; le client supprime nsg-db-nic-0, qui ne gouverne plus rien ; la configuration ne nomme
plus de groupe (`quarantine_rg` retiré : celui de la VM, rg-app1). **Le code tient sa décision** : rien
ne prouve plus que ce NSG est le nôtre, et l'original qu'il nomme n'est jamais suivi hors du groupe
configuré. C'est le refus de SEC-H, le cas symétrique de SEC-Hb (une quarantaine faite avant qu'un
groupe soit nommé). La sortie qu'il dit existe : remettre le NSG sur la carte à la main. **L'oracle se
trompait.** Le premier geste de l'opérateur, qui remet le NSG d'une carte nue que rien ne trace
(`_untraceable`, lu dans le journal du test), sautait une carte dont le NSG avait été supprimé. Il la
laissait à `_operator_supplies_originals`, qui écrit l'original sur chacun de nos NSG de quarantaine,
celui de rg-sec compris, alors que la levée ne le suit pas là (le tag qui y nomme nsg-db-nic-0 est
donc celui de l'opérateur du test : Glorfindel ne disait rien de db-nic-0 avant). La carte restait nue, le refus était dit,
et l'opérateur, son seul tour passé, ne le lisait plus. **Correctif** (`test_invariants.py`,
`_recover_everything`, `_customer_nsg_back`) : une telle carte reçoit d'abord son NSG, remis tel que
conçu, puis posé sur elle. Glorfindel ne peut pas savoir qu'elle a été en quarantaine : la levée n'y a
aucune part. Ce que la levée dit des autres cartes est jugé comme avant. Figé :
`test_a_bare_nic_whose_nsg_was_deleted_gets_it_back_though_our_quarantine_group_changed` (quatre pas,
au lieu des 136 tirages). Ce que la levée doit encore dans ce monde est mesuré : db-nic-1, restée
dans notre quarantaine de rg-sec, revient par notre tag sur le NSG qu'elle porte, où que pointe la
configuration. Deux mutants le mesurent : **M7157** (l'original lu sur le NSG du groupe configuré, pas
sur celui que la carte porte) et **M7158** (le refus de SEC-H étendu au NSG que la carte porte), tous
deux attrapés par la séquence figée seule : la machine ne les tire ni à 60 ni à 300 séquences (cinq
graines, relecture du 23/11). Les mutants voisins de la carte nue (M24, M39, M41, M860–M865, M1340, M1342, M6491,
M6495) restent attrapés après le correctif.

**INV7b (23/11, suite de #1099)** : la remise d'une carte nue tracée par notre tag (`release.py`, le
balayage sans état) a trois mutants, **M7196** (l'original jamais remis, le tag oublié quand même),
**M7197** (l'original supprimé avalé, la carte dite levée et laissée nue) et **M7198** (le tag oublié
avant que l'original soit remis) : tous trois attrapés par les séquences figées, que la machine ne tient
pas (M7196 un tour sur trois à 60, aucun sur deux à 300 ; M7197 et M7198 aucun), comme l'avait vu la
relecture d'INV7 (`scripts/mutants/INV7b.py`).

**INV8 (23/11, #1105) : un état qui dit « aucun NSG » d'une carte entrée nue ne la relie à rien.** La
porte de la 0.6.5 refaite (graine 152578281, 2 000 séquences) a fait tomber I8 : « release_isolation left
an isolation of …/rg-edge/…/api on Azure without state ». Rouge aussi sur v0.6.4 (le même blob, et les
séquences figées) : le code de l'isolation n'a pas bougé depuis, la séquence est ancienne, la graine neuve
l'a tirée (SEED1). Le disque plein du journal (`[Errno 28]`) vient d'une passe de la réaffirmation de la
même séquence : les séquences réduites n'en ont pas et tombent de même. Le monde : une ancienne version a
isolé `api` sur son propre NSG (noms fixes, état perdu) ; `api` en quarantaine, les tags de la quarantaine
perdus, la carte laissée nue par quelqu'un, puis l'état de la VM perdu : plus rien ne relie la carte à
nsg-api-nic. Réisolée nue, Glorfindel écrit « aucun NSG », tout ce qu'il peut savoir. Un reset partiel
(une de nos règles de blocage retournée en allow par quelqu'un) remet la carte à cet « aucun » et garde
l'état, qui la tient donc nue en quarantaine. Réisolée, levée : `released`, la carte nue comme notée. **Le
code a raison** : l'ancienne isolation reste sur un NSG qui ne gouverne plus rien de la VM, et rien ne dit
à Glorfindel qu'il est le sien. **Un reste ouvert, ancien** (accepté depuis I8F, le 27/10 ; le lot ne l'a
pas introduit) : nsg-api-nic garde `glorfindel-isolation-deny-all` et `-out`, une ancienne isolation sous
noms fixes sur un NSG qui ne gouverne plus rien. Ni `find_orphan_rules()` ni `sweep_vm_rules(dry_run=True)`
ne la voient, et rien ne le disait à l'opérateur : s'il remettait ce NSG sur sa carte, la VM était coupée sans
que Glorfindel en parle. Dans la machine, c'est l'opérateur du test qui remet le NSG au démontage (I7) ; en
vrai, rien ne le disait encore. **Décision de Jonathan (23/11)** : le dire, sans rien retirer — le balayage
des orphelines devait signaler une paire de règles d'isolation à noms fixes sur un NSG rattaché à rien
(« possible ancienne isolation de Glorfindel », avec la commande pour la retirer), et ne jamais rien retirer
seul : le nom ne prouve pas à qui sont ces règles (SEC-H). Un petit lot à part, après la 0.6.5 : ORPH2
(#1113), le paragraphe suivant. **L'oracle se
trompait.** L'exemption d'I8F (`_untied`) ne vaut que si le test a perdu l'état après la dernière fois
qu'il a vu un état tenir la carte nue en quarantaine (`quarantine_held`) : « cet état savait qu'on avait
retiré notre NSG ». Ici, l'état qui la tenait nue avait été écrit après la perte, pour une carte entrée
nue, et ne disait qu'« aucun NSG ». C'est le cas qu'I8F exempte (« une carte isolée nue après la perte,
que rien ne dit nôtre, garde l'exemption »), passé par un état qui la tenait nue une seconde fois : par
Glorfindel lui-même (un reset ou une levée coupés après avoir remis l'« aucun ») ou par quelqu'un.
**Correctif** (`test_invariants.py`, `_went_in_bare`) : un placement qui dit « aucun NSG »
(`original_nsg_id: None`) d'une carte que le journal du test a vue entrer nue dans la quarantaine
(`before_quarantine`) ne compte plus dans `quarantine_held`. Un état qui ne connaît pas l'original, ou un
« aucun » que le journal dément (la carte entrée depuis son NSG), compte comme avant. Sur l'arbre non
muté, deux des séquences figées existantes passent par la nouvelle exemption, vertes avant comme après. Figés :
`test_a_nic_isolated_bare_after_the_loss_held_bare_again_doesnt_carry_its_rules` (sept ou huit pas au lieu de
vingt-cinq : un reset coupé, une levée coupée, quelqu'un ; le monde vérifié avant la levée ; les trois rouges
sur `origin/main` 024fbe4b et sur v0.6.4) et le pendant, `test_a_none_recorded_over_an_unknown_is_still_judged`.
**Ce qui n'est pas affaibli, mesuré.** Les 249 mutants du chemin de l'isolation (`release.py`,
`reset_bare.py`, `quarantine.py`, `sweep.py`, `verify.py`, `state.py`, `network.py`, `away.py`,
`quarantine_origin.py`, `isolation.py`, `policy.py`) passés aux seules séquences figées, avec l'ancien
oracle et le nouveau : 139 attrapés et 110 survivants des deux côtés, mutant par mutant à l'identique.
Mutants **M7172** (une carte encore dans notre quarantaine, état et tags perdus, réisolée : « aucun » écrit
à la place de l'inconnu, Q7) et **M7173** (un placement sans original lu « aucun » par l'état). M7172 est la
borne de l'exemption : attrapé par 17 séquences figées, dont le pendant ; sans la condition du journal (un
« aucun » qui suffirait), 9 seulement, le pendant perdu. M7173 : 14 séquences figées, avec ou sans elle.
Par la machine seule, à 60 séquences, les deux attrapés sur trois graines (1, 7, 42) sur trois, par I2, I3
ou I8 : pas par la seule exemption. La condition sur l'état (« aucun » écrit, pas un inconnu) n'est
mesurée par aucun mutant : retirée, les 21 mutants voisins (M24, M39, M41, M860–M865, M1042, M1048, M1049,
M1340–M1342, M6491, M6495, M7157, M7158, M7172, M7173) restent attrapés ; elle est gardée parce qu'un état
qui sait qu'il ne sait pas doit encore le dire (I8F). **La relecture d'INV8 (23/11)** : l'exemption lit
désormais le `original_nsg_id: None` de l'état, une marque que le code laisse (A0), et elle s'élargit (les
limites, plus bas). Son mutant **C′** (M7174, `quarantine.py:131` : une carte nue réisolée lit « aucun »
l'original que son état connaît) survivait à toutes les séquences figées ; la machine à 60 l'attrape sur une
graine sur trois, le relecteur par deux mondes dirigés. Figé : le monde X du relecteur (isolée, nos tags
perdus, la carte laissée nue par quelqu'un, réisolée, levée), sur `web` et sur `api` avec son ancienne
isolation : `test_a_bare_nic_whose_state_knows_its_original_is_not_isolated_as_none`, le seul à attraper
M7174 parmi les séquences figées. L'état n'y est jamais perdu par le test : la carte n'est pas intraçable,
l'exemption ne joue pas.

**INV4 (04/12, #1594) : la carte que la levée rend nue, son original perdu, le groupe de quarantaine
changé.** La relecture d'ISO4b (graine 47415138, 200 séquences) a fait tomber I7 au démontage : « Db--01
could not be released », `release_partial`, le refus de SEC-H. Rouge aussi sur `origin/main` 26f76f8b.
Le monde : db-nic-0 laissée nue par quelqu'un, son état et nos tags perdus, reprise par Glorfindel dans
notre quarantaine avec « aucun NSG » pour original, tout ce qu'il pouvait savoir ; puis la configuration
nomme un autre groupe de quarantaine (rg-sec), où aucun NSG de quarantaine n'existe. **Le code tient sa
décision** : la levée rend db-nic-0 nue, comme noté (l'« aucun » lu sur le NSG de quarantaine qu'elle
porte, où que pointe la configuration, M7158), et dit db-nic-1, dont l'original est inconnu. **L'oracle se
trompait.** `_operator_supplies_originals` écrivait alors le NSG conçu de db-nic-0 en tag sur chacun de
nos NSG de quarantaine, tous hors du groupe configuré : la levée suivante le refusait (SEC-H, jamais
relâché) et disait la sortie à la main (`az network nic update`), que l'opérateur, son seul tour passé,
ne prenait pas. **Correctif** (`test_invariants.py`, `_read_by_the_release`) : une carte nue que rien ne
trace (`_untraceable`), quand aucun NSG de quarantaine du groupe que la levée lit n'existe, reçoit son NSG
à la main, comme avant les levées (INV7) ; ailleurs, le tag est écrit comme avant. Le changement ne touche
que des issues qui échouaient toujours : aucune couverture perdue. Figés, en quatre pas :
`test_inv4_a_nic_the_release_gives_back_bare_whose_original_is_lost_gets_its_nsg_from_the_operator` (rouge
avec l'ancien oracle) et `test_inv4_the_release_follows_the_none_on_the_quarantine_a_nic_carries_outside_the_configured_group`
(la levée seule : db-nic-0 rendue nue, db-nic-1 dite). Mutant **M9667** (le refus de SEC-H étendu à
l'« aucun » d'un NSG de quarantaine hors du groupe configuré), attrapé par les deux (`scripts/mutants/INV4.py`).

**INV5 (05/12, #1667) : trois contre-exemples des nuits du 04/12 et du 05/12.** Chacun rejoué, daté,
jugé, figé dans `tests/unit/test_invariant_regressions.py` (section INV5), un mutant par correction
(`scripts/mutants/INV5.py`).

*L1, le produit.* Nuit du 04/12 (run 47327273291, sur d4c2ad7e, shard 4/14), 20 pas réduits à 8 :
« L1: … still says nothing ». web de rg-app1 dans notre quarantaine, la configuration illisible : on ne
sait pas si la quarantaine coupe l'attaquant. Son blocage est sur nsg-subnet (un placement qui gouverne
la carte, sa préséance inconnue) et sur nsg-web-nic (hors de la carte : le NSG que la levée remettra).
La règle `-out` de nsg-web-nic rétrécie aux ports source 0-1023 restait tue : la vérification ne lisait
les règles hors de la carte, derrière une quarantaine inconnue, que si aucun placement ne la gouvernait
(la lecture de L1Nd, 16/11, posée sous la condition `not ps` héritée de L26, adf4e152, 12/10 : L1Nd
n'avait pensé que ce cas). Le contrat de L1Nd (« lues quand même », [`reaffirmation.md`](reaffirmation.md))
ne la posait pas. **Correctif** (`providers/azure/verify_block.py`) : ces règles se lisent toujours.
Parties ou altérées, elles vont dans `missing_rules` si le chemin de l'attaquant reste inconnu (la carte
dans `nics_unknown`, jamais dans `open_nics` : depuis INV5b, aussi quand la paire du placement qui la
gouverne est partie ou contournée), dans `held_missing` si un placement qui gouverne la carte la prouve
bloquée : dites, la passe les repose ou alerte avant que la levée ne remette ce NSG. Le défaut date de
L1Nd ; la séquence a besoin d'`a_deny_narrowed_at_its_source` (ISO5, c98bfa77) : rouge sur c98bfa77 et
sur v0.7.5, premier tag v0.7.5. Figés : la séquence trouvée et la réduite, et deux cas au connecteur
(préséance inconnue ; la carte prouvée bloquée, `allow-lateral-out` retirée). Mutants **M9883** (la
condition `not ps` revenue sur la lecture de L1Nd) et **M9887** (les règles lues parties oubliées quand
la carte est prouvée bloquée). Les ancres de L1Nd
(M5477–M5484) suivent le code ; les huit restent attrapés.

*I5, l'oracle.* Nuit du 05/12 (run 47480165894, sur ef7fdf4a, jeu de contrôle, shard 1/2), 9 pas réduits
à 6 : « I5: the reassertion (no state) cut off … ». api en probation (levée par la CLI, mode
non_disruptive), sa règle des ports retirée de nsg-api-nic par un `terraform apply`, puis une passe. LEV4
(§7.3) remet cette règle une fois hors `human_only`, par conception (L5) ; la branche « sans état » d'I5
lisait cette fermeture comme une coupure. **Correctif** (`test_invariants.py`, la règle `reassert` de la
machine ; le produit, `reassert.py`, n'est pas touché) : pour une VM en probation (`probation_lifts`, le
journal du test), les flux que la règle des ports ferme
(`_probation_port`) sont excusés, eux seuls ; tout autre flux fermé fait encore tomber I5. Rouge depuis
LEV4 (e7020319, 04/12, premier tag v0.7.6), vert sur e7020319~1 et v0.7.5. Figés : la séquence en
non_disruptive (la règle remise) et en human_only (rien remis), et un cas où la passe remet la règle plus
large, le produit menteur dans le test seul, qui doit tomber sur I5. Mutants **M9878** (l'excuse retirée)
et **M9879** (l'excuse étendue à tout flux fermé).

*I7, l'oracle.* Nuit du 04/12 (même run, shard 2/14), 11 pas réduits à 3 : « I7: … could not be
released ». Le refus d'isolement de web sur nsg-tier fait groupe (asg-nobody, `a_deny_made_a_group`
d'ISO5) : plus aucune adresse de son côté. Le code ne lit jamais qui un groupe contient : un tel refus
peut couper toute carte que son NSG gouverne (`turned._cuts_all`). Il le garde donc, en le disant, tant
qu'une de nos règles retournée en autorisation attend derrière lui (la règle de blocage de Db--01 qui vise
10.0.0.5, l'adresse d'une autre VM : « la remettre en refus, ou la retirer »). **Le produit a raison**,
prudent. L'oracle ne lisait que les adresses : rien derrière ce refus, aucun geste pour l'opérateur, et la
levée du démontage tombait sur I7. **Correctif** (`test_invariants.py`, `_cutting_others`,
`_behind_turned`, `_group_only`, `_its_vms_nics`) : un refus `glorfindel-iso-` sans adresse de son côté se
lit comme le code le lit, toute carte que son NSG gouverne, hors celles de sa VM (supprimées comprises) ;
l'opérateur fait alors ce que la carte demande (I7b). Rouge depuis ISO5 (c98bfa77, 03/12, premier tag
v0.7.5 ; `a_deny_made_a_group` n'existe pas avant). Figées : la séquence réduite et la trouvée. Mutant
**M9880** (la lecture du groupe retirée). **La limite** : seul le côté vide est lu comme un groupe ; une
règle `*` reste lue par ses adresses, alors que le produit la traite de même. **La question** (le produit
doit-il lire l'appartenance aux ASG pour ne garder que ce qui coupe vraiment ?) est tranchée B par
Jonathan le 07/12 : pas pour l'instant, garder et dire ; il garde plus, prudent, et la carte dit quoi
faire. Rien à coder ; revu si le cas se présente au banc ou sur le parc.

**INV5b (05/12, #1676) : derrière une quarantaine au verdict inconnu, une paire partie ou contournée ne
dit jamais la carte ouverte.** Trouvé par la relecture d'INV5 (r1, constat 1), un chemin ancien. web de
rg-app1 dans notre quarantaine, la configuration illisible ; son blocage sur nsg-subnet, qui gouverne
web-nic, retiré (ou passé par une autorisation avant lui). La condition `not ps` de L26 ne couvre que la
carte qu'aucun placement ne gouverne : ici la vérification jugeait le placement, puis disait web-nic dans
`open_nics` (« the IP is no longer blocked on web-nic »), alors que la quarantaine la coupe peut-être.
**Jugé en aval** : seuls `reassert_said` (le texte de la carte, et `_situation`/`_worse` : une carte
ouverte ou inconnue de plus est dite de nouveau) et `_sort_off_perimeter` (un périmètre posé : « l'IP les
atteint encore » ou « non vérifiée », le statut partiel dans les deux cas) lisent `open_nics` et
`nics_unknown` ; la repose, l'alerte et la carte de contournement suivent `missing_rules`, `held_missing`
et `shadowed_by`, que rien ne change. **Correctif** (`providers/azure/verify_block.py`, `_stand`) : la
carte derrière une quarantaine inconnue, qu'aucun périmètre ne tient, va dans `nics_unknown`
(« quarantaine illisible »), comme L26/L1Nd le disent sans placement ; les règles parties restent dans
`missing_rules`, le contournement dans `shadowed_by`. La quarantaine lue (et qui laisse passer
l'attaquant), la carte reste dite ouverte. Figé au connecteur
(`test_inv5b_a_pair_gone_or_bypassed_on_a_governing_nsg_behind_an_unknown_quarantine_never_says_the_nic_open` :
partie, contournée, quarantaine lue), rouge sur 782df276. Mutants **M9026** (l'ancien chemin revenu),
**M9033** (les règles parties tenues, plus dites) et **M9027** (le `missing += off_gone` du `for … else`
d'INV5 retiré, le constat 4 de la même relecture) (`scripts/mutants/INV5b.py`). **La limite** : une carte
ajoutée depuis le blocage (`added`) n'est pas lue derrière la quarantaine ; elle suit le chemin d'avant.

**INV6 (05/12, #1672) : la règle de probation, oubliée par deux oracles d'U1.** La réduction d'INV5
(son I5) a fait tomber U1 deux fois. Rouges sur `origin/main` bf6d6297 et sur la tête d'INV5 8c882610 ;
verts sur v0.7.5 et sur e7020319~1, rouges dès e7020319 : la fusion de LEV4 (#1583, la règle des ports
de la probation), première étiquette v0.7.6. Le monde des deux : api levée par la CLI entre en
probation ; sa règle des ports (refus entrant TCP 22, 3389, 5985, 5986 depuis Internet) vise l'adresse de
sa carte, 10.1.0.4, sur nsg-api-nic. Puis batch, une VM neuve, prend 10.1.0.4 sous nsg-api-nic.
**Le code tient sa promesse, les deux fois. Les oracles exigeaient plus.**
- **U1b, api supprimée.** Sa règle de probation est une orpheline (`levee-probation.md`, §7.3) : le
  balayage la retire, seule, en `non_disruptive`. L'oracle (`_cutting_orphans`, `orphans_are_reported`)
  ne connaissait que `glorfindel-iso-` et `glorfindel-block-`. Il lisait ce retrait comme « the orphan
  sweep opened more of …/batch than orphans closed ». **Correctif** (`test_invariants.py`) : les deux
  connaissent `glorfindel-probation-` (`_OUR_DENIES`, redit dans le test, jamais lu dans le code, A0).
  L'oracle devient plus exigeant : une telle règle doit être dite, puis retirée.
- **U1a, api vivante, sa carte passée à 10.1.0.20.** La règle reste où elle est jusqu'à la fin de la
  probation : dite `displaced` une fois, jamais déplacée (LEV4 r2). La machine ne finissait jamais une
  probation. Son démontage voulait batch rendue à sa conception entière, alors que la probation d'api
  tenait encore, par conception, l'ancienne adresse : « U1: …/batch still cut off by a deleted VM's rule
  after the orphan sweep ». **Correctif** (`_probations_end`) : le démontage finit la probation de chaque
  VM vivante, comme son horloge (§6.4), ou, suspendue, comme le geste de l'opérateur
  (`glorfindel probation end`) : l'horloge ne finit jamais une probation suspendue (`due()` l'écarte,
  §6.5). Il exige `ended` ou `none`, et ne croit pas ce mot seul (relecture r1) : aucune règle
  `glorfindel-probation-` nommée pour une carte de la VM ne doit rester sur aucun NSG, lu par le nom redit
  dans le test (A0). Une règle laissée sur une adresse que personne n'a reprise ne coupe rien, aucun flux
  ne la voit ; sa VM vivante, elle n'est pas une orpheline et resterait pour toujours, prête à couper le
  prochain détenteur de l'adresse. Puis il juge chaque VM sur sa conception entière : l'exemption de la
  probation (`probation_lifts`) part avec elle. La probation d'une VM supprimée reste au balayage (§7.3).

Aucune garde ni levée n'est rendue plus permissive. Figés :
- `test_inv6_the_sweep_takes_off_a_deleted_vms_probation_rule_and_says_it` et
  `test_inv6_a_probation_whose_nic_moved_ends_and_frees_the_vm_that_took_its_address`, rouges avec les
  anciens oracles, aux messages des nuits ;
- `test_inv6_a_probation_whose_nic_moved_ends_with_its_rule_off_though_nobody_took_its_address`
  (relecture r1) : la carte d'api déplacée, `displaced`, personne ne reprend 10.1.0.4. Rouge sous M9025
  et sous une fin qui ne retire rien, verte sur le produit ; sans le contrôle par le nom, M9025 y passait.

Mutants (`scripts/mutants/INV6.py`) :
- **M9024** : les préfixes du balayage sans celui de la probation. Pris par `orphans_are_reported` et par
  le démontage.
- **M9025** : la fin de la probation laisse une règle dite `displaced`. Pris par les deux séquences d'U1a.

**Reste ouvert, pour Jonathan.** Des faits du produit, lus dans le code, que ce lot dit sans les changer.
Pour la VM qui prend l'ancienne adresse, la règle ne fait que fermer : un refus entrant TCP 22, 3389, 5985
et 5986 depuis Internet, rien d'ouvert. Mais :
- **La durée.** « Pendant la probation » peut durer sans fin d'horloge. Une probation suspendue (la VM
  réisolée, §6.5) n'est jamais finie par son horloge : `due()` l'écarte (`glorfindel/probation.py`), et
  `probation_end.py` le dit, « only by the human's gesture ». La règle reste sur l'ancienne adresse jusqu'à
  `glorfindel probation end`, ou jusqu'à une nouvelle levée, humaine (§6.5, cas 6), dont la probation
  garde les placements de la précédente. ~~Suspendue, la probation n'est pas non plus relue par la
  réaffirmation~~ : **fait par INV6b** (ci-dessous), la probation suspendue est relue, jamais écrite sur le cloud.
- **La carte.** ~~Son texte est générique : il ne nomme ni l'ancienne adresse ni la VM qui la
  reprend~~ : **fait par INV6b**, la carte nomme l'ancienne adresse et la VM qui la tient, relue à chaque
  passe, redite pour un fait nouveau seulement.
- **L'autre face.** ~~`ports_said` affiche toujours « admin ports closed from the Internet »~~ : **fait
  par INV6b**, la ligne dit « ports not known closed: the rule stayed on the old address … » sur les
  quatre surfaces.

**INV6b (07/12, #1828) : dire vrai sur la règle déplacée.** Décision de Jonathan du 07/12 (Q12, A « Dire
vrai ») : les trois faits d'INV6 corrigés, aucune règle posée ni déplacée de plus (LEV4 r2 tient).
- **La ligne** (`probation.ports_said`) : la règle dite `displaced`, jamais « closed ». « ports not known
  closed: the rule stayed on the old address 10.1.0.4 (nsg-api-nic@…, held by batch) », ou, sans carte
  prouvée partie de son adresse (un allow large ajouté devant, une carte ajoutée), « the rule is no longer
  in its place ». La lisent la carte de levée de la console, `glorfindel list`, le bot et `glorfindel
  probation status`.
- **La suspendue** (`reassert_probation.py`) : une probation `suspended`, ou `active` dont la VM a été
  réisolée (`probation.reisolated`), est relue ; déplacée, sa règle est dite comme celle d'une active
  (« said now, before its next lift ») ; partie, elle reste à la prochaine levée, qui la pose et la relit :
  rien d'écrit sur le cloud, la remise unique gardée pour l'active.
- **La carte** (`glorfindel/probation_displaced.py`) : par les lectures déclarées de l'adaptateur
  seulement (`nic_left_addresses`, `private_ip_owners`, CTR5 : le contrat public ne change pas), chaque
  carte prouvée partie d'une adresse de la règle, cette adresse, et la VM qui la tient. Personne lu seul :
  « No VM is read holding … alone now (nobody, or VMs of several networks) » ; la liste illisible : « not
  known (pourquoi) », jamais « personne ». La carte vient en général avant que batch prenne l'adresse :
  relue à chaque passe, une nouvelle carte (qui remplace la première) pour un fait pas encore dit
  (`displaced_said`), avec le geste `glorfindel probation end <groupe>/<vm>`.

Figés sur le faux Azure (`tests/unit/test_probation_displaced.py`, chaque test compte les écritures) et
sur la séquence d'INV6 (`test_inv6b_the_card_of_a_probation_whose_nic_moved_names_the_old_address_and_the_vm_that_takes_it` :
api déplacée, une carte « No VM is read holding 10.1.0.4 », puis batch créée, une carte « 10.1.0.4 is now
held by batch », aucune écriture des passes). Mutants (`scripts/mutants/INV6b.py`) : **M2540** (la ligne
lit le seul `placed`), **M2541** (la réaffirmation lit les seules actives), **M2542** (la VM qui tient
l'adresse jamais nommée), **M2543** (la règle d'une suspendue remise). **La limite** : « not known closed »
vaut aussi pour un déplacement par un allow devant la règle, où les ports peuvent rester fermés par
ailleurs ; la ligne ne le distingue pas.

**ISO25 (05/12, #1730) : un refus gardé devant notre règle de probation retournée, l'oracle d'I7.** La
passe profonde de la nuit du 05/12 (run 47517442484, sur ce62ecd6) a fait tomber I7 au démontage, rejoué
par la CI de toutes les PR : « I7: the teardown's unblock of …/rg-edge/…/api said unblock_partial, rules
kept that no other VM's flows hang on: ['nsg-edge/glorfindel-block-192-31-196-7-api-api-nic-…'] ».
Verte sur v0.7.5, rouge dès LEV4 (e7020319). 416 lignes réduites à la main à quatre pas. Le monde : api,
nue derrière nsg-edge (le NSG de son sous-réseau), isolée dans notre quarantaine puis levée par la CLI ;
sa probation pose sa règle des ports sur nsg-edge, à l'adresse d'api-nic, 10.1.0.4. Quelqu'un la
retourne en autorisation (priorité 100, depuis Internet). Puis api est bloquée (sa paire sur nsg-edge, à
10.1.0.4, priorité 200), sa règle sortante retournée aussi ; api-nic passe à 10.1.0.5 et une VM neuve,
rg-app2/api, prend 10.1.0.4 sur le même sous-réseau. Le déblocage garde les deux règles et rend
`unblock_partial` : l'entrante, devant la règle de probation retournée (I5Q : « gardée : notre règle
glorfindel-probation-… (nsg-edge), retournée en autorisation par quelqu'un, vise 10.1.0.4 … — la retirer
à la main si elle n'est plus voulue ») ; la sortante retournée, qui vise l'adresse de rg-app2/api (I4B) ;
chacune dite « gardée ».
**Le code a raison.** Depuis LEV4, `_TURNED_NAMES` (`providers/azure/turned.py`) compte le préfixe de
la probation parmi nos règles qu'un refus retient (I5Q, « said, never fixed ») ; le refus est gardé, la
règle nommée, et le geste dit n'est jamais « la remettre en refus » (cela fermerait les ports
d'administration de rg-app2/api). L'oracle (`_behind_turned`, `_older_held`) ne connaissait que
`glorfindel-iso-` et `glorfindel-block-` : il ne trouvait aucune raison au refus. **Correctif**
(`test_invariants.py`, `_OUR_TURNED`, redit dans le test, jamais lu dans le code, A0) : les deux
connaissent la probation ; l'opérateur du démontage la remet comme elle était (le geste générique de
l'oracle, `_operator_puts_turned_back` ; la carte, elle, dit de la retirer à la main), et le déblocage du
démontage passe. `_turned_aimed_elsewhere` n'est pas étendu : le retrait de la règle de
probation par sa fin n'interroge pas `_held_by_turned`. Le produit n'est pas touché. Figée :
`test_a_deny_in_front_of_a_turned_probation_rule_is_kept_said_then_lifted`, rouge sur `origin/main`
be7de01e au message de la nuit ; l'exemple de la nuit passe (DidNotReproduce). Mutants
(`scripts/mutants/ISO25.py`) : **M426** (le préfixe de la probation retiré des règles retournées du code :
le refus retiré, tu), **M427** (« la remettre en refus » pour une règle de probation), **M428** (la règle
retournée plus nommée sur la carte). **La limite**, celle d'I5Q : la garde ne lit pas les priorités. Ici
la règle retournée, à 100, passe déjà avant le refus, à 200 : garder le refus est prudent, pas
nécessaire aux flux ; il ne retient que l'adresse de l'attaquant.

**INV9 (06/12, #1776, #1777) : I3 et I7, les deux contre-exemples de la nuit du 06/12.** La passe
profonde (run 47646659207, sur 3a2ef674) a fait tomber I3 sous Linux, rejoué aussi par la CI de #1752,
et I7 sous macOS. Les deux rejoués par leur blob sur `origin/main` 8ce9e99f, réduits à la main à quatre
pas chacun.
**I3, l'oracle.** Db--01 a deux cartes : db-nic-0 dans notre quarantaine, intacte, sur le sous-réseau
app (nsg-subnet, une autorisation du client par le tag Storage à 105) ; db-nic-1 derrière son nsg-tier,
sur le sous-réseau data, dont nsg-data porte l'isolation de Db--01 par règles et plus aucune autorisation
par tag. Le blocage dit sa préséance inconnue (`allow-storage`) : juste, pour le jour où la quarantaine
sera levée, puisque le refus de db-nic-0 est derrière l'autorisation par tag. Sa vérification dit
`verified: True` : juste aussi. Azure évalue le NSG du sous-réseau puis celui de la carte, les deux
doivent autoriser : db-nic-0 est coupée par la quarantaine quoi que tienne le tag, db-nic-1 par nsg-data,
rien devant notre refus. L'oracle n'admettait un `True` sous une préséance inconnue que si TOUTES les
cartes étaient dans une quarantaine intacte. **Correctif** (`test_invariants.py`, `_block`) : il
l'admet quand chaque carte l'est, ou n'a aucune autorisation par tag devant notre refus sur son chemin
(`_tag_before_block`, les règles du faux, A0). Jamais quand une seule carte en a une, jamais quand
l'attaquant atteint la VM. Le sens d'I3 ne change pas (une vérification ne dit « vérifié » que si Azure
coupe l'attaquant). Pas de mutant, le produit n'est pas touché.
**I7, le produit.** Une carte nue, sans NSG à elle, dont aucune entrée ne place le blocage (une version
antérieure coupée par un 429 avant d'écrire son entrée ; le client a retiré nsg-subnet du sous-réseau
app). Le déblocage cherche alors le blocage sur tous les NSG de l'abonnement (`_unplaced_blocks`,
I4B), mais seulement sous ses noms de 128 bits. La paire sous son ancien nom (SEC-H : 6 ou 8 hex de
SHA-1) restait sur nsg-subnet, qui gouverne maintenant la carte d'une autre VM, et le déblocage disait
`not_found`. La décision de SEC-H : un ancien nom n'est retiré que prouvé, sinon laissé ET dit, « sur
tous les chemins ». **Correctif** (`providers/azure/unblock.py`) : `_unplaced_blocks` cherche aussi
les anciens noms (`_older_rule_bases`) ; jamais prouvés ici (aucune entrée ne place la carte), ils sont
laissés et dits avec la commande à la main (`older_left`), le verdict `unblock_partial`. Une règle que la
vue de la carte a déjà dite (`_sweep_block`) est marquée vue : dite une fois. Les noms de 128 bits sont
toujours retirés comme avant.
**La preuve** : `tests/unit/test_unblock_unplaced_older.py` (dite jamais `not_found` ; retirée à la
main, le déblocage suivant est fini ; dite une fois quand la carte la lit aussi ; les noms de 128 bits
toujours retirés), et les deux séquences figées dans `test_invariant_regressions.py`
(`test_inv9_a_block_unsure_of_its_precedence_is_verified_where_each_nic_is_cut_off_whatever_the_tag`,
`test_inv9_an_older_block_on_the_nsg_a_bare_nic_left_is_said_at_the_unblock`), rouges sur 8ce9e99f au
message de la nuit. Les deux blobs passent (DidNotReproduce). Mutants (`scripts/mutants/INV9.py`) :
**M1844** (les anciens noms plus cherchés sur tous les NSG), **M1845** (un ancien nom retiré sur son nom
seul), **M1846** (une règle dite par la vue de la carte redite).

**INV12 (16/12, #2007) : deux I3 de la machine non mutée des tranches de mutants.** Les tranches 8 et 11
des mutants de nuit (runs 49270718753, graine 773729937, le 14/12 ; 49597183349, graine 637057342, le
15/12) ont fait tomber I3 sur la mesure non mutée : la tranche ne mesurait plus rien. Deux causes, sur la
même VM à deux cartes (Db--01), rejouées par leurs blobs sur `origin/main` 2d9a6a7f1, réduites (ddmin,
tous les invariants après chaque pas) à trois et cinq pas. Les deux séquences figées sont rouges sur
v0.7.6 (le premier tag où elles se rejouent : la règle par tag du réseau, ISO4b), v0.8.0, v0.8.3, v0.8.4
et v0.8.5 ; sur v0.7.0, la machine n'a pas encore ces règles.
**I3 (dit), le produit.** db-nic-0 et db-nic-1 sur nsg-tier ; le blocage de db-nic-1 déplacé là
(`bypass`, son refus à 210) ; db-nic-1 isolée puis levée nue sous un 429, son NSG d'origine connu ni de
l'état ni du tag, et de nouveau en quarantaine ; son refus entrant retourné en autorisation, son adresse
reprise par une nouvelle VM, l'entrée du blocage perdue ; le déblocage, sous une liste qui répond
toujours 429. Le déblocage lisait nsg-tier pour les seuls noms de db-nic-0 : l'original de db-nic-1
inconnu, son blocage n'était cherché nulle part, la paire nommée pour elle restait sur un NSG lu, la
règle retournée gardée sans être dite (`kept: []`). Le défaut date de f2b4333ba (30/10, v0.4.8), qui a
réservé la recherche par l'empreinte (`_unplaced_blocks`, I4B) aux cartes nues dont l'original vaut
« aucun ». **Correctif** (`providers/azure/unblock.py`, `_sweep_block`) : une carte dont l'original est
inconnu et qu'aucune entrée ne place est cherchée par son empreinte sur tous les NSG de l'abonnement,
comme une carte nue. Le verdict reste `unblock_partial` (l'original inconnu est dit).
**I3, l'oracle.** nsg-subnet porte une autorisation sortante du client par le tag AzureCloud à 105 ;
rg-app2/web bloquée, sa paire sur nsg-subnet ; Db--01 isolée (db-nic-1 en quarantaine), l'entrée de son
blocage perdue ; l'adresse de web (10.0.0.5) donnée à db-nic-0. Le blocage de Db--01 pose son refus sur
nsg-tier à 210, qui tient 10.0.0.5 dans les deux sens, rien devant ; il dit sa préséance inconnue
(`allow-azurecloud`) : juste, un refus à nous (celui de web, nommé pour web-nic) tient l'adresse de
db-nic-0 derrière l'autorisation par tag. Sa vérification dit `verified: True` : juste aussi. Azure veut
que le NSG du sous-réseau ET celui de la carte laissent passer ; celui de db-nic-0 refuse l'attaquant dans
chaque sens, quoi que tienne le tag ; db-nic-1 est coupée par la quarantaine, intacte. Le journal du test
le dit : `_tag_before_block(Db--01, db-nic-0)` vrai par la règle de web, et l'attaquant n'atteint aucune
carte. L'oracle d'INV9 n'admettait un `True` que si chaque carte était dans une quarantaine intacte ou
n'avait aucune autorisation par tag devant un refus à nous ; il lisait le refus d'une autre VM et ignorait
qu'un NSG du chemin coupe déjà. **Correctif** (`test_invariants.py`, `_block`) : il l'admet aussi quand
la carte est coupée dans le monde où chaque tag d'une autorisation tient aussi l'attaquant
(`_tags_hold_the_attacker`, les règles du faux, A0) — le pire que puisse être l'appartenance qu'ignore
le code. Jamais quand l'attaquant atteint la VM. Le sens d'I3 ne change pas.
**La preuve** : les deux séquences figées dans `test_invariant_regressions.py`
(`test_inv12_the_block_of_a_card_whose_original_is_unknown_is_looked_for_by_its_hash`,
`test_inv12_a_block_unsure_of_its_precedence_is_verified_where_each_card_is_cut_off_whatever_the_tag`),
rouges sans leur correctif au message de la nuit, et le pire monde seul
(`test_inv12_every_tag_holds_the_attacker_in_the_worst_world`). Les deux blobs passent
(DidNotReproduce). Mutants (`scripts/mutants/INV12.py`) : **M5850** (la carte à l'original inconnu plus
cherchée par son empreinte), **M5851** (la troisième façon d'être scellée retirée de l'oracle), **M5852**
(le pire monde rendu tel quel), **M5853** (ce que l'oracle élargi doit encore attraper : une
vérification qui prouve une carte devant laquelle une autorisation par tag passe).

**N1224b (24/12, #2198) : le blocage d'une carte nue que l'entrée place, resté sur l'ancien NSG de son subnet (I7).**
Le run des mutants du 24/12 (graine 387142832, 1 000 exemples, sur 9edf94c57) : « I7: block rules of
…/rg-app2/…/web left after unblock ». Rejoué par la graine, puis réduit à la main de 29 à 4 pas (tous les
invariants après chaque pas). web, une carte sans NSG à elle, bloquée par nsg-subnet ; le client met nsg-subnet-b
à la place ; l'état perdu sous un 429, bloquée de nouveau : l'entrée ne nomme que nsg-subnet-b. Le déblocage
retirait cette paire, disait `unblocked`, et laissait celle de nsg-subnet. L'oracle est juste : une carte nue se
cherche par son empreinte sur tous les NSG de l'abonnement, il l'attend du déblocage comme du reset (`_loose`).
Le défaut est ancien : f2b4333ba (I4B, 30/10) a réservé la recherche aux cartes qu'aucune entrée ne place ; la
séquence est rouge sur v0.8.12 aussi. **Correctif** (`providers/azure/unblock.py`, `_sweep_block`) : une carte nue
est cherchée là, placée ou non (`docs/azure.md`). **La preuve** : hors de la machine, six tests dans
`test_unblock_unplaced_older.py` et deux dans `test_grouped_lift.py` (la paire groupée) ; la séquence figée
(`test_n1224b_i7_a_bare_card_its_entry_places_is_looked_for_on_every_nsg`), rouge sans le correctif ; le rejeu de la
graine, vert avec. Mutants (`scripts/mutants/N1224b.py`) : **M10103** et **M10104** (la recherche de nouveau réservée,
jugée hors de la machine puis par la séquence), **M10105** (toute carte cherchée, la liste lue pour rien), **M10106**
(une paire retenue dite deux fois). La recherche élargie couvre aussi les cartes nues des séquences figées d'INV1 et de
N1219a : **M9041** et **M4425** sont jugés depuis par une carte avec un NSG à elle, où seule l'entrée mène à l'ancien NSG
(`test_release_away.py`).

**INV15 (18/12, #2083) : une carte contournée à côté d'une carte non couverte (L1).** Le run profond de
`main` du 18/12 (run 50268408294, tranche 1, graine 557504092) : « L1: the isolation of …/Db--01 is bypassed
by a customer allow (db-nic-0 …); the reassertion doesn't say so », à la fin de
`said_then_back_after_a_full_disk`. Db--01 à cheval, comme dans INV10 : db-nic-0 isolée par règles sur
nsg-subnet (une politique y refuse la quarantaine), db-nic-1 dans notre quarantaine, lue « altérée » dès
que l'accès forensique de la configuration change (L2Q), donc non couverte ; le client élargit ensuite
`allow-https`, à 100 devant notre refus à 101 : db-nic-0 atteinte. **Le produit.** `verify_isolation`
revenait, une carte non couverte, avant de lire la préséance des cartes dont une paire entière était
trouvée : seules les demi-paires (L1C, #369) y étaient dites. `shadowed_by` absent, `_own_bypassing` ne
lisait rien, aucune carte de contournement : seule la carte de la dérive, déjà dite. L'oracle est juste
(A0) : les flux qu'ouvre l'allow, que nos refus intacts fermaient, et `_iso_held` faux pour db-nic-0. Le
défaut est plus vieux que le découpage d'A1 (#204, le retour anticipé venait d'`actions.py`) ; la séquence
réduite est rouge sur v0.6.3, v0.6.7, v0.6.14, v0.7.0, v0.8.0, v0.8.2, v0.8.5 et v0.8.9 (sur v0.6.0, la
machine n'a pas encore `an_earlier_version_isolates_or_blocks`). **Correctif**
(`providers/azure/verify.py`) : la boucle de préséance devient `_held_precedence`, lue aussi sur le chemin
« non couverte » pour les cartes couvertes ; ce qu'elle trouve contourné rejoint `shadowed_by`, une seule
fois chaque allow. Une carte qu'un refus à nous tient en entier n'est jamais dite contournée. **La preuve** :
`test_inv15_a_nic_bypassed_beside_one_uncovered_is_said`, la séquence du run (18 étapes) et sa réduction à
quatre (chaque essai dans un processus à part), rouges toutes deux sur `main` 452b6679c ; trois tests de
`test_glorfindel.py` (la carte contournée à côté d'une carte sans paire, celle qu'un refus tient en entier,
une allow devant une demi-paire et une paire entière nommée une fois). Le rejeu de la graine à 500
séquences est vert. Mutants (`scripts/mutants/INV15.py`) : **M2318** (la préséance des cartes couvertes
jamais lue), **M2319** (lue seulement à côté d'une demi-paire déjà dite) par la séquence figée ; **M2358**
(chaque paire lue seule, un refus qui tient ne finit plus la lecture : un faux contournement), **M2359**
(l'allow nommée deux fois) par les tests unitaires. **Reste** : sur ce chemin, une carte couverte dont la
préséance est illisible n'est pas dite ; seul le contournement certain s'ajoute — le premier élément de
`_held_precedence`, rien d'autre (`verify.py:93`). Pour une carte couverte contournée, la dérive n'y est pas
calculée (`missing_rules` du chemin contourné, L1B : `_recorded_gone` n'y lit que les cartes non couvertes),
ni les écarts du repli (`fallback_gaps`, ISO7a). Rien de cela n'était lu avant INV15 ; `uncovered_nics` suffit
à faire reposer l'isolation de la VM par la réaffirmation, ce qui compense en pratique (relecture d'INV15,
écrit par DOC25).

**INV17 (19/12, #2088) : une isolation tournée, puis ôtée, jamais redite (L1).** La nuit d'invariants du
19/12 (run 50469785357, tranche 2 Linux, sur cabe5df1d, graine 798709393) : L1 revient à la fin de
`said_then_back_after_a_full_disk`, après INV15. Ce n'est pas la cause d'INV15 : la graine 557504092 de
l'issue, rejouée à 500 séquences sur `origin/main` 82d116582, est verte ; celle-ci y reste rouge. web de
rg-app2 est isolée par règles sur nsg-tier. Quelqu'un tourne notre refus entrant vers une source groupe de
sécurité d'application (`a_deny_made_a_group`) : la carte est lue non couverte, et c'est dit. Le test ôte
ensuite la paire, l'opérateur acquitte ; la paire est remise telle quelle sous un disque plein, puis ôtée
de nouveau : rien n'est dit. **Le produit.** Sur le chemin « non couverte », `verify_isolation` rendait
`uncovered_nics` seul, jamais les règles parties : la paire tournée et la paire ôtée se lisaient pareil
(`{'verified': False, 'uncovered_nics': ['web-nic']}` à chaque passe). `iso_worse` (INV10) ne voyait rien
de pire que la carte, l'épisode restait ouvert, et la VM rouverte n'était pas dite. L'oracle est juste
(A0) : le journal du test dit qu'il a ôté les règles, et les flux évalués passent. La séquence réduite
(trois étapes) est rouge sur cabe5df1d, v0.8.9, v0.8.5, v0.8.2, v0.8.1, v0.8.0, v0.7.6 et v0.7.5, la
première version qui a `a_deny_made_a_group` : un défaut ancien, rarement atteint. **Correctif**
(`providers/azure/verify.py`) : le chemin « non couverte » rend aussi `missing_rules`, les règles que
l'état enregistre et qui manquent au NSG qui gouverne une carte lue en entier et non couverte
(`_recorded_gone`, comme le chemin contourné de L1B) ; une carte illisible ne revendique rien. Aucune
lecture de plus : les listes de règles sont en cache. `_iso_gone` lit déjà `missing_rules` : la paire ôtée
est pire que la carte, et redite. La carte de remise nomme maintenant les règles manquantes à côté de la
carte non couverte. **La preuve** : `test_inv17_an_isolation_turned_then_taken_off_is_said_again`, la
séquence du run (23 étapes) et sa réduction à trois, rouges toutes deux sans le correctif ; deux tests de
`test_glorfindel.py` (le refus tourné, puis la moitié, puis toute la paire partie ; une carte illisible à
côté, et une carte tenue au placement périmé, qui ne revendiquent rien) ; un test de `test_reassert.py`
(tournée, acquittée, ôtée : redite). Le rejeu de la graine à 500 séquences est vert (172 s).
Mutants (`scripts/mutants/INV17.py`) : **M1585** (les règles parties jamais lues sur ce chemin) par la
séquence figée et le test de `verify` ; **M1586** (toutes les cartes revendiquent, la tenue comprise) et
**M1587** (les règles dites seulement sans carte illisible) par le test de la carte illisible ; **M1588**
(l'épisode ne compare que les cartes, jamais les règles) par la séquence figée et le test de la
réaffirmation. **Reste** : une carte illisible ne revendique rien, une disparition derrière elle attend
une lecture ; l'épisode ne vit qu'en mémoire. Cette garde (une carte non lue en entier hors de `bare`,
`verify.py:86`) n'était tenue par aucun test : la carte illisible d'à côté était toujours une carte dont la
liste échoue, et `_recorded_gone` ne revendique rien sur une liste illisible ; une carte au NSG lu, son
sous-réseau illisible, la tient depuis DOC25 (M1754). « Aucune lecture de plus » vaut à casse égale : le cache
des listes est rangé par `(nsg_rg, nsg_name)` tels quels (`network.py:90-91`), et `_recorded_gone` lit la
liste au nom que l'état enregistre ; un placement écrit dans une autre casse que la carte relit la liste
sur Azure, une lecture de plus, rien de faux (une liste illisible ne revendique rien). Une carte déjà dite
ou acquittée sur la seule carte non couverte, pour une paire réellement ôtée, se lit pire après le
déploiement d'INV17 (ses règles parties s'ajoutent) : elle est redite une fois, ce qui est voulu.

**INV16 (19/12, #2101) : la levée jugée sur ses propres règles (I3, l'oracle).** Le run profond de `main`
du 19/12 (run 50469785357, macOS, graine 383861705, sur cabe5df1d) : « I3: release said released,
…/Db--01 is not back to its design », à la levée du démontage. Db--01 isolée par règles, la quarantaine
coupée : la paire de db-nic-1 sur nsg-data, le NSG du sous-réseau data ; son état perdu ; puis bloquée : la
paire du blocage de la même carte écrite à côté, sur nsg-data, après la perte, l'entrée l'y plaçant ; puis
le client ôte nsg-data de son sous-réseau. La levée ne trouve rien qui nomme nsg-data (ni son état, perdu, ni
un NSG qui gouverne une carte de la VM, ni le balayage, db-nic-1 gardant son NSG à elle), dit `released`, et
la paire d'isolement reste sur un NSG qui ne gouverne plus rien. **C'était l'oracle.** Le journal du test le
dit (A0) : les règles d'isolement écrites avant la perte de l'état, celles du blocage après. `_loose` (le
hors-de-portée d'E7) demandait que toutes nos règles de la carte sur ce NSG soient écrites hors trace ; il
lisait l'isolement et le blocage ensemble, et la fraîcheur du blocage gardait la paire d'isolement dans la
portée de la levée — l'entrée de blocage relue comme la trace de la levée par un autre chemin, ce que la
nuit de RSM3 (25/11, M7571) avait écarté : la levée ne lit jamais une entrée pour savoir où chercher. I3 ne
juge que les règles `glorfindel-iso` (`_named_leftovers`). **Correctif** (`tests/unit/test_invariants.py`,
`_loose`) : la levée est jugée sur ses seules règles d'isolement ; le déblocage (I7) sur toutes les nôtres,
comme avant. Le code de Glorfindel ne change pas. Rouge depuis 34f230c06 (#1059, 25/11), où le pas
`customer_changes_subnet_nsg` et cette ligne de l'oracle sont arrivés ensemble : les trois pas écrits à la
main sont rouges sur v0.6.8, v0.7.0, v0.8.0, v0.8.9 et cabe5df1d. **La preuve** :
`test_inv16_a_block_written_after_the_loss_is_not_the_releases_trace`, la séquence du run (29 pas), quatre
pas qui en restent rouges et trois écrits à la main, rouges tous trois sur `main` 82d116582 ;
`test_inv16_the_release_and_the_unblock_are_each_judged_on_their_reach` (la paire d'isolement hors de
portée de la levée, celle du blocage dans celle du déblocage). Le rejeu de la graine à 500 séquences, rouge
sur 82d116582, est vert. Mutants (`scripts/mutants/INV16.py`) : **M1365** (le défaut remis), **M1366** (la
levée jugée sur les règles du blocage), **M1367** (les deux sortes échangées). Le déblocage jugé sur les
seules règles d'isolement n'est pas écrit : non attrapable par le monde figé, où l'entrée de blocage place
la carte sur ce NSG (`traced` l'ôte de `loose` avant toute règle lue). **Reste** : le relâchement ne vaut
que pour une règle d'isolement écrite hors trace ; une règle d'isolement écrite après la perte, hors faute,
reste exigée de la levée. Et une asymétrie, voulue, du côté du produit (E7) : la levée laisse la paire
d'isolement sur un NSG qui ne gouverne plus rien (nsg-data, ôté de son sous-réseau), là où le `reset`
(`sweep.py:89`, N1219a) l'aurait ôtée (le déblocage va jusqu'à ce NSG, mais n'y ôte que ses règles de
blocage) ; si le client remet ce NSG sur son sous-réseau, la VM s'y retrouve isolée. Faire aller la levée
où va le reset serait une décision de produit, contraire à RSM3 : la levée ne lit jamais une entrée pour savoir
où chercher (relecture d'INV16, écrit par DOC25).

**N1220b (20/12, #2105) : un blocage tenu par son groupe survit à la levée (I3, l'oracle).** Le run planifié
« Mutants » de `main` du 20/12 (run 50569957522, tranche 8/14, graine 977682741, sur d01d88439), sur le code
non muté : « I3: release said released, …/rg-app2/…/web is not back to its design », à la levée de
`recover`. web bloquée sur son NSG à elle ; quelqu'un fait de la source du refus `-out` le groupe de sécurité
d'application que porte sa carte (ISO5, `a_deny_made_a_group`) ; puis `kept_at_the_lift` : isolée, l'adresse
de sa carte changée, l'état de l'isolement et l'entrée du blocage perdus, levée. La levée dit `released` et a
raison : elle a ôté son isolement, la paire du blocage reste, comme un blocage survit à une levée. **C'était
l'oracle.** Le monde du test le dit (A0) : le refus `-out` ferme encore à web la sortie vers l'attaquant par
son groupe, le faux l'évalue ainsi ; le refus entrant ne vise plus que l'ancienne adresse. `_back_to_design`
n'excuse les flux de l'attaquant que tant qu'un blocage tient — son entrée, ou une règle de blocage qui
s'applique à une carte de la VM (`_block_rules_for`) ; cette règle ne se lisait qu'à ses adresses : l'entrée
perdue, aucun blocage vu, et le flux fermé jugé hors du dessin. **Correctif**
(`tests/unit/test_invariants.py`, `_released(…, groups=True)` puis `_back_to_design(…, groups)` et
`_block_rules_for(…, groups=True)`) : **pour les contrôles de la levée seulement** — son I3 et l'I3 de
`verify_release` ; l'I7 du démontage, relâché d'abord, redevient strict (INV18, décision de Jonathan du 20/12 :
aucune séquence ne l'exigeait) —, une face faite d'un groupe que porte la carte tient
aussi le blocage ; un groupe qu'aucune carte ne porte (`asg-nobody`) ne tient rien. Ce que l'oracle change :
une levée ne retire pas les blocages, un blocage tenu par le groupe de sa carte excuse donc les flux de
l'attaquant qu'il ferme, comme un blocage tenu par ses adresses ; c'est le seul relâchement, et les flux autres
que ceux de l'attaquant restent exigés tels que dessinés, rien de plus ouvert. Ce qu'il ne change pas : l'I3
du reset (`reset --from-azure`), qui retire aussi les blocages, U1 (après le balayage des orphelins), le
contrôle du déblocage, I8 et `_consistent` gardent les seules adresses, comme avant N1220b ; un reset qui
laisserait derrière son `swept` un blocage tenu par le groupe de la carte reste attrapé par son I3 (le flux
fermé hors du dessin). Le code de Glorfindel ne change pas. Rouge depuis ISO5 (c98bfa772, #1548, 03/12), où une face faite d'un
groupe est arrivée : les trois pas écrits à la main sont rouges sur d01d88439, 4818d3897 (avant INV16) et
v0.8.9, et le démontage de la séquence sur v0.8.0 ; INV16 n'y est pour rien. **La preuve** :
`test_n1220b_a_block_held_by_its_group_outlives_the_release`, la séquence du run (23 pas), trois pas qui en
restent rouges et trois écrits à la main, rouges tous trois sur `main` d01d88439 ;
`test_n1220b_a_rule_held_by_a_group_is_read_only_where_the_nic_carries_it` (le groupe de la carte lu pour
l'I3 de la levée, pas pour les autres contrôles ni pour l'I3 du reset ; `asg-nobody` lu nulle part) ;
`test_n1220b_a_reset_that_leaves_a_block_held_by_its_group_is_caught` (bloquée, la source du `-out` faite du
groupe de sa carte, puis le reset : le vrai retire la règle ; un reset qui la laisse derrière son `swept`,
les entrées vidées, est attrapé : « I3: reset --from-azure said swept » — relecture r1 : la première version
du correctif lisait les groupes pour tout appel de `_back_to_design`, l'I3 du reset compris, et ce reset n'était
plus vu par rien). Mutants (`scripts/mutants/N1220b.py`) : **M3725** (le défaut remis à l'appel), **M3726**
(aucun groupe lu), **M3727** (tout groupe lu, celui de personne compris), **M3728** (les groupes lus aussi par
les autres contrôles d'un blocage : celui du déblocage, I8, `_consistent`), **M3736** (les groupes lus par
l'I3 du reset). **Reste** : le contrôle du déblocage (« rules left », I3), I8 et `_consistent` lisent
`_block_rules_for` sans les groupes ; une règle de blocage qui ne tiendrait la carte que par son groupe,
laissée par un déblocage, ne s'y lirait pas — les y ajouter rendrait ces contrôles plus stricts, un changement
à mesurer à part.

**N1220b, la seconde trouvaille (20/12) : une carte trouvée nue, sa paire laissée sur la quarantaine qu'elle
quitte (I3, le produit).** L'oracle corrigé, la même graine rejouée reste rouge plus loin, au démontage : « I3:
release said released, …/rg-app1/…/Db--01 is not back to its design ». Rouge aussi sur `main` d01d88439 et sur
la branche de N1220a (la réaffirmation et `verify`, une autre cause). Le monde du test le dit : la carte de
Db--01 est dans notre NSG de quarantaine ; isolée de nouveau là, sa paire y est écrite ; l'état de l'isolement
perdu ; quelqu'un ôte le NSG de quarantaine de la carte, qui reste nue. La levée lit notre tag sur le NSG de
quarantaine (U2), rend à la carte son NSG et dit `released` ; la paire reste sur le NSG de quarantaine, qui ne
gouverne plus la carte. **C'était le produit** : le balayage hors de vue (D80, `_away_rules`) ne lit que les
cartes encore nues, et la quarantaine quittée (I3R, `left`) n'était notée que pour une carte que la levée sort
elle-même de la quarantaine, jamais pour une carte trouvée nue. **Correctif**
(`glorfindel/providers/azure/release.py`, `_sweep_isolation`) : la quarantaine qu'une carte nue quitte est
notée aussi ; ses règles y sont cherchées et retirées avec les gardes d'I3R, ou la levée dit `release_partial`
et l'état partiel garde ce NSG (`quarantines_left`). Relecture r1 : une remise écrite mais relue autre (une
autre main pose un NSG sur la carte juste après, « NSG d'origine non remis »), la quarantaine n'était pas
notée ; lue nue, la carte voit sa paire cherchée partout (D80) et retirée dans le même passage, mais si ce
retrait échoue (un 429), la reprise, la carte plus nue, ne la cherchait nulle part et disait `released`, la
paire restée. Maintenant la quarantaine est gardée pour la reprise (`quarantines_left`) dès que la remise
d'une carte nue échoue, son NSG de quarantaine connu. I3 inchangé. **La preuve** :
`test_left_bare_its_pair_on_the_quarantine_goes_with_the_release` (`tests/unit/test_release_bare_nic.py`, hors
de la machine : l'état perdu, rouge sans le correctif ; l'état gardé, le contrôle ; « 429 », le retrait de la
paire refusé : `release_partial`, la quarantaine gardée, `verify_release` jamais « vérifié », la reprise la
retire ; « changed », la course et le 429, rouge sans le second correctif) ;
`test_n1220b_left_bare_its_pair_on_the_quarantine_goes_with_the_release` (la séquence du run, 19 pas, et 5 qui
en restent rouges). Mutants **M3729** (la quarantaine quittée d'une carte nue plus notée) et **M3737** (plus
gardée quand la remise échoue). `verify_release` et `reset --from-azure` sans état voient, eux, la paire d'une
carte encore nue : `verify_release` dit « non vérifié » et nomme les deux règles, le reset la retire et remet
le NSG de la carte (recherche D80 d'une carte nue). Et la même graine, ces deux
correctifs posés, trouve un troisième cas (rouge aussi avec N1220a) : une carte que quelqu'un sort
de notre quarantaine en lui remettant son NSG (un redéploiement), l'état perdu, sa paire restée sur le NSG de
quarantaine ; la levée n'y cherche que les règles des cartes qu'elle en sort elle-même, ou trouve nues, jamais
celles d'une autre carte de la VM qui en est déjà sortie, et sans état rien ne dit qu'elle y a été. Le
correctif touchait à ce que la levée lit sans état : une décision, prise par Jonathan le 20/12 ; **clos par
INV18** (paragraphe suivant).

**INV18 (20/12, #2123, #2118) : sans rien qui nomme la quarantaine d'une carte, la levée lit notre NSG de
quarantaine de sa région (I3, le produit).** La base Hypothesis de la nuit du 20/12 (graine 286389391) rougit
toute CI py3.12 par I3, « release said released, …/Db--01 is not back to its design » ; rejouée à 500 et
réduite, c'est le troisième cas de N1220b. **La séquence réduite**, en trois pas : Db--01 isolée, db-nic-0 dans notre
quarantaine de westeurope (groupe rg-sec), db-nic-1 par règles (une politique lui refuse un NSG), sa
quarantaine altérée puis réaffirmée ; notre NSG de quarantaine perd son tag, et la réaffirmation, en
`non_disruptive`, isole de nouveau Db--01 par règles — la paire de db-nic-0 écrite sur ce NSG, lu comme celui
que porte la carte (I3R) —, puis le tag revient ; enfin l'état perdu, Db--01 isolée de nouveau (un état qui ne
nomme que les règles de db-nic-1), et un redéploiement rend à db-nic-0 son NSG. La levée balaie les NSG qui
gouvernent les cartes, dit `released` ; la paire de db-nic-0 reste sur le NSG de quarantaine, et rien de ce
qu'elle lisait ne disait que la carte y avait été.
**Correctif** (décision de Jonathan du 20/12, « la levée lit toujours notre quarantaine » ;
`glorfindel/providers/azure/quarantine_origin.py`, `_regional_quarantines`) : pour chaque carte dont ni l'état
ni la levée elle-même ne nomment la quarantaine, la levée lit aussi notre NSG de quarantaine de sa région —
seulement le nôtre, par son nom dans notre groupe et son tag `managed-by: glorfindel` ; où chercher, la région de
la carte et notre tag le disent, jamais une entrée de blocage (RSM3) — et y cherche les règles de la carte avec les gardes d'I3R : une paire que son
empreinte prouve part ; un ancien nom est laissé et dit, avec la commande ; une lecture qui échoue est dite,
jamais `released` — la configuration illisible aussi (relecture r1 : le groupe de la VM lu, le groupe configuré
inconnu, `release_partial`). Le coût, une lecture de NSG par région pour une levée qui ne connaît pas la quarantaine
d'une carte, et les limites sont dans `docs/azure.md`. **L'oracle ne change pas**, sauf l'I7 du démontage,
remis strict (décision de Jonathan du 20/12 sur N1220b : aucune séquence ne l'exigeait relâché) ; la graine
rejouée à 500 est verte avec le correctif, rouge sans lui. **La preuve** :
`test_inv18_a_pair_left_on_our_quarantine_no_state_names_goes_with_the_release` (la séquence de la nuit, 13 pas,
et 3 qui en restent rouges) ; `tests/unit/test_release_regional_quarantine.py` (la paire prouvée retirée, le
groupe configuré lu, un ancien nom dit avec sa commande, un NSG qui n'est pas le nôtre jamais touché, un NSG de
notre nom dans un autre groupe jamais lu, une lecture refusée dite puis reprise, une levée par l'état qui ne
lit rien de plus, une carte encore en quarantaine jamais lue, une configuration illisible dite, deux cartes d'une
région pour une seule lecture) ;
`test_left_bare_the_quarantine_read_for_its_original_is_not_read_again` (`test_release_bare_nic.py`).
Mutants (`scripts/mutants/INV18.py`) : **M3606** (jamais lue), **M3607** (un NSG qui n'est pas le nôtre lu),
**M3608** (une lecture refusée prise pour « rien là »), **M3609** (le groupe de la VM lu, jamais le groupe
configuré), **M3738** (lue pour une carte qui la porte), **M3739** (lue, ses règles jamais cherchées), et de la relecture r1 **M3266** (la configuration illisible tue)
et **M3267** (relue à chaque carte : le coût) ; M3738 ne garde que le coût, le garde-fou de la carte encore en
quarantaine étant tenu par `_left_quarantine_rules` ; M3729
de N1220b, que la lecture par région rendait sans effet visible, est tué par le coût (la quarantaine relue).
**Reste** : `verify_release` et `reset --from-azure` sans état ne lisent pas encore ce NSG pour une carte déjà
sortie de la quarantaine (fermé par VRS1, plus bas) ; un NSG de quarantaine sans notre tag n'est jamais lu (la limite de N1220a ; depuis
RET1, la levée le dit, une note, son verdict `released` gardé) ; les noms
hérités sans empreinte sont pris, sur ce NSG partagé par la région, sur leur nom et l'adresse (`docs/azure.md`).

**SUI1 (20/12, #2125) : les petites suites des relectures du 20/12.** La carte trouvée nue sous une configuration
illisible ne se rabat plus en silence sur le groupe de la VM pour lire l'original sur notre quarantaine : la levée
dit la ligne d'INV18 (« configuration unreadable, quarantine group unknown … release not verified »), une seule
fois même quand la lecture par région la dit aussi, `release_partial`, jamais `released` ; la configuration relue,
la reprise lève. La clé du partage des listes de règles (`_list_rules`, `_our_quarantine`, `block_pair._rules_read`)
est en minuscules, comme les noms d'Azure. M3609 (INV18) et M5200 (L1N) sont réancrés sur le code déplacé, leur
sens inchangé. **La preuve** : `test_left_bare_an_unreadable_config_is_said_once_never_released`
(`test_release_bare_nic.py`, les deux cartes nues, ou une seule) ; `test_an_nsg_named_in_two_casings_is_listed_once`
et `test_the_rules_a_check_read_are_found_under_another_casing` (`test_release_regional_quarantine.py`) ;
`test_the_unblock_leaves_a_homonyms_pair_under_a_shared_name_aimed_at_its_address` (`test_release_away.py`, le nom
commun aux deux VM : seule l'adresse dans `_nic_owns` les distingue). Mutants (`scripts/mutants/SUI1.py`) :
**M3646** (la configuration illisible tue pour la carte nue), **M3647** (dite deux fois), **M3648** (la clé du cache
sensible à la casse), **M3649** (la phrase de `quarantine_unowned` plus affichée sous la ligne de la watch),
**M3696** (la note retirée de la carte du disjoncteur), **M3697** (la ligne de la lecture par région redite),
**M3698** (`_nic_owns` sans le contrôle de l'adresse), **M3699** (le cache lu sous la casse de l'entrée).
**Reste** : les autres lecteurs de l'original d'une carte nue (`verify_release`, `reset --from-azure`, le déblocage
hors de la carte, l'isolation) se rabattaient encore en silence sur le groupe de la VM sous une configuration
illisible ; ils le disent depuis RET1 (ci-dessous).

**RET1 (20/12, #2132) : la configuration illisible dite par chaque lecteur, le NSG de quarantaine sans notre tag
dit par la levée.** Un lot qui dit, sans rien toucher de plus : rien de ce qui est écrit dans Azure ne change, et un
verdict ne change que dans un sens, un « fait » devenu partiel ou non vérifié avec la ligne qui le dit. (1) Les
autres lecteurs de `_bare_nic_original` lui passent leur liste d'échecs, et la ligne de SUI1 (« <groupe de la VM>:
configuration unreadable, quarantine group unknown (only the VM's read), release not verified: … ») y entre une
fois par geste : `verify_release` dans `unknown` (`verified` faux, avant vrai) ; le reset d'une carte nue
(`reset_bare.py`, `failed_early`) : `swept_partial`, avant `swept` ; le déblocage hors de la carte
(`unblock_away._original_away`, la liste de `_sweep_block`) : `unblock_partial`, avant `unblocked`. L'isolation
ne change jamais de verdict : la ligne n'y est qu'une note, `quarantine_group_note` dans sa sortie
(`_quarantine_placement`, son argument `said`). (2) La levée qui trouve le NSG de quarantaine de la région sans
notre tag (`_our_quarantine`) le dit, dans les mots de `quarantine_unowned` (QUN1 : la constante
`QUARANTINE_UNOWNED`, dont `QUARANTINE_UNOWNED_NOTE` est faite, à l'octet près la même phrase) : « <groupe>/<nom>:
the region's quarantine NSG is an NSG named as Glorfindel's quarantine but without its tag managed-by: glorfindel,
never read (Q6): a pair of ours there is not looked for » — une note (`Note`, dans `older_left`, relayée là où
`older_left` l'est déjà : le journal, la sortie de la CLI, la console, le reçu de la file), dite à chaque levée
qu'elle concerne, le verdict `released` gardé ; ce NSG n'est toujours ni lu ni touché (Q6 inchangé). Relecture r1
(1) : dans `failed`, chaque levée de chaque VM de la région devenait `release_partial` tant que le tag n'était pas
remis — sur `recovery_complete`, la probation préparée restait `pending` (`after_release` n'agit que sur
`released`), jamais finie (`probation.due` ne lit que `active`), sa règle des ports jamais ôtée, l'état gardé
`release_failed` ; la reprise humaine l'effaçait en silence. (3) Relecture r1 (2) : quand les seuls manques de
`verify_release` viennent de la configuration illisible (`CONFIG_UNREAD`) et qu'aucune carte ne porte de règle à
nous, `release_needed` refuse le geste (`ReleaseRefused`, « configuration unreadable: fix it, then release again
… nothing cleared nor written ») : rien n'est effacé ni écrit. La CLI le dit par sa frontière en une ligne
(code 1), la file par un reçu `refused` (`guard`) avec la ligne. Avant : le geste continuait, une probation
préparée (sa règle des ports posée si des ports d'administration sont exposés), un `release_partial` qui écrivait
un état d'isolement pour une VM jamais isolée — l'état que le modèle lit comme « État actuel de la VM ». (4)
Relecture r1 (3) : la levée à échéance de la zone exposée (`exposed_blocks._lift`) relit la configuration avant le
déblocage et se retient si elle est illisible, comme celle d'Internet (la même ligne, « glorfindel-config.yaml
unreadable (…) », l'issue `held`, dite une fois au journal) : plus de carte « lift failed », haute et fausse,
reprise à chaque passe. **La preuve** :
`test_the_verification_of_a_release_says_an_unreadable_config_never_verified`,
`test_the_reset_of_bare_nics_says_an_unreadable_config_partial`,
`test_the_unblock_of_bare_nics_says_an_unreadable_config_partial`,
`test_the_isolation_notes_an_unreadable_config_its_verdict_unchanged` (`test_release_bare_nic.py`, chaque fois
la ligne une seule fois) ; `test_a_quarantine_nsg_not_ours_is_never_touched` (`test_release_regional_quarantine.py`,
réécrit : `released` et la note, aucune écriture sur ce NSG, la note redite à la levée suivante, puis plus de
note le tag remis) et `test_the_lift_on_recovery_complete_beside_a_quarantine_nsg_not_ours_ends_its_probation` (le
parcours restauration puis levée autonome dans ce monde : la probation `active`, finie à son heure) ;
`test_the_cli_refuses_a_release_only_the_unreadable_config_keeps_from_verified`,
`test_the_queue_refuses_it_too_and_says_why_on_its_receipt` et
`test_a_rule_of_ours_still_on_a_nic_is_released_though_the_config_is_unreadable` (`test_release_bare_nic.py` : ni
probation, ni état, aucune écriture dans le faux Azure ; une règle à nous encore là, le geste continue) ;
`test_the_config_unreadable_holds_the_lift_never_a_card_of_a_failed_lift` (`test_exposed_lift_kept.py`). Mutants
(`scripts/mutants/RET1.py`) : **M3162** (la vérification se rabat en silence), **M3163** (le reset), **M3164**
(`_original_away`), **M3380** (`_sweep_block` ne passe pas sa liste), **M3381** (l'isolation ne note rien),
**M3382** (le NSG sans notre tag passé en silence), et de la relecture r1 **M3037** (la ligne Q6 de nouveau un
échec), **M3038** (le geste non refusé), **M2538** (la file ne dit pas le refus), **M3039** (la levée de la zone
exposée non retenue) ; M1522 (SEC4b) réancré sur l'appel qui passe sa liste, son sens inchangé. **Reste** :
`lift_unreadable` ne demande pas cette ligne ; les levées par expiration (Internet, zone exposée) relisent la
configuration juste avant et se retiennent si elle est illisible : seule une configuration devenue illisible entre
cette lecture et le déblocage passe, et le déblocage dit alors `unblock_partial` ; la note de l'isolation n'est pas
relayée jusqu'à l'annonce du graphe (`isolation_note.platform_note`) ; dans les sorties du reset et du déblocage,
la ligne dit « release not verified » (les mots de la levée, voulus identiques par la fiche ; hors levée, le sens
est « non vérifié »). **La probation d'une levée partielle** : mesurée ici (une
levée `release_partial` la laissait `pending`, et la reprise qui trouvait tout propre effaçait l'état sans rien en
faire), tranchée par Jonathan le 21/12 et corrigée par REP1 (ci-dessous).

**REP1 (21/12, #2136) : la reprise d'une levée partielle finit la levée.** Décision de Jonathan du 21/12 (« la
reprise finit la levée ») : quand la reprise trouve la levée faite, elle finit ce qu'une levée réussie aurait fait.
Avant : sur `recovery_complete`, la probation est préparée `pending` avant le geste (LEV3, LEV4) et confirmée par
`after_release` seulement sur `released` ; une levée `release_partial` la laissait `pending` (`probation.due` ne lit
que `active` et `ending` : jamais finie, sa règle des ports jamais ôtée, la VM dans `probation.LIVE`), et la reprise
qui ne trouvait plus de règle à nous (`release_needed` faux) effaçait l'état (« No active isolation found — state
cleared », le reçu `nothing_to_release`) sans rien faire de la probation, `pending` pour toujours. Mesuré sur le
faux Azure, sur `origin/main` 7202f59a2 : la lecture par région refusée (INV18, un 403), la levée autonome dit
`release_partial`, la probation `pending` ; la reprise par la CLI, la lecture rendue, efface l'état, la probation
toujours `pending`. Maintenant, dans chaque chemin de reprise — la CLI (`release`), la file (`_do_release_isolation`),
la levée de la watch sur un verdict qui ne prépare pas de probation — une probation `pending` trouvée après une
reprise qui a PROUVÉ la levée faite est finie par le même code qu'une levée réussie
(`release_precondition.settle`, extrait d'`after_release`, jamais une copie ; `lift_resume.finish` pour les
gestes) : la probation passe `active`, ses 24 h comptées depuis la reprise (`probation.confirm(now=…)`), puis finit
à son heure et ôte sa règle des ports comme d'habitude ; les cartes qui retenaient la levée se ferment (« Lifted by
the resume of the lift (<qui>): the resume found this isolation lifted; … ») ; la carte `probation_started` est
déposée ; les faits de B3a sont oubliés (`gestures.released`) ; la VM garde sa surveillance. Le geste le dit : la
CLI ajoute la ligne `RESUMED` et celle de la probation sous « No active isolation found », la file rend un reçu
`released` avec `resumed` et `probation` (avant : `nothing_to_release`), la levée de la watch les met sur son
`outcome`, et la CLI le trace comme une levée (`_record_manual_action`). Inchangés : une reprise sans probation
`pending` (aucune, ou `active`, `ending`, `suspended`, illisible : `lift_resume.pending` ne lit que `pending`, une
lecture qui échoue n'est jamais « pending ») ; un `released` du premier coup (la confirmation d'`after_release`,
le verdict « probation »). Une vérification refusée (`verify_release` qui ne lit pas les règles : `release_partial`)
ou une configuration illisible (`ReleaseRefused`, RET1) lèvent avant : la probation reste `pending`. Avec REP1,
les suites de la relecture de RET1 : `exposed_blocks._held_said` oublie une retenue dite dès que la levée n'est
plus retenue (levée, gardée, échouée, renouvelée, partie : la mémoire ne grandit plus avec chaque blocage jamais
retenu), et la docstring d'`exposed_blocks` et `docs/glorfindel.md` disent l'issue `held`. Suites de la
relecture r1 de REP1 : une retenue dite d'un blocage qui n'est plus marqué (levé à la main, ou réécrit, une
nouvelle marque, entre deux passes : `_lift` ne le revoit jamais) est oubliée à la passe suivante
(`_forget_holds`, ne garde que les clés des entrées encore marquées) ; une reprise dont la confirmation échoue
(un disque plein) dit la levée faite et la probation toujours préparée (`lift_resume.UNCONFIRMED`), jamais « now
begins » à côté de « not confirmed » ; la levée de la watch dit `resumed` par `lift_resume.FOUND` (« found still
prepared: this lift done »), jamais « the lift was already done » : elle peut avoir ôté elle-même une règle
restée. **La preuve**
(`tests/unit/test_lift_resumed.py`, le monde de `test_probation_ports` : une levée sur `recovery_complete` coupée
par la lecture refusée du NSG de quarantaine de la région, la probation `pending` et sa règle des ports posée, une
carte « already acted on » d'un rejeu) : `test_the_cli_resume_finishes_the_lift`,
`test_the_queue_resume_finishes_the_lift`, `test_the_watchs_lift_on_a_verdict_that_prepares_none_finishes_it`
(chaque fois `active`, `started_at` à l'heure de la reprise, `ends_at` 24 h après, la carte fermée, `due` vide à
+23 h et la VM à +25 h, la règle des ports ôtée par `end`) ;
`test_a_resume_whose_verification_is_refused_leaves_the_probation_pending` (la CLI dit « partially released »,
code 2, la carte en attente) ; `test_a_resume_on_an_unreadable_config_leaves_the_probation_pending` (code 1, aucune
écriture) ; `test_a_resume_without_a_probation_pending_is_unchanged` (aucune probation, puis une `active`
intacte) ; `test_a_resume_whose_confirmation_fails_says_the_probation_still_prepared` (la confirmation qui
échoue : « not confirmed », jamais « now begins », la probation `pending`) ;
`test_a_hold_said_is_forgotten_once_the_lift_is_no_longer_held` et
`test_a_hold_said_of_a_block_no_longer_marked_is_forgotten_at_the_next_pass` (`test_exposed_lift_kept.py`).
Mutants (`scripts/mutants/REP1.py`) : **M2539** (la reprise de la CLI ne finit rien), **M5272** (celle de la file),
**M5273** (la levée de la watch ne cherche pas de probation `pending`), **M5274** (`_held_said` jamais vidé), et de
la relecture r1 **M5373** (« now begins » sur une confirmation qui échoue), **M5374** (la retenue d'un blocage
qui n'est plus marqué jamais oubliée), **M5375** (la levée de la watch dit « already done ») ; M337 (ISO8b)
réancré sur le nouvel appel de `close_held`, son sens inchangé. **Reste** : `verify_release` ne lit pas
le NSG de quarantaine de la région (la limite d'INV18 et de RET1) : une reprise dont seule cette lecture reste
refusée prouve la levée faite comme elle le prouvait déjà pour effacer l'état, et finit la probation ; le geste
humain dont le plan dit « sans probation » (`human_lift.after`) ne finit pas une `pending` antérieure ; il n'y a
pas de reprise autonome hors d'un nouveau job de restauration ; la file ne repasse pas par `_check` sur une reprise ;
la reprise par la CLI finit la probation sans la question de confirmation ni la porte LEV5 (`--door`) : la levée
d'origine les a passées, la quarantaine est déjà ôtée ; une reprise humaine en même temps qu'une levée de la watch
peut confirmer la probation deux fois (deux cartes `probation_started`), bénin, la même course qu'avant pour
l'effacement de l'état.

**SUI2 (20/12, #2131) : les suites des relectures d'I3T, de SUI1 et de la 0.8.11.** Aucun code produit changé.
Le test d'I3T de la reprise d'une levée partielle, le groupe de quarantaine déplacé
(`test_the_retry_reads_the_quarantine_nsg_a_partial_release_kept_the_group_moved`, `test_release_away.py`), ne
vérifiait que la présence d'un `quarantines_left` : il vérifie maintenant ce qu'il nomme, le NSG de quarantaine que
la carte a quitté, comme le test voisin d'I3R. **M1457** garde pour la reprise notre groupe de quarantaine d'à
présent au lieu de celui que la carte a quitté : le test voisin, le groupe inchangé, ne le voit pas ; l'assertion
resserrée le dit dès la première levée (`'rg-moved' != 'rg-app1'`) — la reprise échouait aussi, mais plus loin :
quand le groupe a changé, cette entrée est tout ce qu'elle lit, et toute entrée qui égare la reprise la fait
échouer ; une entrée fausse seulement par la casse est lue de même par Azure et par `_quarantines_left`. M3609
(INV18) casse `_quarantine_group`, partagé par ses deux lecteurs : **M1458** lit l'original d'une carte nue dans le
groupe de la VM (`_bare_nic_original`), attrapé par
`test_with_no_quarantine_nsg_in_our_group_the_conflict_says_the_nsg_put_back_by_hand` (`test_full_id_keys.py`, et
ses voisins sur les noms les plus longs d'Azure) ; **M1459** cherche notre quarantaine de la région dans le groupe de
la VM (`_regional_quarantines`), attrapé par `test_the_configured_quarantine_group_is_the_one_read`
(`test_release_regional_quarantine.py`, et la reprise de `test_an_unreadable_config_is_said_never_released`) ;
chacun garde la ligne de la configuration illisible, M3609 reste tel quel. M3697 (SUI1) est réancré sur la ligne
de la levée dont le commentaire change, son sens inchangé. M1457–M1459, M3609, M3697 : 5/5. **Reste** : la limite
d'INV18 écrite dans `docs/azure.md` (le groupe lu est celui configuré au moment de la levée), une question de
conception posée à Jonathan — tranchée le 21/12 : QSB1, ci-dessous.

**QSB1 (21/12, #2138) : la levée cherche notre NSG de quarantaine de la région dans tout l'abonnement.** La limite
d'INV18 écrite par SUI2 : `isolation.quarantine_rg` changé pendant l'isolement, la carte sortie à la main de
l'ancienne quarantaine (un NSG rendu), l'état perdu — la lecture du groupe configuré ne trouvait pas la paire, la
levée disait `released`, la paire restait sur l'ancien NSG de quarantaine. Décision de Jonathan du 21/12 : chercher
dans tout l'abonnement. **Correctif** (`quarantine_origin.py`, `_subscription_quarantines`) : pour une levée sans
état (relecture r1, ci-dessous) et une carte dont rien ne nomme la quarantaine, la levée lit la liste des NSG de
l'abonnement pour cela, une fois quand la liste est lue (celle de la garde des règles retournées reprise si elle est déjà lue ; la sienne
gardée pour D80 et pour la garde, posée sur elle ; une liste refusée peut être relue par D80 et par la garde, relecture r2, 3), et cherche chaque NSG au nom `nsg-glorfindel-quarantine-<région>`
à notre tag, dans tout groupe (I3R : la paire que l'empreinte prouve retirée, tout autre nom dit avec sa commande). Un NSG de ce nom sans notre tag hors du groupe configuré n'est
ni lu, ni écrit, ni dit (la note de RET1 reste celle du groupe configuré). La liste qui échoue est dite, jamais
`released`, même quand le groupe configuré a trouvé la paire. Un second NSG de quarantaine dont la recherche échoue
est gardé pour la reprise dans `nsgs_left` (`away.py`), quand l'état nomme le premier (un trou d'INV18 fermé du même
coup : `keep.setdefault` écartait le second en silence).
**La preuve** (`test_release_regional_quarantine.py`) : `test_the_group_moved_the_pair_on_the_older_quarantine_goes_with_the_release`
(le nouveau groupe sans NSG, ou avec le nôtre sans la paire : `released` vrai, la paire partie),
`test_the_group_moved_an_older_name_nothing_proves_is_left_and_said_with_the_command`,
`test_two_quarantines_of_ours_left_unproven_are_both_kept_for_the_retry`,
`test_an_nsg_of_our_name_without_our_tag_in_another_group_is_neither_read_nor_written`,
`test_the_listing_is_read_once_for_several_nics_and_regions`, `test_a_release_by_its_state_lists_nothing_more`,
`test_a_listing_that_fails_is_said_never_released`. INV18 jugeait « jamais lu » un NSG de notre nom à notre tag dans
un autre groupe : son test le dit maintenant cherché (`test_an_nsg_of_our_name_with_our_tag_in_another_group_is_searched_too`) ;
un leurre ne choisit rien, la liste ne sert qu'à retirer ce que l'empreinte de la carte prouve sien (relecture r1,
2), et l'original d'une carte nue ne se lit toujours que dans le groupe configuré (SEC-H). **Mutants rattrapés** : la liste
retrouvant la paire dans tout groupe, M3061, M3062 et M3068 (I3R, rattrapés par I3T avec le groupe déplacé)
survivaient de nouveau, la paire partie sans que la levée connaisse le NSG quitté ; les tests du groupe déplacé
(`_group_moved`, `test_release_away.py`) refusent aussi la liste : une levée qui connaît le NSG quitté ne liste pas,
une qui l'oublie liste et dit l'échec. M3609 et M1459 (le groupe de la VM lu au lieu du configuré) aussi : la liste
trouve le NSG du groupe configuré ; `test_the_configured_quarantine_group_is_the_one_read` vérifie maintenant la
lecture par nom dans le groupe configuré. L'ancre de M3606 suit l'appel, qui passe la garde. Mutants
(`scripts/mutants/QSB1.py`) : **M3787** (la liste jamais cherchée), **M3788** (un NSG sans notre tag pris),
**M3789** (la liste en échec passée sous silence), **M4022** (listé pour chaque région), **M4023** (le second NSG non
gardé pour la reprise), **M4024** (listé pour une levée par l'état) : 6/6 ; M3061, M3062, M3068, M3609, M1459 et les
mutants voisins des fichiers touchés, attrapés. **Le coût** : une lecture par nom par région (le groupe configuré)
et une liste par levée qui demande cette lecture — mesuré sur deux cartes de deux régions. **Reste** : la ligne de
la configuration illisible garde son `release_partial` même quand la liste a tout lu (le groupe configuré inconnu,
mais tous les groupes cherchés) : inchangé ici ; `verify_release` et `reset --from-azure` sans état ne lisent
toujours pas ces NSG.

**Relecture r1 de QSB1 (changes), tranchée par Driver dans la ligne de la décision du 21/12** (« une lecture de
liste de plus par levée sans état, un cas rare ») : trois constats. **1. Seule une levée sans état liste
l'abonnement** : un état par règles (`isolation.quarantine_nsg: false`, `GLORFINDEL_QUARANTINE_NSG=0`, le repli par
règles) ne nomme aucune quarantaine — il était listé, et une liste refusée changeait son `released` en
`release_partial` (mesuré par le relecteur : base une liste, `released` ; QSB1 deux listes, `release_partial`). Le
drapeau `listing` (`release.py` : ni `placements`, ni relevé d'une version antérieure) passe à
`_regional_quarantines` ; le groupe configuré reste lu par son nom, comme INV18. Mesuré sur la base 53c35f945 et
sur le correctif, pour les quatre formes (quarantaine, configuration, variable, repli) : le même nombre de listes
(0 par quarantaine, 1 par règles : la garde au défaire du placement) et `released` sous une liste refusée
(`test_a_release_by_its_state_lists_nothing_more`, `test_a_release_by_its_state_says_released_when_the_listing_is_refused`).
Pour que la reprise d'une levée sans état partielle reste sans état et relise la liste, ce que sa recherche n'a pas
fini va dans `nsgs_left`, jamais `quarantines_left` (`test_the_group_moved_an_older_name_nothing_proves_is_left_and_said_with_the_command`
le vérifie à la reprise). **2. Hors du groupe configuré, seule l'empreinte prouve** : sur un NSG trouvé par la
liste (`Listed`), un nom sans l'empreinte de la carte — un nom hérité `glorfindel-iso-<vm>-<nic>`, que la vue
partagée prenait sur le nom et l'adresse — est dit avec sa commande (`listed_left`), jamais écrit ; le groupe
configuré garde son jugement. La sonde du relecteur, figée : une VM `web` d'un autre hôte, même carte, même adresse,
sa paire sous le nom hérité sur notre quarantaine d'un autre groupe — rien d'écrit, `release_partial` avec la
commande, à la levée, à sa reprise et sous une liste refusée
(`test_an_older_name_without_hash_outside_the_configured_group_is_never_taken`). **3. La liste partagée pour de
vrai** : `_subscription_quarantines` pose aussi la garde des règles retournées sur la liste qu'il lit (enveloppe
paresseuse : les cartes ne sont listées qu'à la première question, comme `_away_split`) ; une seule liste quand la
paire du groupe déplacé vise une autre adresse (`test_the_listing_is_the_turned_guards_too`). M4023 change de cas :
la carte encore dans notre quarantaine de rg-old, rg-new configuré, un ancien nom non prouvé sur les deux, le groupe
changé de nouveau avant la reprise — la reprise dit encore rg-new (`nsgs_left`). M4024 garde son sens (listé pour
chaque carte : la forme par quarantaine compte une liste). Mutants nouveaux (`scripts/mutants/QSB1.py`) : **M4397**
(un nom sans empreinte pris hors du groupe configuré), **M4398** (listé pour une levée par l'état : une liste refusée
change le verdict), **M4399** (la garde non posée : une seconde liste) ; M3787 et M4024 réancrés, M3606 et M3739
(INV18) aussi, leur sens inchangé : 9/9 du lot, et les 65 autres mutants des quatre fichiers touchés, attrapés.
**Limites écrites** (`docs/azure.md`) : une levée par l'état ne cherche jamais hors du groupe configuré — l'état
réécrit par une isolation qui n'a pas vu la carte dans l'ancienne quarantaine (un cas d'INV18) et le groupe changé,
la paire de l'ancien groupe reste derrière un `released` ; `verify_release` sans état répond `verified: True` dans le
cas du groupe déplacé, si bien que la CLI et la file n'appellent pas la levée (hors de ce lot ; fermé par VRS1, plus
bas).

**Relecture r2 de QSB1 (changes), tranchée par Driver** : la règle reste celle de la relecture r1 (hors du groupe
configuré, seule l'empreinte prouve ; un nom hérité sans empreinte est dit, jamais écrit, par aucun lecteur), mais
un NSG trouvé par la liste perdait sa provenance une fois rangé dans `nsgs_left`, et deux lecteurs qui écrivent le
prenaient ensuite pour prouvé. **1. Le reset** : `reset --from-azure` (`_out_of_sight_views`) jugeait la paire
héritée de rg-other sur le nom et l'adresse et l'effaçait (la sonde du relecteur). **2. La reprise** : la première
levée refusée (429) à la sortie de quarantaine, la seconde sortait la carte — `scan` était faux (`q` connu), le NSG
de `nsgs_left` relu sans `Listed`, la paire héritée effacée. **Correctif** : la provenance gardée dans l'état — le
NSG reste dans `nsgs_left` (`verify_release`, la CLI, la console, le reçu de la file le voient encore laissé), et
une clé parallèle `nsgs_listed` (`away.listed_marks`, écrite avec chaque `nsgs_left`) dit lesquels viennent de la
liste ; `_nsgs_left` relit `Listed` par cette marque, jamais par `q` ; la vue du reset porte `listed` et
`_listed_unproven` y dit tout nom sans l'empreinte de la carte (ni la marque groupée), jamais écrit ; l'heuristique
`scan and _is_quarantine_nsg` de `_left_nsgs` part. Une clé parallèle plutôt que des triplets dans `nsgs_left` :
les lecteurs de `nsgs_left` (CLI, console, reçu de la file, `_nsg_pair`) restent inchangés, et un état ancien,
sans la marque, se lit exactement comme avant. Une marque d'une autre forme rend l'état illisible (ISO18,
`_release_keys_readable`). **La preuve** : `test_the_retry_after_the_release_took_the_nic_out_of_quarantine_still_judges_the_listing_by_hash`
(rien d'écrit sur rg-other, le nom redit, `verify_release` jamais vérifié),
`test_the_reset_never_takes_a_name_without_hash_on_the_quarantine_the_listing_found` (la paire sans empreinte
jamais effacée, dite, non vérifiée), `test_a_hashed_pair_on_the_quarantine_the_listing_found_is_taken_off_by_the_retry_and_the_reset`
(la paire à empreinte reste retirée), `test_an_older_state_without_the_mark_reads_as_before`,
`test_a_mark_of_another_shape_makes_the_state_unreadable`. **3. La brique** ramenée au code (« once when the listing
is read »). Mutants (`scripts/mutants/QSB1.py`) : **M4612** (la marque ignorée : l'enveloppe `Listed` des
`nsgs_left` perdue), **M4613** (la vue du reset sans `listed`), **M4614** (tout NSG de `nsgs_left` lu comme listé :
un état ancien ne se lit plus comme avant). **Limites** : `verify_release` compte un nom hérité d'un NSG marqué
comme encore là plutôt que non prouvé (il rend toujours `verified: False`) ; une réisolation efface `nsgs_left` et
sa marque ensemble, comme avant ; la remarque sur RSM3 (aucune lecture des entrées de blocage par
`_our_quarantine` ni `_subscription_quarantines`), constat 5, va à un lot de suite (VRS1, plus bas).

**VRS1 (21/12, #2143) : la vérification et le reset sans état lisent notre quarantaine de la région.** La limite
écrite par INV18 et QSB1 : une carte sortie de notre quarantaine par un redéploiement ou à la main, son NSG rendu,
son état perdu, une paire de son isolement restée sur notre NSG de quarantaine de sa région — dans le groupe
configuré (INV18), ou dans un autre après un `isolation.quarantine_rg` changé (QSB1). La levée l'y trouve, mais
`glorfindel release` et la file vérifient d'abord (`gestures.release_needed`) : `verify_release` ne lisait que les NSG
que la carte porte, disait `verified: True`, l'état effacé, « nothing to release », la levée jamais appelée ;
`reset --from-azure` disait `swept`, la paire laissée. Mesuré sur `origin/main` bb3a72a18 : le fichier de test du lot
y est rouge, 15 échecs et 6 réussites sur 21 cas (les six qui passent : les deux tests « avec un état » et les
quatre cas « par règles » ; recompté par SUI4 sur bb3a72a18). **Correctif** (dans la ligne des
décisions de Jonathan du 20/12, « la levée lit toujours notre quarantaine », et du 21/12, « chercher dans tout
l'abonnement » ; aucune décision neuve) : `glorfindel/providers/azure/regional_reads.py`. Sans état (aucun placement,
aucun relevé d'une version antérieure, comme la levée le lit) et pour une carte dont rien ne nomme la quarantaine,
`verify_release` (`verify.py`) et le reset (`sweep.py`) lisent les mêmes NSG que la levée, par le même appel
(`_regional_quarantines`, `listing=True`) : notre NSG de quarantaine de la région par son nom dans le groupe configuré,
puis la liste de l'abonnement, une fois par geste, partagée avec celle de D80 (`guard`). Une paire à nous qui y reste
est dite encore là, `verified: False` : le geste appelle la levée, qui la retire ; le reset retire la paire que
l'empreinte prouve ; un ancien nom non prouvé, ou un nom sans empreinte sur un NSG trouvé par la liste hors du
groupe configuré (`Listed`, le juge partagé `_unhashed` d'`away.py`), est dit avec sa commande, jamais écrit ; une
lecture qui échoue est dite, jamais `verified: True` ni `swept` ; un NSG de ce nom sans notre tag n'est jamais lu.
Un geste avec son état, par notre quarantaine ou par règles, ne lit rien de plus (par règles : jusqu'à VRS2, plus
bas, qui retourne M6892). **Le texte de RSM3 ramené au
code** : la levée ne lit jamais une entrée de blocage pour savoir où chercher — la région de la carte et notre tag le
disent (la docstring de `_regional_quarantines`, `docs/azure.md`, ce paragraphe et celui d'INV18). **L'oracle ne
change pas** (la machine à invariants non touchée). **La preuve** : `tests/unit/test_verify_regional_quarantine.py`
(la paire de la région et celle de l'ancien groupe non vérifiées, un nom sans empreinte dit avec sa commande, une
lecture refusée par nom ou sur la liste jamais vérifiée, un NSG de ce nom sans notre tag jamais lu, un état qui ne
lit rien de plus — par notre quarantaine ou par règles —, le geste qui appelle la levée et la paire qui part, le
reset qui retire la paire prouvée et dit le nom non prouvé sans l'écrire, une lecture refusée en `swept_partial`,
deux cartes d'une région pour une lecture). Mutants (`scripts/mutants/VRS1.py`) : **M5368** (jamais lue sans état),
**M5369** (la liste de l'abonnement jamais lue : le groupe déplacé), **M5370** (une lecture refusée passée sous
silence), **M6890** (un nom sans empreinte compté encore là, jamais dit avec sa commande), **M6891** (le reset ne
la voit pas), **M6892** (lue avec un état : un état par règles ne nomme aucune quarantaine, mais c'est un état) ;
6/6 attrapés ; M4397 (QSB1) réancré sur `_unhashed`, son sens inchangé. **Le coût** : pour chaque vérification ou
reset sans état qui demande cette lecture (la vérification qui suit une levée réussie, l'état effacé, comprise), une
lecture par nom par région et une liste des NSG de l'abonnement. **Limites** : le reset relit les règles du NSG par
vue (sans cache partagé avec la lecture par région) ; `_out_of_sight_seen` compte encore « encore là » un nom hérité
d'un NSG marqué `listed` dans `nsgs_left` (côté sûr : `verified: False`).

**SUI4 (21/12, #2161) : les suites des relectures de VRS1, QSB1 et SUI3.** Aucun changement de comportement.
**Tenu** : la branche de `regional_seen` où le NSG de quarantaine de la région est trouvé mais ses règles illisibles
(ni sa lecture par nom ni la liste ne les donnent, leur propre lecture refusée), jamais vérifiée, n'était tenue par
rien ; la configuration illisible, une vérification sans état qui ne trouve rien de nous rend `verified: False`
(`CONFIG_UNREAD`) et `release_needed` lève `ReleaseRefused` — le côté sûr, écrit (`docs/azure.md`) et figé ; le reset
ne lit ni n'écrit un NSG de notre nom de quarantaine sans notre tag (seule la vérification le montrait) ; l'enveloppe
`Listed` d'un NSG de `nsgs_left` gardé pour une carte encore dans notre quarantaine (`_left_nsgs`), et celle de
`_kept`. **Ramené au code** : la levée appelle `regional_stateless` au lieu de recopier son expression ; la docstring
de `fake_azure.py` dit déduit, à mesurer au banc, le refus entier d'un NSG écrit avec ses règles (seule la plage
100–4096 est mesurée, QPR1) ; le décompte de VRS1, recompté sur bb3a72a18 (15 échecs et 6 réussites sur 21 cas) ; une
répétition de SUI3. **Déjà fait sur `main`, sauté** : le texte de RSM3 (« la levée ne lit jamais une entrée de blocage
pour savoir où chercher »), déjà dans la docstring de `_regional_quarantines` et dans `docs/azure.md` depuis VRS1.
**L'oracle ne change pas** (la machine à invariants non touchée, la docstring de `fake_azure.py` seule). **La
preuve** : `tests/unit/test_verify_regional_quarantine.py` (`test_its_rules_unreadable_are_never_verified`,
`test_a_config_unreadable_is_never_verified_and_the_gesture_refuses`,
`test_the_reset_never_reads_nor_writes_the_regions_quarantine_without_our_tag`),
`tests/unit/test_release_regional_quarantine.py`
(`test_a_nic_still_in_quarantine_keeps_the_listings_mark_on_what_its_state_left`). Mutants
(`scripts/mutants/SUI4.py`) : **M3082** (les règles illisibles passées sous silence : `verified: True`), **M3083**
(l'enveloppe `Listed` perdue pour une carte encore en quarantaine : la marque perdue au deuxième essai), **M3084**
(perdue dans `_kept`) ; 3/3 attrapés.

**N1220c (20/12, #2106) : une paire écrite dans notre quarantaine, ôtée après sa carte, jamais redite (L1).**
La nuit du 20/12 (graine 373809783, sur du code non muté) : L1 à la fin de `said_then_back_after_a_full_disk`,
api de rg-edge partie sans aucune carte. Ce n'est pas la cause de N1220a (#2104) : sur la branche de N1220a, la
graine reste rouge. Rejouée par son blob sur `origin/main` 953401a95, instrumentée : api est isolée par notre
NSG de quarantaine ; une étape ôte ses deux refus, puis son tag `managed-by` (« out of sight: untagged ») ; la
réaffirmation, en `non_disruptive`, remet l'isolation par règles dans ce NSG, lu comme le NSG de la carte (la
limite que N1220a dit) — l'état enregistre la paire `glorfindel-iso-api-…` sur `nsg-glorfindel-quarantine-…`.
Le tag revient : la carte est lue sous notre quarantaine, altérée, et `verify_isolation` la dit non couverte
par la branche « quarantaine altérée », la paire là ou non ; cette branche ne passait pas par INV17
(`_recorded_gone` ne lisait que les cartes `bare`, et le NSG de la quarantaine n'était pas dans les vues de la
carte). La paire tenait la VM ; ôtée après l'acquittement de la carte, la vérification restait la même
(`uncovered_nics`, `quarantine_altered`), `iso_worse` n'y voyait rien de pire, et la VM rouverte n'était pas
dite. **Le produit** : l'oracle est juste (A0), le journal du test dit qu'il a ôté les règles et les flux
évalués passent. **Correctif** (`providers/azure/verify.py`) : la carte lue sous notre quarantaine altérée,
lue en entier, passe aussi par `_recorded_gone`, et le NSG de la quarantaine compte parmi ceux qui la
gouvernent (`_quarantine_view`) ; les refus propres de la quarantaine (le placement `kind: quarantine`) n'y
sont jamais lus comme une paire : leur contenu reste jugé par `quarantine_altered` (Q6). Une carte illisible
ne revendique rien. **La preuve** : `test_a_pair_in_our_altered_quarantine_says_its_rules_gone`
(`test_glorfindel.py` : la paire là, rien de parti ; ôtée, ses deux règles dites ; la quarantaine illisible,
rien) et `test_a_pair_in_our_quarantine_taken_off_after_its_card_is_said_again` (`test_reassert_verified.py` :
la paire écrite dans la quarantaine sans tag, le tag remis, la carte acquittée, la paire ôtée : une carte de
plus), rouges tous deux sur 953401a95 ; le rejeu de la graine à 1 000 séquences, rouge sur 953401a95, est
vert (1 044 séquences, 300 s). Aucune séquence de la machine n'est figée, ni l'oracle touché. Mutants
(`scripts/mutants/N1220c.py`) : **M4515** (la carte sous quarantaine altérée ne revendique rien) et **M4516**
(le NSG de la quarantaine hors des vues de la carte) par les deux tests ; **M4517** (les refus de la
quarantaine lus comme une paire) par le test de `verify`. **Non daté** par mesure : la branche « quarantaine
altérée » n'a jamais rendu `missing_rules`, et ce chemin n'existe que depuis INV17 (19/12). **Reste** : la
paire écrite dans un NSG de quarantaine sans tag est la limite de N1220a, non corrigée ici ; ce lot dit sa
disparition, il ne l'empêche pas.

**N1221a (21/12, #2135) : le monde pose le groupe d'une autre carte sur une règle d'isolement (I4, le monde
du test).** Le run planifié « Mutants » de `main` du 21/12 (run 50715819584, tranche 3/14 des machines, graine
504277091, sur 7202f59a2 = la 0.8.11), sur le code non muté : « I4: glorfindel-iso-db--01-db-nic-0-…-out on the
shared …/nsg-subnet is not scoped to its NIC », juste après `a_deny_made_a_group` sur cette règle, le groupe
`asg-db-nic-1`, la réaffirmation en `human_only`. **C'était le monde du test.** Le geste
(`_narrowed_at_its_source`, ISO5) tirait son groupe parmi ceux de toute carte dont la règle nomme une adresse ;
depuis INV13 (#2009), la paire d'une carte réécrite sur un côté fait groupe tient toutes les adresses de sa VM,
celles de ses autres cartes comprises (`_rewrite_holds`, voulu, du côté sûr) : le monde pouvait donc poser sur
la règle de db-nic-0 le groupe de db-nic-1. La réaffirmation en `human_only` ne repose rien, par conception
(`docs/design/reaffirmation.md`), et I4 reprochait à Glorfindel une règle que le monde avait écrite.
**Correctif** (décision de Jonathan du 21/12, `tests/unit/test_invariants.py`) : le geste ne prend que les
groupes de la carte que nomme la marque de la règle (la fin de son nom), comme son docstring le disait ; toutes
les cartes seulement pour une règle sans marque de carte (un blocage de périmètre ou nu, la quarantaine, le refus total d'une ancienne version, `glorfindel-isolation-deny-all` et `-out` : le monde le pose à nom fixe, `_legacy_isolation`, ses côtés `*` ne nomment l'adresse d'aucune carte, il ne prend que `asg-nobody` ; sa forme suffixée par la VM, `glorfindel-isolation-deny-all-<vm>` et `-<vm>-out`, le monde ne la crée pas — SUI3), une marque dont la carte est
partie ne prenant plus que `asg-nobody`. `_scoped` (I4) ne change pas, ni aucun autre oracle, ni le code de
Glorfindel. **La preuve** : le rejeu de la graine à 1 000 séquences, rouge sur 7202f59a2 et sur v0.8.10
(rejeu de nuit), est vert (319 s) ; les mutants des machines de la tranche 3/14, rejoués avec la même
graine, restent attrapés. Aucune séquence figée : le tirage fautif n'existe plus une fois le geste corrigé, et
la séquence resterait rouge sans rien prouver de plus. Aucun mutant de produit (la plage M10009–M10013 est
rendue). **Daté** par déduction, non par mesure : la rencontre d'ISO5 (c98bfa772, #1534) et d'INV13 (04e58c87d, #2009) ; le blob ne rejoue
pas avant INV13, la forme des tirages ayant changé. **Reste**, non mesuré, hors lot : depuis INV13, la paire
d'une carte peut tenir une adresse d'une autre carte de la même VM ; si cette adresse passe à une autre VM
avant la prochaine réécriture, la règle la tient encore jusque-là. Et, relevé à la relecture : la machine ne
tire plus le groupe d'une autre carte sur une règle marquée, donc la branche « groupe » de `_scoped` n'y voit plus
que des cas qu'elle admet ; ce qu'elle refuse (le groupe d'une autre carte) n'est plus éprouvé que par le test
unitaire de M9369 (`tests/unit/test_strict_denies_review.py`), attrapé.

**N1222a (22/12, #2169) : M424 survit à la porte de la 0.8.12 (le balayage des paires des autres cartes, au
reset).** La porte de release de la PR de version 0.8.12 (#2168, run 50984152478, l'arbre de `main` 36c9dc3de)
rouge par son seul total des mutants : **M424** (ISO24, un `continue` après `del to_delete[start:]` dans
`providers/azure/sweep.py` : le balayage des paires des autres cartes de la VM sauté sur le NSG de quarantaine
qu'une carte quitte) survit. **Daté** par mesure, M424 appliqué à chaque arbre et
`tests/unit/test_reset_left_quarantine.py` lancé : attrapé sur v0.8.11, RET1 (53c35f945), QSB1 (bb3a72a18) et
SUI3 (df0580234), survivant depuis **VRS1** (e6e3670f0, #2146). **C'était le test, pas le produit.** Le seul test
qui le voyait (`test_a_mates_pair_on_the_quarantine_another_nic_leaves_goes_when_the_mate_is_out_of_it`) perd
tout l'état ; depuis VRS1, un reset sans état lit aussi notre quarantaine de la région pour chaque carte
(`regional_reads.py`), et cette vue, ajoutée après celles des cartes, prend la paire de la première carte à son
empreinte : le balayage des autres cartes et cette lecture font le même travail, une seule fois (`seen`), et
sauter le premier ne changeait plus rien à ce test. Le comportement reste nécessaire : **avec un état, rien de
plus n'est lu** (VRS1). Un état réécrit par une isolation qui n'a vu que la seconde carte dans notre quarantaine
(son placement seul) ne nomme la quarantaine pour aucune autre, et seule la lecture du NSG que la seconde quitte y
trouve la paire de la première. Cet état est celui d'une isolation partielle (`_record_partial_isolation`) :
une carte posée dans notre quarantaine, l'autre en échec sans rien poser (la quarantaine refusée par une
politique, puis un 403 sur son NSG) ; l'état ne nomme que la carte posée. Le test de ce cas
(`test_a_mates_pair_goes_when_a_state_names_the_quarantine_for_the_other_nic_alone`, l'état posé à la main dans
la forme que cette fonction écrit) est rouge sous M424 (`swept` dit, la paire restée) et vert sans ; le rejeu de
la porte (`--only M424 --seed 874199282 --examples 500 --rounds 2`) attrape M424. Sur le chemin de M424 (une
carte qui quitte la quarantaine pendant le reset), aucun défaut du produit trouvé : la paire est jugée une fois,
et le balayage des autres cartes la lit quand la vue régionale ne lit rien. **Limite connue, hors de ce lot (levée
par VRS2, plus bas).**
Quand aucune carte ne quitte la quarantaine pendant le reset et qu'un état est là, ni l'une ni l'autre lecture ne
passe. Le cas : le monde de `_app_in_quarantine`, l'état perdu, les deux cartes remises sur leur NSG, puis une
ré-isolation par règles (`GLORFINDEL_QUARANTINE_NSG=0`, ou la quarantaine refusée par une politique), qui écrit
un état sans quarantaine. `reset --from-azure` rend alors `swept` et laisse les deux paires sur notre quarantaine :
aucune carte ne la quitte, et `regional_views` ne rend rien dès qu'un état existe. `release_isolation`, sur le
même état, lit notre quarantaine du groupe configuré (`_regional_quarantines`, INV18) et retire les paires. Ce
comportement vient de VRS1 ; M6892 (`tests/unit/test_verify_regional_quarantine.py`,
`test_a_gesture_by_rules_reads_no_quarantine_more`) le fige. Il est renvoyé à un lot à part, une décision de
Jonathan : le reset et la vérification avec un état lisent-ils notre quarantaine du groupe configuré, comme la
levée depuis INV18 ? Le code de Glorfindel n'est pas changé ici. Mutants (`scripts/mutants/N1222a.py`) : **M10019** (le
balayage des autres cartes sauté dès qu'un état est là), **M10020** (ce qu'il prend jeté sur le NSG qu'une carte
quitte quand un état est là), attrapés ; ceux d'ISO24, de QSB1 et de VRS1 le restent. La plage M10021–M10023 est
rendue. **Leçon** : un lot qui ajoute une lecture redondante peut endormir le mutant d'une autre ; la CI d'une PR
ne mesure que les mutants de son lot, la porte les mesure tous.

**VRS2 (22/12, #2174) : le reset et la vérification avec un état par règles lisent notre quarantaine du groupe
configuré, comme la levée.** La limite écrite par N1222a, plus haut : une VM isolée dans notre NSG de quarantaine de
sa région, son état perdu, ses cartes remises sur leur NSG par quelqu'un, puis une ré-isolation par règles
(`GLORFINDEL_QUARANTINE_NSG=0`, `isolation.quarantine_nsg: false`, ou la quarantaine refusée par une politique sur la
carte) qui écrit un état sans quarantaine. `reset --from-azure` rendait `swept` et laissait les paires du premier
isolement sur notre quarantaine ; `verify_release` ne les lisait pas (`verified: True` une fois les règles de
l'isolement par règles parties, la levée jamais appelée par `glorfindel release` ni la file) ; `release_isolation`,
sur le même état, les retirait (INV18). Ces paires ne gouvernent plus aucune carte et n'ouvrent rien : le défaut
touchait la vérité du `swept` et les règles laissées derrière nous. Mesuré sur `origin/main` 12b64211b : le fichier de
test du lot y est rouge, 10 échecs sur 10. **Décision de Jonathan (22/12) : « lire comme la levée »**, un lot S.
**Correctif** (`regional_reads.py`, `regional_views`) : la vérification et le reset font, avec un état, la lecture
que la levée fait par cet état, par le même appel (`_regional_quarantines`, aucune troisième lecture) : pour chaque
carte dont l'état ne nomme pas la quarantaine (`_quarantines_left`), notre NSG de quarantaine de sa région dans le
groupe configuré, par son nom, une lecture par région. `regional_stateless` ne dit plus que la liste de l'abonnement
(`listing`), qui reste à la levée sans état (QSB1) : un état par règles ne cherche jamais dans les autres groupes. La
levée le demande aussi depuis SUI4 (une expression pour les trois gestes) : sa réponse ne change pas, et la levée,
avec ou sans état, lit ce qu'elle lisait (`release.py` et `quarantine_origin.py` intacts à la fusion d'`origin/main`
455d46d01). Une
paire que l'empreinte prouve est retirée par le reset, comptée encore là par la vérification ; un ancien nom que rien
ne prouve est dit avec sa commande, jamais écrit ; une lecture refusée est dite (`swept_partial`, l'état gardé ;
jamais `verified: True`) ; un NSG de ce nom sans notre tag n'est jamais lu (Q6), dit à côté du verdict (RET1).
Inchangés : un état qui nomme notre quarantaine du groupe configuré (rien de plus lu, les tests « with its state
reads no more » de VRS1) ; le chemin sans état (VRS1) ; RSM3 (aucune entrée de blocage lue pour savoir où chercher).
Un état qui nomme une quarantaine d'un autre groupe (le groupe déplacé depuis) fait lire aussi celle du groupe
configuré : c'est ce que la levée fait par cet état, et la vérification doit voir ce que la levée retirerait — une
lecture par nom par région et par geste, jamais la liste de l'abonnement
(`test_a_state_naming_an_older_groups_quarantine_reads_the_configured_one`, relecture r1). La configuration
illisible, un état qui nomme notre quarantaine d'un autre groupe que celui de la VM n'est plus vérifié : le groupe
configuré inconnu, la vérification et le reset disent « configuration unreadable, quarantine group unknown (only the
VM's read), release not verified » (`verified: False`, `swept_partial`, l'état gardé), même quand rien des nôtres ne
reste — comme la levée (`release_partial`) ; avant : `verified: True`, `swept`
(`test_a_state_naming_our_quarantine_with_the_config_unreadable_is_never_verified`, relecture r1).
**L'oracle ne change pas** (la machine à invariants non touchée ; `test_invariants.py` et
`test_invariant_regressions.py` verts). **La preuve** : `tests/unit/test_reset_verify_by_rules.py` (le cas de
N1222a sous ses trois formes, config, environnement, politique : `swept` seulement les deux paires retirées, la
vérification qui les voit, le geste qui appelle la levée ; un ancien nom non prouvé dit et laissé ; une lecture
refusée jamais `swept` ni vérifiée ; un NSG sans notre tag jamais lu ; aucune recherche dans les autres groupes).
**M6892 retourné** : il lisait notre quarantaine avec un état, ce que VRS2 fait du produit ; son test
(`test_a_gesture_by_rules_reads_no_quarantine_more`) devient
`test_a_gesture_by_rules_reads_the_configured_quarantine_and_lists_no_more` (la lecture du groupe configuré attendue,
une par région, la liste de l'abonnement toujours pas), et M6892 est désormais la moitié que VRS2 garde de la limite
de VRS1 : la liste lue avec un état (`listing=True` quel que soit l'état). **M5368 réancré** : `regional_stateless`
ne dit plus que la liste, et son `return False` devenait le jumeau de M5369 (survivant mesuré) ; il saute désormais
la lecture là où il n'y a pas d'état, son sens d'origine. Ce que SUI6 lui faisait dire de plus (le `return False` vu
par la levée aussi, qui la prend à `regional_stateless` depuis SUI4) reste tenu hors de lui : la levée sans liste
(M3787 de QSB1, M3606 d'INV18) ou listant avec un état (M4398 de QSB1), et ce `return False` ou `return True`
rougissent `test_release_regional_quarantine.py` (mesuré à la fusion : 15 échecs sous `return False`, 6 sous `return True` ; `test_release_away.py` reste vert sous les deux). **Le test de N1222a paramétré** (`same`, `moved`) : depuis
VRS2, dans le groupe configuré, la lecture du groupe trouve aussi la paire de la première carte, et M424, M10019,
M10020 s'y endormaient — la leçon de N1222a ; `moved` (`isolation.quarantine_rg` passé depuis à rg-new, sans NSG de
quarantaine) laisse le balayage des autres cartes seul lecteur de la paire, et les attrape. Mutants
(`scripts/mutants/VRS2.py`) : **M10024** (la lecture sautée pour un état par règles : la limite remise), **M10025**
(un ancien nom non prouvé retiré, sur notre quarantaine lue avec un état), **M10026** (une lecture refusée passée
sous silence quand un état est là : `swept`, `verified: True`) ; 3/3 attrapés ; ceux de VRS1 (M6892 retourné, M5368
réancré), d'INV18, de QSB1, d'ISO24 et de N1222a le restent. **Le coût** : une lecture par nom par région pour chaque
vérification ou reset qui la demande (une VM isolée par règles, ou le groupe déplacé) ; ce NSG présent et nôtre, le
reset liste aussi ses règles (`sweep.py`, deux appels par région ; la vérification les prend de la lecture).

**N1224a (24/12, #2197) : un de nos NSG de quarantaine pris pour l'original d'une carte (I3).** Le run Mutants du
24/12, graine 464251803 à 1000 exemples, sur le code non muté : « I3: release said released, …/rg-app2/…/web is not
back to its design ». Vingt-neuf pas, réduits à la main à six : web, sans NSG à elle, isolée dans notre quarantaine de
son groupe (l'original enregistré : aucun) ; la configuration nomme rg-sec ; ce NSG de quarantaine perd son tag
`managed-by` un moment, et la réaffirmation isole web de nouveau ; le tag revient ; la levée du démontage.
**C'était le produit.** `_get_vm_nic_targets` (`network.py`) lit notre NSG sans son tag comme le NSG propre de la
carte (Q6 : un NSG de ce nom peut être celui du client), et `_quarantine_placement` (`quarantine.py`) l'écrivait comme
original, dans l'état et sur le tag de la quarantaine de rg-sec. Le tag revenu, la levée y remettait la carte, son
balayage la remettait sur elle-même, et disait `released`, l'état effacé : une VM coupée que plus rien ne nommait.
**Ancien** : le même enchaînement donne la même levée fausse sur la v0.2.0, la v0.3.0 et la v0.8.12. L'oracle a raison
et ne change pas. **Correctif** : l'état dit que cette carte est en quarantaine sur ce NSG même, il est donc à nous, et
l'original enregistré tient (`_origin_behind`) ; et tout lecteur de l'original de l'état passe par
`_never_a_quarantine` (la levée et son balayage, la porte, le reset en quarantaine et carte nue, le déblocage), pour un
état qu'une version d'avant a écrit : nos tags disent l'original, sinon il est inconnu et la carte gardée, jamais
`released` (`docs/azure.md`). Figées : `test_n1224a_our_quarantine_without_its_tag_is_never_taken_for_the_original`
(`test_invariant_regressions.py`, la séquence, sans son `recover` qui ne tire rien, et sa réduction, rouges sur
9edf94c57) ; hors de la machine, `test_quarantine_never_an_original.py` (dont Q6 : le NSG du client à notre nom reste
son original). Mutants (`scripts/mutants/N1224a.py`) : **M10093** (le défaut remis à l'isolement), **M10094** à
**M10098** (chacun des cinq lecteurs suit l'état), **M10099** (l'ancienne quarantaine sans `managed-by`, remise),
**M10100** (le NSG du client pris pour le nôtre), **M10101** (illisible prise pour absente), **M10102** (la raison de
l'inconnu perdue) ; 10/10 attrapés.

**N1228a (28/12, #2205) : une règle qu'aucune carte n'a dite partie ne finit pas un épisode acquitté (L1,
l'oracle).** Le run « Invariants (deep) » de `main` du 25/12 (run 51771848603, tranche macOS, graine 652223948, sur
c4b75196f), sur le code non muté : « L1: the block on …/rg-app1/…/web vanished from Azure; the reassertion neither put
it back nor said so ». Quinze pas, réduits à la main à sept : web bloquée sur son sous-réseau et pour elle-même, ses
propres règles restées sur une ancienne adresse, dites par une carte (« no longer blocked on web-nic ») ; la règle de
périmètre, intacte à cette passe, rétrécie au port 22 ; l'opérateur acquitte la carte ; le blocage de batch, sur le même
sous-réseau, réécrit la paire. **C'était l'oracle.** Ce qui manque est ce que la carte disait, rien de plus : la
réaffirmation se tait à raison. `_ack_holds` (L1E) finissait l'épisode sur toute règle partie à l'acquittement et
écrite depuis, sans demander si une carte l'avait dite partie. Le défaut ne se voit que si l'entrée de batch est lue
avant celle de web (l'ordre d'un dossier : macOS) ; sinon web est redite pour une autre raison. Le blob du run le
rejoue sous Linux, cet ordre donné. **Ancien** : les mêmes tests sont rouges sur le produit de la v0.8.12.
**Correctif** (décision de Jonathan du 28/12, `tests/unit/test_invariants.py` seul, le code de Glorfindel inchangé) : le
monde du test garde chaque blocage tel que la dernière passe l'a laissé (`passed_hold`, retenu à l'acquittement :
`acked_passed`) ; une règle intacte à cette passe et intacte maintenant ne finit plus l'épisode. L1 l'exige toujours
pour une règle repartie depuis, pour une règle partie à cette passe, et quand la passe ne dit rien d'elle (jouée sous
une faute, coupée, ou la VM sautée, son verrou tenu). **La limite** : seule la dernière passe avant l'acquittement est
lue, pas le texte de la carte. Une règle dite partie par une carte encore ouverte, revenue, lue intacte à la passe
suivante, repartie avant l'acquittement puis réécrite, ne finit plus l'épisode : elle tient à ce moment-là, et
aucune nouvelle carte n'est exigée (tranché par Jonathan le 28/12). Si elle repart après, L1 en exige une.
**Une passe jouée en même temps qu'une autre opération** (`_race` ; relecture de #2210) est aussi la dernière passe, mais
ce qu'elle a lu, le test ne le sait pas. La lecture d'avant restait telle quelle : une règle partie depuis, dite par la
carte de cette passe, était excusée. Désormais (`_passed_in_a_race`), de ce que la passe d'avant a laissé intact, seul
reste ce que celle-ci n'a pu lire qu'intact : une règle intacte avant et après les deux opérations, que rien n'a écrite
pendant. Rien ne s'y ajoute. Tout vider aurait remis le défaut d'origine : la séquence réduite, deux réaffirmations en
même temps avant que la paire soit rétrécie, retombait sur L1, le code non muté. **La limite de ce côté** : si la passe
ordinaire d'avant a joué sous une faute, a été coupée ou n'a pas eu lieu, rien n'est noté, et la passe en concurrence ne
note rien non plus ; de même pour une règle réécrite pendant elle. L'oracle est alors plus strict que la décision : au
risque d'un faux rouge de nuit, jamais d'un défaut tu.
Figées : `test_n1228a_a_rule_no_card_said_gone_never_ends_an_acknowledged_episode` (la séquence, sa réduction, et
celle-ci avec deux réaffirmations en même temps, dans les deux ordres),
`test_n1228a_the_oracle_lets_off_only_a_rule_intact_at_the_pass_and_now` (l'oracle seul, dans les deux sens, puis une
réaffirmation muette : L1 tombe partout où l'acquittement ne tient plus) et
`test_n1228a_a_pass_in_a_race_leaves_only_what_it_can_only_have_read_intact` (de même après une concurrence). Mutants
(`scripts/mutants/N1228a.py`) : **M10134** (le défaut remis), **M10135** (repartie depuis, excusée), **M10136** (dite
partie, excusée), **M10137** (une passe sous une faute garde la lecture d'avant), **M10138** (une VM sautée lue comme
laissée intacte), **M10139** (une passe en concurrence garde la lecture d'avant telle quelle), **M10141** (elle la vide),
**M10142** (une règle écrite pendant elle, gardée) ; 8/8 attrapés.

**N1228d (28/12, #2208) : l'ancien nom d'une autre carte, dit par la levée, compté comme tu (I3).** Le run Mutants du
26/12, graine 651449843, sur le code non muté : « I3: release said released, …/Db--01 is not back to its design ».
Vingt-neuf pas, réduits à trois : une version antérieure isole Db--01 par règles, les paires de ses deux cartes sur
nsg-subnet sous des noms de 6 hex ; le client donne un autre NSG au sous-réseau de db-nic-1 ; l'état est perdu. Puis la
levée du démontage. **C'était l'oracle.** nsg-subnet gouverne encore db-nic-0 : la levée le lit, y trouve la paire de
db-nic-1, que rien ne prouve à la VM et qui ne s'applique plus à elle, la laisse et la dit une fois avec sa commande
(`older_left`), le verdict `released` : la décision du 07/12 (ISO30, R-C06, réponse A, « une note, pas un échec »).
`_named_leftovers` compte les anciens noms, et `_loose` n'écarte qu'un NSG qui ne gouverne plus aucune carte de la VM.
**Ancien** : la même séquence est rouge sur la v0.8.12 (machine de main) et sur la v0.8.0 (sa machine) ;
avant ISO30 (39a50631c), rouge aussi, et la règle n'était pas dite. **Correctif** (accepté par
Jonathan le 28/12, Glorfindel inchangé) : l'opérateur du test lance la
commande que la levée dit (`_operator_takes_off_the_other_nics_older`, comme `_operator_takes_off_the_older_said` pour
SEC-H), puis I3 juge comme avant. Le message n'est pas cru : seule part une règle que le test sait telle (A0), sous une
marque ancienne d'une carte de la VM qui porte un NSG à elle, sur un NSG qui, sur le faux, ne gouverne plus cette
carte, que l'état d'avant la levée n'enregistre pas, écrite avant la perte de l'état ou par une opération que la faute a
coupée. Une règle sous 128 bits, sur le NSG de sa carte, enregistrée, écrite depuis, ou non dite, fait toujours tomber
I3. Celle d'une carte sans NSG à elle aussi (relecture de #2210) : la levée cherche ses règles sur tous les NSG de
l'abonnement (D80) et rend `release_partial`, jamais une note, que son sous-réseau ait un NSG ou non. Figées :
`test_n1228d_…` (`test_invariant_regressions.py`). Mutants (`scripts/mutants/N1228d.py`) : **M10164** à **M10166** (le
défaut remis, levée du démontage, levée, reset), **M10167** à **M10170** et **M10140** (chacune des cinq règles
laissée passer), **M10171** (l'isolement coupé oublié), **M10172** et **M10173** (le produit ne dit plus la règle) ;
11/11 attrapés.

**N1228b (28/12, #2206) : une allow à un groupe avant le périmètre, lue comme ouvrant la carte (I3).** Le run profond
planifié du 27/12, graine 687766040 à 500 exemples, sur le code non muté : « I3: the reassertion said 192.31.196.7 no
longer blocked on …/rg-edge/…/api (['api-nic']); our perimeter block still cuts it off ». Vingt-quatre pas, réduits à
trois : api, sans NSG à elle, bloquée pour elle-même et sur son sous-réseau, les deux paires sur nsg-edge ; la source
de sa propre `-out` devient un groupe de sécurité d'application où personne n'est, et la règle est retournée en allow
(200), avant la paire de périmètre (210) ; une passe en `human_only`.
**C'était le produit.** `_perimeter_holds` (`perimeter.py`) prenait une allow à un groupe pour une allow qui couvre la
carte, sûrement ; il rendait « no », et la carte disait l'IP plus bloquée. Azure ne l'applique qu'aux membres du
groupe : le périmètre coupait toujours. L'oracle, la machine et le faux Azure ont raison et ne changent pas.
**Ancien** : la séquence est rouge sur la v0.8.12, sa réduction aussi sur la v0.7.5 (ISO5, `a_deny_made_a_group` ;
avant, la machine ne savait pas la tirer) ; la lecture en cause date de RB1, et répond déjà « no » sur la v0.4.6.
**Correctif** : une valeur de plus,
`group`. Tout est lu, mais ce qui passe avant le périmètre ne vaut que pour les membres d'un groupe, que le produit ne
lit pas (décision du 07/12, plus haut) : on ne sait pas. Jamais « no », jamais « holds » non plus, la carte peut en être
membre. Ce que chaque lecteur en fait : la carte rejoint `perimeter_unread` et `perimeter_group` (l'allow, son NSG et
le groupe, par leurs noms : jamais « illisible » d'un périmètre lu), la règle partie reste dite et reposée ; un
périmètre seul rend `None`, jamais `True` ; une carte ajoutée depuis reste reposée, alors qu'un `unknown` (rien de lu)
la laisse. **La limite** : une carte vraiment membre du groupe, ouverte, est dite inconnue. Et la lecture prudente
demeure ailleurs : `_shadowing_rules` (la pose, la carte « contourné ») suppose encore qu'un groupe couvre.
**La première relecture** a trouvé un silence ouvert par le correctif : un périmètre seul rendant `None` pour l'autre
carte de la VM, l'épisode de sa paire remise ne se fermait plus, et la paire ôtée de nouveau n'était plus dite (L1), la
première carte acquittée. `_unknown_in_place` le clôt aussi sur `perimeter_unread`, aucune règle manquante ni illisible
à côté ; le même silence existait avant le lot derrière une allow à une étiquette, clos avec lui. La machine ne l'a pas
trouvé : figé dans `test_the_pair_gone_again_is_said_again`. Bloquer aussi la VM, que la carte conseille, vaut sur une
carte qui a un NSG à elle ; sur le seul NSG du sous-réseau, l'allow du client peut passer avant aussi : la carte le dit.
Figées : `test_n1228b_an_allow_of_a_group_before_the_perimeter_is_never_read_as_opening_the_nic`
(`test_invariant_regressions.py`, la séquence et sa réduction) ; hors de la machine,
`test_perimeter_behind_a_group.py`, dont le monde opposé (la carte membre du groupe, sa sortie ouverte : jamais dite
tenue). Mutants (`scripts/mutants/N1228b.py`) : **M10144** (le défaut), **M10145** (le doute lu « tenue »), **M10146** et
**M10147** (un seul côté de la règle regardé), **M10148** (une allow sûre à côté, oubliée), **M10149** (l'inconnu perdu
derrière un groupe), **M10150** à **M10153** (chacun des quatre lecteurs) ; après la relecture, **M10174** (l'épisode laissé ouvert),
**M10175** à **M10181** (« illisible », ou rien, d'un périmètre lu : la vérification, les trois cartes, la réponse du
blocage), **M10182** (l'inverse, un illisible dit lu), **M10183** (les mêmes règles listées autrement, une autre
carte) ; 20/20 attrapés.

**PRB1 (06/12, #1802) : une règle de probation écrite sous un 429, laissée après sa fin.** La porte de
la release 0.8.0 (run 47708004362, PR de version #1787, sur 28f32ef2) a fait tomber I7 sous Azure,
graine 954205983 : « probation rules of …/rg-edge/…/api left after its end:
['nsg-api-nic/glorfindel-probation-api-api-nic-…'] ». Rejouée par son blob sur `origin/main` 33e4a427,
quatorze pas, réduits à la main à deux : api derrière son NSG à elle, nsg-api-nic (une autorisation SSH
du client depuis `*`), isolée dans notre quarantaine ; puis levée par la CLI, la faute `after-429` sur
la troisième écriture : la règle des ports de la probation atterrit sur nsg-api-nic, et l'appel lève un
429.
**C'était le produit.** `place_probation_rule` (`providers/azure/probation_rule.py`) ne comptait parmi
les écritures à défaire que celles qui avaient répondu. Le retrait de la pose (`_probation_rollback`)
n'enlevait rien et disait `left: []` ; l'état de la probation passait alors le placement dans
`cancelled` (« retirée »), faux ; la levée retenue abandonnait la probation (`abandoned`), et sa fin
ne trouvait plus rien à retirer, `ended`. La règle restait sur le NSG d'une VM vivante, et plus rien ne
la nommait. Elle fermait depuis Internet les ports d'administration de l'adresse d'api-nic, quelle que
soit la carte qui la tiendrait ensuite. L'oracle a raison : I7 veut qu'aucune règle de probation ne
survive à sa fin. **Correctif** : une écriture qui a levé est relue (`_rule_state`). Lue non absente,
présente ou sa lecture en échec aussi, elle est **laissée** sur le NSG et dite laissée (`left`) : l'état
la garde nommée, la levée retenue laisse la probation `suspended`, et sa fin la retire. Les écritures qui
ont répondu suivent le retrait habituel. La sévérité d'I7 ne change pas.
**La relecture (r1) a écarté un premier correctif** qui retirait aussi l'écriture qui a levé. Il tenait
I7, mais la même pose sert à la réaffirmation (`reassert_probation.py`) : une probation active, la VM
hors de sa quarantaine, sa règle disparue (un `terraform apply`), la remise atterrit sous un 429. Retirée,
la règle rouvrait depuis Internet les ports d'administration pendant la probation, alors que 33e4a427 la
laissait, nommée. De même pour une probation suspendue dont la nouvelle levée échoue avant d'écrire : la
règle relue présente est l'ancienne (§6.5 de `levee-probation.md`). Laissée, elle reste posée et nommée.
Figées : `test_prb1_seed_954205983_a_probation_rule_landed_under_a_429_stays_named_and_its_end_takes_it_off`
(`test_invariant_regressions.py`, la séquence de la porte et sa réduction, rouges sur 33e4a427 : la règle
debout, nommée par aucun état), et dans `test_probation_ports.py` :
`test_a_write_that_answered_an_error_is_left_named_when_it_may_stand` (lue présente ; relue en échec ;
jamais atterrie, dite `cancelled` comme avant),
`test_a_rule_put_back_whose_write_answers_429_stays_placed_and_named` (la réaffirmation) et `test_a_suspended_probations_rule_stays_named_when_the_next_lifts_write_fails`. Le
blob passe (DidNotReproduce) ; la machine, graine 954205983 à 500 exemples puis sans graine, passe.
Mutants (`scripts/mutants/PRB1.py`) : **M1976** (l'écriture qui a levé jamais relue : le défaut
remis), **M1977** (laissée seulement lue présente : une lecture en échec la dit `cancelled` debout),
**M1978** (retirée avec les autres : le premier correctif, les ports rouverts à la réaffirmation),
**M1979** (laissée sans être dite laissée : `cancelled` alors qu'elle est debout).

**ACK1 (07/12, #1810) : l'acquittement fusionné sous le verrou de readiness.** Trouvé à la relecture de
SRV1. `readiness.acknowledge` lisait les réserves déjà acquittées hors du verrou, puis écrivait leur
fusion par `_update`, qui prend le verrou pour sa seule lecture-écriture. Deux activations à la fois
fusionnaient chacune dans un ensemble vide : un ensemble perdu. Surtout, un `revoke` (la watch remet la
VM en `human_only`, `config_requests.py`) passé entre la lecture et l'écriture d'un `glorfindel activate`
était écrasé : les codes révoqués réécrits, fusionnés aux nouveaux sous la date et l'auteur de cette
écriture, une VM revenue en `human_only` gardant des réserves acceptées. **Correctif** : la lecture et
l'écriture de la fusion sous `with _locked():`, réentrant (RLK1), comme `record_quarantine_refusal` (ISO36).
**La preuve** : deux courses entre vrais processus dans `tests/unit/test_locks.py`, le premier retenu après
sa première lecture jusqu'au retour du second (`second-done`), une demi-seconde au plus : deux acquittements
de codes différents (`test_two_activations_at_once_keep_both_sets_of_acknowledged_reserves`, les deux
restent) ; un acquittement contre un `revoke`
(`test_a_revoke_beside_an_activation_is_never_written_over_by_the_set_read_before_it` : révoqué, ou
acquitté après le `revoke` en entier, jamais les codes lus avant lui). Rouges toutes deux sans le verrou,
10 fois sur 10, vertes 10 fois sur 10 avec, en `-n 4`. Mutant (`scripts/mutants/ACK1.py`) : **M2050**
(le `with _locked():` d'`acknowledge` en `contextlib.nullcontext()`), attrapé 3/3 ; M3550 et M3551
toujours attrapés.

**ACK1 r2 (07/12, relecture croisée) : la course de bout en bout, et les effacements.** Le verrou
d'`acknowledge` ne tient que sa propre fusion. **B1** : la liste d'attente de la watch exécute jusqu'à quatre
demandes à la fois sans verrou par VM, et `glorfindel activate` aussi écrit le mode puis note les réserves en
deux temps. Une activation (A : le mode écrit, puis ses réserves notées) et un désarmement de la même VM
(B : `human_only` écrit, puis `revoke`) : B entier entre les deux temps d'A laissait l'acquittement sous un
fichier qui dit `human_only` — une activation suivante sans acquittement passait la porte, les réserves
jamais remontrées. **Correctif** : `readiness.acknowledge_while_autonomous`, partagé par les deux chemins,
relit le mode du fichier écrit (`AutonomyConfig.resolve`, comme la watch) sous le verrou de readiness et ne
note rien si la VM y est `human_only` (le reçu ou la CLI le disent). Tous les entrelacements tiennent : B
écrit avant la relecture d'A → rien n'est noté ; après → la note d'A précède le `revoke` de B, qui attend le
verrou. Le fichier de configuration est relu sous un verrou partagé ; rien ne prend le verrou de readiness
sous celui du fichier : aucun ordre de verrous inversé. **P1** : `clear_quarantine_refusal` et `revoke` par
id lisaient hors du verrou avant d'effacer : une fiche ancienne (`web`, sans id, d'avant Q3) migrée
entre-temps vers un homonyme d'un autre groupe faisait créer une fiche vide, le nom devenu ambigu ; leur
lecture et leur effacement sous le même verrou. **La preuve** : `test_a_disarm_beside_an_activation_never_leaves_its_reserves_acknowledged`
(`tests/unit/test_config_queue.py`, deux fils sur de vrais fichiers, A retenue avant sa note jusqu'au retour
de B, ou dedans, le mode lu et le verrou pris, une demi-seconde au plus ; puis une troisième activation sans
acquittement reste retenue par la porte), `test_a_disarm_beside_an_activate_never_leaves_its_reserves_acknowledged`
(`tests/unit/test_cli.py`, le désarmement entre les deux temps d'`activate`), et
`test_an_erase_beside_an_old_records_migration_never_leaves_an_empty_record` (`tests/unit/test_locks.py`,
deux processus) : rouges sur la tête d'avant, vertes 10 fois sur 10 en `-n 4`. Mutants : **M2051**
(`clear_quarantine_refusal` hors verrou), **M2052** (`revoke` par id hors verrou), **M2053** (le mode pas
relu), **M2054** (relu hors verrou), attrapés 3/3. **Limite gardée** : le suivi (`ReadinessTracker` :
`_transition`, `_stand_down`, `_store`) décide encore sur une lecture faite hors du verrou.

**PRB3 (07/12, #1806) : la remise par la réaffirmation retirait la règle qu'elle venait de poser.** Les
limites de la relecture r2 de PRB1. Une probation active, la VM hors de sa quarantaine, deux cartes
chacune derrière son NSG ; la règle des ports disparue des deux (un `terraform apply`), la réaffirmation
la remet. Mesuré sur `origin/main` 25830753c, sur le faux Azure : la remise de la seconde carte échoue
(son écriture lève un 429 avant d'atterrir, ou après ; ou la relecture la dit fausse) et le retrait de la
pose retire **la règle posée sur la première** (un `rule.delete`, deux pour la relecture fausse) : ses
ports d'administration rouverts depuis Internet pendant la probation, sur la carte qui tenait. Et une
règle laissée par une remise refusée (statut `held`) n'était plus jamais relue : disparue ensuite, rien
ne le disait jusqu'à la fin de la probation.
**C'était le produit** : `place_probation_rule` sert à la levée et à la remise, et défaisait de la même
façon. **Correctif** : l'adaptateur lit l'état de probation (`_probation_lifted`, `probation_rule.py`) —
seule une probation `pending` est une levée, la VM dans sa quarantaine : le retrait reste (§7.5 de
`levee-probation.md`) ; ses deux chemins (`human_lift.prepare`, `release_precondition`) l'écrivent ainsi
juste avant de poser. Tout autre statut est une remise — `active`, et aussi un état absent ou illisible
(relecture r1 : lu `== "active"`, un état illisible à cet instant défaisait la remise) : rien de ce qui
est posé n'est retiré, chaque règle dite laissée (`placed, kept`), l'état la garde nommée (`held`) ;
l'alerte nomme le placement qui manque (`<rg>/<nsg>: the rule cannot be written`). Une relecture fausse
laisse toutes les règles écrites, celle relue fausse et les suivantes jamais relues ; une préséance
fausse est dite `displaced` à la passe suivante, une fois. La réaffirmation lit les règles `placed` et `held`
(`_READ`, `reassert_probation.py`) ; la remise refusée pose `alerted_at`, dite une fois. La signature de
l'interface du fournisseur ne change pas (CTR1).
Figées dans `test_probation_ports.py`, rouges sur 25830753c :
`test_a_put_back_on_two_cards_never_takes_off_the_rule_it_placed` (`before-429`, `after-429`,
`read_back`) et `test_a_rule_left_by_a_put_back_refused_is_read_again_and_its_loss_said` ; et
`test_a_put_back_whose_state_cannot_be_read_at_its_rollback_takes_nothing_off` (l'état rendu `unreadable`,
ou absent, à la lecture de `_probation_lifted` : un `rule.delete` sur 8da502ed1, aucun après) ; et
`test_a_lift_on_two_cards_still_takes_off_what_it_wrote_when_the_next_write_fails`, verte avant comme
après : la levée garde son retrait. La machine (`test_invariants.py`, `test_invariants_probation.py`) à
500 exemples passe. Mutants (`scripts/mutants/PRB3.py`) : **M2006** (la remise défaite comme une levée :
le défaut remis), **M2007** (toute pose lue comme une remise : la règle de la première carte laissée par
une levée retenue), **M2008** (une règle `held` jamais relue), **M2009** (la remise refusée sans
`alerted_at` : la même disparition redite), **M2048** (le placement manquant non nommé), **M2049**
(retour à `== "active"` : un état illisible lu comme une levée, la règle de la première carte retirée).
**Ce qui reste** : un épisode `absent` déjà dit ne redit pas la perte plus tard d'une autre règle
laissée (le débit d'une `placed`) ; une règle `held` relue présente garde son statut, et le « held —
why » de la carte reste celui de la remise refusée ; la décision repose sur le statut `pending` de l'état.

**ORPH2 (23/11, #1113) : une ancienne isolation sur un NSG qui ne gouverne rien, dite.** La
relecture d'INV8 (#1105) a mesuré un reste accepté depuis I8F (27/10) : une
isolation d'une version antérieure aux placements, sous les noms fixes, son état perdu ; notre
quarantaine, ses tags perdus ; la carte laissée nue ; l'état perdu de nouveau. La paire de refus
reste sur un NSG qui ne gouverne plus rien. La levée dit `released`, et c'est juste ;
`find_orphan_rules()` rend `[]`, `sweep_vm_rules(dry_run=True)` rend `deleted: []`. L'oracle
d'I8 l'exempte, à raison (`_untraceable` : rien ne relie plus la carte à ce NSG). Mais rien ne
le disait à l'opérateur, et ce NSG remis sur la carte coupe la VM.

**Désormais dit, jamais retiré** (décision de Jonathan, 23/11). La passe des orphelines lit
chaque refus à nom fixe sur la liste des NSG qu'elle partage. Sur un NSG rattaché à aucune carte
ni aucun sous-réseau, elle pose une carte `dormant_isolation` (`glorfindel/dormant_isolations.py`,
`docs/azure.md`). Aucune écriture : le nom seul ne prouve pas à qui sont ces règles (SEC-H). La
carte est dite une fois. Elle se ferme quand les règles ne sont plus sur le NSG ou qu'il est
supprimé, prouvé par sa lecture par son id : un NSG absent de la liste garde sa carte (A0). Le
NSG remis sur une carte ou un sous-réseau, la carte est remplacée par une carte haute qui dit ce
qu'il gouverne, jamais fermée : c'est le moment du dommage. Elle l'est de nouveau quand ce qu'il
gouverne change.

**La preuve** : `tests/unit/test_dormant_isolation.py`, hors de la machine (INV8 travaille sur
`test_invariants.py`). Le monde de la relecture y est rejoué pas à pas sur le faux Azure. La
levée dit `released`, l'orphelin et le reset ne trouvent rien, puis la carte tombe, et aucune
écriture n'a lieu (le journal du faux Azure). Le reste est couvert un cas par test : dite une
fois, acquittée et laissée close, fermée au retrait, fermée sur un 404 seulement, gardée sur une
liste qui omet le NSG, remplacée quand le NSG revient sur la carte, une règle retournée ou un nom
suffixé exclus, un NSG de sous-réseau, la posture quand la réaffirmation ne tourne pas, le
contrat sur les objets du SDK épinglé. Mutants M7206–M7218, tous attrapés par ces tests seuls,
en un tour où rien ne joue au hasard : la passe retirée du balayage, une paire sur un NSG qui
gouverne quelque chose dite dormante, la carte redite à chaque passe, un 403 pris pour une
suppression, la carte fermée quand le NSG gouverne de nouveau, une carte acquittée redite,
l'accès non lu, les sous-réseaux non lus, un NSG d'un autre abonnement lu ici par son nom, la
carte remplacée sans être fermée. La relecture d'ORPH2 en a ajouté trois : la marque oubliée avant la
fermeture de la carte (une fermeture refusée laissait une carte en attente pour toujours), un NSG
illisible sauté en silence, et ce que gouverne le NSG réduit à oui ou non (la carte nommait encore A
quand le NSG était passé à B). La machine n'a pas de propriété neuve : son oracle d'I8 garde
l'exemption de la carte nue, et la carte n'y change rien.

**ORPH2b (24/11, #1126) : les noms suffixés par une VM, dits de même.** Décision de Jonathan :
`glorfindel-isolation-deny-all-<vm>` et `-<vm>-out` sur un NSG qui ne gouverne rien reçoivent la carte
d'ORPH2, qui nomme la VM. La preuve, dans le même fichier : le monde étroit rejoué sous ces noms (la
levée, l'orphelin et le reset muets, une seule voix, rien retiré ni écrit), un NSG de sous-réseau
détaché puis rattaché, les deux familles de noms sur une carte, une règle retirée à la main, un nom
suffixé sur un NSG qui gouverne (au reset de sa VM), la quarantaine vide jamais prise. Mutants
M7219–M7225, attrapés par ces tests seuls : les noms suffixés non lus, tout nom `glorfindel-` pris,
le `-out` gardé dans la VM, les VM tues, la casse, la signature réduite aux noms fixes, la VM absente
de chaque règle. La relecture d'ORPH2b en a ajouté deux (M7263–M7264), sur la lecture du nom de la
VM : le `-out` retiré quel que soit le sens (une VM `…-out` isolée en entrée dite sous un autre nom),
et le nom fixe `-out` lu comme l'isolation d'une VM `out`.

**I11 sous charge (29/10).** Le délai d'un tour (20 s) n'a pas été dépassé : 26 runs de la
machine à 500 séquences en même temps sur 16 cœurs (312 à 647 s chacun, contre une centaine
seul), puis deux harnais à `--jobs 4` en même temps. Rien n'a été relâché : aucune variable
ajoutée, la sévérité de la CI et de la nuit inchangée.

Le plus grave : après une levée qui échoue en partie, une seconde levée lisait les champs de
rétro-compatibilité de l'état comme un ancien format, et supprimait les deny du NSG de
quarantaine **partagé**. Toutes les VMs en quarantaine du même groupe étaient rouvertes. La
machine ne l'a trouvé qu'à 5 000 séquences.

**PRB2 (07/12, #1804) : un deny d'isolation ou de blocage écrit sous un 429, compté.** La relecture de
PRB1 a demandé la même famille ailleurs : l'isolation par règles (`isolation.py`) et le blocage d'une
adresse (`blocks.py`) ne comptaient dans `applied` (ce que leur état partiel nomme) que les denies qui
avaient répondu. **Mesuré d'abord**, sur le faux Azure, la faute de la machine `(k, "after-429")` : la
k-ième écriture atterrit puis lève. Pour k = 1 (une carte à NSG dédié, un NSG de sous-réseau partagé)
et k = 3 (la première écriture de la seconde carte de Db--01), la règle reste sur le NSG ; pour k = 1,
aucun état d'isolation et aucune entrée de blocage ; pour k = 3, l'état nomme la première carte
seulement. **Chaque sortie de l'opérateur la retrouvait par son nom** : la levée (`_sweep_isolation`),
le déblocage (`_sweep_block`, même sans entrée) et le `reset` (`sweep_vm_rules`) la retiraient. **Rien
d'autre** : un blocage d'Internet sans entrée n'expirait jamais (l'expiration et le plafond de BLK1 ne
lisent que les entrées), la console ne voyait ni la VM coupée en entrée ni le blocage, et l'escalade
disait l'isolation échouée, pas partielle.
**Pourquoi la machine ne le voyait pas** : I8 exige un état d'une isolation qui a levé après avoir isolé
une partie de la VM *sans faute jouée* (ISO1) ; une faute jouée l'exempte, faute de pouvoir dire sans
lire le code si l'écriture a atterri (A0). La faute `after-429` le sait pourtant : elle a atterri.
**Correctif, fidèle à PRB1** : l'écriture qui a levé est relue (`landed.py`, `put_counted`) ; non
absente, présente ou sa lecture en échec aussi, la règle est comptée, l'état ou l'entrée l'écrit
`partial`, `PartialActionError` est levée. **Une règle déjà là quand le plan a lu le NSG n'est pas
comptée** : un premier correctif sans cette garde rendait partielle une isolation tenue, réappliquée
puis refusée (la règle lue présente était la sienne), et une isolation partielle n'est plus
réaffirmée — la séquence figée de L1V (`test_an_isolation_left_on_a_former_address_is_said_gone_not_bypassed`)
perdait la carte de sa disparition.
**La relecture (r1) : une remise en place sous un 429.** La réaffirmation remet une règle disparue d'une
tenue (`reassert.py`, `isolate_vm` et `block_suspicious_ip`) : cette règle n'est plus sur le NSG quand le
plan le lit, la garde ne la couvre pas ; atterrie sous un 429, elle était comptée, la tenue entière
écrite `partial`, plus jamais réaffirmée, sa disparition suivante ni remise ni dite. Mesuré par une
séquence figée (tenue, règle retirée, remise sous `after-429`, état entier, passe suivante, seconde
disparition remise ou dite), pour l'isolation et le blocage, la règle entrante à la première ou la
seconde écriture, la sortante à la seconde : **6 cas rouges sur 9ec8ef70**, verts après. Sur main
33e4a427, la remise de l'entrante seule passait (la régression était propre à PRB2), les deux où la
seconde écriture échoue étaient déjà rouges. **Correctif** : seul ce que rien ne nomme encore est
compté — un échec sur la première carte dont les règles comptées sont toutes nommées par l'état sur ce
NSG (`named_already`) laisse l'état entier et lève l'erreur nue. **Limites connues, non corrigées** : un
échec sur une carte suivante, après d'autres écrites, écrit toujours l'état `partial`, comme sur main ;
une écriture refusée avant d'atterrir dont la relecture échoue aussi (un 429, puis un 429 sur la
lecture) est comptée bien qu'absente, le côté sûr.
**La preuve** : `tests/unit/test_landed_rule.py`, rouge sur `origin/main` 33e4a427 (16 cas : l'état ou
l'entrée qui ne nomme pas la règle atterrie, la lecture en échec) ; les sorties (levée, déblocage,
reset) la retirent, vertes avant comme après : elles figent la couverture par le nom ; une écriture
refusée avant d'atterrir ne nomme rien, et une tenue réappliquée, sa première écriture atterrie sur la
règle déjà là puis levée, reste entière (son état perdu : rien d'inventé). La machine à 500 séquences
passe. Mutants (`scripts/mutants/PRB2.py`) : **M1927** (l'écriture qui a levé jamais relue), **M1928**
(comptée seulement lue présente), **M1929** (une règle déjà là comptée comme posée par l'écriture
refusée), **M1909** (une remise que l'état nomme déjà comptée : la tenue écrite `partial`).
**Hors du lot, non mesurés** : l'association du NSG de quarantaine à une carte atterrie sous un 429
(`_quarantine_placement`), et le blocage de périmètre (`_block_ip_subnet`).

## Cadence

```mermaid
flowchart LR
    push["chaque push"] --> ci["ruff, tests unitaires<br/>py3.11, py3.12, macOS<br/>invariants 500 + rejeu"]
    nuit["chaque nuit"] --> inv["invariants 10 000<br/>Azure et AWS<br/>Linux et macOS"]
    inv -. "séquences en échec<br/>gardées dans la base" .-> ci
    jour["chaque jour"] --> can["canary azurerm<br/>sur Azure"]
    lundi["chaque nuit"] --> mut["mutation, 1 000 séquences, 2 tours<br/>rouge : un survivant sans raison<br/>ou un recul du jeu de contrôle"]
    classDef data fill:#e9edf3,stroke:#8a96a8,color:#18212b
    classDef blue fill:#2f6fd6,stroke:#1d4a9a,color:#ffffff
    class push,nuit,jour,lundi data
    class ci,inv,can,mut blue
```

Une séquence trouvée la nuit est rejouée en premier à chaque push jusqu'à sa correction, puis
écrite dans `tests/unit/test_invariant_regressions.py` (Azure) ou
`tests/unit/test_invariant_regressions_aws.py` (AWS).

## Ce qui n'est pas couvert

- **Deux hôtes** : les verrous sont par hôte. Un autre hôte qui écrit la carte juste après
  Glorfindel est modélisé (A0) ; deux Glorfindel complets sur deux machines ne le sont pas. Deux
  états séparés le sont à la main, sur une seule séquence (I8S, figée ; le déblocage, ISU) : la
  machine n'a qu'un répertoire d'état.
- **VM supprimée et état perdu** : les règles qu'une isolation par règles a laissées sur un
  NSG partagé se retrouvent par l'empreinte de leur nom et sont retirées quand elles coupent une
  VM vivante en `non_disruptive` ou plus (A3) ; la VM reste coupée jusqu'au passage suivant de la
  watch (une minute), ou, en `human_only`, jusqu'à ce qu'un humain agisse. Tant qu'un état de la
  VM (isolation, blocage) nomme encore la carte, sa levée les cherche sur tous les NSG (I7S),
  sous leurs seuls noms actuels à empreinte (ni ceux d'avant L24 ni ceux suffixés par la VM : I2) ;
  un NSG que l'identité ne lit plus manque à cette liste sans erreur (hypothèse I1S). Une liste des cartes
  partielle (droits de lecture), des VNets qui se recouvrent et une carte recréée sous une VM
  vivante ne sont pas dans la machine : des tests unitaires couvrent les gardes
  (`test_orphan_sweep.py`). La garde « liste partielle » lit aussi, depuis ISO7a (#1690, R-C02),
  les cartes de chaque sous-réseau derrière un NSG de subnet, sur le sous-réseau : une carte de
  l'autre VNet absente de la liste, ou un sous-réseau illisible, et la règle reste, dite
  (`test_fallback_said.py`, M199) ; une carte d'un groupe identique (VMSS), que la liste ne rend
  jamais et que Glorfindel n'isole jamais, hors de la comparaison (M251). Ce que le repli par
  règles ne couvre pas (une carte qui fait
  suivre le trafic, des ip-configs dans deux sous-réseaux, `VirtualNetwork` hors RFC 1918, la même
  adresse dans un autre VNet) est dit par la vérification et l'isolement (ISO7a, M321, M322,
  M195–M198 ; la même adresse lue après l'écriture du refus, M252) ; le faux Azure sait ces mondes,
  la machine ne les tire pas encore.
- **Couches au-dessus du NSG** : règles d'administration d'Azure Virtual Network Manager,
  routes, pare-feu. Elles peuvent contourner une isolation et ne sont pas encore lues.
- **Hypothèses du faux Azure** non mesurées : le code d'erreur d'un NSG d'une autre région,
  le refus de supprimer un NSG attaché, Run Command shell refusé sous Windows, et (I1S) une
  liste des NSG de l'abonnement qui omet sans erreur un NSG que l'identité ne peut plus lire,
  un `get` de ce NSG refusé (403) ; (ISU) l'association d'un NSG supprimé à une carte refusée
  (`InvalidResourceReference`, 400) plutôt qu'acceptée.
- **L'exemption d'une carte nue (I8F)** : elle vaut si le test a perdu l'état après la dernière
  fois qu'il a vu un état tenir la carte en quarantaine *pendant qu'elle était nue*. Un état qui
  l'a tenue après la perte, mais pas nue, puis que le code abandonne, laisse l'exemption à une
  carte que quelqu'un détache ensuite. Aucun mutant naturel ne l'exploite ; le journal ne dit
  pas mieux sans lire l'état comme le code l'a laissé (A0). Pour I3 depuis I3F, une carte nue que le test a vue tenue
  en quarantaine **sans original** par un état, depuis la dernière perte de cet état, ne gagne plus
  l'exemption (`_held_unknown`) : cela lit l'absence d'original dans l'état, mais ne rend l'oracle
  que plus strict — un code qui perd un original connu n'y gagne rien, un code qui en écrit un faux
  est jugé comme avant. **Depuis INV8 (23/11), elle s'élargit et lit une marque du code (A0)** : un
  placement qui dit « aucun NSG » (`original_nsg_id: None`) d'une carte que le journal a vue entrer nue
  dans la quarantaine ne compte plus parmi les états qui l'ont tenue nue (`_went_in_bare`). Ce qu'elle
  ne cache pas, d'après la mesure de la relecture : un « aucun » écrit sur un inconnu, la carte entrée
  depuis son NSG (M7172, le journal le dément) ; un original que l'état connaît, lu « aucun » à la
  réisolation (M7174, C′) — l'état jamais perdu par le test, la carte n'est pas intraçable. C′ ne
  tombait pourtant ni par les séquences figées, ni par la machine à 60 que sur une graine sur trois :
  il l'est maintenant par le monde X figé. Ce qu'elle laisse passer, voulu : une carte entrée nue après
  la perte, dont l'« aucun » est tout ce que Glorfindel pouvait savoir. Le reste de ce monde-là (une
  ancienne isolation à noms fixes sur un NSG rattaché à rien, que rien ne dit) est ouvert : `docs/azure.md`.
- **Le monde simulé AWS** (MC1) : rien n'y est mesuré. Ses seize hypothèses attendent le banc AWS
  (MC2), et la cohérence à terme des lectures d'EC2 n'est pas modélisée ([`monde-aws.md`](monde-aws.md)).
