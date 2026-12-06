#!/usr/bin/env python3
"""identity_map — the identity map held to what the repository declares (IDM1, #687).

  python3 scripts/identity_map.py check    every declaration has its line in the map, every line
                                           marked « dépôt » its declaration; exit 1 otherwise
  python3 scripts/identity_map.py list     what the repository declares, one key per line

The map is docs/design/identites.md: its matrix (§3), one line per identity, and its register (§4),
« D'où vient chaque ligne », one row per declaration naming the lines it feeds. What is read here,
and only that — never a state, a tfvars, a host.env or an .envrc:

  the roles       infra/identities/*.json, by file; each role's Name said on one of its lines; its
                  Actions and DataActions exactly those of its rows in the tables of §3.0
                  (`| **<role>** | `<action>` |`), role by role; its NotActions named in §3;
  Terraform       every `.tf` and `.tf.json` under infra/ (`.terraform/` aside): each resource that
                  is an identity or a right (any type that names a role assignment or definition —
                  azurerm's, azuread's, PIM, Cosmos DB… —, a user-assigned identity, a federated
                  credential, a key vault access policy, an azapi resource of type
                  Microsoft.Authorization/roleAssignments or roleDefinitions, every azuread_* resource),
                  each resource that carries an `identity`, `admin_ssh_key` or `access_policy` block,
                  `dynamic` or not, at any depth, or an `admin_password` — `<module>:<type>.<name>[#…]`.
                  An assignment's key carries its role, the expression of its scope and that of its
                  principal, `… [<role> @ <scope> → <principal>]`: any of them changed is a new key,
                  said. A role definition's lists of actions are read whole (the joker `"*"` too) and
                  compared to §3.0 as a role file's are; the Graph permissions and the directory roles
                  a `.tf` names are each named in §3;
  the environment the compose file (`KEY: value` and `- KEY=value`) and the example environments
                  (host.env, orodruin.env, .envrc, team.env): each variable whose name says an
                  identity, a credential or a right (IDENTITY_VAR) — `env:<NAME>`;
  the workflows   `.yml` and `.yaml`: each secret a workflow reads (`secrets.X`, `secrets['X']`,
                  `secrets[<expression>]`, `toJSON(secrets)`), each job given `secrets: inherit`, and
                  each permission it grants in write, at the top or per job (`id-token: write` among
                  them) — `workflow:<file>:…`.

A line of the matrix says where it is declared: `dépôt` (it must be fed by a declaration), `code`
(drawn at run time by Eregion's code: a key, a token), `à la main` (made outside the repository: the
repository may carry only the variable that holds it), `dépôt, à la main` (both), `prévue` (planned:
nothing may declare it yet). What stays out of reach is said in the map's §6. The test is
tests/unit/test_identity_map.py; nothing here calls Azure, GitHub or Discord.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parent.parent
DOC = "docs/design/identites.md"
ROLES_DIR = "infra/identities"
INFRA = "infra"
WORKFLOWS = ".github/workflows"
COMPOSE = "docker-compose.yml"
# The environments a container, a host or the workstation is given, as the repository shows them.
ENV_FILES = ("infra/glorfindel-host/host.env.example", "infra/orodruin/orodruin.env.example",
             ".envrc.example", "team.env.example")

# A variable that carries an identity, a credential, the name of a principal or the scope of a right.
IDENTITY_VAR = re.compile(r"CLIENT_ID|SECRET|PASSWORD|TENANT_ID|OBJECT_ID|_TOKEN|API_KEY|_KEYS?$|(^|_)SAS(_|$)"
                          r"|CONNECTION_STRING|FINGERPRINT|CERT|WEBHOOK|ALLOWED_USERS|ALLOWED_ROLES"
                          r"|PRINCIPAL|IDENTIT|OWN_CALLERS|APPID|APP_ID|AUTHKEY|PASSPHRASE|CREDENTIAL|_PAIR$"
                          r"|DISCORD_BOT$|_SCOPE$")
# The Terraform resources that are an identity or a right; every azuread_* one, and every type that
# names a role assignment or definition (PIM, Cosmos DB, Synapse…), too.
IDENTITY_TYPES = ("azurerm_role_assignment", "azurerm_role_definition", "azurerm_user_assigned_identity",
                  "azurerm_federated_identity_credential", "azurerm_key_vault_access_policy")
# An assignment's key carries its role, the expression of its scope and that of its principal: the
# first attribute found of each.
ASSIGNMENT_ROLE = ("role_definition_name", "role_definition_id", "role_id", "app_role_id")
ASSIGNMENT_SCOPE = ("scope", "directory_scope_id", "resource_object_id")
ASSIGNMENT_PRINCIPAL = ("principal_id", "principal_object_id")
AZAPI_RIGHTS = ("Microsoft.Authorization/roleAssignments", "Microsoft.Authorization/roleDefinitions")
AZAPI_TYPE = re.compile(r'^\s*type\s*=\s*"([^"@]+)')
RESOURCE = re.compile(r'^resource\s+"?([a-z0-9_]+)"?\s+"?([A-Za-z0-9_-]+)"?\s*\{')
# A role definition's list of actions: `actions = [`, `not_actions`, `data_actions`, `not_data_actions`.
ACTION_LIST = re.compile(r"^\s*(actions|not_actions|data_actions|not_data_actions)\s*=\s*\[")
LIST_ITEM = re.compile(r'"([^"]+)"')
BLOCKS = ("identity", "admin_ssh_key", "access_policy")
NESTED = re.compile(r'^\s*(?:dynamic\s+"(identity|admin_ssh_key|access_policy)"|(identity|admin_ssh_key|access_policy))\s*\{')
ATTRIBUTE = re.compile(r"^\s*([a-z_]+)\s*=\s*(.+?)\s*$")
_STRING = re.compile(r'"(?:[^"\\]|\\.)*"')
# The rights a .tf names that are no resource: an action of a role definition, a Graph permission, a
# directory role (its name beside its template id).
# A Graph permission by its form, `<Resource>[.<Sub>].<Verb>…[.<Scope>]`, whatever its resource.
GRAPH_PERMISSION = re.compile(r'"([A-Z][A-Za-z]+(?:\.[A-Z][A-Za-z]+)?\.(?:Read|ReadWrite|Write|Send|Manage|Revoke'
                              r'|Invite|Create|Export|Import|Delete|Access)[A-Za-z]*(?:\.[A-Z][A-Za-z]+)?)"')
DIRECTORY_ROLE = re.compile(r'^\s*"([A-Z][A-Za-z ]+)"\s*=\s*"[0-9a-f]{8}-[0-9a-f]{4}-')

# The map is in docs/, which stays French (ENG1): its headings and its sources are read as written there,
# and in English too (ENG1i), should a line or a heading be written so — each English form read as its French.
MATRIX = "## 3. La matrice"
REGISTER = "## 4. D'où vient chaque ligne"
HEADINGS = {"## 3. The matrix": MATRIX, "## 4. Where each line comes from": REGISTER}
REPO_SOURCE, PLANNED_SOURCE = "dépôt", "prévue"
SOURCES = (REPO_SOURCE, "dépôt, à la main", "code", "à la main", PLANNED_SOURCE)
SOURCE_WORDS = {"repo": REPO_SOURCE, "repo, by hand": "dépôt, à la main", "by hand": "à la main",
                "planned": PLANNED_SOURCE}
# Columns of a line: the identity, where it lives, its secret, who uses it, its rights, what it cannot
# do, its rotation and expiry, its boundary in the threat model, where it is declared.
COLUMNS = 9
FRONTIER = re.compile(r"§([1-9])\b")
# The identities the 0.6.0 must show although nothing declares them yet (the fiche of IDM1).
PLANNED = ("graph-dediee",)   # FS1g: executeur-restore declared since (the compose); TOT1: totp (the code)
LINE_ID = re.compile(r"^`([a-z0-9-]+)`")


def _rel(path: Path, repo: Path) -> str:
    return path.relative_to(repo).as_posix()


def tf_files(repo: Path = REPO) -> list[Path]:
    """Every Terraform file under infra/ (`.tf`, `.tf.json`), the providers' cache aside."""
    found = [*(repo / INFRA).rglob("*.tf"), *(repo / INFRA).rglob("*.tf.json")]
    return sorted(p for p in found if ".terraform" not in p.parts)


def role_files(repo: Path = REPO) -> list[Path]:
    return sorted((repo / ROLES_DIR).glob("*.json"))


def workflow_files(repo: Path = REPO) -> list[Path]:
    return sorted([*(repo / WORKFLOWS).glob("*.yml"), *(repo / WORKFLOWS).glob("*.yaml")])


def read_files(repo: Path = REPO) -> list[Path]:
    """What this reader reads, and nothing else (the test copies exactly these)."""
    return [*role_files(repo), *tf_files(repo), repo / COMPOSE, *(repo / f for f in ENV_FILES),
            *workflow_files(repo), repo / DOC]


def role_declarations(repo: Path = REPO) -> dict[str, str]:
    """infra/identities/<file>.json → the role's Name."""
    out = {}
    for p in role_files(repo):
        out[_rel(p, repo)] = str((yaml.safe_load(p.read_text(encoding="utf-8")) or {}).get("Name", ""))
    return out


def _norm(value: str) -> str:
    """An attribute's expression as a key says it: its quotes off, a role definition by its address."""
    value = value.strip().rstrip(",")
    if len(value) >= 2 and value.startswith('"') and value.endswith('"'):
        value = value[1:-1]
    return re.sub(r"\.(role_definition_resource_id|role_definition_id|id)$", "", value)


def _key(module: str, kind: str, name: str, attrs: dict[str, str]) -> str:
    """A resource's key; an assignment's carries its role, the expression of its scope and that of its
    principal."""
    addr = f"{module}:{kind}.{name}"
    if "role_assignment" not in kind:
        return addr
    role = next((_norm(attrs[a]) for a in ASSIGNMENT_ROLE if a in attrs), "?")
    scope = next((_norm(attrs[a]) for a in ASSIGNMENT_SCOPE if a in attrs), "?")
    principal = next((_norm(attrs[a]) for a in ASSIGNMENT_PRINCIPAL if a in attrs), "?")
    return f"{addr} [{role} @ {scope} → {principal}]"


def _is_right(kind: str, azapi_type: str) -> bool:
    return (kind in IDENTITY_TYPES or kind.startswith("azuread_") or "role_assignment" in kind
            or "role_definition" in kind or azapi_type.startswith(AZAPI_RIGHTS))


def _close(out: dict, module: str, current: tuple, attrs: dict, azapi_type: str, rel: str) -> None:
    if _is_right(current[0], azapi_type):
        out[_key(module, current[0], current[1], attrs)] = rel
    if "admin_password" in attrs:
        out[f"{module}:{current[0]}.{current[1]}#admin_password"] = rel


def _hcl_declarations(p: Path, module: str, rel: str) -> dict[str, str]:
    out = {}
    current = None
    depth = 0
    attrs: dict[str, str] = {}
    azapi_type = ""
    for line in p.read_text(encoding="utf-8").splitlines():
        if depth == 0:
            m = RESOURCE.match(line)
            if m:
                current, attrs, azapi_type = m.groups(), {}, ""
                bare = _STRING.sub('""', line)
                depth = bare.count("{") - bare.count("}")
                if depth <= 0:     # a resource on one line: what it says between its braces is not read
                    _close(out, module, current, attrs, azapi_type, rel)
                    current, depth = None, 0
            continue
        if depth == 1:
            a = ATTRIBUTE.match(line)
            if a:
                attrs.setdefault(a.group(1), a.group(2))
            t = AZAPI_TYPE.match(line)
            if t and current[0] == "azapi_resource":
                azapi_type = t.group(1)
        n = NESTED.match(line)
        if n:
            out[f"{module}:{current[0]}.{current[1]}#{n.group(1) or n.group(2)}"] = rel
        bare = _STRING.sub('""', line)
        depth += bare.count("{") - bare.count("}")
        if depth <= 0:
            _close(out, module, current, attrs, azapi_type, rel)
            current, depth = None, 0
    return out


def _json_declarations(p: Path, module: str, rel: str) -> dict[str, str]:
    """A `.tf.json`: its `resource` blocks, read as their HCL twins are."""
    out = {}
    doc = json.loads(p.read_text(encoding="utf-8") or "{}")
    for kind, by_name in (doc.get("resource") or {}).items():
        for name, body in (by_name or {}).items():
            for b in body if isinstance(body, list) else [body]:
                b = b or {}
                attrs = {k: v if isinstance(v, str) else json.dumps(v) for k, v in b.items()}
                _close(out, module, (kind, name), attrs,
                       str(b.get("type", "")).split("@")[0] if kind == "azapi_resource" else "", rel)
                for block in BLOCKS:
                    if block in b or block in (b.get("dynamic") or {}):
                        out[f"{module}:{kind}.{name}#{block}"] = rel
    return out


def terraform_declarations(repo: Path = REPO) -> dict[str, str]:
    """`<module>:<type>.<name>` for an identity or a right — `… [<role> @ <scope>]` for an assignment —,
    `…#identity`, `…#admin_ssh_key`, `…#access_policy` for a resource that carries one; the value is
    the file."""
    out = {}
    for p in tf_files(repo):
        reader = _json_declarations if p.name.endswith(".tf.json") else _hcl_declarations
        out.update(reader(p, _rel(p.parent, repo), _rel(p, repo)))
    return out


def _tf_definitions(p: Path) -> tuple[dict[str, dict[str, set[str]]], dict[str, str]]:
    """A `.tf` file's role definitions, by their resource name: each list of actions read whole (the
    joker `"*"` too); and the Graph permissions and directory roles it names, anywhere."""
    definitions: dict[str, dict[str, set[str]]] = {}
    named: dict[str, str] = {}
    current = None
    depth = 0
    in_list = ""
    for line in p.read_text(encoding="utf-8").splitlines():
        for perm in GRAPH_PERMISSION.findall(line):
            named.setdefault(perm, "")
        d = DIRECTORY_ROLE.match(line)
        if d:
            named.setdefault(d.group(1), "")
        if depth == 0:
            m = RESOURCE.match(line)
            if m:
                current = m.group(2) if m.group(1) == "azurerm_role_definition" else None
                if current:
                    definitions[current] = {}
                depth = 1
            continue
        if current:
            a = ACTION_LIST.match(line)
            if a:
                in_list = a.group(1)
                line = line[a.end():]
            if in_list:
                definitions[current].setdefault(in_list, set()).update(LIST_ITEM.findall(line.split("#")[0]))
                if "]" in line:
                    in_list = ""
        bare = _STRING.sub('""', line)
        depth += bare.count("{") - bare.count("}")
        if depth <= 0:
            current, depth, in_list = None, 0, ""
    return definitions, named


def role_actions(repo: Path = REPO) -> dict[str, tuple[set[str], set[str], str]]:
    """Each role the repository defines, by the name §3.0 gives it — a role file's Name without
    « Eregion Glorfindel », a Terraform definition's resource name —: (its actions and data actions,
    its not-actions and not-data-actions, where)."""
    out = {}
    for p in role_files(repo):
        role = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
        name = str(role.get("Name", "")).removeprefix("Eregion Glorfindel ").strip()
        grants = {str(a) for f in ("Actions", "DataActions") for a in role.get(f) or []}
        denies = {str(a) for f in ("NotActions", "NotDataActions") for a in role.get(f) or []}
        out[name] = (grants, denies, _rel(p, repo))
    for p in tf_files(repo):
        if p.name.endswith(".tf.json"):
            continue
        for name, lists in _tf_definitions(p)[0].items():
            grants = lists.get("actions", set()) | lists.get("data_actions", set())
            denies = lists.get("not_actions", set()) | lists.get("not_data_actions", set())
            out[name] = (grants, denies, _rel(p, repo))
    return out


def table_actions(text: str) -> dict[str, set[str]]:
    """The tables of §3.0, row by row (`| **<role>** | `<action>`… |`): each role the first cell names
    — in bold, or a Terraform definition between backticks — and the actions of the second cell."""
    out: dict[str, set[str]] = {}
    for line in _section(text, MATRIX):
        if not line.startswith("| **"):
            continue
        cells = _cells(line)
        if len(cells) < 2:
            continue
        roles = re.findall(r"\*\*([^*]+)\*\*", cells[0]) + re.findall(r"`([a-z0-9_]+)`", cells[0])
        actions = set(re.findall(r"`([^`]+)`", cells[1]))
        for role in roles:
            out.setdefault(role.strip(), set()).update(actions)
    return out


def named_rights(repo: Path = REPO) -> dict[str, str]:
    """Each right the repository names that the matrix must name too (§3), beyond the actions §3.0
    holds role by role: every not-action of a role, every Graph permission and directory role a `.tf`
    names."""
    out: dict[str, str] = {}
    for grants, denies, where in role_actions(repo).values():
        for action in denies:
            out.setdefault(action, where)
    for p in tf_files(repo):
        if p.name.endswith(".tf.json"):
            continue
        for right in _tf_definitions(p)[1]:
            out.setdefault(right, _rel(p, repo))
    return out


def _env_names(path: Path) -> set[str]:
    text = path.read_text(encoding="utf-8")
    if path.name.endswith(".yml"):
        names = set(re.findall(r"\$\{([A-Z][A-Z0-9_]*)", text))
        names |= set(re.findall(r"^\s+([A-Z][A-Z0-9_]*):", text, re.M))
        # The list form of `environment:` (`- KEY=value`).
        names |= set(re.findall(r"^\s+-\s+['\"]?([A-Z][A-Z0-9_]*)=", text, re.M))
        return names
    # An example environment: its lines, and those left commented for the reader to fill.
    return set(re.findall(r"^(?:#\s*)?(?:export\s+)?([A-Z][A-Z0-9_]*)=", text, re.M))


def env_declarations(repo: Path = REPO) -> dict[str, str]:
    """`env:<NAME>` for each identity variable; the value is the first file that names it."""
    out: dict[str, str] = {}
    for rel in (COMPOSE, *ENV_FILES):
        for name in sorted(_env_names(repo / rel)):
            if IDENTITY_VAR.search(name):
                out.setdefault(f"env:{name}", rel)
    return out


def workflow_declarations(repo: Path = REPO) -> dict[str, str]:
    """`workflow:<file>:secrets.<NAME>`, `workflow:<file>:<job>:secrets-inherit` and
    `workflow:<file>:<job|*>:<permission>` (write only)."""
    out = {}
    for p in workflow_files(repo):
        text = p.read_text(encoding="utf-8")
        rel = _rel(p, repo)
        names = set(re.findall(r"secrets\.([A-Za-z_][A-Za-z0-9_]*)", text))
        names |= set(re.findall(r"secrets\[\s*['\"]([A-Za-z_][A-Za-z0-9_]*)['\"]\s*\]", text))
        for name in sorted(names):
            out[f"workflow:{p.name}:secrets.{name}"] = rel
        # Every secret at once, or one chosen at run time: the whole set, which no name says.
        if re.search(r"toJSON\(\s*secrets\s*\)", text):
            out[f"workflow:{p.name}:toJSON(secrets)"] = rel
        for expr in sorted(set(re.findall(r"secrets\[\s*([a-z][^\]'\"]*?)\s*\]", text))):
            out[f"workflow:{p.name}:secrets[{expr}]"] = rel
        doc = yaml.safe_load(text) or {}
        jobs = doc.get("jobs") or {}
        for job, spec in jobs.items():
            if (spec or {}).get("secrets") == "inherit":
                out[f"workflow:{p.name}:{job}:secrets-inherit"] = rel
        grants = [("*", doc.get("permissions"))]
        grants += [(job, (spec or {}).get("permissions")) for job, spec in jobs.items()]
        for job, perms in grants:
            if isinstance(perms, str) and perms == "write-all":
                out[f"workflow:{p.name}:{job}:write-all"] = rel
            elif isinstance(perms, dict):
                for perm, level in perms.items():
                    if level == "write":
                        out[f"workflow:{p.name}:{job}:{perm}"] = rel
    return out


def declarations(repo: Path = REPO) -> dict[str, str]:
    """Every declaration of the repository, by its key; the value is where it is."""
    out = {}
    for k in role_declarations(repo):
        out[k] = k
    out.update(terraform_declarations(repo))
    out.update(env_declarations(repo))
    out.update(workflow_declarations(repo))
    return out


def _section(text: str, heading: str) -> list[str]:
    """The lines under a heading of the map, written in French or in English (HEADINGS)."""
    lines = [HEADINGS.get(line, line) for line in text.splitlines()]
    try:
        start = lines.index(heading)
    except ValueError:
        return []
    out = []
    for line in lines[start + 1:]:
        if line.startswith("## "):
            break
        out.append(line)
    return out


def _cells(line: str) -> list[str]:
    return [c.strip() for c in line.strip().strip("|").split(" | ")]


def read_matrix(text: str) -> dict[str, list[str]]:
    """The matrix's lines, by their id: each table row of §3 whose first cell starts with `id`."""
    out = {}
    for line in _section(text, MATRIX):
        if not line.startswith("| `"):
            continue
        cells = _cells(line)
        m = LINE_ID.match(cells[0])
        if m:
            out[m.group(1)] = cells
    return out


def read_register(text: str) -> dict[str, list[str]]:
    """The register of §4: a declaration's key → the ids of the lines it feeds."""
    out = {}
    for line in _section(text, REGISTER):
        if not line.startswith("| `"):
            continue
        cells = _cells(line)
        if len(cells) < 2:
            continue
        key = cells[0].strip("`")
        out[key] = re.findall(r"`([a-z0-9-]+)`", cells[1])
    return out


def problems(repo: Path = REPO) -> list[str]:
    """What makes the map lie, each said once: empty when it holds."""
    out = []
    for rel in (COMPOSE, *ENV_FILES, DOC):
        if not (repo / rel).is_file():
            out.append(f"{rel}: not found — the map is not read without it")
    if out:
        return out
    text = (repo / DOC).read_text(encoding="utf-8")
    matrix = read_matrix(text)
    register = read_register(text)
    declared = declarations(repo)
    if not matrix:
        out.append(f"{DOC}: no line under “{MATRIX[3:]}”")
    for key in sorted(declared):
        if key not in register:
            out.append(f"{key} ({declared[key]}): declared in the repository, without its line in the register ({DOC}, §4)")
    for key in sorted(register):
        if key not in declared:
            out.append(f"{key}: in the register, but the repository no longer declares it — remove its line from the register")
        for ident in register[key]:
            if ident not in matrix:
                out.append(f"{key}: names the line `{ident}`, absent from the matrix")
        if key in declared and not register[key]:
            out.append(f"{key}: in the register, without any line of the matrix")
    fed = {ident for key in register if key in declared for ident in register[key]}
    for ident, cells in sorted(matrix.items()):
        if len(cells) != COLUMNS:
            out.append(f"`{ident}`: {len(cells)} columns, {COLUMNS} expected")
            continue
        source = SOURCE_WORDS.get(cells[-1], cells[-1])
        if source not in SOURCES:
            out.append(f"`{ident}`: “{source}” — the last column says {'; '.join(SOURCES)}")
        if not FRONTIER.search(cells[-2]):
            out.append(f"`{ident}`: no boundary of the threat model (§1 to §9)")
        if REPO_SOURCE in source and ident not in fed:
            out.append(f"`{ident}`: marked “{REPO_SOURCE}”, but no declaration of the repository feeds it")
        if source == PLANNED_SOURCE and ident in fed:
            out.append(f"`{ident}`: marked “{PLANNED_SOURCE}”, but the repository declares it already")
    for ident in PLANNED:
        if ident not in matrix:
            out.append(f"`{ident}`: the planned identity is missing from the matrix")
        elif SOURCE_WORDS.get(matrix[ident][-1], matrix[ident][-1]) != PLANNED_SOURCE:
            out.append(f"`{ident}`: must be marked “{PLANNED_SOURCE}”")
    tables = table_actions(text)
    for role, (grants, _denies, where) in sorted(role_actions(repo).items()):
        said = tables.get(role)
        if said is None:
            out.append(f"{role} ({where}): a role the repository defines, without its actions in §3.0")
        elif said != grants:
            extra, missing = sorted(said - grants), sorted(grants - said)
            out.append(f"{role} ({where}): its actions in §3.0 are not its own — in the repository only: "
                       f"{', '.join(missing) or 'none'}; in §3.0 only: {', '.join(extra) or 'none'}")
    named = "\n".join(_section(text, MATRIX))
    for right, where in sorted(named_rights(repo).items()):
        if f"`{right}`" not in named:
            out.append(f"{right} ({where}): a right the repository declares, named nowhere in the matrix (§3)")
    for key, name in sorted(role_declarations(repo).items()):
        rows = [matrix[i] for i in register.get(key, []) if i in matrix]
        if rows and not any(name and name in " ".join(cells) for cells in rows):
            out.append(f"{key}: the role “{name}” is named on none of its lines")
    return out


def main(argv: list[str] | None = None, repo: Path = REPO) -> int:
    args = sys.argv[1:] if argv is None else argv
    if args == ["list"]:
        for key, where in sorted(declarations(repo).items()):
            print(f"{key}\t{where}")
        return 0
    if args == ["check"]:
        found = problems(repo)
        for p in found:
            print(f"✗ {p}")
        if not found:
            print(f"✓ the identity map ({DOC}) holds every declaration of the repository")
        return 1 if found else 0
    print(__doc__.strip().splitlines()[2], file=sys.stderr)
    print("usage: identity_map.py check | list", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
