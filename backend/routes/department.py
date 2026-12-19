from flask import Blueprint, request, jsonify

from models import Complaint, ROLE_STAFF, STATUS_RESOLVED, STATUS_CLOSED, STATUS_IN_PROGRESS
from utils.decorators import roles_required
from utils.helpers import paginate_query

department_bp = Blueprint("department", __name__, url_prefix="/api/department")


@department_bp.get("/dashboard")
@roles_required(ROLE_STAFF)
def dashboard(current_user):
    if not current_user.department_id:
        return jsonify(
            {
                "success": True,
                "stats": {
                    "assigned_complaints": 0,
                    "new_complaints": 0,
                    "in_progress": 0,
                    "resolved": 0,
                    "overdue": 0,
                },
                "message": "No department assigned to this staff account yet.",
            }
        )

    base = Complaint.query.filter_by(department_id=current_user.department_id)
    total = base.count()
    new_complaints = base.filter_by(status="Assigned").count()
    in_progress = base.filter_by(status=STATUS_IN_PROGRESS).count()
    resolved = base.filter(Complaint.status.in_([STATUS_RESOLVED, STATUS_CLOSED])).count()
    overdue = sum(1 for c in base.all() if c.is_overdue)

    return jsonify(
        {
            "success": True,
            "stats": {
                "assigned_complaints": total,
                "new_complaints": new_complaints,
                "in_progress": in_progress,
                "resolved": resolved,
                "overdue": overdue,
            },
        }
    )


@department_bp.get("/complaints")
@roles_required(ROLE_STAFF)
def complaints(current_user):
    if not current_user.department_id:
        return jsonify({"success": True, "complaints": [], "total": 0, "page": 1, "pages": 0})

    query = Complaint.query.filter_by(department_id=current_user.department_id)
    status = request.args.get("status")
    if status:
        query = query.filter_by(status=status)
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


@department_bp.get("/complaints/<int:complaint_id>")
@roles_required(ROLE_STAFF)
def complaint_detail(current_user, complaint_id):
    complaint = Complaint.query.get_or_404(complaint_id)
    if complaint.department_id != current_user.department_id:
        return jsonify({"success": False, "message": "Forbidden: not your department's complaint"}), 403
    return jsonify({"success": True, "complaint": complaint.to_dict(detailed=True)})
