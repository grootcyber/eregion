"""Lot SRD1 (#2090) — un run du moteur Stratus, sur le chemin de l'abonnement dédié, attend sa
détection sur le canal retour après son démontage, la fenêtre encore ouverte, et réécrit son rapport
avec elle (annatar/runner/stratus_detection.py) ; le chemin de l'annuaire, un essai à blanc, un run
sans Glorfindel, un run sans détonation et un démontage sale n'attendent jamais.

Forme chargée par scripts/mutation_check.py : MUTANTS (id, description, fichier, old, new) et
TESTS (ses ids → le test qui l'attrape) ; chemins en chaînes. Plage M1532–M1539.
"""
ENGINE_RUN = "annatar/runner/engine.py"
DETECTION = "annatar/runner/stratus_detection.py"

_T = "tests/unit/test_annatar_stratus_detection.py"
_READ = f"{_T}::test_a_signed_detection_of_the_run_is_read_its_report_and_outcome_say_it"

MUTANTS = [
    ("M1532", "the run of the engine never waits for its detection — its report stays unknown "
     "after a clean detonation the watch signed (SRD1)",
     DETECTION,
     "        engine._wait_and_emit_feedback(run_id, emitter, scenario, timeout_s, attack_time)\n",
     "        pass\n"),
    ("M1533", "a run of the dedicated tenant waits on the return channel, which signs nothing "
     "for it (SRD1)",
     DETECTION,
     "    if directory:\n        return DIRECTORY\n",
     "    if False:\n        return DIRECTORY\n"),
    ("M1534", "a dry run waits for a detection although nothing detonated (SRD1)",
     DETECTION,
     "    if dry_run:\n        return DRY_RUN\n",
     "    if False:\n        return DRY_RUN\n"),
    ("M1535", "a dirty teardown is waited on — a bench to clean by hand held for minutes, its "
     "dirt no longer said in the report (SRD1)",
     DETECTION,
     '    return DIRTY.format(", ".join(dirty)) if dirty else ""\n',
     '    return ""\n'),
    ("M1536", "the report after the wait is saved but not carried — Imladris keeps the first, "
     "unknown (SRD1)",
     ENGINE_RUN,
     "        console.print(f\"\\n[dim]Report {'saved' if first else 'updated'}: {path}[/dim]\")\n"
     "        if self.publish_report:\n",
     "        console.print(f\"\\n[dim]Report {'saved' if first else 'updated'}: {path}[/dim]\")\n"
     "        if self.publish_report and first:\n"),
    ("M1537", "the run's outcome stays unknown after a detection was read — the campaign never "
     "counts it (SRD1)",
     ENGINE_RUN,
     "        return RunOutcome(run_id, self._detection_result,   # SRD1: what the wait read\n",
     "        return RunOutcome(run_id, \"unknown\",   # SRD1: what the wait read\n"),
    ("M1538", "T0 taken before the warmup again — its minutes counted in the latency, a detection "
     "noted before the detonation taken for the run's (SRD1 review)",
     ENGINE_RUN,
     "                T0 = time.time()   # never the warmup's minutes in the latency, nor its detections\n",
     ""),
    ("M1539", "a failure of the wait or of the report after it raises a run whose cycle was clean "
     "(SRD1 review)",
     DETECTION,
     "    except Exception as e:   # never a raised run for a clean cycle\n",
     "    except ZeroDivisionError as e:   # never a raised run for a clean cycle\n"),
]

TESTS = {
    "M1532": _READ,
    "M1533": f"{_T}::test_the_directory_path_never_waits",
    "M1534": f"{_T} -k dry",
    "M1535": f"{_T} -k dirty_teardown",
    "M1536": _READ,
    "M1537": _READ,
    "M1538": f"{_T} -k warmup",
    "M1539": f"{_T} -k wait_that_fails",
}
