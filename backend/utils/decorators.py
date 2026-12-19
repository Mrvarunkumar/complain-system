from functools import wraps
from flask import jsonify
from flask_jwt_extended import verify_jwt_in_request, get_jwt, get_jwt_identity

from extensions import db
from models import User


def roles_required(*allowed_roles):
    """
    Require a valid JWT AND that the user's role is one of allowed_roles.
    Role is read from the JWT claims (set at login), never trusted from
    the request body or query string, so the frontend cannot spoof it.
    """

    def decorator(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            verify_jwt_in_request()
            claims = get_jwt()
            role = claims.get("role")
            if allowed_roles and role not in allowed_roles:
                return jsonify({"success": False, "message": "Forbidden: insufficient role"}), 403

            user = db.session.get(User, int(get_jwt_identity()))
            if user is None or not user.is_active:
                return jsonify({"success": False, "message": "Account inactive or not found"}), 403
            return fn(*args, **kwargs, current_user=user)

        return wrapper

    return decorator


def login_required(fn):
    """Any authenticated, active user -- role-agnostic."""

    @wraps(fn)
    def wrapper(*args, **kwargs):
        verify_jwt_in_request()
        user = db.session.get(User, int(get_jwt_identity()))
        if user is None or not user.is_active:
            return jsonify({"success": False, "message": "Account inactive or not found"}), 403
        return fn(*args, **kwargs, current_user=user)

    return wrapper
