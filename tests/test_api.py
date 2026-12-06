"""Tests automatisés de l'API source TelcoPulse (Phase 1)."""

from fastapi.testclient import TestClient

from source_api.main import API_KEY, app

client = TestClient(app)
HEADERS = {"X-API-Key": API_KEY}


def test_auth_required() -> None:
    res = client.get("/plans")
    assert res.status_code in (401, 422)


def test_determinism_same_date() -> None:
    r1 = client.get("/usage", params={"date": "2026-12-01", "page_size": 100}, headers=HEADERS)
    r2 = client.get("/usage", params={"date": "2026-12-01", "page_size": 100}, headers=HEADERS)
    assert r1.status_code == 200
    assert r1.json() == r2.json()


def test_customers_evolve_between_dates() -> None:
    c1 = client.get(
        "/customers", params={"as_of": "2026-12-01", "page_size": 2000}, headers=HEADERS
    ).json()["items"]
    c15 = client.get(
        "/customers", params={"as_of": "2026-12-15", "page_size": 2000}, headers=HEADERS
    ).json()["items"]
    diffs = [
        a for a, b in zip(c1, c15) if a["plan_code"] != b["plan_code"] or a["status"] != b["status"]
    ]
    assert len(diffs) > 0


def test_churned_customers_excluded_from_usage() -> None:
    customers = client.get(
        "/customers", params={"as_of": "2026-12-15", "page_size": 2000}, headers=HEADERS
    ).json()["items"]
    churned_ids = {c["customer_id"] for c in customers if c["status"] == "churned"}
    assert len(churned_ids) > 0

    usage = client.get(
        "/usage", params={"date": "2026-12-15", "page_size": 2000}, headers=HEADERS
    ).json()["items"]
    usage_ids = {u["customer_id"] for u in usage}
    assert churned_ids.isdisjoint(usage_ids)


def test_pagination_no_data_loss() -> None:
    all_plans = client.get(
        "/plans", params={"page": 1, "page_size": 100}, headers=HEADERS
    ).json()["items"]
    p1 = client.get("/plans", params={"page": 1, "page_size": 3}, headers=HEADERS).json()
    p2 = client.get("/plans", params={"page": 2, "page_size": 3}, headers=HEADERS).json()
    assert len(p1["items"]) + len(p2["items"]) == len(all_plans)