"""Guards for the page-load performance contracts.

Fails if the pooled PocketBase client stops isolating auth (a security
property, not just a speed one) or if pmap stops preserving order.

Run: pytest -q
"""

import datetime

from app.pb import _fast_camel_to_snake, _fast_to_datetime, get_pb
from app.utils import pmap


def test_get_pb_isolates_auth_but_shares_connection_pool():
    a, b = get_pb(), get_pb()
    assert a is not b
    assert a.auth_store is not b.auth_store
    assert a.http_client is b.http_client
    assert a.collection("users").client is a
    a.auth_store.save("token-a", None)
    assert b.auth_store.token == ""
    assert a.auth_store.token == "token-a"


def test_pmap_preserves_order():
    assert pmap(lambda x: x * 2, [3, 1, 2]) == [6, 2, 4]
    assert pmap(lambda x: x, []) == []
    assert pmap(lambda x: x + 1, [1]) == [2]


def test_fast_pb_record_decoders_preserve_sdk_values():
    # PB timestamps (with fraction/Z) become naive datetimes; empty and
    # non-datetime strings stay untouched exactly like the SDK helpers.
    assert _fast_to_datetime("2026-12-20 01:02:03.000Z") == datetime.datetime(2026, 12, 20, 1, 2, 3)
    assert _fast_to_datetime("") == ""
    assert _fast_to_datetime("2026-12-01") == "2026-12-01"
    assert _fast_camel_to_snake("collectionId") == "collection_id"
    assert _fast_camel_to_snake("start_date") == "start_date"
    assert _fast_camel_to_snake("collectionId", enabled=False) == "collectionId"
