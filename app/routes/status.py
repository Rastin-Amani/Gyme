from fastapi import APIRouter, Request
from fastapi.responses import RedirectResponse

from app.services import cloud
from app.templates import templates
from app.i18n import _

router = APIRouter(tags=["Status"])


@router.get("/status", include_in_schema=False)
def tenant_status(request: Request):
    tenant = request.state.tenant
    if tenant is None:
        if not cloud.MANAGED_CLOUD:
            return RedirectResponse(url="/login", status_code=303)
        return templates.TemplateResponse(
            request=request,
            name="pages/status.html",
            context={
                "title": _("Gym not found"),
                "tenant": None,
                "access": "unknown",
                "billing_url": cloud.CLOUD_BILLING_URL,
            },
            status_code=404,
        )
    access = cloud.tenant_access(tenant)
    if access == "ok":
        return RedirectResponse(
            url="/dashboard" if getattr(request.state, "user", None) else "/login",
            status_code=303,
        )
    return templates.TemplateResponse(
        request=request,
        name="pages/status.html",
        context={
            "title": _("Gym status"),
            "tenant": tenant,
            "access": access,
            "billing_url": cloud.CLOUD_BILLING_URL,
        },
        status_code=503 if access == "provisioning" else (200 if access == "past_due" else 403),
    )
