
import re
import sys

import pytest

from fastapi.testclient import TestClient
from backend import auth, security_mail


BASE_URL = "http://127.0.0.1:8001"
PASSWORD = "FinTrack-Test-Password-2026"
NEW_PASSWORD = "FinTrack-New-Password-2026"


# =====================================
# ISOLATED TEST ENVIRONMENT
# =====================================

@pytest.fixture(scope="module")
def test_app(tmp_path_factory):

    with pytest.MonkeyPatch.context() as patch:

        private = tmp_path_factory.mktemp("fintrack")

        patch.setenv("FINTRACK_DEV_MAIL", "1")

        patch.setattr(auth, "PRIVATE", private)
        patch.setattr(auth, "ACCOUNTS", private / "accounts.db")
        patch.setattr(auth, "USERS", private / "users")

        patch.setattr(
            security_mail,
            "OUTBOX",
            private / "outbox"
        )

        assert "backend.main" not in sys.modules, \
            "Application imported before test isolation"

        from backend.main import app

        yield app

        sys.modules.pop("backend.main", None)


@pytest.fixture
def client(test_app):

    auth._attempts.clear()

    with TestClient(
        test_app,
        base_url=BASE_URL,
        headers={"Origin": BASE_URL}
    ) as client:

        yield client


# =====================================
# HELPER FUNCTIONS
# =====================================

def register(client, email):

    response = client.post("/api/auth/register", json={
        "email": email,
        "password": PASSWORD,
        "password_confirmation": PASSWORD
    })

    assert response.status_code == 201


def get_token(email, purpose="verify"):

    for file in security_mail.OUTBOX.glob(f"{purpose}-*.txt"):

        content = file.read_text()

        if content.startswith(f"To: {email}\n"):

            match = re.search(
                r"Your FinTrack token:\n(\S+)",
                content
            )

            if match:
                return match.group(1)

    pytest.fail("Email token not found")


def login(client, email, password=PASSWORD):

    return client.post("/api/auth/login", json={
        "email": email,
        "password": password
    })


def create_account(client, email):

    register(client, email)

    token = get_token(email)

    response = client.post("/api/auth/verify", json={
        "email": email,
        "password": PASSWORD,
        "token": token
    })

    assert response.status_code == 200
    assert login(client, email).status_code == 200
    assert client.get("/api/auth/me").status_code == 200


# =====================================
# AUTHENTICATION TESTS
# =====================================

def test_unauthorized_access(client):

    assert client.get("/api/transactions").status_code == 401


def test_password_mismatch(client):

    response = client.post("/api/auth/register", json={
        "email": "mismatch@example.test",
        "password": PASSWORD,
        "password_confirmation": NEW_PASSWORD
    })

    assert response.status_code == 400


def test_invalid_email(client):

    response = client.post("/api/auth/register", json={
        "email": "invalid-email",
        "password": PASSWORD,
        "password_confirmation": PASSWORD
    })

    assert response.status_code == 400


def test_short_password(client):

    response = client.post("/api/auth/register", json={
        "email": "short@example.test",
        "password": "123",
        "password_confirmation": "123"
    })

    assert response.status_code == 400


def test_email_verification_required(client):

    email = "unverified@example.test"

    register(client, email)

    response = login(client, email)

    assert response.status_code == 200
    assert response.json()["verification_required"] is True

    assert client.get("/api/transactions").status_code == 401


def test_login_logout(client):

    email = "login@example.test"

    create_account(client, email)

    response = client.get("/api/auth/me")

    assert response.status_code == 200
    assert response.json()["email"] == email

    assert client.post("/api/auth/logout").status_code == 200
    assert client.get("/api/auth/me").status_code == 401

    assert login(client, email, "wrong-password").status_code == 401


def test_cross_origin_request(client):

    response = client.post(
        "/api/auth/register",
        headers={"Origin": "https://example.org"},
        json={
            "email": "csrf@example.test",
            "password": PASSWORD,
            "password_confirmation": PASSWORD
        }
    )

    assert response.status_code == 403


# =====================================
# FINANCIAL DATA ISOLATION
# =====================================

def test_transaction_isolation(client):

    create_account(client, "first@example.test")

    response = client.get("/api/categories")
    assert response.status_code == 200

    categories = response.json()

    category = next(
        item for item in categories
        if item["type"] == "expense"
    )

    response = client.post("/api/transactions", json={
        "category_id": category["category_id"],
        "description": "Private test transaction",
        "amount_cents": 5000,
        "transaction_date": "2026-12-09"
    })

    assert response.status_code == 201

    transactions = client.get("/api/transactions").json()

    assert any(
        t["description"] == "Private test transaction"
        for t in transactions
    )

    assert client.post("/api/auth/logout").status_code == 200

    create_account(client, "second@example.test")

    transactions = client.get("/api/transactions").json()

    assert not any(
        t["description"] == "Private test transaction"
        for t in transactions
    )


# =====================================
# PASSWORD RECOVERY
# =====================================

def test_password_reset(client):

    email = "recovery@example.test"

    create_account(client, email)

    response = client.post("/api/auth/forgot-password", json={
        "email": email
    })

    assert response.status_code == 200

    token = get_token(email, "reset")

    payload = {
        "email": email,
        "token": token,
        "password": NEW_PASSWORD,
        "password_confirmation": NEW_PASSWORD
    }

    response = client.post(
        "/api/auth/reset-password",
        json=payload
    )

    assert response.status_code == 200
    assert client.get("/api/auth/me").status_code == 401

    # Old password must fail
    assert login(client, email).status_code == 401

    # New password must work
    assert login(client, email, NEW_PASSWORD).status_code == 200

    # Recovery token must not be reusable
    response = client.post(
        "/api/auth/reset-password",
        json=payload
    )

    assert response.status_code == 400


# =====================================
# EXCEL EXPORT
# =====================================

def test_excel_export(client):

    create_account(client, "export@example.test")

    response = client.get("/api/export/excel")

    assert response.status_code == 200

    assert "spreadsheetml" in response.headers["content-type"]

    # XLSX files are ZIP-based.
    assert response.content.startswith(b"PK")
