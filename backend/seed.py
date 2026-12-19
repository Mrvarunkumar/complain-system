"""
Convenience seeding script for non-sensitive reference data: default
departments and default SLA targets. Deliberately does NOT create an
admin account -- use `flask --app app.py create-admin` for that, which
prompts interactively for a password instead of ever hardcoding one.

Usage:
    python seed.py
"""

from app import app
from extensions import db
from models import Department, DEFAULT_DEPARTMENTS, SLAConfiguration, CATEGORIES


def run():
    with app.app_context():
        dept_created = 0
        for name, description in DEFAULT_DEPARTMENTS:
            if not Department.query.filter_by(department_name=name).first():
                db.session.add(Department(department_name=name, description=description))
                dept_created += 1

        sla_created = 0
        for category in CATEGORIES:
            for priority, hours in app.config["DEFAULT_SLA_HOURS"].items():
                if not SLAConfiguration.query.filter_by(category=category, priority=priority).first():
                    db.session.add(
                        SLAConfiguration(category=category, priority=priority, resolution_hours=hours)
                    )
                    sla_created += 1

        db.session.commit()
        print(f"Seeded {dept_created} department(s) and {sla_created} SLA configuration row(s).")


if __name__ == "__main__":
    run()
