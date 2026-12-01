"""SITE1 (#1438): Glorfindel's page shown on the public site and in the README — its captures come from the sample
data and the sample's cards, and from nothing else.

The renderer (``scripts/console_shots_glorfindel.py``) needs a Chromium: the CI never runs it. These tests read what
it guards, without a browser, Azure or a model: the cards and their identifiers, the server writing them only once it
is refused nowhere, the cards written as the watch writes them, the images bound to the sample and the cards
(``docs/images/glorfindel/shots.json``), and the pages that show them.
"""
from __future__ import annotations

import copy
import hashlib
import importlib.util
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
_spec = importlib.util.spec_from_file_location("console_shots_glorfindel", ROOT / "scripts" / "console_shots_glorfindel.py")
g = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(g)
cs = g.cs

SAMPLE = json.loads(cs.SAMPLE.read_text(encoding="utf-8"))
CARDS = json.loads(g.CARDS.read_text(encoding="utf-8"))
IMAGES = ROOT / "docs" / "images" / "glorfindel"


def test_the_cards_name_the_sample_s_targets_and_carry_no_identifier():
    assert g.cards_refusal(CARDS, SAMPLE) == ""
    assert cs.identifiers(g.CARDS.read_text(encoding="utf-8")) == []
    assert any(c["on"].startswith("group:") for c in CARDS["cards"])          # the group's own card: its sun


@pytest.mark.parametrize(("change", "said"), [
    (lambda c: c["cards"][0].update(on="vm-prod-payments-01"), "neither a VM nor the group"),
    (lambda c: c["cards"][0].update(on="group:rg-prod"), "neither a VM nor the group"),
    (lambda c: c["cards"][0].update(reason="A shell talking to 10.20.30.40:4444."), "10.20.30.40"),
    (lambda c: c["cards"][1].update(rule_name="probe.contoso.internal"), "contoso.internal"),
    (lambda c: c.update(cards=[]), "no « cards » list"),
])
def test_a_card_outside_the_sample_or_with_a_real_identifier_is_refused(change, said):
    """M9002: a card on a VM of no sample — a real one's name — shown on the public site."""
    cards = copy.deepcopy(CARDS)
    change(cards)
    assert said in g.cards_refusal(cards, SAMPLE)


def test_the_script_refuses_before_it_serves_or_renders(tmp_path, monkeypatch, capsys):
    bad = copy.deepcopy(CARDS)
    bad["cards"][0]["on"] = "vm-prod-payments-01"
    path = tmp_path / "cards.json"
    path.write_text(json.dumps(bad), encoding="utf-8")
    monkeypatch.setattr(g, "CARDS", path)
    served = []
    monkeypatch.setattr(cs, "serve", lambda *a, **k: served.append(a) or 0)
    assert g.main(["--serve", str(tmp_path)]) == 2 and served == []
    assert "refused — a card on neither a VM nor the group" in capsys.readouterr().err


def test_the_cards_are_written_as_the_watch_writes_them():
    """In the server's HOME (here the test's: conftest), by glorfindel/escalations.py — the group's card on the
    group, each VM's on the sample's resource id."""
    from glorfindel import escalations
    assert g.seed(CARDS, SAMPLE) == len(CARDS["cards"])
    written = escalations.all_escalations()
    assert len(written) == len(CARDS["cards"])
    group = next(e for e in written if (e.get("target") or {}).get("kind") == "resource_group")
    assert group["resource_id"] == "/subscriptions/00000000-0000-0000-0000-000000000000/resourceGroups/rg-celebrimbor"
    vms = {cs.resource_id(SAMPLE, t) for t in SAMPLE["targets"]}
    assert {e["resource_id"] for e in written if e is not group} <= vms


def test_the_server_writes_the_cards_only_once_refused_nowhere(tmp_path, capsys):
    """M9003: the cards written before the server's refusal — in a HOME that is not the throwaway one."""
    work = tmp_path / "w"
    cs.materialize(SAMPLE, work)
    seeded = []
    assert cs.serve(work, 0, seed=lambda: seeded.append(1)) == 2           # this process's HOME: not the sample's
    assert seeded == [] and "refused" in capsys.readouterr().err


def test_the_images_are_the_sample_s_and_the_cards_and_small_enough():
    manifest = json.loads((IMAGES / cs.MANIFEST).read_text(encoding="utf-8"))
    assert manifest["sample_sha256"] == cs.sha256(cs.SAMPLE), "the sample changed: python scripts/console_shots_glorfindel.py"
    assert manifest["cards_sha256"] == cs.sha256(g.CARDS), "the cards changed: python scripts/console_shots_glorfindel.py"
    assert sorted(manifest["images"]) == ["bubble.webp", "phone.webp", "sky.webp"]
    for name, digest in manifest["images"].items():
        data = (IMAGES / name).read_bytes()
        assert hashlib.sha256(data).hexdigest() == digest, f"{name} is not the one rendered"
        assert data[:4] == b"RIFF" and data[8:12] == b"WEBP" and len(data) <= cs.MAX_PNG, name
    assert sorted(p.name for p in IMAGES.iterdir()) == sorted([*manifest["images"], cs.MANIFEST])


def test_the_readme_and_the_site_show_the_sky_in_english():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    site = (ROOT / "docs" / "index.html").read_text(encoding="utf-8")
    assert "](docs/images/glorfindel/sky.webp)" in readme and "console-overview.png" not in readme
    assert 'src="images/glorfindel/sky.webp"' in site and 'src="images/glorfindel/phone.webp"' in site
    assert "console-overview.png" not in site and not (ROOT / "docs" / "images" / "console-overview.png").exists()
    for text in (readme, site):
        assert cs.identifiers(text.split("glorfindel/sky.webp", 1)[1][:1500]) == []
