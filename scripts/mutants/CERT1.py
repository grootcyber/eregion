"""CERT1 (#1513): the restore executor's identity by certificate, built by the name azure-identity has
(`CertificateCredential`), and the guard of the tests that once hid the wrong one (tests/unit/conftest.py,
`sdk_names_replaced_never_created`). M9209–M9212: the name azure.identity has never had, imported again;
the guard that lets a test create a name of the SDK; the dotted form no longer read; the guard on every
module, the repository's included. Measured by tests/unit/test_restore_executor.py (the identity built by
the real SDK) and tests/unit/test_sdk_names.py (the guard)."""
CONN = "glorfindel/providers/azure/connector.py"
GUARD = "tests/unit/conftest.py"
_EXEC = "tests/unit/test_restore_executor.py"
_NAMES = "tests/unit/test_sdk_names.py"

MUTANTS = [
    ("M9209", "the executor's certificate imported under a name azure.identity has never had (CERT1)", CONN,
     "    from azure.identity import CertificateCredential, ClientSecretCredential\n"
     "    if cert:\n"
     "        credential = CertificateCredential(tenant, client, authority=AUTHORITY, certificate_path=cert)\n",
     "    from azure.identity import ClientCertificateCredential, ClientSecretCredential\n"
     "    if cert:\n"
     "        credential = ClientCertificateCredential(tenant, client, authority=AUTHORITY, certificate_path=cert)\n"),
    ("M9210", "a test creates a name of the SDK instead of replacing it: the guard lets it through (CERT1)",
     GUARD, "        if created:\n            raise AttributeError(", "        if False:\n            raise AttributeError("),
    ("M9211", "the dotted form `setattr(\"azure.identity.Name\", value)` no longer read: a name created (CERT1)",
     GUARD, "    if isinstance(target, str):                         # setattr(",
     "    if False:                                           # setattr("),
    ("M9212", "the guard on every module: a test's own attribute on the repository refused (CERT1)", GUARD,
     "target.__name__.split(\".\")[0] in SDK_PACKAGES\n", "True\n"),
]

TESTS = {"M9209": _EXEC, "M9210": _NAMES, "M9211": _NAMES, "M9212": _NAMES}
