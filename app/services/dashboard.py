from datetime import datetime, timedelta, timezone
from app.services.coach import list_coaches
from app.utils import pmap
from structlog import get_logger
from app.security import pb_escape

logger = get_logger(__name__)

ALLOWED_TIMEFRAMES = {"all", "week", "month"}


def _time_filter(timeframe: str) -> str:
    """Return a PocketBase date filter snippet for the given timeframe."""
    if timeframe and timeframe != "all":
        if timeframe not in ALLOWED_TIMEFRAMES:
            return ""
        days = 7 if timeframe == "week" else 30 if timeframe == "month" else 0
        if days:
            start = (datetime.now(timezone.utc) - timedelta(days=days)).strftime(
                "%Y-%m-%d %H:%M:%S.000Z"
            )
            return f' && created >= "{pb_escape(start)}"'
    return ""


def _fetch_list(pb, collection: str, filter_str: str, fields: str = None, sort: str = None):
    query_params = {"filter": filter_str}
    if fields:
        query_params["fields"] = fields
    if sort:
        query_params["sort"] = sort
    try:
        return pb.collection(collection).get_full_list(query_params=query_params)
    except Exception as e:
        logger.error("dashboard.fetch_error", collection=collection, error=str(e))
        return []


def _summarize_owner(trainees, plans):
    active = inactive = 0
    for t in trainees or []:
        status = getattr(t, "status", "") or ""
        if status == "active":
            active += 1
        elif status == "inactive":
            inactive += 1
    diet = training = steroid = 0
    for p in plans or []:
        ptype = getattr(p, "type", "") or ""
        if ptype == "diet":
            diet += 1
        elif ptype == "training":
            training += 1
        elif ptype == "steroid":
            steroid += 1
    return {
        "active_trainees": active,
        "inactive_trainees": inactive,
        "diet_plans": diet,
        "training_plans": training,
        "steroid_plans": steroid,
    }


def _progress_plan_ids(rows):
    return {getattr(r, "plan", None) for r in rows or []} - {None}


def _coach_name(record):
    return (
        f"{getattr(record, 'first_name', '')} {getattr(record, 'last_name', '')}".strip()
        or getattr(record, "email", "?")
    )


def _summarize_coach_rows(entries, plans, progress_plan_ids):
    by_coach = {}
    for p in plans or []:
        cid = getattr(p, "coach", None)
        if cid:
            by_coach.setdefault(str(cid), []).append(p)

    rows = []
    for coach_id, name in entries:
        coach_plans = by_coach.get(str(coach_id), [])
        trainee_ids = set()
        active = diet = training = steroid = 0
        in_progress = 0
        for p in coach_plans:
            tid = getattr(p, "trainee", None)
            if tid:
                trainee_ids.add(tid)
            if getattr(p, "status", "") == "active":
                active += 1
            ptype = getattr(p, "type", "") or ""
            if ptype == "diet":
                diet += 1
            elif ptype == "training":
                training += 1
            elif ptype == "steroid":
                steroid += 1
            if getattr(p, "id", None) in progress_plan_ids:
                in_progress += 1
        rows.append(
            {
                "id": coach_id,
                "name": name,
                "trainee_count": len(trainee_ids),
                "plan_count": len(coach_plans),
                "active_plans": active,
                "in_progress": in_progress,
                "diet_count": diet,
                "training_count": training,
                "steroid_count": steroid,
            }
        )
    return rows


def get_owner_dashboard_stats(pb, tenant_id: str, timeframe: str = "all"):
    # Validate timeframe against allowlist
    if timeframe not in ALLOWED_TIMEFRAMES:
        timeframe = "all"
    # Base filter ensures we only get this specific owner's data
    base_filter = f'tenant="{pb_escape(tenant_id)}"{_time_filter(timeframe)}'

    # One bounded full-list query per collection instead of five count round-trips.
    trainees, plans = pmap(
        lambda spec: _fetch_list(pb, *spec),
        [
            ("trainees", base_filter, "id,status"),
            ("plans", base_filter, "id,type"),
        ],
    )
    return _summarize_owner(trainees, plans)


def _coach_stats_single(pb, tenant_id: str, coach_id: str, coach_name: str, timeframe: str = "all"):
    """Compute stats for one coach."""
    timeframe = timeframe if timeframe in ALLOWED_TIMEFRAMES else "all"
    base = f'tenant="{pb_escape(tenant_id)}"'
    plans, progress = pmap(
        lambda spec: _fetch_list(pb, *spec),
        [
            (
                "plans",
                f'{base} && coach="{pb_escape(coach_id)}"{_time_filter(timeframe)}',
                "id,coach,trainee,status,type",
            ),
            ("plan_progress", base, "id,plan"),
        ],
    )
    return _summarize_coach_rows([(coach_id, coach_name)], plans, _progress_plan_ids(progress))[0]


def get_coach_stats(
    pb,
    tenant_id: str,
    coach_id: str = None,
    owner_id: str = None,
    timeframe: str = "all",
    coach_obj=None,
):
    """Per-coach aggregated stats for owner dashboard.

    If coach_id is given, returns only that coach's stats (single-item list).
    If owner_id is given, includes owner's stats even if not a coach.
    Otherwise returns all coaches' stats.
    timeframe filters plans by creation date.
    """
    # Single coach mode
    if coach_id:
        coach = None
        if coach_obj is not None and str(getattr(coach_obj, "id", "")) == str(coach_id):
            coach = coach_obj
        if coach is None:
            try:
                coach = pb.collection("users").get_one(pb_escape(coach_id))
            except Exception as e:
                logger.warning(
                    "get_coach_stats.coach_fetch_failed", coach_id=coach_id, error=str(e)
                )
                return []
        # Verify coach belongs to tenant if role is coach
        rec_tenant = getattr(coach, "tenant", None)
        if rec_tenant and str(rec_tenant) != str(tenant_id):
            logger.warning("get_coach_stats.tenant_mismatch", coach_id=coach_id, tenant=tenant_id)
            return []
        return [_coach_stats_single(pb, tenant_id, coach_id, _coach_name(coach), timeframe)]

    # Multi-coach mode: fetch plans, progress, coaches (and owner) concurrently.
    timeframe = timeframe if timeframe in ALLOWED_TIMEFRAMES else "all"
    base_filter = f'tenant="{pb_escape(tenant_id)}"{_time_filter(timeframe)}'
    tenant_filter = f'tenant="{pb_escape(tenant_id)}"'

    def fetch_owner():
        if not owner_id:
            return None
        try:
            owner_rec = pb.collection("users").get_one(pb_escape(owner_id))
            rec_tenant = getattr(owner_rec, "tenant", None)
            if rec_tenant and str(rec_tenant) != str(tenant_id):
                logger.warning("get_coach_stats.owner_tenant_mismatch", owner_id=owner_id)
                return None
            return owner_rec
        except Exception as e:
            logger.warning("get_coach_stats.owner_fetch_failed", owner_id=owner_id, error=str(e))
            return None

    tasks = [
        lambda: _fetch_list(pb, "plans", base_filter, "id,coach,trainee,status,type"),
        lambda: _fetch_list(pb, "plan_progress", tenant_filter, "id,plan"),
        lambda: list_coaches(pb, tenant_id, per_page=200),
    ]
    if owner_id:
        tasks.append(fetch_owner)
    results = pmap(lambda fn: fn(), tasks)
    plans, progress, coaches = results[0], results[1], results[2]
    owner_rec = results[3] if owner_id and len(results) > 3 else None

    raw = getattr(coaches, "items", coaches)
    coach_list = list(raw) if raw else []
    logger.info("get_coach_stats.coaches_fetched", count=len(coach_list))

    entries = []
    seen = set()
    for coach in coach_list:
        cid = getattr(coach, "id", None)
        if cid and cid not in seen:
            seen.add(cid)
            entries.append((cid, _coach_name(coach)))
    if owner_id and owner_id not in seen and owner_rec is not None:
        entries.append((owner_id, _coach_name(owner_rec)))

    return _summarize_coach_rows(entries, plans, _progress_plan_ids(progress))


def get_dashboard_bundle(pb, tenant_id: str, user, timeframe: str = "all"):
    """Owner/coach dashboard stats in one concurrent fetch wave.

    Returns ``(stats, coach_stats)`` using a single plans query for both.
    """
    timeframe = timeframe if timeframe in ALLOWED_TIMEFRAMES else "all"
    base_filter = f'tenant="{pb_escape(tenant_id)}"{_time_filter(timeframe)}'
    tenant_filter = f'tenant="{pb_escape(tenant_id)}"'
    is_coach = getattr(user, "role", None) == "coach"

    tasks = [
        lambda: _fetch_list(pb, "trainees", base_filter, "id,status"),
        lambda: _fetch_list(pb, "plans", base_filter, "id,coach,trainee,status,type"),
        lambda: _fetch_list(pb, "plan_progress", tenant_filter, "id,plan"),
    ]
    if not is_coach:
        owner_id = getattr(user, "id", None)
        user_filter = f'{tenant_filter} && (role="coach"'
        if owner_id:
            user_filter += f' || id="{pb_escape(owner_id)}"'
        user_filter += ")"
        tasks.append(
            lambda: _fetch_list(
                pb,
                "users",
                user_filter,
                "id,first_name,last_name,email,role,tenant",
                sort="-created",
            )
        )

    results = pmap(lambda fn: fn(), tasks)
    trainees, plans, progress = results[0], results[1], results[2]
    progress_ids = _progress_plan_ids(progress)
    stats = _summarize_owner(trainees, plans)

    if is_coach:
        entries = [(getattr(user, "id", None), _coach_name(user))]
    else:
        entries = []
        seen = set()
        owner_id = getattr(user, "id", None)
        owner_pending = None
        for record in results[3] if len(results) > 3 else []:
            cid = getattr(record, "id", None)
            if not cid:
                continue
            role = getattr(record, "role", None)
            if role == "coach":
                if cid not in seen:
                    seen.add(cid)
                    entries.append((cid, _coach_name(record)))
            elif owner_id and str(cid) == str(owner_id):
                owner_pending = record
        if owner_id and owner_id not in seen and owner_pending is not None:
            entries.append((owner_id, _coach_name(owner_pending)))

    return stats, _summarize_coach_rows(entries, plans, progress_ids)
