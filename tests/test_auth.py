def test_register_success(client):
    resp = client.post(
        "/api/auth/register",
        json={
            "full_name": "Asha Rao",
            "email": "asha@example.com",
            "password": "Passw0rd!",
            "confirm_password": "Passw0rd!",
            "phone": "9876543210",
        },
    )
    assert resp.status_code == 201
    data = resp.get_json()
    assert data["success"] is True
    assert data["user"]["role"] == "citizen"


def test_register_rejects_mismatched_passwords(client):
    resp = client.post(
        "/api/auth/register",
        json={
            "full_name": "Asha Rao",
            "email": "asha2@example.com",
            "password": "Passw0rd!",
            "confirm_password": "Different1!",
        },
    )
    assert resp.status_code == 400


def test_register_rejects_weak_password(client):
    resp = client.post(
        "/api/auth/register",
        json={
            "full_name": "Asha Rao",
            "email": "asha3@example.com",
            "password": "weak",
            "confirm_password": "weak",
        },
    )
    assert resp.status_code == 400


def test_duplicate_registration_rejected(client):
    payload = {
        "full_name": "Asha Rao",
        "email": "dupe@example.com",
        "password": "Passw0rd!",
        "confirm_password": "Passw0rd!",
    }
    first = client.post("/api/auth/register", json=payload)
    second = client.post("/api/auth/register", json=payload)
    assert first.status_code == 201
    assert second.status_code == 409


def test_login_with_wrong_password_fails(client):
    client.post(
        "/api/auth/register",
        json={
            "full_name": "Asha Rao",
            "email": "login_test@example.com",
            "password": "Passw0rd!",
            "confirm_password": "Passw0rd!",
        },
    )
    resp = client.post(
        "/api/auth/login", json={"email": "login_test@example.com", "password": "WrongPass1"}
    )
    assert resp.status_code == 401


def test_login_success_returns_token(client):
    client.post(
        "/api/auth/register",
        json={
            "full_name": "Asha Rao",
            "email": "login_ok@example.com",
            "password": "Passw0rd!",
            "confirm_password": "Passw0rd!",
        },
    )
    resp = client.post(
        "/api/auth/login", json={"email": "login_ok@example.com", "password": "Passw0rd!"}
    )
    assert resp.status_code == 200
    assert "access_token" in resp.get_json()


def test_me_requires_authentication(client):
    resp = client.get("/api/auth/me")
    assert resp.status_code == 401


def test_me_returns_current_user(client, citizen_headers):
    resp = client.get("/api/auth/me", headers=citizen_headers)
    assert resp.status_code == 200
    assert resp.get_json()["user"]["email"] == "citizen@example.com"


def test_unauthenticated_access_to_protected_endpoint_rejected(client):
    resp = client.get("/api/admin/dashboard")
    assert resp.status_code == 401


def test_forgot_password_does_not_reveal_account_existence(client):
    resp_known = client.post("/api/auth/forgot-password", json={"email": "citizen@example.com"})
    resp_unknown = client.post("/api/auth/forgot-password", json={"email": "nobody@example.com"})
    assert resp_known.status_code == 200
    assert resp_unknown.status_code == 200
    assert resp_known.get_json()["message"] == resp_unknown.get_json()["message"]
