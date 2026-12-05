"""The technique catalogue as the console lists it (CTR4b, #1760): ``/api/catalog``, the
coverage, the exercises and the plans read it here.

Techniques and faults, every resource type (planned ones too), each entry under the same keys.
A catalogue unreadable, or of another major than the console's (``catalog_refusal``, CTR4), is
read as nothing: its ``error`` says why, its ``entries`` are empty — never a format it does not
know read as its own. Out of ``api.py``, which imports it under the same name."""
from __future__ import annotations


def _catalog_entries(kind: str = "") -> dict:
    """The technique catalog, techniques and faults, every resource type (planned ones too);
    ``kind=technique`` (Annatar's) or ``kind=fault`` (Gothmog's) keeps one of them."""
    import yaml
    from eregion_core.experiment import CATALOG, catalog_refusal
    try:
        data = yaml.safe_load(CATALOG.read_text(encoding="utf-8")) or {}
    except (OSError, yaml.YAMLError) as exc:
        return {"error": f"catalog unreadable: {exc}", "entries": []}
    refusal = catalog_refusal(data)      # CTR4: another major, nothing of it read
    if refusal:
        return {"error": f"catalog refused: {refusal}", "entries": []}
    entries = []
    for rtype, body in (data.get("resource_types") or {}).items():
        for entry_kind, key in (("technique", "techniques"), ("fault", "faults")):
            if kind and kind != entry_kind:
                continue
            for e in (body or {}).get(key) or []:
                if not isinstance(e, dict):
                    continue
                entries.append({
                    "resource_type": rtype, "kind": entry_kind,
                    "id": str(e.get("ttp") or e.get("id") or ""),
                    "name": e.get("name", ""), "tactic": e.get("tactic", ""),
                    "status": e.get("status", ""), "destructive": bool(e.get("destructive")),
                    "engine": e.get("engine") or "local-script",
                    "log_source": e.get("log_source", ""),
                    "expected_latency_s": e.get("expected_latency_s"),
                })
    return {"entries": entries}

