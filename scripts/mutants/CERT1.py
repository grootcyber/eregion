"""CERT1 (#1513): the restore executor's identity by certificate, built by the name azure-identity has
(`CertificateCredential`). M9209: the name azure.identity has never had, imported again. Measured by
tests/unit/test_restore_executor.py (the identity built by the real SDK)."""
CONN = "glorfindel/providers/azure/connector.py"
_EXEC = "tests/unit/test_restore_executor.py"

MUTANTS = [
    ("M9209", "the executor's certificate imported under a name azure.identity has never had (CERT1)", CONN,
     "    from azure.identity import CertificateCredential, ClientSecretCredential\n"
     "    if cert:\n"
     "        return CertificateCredential(tenant, client, certificate_path=cert)\n",
     "    from azure.identity import ClientCertificateCredential, ClientSecretCredential\n"
     "    if cert:\n"
     "        return ClientCertificateCredential(tenant, client, certificate_path=cert)\n"),
]

TESTS = {"M9209": _EXEC}
