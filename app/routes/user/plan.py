from fastapi import APIRouter, Request
from app.services.plan import get_plan_by_id, get_plans_by_trainee
from app.services.item import list_items_by_plan
from ...templates import templates
from app.services.trainee import get_trainee_by_user
from fastapi.responses import RedirectResponse
from app.security import sanitize_collection_name, ALLOWED_PLAN_TYPES
from app.i18n import _

router = APIRouter(tags=["Trainee Plans Management"])


# Get Requests
@router.get("/user/plans")
def plan_list(request: Request):
    pb = request.state.pb
    tenant = request.state.tenant.id
    user = request.state.user
    if user.role != "trainee":
        return RedirectResponse(url="/dashboard")
    trainee = get_trainee_by_user(pb, tenant, user.id)
    if not trainee:
        return RedirectResponse(url="/login")
    plans = get_plans_by_trainee(pb, tenant, trainee.id, expand=False)
    tenant_name = request.state.tenant

    return templates.TemplateResponse(
        request=request,
        name="pages/user/plan/plans.html",
        context={"title": _("Plans"), "tenant": tenant_name, "user": user, "plans": plans},
    )


@router.get("/user/plans/{id}")
def show_plan_detail(request: Request, id: str):
    pb = request.state.pb
    tenant = request.state.tenant.id
    user = request.state.user

    if user.role != "trainee":
        return RedirectResponse(url="/dashboard")

    def fetch_plan():
        try:
            return get_plan_by_id(pb, tenant, id, expand=False)
        except Exception:
            return None

    from app.utils import pmap

    trainee, plan_data = pmap(
        lambda fn: fn(),
        [
            lambda: get_trainee_by_user(pb, tenant, user.id),
            fetch_plan,
        ],
    )
    if not trainee:
        return RedirectResponse(url="/login")
    if plan_data is None:
        return RedirectResponse(url="/user/plans")
    # Ensure plan belongs to this trainee
    if str(getattr(plan_data, "trainee", "")) != str(trainee.id):
        return RedirectResponse(url="/user/plans")
    plan_type = str(getattr(plan_data, "type", ""))
    if plan_type not in ALLOWED_PLAN_TYPES:
        return RedirectResponse(url="/user/plans")
    collection_name = sanitize_collection_name(plan_type)

    item_data = list_items_by_plan(pb, tenant, collection_name, plan=id)
    tenant_name = request.state.tenant

    return templates.TemplateResponse(
        request=request,
        name="pages/user/plan/plan_detail.html",
        context={
            "title": _("Plan details"),
            "tenant": tenant_name,
            "user": user,
            "plan": plan_data,
            "item": item_data,
        },
    )
