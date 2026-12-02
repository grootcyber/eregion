"""CERT2 (#1531; docs/design/reponse-identite.md §9.16): the executors by certificate pin their authority as the
test tenant's reader does (glorfindel/providers/azure/authority.py, shared). The restore executor
(glorfindel/providers/azure/connector.py, `explicit_credential`): M9381 leaves its certificate's authority to
AZURE_AUTHORITY_HOST, M9382 its secret's; M9383 builds its credential while AZURE_REGIONAL_AUTHORITY_NAME names a
regional token service; M9384 lets it start then (glorfindel/restore_executor.py, `startup_refusal`). The identity
executor (glorfindel/providers/azure/identity_contract.py, `executor_credential`): M9385 leaves its authority to
AZURE_AUTHORITY_HOST, M9386 builds its credential while a regional token service is named. Measured by
tests/unit/test_restore_executor.py and tests/unit/test_identity_contract.py (the SDK's own classes, built with
those variables set, no network)."""
CONN = "glorfindel/providers/azure/connector.py"
EXEC = "glorfindel/restore_executor.py"
IDENT = "glorfindel/providers/azure/identity_contract.py"
_R = "tests/unit/test_restore_executor.py"
_I = "tests/unit/test_identity_contract.py"

MUTANTS = [
    ("M9381", "the restore executor's certificate takes AZURE_AUTHORITY_HOST's authority: another cloud asked for "
              "its token (CERT2)", CONN,
     "        return CertificateCredential(tenant, client, authority=AUTHORITY, certificate_path=cert)\n",
     "        return CertificateCredential(tenant, client, certificate_path=cert)\n"),
    ("M9382", "the restore executor's secret takes AZURE_AUTHORITY_HOST's authority: another cloud asked for its "
              "token (CERT2)", CONN,
     "    return ClientSecretCredential(tenant, client, secret, authority=AUTHORITY)\n",
     "    return ClientSecretCredential(tenant, client, secret)\n"),
    ("M9383", "the restore executor's credential built while AZURE_REGIONAL_AUTHORITY_NAME names a regional token "
              "service (CERT2)", CONN,
     "    refuse_regional(\"the restore executor's credential\", environ)\n",
     ""),
    ("M9384", "the restore executor starts while a regional token service is named: its refusal never said "
              "(CERT2)", EXEC,
     "    from glorfindel.providers.azure.authority import regional_refusal\n"
     "    why = regional_refusal(environ)\n",
     "    why = \"\"\n"),
    ("M9385", "the identity executor's certificate takes AZURE_AUTHORITY_HOST's authority: another cloud asked for "
              "its token (CERT2)", IDENT,
     "    return CertificateCredential(decl.tenant, decl.client, authority=AUTHORITY, certificate_path=path)\n",
     "    return CertificateCredential(decl.tenant, decl.client, certificate_path=path)\n"),
    ("M9386", "the identity executor's credential built while AZURE_REGIONAL_AUTHORITY_NAME names a regional token "
              "service (CERT2)", IDENT,
     "    refuse_regional(\"the identity executor's credential\", env)\n",
     ""),
]

TESTS = {
    "M9381": f"{_R}::test_the_executor_restores_under_its_own_principal_never_the_default_chain "
             f"{_R}::test_the_executor_s_authority_is_the_public_clouds_whatever_azure_authority_host_says",
    "M9382": f"{_R}::test_the_executor_restores_under_its_own_principal_never_the_default_chain "
             f"{_R}::test_the_executor_s_authority_is_the_public_clouds_whatever_azure_authority_host_says",
    "M9383": f"{_R}::test_a_regional_token_service_named_refuses_the_executor_s_credential_and_its_start",
    "M9384": f"{_R}::test_a_regional_token_service_named_refuses_the_executor_s_credential_and_its_start",
    "M9385": f"{_I}::test_its_credential_is_its_certificate "
             f"{_I}::test_its_authority_is_the_public_clouds_whatever_azure_authority_host_says",
    "M9386": f"{_I}::test_a_regional_token_service_named_leaves_it_passive_and_asks_no_token",
}
