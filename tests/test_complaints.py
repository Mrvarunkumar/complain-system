def _submit_complaint(client, headers, **overrides):
    payload = {
        "title": "Pothole on Main Street",
        "description": "There is a deep pothole on my street that damaged my car",
        "address": "Main Street near City Park",
        "priority": "High",
    }
    payload.update(overrides)
    return client.post("/api/complaints", headers=headers, json=payload)


def test_create_complaint_requires_location_or_address(client, citizen_headers):
    resp = client.post(
        "/api/complaints",
        headers=citizen_headers,
        json={"title": "Test", "description": "Some description here"},
    )
    assert resp.status_code == 400


def test_create_complaint_success_generates_tracking_number(client, citizen_headers):
    resp = _submit_complaint(client, citizen_headers)
    assert resp.status_code == 201
    data = resp.get_json()
    assert data["complaint"]["complaint_number"].startswith("SCM-")
    assert data["complaint"]["status"] in ("Submitted", "Assigned")
    assert "sla_deadline" in data["complaint"]


def test_citizen_can_only_see_own_complaints(client, citizen_headers, other_citizen_headers):
    resp = _submit_complaint(client, citizen_headers)
    complaint_id = resp.get_json()["complaint"]["id"]

    mine = client.get("/api/complaints", headers=citizen_headers)
    assert mine.get_json()["total"] == 1

    other_list = client.get("/api/complaints", headers=other_citizen_headers)
    assert other_list.get_json()["total"] == 0

    forbidden = client.get(f"/api/complaints/{complaint_id}", headers=other_citizen_headers)
    assert forbidden.status_code == 403


def test_public_tracking_does_not_require_auth(client, citizen_headers):
    resp = _submit_complaint(client, citizen_headers)
    number = resp.get_json()["complaint"]["complaint_number"]

    track = client.get(f"/api/complaints/track/{number}")
    assert track.status_code == 200
    body = track.get_json()["complaint"]
    # Must not leak the citizen's identity or contact details.
    assert "citizen_name" not in body
    assert "email" not in body


def test_public_tracking_unknown_number_returns_404(client):
    resp = client.get("/api/complaints/track/SCM-00000000-XXXX")
    assert resp.status_code == 404


def test_staff_cannot_update_another_departments_complaint(
    client, citizen_headers, admin_headers, roads_department, sanitation_department, staff_headers_factory
):
    resp = _submit_complaint(client, citizen_headers)
    complaint_id = resp.get_json()["complaint"]["id"]
    client.post(
        f"/api/complaints/{complaint_id}/assign",
        headers=admin_headers,
        json={"department_id": roads_department, "final_category": "Road Damage"},
    )

    wrong_dept_staff = staff_headers_factory(sanitation_department, email="wrong@example.com")
    resp = client.patch(
        f"/api/complaints/{complaint_id}/status",
        headers=wrong_dept_staff,
        json={"status": "Acknowledged", "remarks": "trying to touch it"},
    )
    assert resp.status_code == 403


def test_invalid_status_transition_rejected(
    client, citizen_headers, admin_headers, roads_department, staff_headers_factory
):
    resp = _submit_complaint(client, citizen_headers)
    complaint_id = resp.get_json()["complaint"]["id"]
    client.post(
        f"/api/complaints/{complaint_id}/assign",
        headers=admin_headers,
        json={"department_id": roads_department, "final_category": "Road Damage"},
    )
    staff = staff_headers_factory(roads_department)

    # Cannot jump straight from "Assigned" to "Resolved".
    resp = client.patch(
        f"/api/complaints/{complaint_id}/status",
        headers=staff,
        json={"status": "Resolved", "remarks": "skip ahead"},
    )
    assert resp.status_code == 400


def test_resolve_requires_remarks_and_evidence(
    client, citizen_headers, admin_headers, roads_department, staff_headers_factory
):
    resp = _submit_complaint(client, citizen_headers)
    complaint_id = resp.get_json()["complaint"]["id"]
    client.post(
        f"/api/complaints/{complaint_id}/assign",
        headers=admin_headers,
        json={"department_id": roads_department, "final_category": "Road Damage"},
    )
    staff = staff_headers_factory(roads_department)
    client.patch(
        f"/api/complaints/{complaint_id}/status",
        headers=staff,
        json={"status": "Acknowledged", "remarks": "on it"},
    )
    client.patch(
        f"/api/complaints/{complaint_id}/status",
        headers=staff,
        json={"status": "In Progress", "remarks": "team dispatched"},
    )

    missing_remarks = client.patch(
        f"/api/complaints/{complaint_id}/status",
        headers=staff,
        json={"status": "Resolved", "remarks": ""},
    )
    assert missing_remarks.status_code == 400

    with_evidence = client.patch(
        f"/api/complaints/{complaint_id}/status",
        headers=staff,
        json={
            "status": "Resolved",
            "remarks": "Pothole filled",
            "resolution_image_url": "/uploads/resolutions/example.jpg",
        },
    )
    assert with_evidence.status_code == 200
    assert with_evidence.get_json()["complaint"]["status"] == "Resolved"


def test_feedback_only_allowed_after_resolution(client, citizen_headers):
    resp = _submit_complaint(client, citizen_headers)
    complaint_id = resp.get_json()["complaint"]["id"]
    feedback = client.post(
        f"/api/complaints/{complaint_id}/feedback",
        headers=citizen_headers,
        json={"rating": 5, "comments": "Great"},
    )
    assert feedback.status_code == 400


def test_feedback_rejects_out_of_range_rating(
    client, citizen_headers, admin_headers, roads_department, staff_headers_factory
):
    resp = _submit_complaint(client, citizen_headers)
    complaint_id = resp.get_json()["complaint"]["id"]
    client.post(
        f"/api/complaints/{complaint_id}/assign",
        headers=admin_headers,
        json={"department_id": roads_department, "final_category": "Road Damage"},
    )
    staff = staff_headers_factory(roads_department)
    client.patch(
        f"/api/complaints/{complaint_id}/status",
        headers=staff,
        json={"status": "Acknowledged", "remarks": "on it"},
    )
    client.patch(
        f"/api/complaints/{complaint_id}/status",
        headers=staff,
        json={"status": "In Progress", "remarks": "dispatched"},
    )
    client.patch(
        f"/api/complaints/{complaint_id}/status",
        headers=staff,
        json={"status": "Resolved", "remarks": "fixed", "resolution_image_url": "/x.jpg"},
    )

    bad_rating = client.post(
        f"/api/complaints/{complaint_id}/feedback", headers=citizen_headers, json={"rating": 9}
    )
    assert bad_rating.status_code == 400
