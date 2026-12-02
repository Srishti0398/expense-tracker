import os
import tempfile
import uuid

# Use a throwaway database so tests never touch your real expenses.db.
# This must be set BEFORE importing main.
os.environ["DB_PATH"] = os.path.join(tempfile.mkdtemp(), "test.db")

from fastapi.testclient import TestClient  # noqa: E402

from main import app  # noqa: E402

client = TestClient(app)

EXPENSE = {"title": "Lunch", "amount": 250, "category": "Food", "date": "2026-11-05"}


def make_user():
    """Register a brand-new user and return (username, auth headers)."""
    username = "user_" + uuid.uuid4().hex[:8]
    password = "secret123"
    client.post("/register", json={"username": username, "password": password})
    r = client.post("/login", data={"username": username, "password": password})
    return username, {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_register_and_duplicate_username():
    name = "dup_" + uuid.uuid4().hex[:8]
    body = {"username": name, "password": "secret123"}
    assert client.post("/register", json=body).status_code == 201
    assert client.post("/register", json=body).status_code == 409


def test_login_with_wrong_password_fails():
    name, _ = make_user()
    r = client.post("/login", data={"username": name, "password": "wrong-password"})
    assert r.status_code == 401


def test_expenses_require_a_token():
    assert client.get("/expenses").status_code == 401
    assert client.post("/expenses", json=EXPENSE).status_code == 401


def test_add_and_list_expense():
    _, h = make_user()
    r = client.post("/expenses", json=EXPENSE, headers=h)
    assert r.status_code == 201
    listed = client.get("/expenses", headers=h).json()
    assert len(listed) == 1
    assert listed[0]["title"] == "Lunch"
    assert listed[0]["amount"] == 250


def test_update_and_delete_expense():
    _, h = make_user()
    expense_id = client.post("/expenses", json=EXPENSE, headers=h).json()["id"]

    updated = {**EXPENSE, "amount": 300}
    r = client.put(f"/expenses/{expense_id}", json=updated, headers=h)
    assert r.status_code == 200
    assert r.json()["amount"] == 300

    assert client.delete(f"/expenses/{expense_id}", headers=h).status_code == 204
    assert client.get("/expenses", headers=h).json() == []


def test_user_cannot_edit_or_delete_another_users_expense():
    _, headers_a = make_user()
    _, headers_b = make_user()
    expense_id = client.post("/expenses", json=EXPENSE, headers=headers_a).json()["id"]

    hacked = {**EXPENSE, "amount": 1}
    assert client.put(f"/expenses/{expense_id}", json=hacked, headers=headers_b).status_code == 404
    assert client.delete(f"/expenses/{expense_id}", headers=headers_b).status_code == 404

    # User A's expense is untouched, and user B can't see it either.
    assert client.get("/expenses", headers=headers_a).json()[0]["amount"] == 250
    assert client.get("/expenses", headers=headers_b).json() == []


def test_negative_amount_is_rejected():
    _, h = make_user()
    bad = {**EXPENSE, "amount": -5}
    assert client.post("/expenses", json=bad, headers=h).status_code == 422


def test_monthly_summary_totals_and_month_filter():
    _, h = make_user()
    client.post("/expenses", json={**EXPENSE, "amount": 250}, headers=h)
    client.post("/expenses", json={**EXPENSE, "amount": 100}, headers=h)
    client.post("/expenses", json={**EXPENSE, "category": "Transport", "amount": 50}, headers=h)
    # An October expense must not count toward November.
    client.post("/expenses", json={**EXPENSE, "date": "2026-10-20", "amount": 999}, headers=h)

    r = client.get("/summary?month=2026-11", headers=h)
    assert r.status_code == 200
    data = r.json()
    assert data["total"] == 400
    assert data["by_category"][0]["category"] == "Food"
    assert data["by_category"][0]["total"] == 350