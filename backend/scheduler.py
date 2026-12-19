"""
Background SLA monitor.

This is a SEPARATE process from the web app (Flask/Gunicorn only serves
HTTP requests; it does not run background loops on its own). Run this
alongside the web process, e.g.:

    python backend/scheduler.py

or deploy it as a second worker/service/cron job in production. It wakes
up once an hour, finds overdue complaints, and emails the admin contact
configured via ADMIN_NOTIFICATION_EMAIL. Sending is governed by the same
MAIL_* settings as the rest of the app, so with no SMTP configured it
logs what it *would* send instead of claiming delivery.
"""

import os
import time

from app import app
from services.sla_service import run_sla_escalation_sweep

CHECK_INTERVAL_SECONDS = int(os.environ.get("SLA_CHECK_INTERVAL_SECONDS", 3600))
ADMIN_NOTIFICATION_EMAIL = os.environ.get("ADMIN_NOTIFICATION_EMAIL", "admin@smartcomplaint.gov")


def run_once():
    with app.app_context():
        sent = run_sla_escalation_sweep(ADMIN_NOTIFICATION_EMAIL)
        app.logger.info("SLA sweep complete: %s escalation email(s) sent.", sent)


if __name__ == "__main__":
    print(f"SLA scheduler started. Checking every {CHECK_INTERVAL_SECONDS}s. Ctrl+C to stop.")
    while True:
        run_once()
        time.sleep(CHECK_INTERVAL_SECONDS)
