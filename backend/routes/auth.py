import secrets
from datetime import datetime, timedelta

from flask import Blueprint, request, jsonify, current_app
from flask_jwt_extended import (
    create_access_token,
    set_access_cookies,
    unset_jwt_cookies,
    get_jwt_identity,
)

from extensions import db, limiter
from models import User, ROLE_CITIZEN
from utils.validators import is_valid_email, is_valid_phone, is_strong_password, require_fields
from utils.decorators import login_required
from utils.helpers import log_action
from services.email_service import send_registration_email

auth_bp = Blueprint("auth", __name__, url_prefix="/api/auth")

# In-memory password-reset token store. A real production deployment
# should persist these (e.g. a password_resets table) so they survive a
# restart and can be rate-limited/audited; kept simple here since this
# endpoint has no real mail transport configured by default either.
_reset_tokens = {}


@auth_bp.post("/register")
@limiter.limit("10/hour")
def register():
    data = request.get_json(silent=True) or {}
    missing = require_fields(data, ["full_name", "email", "password", "confirm_password"])
    if missing:
        return jsonify({"success": False, "message": f"Missing fields: {', '.join(missing)}"}), 400

    email = data["email"].strip().lower()
    if not is_valid_email(email):
        return jsonify({"success": False, "message": "Invalid email address"}), 400
    if not is_valid_phone(data.get("phone")):
        return jsonify({"success": False, "message": "Invalid phone number"}), 400
    if data["password"] != data["confirm_password"]:
        return jsonify({"success": False, "message": "Passwords do not match"}), 400
    if not is_strong_password(data["password"]):
        return (
            jsonify(
                {
                    "success": False,
                    "message": "Password must be at least 8 characters and include a letter and a number",
                }
            ),
            400,
        )
    if not data.get("accept_terms", True):
        return jsonify({"success": False, "message": "You must accept the terms and conditions"}), 400

    if User.query.filter_by(email=email).first():
        return jsonify({"success": False, "message": "An account with this email already exists"}), 409

    user = User(
        full_name=data["full_name"].strip(),
        email=email,
        phone=(data.get("phone") or "").strip() or None,
        role=ROLE_CITIZEN,
    )
    user.set_password(data["password"])
    db.session.add(user)
    db.session.commit()

    log_action(user.id, "register", "user", user.id)
    email_sent = send_registration_email(user)

    return (
        jsonify(
            {
                "success": True,
                "message": "Registration successful. You can now log in.",
                "email_sent": email_sent,
                "user": user.to_dict(),
            }
        ),
        201,
    )


@auth_bp.post("/login")
@limiter.limit("10/minute")
def login():
    data = request.get_json(silent=True) or {}
    missing = require_fields(data, ["email", "password"])
    if missing:
        return jsonify({"success": False, "message": "Email and password are required"}), 400

    email = data["email"].strip().lower()
    user = User.query.filter_by(email=email).first()

    # Deliberately generic error message -- never reveal whether the
    # email exists or the password was wrong.
    if not user or not user.check_password(data["password"]):
        return jsonify({"success": False, "message": "Invalid email or password"}), 401
    if not user.is_active:
        return jsonify({"success": False, "message": "This account has been deactivated"}), 403

    additional_claims = {"role": user.role}
    access_token = create_access_token(identity=str(user.id), additional_claims=additional_claims)

    resp = jsonify({"success": True, "user": user.to_dict(), "access_token": access_token})
    set_access_cookies(resp, access_token)
    log_action(user.id, "login", "user", user.id)
    return resp, 200


@auth_bp.post("/logout")
def logout():
    resp = jsonify({"success": True, "message": "Logged out"})
    unset_jwt_cookies(resp)
    return resp, 200


@auth_bp.get("/me")
@login_required
def me(current_user):
    return jsonify({"success": True, "user": current_user.to_dict()})


@auth_bp.post("/forgot-password")
@limiter.limit("5/hour")
def forgot_password():
    data = request.get_json(silent=True) or {}
    email = (data.get("email") or "").strip().lower()
    user = User.query.filter_by(email=email).first()
    # Always respond the same way whether or not the account exists,
    # so this endpoint cannot be used to enumerate registered emails.
    if user:
        token = secrets.token_urlsafe(32)
        _reset_tokens[token] = {"user_id": user.id, "expires": datetime.utcnow() + timedelta(hours=1)}
        current_app.logger.info("Password reset token for %s: %s (dev only)", email, token)
    return jsonify(
        {
            "success": True,
            "message": "If an account exists for that email, a reset link has been generated.",
        }
    )


@auth_bp.post("/reset-password")
def reset_password():
    data = request.get_json(silent=True) or {}
    token = data.get("token")
    new_password = data.get("password")
    entry = _reset_tokens.get(token)
    if not entry or entry["expires"] < datetime.utcnow():
        return jsonify({"success": False, "message": "Invalid or expired reset token"}), 400
    if not is_strong_password(new_password):
        return jsonify({"success": False, "message": "Password does not meet requirements"}), 400

    user = db.session.get(User, entry["user_id"])
    if not user:
        return jsonify({"success": False, "message": "Invalid or expired reset token"}), 400

    user.set_password(new_password)
    db.session.commit()
    del _reset_tokens[token]
    log_action(user.id, "reset_password", "user", user.id)
    return jsonify({"success": True, "message": "Password has been reset. Please log in."})
