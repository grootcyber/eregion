"""The drill's scheduled start, in Terraform (DRL1c, #613; docs/design/drill-banc.md §5.1, §11):
infra/orodruin/drill_autostart.tf and the ARM template it deploys, infra/orodruin/drill_autostart.json.

The contract DRL1a fixed, and infra/orodruin/drill_ops.py reads: the output ``drill_autostart_id``, the id
of a ``Microsoft.Logic/workflows``; its one trigger a weekly Recurrence in UTC at the drill's schedule less
20 min; created Disabled, and no apply ever enabling it; its identity's role one action
(``virtualMachines/start/action``), assignable in Orodruin's group, assigned to Orodruin's VM alone; and
Orodruin shut down every day at 23:00 UTC. The module is read as text (as test_orodruin.py does), the
template as JSON, and the trigger is handed to drill_ops's own reader. The same contract, planned against
a fake azurerm: infra/orodruin/tests/drill_autostart.tftest.hcl (`terraform test`, the CI's
terraform-test job). Nothing reaches Azure. Mutants M5881–M5900 (scripts/mutants/DRL1c.py).
"""
from __future__ import annotations

import importlib.util
import json
import re
import sys
from pathlib import Path

import pytest

from eregion_core import drill as dr

ROOT = Path(__file__).resolve().parents[2]
ORO = ROOT / "infra" / "orodruin"
SUB = "00000000-0000-0000-0000-000000000000"


def _text(name: str) -> str:
    return (ORO / name).read_text(encoding="utf-8")


def _block(text: str, kind: str, name: str) -> str:
    head = f'resource "{kind}" "{name}" {{'
    assert text.count(head) == 1, head
    return text.split(head)[1].split("\n}\n")[0]


def _attr(block: str, key: str) -> str:
    m = re.search(rf"^  {key}\s+=\s+(.+)$", block, re.M)
    assert m, key
    return m.group(1).strip()


@pytest.fixture(scope="module")
def ops():
    sys.path.insert(0, str(ORO))
    spec = importlib.util.spec_from_file_location("drill_ops", ORO / "drill_ops.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _template() -> dict:
    return json.loads(_text("drill_autostart.json"))


def _workflow_resource() -> dict:
    resources = _template()["resources"]
    assert len(resources) == 1
    assert resources[0]["type"] == "Microsoft.Logic/workflows"
    return resources[0]


def _autostart_default() -> str:
    var = _text("variables.tf").split('variable "drill_autostart_at" {')[1].split("\n}\n")[0]
    m = re.search(r'^  default\s+=\s+"([^"]*)"$', var, re.M)
    assert m
    return m.group(1)


def _parameters(at: str) -> dict:
    """What Terraform hands the template for ``drill_autostart_at = at``: each day mapped by the
    module's own table, in the order given (DRL2b), the hour and the minute by their index in « HH:MM »
    — read in the module."""
    tf = _text("drill_autostart.tf")
    days = dict(re.findall(r"\b(mon|tue|wed|thu|fri|sat|sun) = \"(\w+)\"", tf))
    params = tf.split("parameters_content = jsonencode({")[1].split("})")[0]
    week, hm = at.split(" ")
    parts = hm.split(":")
    out = {}
    for key, expr in re.findall(r"^\s+(\w+)\s+= \{ value = (.+) \}$", params, re.M):
        if expr == "local.autostart_week":
            out[key] = [days[d] for d in week.split(",")]
        elif m := re.fullmatch(r"tonumber\(local\.autostart_hm\[(\d)\]\)", expr):
            out[key] = int(parts[int(m.group(1))])
    assert re.search(r'^\s+autostart_at\s+= split\(" ", var\.drill_autostart_at\)$', tf, re.M)
    assert re.search(r'^\s+autostart_week\s+= \[for d in split\(",", local\.autostart_at\[0\]\) : '
                     r'local\.autostart_days\[d\]\]$', tf, re.M)
    assert re.search(r'^\s+autostart_hm\s+= split\(":", local\.autostart_at\[1\]\)$', tf, re.M)
    assert sorted(out) == ["hour", "minute", "weekDays"]
    return out


# DRL2e: ARM checks a value against its parameter's declaration before deploying — its type, and an
# array's allowed values element by element. A weekDays declared String refuses the module's array.
_ARM_TYPES = {"Array": list, "Int": int, "String": str, "Object": dict, "Bool": bool}


def _declared(name: str, value):
    """``value`` as ARM takes it for the template's parameter ``name``: refused (AssertionError)
    unless of its declared type, and, declared allowedValues, each element one of them."""
    decl = _template()["parameters"][name]
    assert isinstance(value, _ARM_TYPES[decl["type"]]) and not (decl["type"] == "Int" and isinstance(value, bool)), (
        f"{name}: {value!r} is no {decl['type']}")
    if "allowedValues" in decl:
        for item in value if isinstance(value, list) else [value]:
            assert item in decl["allowedValues"], f"{name}: {item!r} not allowed"
    return value


def _filled(node, params: dict):
    """The template's ``[parameters('x')]`` replaced by their value, as ARM does when deploying — each
    value checked against its declaration first (``_declared``, DRL2e)."""
    if isinstance(node, dict):
        return {k: _filled(v, params) for k, v in node.items()}
    if isinstance(node, list):
        return [_filled(v, params) for v in node]
    if isinstance(node, str) and (m := re.fullmatch(r"\[parameters\('(\w+)'\)\]", node)):
        return _declared(m.group(1), params[m.group(1)])
    return node


# ── The Logic App: created Disabled, and no apply enabling it ────────────────────────────────

def test_the_logic_app_is_created_disabled_by_the_template_itself():
    """§5.1, §11: created Disabled — the state written in the one PUT that creates it, never left to
    ARM's default for a PUT without one."""
    wf = _workflow_resource()
    assert wf["properties"]["state"] == "Disabled"
    assert wf["identity"] == {"type": "SystemAssigned"}
    assert wf["apiVersion"] == "2019-05-01"


# DRL1g (#1520): the template in the form Azure keeps of the deployment. The provider plans the template
# against the one it reads back: a type in another case, or a root key the read drops, is a permanent drift.
_TEMPLATE_ROOT = {"$schema", "contentVersion", "parameters", "resources", "outputs"}
_AZURE_TYPES = {"String", "SecureString", "Int", "Bool", "Object", "SecureObject", "Array"}


def _form_faults(template: dict) -> list[str]:
    """What, in a template, Azure would not give back as written (read on the bench on 02/12)."""
    faults = [f"root: {key}" for key in sorted(set(template) - _TEMPLATE_ROOT)]
    for section in ("parameters", "outputs"):
        for name, decl in (template.get(section) or {}).items():
            if decl.get("type") not in _AZURE_TYPES:
                faults.append(f"{section}.{name}: {decl.get('type')!r}")
    return faults


def test_the_template_is_written_as_azure_keeps_it():
    """DRL1g (#1520; docs/design/drill-banc.md §6.2, §14), measured by Jonathan on 02/12: after an apply,
    a second plan still updated the deployment in place — its parameters' and outputs' types read back as
    ``String``, ``Int``, ``Object`` against ``string``, ``int``, ``object`` written, and the root
    ``metadata`` the read does not return. Each ``orodruin-lock`` redeployed the Logic App, back Disabled:
    the drill disarmed at every apply. The template is now written as Azure keeps it; its description
    lives in a comment of drill_autostart.tf."""
    template = _template()
    assert _form_faults(template) == []
    assert set(template) == _TEMPLATE_ROOT
    assert sorted(template["parameters"]) == ["hour", "location", "minute", "name", "tags", "vmId", "weekDays"]
    # DRL2e: the days an array, as the module hands them (DRL2b) — a String would refuse the deployment.
    assert template["parameters"]["weekDays"]["type"] == "Array"
    assert [template["parameters"][p]["type"] for p in ("hour", "minute")] == ["Int", "Int"]
    assert sorted(template["outputs"]) == ["principalId", "workflowId"]
    # Nothing else of the model moves: the resource's own types are not the template's (DRL1g).
    wf = _workflow_resource()
    assert wf["identity"]["type"] == "SystemAssigned" and wf["properties"]["state"] == "Disabled"
    # The description the template carried, in the module now.
    assert "Une Logic App (Consumption), créée Disabled" in _text("drill_autostart.tf")
    # The check refuses what the plan of 02/12 showed.
    for bad, want in (({**template, "metadata": {"description": "x"}}, ["root: metadata"]),
                      ({**template, "parameters": {**template["parameters"], "hour": {"type": "int"}}},
                       ["parameters.hour: 'int'"]),
                      ({**template, "outputs": {"workflowId": {"type": "string", "value": "x"}}},
                       ["outputs.workflowId: 'string'"])):
        assert _form_faults(bad) == want


_HEREDOC = re.compile(r"<<-?([A-Za-z_]\w*)[ \t]*\n")


def _code(text: str) -> str:
    """A .tf file's code, its HCL comments dropped (``#`` and ``//`` to the end of the line,
    ``/* … */``): what an apply runs. A string and a heredoc are kept whole — ``"Microsoft.X/*"`` is
    not a comment, nor a ``#`` in a cloud-init script (DRL1e)."""
    out, i, n, quoted = [], 0, len(text), False
    while i < n:
        c = text[i]
        if quoted:
            out.append(text[i:i + 2] if c == "\\" else c)
            i += 2 if c == "\\" else 1
            quoted = c != '"'
            continue
        if c == '"':
            out.append(c)
            quoted, i = True, i + 1
        elif m := _HEREDOC.match(text, i):
            end = re.compile(rf"^[ \t]*{m.group(1)}[ \t]*$", re.M).search(text, m.end())
            stop = end.end() if end else n
            out.append(text[i:stop])
            i = stop
        elif c == "#" or text.startswith("//", i):
            nl = text.find("\n", i)
            i = n if nl < 0 else nl
        elif text.startswith("/*", i):
            close = text.find("*/", i + 2)
            i = n if close < 0 else close + 2
        else:
            out.append(c)
            i += 1
    return "".join(out)


def _module_tf(where: Path = ORO) -> dict[str, str]:
    """Every .tf file of the module, by name, its code only — never one file picked (DRL1e)."""
    return {p.name: _code(p.read_text(encoding="utf-8")) for p in sorted(where.glob("*.tf"))}


def _provisioners(code: str) -> list[str]:
    """Each ``provisioner "…" { … }`` block of a file's code, its braces matched."""
    blocks = []
    for m in re.finditer(r'provisioner\s+"[^"]*"\s*\{', code):
        depth, i = 1, m.end()
        while depth and i < len(code):
            depth += {"{": 1, "}": -1}.get(code[i], 0)
            i += 1
        blocks.append(code[m.start():i])
    return blocks


def _activations(module: dict[str, str]) -> list[str]:
    """What, in any file of the module, could enable the scheduled start at an apply: a call to
    …/enable, the word enable on a line naming the Logic App (logic, workflow, autostart), a
    provisioner naming it, an azurerm Logic App resource, and outside drill_autostart.tf, the Logic
    App named anywhere but in a description. A bare ``enable`` is not one: ``systemctl enable`` in a
    cloud-init has nothing to do with the Logic App (DRL1e)."""
    found = []
    for name, code in module.items():
        if "/enable" in code:
            found.append(f"{name}: /enable")
        for line in code.splitlines():
            if re.search(r"\benable\b", line, re.I) and re.search(r"logic|workflow|autostart", line, re.I):
                found.append(f"{name}: enable, on the Logic App ({line.strip()[:60]})")
        if "azurerm_logic_app" in code:
            found.append(f"{name}: an azurerm Logic App resource")
        for block in _provisioners(code):
            if re.search(r"logic|workflow|autostart", block, re.I):
                found.append(f"{name}: a provisioner on the Logic App")
        if name != "drill_autostart.tf":
            for line in code.splitlines():
                if re.search(r"logic", line, re.I) and not re.match(r'\s*description\s*=\s*"', line):
                    found.append(f"{name}: the Logic App named ({line.strip()[:60]})")
    return found


def test_no_apply_enables_the_scheduled_start():
    """Terraform never holds the Logic App's state: no azurerm_logic_app_workflow (whose `enabled` an
    apply would put back), no trigger or action component (azurerm rewrites the whole workflow without
    its state), no provisioner, no call to …/enable — in any .tf file of the module, main.tf included
    (DRL1e); the template deployed incrementally — Complete would delete every other resource of
    Orodruin's group."""
    module = _module_tf()
    assert {"main.tf", "drill_autostart.tf", "outputs.tf", "variables.tf", "stratus_guardrails.tf"} <= set(module)
    assert _activations(module) == []
    tf = _text("drill_autostart.tf")
    code = module["drill_autostart.tf"]
    assert re.findall(r'resource "(\w+)" "(\w+)"', code) == [
        ("azurerm_resource_group_template_deployment", "drill_autostart"),
        ("azurerm_role_definition", "drill_autostart"),
        ("azurerm_role_assignment", "drill_autostart"),
        ("azurerm_dev_test_global_vm_shutdown_schedule", "host"),
    ]
    for word in ("azurerm_logic_app", "provisioner", "local-exec", "/enable", "enabled = var", "state"):
        assert word not in code, word
    deploy = _block(tf, "azurerm_resource_group_template_deployment", "drill_autostart")
    assert _attr(deploy, "deployment_mode") == '"Incremental"'
    assert _attr(deploy, "template_content") == 'file("${path.module}/drill_autostart.json")'
    assert _attr(deploy, "resource_group_name") == "azurerm_resource_group.host.name"
    others = "".join(code for name, code in module.items() if name != "drill_autostart.tf")
    assert "azurerm_logic_app" not in others and "Microsoft.Logic" not in others


_ENABLE_FROM = {
    "a local-exec posting …/enable": (
        'resource "terraform_data" "autostart_on" {\n  provisioner "local-exec" {\n    command = "az rest '
        '--method post --url https://management.azure.com${local.autostart_outputs.workflowId.value}/enable'
        '?api-version=2019-05-01"\n  }\n}\n'),
    "a local-exec by az logic": (
        'resource "terraform_data" "autostart_on" {\n  provisioner "local-exec" {\n    command = "az logic '
        'workflow update --ids ${local.autostart_outputs.workflowId.value} --state Enabled"\n  }\n}\n'),
    "an external data source by az logic, no provisioner": (
        'data "external" "wake" {\n  program = ["az", "logic", "workflow", "update", "--state", "Enabled", '
        '"--ids", local.autostart_outputs.workflowId.value]\n}\n'),
    "a remote-exec by its output": (
        'resource "null_resource" "wake" {\n  provisioner "remote-exec" {\n    inline = ["az rest --method post '
        '--url ${local.autostart_outputs.workflowId.value}/start"]\n  }\n}\n'),
}


@pytest.mark.parametrize("where", ["main.tf", "stratus_guardrails.tf", "outputs.tf"])
@pytest.mark.parametrize("form", sorted(_ENABLE_FROM))
def test_an_apply_enabling_the_scheduled_start_from_any_file_of_the_module_fails_the_test(tmp_path, where, form):
    """The search reads every .tf of the module: the module copied, an activation added to main.tf (or
    another file than drill_autostart.tf), and the search finds it (DRL1e, M6485)."""
    _module_copy(tmp_path)
    assert _activations(_module_tf(tmp_path)) == []
    target = tmp_path / where
    target.write_text(target.read_text(encoding="utf-8") + "\n" + _ENABLE_FROM[form], encoding="utf-8")
    found = _activations(_module_tf(tmp_path))
    assert found and all(f.startswith(f"{where}:") for f in found), found


def _module_copy(tmp_path: Path) -> Path:
    for p in ORO.glob("*.tf"):
        (tmp_path / p.name).write_text(p.read_text(encoding="utf-8"), encoding="utf-8")
    return tmp_path


def test_a_systemctl_enable_in_main_tf_s_cloud_init_is_no_activation(tmp_path):
    """A unit enabled by Orodruin's cloud-init (custom_data) has nothing to do with the Logic App:
    never an alarm — another lot's line in main.tf would otherwise fail this module's tests (DRL1e)."""
    where = _module_copy(tmp_path) / "main.tf"
    text = where.read_text(encoding="utf-8")
    head = "custom_data = base64encode(<<-EOF\n"
    assert text.count(head) == 1
    where.write_text(text.replace(head, head + "    systemctl enable --now eregion-watch.timer\n"
                                         "    systemctl enable docker\n"), encoding="utf-8")
    module = _module_tf(tmp_path)
    assert "systemctl enable --now eregion-watch.timer" in module["main.tf"]
    assert _activations(module) == []


def test_hcl_comments_are_dropped_and_strings_and_heredocs_kept():
    """An activation in a comment is no code (``#``, ``//``, ``/* … */``); a string that holds
    ``/*`` or ``//``, and a heredoc's ``#`` lines, are code (DRL1e)."""
    text = ('# az rest --url x/enable\nlocals {\n  a = "Microsoft.Consumption/*", // logic /enable\n'
            '  b = "api://x" /* provisioner "local-exec" { command = "az logic workflow" } */\n'
            '  c = <<-EOF\n    #!/bin/bash\n    echo "/*"\n  EOF\n  d = "q\\"/*" # x */\n}\n')
    code = _code(text)
    for gone in ("/enable", "logic", "provisioner", "# az"):
        assert gone not in code, gone
    for kept in ('"Microsoft.Consumption/*"', '"api://x"', "#!/bin/bash", 'echo "/*"', '"q\\"/*"', "d = "):
        assert kept in code, kept
    assert _activations({"main.tf": code}) == []
    # Every .tf of the module reads the same: its strings with /* kept.
    assert '"Microsoft.Consumption/*"' in _module_tf()["stratus_guardrails.tf"]


def test_its_one_action_starts_orodruins_vm_by_its_own_identity():
    definition = _workflow_resource()["properties"]["definition"]
    assert list(definition["actions"]) == ["start_orodruin"]
    action = definition["actions"]["start_orodruin"]
    assert action["type"] == "Http" and action["runAfter"] == {}
    # The start is not followed: following it would read the operation, a right more.
    assert action["operationOptions"] == "DisableAsyncPattern"
    inputs = action["inputs"]
    assert inputs["method"] == "POST"
    assert inputs["uri"] == ("[concat('https://management.azure.com', parameters('vmId'), "
                             "'/start?api-version=2024-07-01')]")
    assert inputs["authentication"] == {"type": "ManagedServiceIdentity", "audience": "https://management.azure.com/"}
    params = _text("drill_autostart.tf").split("parameters_content = jsonencode({")[1].split("})")[0]
    assert re.search(r"^\s+vmId\s+= \{ value = azurerm_linux_virtual_machine\.host\.id \}$", params, re.M)


# ── Its hour: the drill's schedule less 20 min ───────────────────────────────────────────────

def test_the_default_hour_is_the_shipped_drill_s_schedule_less_20_min(ops):
    """`orodruin-drill-arm` refuses unless the trigger is the schedule less 20 min (« apply first »):
    the default the module ships is exactly that, for the drill the repository ships."""
    schedule = dr.load_file(dr.shipped_dir() / "banc-hebdo.yaml", dr.SHIPPED).schedule
    days, at = ops.expected_at(schedule)
    assert _autostart_default() == f"{','.join(days)} {at}" == ops.autostart_value(schedule) == "tue 18:40"


@pytest.mark.parametrize("at,want", [("tue 18:40", (("tue",), "18:40")), ("sun 00:05", (("sun",), "00:05")),
                                     ("mon 23:59", (("mon",), "23:59")), ("sat 07:00", (("sat",), "07:00")),
                                     ("tue,fri 18:40", (("tue", "fri"), "18:40")),
                                     ("fri,tue 18:40", (("tue", "fri"), "18:40")),
                                     ("mon,tue,wed,thu,fri,sat,sun 06:00",
                                      (("mon", "tue", "wed", "thu", "fri", "sat", "sun"), "06:00"))])
def test_the_trigger_drill_ops_reads_is_drill_autostart_at(ops, at, want):
    """The template, its parameters filled as Terraform hands them, read by drill_ops's own reader
    (the one the arming trusts): one weekly Recurrence in UTC, its days (one to seven, DRL2b), one
    hour, one minute."""
    definition = _filled(_workflow_resource()["properties"]["definition"], _parameters(at))
    assert list(definition["triggers"]) == ["weekly"]
    assert ops.autostart_at({"properties": {"definition": definition}}) == want


@pytest.mark.parametrize("days, at", [(("tue", "fri"), "19:00"), (("mon", "tue"), "00:10"), (("sun",), "00:05"),
                                      (("mon", "wed", "fri", "sun"), "06:30")])
def test_the_value_the_arming_asks_for_wakes_orodruin_each_armed_day(ops, days, at):
    """DRL2b: the value « apply first » says for a rhythm (``autostart_value``), handed to the module as
    drill_autostart_at, makes a trigger drill_ops reads as that rhythm less 20 min — each day carried
    back across midnight, none lost."""
    schedule = dr.Schedule(days, at, 6, 1800)
    value = ops.autostart_value(schedule)
    assert re.fullmatch(_variable_patterns()[0], value), value
    definition = _filled(_workflow_resource()["properties"]["definition"], _parameters(value))
    got = ops.autostart_at({"properties": {"definition": definition}})
    assert got == ops.expected_at(schedule)
    assert len(got[0]) == len(days)


_UTC_START = re.compile(r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$")


def _utc_recurrences(definition: dict) -> dict:
    return {name: t["recurrence"] for name, t in definition["triggers"].items()
            if t.get("type") == "Recurrence" and (t.get("recurrence") or {}).get("timeZone") == "UTC"}


def test_a_trigger_in_utc_starts_at_an_hour_ending_in_z(ops):
    """DRL1f (#963; docs/design/drill-banc.md §14): a Recurrence whose ``timeZone`` is ``UTC`` carries a
    ``startTime`` of the form ``yyyy-MM-ddTHH:mm:ssZ``, its ``Z`` included. Without it, Azure refuses the
    template at the apply (read on the bench on 20/11, `make orodruin-lock`):

        InvalidWorkflowTriggerRecurrence: … invalid start time '2026-01-01T00:00:00.0000000' zone
        designator for time zone 'UTC'. Expected … 'yyyy-MM-ddTHH:mm:ssZ'.

    Azure's answer, which wins over its documentation where it says the opposite for a named time zone.
    The fake azurerm of `terraform test` deploys nothing and never sees it; nor did this file before."""
    for at in ("tue 18:40", "sun 00:05"):
        definition = _filled(_workflow_resource()["properties"]["definition"], _parameters(at))
        recurrences = _utc_recurrences(definition)
        assert list(recurrences) == ["weekly"]
        for name, rec in recurrences.items():
            start = rec.get("startTime")
            assert isinstance(start, str) and _UTC_START.fullmatch(start), (name, start)
        # drill_ops's reader reads the template with its Z (it does not read startTime).
        assert ops.autostart_at({"properties": {"definition": definition}})[1] == at.split(" ")[1]
    # The pattern refuses what Azure refuses, and takes what it asks for.
    for bad in ("2026-01-01T00:00:00", "2026-01-01T00:00:00+00:00", "2026-01-01", "2026-01-01 00:00:00Z",
                "2026-01-01T00:00:00.0000000"):
        assert not _UTC_START.fullmatch(bad), bad
    assert _UTC_START.fullmatch("2026-01-01T00:00:00Z")


def _variable() -> str:
    return _text("variables.tf").split('variable "drill_autostart_at" {')[1].split("\n}\n")[0]


def _variable_patterns() -> list[str]:
    return [m.replace("\\\\", "\\") for m in re.findall(r'regex\("(.+)", var\.drill_autostart_at\)', _variable())]


def _distinct_days(value: str) -> bool:
    """The variable's second validation, as Terraform reads it: each day once (DRL2b)."""
    cond = re.findall(r"condition\s+=\s+(.+)$", _variable(), re.M)
    assert cond[1] == ('length(distinct(split(",", split(" ", var.drill_autostart_at)[0]))) == '
                       'length(split(",", split(" ", var.drill_autostart_at)[0]))')
    days = value.split(" ")[0].split(",")
    return len(set(days)) == len(days)


def test_the_variable_takes_only_days_and_an_hour():
    """« <day>[,<day>…] HH:MM » (DRL2b, Q-R5): one to seven days, each once, an hour on 24 h — the
    image's cap (``drill.read_rhythm``) on the days, so a value the arming asks for always passes."""
    (pattern,) = _variable_patterns()
    for good in ("tue 18:40", "sun 00:05", "mon 23:59", "tue,fri 18:40", "fri,tue 18:40",
                 "mon,tue,wed,thu,fri,sat,sun 00:00"):
        assert re.fullmatch(pattern, good) and _distinct_days(good), good
    for bad in ("tue 24:00", "Tuesday 18:40", "18:40", "tue 18:4", "tue 18:60", "tue  18:40", "", "tue, fri 18:40",
                "tue,fri", "tue,,fri 18:40", ",tue 18:40", "tue;fri 18:40",
                "mon,tue,wed,thu,fri,sat,sun,mon 18:40"):
        assert not re.fullmatch(pattern, bad), bad
    for twice in ("tue,tue 18:40", "tue,fri,tue 18:40"):
        assert re.fullmatch(pattern, twice) and not _distinct_days(twice), twice
        with pytest.raises(dr.DrillRefused):
            dr.read_rhythm(twice.split(" ")[0].split(","), "19:00")
    assert "nullable    = false" in _variable()
    assert _autostart_default() == "tue 18:40"


# ── Its identity: one action, Orodruin's group, Orodruin's VM ───────────────────────────────

def test_its_role_is_one_action_assignable_in_orodruins_group_alone():
    role = _block(_text("drill_autostart.tf"), "azurerm_role_definition", "drill_autostart")
    actions = role.split("actions = [")[1].split("]")[0]
    assert re.findall(r'"([^"]+)"', actions) == ["Microsoft.Compute/virtualMachines/start/action"]
    assert "not_actions = []" in role and "data_actions" not in role
    assert _attr(role, "scope") == "azurerm_resource_group.host.id"
    assert _attr(role, "assignable_scopes") == "[azurerm_resource_group.host.id]"


def test_its_role_is_assigned_to_the_logic_app_s_identity_on_orodruins_vm_alone():
    grant = _block(_text("drill_autostart.tf"), "azurerm_role_assignment", "drill_autostart")
    assert _attr(grant, "scope") == "azurerm_linux_virtual_machine.host.id"
    assert _attr(grant, "role_definition_id") == "azurerm_role_definition.drill_autostart.role_definition_resource_id"
    assert _attr(grant, "principal_id") == "local.autostart_outputs.principalId.value"
    assert _attr(grant, "principal_type") == '"ServicePrincipal"'
    assert "for_each" not in grant and "count" not in grant
    # The identity is the Logic App's, as the deployment returns it.
    out = _template()["outputs"]["principalId"]["value"]
    assert out == ("[reference(resourceId('Microsoft.Logic/workflows', parameters('name')), '2019-05-01', "
                   "'Full').identity.principalId]")


def test_orodruins_own_identity_gains_nothing():
    """§6.1, geste 2: no right more for Orodruin's identity — its `start` on a target is already in the
    contract (injector_vm). Nothing in DRL1c names it."""
    code = "\n".join(line for line in _text("drill_autostart.tf").splitlines() if not line.lstrip().startswith("#"))
    assert "identity[0].principal_id" not in code
    assert "data.azurerm_resource_group.bench" not in code and "data.azurerm_subscription" not in code


# ── The shutdown of 23:00 UTC ────────────────────────────────────────────────────────────────

def test_orodruin_is_shut_down_every_day_at_23_utc(ops):
    off = _block(_text("drill_autostart.tf"), "azurerm_dev_test_global_vm_shutdown_schedule", "host")
    assert _attr(off, "virtual_machine_id") == "azurerm_linux_virtual_machine.host.id"
    assert _attr(off, "enabled") == "true"
    assert _attr(off, "daily_recurrence_time") == '"2300"'
    assert _attr(off, "timezone") == '"UTC"'
    assert "count" not in off and "for_each" not in off
    # The hour the arming guards (drill_ops.shutdown_guard, DRL1e) is this one.
    assert _attr(off, "daily_recurrence_time") == f'"{ops.SHUTDOWN_MIN // 60:02d}{ops.SHUTDOWN_MIN % 60:02d}"'


# ── The output: the contract drill_ops reads ─────────────────────────────────────────────────

def test_the_output_is_the_logic_app_s_id_as_drill_ops_reads_it(ops):
    outputs = _text("outputs.tf")
    block = outputs.split('output "drill_autostart_id" {')[1].split("\n}\n")[0]
    assert _attr(block, "value") == "local.autostart_outputs.workflowId.value"
    assert _template()["outputs"]["workflowId"]["value"] == "[resourceId('Microsoft.Logic/workflows', parameters('name'))]"
    tf = _text("drill_autostart.tf")
    assert 'autostart_name = "logic-${local.name}-drill"' in tf
    assert re.search(r"^\s+name\s+= \{ value = local\.autostart_name \}$", tf, re.M)
    # What `terraform output -json` would say once applied, an example: the id read, the name DRL1c gives.
    logic = f"/subscriptions/{SUB}/resourceGroups/rg-orodruin/providers/Microsoft.Logic/workflows/logic-orodruin-drill"
    sample = json.dumps({"vm_id": {"value": "x"}, "drill_autostart_id": {"sensitive": False, "type": "string",
                                                                         "value": logic}})
    assert ops.autostart_id(sample) == logic
    assert ops.AUTOSTART_OUTPUT == "drill_autostart_id"


def test_the_channel_s_retention_is_an_output_drill_ops_reads(ops):
    """DRL2b (drill-rythme.md §7.1): the channel's retention, Terraform's output — the variable that
    deletes the channel's blobs, read by drill_ops by the same name; absent, judged at the variable's
    floor, which is drill_ops's own."""
    outputs = _text("outputs.tf")
    block = outputs.split(f'output "{ops.RETENTION_OUTPUT}" {{')[1].split("\n}\n")[0]
    assert _attr(block, "value") == "var.channel_retention_days"
    var = _text("variables.tf").split('variable "channel_retention_days" {')[1].split("\n}\n")[0]
    floor = re.search(r"condition\s+=\s+var\.channel_retention_days >= (\d+)$", var, re.M)
    assert floor and int(floor.group(1)) == ops.RETENTION_FLOOR_DAYS
    # The same variable deletes the channel's blobs (main.tf, the lifecycle rule).
    assert "var.channel_retention_days" in _module_tf()["main.tf"]
    sample = json.dumps({"channel_retention_days": {"sensitive": False, "type": "number", "value": 9}})
    assert ops.retention_days(sample) == "9"


def test_the_plan_of_the_module_holds_the_same_contract():
    """The same contract, planned against a fake azurerm (`terraform test`, the CI's terraform-test job)."""
    tftest = _text("tests/drill_autostart.tftest.hcl")
    for run in ("the_scheduled_start_is_created_disabled_on_its_one_weekly_trigger",
                "the_template_is_written_as_azure_keeps_it", "its_hour_comes_from_drill_autostart_at", "an_hour_that_is_not_one_is_refused",
                "its_days_come_from_drill_autostart_at", "a_day_named_twice_is_refused",
                "a_day_spelled_out_is_refused", "an_hour_without_its_day_is_refused",
                "its_role_starts_orodruin_and_nothing_else", "orodruin_is_shut_down_every_day_at_23_utc"):
        assert f'run "{run}"' in tftest, run
    # DRL1f: the plan reads the startTime's format too — the fake azurerm would deploy it anyway.
    assert "triggers.weekly.recurrence.startTime" in tftest
    # DRL1g: the plan reads the template's form too (its types in Azure's case, no root metadata).
    assert '"$schema", "contentVersion", "outputs", "parameters", "resources"' in tftest
    # DRL2b: the days as an array, two of them planned, and the retention's output.
    assert 'weekDays.value == ["Tuesday", "Friday"]' in tftest and "output.channel_retention_days == 9" in tftest
    # DRL2e: the days declared an array in the template planned.
    assert ".template_content).parameters.weekDays.type == \"Array\"" in tftest
    assert "command = apply" not in tftest
    # Only example identifiers: the zero subscription.
    assert set(re.findall(r"/subscriptions/([0-9a-f-]{36})", tftest)) == {SUB}
