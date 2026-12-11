"""SEC-N (#1994): the three other tools given to a model, frozen to the byte by their sha256 as the decision
tool is. M5329: a description of the rule proposal's tool changed (glorfindel/detection_authoring.py),
measured by tests/unit/test_rule_proposal_tool_frozen.py. M5330: a required field of the campaign
report's claims removed (analysis/campaign_report.py), measured by tests/unit/test_analysis_tools_frozen.py."""
DA = "glorfindel/detection_authoring.py"
CR = "analysis/campaign_report.py"

MUTANTS = [
    ("M5329", "the rule proposal's tool, its description changed: the model reads another tool (SEC-N)", DA,
     "always call this tool — never respond in plain text.\"",
     "always call this tool.\""),
    ("M5330", "the campaign report's tool, `runs` no longer required: a claim without its runs passes the tool "
     "(SEC-N)", CR,
     "                        \"required\": [\"kind\", \"text\", \"runs\"],\n",
     "                        \"required\": [\"kind\", \"text\"],\n"),
]

TESTS = {
    "M5329": "tests/unit/test_rule_proposal_tool_frozen.py",
    "M5330": "tests/unit/test_analysis_tools_frozen.py",
}
