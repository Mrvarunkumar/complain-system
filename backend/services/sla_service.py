"""
SLA deadline calculation and overdue monitoring.

compute_sla_deadline() is called synchronously when a complaint is
created/categorized. check_overdue_complaints() is meant to be run
periodically (see backend/scheduler.py) to send escalation emails --
it is intentionally idempotent-ish (re-running it just re-notifies,
callers running it as a cron/APScheduler job should space it out,
e.g. hourly).
"""

from datetime import datetime, timedelta

from extensions import db
from models import SLAConfiguration, Complaint, STATUS_RESOLVED, STATUS_CLOSED
from services.email_service import send_sla_escalation_email


def compute_sla_deadline(category: str, priority: str, created_at: datetime = None) -> datetime:
    created_at = created_at or datetime.utcnow()
    config = SLAConfiguration.query.filter_by(
        category=category, priority=priority, is_active=True
    ).first()
    if config:
        hours = config.resolution_hours
    else:
        # Fall back to the priority-only defaults from the spec if no
        # category-specific row has been configured yet.
        fallback = {"Critical": 24, "High": 48, "Medium": 120, "Low": 168}
        hours = fallback.get(priority, 120)
    return created_at + timedelta(hours=hours)


def get_overdue_complaints():
    now = datetime.utcnow()
    return Complaint.query.filter(
        Complaint.sla_deadline.isnot(None),
        Complaint.sla_deadline < now,
        ~Complaint.status.in_([STATUS_RESOLVED, STATUS_CLOSED]),
    ).all()


def get_approaching_deadline_complaints(within_hours: int = 12):
    now = datetime.utcnow()
    soon = now + timedelta(hours=within_hours)
    return Complaint.query.filter(
        Complaint.sla_deadline.isnot(None),
        Complaint.sla_deadline >= now,
        Complaint.sla_deadline <= soon,
        ~Complaint.status.in_([STATUS_RESOLVED, STATUS_CLOSED]),
    ).all()


def run_sla_escalation_sweep(admin_email: str) -> int:
    """Send one escalation email per currently-overdue complaint. Returns
    the count of emails that were actually sent successfully."""
    overdue = get_overdue_complaints()
    sent = 0
    for complaint in overdue:
        if send_sla_escalation_email(admin_email, complaint):
            sent += 1
    return sent
