# Fichiers clés

_Extrait tel quel de `CLAUDE.md` le 2026-10-15 (lot DX1) : le rôle de chaque fichier et l'état local. Les règles de sûreté et les conventions restent dans `CLAUDE.md`._

## Fichiers clés

```
glorfindel-config.yaml          → source unique pour la config infra (NE PAS confondre avec detection_rules.yaml)
                                   monitoring_backends: workspace_id LAW, endpoint Prometheus...
                                   action_backends: RSV vault_name + resource_group
                                   exceptions: fnmatch patterns opt-out par VM et/ou par règle, des seules
                                   règles appliquées à toutes les VM (une règle écrite pour la VM la surveille encore)
                                   (fichier non versionné — monté en Docker volume ou présent localement)

technique_catalog.yaml          → CONTRAT PARTAGÉ Annatar↔Glorfindel (boucle purple générative).
                                   Référentiel des techniques (resource_type → [{ttp, tactic, ...}]),
                                   seul couplage entre rouge et bleu (boucle aveugle). Bloc blue
                                   (log_source/indicator_columns/expected_latency_s) consommé par
                                   detection_authoring (autoring grounded) ; bloc red (destructive/
                                   safe_target/testdata_marker/params/reference_script) par le synthé
                                   Annatar. status: implemented | planned (proven, mesurée au banc, viendra
                                   avec STM1 : un cran au-dessus d'implemented, jamais moins — tout lecteur
                                   bleu demande eregion_core.experiment.is_ready, jamais le mot seul, STM1g).
                                   Versionné (≠ config locale) ;
                                   monté en Docker (compose) + COPY Dockerfile (image autonome).

eregion_core/channel_reader.py  → SEC8, SEC16 : le seul lecteur de runs/, pour tous les composants (la watch,
                                   la console, l'analyse, Annatar) — un fichier ordinaire seulement, jamais à
                                   travers un lien, jamais bloquant, une lecture bornée ; et l'écriture tenue de
                                   même (append_line : une ligne entière ; write_file : un fichier remplacé, un lien
                                   jamais suivi). Jusqu'à SEC16 : glorfindel/channel_reader.py.
eregion_core/action_queue.py    → FS1a (#551) : la file d'actions signée, son format et sa vérification — la demande
                                   d'un service (console, bot) signée par sa clé sous eregion.action-request/1, la
                                   proposition que la watch signe sur ses cartes sous eregion.action-queue/1, les verbes
                                   (liste fermée, ceux de chaque service), les refus (liste fermée, REFUSALS) ;
                                   verify_request (pur : forme, signature, clé épinglée EREGION_QUEUE_KEYS, service,
                                   fraîcheur, nonce, verbe, débit), proposal_refusal ; la clé d'un service tirée par le
                                   code de watch_key (~/.eregion/console|bot/queue_ed25519). FS1b (#563) : la file sur
                                   le disque (deposit, read_receipt, await_receipt, ask : le geste d'un service, son reçu
                                   attendu), le drapeau EREGION_ACTION_QUEUE (enabled ; FSD1 : vrai par défaut, « 0 » seul l'éteint ;
                                   env_problems, preflight : la file tenue à ses clés, pour --check et le CD), le
                                   registre durable (SeenFile, ConsumedFile, fsync), le débit avant le registre,
                                   proposal_fresh ; `python -m eregion_core.action_queue public|pin` (make queue-keys).
                                   FS1c (#571) : deposit_request (déposée, jamais attendue), follow (une lecture : reçu,
                                   waiting, not_taken, untrusted — un reçu d'une autre clé dit avec les deux empreintes —,
                                   unknown), receipt_said, posture (le statut signé de la watch : frais, en écriture, qui
                                   épingle cette clé), pin_problems, `pin <service> --draw` — docs/design/file-actions-signee.md
                                   SEC-B (#634) : decision_fields, sign_fields (la watch signe ses propres champs), la
                                   demande comparée à la proposition à l'octet, not_ascii ; les registres sous un flock
                                   entre processus (_between_processes : seen.json.lock, consumed.json.lock)
glorfindel/queue_watch.py       → FS1b (#563) : la watch relève la file (le défaut, FSD1 ; pas avec EREGION_ACTION_QUEUE=0), dans un fil
                                   à elle — reçu received, vérification, rattachement, gardes rejouées, posture,
                                   proposition consommée, accepted, exécution sous _vm_lock, done/failed ; reçus et
                                   statut signés (runs/glorfindel/queue/), cartes queue_tampered (critiques) et
                                   queue_unavailable ; recover : un arrêt entre réclamation et fin dit interrupted.
                                   SEC-B (#634) : la cible exécutée est celle de la proposition (_signed_target) ; une
                                   liste d'attente bornée et prioritaire (BACKLOG, CONTAIN : busy, no_slot) ; une watch
                                   par HOME (hold_the_queue, ~/.eregion/watch-queue/watch.lock, SecondWatch)
glorfindel/restore_executor.py  → FS1g (#1127) : l'exécuteur de restore, le service `restore` (profil restore) — relève
                                   runs/console/restore et runs/bot/restore (eregion_core/restore_queue.py : un domaine à
                                   lui), vérifie, rejoue la garde de la carte (approval.restore_refusal), le moment, un
                                   restore à la fois (jobs.restore_claim), l'humain du bot ; le second facteur (TOT1)
                                   absent refuse tout ; jobs.start_restore sinon ; reçus signés dans runs/restore/ ;
                                   refuse de démarrer sans drapeau, sans paire, ou quand IMDS répond. Le dépôt de la
                                   console : eregion_console/restore_requests.py ; celui du bot : glorfindel/bot_restore.py
eregion_core/identity_queue.py  → IR1cd (#1505) : la file d'identité, sur le modèle de restore_queue — la proposition
                                   que la watch signe sur une carte d'identité du tenant de test (plane identity, sous
                                   eregion.action-queue/1 ; glorfindel/identity_proposal.py, depuis son propre plan), la
                                   demande de la console (runs/console/identity/<id>.json, eregion.identity-request/1,
                                   15 min de vie), verify (l'interrupteur EREGION_IDENTITY_QUEUE d'abord), le registre
                                   des nonces d'identity (~/.eregion/identity/seen.json, request:<id>), proposal_refusal ;
                                   le bot ne demande aucun verbe. Lue par identity (IR1cf), déposée par la console (IR1ce)
glorfindel/identity_executor.py → IR1cf (#1603) : l'exécuteur d'identité, le service `identity` — relève
                                   runs/console/identity, attend l'approbation d'un verbe lourd, vérifie la demande,
                                   relit la carte, proposal_refusal puis identity_operator.verify sur la proposition
                                   rendue, ses gardes (§3.3), le débit, son registre avant Graph, Graph relu ; ne fait
                                   que entra_disable_principal et son retour ; un refus critique fait une carte ; refuse
                                   de démarrer (startup_refusal). Ses ports : glorfindel/identity_register.py (le
                                   registre, le débit), eregion_core/identity_receipts.py (reçus signés,
                                   eregion.identity-executor/1), glorfindel/providers/azure/entra_write.py (Graph),
                                   glorfindel/providers/azure/identity_evidence.py (la preuve relue dans le workspace)
glorfindel/token_point.py       → IR1ci : le point de jeton de la VM (169.254.169.254) sondé, trois verdicts —
                                   silencieux (délai écoulé : la règle DROP), joignable, erreur ; seul le
                                   premier laisse démarrer : la sonde de make imladris-identity-start et la
                                   garde d'entrée du service identity (docker-compose.yml)
eregion_core/identity_operator.py → IR1ch (#1503) : l'approbation d'un verbe lourd d'identité par l'opérateur —
                                   sign (l'empreinte de la demande et le nom tapé, eregion.identity-operator/1), verify
                                   pour identity (clé épinglée EREGION_OPERATOR_KEY, la demande par son empreinte, la
                                   fraîcheur, le nonce), loads_strict ; <id>.operator.json à côté de la demande
eregion_core/operator_key.py    → IR1ch : la clé de l'opérateur (draw, load) — sur le poste, jamais sur
                                   Imladris (anciennement H0), ~/.eregion/operator/operator_ed25519, chiffrée par sa phrase de passe (Q9.9 : les
                                   sessions de code liraient un fichier en clair), clé d'OpenSSH, bcrypt
scripts/identity_act.py         → IR1ch : make operator-key (tirer la clé, imprimer son épingle), make identity-act
                                   REQUEST=<id> (lire la demande sur Imladris par le SSH épinglé seul, la montrer en
                                   JSON ASCII, le nom tapé, la phrase sans écho, signer, déposer) ; refusé dans une
                                   session d'agent, sur Imladris, sans terminal
scripts/identity_remote.py      → IR1ch r2 : ce que make identity-act joue SUR Imladris (python3 -I -c, la
                                   bibliothèque standard) — read, deposit dans eregion/runs/console/identity, chaque
                                   répertoire ouvert sans lien, le fichier depuis son descripteur
glorfindel/approval.py          → FS1b : les gardes d'un geste humain, un seul code pour la console et la watch —
                                   approval_refusal (l'âge : last_seen pour la console, l'issued_at signé pour la
                                   watch), address_refusal, scope_refusal, held_isolation/held_block(s), in_perimeter,
                                   discord_refusal, verify_approved
glorfindel/gestures.py          → FS1b : la levée et le reset de la CLI en fonctions (release_needed, reset_targets,
                                   reset_apply), appelées par la CLI et par la watch ; CMD1 : les confinements
                                   de la main d'un humain, glorfindel isolate et block (direct_refusal,
                                   address_refusal, contain : les gardes et la vérification de l'approbation) ;
                                   CMD1b : la zone d'inscription dite avant la question, jamais un refus (tags_read,
                                   TAGS_READER, zone_of, READ_TIMEOUT_S)
glorfindel/probation_decision.py → LEV4 (#690) : la décision de la probation, en tête de `decide` — un signal dans
                                   l'invité après le seuil (min(fin du job, création du disque restauré)) réisole par le
                                   code (`decided_by=probation`), selon le mode de la VM et la garde d'attribution ; le
                                   plan de contrôle et `assets.probation_card` : une carte ; jamais le modèle, jamais
                                   une mémoire (aucun cycle stocké)
glorfindel/probation_end.py     → LEV4 : la fin (`end_pass`, par watch/probation_tasks.py) — la règle retirée et relue
                                   partie, l'état effacé, la carte `probation_ended` ; un retrait qui échoue garde
                                   `ending` ; une probation suspendue ne finit jamais par son horloge
glorfindel/probation_cli.py     → LEV4 : `glorfindel probation status | end | extend`
glorfindel/reassert_probation.py → LEV4 : la règle des ports relue comme un blocage, reposée une fois hors
                                   human_only, puis une alerte (docs/design/reaffirmation.md §3.7)
glorfindel/rule_probation.py    → LEV4 : la surveillance renforcée du RulePoller — `assets: [probation]` (une règle sur
                                   les seules VM en probation) et `probation_query` (sa variante sur elles) ; jamais
                                   dans le prompt
glorfindel/arrival.py           → ING2 : `late_s`, la sélection d'une règle à l'arrivée de ses lignes — les formes de
                                   KQL reconnues (`selection_s`, refuse au doute), la validation au chargement
                                   (`late_of`), les fenêtres qui ne vont pas ensemble (`window_notes`), la note des
                                   règles jugées sur `TimeGenerated` seulement (`time_only`),
                                   les colonnes `Ing*` retirées de la ligne (`split`), la durée d'une identité (`kept_s`)
glorfindel/signal_timing.py     → ING2 : le seul à écrire `signal_timing.jsonl` ; rien de la décision ne le lit
glorfindel/providers/azure/probation_ports.py → LEV4 : la règle des ports planifiée, par contenu (fonctions pures) —
                                   deny Tcp depuis Internet vers les IP de la carte, 22/3389/5985/5986, posée là seulement
                                   où la VM est exposée, après les allows étroites (au plus /24 ou /64, Q10) et avant la
                                   première large ; une large avant une étroite : la levée retenue (cas 7)
glorfindel/providers/azure/probation_rule.py  → LEV4 : la règle sur Azure (`glorfindel-probation-*`) — les NSG que la VM
                                   aura hors de la quarantaine, la pose et la relecture AVANT le retrait de la
                                   quarantaine, le retrait à la fin, sa lecture par la réaffirmation
eregion_console/action_requests.py → FS1b : le côté console de la file (ask, answer) — les routes d'écriture, par défaut
                                   (FSD1) ; FS1e : le seul chemin, EREGION_ACTION_QUEUE=0 refuse le geste. FS1c : deposit, follow, withdraw, waiting, posture — la route
                                   rend l'id de sa demande, la page suit le reçu (GET /api/queue/<id>)
eregion_core/runs_layout.py     → SEC18 (N-05) : runs/ un répertoire par écrivain — glorfindel/, console/, annatar/,
                                   gothmog/, orodruin/, verdicts/, bot/ (FS1b : ses demandes de la file, queue/ ; FS1c : ses gestes,
                                   manual_actions.jsonl — HANDS, hand(), EREGION_RUNS_WRITER) ; ce que chacun tient (belongs), où un lecteur trouve les
                                   campagnes et les rapports (campaign_dirs, find_campaign, run_reports), où l'analyse
                                   écrit (campaign_output), ce qui n'est pas lu, dit une fois (survey, say_strays), le
                                   rapport d'un run tenu contre son répertoire (report_refusal), la migration de
                                   l'ancienne disposition (migrate ; python -m eregion_core.runs_layout migrate|survey,
                                   make runs-migrate, runs-survey). Bibliothèque standard seule (Imladris, anciennement H0, la lance hors image).
eregion_core/exercise.py        → B2 : fenêtres d'exercice des injecteurs. Annatar en ouvre une avant de toucher sa
                                   cible (setup compris) et la ferme en fin de run : runs/<injecteur>/exercises/<run_id>.json
                                   (run_id, injector, kind, experiment, targets, start, end, expires ; ou
                                   EREGION_EXERCISES_DIR). Glorfindel en tire la source d'un cycle (exercise/real) ; elle
                                   lit celles d'Annatar, de Gothmog et les siennes (tirées du canal, runs/glorfindel/
                                   exercises), windows_dirs, et ne purge que les siennes (SEC18).
eregion_core/exercise_channel.py → O1 : les fenêtres d'Orodruin vers la watch hébergée (conteneur exercises).
                                   Porte aussi les campagnes finies (campaigns/<id>/…, #167) et le rapport d'un
                                   run seul (blob runs/<run_id>.json, #193) ; sur Imladris, tout ce que la watch tire va
                                   dans son répertoire, runs/glorfindel/ (SEC18) — runs/glorfindel/.pulled-runs/<run_id>
                                   marque un rapport tiré du canal (jamais écrit par-dessus un run d'Imladris).
eregion_core/watch_channel.py   → #159 : le sens retour (conteneur watch) — heartbeat.json {at, since, windows, covers (SEC21b)} et
                                   detections/<run_id>/<signal_id>.json, écrits par la watch hébergée (Publisher,
                                   thread watch-channel), lus par l'attente d'Annatar ; miss_unprovable → unknown.
eregion_core/watch_gate.py      → V1 (#214) : avant chaque run d'Annatar et de Gothmog, avant tout appel au
                                   cloud, le battement de la watch (canal retour, ~/.glorfindel/watch_heartbeat) ;
                                   refusal() dit depuis quand date le dernier ; --without-glorfindel → le rapport
                                   porte metrics.without_glorfindel.

gothmog/                        → G0 : pannes déclarées. experiments/<id>.yaml (schéma E1, kind fault) ;
                                   engines/chaos_studio.py (ARM REST : lire l'expérience et ses cibles,
                                   démarrer/suivre/annuler, chaque écriture journalisée par Orodruin avant
                                   l'appel) ; probes.py (état normal) ; runner/engine.py (le déroulé) ;
                                   runs/gothmog/<run_id>.json (forme d'Annatar) + runs/gothmog/<run_id>_signals.jsonl
                                   (son répertoire, SEC18 ; la watch ne lit de signaux que dans runs/annatar/).

glorfindel/
  config.py             → GlorfindelConfig + load_glorfindel_config() — charge glorfindel-config.yaml
                          ExceptionConfig.is_excluded(asset_name, rule_name) — opt-out fnmatch
                          edit_config(path, op, base, vms) — CFG4 : l'écriture, sous le verrou, en aller-retour ;
                          CFG4b : loud et loud_said, l'annonce forte comptée sur vms (None : le registre de la
                          découverte ; vide ou illisible : le compte en entrées, dit)
                          AutonomyConfig : resolve(nom) (le mode, parmi les entrées qui en portent un) et, PRI2a,
                          level_of(nom) (la priorité : essential, standard, quiet), is_critical, critical_count
  config_assets.py      → PRI2a (#1219) : la section assets: et l'ancien autonomy:, lus strictement dans un seul
                          modèle ; les deux ensemble refusés ; la note de l'ancien format (form, notes)
  config_migrate.py     → PRI2a : `glorfindel config migrate` — autonomy: → assets: à valeurs égales (neutre),
                          --to autonomy pour revenir (jamais un mode plus hardi) ; l'opération migrate de CFG4
  config_edit.py        → CFG4 : apply_change(texte, op) → texte, pour une liste fermée d'opérations (set_mode,
                          unset_mode, set_default_mode, exclude, unexclude, never_block_add/remove, migrate),
                          inverse(), digest() ; PRI2a : chaque écrivain garde le format du fichier (form_paths)
  config_class.py       → CFG4 : classify(avant, après) — relâche, resserre ou neutre, des deux textes seuls, sur le
                          modèle lu (PRI2a : la priorité nom par nom, par level_of ; allow_destructive sur le modèle)
                          CFG4b : loud(avant, après, vms) — l'annonce forte (Q11), comptée en VM réellement
                          touchées, à part de la classe
  relaxed.py            → CFG3 : la vue « Relaxed » — chaque entrée qui relâche (exclusions, modes hardis, latents
                          compris, never_block du client, administrateurs attendus, accès d'enquête, zones exposées,
                          origines attendues — CFG3c, en vigueur selon GLORFINDEL_LATERAL lu par la watch —,
                          réseaux nommés cités, découverte coupée d'un backend — CFG3b), classée par classify ;
                          compute/publish (la watch, chaque minute,
                          runs/glorfindel/config/relaxed.json), load (la console, en lecture seule)
  config_history.py     → CFG5 : l'historique (runs/glorfindel/config/history.jsonl) — une ligne par changement,
                          son auteur, son opération, sa classe, ses condensés, son diff montré, les backends retirés ;
                          chaque ligne écrite en entier ou levée (ATW2 : une écriture courte reprise, une qui n'écrit
                          rien lève, dite à l'auteur — la watch dit aussi ses lignes « first » et « lost ») ; levée veut
                          dire non écrite : ce qu'elle a laissé est tronqué sous le même verrou (sinon le saut de ligne
                          de la suivante rendait lisible un `config confirm` dit en échec) ; une ligne restée coupée (la
                          troncature refusée aussi, dite au journal) ne prend jamais la suivante : chaque ligne commence
                          par un saut de ligne quand le fichier ne finit pas par un ; `read` lit history.1.jsonl puis
                          history.jsonl (READ_MAX depuis la fin, sans trou : history.1 seulement si history.jsonl est
                          lu entier), sans verrou, refait si un écrivain les a tournés entre-temps (au plus 8 fois,
                          puis OSError : jamais [] en silence) ; un journal vide ne tourne jamais (HST2)
  config_applied.py     → CFG5 : ce que la watch applique (applied.json) — reconcile (au démarrage, chaque minute,
                          après une demande), merge objet par objet (ce qui relâche retenu), le défaut prudent si
                          applied.json est perdu ; applied_text, que load_glorfindel_config lit derrière le drapeau
  config_requests.py    → CFG5 : une demande de configuration de la file appliquée par la watch (base, L2, écriture,
                          historique) ; config_cli.py : glorfindel config history / held / confirm
  discovery.py          → AssetRegistry (thread-safe, persist ~/.glorfindel/discovered_assets.json)
                          SEC2b : le réseau du client lu toutes les 10 min (network_reader → client_network_watch.refresh)
  client_network.py     → SEC2b : le réseau du client gardé (runs/glorfindel/network/client_network.json), Snapshot (état,
                          degraded(), entries(), resolve() par nom exact) ; client_network_watch.py : la lecture,
                          ses cartes (client_network_unreadable, network_changed), les lignes du démarrage ;
                          ses listes : vnets, public_ips, prefixes, frontends, nics (SEC2c), local_gateways,
                          vpn_sites, expressroute (ISO15 : les sites du client, {id, name, addresses, prefixes})
  config_networks.py    → SEC2b : la section `networks` (réseaux nommés), lue strictement
  config_zones.py       → SEC2c : `network_zones.exposed` (la zone exposée), lue strictement : étroite (/16, /48),
                          jamais la plateforme ni le bouclage ; SEC2d : `network_zones.expected_origins`, lue de même
  lateral.py            → SEC2d : le mouvement latéral, derrière GLORFINDEL_LATERAL (éteint par défaut) — la variante
                          de ssh-brute-force, les origines attendues écartées (RulePoller), la carte de la VM source
                          (lateral_source, proposée, jamais exécutée seule ; lateral_unknown_source sinon)
  exposed_zone.py       → SEC2c : un seul hôte de la zone exposée (`judge` : ni NAT, ni équilibreur, ni appliance,
                          ni IP partagée), la marque d'échéance d'un blocage (`mark`) ; exposed_blocks.py : la levée
                          à 24 h ou au changement de VM, ses cartes (exposed_block_lifted, exposed_block_lift_failed ;
                          exposed_block_rule_kept, ISO27 : une règle que la garde du déblocage garde exprès, au repos)
  internet_blocks.py    → BLK1 : l'échéance d'un blocage d'Internet, 7 jours après la dernière détection de l'adresse,
                          le plafond de garde de 200 blocages par NSG (zone exposée comptée, les plus anciens
                          d'Internet levés, une paire partagée retirée entière), jamais un blocage posé à la main
                          (`placed_by: manual`, BLK1c) ; internet_lift.py (BLK1c) : la levée sous le verrou de la VM
                          et de l'adresse, rejugée là (politique rechargée, plafond recompté), retenue sur ce que le
                          connecteur ne lit pas (`lift_unreadable`), dite dans son fil (vm_notices), tracée ;
                          internet_seen.py : la dernière détection de chaque adresse, notée par la watch au moment de
                          sa ligne, le plancher du registre (une adresse absente : pas vue depuis lui, jamais « jamais
                          vue » ; tout moment borné par lui) et les verrous des notes ;
                          watch/internet_expiry_tasks.py : la passe du ménage, environ chaque minute
  discovery.py (suite)  → DiscoveryService — thread daemon. Cadences DÉCOUPLÉES :
                            discovery (LAW Heartbeat, cheap) toutes les 60s → VM allumée apparaît vite ;
                            posture (RSV/NSG par VM, cher) throttlée à interval_s (défaut 30min) → pas de matraquage RSV.
                          _discover_from_azure_monitor() → LAW Heartbeat query → liste VMs actives
                          _classify_asset(rid) → (kind, parent) : AKS réel (le heartbeat AMA résout l'id
                          des nœuds vers le managed cluster .../Microsoft.ContainerService/managedClusters/<n>,
                          partagé par tous les nœuds) → kind="aks_node" + parent=<id cluster> (clé de groupage) ;
                          instance VMSS directe (.../virtualMachineScaleSets/<vmss>/virtualMachines/<n>) →
                          kind="vmss_instance" + parent=<id VMSS> ; VM standalone → ("vm",""). DiscoveredAsset
                          porte kind/parent (defaults rétro-compat cache) → /api/state → la console replie par parent.
                          Clé : l'ID de ressource pour une VM (troisième passe T1 : deux VMs de même nom
                          d'hôte dans deux groupes étaient fusionnées), le nom pour un nœud de cluster.
                          replace_for_backend() : refresh + rétention — une VM absente du Heartbeat (éteinte)
                          est retenue (last_seen figé) tant que gap < GLORFINDEL_DISCOVERY_RETENTION_H (défaut 8h), puis évincée
                          None sur erreur query → cache conservé (pas d'éviction sur panne)
                          audit.run() lance NSG/backup/compute en parallèle (le RSV ne s'empile plus sur le reste)
  agent.py              → LangGraph 10 nodes (_SOURCE_LANGUAGES : la carte de detection_authoring.py, une seule)
                          load_context → [poll_detection | propose_detection_rule]
                          → confirm_facts → investigate → decide → execute_action → verify_action → store_cycle
                          ENQ5b : GLORFINDEL_ENQUIRY=loop — investigate lance la boucle de l'enquête, decide lit
                          l'enquête (glorfindel/enquiry/interrupteur.py, production.py, decision.py, memoire.py) ;
                          fixed (le défaut) : rien ne change, à l'octet
  enquiry/references/   → (dans ~/.glorfindel/) la mémoire de l'enquête par objet, un fichier par VM et par
                          règle, écrit par la watch seule en loop (ENQ5b, memoire.py)
  actions.py            → façade (A1, 26/10) : `from glorfindel.actions import X` marche pour chaque nom
                          de l'ancien fichier de 4 394 lignes, découpé sans changer son texte. Un seul espace
                          de noms : un nom écrit à travers elle (monkeypatch de `_ISOLATION_STATE_DIR`, `_vm_lock`…)
                          l'est dans chaque module qui le lie ; un nom est lu dans son module, à jour.
                          Sur glorfindel.actions : monkeypatch.setattr, jamais mock.patch (il supprime le nom
                          en sortie : la façade refuse, la valeur patchée resterait partout) ; ou mock.patch
                          sur le module d'origine (ce module seul).
  response/             → cœur neutre : policy.py (AUTONOMOUS_ACTIONS, HUMAN_APPROVAL_REQUIRED, erreurs,
                          isolation_verdict, single_host_ip), ids.py, state.py (~/.glorfindel/isolation, blocks),
                          locks.py (_vm_lock, _quarantine_lock)
  providers/interface.py → MC0 : CloudConnector, DetectionConnector, et les capacités qu'un fournisseur déclare
                          (Capability : nom commun, actions servies, droits requis) ; capabilities_of(connector) —
                          la préparation (readiness.py) lit les droits là, plus dans ses propres constantes
  providers/azure/      → le seul adaptateur, le seul endroit de glorfindel/ qui importe le SDK Azure
                          (tests/unit/test_provider_boundary.py, étape CI « Provider boundary ») :
                          connector.py (AzureConnector = un mixin par préoccupation + garde d'abonnement + verrou
                          de VM sur les écritures), nsg.py (règles lues par contenu), network.py, quarantine.py,
                          isolation.py (+ run_command.py : la Run Command attendue une fois, puis son statut relu sur
                          Azure — la coupure `pending`, son poller gardé, DRN1), release.py (+ release_origin.py : le NSG d'origine remis, INV18 ; gone.py : la VM supprimée, I7S), verify.py, blocks.py, verify_block.py, unblock.py, backup.py (+ restore_job_status,
                          lu par jobs.py), restore.py (+ restore_rights.py : ses droits lus avant de toucher la VM, les refus dits sans id, RST1), sweep.py (+ reset_bare.py : ses cartes nues), readers.py (check_permissions, check_nsg_access,
                          list_nsgs, check_compute_access… ; + public_ips.py : l'IP publique de chaque carte, IPS1a), sdk.py (warm-up), capabilities.py,
                          subscriptions.py (SUBN1 : le displayName d'un abonnement, GET /subscriptions/{id} en REST,
                          un GUID seulement, le statut et le code d'erreur d'ARM sans son message), monitor.py
                          (AzureMonitorDetector, réexporté par detectors.py), activity.py (AzureActivityDetector, AL1 :
                          le journal d'activité, détection seule ; écritures de Glorfindel écartées, ses règles marquées),
                          own_run_command.py (SID1 : son Run Command hors de la coupure des sessions d'une
                          isolation qu'il a enregistrée — `drains_at` de l'état — est une carte critique),
                          flow_blobs.py (SEC-A3f : la source de preuve `flow_blobs`, une connexion à sshd lue dans
                          les blobs des VNet flow logs ; + flow_records.py : le blob lu strictement et le critère ;
                          flow_store.py : le seul compte déclaré, ses blocs nouveaux ; flow_access.py : les cartes de
                          la VM du registre, les écrivains du compte, CR15), en REST, lecture seule,
                          entra.py (AzureEntraDetector, C2 : les journaux d'Entra ID, détection seule ; seuils en code,
                          identité de Glorfindel marquée acteur ou cible, jamais écartée ; texte et étapes des cartes)
                          graph.py (IR1a : Microsoft Graph en lecture seule, un GET et rien d'autre ; Unreadable : un droit,
                          une erreur, un délai), entra_plan.py + entra_items.py + entra_grants.py (IR1a : le plan d'une carte
                          identity_change, par le code, ses ids lus dans Graph, jamais inventés), entra_check.py (IR1a : Verify,
                          held / not_held / unreadable, jamais held sans la réponse de Graph),
                          identity_contract.py (IR1b : le contrat de l'exécuteur d'identité, lu à son
                          démarrage — son jeton Graph puis ses droits relus en lecture seule, contre la
                          liste fermée ; beyond_contract, contract_unreadable : passif, il refuse de
                          démarrer ; `glorfindel identity-contract`. Son application : Terraform d'Imladris,
                          infra/glorfindel-host/identity_executor.tf, désactivée par défaut)
                          backup.py : check_backup_points ; list_backup_items(vault, rg) → inventaire RSV vault-wide (protected items + last RP/state),
                          indépendant de l'état des VMs (source de vérité backup même VM éteinte). Cheap leg : 1 appel
                          paginé, pas de count RP par item (count = check_backup_points par VM, opt-in). Read-only OK.
                          readers.py : list_nsgs() → inventaire NSG réel (network_security_groups.list_all) : tous les NSG +
                          associations (subnets/nics) + `vms` (resource_ids gouvernés, via nic→vm/subnet→vms d'un
                          network_interfaces.list_all) + restriction Glorfindel (rule `glorfindel-*`). Corrige le
                          sous-comptage de check_nsg_access (dérivé par-VM : rate le NSG subnet quand la NIC a le
                          sien, le NSG d'un subnet AKS, les VMs éteintes). `vms` → console : flag monitored
                          (VM hors-LAW = angle mort) + glow de la/les carte(s) VM au survol. Read-only OK.
  detectors.py          → detector_for() ; DetectionConnector et AzureMonitorDetector (poll 10s) + run_query()
                          vivent dans providers/ depuis A1, réexportés ici
                          run_query/poll_alert REMONTENT les échecs de query (lèvent), ne les avalent
                          plus en `[]`/no-match : un LAW injoignable (supprimé/IAM/GUID faux) était
                          indistinguable d'un LAW sain sans détection → détection aveugle en silence +
                          fausse éviction discovery. poll_alert ne lève que sur échec PERSISTANT (jamais
                          un seul SUCCESS dans la fenêtre ; 0 row sur query réussie = no-match légitime).
                          Handlers en aval déjà prêts (discovery except→None garde cache ; poller
                          except→last_error ; investigate try→[]). /api/state.monitoring_backends porte
                          `reachable`/`last_error` (dérivé du poll status) → la console rougit le DETECT.
  caller_who.py         → WHO1 : qui a fait l'opération, le champ `who` d'une carte du plan de contrôle (nom, lu
                          où, oid/app en minuscules, ip, at, status, marques, known) ; affichage seul, jamais dans
                          la dédup ; la lecture que `_caller_said` partage. WHO2 : `known` = injector (Orodruin),
                          la marque `not_by_injector`, `source` (EXERCISE vérifie l'appelant) et `who.window` ;
                          WHO5 : `who.injector`, le nom de l'injecteur (Orodruin, Stratus engine), de la même
                          lecture que `known` (`_known`), affichage seul
  injector_identity.py  → WHO2 : l'identité de l'injecteur (EREGION_INJECTOR_OBJECT_ID, oid ou app, en minuscules) ;
                          vide ou illisible → aucune carte du plan de contrôle n'est un exercice, et elle le dit
                          ; WSUB1 : la ligne du moteur Stratus (EREGION_STRATUS_OBJECT_ID, EREGION_STRATUS_CLIENT_ID)
  engine_exercise.py    → WSUB1 : la fenêtre du moteur Stratus, sur son abonnement dédié (EREGION_STRATUS_SUBSCRIPTION,
                          N8 contre AZURE_SUBSCRIPTION_ID et EREGION_PROTECTED_SUBSCRIPTIONS) ; une opération rangée
                          sur aucune VM n'est un exercice que faite par le moteur, à l'heure de la ligne ; ne lève jamais
  own_identity.py       → WHO1 : les identités configurées de Glorfindel (AZURE_CLIENT_ID, GLORFINDEL_OWN_CALLERS,
                          en minuscules), lues une fois pour le dossier (`dossier_platform.own_ids`, qui y ajoute
                          celles du jeton) et pour `known` du champ `who` ; module neutre : il n'importe rien du
                          dossier (la porte garde sa propre lecture, `providers/azure/door.py`)
  card_target.py        → AL1c : ce qu'une carte du plan de contrôle ou d'identité vise (le NSG et ses VM, la VM
                          d'un disque, la portée d'un rôle, le groupe, l'identité), lu dans la ligne ; Topology : ce
                          qu'Azure en dit (ReadersMixin.control_topology), en cache — jamais une VM sans lien
  detection_rules.py    → DetectionRule dataclass + RulePoller (continuous polling, status persistence)
                          load_config(path, glorfindel_cfg=None, client_layer=True) — workspace_id résolu depuis
                          glorfindel_cfg ; P1 : la base `path`, puis la couche du client par-dessus (merge_layers :
                          une règle du client du nom d'une règle de base la remplace, `disable: [nom]` la désactive,
                          tout est dit — DetectionConfig.notes, journal une fois par processus ; DetectionRule.layer)
                          _resolve_backend_for_rule() — la règle se LIE au backend de glorfindel-config :
                            backend nommé s'il existe ; sinon fallback sur l'unique backend du type de la règle
                            (cas mono-LAW → le nom dans detection_rules.yaml devient optionnel). Échec bruyant
                            (warning) si nom absent / ambiguïté / 0 backend — jamais de workspace_id="" silencieux.
                            Règle non résolue → enabled=False (ne poll pas). monitoring_backend_name = nom RÉSOLU
                            (l'asset matching de expand_for_discovered en dépend). start()/expand respectent enabled.
                          RulePoller.expand_for_discovered(registry, glorfindel_cfg) — démarre threads
                          par (règle auto_apply, asset découvert), thread s'arrête si asset évincé
  audit.py              → « Disk write sampling » (`_check_perf_sampling`, si un workspace est configuré) : cadence réelle du compteur Disk Write Bytes/sec de la VM sur 1 h — ≤ 25 s mode fin, au-delà mode grossier (warn), aucun échantillon = détection ransomware aveugle (warn + correctif DCR) ; « Syslog » (`_check_syslog` : la VM envoie-t-elle du Syslog depuis 1 h, quelles facilities) — les deux lisent la VM par son `_ResourceId` seul, jamais par `Computer` ; sans ligne sous son identifiant, elle est absente, et les lignes sous son nom d'hôte sans `_ResourceId` sont comptées et dites (`unattributed`), jamais prises pour les siennes (SEC-Ib) ; « Detection rules » (`_check_rule_coverage` → `rule_coverage()`, pur : chaque règle qui s'applique à la VM, sa table (`rule_table`, la première que nomme la requête) et son état — `covered`, `blind` (sa table ne reçoit rien de la VM), `unknown`, `error` (dernier poll en échec, `rule_status.json`), `not_vm` (lignes venues d'ailleurs : stockage, identité), `excluded`, `disabled`). Tous trois en action `detection`, seulement avec un workspace (P4). « NSG precedence » est relu après coup comme la préparation le fait (`_align_precedence`, P2) : ok si l'isolation passe par le NSG de quarantaine (`readiness.isolation_by_quarantine`), réserve (warn) sinon et pour un blocage — jamais un échec
                          AuditCheck (+ champ `data` structuré : nsg/nsg_scope + nsgs[] multi-NIC, points/protected), AuditResult,
                          run() — NSG/backup/compute readiness checks en parallèle, IAM gap detection
  proposed_rules.py     → record/pending/approve()/reject() — detection rule proposal lifecycle ; approve() écrit
                          la règle dans la couche du client (P1), jamais dans la base livrée ; chaque écriture du
                          magasin sous son verrou, réécrite entière (SEC4b)
  reassert_cards.py     → SEC4b : ce que la réaffirmation dit sans agir — say_bypass (V-16 : une allow d'un tiers
                          avant nos refus, carte `bypassed` une fois par changement, jamais retirée) et
                          say_unreadable_states (carte `state_unreadable`, state_alerts.json), say_left (I4A,
                          carte `rule_left`), say_unverified (SEC13, V-16 : une vérification qui lève, carte
                          `unverified` une fois, fermée quand elle repasse) ; L2C : une marque ne fait taire que la dernière carte, fermée par un humain
  drain_watch.py        → DRN1 : la coupure des sessions encore en cours sur Azure après 300 s, relue à chaque passe
                          de la réaffirmation ; une carte `drain_pending` tant qu'elle tourne, fermée quand elle
                          aboutit, ou une carte `verification_failed` qui dit « coupure refusée », « sessions restées
                          ouvertes » ou « coupure jamais aboutie » (30 min, ou la watch redémarrée, ou la VM isolée par un
                          autre processus : `asked_at`, le nonce) ; la carte d'abord, puis l'état
                          ; DRN2 : la clôture de chaque coupure annoncée en attente, une fois, par son nonce,
                          dite d'après l'état (`drain_closure_due` tant qu'elle n'est pas dite), jamais d'après une notice
  vm_notices.py         → DRN2 : ce que la watch dit d'une VM hors d'une carte (la clôture d'une coupure ; JUG1 :
                          l'annonce de chaque action autonome), une fois par clé : dans le fil Discord de la VM
                          (le bot) ou par le webhook ; `vm_notices.jsonl` ; JUG2 : le bot muet (son battement),
                          l'annonce d'une action prise seule par le webhook, le rôle pingué (`say`, `relay_pass`) ;
                          JUG2b : la clôture d'une coupure aussi, sans ping, dite par la passe ; `relay_pass` dans son propre fil
                          (la boucle de la watch n'attend aucun webhook), chaque POST borné à 10 s (DNS compris),
                          3 tentatives au plus par notice (`tries` : ce qui a peut-être livré ; rien parti, rien compté) ;
                          JUG2c : sans bot, sous le verrou d'une VM ou dans la réaffirmation (`must_defer`), la clôture
                          et les cartes mises en file (`queue_card`, `via: outbox`), postées par la passe (`serve`, `_kick`)
  bot_beat.py           → JUG2 : le battement du bot Discord (`bot_heartbeat.json`) — écrit à chaque tour par
                          le bot, lu par la watch : absent, illisible, daté du futur ou de plus de 3 min
                          (`MUTE_AFTER_S`), le bot est muet ; ne décide que du chemin d'une annonce
  reassert_quarantine.py → I1F, I1S, ISU : les NSG de quarantaine modifiés, lus à chaque passe quel que soit
                          l'état local — _report_altered_quarantines, quarantine_alerts.json (sorti de
                          reassert.py par RB1, sans changement de comportement ; L2Q : un changement qui revient est redit)
  rule_layers.py        → P1 : la couche du client — write_client_rule (atomique, verrou, refuse d'écrire sur une
                          couche illisible), migrate (règles approuvées dans la base avant P1 → couche ; une
                          règle au workspace en ligne liée à son backend). P1 n'exporte pas : l'export d'une règle généralisée, sans identifiant, est reporté à un lot rattaché à P2 (relu par un humain avant tout envoi)
  detection_authoring.py → moteur d'autoring grounded (boucle purple GÉNÉRATIVE, côté bleu).
                          load_catalog()/catalog_entry() (lit technique_catalog.yaml),
                          fetch_table_schema() (KQL getschema — schéma RÉEL du LAW, best-effort),
                          author_rule() (appel LLM grounded partagé : catalogue + schéma → règle
                          proposée ; flag grounded_schema). techniques_needing_rules() (sélection
                          cold-start). Source UNIQUE du tool+prompt d'autoring (agent.py importe).
                          Deux appelants : propose_detection_rule (réactif) + `propose-rules` (proactif).
  memory.py             → CycleMemory ChromaDB (confidence + past_cycles_used) ; SEC4a : identifiant tiré par la mémoire
                          (jamais remplacé), tout signal ne reçoit que des cycles réels, un par (signal_id, action, run_id) ;
                          SEC17 : un cycle daté par l'hôte (stored_at), la recherche bornée à memory.max_age_days (90 j),
                          ce qu'elle écarte compté (age_census, `glorfindel report`), rien d'effacé ; un cycle sans date
                          daté par la borne de B2 (B2_FLOOR, 16/10/2026). MEM2 : l'interrupteur GLORFINDEL_MEMORY
                          (memory_mode) ; CycleMemory ouvre DistanceMemory (ChromaDB, le défaut, inchangée) ou,
                          sur `cles`, la mémoire par clés ; une valeur inconnue garde la première, dite sur stderr
  memory_keys.py        → MEM2 (#1027) : la mémoire par clés et par date, une table SQLite (cycles, imports) ; la
                          même interface, les mêmes cycles et métadonnées ; le rang (choose) : la règle, la VM, la
                          technique, puis la plus récente ; réels seulement, 90 j, une copie repliée, un par VM ;
                          refuse un dossier et un fichier d'un autre magasin ; éteinte par défaut (ENQ5 l'allume)
                          ; MEM2b (#1161) : chaque précédent dit le verdict humain de sa carte (card_verdicts,
                          verdict_said) ou « non jugé », un jugé avant un non jugé à clés égales (preferred) ;
                          refuse un fichier qui n'est pas une base SQLite ; la carte memory_fallback
                          (fallback_card) quand elle ne s'ouvre pas et que la watch retombe sur la distance
  memory_import.py      → MEM2 (Q3) : `python -m glorfindel.memory_import <copie>/cycles [--to]` — les cycles d'une
                          copie de la mémoire par distance versés une fois dans la table (dates et ids gardés) ;
                          refuse le magasin de l'opérateur, une copie liée à lui, un dossier sans chroma.sqlite3
  cycle_line.py         → DOS2 (#1042) : ce que la ligne de debug d'un cycle dit de la décision — le modèle,
                          son échantillonnage, le seuil et les tirages en vigueur, la version, l'empreinte de la
                          règle ; jamais dans le `cycle` de la mémoire (`decision_fields`, appelé par store_cycle)
  decision_call.py      → NTC1 (#2179) : l'appel de la décision, redemandé (deux fois au plus) quand la réponse n'a
                          appelé aucun outil, chaque fois par la garde du budget (`ask`) ; ce qu'il en dit sur la
                          ligne de debug (`decision_asks`) ; `python -m glorfindel.decision_call` : le compte sur 24 h.
                          RFS1 (#2183) : une réponse refusée ou coupée n'est jamais lue ; après un refus, le modèle
                          de repli une fois (`eregion_core/models.py`, `REFUSAL_FALLBACK`), quatre appels au plus
  decision_refusal.py   → RFS1 (#2183) : ce qui se dit d'un refus (la raison de la carte sans décision, son champ
                          `refusal`, la ligne du statut) et le seuil appris jamais plus lâche pour l'autre modèle
  enquiry/              → ENQ2 (#1064) : l'enquête d'`investigate`, sortie d'agent.py. catalog.py : le catalogue
                          fermé des six lectures (phrase pour le modèle, requête, paramètres remplis par le code,
                          fenêtre, latence, auteur, ce que chacune sait dire sous Linux et Windows) et les sept
                          états d'une lecture ; fixed.py : l'aiguillage d'avant sur les colonnes de la ligne, son
                          exécution (run_query) ; le message au modèle inchangé à l'octet
                          ENQ3 (#1077) : knowledge.py, la base — la fiche, ses hypothèses, leurs états et leur
                          effet, le validateur (sur le catalogue ; une graine illisible est une erreur, jamais une
                          base vide), les poids et l'asymétrie en fonctions pures ; fiches/T1486.yaml, la graine
                          relue en PR ; evolutions.py, le magasin des évolutions (SQLite, vide). Aucun lecteur en
                          production : ni la watch, ni le graphe, ni investigate ne les importent
                          ENQ4 (#1085) : loop.py, la boucle — le modèle choisit ses lectures (lire(id)) puis
                          conclut ; le budget N et le délai T (un vrai délai) tenus par le code, les obligatoires
                          d'abord, la liste permise, la VM du registre, la vérification des citations ;
                          message.py, ce que voit son modèle (ENQUIRY_PROMPT, l'outil `enquete`, le message d'un
                          tour) ; reference.py, la mémoire par objet (la dernière enquête sur la même VM et la
                          même règle, datée ; « comme d'habitude » sur un verdict humain seul, jamais grave). Au
                          harnais seulement (scripts/harness_enquete.py) : rien de la production ne les importe
                          ENQ5a (#1162) : catalog.py sert aussi perf_minute_series (KQL, bin(1m), l'horizon de la
                          table), vault_jobs et vault_activity (ARM, le code des lectures du coffre de DOS4,
                          providers/azure/dossier_reads.py, enquiry_reads) ; Reading.servie (non servie) et
                          Reading.ingere (ce que la source a ingéré) ; lecteur.py, le lecteur de la boucle (la
                          fenêtre ancrée sur l'heure du signal par le code, jamais ago()) ; PIC1 (#2191) :
                          catalog.par_pic range la série par pic, catalog.coupe est la seule coupe des lignes
                          montrées et gardées ; ORD1 (#2193) : catalog.par_proximite range les événements, le plus
                          proche du signal d'abord, et Lu.coupee dit une requête arrêtée à sa limite ;
                          production.etat_de, l'état que decide lit, au harnais aussi ; predicats.py, les
                          prédicats de T1486-H1 et H2. Au harnais et à la capture seulement
                          (scripts/capture_enquete.py, make enquete-capture : en lecture seule, hors du dépôt)
  incidents.py          → IncidentRegistry (TTL, persist ; threads et processus : flock, réécrit entier — SEC13)
  cli.py                → watch (la commande ; sa boucle est glorfindel/watch/, WCH1), respond, restore (--wait), release,
                          unblock, reset (revert=alias), list, pending, ack, activate,
                          audit (--all), approve-rule, reject-rule, propose-rules, rules, migrate-rules, check-ttl, jobs,
                          bot, dashboard
                          (war-room : alias caché d'`eregion console`)
  watch/                → WCH1 (#1019) : la boucle de `glorfindel watch`, sortie de cli.py, son état dans des objets,
                          chaque partie atteinte seule par un test (tests/unit/test_watch_loop.py) :
                          loop.py (Watch : le démarrage dans son ordre, un tour, la boucle), startup.py (ce qu'elle dit
                          et vérifie avant sa boucle), runs_channel.py (runs/ lu, ses bornes SEC8), dispatch.py (la file
                          d'une VM et son fil), housekeeping.py (les tâches de chaque minute), passes.py (les passes, une
                          à la fois), beat.py (les battements), rules.py (les règles, la découverte, l'audit) ; aucun
                          module au-delà de 300 lignes, aucune fonction au-delà de 50 (tests/unit/test_file_sizes.py).
                          WCH2 (#1150) : deux préoccupations de housekeeping.py dans leurs modules, mêlées à
                          `Housekeeping` (mêmes méthodes, mêmes fils) : dossier_tasks.py (les dossiers : la rétention
                          DOS3, les lectures d'Azure et les budgets DOS4), local_reads.py (les lectures locales : les
                          fenêtres, les verdicts proposés, le drill, la vue « Relaxed » de CFG3) ; LOGF1 (#1183) :
                          log_tasks.py (la fraîcheur des journaux, son fil, toutes les 15 min par table) ; SUBN1
                          (#1190) : name_tasks.py (les noms des abonnements, leur fil, au démarrage et toutes les 6 h)
  log_freshness.py      → LOGF1 (#1183) : les tables que lisent les règles actives et liées à Log Analytics
                          (wanted, first_table : la première table de la requête, jamais un nom de `let`),
                          la requête fixée par le code (l'arrivée du dernier journal, max(ingestion_time())),
                          le budget Log Analytics (la moitié de sa minute au plus), la carte logs_silent (une
                          par épisode et par table, fermée au retour des journaux) ; console_field, le champ
                          log_freshness de /api/watch/status ; LOGF1b (#1191) : planes, le plan de chaque table
                          (la table quand elle le nomme, sinon la source de la règle), deferred pour une table
                          remise par le budget ; LOGF2 (#1233) : AuditLogs et SigninLogs jugées par
                          entra_freshness.py
  entra_freshness.py    → LOGF2 (#1233) : le silence d'AuditLogs et de SigninLogs jugé par Entra (judged_tables ;
                          verdict : le dernier événement d'Entra d'avant la coupure, maintenant − 15 min, plus récent
                          que le dernier journal reçu ; sinon le repli à 7 jours, dit ; les autres tables d'Entra
                          gardent les 24 h de LOGF1), EntraReads (les lectures de Graph, sur read_budget.GRAPH,
                          toutes les 15 min, remises 30 min au plus) ; la lecture elle-même :
                          providers/azure/entra_last.py ($top=1, $filter … le <coupure>, le plus récent d'abord)
  subscription_names.py → SUBN1 (#1190) : les abonnements vus (le sien, ceux des VM découvertes, un GUID seulement),
                          leur nom lu par providers/azure/subscriptions.py (au démarrage, toutes les 6 h, un nouveau
                          à la passe suivante, 10 au plus par passe), nettoyé (contrôle et format retirés, un GUID
                          masqué, 64 caractères) ; console_field, le champ subscriptions de /api/watch/status, sous
                          une clé masquée (8 premiers et 4 derniers caractères, en minuscules)
  escalations.py        → ~/.glorfindel/escalations.jsonl + labels (proposed_rule, improve_detection ajoutés) ;
                          SEC3 : chaque écriture sous le verrou du magasin, le magasin réécrit entier ; JUG1 : la
                          carte « exécutée » (`autonomous_action`) d'une action prise seule, une par clé
                          (`executed_key`, `action_keys`) ; `notify_action` l'annonce par `vm_notices.say` ;
                          VP1 : le verdict proposé, son champ à part (`proposed_verdict`, `proposed_why`,
                          `proposed_refused`), `note_proposals`, `confirm_proposed`, `refuse_proposed`
  calibration.py        → B4a (#991) : le rapport d'observation par tranche de confiance, par règle × tranche,
                          au-dessus du seuil de la porte, par provenance (le périmètre du banc lu sur la carte) ;
                          lu sur les cartes seules (docs/observation.md, « Par confiance et par provenance »)
  proposed_verdict.py   → VP1 (#615) : la passe de la watch, chaque minute — la carte d'exercice qui est la
                          détection attendue par le drill de la semaine (sa copie et ses attentes dans l'image,
                          le statut de la demande, le rapport du run, la fenêtre) reçoit un verdict proposé ;
                          les autres, la raison (docs/design/drill-banc.md §8.2)
  drill_watch.py        → DRL1b (#613) : le drill jugé sur Imladris, chaque minute par la watch, au rythme armé lu dans le permis (DRL2c) —
                          le verdict de la dernière occurrence (proof, missed, unknown, refused, skipped,
                          stopped, not_run, rearm_expected, self_disarmed, channel_unread ; sa mention du §4.2),
                          l'alarme d'absence sur ses quatre conditions ; ~/.glorfindel/drill_verdicts.json (le
                          verdict courant, l'état des occurrences des 90 derniers jours), lu par le bot (son fil
                          « drill · <nom> », ~/.glorfindel/bot_drill_posted.json) et la console (« Drill »).
                          Ce qu'Imladris garde du drill, tiré par la watch : runs/glorfindel/orodruin/drill-seen.json
                          (la dernière liste du canal : listée ou non, depuis quand illisible, le permis tel que
                          la liste le dit et quand il y était pour la dernière fois, le dernier pouls lu), un
                          seul fichier écrit d'un coup — aucune copie du permis d'un tirage à l'autre
                          (docs/design/drill-banc.md §13)
  signal_origin.py      → SEC3 (#274) : ce que la watch prend de runs/*_signals.jsonl — les événements qu'un
                          injecteur émet (attack_started → la règle de la watch, detection_missed → une proposition),
                          et d'eux les seuls champs qu'il écrit ; le reste refusé (journal, compteur), jamais décidé. Le recovery_complete : seul celui de la watch, son verdict noté
                          par la règle de la levée (LEV3), lève une isolation seul
                          SEC4a : l'attack_time d'un attack_started borné (2 h en arrière, 5 min en avant), sinon refusé
  bot.py                → Discord bot — un fil par ressource (VM, NSG, groupe ; un seul pour les identités, AL1c),
                          boutons Acquitter + Commande, /pending slash command ;
                          ButtonPolicy (M-3) : DISCORD_ALLOWED_USERS / _ROLES, fermé par défaut
  tui.py                → Rich TUI full-screen (glorfindel dashboard) : resources + feed + escalations, raccourcis a/r/x/u/v
  rules/azure/
    detection_rules.yaml → la BASE LIVRÉE (P1) : rien ne l'écrit plus, une mise à jour la remplace ;
                           les règles du déploiement vont dans ~/.glorfindel/client_rules.yaml
                           rules UNIQUEMENT — queries KQL, TTPs, noms de backends
                           PAS de workspace_id, resource_id, ni section assets
                           assets: [auto] → s'applique aux VMs découvertes par le backend
                           monitoring_backends: [law-celebrimbor-amonsul] par rule → nom du backend
                           (OPTIONNEL : omis si un seul backend du type, cas mono-LAW → résolution fallback)

eregion_console/                → la console d'Eregion (`eregion console`, docs/design/console.md, #205) ; jusqu'au
                                  26/10, glorfindel/api.py et glorfindel/static/ (la War Room et l'atelier)
  api.py                → FastAPI — pages / (Overview), /glorfindel, /dagorlad (Board, ou Runs avec ?view=runs ;
                          /annatar et /gothmog y mènent, filtrés), /config ; jeton
                          (EREGION_CONSOLE_TOKEN s'il n'est pas vide, sinon GLORFINDEL_WARROOM_TOKEN) ;
                          /api/state (autonomy_modes, autonomy_default, read_only, capability), /api/feed (WS),
                          /api/config, /api/audit[/<vm>], /api/pending/rules,
                          /api/action/{release,revert,restore,ack,approve-rule,snapshot/<vm>}
                          /api/action/approve/{esc_id} — exécute l'action retenue d'un mode_hold (action_params)
                          /api/autonomy/{vm} (set_asset_mode) + /api/config/autonomy/default (set_default_mode)
                          /api/discovered — assets découverts (lecture fraîche JSON à chaque appel)
                          /api/jobs/<vm> — état du job snapshot/restore en cours (lit active_jobs/<vm>.json)
                          /api/exercises[?injector=], /api/campaigns[/<id>], /api/catalog[?kind=], /api/channel,
                          /api/channel/detections/<run_id> (chaque détection signed ou refused, CON-S) —
                          Annatar et Gothmog, GET seulement ;
                          /api/sections ; /runs/<id> → la section de l'injecteur ; /atelier → / et
                          /api/atelier/* → /api/* (308, jusqu'à la 1.0)
  watch_fields.py       → SUBN1 (#1190) : les champs que la watch écrit pour /api/watch/status, sortis d'api.py
                          (son plafond, WCH1) — log_freshness (LOGF1) et subscriptions (SUBN1), chacun absent
                          quand son module lève ou que son fichier ne se lit pas
  catalog_view.py       → CTR4b (#1760) : le catalogue tel que la console le liste (/api/catalog, couverture,
                          exercices, plans), sorti d'api.py (son plafond, WCH1) ; un catalogue illisible ou d'un
                          autre majeur (catalog_refusal, CTR4) se lit vide, son `error` dit pourquoi
  sections.py           → sections actives : Glorfindel toujours, Annatar et Gothmog dès que l'hôte a leurs runs
                          (fenêtre, rapport, campagne), ou ce que --sections / EREGION_CONSOLE_SECTIONS choisit
  cli.py                → `eregion console [--host] [--port] [--sections]`, `eregion coverage [--json] [--check]`
  indicators.py         → les cinq indicateurs de la finalité (UI-2) : sur 30 jours, rapports de run, cycles de la
                          watch, cartes, catalogue ; contenir et contenu seul sur le trafic réel (`real`, OV1 : les
                          cycles hors exercice, la fin de BL1), ceux des exercices (`compute`) pour Dagorlad, le
                          T0 de chaque run confronté comme le rapport de campagne (`t0_confronted`, SEC15) ;
                          `GET /api/indicators`, `GET /api/dagorlad/indicators`
  coverage.py           → C1 : la matrice de couverture — par technique du catalogue et par panne, dernier run,
                          dernière preuve, état (fresh, aging, stale, regressed, unproven, never), évolution sur
                          douze semaines ; toute l'histoire des rapports et des cycles ; nourrit la couverture et
                          l'âge de la dernière preuve ; `GET /api/coverage`, `eregion coverage [--json] [--check]`
  follow.py             → DG-c : le suivi en direct d'une demande de Dagorlad — sa phase (écrite, en cours, finie)
                          et la chronologie de chaque fil, lue du statut d'Orodruin, des fenêtres, des cycles de la
                          watch, des cartes et du rapport du run ; un run mesuré comme sur l'accueil
                          (indicators.decision_of, run_report.timeline, indicators.incident_of) ; le T0 d'un run
                          confronté comme sur l'accueil (indicators.t0_confronted, SEC15) ;
                          `GET /api/dagorlad/requests/<id>`, rien n'est écrit
  runs_reader.py        → SEC15 : la seule aide par laquelle la console lit runs/, comme la watch le lit
                          (eregion_core/channel_reader.py) — un fichier ordinaire, jamais à travers un lien,
                          jamais bloquante, bornée, un refus dit une fois ; tout ce qui est refusé se lit absent
  static/console.js     → en-tête commun : onglets (actifs ou grisés), battement de la watch, canal retour,
                          cartes à juger, horloge UTC ; console.css, la palette
  static/overview.html  → l'accueil : une ligne par section, les canaux ; les cinq indicateurs avec UI-2 (#206)
  static/injector.html  → pages d'Annatar et de Gothmog (même page, filtrée par le chemin) : fenêtres
                          d'exercice et ce que Glorfindel a fait dans chacune, campagnes (faits + report.md),
                          techniques ou pannes du catalogue ; grisée, ce que l'injecteur ajouterait
  static/exercises.js   → ce que Glorfindel a fait dans une fenêtre (partagé par l'accueil et les injecteurs)
  board.py              → Dagorlad (docs/design/console.md, §7, phase a) : cartes rouges (le catalogue), bleues
                          (Glorfindel, les cibles inscrites lues par l'identité de la console), le plan des fils
                          et ce qu'on doit en attendre (enveloppe du mode, jamais le modèle) ;
                          `GET /api/dagorlad/board`, `GET /api/dagorlad/plan?wire=<expérience>@<cible>` — lecture seule
  static/dagorlad.html  → /dagorlad : on tire des fils des cartes rouges vers les cibles (clic, ou glisser la
                          poignée), le serveur juge chaque fil ; les fils tracés restent dans le navigateur
  static/*.js           → le script de chaque page, un fichier (overview.js, glorfindel.js, injector.js, dagorlad.js) : la
                          CSP n'admet que les scripts servis par la console (#257) ; dans glorfindel.js,
                          _on et le répartiteur des événements (ACTIONS, data-on-*)
  static/glorfindel.html → page Glorfindel (/glorfindel, /config) — TO JUDGE (seul endroit où l'on juge
                          une carte, 26/10), cards VM expandables (compact + étendu), feed live
                          bandeau INFRASTRUCTURE (posture) : 2 axes orthogonaux — régime credentials
                          (👁 OBSERVE-ONLY ↔ ⚡ ACTIVE) + autonomy (⚡ non-disruptive / 👁 human-only).
                          Langage couleur : orange = peut agir, bleu = observe. Tue « absence de badge = actif ».
                          Mode autonomie : dropdown de Config (défaut global) + badge par carte cliquable
                          → popover capacité (ce que Glorfindel fait seul par mode, lit /api/state.capability)
                          boutons ↩️ Release (isolated) | ↩️ Unblock (cette IP seule) | ⟳ Reset (les deux) | 🔄 Restore
                          grisage read-only préventif (_applyReadOnlyGuards) : write désactivés en observe-only,
                          Ack/Cmd restent actifs. Badge VM OFFLINE (heartbeat >15min, reste grisée, rétention 8h).
                          Approve & execute paramétré : block_suspicious_ip en 1-clic (action_params.ip ou invite)
                          section BACKUP par carte : nb de RPs, âge dernier backup, bouton 📸 Snapshot (fire-and-forget RSV)
                          groupes de préparation par carte (ACTION_GROUPS) : NSG, Backup, Compute et Detection (P4 : compteur,
                          cadence, Syslog, règles qui couvrent la VM — une VM aveugle ne paraît plus normale)
                          nœud DETECT : backends + assets découverts + règles cliquables (modal query)
                          /config : Azure credentials + LLM + mode autonomie global + sections

eregion_core/
  inscription.py      → O0 : LE garde-fou de cible de tout injecteur (Annatar, puis Gothmog). `Scope.check` (périmètre :
                        abonnement s'il est nommé, groupes du banc `rg-celebrimbor*` ou liste, IDs) — à la synthèse ET à
                        l'exécution ; `enrollment` (tags `eregion-target=<banc>` sur le groupe ET la VM, noms sans casse,
                        valeurs exactes ; `eregion-zone` de la VM, celle du groupe doit concorder ; `annatar-test=true` =
                        zone `bench`, migration) ; `check_zone` (production : technique non destructive seulement,
                        `destructive=None` refusé, panne jamais) ; `check_target` = les trois. Banc : `EREGION_BENCH`
                        (défaut `celebrimbor`, instance nommée `celebrimbor-<nom>`). Tout inconnu est refusé.
  signals.py          → D1 : le contrat des signaux (Signal + severity_for_ttp), écrit par les injecteurs, lu par
                        la watch — dans le cœur, pour que Glorfindel tourne sans Annatar (ex-annatar/signals/schema.py).
  run_report.py       → C1 : le run au format commun d'Annatar et de Gothmog — `RunReport` (`runs/<run_id>.json`,
                        les sept clés), `identity` (`metrics.run_format`, `kind`, `injector`, `experiment_id`),
                        `read_run` / `read_reports` (la vue unifiée, rapports d'avant C1 compris), `timeline`
                        (attaque, détection, décision, action vérifiée d'un incident).
  next_link.py        → PGN1 (#1501) : la fin d'une liste paginée d'ARM (`nextLink`) ou de Graph
                        (`@odata.nextLink`) — absent, null ou "" ; un texte est la page suivante ; toute autre
                        valeur lève `NotALink` : la liste non lue en entier, jamais « la fin » (docs/azure.md).
  log_query.py        → DRL1h (#1897) : le seul lecteur, hors de Glorfindel, de la réponse d'une requête Log
                        Analytics (`rows`) — la première table seule, ses colonnes par nom, dans la forme de l'API
                        directe (`tables`, `name`, `rows`) et dans celle d'ARM (`Tables`, `ColumnName`, `Rows`) ;
                        lu par les sondes de Gothmog et par le Heartbeat du drill (docs/design/drill-banc.md §6.2).
  identity.py         → #205, BL1c : `drop_empty_service_principal_env` retire les `AZURE_CLIENT_*` vides que
                        compose passe sur un hôte sans principal (sinon `DefaultAzureCredential` n'atteint pas
                        l'identité managée) ; appelée par `glorfindel`, `eregion console` et `check_enrollment`
                        (analysis/campaign_report.py : le rapport, la mesure, le triage, l'index lancés seuls)
                        — dans le cœur pour qu'aucun n'importe l'autre (D1).
  version.py          → DOS2 (#1042) : `version()`, ce que tourne ce processus (la référence d'Imladris, sinon le
                        commit du dépôt, et la version du paquet) — la console l'affiche, la watch l'écrit sur la
                        ligne de chaque cycle ; venu d'eregion_console/sections.py, pour qu'aucun n'importe l'autre (D1).

scripts/console_escaping.py → #254, #257 : rien du dehors n'est écrit brut dans la console — suit ce que peut
                        contenir chaque ${…} d'un gabarit HTML, chaque valeur donnée à innerHTML et chaque
                        concaténation, selon sa place (texte, début d'URL) ; refuse les gestionnaires et
                        scripts en ligne, javascript:, srcdoc et les API qu'il ne suit pas ; tests :
                        tests/unit/test_console_escaping.py.

scripts/component_check.py → D1 : chaque composant tourne seul — Glorfindel, Annatar, Gothmog et le cœur, leurs
                        modules importés et leurs tests joués avec les autres composants ABSENTS (un chercheur en
                        tête de sys.meta_path), et les dépendances de Glorfindel absentes pour un injecteur ; les
                        passerelles permises (BRIDGES, CROSSINGS) avec leur raison. CI : components.yml (un job par
                        composant sur main, un seul job à la suite sur une PR, CI10b) ; tests :
                        tests/unit/test_components.py. Les profils d'usage : docs/profils/, tests/unit/test_profiles.py.

scripts/identity_map.py → IDM1 : la carte des identités (docs/design/identites.md) tenue à ce que le dépôt déclare —
                        les rôles de infra/identities/, chaque identité ou droit Terraform, chaque variable d'identité
                        du compose et des environnements d'exemple, chaque secret et permission d'écriture des
                        workflows ont leur ligne au registre (§4), une attribution par son rôle et sa portée ; chaque
                        action des rôles nommée dans la matrice (§3) ; `check` dit ce qui manque, `list` ce que le dépôt
                        déclare ; ne lit ni un état, ni un tfvars, ni un host.env, ni un .envrc ; tests :
                        tests/unit/test_identity_map.py.

scripts/image_check.py → CI1 : les images de Glorfindel et des injecteurs éprouvées après leur construction — --version,
                        imports (ceux du préflight du CD), config d'exemple sous A3, pas root, rien de Glorfindel chez
                        les injecteurs ; chaque vérification en docker run --network none. CI : images.yml ; local :
                        make images-check ; tests : tests/unit/test_image_check.py.

scripts/mutant_anchors.py → avant un push (docs/sessions.md), et dans ci.yml sur chaque PR et chaque push (CI10b) : chaque mutant du harnais et du jeu de contrôle a un
                        id unique, et le harnais pourra l'appliquer comme son measure() — le fichier à renommer
                        existe, old et new s'apparient, chaque texte est trouvé une seule fois, dans un fichier
                        suivi par git (sinon STALE). Accepte le chemin d'un autre worktree ; sort en 1 sur une faute.

scripts/release_contracts.py → CTR6 : la porte des contrats publics de make release et make release-draft, en fonctions
                        pures (aucun appel) — le tag précédent, la comparaison des tables d'empreintes, la ligne
                        « Contract `<nom>` X.Y » de la section ; dit avant le gel, refuse à partir de 1.0.0 (frozen) ;
                        la table des numéros en fin de corps et de notes. scripts/release.py lit Git pour elle
                        (contract_tables, contracts_since). Tests : tests/unit/test_release_contracts.py.

annatar/
  runner/engine.py    → inscription (`eregion_core.inscription.check_target` : périmètre du banc + tags `eregion-target`/`eregion-zone`
                        sur le groupe ET la VM + zone ; `scenario_destructive()` = le catalogue décide — la technique et sa source épinglée, inconnu = destructif, un scénario qui se dit non destructif contre lui refusé (SEC5) ; `annatar clean` gardé aussi, destructif, et derrière le garde V1) → setup → integrity check → attack
                        → emit attack_started (sans query — Glorfindel résout via detection_rules.yaml)
                        → thread daemon feedback: si detection_timeout → emit detection_missed
                        → runs/<run_id>.json réécrit après l'attente : detection + detection_latency_s (#157), detection_refused (SEC21 : les détections du canal refusées), detection_missing (SEC21b : couvertes par le battement, absentes)
  runner/detection.py → règle pure : quelle détection compte pour un run (TTP, resource_id sans la casse, vue ≥ attack_time)
                        et sa latence depuis attack_time — les deux chemins de l'attente, et le canal retour (#159)
  runner/parser.py    → Scenario dataclass simplifié (detection: timeout/prerequisites/hints)
  signals/emitter.py  → signal normalisé JSONL ; le contrat (Signal + severity_for_ttp) est dans eregion_core/signals.py,
                        lu aussi par Glorfindel (D1 : sorti d'Annatar, pour que Glorfindel tourne sans lui)

annatar/scenarios/azure/
  Structure: name, mitre, target, setup, steps, detection{timeout, prerequisites, hints}
  ransomware-vm.yaml          → T1486
  data-exfiltration.yaml      → T1041
  lateral-movement.yaml       → T1110.001
  privilege-escalation.yaml   → T1548.003
  account-creation.yaml       → T1136.001 (purple loop test — pas de règle initiale, règle proposée + approuvée)
  (cleanup/recovery/source/query/workspace_id supprimés — appartiennent à Glorfindel)

schemas/scenario.schema.json      → un renvoi vers experiment.schema.json (CTR4), gardé pour l'éditeur qui le cite
schemas/experiment.schema.json    → E1 : schéma d'EXPÉRIENCE versionné (v1) — technique OU panne, une
                                    même forme. `kind` absent = technique, `engine` absent = local-script →
                                    les scénarios actuels valident sans changement. Champs : id, kind, engine,
                                    engine_ref, targets (sélecteur sur l'inscription), steady_state, abort_conditions,
                                    revert, detection.hints, destructive, status. CTR4 : `schema_version: "1"`
                                    requis, appliqué AU RUN (parseur d'Annatar, load_fault de Gothmog ; refus dit,
                                    fermé si le schéma manque), jamais au plan (M120) ; copié dans l'image.
schemas/technique_catalog.schema.json → E1 : schéma du catalogue. Pannes dans une liste `faults:` à part (id propre, pas
                                    de TTP ATT&CK), invisible des chargeurs de techniques d'Annatar et de Glorfindel ;
                                    une technique sur un autre moteur que local-script : `engine_ref`, pas de script ni d'étapes
docs/contrats/                    → CTR6 : les contrats publics sur le site (en anglais, statique) — index.html (la
                                    règle), une page par contrat (signaux, experience, catalogue, fournisseur :
                                    numéro, ce qui est figé, ses versions), contrats.css, et la copie octet pour
                                    octet de chaque schéma de schemas/ en <nom>.schema.v1.json, dont l'`$id` est
                                    l'adresse (tests/unit/test_release_contracts.py tient copies, pages, liens)
eregion_core/experiment.py        → validate_experiment() / validate_catalog() (jsonschema, import paresseux) ;
                                    run_refusals() : le schéma au run (CTR4, fermé s'il manque) ; catalog_refusal() :
                                    le majeur du catalogue (`version: "1"`), lu par chacun de ses lecteurs
eregion_core/exercise_plan.py     → Dagorlad (§7 de docs/design/console.md) : un fil peut-il tourner, et sinon
                                    pourquoi — les règles d'Orodruin (périmètre, inscription, zone, règle de
                                    production) plus le catalogue, la watch vivante, le moteur d'une panne, les
                                    plafonds ; codes stables (REFUSALS) ; pur, la console conseille, Orodruin décide
eregion_core/exercise_request.py  → DG-b : la demande pour Orodruin (id, heure ; par fil l'expérience, la cible, le
                                    rang — rien d'autre), son seul lecteur (read : un champ de plus refusé), les noms
                                    tapés à part (read_typed), le statut publié par Orodruin (read_status) ; écrite par
                                    la console dans ~/.eregion/console/requests/ (EREGION_REQUESTS_DIR) ; `confirm`, sur
                                    le poste (make orodruin-exercise) : affichée, les noms tapés
eregion_core/drill.py             → DG-d : le drill de Dagorlad — son format et son seul lecteur (read : exact, un
                                    drill livré vise par zone, celui de l'instance par nom, jamais un identifiant),
                                    les couches (drills/ livrés ; ~/.eregion/console/drills/, EREGION_DRILLS_DIR), son
                                    enregistrement (jamais par-dessus un autre sans replace), son placement (place : une
                                    VM nommée, ou les VM qu'on donne à un sélecteur — aucune choisie à sa place) ; sur
                                    le poste, la demande d'un drill (make orodruin-exercise DRILL= [TARGETS=])
drills/                           → DG-d : les drills livrés avec Eregion, relus en PR (bl1-reponse, sentinelle) —
                                    cibles par zone ; copiés dans l'image de la console
eregion_core/exercise_runner.py   → DG-b, sur Orodruin : la demande jugée (contrat, codes de la console, nom tapé
                                    comparé au nom lu) puis ses fils l'un après l'autre (annatar wire, gothmog run
                                    --request), le plafond sur la demande entière ; statut dans runs/orodruin/requests/
                                    et le canal (orodruin/…)
infra/terraform/              → module Celebrimbor : infra de test Azure modulaire, namespacée, jetable.
                                Celebrimbor = le bâtisseur (annatar=rouge, glorfindel=bleu, celebrimbor=infra).
                                Pilotée par config.yaml (yamldecode + for_each). instance = WORKSPACE Terraform :
                                "default" → noms canoniques (vm-celebrimbor-gondolin, law-celebrimbor-amonsul,
                                rsv-celebrimbor-erebor, rg-celebrimbor) ; instance nommée → tout suffixé "-<instance>"
                                + state isolé → stacks parallèles (pipelines short/long run).
                                Topologies de validation dans config.yaml (topologies.<n>.enabled, toutes false
                                par défaut), gated par for_each, 1 RG par topo. topo_multinic.tf = topo #1 (2 NIC).
                                Cibles : make celebrimbor-{plan,up,down,output,stop,start} [INSTANCE=] [TOPO=].
                                topo_ephemeral.tf (EPH1) : deux VM jetables d'un banc daté dans rg-celebrimbor,
                                l'exception à « 1 RG par topo » : posées et retirées par un apply ciblé
                                (TOPO=ephemeral, TOPO_TARGETS_ephemeral du Makefile), enabled: false dans
                                config.yaml ; la DCR, le coffre et sa politique lus par leur nom (data sources),
                                pour qu'un -target ne tire rien du banc ; make celebrimbor-ephemeral-backup.
                                Côté Imladris : ephemeral_vms (ephemeral.auto.tfvars, ignoré par git) les ajoute
                                aux listes de coupure et de neutralisation (docs/operations.md, « Les VM jetables
                                du banc (EPH1) »).
                                storage.tf : trois comptes séparés — exfil (les exercices, écrit par les VM
                                inscrites), restore_staging (le transit du restore), flows (INF-FL : les VNet flow
                                logs, la preuve d'une connexion ; aucune identité de VM, pas de clé partagée).
                                Schéma de noms type-celebrimbor-nom (CAF) : VM=cités, LAW=tours de guet, RSV=coffres.

~/.glorfindel/                → SEC3 : en 0600 (dossiers 0700), écrits entiers (fichier temporaire + `os.replace`) :
                                isolation/, blocks/, escalations.jsonl, channel_refusals.json, recovery_signals/ (et
                                orphan_alerts.json, dormant_alerts.json, quarantine_alerts.json, active_jobs/, recovery/, écrits par le même
                                chemin) ; proposed_rules.jsonl (SEC4b) ; incidents.jsonl, posture_state.json,
                                discovered_assets.json, readiness.json et les magasins du bot (bot_*.json) depuis
                                SEC13 (V-27) ; isolation/ et
                                blocks/ d'une version antérieure resserrés au démarrage du watch (les autres le sont
                                à leur prochaine écriture). escalations.jsonl, proposed_rules.jsonl et
                                incidents.jsonl ont plusieurs processus pour écrivains : chaque relecture-écriture
                                sous `flock` (`<fichier>.lock`), rien de perdu entre deux. Qui écrit : la watch, l'exécuteur de
                                restore et la CLI (le même utilisateur) ; la console et le bot le montent en
                                lecture seule depuis FS1i (#1770) : leurs gestes sur l'état passent par la file
                                signée, leurs propres fichiers vivent dans runs/console/state et runs/bot/state. Les injecteurs (Annatar, Gothmog) n'en voient que
                                `injectors/`, en lecture seule (compose, Makefile) ; de runs/, que leur propre
                                répertoire et runs/orodruin/ (SEC18)
  injectors/watch_heartbeat   → SEC3 (N-05) : copie du battement de la watch, le seul fichier de Glorfindel que lisent
                                les injecteurs (garde V1 ; le guetteur des blocages d'Annatar, qui lisait blocks/ et
                                émettait attack_adapted, est retiré) — leur conteneur monte ce dossier comme son
                                ~/.glorfindel. La watch le crée au démarrage. 0644 (dossier 0755) : à lire par eux, rien
                                de secret. Retiré à l'arrêt. SEC19 (N-03) : signé par la clé de la watch (seq, key,
                                sig), vérifié par l'injecteur avec EREGION_WATCH_KEY (docs/design/watch-key.md)
  watch_heartbeat             → le battement de la watch (V1 sur cet hôte, la console, le CD d'Imladris) ; écrit d'un coup
                                (un fichier à côté, renommé par-dessus), 0644 : jamais vide ni coupé (SEC17)
  harness-probe/<date>.json   → HRN2 (#1079), sur Imladris : le rapport de la sonde du modèle, un par semaine (un
                                second le même jour : <date>-2.json, jamais un écrasé), les 26 derniers gardés. Écrit
                                par ~/.eregion-cd/harness_probe.py seul, jamais par la watch ; des tirages (juste ou
                                non, l'action, la confiance), des chiffres, aucun secret ni raisonnement
                                (infra/glorfindel-host/README.md, « La sonde du modèle »)
  exercise_seen.json          → SEC14 (V-20) : quand la watch a vu pour la première fois chaque fenêtre d'exercice écrite
                                sur cet hôte (sans canal), et sa fermeture : une fenêtre antidatée ou réécrite n'est pas
                                crue (eregion_core/exercise.py, ``observe``). Le tirage du canal y note chaque fenêtre
                                qu'il écrit (`note_pulled`) : seule preuve qu'elle vient du canal. Sous un flock
                                (`exercise_seen.json.lock`). Hors de runs/, que l'injecteur écrit. SEC-A1b (#642) :
                                une entrée ne garde que des dates et des empreintes (celle de la fenêtre, une par
                                cible), jamais ce que la fenêtre a écrit ; seule une fenêtre crue y entre ; au plus
                                RECORD_PER_WRITER (4 096) entrées par écrivain et RECORD_BYTES (12 Mio : la part pleine de chaque écrivain) en tout,
                                lu par le lecteur borné — au-delà, la fenêtre n'est pas crue (ses cycles « real »).
                                Un registre au-delà de sa borne (écrit par un autre que la watch) ne se lit plus :
                                toutes les fenêtres locales sont refusées. Reprise : arrêter la watch, supprimer
                                `exercise_seen.json`, la relancer. Ce que cela fait : la watch oublie quand elle a vu
                                chaque fenêtre ; à sa lecture suivante, une fenêtre locale est vue « maintenant », et
                                refusée si elle commence plus de 5 min avant (ses cycles « real ») ; une fenêtre tirée
                                perd sa preuve de tirage et est tirée une fois encore, puis notée ; la chaîne ne compte
                                plus les fenêtres dont le fichier a disparu (jusqu'à 8 h de plus sur une VM, sur 24 h)
  escalations.jsonl           → escalades persistées. SEC3 (V-10) : chaque lecture-modification-écriture sous un
                                verrou (`flock` sur `escalations.jsonl.lock`, `response/locks.py::_file_lock`), le
                                magasin réécrit entier : aucune carte perdue entre écrivains, aucune lecture tronquée
                                (`tests/unit/test_locks.py`, vrais processus)
  threshold_raises/<action>.json → CAL1b (#1382) : la dernière remontée du seuil appris d'une action (valeur,
                                action, base, heure), écrite d'un coup (0600) par la porte de `decide` et la passe de
                                la watch, jamais en dry-run ; effacée quand la table ne remonte plus, seulement sous
                                sa base et jamais quand `escalations.jsonl` est absent ; le magasin des cartes
                                illisible ou absent, le seuil la tient (`glorfindel/threshold_hold.py`)
  recovery_signals/           → SEC3 (V-05) : le `recovery_complete` que `glorfindel restore --wait` écrivait pour un
                                `glorfindel respond` plus tard (`glorfindel/signal_origin.py`) ; plus `runs/recovery/`.
                                Depuis LEV3, aucun ne lève seul : seul un verdict noté par la watch le fait
  recoveries.json             → REC1 (#668) : ce que la watch a fait de chaque job de restauration lu sur Azure
                                (émis, ou la carte écrite et son motif), par VM et par job : une fois par job ;
                                LEV3 : le verdict de la règle de la levée (`verdict` : exercice, probation ou
                                retenue, son cas, sa raison, les disques d'origine, l'incident) et l'id du signal émis
                                (`signal_id`), que la précondition relit ; `door_closed_at` (la porte relue fermée)
                                (`glorfindel/recovery_watch.py`) ; les notes d'une VM qui n'est plus isolée tombent à l'écriture
  restore_vaults.json         → LEV3 (relecture 1) : le coffre de chaque restore lancé d'ici (`glorfindel restore`,
                                `--vault` compris), relu par une levée humaine : jamais « aucun restore » sur le
                                seul coffre de la configuration (`glorfindel/human_lift.py`)
  lift_holds.json             → LEV3 (#690) : les retenues de la levée après restore, par VM (qui, quand, pourquoi) ;
                                posées par la console (hold_lift), `glorfindel lift-hold set` ou `restore
                                --keep-isolated` ; retirées par un humain seul ; illisible : toute VM retenue
                                (`glorfindel/lift_holds.py`)
  lift_signals.json           → LEV3 : les détections que la watch a vues sur chaque VM isolée, leur règle et le moment
                                de leur ligne (50 par VM) — une détection datée après la fin du restore retient la
                                levée (cas 2) ; illisible : une détection (`glorfindel/lift_signals.py`)
  internet_seen.json          → BLK1 : la dernière détection de chaque adresse que nomme une détection traitée par la
                                watch (`{"since": plancher, "seen": {adresse: moment}}`, les 20 000 plus récentes,
                                oubliée passé 7 jours) — elle renouvelle le blocage d'Internet de l'adresse ; une adresse
                                absente : pas vue depuis le plancher (écrit à la naissance du fichier, remonté par une
                                éviction ; un moment plus ancien que lui se lit comme lui) ; illisible, plancher compris
                                (un octet qui n'est pas de l'UTF-8 aussi) : jamais réécrit, aucune levée par expiration.
                                Borné à toute écriture, la migration de l'ancien format comprise (BLK1c) : 20 000
                                adresses, de l'ordre du Mo au plus (`glorfindel/internet_seen.py`)
  locks/internet-XX.lock      → BLK1c : les verrous (`flock`) des levées d'une adresse, une bande sur 256 (les deux
                                premiers chiffres hexadécimaux du sha1 de l'adresse), pris par sa levée de la relecture
                                à la suppression ; `locks/internet-XX.lifting` : l'adresse que cette levée tient, lue
                                par une note (elle n'attend que la levée d'une de ses adresses, relecture r1 ; une
                                marque laissée par une levée coupée, la bande libre, est effacée) ;
                                `locks/internet-seen.lock` : celui du registre, pris par chaque note
  locks/nsg-<h>.lock          → ISO17 : le verrou (`flock`) d'un NSG où l'isolement ou le blocage par règles choisit
                                une priorité libre, de la lecture de ses règles à l'écriture de la paire, pris après
                                celui de la VM, un NSG à la fois (`glorfindel/response/locks.py`, `_nsg_lock`)
  internet_lifts.jsonl        → BLK1 : la trace des levées de blocages d'Internet par la watch (l'échéance, le plafond) et
                                de leurs échecs, une ligne chacune, les 5 000 dernières ; BLK1c : les levées retenues
                                aussi (`held`, leur raison) et gardées (`kept` : une paire partagée avec un blocage posé
                                à la main ou pas encore dû, une unité du plafond arrêtée), une fois tant qu'elle ne
                                change pas
                                (`glorfindel/internet_lift.py`)
  probation/<vm>-<h8>.json    → LEV3, LEV4 : la probation (0600, écrit entier, avant la levée) : `status` (pending
                                pendant la levée, active, suspended après une réisolation, ending pendant le
                                retrait), started_at, ends_at (24 h), le verdict, l'incident (`incident_origin` :
                                le restore d'une réinfection remonte avant lui), les disques d'origine, les
                                réisolations, `ports_rule` (status, placements écrits AVANT la règle, verified_at,
                                alerted_at), `ports_reasserted` (une repose, jamais deux) ; jamais lu par le message
                                au modèle ; lu par AL1, le reset et la chasse aux orphelines comme l'écriture de
                                Glorfindel ; illisible : la VM tenue en probation (`glorfindel/probation.py`)
  door/<vm>-<h8>.json         → LEV2 (#690) : les faits de la porte d'une VM isolée, pour information — qui a agi
                                sur elle par le plan de contrôle, ses gestes, ses droits (tenus, absents, illisibles),
                                lus par la watch (`glorfindel/door_facts.py`) et montrés sur la carte d'isolement ; rien
                                ne lève ni ne retient sur eux ; le fichier d'une VM levée tombe à la passe suivante
  dossier/<vm>-<h8>-<s8>.json → DOS3 (#1043) : le dossier d'une isolation, ou d'une carte qui propose d'isoler ou de
                                bloquer, un par cycle (h8 : l'id de la VM, s8 : le signal_id, hachés) ; étape 0 : les
                                faits que le cycle sait déjà, écrits à la fin de `store_cycle` sans aucun appel
                                (`glorfindel/dossier.py`, `dossier_local.py`), chacun avec sa source, son auteur et son
                                état (lu, vide, sans objet, illisible, en attente) ; puis (DOS4, #1138) les faits de
                                la plateforme, lus sur Azure par le fil `dossier` de la watch (`dossier_pass.py`) et
                                réécrits sous le verrou : l'en-tête `lectures` (où en sont les lectures, leurs états,
                                `a_relire`), `etape`, `critique`, `ip` (une proposition de blocage), chaque fait tiré
                                d'une lecture avec son `etat_lecture` ; pas de plafond (le budget d'ARM du dossier,
                                `GLORFINDEL_ARM_BUDGET_PER_MIN`) ; et (DOS5, #1309) les faits de KQL, `Perf` et
                                `Syslog` (`dossier_guest.py`, les lectures dans `enquiry/guest.py`), sur le budget de
                                Log Analytics à lui (`GLORFINDEL_DOSSIER_LA_BUDGET_PER_MIN`) ; `lectures.requetes`,
                                `kql_faites_a`, `kql_a_relire`, `kql_tenues` ; écrit
                                par Glorfindel (la watch, et `respond` hors dry-run), jamais par la console ni le
                                bot, jamais à travers un lien ; gardé 30 jours après la levée (après le déblocage
                                pour une proposition de blocage approuvée) ; rien ne le lit pour décider, le modèle
                                ne le voit pas ; la ligne de debug nomme le fichier
  enquiry/knowledge.sqlite    → ENQ3 (#1077) : les évolutions de la base de l'enquête, une table d'événements
                                (l'hypothèse, la source, son auteur, sa référence, le verdict, l'accord, le poids,
                                la date de l'hôte ; jamais une VM), ajoutés, jamais réécrits ni effacés (un trigger
                                le refuse) ; 0600 dans un dossier 0700, jamais à travers un lien ; un fichier qui
                                n'est pas une base lève, jamais lu vide (`glorfindel/enquiry/evolutions.py`). Écrit
                                par la watch seule depuis ENQ6a (#1312 : à la fin d'un cycle avec enquête, et à sa
                                passe d'entretien, `glorfindel/enquiry/apprentissage.py`) ; lu par la console en
                                lecture seule (`lire_seul`), jamais par `decide` : le modèle voit la graine
  channel_refusals.json       → SEC3 (V-05) : les lignes de `runs/` que la watch a refusées, comptées par événement
                                (la dernière : fichier, heure, raison)
  console_token               → ancien emplacement du jeton tiré de la console : retiré à son premier
                                démarrage depuis SEC10 (le jeton vit dans ~/.eregion/console/token)
  incidents.jsonl             → incidents actifs ; écrit par la watch et `glorfindel respond` : sous flock
                                (`incidents.jsonl.lock`), réécrit entier, 0600 (SEC13, V-10 ; `test_locks.py`,
                                deux vrais processus). Les faits de B3a datés (`confirmed_at`, un TTL absolu) ;
                                `glorfindel release` et `reset` y oublient ceux de la VM levée (SEC-E)
  isolation/<vm>--<h>.json    → état NSG isolation + TTL. Clé = nom + hash de l'ID de ressource (troisième
                                passe : deux VMs homonymes partageaient `<vm>.json`) ; un ancien `<vm>.json` n'est
                                lu que s'il porte cet ID, migré à la première écriture ; par nom seul, un nom
                                ambigu ne résout rien. Toujours lire via `_load_isolation_state(resource_id)`.
                                Nom en minuscules ; un fichier est retrouvé par son HASH quelle que soit la casse
                                (`_hash_variants`) ; **il n'est celui d'une VM que si le `resource_id` qu'il enregistre
                                est le sien** (SEC-H, `glorfindel/response/state_files.py`) : le hash de 8 hex (32 bits)
                                est un nom, jamais une preuve — deux homonymes dont les ids se rencontrent dessus gardent
                                deux fichiers, le second sous `<vm>--<128 bits du SHA-256 de son id>.json` ; à l'écriture, les autres variantes sont supprimées SAUF celle qui
                                est la cible (`samefile` — sur macOS/Windows/Docker Desktop `VM-Foo--h` et `vm-foo--h`
                                sont le même fichier : cinquième passe C1) ; `migrate_state_files()` au démarrage du watch.
                                CI : job macOS (APFS insensible à la casse) ; `main` protégée, checks requis.
                                `disks_at_isolation` (LEV2) : les disques de la VM notés à l'isolement (`os`, `data`,
                                `ids`), ceux de la première isolation gardés par une isolation de plus ; après un restore
                                sur place, les disques d'origine, des preuves. Un état sans eux se relit (d'avant LEV2).
                                `nsg_rules_at_isolation` (Q16) : les règles de chaque NSG client que l'isolement a lues,
                                par id de NSG ; vide sur le chemin du NSG de quarantaine
                                `zone_at_isolation` (LEV3) : la zone de la VM (`bench`, `twin`, `production`, "" si son tag
                                ne le dit pas), lue dans la lecture de la VM que l'isolement fait déjà ; une isolation de
                                plus garde la plus prudente des deux ; un exercice ne lève sans probation qu'en bench ou twin
                                `incident_started_at` et `incident_started_from` (ISO3) : le début de l'incident, le plus
                                tôt de la première isolation et de la première détection de ses cartes en attente, fusionné
                                par `_save_isolation_state` à chaque écriture, jamais avancé (`response/incident.py`) ; il
                                part avec l'état. `"unknown"` quand il ne peut pas être daté (une carte indatable à
                                l'isolation, un état illisible mis de côté, une valeur présente mais illisible) : `_from`
                                dit pourquoi, gardé jusqu'à la levée complète, rien n'est daté. Seule l'absence du champ
                                est un état d'avant ISO3 : il n'en reçoit pas, la règle de l'isolement
                                `quarantines_left` (I3R : carte → [groupe, nom]) et `nsgs_left` (ISO16 : carte → une liste
                                de [groupe, nom]) : les NSG qu'une levée partielle n'a pas pu balayer, pour la reprise ;
                                absentes, un état d'avant elles ; d'une autre forme, l'état est illisible (ISO18)
  blocks/<vm>--<h>.json       → IPs bloquées par VM (même clé). Illisible, il est mis de côté dans `blocks/aside/`
                                avant un nouveau blocage, comme l'état d'isolation, et lever le blocage d'une adresse
                                ne le supprime plus avec les entrées des autres (SEC-H)
                                SEC2c : une entrée de la zone exposée porte `exposed` — `zone`, `source`, `at`,
                                `expires_at` (24 h après son premier blocage, jamais repoussée par une réécriture) et
                                `holder` (les VM qui tenaient l'adresse) ; la watch la lève à l'échéance ou quand une
                                autre VM tient l'adresse (`exposed_blocks.py`), une levée en échec gardée et retentée
                                (`unblock_failed`). Écrite ici, elle survit au redémarrage de la watch
                                BLK1 : une entrée sans `exposed` (un blocage d'Internet) est levée par la watch 7 jours
                                après la dernière détection de l'adresse (`blocked_at`, `internet_seen.json`), ou au-delà
                                de 200 blocages sur son NSG (`internet_blocks.py`) ; BLK1c : `placed_by: manual`,
                                écrit par le geste de la CLI à la pose (`gestures.contain`), garde le blocage de toute
                                levée par Glorfindel seul
                                **Illisible = inconnu (SEC3, SEC4b)** : un fichier d'isolation ou de blocage qui ne se lit
                                pas (JSON cassé, autre forme — dont des `placements` sans `resource_id` —, `unreadable_states`)
                                n'est jamais lu « rien ». Un fichier de blocage arrête le balayage des orphelines ; un
                                fichier d'isolation arrête aussi la levée, `reset --from-azure` et `verify_release` d'une
                                carte en quarantaine ou sans NSG, qui le disent — jamais l'isolation (son original inconnu
                                n'est pas écrit). Une levée en échec ne l'écrit pas ; un nouvel état de sa VM (isolation,
                                ré-isolation) le met de côté dans `isolation/aside/` (jamais plus un état, réparé ou non ; listé tant qu'il existe : le lire,
                                reporter à la main dans l'état courant, le retirer) ; le fichier illisible de sa
                                VM, une levée ou un reset Azure ne disent jamais fait (`release_partial`, `swept_partial`)
                                et ne l'effacent jamais, ni rien d'autre (I3U) — l'adaptateur AWS garde le fichier mais
                                sa levée dit encore `released`. La réaffirmation le dit (`state_unreadable`). Le réparer,
                                ou le retirer à la main après avoir cherché les règles glorfindel-iso de ses cartes sur
                                `nsg-glorfindel-quarantine-<région>` (que le message nomme).
                                Isolation : `original_unknown` — les cartes en quarantaine dont l'original est inconnu
                                (la levée demandera le tag). `same_address` / `same_address_unread` (ISO28, R-A08) — la carte
                                d'un autre VNet à la même adresse que le refus du repli coupe aussi, ou « pas connu » ; lus par
                                l'approbation, la réaffirmation et la console ; une autre forme se lit « pas connu ». `bypass_said` — le contournement déjà dit (V-16, carte `bypassed`) ; blocage aussi.
                                Blocage : `left_said` — les règles laissées déjà dites (I4A, carte `rule_left`). L2C : ces marques
                                ne font taire un changement que si sa carte attend, ou si la dernière carte est la sienne, fermée par un humain.
                                `drift_alerted_at` (relecture de L2C) : une disparition dite ne se tait que si la dernière carte de son alerte
                                attend ou a été fermée par un humain, et que le watch n'a pas vu l'épisode fini (marque qui n'a pu s'effacer)
  perimeter_writes.jsonl      → L1W (#492) : les écritures de paire de périmètre de Glorfindel (une par IP et sous-réseau),
                                notées avant chaque écriture, une ligne chacune (`{"pair": "rg/nsg/règle", "at": …}`,
                                ajoutée sans verrou, 0600, jamais à travers un lien ni ailleurs que dans un fichier
                                ordinaire ; lue ligne à ligne ; `glorfindel/response/pair_journal.py`). Chaque note
                                commence par un saut de ligne et s'écrit en entier (ATW2 : une écriture courte reprise ;
                                une qui n'écrit rien est dite au journal de la watch, « written unnoted », comme un journal
                                qui ne s'ouvre pas). Une paire écrite sans sa note est gardée dans la mémoire du processus
                                qui l'écrit (les 1024 dernières, lues avec la même heure que le journal) ; seule celle de la
                                watch est lue (`pair_written_since`). Écrite par la watch : sa carte acquittée, la paire
                                repartie, est redite tant que la watch vit ; un redémarrage perd cette mémoire, le warning
                                reste la seule trace de l'écriture (une carte de moins, comme un journal perdu). Écrite par
                                la console (file d'actions éteinte) ou par `glorfindel block` : elle reste dans leur mémoire,
                                que la watch ne lit pas — une carte de moins, comme un journal perdu, et le warning dans
                                leur journal pour seule trace. Une paire
                                notée après l'acquittement d'une carte qui la disait partie finit cet épisode, même repartie
                                avant la passe. Jamais réécrit ni purgé (quelques lignes par blocage de périmètre) ; perdu ou
                                illisible, le code revient à ce qu'il lisait avant L1W (la carte acquittée se tait)
  quarantine_alerts.json      → I1F : NSG de quarantaine → le changement déjà signalé (carte `quarantine_altered`) ;
                                oublié quand le NSG est de nouveau entier, ne porte plus rien ou a disparu (relu par son ID : 404, I1S) — un acquittement ne relève pas de carte
                                L2Q : ne fait taire un changement que si la dernière carte du NSG est la sienne, fermée par un humain (sans note)
  state_alerts.json           → SEC4b : la liste des fichiers d'état illisibles déjà dite (carte `state_unreadable`) ;
                                oubliée quand tout se lit de nouveau — un acquittement ne relève pas de carte
                                L2C : ne fait taire une liste que si sa carte attend, ou si la dernière est la sienne, fermée par un humain
  orphan_alerts.json          → A3 : règle orpheline (NSG/règle) → sa carte `orphan_rule` ; une règle dite ne l'est pas de nouveau
                                tant qu'elle reste ; oubliée (carte fermée) quand elle n'est plus orpheline ou a été retirée ;
                                lu et écrit par `glorfindel/orphan_alerts.py` — ISO31 : un identifiant de carte d'une
                                autre forme compte présent, réécrit tel quel, dit une fois au journal
  dormant_alerts.json         → ORPH2 : NSG qui porte une ancienne isolation à noms fixes et ne gouverne rien → sa carte
                                `dormant_isolation`, ses règles, les cartes et sous-réseaux qu'il gouvernait ; dite une fois, oubliée (carte
                                fermée) quand les règles ne sont plus sur le NSG ou qu'il est supprimé (lu par son id)
  proposed_rules.jsonl        → règles de détection proposées (en attente d'approbation). SEC4b : chaque `record`,
                                `approve`, `reject` sous un flock (`proposed_rules.jsonl.lock`), réécrit entier (fichier
                                temporaire + `os.replace`) — plus de proposition perdue entre deux écrivains (la watch, la
                                console, la CLI), jamais un fichier à moitié lu
  client_rules.yaml           → P1 : la couche du client — règles approuvées (`approve-rule`, War Room), règles de
                                base remplacées (même nom) ou désactivées (`disable:`), chargée par-dessus la base
                                livrée. Hors du dépôt : une mise à jour ne la touche jamais (conteneurs : base `:ro`)
                                Sur Imladris, les règles du banc y sont fondues par `make imladris-client-rules`
                                (WL1 : `infra/glorfindel-host/client_rules.bench.yaml`) ; une copie d'une règle de
                                base porte `base_sha256` : périmée, elle est écartée et dite au chargement ;
                                `env_guids` (CAN2) : un GUID pris dans l'environnement de la watch
                                (`EREGION_RULE_…`) à la place de `${NOM}` dans la requête, sinon la règle livrée
  bot_*.json                  → FS1i (#1770) : les magasins du bot et son battement vivent dans runs/bot/state/
                                (glorfindel/bot_beat.py, STATE_DIR) ; ceux d'ici, d'avant FS1i, sont repris une
                                fois au démarrage du bot s'ils y manquent (jamais remplacés, le battement jamais
                                repris), puis laissés tels quels ; la watch les lit ici tant que le bot n'a pas
                                redémarré (vm_notices._bot_read)
  bot_posted.json             → IDs escalades déjà postées (évite doublons au redémarrage du bot)
  bot_threads.json            → resource_id → thread_id Discord (persistance entre redémarrages)
  bot_notices_posted.json     → DRN2 : clés des notices de la watch postées par le bot dans un fil (une fois) ;
                                JUG2 : lu aussi par la watch (une annonce que le bot n'a pas postée se replie)
  bot_heartbeat.json          → JUG2 : le battement du bot (`{"at": …}`, à chaque tour, effacé à son arrêt,
                                SIGTERM compris ; un SIGKILL le laisse vieillir) ;
                                la watch le lit avant d'annoncer une action prise seule ou de dire la clôture
                                d'une coupure (JUG2b) — muet (absent ou de
                                plus de 3 min), le webhook la dit ; forgé frais, il ne fait que retarder (10 min au
                                plus), jamais la carte
  vm_notices.jsonl            → DRN2 : les notices de la watch (la clôture d'une coupure des sessions ; JUG1 : l'annonce
                                des actions autonomes, sous la clé de l'action), une par clé,
                                les 500 dernières ; `via` : bot, webhook ou none (JUG2 : `relayed`, l'annonce
                                repliée sur le webhook, le bot muet ; JUG2b : la clôture aussi, et `tries`, les
                                envois qui ont peut-être livré, 3 au plus ; JUG2c : `outbox` et `queued`, une
                                notice mise en file pour le webhook, sans bot — `card:<id>` pour une carte) ; ne dit que « dite ou non »,
                                jamais une issue (la console et le bot l'écrivaient aussi ; en lecture seule chez
                                eux depuis FS1i, #1770)
  rule_status.json            → état de polling des règles (last_poll, last_match, match_count, last_error ;
                                `expected_sudo` : count, last, origin_count, origin_confirmed — ADM1, COR1, COR2 ;
                                `correlation` : queries, origin, card, unknown, compromised, unchecked, confirmed,
                                unconfirmed, last — COR1, COR2 ; lus par la console ;
                                `corroboration` : required, corroborated, uncorroborated, pending, unknown, reads,
                                last — SEC-A3b, les lignes qui demandaient une preuve d'une autre source ;
                                `auditd` : events, sensitive, unreadable, at — AUD1, ce que la fenêtre de
                                `auditd-sensitive-root-command` contient à sa dernière passe, lu par `glorfindel report` ;
                                `own_channel` : writes, rows, last, reason, container, unread — SLF1, les écritures de
                                la voie de retour de la watch écartées de `data-exfiltration-blob`, lu par la console ;
                                `exercise_channel` : writes, rows, last, reason, container, config — SLF2, les
                                écritures d'Orodruin dans son canal d'exercices écartées, ou pourquoi aucune) ;
                                `dispatched` : les identités déjà envoyées, par VM — un événement gardé toute la
                                fenêtre lue, une ligne agrégée la fenêtre de sélection + 5 min (ING2)
  signal_timing.jsonl         → ING2 : une ligne par signal du plan des données (signal_id, at, rule, vm ; `IngFirstAt`,
                                `IngLastAt`, `IngMaxDelayS` quand la requête les rend, sinon le `TimeGenerated` de
                                l'événement) ; 0600, sous verrou (`signal_timing.jsonl.lock`), 30 jours ; jamais lu par ce
                                qui va au modèle ; écrit une fois les signaux de la passe partis et leurs identités
                                enregistrées, 4 s d'attente au plus (deux verrous, 2 s chacun) ; une écriture qui échoue se
                                dit (`last_error`) ; la watch arrêtée avant l'écriture : les heures de la passe perdues
  expected_sudo.jsonl         → ADM1 : chaque sudo d'administrateur attendu écarté par le RulePoller (at, rule,
                                asset, account, command ≤ 300 car., logged_at ; un shell root écarté par l'origine de
                                ses sessions SSH : via « origin », origin — COR1 ; proof « bastion » ou « flows »
                                quand une source hors de la VM l'a confirmée — COR2), écrit AVANT d'écarter — un journal
                                qu'on ne peut écrire n'écarte rien ; 0600 ; au-delà de 2 Mo, la moitié la plus
                                récente gardée. Lu par `glorfindel report`
  readiness.json              → verrou L6 par VM, clé `nom--hash(ID)` (quatrième passe Q3 : un homonyme héritait du
                                verdict « prête ») ; un nom seul ambigu ne résout rien → VM retenue : dernier contrôle de préparation + réserves acceptées
                                (active_since, alerted) — écrit par la watch seule (tracker, et les réserves
                                qu'une activation de la console porte dans sa demande signée : FS1f)
  discovered_assets.json      → cache assets découverts (AssetRegistry) — survit aux redémarrages
  gate_exceptions.json        → PRT3 (#1308) : les exceptions de la porte, écrites par la watch seule
                                (`glorfindel/gate_exceptions.py`) — les propositions qu'elle a posées (VM, règle,
                                motif, base, cartes), les exceptions acceptées (accepted_at, expires_at à 7 jours,
                                set_aside, recent), les 50 dernières fins (expired, refused, grave, motif, volume,
                                card_gone), le total écarté (set_aside_total, since). Jamais dans la graine
                                livrée ni dans la config ; illisible, rien n'est écarté ni réécrit ; 0600, un
                                verrou `.lock` à côté
  gate_exceptions.jsonl       → PRT3 : le journal — chaque détection écartée (set_aside), proposée, acceptée,
                                refusée, échue, cassée (at, event, key, vm, rule, account, command, why) ; écrit
                                AVANT d'écarter ; au-delà de 2 Mo, la moitié la plus récente gardée. Lu par
                                `glorfindel report`
  model_budget.json           → PRT2 (#1160) : le compte du jour (UTC) du budget du modèle de la watch
                                (`glorfindel/model_budget.py`) — par seau (`real`, `real/rest`, `real/noncritical`, `real/critical` :
                                les graves des VM `essential`, son nom gardé par PRI2a pour que le compte du jour survive,
                                `real/vm/<vm>`, `real/grave/vm/<vm>` : les graves d'une VM non essentielle, SEC-O,
                                `exercise`, `exercise/run/<run>`) : les dollars comptés (un coût
                                inconnu à 0,05 $), les appels, ceux au coût inconnu ; les disjoncteurs sautés
                                (`tripped`, une alerte par jour chacun). Écrit d'un coup après chaque appel, par la
                                watch seule ; un fichier d'un autre jour se lit comme un jour neuf. Effacé ou
                                illisible, il est reconstruit depuis `runs/glorfindel/model_calls/` (PRT3b) et une carte le dit ;
                                illisible sans journal du jour, compté plein hors de la réserve des graves jusqu'à
                                minuit (docs/operations.md, « Le budget du modèle dans la watch »). GRD1 (#1364) : à chaque
                                écriture, les bornes en vigueur (`limits` : `real`, `exercise`, `campaign`), telles que la
                                watch les lit dans son environnement ; la section Guardrails de la console les lit là, en
                                lecture seule — jamais dans son propre environnement : sans `limits` (une watch d'avant),
                                « limit unknown »
  corroboration_snapshots.json → SEC-A3b (#1391, Q2) : par VM (son id, en minuscules), l'heure du dernier instantané
                                parti seul sur une ligne sans sa preuve (`glorfindel/corroboration.py`, `note_snapshot`) ;
                                le suivant dans l'heure est retenu, une carte (le chemin du code aussi) ;
                                jamais écrit en dry-run ; une date en avance purgée ; illisible : dit, réécrit
                                à la note suivante
  corroboration_pending.json  → SEC-A3c (#1399, Q3) : l'attente de la preuve (`glorfindel/corroboration_wait.py`), une
                                entrée par (VM, règle, adresse) — la ligne, sa fenêtre, la source, les cartes qu'elle
                                suit, l'échéance (`until`), la dernière lecture, l'état (`waiting`, `sent`, `taken`,
                                `expired`) et la watch qui l'a envoyée ; réécrit d'un bloc sous flock
                                (`corroboration_pending.json.lock`) ; illisible : jamais réécrit, rien ne part
  action_breaker.json         → DJA1 (#1307) : le disjoncteur des actions (`glorfindel/action_breaker.py`), version 2 —
                                `envelopes` : deux comptes, `real` et `exercise`, chacun ses `actions` (les isolements et
                                blocages partis seuls des 30 dernières minutes : heure, VM, action, incident, `exempt` pour
                                un incident rendu), son `trip` (heure, dernière retenue, incident, combien de retenues,
                                `acknowledged` une fois un incident rendu ; réarmé 15 min après son heure), ses `allowed`
                                (les incidents rendus, jusqu'au réarmement), ses `trips` ; `tried` : les cartes que la
                                watch a tentées de rejouer (un jour), jamais deux fois. Chaque champ lu strictement (son
                                type, un moment entre 2000 et 2100). Écrit d'un bloc sous un flock
                                (`locks/action_breaker.lock`), par la watch (le compte, la reprise) et la console (une carte
                                approuvée) ; illisible, il retient, et il est réécrit sauté, ses incidents rendus et
                                `tried` perdus : une nouvelle approbation est demandée (DJA1b). Le `trip` a un `id` :
                                une carte `action_breaker` porte celui du dernier déclenchement qui l'a retenue
                                (`breaker.trip`, mis à jour quand elle se replie ; avec `breaker.envelope`, le compte qui
                                l'a retenue), et ne rend son incident que sous ce même déclenchement
  action_breaker.tripped      → DJA1 : la marque d'un déclenchement, écrite quand il saute, retirée au réarmement — le
                                fichier ci-dessus absent alors qu'elle est là : un déclenchement, jamais un compte nul
  log_freshness.json          → LOGF1 (#1183) : la fraîcheur des journaux (`glorfindel/log_freshness.py`) — read_at,
                                silent_after_hours, window_hours, version (2 depuis LOGF1b, 3 depuis LOGF2) ; `tables` : par table,
                                last (l'arrivée du dernier journal, ISO, ou null : lue, rien dans la fenêtre), error
                                (la lecture a échoué, jamais « aucun journal »), plane (identity, control, data) et,
                                pour une table remise par le budget à cette passe seulement, deferred: true (LOGF1b) ;
                                `reads` : par espace de travail et table, la lecture et son heure (deferred_at : remise
                                par le budget) ; `episodes` : les tables muettes (plan d'identité, plan de contrôle) et
                                leur carte logs_silent, celles d'une table qui n'est plus suivie comprises tant que leur
                                carte n'est pas fermée ; LOGF2 (#1233) : `graph`, par table d'Entra, le dernier
                                événement lu sur Graph (last, error, read_at, deferred_at), et sur la table judged,
                                silent, entra_last ou graph_error et threshold_hours. Écrit d'un coup par la watch
                                seule, toutes les 15 min ; lu par la console (/api/watch/status, champ
                                log_freshness, absent si illisible)
  subscriptions.json          → SUBN1 (#1190) : les noms des abonnements vus (`glorfindel/subscription_names.py`) —
                                read_at ; `names` : par abonnement (l'identifiant brut en clé, en minuscules, comme les
                                fichiers d'isolation), name (nettoyé, 64 caractères au plus, ou null), error (la lecture
                                a échoué, ses GUID et ses URL masqués, ou null) et read_at (null : pas encore lu). Écrit
                                d'un coup par la watch seule ; lu par la console (/api/watch/status, champ
                                subscriptions, la clé masquée au moment de servir, absent si illisible)
  (le réseau du client de SEC2b n'est PAS ici : `runs/glorfindel/network/client_network.json`, que la watch seule
   écrit — ce que la console écrit ne décide jamais de la garde des blocages ; ci-dessous, « runs/ »)
  active_jobs/<vm>--<k>.json  → état persisté du job snapshot/restore en cours (partagé CLI/console). Clé = nom +
                                128 bits du SHA-256 de l'ID de ressource (SEC-H), comme `recovery/<vm>--<k>.json` (le
                                dernier restore) et la réclamation `active_jobs/<vm>--<k>.restore-claim` ; un ancien
                                `<vm>.json` n'est lu que s'il porte cet ID, retiré à la prochaine écriture ; par nom
                                seul, deux homonymes qui ont chacun un enregistrement ne résolvent rien
                                réconcilié par la boucle watch (`jobs.reconcile_jobs`, cadence TTL ~1min) :
                                poll Azure (`refresh_job`, source unique CLI+API+watch) → Completed/Failed ;
                                garde-fou déterministe → `Stale` si InProgress > 24h (job mort, sinon InProgress
                                éternel — un snapshot a traîné 10j faute de `jobs --refresh` manuel)
  .bashrc                     → PS1 + HISTFILE + alias gf (chargé par make glorfindel-shell)
  .bash_history               → historique bash persistant

~/.annatar/                   → jamais monté entier (SEC20) : make annatar-shell en monte deux fichiers,
                                qu'il crée avant et refuse si l'un est un lien ; le service compose, rien
  .bashrc                     → alias ar (chargé par make annatar-shell, --init-file, en lecture seule
                                dans le conteneur : le rouge ne l'écrit jamais)
  .bash_history               → historique bash persistant, le seul fichier en écriture (HISTFILE posé par
                                make annatar-shell) ; bash y ajoute, il ne le tronque pas — l'image
                                root de repli (UID=0) aussi (SEC20b, « Ce que le rouge monte en écriture »)

~/.eregion/watch-memory/      → MEM2 : la mémoire par clés, quand GLORFINDEL_MEMORY=cles l'allume — montée par la
                                watch seule (docker-compose.yml), faite 0700 par make glorfindel-start et deploy.sh,
                                copiée par make imladris-pull ; jamais sous ~/.glorfindel (la console, le bot l'écrivaient jusqu'à FS1i)
  cycles.sqlite3              → la table cycles (glorfindel/memory_keys.py) et la table imports (memory_import.py)
~/.eregion/watch-queue/       → FS1b : le répertoire de la watch pour la file signée (ses nonces, son verrou) —
                                monté par la watch seule
  signed_proposals.json       → FS1i (#1770) : ce que la watch a signé sur chaque carte (SEC-B, _SIGNED), relu à
                                son démarrage — une carte signée se re-signe après un redémarrage
  own_cards.json              → FS1i (#1770) : le registre des cartes que la watch a écrites (glorfindel/own_cards.py,
                                les 8 192 dernières) ; la dédup de record ne fond une détection que dans l'une
                                d'elles ; absent, les cartes du magasin sont adoptées une fois
~/.eregion/identity/          → IR1ci : la clé et le certificat d'identity, l'exécuteur d'identité du tenant de
                                test (identity.pem, 0600, tiré sur Imladris par make imladris-identity-certs, jamais
                                ramené), sa clé de reçus, son registre, l'état gardé pour le retour (IR1cf) — monté
                                par le seul conteneur identity (docker-compose.yml)
  identity_ed25519            → IR1cf : sa clé de reçus (tirée à son premier démarrage ; publique : EREGION_IDENTITY_KEY)
  executions.json             → IR1cf : son registre des exécutions (glorfindel/identity_register.py) — un verbe pris
                                avant Graph (claimed → done | failed | interrupted), le débit (un par carte, un par
                                heure pour le tenant de test), le retour borné ; 30 jours
  seen.json, executor.lock    → ses nonces (IR1cd) ; un seul identity par HOME (flock)
~/.eregion/dir-reader/        → IR1ci : la clé et le certificat du lecteur de l'annuaire du tenant de test
                                (reader.pem, 0600, tiré de même) — monté par la seule watch, en lecture seule ;
                                fait 0700 par make glorfindel-start avant que docker ne le fasse à root
~/.eregion/analysis/          → l'index de l'IA d'analyse (IA0, D-2 ; monté dans la watch, docker-compose.yml)
  index.sqlite                → MEM3 : la table campaign_runs (SQLite, analysis/run_index.py) — un run par ligne,
                                ses faits, sa technique, sa VM, l'état et le début de sa campagne ; la table
                                imports note l'import de l'ancien index (EREGION_ANALYSIS_INDEX pour un autre
                                fichier ; jamais dans ~/.glorfindel, jamais un fichier qui tient sa table cycles,
                                jamais un fichier de ChromaDB, chroma.sqlite3, MEM3b)
  chroma/                     → l'ancien index ChromaDB (avant MEM3) : plus lu ; tant qu'il n'est pas importé
                                (python -m analysis.index_import, docs/analysis.md), chaque rapport le dit
~/.cache/chroma/              → modèle ONNX ChromaDB (79MB, téléchargé une seule fois) — monté par la watch seule (FS1j)
```

## `runs/` — qui écrit, qui lit, qui monte (SEC18, N-05)

_SEC18 (#455), 03/11. La carte de `runs/` telle qu'elle était avant SEC18 : un seul répertoire, que
chaque service montait en écriture. Puis la disposition retenue : un répertoire par écrivain,
en écriture chez lui seul, en lecture seule chez ceux qui le lisent._

### Avant SEC18 : un répertoire, tous les écrivains

| Écrivain | Ce qu'il écrit dans `runs/` | Qui le lit |
|---|---|---|
| Annatar (`annatar run`, `campaign`, `wire`) | `<run_id>_signals.jsonl` (`attack_started`, `detection_missed`), `<run_id>.json` (le rapport du run), `exercises/<run_id>.json` (sa fenêtre, B2), `campaigns/<id>/` (manifeste, scénarios) | la watch (les signaux, par le lecteur commun ; les fenêtres), la recherche du moment d'un restore (les signaux), la console (fil, Runs, couverture, indicateurs), l'analyse (rapports, fenêtres), le lanceur d'Orodruin (fenêtres, rapports) |
| Gothmog (`gothmog run`) | `gothmog/<run_id>_signals.jsonl` (que la watch ne lit pas), `<run_id>.json`, `exercises/<run_id>.json` | la watch (les fenêtres), la console, l'analyse (`fault_rate`, `containment`), le lanceur d'Orodruin |
| La watch (`glorfindel watch`) | `<run_id>_debug.jsonl` et `watch-*_debug.jsonl` (chaque cycle : signal, raisonnement, action, vérification) | la console (fil, cartes de Runs, couverture, indicateurs, suivi d'une demande), l'analyse (décisions), la TUI, **Annatar** (l'attente de sa détection, `annatar/runner/engine.py`) |
| La watch sur Imladris (le tirage du canal d'exercice, `analysis/hosted_report.py`) | `campaigns/<id>/` (manifeste et rapports tirés, `.pulled`), `<run_id>.json` et `.pulled-runs/` (rapports d'un run seul), `exercises/` (fenêtres tirées), `orodruin/` (verdict et statuts d'Orodruin) ; chacun sous le plafond des fenêtres, ce que le canal ne liste plus purgé 120 jours après (SEC-L, `docs/analysis.md`) ; `campaigns/.reports-today.json` (SEC-L : les rapports de campagne tentés ce jour UTC, au plus 20) | la console, l'analyse, la watch (les fenêtres) |
| L'analyse (dans le conteneur de la watch, ou à la main) | `campaigns/<id>/report.md`, `report.error`, son verrou, `triage.md`, `triage.json` ; `glorfindel replay-campaign` : `campaigns/<id>/replay.json` | la console (page d'une campagne), `make imladris-campaign-report` |
| La console, la CLI de Glorfindel, le bot (qui lance la CLI) | `manual_actions.jsonl` (les gestes de l'opérateur : levée, reset, déblocage, instantané, restore) | la console (fil, indicateurs), l'analyse (`containment` : les levées) |
| Orodruin (`eregion_core/exercise_runner.py`, le contrat) | `orodruin/audit.jsonl` (chaque appel d'un injecteur, avant l'appel), `orodruin/requests/` (statut d'une demande, registre des demandes jouées, le verrou « un run à la fois ») | Orodruin lui-même (le plafond, le registre, le verrou) |
| Dagorlad (la console) | rien dans `runs/` : ses demandes vont dans `~/.eregion/console/requests/` | Orodruin, par l'opérateur |
| Le drill de la semaine sur Orodruin (`eregion_core/scheduled_drill.py`, DRL1a) | `orodruin/drills/played.jsonl` (une ligne par occurrence jouée : le drill, son empreinte, l'occurrence, l'heure), `orodruin/drill.json` (le pouls : armé ou désarmé, la prochaine et la dernière occurrence), aussi publié dans le canal ; hors de `runs/` : `~/drill/armed.json` (l'armement, mode 600, écrit par `make orodruin-drill-arm`, monté en lecture seule) | Orodruin lui-même (le registre) ; Imladris, `drill.json` et le permis `orodruin/drill-permit.json` du canal, écrit par l'opérateur à l'armement (DRL1b) |
| Le canal d'Orodruin vers Imladris (`exercise_channel.py`) et le canal retour (`watch_channel.py`) | rien dans `runs/` sur Orodruin ; sur Imladris, ce que tire la watch (ci-dessus) | — |

Montages avant SEC18 :

| Où | Service | `runs/` |
|---|---|---|
| `docker-compose.yml` (poste, Imladris, une équipe) | `watch`, `war-room` (la console), `bot` | `runs/` entier, en écriture |
| `docker-compose.yml` | `annatar`, `gothmog` | `runs/` entier, en écriture (plus `~/.glorfindel/injectors` en lecture seule, SEC3) |
| `Makefile` (`annatar-shell`, `DOCKER_ANNATAR`) | Annatar | `runs/` entier, en écriture |
| `Makefile` (`glorfindel-shell`, `DOCKER_GLORFINDEL`) | Glorfindel à la main | `runs/` entier, en écriture |
| Orodruin (`ORO_RUN`, `ORO_RUN_REQUEST`) | Annatar, Gothmog, le lanceur d'une demande | `~/runs` entier, en écriture |
| Imladris (`infra/glorfindel-host/deploy.sh` → compose) | `watch`, `war-room`, `bot` | `runs/` entier, en écriture |

Le rouge écrivait donc où le bleu écrit ses décisions, et lisait le raisonnement de la watch.

### La disposition retenue : `runs/<écrivain>/`

| Répertoire | Écrivain | Ce qu'il y écrit | Monté en lecture seule par |
|---|---|---|---|
| `runs/glorfindel/` | la watch, et ce qui tourne dans son conteneur : le tirage du canal, le rapport de campagne, l'analyse ; la CLI de Glorfindel quand elle rejoue des signaux (`respond`) | `*_debug.jsonl`, `campaigns/<id>/` (tirées sur Imladris ; `report.md`, `report.error`, `triage.*`, `replay.json` partout), `<run_id>.json` et `.pulled-runs/` tirés, `exercises/` tirées (SEC-A1b : seulement des fenêtres, chacune sous 64 Kio ; au plus 4 096 fichiers et 32 Mio, au-delà aucune nouvelle n'est tirée ; ce qui n'est pas une fenêtre y est purgé, une pierre tombale retirée une semaine après la purge), `orodruin/` tiré ; `model_calls/<jour>.jsonl` (PRT3b, #1316 : le journal des appels au modèle de la watch, une ligne par appel — `v`, `who` le jeton du processus, `ts`, `keys` ses seaux, `usd` son prix, `null` inconnu, au plus 2 $ compté —, écrite sous verrou, `eregion_core/model_spend.py` ; ce qui reconstruit le compte perdu, et ce que deux watches d'un même hôte qui nomment le même répertoire, `GLORFINDEL_MODEL_JOURNAL_DIR`, se lisent l'une l'autre ; gardé 7 jours ; ici et jamais dans `~/.glorfindel`, que l'exécuteur de restore écrit aussi, et la console et le bot jusqu'à FS1i) ; `config/relaxed.json` (CFG3 : la vue « Relaxed », calculée par la watch chaque minute et à son démarrage, lue par la console sur `/config` — `/api/config/relaxed` —, jamais calculée ni écrite par elle) ; `config/history.jsonl` et `config/applied.json` (CFG5 : l'historique de la configuration — chaque changement, son auteur, sa classe, son diff — et ce que la watch applique, ce qu'elle retient jusqu'à confirmation ; écrits par la watch et la CLI dans son conteneur, jamais par la console ni le bot) ; `network/client_network.json` (SEC2b : le réseau du client lu par la découverte — VNet et sous-réseaux, IP publiques, préfixes, frontaux privés d'équilibreur, et (SEC2c) `nics`, la VM de chaque carte, ses adresses privées et si elle transfère les paquets —, `read_at`, `unread`, `error`, `named`, `kept` (une liste non lue garde sa valeur d'avant : l'heure où elle fut lue) ; une écriture en échec est gardée en mémoire par la watch et relue par sa garde (« liste non écrite », SEC2c) ; lu par `policy.blockable_ip` dans chaque processus, jamais lu vide ; la watch seule l'écrit : jamais dans `~/.glorfindel`, que la console et le bot écrivaient jusqu'à FS1i) | la console ; le bot, `network/` et `config/` seuls |
| `runs/console/` | la console, la CLI de Glorfindel | `manual_actions.jsonl`, `queue/` (FS1b ; FS1i : aussi ses demandes de l'état local), `state/` (FS1i, #1770 : les restaurations qu'elle suit et leurs échecs, hors de `~/.glorfindel`, qu'elle monte en lecture seule), `restore/` (FS1g), `identity/` (IR1ci : ses demandes pour l'exécuteur d'identité, IR1cd, et la signature de l'opérateur à côté, IR1ch) | la watch (l'analyse des levées, la file) ; `restore/` par l'exécuteur de restore ; `identity/` par l'exécuteur d'identité |
| `runs/identity/` | l'exécuteur d'identité (IR1ci ; son code, IR1cf) | ses reçus (`<service>-<id>.json`) et son statut (`status.json`), signés de sa clé (`eregion_core/identity_receipts.py`) | la watch (IR1d : chaque écriture d'`identity` face à son reçu), la console (IR1ce : ce qu'est devenue une demande, sur la carte) |
| `runs/bot/` | le bot, et la CLI qu'il lance (`EREGION_RUNS_WRITER=bot`, FS1c) | `manual_actions.jsonl`, `queue/` (FS1b ; FS1i : aussi ses demandes de l'état local), `state/` (FS1i, #1770 : son battement, ce qu'il a posté, ses fils, ses messages ; hors de `~/.glorfindel`, qu'il monte en lecture seule) | la watch, la console (le fil, les levées) |
| `runs/annatar/` | Annatar | `*_signals.jsonl`, `<run_id>.json`, `exercises/`, `campaigns/<id>/`, `model_spend/<jour>.jsonl` (PRT3b : les appels de son planificateur, une ligne chacun, que la watch compte dans l'enveloppe des exercices seule) | la watch, le bot (le moment d'un restore), la console |
| `runs/gothmog/` | Gothmog | `*_signals.jsonl`, `<run_id>.json`, `exercises/` | la watch, la console |
| `runs/orodruin/` | les injecteurs sur l'hôte d'Orodruin et son lanceur ; le drill de la semaine (DRL1a) | `audit.jsonl`, `requests/` (statuts, registre, verrou), `.watch_seen.json` (SEC19 : le plus haut compteur de battement vu par clé, contre un rejeu), `drills/played.jsonl` (le registre des occurrences jouées, lu et écrit sous le verrou), `drill.json` (le pouls du drill, réécrit à chaque occurrence) | — |
| `runs/verdicts/` | la watch, sans canal retour du stockage (le canal local des verdicts) | `heartbeat.json` (`at`, `since`, `windows`, `perimeter`), `detections/<run_id>/<n>.json` (`run_id`, `technique`, `verdict`, `detected_at`, `rule`, `latency_s`, `target` — rien d'autre) | Annatar, Gothmog |

Le rouge ne monte ni `runs/glorfindel/` ni `runs/console/` : il ne lit plus le raisonnement de la
watch. Sa détection se mesure par le canal retour du stockage (`eregion_core/watch_channel.py`) ;
sans lui, par le canal local des verdicts, `runs/verdicts/`, en lecture seule — le verdict de ses
runs, rien d'autre (`LocalVerdicts`, `local_detections`) ; sans aucun des deux, elle est inconnue.
Il n'existe pas sur Orodruin, où le canal du stockage suffit (`make orodruin-push` migre avec
`--orodruin`).

Un lecteur ne cherche un fichier que dans le répertoire de son écrivain : un signal dans
`runs/annatar/`, un cycle dans `runs/glorfindel/`, un geste dans `runs/console/` ou `runs/bot/` (FS1c), une fenêtre dans
`exercises/` d'Annatar, de Gothmog ou de la watch, un rapport dans le répertoire d'un injecteur (qui
doit le nommer) ou de la watch. Ce qui est ailleurs — l'ancienne disposition, un fichier d'un autre
écrivain dans un répertoire — n'est jamais lu, et dit une fois (`runs_layout.survey`).

Montages après SEC18 (`tests/unit/test_runs_mounts.py` les tient) :

| Où | Service | En écriture | En lecture seule |
|---|---|---|---|
| compose (poste, Imladris, une équipe) | `watch` | `glorfindel`, `verdicts` | `annatar`, `gothmog`, `console`, `bot` |
| compose | `war-room` (la console) | `console` | `glorfindel`, `annatar`, `gothmog`, `bot` (FS1c) |
| compose | `bot` | `bot` (FS1c : plus `console`) | `annatar`, `glorfindel/queue`, `glorfindel/network` (SEC2b) |
| compose | `annatar` | `annatar`, `orodruin` | `verdicts` |
| compose | `gothmog` | `gothmog`, `orodruin` | `verdicts` |
| compose | `identity` (IR1ci, profil `identity`) | `identity` | `console/identity` |
| Makefile `ANNATAR_VOLS` | Annatar à la main | `annatar`, `orodruin` | `verdicts` |
| Makefile `GLORFINDEL_VOLS` | Glorfindel à la main (la watch, la CLI) | `glorfindel`, `console`, `verdicts` | `annatar`, `gothmog` |
| Orodruin `ORO_RUN` | Annatar | `annatar`, `orodruin` | — |
| Orodruin `ORO_RUN_GOTHMOG` | Gothmog | `gothmog`, `orodruin` | — |
| Orodruin `ORO_RUN_CONTRACT` | le contrat (`orodruin-check`) | `orodruin` | — |
| Orodruin `ORO_RUN_DETONATOR` | les sous-processus Stratus (bac à sable, R2c sidecar) | la boîte du run, `~/.eregion-ipc/run.*` (IPC1, hors de `~/runs`) | l'assertion fédérée (jamais un montage de run d'Orodruin) |
| Orodruin `ORO_RUN_ENGINE` | le moteur Stratus (bridge, R2c sidecar) | `annatar`, `orodruin`, la boîte du run (`~/.eregion-ipc/run.*`) | l'assertion, la preuve sandbox |
| Orodruin `ORO_RUN_REQUEST` | le lanceur d'une demande (il lance les deux) | `annatar`, `gothmog`, `orodruin` | — |
| Orodruin `ORO_MIGRATE` | la migration, une fois, à `orodruin-push` | `~/runs` entier | — |
| Imladris (`deploy.sh` → compose) | `watch`, `war-room`, `bot` | comme le compose | comme le compose |

La migration de l'ancienne disposition, son choix et sa raison, et le redéploiement dans l'ordre
(poste, Imladris, Orodruin) : [`operations.md`](operations.md), « `runs/` : un répertoire par écrivain ».

### Ce que le rouge monte en écriture (SEC20)

_SEC20 (#467), 03/11. **Le rouge n'écrit jamais ce que l'opérateur exécute** : un conteneur
d'injecteur (Annatar, Gothmog) ne monte en écriture aucun répertoire de code, de scripts ou de
configuration que l'opérateur, la watch ou un `make` lance ensuite, ni ce qui en contient un (le
dépôt entier, le `HOME` entier). `tests/unit/test_red_mounts.py` tient cette carte : il lit le
compose et chaque lancement de l'image des injecteurs dans le Makefile (`docker run`, `docker
create`, `docker container …`), du poste et d'Orodruin, et refuse ce qu'il ne saurait lire — une
variable d'un tel lancement définie deux fois ou complétée par `+=`, un lancement dont l'image ne
s'écrit pas en clair, un `docker compose … run` qui ajoute un montage._

**Le lecteur refuse ce qu'il ne sait pas lire** (SEC20b, #494, 04/11). Les options d'un lancement
se lisent comme docker les lit, jusqu'à son image : un montage sous toutes ses formes (`-v x`,
`-v=x`, `-vx`, dans un groupe d'options courtes comme `-itv x`, `--volume`, `--volume=`, `--mount`).
Il refuse :

- **dans les options d'un lancement**, toute référence qu'il laisse non développée, hors de
  `$(HOME)`, `$(PWD)` et `$$HOME` : une variable d'un `define` ou d'un fichier inclus,
  `$(shell …)`, une variable du shell. Ce que make ou le shell en ferait, un montage parmi d'autres,
  ne se verrait pas. Il refuse aussi un mot qui n'est pas du texte simple, une option qu'il ne
  connaît pas (il ne saurait pas quel mot est l'image), `--volumes-from` (les montages d'un autre
  conteneur), un `--mount` dont il ne lit pas une clé, et un lancement derrière les options propres
  de docker. Une continuation de recette se lit comme le shell la lit, sans rien entre les deux
  lignes ; un commentaire continué sur la ligne suivante est refusé (le shell exécute ce qui suit) ;
- **ce qu'un lancement rouge ne reçoit jamais**, refusé par son nom et non plus comme une option
  inconnue : `--privileged`, `--device`, `--cap-add`, `--pid`, `--userns`, `--ipc` ou `--network`
  sur l'hôte (ou un autre conteneur), `--uts host`, une `--security-opt` autre que
  `no-new-privileges:true`. Aucune n'est dans la table des options lues ;
- **dans le Makefile**, `include`, `-include`, `sinclude`, `define`, `undefine` et `$(eval …)` ;
  `SHELL`, `.SHELLFLAGS`, `.ONESHELL` et `load`, qui changent la manière dont make lance une recette. Ils
  sont refusés plutôt que lus : les lire ferait de ce test un second make (son chemin de recherche,
  un fichier manquant qu'une règle reconstruit, l'ordre d'une évaluation), et le Makefile n'en a
  besoin d'aucun. De même, un `$(MAKE)` de recette à qui l'on nomme un autre makefile ou un autre
  répertoire (`-f`, `-C`) ;
- **côté compose**, un lancement de recette (`run`, `up`, `create`, `start`, `restart`, `watch`) à
  qui l'on nomme un autre fichier (`-f`, `--file`, `--project-directory`, `COMPOSE_FILE`), et, à
  côté de `docker-compose.yml`, tout fichier que compose prendrait à sa place ou fusionnerait seul :
  `compose.yaml`, `compose.yml`, `docker-compose.yaml`, et leurs `*.override.*`. Le compose
  n'inclut aucun autre fichier (`include`), aucun service n'en étend un autre (`extends`) ni ne
  prend les montages d'un autre (`volumes_from`), et chaque image s'écrit en clair.

Le Makefile actuel ne donne aucun refus. Chaque forme a sa sonde dans le test, et chaque cas son
mutant (M3490–M3497, M3525–M3529, M3535–M3536) ; aucun n'était vu par le lecteur de SEC20, hors de
`--volumes-from` (M3528), déjà refusé.

**L'historique avec l'image root de repli** (`UID=0`, une image construite sans les build-args de
`make build`). Bash ajoute à l'historique de même et ne le tronque pas, mais pas pour la même raison.
Sa troncature écrit un fichier voisin, puis le renomme sur l'historique. Avec l'image de
l'opérateur, le conteneur ne peut créer ce voisin : `/root/.annatar` est le point de montage que
docker crée, à root. Avec l'image root, il le crée, dans la couche du conteneur, jamais sur l'hôte ;
le renommage sur un fichier monté échoue (`EBUSY`, un point de montage), et bash efface alors le
voisin — lu dans son code, non mesuré.
Dans les deux cas, une session de plus de `HISTSIZE` commandes réécrit l'historique entier par ce
même voisin : elle n'est pas gardée. Le fichier reste à l'opérateur, qui l'a créé
(`ANNATAR_SHELL_FILES`). Mesuré sans conteneur, bash 5.2 : un répertoire qui refuse le voisin donne
un historique ajouté, jamais tronqué. Le renommage refusé sur un point de montage est une règle du
noyau, non mesurée ici (aucun conteneur).

| Où | Conteneur | En écriture | Ce qu'il y écrit |
|---|---|---|---|
| compose | `annatar` | `runs/annatar`, `runs/orodruin` | ses signaux, ses rapports, ses fenêtres, ses campagnes ; le journal avant chaque appel, le verrou « un run à la fois » |
| compose | `gothmog` | `runs/gothmog`, `runs/orodruin` | de même, pour une panne |
| Makefile `DOCKER_ANNATAR` (`annatar-run`, `annatar-dry-run`) | Annatar | `runs/annatar`, `runs/orodruin` | comme le compose |
| Makefile `annatar-shell` | Annatar, un shell | `runs/annatar`, `runs/orodruin`, `~/.annatar/.bash_history` | et l'historique du shell, ce seul fichier, jamais `~/.annatar` ; son `.bashrc`, qu'il lance, en lecture seule |
| Makefile `annatar-validate`, `annatar-list` | Annatar | rien | — |
| Orodruin `ORO_RUN`, `ORO_RUN_GOTHMOG`, `ORO_RUN_CONTRACT`, `ORO_RUN_REQUEST` | les injecteurs, le contrat, le lanceur d'une demande | leurs répertoires de `~/runs` (le tableau ci-dessus) | ce que SEC18 dit ; `~/requests`, ce que juge le lanceur, en lecture seule |
| Orodruin `ORO_RUN_DETONATOR`, `ORO_RUN_ENGINE` (R2c sidecar) | le détonateur (bac à sable), le moteur (bridge) | le détonateur : la boîte du run seule (`~/.eregion-ipc/run.*`, 700, une par run, retirée à la sortie, IPC1) ; le moteur : `~/runs/annatar`, `~/runs/orodruin`, et la boîte | le canal IPC (fichiers requête/réponse) ; l'assertion fédérée et la preuve sandbox en lecture seule ; aucun montage de run d'Orodruin dans le détonateur |
| Orodruin `ORO_MIGRATE` | la migration, une fois | `~/runs` entier | des données seulement, rien qu'on exécute |
| Orodruin `ORO_CHECK_RUN` (`orodruin-push`, OI2) | l'image reçue, lancée une fois sans réseau avant son tag | rien | — (aucun montage) |

Ce qui ne s'écrit plus : `scripts/` et `annatar/scenarios/` (le compose et `ANNATAR_VOLS`, et
`annatar-validate`, `annatar-list` pour les scénarios) passent en lecture seule. Annatar lit les
scripts de `scripts/vm/` et les envoie à sa cible par Run Command ; il lit ses scénarios ; il
n'écrit ni les uns ni les autres. Le montage reste pour qu'une modification locale serve sans
reconstruire l'image, qui les porte aussi. `~/.annatar` sort du compose : la CLI d'Annatar n'y
écrit rien, et son `.bashrc` est ce que lance `make annatar-shell` ; ce shell n'en monte que le
`.bashrc`, en lecture seule, et l'historique, où il pose `HISTFILE`. Un script qui écrit,
`setup_testdata.sh` (T1486), écrit sur la VM cible (`/mnt/testdata`), par Run Command : jamais sur
l'hôte, jamais un endroit qu'on exécute. Les scénarios d'une campagne générée s'écrivent dans
`runs/annatar/campaigns/<id>/scenarios/` : des données que seul Annatar lit, et qui ne nomment que
des scripts du catalogue, épinglés par leur empreinte (SEC14, V-19). Les `docker run` d'Orodruin
ne changent pas : ils ne montaient déjà ni scripts, ni code.

## Les lecteurs bornés (SEC-M, #1990)

Un fichier d'état qu'un autre service peut écrire — ou remplacer — se lit comme un fichier de `runs/`,
par le même lecteur, `eregion_core/channel_reader.py` (`read_file`, `read_text`, `read_json`,
`open_regular`) : un fichier ordinaire seulement, jamais à travers un lien, sans jamais attendre un
tube, et au plus le plafond que son lecteur nomme. Un fichier plus gros est refusé, jamais coupé et lu
comme s'il était entier. Un refus se dit — une fois au journal, ou « illisible » là où il se montre —,
jamais un plantage ni une attente.

| Fichier | Lecteur | Plafond | Refusé |
|---|---|---|---|
| `~/.glorfindel/escalations.jsonl` (les cartes) | `glorfindel/escalations.py`, `analysis/containment.py` | `CARDS_BYTES`, 64 Mio | aucune carte lue, dit au journal ; la console le dit (`escalations_unreadable`, « cards unreadable » sur le nœud de Glorfindel) ; le balayage des orphelines et le dossier le lisent « pas en entier ». Un tube ou un lien à sa place est remplacé à la prochaine carte, jamais écrit à travers ; un fichier ordinaire trop gros n'est jamais réécrit (`StoreUnreadable` à l'écrivain), il attend un humain |
| `~/.glorfindel/vm_notices.jsonl` (les avis) | `glorfindel/vm_notices.py` | `NOTICES_BYTES`, 4 Mio | aucun avis lu, dit une fois ; le prochain avis réécrit le magasin (un avis déjà dit peut l'être de nouveau) |
| `~/.glorfindel/watch_heartbeat` (lu par la console) | `eregion_console/api.py` (`_heartbeat`) | `watch_gate.BEAT_BYTES`, 64 Kio | la watch dite `unknown`, et pourquoi (`why`) |
| `~/.glorfindel/model_budget.json` (lu par la console) | `eregion_console/config_state.py` | `DOC_BYTES`, 1 Mio | le budget dit « unknown » |
| `runs/console/state/restore_*.json` | `eregion_console/api.py` (`_read_doc`) | `DOC_BYTES`, 1 Mio | aucun restore en cours, aucun échec |
| le journal d'Orodruin (`audit.jsonl`) et son registre des demandes jouées | `eregion_core/exercise_runner.py` | `JOURNAL_BYTES`, 32 Mio | le journal : plus aucun appel (le plafond de la demande atteint, dit) ; le registre : la demande n'est pas jouée |
| les fenêtres et rapports d'un fil, une demande | `eregion_core/exercise_runner.py`, `eregion_core/exercise_request.py` | `DOC_BYTES` ; `MAX_BYTES` | la fenêtre passée ; la demande refusée, « unreadable » |
| les compteurs vus du battement signé | `eregion_core/watch_key.py` | `DOC_BYTES` | relu vide, remplacé par ce qui vient d'être lu |
| les journaux de dépense du modèle | `eregion_core/model_spend.py` (`Tail`) | `READ_MAX` par lecture | rien lu de ce fichier ; un lien n'est jamais suivi |
| le triage d'une campagne, une couche de règles | `analysis/triage.py` | `FILE_BYTES`, 16 Mio | « illisible », rien d'écrit |
| un ancien index ChromaDB (sa copie) | `analysis/index_import.py` | `COPY_BYTES`, 2 Gio par fichier | rien n'est importé, sortie 2 |

**Les gardes qui échouent fermées** (SEC-M r2) : pour un lecteur ordinaire, un magasin des cartes
refusé ne tient aucune carte. Pour une garde, ce serait ouvrir : elle lit en strict
(`escalations.pending(strict=True)`, qui lève `StoreUnreadable`). La porte d'une levée
(`glorfindel/lift_door.py`, `state` et `read_once`) se lit alors « unreadable », jamais « not read » : une
levée n'est jamais en un clic. Le témoin du disjoncteur (`glorfindel/action_breaker.py`, `_witnessed`) : son
fichier absent et le magasin refusé, il reste tenu (`Unreadable`), jamais remis à neuf. `card_of` dit la
raison du refus, jamais « no card ». Le premier démarrage du registre des cartes de la watch
(`glorfindel/own_cards.py`) n'adopte rien d'un magasin refusé et n'écrit pas le registre ; l'adoption
attend : à la prochaine carte que la watch écrit, une fois le magasin relu, ses cartes sont adoptées avant
que le registre soit écrit (sinon au démarrage suivant). L'adoption passe avant la prochaine écriture du
registre, pas avant le dédoublonnage de cette première carte : réparé sans arrêter la watch, la première
carte après la réparation peut s'écrire à côté d'une ancienne carte de la watch au lieu de s'y replier —
une carte de plus, le côté sûr (jamais une décision dans la carte d'une autre main). Depuis SEC-M r3, lisent aussi en strict, et refusé ne
concluent rien : le retrait des demandes d'identité d'une carte close (`eregion_console/identity_requests.py`,
`settle` : aucune demande retirée, ni l'approbation de l'opérateur à côté) ; la posture
(`glorfindel/posture.py` : un écart dont la carte attend n'est jamais noté `acknowledged`, rien d'écrit,
redemandé au passage suivant) ; la note d'échec d'un restore (`_note_restore_failure` : rien de purgé) ;
le confinement à la main de la CLI (`gestures.direct_refusal` : refusé, une carte seulement ancrée sur la
VM ne peut être écartée, AL1 ; le refus nomme la réparation, ci-dessous). Limite connue : le refus de
périmètre (`approval.in_perimeter`, qui lit le magasin sans le mode strict) passe avant ; une VM connue
seulement par une carte en attente, le magasin refusé, est refusée comme « outside the watch perimeter »
plutôt que « cards cannot be read ». Refusée dans les deux cas, rien n'est fait ; seule la raison dite
diffère.

**Un tube ou un lien à la place du magasin** ne tient aucune carte : le retirer
(`ls -l ~/.glorfindel/escalations.jsonl` pour voir ce qu'il est, puis `rm` : un lien retiré, sa cible reste).
La prochaine carte le remplacerait de toute façon, mais tant qu'il est là le confinement à la main par la
CLI est refusé. Sur Imladris, sur la VM (`make imladris-ssh`).

**Le magasin au plafond (64 Mio)** : aucune rotation automatique (un lot de suivi). Au plafond, chaque
nouvelle carte lève `StoreUnreadable`, au journal seulement ; aucune approbation n'est possible.
Le geste, d'un humain. Sur le poste, dans son shell ; sur Imladris, l'étape 1 depuis le poste, les
étapes 2 et 3 **sur la VM** (`make imladris-ssh`), où vit le `~/.glorfindel` que voient les conteneurs :

1. arrêter la watch, la console et le bot (`make glorfindel-stop` ; sur Imladris, `make imladris-stop`) ;
2. mettre le magasin de côté, tel quel :
   `cp -p ~/.glorfindel/escalations.jsonl ~/.glorfindel/escalations.$(date -u +%Y%m%d).jsonl.archive` ;
3. réécrire le magasin avec les cartes en attente et celles des `DAYS` derniers jours (30). Les cartes
   en attente, à juger et du rapport d'observation restent ; la fenêtre de `to-judge` est de 7 jours.
   Le script dit la taille obtenue :
   ```
   DAYS=30 PENDING_DAYS= python3 - <<'PY'
   import json, os, pathlib, datetime as dt
   p = pathlib.Path.home() / ".glorfindel" / "escalations.jsonl"
   now = dt.datetime.now(dt.timezone.utc)
   since = (now - dt.timedelta(days=int(os.environ["DAYS"]))).isoformat()
   days = os.environ.get("PENDING_DAYS") or ""
   pending_since = (now - dt.timedelta(days=int(days))).isoformat() if days else ""
   keep = []
   for line in p.read_bytes().splitlines():
       try:
           e = json.loads(line)
       except ValueError:
           continue
       if str(e.get("status") or "pending") == "pending":
           kept = str(e.get("timestamp") or "") >= pending_since
       else:
           kept = str(e.get("resolved_at") or e.get("timestamp") or "") >= since
       if kept:
           keep.append(line)
   tmp = p.with_suffix(".tmp")
   tmp.write_bytes(b"\n".join(keep) + b"\n")
   os.chmod(tmp, 0o600)
   os.replace(tmp, p)
   size = p.stat().st_size
   print(f"{len(keep)} cards kept, {size} bytes:", "under the ceiling" if size < 64 << 20 else "STILL OVER 64 MiB")
   PY
   ```
   **Encore au-dessus de 64 Mio** : les cartes en attente remplissent elles-mêmes le magasin. Relancer
   d'abord avec `DAYS=7` (les cartes closes de la semaine seules). Si ce n'est pas assez, c'est un flot
   de cartes — une règle qui se déclenche sur tout, une boucle — à comprendre avant de relancer la
   watch : relancer avec `PENDING_DAYS=7`, seules les cartes en attente des 7 derniers jours restent.
   Les autres ne sont pas perdues : elles sont dans l'archive de l'étape 2, lisibles à la main
   (`grep '"status": "pending"'`), jamais rejouées. Le dire au projet (une issue) ;
4. relancer : sur le poste, `make glorfindel-start` ; sur Imladris, sur la VM (la session `make imladris-ssh`
   des étapes 2 et 3), `cd eregion && docker compose start`, ce que `make imladris-stop` a arrêté ; ou,
   depuis le poste, `make imladris-start REF=<la release en service>`, qui la redéploie. Une règle orpheline
   dont la carte est partie de l'archive est redite une fois (ISO29).

**La console lit hors de sa boucle** : `/api/state`, `/api/watch/status` et `/api/config` lisent dans
un fil (`asyncio.to_thread`). Les routes qui lisent les cartes (`/api/to-judge`, le rapport d'observation,
une campagne) aussi. Depuis SEC-M r2, s'y ajoutent les routes d'action et de restore : le nom d'une VM
résolu (`_find_resource_id` : isolations, blocages, cartes, découverte), la carte d'un restore
(`_restore_refusal`), le plan d'un restore, une tâche (`/api/jobs/{vm}`), `/api/lift/{vm}`, l'audit d'une
VM, la découverte, les règles proposées, le seuil appris et la base de l'enquête. Depuis SEC-M r3 : le
refus d'une approbation en un clic (`/api/action/approve`, `_approval_refusal` : le restore de la carte, la
porte d'une levée), les bornes d'un restore à côté du champ (`restore_window.said`), le début et la fin
d'un restore lancé par la console (son suivi, sa note d'échec, `_bg_restore`) et les cibles des pannes du
plan de Dagorlad (`_fault_targets`). Un fichier lent, ou un tube, ne bloque plus les autres routes.

**Encore lus sur la boucle** (relevé du 11/12, suivi à toute profondeur d'appel) : la configuration de
l'opérateur (`glorfindel-config.yaml`, par `resolve_backup_vault` et `load_glorfindel_config`, et les
règles, par `load_config` : `/api/action/snapshot`, `/api/audit`, `/api/backups`) ; le catalogue du dépôt
(`Board`, `load_catalog`) ; une demande d'Orodruin (`exercise_request.load`, bornée et sans attente) ; le
jeton de la console (`~/.eregion/console/token`, quand il ne vient pas de l'environnement) : un `stat` à
chaque requête et à chaque tour du flux, relu seulement quand il change. Des `stat` seuls : la règle de
base (`/api/audit`), le manifeste d'une campagne (`/api/campaigns/{id}`) ; et la version, une fois par
processus (`git rev-parse`, 3 s au plus).

**Pas encore bornés** : ils sont lus par `read_text` ou `open`, sans plafond, à travers un lien.

- Ceux que la console lit, hors de sa boucle : un tube y retient un fil, plus ses routes. Ce sont les
  isolations et les blocages (`glorfindel/response/state.py`, `state_files.py`), la découverte
  (`discovery.py`), la posture (`posture.py`), les tâches (`jobs.py`), le disjoncteur (`action_breaker.py`,
  `load`, par `config_state.breaker`), les exceptions de la porte (`gate_exceptions.py`, par
  `config_state.gate`), les reprises (`recovery_watch.py`, `_load`, par `lift_view.read_once`), les levées
  tenues (`lift_holds.py`), les probations (`probation.py`), l'état des règles (`detection_rules.py`,
  `_load_status`) et les règles proposées (`proposed_rules.py`).
- Ceux de la watch seule, dans son propre répertoire : le registre de ses cartes (`own_cards.py`) et ses
  propositions signées (`escalations.py`, `_signed_read`).
- Le reste de `glorfindel/` (`grep -rn 'read_text(\|read_bytes(\|json.load(' glorfindel/`).
