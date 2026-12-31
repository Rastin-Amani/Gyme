# fast api imports
import mimetypes
import os
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse
from starlette.datastructures import Headers
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.middleware.gzip import GZipMiddleware
from starlette.staticfiles import NotModifiedResponse

from app.routes import auth
from .routes import dashboard
from .routes import trainee
from .routes import debug
from .routes import plan
from .routes import item
from .routes import coach
from app.routes import progress_logs
from .routes import profile
from .routes.user import dashboard as user_dashboard
from .routes.user import profile as user_profile
from .routes.user import plan as user_plan
from .routes import pwa
from .routes import status as status_page
from .templates import templates
from app.services.cloud import MANAGED_CLOUD, CLOUD_BILLING_URL

# logging config
try:
    from app.logging_config import logger
except ImportError:
    import logging

    logger = logging.getLogger(__name__)
    logger.warning("structlog not available — falling back to stdlib logging")

# middleware import
from app.middleware import TenantMiddleware

# i18n: locale switch endpoint (cookie + redirect)
from app.i18n import ENABLED_LOCALES, LOCALE_COOKIE

# swagger/docs only in dev
IS_PROD = os.getenv("ENV", "dev").lower() == "production"

app = FastAPI(
    title="Gyme",
    docs_url=None,
    redoc_url=None,
    openapi_url="/openapi.json" if not IS_PROD else None,
    # Security: hide server header via docs? Starlette adds server header by default; we remove later via middleware
)

# Trusted hosts & proxy headers are handled in TenantMiddleware + uvicorn proxy_headers; add explicit trusted hosts if configured
allowed_hosts_env = os.getenv("ALLOWED_HOSTS", "")
if allowed_hosts_env:
    allowed = [h.strip() for h in allowed_hosts_env.split(",") if h.strip()]
    # Always allow health checks / localhost for dev
    if not IS_PROD:
        allowed += ["localhost", "127.0.0.1", "testserver"]
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=allowed)
else:
    # Default: allow any in dev, restrict in prod would need env
    if IS_PROD:
        # In prod without ALLOWED_HOSTS, log warning but still enforce via TenantMiddleware host validation
        import logging as _logging

        _logging.getLogger(__name__).warning(
            "ALLOWED_HOSTS not set in production - relying on tenant host validation only"
        )

APP_VERSION = "0.13.0"
templates.env.globals["app_version"] = APP_VERSION


def _asset_version() -> str:
    """Cache-busting token derived from the built assets themselves.

    Static files are served with `immutable` caching, so the URL must change
    whenever app.css/app.js do — otherwise a deploy serves stale CSS/JS until
    someone remembers to bump APP_VERSION by hand.
    """
    static_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")
    try:
        newest = max(
            os.path.getmtime(os.path.join(static_dir, name)) for name in ("app.css", "app.js")
        )
        return f"{APP_VERSION}-{int(newest)}"
    except OSError:
        return APP_VERSION


ASSET_VERSION = _asset_version()
templates.env.globals["asset_version"] = ASSET_VERSION
templates.env.globals["managed_cloud"] = MANAGED_CLOUD
templates.env.globals["cloud_billing_url"] = CLOUD_BILLING_URL


# static folder — serve pre-compressed .br/.gz siblings built by Vite
class CachedStaticFiles(StaticFiles):
    def file_response(self, full_path, stat_result, scope, status_code=200):
        request_headers = Headers(scope=scope)
        if status_code == 200 and not request_headers.get("range"):
            accept = request_headers.get("accept-encoding", "")
            for encoding, suffix in (("br", ".br"), ("gzip", ".gz")):
                if not _accepts_encoding(accept, encoding):
                    continue
                sibling = f"{full_path}{suffix}"
                try:
                    sibling_stat = os.stat(sibling)
                except OSError:
                    continue
                response = FileResponse(
                    sibling,
                    status_code=status_code,
                    stat_result=sibling_stat,
                    media_type=mimetypes.guess_type(full_path)[0] or "application/octet-stream",
                    headers={
                        "Content-Encoding": encoding,
                        "Vary": "Accept-Encoding",
                    },
                )
                # Validate conditional requests against the sibling we serve
                # (its ETag/mtime differ from the uncompressed file).
                if self.is_not_modified(response.headers, request_headers):
                    return NotModifiedResponse(response.headers)
                return response
        return super().file_response(full_path, stat_result, scope, status_code)


def _accepts_encoding(header_value: str, coding: str) -> bool:
    explicit = None
    wildcard = None
    for part in header_value.split(","):
        bits = [b.strip().lower() for b in part.split(";")]
        if not bits or not bits[0]:
            continue
        quality = 1.0
        for param in bits[1:]:
            if param.startswith("q="):
                try:
                    quality = float(param[2:])
                except ValueError:
                    quality = 0.0
        if bits[0] == coding:
            explicit = quality
        elif bits[0] == "*":
            wildcard = quality
    if explicit is not None:
        return explicit > 0
    return wildcard is not None and wildcard > 0


app.mount("/static", CachedStaticFiles(directory="app/static"), name="static")

# middleware
app.add_middleware(TenantMiddleware)
# Compress text responses: JS/CSS/HTML drop ~70-85% on the wire. Level 5 is
# ~3x faster than 6 for ~3% larger bodies (HTML is the hot compressed path).
app.add_middleware(GZipMiddleware, minimum_size=800, compresslevel=5)

# include routers
app.include_router(dashboard.router)
if not IS_PROD:
    app.include_router(debug.router)
    # Debug diagnostics are never exposed in production
    dashboard.router.add_api_route(
        "/dashboard/debug-coach-stats",
        dashboard.debug_coach_stats,
        methods=["GET"],
        include_in_schema=False,
    )
app.include_router(auth.router)
app.include_router(trainee.router)
app.include_router(plan.router)
app.include_router(item.router)
app.include_router(coach.router)
app.include_router(progress_logs.router)
app.include_router(profile.router)
app.include_router(user_dashboard.router)
app.include_router(user_profile.router)
app.include_router(user_plan.router)
app.include_router(pwa.router)
app.include_router(status_page.router)


@app.get("/locale/{code}", include_in_schema=False)
def switch_locale(code: str, next: str = "/"):
    """Persist an explicit language choice (allowlisted) and return to the page.

    GET with a cookie side effect on purpose: a UI preference, not a data
    mutation — keeps the switcher plain links (keyboard accessible, no JS).
    """
    if code not in ENABLED_LOCALES:
        return JSONResponse({"error": {"code": "unsupported_locale"}}, status_code=404)
    next_url = next
    if not next_url.startswith("/") or next_url.startswith("//") or "://" in next_url:
        next_url = "/"  # open-redirect guard
    response = RedirectResponse(next_url, status_code=303)
    response.set_cookie(
        LOCALE_COOKIE,
        code,
        max_age=365 * 24 * 3600,
        samesite="lax",
        path="/",
    )
    return response


# swagger ui
if not IS_PROD:

    @app.get("/docs", include_in_schema=False)
    def custom_docs():
        return HTMLResponse("""
        <!DOCTYPE html>
        <html>
        <head>
            <title>Gyme API Docs</title>
            <link rel="stylesheet" type="text/css" href="/static/swagger/swagger-ui.css">
        </head>
        <body>
            <div id="swagger-ui"></div>

            <script src="/static/swagger/swagger-ui-bundle.js"></script>
            <script src="/static/swagger/swagger-ui-standalone-preset.js"></script>
            <script>
            window.onload = function() {
                SwaggerUIBundle({
                    url: '/openapi.json',
                    dom_id: '#swagger-ui',
                    presets: [
                        SwaggerUIBundle.presets.apis,
                        SwaggerUIStandalonePreset
                    ],
                    layout: "StandaloneLayout"
                });
            };
            </script>
        </body>
        </html>
        """)
