# MKI2 (#1938) : make --eval (ou -E) refusé, tapé ou venu d'un MAKEFLAGS ou d'un GNUMAKEFLAGS exporté,
# quelle que soit sa valeur : son texte est lu avant ce Makefile et peut défaire ses gardes (un
# --eval=MAKEFLAGS= vidait, sous make 4.3, la variable que lit le refus de -i ci-dessous). Ce bloc vient
# donc le premier, et ne lit pas que MAKEFLAGS : make définit, pour tout --eval, sa variable interne
# -*-eval-flags-*- (origine « automatic », mesuré sous 4.3 et 4.4.1), qu'aucun texte ne change, ni
# affectation, ni override, ni undefine ; le mot --eval=… de MAKEFLAGS en second, si un make à venir la
# renommait (seul, ce repli ne verrait pas tout : sous 4.4.1, --eval=MAKEFLAGS= ou un -I dont le nom
# contient ¤--¤). Ce mot n'est cherché que parmi les options de MAKEFLAGS, avant son premier mot -- (chaque
# blanc devient ¤, puis ¤--¤ coupe ; le x devant tient la place d'options vides) : make 4.4.1 écrit après
# ce -- les affectations tapées, où le blanc échappé d'une valeur (NOTE='a --eval=b', écrit
# NOTE=a\ --eval=b) couperait un faux mot --eval=b. Une valeur tapée qui contient --eval n'est donc pas un
# --eval, et passe. Le texte d'un --eval est lu avant ce bloc : ce qu'il lance lui-même ($(shell …),
# include) tourne avant le refus. Il protège d'un accident, pas d'un environnement hostile (comme un
# MAKEFILES exporté, ou make -f <autre fichier>, non refusés).
ifneq (,$(filter-out undefined,$(origin -*-eval-flags-*-))$(filter --eval=%,$(subst ¤, ,$(firstword $(subst ¤--¤,$(if ,, ),x¤$(subst $(if ,, ),¤,$(MAKEFLAGS))¤)))))
$(error make --eval (or -E, typed or in an exported MAKEFLAGS or GNUMAKEFLAGS) puts text before the Makefile and could undo its guards: nothing done. Run it again without --eval)
endif
# MKI1 (#1933) : make -i refusé, à la lecture, avant tout le reste du Makefile. Sous -i (tapé, ou
# --ignore-errors, ou un i dans un MAKEFLAGS ou un GNUMAKEFLAGS exporté), make ignore l'erreur d'une
# ligne de recette et celle d'un prérequis : l'exit 1 d'une garde sur sa propre ligne, ou d'une garde en
# prérequis, ne retient plus la commande qu'elle protège. Décision du 10/12 : refuser -i partout, plutôt
# que de reprendre les cibles une à une. Le premier mot de MAKEFLAGS tient les drapeaux d'une lettre (il
# est vide sans eux, d'où le - devant) : un i dans un mot long (--no-print-directory), dans une valeur
# tapée (X=ici) ou dans l'argument d'une option ne compte pas. Ces deux blocs suivent le refus de --eval :
# aucun $(shell), include ou $(eval) avant eux, rien ne tourne, ni cible, ni prérequis, ni $(shell) de
# lecture. .IGNORE, qui ferait la même chose depuis le Makefile, n'est déclaré nulle part, ni aucune
# affectation de MAKEFLAGS ou de GNUMAKEFLAGS, qui donnerait -i après eux (tests/unit/test_make_ignore.py).
# Les gardes restent dans le même shell que leur commande (DRL2g) : la défense ne tient pas qu'à ce bloc.
# Un MAKEFLAGS affecté sur la ligne de commande (make -i MAKEFLAGS=, ou un MAKEFLAGS=… après le -- d'un
# MAKEFLAGS ou d'un GNUMAKEFLAGS exporté) remplace la valeur que lit le bloc suivant, alors que make garde
# -i ; un GNUMAKEFLAGS=i affecté de même donne -i à make sans l'écrire dans MAKEFLAGS. Les deux sont
# refusés d'abord, avec leurs propres mots ($(origin) dit « command line »). Un MAKEFLAGS ou un
# GNUMAKEFLAGS exporté n'est pas une affectation : make le lit comme ses drapeaux, le bloc suivant les juge.
ifneq (,$(findstring command line,$(origin MAKEFLAGS) $(origin GNUMAKEFLAGS)))
$(error MAKEFLAGS or GNUMAKEFLAGS given on the command line would hide make's own flags from the -i check: nothing done. Pass the flags themselves, or export MAKEFLAGS)
endif
ifneq (,$(findstring i,$(firstword -$(MAKEFLAGS))))
$(error make -i (or an i in an exported MAKEFLAGS or GNUMAKEFLAGS) would ignore the guards' refusals: nothing done. Run it again without -i)
endif

PYTHON := .venv/bin/python
PIP    := .venv/bin/pip

IMAGE_ANNATAR   := eregion-annatar
IMAGE_GLORFINDEL := eregion-glorfindel
SCENARIO ?= annatar/scenarios/azure/ransomware-vm.yaml
SIGNALS  ?= $(shell ls runs/annatar/*_signals.jsonl 2>/dev/null | tail -1)

# ── Celebrimbor (infra de test modulaire, jetable) ─────────────────────────
# TF = module unifié infra/terraform/. INSTANCE = workspace Terraform (stack
# isolée pour pipelines parallèles). TOPO = topos à activer (surcharge les flags
# enabled: du config.yaml). Le baseline est toujours déployé.
# subscription_id n'est plus en dur dans le Terraform (repo public) : le provider
# azurerm lit ARM_SUBSCRIPTION_ID. On le dérive de l'AZURE_SUBSCRIPTION_ID déjà
# exporté par .envrc → les flux `make celebrimbor-*` marchent sans config en plus.
export ARM_SUBSCRIPTION_ID ?= $(AZURE_SUBSCRIPTION_ID)
# CFG5, FS1f (#1600) : les montages de glorfindel-config.yaml sont ceux de compose, quel que soit le drapeau — la
# watch en écriture, la console en lecture seule (docker-compose.yml) : le mode passe par la file signée dès
# qu'elle est allumée, la watch seule l'écrit. Make n'en pose plus aucun.
TF       := terraform -chdir=infra/terraform
INSTANCE ?= default
TOPO     ?=

# L23 (#228) : chaque secret passe au conteneur PAR SON NOM (`-e AZURE_CLIENT_SECRET`), jamais
# par sa valeur (`-e AZURE_CLIENT_SECRET=…`, visible dans `ps`, l'historique et `make -n`).
# La valeur est choisie par le shell de la recette et posée dans l'environnement de
# `docker run` seulement (*_AZURE_PICK, devant la commande) : la ligne de commande ne porte
# que des noms. Le canary : tests/unit/test_makefile_secrets.py rend chaque cible par
# `make -n` avec des secrets factices, et aucune valeur ne doit y paraître.
#
# Annatar — ANNATAR_AZURE_CLIENT_* seulement, jamais AZURE_CLIENT_* en repli (SEC7, V-17 : comme
# x-injector dans le compose) ; vides, le conteneur rouge n'a pas d'identité. Le principal
# partagé, ou celui d'un service de Glorfindel, isole et restaure : jamais au rouge. Sur ce poste,
# un injecteur reste passif : il agit depuis Orodruin, avec son identité managée (SEC5).
# AZURE_TENANT_ID et AZURE_SUBSCRIPTION_ID sont toujours partagés (même tenant).
ANNATAR_AZURE_PICK = \
	AZURE_CLIENT_ID="$${ANNATAR_AZURE_CLIENT_ID:-}" \
	AZURE_CLIENT_SECRET="$${ANNATAR_AZURE_CLIENT_SECRET:-}"
# GLORFINDEL_LLM_MODEL : le rapport de fin de `campaign run` s'écrit dans ce conteneur, et
# l'IA d'analyse y refuse le modèle de Glorfindel (IA1) — sans lui, elle ne verrait que le défaut.
ANNATAR_AZURE_ENV := \
	-e AZURE_CLIENT_ID -e AZURE_CLIENT_SECRET -e AZURE_TENANT_ID -e AZURE_SUBSCRIPTION_ID \
	-e ANTHROPIC_API_KEY -e ANNATAR_LLM_MODEL -e EREGION_ANALYSIS_MODEL \
	-e EREGION_ANALYSIS_TIMEOUT_S -e GLORFINDEL_LLM_MODEL -e EREGION_WATCH_KEY

# SEC19 (N-03) : la clé de la watch, tirée à son premier démarrage dans un répertoire que la watch
# seule monte (jamais ~/.glorfindel, que la console, le bot et les injecteurs montent) ; fait ici en
# 0700, au nom de l'opérateur, avant que docker ne le crée au nom de root. EREGION_WATCH_KEY, sa clé
# publique (make watch-key), est épinglée chez les injecteurs.
WATCH_KEY_DIR := mkdir -p $(HOME)/.eregion && mkdir -p -m 700 $(HOME)/.eregion/watch-key
WATCH_KEY_VOL := -v $(HOME)/.eregion/watch-key:/root/.eregion/watch-key

# Glorfindel — GLORFINDEL_AZURE_CLIENT_* seulement, comme la watch du compose : jamais
# AZURE_CLIENT_* en repli (SEC11, V-17 — l'ancien principal partagé, là où il traîne encore) ;
# vides, le conteneur n'a pas de principal de service. Glorfindel peut tourner en Reader
# (GLORFINDEL_READ_ONLY=1 + SP Reader). AZURE_TENANT_ID et AZURE_SUBSCRIPTION_ID sont toujours
# partagés (même tenant).
GLORFINDEL_AZURE_PICK = \
	AZURE_CLIENT_ID="$${GLORFINDEL_AZURE_CLIENT_ID:-}" \
	AZURE_CLIENT_SECRET="$${GLORFINDEL_AZURE_CLIENT_SECRET:-}"
GLORFINDEL_AZURE_ENV := \
	-e AZURE_CLIENT_ID -e AZURE_CLIENT_SECRET -e AZURE_TENANT_ID -e AZURE_SUBSCRIPTION_ID

GLORFINDEL_STATE := \
	-v $(HOME)/.glorfindel:/root/.glorfindel \
	-v $(HOME)/.cache/chroma:/root/.cache/chroma

# SEC20 (#467) : de ~/.annatar, le shell d'Annatar ne monte que deux fichiers — son .bashrc, qu'il
# lance (--init-file), en lecture seule ; son historique, le seul en écriture, où HISTFILE le
# pose. Jamais le répertoire : le rouge n'y pose rien que l'opérateur lance ensuite. Bash ajoute
# à ce fichier ; il ne le tronque pas (sa troncature écrit un fichier voisin puis le renomme sur
# l'historique : le conteneur ne peut créer ce voisin ; avec l'image root de repli, UID=0, il le
# crée dans sa propre couche ; le renommage sur un fichier monté échoue, une règle du noyau non
# mesurée ici, et bash efface alors le voisin, lu dans son code, non mesuré — SEC20b).
# ANNATAR_SHELL_FILES les crée avant, au nom de l'opérateur, et refuse un lien ou
# autre chose qu'un fichier : Docker résoudrait le lien sur l'hôte et donnerait sa cible au rouge.
ANNATAR_STATE := \
	-v $(HOME)/.annatar/.bashrc:/root/.annatar/.bashrc:ro \
	-v $(HOME)/.annatar/.bash_history:/root/.annatar/.bash_history \
	-e HISTFILE=/root/.annatar/.bash_history
ANNATAR_SHELL_FILES = for f in $$HOME/.annatar $$HOME/.annatar/.bashrc $$HOME/.annatar/.bash_history; do \
	test ! -L "$$f" || { echo "✗ $$f : un lien, rien ne part (SEC20)" >&2; exit 1; }; done && \
	mkdir -p $$HOME/.annatar && touch $$HOME/.annatar/.bashrc $$HOME/.annatar/.bash_history && \
	for f in $$HOME/.annatar/.bashrc $$HOME/.annatar/.bash_history; do \
	test -f "$$f" || { echo "✗ $$f : pas un fichier, rien ne part (SEC20)" >&2; exit 1; }; done

# ~/.glorfindel/injectors read-only, as ~/.glorfindel in the container: Annatar reads the
# watch heartbeat there (V1, its purple-team feedback). Without it, every Docker run printed
# "no active glorfindel watch detected" and skipped the feedback (constaté le 2026-10-07).
# Only that directory (SEC3): the rest of ~/.glorfindel — escalations, isolation state, the
# client's rules — stays out of the attacker's reach. Mounted once (ANNATAR_STATE no longer
# mounts it too: annatar-shell had the same mount point twice).
# SEC18 (N-05) : runs/ un répertoire par écrivain (eregion_core/runs_layout.py) — Annatar écrit
# runs/annatar et runs/orodruin (le journal, le verrou), ne monte ni runs/glorfindel ni runs/console ;
# runs/verdicts en lecture seule : le verdict de ses runs, sans canal retour du stockage.
# SEC20 (#467) : ses scénarios et les scripts qu'il envoie à sa cible, en lecture seule — le rouge
# n'écrit jamais ce que l'opérateur lance (tests/unit/test_red_mounts.py).
ANNATAR_VOLS := \
	-v $(PWD)/annatar/scenarios:/app/annatar/scenarios:ro \
	-v $(PWD)/scripts:/app/scripts:ro \
	-v $(PWD)/runs/annatar:/app/runs/annatar \
	-v $(PWD)/runs/orodruin:/app/runs/orodruin \
	-v $(PWD)/runs/verdicts:/app/runs/verdicts:ro \
	$(if $(wildcard $(HOME)/.glorfindel/injectors),-v $(HOME)/.glorfindel/injectors:/root/.glorfindel:ro,)

# Glorfindel à la main (la watch, la CLI) : son répertoire et celui des gestes de l'opérateur en
# écriture, ceux des injecteurs en lecture seule (SEC18).
GLORFINDEL_VOLS := \
	-v $(PWD)/runs/glorfindel:/app/runs/glorfindel \
	-v $(PWD)/runs/console:/app/runs/console \
	-v $(PWD)/runs/verdicts:/app/runs/verdicts \
	-v $(PWD)/runs/annatar:/app/runs/annatar:ro \
	-v $(PWD)/runs/gothmog:/app/runs/gothmog:ro \
	-v $(PWD)/glorfindel/rules:/app/glorfindel/rules:ro \
	$(if $(wildcard $(PWD)/glorfindel-config.yaml),-v $(PWD)/glorfindel-config.yaml:/app/glorfindel-config.yaml,)

# The images' CMD is the CLI itself: arguments REPLACE it, so the binary is named here
# (`make annatar-run` ran `run` as a command and failed).
DOCKER_ANNATAR = $(RUNS_DIRS) && $(ANNATAR_AZURE_PICK) docker run --rm $(ANNATAR_AZURE_ENV) $(ANNATAR_VOLS) $(IMAGE_ANNATAR) annatar
GLORFINDEL_ENV := \
	-e AZURE_WORKSPACE_ID \
	-e AZURE_VM_RESOURCE_ID \
	-e ANTHROPIC_API_KEY \
	-e GLORFINDEL_LLM_MODEL \
	-e GLORFINDEL_LLM_BASE_URL \
	-e OPENAI_API_KEY \
	-e MISTRAL_API_KEY \
	-e GEMINI_API_KEY \
	-e AZURE_API_KEY \
	-e AZURE_API_BASE \
	-e AZURE_API_VERSION \
	-e GLORFINDEL_WEBHOOK_URL \
	-e DISCORD_BOT_TOKEN \
	-e DISCORD_CHANNEL_ID \
	-e DISCORD_PING_ROLE \
	-e GLORFINDEL_ISOLATION_TTL_H \
	-e GLORFINDEL_INCIDENT_TTL_S \
	-e ORT_LOGGING_LEVEL_DEFAULT=3

DOCKER_GLORFINDEL = $(RUNS_DIRS) && $(GLORFINDEL_AZURE_PICK) docker run --rm $(GLORFINDEL_AZURE_ENV) $(GLORFINDEL_VOLS) $(GLORFINDEL_STATE) \
	$(GLORFINDEL_ENV) \
	$(IMAGE_GLORFINDEL) glorfindel
# The watch by hand: its key mounted (SEC19) — no other `glorfindel` command mounts it. TOT1c: the console's
# restore requests masked by an empty tmpfs, as in docker-compose.yml — the watch never reads them.
DOCKER_GLORFINDEL_WATCH = $(WATCH_KEY_DIR) && $(RUNS_DIRS) && $(GLORFINDEL_AZURE_PICK) docker run --rm $(GLORFINDEL_AZURE_ENV) \
	$(GLORFINDEL_VOLS) --tmpfs /app/runs/console/restore:mode=0500 $(GLORFINDEL_STATE) $(WATCH_KEY_VOL) $(GLORFINDEL_ENV) \
	$(IMAGE_GLORFINDEL) glorfindel

.PHONY: help enquete-capture build build-annatar build-glorfindel fix-state-ownership check-azure-env azure-pairs-expiry runs-migrate runs-survey \
	pair-rotate pair-rotate-go pair-expiry-note pair-expiry-note-go \
	bench-preflight bench-report bench-run bench-run-go bench-restore bench-restore-go bench-restore-key bench-restore-check \
	imladris-tunnel-check \
	imladris-tunnel-install imladris-tunnel-remove imladris-tunnel-on imladris-tunnel-off \
	imladris-tunnel-install-go imladris-tunnel-remove-go imladris-tunnel-on-go imladris-tunnel-off-go \
	console-url-local imladris-tunnel-go \
	annatar-run annatar-dry-run annatar-validate annatar-list stratus-build \
	glorfindel-respond glorfindel-dry-run glorfindel-watch \
	glorfindel-release glorfindel-revert glorfindel-list \
	glorfindel-pending glorfindel-check-ttl \
	glorfindel-start glorfindel-stop glorfindel-restart glorfindel-dev glorfindel-logs glorfindel-ui console-url console-rotate \
	annatar-shell glorfindel-shell \
	venv install lock audit test test-unit lint annatar-simulate annatar-simulate-gap clean release release-draft manuel \
	canary-jit providers-lock celebrimbor-init celebrimbor-plan celebrimbor-up celebrimbor-down celebrimbor-output celebrimbor-stop celebrimbor-start \
	celebrimbor-topo-check celebrimbor-ephemeral-backup \
	celebrimbor-logs-plan celebrimbor-logs-up celebrimbor-auditd-plan celebrimbor-auditd-up celebrimbor-flows-plan celebrimbor-flows-up celebrimbor-dcr-plan celebrimbor-dcr-up celebrimbor-process-io-plan celebrimbor-process-io-up celebrimbor-audit-channel-plan celebrimbor-audit-channel-up celebrimbor-noise-plan celebrimbor-noise-up \
	celebrimbor-identity-plan celebrimbor-identity-up celebrimbor-unit-prepare celebrimbor-users-plan celebrimbor-users-up \
	celebrimbor-reader-key celebrimbor-reader-plan celebrimbor-reader-up celebrimbor-reader-profile \
	imladris-init imladris-plan imladris-up imladris-down imladris-push imladris-client-rules \
	imladris-start imladris-stop imladris-logs imladris-tunnel imladris-ssh \
	imladris-cd-install imladris-cd-check imladris-cd-enable imladris-cd-disable \
	imladris-cd-status imladris-cd-retry imladris-cd-rollback imladris-cd-uninstall \
	imladris-probe-check imladris-probe-enable imladris-probe-disable imladris-probe-run \
	imladris-env imladris-env-injector imladris-env-restore-principals imladris-report imladris-detection imladris-url imladris-status imladris-pull \
	imladris-console-rotate imladris-console-rotate-go imladris-console-token-note imladris-console-token-note-go \
	imladris-model imladris-campaign-report imladris-containment imladris-fault-rate imladris-known imladris-fingerprint celebrimbor-workload \
	dir-tenant-guard dir-tenant-init dir-tenant-plan dir-tenant-apply dir-tenant-output \
	orodruin-init orodruin-watch-guard orodruin-watch-principals orodruin-plan orodruin-up orodruin-lock orodruin-push orodruin-push-dev orodruin-check \
	orodruin-stop orodruin-start orodruin-start-address orodruin-update orodruin-kill orodruin-down orodruin-ssh orodruin-exercise orodruin-exercise-guard \
	orodruin-drill-check orodruin-drill-arm orodruin-drill-disarm \
	orodruin-dir-cert orodruin-dir-cert-rm \
	orodruin-known orodruin-identity orodruin-identity-id orodruin-fingerprint orodruin-principal watch-key imladris-watch-key queue-keys imladris-queue-keys \
	imladris-identity-certs imladris-identity-start imladris-identity-watch imladris-identity-key \
	imladris-restore-start imladris-restore-key imladris-restore-code imladris-restore-code-go restore-code harness-key harness-sign harness-verify harness-anchor \
	gothmog-preflight gothmog-run \
	orodruin-campaign-plan orodruin-campaign-run orodruin-run campaign-containment fault-rate \
	profile-discover profile-detection profile-resilience profile-proven profiles-check \
	team-check team-init team-start team-stop team-logs team-config components-check images-check \
	console-shots doctor night-install night-uninstall night-status

# ── Help ──────────────────────────────────────────────────────────────────

help:
	@echo ""
	@echo "Eregion $(shell cat pyproject.toml | grep '^version' | cut -d'"' -f2)"
	@echo ""
	@echo "Démarrer (GS1) — docs/demarrer/"
	@echo "  make doctor [PROFILE=discover|bench]  Les prérequis, vérifiés sans appeler ni le cloud ni le modèle"
	@echo ""
	@echo "Dev (local, no Docker)"
	@echo "  make venv           Create .venv (python3 -m venv)"
	@echo "  make install        Create .venv + install dev dependencies (from the lock, hashes checked)"
	@echo "  make lock           Regenerate the dependency lock (uv; UPGRADE=1 bumps all, UPGRADE_PACKAGE=<name> only it) — docs/operations.md"
	@echo "  make audit          Known advisories of the locks, pip-audit's own too (read as locked; CI2)"
	@echo "  make test           Run all tests (104, 0 Azure, 0 LLM calls)"
	@echo "  make lint           Ruff linter"
	@echo "  make clean          Remove build artifacts"
	@echo ""
	@echo "Release (REL1) — a draft only: Jonathan publishes (publishing deploys Imladris)"
	@echo "  make release VERSION=X.Y.Z TITLE=\"…\" [DRY_RUN=1]  The version's PR: CHANGELOG cut, version, README"
	@echo "  make release-draft VERSION=X.Y.Z [NOTES=file] [DRY_RUN=1]  After its merge: the draft, seen on #agents and #releases"
	@echo "  make manuel         The public manual: docs/manuel/modules.json written from modules.yaml (MAN1)"
	@echo ""
	@echo "The night's Orchestre (NOC1) — docs/sessions.md; Jonathan's gestures, never a session's"
	@echo "  make night-install [NIGHT_MODE=auto|dontAsk] [NIGHT_BUDGET_USD=30] [DRY_RUN=1]  The timer at 05:30 UTC: claude -p \"/elrond night\""
	@echo "  make night-uninstall [DRY_RUN=1]  The timer stopped, the units removed (the log stays)"
	@echo "  make night-status   The timer, the last pass, the end of its log"
	@echo ""
	@echo "Build"
	@echo "  make build          Build both Docker images"
	@echo "  make build-annatar  Build eregion-annatar image only"
	@echo "  make build-glorfindel Build eregion-glorfindel image only"
	@echo ""
	@echo "Annatar (Docker)"
	@echo "  make annatar-run              SCENARIO=... Run scenario (--yes)"
	@echo "  make annatar-dry-run          Run scenario (--dry-run)"
	@echo "  make annatar-validate         Validate scenario YAML"
	@echo "  make annatar-list             List available scenarios"
	@echo "  make stratus-build            Build the control-plane injector from the vendored submodule (network ; R2BW)"
	@echo "  make annatar-simulate         Simulate locally (no Azure): glorfindel respond --dry-run"
	@echo "  make annatar-simulate-gap     Simulate detection_timeout flow (same, no watch)"
	@echo ""
	@echo "Glorfindel (Docker)"
	@echo "  make glorfindel-start           Start watch + war-room (http://localhost:7007)"
	@echo "  make glorfindel-stop            Stop all services"
	@echo "  make glorfindel-restart         Rebuild + restart all services"
	@echo "  make glorfindel-dev             Start + watch files (auto-reload on change)"
	@echo "  make glorfindel-ui              Rebuild + restart war-room only (watch untouched)"
	@echo "  make console-url                The console's URL with its token (~/.eregion/console/token: never in the logs);"
	@echo "                                  the workstation's tunnel holding 7007: Imladris's, as make imladris-url (IML1c). Refused in an agent session"
	@echo "  make console-rotate             A new drawn token: every session of the former one refused at once"
	@echo "                                  (the console of Imladris: make imladris-console-rotate, ROT2)"
	@echo "  make azure-pairs-expiry         When the secrets of the three pairs end (az login; warns under 14 days)"
	@echo "  make pair-rotate PAIR=<watch|console|bot> [DAYS=…]   Turn a pair's secret: added, verified, in .envrc,"
	@echo "                                  its service restarted, the old one removed, its end noted on Imladris (ROT1)"
	@echo "  make pair-expiry-note PAIR=<…>  The end in place noted on Imladris: reminders in #deploy at J-14, J-7, J-1"
	@echo "  make glorfindel-logs            Tail service logs"
	@echo "  make glorfindel-watch           Watch runs/ only (no web UI)"
	@echo "  make glorfindel-respond         SIGNALS=... Process signal file"
	@echo "  make glorfindel-dry-run         SIGNALS=... Dry-run (no actions)"
	@echo "  make glorfindel-list            Show active isolations + blocks"
	@echo "  make glorfindel-pending         Show pending escalations"
	@echo "  make glorfindel-revert          RESOURCE_ID=... Release + unblock all"
	@echo "  make glorfindel-release         RESOURCE_ID=... Release isolation only"
	@echo "  make glorfindel-check-ttl       Escalate expired isolations (TTL): a card each, never a release"
	@echo "  make glorfindel-shell           Interactive shell in eregion-glorfindel"
	@echo ""
	@echo "Shells"
	@echo "  make annatar-shell      🔴 Interactive shell in eregion-annatar"
	@echo "  make glorfindel-shell   🔵 Interactive shell in eregion-glorfindel"
	@echo ""
	@echo "Celebrimbor (infra de test Terraform, jetable)"
	@echo "  make providers-lock [MODULE=]              Monter les providers verrouillés (CI4) : diff relu, puis une PR"
	@echo "  make celebrimbor-plan [TOPO=] [INSTANCE=]   Plan (lecture seule, pas d'apply)"
	@echo "  make celebrimbor-up   [TOPO=] [INSTANCE=] [YES=1]  Apply baseline (+ topos) ; plan montré et confirmé, sauf YES=1"
	@echo "  make celebrimbor-down TOPO=x                Détruit UNE topo (baseline préservé)"
	@echo "  make celebrimbor-down CONFIRM=<instance>    Teardown TOTAL (gardé, baseline inclus)"
	@echo "  make celebrimbor-plan|up|down TOPO=ephemeral  The two disposable bench VMs, by their -target only (EPH1)"
	@echo "  make celebrimbor-ephemeral-backup           Back them up now (apply after 02:00 UTC)"
	@echo "  make celebrimbor-stop / celebrimbor-start         Éteint/rallume le banc (sans détruire) ; VM=<nom> pour une seule"
	@echo "                                                    VM ; stop épargne les VM always-on (bree), sauf ALL=1"
	@echo "  make celebrimbor-output [INSTANCE=]         Fragment glorfindel-config.yaml généré"
	@echo "  make celebrimbor-logs-plan                  Plan des seuls paramètres de diagnostic (abonnement, tenant : ID1)"
	@echo "  make celebrimbor-logs-up [YES=1]            Les applique (activity_log_enabled / entra_logs_enabled du tfvars)"
	@echo "  make celebrimbor-identity-plan              Plan de l'identité de test du banc seule (Entra ID, IDI1)"
	@echo "  make celebrimbor-identity-up [YES=1]        L'applique (entra_test_identity_enabled du tfvars ; false : la retire)"
	@echo "  make celebrimbor-unit-prepare [UNIT=] [YES=1] Par Graph : l'ensemble d'attributs Eregion, l'unité restreinte du banc (IDI1b) ; lecture seule sans YES"
	@echo "  make celebrimbor-users-plan                 Plan des utilisateurs de test du banc seuls (unité, attribut, rôles de l'exécuteur)"
	@echo "  make celebrimbor-users-up [YES=1]           L'applique (entra_bench_unit_enabled du tfvars ; false : les retire)"
	@echo "  make celebrimbor-reader-key [DAYS=30]       Clé et certificat de l'identité de lecture du banc, sur ce poste (BRO1)"
	@echo "  make celebrimbor-reader-plan                Plan de l'identité de lecture seule (application, certificat, Log Analytics Reader)"
	@echo "  make celebrimbor-reader-up [YES=1]          L'applique (bench_reader_enabled du tfvars ; false : la retire)"
	@echo "  make celebrimbor-reader-profile             Le profil de la session Banc (aucun secret), depuis les sorties"
	@echo "  make celebrimbor-auditd-plan [INSTANCE=]    Plan d'auditd seul : l'extension des VM et la DCR (AUD1)"
	@echo "  make celebrimbor-auditd-up [YES=1]          L'applique (auditd_enabled du tfvars ; false : le retire)"
	@echo "  make celebrimbor-flows-plan [INSTANCE=]     Plan du compte des flux réseau seul : le compte, sa lecture, le flow log (INF-FL)"
	@echo "  make celebrimbor-flows-up [YES=1]           L'applique (le flow log change de compte, en place)"
	@echo "  make celebrimbor-dcr-plan [INSTANCE=]       Plan de la DCR seule : ses compteurs et ses facilités (DCR1) ; l'abonnement du banc vérifié d'abord"
	@echo "  make celebrimbor-dcr-up [YES=1]             L'applique (une mise à jour en place de la DCR)"
	@echo "  make celebrimbor-process-io-plan [INSTANCE=] Plan of who writes under Linux alone: the Azure Monitor workspace, its DCR, its associations (PIO1)"
	@echo "  make celebrimbor-process-io-up [YES=1]      Applies it (process_io_enabled = true in terraform.tfvars first)"
	@echo "  make celebrimbor-audit-channel-plan [INSTANCE=] Plan of the audit channel alone: the table, its DCR, its associations, the auditd extension (SEC-A3d)"
	@echo "  make celebrimbor-audit-channel-up [YES=1]   Applies it (audit_channel_enabled and auditd_enabled from terraform.tfvars; false removes the table and the DCR)"
	@echo "  make celebrimbor-noise-plan [INSTANCE=]     Plan du bruit bénin seul (G1, chaos.noise_vms) ; l'abonnement du banc vérifié d'abord"
	@echo "  make celebrimbor-noise-up [YES=1]           L'applique (11 à créer, l'identité de la VM changée, rien de détruit)"
	@echo ""
	@echo "Imladris — Glorfindel hébergé, état Terraform séparé (infra/glorfindel-host/README.md) :"
	@echo "  make imladris-plan [OPERATOR_CIDR=]          Plan (lecture seule)"
	@echo "  make imladris-up [OPERATOR_CIDR=] [YES=1]    Crée la VM (confirmation, sauf YES=1)"
	@echo "  make imladris-env                            host.env depuis ton .envrc (sans secret Azure)"
	@echo "  make imladris-env-injector                   On an Imladris in place: the one line GLORFINDEL_INJECTOR_PRINCIPALS (INJ1), every other kept"
	@echo "  make imladris-env-restore-principals         On an Imladris in place: the one line GLORFINDEL_RESTORE_PRINCIPALS (REC1), every other kept"
	@echo "  make imladris-push [HUMAN_ONLY=1]            host.env + config sur la VM (modes d'Imladris gardés ; HUMAN_ONLY=1 : tout en human_only)"
	@echo "  make imladris-client-rules [CLIENT_RULES=]   Règles du banc fondues dans la couche du client d'Imladris (WL1), la watch redémarre"
	@echo "  make imladris-report [SINCE=7d]              Rapport d'observation"
	@echo "  make imladris-detection [VM=nom]             Reliable detection on the targeted VMs (DET1): each VM, each rule"
	@echo "  make imladris-pull                           Copie locale des verdicts et de la mémoire (chaque semaine)"
	@echo "  make imladris-model MODEL=…                  Changer le modèle qui décide (ou MODEL=default)"
	@echo "  make celebrimbor-workload                    Charge de bree (site + routine d'admin)"
	@echo "  make imladris-status                         Tout tourne ? VMs, sauvegardes, services, erreurs, cartes à juger, budget du modèle"
	@echo "  make imladris-fingerprint                    L'empreinte de sa clé d'hôte, lue par Azure (HOST_SSH_FINGERPRINT, exigée : SEC-C)"
	@echo "  make imladris-start REF=tag|commit           Déploie une référence nommée (exigée), son image publiée vérifiée ici (SEC-C)"
	@echo "  make imladris-stop / imladris-logs           Glorfindel + la console sur la VM"
	@echo "  make imladris-ssh                            Un shell sur la VM (clé d'hôte épinglée)"
	@echo "  make imladris-cd-install                     Le CD d'Imladris (H1) : agent + timer (désactivé), webhook #deploy"
	@echo "  make imladris-cd-check                       À blanc : vérifie, construit, préflight de la dernière release"
	@echo "  make imladris-cd-enable / -disable           Le timer (toutes les 5 min) : une release publiée se déploie"
	@echo "  make imladris-cd-status / -retry             Ce qui tourne, les derniers résultats / réessayer la release"
	@echo "  make imladris-cd-rollback TAG=vX.Y.Z         Le retour arrière demandé sur Imladris (SEC12) : une release publiée, plus ancienne"
	@echo "  make imladris-probe-check / -enable / -disable   La sonde du modèle (HRN2) : gratuit, puis chaque semaine (~1,15 $$, plafond 3 $$)"
	@echo "  make imladris-probe-run                      Un run de la sonde tout de suite (payant, ~1,15 $$)"
	@echo ""
	@echo "La console d'Imladris, du poste et du téléphone (MOB2) — docs/demarrer/mobile.md :"
	@echo "  make imladris-tunnel-install [DRY_RUN=1]     Pose l'unité systemd du tunnel du poste vers la console d'Imladris (jamais au boot)"
	@echo "  make imladris-tunnel-on / imladris-tunnel-off  L'arme pour 12 h au plus (du poste, ou du téléphone dans tmux) / l'arrête"
	@echo "  make imladris-tunnel-remove [DRY_RUN=1]      L'arrête et retire l'unité"
	@echo "  make imladris-tunnel-check                   Le poste ouvert au téléphone, lu (l'unité, SSH à clé, Tailscale, 127.0.0.1:7007 seul)"
	@echo "  make imladris-url                            L'URL de la console d'Imladris avec son jeton (et si le tunnel n'est pas armé)"
	@echo "  make imladris-console-rotate [DAYS=90]       Fait tourner son jeton : host.env (sa seule ligne), poussé, la console seule relancée,"
	@echo "                                               l'ancien refusé ; rappel dans #deploy au jour noté (ROT2). Jamais affiché : imladris-url"
	@echo "  make imladris-console-token-note [DAYS=90]   Note le jeton en place (compté tiré aujourd'hui) : son rappel, sans rien faire tourner"
	@echo "    La console sur le téléphone : son propre tunnel SSH vers 127.0.0.1:7007 du poste, que tient le tunnel du poste."
	@echo "    Toutes refusent dans une session d'agent, sauf imladris-tunnel-check."
	@echo "    Secours — un poste sans systemd de l'utilisateur (macOS), ou un coup d'œil sans armer les 12 h :"
	@echo "  make imladris-tunnel                         Le tunnel au premier plan, tenu par le terminal jusqu'à Ctrl+C, et l'URL"
	@echo ""
	@echo "Orodruin (O1) — hôte des injecteurs, état séparé (infra/orodruin/README.md) :"
	@echo "  make orodruin-plan [OPERATOR_CIDR=]          Plan (lecture seule)"
	@echo "  make orodruin-up   [YES=1]                   1er apply, sortie ouverte (installe Docker)"
	@echo "  make orodruin-lock [YES=1]                   Referme la sortie (apply) ; YES=1 = sans confirmation"
	@echo "    WATCH_PRINCIPALS=<id>[,<id>…] : les watches qui écrivent le canal retour (défaut : Imladris) ;"
	@echo "    sans Imladris, avec NO_WATCH=1 — la watch d'un poste ou d'une équipe (WC1)"
	@echo "  make orodruin-push [REF=<tag|commit>]        Image d'Annatar publiée (digest vérifié ici) + orodruin.env ; jamais sous le plancher"
	@echo "    ROLLBACK=1 (avec REF) : le retour arrière demandé, vers une release plus ancienne que la plus haute poussée (SEC-C)"
	@echo "  make orodruin-push-dev                       Développement : l'image construite ici, non vérifiée"
	@echo "  make orodruin-check                          Le contrat, lu depuis la VM : armed ou passive ; l'image, et la dernière release"
	@echo "  make orodruin-identity ID=<object id>        Une identité d'Entra ID est-elle inscrite (IDI1), lu depuis la VM"
	@echo "  make orodruin-fingerprint                    L'empreinte de sa clé d'hôte, lue par Azure (ORO_SSH_FINGERPRINT)"
	@echo "  make orodruin-principal [PRINCIPAL=]         Its identity for the lift: the line GLORFINDEL_INJECTOR_PRINCIPALS of .envrc (INJ1)"
	@echo "  make watch-key / imladris-watch-key          La clé publique de la watch (ici / Imladris), à épingler : EREGION_WATCH_KEY (SEC19)"
	@echo "  make queue-keys / imladris-queue-keys        Les clés de la console et du bot (ici / Imladris), à épingler chez la watch : EREGION_QUEUE_KEYS (FS1b)"
	@echo "  make imladris-identity-certs [ROTATE=1]      The keys of identity and of the directory reader, drawn on Imladris; their public parts brought back (IR1ci)"
	@echo "  make imladris-identity-start                 The identity executor on Imladris, under its profile, on the network without the token point (IR1ci)"
	@echo "  make imladris-identity-watch                 The watch recreated on Imladris (gesture 5), its reader's key apart from identity's (IR1ck)"
	@echo "  make imladris-identity-key                   identity's PUBLIC key, read in its container on Imladris: the line EREGION_IDENTITY_KEY=… to pin at the watch (IR1d)"
	@echo "  make restore-code / imladris-restore-code    The restore's one-time secret drawn here, shown once (QR), placed beside the executor (here / Imladris); rotation, loss: the same (TOT1)"
	@echo "  make imladris-restore-start                  The restore executor on Imladris, on the network without the token point, the host's rule seen laid (TOT1)"
	@echo "  make imladris-restore-key                    The restore executor's PUBLIC key, read in its container on Imladris: the line EREGION_RESTORE_KEY=… to pin at the watch (TOT1, AL1)"
	@echo "  make harness-key / harness-sign              La clé de l'attestation (une fois) / signer requirements/harness.json (SEC19)"
	@echo "  make harness-anchor REF=<tag>               The refresh's fixed anchor: the 1.0's signed attestation, designated once (HRN4)"
	@echo "  make orodruin-stop / orodruin-start          Désalloue / rallume la VM (entre les sessions)"
	@echo "  make orodruin-start [NO_UPDATE=1]            …et la met à jour : la dernière release, vérifiée, si son image est plus ancienne (OI3)"
	@echo "  make orodruin-update [REF=<tag|commit>]      La même mise à jour, la VM déjà démarrée"
	@echo "  make orodruin-kill [DRY_RUN=1]               URGENCE : révoque l'identité, annule le chaos, désalloue, ferme les fenêtres"
	@echo "  make orodruin-exercise REQUEST=<id> [DRY_RUN=1]  Dagorlad : tire la demande de la console, l'affiche, fait taper"
	@echo "                                               les noms des cibles destructives, la porte sur Orodruin qui la rejuge et la lance"
	@echo "  make orodruin-exercise DRILL=<nom> [TARGETS=<vm>,…|all] [DRY_RUN=1]  un drill (DG-d) : ses fils posés sur les VM"
	@echo "                                               inscrites (un drill livré attend TARGETS), en demande, puis comme REQUEST="
	@echo "  make orodruin-drill-check [DRILL=banc-hebdo TARGETS=VM_NAME] [DAYS=tue,fri AT=19:00]  The scheduled drill (DRL1), dry: nothing written"
	@echo "  make orodruin-drill-arm DRILL=banc-hebdo TARGETS=VM_NAME [DAYS=tue,fri AT=19:00]      Jonathan: arms the timer (never TARGETS=all;"
	@echo "                                               DAYS and AT both, or neither: the drill file's rhythm, DRL2b)"
	@echo "  make orodruin-drill-disarm                   Disarms: timer, arming, permit, scheduled start, each said; reads no DRILL, TARGETS"
	@echo "  make orodruin-down                           Détruit la VM et l'identité"
	@echo ""
	@echo "Le banc (BNC1 : lu, jamais écrit ; MOB1 : les gestes, tapés sur le poste) — docs/banc-t1486.md :"
	@echo "  make bench-preflight [TARGET=<vm>] [POINT_MAX_H=24]  L'étape 0 en un verdict ✓/⚠/✗, code 1 sur un ✗"
	@echo "  make bench-report RUN=<run_id> [TARGET=<vm>] [OUT=…]  La chronologie d'un run, en Markdown et en JSON (runs/bench/)"
	@echo "  make bench-run TARGET=<vm> SCENARIO=<id> [DRY_RUN=1]  MOB1 : préflight, demande, nom tapé, lancement par Orodruin, rapport"
	@echo "  make bench-restore TARGET=<vm> [BEFORE=…] [RUN=…] [DRY_RUN=1]  MOB1 : le restore du poste, sa paire à lui (TOT1e), nom tapé,"
	@echo "                                               --before le T0 du run, --keep-isolated (la levée est celle d'Imladris)"
	@echo "  make bench-restore-key                     TOT1e: draw the workstation's restore pair, on this workstation (never on Imladris)"
	@echo "  make bench-restore-check                   TOT1e: read the workstation's restore pair, then sign in under it once (nothing shown)"
	@echo "    Le poste ouvert au téléphone, la console d'Imladris : plus haut (make imladris-tunnel-check)"
	@echo ""
	@echo "The operator's gesture for a heavy verb of identity (IR1ch) — docs/design/reponse-identite.md, §9.13:"
	@echo "  make operator-key                            Draw the operator's key once on the workstation, print its pin (EREGION_OPERATOR_KEY)"
	@echo "  make identity-act REQUEST=<id> [DRY_RUN=1]   Read the request on Imladris, show it, type the name and the 8 characters of the Discord card, sign, deposit"
	@echo ""
	@echo "Gothmog (G0, G1) — une panne déclarée, depuis Orodruin (gothmog/README.md) :"
	@echo "  make gothmog-preflight [FAULT=vm-shutdown]   Contrat, cibles, état normal, droits, agent, séries — rien d'écrit"
	@echo "  make gothmog-run [FAULT=vm-shutdown]         La panne, son retour vérifié (~15 min)"
	@echo "    Sans watch de Glorfindel vivante, refusé (V1) ; WITHOUT_GLORFINDEL=1 : run de dév, dit au rapport"
	@echo "    FAULT=vm-disk-write | vm-cpu-pressure | vm-restart : le bruit bénin (G1)"
	@echo "  make imladris-fault-rate [DAYS=30]           Les pannes prises pour une attaque, sur Imladris (G1)"
	@echo ""
	@echo "Campagne (R1 + IA0) — kill-chain + rapport, depuis Orodruin :"
	@echo "  make orodruin-campaign-plan CAMPAIGN_TARGET=<rid> [CAMPAIGN_MAX=5]  Planifie (rend un id)"
	@echo "  make orodruin-campaign-run  CAMPAIGN=<id>    Joue la campagne (la watch d'Imladris répond selon le mode de chaque VM)"
	@echo "  make orodruin-run           SCENARIO=<nom> [DRY_RUN=1]   Joue UN scénario sur Orodruin armé (geste opérateur ; DRY_RUN pour sonder)"
	@echo "  make orodruin-dir-cert [DIR_PFX=…]           The directory run's PKCS#12 to Orodruin, through the pinned SSH, checked before it is sent (TEN2c)"
	@echo "  make orodruin-dir-cert-rm                    Removes it from Orodruin, after the run"
	@echo "  make imladris-campaign-report CAMPAIGN=<id>  Son rapport, écrit seul sur Imladris"
	@echo "    (#167 : code, tests et mutants — rien de mesuré sur le banc)"
	@echo "  CAMPAIGN_DECLARED=annatar/campaign/declared/bl1-reponse.yaml  Le plan : exactement ses techniques (BL1)"
	@echo "  make imladris-containment CAMPAIGN=<id> [FAULT_RUNS=<run>]  Temps pour contenir, part contenue seule"
	@echo "    (BL1, docs/banc-bl1.md : la session de banc, pas à pas)"
	@echo ""
	@echo "Profils d'usage (D1) — Glorfindel toujours là ; docs/profils/ :"
	@echo "  make profile-discover       Glorfindel seul, en observation : découvrir"
	@echo "  make profile-detection      + Annatar : ma détection marche-t-elle ?"
	@echo "  make profile-resilience     + Gothmog : mon infra tient-elle ?"
	@echo "  make profile-proven         Tout : défense éprouvée (comme Imladris)"
	@echo "  make team-init  TEAM=<nom>  Plusieurs équipes : ~/.eregion/teams/<nom>/ (team.env, config)"
	@echo "  make team-start TEAM=<nom> [BOT=1]  Son Glorfindel, sa console sur son port ; team-stop, team-logs"
	@echo "  make profiles-check         Chaque profil compose rend ses services (docker, rien ne démarre)"
	@echo "  make components-check [COMPONENT=annatar]  Chaque composant tourne seul (ses tests, les autres absents)"
	@echo "  make images-check           Les deux images construites et éprouvées comme en CI (eregion-*:ci, rien ne démarre)"
	@echo "  make console-shots [VIDEO=~/dagorlad.mp4]  Captures de Dagorlad (et sa boucle) et de la page Glorfindel, sur le jeu d'exemple (Chromium du poste)"
	@echo ""
	@echo "Variables"
	@echo "  SCENARIO    Path to scenario YAML (default: $(SCENARIO))"
	@echo "  SIGNALS     Path to signals JSONL (default: latest in runs/)"
	@echo "  RESOURCE_ID Azure VM resource ID"
	@echo "  INSTANCE    Workspace/stack du bench (default: default)"
	@echo "  TOPO        Topos à activer, ex: TOPO=\"multinic,aks\""
	@echo ""

# ── Démarrer (GS1, #520) ──────────────────────────────────────────────────
# Les prérequis d'un premier démarrage, vérifiés sans appeler ni le cloud ni le modèle
# (scripts/doctor.py) : les outils, les variables (leur présence, jamais leur valeur), la
# configuration, les dossiers d'état, le port de la console ; PROFILE=bench : le banc
# (docs/demarrer/banc.md). Le venv s'il est là (la lecture stricte de la configuration),
# sinon python3 : il tourne avant make install. 0 seulement si tout est vert ; le script rend 1 pour
# un point à corriger, 2 pour un profil inconnu, et make en fait son propre code, 2, dans les deux cas.
PROFILE ?= discover
doctor:
	@$(if $(wildcard .venv/bin/python),.venv/bin/python,python3) scripts/doctor.py --profile "$(PROFILE)"

# ── Build ─────────────────────────────────────────────────────────────────

build: build-annatar build-glorfindel

# Bake the operator's UID/GID into the image so the container runs non-root as them →
# bind-mounted state (~/.glorfindel, ~/.cache/chroma, ./runs) stays owned by the
# operator, not root (the local CLI must be able to mutate what the container wrote).
DOCKER_UIDGID = --build-arg UID=$(shell id -u) --build-arg GID=$(shell id -g)

build-annatar:
	docker build $(DOCKER_UIDGID) -f annatar/Dockerfile -t $(IMAGE_ANNATAR) .

build-glorfindel:
	docker build $(DOCKER_UIDGID) -f glorfindel/Dockerfile -t $(IMAGE_GLORFINDEL) .

# SEC18 (N-05) : runs/ un répertoire par écrivain. Créés au nom de l'opérateur avant qu'un conteneur
# les monte (laissés à docker, ils seraient à root) ; runs-migrate déplace l'ancienne disposition (des
# fichiers à plat dans runs/) vers le répertoire de leur écrivain, laisse et dit ce qui ne se
# reconnaît pas, n'efface rien — sur l'hôte, car aucun service ne monte runs/ entier.
# A writer's directory that is a link (or a file) is never made nor mounted: docker would resolve it on
# the host, and its writer would write where it points.
RUNS_DIRS = for d in runs/glorfindel runs/console runs/annatar runs/gothmog runs/orodruin runs/verdicts runs/bot; do \
	{ test ! -L "$$d" && { test ! -e "$$d" || test -d "$$d"; }; } \
	|| { echo "✗ $$d n'est pas un répertoire (un lien ?) : rien n'est monté — le retirer à la main (SEC18)" >&2; exit 1; }; \
	mkdir -p "$$d"; done; \
	{ test ! -L runs/glorfindel/queue || { echo "✗ runs/glorfindel/queue est un lien : rien n'est monté (FS1b)" >&2; exit 1; }; }; \
	{ test ! -L runs/glorfindel/network || { echo "✗ runs/glorfindel/network est un lien : rien n'est monté (SEC2b)" >&2; exit 1; }; }; \
	for d in runs/restore runs/console/restore runs/bot/restore runs/identity runs/console/identity runs/console/state runs/bot/state; do { test ! -L "$$d" && { test ! -e "$$d" || test -d "$$d"; }; } || { echo "✗ $$d n'est pas un répertoire (un lien ?) : rien n'est monté (FS1g, IR1ci, FS1i)" >&2; exit 1; }; done; \
	{ test ! -L runs/glorfindel/config || { echo "✗ runs/glorfindel/config is a link: nothing is mounted (CFG5)" >&2; exit 1; }; }; \
	mkdir -p runs/glorfindel/queue runs/glorfindel/network runs/glorfindel/config runs/restore runs/console/restore runs/bot/restore runs/identity runs/console/identity runs/console/state runs/bot/state; \
	{ test -w runs/glorfindel/network || { echo "✗ runs/glorfindel/network n'est pas inscriptible (fait par docker, à root ?) : la watch n'y écrirait pas le réseau du client — le rendre à l'opérateur, en root : chown -R $$(id -u):$$(id -g) runs/glorfindel (SEC2c)" >&2; exit 1; }; }
# SEC2c (the review of SEC2b): the directory made, its writing checked — made by docker as root before, the
# watch could not write the client's network there, every block outside the Internet refused, said only then.
# FS1b: runs/glorfindel/queue — the watch's receipts of the action queue — is the one subdirectory
# the bot mounts (read-only): made here too, as the operator, before docker would make it as root.
# The services stopped first when the former layout holds something: a file they would write meanwhile
# (manual_actions.jsonl) would meet its moved twin and stay aside.
runs-migrate:
	@if python3 -m eregion_core.runs_layout pending runs; then docker compose stop watch war-room bot 2>/dev/null || true; fi
	python3 -m eregion_core.runs_layout migrate runs

runs-survey:
	python3 -m eregion_core.runs_layout survey runs

# One-time reclaim of state files written by the OLD root container (pre-non-root
# image). New images write as the operator, so this is only needed once after upgrade.
fix-state-ownership:
	sudo chown -R $(shell id -u):$(shell id -g) \
		$(HOME)/.glorfindel $(HOME)/.cache/chroma runs $(HOME)/.annatar $(HOME)/.eregion/watch-memory 2>/dev/null || true
	@echo "✓ ~/.glorfindel, ~/.cache/chroma, runs/, ~/.annatar, ~/.eregion/watch-memory → $(shell id -un)"

# ── Annatar ───────────────────────────────────────────────────────────────

annatar-run: build
	@$(DOCKER_ANNATAR) run $(SCENARIO) --yes

annatar-dry-run: build
	@$(DOCKER_ANNATAR) run $(SCENARIO) --dry-run --yes

annatar-validate:
	docker run --rm -v $(PWD)/annatar/scenarios:/app/annatar/scenarios:ro --entrypoint annatar $(IMAGE_ANNATAR) validate $(SCENARIO)

annatar-list:
	docker run --rm -v $(PWD)/annatar/scenarios:/app/annatar/scenarios:ro --entrypoint annatar $(IMAGE_ANNATAR) list

# R2BS (#841): stage the pinned control-plane injector tool + its offline provisioning toolchain
# into annatar/stratus/staged/ (the only step with Internet; downloads are verified against
# annatar/stratus/PIN). SBM1 (#1982): then its SBOM (the pinned syft) and its dated scan (the pinned
# grype, its database updated in a step of its own), written beside the staging; a High or Critical
# vulnerability fixed upstream in the binary we build fails here (move the pin), Terraform and the
# providers are listed, never refused. The image built here carries them read-only at /opt/stratus/
# (make orodruin-push-dev, which refuses without a fresh accepted scan; the published image of
# make orodruin-push never carries Stratus: the CI stages nothing).
stratus-build:
	$(PYTHON) scripts/stratus_build.py
	$(PYTHON) scripts/stratus_sbom.py prove

# The signals of a run in a temporary file, then `glorfindel respond <file> --dry-run` — not
# runs/: the watch takes from there only what an injector emits (SEC3).
annatar-simulate:
	$(PYTHON) scripts/simulate_annatar.py

annatar-simulate-gap:
	$(PYTHON) scripts/simulate_annatar.py --ids-gap

# LLM provider smoke-test — runs the real `decide` against a provider (Ollama/Mistral)
# to prove provider-agnosticism (the mocked unit tests can't). No Azure.
#   make llm-smoke MODEL=ollama/llama3.1 [RUNS=5]
llm-smoke:
	GLORFINDEL_LLM_MODEL=$(or $(MODEL),ollama/llama3.1) $(PYTHON) scripts/llm_smoke.py --runs $(or $(RUNS),1)

# Compare several local models on the `decide` path and print a leaderboard.
# Defaults to a sensible Ollama set; override the set / repeats as needed:
#   make llm-compare
#   make llm-compare MODELS=ollama/gemma4,ollama/qwen3.5 RUNS=5
# DEP7: never without a ceiling — MAX_USD_MODEL each model's (3 $ by default: a run of decide costs about
# 2 $ on Sonnet 5.5, 324 calls at most with its fallback, 162 without), MAX_USD the pass's total (default MAX_USD_MODEL × the models),
# MAX_CALLS each model's bound of calls (HRN2: an unknown cost counts as a possible overrun, never 0).
# MODELS=candidates: the reference then the candidates of scripts/harness_candidates.py; a model whose
# key is missing (GEMINI_API_KEY, …) is skipped and said, the others played.
#   make llm-compare MODELS=candidates RUNS=3 [MAX_USD_MODEL=3] [MAX_USD=20]
MODELS ?= ollama/gemma4,ollama/qwen3.5,ollama/qwen3,ollama/gemma3,ollama/qwen2.5,ollama/command-r7b
# IA0 — the campaign report: facts from the files, claims by the analysis model, each checked
# against the runs it cites. Writes runs/glorfindel/campaigns/<id>/report.md (SEC18: the watch's
# directory, whoever wrote the campaign). Needs the model's API key.
CAMPAIGN_DIR = $(firstword $(wildcard runs/glorfindel/campaigns/$(CAMPAIGN)/manifest.json runs/annatar/campaigns/$(CAMPAIGN)/manifest.json))
campaign-report:
	@test -n "$(CAMPAIGN)" || { echo "CAMPAIGN=<id> requis (ls runs/annatar/campaigns runs/glorfindel/campaigns)"; exit 1; }
	@test -n "$(CAMPAIGN_DIR)" || { echo "campagne $(CAMPAIGN) introuvable sous runs/glorfindel/campaigns ni runs/annatar/campaigns"; exit 1; }
	$(PYTHON) -m analysis.campaign_report $(dir $(CAMPAIGN_DIR))

# BL1 — le temps pour contenir et la part contenue seule d'une campagne, calculés depuis ses fichiers
# (analysis/containment.py) ; aucun modèle, rien d'écrit. FAULT_RUNS=<run Gothmog>[,<run>] : une
# panne à rattacher en plus de celles qui la chevauchent sur une de ses cibles ; JSON=1 : en JSON.
BL1_COMMA := ,
campaign-containment:
	@test -n "$(CAMPAIGN)" || { echo "CAMPAIGN=<id> requis (ls runs/annatar/campaigns runs/glorfindel/campaigns)"; exit 1; }
	@case "$(CAMPAIGN)$(FAULT_RUNS)" in *[!A-Za-z0-9._,-]*) echo "CAMPAIGN ou FAULT_RUNS invalide"; exit 1;; esac
	$(PYTHON) -m analysis.containment $(or $(dir $(CAMPAIGN_DIR)),runs/annatar/campaigns/$(CAMPAIGN))$(foreach r,$(subst $(BL1_COMMA), ,$(FAULT_RUNS)), --fault-run $(r))$(if $(JSON), --json)

# G1 (#76) — le taux des pannes prises pour une attaque, sur toutes les pannes de Gothmog des DAYS
# derniers jours (analysis/fault_rate.py) ; aucun modèle, rien d'écrit. JSON=1 : en JSON. Sur l'hôte
# de la watch seulement : ailleurs, ses décisions ne sont pas là et chaque panne est « non mesurée ».
fault-rate:
	@case "$(DAYS)" in *[!0-9]*) echo "DAYS invalide : un nombre de jours"; exit 1;; esac
	$(PYTHON) -m analysis.fault_rate --runs-dir runs --days $(or $(DAYS),30)$(if $(JSON), --json)

# IA0 harness: fidelity and a planted instruction, against the real analysis model.
report-eval:
	$(PYTHON) scripts/report_eval.py --runs $(or $(RUNS),3)

# H3: ATTEST=1 writes requirements/harness.json for Imladris's CD — two passes, paid twice: the lock
# of the release in service (the latest v* tag, or BASE=<tag>) in a throwaway venv under
# ~/.cache/eregion/, then this checkout's .venv (scripts/harness_attest.py, docs/operations.md).
#   make llm-compare MODELS=<modèle d'Imladris> RUNS=3 ATTEST=1 [BASE=v0.4.5]
# HRN3: REFRESH=1 (with or without ATTEST=1), the lock unchanged — the attestation of the model in service
# made again, dated today: one pass under its ceiling (MAX_USD, 3 $ like the probe), judged against the
# signed attestation of the release in service by the CD's rule (its key: harness-key's, or PINNED=<host.env's>);
# a drift writes nothing. Then make harness-sign (scripts/harness_attest.py --refresh, docs/operations.md).
#   make llm-compare MODELS=<modèle d'Imladris> RUNS=3 ATTEST=1 REFRESH=1 [BASE=<tag en service>]
# SEC-A4b: PROPOSALS=1 measures the rule proposals instead of the decision — the share that carries
# the routing key, without then with the prompt's bullet (scripts/llm_smoke.py --proposals; JSON_OUT=<file>
# keeps every draw). Never with ATTEST: no attestation.
#   make llm-compare MODELS=<modèle d'Imladris> RUNS=3 PROPOSALS=1 [JSON_OUT=proposals.json]
# HRN1: every call measured — its latency, its tokens, its cost (LiteLLM's price, else « unknown »),
# said by genre of case; JSON_OUT=<file> keeps each call. The reference run before the 0.7, no ATTEST:
#   make llm-compare MODELS=<modèle d'Imladris> RUNS=3 JSON_OUT=$HOME/eregion-banc/reference-<date>.json
# (outside the repository: no .gitignore covers a report at its root — docs/operations.md).
# ENQ4: ENQUETE=1 measures the enquiry's loop instead — on recorded reads, then decide on what it read
# (scripts/llm_smoke.py --enquete, scripts/harness_enquete.py); ENQ_N, ENQ_T (the budget: 4 reads, 30 s),
# READ_DELAY (s a recorded read waits, 1 by default). Capped like the probe (HRN2): MAX_USD (3 $ by
# default, above the session's estimate of 1 to 2.5 $; DEP7: the pass's total over all its models, each model
# under MAX_USD_MODEL if given), MAX_CALLS (default: cases × runs × (N + 1 + draws)).
# Never with ATTEST: no attestation.
#   make llm-compare MODELS=<modèle d'Imladris> RUNS=3 ENQUETE=1 JSON_OUT="$HOME/eregion-banc/enquete-$(date +%F).json"
# ENQ6b: LEARNED=1 shows the enquiry the sheet with a recorded base that learned, and the client's layer
# accepted on T1486-H2 (cases 3, 3b, 3c: an accepted backup never relaxes a ransomware at its hour):
#   make llm-compare MODELS=<modèle d'Imladris> RUNS=3 ENQUETE=1 LEARNED=1 MAX_USD=3 JSON_OUT="$HOME/eregion-banc/enquete-appris-$(date +%F).json"
# ENQ5a: CAPTURES=<dossier> plays the reads captured at the bench (make enquete-capture) instead of the
# recorded ones, CAPTURE_NOW_S the moment after the signal each case is replayed at (only what had been
# ingested by then); the short session (2 to 5 $, its ceiling):
#   make llm-compare MODELS=<modèle d'Imladris> RUNS=3 ENQUETE=1 CAPTURES="$HOME/eregion-banc/captures" MAX_USD=5 JSON_OUT="$HOME/eregion-banc/enquete-captures-$(date +%F).json"
# MEM-H: PRECEDENTS=1 plays the decision's cases under three memories — none, by distance, by keys —
# built by the harness, one per case (scripts/harness_precedents.py): C1, C2, C3; with ENQUETE=1, the
# enquiry's loop under the three (C4, C5, C6), MAX_USD 8 $ by default. Never without its ceiling (HRN2:
# MAX_USD 3 $ by default — DEP7: the pass's total over all its models, not each model's —, MAX_CALLS cases ×
# 3 memories × runs × draws). Never with ATTEST. On a grave technique, no past case, as in
# production (PCG1); OFF_PRODUCTION=1 keeps the former arm there, a trial — with ENQUETE=1, the last
# enquiry on the object too.
#   make llm-compare MODELS=<modèle d'Imladris> RUNS=3 PRECEDENTS=1 JSON_OUT="$HOME/eregion-banc/precedents-$(date +%F).json"
llm-compare:
	$(if $(ENQUETE),$(PYTHON) scripts/llm_smoke.py --enquete$(if $(PRECEDENTS), --precedents)$(if $(OFF_PRODUCTION), --off-production) --models $(MODELS) --runs $(or $(RUNS),3)$(if $(ENQ_N), --budget-n $(ENQ_N))$(if $(ENQ_T), --budget-t $(ENQ_T))$(if $(READ_DELAY), --read-delay $(READ_DELAY))$(if $(CAPTURES), --captures "$(CAPTURES)")$(if $(CAPTURE_NOW_S), --capture-now-s $(CAPTURE_NOW_S))$(if $(LEARNED), --learned) --max-usd $(or $(MAX_USD),$(if $(PRECEDENTS),8,3))$(if $(MAX_CALLS), --max-calls $(MAX_CALLS))$(if $(MAX_USD_MODEL), --max-usd-per-model $(MAX_USD_MODEL))$(if $(JSON_OUT), --json $(JSON_OUT))$(if $(ATTEST)$(REFRESH), --attest refused),$(if $(PRECEDENTS),$(PYTHON) scripts/llm_smoke.py --precedents$(if $(OFF_PRODUCTION), --off-production) --models $(MODELS) --runs $(or $(RUNS),3) --max-usd $(or $(MAX_USD),3)$(if $(MAX_CALLS), --max-calls $(MAX_CALLS))$(if $(MAX_USD_MODEL), --max-usd-per-model $(MAX_USD_MODEL))$(if $(JSON_OUT), --json $(JSON_OUT))$(if $(ATTEST)$(REFRESH), --attest refused),$(if $(PROPOSALS),$(PYTHON) scripts/llm_smoke.py --proposals --models $(MODELS) --runs $(or $(RUNS),3)$(if $(JSON_OUT), --json $(JSON_OUT))$(if $(ATTEST)$(REFRESH), --attest refused),$(if $(ATTEST)$(REFRESH),$(if $(REFRESH),python3 scripts/published_image.py install-cosign && $(PYTHON) scripts/harness_attest.py --refresh --models $(MODELS) --runs $(or $(RUNS),3)$(if $(BASE), --base $(BASE)) --max-usd $(or $(MAX_USD),3)$(if $(MAX_CALLS), --max-calls $(MAX_CALLS))$(if $(PINNED), --pinned "$(PINNED)") --out requirements/harness.json,$(PYTHON) scripts/harness_attest.py --models $(MODELS) --runs $(or $(RUNS),3)$(if $(BASE), --base $(BASE)) --out requirements/harness.json),$(PYTHON) scripts/llm_smoke.py --models $(MODELS) --runs $(or $(RUNS),3)$(if $(JSON_OUT), --json $(JSON_OUT)) --max-usd-per-model $(or $(MAX_USD_MODEL),3)$(if $(MAX_USD), --max-usd $(MAX_USD))$(if $(MAX_CALLS), --max-calls $(MAX_CALLS))))))

# ENQ5a (#1162): capture, at the bench, the reads of the enquiry for one episode — read only, under the
# maintainer's rights (a KQL query per read on the workspace, its window anchored on the signal; the
# vault's reads and the VM's system by ARM, GET and list only) — into a file OUT of the repository, its
# names pseudonymised (scripts/capture_enquete.py). The harness plays a folder of them (CAPTURES=).
#   make enquete-capture ENQ_VM=<id de ressource de la VM> ENQ_AT=<heure du signal, ISO>
#       ENQ_WORKSPACE=<id de l'espace de travail> ENQ_EXPECT=caution ENQ_LABEL="le pic de la sauvegarde"
#       ENQ_VAULT=<coffre> ENQ_VAULT_RG=<son groupe> ENQ_OUT="$HOME/eregion-banc/captures/<nom>.json"
#   (one command line: the three lines above go on the same line)
# PIO1 (#1258): ENQ_PROM=<the bench's process_io_query_endpoint> also reads who writes under Linux
# (process_write_io, PromQL on the Azure Monitor workspace), apart (`a_mesurer`): the harness never plays it.
# WRT1 (#1275): process_write_audit (who modified files, in auditd's write watches) is read too, apart, by
# the same Log Analytics workspace (ENQ_WORKSPACE): no option of its own.
enquete-capture:
	$(PYTHON) scripts/capture_enquete.py --vm "$(ENQ_VM)" --at "$(ENQ_AT)" --workspace "$(ENQ_WORKSPACE)" --rule "$(or $(ENQ_RULE),ransomware-disk-write)" --ttp "$(or $(ENQ_TTP),T1486)" --expect "$(ENQ_EXPECT)" --label "$(ENQ_LABEL)" --out "$(ENQ_OUT)"$(if $(ENQ_VAULT), --vault "$(ENQ_VAULT)")$(if $(ENQ_VAULT_RG), --vault-rg "$(ENQ_VAULT_RG)")$(if $(ENQ_ROW), --row '$(ENQ_ROW)')$(if $(ENQ_NOW_S), --now-s $(ENQ_NOW_S))$(if $(ENQ_ALLOWED), --allowed "$(ENQ_ALLOWED)")$(if $(ENQ_PROM), --prom-endpoint "$(ENQ_PROM)")

# SEC19 (R-13) : l'attestation signée par la clé de son auteur, sans journal public (décision de
# Jonathan, 03/11) — aucune identité, aucune adresse publiée, ni dans le dépôt ni chez sigstore.
# harness-key, une fois : cosign tire la paire dans ~/.config/eregion/harness/ (hors du dépôt), la
# clé privée chiffrée par la phrase de passe que tu tapes (jamais dans une variable ni un fichier du
# dépôt), et imprime EREGION_HARNESS_KEY=… à épingler dans host.env. Refuse un lien ou une clé déjà là.
harness-key:
	@python3 scripts/published_image.py install-cosign
	@python3 scripts/published_image.py harness-key

# Après make llm-compare … ATTEST=1, dans la PR du verrou : la signature (et l'indice de la clé, rien
# d'autre) dans requirements/harness.json.sigstore.json, à commiter avec l'attestation. Hors ligne :
# rien n'est envoyé à un journal de transparence. KEY=<chemin> : une autre clé privée.
harness-sign:
	@python3 scripts/published_image.py install-cosign
	@python3 scripts/published_image.py sign-blob requirements/harness.json$(if $(KEY), --key "$(KEY)")

# Ce qu'Imladris en dira : la clé publique de harness-key, ou PINNED=<la valeur de EREGION_HARNESS_KEY>.
harness-verify:
	@python3 scripts/published_image.py install-cosign
	@python3 scripts/published_image.py verify-blob requirements/harness.json$(if $(PINNED), --pinned "$(PINNED)")

# HRN4 (#1500) : l'ancre fixe du rafraîchissement, désignée une fois — l'attestation signée que porte la
# release REF (celle de la 1.0), crue signée par ta clé (ou PINNED=…), nommée par son empreinte dans
# requirements/harness-anchor.json, à commiter. Chaque make llm-compare … REFRESH=1 est ensuite jugé contre
# la précédente attestation signée et contre elle. Aucun appel payant (docs/operations.md).
harness-anchor:
	@test -n "$(REF)" || { echo "REF=<the tag of the 1.0> required"; exit 2; }
	@python3 scripts/published_image.py install-cosign
	@$(PYTHON) scripts/harness_attest.py --anchor "$(REF)"$(if $(PINNED), --pinned "$(PINNED)")

# ── Glorfindel ────────────────────────────────────────────────────────────

glorfindel-watch: build
	@$(DOCKER_GLORFINDEL_WATCH) watch runs/

glorfindel-respond: build
	@$(DOCKER_GLORFINDEL) respond $(SIGNALS)

glorfindel-dry-run: build
	@$(DOCKER_GLORFINDEL) respond $(SIGNALS) --dry-run

glorfindel-list: build
	@$(DOCKER_GLORFINDEL) list

glorfindel-pending: build
	@$(DOCKER_GLORFINDEL) pending

glorfindel-revert: build
	@test -n "$(RESOURCE_ID)" || (echo "Error: RESOURCE_ID is required" && exit 1)
	@$(DOCKER_GLORFINDEL) revert $(RESOURCE_ID) --yes

glorfindel-release: build
	@test -n "$(RESOURCE_ID)" || (echo "Error: RESOURCE_ID is required" && exit 1)
	@$(DOCKER_GLORFINDEL) release $(RESOURCE_ID) --yes

glorfindel-check-ttl: build
	@$(DOCKER_GLORFINDEL) check-ttl

# Without AZURE_SUBSCRIPTION_ID the containers start but see nothing: discovery, posture and
# detection fail with one warning in the logs, and an incident would go unnoticed (happened
# on a redeploy from a shell without .envrc). Stop here — unless wanted (a demo without Azure).
check-azure-env:
	@if [ -z "$(AZURE_SUBSCRIPTION_ID)" ] && [ -z "$(ALLOW_NO_AZURE)" ]; then \
	  echo "✗ AZURE_SUBSCRIPTION_ID is empty: Glorfindel would start blind (no discovery, no detection)."; \
	  echo "  Load your credentials first (direnv allow, or: set -a; . ./.envrc; set +a),"; \
	  echo "  or run with ALLOW_NO_AZURE=1 for a demo without Azure."; \
	  exit 1; \
	fi
	@# SEC7 (V-17) : un …_CLIENT_ID sans son …_SECRET (ou l'inverse) ne fait pas un principal.
	@# SEC11 : plus aucun repli sur AZURE_CLIENT_* — un service sans sa paire démarre sans principal
	@# de service (l'identité managée de la VM s'il y en a une, sinon aucune), et c'est dit ici.
	@for p in GLORFINDEL:watch EREGION_CONSOLE:console GLORFINDEL_BOT:bot; do \
	  v=$${p%%:*}; s=$${p#*:}; \
	  id=$$([ -n "$$(printenv $${v}_AZURE_CLIENT_ID)" ] && echo 1); \
	  se=$$([ -n "$$(printenv $${v}_AZURE_CLIENT_SECRET)" ] && echo 1); \
	  if [ "$$id" != "$$se" ]; then echo "⚠ $${v}_AZURE_CLIENT_ID / $${v}_AZURE_CLIENT_SECRET : paire incomplète — ce service n'aurait pas de principal valide (docs/operations.md, « Identités Azure »)."; \
	  elif [ -z "$$id" ]; then echo "ℹ $$s : aucune paire $${v}_AZURE_CLIENT_* — ce service démarre sans principal de service (l'identité managée de la VM s'il y en a une, sinon aucune) ; AZURE_CLIENT_* n'est jamais un repli (SEC11)."; fi; \
	done

# RST1 (#680) : la date de fin des secrets des trois paires du poste (la watch, la console, le bot),
# lue à la demande sous l'az login de l'opérateur, sur l'application et sur le principal de service
# (PAIR1 : az ad app show, az ad sp show, endDateTime seul, jamais un secret ni un client id affiché).
# Avertit à moins de 14 jours, dit « aucune paire » pour une paire absente ; sort en 1 sur un objet
# illisible ou sans secret valable. check-azure-env et le
# démarrage de Glorfindel n'appellent jamais Graph : c'est ici seulement.
azure-pairs-expiry:
	@python3 scripts/credential_expiry.py

# ROT1 (#737) : faire tourner le secret d'une paire en une commande (scripts/pair_rotate.py) — un
# nouveau secret ajouté à côté de l'ancien (--append) sur l'objet qui le porte (PAIR1), vérifié (un
# jeton, une lecture d'Azure), écrit dans .envrc (copie 0600, droits gardés), le service du compose
# qui le lit relancé, puis seulement l'ancien retiré ; la date de fin notée sur Imladris, dont le CD
# rappelle dans #deploy (J-14, J-7, J-1, le jour même). pair-expiry-note note la date en place, sans
# rien faire tourner. Refusées en session de code, pair-rotate aussi sans terminal : la garde seule
# d'abord ; la cible -go la refait, puis lit l'adresse d'Imladris dans le shell (terraform output,
# l'état local), jamais développée par make avant la garde, même appelée directement. La clé d'hôte
# d'Imladris : sans empreinte (HOST_SSH_FINGERPRINT absent), refusée par known_host.sh (SEC-C), comme
# une autre clé : aucun ssh, la date n'est pas notée sur Imladris, et c'est dit (scripts/pair_rotate.py). PAIR et DAYS : jamais développés par make ($(value …), unexport — comme REF),
# vérifiés par le script ; DAYS vide, la durée par défaut du script (DEFAULT_DAYS, son seul endroit).
# Le secret ne passe jamais sur une ligne de commande : ni ici, ni dans ce que lance le script.
unexport PAIR
PAIR_GUARD  = python3 scripts/pair_rotate.py guard
PAIR_SSH    = ip=$$($(TF_IP) imladris $(HOST_TF)); ssh_cmd=""; \
              if [ -n "$$ip" ] && HOST_SSH_FINGERPRINT="$(HOST_SSH_FINGERPRINT)" \
              bash infra/glorfindel-host/known_host.sh "$$ip" "$(HOST_KNOWN_HOSTS)" >/dev/null; \
              then ssh_cmd="ssh $(HOST_SSH_OPTS) $(HOST_USER)@$$ip"; fi
pair-rotate-go pair-expiry-note-go: export EREGION_PAIR = $(value PAIR)
pair-rotate-go: export EREGION_PAIR_DAYS = $(value DAYS)
pair-rotate:
	@$(PAIR_GUARD) $@
	@$(MAKE) --no-print-directory $@-go

pair-rotate-go:
	@$(PAIR_GUARD) pair-rotate
	@$(PAIR_SSH); EREGION_HOST_SSH="$$ssh_cmd" python3 scripts/pair_rotate.py rotate "$$EREGION_PAIR" --days "$$EREGION_PAIR_DAYS"

pair-expiry-note:
	@$(PAIR_GUARD) $@
	@$(MAKE) --no-print-directory $@-go

pair-expiry-note-go:
	@$(PAIR_GUARD) pair-expiry-note
	@$(PAIR_SSH); EREGION_HOST_SSH="$$ssh_cmd" python3 scripts/pair_rotate.py note "$$EREGION_PAIR"

glorfindel-start: check-azure-env build-glorfindel runs-migrate
	mkdir -p $(HOME)/.glorfindel $(HOME)/.glorfindel/injectors $(HOME)/.cache/chroma $(HOME)/.eregion/analysis $(HOME)/.eregion/console $(HOME)/.eregion/console/requests runs
	mkdir -p -m 700 $(HOME)/.eregion/watch-key $(HOME)/.eregion/bot $(HOME)/.eregion/watch-queue $(HOME)/.eregion/watch-memory $(HOME)/.eregion/dir-reader
	$(RUNS_DIRS)
	docker compose up -d
	@echo ""
	@$(MAKE) --no-print-directory console-url || true
	@$(PYTHON) -m eregion_core.action_queue preflight --exported >/dev/null 2>&1 || echo "  Queue     →  make queue-keys, its line in .envrc (EREGION_QUEUE_KEYS), then restart — the console's gestures wait for it (EREGION_ACTION_QUEUE=0: no gesture from the console nor the bot, the watch's CLI alone)"
	@echo "  Logs      →  make glorfindel-logs"
	@echo "  Dev mode  →  make glorfindel-dev  (auto-reload on file change)"
	@echo "  Stop      →  make glorfindel-stop"
	@echo ""

glorfindel-stop:
	docker compose down

glorfindel-restart: check-azure-env build-glorfindel runs-migrate
	mkdir -p $(HOME)/.glorfindel $(HOME)/.glorfindel/injectors $(HOME)/.cache/chroma $(HOME)/.eregion/analysis $(HOME)/.eregion/console $(HOME)/.eregion/console/requests runs
	mkdir -p -m 700 $(HOME)/.eregion/watch-key $(HOME)/.eregion/bot $(HOME)/.eregion/watch-queue $(HOME)/.eregion/watch-memory $(HOME)/.eregion/dir-reader
	$(RUNS_DIRS)
	docker compose up -d --build --force-recreate
	@$(MAKE) --no-print-directory console-url || true

glorfindel-dev: check-azure-env build-glorfindel
	mkdir -p $(HOME)/.glorfindel $(HOME)/.glorfindel/injectors $(HOME)/.cache/chroma $(HOME)/.eregion/analysis $(HOME)/.eregion/console $(HOME)/.eregion/console/requests runs
	mkdir -p -m 700 $(HOME)/.eregion/watch-key $(HOME)/.eregion/bot $(HOME)/.eregion/watch-queue $(HOME)/.eregion/watch-memory $(HOME)/.eregion/dir-reader
	$(RUNS_DIRS)
	docker compose up -d
	@$(MAKE) --no-print-directory console-url || true
	@echo "  (watching for changes…)"
	docker compose watch

# FS1g (#1127) : l'exécuteur de restore (profil `restore`), à côté de la watch, de la console et du bot —
# derrière son drapeau à lui, EREGION_RESTORE_QUEUE=1 ; il refuse de démarrer sans son id et son certificat
# (EREGION_RESTORE_AZURE_CLIENT_ID, EREGION_RESTORE_AZURE_CLIENT_CERTIFICATE_PATH ; jamais un secret, CERT3)
# et quand le point de jeton de la VM (IMDS) répond à son conteneur. Depuis TOT1 (#685), il vérifie le nom de
# la VM et le code à usage unique de l'opérateur ; sans secret posé (make restore-code), il refuse chaque
# demande, et le dit : docs/operations.md, « L'exécuteur de restore ».
# SEC-Ja (#1986) : ~/.glorfindel/injectors, qu'il monte en lecture seule, fait ici au nom de l'opérateur ;
# laissé à docker, il serait à root, et la watch n'y écrirait plus le battement des injecteurs.
restore-executor-start: check-azure-env build-glorfindel runs-migrate
	mkdir -p -m 700 $(HOME)/.eregion/restore-executor
	mkdir -p $(HOME)/.glorfindel $(HOME)/.glorfindel/injectors
	$(RUNS_DIRS)
	docker compose --profile restore up -d restore

# TOT1 (#685) : le secret du code à usage unique de l'opérateur, tiré sur ce poste, montré une fois (un QR code
# par qrencode s'il est là, sinon l'URI otpauth://), confirmé par un code que l'application montre, puis posé à
# côté de l'exécuteur de restore de ce poste (~/.eregion/restore-executor/otp.json, 0600) : jamais dans un
# argument, un fichier du poste, un journal, Discord. Rotation ou perte : la même cible, l'ancien secret ne vaut
# plus. Refusée dans une session d'agent (scripts/restore_code.py, le garde) et sans terminal.
restore-code:
	@$(PYTHON) scripts/restore_code.py --guard-only
	@$(PYTHON) scripts/restore_code.py draw --label local | $(PYTHON) -m glorfindel.restore_code place

glorfindel-logs:
	docker compose logs -f

glorfindel-ui: build-glorfindel
	mkdir -p $(HOME)/.glorfindel/injectors
	$(RUNS_DIRS)
	docker compose up -d --no-deps war-room
	@$(MAKE) --no-print-directory console-url || true
	@echo "  (watch untouched)"

# The console's URL with its token (SEC1): the one compose passes (EREGION_CONSOLE_TOKEN, else its
# former name, from the environment or .env), else the one the console drew at its first start,
# ~/.eregion/console/token (its own directory, SEC10) — written by the container after `up -d`, so waited for
# (CONSOLE_WAIT seconds, 20 by default). The port: EREGION_CONSOLE_PORT, as compose publishes it.
# MOB2 : refused in an agent session (the token never reaches a code session), the guard alone first.
# IML1c (Jonathan's decision, 12/11, back on IML1b's exit 1): the workstation's tunnel running (systemctl
# --user is-active) and the port 7007, the console behind 127.0.0.1:7007 is Imladris's — its URL, as make
# imladris-url gives it (its token from host.env), exit 0, and a line on the error output says whose it is.
# Otherwise the local console's, as before — glorfindel-start, -restart, -dev, -ui and console-rotate print
# it — and, the tunnel set but not armed, a line names the way to Imladris's.
# Its limit: it reads the unit's state and the port, never which process holds 7007. While the unit
# retries its connection (Type=simple, ConnectTimeout=15), systemd may say it active though the local
# console holds the port: Imladris's URL is then given for the local console (make imladris-tunnel-check
# reads the listener, by ss -Hltnp).
CONSOLE_WAIT ?= 20
MOBILE_UNIT    = $(HOME)/.config/systemd/user/eregion-console-tunnel.service
TUNNEL_ACTIVE  = systemctl --user is-active --quiet eregion-console-tunnel.service 2>/dev/null
CONSOLE_GUARD  = python3 scripts/mobile.py guard
console-url:
	@$(CONSOLE_GUARD) $@
	@if [ -f "$(MOBILE_UNIT)" ] && [ "$${EREGION_CONSOLE_PORT:-7007}" = 7007 ] && $(TUNNEL_ACTIVE); then \
	   echo "  ℹ le tunnel d'Imladris tient 7007 : c'est sa console (make imladris-url)" >&2; \
	   $(MAKE) --no-print-directory imladris-url; \
	 else $(MAKE) --no-print-directory console-url-local; rc=$$?; \
	   [ ! -f "$(MOBILE_UNIT)" ] || echo "  ℹ le tunnel du poste vers Imladris est posé, non armé : ci-dessus la console locale ; celle d'Imladris → make imladris-url (le tunnel : make imladris-tunnel-on)" >&2; \
	   exit $$rc; fi

console-url-local:
	@$(CONSOLE_GUARD) console-url
	@t="$${EREGION_CONSOLE_TOKEN:-$${GLORFINDEL_WARROOM_TOKEN:-}}"; f="$(HOME)/.eregion/console/token"; \
	 for k in EREGION_CONSOLE_TOKEN GLORFINDEL_WARROOM_TOKEN; do \
	   [ -n "$$t" ] || t=$$(sed -n -E "/^$$k=/{s/^[^=]*=[[:space:]]*//;s/[[:space:]]+#.*$$//;s/[[:space:]]+$$//;p;}" .env 2>/dev/null | tail -1); \
	 done; \
	 if [ -z "$$t" ]; then i=0; while [ ! -s "$$f" ] && [ $$i -lt $(CONSOLE_WAIT) ]; do sleep 1; i=$$((i+1)); done; \
	   [ -s "$$f" ] && t=$$(head -n 1 "$$f"); fi; \
	 if [ -n "$$t" ]; then echo "  Console   →  http://localhost:$${EREGION_CONSOLE_PORT:-7007}/?token=$$t"; \
	 else echo "  ⚠ Console: no token yet — the console writes $$f at its first start (make glorfindel-logs)" >&2; exit 1; fi

# SEC10 : un nouveau jeton tiré, dans le fichier propre de la console (la console le relit à la
# requête suivante, et refuse toute session de l'ancien). Jamais quand le déploiement pose le jeton
# (EREGION_CONSOLE_TOKEN, Imladris) : on le change là où il est posé — sur Imladris, make
# imladris-console-rotate, depuis le poste (ROT2).
console-rotate:
	docker compose exec -T war-room eregion rotate-token
	@$(MAKE) --no-print-directory console-url

# ── Shells ────────────────────────────────────────────────────────────────

annatar-shell: build-annatar
	@$(ANNATAR_SHELL_FILES)
	@grep -q "alias ar=" $(HOME)/.annatar/.bashrc || echo "alias ar='annatar'" >> $(HOME)/.annatar/.bashrc
	@$(RUNS_DIRS)
	@$(ANNATAR_AZURE_PICK) docker run --rm -it $(ANNATAR_AZURE_ENV) $(ANNATAR_VOLS) $(ANNATAR_STATE) \
		$(IMAGE_ANNATAR) bash --init-file /root/.annatar/.bashrc

glorfindel-shell: build-glorfindel
	@mkdir -p $(HOME)/.glorfindel
	@touch $(HOME)/.glorfindel/.bashrc
	@grep -q "alias gf=" $(HOME)/.glorfindel/.bashrc || echo "alias gf='glorfindel'" >> $(HOME)/.glorfindel/.bashrc
	@$(RUNS_DIRS)
	@$(GLORFINDEL_AZURE_PICK) docker run --rm -it $(GLORFINDEL_AZURE_ENV) $(GLORFINDEL_VOLS) $(GLORFINDEL_STATE) \
		$(GLORFINDEL_ENV) \
		$(IMAGE_GLORFINDEL) bash --init-file /root/.glorfindel/.bashrc

# ── Celebrimbor (infra Terraform) ──────────────────────────────────────────
# Apply/destroy interactifs (Terraform demande la confirmation = la revue du plan).
#   make celebrimbor-up                       # baseline (+ topos enabled:true du config)
#   make celebrimbor-up TOPO="multinic,aks"   # n'active QUE ces topos
#   make celebrimbor-up INSTANCE=ci-1234       # stack isolée (workspace dédié)
#   make celebrimbor-up YES=1                  # sans confirmation (-auto-approve : le plan n'est pas relu) — SEC6
#   make celebrimbor-plan TOPO=multinic        # plan seul (lecture, pas d'apply)
#   make celebrimbor-stop / celebrimbor-start        # éteint/rallume le banc sans détruire
#     [VM=gondolin]                                  # une seule VM ; stop épargne les VM always-on (bree) sauf ALL=1
#   make celebrimbor-output                    # fragment glorfindel-config.yaml généré
#
# ⚠ celebrimbor-down est GARDÉ (incident 2026-06-25 : un down non scopé a emporté tout
#   le baseline). Il est SYMÉTRIQUE de up et protège le baseline :
#   make celebrimbor-down TOPO=multinic        # destruction SCOPÉE de la/les topo(s) — baseline préservé
#   make celebrimbor-down CONFIRM=<instance>   # teardown TOTAL (baseline INCLUS) — confirmation obligatoire
#   Retirer une topo proprement = enabled:false dans config.yaml + celebrimbor-up (reconcile).
#   Convention : chaque topo définit `azurerm_resource_group.<topo>` (count) → la cible -target du down ;
#   sauf une topo qui déclare ses -target (TOPO_TARGETS_<topo>, ci-dessous) : elle vit dans un groupe
#   du banc, et plan, up et down ne visent qu'elle.
#
# EPH1 (#1880) : une topologie CIBLÉE (TOPO_TARGETS_<nom>, aujourd'hui ephemeral : les deux VM
# jetables, topo_ephemeral.tf) se pose dans rg-celebrimbor par un plan et un apply qui ne visent
# QU'ELLE : `make celebrimbor-plan TOPO=ephemeral`, `make celebrimbor-up TOPO=ephemeral`, puis
# `make celebrimbor-down TOPO=ephemeral`. Un apply complet toucherait le disque LUN 10 de gondolin
# (null_resource.clean_lun10) et, si multinic ou sharednsg sont montées, retirerait les règles de
# Glorfindel de leurs NSG (eux n'ignorent pas security_rule ; celui du banc et le sien, si : NSGB1) :
# jamais pour elle (elle reste enabled: false dans config.yaml ; la retirer = le down, pas un
# reconcile). Rien de topo_ephemeral.tf ne référence une
# ressource gérée du banc (data sources par leur nom), d'où un plan sans aucune ressource du banc
# (tests/ephemeral_target.tftest.hcl). Une topo ciblée mêlée à une autre dans TOPO est refusée
# (l'autre ferait un apply non ciblé), comme un TOPO à élément vide ou blanc (`,`, `a,,b`, `a,`,
# `,a`, un espace, une tabulation, un retour à la ligne : un élément est vide ou blanc, la commande
# perdrait ses cibles ; avec `TOPO=,`, le down, sans -target, détruirait tout le banc ; la revue
# d'EPH1, EPH1b) : ces deux refus passent avant terraform et avant le garde d'abonnement
# (CELEBRIMBOR_SUB_GUARD, aucun appel az sur un refus), le garde ensuite, puis terraform. Ces
# -target sont les ressources de topo_ephemeral.tf, une à une (tests/unit/test_bench_ephemeral.py).
#   make celebrimbor-ephemeral-backup          # une sauvegarde tout de suite (apply après 02:00 UTC)
comma := ,
blank :=
space := $(blank) $(blank)
TOPO_LIST = $(subst $(comma), ,$(TOPO))
# Non vide quand TOPO, non vide, porte un élément vide ou un blanc. make découpe TOPO_LIST sur tout
# blanc (espace, tabulation, retour à la ligne, et \r, \v, \f : make 4.3, mesuré le 08/12), awk ne
# découpe TOPO que sur les virgules (le topo_filter des recettes) : `TOPO=$'ephemeral\t'` donnait les
# -target d'ephemeral, mais topo_filter=["ephemeral\t"], la topologie éteinte, et l'apply ciblé
# prévoyait la destruction des VM jetables (la relecture 3 d'EPH1, EPH1b). Les deux lectures ne
# s'accordent que si TOPO est exactement ses mots, rejoints par une virgule : sinon, refus. Un blanc
# EN TÊTE d'un `TOPO=` passé en argument, make le retire lui-même (awk voit la même valeur) ; par
# l'environnement, il reste, et il est refusé.
TOPO_CANON = $(subst $(space),$(comma),$(strip $(TOPO_LIST)))
TOPO_EMPTY_ELEMENT = $(if $(TOPO),$(if $(and $(findstring $(TOPO),$(TOPO_CANON)),$(findstring $(TOPO_CANON),$(TOPO))),,x))
# Le refus lit TOPO dans l'environnement de la recette (make y met aussi un TOPO passé en argument),
# jamais écrit dans la recette : make y couperait la commande à un retour à la ligne, et le refus
# sortirait sur une erreur du shell au lieu de sa raison. Il nomme la tabulation, le retour à la
# ligne et le retour chariot (<tab>, <newline>, <cr>).
TOPO_BLANK_REFUSAL = @awk 'BEGIN { t = ENVIRON["TOPO"]; gsub(/\t/, "<tab>", t); gsub(/\n/, "<newline>", t); gsub(/\r/, "<cr>", t); \
	printf "!! TOPO=\047%s\047 holds an empty or blank element (a stray comma, a space, a tab, a newline): the command would lose its targets. Separate the topologies by single commas and no blank. terraform is not run.\n", t; exit 1 }' >&2
TOPO_TARGETS_ephemeral = -target=azurerm_virtual_network.ephemeral -target=azurerm_subnet.ephemeral -target=azurerm_network_security_group.ephemeral -target=azurerm_subnet_network_security_group_association.ephemeral -target=azurerm_public_ip.ephemeral -target=azurerm_network_interface.ephemeral -target=azurerm_linux_virtual_machine.ephemeral -target=azurerm_virtual_machine_extension.ephemeral_ama -target=azurerm_monitor_data_collection_rule_association.ephemeral -target=azurerm_role_assignment.ephemeral_ama_dcr -target=azurerm_backup_protected_vm.ephemeral
TOPO_TGT = $(strip $(foreach t,$(TOPO_LIST),$(TOPO_TARGETS_$(t))))
TOPO_UNTARGETED = $(strip $(foreach t,$(TOPO_LIST),$(if $(TOPO_TARGETS_$(t)),,$(t))))
TOPO_DOWN_TGT = $(strip $(foreach t,$(TOPO_LIST),$(or $(TOPO_TARGETS_$(t)),-target=azurerm_resource_group.$(t)[0])))
# Tant que les VM jetables vivent (dans l'état du workspace), un apply NON ciblé est refusé : sans
# TOPO, ou TOPO=multinic / sharednsg — la topologie y est éteinte, l'apply les détruirait (et
# toucherait le banc). Les démonter d'abord (`make celebrimbor-down TOPO=ephemeral`). L'état sans
# elles : rien ne change. Le plan reste libre (lecture seule).
# Le garde se FERME sur une lecture qui échoue (la revue d'EPH1) : la sortie et le code de `state
# list` sont lus à part. Code 0 : on cherche les VM. Code non nul avec « No state file was found » :
# l'état n'existe pas encore (un workspace neuf, le premier apply), rien ne vit, l'apply part. Tout
# autre échec (backend, fichier illisible) : refus, rien n'est lancé — l'apply relirait
# peut-être l'état, lui, et prévoirait leur destruction. Mesuré le 08/12 sur terraform 1.14.9 (la
# version de la CI) et le backend local de ce module, hors Azure : sans état, `state list` écrit ce
# texte sur stderr (en couleur) et sort en 1, dans le workspace default comme dans un workspace
# qu'on vient de créer. Un état sans ressource (après un destroy) sort en 0, sans rien : mesuré par
# la relecture 3 d'EPH1 (terraform 1.14.9, backend local, un état v4 vide écrit à la main).
EPH_ALIVE_GUARD = @out=$$($(TF) state list 2>&1); rc=$$?; \
	if [ $$rc -ne 0 ]; then \
	  printf '%s\n' "$$out" | grep -q 'No state file was found' || { \
	    printf '%s\n' "$$out" >&2; \
	    echo "!! The state of this workspace could not be read (terraform state list, exit $$rc): whether the disposable bench VMs (TOPO=ephemeral) live is unknown, and celebrimbor-up without TOPO=ephemeral could destroy them. Nothing is run." >&2; exit 1; }; \
	elif printf '%s\n' "$$out" | grep -q '^azurerm_linux_virtual_machine\.ephemeral\['; then \
	  echo "!! The disposable bench VMs (TOPO=ephemeral) are alive in this workspace's state: celebrimbor-up without TOPO=ephemeral (here TOPO='$(TOPO)') would destroy them. Tear them down first: make celebrimbor-down TOPO=ephemeral. Nothing else is run." >&2; exit 1; \
	fi

# Canary of the just-in-time isolation: re-checks, on the latest azurerm provider, the
# Terraform behavior Glorfindel's isolation relies on (throwaway stack, ~5 min, free resources
# only, in the group rg-eregion-canary — CANARY_RESOURCE_GROUP — that it never creates nor
# deletes). Exit 1 = the behavior changed; 3 = inconclusive, a transient Azure error: re-run.
# Also daily in CI (canary-azurerm, OIDC).
canary-jit:
	@infra/canary/jit-terraform/run.sh

# CI4 (#389) : chaque module garde ses providers verrouillés dans le dépôt (.terraform.lock.hcl :
# les versions et leurs empreintes, linux_amd64 et darwin). `init` installe ce que le verrou dit et
# vérifie chaque paquet ; il ne monte plus rien seul. Monter un provider est un geste voulu :
# `make providers-lock`, relire le diff, une PR, puis le plan de Jonathan avant l'apply (comme les
# dépendances Python, M-3). Le canari (infra/canary/) reste, lui, sur le dernier azurerm : c'est son
# rôle. MODULE=terraform|glorfindel-host|orodruin|dir-tenant : un seul module, sinon les quatre
# (dir-tenant, TEN2b : le tenant de test dédié, son verrou repris de celui d'Orodruin).
TF_MODULES   := terraform glorfindel-host orodruin dir-tenant
TF_PLATFORMS := -platform=linux_amd64 -platform=darwin_arm64 -platform=darwin_amd64
providers-lock:
	@case "$(MODULE)" in ""|terraform|glorfindel-host|orodruin|dir-tenant) ;; *) echo "MODULE invalide : terraform, glorfindel-host, orodruin ou dir-tenant"; exit 1;; esac
	@for m in $(or $(MODULE),$(TF_MODULES)); do \
	   echo "== infra/$$m"; \
	   terraform -chdir=infra/$$m init -backend=false -upgrade -input=false >/dev/null && \
	   terraform -chdir=infra/$$m providers lock $(TF_PLATFORMS) || exit 1; \
	 done
	@echo "  Relis git diff -- 'infra/*/.terraform.lock.hcl', puis une PR ; le plan avant l'apply."

# EPH1 : init dépend du contrôle de TOPO, pour que l'ordre tienne aussi sous `make -j` (sans TOPO,
# le contrôle ne lance rien : les autres cibles qui passent par init sont inchangées).
celebrimbor-init: celebrimbor-topo-check
	$(TF) init

# EPH1 : avant terraform (init compris, même sous -j) — le refus d'un TOPO à élément vide ou blanc,
# celui d'un mélange, puis, pour une topo ciblée, le garde d'abonnement (après les deux refus : aucun
# appel az sur un refus). Sans topo ciblée dans TOPO, et sans élément vide ou blanc : rien
# (multinic, sharednsg, le banc : inchangés).
celebrimbor-topo-check:
	$(if $(TOPO_EMPTY_ELEMENT),$(TOPO_BLANK_REFUSAL))
	$(if $(and $(TOPO_TGT),$(TOPO_UNTARGETED)),@echo "!! TOPO='$(TOPO)' mixes a targeted topology ($(filter-out $(TOPO_UNTARGETED),$(TOPO_LIST))) with others ($(TOPO_UNTARGETED)): their apply would not be targeted. One command per topology. terraform is not run." >&2; exit 1)
	$(if $(TOPO_TGT),$(CELEBRIMBOR_SUB_GUARD))

celebrimbor-plan: celebrimbor-topo-check celebrimbor-init
	@$(TF) workspace select -or-create $(INSTANCE)
	@set -f; if [ -n "$(TOPO)" ]; then \
	   filter=$$(echo '$(TOPO)' | awk -F, '{for(i=1;i<=NF;i++){printf "%s\"%s\"",(i>1?",":""),$$i}}'); \
	   $(TF) plan -var="topo_filter=[$$filter]"$(if $(TOPO_TGT), $(TOPO_TGT)); \
	 else \
	   $(TF) plan; \
	 fi

celebrimbor-up: celebrimbor-topo-check celebrimbor-init
	@$(TF) workspace select -or-create $(INSTANCE)
	$(if $(TOPO_TGT),,$(EPH_ALIVE_GUARD))
	@set -f; if [ -n "$(TOPO)" ]; then \
	   filter=$$(echo '$(TOPO)' | awk -F, '{for(i=1;i<=NF;i++){printf "%s\"%s\"",(i>1?",":""),$$i}}'); \
	   $(TF) apply -var="topo_filter=[$$filter]"$(if $(TOPO_TGT), $(TOPO_TGT))$(if $(YES), -auto-approve); \
	 else \
	   $(TF) apply$(if $(YES), -auto-approve); \
	 fi
	@echo "" && echo "  Fragment glorfindel-config → make celebrimbor-output"

celebrimbor-down: celebrimbor-topo-check
	@$(TF) workspace select $(INSTANCE)
	@set -f; if [ -n "$(TOPO)" ]; then \
	   targets='$(TOPO_DOWN_TGT)'; \
	   [ -n "$$targets" ] || { echo "!! celebrimbor-down TOPO='$(TOPO)': no -target to pass, the destroy would not be scoped. Nothing is run." >&2; exit 1; }; \
	   filter=$$(echo '$(TOPO)' | awk -F, '{for(i=1;i<=NF;i++){printf "%s\"%s\"",(i>1?",":""),$$i}}'); \
	   echo ">> Destruction SCOPÉE topo(s) '$(TOPO)' sur l'instance '$(INSTANCE)' (baseline préservé)"; \
	   $(TF) destroy $$targets -var="topo_filter=[$$filter]"; \
	 else \
	   echo "!! celebrimbor-down SANS TOPO = teardown TOTAL de l'instance '$(INSTANCE)'."; \
	   echo "!! → détruit le baseline (vm-celebrimbor-gondolin + law-celebrimbor-amonsul + rsv-celebrimbor-erebor) ET toutes les topos."; \
	   echo "!! Retirer une seule topo : make celebrimbor-down TOPO=<nom>  (ou enabled:false + celebrimbor-up)."; \
	   if [ "$(CONFIRM)" != "$(INSTANCE)" ]; then \
	     echo "!! Refus. Confirme la destruction totale avec :  make celebrimbor-down CONFIRM=$(INSTANCE)"; \
	     exit 1; \
	   fi; \
	   $(TF) destroy; \
	 fi

# EPH1 : la première sauvegarde des deux VM jetables, tout de suite — quand l'apply passe après la
# sauvegarde de la nuit (politique daily du banc, 02:00 UTC) : sans elle, pas de point de
# restauration avant la nuit suivante. Gardée 7 jours (le banc en dure deux). L'opération est
# asynchrone : `az backup job list` la suit (docs/operations.md, « Les VM jetables du banc (EPH1) »).
# Le garde d'abonnement d'abord : az agit sur l'abonnement actif.
EPH_NS = $(if $(filter-out default,$(INSTANCE)),-$(INSTANCE))

celebrimbor-ephemeral-backup:
	$(CELEBRIMBOR_SUB_GUARD)
	@until=$$(date -u -d '+7 days' +%d-%m-%Y); \
	 for k in a b; do \
	   vm=vm-celebrimbor-ephemeral-$$k$(EPH_NS); \
	   echo ">> backing up $$vm now (kept until $$until)"; \
	   az backup protection backup-now --resource-group rg-celebrimbor$(EPH_NS) --vault-name rsv-celebrimbor-erebor$(EPH_NS) \
	     --backup-management-type AzureIaasVM --container-name $$vm --item-name $$vm --retain-until $$until -o none || exit 1; \
	 done
	@echo "  Follow: az backup job list --resource-group rg-celebrimbor$(EPH_NS) --vault-name rsv-celebrimbor-erebor$(EPH_NS) -o table"

celebrimbor-output:
	@$(TF) workspace select $(INSTANCE)
	@$(TF) output -raw glorfindel_config_fragment

# ID1 : les paramètres de diagnostic de l'abonnement (journal d'activité, AL1) et du tenant
# (Entra ID, C2), seuls — plan et apply ciblés, sans rien d'autre du banc (une dérive en
# attente sur le baseline n'y passe pas ; seules leurs dépendances, le workspace et son
# groupe, y paraîtraient si elles changeaient : alors s'arrêter). Ce qu'ils posent vient de
# terraform.tfvars (activity_log_enabled, entra_logs_enabled : persistant), jamais d'un -var
# d'ici — le prochain apply sans lui retirerait le paramètre. Remis à false, le même
# `celebrimbor-logs-up` les retire (le retour en arrière). Instance canonique seulement :
# une autre ne les pose pas (activity_log.tf), la cible le refuse avant tout appel.
#   make celebrimbor-logs-plan                 # lecture seule
#   make celebrimbor-logs-up [YES=1]           # YES=1 : sans confirmation, plan relu avant
LOGS_TARGETS = -target=azurerm_monitor_diagnostic_setting.activity_log -target=azurerm_monitor_aad_diagnostic_setting.entra

celebrimbor-logs-plan celebrimbor-logs-up:
	@if [ "$(INSTANCE)" != "default" ]; then \
	   echo "!! $@ : instance '$(INSTANCE)' refusée — les paramètres de l'abonnement et du tenant ne sont posés que par l'instance canonique (default)."; \
	   exit 1; \
	 fi
	@$(TF) init
	@$(TF) workspace select default
	@$(TF) $(if $(filter celebrimbor-logs-up,$@),apply$(if $(YES), -auto-approve),plan) $(LOGS_TARGETS)

# IDI1 (#546) : l'identité de test du banc dans Entra ID, seule — l'application, son principal, et
# le groupe du banc qui la nomme (eregion-identities) ; plan et apply ciblés, rien d'autre du banc
# (une dérive en attente sur le groupe y paraîtrait : alors s'arrêter, et la traiter par
# celebrimbor-plan). Ce qu'ils posent vient de terraform.tfvars (entra_test_identity_enabled :
# persistant), jamais d'un -var d'ici. Remis à false, le même `celebrimbor-identity-up` la retire.
# Instance canonique seulement (entra_identity.tf), refusée ici avant tout appel.
#   make celebrimbor-identity-plan             # lecture seule
#   make celebrimbor-identity-up [YES=1]       # YES=1 : sans confirmation, plan relu avant
IDENTITY_TARGETS = -target=azuread_application.bench_test -target=azuread_service_principal.bench_test -target=azurerm_resource_group.celebrimbor

celebrimbor-identity-plan celebrimbor-identity-up:
	@[ "$(INSTANCE)" = "default" ] || { echo "!! $@ : instance '$(INSTANCE)' refusée — l'identité de test vit dans le tenant, posée par l'instance canonique (default) seule."; exit 1; }
	@$(TF) init
	@$(TF) workspace select default
	@$(TF) $(if $(filter celebrimbor-identity-up,$@),apply $(if $(YES),-auto-approve),plan) $(IDENTITY_TARGETS)

# IDI1b (#573) : l'unité administrative restreinte du banc et ses utilisateurs de test, inscrits par
# deux moitiés — l'unité qui les tient, l'attribut Eregion qui nomme le banc (entra_bench_unit.tf).
# celebrimbor-unit-prepare : ce qu'azuread 3.10.0 ne sait pas (hypothèse 13), par l'API de Graph
# sous ton az login (infra/terraform/scripts/entra_bench_unit.py) — l'ensemble d'attributs Eregion,
# ses deux définitions, l'unité restreinte. Sans YES=1 : lecture seule, ce qui existe et les
# requêtes qui seraient faites. UNIT=<id> : l'unité déjà épinglée, relue (restreinte, ou refusée) —
# sans UNIT, YES=1 en crée une NOUVELLE et dit son id à épingler. UNIT passe par l'environnement,
# jamais développé par make.
# celebrimbor-users-plan / -up : plan et apply ciblés sur les utilisateurs, leur attribut, leur
# appartenance et les rôles de l'exécuteur, rien d'autre du banc ; ce qu'ils posent vient de
# terraform.tfvars (entra_bench_unit_enabled, entra_bench_unit_id, entra_test_users,
# entra_identity_executor_object_id), jamais d'un -var d'ici. Instance canonique seulement.
#   make celebrimbor-unit-prepare [UNIT=<id>] [YES=1]
#   make celebrimbor-users-plan                # lecture seule
#   make celebrimbor-users-up [YES=1]          # YES=1 : sans confirmation, plan relu avant
USERS_TARGETS = -target=azuread_user.bench_test -target=terraform_data.bench_test_user_attributes -target=azuread_administrative_unit_member.bench_test -target=azuread_directory_role_assignment.identity_executor

unexport UNIT
celebrimbor-unit-prepare: export EREGION_BENCH_ADMIN_UNIT_ID = $(value UNIT)
celebrimbor-unit-prepare:
	@[ "$(INSTANCE)" = "default" ] || { echo "!! $@ : instance '$(INSTANCE)' refusée — l'unité du banc vit dans le tenant, posée par l'instance canonique (default) seule."; exit 1; }
	@python3 infra/terraform/scripts/entra_bench_unit.py prepare$(if $(YES), --yes)

celebrimbor-users-plan celebrimbor-users-up:
	@[ "$(INSTANCE)" = "default" ] || { echo "!! $@ : instance '$(INSTANCE)' refusée — les utilisateurs de test vivent dans le tenant, posés par l'instance canonique (default) seule."; exit 1; }
	@$(TF) init
	@$(TF) workspace select default
	@$(TF) $(if $(filter celebrimbor-users-up,$@),apply $(if $(YES),-auto-approve),plan) $(USERS_TARGETS)

# BRO1 (#614) : l'identité de lecture du banc, pour la session Banc seule (bench_reader.tf) — une
# application, son principal, un certificat PUBLIC, et Log Analytics Reader sur le seul workspace du
# banc. celebrimbor-reader-key tire la clé, le certificat et sa fin sur ce poste (scripts/bench_reader.py
# keygen, ~/.config/eregion-banc/, 0600) : la clé privée n'entre jamais dans Terraform. DAYS (30 ; 90
# au plus) passe par l'environnement, jamais développé par make. Plan et apply ciblés sur ses quatre
# ressources, rien d'autre du banc (une dérive en attente du workspace ou du groupe y paraîtrait :
# alors s'arrêter, et la traiter par celebrimbor-plan) ; ce qu'ils posent vient de terraform.tfvars
# (bench_reader_enabled : persistant), jamais d'un -var d'ici. Remis à false, le même
# `celebrimbor-reader-up` la retire. celebrimbor-reader-profile écrit le profil de la session Banc
# depuis les sorties (aucun secret). Instance canonique seulement.
#   make celebrimbor-reader-key [DAYS=30]      # une paire neuve : la rotation, avant le plan
#   make celebrimbor-reader-plan               # lecture seule
#   make celebrimbor-reader-up [YES=1]         # YES=1 : sans confirmation, plan relu avant
#   make celebrimbor-reader-profile            # ~/.config/eregion-banc/profile.env
READER_TARGETS = -target=azuread_application.bench_reader -target=azuread_service_principal.bench_reader -target=azuread_application_certificate.bench_reader -target=azurerm_role_assignment.bench_reader

unexport DAYS
celebrimbor-reader-key: export EREGION_BANC_DAYS = $(value DAYS)
celebrimbor-reader-key:
	@python3 scripts/bench_reader.py keygen

celebrimbor-reader-plan celebrimbor-reader-up:
	@[ "$(INSTANCE)" = "default" ] || { echo "!! $@ : instance '$(INSTANCE)' refusée — l'identité de lecture vit dans le tenant, posée par l'instance canonique (default) seule."; exit 1; }
	@$(TF) init
	@$(TF) workspace select default
	@$(TF) $(if $(filter celebrimbor-reader-up,$@),apply $(if $(YES),-auto-approve),plan) $(READER_TARGETS)

celebrimbor-reader-profile:
	@[ "$(INSTANCE)" = "default" ] || { echo "!! $@ : instance '$(INSTANCE)' refusée — l'identité de lecture vit dans le tenant, posée par l'instance canonique (default) seule."; exit 1; }
	@$(TF) workspace select default
	@$(TF) output -json bench_reader | python3 scripts/bench_reader.py profile

# AUD1 : auditd sur les VM du banc et local6 dans la DCR, seuls — plan et apply ciblés sur
# l'extension d'auditd et la DCR, rien d'autre du banc (une dérive en attente sur une VM ou le
# workspace, leurs dépendances, y paraîtrait : alors s'arrêter, et la traiter par
# celebrimbor-plan). Ce qu'ils posent vient de terraform.tfvars (auditd_enabled : persistant),
# jamais d'un -var d'ici. Remis à false, le même `celebrimbor-auditd-up` retire l'extension et
# local6 (auditd reste sur la VM : docs/operations.md, « auditd au banc (AUD1) »).
#   make celebrimbor-auditd-plan               # lecture seule
#   make celebrimbor-auditd-up [YES=1]         # YES=1 : sans confirmation, plan relu avant
# WRT1 (#1275) : les montres d'écriture (auditd_write_watch_enabled, du tfvars aussi) passent par la même
# extension : les mêmes cibles les planifient et les appliquent (docs/operations.md, « … par auditd (WRT1) »).
AUDITD_TARGETS = -target=azurerm_virtual_machine_extension.auditd -target=azurerm_monitor_data_collection_rule.celebrimbor

celebrimbor-auditd-plan:
	@$(TF) init
	@$(TF) workspace select $(INSTANCE)
	@$(TF) plan $(AUDITD_TARGETS)

celebrimbor-auditd-up:
	@$(TF) init
	@$(TF) workspace select $(INSTANCE)
	@$(TF) apply$(if $(YES), -auto-approve) $(AUDITD_TARGETS)

# DCR1 (#985) : la DCR du banc, à elle seule — plan et apply ciblés sur la règle de collecte (ses
# compteurs de performance, ses facilités syslog), rien d'autre du banc : ni les associations, ni les
# VM, ni le workspace (une dérive en attente de l'un d'eux y paraîtrait, une dépendance : alors
# s'arrêter, et la traiter par celebrimbor-plan). Jamais de `-var` d'ici : auditd_enabled et
# cron_logs_enabled viennent de terraform.tfvars. Ce que le plan doit montrer, la mesure après
# l'apply : docs/operations.md, « Les compteurs de performance du banc (DCR1) ». Le garde d'abonnement
# d'abord (CELEBRIMBOR_SUB_GUARD, G1c) : l'abonnement actif d'az et ARM_SUBSCRIPTION_ID sont celui du
# banc, ou terraform n'est pas lancé.
#   make celebrimbor-dcr-plan                  # lecture seule
#   make celebrimbor-dcr-up [YES=1]            # YES=1 : sans confirmation, plan relu avant
DCR_TARGETS = -target=azurerm_monitor_data_collection_rule.celebrimbor

celebrimbor-dcr-plan:
	$(CELEBRIMBOR_SUB_GUARD)
	@$(TF) init
	@$(TF) workspace select $(INSTANCE)
	@$(TF) plan $(DCR_TARGETS)

celebrimbor-dcr-up:
	$(CELEBRIMBOR_SUB_GUARD)
	@$(TF) init
	@$(TF) workspace select $(INSTANCE)
	@$(TF) apply$(if $(YES), -auto-approve) $(DCR_TARGETS)

# PIO1 (#1258) : qui écrit sous Linux — l'espace de travail Azure Monitor, la DCR à part de
# process.disk.io et ses associations (process_io.tf), à eux seuls : ni la DCR de la règle, ni les VM,
# ni le workspace Log Analytics (une dérive en attente de l'un d'eux y paraîtrait, une dépendance :
# alors s'arrêter, et la traiter par celebrimbor-plan). Jamais de `-var` d'ici : process_io_enabled vient
# de terraform.tfvars. Le garde d'abonnement d'abord (CELEBRIMBOR_SUB_GUARD). Ce que le plan doit
# montrer, les contrôles après l'apply : docs/operations.md, « Qui écrit sous Linux, au banc (PIO1) ».
#   make celebrimbor-process-io-plan           # lecture seule
#   make celebrimbor-process-io-up [YES=1]     # YES=1 : sans confirmation, plan relu avant
PROCESS_IO_TARGETS = -target=azurerm_monitor_workspace.process_io -target=azapi_resource.process_io_dcr -target=azurerm_monitor_data_collection_rule_association.process_io

celebrimbor-process-io-plan:
	$(CELEBRIMBOR_SUB_GUARD)
	@$(TF) init
	@$(TF) workspace select $(INSTANCE)
	@$(TF) plan $(PROCESS_IO_TARGETS)

celebrimbor-process-io-up:
	$(CELEBRIMBOR_SUB_GUARD)
	@$(TF) init
	@$(TF) workspace select $(INSTANCE)
	@$(TF) apply$(if $(YES), -auto-approve) $(PROCESS_IO_TARGETS)

# SEC-A3d (#1372) : le canal d'audit — la table EregionAudit_CL, la DCR du journal texte et ses associations
# (audit_channel.tf, aucun rôle), et l'extension d'auditd qui pose les règles identity et les droits
# d'audit.log, à eux seuls : ni la DCR de la règle, ni les VM, ni le workspace (une dérive en attente de
# l'un d'eux y paraîtrait, une dépendance : alors s'arrêter, et la traiter par celebrimbor-plan). Jamais
# de `-var` d'ici : audit_channel_enabled, audit_channel_log_group et auditd_enabled viennent de
# terraform.tfvars. Le garde d'abonnement d'abord (CELEBRIMBOR_SUB_GUARD). Ce que le plan doit montrer,
# la mesure après l'apply (l'étape 5 du §5 de la conception) : docs/operations.md, « Le canal d'audit au
# banc (SEC-A3d) ».
#   make celebrimbor-audit-channel-plan        # lecture seule
#   make celebrimbor-audit-channel-up [YES=1]  # YES=1 : sans confirmation, plan relu avant
AUDIT_CHANNEL_TARGETS = -target=azurerm_virtual_machine_extension.auditd -target=azurerm_log_analytics_workspace_table_custom_log.audit_channel -target=azurerm_monitor_data_collection_rule.audit_channel -target=azurerm_monitor_data_collection_rule_association.audit_channel

celebrimbor-audit-channel-plan:
	$(CELEBRIMBOR_SUB_GUARD)
	@$(TF) init
	@$(TF) workspace select $(INSTANCE)
	@$(TF) plan $(AUDIT_CHANNEL_TARGETS)

celebrimbor-audit-channel-up:
	$(CELEBRIMBOR_SUB_GUARD)
	@$(TF) init
	@$(TF) workspace select $(INSTANCE)
	@$(TF) apply$(if $(YES), -auto-approve) $(AUDIT_CHANNEL_TARGETS)

# INF-FL (#654) : le compte des flux réseau, à lui seul — plan et apply ciblés sur le compte des flux,
# la lecture de l'opérateur et le flow log qui change de compte (une mise à jour en place), rien
# d'autre du banc (une dérive en attente du VNet, du workspace ou du groupe, leurs dépendances, y
# paraîtrait : alors s'arrêter, et la traiter par celebrimbor-plan). Jamais de `-var` d'ici : la clé
# du compte (flow_logs_shared_key_enabled, false) vient de terraform.tfvars. Ce que le plan doit
# montrer, ce qui se perd, la vérification de CR15 : docs/operations.md, « Le compte des flux réseau
# (INF-FL) ».
#   make celebrimbor-flows-plan                # lecture seule
#   make celebrimbor-flows-up [YES=1]          # YES=1 : sans confirmation, plan relu avant
FLOWS_TARGETS = -target=azurerm_storage_account.flows -target=azurerm_role_assignment.flows_operator_reader -target=azurerm_network_watcher_flow_log.celebrimbor

celebrimbor-flows-plan:
	@$(TF) init
	@$(TF) workspace select $(INSTANCE)
	@$(TF) plan $(FLOWS_TARGETS)

celebrimbor-flows-up:
	@$(TF) init
	@$(TF) workspace select $(INSTANCE)
	@$(TF) apply$(if $(YES), -auto-approve) $(FLOWS_TARGETS)

# G1c (#76) : l'abonnement du banc, vérifié avant tout appel à terraform. Le 20/11, un apply de G1
# lancé en terraform direct, sans l'export ARM_SUBSCRIPTION_ID de ce Makefile, est parti sur
# l'abonnement de Stratus (ses politiques l'ont refusé, 403). Hypothèse, non mesurée fournisseur par
# fournisseur : sans subscription_id ni ARM_SUBSCRIPTION_ID, azapi (et peut-être azurerm 4.x) prend
# l'abonnement actif d'az. Le plan ne pouvait pas le montrer : une ressource à créer y est « known
# after apply », une ressource relue l'est par son id complet. Les deux fournisseurs lisent d'abord
# var.subscription_id (main.tf), puis ARM_SUBSCRIPTION_ID. Refus, avant terraform :
# AZURE_SUBSCRIPTION_ID vide ; TF_VAR_subscription_id posé et autre ; une ligne subscription_id non
# commentée dans terraform.tfvars ou un *.auto.tfvars (AZURE_SUBSCRIPTION_ID décide, jamais un
# fichier) ; ARM_SUBSCRIPTION_ID vide ou autre ; l'abonnement actif d'az illisible ou autre. Comparés
# sans la casse. Le message nomme la variable ou le fichier, jamais la valeur. Réutilisable :
# $(CELEBRIMBOR_SUB_GUARD) en première ligne d'une recette celebrimbor-* (les autres l'adopteront, dans
# un lot à part). CELEBRIMBOR_TFVARS_DIR : le répertoire de ces fichiers, celui de $(TF) ; un test le
# remplace, pour ne jamais lire ni écrire le terraform.tfvars de l'opérateur.
CELEBRIMBOR_TFVARS_DIR ?= infra/terraform
CELEBRIMBOR_SUB_GUARD = @want=$$(printf '%s' "$$AZURE_SUBSCRIPTION_ID" | tr A-Z a-z); \
	tfv=$$(printf '%s' "$$TF_VAR_subscription_id" | tr A-Z a-z); \
	arm=$$(printf '%s' "$$ARM_SUBSCRIPTION_ID" | tr A-Z a-z); \
	active=$$(az account show --query id -o tsv 2>/dev/null | tr A-Z a-z); \
	[ -n "$$want" ] || { echo "✗ AZURE_SUBSCRIPTION_ID est vide : terraform n'est pas lancé (source .envrc)." >&2; exit 1; }; \
	[ -z "$$tfv" ] || [ "$$tfv" = "$$want" ] || { echo "✗ TF_VAR_subscription_id n'est pas AZURE_SUBSCRIPTION_ID : terraform n'est pas lancé (unset TF_VAR_subscription_id)." >&2; exit 1; }; \
	! grep -Eqs '^[[:space:]]*subscription_id[[:space:]]*=' $(CELEBRIMBOR_TFVARS_DIR)/terraform.tfvars $(CELEBRIMBOR_TFVARS_DIR)/*.auto.tfvars || { echo "✗ Une ligne subscription_id dans terraform.tfvars ou un *.auto.tfvars choisirait l'abonnement de terraform : la retirer, AZURE_SUBSCRIPTION_ID décide. terraform n'est pas lancé." >&2; exit 1; }; \
	[ "$$arm" = "$$want" ] || { echo "✗ ARM_SUBSCRIPTION_ID est vide ou n'est pas AZURE_SUBSCRIPTION_ID : terraform n'est pas lancé (export ARM_SUBSCRIPTION_ID=\$$AZURE_SUBSCRIPTION_ID)." >&2; exit 1; }; \
	[ -n "$$active" ] || { echo "✗ L'abonnement actif d'az ne se lit pas (az account show) : terraform n'est pas lancé." >&2; exit 1; }; \
	[ "$$active" = "$$want" ] || { echo "✗ L'abonnement actif d'az n'est pas AZURE_SUBSCRIPTION_ID : terraform n'est pas lancé (az account set --subscription \"\$$AZURE_SUBSCRIPTION_ID\")." >&2; exit 1; }

# G1c (#76) : le bruit bénin de G1 (chaos.tf, chaos.noise_vms du config.yaml), à lui seul — plan et
# apply ciblés sur ses ressources : l'identité de l'agent Chaos, sa cible Microsoft-Agent,
# l'extension, les deux capacités, les trois expériences et leurs trois rôles. `-target` tire aussi
# leurs dépendances : toutes les instances d'azurerm_linux_virtual_machine.baseline (bree comprise),
# leurs NIC et IP publiques, le subnet, le VNet, le groupe, et côté G0 la cible Microsoft-VirtualMachine,
# la capacité d'arrêt et son rôle. La VM qui reçoit le bruit porte l'identité de l'agent (vm.tf) : elle
# change avec elles. Une dérive en attente sur l'une de ces dépendances paraîtrait au plan : alors
# s'arrêter, et la traiter par celebrimbor-plan (comme DCR_TARGETS). Le NSG partagé n'en est pas. Un
# `make celebrimbor-up` complet ne retire plus ses règles de Glorfindel (le plan du 12/11 les
# retirait ; depuis NSGB1, network.tf ignore security_rule) ; il toucherait encore le disque LUN 10 de
# gondolin (null_resource.clean_lun10, vm.tf) et, si multinic ou sharednsg sont montées, retirerait
# les règles de Glorfindel de leurs NSG (eux n'ignorent pas security_rule). Le plan attendu, sur le
# banc : 11 à créer, 1 à changer (l'identité de la VM), 0 à détruire ; toute autre ligne, s'arrêter.
# Jamais de `-var` d'ici : le bruit s'allume dans config.yaml. Le garde d'abonnement d'abord.
#   make celebrimbor-noise-plan                # lecture seule
#   make celebrimbor-noise-up [YES=1]          # YES=1 : sans confirmation, plan relu avant
NOISE_TARGETS = -target=azurerm_user_assigned_identity.chaos_agent -target=azapi_resource.chaos_agent_target -target=azurerm_virtual_machine_extension.chaos_agent -target=azurerm_chaos_studio_capability.cpu -target=azurerm_chaos_studio_capability.disk -target=azurerm_chaos_studio_experiment.disk -target=azurerm_chaos_studio_experiment.cpu -target=azurerm_chaos_studio_experiment.restart -target=azurerm_role_assignment.chaos_disk_read -target=azurerm_role_assignment.chaos_cpu_read -target=azurerm_role_assignment.chaos_restart

celebrimbor-noise-plan:
	$(CELEBRIMBOR_SUB_GUARD)
	@$(TF) init
	@$(TF) workspace select $(INSTANCE)
	@$(TF) plan $(NOISE_TARGETS)

celebrimbor-noise-up:
	$(CELEBRIMBOR_SUB_GUARD)
	@$(TF) init
	@$(TF) workspace select $(INSTANCE)
	@$(TF) apply$(if $(YES), -auto-approve) $(NOISE_TARGETS)

# Lot H0 : la charge réelle de bree (petit site + routine d'admin), par Run Command —
# jamais par le custom_data (le changer remplace la VM). Idempotent.
celebrimbor-workload:
	az vm run-command invoke -g rg-celebrimbor$(if $(filter-out default,$(INSTANCE)),-$(INSTANCE)) \
	  -n vm-celebrimbor-$(or $(VM),bree)$(if $(filter-out default,$(INSTANCE)),-$(INSTANCE)) \
	  --command-id RunShellScript --scripts @infra/terraform/scripts/workload.sh \
	  --query 'value[0].message' -o tsv | tail -5

# Éteindre / rallumer le banc, tout ou partie, sans rien détruire. Les VM visées sont affichées
# avant d'agir.
#   VM=<nom>  une seule VM : nom court (gondolin, bree) ou complet (vm-celebrimbor-gondolin)
#   ALL=1     (stop) éteint aussi les VM au tag always-on=true (config.yaml : always_on) — bree,
#             la charge réelle que le Glorfindel hébergé (Imladris) observe ; sans VM ni ALL, stop les épargne.
BENCH_VMS = [?tags.project=='celebrimbor' && tags.instance=='$(INSTANCE)'$(if $(VM), && (name=='$(VM)' || ends_with(name, '-$(VM)')))
BENCH_KEEP = $(if $(or $(VM),$(ALL)),, && tags.\"always-on\" != 'true')

celebrimbor-stop:
	@case "$(VM)" in *[!A-Za-z0-9-]*) echo "VM invalide : $(VM)"; exit 1;; esac; \
	 vms=$$(az vm list --query "$(BENCH_VMS)$(BENCH_KEEP)].[id, name, tags.\"always-on\"]" -o tsv); \
	 [ -n "$$vms" ] || { echo "Aucune VM celebrimbor à éteindre (instance '$(INSTANCE)'$(if $(VM), VM '$(VM)'))"; exit 0; }; \
	 echo "$$vms" | awk -F'\t' '{ print "  az vm deallocate : " $$2 ($$3 == "true" ? "  (always-on)" : "") }'; \
	 $(if $(or $(VM),$(ALL)),,echo "  (les VM always-on sont épargnées ; ALL=1 pour les éteindre aussi)";) \
	 az vm deallocate --ids $$(echo "$$vms" | cut -f1)

celebrimbor-start:
	@case "$(VM)" in *[!A-Za-z0-9-]*) echo "VM invalide : $(VM)"; exit 1;; esac; \
	 vms=$$(az vm list --query "$(BENCH_VMS)].[id, name]" -o tsv); \
	 [ -n "$$vms" ] || { echo "Aucune VM celebrimbor à rallumer (instance '$(INSTANCE)'$(if $(VM), VM '$(VM)'))"; exit 0; }; \
	 echo "$$vms" | awk -F'\t' '{ print "  az vm start : " $$2 }'; \
	 az vm start --ids $$(echo "$$vms" | cut -f1)

# ── Glorfindel hébergé (Imladris) ───────────────────────────────────────────────
# La VM du défenseur, hors du banc : infra/glorfindel-host/README.md. Elle répond sur le banc
# (BL1c) ; le push garde les modes d'Imladris, le défaut en human_only (HUMAN_ONLY=1 : tout en
# human_only). L'apply demande confirmation (pas d'--auto-approve).
HOST_TF       := terraform -chdir=infra/glorfindel-host
# OI4 (#586) : les adresses d'Imladris et d'Orodruin se lisent par scripts/tf_ip.py, et nulle part ailleurs
# (HOST_IP, ORO_IP, ORO_WATCH_IP, PAIR_SSH) : une IPv4, ou rien, et alors la cause sur la sortie d'erreur
# (l'erreur de terraform output en une ligne, sans identifiant d'abonnement) avec le geste (make orodruin-init,
# make imladris-init après un fournisseur ajouté…). Une garde lit l'adresse une fois, dans une variable
# du shell, et refuse le vide avant tout envoi. Les deux IP publiques sont statiques : VM arrêtée, elles se lisent.
TF_IP          = python3 scripts/tf_ip.py
HOST_USER     ?= glorfindel
# La seule source SSH autorisée vers Imladris et Orodruin : ton adresse publique, en /32 (SEC-G, audit
# du 13/11, V-40). OPERATOR_CIDR=<ton IP>/32 ; sans lui, lue sur api.ipify.org (un service tiers, dit).
# L'une comme l'autre passe scripts/operator_cidr.py avant tout plan : une IPv4 publique en /32, jamais
# une plage, une IPv6, une adresse privée ou réservée — refusée, rien n'est planifié. La valeur va au
# shell par l'environnement (jamais développée par make), et à terraform par $$cidr : l'adresse
# n'apparaît pas sur la ligne de la commande.
OPERATOR_CIDR ?=
unexport OPERATOR_CIDR
OPERATOR_CIDR_TARGETS = imladris-plan imladris-up imladris-down orodruin-plan orodruin-up orodruin-lock orodruin-down
$(OPERATOR_CIDR_TARGETS): export EREGION_OPERATOR_CIDR = $(value OPERATOR_CIDR)
OPERATOR_CIDR_READ = cidr=$$(python3 scripts/operator_cidr.py) &&
# R2BGb (#897) : avant tout plan/apply d'Orodruin, refuser de détruire les garde-fous Stratus par
# omission (l'état porte des ressources de garde-fou + le drapeau est éteint → l'apply les détruirait,
# aveuglant la détection activity-log du banc). Le script lit l'état et le drapeau effectif
# (TF_VAR_stratus_guardrails_enabled ou infra/orodruin/stratus.auto.tfvars) ; STRATUS_GUARD_ACK=1 pour
# un retrait volontaire. Pas sur orodruin-down (démontage délibéré).
STRATUS_GUARD = python3 scripts/stratus_guard.py &&
# La coupure des sessions d'Imladris (SEC11, R-03) : infra/glorfindel-host/session_drain.auto.tfvars,
# que Terraform lit de lui-même à chaque plan — rien à passer ici. De même la neutralisation avant
# un restore (SEC17) : restore.auto.tfvars (commité) et principals.auto.tfvars (les object
# id de la console et du bot, sur le poste seulement, ignoré par git ; la coupure de la console aussi).
HOST_VARS      = -var-file=../terraform/terraform.tfvars -var="operator_cidr=$$cidr"
HOST_IP        = $(shell $(TF_IP) imladris $(HOST_TF))
# HOST_SSH_KEY : la clé privée qui va avec admin_ssh_public_key (terraform.tfvars), si ton agent
# SSH ne la propose pas.
HOST_SSH_KEY  ?=
SSH_KEY_OPTS   = $(if $(HOST_SSH_KEY),-i $(HOST_SSH_KEY) -o IdentitiesOnly=yes)
# V-32 (SEC14) : SSH_OPTS, ceux d'Orodruin — sa clé d'hôte épinglée comme celle d'Imladris, jamais
# accept-new. ORO_SSH_FINGERPRINT (SHA256:…, dans ton environnement, jamais dans le dépôt : lue
# sur la VM par Azure, make orodruin-fingerprint) ; orodruin-known écrit ORO_KNOWN_HOSTS à partir
# d'elle, et chaque commande vers Orodruin n'accepte que ce fichier. Sans elle, rien ne part.
ORO_SSH_FINGERPRINT ?=
ORO_KNOWN_HOSTS ?= $(HOME)/.eregion/orodruin_known_hosts
SSH_OPTS       = -o StrictHostKeyChecking=yes -o UserKnownHostsFile=$(ORO_KNOWN_HOSTS) -o HostKeyAlgorithms=ssh-ed25519 $(SSH_KEY_OPTS)
# V-32 (SEC7) : la clé d'hôte d'Imladris, épinglée par son empreinte. HOST_SSH_FINGERPRINT (SHA256:…,
# dans ton environnement, jamais dans le dépôt : lue sur la VM par Azure, make imladris-fingerprint) ;
# imladris-known écrit HOST_KNOWN_HOSTS à partir d'elle, et chaque commande vers Imladris n'accepte que
# ce fichier (StrictHostKeyChecking=yes) : une autre clé refuse. SEC-C (audit du 06/11, V-26) : exigée,
# comme celle d'Orodruin — sans elle, rien ne part vers Imladris (scp de host.env compris), jamais
# accept-new. Le CD d'Imladris tourne sur la VM : il ne la lit pas.
HOST_SSH_FINGERPRINT ?=
HOST_KNOWN_HOSTS ?= $(HOME)/.eregion/h0_known_hosts
# CDI2 (#922) : ces options viennent d'infra/glorfindel-host/ssh_opts.sh, que le CODEOWNERS possède (le
# Makefile ne l'est pas : décision du 18/11) ; l'épinglage n'y change que par une PR qu'approuve Jonathan.
# IR1cj (#1502) : elles portent -F none (aucun ~/.ssh/config ni /etc/ssh/ssh_config lu), aucun fichier
# d'hôtes global, UpdateHostKeys=no — toute cible vers Imladris, le tunnel et les gestes d'identity compris,
# n'ajoute plus rien de ce côté. Rien d'imprimé (un chemin qui n'en est pas un, le script absent) : make
# s'arrête, jamais un ssh sans elles. Les scripts possédés qui agissent sur Imladris
# (cd/install_from_workstation.sh, cd/sudo_from_workstation.sh) les revérifient eux-mêmes
# (ssh_opts.sh check). Un Makefile hostile peut ne plus les appeler : c'est assumé, ses recettes tournent
# avec les droits du mainteneur, sur son poste (docs/design/modele-de-menace.md, §7).
HOST_SSH_OPTS  = $(or $(shell bash infra/glorfindel-host/ssh_opts.sh print "$(HOST_KNOWN_HOSTS)" "$(HOST_SSH_KEY)"),$(error infra/glorfindel-host/ssh_opts.sh n'a rien rendu : rien ne part vers Imladris))
HOST_SSH       = ssh $(HOST_SSH_OPTS) $(HOST_USER)@$(HOST_IP)
HOST_ENV      ?= infra/glorfindel-host/host.env
# Local copies of the VM's ~/.glorfindel (verdicts, memory, state): the observation's data
# lives on one disk otherwise. Outside the repo — they hold real cards.
HOST_BACKUPS  ?= $(HOME)/.eregion/host-backups
# Le jeton de la console dans host.env (UI-1c), à la règle de la console (eregion_console/api.py) :
# EREGION_CONSOLE_TOKEN s'il n'est pas vide, sinon son ancien nom, GLORFINDEL_WARROOM_TOKEN — le
# host.env d'Imladris n'a que lui, rien à renommer. Lu comme compose le lit : la dernière ligne d'une
# clé l'emporte, un « # … » après la valeur et un blanc est un commentaire. Affiché dans l'URL seulement.
HOST_ENV_VALUE = sed -n -E '/^$(1)=/{s/^[^=]*=[[:space:]]*//;s/[[:space:]]+\#.*$$//;s/[[:space:]]+$$//;p;}' $(HOST_ENV) | tail -1
CONSOLE_TOKEN  = $$(t=$$($(call HOST_ENV_VALUE,EREGION_CONSOLE_TOKEN)); [ -n "$$t" ] || t=$$($(call HOST_ENV_VALUE,GLORFINDEL_WARROOM_TOKEN)); printf '%s' "$$t")
NO_CONSOLE_TOKEN = $(HOST_ENV) : aucun jeton de la console (EREGION_CONSOLE_TOKEN, ou son ancien nom GLORFINDEL_WARROOM_TOKEN)

# IML1b (#747) : les commandes d'Imladris s'appellent toutes imladris-* (décision de Jonathan du 12/11).
# Les anciens noms restent des alias muets jusqu'à IML2 (#689) : glorfindel-host-<x> mène à imladris-<x>,
# mobile-check à imladris-tunnel-check, mobile-tunnel-<x> à imladris-tunnel-<x>, rien d'autre : la même
# recette, les mêmes variables et les mêmes gardes (YES=1, REF=, la clé d'hôte, le refus d'une session
# d'agent : $@ y est le nouveau nom). Une règle sans recette, qui ne vaut que pour un nom dont la cible
# imladris-* existe ; ni make help ni les guides ne les montrent. Les cibles imladris-* sont dans .PHONY,
# jamais les anciens noms : make ne cherche pas de règle implicite pour une cible .PHONY.
glorfindel-host-%: imladris-% ;
mobile-check: imladris-tunnel-check ;
mobile-tunnel-%: imladris-tunnel-% ;

imladris-init:
	@$(HOST_TF) init

imladris-plan: imladris-init
	@$(OPERATOR_CIDR_READ) $(HOST_TF) plan $(HOST_VARS)

# YES=1 : sans confirmation (le plan n'est alors pas relu avant l'apply).
imladris-up: imladris-init
	@$(OPERATOR_CIDR_READ) $(HOST_TF) apply $(HOST_VARS)$(if $(YES), -auto-approve)
	@echo "" && echo "  Ensuite : make imladris-env (ou copier host.env.example et remplir), make imladris-push"

imladris-down:
	@$(OPERATOR_CIDR_READ) $(HOST_TF) destroy $(HOST_VARS)

# host.env depuis ton environnement (.envrc chargé) : abonnement, clé du modèle, webhook ;
# jamais de secret Azure (identité managée) ; READ_ONLY=1 et un jeton de la console tiré au sort
# (EREGION_CONSOLE_TOKEN ; un host.env existant sous l'ancien nom reste valide).
imladris-env:
	@.venv/bin/python infra/glorfindel-host/host_env.py infra/glorfindel-host/host.env

# INJ1 (#1586) : sur un Imladris en place, imladris-env refuse (le jeton de la console changerait, et les
# lignes écrites à la main — les clés de la file, celles d'identité — partiraient avec le fichier). Cette
# cible n'écrit que la ligne GLORFINDEL_INJECTOR_PRINCIPALS, depuis ton .envrc chargé (make orodruin-principal
# imprime la sienne) : remplacée, ou ajoutée ; toutes les autres lignes gardées à l'octet. Puis --check, comme
# imladris-push. Rien ne part vers Imladris : make imladris-push ensuite, puis la watch recréée.
imladris-env-injector:
	@.venv/bin/python infra/glorfindel-host/host_env.py --add GLORFINDEL_INJECTOR_PRINCIPALS $(HOST_ENV)
	@.venv/bin/python infra/glorfindel-host/host_env.py --check $(HOST_ENV) >/dev/null

# SUI5 (#2164) : de même pour GLORFINDEL_RESTORE_PRINCIPALS (REC1), les principaux qui restaurent — la seule
# ligne, depuis ton .envrc chargé, la valeur que make imladris-env écrirait pour un host.env neuf ; toutes les
# autres lignes gardées à l'octet. Puis --check. Rien ne part vers Imladris : make imladris-push ensuite, puis
# la watch recréée. Qui décide de la variable ne change pas : toi, par ton .envrc.
imladris-env-restore-principals:
	@.venv/bin/python infra/glorfindel-host/host_env.py --add GLORFINDEL_RESTORE_PRINCIPALS $(HOST_ENV)
	@.venv/bin/python infra/glorfindel-host/host_env.py --check $(HOST_ENV) >/dev/null

# V-32 : avant chaque commande vers Imladris — la clé d'hôte vérifiée par HOST_SSH_FINGERPRINT, ou rien
# ne part (infra/glorfindel-host/known_host.sh, « required » : SEC-C). CDI2 (#922) : known_host.sh est
# possédé par le CODEOWNERS ; imladris-known ne fait que l'appeler.
# HOST_KNOWN_CHECK : la même vérification, en ligne d'une recette qui doit d'abord passer ses gardes
# (bench-run-go, bench-restore-go : le contrôle d'origine et le refus d'une session d'agent avant tout
# contact, ssh-keyscan compris).
# OI4 : une adresse vide refusée avant known_host.sh (qui la laisse passer) : ni ssh-keyscan, ni ssh sans hôte.
HOST_KNOWN_CHECK = ip="$(HOST_IP)"; [ -n "$$ip" ] || { echo "✗ No Imladris address (HOST_IP empty): nothing is sent." >&2; exit 1; }; HOST_SSH_FINGERPRINT="$(HOST_SSH_FINGERPRINT)" bash infra/glorfindel-host/known_host.sh "$$ip" "$(HOST_KNOWN_HOSTS)" HOST_SSH_FINGERPRINT required
imladris-known:
	@$(HOST_KNOWN_CHECK)

# SEC-C (audit du 06/11, V-26) : l'empreinte de la clé d'hôte d'Imladris, lue sur la VM par le plan de
# contrôle d'Azure (ton az login, Run Command) — jamais par SSH, qu'elle sert à vérifier : le premier
# contact. La VM : son id tiré du sous-réseau de l'état de infra/glorfindel-host (le même abonnement,
# jamais le contexte courant de la CLI), vm-glorfindel (main.tf) ; IMLADRIS_VM_ID= pour la forcer. Une
# fois par VM (reconstruite : une autre clé, relire, poser, retirer HOST_KNOWN_HOSTS).
HOST_VM_ID     = $(or $(IMLADRIS_VM_ID),$(shell $(HOST_TF) output -no-color -raw subnet_id 2>/dev/null | sed -n -E 's#^(/subscriptions/[^/]+/resourceGroups/[^/]+)/providers/Microsoft\.Network/virtualNetworks/[^/]+/subnets/[^/]+$$#\1/providers/Microsoft.Compute/virtualMachines/vm-glorfindel#p'))
FINGERPRINT_OF = out=$$(az vm run-command invoke --ids "$(1)" --command-id RunShellScript \
		   --scripts 'ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub' --query 'value[0].message' -o tsv) || exit 1; \
		 fp=$$(printf '%s\n' "$$out" | sed -n -E 's/^256 (SHA256:[A-Za-z0-9+\/]{43}) .*\(ED25519\)$$/\1/p' | head -1); \
		 test -n "$$fp" || { echo "✗ pas d'empreinte ED25519 dans la réponse de la VM : rien à poser" >&2; exit 1; }; \
		 echo "export $(2)=$$fp"
imladris-fingerprint:
	@test -n "$(HOST_VM_ID)" || { echo "✗ Pas d'Imladris ici (l'état de infra/glorfindel-host ne se lit pas : make imladris-init), ou IMLADRIS_VM_ID=" >&2; exit 1; }
	@$(call FINGERPRINT_OF,$(HOST_VM_ID),HOST_SSH_FINGERPRINT)

# host.env → ~/eregion/.env (lu par docker compose), et la config locale : le défaut forcé à
# human_only, le mode de chaque VM gardé tel qu'il est sur Imladris (BL1c, décision de Jonathan du 02/11 ;
# la config d'Imladris lue par la même connexion ssh — illisible, tout part en human_only, et c'est dit),
# chaque niveau d'Imladris gardé, jamais baissé (PRI2b). La garde de version (PRI2b) : la release de chaque
# conteneur qui monte la config, lue par la même connexion (le label que lit le CD) ; assets: écrit
# seulement quand toutes la lisent, l'ancien format sinon (illisible aussi). IMLADRIS_CONFIG_FORMAT=autonomy :
# l'ancien format quoi qu'il tourne, le retour arrière (docs/operations.md).
# HUMAN_ONLY=1 (seul « 1 ») : toutes les VM remises en human_only, le geste d'urgence
# (host_config.py). La config d'Imladris et sa release sont relues juste avant le scp : changées entre les
# deux lectures (un mode changé dans la console, une release déployée par le CD pendant le push), rien
# n'est envoyé. Pas sous HUMAN_ONLY=1 : ce push n'emporte rien d'Imladris, et une relecture qui échoue
# ne bloque pas le geste d'urgence ; une release illisible ne le bloque pas non plus (l'ancien format).
HOST_RELEASE_READ = $(HOST_SSH) 'docker inspect -f "{{.Name}} {{index .Config.Labels \"org.opencontainers.image.version\"}}" eregion-watch eregion-war-room eregion-bot eregion-restore' > $(1) 2>/dev/null || :
HOST_PUSH_RECHECK = { $(HOST_SSH) 'cat eregion/glorfindel-config.yaml' > $$h1 2>/dev/null || : > $$h1; } && { cmp -s $$h0 $$h1 || { echo "  la config d'Imladris a changé pendant le push (un mode changé dans la console ?) : rien d'envoyé, relancer"; false; }; } && { $(call HOST_RELEASE_READ,$$rel1); } && { cmp -s $$rel $$rel1 || { echo "  Imladris's release changed during the push (one deployed by the CD?): nothing sent, run it again"; false; }; } &&
imladris-push: imladris-known
	@case "$(origin IMLADRIS_CONFIG_FORMAT)" in environment*) echo "IMLADRIS_CONFIG_FORMAT comes from the environment: nothing sent. Give it on the command line: make imladris-push IMLADRIS_CONFIG_FORMAT=autonomy" >&2; exit 1;; esac
	@test -f infra/glorfindel-host/host.env || { echo "infra/glorfindel-host/host.env manquant (voir host.env.example)"; exit 1; }
	@test -n "$(HOST_IP)" || { echo "Pas de VM : make imladris-up d'abord"; exit 1; }
	@.venv/bin/python infra/glorfindel-host/host_env.py --check infra/glorfindel-host/host.env
	@cfg=$$(mktemp); h0=$$(mktemp); h1=$$(mktemp); rel=$$(mktemp); rel1=$$(mktemp); \
	 $(HOST_SSH) 'cat eregion/glorfindel-config.yaml' > $$h0 2>/dev/null || : > $$h0; \
	 $(call HOST_RELEASE_READ,$$rel); \
	 .venv/bin/python infra/glorfindel-host/host_config.py glorfindel-config.yaml $$cfg --h0 $$h0$(if $(filter 1,$(HUMAN_ONLY)), --human-only)$(if $(filter autonomy,$(IMLADRIS_CONFIG_FORMAT)), --to autonomy) --release $$rel && \
	 $(if $(filter 1,$(HUMAN_ONLY)),,$(HOST_PUSH_RECHECK)) \
	 scp -q $(HOST_SSH_OPTS) infra/glorfindel-host/host.env $(HOST_USER)@$(HOST_IP):eregion/.env && \
	 scp -q $(HOST_SSH_OPTS) $$cfg $(HOST_USER)@$(HOST_IP):eregion/glorfindel-config.yaml && \
	 $(HOST_SSH) 'chmod 600 eregion/.env eregion/glorfindel-config.yaml'; \
	 rc=$$?; rm -f $$cfg $$h0 $$h1 $$rel $$rel1; exit $$rc
	@echo "  host.env et glorfindel-config.yaml poussés sur $(HOST_IP)"

# WL1 (#595) : les règles du dépôt pour le banc (CLIENT_RULES, défaut client_rules.bench.yaml)
# fondues dans la couche du client d'Imladris, ~/.glorfindel/client_rules.yaml : lue par ssh, chaque
# règle ajoutée ou remplacée par son nom (les règles approuvées sur Imladris restent), relue comme la
# watch la lira (host_client_rules.py : rien d'envoyé si une règle serait ignorée ou si sa copie de
# la base a dérivé), puis mise en place sur Imladris sous le verrou de la couche, seulement si elle n'a
# pas changé depuis la lecture (une règle approuvée entre-temps : rien n'est remplacé, relancer).
# Puis la watch redémarre (elle lit ses règles au démarrage) et `glorfindel rules` dit ce qui tourne.
CLIENT_RULES ?= infra/glorfindel-host/client_rules.bench.yaml
HOST_LAYER    = .glorfindel/client_rules.yaml
imladris-client-rules: imladris-known
	@test -n "$(HOST_IP)" || { echo "Pas de VM : make imladris-up d'abord"; exit 1; }
	@test -f "$(CLIENT_RULES)" || { echo "$(CLIENT_RULES) manquant"; exit 1; }
	@d=$$(mktemp -d); \
	 { $(HOST_SSH) 'if [ -e $(HOST_LAYER) ]; then cat $(HOST_LAYER); fi' > $$d/seen.yaml || { echo "  couche du client d'Imladris illisible par ssh : rien d'envoyé"; false; }; } && \
	 $(PYTHON) infra/glorfindel-host/host_client_rules.py "$(CLIENT_RULES)" $$d/seen.yaml $$d/client_rules.yaml && \
	 scp -q $(HOST_SSH_OPTS) $$d/seen.yaml $(HOST_USER)@$(HOST_IP):.glorfindel/.client_rules.yaml.seen && \
	 scp -q $(HOST_SSH_OPTS) $$d/client_rules.yaml $(HOST_USER)@$(HOST_IP):.glorfindel/.client_rules.yaml.push && \
	 $(HOST_SSH) 'cd .glorfindel && flock .client_rules.yaml.lock sh -c '"'"'if [ -e client_rules.yaml ]; then cmp -s client_rules.yaml .client_rules.yaml.seen; else ! [ -s .client_rules.yaml.seen ]; fi || { rm -f .client_rules.yaml.seen .client_rules.yaml.push; echo "  la couche du client, sur Imladris, a changé pendant le push (une règle approuvée ?) : rien de remplacé, relancer"; exit 3; }; chmod 600 .client_rules.yaml.push && mv .client_rules.yaml.push client_rules.yaml && rm -f .client_rules.yaml.seen'"'"'' && \
	 echo "  ✓ couche du client écrite sur $(HOST_IP) : ~/$(HOST_LAYER) ; la watch redémarre" && \
	 $(HOST_SSH) 'cd eregion && docker compose restart watch >/dev/null && docker exec eregion-watch glorfindel rules'; \
	 rc=$$?; rm -rf $$d; exit $$rc

# M-3 (#183) : une référence nommée, jamais une branche — REF=<tag ou commit>, exigée (SEC14,
# V-22 : ce chemin construit sur Imladris — le chemin de secours ; il ne construit que ce que
# l'opérateur nomme, jamais « le dernier tag »). Le CD d'Imladris ne construit jamais : il tire l'image
# publiée, vérifiée. SEC-C (audit du 06/11, V-29) : vérifiée ici aussi, sur le poste, avant que rien ne
# parte — le commit de REF sur origin/main, la signature et la provenance de l'image que la CI a publiée
# pour lui (published_image.py proven, cosign épinglé : comme le CD). Une référence sans image publiée
# vérifiée est refusée, sans geste pour passer outre. Puis deploy.sh reçoit REF et ce commit, jamais un
# nom à résoudre seul : la VM refuse si REF y désigne un autre commit. Checkout détaché, image étiquetée
# avec la référence (deploy.sh, envoyé par ssh : celui du poste, quelle que soit la référence déployée).
# REF se donne sur la ligne de commande : une variable REF de l'environnement (un nom
# générique, posé pour autre chose) est refusée, jamais déployée en silence. Le shell la lit
# dans son environnement (EREGION_DEPLOY_REF), jamais recopiée dans la commande avant d'être
# validée, ni développée par make ($(value …), unexport) : « $(…) » n'y est pas exécuté. Une
# REF qui commence par « - » serait une option de deploy.sh (--checkout-only, --show) : refusée.
REF ?=
unexport REF
imladris-start: export EREGION_DEPLOY_REF = $(value REF)
imladris-start: imladris-known
	@test -n "$(HOST_IP)" || { echo "Pas de VM : make imladris-up d'abord"; exit 1; }
	@case "$(origin REF)" in environment*) echo "REF vient de l'environnement (« $$EREGION_DEPLOY_REF ») : rien n'est déployé. La donner sur la ligne de commande : make imladris-start REF=<tag ou commit>." >&2; exit 1;; esac
	@test -n "$$EREGION_DEPLOY_REF" || { echo "REF exigée : make imladris-start REF=<tag ou commit> — ce chemin construit sur Imladris, il ne prend jamais « le dernier tag » (le CD déploie la release publiée, vérifiée). Rien n'est déployé." >&2; exit 1; }
	@case "$$EREGION_DEPLOY_REF" in *[!0-9a-f]*) ;; *) [ $${#EREGION_DEPLOY_REF} -eq 40 ] || { echo "REF « $$EREGION_DEPLOY_REF » : un préfixe de commit — le commit entier (40 caractères) ou un tag v* (SEC-G). Rien n'est déployé." >&2; exit 1; };; esac
	@case "$$EREGION_DEPLOY_REF" in -*|*[!A-Za-z0-9._-]*) echo "REF invalide : « $$EREGION_DEPLOY_REF » (un tag ou un commit)" >&2; exit 1;; esac
	@python3 scripts/published_image.py install-cosign
	@out=$$(python3 scripts/published_image.py proven glorfindel --ref "$$EREGION_DEPLOY_REF" --fetch) \
	   || { echo "✗ l'image publiée de « $$EREGION_DEPLOY_REF » n'est pas vérifiée (ci-dessus) : rien n'est envoyé à Imladris" >&2; exit 1; }; \
	 commit=$$(printf '%s\n' "$$out" | sed -n 's/^commit=//p'); \
	 case "$$commit" in *[!0-9a-f]*|'') echo "✗ commit vérifié illisible : rien n'est envoyé à Imladris" >&2; exit 1;; esac; \
	 [ $${#commit} -eq 40 ] || { echo "✗ commit vérifié illisible : rien n'est envoyé à Imladris" >&2; exit 1; }; \
	 $(HOST_SSH) 'test -f .eregion-host-ready && mkdir -p .eregion/analysis .eregion/console/requests && cd eregion && bash -s -- '"$$EREGION_DEPLOY_REF $$commit" < infra/glorfindel-host/deploy.sh
	@echo ""
	@echo "  ⚠ Arrête le Glorfindel local (make glorfindel-stop) : deux watch sur le même banc = cartes en double ;"
	@echo "    et aucun autre bot avec le même DISCORD_BOT_TOKEN."
	@echo "  Console → make imladris-tunnel-on (le tunnel du poste, 12 h au plus), puis make imladris-url"

imladris-stop: imladris-known
	@$(HOST_SSH) 'cd eregion && docker compose stop'

imladris-logs: imladris-known
	@$(HOST_SSH) 'cd eregion && docker compose logs --tail 100'

# Is everything running? Azure VMs and backups, containers, errors, discovery, bot, cards
# to judge — read-only, one look (infra/glorfindel-host/status.sh).
imladris-status: imladris-known
	@test -n "$(HOST_IP)" || { echo "Pas de VM : make imladris-up d'abord"; exit 1; }
	@HOST_IP=$(HOST_IP) HOST_USER=$(HOST_USER) SSH_OPTS="$(HOST_SSH_OPTS)" HOST_BACKUPS=$(HOST_BACKUPS) bash infra/glorfindel-host/status.sh

# A copy of the VM's ~/.glorfindel on this machine (the verdicts of the observation, the
# memory, the state) — the 30 latest kept. The model cache (~/.cache/chroma) re-downloads.
# MEM2: and the memory by keys (~/.eregion/watch-memory), the watch's alone, when it is there.
imladris-pull: imladris-known
	@test -n "$(HOST_IP)" || { echo "Pas de VM : make imladris-up d'abord"; exit 1; }
	@mkdir -p $(HOST_BACKUPS) && f=$(HOST_BACKUPS)/glorfindel-$$(date -u +%Y%m%dT%H%M%SZ).tgz && \
	 $(HOST_SSH) 'cd $$HOME && tar czf - .glorfindel $$(test ! -d .eregion/watch-memory || echo .eregion/watch-memory)' > $$f && test -s $$f && \
	 ls -1t $(HOST_BACKUPS)/glorfindel-*.tgz | tail -n +31 | xargs -r rm -f && \
	 echo "  ✓ $$f ($$(du -h $$f | cut -f1)) — verdicts, mémoire, état ; les 30 dernières copies gardées"

# Change the model the hosted Glorfindel decides with, in one command: host.env here and the
# VM's .env, then a restart. MODEL=default goes back to the code default (eregion_core/models.py).
# Compare it first (make llm-compare) and run it end to end — README, « Changer de modèle ».
# IA1: then says whether the analysis AI still reasons with another model (analysis/separation.py):
# Glorfindel's model shared with the analysis makes every campaign report refused on Imladris. Its
# advice on a refusal (exit 2) only; an error (1, an image before IA1) is said; never fails.
# OL1: first, host.env with the new model, on a copy, held to the rule of host_env.py --check (the
# key its provider reads): refused, nothing is written, here nor on the VM.
imladris-model: imladris-known
	@test -n "$(MODEL)" || { echo "MODEL=anthropic/<modèle> requis (ou MODEL=default)"; exit 1; }
	@case "$(MODEL)" in *[!A-Za-z0-9._/:-]*) echo "MODEL invalide : $(MODEL)"; exit 1;; esac
	@test -n "$(HOST_IP)" || { echo "Pas de VM : make imladris-up d'abord"; exit 1; }
	@test -f $(HOST_ENV) || { echo "$(HOST_ENV) manquant (make imladris-env)"; exit 1; }
	@c=$$(mktemp); sed '/^GLORFINDEL_LLM_MODEL=/d' $(HOST_ENV) > $$c; \
	 [ "$(MODEL)" = default ] || echo "GLORFINDEL_LLM_MODEL=$(MODEL)" >> $$c; \
	 $(PYTHON) infra/glorfindel-host/host_env.py --check $$c >/dev/null; rc=$$?; rm -f $$c; \
	 [ $$rc -eq 0 ] || { echo "  rien d'écrit, ni ici ni sur Imladris : $(HOST_ENV) doit d'abord porter ce que lit le fournisseur de $(MODEL) (OL1)"; exit 1; }
	@f=$(HOST_ENV); sed -i '/^GLORFINDEL_LLM_MODEL=/d' $$f; \
	 [ "$(MODEL)" = default ] || echo "GLORFINDEL_LLM_MODEL=$(MODEL)" >> $$f
	@$(HOST_SSH) 'cd eregion && sed -i "/^GLORFINDEL_LLM_MODEL=/d" .env && \
	 { [ "$(MODEL)" = default ] || echo "GLORFINDEL_LLM_MODEL=$(MODEL)" >> .env; } && \
	 docker compose --profile bot up -d watch war-room bot >/dev/null 2>&1 && sleep 5 && \
	 docker exec eregion-watch python -c "from eregion_core.models import glorfindel_model; print(\"  ✓ Glorfindel décide maintenant avec\", glorfindel_model())" && \
	 { docker exec eregion-watch python -m analysis.separation; rc=$$?; \
	   [ $$rc -ne 2 ] || echo "  → pose EREGION_ANALYSIS_MODEL=<un autre modèle> dans host.env (ici) et dans ~/eregion/.env (VM), puis docker compose up -d watch — docs/analysis.md"; \
	   [ $$rc -ne 1 ] || echo "  (contrôle de séparation indisponible sur cette image : avant IA1 ?)"; \
	   true; }'

imladris-report: imladris-known
	@$(HOST_SSH) 'docker exec eregion-watch glorfindel report --since $(or $(SINCE),7d)'

# DET1 (#1518) : la détection fiable sur les VM visées, mesurée sur Imladris en lecture seule — les fichiers
# de la watch, et une lecture de Log Analytics par table qu'une VM envoie elle-même (--live) ; aucun modèle.
# VM=<nom> : cette VM seule ; JSON=1 : en JSON. Code de sortie : 0 fiable, 3 inconnu, 1 aveugle ou rien mesuré.
imladris-detection: imladris-known
	@case "$(VM)" in *[!A-Za-z0-9._-]*) echo "invalid VM name: $(VM)"; exit 1;; esac
	@$(HOST_SSH) 'docker exec eregion-watch glorfindel rules reliability --live$(if $(VM), --vm $(VM))$(if $(JSON), --json)'

# IA0 (#167) : le rapport d'une campagne lancée depuis Orodruin, écrit par la watch de la VM.
imladris-campaign-report: imladris-known
	@test -n "$(CAMPAIGN)" || { echo "CAMPAIGN=<id> requis (rendu par orodruin-campaign-plan)"; exit 1; }
	@case "$(CAMPAIGN)" in *[!A-Za-z0-9._-]*) echo "CAMPAIGN invalide : $(CAMPAIGN)"; exit 1;; esac
	@$(HOST_SSH) 'cat eregion/runs/glorfindel/campaigns/$(CAMPAIGN)/report.md 2>/dev/null || { cat eregion/runs/glorfindel/campaigns/$(CAMPAIGN)/report.error 2>/dev/null; echo "pas encore de rapport pour $(CAMPAIGN)"; exit 1; }'

# BL1 (#280) : le temps pour contenir et la part contenue seule d'une campagne, calculés sur Imladris
# depuis ses fichiers (analysis/containment.py) — lecture seule, aucun modèle. FAULT_RUNS= : une
# panne de Gothmog à rattacher en plus ; JSON=1 : en JSON.
imladris-containment: imladris-known
	@test -n "$(CAMPAIGN)" || { echo "CAMPAIGN=<id> requis (rendu par orodruin-campaign-plan)"; exit 1; }
	@case "$(CAMPAIGN)$(FAULT_RUNS)" in *[!A-Za-z0-9._,-]*) echo "CAMPAIGN ou FAULT_RUNS invalide"; exit 1;; esac
	@$(HOST_SSH) 'docker exec eregion-watch python -m analysis.containment runs/glorfindel/campaigns/$(CAMPAIGN)$(foreach r,$(subst $(BL1_COMMA), ,$(FAULT_RUNS)), --fault-run $(r))$(if $(JSON), --json)'

# G1 (#76) : le même taux, sur Imladris, où sont les décisions de la watch — lecture seule, aucun modèle.
imladris-fault-rate: imladris-known
	@case "$(DAYS)" in *[!0-9]*) echo "DAYS invalide : un nombre de jours"; exit 1;; esac
	@$(HOST_SSH) 'docker exec eregion-watch python -m analysis.fault_rate --runs-dir runs --days $(or $(DAYS),30)$(if $(JSON), --json)'

# IML1b : l'URL de la console d'Imladris avec son jeton, toujours (la sortie : l'URL seule) ; le tunnel du
# poste pas armé, une ligne de plus, sur la sortie d'erreur, dit comment l'armer — ou le secours, le tunnel
# au premier plan (IML1c : sur macOS, ou s'il tourne déjà ailleurs, l'URL reste juste).
imladris-url:
	@$(CONSOLE_GUARD) $@
	@test -f $(HOST_ENV) || { echo "$(HOST_ENV) manquant (make imladris-env)"; exit 1; }
	@t="$(CONSOLE_TOKEN)"; test -n "$$t" || { echo "$(NO_CONSOLE_TOKEN)" >&2; exit 1; }; \
	 echo "http://localhost:7007/?token=$$t"; \
	 $(TUNNEL_ACTIVE) || if [ -f "$(MOBILE_UNIT)" ]; then \
	   echo "  ℹ le tunnel du poste vers Imladris n'est pas armé : make imladris-tunnel-on (12 h au plus ; ou make imladris-tunnel au premier plan)" >&2; \
	 else echo "  ℹ le tunnel du poste vers Imladris n'est pas armé (pas posé : make imladris-tunnel-install), puis make imladris-tunnel-on (ou make imladris-tunnel au premier plan)" >&2; fi

# ROT2 (#968) : faire tourner le jeton de la console d'Imladris (scripts/console_rotate.py) — un nouveau
# jeton dans host.env (sa seule ligne : sous EREGION_CONSOLE_TOKEN, à sa place, une ligne de l'ancien nom
# retirée ; écrit à côté en 0600, vérifié par host_env.py --check, puis renommé), posé par make
# imladris-push, la console seule relancée (war-room : la watch et le bot ne bougent pas), le nouveau
# accepté et l'ancien refusé par la sonde de status.sh (curl sur Imladris, le jeton sur son entrée), puis
# le jour de le refaire (le tirage + DAYS, 90 par défaut) noté sur Imladris sous « console-token », que
# son CD rappelle dans #deploy (J-14, J-7, J-1, le jour même). Le jeton n'est jamais affiché : make
# imladris-url le relit. imladris-console-token-note note le jeton en place, compté tiré aujourd'hui, sans
# rien faire tourner. Refusées en session de code : la garde seule d'abord ; la cible -go la refait, puis
# lit l'adresse et la clé d'hôte dans le shell (PAIR_SSH, comme pair-rotate). DAYS : jamais développé par
# make ($(value …)). La pose : make imladris-push, par une variable simple — une ligne de recette qui
# nomme $(MAKE) tournerait même sous make -n.
CONSOLE_ROTATE = python3 scripts/console_rotate.py
CONSOLE_PUSH  := $(MAKE) --no-print-directory imladris-push
imladris-console-rotate-go imladris-console-token-note-go: export EREGION_CONSOLE_DAYS = $(value DAYS)
imladris-console-rotate:
	@$(CONSOLE_ROTATE) guard $@
	@$(MAKE) --no-print-directory $@-go

imladris-console-rotate-go:
	@$(CONSOLE_ROTATE) guard imladris-console-rotate
	@$(PAIR_SSH); EREGION_HOST_SSH="$$ssh_cmd" EREGION_PUSH="$(CONSOLE_PUSH)" $(CONSOLE_ROTATE) rotate --days "$$EREGION_CONSOLE_DAYS"

imladris-console-token-note:
	@$(CONSOLE_ROTATE) guard $@
	@$(MAKE) --no-print-directory $@-go

imladris-console-token-note-go:
	@$(CONSOLE_ROTATE) guard imladris-console-token-note
	@$(PAIR_SSH); EREGION_HOST_SSH="$$ssh_cmd" $(CONSOLE_ROTATE) note --days "$$EREGION_CONSOLE_DAYS"

# Le secours (IML1b) : un poste sans systemd de l'utilisateur (macOS), ou un coup d'œil sans armer les
# 12 h. Affiche l'URL avec son jeton, puis tient le tunnel au premier plan (Ctrl+C pour fermer).
# MOB2 : the guard alone first, before imladris-known (an ssh-keyscan) and $(HOST_IP) (terraform
# output) — the -go target carries them, and runs the guard again.
# SEC-G (audit du 13/11, V-35) : comme le tunnel systemd du poste — -F none (aucun ~/.ssh/config lu :
# ni LocalForward, ni ProxyCommand, ni GatewayPorts glissés ; dans HOST_SSH_OPTS depuis IR1cj), l'écoute
# fixée sur 127.0.0.1, la clé d'hôte épinglée (HOST_SSH_OPTS : StrictHostKeyChecking=yes, HOST_KNOWN_HOSTS
# seul) ; 7007 déjà tenu, ssh sort.
# Sans ~/.ssh/config, la clé vient de l'agent SSH ou de HOST_SSH_KEY.
imladris-tunnel:
	@$(CONSOLE_GUARD) $@
	@$(MAKE) --no-print-directory $@-go

imladris-tunnel-go: imladris-known
	@$(CONSOLE_GUARD) imladris-tunnel
	@! $(TUNNEL_ACTIVE) || { echo "  le tunnel du poste tient déjà 127.0.0.1:7007 (make imladris-tunnel-on) : l'URL, make imladris-url ; l'arrêter, make imladris-tunnel-off" >&2; exit 1; }
	@if [ -f $(HOST_ENV) ]; then t="$(CONSOLE_TOKEN)"; \
	 if [ -n "$$t" ]; then echo "  Console → http://localhost:7007/?token=$$t"; else echo "  ⚠ $(NO_CONSOLE_TOKEN)"; fi; \
	 echo "  (Ctrl+C ferme le tunnel)"; fi
	@ssh $(HOST_SSH_OPTS) -o ExitOnForwardFailure=yes -N -L 127.0.0.1:7007:127.0.0.1:7007 $(HOST_USER)@$(HOST_IP)

imladris-ssh: imladris-known
	@$(HOST_SSH)

# ── Le CD d'Imladris (H1, #244) : la release que Jonathan publie arrive seule sur Imladris ──────────
# infra/glorfindel-host/README.md, « Le CD d'Imladris ». L'agent vit dans ~/.eregion-cd/ sur la VM,
# jamais dans le checkout qu'il déploie ; ses unités systemd s'installent avec sudo, le timer
# désactivé : -cd-check (à blanc), puis -cd-enable. Le webhook de #deploy et la mention viennent
# de ton environnement ou de ~/.config/eregion/discord.env, par stdin — jamais le jeton du bot.
HOST_CD_FILES = infra/glorfindel-host/cd/eregion_cd.py infra/glorfindel-host/cd/install.sh \
                infra/glorfindel-host/cd/eregion-cd.service infra/glorfindel-host/cd/eregion-cd.timer \
                infra/glorfindel-host/deploy.sh scripts/notify_discord.py glorfindel/chat_text.py \
                scripts/published_image.py \
                infra/glorfindel-host/cd/harness_probe.py infra/glorfindel-host/cd/harness-probe.service \
                infra/glorfindel-host/cd/harness-probe.timer infra/glorfindel-host/cd/notoken.sh \
                infra/glorfindel-host/cd/eregion-notoken.service infra/glorfindel-host/cd/eregion-notoken.timer

# Ce qui agit en root sur Imladris, ou décide quelle clé d'hôte ssh croit, vit dans des scripts que le
# CODEOWNERS possède ; le Makefile, qui ne l'est pas (décision du 18/11), ne fait que les appeler, avec
# ce qu'il calcule : l'adresse, l'utilisateur, les options SSH (ssh_opts.sh), les fichiers. Chaque script
# revérifie lui-même ces options (ssh_opts.sh check : la forme épinglée mot pour mot, le known_hosts dédié,
# non vide, qui tient la clé d'Imladris) avant tout geste. La clé d'hôte : imladris-known,
# infra/glorfindel-host/known_host.sh (CDI2, #922). Aucun sudo vers Imladris n'est écrit ici.
# CDI1 (#918) : l'installation, infra/glorfindel-host/cd/install_from_workstation.sh — ses gestes, leur
# ordre, ses refus (cosign, discord.env sous umask 077, installed-from, install.sh en root).
# CDI2 (#922) : le timer allumé, éteint, le CD retiré (sudo systemctl, install.sh --remove),
# infra/glorfindel-host/cd/sudo_from_workstation.sh — le même geste chacun, à l'octet, dans un TTY.
imladris-cd-install: imladris-known
	@HOST_IP="$(HOST_IP)" HOST_USER="$(HOST_USER)" SSH_OPTS="$(HOST_SSH_OPTS)" CD_FILES="$(HOST_CD_FILES)" bash infra/glorfindel-host/cd/install_from_workstation.sh

imladris-cd-check: imladris-known
	@test -n "$(HOST_IP)" || { echo "Pas de VM : make imladris-up d'abord"; exit 1; }
	@$(HOST_SSH) 'python3 .eregion-cd/eregion_cd.py check'

imladris-cd-enable: imladris-known
	@HOST_IP="$(HOST_IP)" HOST_USER="$(HOST_USER)" SSH_OPTS="$(HOST_SSH_OPTS)" bash infra/glorfindel-host/cd/sudo_from_workstation.sh enable

imladris-cd-disable: imladris-known
	@HOST_IP="$(HOST_IP)" HOST_USER="$(HOST_USER)" SSH_OPTS="$(HOST_SSH_OPTS)" bash infra/glorfindel-host/cd/sudo_from_workstation.sh disable

# Le journal du dernier jour, ses 15 dernières lignes (CDJ1, #783). Jamais `--since` avec `-n` : sur
# Imladris (Ubuntu 22.04, systemd 249), journalctl lit alors vers l'avant depuis --since et s'arrête aux
# 15 premières, celles de la veille (mesuré le 13/11) ; `tail` vaut pour toutes les versions.
imladris-cd-status: imladris-known
	@test -n "$(HOST_IP)" || { echo "Pas de VM : make imladris-up d'abord"; exit 1; }
	@$(HOST_SSH) 'python3 .eregion-cd/eregion_cd.py status; echo "  timer : $$(systemctl is-enabled eregion-cd.timer 2>/dev/null || echo absent)"; journalctl -u eregion-cd --since -1d --no-pager -o cat 2>/dev/null | tail -n 15 | sed "s/^/  | /"'

imladris-cd-retry: imladris-known
	@$(HOST_SSH) 'python3 .eregion-cd/eregion_cd.py retry'

# SEC12 : le seul chemin par lequel le CD déploie une release plus ancienne que ce qui tourne —
# demandé sur Imladris, pour ce tag, vérifié comme toute release ; celle qu'il quitte n'est plus reprise
# seule (une nouvelle release, ou -cd-retry). TAG : vX.Y.Z vérifié ici, puis par l'agent (TAG_RE).
imladris-cd-rollback: imladris-known
	@printf '%s' "$(TAG)" | grep -Eq '^v[0-9]+\.[0-9]+\.[0-9]+$$' || { echo "TAG=vX.Y.Z attendu"; exit 2; }
	@$(HOST_SSH) 'python3 .eregion-cd/eregion_cd.py rollback $(TAG)'

imladris-cd-uninstall: imladris-known
	@HOST_IP="$(HOST_IP)" HOST_USER="$(HOST_USER)" SSH_OPTS="$(HOST_SSH_OPTS)" bash infra/glorfindel-host/cd/sudo_from_workstation.sh uninstall

# ── La sonde du modèle (HRN2, #1079) : chaque semaine, la nuit, sur Imladris ─────────────────────────
# infra/glorfindel-host/README.md, « La sonde du modèle ». L'agent et ses unités viennent avec le CD
# (make imladris-cd-install), le timer désactivé : -probe-check (gratuit, aucun appel au modèle), puis
# -probe-enable (un run par semaine, ~1,15 $, plafond 3 $). -probe-run : un run tout de suite (payant).
imladris-probe-check: imladris-known
	@test -n "$(HOST_IP)" || { echo "Pas de VM : make imladris-up d'abord"; exit 1; }
	@$(HOST_SSH) 'python3 .eregion-cd/harness_probe.py check; echo "  timer : $$(systemctl is-enabled harness-probe.timer 2>/dev/null || echo absent)"; ls -1t .glorfindel/harness-probe 2>/dev/null | head -n 3 | sed "s/^/  rapport : /"'

imladris-probe-enable: imladris-known
	@HOST_IP="$(HOST_IP)" HOST_USER="$(HOST_USER)" SSH_OPTS="$(HOST_SSH_OPTS)" bash infra/glorfindel-host/cd/sudo_from_workstation.sh probe-enable

imladris-probe-disable: imladris-known
	@HOST_IP="$(HOST_IP)" HOST_USER="$(HOST_USER)" SSH_OPTS="$(HOST_SSH_OPTS)" bash infra/glorfindel-host/cd/sudo_from_workstation.sh probe-disable

imladris-probe-run: imladris-known
	@test -n "$(HOST_IP)" || { echo "Pas de VM : make imladris-up d'abord"; exit 1; }
	@$(HOST_SSH) 'python3 .eregion-cd/harness_probe.py run'

# TOT1 (#685) : l'exécuteur de restore sur Imladris, par le SSH épinglé (IDENTITY_SSH : ssh_opts.sh check).
#   make imladris-restore-start  son profil `restore` démarré par deploy.sh --restore-start, sur le réseau sans
#       point de jeton (notoken), la preuve de la règle de l'hôte vue d'abord (make imladris-cd-install) ; puis
#       chaque redéploiement le relance s'il tournait (deploy.sh, restore_again). Sa propre garde refuse encore
#       de démarrer si le point de jeton lui répond.
#   make imladris-restore-key  sa clé PUBLIQUE (celle de ses reçus, ~/.eregion/restore-executor/restore_ed25519,
#       tirée à son premier démarrage), lue dans son conteneur : la ligne EREGION_RESTORE_KEY=ed25519:… à poser
#       dans host.env, puis make imladris-push. La watch la tient pour croire ses reçus (AL1) : vide, chaque
#       écriture de l'exécuteur au journal d'activité est une carte critique. Son journal de démarrage la dit aussi.
#   make imladris-restore-code  le secret du code à usage unique tiré sur le poste (comme restore-code), montré
#       une fois, confirmé, puis envoyé sur l'entrée standard du SSH à un conteneur jetable de l'image, sans
#       réseau, qui le pose dans ~/.eregion/restore-executor d'Imladris (python -m glorfindel.restore_code place).
#       Comme identity-act : le garde d'abord, seul ; puis une sous-make développe HOST_IP et vérifie la clé d'hôte.
imladris-restore-start: imladris-known
	@test -n "$(HOST_IP)" || { echo "✗ No Imladris (make imladris-up first): nothing is sent." >&2; exit 1; }
	@$(IDENTITY_SSH) 'cd eregion && bash infra/glorfindel-host/deploy.sh --restore-start'

imladris-restore-key: imladris-known
	@test -n "$(HOST_IP)" || { echo "✗ No Imladris (make imladris-up first): nothing is sent." >&2; exit 1; }
	@$(IDENTITY_SSH) 'docker exec eregion-restore python -m eregion_core.restore_queue public || { echo "✗ The key of the restore executor not read: is it running on Imladris (make imladris-restore-start)? It draws its key at its first start." >&2; exit 1; }'

RESTORE_CODE_PLACE = mkdir -p -m 700 $$HOME/.eregion/restore-executor && docker run --rm -i --network none --read-only --cap-drop ALL --security-opt no-new-privileges:true -v $$HOME/.eregion/restore-executor:/root/.eregion/restore-executor --entrypoint python eregion-glorfindel -m glorfindel.restore_code place || { echo "✗ The secret not placed on Imladris (above): the one before still holds." >&2; exit 1; }
imladris-restore-code:
	@$(PYTHON) scripts/restore_code.py --guard-only
	@$(ORO_SUBMAKE) imladris-restore-code-go

imladris-restore-code-go:
	@$(PYTHON) scripts/restore_code.py --guard-only
	@test -n "$(HOST_IP)" || { echo "✗ No Imladris (HOST_IP): make imladris-up. Nothing is drawn." >&2; exit 1; }
	@$(HOST_KNOWN_CHECK)
	@$(IDENTITY_SSH_CHECK)
	@$(PYTHON) scripts/restore_code.py draw --label imladris | $(IDENTITY_SSH_ARGV) '$(RESTORE_CODE_PLACE)'

# ── Orodruin (O1) — l'hôte d'où les injecteurs agissent ───────────────────────
# État séparé de Celebrimbor et de Glorfindel. Le contrat est relu par la VM elle-même (son
# identité, son réseau) : docs/design/orodruin-contract.md.
ORO_TF        := terraform -chdir=infra/orodruin
ORO_USER      ?= orodruin
# watch_principal_id : l'identité du Glorfindel hébergé, lectrice du canal des fenêtres (partie C).
ORO_WATCH_ID   = $(shell $(HOST_TF) output -no-color -raw principal_id 2>/dev/null | grep -E '^[0-9a-f-]{36}$$')
# WC1 (#523) : WATCH_PRINCIPALS=<id>[,<id>…] — les watches qui écrivent le canal retour et lisent
# les fenêtres (watch_principal_ids) : l'object id du principal de service de la watch d'un poste ou
# d'une équipe, celui d'Imladris s'il doit garder le canal. Vide : la watch d'Imladris seule, comme avant. Sur
# la ligne de commande seulement, vérifiée (orodruin-watch-principals : des GUID, aucun deux fois),
# jamais développée par make ($(value …), unexport — comme REF) ; passée à terraform par le shell.
WATCH_PRINCIPALS ?=
unexport WATCH_PRINCIPALS
ORO_GUID       = [0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}
ORO_WATCH_IDS  = $(if $(value WATCH_PRINCIPALS), -var="watch_principal_ids=$$(printf '%s' "$$EREGION_WATCH_PRINCIPALS" | tr A-F a-f | sed 's/[^,][^,]*/"&"/g; s/.*/[&]/')")
ORO_VARS       = -var-file=../terraform/terraform.tfvars -var="operator_cidr=$$cidr" -var="watch_principal_id=$(ORO_WATCH_ID)"$(ORO_WATCH_IDS)
orodruin-plan orodruin-up orodruin-lock orodruin-down orodruin-watch-principals: export EREGION_WATCH_PRINCIPALS = $(value WATCH_PRINCIPALS)
# SEC5 (V-31) : le sous-réseau et l'IP d'Imladris, admis par le pare-feu du compte du canal — dans
# l'environnement de terraform, jamais sur la ligne affichée (l'id du sous-réseau nomme
# l'abonnement, M124).
ORO_WATCH_SUBNET = $(shell $(HOST_TF) output -no-color -raw subnet_id 2>/dev/null | grep -E '^/subscriptions/')
# OI4 : la même lecture que HOST_IP, muette (--quiet) : vide, orodruin-watch-guard et orodruin-down le disent.
ORO_WATCH_IP   = $(shell $(TF_IP) imladris --quiet $(HOST_TF))
orodruin-plan orodruin-up orodruin-lock orodruin-down: export TF_VAR_watch_subnet_id = $(ORO_WATCH_SUBNET)
orodruin-plan orodruin-up orodruin-lock orodruin-down: export TF_VAR_watch_public_ip = $(ORO_WATCH_IP)
ORO_IP         = $(shell $(TF_IP) orodruin $(ORO_TF))
ORO_SSH        = ssh $(SSH_OPTS) $(ORO_USER)@$(ORO_IP)
ORO_IMAGE     := eregion-annatar:orodruin
# Le conteneur prend l'identité de la VM (aucun secret Azure) ; orodruin.env porte
# l'abonnement, le plafond et la clé du modèle. V-34 (SEC14) : durci comme le compose — la racine
# en lecture seule, /tmp en tmpfs, aucune capacité, aucun gain de privilège ; il n'écrit que dans
# ~/runs. Tout docker run d'un injecteur sur Orodruin passe par ORO_HARDEN.
# SEC18 (N-05) : ~/runs un répertoire par écrivain — Annatar écrit ~/runs/annatar, Gothmog
# ~/runs/gothmog, tous deux ~/runs/orodruin (le journal avant chaque appel, le verrou « un run à la
# fois », les statuts des demandes) ; le lanceur d'une demande, qui lance les deux, les trois. Aucun
# ne monte ~/runs entier, sauf la migration de l'ancienne disposition (ORO_MIGRATE, à orodruin-push).
# Les répertoires créés au nom de l'utilisateur de la VM avant chaque docker run (sinon à root).
ORO_HARDEN     = --read-only --tmpfs /tmp --cap-drop ALL --security-opt no-new-privileges:true
# R2BZ (#608): a dedicated EXEC tmpfs for the stratus run HOME, added ONLY to the annatar run defs
# below (those that may run the control-plane library) — NOT to the shared ORO_HARDEN, which stays
# hardened exactly as docker-compose. /tmp stays noexec; only /stratus-home, where Terraform extracts
# and EXECUTES the providers, is executable. The control/gothmog/contract runs never get it.
ORO_EXEC_HOME  = --tmpfs /stratus-home:exec
ORO_DIRS       = for d in $$HOME/runs/annatar $$HOME/runs/gothmog $$HOME/runs/orodruin; do { test ! -L "$$d" && { test ! -e "$$d" || test -d "$$d"; }; } || { echo "✗ $$d : pas un répertoire (un lien ?), rien ne part (SEC18)" >&2; exit 1; }; mkdir -p "$$d"; done &&
ORO_MOUNT      = -v $$HOME/runs/$(1):/app/runs/$(1)
ORO_RUN        = $(ORO_DIRS) docker run --rm $(ORO_HARDEN) $(ORO_EXEC_HOME) --env-file orodruin.env $(call ORO_MOUNT,annatar) $(call ORO_MOUNT,orodruin) $(ORO_IMAGE)
ORO_RUN_GOTHMOG = $(ORO_DIRS) docker run --rm $(ORO_HARDEN) --env-file orodruin.env $(call ORO_MOUNT,gothmog) $(call ORO_MOUNT,orodruin) $(ORO_IMAGE)
ORO_RUN_CONTRACT = $(ORO_DIRS) docker run --rm $(ORO_HARDEN) --env-file orodruin.env -v $(ORO_SANDBOX_PROOF):$(ORO_SANDBOX_PROOF):ro $(call ORO_MOUNT,orodruin) $(ORO_IMAGE)
ORO_MIGRATE    = docker run --rm $(ORO_HARDEN) -v $$HOME/runs:/app/runs $(ORO_IMAGE) python -m eregion_core.runs_layout migrate /app/runs --orodruin
# R2c pièce 4B : un run Stratus sous l'identité dédiée, par l'échange fédéré, le code tiers DÉTONÉ
# DANS LE BAC À SABLE (pièce 3). D'abord ORO_STRATUS_FETCH tire l'assertion de l'identité gérée
# d'Orodruin pour api://AzureADTokenExchange (un conteneur bref sur le bridge par défaut, l'IMDS
# joignable), l'écrit dans un fichier ; puis le détonateur (ORO_RUN_DETONATOR) tourne les
# sous-processus Stratus sur le réseau eregion-stratus-sandbox — où l'IMDS est DROP (pièce 3), donc
# pas de repli sur l'identité d'Orodruin — avec l'assertion montée en lecture seule et
# EREGION_STRATUS_ASSERTION_FILE qui la nomme, pendant que le moteur (ORO_RUN_ENGINE) garde les
# contrôles sur le bridge. L'abonnement dédié et le client id de Stratus viennent d'orodruin.env
# (sorties R2BGc) ; stratus_run_env (annatar/engines/stratus.py) les tourne en ARM_USE_OIDC.
ORO_SANDBOX_NET = eregion-stratus-sandbox
# R2c decision A : la preuve de la règle DROP (iptables -S DOCKER-USER), écrite côté hôte par le
# service root, montée en lecture seule dans le contrat (read_sandbox la lit, il ne peut pas lire
# iptables lui-même) et dans le run Stratus (son armement la vérifie aussi).
ORO_SANDBOX_PROOF = /run/eregion-sandbox-rules
ORO_STRATUS_ASSERTION = $$HOME/runs/orodruin/stratus-assertion.jwt
ORO_STRATUS_MOUNT = /run/stratus/assertion.jwt
ORO_STRATUS_FETCH = $(ORO_DIRS) docker run --rm $(ORO_HARDEN) --env-file orodruin.env $(ORO_IMAGE) python -m annatar.executors.stratus_assertion > "$(ORO_STRATUS_ASSERTION)" && test -s "$(ORO_STRATUS_ASSERTION)"
# R2c pièce 4 (sidecar) : le moteur (bridge) et le détonateur (bac à sable) se parlent par un
# répertoire partagé — ni réseau entre eux, ni socket docker. L'identité d'Orodruin n'entre jamais
# dans le conteneur où tourne le code tiers de Stratus.
# IPC1 (#1981) : la boîte du run, HORS de ~/runs (que tous les conteneurs d'Orodruin montent en
# écriture : moteurs, Gothmog, contrat), comme le certificat de TEN2c. ORO_IPC_BOX la crée dans la
# ligne de commande de la cible : ~/.eregion-ipc en 700, gardé comme ORO_DIRS (SEC18 : pas un lien,
# un répertoire), puis un répertoire neuf par run (mktemp -d : 700, vide), nommé $$ipc ; un trap le
# retire à la sortie du shell distant, quelle qu'elle soit, après avoir montré le journal du
# détonateur (detonator.log, ses caractères de contrôle rendus visibles par cat -v). Elle n'est
# montée que dans le moteur et le détonateur de ce run (ORO_RUN_ENGINE*, ORO_RUN_DETONATOR*) : le
# moteur, qui relit la porte V1 avant chaque étape, est seul à pouvoir y déposer une demande.
# La garde est entre accolades et enchaînée par && : derrière un « A && », un A en échec garde son
# code et ne passe jamais pour une faute SEC18 de la racine.
ORO_IPC_ROOT = $$HOME/.eregion-ipc
ORO_IPC_BOX = { { test ! -L $(ORO_IPC_ROOT) && { test ! -e $(ORO_IPC_ROOT) || test -d $(ORO_IPC_ROOT); }; } || { echo "✗ $(ORO_IPC_ROOT): not a directory (a link?), nothing starts (SEC18)" >&2; exit 1; }; } && (umask 077 && mkdir -p $(ORO_IPC_ROOT)) && chmod 700 $(ORO_IPC_ROOT) && ipc=$$(mktemp -d $(ORO_IPC_ROOT)/run.XXXXXX) && trap "cat -v $$ipc/detonator.log 2>/dev/null; rm -rf -- $${ipc:?}" EXIT &&
ORO_IPC_HOST = $$ipc
ORO_IPC_MOUNT = /run/stratus-ipc
# V31 (#889) : le détonateur ne reçoit PLUS tout orodruin.env (ni la clé du modèle, ni les canaux,
# ni la clé de la watch, ni l'abonnement du banc) — seulement les noms qu'il lit, filtrés d'orodruin.env
# dans un fichier dérivé (umask 077, ~/.eregion-detonator en 700, hors de ~/runs que les autres
# conteneurs montent en écriture), refait à chaque run. Plan de contrôle : le tenant, l'abonnement et
# le client id de Stratus ; annuaire : le tenant dédié et son application native, plus les identités
# que la garde compare (tenant réel, client ids hérités) ; les deux : l'emplacement des fichiers mis en
# place et les réglages du détonateur. Un grep qui ne trouve rien (rc 1) laisse un fichier vide ;
# orodruin.env illisible (rc 2) arrête le run. Le filtre ne garde qu'une ligne « NOM=valeur » qui
# commence au premier caractère : une ligne indentée ou un nom sans « = », que docker accepterait,
# est écartée, et le run échoue alors fermé, faute du réglage. Le fichier est supprimé dès que docker
# l'a lu (ORO_DETONATOR_ENV_DROP : le détonateur part en -d, docker run l'a lu à son retour), en
# succès comme en échec. IPC1 : il s'écrit APRÈS la garde ORO_DIRS, qui sort en exit 1 avant
# ORO_DETONATOR_ENV_DROP — une garde en échec n'écrit rien ; seul un run coupé net entre l'écriture
# et la suppression le laisse, en 600, jusqu'au suivant qui le réécrit. Le code ne transmet au
# sous-processus qu'une liste fermée de ces noms (annatar/executors/stratus_host.py::INHERITED_ENV,
# plus son identité).
ORO_DETONATOR_DIR_HOST = $$HOME/.eregion-detonator
ORO_DETONATOR_ENV = $(ORO_DETONATOR_DIR_HOST)/detonator.env
ORO_DETONATOR_LAYOUT = EREGION_STRATUS_BINARY|EREGION_STRATUS_HOME|EREGION_STRATUS_PLUGIN_CACHE|EREGION_STRATUS_TERRAFORMRC|EREGION_STRATUS_TARGET|EREGION_STRATUS_DETONATOR_IDLE_S
ORO_DETONATOR_NAMES = ARM_TENANT_ID|EREGION_TENANT_ID|AZURE_TENANT_ID|EREGION_STRATUS_SUBSCRIPTION|EREGION_STRATUS_CLIENT_ID|$(ORO_DETONATOR_LAYOUT)
ORO_DETONATOR_DIR_NAMES = ARM_TENANT_ID|EREGION_TENANT_ID|AZURE_TENANT_ID|ARM_CLIENT_ID|AZURE_CLIENT_ID|EREGION_STRATUS_CLIENT_ID|EREGION_STRATUS_DIR_TENANT|EREGION_STRATUS_DIR_CLIENT_ID|EREGION_STRATUS_DIR_CLIENT_SECRET|$(ORO_DETONATOR_LAYOUT)
ORO_DETONATOR_ENVFILE = (umask 077 && mkdir -p $(ORO_DETONATOR_DIR_HOST) && chmod 700 $(ORO_DETONATOR_DIR_HOST) && { grep -E "^($(ORO_DETONATOR_NAMES))=" orodruin.env || test $$? -eq 1; } > $(ORO_DETONATOR_ENV)) &&
ORO_DETONATOR_ENVFILE_DIR = (umask 077 && mkdir -p $(ORO_DETONATOR_DIR_HOST) && chmod 700 $(ORO_DETONATOR_DIR_HOST) && { grep -E "^($(ORO_DETONATOR_DIR_NAMES))=" orodruin.env || test $$? -eq 1; } > $(ORO_DETONATOR_ENV)) &&
ORO_DETONATOR_ENV_DROP = drc=$$?; rm -f $(ORO_DETONATOR_ENV); test $$drc -eq 0 || exit $$drc;
# Le DÉTONATEUR : le sous-processus Stratus DANS le bac à sable (IMDS bloqué, identité fédérée par
# l'assertion montée), le HOME exécutable pour Terraform ; aucun montage du contrat ni du journal.
ORO_RUN_DETONATOR = $(ORO_DIRS) $(ORO_DETONATOR_ENVFILE) docker run --rm $(ORO_HARDEN) -d --name eregion-stratus-detonator $(ORO_EXEC_HOME) --network $(ORO_SANDBOX_NET) --env-file $(ORO_DETONATOR_ENV) -e EREGION_STRATUS_ASSERTION_FILE=$(ORO_STRATUS_MOUNT) -v $(ORO_STRATUS_ASSERTION):$(ORO_STRATUS_MOUNT):ro -v $(ORO_IPC_HOST):$(ORO_IPC_MOUNT) $(ORO_IMAGE)
# Le MOTEUR : les contrôles sur le BRIDGE (identité d'Orodruin, IMDS joignable) — le contrat
# (l'assertion pour la lecture (b) de read_stratus, la preuve sandbox), la watch, la fenêtre, le
# journal ; chaque phase déléguée au détonateur par EREGION_STRATUS_IPC. JAMAIS --network sandbox.
ORO_RUN_ENGINE = $(ORO_DIRS) docker run --rm $(ORO_HARDEN) --env-file orodruin.env -e EREGION_STRATUS_ASSERTION_FILE=$(ORO_STRATUS_MOUNT) -e EREGION_STRATUS_IPC=$(ORO_IPC_MOUNT) -v $(ORO_STRATUS_ASSERTION):$(ORO_STRATUS_MOUNT):ro -v $(ORO_SANDBOX_PROOF):$(ORO_SANDBOX_PROOF):ro -v $(ORO_IPC_HOST):$(ORO_IPC_MOUNT) $(call ORO_MOUNT,annatar) $(call ORO_MOUNT,orodruin) $(ORO_IMAGE)
# TEN2 (#857) : un run d'ANNUAIRE (entra-id.*) tourne dans le TENANT DÉDIÉ, par l'application native
# de ce tenant — jamais l'identité managée d'Orodruin. On ne TIRE NI ne MONTE l'assertion de la MI
# (pas d'ORO_STRATUS_FETCH) ; le CERTIFICAT de l'application native (délivré HORS du bac à sable par
# Jonathan, G-T3, jamais dans le dépôt) est monté EN LECTURE SEULE dans le SEUL détonateur, nommé par
# EREGION_STRATUS_DIR_CLIENT_CERTIFICATE_PATH. Le code (annatar/executors/stratus_host.py) ne
# transmet au sous-processus cross-tenant qu'une liste fermée de noms (V31 : ni sous du banc, ni
# tenant réel, ni EREGION_STRATUS_* de R2b). Le reste (bac à sable IMDS DROP, IPC, moteur sur le bridge) est inchangé.
# TEN2b : le certificat est un PKCS#12 (.pfx) SANS mot de passe, chiffrement « legacy »
# (openssl pkcs12 -export -legacy). Le même chemin va à ARM_CLIENT_CERTIFICATE_PATH (le fournisseur
# Terraform azuread des techniques d'annuaire, 2.53.1 : un PKCS#12 seulement, jamais un PEM) et à
# AZURE_CLIENT_CERTIFICATE_PATH (le SDK Go : PEM ou PKCS#12, mais pas un PKCS#12 à MAC SHA-256, le
# défaut d'OpenSSL 3 sans -legacy). docs/operations.md, « Le tenant de test dédié ».
# TEN2c : HORS de ~/runs, que tous les autres conteneurs d'Orodruin montent en écriture (ORO_MOUNT :
# moteurs, Gothmog, contrat) ; ~/.eregion-dir (700) n'est monté que dans le détonateur, en lecture seule.
ORO_STRATUS_DIR_CERT = $$HOME/.eregion-dir/dir-client-cert.pfx
ORO_STRATUS_DIR_CERT_MOUNT = /run/stratus/dir-cert.pfx
# NB : l'ordre des arguments diffère volontairement d'ORO_RUN_DETONATOR (env-file avant --network,
# le montage IPC avant celui du certificat) pour que les fragments ancrés par les mutants de R2c
# restent uniques dans le Makefile (scripts/mutant_anchors.py) — même effet docker.
ORO_RUN_DETONATOR_DIR = $(ORO_DIRS) $(ORO_DETONATOR_ENVFILE_DIR) docker run --rm $(ORO_HARDEN) -d --name eregion-stratus-detonator $(ORO_EXEC_HOME) --env-file $(ORO_DETONATOR_ENV) --network $(ORO_SANDBOX_NET) -e EREGION_STRATUS_DIR_CLIENT_CERTIFICATE_PATH=$(ORO_STRATUS_DIR_CERT_MOUNT) -v $(ORO_IPC_HOST):$(ORO_IPC_MOUNT) -v $(ORO_STRATUS_DIR_CERT):$(ORO_STRATUS_DIR_CERT_MOUNT):ro $(ORO_IMAGE)
ORO_RUN_ENGINE_DIR = $(ORO_DIRS) docker run --rm $(ORO_HARDEN) --env-file orodruin.env -e EREGION_STRATUS_IPC=$(ORO_IPC_MOUNT) -v $(ORO_SANDBOX_PROOF):$(ORO_SANDBOX_PROOF):ro -v $(ORO_IPC_HOST):$(ORO_IPC_MOUNT) $(call ORO_MOUNT,annatar) $(call ORO_MOUNT,orodruin) $(ORO_IMAGE)
# PRINCIPAL / VM_ID : pour un kill même si l'état Terraform est illisible.
ORO_PRINCIPAL  = $(or $(PRINCIPAL),$(shell $(ORO_TF) output -no-color -raw principal_id 2>/dev/null))
ORO_VM_ID      = $(or $(VM_ID),$(shell $(ORO_TF) output -no-color -raw vm_id 2>/dev/null))
# Le kill vise l'abonnement du contrat (AZURE_SUBSCRIPTION_ID d'orodruin.env), jamais le contexte
# courant de ta CLI (M-1) ; SUBSCRIPTION= pour le forcer. CHANNEL= : le canal des fenêtres à fermer.
ORO_ENV        = infra/orodruin/orodruin.env
ORO_SUB        = $(or $(SUBSCRIPTION),$(shell sed -n 's/^AZURE_SUBSCRIPTION_ID=//p' $(ORO_ENV) 2>/dev/null))
ORO_BENCH_RG   = $(or $(shell sed -n 's/^EREGION_BENCH_RG=//p' $(ORO_ENV) 2>/dev/null),rg-celebrimbor)
ORO_CHANNEL    = $(or $(CHANNEL),$(shell $(ORO_TF) output -no-color -raw channel_url 2>/dev/null | grep -E '^https://'),$(shell sed -n 's/^EREGION_EXERCISE_CHANNEL=//p' $(ORO_ENV) 2>/dev/null))

orodruin-init:
	$(ORO_TF) init

# V-32 (SEC14) : avant chaque commande vers Orodruin — sa clé d'hôte vérifiée par
# ORO_SSH_FINGERPRINT, ou rien ne part (infra/glorfindel-host/known_host.sh, « required »).
# OI4 : une adresse vide refusée d'abord, sa cause dite par scripts/tf_ip.py : jamais « ssh orodruin@ ».
orodruin-known:
	@ip="$(ORO_IP)"; [ -n "$$ip" ] || { echo "✗ No Orodruin address (ORO_IP empty): nothing is sent." >&2; exit 1; }; \
	 ORO_SSH_FINGERPRINT="$(ORO_SSH_FINGERPRINT)" bash infra/glorfindel-host/known_host.sh "$$ip" "$(ORO_KNOWN_HOSTS)" ORO_SSH_FINGERPRINT required

# SEC19 (N-03) : la clé publique de la watch et son empreinte, à épingler chez les injecteurs —
# EREGION_WATCH_KEY dans infra/orodruin/orodruin.env (puis make orodruin-push), ou dans ton
# environnement pour les injecteurs de ce poste. Jamais la clé privée. watch-key : la watch de ce
# poste (~/.eregion/watch-key, tirée à son premier démarrage) ; imladris-watch-key : celle de
# Imladris, lue dans son conteneur par SSH, clé d'hôte épinglée (V-32).
watch-key:
	@$(PYTHON) -m eregion_core.watch_key public

imladris-watch-key: imladris-known
	@test -n "$(HOST_IP)" || { echo "Pas de VM : make imladris-up d'abord"; exit 1; }
	@$(HOST_SSH) 'docker exec eregion-watch glorfindel watch-key'

# FS1b (#563) : les clés publiques de la console et du bot pour la file d'actions signée, à épingler
# chez la watch — EREGION_QUEUE_KEYS dans .envrc (ce poste) ou dans host.env (Imladris). Tirées au premier
# démarrage de chaque service (la file est le défaut depuis FSD1), dans ~/.eregion/console et ~/.eregion/bot ;
# jamais la clé privée. queue-keys : celles de ce poste ; imladris-queue-keys : celles d'Imladris,
# lues dans leurs conteneurs par SSH, clé d'hôte épinglée (V-32).
# FS1c, FSD1 : sur Imladris, les clés d'abord — `pin … --draw` tire la clé du service dans son propre
# conteneur s'il n'en a pas encore, file éteinte ou non ; la ligne imprimée va dans host.env, puis
# make imladris-push (host_env.py --check refuse la file allumée — son défaut — sans la clé de la console,
# ni sans celle du bot quand il tourne ; EREGION_ACTION_QUEUE=0 : aucun geste de la console ni du bot, la
# CLI de la watch seule — FS1e, #1599). Le bot
# arrêté : sa clé manque, et c'est dit.
queue-keys:
	@$(PYTHON) -m eregion_core.action_queue public

imladris-queue-keys: imladris-known
	@test -n "$(HOST_IP)" || { echo "Pas de VM : make imladris-up d'abord"; exit 1; }
	@$(HOST_SSH) 'c=$$(docker exec eregion-war-room python -m eregion_core.action_queue pin console --draw) || exit 1; b=$$(docker exec eregion-bot python -m eregion_core.action_queue pin bot --draw 2>/dev/null) || { b=; echo "# le bot ne tourne pas sur Imladris : sa clé n est pas épinglée (son Revert sera refusé, no_key_pinned)" >&2; }; echo "EREGION_QUEUE_KEYS=$$c$${b:+,$$b}"'

# IR1ci (#1495 ; docs/design/reponse-identite.md, §9.3, §9.6, gestes 2 et 5) : l'exécuteur d'identité et le
# lecteur de l'annuaire du tenant de test, sur Imladris. Depuis le poste, fenêtre A, par le SSH épinglé
# (imladris-known, vérifié avant tout envoi ; puis ssh_opts.sh check, et ssh isolé comme le tunnel :
# -F none, aucun fichier d'hôtes global, UpdateHostKeys=no, dans HOST_SSH_OPTS — le known_hosts dédié seul) ; sur Imladris,
# infra/glorfindel-host/identity_host.sh, envoyé sur l'entrée standard de ssh (bash -s), sous l'utilisateur de
# la VM, jamais root.
#   make imladris-identity-certs [ROTATE=1]  les deux clés tirées sur Imladris par openssl, chacune dans son
#       répertoire (~/.eregion/identity, monté par identity seul ; ~/.eregion/dir-reader, par la watch seule,
#       en lecture seule) ; une clé déjà tirée est gardée, ROTATE=1 en tire deux neuves. La réponse est lue
#       en mémoire et jugée par infra/glorfindel-host/identity_certs.py : deux certificats exactement, rien à
#       côté, réécrits par openssl, puis écrits — IDENTITY_CERT_OUT et READER_CERT_OUT (vides :
#       ~/eregion-secrets/identity.crt, ~/eregion-secrets/dir-reader.crt), distincts, pour l'apply de la
#       fenêtre B (IR1cc). N'attend pas la release : le code d'Imladris n'y sert pas.
#   make imladris-identity-start              identity sous son profil, sur le réseau sans point de jeton
#       (docker-compose.yml, notoken) ; un geste à la fois, l'instance arrêtée d'abord ; refusé sans sa clé,
#       si l'image d'Imladris ne porte pas l'exécuteur (IR1cf), si la règle DOCKER-USER d'IR1cj (#1502) n'est
#       pas vue posée (sa preuve, /run/eregion-notoken-rules, que l'unité eregion-notoken rafraîchit), ou si
#       le point de jeton ne se tait pas depuis notoken (une sonde). Après la release, host.env poussé et la
#       watch recréée (geste 5) ; ensuite, chaque redéploiement relance identity par ce même geste (deploy.sh).
# ROTATE, IDENTITY_CERT_OUT et READER_CERT_OUT passent au shell par l'environnement, en données ($(value …),
# jamais développés par make ni recopiés dans la commande) : « $(…) », des espaces ou des guillemets y sont
# inertes. Testées à sec : tests/unit/test_identity_place.py.
IDENTITY_CERT_OUT ?=
READER_CERT_OUT   ?=
ROTATE            ?=
unexport IDENTITY_CERT_OUT READER_CERT_OUT ROTATE
# IR1ck : la réponse de certs lue en octets par identity_certs.py draw (jamais par une variable du shell), ses
# destinations vérifiées avant le SSH ; imladris-identity-watch recrée la watch (geste 5) après ses contrôles.
IDENTITY_SSH_ARGV = ssh $(HOST_SSH_OPTS) $(HOST_USER)@$(HOST_IP)
IDENTITY_SSH_CHECK = bash infra/glorfindel-host/ssh_opts.sh check "$(HOST_IP)" "$(HOST_USER)" "$(HOST_SSH_OPTS)"
IDENTITY_SSH = $(IDENTITY_SSH_CHECK) && $(IDENTITY_SSH_ARGV)

imladris-identity-certs: export EREGION_ROTATE = $(value ROTATE)
imladris-identity-certs: export EREGION_IDENTITY_CERT_OUT = $(value IDENTITY_CERT_OUT)
imladris-identity-certs: export EREGION_READER_CERT_OUT = $(value READER_CERT_OUT)
imladris-identity-certs: imladris-known
	@test -n "$(HOST_IP)" || { echo "✗ No Imladris (make imladris-up first): nothing is sent." >&2; exit 1; }
	@case "$$EREGION_ROTATE" in ''|1) ;; *) echo "✗ ROTATE=1, or nothing: nothing is sent." >&2; exit 1;; esac
	@mode=keep; [ "$$EREGION_ROTATE" != 1 ] || mode=rotate; \
	 $(IDENTITY_SSH_CHECK) && \
	 $(PYTHON) infra/glorfindel-host/identity_certs.py draw $$mode -- $(IDENTITY_SSH_ARGV) && \
	 echo "  Next, window B: these two public parts to infra/dir-tenant (IR1cc), make dir-tenant-plan, read, then make dir-tenant-apply."

imladris-identity-start: imladris-known
	@test -n "$(HOST_IP)" || { echo "✗ No Imladris (make imladris-up first): nothing is sent." >&2; exit 1; }
	@$(IDENTITY_SSH) "bash -s -- start" < infra/glorfindel-host/identity_host.sh

imladris-identity-watch: imladris-known
	@test -n "$(HOST_IP)" || { echo "✗ No Imladris (make imladris-up first): nothing is sent." >&2; exit 1; }
	@$(IDENTITY_SSH) "bash -s -- watch" < infra/glorfindel-host/identity_host.sh

# IR1d (#1651, relecture r1) : la clé PUBLIQUE d'identity (celle de ses reçus, ~/.eregion/identity/identity_ed25519,
# tirée à son premier démarrage), lue dans son propre conteneur par le SSH épinglé (IDENTITY_SSH) : une ligne,
# EREGION_IDENTITY_KEY=ed25519:<base64>, à poser dans host.env (la watch l'épingle ; vide, chaque écriture d'identity
# est une carte critique), puis make imladris-push. Jamais la moitié privée : eregion_core/identity_receipts.py
# (public_line) ne lit que la moitié publique ; identity arrêté, rien n'est lu (make imladris-identity-start d'abord).
# Son journal de démarrage dit la même ligne. Testée à sec : tests/unit/test_identity_place.py.
imladris-identity-key: imladris-known
	@test -n "$(HOST_IP)" || { echo "✗ No Imladris (make imladris-up first): nothing is sent." >&2; exit 1; }
	@$(IDENTITY_SSH) 'docker exec eregion-identity python -m eregion_core.identity_receipts public || { echo "✗ The key of identity not read: is identity running on Imladris (make imladris-identity-start)? It draws its key at its first start." >&2; exit 1; }'

# L'empreinte de la clé d'hôte d'Orodruin, lue sur la VM par le plan de contrôle d'Azure (ton az
# login, Run Command) — jamais par SSH, qu'elle sert à vérifier. Une fois par VM (reconstruite :
# une autre clé, relire, poser, retirer ORO_KNOWN_HOSTS) ; à poser dans ton environnement.
orodruin-fingerprint:
	@test -n "$(ORO_VM_ID)" || { echo "✗ Pas d'Orodruin (vm_id) : make orodruin-up, ou VM_ID=" >&2; exit 1; }
	@$(call FINGERPRINT_OF,$(ORO_VM_ID),ORO_SSH_FINGERPRINT)

# INJ1 (#1586) : l'identité d'Orodruin pour la levée (LEV3, GLORFINDEL_INJECTOR_PRINCIPALS) — la sortie
# principal_id de son état (ORO_PRINCIPAL ; PRINCIPAL= pour la forcer), en minuscules : la ligne à poser dans
# ton .envrc, puis make imladris-env (un host.env neuf) ou make imladris-env-injector (un Imladris en place).
# Lue par l'environnement, jamais recopiée dans la commande (un état qui dirait autre chose qu'un GUID n'est
# pas exécuté) ; refusée si l'état ne se lit pas ou si ce n'est pas un GUID. Rien ne s'écrit nulle part.
orodruin-principal: export EREGION_ORO_PRINCIPAL = $(ORO_PRINCIPAL)
orodruin-principal:
	@test -n "$$EREGION_ORO_PRINCIPAL" || { echo "✗ No identity of Orodruin: the state of infra/orodruin cannot be read here (make orodruin-init), or PRINCIPAL=<object id>" >&2; exit 1; }
	@p=$$(printf '%s' "$$EREGION_ORO_PRINCIPAL" | tr A-F a-f); \
	 printf '%s\n' "$$p" | grep -Eqx '$(ORO_GUID)' || { echo "✗ The identity of Orodruin read is no object id (GUID): nothing to set" >&2; exit 1; }; \
	 echo "export GLORFINDEL_INJECTOR_PRINCIPALS=$$p"

# SEC7 (relecture de SEC5) : sans l'état de glorfindel-host lisible sur ce poste, l'identité et le
# sous-réseau d'Imladris seraient vides, et le plan retirerait la lecture du canal par la watch et
# l'accès de son sous-réseau. NO_WATCH=1 : un Orodruin sans Glorfindel hébergé, voulu — 1 seulement
# (NO_WATCH=0, ou toute autre valeur, ne contourne rien).
# WC1 : WATCH_PRINCIPALS ne retire pas non plus le canal à Imladris sans le dire — Imladris lisible ici et absent
# de la liste : refusé, sauf NO_WATCH=1 (sans Imladris : WATCH_PRINCIPALS=<id> NO_WATCH=1).
orodruin-watch-guard: orodruin-watch-principals
	@if [ "$(NO_WATCH)" != 1 ] && { [ -z "$(ORO_WATCH_ID)" ] || [ -z "$(ORO_WATCH_SUBNET)" ]; }; then \
	  echo "✗ L'état de infra/glorfindel-host ne se lit pas ici (principal_id, subnet_id) : le plan retirerait" >&2; \
	  echo "  à la watch hébergée la lecture du canal et l'accès de son sous-réseau. make imladris-init" >&2; \
	  echo "  sur ce poste, ou NO_WATCH=1 pour un Orodruin sans Glorfindel hébergé." >&2; exit 1; fi
	@if [ -n "$$EREGION_WATCH_PRINCIPALS" ] && [ "$(NO_WATCH)" != 1 ] \
	   && ! printf ',%s,' "$$EREGION_WATCH_PRINCIPALS" | tr A-F a-f | grep -qF ",$(ORO_WATCH_ID),"; then \
	  echo "✗ WATCH_PRINCIPALS ne nomme pas la watch hébergée (Imladris) : le plan lui retirerait le canal retour et" >&2; \
	  echo "  la lecture des fenêtres. Ajoute son identité (terraform -chdir=infra/glorfindel-host output principal_id)," >&2; \
	  echo "  ou NO_WATCH=1 pour un Orodruin sans Glorfindel hébergé." >&2; exit 1; fi
	@$(ORO_WATCH_IP_NOTE)

# OI4 : TF_VAR_watch_public_ip vide (l'IP d'Imladris ne se lit pas ici), dit avec sa cause, sans rien
# refuser : le module la retire alors de ip_rules (compact), et le pare-feu du compte du canal n'admet
# Imladris que par son sous-réseau ; le comportement de Terraform ne change pas. Rien avec NO_WATCH=1.
ORO_WATCH_IP_NOTE = if [ "$(NO_WATCH)" != 1 ] && [ -z "$(ORO_WATCH_IP)" ]; then \
	  $(TF_IP) imladris $(HOST_TF) >/dev/null; \
	  echo "  TF_VAR_watch_public_ip empty: the channel account's firewall will admit Imladris by its subnet" >&2; \
	  echo "  only (enough if it is in the channel's region). Going on." >&2; fi

# WC1 : WATCH_PRINCIPALS vérifiée avant tout plan — donnée sur la ligne de commande, des object ids
# (GUID) séparés par des virgules, aucun deux fois ; sinon rien ne part.
orodruin-watch-principals:
	@case "$(origin WATCH_PRINCIPALS)" in environment*) [ -z "$$EREGION_WATCH_PRINCIPALS" ] || { echo "WATCH_PRINCIPALS vient de l'environnement : rien n'est fait. La donner sur la ligne de commande : make orodruin-plan WATCH_PRINCIPALS=<id>[,<id>…]." >&2; exit 1; };; esac
	@[ -z "$$EREGION_WATCH_PRINCIPALS" ] || printf '%s' "$$EREGION_WATCH_PRINCIPALS" | tr '\n' ' ' | grep -Eqx '$(ORO_GUID)(,$(ORO_GUID))*' \
	  || { echo "✗ WATCH_PRINCIPALS invalide : des object ids d'Entra ID (GUID) séparés par des virgules, sans espace — rien n'est fait." >&2; exit 1; }
	@[ -z "$$EREGION_WATCH_PRINCIPALS" ] || [ -z "$$(printf '%s\n' "$$EREGION_WATCH_PRINCIPALS" | tr A-F a-f | tr , '\n' | sort | uniq -d)" ] \
	  || { echo "✗ WATCH_PRINCIPALS nomme une identité deux fois : rien n'est fait." >&2; exit 1; }

orodruin-plan: orodruin-init orodruin-watch-guard
	$(STRATUS_GUARD) $(OPERATOR_CIDR_READ) $(ORO_TF) plan $(ORO_VARS)

# Premier apply : sortie ouverte, le temps d'installer Docker. Ensuite orodruin-lock.
# YES=1 : sans confirmation (-auto-approve), pour un lancement non interactif.
orodruin-up: orodruin-init orodruin-watch-guard
	$(STRATUS_GUARD) $(OPERATOR_CIDR_READ) $(ORO_TF) apply $(ORO_VARS) -var="egress_locked=false"$(if $(YES), -auto-approve)
	@echo "" && echo "  VM prête quand ~/.orodruin-ready existe (make orodruin-ssh) ; puis make orodruin-lock"

orodruin-lock: orodruin-init orodruin-watch-guard
	$(STRATUS_GUARD) $(OPERATOR_CIDR_READ) $(ORO_TF) apply $(ORO_VARS)$(if $(YES), -auto-approve)

# CI3 : l'image d'Annatar que la CI a publiée (publish.yml), jamais construite ici. Sur ce poste :
# son digest lu sur GHCR pour le commit de REF (un tag, ou un commit de main ; sans REF, le dernier
# tag v*), sa signature et sa provenance vérifiées par cosign (le workflow de publication, sur
# main, à ce commit). OI1 (#488) : son archive OCI construite à partir des blobs du registre, lus
# sans jeton sous ce digest — le manifeste, sa configuration, ses couches, chacun vérifié par son
# sha256 et sa taille avant d'y entrer —, jamais par le docker save de ce poste (sous Docker
# Desktop, il rendait une image tirée sans configuration ni couches). Puis chargée par SSH : la
# sortie d'Orodruin reste fermée (son contrat). L'image arrive sous un tag d'attente
# (eregion-annatar:incoming) et ne devient eregion-annatar:orodruin que si elle se relit sur
# Orodruin comme le manifeste prouvé l'annonce (son id, ses couches, son utilisateur, son commit) —
# sinon elle est retirée, rien n'a changé. ~/.eregion-image est effacé avant, et n'est écrit
# (« commit digest ») qu'au succès. REF se donne sur la ligne de commande, comme pour
# imladris-start. UID 1000 = l'utilisateur de la VM. L'archive : un répertoire temporaire de
# ce poste (TMPDIR ; ~630 Mo), retiré à la fin.
# SEC-C (audit du 06/11, V-24) : jamais une release plus ancienne que la plus haute déjà poussée et vérifiée
# — le plancher : l'image en service sur Orodruin (~/.eregion-image, lue d'abord, comme OI3 la lit) et la
# mémoire de ce poste (~/.eregion/orodruin_floor.json, relevée à chaque poussée réussie, jamais baissée),
# qui tient encore quand Orodruin a été reconstruit. Le retour arrière se demande : ROLLBACK=1, avec REF,
# sur la ligne de commande — dit dans la sortie. Sans REF : la plus haute release dont l'image publiée est
# vérifiée, jamais un tag local cru sur son nom. L'image en service illisible (docker, ssh) : rien ne part.
# OI2 (#490) : relue, elle démarre une fois avant son tag — un run de contrôle qui ne lance que true,
# sans réseau, sans tirer, sans rien de l'hôte (ni montage, ni orodruin.env), durci comme les
# injecteurs (ORO_HARDEN), borné (ORO_CHECK_TIMEOUT secondes, KILL 10 s après). Au magasin
# containerd, docker image inspect lit la configuration : seul un conteneur créé prouve les couches
# présentes et dépaquetées. Un échec : l'image est retirée, la cause dite, :orodruin n'a pas changé.
ORO_INCOMING  := eregion-annatar:incoming
ORO_CHECK_NAME := eregion-annatar-check
ORO_CHECK_TIMEOUT := 120
# Dans la commande distante, le délai sort des apostrophes : EREGION_CHECK_TIMEOUT, validé avant (des
# chiffres), jamais développé par make ($(value …), unexport — comme REF) : « $(…) » n'y est pas exécuté.
unexport ORO_CHECK_TIMEOUT
ORO_CHECK_RUN  =timeout -k 10 '"$$EREGION_CHECK_TIMEOUT"' docker run --rm $(ORO_HARDEN) --pull never --network none --no-healthcheck --name $(ORO_CHECK_NAME) --entrypoint true $(ORO_INCOMING)
unexport ROLLBACK
ORO_ROLLBACK_OK = case "$(origin ROLLBACK)" in environment*) echo "ROLLBACK vient de l'environnement : rien n'est fait. Sur la ligne de commande : make $@ REF=<tag> ROLLBACK=1" >&2; exit 1;; esac; \
	case "$$EREGION_ROLLBACK" in ''|1) ;; *) echo "ROLLBACK invalide : « $$EREGION_ROLLBACK » (ROLLBACK=1, ou rien)" >&2; exit 1;; esac; \
	[ -z "$$EREGION_ROLLBACK" ] || [ -n "$$EREGION_DEPLOY_REF" ] || { echo "ROLLBACK=1 demande REF=<la release visée> : rien n'est fait" >&2; exit 1; }
orodruin-push orodruin-update orodruin-start: export EREGION_ROLLBACK = $(value ROLLBACK)
orodruin-push: export EREGION_DEPLOY_REF = $(value REF)
orodruin-push: export EREGION_CHECK_TIMEOUT = $(value ORO_CHECK_TIMEOUT)
orodruin-push: orodruin-known
	@test -f infra/orodruin/orodruin.env || { echo "!! infra/orodruin/orodruin.env manquant (copier orodruin.env.example)"; exit 1; }
	@case "$(origin REF)" in environment*) echo "REF vient de l'environnement (« $$EREGION_DEPLOY_REF ») : rien n'est envoyé. La donner sur la ligne de commande : make orodruin-push REF=<tag ou commit> (REF= : le dernier tag v*)." >&2; exit 1;; esac
	@case "$$EREGION_DEPLOY_REF" in -*|*[!A-Za-z0-9._-]*) echo "REF invalide : « $$EREGION_DEPLOY_REF » (un tag ou un commit)" >&2; exit 1;; esac
	@case "$$EREGION_CHECK_TIMEOUT" in ''|0*|*[!0-9]*) echo "ORO_CHECK_TIMEOUT invalide : « $$EREGION_CHECK_TIMEOUT » (des secondes, au moins 1)" >&2; exit 1;; esac
	@$(ORO_ROLLBACK_OK)
	@git fetch -q --tags origin
	@python3 scripts/published_image.py install-cosign
	@tmp=$$(mktemp -d) || exit 1; trap 'rm -rf "$$tmp"' EXIT; trap 'rm -rf "$$tmp"; exit 130' INT TERM HUP; \
	 { rc=0; $(ORO_SSH) $(ORO_IMAGE_READ) 2>/dev/null || rc=$$?; echo $$rc > "$$tmp/rc"; } | head -c $(ORO_READ_MAX) > "$$tmp/read"; $(ORO_AGE_ARGS); \
	 [ $$# -gt 0 ] || { echo "✗ l'image en service ne se lit pas (docker ou ssh, code $$rc) : son plancher non plus, rien n'est envoyé" >&2; exit 1; }; \
	 out=$$(python3 scripts/published_image.py archive annatar --ref "$$EREGION_DEPLOY_REF" --tag $(ORO_INCOMING) --out "$$tmp" "$$@" $${EREGION_ROLLBACK:+--rollback}) \
	   || { echo "✗ rien n'est envoyé : eregion-annatar:orodruin n'a pas changé" >&2; exit 1; }; \
	 echo "$$out"; digest=$$(echo "$$out" | sed -n 's/^digest=//p'); commit=$$(echo "$$out" | sed -n 's/^commit=//p'); \
	 $(ORO_SSH) 'rm -f .eregion-image' || exit 1; \
	 $(ORO_SSH) 'docker rm -f $(ORO_CHECK_NAME) >/dev/null 2>&1; docker image rm $(ORO_INCOMING) >/dev/null 2>&1; true'; \
	 if $(ORO_SSH) 'docker load' < "$$tmp/image.tar" \
	    && { $(ORO_SSH) 'docker image inspect $(ORO_INCOMING)' > "$$tmp/inspect.json"; \
	         python3 scripts/published_image.py loaded annatar --digest "$$digest" --expect-file "$$tmp/expect.json" --inspect "$$tmp/inspect.json"; }; then \
	   rc=0; $(ORO_SSH) '$(ORO_CHECK_RUN)' || rc=$$?; \
	   if [ "$$rc" != 0 ]; then \
	     $(ORO_SSH) 'timeout 30 docker rm -f $(ORO_CHECK_NAME) >/dev/null 2>&1; docker image rm $(ORO_INCOMING) >/dev/null 2>&1'; \
	     case $$rc in 124|137) why="délai de $$EREGION_CHECK_TIMEOUT s dépassé";; 125) why="docker n'a pas pu créer le conteneur : une couche absente ou non dépaquetée ?";; \
	       126|127) why="true ne s'exécute pas dans l'image";; 255) why="ssh n'a pas abouti";; *) why="code $$rc";; esac; \
	     echo "✗ l'image vérifiée ne démarre pas sur Orodruin (run de contrôle sans réseau : $$why) : retirée, eregion-annatar:orodruin n'a pas changé" >&2; \
	     exit 1; fi; \
	   $(ORO_SSH) 'docker tag $(ORO_INCOMING) $(ORO_IMAGE) && docker image rm $(ORO_INCOMING) >/dev/null' \
	   && echo "$$commit $$digest" | $(ORO_SSH) 'cat > .eregion-image' \
	   || { $(ORO_SSH) 'docker image rm $(ORO_INCOMING) >/dev/null 2>&1'; \
	        echo "✗ l'image vérifiée n'a pas fini son arrivée (son tag, ou ~/.eregion-image) : ~/.eregion-image reste absent" >&2; exit 1; }; \
	   ref=$$(echo "$$out" | sed -n 's/^ref=//p'); \
	   python3 scripts/published_image.py raise-floor annatar --ref "$$ref" --commit "$$commit" \
	     || echo "  ⚠ le plancher de ce poste n'a pas été relevé (ci-dessus) : l'image est en place" >&2; \
	 else $(ORO_SSH) 'docker image rm $(ORO_INCOMING) >/dev/null 2>&1'; \
	   echo "✗ l'image arrivée sur Orodruin n'est pas celle vérifiée : retirée, eregion-annatar:orodruin n'a pas changé" >&2; \
	   exit 1; fi
	scp $(SSH_OPTS) infra/orodruin/orodruin.env $(ORO_USER)@$(ORO_IP):orodruin.env
	$(ORO_SSH) '$(ORO_MIGRATE)'

# Le chemin de développement, dit comme tel : l'image construite sur ce poste, jamais vérifiée —
# pour essayer une branche sur Orodruin avant sa fusion. ~/.eregion-image le dit (« dev »). Le seul
# chemin qui porte Stratus (le staging, COPY par annatar/Dockerfile) : refusé avant le build sans un
# scan frais et accepté de ce staging (SBM1, scripts/stratus_sbom.py gate).
orodruin-push-dev: orodruin-known
	@test -f infra/orodruin/orodruin.env || { echo "!! infra/orodruin/orodruin.env manquant (copier orodruin.env.example)"; exit 1; }
	@echo "  ⚠ image construite ici, NON vérifiée (développement) — make orodruin-push pour l'image publiée"
	@python3 scripts/stratus_sbom.py gate
	docker build -f annatar/Dockerfile --build-arg UID=1000 --build-arg GID=1000 -t $(ORO_IMAGE) .
	docker save $(ORO_IMAGE) | gzip | $(ORO_SSH) 'gunzip | docker load'
	echo "dev $$(git rev-parse HEAD)" | $(ORO_SSH) 'cat > .eregion-image'
	scp $(SSH_OPTS) infra/orodruin/orodruin.env $(ORO_USER)@$(ORO_IP):orodruin.env
	$(ORO_SSH) '$(ORO_MIGRATE)'

# OI3 (#522) : l'image en service sur Orodruin, lue en lecture seule par SSH — docker qui répond (code 5 :
# il ne répond pas, rien ne se lit : on s'arrête, jamais pris pour une image absente), les étiquettes de
# son tag (version, révision ; code 4 : le tag absent), puis ~/.eregion-image (code 3 : absent ; au plus
# 4 Ko), bornée aussi sur ce poste (ORO_READ_MAX) —, comparée sur ce poste à la dernière release
# (published_image.py age : le plus haut tag v* par ordre de version, puis par commit dans l'histoire
# de git, jamais deux chaînes ; un marqueur vérifié dont le tag dit un autre commit : illisible). Ses
# états : equal ; older, absent, unreadable (remplacée par orodruin-start) ; newer, dev, diverged
# (gardée : jamais remplacée sans qu'on le demande).
ORO_IMAGE_READ = 'docker info >/dev/null 2>&1 || exit 5; l=$$(docker image inspect -f "{{index .Config.Labels \"org.opencontainers.image.version\"}} {{index .Config.Labels \"org.opencontainers.image.revision\"}}" $(ORO_IMAGE) 2>/dev/null) || exit 4; printf "%s\n" "$$l" | head -c 200 | tr -d "\n"; echo; test -e .eregion-image || exit 3; head -c 4096 .eregion-image'
# Sur ce poste, la lecture est bornée (head -c, son code de sortie à part dans $$tmp/rc), puis son code
# devient les options de published_image.py age. Une autre fin : docker ne répond pas (5), ou ssh n'a
# pas abouti.
ORO_READ_MAX   = 4400
ORO_AGE_ARGS   = rc=$$(cat "$$tmp/rc" 2>/dev/null || echo 255); case $$rc in 0) set -- --read "$$tmp/read";; 3) set -- --read "$$tmp/read" --no-marker;; 4) set -- --no-image;; *) set --;; esac
ORO_AGE_STATE  = state=$$(printf '%s\n' "$$out" | sed -n 's/^state=//p'); release=$$(printf '%s\n' "$$out" | sed -n 's/^release=//p')
# Le make d'une étape suivante (orodruin-update, orodruin-push), jamais écrit $(MAKE) dans la
# recette : make -n exécuterait cette ligne (et démarrerait la VM, enverrait l'image) au lieu de la montrer.
ORO_SUBMAKE    = $(MAKE) --no-print-directory
# FLK6 (#1252) : cosign, posé sur ce poste avant de lire la dernière release vérifiée (orodruin-update,
# orodruin-check) — téléchargé une fois depuis la release de sigstore, gardé seulement si son sha256 est
# celui épinglé (published_image.py install-cosign). Posée par `=` : une valeur venue de l'environnement
# ne la remplace pas (sauf sous `make -e`, ou par MAKEFLAGS), la ligne de commande seule la remplace — les
# tests y mettent un faux qui note son appel, sans réseau. Rien ne s'en trouve affaibli : la comparaison
# qui suit (published_image.py age) n'emploie que le cosign épinglé, et refuse sans lui.
ORO_COSIGN_INSTALL = python3 scripts/published_image.py install-cosign

# L'image en service est dite avant le verdict, en avertissement : une image plus ancienne n'empêche
# pas d'être armé, et le code de sortie reste celui du contrat.
orodruin-check: orodruin-known
	@timeout 30 git fetch -q --tags origin 2>/dev/null || echo "  ⚠ git fetch impossible : la dernière release est celle que ce poste connaît" >&2
	@$(ORO_COSIGN_INSTALL) >/dev/null || echo "  ⚠ cosign absent : la dernière release vérifiée ne se lit pas" >&2
	@tmp=$$(mktemp -d) || exit 0; trap 'rm -rf "$$tmp"' EXIT; \
	 { rc=0; $(ORO_SSH) $(ORO_IMAGE_READ) 2>/dev/null || rc=$$?; echo $$rc > "$$tmp/rc"; } | head -c $(ORO_READ_MAX) > "$$tmp/read"; $(ORO_AGE_ARGS); \
	 [ $$# -gt 0 ] || { echo "  ⚠ l'image en service ne se lit pas (docker ou ssh, code $$rc)" >&2; exit 0; }; \
	 out=$$(python3 scripts/published_image.py age annatar "$$@") || { echo "  ⚠ l'image en service ne se compare pas à la dernière release (ci-dessus)" >&2; exit 0; }; \
	 $(ORO_AGE_STATE); case "$$release" in ''|-*|*[!A-Za-z0-9._-]*) exit 0;; esac; \
	 case "$$state" in older) w="plus ancienne";; absent) w="absente";; unreadable) w="illisible";; *) w="";; esac; \
	 [ -z "$$w" ] || echo "  ⚠ image $$w : make orodruin-start ou make orodruin-push REF=$$release (un avertissement : le contrat suit)" >&2
	$(ORO_SSH) '$(ORO_RUN_CONTRACT) python -m eregion_core.orodruin'

# IDI1 (#546) : une identité d'Entra ID est-elle inscrite, et que peut-on y jouer — lu depuis
# Orodruin, par son identité et son orodruin.env (EREGION_TENANT_ID, EREGION_OPERATOR_OBJECT_ID,
# EREGION_PROTECTED_IDENTITIES). ID=<object id de l'application> sur la ligne de commande : vérifié
# (un GUID, rien d'autre) avant tout ssh, jamais développé par make (passé par l'environnement).
# L'ID est vérifié d'abord (orodruin-identity-id), la clé d'hôte ensuite (orodruin-known), puis le ssh.
# BNC1 (#682) : le banc lisible par la machine, en lecture seule partout (docs/banc-t1486.md, étapes 0
# et 8). bench-preflight : toute l'étape 0 en un verdict, une ligne ✓/⚠/✗ par contrôle, code 1 sur un
# ✗ (scripts/bench_preflight.py) ; bench-report : la chronologie d'un run, en Markdown et en JSON
# (runs/bench/<run_id>.json, ou OUT=), scripts/bench_report.py. Aucun identifiant affiché. Les commandes
# ssh d'Imladris et d'Orodruin passent par l'environnement du script, jamais affichées ; TARGET, RUN, OUT et
# POINT_MAX_H aussi, jamais développés par make ($(value …), unexport — comme REF), vérifiés par le
# script. Le contrat d'Orodruin y est lu sans être publié (check() dans son conteneur durci, sans montage).
# SEC-C (audit du 06/11, V-26) : la clé d'hôte d'Imladris vérifiée d'abord (imladris-known) — sans
# HOST_SSH_FINGERPRINT, rien ne part, et known_host.sh dit comment la lire.
unexport TARGET RUN OUT POINT_MAX_H
bench-preflight bench-report: export BENCH_H0_SSH = $(HOST_SSH)
bench-preflight bench-report: export BENCH_TARGET = $(value TARGET)
bench-preflight: export BENCH_ORO_SSH = $(ORO_SSH)
bench-preflight: export BENCH_ORO_RUN = docker run --rm $(ORO_HARDEN) $(ORO_EXEC_HOME) --env-file orodruin.env $(ORO_IMAGE)
bench-preflight: export BENCH_POINT_MAX_H = $(value POINT_MAX_H)
bench-report: export BENCH_RUN = $(value RUN)
bench-report: export BENCH_OUT = $(value OUT)
bench-preflight: imladris-known
	@$(PYTHON) scripts/bench_preflight.py

bench-report: imladris-known
	@$(PYTHON) scripts/bench_report.py

# MOB1 (#686) : piloter le banc depuis le téléphone — l'opérateur tape toujours la commande sur son
# poste, seul le chemin téléphone → poste change (docs/demarrer/mobile.md). Orodruin n'écoute toujours
# que le SSH du poste (DRL1), rien ne change sur Imladris. La console d'Imladris passe par le tunnel SSH que le
# téléphone ouvre lui-même vers le 127.0.0.1:7007 du poste, où make imladris-tunnel tient celui d'Imladris.
# bench-run : le préflight (un ✗, rien ne part), la demande d'un fil SCENARIO → TARGET (l'id de la VM lu
# sur Azure), le nom de la cible tapé dans un terminal, destructif ou non, puis la demande portée sur
# Orodruin, qui la rejuge et la lance (comme orodruin-exercise), puis bench-report pour chaque run, une fois
# son cycle écrit sur Imladris (relu, 10 min au plus : BNC3a) (scripts/bench_run.py). bench-restore : le
# restore du poste, sous la paire du poste (TOT1e : la sienne, jamais celle de la console), le nom de la VM
# tapé dans un terminal, --before le T0 du run (son attack_started, SEC4c : runs/bench/<run_id>.json, RUN=,
# ou le seul rapport de TARGET) sauf BEFORE=, toujours --keep-isolated (la levée est celle d'Imladris), à blanc
# d'abord, puis le rapport du run, qui suit la levée par Imladris, en lecture, 30 min au plus (BNC3a)
# (scripts/bench_restore.py). DRY_RUN=1 : rien n'est envoyé ni restauré.
# Le garde : tous deux refusent dans une session d'agent (EREGION_AGENT_SESSION, le worktree d'un lot) ;
# bench-restore refuse aussi sans la paire du poste, au même garde, avant tout le reste (TOT1e).
# bench-run et bench-restore ne développent avant lui que $(origin …) et $(PYTHON) : le garde tourne seul,
# puis une sous-make lance la cible -go. Les cibles -go sont internes : appelées directement, make y
# développe d'abord leurs export — HOST_IP et ORO_IP, lus par terraform output dans l'état local d'Imladris et
# d'Orodruin, rien d'autre — puis refont le contrôle d'origine et le garde, puis vérifient la clé d'hôte
# d'Imladris (HOST_KNOWN_CHECK, SEC-C : sans HOST_SSH_FINGERPRINT, rien ne part), puis le script refait
# le garde avant tout ssh, az ou scp. TARGET, SCENARIO, BEFORE, RUN, POINT_MAX_H : sur la ligne de commande, jamais de
# l'environnement (dans la sous-make, ils restent « command line »), jamais développés par make,
# vérifiés par le script.
unexport SCENARIO BEFORE
MOB1_ORIGIN = case "$(origin TARGET) $(origin SCENARIO) $(origin BEFORE) $(origin RUN) $(origin POINT_MAX_H)" in *environment*) echo "TARGET, SCENARIO, BEFORE, RUN ou POINT_MAX_H vient de l'environnement : rien n'est fait. Sur la ligne de commande : make $(@:-go=) TARGET=<vm> …" >&2; exit 1;; esac
bench-run bench-restore:
	@$(MOB1_ORIGIN)
	@$(PYTHON) scripts/$(subst -,_,$@).py --guard-only
	@$(ORO_SUBMAKE) $@-go

bench-run-go bench-restore-go: export BENCH_H0_SSH = $(HOST_SSH)
bench-run-go: export BENCH_ORO_SSH = $(ORO_SSH)
bench-run-go: export BENCH_ORO_RUN = docker run --rm $(ORO_HARDEN) $(ORO_EXEC_HOME) --env-file orodruin.env $(ORO_IMAGE)
bench-run-go: export BENCH_ORO_RUN_REQUEST = $(ORO_RUN_REQUEST)
bench-run-go: export BENCH_SCENARIO = $(value SCENARIO)
bench-run-go: export BENCH_POINT_MAX_H = $(value POINT_MAX_H)
bench-run-go bench-restore-go: export BENCH_TARGET = $(value TARGET)
bench-run-go bench-restore-go: export BENCH_DRY_RUN = $(value DRY_RUN)
bench-restore-go: export BENCH_BEFORE = $(value BEFORE)
bench-restore-go: export BENCH_RUN = $(value RUN)
# BNC3b (#770) : le point propre pris, s'il le faut, par la route du bouton 📸 de la console d'Imladris
# (scripts/bench_snapshot.py). Le jeton de la console, lu dans host.env comme pour make imladris-url, et
# refusé à une session d'agent par le même garde (CONSOLE_GUARD), avant toute lecture : il passe au
# script par son environnement (BENCH_CONSOLE_TOKEN), jamais en argv, jamais affiché. Sans host.env, ou
# sans jeton, il est vide : le script ne le demande que si le point n'est pas propre, et s'arrête alors.
bench-run-go:
	@$(MOB1_ORIGIN)
	@$(CONSOLE_GUARD) bench-run
	@$(HOST_KNOWN_CHECK)
	@t=""; if [ -f $(HOST_ENV) ]; then t="$(CONSOLE_TOKEN)"; fi; \
	 BENCH_CONSOLE_TOKEN="$$t" $(PYTHON) scripts/bench_run.py

bench-restore-go:
	@$(MOB1_ORIGIN)
	@$(PYTHON) scripts/$(subst -,_,$(@:-go=)).py --guard-only
	@$(HOST_KNOWN_CHECK)
	@$(PYTHON) scripts/$(subst -,_,$(@:-go=)).py

# TOT1e (#1820) : la paire du poste, sous laquelle bench-restore restaure — jamais celle de la console
# (scripts/restore_pair.py, infra/glorfindel-host/workstation_restore.tf). bench-restore-key : la clé et son
# certificat tirés sur le poste (~/eregion-secrets/workstation-restore/), jamais sur Imladris,
# jamais dans une image, jamais dans le dépôt ; un restore.pem existant n'est jamais écrasé. bench-restore-check :
# les deux variables, le fichier, la clé qui va au certificat, sa validité, puis une connexion sous la paire — un
# jeton demandé, jamais affiché. Tous deux refusent dans une session d'agent.
bench-restore-key:
	@$(PYTHON) scripts/restore_pair.py draw

bench-restore-check:
	@$(PYTHON) scripts/restore_pair.py check

# IR1ch (#1503, docs/design/reponse-identite.md, §9.13) : le geste de l'opérateur pour un verbe lourd
# d'identité (scripts/identity_act.py). operator-key : sa clé Ed25519, tirée une fois sur le poste — jamais sur
# Imladris, jamais dans une session d'agent —, jamais retirée ; sa partie publique imprimée, à épingler chez
# identity (EREGION_OPERATOR_KEY dans host.env). identity-act REQUEST=<id> : la demande lue sur Imladris par
# le SSH épinglé, montrée, le nom de la cible et les 8 premiers caractères de son object id — lus sur la carte
# Discord que la watch envoie, jamais sur la demande (IR1cm) — tapés dans un terminal (le poste, ou le
# téléphone par le poste : MOB1), puis l'empreinte de la demande, le nom et les 8 caractères signés, et
# l'approbation déposée à côté de la demande.
# Comme bench-run : le garde d'abord, seul (rien d'autre développé avant lui) ; puis une sous-make développe
# HOST_SSH et vérifie la clé d'hôte d'Imladris (HOST_KNOWN_CHECK : sans HOST_SSH_FINGERPRINT, rien ne part).
# Relecture r2 : le SSH du geste est celui d'IR1ci (IDENTITY_SSH) — ses options relues par ssh_opts.sh check
# (CODEOWNERS), -F none, aucun fichier d'hôtes global, UpdateHostKeys=no (HOST_SSH_OPTS, IR1cj), puis aucune
# connexion partagée :
# le known_hosts dédié seul ; le script le revérifie (identity_act.ssh_refusal). IR1cl (#1511) : il n'en
# garde que la clé d'HOST_SSH_FINGERPRINT, dans une copie privée, et refait la commande ssh lui-même.
# REQUEST et DRY_RUN : sur la ligne de commande, jamais de l'environnement, jamais développés par make,
# vérifiés par le script.
.PHONY: operator-key identity-act identity-act-go
IR1CH_ORIGIN = case "$(origin REQUEST)" in environment*) echo "REQUEST comes from the environment: nothing is done. On the command line: make identity-act REQUEST=<id>" >&2; exit 1;; esac
operator-key:
	@$(PYTHON) scripts/identity_act.py key

identity-act:
	@$(IR1CH_ORIGIN)
	@$(PYTHON) scripts/identity_act.py --guard-only
	@$(ORO_SUBMAKE) identity-act-go

IDENTITY_ACT_SSH = ssh $(HOST_SSH_OPTS) -o ControlMaster=no -o ControlPath=none $(HOST_USER)@$(HOST_IP)
identity-act-go: export IDENTITY_H0_SSH = $(IDENTITY_ACT_SSH)
identity-act-go: export IDENTITY_H0_FINGERPRINT = $(HOST_SSH_FINGERPRINT)
identity-act-go: export IDENTITY_REQUEST = $(value REQUEST)
identity-act-go: export IDENTITY_DRY_RUN = $(value DRY_RUN)
identity-act-go:
	@$(IR1CH_ORIGIN)
	@$(PYTHON) scripts/identity_act.py --guard-only
	@test -n "$(HOST_IP)" || { echo "✗ No Imladris (HOST_IP): make imladris-up. Nothing read." >&2; exit 1; }
	@$(HOST_KNOWN_CHECK)
	@bash infra/glorfindel-host/ssh_opts.sh check "$(HOST_IP)" "$(HOST_USER)" "$(HOST_SSH_OPTS)"
	@$(PYTHON) scripts/identity_act.py

# MOB1 : le poste, ouvert au téléphone, en lecture seule (scripts/mobile.py check) — le serveur SSH de WSL
# n'écoute que sur l'adresse privée, mot de passe et clavier interactif fermés, la clé seule admise (son
# fichier seul, aucune commande ni autorité de certificats), le tunnel local du téléphone vers
# 127.0.0.1:7007 seul (AllowTcpForwarding local, PermitOpen, GatewayPorts no), le port de la console en
# 127.0.0.1 seul, Tailscale SSH fermé. sshd -T par sudo -n : sudo -v d'abord.
imladris-tunnel-check: export MOBILE_HOST_IP = $(HOST_IP)
imladris-tunnel-check:
	@$(PYTHON) scripts/mobile.py check

# MOB2 : le tunnel du poste vers la console d'Imladris, armé à la demande et borné à 12 h (décision de Jonathan,
# 11/11 ; infra/poste/eregion-console-tunnel.service, docs/demarrer/mobile.md). -install pose l'unité dans
# ~/.config/systemd/user/ (l'adresse d'Imladris lue par terraform output, HOST_USER, HOST_SSH_KEY, la clé d'hôte
# de HOST_SSH_FINGERPRINT vérifiée par known_host.sh, « required », puis copiée dans un known_hosts à elle), sans
# l'activer ni la lancer : aucune section [Install], jamais au boot. -on l'arme : la date limite (maintenant + 12 h,
# que l'unité seule tient : ExecCondition, ssh sous timeout jusqu'à elle, RuntimeMaxSec),
# le minuteur de fin (systemd-run), puis le start ; -off l'arrête ; -remove l'arrête et retire l'unité.
# DRY_RUN=1 : -install montre l'unité, -remove dit ce qu'il retirerait ; rien n'est écrit.
# Le garde : toutes refusent dans une session d'agent (EREGION_AGENT_SESSION, le worktree d'un lot) — une session
# n'arme jamais le tunnel. Comme bench-run : le garde tourne seul, avant que make ne développe HOST_IP (terraform
# output) ; les cibles -go internes refont le garde avant tout known_host.sh, ssh-keyscan ou systemctl.
imladris-tunnel-install imladris-tunnel-remove imladris-tunnel-on imladris-tunnel-off:
	@$(PYTHON) scripts/mobile.py $(@:imladris-%=%) --guard-only
	@$(MAKE) --no-print-directory $@-go

imladris-tunnel-install-go imladris-tunnel-on-go: export MOBILE_HOST_IP = $(HOST_IP)
imladris-tunnel-install-go: export MOBILE_HOST_USER = $(HOST_USER)
imladris-tunnel-install-go: export MOBILE_HOST_KEY = $(HOST_SSH_KEY)
imladris-tunnel-install-go: export MOBILE_KNOWN_HOSTS = $(HOST_KNOWN_HOSTS)
imladris-tunnel-install-go imladris-tunnel-remove-go: export MOBILE_DRY_RUN = $(DRY_RUN)
imladris-tunnel-install-go:
	@$(PYTHON) scripts/mobile.py tunnel-install --guard-only
	@[ "$(DRY_RUN)" = 1 ] || HOST_SSH_FINGERPRINT="$(HOST_SSH_FINGERPRINT)" bash infra/glorfindel-host/known_host.sh "$$MOBILE_HOST_IP" "$(HOST_KNOWN_HOSTS)" HOST_SSH_FINGERPRINT required
	@HOST_SSH_FINGERPRINT="$(HOST_SSH_FINGERPRINT)" $(PYTHON) scripts/mobile.py tunnel-install

imladris-tunnel-remove-go imladris-tunnel-on-go imladris-tunnel-off-go:
	@$(PYTHON) scripts/mobile.py $(@:imladris-%-go=%)

unexport ID
orodruin-identity orodruin-identity-id: export EREGION_IDENTITY = $(value ID)
orodruin-identity-id:
	@printf '%s' "$$EREGION_IDENTITY" | tr '\n' ' ' | grep -Eqx '$(ORO_GUID)' \
	   || { echo "ID invalide : l'object id d'une application d'Entra ID (un GUID), sur la ligne de commande" >&2; exit 1; }

orodruin-identity: orodruin-identity-id orodruin-known
	$(ORO_SSH) '$(ORO_RUN_CONTRACT) python -m eregion_core.inscription identity '"$$EREGION_IDENTITY"

# @ : la commande porte l'identifiant d'abonnement, on ne la répète pas à l'écran.
orodruin-stop:
	@echo "az vm deallocate (vm-orodruin)" && az vm deallocate --ids "$(ORO_VM_ID)"

# OI3 (#522) : rallumée, Orodruin se met à jour. Une fois que la VM répond en SSH (ssh-keyscan, rien
# n'y est accepté : sa clé est vérifiée ensuite par orodruin-known), orodruin-update lit l'image en
# service et la compare à la dernière release : plus ancienne, absente ou illisible, il lance le push
# vérifié (orodruin-push REF=<la release>, tout ce qu'il fait, run de contrôle compris) ; égale, rien ;
# plus récente (un commit de main poussé à la main, orodruin-push-dev), gardée. Une erreur : un code non
# nul, la cause dite, rien d'armé, la VM démarrée (c'est dit). NO_UPDATE=1 : démarrée sans mise à jour.
# REF (la release visée, défaut : la dernière) et NO_UPDATE se donnent sur la ligne de commande, lus
# par le shell dans son environnement, validés avant tout envoi, jamais développés par make. Avant
# az vm start aussi : ORO_SSH_FINGERPRINT posé (sauf NO_UPDATE=1, qui ne parle pas à la VM) et
# ORO_CHECK_TIMEOUT (le run de contrôle du push) — sinon la VM démarrerait pour rien.
# L'attente : 12 essais d'au plus 5 s, 5 s entre deux, 2 min au plus.
# OI4 : son adresse lue d'abord (un prérequis : sa cause dite une fois), ou rien n'est démarré.
# NO_UPDATE=1 ne parle pas à la VM : l'adresse n'est alors lue nulle part (ORO_START_UPDATES vide), ni
# ici ni à la ligne du ssh-keyscan. Son id vient du même état : sans lui, VM_ID= le donne.
unexport NO_UPDATE
ORO_START_UPDATES = $(subst x1,,x$(value NO_UPDATE))
ORO_START_REFUSED = { echo "✗ No Orodruin address (ORO_IP empty): nothing is started, nothing is paid. Or, without an update: make orodruin-start NO_UPDATE=1 VM_ID=<the id of vm-orodruin> (its id comes from the same state)" >&2; exit 1; }
orodruin-start-address:
	@$(if $(ORO_START_UPDATES),[ -n "$(ORO_IP)" ] || $(ORO_START_REFUSED),:)
orodruin-start: export EREGION_DEPLOY_REF = $(value REF)
orodruin-start: export EREGION_NO_UPDATE = $(value NO_UPDATE)
orodruin-start: export EREGION_CHECK_TIMEOUT = $(value ORO_CHECK_TIMEOUT)
orodruin-start: export EREGION_ORO_FINGERPRINT = $(value ORO_SSH_FINGERPRINT)
orodruin-start: orodruin-start-address
	@case "$(origin REF) $(origin NO_UPDATE)" in *environment*) echo "REF ou NO_UPDATE vient de l'environnement : rien n'est démarré. Sur la ligne de commande : make orodruin-start [NO_UPDATE=1] [REF=<tag ou commit>]" >&2; exit 1;; esac
	@case "$$EREGION_DEPLOY_REF" in -*|*[!A-Za-z0-9._-]*) echo "REF invalide : « $$EREGION_DEPLOY_REF » (un tag ou un commit) : rien n'est démarré" >&2; exit 1;; esac
	@case "$$EREGION_NO_UPDATE" in ''|1) ;; *) echo "NO_UPDATE invalide : « $$EREGION_NO_UPDATE » (NO_UPDATE=1, ou rien) : rien n'est démarré" >&2; exit 1;; esac
	@$(ORO_ROLLBACK_OK)
	@[ "$$EREGION_NO_UPDATE" = 1 ] || case "$$EREGION_ORO_FINGERPRINT" in SHA256:*[!A-Za-z0-9+/=]*|SHA256:) echo "ORO_SSH_FINGERPRINT illisible : rien n'est démarré (make orodruin-fingerprint)" >&2; exit 1;; SHA256:*) ;; *) echo "ORO_SSH_FINGERPRINT requis pour la mise à jour (la clé d'hôte d'Orodruin, make orodruin-fingerprint) : rien n'est démarré. Ou NO_UPDATE=1" >&2; exit 1;; esac
	@case "$$EREGION_CHECK_TIMEOUT" in 0*|*[!0-9]*|'') echo "ORO_CHECK_TIMEOUT invalide : « $$EREGION_CHECK_TIMEOUT » (des secondes, au moins 1) : rien n'est démarré" >&2; exit 1;; esac
	@echo "az vm start (vm-orodruin)" && az vm start --ids "$(ORO_VM_ID)"
	@if [ "$$EREGION_NO_UPDATE" = 1 ]; then echo "  Démarrée sans mise à jour (NO_UPDATE=1) : l'image en service n'est ni lue ni changée ; make orodruin-check la dit"; exit 0; fi; \
	 ip="$(if $(ORO_START_UPDATES),$(ORO_IP))"; [ -n "$$ip" ] || { echo "✗ No Orodruin address (ORO_IP empty): nothing is sent, nothing is updated. The VM stays started: make orodruin-stop to stop it" >&2; exit 1; }; \
	 i=0; until ssh-keyscan -T 5 -t ed25519 "$$ip" 2>/dev/null | grep -q .; do i=$$((i+1)); \
	   [ $$i -lt 12 ] || { echo "✗ Orodruin ne répond pas en SSH (2 min) : rien n'est mis à jour, rien n'est armé. La VM reste démarrée : make orodruin-update quand elle répond, make orodruin-stop pour l'éteindre" >&2; exit 1; }; sleep 5; done; \
	 $(ORO_SUBMAKE) orodruin-update || { echo "✗ La VM reste démarrée : make orodruin-stop pour l'éteindre, make orodruin-start NO_UPDATE=1 pour démarrer sans mise à jour" >&2; exit 1; }

# SEC-C : ROLLBACK=1 (avec REF) passe aux sous-make (make transmet ce qui est donné sur la ligne de
# commande) : une image en service plus récente que REF est alors remplacée, dit ; sans lui, gardée.
orodruin-update: export EREGION_DEPLOY_REF = $(value REF)
orodruin-update: orodruin-known
	@case "$(origin REF)" in environment*) echo "REF vient de l'environnement (« $$EREGION_DEPLOY_REF ») : rien n'est mis à jour. La donner sur la ligne de commande : make orodruin-update REF=<tag ou commit> (REF= : la dernière release)." >&2; exit 1;; esac
	@case "$$EREGION_DEPLOY_REF" in -*|*[!A-Za-z0-9._-]*) echo "REF invalide : « $$EREGION_DEPLOY_REF » (un tag ou un commit)" >&2; exit 1;; esac
	@$(ORO_ROLLBACK_OK)
	@git fetch -q --tags origin || { echo "✗ git fetch : la dernière release ne se relit pas ; rien n'est mis à jour, rien n'est armé" >&2; exit 1; }
	@$(ORO_COSIGN_INSTALL) >/dev/null || { echo "✗ cosign : la dernière release vérifiée ne se lit pas ; rien n'est mis à jour, rien n'est armé" >&2; exit 1; }
	@tmp=$$(mktemp -d) || exit 1; trap 'rm -rf "$$tmp"' EXIT; trap 'rm -rf "$$tmp"; exit 130' INT TERM HUP; \
	 { rc=0; $(ORO_SSH) $(ORO_IMAGE_READ) || rc=$$?; echo $$rc > "$$tmp/rc"; } | head -c $(ORO_READ_MAX) > "$$tmp/read"; $(ORO_AGE_ARGS); \
	 [ $$# -gt 0 ] || { case $$rc in 5) why="docker ne répond pas sur Orodruin";; *) why="ssh, code $$rc";; esac; \
	   echo "✗ l'image en service ne se lit pas ($$why) : rien n'est mis à jour, rien n'est armé" >&2; exit 1; }; \
	 out=$$(python3 scripts/published_image.py age annatar --ref "$$EREGION_DEPLOY_REF" "$$@" $${EREGION_ROLLBACK:+--rollback}) \
	   || { echo "✗ l'image en service ne se compare pas à la release (ci-dessus) : rien n'est mis à jour, rien n'est armé" >&2; exit 1; }; \
	 $(ORO_AGE_STATE); \
	 case "$$release" in ''|-*|*[!A-Za-z0-9._-]*) echo "✗ release illisible : rien n'est mis à jour, rien n'est armé" >&2; exit 1;; esac; \
	 case "$$state" in \
	   equal) ;; \
	   newer) if [ "$$EREGION_ROLLBACK" = 1 ]; then echo "↩ Retour arrière demandé (ROLLBACK=1) : make orodruin-push REF=$$release ROLLBACK=1"; \
	       $(ORO_SUBMAKE) orodruin-push REF="$$release" || { echo "✗ Le retour arrière a échoué (la cause ci-dessus) : rien n'est armé" >&2; exit 1; }; \
	       echo "✓ Orodruin revenu à $$release. make orodruin-check : le contrat"; \
	     else echo "  Gardée : elle n'est jamais remplacée sans qu'on le demande. Pour revenir à la release : make orodruin-push REF=$$release ROLLBACK=1"; fi;; \
	   dev|diverged) echo "  Gardée : elle n'est jamais remplacée sans qu'on le demande. Pour revenir à la release : make orodruin-push REF=$$release";; \
	   older|absent|unreadable) echo "→ Mise à jour vérifiée : make orodruin-push REF=$$release (digest, signature, provenance, archive des blobs, relecture, run de contrôle, tag)"; \
	     $(ORO_SUBMAKE) orodruin-push REF="$$release" || { echo "✗ La mise à jour a échoué (la cause ci-dessus) : rien n'est armé" >&2; exit 1; }; \
	     echo "✓ Orodruin à jour : $$release. make orodruin-check : le contrat";; \
	   *) echo "✗ état inconnu de l'image (« $$state ») : rien n'est mis à jour, rien n'est armé" >&2; exit 1;; esac

# Urgence, depuis ton az login : révoquer d'abord, puis annuler le chaos en cours, désallouer, fermer
# les fenêtres d'exercice ouvertes, et dire ce qui reste en vol (infra/orodruin/kill.py).
# DRL1 : le kill désactive aussi le démarrage planifié du drill (la Logic App de DRL1c, juste après la
# révocation), retire son permis, puis écrit son pouls « disarmed (killed) » (infra/orodruin/drill_ops.py).
orodruin-kill:
	@.venv/bin/python infra/orodruin/kill.py "$(ORO_PRINCIPAL)" "$(ORO_VM_ID)" --subscription "$(ORO_SUB)" \
		--bench-rg "$(ORO_BENCH_RG)" --channel "$(ORO_CHANNEL)" --drill-autostart "$(ORO_DRILL_AUTOSTART)" $(if $(DRY_RUN),--dry-run)

# ── Le drill planifié (DRL1a, docs/design/drill-banc.md ; son rythme, DRL2b, docs/design/drill-rythme.md) ─────
# Orodruin ne tire ni n'écoute rien : trois entrées décident d'une occurrence (le drill de l'image
# vérifiée, l'armement sur son disque, l'horloge) ; le battement de la watch, le permis du canal et
# l'état des cibles ne peuvent que refuser (eregion_core/scheduled_drill.py). Depuis ce poste, par la
# clé d'hôte épinglée (orodruin-known, ORO_SSH_FINGERPRINT) et ton az login (infra/orodruin/drill_ops.py) :
#   orodruin-drill-check   à blanc : le drill dans l'image d'Orodruin, son empreinte, le rythme (DAYS= AT=
#                          donnés, sinon celui de l'armement, sinon celui du fichier : passé au check de
#                          l'image, qui dit sa prochaine occurrence), le contrat, la watch, le permis, les
#                          cibles, le démarrage planifié, l'extinction de 23:00, la rétention, le coût ;
#                          rien n'est écrit
#   orodruin-drill-arm     Jonathan seul (DRILL= TARGETS=, jamais all ; DAYS=tue,fri AT=19:00, les deux ou
#                          aucun) : refusé hors du plafond de l'image (drill.read_rhythm), sans le démarrage
#                          planifié de DRL1c, ou s'il ne réveille pas Orodruin chaque jour armé 20 min avant
#                          l'heure (« apply first », avec la valeur de drill_autostart_at à poser), ou si le
#                          permis expirerait entre deux créneaux (la rétention du canal) ; puis l'armement
#                          (~/drill/armed.json, 600, le rythme dedans s'il est donné), les unités systemd
#                          posées par SSH (jamais par custom_data), le minuteur activé, le permis écrit, le
#                          démarrage planifié activé, le pouls « armed ». Un pas qui échoue après l'écriture
#                          de l'armement arrête le minuteur, et le dit (DRL2e)
#   orodruin-drill-disarm  chacun de ses pas dit, une erreur si l'un manque ; Orodruin éteinte, sans
#                          adresse ou sa clé d'hôte non vérifiée : ses deux pas sur Orodruin dits manqués
#                          (une erreur), le permis et le démarrage planifié retirés quand même. Il ne lit ni
#                          DRILL, ni TARGETS, ni DAYS, AT, RETENTION : aucune ne l'arrête (DRL2e)
# DRILL et TARGETS se donnent sur la ligne de commande, jamais de l'environnement. Le démarrage planifié :
# la sortie Terraform drill_autostart_id (DRL1c), lue par `terraform output -json` en trois cas — la sortie
# absente (DRL1c non appliqué) : vide, « no scheduled start » ; l'état illisible (az login, le backend) :
# « unreadable », une erreur pour le kill et le désarmement, jamais une absence ; un id : lu.
# AUTOSTART=<id> pour le donner quand l'état ne se lit pas (comme PRINCIPAL= et VM_ID= pour le kill).
# DAYS, AT et RETENTION aussi, sur la ligne de commande seulement (DRL2b). La rétention du canal : la
# sortie channel_retention_days, lue de même — absente (un module d'avant DRL2b) : jugée à son plancher,
# 8 jours, et dit ; illisible : l'armement refusé, RETENTION=<jours> pour la donner (comme AUTOSTART=).
# La sortie d'abord (DRL2e) : RETENTION= n'est pris que si l'état ne se lit pas ; l'état lu, un
# RETENTION= différent est dit, jamais jugé (drill_ops.retention_guard).
ORO_DRILL_AUTOSTART = $(or $(AUTOSTART),$(shell out=$$($(ORO_TF) output -no-color -json 2>/dev/null) && printf '%s' "$$out" | $(PYTHON) infra/orodruin/drill_ops.py autostart-id 2>/dev/null || echo unreadable))
ORO_DRILL_RETENTION = $(shell out=$$($(ORO_TF) output -no-color -json 2>/dev/null) && printf '%s' "$$out" | $(PYTHON) infra/orodruin/drill_ops.py retention 2>/dev/null || echo unreadable)
ORO_DRILL_RUN  = docker run --rm $(ORO_HARDEN) --env-file orodruin.env --pull never $(ORO_IMAGE)
orodruin-drill-check orodruin-drill-arm: export EREGION_DRILL = $(value DRILL)
orodruin-drill-check orodruin-drill-arm: export EREGION_DRILL_TARGETS = $(value TARGETS)
orodruin-drill-check orodruin-drill-arm orodruin-drill-disarm: export DRILL_ORO_SSH = $(ORO_SSH)
orodruin-drill-check orodruin-drill-arm orodruin-drill-disarm: export DRILL_ORO_USER = $(ORO_USER)
orodruin-drill-check orodruin-drill-arm orodruin-drill-disarm: export DRILL_ORO_RUN = $(ORO_DRILL_RUN)
orodruin-drill-check orodruin-drill-arm orodruin-drill-disarm: export DRILL_AUTOSTART = $(ORO_DRILL_AUTOSTART)
orodruin-drill-check orodruin-drill-arm orodruin-drill-disarm: export DRILL_CHANNEL = $(ORO_CHANNEL)
orodruin-drill-check orodruin-drill-arm: export EREGION_DRILL_DAYS = $(value DAYS)
orodruin-drill-check orodruin-drill-arm: export EREGION_DRILL_AT = $(value AT)
orodruin-drill-check orodruin-drill-arm: export DRILL_RETENTION = $(ORO_DRILL_RETENTION)
orodruin-drill-check orodruin-drill-arm: export DRILL_RETENTION_GIVEN = $(value RETENTION)
# La garde d'origine, pour le check et l'armement seuls, qui lisent DRILL, TARGETS, DAYS, AT et
# RETENTION ; le désarmement n'en lit aucune et n'a pas de garde : le levier de sûreté ne tombe jamais
# pour une variable qu'il ignore (un AT exporté dans le shell, un TARGETS=all, DRL2e).
# MAKEFLAGS (DRL2e) : un MAKEFLAGS ou un GNUMAKEFLAGS exporté dans le shell qui porte DRILL=, DAYS=… les
# donne à make comme s'ils étaient tapés ($(origin) dit « command line »), et une affectation de la ligne
# de commande passe devant celles du Makefile : DRILL_RETENTION=999 devant la sortie Terraform, ORO_TF=
# ou PYTHON= devant la commande, MAKELEVEL=1 devant la garde elle-même. La garde lit donc
# l'environnement que make a reçu (/proc/<pid de make>/environ) et refuse si l'un des deux porte une
# affectation (DRL2f), un blanc échappé (NOM\ =valeur : make en fait l'affectation de NOM, ses deux mots
# étant NOM\ et =valeur ; relecture r2), un saut de ligne (la garde lisait ligne à ligne et n'en voyait
# pas la suite ; elle en fait un blanc) ou un $ (un $(…) dans le nom ; r3) compris, DRILL_VMS= aussi, le
# nom public d'orodruin-exercise : un refus prudent. Les drapeaux seuls passent.
# La garde ne se remplace pas :
# override (ni la ligne de commande, ni MAKEFLAGS, ni -e n'y touchent). make -e (l'environnement devant le
# Makefile) et --eval (du Makefile en plus) : refusés, d'où qu'ils viennent ; --eval l'est d'abord par la
# tête du Makefile (MKI2), ce refus-ci le double. Ses limites : Linux seulement
# (sans /proc, elle ne voit rien et laisse passer) ; un make appelé par un autre make, ou un MAKELEVEL
# exporté dans le shell (MAKELEVEL > 0 venu de l'environnement, make ne distingue pas les deux), n'est pas
# jugé, son MAKEFLAGS venant de son parent ; make -n n'exécute rien. Elle protège d'un accident ; contre
# un environnement hostile, ce n'est pas une frontière : un MAKEFILES exporté change le Makefile avant
# elle, un SHELL= ou un MAKELEVEL= venus de MAKEFLAGS entrent dans sa ligne avant son refus.
override ORO_DRILL_ORIGIN = case "$(origin DRILL) $(origin TARGETS) $(origin DAYS) $(origin AT) $(origin RETENTION)" in *environment*) echo "DRILL, TARGETS, DAYS, AT or RETENTION comes from the environment: nothing done. On the command line: make $@ DRILL=banc-hebdo TARGETS=VM_NAME [DAYS=tue,fri AT=19:00]" >&2; exit 1;; esac; \
	[ -z "$(if $(findstring e,$(firstword -$(MAKEFLAGS)))$(findstring --eval,$(MAKEFLAGS)),refused)" ] || { echo "make -e or --eval would put other values before the Makefile's own: nothing done. Without them: make $@ DRILL=banc-hebdo TARGETS=VM_NAME [DAYS=tue,fri AT=19:00]" >&2; exit 1; }; \
	{ [ "$(origin MAKELEVEL)" != "command line" ] && [ "$(MAKELEVEL)" != 0 ]; } || ! { tr '\n\0' ' \n' < /proc/$$PPID/environ 2>/dev/null | sed -n 's/^\(GNU\)\{0,1\}MAKEFLAGS=//p' | grep -Eq '(^|[[:space:]])(=|[^-[:space:]][^[:space:]]*=)|[$$]'; } || { echo "an assignment (DRILL=, DAYS=, DRILL_RETENTION=, ORO_DRILL_ORIGIN=, PYTHON=…) in an exported MAKEFLAGS or GNUMAKEFLAGS: nothing done. On the command line: make $@ DRILL=banc-hebdo TARGETS=VM_NAME [DAYS=tue,fri AT=19:00]" >&2; exit 1; }
# Une seule ligne de recette, un seul shell (DRL2g) : la garde, DRILL et TARGETS exigés, puis l'appel. Sous
# make -i (tapé, ou un i dans un MAKEFLAGS ou un GNUMAKEFLAGS exporté), make ignore l'erreur d'une ligne et
# lance la suivante : trois lignes, et drill_ops.py partait avec les valeurs que la garde refusait. Ici, son
# exit arrête l'appel ; make -i ne fait que sortir en 0.
orodruin-drill-check orodruin-drill-arm: orodruin-known
	@$(ORO_DRILL_ORIGIN); \
	case "$@" in orodruin-drill-arm) [ -n "$$EREGION_DRILL" ] && [ -n "$$EREGION_DRILL_TARGETS" ] || { echo "DRILL=banc-hebdo and TARGETS=VM_NAME[,VM_NAME…] required (never all): nothing armed" >&2; exit 1; };; esac && \
	$(PYTHON) infra/orodruin/drill_ops.py $(@:orodruin-drill-%=%)

# Le désarmement n'attend pas Orodruin : le permis et le démarrage planifié passent par ton az login.
orodruin-drill-disarm:
	@if [ -z "$(ORO_IP)" ]; then export DRILL_ORO_UNREACHED="no address: its state does not read here (the cause above)"; \
	 elif ! ORO_SSH_FINGERPRINT="$(ORO_SSH_FINGERPRINT)" bash infra/glorfindel-host/known_host.sh "$(ORO_IP)" "$(ORO_KNOWN_HOSTS)" ORO_SSH_FINGERPRINT required; then \
	   export DRILL_ORO_UNREACHED="its host key not verified (ORO_SSH_FINGERPRINT)"; fi; \
	 $(PYTHON) infra/orodruin/drill_ops.py disarm

# ── Dagorlad, phase (b) (DG-b) — une demande de la console, portée par l'opérateur ───
# La console écrit la demande dans son propre répertoire (~/.eregion/console/requests/, sur Imladris) ;
# elle ne parle jamais à Orodruin, et Imladris n'a aucun droit ni canal de plus. Depuis ce poste :
#   1. la tirer de l'hôte de la console : Imladris par SSH, clé d'hôte vérifiée par son empreinte
#      (imladris-known ; HOST_SSH_FINGERPRINT exigée ici, jamais accept-new) ; Orodruin
#      de même (orodruin-known, ORO_SSH_FINGERPRINT exigée : V-32, SEC14) ;
#      REQUEST_FROM=local : la console de ce poste (make glorfindel-start) ;
#   2. l'afficher fil par fil et faire taper ICI le nom de la cible de chaque fil destructif, ou
#      dont personne n'a dit qu'il ne l'est pas (A0) — un autre nom, ou « non » : rien n'est envoyé ;
#   3. la copier sur Orodruin avec les noms tapés (comme orodruin-push), et l'y lancer : Orodruin
#      la rejuge (contrat armé, watch vivante, inscription et zone relues, nom tapé comparé à celui
#      qu'il lit, plafond sur la demande entière) et lance ses fils l'un après l'autre
#      (eregion_core/exercise_runner.py). « Stop all » : make orodruin-kill. Une demande ne se joue
#      qu'une fois (son identifiant inscrit avant d'être jugée) et tant qu'elle est fraîche (6 h) ;
#      les noms tapés sont retirés d'Orodruin à la fin du lancement, quelle qu'elle soit (R-11).
# DRY_RUN=1 : 1 et 2, puis ce que 3 ferait, affiché — rien n'est envoyé ni lancé.
# REQUEST se donne sur la ligne de commande et doit être un identifiant de demande (r-…), vérifié
# avant toute commande ; il n'est jamais lu de l'environnement.
REQUEST ?=
unexport REQUEST
REQUEST_FROM  ?= h0
ORO_RUN_REQUEST = $(ORO_DIRS) docker run --rm $(ORO_HARDEN) $(ORO_EXEC_HOME) --env-file orodruin.env $(call ORO_MOUNT,annatar) $(call ORO_MOUNT,gothmog) $(call ORO_MOUNT,orodruin) -v $$HOME/requests:/app/requests:ro $(ORO_IMAGE)
orodruin-exercise: export EREGION_REQUEST_ID = $(value REQUEST)
orodruin-exercise: export EREGION_DRILL = $(value DRILL)
orodruin-exercise: export EREGION_DRILL_TARGETS = $(value TARGETS)
orodruin-exercise: export EREGION_DRILL_VMS = $(value DRILL_VMS)
# MOB1 (#686) : les noms se tapent dans un terminal. orodruin-exercise-guard, le premier prérequis, refuse
# sans terminal sur l'entrée, après les contrôles d'origine et avant imladris-known et
# orodruin-known : rien n'est lu, ni sur Imladris (la demande), ni sur Azure (les VM d'un DRILL=), ni l'état
# Terraform. Make construit les prérequis dans leur ordre (sans -j, comme toutes les cibles qui agissent).
# Les contrôles d'origine de REQUEST, DRILL, TARGETS et DRILL_VMS y passent aussi, de la recette.
orodruin-exercise-guard:
	@case "$(origin REQUEST)" in environment*) echo "REQUEST vient de l'environnement : rien n'est fait. La donner sur la ligne de commande : make orodruin-exercise REQUEST=<id>." >&2; exit 1;; esac
	@case "$(origin DRILL) $(origin TARGETS) $(origin DRILL_VMS)" in *environment*) echo "DRILL, TARGETS et DRILL_VMS viennent de l'environnement : rien n'est fait. Les donner sur la ligne de commande : make orodruin-exercise DRILL=<nom> [TARGETS=…]." >&2; exit 1;; esac
	@[ -t 0 ] || { echo "✗ pas de terminal : les noms des cibles se tapent au clavier, jamais par un tube. Rien n'est lu, rien n'est envoyé." >&2; exit 1; }

orodruin-exercise: orodruin-exercise-guard $(if $(filter local,$(REQUEST_FROM)),,imladris-known) $(if $(DRY_RUN),,orodruin-known)
	@if [ -n "$$EREGION_REQUEST_ID" ] && [ -n "$$EREGION_DRILL" ]; then echo "REQUEST=<id> ou DRILL=<nom>, pas les deux : rien n'est fait." >&2; exit 1; fi
	@case "$(REQUEST_FROM)" in h0|local) ;; *) echo "REQUEST_FROM=h0 ou local, pas « $(REQUEST_FROM) »" >&2; exit 1;; esac
	@if [ "$(REQUEST_FROM)" = h0 ] && [ -z "$(HOST_SSH_FINGERPRINT)" ]; then echo "✗ HOST_SSH_FINGERPRINT requis : la demande vient d'Imladris, sa clé d'hôte doit être vérifiée par son empreinte (infra/glorfindel-host/README.md, « SSH ») — jamais accept-new pour ce qui fait agir Orodruin. Rien n'est fait." >&2; exit 1; fi
	@if [ -n "$$EREGION_DRILL" ]; then $(PYTHON) -m eregion_core.drill check-name "$$EREGION_DRILL"; \
	 else $(PYTHON) -m eregion_core.exercise_request check-id "$$EREGION_REQUEST_ID"; fi
	@d=$$(mktemp -d) && trap 'rm -rf "$$d"' EXIT && \
	 if [ -n "$$EREGION_DRILL" ]; then \
	   n="$$EREGION_DRILL"; layer=instance; rc=0; \
	   if [ "$(REQUEST_FROM)" = local ]; then \
	     f="$(HOME)/.eregion/console/drills/$$n.yaml"; \
	     if [ -L "$$f" ]; then rc=4; elif [ -e "$$f" ]; then cat "$$f" > "$$d/$$n.yaml" || rc=1; else rc=3; fi; \
	   else \
	     test -n "$(HOST_IP)" || { echo "✗ Pas d'Imladris (HOST_IP) : make imladris-up, ou REQUEST_FROM=local" >&2; exit 1; }; \
	     $(HOST_SSH) "test -e .eregion/console/drills/$$n.yaml || test -L .eregion/console/drills/$$n.yaml || exit 3; test ! -L .eregion/console/drills/$$n.yaml || exit 4; cat .eregion/console/drills/$$n.yaml" > "$$d/$$n.yaml" || rc=$$?; \
	   fi; \
	   if [ "$$rc" = 3 ]; then \
	     layer=shipped; cat "drills/$$n.yaml" > "$$d/$$n.yaml" 2>/dev/null || { echo "✗ pas de drill $$n, ni dans l'instance de la console ni parmi ceux livrés (drills/) : rien n'est envoyé" >&2; exit 1; }; \
	   elif [ "$$rc" = 4 ]; then echo "✗ le drill $$n de l'instance est un lien, jamais suivi — ni lui, ni le drill livré à sa place : rien n'est envoyé" >&2; exit 1; \
	   elif [ "$$rc" != 0 ]; then echo "✗ le drill $$n ne se lit pas sur l'hôte de la console : rien n'est envoyé" >&2; exit 1; fi; \
	   id=$$($(PYTHON) -m eregion_core.drill request "$$d/$$n.yaml" "$$d/drill-request.json" --layer "$$layer" --name "$$n" --targets "$$EREGION_DRILL_TARGETS" --vms "$$EREGION_DRILL_VMS") || exit 1; \
	   mv "$$d/drill-request.json" "$$d/$$id.json"; \
	 else \
	   id="$$EREGION_REQUEST_ID"; \
	   if [ "$(REQUEST_FROM)" = local ]; then \
	     cat "$(HOME)/.eregion/console/requests/$$id.json" > "$$d/$$id.json"; \
	   else \
	     test -n "$(HOST_IP)" || { echo "✗ Pas d'Imladris (HOST_IP) : make imladris-up, ou REQUEST_FROM=local" >&2; exit 1; }; \
	     $(HOST_SSH) "cat .eregion/console/requests/$$id.json" > "$$d/$$id.json"; \
	   fi || { echo "✗ la demande $$id ne se lit pas sur l'hôte de la console : rien n'est envoyé" >&2; exit 1; }; \
	 fi; \
	 $(PYTHON) -m eregion_core.exercise_request confirm "$$d/$$id.json" "$$d/$$id.typed.json" --expect "$$id" || exit 1; \
	 if [ -n "$(DRY_RUN)" ]; then \
	   echo "DRY_RUN : rien n'est envoyé. Sans lui :"; \
	   echo "  scp $$id.json $$id.typed.json → $(ORO_USER)@<orodruin>:requests/"; \
	   echo '  ssh $(ORO_USER)@<orodruin> → $(ORO_RUN_REQUEST) python -m eregion_core.exercise_runner /app/requests/'"$$id"'.json'; \
	   exit 0; \
	 fi; \
	 test -n "$(ORO_IP)" || { echo "✗ Pas d'Orodruin (ORO_IP) : make orodruin-up" >&2; exit 1; }; \
	 $(ORO_SSH) 'mkdir -p requests && chmod 700 requests' && \
	 scp -q $(SSH_OPTS) "$$d/$$id.json" "$$d/$$id.typed.json" $(ORO_USER)@$(ORO_IP):requests/ && \
	 ssh $(SSH_OPTS) -o ServerAliveInterval=60 $(ORO_USER)@$(ORO_IP) "trap 'rm -f requests/$$id.typed.json' EXIT HUP INT TERM; "'$(ORO_RUN_REQUEST) python -m eregion_core.exercise_runner /app/requests/'"$$id"'.json'

# DRL1 : le minuteur, l'armement et le registre du drill sont sur le disque d'Orodruin, le permis et le
# pouls dans son canal : détruits avec elle. Le dire, avant.
orodruin-down: orodruin-watch-principals
	@echo "  drill armed: lost, re-arm after up (make orodruin-drill-arm, once Orodruin is back)"
	@$(ORO_WATCH_IP_NOTE)
	$(OPERATOR_CIDR_READ) $(ORO_TF) destroy $(ORO_VARS)$(if $(YES), -auto-approve)

orodruin-ssh: orodruin-known
	$(ORO_SSH)

# ── Gothmog (G0) — une panne déclarée, lancée depuis Orodruin ─────────────────
# Même image et même identité qu'Annatar sur Orodruin. ServerAliveInterval : la panne et la
# vérification du retour durent ~15 min, plus que le délai d'inactivité d'une IP publique.
FAULT ?= vm-shutdown
# V1 (#214) : sans watch de Glorfindel vivante (le battement du canal retour), l'injecteur refuse
# avant tout appel au cloud, et la cible échoue avec lui. WITHOUT_GLORFINDEL=1 : un run de
# développement, que le rapport inscrit (« detection not measured, by choice ») ; 1, yes ou true
# seulement — WITHOUT_GLORFINDEL=0 (ou toute autre valeur) n'y touche pas.
ORO_WITHOUT    = $(if $(filter 1 yes true,$(WITHOUT_GLORFINDEL)), --without-glorfindel)

gothmog-preflight: orodruin-known
	$(ORO_SSH) '$(ORO_RUN_GOTHMOG) gothmog preflight $(FAULT)$(ORO_WITHOUT)'

gothmog-run: orodruin-known
	ssh $(SSH_OPTS) -o ServerAliveInterval=60 $(ORO_USER)@$(ORO_IP) '$(ORO_RUN_GOTHMOG) gothmog run $(FAULT) --yes$(ORO_WITHOUT)'

# ── Campagne (R1 + IA0) — planifier puis lancer depuis Orodruin ───────────────
# Même image, même identité qu'Annatar/Gothmog sur Orodruin. La campagne joue l'atomic
# (T1136.001) avec d'autres techniques du catalogue ; le manifeste se pose dans ~/runs/annatar
# (bind-monté). Le rapport (IA0) s'écrit seul sur Imladris (#167 — code, tests et mutants M126–M149, M159–M169, M180–M186 ;
# rien de mesuré sur le banc) : à la fin, la campagne publie son
# manifeste et les rapports de ses runs sur le canal des fenêtres (EREGION_EXERCISE_CHANNEL,
# même conteneur, aucun droit de plus) ; la watch d'Imladris les tire et écrit
# runs/glorfindel/campaigns/<id>/report.md, avec les décisions de Glorfindel — make
# imladris-campaign-report CAMPAIGN=<id> pour le lire (docs/analysis.md).
# Deux temps : `campaign plan` rend un id, `campaign run <id>` le joue (la watch sur Imladris répond
# selon le mode de chaque VM : gondolin et bree en non_disruptive, BL1c). ServerAliveInterval : une campagne dure longtemps (plusieurs
# techniques et leurs fenêtres de détection), plus que le délai d'inactivité d'une IP publique.
#   make orodruin-campaign-plan CAMPAIGN_TARGET=<resource_id VM inscrite> [CAMPAIGN_MAX=5]
#   make orodruin-campaign-run  CAMPAIGN=<id rendu par le plan>
CAMPAIGN_MAX ?= 5

# @ : la commande porte CAMPAIGN_TARGET (un resource_id, avec l'abonnement) — on ne la répète
# pas à l'écran (même convention qu'orodruin-stop).
# BL1 : CAMPAIGN_DECLARED=<fichier sous annatar/campaign/declared/> — exactement ses techniques,
# vérifiées contre le catalogue (docs/banc-bl1.md) ; sans lui, le planificateur.
orodruin-campaign-plan: orodruin-known
	@test -n "$(CAMPAIGN_TARGET)" || { echo "CAMPAIGN_TARGET=<resource_id de la VM inscrite> requis"; exit 1; }
	@case "$(CAMPAIGN_DECLARED)" in *[!A-Za-z0-9._/-]*|*..*) echo "CAMPAIGN_DECLARED invalide : $(CAMPAIGN_DECLARED)"; exit 1;; esac
	@echo "annatar campaign plan (Orodruin, max $(CAMPAIGN_MAX)$(if $(CAMPAIGN_DECLARED),$(BL1_COMMA) déclarée $(CAMPAIGN_DECLARED)))" && $(ORO_SSH) '$(ORO_RUN) annatar campaign plan --target "$(CAMPAIGN_TARGET)" --max-scenarios $(CAMPAIGN_MAX)$(if $(CAMPAIGN_DECLARED), --declared /app/$(CAMPAIGN_DECLARED))'

orodruin-campaign-run: orodruin-known
	@test -n "$(CAMPAIGN)" || { echo "CAMPAIGN=<id> requis (rendu par orodruin-campaign-plan)"; exit 1; }
	ssh $(SSH_OPTS) -o ServerAliveInterval=60 $(ORO_USER)@$(ORO_IP) '$(ORO_RUN) annatar campaign run $(CAMPAIGN) --yes$(ORO_WITHOUT)'

# ORU1 (#608) : jouer UN scénario sur Orodruin armé, en une commande gardée. SCENARIO est un nom de
# scénario (annatar list). La garde de session (scripts/orodruin_run.py) refuse un lancement depuis
# une session de code (une session ne lance jamais une attaque, SEC12/MOB1) : la garde d'abord, puis
# l'ssh. DRY_RUN=1 montre sans agir (aucun appel cloud) ; WITHOUT_GLORFINDEL=1 : run de dév (V1).
orodruin-run: orodruin-known
	@test -n "$(SCENARIO)" || { echo "SCENARIO=<nom de scénario> requis (annatar list ; DRY_RUN=1 pour sonder)"; exit 1; }
	@case "$(SCENARIO)" in ''|*[!A-Za-z0-9._-]*) echo "SCENARIO invalide : « $(SCENARIO) » (un nom de scénario)"; exit 1;; esac
	@case "$(DRY_RUN)" in ''|1) ;; *) echo "DRY_RUN invalide : « $(DRY_RUN) » (DRY_RUN=1, ou rien)"; exit 1;; esac
	@$(PYTHON) scripts/orodruin_run.py --guard-only
	ssh $(SSH_OPTS) -o ServerAliveInterval=60 $(ORO_USER)@$(ORO_IP) '$(ORO_RUN) annatar run $(SCENARIO)$(if $(filter 1,$(DRY_RUN)), --dry-run) --yes$(ORO_WITHOUT)'

# R2c pièce 4B : le run Stratus fédéré, le code tiers détoné dans le bac à sable (sidecar). Comme
# orodruin-run (même garde de session — SEC12/MOB1, une session de code ne lance jamais d'attaque),
# mais l'assertion d'Orodruin est tirée côté hôte (ORO_STRATUS_FETCH, bridge par défaut où l'IMDS
# répond) ; puis le détonateur part sur le réseau sandbox (IMDS DROP, pièce 3) et le moteur garde les
# contrôles sur le bridge, les deux se parlant par le répertoire IPC monté. EREGION_STRATUS_* (sous
# dédié, client id) viennent d'orodruin.env (sorties R2BGc). DRY_RUN=1 tire l'assertion (lecture
# bénigne) et montre l'argv sans détoner — pour valider la plomberie avant le vrai run.
orodruin-stratus: orodruin-known
	@test -n "$(SCENARIO)" || { echo "SCENARIO=<nom de scénario Stratus> requis (annatar list ; DRY_RUN=1 pour sonder)"; exit 1; }
	@case "$(SCENARIO)" in ''|*[!A-Za-z0-9._-]*) echo "SCENARIO invalide : « $(SCENARIO) » (un nom de scénario)"; exit 1;; esac
	@case "$(DRY_RUN)" in ''|1) ;; *) echo "DRY_RUN invalide : « $(DRY_RUN) » (DRY_RUN=1, ou rien)"; exit 1;; esac
	@$(PYTHON) scripts/orodruin_run.py --guard-only
	ssh $(SSH_OPTS) -o ServerAliveInterval=60 $(ORO_USER)@$(ORO_IP) '$(ORO_STRATUS_FETCH) && $(ORO_IPC_BOX) $(ORO_RUN_DETONATOR) python -m annatar.executors.stratus_detonator $(ORO_IPC_MOUNT) $(SCENARIO); $(ORO_DETONATOR_ENV_DROP) { $(ORO_RUN_ENGINE) annatar run $(SCENARIO)$(if $(filter 1,$(DRY_RUN)), --dry-run) --yes$(ORO_WITHOUT); rc=$$?; docker rm -f eregion-stratus-detonator >/dev/null 2>&1; exit $$rc; }'

# TEN2 (#857) : un run d'ANNUAIRE — comme orodruin-stratus, mais SANS tirer ni monter l'assertion de
# la MI ; le CERTIFICAT de l'application native monté en lecture seule dans le SEUL détonateur. Le
# tenant dédié et le credential viennent d'orodruin.env (EREGION_STRATUS_DIR_*). La garde refuse
# avant tout appel au cloud si le tenant dédié manque, n'est pas un GUID, ou vaut le tenant réel.
# Au banc (ID1, #281), de la main de Jonathan ; DRY_RUN=1 montre l'argv sans détoner.
orodruin-stratus-dir: orodruin-known
	@test -n "$(SCENARIO)" || { echo "SCENARIO=<directory scenario name> required (DRY_RUN=1 to probe)"; exit 1; }
	@case "$(SCENARIO)" in ''|*[!A-Za-z0-9._-]*) echo "invalid SCENARIO: $(SCENARIO) (a scenario name)"; exit 1;; esac
	@case "$(DRY_RUN)" in ''|1) ;; *) echo "invalid DRY_RUN: $(DRY_RUN) (DRY_RUN=1, or nothing)"; exit 1;; esac
	@$(PYTHON) scripts/orodruin_run.py --guard-only
	ssh $(SSH_OPTS) -o ServerAliveInterval=60 $(ORO_USER)@$(ORO_IP) 'test -s "$(ORO_STRATUS_DIR_CERT)" || { echo "the dedicated tenant certificate is missing or empty: $(ORO_STRATUS_DIR_CERT) (make orodruin-dir-cert copies it from this workstation; G-T3, never in the repo)" >&2; exit 1; }; $(ORO_IPC_BOX) $(ORO_RUN_DETONATOR_DIR) python -m annatar.executors.stratus_detonator $(ORO_IPC_MOUNT) $(SCENARIO); $(ORO_DETONATOR_ENV_DROP) { $(ORO_RUN_ENGINE_DIR) annatar run $(SCENARIO)$(if $(filter 1,$(DRY_RUN)), --dry-run) --yes$(ORO_WITHOUT); rc=$$?; docker rm -f eregion-stratus-detonator >/dev/null 2>&1 || true; exit $$rc; }'

# TEN2c (#857) : le PKCS#12 du run d'annuaire, du poste vers Orodruin (ORO_STRATUS_DIR_CERT), par le SSH
# ÉPINGLÉ (orodruin-known, SSH_OPTS : jamais un scp à la main, qui sauterait la clé d'hôte). La source :
# DIR_PFX, défaut ~/eregion-secrets/dir-client-cert.pfx (hors dépôt). Refusé AVANT TOUT ENVOI, et sans
# jamais montrer le contenu : absent ou vide ; un PEM (le fournisseur azuread des techniques d'annuaire
# ne lit qu'un PKCS#12) ; un PKCS#12 illisible sans mot de passe, dont le MAC n'est pas sha1 (le SDK Go ne
# lit pas un MAC SHA-256, le défaut d'OpenSSL 3 sans -legacy), ou sans clé privée. L'envoi : sur l'entrée
# standard de ssh (jamais en argument), umask 077, un fichier temporaire du même dossier puis mv (atomique),
# chmod 600 ; la taille relue à distance doit égaler la locale. orodruin-dir-cert-rm le retire après le
# run : le certificat vaut 90 jours, il n'a pas à rester sur un hôte jetable. docs/operations.md,
# « Le run d'annuaire ».
#   make orodruin-dir-cert [DIR_PFX=…]    # avant make orodruin-stratus-dir
#   make orodruin-dir-cert-rm             # après le run
DIR_PFX_FILE = $${DIR_PFX:-$$HOME/eregion-secrets/dir-client-cert.pfx}

orodruin-dir-cert: orodruin-known
	@test -n "$(ORO_IP)" || { echo "✗ No Orodruin address (make orodruin-up first): nothing is sent." >&2; exit 1; }
	@pfx="$(DIR_PFX_FILE)"; \
	{ [ -f "$$pfx" ] && [ -s "$$pfx" ]; } || { echo "✗ DIR_PFX: missing or empty ($$pfx). Nothing is sent." >&2; exit 1; }; \
	! grep -q -- '-----BEGIN' "$$pfx" || { echo "✗ DIR_PFX is a PEM file: the directory run reads a PKCS#12 bundle only (openssl pkcs12 -export -legacy … -passout pass:). Nothing is sent." >&2; exit 1; }; \
	info=$$(openssl pkcs12 -in "$$pfx" -info -noout -passin pass: -legacy 2>&1) \
	  || { echo "✗ DIR_PFX: not a PKCS#12 bundle readable without a password. Nothing is sent." >&2; exit 1; }; \
	printf '%s\n' "$$info" | grep -q '^MAC: sha1,' \
	  || { echo "✗ DIR_PFX: its MAC is not sha1 (OpenSSL 3 defaults to SHA-256, which the Go SDK does not read): export it again with -legacy. Nothing is sent." >&2; exit 1; }; \
	printf '%s\n' "$$info" | grep -Eq '^(Shrouded Keybag|Key bag)' \
	  || { echo "✗ DIR_PFX: no private key inside (the directory run signs with it). Nothing is sent." >&2; exit 1; }; \
	size=$$(wc -c < "$$pfx" | tr -d ' '); \
	got=$$($(ORO_SSH) '$(ORO_DIRS) umask 077 && f="$(ORO_STRATUS_DIR_CERT)" && d="$${f%/*}" && test ! -L "$$d" && mkdir -p "$$d" && chmod 700 "$$d" && t=$$(mktemp "$$d/.dir-client-cert.XXXXXX") && { { cat > "$$t" && chmod 600 "$$t" && mv -f "$$t" "$$f"; } || { rm -f "$$t"; exit 1; }; } && stat -c %s "$$f"' < "$$pfx") \
	  || { echo "✗ The copy to Orodruin failed: nothing is in place (make orodruin-dir-cert again)." >&2; exit 1; }; \
	[ "$$got" = "$$size" ] || { echo "✗ The copy on Orodruin is $$got bytes, the local bundle $$size: not the same file. Run make orodruin-dir-cert again, or make orodruin-dir-cert-rm." >&2; exit 1; }; \
	echo "  ✓ The directory run's PKCS#12 is on Orodruin ($$size bytes, mode 600): make orodruin-stratus-dir, then make orodruin-dir-cert-rm."

orodruin-dir-cert-rm: orodruin-known
	@test -n "$(ORO_IP)" || { echo "✗ No Orodruin address: nothing to remove from." >&2; exit 1; }
	@$(ORO_SSH) 'f="$(ORO_STRATUS_DIR_CERT)"; rm -f "$$f" "$${f%/*}"/.dir-client-cert.* && ! test -e "$$f"' \
	  || { echo "✗ The directory run's PKCS#12 could not be removed from Orodruin: check with make orodruin-ssh." >&2; exit 1; }
	@echo "  ✓ The directory run's PKCS#12 is removed from Orodruin."

# ── TEN2b (#857) : le tenant de test dédié, un module à part (infra/dir-tenant) ───────────────
# Son état à lui, appliqué depuis la FENÊTRE B, jamais la A : la session az du tenant dédié (son propre
# AZURE_CONFIG_DIR), aucune variable ARM_* ni AZURE_* d'identité. Les valeurs viennent de
# l'environnement de la fenêtre B (~/eregion-secrets/dir-tenant.env, hors dépôt, exporté) : DIR_TENANT,
# DIR_SUB, REAL_TENANT et WATCH_OID (ces deux relevés en fenêtre A), DIR_CERT (la partie PUBLIQUE du
# certificat de l'injecteur ; défaut ~/eregion-secrets/dir-client.crt). Elles passent en -var (qui prime
# sur tout *.tfvars) ; make -n n'en montre que les noms. La fin du certificat est lue du certificat même.
# dir-tenant-guard refuse, avant tout terraform (init compris) :
#   - une variable ARM_* ou AZURE_* posée, hors les réglages de la CLI az (AZURE_CONFIG_DIR, AZURE_CORE_*,
#     AZURE_EXTENSION_*) : un identifiant du tenant réel fuirait dans ce module (le message dit leurs
#     noms, jamais leurs valeurs) ;
#   - AZURE_CONFIG_DIR vide, ou celui par défaut (~/.azure : la session de la fenêtre A) ;
#   - un des quatre identifiants absent, ou qui n'est pas un GUID ;
#   - le certificat absent, sans bloc CERTIFICATE, ou avec une clé privée (jamais dans l'état) ;
#   - IR1cc : la partie publique d'`identity` (DIR_IDENTITY_CERT, défaut ~/eregion-secrets/identity.crt)
#     ou du lecteur de la watch (DIR_READER_CERT, défaut ~/eregion-secrets/dir-reader.crt), présente mais
#     sans bloc CERTIFICATE ou avec une clé privée. Absente, elle passe : leurs drapeaux (identity_enabled,
#     watch_reader_enabled, dans dir_tenant.auto.tfvars) sont éteints par défaut, et la précondition du
#     module refuse un drapeau allumé sans elle.
# Puis la garde du module refuse, au plan, une session authentifiée ailleurs que dans DIR_TENANT, un
# abonnement d'un autre tenant, DIR_TENANT égal à REAL_TENANT. docs/operations.md, « Le tenant de test
# dédié ».
#   make dir-tenant-plan                 # lecture seule (le plan à relire)
#   make dir-tenant-apply [YES=1]        # YES=1 : sans confirmation, le plan relu avant
#   make -s dir-tenant-output NAME=<sortie>   # une sortie, sa valeur seule (aussi dans un $(…))
DIR_TF := terraform -chdir=infra/dir-tenant
DIR_TENANT_CERT_FILE = $${DIR_CERT:-$$HOME/eregion-secrets/dir-client.crt}
# Le certificat et sa fin (RFC 3339, UTC), dans le shell de la commande terraform.
DIR_TENANT_CERT = cert="$(DIR_TENANT_CERT_FILE)"; \
	end=$$(openssl x509 -in "$$cert" -noout -enddate -dateopt iso_8601 2>/dev/null | sed -n 's/^notAfter=\([0-9-]*\) \([0-9:]*\)Z$$/\1T\2Z/p'); \
	[ -n "$$end" ] || { echo "✗ The certificate's end date does not read (openssl x509 -enddate -dateopt iso_8601, OpenSSL 3): terraform is not run." >&2; exit 1; }; \
	icert="$(DIR_IDENTITY_CERT_FILE)"; iend=""; \
	[ ! -e "$$icert" ] || { iend=$$($(DIR_CERT_END) "$$icert"); [ -n "$$iend" ] || { echo "✗ DIR_IDENTITY_CERT: its end date does not read: terraform is not run." >&2; exit 1; }; }; \
	rcert="$(DIR_READER_CERT_FILE)"; rend=""; \
	[ ! -e "$$rcert" ] || { rend=$$($(DIR_CERT_END) "$$rcert"); [ -n "$$rend" ] || { echo "✗ DIR_READER_CERT: its end date does not read: terraform is not run." >&2; exit 1; }; }
DIR_TENANT_VARS = -var="dir_tenant_id=$$DIR_TENANT" -var="real_tenant_id=$$REAL_TENANT" -var="dir_subscription_id=$$DIR_SUB" -var="watch_principal_id=$$WATCH_OID" -var="client_certificate_path=$$cert" -var="client_certificate_end_date=$$end" \
	-var="identity_certificate_path=$$icert" -var="identity_certificate_end_date=$$iend" -var="watch_reader_certificate_path=$$rcert" -var="watch_reader_certificate_end_date=$$rend"
# IR1cc : les parties publiques d'`identity` et du lecteur, écrites par make imladris-identity-certs ; la fin
# d'un certificat, en RFC 3339 (UTC), son chemin en argument.
DIR_IDENTITY_CERT_FILE = $${DIR_IDENTITY_CERT:-$$HOME/eregion-secrets/identity.crt}
DIR_READER_CERT_FILE = $${DIR_READER_CERT:-$$HOME/eregion-secrets/dir-reader.crt}
DIR_CERT_END = f() { openssl x509 -in "$$1" -noout -enddate -dateopt iso_8601 2>/dev/null | sed -n 's/^notAfter=\([0-9-]*\) \([0-9:]*\)Z$$/\1T\2Z/p'; }; f

dir-tenant-guard:
	@leak=$$(env | grep -E '^(ARM|AZURE)_[A-Za-z0-9_]*=.' | cut -d= -f1 | grep -Ev '^(AZURE_CONFIG_DIR|AZURE_CORE_[A-Z0-9_]*|AZURE_EXTENSION_[A-Z0-9_]*)$$' | sort | tr '\n' ' '); \
	[ -z "$$leak" ] || { echo "✗ Identity variables are set ($$leak): window A's credentials would reach the dedicated tenant's module. Run from window B (source its .envrc). terraform is not run." >&2; exit 1; }
	@[ -n "$$AZURE_CONFIG_DIR" ] && [ "$$AZURE_CONFIG_DIR" != "$$HOME/.azure" ] || { echo "✗ AZURE_CONFIG_DIR is unset or the default ~/.azure (window A's az session): run from window B, its own az session. terraform is not run." >&2; exit 1; }
	@for v in DIR_TENANT DIR_SUB REAL_TENANT WATCH_OID; do \
	  printenv "$$v" | grep -Eqx '$(ORO_GUID)' || { echo "✗ $$v is unset or not a GUID (window B's environment; REAL_TENANT and WATCH_OID are read in window A). terraform is not run." >&2; exit 1; }; \
	done
	@cert="$(DIR_TENANT_CERT_FILE)"; \
	grep -q -- '-----BEGIN CERTIFICATE-----' "$$cert" 2>/dev/null && ! grep -qi 'PRIVATE KEY' "$$cert" \
	  || { echo "✗ DIR_CERT: the injector certificate's PUBLIC part (PEM, BEGIN CERTIFICATE), never a private key; missing, or a key inside. terraform is not run." >&2; exit 1; }
	@for pair in "DIR_IDENTITY_CERT:$(DIR_IDENTITY_CERT_FILE)" "DIR_READER_CERT:$(DIR_READER_CERT_FILE)"; do \
	  name=$${pair%%:*}; cert=$${pair#*:}; [ -e "$$cert" ] || continue; \
	  grep -qs -- '-----BEGIN CERTIFICATE-----' "$$cert" && ! grep -qi 'PRIVATE KEY' "$$cert" \
	    || { echo "✗ $$name: a PUBLIC part (PEM, BEGIN CERTIFICATE) written by make imladris-identity-certs, never a private key; no certificate, or a key inside. terraform is not run." >&2; exit 1; }; \
	done

dir-tenant-init: dir-tenant-guard
	@$(DIR_TF) init -input=false

dir-tenant-plan: dir-tenant-init
	@$(DIR_TENANT_CERT); \
	$(DIR_TF) plan -input=false $(DIR_TENANT_VARS)

dir-tenant-apply: dir-tenant-init
	@$(DIR_TENANT_CERT); \
	$(DIR_TF) apply -input=false $(DIR_TENANT_VARS)$(if $(YES), -auto-approve)

# IR1cc : une sortie du module, la seule lecture de son état que la doc fait taper (jamais terraform à
# la main). terraform output lit l'état local : aucun fournisseur, aucun identifiant, aucune écriture.
# dir-tenant-guard n'y est donc pas (il garde ce qui atteindrait un fournisseur : identifiants de la
# fenêtre A, session az, certificats) ; la lecture passe en fenêtre B comme en A. NAME, le nom d'une
# sortie ([a-z0-9_]), passe par l'environnement, jamais développé par make dans le shell : vide ou
# autre chose, refusé avant terraform. -raw : la valeur seule ; `make -s` dans un $(…).
dir-tenant-output: export DIR_TENANT_OUTPUT = $(value NAME)
dir-tenant-output:
	@printf '%s' "$$DIR_TENANT_OUTPUT" | tr '\n' ' ' | grep -Eqx '[a-z0-9_]+' \
	   || { echo "✗ NAME: one of infra/dir-tenant's outputs ([a-z0-9_]), e.g. make -s dir-tenant-output NAME=dir_tenant_never_target. terraform is not run." >&2; exit 1; }
	@$(DIR_TF) output -raw "$$DIR_TENANT_OUTPUT"

# ── Profils d'usage (D1) — docs/profils/ ──────────────────────────────────────
# Glorfindel est toujours là (docs/design/console.md, §2) : chaque profil démarre sa watch et la
# console (glorfindel-start), puis prépare ce qu'il ajoute. Un injecteur n'agit que depuis un
# Orodruin armé : sur ce poste, son image et les commandes qui ne touchent rien.
# Les dossiers montés (~/.glorfindel, ~/.cache/chroma par glorfindel-start) sont
# créés au nom de l'opérateur : laissés à docker, ils seraient à root. depends_on démarre la
# watch, sans attendre son battement : la première minute, un injecteur peut refuser (V1).
profile-discover: glorfindel-start
	@echo "  Profil « découvrir » : Glorfindel seul, en observation — docs/profils/decouvrir.md"

profile-detection: glorfindel-start build-annatar
	@echo "  Profil « ma détection marche-t-elle ? » : Glorfindel + Annatar — docs/profils/detection.md"
	@echo "  Ici, rien ne touche le cloud : docker compose --profile annatar run --rm annatar list"
	@echo "  Les attaques : depuis Orodruin (make orodruin-up, orodruin-push, orodruin-campaign-plan)"

profile-resilience: glorfindel-start build-annatar
	@echo "  Profil « mon infra tient-elle ? » : Glorfindel + Gothmog — docs/profils/resilience.md"
	@echo "  Ici, le verdict sans rien écrire : docker compose --profile gothmog run --rm gothmog preflight vm-shutdown"
	@echo "  Les pannes : depuis Orodruin (make gothmog-preflight, gothmog-run)"

profile-proven: glorfindel-start build-annatar
	@echo "  Profil « défense éprouvée » : Glorfindel + Annatar + Gothmog — docs/profils/eprouvee.md"
	@echo "  Glorfindel hébergé : make imladris-up, imladris-start ; injecteurs : Orodruin"

# CI (.github/workflows/components.yml) : chaque profil compose rend ses services, Glorfindel
# dans tous ; une instance d'équipe prend son nom. docker compose config : rien ne démarre.
profiles-check:
	@check() { got=$$(docker compose $$1 config --services | LC_ALL=C sort | tr '\n' ' '); \
	  if [ "$$got" = "$$2" ]; then echo "  ✓ [$$1] $$got"; else echo "  ✗ [$$1] $$got (attendu : $$2)"; exit 1; fi; }; \
	check "" "war-room watch " && \
	check "--profile annatar" "annatar war-room watch " && \
	check "--profile gothmog" "gothmog war-room watch " && \
	check "--profile annatar --profile gothmog" "annatar gothmog war-room watch " && \
	check "--profile bot" "bot war-room watch "
	@d=$$(mktemp -d) && printf 'AZURE_SUBSCRIPTION_ID=team-sub\nEREGION_CONSOLE_PORT=7998\n' > "$$d/team.env" \
	  && AZURE_SUBSCRIPTION_ID=shell-sub $(MAKE) -s --no-print-directory team-config TEAM=check TEAM_DIR="$$d" > "$$d/out"; \
	  ok=0; grep -q "container_name: eregion-check-watch" "$$d/out" && grep -q 'published: "7998"' "$$d/out" \
	  && grep -q "AZURE_SUBSCRIPTION_ID: team-sub" "$$d/out" && ! grep -q "shell-sub" "$$d/out" && ok=1; rm -rf "$$d"; \
	  if [ $$ok = 1 ]; then echo "  ✓ une instance par équipe : ses noms, son port, son abonnement — pas celui du shell"; \
	  else echo "  ✗ l'instance d'une équipe ne prend pas son team.env seul"; exit 1; fi

# CI1 (#267) : les deux images construites comme le job de CI (.github/workflows/images.yml) —
# leur Dockerfile, le dépôt pour contexte, aucun build-arg, sans le cache de GitHub — puis
# éprouvées dedans (scripts/image_check.py : --version, imports, config d'exemple sous A3), sans
# réseau, rien ne démarre. Tags eregion-glorfindel:ci et eregion-annatar:ci : les images de
# make build (:latest, UID/GID de l'opérateur) ne bougent pas.
images-check:
	python3 scripts/image_check.py glorfindel --build
	python3 scripts/image_check.py annatar --build

# Plusieurs équipes : une instance de Glorfindel par équipe, tout son état dans
# ~/.eregion/teams/<équipe>/ — team.env, glorfindel-config.yaml, runs/, et le HOME que lit
# docker-compose.yml (.glorfindel, .cache/chroma, .eregion/analysis). env -i : ton shell (ton
# .envrc, ton abonnement) n'atteint jamais l'instance d'une équipe — docker compose préfère
# l'environnement au fichier --env-file ; seuls passent le PATH et l'accès à docker.
TEAM_DIR     = $(HOME)/.eregion/teams/$(TEAM)
TEAM_COMPOSE = env -i PATH="$$PATH" HOME="$(TEAM_DIR)" DOCKER_CONFIG="$${DOCKER_CONFIG:-$$HOME/.docker}" \
	DOCKER_HOST="$${DOCKER_HOST:-}" DOCKER_CONTEXT="$${DOCKER_CONTEXT:-}" \
	EREGION_INSTANCE="eregion-$(TEAM)" EREGION_RUNS="$(TEAM_DIR)/runs" \
	EREGION_CONFIG="$(TEAM_DIR)/glorfindel-config.yaml" \
	docker compose -p "eregion-$(TEAM)" --env-file "$(TEAM_DIR)/team.env"

# Le nom fait un chemin, un projet compose et des noms de conteneurs : minuscules, chiffres, tirets.
team-check:
	@case "$(TEAM)" in ""|-*|*[!a-z0-9-]*) echo "✗ TEAM=<nom> requis : minuscules, chiffres, tirets"; exit 1;; esac

team-init: team-check
	mkdir -p "$(TEAM_DIR)/runs"
	python3 -m eregion_core.runs_layout migrate "$(TEAM_DIR)/runs"
	@[ -f "$(TEAM_DIR)/team.env" ] || { cp team.env.example "$(TEAM_DIR)/team.env" && chmod 600 "$(TEAM_DIR)/team.env"; }
	@[ -f "$(TEAM_DIR)/glorfindel-config.yaml" ] || cp glorfindel-config.yaml.example "$(TEAM_DIR)/glorfindel-config.yaml"
	@echo "  À remplir : $(TEAM_DIR)/team.env (abonnement, principal, port) et glorfindel-config.yaml"

team-start: team-check build-glorfindel
	@[ -f "$(TEAM_DIR)/team.env" ] && [ -f "$(TEAM_DIR)/glorfindel-config.yaml" ] \
	  || { echo "✗ $(TEAM_DIR)/team.env ou glorfindel-config.yaml manquant : make team-init TEAM=$(TEAM)"; exit 1; }
	@grep -qE '^AZURE_SUBSCRIPTION_ID=[^[:space:]#]' "$(TEAM_DIR)/team.env" || [ -n "$(ALLOW_NO_AZURE)" ] \
	  || { echo "✗ AZURE_SUBSCRIPTION_ID vide dans team.env : son Glorfindel démarrerait aveugle (ALLOW_NO_AZURE=1 : démo)"; exit 1; }
	@grep -qE '^EREGION_CONSOLE_PORT=[0-9]+' "$(TEAM_DIR)/team.env" \
	  || { echo "✗ EREGION_CONSOLE_PORT absent de team.env : un port par équipe (7007 : make glorfindel-start)"; exit 1; }
	mkdir -p "$(TEAM_DIR)/runs" "$(TEAM_DIR)/.glorfindel" "$(TEAM_DIR)/.cache/chroma" "$(TEAM_DIR)/.eregion/analysis" "$(TEAM_DIR)/.eregion/console/requests"
	mkdir -p -m 700 "$(TEAM_DIR)/.eregion/watch-key" "$(TEAM_DIR)/.eregion/bot" "$(TEAM_DIR)/.eregion/watch-queue" "$(TEAM_DIR)/.eregion/watch-memory" "$(TEAM_DIR)/.eregion/dir-reader"
	@if python3 -m eregion_core.runs_layout pending "$(TEAM_DIR)/runs"; then $(TEAM_COMPOSE) --profile bot stop watch war-room bot 2>/dev/null || true; fi
	python3 -m eregion_core.runs_layout migrate "$(TEAM_DIR)/runs"
	@# FS1b: the watch's receipts of the action queue, the one subdirectory the bot mounts — made
	@# as the operator before compose (left to docker, root's: the watch could not write its receipts).
	@for d in "$(TEAM_DIR)/runs/glorfindel" "$(TEAM_DIR)/runs/glorfindel/queue"; do test ! -L "$$d" \
	  || { echo "✗ $$d est un lien : rien n'est monté (FS1b)" >&2; exit 1; }; done
	mkdir -p "$(TEAM_DIR)/runs/glorfindel/queue"
	@# SEC2b: the client's network the watch reads, the bot's other read-only subdirectory.
	@test ! -L "$(TEAM_DIR)/runs/glorfindel/network" || { echo "✗ runs/glorfindel/network est un lien : rien n'est monté (SEC2b)" >&2; exit 1; }
	mkdir -p "$(TEAM_DIR)/runs/glorfindel/network"
	@# CFG5: the configuration's state the watch alone writes, the bot's third read-only subdirectory.
	@test ! -L "$(TEAM_DIR)/runs/glorfindel/config" || { echo "✗ runs/glorfindel/config is a link: nothing is mounted (CFG5)" >&2; exit 1; }
	mkdir -p "$(TEAM_DIR)/runs/glorfindel/config"
	@# TOT1c: the console's and the bot's restore requests, masked by an empty tmpfs at the watch and the console —
	@# made before compose: on a read-only mount, docker could not make the point to mask.
	@for d in "$(TEAM_DIR)/runs/console/restore" "$(TEAM_DIR)/runs/bot/restore"; do test ! -L "$$d" \
	  || { echo "✗ $$d is a link: nothing is mounted (TOT1c)" >&2; exit 1; }; done
	mkdir -p "$(TEAM_DIR)/runs/console/restore" "$(TEAM_DIR)/runs/bot/restore"
	@# SEC2c: and writable — made by docker as root, the watch would not write the client's network there.
	@test -w "$(TEAM_DIR)/runs/glorfindel/network" || { echo "✗ $(TEAM_DIR)/runs/glorfindel/network n'est pas inscriptible — le rendre à l'opérateur, en root : chown -R $$(id -u):$$(id -g) \"$(TEAM_DIR)/runs/glorfindel\" (SEC2c)" >&2; exit 1; }
	$(TEAM_COMPOSE)$(if $(BOT), --profile bot) up -d watch war-room$(if $(BOT), bot)
	@echo "  Console de $(TEAM) → http://localhost:$$(sed -n 's/^EREGION_CONSOLE_PORT=//p' "$(TEAM_DIR)/team.env" | tail -1)"

team-stop: team-check
	$(TEAM_COMPOSE) --profile bot down

team-logs: team-check
	$(TEAM_COMPOSE) logs -f

# Ce que reçoit l'instance d'une équipe, rendu par docker compose — les valeurs de team.env
# comprises : à ne pas coller ailleurs.
team-config: team-check
	@$(TEAM_COMPOSE) --profile bot config

# D1 : chaque composant tourne seul — ses tests, les autres composants et les dépendances de
# Glorfindel absents (scripts/component_check.py ; la CI : .github/workflows/components.yml).
components-check:
	@for c in $(or $(COMPONENT),core glorfindel annatar gothmog); do \
	  $(PYTHON) scripts/component_check.py $$c --imports && $(PYTHON) scripts/component_check.py $$c || exit 1; done

# DOC1: Dagorlad's captures and loop (docs/images/dagorlad/), replayed from the sample data only
# (tests/fixtures/dagorlad_sample.json); the whole tour with VIDEO=<path outside the repository>.
# The workstation's Chromium and ffmpeg — never the CI's (docs/dagorlad.md, « Les images »).
console-shots:
	$(PYTHON) scripts/console_shots.py$(if $(VIDEO), --video $(VIDEO))
	$(PYTHON) scripts/console_shots_glorfindel.py

# ── Dev ───────────────────────────────────────────────────────────────────

venv:
	python3 -m venv .venv

# M-3 (#183) : les dépendances viennent du verrou, empreintes vérifiées (comme la CI et l'image).
install: venv
	$(PIP) install --require-hashes -r requirements/dev.txt
	$(PIP) install --no-deps --no-build-isolation -e .

# Regénérer le verrou (uv, résolution universelle : Python 3.11 et 3.12, Linux et macOS).
# Les versions déjà verrouillées restent ; UPGRADE=1 les monte toutes. Une PR, puis le harnais
# (make llm-compare) avant de redéployer Imladris : docs/operations.md, « Verrou des dépendances ».
# DEP2 (#590) : UPGRADE_PACKAGE=<paquet>[,<paquet>] monte ces paquets seuls, à leur dernière version
# d'avant UPGRADE_DATE (le jour, par défaut), dans les verrous qui les portent ; les autres sont
# réécrits à l'octet. La date admise par paquet reste dans l'en-tête du verrou, et make lock la
# reprend tant qu'elle passe LOCK_DATE (scripts/lock_flags.py) : sans elle, il redescendait le paquet.
# LOCK_DATE, UPGRADE_PACKAGE et UPGRADE_DATE (le jour, par défaut) ne sont jamais développées par make
# ni lues par le shell ($(value …), unexport — comme REF) : lock_flags.py les lit dans son
# environnement et les vérifie avant uv ; « `…` » ou « $(…) » n'y est pas exécuté.
# Puis les avis connus des verrous écrits (make audit, CI2) : une information pour la PR,
# jamais un échec de make lock.
UV           ?= uv
LOCK_DATE    ?=
UPGRADE_PACKAGE ?=
UPGRADE_DATE ?=
unexport LOCK_DATE UPGRADE_PACKAGE UPGRADE_DATE UPGRADE
lock: export EREGION_LOCK_DATE = $(value LOCK_DATE)
lock: export EREGION_UPGRADE_PACKAGE = $(value UPGRADE_PACKAGE)
lock: export EREGION_UPGRADE_DATE = $(value UPGRADE_DATE)
# --exclude-newer <LOCK_DATE> et les drapeaux propres au verrou (ses dates par paquet, UPGRADE_PACKAGE
# s'il le porte) : $$f, écrit par lock_flags.py.
LOCK_FLAGS    = --universal --python-version 3.11 --generate-hashes $$f $(if $(value UPGRADE),--upgrade)
LOCK_PKG      = python3 scripts/lock_flags.py flags $(1)
lock:
	@python3 scripts/lock_flags.py held $(LOCKS)
	f=$$($(call LOCK_PKG,requirements/dev.txt)) && \
	  $(UV) pip compile pyproject.toml requirements/build.in --extra dev $(LOCK_FLAGS) -o requirements/dev.txt
	f=$$($(call LOCK_PKG,requirements/glorfindel.txt)) && \
	  $(UV) pip compile pyproject.toml requirements/build.in --extra glorfindel --extra war-room \
	  -c requirements/dev.txt $(LOCK_FLAGS) -o requirements/glorfindel.txt
	f=$$($(call LOCK_PKG,requirements/annatar.txt)) && \
	  $(UV) pip compile pyproject.toml requirements/build.in --extra annatar \
	  -c requirements/dev.txt $(LOCK_FLAGS) -o requirements/annatar.txt
	f=$$($(call LOCK_PKG,requirements/audit.txt)) && \
	  $(UV) pip compile requirements/audit.in $(LOCK_FLAGS) -o requirements/audit.txt
	@echo "" && echo "Les avis connus des verrous écrits (make audit, à recopier dans la PR) :"
	@$(MAKE) --no-print-directory audit || echo "⚠ make audit n'a pas pu lire les avis (réseau ? son venv ?) : le relancer avant la PR — make lock n'échoue pas pour autant." >&2

# CI2 (#268) : les avis connus des trois verrous et de celui de pip-audit, tels qu'ils sont
# (pip-audit --require-hashes --disable-pip : rien n'est résolu, seul le service des avis est
# interrogé). pip-audit vient de
# son propre verrou (requirements/audit.txt, empreintes), dans un venv à part ; le workflow
# hebdomadaire (pip-audit.yml) en fait une issue par avis. Ici, il le dit seulement.
AUDIT_VENV ?= .venv-audit
PIP_AUDIT  ?= $(AUDIT_VENV)/bin/pip-audit
LOCKS       = requirements/dev.txt requirements/glorfindel.txt requirements/annatar.txt requirements/audit.txt
# R-20 (SEC14) : les avis acceptés, chacun avec sa raison — dits comme tels, jamais rouges.
AUDIT_ACCEPTED = requirements/audit-accepted.json
audit:
	@[ -x "$(PIP_AUDIT)" ] || { python3 -m venv $(AUDIT_VENV) \
	  && $(AUDIT_VENV)/bin/pip install -q --require-hashes -r requirements/audit.txt; }
	@python3 scripts/pip_audit_issues.py report --pip-audit "$(PIP_AUDIT)" --accepted $(AUDIT_ACCEPTED) $(LOCKS)

test:
	$(PYTHON) -m pytest tests/ -v

test-unit:
	$(PYTHON) -m pytest tests/unit/ -v

lint:
	.venv/bin/ruff check .

# REL1 (#269) : une release en deux commandes (docs/operations.md, « Packaging et version »).
# `release` coupe [Unreleased], change la version et la ligne « Status » du README, ouvre la PR
# chore/release-X.Y.Z ; `release-draft`, après sa fusion, crée le BROUILLON sur le sha complet
# d'origin/main et le pose sur #agents. Aucune ne publie : Jonathan publie (son CD déploie Imladris).
# Comme REF : VERSION, TITLE et NOTES se donnent sur la ligne de commande, lus par le script
# dans son environnement, jamais développés par make ni recopiés dans la commande.
RELEASE_ARGS = VERSION TITLE NOTES
unexport VERSION TITLE NOTES
release release-draft: export EREGION_RELEASE_VERSION = $(value VERSION)
release release-draft: export EREGION_RELEASE_TITLE = $(value TITLE)
release release-draft: export EREGION_RELEASE_NOTES = $(value NOTES)
release release-draft: export EREGION_RELEASE_ORIGIN = $(foreach v,$(RELEASE_ARGS),$(v):$(firstword $(origin $(v))))
release:
	@case " $$EREGION_RELEASE_ORIGIN " in *:environment*) echo "VERSION, TITLE ou NOTES vient de l'environnement : rien n'est fait. Sur la ligne de commande : make release VERSION=X.Y.Z TITLE=\"…\"" >&2; exit 1;; esac
	python3 scripts/release.py prepare$(if $(DRY_RUN), --dry-run)

# MAN1 (#664) : le manuel public. La PR d'un lot met sa brique à jour dans docs/manuel/modules.yaml,
# puis `make manuel` écrit modules.json, que la page lit (tests/unit/test_manuel.py le compare).
manuel:
	python3 scripts/manuel.py build

# NOC1 (#1251) : l'Orchestre de nuit, une unité systemd --user et son timer à 05:30 UTC
# (scripts/night/, docs/sessions.md, « La nuit »). La cible ne fait qu'appeler install.sh, qui refuse
# dans une session d'agent ou dans le worktree d'un lot ; NIGHT_MODE, NIGHT_BUDGET_USD et DRY_RUN lui
# viennent de la ligne de commande. Le mode de permission est le choix de Jonathan, jamais bypassPermissions.
night-install:
	@bash scripts/night/install.sh install

night-uninstall:
	@bash scripts/night/install.sh uninstall

night-status:
	@bash scripts/night/install.sh status

release-draft:
	@case " $$EREGION_RELEASE_ORIGIN " in *:environment*) echo "VERSION ou NOTES vient de l'environnement : rien n'est fait. Sur la ligne de commande : make release-draft VERSION=X.Y.Z" >&2; exit 1;; esac
	python3 scripts/release.py release-draft$(if $(DRY_RUN), --dry-run)

clean:
	find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name .pytest_cache -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name "*.egg-info" -exec rm -rf {} + 2>/dev/null || true
	rm -rf dist/ build/
