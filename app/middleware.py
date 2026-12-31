import time
import uuid
import os
import threading
from urllib.parse import urlparse

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.concurrency import run_in_threadpool
from fastapi import Request
from fastapi.responses import RedirectResponse, JSONResponse
from structlog import get_logger

from app.services.tenants import get_tenant_by_domain
from app.services import cloud
from app.pb import get_pb, PB_URL
from app.logging_config import bind_request_context, clear_request_context
from app.security import is_valid_host
from app.i18n import LOCALE_COOKIE, set_request_locale
from app.utils import FLASH_COOKIE, read_flash_cookie

# Progress photos, tenant logos and favicons are <img> elements served by
# PocketBase; CSP must allow that origin (self is the FastAPI app, not PB).
_pb_url_parts = urlparse(PB_URL)
PB_ORIGIN = (
    f"{_pb_url_parts.scheme}://{_pb_url_parts.netloc}"
    if _pb_url_parts.scheme in ("http", "https")
    else ""
)

# 🟢 1. Define routes that anyone can access without a token.
# Notice "/" is REMOVED from this list so .startswith() doesn't match everything.
PUBLIC_PATHS = [
    "/login",
    "/logout",
    "/static",  # Required so your CSS/JS loads on the login page!
    "/manifest.json",  # Required for your PWA
    "/sw.js",  # Required for offline caching
    "/favicon.ico",
    "/locale",  # language switcher (cookie + redirect)
    "/status",  # managed-cloud provisioning / billing status page
]

IS_PROD = os.getenv("ENV", "dev").lower() == "production"

CSRF_EXEMPT_PATHS = [
    "/login",
    "/logout",
]

logger = get_logger(__name__)


def _load_auth(pb, token: str):
    """Blocking PocketBase token verification. Runs in threadpool."""
    # Load token into the PocketBase instance
    pb.auth_store.save(token, None)

    # Verify token with the server.
    # If the password was just changed, this will throw a 401 error!
    pb.collection("users").auth_refresh()

    return pb.auth_store.model


# ponytail: verified-token cache — a token is trusted for 30s after PB confirmed
# it, so navigation and fetch requests skip one PB roundtrip. Trade-off: revoked
# tokens and password changes take up to 30s to bite. Per-process; multi-instance
# deploys just cache independently.
_AUTH_TTL = 30.0
_AUTH_CACHE_MAX = 1024
_auth_cache: dict = {}
_auth_lock = threading.Lock()


def _auth_cache_get(token: str):
    now = time.monotonic()
    with _auth_lock:
        hit = _auth_cache.get(token)
        if hit and hit[0] > now:
            return hit[1]
    return None


def _auth_cache_put(token: str, user):
    now = time.monotonic()
    with _auth_lock:
        if len(_auth_cache) >= _AUTH_CACHE_MAX:
            _auth_cache.clear()
        _auth_cache[token] = (now + _AUTH_TTL, user)


def _auth_cache_drop(token: str):
    with _auth_lock:
        _auth_cache.pop(token, None)


def _host_matches(header_value: str, host_header: str) -> bool:
    try:
        return (urlparse(header_value).hostname or "").lower() == host_header
    except Exception:
        return False


class TenantMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        # ---- Locale resolution (cookie preference, allowlisted, default en) ----
        set_request_locale(request.cookies.get(LOCALE_COOKIE))

        # Liveness probe: must never touch PocketBase, so container healthchecks
        # report the APP's state, not PocketBase's. During a PB outage this keeps
        # the container from being flagged unhealthy and restart-looped.
        path = request.url.path
        if path == "/healthz":
            return JSONResponse({"status": "ok"})

        # ---- Request ID for correlation ----
        req_id = str(uuid.uuid4())[:8]
        request.state.req_id = req_id
        flash_raw = request.cookies.get(FLASH_COOKIE)
        request.state.flash = read_flash_cookie(flash_raw)

        # ---- Tenant detection (with Host validation) ----
        # Use X-Forwarded-Host when behind trusted proxy, fallback to Host
        raw_host = request.headers.get("x-forwarded-host") or request.headers.get("host", "")
        host = raw_host.split(":")[0].strip().lower()
        is_static = path.startswith("/static")
        # Validate host to prevent header injection
        if not is_valid_host(host):
            # Do not attempt tenant lookup for clearly invalid hosts
            logger.warning("invalid_host", host=raw_host)
            host = ""
            tenant = None
        elif is_static:
            # StaticFiles never reads the tenant; skip the PB lookup so asset
            # requests stay instant even while PocketBase is degraded.
            tenant = None
        else:
            tenant = await get_tenant_by_domain(host)
        request.state.tenant = tenant
        tenant_id = getattr(tenant, "id", None)

        # ---- Managed-cloud tenant state ----
        # Self-hosted deployments never set MANAGED_CLOUD, so tenant.status is
        # ignored and the original behaviour is preserved.
        access = cloud.tenant_access(tenant)
        request.state.tenant_access = access
        if not is_static and path not in ("/status", "/healthz"):
            if cloud.MANAGED_CLOUD and tenant is None:
                return RedirectResponse(url="/status", status_code=303)
            if access in ("provisioning", "suspended", "cancelled"):
                return RedirectResponse(url="/status", status_code=303)

        # Bind request context for all logs in this request
        bind_request_context(req_id=req_id, tenant_id=tenant_id)

        # ---- Auth detection ----
        pb = get_pb()
        request.state.pb = pb
        request.state.user = None
        request.state.role = None

        is_authenticated = False
        token = request.cookies.get("pb_auth")

        # Only spend the PB auth roundtrip where auth state is actually used:
        # private routes, "/" (redirect decision) and "/login" (redirect-if-authed).
        # Static assets / manifest / sw.js / logout never read request.state.user.
        needs_auth = (
            not (path == "/" or any(path.startswith(p) for p in PUBLIC_PATHS))
            or path == "/"
            or path == "/login"
        )

        if token and needs_auth:
            # Basic token hygiene: limit length to prevent DoS on auth_refresh
            if len(token) > 8192:
                logger.warning("auth_token_too_long")
                pb.auth_store.clear()
            else:
                # Authenticate the request's PB client either way; only the
                # server-side verification is cached.
                pb.auth_store.save(token, None)
                user = _auth_cache_get(token)
                if user is not None:
                    request.state.user = user
                    request.state.role = getattr(user, "role", "trainee")
                    is_authenticated = True
                else:
                    try:
                        user = await run_in_threadpool(_load_auth, pb, token)
                        request.state.user = user
                        request.state.role = getattr(user, "role", "trainee")
                        is_authenticated = True
                        _auth_cache_put(token, user)

                    except Exception as e:
                        # If the token is expired, invalid, or revoked, clear the store
                        # and treat them as an anonymous user.
                        logger.warning("auth_refresh_failed", error=str(e))
                        _auth_cache_drop(token)
                        pb.auth_store.clear()

        # ---- CSRF defense for state-changing authenticated requests ----
        method = request.method
        if is_authenticated and method in ("POST", "PUT", "PATCH", "DELETE"):
            is_exempt = any(path == p or path.startswith(p) for p in CSRF_EXEMPT_PATHS)
            if not is_exempt:
                custom_header = request.headers.get("x-requested-with") in (
                    "XMLHttpRequest",
                    "fetch",
                )
                origin = request.headers.get("origin", "")
                referer = request.headers.get("referer", "")
                host_header = request.headers.get("host", "").split(":")[0].lower()
                origin_ok = _host_matches(origin, host_header) if origin else True
                referer_ok = _host_matches(referer, host_header) if referer else True
                same_origin_fetch = request.headers.get("sec-fetch-site") == "same-origin"
                has_browser_source = bool(origin or referer or same_origin_fetch)
                if not (custom_header or (has_browser_source and origin_ok and referer_ok)):
                    logger.warning(
                        "csrf_blocked",
                        path=path,
                        method=method,
                        origin=origin,
                        referer=referer,
                        host=host_header,
                    )
                    return JSONResponse(
                        status_code=403, content={"detail": "CSRF validation failed"}
                    )

        # ---- 🟢 2. The Global Redirect Logic ----
        # The marketing site lives outside this app; "/" always points into the app.
        if path == "/":
            return RedirectResponse(
                url="/dashboard" if is_authenticated else "/login",
                status_code=303,
            )

        # Explicitly allow the exact public paths, THEN check the subfolders
        is_public = any(path.startswith(p) for p in PUBLIC_PATHS)

        # Unknown host / unresolved tenant on a private route: never let the
        # request reach handlers that dereference request.state.tenant.id.
        if tenant is None and not is_public and path != "/":
            return RedirectResponse(url="/login", status_code=303)

        # If they aren't logged in AND they are trying to access a private route
        if not is_authenticated and not is_public:
            return RedirectResponse(url="/login", status_code=303)

        # ---- Request lifecycle log ----
        start = time.time()
        method = request.method
        url = str(request.url.path)
        role = request.state.role

        logger.info("request.started", method=method, path=url, role=role)

        try:
            response = await call_next(request)
        except Exception:
            elapsed = time.time() - start
            logger.exception(
                "request.error",
                method=method,
                path=url,
                role=role,
                duration_ms=round(elapsed * 1000),
            )
            raise

        elapsed = time.time() - start
        status = response.status_code
        logger.info(
            "request.completed",
            method=method,
            path=url,
            role=role,
            status=status,
            duration_ms=round(elapsed * 1000),
        )

        # One-shot flash toast: clear it after the page that consumed it.
        set_cookies = (
            response.headers.getlist("set-cookie")
            if hasattr(response.headers, "getlist")
            else [response.headers.get("set-cookie", "")]
        )
        if flash_raw and not any(f"{FLASH_COOKIE}=" in c for c in set_cookies):
            response.delete_cookie(FLASH_COOKIE, path="/")

        # ---- Security headers ----
        # Align with OWASP ASVS 14.4.7 / Cheat Sheets
        response.headers.setdefault("X-Content-Type-Options", "nosniff")

        # Static assets carry a ?v=asset_version query, so they can be cached
        # forever. Everything else stays uncached (private app).
        if is_static:
            response.headers.setdefault("Cache-Control", "public, max-age=31536000, immutable")
            clear_request_context()
            return response

        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault(
            "Permissions-Policy", "camera=(), microphone=(), geolocation=()"
        )
        # HSTS only when https
        try:
            if (
                request.url.scheme == "https"
                or request.headers.get("x-forwarded-proto") == "https"
                or IS_PROD
            ):
                response.headers.setdefault(
                    "Strict-Transport-Security", "max-age=63072000; includeSubDomains; preload"
                )
        except Exception:
            pass
        # CSP: same-origin scripts/styles/fonts; inline scripts stay until the
        # remaining base.html shell JS (SW registration, iOS overlay) is islandized.
        # Keep it permissive but block object-src.
        csp = (
            "default-src 'self'; "
            "script-src 'self' 'unsafe-inline' 'unsafe-eval' https://cdn.jsdelivr.net https://unpkg.com; "
            "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
            f"img-src 'self' data: https: blob:{' ' + PB_ORIGIN if PB_ORIGIN else ''}; "
            "font-src 'self' data: https:; "
            "connect-src 'self' https:; "
            "frame-ancestors 'none'; "
            "object-src 'none'; "
            "base-uri 'self'"
        )
        response.headers.setdefault("Content-Security-Policy", csp)

        # Clear auth cookie on 401/403 if stale token was used? Handled elsewhere, but ensure no caching of private pages
        response.headers.setdefault("Cache-Control", "no-store")
        # Ensure tenant-less requests don't cache
        if tenant_id is None and path not in PUBLIC_PATHS and path != "/":
            response.headers["Cache-Control"] = "no-store, private"

        clear_request_context()
        return response
