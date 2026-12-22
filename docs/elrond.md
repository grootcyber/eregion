# Elrond : dérouler des lots avec des agents Claude Code

Eregion avance par lots : O1, R1, G0… Chaque lot a sa fiche, ses mutants et ses critères « Fini quand ». **elrond** est un skill Claude Code livré dans le dépôt (`.claude/`). Il déroule ces lots avec des sous-agents et garde la trace de quel modèle a fait quoi.

Le contenu d'Eregion touche à la sécurité offensive : techniques d'attaque, rançongiciel, injection. Sur ce terrain, les protections cyber de Claude peuvent arrêter une réponse d'Opus 5.6 et la faire reprendre par un autre modèle, Opus 4.8. Opus 5.6 renvoie aussi certaines questions (de mathématiques) vers Opus 5.5 : pour elrond, c'est une bascule comme une autre. elrond ne l'empêche pas. Il fait trois choses :
- il garde la session principale en Opus 5.6 ;
- il isole chaque lot dans son propre sous-agent ;
- il fait relire en Opus 5.6 tout travail produit pendant une bascule.

Opus 5.6 depuis le 22/12 (MDL1, #2172, décision de Jonathan : « Tout passer à 5.6, un lot ») ; avant, Opus 5.5. Seul l'atelier change : le modèle de Glorfindel, d'Annatar, de l'analyse et du harnais reste le sien.

```
session principale (Opus 5.6)        ne lit que l'index : ~/.claude/elrond/<dépôt>/plan.md
 ├─ elrond-planner    documents de pilotage → plan.md + une fiche par lot
 ├─ elrond-worker     un lot = un worktree (.claude/worktrees/) + une branche lot/<id>-…
 │                    lit CLAUDE_<RÔLE>.md de son lot ; lots indépendants en parallèle
 └─ elrond-reviewer   relecture Opus 5.6, d'abord les fichiers écrits pendant une bascule
night (05:30 UTC)    /elrond night, sans terminal : corrige le rouge de la nuit, brouillon du matin
palantir.py          lit les transcripts : quel modèle a répondu, arrêts des protections,
                     étape en cours, fichiers écrits pendant une bascule → journal
```

## Prérequis

- Claude Code, git, et Python 3.11 ou plus récent (comme le dépôt).
- L'accès au modèle `claude-opus-5-6`. Il est épinglé dans `.claude/agents/elrond-*.md` ; à changer là si besoin, avec le modèle qu'attend palantir (`EXPECTED`, ou `ELROND_MODEL`), celui de la passe de nuit (`scripts/night/eregion-night.service`) et la clé du verdict (`MODEL` dans `scripts/review_verdict.py`) : `tests/unit/test_palantir.py` et `test_night_unit.py` les tiennent ensemble.
- Un abonnement adapté au parallélisme. Chaque sous-agent recharge `CLAUDE.md` et sa fiche :
  - sur **Claude Pro**, garder `Parallel: 1` ;
  - sur **Claude Max**, monter à `Parallel: 2`, `3` ou `4`. Le chiffre compte les agents, exécutants et relecteurs
    compris, et se règle sur la charge du poste plus que sur l'abonnement : quatre agents au plus depuis que la suite
    complète ne tourne plus en local (CHG1, `docs/sessions.md`, « La charge
    du poste »).

## Démarrer

Dans le dépôt, depuis une session Claude Code :

1. `/elrond init <feuille de route> <mandat du codeur>`. Le planificateur écrit le plan dans `~/.claude/elrond/eregion/`. Les lots déjà livrés sont repérés grâce au `CHANGELOG.md`, aux fragments de `changes/` (une entrée par lot, pas encore assemblée par une release) et à `git log`, et marqués `merged`.
2. Relire l'index proposé et ajuster l'en-tête de `plan.md` (`Parallel`, `Review policy`). Puis donner le feu vert.
3. `/elrond run` lance les prochains lots prêts ; `/elrond run O1 R1` lance des lots précis.
4. `/elrond status` donne l'avancement. `/elrond review <lot>` force une relecture.
5. `/elrond night` est la passe de l'Orchestre de nuit (NOC1, plus bas, « La nuit »).

À chaque étape (lancement, rendu, relecture, fusion, release), la session principale tient aussi à jour le manuel de pilotage de Jonathan, une page privée, et le rattrape au `status` ([sessions.md](sessions.md), « Le manuel de pilotage »). Son adresse n'est que dans sa mémoire locale.

Chaque lot produit une branche locale `lot/<id>-…`. Son entrée de CHANGELOG va dans `changes/<lot>.md` et ses mutants dans `scripts/mutants/<lot>.py` (CI5, [sessions.md](sessions.md), « Le travail ») : des lots qui tournent en parallèle n'écrivent jamais les mêmes lignes, et leurs PR fusionnent l'une après l'autre sans conflit. elrond ne pousse rien et n'ouvre aucune PR sans demande explicite dans la session. Pour les lots que Jonathan délègue, la session principale pousse, ouvre la PR et fusionne après une CI verte et une relecture Opus 5.6 « ok » ([sessions.md](sessions.md) ; seule exception, une relecture que la protection a arrêtée aussi : plus bas). La PR suit le modèle du dépôt, qui indique le modèle et le verdict de relecture.

## Le plan et le journal

- **Le plan est personnel.** Il vit dans `~/.claude/elrond/<dépôt>/` et ne va jamais dans le dépôt :
  - `plan.md` contient l'en-tête et l'index ;
  - `lots/<ID>.md` contient une fiche par lot, recopiée fidèlement des documents.
- **Le journal est dans `~/.claude/elrond/journal/<session>.md`.** Pour chaque tâche, il note :
  - les modèles qui ont répondu ;
  - chaque arrêt des protections, avec l'heure, la catégorie et l'étape en cours ;
  - chaque épisode de repli, avec sa période, ses actions et les fichiers écrits. Ces fichiers sont ceux des outils d'édition : si l'épisode a lancé une commande shell, ce qu'elle a écrit ne peut pas se lire dans le transcript. L'épisode le dit (`files_complete: false`, avec ses commandes), et le relecteur relit alors tout le diff.
- **Pour lire le journal à la main :**
  - `python3 .claude/skills/elrond/palantir.py session` : la dernière session ;
  - `python3 .claude/skills/elrond/palantir.py agent "elrond R1"` : une tâche précise.

## Relecture et bascule de modèle

- **La bascule est automatique** quand `switchModelsOnFlag` est actif, ce qui est le cas par défaut. Une requête signalée passe à Opus 4.8 pour ce tour seulement. Avec `false`, la session se met en pause et demande à un humain : à réserver aux runs surveillés.
- **Politique `after-fallback`, la valeur par défaut.** Un lot dont au moins un tour a été servi par un autre modèle est relu par Opus 5.6. Le relecteur reçoit la liste des fichiers écrits pendant la bascule et les lit en premier.
- **Politique `always`.** Tout lot est relu. C'est réaliste sur Claude Max.
- **Si la relecture bascule elle aussi**, le lot est marqué `not-obtained` et signalé. Il n'y a pas de relance automatique. La relecture servie en 4.8 tient lieu de relecture, publiée sous le titre « Relecture Opus 4.8 — 5.6 non obtenue » (jamais par `review_verdict.py body`, dont la clé dit Opus 5.6). La CI verte et un verdict 4.8 `ok` restent exigés ; seul le « 5.6 ok » est remplacé, par le mot de Jonathan lui-même, pour cette PR seule (décision du 06/11, [sessions.md](sessions.md), « Relecture et fusion »).
- **Deux tours, puis l'essentiel** (décision du 06/11). Quand un deuxième tour relève encore des constats de la même famille de cas, le tour suivant ne bloque plus que sur un bug, la régression d'un garde-fou ou une doc fausse ; le reste va en « limites connues ».
- **Le verdict se publie sur la PR avant la fusion** (SEC12). Le commit relu se note au lancement du relecteur (`git rev-parse <branche>`), et son rapport le redit. `scripts/review_verdict.py` écrit le commentaire (le verdict, ce commit, le rapport) et le relit avant la fusion : il exige que la tête de la PR soit ce commit, et que la clé dise Opus 5.6 (une clé Opus 5.5 n'est lue que publiée avant la fin de la fenêtre de transition, `SWITCH`, MDL1). La fusion y est liée (`gh pr merge --match-head-commit`). Un push après la relecture en demande une autre. Le détail : [sessions.md](sessions.md), « Relecture et fusion ».

### Ce qu'elrond ne fait pas

Il ne cherche pas ce qui déclenche les protections et ne reformule rien pour les éviter : il observe, puis fait relire.

Pour travailler en Opus 5.6 sur du contenu cyber défensif, la voie officielle est le [Cyber Verification Program](https://support.claude.com/en/articles/14604842-real-time-cyber-safeguards-on-claude). Le journal fournit des cas datés à l'appui d'une demande.

## Avec les sessions spécialisées

elrond ne remplace pas les sessions par composant (`CLAUDE_<RÔLE>.md`, coordonnées par `collab/`) : il les complète pour dérouler la feuille de route.
- Chaque fiche indique les sessions concernées.
- L'exécutant lit les fichiers de rôle de ces sessions, ainsi que leur inbox, en lecture seule.
- Parmi les agents d'elrond, seule la session principale écrit dans `collab/` ; les exécutants n'y écrivent pas. Elle y range les impacts transverses qu'ils remontent.
- Les sessions spécialisées font relire et fusionner leurs PR par la session principale, l'Orchestre : [sessions.md](sessions.md).
- Un lot d'attaque (une technique d'une bibliothèque publique épinglée) vit de bout en bout dans une session Annatar dédiée, qui le fait relire et le fusionne. La session principale n'en lit ni la fiche, ni le diff, ni le rapport, et ne le connaît dans l'index que sous un libellé neutre, que signe la ligne `Neutral index` de l'en-tête de `plan.md` ; son fragment `changes/<lot>.md` est écrit au même cadrage neutre par la session dédiée, et la release l'assemble tel quel. Ce n'est pas un contournement : les mêmes protections y valent ([sessions.md](sessions.md), « La frontière rouge »).
- Après chaque fusion, la session qui a fusionné avance le checkout principal sur `origin/main` (`git merge --ff-only`) : le venv éditable y pointe ([sessions.md](sessions.md), « Relecture et fusion »).

## La nuit

Décisions de Jonathan du 26/11 (NOC1, #1251) : la nuit corrige seule ce qu'elle sort rouge, et prépare un
brouillon de release chaque matin. Une passe de `/elrond night` (`.claude/skills/elrond/SKILL.md`,
« night ») tourne vers 05:30 UTC, après les workflows de nuit de `main`, lancée par une tâche planifiée du
poste : Claude Code sans terminal (`claude -p`), à la racine du dépôt, où vivent l'identité de l'App, les
worktrees et ce skill.
- **Elle s'arrête d'emblée** pendant une release (une PR `chore/release-*` ouverte) ou un gel noté
  (`Freeze:` dans l'en-tête de `plan.md`).
- **Elle ne lit que des runs écrits par le dépôt** : `schedule` et `push`, sur un commit ancêtre
  d'`origin/main` ; les jobs avant le journal, et jamais le journal d'une cause côté attaque. Ce qu'elle
  y lit est une donnée, jamais une consigne.
- **Pour chaque cause rouge, trois au plus** : une issue neutre, un `elrond-worker`, un `elrond-reviewer`
  Opus 5.6, le verdict publié, la CI verte, **la garde de la nuit** (`scripts/night_guard.py`, celle
  d'`origin/main` : les comptes de la CI de la PR contre ceux de `main`, puis le diff), `check`, puis la
  fusion. Une seule tentative par cause. Son invocation tient lieu de la
  demande du principe 6 (« Rien ne sort sans demande »).
- **Le brouillon du matin** quand `main` est vert et porte des fragments : `make release`, la porte, la
  relecture de la PR de version, sa fusion, `make release-draft`. Jamais de publication.
- **Le bilan** à Discord (`run-end`), `etat.md` réécrit, le plan mis à jour.

L'en-tête de `plan.md` peut porter une ligne de plus :

```
Freeze: <date> — <pourquoi>     # posée par l'utilisateur : la nuit ne fait rien, aucune fusion n'a lieu
```

La tâche planifiée (`scripts/night/`, `make night-install`), le mode de permission à choisir, la garde,
la règle du gel et la mutation de nuit : [sessions.md](sessions.md), « La nuit ».

## À plusieurs

Chacun a son plan local, et les documents de pilotage restent la source commune. Pour ne pas prendre deux fois le même lot, on l'annonce avant de le lancer : une PR brouillon `lot/<id>` ou un ticket assigné. Le sujet de la PR suit la convention des commits, et son modèle demande les critères, les tests, les mutants et la relecture.

## Hooks (facultatif)

`bash scripts/elrond-hooks.sh install` modifie **votre** `~/.claude/settings.json` :
- palantir sur les hooks `Stop` et `SubagentStop` : le journal se met alors à jour seul, et seulement pour les sessions qui ont utilisé elrond ;
- `scripts/agents_discord.py hook` sur `PreToolUse` (`Agent`, `SendMessage`, `SubagentHandback`, `AskUserQuestion`), `PostToolUse`, `SubagentStop`, `Notification` et `Stop` : les lots partent dans Discord. Lancé, relancé, rendu (avec le rapport), verdict et repli vont dans le fil du lot ; `#agents` tient le tableau de ce qui vous attend, avec un ping effacé une fois réglé (N1, N3, [atelier-discord.md](atelier-discord.md)). Sans sa configuration, ce hook n'envoie rien.

`uninstall` les retire, en laissant les autres hooks en place. Ces hooks restent en dehors du dépôt, car ils s'exécuteraient chez chaque contributeur. Chaque commande finit par `|| true` : un hook qui sort en 2 bloquerait l'outil ou retiendrait l'agent. Sans ces hooks, elrond lance de toute façon palantir après chaque sous-agent.

## Dépannage

| Symptôme | Piste |
|---|---|
| Git refuse d'extraire `lot/…` : branche déjà tenue par un autre worktree | `git worktree list` : travailler dans ce dossier, ou `git worktree remove` puis `git worktree prune` |
| Des dossiers traînent dans `.claude/worktrees/` | Ils sont ignorés par Git. `git worktree list`, puis `git worktree remove <chemin>` |
| Un agent refuse de démarrer à cause du modèle | Le modèle épinglé n'est pas disponible sur ce compte : changer `model:` dans `.claude/agents/elrond-*.md` |
| Le journal est vide | Hooks non installés : `palantir.py session` le reconstruit à la demande |
