from flask import Blueprint, request, jsonify

from utils.decorators import login_required
from services.ai_service import classify_complaint, model_status

ai_bp = Blueprint("ai", __name__, url_prefix="/api/ai")


@ai_bp.post("/classify")
@login_required
def classify(current_user):
    """Live preview used by the complaint submission form -- lets the
    citizen see the predicted category/priority suggestion before they
    submit. The same classification runs again server-side on submit."""
    data = request.get_json(silent=True) or {}
    title = (data.get("title") or "").strip()
    description = (data.get("description") or "").strip()
    if not title and not description:
        return jsonify({"success": False, "message": "title or description is required"}), 400

    result = classify_complaint(f"{title} {description}")
    return jsonify({"success": True, "prediction": result})


@ai_bp.get("/model-status")
@login_required
def status(current_user):
    return jsonify({"success": True, "status": model_status()})
