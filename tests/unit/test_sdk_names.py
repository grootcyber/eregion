"""CERT1 (#1513): a test replaces a name of a provider's SDK, never creates one.

`monkeypatch.setattr(azure.identity, "ClientCertificateCredential", …, raising=False)` once created a
name azure-identity has never had (it is `CertificateCredential`): the code imported it, the test
passed, the restore executor's identity by certificate could not be built. The guard lives in
tests/unit/conftest.py (`sdk_names_replaced_never_created`, autouse): every test's `monkeypatch`
refuses a name an SDK's module does not have, `raising=False` or not; a name it has is replaced as
before, and a module of the repository keeps pytest's own rule.
"""
from __future__ import annotations

import azure.identity as identity
import pytest

ABSENT = "ClientCertificateCredential"


def test_a_name_the_sdk_does_not_have_is_refused_even_with_raising_false(monkeypatch):
    """The defect of #1513, refused: nothing created on azure.identity."""
    with pytest.raises(AttributeError, match=r"azure\.identity\.ClientCertificateCredential.*CERT1"):
        monkeypatch.setattr(identity, ABSENT, object, raising=False)
    assert not hasattr(identity, ABSENT)


def test_the_dotted_form_is_refused_too(monkeypatch):
    """`setattr("azure.identity.<name>", value)`: the module read from the path, the same rule."""
    with pytest.raises(AttributeError, match="CERT1"):
        monkeypatch.setattr(f"azure.identity.{ABSENT}", object, raising=False)
    assert not hasattr(identity, ABSENT)


def test_a_name_the_sdk_has_is_replaced(monkeypatch):
    """The real name, replaced as before — CertificateCredential is the one the executor builds."""
    monkeypatch.setattr(identity, "CertificateCredential", object)
    assert identity.CertificateCredential is object


def test_a_module_of_the_repository_keeps_pytest_s_rule(monkeypatch):
    """Narrow: outside the SDKs, `raising=False` still creates (a test's own choice there)."""
    import eregion_core

    monkeypatch.setattr(eregion_core, "cert1_made_by_the_test", 1, raising=False)
    assert eregion_core.cert1_made_by_the_test == 1


def test_a_class_of_the_sdk_keeps_pytest_s_rule(monkeypatch):
    """The guard reads modules: an attribute on a class of the SDK is pytest's own business."""
    monkeypatch.setattr(identity.CertificateCredential, "cert1_made_by_the_test", 1, raising=False)
    assert identity.CertificateCredential.cert1_made_by_the_test == 1
