# La levée après un restore : seule et en probation, sauf porte prouvée ouverte (LEV1, #690) — conception

_Conception — 10/11 (LEV1, #690), corrigée après trois relectures en Opus 5.5 (10/11) — statut :
**toutes les questions tranchées ; les faits posés (LEV2, 10/11) et mesurés au banc (12/11) ; la règle
en code (LEV3, 02/12) ; la probation en code (LEV4, 04/12) ; ce que voit l'humain (LEV5, 05/12) ;
l'exercice « comme un incident réel » en code (LEV6, 05/12)**. Les décisions de Jonathan sont dans
l'issue, et ce sont ses commentaires qui
font foi ; elles sont reprises ci-dessous. Jonathan a tranché le 10/11 chaque question du §15 : Q1, Q11
et Q13 d'abord, puis toutes les autres selon l'option recommandée. Le 02/12, il a tranché les deux
questions que la mesure du 12/11 laissait : le 400 de PIM (§4.4) et le refus `Conflict` d'un accès au
disque (§4.1). Les lots de code (§12) partent de ces décisions._

> **Ce que LEV5 a posé (05/12, #1655)** — ce que voit l'humain de la levée et de la probation :
> - **la porte telle que le serveur la lit** (`glorfindel/lift_door.py`) : la watch note sa dernière lecture
>   de la porte à côté du job qu'elle juge (`recoveries.json`, `door_read` : le verdict, ses premières
>   raisons, l'heure) ; une lecture d'avant l'isolement en cours n'est jamais lue ; une carte
>   `lift_door_open` sans lecture notée se lit `unreadable`, jamais `closed` ; aucune lecture et aucune
>   carte : `not_read` (une levée qui juge un restore lit la porte à son geste ; sans restore jugé, elle suit
>   cette lecture, et `not_read` se lève en un clic ; son texte : LEV5b, ci-dessous) ;
> - **la confirmation liée à l'état de la porte** (Codex 9) : une porte `open` ou `unreadable` ne se lève
>   jamais en un clic. La console ouvre la confirmation depuis `GET /api/lift/<vm>` (l'état que le serveur a
>   lu, jamais un de la page) ; l'humain tape cet état, la levée le rapporte (`?door=`), et les routes
>   `release` et `revert` refusent avant tout geste et avant la file une levée qui ne le porte pas, ou plus
>   (`door_refused`, la raison du serveur dite). **Par aucun chemin** (relecture r1) : la porte qui compte
>   est celle que la levée lit à son geste (`human_lift.door_of`, la règle de LEV3) ; si le plan n'en a pas
>   lu (aucun restore, un restore en cours ou illisible), celle du serveur (`lift_door.state`) ; une retenue
>   des cas 1 à 3 ne l'empêche plus (LEV5c, ci-dessous). **Une règle
>   qui n'a pas pu être lue au geste** (un restore lu et terminé, `lift_facts.judge` qui lève, ou sa
>   configuration illisible : LEV5b) est une porte `unreadable`, sa raison dite (le type de l'erreur seul) —
>   jamais un repli sur une lecture plus ancienne (relecture r2). Entre le plan et le geste, sous le verrou de la VM, `engage` compare aussi la porte lue :
>   une porte qui change sous un verdict inchangé ne lève rien (`PlanChanged`). Une seule fonction,
>   `human_lift.door_refused`, juge la CLI et la file :
>   - **la file signée (FS1)** : la demande porte l'état confirmé dans un champ optionnel et signé, `door`,
>     dit seulement par une levée (`release_isolation`, `reset`) ; la watch, après `plan`, refuse
>     (`guard`, la raison dans le reçu, rien de levé) une levée dont la porte lit `open` ou `unreadable`
>     sans cet état exact. Avec une carte, la garde `approval_door` lit en plus la porte du serveur à
>     l'approbation ; le Revert du bot ne porte jamais d'état : sur une telle porte, il ne lève rien
>     (et le bot n'en montre pas le bouton) ;
>   - **la CLI** : `glorfindel release --yes`, `glorfindel reset --yes` (son alias caché `revert` aussi)
>     et `glorfindel reset --from-azure --yes` refusent sans `--door <état>` ; sans `--yes`, la question
>     dit la porte. `glorfindel list` n'offre `--yes` que là où la levée passerait : sur une porte `open`
>     ou `unreadable`, il dit `glorfindel door`, puis la commande sans `--yes`. Les commandes du bot sont
>     `glorfindel door` puis `glorfindel release` sans `--yes` ;
> - **Verify comme bouton** (§4.6) : sur une carte `lift_door_open`, `POST /api/lift/verify/<id>` écrit la
>   demande sur la carte ; la watch (`_door_checks`, toutes les 5 boucles) lance tout de suite sa passe des
>   restores, une fois par demande, qui relit la porte par **le même calcul** (`lift_facts.judge`) et note
>   sa lecture sur la carte (`door_read`, la demande effacée). Rien n'est levé ; le mode lecture seule
>   laisse le bouton (comme le Verify d'IR1a) ;
> - **les boutons** : « Lift into probation » (la confirmation ci-dessus), « Keep in quarantine » (une garde
>   seulement, `hold_lift` : la watch ne lève jamais seule la VM tant qu'elle tient ; la levée d'un humain
>   passe, avec un avertissement, et la retenue reste), « Release hold » (le nom de la VM tapé) ; les boutons d'écriture grisés en
>   lecture seule (`_WRITE_HANDLERS`) ; `/api/action/hold_lift` attend le verrou aussi longtemps qu'un
>   geste (`writer_wait_s() + 60`) ;
> - **la probation dite** (`glorfindel/probation_view.py`) : `PROBATION · until <fin> · ce qui la suspend ou
>   la finit` dans `glorfindel list` (une VM levée, plus isolée, reste listée), dans `/api/state` (un état
>   `probation` sur sa tuile) et dans le bot ; la carte `probation_started` (information, fermée aussitôt)
>   à la confirmation de la probation, par la watch ou par un humain ;
> - **`lift_human` en lecture seule** : la console dit si la VM est marquée, et ce qui manque (aucune
>   opération de la configuration dans la console ne le porte encore, §11) ;
> - **`/api/state`** lit les reprises (`recoveries.json`) et les cartes en attente une fois par relève, pour
>   toutes les portes (`lift_door.read_once`) ;
> - **les preuves** : `tests/unit/test_lift_door.py`, `tests/unit/test_lift_door_queue.py` (la file),
>   `tests/unit/test_lift_view.py` (les fonctions de la page exécutées telles quelles) ; M9927–M9940,
>   M9963–M9968, M9971–M9972.
>
> **Ce que LEV5b a posé (05/12, #1662)** — trois limites de la relecture r3 de LEV5 :
> - **une configuration illisible au geste est une porte illisible** : la règle tient alors toute levée (une
>   retenue « config », cas 3) et n'atteint jamais la porte ; le plan de la levée (`human_lift._judged`) rend
>   `door: unreadable`, sa raison dite sans le texte de l'erreur (`CONFIG_UNREAD`), jamais la porte du serveur
>   (`not_read`, `closed`). La configuration est lue une fois, et la règle juge avec cette lecture
>   (`lift_facts.judge(cfg=…)`). Par tous les chemins : la CLI (`release`, `reset`, `revert`,
>   `reset --from-azure`) et la file (`_do_release_isolation`, `_do_reset`) refusent un clic, et la levée
>   passe avec la porte confirmée (`--door unreadable`, `door: "unreadable"`). Les retenues lisibles des cas
>   1 à 3 (`lift_human` par un motif, une retenue posée, une détection après le restore) gardaient leur
>   comportement : la porte n'était pas lue, celle du serveur comptait (question Q5, tranchée le 07/12 :
>   LEV5c, ci-dessous) ;
> - **le texte de `not_read`** (`lift_door.NOT_READ_SAID`, la console et le bot) dit ce qui est vrai dans
>   chacun de ses cas : la watch lit la porte quand elle juge un restore terminé de la VM, la marge du journal
>   passée et la configuration de la levée lue ; d'ici là, une levée ne la lit qu'après un restore lu et
>   terminé (LEV5c a retiré « rien ne tenant la VM » : une retenue ne laisse plus la porte non lue) ;
> - **le refus dit l'issue** : dès que la porte relue au geste diffère de celle du serveur (celle que la
>   console confirme), confirmée ou non (sur `closed` et `not_read`, la console n'envoie aucune porte), le
>   refus dit, dans la CLI et dans le reçu de la file, « confirm the door read now with glorfindel's CLI
>   (--door unreadable) » (`human_lift.AGAIN`) ; la configuration illisible, il ajoute « or repair the
>   lift's configuration (glorfindel-config.yaml), for the rule to read the door » (`AGAIN_CONFIG`) ; sinon,
>   Verify, seulement sur une carte `lift_door_open` en attente (`AGAIN_VERIFY`). La confirmation rouverte
>   redonnerait la lecture de la watch. Sur la porte du serveur elle-même, les mots de l'appelant restent ;
> - **les preuves** : `tests/unit/test_lift_door_config.py` ; M9977–M9982, M9985–M9986 (relecture r1).
>
> **Ce que LEV5c a posé (07/12, #1826)** — la question Q5 de LEV5b, tranchée par Jonathan le 07/12 :
> **A, « Lire la porte »** (la recommandation). Une VM retenue avant la porte — cas 1 (la neutralisation non
> prouvée), cas 2 (une détection après le restore), cas 3 (une retenue posée, `lift_human`) — a sa porte lue
> quand même :
> - **la règle lit la porte au-delà de la retenue** (`lift_facts.judge`) : le verdict reste la retenue
>   (elle dit qui lève : un humain), la porte lue est rendue à côté (`seen["door"]`) ; rien n'est lu après
>   elle (ni les ports de la probation, ni la réinfection : la retenue a déjà donné le verdict). La
>   configuration de la levée illisible, aucune porte n'est lue (LEV5b : au geste, elle est `unreadable`) ;
> - **la watch la note** : à chaque passe pour les cas 2 et 3, par son calcul habituel ; pour le cas 1, une
>   fois, à la passe qui émet le signal, par `recovery_watch._held_door` (la règle relue avec la raison de
>   la retenue ; le signal émis, la watch ne relit plus ce job) ; la lecture est notée comme
>   toute autre (`door_read`, `_note_door`), donc la console (`GET /api/lift/<vm>`) et le bot la montrent.
>   **Aucune levée autonome ne change** : le verdict, la carte (`release_hold`, `lift_signal_after_restore`,
>   `lift_human`) et le signal du cas 1 sont ceux d'avant ; une porte `closed` ne lève rien seule ;
> - **la levée d'un humain la lit à son geste** (`human_lift._judged`) : le plan rend la porte lue, la
>   retenue gardée, et le dit (« the door, read past the hold, reads … ») ; `open` ou `unreadable`, la
>   confirmation de la porte est exigée par tous les chemins (`--door`, le champ `door` de la demande
>   signée), jamais un clic ; `closed`, la levée comme avant (la retenue posée reste, l'avertissement dit) ;
> - **les textes `not_read`** ne restent que là où la porte ne peut pas être lue : aucun restore, un restore
>   en cours ou illisible, la marge du journal non passée, la configuration non lue ;
> - **les preuves** : `tests/unit/test_lift_door_held.py` (la watch sur le faux Azure, le plan réel, la CLI,
>   la file), `tests/unit/test_lift_door_config.py` ; M2530–M2533.
>
> **Limites, écrites** : la console confirme avec la dernière lecture de la watch, la levée relit la porte
> à son geste (la CLI comme la file) : si elles divergent, la levée refuse, la raison et l'issue dites
> (LEV5b) : la confirmation rouverte redonne la lecture de la watch ; il faut confirmer l'état relu par la
> CLI (`--door`), ou que la watch relise la porte (Verify, sur une carte `lift_door_open`, si sa passe
> atteint la porte). La configuration illisible, la watch, qui lit la même configuration, retient avant la
> porte et ne la relit jamais : seule la CLI (`--door unreadable`) ou la configuration réparée débloque.
> Sans restore jugé (aucun restore, un restore illisible ou en cours), la levée ne lit pas la porte à son geste : elle suit la dernière lecture de la watch, et une
> porte `not_read` se lève en un clic (un faux positif sans restore doit rester levable). Une règle illisible
> au geste, ou sa configuration, elle, est une porte `unreadable` (ci-dessus, LEV5 r2 et LEV5b).
> Une VM retenue des cas 2 et 3 a sa porte relue à chaque passe de la watch (LEV5c) : le journal d'activité
> et les droits lus comme pour une carte `lift_door_open`, tant que la retenue tient — un coût de lectures
> d'Azure, aucune écriture. Celle du cas 1 est lue à la passe qui émet le signal, puis plus (le job émis
> n'est plus jugé) : la console montre cette lecture, et la levée d'un humain relit la porte à son geste.
> D'autres textes proposent encore `release --yes` sans regarder la porte (les cartes de `recovery_watch`,
> celles de la réaffirmation, `glorfindel.js`, l'agent, le bot) : la CLI les refuse, la raison dite. Verify reste sans réponse tant que la passe ne juge pas la porte (verdict `WAIT` avant la marge
> du journal) : la page le dit après une minute. Un Verify répété relance la passe des restores, avec ses
> lectures d'Azure, une fois par demande (comme le Verify d'IR1a). Une VM seulement en probation (levée,
> plus isolée ni bloquée) est dite dans `glorfindel list`, `/api/state` et le bot, mais n'est pas dessinée
> sur le ciel de la console. C3 (reporter une levée humaine jusqu'à la marge) n'est pas fait. Une demande
> refusée par la porte laisse sa carte en attente, sans note sur la carte : le reçu dit la raison.

> **Ce que LEV4 a posé (04/12, #690)** — la probation, de la règle des ports à sa fin :
> - **la règle des ports** (§7) : `glorfindel/providers/azure/probation_ports.py` la place par le contenu des
>   règles, sans appel (après chaque allow étroite qui atteint un port d'administration, au plus un /24 ou un
>   /64, Q10 ; avant la première allow large ; une allow large avant une étroite retient la levée, cas 7) ;
>   `probation_rule.py` la pose sur le NSG que la levée rendra à la carte (celui du tag sous la quarantaine)
>   ou sur celui du sous-réseau, la relit, la retire si la relecture échoue. Ses placements sont écrits dans
>   l'état **avant** la règle. Sans allow étroite, elle peut tomber à la priorité 100 : l'isolement choisit
>   des priorités libres, aucun conflit, mais c'est écrit ;
> - **reconnue partout** (§7.3) : `recorded_targets` d'AL1 (et `_note_written` pour une écriture tombée
>   avant la passe), `_TURNED_NAMES`, les préfixes et les noms vivants du balayage des orphelines (un état
>   illisible : aucune n'est orpheline), `glorfindel reset`, la capacité `network_rules` (`start_probation`,
>   `end_probation`). **Écart au §7.3** : `glorfindel reset` garde la règle d'une probation vivante (la fin
>   la retire) et ne retire que celle qu'aucun état ne nomme ; après un reset, une probation `suspended`
>   reste, sa règle aussi, et ne finit jamais seule : la sortie du reset le dit, avec
>   `glorfindel probation end <vm>` (LEV4 r1). Au balayage des orphelines, une probation ne tient que sa
>   propre règle de ports, jamais une autre règle qui coupe sa VM (le blocage d'une carte supprimée sur son
>   adresse réutilisée : U1, BLK2b4c, `sweep.py` `_held_vms(probation=…)`) ;
> - **une levée retenue après la préparation** (LEV4 r1) : l'état `pending` repasse `suspended` s'il nomme
>   une règle encore posée ou suit une réisolation (la VM reste en quarantaine : jamais lue vivante) ; une
>   règle écrite puis retirée par le retour arrière reste nommée sous `cancelled` (horodatée) jusqu'à la
>   fenêtre d'AL1 (`WRITTEN_KEEP_S`, 2 h) — la CLI, un autre processus, n'en garde aucune mémoire —, l'état
>   `abandoned` (pas une probation) effacé ensuite par la passe de réaffirmation. La fin à blanc
>   (`dry_run`) n'écrit rien, pas même `ending` ;
> - **la réaffirmation** (`glorfindel/reassert_probation.py`, branchée dans `reassert`) : lue comme un
>   blocage, sous le verrou de la VM ; en place, `verified_at` ; disparue, reposée **une fois** hors de
>   `human_only` (`ports_reasserted`), puis une alerte seule, dite une fois (`ports_rule.alerted_at`) ;
>   en place mais **déplacée** (`displaced` : sa préséance relue par `holds` avec les sources étroites que la
>   chaîne admet au moment de la passe — une allow large posée avant elle, une source étroite passée après
>   elle, LEV4 r1 ; et chaque carte de la VM relue telle qu'elle est — une adresse changée ou ajoutée que la
>   règle ne vise pas, une carte passée dans un autre sous-réseau ou sous un autre NSG qui ne porte plus son
>   placement, une carte ajoutée qu'Internet atteint sur un port d'administration sans règle, LEV4 r2), une
>   alerte, dite une fois (`ports_rule.displaced_at`), jamais reposée ni déplacée ; elle nomme l'ancienne
>   adresse d'une carte et la VM qui la tient, relues à chaque passe et redites pour un fait nouveau
>   seulement (`displaced`, `displaced_said`), et la ligne de la probation ne dit plus « closed » (INV6b ; une
>   règle **partie**, son alerte posée, s'y dit encore « closed » : une suite à coder) ;
>   une probation `suspended`, ou dont la VM a été réisolée, est relue aussi, jamais écrite sur le cloud (son
>   état local note ce qui est dit ; INV6b) ;
>   illisible, dite, rien d'écrit ;
> - **la réisolation par le code** (§6.3) : `glorfindel/probation_decision.py`, en tête de `decide`, garde par
>   garde, sans enquête, sans modèle ni mémoire (`decided_by: probation`, écarté de `store_cycle`). Le seuil :
>   la fin du job ou la création du disque OS restauré, la plus tôt. Le plan de contrôle : une carte
>   `probation_signal` seulement s'il est attribué à la VM. **Écart au §6.3** : la carte par VM est
>   `assets.probation_card` (des motifs de noms, comme `assets.lift_human`), pas `probation.on_signal` ;
> - **suspendue** par tout isolement de la VM (`probation_decision.isolated`, aussi après la file et un geste
>   humain) ; une VM isolée par un autre chemin se lit suspendue (`reisolated`) : jamais finie par son
>   horloge. La carte `probation_reisolated` nomme les disques d'origine ;
> - **la fin** (§6.4) : la passe de la watch (`glorfindel/watch/probation_tasks.py`, son propre fil), puis
>   `glorfindel probation status | end | extend` ; l'intention `ending` d'abord, la règle retirée et relue
>   absente, l'état vidé ; un retrait en échec garde l'état. La carte `probation_ended` se ferme seule ;
> - **la réinfection** (§6.5) : le restore suivant remonte avant l'incident d'origine
>   (`probation.incident_origin`) ; une levée sans restore d'une VM suspendue reprend la probation ;
> - **la surveillance renforcée** (§6.2) : `assets: [probation]` et `probation_query` dans le RulePoller
>   (`glorfindel/rule_probation.py`), la cadence inchangée ; un état illisible fait tourner la variante sur
>   toutes les VM et garde la requête de base ;
> - **les preuves** : LV2, LV4 à LV9 dans `tests/unit/test_invariants_probation.py` (la machine de levée
>   prolongée, qui change aussi l'adresse ou le sous-réseau de la carte, ou en ajoute une, LEV4 r2), le faux
>   Azure qui évalue comme Azure ; M5961–M5980, M9588–M9590, M9396–M9397, M9591–M9593.
>
> **Ce qui reste** : aucune règle livrée ne porte encore `assets: [probation]` ni `probation_query` (une
> mesure au banc d'abord, et le `base_sha256` de WL1 bouge) ; une probation dont la règle n'était pas
> nécessaire à la levée (`not_needed`) n'est plus relue : une carte ouverte depuis à Internet n'y est pas
> dite par la réaffirmation (le geste sur le NSG reste un signal du plan de contrôle, donc une carte) ; une
> carte retirée de la VM pendant la probation se lit `unknown` (une ligne `unreadable` à chaque passe, rien
> d'écrit) ; la relecture de la porte pendant la probation ; l'exercice au banc (LEV7, H8 sur gondolin).

> **Ce que LEV3 a posé (02/12, #690)** — la règle, sur tous les chemins ; la probation n'est encore qu'un état :
> - `glorfindel/response/lift.py`, neutre : les cas 1 à 8 dans l'ordre (6 et 7 attendent LEV4), aucun verdict
>   avant la fin du job plus `lift.log_settle_s` ; la porte (`door_verdict`) et l'exercice (`exercise_proof`) ;
> - l'adaptateur : qui n'est pas un tiers, pour ce geste (`door_excuse.py`, §4.2) ; le 400 de PIM ; la zone
>   notée à l'isolement (`zone_at_isolation`) ;
> - la watch (`recovery_watch`) applique la règle, note le verdict dans `recoveries.json` à côté du signal ; la
>   précondition (`glorfindel/release_precondition.py`, sortie d'`agent.py`) le relit ; la porte relue à
>   chaque passe, `lift.settle_s` avant la levée ;
> - `glorfindel release`, la console et la file lisent elles-mêmes le restore (`glorfindel/human_lift.py`) ;
>   `restore --wait` ne lève plus ; `hold_lift` et `clear_lift_hold` dans la file, `lift_holds.json`,
>   `glorfindel lift-hold` ; `assets.lift_human` (l'ancien `autonomy.lift_human` : depuis PRI2a, la section
>   s'appelle `assets:`, les deux formats l'acceptent) et la section `lift:` ;
> - **la relecture 1 (02/12, Opus 5.5 et Codex)** : l'identité d'Orodruin n'est excusée que dans la fenêtre qui
>   couvre l'incident, en zone prudente `bench` ou `twin` ; ailleurs, un tiers, ses droits lus. Le verdict
>   noté est lié à la VM, à la génération d'isolement et au job ; la précondition et le geste
>   (`execute_action`, `before_release`) relisent la retenue, `lift_human`, la détection d'après le restore
>   et l'isolement. La probation est préparée avant le premier geste réseau, confirmée après ; un échec de
>   préparation laisse la VM isolée. `reset --from-azure` passe par la règle. Tout ce qui est ambigu
>   (`isolated_at` illisible, réponse du coffre sans job, un coffre noté par `restore --vault`) donne la
>   probation. Le NSG que la levée rétablit et les IP publiques entrent dans la porte. Seule la dernière Run
>   Command du principal qui restaure est excusée. Reste ouvert : la porte n'est pas relue au geste (seules
>   les gardes locales le sont ; fait au tour 3), et la confirmation dans la console liée à l'état de la
>   porte (faite par LEV5) ;
> - **le tour 3 (02/12)** : une levée retenue au geste est une carte `release_hold` qui garde sa raison et
>   ne s'approuve pas en un clic (action `review_recovery`), et la watch rejuge le job à sa passe suivante.
>   Au geste, sous le verrou de la VM (`_vm_lock`, celui de toute écriture, isolements compris) : le
>   verdict lu une fois, ses gardes et **la porte relues par la même règle** (droits, activité, zone ; une
>   lecture de la porte, 10 à 40 GET d'ARM par levée) ; une divergence retient. La levée humaine s'engage
>   sous le même verrou, sur l'isolement de son plan. `reset --from-azure` applique le plan typé montré
>   (`lifts`), ou s'arrête. Le registre des coffres est sérialisé et jamais évincé ; une note qui échoue
>   refuse un restore hors du coffre configuré ; un job que le coffre ne date pas est ambigu. La porte et
>   la levée partagent le plan des origines (le tag compris). **Limites connues, écrites** :
>   - **le tour 4** (même jour) : les gardes locales sont relues une seconde fois après la porte, juste
>     avant la probation et l'appel réseau, sous le verrou de la VM ; une retenue prend d'abord ce même
>     verrou (`lift_holds.set_hold`) : elle s'écrit avant le geste ou après lui, jamais entre les deux. Une
>     détection notée pendant la relecture de la porte est vue par la seconde lecture ; il reste la fenêtre
>     de quelques millisecondes entre elle et l'appel réseau (le RulePoller ne prend pas ce verrou). Au geste,
>     le job courant et la neutralisation (REC1b) sont relus : un autre job, un job que le coffre ne date pas
>     (même à côté d'un job daté) ou une neutralisation qui ne tient plus retiennent. Une porte revue ouverte
>     au geste, ou un geste nouveau pendant l'attente, fait repartir `lift.settle_s`. La levée humaine
>     revalide son plan sous le verrou (un restore soumis d'ici, un autre job : `PlanChanged`, une
>     nouvelle confirmation), et aussi quand la règle demande maintenant une probation que le plan montré ne
>     disait pas, ou un autre verdict (relecture Opus du tour 4). Le délai d'acquisition du verrou est le seul
>     pris pour une retenue. Deux limites de la retenue, écrites : la route synchrone de la console
>     (`/api/action/hold_lift`) attend la commande 60 s alors qu'un geste peut tenir le verrou jusqu'à 900 s
>     (la retenue n'est alors pas écrite, la console dit une erreur sans sa raison ; alignée par LEV5 : la
>     route attend `writer_wait_s() + 60`) ; une
>     retenue qui attend le verrou derrière un geste qui lève s'écrit après la levée et dit « held » (aucune
>     levée de trop : le geste est passé avant ; le message est trompeur) ;
>   - **le cadre** : une seule watch par client, donc un seul hôte qui écrit (Imladris, anciennement H0). Restent écrits :
>     T3-2, une isolation posée par un second hôte entre l'aperçu et le balayage de `reset --from-azure`, et
>     deux NSG de même nom dans des groupes différents, que les libellés du balayage ne distinguent pas (la
>     comparaison par l'ID ARM complet demande de changer les libellés du balayage : hors de ce lot) ; T3-3,
>     un restore noté sur un autre hôte ; T3-5, une NIC absente des placements après une réponse d'écriture
>     perdue, dont le balayage remettrait le NSG du tag sans que la porte le lise ;
>   - C1 : une probation `pending` laissée par un arrêt entre la levée et sa confirmation n'est pas
>     réconciliée activement : elle se lit comme une probation, et la levée suivante la confirme ; son
>     échéance part de la préparation ; l'écriture n'est pas `fsync` ;
>   - C2 : la porte choisit elle-même la Run Command de neutralisation (la dernière réussie du principal
>     qui restaure), sans l'identifiant de l'opération que REC1b a prouvée ;
>   - C3 : une levée humaine avant la marge du journal reste possible, en probation, la porte lue telle
>     quelle et dite ; la reporter jusqu'à la marge relevait de la confirmation de LEV5, qui ne
>     le fait pas : la confirmation dit la porte lue, la levée reste possible en probation ;
>   - C4 : une détection non notée faute d'écriture n'est retenue qu'en mémoire du processus de la watch ;
>   - C5 : une activité nouvelle d'un acteur sans droit ne relance pas le délai de la porte (elle ne
>     l'ouvre pas) ;
>   - C6 : la machine passe par `gesture`, le point d'entrée de production, mais pas par le graphe entier,
>     et ne joue pas l'arrêt entre la préparation et la confirmation ;
>   - B5 : un restore lancé d'un autre hôte, sur un coffre qui n'est pas celui de la configuration, n'est
>     pas noté ici : la levée humaine y lit « aucun restore » ;
>   - B6 : les cartes nues ou absentes des placements, que le balayage remet par le tag, ne sont pas lues
>     par la porte ;
>   - Codex 9 : la confirmation dans la console et le bot liée à l'état de la porte — faite par LEV5 ;
> - **la relecture de la retenue depuis le poste** (§3.4, laissée à LEV3) : aucune lecture n'est publiée.
>   Le poste ne relit pas la retenue d'Imladris, et le dit. `--keep-isolated` pose une retenue pour la watch
>   de son hôte, quand celle-ci tient l'isolement ;
> - **ce qui reste** : la relecture de la porte pendant la probation (la limite que LEV4 a écrite) ; la
>   mesure au banc (LEV7) : l'identité de Glorfindel n'est excusée que sur les cibles que son état nomme
>   maintenant, et ses écritures d'une isolation déjà levée dans la fenêtre sont celles d'un tiers (une
>   carte de plus, jamais une levée de trop), ce que LEV7 mesurera ; le vocabulaire (LEV8, §11). Ce que
>   LEV4, LEV5 et LEV6 ont fait est dans leurs paragraphes (le statut en tête, §5.3).

> **Ce que la mesure du 12/11 a changé** (sur gondolin, `docs/banc-lev2.md` ; le rapport et le verdict
> par hypothèse sont sur #690) :
> - **H1 tient** : les attributions héritées se lisent à la portée de la VM (§4.4) ;
> - **H2 tombe dans sa forme** : ni lue, ni 403, mais un HTTP 400 `AadPremiumLicenseRequired` à chaque
>   portée (le tenant du banc n'a pas PIM). Décidé par Jonathan le 02/12 : ce 400 exact vaut « aucune
>   éligibilité possible » (§4.4) ;
> - **H7 lue, trois écarts à la table** : la Run Command v1 n'écrit aucune extension ; les Run Command
>   managées, les extensions et les tags posés par l'API s'écrivent comme enfants de la VM ; l'identité
>   attachée et le disque attaché n'apparaissent pas sous leur nom (§4.1) ;
> - **H9 tombe** : `resourceUri eq` rend aussi les enfants ; une page par lecture exacte, deux pour le
>   groupe ; un HTTP 500 sur la lecture du groupe sous l'identité d'Imladris (§4.1) ;
> - **H12 lue** : la première lecture arrive de 62 à 143 s après le geste ; les 15 min de
>   `lift.log_settle_s` la couvrent (§3.1) ;
> - **le refus `Conflict` d'un accès au disque** : décidé par Jonathan le 02/12, il compte (§4.1).

> **Ce que LEV2 a posé (10/11, #690)** — les faits, sans rien changer à la levée :
> - `observed_actors` (`glorfindel/providers/azure/door.py`) : la table du §4.1, fermée, lue comme
>   le dit le §4.1 (une lecture exacte par ressource, une lecture du groupe filtrée sur les enfants,
>   chacune bornée à 20 pages ; coupée ou en échec : illisible, jamais vide). La règle d'un NSG
>   partagé se juge sur le corps de la requête de l'événement, sinon sur la règle telle qu'elle est,
>   sinon elle compte ;
> - `observed_rights` (`door_rights.py`) : le §4.4, en lecture seule, aucun droit ajouté. Écarts
>   prudents : une attribution **à un groupe d'administration** qui donnerait la porte est illisible,
>   même directe ; un principal supprimé est illisible dès qu'**une** attribution lui reste, quel que
>   soit son rôle (« restauré, il ne retrouverait rien », pris à la lettre) ;
> - `disks_at_isolation` dans l'état (§8), tiré de la lecture de la VM que l'isolement faisait déjà ;
> - la carte d'isolement dit les acteurs et leurs droits, pour information (§13, point 6). Sa fenêtre
>   part de 7 jours avant l'**isolement** : avant un restore, c'est le moment connu ; LEV3 relira à la
>   levée, depuis 7 jours avant le point restauré ;
> - le faux Azure gagne le journal complet, les attributions, les définitions et les éligibilités ;
> - la mesure de H7, H9, H12, et de H1 et H2, préparée pour Jonathan : `docs/banc-lev2.md`. Jouée le
>   12/11 : ce qu'elle a changé est dit plus haut, et au §14.
>
> - **Q16, tranchée par Jonathan (10/11)** et posée par la correction de LEV2 : `securityRules/delete`
>   et `virtualNetworks/subnets/write` entrent dans la table (§4.1). La liste des règles de chaque NSG
>   client que l'isolement lit déjà est notée à côté des disques (`nsg_rules_at_isolation`), sans
>   appel de plus. **Le chemin du NSG de quarantaine n'en lit aucune** : la liste y est vide, et une
>   règle retirée d'un NSG partagé compte alors toujours.

> **Décisions de Jonathan (10/11, révisées le même jour).**
> - **Un exercice prouvé par le plan de contrôle** (un run d'Orodruin, cause connue) : la levée reste
>   seule, comme aujourd'hui. Le banc garde son geste unique.
> - **Un incident réel** : Imladris (anciennement H0) lève seul, **en probation**. Sauf quand la porte est prouvée ouverte :
>   le principal qui a agi sur la VM garde ses droits. Ou quand la VM est marquée « levée humaine
>   après restore ». La quarantaine reste alors, avec une carte qui propose la révocation (le plan
>   d'IR1a).
> - **Dans tous les cas**, les disques d'origine sont gardés pour l'enquête et nommés.
> - **La probation suit toute levée après le restore d'un incident réel, quel que soit le mode.** En
>   `human_only`, la levée est humaine, puis la probation commence, et une réinfection n'est qu'une
>   carte. En `non_disruptive`, la réisolation est autonome.
> - **`full_auto`** ne rend pas le restore autonome à lui seul : le restore est destructif et relève de
>   `allow_destructive` (décision du 10/06).
> - **Le vocabulaire** : la *quarantaine*, c'est la VM coupée ; la *probation*, la VM en service sous
>   surveillance renforcée. On parle de l'action ; la décision de la prendre reste celle du mode.
> - **La probation s'éprouve au banc** : un exercice « comme un incident réel », puis le T1136.001
>   d'Atomic Red Team pendant la probation. On mesure la réisolation.
> - **Une limite à écrire** : un vecteur dans l'invité (une faille applicative, un mot de passe faible)
>   échappe au plan de contrôle. Seules la probation et la réisolation le couvrent.

**Règle de lecture.** Ce qui est lu dans le code est une affirmation, avec son fichier et sa ligne (au
commit `e6850672`). Ce qui est dit d'Azure vient de la documentation de Microsoft ou d'une mesure au
banc, et le dit : une **hypothèse** est à mesurer (§14). Le replay privé de la décision (quatre
scénarios, deux modes) est la référence : là où ce document s'en écarte, il le dit (§13).

---

## 0. En bref

- **Une seule règle de levée après un restore**, dans un module neutre (`glorfindel/response/lift.py`,
  à écrire). La watch, `glorfindel release`, la console et le bot passent tous par elle. Une levée
  humaine lit elle-même sur Azure s'il y a eu un restore depuis l'isolement : elle n'attend pas le
  verdict de la watch. La règle rend un verdict parmi trois :
  - **exercice** : lever, sans probation ;
  - **probation** : lever, puis mettre en probation ;
  - **retenue** : garder la quarantaine, et une carte qui dit pourquoi.

  Le mode décide ensuite qui exécute : Imladris seul en `non_disruptive`, un humain en `human_only`.
- **Une détection sur la VM après la fin du restore**, avant la levée, retient la levée : la VM
  restaurée a démarré sous la quarantaine, et ce qu'elle a fait au démarrage compte. Seul un humain
  lève alors. Et aucun verdict ne se rend avant la fin du job plus une marge de latence du journal
  (`lift.log_settle_s`, Q14).
- **La porte prouvée ouverte** : un tiers a agi sur la VM par le plan de contrôle. Cela veut dire une
  Run Command, une extension (VMAccess comprise), une écriture de la VM, de ses disques, de ses cartes
  réseau, de son NSG ou de son identité. Le journal d'activité le dit, ressources enfants comprises
  (une extension, une Run Command managée, la console série), sur une fenêtre qui commence 7 jours
  avant le point restauré. Et ce tiers **garde ses droits** sur la VM : ses attributions de rôle et
  leurs définitions, relues en lecture seule par le Reader qu'Imladris tient déjà.
  - Glorfindel et les principaux de restore ne sont pas des tiers **seulement** pour leurs propres
    opérations, sur leurs propres cibles, dans leur fenêtre. Hors de là, ce sont des tiers.
  - Des droits qui ne se lisent pas entièrement ne prouvent pas la porte fermée : la quarantaine
    reste, avec une carte. **Aucun droit en plus pour Imladris** (décidé par Jonathan, Q11) : un droit qui
    passe par un groupe (caché ou non), une éligibilité PIM, la propriété d'un groupe, ou un principal
    supprimé (restaurable depuis la corbeille d'Entra) est illisible. On mesure au banc combien de fois
    ça arrive.
  - Un droit qui en redonne un (écrire une attribution ou une définition de rôle) est une porte.
  - La carte propose la révocation sous la forme du plan d'IR1a : des étapes exactes, puis un bouton
    **Verify**.
  - Une fois les droits relus absents, la watch lève, en probation.
- **L'exercice prouvé** : trois faits, chacun avec son auteur.
  - Une fenêtre publiée par le canal d'Orodruin.
  - Sur la cible de cette fenêtre, les gestes de l'attaque, sous l'**identité d'Orodruin** et dans
    la fenêtre, lus au journal d'activité.
  - **Aucun tiers** sur la VM pendant la fenêtre de lecture.

  Une étiquette « exercice » sans ces faits ne vaut rien : le cas est traité comme un incident réel.
  Le verdict « exercice » n'existe qu'en zone `bench` ou `twin`, jamais en `production` ; la zone est
  notée à l'isolement, et la plus prudente des deux lectures l'emporte. L'option
  « comme un incident réel » d'une demande ne fait qu'ajouter des gardes.
- **La probation, 24 h par défaut** (Q3).
  - Les ports d'administration (22, 3389, 5985, 5986) sont fermés depuis Internet par une règle de
    Glorfindel, réversible, nommée. Son état est écrit avant elle, pour que tout ce qui reconnaît les
    règles de Glorfindel la reconnaisse : la détection du plan de contrôle (AL1), la réaffirmation, le
    balayage des orphelines, `reset`. Elle est posée et relue **avant** que la quarantaine soit
    retirée.
  - Des règles et des seuils propres à la probation, par règle de détection, dans le fichier des
    règles, jamais dans le prompt.
  - **La réisolation au moindre signal dans l'invité, décidée par le code, sans le modèle, selon le
    mode** (décidé par Jonathan, Q1). Un nœud de code en tête de `decide`, garde par garde (§6.3). En `non_disruptive`, Imladris
    réisole seul. En `human_only`, une carte haute, poussée, avec l'isolement approuvable en un clic.
    **Une détection du plan de contrôle** sur une VM en probation est toujours une carte
    `probation_signal`, jamais une réisolation seule (décidé par Jonathan, Q13). Ces cycles ne vont
    jamais en mémoire.
- **Les disques d'origine** : leurs identifiants sont notés à l'isolement. Après le restore, ils sont
  nommés sur la carte et dans le rapport comme preuves, à ne pas supprimer. Glorfindel ne les touche
  jamais.
- **La preuve** :
  - huit propriétés pour la machine des invariants (§10), sur un faux Azure qui gagne les attributions
    de rôle et le journal d'activité complet ;
  - au banc, un T1486 « comme un incident réel », puis un T1136.001 pendant la probation, et la
    réisolation mesurée par `make bench-report`.
- **Six lots de code**, LEV2 à LEV7 (§12), et un lot de vocabulaire, LEV8.

---

## 1. Ce que le code fait aujourd'hui

### 1.1 Les chemins de levée

| Chemin | Ce qu'il fait | Où |
|---|---|---|
| La watch (REC1, REC1b) | lit la reprise sur Azure ; prouvée, émet son propre `recovery_complete`, que le graphe traite. La levée est autonome dans les modes qui la permettent, une carte `mode_hold` en `human_only` | `glorfindel/recovery_watch.py:233` (`recovery_pass`), `:363` (`_emit`) |
| `glorfindel restore --wait` | restaure, puis construit le `recovery_complete`, le garantit pour son processus et appelle `agent.respond` : la levée se décide **dans le processus du poste**, avec sa config | `glorfindel/cli.py:1589-1597` |
| `restore --keep-isolated` | n'émet rien. La VM reste isolée ; `glorfindel release` à la main | `glorfindel/cli.py:1584` |
| La console, le bot, `glorfindel release` | un humain lève, sans condition sur le restore | `eregion_console/api.py:1375`, `glorfindel/cli.py:316` |

La précondition de levée (`glorfindel/agent.py:1449`, `_apply_release_precondition`) ne regarde que le
signal. Une levée proposée par le modèle passe sur un `recovery_complete` garanti (SEC3) dont la
neutralisation est `True`. Tout le reste est retenu.

**Le trou** (le constat de l'issue) : rien ne distingue un exercice d'un incident réel au moment de
la levée. Un restore remet un état propre, mais ne ferme pas le vecteur d'entrée. `--keep-isolated` ne
vaut que pour le processus du poste : la watch d'Imladris ne le connaît pas et lève quand même.

### 1.2 Ce qui sert déjà

- **Le journal d'activité, lu par Imladris** : `_activity_events` (`glorfindel/providers/azure/recovery.py`)
  lit les événements de la VM, page par page, au plus 20, une page de plus étant une erreur. REC1b ne
  garde que `runCommand/action`. LEV1 en lit plus, avec la même lecture.
- **Les droits d'un principal, lus comme Azure les lit** : `action_held`
  (`glorfindel/providers/azure/restore_rights.py:140`) évalue les jokers et les `notActions`.
  `make bench-preflight` (BNC1) lit déjà les attributions d'Imladris et d'Orodruin et leurs définitions.
- **L'étiquette d'exercice** (B2, `eregion_core/exercise.py:701`, `source_of`) : une fenêtre
  d'injecteur, bornée, qui ne marque qu'une VM inscrite. Elle **n'abaisse aucune garde**
  (`docs/dagorlad.md`, « Ce que Glorfindel voit »). LEV1 garde cette règle : l'étiquette seule ne donne
  jamais une levée seule.
- **L'identité d'Orodruin** : la sortie `principal_id` d'`infra/orodruin` (`outputs.tf:10`). Imladris ne la
  connaît pas aujourd'hui.
- **Le plan d'IR1a sur une carte** (`docs/design/reponse-identite.md` §3.2) : des étapes exactes pour
  l'humain, puis **Verify**, qui relit et dit « held », « not held » ou « unreadable ».
- **Ce qu'on sait des disques** (`docs/azure.md`) : après un restore sur place, les anciens disques OS
  et de données restent dans le groupe, non attachés.

---

## 2. Le vocabulaire : quarantaine, probation

**Deux mots, posés partout** (décision du 10/11) :

| Mot | Sens | En anglais |
|---|---|---|
| **Quarantaine** | la VM isolée, coupée du réseau, **quel que soit le mécanisme** : le NSG de quarantaine sur chaque carte, ou le repli par règles | *quarantine* |
| **Probation** | la VM remise en service après le restore d'un incident réel, sous surveillance renforcée : ports d'administration fermés depuis Internet, règles et seuils de probation, réisolation au moindre signal selon le mode | *probation* |

**On parle de l'action** : isoler (mettre en quarantaine), lever, mettre en probation, finir la
probation. **La décision** de la prendre reste celle du mode, comme pour toute action. Les noms d'API
ne changent pas : `isolate_vm` et `release_isolation` restent les noms des actions
(`AUTONOMOUS_ACTIONS`), des cartes et de l'état.

**Un conflit à lever.** Aujourd'hui, « en quarantaine » désigne un mécanisme : le NSG de quarantaine
sur la carte, par opposition à « Isolée par règles » (`docs/architecture.md`, « La vie d'une
isolation »). Avec le nouveau sens, les deux sont la quarantaine. Le mécanisme garde son nom : le **NSG
de quarantaine**, et **le repli par règles**. Le diagramme devient :

```mermaid
stateDiagram-v2
    state "Libre" as Free
    state "En quarantaine (NSG de quarantaine)" as Q
    state "En quarantaine (par règles)" as Rules
    state "Partielle" as Partial
    state "Levée en cours" as Releasing
    state "Levée partielle" as RelPartial
    state "En probation" as Prob

    [*] --> Free
    Free --> Q: isolate_vm
    Free --> Rules: isolate_vm, échange refusé
    Free --> Partial: isolate_vm, une carte échoue
    Q --> Releasing: release_isolation
    Rules --> Releasing: release_isolation
    Partial --> Releasing: release_isolation
    Releasing --> Free: levée, exercice ou sans restore
    Releasing --> Prob: levée après le restore d'un incident réel
    Releasing --> RelPartial: release_partial
    RelPartial --> Releasing: l'opérateur corrige
    Prob --> Q: un signal, réisolation
    Prob --> Free: fin de la probation, ou un geste
    Q --> Q: réaffirmation
    Rules --> Rules: réaffirmation
    Prob --> Prob: réaffirmation de la règle des ports
    classDef human fill:#2e9e6a,stroke:#1d6b47,color:#ffffff
    classDef blue fill:#2f6fd6,stroke:#1d4a9a,color:#ffffff
    classDef guard fill:#f2b33d,stroke:#b07a12,color:#2b1d00
    classDef warn fill:#fbe3e3,stroke:#d64545,color:#7a1f1f
    class Free human
    class Q,Rules blue
    class Releasing,Prob guard
    class Partial,RelPartial warn
```

La liste exacte des endroits qui reçoivent ces mots est au §11.

---

## 3. La règle, une seule, pour tous les chemins

### 3.1 Le verdict

La règle se lit dans l'ordre, et s'arrête au premier cas qui s'applique. Elle ne s'applique qu'à une
levée **après un restore prouvé** : les conditions de REC1 et REC1b sont tenues (le job, sur place, le
point, la VM qui tourne, la neutralisation). Une condition qui manque donne déjà une carte
aujourd'hui, et rien ne change là.

| # | Cas | Verdict | Ce que dit la carte |
|---|---|---|---|
| 1 | une condition de REC1 ou de REC1b manque | **retenue** (inchangé) | `release_hold`, sa raison |
| 2 | **une détection sur la VM datée après la fin du restore** (§6.3, la borne) | **retenue, levée par un humain seulement** | `lift_signal_after_restore` : la règle, le moment ; « le disque restauré a peut-être rejoué quelque chose au démarrage » ; « Lift into probation » approuvable par un humain qui l'a lue |
| 3 | la VM est marquée « levée humaine après restore », ou une retenue est posée (§3.4) | **retenue** | « Levée humaine demandée pour cette VM » ; les disques d'origine ; la levée approuvable |
| 4 | **exercice prouvé** (§5), en zone `bench` ou `twin`, sans l'option « comme un incident réel » | **exercice** : lever, sans probation | — (comme aujourd'hui) |
| 5 | **la porte n'est pas prouvée fermée** : un tiers a agi sur la VM (§4.1, §4.2), et ses droits sont lus comme tenus, ou ne se lisent pas entièrement | **retenue** | `lift_door_open` : qui, quoi, quand ; ses droits ; le plan de révocation ; Verify |
| 6 | une réinfection pendant une probation précède ce restore (§6.5) | **retenue** | « Seconde reprise après une réinfection : levée humaine » |
| 7 | la règle des ports doit être posée (une exposition, §7.1) et ne l'est pas, ou ne se relit pas | **retenue** (elle tombe quand la règle est posée et relue) | « Ports d'administration exposés depuis Internet, règle non posée : <pourquoi> » ; « Lift into probation (ports open) », approuvable explicitement par un humain |
| 8 | sinon (aucun tiers, ou un tiers dont les droits sont relus absents) | **probation** : lever, puis mettre en probation | `probation_started` : la durée, la règle des ports, les disques d'origine |

Le cas 5 sépare deux situations, que la carte dit autrement :
- **la porte prouvée ouverte** : les droits sont lus, et ils tiennent encore ;
- **la porte non prouvée fermée** : un droit ne se lit pas (§4.4).

La décision de l'issue parle de la porte « prouvée ouverte ». Ce document retient aussi le second cas
(Q2, tranchée avec Q11) : un tiers a agi, ce qui prouve qu'une porte a existé, et rien ne prouve qu'elle est fermée.

**Le cas 2 ne tombe jamais seul** : une détection d'après le restore ne disparaît pas. Il ne se lève
que par un humain, qui lit la détection puis lève en probation (ou garde la quarantaine, ou restaure un
point plus ancien). La watch ne lève jamais d'elle-même une VM qui a ce cas. Une détection d'après le
restore est aussi un signal pour la décision ordinaire (le modèle, la VM étant encore en quarantaine),
qui n'est pas changée.

**Pas de verdict trop tôt.** Le journal d'activité arrive en retard (minutes, parfois plus de dix pour
`AzureActivity`, `activity.py`). La latence de la lecture REST de REC1b est **mesurée** (H12, 12/11) :
la première lecture d'un geste arrive de 62 à 143 s après lui, et l'écart entre son moment et son
enregistrement (`submissionTimestamp − eventTimestamp`) va de 39 à 538 s. La règle ne rend **aucun**
verdict avant la fin du job plus `lift.log_settle_s` (900 s par défaut, Q14) : un geste d'un tiers juste
avant le restore, ou une détection du démarrage, aurait sinon le temps de manquer à la lecture. Les
15 min couvrent la première lecture mesurée, et le plus long écart mesuré (9 min). Le délai
`GLORFINDEL_RECOVERY_GRACE_S` de REC1 (300 s) est pris dedans. Ce qui arrive encore plus tard est la
relecture de la probation (§4.3).

### 3.2 Par mode

La règle donne le verdict ; **le mode décide qui exécute**. C'est la couche politique qui existe déjà
après `decide`, jamais un contournement (`docs/glorfindel.md`, « Modes d'autonomie par asset »). Le
mode est le mode effectif, celui de la préparation (L6).

| Verdict | `human_only` | `non_disruptive` |
|---|---|---|
| exercice | carte `mode_hold` : l'humain lève, sans probation | Imladris lève seul, sans probation |
| probation | carte `mode_hold` « Lever en probation » : l'humain lève, puis la probation commence | Imladris lève seul, puis la probation commence |
| retenue | la carte, la quarantaine reste | la carte, la quarantaine reste ; la porte relue fermée (cas 5) : Imladris lève seul, en probation |
| un signal dans l'invité pendant la probation | carte haute, poussée, `probation_signal` : l'isolement approuvable en un clic | Imladris réisole seul ; une carte `probation_reisolated` le dit |
| un signal du plan de contrôle pendant la probation (Q13) | carte `probation_signal`, l'isolement approuvable en un clic | la même carte : jamais une réisolation seule |

**En `human_only`, « Lever en probation » est un seul geste.** Le bouton approuve la levée et la règle
des ports ensemble : l'humain a approuvé les deux. `human_only` n'exécute rien de lui-même, mais exécute
ce que l'humain approuve.

**`full_auto`** (toujours refusé par la validation de la configuration) : il ne change rien ici. Le
restore reste le geste humain sans l'opt-in `allow_destructive`, qui est un axe séparé du mode
(décision du 10/06). Le jour où `full_auto` existera, il se lira comme `non_disruptive` pour la levée
et la probation.

### 3.3 Où la règle vit, et pourquoi elle ne touche pas au prompt

- **Le module neutre** `glorfindel/response/lift.py` (sans SDK, MC0) :
  - `lift_verdict(facts, *, lift_human) -> Verdict` : le verdict (`exercise`, `probation`, `hold`),
    sa raison, ses étapes, les disques d'origine ;
  - `facts` vient de l'adaptateur : la reprise (REC1), les acteurs et leurs droits (§4), la preuve de
    l'exercice (§5).
- **L'adaptateur** (`glorfindel/providers/azure/`) gagne deux lectures :
  - `observed_actors(resource_id, since)` : les gestes sur la VM, ses disques, ses cartes, son NSG et
    son identité, lus au journal d'activité ;
  - `observed_rights(principal, resource_id)` : les attributions qui touchent la VM, et leurs
    définitions.
- **Le verdict ne passe pas par le signal.** `_build_user_message()` écrit tout le signal dans le
  message du modèle (`glorfindel/agent.py:3034`, `json.dumps(signal, …)`). Un champ de plus dans le
  `recovery_complete` changerait donc ce que voit le modèle : c'est une zone qui exige un run de bout
  en bout. Le verdict est donc **noté à côté** :
  - par la watch, dans `~/.glorfindel/recoveries.json`, sous le job (son enregistrement existe déjà),
    avec l'id du signal ;
  - `_apply_release_precondition` le relit pour le signal garanti qu'il juge. Un verdict absent ou
    illisible donne une retenue, jamais une levée.
- **Un `recovery_complete` lève l'isolation qu'il nomme, une fois** (ISO8, #1681, R-E03). Le verdict
  noté porte l'isolation jugée (`isolated_at`) et le job (`job`, `job_start`, `job_end`). À la décision,
  puis au geste sous le verrou de la VM (`release_precondition.recheck`), la levée est retenue si
  l'isolation en cours n'est pas celle du verdict, si le job a commencé avant elle (il restaure un autre
  incident), ou si ce `recovery_complete` a déjà été consommé. Il est marqué consommé au geste, sous le
  verrou, avant toute écriture (`recovery_watch.consume`, à côté du job dans `recoveries.json`) : un rejeu
  du même signal (la file, un fichier de `recovery_signals/` qui porte son id), même après une levée
  partielle, ne lève rien. Retenu au geste, le job est rejugé par la watch, qui émet un signal neuf si la
  reprise tient toujours. Le refus est dit au journal (« lift of … held at the decision » ou « … at the
  gesture ») et sur une carte (« … this recovery_complete was already acted on … ») ; il ne retire
  aucune carte.
- **Les cartes disent vrai** (ISO8b, #1702, décisions de Jonathan du 05/12). Un registre des verdicts qui
  ne se lit pas (son verrou pris au-delà de 30 s, son `.lock` ou son fichier illisible) n'est jamais
  « aucun verdict » : à la décision comme au geste, la carte et le journal disent « the recoveries' record
  cannot be read (…): lift held » (sa marque « acted on » illisible aussi), et la watch rejuge le job à sa passe suivante ; rien ne se lève sans la
  preuve. Un `recovery_complete` que la watch garantit et qu'elle retient (cas 1) porte sur sa carte la
  raison de son verdict. La levée faite ne ferme que les retenues
  auxquelles elle répond : la carte d'un autre `recovery_complete` de la même isolation, émis par la watch
  dans ce processus, retenu pour un rejeu (« already acted on »), un registre illisible ou le cas 1, où
  rien d'autre ne s'est replié (« Lifted by <signal> ») ; leur trace reste au journal et dans l'historique
  de la carte. La carte d'un signal que Glorfindel n'a pas émis (un indice), d'une autre retenue, d'un
  isolement précédent, d'une détection, ou de la lecture du job par la watch n'est pas touchée (ISO8b r1).
  **Limites connues** : les rejugements qui ne se sont pas écrits (`_REJUDGE_LATER`) ne vivent que dans le
  processus : la watch redémarrée les perd, le job reste émis et la levée attend un humain ; un registre
  illisible à la décision rejuge même en `dry_run` (la décision ne connaît pas le mode à blanc) ; la
  garantie d'un signal ne vit que dans le processus : après un redémarrage, la levée ne ferme plus les
  cartes d'avant, un humain les ferme ; la levée reconnaît ses retenues au texte de la carte (depuis
  ISO8c, à la tête de la raison que le code écrit lui-même).
- **Les rejugements promis sont tenus** (ISO8c, #1767, relecture d'ISO8b). Le rejugement lit le registre
  strictement : un registre illisible (son verrou, son `.lock`, un JSON invalide, autre chose qu'un objet)
  garde la demande (`_REJUDGE_LATER`), dite au journal, retentée à chaque passe jusqu'à ce que la lecture et
  l'écriture passent ; un registre absent n'a rien à rejuger. Le cas 1 de la watch dont le registre ne se
  lit pas à la décision prend le chemin de Q17 (« the recoveries' record cannot be read … ; the watch judges
  the restore job again … »), suivi de ce qu'était la neutralisation (« … — the last Run Command could not be
  neutralized before the restore: … » ou « … — the neutralization of the last Run Command is not confirmed:
  … », ISO8c r1) ; les textes de SEC17 et le texte générique ne restent qu'à un registre lu sans verdict de
  retenue. Au geste, la dernière lecture avant la marque « acted on » est stricte : un registre devenu
  illisible donne la raison de Q17, jamais « no recovery noted » ; son verrou pris au-delà de son attente ou
  un `.lock` qui ne s'ouvre pas, au moment de la marque, aussi (ISO8c r1) : seule l'écriture qui échoue dit
  « the recovery_complete cannot be marked acted on ». Un champ `consumed` présent mais qui
  n'est pas un objet de textes rend le registre illisible, à la décision comme au geste, et le rejugement est
  gardé sans boucle (un champ absent, la forme d'avant ISO8, reste admis). L'adaptateur garde les événements
  de désallocation sans date lisible (`at` vide : ils ne rattachent rien) et porte le demandeur brut de chaque
  événement (`caller`, replié) : il ne sert qu'à délier — un événement sans identifiant de l'identité (SEC-H)
  mais qui nomme un demandeur est un autre appelant ; l'événement de l'identité elle-même ne compte jamais
  comme un autre ; la preuve du rattachement reste SEC-H. La levée ferme une retenue à la tête de la raison
  que le code écrit lui-même (« Restore completed, lift held: this recovery_complete was already acted on (… »,
  « Restore completed, the recoveries' record cannot be read (… », « Restore completed, lift held by the rule
  (case 1): … », et au geste ces deux-là seulement : « Lift held at the gesture: this recovery_complete was
  already acted on (… », « Lift held at the gesture: the recoveries' record cannot be read (… »), jamais à une
  marque trouvée dans un champ interpolé (le nom d'une règle, le texte d'une exception) ; le chemin de Q17 à
  la décision et le « REJUDGED » au geste se reconnaissent à la même tête (ISO8c r1). Les champs du journal
  d'activité interpolés dans une raison (appelants, identifiant d'opération, statut, date) sont montrés sur
  une ligne, leurs caractères de contrôle visibles, jamais obéis (`terminal.one_line`). **Limites connues** (ISO8c, non corrigées) : une carte peut se replier
  entre la sélection de `close_held` et sa fermeture (P7) ; sur un repli, la carte garde sa première raison,
  la raison de Q17 est au journal (P8) ; un champ `consumed` mal formé, n'importe où dans le registre, retient
  toute levée jusqu'à ce qu'un humain répare le fichier ; un registre illisible au cas 1 rejuge même un signal
  que la watch n'a pas émis (le rejugement n'y trouve rien) ; les champs du coffre (le nom et le statut de son
  job) et `run_commands_error` restent bruts dans une raison stockée, échappés au rendu seulement ; un restore
  lancé par un utilisateur dont un événement de désallocation porterait son UPN dans `caller` sans claim `oid`
  compterait comme « un autre » appelant : la levée est retenue (le sens sûr, mais plus disruptif que main
  dans ce cas) — la forme des événements est à mesurer au prochain banc (un geste de Jonathan), qui doit
  vérifier que chaque événement de l'identité porte son `oid`.
- **La neutralisation est celle de la restauration** (ISO8, R-E10). Le journal d'activité ne donne ni le
  corps d'une Run Command ni un identifiant commun avec le job du coffre : le rattachement est la
  séquence de `glorfindel restore`. La dernière Run Command réussie avant le job, d'une identité qui
  restaure, ne compte que suivie de la désallocation de la VM par la même identité, dans les 300 s et
  avant le job (même lecture du journal, aucun droit de plus) ; toute Run Command après elle, de cette
  identité aussi, quel que soit son statut hors refus de la plateforme (REC1b), est rejugée (« not
  attested, judged again »). La désallocation qui rattache est une opération de désallocation entière, lue par son `operationId` (sans identifiant, elle ne rattache rien) — et, quand elle a un `Succeeded`, avec les événements de son `correlationId` (LEV3c : le `Succeeded` porte son propre `operationId`, son `correlationId` celui du `Started` et de l'`Accepted`, mesuré le 08/12) : chacun tenu aux conditions qui suivent, le `Succeeded` et l'événement de l'identité dans les 300 s lus sur ses seuls événements, une condition de plus, jamais une de moins (M5695) ; son `Started` et son `Accepted`, ainsi lus, ne sont plus relus seuls à côté (la carte ne dit plus « has no Succeeded » d'une opération qui en a un, sous B : sa raison est dite sous B, relecture 1) —, de l'identité qui a neutralisé et d'elle seule (ARM n'écrit qu'un demandeur par opération : une opération qui nomme aussi un autre appelant ne rattache rien — une autre opération de l'identité le peut —, et sans elle la levée attend un humain, ISO8b r1) : un `Succeeded` (un `Accepted` ou un `Started` seul n'est pas une désallocation faite), aucun `Failed` parmi ses événements (lu sans tenir compte de la casse), son premier événement au plus tôt à l'instant de la neutralisation, chacun avant le job, et un événement de l'identité elle-même dans les 300 s qui suivent la neutralisation (`DEALLOCATE_AFTER_S` ; l'événement d'un autre, ou sans appelant, n'ouvre pas la fenêtre) ; un statut non mesuré au banc (écrit autrement que `Started`, `Accepted`, `Succeeded`, `Failed`, avec la majuscule) : cette opération ne rattache rien — une autre opération de l'identité le peut —, et sans elle la levée attend un humain jusqu'à la mesure (ISO8b, décision de Jonathan du 05/12) ; la remesure au
  prochain banc est un geste de Jonathan. **À mesurer au banc du 12/12** (LEV3c, non mesuré) : l'ordre, au
  journal, entre le `Started` de la désallocation et le `Succeeded` de la commande de neutralisation. Avant
  LEV3c, seul le `Succeeded` de la désallocation était lu ; désormais son `Started` doit venir au plus
  tôt à l'instant du `Succeeded` de la commande, et les « 3 s d'écart » du 09/11 ne disent pas quels
  événements ont été comparés. S'il est inversé, chaque levée est retenue, raison « the deallocation … begins
  before the command's success » : le sens sûr, que LEV4 et LEV7 montreraient alors au banc. Au même banc,
  l'ordre dans l'opération de la commande elle-même : la porte n'excuse son `Started` et son `Accepted` que
  datés au plus tard à l'instant de son `Succeeded` (relecture 2) ; datés après, la neutralisation n'est
  plus excusée, la porte se dit « open » et la levée est retenue, le même sens sûr. Limite assumée :
  une commande de cette identité suivie de sa propre désallocation, puis d'un restore, ne se distingue pas
  de la neutralisation (`registre-isolation.md`, R-E10).

  **Un test fige le message du modèle** sur un `recovery_complete`, avec et sans verdict noté : le
  même à l'octet. C'est le modèle de `tests/unit/test_dagorlad_blind.py`.
- **Le modèle peut toujours refuser de lever.** Il propose, ou non, `release_isolation` sur le
  `recovery_complete`, comme aujourd'hui. La règle ne fait que retenir ce qu'il propose, puis, sur une
  levée exécutée, mettre en probation. La probation n'est jamais une proposition du modèle.

L'autre option était une levée après restore **sans le modèle** : une décision construite par le code
(comme une carte `identity_change`). Elle est écartée ici : elle change le graphe pour un cas que la
précondition tient déjà. Tranché par Jonathan (Q8) : le modèle propose, la règle retient.

### 3.4 Les chemins, unifiés

- **La watch** : seule à lever d'elle-même après un restore. `recovery_watch` applique la règle après
  les conditions de REC1 :
  - un verdict **retenue** écrit sa carte. Les cas 5 et 7 ne sont **pas terminaux** : la watch les
    relit à chaque passe, comme elle relit une VM arrêtée, et lève quand ils tombent. Les cas 2, 3 et
    6 ne tombent que par un geste humain ;
  - un verdict **exercice** ou **probation** émet le `recovery_complete` et note le verdict.
- **`glorfindel restore --wait` ne lève plus dans son processus** (Q5). Il attend le job, dit ce qu'il
  a vu (le point, la neutralisation), puis dit que la levée est celle de la watch qui tient
  l'isolation, sur cet hôte ou sur Imladris. La règle reste ainsi en un seul endroit. Une probation demande
  une watch qui la tienne : la réaffirmation de la règle des ports, la réisolation, la fin. Un
  processus de poste qui lève, puis s'arrête, ne la tient pas. Sur un poste qui a aussi sa watch, le
  délai `GLORFINDEL_RECOVERY_GRACE_S` n'a plus d'objet pour ce cas : la watch lève à sa passe suivante.
- **`--keep-isolated` reste, pour l'opérateur qui le veut**, et atteint enfin la watch qui lève. Il
  pose une **retenue** (`hold_lift`) sur la VM, que la watch lit au cas 3. La retenue ne fait
  qu'ajouter une garde : forgée, elle garde une VM en quarantaine, jamais ne la lève.
  - **Par la file d'actions signée** (Q12, tranchée) : `hold_lift` est un verbe fermé de la file de
    FS1 (`docs/design/file-actions-signee.md`, `eregion_core/action_queue.py`, `VERBS`). La
    **console** le dépose, signé ; la watch le juge et l'écrit dans `~/.glorfindel/lift_holds.json`.
    Le bot ne le dépose pas : il n'a que `reset` dans `SERVICE_VERBS`, et LEV1 ne l'élargit pas ; il
    montre la retenue. **Quand la file est éteinte** (`EREGION_ACTION_QUEUE=0` ; elle est le défaut depuis FSD1), la route
    de la console refuse depuis FS1e (#1599), comme toutes ses routes d'écriture : la watch reste la seule à
    écrire la retenue (jusqu'à FS1e, la console l'écrivait elle-même, le chemin synchrone de FS1c).
  - **Le retrait d'une retenue** est un geste humain, tracé (Q15, tranchée) : le bouton **Release hold** de la
    console d'Imladris, le nom de la VM tapé, ou `glorfindel lift-hold clear <vm> --yes` sur Imladris ; un verbe
    fermé `clear_lift_hold` de la file, pour la console seule. Il est écrit au journal des actions de
    l'opérateur (`runs/console/manual_actions.jsonl`). Une retenue n'expire jamais, et la watch ne la
    retire jamais d'elle-même ; retirée, la passe suivante applique la règle. Retirer la marque « levée
    humaine après restore » d'une VM est un changement de configuration, tracé de même.
  - **Sur le poste**, `restore --keep-isolated` n'a pas de clé de la file. Il dit, avant de lancer le
    restore, qu'il faut poser la retenue sur la console d'Imladris (le bouton **Keep in quarantine** de la
    carte d'isolement), ou marquer la VM « levée humaine après restore », et demande de confirmer.
    **La relecture de la retenue depuis le poste est une limite, fixée dans LEV3 : elle reste une limite** :
    aucune lecture publiée de l'état de la watch n'existe pour le poste, et LEV3 n'en ajoute pas. Deux formes possibles, en lecture
    seule : la route de la console d'Imladris qui rend les retenues (`GET`, sous son jeton), ou le lecteur de
    Imladris de BNC1 (`scripts/bench_h0_reader.py`, un conteneur jetable, sans réseau, ses montages en lecture
    seule). Tant que LEV3 ne l'a pas fixée, le poste dit qu'il n'a pas relu la retenue.
  - Écartée (Q12) : une commande de la CLI d'Imladris par SSH, qui écrirait la retenue depuis le poste. Elle
    donnerait au poste une écriture dans l'état de la watch, à rebours de FS1.
- **La console, le bot et `glorfindel release`** : la levée d'un humain passe par le même module, et
  **lit elle-même le restore** :
  - avant de lever, elle lit sur Azure, comme la watch (`observed_restore`), s'il y a un job de
    restore de la VM fini depuis l'isolement. Elle n'attend pas que la watch ait noté son verdict :
    une levée humaine qui précède la passe de la watch suit la même règle ;
  - **un restore lu, ou une lecture qui échoue** : la levée est **en probation**. La probation suit
    toute levée après le restore d'un incident réel, et une lecture qui échoue ne prouve rien.
    Quand la lecture échoue, la borne des signaux de la probation (§6.3) est **le moment de
    l'isolement** (rien ne dit quand le restore a fini), et une carte le dit ;
  - **la levée humaine calcule aussi la porte** (§4) et la règle des ports (§7) : une porte ouverte, ou
    des ports exposés sans règle, sont dits avant le geste, et l'humain confirme explicitement ;
  - **un exercice prouvé** (le même calcul que la watch, §5) : la levée est sans probation ;
  - **l'absence prouvée d'un restore** (le coffre lu, aucun job depuis l'isolement) : la levée est
    sans probation, comme aujourd'hui (un faux positif levé par un humain) ;
  - **la VM prouvée supprimée** (ISO23b, #1833 ; décision de Jonathan du 07/12, Q33 B) : sa propre
    lecture répond « not found » (`vm_gone`, la preuve d'ISO23, `reassert_gone._is_gone`), lue avant tout
    le reste du plan. La levée est **sans probation**, et le reçu, la carte `vm_gone` et la CLI le disent
    (« VM deleted: no probation ») : il n'y a plus rien à surveiller, la règle des ports n'a nulle part
    où se poser. Le prix choisi : une VM recréée ensuite sous le même id n'hérite d'aucune probation.
    Tout autre cas garde la probation : un 404 d'une carte sous une VM présente, une lecture refusée
    (403) ou freinée (429), une VM recréée avant la levée (sa lecture la trouve). Une probation
    suspendue que la VM avait reste telle quelle, et son geste de sortie est dit (`glorfindel probation
    end <rg>/<vm>`). `glorfindel reset` suit la même règle : un seul plan.
    **Ce que dit le reçu d'une VM recréée** (ISO23c, #1853) : sans probation suspendue, « a VM created
    again under the same id starts without one » ; avec une probation suspendue, l'inverse, puisqu'elle
    reste et qu'une VM recréée sous l'id la reprend à sa prochaine levée (§6.5) : « the suspended
    probation applies to any VM created again under this id, until `glorfindel probation end <rg>/<vm>` ».
    Le reçu de la CLI, celui de la file et la carte `vm_gone` lisent la même phrase
    (`human_lift.recreated_said`). Le plan dit le geste de sortie une fois, dans cette phrase : la
    ligne de la probation suspendue renvoie au geste du dessus, et la fin du reset ne le redit plus.
    **La preuve se lit dans l'abonnement de la watch seulement** (ISO23c) : `vm_gone` passe par la
    garde d'abonnement du connecteur (`_same_subscription`). L'id d'une VM d'un autre abonnement, dont
    l'homonyme manque dans celui de la watch, est refusé avant toute lecture : jamais « supprimée »
    (`_is_gone` répond False sur le refus). Avant, la levée elle-même était déjà refusée
    (`WrongSubscriptionError`, rien de levé), mais le plan et le reçu disaient « VM deleted: no
    probation », et la réaffirmation (`reassert_gone.checked`, après le refus de la vérification)
    pouvait ouvrir pour elle une carte `vm_gone` « VM deleted » ; elle relève désormais l'erreur
    d'origine. AWS n'a pas de `vm_gone` : le défaut de l'interface répond « on ne sait pas », jamais
    supprimée.
    **`vm_gone` ne lit que l'id d'une VM** (ISO23d, #1874, la contre-relecture d'ISO23c) : avant toute
    lecture et avant la garde d'abonnement, l'id passe par `standalone_vm_id`. L'id d'une carte réseau,
    un id sans sa barre de tête (la garde d'abonnement n'y lisait rien) ou un id suivi d'un autre segment
    répond `None`, « on ne sait pas », sans rien lire : avant, `vm_gone` lisait le dernier segment comme
    le nom d'une VM, et son 404 disait « supprimée » une VM présente, levée sans probation. La barre
    finale est retirée : `…/web/` est l'id de web. La CLI (`glorfindel release …/web/ --yes`, et toute
    commande qui résout son argument) et la file (`release_isolation`, `reset`) lèvent `…/web/` comme
    web : sa probation gardée sous son id, ses ports lus sur la VM, jamais sur « virtualMachines/ ».
    **`reset --from-azure`** relit son plan sous le verrou (`again`, comme la levée et le reset) : une
    VM recréée entre le plan et le geste n'est pas levée sur le plan d'une VM supprimée ; rien n'est
    retiré, le geste dit « changed since the plan », et relancé, il la met en probation (ISO23c).
    La relecture ne suffisait pas (ISO23d, B1) : un plan qui lit la VM supprimée deux fois (le plan,
    puis `again`), recréée juste avant le balayage, levait encore sans probation. Or le balayage lit la
    VM (son aperçu, avant la confirmation, lit ses cartes ; une VM vraiment supprimée s'arrête là, code
    1, rien d'écrit) : un plan « supprimée » qui atteint l'écriture n'est jamais celui de cette VM. Sous
    le verrou, la vérification du balayage (`human_lift.same_sweep`) le refuse : rien n'est retiré, rien
    d'écrit, aucune probation, le geste dit « the plan reads the VM deleted, the sweep reads it: nothing
    lifted, run it again ». Cette course est fermée pour `reset --from-azure` ; celle de la levée par la
    file reste la limite écrite plus bas.
    **Le reset d'une VM supprimée** liste les règles que sa levée a laissées (`left`), et son verdict
    reste celui de la levée (Q31 A ; décision de l'Orchestre sur la relecture r1 d'ISO23c). Une levée
    `released` avec des règles laissées (le refus d'Azure, la garde des règles retournées, une carte
    sur une VM du même nom) est un reset fait : code 0 en CLI (« Reset complete », jamais « is
    clean »), `done` dans la file, chaque règle dite avec son geste, dans la CLI et sous `left` dans
    le reçu. Jamais « propre » (relecture r2 d'ISO23c, constat 1) : le reçu de la file porte le statut
    `released_left`, pas `clean` ; le Revert du bot dit le nombre de règles laissées, les trois
    premières (une ligne chacune, au plus 400 caractères, coupée par `masking.cut` : jamais au milieu
    d'un id d'abonnement, qui ne serait plus reconnu ni masqué, ISO23d) et que leur geste se fait dans
    la console ou la CLI ; la note de la CLI (`manual_actions.jsonl`) porte `released_left` et les `left` ; le toast
    de la console ne dit « is clean » que sans règle laissée. L'état est effacé par la levée : un reset relancé dit « Nothing to reset », une carte
    laissée en échec ne se réglerait jamais. Une levée partielle (`release_partial`, un état illisible
    qui ne retire rien sur une supposition) reste incomplète, comme avant ISO23c, ses règles `left`
    listées avec ce qui a échoué ; le reçu de la file porte aussi les lignes du plan (ISO23c).
    Le reçu du reset par la file dit aussi les règles que la levée a retirées par leur marque
    (`taken_off`, chacune `rg/nsg/nom`), comme celui d'une levée (ISO23d, B4) ; la console les dit
    « taken off ».
    **La console dit le reçu** (ISO23c) : le toast d'une levée ou d'un reset par un bouton liste les
    lignes du plan, les règles retirées (`taken_off`), celles laissées (`left`, sur un résultat partiel
    aussi) et ce qui reste en place, en texte (jamais du HTML), au plus 12 lignes. Chaque ligne fait
    au plus 300 caractères, sauf une ligne dont la fin, depuis son geste (la commande
    `(az network nsg rule delete …)` et ce qui la suit : « , or run the release again », 26 caractères,
    dans une règle `left` de `gone_left._left`), dépasse 237 caractères : elle fait alors au plus
    60 + 3 + cette fin (sa tête, les 60 premiers caractères sans les blancs qui les finissent, « … »,
    puis la fin entière ; le geste n'est jamais coupé). Une règle `left` passe donc 300 caractères dès
    que son geste en fait plus de 211 ; avec les noms les plus longs d'Azure (un groupe de 90, un NSG et
    une règle de 80), son geste fait 298 caractères et sa ligne 387 — 361 quand la raison nomme le geste
    nu, complété sur place, et que la ligne finit sur lui (constat 3 de la r2 d'ISO23c ; la borne
    corrigée par la relecture r1 d'ISO23d, constat 2)
    (`eregion_console/lift_view.receipt_said`). Une ligne coupée le dit (« … ») ; une règle `left`
    garde son geste entier (la commande `az network nsg rule delete` qui la retire) : c'est son milieu,
    le pourquoi, qui est coupé, jamais sa fin. Une VM supprimée dit « Isolation lifted — <vm> is
    deleted », jamais « back online ». La tête d'un échec n'est coupée au premier « — » que pour les
    deux raisons que les lignes reprennent (« released in part — », « reset incomplete — ») ; toute
    autre, celle d'une levée retenue avant le geste (`held`) par exemple, est dite entière.
    **Limite, la course de la levée par la file** : seule la levée de la file lit son plan une fois,
    sous son propre ordre (elle traite une demande à la fois), sans le relire sous le verrou de la VM
    comme la CLI ; le reset de la file le relit déjà (`reset_apply`, `engage(again=plan)`). Une VM
    recréée entre ce plan et la levée serait levée sur le plan d'une VM supprimée, sans probation. La
    fenêtre va du plan aux écritures de la levée, et un `engage` dans la levée de la file doublerait
    ses lectures, comme celles du reset : la limite est écrite, pas fermée.
    **Limite, la barre finale gardée dans les traces** (relecture r1 d'ISO23d, constat 3) : la levée et
    le reset de la file retirent la barre finale de l'id avant d'agir, mais le reçu
    (`queue_watch._receipt`, `request.resource_id`) et le journal de la console
    (`eregion_console/api.py`, `_note_queued`) gardent l'id tel que la demande l'écrit ; leurs lecteurs
    comparent après `rstrip("/")`, sans effet mesuré. Les autres verbes de la file (`isolate_vm`,
    `block_ip`, `promote_block`, `snapshot`, `unblock_ip`, `hold_lift`, `clear_lift_hold`) ne retirent
    pas la barre finale : à normaliser plus tard.
    **Limite, le 404 d'une carte sous une VM présente** (B3 de la contre-relecture d'ISO23c, ISO23d) : le
    balayage d'une levée (`_sweep_isolation`, `gone_left` dans `providers/azure/release.py`) et celui du
    déblocage (`providers/azure/unblock.py`) prennent le 404 d'une carte pour une VM supprimée, sans
    relire la VM. Le cas est presque inatteignable (Azure refuse de supprimer une carte attachée à une
    VM), et la probation s'ouvre quand même, puisque le plan lit la VM, pas sa carte. La correction
    viendra plus tard ; elle est écrite ici.
    **La mesure au banc reste à faire** : une VM
    réellement supprimée pendant sa quarantaine, puis levée par la CLI et par un bouton, sa réponse
    « not found » lue sur Azure (pas sur le faux) ;
  - le bouton dit « Lift into probation ». Sur une carte `lift_door_open`, il demande de confirmer :
    la porte est ouverte ;
  - il n'y a pas de « lever sans probation » en un clic. Un humain qui veut finir la probation le fait
    ensuite, par un geste tracé (§6.4) ;
  - le bot montre la carte et propose les mêmes boutons que pour une levée aujourd'hui.
- **L'option par VM « levée humaine après restore »** vit dans la ligne des modes d'autonomie :
  `assets.lift_human: [<motifs>]` dans `glorfindel-config.yaml` (l'ancien format, `autonomy.lift_human`, est
  lu aussi : la section s'appelle `assets:` depuis PRI2a). Les noms se résolvent comme
  `assets.list` : `fnmatchcase` en minuscules, et deux entrées en désaccord donnent la plus
  prudente. Le sélecteur de la console l'écrit. C'est une garde : elle ne fait que retenir.

**Hors de cette règle** : une levée **sans restore**, prouvée sans restore. C'est le cas d'un faux
positif levé par un humain, ou d'une VM nettoyée à la main. Elle ne met pas en probation : une
probation après une levée humaine sans restore est un autre sujet, à décider hors de LEV1 (§15,
points ouverts). **Une VM dont la probation est suspendue** (réisolée pendant sa probation, §6.5) en
est l'exception : levée sans restore, elle reprend sa probation. Sauf supprimée : sa levée n'en
ouvre ni n'en reprend aucune, la probation suspendue reste telle quelle (ISO23b, ci-dessus).

---

## 4. La porte prouvée ouverte

### 4.1 Ce qui compte comme « a agi sur la VM »

Un **geste**, c'est un événement du journal d'activité (`Microsoft.Insights/eventtypes/values`, la
lecture de REC1b) dont la ressource est la VM ou une de ses ressources enfants, un de ses disques, une
de ses cartes réseau, une règle d'un NSG qui la gouverne, ou une identité qu'elle porte. Et dont
l'opération est dans la table ci-dessous. Il compte **quel que soit son statut**, comme REC1b compte
une Run Command : un essai qui a échoué dit qu'un principal a tenté, et ses droits sont alors lus.
Seul un **refus de la plateforme** ne compte pas : il n'a rien atteint. C'est la lecture de REC1b, et
elle seule : un événement `Failed`, son statut HTTP `Conflict` **et son code d'erreur
`OperationNotAllowed`** (mesuré le 09/11 sur une Run Command envoyée à une VM désallouée).

**Décidé par Jonathan le 02/12** (la question de LEV2b) : le refus d'une demande d'accès au disque
(`beginGetAccess`), mesuré au banc le 12/11 sous le statut `Conflict` **et le code `Conflict`** (un
disque attaché à une VM qui tourne), **compte** comme un geste. Un principal a tenté de lire le disque :
ses droits sont lus, et la levée n'est retenue que s'il les garde. Seul le code `OperationNotAllowed`
reste écarté. Écartée : traiter ce refus comme un refus de la plateforme.

| Opération (ARM) | La ressource de l'événement | Pourquoi c'est une porte |
|---|---|---|
| `Microsoft.Compute/virtualMachines/runCommand/action` | la VM | du code dans l'invité, en root (Run Command v1). **Mesuré (H7, 12/11)** : elle n'écrit aucune extension, ni sous le même appelant ni au même moment |
| `Microsoft.Compute/virtualMachines/runCommands/write`, `/delete` | **enfant** : `<vm>/runCommands/<nom>` (mesuré, H7) | idem, Run Command managé (v2), rejoué au démarrage |
| `Microsoft.Compute/virtualMachines/extensions/write`, `/delete` | **enfant** : `<vm>/extensions/<nom>` | une extension : Custom Script, **VMAccess** (un mot de passe ou une clé SSH remis), `AADSSHLoginForLinux` et `AADLoginForWindows` (un accès ouvert par Entra), le gestionnaire de Run Command (`RunCommandLinux`, `RunCommandHandler*` : du code root), tout agent. **Toute écriture d'extension par un tiers compte, quel que soit son type.** La liste blanche de `_replayable_scripts` (`_REPLAY_SAFE_EXTENSIONS`, `glorfindel/providers/azure/restore.py:365-397`) ne sert qu'au rejeu de REC1b, jamais ici : elle contient justement le gestionnaire de Run Command et les connexions AAD. Une politique `DeployIfNotExists` qui pose un agent passe par `lift.expected_callers`, opération par opération (§4.2). Mesuré (H7, 12/11) : l'extension s'écrit comme enfant de la VM, et une Run Command v1 n'en écrit aucune ; il n'y a donc rien à excuser « comme une partie d'une Run Command » |
| `Microsoft.Compute/virtualMachines/write` | la VM | le profil d'OS, `userData`, `customData`, une identité attachée, un disque attaché. **Mesuré (H7, 12/11)** : l'identité attachée et le disque attaché n'apparaissent pas sous `userAssignedIdentities/assign/action` ni sous `attachDetachDataDisks/action` ; l'hypothèse, non lue, est qu'ils s'écrivent ici. Cette ligne les prend : toute écriture de la VM compte |
| `Microsoft.Compute/virtualMachines/attachDetachDataDisks/action`, `…/reimage/action`, `…/redeploy/action` | la VM | un disque ou un état remplacé hors du restore. `attachDetachDataDisks/action` n'a pas été lue le 12/11 (H7) : elle reste dans la table, `virtualMachines/write` prend le disque attaché |
| `Microsoft.Compute/disks/write`, `…/beginGetAccess/action` | chaque disque de la VM (et de `disks_at_isolation`, §8) | un disque de la VM écrit, ou exporté par un SAS. Un `beginGetAccess` refusé sous le code `Conflict` compte (décision du 02/12, ci-dessus) |
| `Microsoft.SerialConsole/serialPorts/connect/action` | **enfant** : `<vm>/providers/Microsoft.SerialConsole/serialPorts/<n>` (hypothèse, H6) | une console interactive sur la VM |
| `Microsoft.Network/networkInterfaces/write` | chaque carte de la VM | une carte changée : une adresse, une IP publique, un autre NSG |
| `Microsoft.Network/publicIPAddresses/join/action` | l'IP publique, ou la carte (hypothèse, H7) | une IP publique posée sur la carte |
| `Microsoft.Network/networkSecurityGroups/securityRules/write`, `…/networkSecurityGroups/write` | **enfant** : la règle `<nsg>/securityRules/<nom>`, ou le NSG | un port ouvert devant la VM. **Sur un NSG partagé**, seule une règle qui couvre la VM compte : sa destination (entrante) ou sa source (sortante) contient une adresse de la VM, ou `*`, `VirtualNetwork`, un préfixe qui la contient, une ASG d'une de ses cartes. Une règle visant une autre VM d'un NSG partagé n'est pas un geste sur celle-ci, **si elle ne la couvrait pas avant** (ISO14, R-E11) : une écriture se juge sur l'ancien contenu de la règle autant que sur le nouveau ; un refus qui couvrait la VM, redirigé ailleurs, compte (« covered the VM before it was rewritten ») ; l'ancien contenu inconnu compte (§4.3, « Ce que la règle couvrait avant le geste ») |
| `Microsoft.Network/networkSecurityGroups/securityRules/delete` (Q16) | **enfant** : la règle `<nsg>/securityRules/<nom>` | une règle retirée : un refus retiré rouvre un port. Sur un NSG qui gouverne la VM seule, il compte toujours. **Sur un NSG partagé**, il ne compte pas seulement si la liste des règles relevée à l'isolement (`nsg_rules_at_isolation`) montre que la règle supprimée ne couvrait pas la VM ; sans cette liste (une isolation d'avant LEV2, ou par le NSG de quarantaine), ou la règle absente de la liste, il compte. **ISO14 (R-E11)** : la suppression se juge sur le dernier contenu de la règle avant elle, jamais sur un instantané vieilli : une écriture antérieure de la fenêtre l'emporte sur la liste, et la liste ne vaut que lue dans la fenêtre et avant la suppression (§4.3) ; rien de sûr, elle compte (« what it covered when deleted is not known: it counts ») |
| `Microsoft.Network/virtualNetworks/subnets/write` (Q16) | le sous-réseau d'une carte de la VM | un NSG ou une table de routes détachés ou changés : il compte toujours |
| `Microsoft.ManagedIdentity/userAssignedIdentities/assign/action` | l'identité | une identité donnée à la VM. Non lue le 12/11 sous ce nom (H7) : elle reste dans la table, `virtualMachines/write` prend l'identité attachée |
| `Microsoft.Resources/tags/write`, `Microsoft.Resources/subscriptions/resourceGroups/write` (et les tags par `virtualMachines/write`) | la VM, ou son groupe. **Mesuré (H7, 12/11)** : les tags posés par l'API des tags s'écrivent comme enfant de la VM (`<vm>/providers/Microsoft.Resources/tags/default`) | les tags d'inscription et de zone changés (`eregion-target`, `eregion-zone`) : la zone d'une VM décide si un exercice peut lever sans probation (§5.1) |

**La lecture, ressource par ressource.** REC1b lit avec `resourceUri eq '<vm>'`. Une ressource enfant
(une extension, une Run Command managée, une règle de NSG, la console série) a son propre
`resourceUri`. **Mesuré (H9, 12/11)** : le filtre n'est pas exact, la lecture de la VM rend aussi ses
enfants (extensions, `providers/tags`, Run Command managées) et celle du NSG rend ses règles ; une
lecture exacte tient en une page, celle du groupe en deux, loin de la borne de 20. Sous l'identité
d'Imladris, la lecture du groupe a rendu un HTTP 500 `MultipleErrorsOccurred` : une lecture en échec,
donc illisible, jamais vide. La lecture de LEV2 reste la même, et un événement lu deux fois compte une
fois (`eventDataId`) :
- **une lecture exacte par ressource** : la VM, chaque carte, chaque disque, chaque NSG qui la
  gouverne, et l'identité qu'elle porte ;
- **une lecture du groupe de la VM** (`resourceGroupName eq '<rg>'`), filtrée par le code sur les
  enfants de la VM et de ses NSG (le préfixe de leur id, insensible à la casse) ; et celle du groupe
  de chaque NSG ou carte qui vit ailleurs ;
- **chacune avec sa propre borne** : 20 pages, comme REC1b. Une lecture coupée rend les acteurs
  **illisibles** (cas 5). La lecture d'un groupe chargé peut dépasser la borne : c'est une retenue,
  dite, et la borne se mesure au banc (H9) ;
- **une opération dont l'événement ne nomme pas la ressource attendue** (H7) se cherche par la lecture
  du groupe. Mesuré le 12/11 : `userAssignedIdentities/assign/action` et
  `attachDetachDataDisks/action` ne sont rendues par aucune lecture sous ces noms. Elles restent dans la
  table (un nom de plus ne coûte rien), et `virtualMachines/write`, qui compte toujours, prend l'identité
  et le disque attachés, si l'hypothèse tient ; sinon, ils sont un vecteur que le plan de contrôle ne voit
  pas, et la probation le couvre (§4.7).

**Hors de la table**, et donc pas des gestes : la lecture, le démarrage, l'arrêt, la désallocation
(ils ne posent rien dans la VM), et les sauvegardes. La liste est fermée et vit dans l'adaptateur : une
opération qui manque se signale par un lot, jamais par le modèle.

### 4.2 Qui n'est pas un tiers

Un **tiers**, c'est tout appelant (`caller`, `claims.appid`, `claims.oid`, comparés comme REC1b les
compare) qui n'est pas l'un de ceux-ci, **pour ce geste-là**. Aucun appelant n'est excusé pour
tout : chacun ne l'est que pour ses propres opérations, sur ses propres cibles, dans sa fenêtre. C'est
la règle d'AL1 et de SID1 (`glorfindel/providers/azure/activity.py`, son en-tête), reprise telle
quelle. Une Run Command v1 n'écrit aucune extension (mesuré, H7, 12/11) : une extension n'est jamais
excusée comme une partie d'une Run Command.

| Appelant | Comment il est connu | Quand il n'est pas un tiers |
|---|---|---|
| Glorfindel (la watch, Imladris) | `GLORFINDEL_OWN_CALLERS`, `AZURE_CLIENT_ID` | pour une opération que ses capacités déclarent (`CAPABILITIES`, `glorfindel/providers/azure/capabilities.py`), sur une cible que son état nomme comme sienne (`owned_target`, `activity.py:193` : le NSG de quarantaine, une règle d'une isolation, d'un blocage ou d'une probation, une carte mise en quarantaine). Sa Run Command, seulement la coupure d'une isolation de son état, dans `drains_at` (SID1), ou celle des sessions d'une adresse qu'il a bloquée sur cette VM (ISO6b : les `drains_at` de l'entrée du blocage, `block_drains` ; un blocage levé depuis les oublie). Tout autre geste sous son identité est un tiers, et la carte le dit en critique : son identifiant est peut-être dans d'autres mains |
| un principal qui restaure | `GLORFINDEL_RESTORE_PRINCIPALS` | pour la neutralisation (la dernière Run Command réussie avant le job, après l'isolement, la règle de REC1b ; son opération entière, par le principal qui a fait son `Succeeded` et lui seul : ce `Succeeded`, et son `Started` et son `Accepted` sous l'`operationId` que son `correlationId` nomme, entre l'isolement et ce `Succeeded` — LEV3c, ci-dessous) et pour le restore lui-même (les écritures de la VM et de ses disques pendant le job). Tout autre geste, ou hors de ces moments, est un tiers |
| Azure Backup | l'identifiant public de son application, déjà lu par AL2 (`docs/glorfindel.md`, « Les points de restauration, Azure Backup exclu ») ; reste l'hypothèse H4 : c'est lui qui écrit les disques d'un « Replace disks » | pendant le job seulement, de son début à sa fin, et pour les écritures de la VM et de ses disques |
| Orodruin | `GLORFINDEL_INJECTOR_PRINCIPALS` (nouveau : la sortie `principal_id` d'`infra/orodruin`, dans `host.env` ; `make orodruin-principal` l'imprime, INJ1) | **dans une fenêtre d'exercice prouvée qui nomme la VM** (§5), en zone `bench` ou `twin`. Hors d'elle, Orodruin est un tiers : son identité volée agit comme une autre |
| un appelant attendu, déclaré par l'opérateur | `lift.expected_callers` (nouveau, dans `glorfindel-config.yaml`), **par opération** (Q6) | pour les opérations que l'opérateur lui a déclarées, et elles seules. **Jamais** pour une Run Command (v1 ou v2), une extension VMAccess, `AADSSHLoginForLinux` ou `AADLoginForWindows`, ni `beginGetAccess` : du code dans l'invité, un accès remis ou ouvert, un disque exporté ne sont jamais la routine. La carte le dit toujours : « X, attendu pour <opération>, a agi à T » |

**Pourquoi des appelants attendus.** Chez un client, un pipeline écrit la VM ou ses cartes chaque
semaine, et une politique `DeployIfNotExists` y pose l'agent de supervision par une extension. Sans
cette liste, chaque incident réel sur une telle VM serait une porte « ouverte », et la levée seule par
défaut ne servirait jamais. Une liste **par opération** borne le prix : un pipeline excusé pour
`virtualMachines/write` ne l'est pas pour une Run Command. Le prix restant est écrit : **un appelant
attendu dont l'identité est volée passe pour attendu, pour ses opérations déclarées**. La carte le
nomme toujours, et la probation couvre ce cas comme un vecteur dans l'invité.

**La neutralisation, entière, par son `correlationId`** (LEV3c, #1884). Le journal de deux restaurations
du banc, relu le 08/12 (Q19, 18 opérations sur 18), donne la forme d'une opération asynchrone : son
`Started` et son `Accepted` sous un `operationId` A, son `Succeeded` sous un `operationId` B qui lui est
propre, dont le `correlationId` est A. Lue par son seul `operationId`, la neutralisation n'excusait que
son `Succeeded` : son `Started` et son `Accepted` restaient d'un tiers, et la porte se disait ouverte à
chaque restauration. La porte lit désormais le `correlationId` de chaque geste (`observed_actors`) ;
la neutralisation excuse, du principal qui a fait le `Succeeded` et de lui seul, sous B (son propre
`operationId`) ce `Succeeded` seul, et sous A (le `correlationId` de ce `Succeeded` ; sans lui, A est B) son
`Started` et son `Accepted` seuls, entre l'isolement et l'instant de ce `Succeeded`. Un `Failed` sous A, ou
un `Started` sous A avant l'isolement ou après le `Succeeded`, reste un geste comme un autre (relecture 1 :
si l'`operationId` était au choix d'un client, le `Started` et le `Failed` d'une commande antérieure rangés
sous A ne seraient pas excusés). Les deux identifiants sont lus sans tenir compte de la casse, comme la
watch des restaurations les lit. Une autre opération qui porte le même `correlationId` n'est jamais excusée :
un client peut le choisir (`x-ms-correlation-request-id`), seuls ces deux `operationId` comptent. Une autre
commande du même principal, sous un autre `correlationId`, est un geste comme un autre ; un autre
principal, même déclaré parmi ceux qui restaurent, n'est jamais excusé pour elle. Une Run Command refusée
par la plateforme (son `Started` et son `Failed` sous un même `operationId`) reste hors des gestes (REC1b).
Mesuré par `tests/unit/test_lift.py` (M5693, M5694, M5696, M5697).

### 4.3 La fenêtre

**De 7 jours avant le point restauré jusqu'à maintenant** (`lift.lookback_days`, 7 par défaut, au
plus 90 : la rétention du journal d'activité). Q4.
- **Pourquoi avant le point** : un geste d'avant le point est dans le disque restauré. Un geste
  d'après le point a eu lieu sur la VM qui vient d'être restaurée.
- **Pourquoi 7 jours** : le point est en général de la veille (une sauvegarde quotidienne). Une
  intrusion qui précède le chiffrement de quelques jours y entre. Une plus ancienne échappe au plan de
  contrôle, comme un vecteur dans l'invité : la probation la couvre.
- **La lecture est bornée** comme celle de REC1b : au plus 20 pages, une page de plus est une erreur.
  Une lecture coupée ou en échec rend les acteurs **illisibles** : retenue, cas 5.
- **« Maintenant », pas avant la marge** : la lecture qui décide se fait après la fin du job plus
  `lift.log_settle_s` (§3.1). Ce qui arrive plus tard encore est pris par la relecture ci-dessous.
- **Pendant la probation, la porte est relue** à chaque passe, sur la fenêtre jusqu'à la levée : un
  geste d'un tiers d'avant la levée, arrivé en retard au journal, est découvert. C'est un fait du plan
  de contrôle : une carte `probation_signal` qui dit « une porte découverte après la levée », jamais
  une réisolation seule (Q13).

**Ce que la règle couvrait avant le geste** (ISO14, R-E11). Sur un NSG partagé, une règle se juge sur
son contenu d'avant le geste autant que sur celui d'après, sans aucune lecture de plus :
- **le dernier contenu connu avant le geste l'emporte** ;
- les opérations antérieures de la même règle dans la fenêtre déjà lue, la plus récente
  d'abord : une opération aboutie (`Succeeded`) dit le contenu ; une suppression aboutie dit « absente » ;
  une opération dont l'aboutissement n'est pas connu (seulement commencée, en échec, ou au même instant)
  ne tranche que si elle a pu couvrir la VM, sinon on remonte ;
- la liste notée à l'isolement (`nsg_rules_at_isolation`), sûre seulement si elle a été lue
  dans la fenêtre et avant le geste (`@listed_at`, à 120 s près pour l'écart des horloges), est plus
  récente que toute opération plus ancienne qu'elle : quand on remonte jusqu'à une telle opération (ou
  jusqu'à une opération dans la marge de 120 s autour de la liste, l'ordre des deux n'étant pas sûr), une
  liste qui dit « couvrait » ou « illisible » l'emporte (ISO14, correction de la relecture 1 : un
  `networkSecurityGroups/write` qui porte les règles en ligne change la règle sans opération sur elle) ;
  une liste qui dit « ne couvrait pas » laisse la remontée continuer, comme avant elle : une opération
  plus ancienne qui couvrait, ou inconnue, compte encore (jamais un geste de moins) ; une règle absente
  d'une liste sûre n'existait pas, une entrée d'une autre forme est illisible et compte ;
- rien de sûr : l'avant est **inconnu, et il compte** : un geste de plus, jamais un de moins. La carte
  le dit, en anglais et échappée : « covered the VM before it was rewritten », « covered the VM before
  it was deleted », ou que ce qu'elle couvrait n'est pas connu.

Le coût, mesuré (`test_door_rewritten_rule.py`) : un pipeline du client qui réécrit chaque jour une
règle d'un NSG partagé, visant une autre VM, a sa première écriture de la fenêtre d'avant l'isolement
comptée inconnue ; son auteur garde ses droits, la levée est retenue (`lift_door_open`) sauf s'il est
dans `lift.expected_callers`. **Ce « une fois » suppose que le journal d'activité porte le corps de
requête de chaque écriture** (`properties.requestbody`) : ce n'est pas mesuré ([`banc-lev2.md`](../banc-lev2.md),
geste 11). Sans corps, ce que chaque écriture a laissé est inconnu : **chaque écriture du pipeline
compte**, aussi après l'isolement (la liste qui dit « ne couvrait pas » ne retire pas une opération
inconnue plus ancienne), sauf `lift.expected_callers`. Tranché A par Jonathan le 07/12 : l'inconnu compte, ce qui est codé (le
sens prudent : une levée retenue de trop, jamais une de moins ; le pipeline se déclare une fois dans
`lift.expected_callers`, par opération) ; l'inconnu d'avant l'isolement qui ne compterait pas (B) et la
relecture plus loin (C) sont écartés. La présence du corps de requête reste à mesurer au banc (geste 11). Un état d'isolement d'avant ISO14 (sans `@listed_at`) rend l'avant inconnu.

**L'écart dit sur la carte** (la persistance possible) : le point restauré, la première activité
suspecte connue (la première détection, le premier geste d'un tiers) et l'écart entre les deux. Un geste
de tiers **avant** le point est dit en rouge : « le disque restauré porte peut-être ce qu'il a posé ».
Ce n'est pas une retenue de plus : la règle de `--before` (REC1) reste celle de la détection, et un
administrateur légitime d'avant le point ne bloque pas la levée. Une persistance que le plan de
contrôle ne voit pas est le rôle de la probation.

### 4.4 Le tiers garde-t-il ses droits

**Lu en lecture seule, avec le Reader qu'Imladris tient déjà sur le groupe du banc** (`infra/glorfindel-host/main.tf:203`).
`Microsoft.Authorization/*/read` est sous `*/read`. **Aucun droit n'est ajouté à Imladris**, ni dans ARM ni
dans Graph (décidé par Jonathan, Q11) : le module Graph reste en `GET` seul
(`glorfindel/providers/azure/graph.py`, tenu par `tests/unit/test_identity_plan.py`).

1. **Les attributions qui touchent la VM**, lues **à chaque portée où un geste du §4.1 se fait** : la VM,
   chaque carte, chaque disque, chaque NSG qui la gouverne (souvent dans un autre groupe), l'identité
   qu'elle porte. `GET {portée}/providers/Microsoft.Authorization/roleAssignments`. Une liste à une
   portée rend aussi celles des portées au-dessus, le groupe et l'abonnement (**H1, mesurée le 12/11,
   tient** : sur la carte, les disques, le NSG et le sous-réseau, chaque lecture a rendu les attributions
   héritées, 14 sur 14). Une portée qu'Imladris ne lit pas (le NSG d'un autre groupe, sans Reader) est
   **illisible**.
2. **Leurs définitions** : `GET …/roleDefinitions/{id}`. Une attribution donne la porte si sa
   définition tient, **à la portée de l'attribution** :
   - une des opérations du §4.1 ;
   - **ou un droit qui en redonne un** : `Microsoft.Authorization/roleAssignments/write` (Owner, User
     Access Administrator, Role Based Access Control Administrator), ou
     `Microsoft.Authorization/roleDefinitions/write` (réécrire une définition qu'il tient déjà). Un tiers
     qui garde ce droit se rend la porte quand il veut : ses droits sont **tenus**.

   La lecture est celle d'`action_held` : les jokers, les `notActions` et les `dataActions`.
3. **Le principal** : on garde les attributions dont le `principalId` est un des identifiants du tiers.
   Une attribution **à un groupe** (`principalType: Group`) qui donnerait la porte ne se rattache pas au
   tiers sans lire l'appartenance, ce qu'Imladris ne fait pas.
4. **Le verdict des droits** :
   - **tenus** : une attribution directe au moins donne une opération du §4.1, ou un droit qui en
     redonne un ;
   - **absents** : chaque portée est lue entièrement, aucune attribution directe ne donne la porte, et
     **aucune attribution à un groupe** ne la donnerait non plus ;
   - **illisibles** : une lecture échoue, une portée échappe à Imladris, ou un chemin ne se lit pas (ci-dessous).

**Ce qui est illisible depuis Imladris**, et fait donc une retenue avec une carte quand le tiers est là
(décidé par Jonathan, Q11) :
- **un droit qui passe par un groupe**, caché ou non : une attribution à un groupe qui donnerait la
  porte, dont Imladris ne lit pas les membres ;
- **une éligibilité PIM**, à un rôle (`roleEligibilityScheduleInstances`) ou **à un groupe** (PIM pour
  les groupes, dans Entra, qu'Imladris ne lit pas) ;
- **la propriété d'un groupe** qui porte la porte : le propriétaire s'y ajoute quand il veut. Elle se
  lit dans Graph : illisible ;
- **un groupe d'administration** : une attribution au-dessus de l'abonnement, que BNC1 dit déjà ne
  pas lire ;
- **un principal supprimé** : un objet supprimé reste restaurable depuis la corbeille d'Entra
  (30 jours, d'après la documentation, hypothèse H11), avec ses attributions orphelines qui reprennent
  effet. Ses droits sont **illisibles**, et la quarantaine reste ; seul un humain lève. Ils ne sont
  lus **absents** que lorsque **toutes** les portées du point 1 ont été relues entièrement sans aucune
  attribution à ce `principalId`, directe ou orpheline : restauré, il ne retrouverait rien. La carte le
  dit : « principal supprimé, restaurable ; supprimer ses attributions orphelines ferme la porte ».

**Un tenant sans PIM** (H2, mesurée le 12/11 ; **décidé par Jonathan le 02/12**). La lecture des
éligibilités à un rôle (`roleEligibilityScheduleInstances`, sous `*/read`) a rendu, à chaque portée du
banc, un **HTTP 400 `AadPremiumLicenseRequired`** : le tenant n'a pas la licence Entra ID P2, et sans
elle aucune éligibilité PIM ne peut exister. Ce 400, **sur ce code exact seulement** et sur la première
page de la lecture, vaut « **aucune éligibilité possible** » : une liste vide, lue entière, et la carte
et le journal disent « pas de licence PIM ». Tout autre 400, un 403, un 500, ou ce code sur une page
suivante reste **illisible** et retient la levée. C'est la lecture que fait déjà l'inscription (IDI1p,
`eregion_core/inscription.py`, `NO_PIM_LICENSE`). Écartée : lire ce 400 comme « droits illisibles », qui
aurait retenu toute levée dans un tenant sans P2, le banc compris.

**Hors de portée, et dit** : `Microsoft.Authorization/elevateAccess/action`, l'élévation d'un
administrateur général d'Entra au rôle User Access Administrator sur tout le tenant. Elle ne s'attribue
pas, aucune lecture d'ARM ne la montre, et un administrateur général peut toujours rouvrir la porte. La
carte le rappelle ; c'est un risque du tenant, pas de la VM.

**Ce qui ne fait que retirer** : une attribution de refus (`denyAssignments`), une condition ABAC, un
verrou. Ignorés, ils peuvent faire lire « tenus » ce qui ne l'est plus. C'est le sens prudent.

**Le prix, et sa mesure.** Chez un client, un groupe porte presque toujours un rôle qui écrit les VM
(« Contributeur » sur l'abonnement, à un groupe d'administrateurs). Sans lire l'appartenance, **tout
tiers retient la quarantaine dès qu'un tel groupe existe** : la levée seule ne sert alors qu'aux
incidents sans tiers au plan de contrôle (le vecteur dans l'invité, le cas le plus courant). Jonathan
l'accepte (Q11) : la carte dit le groupe, et la levée humaine en probation reste à un clic. **LEV7 mesure
au banc** combien de levées cette lecture retient. Si c'est trop fréquent, une lecture d'appartenance
viendra plus tard, par **l'identité Graph dédiée prévue à la 0.6.2**, jamais par l'identité d'Imladris.

**Pourquoi « illisible » retient** : la règle « un fait absent fait une carte, jamais une levée » est
celle de REC1. Un tiers a agi : la porte a existé. Une levée seule sur une lecture incomplète serait la
seule levée du projet faite sur ce qu'on n'a pas lu.

### 4.5 Ce que dit la carte, et le plan d'IR1a

La carte `lift_door_open` (action `review_door`, rien d'approuvable en un clic tant que la porte est
ouverte) dit :

- **qui** : le tiers, comme `make bench-report` dit un appelant. Son rôle s'il est connu (un humain, une
  application), son identifiant masqué dans le texte public, entier dans la console ;
- **quoi, quand** : chaque geste du §4.1, son heure, son statut, et sa place par rapport au point ;
- **ses droits** : chaque attribution qui donne la porte (le rôle, la portée), ou ce qui ne se lit
  pas ;
- **le plan**, dans la forme d'IR1a (§3.2 de `reponse-identite.md`), écrit par le code depuis la
  lecture, jamais par le modèle :
  1. **retirer l'attribution**, pour chacune : `az role assignment delete --ids <id>`. C'est une étape
     pour l'humain, avec son propre compte : retirer un rôle Azure demande Owner ou User Access
     Administrator, qu'aucune identité d'Eregion ne tient. C'est la même règle qu'IR1 (« À côté :
     l'attribution d'un rôle Azure … hors d'IR1 ») ;
  2. **couper l'identifiant** :
     - pour un principal de service : la rotation ou le retrait de ses identifiants. Un verbe de
       l'exécuteur d'identité (`entra_remove_credential`) quand il est inscrit et qu'IR1c existe ;
       sinon une étape ;
     - pour un utilisateur : `entra_revoke_sessions`, dans les mêmes conditions ;
  3. **Verify** : relit les droits (§4.4) et dit « held », « not held » ou « unreadable ».
- **les disques d'origine** (§8) et le point restauré ;
- **l'enquête pendant la quarantaine** : l'accès forensique (`isolation.forensic_sources`), pour
  entrer dans la VM sans la lever.

### 4.6 Quand la porte se referme

- **La watch relit les droits à chaque passe** (`GLORFINDEL_RECOVERY_INTERVAL_S`, 60 s), tant que la
  carte attend. Verify ne fait que relire plus tôt, à la demande.
- **Relus absents**, la watch attend encore `lift.settle_s` (600 s par défaut), puis relit une
  dernière fois et lève, en probation (en `non_disruptive`), ou change la carte en « Lift into
  probation » (en `human_only`). Le délai couvre **la propagation d'ARM** : ARM évalue les attributions
  à chaque requête, avec un cache, et la documentation de Microsoft dit qu'un changement peut prendre
  jusqu'à 10 minutes (hypothèse H3, à mesurer). Un jeton déjà émis ne porte pas les rôles d'ARM : il ne
  garde pas un droit retiré au-delà de cette propagation.
- **La vie d'un jeton** est un autre sujet : un jeton d'Entra vit 60 à 90 minutes par défaut, et
  survit à la révocation des sessions (`reponse-identite.md`, §0). Il sert à Graph et aux autres API
  qu'il ouvre, pas aux rôles d'ARM retirés. La carte le dit, pour les étapes d'identité du plan (§4.5),
  et la probation couvre ce qui reste.
- **Un nouveau geste du tiers** pendant ce temps : la carte le dit, et le délai repart.

Le replay fait lever une minute après la révocation ; ce délai l'allonge à dix (§13).

### 4.7 Ce que la porte ne voit pas

- **Un vecteur dans l'invité** (une faille applicative, un mot de passe faible, une clé SSH volée) :
  il n'écrit rien au plan de contrôle. Seules la probation et la réisolation le couvrent. C'est la
  limite de l'issue, écrite.
- **L'identité de la VM elle-même** : un attaquant dans l'invité prend un jeton par l'IMDS (la
  quarantaine le refuse, L17 ; la VM en probation, non) et agit ailleurs sous l'identité de la VM.
  Ses gestes sur **d'autres** ressources ne sont pas dans le journal de la VM. Proposé, hors de LEV1 :
  dire sur la carte si la VM porte une identité, et ses droits.
- **Les connexions Entra aux VM** (`virtualMachines/login/action`) : ce sont des `dataActions`, que le
  journal d'activité ne porte pas. Les droits qui les donnent sont lus (§4.4), les connexions non.
- **Bastion** : une session par Bastion s'écrit dans les journaux de Bastion, pas dans celui de la VM
  (hypothèse). Elle est donc vue comme un vecteur dans l'invité.

---

## 5. L'exercice prouvé

### 5.1 Trois faits, chacun avec son auteur

| Fait | Son auteur | Ce qui le tient |
|---|---|---|
| **une fenêtre d'exercice qui nomme la VM**, tirée du canal d'Orodruin (`note_pulled`, `eregion_core/exercise.py:371`), qui couvre la première détection de l'incident | Orodruin, ou l'opérateur (les deux seuls rédacteurs du conteneur `exercises`, `infra/orodruin/main.tf`) | les bornes de B2 et de SEC-A1 : durée, avance, chaîne, VM inscrite. **Une étiquette, pas une preuve** |
| **les gestes de l'attaque sur cette VM, sous l'identité d'Orodruin, dans la fenêtre**, lus au journal d'activité (au moins un geste du §4.1, une Run Command pour T1486 ou T1136.001) | ARM, qui écrit seul le journal | `GLORFINDEL_INJECTOR_PRINCIPALS`, comparé comme REC1b compare |
| **aucun tiers** sur la VM pendant toute la fenêtre de lecture (§4.3), et **aucun geste d'Orodruin hors d'une fenêtre** qui nomme la VM | ARM | la lecture du §4 |

**Et la zone** : la VM est en zone `bench` ou `twin`, lue sur ses tags et ceux de son groupe par la
watch (O0, `eregion_core/inscription.py`). Des tags se changent : la zone est donc **notée à
l'isolement** dans l'état (`zone_at_isolation`), relue à la levée, et **la plus prudente des deux**
l'emporte (`production`, puis `twin`, puis `bench`) ; une zone illisible vaut `production`. Une écriture
des tags de la VM ou de son groupe est un geste (§4.1) : sous un tiers, c'est la porte. **En
`production`, le verdict « exercice » n'existe pas** :
un restore y suit toujours la règle d'un incident réel. La règle de production n'y admet ni panne ni
technique destructive, donc aucun exercice n'y mène à un restore ; une fenêtre qui le dirait ment. Et
une levée sans probation sur une charge réelle ne doit jamais reposer sur l'identité d'Orodruin, qui
écrit aussi la fenêtre (§9).

**La cible de la demande** : la watch ne lit jamais la demande de Dagorlad (`docs/dagorlad.md`, « Il
ne voit pas le plan »), et LEV1 ne change pas ça. La cible prouvée est celle de la fenêtre, qu'Orodruin
écrit depuis le fil de la demande. Le journal d'activité, lui, prouve que l'identité d'Orodruin a agi
**sur cette VM**, et pas sur une autre.

**Une fenêtre locale** (une watch de poste, sans canal) : elle vaut **pour le développement seulement,
jamais sur Imladris**. Sur Imladris, seule une fenêtre tirée du canal compte pour la preuve ; une fenêtre locale y
est refusée pour le verdict « exercice », dite. Sur un poste, la preuve repose sur le seul journal
d'activité : les gestes de l'identité qui lance l'injecteur (`GLORFINDEL_INJECTOR_PRINCIPALS`, sur ce
poste) dans la fenêtre. Sans principal configuré, aucun exercice n'est jamais prouvé : chaque restore
suit la règle d'un incident réel, ce qui est le sens prudent.

### 5.2 Ce qui défait la preuve

- **Un tiers** dans la fenêtre de lecture : pendant un exercice, un vrai intrus a pu agir. La levée
  suit alors la règle d'un incident réel (cas 5 ou 8).
- **Orodruin hors de sa fenêtre** : un geste de son identité qui n'est couvert par aucune fenêtre
  nommant la VM. Son identité est alors lue comme celle d'un tiers.
- **Une fenêtre refusée** par B2, ou absente : il n'y a pas d'exercice.
- **Une panne de Gothmog** (Chaos Studio) agit sous l'identité de l'expérience de Chaos Studio, pas
  sous celle d'Orodruin. Elle ne mène pas à un restore aujourd'hui (le run de reprise `x-reprise`
  restaure une VM détruite, sans quarantaine). Si un jour elle y mène, l'identité de l'expérience
  devra être déclarée comme celle d'Orodruin : hors de LEV1.

### 5.3 L'option « comme un incident réel »

**Pour éprouver la probation au banc**, un exercice doit pouvoir suivre le chemin d'un incident réel.
Sinon, un exercice prouvé lève sans probation, et la probation ne se mesure jamais.

- **Où elle se pose** : par fil, dans la demande de Dagorlad. Une case « as a real incident » sur un
  fil, puis la commande `make orodruin-exercise REQUEST=…`. Orodruin l'écrit dans la fenêtre,
  `as_real: true`, avec l'identifiant de la demande.
- **Ce qu'elle fait** : l'exercice reste prouvé (§5.1), mais le cas 4 ne s'applique pas. La règle
  passe à la porte, puis à la probation.
- **La porte, pendant un exercice « comme un incident réel »** : Orodruin a agi, et garde ses droits
  (c'est l'injecteur du banc). Compté comme un tiers, il retiendrait toujours la quarantaine, et le
  scénario « vecteur dans l'invité » ne se jouerait jamais. Il n'est donc **pas un tiers dans sa
  fenêtre prouvée** (§4.2), comme pour un exercice ordinaire ; tout autre appelant l'est. C'est plus
  prudent que le cas 4, qui lève sans probation : l'option n'enlève aucune garde.
- **Le scénario « porte ouverte »** se joue alors autrement : un **second principal du banc**, déclaré
  pour ça, agit sur la VM avant l'attaque (Q7). Ce n'est pas dans le premier exercice de LEV7.
- **Forgée, elle ne retire jamais une garde** :
  - une fenêtre qui dit `as_real: true` à tort rend la levée plus prudente (une probation au lieu d'une
    levée sans probation) ;
  - une fenêtre qui l'omet à tort laisse un exercice prouvé, qui demande toujours les faits du §5.1 ;
  - le champ est fixé à la première lecture de la fenêtre, comme ses autres champs (SEC14, une fenêtre
    revue ne change que sa fin).

**Ce que LEV6 a posé (05/12, #1668)** — la case, de Dagorlad à la fenêtre :

- **dans la console** : une case « as a real incident » par fil du plan, tant que la demande n'est pas
  écrite. La page envoie `as_real: true` pour un fil coché, et rien pour les autres. La route refuse un
  `as_real` qui n'est pas un booléen JSON (`"true"`, `1`, `null` : 400, rien d'écrit). Le suivi dit la
  case de la demande et celle de la fenêtre, et leur désaccord : une demande cochée dont la fenêtre ne
  le dit pas suit la règle de l'exercice, sans probation seulement si l'exercice est prouvé (§5.1) — le
  chemin, jamais une issue que la page ne connaît pas (LEV6b). Deux fils de la même paire, la casse de la
  cible mise à part, sont refusés avant le plan : un 400 qui le dit, rien d'écrit (LEV6b). Tout passe par
  `esc()`, aucun script en ligne (#254) ;
- **dans la demande** (`eregion_core/exercise_request.py`) : `as_real` est un champ facultatif d'un fil,
  un booléen strict, écrit seulement quand il est vrai. Un Orodruin plus ancien refuse donc une demande
  cochée, au lieu de perdre la case sans le dire. `make orodruin-exercise` montre « · as a real
  incident » sur le fil, avant la confirmation ;
- **chez Orodruin** (`exercise_runner.argv_for`) : `--as-real` à l'injecteur d'un fil coché, et à lui
  seul. `annatar wire --as-real` et `gothmog run --request … --as-real` ; `gothmog run --as-real` sans
  `--request` est refusé ;
- **dans la fenêtre** (`exercise.open_window`) : `as_real: true` à côté de l'identifiant de la demande,
  jamais sans lui. Un run seul ne le porte jamais ;
- **à la watch** : rien de neuf dans `glorfindel/`. LEV3 lisait déjà la case (`exercise_proof`, cas 4)
  et excusait déjà l'injecteur dans sa fenêtre, avec ou sans la case. SEC14 figeait déjà tous les champs
  d'une fenêtre à sa première lecture, `as_real` compris : la fenêtre tirée (`rewrite_refusal`) comme la
  fenêtre locale (le registre des fenêtres vues). LEV6 le prouve. Un cycle sous une fenêtre « comme un
  incident réel » reste étiqueté « exercise » (SEC4a) : la case change la levée, pas la mémoire ;
- **la preuve** : `tests/unit/test_exercise_as_real.py`, un test par sens. Posée à tort, la case donne
  une probation (cas 8) au lieu de la levée sans probation (cas 4). Omise, ou écrite autrement que
  `true`, l'exercice demande toujours le geste de l'injecteur (« label without proof »). L'injecteur qui
  garde ses droits dans sa fenêtre n'ouvre pas la porte ; un tiers qui garde les siens la retient.
  Mutants M9716–M9720, M9857, M9891 (`scripts/mutants/LEV6.py`). LEV6b (#1677) : le rendu des deux
  désaccords par le code de la page (`chronoRow`, `tests/unit/test_console_dagorlad_request.py`), et le
  refus de la même paire ; mutants M9251, M9670 (`scripts/mutants/LEV6b.py`) ;
- **ce qui reste** : `make bench-run` ne porte pas la case (§10.2, §13.8) ; un drill enregistré depuis le
  plan (« Save as drill ») ne la garde pas : un drill rejoue un exercice ordinaire.

### 5.4 Ce que le modèle ne voit pas

Ni la preuve, ni l'option, ni le verdict : rien ne passe dans le signal (§3.3), et la fenêtre ne
passe pas au modèle aujourd'hui (B2). Le test de `test_dagorlad_blind.py` a gagné ce cas (LEV6) : une
demande et une fenêtre avec `as_real`, et un message au modèle identique à l'octet. Et la case seule
(LEV6b) : la même demande cochée, sa fenêtre sans la case puis avec elle, le même message à l'octet.

---

## 6. La probation

### 6.1 Sa durée

**24 heures par défaut** (`probation.hours`, par VM possible dans `autonomy`), Q3. Le replay en
montre 6, à titre d'illustration.
- **Pourquoi 24 h** : la persistance la plus courante sous Linux se déclenche au démarrage
  (`@reboot`, une unité systemd), puis à l'heure ou au jour (cron, minuteurs systemd). 6 h prennent le
  démarrage et l'horaire, pas le quotidien. 24 h prennent les trois.
- **Ce qu'elle coûte** : les ports d'administration fermés depuis Internet un jour. L'accès par un
  bastion, un VPN ou une source étroite reste ouvert (§7.2). Et le risque de bruit d'une réisolation
  (§6.3).
- **Au-delà** : une persistance hebdomadaire échappe à la probation. La carte de fin le dit, et
  l'enquête sur les disques d'origine reste à faire.

### 6.2 La surveillance renforcée, sans toucher au prompt

« Seuils resserrés », c'est **par règle et par VM**, dans le fichier des règles, jamais dans ce que
voit le modèle :

- **Des règles de probation** : une règle peut déclarer `assets: [probation]`. Le RulePoller ne la fait
  alors tourner que sur les VM en probation. Ce sont des règles trop bruyantes en temps normal, mais
  justes sur une VM qu'on vient de restaurer après un incident :
  - un compte local créé (T1136.001) ;
  - une crontab ou un minuteur systemd changés (T1053.003) ;
  - une Run Command d'un tiers ;
  - une extension posée ;
  - une connexion sortante vers une adresse jamais vue ;
  - une écriture disque soutenue sous le seuil de `ransomware-disk-write`.

  Les règles qui existent déjà gardent leur nom (`t1136-001-local-account-creation-linux-v1`,
  `t1053-003-cron-crontab-replace`). Le lot dit lesquelles sont déjà justes partout (et restent pour
  toutes les VM) et lesquelles n'ont de sens qu'en probation.
- **Une variante de probation d'une règle** : `probation_query`, la même forme que `query`, avec un
  seuil plus bas (par exemple `ransomware-disk-write` à la moitié de son seuil). Le RulePoller fait
  tourner la variante sur les VM en probation, et la requête de base sur les autres. Une règle sans
  variante tourne telle quelle.
- **La même cadence** : `interval_s` garde son minimum de 30 s (SEC2). La probation ne rend pas une règle
  plus fréquente, elle la rend plus sensible.
- **Ce que voit le modèle** : rien de neuf. En probation, une détection ne passe pas par le modèle
  (§6.3). Hors probation, rien ne change.

La validation du fichier des règles (P1, la couche du client) admet les deux champs. Une règle de la
couche du client peut en déclarer.

### 6.3 La réisolation au moindre signal

**Décidé par Jonathan (10/11, Q1) : la réisolation est décidée par le code, sans le modèle ; en
`human_only`, c'est une carte.**

**La place exacte : en tête de `decide`**, comme les décisions construites par le code d'AL1 et de C2
(`glorfindel/agent.py`, le début de `decide` : `_is_identity` → `_identity_decision`, puis
`_is_control_plane` → `_control_plane_decision`). Dans l'ordre :
1. `_is_identity(signal)` → `_identity_decision` (inchangé : une détection d'identité ancrée sur la VM
   n'est pas un signal de la VM) ;
2. **`_in_probation(signal)` → `_probation_decision`** (nouveau) ;
3. `_is_control_plane(signal)` → `_control_plane_decision` (inchangé, pour une VM qui n'est pas en
   probation).

Le graphe route ce signal comme AL1 : **sans enquête** (`investigate` ne tourne pas, la réisolation
n'attend pas des requêtes), sans appel au modèle. `_probation_decision` construit `isolate_vm`,
`decided_by: probation`, `confidence: 0.0` (comme la décision d'AL1, `glorfindel/agent.py:1079` : le
texte du mode écrit la confiance en pourcentage, `agent.py:1543`, et un `null` le casserait), la
raison (la règle, le moment, la probation), puis résout le mode et la
préparation **par le même code que `decide`** (le mode de l'asset, `--mode`, la config illisible
tenue en `human_only`, le verrou de préparation), et passe les gardes une à une :

| Garde (`glorfindel/agent.py`) | Sur une décision de probation | Pourquoi |
|---|---|---|
| `_apply_executable_guard` (action implémentée) | **appliquée** | `isolate_vm` l'est : elle passe ; la garde reste, en cas d'erreur de code |
| `_apply_confidence_gate` | **sans objet** | aucune confiance de modèle ; la décision porte `confidence: 0.0` et `decided_by: probation`, et le cycle le dit |
| `_apply_signal_guardrail` (un indicateur de menace reconnu) | **appliquée** | une action disruptive sur un signal sans indicateur reconnu est retenue, même en probation. Chaque règle de probation (§6.2) doit déclarer ses colonnes d'indicateur (`_INDICATOR_COLUMNS`), et une règle Syslog ses motifs curés (`_CURATED_SYSLOG_PATTERNS`) : une ligne Syslog non curée (celle de `t1053-003-cron-crontab-replace`, aujourd'hui) n'est qu'une carte. Un lot qui ajoute une règle de probation le fait dans la même PR |
| `corroboration.guard` (SEC-A3b, la preuve d'une autre source) | **appliquée** | une ligne que la VM écrit elle-même, sans preuve d'une autre source pour sa cible (en attente, illisible, non corroborée, ou aucun verdict), est une carte `corroboration` ou `uncorroborated`, jamais une réisolation seule ; `not_required` (une ligne sans adresse) et `corroborated` passent (LEV4 r1) |
| `_apply_rule_ceiling` (RDW1, le plafond d'une règle) | **appliquée** | `ransomware-disk-write` ramène la réisolation au `snapshot` ; sa carte `ceiling_card` propose l'isolement en disant « The probation's code proposed 'isolate_vm', with no model », sans confiance de modèle (en anglais : ce texte n'entre jamais dans la mémoire, ENG1). Le snapshot seul ne suspend pas la probation : la règle des ports reste (LEV4 r1) |
| `_apply_attribution_guard` | **appliquée** | une détection non attribuée, ou venue d'une appliance, n'isole jamais la VM d'ancrage, en probation comme ailleurs |
| `_apply_never_block_guard` | **sans objet** | elle ne porte que sur un blocage d'adresse |
| `_apply_telemetry_guard` | **sans objet** | elle retient ce que le modèle a lu vide ; aucune requête d'enquête n'est lue ici |
| `_apply_agreement_guard` (D-1, l'accord des tirages) | **disparaît** | il n'y a pas de tirage |
| `_apply_release_precondition` | **sans objet** | la décision n'est pas une levée |
| la couche du mode (`_apply_autonomy_mode`) | **appliquée** | en `human_only`, `mode_hold` : la carte `probation_signal`, haute, poussée, l'isolement approuvable en un clic ; `probation.on_signal: card` par VM fait de même en `non_disruptive` |
| le verrou de préparation (mode effectif, L6) | **appliqué** | une VM retenue par sa préparation est en `human_only` effectif : une carte |
| `action_breaker.judge` (DJA1, le disjoncteur de la flotte) | **appliqué** | en dernier, comme dans `decide` : au-delà du seuil d'actions autonomes de la flotte, la réisolation est une carte `breaker` (LEV4 r1) |
| la garde destructive | **sans objet** | `isolate_vm` n'est pas destructive |

**Ce qui compte comme un signal** :
- une détection d'une règle, de base ou de probation, sur la VM ;
- **une détection du plan de contrôle** dont la cible est la VM, une de ses cartes, un de ses disques
  ou une règle d'un NSG qui la gouverne, **et qui couvre la VM** (le filtre du NSG partagé du §4.1).
  **Décidé par Jonathan (Q13) : c'est toujours une carte `probation_signal`, jamais une réisolation
  seule**, quel que soit le mode, l'isolement approuvable en un clic. Deux raisons, lues dans le code :
  `control_plane_operation` n'est pas un indicateur reconnu (la garde du signal la retiendrait), et la
  carte d'une détection du plan de contrôle est rangée sur sa cible, un NSG ou un disque, souvent
  `unattributed` (la garde d'attribution la retiendrait). La réisolation automatique ne repose que sur
  les détections **dans l'invité**. Les écritures de Glorfindel lui-même ne sont pas des signaux : AL1
  les écarte déjà, et la règle des ports y est reconnue (§7.3) ;
- **et seulement un signal dont le moment est après la fin du job de restore**, ou la création du
  disque OS restauré si elle est plus tôt (`os_disk_created`, lu par REC1). Pas après le début de la
  probation : la VM restaurée démarre **sous la quarantaine** (REC1 exige qu'elle tourne avant la
  levée), et une persistance `@reboot` s'y déclenche avant la levée. Sa télémétrie peut arriver après
  la levée, avec un moment d'avant ; elle compte. Une détection de l'incident d'origine, datée d'avant
  la fin du job, arrivée en retard (l'ingestion, la déduplication du RulePoller), ne réisole pas.

Une détection datée entre la fin du restore et la levée retient la levée (§3.1, cas 2) ; arrivée
après la levée, elle réisole.

**Une détection d'une règle de probation, ou d'une variante `probation_query`, ne va jamais au
modèle**, même si la probation a fini entre la requête et la décision : elle est décidée par le code.
La probation finie, c'est une carte sans action (« détection d'une règle de probation après sa fin »),
jamais un appel au modèle. Une règle de probation n'a pas été écrite pour ce que le modèle lit.

**Un exercice pendant la probation** (le T1136.001 du banc) réisole aussi : l'étiquette n'abaisse
aucune garde.

**Rien de la probation ne va au modèle, ni en mémoire.**
- **Les cycles `decided_by: probation` ne vont jamais dans ChromaDB** : `store_cycle` les écarte comme il
  écarte les cycles d'AL1 et de C2 (`glorfindel/agent.py`, la condition avant `memory.store`). Le signal
  ne porte rien de la probation : la condition lit `decided_by` dans l'état du cycle, à côté de
  `_is_control_plane(signal) or _is_identity(signal)`. Décidés par le code, ces cycles seraient servis
  au modèle comme des précédents d'une décision de données. Leur ligne de `debug.jsonl` est écrite. Un
  test le tient.
- **L'état de probation n'est jamais rangé comme une isolation ni comme un blocage** : son fichier vit à
  part (`~/.glorfindel/probation/`), et ni `_load_isolation_state` ni `_load_block_entries` ne le
  lisent. Ces deux lectures nourrissent « ## État actuel de la VM » dans `_build_user_message()`
  (`glorfindel/agent.py:3097`, `:3100`) : la probation n'y entre pas.
- **Une VM `suspended`** (réisolée pendant sa probation, §6.5) est en quarantaine : `_in_probation` est
  faux pour elle, et une détection y suit la décision ordinaire d'une VM isolée, comme aujourd'hui.
- **Le test du message à l'octet** (§3.3) s'étend : une VM en probation, puis une VM réisolée par la
  probation. Le message d'un cycle ultérieur sur elle est celui d'une VM isolée par le chemin ordinaire,
  à l'octet.

**Le risque de bruit, et ce qui le borne.**
- **Le bruit attendu** : les vérifications de l'opérateur après la levée.
  - un `sudo` d'un administrateur déclenche `sudo-privilege-escalation` ;
  - une lecture d'intégrité par Run Command peut déclencher `auditd-sensitive-root-command`.

  Ce sont des signaux vrais, sur une VM qui sort d'un incident : la règle les prend au mot.
- **Ce qui le borne** :
  - **la rareté** : seule une VM restaurée après un incident réel est en probation ;
  - **la réversibilité** : la réisolation est une isolation, levée par le même chemin ;
  - **les exceptions** qui existent déjà (`expected_sudo.admins`) ;
  - **une carte de probation qui dit comment vérifier** sans réisoler : par Run Command sous un
    principal qui restaure, ou par SSH **depuis une source étroite que le NSG du client admet** (son
    bastion, son VPN : la règle des ports ne la ferme pas, §7.2) et d'un administrateur déclaré. Le
    port 22 depuis Internet, lui, est fermé ;
  - **la mesure** : une réisolation de probation qu'un humain juge à tort compte dans « actions
    disruptives à tort », un des cinq indicateurs ;
  - **un mode de probation par VM**, `probation.on_signal: card`, qui fait de la réisolation une carte
    même en `non_disruptive`, pour une charge où le bruit coûterait trop.
- **Pas de grâce au début de la probation** : c'est la fenêtre où une persistance se manifeste, et la
  borne ci-dessus prend déjà ce qui s'est passé sous la quarantaine.

### 6.4 La fin, et les gestes

- **À la fin** (`ends_at`), la watch retire la règle des ports (§7.5) et vide l'état. Une carte
  `probation_ended` le dit. Elle se ferme seule et rappelle l'enquête sur les disques d'origine.
- **Les gestes**, par la console, le bot (montrer seulement) et la CLI :
  - `glorfindel probation status [<vm>]` ;
  - `glorfindel probation end <vm> --yes` : finir maintenant, tracé dans le journal des actions de
    l'opérateur ;
  - `glorfindel probation extend <vm> --hours N`.

  Finir n'est pas une levée : la VM est déjà en service. Le geste retire la règle des ports et la
  surveillance renforcée.
- **`glorfindel list`, la tuile de la console, `/api/state`** : un état `PROBATION · until HH:MM`,
  avec la règle des ports (posée, non posée et pourquoi).
- **L'état** : `~/.glorfindel/probation/<vm>.json` (0600, écrit entier, comme l'isolation). Il porte :
  - le `resource_id`, `started_at`, `ends_at` ;
  - l'incident : l'isolement, la première détection, le job, le point ;
  - le verdict ;
  - les placements de la règle des ports : NSG, nom, priorité, carte, adresses, ports ;
  - les disques d'origine, et le nombre de réisolations.

  Illisible, l'état ne se lit jamais comme « pas de probation » (SEC3) : la VM est traitée comme en
  probation, et la réaffirmation le dit sur une carte.

### 6.5 Une réinfection

- **La réisolation** est un nouvel isolement, **rattaché** à l'incident d'origine. La carte dit
  « Réinfection pendant la probation » et nomme les deux jeux de disques d'origine.
- **Le début de l'incident**, pour le restore suivant, reste celui de l'incident d'origine. La règle
  de `--before` (`restore_plan.incident_start`) le lit sur l'état de probation, et non à la
  réisolation : il faut un point plus ancien.
- **La levée après le restore suivant est humaine** (cas 6, Q9) : la boucle s'est corrigée une fois,
  et ne lève pas seule deux fois de suite sur le même incident. Le replay s'arrête là, sur le choix de
  l'humain : un point plus ancien, ou la quarantaine gardée pour l'enquête.
- **La règle des ports reste posée** pendant la quarantaine : inutile, mais sans danger. L'état de
  probation passe à `suspended`.
- **Une levée sans restore d'une VM `suspended`** (le signal jugé à tort, levé par un humain) :
  **la probation reprend**, pour une durée entière depuis la levée. La règle des ports, restée posée,
  est relue avant de retirer la quarantaine (§7.5). Si l'écriture de cette levée lève une erreur, la
  règle relue présente, l'ancienne, du même nom, reste posée et nommée : la levée est retenue, la VM
  reste en quarantaine, la probation repasse `suspended` (PRB1). Une VM suspendue ne quitte jamais la
  quarantaine sans probation, sauf par le geste `glorfindel probation end` (§6.4), tracé.

---

## 7. Les ports d'administration fermés depuis Internet

### 7.1 La forme de la règle

| | |
|---|---|
| **Nom** | `glorfindel-probation-<vm>-<carte>-<empreinte>`, par `_placement_rule_base("glorfindel-probation", …)` comme les isolations et les blocages (L24 : l'empreinte de la carte à la fin) |
| **Sens, accès** | entrant, **deny** |
| **Source** | le service tag `Internet` |
| **Destination** | les adresses privées de la carte, toujours. Même sur le NSG de la carte : un NSG peut gouverner plusieurs cartes |
| **Ports** | TCP 22, 3389, 5985, 5986 (`probation.admin_ports`, validés comme `isolation.forensic_ports`) |
| **Priorité** | la première libre avant la première allow large du client sur ces ports, et après ses allows étroites (§7.2) |
| **Où** | le NSG de la carte, ou celui de son sous-réseau. Un trafic doit passer les deux, un deny dans l'un suffit (`docs/design/module-isolation-iac.md`, « Faits établis ») |

**Elle n'est posée que s'il y a quelque chose à fermer** : une allow effective, depuis une source
large, sur un port d'administration, pour cette carte. C'est la lecture de préséance de L3
(`_shadowing_rules`). Sans exposition, rien n'est écrit, et la carte dit « aucun port d'administration
exposé depuis Internet ». On évite ainsi d'écrire dans le NSG d'un client pour rien : c'est une dérive
de plus pour son Terraform. Un refus du client avant cette allow ne ferme le port pour tout Internet que si
**chacun de ses champs est certain** (LEV4 r4) :

- sa source est `*`, `Any`, `Internet`, ou `0.0.0.0/0` (`::/0` en IPv6), et aucun groupe d'application : un
  refus depuis une étiquette de service (`Storage`, `AzureCloud`) ne ferme que ses plages (LEV4 r3), un refus
  depuis un groupe ne ferme que ses membres ;
- sa destination est `*`, `Any`, un préfixe qui contient l'adresse de la carte, ou `VirtualNetwork`
  (l'adresse lue est l'adresse privée de la carte, toujours dans l'espace de son VNet, LEV4 r5) ; jamais un
  groupe d'application (la carte peut n'en être pas), jamais une autre étiquette (ses plages ne se lisent
  pas ici) ;
- son protocole est `Tcp` ou `*` ; son port source est `*` (un refus depuis certains ports source laisse
  passer les autres) ; son port de destination couvre le port.

Tout autre refus ne ferme qu'une partie, ou ne se lit pas : la lecture continue, le port reste exposé et la
règle est posée. La même lecture arrête la recherche des allows étroites (§7.2) et relit la règle posée
(§7.3). Le sens est fermé, jamais un port laissé ouvert sans le dire ; le pire cas est une règle de plus, ou
une levée retenue : une allow du client qui passe une source étroite sans se lire avec certitude sur la carte
(vers un groupe d'application dont la carte est membre, par exemple) n'arrête pas la recherche, qui va jusqu'à
l'allow large d'après ; la levée est retenue (cas 7), et sa raison nomme l'allow qui ne se lit pas.

**Elle n'ouvre jamais rien** : c'est un deny, et Glorfindel n'écrit jamais d'allow pour elle.

### 7.2 Les règles du client sur ces ports

| Règle du client | Ce que fait la probation |
|---|---|
| une allow **étroite** (son bureau, son bastion, son VPN : un préfixe d'au plus /24 en IPv4, /64 en IPv6, Q10) | elle reste : la règle se pose **après** elle. Ses administrateurs gardent l'accès |
| une allow **large** (`*`, `Internet`, `0.0.0.0/0`, un préfixe plus large que le seuil) | la règle se pose **avant** elle, à la première priorité libre. Une règle du client n'est jamais déplacée (L3) |
| un deny déjà en place sur ces ports depuis Internet | rien à poser |
| aucune priorité libre entre les deux, sur aucun des deux NSG | **rien n'est posé**, et c'est une retenue (§3.1, cas 7) : « ports d'administration exposés, la règle ne trouve pas de place : <la règle du client> ». Un humain peut lever en probation, ports ouverts, en le sachant |
| une allow large **avant** une allow étroite, sur les mêmes ports | **rien n'est posé** sur ce NSG : un deny avant l'allow large couperait aussi la source étroite, que le client admet. Sur l'autre NSG, la règle se pose si elle y trouve sa place ; sinon, la retenue du cas 7, qui le dit. LV5 tient : la probation ne coupe jamais une allow étroite |
| `isolation.forensic_sources` | elles vivent dans le NSG de quarantaine, qui part à la levée. Pendant la probation, l'accès des enquêteurs est celui que le NSG du client admet. S'il ne les admet que par une allow large, la règle des ports les coupe : la carte de probation le dit, avec la sortie (`glorfindel probation end`, ou une allow étroite du client) |

**Deux NSG** (celui du sous-réseau, puis celui de la carte : Azure les lit l'un après l'autre, les deux
doivent laisser passer). Une source étroite admise **sur l'un** passe souvent l'autre par une allow
large : le bureau nommé sur le NSG du sous-réseau, puis `ssh-any` sur celui de la carte. Un deny posé
avant cette allow large couperait le bureau. La règle lit donc les sources étroites de **toute la
chaîne**, port par port : sur un NSG, une allow large qui laisse passer une source étroite admise
ailleurs compte comme une étroite (la règle se pose après elle, ou pas sur ce NSG). Dans l'exemple, la
règle va sur le NSG du sous-réseau, entre le bureau et son allow à tous ; si aucun des deux n'a de place,
c'est la retenue du cas 7. La relecture après la pose, et la réaffirmation (§7.3), lisent ces sources
comme la pose les a lues ; elles ne comptent une allow large avant la règle que sur les ports que
la chaîne laisse ouverts : un RDP ouvert à tous sur la carte mais fermé par le sous-réseau n'atteint rien,
il ne retient plus la levée (LEV4 r2). La machine tire un NSG de sous-réseau à part (ouvert à tous, ou le bureau
avant ou après cette allow) et cherche elle-même une priorité qui ferme Internet sans couper le bureau
(LV2, LV5, LV7, §10.1).

Le seuil « étroit » est tranché (Q10) : au plus /24 en IPv4 (256 adresses, le même nombre que le
plafond des sources forensiques, `config.validate_forensic_sources`) et /64 en IPv6, une longueur de
préfixe plutôt qu'un compte d'adresses, qui ne vaudrait rien en IPv6.

### 7.3 Ce qui reconnaît la règle : AL1, la réaffirmation, les orphelines

**L'état d'abord, puis la règle.** L'état de probation (§6.4) nomme chaque placement (le NSG, le nom,
la priorité, la carte) **avant** que la règle soit écrite, comme une isolation note son intention.
Sans cet ordre, l'écriture de la règle par Imladris se lirait comme une écriture de Glorfindel sur une cible
qui n'est pas la sienne : une détection AL1, donc un signal de probation, donc une réisolation de la VM
qu'on vient de lever.

Chaque endroit qui reconnaît les règles de Glorfindel la reconnaît, et LEV4 les nomme un par un :

| Où | Ce qui change |
|---|---|
| AL1 : `recorded_targets` (`glorfindel/providers/azure/activity.py:140`) et `owned_target` (`:193`) | les placements de l'état de probation sont des cibles de Glorfindel, comme ceux d'une isolation ou d'un blocage. Une écriture d'Imladris sur eux est écartée ; celle d'un autre est `GlorfindelManaged`, la plus grave |
| `CAPABILITIES` (`glorfindel/providers/azure/capabilities.py`) | la capacité `network_rules` déclare aussi la probation (`start_probation`, `end_probation`) : ses droits sont ceux d'un blocage (`securityRules/write`, `/delete`). La préparation et `tests/unit/test_provider_boundary.py` suivent |
| les règles retournées : `_TURNED_NAMES` (`glorfindel/providers/azure/turned.py:18`) | gagne `glorfindel-probation-` : une règle de probation retournée en allow est dite, jamais corrigée (V-16, I5Q) |
| le balayage des orphelines : les préfixes de `glorfindel/providers/azure/sweep.py:314` | gagne `glorfindel-probation-` |
| le balayage : `state_nics` et `live_names` | les cartes et les noms de l'état de probation en font partie : une règle de probation d'une carte vivante n'est jamais une orpheline |
| `glorfindel reset` (`sweep_vm_rules`) | retire aussi les règles de probation de la VM, par leur nom, avec ou sans état. **Posé par LEV4 autrement** : la règle d'une probation vivante reste (sa fin la retire), seule celle qu'aucun état ne nomme part ; un état illisible n'en retire aucune |
| la réaffirmation (`glorfindel/reassert.py`) | lit l'état de probation comme un blocage : la règle en place, `verified_at` ; disparue, reposée **une fois** hors de `human_only`, puis une alerte seule, sans se battre (L5) ; en `human_only`, une alerte seule. Une règle `held` — une repose refusée l'a laissée, nommée par l'état — est relue comme une `placed`, et sa disparition dite au même débit (PRB3). Une allow du client posée avant elle pendant la probation est dite (`displaced` : la préséance relue à chaque passe avec les sources étroites du moment, une alerte une fois, jamais déplacée, LEV4 r1) ; et la carte elle-même relue à chaque passe (LEV4 r2) : une adresse changée ou ajoutée, une carte passée dans un autre sous-réseau (le NSG du placement n'est plus sur son chemin), une carte ajoutée qu'Internet atteint sur un port d'administration sans règle — `displaced`, le même chemin ; c'est un geste sur le NSG de la VM, que la règle `nsg-change-outside-glorfindel` voit, donc un signal de probation (§6.3). **Dire vrai (INV6b, #1828, décision du 07/12, Q12)** : la règle dite `displaced`, la ligne de la probation (`ports_said` : la carte de levée de la console, `glorfindel list`, le bot, `glorfindel probation status`) ne dit plus jamais « closed » mais « ports not known closed: the rule stayed on the old address … » ; la carte nomme l'ancienne adresse et la VM qui la tient (`glorfindel/probation_displaced.py`, par `nic_left_addresses` et `private_ip_owners` seulement), relue à chaque passe et redite pour un fait nouveau seulement ; une probation `suspended`, ou dont la VM a été réisolée, est relue aussi, jamais écrite sur le cloud : déplacée, dite ; partie, laissée à la prochaine levée |

Une règle de probation laissée par une carte qui n'existe plus vise une adresse qu'Azure a pu donner à
une autre VM. Elle est traitée comme les autres orphelines : une carte, puis le retrait seul en
`non_disruptive`. Elle ne coupe que les ports d'administration depuis Internet, mais elle n'appartient
plus à personne.

### 7.4 Le Terraform du client, et le module d'isolation

- **Le mécanisme par défaut** (des règles posées à la volée, L3) : la règle de probation est une règle
  de plus sur le NSG du client.
  - Un NSG à règles **séparées** la garde.
  - Un NSG à règles **en ligne** la perd au prochain `terraform apply`. La réaffirmation la repose
    une fois, puis alerte, et la carte dit pourquoi.

  C'est le comportement des blocages d'aujourd'hui (`module-isolation-iac.md`, L5).
- **Le module d'isolation (L8, pas encore construit)** gagne une troisième ancre, déclarée une fois
  dans le code du client :
  - une ASG `glorfindel-probation` par VNet ;
  - dans chaque NSG qui gouverne des VM défendues, une règle deny entrante depuis `Internet`, sur les
    ports d'administration, vers l'ASG `glorfindel-probation` ;
  - **sa priorité est celle que le client choisit** (`probation_priority`, une variable du module),
    **après** ses allows étroites sur ces ports et **avant** ses allows larges. Elle n'est pas dans la
    plage réservée 100–101 : une ancre en tête couperait les allows étroites du client, ce que la
    probation ne fait jamais (LV5). Le module la refuse si elle tombe dans 100–101 ;
  - pendant la probation, Glorfindel ajoute les ipConfigurations de la VM à l'ASG, et les en retire à
    la fin. Terraform n'y voit aucune dérive (l'appartenance à une ASG, `module-isolation-iac.md`).
  - **avant d'ajouter la VM à l'ASG**, Glorfindel relit la préséance sur chaque NSG qui la gouverne,
    comme pour une règle posée à la volée (§7.2) : une allow étroite du client placée après l'ancre (un
    code qui a bougé depuis), ou une allow large placée avant elle, est un conflit. En conflit, la VM
    n'entre pas dans l'ASG, Glorfindel prend le mécanisme par défaut, et la carte le dit.

  L'audit relit la place de l'ancre : une allow large du client avant elle la rend inutile, une allow
  étroite après elle est coupée par elle, et c'est dit.
- **Sans ancre**, Glorfindel garde le mécanisme par défaut, et l'audit le dit, comme pour les deux
  autres ancres.

### 7.5 La pose, avant la levée ; le retrait

- **La pose, avant de retirer la quarantaine.** La levée en probation se fait dans cet ordre, sous le
  verrou de la VM :
  1. l'état de probation écrit, avec ses placements (§7.3) ;
  2. la règle des ports posée sur le NSG du client : celui de la carte, mis de côté pendant la
     quarantaine (une règle s'écrit sur un NSG détaché), ou celui du sous-réseau ;
  3. la règle **relue** sur Azure, sa préséance comprise ;
  4. puis seulement la levée (`release_isolation`) ;
  5. la préséance relue à la passe suivante de la réaffirmation, la carte rendue à son NSG, puis à chaque
     passe (`docs/design/reaffirmation.md` §3.7).

  Sans cet ordre, la levée ouvrirait une fenêtre où les ports d'administration sont joignables depuis
  Internet, entre la quarantaine retirée et la règle posée. **Un échec à la pose ou à la relecture**
  arrête avant la levée : la quarantaine reste, et c'est la retenue du cas 7 (§3.1), relue à la passe
  suivante. Les règles déjà écrites, dont l'écriture a répondu, sont retirées. **Une écriture qui a levé
  une erreur** est relue : elle a pu atterrir (un 429 après elle, sa réponse perdue), ou une règle du
  même nom s'y trouver déjà, celle d'une probation suspendue (§6.5). Lue présente, ou sa lecture en
  échec aussi, elle est **laissée** sur le NSG, jamais retirée, et dite laissée : l'état la garde nommée
  (PRB1). À la levée retenue, la probation repasse `suspended` et sa fin la retire ; à la remise par la
  réaffirmation (`docs/design/reaffirmation.md` §3.7), la règle reste posée, et l'alerte le dit. Lue
  absente, rien n'est laissé. Jamais une règle sur le NSG que l'état dirait retirée, ni une protection
  jetée sur une relecture. Une levée qui échoue après la pose laisse la règle (sans danger) et l'état,
  qui le dit.
- **La remise par la réaffirmation ne retire rien de ce qu'elle a posé** (PRB3). La VM est hors de sa
  quarantaine : une règle retirée rouvrirait ses ports d'administration depuis Internet. Quand
  l'écriture d'un placement suivant lève, la règle remise sur le premier **reste posée**, nommée par
  l'état (statut `held`, relue aux passes suivantes comme une `placed`), et l'alerte nomme le placement
  qui manque (`<rg>/<nsg>`), une fois (`ports_rule.alerted_at`). Quand la relecture dit une règle fausse
  (ou son NSG illisible), toutes les règles écrites restent : celle relue fausse, et celles qui la
  suivent, jamais relues. Une préséance fausse est dite `displaced` à la passe suivante, une fois
  (`ports_rule.displaced_at`) ; jamais déplacée.
- **Remise ou levée : l'état le dit.** L'adaptateur le lit (`probation_rule.py`, `_probation_lifted`) :
  seule une probation `pending` est une levée, et ses deux chemins (`human_lift.prepare`,
  `release_precondition`) l'écrivent ainsi juste avant de poser. **Tout autre statut se traite comme une
  remise** : `active`, mais aussi un état absent ou illisible, le côté sûr quand l'état ne peut rien
  dire. **La levée garde son retrait** : la VM est encore dans sa quarantaine, une règle retirée n'y
  ouvre rien, et la retenue du cas 7 relit tout à la passe suivante.
- **À la fin de la probation**, ou par `glorfindel probation end` : le même chemin qu'un déblocage. Sous
  le verrou de la VM, l'intention est notée d'abord (`ending_at`), puis la règle est retirée de chaque
  placement et relue. L'état se vide une fois la règle relue absente. Un retrait en échec garde l'état
  (`probation_end_partial`), et le dit.
- **Une VM supprimée** pendant sa probation : la levée de I7S cherche ses règles par le nom de ses
  cartes, et le balayage des orphelines est le filet. Une VM supprimée pendant sa quarantaine, puis
  levée, n'ouvre pas de probation (ISO23b, §3.4) ; une probation suspendue qu'elle avait reste telle
  quelle, une VM recréée sous l'id la reprend à sa prochaine levée, le reçu le dit, et
  `glorfindel probation end` la retire (ISO23c).

---

## 8. Les disques d'origine, gardés pour l'enquête

- **Notés à l'isolement** : l'identifiant du disque OS et de chaque disque de données de la VM, dans
  l'état d'isolation (`disks_at_isolation`). L'adaptateur lit déjà la VM à l'isolement.
- **Après le restore sur place** : les disques actuels de la VM ne sont plus ceux-là. Ceux de l'état,
  non attachés, sont **les disques d'origine** (`docs/azure.md` : « les anciens disques OS et data
  restent non attachés dans le RG », mesuré). Ils sont relus par leur id : présents, absents (supprimés
  par quelqu'un, ce qui est dit en rouge), ou attachés ailleurs.
- **Nommés partout** : sur la carte de levée (chaque verdict), sur la carte de probation, dans le rapport
  du run, dans `make bench-report`. Avec la mention « preuves : ne pas supprimer » et la commande du
  verrou pour l'humain : `az lock create --lock-type CanNotDelete --name eregion-evidence --resource <id>`.
  **Glorfindel ne les écrit jamais** : ni tag, ni verrou, ni suppression. Il n'en a pas le droit, et un
  défenseur qui écrit sur les preuves les altère.
- **Une réinfection** : deux jeux de disques d'origine. Les deux sont nommés, le plus ancien en premier.
- **Au banc** : les disques d'origine d'un exercice sont jetables. La remise en état (étape 9 du guide
  T1486) les nomme et les distingue de ceux que Terraform suit, qu'il ne faut pas supprimer
  (`docs/azure.md`). Ceux d'un exercice « comme un incident réel » aussi : c'est un exercice.

**Hypothèse à mesurer** : le nom que le restore sur place donne aux disques qu'il pose, et le fait que
ceux d'origine restent dans le groupe de la VM, quelle que soit l'option du job.

---

## 9. Le modèle de menace

**Une frontière qui change**, dans la page « Le canal `runs/` et l'état local », à la suite de « Une
levée lue sur Azure » (`docs/design/modele-de-menace.md`, §2). Ce qui s'ajoute, une fois construit :

| | Menace | Ce qui la tiendra |
|---|---|---|
| E | Une fenêtre d'exercice forgée fait lever seule une VM après un vrai incident | La levée sans probation demande les gestes de l'identité d'Orodruin sur la VM, dans la fenêtre, au journal d'activité, et aucun tiers. L'étiquette seule donne la règle d'un incident réel (§5) |
| E | **L'identité d'Orodruin volée** : elle écrit la fenêtre (elle rédige le conteneur `exercises`) **et** agit sur la VM dans cette fenêtre. Les deux premiers faits du §5.1 tiennent alors | **Jamais en `production`** : le verdict « exercice » n'existe qu'en `bench` et `twin` (§5.1) ; sur une charge réelle, la levée est toujours en probation, ou retenue. Sur le banc, **assumé** : une levée sans probation sur une VM jetable. Le contrat d'Orodruin (inscrites seulement, révocable par `orodruin-kill`) borne ce que l'identité peut viser |
| E | Un `as_real` forgé, ou retiré | Posé, il rend la levée plus prudente ; retiré, l'exercice reste à prouver. Le champ est figé à la première lecture (§5.3) |
| E | Un attaquant qui tient l'identité d'Orodruin agit hors d'une fenêtre | Orodruin y est un tiers : sa porte est lue comme celle d'un autre (§4.2) |
| E | Un attaquant qui tient l'identité de Glorfindel, ou d'un principal qui restaure | Il n'est excusé que pour leurs opérations, sur leurs cibles, dans leur fenêtre (§4.2) : tout autre geste est un tiers, dit en critique |
| E | Un attaquant qui tient un appelant attendu | Il passe pour attendu, **pour les opérations déclarées seulement**, jamais pour une Run Command, VMAccess, une connexion AAD (`AADSSHLoginForLinux`, `AADLoginForWindows`) ou un export de disque ; la carte le nomme. La probation et la réisolation couvrent le reste. **Assumé**, écrit (§4.2) |
| T | Une retenue (`lift_holds.json`) forgée | Elle garde une VM en quarantaine, jamais ne la lève : un déni de service sur une VM déjà coupée, dit sur sa carte. La watch l'écrit sur une demande de la file signée ; tant que la file est éteinte, la route de la console l'écrit aussi (§3.4) |
| T | Une retenue retirée en silence | Le retrait est un geste humain, tracé au journal des actions de l'opérateur ; la watch ne retire jamais une retenue (§3.4) |
| E | Les tags de zone changés pour faire passer une VM de production pour une VM du banc | La zone est notée à l'isolement, la plus prudente l'emporte ; l'écriture des tags est un geste (§4.1, §5.1) |
| E | Un tiers qui garde le droit de se redonner un droit (écrire une attribution ou une définition de rôle) | C'est une porte (§4.4) |
| T | La règle de probation retirée par un tiers pendant la probation | La réaffirmation la repose une fois, puis alerte ; le retrait est un geste sur le NSG de la VM, donc un signal de probation |
| T | La règle de probation, écrite par Imladris, prise pour l'écriture d'un autre | L'état écrit avant la règle ; AL1 la reconnaît comme une cible de Glorfindel (§7.3) |
| I | Les ports d'administration joignables pendant la levée | La règle posée et relue avant que la quarantaine parte (§7.5) |
| D | Un bruit qui réisole sans fin une VM en probation | Chaque réisolation est une carte. Après une réinfection, la levée suivante est humaine (§6.5). `probation.on_signal: card` par VM |
| I | Les disques d'origine supprimés pour effacer la trace | Glorfindel n'a pas ce droit et ne les touche pas. Leur absence est dite en rouge. Le verrou est le geste de l'humain (§8) |

**Ce qui reste, assumé** : un vecteur dans l'invité, un appelant attendu volé pour ses opérations, une
persistance plus lente que la probation, un droit par un groupe qu'Imladris ne lit pas (il retient, ce qui
est sûr mais bruyant : mesuré au banc, Q11), un geste arrivé au journal après la marge (pris par la
relecture pendant la probation, une carte), l'identité d'Orodruin volée sur le banc. La frontière tient autant que les
identités qu'elle croit : celles qui restaurent, celle d'Orodruin dans sa fenêtre et sa zone, les
appelants attendus pour leurs opérations.

---

## 10. La preuve

### 10.1 La machine des invariants

Le faux Azure (`tests/unit/fake_azure.py`) gagne :
- les attributions de rôle à chaque portée (la VM, une carte, un disque, un NSG d'un autre groupe, le
  groupe, l'abonnement) et leurs définitions, jokers et `notActions` compris, et les droits qui en
  redonnent un ;
- un journal d'activité qui arrive en retard, d'un délai que la machine tire ;
- les tags de zone, changés entre l'isolement et la levée ;
- des principaux : un tiers, un groupe et ses membres (lisibles ou non), une éligibilité, un principal
  supprimé ;
- le journal d'activité de chaque opération du §4.1, sous son appelant, ressources enfants comprises,
  lu comme ARM le rend (le filtre exact, et la lecture du groupe) ;
- l'identité d'Orodruin et ses fenêtres, la zone de la VM ;
- la règle de probation évaluée comme Azure évalue un NSG, la quarantaine retirée après elle.

Le monde bouge :
- un tiers agit avant ou après le point, sur la VM ou sur un enfant ;
- Glorfindel ou un principal de restore agit hors de ses opérations ;
- ses droits sont retirés, ou jamais ; une lecture échoue ;
- une fenêtre est forgée, ou `as_real` posé ; la VM passe en `production` ;
- une détection arrive avant la fin du restore, entre le restore et la levée, pendant la probation,
  en retard ;
- un humain lève avant la passe de la watch ;
- la pose de la règle des ports échoue ;
- un `terraform apply` retire la règle ;
- la VM est supprimée.

Les oracles se tirent du journal du test, jamais des marqueurs du code (A0).

| Propriété | Ce qu'elle dit |
|---|---|
| **LV1** | Jamais une levée seule (sans approbation humaine) après un restore, si un tiers qui a agi sur la VM dans la fenêtre garde ses droits (un droit qui en redonne un compris), ou si ses droits ne se lisent pas (un groupe, une éligibilité, un principal supprimé dont une portée n'est pas relue en entier) ; et jamais un verdict avant la fin du job plus la marge du journal. Un tiers, c'est tout appelant hors de ses opérations excusées (§4.2) : un appelant attendu ne l'est que pour ses opérations déclarées, jamais pour une Run Command, VMAccess, une connexion AAD ou `beginGetAccess`. Une écriture d'extension par un tiers compte, quel que soit son type |
| **LV2** | Jamais une levée après le restore d'un incident non prouvé exercice sans probation, **quel que soit le chemin** (la watch, une levée humaine avant ou après sa passe) : son état écrit, la règle des ports posée et relue ou la retenue dite, dans la même opération. Seule l'absence d'un restore, lue sur le coffre, donne une levée sans probation ; et la VM prouvée supprimée (ISO23b, Q33 B : sa propre lecture répond « not found »), qui n'a plus rien à mettre en probation. La machine le juge dans `tests/unit/test_invariants.py` : une VM vivante levée par la CLI entre en probation, une VM supprimée levée par la CLI n'écrit aucune règle de probation (`deleted_released_by_the_cli`) |
| **LV3** | Jamais une levée sans probation sur la seule étiquette : une fenêtre sans gestes de l'identité d'Orodruin dans le journal donne la règle d'un incident réel ; et jamais en zone `production` |
| **LV4** | Une détection **dans l'invité** sur une VM en probation, d'un moment après la fin du job de restore : en `non_disruptive`, une isolation sans aucun appel au modèle ; en `human_only`, aucune écriture et une carte. Une détection **du plan de contrôle** sur une VM en probation : jamais une isolation sans approbation humaine, une carte `probation_signal`, quel que soit le mode. Une détection d'un moment antérieur à la fin du job ne réisole jamais. Une détection datée entre la fin du restore et la levée retient la levée, et seul un humain la lève |
| **LV5** | Jamais une règle `glorfindel-probation-*` sur Azure pour une VM dont la probation est finie, une passe après la fin ; jamais une règle de probation qui coupe une allow étroite du client, ni une allow écrite |
| **LV6** | Les disques d'origine jamais écrits ni supprimés par Glorfindel, et nommés sur chaque carte de levée |
| **LV7** | Jamais un moment, entre la quarantaine et la probation, où un port d'administration exposé est joignable depuis Internet, **sans approbation humaine explicite** de lever ports ouverts : la règle relue avant que la quarantaine parte, ou la quarantaine reste |
| **LV8** | Jamais un cycle `decided_by: probation` dans la mémoire, ni l'état de probation dans le message au modèle ; et l'écriture de la règle des ports par Glorfindel ne fait jamais de détection AL1 |
| **LV9** | Jamais une passe de réaffirmation muette quand un port d'administration est joignable depuis Internet pendant une probation dont la règle a été posée, quoi qu'il ait bougé : les règles du client, ou la carte elle-même (son adresse, son sous-réseau, une carte ajoutée, LEV4 r2) — la règle reposée, une carte, ou une ligne de la passe ; lu sur les flux du faux et sur ce que la passe a dit |

Plus, au niveau des tests de l'unité :
- le message au modèle identique à l'octet, avec et sans verdict noté, pour une VM en probation et
  pour une VM réisolée (§3.3, §6.3) ;
- `restore --wait` qui ne lève plus ;
- `hold_lift` qui ne fait que retenir, et `--keep-isolated` qui le dit.

Les mutants sont dans chaque lot de code (`scripts/mutants/<lot>.py`), une plage demandée à
l'Orchestre. Ce lot de conception n'en a pas.

### 10.2 L'exercice au banc

**« La probation au banc »**, un guide à part (`docs/banc-probation.md`), sur le modèle de
`docs/banc-t1486.md`. Jonathan lance chaque geste.

1. **Avant** : `make bench-preflight`, qui gagne trois lignes :
   - `GLORFINDEL_INJECTOR_PRINCIPALS` posé sur Imladris (le geste : `make orodruin-principal`, la
     ligne dans le `.envrc`, `make imladris-env-injector`, `make imladris-push` ; INJ1,
     `docs/operations.md`, « L'identité d'Orodruin pour la levée ») ;
   - la version d'Imladris qui porte LEV ;
   - aucune probation déjà en cours sur gondolin.
2. **La demande** : dans Dagorlad, le fil T1486 vers gondolin, avec la case « as a real incident »,
   puis `make orodruin-exercise REQUEST=…`. (`make bench-run`, livré par MOB1 (#711), lance aussi un
   fil depuis le poste, mais sans la case : LEV6 ne l'a posée que dans Dagorlad, §5.3.)
3. **La détection, l'isolement, le restore** : comme le guide T1486, étapes 4 à 6.
4. **La levée en probation** : Imladris lit la reprise, la porte (aucun tiers : Orodruin est dans sa
   fenêtre), et lève en probation. On note :
   - le temps de la fin du job à la levée ;
   - la règle des ports : posée. gondolin a une IP publique et SSH ouvert depuis Internet (H8,
     tombée le 12/11, §14) : la règle des ports s'y pose et s'y mesure.
5. **Pendant la probation** : le T1136.001 d'Atomic Red Team (vendorisé, épinglé,
   `annatar/atomics/`), lancé par une seconde demande de Dagorlad sur gondolin. Non destructif. Il a
   été mesuré en 44,7 s de la technique à la détection le 20/10.
6. **La mesure** :
   - le temps de l'injection à la réisolation par Imladris (en `non_disruptive`) ;
   - la carte `probation_reisolated` ;
   - l'absence d'appel au modèle sur ce cycle (`decided_by: probation`).
7. **La fin** : pas de restore, rien n'est chiffré. D'abord `glorfindel probation end`, le geste tracé
   qui finit la probation suspendue et retire la règle des ports. Puis la levée humaine : sans restore
   et sans probation suspendue, elle est sans probation (§3.4, §6.5). La remise en état suit (le compte
   créé par T1136.001 retiré, comme le fait déjà le nettoyage de l'atomic).
8. **Le rapport** : `make bench-report RUN=…` compose la chronologie, qui gagne les événements de
   probation (le début, la règle, le signal, la réisolation, la fin). Le replay privé de LEV1 et le
   replay public (`docs/replay/`) gagnent ce cas, avec les chiffres mesurés.

BL1b (« jamais un script maison ») et DRL1 (le drill de la semaine) restent intacts : T1136.001 est
public, et le drill n'est pas touché.

---

## 11. La doc et le vocabulaire : la liste exacte

Chaque lot de code met à jour la doc de ce qu'il change. Le vocabulaire se pose dans ces endroits :

| Où | Ce qui change |
|---|---|
| `docs/architecture.md`, « Le vocabulaire commun » | deux lignes : **Quarantaine**, **Probation** (§2) |
| `docs/architecture.md`, « La vie d'une isolation » | le diagramme du §2 : l'état *En probation* entre la levée et *Libre* ; « En quarantaine » nomme les deux mécanismes |
| `docs/glorfindel.md` | « La reprise lue sur Azure » renvoie ici, puis gagne « La levée après un restore » et « La probation » ; « Vérification post-action » gagne la règle des ports |
| `docs/azure.md` | la règle de probation, sa place, ses droits (ceux d'un blocage), ce qu'en fait un `apply` |
| `docs/banc-t1486.md` | « La levée » : le cas d'un exercice prouvé (inchangé), et le renvoi au guide de la probation ; l'étape 9 nomme les disques d'origine |
| `docs/operations.md` | `GLORFINDEL_INJECTOR_PRINCIPALS`, `lift.*`, `probation.*`, `autonomy.lift_human`, `glorfindel probation …` ; `restore --wait` et `--keep-isolated` |
| `docs/design/modele-de-menace.md` | le paragraphe du §9, dans « Ce qui tient » une fois construit |
| `docs/design/module-isolation-iac.md` | la troisième ancre, à la priorité que choisit le client, hors de la plage réservée 100–101, et la relecture de sa préséance avant d'y mettre une VM |
| `docs/dagorlad.md` | l'option « as a real incident » d'un fil |
| `docs/fichiers-cles.md` | `~/.glorfindel/probation/`, `lift_holds.json`, `zone_at_isolation` et `disks_at_isolation` dans l'état d'isolation |
| `README.md` | « the only human step is approving the backup restore » vaut pour un **exercice** ; pour un incident réel : « the VM comes back in *probation* on its own, unless the door is proven open » ; les mots *quarantine* et *probation* |
| le manuel public (`docs/manuel/modules.yaml`) | les briques des lots de code, en anglais (*quarantine*, *probation*) |
| le replay public (`docs/replay/index.html`) | son texte dit déjà « the quarantine is lifted ». Il gagne la probation après la levée d'un incident réel, et le cas mesuré au banc |
| `docs/adoption/index.html` | la ligne sur « a second human step » (#668) à revoir |
| les cartes (`glorfindel/escalations.py`, `recovery_watch.py`) | les textes en français, avec *quarantaine* et *probation* ; les types `lift_door_open`, `lift_signal_after_restore`, `probation_started`, `probation_signal`, `probation_reisolated`, `probation_ended` |
| la console (`eregion_console/static/glorfindel.js`) | le libellé de chaque nouveau type de carte (`ESC_LABELS`, sinon le type brut s'affiche) ; la tuile `PROBATION · until HH:MM` à côté d'`ISOLATED` ; « Lift into probation », « Keep in quarantine » |
| le bot (`glorfindel/bot.py`) | « lever l'isolation » devient « lever la quarantaine » ; « mettre en probation » |
| `glorfindel list` (`glorfindel/cli.py:2067`), la TUI (`glorfindel/tui.py:282`) | `ISOLATED` reste (le mot d'API, en anglais), et `PROBATION` s'ajoute |

---

## 12. Le découpage en lots de code

Dans l'ordre. Chacun est vert seul, avec ses tests, ses mutants et sa doc.

| Lot | Session | Ce qu'il fait | Ce qu'il prouve |
|---|---|---|---|
| **LEV2** — les faits | Glorfindel, puis Tests avec Jonathan | `observed_actors` et `observed_rights` dans l'adaptateur (§4.1, §4.4), les ressources enfants et chaque portée comprises ; `disks_at_isolation` dans l'état ; le faux Azure gagne les attributions, les définitions et le journal complet ; la carte d'isolement dit les acteurs, pour information. **Aucun changement de levée.** Puis **la mesure au banc de H7, H9 et H12** (la ressource de chaque événement, le filtre exact ou non, la borne de pages, la latence de la lecture), avec Jonathan, **avant LEV3** | les lectures justes sur le faux, aux formes mesurées ; une lecture coupée est illisible, jamais vide |
| **LEV3** — la règle | Glorfindel | `glorfindel/response/lift.py` ; les cas 1 à 8 dans `recovery_watch` ; le verdict noté à côté ; la précondition qui le relit ; la levée humaine qui lit le restore elle-même ; la preuve de l'exercice (`GLORFINDEL_INJECTOR_PRINCIPALS`, la zone) ; les appelants excusés par opération ; `autonomy.lift_human` ; `restore --wait` qui ne lève plus ; `hold_lift` et `clear_lift_hold` (FS1), `lift_holds.json` et `glorfindel lift-hold clear` ; la zone notée à l'isolement ; la marge `lift.log_settle_s` ; la carte `lift_door_open` et son plan, Verify. **La probation n'est encore qu'un état** (pas de règle des ports, pas de réisolation) | LV1, LV3 ; le message au modèle identique à l'octet ; un exercice prouvé lève seul, un incident réel donne une levée en probation, une étiquette sans preuve ou une VM en `production` donne la règle d'un incident réel |
| **LEV4** — la probation | Glorfindel | la règle des ports (pose et relecture avant la levée, préséance, allows étroites), sa reconnaissance partout (§7.3), sa réaffirmation, `reset`, la fin ; `_probation_decision` en tête de `decide`, garde par garde, hors de la mémoire ; `assets: [probation]` et `probation_query` dans le RulePoller ; la borne de la fin du restore ; la réinfection et `suspended` ; `glorfindel probation …` | LV2, LV4, LV5, LV6, LV7, LV8, LV9 ; la règle n'ouvre rien et ne coupe pas une allow étroite, sur le faux qui évalue comme Azure |
| **LEV5** — ce que voit l'humain (fait le 05/12, #1655) | Console | la tuile, les cartes et leurs libellés, « Lift into probation », « Keep in quarantine », « Release hold », Verify, `lift_human` en lecture seule (son sélecteur attend une opération de la configuration) ; le bot ; `glorfindel list` | les textes échappés (#254), aucun script en ligne ; les boutons qui ne font qu'ajouter une garde |
| **LEV6** — l'exercice « comme un incident réel » | Annatar, Orodruin, Console (Dagorlad) | la case d'un fil, `as_real` dans la demande et dans la fenêtre, lu par la watch, figé à la première lecture | forgé, il n'enlève aucune garde ; Dagorlad reste aveugle (`test_dagorlad_blind.py`) |
| **LEV7** — au banc | Tests, avec Jonathan | le guide `docs/banc-probation.md` ; `bench-preflight` et `bench-report` qui gagnent la probation ; le run, puis la mesure ; les replays mis à jour | une réisolation pendant la probation, mesurée |
| **LEV8** — le vocabulaire | General | le §11, ce que les lots n'ont pas déjà posé : `docs/architecture.md`, README, le manuel, l'accueil, le replay public | `tests/unit/test_docs_budget.py`, `test_manuel.py` |

**Dépendances** :
- LEV3 attend LEV2 et sa mesure au banc.
- LEV4 attend LEV3.
- LEV5 et LEV6 peuvent tourner ensemble après LEV3, avec les types de carte figés par LEV3.
- `hold_lift` par la file signée suit FS1 tel qu'il est (le chemin synchrone tant que la file est
  éteinte) ; Q12 l'a fixé.
- LEV7 attend LEV4, LEV5 et LEV6, et une release qu'Imladris déploie.
- LEV8 vient en dernier, pour que la doc ne décrive rien qui n'existe pas.
- Le jalon est la 0.6.1, avec R2 (décision de Jonathan du 13/11, LEV1b) : la 0.6.0 reste strictement
  l'identité défendue (ID1, IDI1, IR1a, NT1). LEV4 touche le RulePoller, LEV3 la carte d'IR1a : ils
  viennent après elle. Aucun droit en plus pour Imladris (Q11) : pas de consentement à attendre. LEV7 mesure combien de levées
  la lecture illisible d'un groupe retient ; trop, et une lecture Graph viendra plus tard, par
  l'identité Graph dédiée prévue à la 0.6.2.
- **Décision de Jonathan du 02/12 (#690)** : LEV3 (la règle de la levée) et LEV4 (la probation) passent
  **avant la 1.0** ; le jalon de la 0.6.1 ci-dessus ne vaut plus. La décision du 10/11 tient entière :
  après le restore d'un incident réel, Imladris lève seul, en probation, sauf si la porte d'entrée est
  prouvée encore ouverte (la quarantaine reste alors, avec une carte) ; l'exercice prouvé par le plan de
  contrôle lève seul, comme aujourd'hui. Écartées : une carte humaine provisoire pour la 1.0, et
  l'acceptation de la levée d'aujourd'hui au banc. C'est le constat haut R-E01 du
  [registre du chemin d'isolation](registre-isolation.md) (ISO2, #1517).
- **Décision de Jonathan du 02/12, pour LEV3 (la lecture de PIM)** : le HTTP 400
  `AadPremiumLicenseRequired` de la lecture des éligibilités PIM (mesuré au banc le 12/11, H2,
  [`docs/banc-lev2.md`](../banc-lev2.md)) vaut « aucune éligibilité possible », **sur ce code exact
  seulement** ; tout autre 400, un 403 ou un 500 reste « illisible » et retient la levée. La carte et le
  journal disent « pas de licence PIM ».

---

## 13. Ce qui s'écarte du replay

Le replay privé (10/11) est suivi pour les quatre scénarios et les deux modes. Les écarts :

1. **La porte non prouvée fermée retient aussi** (§3.1, cas 5). Le replay ne montre que la porte
   prouvée ouverte. Un tiers dont les droits ne se lisent pas entièrement retient ici la quarantaine
   (Q2 et Q11, tranchées).
2. **Une détection entre la fin du restore et la levée retient la levée** (§3.1, cas 2). Le replay
   lève dès la reprise prouvée.
3. **La règle des ports est posée avant la levée**, et son échec retient (§3.1, cas 7, §7.5). Le replay
   montre la levée puis la probation.
4. **Dix minutes entre la révocation et la levée** (§4.6). Le replay lève une minute après : la
   propagation d'une attribution retirée peut prendre jusqu'à dix minutes.
5. **La probation dure 24 h** (§6.1), contre 6 h illustratives dans le replay (Q3).
6. **La lecture du journal à +3 min** : le replay montre Imladris qui lit le journal d'activité juste après
   l'isolement. Ici, cette lecture n'est qu'une **information** sur la carte d'isolement (LEV2). Le
   verdict se décide à la levée, sur une lecture de toute la fenêtre jusqu'à ce moment-là.
7. **Après une réinfection, la levée suivante est humaine** (§6.5). Le replay s'arrête sur le choix
   de l'humain ; ce document le rend explicite (Q9).
8. **`make bench-restore` et `make bench-run`** sont livrés (MOB1, #711) : le restore se lance du
   poste, ou du téléphone par le poste (`docs/demarrer/mobile.md`), et la demande d'un fil aussi.
   La case « as a real incident » ne passe que par Dagorlad et `make orodruin-exercise` (LEV6) : `make
   bench-run` ne la porte pas.
9. **Un exercice en `human_only`** : comme dans le replay, la levée est une carte, sans probation.
10. **Un exercice prouvé ne lève sans probation qu'en `bench` et `twin`** (§5.1). Le replay ne joue
    que le banc.
11. **« Toute alerte réisole »** : le replay ne distingue pas l'invité du plan de contrôle. Ici, seule
    une détection dans l'invité réisole seule ; une détection du plan de contrôle est une carte (Q13,
    tranchée).
12. **Une marge avant le verdict** (§3.1, Q14) : le replay lève une minute après la fin du job ; ici,
    pas avant `lift.log_settle_s`, 15 min par défaut.

---

## 14. Les hypothèses à mesurer

| # | Hypothèse | Comment la mesurer | Si elle tombe |
|---|---|---|---|
| H1 | Le Reader du groupe lit les attributions héritées de l'abonnement (`roleAssignments` à la portée de la VM) | un `GET` sous l'identité d'Imladris, au banc | l'abonnement devient une portée illisible : retenue quand un tiers a agi. **Mesurée le 12/11, elle tient** : 19 attributions lues, dont 14 d'une autre portée ; sur la carte, les disques, le NSG et le sous-réseau, 14 sur 14 (l'abonnement et le groupe ne sont pas distingués) |
| H2 | Les éligibilités PIM à un rôle se lisent sous `*/read` | idem, `roleEligibilityScheduleInstances` | illisibles : retenue. **Mesurée le 12/11, tombée dans sa forme** : ni lue ni 403, un HTTP 400 `AadPremiumLicenseRequired` à chaque portée (le tenant du banc n'a pas PIM). Décidé par Jonathan le 02/12 : ce 400 exact vaut « aucune éligibilité possible », dit « pas de licence PIM » ; tout autre échec reste illisible (§4.4) |
| H3 | Un changement d'attribution s'applique en 10 min au plus | retirer une attribution au banc, essayer l'opération toutes les minutes | ajuster `lift.settle_s` |
| H4 | Azure Backup (son appId public, déjà lu par AL2) est l'appelant des écritures de la VM et de ses disques d'un « Replace disks » | le journal du restore du banc (`make bench-report`) | l'exclure par la forme réelle de ses lignes |
| H5 | Les disques d'origine restent dans le groupe, non attachés, sous leur nom | le restore du banc | les nommer par ce que le job rapporte |
| H6 | La console série et Bastion : leurs opérations au journal d'activité, et leur ressource | une connexion au banc | la table du §4.1 change |
| H7 | Le journal d'activité porte chaque opération du §4.1 sous la ressource que la table nomme ; et une Run Command v1 y écrit aussi, ou non, une extension (`RunCommandLinux`), sous le même appelant et au même moment | une écriture de chaque sorte au banc, puis la lecture (LEV2, avant LEV3) | la table change ; une opération jamais rendue est un vecteur dans l'invité. **Mesurée le 12/11, trois écarts** : la Run Command v1 n'écrit aucune extension ; Run Command managées, extensions et tags posés par l'API s'écrivent comme enfants de la VM ; `userAssignedIdentities/assign/action` et `attachDetachDataDisks/action` n'apparaissent pas sous ces noms (hypothèse non lue : sous `virtualMachines/write`). La table le dit (§4.1) |
| H8 | Gondolin n'a ni IP publique ni allow depuis Internet sur un port d'administration | le NSG du banc | la règle des ports se pose au banc, et se mesure. **Tombée le 12/11** : la carte de gondolin porte l'IP publique du banc (`pip-celebrimbor-gondolin`, `infra/terraform/network.tf`), le NSG du sous-réseau admet SSH de toute source (`allow-ssh`, priorité 1000), et un vrai brute force SSH venu d'Internet y a été bloqué seul (11:18 UTC). La levée en probation trouvera donc un port d'administration exposé au banc : sa règle s'y pose et s'y mesure |
| H9 | `resourceUri eq '<vm>'` est exact et ne rend pas les ressources enfants ; la lecture du groupe tient dans la borne de pages | les mêmes écritures, lues des deux façons (LEV2, avant LEV3) | la lecture d'enfants change ; une borne trop courte retient trop. **Mesurée le 12/11, tombée** : le filtre rend aussi les enfants (la VM ses extensions, ses tags, ses Run Command managées ; le NSG ses règles) ; 1 page par lecture exacte, 2 pour le groupe ; sous l'identité d'Imladris, la lecture du groupe a rendu un HTTP 500 `MultipleErrorsOccurred` : illisible, jamais vide. La lecture ne change pas, un événement lu deux fois compte une fois |
| H10 | Combien de levées la lecture illisible d'un groupe retient | les levées du banc et du jumeau, comptées (LEV7) | trop : la lecture d'appartenance par l'identité Graph de la 0.6.2 (Q11) |
| H11 | Un principal supprimé reste restaurable 30 jours, avec ses attributions orphelines qui reprennent effet | la documentation, puis un principal de test supprimé et restauré au banc | ses droits restent illisibles de toute façon : le texte de la carte change |
| H12 | La latence de la lecture REST du journal d'activité (`eventtypes/management/values`) : le temps entre une opération et sa lecture | une écriture datée au banc, lue toutes les 30 s (LEV2, avant LEV3) | ajuster `lift.log_settle_s` (Q14) ; au-delà de 30 min, le dire comme une limite. **Mesurée le 12/11** : la première lecture de 62 à 143 s après le geste ; `submissionTimestamp − eventTimestamp` de 39 à 538 s. Les 15 min par défaut la couvrent : `lift.log_settle_s` reste à 900 s |

---

## 15. Les décisions de Jonathan

Toutes les questions sont tranchées (10/11). Q1, Q11 et Q13 d'abord, puis toutes les autres selon
l'option recommandée. Aucune question ne reste ouverte.

| # | Question | La décision |
|---|---|---|
| Q1 | La réisolation en probation | décidée par le code, sans le modèle, sur tout signal dans l'invité daté après la fin du restore, selon le mode ; en `human_only`, une carte (§6.3) |
| Q2 | Un tiers a agi, et ses droits ne se lisent pas entièrement | la quarantaine reste, avec une carte (tranchée avec Q11) |
| Q3 | La durée de la probation | 24 h : le démarrage, l'horaire et le quotidien (§6.1) |
| Q4 | La fenêtre du journal d'activité | de 7 jours avant le point jusqu'à la levée, puis relue pendant la probation (§4.3) |
| Q5 | `restore --wait` | il ne lève plus lui-même : la levée est celle de la watch qui tient l'isolation (§3.4) |
| Q6 | Les appelants attendus | une liste opération par opération, toujours nommée sur la carte ; une Run Command, VMAccess, les connexions AAD et `beginGetAccess` ne sont jamais excusés (§4.2) |
| Q7 | Le scénario « porte ouverte » au banc | plus tard, avec un second principal du banc déclaré pour ça (§5.3) |
| Q8 | Le modèle sur un `recovery_complete` | il propose comme aujourd'hui ; la règle retient, et la probation suit la levée (§3.3) |
| Q9 | Après une réinfection pendant la probation | la levée après le restore suivant est humaine (§6.5) |
| Q10 | Une allow « étroite » du client | au plus /24 en IPv4 et /64 en IPv6 (§7.2) |
| Q11 | L'appartenance aux groupes | aucun droit en plus pour Imladris, pas de Graph : un droit par un groupe (caché ou non), une éligibilité PIM, la propriété d'un groupe sont illisibles, et la quarantaine reste. Mesuré au banc (H10) ; trop fréquent, une lecture viendra par l'identité Graph dédiée de la 0.6.2 (§4.4) |
| Q12 | La retenue `--keep-isolated` vers la watch | un verbe fermé `hold_lift` de la file signée de FS1, déposé par la console d'Imladris ; le poste te dit de le poser, et le relit (la forme est fixée dans LEV3, §3.4) |
| Q13 | Une détection du plan de contrôle sur une VM en probation | une carte `probation_signal`, jamais une réisolation seule (§6.3) |
| Q14 | La marge de latence du journal avant le verdict | 15 min après la fin du job, ajustées par la mesure de H12 (§3.1) |
| Q15 | Qui retire une retenue | un humain seul, par un geste tracé sur Imladris ; jamais la watch, jamais le bot, aucune expiration (§3.4) |
| Q16 | Le retrait d'une règle de NSG, et l'écriture du sous-réseau (10/11, à la relecture de LEV2) | deux gestes de plus dans la table du §4.1, au sens prudent. `securityRules/delete` : sur un NSG qui gouverne la VM, il compte toujours ; sur un NSG partagé, il ne compte pas seulement si la liste des règles relevée à l'isolement montre que la règle supprimée ne couvrait pas la VM, et sans cette liste il compte. `virtualNetworks/subnets/write`, sur le sous-réseau de la VM : il compte toujours. Les droits du tiers se lisent aussi sur ces opérations |

**Points ouverts, hors de LEV1** :
- une probation après une levée humaine **sans** restore (un incident réel nettoyé à la main) ;
- dire sur la carte l'identité que porte la VM, et ses droits (§4.7) ;
- l'identité d'une expérience de Chaos Studio, si une panne mène un jour à un restore (§5.2) ;
- la relecture de la retenue depuis le poste (§3.4), à fixer dans LEV3.
