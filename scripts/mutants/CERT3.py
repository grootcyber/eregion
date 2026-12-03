"""CERT3 (#1557; docs/design/reponse-identite.md §9.16, docs/operations.md « L'exécuteur de restore »): the
restore executor takes its certificate alone — no client secret any more (the maintainer's decision of 03/12).

A secret set without a certificate: M9418 brings the fallback back in its credential (glorfindel/providers/azure/
connector.py, `explicit_credential`: a ClientSecretCredential built), M9419 lets its start through
(glorfindel/restore_executor.py, `pair_problem`: the secret counted for the certificate). Measured by
tests/unit/test_restore_executor.py: the refusal names the certificate and says the secret is no longer accepted,
its value never; no credential built (the SDK's names replaced by sentinels that record any build), no lock taken,
`main` ends on 1.

Both set: M9420 prefers the secret (built, or read). Measured by the same file: the certificate alone built, its
authority pinned, the secret's name never read (an environment that records each name read).

The compose: M9421 hands the restore container a secret again (docker-compose.yml, `x-restore-azure`). Measured by
tests/unit/test_glorfindel_host.py: AZURE_CLIENT_SECRET reaches no restore container, its certificate's path does.

CERT2's M9382 (the secret's authority) left with the secret; M9381 (CERT2) and M9209 (CERT1) re-anchored on the
certificate's lines, which lost their `if cert:`.

After the reviews (03/12): M9434 probes the instance's metadata point before the pair (`startup_refusal`), the
refusal unchanged when it is cut — measured by a probe that fails if it is called, at the start and by `main`;
M9435 reads the secret's name at the start without it deciding anything (`pair_problem`) — measured by the same
recording environment, passed to the start too.

The third round (03/12): the block of infra/glorfindel-host/README.md that draws the key, played from the README by
tests/unit/test_restore_key_procedure.py in a throwaway HOME, a fake openssl first in the PATH. M9446 drops its
`set -e` (a file in place of the directory: the PEM written in the working directory), M9447 its `mv -T` (the PEM
moved into a directory called restore.pem), M9448 makes its final check say without failing (a rename that does not
happen, the former PEM in 0644).

The fourth round (03/12), the same file: M9454 renames by a bare `mv` (an alias or a function `mv -n`, in bash and
zsh: the former PEM left in place), M9455 no longer fails on the new name left behind (a rename that does nothing,
the former PEM private: ✓ on it), M9456 writes the certificate in place (a cert.pem hard-linked to the former PEM, an
openssl that writes then fails: its key lost), M9457 drops the check before the rename (the new PEM readable, as a
chmod that does not take leaves it: the former replaced)."""
CONN = "glorfindel/providers/azure/connector.py"
EXEC = "glorfindel/restore_executor.py"
COMPOSE = "docker-compose.yml"
README = "infra/glorfindel-host/README.md"
_R = "tests/unit/test_restore_executor.py"
_H = "tests/unit/test_glorfindel_host.py"
_K = "tests/unit/test_restore_key_procedure.py"

MUTANTS = [
    ("M9418", "the restore executor's credential falls back on a client secret set without a certificate "
              "(CERT3)", CONN,
     "    cert = environ.get(\"AZURE_CLIENT_CERTIFICATE_PATH\", \"\").strip()\n"
     "    if not (tenant and client and cert):\n",
     "    cert = environ.get(\"AZURE_CLIENT_CERTIFICATE_PATH\", \"\").strip()\n"
     "    if tenant and client and not cert and environ.get(\"AZURE_CLIENT_SECRET\", \"\").strip():\n"
     "        from azure.identity import ClientSecretCredential\n"
     "        return central_only(ClientSecretCredential(tenant, client, environ[\"AZURE_CLIENT_SECRET\"].strip(),\n"
     "                                                   authority=AUTHORITY), whose)\n"
     "    if not (tenant and client and cert):\n"),
    ("M9419", "the restore executor starts on a client secret set without a certificate: the secret counted for "
              "it (CERT3)", EXEC,
     "    lacking = [n for n in (\"AZURE_CLIENT_ID\", \"AZURE_TENANT_ID\", CERTIFICATE_ENV) if not has(n)]\n",
     "    lacking = [n for n in (\"AZURE_CLIENT_ID\", \"AZURE_TENANT_ID\", CERTIFICATE_ENV)\n"
     "               if not (has(n) or n == CERTIFICATE_ENV and has(\"AZURE_CLIENT_SECRET\"))]\n"),
    ("M9420", "the restore executor prefers a client secret set beside its certificate (CERT3)", CONN,
     "    refuse_regional(whose, environ)\n"
     "    from azure.identity import CertificateCredential\n",
     "    refuse_regional(whose, environ)\n"
     "    if environ.get(\"AZURE_CLIENT_SECRET\", \"\").strip():\n"
     "        from azure.identity import ClientSecretCredential\n"
     "        return central_only(ClientSecretCredential(tenant, client, environ[\"AZURE_CLIENT_SECRET\"].strip(),\n"
     "                                                   authority=AUTHORITY), whose)\n"
     "    from azure.identity import CertificateCredential\n"),
    ("M9421", "the compose hands the restore container a client secret again (CERT3)", COMPOSE,
     "  AZURE_CLIENT_ID: ${EREGION_RESTORE_AZURE_CLIENT_ID:-}\n",
     "  AZURE_CLIENT_ID: ${EREGION_RESTORE_AZURE_CLIENT_ID:-}\n"
     "  AZURE_CLIENT_SECRET: ${EREGION_RESTORE_AZURE_CLIENT_SECRET:-}\n"),
    ("M9434", "the restore executor probes the instance's metadata point before its pair: a secret alone still "
              "refused, after a connection tried (CERT3)", EXEC,
     "    why = pair_problem(environ)\n"
     "    if why:\n"
     "        return why\n"
     "    from glorfindel.providers.azure.authority import regional_refusal\n",
     "    reached = (reach or imds_reachable)()\n"
     "    why = pair_problem(environ)\n"
     "    if why:\n"
     "        return why\n"
     "    if reached:\n"
     "        return \"the instance's metadata point answers this container\"\n"
     "    from glorfindel.providers.azure.authority import regional_refusal\n"),
    ("M9435", "the restore executor's start reads the client secret's name beside its certificate, deciding "
              "nothing (CERT3)", EXEC,
     "    if not lacking:\n"
     "        return \"\"\n",
     "    if not lacking and (has(\"AZURE_CLIENT_SECRET\") or True):\n"
     "        return \"\"\n"),
    ("M9446", "the block that draws the restore key no longer stops at the first failure: with a file in place of "
              "its directory, the private PEM written in the working directory (CERT3)", README,
     "         set -eu\n",
     "         set -u\n"),
    ("M9447", "the block that draws the restore key renames into a directory called restore.pem (CERT3)", README,
     "         command mv -T -- restore.pem.new restore.pem\n",
     "         command mv -- restore.pem.new restore.pem\n"),
    ("M9448", "the final check of the restore key's block says a PEM not private, and no longer fails (CERT3)",
     README,
     "n'est pas un fichier ordinaire en 600 à $(id -un)\" >&2; exit 1; }\n",
     "n'est pas un fichier ordinaire en 600 à $(id -un)\" >&2; }\n"),
    ("M9454", "the block that draws the restore key renames by `mv`, an alias or a function of the operator's shell "
              "(`command` dropped): a `mv -n` replaces nothing (CERT3)", README,
     "         command mv -T -- restore.pem.new restore.pem\n",
     "         mv -T -- restore.pem.new restore.pem\n"),
    ("M9455", "the block that draws the restore key no longer fails when its new name is left after the rename: ✓ on "
              "the former key (CERT3)", README,
     "         [ ! -e restore.pem.new ] || { echo \"✗ $d/restore.pem.new n'a pas été renommé : l'ancien "
     "restore.pem reste\" >&2; exit 1; }\n",
     ""),
    ("M9456", "the block that draws the restore key writes its certificate in place: a cert.pem hard-linked to the "
              "former PEM overwrites its key (CERT3)", README,
     "           -keyout key.pem.new -out cert.pem.new\n"
     "         cat key.pem.new cert.pem.new > restore.pem.new\n",
     "           -keyout key.pem.new -out cert.pem\n"
     "         cp -- cert.pem cert.pem.new\n"
     "         cat key.pem.new cert.pem.new > restore.pem.new\n"),
    ("M9457", "the block that draws the restore key replaces the former PEM before the new one is checked (CERT3)",
     README,
     "         [ -f restore.pem.new ] && [ ! -L restore.pem.new ] && [ \"$(stat -c '%a %u' restore.pem.new)\" = "
     "\"600 $(id -u)\" ] \\\n"
     "           || { echo \"✗ $d/restore.pem.new n'est pas un fichier ordinaire en 600 à $(id -un) : l'ancien "
     "restore.pem reste\" >&2; exit 1; }\n",
     ""),
]

TESTS = {
    "M9418": f"{_R}::test_a_secret_alone_no_longer_starts_the_executor_and_the_refusal_names_the_certificate",
    "M9419": f"{_R}::test_a_secret_alone_no_longer_starts_the_executor_and_the_refusal_names_the_certificate",
    "M9420": f"{_R}::test_a_certificate_and_a_secret_together_build_the_certificate_and_never_read_the_secret",
    "M9421": f"{_H}::test_each_container_receives_only_its_secrets",
    "M9434": f"{_R}::test_a_secret_alone_no_longer_starts_the_executor_and_the_refusal_names_the_certificate",
    "M9435": f"{_R}::test_a_certificate_and_a_secret_together_build_the_certificate_and_never_read_the_secret",
    "M9446": f"{_K}::test_a_file_in_place_of_the_directory_stops_the_block_before_any_key_is_written",
    "M9447": f"{_K}::test_a_directory_named_like_the_pem_never_receives_the_key",
    "M9448": f"{_K}::test_the_final_check_fails_the_block_when_the_pem_in_place_is_not_private",
    "M9454": f"{_K}::test_an_mv_that_replaces_nothing_never_stands_for_the_rename",
    "M9455": f"{_K}::test_a_rename_that_does_not_happen_fails_the_block_even_on_a_private_former_pem",
    "M9456": f"{_K}::test_a_certificate_linked_to_the_former_pem_never_overwrites_it",
    "M9457": f"{_K}::test_a_new_pem_not_private_never_replaces_the_former",
}
