from fastapi import APIRouter, Request, Response
from ...templates import templates
from fastapi.responses import HTMLResponse
from app.services.trainee import get_trainee_by_user
from app.services.plan import get_plans_by_trainee, get_plan_by_id
from app.services.item import list_items_by_plan
from app.security import pb_escape, ALLOWED_PLAN_TYPES, sanitize_collection_name
from app.utils import flash_redirect, pmap
from app.i18n import _

router = APIRouter()


def _plan_type(plan):
    return plan.type.value if hasattr(plan.type, "value") else str(plan.type or "")


def _fetch_rows(pb, collection, filter_str, fields=None, extra=None):
    query_params = {"filter": filter_str}
    if fields:
        query_params["fields"] = fields
    if extra:
        query_params.update(extra)
    try:
        return pb.collection(collection).get_full_list(query_params=query_params)
    except Exception:
        return []


@router.get("/user/dashboard", response_class=HTMLResponse)
def trainee_dashboard(request: Request):
    pb = request.state.pb
    tenant_id = request.state.tenant.id
    user = request.state.user
    if getattr(user, "role", None) != "trainee":
        from fastapi.responses import RedirectResponse

        return RedirectResponse(url="/dashboard")

    trainee = get_trainee_by_user(pb, tenant_id, user.id)
    if not trainee:
        from fastapi.responses import RedirectResponse

        return RedirectResponse(url="/login")
    plans = get_plans_by_trainee(pb, tenant_id, trainee.id, expand=False)

    tenant_filter = f'tenant="{pb_escape(tenant_id)}"'
    categorized = {"training": [], "diet": [], "steroid": []}
    plan_ids_by_type = {}
    for p in plans:
        ptype = _plan_type(p)
        if ptype in ALLOWED_PLAN_TYPES and getattr(p, "id", None):
            plan_ids_by_type.setdefault(ptype, []).append(p.id)

    tasks = [
        lambda: (
            "__progress__",
            _fetch_rows(pb, "plan_progress", tenant_filter, "id,plan,current_seq"),
        )
    ]
    for ptype, ids in plan_ids_by_type.items():
        try:
            coll_name = sanitize_collection_name(ptype)
        except ValueError:
            continue
        plan_filter = " || ".join(f'plan="{pb_escape(pid)}"' for pid in ids)
        tasks.append(
            lambda ptype=ptype, coll_name=coll_name, plan_filter=plan_filter: (
                ptype,
                _fetch_rows(
                    pb,
                    coll_name,
                    f"{tenant_filter} && ({plan_filter})",
                    extra={"order": "+seq"},
                ),
            )
        )

    rows_by_type = {}
    progress_rows = []
    for key, rows in pmap(lambda fn: fn(), tasks):
        if key == "__progress__":
            progress_rows = rows
        else:
            rows_by_type[key] = rows

    progress_by_plan = {}
    for row in progress_rows:
        pid = getattr(row, "plan", None)
        if pid and pid not in progress_by_plan:
            progress_by_plan[pid] = row

    items_by_plan = {}
    for rows in rows_by_type.values():
        for item in rows:
            pid = getattr(item, "plan", None)
            if pid:
                items_by_plan.setdefault(pid, []).append(item)

    for p in plans:
        ptype = _plan_type(p)
        if ptype not in categorized:
            continue
        progress = progress_by_plan.get(p.id)
        current_seq = getattr(progress, "current_seq", 1) if progress else 1
        items = [
            item
            for item in items_by_plan.get(p.id, [])
            if str(getattr(item, "seq", "")) == str(current_seq)
        ]
        categorized[ptype].append(
            {
                "id": getattr(p, "id", None),
                "title": getattr(p, "title", None),
                "start_date": getattr(p, "start_date", None),
                "end_date": getattr(p, "end_date", None),
                "progress": progress,
                "items": items,
            }
        )

    return templates.TemplateResponse(
        request=request,
        name="pages/user/dashboard.html",
        context={
            "request": request,
            "title": _("Today"),
            "user": user,
            "tenant": request.state.tenant,
            "trainee": trainee,
            "plans": categorized,
        },
    )


@router.post("/user/plans/{plan_id}/done")
def mark_plan_done(plan_id: str, request: Request):
    pb = request.state.pb
    tenant_id = request.state.tenant.id
    user = request.state.user
    if getattr(user, "role", None) != "trainee":
        return Response(status_code=403)
    # Verify plan belongs to this trainee
    trainee = get_trainee_by_user(pb, tenant_id, user.id)
    if not trainee:
        return Response(status_code=403)
    # Ensure plan is assigned to this trainee and tenant
    plan = get_plan_by_id(pb, tenant_id, plan_id, expand=False)
    if str(getattr(plan, "trainee", "")) != str(trainee.id):
        return Response(status_code=403)

    plan_type = _plan_type(plan)
    if plan_type not in ALLOWED_PLAN_TYPES:
        return Response(status_code=400)
    coll = sanitize_collection_name(plan_type)

    # Progress + current items are independent once the plan is verified.
    progress_rows, all_items = pmap(
        lambda fn: fn(),
        [
            lambda: _fetch_rows(
                pb,
                "plan_progress",
                f'plan="{pb_escape(plan_id)}" && tenant="{pb_escape(tenant_id)}"',
            ),
            lambda: list_items_by_plan(pb, tenant_id, coll, plan=plan_id, per_page=500),
        ],
    )
    progress = progress_rows[0] if progress_rows else None
    seqs = sorted({int(getattr(item, "seq", 1)) for item in getattr(all_items, "items", [])}) or [1]

    # 3. Find next seq with wrap
    current_seq = getattr(progress, "current_seq", seqs[0]) if progress else seqs[0]
    try:
        idx = seqs.index(current_seq)
        next_seq = seqs[(idx + 1) % len(seqs)]
    except ValueError:
        next_seq = seqs[0]

    if progress:
        pb.collection("plan_progress").update(progress.id, {"current_seq": next_seq})
    else:
        pb.collection("plan_progress").create(
            {"tenant": tenant_id, "plan": plan_id, "current_seq": next_seq}
        )

    return flash_redirect("/user/dashboard", _("Day marked as done."), "success")
