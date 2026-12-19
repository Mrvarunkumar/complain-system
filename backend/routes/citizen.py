from flask import Blueprint, jsonify

from models import Complaint, STATUS_RESOLVED, STATUS_CLOSED, STATUS_IN_PROGRESS
from utils.decorators import login_required

citizen_bp = Blueprint("citizen", __name__, url_prefix="/api/citizen")


@citizen_bp.get("/dashboard")
@login_required
def dashboard(current_user):
    base = Complaint.query.filter_by(user_id=current_user.id)
    total = base.count()
    resolved = base.filter(Complaint.status.in_([STATUS_RESOLVED, STATUS_CLOSED])).count()
    in_progress = base.filter_by(status=STATUS_IN_PROGRESS).count()
    pending = total - resolved - in_progress

    recent = base.order_by(Complaint.created_at.desc()).limit(5).all()

    return jsonify(
        {
            "success": True,
            "stats": {
                "total_complaints": total,
                "pending_complaints": max(pending, 0),
                "in_progress": in_progress,
                "resolved_complaints": resolved,
            },
            "recent_complaints": [c.to_dict() for c in recent],
        }
    )
