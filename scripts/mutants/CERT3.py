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
recording environment, passed to the start too."""
CONN = "glorfindel/providers/azure/connector.py"
EXEC = "glorfindel/restore_executor.py"
COMPOSE = "docker-compose.yml"
_R = "tests/unit/test_restore_executor.py"
_H = "tests/unit/test_glorfindel_host.py"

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
]

TESTS = {
    "M9418": f"{_R}::test_a_secret_alone_no_longer_starts_the_executor_and_the_refusal_names_the_certificate",
    "M9419": f"{_R}::test_a_secret_alone_no_longer_starts_the_executor_and_the_refusal_names_the_certificate",
    "M9420": f"{_R}::test_a_certificate_and_a_secret_together_build_the_certificate_and_never_read_the_secret",
    "M9421": f"{_H}::test_each_container_receives_only_its_secrets",
    "M9434": f"{_R}::test_a_secret_alone_no_longer_starts_the_executor_and_the_refusal_names_the_certificate",
    "M9435": f"{_R}::test_a_certificate_and_a_secret_together_build_the_certificate_and_never_read_the_secret",
}
