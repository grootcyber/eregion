"""SEC-A3f (#1405, Partie de #632): the blobs of the VNet flow logs, read from the declared account only — in REST,
by the watch's identity (`Storage Blob Data Reader` on that account alone), never a key (docs/design/corroboration.md,
§3.10, §5.4).

The bounds of the exercise channel's reader hold here (`eregion_core/exercise_channel.py`, whose primitives it
takes — SEC5, V-21, SEC14):

- **the declared account only** (SEC5, SEC17): its URL made from the account's **resource id** (never its name
  alone, §5.4), an Azure Storage blob endpoint (`url_refusal`) — a token is never asked for another; the
  exercise channel's own declaration (`declared_refusal`) does not apply: it names the channel's account;
- **a read is bounded** (V-21, SEC14): a listing page at most `exercise_channel.MAX_LISTING_BYTES`, a blob read
  whole at most `BLOB_MAX`, one read of a VM at most `READ_MAX` in all (`Budget`), its listings `LISTINGS_MAX`, its
  blobs `GETS_MAX` — read as a stream cut past the bound, never read whole then checked;
- **only the new blocks** (`flow_records.Blob.more`): a blob already read is asked from the end of its last record
  (`Range`), unchanged — `If-None-Match`, 304 — not at all. `CACHED_MAX` blobs remembered, the oldest forgotten.

Where the blobs are (Microsoft Learn, CR14): `insights-logs-flowlogflowevent/flowLogResourceID=/<the flow log's id,
upper case>/y=<YYYY>/m=<MM>/d=<DD>/h=<HH>/m=00/macAddress=<MAC>/PT1H.json`. The flow logs' roots (the part before
`y=`) are found by listing, level by level (`roots`), and kept `ROOTS_TTL_S`.

A read refused (403), a blob too big or of a shape the reader does not know: `StoreError`, `unknown`. A blob absent
(404): none written for that card and that hour.
"""
from __future__ import annotations

import re
import threading
import time
import xml.etree.ElementTree as ET
from collections import OrderedDict
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from urllib.parse import quote

from eregion_core import exercise_channel as channel
from glorfindel.providers.azure.flow_records import CONTAINER, Blob, Unreadable

ROOT_PREFIX = "flowLogResourceID=/"
BLOB_MAX = 16 * 1024 * 1024            # one blob read whole
READ_MAX = 64 * 1024 * 1024            # one read of a VM, its listings and its blobs together
LISTINGS_MAX = 64                      # listing pages to find the roots
DEPTH_MAX = 14                         # levels under flowLogResourceID=/ before y=
ROOTS_MAX = 8
GETS_MAX = 48                          # blobs asked per read (cards × hours × roots)
CACHED_MAX = 96
ROOTS_TTL_S = 3600.0
_ACCOUNT = re.compile(r"/providers/Microsoft\.Storage/storageAccounts/([a-z0-9]{3,24})$", re.I)
_SEGMENT = re.compile(r"^[A-Za-z0-9_.()=-]{1,128}$")


class StoreError(RuntimeError):
    """The blobs not read (refused, too big, unreadable): `unknown`, a card."""


def account_url(storage_id: str) -> str:
    """The container's URL on the declared account — refused (never a token) when it is not an Azure Storage blob
    endpoint (SEC5, N-15)."""
    m = _ACCOUNT.search(storage_id or "")
    if not m:
        raise StoreError("the account of the flows is not a storage account's resource id")
    url = f"https://{m.group(1).lower()}.blob.core.windows.net"
    why = channel.url_refusal(url)
    if why:
        raise StoreError(f"the account of the flows refused, no token sent: {why}")
    return f"{url}/{CONTAINER}"


def hours(start: datetime, end: datetime) -> list[datetime]:
    """Each UTC hour that [start, end] touches."""
    h = start.astimezone(timezone.utc).replace(minute=0, second=0, microsecond=0)
    out = []
    while h <= end:
        out.append(h)
        h += timedelta(hours=1)
    return out


def blob_name(root: str, hour: datetime, card: str) -> str:
    return f"{root}y={hour:%Y}/m={hour:%m}/d={hour:%d}/h={hour:%H}/m=00/macAddress={card}/PT1H.json"


class Store:
    """The blobs of one account, what was read of them remembered across passes (one per account, `store`)."""

    def __init__(self, storage_id: str, credential=None, get=None) -> None:
        self.url = account_url(storage_id)
        self._credential, self._get = credential, get
        self._lock = threading.Lock()
        self._reading = threading.Lock()
        self._blobs: OrderedDict[str, Blob] = OrderedDict()
        self._roots: tuple[float, list[str]] = (0.0, [])

    # ── reads ──

    def _headers(self, extra: dict | None = None) -> dict:
        if self._credential is None:
            from azure.identity import DefaultAzureCredential
            self._credential = DefaultAzureCredential()
        return {"Authorization": f"Bearer {self._credential.get_token(channel.STORAGE).token}",
                "x-ms-version": channel.API_VERSION, **(extra or {})}

    def _fetch(self, url: str, budget, *, limit: int, params=None, headers=None, what: str):
        try:
            return channel.fetch(self._get, url, self._headers(headers), limit=limit, params=params, what=what,
                                 budget=budget)
        except channel.TooLarge as exc:
            raise StoreError(f"{what}: past its bound ({exc})") from None

    def _list(self, prefix: str, budget) -> list[str]:
        """The prefixes under `prefix`, one level (delimiter /), every page."""
        out, marker = [], ""
        while True:
            params = {"restype": "container", "comp": "list", "prefix": prefix, "delimiter": "/"}
            if marker:
                params["marker"] = marker
            r, body = self._fetch(self.url, budget, limit=channel.MAX_LISTING_BYTES, params=params,
                                  what="a listing page of the flows")
            budget.listings += 1
            if r.status_code == 404:
                return []                       # no container: no flow written (the source is silent)
            if not r.ok:
                raise StoreError(f"HTTP {r.status_code} listing the flows' blobs" +
                                 (": the read refused" if r.status_code == 403 else ""))
            try:
                root = ET.fromstring(body)
            except ET.ParseError:
                raise StoreError("a listing of the flows that is not XML") from None
            out += [str(p.findtext("Name") or "") for p in root.iter("BlobPrefix")]
            marker = (root.findtext("NextMarker") or "").strip()
            if not marker:
                return out
            if budget.listings >= LISTINGS_MAX:
                raise StoreError(f"more than {LISTINGS_MAX} listing pages to find the flow logs")

    def roots(self, budget) -> list[str]:
        """The flow logs' roots (each `flowLogResourceID=/…/` that holds `y=`), found level by level, kept an hour."""
        at, kept = self._roots
        if kept and time.monotonic() - at < ROOTS_TTL_S:
            return kept
        found, level = [], [ROOT_PREFIX]
        for _depth in range(DEPTH_MAX):
            nxt = []
            for prefix in level:
                for child in self._list(prefix, budget):
                    part = child[len(prefix):].rstrip("/")
                    if not child.startswith(prefix) or not _SEGMENT.match(part):
                        raise StoreError("a name in the flows' container that does not read")
                    if part.startswith("y="):
                        if prefix not in found:
                            found.append(prefix)
                    else:
                        nxt.append(child)
                if budget.listings >= LISTINGS_MAX:
                    raise StoreError(f"more than {LISTINGS_MAX} listing pages to find the flow logs")
            if len(found) > ROOTS_MAX:
                raise StoreError(f"more than {ROOTS_MAX} flow logs write in this account")
            level = nxt
            if not level:
                break
        self._roots = (time.monotonic(), found)
        return found

    def blob(self, name: str, card: str, budget) -> Blob | None:
        """What one blob holds — its new blocks only when it was read before; None when it is absent (404)."""
        budget.gets += 1
        if budget.gets > GETS_MAX:
            raise StoreError(f"more than {GETS_MAX} blobs for one read")
        url = f"{self.url}/{quote(name, safe='/=')}"
        with self._lock:
            known = self._blobs.get(url)
        if known is not None and known.etag and known.off >= len(known.tail):
            r, body = self._fetch(url, budget, limit=BLOB_MAX, what="the new blocks of a flows' blob",
                                  headers={"Range": f"bytes={known.off - len(known.tail)}-",
                                           "If-None-Match": known.etag})
            if r.status_code == 304:
                return self._keep(url, known)
            if r.status_code == 206:
                try:
                    return self._keep(url, known.more(body, str(r.headers.get("ETag") or "")))
                except Unreadable:
                    pass                          # changed before its last record: read it whole again
            elif r.status_code not in (200, 416, 412):
                self._refused(r)
            if r.status_code == 200:
                return self._whole(url, card, r, body)
        r, body = self._fetch(url, budget, limit=BLOB_MAX, what="a flows' blob")
        if r.status_code == 404:
            with self._lock:
                self._blobs.pop(url, None)
            return None
        if r.status_code != 200:
            self._refused(r)
        return self._whole(url, card, r, body)

    def _whole(self, url: str, card: str, r, body: bytes) -> Blob:
        try:
            got = Blob(card).whole(body, str(r.headers.get("ETag") or ""))
        except Unreadable as exc:
            raise StoreError(f"a flows' blob unreadable: {exc}") from None
        return self._keep(url, got)

    def _keep(self, url: str, got: Blob) -> Blob:
        with self._lock:
            self._blobs[url] = got
            self._blobs.move_to_end(url)
            while len(self._blobs) > CACHED_MAX:
                self._blobs.popitem(last=False)
        return got

    @staticmethod
    def _refused(r) -> None:
        if r.status_code == 404:
            return
        raise StoreError(f"HTTP {r.status_code} reading a flows' blob" +
                         (": the read refused (Storage Blob Data Reader on the account?)" if r.status_code == 403
                          else ""))

    def read(self, cards: list[str], start: datetime, end: datetime) -> list[Blob]:
        """Every blob of these cards for each hour of [start, end], under every root: what was found — copies,
        one read at a time (the rules' threads share what was read of a blob)."""
        budget = _Budget()
        out = []
        with self._reading:
            for root in self.roots(budget):
                for hour in hours(start, end):
                    for card in cards:
                        got = self.blob(blob_name(root, hour, card), card, budget)
                        if got is not None:
                            out.append(replace(got, kept=list(got.kept)))
        return out


class _Budget(channel.Budget):
    """One read of a VM: its bytes (READ_MAX), its listing pages, its blobs."""

    def __init__(self) -> None:
        super().__init__(READ_MAX)
        self.listings = 0
        self.gets = 0


_STORES: dict[str, Store] = {}
_STORES_LOCK = threading.Lock()


def store(storage_id: str, credential=None, get=None) -> Store:
    """The one store of an account (what was read of its blobs, kept across passes)."""
    key = (storage_id or "").lower()
    with _STORES_LOCK:
        s = _STORES.get(key)
        if s is None or get is not None or credential is not None:
            s = _STORES[key] = Store(storage_id, credential=credential, get=get)
        return s

