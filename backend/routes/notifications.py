from flask import Blueprint, request, jsonify

from extensions import db
from models import Notification
from utils.decorators import login_required

notifications_bp = Blueprint("notifications", __name__, url_prefix="/api/notifications")


@notifications_bp.get("")
@login_required
def list_notifications(current_user):
    unread_only = request.args.get("unread_only") == "true"
    query = Notification.query.filter_by(user_id=current_user.id)
    if unread_only:
        query = query.filter_by(is_read=False)
    query = query.order_by(Notification.created_at.desc()).limit(50)
    notifications = query.all()
    unread_count = Notification.query.filter_by(user_id=current_user.id, is_read=False).count()
    return jsonify(
        {
            "success": True,
            "notifications": [n.to_dict() for n in notifications],
            "unread_count": unread_count,
        }
    )


@notifications_bp.patch("/<int:notification_id>/read")
@login_required
def mark_read(current_user, notification_id):
    notification = Notification.query.filter_by(
        id=notification_id, user_id=current_user.id
    ).first_or_404()
    notification.is_read = True
    db.session.commit()
    return jsonify({"success": True, "notification": notification.to_dict()})
