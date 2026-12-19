"""
Email delivery service.

Wraps Flask-Mail. If MAIL_SERVER is not configured (the common case in
local development, since no real SMTP credentials are provided), sending
is skipped and send_email() returns False -- callers must not report a
notification as "sent" unless this returns True, per the project's
notification requirements.
"""

from flask import current_app
from flask_mail import Message

from extensions import mail


def is_email_configured() -> bool:
    return bool(current_app.config.get("MAIL_SERVER")) and not current_app.config.get(
        "MAIL_SUPPRESS_SEND"
    )


def send_email(to: str, subject: str, body: str) -> bool:
    if not is_email_configured():
        current_app.logger.info("Email suppressed (not configured): %s -> %s", subject, to)
        return False
    try:
        msg = Message(subject=subject, recipients=[to], body=body)
        mail.send(msg)
        return True
    except Exception as exc:  # noqa: BLE001
        current_app.logger.error("Failed to send email to %s: %s", to, exc)
        return False


# --- Templated helpers for the events the spec requires notifications for ---

def send_registration_email(user):
    return send_email(
        user.email,
        "Welcome to Smart Complaint Management System",
        f"Hi {user.full_name},\n\nYour citizen account has been created successfully.",
    )


def send_complaint_submitted_email(user, complaint):
    return send_email(
        user.email,
        f"Complaint {complaint.complaint_number} received",
        f"Hi {user.full_name},\n\nYour complaint \"{complaint.title}\" has been "
        f"recorded with tracking number {complaint.complaint_number}.",
    )


def send_department_assigned_email(user, complaint):
    dept = complaint.department.department_name if complaint.department else "a department"
    return send_email(
        user.email,
        f"Complaint {complaint.complaint_number} assigned",
        f"Hi {user.full_name},\n\nYour complaint has been assigned to {dept}.",
    )


def send_status_update_email(user, complaint):
    return send_email(
        user.email,
        f"Complaint {complaint.complaint_number} status: {complaint.status}",
        f"Hi {user.full_name},\n\nYour complaint status changed to: {complaint.status}.",
    )


def send_resolution_email(user, complaint):
    return send_email(
        user.email,
        f"Complaint {complaint.complaint_number} resolved",
        f"Hi {user.full_name},\n\nYour complaint has been marked resolved. "
        f"Please share feedback from your dashboard.",
    )


def send_sla_escalation_email(admin_email, complaint):
    return send_email(
        admin_email,
        f"SLA escalation: {complaint.complaint_number}",
        f"Complaint {complaint.complaint_number} ({complaint.title}) has passed its "
        f"SLA deadline and is still unresolved.",
    )
