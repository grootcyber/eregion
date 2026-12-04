"""SEC-A4c (#1567) — a routing key named in brackets, at load (`explain`, the data plane).

The load read a name in brackets only in its plainest form (`['x']`, `[@'x']`): prefixed (`[h'x']`, `[H'x']`), it
went through `mv-expand`, `mv-apply`, `parse`, `parse-kv`, `serialize` as an unknown column, and a `join` or a
`lookup` was kept on trust, whatever its other side wrote. Now:

1. every stage of `_WRITES` sees the opening of a string in brackets in every form (one fragment, `_OPEN`, for the
   load and the measure);
2. once the stages are read, every name in brackets of the query — the measure's reading, `_bracket_names` —
   that is a routing key, whatever its case and form (prefixed, verbatim, several strings, glued to an option or a
   word), or that is no plain identifier, refuses the rule; a `join`'s other side and a `let` comprised;
3. a `join`, a `lookup` is read as the measure reads it (`_joined`): kept when its other side, read, carries no
   key (or when the kind keeps only the left rows), refused otherwise — the refusal says the remedy, the other side
   projected without a key, or, for a kind not read, the kinds read (third round);
4. second round: the elements of a `dynamic(…)` literal and an expression's index glued to its `)` or `]` name no
   column, at load (`_bracketed_key`; the measure's reading, `_bracket_names`, unchanged); a query of more than one
   tabular expression is refused — the rule poller reads every table it returns;
5. third round: a statement is set aside as no result in the real forms of `set`, `declare`, `alias` only — a `let`
   named `alias`, `set`, `declare`, read after, is a result.

The control plane is not read by `explain`: unchanged. Every shipped rule and the bench's five still load. No Azure
call, no model call. Mutants M9501–M9519 (scripts/mutants/SEC-A4c.py) are measured here.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml

from eregion_core import rule_routing
from glorfindel.detection_rules import load_config, routing_refusal, shipped_rules_path

ROOT = Path(__file__).resolve().parents[2]
SHIPPED_BASE = ROOT / "glorfindel" / "rules" / "azure" / "detection_rules.yaml"
BENCH = ROOT / "infra" / "glorfindel-host" / "client_rules.bench.yaml"
JOIN = "Syslog | project _ResourceId, Computer | join kind={kind} ({right}) on Computer | project _ResourceId"


# ── 1. The counterexamples of the probe: refused, each with its reason ──────────────────────────────────────────

REFUSED = {
    # A stage of `_WRITES`, the name prefixed: the opening of the string in brackets, in every form.
    "mv-expand h": "Syslog | mv-expand [h'_ResourceId'] = pack_array('x') | project _ResourceId",
    "mv-expand H": "Syslog | mv-expand [H'_ResourceId'] = pack_array('x') | project _ResourceId",
    "mv-expand, a prefixed name": "Syslog | mv-expand [h'Foo'] = pack_array('x') | project _ResourceId",
    "mv-expand storage": ("StorageBlobLogs | mv-expand [h'CallerIpAddress'] = pack_array('10.0.0.5') "
                          "| project _ResourceId, CallerIpAddress"),
    "mv-expand glued to an option": ("Syslog | mv-expand kind=array[h'_ResourceId'] = pack_array(Computer) "
                                     "| project _ResourceId, SyslogMessage"),
    "mv-apply": "Syslog | mv-apply [H'_ResourceId'] = pack_array('x') on (take 1) | project _ResourceId",
    "parse": "Syslog | parse SyslogMessage with * 'x' [h'_ResourceId']:string | project _ResourceId",
    "parse-kv": "Syslog | parse-kv SyslogMessage as ([h'_ResourceId']:string) | project _ResourceId",
    "serialize": "Syslog | serialize [h'_ResourceId'] = Computer | project _ResourceId",
    # Several strings, verbatim: refused before, still.
    "several strings": "Syslog | mv-expand ['_Resource' 'Id'] = pack_array('x') | project _ResourceId",
    "verbatim": "Syslog | mv-expand [@'_ResourceId'] = pack_array('x') | project _ResourceId",
    # A key written on the other side of a join or a lookup, in brackets, prefixed, through a `let`, escaped.
    "join, a key in brackets": JOIN.format(kind="inner", right=(
        "Perf | extend ['CallerIpAddress'] = '10.0.0.5' | project Computer, CallerIpAddress")),
    "join, prefixed": JOIN.format(kind="inner", right="Perf | extend [h'_ResourceId'] = 'x' | project Computer"),
    "lookup": ("Syslog | project _ResourceId, Computer | lookup (Perf | extend ['CallerIpAddress'] = '10.0.0.5' "
               "| project Computer, CallerIpAddress) on Computer | project _ResourceId, CallerIpAddress"),
    "join through a let": ("let r = Perf | extend [h'CallerIpAddress'] = '1'; StorageBlobLogs "
                           "| join kind=inner r on Computer | project _ResourceId, CallerIpAddress"),
    "join, an escape": JOIN.format(kind="inner", right="Perf | extend ['Caller\\x49pAddress'] = '1' | project Computer"),
    # The other side may bring a key: a table that carries one, a kind not read.
    "join, the other side carries a key": JOIN.format(kind="inner", right="StorageBlobLogs | project Computer, CallerIpAddress"),
    "join, a whole table": JOIN.format(kind="inner", right="Perf"),
    "join fullouter": JOIN.format(kind="fullouter", right="Perf | project Computer, Foo = 1"),
    "join rightouter": JOIN.format(kind="rightouter", right="Perf | project Computer, Foo = 1"),
    # A key named in brackets, in any stage (the shared reading).
    "where, in brackets": "Syslog | where ['_ResourceId'] has 'x' | project _ResourceId",
    "where, prefixed": "Syslog | where [h'_ResourceId'] has 'x' | project _ResourceId",
    "where, several strings": "Syslog | where ['_Resource' 'Id'] has 'x' | project _ResourceId",
    "where, another case": "Syslog | where [h'_resourceid'] has 'x' | project _ResourceId",
    "a let, prefixed": "let t = Syslog | where [h'_ResourceId'] has 'x'; t | project _ResourceId",
    # Second round: glued to an option or a word, written as a column, or after a blank — still names.
    "with_itemindex glued": "Syslog | mv-expand with_itemindex[h'_ResourceId'] = pack_array('x') | project _ResourceId",
    "project-away glued": "Syslog | project-away['_ResourceId'] | project _ResourceId",
    "an index glued to a word, a key": "Syslog | where Properties[h'_ResourceId'] has 'x' | project _ResourceId",
    "an index after a blank, no identifier": "Syslog | extend u = tostring(Properties ['a b']) | project _ResourceId, u",
    "an index after a blank, a key": "Syslog | extend u = tostring(Properties [h'_ResourceId']) | project _ResourceId, u",
    "dynamic, a word before": "Syslog | extend d = mydynamic(['_ResourceId']) | project _ResourceId",
    # Second round: more than one tabular result — the watch reads every table.
    "two results, a parse": ("Syslog | parse SyslogMessage with * 'id=' _ResourceId ' ' *; "
                             "Syslog | project _ResourceId"),
    "two results, a take": "Syslog | take 1; Syslog | project _ResourceId",
    "two results, an evaluate": "Syslog | evaluate bag_unpack(d); Syslog | project _ResourceId",
    "two results, a print": "print ReviewMarker = 'offline';\nSyslog | project _ResourceId",
    # Third round: a statement that begins with `alias`, `set`, `declare` but is none of theirs is a result.
    "two results, a let named alias": ("let alias = Syslog | project d = parse_json(SyslogMessage) | evaluate bag_unpack(d);"
                                       "\nalias | take 1;\nSyslog | project _ResourceId"),
    "two results, a let named set": "let set = Syslog | take 1; set | take 1; Syslog | project _ResourceId",
    "two results, a let named declare": "let declare = Syslog | take 1; declare | take 1; Syslog | project _ResourceId",
    "two results, a bare set": "let set = Syslog | take 1; set; Syslog | project _ResourceId",
}

# The neighbour of each: the same shape, no key — loaded as before.
ACCEPTED = {
    "mv-expand": "Syslog | mv-expand kind=array x = pack_array(Computer) | project _ResourceId, SyslogMessage",
    "parse": "Syslog | parse SyslogMessage with * 'x' Foo:string | project _ResourceId",
    "an index by a string": "StorageBlobLogs | extend a = tostring(Properties['a']) | project _ResourceId, CallerIpAddress",
    "an index by a number": "Syslog | extend a = tostring(split(SyslogMessage, ':')[0]) | project _ResourceId, a",
    "join, no key on the other side": JOIN.format(kind="inner", right="Perf | project Computer, Foo = 1"),
    "join leftouter, no key": JOIN.format(kind="leftouter", right="Perf | summarize n = count() by Computer"),
    "join leftanti": JOIN.format(kind="leftanti", right="Perf"),
    "join leftsemi": JOIN.format(kind="leftsemi", right="StorageBlobLogs | project Computer, CallerIpAddress"),
    "where, a plain name": "Syslog | where SyslogMessage has 'x' | project _ResourceId",
    # Second round: a literal's elements, an expression's index glued to its `)` or `]` — no column's name.
    "a dynamic literal in a where": "Syslog | where SyslogMessage in (dynamic(['10.0.0.4'])) | project _ResourceId",
    "a dynamic literal in a let": ("let allowed = dynamic(['10.0.0.4']); "
                                   "Syslog | where SyslogMessage in (allowed) | project _ResourceId"),
    "a dynamic literal, a blank": "Syslog | where set_has_element(dynamic(['root user']), SyslogMessage) | project _ResourceId",
    "a dynamic literal, spaced": "Syslog | where SyslogMessage in (dynamic( [ '10.0.0.4' ] )) | project _ResourceId",
    "a dynamic literal, the key": "Syslog | where SyslogMessage in (dynamic(['_ResourceId'])) | project _ResourceId",
    "a dynamic literal, several": "Syslog | where SyslogMessage in (dynamic(['10.0.0.4', 'root user'])) | project _ResourceId",
    "a dynamic literal, prefixed": "Syslog | where SyslogMessage in (dynamic([h'root' ' user'])) | project _ResourceId",
    "an index glued to a ), verbatim": ("Syslog | extend UserName = tostring(parse_json(SyslogMessage)[@'user-name']) "
                                        "| project _ResourceId, UserName"),
    "an index glued to a ), prefixed": ("Syslog | extend u = tostring(parse_json(SyslogMessage)[h'user-name']) "
                                        "| project _ResourceId, u"),
    "an index glued to a ), several": ("Syslog | extend u = tostring(parse_json(SyslogMessage)['user' '-name']) "
                                       "| project _ResourceId, u"),
    "an index glued to a ), the key": ("Syslog | extend u = tostring(parse_json(SyslogMessage)[h'_ResourceId']) "
                                       "| project _ResourceId, u"),
    "an index glued to a ]": "Syslog | extend u = tostring(parse_json(SyslogMessage)['a'][@'b c']) | project _ResourceId, u",
    "statements that are no result": ("let a = 1; set query_now = datetime(2026-01-01); "
                                      "declare query_parameters(p:string); Syslog | project _ResourceId;"),
    "set notruncation, declare pattern, alias database": (
        "set notruncation; declare pattern app; set query_results_cache_max_age = time(1d); "
        "alias database db = cluster('https://x.kusto.windows.net').database('d'); Syslog | project _ResourceId"),
    "a let named settings": ("let settings = dynamic(['x']); "
                             "Syslog | where SyslogMessage in (settings) | project _ResourceId"),
    "lets named aliases, declared": ("let aliases = Syslog | take 1; let declared = 1; let setter = 2; "
                                     "Syslog | project _ResourceId"),
    "join, the other side projected": ("Syslog | join kind=inner (Heartbeat | project Computer, OSType) on Computer "
                                       "| project _ResourceId"),
    "lookup, the other side projected": ("Syslog | lookup (Heartbeat | project Computer, OSType) on Computer "
                                         "| project _ResourceId"),
}


@pytest.mark.parametrize("query", REFUSED.values(), ids=REFUSED.keys())
def test_a_key_named_in_brackets_or_brought_by_a_join_is_refused_at_load(query):
    keys, why = rule_routing.explain(query)
    assert keys == frozenset() and why
    assert routing_refusal("azure_monitor", query) != ""


@pytest.mark.parametrize("query", ACCEPTED.values(), ids=ACCEPTED.keys())
def test_its_neighbour_still_loads(query):
    keys, why = rule_routing.explain(query)
    assert "_ResourceId" in keys and why == ""
    assert routing_refusal("azure_monitor", query) == ""


def test_the_refusal_says_what_the_query_does():
    """The reason names the key and its form, or the join."""
    assert "`mv-expand` names a routing key or a bracketed name" in rule_routing.refusal(REFUSED["mv-expand h"])
    assert "routing key `_ResourceId` in brackets" in rule_routing.refusal(REFUSED["where, prefixed"])
    assert "routing key `_ResourceId` in brackets" in rule_routing.refusal(REFUSED["where, another case"])
    assert "routing key `_ResourceId` in brackets" in rule_routing.refusal(REFUSED["where, several strings"])
    assert "no plain identifier" in rule_routing.refusal("Syslog | where ['_Resource\\x49d'] has 'x' | project _ResourceId")
    assert "`join` whose other side may bring a routing key" in rule_routing.refusal(REFUSED["join, a whole table"])
    assert "`lookup` whose other side" in rule_routing.refusal(
        "Syslog | project _ResourceId, Computer | lookup (StorageBlobLogs | project Computer, CallerIpAddress) on Computer")
    assert "more than one tabular result: the watch reads every table" in rule_routing.refusal(
        REFUSED["two results, a take"])


@pytest.mark.parametrize("name", ["join, a whole table", "join, the other side carries a key"])
def test_the_refusal_of_a_join_says_the_remedy(name):
    """Second round: the refusal of a `join`, a `lookup` says how to get out of it — the other side projected without
    a routing key, a form that loads (`ACCEPTED["join, the other side projected"]`)."""
    why = rule_routing.explain(REFUSED[name])[1]
    assert "project the other side without a routing key" in why
    assert "`(Heartbeat | project Computer, OSType)`" in why


@pytest.mark.parametrize("name", ["join fullouter", "join rightouter"])
def test_the_refusal_of_a_join_kind_not_read_says_the_kinds_read(name):
    """Third round: refused for its kind, a `join` is told the kinds read — projecting its other side would not do."""
    why = rule_routing.explain(REFUSED[name])[1]
    assert why == "a `join` of a kind it does not read: use inner, innerunique, leftouter, leftanti or leftsemi"
    assert "a `lookup` of a kind it does not read: use leftouter or inner" in rule_routing.refusal(
        "Syslog | project _ResourceId, Computer | lookup kind=fullouter (Perf | project Computer, Foo = 1) on Computer")


def test_more_than_one_result_is_refused_on_the_data_plane_only():
    """Second round: the rule poller reads every table a query returns, the reading proves one — refused on the data
    plane; the control plane, admitted, its keys read by the same rule (`carried_columns`, DET1e): not told."""
    for name in ("two results, a parse", "two results, a take", "two results, an evaluate", "two results, a print",
                 "two results, a let named alias", "two results, a let named set", "two results, a let named declare",
                 "two results, a bare set"):
        assert rule_routing.explain(REFUSED[name]) == (
            frozenset(), "more than one tabular result: the watch reads every table")
    control = "AzureActivity | take 1; AzureActivity | project _ResourceId"
    assert routing_refusal("azure_monitor", control) == "" and routing_refusal("azure_activity", control) == ""
    assert rule_routing.carried_columns(control) is None


@pytest.mark.parametrize("query", [
    REFUSED["join, prefixed"].replace("kind=inner", "kind=leftanti"),     # a left-only kind: the other side unread
    "Syslog | where [h'_ResourceId'] has 'x' | project _ResourceId",
    "Syslog | where ['_Resource' 'Id'] has 'x' | project _ResourceId",
], ids=["left-only join", "where prefixed", "where several strings"])
def test_a_name_in_brackets_no_stage_reads_is_still_refused(query):
    """Neither `_WRITES` nor the join refuses these: the shared reading does, wherever the name stands."""
    assert rule_routing.explain(query) == (frozenset(), "the query names the routing key `_ResourceId` in brackets")


def test_the_load_and_the_measure_read_the_same_names():
    """One reading of the names in brackets (`_bracket_names`, `_bracket_name`): what the load refuses as a key in
    brackets is what the measure reads as the bare key."""
    for query in (REFUSED["where, prefixed"], REFUSED["where, several strings"], REFUSED["mv-expand glued to an option"]):
        text, strings, lexemes = rule_routing._scan(query)
        names = [rule_routing._bracket_name(m, strings) for m in rule_routing._bracket_names(text, lexemes)]
        assert [n.lower() for n in names] == ["_resourceid"]
        assert "_ResourceId" in rule_routing._bare_names(text, strings, lexemes).replace(" _resourceid", " _ResourceId")


# ── 2. At load: the rule set aside, its neighbour kept ──────────────────────────────────────────────────────────

def _base(tmp_path, *rules) -> Path:
    path = tmp_path / "base.yaml"
    path.write_text(json.dumps({"rules": [dict(r) for r in rules]}))     # JSON is YAML
    return path


@pytest.mark.parametrize("name", ["mv-expand h", "join, the other side carries a key", "where, prefixed"])
def test_the_rule_is_set_aside_and_its_neighbour_kept(tmp_path, name):
    base = _base(tmp_path, {"name": "bracketed", "ttp": "T1486", "assets": ["auto"], "query": REFUSED[name]},
                 {"name": "plain", "ttp": "T1486", "assets": ["auto"], "query": ACCEPTED["mv-expand"]})
    cfg = load_config(base, client_layer=False)
    assert [r.name for r in cfg.rules] == ["plain"]
    assert [n for n in cfg.notes if "bracketed" in n and "refused" in n]


def test_a_client_rule_naming_a_key_in_brackets_keeps_the_base_rule(tmp_path):
    base = _base(tmp_path, {"name": "ssh", "ttp": "T1110.001", "assets": ["auto"], "query": ACCEPTED["parse"]})
    client = tmp_path / "client_rules.yaml"
    client.write_text(json.dumps({"rules": [{"name": "ssh", "ttp": "T1110.001", "query": REFUSED["parse"]}]}))
    cfg = load_config(base, client_layer=client)
    assert [(r.name, r.layer, r.query) for r in cfg.rules] == [("ssh", "base", ACCEPTED["parse"])]


# ── 3. What does not change: the shipped and bench rules, the control plane ─────────────────────────────────────

def test_every_shipped_rule_still_loads():
    shipped = yaml.safe_load(SHIPPED_BASE.read_text())["rules"]
    cfg = load_config(SHIPPED_BASE, client_layer=False)
    assert {r.name for r in cfg.rules} == {r["name"] for r in shipped if r.get("enabled", True)}
    assert not [n for n in cfg.notes if "refus" in n], cfg.notes
    assert all(routing_refusal(r.get("source") or "azure_monitor", r["query"]) == "" for r in shipped)


def test_the_bench_rules_still_load(monkeypatch):
    """The five rules Imladris carries on the bench, over the shipped base: each loads as the client rule."""
    monkeypatch.setenv("EREGION_RULE_CANARY_APPID", "00000000-0000-4000-8000-000000000001")
    bench = yaml.safe_load(BENCH.read_text())["rules"]
    cfg = load_config(shipped_rules_path(), client_layer=BENCH)
    assert {r.name for r in cfg.rules if r.layer == "client"} == {r["name"] for r in bench}
    assert not [n for n in cfg.notes if "refus" in n or "ignored" in n], cfg.notes


def test_the_join_of_a_shipped_rule_still_loads():
    """ransomware-disk-write joins a summary of its own table, left outer, by `Vm, InstanceName`: no key on the
    other side — the join read, kept."""
    [rule] = [r for r in yaml.safe_load(SHIPPED_BASE.read_text())["rules"] if r["name"] == "ransomware-disk-write"]
    assert "join kind=leftouter" in rule["query"].replace("\n", " ")
    assert rule_routing.explain(rule["query"]) == ({"_ResourceId"}, "")


@pytest.mark.parametrize("query", [
    "AzureActivity | mv-expand [h'_ResourceId'] = pack_array('x') | project _ResourceId",
    "AzureActivity | where [h'CallerIpAddress'] has 'x' | project _ResourceId, CallerIpAddress",
    "AzureActivity | project _ResourceId, Caller | join kind=fullouter (StorageBlobLogs) on Caller",
])
def test_the_control_plane_is_not_concerned(query):
    """`explain` reads the data plane only: a query of the control plane is not refused by it, as before."""
    assert not rule_routing.data_plane("azure_monitor", query)
    assert routing_refusal("azure_monitor", query) == ""
    assert routing_refusal("azure_activity", query) == ""
