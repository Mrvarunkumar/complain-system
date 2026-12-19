from datetime import datetime
from extensions import db


class Department(db.Model):
    __tablename__ = "departments"

    id = db.Column(db.Integer, primary_key=True)
    department_name = db.Column(db.String(120), unique=True, nullable=False)
    description = db.Column(db.Text)
    email = db.Column(db.String(150))
    is_active = db.Column(db.Boolean, default=True, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    staff_members = db.relationship("User", back_populates="department")
    complaints = db.relationship("Complaint", back_populates="department", lazy="dynamic")

    def to_dict(self, with_stats=False):
        data = {
            "id": self.id,
            "department_name": self.department_name,
            "description": self.description,
            "email": self.email,
            "is_active": self.is_active,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }
        if with_stats:
            total = self.complaints.count()
            resolved = self.complaints.filter_by(status="Resolved").count()
            data["stats"] = {
                "total_complaints": total,
                "resolved_complaints": resolved,
                "staff_count": len(self.staff_members),
            }
        return data

    def __repr__(self):
        return f"<Department {self.department_name}>"


# Fixed mapping from an AI-predicted category to the department that
# handles it. Used by services/ai_service.py when auto-routing a complaint.
CATEGORY_DEPARTMENT_MAP = {
    "Road Damage": "Roads Department",
    "Garbage Accumulation": "Sanitation Department",
    "Water Leakage": "Water Supply Department",
    "Drainage Issues": "Drainage Department",
    "Streetlight Failure": "Electrical Department",
    "Electrical Problems": "Electrical Department",
    "Public Sanitation": "Sanitation Department",
    "Other Civic Issues": "General Administration",
}

DEFAULT_DEPARTMENTS = [
    ("Roads Department", "Handles road damage, potholes and pavement issues."),
    ("Sanitation Department", "Handles garbage accumulation and public sanitation."),
    ("Water Supply Department", "Handles water leakage and supply issues."),
    ("Drainage Department", "Handles drainage and sewage issues."),
    ("Electrical Department", "Handles streetlight failure and electrical problems."),
    ("General Administration", "Handles complaints that do not fit another department."),
]
