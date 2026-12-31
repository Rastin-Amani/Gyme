import os
import time
import threading

from starlette.concurrency import run_in_threadpool

from app.pb import get_pb
from app.security import pb_escape, is_valid_host

# ponytail: in-process TTL cache (60s hit / 5s miss); multi-instance deploys get
# per-instance staleness only — tenant rows are near-static, acceptable.
_TENANT_TTL = 60.0
_TENANT_MISS_TTL = 5.0
_tenant_cache: dict = {}
_cache_lock = threading.Lock()
_IS_PROD = os.getenv("ENV", "dev").lower() == "production"


def _lookup_tenant(domain: str):
    pb = get_pb()
    safe_domain = pb_escape(domain)
    try:
        return pb.collection("tenants").get_first_list_item(f'domain="{safe_domain}"')
    except Exception:
        return None


async def get_tenant_by_domain(domain: str):
    # Defense: reject invalid/malicious hosts before DB query
    if not domain or not is_valid_host(domain):
        return None
    now = time.monotonic()
    with _cache_lock:
        entry = _tenant_cache.get(domain)
        if entry and entry[0] > now:
            return entry[1]
    tenant = await run_in_threadpool(_lookup_tenant, domain)
    # Dev convenience: OpenChamber preview proxies the app as *.localhost, so
    # resolve loopback aliases to the canonical local tenant (never in prod).
    if tenant is None and not _IS_PROD and (domain == "localhost" or domain.endswith(".localhost")):
        for alias in ("127.0.0.1", "localhost"):
            if alias == domain:
                continue
            tenant = await run_in_threadpool(_lookup_tenant, alias)
            if tenant is not None:
                break
    with _cache_lock:
        _tenant_cache[domain] = (
            now + (_TENANT_TTL if tenant is not None else _TENANT_MISS_TTL),
            tenant,
        )
    return tenant
