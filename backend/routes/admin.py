import csv
import io
from datetime import datetime, timedelta

from flask import Blueprint, request, jsonify, Response
from sqlalchemy import func

from extensions import db
from models import (
    Complaint,
    Department,
    User,
    Feedback,
    SLAConfiguration,
    ROLE_ADMIN,
    ROLE_STAFF,
    ROLE_CITIZEN,
    STATUS_RESOLVED,
    STATUS_CLOSED,
    STATUS_IN_PROGRESS,
)
from utils.decorators import roles_required
from utils.validators import is_valid_email, require_fields, is_strong_password
from utils.helpers import log_action, paginate_query

admin_bp = Blueprint("admin", __name__, url_prefix="/api/admin")


# ---------------------------------------------------------------- dashboard
@admin_bp.get("/dashboard")
@roles_required(ROLE_ADMIN)
def dashboard(current_user):
    today_start = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)

    total = Complaint.query.count()
    today = Complaint.query.filter(Complaint.created_at >= today_start).count()
    resolved = Complaint.query.filter(
        Complaint.status.in_([STATUS_RESOLVED, STATUS_CLOSED])
    ).count()
    in_progress = Complaint.query.filter_by(status=STATUS_IN_PROGRESS).count()
    pending = total - resolved - in_progress
    overdue = sum(1 for c in Complaint.query.all() if c.is_overdue)

    return jsonify(
        {
            "success": True,
            "stats": {
                "total_complaints": total,
                "today_complaints": today,
                "pending_complaints": max(pending, 0),
                "in_progress": in_progress,
                "resolved_complaints": resolved,
                "overdue_complaints": overdue,
                "total_citizens": User.query.filter_by(role=ROLE_CITIZEN).count(),
                "total_departments": Department.query.filter_by(is_active=True).count(),
            },
        }
    )


@admin_bp.get("/analytics")
@roles_required(ROLE_ADMIN)
def analytics(current_user):
    by_category = (
        db.session.query(
            func.coalesce(Complaint.final_category, Complaint.predicted_category, "Uncategorized"),
            func.count(Complaint.id),
        )
        .group_by(func.coalesce(Complaint.final_category, Complaint.predicted_category, "Uncategorized"))
        .all()
    )
    by_department = (
        db.session.query(Department.department_name, func.count(Complaint.id))
        .outerjoin(Complaint, Complaint.department_id == Department.id)
        .group_by(Department.department_name)
        .all()
    )
    by_priority = (
        db.session.query(Complaint.priority, func.count(Complaint.id)).group_by(Complaint.priority).all()
    )
    by_status = (
        db.session.query(Complaint.status, func.count(Complaint.id)).group_by(Complaint.status).all()
    )

    # Monthly trend for the last 6 months
    six_months_ago = datetime.utcnow() - timedelta(days=180)
    if db.engine.name == "sqlite":
        month_expr = func.strftime("%Y-%m", Complaint.created_at)
    else:
        month_expr = func.to_char(Complaint.created_at, "YYYY-MM")
    monthly_raw = (
        db.session.query(month_expr.label("month"), func.count(Complaint.id))
        .filter(Complaint.created_at >= six_months_ago)
        .group_by(month_expr)
        .order_by(month_expr)
        .all()
    )

    avg_rating = db.session.query(func.avg(Feedback.rating)).scalar()

    return jsonify(
        {
            "success": True,
            "by_category": [{"label": c or "Uncategorized", "count": n} for c, n in by_category],
            "by_department": [{"label": d or "Unassigned", "count": n} for d, n in by_department],
            "by_priority": [{"label": p, "count": n} for p, n in by_priority],
            "by_status": [{"label": s, "count": n} for s, n in by_status],
            "monthly_trend": [{"month": m, "count": n} for m, n in monthly_raw],
            "average_rating": round(avg_rating, 2) if avg_rating else None,
        }
    )


# --------------------------------------------------------------- users
@admin_bp.get("/users")
@roles_required(ROLE_ADMIN)
def list_users(current_user):
    role = request.args.get("role")
    query = User.query.filter_by(role=role) if role else User.query
    query = query.order_by(User.created_at.desc())
    page = request.args.get("page", 1, type=int)
    per_page = request.args.get("per_page", 20, type=int)
    pagination = paginate_query(query, page, per_page)
    return jsonify(
        {
            "success": True,
            "users": [u.to_dict() for u in pagination.items],
            "total": pagination.total,
            "page": pagination.page,
            "pages": pagination.pages,
        }
    )


@admin_bp.patch("/users/<int:user_id>/status")
@roles_required(ROLE_ADMIN)
def set_user_active(current_user, user_id):
    user = User.query.get_or_404(user_id)
    data = request.get_json(silent=True) or {}
    user.is_active = bool(data.get("is_active", True))
    db.session.commit()
    log_action(current_user.id, "set_user_active", "user", user.id)
    return jsonify({"success": True, "user": user.to_dict()})


# --------------------------------------------------------------- departments
@admin_bp.get("/departments")
@roles_required(ROLE_ADMIN, ROLE_STAFF)
def list_departments(current_user):
    departments = Department.query.order_by(Department.department_name).all()
    with_stats = request.args.get("with_stats") == "true"
    return jsonify({"success": True, "departments": [d.to_dict(with_stats=with_stats) for d in departments]})


@admin_bp.post("/departments")
@roles_required(ROLE_ADMIN)
def create_department(current_user):
    data = request.get_json(silent=True) or {}
    missing = require_fields(data, ["department_name"])
    if missing:
        return jsonify({"success": False, "message": "Department name is required"}), 400
    if Department.query.filter_by(department_name=data["department_name"].strip()).first():
        return jsonify({"success": False, "message": "A department with this name already exists"}), 409

    dept = Department(
        department_name=data["department_name"].strip(),
        description=data.get("description"),
        email=data.get("email"),
    )
    db.session.add(dept)
    db.session.commit()
    log_action(current_user.id, "create_department", "department", dept.id)
    return jsonify({"success": True, "department": dept.to_dict()}), 201


@admin_bp.patch("/departments/<int:department_id>")
@roles_required(ROLE_ADMIN)
def update_department(current_user, department_id):
    dept = Department.query.get_or_404(department_id)
    data = request.get_json(silent=True) or {}
    for field in ("department_name", "description", "email"):
        if field in data:
            setattr(dept, field, data[field])
    if "is_active" in data:
        dept.is_active = bool(data["is_active"])
    db.session.commit()
    log_action(current_user.id, "update_department", "department", dept.id)
    return jsonify({"success": True, "department": dept.to_dict()})


# --------------------------------------------------------------- staff
@admin_bp.get("/staff")
@roles_required(ROLE_ADMIN)
def list_staff(current_user):
    query = User.query.filter_by(role=ROLE_STAFF).order_by(User.full_name)
    department_id = request.args.get("department_id", type=int)
    if department_id:
        query = query.filter_by(department_id=department_id)
    staff = query.all()

    results = []
    for s in staff:
        d = s.to_dict()
        total = s.assigned_complaints.count()
        resolved = s.assigned_complaints.filter(
            Complaint.status.in_([STATUS_RESOLVED, STATUS_CLOSED])
        ).count()
        d["performance"] = {"assigned": total, "resolved": resolved}
        results.append(d)
    return jsonify({"success": True, "staff": results})


@admin_bp.post("/staff")
@roles_required(ROLE_ADMIN)
def create_staff(current_user):
    data = request.get_json(silent=True) or {}
    missing = require_fields(data, ["full_name", "email", "password", "department_id"])
    if missing:
        return jsonify({"success": False, "message": f"Missing fields: {', '.join(missing)}"}), 400

    email = data["email"].strip().lower()
    if not is_valid_email(email):
        return jsonify({"success": False, "message": "Invalid email address"}), 400
    if User.query.filter_by(email=email).first():
        return jsonify({"success": False, "message": "An account with this email already exists"}), 409
    if not is_strong_password(data["password"]):
        return jsonify({"success": False, "message": "Password must be 8+ characters with a letter and a number"}), 400

    department = db.session.get(Department, data["department_id"])
    if not department:
        return jsonify({"success": False, "message": "Department not found"}), 404

    staff = User(
        full_name=data["full_name"].strip(),
        email=email,
        phone=data.get("phone"),
        role=ROLE_STAFF,
        department_id=department.id,
    )
    staff.set_password(data["password"])
    db.session.add(staff)
    db.session.commit()
    log_action(current_user.id, "create_staff", "user", staff.id)
    return jsonify({"success": True, "user": staff.to_dict()}), 201


@admin_bp.patch("/staff/<int:staff_id>")
@roles_required(ROLE_ADMIN)
def update_staff(current_user, staff_id):
    staff = User.query.filter_by(id=staff_id, role=ROLE_STAFF).first_or_404()
    data = request.get_json(silent=True) or {}
    for field in ("full_name", "phone"):
        if field in data:
            setattr(staff, field, data[field])
    if "department_id" in data:
        if db.session.get(Department, data["department_id"]) is None:
            return jsonify({"success": False, "message": "Department not found"}), 404
        staff.department_id = data["department_id"]
    if "is_active" in data:
        staff.is_active = bool(data["is_active"])
    db.session.commit()
    log_action(current_user.id, "update_staff", "user", staff.id)
    return jsonify({"success": True, "user": staff.to_dict()})


# --------------------------------------------------------------- SLA config
@admin_bp.get("/sla-config")
@roles_required(ROLE_ADMIN)
def list_sla_config(current_user):
    configs = SLAConfiguration.query.order_by(SLAConfiguration.category, SLAConfiguration.priority).all()
    return jsonify({"success": True, "sla_configurations": [c.to_dict() for c in configs]})


@admin_bp.post("/sla-config")
@roles_required(ROLE_ADMIN)
def upsert_sla_config(current_user):
    data = request.get_json(silent=True) or {}
    missing = require_fields(data, ["category", "priority", "resolution_hours"])
    if missing:
        return jsonify({"success": False, "message": "category, priority and resolution_hours are required"}), 400

    config = SLAConfiguration.query.filter_by(
        category=data["category"], priority=data["priority"]
    ).first()
    if config is None:
        config = SLAConfiguration(category=data["category"], priority=data["priority"])
        db.session.add(config)
    config.resolution_hours = int(data["resolution_hours"])
    config.is_active = bool(data.get("is_active", True))
    db.session.commit()
    log_action(current_user.id, "upsert_sla_config", "sla_configuration", config.id)
    return jsonify({"success": True, "sla_configuration": config.to_dict()})


# --------------------------------------------------------------- reports
@admin_bp.get("/reports")
@roles_required(ROLE_ADMIN)
def reports(current_user):
    report_type = request.args.get("type", "summary")
    date_from = request.args.get("date_from")
    date_to = request.args.get("date_to")

    query = Complaint.query
    if date_from:
        query = query.filter(Complaint.created_at >= date_from)
    if date_to:
        query = query.filter(Complaint.created_at <= date_to)

    complaints = query.all()
    overdue = [c for c in complaints if c.is_overdue]

    if report_type == "overdue":
        data = [c.to_dict() for c in overdue]
    elif report_type == "resolution":
        resolved = [c for c in complaints if c.status in (STATUS_RESOLVED, STATUS_CLOSED)]
        data = [c.to_dict() for c in resolved]
    else:
        data = [c.to_dict() for c in complaints]

    if request.args.get("format") == "csv":
        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(
            ["Complaint Number", "Title", "Category", "Department", "Priority", "Status", "Created At", "Overdue"]
        )
        rows = overdue if report_type == "overdue" else complaints
        for c in rows:
            writer.writerow(
                [
                    c.complaint_number,
                    c.title,
                    c.final_category or c.predicted_category or "",
                    c.department.department_name if c.department else "",
                    c.priority,
                    c.status,
                    c.created_at.isoformat(),
                    c.is_overdue,
                ]
            )
        return Response(
            output.getvalue(),
            mimetype="text/csv",
            headers={"Content-Disposition": f"attachment; filename={report_type}_report.csv"},
        )

    return jsonify({"success": True, "report_type": report_type, "count": len(data), "data": data})
