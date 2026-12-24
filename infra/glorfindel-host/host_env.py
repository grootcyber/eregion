"""Write host.env — the hosted Glorfindel's environment (Imladris) — from the operator's own.

    python infra/glorfindel-host/host_env.py infra/glorfindel-host/host.env   # .envrc loaded
    python infra/glorfindel-host/host_env.py --check infra/glorfindel-host/host.env

Only what the VM needs: the subscription, the model's key, the Discord bot (the VM runs
it: `docker compose --profile bot`), who may press its buttons, and the webhook. One file,
read by docker compose to fill docker-compose.yml: each container then receives only the
variables its own list names (M-3, #183) — the model's key the watch, the bot's token the
bot, the console's token the console. Never an Azure secret — the VM
authenticates by its managed identity, and AZURE_CLIENT_ID alone would make
DefaultAzureCredential look for a user-assigned identity that doesn't exist. Always
GLORFINDEL_READ_ONLY=1, and a console token drawn here, under its name, EREGION_CONSOLE_TOKEN.
Refuses to overwrite an existing file (the token would change).
Prints the keys it wrote, never a value.

A host.env written before UI-1 carries the token under its former name,
GLORFINDEL_WARROOM_TOKEN: it stays valid, nothing to rename. `--check` (run by
`make imladris-push`) says which name carries it — the console's rule: the new name
when it is not empty, else the former — and refuses a host.env with neither: pushed, it would
leave the console on the VM without a token. Never prints the token.

The model's key is the one its provider reads (OL1, #525; the rule: eregion_core/models.py,
`required_env`): ANTHROPIC_API_KEY for anthropic/… or the default, OPENAI_API_KEY for
openai/…, AZURE_API_KEY and AZURE_API_BASE (or GLORFINDEL_LLM_BASE_URL in its place) for
azure/…, MISTRAL_API_KEY for mistral/…, GEMINI_API_KEY for gemini/… (DEP7); no key for a local model (ollama/…), but
GLORFINDEL_LLM_BASE_URL — in the watch's container, LiteLLM's default address is the container
itself; nothing for an OpenAI-compatible model served at GLORFINDEL_LLM_BASE_URL (self-hosted).
An unknown provider is refused, with the list. The message names what is missing, never a
value. host.env carries only the keys of the configured models' providers, never another
provider's. `--check` (and `make imladris-model`, before it writes anything) holds a
host.env to the same rule, its model's variables read as the watch receives them. The analysis
model (EREGION_ANALYSIS_MODEL) writes the campaign reports, never a decision: its missing key,
or a local analysis model (it does not read GLORFINDEL_LLM_BASE_URL), is said, not refused.

The never_target list (NT1, #583; eregion_core/never_target.py), which the watch reads to write
an identity card's plan (IR1a): ids, no secret, copied from the operator's environment like the
rest — each one's source a Terraform output, named in NEVER_TARGET, never read here. One empty,
or an entry that is no object id, is said, by the writing and by `--check`, never refused — with one
exception since IR1ci: the identity executor's client id is also its own application, and one that is no
GUID is refused by `identity_problems` (below). An unreadable list refuses every identity — each verb
of a plan a human's step, closed, not a breakdown. What is said names the variable and its source, never a value; the executor's client
id empty is said as information (ℹ): it stays empty as long as the executor is not enabled. Since IR1ci
(#1495), the executor's application is the test tenant's (an output of infra/dir-tenant, read in window
B), and the test tenant's own list (EREGION_DIR_TENANT_NEVER_TARGET, IR1ca) is copied the same way,
said as information when empty.

The identity executor's switch and environment (IR1ci; docs/operations.md, « L'exécuteur d'identité sur
Imladris »): written in host.env by hand at gesture 5, never copied here. `--check` refuses a switch
other than « 1 », an id that is no GUID (identity's, or the watch's reader's), and, with the switch, one of
identity's variables empty or the two tenants the same (`identity_problems`) — the variable named, never
its value. IR1ch (#1503) adds the operator's public key, EREGION_OPERATOR_KEY, the line `make operator-key`
prints on the workstation: one identity would not read is refused, and with the switch, so is its absence.
IR1ck (#1507) holds --check as strict as identity's contract, or stricter, switch on or off: a value that is
only a comment, a `$`, a group identity would not take; with the switch, its subscription equal to
AZURE_SUBSCRIPTION_ID.

The azurerm canary's appid (CAN2, #605), EREGION_RULE_CANARY_APPID: the bench's copy of
nsg-change-outside-glorfindel takes it from the watch's environment to set the canary's runs aside.
An id, no secret, copied like the rest; empty or no GUID, it is said (`canary_warning`), never
refused — the shipped rule runs, and the canary makes its cards.

The tenant's « Managed Service Identity » principal (MID1, #981), EREGION_ENTRA_MSI_ACTOR_ID: its object
id, which Entra's adapter reads in the watch's environment to set aside, from entra-credential-added, the
certificate Azure puts on a managed identity it creates (glorfindel/providers/azure/entra_msi.py). An id,
no secret, copied like the rest; empty, nothing is set aside (not said here: the watch's status says it).
A value that is no object id is **refused**, by the writing and by `--check`, the variable named, never
the value: the watch would set nothing aside, and the push would hide it (`msi_problem`).

Orodruin's identity (SLF2, #1010), EREGION_ORODRUIN_PRINCIPAL_ID: the object id of its managed identity's
principal (`terraform -chdir=infra/orodruin output -raw principal_id`), which the watch reads to set aside,
from data-exfiltration-blob, Orodruin's writes in its exercise channel (glorfindel/own_channel.py). An id,
no secret, copied like the rest; empty, nothing is set aside (the watch's status says it). A value that is
no object id is **refused**, as MID1's, the variable named, never the value (`orodruin_problem`).

Orodruin's identity for the lift (INJ1, #1586), GLORFINDEL_INJECTOR_PRINCIPALS: the same object id, which LEV3
reads (glorfindel/response/lift.py, `injector_principals`) to prove that a restore follows an exercise — its
gestures on the VM inside a window of its channel. `make orodruin-principal` prints its line for .envrc.
Copied like REC1's GLORFINDEL_RESTORE_PRINCIPALS: object ids separated by commas; one entry that is no object
id is **refused**, by the writing, by `--check` and by `--add`, the variable named, never the value
(`injector_problem`). Empty: nothing written, no exercise ever proven (the watch says it at its start).

Orodruin's identity on a card of the control plane (WHO2, #2021), EREGION_INJECTOR_OBJECT_ID: the same object
id again, which the watch reads (glorfindel/injector_identity.py) to name Orodruin on a card and to keep an
exercise one only when Orodruin made the operation. Object ids, commas or spaces, as the watch reads them
(eregion_core.never_target.ids); one entry that is no object id is **refused**, by the writing, by `--check`
and by `--add`, the variable named, never the value (`injector_object_problem`). Empty: nothing written, every
card of the control plane in an exercise window real (detection only, the card says why).

The Stratus engine and its dedicated subscription (WSUB1, #2052): EREGION_STRATUS_SUBSCRIPTION (one GUID, the
name orodruin.env gives it), EREGION_STRATUS_OBJECT_ID and EREGION_STRATUS_CLIENT_ID (the engine's service
principal, its application), EREGION_PROTECTED_SUBSCRIPTIONS (where the engine never arms): the watch reads them
(glorfindel/engine_exercise.py, glorfindel/injector_identity.py) to keep an operation of the control plane on
the dedicated subscription an exercise only when the engine made it, in its window. Ids, no secret, copied
like the rest. A value that is not what the watch reads, or a dedicated subscription that is the watch's own
(AZURE_SUBSCRIPTION_ID) or a protected one, is **refused**, by the writing, by `--check` and by `--add`, the
variable named, never the value (`stratus_problem`). Empty: nothing written, no card of the control plane on
that subscription an exercise (the card says why).

`--add NAME host.env` (`make imladris-env-injector`): on an Imladris in place, the one line of NAME (ADDABLE)
written from the operator's environment into the existing host.env — its line replaced, or appended — every
other line kept to the byte (the console's token, the queue's keys, identity's lines, all written by hand).
GLORFINDEL_RESTORE_PRINCIPALS too (SUI5, `make imladris-env-restore-principals`): its value the one make
imladris-env writes (unquoted, `unsafe`), nothing more checked — the operator's environment decides it, as for
a new host.env.
The writing itself never touches an existing host.env: it refuses (the token would change).

A value written, any of COPIED, never holds a line break, a carriage return, a quote, a `$` or a
backslash (one pair of quotes around it is unwrapped, as compose reads it): refused, the
variable named, never the value — a line break would add a variable of its own to host.env, a
quote left open would make compose refuse the whole file, a `$` would be interpolated by compose
(`'a$HOME'` written `a$HOME`: the watch would receive a path), a backslash read as an escape.
`--check` refuses a line whose value opens a quote it never closes, or holds a backslash inside
quotes (`"abc\\"`: compose takes the next line into the value, or refuses the file).
"""
from __future__ import annotations

import errno
import os
import re
import secrets
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from eregion_core.models import (  # noqa: E402
    BASE_URL, DEFAULT_ANALYSIS_MODEL, LOCAL_PROVIDERS, PROVIDER_ENV, UnknownProvider, missing_env,
    model_provider,
)
from eregion_core.never_target import ids  # noqa: E402

# OL1: every provider's variables — docker-compose.yml (x-models) passes them all to the watch.
# host.env carries only those of the configured models' providers (carried_keys), never another
# provider's key: an operator's .envrc may hold several.
MODEL_KEYS = ("ANTHROPIC_API_KEY", "OPENAI_API_KEY", "MISTRAL_API_KEY", "GEMINI_API_KEY", "AZURE_API_KEY",
              "AZURE_API_BASE", "AZURE_API_VERSION")
# NT1 (#583): the never_target list, to the watch alone (docker-compose.yml) — each variable, its
# source (a Terraform output, read by the operator into .envrc), and what its absence leaves.
_ORODRUIN_OUT = "terraform -chdir=infra/orodruin output -raw"
_HOST_OUT = "terraform -chdir=infra/glorfindel-host output -raw"
# IR1ci (#1495): the test tenant's module (IR1cc writes these outputs), read by its make target, never
# by a raw terraform the operator types (IR1cc).
_DIR_OUT = "make -s dir-tenant-output NAME="
NEVER_TARGET = {
    "EREGION_OPERATOR_OBJECT_ID": (
        f"{_ORODRUIN_OUT} operator_object_id",
        "the watch cannot read the never_target list: every action in an identity plan (IR1a) requires human execution"),
    "EREGION_PROTECTED_IDENTITIES": (
        f"{_ORODRUIN_OUT} protected_identities, and the executor object ID ({_HOST_OUT} "
        "identity_executor_object_id), separated by commas",
        "the watch never_target list omits Orodruin and the watches: an identity plan could target them"),
    # IR1cb, IR1ci: the identity executor's application in the tenant it acts in — the test tenant's.
    "EREGION_IDENTITY_EXECUTOR_CLIENT_ID": (
        f"{_DIR_OUT}dir_tenant_identity_client_id",
        "the watch never_target list omits the identity executor (empty while it is not applied in the test tenant)"),
    # IR1ca (#1491): the test tenant's own list, beside the real tenant's (eregion_core/never_target.py, of_tenant).
    "EREGION_DIR_TENANT_NEVER_TARGET": (
        f"{_DIR_OUT}dir_tenant_never_target",
        "every identity of the test tenant is refused: each step of a test tenant card's plan is a human's"),
}
# Empty as long as the identity executor is not applied in the test tenant: said, never as a warning.
EXECUTOR = "EREGION_IDENTITY_EXECUTOR_CLIENT_ID"
DIR_NEVER = "EREGION_DIR_TENANT_NEVER_TARGET"
QUIET = (EXECUTOR, DIR_NEVER)
# What a value written into host.env never holds (NT1 review, measured with `docker compose
# config`): a line break adds a line — a variable of its own, which compose reads (the signed
# queue switched on, its keys); a quote compose opens and never closes refuses the whole file, and
# no service starts on Imladris; compose interpolates a `$` (second review: `'a$HOME'`, unwrapped, gave
# the watch a path) and reads a backslash as an escape. Every value copied, not only the list's.
UNSAFE = {"\n": "a line break", "\r": "a carriage return", "$": "a dollar sign", "\\": "a backslash",
          '"': "a quote", "'": "a quote"}
COPIED = ("AZURE_SUBSCRIPTION_ID", "AZURE_WORKSPACE_ID",
          "GLORFINDEL_LLM_MODEL", "GLORFINDEL_LLM_BASE_URL", *MODEL_KEYS,
          "GLORFINDEL_WEBHOOK_URL", "GLORFINDEL_BACKUP_VAULT",
          "DISCORD_BOT_TOKEN", "DISCORD_CHANNEL_ID", "DISCORD_PING_ROLE",
          "DISCORD_ALLOWED_USERS", "DISCORD_ALLOWED_ROLES",
          "EREGION_EXERCISE_CHANNEL", "EREGION_WATCH_CHANNEL",
          # IA1: the analysis AI's model, never Glorfindel's — the hosted watch writes the
          # campaign reports with it (analysis/hosted_report.py).
          "EREGION_ANALYSIS_MODEL",
          # CAN2: the azurerm canary's appid, which the bench's copy of nsg-change-outside-glorfindel
          # takes from the watch's environment (`env_guids`) — an id, no secret.
          "EREGION_RULE_CANARY_APPID",
          # MID1: the tenant's « Managed Service Identity » principal's object id, which Entra's adapter
          # reads to set aside the certificate Azure puts on a managed identity it creates — an id, no secret.
          "EREGION_ENTRA_MSI_ACTOR_ID",
          # SLF2: Orodruin's identity, whose writes in its exercise channel the watch sets aside from
          # data-exfiltration-blob — an id, no secret.
          "EREGION_ORODRUIN_PRINCIPAL_ID",
          # REC1: the principals that restore from the workstation (their object ids or appIds) —
          # whose Run Command, in the activity log, proves a neutralization to the watch. Ids, no secret.
          "GLORFINDEL_RESTORE_PRINCIPALS",
          # INJ1: Orodruin's identity, whose gestures inside an exercise window prove, to LEV3, that a
          # restore follows an exercise (glorfindel/response/lift.py) — ids, no secret.
          "GLORFINDEL_INJECTOR_PRINCIPALS",
          # WHO2: Orodruin's identity again, whose operations on the control plane the watch names, and alone
          # keeps as an exercise inside a window (glorfindel/injector_identity.py) — ids, no secret.
          "EREGION_INJECTOR_OBJECT_ID",
          # WSUB1: the Stratus engine's dedicated subscription and identity, and where it never arms — the watch
          # keeps an operation there an exercise only when the engine made it (glorfindel/engine_exercise.py).
          "EREGION_STRATUS_SUBSCRIPTION", "EREGION_STRATUS_OBJECT_ID", "EREGION_STRATUS_CLIENT_ID",
          "EREGION_PROTECTED_SUBSCRIPTIONS",
          # NT1: who is never a target, read by the watch (eregion_core/never_target.py).
          *NEVER_TARGET)
CANARY = "EREGION_RULE_CANARY_APPID"
MSI_ACTOR = "EREGION_ENTRA_MSI_ACTOR_ID"
ORODRUIN = "EREGION_ORODRUIN_PRINCIPAL_ID"
INJECTOR = "GLORFINDEL_INJECTOR_PRINCIPALS"
INJECTOR_OBJECT = "EREGION_INJECTOR_OBJECT_ID"
# INJ1: what `--add` may write into an existing host.env, one line, from the operator's environment (WHO2: and
# the injector's identity on a card of the control plane).
STRATUS_SUB = "EREGION_STRATUS_SUBSCRIPTION"
STRATUS_IDS = ("EREGION_STRATUS_OBJECT_ID", "EREGION_STRATUS_CLIENT_ID")
PROTECTED_SUBS = "EREGION_PROTECTED_SUBSCRIPTIONS"
STRATUS = (STRATUS_SUB, *STRATUS_IDS, PROTECTED_SUBS)
# SUI5: the principals that restore (REC1) — their Run Command, then their deallocation, alone decide the
# neutralization the lift reads. `--add` writes the value make imladris-env would write, nothing more checked
# (the writing checks nothing more either): it changes how the line reaches host.env, never who decides it.
RESTORE = "GLORFINDEL_RESTORE_PRINCIPALS"
ADDABLE = (INJECTOR, INJECTOR_OBJECT, *STRATUS, RESTORE)
# The model's key is required by its provider (model_missing), never here.
REQUIRED = ("AZURE_SUBSCRIPTION_ID",)
MODEL = "GLORFINDEL_LLM_MODEL"
ANALYSIS = "EREGION_ANALYSIS_MODEL"
# The console's token, and its former name (eregion_console/api.py, console_token).
TOKEN = "EREGION_CONSOLE_TOKEN"
LEGACY_TOKEN = "GLORFINDEL_WARROOM_TOKEN"
# FS1c: the signed action queue — never copied from the operator's environment: its keys are this
# workstation's, Imladris's are its own (`make imladris-queue-keys`). Written in host.env by hand;
# --check holds them together. FSD1 (#1597): the queue is the default — an empty flag is « 1 », and the
# keys are asked of it; « 0 » turns it off — FS1e (#1599): no gesture from the console nor the bot then, the
# watch's CLI alone.
QUEUE_FLAG = "EREGION_ACTION_QUEUE"
QUEUE_KEYS = "EREGION_QUEUE_KEYS"
QUEUE_OFF = "0"
FIRST_QUEUE_GESTURE = (f"make imladris-queue-keys, its line in host.env, the line {QUEUE_FLAG}={QUEUE_OFF} removed, "
                       "and make imladris-push again: the signed action queue, the default, takes the gestures")
QUEUE_GESTURE = ("make imladris-queue-keys, then its line in host.env, then make imladris-push (docs/operations.md, "
                 "“La file d'actions signée”) — EREGION_ACTION_QUEUE=0 turns the queue off: no gesture from the "
                 "console nor the bot then, the watch's CLI alone")


def queue_problems(env: dict) -> list[str]:
    """FS1c, FSD1: what keeps Imladris's queue from taking a gesture, said before the push — the queue's own
    reading (eregion_core/action_queue.py, ``env_problems``): a flag other than empty, « 0 » or « 1 »; or the
    queue on — its default, the flag empty — without the console's key pinned at the watch, or without the
    bot's while the bot runs (DISCORD_BOT_TOKEN): pushed, the console of Imladris would grey every write and
    the watch refuse them all (no_key_pinned). Empty: nothing to say."""
    from eregion_core.action_queue import env_problems
    return env_problems({k: env.get(k, "") for k in (QUEUE_FLAG, QUEUE_KEYS, "DISCORD_BOT_TOKEN")})


# IR1ci (#1495): the identity executor's switch (Q9.5) and what it reads, held together by --check before the
# push — never copied from the operator's environment: written in host.env by hand, at gesture 5
# (docs/operations.md, « L'exécuteur d'identité sur Imladris »). Its contract refuses the same at its start
# (eregion_core/identity_tenant.py, IR1cb): said here before the push, the variable named, never its value.
IDENTITY_FLAG = "EREGION_IDENTITY_QUEUE"
IDENTITY_IDS = ("EREGION_IDENTITY_TENANT_ID", "EREGION_TENANT_ID", "EREGION_IDENTITY_SUBSCRIPTION_ID",
                EXECUTOR)
IDENTITY_GROUP = "EREGION_IDENTITY_RG"
# The watch's reader of the test tenant's directory (IR1cg): its application id, a GUID when set.
READER = "EREGION_DIR_READER_CLIENT_ID"
# IR1ch (#1503): the operator's public key, pinned at identity — the line `make operator-key` prints on the
# workstation; without it, identity refuses every heavy verb (eregion_core/identity_operator.py, pinned).
OPERATOR_KEY = "EREGION_OPERATOR_KEY"
# IR1ck: the real tenant's subscription, which every Eregion process reads — never the test tenant's.
REAL_SUBSCRIPTION = "AZURE_SUBSCRIPTION_ID"
# IR1ce (#1652): identity's PUBLIC key, under which its receipts are read — pinned by the watch (IR1d, which holds
# each write of Entra under identity's identity to its receipt) and by the console (IR1ce, which says on the card
# what came of a request): the key identity draws at its first start on Imladris (never the workstation's), its
# line printed by make imladris-identity-key. Empty: every write of identity's a critical card at the watch, and
# the console deposits and says it reads no receipt; one no reader would take is refused.
RECEIPTS_KEY = "EREGION_IDENTITY_KEY"
# TOT1 (#685), AL1: the restore executor's PUBLIC key, pinned by the watch alone — under it, the watch believes the
# executor's receipts, and sets aside only its declared restore writes on the VM approved (name and code), in
# their window. Its line printed by make imladris-restore-key. Empty: every write of the executor a critical card.
RESTORE_KEY = "EREGION_RESTORE_KEY"
RESTORE_FLAG = "EREGION_RESTORE_QUEUE"


def identity_problems(env: dict) -> list[str]:
    """IR1ci: what keeps identity, or the watch's reader, from reading their environment, said before the
    push — a switch identity does not read (« 1 » only); an id that is no GUID (the reader's, or one of
    identity's); an operator key identity would not read (IR1ch); with the switch, one of identity's
    variables empty, the operator's key missing, or the two tenants the same. IR1ck, as strict as identity's
    contract or stricter, switch on or off: a value that is only a comment (Compose gives « # … » to the
    container); a `$` (Compose would replace what follows it); a group identity would not take
    (identity_tenant.group_name: no `.`, no `..`, no path); and, with the switch, the test tenant's
    subscription equal to AZURE_SUBSCRIPTION_ID — which identity never receives, so its contract cannot
    compare: said here. Empty: nothing to say."""
    from eregion_core.identity_operator import pinned
    from eregion_core.identity_tenant import group_name
    names = (IDENTITY_FLAG, *IDENTITY_IDS, IDENTITY_GROUP, READER, OPERATOR_KEY)
    out = [f"{n} holds only a comment, which Compose takes as its value — leave it empty, the comment on its "
           "own line" for n in names if env.get(n, "").lstrip().startswith("#")]
    out += [f"{n} holds a “$”: Compose would replace what follows it" for n in names if "$" in env.get(n, "")]
    if (group := env.get(IDENTITY_GROUP, "")) and not group_name(group):
        out.append(f"{IDENTITY_GROUP} is no resource group's name identity takes (letters, digits, ._()-, "
                   "never a path nor ending in “.”)")
    flag = env.get(IDENTITY_FLAG, "")
    if flag not in ("", "1"):
        out.append(f"{IDENTITY_FLAG} is not “1”: identity reads “1” only — anything else leaves it off")
    for name in (*IDENTITY_IDS, READER):
        value = env.get(name, "")
        if value and not _GUID.fullmatch(value):
            out.append(f"{name} is no object id (a GUID)")
    operator = env.get(OPERATOR_KEY, "")
    if operator and pinned({OPERATOR_KEY: operator})[0] is None:
        out.append(f"{OPERATOR_KEY} is no operator key (ed25519:<base64 of 32 bytes>, the line make operator-key "
                   "prints)")
    if flag == "1":
        out += [f"{IDENTITY_FLAG}=1 with {name} empty: identity stays passive"
                for name in (*IDENTITY_IDS, IDENTITY_GROUP) if not env.get(name, "")]
        if not operator:
            out.append(f"{IDENTITY_FLAG}=1 with {OPERATOR_KEY} empty: identity would refuse every heavy verb — "
                       "make operator-key, on the workstation, prints its line")
        tenant, real = (env.get(n, "").lower() for n in IDENTITY_IDS[:2])
        if tenant and tenant == real:
            out.append(f"{IDENTITY_IDS[0]} and {IDENTITY_IDS[1]} name the same tenant: the test tenant is never the "
                       "real one, identity stays passive")
        sub, real_sub = (env.get(n, "").lower() for n in (IDENTITY_IDS[2], REAL_SUBSCRIPTION))
        if sub and sub == real_sub:
            out.append(f"{IDENTITY_IDS[2]} names the subscription of {REAL_SUBSCRIPTION}: the test tenant's is never "
                       "the real one's")
    return out


RECEIPTS_SAID = "identity's receipts would be believed by no reader — "


def receipts_key_problems(env: dict) -> list[str]:
    """IR1ce: identity's public key (EREGION_IDENTITY_KEY), the one under which identity's receipts are read —
    by the watch, to hold each write of identity's to its receipt (IR1d), and by the console, to say on the card
    what identity did of a request: a comment, a `$`, or a key no reader takes (both read it through
    ``identity_receipts.pinned_key``). Empty: nothing to say here (``receipts_key_warning``)."""
    from eregion_core.identity_receipts import pinned_key
    value = env.get(RECEIPTS_KEY, "")
    if value.lstrip().startswith("#"):
        return [f"{RECEIPTS_KEY} holds only a comment, which Compose takes as its value — leave it empty, the "
                "comment on its own line"]
    if "$" in value:
        return [f"{RECEIPTS_KEY} holds a “$”: Compose would replace what follows it"]
    if value and pinned_key({RECEIPTS_KEY: value}) is None:
        return [f"{RECEIPTS_KEY} is no key the watch or the console reads (ed25519:<base64 of 32 bytes>, the line "
                "make imladris-identity-key prints)"]
    return []


def receipts_key_warning(env: dict) -> str:
    """IR1ce: the switch on and identity's public key empty — said, never refused: every write of identity's in
    Entra is a critical card at the watch (IR1d), and the console deposits, its identity cards saying they read
    no receipt. The way to pin it: make imladris-identity-key (IR1d), then make imladris-push."""
    if env.get(IDENTITY_FLAG, "") == "1" and not env.get(RECEIPTS_KEY, ""):
        return (f"{RECEIPTS_SAID}{IDENTITY_FLAG}=1 with {RECEIPTS_KEY} empty: every write of identity's in Entra a "
                "critical card at the watch, and the console's identity cards say they read no receipt — once "
                "identity has drawn its key, make imladris-identity-key prints its line, then make imladris-push")
    return ""


def restore_key_problems(env: dict) -> list[str]:
    """TOT1, AL1: the restore executor's public key (EREGION_RESTORE_KEY), as the watch reads it
    (``restore_queue.pinned_key``) — a comment, a `$`, or a key it would not take; never its value. Empty:
    nothing to say here (``restore_key_warning``)."""
    from eregion_core import watch_key
    value = env.get(RESTORE_KEY, "")
    if value.lstrip().startswith("#"):
        return [f"{RESTORE_KEY} holds only a comment, which Compose takes as its value — leave it empty, the "
                "comment on its own line"]
    if "$" in value:
        return [f"{RESTORE_KEY} holds a “$”: Compose would replace what follows it"]
    if value and watch_key.parse_pin(value.strip())[0] is None:
        return [f"{RESTORE_KEY} is no key the watch reads (ed25519:<base64 of 32 bytes>, the line make "
                "imladris-restore-key prints)"]
    return []


def restore_key_warning(env: dict) -> str:
    """TOT1, AL1: the restore's flag on and the executor's key empty — said, never refused: every write of the
    executor in the activity log a critical card at the watch, a restore approved by its name and code too. TOT1b:
    with the gestures that make the containers read them (docs/operations.md, « Allumer le restore depuis un bouton
    (TOT1) », steps 3 and 6) — a push only lays .env on Imladris."""
    if env.get(RESTORE_FLAG, "") == "1" and not env.get(RESTORE_KEY, ""):
        return (f"{RESTORE_FLAG}=1 with {RESTORE_KEY} empty: every write of the restore executor a critical card at "
                "the watch, the restores approved by their name and code too — once the executor has drawn its "
                "key, make imladris-restore-key prints its line, then make imladris-push. A push only lays .env on "
                "Imladris: the watch, the console and the bot read the flag once recreated — make imladris-ssh, then "
                "cd eregion && docker compose --profile bot up -d watch war-room bot; the watch reads the key once "
                "recreated — cd eregion && docker compose up -d --no-deps watch (docs/operations.md, “Allumer le "
                "restore depuis un bouton (TOT1)”, steps 3 and 6)")
    return ""


# TOT1b: a line deploy.sh (restore_flag) takes as naming the restore's flag, as its greps do — no comment line (« # »
# after ASCII blanks, as compose skips it), its name anywhere on the line but inside a longer name, then `=` or `:`
# after anything but a letter of a name. Wider than compose, on the safe side: it takes every line compose reads as
# setting the flag — after a blank beyond ASCII, after `export`, after another variable's closing quote
# (`FOO="x" KEY=0`; measured: docker compose config, tests/unit/test_host_notoken.py) — and a few it does not
# (`FOO=x KEY=0`, `FOO=bar # KEY=0`), refused alike. The forms of it that compose and deploy.sh (RESTORE_ON) read
# alike: « 1 » (`1`, `"1"`, `'1'`, blanks around, a comment after) or empty (`KEY=`, `KEY=""`, `KEY=''`). Any other
# line that names it is refused: deploy.sh would keep the executor stopped while compose may hand the services
# another value — « 1 » for some (`KEY: 1`, `$X`, a blank beyond ASCII, `FOO="x" KEY=1`).
_RESTORE_COMMENT = re.compile(r"[ \t\n\r\f\v]*#")
_RESTORE_LINE = re.compile(r"(?<![A-Za-z0-9_])" + RESTORE_FLAG + r"[^A-Za-z0-9_]*[=:]")
_RESTORE_ALIKE = re.compile(r"[ \t]*(?:export[ \t]+)?" + RESTORE_FLAG + r"[ \t]*=[ \t]*"
                            r"(?:1[ \t]*(?: #.*)?|(?:\"1\"|'1'|\"\"|'')[ \t]*(?:#.*)?|)", re.ASCII)


def restore_flag_problems(text: str) -> list[str]:
    """TOT1b: the lines of a host.env (its text, cut at « \\n » as compose cuts it, a CRLF end dropped) that name the
    restore's flag, no comment line, in a form other than the ones compose and deploy.sh read alike (`=1`, empty) —
    their numbers, never their values. Empty: nothing to say."""
    bad = [str(n) for n, line in enumerate(text.split("\n"), 1)
           if not _RESTORE_COMMENT.match(line) and _RESTORE_LINE.search(line)
           and not _RESTORE_ALIKE.fullmatch(line.removesuffix("\r"))]
    if not bad:
        return []
    return [f"{RESTORE_FLAG} on line {', '.join(bad)} is neither {RESTORE_FLAG}=1 nor empty as deploy.sh reads it: "
            "the restore executor kept stopped while compose may hand the watch, the console and the bot another "
            f"value — write {RESTORE_FLAG}=1 (on) or {RESTORE_FLAG}= (off), alone on its line"]


# CFG5 (#1319): the configuration asked through the queue. FS1f (#1600): the file's mounts no longer follow the
# flag — the watch writes it (rw), the console reads it (ro), whatever the flag (docker-compose.yml's defaults).
CONFIG_FLAG = "EREGION_CONFIG_QUEUE"
CONFIG_MOUNTS = {"EREGION_CONFIG_WATCH_MOUNT": "rw", "EREGION_CONFIG_CONSOLE_MOUNT": "ro"}


def config_queue_problems(env: dict) -> list[str]:
    """CFG5, FS1f: what keeps the configuration's queue from holding together, said before the push — a flag it
    does not read (« 1 » only), the flag with the action queue off (EREGION_ACTION_QUEUE=0; on by default since
    FSD1), or a mount of the file set to anything but its FS1f default (the watch rw, the console ro: the watch
    alone writes the mode; the watch ro would refuse every mode asked). The console's line is no longer read
    (SEC-Ja: compose mounts its file ro, hard-coded), yet `rw` there is still refused: a host.env that asks the
    console to write would say what does not happen — the line is to be emptied. Empty: nothing to say."""
    flag = env.get(CONFIG_FLAG, "")
    if flag not in ("", "1"):
        return [f"{CONFIG_FLAG}={flag[:20]!r}: it reads \"1\" only — anything else leaves it off"]
    out = []
    from eregion_core.action_queue import enabled
    if flag == "1" and not enabled({QUEUE_FLAG: env.get(QUEUE_FLAG, "")}):
        out.append(f"{CONFIG_FLAG}=1 with {QUEUE_FLAG}=0: no request of the configuration is ever taken")
    for name, want in CONFIG_MOUNTS.items():
        if (env.get(name, "") or want) != want:
            out.append(f"{name}={env.get(name, '')[:10]!r}: {want}, its default since FS1f — leave the line empty")
    return out


def model_missing(environ: dict) -> tuple[str, list[str]]:
    """(the provider of the decision model, the variables it needs that `environ` leaves
    empty). An unknown provider: SystemExit, with the list — never the value."""
    model = environ.get(MODEL, "")
    try:
        return model_provider(model), missing_env(model, environ)
    except UnknownProvider as exc:
        raise SystemExit(f"{MODEL}: {exc}") from None


def _analysis_provider(environ: dict) -> str:
    """The analysis model's provider, "" when it names none known."""
    try:
        return model_provider(environ.get(ANALYSIS, "") or DEFAULT_ANALYSIS_MODEL)
    except UnknownProvider:
        return ""


def analysis_warning(environ: dict) -> str:
    """What the analysis model lacks, said: it writes the campaign reports (IA1), never a
    decision — a report that fails is given up after 3 attempts. "" when nothing. A local
    analysis model is said too: the analysis never passes GLORFINDEL_LLM_BASE_URL
    (analysis/campaign_report.py, analysis/triage.py), so it would call the watch's container."""
    provider = _analysis_provider(environ)
    if not provider:
        return (f"⚠ {ANALYSIS} names no known provider ({', '.join(PROVIDER_ENV)}): campaign reports will fail.")
    if provider in LOCAL_PROVIDERS:
        return (f"⚠ the analysis model ({ANALYSIS}) is local and ignores "
                f"{BASE_URL}: it would call the watch container itself, "
                "and campaign reports would fail. Configure a hosted analysis model and its provider key.")
    lacking = [k for k in PROVIDER_ENV[provider] if not environ.get(k)]
    if not lacking:
        return ""
    return (f"⚠ the analysis model ({ANALYSIS}, default {DEFAULT_ANALYSIS_MODEL}) needs "
            f"{', '.join(lacking)}, which is missing. Campaign reports will fail. Set the key or choose another model in {ANALYSIS}.")


def never_target_warnings(environ: dict) -> list[str]:
    """What the watch's never_target list lacks, said — one line a variable, its source named,
    never its value: an empty one, or one with an entry that is no object id (read strictly, as
    eregion_core/never_target.py reads it: the whole list then refuses every identity). Never a
    refusal: the absence leaves every verb of a plan a human's step, closed."""
    said = []
    for name, (source, left) in NEVER_TARGET.items():
        got, bad = ids(environ.get(name, ""))
        if bad:
            said.append(f"⚠ {name} contains {len(bad)} entries that are not object IDs. The watch cannot read its "
                        "never_target list, so each action in an identity plan requires human execution. "
                        f"Source: {source}.")
        elif not got:
            mark = "ℹ" if name in QUIET else "⚠"
            said.append(f"{mark} {name} is empty: {left}. Source: {source}.")
    return said


_GUID = re.compile(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}")


def canary_warning(value: str) -> str:
    """CAN2: the azurerm canary's appid, as the watch reads it — said when it is set but no GUID
    (the watch ignores it: the canary's runs make their cards, the shipped rule running). Empty is
    not said here (a deployment without the bench's layer has no use of it): the watch says it, when
    a rule of its layer needs it. Never the value; never a refusal. "" otherwise."""
    value = value.strip()
    if not value or _GUID.fullmatch(value):
        return ""
    return (f"⚠ {CANARY} is not a GUID: the watch ignores it. The shipped rule runs and azurerm canary runs "
            "produce nsg-change-outside-glorfindel cards. Use the canary principal's app ID "
            "(docs/operations.md, “Le canari azurerm, sans secret”).")


def msi_problem(value: str) -> str:
    """MID1: the « Managed Service Identity » principal's object id, as the watch reads it
    (entra_msi.actor_id) — a refusal when it is set and no object id (a GUID), "" otherwise (empty:
    nothing set aside, the watch's status says it). Never the value."""
    value = value.strip()
    if not value or _GUID.fullmatch(value):
        return ""
    return (f"{MSI_ACTOR} is no object id (a GUID): the watch would set nothing aside of the certificates "
            "Azure puts on the managed identities it creates (entra-credential-added). Its value is not "
            "printed — remove its line and write it again by the shell, never copied from the screen: step 1 "
            "of infra/glorfindel-host/README.md, “Le principal Managed Service Identity (MID1)” "
            "(echo \"EREGION_ENTRA_MSI_ACTOR_ID=$(az ad sp list --filter …)\" >> host.env), then its checks.")


def orodruin_problem(value: str) -> str:
    """SLF2: Orodruin's identity, as the watch reads it (own_channel.of_env) — a refusal when it is set
    and no object id (a GUID), "" otherwise (empty: nothing set aside, the watch's status says it).
    Never the value."""
    value = value.strip()
    if not value or _GUID.fullmatch(value):
        return ""
    return (f"{ORODRUIN} is no object id (a GUID): the watch would set nothing aside of Orodruin's writes in "
            "its exercise channel (data-exfiltration-blob). Its value is not printed — remove its line and "
            "write it again by the shell, never copied from the screen: infra/glorfindel-host/README.md, "
            "“L'identité d'Orodruin (SLF2)” (P=$(terraform -chdir=infra/orodruin output -no-color -raw "
            "principal_id), then print -r -- \"EREGION_ORODRUIN_PRINCIPAL_ID=$P\" >> host.env), then its checks.")


def injector_problem(value: str) -> str:
    """INJ1: Orodruin's identity for the lift, as LEV3 reads it (lift.injector_principals: split on commas,
    each entry stripped) — a refusal when one entry is no object id (a GUID), or when the value names none;
    "" otherwise (empty: no exercise ever proven, the watch says it at its start). Never the value."""
    value = value.strip()
    if not value:
        return ""
    entries = [e.strip() for e in value.split(",") if e.strip()]
    if entries and all(_GUID.fullmatch(e) for e in entries):
        return ""
    return (f"{INJECTOR} is no list of object ids (GUIDs, separated by commas): the watch would never prove an "
            "exercise, each restore following the rule of a real incident. Its value is not printed — set "
            "it again from the line make orodruin-principal prints (docs/operations.md, “L'identité "
            "d'Orodruin pour la levée (INJ1)”).")


def injector_object_problem(value: str) -> str:
    """WHO2: Orodruin's identity on a card, as the watch reads it (injector_identity.from_env: `ids`, commas or
    spaces) — a refusal when one entry is no object id; "" otherwise (empty: every card of the control plane
    in an exercise window real, the card says why). Never the value."""
    if not ids(value)[1]:
        return ""
    return (f"{INJECTOR_OBJECT} is no list of object ids (GUIDs): the watch would know no injector, every card "
            "of the control plane in an exercise window real. Its value is not printed — set it again from the "
            "value make orodruin-principal prints (docs/operations.md, “L'injecteur sur une carte (WHO2)”).")


def stratus_problem(env: dict) -> str:
    """WSUB1: the Stratus engine's variables, as the watch reads them (engine_exercise.config,
    injector_identity.from_env) — a refusal when the dedicated subscription is no GUID, or is the watch's own
    (AZURE_SUBSCRIPTION_ID) or a protected one (N8); when an entry of the engine's ids or of the protected list
    is no GUID. "" otherwise (empty: no card of the control plane there an exercise, the card says why).
    The variable named, never the value."""
    for name in (*STRATUS_IDS, PROTECTED_SUBS):
        if ids(env.get(name) or "")[1]:
            return (f"{name} is no list of ids (GUIDs): the watch would mark no operation of the Stratus engine "
                    "an exercise. Its value is not printed (docs/operations.md, “Le moteur Stratus et son "
                    "abonnement dédié (WSUB1)”).")
    sub = (env.get(STRATUS_SUB) or "").strip()
    if not sub:
        return ""
    if not _GUID.fullmatch(sub):
        return (f"{STRATUS_SUB} is no subscription id (a GUID): the watch would mark no operation of the "
                "Stratus engine an exercise. Its value is not printed (docs/operations.md, “Le moteur Stratus "
                "et son abonnement dédié (WSUB1)”).")
    forbidden = ids(env.get(PROTECTED_SUBS) or "")[0] | {(env.get("AZURE_SUBSCRIPTION_ID") or "").strip().lower()}
    if sub.lower() in forbidden:
        return (f"{STRATUS_SUB} is AZURE_SUBSCRIPTION_ID or one of {PROTECTED_SUBS}: never a dedicated "
                "subscription, the watch would refuse it (N8). Set the dedicated subscription's id (docs/"
                "operations.md, “Le moteur Stratus et son abonnement dédié (WSUB1)”).")
    return ""


def never_target_read(env: dict) -> dict:
    """The list's variables as the watch receives them (model_value: a pair of quotes removed, a
    comment alone empty) — `terraform output` without `-raw` gives a quoted value."""
    return {k: model_value(env.get(k, "")) for k in NEVER_TARGET}


def unquoted(value: str) -> str:
    """A value with one pair of quotes around it, unwrapped — what compose reads of `KEY="…"`;
    any other value as it is."""
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
        return value[1:-1]
    return value


def unsafe(out: dict) -> None:
    """SystemExit if a value to write holds what UNSAFE names: the variable said, never the value."""
    for k, v in out.items():
        held = sorted({what for c, what in UNSAFE.items() if c in v})
        if held:
            raise SystemExit(f"{k} holds {' and '.join(held)}: written into host.env, it would add a "
                             "variable that docker compose reads, or make compose refuse the whole file "
                             "(no service would start on Imladris). Its value is not printed — set it again, "
                             "on one line, without quotes.")


def carried_keys(environ: dict) -> set[str]:
    """The model variables host.env carries: those of the decision model's provider (its own
    key, even when a self-hosted endpoint does not require it) and of the analysis model's;
    AZURE_API_VERSION with an azure/… model only. Never another provider's key."""
    providers = {model_provider(environ.get(MODEL, "")), _analysis_provider(environ)} - {""}
    keys = {k for p in providers for k in PROVIDER_ENV[p]}
    if "azure" in providers:
        keys.add("AZURE_API_VERSION")
    return keys


def host_env(environ: dict) -> dict:
    missing = [k for k in REQUIRED if not environ.get(k)]
    provider, lacking = model_missing(environ)
    if missing or lacking:
        said = missing + ([f"{', '.join(lacking)} (the model's provider, {provider}, {MODEL})"]
                          if lacking else [])
        raise SystemExit(f"missing in the environment (load .envrc): {'; '.join(said)}")
    carried = carried_keys(environ)
    out = {k: unquoted(environ[k]) for k in COPIED if environ.get(k) and (k not in MODEL_KEYS or k in carried)}
    out["GLORFINDEL_READ_ONLY"] = "1"
    # A powered-off VM stays on the map a week (default 8 h): gondolin, off between
    # exercises, kept vanishing from the observed fleet.
    out.setdefault("GLORFINDEL_DISCOVERY_RETENTION_H", environ.get("GLORFINDEL_DISCOVERY_RETENTION_H") or "168")
    unsafe(out)                         # NT1 review: no line nor quote injected into host.env
    out[TOKEN] = secrets.token_urlsafe(24)
    return out


def read_env(path: Path) -> dict:
    """KEY=value lines of a host.env, as docker compose reads them (`docker compose config`,
    measured 27/10): the last line of a key wins; comment lines and blank lines are skipped;
    the value is trimmed, then a « # … » after a blank is a comment — but `KEY=   # note`
    gives « # note », not an empty value. The Makefile and status.sh read the console's token
    the same way."""
    out = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip() and not line.lstrip().startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            out[key.strip()] = env_value(value)
    return out


def env_value(value: str) -> str:
    """read_env's reading of a value: trimmed, then a « # … » after a blank cut, a tab too (compose keeps
    the rest after a tab: a limit, said in docs/design/file-actions-signee.md §12)."""
    return re.sub(r"\s+#.*$", "", value.strip()).strip()


def model_value(value: str) -> str:
    """A model's variable of a host.env read by read_env, as the watch receives it: a pair of
    quotes around it removed, as compose removes them (`KEY=""` is empty); a value that is only
    a comment (`KEY=   # note`, which compose keeps as « # note ») is no key nor model: empty.
    The console's token keeps read_env's reading — the Makefile and status.sh share it."""
    v = value.strip()
    if len(v) >= 2 and v[0] == v[-1] and v[0] in "\"'":
        v = v[1:-1].strip()
    return "" if v.startswith("#") else v


def compose_value(value: str) -> str:
    """IR1ci: a value of a host.env read by read_env, as Compose gives it to the container — one pair of quotes
    removed, and nothing else: `KEY=" 1 "` is « 1 » with its blanks, which is not « 1 » (model_value would strip
    them). A value that is only a comment (`KEY=   # note`) stays what Compose keeps, « # note »."""
    quoted = len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'"
    return value[1:-1] if quoted else value


def token_name(env: dict) -> str:
    """The variable that carries the console's token: TOKEN when it is not empty, else
    LEGACY_TOKEN when it is not, else "". Not empty, not merely present: compose passes both,
    empty when unset."""
    for name in (TOKEN, LEGACY_TOKEN):
        if env.get(name, ""):
            return name
    return ""


def _quoted(path: Path):
    """(variable, value) of each line of a host.env whose value starts with a quote, trimmed — read
    on the raw line, before read_env cuts a « # » inside quotes."""
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip() and not line.lstrip().startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            v = value.strip()
            if v[:1] in ("\"", "'"):
                yield key.strip(), v


def unclosed(path: Path) -> list[str]:
    """The variables whose value opens a quote it never closes on its line: docker compose refuses
    the whole file (« unterminated quoted value », measured)."""
    return [k for k, v in _quoted(path) if v.find(v[0], 1) == -1]


def escaped(path: Path) -> list[str]:
    """The variables with a backslash inside a quoted value: compose reads `\\"` as an escaped
    quote — `"abc\\"` never closes, it takes the next line into the value or refuses the file
    (second review, measured); `'a\\'` the same."""
    return [k for k, v in _quoted(path) if "\\" in v]


def check(dst: str) -> int:
    if names := unclosed(Path(dst)):
        raise SystemExit(f"{dst}: {', '.join(names)} opens a quote it never closes — docker compose "
                         "would refuse the whole file, and no service would start on Imladris. Close it, or "
                         "write the value without quotes.")
    if names := escaped(Path(dst)):
        raise SystemExit(f"{dst}: {', '.join(names)} holds a backslash inside quotes — docker compose "
                         "reads it as an escape: the value may take the next line, or the whole file be "
                         "refused. Write the value without quotes nor backslash.")
    env = read_env(Path(dst))
    name = token_name(env)
    if name and env[name].startswith("#"):
        # `KEY=   # note`: compose takes « # note » as the value (measured, 27/10).
        raise SystemExit(f"{dst}: {name} holds a comment, which docker compose would take as the "
                         "token — write the value alone on its line.")
    if not name:
        raise SystemExit(f"{dst}: no console token ({TOKEN}, or its former name {LEGACY_TOKEN}) — "
                         f"pushed, the console on the VM would run without one. Set {TOKEN} "
                         "(python -c 'import secrets; print(secrets.token_urlsafe(24))').")
    # OL1: the key the model's provider reads — pushed without it, the watch could not decide.
    provider, lacking = model_missing({k: model_value(env.get(k, "")) for k in (MODEL, BASE_URL, *MODEL_KEYS)})
    if lacking:
        raise SystemExit(f"{dst}: {', '.join(lacking)} empty — the model's provider, {provider} "
                         f"({MODEL}), needs it: pushed, the watch could not decide.")
    # FS1c: the queue's flag and its keys together, as compose hands them over (FSD1: `KEY=" 0 "` is on, refused;
    # only « 0 » exact turns it off). FSD1, XR: the three read as the CD's preflight reads them, one reading
    # (``dotenv_value``): each on its raw line, cut at « \n » alone; a tab before « # » kept in the value; a
    # character neither printable ASCII nor a tab (U+202F, U+3000, \x1f…) leaving it as it is — never « 0 ».
    from eregion_core.action_queue import dotenv_value
    queue = {k: dotenv_value(Path(dst), k) for k in (QUEUE_FLAG, QUEUE_KEYS, "DISCORD_BOT_TOKEN")}
    lacking = queue_problems(queue)
    if lacking:
        raise SystemExit(f"{dst}: the signed action queue would refuse every gesture — " + "; ".join(lacking)
                         + f". The gesture: {QUEUE_GESTURE}.")
    # CFG5: the configuration's flag and the file's mounts together, as compose mounts them.
    lacking = config_queue_problems({k: model_value(env.get(k, "")) for k in (CONFIG_FLAG, *CONFIG_MOUNTS)}
                                    | {QUEUE_FLAG: queue[QUEUE_FLAG]})
    if lacking:
        raise SystemExit(f"{dst}: the configuration's queue would not hold — " + "; ".join(lacking)
                         + " (docs/operations.md, CFG5).")
    # IR1ci: identity's switch and its variables, as identity receives them.
    lacking = identity_problems({k: compose_value(env.get(k, ""))
                                 for k in (IDENTITY_FLAG, *IDENTITY_IDS, IDENTITY_GROUP, READER, OPERATOR_KEY,
                                           REAL_SUBSCRIPTION)})
    if lacking:
        raise SystemExit(f"{dst}: the identity executor would not read its environment — " + "; ".join(lacking)
                         + " (docs/operations.md, “L'exécuteur d'identité sur Imladris”).")
    # IR1ce: identity's public key, under which its receipts are read (the watch, the console) — refused, or said.
    receipts = {k: compose_value(env.get(k, "")) for k in (IDENTITY_FLAG, RECEIPTS_KEY)}
    if lacking := receipts_key_problems(receipts):
        raise SystemExit(f"{dst}: {RECEIPTS_SAID}" + "; ".join(lacking)
                         + " (docs/operations.md, “L'exécuteur d'identité sur Imladris”).")
    if unread := receipts_key_warning(receipts):                       # IR1ce: said, never refused
        print(f"{dst}: {unread}", file=sys.stderr)
    # TOT1b: the restore's flag, in a form compose and deploy.sh read alike — refused otherwise; a CR ends no line.
    if lacking := restore_flag_problems(Path(dst).read_bytes().decode("utf-8")):
        raise SystemExit(f"{dst}: " + "; ".join(lacking)
                         + " (docs/operations.md, “Allumer le restore depuis un bouton (TOT1)”).")
    # TOT1, AL1: the restore executor's public key, as the watch reads it — refused, or said.
    restore = {k: compose_value(env.get(k, "")) for k in (RESTORE_FLAG, RESTORE_KEY)}
    if lacking := restore_key_problems(restore):
        raise SystemExit(f"{dst}: the restore executor's receipts would be believed by no reader — "
                         + "; ".join(lacking) + " (docs/operations.md, “L'exécuteur de restore”).")
    if unread := restore_key_warning(restore):                         # said, never refused
        print(f"{dst}: {unread}", file=sys.stderr)
    # NT1: the never_target list, as the watch receives it — said, never refused.
    for warning in never_target_warnings(never_target_read(env)):
        print(f"{dst}: {warning}", file=sys.stderr)
    if problem := msi_problem(model_value(env.get(MSI_ACTOR, ""))):     # MID1: refused
        raise SystemExit(f"{dst}: {problem}")
    if problem := orodruin_problem(model_value(env.get(ORODRUIN, ""))):  # SLF2: refused
        raise SystemExit(f"{dst}: {problem}")
    if problem := injector_problem(model_value(env.get(INJECTOR, ""))):  # INJ1: refused
        raise SystemExit(f"{dst}: {problem}")
    if problem := injector_object_problem(model_value(env.get(INJECTOR_OBJECT, ""))):  # WHO2: refused
        raise SystemExit(f"{dst}: {problem}")
    if problem := stratus_problem({k: model_value(env.get(k, "")) for k in (*STRATUS, "AZURE_SUBSCRIPTION_ID")}):
        raise SystemExit(f"{dst}: {problem}")                           # WSUB1: refused
    if canary := canary_warning(model_value(env.get(CANARY, ""))):      # CAN2: said, never refused
        print(f"{dst}: {canary}", file=sys.stderr)
    if name == LEGACY_TOKEN:
        print(f"{dst}: console token under its former name, {LEGACY_TOKEN} — valid, nothing to rename")
    else:
        print(f"{dst}: console token under {TOKEN} (a reference before UI-1, v0.3.0 or earlier, "
              f"reads only {LEGACY_TOKEN}: its War Room would start without a token)")
    return 0


def main(dst: str) -> int:
    path = Path(dst)
    if path.exists():
        raise SystemExit(f"{dst} exists — nothing written. Removed, every line written by hand would be lost "
                         "with it (the console's token, the queue's keys, identity's lines): to add Orodruin's "
                         "identity, make imladris-env-injector; to draw a new console token, "
                         "make imladris-console-rotate")
    env = host_env(dict(os.environ))
    if problem := msi_problem(env.get(MSI_ACTOR, "")):                  # MID1: refused, nothing written
        raise SystemExit(problem)
    if problem := orodruin_problem(env.get(ORODRUIN, "")):              # SLF2: refused, nothing written
        raise SystemExit(problem)
    if problem := injector_problem(env.get(INJECTOR, "")):              # INJ1: refused, nothing written
        raise SystemExit(problem)
    if problem := injector_object_problem(env.get(INJECTOR_OBJECT, "")):  # WHO2: refused, nothing written
        raise SystemExit(problem)
    if problem := stratus_problem(env):                                 # WSUB1: refused, nothing written
        raise SystemExit(problem)
    if env.get("DISCORD_BOT_TOKEN") and not (env.get("DISCORD_ALLOWED_USERS") or env.get("DISCORD_ALLOWED_ROLES")):
        print("⚠ DISCORD_ALLOWED_USERS / DISCORD_ALLOWED_ROLES are empty: the bot rejects all button clicks (fail closed). Add your Discord ID to host.env.", file=sys.stderr)
    if warning := analysis_warning(env):
        print(warning, file=sys.stderr)
    if os.environ.get(QUEUE_FLAG, "") not in ("", QUEUE_OFF) or os.environ.get(QUEUE_KEYS):
        print(f"ℹ {QUEUE_FLAG} / {QUEUE_KEYS} from your environment are omitted from host.env: they belong to the workstation. Imladris uses its own keys — {QUEUE_GESTURE}.", file=sys.stderr)
    # FSD1: a first Imladris has no key of its console yet — drawn once its services run (make imladris-queue-keys).
    # Its host.env starts with the queue off, said — no gesture from the console nor the bot (FS1e), the watch's
    # CLI alone; the queue, the default, once the keys are pinned.
    env[QUEUE_FLAG] = QUEUE_OFF
    for warning in never_target_warnings(never_target_read(env)):
        print(warning, file=sys.stderr)
    if warning := canary_warning(env.get(CANARY, "")):
        print(warning, file=sys.stderr)
    path.touch(mode=0o600)
    path.write_text("".join(f"{k}={v}\n" for k, v in env.items()), encoding="utf-8")
    print(f"{dst}: " + ", ".join(env))
    print(f"ℹ {QUEUE_FLAG}={QUEUE_OFF} written: a first Imladris has no queue key yet — no gesture from the console "
          f"nor the bot until then, the watch's CLI alone. make imladris-push, then {FIRST_QUEUE_GESTURE}.")
    return 0


def _key_of(line: str) -> str:
    """The variable a host.env line sets, as read_env reads it — "" for a comment or a blank line."""
    if not line.strip() or line.lstrip().startswith("#") or "=" not in line:
        return ""
    return line.split("=", 1)[0].strip()


ADD_TMP = ".host.env.add"   # beside host.env until renamed; it holds all of it: ignored by git (.gitignore)


def write_all(fd: int, data: bytes) -> None:
    """Every byte of `data` written to `fd`, or an OSError (ATW1, #1608): a write(2) may take fewer bytes
    than asked without an error (a disk nearly full, a quota) — the rest written after it, until the last;
    one that takes none raises (ENOSPC), so the caller removes its temporary file, never renames it. Shared
    with scripts/console_rotate.py (`write_atomic`), which reads this module already."""
    view = memoryview(data)
    while view:
        n = os.write(fd, view)
        if n <= 0:
            raise OSError(errno.ENOSPC, f"short write: {len(data) - len(view)} of {len(data)} bytes written")
        view = view[n:]


def _write_beside(path: Path, text: str) -> None:
    """`text` written beside `path` (ADD_TMP), then renamed over it — the sequence of console_rotate.write_atomic:
    a file left by an interrupted run removed first (ours, never used), created 0600 exclusively and never through
    a link, given `path`'s mode, written whole (`write_all`), synced; on any error or a Ctrl-C, removed — it
    holds every secret of host.env."""
    tmp = path.with_name(ADD_TMP)
    tmp.unlink(missing_ok=True)
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0), 0o600)
    try:
        try:
            os.fchmod(fd, path.stat().st_mode & 0o777)
            write_all(fd, text.encode("utf-8"))
            os.fsync(fd)
        finally:
            os.close(fd)
        os.replace(tmp, path)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise


def add(name: str, dst: str, environ=None) -> int:
    """INJ1: the one line of `name` (ADDABLE) written into an existing host.env from the operator's environment
    — its first line replaced in place, its later ones dropped (compose reads the last), or appended when it
    has none; every other line kept to the byte, its `\r` included (a CRLF file read as bytes). The value held
    as the writing holds it (unquoted, `unsafe`, `injector_problem`): refused, nothing written. Written beside
    it, then renamed (`_write_beside`), the file's mode kept. Prints the key, never the value.
    A line `export GLORFINDEL_INJECTOR_PRINCIPALS=…` is neither seen nor replaced (as `read_env` and `--check`
    do not see it): it stays where it stands — make imladris-env never writes one; remove it by hand first."""
    environ = os.environ if environ is None else environ
    if name not in ADDABLE:
        raise SystemExit(f"{name}: --add writes {', '.join(ADDABLE)} only — nothing written")
    path = Path(dst)
    if not path.exists():
        raise SystemExit(f"{dst} missing — make imladris-env writes it whole, {name} with it")
    value = unquoted(environ.get(name, "").strip())
    if not value:
        raise SystemExit(f"{name} is empty in your environment (load .envrc; " + (
            "docs/operations.md, WSUB1, says how to read it" if name in STRATUS
            else "docs/glorfindel.md, REC1, says which object ids" if name == RESTORE
            else "make orodruin-principal prints its line") + ") — nothing written")
    unsafe({name: value})
    if name in STRATUS:                                                 # WSUB1: read with the file's others
        problem = stratus_problem({k: model_value(v) for k, v in read_env(path).items()} | {name: value})
    elif name == RESTORE:                                               # SUI5: as make imladris-env writes it
        problem = ""
    else:
        problem = (injector_problem if name == INJECTOR else injector_object_problem)(value)
    if problem:
        raise SystemExit(problem)
    lines = path.read_bytes().decode("utf-8").splitlines(keepends=True)   # CRLF kept: no newline translation
    new = f"{name}={value}\n"
    out, done = [], False
    for line in lines:
        if _key_of(line) != name:
            out.append(line)
        elif not done:
            out.append(new)
            done = True
    if not done:
        if out and not out[-1].endswith(("\n", "\r")):
            out[-1] += "\n"
        out.append(new)
    _write_beside(path, "".join(out))
    print(f"{dst}: {name} " + ("replaced" if done else "added") + " — every other line kept")
    return 0


if __name__ == "__main__":
    if sys.argv[1] == "--check":
        sys.exit(check(sys.argv[2]))
    if sys.argv[1] == "--add":
        sys.exit(add(sys.argv[2], sys.argv[3]))
    sys.exit(main(sys.argv[1]))
