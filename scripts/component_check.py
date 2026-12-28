"""D1 — each component runs alone: a technical separation, proved in CI.

Glorfindel is the product and always present (docs/design/console.md, §2); the profiles are
combinations of it with Annatar and Gothmog (docs/profils/). That a profile combines them does
not mean their code is tangled: Glorfindel, Annatar and Gothmog are each developed and tested
apart, over the shared core (eregion_core/) alone. This script proves it — the other
components are made ABSENT from the interpreter (an import of them fails as for a package
that is not installed), and so are the dependencies the component's extra does not bring:

    python scripts/component_check.py annatar              # its tests, the others absent
    python scripts/component_check.py annatar --imports    # every module of it imports alone
    python scripts/component_check.py --list               # which test file belongs where

The CI runs both for each component (.github/workflows/components.yml);
tests/unit/test_components.py runs the imports check and keeps the lists below true: every
test file has one home, every bridge still crosses.

Locally, in a worktree too: the repository this file lives in is put first on sys.path, so
the editable install (which may point at another checkout) is never what gets tested.

Known limits:
- the mutation harness's guard (scripts/mutation_check.py, unmeasurable) may raise wrongly on a
  `FAILED … - ModuleNotFoundError…` line cut at 80 columns outside CI (node id ≤ 31 chars; none today);
- allowed() accepts any package a module of BRIDGES imports, not only the one its bridge is for.
"""
from __future__ import annotations

import argparse
import ast
import importlib
import importlib.abc
import pkgutil
import sys
from dataclasses import dataclass
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent

FIRST_PARTY = ("eregion_core", "glorfindel", "annatar", "gothmog", "eregion_console", "analysis")

# The dependencies of Glorfindel's and the console's extras (pyproject.toml) that an injector's
# extra does not bring: absent when Annatar or Gothmog runs alone. requests is not among
# them — azure-core brings it to every component. tests/unit/test_components.py checks each
# one against pyproject.toml.
GLORFINDEL_ONLY_DEPS = ("langgraph", "chromadb", "anthropic", "discord", "fastapi", "uvicorn",
                        "azure.mgmt.recoveryservicesbackup")
CONSOLE_DEPS = ("fastapi", "uvicorn")


@dataclass(frozen=True)
class Component:
    own: tuple[str, ...]            # its packages; every other first-party package is absent
    absent_deps: tuple[str, ...]    # third-party modules its extra does not bring
    tests: tuple[str, ...]          # its test files (tests/unit/), run with the others absent

    def absent(self) -> tuple[str, ...]:
        return tuple(p for p in FIRST_PARTY if p not in self.own) + self.absent_deps


COMPONENTS: dict[str, Component] = {
    # The shared core: inscription, exercise windows, the channels, Orodruin's contract, the
    # signal contract, the gate before an injector acts (V1).
    "core": Component(
        own=("eregion_core",),
        absent_deps=GLORFINDEL_ONLY_DEPS + ("litellm",),
        tests=(
            "test_action_queue.py", "test_identity_operator.py", "test_operator_key.py", "test_exercise_channel.py", "test_exercise_plan.py", "test_exercise_request.py", "test_exercise_runner.py", "test_injector_channels.py", "test_channel_bounds.py", "test_llm_call.py", "test_models.py",
            "test_run_report.py", "test_runs_layout.py", "test_drill.py", "test_drill_proposal.py",
            "test_scheduled_drill.py", "test_model_spend.py", "test_identity_queue.py", "test_next_link.py", "test_log_query.py",
            "test_core_terminal.py",
        ),
    ),
    # Glorfindel — the watch, the graph, the response, its providers. The console
    # (eregion_console/) is its face, tested with it in the full suite.
    "glorfindel": Component(
        own=("glorfindel", "eregion_core"),
        absent_deps=CONSOLE_DEPS,
        tests=(
            "test_actions_split.py", "test_watch_loop.py", "test_agent_nodes.py", "test_audit.py", "test_aws_adapter.py",
            "test_bot.py", "test_bot_masking.py", "test_bot_watch_thread.py", "test_chat_escaping.py", "test_cli.py", "test_cli_masking.py", "test_config.py", "test_config_edit.py", "test_config_assets.py", "test_priority_boundary.py", "test_priority_losses.py", "test_detection_authoring.py", "test_rule_proposal_tool_frozen.py",
            "test_detection_rules.py", "test_detection_reliability.py", "test_detection_reliability_coverage.py", "test_detection_reliability_review.py", "test_detection_reliability_shapes.py", "test_detection_reliability_results.py", "test_detection_reliability_sources.py", "test_detection_reliability_uncovered.py", "test_detection_reliability_whole.py", "test_detectors.py", "test_discovery.py", "test_entries_calls.py",
            "test_auditd.py", "test_bench_routine.py", "test_bench_auditd_routine.py", "test_canary_exclusion.py", "test_canary_signin.py", "test_correlation.py", "test_corroboration.py", "test_corroboration_address.py", "test_corroboration_wait.py", "test_flow_blobs.py", "test_decision_queue.py", "test_decision_queue_paths.py", "test_undecided_card.py", "test_model_budget.py", "test_gate_exceptions.py", "test_enquiry_catalog.py", "test_enquiry_knowledge.py", "test_enquiry_loop.py", "test_enquiry_memory.py", "test_enquiry_reads.py", "test_enquiry_production.py", "test_series_by_peak.py", "test_reads_nearest_signal.py", "test_grave_no_precedent.py", "test_capture_enquete.py", "test_process_io.py", "test_auditd_write.py", "test_expected_sudo.py", "test_audit_hint.py", "test_forged_logs.py", "test_client_network.py", "test_client_sites.py", "test_client_sites_said.py", "test_client_sites_by_type.py", "test_exposed_zone.py", "test_lateral.py", "test_internet_blocks.py", "test_internet_lift_held.py", "test_internet_lift_kept.py", "test_exposed_lift_kept.py",
            "test_glorfindel.py", "test_identity_cards.py", "test_identity_contract.py", "test_identity_tenant.py", "test_identity_plan.py", "test_dir_tenant_card.py", "test_identity_queue_watch.py", "test_identity_executor.py", "test_restore_code.py", "test_restore_code_enrol.py", "test_bot_identity.py", "test_dir_reader.py", "test_token_region.py", "test_watch_graph_rights.py",
            "test_invariant_hold.py", "test_invariant_journal.py", "test_invariant_regressions.py", "test_invariant_regressions_aws.py", "test_invariants.py", "test_fake_azure_flows.py",
            "test_invariants_aws.py", "test_invariants_grouped.py",
            "test_harness_candidates.py", "test_harness_enquete.py", "test_harness_meter.py", "test_harness_precedents.py", "test_jobs.py", "test_llm_smoke.py", "test_locks.py", "test_memory_age.py", "test_memory_keys.py", "test_memory_verdicts.py", "test_memory_replay.py", "test_orphan_sweep.py", "test_orphan_said_again.py", "test_orphan_busy_pass.py", "test_orphan_replaced_busy.py", "test_dormant_isolation.py", "test_posture.py", "test_proposed_rules.py", "test_readiness.py",
            "test_promotion_guard.py", "test_reassert.py", "test_recovery_watch.py", "test_recovery_lift_tie.py", "test_recovery_rejudge.py", "test_incident_start.py", "test_incident_bound.py", "test_drain_follow.py", "test_block_cut.py", "test_fake_sessions.py", "test_drain_closure.py", "test_judge_card.py", "test_proposed_verdict_bot.py", "test_bot_fallback.py", "test_state_read_only.py", "test_outside_markup.py", "test_webhook_unwaited.py", "test_notify_bounded.py", "test_isolation_ttl.py", "test_reassert_reread.py", "test_quarantine_unowned_said.py", "test_reassert_status.py", "test_reassert_verified.py", "test_strict_denies.py", "test_strict_denies_review.py", "test_service_tags.py", "test_fallback_said.py", "test_isolation_shared_nsg.py", "test_release_away.py", "test_release_bare_nic.py", "test_quarantine_never_an_original.py", "test_perimeter_behind_a_group.py", "test_release_left_nsg.py", "test_release_regional_quarantine.py", "test_verify_regional_quarantine.py", "test_reset_verify_by_rules.py", "test_lift_resumed.py", "test_lift_says_kept.py", "test_gone_rules_taken_off.py", "test_reset_left_quarantine.py", "test_restore_points.py", "test_restore_console.py", "test_root_floor.py", "test_rule_layers.py", "test_dedicated_backend.py", "test_rule_routing.py", "test_rule_routing_brackets.py", "test_rules_check.py", "test_runs_channel.py", "test_tui_actions.py", "test_tui_masking.py", "test_turned_names.py", "test_unexpected_decision.py", "test_unreadable_state.py", "test_forensic_signal_source.py", "test_forensic_withheld.py", "test_quarantine_layout.py", "test_drain_scope.py",
            "test_reassert_gone.py", "test_gone_vm_release.py", "test_gone_vm_no_probation.py", "test_gone_vm_recreated.py", "test_gone_vm_crossreview.py", "test_reassert_promise.py", "test_reassert_protected.py", "test_model_budget_share.py", "test_model_budget_full_day.py", "test_model_budget_grave_share.py", "test_model_price.py", "test_enquiry_service.py", "test_perimeter_home.py", "test_perimeter_precedence.py", "test_perimeter_said_true.py",
            "test_door_facts.py", "test_door_rewritten_rule.py", "test_lift.py", "test_lift_door.py", "test_probation_ports.py", "test_probation_displaced.py", "test_probation_decision.py", "test_probation_end.py", "test_rule_probation.py", "test_invariants_lift.py", "test_invariants_probation.py", "test_vm_command.py", "test_cli_contain.py", "test_public_ips.py", "test_audit_no_nsg.py",
            "test_full_id_keys.py", "test_wide_marks.py", "test_block_ipv6.py", "test_ipv6_zone.py", "test_grouped_block.py", "test_grouped_lift.py", "test_grouped_guards.py", "test_grouped_migrate.py", "test_grouped_form_only.py", "test_perimeter_list.py", "test_sdk_contracts.py", "test_sdk_mgmt_contracts.py", "test_signin_credential.py",
            "test_older_names_mates.py", "test_unblock_unplaced_older.py", "test_landed_rule.py",
        ),
    ),
    # Annatar — its executors, engines (Atomic Red Team), campaigns, signals.
    "annatar": Component(
        own=("annatar", "eregion_core"),
        absent_deps=GLORFINDEL_ONLY_DEPS,
        tests=(
            "test_annatar_atomic.py", "test_annatar_stratus.py", "test_stratus_hardening.py",
            "test_annatar_stratus_detection.py", "test_annatar_stratus_output.py",
            "test_stratus_build.py", "test_stratus_sbom.py",
            "test_annatar_cli.py",
            "test_annatar_detection.py", "test_annatar_console.py",
            "test_annatar_run_exit.py", "test_annatar_wire.py", "test_campaign_channel.py", "test_campaign_declared.py",
            "test_campaign_manifest.py",
            "test_campaign_planner.py", "test_campaign_runner.py", "test_campaign_synthesizer.py", "test_campaign_drill.py",
            "test_engine.py", "test_identity_inscription.py", "test_user_inscription.py", "test_injector_guards.py", "test_inscription.py", "test_orodruin.py", "test_stratus_contract.py", "test_parser.py",
            "test_signals.py", "test_annatar_collector_sdk.py",
        ),
    ),
    # Gothmog — declared faults, Chaos Studio first.
    "gothmog": Component(
        own=("gothmog", "eregion_core"),
        absent_deps=GLORFINDEL_ONLY_DEPS + ("litellm",),
        tests=("test_gothmog.py", "test_gothmog_noise.py", "test_gothmog_readiness.py"),
    ),
}

# Tests that cross components on purpose — the console over Glorfindel and the injectors'
# runs, the analysis AI over a campaign and Glorfindel's decisions, the gate seen from both
# sides, the host and the Makefile — and the repository-wide checks. The full suite runs them.
TOGETHER = (
    "test_action_proposal.py", "test_action_queue_async.py", "test_action_queue_watch.py", "test_queue_posture_read_only.py", "test_restore_executor.py", "test_restore_window.py", "test_activity_logs.py", "test_own_writes_lifted.py", "test_own_writes_sweep.py", "test_activity_operation_read.py", "test_card_target.py", "test_card_wrote.py", "test_own_run_command.py", "test_own_restore.py", "test_run_command_callers.py", "test_agents_discord.py", "test_analysis_rules_parity.py", "test_entra_detection.py", "test_who_injector.py", "test_engine_exercise.py", "test_engine_channel.py", "test_entra_msi.py", "test_entra_receipts.py", "test_rule_ceiling.py", "test_guards.py", "test_action_breaker.py", "test_rule_title.py", "test_analysis_separation.py",
    "test_analysis_index.py", "test_analysis_triage.py", "test_analysis_tools_frozen.py", "test_api.py", "test_campaign_changes.py", "test_campaign_replay.py", "test_campaign_report.py",
    "test_components.py", "test_proposed_commands.py", "test_console.py", "test_console_dagorlad.py", "test_dagorlad_contain_tiles.py", "test_console_shots.py", "test_console_shots_glorfindel.py", "test_docs_home.py", "test_console_dagorlad_request.py", "test_console_dagorlad_drills.py", "test_console_dagorlad_follow.py", "test_console_dagorlad_annatar.py", "test_console_blocks.py", "test_containment.py", "test_drain_containment.py", "test_drain_console.py", "test_forensic_card.py", "test_judge_console.py", "test_verdict_cause.py", "test_verdict_cause_console.py", "test_own_channel.py", "test_own_channel_sdk.py", "test_own_channel_slf2.py", "test_row_identity_sdk.py", "test_attribution_prime.py", "test_console_escaping.py", "test_same_address_kept.py", "test_console_exercises.py", "test_console_signed_detections.py", "test_console_feed_day.py", "test_console_identity_plan.py", "test_console_identity_verify.py", "test_console_identity_requests.py", "test_console_topology.py", "test_console_ips.py", "test_console_no_nsg.py", "test_console_phone_dagorlad.py", "test_console_phone_plan.py", "test_console_phone_verdicts.py", "test_console_judge_batch.py", "test_console_watch_cards.py", "test_console_rule_titles.py", "test_console_legend.py", "test_console_watched_tiles.py", "test_console_groups.py", "test_console_table.py", "test_console_sky.py", "test_console_sky_gestures.py", "test_console_sky_lines.py", "test_console_sky_sun.py", "test_console_sky_nsg.py", "test_console_sky_judged.py", "test_console_sky_labels.py", "test_console_sky_watch.py", "test_console_sky_reach.py", "test_console_sky_card.py", "test_console_sky_health.py", "test_console_sky_wires.py", "test_console_mode_ask.py", "test_lift_view.py", "test_lift_receipt_console.py", "test_lift_door_queue.py", "test_lift_door_config.py", "test_lift_door_held.py", "test_console_sky_sheet.py", "test_console_sky_lists.py", "test_console_sky_feed.py", "test_console_sky_views.py", "test_console_vm_card.py", "test_console_judge_card.py", "test_console_judge_group.py", "test_console_judge_who.py", "test_console_who_window.py", "test_console_judge_undecided.py", "test_skip.py", "test_console_guardrails.py", "test_status_budget.py", "test_console_batch_result.py", "test_console_vault_sat.py", "test_console_heart.py", "test_console_watch_places.py", "test_console_oor.py", "test_console_priorities.py", "test_console_tile_ids.py", "test_console_phone.py", "test_console_vm_identity.py", "test_console_audit_band.py", "test_exclusion_visible.py", "test_relaxed_view.py", "test_config_queue.py", "test_state_queue.py", "test_profiles.py",
    "test_coverage.py", "test_catalog_ready.py", "test_fresh_proven.py", "test_enquiry_learning.py", "test_enquiry_learned_model.py", "test_learned_threshold.py", "test_threshold_hold.py",
    "test_restore_moment.py", "test_restore_time_zone.py", "test_credential_expiry.py", "test_pair_rotate.py", "test_console_rotate.py", "test_bench_preflight.py", "test_bench_report.py",
    "test_bench_run.py", "test_bench_restore.py", "test_restore_pair.py", "test_bench_snapshot.py", "test_mobile.py",
    "test_door_console.py", "test_dossier_console.py", "test_who_view.py", "test_undecided_view.py", "test_bench_lev2.py", "test_banc_retard.py",
    "test_signal_origin.py", "test_arm_urls.py", "test_sdk_capture.py", "test_sdk_anonymize_forms.py", "test_network_guard.py",
    "test_control_plane_incomplete.py", "test_control_plane_unreadable.py",
    "test_decision_stability.py", "test_decision_asked_again.py", "test_decision_refused.py", "test_decision_justification.py", "test_cycle_line.py", "test_dossier.py", "test_dossier_reads.py", "test_dossier_kql.py", "test_dossier_notice.py", "test_read_budget.py", "test_log_freshness.py", "test_entra_freshness.py", "test_subscription_names.py", "test_dependency_failures.py", "test_dependency_lock.py",
    "test_docs_budget.py", "test_file_sizes.py", "test_french_output.py", "test_manuel.py", "test_manuel_flow.py", "test_adoption.py", "test_repo_owner.py", "test_exercise.py", "test_exercise_e2e.py", "test_exercise_as_real.py", "test_held.py", "test_dagorlad_blind.py", "test_githooks.py", "test_exercise_guard.py", "test_bounded_reads.py", "test_state_readers_bounded.py", "test_exercise_accumulations.py", "test_exercise_remainders.py",
    "test_experiment_schema.py", "test_contracts.py", "test_vm3_pairs.py", "test_vm3b_suites.py", "test_fault_rate.py", "test_glorfindel_host.py", "test_restore_key_procedure.py", "test_host_config_assets.py", "test_host_console.py",
    "test_host_cd.py", "test_host_cd_install.py", "test_harness_probe.py", "test_harness_refresh.py", "test_host_ssh_owned.py", "test_host_deploy.py", "test_hosted_report.py", "test_indicators.py",
    "test_makefile_bench.py", "test_tf_ip.py", "test_operator_cidr.py", "test_image_cves.py", "test_makefile_campaign.py", "test_makefile_orodruin_run.py", "test_makefile_exercise.py", "test_makefile_secrets.py", "test_make_ignore.py", "test_bench_logs.py", "test_bench_auditd.py", "test_bench_audit_channel.py", "test_bench_identity.py", "test_bench_users.py", "test_bench_reader.py", "test_bench_flow_logs.py", "test_bench_perf_counters.py", "test_bench_nsg.py", "test_bench_ephemeral.py",
    "test_identity_executor_host.py", "test_identity_act.py", "test_host_notoken.py", "test_reader_identities.py",
    "test_notify_discord.py", "test_observation.py", "test_proposed_verdict.py", "test_orodruin_kill.py", "test_orodruin_kill_cancel.py", "test_orodruin_kill_bounds.py", "test_orodruin_kill_steps.py", "test_orodruin_word.py", "test_palantir.py",
    "test_drill_expectations.py", "test_drill_sigterm.py", "test_drill_ops.py", "test_drill_autostart.py", "test_drill_watch.py",
    "test_pip_audit_issues.py",
    "test_provider_boundary.py", "test_action_boundary.py", "test_provider_interface.py", "test_roadmap_discord.py", "test_discord_args.py",
    "test_repo_hermetic.py", "test_suite_priority.py", "test_chroma_model.py",
    "test_run_channel.py", "test_runs_mounts.py", "test_red_mounts.py", "test_local_verdicts.py", "test_state_writes.py", "test_watch_channel.py", "test_watch_gate.py", "test_watch_key.py", "test_signed_detections.py", "test_beat_covers.py",
    "test_workflows.py", "test_codeowners.py", "test_license.py", "test_readme.py", "test_image_check.py", "test_release.py", "test_release_contracts.py", "test_published_image.py",
    "test_host_ssh.py", "test_host_client_rules.py", "test_azure_roles.py", "test_stratus_guardrails.py", "test_stratus_guard.py", "test_dir_tenant_guardrails.py", "test_dir_tenant_identity.py", "test_orodruin_dir_cert.py", "test_identity_place.py", "test_identity_host.py", "test_token_point.py", "test_identity_map.py", "test_agent_token.py", "test_review_verdict.py", "test_night_guard.py", "test_night_unit.py", "test_nightly_invariants.py",
    "test_mutant_anchors.py", "test_mutation_shards.py", "test_mutant_timeout.py", "test_mutation_night.py", "test_control_floor.py", "test_hypothesis_seed.py", "test_invariant_watchdog.py", "test_invariant_budget.py", "test_doctor.py", "test_doc_anchors.py",
    "test_host_name.py", "test_home_sandbox.py", "test_store_guard.py", "test_sdk_names.py",
)

# Modules of a component that exist to meet another one: each is imported only by a command
# that needs the other component installed, never by the component's own path. The check
# skips them; tests/unit/test_components.py fails when one no longer crosses (the list only
# says the truth) — and a new crossing must be added here, with its reason, to pass.
BRIDGES = {
    "glorfindel.campaign_replay": "replays an Annatar campaign (its manifest) — "
                                  "`glorfindel replay-campaign`, with Annatar",
    # Not a component's module, but the watch loads it (IA0): on load, the report reads a
    # run's detections with Annatar's reader (annatar.runner.detection, the format's one
    # source). The report is about an Annatar campaign: without Annatar's package it is not
    # written, and the watch says so (CROSSINGS, glorfindel/watch/startup.py → analysis).
    "analysis.campaign_report": "the campaign report (IA0) reads a run's detections with "
                                "Annatar's reader — written where Annatar is installed",
}

# The other crossings: an import of another component INSIDE a function, by a command or a
# step that needs it, and that says so when it is missing. (file, package it reaches) → why.
# Any other import of another component, wherever it is, fails tests/unit/test_components.py.
# eregion_console and analysis are not components of their own here: the console is
# Glorfindel's face (with the injectors' pages), the analysis AI writes a campaign's report.
CROSSINGS = {
    ("glorfindel/cli.py", "eregion_console"): "`glorfindel war-room`, the former name of "
                                              "`eregion console`",
    ("glorfindel/drill_watch.py", "eregion_console"): "the proof of an occurrence of the drill of the "
                                                      "week is C1's (eregion_console.indicators."
                                                      "decision_of: detected, the watch's decision "
                                                      "attached), one rule for the tile and the drill "
                                                      "(DRL1b) — the console is in Imladris's image; "
                                                      "without it, a detected occurrence stays "
                                                      "unattached, then unknown, said",
    ("glorfindel/watch/startup.py", "analysis"): "the watch writes the report of the campaigns "
                                                 "Orodruin publishes (IA0) — never stops the watch. "
                                                 "The report needs Annatar's package (the bridge "
                                                 "analysis.campaign_report): on a Glorfindel without "
                                                 "Annatar, the watch (which imports it before the "
                                                 "thread) starts with the reports off, and "
                                                 "says so",
}
# The code these rules hold: (directory, its own packages). The analysis AI is no component the
# CI runs alone, but the watch loads it (IA0): what it reaches of another component is listed
# too. The console is not scanned: it is the face of them all.
SCANNED = {"eregion_core": ("eregion_core",), "glorfindel": ("glorfindel", "eregion_core"),
           "annatar": ("annatar", "eregion_core"), "gothmog": ("gothmog", "eregion_core"),
           "analysis": ("analysis", "eregion_core")}


def first_party_imports(source: str) -> list[tuple[int, str, bool]]:
    """(line, first-party package, at module level?) for each import of the source —
    ``import x``, ``from x import …``, and ``importlib.import_module("x…")`` with a literal."""
    tree = ast.parse(source)
    top = {id(n) for stmt in tree.body for n in ast.walk(stmt)
           if not isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}
    top |= {id(n) for stmt in tree.body if isinstance(stmt, ast.ClassDef) for n in stmt.body
            if isinstance(n, (ast.Import, ast.ImportFrom))}
    found = []
    for node in ast.walk(tree):
        names: list[str] = []
        if isinstance(node, ast.Import):
            names = [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            names = [node.module]
        elif (isinstance(node, ast.Call) and getattr(node.func, "attr", getattr(node.func, "id", ""))
              in ("import_module", "__import__") and node.args
              and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str)):
            names = [node.args[0].value]
        for name in names:
            pkg = name.split(".")[0]
            if pkg in FIRST_PARTY:
                found.append((node.lineno, pkg, id(node) in top))
    return found


def allowed(rel: str, pkg: str, at_top: bool) -> bool:
    """May the file ``rel`` (a component's code) import the package ``pkg`` of another one?
    Only a bridge, or a listed crossing inside a function."""
    module = rel[:-3].replace("/", ".").removesuffix(".__init__")
    return module in BRIDGES or ((rel, pkg) in CROSSINGS and not at_top)


def crossings() -> list[str]:
    """Every import, in a component's code, of a package that is not its own and that
    neither BRIDGES nor CROSSINGS allows."""
    out = []
    for directory, own in SCANNED.items():
        for path in sorted((REPO / directory).rglob("*.py")):
            rel = path.relative_to(REPO).as_posix()
            for line, pkg, at_top in first_party_imports(path.read_text(encoding="utf-8")):
                if pkg not in own and not allowed(rel, pkg, at_top):
                    out.append(f"{rel}:{line} imports {pkg}" + (" at module level" if at_top else ""))
    return out


class Absent(importlib.abc.MetaPathFinder):
    """First on sys.meta_path: an import of an absent package (or of a module under it)
    fails as if it were not installed."""

    def __init__(self, names: tuple[str, ...]):
        self.names = tuple(names)

    def blocks(self, fullname: str) -> bool:
        return any(fullname == n or fullname.startswith(n + ".") for n in self.names)

    def find_spec(self, fullname, path=None, target=None):
        if self.blocks(fullname):
            raise ModuleNotFoundError(f"No module named {fullname!r} (absent: component check)",
                                      name=fullname)
        return None


def make_absent(names: tuple[str, ...]) -> Absent:
    """Install the finder, the repository first on sys.path, and forget any module of the
    absent packages already imported."""
    repo = str(REPO)
    if repo in sys.path:
        sys.path.remove(repo)
    sys.path.insert(0, repo)
    finder = Absent(names)
    sys.meta_path.insert(0, finder)
    for mod in [m for m in sys.modules if finder.blocks(m)]:
        del sys.modules[mod]
    return finder


def own_modules(component: Component) -> list[str]:
    """Every module of the component's packages, bridges excluded."""
    out = []
    for pkg in component.own:
        out.append(pkg)
        for info in pkgutil.walk_packages([str(REPO / pkg)], prefix=pkg + "."):
            if info.name not in BRIDGES:
                out.append(info.name)
    return sorted(out)


def check_imports(name: str) -> list[str]:
    """Import every module of the component with the others absent; what fails, and why."""
    component = COMPONENTS[name]
    make_absent(component.absent())
    failures = []
    # The check itself: what it calls absent must not import — or it proves nothing.
    for pkg in component.absent():
        try:
            importlib.import_module(pkg)
        except ModuleNotFoundError:
            continue
        except Exception:  # noqa: BLE001 — absent or broken, it did not import
            continue
        failures.append(f"{pkg}: still imports — the check would prove nothing")
    for mod in own_modules(component):
        try:
            importlib.import_module(mod)
        except Exception as e:  # noqa: BLE001 — every failure is the report
            failures.append(f"{mod}: {type(e).__name__}: {e}")
    return failures


def run_tests(name: str, extra: list[str]) -> int:
    component = COMPONENTS[name]
    make_absent(component.absent())
    import pytest

    # In the full suite's order (alphabetical), for a run that reads like the full one. No test
    # depends on it: the quarantine locks' test once read what an earlier file left in the
    # module, and has its own empty locks since HY1 (it passes alone, in order and reversed).
    files = [str(REPO / "tests" / "unit" / f) for f in sorted(component.tests)]
    return int(pytest.main([*files, "-q", "-p", "no:cacheprovider", *extra]))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("component", nargs="?", choices=sorted(COMPONENTS))
    ap.add_argument("--imports", action="store_true", help="import every module, run no test")
    ap.add_argument("--list", action="store_true", help="each test file and its component")
    args, extra = ap.parse_known_args(argv)
    if args.list:
        for c, comp in COMPONENTS.items():
            print(f"{c}: {' '.join(comp.tests)}")
        print(f"together: {' '.join(TOGETHER)}")
        return 0
    if not args.component:
        ap.error("a component, or --list")
    if args.imports:
        failures = check_imports(args.component)
        for f in failures:
            print(f"  ✗ {f}")
        absent = ", ".join(COMPONENTS[args.component].absent())
        print(f"{args.component}: {'imports alone' if not failures else f'{len(failures)} module(s) need another component'}"
              f" (absent: {absent})")
        return 1 if failures else 0
    return run_tests(args.component, extra)


if __name__ == "__main__":
    sys.exit(main())
