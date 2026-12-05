# changes/ — une entrée de CHANGELOG par lot

Chaque lot écrit son entrée dans son propre fichier, `changes/<lot>.md` (`changes/CI5.md`,
`changes/SEC20b.md`), jamais dans `[Unreleased]` de `CHANGELOG.md` : deux PR en vol n'écrivent
plus au même endroit, et la fusion de l'une ne met plus l'autre en conflit (CI5, #512).

**La forme** : le texte même que la version recevra, ses sections en titres `###`.

```markdown
### Fixed
- **Ce qui change, en une phrase** (LOT, #N ; `docs/…`). Le détail.
  - Tests: `tests/unit/test_….py`.

### Security
- **…** (LOT, #N).
```

- Les sections : `Security`, `Added`, `Changed`, `Fixed`. Une seule fois chacune, dans l'ordre
  qu'on veut ; aucune autre, et aucun autre titre (`#`, `##`, `####`).
- Rien avant la première section ; aucune section vide. En anglais, comme le CHANGELOG.
- La ponctuation anglaise : « Tests: », sans espace avant les deux-points ; une ligne
  « - Tests : » (l'espace à la française) est refusée (DOC8).
- Le nom : le lot, `[A-Za-z0-9][A-Za-z0-9._-]*.md`. Ce dossier ne tient que des fragments et ce README.
- **Un lot d'attaque** (FRN1b, `docs/sessions.md`, « La frontière rouge ») : sa session dédiée écrit
  le fragment au cadrage neutre, ce que Glorfindel détecte ou contient désormais, sans nom ni code de
  technique, y compris dans les chemins cités (scénario, tests, mutants : par leur composant, jamais
  par leur nom) ; sa relecture le vérifie ; `make release` l'assemble tel quel dans la PR de version
  de l'Orchestre.

Pourquoi cette forme : c'est le Markdown du CHANGELOG, sans syntaxe neuve. Ce qu'on écrit est ce
qu'on lira sous la version ; un lot qui touche deux sections (une faille et sa correction) le dit
dans un seul fichier.

**À la release**, `make release` (`scripts/release.py prepare`) assemble les fragments sous
`[X.Y.Z]` : par section, dans l'ordre Security, Added, Changed, Fixed ; dans une section, ce que
`[Unreleased]` tenait encore d'abord (la transition), puis chaque fragment par le nom de son
fichier. Il vérifie qu'aucune ligne n'est perdue ni ajoutée, puis retire les fragments dans le
commit de la version. `DRY_RUN=1` montre l'assemblage. Un fragment mal formé est refusé : à la
release, et avant, dans la PR qui l'apporte (`tests/unit/test_release.py`).

**Un contrat public changé** (CTR6, `docs/sessions.md`, « Les contrats publics ») : sa ligne commence
par « Contract `<nom>` X.Y », dans la section qui convient (Added pour un ajout ; Changed pour une
casse, une dépréciation ou un mineur de sûreté, ce dernier dit « (safety) »), X.Y le numéro le plus
haut de sa table (`tests/contracts/<nom>/empreintes.json`) :

```markdown
### Changed
- **Contract `experience` 1.0 (rewritten before the freeze): ce qui change** (LOT, #N).
```

`make release` compare chaque table à celle du tag précédent, lue dans Git. Avant le gel (une 0.x),
il dit « contract `<nom>` changed (0.x, not frozen) » sans refuser ; à partir de la release 1.0.0, un
contrat changé sans sa ligne est refusé, nommé (`scripts/release_contracts.py`). La table des numéros
finit le corps de la PR de version et les notes de la release.
