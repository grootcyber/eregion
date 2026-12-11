"""V28a (#1946): the watch reads Microsoft Graph only with a token within its reads.

`graph.WatchReader`, the watch's own reader (`graph.default_reader`): its token judged before any read — the
first, and each new one —, from its claims, no call. Taken: the four reads of IR1a, with or without LOGF2's
`AuditLog.Read.All`; a read missing is said, never refused. Refused: a user's token, a right beyond those
reads, a directory role, claims of no list, a token not readable — no request leaves (the fake session holds
none), each read `Unreadable` (`right`), the rights beyond named in the watch's log and in the reason the plan,
Verify and the logs' freshness show. A new token is judged again. V28b (#1955): a token that is no compact JWT
(three segments of base64url, a header and claims that are JSON objects) is not readable, the empty one too, and
the first token is judged whatever it is. V28c (#1968): its header and claims JSON in UTF-8 (no UTF-16, UTF-32
nor byte order mark), its signature decodable to some byte (neither empty nor of a length 4n + 1). V28d (#1971):
no member's name repeated in its header or claims, at any depth (`roles` or `wids` said twice would be judged on
the last alone). No call to Azure, to Graph or to a model.
"""
from __future__ import annotations

import base64
import codecs
import importlib.util
import json
import logging
from types import SimpleNamespace

import pytest

from glorfindel.providers.azure import entra_check, entra_last, graph
from glorfindel.providers.azure.graph import Unreadable, WatchReader

READS = sorted(graph.WATCH_READS)
AUDIT = "AuditLog.Read.All"
DEFAULT_WIDS = sorted(graph.APP_DEFAULT_WIDS)
GLOBAL_READER = "f2ef992c-3afb-46b9-b7cf-a126ee74c451"     # a directory role's template id (Microsoft's)
APP = "00000000-0000-0000-0000-0000000000a1"


def _jwt(claims) -> str:
    def b64(d):
        return base64.urlsafe_b64encode(json.dumps(d).encode()).decode().rstrip("=")
    return f"{b64({'alg': 'none'})}.{b64(claims)}.sig"


def _claims(**over) -> dict:
    c = {"tid": "00000000-0000-0000-0000-0000000000f1", "appid": APP, "roles": list(READS), "wids": DEFAULT_WIDS}
    c.update(over)
    return {k: v for k, v in c.items() if v is not None}


class _Cred:
    """A fake credential: the tokens it gives, one per call (the last one kept) — a renewal is the next."""

    def __init__(self, *tokens):
        self.tokens = list(tokens)

    def get_token(self, scope):
        assert scope == graph.SCOPE
        return SimpleNamespace(token=self.tokens.pop(0) if len(self.tokens) > 1 else self.tokens[0])


class _Resp:
    status_code = 200

    def json(self):
        return {"id": APP, "accountEnabled": False}


class _Session:
    """A fake HTTP session: every request it was asked to send."""

    def __init__(self):
        self.sent = []

    def get(self, url, **kw):
        self.sent.append((url, kw["headers"]["Authorization"]))
        return _Resp()


def _reader(*tokens):
    s = _Session()
    return WatchReader(credential=_Cred(*tokens), session=s), s


def _refused(reader, session, caplog, *words):
    """The read refused before any request, `right`, each word in its reason, its log line and `refused`."""
    with caplog.at_level(logging.WARNING, logger=graph.__name__):
        with pytest.raises(Unreadable) as exc:
            reader.get(f"/applications/{APP}")
    assert session.sent == []
    assert exc.value.kind == "right"
    logged = " ".join(r.getMessage() for r in caplog.records)
    for w in words:
        assert w in str(exc.value) and w in exc.value.refused and w in logged, (w, str(exc.value), logged)
    return exc.value


# ── taken ──────────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("roles", [READS, READS + [AUDIT]], ids=["its-reads", "with-auditlog"])
def test_a_token_within_its_reads_reads_graph(roles, caplog):
    token = _jwt(_claims(roles=roles))
    reader, session = _reader(token)
    with caplog.at_level(logging.WARNING, logger=graph.__name__):
        assert reader.get(f"/applications/{APP}") == {"id": APP, "accountEnabled": False}
    assert session.sent == [(f"{graph.GRAPH}/applications/{APP}", f"Bearer {token}")]
    assert not caplog.records                       # nothing to say: every read there


def test_a_default_wid_in_capitals_is_an_applications_token_too():
    reader, session = _reader(_jwt(_claims(wids=[w.upper() for w in DEFAULT_WIDS])))
    reader.get(f"/applications/{APP}")
    assert len(session.sent) == 1


def test_no_wids_at_all_is_an_applications_token_too():
    reader, session = _reader(_jwt(_claims(wids=None)))
    reader.get(f"/applications/{APP}")
    assert len(session.sent) == 1


def test_a_read_missing_refuses_nothing_and_is_said(caplog):
    reader, session = _reader(_jwt(_claims(roles=["Application.Read.All", AUDIT])))
    with caplog.at_level(logging.WARNING, logger=graph.__name__):
        reader.get(f"/applications/{APP}")
    assert len(session.sent) == 1
    logged = " ".join(r.getMessage() for r in caplog.records)
    for lacking in ("DelegatedPermissionGrant.Read.All", "RoleManagement.Read.Directory", "User.Read.All"):
        assert lacking in logged
    assert "Application.Read.All" not in logged and "refused" not in logged     # held: not said; nothing refused


def test_no_right_at_all_refuses_nothing_either():
    """Imladris today: no role in the token — its reads fail on Graph's 403 and say « unreadable », as before."""
    reader, session = _reader(_jwt(_claims(roles=None)))
    reader.get(f"/applications/{APP}")
    assert len(session.sent) == 1


# ── refused: a right beyond its reads ──────────────────────────────────────────

@pytest.mark.parametrize("extra", ["Application.ReadWrite.All", "Directory.ReadWrite.All", "User.ReadWrite.All",
                                   "RoleManagement.ReadWrite.Directory", "AppRoleAssignment.ReadWrite.All",
                                   "Directory.Read.All", "Mail.Read", "Group.Read.All", "Policy.Read.All",
                                   "AuditLog.ReadWrite.All"])
def test_a_right_beyond_its_reads_is_refused_and_named(extra, caplog):
    reader, session = _reader(_jwt(_claims(roles=READS + [AUDIT, extra])))
    _refused(reader, session, caplog, extra)


def test_the_list_is_the_four_reads_and_auditlog_alone():
    assert graph.WATCH_READS == {"Application.Read.All", "DelegatedPermissionGrant.Read.All",
                                 "RoleManagement.Read.Directory", "User.Read.All"}
    assert graph.WATCH_ALSO == {AUDIT}


# ── refused: its form ──────────────────────────────────────────────────────────

@pytest.mark.parametrize("over, words", [
    ({"scp": "Application.Read.All"}, ("a user's token",)),
    ({"scp": ""}, ("a user's token",)),                                    # even empty
    ({"wids": DEFAULT_WIDS + [GLOBAL_READER]}, ("directory role", GLOBAL_READER)),
    ({"wids": [GLOBAL_READER.upper()]}, ("directory role", GLOBAL_READER)),
    ({"roles": "Application.Read.All"}, ("not lists",)),
    ({"wids": GLOBAL_READER}, ("not lists",)),
    ({"roles": ""}, ("not lists",)),            # iterated, these would carry nothing beyond: only the form refuses
    ({"roles": {}}, ("not lists",)),
    ({"wids": ""}, ("not lists",)),
    ({"wids": {}}, ("not lists",)),
], ids=["scp", "scp-empty", "directory-role", "directory-role-upper", "roles-not-a-list", "wids-not-a-list",
        "roles-empty-string", "roles-a-dict", "wids-empty-string", "wids-a-dict"])
def test_a_token_of_another_form_is_refused(over, words, caplog):
    reader, session = _reader(_jwt(_claims(**over)))
    _refused(reader, session, caplog, *words)


@pytest.mark.parametrize("token", ["t", "a.b.c", _jwt(["roles"]), _jwt("Application.Read.All")],
                         ids=["no-jwt", "no-json", "a-list", "a-string"])
def test_a_token_not_readable_is_refused(token, caplog):
    reader, session = _reader(token)
    _refused(reader, session, caplog, "not readable")


def _b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


_EMPTY = _b64(b"{}")                    # a segment whose claims would be {}: no role, no wids — taken, if read
_HEADER_OBJ = {"alg": "RS256", "typ": "JWT"}
_HEADER = _b64(json.dumps(_HEADER_OBJ).encode())
_READS = _b64(json.dumps(_claims()).encode())       # claims within the watch's reads, in UTF-8: taken, if read


@pytest.mark.parametrize("token", [
    "",
    f"x.{_EMPTY}",
    f"{_HEADER}.{_EMPTY}",
    f"x.{_EMPTY}.x.x.x",
    f"{_HEADER}.{_EMPTY}.sig.x.x",
    f"{_b64(b'not json')}.{_EMPTY}.sig",
    f"{_b64(b'[1]')}.{_EMPTY}.sig",
    f".{_EMPTY}.sig",
    f"{_HEADER}.{_b64(b'[]')}.sig",
    f"{_HEADER}.{_b64(b'7')}.sig",
    f"{_HEADER}.{_EMPTY}+.sig",
    f"{_HEADER}.{_EMPTY}.s/g",
    f"{_b64(json.dumps(_HEADER_OBJ).encode('utf-16'))}.{_READS}.c2ln",
    f"{_b64(json.dumps(_HEADER_OBJ).encode('utf-16-le'))}.{_READS}.c2ln",
    f"{_HEADER}.{_b64(json.dumps(_claims()).encode('utf-32'))}.c2ln",
    f"{_b64(codecs.BOM_UTF8 + json.dumps(_HEADER_OBJ).encode())}.{_READS}.c2ln",
    f"{_HEADER}.{_READS}.",
    f"{_HEADER}.{_READS}.A",
    f"{_HEADER}.{_READS}.c2lnA",
], ids=["empty", "two-segments", "two-segments-header", "five-segments", "five-segments-header",
        "header-not-json", "header-not-an-object", "header-empty", "claims-a-list", "claims-a-number",
        "claims-not-base64url", "signature-not-base64url", "header-utf-16", "header-utf-16-le-no-bom",
        "claims-utf-32", "header-utf-8-bom", "signature-empty", "signature-one-character", "signature-4n-plus-1"])
def test_a_token_of_no_compact_jwt_form_is_refused_and_said_once(token, caplog):
    """No request for a token of any other form, the first read as the next; the refusal said once (V28b, V28c)."""
    reader, session = _reader(token)
    _refused(reader, session, caplog, "not readable")
    for _ in range(2):
        with pytest.raises(Unreadable):
            reader.get(f"/applications/{APP}")
    assert session.sent == []
    assert [r.getMessage().count("not readable") for r in caplog.records] == [1]


# the form Entra issues: an RS256 header naming its key (`kid`, `x5t`: placeholders), a signature of 256 bytes
_ENTRA_HEADER = _b64(json.dumps({"typ": "JWT", "alg": "RS256", "x5t": "placeholder-x5t",
                                 "kid": "placeholder-kid"}).encode())
_RS256_SIGNATURE = _b64(bytes(i * 7 % 256 for i in range(256)))       # 342 characters, canonical


@pytest.mark.parametrize("token", [_jwt(_claims()), f"{_HEADER}.{_READS}.c2ln", f"{_HEADER}.{_READS}.AQ",
                                   f"{_ENTRA_HEADER}.{_READS}.{_RS256_SIGNATURE}"],
                         ids=["three-segments", "base64url-signature", "signature-of-one-byte", "rs256-entra-form"])
def test_a_compact_jwt_within_its_reads_is_still_read(token):
    reader, session = _reader(token)
    assert reader.get(f"/applications/{APP}") is not None
    assert session.sent == [(f"{graph.GRAPH}/applications/{APP}", f"Bearer {token}")]


# ── refused: a member's name repeated (V28d) ───────────────────────────────────

def _members(obj: dict) -> str:
    """An object's members as JSON text, without its braces."""
    return json.dumps(obj)[1:-1]


def _twice(name: str, first, then) -> str:
    """Claims within the watch's reads, `name` said twice: `first`, then `then` (`json.loads` keeps the last)."""
    said = f"{json.dumps(name)}: {json.dumps(first)}, {json.dumps(name)}: {json.dumps(then)}"
    return "{" + f"{_members(_claims(**{name: None}))}, {said}" + "}"


def _token_of(header: str, claims: str) -> str:
    return f"{_b64(header.encode())}.{_b64(claims.encode())}.c2ln"


_HEADER_TEXT = json.dumps(_HEADER_OBJ)
_CLAIMS_TEXT = json.dumps(_claims())
_WRITE = READS + ["Application.ReadWrite.All"]
_REPEATED = {
    "roles-a-write-then-none": _token_of(_HEADER_TEXT, _twice("roles", _WRITE, [])),
    "roles-none-then-a-write": _token_of(_HEADER_TEXT, _twice("roles", [], _WRITE)),
    "roles-its-reads-twice": _token_of(_HEADER_TEXT, _twice("roles", READS, READS)),
    "wids-a-directory-role-then-none": _token_of(_HEADER_TEXT, _twice("wids", DEFAULT_WIDS + [GLOBAL_READER], [])),
    "wids-none-then-a-directory-role": _token_of(_HEADER_TEXT, _twice("wids", [], [GLOBAL_READER])),
    "scp-then-null": _token_of(_HEADER_TEXT, "{" + f'"scp": "User.Read", {_members(_claims())}, "scp": null' + "}"),
    "header-alg-twice": _token_of('{"alg": "RS256", "alg": "none", "typ": "JWT"}', _CLAIMS_TEXT),
    "header-typ-twice": _token_of('{"typ": "JWT", "alg": "RS256", "typ": "JWT"}', _CLAIMS_TEXT),
    "claims-nested-twice": _token_of(
        _HEADER_TEXT, "{" + f'{_members(_claims())}, "xms_x": {{"a": 1, "b": {{"c": 1, "c": 2}}}}' + "}"),
}


@pytest.mark.parametrize("token", list(_REPEATED.values()), ids=list(_REPEATED))
def test_a_members_name_repeated_is_refused_before_any_request(token, caplog):
    """A name said twice, in the claims or the header, at any depth: not readable, no request, said once — never
    judged on the last value alone (`json.loads`), which would hide a right said first (V28d)."""
    reader, session = _reader(token)
    _refused(reader, session, caplog, "not readable")
    with pytest.raises(Unreadable):
        reader.get(f"/applications/{APP}")
    assert session.sent == []
    assert [r.getMessage().count("not readable") for r in caplog.records] == [1]


@pytest.mark.parametrize("name", ["roles-a-write-then-none", "wids-a-directory-role-then-none",
                                  "header-alg-twice", "claims-nested-twice"])
def test_a_members_name_repeated_at_the_renewal_sends_no_request_more(name, caplog):
    """A first token taken, then the renewed one repeats a name: the request already sent, none more (V28d)."""
    reader, session = _reader(_jwt(_claims()), _REPEATED[name])
    reader.get(f"/applications/{APP}")
    assert len(session.sent) == 1
    session.sent.clear()
    _refused(reader, session, caplog, "not readable")


def test_one_name_in_two_objects_is_no_repetition():
    """A name said once in each of several objects: read (V28d, no false refusal)."""
    nested = '"xms_a": {"c": 1}, "xms_b": {"c": 1, "d": [{"c": 2}, {"c": 3}]}'
    token = _token_of(_HEADER_TEXT, "{" + f"{_members(_claims())}, {nested}" + "}")
    reader, session = _reader(token)
    assert reader.get(f"/applications/{APP}") is not None
    assert session.sent == [(f"{graph.GRAPH}/applications/{APP}", f"Bearer {token}")]


def test_the_empty_token_is_judged_at_the_first_read_and_again_after_another():
    """The first token is judged whatever it is: none judged yet is no token's value (V28b)."""
    reader, session = _reader("", _jwt(_claims()), "")
    with pytest.raises(Unreadable, match="not readable"):
        reader.get(f"/applications/{APP}")
    reader.get(f"/applications/{APP}")
    with pytest.raises(Unreadable, match="not readable"):
        reader.get(f"/applications/{APP}")
    assert len(session.sent) == 1


def test_a_token_refused_again_after_another_is_said_again(caplog):
    """Said once at each change of token, by reader: back to a token already refused, it is said again."""
    bad, good = _jwt(_claims(roles=READS + ["Mail.Read"])), _jwt(_claims())
    reader, session = _reader(bad, good, bad)
    with caplog.at_level(logging.WARNING, logger=graph.__name__):
        for _ in range(3):
            try:
                reader.get(f"/applications/{APP}")
            except Unreadable:
                pass
    assert [r.getMessage().count("Mail.Read") for r in caplog.records] == [1, 1]
    assert len(session.sent) == 1


def test_a_refused_token_reads_no_page_of_a_list(caplog):
    reader, session = _reader(_jwt(_claims(roles=READS + ["Directory.Read.All"])))
    with pytest.raises(Unreadable):
        reader.list(f"/applications/{APP}/owners")
    assert session.sent == []


# ── each new token judged again ────────────────────────────────────────────────

def test_a_new_token_within_its_reads_gives_the_reads_back(caplog):
    reader, session = _reader(_jwt(_claims(roles=READS + ["Application.ReadWrite.All"])), _jwt(_claims()))
    _refused(reader, session, caplog, "Application.ReadWrite.All")
    assert reader.get(f"/applications/{APP}") is not None
    assert len(session.sent) == 1


def test_a_right_added_at_the_renewal_is_seen(caplog):
    reader, session = _reader(_jwt(_claims()), _jwt(_claims(roles=READS + ["Directory.ReadWrite.All"])))
    reader.get(f"/applications/{APP}")
    assert len(session.sent) == 1
    session.sent.clear()
    _refused(reader, session, caplog, "Directory.ReadWrite.All")   # the renewed token: no request


def test_one_token_is_said_once_however_many_reads(caplog):
    reader, session = _reader(_jwt(_claims(roles=READS + ["Mail.Read"])))
    with caplog.at_level(logging.WARNING, logger=graph.__name__):
        for _ in range(3):
            with pytest.raises(Unreadable):
                reader.get(f"/applications/{APP}")
    assert [r.getMessage().count("Mail.Read") for r in caplog.records] == [1]
    assert session.sent == []


# ── where the refusal is said: the plan's and Verify's reason, the logs' freshness ────────────────

def test_verify_says_unreadable_with_the_right_never_held():
    reader, session = _reader(_jwt(_claims(roles=READS + ["Application.ReadWrite.All"])))
    out = entra_check.check_item({"kind": "disabled", "collection": "servicePrincipals", "id": APP}, reader)
    assert out["state"] == entra_check.UNREADABLE and "Application.ReadWrite.All" in out["why"]
    assert session.sent == []


def test_the_logs_freshness_says_the_refusal_not_no_token():
    reader, session = _reader(_jwt(_claims(scp="User.Read")))
    out = entra_last.last_event(reader, "AuditLogs", 1_764_000_000)
    assert out["last"] is None and out["error"].startswith("the watch's Graph token refused (a user's token")
    assert session.sent == []


# ── the watch's reader is this one; the others judge their own ─────────────────

def _fresh_graph():
    """graph.py loaded anew: its `default_reader` as written (conftest replaces the module's own in every test)."""
    spec = importlib.util.spec_from_file_location("_graph_v28a", graph.__file__)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_the_watchs_reader_of_its_own_tenant_judges_its_token():
    """What it does first — a token refused reads nothing, by `default_reader()` as by `reader_for("")` —, its
    type second."""
    g = _fresh_graph()
    for make in (g.default_reader, lambda: g.reader_for("")):
        r, s = make(), _Session()
        r._credential, r._session = _Cred(_jwt(_claims(roles=READS + ["Directory.ReadWrite.All"]))), s
        with pytest.raises(g.Unreadable, match="Directory.ReadWrite.All"):
            r.get(f"/applications/{APP}")
        assert s.sent == []
    for r in (g.default_reader(), g.reader_for("")):
        assert type(r) is g.WatchReader


def test_graphreader_itself_judges_no_token():
    """The identity executor's reads and the test tenant's reader go through GraphReader with their own tokens,
    judged by their own contracts (identity_contract.py, dir_reader.py): never by the watch's list."""
    s = _Session()
    r = graph.GraphReader(credential=_Cred(_jwt(_claims(roles=["Application.ReadWrite.OwnedBy"]))), session=s)
    r.get(f"/applications/{APP}")
    assert len(s.sent) == 1
