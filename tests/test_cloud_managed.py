from types import SimpleNamespace

from fastapi.testclient import TestClient

from app.services import cloud


class _Result:
    def __init__(self, total):
        self.total_items = total


class _Collection:
    def __init__(self, total):
        self.total = total
        self.filters = []

    def get_list(self, page, per_page, query_params=None):
        self.filters.append((query_params or {}).get("filter", ""))
        return _Result(self.total)


class _PB:
    def __init__(self, trainees=0, coaches=0):
        self._collections = {
            "trainees": _Collection(trainees),
            "users": _Collection(coaches),
        }

    def collection(self, name):
        return self._collections[name]


def _tenant(status="active", plan_id="starter"):
    return SimpleNamespace(id="tenant1", status=status, plan_id=plan_id)


def test_self_hosted_is_always_allowed(monkeypatch):
    monkeypatch.setattr(cloud, "MANAGED_CLOUD", False)
    assert cloud.tenant_access(_tenant(status="suspended")) == "ok"
    assert cloud.tenant_limits(_tenant(plan_id="starter")) is None
    assert cloud.limit_error(_PB(trainees=999), _tenant(), "trainees") is None


def test_managed_tenant_status_mapping(monkeypatch):
    monkeypatch.setattr(cloud, "MANAGED_CLOUD", True)
    assert cloud.tenant_access(_tenant("active")) == "ok"
    assert cloud.tenant_access(_tenant("provisioning")) == "provisioning"
    assert cloud.tenant_access(_tenant("past_due")) == "past_due"
    assert cloud.tenant_access(_tenant("suspended")) == "suspended"
    assert cloud.tenant_access(_tenant("cancelled")) == "cancelled"


def test_plan_limits(monkeypatch):
    monkeypatch.setattr(cloud, "MANAGED_CLOUD", True)
    assert cloud.tenant_limits(_tenant(plan_id="starter")) == {"trainees": 50, "coaches": 1}
    assert cloud.tenant_limits(_tenant(plan_id="pro")) == {"trainees": 200, "coaches": 5}
    assert cloud.tenant_limits(_tenant(plan_id="elite")) == {"trainees": None, "coaches": None}


def test_limit_error_blocks_and_counts(monkeypatch):
    monkeypatch.setattr(cloud, "MANAGED_CLOUD", True)
    tenant = _tenant(plan_id="starter")
    pb = _PB(trainees=50, coaches=0)
    message = cloud.limit_error(pb, tenant, "trainees")
    assert message and "50 active trainees" in message
    assert 'tenant="tenant1"' in pb.collection("trainees").filters[0]
    assert 'status="active"' in pb.collection("trainees").filters[0]

    pb = _PB(trainees=0, coaches=1)
    message = cloud.limit_error(pb, tenant, "coaches")
    assert message and "1 coach accounts" in message
    assert 'role="coach"' in pb.collection("users").filters[0]

    pb = _PB(trainees=49, coaches=0)
    assert cloud.limit_error(pb, tenant, "trainees") is None


def test_elite_has_no_limits(monkeypatch):
    monkeypatch.setattr(cloud, "MANAGED_CLOUD", True)
    assert (
        cloud.limit_error(_PB(trainees=10000, coaches=1000), _tenant(plan_id="elite"), "trainees")
        is None
    )
    assert (
        cloud.limit_error(_PB(trainees=10000, coaches=1000), _tenant(plan_id="elite"), "coaches")
        is None
    )


def _fake_tenant(status):
    return SimpleNamespace(
        id="tenant1",
        status=status,
        domain="northline.gyme.cloud",
        name="Northline Strength",
        logo=None,
        collection_id="tenants",
        plan_id="starter",
        created="2026-01-01 00:00:00",
        updated="2026-01-01 00:00:00",
    )


def test_middleware_blocks_suspended_tenant(monkeypatch):
    from app import middleware
    from app.main import app

    async def fake_lookup(host):
        return _fake_tenant("suspended")

    monkeypatch.setattr(middleware, "get_tenant_by_domain", fake_lookup)
    monkeypatch.setattr(cloud, "MANAGED_CLOUD", True)
    client = TestClient(app, base_url="https://northline.gyme.cloud")
    response = client.get("/dashboard", follow_redirects=False)
    assert response.status_code == 303
    assert response.headers["location"] == "/status"


def test_middleware_allows_past_due_grace_period(monkeypatch):
    from app import middleware
    from app.main import app

    async def fake_lookup(host):
        return _fake_tenant("past_due")

    monkeypatch.setattr(middleware, "get_tenant_by_domain", fake_lookup)
    monkeypatch.setattr(cloud, "MANAGED_CLOUD", True)
    client = TestClient(app, base_url="https://northline.gyme.cloud")
    response = client.get("/dashboard", follow_redirects=False)
    # Reaches the normal auth redirect, not the status page.
    assert response.status_code == 303
    assert response.headers["location"] == "/login"


def test_self_hosted_ignores_tenant_status(monkeypatch):
    from app import middleware
    from app.main import app

    async def fake_lookup(host):
        return _fake_tenant("suspended")

    monkeypatch.setattr(middleware, "get_tenant_by_domain", fake_lookup)
    monkeypatch.setattr(cloud, "MANAGED_CLOUD", False)
    client = TestClient(app, base_url="https://northline.gyme.cloud")
    response = client.get("/dashboard", follow_redirects=False)
    assert response.status_code == 303
    assert response.headers["location"] == "/login"


def test_unknown_host_shows_status_page(monkeypatch):
    from app import middleware
    from app.main import app

    async def fake_lookup(host):
        return None

    monkeypatch.setattr(middleware, "get_tenant_by_domain", fake_lookup)
    monkeypatch.setattr(cloud, "MANAGED_CLOUD", True)
    client = TestClient(app, base_url="https://unknown.gyme.cloud")
    response = client.get("/status")
    assert response.status_code == 404
    assert "Gym not found" in response.text


def test_suspended_host_status_page(monkeypatch):
    from app import middleware
    from app.main import app

    async def fake_lookup(host):
        return _fake_tenant("cancelled")

    monkeypatch.setattr(middleware, "get_tenant_by_domain", fake_lookup)
    monkeypatch.setattr(cloud, "MANAGED_CLOUD", True)
    client = TestClient(app, base_url="https://northline.gyme.cloud")
    response = client.get("/status")
    assert response.status_code == 403
    assert "Subscription cancelled" in response.text
