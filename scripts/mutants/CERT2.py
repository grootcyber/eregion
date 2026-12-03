"""CERT2 (#1531; docs/design/reponse-identite.md §9.16): the executors by certificate pin their authority as the
test tenant's reader does, and no principal of ours asks a regional token service for its token
(glorfindel/providers/azure/authority.py, shared).

The authority. The restore executor (glorfindel/providers/azure/connector.py, `explicit_credential`): M9381 leaves
its certificate's authority to AZURE_AUTHORITY_HOST, M9382 its secret's; the identity executor
(glorfindel/providers/azure/identity_contract.py, `executor_credential`): M9385. Measured by building the SDK's
own classes with AZURE_AUTHORITY_HOST set on another cloud (no name replaced, no token asked for:
tests/unit/test_restore_executor.py, tests/unit/test_identity_contract.py) and by the fakes that record the
arguments given.

The refusal of a regional setting, before any credential (the names replaced by sentinels that record any
build): M9383 builds the restore executor's credential while one is present, M9384 lets it start then
(glorfindel/restore_executor.py, `startup_refusal`), M9386 builds the identity executor's; M9391 never refuses
MSAL_FORCE_REGION, M9392 accepts an empty value (azure-identity keeps '', MSAL refuses it only at the first token,
unnamed); M9393 lets the restore executor end in a traceback when the refusal comes after its start was accepted
(`main`: the same words and code as `startup_refusal`, expected). Measured by tests/unit/test_restore_executor.py,
tests/unit/test_identity_contract.py, tests/unit/test_dir_reader.py and tests/unit/test_token_region.py.

The region turned off on the credential built (`central_only`, `azure_region=False`): M9390 never turns it off,
M9394 leaves the restore executor's credential out of it, M9395 publishes a credential whose region cannot be
turned off (azure-identity no longer holding `_regional_authority`, or an MSAL application already built), M9411
one whose only application built is CAE's (`_cae_client_applications`, cached with its region: the switch does
not reach it). Measured by tests/unit/test_token_region.py: the SDK's own classes, a throwaway certificate, the
first token asked for through an HTTP transport in memory, MSAL_FORCE_REGION set as MSAL builds its application
or AZURE_REGIONAL_AUTHORITY_NAME as azure-identity builds the credential (after our guard) — the metadata asked
of login.microsoftonline.com and every POST of acquisition sent there, not only those whose path ends in
`/token`; by a real ClientSecretCredential whose first token is asked with CAE (M9411); and by fakes of a
future azure-identity for M9395, M9411.

What CERT2 guarantees, and what it does not (XR-CERT2b): the authority of the discovery pinned and the region
off. MSAL posts the token's request to the `token_endpoint` of the metadata, trusted as TLS to
login.microsoftonline.com delivers them; altered metadata take a broken TLS, outside the threat model — no guard
in the transport, no mutant: test_the_token_s_post_goes_where_the_metadata_asked_of_the_central_authority_say
records it, and fails should a guard come (the doc changes with it).

The test tenant's reader judges the environment it is declared in (`reader(env)`), not the process alone:
M9412 does not keep it (`TenantReader(*got)`), M9413 keeps it but its guard reads the process only. Measured by
tests/unit/test_token_region.py, both variables, an empty value too: `Unreadable(kind="right")`, no request."""
CONN = "glorfindel/providers/azure/connector.py"
EXEC = "glorfindel/restore_executor.py"
IDENT = "glorfindel/providers/azure/identity_contract.py"
AUTH = "glorfindel/providers/azure/authority.py"
READER = "glorfindel/providers/azure/dir_reader.py"
_R = "tests/unit/test_restore_executor.py"
_I = "tests/unit/test_identity_contract.py"
_D = "tests/unit/test_dir_reader.py"
_W = "tests/unit/test_token_region.py"

MUTANTS = [
    ("M9381", "the restore executor's certificate takes AZURE_AUTHORITY_HOST's authority: another cloud asked for "
              "its token (CERT2)", CONN,
     "        credential = CertificateCredential(tenant, client, authority=AUTHORITY, certificate_path=cert)\n",
     "        credential = CertificateCredential(tenant, client, certificate_path=cert)\n"),
    ("M9382", "the restore executor's secret takes AZURE_AUTHORITY_HOST's authority: another cloud asked for its "
              "token (CERT2)", CONN,
     "        credential = ClientSecretCredential(tenant, client, secret, authority=AUTHORITY)\n",
     "        credential = ClientSecretCredential(tenant, client, secret)\n"),
    ("M9383", "the restore executor's credential built while AZURE_REGIONAL_AUTHORITY_NAME names a regional token "
              "service (CERT2)", CONN,
     "    refuse_regional(whose, environ)\n",
     ""),
    ("M9384", "the restore executor starts while a regional token service is named: its refusal never said "
              "(CERT2)", EXEC,
     "    from glorfindel.providers.azure.authority import regional_refusal\n"
     "    why = regional_refusal(environ)\n",
     "    why = \"\"\n"),
    ("M9385", "the identity executor's certificate takes AZURE_AUTHORITY_HOST's authority: another cloud asked for "
              "its token (CERT2)", IDENT,
     "    return central_only(CertificateCredential(decl.tenant, decl.client, authority=AUTHORITY, "
     "certificate_path=path))\n",
     "    return central_only(CertificateCredential(decl.tenant, decl.client, certificate_path=path))\n"),
    ("M9386", "the identity executor's credential built while AZURE_REGIONAL_AUTHORITY_NAME names a regional token "
              "service (CERT2)", IDENT,
     "    refuse_regional(\"the identity executor's credential\", env)\n",
     ""),
    ("M9390", "the region never turned off on the credential built: MSAL reads MSAL_FORCE_REGION at the first token, "
              "after every guard, and asks <region>.login.microsoft.com (CERT2 r1)", AUTH,
     "    credential._regional_authority = False\n",
     ""),
    ("M9391", "MSAL_FORCE_REGION never refused: only AZURE_REGIONAL_AUTHORITY_NAME is (CERT2 r1)", AUTH,
     "REGIONAL_ENVS = (REGIONAL_ENV, FORCE_ENV)",
     "REGIONAL_ENVS = (REGIONAL_ENV,)"),
    ("M9392", "a regional setting present with an empty value accepted: it fails later, the variable unnamed "
              "(CERT2 r1)", AUTH,
     "    return [name for name in REGIONAL_ENVS if name in os.environ or (env is not None and name in env)]\n",
     "    return [name for name in REGIONAL_ENVS if os.environ.get(name) or (env is not None and env.get(name))]\n"),
    ("M9393", "the restore executor's refusal after its start was accepted ends in a traceback, not its words "
              "(CERT2 r1)", EXEC,
     "    try:\n"
     "        connector = restore_connector()\n"
     "    except RegionalRefused as exc:      # CERT2: a regional setting present after the start was accepted\n"
     "        print(f\"✗ restore executor: {exc.why}\", file=sys.stderr)\n"
     "        os.close(fd)\n"
     "        return 1\n",
     "    connector = restore_connector()\n"),
    ("M9394", "the restore executor's credential published with its region left to MSAL (CERT2 r1)", CONN,
     "    return central_only(credential, whose)\n",
     "    return credential\n"),
    ("M9395", "a credential whose region cannot be turned off published anyway: a silent success on another "
              "azure-identity (CERT2 r1)", AUTH,
     "    if (not hasattr(credential, \"_regional_authority\") or getattr(credential, \"_client_applications\", None) "
     "!= {}\n"
     "            or getattr(credential, \"_cae_client_applications\", None) != {}):\n",
     "    if False:\n"),
    ("M9411", "a credential whose only MSAL application built is CAE's published anyway: that application, cached "
              "with the region, untouched by the switch (CERT2 r2)", AUTH,
     "            or getattr(credential, \"_cae_client_applications\", None) != {}):\n",
     "            ):\n"),
    ("M9412", "the test tenant's reader declared in an environment it does not keep: a regional setting there "
              "never refused (CERT2 r2)", READER,
     "    return TenantReader(*got, env=env)\n",
     "    return TenantReader(*got)\n"),
    ("M9413", "the test tenant's reader's guard reads the process only, never the environment it was declared in "
              "(CERT2 r2)", READER,
     "                refuse_regional(\"the test tenant's reader\", self.env)\n",
     "                refuse_regional(\"the test tenant's reader\")\n"),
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
    "M9390": f"{_W}::test_msal_force_region_set_at_the_first_token_never_sends_it_to_a_region "
             f"{_W}::test_azure_regional_authority_name_set_after_the_guard_never_sends_the_token_to_a_region",
    "M9391": f"{_R}::test_a_regional_token_service_named_refuses_the_executor_s_credential_and_its_start "
             f"{_I}::test_a_regional_token_service_named_leaves_it_passive_and_asks_no_token "
             f"{_D}::test_a_regional_token_service_named_in_the_environment_is_refused "
             f"{_W}::test_a_regional_setting_present_even_empty_is_refused_by_its_name_and_no_request_is_sent",
    "M9392": f"{_R}::test_a_regional_token_service_named_refuses_the_executor_s_credential_and_its_start "
             f"{_I}::test_a_regional_token_service_named_leaves_it_passive_and_asks_no_token "
             f"{_D}::test_a_regional_token_service_named_in_the_environment_is_refused "
             f"{_W}::test_a_regional_setting_present_even_empty_is_refused_by_its_name_and_no_request_is_sent",
    "M9393": f"{_R}::test_a_regional_setting_present_after_the_start_ends_the_executor_with_the_same_words",
    "M9394": f"{_W}::test_msal_force_region_set_at_the_first_token_never_sends_it_to_a_region "
             f"{_W}::test_azure_regional_authority_name_set_after_the_guard_never_sends_the_token_to_a_region "
             f"{_R}::test_the_executor_s_authority_is_the_public_clouds_whatever_azure_authority_host_says",
    "M9395": f"{_W}::test_the_region_that_cannot_be_turned_off_refuses_the_credential_never_silently",
    "M9411": f"{_W}::test_a_credential_whose_only_application_built_is_cae_s_is_refused "
             f"{_W}::test_the_region_that_cannot_be_turned_off_refuses_the_credential_never_silently",
    "M9412": f"{_W}::test_the_reader_judges_the_environment_it_is_given_not_only_the_process",
    "M9413": f"{_W}::test_the_reader_judges_the_environment_it_is_given_not_only_the_process",
}
