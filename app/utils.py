import json
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import quote, unquote

from fastapi.responses import RedirectResponse

from app.i18n import _
from app.security import cookie_secure_flag

FLASH_COOKIE = "gyme_flash"


def _flash_payload(message: str, type: str = "info", duration: int | None = None) -> str:
    data = {"message": str(message)[:1000], "type": type}
    if duration:
        data["duration"] = duration
    return quote(json.dumps(data, ensure_ascii=False), safe="")


def read_flash_cookie(raw: str | None) -> dict | None:
    if not raw:
        return None
    try:
        data = json.loads(unquote(raw))
    except Exception:
        return None
    if not isinstance(data, dict) or not data.get("message"):
        return None
    return data


def set_flash_cookie(response, message: str, type: str = "info", duration: int | None = None):
    response.set_cookie(
        key=FLASH_COOKIE,
        value=_flash_payload(message, type, duration),
        httponly=True,
        secure=cookie_secure_flag(),
        samesite="lax",
        path="/",
        max_age=120,
    )
    return response


def flash_redirect(
    url: str,
    message: str | None = None,
    type: str = "success",
    duration: int | None = None,
    status_code: int = 303,
):
    response = RedirectResponse(url=url, status_code=status_code)
    if message:
        set_flash_cookie(response, message, type, duration)
    return response


def delete_response(
    url: str,
    message: str | None = None,
    type: str = "success",
    duration: int | None = None,
):
    """Response for fetch()-driven DELETE handlers: tell the client where to go
    next and carry one-shot flash via cookie (no redirect followed by fetch,
    which would consume the flash into a discarded HTML body)."""
    from fastapi.responses import Response

    response = Response(status_code=200)
    response.headers["X-Gyme-Redirect"] = url
    if message:
        set_flash_cookie(response, message, type, duration)
    return response


def safe_next_url(value: str | None, fallback: str = "/dashboard") -> str:
    """Allow only internal relative paths; never `//host`, schemes or backslashes."""
    if not value or not isinstance(value, str):
        return fallback
    value = value.strip()
    if (
        not value.startswith("/")
        or value.startswith("//")
        or value.startswith("/\\")
        or "://" in value
        or "\\" in value
        or any(ord(ch) < 32 for ch in value)
    ):
        return fallback
    return value


def deny_trainee(user, next_url: str = "/user/dashboard"):
    """Guard for staff-only mutations: trainees only advance their own plans."""
    if getattr(user, "role", None) == "trainee":
        return flash_redirect(next_url, _("Access denied"), "error")
    return None


# Shared bounded pool: PB calls are independent I/O. Reusing workers avoids
# spawning/tearing down threads on every page request.
_EXECUTOR = ThreadPoolExecutor(max_workers=8, thread_name_prefix="gyme-pb")


def pmap(fn, items, workers: int = 8):
    """Bounded parallel map, results in input order.

    PocketBase calls are independent I/O; running them serially multiplies
    latency by round-trips (one remote RTT each). Order and exceptions are
    preserved, concurrency stays bounded so PB is never hammered.
    """
    items = list(items)
    if len(items) <= 1:
        return [fn(item) for item in items]
    if workers <= 8:
        return list(_EXECUTOR.map(fn, items))
    with ThreadPoolExecutor(max_workers=min(workers, len(items))) as pool:
        return list(pool.map(fn, items))
