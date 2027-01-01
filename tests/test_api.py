import os, tempfile
os.environ.setdefault("DIMWEIGHT_DB", os.path.join(tempfile.mkdtemp(prefix="dw-api-"), "test.db"))

from fastapi.testclient import TestClient

from dimweight.api import app

client = TestClient(app)


def test_seed_and_overview():
    seed = client.post("/api/seed").json()
    assert seed["shipments"] > 100
    data = client.get("/api/overview").json()
    assert data["totals"]["findings"] > 0
    assert data["totals"]["firm"] > 0
    assert data["by_rule"]


def test_finding_to_claim_flow():
    findings = client.get("/api/findings").json()["findings"]
    target = findings[0]
    created = client.post(f"/api/findings/{target['id']}/claim").json()
    assert created["id"]
    detail = client.get(f"/api/claims/{created['id']}").json()
    assert detail["carrier"]
    marked = client.post(f"/api/claims/{created['id']}/mark", json={"action": "filed"}).json()
    assert marked["action"] == "filed"
