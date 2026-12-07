"""TOT1e (#1820): the workstation's restore pair, its own, never the console's — `make bench-restore` reads it
(scripts/restore_pair.py), refuses without it before any call to the cloud (scripts/bench_restore.py), its
principal holds the restore roles and Reader alone (infra/glorfindel-host/workstation_restore.tf), and its
names never reach Imladris (infra/glorfindel-host/host_env.py) — M2583–M2587, measured by
tests/unit/test_restore_pair.py and tests/unit/test_bench_restore.py."""
PAIR = "scripts/restore_pair.py"
BENCH = "scripts/bench_restore.py"
TF = "infra/glorfindel-host/workstation_restore.tf"
HOST_ENV = "infra/glorfindel-host/host_env.py"
_PAIR = "tests/unit/test_restore_pair.py"
_BOTH = "tests/unit/test_restore_pair.py tests/unit/test_bench_restore.py"

MUTANTS = [
    ("M2583", "the restore falls back to the console's pair when it is set: the workstation's never used "
              "(TOT1e)", PAIR,
     '    out["AZURE_CLIENT_ID"] = env[CLIENT_ID].strip()\n',
     '    out["AZURE_CLIENT_ID"] = (env.get("EREGION_CONSOLE_AZURE_CLIENT_ID") or env[CLIENT_ID]).strip()\n'),
    ("M2584", "the refusal without the workstation's pair removed: make bench-restore goes on with no pair "
              "(TOT1e)", BENCH,
     '    if problem:\n        say(f"✗ {rp.refusal(problem)}. Nothing restored.")\n',
     '    if False:\n        say(f"✗ {rp.refusal(problem)}. Nothing restored.")\n'),
    ("M2585", "a fourth role given to the workstation's principal: Response on the bench group (TOT1e)", TF,
     'resource "azurerm_role_assignment" "workstation_restore_restore" {\n',
     'resource "azurerm_role_assignment" "workstation_restore_response" {\n'
     '  for_each             = local.workstation_restore_groups\n'
     '  scope                = each.value\n'
     '  role_definition_name = "Eregion Glorfindel Response"\n'
     '  principal_id         = azuread_service_principal.workstation_restore[0].object_id\n'
     '  principal_type       = "ServicePrincipal"\n'
     '}\n\n'
     'resource "azurerm_role_assignment" "workstation_restore_restore" {\n'),
    ("M2586", "host_env copies the workstation's pair into host.env: its names on Imladris (TOT1e)", HOST_ENV,
     '          "GLORFINDEL_RESTORE_PRINCIPALS",\n',
     '          "GLORFINDEL_RESTORE_PRINCIPALS", "EREGION_WORKSTATION_RESTORE_CLIENT_ID",\n'
     '          "EREGION_WORKSTATION_RESTORE_CERTIFICATE_PATH",\n'),
    ("M2587", "the client secret left in the restore's environment: azure-identity signs in with it, not the "
              "workstation's certificate (TOT1e)", PAIR,
     '    for name in DROPPED:\n        out.pop(name, None)\n',
     ''),
]
TESTS = {"M2583": _BOTH, "M2584": _BOTH, "M2585": _PAIR, "M2586": _PAIR, "M2587": _BOTH}
