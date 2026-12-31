"""Managed-cloud access and plan limits.

Self-hosted installations are untouched: every helper returns "allowed" when
``MANAGED_CLOUD`` is off or the tenant has no cloud plan.
"""

import os

from app.security import pb_escape

MANAGED_CLOUD = os.getenv("MANAGED_CLOUD", "").strip().lower() in {"1", "true", "yes", "on"}
CLOUD_PORTAL_URL = os.getenv("CLOUD_PORTAL_URL", "https://app.gyme.cloud").rstrip("/")
CLOUD_BILLING_URL = f"{CLOUD_PORTAL_URL}/dashboard/billing"

PLAN_LIMITS = {
    "starter": {"trainees": 50, "coaches": 1},
    "pro": {"trainees": 200, "coaches": 5},
    "elite": {"trainees": None, "coaches": None},
}

PLAN_LABELS = {"starter": "Starter", "pro": "Pro", "elite": "Elite"}


def _attr(record, name, default=None):
    if isinstance(record, dict):
        return record.get(name, default)
    return getattr(record, name, default)


def tenant_access(tenant) -> str:
    """Return ok / provisioning / past_due / suspended / cancelled / unknown."""
    if not MANAGED_CLOUD or tenant is None:
        return "ok" if tenant is not None else "unknown"
    status = str(_attr(tenant, "status", "") or "").lower()
    if status in {"active", ""}:
        return "ok"
    if status in {"provisioning", "past_due", "suspended", "cancelled"}:
        return status
    # Unknown/custom tenant statuses are not locked out. This keeps older
    # self-hosted records working even when the app is deployed with the flag.
    return "ok"


def tenant_plan_id(tenant) -> str | None:
    if not MANAGED_CLOUD or tenant is None:
        return None
    plan_id = str(_attr(tenant, "plan_id", "") or "").strip().lower()
    return plan_id or None


def tenant_limits(tenant) -> dict | None:
    plan_id = tenant_plan_id(tenant)
    if not plan_id:
        return None
    return PLAN_LIMITS.get(plan_id)


def _total(result) -> int:
    total = getattr(result, "total_items", None)
    if total is None and isinstance(result, dict):
        total = result.get("total_items")
    if total is not None:
        return int(total)
    items = getattr(result, "items", None)
    if items is None and isinstance(result, dict):
        items = result.get("items", [])
    return len(items or [])


def count_active_trainees(pb, tenant_id: str) -> int:
    result = pb.collection("trainees").get_list(
        1,
        1,
        query_params={
            "filter": f'tenant="{pb_escape(tenant_id)}" && status="active"',
            "fields": "id",
        },
    )
    return _total(result)


def count_coaches(pb, tenant_id: str) -> int:
    result = pb.collection("users").get_list(
        1,
        1,
        query_params={
            "filter": f'tenant="{pb_escape(tenant_id)}" && role="coach"',
            "fields": "id",
        },
    )
    return _total(result)


def limit_error(pb, tenant, kind: str) -> str | None:
    """Return a user-facing message when a create would exceed the plan."""
    limits = tenant_limits(tenant)
    if not limits:
        return None
    limit = limits.get(kind)
    if limit is None:
        return None
    tenant_id = _attr(tenant, "id", "")
    used = (
        count_active_trainees(pb, tenant_id) if kind == "trainees" else count_coaches(pb, tenant_id)
    )
    if used >= limit:
        label = PLAN_LABELS.get(tenant_plan_id(tenant), tenant_plan_id(tenant))
        noun = "active trainees" if kind == "trainees" else "coach accounts"
        return f"Your {label} plan allows {limit} {noun}. " "Upgrade your plan to add more."
    return None
