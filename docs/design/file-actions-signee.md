# La file d'actions signée (FS1, #413) — conception

> **Statut : conception, 04/11 ; décisions de Jonathan le 04/11 (fin du document). FS1a fait le
> 05/11 (#551, §7) : le format et sa vérification, sans changement de comportement. FS1b fait le
> 05/11 (#563, §8) : la watch relève la file, la console et le bot y déposent — derrière
> `EREGION_ACTION_QUEUE=1`, faux par défaut : sans lui, rien ne change. FS1c fait le 05/11 (#571,
> §9) : les routes asynchrones, le bot qui dit le reçu, les boutons selon le statut de la watch, les
> retouches de FS1b, la bascule préparée. FSD1 fait le 05/12 (#1597, §12) : la file est le défaut —
> `EREGION_ACTION_QUEUE` vide ou absent vaut « 1 », « 0 » seul garde l'appel direct, le temps d'une
> release. FS1e fait le 06/12 (#1599, §14) : plus aucun appel direct — « 0 » éteint la file et refuse
> chaque geste de la console et du bot, la CLI de la watch reste la seule voie ; un test statique tient
> la frontière ; le modèle de menace dit « tenu ».** FS1f fait en partie le 06/12 (#1600, §15) : le mode
> passe par la file dès qu'elle est allumée, quel que soit le drapeau de CFG5, et la watch note la
> préparation ; la console monte `glorfindel-config.yaml` en lecture seule. FS1i fait le 06/12
> (#1770, §16) : les règles approuvées, les acquittements et les verdicts passent par la file, la
> console et le bot montent `~/.glorfindel` en lecture seule, le registre des cartes de la watch
> survit à son redémarrage. FS1g fait en partie le 24/11 (#1127, §11) : l'exécuteur de restore à part, sa file, son
> refus de démarrer quand IMDS lui répond. TOT1 fait le 06/12, éteint par défaut (#685, §17) : il ne
> restaure que sur le nom de la VM et le code à usage unique de l'opérateur, qu'il vérifie seul. Ce document
> prépare FS1, le dernier prérequis de sûreté avant toute VM hors du banc (ROADMAP, « Critères de
> la 1.0 »).
>
> **Règle de lecture.** Ce qui est lu dans le code est une affirmation, avec son fichier et sa
> ligne (au commit `8710dba7`). Ce qui est dit d'Azure vient de la documentation : c'est une
> **hypothèse**, à mesurer sur le banc (§5).

## 0. En bref

- **Aujourd'hui**, la console et le bot écrivent sur Azure eux-mêmes : dans leur processus, ou par
  la CLI qu'ils lancent dans leur conteneur, sous leur propre identité. Sur Imladris (anciennement H0), cette identité est
  celle de la VM, partagée par les trois conteneurs.
- **Avec FS1**, ils ne font plus que **déposer une demande**. Elle est signée par la clé du service,
  porte un verbe d'une liste fermée, une cible, une date d'expiration et un nonce, et s'écrit dans
  le répertoire de `runs/` de son service.
- **La watch** vérifie la demande avant tout appel au cloud : la signature, la fraîcheur, le rejeu.
  Elle la rattache ensuite à une proposition qu'elle a elle-même signée sur la carte, avec sa clé
  SEC19 sous `eregion.action-queue/1`. Elle rejoue les gardes du geste, puis exécute avec le même
  code et le même verrou de VM que pour ses propres actions.
- **Le résultat** revient dans un reçu, que seule la watch écrit et qu'elle signe. La console et le
  bot le lisent.
- **Ensuite**, la console et le bot deviennent lecteurs. Seule la watch tient le rôle d'écriture.
- **Le gain réel**, c'est le rétrécissement. Une console compromise ne tient plus un jeton
  d'écriture libre, ni `runCommand` : elle ne peut plus demander que des verbes fermés, sur des
  cartes que la watch a proposées, et chaque demande repasse les gardes. La signature ne prouve pas
  l'humain : la clé vit dans le service.

---

## 1. L'état actuel, lu dans le code

### 1.1 Les identités

| Service | Identité (compose) | Rôles (`docs/operations.md`, « Identités Azure ») |
|---|---|---|
| la watch | `GLORFINDEL_AZURE_CLIENT_*` → `AZURE_CLIENT_*` (`docker-compose.yml:76-78`, service `watch` : `:142-143`) | `Reader`, `Log Analytics Reader`, **Response**, **Session Drain** VM par VM |
| la console | `EREGION_CONSOLE_AZURE_CLIENT_*` (`docker-compose.yml:85-88`, service `war-room` : `:246`) | `Reader`, `Log Analytics Reader`, **Response**, **Restore**, **Session Drain** VM par VM, **Restore Neutralize** VM par VM |
| le bot | `GLORFINDEL_BOT_AZURE_CLIENT_*` (`docker-compose.yml:90-93`, service `bot` : `:200`) | `Reader`, **Response**, **Restore**, **Restore Neutralize** VM par VM |
| **Imladris** | les trois vides : l'identité managée de la VM, `SystemAssigned` (`infra/glorfindel-host/main.tf:147-149`) | `Reader` et `Log Analytics Reader` (`main.tf:189-199`) ; **Response** sur le groupe du banc, posée à la main (`docs/banc-bl1.md`, étape 3), hors de l'état ; **Session Drain** VM par VM (`main.tf:218-223`) ; jamais le restore (`main.tf:283-284`) |

`docs/operations.md` dit déjà la frontière qui reste : « la console et le bot écrivent sur Azure
avec leur propre identité […] Les rendre lecteurs seuls, c'est confier l'action approuvée à la
watch […] — planifié. »

Sur Imladris, le dépôt affirme que « le point de jeton de la VM répond à chacun [des conteneurs] » :
c'est la raison pour laquelle « une identité par conteneur ne s'y sépare pas ».

### 1.2 Les gestes d'écriture de la console (`eregion_console/api.py`)

Chaque route passe d'abord la frontière de SEC1 : l'hôte, l'origine, le jeton, un corps JSON
(`docs/design/console.md`, « La frontière de la console »).

| Geste (bouton) | Route | Chemin jusqu'à Azure | Sous quelle identité |
|---|---|---|---|
| Approve & execute, `isolate_vm` | `POST /api/action/approve/{esc_id}` (`:1416`) | `_approval_refusal` (`:1381`), puis `connector.isolate_vm` dans le processus (`:1449`), puis `_verify_approved` (`:1320`) : la vérification, le geste noté, une carte si la vérification échoue | la console, avec la coupure des sessions |
| Approve, `block_suspicious_ip` (scope `vm` ou `subnet`, IP saisie si la carte n'en a pas) | idem | `single_host_ip`, puis `connector.block_suspicious_ip` dans le processus (`:1491`), puis `_verify_approved` | la console |
| Approve, `snapshot` | idem | `action_snapshot` (`:1603`) → `jobs.start_snapshot` dans le processus (`:1620`) | la console |
| Approve, `release_isolation` | idem | `action_release` → la CLI `glorfindel release` en sous-processus (`:1132-1143`) | la console (la CLI tourne dans son conteneur) |
| Release | `POST /api/action/release/{vm}` (`:1132`) | la CLI `release <rid> --yes` | la console |
| Reset (ex-Revert) | `POST /api/action/revert/{vm}` (`:1146`) | la CLI `reset <rid> --yes` (`glorfindel/cli.py:2033`, `_do_reset` `:1965`) | la console |
| Extend to subnet (CON-K) | `POST /api/action/block-promote/{vm}?ip=` (`:1549`) | `_vm_block` (`:1508`), puis `connector.block_suspicious_ip(…, "subnet", True)` dans le processus (`:1569`) | la console |
| Unblock (CON-K) | `POST /api/action/unblock/{vm}?ip=` (`:1579`) | `_vm_block`, puis la CLI `unblock --yes -- <ip> <rid>` | la console |
| Snapshot | `POST /api/action/snapshot/{vm}` (`:1603`) | `jobs.start_snapshot` dans le processus | la console |
| Restore | `POST /api/action/restore/{vm}` (`:1683`) | `_restore_refusal` (`:1631`), puis `_bg_restore` en tâche de fond (`:2087`) : la CLI `restore --before` | la console (rôle Restore, neutralisation) |

La page grise ces boutons en lecture seule (`_WRITE_HANDLERS`, `eregion_console/static/glorfindel.js:2352`).
Le drapeau vient de `read_only_requested()` (`api.py:1220-1224`), c'est-à-dire de l'environnement
de la console.

### 1.3 Les gestes du bot (`glorfindel/bot.py`)

Chaque bouton passe d'abord `ButtonPolicy` (`:361`) : il est autorisé par l'id Discord de
l'utilisateur ou par un rôle, et fermé par défaut. La carte est relue au clic (`_still_waits`,
`:266`).

| Geste | Où | Chemin | Identité |
|---|---|---|---|
| Revert, sur une carte `verification_failed` | `_make_action_button` (`:685-703`) → `_ExecuteButton` (`:440`) | `_run_cli(["revert", rid, "--yes"])` (`:482-490`) : la CLI `reset` en sous-processus | le bot |
| Restore | `_RestoreButton` (`:549`) → formulaire → `_RestoreConfirmView.confirm` (`:642`) | `_run_cli(restore_args(…))` (`:671`) | le bot (Restore, neutralisation) |

Les autres boutons (Acknowledge `:769-777`, les verdicts `:711-732`) écrivent en local.
Command (`:793`) n'écrit rien : il montre la commande.

### 1.4 La watch, seule

La watch agit seule dans le graphe : `execute_action` (`glorfindel/agent.py:1761`), sous le mode
de la VM (`_apply_autonomy_mode`, `agent.py:1356`). La liste des actions autonomes est fermée et
réversible (`AUTONOMOUS_ACTIONS`, `glorfindel/response/policy.py:10`). Elle agit aussi hors cycle,
quand elle retire une règle orpheline, toujours dans le mode de la VM touchée
(`glorfindel/orphans.py`, `_ALONE`). Une action et une autre sur la même VM se sérialisent par
`_vm_lock` (`glorfindel/response/locks.py:61`), un `flock` entre processus.

### 1.5 Ce que la console et le bot écrivent en local, et qui oriente la watch

La console, le bot et la watch montent tous trois `~/.glorfindel` en écriture
(`docker-compose.yml:160`, `:213`, `:265`). La console y écrit :
- le mode d'une VM (`/api/activate` `:1234`, `/api/autonomy` `:1266`, le défaut `:1294`) ;
- les règles approuvées (`approve-rule` `:1953`, la couche du client) ;
- les acquittements et les verdicts (`:1702`, `:1709`).

Les CLI qu'elle lance y écrivent aussi l'état d'isolation et de blocage.

SID1 dit ce que cela ouvre : « tout conteneur qui l'écrit (watch, console, bot) peut y écrire une
coupure » (`glorfindel/providers/azure/own_run_command.py:39-45`). De même, une carte se forge dans
`escalations.jsonl`, et l'original d'une quarantaine se forge dans l'état d'isolation.

**Depuis FS1f et FS1i (#1600, #1770, §15, §16)**, cette section dit l'avant : la console et le bot
montent `~/.glorfindel` en lecture seule, leurs gestes sur l'état local passent par la file, et la watch
l'écrit seule — avec l'exécuteur de restore (§11) et la CLI de l'opérateur sur l'hôte.

### 1.6 Ce qui en découle

1. **Une console ou un bot compromis tient un jeton d'écriture libre.** Le code écrit la commande
   d'avance ; avec le jeton, l'attaquant fait ce qu'il veut. Sur Imladris, c'est aussi `runCommand`, en
   root, sur gondolin et bree (modèle de menace, §5).
2. **Même avec une file**, la watch ne doit pas croire ce que la console peut écrire : une carte,
   un état. Sinon, une console compromise forge la carte, puis l'approuve.
3. **Sur Imladris, rendre la console lectrice exige de séparer les identités** d'un même hôte. C'est le
   seul vrai problème d'Azure de FS1 (Q3).
4. **Le restore n'est pas une action de la watch.** Elle ne restaure jamais, par décision (SEC7 :
   « même un bogue ou une décision détournée ne le pourrait pas »). Et les identités de la console
   et du bot doivent devenir lectrices (Q2).

---

## 2. Le modèle

### 2.1 Vue d'ensemble

```
console (jeton SEC1)          bot (ButtonPolicy)
   │ clé du service              │ clé du service
   ▼                             ▼
runs/console/queue/<id>.json   runs/bot/queue/<id>.json        ← un répertoire par écrivain (SEC18)
   └──────────────┬──────────────┘   (montés en lecture seule chez la watch)
                  ▼
watch : lire (borné) → forme → signature (clé épinglée) → fraîcheur → nonce (registre de la watch)
      → verbe permis à ce service → rattachement (proposition signée par la watch, ou son état)
      → gardes du geste → _vm_lock → exécution (le code de la watch) → vérification → noté
                  ▼
runs/glorfindel/queue/<id>.json  ← reçu signé par la watch (eregion.action-queue/1)
   ▲ lu par la console (déjà montée) et par le bot (montage ajouté, lecture seule)
```

### 2.2 Les verbes : une liste fermée

| Verbe | Rattaché à | Console | Bot |
|---|---|---|---|
| `isolate_vm` | une carte, et sa proposition | oui | non |
| `block_ip` (`scope` : `vm` ou `subnet`) | une carte ; l'IP de la proposition, ou celle de l'humain si la proposition n'en a pas (`api.py:1480-1487`) | oui | non |
| `snapshot` | une carte, ou une VM du périmètre de la watch | oui | non |
| `release_isolation` | une carte (`release_hold`), ou une isolation que la watch tient | oui | non |
| `reset` | une isolation ou des blocages que la watch tient ; pour le bot, une carte `verification_failed` | oui | oui |
| `unblock_ip` | un blocage de cette IP sur cette VM, que la watch tient (`_vm_block`) | oui | non |
| `promote_block` | idem, `scope` `vm` | oui | non |
| `hold_lift` (LEV3, Q12) | une isolation que la watch tient : la levée après restore retenue (`lift_holds.json`), une garde seulement | oui | non |
| `clear_lift_hold` (LEV3, Q15) | une retenue posée : un geste humain, tracé (le reçu, le journal de la console) ; la watch ne retire jamais une retenue | oui | non |

Un verbe hors de cette liste est refusé, et le restore n'y est pas (Q2). Les verbes permis à
chaque service sont fixés dans le code de la watch, jamais lus dans la demande.

### 2.3 La demande

Un fichier JSON par demande, `<id>.json`. Il est écrit à côté, puis renommé
(`channel_reader.write_file`), en 0600, jamais à travers un lien.

```json
{
  "v": 1,
  "kind": "request",
  "id": "<128 bits aléatoires, hex : le nonce et le nom du fichier>",
  "service": "console",
  "by": {"via": "console-token", "user": "", "name": "", "session": "<8 hex de la session>"},
  "verb": "isolate_vm",
  "resource_id": "/subscriptions/…/virtualMachines/<vm>",
  "ip": "",
  "scope": "",
  "card": {"id": "<id de la carte>", "proposal": "sha256:<condensé de la proposition signée>"},
  "issued_at": "2026-11-04T10:00:00.000+00:00",
  "expires_at": "2026-11-04T10:02:00.000+00:00",
  "key": "SHA256:<empreinte de la clé du service>",
  "sig": "<Ed25519, base64>"
}
```

- **Les champs sont exacts.** Aucun de plus, aucun de moins, chacun de son type. Hors carte, `card`
  vaut `null`. C'est le principe de `eregion_core/exercise_request.py:94-96` : un champ de plus
  refuse la demande. La taille est bornée à 4 Ko.
- **Un seul champ facultatif, `door`** (LEV5, 05/12, #1655) : l'état de la porte qu'un humain a
  confirmé pour une levée (`open`, `closed`, `unreadable`, `not_read`), dit seulement par
  `release_isolation` et `reset` — ailleurs, ou d'une autre valeur, la demande est `malformed`. Il est
  signé avec les autres. La watch, après le plan de la levée, la refuse (`guard`, la raison dans le
  reçu) quand la porte lue au geste, ou à défaut celle du serveur, lit `open` ou `unreadable` sans cet
  état exact (`docs/design/levee-probation.md`, « Ce que LEV5 a posé »). C'est un ajout au sens des
  contrats publics (`docs/design/contrats-publics.md` §3.1, Q3 ; FS1 est un format voisin, §2.5) : le
  domaine reste `eregion.action-request/1` et `v` reste `1` ; une watch plus ancienne refuse fermé une
  demande qui le porte (un champ de plus), et le dit.
- **Ce qui est signé** : `eregion.action-request/1`, un saut de ligne, puis le JSON canonique de
  tous les champs sauf `sig`. C'est `watch_key.message(domain, body)` (`eregion_core/watch_key.py:83-87`),
  sous un autre domaine. Une signature de demande ne se lit donc jamais comme un battement, ni comme
  ce que signe la watch.
- **`expires_at`** tombe au plus 120 s après `issued_at`. La console et la watch partagent l'hôte ;
  l'écart d'horloge toléré est de 30 s.
- **`by`** nomme l'humain, comme le service l'a authentifié (§2.7). C'est une parole du service,
  gardée au journal. Ce n'est pas une preuve.

### 2.4 La proposition, signée par la watch

C'est là que FS1 reprend la clé de la watch, comme SEC19 l'a prévu (`docs/design/watch-key.md`,
« FS1 reprend cette clé »). Quand la watch écrit une carte qui retient une action
(`glorfindel/escalations.py:130`, `record`), elle y joint une **proposition** :

```json
"proposal": {"v": 1, "kind": "proposal", "card": "<id>", "action": "isolate_vm",
             "resource_id": "…", "ip": "", "port": null, "escalation_type": "mode_hold",
             "issued_at": "…", "seq": 1730714400000, "key": "SHA256:…", "sig": "…"}
```

Elle la signe sous `eregion.action-queue/1`, avec `Signer.sign` (`watch_key.py:109-110`) et son
compteur `next_seq` (`:104-107`). Le champ `kind` est signé, si bien qu'une proposition ne se lit
jamais comme un reçu. La watch re-signe la proposition quand la carte se rafraîchit (`last_seen`).

**Ce qu'elle signe vient d'elle (SEC-B).** L'action, la cible, le type, l'adresse et le port viennent
de ce que la watch tient elle-même, jamais d'une carte relue dans `escalations.jsonl`, qui a d'autres
écrivains (la console, le bot, la CLI) :
- à l'écriture d'une carte (`record`), de sa propre décision : les arguments de l'appel ;
- au rafraîchissement (`refresh`), de la proposition qu'elle a signée elle-même sur cette carte, et
  seulement si la carte la porte encore. Elle s'en souvient en mémoire, par l'identifiant de la carte
  (tiré par la watch, `uuid4`, ou celui de la carte où sa décision s'est fondue), jamais par le
  `signal_id`, que chacun peut prévoir. Une carte écrite par une autre main, ou dont la proposition
  a été remplacée ou retirée, n'est jamais signée par un rafraîchissement.

Après un redémarrage, la mémoire est vide : un rafraîchissement ne signe plus rien de nouveau, la
proposition déjà là tient jusqu'à l'âge de l'approbation, et la décision suivante de la watch en
signe une neuve. La watch ne signe jamais une cible ni une adresse hors ASCII (§2.8).

La demande nomme le condensé de la proposition. À l'exécution, la watch :
- vérifie sa propre signature avec la moitié publique de sa clé en mémoire, et non avec une valeur
  lue sur le disque ;
- vérifie le condensé ;
- vérifie que la carte est encore en attente ;
- vérifie que la proposition n'a pas déjà servi : une proposition, une exécution, et la watch tient
  ce registre.

**Ce que cela ferme** : une carte forgée dans `escalations.jsonl` n'a pas de proposition qui tienne.
La console ne peut donc approuver que ce que la watch a proposé. Une carte écrite avant FS1, sans
proposition, est refusée (`proposal_missing`) : il faut la CLI, ou attendre que la détection se
reproduise.

**Une nuance (relecture de FS1a), fermée pour le port (SEC-B), puis tout à fait (FS1i).** La dédup de `record` fond une
détection dans la carte en attente de même action, même cible et même type : une carte forgée qui
attend reçoit donc la proposition de la watch si la watch décide ensuite cette même action sur cette
même VM. Ce qu'elle signe alors est sa propre décision, **port compris** : depuis SEC-B, le port vient
des `action_params` de la décision, plus de ceux de la carte, et la carte les reprend, si bien que
ce qu'elle dit et ce qui est signé s'accordent. Le texte de la carte forgée (sa raison, ses étapes)
n'était pas signé, et la carte restait celle de l'autre main. **FS1i (#1770, §16) la ferme** : dans la
watch, la dédup ne fond une décision que dans une carte qu'elle a écrite (`glorfindel/own_cards.py`, un
registre dans `~/.eregion/watch-queue`, qui survit à son redémarrage) ; une carte d'une autre main reste
ce qu'elle est, sans proposition, et la watch écrit la sienne à côté. Une approbation n'exécute que ce
que la watch a décidé, sur une carte qu'elle a écrite.

### 2.5 Où la demande est déposée

**Dans le répertoire de `runs/` de son écrivain** (SEC18, `eregion_core/runs_layout.py:1-30`) :
- `runs/console/queue/` pour la console. La watch monte déjà `runs/console` en lecture seule
  (`docker-compose.yml:151`).
- `runs/bot/queue/` pour le bot. C'est un **nouvel écrivain**, `bot`, ajouté à `WRITERS`
  (`runs_layout.py:49`). Aujourd'hui, le bot écrit dans `runs/console/` avec la console
  (`runs_layout.py:9`). Avec un répertoire à lui, le répertoire dit l'écrivain, et la clé doit être
  celle de ce répertoire.

Pourquoi pas ailleurs :
- Pas `~/.glorfindel` : les trois services l'écrivent.
- Pas `~/.eregion/console/` : la watch ne doit jamais le monter, parce que le plan rouge de Dagorlad
  y vit (modèle de menace, §1, ligne « I »).

La watch ne vide jamais le répertoire d'un autre : elle le monte en lecture seule. La console et le
bot retirent leurs demandes une fois le reçu lu, ou au bout d'une heure.

**Le registre de la watch** (les nonces vus et les propositions consommées) vit dans un répertoire
que seule la watch monte : `~/.eregion/watch-queue/`, à côté de `~/.eregion/watch-key/`
(`docker-compose.yml:166`). Il n'est jamais sous `~/.glorfindel` ni sous `runs/`, comme la clé
(`watch_key.py:113-123`). Chaque entrée est gardée jusqu'à `expires_at` plus l'écart d'horloge ; une
proposition consommée l'est tant que sa carte vit.

### 2.6 Qui signe, avec quelle clé, et comment la watch la connaît

**Une paire Ed25519 par service** (Q1, l'option recommandée). La clé est tirée au premier démarrage
du service, dans le répertoire que lui seul monte : `~/.eregion/console/queue_ed25519`, à côté du
jeton de SEC10, et `~/.eregion/bot/queue_ed25519`, un répertoire nouveau. Les règles sont celles de
`watch_key.load_or_create` (`:184-229`) :
- 32 octets, en 0600 ;
- tirée dans un fichier à part, puis publiée par un lien ;
- jamais lue à travers un lien, ni quand elle appartient à un autre utilisateur ;
- refusée si elle est lisible par d'autres.

Ce mécanisme se factorise, sans être copié.

**La watch épingle les clés publiques**, comme l'injecteur épingle la sienne (SEC19). Elle les lit
dans **son environnement**, et nulle part ailleurs :
`EREGION_QUEUE_KEYS=console=ed25519:…,bot=ed25519:…`. Le geste est
`make queue-keys` (ce poste), ou `make imladris-queue-keys` (Imladris, par SSH, la clé d'hôte
épinglée). Il donne la ligne à poser dans `.envrc` ou dans `host.env`. Sans épinglage, la watch
refuse chaque demande de ce service, le geste dit, et la console grise ses boutons d'écriture en le
disant (§2.10).

Le reste suit :
- **Une clé tournée** est refusée avec les deux empreintes, comme un battement d'une autre clé
  (`watch_key.py:307-310`).
- **La watch ne tire pas de seconde clé** : SEC19 le voulait ainsi, et cela reste vrai. Les clés de
  la console et du bot sont celles d'autres signataires. Elles ne remplacent pas la sienne.

Une clé par humain, ou par session, est écartée pour FS1 (Q1) :
- **par session** : la clé vivrait dans le même processus, sans aucun gain ;
- **par humain** (une passkey dans le navigateur, WebAuthn) : c'est le seul choix qui ferme une
  console compromise. Mais il demande des comptes, ce que le modèle de menace écarte avant la 1.x
  (§1, « Choix assumé »), et le bot ne peut pas le porter.

### 2.7 L'humain

- **La console** : le jeton de SEC1 et sa session de 12 h. La demande porte
  `by.via = "console-token"` et un identifiant court de la session, une HMAC de sa date d'émission
  et jamais le jeton. Cela sépare deux navigateurs au journal. Il n'y a ni comptes ni rôles avant la
  1.x.
- **Le bot** : l'id Discord de l'utilisateur, autorisé par `ButtonPolicy` (`bot.py:361-385`). La
  demande porte `by.via = "discord"`, `by.user` (l'id) et `by.name` (son nom affiché, gardé tel quel
  au journal, échappé à l'affichage). La watch relit aussi `by.user` contre **sa propre copie** de
  `DISCORD_ALLOWED_USERS` et `DISCORD_ALLOWED_ROLES`, sans secret. Cela attrape un bot mal réglé,
  pas un bot compromis, qui peut nommer n'importe quel utilisateur autorisé : c'est écrit au §3.2.

### 2.8 La vérification par la watch

Un fil de la watch relève les deux répertoires chaque seconde. Chaque demande suit cet ordre, du
moins cher au plus cher : **aucun appel au cloud avant l'étape 9**, comme la garde V1.

1. **Lire** : un fichier ordinaire, sans lien, sans blocage, borné (le lecteur commun, SEC8 et
   SEC15). Sinon : `malformed`.
2. **La forme** : les champs exacts, leurs types, `kind = "request"`, `v = 1`. Sinon : `malformed`.
3. **Une signature** : sans `sig`, `unsigned`.
4. **La clé** : `key` doit être l'empreinte de la clé épinglée pour **ce répertoire**. Aucune
   épinglée : `no_key_pinned`, le geste dit. Une autre : `unknown_key`, les deux empreintes dites.
5. **La signature tient**, sous `eregion.action-request/1`. Sinon : `bad_signature`.
6. **`service`** est celui du répertoire et de la clé. Sinon : `wrong_service`.
7. **Le temps** :
   - `issued_at` plus de 30 s devant : `not_yet_valid` ;
   - `expires_at − issued_at` au-delà de 120 s : `too_long` ;
   - `expires_at` passée : `expired`.
8. **Le nonce** : `id` déjà vu, `replayed`. Le registre est écrit **avant** l'exécution, et un
   registre illisible ou qu'on ne peut écrire refuse : `seen_store_unavailable`. Pour une action,
   c'est l'inverse du compteur de SEC19, où un fichier qu'on ne peut écrire n'est pas un refus
   (`watch_key.py:335-339`) : ici, on ferme.
9. **Le verbe** : hors liste, `unknown_verb` ; hors des verbes de ce service, `verb_not_allowed`.
   Le débit est borné par service (30 demandes par minute) : au-delà, `rate_limited`. **Les
   identifiants** (SEC-B) : la ressource, l'adresse, la portée et la carte en ASCII seulement, sinon
   `not_ascii` — une casse repliée hors ASCII nomme une autre chaîne.
10. **Le rattachement** : la proposition (§2.4), ou l'état que la watch tient pour cette VM ou cette
    IP. Sinon : `proposal_missing`, `proposal_mismatch`, `proposal_consumed`, `card_not_pending`
    ou `nothing_to_undo`. **La demande et la proposition se comparent à l'octet** (SEC-B) : la
    cible de la demande est celle de la proposition, telle quelle, sinon `proposal_mismatch`. La
    console et le bot la recopient de la proposition (`eregion_console/api.py`, `_approve_queued` ;
    `glorfindel/bot.py`, `_deposit_reset`). Seule la carte et sa proposition se comparent sans la
    casse (un id ARM ne la distingue pas), en ASCII seulement.
11. **Les gardes du geste** (§2.9). Sinon : `guard`, avec la raison.
12. **La posture** : une watch en lecture seule (`GLORFINDEL_READ_ONLY`) refuse, `read_only`.

### 2.9 L'exécution : les gardes rejouées

**Une demande signée n'est jamais un passe-droit.** Une fois la demande vérifiée, la watch rejoue
les gardes que la console et le bot appliquent aujourd'hui. Elles passent du côté de la watch, et
le code est partagé, jamais recopié :
- l'approbation en un clic : les types de carte approuvables (`_APPROVABLE_TYPES`, `api.py:1362`),
  l'âge de la carte (`GLORFINDEL_APPROVAL_MAX_AGE_H`), un restore survenu après la carte
  (`_approval_refusal`, `api.py:1381`) ;
- aucune carte ancrée (`_ANCHORED_TYPES`, `api.py:1628` et `bot.py:65`) ;
- une IP qui est une seule adresse, hors de `never_block` (`blockable_ip`, `policy.py:143-157`) ;
  un `scope` qui vaut `vm` ou `subnet` ;
- une VM résolue sans ambiguïté (`AmbiguousVM`) et dans le périmètre de la watch ;
- pour `unblock_ip` et `promote_block`, le blocage de cette IP sur cette VM, jamais le premier venu
  (`_vm_block`, CON-K) ;
- pour le Revert du bot, une carte `verification_failed` en attente (`bot.py:697-703`).

**Les gardes du modèle ne s'appliquent pas** : la porte de confiance, les tirages qui s'accordent,
le mode. C'est le sens même d'une approbation humaine, et c'est déjà le cas aujourd'hui. Le mode
`human_only` retient l'action autonome, pas l'action qu'un humain approuve. Le destructif n'est
dans aucun verbe.

**L'exécution** se fait sous `_vm_lock`, avec les fonctions de la watch : celles d'`execute_action`
(`agent.py:1761`), et pour la levée, le reset et le déblocage, celles de la CLI, sorties de
`cli.py` en fonctions appelables. Ensuite, la vérification (ce que fait `_verify_approved`
aujourd'hui), le geste noté au fil, une carte `verification_failed` si la vérification n'est pas
`True`, et la carte réglée. Une demande en vol n'est jamais coupée au milieu.

**La cible exécutée est celle de la proposition signée** (SEC-B) : une fois la demande rattachée, la
garde, le verrou de la VM, l'appel au connecteur et le reçu prennent la cible et l'adresse de la
proposition vérifiée, jamais l'écriture qu'en fait la demande.

### 2.10 Le retour : le reçu

La watch écrit `runs/glorfindel/queue/<id>.json`, en le remplaçant à chaque étape : `accepted`,
puis `done` ou `failed`, ou `refused` dès la vérification. Elle le signe sous
`eregion.action-queue/1`, `kind = "receipt"`.

Le reçu porte :
- la demande (son `id`, son verbe, sa cible) ;
- l'état, le code et la raison ;
- le résultat et la vérification ;
- l'heure.

Il ne porte jamais la signature de la demande, et jamais rien de ce qu'elle ne nomme pas.

- **La console** monte déjà `runs/glorfindel` en lecture seule (`docker-compose.yml:260`). La route
  d'approbation dépose la demande, puis attend le reçu `accepted` ou `refused` jusqu'à 10 s, et le
  rend. La page suit `done` ou `failed` par `GET /api/queue/<id>` : une levée multi-NIC prend des
  minutes (`api.py:1141`). Une demande expirée sans reçu se dit : « la watch n'a pas pris la demande
  en 120 s ».
- **Le bot** reçoit `runs/glorfindel/queue` en lecture seule, ce seul sous-répertoire, et dit le
  reçu dans le fil de la VM. La carte reste ouverte tant que le reçu n'est pas `done` (SEC4c).
- **L'état de la file** : la watch publie `runs/glorfindel/queue/status.json`, signé. Il dit sa
  posture (écriture ou lecture seule), les empreintes qu'elle épingle par service, et depuis quand
  elle relève la file. La console grise les boutons d'écriture quand ce statut manque, est périmé,
  ou ne connaît pas sa clé, et elle dit pourquoi. Le drapeau `read_only` de la page vient donc de la
  watch, et non plus de l'environnement de la console.
- **La signature des reçus** est une défense en profondeur. Sur un même hôte, le montage suffit ;
  la console ou le bot sur un autre hôte la vérifieraient avec la clé de la watch épinglée
  (`EREGION_WATCH_KEY`), comme un injecteur.

### 2.11 Les refus

| Code | Cas | Dit où | Carte |
|---|---|---|---|
| `malformed` | illisible, trop grand, un lien, un champ de plus ou de moins, un type faux | reçu, journal de la watch, compté | — |
| `unsigned` | sans signature | idem | **critique** : quelqu'un écrit dans la file de ce service |
| `no_key_pinned` | aucune clé épinglée pour ce service | reçu, statut (le geste) | — |
| `unknown_key` | signée d'une autre clé (une clé tirée de nouveau, ou une autre main) | reçu, avec les deux empreintes | **critique** |
| `bad_signature` | un champ changé après la signature, une signature faite pour un autre domaine | reçu | **critique** |
| `wrong_service` | la clé de la console dans le répertoire du bot, ou l'inverse | reçu | **critique** |
| `not_yet_valid`, `too_long`, `expired` | la fraîcheur (`expired` : la watch était arrêtée ou lente) | reçu | — |
| `replayed` | le nonce déjà vu | reçu | **critique** |
| `seen_store_unavailable` | le registre de la watch illisible ou qu'on ne peut écrire | reçu, journal | une carte (pas critique) |
| `unknown_verb`, `verb_not_allowed` | hors liste, ou hors des verbes du service | reçu | `verb_not_allowed` : **critique** |
| `rate_limited` | plus de 30 demandes par minute | reçu (le premier), compté | — |
| `proposal_*`, `card_not_pending`, `nothing_to_undo` | le rattachement | reçu | — |
| `guard` | une garde du geste (§2.9) | reçu, avec la raison | — |
| `read_only` | la watch en lecture seule | reçu, statut | — |
| `not_ascii` | un identifiant hors ASCII (SEC-B) | reçu | — |
| `busy` | toutes les exécutions prises et la liste d'attente pleine (SEC-B) | reçu, statut | — |
| `no_slot` | acceptée, mais aucune exécution libérée avant sa fin de vie (SEC-B) | reçu | — |

Les cartes critiques sont décidées par le code, comme celles d'AL1 et de SID1 : ni modèle, ni
action. Il y en a au plus une par service et par heure. Une demande refusée ne laisse jamais de
trace sur Azure. Chaque refus est compté, comme `channel_refusals.json` (SEC3).

### 2.12 Ce qui ne passe pas par la file

- **La CLI de l'opérateur** (Q4) : c'est un geste à la main sur l'hôte, dans le conteneur de la
  watch sur Imladris (`docker exec`), ou avec le principal de la watch sur un poste (`AZURE_CLIENT_*`,
  `.envrc.example`). Elle garde l'appel direct : c'est l'issue de secours, et elle tient l'identité
  de la watch. **Pour la configuration, depuis le 26/11** (`configuration-console.md` §3.3, décision de
  Jonathan) : un relâchement qu'elle écrit dans le fichier est retenu jusqu'à confirmation, comme tout
  autre ; la confirmation tapée à la CLI, sur l'hôte, l'applique sans attendre le délai, bot arrêté
  compris (proposé), et le geste d'urgence vers `human_only` reste immédiat. Les gestes sur Azure
  ci-dessous gardent l'appel direct. « Seule la watch tient le rôle d'écriture » reste vrai. Lancée dans le conteneur de
  la console, la CLI y échoue, et c'est voulu. Ses gestes d'écriture, chacun sous le verrou de la
  VM et dans l'état de l'hôte où elle tourne (`~/.glorfindel`) :

  | Geste de la CLI | Ce qu'il fait | Ses gardes | L'état |
  |---|---|---|---|
  | `release <vm>` | lève l'isolement (`connector.release_isolation`) | rien à lever : l'état effacé (`gestures.release_needed`) | effacé |
  | `unblock <ip> <vm>` | retire le blocage de cette IP (`connector.unblock_ip`) | — | entrée retirée |
  | `reset <vm>` | lève tout ce que l'état tient (`gestures.reset_*`) | — | effacé |
  | **`isolate <vm>`** (CMD1, #797) | isole (`connector.isolate_vm`), puis la vérification de la console (`approval.verify_approved`) | la VM du périmètre de la watch, jamais la VM où une carte n'est qu'ancrée (AL1) (`gestures.direct_refusal`) ; des identifiants qui écrivent | écrit, relu par la réaffirmation, levé par `release` |
  | **`block <ip> <vm> [--scope vm\|subnet]`** (CMD1) | bloque (`connector.block_suspicious_ip`), puis la vérification | les mêmes, et une seule adresse d'hôte hors de `never_block` (`gestures.address_refusal`) | écrit, relu, levé par `unblock` |
  | `snapshot`, `restore` | le coffre (Q2 pour le restore) | — | le job |

  `isolate` et `block` sont l'approbation d'une carte tenue par la console, sans la carte, d'un
  terminal : la console fermée, la carte de la réaffirmation sur une carte réseau non couverte, ou
  aucune carte. Ils ne résolvent aucune carte : celle du même geste est dite, et l'humain l'acquitte.
  Les gardes du modèle ne s'y appliquent pas, comme pour une approbation (§2.9). Lancés sur un poste
  pendant que la watch tourne sur Imladris, ils écrivent l'état du poste, qu'Imladris ne relit pas :
  la CLI le dit ; sur Imladris, le geste se lance dans le conteneur de la watch.
- **Le restore** (Q2) : hors de la file, et hors de la console et du bot.
- **La demande de Dagorlad** (DG-b) : elle ne touche pas Glorfindel. Orodruin la juge, et
  l'opérateur la porte.

### 2.13 La watch arrêtée

Sans watch, aucune action humaine ne part de la console ni du bot : les demandes expirent, et c'est
dit. Il reste la CLI, dans un conteneur de la watch lancé pour l'occasion
(`docker compose run --rm watch glorfindel …`). C'est une perte de disponibilité, assumée : une
console qui tombe n'empêche déjà pas la watch d'agir (modèle de menace, §1, ligne « D ») ; une watch
qui tombe, la console ne la remplace plus.

---

## 3. Les menaces

### 3.1 Ce que FS1 ferme

- **Une console ou un bot compromis n'écrit plus sur Azure.** Son identité est lectrice : le jeton
  qu'il tire ne permet ni d'écrire un NSG, ni de lancer `runCommand`. C'est le point de SID1 : la
  commande libre, en root, sur une VM défendue.
- **Il ne peut demander que des verbes fermés** : sur des cartes que la watch a signées, ou sur ce
  que la watch tient. La watch rejoue chaque garde.
- **Une carte forgée ne s'approuve pas** : la proposition ne tient pas.
- **Une demande forgée par un autre écrivain, rejouée ou périmée est refusée**, et c'est dit.
- **SID1 se resserre** : seule l'identité de la watch peut lancer `runCommand`. Un `runCommand` sous
  une autre identité de Glorfindel devient un 403 sur Azure, et plus une coupure qu'on rattache.

### 3.2 Ce qu'il laisse ouvert

- **Une console compromise signe comme la console.** Elle peut demander toute levée, tout reset et
  tout déblocage de ce que la watch tient, et donc défaire un confinement. Elle peut approuver toute
  carte en attente. La signature lie le service, pas l'humain. Seule une clé par humain fermerait ce
  point (Q1, l'option 2, en 1.x).
- **Le bot nomme l'humain** ; il ne le prouve pas.
- **La watch compromise, root sur l'hôte, ou la clé SSH d'Imladris** : l'identité d'écriture est à leur
  portée. C'est le même périmètre qu'aujourd'hui, en moins de conteneurs.
- **L'état local que la console et le bot écrivaient** (`~/.glorfindel`) : l'original d'une
  quarantaine, que la levée réassocie, une coupure enregistrée, un mode d'autonomie, une règle
  approuvée, un acquittement. Une console compromise s'en servait pour faire agir la watch.
  **FS1f et FS1i le ferment** (Q5) : ces écritures passent par la file, et la console et le bot montent
  `~/.glorfindel` en lecture seule. Le mode d'abord (FS1f, #1600, §15) : la console le demande par la
  file, la watch seule écrit `glorfindel-config.yaml`, et la console n'écrit plus la préparation
  (`readiness.json`). **Puis le reste** (FS1i, #1770, §16) : les règles approuvées, les acquittements et
  les verdicts sont des demandes de l'état local ; `~/.glorfindel` est en lecture seule chez la console
  et le bot, `readiness.json` compris : une console compromise n'y forge plus de réserves acceptées.
  **Reste ouvert** : l'exécuteur de restore et la CLI de l'opérateur l'écrivent encore, hors de la
  console et du bot. `~/.cache/chroma` (le modèle d'embedding que la watch charge) n'est plus monté chez eux
  depuis FS1j (#1793, §16).
  - **`vm_notices.jsonl`** (DRN2, #754) : ce que la watch dit d'une VM hors d'une carte (la clôture
    d'une coupure des sessions), que le bot poste dans le fil de la VM. Il ne décide de rien : la
    watch n'y lit que « cette clôture a-t-elle été dite ? », jamais une issue — l'issue d'une
    coupure est celle relue sur Azure, écrite dans l'état d'isolation. Un écrivain forgé peut y
    faire taire une clôture (sa clé prise d'avance), en faire dire une deux fois (sa ligne retirée),
    ou faire poster par le bot un texte, échappé, dans un fil ; jamais déclarer une session coupée.
    Depuis FS1i (#1770, §16), en lecture seule chez la console et le bot avec le reste.
- **La CLI** garde l'appel direct (Q4).
- **Sur Imladris, la séparation des identités** repose sur ce que l'option retenue au Q3 tient : un
  pare-feu, ou un montage. Elle se mesure (§5).

### 3.3 La mise à jour du modèle de menace

Le lot qui ferme FS1 (FS1e) écrit ces changements dans `docs/design/modele-de-menace.md` — **fait le
06/12 (§14)**, sauf la fermeture de « l'identité unique d'Imladris », qui attend la séparation de FS1d
(Q-B, Q-C) :
- **§5, la ligne « E »** de l'identité de réponse partagée : « Seule la watch tient l'écriture. La
  console et le bot sont lecteurs, et une action humaine est une demande signée, vérifiée, puis
  rejouée par les gardes (FS1) » ; SID1 y reste, resserré.
- **§5, « Ouvert »** : « l'action approuvée confiée à la watch seule, par une file signée —
  planifié : #413 » passe dans « ce qui tient ». « L'identité unique d'Imladris, partagée par la watch,
  la console et le bot » se ferme selon le Q3. « Une identité managée par conteneur » reste
  ouverte.
- **§5, l'encadré de la posture d'Imladris** : « un clic d'approbation dans la console, ou un bouton du
  bot, écrit sur le banc » devient « dépose une demande que la watch juge ».
- **§2** : les nouveaux répertoires, `runs/console/queue/` et `runs/bot/queue/`, le registre de la
  watch, les reçus. S et T : une demande forgée, rejouée, d'un autre écrivain. E : une carte ou un
  état forgés.
- **§3, la ligne « E »** (« un bouton exécute plus que prévu ») : il dépose une demande, et la watch
  la juge.
- **§1** : la ligne « E » d'une console compromise ; le choix assumé (« un jeton, tous les droits de
  la console ») se lit désormais comme « tous les verbes de la file ».

---

## 4. La migration

### 4.1 L'ordre

1. **La file à côté de l'appel direct** (FS1a, FS1b). La watch relève la file et l'exécute. La
   console et le bot ne déposent une demande que si `EREGION_ACTION_QUEUE=1` ; sinon, l'appel
   direct reste. Rien ne change par défaut.
2. **La file par défaut** (FS1c prépare, FSD1 fait, §12). L'appel direct ne reste que derrière
   `EREGION_ACTION_QUEUE=0`, le temps d'une release ; les clés épinglées sur Imladris avant la release
   qui bascule.
3. **Les identités lectrices** (FS1d). Les rôles de la console et du bot sont retirés, et Imladris est
   séparé (Q3). À partir de là, l'appel direct échoue sur un 403, et c'est dit.
4. **Le retrait de l'appel direct** (FS1e, ✅ 06/12, §14). Plus aucun appel d'écriture dans
   `eregion_console/` ni dans le bot, prouvé par un test. Le modèle de menace passe au « tenu ».
   « 0 » n'est plus une issue de secours : il refuse chaque geste de la console et du bot ; la CLI de la
   watch sur son hôte reste (Q4).
5. **Les écritures locales** (FS1f, selon le Q5).

### 4.2 Les gestes de Jonathan

- **L'épinglage** : `make imladris-queue-keys`, puis la ligne `EREGION_QUEUE_KEYS` dans
  `host.env`, puis `make imladris-push` — **avant** la release de FSD1 (§12). Sur un poste :
  `make queue-keys`, puis `.envrc`. **La 0.8.0 porte FSD1 et FS1e ensemble** (décision de Jonathan,
  04/12) : sans clés, « 0 » ne garde plus aucun geste de la console ni du bot — l'ordre de §14 tient.
- **Les copies de la liste Discord** dans l'environnement de la watch (§2.7).
- **Au banc, avec FS1c** : une approbation d'isolation sur gondolin par la file, puis sa levée, et
  un Revert du bot. On y vérifie les reçus et les cartes critiques (une demande non signée déposée
  à la main).
- **Les identités, avec FS1d, dans cet ordre**, pour qu'aucune approbation ne reste sans
  exécutant :
  1. la file par défaut, mesurée ;
  2. le plan d'Imladris relu, sans `YES` ;
  3. la séparation d'Imladris appliquée (Q3) ;
  4. sur un poste, `az role assignment delete` de **Response** pour la console et le bot, et de
     **Session Drain** pour la console seule (le bot ne l'a jamais tenu) ; `session_drain_principals`
     vidé ; **Restore**, **Restore Neutralize** et **Restore Staging** (et `restore_principals`) :
     une fois TOT1 allumé (§13, Q-D, §17) — d'ici là, ils restent : sans eux, la CLI qu'ils lancent ne restaure pas ;
  5. `az role assignment list --assignee <principal> --all` ne montre plus que `Reader` (et
     `Log Analytics Reader` pour la console), plus les trois rôles du restore tant que l'étape 4
     attend TOT1 allumé (`docs/operations.md`, « Le retrait des rôles d'écriture de la console et du bot »).
- **Une release** : la release de FS1c doit être publiée avant FS1d.

### 4.3 Les tests

Ni Azure ni modèle, avec un `HOME` jetable, comme toute la suite.
- **`tests/unit/test_action_queue.py`** : le format, la signature, un refus par code du §2.11, et
  l'ordre de la vérification (une demande non signée n'atteint jamais le faux connecteur).
  S'y ajoutent :
  - un registre illisible, qui refuse ;
  - un même nonce, accepté une fois ;
  - une proposition consommée ;
  - une signature de demande lue comme proposition, ou de battement lue comme demande, toutes deux
    refusées, comme `test_a_signature_under_another_domain_never_reads_as_a_heartbeat`.
- **`tests/unit/test_action_queue_watch.py`** : le fil de la watch sur le faux Azure. Une demande
  acceptée exécute une fois, se vérifie et écrit son reçu. Une carte forgée, sans proposition, est
  refusée. Les gardes de `_approval_refusal` sont rejouées. Le Revert du bot passe, son isolate est
  refusé.
- **Le bout en bout** : `tests/unit/console_client.py`. Un clic d'approbation donne une demande,
  puis la watch, puis le reçu, puis la réponse de la route. Et le bot donne la même chose.
- **La machine à invariants** (`tests/unit/test_invariants.py`, le faux Azure) : une action
  « demande de la console » s'ajoute. Une propriété nouvelle : toute écriture sur Azure est faite
  par l'identité de la watch (le faux Azure note l'appelant), et aucune écriture ne suit une demande
  refusée.
- **Les montages** (`test_runs_mounts.py`, `test_profiles.py`) : la watch monte `runs/console` et
  `runs/bot` en lecture seule. Le bot monte `runs/glorfindel/queue` en lecture seule, et rien d'autre
  de `runs/glorfindel`. Aucun service ne monte `~/.eregion/watch-queue/` sauf la watch, et aucun ne
  monte les clés d'un autre.
- **La frontière du code** (FS1e), un test statique comme `test_provider_boundary.py` : aucun module
  de la console ni du bot n'appelle une écriture du connecteur, ni la CLI d'écriture.
- **Les mutants** : un par contrôle de la vérification, et un par garde rejouée. Une quarantaine en
  tout. La plage se demande à l'Orchestre, jamais choisie seul.

### 4.4 Les lots et leurs estimations

En jours de travail effectif, à ±50 %, comme la ROADMAP.

| Lot | Contenu | Sessions | Estimation |
|---|---|---|---|
| **FS1a** ✅ 05/11 | Le format et sa vérification : `eregion_core/action_queue.py` (forme, domaines, signature, fraîcheur, nonce, les refus), la clé de service tirée (factorisée avec `watch_key`), la proposition signée sur les cartes par la watch. Tests et mutants. Aucun changement de comportement. | Glorfindel | 2–3 j |
| **FS1b** ✅ 05/11 | La watch relève la file : le fil, le registre, le rattachement, les gardes rejouées (sorties de la console en code partagé), l'exécution sous `_vm_lock`, les reçus et le statut signés, les cartes critiques. La console et le bot déposent, derrière `EREGION_ACTION_QUEUE=1`. Le nouvel écrivain `runs/bot/`, les montages. | Glorfindel, Console, bot | 4–5 j |
| **FS1c** ✅ 05/11 | Les routes d'écriture asynchrones (`GET /api/queue/<id>`, la page suit le reçu), le bot dit le reçu, les boutons grisés selon le statut de la watch, les retouches de FS1b ; la bascule préparée (§9). La mesure au banc avec Jonathan, puis le défaut : une ligne. | Console, bot, Tests | 2–3 j |
| **FSD1** ✅ 05/12 | La file par défaut (§12) : une seule lecture du drapeau, « 0 » seul pour l'appel direct ; `host_env.py --check` et le préflight du CD tiennent la file à ses clés ; un premier Imladris écrit « 0 », dit. | Glorfindel, Console, Imladris | 1 j + geste |
| **FS1d** | Les identités lectrices : le compose, `docs/operations.md` « Identités Azure », le Terraform d'Imladris selon le Q3, les rôles de la console et du bot, `GLORFINDEL_OWN_CALLERS`, la préparation (`check_permissions`) qui dit une console qui écrit encore. Les gestes de Jonathan. | Imladris (Infra), Glorfindel | 2–3 j + gestes |
| **FS1e** ✅ 06/12 | Le retrait de l'appel direct (§14), le test de frontière du code, le modèle de menace (§3.3), SID1 resserré. | Glorfindel, Console | 1–2 j |
| **FS1f** 06/12 (§15) | Selon le Q5, le mode : celui d'une VM et le défaut passent par la file, la préparation est notée par la watch, `glorfindel-config.yaml` en lecture seule chez la console et le bot. | Glorfindel, Console, bot | 3–4 j |
| **FS1i** ✅ 06/12 (#1770, §16) | La suite du Q5 : les règles approuvées, les acquittements et les verdicts passent par la file ; la console et le bot montent `~/.glorfindel` en lecture seule ; le registre des cartes survit à un redémarrage. | Glorfindel, Console, bot | 3–4 j |
| **FS1g** ✅ 24/11 (en partie, §11) | Le Q2 a retenu l'option 2 : un exécuteur de restore à part. | Glorfindel, Imladris | 3–4 j |

**Total** : de 11 à 16 j pour FS1a–e. Avec FS1f, de 14 à 20 j. FS1g en sus.

---

## 5. Les hypothèses à mesurer (Azure, Docker)

Elles sont tirées de la documentation, jamais mesurées ici. Chacune se mesure au banc avant d'être
écrite comme un fait.
1. Le point de jeton de la VM (IMDS, `169.254.169.254`) répond à tout processus de la VM qui le
   joint, conteneurs en réseau `bridge` compris, sans autre preuve que l'en-tête `Metadata: true`.
   Le dépôt l'affirme pour Imladris (`docs/operations.md`), sans mesure citée.
2. Une identité managée attribuée par l'utilisateur, ajoutée à la VM, est servie par le même point
   à quiconque le joint et donne son `client_id`. Ajouter une identité ne sépare donc pas les
   conteneurs.
3. Une règle de la chaîne `DOCKER-USER` qui coupe `169.254.169.254` à un réseau Docker coupe le
   point de jeton à ses conteneurs, et à eux seuls. Un conteneur sans `NET_ADMIN` (`cap_drop: [ALL]`)
   ne peut pas la défaire (Q3, l'option recommandée).
4. Un principal à certificat dont la clé est tirée sur l'hôte, seul le certificat public étant
   téléversé (`az ad app credential reset --cert`), s'utilise par `EnvironmentCredential`
   (`AZURE_CLIENT_CERTIFICATE_PATH`) sans que la clé privée quitte l'hôte. Mais une fois volé, il
   s'utilise **hors de la VM**, contrairement à un jeton d'identité managée.
5. Une écriture refusée (403) d'une identité lectrice apparaît dans le journal d'activité. Si c'est
   le cas, une règle d'AL1 et de SID1 pourrait la dire.

---

## 6. Questions pour Jonathan

Une à la fois, l'option recommandée en premier.

**Q1. Qui signe la demande ?**
1. **Une clé par service (console, bot)**, épinglée chez la watch, et la watch signe ses
   propositions *(recommandé)*. Raison : le gain de FS1 est dans le rétrécissement (§3.1), et la
   signature lie la demande à son écrivain, indépendamment des montages. Le code de SEC19 sert
   presque tel quel. Ce que ça change : deux clés à épingler (un geste par hôte), et une console
   compromise signe encore comme la console (§3.2).
2. **Une clé par humain** (une passkey WebAuthn dans le navigateur), la console ne faisant que
   relayer. Ce que ça change : ferme la console compromise, mais demande des comptes et un
   enrôlement (le « choix assumé » du §1, avant la 1.x). Le bot ne la porte pas : ses boutons
   deviendraient un lien vers la console. Environ +5 à 8 j.
3. **Aucune clé côté service** : la provenance vient du seul répertoire (SEC18), et la proposition
   reste signée par la watch. Ce que ça change : aucun geste d'épinglage, mais la demande n'est plus
   « signée » au sens de #413, et un montage mal réglé suffit à la forger.

**Q2. Le restore, qui n'est pas une action de la watch ?**
1. **Hors de la file, et hors de la console et du bot** *(recommandé)*. Leurs boutons Restore
   montrent le plan (le moment, les points) et la commande. Le restore part de la CLI d'un poste,
   avec un principal de restore qu'on prend pour cette seule commande. C'est le principal de la
   console, renommé `EREGION_RESTORE_AZURE_CLIENT_*`, qui tient **Restore** et **Restore
   Neutralize** ; `restore_principals` le nomme. Raison : ainsi, la watch ne restaure jamais (SEC7),
   les services longs deviennent lecteurs, et le destructif reste un geste à la main. Ce que ça
   change : un clic de moins dans la console et le bot, et rien sur Imladris, qui ne restaure déjà pas.
2. **Un exécuteur de restore à part**, un quatrième service qui ne relève que les demandes de
   restore signées et ne tient que Restore. Ce que ça change : le bouton reste, mais il faut une
   identité de plus à séparer (sur Imladris, le même problème que le Q3) et le lot FS1g (+3 à 4 j).
3. **La watch restaure, sur une demande signée.** Ce que ça change : c'est le plus simple, mais cela
   défait la décision de SEC7, et une watch compromise pourrait écraser des disques. Déconseillé.

**Q3. Sur Imladris, comment séparer l'identité de la watch de celle de la console et du bot ?**
1. **L'identité managée reste à la watch, et le point de jeton est coupé à la console et au bot**
   par une règle du pare-feu de l'hôte (`DOCKER-USER`, posée par `deploy.sh`, sur un réseau Docker à
   eux) *(recommandé)*. Ils lisent avec un principal lecteur, dont le secret ou le certificat est
   dans `host.env`. Au démarrage, chacun vérifie qu'il ne joint **pas** le point de jeton, et refuse
   de démarrer s'il le joint. Raison : l'identité d'écriture reste liée à la VM, et ce qui peut fuir
   n'est qu'un lecteur. Ce que ça change : une règle de pare-feu à mesurer (hypothèse 3), un
   principal de plus, et `deploy.sh` qui a besoin de `sudo`.
2. **L'identité managée devient lectrice, et la watch écrit avec un principal à certificat** dont la
   clé est tirée sur Imladris, dans un répertoire qu'elle seule monte, comme sa clé de SEC19. Ce que ça
   change : pas de pare-feu, et des montages déjà testés en CI. Mais un certificat volé écrit
   **depuis n'importe où**, jusqu'à sa révocation (hypothèse 4), et il expire.
3. **Deux VM** : la watch seule sur l'une, la console et le bot sur l'autre. Ce que ça change : la
   séparation la plus nette, mais l'état de `~/.glorfindel` est aujourd'hui partagé entre eux, ce
   qui fait une refonte, et une VM à payer.

**Q4. La CLI de l'opérateur ?**
1. **Elle garde l'appel direct**, sous l'identité de la watch *(recommandé)*. C'est le geste à la
   main sur l'hôte et l'issue de secours quand la watch est arrêtée (§2.13). Raison : qui tient un
   shell sur l'hôte tient déjà l'identité. Ce que ça change : rien pour l'opérateur, mais la CLI
   reste un chemin hors de la file, dit au modèle de menace.
2. **Elle passe aussi par la file**, avec une clé « opérateur ». Ce que ça change : un seul chemin
   et un seul journal, mais plus d'issue de secours sans watch, et une troisième clé.

**Q5. Les écritures locales qui orientent la watch (le mode, les règles approuvées, les
acquittements), et l'état que la console écrit encore ?**
1. **Elles passent par la file dans FS1f, et FS1f fait partie du prérequis** avant toute VM hors du
   banc *(recommandé)*. Raison : sans lui, une console compromise forge l'original d'une quarantaine
   ou une coupure, puis la watch agit dessus avec son identité d'écriture (§3.2). Le magasin des
   notices de la watch (`vm_notices.jsonl`, DRN2) en est aussi : il ne décide de rien, mais un
   faux y fait taire ou doubler un message. Ce que ça change :
   +3 à 4 j avant la sortie du banc, et la console et le bot montent `~/.glorfindel` en lecture
   seule.
2. **FS1f après la sortie du banc**, le point dit ouvert au modèle de menace. Ce que ça change : on
   sort du banc plus tôt, mais avec un chemin connu d'une console compromise vers les écritures de
   la watch.
3. **Pas de FS1f.** Ce que ça change : la file ne protège que les gestes sur Azure, et l'état local
   reste le maillon faible.

## Les décisions de Jonathan (04/11)

| Question | Décision |
|---|---|
| Q1, qui signe | Une clé Ed25519 par service (console, bot), épinglée chez la watch ; la watch signe ses propositions sous `eregion.action-queue/1`. |
| Q2, le restore | **Un exécuteur de restore à part** (FS1g). Le bouton reste dans la console et le bot : en pleine urgence, l'opérateur n'écrit pas de commande. Le clic dépose une demande signée ; l'exécuteur, seul à tenir Restore et Restore Neutralize, la vérifie, rejoue les gardes et restaure. La watch ne restaure jamais (SEC7). C'est aussi la seule voie propre vers un restore autonome encadré, si on le veut un jour. |
| Q3, Imladris | IMDS coupé à la console, au bot et à l'exécuteur par une règle `DOCKER-USER` que pose `deploy.sh`. L'identité managée reste à la watch ; les autres ont leur principal (lecteur, ou restore pour l'exécuteur) ; un conteneur qui joint IMDS refuse de démarrer. À mesurer au banc. |
| Q4, la CLI | L'appel direct reste, sous l'identité de la watch : c'est l'issue de secours. Le modèle de menace le dit. |
| Q5, l'état local | FS1f fait partie du prérequis avant toute VM hors du banc. |

Les lots, dans l'ordre : FS1a, FS1b, FS1c, FS1d, FS1e, FS1f, FS1g (17 à 24 jours estimés).

## 7. FS1a, fait (05/11, #551)

Le format et sa vérification sont dans le code. **Personne ne lit encore la file pour agir** : la
console et le bot gardent l'appel direct, aucune file n'est relevée, aucune demande n'est déposée.

- **`eregion_core/action_queue.py`** : la demande (§2.3, `REQUEST_FIELDS`, 4 Ko au plus,
  `new_request`), la proposition (§2.4, `PROPOSAL_FIELDS`, `sign_proposal`, `digest`), les deux
  domaines (`eregion.action-request/1` pour ce que signe un service, `eregion.action-queue/1` pour
  ce que signe la watch : proposition, puis reçu et statut, séparés par `kind`, signé), la liste
  fermée des verbes (`VERBS`, `SERVICE_VERBS` : la console tous, le bot `reset` seul ; ouverte à
  l'extension par ces seules constantes) et celle des refus (`REFUSALS`, chacun avec sa raison ;
  `CRITICAL`, les refus qui feront une carte critique).
- **La vérification** (§2.8, étapes 1 à 9), `verify_request`, sans réseau ni appel au cloud :
  lire borné (`read_request`, le lecteur commun : jamais un lien, jamais bloquant), la forme exacte
  (un champ en double refusé aussi), la signature, la clé épinglée pour ce répertoire, la signature
  qui tient, le service, le temps (`not_yet_valid` au-delà de 30 s d'avance, `too_long` au-delà de
  120 s de vie, `expired` à partir de `expires_at`), le nonce (le registre écrit avant toute
  exécution ; illisible ou qu'on ne peut écrire, il refuse : `SeenFile`, sous
  `~/.eregion/watch-queue/seen.json`), le verbe et le débit (`Rate`, 30 par minute et par service).
  Une demande signée par la clé épinglée d'un autre service est `wrong_service`, pas
  `unknown_key`. Le rattachement à la carte (étape 10) : `proposal_refusal` (la carte attend, sa
  proposition est celle de cette watch, inchangée depuis — action, cible, adresse, **port**, type —,
  celle que la demande nomme, pour ce verbe, cette cible et cette adresse, jamais exécutée).
- **Une signature, une seule écriture** (relecture de FS1a) : `watch_key.signature_bytes` n'admet
  que la forme canonique du base64 (86 caractères et `==`, lus en entier, sans saut de ligne, sans
  bit inutilisé du dernier caractère). Avant, 16 écritures d'une même signature tenaient, donc 16
  condensés d'une même proposition, et le registre des propositions consommées se contournait. La
  même règle vaut pour le battement et les détections (SEC19, SEC21) : la watch n'écrit que cette
  forme (`base64.b64encode`), un test le vérifie.
- **Les clés des services** : `load_service_key` tire et charge la clé de la console
  (`~/.eregion/console/queue_ed25519`) et celle du bot (`~/.eregion/bot/queue_ed25519`) par le code
  même de la watch (`watch_key.load_or_create`, sous un autre nom de fichier) : un seul code de
  tirage, deux usages. La clé de la watch, sa place, ses messages et ce qu'elle signe ne changent
  pas (`tests/unit/test_action_queue.py`, une signature connue calculée avant FS1a). Personne ne
  tire encore une clé de service : FS1b, au premier dépôt. L'épinglage : `EREGION_QUEUE_KEYS`
  (`pinned_keys`), lu dans l'environnement de la watch seulement.
- **La proposition sur les cartes** : la watch (`glorfindel watch`, sa clé de SEC19) joint sa
  proposition signée à chaque carte qu'elle écrit et qui retient une action qu'un humain peut lancer
  (`proposable` : un type approuvable en un clic avec son action, ou `verification_failed` pour son
  reset), et la signe de nouveau quand la carte se rafraîchit. Une carte écrite par la console, le
  bot ou la CLI n'en porte pas. Une clé indisponible ou une signature qui échoue n'empêche jamais
  la carte d'être écrite.
- **Tests** : `tests/unit/test_action_queue.py` (un test par refus, un par domaine, la fraîcheur
  aux bornes, le rejeu, le registre, la clé factorisée), `tests/unit/test_action_proposal.py` (la
  proposition sur les cartes, son contrôle). Mutants M3865–M3879 et M3945–M3954
  (`scripts/mutants/FS1a.py`).

**Pour FS1b.**
- **L'âge d'une carte** : la `issued_at` signée de la proposition remplace `last_seen` (que la
  console peut écrire) pour l'âge de l'approbation (`GLORFINDEL_APPROVAL_MAX_AGE_H`).
- **Ne re-signer qu'au-delà d'un âge.** Re-signée à chaque rafraîchissement, la proposition change
  de condensé : une demande déposée juste avant qu'une détection qui dure ne rafraîchisse sa carte
  nomme l'ancienne et est refusée (`proposal_mismatch`). FS1b ne re-signe qu'une proposition plus
  vieille qu'un seuil, assez court pour que l'âge reste juste.
- **La console importe `action_queue.APPROVABLE_TYPES`** au lieu de sa copie `_APPROVABLE_TYPES`
  (aujourd'hui, un test les garde égales).
- **`deploy.sh` et le Makefile créent `~/.eregion/bot`** au nom de l'opérateur, avant les services,
  comme `~/.eregion/watch-key` : laissé à docker, il serait à root, et le bot ne tirerait pas sa clé.
- **Un registre durable** : `SeenFile.claim` écrit sans `fsync` ; après un crash de l'hôte, un nonce
  réclamé peut être perdu et sa demande rejouée dans sa fenêtre. FS1b synchronise le fichier et son
  répertoire avant de rendre la main.
- **Borner les réclamations par service** : le débit n'est compté qu'après la réclamation du nonce.
  Une clé de service compromise remplit `seen.json` de nonces valides (un déni de service du
  registre, qui refuse alors tout). FS1b borne les réclamations par service et par minute avant le
  registre, ou borne le registre par service.
- **L'adresse et la portée** : une proposition sans adresse laisse la demande en nommer une
  (`block_ip`, l'IP saisie par l'humain) ; `ip` et `scope` ne sont pas validés ici. Les gardes de
  FS1b les jugent avant tout appel : une seule adresse, hors de `never_block` (`blockable_ip`), et
  `scope` qui vaut `vm` ou `subnet`.
- **Les verbes sans carte** (`snapshot` d'une VM du périmètre, `release_isolation`, `reset`,
  `unblock_ip`, `promote_block` sur ce que la watch tient) se rattachent à l'état de la watch :
  `nothing_to_undo`, `guard` et `read_only` ont leur code ici, leur contrôle sera dans FS1b.
- **Les propositions consommées** : `proposal_refusal` prend leur ensemble (`consumed`) ; leur
  registre est à FS1b, à côté de `seen.json`.

## 8. FS1b, fait (05/11, #563)

**Derrière `EREGION_ACTION_QUEUE=1` seulement** (en FS1b ; depuis FSD1, la file est le défaut, §12),
lu par les trois services (`action_queue.enabled` : « 1 », rien d'autre) ; vide, le défaut, rien ne change — aucune file n'est lue, aucune demande
écrite, l'appel direct reste (`tests/unit/test_action_queue_watch.py` le prouve pour la watch, la
console et le bot). Chaque point du §7 « Pour FS1b » est tenu :

- **La watch relève la file** (`glorfindel/queue_watch.py`, lancé par `glorfindel watch`) dans un fil
  à elle, chaque seconde, au plus 16 demandes par service et par passage ; une demande acceptée
  s'exécute dans un fil de travail (4 au plus), sous `_vm_lock`, jamais coupée au milieu : ni la
  boucle ni le battement n'attendent. Sans sa clé, rien n'est relevé, et c'est dit.
- **L'ordre** : le nom du fichier doit être son nonce ; un reçu `received` d'abord ; puis §2.8,
  étapes 1 à 9 (`verify_request`) ; l'étape 10 (`proposal_refusal`, ou ce que la watch tient pour un
  verbe sans carte : `nothing_to_undo`) ; l'étape 11, les gardes ; l'étape 12, `read_only` ; la
  proposition consommée ; le reçu `accepted` ; l'exécution ; `done` ou `failed`.
- **Les gardes rejouées** sont sorties de la console en code partagé (`glorfindel/approval.py`,
  appelé par la console et par la watch, jamais recopié) : l'approbation en un clic
  (`approval_refusal`), dont **l'âge se lit sur l'`issued_at` signé de la proposition**, jamais sur
  `last_seen` ; une adresse seule hors de `never_block` (`blockable_ip`) et une portée `vm` ou
  `subnet` ; la VM du périmètre de la watch (découverte, ou tenue, ou d'une carte en attente) ; le
  blocage de cette IP sur cette VM ; pour le bot, son humain relu contre la copie de
  `DISCORD_ALLOWED_USERS` et `DISCORD_ALLOWED_ROLES` de la watch (un rôle n'est lisible que par le
  bot : listé, il suffit). La console importe `action_queue.APPROVABLE_TYPES`. La carte du disjoncteur des
  actions (`action_breaker`, DJA1, #1307) y est : son approbation passe par la file comme toute carte
  approuvable, et `approval.verify_approved`, appelé après l'exécution, rend son incident à l'autonomie ;
  la reprise des autres actions retenues pour cet incident est un geste de la watch seule
  ([`glorfindel.md`](../glorfindel.md), « Le disjoncteur des actions »).
- **L'exécution** : les fonctions de la watch — le connecteur, et pour la levée et le reset celles de
  la CLI, sorties de `cli.py` en `glorfindel/gestures.py` (`release_needed`, `reset_targets`,
  `reset_apply`, que la CLI appelle aussi) ; puis `approval.verify_approved` (une carte
  `verification_failed` si la vérification n'est pas `True`) et la carte réglée.
- **Le registre** (`~/.eregion/watch-queue/`, que seule la watch monte) : les nonces (`seen.json`) et
  les propositions consommées (`consumed.json`, 30 jours), **écrits durablement** (`fsync` du fichier,
  puis du répertoire, `channel_reader.write_file(…, sync=True)`) ; **le débit compté avant le
  registre** (le contrôle de `Rate` passe avant la réclamation : une clé prise ne le remplit pas) ;
  **illisible, sous quelque forme, il refuse et ne lève jamais** (`seen_store_unavailable`, une
  carte `queue_unavailable`). Une proposition, une exécution : un échec la consomme aussi.
- **Un arrêt brutal entre la réclamation et l'exécution** : le reçu `received` ou `accepted` reste ;
  au démarrage, la watch le dit `failed` (`interrupted`) et ne rejoue jamais la demande — sans ce
  reçu, la relecture aurait dit `replayed`, une carte critique pour son propre arrêt.
- **Les reçus et le statut**, signés sous `eregion.action-queue/1` (`kind` `receipt`, `status`) :
  `runs/glorfindel/queue/<service>-<id>.json` (le nom du service devant le nonce : les deux services
  ne partagent pas l'espace des noms) et `status.json` (la posture, les empreintes épinglées, depuis
  quand, les refus comptés). Un reçu ne porte jamais la signature de la demande. Ils sont gardés 2 h
  et retirés une fois leur demande partie.
- **Les cartes critiques** (`queue_tampered`, le groupe `CRITICAL`) : décidées par le code, sans action,
  au plus une par service et par heure, ancrées sur `~/runs/<service>/queue` (aucune VM).
- **La console et le bot déposent** (`action_queue.ask` : la clé du service tirée au premier usage,
  la demande écrite dans son répertoire en 0600, le reçu attendu, la demande retirée une fois
  répondue, les oubliées au bout d'une heure) : les routes d'écriture de la console
  (`eregion_console/action_requests.py`, `docs/design/console.md`), le Revert du bot (`reset`, sa
  carte `verification_failed` et sa proposition, `by.via = "discord"`). La console note le geste
  dans `runs/console/manual_actions.jsonl` à partir du reçu.
- **Le nouvel écrivain `runs/bot/`** (`runs_layout.BOT`), ses montages : la watch monte `runs/bot` en
  lecture seule ; le bot monte `runs/bot`, `runs/glorfindel/queue` en lecture seule (ce seul
  sous-répertoire) et `~/.eregion/bot` ; la watch, `~/.eregion/watch-queue` et `EREGION_QUEUE_KEYS`.
  `deploy.sh` et le Makefile créent `~/.eregion/bot`, `~/.eregion/watch-queue` et
  `runs/glorfindel/queue` au nom de l'opérateur, avant les services.
- **La proposition re-signée au-delà d'un âge seulement** : une carte revue garde la sienne tant
  qu'elle tient (cette clé, la carte inchangée) et a moins de 10 min (`escalations.RESIGN_AFTER_S`,
  `action_queue.proposal_fresh`).
- **Les clés à épingler** : `make queue-keys` (ce poste) et `make imladris-queue-keys` (Imladris),
  préparés, pas lancés (`docs/operations.md`, « La file d'actions signée »).
- **Tests** : `tests/unit/test_action_queue_watch.py` (le bout en bout sur le faux Azure, chaque refus,
  le rejeu, la carte forgée, la clé d'un autre service, le drapeau absent, un registre illisible,
  un arrêt entre la réclamation et l'exécution, les gardes rejouées, la console et le bot, les
  montages) ; mutants M3975–M4014 (`scripts/mutants/FS1b.py`).

**Pour FS1c** (relecture de FS1b) :
- **Le bot écrit encore `runs/console`** (`manual_actions.jsonl`, la CLI qu'il lance) : un bot
  compromis peut remplacer ou noyer les demandes de la console — rien ne s'exécute, mais la carte
  critique désigne la console à tort. Les gestes du bot dans `runs/bot/`, ou la file de la console
  dans un répertoire que le bot ne monte pas.
- **L'attente de `_queued` dans la console** : un sémaphore, ou un exécuteur à elle, pour qu'une
  rafale de clics n'occupe pas tous les fils du serveur pendant 600 s.
- **Un reçu présent mais non signé par la clé épinglée** se distingue d'« aucun reçu »
  (`read_receipt` rend `None` dans les deux cas) : le dire, plutôt que « la watch n'a pas pris la
  demande ».
- **Le texte de `proposal_consumed` après un échec** : dire que l'exécution précédente a échoué et
  qu'il faut une nouvelle détection, ou la CLI.
- **Le `signal_id` de la carte `verification_failed` née de la file** (`approve-<carte>` aujourd'hui,
  celui de la console) : lui donner celui de la demande.
- **Les tests sans drapeau** des routes release, revert, unblock, promote et snapshot (celle
  d'approbation l'a déjà).

**Ce qui restait** : FS1c (§9), puis FS1d (les identités lectrices), FS1e (le retrait de l'appel
direct, le modèle de menace au « tenu », §3.3), FS1f (les écritures locales), FS1g (l'exécuteur de
restore).

## 9. FS1c, fait (05/11, #571)

**Le drapeau reste faux par défaut** (en FS1c ; FSD1 le bascule, §12). Sans clés de service épinglées,
la console d'Imladris refuserait toute approbation à la release suivante : la bascule est préparée et
testée, pas faite. Elle sera une ligne (`action_queue.enabled` : `"1"` par défaut, `"0"` pour l'appel
direct, le temps d'une release), après la mesure au banc (`docs/operations.md`, « La file d'actions
signée », l'ordre des gestes de Jonathan).

- **Les routes asynchrones** (`eregion_console/api.py`, `_queued`). Une route d'écriture dépose la
  demande (`action_queue.deposit_request`) et rend aussitôt `{"via": "queue", "request": <id>,
  "pending": true}` — plus aucun fil de la console n'attend la watch. `GET /api/queue/<id>` dit où
  elle en est, d'une lecture (`action_queue.follow`) : `waiting`, `received`, `accepted` ; puis, une
  fois le reçu final, la réponse que la route donnait (`ok`, `result`, `verification`, la promotion et
  ce qu'elle laisse, le déblocage sans règle, l'instantané et son job ; `error` et `refused`), ou
  `not_taken` (« the watch did not take the request in 120 s »), `untrusted`, `unknown`. La page suit
  le reçu (`_settled`, `glorfindel.js`) et dit chaque état.
- **L'instantané nomme le job du coffre** (SNP1, #789). Le reçu signé de la watch porte dans son
  `result`, à côté de `job_id` (l'enregistrement de Glorfindel, `snapshot-<vm>-<heure>`, inchangé),
  `vault_job` : le job du coffre, `rsv:<coffre>/<groupe>/<nom>`, quand Azure l'a donné, comme la route
  directe le rend. La console le relit avant de le dire (`glorfindel/jobs.py`, `vault_job`) : une forme
  qui n'est pas celle d'un job du coffre, ou un essai à blanc (`snap-dry-run-000`), se dit `""`. Sa
  limite : une watch d'avant SNP1 n'en écrit pas, et la réponse dit alors `vault_job: ""` ; le banc
  cherche alors le job par son heure (`scripts/bench_snapshot.py`).
- **Le geste noté une fois**, par la lecture qui retire la demande (`withdraw` rend vrai une seule
  fois) : la page qui suit son reçu, ou l'état de n'importe quelle page (`/api/state` règle chaque
  demande de la console dont le reçu est venu) — le geste d'une page fermée avant son reçu est noté
  aussi. Une console redémarrée relit le reçu ; il est gardé 2 h.
- **Le bot dit le reçu** (`glorfindel/bot.py`, `_queue_revert`) : déposé (un fil, brièvement), puis
  suivi sans fil tenu (`asyncio.sleep` entre deux lectures) — « déposée », « reçue », « acceptée »,
  puis ce que dit le reçu final, dans le fil de la VM ; jamais plus longtemps que la vie de la demande
  et celle d'une exécution (`TAKE_S + RUN_S`), puis dit, la carte ouverte (SEC4c). Fait ou échoué, il
  est noté une fois dans `runs/bot/manual_actions.jsonl`, à partir du reçu, par la lecture qui retire
  sa demande (relecture de FS1c).
- **Les boutons selon le statut de la watch** (`action_queue.posture`) : avec le drapeau, `/api/state`
  porte `queue` (`on`, `ok`, `why`), lu dans le `status.json` que la watch signe — jamais dans
  l'environnement de la console. Grisés, avec la raison, quand le statut manque, n'est pas à croire
  (d'une autre clé que celle de la watch épinglée), a plus de 60 s, dit la watch en lecture seule, ou
  n'épingle pas la clé de la console, ou en épingle une autre. Le démarrage de la console le dit aussi.
- **En lecture seule, ce qui passe encore** (PST1, #1798) : la posture regarde la clé **avant** la
  lecture seule. `queue` porte aussi `state_ok` (les gestes de l'état local, §16 — verdicts,
  acquittements, Skip — passent) et `read_only` (le statut le dit). La clé de la console épinglée,
  une watch en lecture seule rend `ok: false` (aucune action ne passe, les boutons de
  `_WRITE_HANDLERS` restent grisés) et `state_ok: true`, avec « the watch is read-only
  (GLORFINDEL_READ_ONLY): actions are not taken; verdicts, acknowledgements and Skip still pass » ; le
  démarrage de la console le dit sans ✗. Une clé non épinglée, une autre, ou aucune tirée se dit
  comme hors lecture seule, avec le geste (`make queue-keys`, ou `make imladris-queue-keys`) :
  `state_ok: false`, le ✗ au démarrage, et une ligne du bandeau d'observation de la page (« verdicts,
  acknowledgements and Skip do not pass until then » ; le bandeau ne s'affiche que si la console est
  elle aussi en lecture seule, sinon la clé se lit dans le titre des boutons grisés) — avant, la lecture seule cachait la clé, et
  le premier verdict était refusé (`no_key_pinned`) sans qu'on l'ait dit. Rien ne s'élargit : la
  watch refuse toujours une action en lecture seule (§2.8, 12), `ok` garde son sens. Le bot ne lit
  pas cette posture.

**Les retouches de la relecture de FS1b** (§8, « Pour FS1c ») :
- **L'attente bornée** : ce qui reste synchrone d'un geste — le dépôt, et l'appel direct jusqu'à
  FS1e — passe par un exécuteur à la console (`_gesture`, `GESTURES_IN_FLIGHT = 4`, un sémaphore à
  sa taille). Au-delà, le geste est refusé aussitôt (503, `busy`), jamais mis en file derrière les
  autres : une rafale de clics n'occupe plus les fils qui servent les autres routes. **Une place par
  geste** (relecture de FS1c) : prise une fois à l'entrée de la route (`_one_slot`, `_slot`) et
  gardée jusqu'à la fin, réentrante pour les routes qu'elle appelle — refusé à l'entrée, rien n'est
  fait ; accepté, il va jusqu'au bout (une approbation n'isole jamais pour se dire « busy » avant sa
  vérification et sa note).
- **Un reçu d'une autre clé** (la clé de la watch épinglée, `EREGION_WATCH_KEY`) se distingue d'une
  absence de reçu (`receipt_said`) : `untrusted`, avec les deux empreintes et le geste (épingler la
  nouvelle clé de la watch), jamais « la watch n'a pas pris la demande ». De même pour le statut.
- **`proposal_consumed`** dit « déjà jugée, faite ou échouée », et quoi faire après un échec : une
  nouvelle détection (une nouvelle proposition), ou la CLI.
- **Le `signal_id`** d'une carte `verification_failed` née de la file est celui de sa demande,
  `queue-<service>-<id>` (`approval.verify_approved(…, signal_id=)`) ; celle de l'appel direct de la
  console garde `approve-<carte>`.
- **Les tests sans drapeau** de release, revert, unblock, promote et snapshot : chaque route appelle
  comme avant, ne dépose rien.
- **Le bot hors de `runs/console`** : ses gestes vont dans `runs/bot/` (`manual_actions.jsonl` ; la
  CLI qu'il lance porte `EREGION_RUNS_WRITER=bot`, `runs_layout.hand`), et il ne monte plus
  `runs/console`. La console monte `runs/bot` en lecture seule ; le fil, les levées de la vue
  d'ensemble et l'analyse de confinement lisent les deux mains (`runs_layout.HANDS`). Un bot pris ne
  peut plus remplacer ni noyer les demandes de la console : le modèle de menace passe ce point à fermé.

**La bascule préparée** :
- `make imladris-queue-keys` tire la clé de chaque service dans son conteneur s'il n'en a pas
  (`python -m eregion_core.action_queue pin <service> --draw`, le code du service), sans le
  drapeau : les clés d'abord, le drapeau ensuite. Le bot arrêté : sa clé manque, et c'est dit.
- `host_env.py` ne recopie jamais `EREGION_ACTION_QUEUE` ni `EREGION_QUEUE_KEYS` de
  l'environnement de l'opérateur (ce sont les clés de ce poste, Imladris a les siennes), et le dit ;
  `--check` (lancé par `make imladris-push`) refuse le drapeau sans la clé de la console, ou
  sans celle du bot quand il tourne (`DISCORD_BOT_TOKEN`), et un drapeau autre que « 1 ».
- La watch dit à son démarrage chaque clé qui manque ou qui est fausse (`action_queue.pin_problems`,
  les mêmes mots que `--check`) ; la console, ce que le statut de la watch dit de la sienne.

**Tests** : `tests/unit/test_action_queue_async.py` (la route qui rend aussitôt, le reçu suivi, le
geste noté une fois, une page fermée, un refus et un échec, `not_taken`, `unknown`, un reçu d'une
autre clé, la posture et ses refus, la page, les créneaux, les routes sans drapeau, la carte née de
la file, le bot qui dit le reçu, le bot hors de `runs/console`, `--draw`, `--check`, le défaut
faux ; après la relecture : une place par geste, le Revert du bot noté) ; mutants M4040–M4069 et
M4155–M4164 (`scripts/mutants/FS1c.py`). **Limite connue** : un geste de la console n'est noté que
lorsqu'une lecture le règle (`docs/operations.md`) — une tâche de fond, plus tard.

**Ce qui reste** : la mesure au banc avec Jonathan, puis le défaut (une ligne) ; FS1d (les
identités lectrices), FS1e, FS1f, FS1g. La machine à invariants ne connaît pas encore l'action
« demande de la console » (§4.3) : laissée à FS1d, avec la propriété « toute écriture par
l'identité de la watch » que les identités lectrices rendent mesurable.

## 10. SEC-B, fait (15/11, #634)

Les cinq points de l'audit du 06/11 qui empêchaient d'activer la file (V-06, V-08, V-09, V-10, V-12)
sont fermés. **Le drapeau reste faux par défaut** : sa bascule, après la mesure au banc, est hors de
ce lot (FSD1, §12).

- **Une proposition n'est signée que depuis l'état de la watch** (audit du 06/11, V-06 ;
  `glorfindel/escalations.py`, `_propose`, `_held`). À l'écriture d'une carte, depuis sa décision
  (`action_queue.decision_fields`, les arguments de `record`) ; au rafraîchissement, depuis la
  proposition qu'elle a signée sur cette carte, tant que la carte la porte encore (sa mémoire,
  `_SIGNED`, par l'identifiant de la carte, jamais par le `signal_id`). Une carte d'une autre main
  trouvée par son signal (la réaffirmation, la coupure des sessions), ou dont la proposition a été
  remplacée, n'est jamais signée. La nuance du §2.4 est fermée pour le port, dite ouverte pour le
  texte, avec sa raison.
- **La cible exécutée est celle de la proposition, comparée à l'octet** (audit du 06/11, V-08 ;
  `action_queue.proposal_refusal`, `queue_watch._signed_target`). La demande nomme la cible de la
  proposition telle quelle (la console et le bot la recopient), sinon `proposal_mismatch` ; un
  identifiant hors ASCII est refusé, `not_ascii`. Une fois la demande rattachée, la garde, le verrou,
  le connecteur et le reçu prennent la cible et l'adresse de la proposition.
- **La relève ne se fige pas** (audit du 06/11, V-09 ; `glorfindel/queue_watch.py`). Juger, refuser
  et écrire le reçu ne dépendent jamais d'une exécution libre. Une demande acceptée attend son tour
  dans une liste explicite, bornée (`BACKLOG`, 32) et prioritaire : ce qui confine (`isolate_vm`,
  `block_ip`, `promote_block`, `snapshot`) passe avant ce qui lève (`release_isolation`, `reset`,
  `unblock_ip`), puis l'ordre d'arrivée ; `IN_FLIGHT` (4) fils la vident. Pleine, la demande est
  refusée aussitôt, `busy`. Son tour venu après sa fin de vie, elle est refusée, `no_slot`, jamais
  exécutée en retard ; sa proposition n'est consommée qu'au moment de l'exécution, si bien qu'une
  demande refusée ainsi peut être redemandée. Le statut signé reste réécrit pendant que tout est
  pris, et dit ce qui tourne et ce qui attend (`executions`). **Les gardes se jugent à
  l'acceptation, pas au tour d'exécution** : l'âge de l'approbation, le périmètre et le blocage
  tenu sont lus quand la demande est acceptée, et son exécution peut venir jusqu'à sa fin de vie
  (`MAX_LIFETIME_S`) — une fenêtre bornée, qui existait déjà avant la liste d'attente. Les refus
  sont comptés sous le verrou de la watch : la relève et les fils refusent tous deux, aucun compte
  ne se perd dans le statut signé.
- **Les registres sous un verrou entre processus** (audit du 06/11, V-10 ;
  `action_queue._between_processes`). `SeenFile.claim` et `ConsumedFile.consume` prennent un
  `flock` sur `seen.json.lock` et `consumed.json.lock`, à côté de leur registre, en plus du verrou de
  fil (le cœur ne connaît pas `glorfindel`, D1). **Une seconde watch sur le même HOME, la file
  activée, est refusée** : `queue_watch.hold_the_queue` prend un `flock` sur `watch.lock`, jamais
  attendu, tenu le temps du processus ; la seconde le dit (le pid de la première) et `glorfindel
  watch` s'arrête en erreur, avant son premier battement. Sans le drapeau, rien ne change : la watch
  prévient, comme avant.
- **Une ligne du magasin qui n'est pas une carte ne fait rien échouer** (audit du 06/11, V-12 ;
  `escalations._card_of`, `_read_lines`). Toutes les lectures du magasin la passent (JSON illisible,
  JSON qui n'est pas un objet, octet hors UTF-8 hors d'une chaîne, ou objet dont une chaîne porte un
  octet hors UTF-8, brut ou échappé en `\udcff` : `_encodable`, sans quoi `/api/state` ne pourrait
  pas l'écrire), toutes les réécritures la gardent telle quelle, à
  l'octet. Elle est dite une fois par processus, en avertissement du journal, par sa longueur et une
  empreinte, jamais par son texte, qu'a choisi qui l'a écrite ; redite après un redémarrage.
  `_settle` ne fait plus dire `failed` au reçu d'une action faite : la carte qu'il ne peut régler
  (un disque plein) est dite, et reste ouverte.
- **Tests** : `tests/unit/test_action_proposal.py` (la re-signature, la mémoire par carte, la nuance),
  `test_action_queue_watch.py` (la cible signée, l'ASCII, la liste d'attente, la priorité, la fin
  de vie, le statut, la seconde watch, le magasin), `test_locks.py` (trois processus sur un registre,
  une seconde watch entre processus) ; mutants M5426–M5445 (`scripts/mutants/SEC-B.py`).

**Ce qui reste ouvert** : FS1d, FS1e, FS1f, FS1g ; la bascule du drapeau et sa mesure au banc. Le
texte d'une carte forgée où se fondait une décision de la watch (§2.4) : fermé depuis par FS1i (#1770,
§16).

## 11. FS1g, l'exécuteur de restore, fait en partie (24/11, #1127)

**Éteint par défaut.** Son drapeau, `EREGION_RESTORE_QUEUE`, est faux par défaut, le service ne
démarre que sous son profil ; depuis TOT1 (#685, §17), il ne restaure que sur le nom de la VM et le
code à usage unique de l'opérateur, qu'il vérifie seul (`docs/design/banc-autonome.md`, §4.2). La CLI garde son appel direct
(Q4) ; la watch ne restaure jamais (SEC7).

- **La file du restore** (`eregion_core/restore_queue.py`) : un fichier par demande, dans le
  répertoire de son service (`runs/console/restore/`, `runs/bot/restore/`), signé par la clé du
  service (la même que pour la file d'actions, Q1) sous un domaine à lui,
  `eregion.restore-request/1` : une signature de restore ne se lit jamais comme une demande de la
  watch, ni l'inverse. Les champs exacts : la carte de restore (son id), la VM, le moment
  (`before`), l'humain (`by`), la vie de la demande. La vérification est celle du §2.8 sous ce
  domaine : lire borné, la forme, une signature, la clé épinglée pour ce répertoire
  (`EREGION_QUEUE_KEYS`, la copie de l'exécuteur), la signature, le service, le temps (30 s
  d'avance, 120 s de vie, jamais après `expires_at`), le débit (6 par minute et par service), le
  nonce (son registre à lui, `~/.eregion/restore-executor/seen.json`, écrit avant tout), l'ASCII.
- **L'exécuteur** (`glorfindel/restore_executor.py`, le service `restore` du compose) : la carte
  (`approval.restore_refusal`, la garde de la console rejouée : en attente, un restore, cette VM,
  jamais une carte ancrée ; la VM de la demande est celle de la carte, à l'octet, sinon
  `card_mismatch`), le moment (`restore_plan.parse_moment` : un fuseau, jamais dans le futur), le
  coffre configuré, un restore à la fois (la réclamation de la CLI, `jobs.restore_claim` — un
  restore que la CLI lance sur le même hôte refuse la demande, `restore_busy`, et l'inverse),
  l'humain du bot relu contre sa copie de `DISCORD_ALLOWED_*`, puis le second facteur (TOT1, §17 : le nom et
  le code ; le secret absent : `second_factor`). Accepté, il lance `jobs.start_restore` — la seule écriture qu'il appelle — sous
  la réclamation de la VM : le job se suit comme un autre, la levée reste celle d'Imladris (REC1).
  Une demande dont la vie finit avant son tour est refusée (`no_slot`), jamais restaurée en retard ;
  un arrêt entre la réclamation et la fin laisse le reçu, que le démarrage suivant dit `failed`
  (`interrupted`), sans rien rejouer.
- **Il refuse de démarrer** sans `EREGION_RESTORE_QUEUE=1`, sans sa paire entière
  (`EREGION_RESTORE_AZURE_CLIENT_ID`, un tenant et son certificat,
  `EREGION_RESTORE_AZURE_CLIENT_CERTIFICATE_PATH` — jamais un secret client : CERT3, #1557, décision de
  Jonathan du 03/12 ; un secret posé seul est refusé, nommé, sa valeur jamais dite — sous le compose, qui
  ne le transmet plus, le refus nomme le certificat manquant ; son démarrage prouve le fichier lu, pas
  qu'Entra l'accepte ; la montée : `docs/operations.md`, « L'exécuteur de restore »), et quand le
  point de jeton de la VM (IMDS, `169.254.169.254`) répond à son conteneur ; un seul par HOME.
- **Ce que dit la carte** : les reçus et le statut de l'exécuteur (`runs/restore/`, un écrivain à
  lui, signés de sa clé sous `eregion.restore-queue/1`). La console dépose, répond « restore
  requested » comme avant, et note à chaque lecture de l'état le sort de la demande sur la carte
  (`restore_failures` : refusée et pourquoi, en échec, non prise ; partie, la carte le dit par son
  job). Le bot dit chaque état dans le fil de la VM, puis le reçu ; la carte reste ouverte tant que
  le restore n'est pas parti (SEC4c).
- **Tests** : `tests/unit/test_restore_executor.py` ; mutants M7226–M7245 (`scripts/mutants/FS1g.py`).

**Ce qui reste, et pourquoi.**
- **La coupure d'IMDS** : IR1cj a posé la règle `DOCKER-USER` (par les unités du CD, sur le seul
  réseau `notoken`) ; depuis TOT1 (§17), l'exécuteur y est, et `deploy.sh --restore-start` le démarre
  sur Imladris, la preuve de la règle vue d'abord. La console et le bot restent hors de `notoken` (§13).
- **Le principal de restore** est déclaré (ci-dessous), pas appliqué : le plan et l'apply sont à
  Jonathan, puis la clé tirée sur l'hôte.
- **Le restore de l'exécuteur n'est pas dans le journal des gestes** (`manual_actions.jsonl`) : il
  n'écrit que ses reçus (`runs/restore/`), que le fil ne lit pas encore. La carte le dit ; le fil, plus tard.
- **Un restore lancé ailleurs** : Ce qui reste : le job d'un restore lancé ailleurs n'apparaît dans le coffre qu'après sa neutralisation et sa désallocation — quelques minutes où aucun des deux ne voit l'autre. Le risque est réduit, pas fermé.
- **AL1, tranché par Jonathan le 06/12 et fait avec TOT1** (§17) : `GLORFINDEL_OWN_CALLERS` ne nomme
  toujours pas l'exécuteur ; ses écritures ne sont écartées que sur trois conditions (son identité, une
  opération de restore déclarée, la VM d'un restore approuvé et inscrit, dans sa fenêtre), toute autre
  est une carte critique.
- **TOT1, fait** (§17) : le code à usage unique et le nom de la VM tapé ; `second_factor_refusal` les
  vérifie, la demande les porte (`typed_vm`, `code`).
- **La console grise ses boutons selon la watch**, pas selon l'exécuteur : un exécuteur arrêté se
  dit à la carte, au bout de la vie de la demande (« not taken »).
- **Une carte forgée** dans `escalations.jsonl` par une console compromise : depuis FS1i (#1770, §16),
  la console et le bot montent `~/.glorfindel` en lecture seule et n'y forgent plus de carte ; reste un
  processus qui l'écrit encore (l'exécuteur lui-même, la CLI de l'opérateur sur l'hôte).

**Les réponses de Jonathan (24/11), appliquées.**
- **Le principal, dans le Terraform d'Imladris, désactivé par défaut**
  (`infra/glorfindel-host/restore_executor.tf`, `restore_executor_enabled = false`) : une
  application mono-tenant, son principal, un certificat dont la clé est tirée sur l'hôte (jamais un
  secret dans l'état) ; « Eregion Glorfindel Restore » sur le seul groupe du banc, et sur celui du
  coffre s'il est distinct (`restore_vault_resource_group`), et `Reader` sur les mêmes groupes (relecture,
  24/11) ; son object id ajouté aux principaux qui
  restaurent (`local.restore_principals_all`) : Restore Neutralize par VM de `restore_vms`, Restore
  Staging sur le seul compte de transit. `tests/restore_executor.tftest.hcl` : éteint, rien n'est
  créé ; allumé, ces portées exactement.
- **La demande pendant une panne** : la règle stricte reste (expirée ou sans créneau, refusée ;
  interrompue, dite échouée, jamais rejouée).
- **Un restore lancé ailleurs** (un `make bench-restore` du poste, que la réclamation de cet hôte ne
  voit pas) : avant de toucher la VM, `restore_from_backup` lit les jobs de restore en cours de cette
  VM dans le coffre (`refuse_if_restore_running`, `providers/azure/recovery.py`) et refuse s'il y en
  a un, ou si les jobs ne se lisent pas — sur le chemin de l'exécuteur (`vault_job_running`) comme sur
  celui de la CLI. Une lecture du coffre de plus par restore. Illisibles (relecture, 24/11), Glorfindel
  reste fermé, sans option de forçage : le refus — le message de la CLI, la carte — dit tout ce qu'il faut
  pour restaurer à la main (`restore_jobs.by_hand`) : d'abord l'équivalent du restore de Glorfindel — le portail, « Restaurer la machine virtuelle » puis « Remplacer l'existant », avec le point, le compte de transit et les gardes à vérifier soi-même (aucun restore en cours, la neutralisation — en PowerShell sur une VM Windows, comme le code —, la VM désallouée) ; puis, à part, `az backup restore restore-disks`, qui restaure des disques et un modèle dans le groupe cible et laisse la VM inchangée (l'échange des disques reste à faire). **Ni ce chemin ni la commande ne sont mesurés au banc**, et le refus le dit ; `--restore-mode OriginalLocation` n'est pas donné tant qu'il ne l'est pas. L'exécuteur prend son identité explicitement (son certificat seul, CERT3 : plus de repli sur un secret client, et un secret posé à côté n'est pas lu), jamais la
  chaîne de `DefaultAzureCredential` ; il relit la carte au tour de sa demande ; une erreur pendant le
  jugement se dit `failed`, jamais un reçu laissé `received`. Mutants M7280–M7281, M7320–M7324.
  Le certificat se construit par le nom qu'a le SDK, `CertificateCredential` (CERT1, #1513 : le code
  importait un `ClientCertificateCredential` qu'azure-identity n'a jamais eu, et son test le créait) ;
  un test le construit avec le vrai SDK, hors réseau. Mutants M9209–M9212. Son autorité est épinglée à
  celle du cloud public, jamais celle d'`AZURE_AUTHORITY_HOST`. Avec
  `AZURE_REGIONAL_AUTHORITY_NAME` ou `MSAL_FORCE_REGION` présente, même vide, il ne démarre pas et nomme
  la variable, jamais sa valeur ; présente après un démarrage accepté, elle est refusée au second
  contrôle, juste avant le constructeur de son credential : il sort avec les mêmes mots et le même code,
  sans traceback. Sur le credential construit, la région est coupée avant le premier jeton
  (`azure_region=False`) : une variable posée après ce second contrôle n'est plus nommée, mais ne l'envoie
  pas à un service régional. Ce que cela garantit : la découverte demandée à `login.microsoftonline.com`
  et la région coupée ; le POST du jeton suit le `token_endpoint` de ces métadonnées, crues sur TLS (un TLS
  compromis vers l'autorité est hors du modèle de menace, aucune garde dans le transport) (CERT2, #1531 ;
  `reponse-identite.md`, §9.16). Mutants M9381–M9384, M9390–M9395, M9411.
- **Un drapeau à lui** : `EREGION_RESTORE_QUEUE`, éteint par défaut. L'exécuteur, la console et le bot
  le suivent pour le restore, jamais `EREGION_ACTION_QUEUE` : la file d'actions peut basculer (FS1c)
  sans toucher au bouton Restore d'aujourd'hui. Mutants M7272–M7279.

## 12. FSD1, la file par défaut, fait (05/12, #1597)

**`EREGION_ACTION_QUEUE` vide ou absent vaut « 1 »** : la console et le bot déposent une demande
signée, la watch seule écrit. **« 0 », et rien d'autre, garde l'appel direct**, le temps d'une
release (FS1e le retire, dans la même 0.8.0 : depuis, « 0 » éteint la file et refuse chaque geste de la
console et du bot, §14). Une autre valeur est lue comme allumée : une faute de frappe n'éteint
jamais la file sans qu'on le voie.

- **Une seule lecture** (`eregion_core/action_queue.py`) : `FLAG_DEFAULT`, `flag_value`, `enabled`
  pour la watch, la console et le bot ; `env_problems` pour `host_env.py --check` et le préflight ;
  `dotenv_value` pour lire une ligne d'un `.env` comme compose la lit. `docker-compose.yml` passe la
  valeur, vide quand elle n'est pas posée. La configuration par la file (CFG5) suit :
  `EREGION_CONFIG_QUEUE=1` suffit, sauf « 0 ». Le Makefile décidait alors des montages de CFG5 sur la
  valeur que compose lirait (relecture croisée) ; **depuis FS1f (§15), il n'en décide plus** : les
  défauts de compose tiennent la watch en écriture et la console en lecture, quel que soit le drapeau,
  et la sous-commande `dotenv` de `eregion_core.action_queue` est retirée (`dotenv_value` reste, la
  lecture de `host_env.py --check` et du préflight).
- **Jamais une bascule muette sur un hôte sans clés.** `host_env.py --check` (`make imladris-push`)
  refuse la file allumée — vide compris — sans la clé de la console, ou sans celle du bot quand
  `DISCORD_BOT_TOKEN` est posé, et une valeur autre que vide, « 0 » ou « 1 » ; il dit le geste.
  `python -m eregion_core.action_queue preflight` lit la release dans l'environnement où elle
  tournerait, dit ce qui manque et sort en 3 (jamais 2 : une release d'avant FSD1 répond 2, son
  usage). Il lit chaque valeur que `docker run --env-file` lui passe comme compose lit sa ligne
  d'un `.env` : une paire de guillemets retirée, un commentaire coupé à ` #` après une valeur sans
  guillemets — jamais entre guillemets, jamais après une tabulation, où compose le garde. Les blancs
  de Python sont plus larges que ceux de compose (U+202F, l'espace fine insécable qu'un Mac tape,
  U+3000, `\x1c` à `\x1f`) : une valeur qui contient, avant son commentaire, un caractère ni ASCII
  imprimable ni tabulation est lue telle quelle, refusée (`odd_character`). Il ne lit donc jamais
  « 0 » là où compose lit autre chose. `--check` lit les trois variables de la file (le drapeau, les
  clés, `DISCORD_BOT_TOKEN`) par la même fonction (`dotenv_value`), chacune sur sa ligne brute,
  coupée à `\n` seul comme compose coupe les siennes : `0<TAB># x`, une épingle suivie d'une
  tabulation et d'une note, un U+2028 dans une ligne sont refusés par les deux, jamais acceptés par
  l'un et refusés par l'autre (relecture croisée) ; `make glorfindel-start` appelle
  `preflight --exported`, qui lit les valeurs du shell telles quelles, comme compose les prend
  (« 0 » suivi d'un blanc est allumé).
- **Le CD d'Imladris refuse la release dont la file refuserait tout** (relecture croisée ;
  `infra/glorfindel-host/cd/eregion_cd.py`, `queue_preflight`, sous CODEOWNERS). Après le rendu de
  compose, il lance dans l'image candidate, sans réseau, `preflight` avec le `.env` d'Imladris
  (`docker run --env-file`). Code 3 : la release est refusée, celle qui tourne reste ; la raison dit
  la clé qui manque (« no key pinned for the console ») et le geste (`make imladris-queue-keys`, sa
  ligne dans `host.env`, `make imladris-push` — ou `EREGION_ACTION_QUEUE=0` le temps d'une
  release, qui depuis FS1e éteint aussi chaque geste de la console et du bot, §14), mémorisée et dite comme les autres refus ; les mots du préflight vont au journal seul.
  Un autre code non nul est un préflight raté, comme les autres. Une release d'avant FSD1 n'a pas de
  `preflight` à importer : rien à dire, un retour arrière reste possible. L'agent du CD s'installe à
  part : `make imladris-cd-install` depuis `main`, avant la release, pour qu'il porte ce refus.
  L'ordre des gestes reste la garde première (`docs/operations.md`, « La bascule du défaut sur
  Imladris ») : les clés, leur ligne, le push, puis la release. Une release arrivée avant les clés
  sur un CD pas encore réinstallé ne bascule pas en silence : la console grise ses boutons
  d'écriture et dit pourquoi, la watch dit chaque clé qui manque et le geste.
- **Ce qui ne suit pas la file ne se grise pas pour elle** (relecture croisée) : le bouton Restore
  suit son propre chemin (FS1g, `EREGION_RESTORE_QUEUE`) ; une clé non épinglée de la file d'actions
  ne le grise plus, des droits en lecture seule si. À l'inverse, CFG5 allumée, le menu du mode par
  défaut passe par la file : il se grise tant que la watch ne prend pas les gestes de la console,
  la raison du serveur dans son titre (`/api/state`, `queue.config`) ; CFG5 éteinte, il reste comme
  avant.
- **Un premier Imladris** : `make imladris-env` écrit `EREGION_ACTION_QUEUE=0` dans un `host.env`
  neuf (ses conteneurs n'existent pas encore, aucune clé à épingler) et le dit, avec le geste qui
  rallume la file.
- **Sur un poste, sans clés** : la file reste le défaut. `make glorfindel-start` dit le geste ; la
  watch dit à son démarrage chaque clé qui manque, puis « make queue-keys here… — or
  EREGION_ACTION_QUEUE=0 turns the queue off » (FS1e : aucun geste de la console ni du bot alors) ; la console grise ses boutons et dit pourquoi.
  Le choix : un poste est l'endroit où la file se rode, le geste prend une minute, et un « 0 » écrit
  d'office ferait passer la bascule à côté de ceux qui en ont le plus besoin.
- **Les tests de FS1c « sans drapeau »** posent « 0 » explicitement (`tests/unit/conftest.py` le pose
  pour toute la suite ; un test allume la file par monkeypatch). Tests :
  `tests/unit/test_action_queue.py`, `test_action_queue_async.py`, `test_action_queue_watch.py`,
  `test_glorfindel_host.py`, `test_profiles.py`, `test_config_queue.py`, `test_host_cd.py`,
  `test_image_check.py`. Mutants M9842–M9845, M9862–M9864 (la relecture r1), M9884–M9885, puis
  M344, M429, M494, M495 et M497 (la relecture croisée) ; M4005, M4050, M4068, M8546 et M8583
  réancrés.

## 13. FS1d, les identités lectrices, fait en partie (05/12, #1598)

**Ce qui est fait, dans le code.**
- **Ce qu'une identité tient, nommé** : `check_permissions` rend `held`, les écritures de la réponse
  qu'elle tient et celles qui vont au-delà (`deallocate`, le restore du coffre, Run Command sur le
  groupe) (`glorfindel/providers/azure/readers.py`).
- **Une console ou un bot qui écrit encore, dit** (`glorfindel/readiness.py`) : sous la paire
  `console` ou `bot` (`GLORFINDEL_AZURE_PAIR`, posée par le compose), la file allumée, **sous un
  principal à lui** (une paire complète dans son conteneur, `own_principal`), la préparation ajoute
  `service_still_writes` — information, jamais une retenue : la watch écrit, pas elle —, avec les
  rôles à retirer (Response, et Session Drain pour la console seule : le bot ne l'a jamais tenu, `removed_roles`) et la commande qui les liste ;
  `identity_beyond_response`, qui dit à la watch de ne garder que Response, ne s'y ajoute pas. Avec
  `EREGION_ACTION_QUEUE=0`, l'appel direct avait encore besoin de ses rôles : rien n'était dit —
  depuis FS1e, plus d'appel direct, la préparation le dit la file éteinte aussi (§14).
- **Les droits du restore, à part** (r1, C3) : `deallocate`, le restore du coffre et Run Command
  (`RESTORE_ACTIONS`) ne font pas « still writes » : ils restent tant que TOT1 est éteint (Q-D), dits en
  information (`service_keeps_restore`, et une phrase de l'audit). Le conseil ne nomme jamais Restore,
  Restore Neutralize ni Restore Staging parmi les rôles à retirer (`KEPT_ROLES`).
- **L'identité partagée d'Imladris, réglée** (r1, (a), C2) : sans paire à lui, le service descend la
  chaîne de `DefaultAzureCredential` jusqu'à l'identité managée de la VM, celle de la watch. Il n'est
  pas lecteur : la préparation dit `service_identity_shared` (information), l'audit juge ses droits
  comme ceux de la watch et ajoute une ligne « Identity of the console … remove nothing from it »
  — jamais un conseil de retrait. Reste un cas que le conteneur ne voit pas : sur un poste, la même
  paire donnée à la watch et à la console (contraire à SEC11) ; le conseil dit « If the watch runs
  under this same principal, remove nothing ».
- **L'audit** (`glorfindel/audit.py`) : la même console reçoit un avertissement « … still writes »,
  ses écritures nommées (`held_writes`) et le retrait — jamais « Grant ». Lectrice, elle n'est plus
  jugée sur les droits de la réponse (`skip`, « Not checked from the console ») : c'est la watch qui les
  lit, les siens, à son démarrage et à sa préparation.
- **Le 403 de l'appel direct, dit, puis parti avec lui** : FS1d faisait dire à la console (`_IAM_GAP_MSG`,
  dans `azure_errors.py`) et au bot (`READER_403`, ajouté sous la sortie de la CLI) que leur identité ne
  fait que lire, qu'il ne faut jamais lui accorder un rôle d'écriture, et comment la watch prend l'action
  (la file rallumée) — seulement la file éteinte ; allumée, la console disait qu'elle ne fait que lire
  (`_IAM_GAP_QUEUED_MSG`), le bot n'ajoutait rien. FS1e retire l'appel direct, et avec lui
  `azure_errors.py` et ces phrases (§14). Reste celle du restore, `RESTORE_403` (`glorfindel/bot.py`),
  que la console n'a pas : tant que TOT1 est éteint, un restore lancé du bot part sous sa paire et les rôles du
  restore qu'elle garde (r1, C6).
- **`GLORFINDEL_OWN_CALLERS`** : le compose n'y ajoute plus les ids de la console et du bot. Une
  écriture sous leur identité est celle d'un autre, une carte du plan de contrôle (M1577 retiré,
  M9989 le remplace).
- **Toujours celles de la défense, réglé** (r1, (b), C1) : sorties d'AL1, la console et le bot
  restent protégés. Le compose met leurs ids dans `GLORFINDEL_SERVICE_PRINCIPALS` (la watch seule) ;
  `eregion_core/never_target.py` la lit (jamais une cible de la réponse d'identité), les marques des
  journaux aussi (`activity.service_identities` : `GlorfindelIdentity` dans les lignes d'Entra ID et
  sur les cartes de l'Activity Log). La mise à l'écart d'AL1, la porte et le dossier ne la lisent
  pas : une écriture sous ces identités reste vue.
- **Tests** : `tests/unit/test_reader_identities.py`, `tests/unit/test_azure_roles.py` ; mutants
  M9989–M9998 et M9008–M9013 (`scripts/mutants/FS1d.py`).

**Ce qui reste, et pourquoi.** Les quatre questions (Q-A à Q-D, les Q7 à Q10 de la série du 07/12) sont
tranchées par Jonathan le 07/12, chacune sur la recommandation. Les réponses à Q-A, Q-B et Q-C ne sont
pas encore codées (FS1d, #1598) ; celle à Q-D dit ce qui tient déjà (les rôles de restore restent jusqu'à
TOT1). Le retrait des rôles reste son geste, après ce code.
- **La préparation et l'activation de la console** (Q-A, bloque le retrait des rôles) : `/api/readiness`
  et `/api/activate` lisent les droits de **l'identité de la console**. Lectrice, elle y lirait
  `cannot_isolate` partout, et refuserait d'activer une VM. Tranché 1 par Jonathan le 07/12 : la watch
  évalue avec sa propre identité et écrit le résultat, que la console montre (comme son statut signé) ;
  un lot Console et Glorfindel, à faire. Écartées : une réserve « non vérifiable » sous une paire
  lectrice, et la lecture par la console des attributions du principal de la watch.
- **Le lecteur d'Imladris** (Q-B, bloque le Terraform) : le Q3 dit « secret ou certificat dans
  `host.env` » ; `host_env.py` dit « jamais un secret Azure ». Tranché 1 par Jonathan le 07/12 : un
  certificat, comme l'exécuteur de restore (CERT3) — l'application et sa partie publique dans le
  Terraform d'Imladris, la clé tirée sur l'hôte, montée dans les seuls conteneurs de la console et du
  bot ; à faire. Écartés : un secret client dans `host.env`, et les paires de poste de la console et du
  bot.
- **Le réseau** (Q-C) : mettre la console, le bot et l'exécuteur sur `notoken` sans leur lecteur les
  rend aveugles ; le nom et le sous-réseau fixes de `notoken` cassent deux instances (`make
  team-start`) ; une garde au démarrage par `token_point` refuserait sur un poste. Tranché 1 par Jonathan le 07/12 :
  un réseau choisi par une variable (`EREGION_READER_NETWORK`, `notoken` sur Imladris par `host.env`),
  et la garde seulement quand elle est posée ; la variable n'existe pas encore dans le code. Écartés :
  un override de compose propre à Imladris, et des noms et des sous-réseaux par instance.
- **Le restore de la console et du bot** (Q-D) : retirer Restore, Restore Neutralize et Restore Staging
  arrête leur restore tant que l'exécuteur est éteint (TOT1). Tranché A par Jonathan le 07/12 : les retirer
  une fois TOT1 allumé ; d'ici là, ils restent (le conseil de retrait ne les nomme pas, l'audit les dit à
  part). `glorfindel/cli.py` (`_RESTORE_PAIRS`, et `_PAIR_MARKS` juste à côté, qui nomme la paire d'un
  conteneur de la console ou du bot comme celle qui restaure) dit encore que ces paires restaurent : à
  revoir avec TOT1.
- **Les gestes de Jonathan** : l'ordre de §4.2 ; la commande exacte dans `docs/operations.md`,
  « Le retrait des rôles d'écriture de la console et du bot ».

## 14. FS1e, le retrait de l'appel direct, fait (06/12, #1599)

**La console et le bot n'écrivent plus sur Azure.** Un geste d'écriture est une demande de la file,
signée par la clé du service, que la watch juge puis exécute ; il n'y a plus d'autre chemin. Décision
de Jonathan (04/12) : FSD1 et FS1e sortent ensemble, dans la 0.8.0 — « 0 » ne garde plus d'appel direct.

- **« 0 » éteint la file, et rien ne reste derrière** (`eregion_core/action_queue.py`, `QUEUE_OFF`,
  `QUEUE_OFF_WHY`). Chaque route d'écriture de la console (`release`, `hold_lift`, `clear_lift_hold`,
  `revert`, `approve`, `block-promote`, `unblock`, `snapshot` ; `eregion_console/api.py`, `_queue_off`)
  répond un refus qui dit la voie qui reste : la CLI de la watch sur son hôte
  (`docker compose exec watch glorfindel …`), ou la file rallumée (vide ou « 1 », son défaut). Cette
  consigne vient après les contrôles propres du geste : une route dont un contrôle échoue d'abord (la VM
  introuvable, le coffre absent d'un instantané…) refuse avec cette raison-là, vraie, sans rien déposer
  non plus ; le refus reste entier, seule sa raison change. La page
  grise ses boutons d'écriture la file éteinte comme une watch qui ne prend pas les gestes
  (`/api/state`, `queue` : `on` faux, `ok` faux, la raison ; `glorfindel.js`, `_writesBlocked`). Le bot ne
  dessine aucun Revert la file éteinte (`_make_action_button`), un bouton dessiné avant refuse au clic
  (`_deposit_reset`), et il le dit une fois à son démarrage (`_say_queue_key`). Aucune demande n'est
  déposée qu'aucune watch ne lirait.
- **Ce qui part** : l'appel du connecteur dans les routes de la console (le lever, le blocage, son
  retrait, l'instantané, l'approbation et sa vérification, `EXECUTED_ON_APPROVAL` que la console
  n'écrit plus, lu encore sur les cartes closes avant — la file écrit « executed by the action queue »), la CLI que le bot lançait pour un Revert
  (`_ExecuteButton._run`, `_queued`), `eregion_console/azure_errors.py` (`_IAM_GAP_MSG`,
  `_IAM_GAP_QUEUED_MSG`) et `READER_403` du bot : le 403 d'un appel direct n'a plus de lieu. Un geste de
  la file continue d'être noté dans `runs/console` quand son reçu arrive (`_note_queued`) : le fil et les
  indicateurs le voient comme ils voyaient l'appel direct.
- **L'exception, le restore** (Q2, TOT1). Il reste hors de la file jusqu'à FS1g
  (`EREGION_RESTORE_QUEUE`) : `_bg_restore` dans la console et `_run_cli` dans le bot lancent encore
  `glorfindel restore`, sous la paire du restore (§13, Q-D) ; un 403 y garde sa phrase (`RESTORE_403`).
- **La frontière, un test statique** (`tests/unit/test_action_boundary.py`, sur le modèle de
  `test_provider_boundary.py`) : il lit par `ast` chaque fichier de `eregion_console/` et
  `glorfindel/bot*.py`, sans rien exécuter. Il échoue sur un appel d'une écriture du connecteur (les
  méthodes d'`AzureConnector` qui changent Azure, chacune vérifiée sur la classe : un renommage ne laisse
  pas la frontière ouverte), d'un geste que la watch exécute sur une demande (`contain`, `reset_apply`,
  `release_needed`, `start_snapshot`, `verify_approved`), ou d'un lancement de processus
  (`subprocess`, `os`, `asyncio`) hors des deux fonctions du restore — et chaque appel de `_run_cli` doit
  porter l'argv du restore. La liste des exceptions ne fait que baisser : une exception qui ne lance
  plus rien échoue, à retirer. Chaque écart nomme son fichier, sa ligne et ce qu'il appelle. Sur la base
  d'avant FS1e, il en nomme dix dans la console et `_run_cli` du bot. **Sa limite** : il juge sur le nom
  de l'attribut appelé et sur une liste fermée de gestes. Un connecteur réel passé à une autre fonction
  de `glorfindel` qui écrirait lui échapperait ; aujourd'hui, la console ne passe
  `AzureConnector(dry_run=False)` qu'à des lectures. Une liste fermée des fonctions qui reçoivent un
  connecteur réel le fermerait (un lot suivant).
- **La préparation** (`glorfindel/readiness.py`, FS1d) : une console ou un bot sous un principal à lui qui
  écrit encore est dit **la file éteinte aussi** (`service_still_writes`) — aucun appel direct n'a plus
  besoin de ses rôles.
- **SID1 resserré** (`glorfindel/providers/azure/own_run_command.py`, `docs/glorfindel.md`, « Notre propre
  identité surveillée ») : FS1e retire le code d'écriture de la console et du bot
  (`tests/unit/test_action_boundary.py`), pas leur accès à l'identité. Sur Imladris, l'identité managée
  reste partagée par les trois conteneurs tant qu'elle n'est pas séparée : un conteneur pris peut encore
  y lire le jeton (`docs/operations.md`, « Imladris » ; le modèle de menace, l'identité unique d'Imladris,
  ouverte), et couper son point de jeton à la console et au bot est une condition de la séparation, pas
  un fait d'aujourd'hui. Une commande sous cette identité vient donc de la watch, ou d'un conteneur
  d'Imladris compromis (la console, le bot) : la carte critique le dit. Sur un poste où la console et le
  bot ont leur propre principal (FS1d), un Run Command sous leur identité est celui d'un autre appelant
  (`run-command-by-external-caller`, AL3), jamais écarté comme une coupure de Glorfindel ; sur un poste
  qui leur donne la paire de la watch (contraire à SEC11), la préparation le dit
  (`service_identity_shared`).
- **Le modèle de menace** (§3.3, fait) : §1, une ligne « E » de la console compromise, tenue, et le
  choix assumé lu « tous les verbes de la file » ; §2, la ligne de la file au « tenu » ; §3, la ligne
  « E » d'un bouton ; §5, la ligne « E » de l'identité de réponse (« seule la watch tient l'écriture »,
  SID1 resserré), l'encadré de la posture (« dépose une demande que la watch juge »), le paragraphe de la
  file au « tenu », et « l'action approuvée confiée à la watch seule » passée de « Ouvert » à « Tenu ».
  **Reste ouvert** : le jeton de l'identité managée d'Imladris, lisible d'un conteneur de la console ou
  du bot tant qu'Imladris n'est pas séparé (FS1d, Q-B, Q-C) ; une identité par conteneur ; le restore
  hors file (FS1g) ; l'état local, fermé depuis par FS1i (#1770, §16), sauf l'exécuteur de restore et
  la CLI de l'opérateur.
- **L'ordre des gestes sur Imladris pour la 0.8.0** (`docs/operations.md`, « La bascule du défaut sur
  Imladris ») : (1) `make imladris-queue-keys` ; (2) sa ligne `EREGION_QUEUE_KEYS` dans `host.env`, et la
  ligne `EREGION_ACTION_QUEUE=0` retirée (un premier Imladris l'écrit, FSD1) ; (3) `make imladris-push` ;
  (4) `make imladris-cd-install` depuis `main`, pour que le CD porte le préflight de la file ; (5) la
  release ; (6) ensuite seulement, le retrait des rôles d'écriture de la console et du bot (§4.2,
  FS1d). Un Imladris resté sur « 0 » ne perd rien de la watch : il perd les gestes de la console et du
  bot, et les dit refusés, la CLI de la watch sur son hôte restant la seule voie.
- **Ce qui n'a pas changé** : la phrase du refus du CD (`infra/glorfindel-host/cd/eregion_cd.py`,
  `queue_preflight`, sous CODEOWNERS) dit encore « `EREGION_ACTION_QUEUE=0` in host.env, for one
  release » ; la première ligne d'`glorfindel/approval.py` (POL1, hors du lot) dit encore « direct call ».
  Levés par FS1h (#1768), dans la même 0.8.0 : le refus dit d'abord le geste juste, puis ce que coûte
  le « 0 » (tant que sa ligne reste) ; la docstring d'`approval.py` dit la demande déposée.
- **Tests** : `tests/unit/test_action_boundary.py` (neuf), `test_action_queue_async.py`,
  `test_action_queue_watch.py`, `test_api.py`, `test_console_blocks.py`, `test_reader_identities.py`,
  `test_bot.py`, `test_bot_masking.py`, `test_bot_fallback.py`, `test_lift_view.py`, `test_lift_door.py`,
  `test_action_breaker.py`, `test_rule_ceiling.py`, `test_console_rule_titles.py`, `test_bench_snapshot.py`,
  `test_own_run_command.py`, `test_watch_loop.py` — un test d'un geste allume la file, et sa route est
  suivie jusqu'à la demande déposée. Mutants M498–M509, M866 (une ligne de la file dite au terminal de la
  watch avec ses caractères de contrôle) et M867 (la carte de SID1 qui écarte la console et le bot)
  (`scripts/mutants/FS1e.py`) ; les mutants d'avant qui réinjectaient un bug de l'appel direct
  sont retirés ou réancrés sur la file (FS1b, FS1c, FS1d, FSD1, SNP1, `scripts/mutation_check.py`).

## 15. FS1f, le mode par la file, fait en partie (06/12, #1600)

**La watch seule écrit le mode.** La console ne touche plus `glorfindel-config.yaml` ni
`readiness.json` : elle demande le mode par la file signée, et la watch l'écrit, la préparation avec
lui. C'est le repli que la fiche du lot prévoyait (le mode seul, les points 1 et 2) ; le reste du Q5
attend (ci-dessous).

- **Le mode par la file, quel que soit le drapeau de CFG5** (`eregion_core/action_queue.py`,
  `MODE_OPS`, `config_op_enabled`). `set_mode`, `unset_mode` et `set_default_mode` sont pris par la
  watch dès que la file est allumée (vide ou « 1 », son défaut depuis FSD1), `EREGION_CONFIG_QUEUE`
  posé ou non ; les autres opérations de la configuration (les exclusions, CFG6) attendent toujours le
  drapeau (`glorfindel/queue_watch.py`, `_judge_config` : `guard` sinon). Les routes du mode
  (`/api/activate`, `/api/autonomy`, `/api/autonomy/default` ; `eregion_console/config_routes.py`,
  `_refused`) refusent dans cet ordre : la console en lecture seule, puis la file éteinte (le refus de
  FS1e, `QUEUE_OFF`, qui dit la CLI de la watch sur son hôte), puis un mode inconnu. Elles ne font
  plus que déposer ; la page suit le reçu comme pour un autre geste. Le menu du défaut est grisé la
  file éteinte comme les autres (`glorfindel.js`, `_defaultAskPaint`).
- **La préparation (L6) notée par la watch** (`glorfindel/config_requests.py`, `split`,
  `readiness_after` ; `glorfindel/readiness.py`, `check_again`). Les réserves que l'opérateur a vues et
  acceptées voyagent dans la demande signée : `acknowledged`, sur un `set_mode` vers `non_disruptive`
  seulement, exactement `resource_id` (celui de cette VM, sa feuille comparée au nom, ou vide) et
  `codes` (32 au plus, des codes de réserve). Autre chose est refusé (`config_refused`), rien d'écrit.
  La watch les retire avant de lire l'opération, écrit le mode, puis note les réserves
  (`acknowledge`, sous l'auteur que la file a vérifié), fait revérifier la VM par sa propre passe
  (`check_again` : son verdict à elle, jamais celui de la console) et ferme la carte de préparation.
  L'enregistrement d'une VM qui n'agit pas encore seule, marqué à revérifier (`recheck`), n'est jamais
  pris tel quel par la garde L6 (`ReadinessGate`) : une décision qui tombe avant la passe suivante fait
  revérifier la VM sur-le-champ, ou la garde en `human_only` si la vérification échoue (relecture r1 :
  sinon le verdict d'avant l'activation servait jusqu'à la passe suivante, jusqu'à 30 minutes si
  `check_again` échouait). Une VM qui agit déjà seule, marquée par la passe pour confirmer une erreur
  de lecture, garde sa tolérance d'une passe, comme avant.
  Retour à `human_only` : les réserves sont oubliées (`revoke`), et remontrées à la prochaine
  activation. Si la préparation ne peut pas être notée, le reçu le dit, et la garde L6 retient la VM en
  `human_only` jusqu'à la vérification suivante : jamais plus ouvert.
- **Les montages du fichier, ceux de compose** (`docker-compose.yml`) : la watch en écriture
  (`${EREGION_CONFIG_WATCH_MOUNT:-rw}`), la console en lecture seule
  (`:ro` en dur depuis SEC-Ja, #1986 : aucune variable ne la rend inscriptible), quel que soit le drapeau. Le
  Makefile n'en pose plus aucun.
  `host_env.py --check` refuse une valeur posée qui n'est pas ce défaut (« laisser la ligne vide ») :
  un `host.env` qui garde `EREGION_CONFIG_WATCH_MOUNT=ro` refuserait chaque mode. La watch qui ne peut
  pas écrire le fichier le dit à son démarrage, et refuse chaque demande avec la variable à poser.
- **La compatibilité** : une watch d'avant FS1f refuse une demande qui porte `acknowledged` (le
  champ n'est pas de l'opération), et une console d'avant FS1f écrivait le fichier sous un montage que
  compose met désormais en lecture seule. Les deux sortent ensemble, dans la 0.8.0.
- **Ce qui reste du Q5**, repris et fait par FS1i (#1770, §16) :
  - les règles approuvées (`approve-rule`, la couche du client), les acquittements et les verdicts des
    cartes (`escalations.jsonl`), que la console écrit encore ;
  - `~/.glorfindel` en lecture seule chez la console et le bot : ils y écrivent encore les cartes, les
    notices (`vm_notices.jsonl`), le battement du bot, ses fils (`bot_threads.json`), les verdicts du
    drill (`drill_verdicts.json`) ;
  - le registre des cartes de la watch qui survit à un redémarrage (§2.4), qui fermerait la carte
    forgée où se fond une décision de la watch.
- **Le modèle de menace** : le mode écrit par la console passe au « tenu » (§1, la ligne de la
  configuration) ; `readiness.json` et les autres lignes de `~/.glorfindel` restent « ouvert jusqu'à
  FS1i (#1770) » — le répertoire est encore monté en écriture chez la console : elle y peut forger des réserves
  acceptées, jamais écrire le mode. Depuis FS1i (§16), le répertoire est en lecture seule chez la console
  et le bot : ces lignes sont « tenu ».
- **Tests** : `tests/unit/test_config_queue.py` (le mode pris file allumée, jamais éteinte ; la
  console sans drapeau qui dépose ; les réserves portées et notées par la watch ; onze formes de
  `acknowledged` refusées ; la préparation qui ne se note pas, dite à la page en avertissement, sans
  chemin ; l'activation sans le drapeau de CFG5), `test_readiness.py` (la garde revérifie un
  enregistrement marqué), `test_api.py`, `test_console.py`,
  `test_console_oor.py`, `test_console_mode_ask.py`, `test_profiles.py` (la watch seule écrit le
  fichier, quel que soit le drapeau ; Make ne pose aucun montage), `test_glorfindel_host.py`. Mutants
  M1443–M1449, M710, M711 (`scripts/mutants/FS1f.py`) ; M8471, M8546, M8583 (CFG5), M495 et M497 (FSD1) réancrés.

## 16. FS1i, l'état local par la file, fait (06/12, #1770)

**La watch seule écrit l'état local de Glorfindel.** La console et le bot montent `~/.glorfindel` en
lecture seule ; ce qu'ils y écrivaient passe par la file signée, vers son propre répertoire de `runs/`,
ou ne s'écrit plus. C'est la fin du Q5 (« FS1f fait partie du prérequis avant toute VM hors du banc »,
Jonathan, 04/11) et de CFG1 (« la console demande, la watch écrit », 23/11).

- **Une demande de l'état local** (`eregion_core/state_queue.py`) : un genre à part de la file
  (`state_request`), son propre domaine (`eregion.state-request/1`), signée par la clé du service,
  déposée dans `runs/<service>/queue/`, vérifiée par la watch comme toute demande (§2.8 : la forme, la
  clé épinglée, la signature, le service, le temps, le débit, le nonce). **Son débit est le sien**
  (FS1i r1) : 60 demandes par minute et par service (`state_queue.RATE_PER_MIN`, `QueueWatch.state_rate`),
  compté à part de celui des actions (30) ; au-delà, `rate_limited`, « more than 60 requests of the
  local state of this service in a minute ». Un lot de verdicts ne prive jamais la console d'un
  isolement ni d'un relâchement, et une clé prise n'inonde pas le magasin plus vite. Son `op` vient d'une liste
  fermée, ses `args` sont exactement ses champs, chacun de son type et borné : l'acquittement, le
  verdict, le verdict proposé confirmé ou refusé, le Skip, la réponse à une exception, le verdict d'une
  hypothèse, la leçon et le seuil acceptés, la vérification d'une identité ou d'une porte demandée, la
  règle proposée approuvée ou rejetée. Le bot ne demande que ce que ses boutons offrent (l'ack, les
  verdicts, le verdict proposé, le Skip, l'hypothèse) ; autre chose est refusé (`op_not_allowed`).
  **Un argument qui n'est pas imprimable est refusé** (FS1i r3, `args_refusal`, `malformed`), sauf la
  note libre : un identifiant, un verdict, une cause sont redits dans les refus de la watch, sur son
  terminal et dans Discord ; un caractère de contrôle (une séquence d'échappement d'une console prise)
  n'y passe jamais, et le refus ne le cite pas. La page et le bot n'envoient que des identifiants, des
  verdicts et des causes d'une liste fermée.
- **La watch l'exécute seule** (`glorfindel/state_requests.py`, `glorfindel/queue_watch.py`,
  `_judge_state`) : la fonction même que la route de la console et le bouton du bot appelaient avant
  FS1i, dans son processus, sur son magasin, qui rejoue ses gardes (une carte partie ou réglée, déjà
  jugée, sans proposition, une hypothèse qu'elle ne tient pas, une leçon passée…) ; ce qu'elles refusent
  est le refus de la demande (`guard`), avec leurs mots, dit à la console et dans Discord. **L'acquittement
  d'une carte que le magasin ne connaît pas est refusé** (FS1i r3, `_ack`, « Escalation … not found »),
  jamais dit fait ; une carte déjà réglée reste un succès. Un jugement demandé par un préfixe de l'id
  acquitte la carte jugée, par son id entier (`_ack_after(e["id"], …)`). Jamais Azure,
  jamais un modèle ; une watch en lecture seule (`GLORFINDEL_READ_ONLY`) les écrit aussi, son magasin est
  le sien.
- **La console** (`eregion_console/judging.py`, `api.py`) dépose et répond `pending` avec l'id ; la page
  suit le reçu (`_settled`, `GET /api/queue/<id>`) et y lit ce que la route répondait avant, ou le refus
  de la watch avec sa raison. **Un verdict et son acquittement font une seule demande** (FS1i r1) : la
  page envoie `ack: true` avec le verdict et le verdict proposé confirmé, comme le bot ; la watch
  écrit le jugement puis l'acquitte. Le Skip n'en demande pas (FS1i r2) : il acquitte sa carte dans sa
  propre écriture (`escalations.skip`), sans second acquittement qui pourrait dire « pas acquitté » sur
  une carte déjà acquittée. Si l'acquittement échoue une fois le jugement écrit, la demande est
  faite et le dit à part (`unacked`, `state_requests._ack_after`) : la page dit « jugé, pas acquitté »,
  jamais « pas jugé ». « Ack all » acquitte une carte après l'autre, chaque réponse lue. **Un reçu fait
  avec une note de la watch** (ce qu'elle n'a pas pu faire, le changement écrit) se dit ⚠ avec ses mots,
  jamais ✓ seul (FS1i r3) : la page, aux gestes qui lisent `receipt_note` — l'Ack, « Ack all », les
  verdicts, la proposition, l'exception, les règles par `_stateSaid` (la forme de `_modeSaid` de FS1f),
  8 s, et les lots, « noted » ; les six autres (le Skip, l'hypothèse, la leçon, le seuil, les
  vérifications d'identité et de porte) ne lisent pas de note, aucune n'étant rendue sur un `done`
  aujourd'hui (`state_requests.run`, limites ci-dessous) ; le bot par `unacked` (`NOTE_FIELD`), à côté des mots du
  bouton. **Le retrait de la demande, une fois son reçu lu, est un nettoyage à part** (FS1i r3) : s'il
  échoue (un répertoire en lecture seule), le journal du bot ou de la console le dit et la réponse de la
  watch est dite quand même ; la console ne note le geste qu'à la lecture qui retire. **Le bot**
  (`glorfindel/bot_state.py`) suit le reçu deux secondes au plus, dans les trois secondes de Discord :
  fait, il le dit ; refusé, il dit la raison de la watch, jamais « fait ». Pas encore pris, il dit
  « demandé » et suit le reçu en tâche de fond (FS1i r1, `later_in`, comme le Revert), jamais plus que la
  vie de la demande, dérive d'horloge comprise (`aq.TAKE_S`, 150 s) : écrit, il dit les mots du bouton dans le fil de la carte et archive
  le fil quand plus rien n'y attend (`archive_if_done`) ; refusé ou jamais pris, il y dit la raison de la
  watch, la carte reste telle quelle. Le message de la carte (ses boutons grisés) suit à la
  synchronisation suivante du bot. La file éteinte (`EREGION_ACTION_QUEUE=0`) : refusé avec la voie
  (FS1e, `QUEUE_OFF`), rien de déposé ni d'écrit.
- **Le recensement de ce que la console et le bot écrivaient dans `~/.glorfindel`** :

| Ce qu'ils écrivaient | Depuis FS1i |
|---|---|
| les acquittements, les verdicts, le Skip, les verdicts proposés, l'exception, l'hypothèse, la leçon, le seuil, les vérifications demandées (`escalations.jsonl`) ; les règles approuvées ou rejetées (`proposed_rules`, `client_rules.yaml`) | une demande de l'état local, la watch écrit |
| le battement du bot, ce qu'il a posté, ses fils, ses messages, ses synchronisations, son résumé de la semaine, les notices et les verdicts du drill qu'il a dits | `runs/bot/state/` (`glorfindel/bot_beat.py`, `STATE_DIR`) ; repris de `~/.glorfindel` au démarrage du bot s'ils y manquent, jamais remplacés (`carry_legacy`), le battement jamais repris ; la watch les lit là, et là où ils étaient tant que le bot n'a pas redémarré (`glorfindel/vm_notices.py`, `_bot_read`) |
| les restaurations que suit la console et leurs échecs | `runs/console/state/` |
| le job d'une restauration, rafraîchi par `/api/jobs/{vm_name}?refresh=true` | lu et montré, plus écrit |
| la préparation (`readiness.json`), la découverte (`discovered_assets.json`), les verdicts du drill, les cartes, les notices | lus seulement : la lecture seule suffit, la watch les écrit |
| le restore par la CLI (le drapeau de l'exécuteur éteint), qui écrit le job et la carte | refusé là où `~/.glorfindel` est en lecture seule, avec la voie qui reste (`eregion_core/restore_queue.py`, `cli_refusal`) |

- **Les montages** (`docker-compose.yml`) : `~/.glorfindel` en `:ro` chez la console et chez le bot ;
  la watch et l'exécuteur de restore seuls l'écrivent (`tests/unit/test_profiles.py`). `runs/console/state`
  et `runs/bot/state` vivent sous `runs/console` et `runs/bot`, que chacun monte en écriture et que les
  autres montent en lecture seule ; `make` les crée et refuse un lien (`RUNS_DIRS`).
- **Le registre des cartes de la watch** (`glorfindel/own_cards.py`, §2.4) : dans la watch, la dédup de
  `record` ne fond une détection que dans une carte que la watch a écrite. Une carte d'une autre main
  reste ce qu'elle est, sans proposition (une approbation y est refusée, `proposal_missing`), et la watch
  écrit la sienne à côté. Le registre vit dans `~/.eregion/watch-queue/own_cards.json`, que seule la
  watch monte, et survit à son redémarrage. Son écriture qui échoue se dit sur la sortie d'erreur de la
  watch, une fois par échec (FS1i r3) ; la carte s'écrit quand même. **Ce que la watch a signé** (SEC-B, `_SIGNED`) y survit
  aussi (`signed_proposals.json`) : après un redémarrage, une carte qu'elle a signée se re-signe, une
  mémoire réécrite par une autre main ne signe que ce qu'elle dit de sa forme. Hors de la watch (la CLI,
  les tests), le registre est éteint : toute carte se fond, comme avant.
- **La compatibilité** : une watch d'avant FS1i refuse une demande de l'état local (un genre qu'elle ne
  connaît pas) ; une console ou un bot d'avant FS1i écrivait sous un montage que compose met désormais
  en lecture seule. Ils sortent ensemble, dans la 0.8.0.
- **Ce qui reste ouvert, et pourquoi** :
  - l'exécuteur de restore écrit encore `~/.glorfindel` (le job, la carte) : il tourne à part, sous son
    identité, et ne restaure que sur le nom et le code (TOT1, #685, §17) ; la CLI de l'opérateur, sur l'hôte, aussi ;
  - **un restore depuis la console ou le bot n'est plus possible** tant que l'exécuteur est éteint (TOT1,
    #685, §17) : la CLI qu'ils lançaient écrit l'état local, refusée. La voie qui reste est le poste de
    l'opérateur, hors de tout conteneur : `glorfindel restore <vm> --yes` ou `make bench-restore`, sous la
    paire qui porte le rôle Restore (`EREGION_CONSOLE_AZURE_CLIENT_*`) ; la watch lit ensuite le restore
    sur Azure et lève l'isolement (REC1). Jamais dans le conteneur de la watch : sa paire n'a pas le rôle
    (`infra/glorfindel-host/main.tf`, `glorfindel/cli.py`). Aucune échappatoire n'est ajoutée : jamais
    plus ouvert. Jonathan a tranché (Q40, 06/12) : TOT1 dans la 0.8.0, éteint
    par défaut, l'allumer est son geste (§17) ;
  - **fermé par FS1j (#1793)** : `~/.cache/chroma` n'est plus monté chez la console ni chez le bot. Ce
    répertoire ne tient pas la mémoire des précédents, qui vit dans `~/.glorfindel/cycles` (en lecture seule
    chez eux) : il tient le modèle d'embedding de ChromaDB (all-MiniLM-L6-v2, ONNX, et son tokenizer) et
    son cache de téléchargement. La watch charge ce modèle à chaque `store` et `retrieve_similar`, et
    ChromaDB ne vérifie l'empreinte que de l'archive qu'il télécharge, jamais des fichiers qu'il a
    extraits : qui écrit là choisit ce que la watch encode, donc les précédents que `decide` reçoit. FS1i
    l'avait laissé en écriture chez la console et chez le bot (le CHANGELOG de la 0.8.0 ne nomme que la
    console). Mesuré : ni la console, ni le bot, ni la CLI qu'ils lancent (le restore seul,
    `tests/unit/test_action_boundary.py`) n'ouvrent la mémoire ni le modèle ; ils se chargent avec
    ChromaDB rendu inimportable. Seule la watch monte désormais `~/.cache/chroma`, en écriture (elle tire
    le modèle une fois, s'il manque) ; Imladris prend le même compose (`tests/unit/test_profiles.py`). Reste
    ouvert : la watch ne vérifie pas l'empreinte des fichiers extraits avant de les charger (MEM4 retire
    ChromaDB, et ce cache avec lui) ; `~/.cache/chroma` n'est plus écrit que par la watch et par l'opérateur
    sur son hôte ;
  - **fermé par défaut, FS1j** : le restore par la CLI était laissé passer quand `~/.glorfindel` manquait
    (un montage oublié). Dans le conteneur de la console ou du bot (`EREGION_RUNS_WRITER`, posé par le
    compose : `console`, `bot`), un dossier absent le refuse aussi, avec la voie qui reste : sinon la CLI
    restaurait sur Azure, puis écrivait son job où la watch ne lit jamais. Sur le poste de l'opérateur
    (la variable absente), rien ne change : la CLI crée le dossier ;
  - le registre adopte, à son premier démarrage, les cartes du magasin (écrites avant FS1i, rien ne les
    distingue) ; il garde les 8 192 dernières : une carte qui en sort fait une carte neuve à sa
    détection suivante — du bruit, jamais un silence ;
  - un bot pris écrit encore ses propres fichiers (`runs/bot/state/`) : il peut taire ses annonces, ce
    qu'il pouvait déjà en ne postant pas ; la console ne le peut plus ;
  - un 200 de la console qui n'est pas du JSON (un proxy devant elle) se lit, à la page, comme une réponse
    vide : ✓ (FS1i r3, relecture de Codex) ;
  - le suivi de la page s'arrête à 60,5 s quand la demande vit 120 s (`aq.MAX_LIFETIME_S`, et la watch la
    prend jusqu'à 150 s, `aq.TAKE_S`) : il dit l'attente et le chemin du reçu, jamais ✓ ; la réponse plus
    tardive se lit au reçu ;
  - le Skip, l'hypothèse, la leçon, le seuil et les vérifications d'identité et de porte ne lisent pas
    `receipt_note` : un reçu fait avec une note y dirait ✓ seul. La limite est latente : la watch ne rend
    aujourd'hui aucune note sur un `done` de l'état local (`state_requests.run`) ;
  - les limites A et C de FS1f (§15) restent ce qu'elles étaient.
- **Le geste de Jonathan** : redéployer Imladris par la release (le CD) ; `make` crée `runs/console/state`
  et `runs/bot/state`. Rien à poser dans `host.env`.
- **Tests** : `tests/unit/test_state_queue.py` (la liste fermée, les arguments exacts, le bot borné à
  ses boutons, la watch qui écrit seule, le refus du magasin dit avec ses mots, la file éteinte, le rejeu,
  le clic du bot : fait, refusé, en route, suivi en tâche de fond et dit dans le fil ; le débit propre de
  l'état local ; l'acquittement dans la demande du jugement, son échec dit à part ; FS1i r3 : un argument
  non imprimable refusé, l'acquittement d'une carte inconnue refusé, un jugement par préfixe acquitté sur
  l'id entier, un retrait qui échoue ne cache rien, la note de la watch dite ⚠),
  `test_state_read_only.py` (la reprise des fichiers du bot,
  jamais un remplacement, la lecture seule, le battement jamais repris, le refus du restore par la CLI et
  sa voie), `test_action_proposal.py` (le registre, son premier démarrage, son redémarrage, la mémoire de
  ce qui est signé), `test_runs_mounts.py`, `test_profiles.py`, `test_home_sandbox.py`,
  `test_restore_executor.py`, `test_bot_fallback.py`, `test_console_judge_batch.py`. Mutants M702–M709,
  M712, M717–M719, M624–M628, M646–M648 (`scripts/mutants/FS1i.py`) ; JUG3 M6736–M6738, JUG6 M8363,
  M8367, VRD1 M8291, M8295, VP1b M6345, M6346, FS1c M4058, MBV1 M7561 réancrés, leur sens gardé.

## 17. TOT1, le nom de la VM et le code à usage unique, fait éteint (06/12, #685)

**Le restore depuis un bouton exige le nom de la VM tapé et le code de l'opérateur, et l'exécuteur
seul les vérifie.** Décisions de Jonathan : #685 (10/11), Q40 et AL1 (06/12). TOT1 sort éteint dans la
0.8.0 : sans `EREGION_RESTORE_QUEUE=1`, le refus de FS1i (§16) ne bouge pas ; l'allumer, ce sont ses
gestes (`docs/operations.md`, « Allumer le restore depuis un bouton (TOT1) ») ; la preuve depuis le
téléphone se fait au banc (0.9.x), et #685 reste ouverte jusque-là.

- **La demande porte le nom et le code** (`eregion_core/restore_queue.py`, `typed_vm`, `code`) : la
  console (la fenêtre du restore) et le bot (une fenêtre modale de Discord, jamais un message du fil)
  les demandent, son drapeau allumé, et les portent tels quels dans la demande signée. Ils ne voient ni
  ne tiennent jamais le secret, et ne les redisent jamais. Une console ou un bot pris ne suffit plus.
- **L'exécuteur vérifie** (`glorfindel/restore_code.py`, `second_factor_refusal`), ses gardes passées et
  avant le job : le secret lisible (`second_factor`), le nom à l'octet (`name_mismatch`), la forme du
  code, le registre (`code_store_unavailable`), les verrous (3 codes faux par VM ou 5 pour toutes en
  15 minutes, jusqu'à ce que le plus ancien sorte ; 20 en 24 heures, jusqu'à un nouveau secret :
  `code_locked`, carte critique), le code (TOTP de la RFC 6238, six chiffres, 30 s, HMAC-SHA1, le pas
  courant et le précédent, à temps constant, en bibliothèque standard), l'usage unique (`code_used`). Un
  code faux est compté avant le refus, un code rejoué refusé sans être compté (TOT1c : il ne servirait qu'à
  verrouiller l'opérateur), un code pris est inscrit durablement avant l'acceptation.
  Aucun refus ne dit le secret, le code attendu ni le code tapé.
- **Le secret** : `make imladris-restore-code` (ou `make restore-code` sur un poste) le tire au poste
  (160 bits), le montre une fois (QR par `qrencode`, sinon l'URI), le fait confirmer par un code, efface
  l'écran, puis le pose par un tube dans `~/.eregion/restore-executor/otp.json` (0600) — pour Imladris,
  par le SSH épinglé, vers un conteneur jetable sans réseau. Rotation et perte : la même cible ; l'ancien,
  son registre et ses verrous ne valent plus rien.
- **Sur Imladris** : le service rejoint le réseau `notoken` ; `deploy.sh --restore-start` (`make
  imladris-restore-start`) le démarre la preuve de la règle `DOCKER-USER` vue d'abord, et chaque
  déploiement ne le relance que s'il tournait.
- **AL1, fait** (`glorfindel/providers/azure/own_restore.py`) : une écriture de l'exécuteur au journal
  d'activité n'est écartée que si l'appelant est son identité (`GLORFINDEL_RESTORE_EXECUTOR`),
  l'opération une opération de restore déclarée (`RESTORE_EXECUTOR_RIGHTS`), et la cible la VM d'un
  restore approuvé et inscrit — un reçu signé de sa clé, épinglée chez la watch seule
  (`EREGION_RESTORE_KEY`, `make imladris-restore-key`), qui porte `approved_at` —, dans sa fenêtre (120 s
  avant l'approbation, 300 s après le dernier reçu, une heure au plus). Toute autre écriture sous son
  identité est une carte critique, avec sa raison. `host_env.py --check` refuse une clé que la watch ne
  lirait pas.
- **Ce qui reste ouvert** :
  - la preuve au banc, depuis le téléphone (0.9.x) ; et si les écritures d'Azure Backup pendant le job
    se journalisent sous le coffre (H4) ou sous l'appelant — d'ici là, une écriture de la VM ou d'un
    disque sous l'identité de l'exécuteur est critique ;
  - un refus de l'exécuteur se dit sur la carte par sa raison codée ; le verrou de 24 heures ne se lève
    que par un nouveau secret (voulu : qui le lève tient le poste) ;
  - `restart: unless-stopped` relancerait en boucle un exécuteur démarré à la main sans la règle de
    l'hôte (il refuse à chaque fois) ; `deploy.sh` ne le fait pas ;
  - le réseau `notoken` à nom fixe : deux instances (`make team-start`) ne démarrent pas chacune son
    exécuteur (§13, Q-C) ;
  - les rôles de restore de la console et du bot restent tant que TOT1 est éteint (§13, Q-D) : les
    retirer une fois allumé reste un geste.
- **Tests** : `tests/unit/test_restore_code.py` (les vecteurs de la RFC 6238, chaque refus, les verrous,
  le registre, le secret), `test_restore_executor.py` (seuls le bon nom et le bon code restaurent ; le
  drapeau éteint), `test_restore_code_enrol.py` (le tirage, la confirmation, la pose, les cibles `make`,
  `host_env --check`), `test_own_restore.py` (AL1 : écartée sur les trois conditions, critique sur
  chacune qui manque), `test_host_notoken.py`, `test_host_deploy.py`. Mutants M4686–M4695, M1840–M1843
  (`scripts/mutants/TOT1.py`).
