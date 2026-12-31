from fastapi import APIRouter, Request, Form, Query
import csv
import functools
from app.services.item import get_item_by_id, create_item, update_item
from app.services.plan import get_plan_by_id
from ..templates import templates
from fastapi.responses import HTMLResponse, RedirectResponse
from app.security import sanitize_collection_name
from structlog import get_logger
from app.i18n import _
from app.utils import delete_response, deny_trainee, flash_redirect

logger = get_logger(__name__)

router = APIRouter(tags=["items Management"])


# ponytail: whole-file read + unique in memory; datasets are small (~thousands rows).
# Swap to DB-backed suggestions if the CSVs ever become a data source of record.
@functools.lru_cache(maxsize=None)
def _unique_names(path: str, column: str) -> tuple:
    with open(path, newline="", encoding="utf-8-sig") as f:
        return tuple(
            {
                row[column].strip()
                for row in csv.DictReader(f)
                if row.get(column) and row[column].strip()
            }
        )


def _exercise_names():
    return list(_unique_names("data/Fitness_Exercises_Dataset.csv", "Exercise Name"))


def _food_names():
    return list(_unique_names("data/Diet_Foods_Dataset.csv", "Food Name"))


# Get Requests
@router.get("/items/new")
def item_edit_form(request: Request, plan_type: str = Query(...), plan_id: str = Query(...)):
    tenant = request.state.tenant.id
    try:
        collection_name = sanitize_collection_name(plan_type)
    except ValueError:
        return HTMLResponse(content="Invalid plan_type", status_code=400)
    user = request.state.user

    if user.role == "trainee":
        return RedirectResponse(url="/user/dashboard")
    # Verify plan belongs to tenant
    try:
        get_plan_by_id(request.state.pb, tenant, plan_id, expand=False)
    except Exception:
        return HTMLResponse(content="Plan not found", status_code=404)

    return templates.TemplateResponse(
        request=request,
        name="modals/items_form.html",
        context={
            "title": _("Edit item"),
            "tenant": tenant,
            "plan_type": plan_type,
            "plan_id": plan_id,
            "collection_name": collection_name,
            "item": None,
            "exercise_names": _exercise_names(),
            "food_names": _food_names(),
        },
    )


@router.get("/items/{id}/edit")
def item_edit_form_by_id(request: Request, id: str, plan_type: str = Query(...)):
    pb = request.state.pb
    tenant = request.state.tenant.id
    user = request.state.user
    if user.role == "trainee":
        return RedirectResponse(url="/user/dashboard")
    try:
        collection_name = sanitize_collection_name(plan_type)
    except ValueError:
        return HTMLResponse(content="Invalid plan_type", status_code=400)
    try:
        item = get_item_by_id(pb, tenant, collection_name, id)
    except Exception:
        return HTMLResponse(content="Item not found", status_code=404)
    tenant_name = request.state.tenant

    return templates.TemplateResponse(
        request=request,
        name="modals/items_form.html",
        context={
            "title": _("Edit item"),
            "tenant": tenant_name,
            "item": item,
            "plan_type": plan_type,
            "collection_name": collection_name,
            "exercise_names": _exercise_names(),
            "food_names": _food_names(),
        },
    )


# Delete requests
@router.delete("/items/{id}")
def item_delete(request: Request, id: str, plan_type: str = Query(...)):
    pb = request.state.pb
    tenant = request.state.tenant.id
    user = request.state.user
    denied = deny_trainee(user)
    if denied:
        return denied
    try:
        collection_name = sanitize_collection_name(plan_type)
    except ValueError:
        return HTMLResponse(content="Invalid plan_type", status_code=400)

    try:
        # Verify item ownership before delete
        item = get_item_by_id(pb, tenant, collection_name, id)
        plan_obj = get_plan_by_id(pb, tenant, getattr(item, "plan", None), expand=False)
        if getattr(user, "role", None) == "coach" and str(getattr(plan_obj, "coach", "")) != str(
            user.id
        ):
            return delete_response(f"/plans/{plan_obj.id}", _("Access denied"), "error")
        from app.services.item import delete_item

        plan_id = getattr(item, "plan", None)
        delete_item(pb, id, collection_name)
        return delete_response(
            f"/plans/{plan_id}" if plan_id else "/plans",
            _("Item deleted successfully."),
            "success",
        )

    except Exception as e:
        logger.error("item.delete_failed", error=str(e), item_id=id, plan_type=plan_type)
        return delete_response("/plans", _("Something went wrong. Please try again."), "error")


# Confirm delete modal
@router.get("/items/{id}/confirm-delete")
def item_confirm_delete(request: Request, id: str, plan_type: str = Query(...)):
    return templates.TemplateResponse(
        request=request,
        name="modals/confirm_delete.html",
        context={
            "title": _("Delete item"),
            "delete_url": f"/items/{id}?plan_type={plan_type}",
        },
    )


# Post requests
@router.post("/items")
def item_create(
    request: Request,
    plan_type: str = Form(...),
    plan: str = Form(...),
    item_name: str = Form(None),  # Training
    seq: int = Form(None),  # Training (Day)
    order: int = Form(None),  # Training
    sets: int = Form(None),  # Training
    reps: int = Form(None),  # Training
    weight: float = Form(None),  # Training
    rest_seconds: int = Form(None),  # Training
    meal_name: str = Form(None),  # Diet
    food_name: str = Form(None),  # Diet
    quantity: str = Form(None),  # Diet
    name: str = Form(None),  # Steroid
    type: str = Form(None),  # Steroid
    dosage: str = Form(None),  # Steroid
    frequency: str = Form(None),  # Steroid
    category: str = Form(None),  # Training
    notes: str = Form(None),
):
    pb = request.state.pb
    tenant = request.state.tenant.id
    denied = deny_trainee(request.state.user)
    if denied:
        return denied
    try:
        collection_name = sanitize_collection_name(plan_type)
    except ValueError:
        return flash_redirect("/plans", _("Invalid plan type"), "error")
    # Verify plan belongs to tenant and type matches
    try:
        plan_obj = get_plan_by_id(pb, tenant, plan, expand=False)
        if str(getattr(plan_obj, "type", "")) != plan_type:
            raise ValueError("type mismatch")
        # Coach can only add to own plans
        user = request.state.user
        if getattr(user, "role", None) == "coach" and str(getattr(plan_obj, "coach", "")) != str(
            user.id
        ):
            return flash_redirect(f"/plans/{plan}", _("Access denied"), "error")
    except Exception as e:
        logger.warning("item.create_plan_check_failed", error=str(e), plan=plan)
        return flash_redirect("/plans", _("Plan not found"), "error")
    # Input length validation
    if notes:
        notes = str(notes)[:1000]
    data = {"plan": plan, "notes": notes}

    # Mapping logic per collection
    if plan_type == "training":
        data.update(
            {
                "name": item_name,
                "seq": seq,
                "order": order,
                "sets": sets,
                "reps": reps,
                "weight": weight,
                "rest_seconds": rest_seconds,
                "category": category,
            }
        )
    elif plan_type == "diet":
        data.update(
            {
                "name": food_name,
                "meal_name": meal_name,
                "quantity": quantity,
                "seq": seq,
                "order": order,
            }
        )
    elif plan_type == "steroid":
        data.update(
            {
                "name": name,
                "type": type,
                "dosage": dosage,
                "frequency": frequency,
                "seq": seq,
                "order": order,
            }
        )

    try:
        create_item(pb, tenant, collection_name, data)
        return flash_redirect(f"/plans/{plan}", _("Item added successfully."), "success")

    except Exception as e:
        logger.error("item.create_failed", error=str(e), plan_type=plan_type, plan=plan)
        return flash_redirect(
            f"/plans/{plan}", _("Something went wrong. Please try again."), "error"
        )


@router.post("/items/{id}")
def item_update(
    request: Request,
    id: str,
    plan_type: str = Form(...),
    plan: str = Form(None),
    item_name: str = Form(None),  # Training
    seq: int = Form(None),  # Training (Day)
    order: int = Form(None),  # Training
    sets: int = Form(None),  # Training
    reps: int = Form(None),  # Training
    weight: float = Form(None),  # Training
    rest_seconds: int = Form(None),  # Training
    meal_name: str = Form(None),  # Diet
    food_name: str = Form(None),  # Diet
    quantity: str = Form(None),  # Diet
    name: str = Form(None),  # Steroid
    type: str = Form(None),  # Steroid
    dosage: str = Form(None),  # Steroid
    frequency: str = Form(None),  # Steroid
    category: str = Form(None),  # Training
    notes: str = Form(None),
):
    pb = request.state.pb
    tenant = request.state.tenant.id
    user = request.state.user
    denied = deny_trainee(user)
    if denied:
        return denied
    try:
        collection_name = sanitize_collection_name(plan_type)
    except ValueError:
        return flash_redirect("/plans", _("Invalid plan type"), "error")
    item = None
    existing_plan = None
    # Verify existing item tenant ownership
    try:
        item = get_item_by_id(pb, tenant, collection_name, id)
        existing_plan = get_plan_by_id(pb, tenant, getattr(item, "plan", None), expand=False)
        if getattr(user, "role", None) == "coach" and str(
            getattr(existing_plan, "coach", "")
        ) != str(user.id):
            return flash_redirect(f"/plans/{existing_plan.id}", _("Access denied"), "error")
        # If plan change requested, verify new plan belongs to tenant
        if plan:
            plan_obj = get_plan_by_id(pb, tenant, plan, expand=False)
            if str(getattr(plan_obj, "type", "")) != plan_type:
                raise ValueError("type mismatch")
    except Exception:
        return flash_redirect("/plans", _("Item not found"), "error")

    # Base data
    data = {"notes": notes}

    # Only send plan if it's a valid ID (prevents the 400 error)
    if plan and not plan.startswith(plan_type):
        data["plan"] = plan

    # Mapping logic per collection
    if plan_type == "training":
        data.update(
            {
                "name": item_name,
                "seq": seq,
                "order": order,
                "sets": sets,
                "reps": reps,
                "weight": weight,
                "rest_seconds": rest_seconds,
                "category": category,
            }
        )
    elif plan_type == "diet":
        data.update(
            {
                "name": food_name,
                "meal_name": meal_name,
                "quantity": quantity,
                "seq": seq,
                "order": order,
            }
        )
    elif plan_type == "steroid":
        data.update(
            {
                "name": name,
                "type": type,
                "dosage": dosage,
                "frequency": frequency,
                "seq": seq,
                "order": order,
            }
        )

    plan_id = plan or getattr(item, "plan", None) or getattr(existing_plan, "id", None)
    plan_url = f"/plans/{plan_id}" if plan_id else "/plans"
    try:
        # Call your service with CORRECT ORDER: (pb, id, collection_name, data)
        update_item(pb, id, collection_name, data)
        return flash_redirect(plan_url, _("Item updated successfully."), "success")

    except Exception as e:
        logger.error("item.update_failed", error=str(e), item_id=id, plan_type=plan_type)
        return flash_redirect(plan_url, _("Something went wrong. Please try again."), "error")
