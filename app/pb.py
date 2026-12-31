import copy
import datetime
import os
from pocketbase import PocketBase
import pocketbase.models.backups as _pb_backups
import pocketbase.models.base_model as _pb_base_model
import pocketbase.models.record as _pb_record
import pocketbase.services.record_service as _pb_record_service
import pocketbase.utils as _pb_utils
from pocketbase.stores.base_auth_store import BaseAuthStore


def _fast_to_datetime(value, format="%Y-%m-%d %H:%M:%S"):
    """Fast equivalent of pocketbase.utils.to_datetime.

    The SDK parses `created`/`updated` with strptime on every decoded record
    (including empty placeholders when fields are omitted). fromisoformat is
    ~40x faster for PocketBase's ISO timestamps and returns the same naive
    datetime; anything else keeps the original split/strptime/fallback path.
    """
    if not value:
        return ""
    cleaned = value.split(".", 1)[0]
    if format == "%Y-%m-%d %H:%M:%S" and len(cleaned) == 19 and cleaned[10] == " ":
        try:
            return datetime.datetime.fromisoformat(cleaned)
        except ValueError:
            pass
    try:
        return datetime.datetime.strptime(cleaned, format)
    except Exception:
        return cleaned


_orig_camel_to_snake = _pb_utils.camel_to_snake


def _fast_camel_to_snake(name, enabled=True):
    """Skip the two regex substitutions for already-lowercase field names."""
    if not enabled or name.islower():
        return name
    return _orig_camel_to_snake(name, enabled)


# Record decoding calls the module-level symbol imported into base_model, so
# patch both the utility and the already-bound references.
_pb_utils.to_datetime = _fast_to_datetime
_pb_base_model.to_datetime = _fast_to_datetime
_pb_backups.to_datetime = _fast_to_datetime
_pb_utils.camel_to_snake = _fast_camel_to_snake
_pb_record.camel_to_snake = _fast_camel_to_snake
_pb_record_service.camel_to_snake = _fast_camel_to_snake

# Fetches PB_URL from the environment, defaults to local dev instance if not set.
# In production PB_URL must be provided explicitly; we fail fast rather than
# silently pointing a production deployment at a development database.
_raw_pb_url = os.getenv("PB_URL", "").strip()
if not _raw_pb_url:
    if os.getenv("ENV", "dev").lower() == "production":
        raise RuntimeError("PB_URL must be set in production")
    _raw_pb_url = "http://127.0.0.1:8090"
# If ENV=production and URL still http, warn and prefer https
if os.getenv("ENV", "dev").lower() == "production" and _raw_pb_url.startswith("http://"):
    import logging as _log

    _log.getLogger(__name__).warning("PB_URL is http in production; force https if possible")
PB_URL = _raw_pb_url
pb = PocketBase(PB_URL)

# One keep-alive connection pool for the whole process. Building a fresh
# PocketBase() per request rebuilt the httpx client (SSL context + TCP connect)
# on every PB call: ~14 ms/call locally vs ~0.7 ms pooled. The blueprint below
# is copied per request so auth stores stay isolated.
_client = PocketBase(PB_URL)
_BLUEPRINT = _client
_SERVICES = ("backups", "collections", "files", "health", "logs", "settings", "realtime", "crons")


def get_pb():
    # Fresh instance (own auth store, own record services) sharing one pool.
    instance = copy.copy(_BLUEPRINT)
    instance.auth_store = BaseAuthStore()
    instance.record_services = {}
    for name in _SERVICES:
        getattr(instance, name).client = instance
    return instance
