"""IR1cg (#1509; docs/design/reponse-identite.md §9.3, §9.5, Q9.7): the watch reads the test tenant's directory with
its reader's certificate, and with it alone. The card's reader (glorfindel/providers/azure/graph.py): M9197 leaves a
card of the test tenant unread, M9198 reads any other tenant's card with the test tenant's reader. The reader
(glorfindel/providers/azure/dir_reader.py): M9199 takes the default chain (the watch's identity, the real tenant's);
M9200 admits no client id, M9201 drops the two tenants' refusals (equal, absent, not an id), M9208 falls back on the
watch's reader when it is not configured. Its token: M9202 admits another tenant's, M9203 another application's,
M9204 a right wider than Application.Read.All, M9205 a directory role, M9206 a user's token; M9207 drops the check
of the token altogether. Measured by tests/unit/test_dir_reader.py (a fake credential, a fake HTTP session over a
fake Graph)."""
_T = "tests/unit/test_dir_reader.py"
G = "glorfindel/providers/azure/graph.py"
R = "glorfindel/providers/azure/dir_reader.py"

MUTANTS = [
    ("M9197", "a card of the test tenant never read by the test tenant's reader: its plan and Verify read nothing "
              "(IR1cg)", G,
     "    if tenant == TEST_TENANT:\n        return test_tenant_reader()\n",
     ""),
    ("M9198", "every other tenant's card read with the test tenant's reader, not the test tenant's alone (IR1cg)", G,
     "    if tenant == TEST_TENANT:\n",
     "    if tenant:\n"),
    ("M9199", "the reader takes DefaultAzureCredential: the watch's identity, the real tenant's (IR1cg)", R,
     "                from azure.identity import CertificateCredential\n",
     "                from azure.identity import DefaultAzureCredential as CertificateCredential\n"),
    ("M9200", "a reader with no client id, or one that is no object id, admitted (IR1cg)", R,
     "    if not client:\n",
     "    if False:\n"),
    ("M9201", "the two tenants' refusals dropped: equal, absent or not an id, the reader is built (IR1cg)", R,
     "    tenant, _real, why = tenants(env)\n",
     "    tenant, _real, _why = tenants(env)\n    why = []\n"),
    ("M9202", "a token of another tenant (the real one) admitted by the test tenant's reader (IR1cg)", R,
     '    if guid(claims.get("tid")) != tenant:\n',
     "    if False:\n"),
    ("M9203", "a token of another application than the reader's admitted (IR1cg)", R,
     '    if guid(claims.get("appid") or claims.get("azp")) != client:\n',
     "    if False:\n"),
    ("M9204", "a token carrying more than Application.Read.All (a write right) admitted (IR1cg)", R,
     "    if more:\n",
     "    if False:\n"),
    ("M9205", "a token carrying a directory role admitted (IR1cg)", R,
     "    if {str(w).lower() for w in wids} - APP_DEFAULT_WIDS:\n",
     "    if False:\n"),
    ("M9206", "a user's token (scopes) admitted as the reader's application (IR1cg)", R,
     '    if claims.get("scp"):\n',
     "    if False:\n"),
    ("M9207", "the reader's token never checked: any tenant, any right read (IR1cg)", R,
     "        if why:\n            raise Unreadable(f\"the test tenant's reader refused: {why}\", \"right\")\n",
     ""),
    ("M9208", "the reader not configured falls back on the watch's reader, the real tenant's (IR1cg)", R,
     '        return NoGraph("the test tenant\'s reader is not configured: " + "; ".join(why))\n',
     "        return GraphReader()\n"),
]

TESTS = {
    "M9197": f"{_T}::test_a_card_of_the_test_tenant_is_read_by_its_reader_and_by_it_alone",
    "M9198": f"{_T}::test_no_other_tenant_is_read_with_the_test_tenants_reader",
    "M9199": f"{_T}::test_its_certificate_alone_never_the_default_chain_nor_azure_variables",
    "M9200": f"{_T}::test_not_configured_it_reads_nothing_and_says_why",
    "M9201": f"{_T}::test_not_configured_it_reads_nothing_and_says_why",
    "M9202": f"{_T}::test_a_token_not_the_readers_reads_nothing",
    "M9203": f"{_T}::test_a_token_not_the_readers_reads_nothing",
    "M9204": f"{_T}::test_a_token_not_the_readers_reads_nothing",
    "M9205": f"{_T}::test_a_token_not_the_readers_reads_nothing",
    "M9206": f"{_T}::test_a_token_not_the_readers_reads_nothing",
    "M9207": f"{_T}::test_a_token_not_the_readers_reads_nothing",
    "M9208": f"{_T}::test_not_configured_it_reads_nothing_and_says_why",
}
