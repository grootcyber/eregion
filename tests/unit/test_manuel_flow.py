"""MAN4 (#1403): the public manual opens on « How it works », marks a model where the code calls one,
and shows Glorfindel's flow under its diagram.

Held here:
- the overall diagram (``docs/manuel/index.html``) marks a step or a box as AI (``k-ia``) if, and only
  if, the code calls a model there: each mark names the file where it does (``data-model``), the file
  that ``docs/raisonnement.md`` §1.2 names for that use; every use of that table with a model is marked
  somewhere on the diagram, and none without;
- the flow (``docs/manuel/flow.json``, drawn by ``flow.js``): each stage names lots the manual has
  (``modules.yaml``), none of them a security lot; a part of the model names its file the same way;
  its texts in English, without any identifier; a switch it names is one of Glorfindel's;
- each step of Glorfindel on the diagram has its station in the manual, of the same nature;
- the page opens on « How it works », the rest folded in « Details », closed; the flow scrolls in its
  own frame, never the page; ``flow.js`` reads its two files only and writes no HTML.
The page's own rules (its policy, the public rule, its English) stay in tests/unit/test_manuel.py.
"""
from __future__ import annotations

import importlib.util
import json
import re
import sys
from html.parser import HTMLParser
from pathlib import Path

import pytest

from tests.unit import js_engine

ROOT = Path(__file__).resolve().parents[2]
MANUEL = ROOT / "docs" / "manuel"


def _load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


mn = _load("manuel")
cs = _load("console_shots")

DATA = mn.load((MANUEL / "modules.yaml").read_text(encoding="utf-8"))
FLOW_TEXT = (MANUEL / "flow.json").read_text(encoding="utf-8")
FLOW = json.loads(FLOW_TEXT)
HTML = (MANUEL / "index.html").read_text(encoding="utf-8")
JS = (MANUEL / "flow.js").read_text(encoding="utf-8")
CSS = (MANUEL / "manuel.css").read_text(encoding="utf-8")
STAGES = FLOW["stages"]
NODES = [n for s in STAGES for n in s["nodes"]]
KINDS = {"code", "ia", "garde", "humain"}


def _lots_of_the_manual() -> set[str]:
    return {lot for b in DATA["briques"] for lot in (b.get("lots") or [])}


def _model_uses() -> dict[str, str]:
    """docs/raisonnement.md §1.2: each use whose default model is not « aucun » → the file of its « Où »."""
    text = (ROOT / "docs" / "raisonnement.md").read_text(encoding="utf-8")
    table = text.split("| Usage | Où | Outil rendu | Modèle par défaut |", 1)[1].split("\n\n", 1)[0]
    uses = {}
    for row in table.strip().split("\n")[2:]:   # the rest of the header, then its rule
        cells = [c.strip() for c in row.strip().strip("|").split("|")]
        where = re.match(r"`([^`:]+)", cells[1])
        assert where, row
        if not cells[3].startswith("aucun"):
            uses[cells[0]] = where.group(1)
    return uses


class _Tags(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.tags: list[tuple[str, dict]] = []

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, {k: v or "" for k, v in attrs}))


def _tags():
    p = _Tags()
    p.feed(HTML)
    return p.tags


def _marked():
    """The diagram's AI marks: a step or a box of kind k-ia (a legend's swatch aside)."""
    out = []
    for tag, a in _tags():
        cls = a.get("class", "").split()
        if "k-ia" in cls and ("srow" in cls or "bx" in cls):
            out.append(a)
    return out


# ── the AI where the code calls a model, and only there ───────────────────────────────────

def test_the_reasoning_doc_names_the_uses_of_a_model():
    uses = _model_uses()
    assert {"La décision", "L'écriture d'une règle", "Le plan d'une campagne", "Le rapport IA0", "Le tri IA1"} <= set(uses)
    assert any(u.startswith("L'enquête") for u in uses), "ENQ5b: the enquiry calls the model in loop"
    assert not any("GLORFINDEL_MEMORY=cles" in u for u in uses), "the memory by keys calls no model"
    for path in uses.values():
        assert (ROOT / path).is_file(), path


def test_the_diagram_marks_a_model_where_the_code_calls_one_and_only_there():
    files = set(_model_uses().values())
    marked = _marked()
    assert marked, "the diagram has AI marks"
    on_page = set()
    for a in marked:
        tokens = a.get("data-model", "").split()
        assert tokens, f"an AI mark names the file where the code calls the model: {a}"
        on_page |= set(tokens)
    assert on_page <= files, on_page - files      # no mark without a use of the table
    assert files <= on_page, files - on_page      # and no use without its mark (the reverse)
    for tag, a in _tags():   # a file named only on an AI mark
        if "data-model" in a:
            assert "k-ia" in a.get("class", "").split(), a


def test_the_flow_marks_a_model_where_the_code_calls_one_and_only_there():
    files = set(_model_uses().values())
    for n in NODES:
        if n["kind"] == "ia":
            assert n.get("model") in files, n["id"]
        else:
            assert "model" not in n, n["id"]
    for s in STAGES:
        assert (s["kind"] == "ia") == any(n["kind"] == "ia" for n in s["nodes"]), s["id"]
    # Both ways, every use of a model by Glorfindel that the table lists: none missing from the flow, none more.
    glorfindel = {f for f in files if f.startswith("glorfindel/")}
    assert len(glorfindel) >= 4
    assert {n["model"] for n in NODES if n["kind"] == "ia"} == glorfindel


def test_each_step_of_glorfindel_has_its_station_of_the_same_nature():
    postes = {p["id"]: p for p in DATA["postes"]}
    rows = re.findall(r'<div class="srow k-(\w+)"[^>]*>.*?data-slot="([a-z-]+)"', HTML)
    assert [slot for _, slot in rows] == ["g-detecter", "g-porte", "g-enqueter", "g-decider", "g-garder",
                                          "g-agir", "g-verifier", "g-apprendre"]
    for kind, slot in rows:
        assert postes[slot]["nature"] == kind, slot
    loop = [p["id"] for p in DATA["postes"] if p.get("chaine") == "The loop"]
    assert loop == [slot for _, slot in rows]   # the stations in the diagram's order
    # The gate and learning hold their bricks; investigate calls the model.
    held = {b["poste"] for b in DATA["briques"]}
    assert {"g-porte", "g-apprendre"} <= held
    assert postes["g-enqueter"]["nature"] == "ia"


# ── the flow ───────────────────────────────────────────────────────────────────────────

def test_every_stage_of_the_flow_names_lots_the_manual_has():
    known = _lots_of_the_manual()
    for s in STAGES:
        assert s["lots"], s["id"]
        for lot in s["lots"] + [lot for n in s["nodes"] for lot in n.get("lots", [])]:
            assert lot in known, (s["id"], lot)
            assert not mn.sensible({"lots": [lot]}), (s["id"], lot)   # a security lot: never named here


def test_the_flow_holds_its_shape():
    ids = [n["id"] for n in NODES]
    assert len(ids) == len(set(ids)) and len({s["id"] for s in STAGES}) == len(STAGES)
    for s in STAGES:
        assert s["kind"] in KINDS and s["name"] and 1 <= len(s["gist"]) <= 4, s["id"]
        mine = {n["id"]: n for n in s["nodes"]}
        assert s["spine"] and all(mine[i]["row"] == "m" for i in s["spine"]), s["id"]
        for n in s["nodes"]:
            assert n["kind"] in KINDS and n["row"] in ("m", "u", "d") and 0 <= n["col"] < 8, n["id"]
            assert n["title"] and n["lines"] and all(len(line) <= 30 for line in n["lines"]), n["id"]
            assert set(n) <= {"id", "col", "row", "kind", "title", "lines", "lots", "model", "switch", "state"}, n["id"]
            assert n.get("state", "coming") == "coming", n["id"]
        places = [(n["col"], n["row"]) for n in s["nodes"]]
        assert len(places) == len(set(places)), s["id"]   # no two parts on one place
        for a in s["arrows"]:
            assert a[0] in mine and a[2] in mine and a[1] in "lrtb" and a[3] in "lrtb", a
        assert all(len(line) <= 26 for line in s["gist"]), s["id"]
    every = set(ids)
    assert FLOW["returns_from"] in every and all(r["to"] in every for r in FLOW["returns"])
    assert FLOW["probe"]["from"] in every and FLOW["probe"]["to"] in every


def test_a_switch_the_flow_names_is_glorfindel_s():
    source = "".join(p.read_text(encoding="utf-8") for p in (ROOT / "glorfindel").rglob("*.py"))
    switches = {n["switch"] for n in NODES if "switch" in n}
    assert switches >= {"GLORFINDEL_ENQUIRY", "GLORFINDEL_ENQUIRY_LEARNED", "GLORFINDEL_MEMORY"}
    for name in switches:
        assert f'"{name}"' in source, name


def test_what_is_coming_names_no_lot():
    """A part not on main yet (the corroboration) says « coming », without its lots: it is a security
    lot, whose name the public manual never shows."""
    coming = [n for n in NODES if n.get("state") == "coming"]
    assert [n["id"] for n in coming] == ["r-corroboration"]
    assert all("lots" not in n and "switch" not in n for n in coming)


def test_the_flow_s_texts_are_public_and_in_english():
    texts = [FLOW["about"], FLOW["probe"]["label"], *(r["label"] for r in FLOW["returns"])]
    for s in STAGES:
        texts += [s["name"], *s["gist"]]
        for n in s["nodes"]:
            texts += [n["title"], *n["lines"]]
    for t in texts:
        assert not mn.FRENCH.search(t), t
        assert not mn.SENSIBLE.search(t), t
    assert cs.identifiers(FLOW_TEXT) == []
    strings = re.findall(r'"([^"\n]*)"|`([^`\n]*)`', JS)
    said = [x for pair in strings for x in pair if x]
    assert not [x for x in said if re.search(r"[àâçéèêëîïôûùüœ«»]", x)], "the script's text"


# ── the page ───────────────────────────────────────────────────────────────────────────

def test_the_page_opens_on_how_it_works_and_folds_the_rest():
    body = HTML.split("<body>", 1)[1]
    header_end = body.index("</header>")
    how = body.index('<section aria-labelledby="h-dia">')
    assert body[header_end:how].strip() == "</header>"         # nothing between the header and it
    inside = body.index('id="h-inside"')
    details = body.index('<details class="more"')
    assert how < inside < body.index("</section>", how) < details   # the flow inside How it works
    folded = body[details:body.index("</details>")]
    assert "<details class=\"more\" id=\"more\">" in folded           # closed: no « open »
    for part in ('id="bench"', 'id="plan"', 'id="tl"', 'id="steps"', 'class="pub-note"'):
        assert part in folded, part
        assert body.count(part) == 1, part
    assert "<summary>" in folded and "Details" in folded


def test_the_flow_scrolls_in_its_frame_never_the_page():
    assert re.search(r'<div class="flow-frame" id="flow-scroll"[^>]*>\s*<svg class="flow-svg" id="flow-svg"', HTML)
    frame = re.search(r"\.flow-frame \{([^}]*)\}", CSS).group(1)
    assert "overflow-x: auto" in frame and "max-width: 100%" in frame and "min-width: 0" in frame
    assert re.search(r"svg\.flow-svg \{[^}]*max-width: none", CSS)
    assert re.search(r"\.inside \{[^}]*min-width: 0", CSS)
    assert re.search(r"details\.more \{[^}]*min-width: 0", CSS)
    for kind in KINDS:   # the theme's colours, light and dark: the manual's own tokens
        assert re.search(rf"\.f-box(\.k-{kind})? \{{[^}}]*var\(--k-", CSS) or kind == "code", kind
    assert "f-box.k-ia" in CSS and "f-box.k-garde" in CSS and "f-box.k-humain" in CSS


def test_the_page_runs_flow_js_which_reads_its_files_only_and_writes_no_html():
    assert [a["src"] for t, a in _tags() if t == "script"] == ["manuel.js", "flow.js"]
    for sink in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "eval(", "new Function",
                 "setAttribute(\"style\"", ".style.", "srcdoc", "href"):
        assert sink not in JS, sink
    assert sorted(re.findall(r'getJSON\("([^"]+)"\)', JS)) == ["flow.json", "modules.json"]
    assert re.findall(r"fetch\(([^,)]+)", JS) == ["url"]
    assert set(re.findall(r"https?://[^\s\"'`]+", JS)) == {"http://www.w3.org/2000/svg"}   # a namespace, never fetched
    assert 'const KINDS = new Set(["code", "ia", "garde", "humain"]);' in JS
    assert "Authorization" not in JS and "headers" not in JS


@pytest.mark.parametrize("name", ["flow.js", "flow.json"])
def test_the_flow_s_files_are_served_with_the_page(name):
    assert (MANUEL / name).is_file()


def test_toggling_a_stage_with_the_keyboard_keeps_focus():
    harness = """
{
  const body = {};
  const document = { activeElement: body };
  class Element {
    children = [];
    attrs = {};
    listeners = {};
    setAttribute(name, value) { this.attrs[name] = value; }
    addEventListener(type, handler) { this.listeners[type] = handler; }
    append(...children) { this.children.push(...children); }
    replaceChildren(...children) {
      if (this.contains(document.activeElement)) document.activeElement = body;
      this.children = children;
    }
    contains(node) { return this === node || this.children.some(child => child.contains(node)); }
    focus(options) {
      if (svg.contains(this) && this.attrs.tabindex === "0") document.activeElement = this;
      this.focusOptions = options;
    }
    *descendants() {
      for (const child of this.children) {
        yield child;
        yield* child.descendants();
      }
    }
  }
  const ids = ["flow-svg", "flow-scroll", "flow-range", "flow-all", "flow-chips", "flow-msg"];
  const elements = Object.fromEntries(ids.map(id => [id, new Element()]));
  const svg = elements["flow-svg"], frame = elements["flow-scroll"];
  Object.assign(frame, { scrollLeft: 0, scrollWidth: 2000, clientWidth: 400,
    scrollTo({ left }) { this.scrollLeft = left; } });
  document.getElementById = id => elements[id];
  document.createElement = document.createElementNS = () => new Element();
  const window = {};
  const fetch = async url => ({ ok: true, json: async () => files[url] });
"""
    exercise = """
  setTimeout(() => {
    const stage = () => [...svg.descendants()].find(el => el.attrs["aria-label"]?.startsWith("2 · "));
    stage().focus();
    for (const [key, expanded] of [["Enter", "true"], [" ", "false"]]) {
      const before = stage();
      let prevented = false;
      before.listeners.keydown({ key, preventDefault() { prevented = true; } });
      const after = stage();
      if (!prevented || before === after || svg.contains(before) || after.attrs["aria-expanded"] !== expanded) {
        throw new Error("The keyboard must redraw and toggle the stage");
      }
      if (document.activeElement !== after || after.attrs.role !== "button" || !after.focusOptions?.preventScroll) {
        throw new Error("The redrawn stage button must regain focus without scrolling");
      }
    }
    emit("ok");
  }, 0);
}
"""
    files = json.dumps({"flow.json": FLOW, "modules.json": {"briques": []}})
    assert js_engine.run(f"const files = {files};\n" + harness + JS + "\n" + exercise, timeout=10) == "ok"
