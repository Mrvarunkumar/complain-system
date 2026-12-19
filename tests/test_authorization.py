def test_citizen_cannot_access_admin_dashboard(client, citizen_headers):
    resp = client.get("/api/admin/dashboard", headers=citizen_headers)
    assert resp.status_code == 403


def test_staff_cannot_access_admin_dashboard(client, roads_department, staff_headers_factory):
    staff = staff_headers_factory(roads_department)
    resp = client.get("/api/admin/dashboard", headers=staff)
    assert resp.status_code == 403


def test_admin_can_access_admin_dashboard(client, admin_headers):
    resp = client.get("/api/admin/dashboard", headers=admin_headers)
    assert resp.status_code == 200
    stats = resp.get_json()["stats"]
    assert "total_complaints" in stats
    assert "total_departments" in stats


def test_admin_can_create_and_update_department(client, admin_headers):
    resp = client.post(
        "/api/admin/departments",
        headers=admin_headers,
        json={"department_name": "Parks Department", "description": "Handles public parks"},
    )
    assert resp.status_code == 201
    dept_id = resp.get_json()["department"]["id"]

    duplicate = client.post(
        "/api/admin/departments",
        headers=admin_headers,
        json={"department_name": "Parks Department"},
    )
    assert duplicate.status_code == 409

    update = client.patch(
        f"/api/admin/departments/{dept_id}", headers=admin_headers, json={"is_active": False}
    )
    assert update.status_code == 200
    assert update.get_json()["department"]["is_active"] is False


def test_citizen_cannot_create_department(client, citizen_headers):
    resp = client.post(
        "/api/admin/departments", headers=citizen_headers, json={"department_name": "Hack Department"}
    )
    assert resp.status_code == 403


def test_admin_can_create_staff_account(client, admin_headers, roads_department):
    resp = client.post(
        "/api/admin/staff",
        headers=admin_headers,
        json={
            "full_name": "New Staff",
            "email": "newstaff@example.com",
            "password": "StaffPass1",
            "department_id": roads_department,
        },
    )
    assert resp.status_code == 201
    assert resp.get_json()["user"]["role"] == "staff"


def test_staff_sees_only_their_department_complaints(
    client, citizen_headers, admin_headers, roads_department, sanitation_department, staff_headers_factory
):
    # One complaint assigned to Roads, one to Sanitation.
    r1 = client.post(
        "/api/complaints",
        headers=citizen_headers,
        json={
            "title": "Pothole",
            "description": "Big pothole on the road",
            "address": "Street 1",
        },
    )
    r2 = client.post(
        "/api/complaints",
        headers=citizen_headers,
        json={
            "title": "Garbage pile",
            "description": "Garbage has piled up near the market",
            "address": "Street 2",
        },
    )
    c1, c2 = r1.get_json()["complaint"]["id"], r2.get_json()["complaint"]["id"]

    client.post(
        f"/api/complaints/{c1}/assign",
        headers=admin_headers,
        json={"department_id": roads_department, "final_category": "Road Damage"},
    )
    client.post(
        f"/api/complaints/{c2}/assign",
        headers=admin_headers,
        json={"department_id": sanitation_department, "final_category": "Garbage Accumulation"},
    )

    roads_staff = staff_headers_factory(roads_department, email="roads@example.com")
    resp = client.get("/api/department/complaints", headers=roads_staff)
    ids = [c["id"] for c in resp.get_json()["complaints"]]
    assert c1 in ids
    assert c2 not in ids


def test_staff_without_department_sees_empty_dashboard(client, app):
    from extensions import db
    from models import User, ROLE_STAFF

    with app.app_context():
        staff = User(full_name="Unassigned Staff", email="unassigned@example.com", role=ROLE_STAFF)
        staff.set_password("StaffPass1")
        db.session.add(staff)
        db.session.commit()

    resp = client.post(
        "/api/auth/login", json={"email": "unassigned@example.com", "password": "StaffPass1"}
    )
    headers = {"Authorization": f"Bearer {resp.get_json()['access_token']}"}
    dashboard = client.get("/api/department/dashboard", headers=headers)
    assert dashboard.status_code == 200
    assert dashboard.get_json()["stats"]["assigned_complaints"] == 0


def test_deactivated_account_cannot_log_in(client, app):
    from extensions import db
    from models import User, ROLE_CITIZEN

    with app.app_context():
        user = User(full_name="Deactivated User", email="deactivated@example.com", role=ROLE_CITIZEN, is_active=False)
        user.set_password("Passw0rd!")
        db.session.add(user)
        db.session.commit()

    resp = client.post(
        "/api/auth/login", json={"email": "deactivated@example.com", "password": "Passw0rd!"}
    )
    assert resp.status_code == 403
