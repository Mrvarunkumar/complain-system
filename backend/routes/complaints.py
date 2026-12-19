from datetime import datetime

from flask import Blueprint, request, jsonify, current_app

from extensions import db, limiter
from models import (
    Complaint,
    Department,
    ComplaintHistory,
    StaffAssignment,
    Feedback,
    Notification,
    User,
    ROLE_ADMIN,
    ROLE_STAFF,
    VALID_TRANSITIONS,
    ALL_STATUSES,
    PRIORITIES,
    STATUS_SUBMITTED,
    STATUS_ASSIGNED,
    STATUS_RESOLVED,
)
from utils.decorators import login_required, roles_required
from utils.validators import require_fields
from utils.helpers import generate_complaint_number, log_action, paginate_query
from services.ai_service import classify_complaint
from services.sla_service import compute_sla_deadline
from services.upload_service import save_complaint_image, UploadError
from services.email_service import (
    send_complaint_submitted_email,
    send_department_assigned_email,
    send_status_update_email,
    send_resolution_email,
)

complaints_bp = Blueprint("complaints", __name__, url_prefix="/api")


def _notify(user_id, complaint, title, message):
    db.session.add(
        Notification(user_id=user_id, complaint_id=complaint.id, title=title, message=message)
    )


@complaints_bp.post("/complaints")
@login_required
@limiter.limit("30/hour")
def create_complaint(current_user):
    # Supports both JSON and multipart/form-data (the latter when a photo
    # is attached, since file uploads cannot travel inside a JSON body).
    if request.content_type and "multipart/form-data" in request.content_type:
        data = request.form
        image_file = request.files.get("image")
    else:
        data = request.get_json(silent=True) or {}
        image_file = None

    missing = require_fields(data, ["title", "description"])
    if missing:
        return jsonify({"success": False, "message": f"Missing fields: {', '.join(missing)}"}), 400

    if not data.get("address") and not (data.get("latitude") and data.get("longitude")):
        return (
            jsonify(
                {
                    "success": False,
                    "message": "Provide a GPS location or an address/landmark for the complaint",
                }
            ),
            400,
        )

    priority = data.get("priority") or "Medium"
    if priority not in PRIORITIES:
        priority = "Medium"

    # --- AI classification (citizens cannot pick a department directly) ---
    prediction = classify_complaint(f"{data['title']} {data['description']}")

    department = None
    if not prediction["needs_review"] and prediction["department_name"]:
        department = Department.query.filter_by(
            department_name=prediction["department_name"], is_active=True
        ).first()

    image_url = None
    if image_file is not None:
        try:
            image_url = save_complaint_image(image_file, subfolder="complaints")
        except UploadError as exc:
            return jsonify({"success": False, "message": str(exc)}), 400

    # Generate a unique complaint number, retrying on the rare collision.
    for _ in range(5):
        number = generate_complaint_number()
        if not Complaint.query.filter_by(complaint_number=number).first():
            break
    else:
        return jsonify({"success": False, "message": "Could not generate a complaint number, try again"}), 500

    complaint = Complaint(
        complaint_number=number,
        user_id=current_user.id,
        title=data["title"].strip(),
        description=data["description"].strip(),
        predicted_category=prediction["category"],
        final_category=None if prediction["needs_review"] else prediction["category"],
        prediction_confidence=prediction["confidence"],
        priority=priority,
        department_id=department.id if department else None,
        latitude=float(data["latitude"]) if data.get("latitude") else None,
        longitude=float(data["longitude"]) if data.get("longitude") else None,
        address=data.get("address"),
        image_url=image_url,
        status=STATUS_ASSIGNED if department else STATUS_SUBMITTED,
    )

    category_for_sla = complaint.final_category or "Other Civic Issues"
    complaint.sla_deadline = compute_sla_deadline(category_for_sla, priority, datetime.utcnow())

    db.session.add(complaint)
    db.session.flush()  # get complaint.id before writing history/assignment rows

    db.session.add(
        ComplaintHistory(
            complaint_id=complaint.id,
            updated_by=current_user.id,
            old_status=None,
            new_status=complaint.status,
            remarks="Complaint submitted by citizen.",
        )
    )
    if department:
        db.session.add(
            StaffAssignment(
                complaint_id=complaint.id,
                staff_id=None,
                department_id=department.id,
                assigned_by=current_user.id,
            )
        )

    _notify(
        current_user.id,
        complaint,
        "Complaint submitted",
        f"Your complaint {complaint.complaint_number} has been recorded.",
    )
    db.session.commit()

    log_action(current_user.id, "create_complaint", "complaint", complaint.id)
    email_sent = send_complaint_submitted_email(current_user, complaint)
    if department:
        send_department_assigned_email(current_user, complaint)

    return (
        jsonify(
            {
                "success": True,
                "message": "Complaint submitted successfully",
                "complaint": complaint.to_dict(detailed=True),
                "ai_prediction": prediction,
                "email_sent": email_sent,
            }
        ),
        201,
    )


@complaints_bp.get("/complaints")
@login_required
def list_complaints(current_user):
    """
    Citizens: only their own complaints.
    Staff: only complaints in their department.
    Admins: all complaints, with optional filters.
    """
    query = Complaint.query

    if current_user.role == "citizen":
        query = query.filter_by(user_id=current_user.id)
    elif current_user.role == ROLE_STAFF:
        if not current_user.department_id:
            return jsonify({"success": True, "complaints": [], "total": 0, "page": 1, "pages": 0})
        query = query.filter_by(department_id=current_user.department_id)
    elif current_user.role != ROLE_ADMIN:
        return jsonify({"success": False, "message": "Forbidden"}), 403

    status = request.args.get("status")
    category = request.args.get("category")
    department_id = request.args.get("department_id", type=int)
    priority = request.args.get("priority")
    search = request.args.get("search")
    date_from = request.args.get("date_from")
    date_to = request.args.get("date_to")

    if status:
        query = query.filter(Complaint.status == status)
    if category:
        query = query.filter(
            (Complaint.final_category == category) | (Complaint.predicted_category == category)
        )
    if department_id and current_user.role == ROLE_ADMIN:
        query = query.filter(Complaint.department_id == department_id)
    if priority:
        query = query.filter(Complaint.priority == priority)
    if search:
        like = f"%{search}%"
        query = query.filter(
            (Complaint.title.ilike(like)) | (Complaint.complaint_number.ilike(like))
        )
    if date_from:
        query = query.filter(Complaint.created_at >= date_from)
    if date_to:
        query = query.filter(Complaint.created_at <= date_to)

    query = query.order_by(Complaint.created_at.desc())

    page = request.args.get("page", 1, type=int)
    per_page = request.args.get("per_page", 10, type=int)
    pagination = paginate_query(query, page, per_page)

    return jsonify(
        {
            "success": True,
            "complaints": [c.to_dict() for c in pagination.items],
            "total": pagination.total,
            "page": pagination.page,
            "pages": pagination.pages,
        }
    )


def _can_view_complaint(user, complaint) -> bool:
    if user.role == ROLE_ADMIN:
        return True
    if user.role == "citizen":
        return complaint.user_id == user.id
    if user.role == ROLE_STAFF:
        return (
            user.department_id is not None and complaint.department_id == user.department_id
        )
    return False


@complaints_bp.get("/complaints/<int:complaint_id>")
@login_required
def get_complaint(current_user, complaint_id):
    complaint = Complaint.query.get_or_404(complaint_id)
    if not _can_view_complaint(current_user, complaint):
        return jsonify({"success": False, "message": "Forbidden"}), 403
    return jsonify({"success": True, "complaint": complaint.to_dict(detailed=True)})


@complaints_bp.get("/public/stats")
def public_stats():
    """Public, non-sensitive aggregate counts for the marketing homepage.
    No per-complaint or per-citizen data is ever exposed here."""
    total = Complaint.query.count()
    resolved = Complaint.query.filter(
        Complaint.status.in_([STATUS_RESOLVED, "Closed"])
    ).count()
    departments = Department.query.filter_by(is_active=True).count()
    within_sla = Complaint.query.filter(
        Complaint.status.in_([STATUS_RESOLVED, "Closed"]), Complaint.resolved_at.isnot(None)
    ).all()
    on_time = sum(1 for c in within_sla if c.sla_deadline and c.resolved_at <= c.sla_deadline)
    sla_pct = round((on_time / len(within_sla)) * 100) if within_sla else None

    return jsonify(
        {
            "success": True,
            "stats": {
                "total_complaints": total,
                "resolved_complaints": resolved,
                "departments": departments,
                "sla_percentage": sla_pct,
            },
        }
    )


@complaints_bp.get("/complaints/track/<string:complaint_number>")
def track_complaint(complaint_number):
    """Public endpoint: no auth required, but only non-sensitive fields
    are ever returned (see Complaint.to_public_dict)."""
    complaint = Complaint.query.filter_by(complaint_number=complaint_number.strip().upper()).first()
    if not complaint:
        return jsonify({"success": False, "message": "No complaint found with that tracking number"}), 404
    return jsonify({"success": True, "complaint": complaint.to_public_dict()})


@complaints_bp.patch("/complaints/<int:complaint_id>/status")
@roles_required(ROLE_ADMIN, ROLE_STAFF)
def update_status(current_user, complaint_id):
    complaint = Complaint.query.get_or_404(complaint_id)
    if current_user.role == ROLE_STAFF and complaint.department_id != current_user.department_id:
        return jsonify({"success": False, "message": "Forbidden: not your department's complaint"}), 403

    if request.content_type and "multipart/form-data" in request.content_type:
        data = request.form
    else:
        data = request.get_json(silent=True) or {}
    new_status = data.get("status")
    remarks = (data.get("remarks") or "").strip()

    if new_status not in ALL_STATUSES:
        return jsonify({"success": False, "message": "Invalid status value"}), 400

    allowed_next = VALID_TRANSITIONS.get(complaint.status, set())
    if new_status not in allowed_next:
        return (
            jsonify(
                {
                    "success": False,
                    "message": f"Cannot move complaint from '{complaint.status}' to '{new_status}'",
                }
            ),
            400,
        )

    if new_status == STATUS_RESOLVED:
        if not remarks:
            return jsonify({"success": False, "message": "Resolution remarks are required"}), 400
        resolution_image = request.files.get("resolution_image") if request.files else None
        if resolution_image:
            try:
                complaint.resolution_image_url = save_complaint_image(
                    resolution_image, subfolder="resolutions"
                )
            except UploadError as exc:
                return jsonify({"success": False, "message": str(exc)}), 400
        elif not complaint.resolution_image_url and not data.get("resolution_image_url"):
            return (
                jsonify(
                    {"success": False, "message": "Resolution evidence (a photo) is required"}
                ),
                400,
            )
        complaint.resolution_remarks = remarks
        complaint.resolved_at = datetime.utcnow()

    old_status = complaint.status
    complaint.status = new_status
    db.session.add(
        ComplaintHistory(
            complaint_id=complaint.id,
            updated_by=current_user.id,
            old_status=old_status,
            new_status=new_status,
            remarks=remarks or None,
        )
    )
    _notify(
        complaint.user_id,
        complaint,
        f"Complaint {complaint.complaint_number} updated",
        f"Status changed to {new_status}.",
    )
    db.session.commit()

    log_action(current_user.id, "update_status", "complaint", complaint.id)
    if new_status == STATUS_RESOLVED:
        send_resolution_email(complaint.citizen, complaint)
    else:
        send_status_update_email(complaint.citizen, complaint)

    return jsonify({"success": True, "complaint": complaint.to_dict(detailed=True)})


@complaints_bp.post("/complaints/<int:complaint_id>/assign")
@roles_required(ROLE_ADMIN)
def assign_complaint(current_user, complaint_id):
    complaint = Complaint.query.get_or_404(complaint_id)
    data = request.get_json(silent=True) or {}
    department_id = data.get("department_id")
    staff_id = data.get("staff_id")

    department = db.session.get(Department, department_id) if department_id else None
    if department_id and not department:
        return jsonify({"success": False, "message": "Department not found"}), 404

    staff = None
    if staff_id:
        staff = User.query.filter_by(id=staff_id, role=ROLE_STAFF).first()
        if not staff:
            return jsonify({"success": False, "message": "Staff member not found"}), 404
        if department and staff.department_id != department.id:
            return jsonify({"success": False, "message": "Staff member does not belong to that department"}), 400

    old_status = complaint.status
    complaint.department_id = department.id if department else complaint.department_id
    complaint.assigned_staff_id = staff.id if staff else complaint.assigned_staff_id
    if complaint.final_category is None and data.get("final_category"):
        complaint.final_category = data["final_category"]
    if complaint.status in (STATUS_SUBMITTED, "Categorized"):
        complaint.status = STATUS_ASSIGNED

    db.session.add(
        StaffAssignment(
            complaint_id=complaint.id,
            staff_id=staff.id if staff else None,
            department_id=complaint.department_id,
            assigned_by=current_user.id,
        )
    )
    db.session.add(
        ComplaintHistory(
            complaint_id=complaint.id,
            updated_by=current_user.id,
            old_status=old_status,
            new_status=complaint.status,
            remarks=f"Reassigned to {department.department_name if department else 'same department'}"
            + (f", staff: {staff.full_name}" if staff else ""),
        )
    )
    _notify(
        complaint.user_id,
        complaint,
        f"Complaint {complaint.complaint_number} assigned",
        f"Assigned to {department.department_name if department else 'your existing department'}.",
    )
    db.session.commit()

    log_action(current_user.id, "assign_complaint", "complaint", complaint.id)
    send_department_assigned_email(complaint.citizen, complaint)

    return jsonify({"success": True, "complaint": complaint.to_dict(detailed=True)})


@complaints_bp.post("/complaints/<int:complaint_id>/feedback")
@login_required
def submit_feedback(current_user, complaint_id):
    complaint = Complaint.query.get_or_404(complaint_id)
    if complaint.user_id != current_user.id:
        return jsonify({"success": False, "message": "Forbidden"}), 403
    if complaint.status not in (STATUS_RESOLVED, "Closed"):
        return jsonify({"success": False, "message": "Feedback is only accepted after resolution"}), 400
    if complaint.feedback:
        return jsonify({"success": False, "message": "Feedback already submitted"}), 409

    data = request.get_json(silent=True) or {}
    rating = data.get("rating")
    if not isinstance(rating, int) or not (1 <= rating <= 5):
        return jsonify({"success": False, "message": "Rating must be an integer from 1 to 5"}), 400

    feedback = Feedback(
        complaint_id=complaint.id,
        user_id=current_user.id,
        rating=rating,
        comments=(data.get("comments") or "").strip() or None,
    )
    db.session.add(feedback)
    db.session.commit()
    log_action(current_user.id, "submit_feedback", "complaint", complaint.id)

    return jsonify({"success": True, "feedback": feedback.to_dict()}), 201
