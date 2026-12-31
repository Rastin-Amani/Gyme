from fastapi import APIRouter, Request, Form, Query
from app.services.coach import list_coaches, get_coach_by_id, delete_coach
from app.services.auth import create_user, update_user
from ..templates import templates
from fastapi.responses import RedirectResponse
from app.utils import delete_response, flash_redirect
from app.security import validate_email, validate_phone, validate_length
from app.i18n import _

router = APIRouter(tags=["Coaches Management"])


# ──────────────────────────────────────────────
#  GET Requests
# ──────────────────────────────────────────────
@router.get("/coaches")
def coaches_list(request: Request, page: int = Query(1, ge=1)):
    pb = request.state.pb
    tenant = request.state.tenant.id
    user = request.state.user

    if user.role in ("trainee", "coach"):
        # Coaches should not manage other coaches
        return RedirectResponse(url="/dashboard" if user.role == "coach" else "/user/dashboard")

    per_page = 20
    coaches = list_coaches(pb, tenant, page=page, per_page=per_page)

    total = coaches.total_items if hasattr(coaches, "total_items") else 0
    total_pages = max(1, (total + per_page - 1) // per_page)

    return templates.TemplateResponse(
        request=request,
        name="pages/owner/coach/coaches.html",
        context={
            "title": _("Coaches"),
            "tenant": request.state.tenant,
            "user": user,
            "coaches": coaches.items if hasattr(coaches, "items") else coaches,
            "page": page,
            "total_pages": total_pages,
            "total": total,
        },
    )


@router.get("/coaches/new")
def coaches_new_form(request: Request):
    user = request.state.user
    tenant = request.state.tenant

    if user.role in ("trainee", "coach"):
        return RedirectResponse(url="/dashboard" if user.role == "coach" else "/user/dashboard")

    return templates.TemplateResponse(
        request=request,
        name="forms/coaches_form.html",
        context={
            "title": _("New coach"),
            "tenant": tenant,
            "user": user,
            "coach": None,
        },
    )


@router.get("/coaches/{id}")
def coach_detail(request: Request, id: str):
    pb = request.state.pb
    tenant = request.state.tenant.id
    user = request.state.user

    if user.role == "trainee":
        return RedirectResponse(url="/user/dashboard")
    if user.role == "coach" and user.id != id:
        return RedirectResponse(url="/dashboard")

    try:
        coach = get_coach_by_id(pb, tenant, id)
    except Exception:
        return RedirectResponse(url="/coaches")

    return templates.TemplateResponse(
        request=request,
        name="pages/owner/coach/coach_detail.html",
        context={
            "title": _("Coach details"),
            "tenant": request.state.tenant,
            "user": user,
            "coach": coach,
        },
    )


@router.get("/coaches/{id}/edit")
def coach_edit_form(request: Request, id: str):
    pb = request.state.pb
    tenant = request.state.tenant.id
    user = request.state.user

    if user.role in ("trainee", "coach"):
        return RedirectResponse(url="/dashboard" if user.role == "coach" else "/user/dashboard")

    try:
        coach = get_coach_by_id(pb, tenant, id)
    except Exception:
        return RedirectResponse(url="/coaches")

    return templates.TemplateResponse(
        request=request,
        name="forms/coaches_form.html",
        context={
            "title": _("Edit coach"),
            "tenant": request.state.tenant,
            "user": user,
            "coach": coach,
        },
    )


@router.get("/coaches/{id}/confirm-delete")
def coach_confirm_delete(request: Request, id: str):
    return templates.TemplateResponse(
        request=request,
        name="modals/confirm_delete.html",
        context={"delete_url": f"/coaches/{id}", "title": _("Delete coach")},
    )


@router.delete("/coaches/{id}")
def coach_delete(request: Request, id: str):
    # Only owner can delete coaches
    user = request.state.user
    if getattr(user, "role", None) in ("trainee", "coach"):
        return delete_response("/coaches", _("Access denied"), "error")
    try:
        pb = request.state.pb
        tenant_id = request.state.tenant.id
        delete_coach(pb, tenant_id, id)
        return delete_response("/coaches", _("Coach deleted successfully."), "success")
    except Exception as e:
        from structlog import get_logger

        logger = get_logger(__name__)
        logger.error("coach.delete_failed", error=str(e), coach_id=id)
        return delete_response("/coaches", _("Error deleting coach."), "error")


# ──────────────────────────────────────────────
#  POST Requests (Mutations)
# ──────────────────────────────────────────────
@router.post("/coaches/new")
def coach_create(
    request: Request,
    first_name: str = Form(...),
    last_name: str = Form(...),
    email: str = Form(...),
    phone: str = Form(""),
):
    user = request.state.user
    if getattr(user, "role", None) in ("trainee", "coach"):
        return flash_redirect("/dashboard", _("Access denied"), "error")
    tenant_id = request.state.tenant.id
    try:
        # Validate inputs
        try:
            email = validate_email(email)
            if phone:
                phone = validate_phone(phone)
            first_name = validate_length(first_name, "first_name", 1, 50)
            last_name = validate_length(last_name, "last_name", 1, 50)
        except ValueError as ve:
            return flash_redirect("/coaches/new", str(ve), "error")
        pb = request.state.pb

        from app.services.cloud import limit_error

        limit_message = limit_error(pb, request.state.tenant, "coaches")
        if limit_message:
            return flash_redirect("/coaches/new", limit_message, "warning")

        user_result = create_user(
            pb=pb,
            tenant_id=tenant_id,
            email=email,
            first_name=first_name,
            last_name=last_name,
            phone=phone or "",
            role="coach",
        )

        if not user_result.get("ok"):
            error_msg = user_result.get("error", _("Error creating user."))
            return flash_redirect("/coaches/new", error_msg, "error")

        return flash_redirect(
            "/coaches",
            _(
                "Coach registered. Initial password: %(password)s (copy it now, it is not shown again)"
            )
            % {"password": user_result.get("password", "")},
            "success",
            duration=15000,
        )

    except Exception as e:
        from structlog import get_logger

        logger = get_logger(__name__)
        logger.error("coach.create_failed", error=str(e), tenant=tenant_id)
        return flash_redirect(
            "/coaches/new", _("Server error: check the entered information."), "error"
        )


@router.post("/coaches/{id}")
def coach_update(
    request: Request,
    id: str,
    first_name: str = Form(...),
    last_name: str = Form(...),
    email: str = Form(...),
    phone: str = Form(""),
):
    user = request.state.user
    if getattr(user, "role", None) in ("trainee", "coach"):
        return flash_redirect("/dashboard", _("Access denied"), "error")
    try:
        try:
            email = validate_email(email)
            if phone:
                phone = validate_phone(phone)
            first_name = validate_length(first_name, "first_name", 1, 50)
            last_name = validate_length(last_name, "last_name", 1, 50)
        except ValueError as ve:
            return flash_redirect(f"/coaches/{id}/edit", str(ve), "error")
        pb = request.state.pb
        tenant_id = request.state.tenant.id

        # Verify coach exists under this tenant
        get_coach_by_id(pb, tenant_id, id)

        update_user(
            pb,
            id,
            {
                "first_name": first_name,
                "last_name": last_name,
                "email": email,
                "phone": phone or "",
            },
        )

        return flash_redirect(
            f"/coaches/{id}", _("Coach information updated successfully."), "success"
        )

    except Exception as e:
        from structlog import get_logger

        logger = get_logger(__name__)
        logger.error("coach.update_failed", error=str(e), coach_id=id)
        return flash_redirect(f"/coaches/{id}/edit", _("Error updating information."), "error")
