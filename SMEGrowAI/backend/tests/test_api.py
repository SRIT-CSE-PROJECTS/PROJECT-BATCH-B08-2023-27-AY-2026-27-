import pytest
from app import create_app
from app.extensions import db

REC = {"month": "2025-01", "revenue": 1000, "expenses": 700, "customers": 50}


@pytest.fixture()
def client():
    app = create_app({"SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:", "TESTING": True,
                      "SECRET_KEY": "test", "JWT_SECRET_KEY": "test-secret-key-for-unit-tests-only-1234567890","GEMINI_API_KEY": None,})
    with app.app_context():
        db.create_all()
        yield app.test_client()
        db.drop_all()


def signup(client, email):
    r = client.post("/api/auth/signup", json={"email": email, "password": "StrongPass123",
                                              "business_name": email + " shop"})
    assert r.status_code == 201
    return {"Authorization": f"Bearer {r.json['access_token']}"}


def test_owner_cannot_see_or_change_another_owners_data(client):
    a, b = signup(client, "a@example.com"), signup(client, "b@example.com")
    rec_id = client.post("/api/records", json=REC, headers=a).json["id"]
    assert client.get("/api/records", headers=b).json == []
    assert client.put(f"/api/records/{rec_id}", json={"revenue": 1}, headers=b).status_code == 404
    assert client.delete(f"/api/records/{rec_id}", headers=b).status_code == 404
    assert client.get("/api/records", headers=a).json[0]["revenue"] == 1000


def test_validation(client):
    h = signup(client, "a@example.com")
    assert client.post("/api/records", json=REC, headers=h).status_code == 201
    assert client.post("/api/records", json=REC, headers=h).status_code == 409                  # duplicate month
    assert client.post("/api/records", json={**REC, "month": "2099-01"}, headers=h).status_code == 400
    assert client.post("/api/records", json={**REC, "month": "2025-02", "revenue": -5}, headers=h).status_code == 400
    assert client.post("/api/records", json={**REC, "month": "2025-02", "customers": 1.5}, headers=h).status_code == 400
    assert client.get("/api/records").status_code == 401                                          # no token


def test_analysis_modes(client):
    h = signup(client, "a@example.com")
    assert client.get("/api/analysis", headers=h).json["mode"] == "empty"
    for i in range(1, 9):
        client.post("/api/records", headers=h, json={"month": f"2025-{i:02d}", "revenue": 100000 + i * 900,
                                                     "expenses": 80000 + i * 500, "customers": 1500 + i * 10})
        if i == 3:
            assert client.get("/api/analysis", headers=h).json["mode"] == "basic"
    out = client.get("/api/analysis", headers=h).json
    assert out["mode"] == "personalised" and len(out["forecast"]) == 3
from app.services.report import numbers_ok


def add_months(client, h, n=8):
    for i in range(1, n + 1):
        client.post("/api/records", headers=h, json={"month": f"2025-{i:02d}", "revenue": 100000 + i * 900,
                                                     "expenses": 80000 + i * 500, "customers": 1500 + i * 10})


def test_number_guard():
    facts = '{"revenue": "105,143", "likelihood": "69%"}'
    assert numbers_ok("Revenue is 105,143 and the likelihood is 69%.", facts)
    assert not numbers_ok("Revenue will reach 250,000.", facts)


def test_reports(client):
    a, b = signup(client, "a@example.com"), signup(client, "b@example.com")
    assert client.post("/api/reports", headers=a).status_code == 400            # no data yet
    add_months(client, a)
    r = client.post("/api/reports", headers=a)
    assert r.status_code == 201 and r.json["source"] == "template" and "## Summary" in r.json["content"]
    assert client.post("/api/reports", headers=a).status_code == 429            # too soon
    assert client.get(f"/api/reports/{r.json['id']}", headers=b).status_code == 404   # isolation
    assert len(client.get("/api/reports", headers=a).json) == 1