"""CI17 (#1764): the memory of `open_flows` keeps only what its text says in full.

`open_flows` (tests/unit/fake_azure.py, the in-memory Azure) keeps its answers by the `repr` of what it reads
(`_read_by`). A value whose text hides what it holds (a SDK model whose `repr` is a dict's, a `MagicMock`) gives no
key: nothing is kept, the flows are read again. The stored answer is returned without reading the memory again.

Not in tests/unit/test_invariants.py: the CI runs that file alone, for the machine only (test_workflows.py).
No cloud call, no model call.
"""
from __future__ import annotations

from .fake_azure import open_flows


def _flow_cache_world(group):
    ip = "10.0.0.4"
    return {
        "vms": {"/vm": {"nics": ["/nic"]}},
        "nics": {"/nic": {"id": "/nic", "ips": [ip], "subnet": "/subnet", "nsg": None, "asgs": [group]}},
        "subnets": {"/subnet": {"nsg": "/nsg"}},
        "nsgs": {"/nsg": {"rules": {"deny-asg": {
            "priority": 100, "access": "Deny", "direction": "Inbound",
            "destination_port_range": "22", "destination_application_security_groups": ["/x/asg1"],
        }}}},
    }


def test_open_flows_same_text_different_groups(monkeypatch):
    from . import fake_azure as azure

    class Group:
        id = "/x/asg1"

        def __repr__(self):
            return repr({"id": self.id})

    monkeypatch.setattr(azure, "_FLOWS", {})
    plain = _flow_cache_world({"id": "/x/asg1"})
    model = _flow_cache_world(Group())
    probes = (("in", "10.0.0.5", 22),)

    assert repr(plain) == repr(model)
    assert open_flows(plain, "/vm", probes) == frozenset({("nic", "10.0.0.4", *probes[0])})
    assert azure._open_flows_read(model, "/vm", probes) == frozenset()
    assert open_flows(model, "/vm", probes) == frozenset()


def test_open_flows_mock_has_no_key():
    from unittest.mock import MagicMock

    from . import fake_azure as azure

    assert azure._read_by(_flow_cache_world(MagicMock()), "/vm", azure.PROBES) is None


def test_open_flows_plain_world_reads_once(monkeypatch):
    from . import fake_azure as azure

    world = _flow_cache_world({"id": "/x/asg1"})
    calls = 0
    read = azure._open_flows_read

    def counted(*args):
        nonlocal calls
        calls += 1
        return read(*args)

    monkeypatch.setattr(azure, "_FLOWS", {})
    monkeypatch.setattr(azure, "_open_flows_read", counted)
    assert azure._read_by(world, "/vm", azure.PROBES) is not None
    assert open_flows(world, "/vm") == open_flows(world, "/vm")
    assert calls == 1


def test_open_flows_returns_read_even_if_cache_is_cleared(monkeypatch):
    from . import fake_azure as azure

    class ClearingCache(dict):
        def __setitem__(self, key, value):
            super().__setitem__(key, value)
            self.clear()  # A clear between storing the answer and returning it.

    cache = ClearingCache()
    answer = frozenset({("nic", "10.0.0.4", "in", "10.0.0.5", 22)})

    def read(*args):
        cache.clear()
        return answer

    monkeypatch.setattr(azure, "_FLOWS", cache)
    monkeypatch.setattr(azure, "_open_flows_read", read)
    assert open_flows(_flow_cache_world("/x/asg1"), "/vm") is answer
    assert not cache
