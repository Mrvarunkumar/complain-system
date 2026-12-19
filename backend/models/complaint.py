from datetime import datetime
from extensions import db

# Allowed statuses, in workflow order, and the valid forward transitions.
STATUS_SUBMITTED = "Submitted"
STATUS_CATEGORIZED = "Categorized"
STATUS_ASSIGNED = "Assigned"
STATUS_ACKNOWLEDGED = "Acknowledged"
STATUS_IN_PROGRESS = "In Progress"
STATUS_RESOLVED = "Resolved"
STATUS_REOPENED = "Reopened"
STATUS_CLOSED = "Closed"

ALL_STATUSES = (
    STATUS_SUBMITTED,
    STATUS_CATEGORIZED,
    STATUS_ASSIGNED,
    STATUS_ACKNOWLEDGED,
    STATUS_IN_PROGRESS,
    STATUS_RESOLVED,
    STATUS_REOPENED,
    STATUS_CLOSED,
)

# Map of status -> set of statuses it may move to. Enforced server-side
# in routes/complaints.py so an invalid transition is always rejected,
# regardless of what the frontend sends.
VALID_TRANSITIONS = {
    STATUS_SUBMITTED: {STATUS_CATEGORIZED, STATUS_ASSIGNED},
    STATUS_CATEGORIZED: {STATUS_ASSIGNED},
    STATUS_ASSIGNED: {STATUS_ACKNOWLEDGED, STATUS_IN_PROGRESS},
    STATUS_ACKNOWLEDGED: {STATUS_IN_PROGRESS},
    STATUS_IN_PROGRESS: {STATUS_RESOLVED},
    STATUS_RESOLVED: {STATUS_CLOSED, STATUS_REOPENED},
    STATUS_REOPENED: {STATUS_ASSIGNED, STATUS_IN_PROGRESS},
    STATUS_CLOSED: set(),
}

PRIORITIES = ("Low", "Medium", "High", "Critical")

CATEGORIES = (
    "Road Damage",
    "Garbage Accumulation",
    "Water Leakage",
    "Drainage Issues",
    "Streetlight Failure",
    "Electrical Problems",
    "Public Sanitation",
    "Other Civic Issues",
)


class Complaint(db.Model):
    __tablename__ = "complaints"

    id = db.Column(db.Integer, primary_key=True)
    complaint_number = db.Column(db.String(20), unique=True, nullable=False, index=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)

    title = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text, nullable=False)

    predicted_category = db.Column(db.String(60))
    final_category = db.Column(db.String(60))
    prediction_confidence = db.Column(db.Float)

    priority = db.Column(db.String(20), default="Medium", nullable=False)

    department_id = db.Column(
        db.Integer, db.ForeignKey("departments.id"), nullable=True, index=True
    )
    assigned_staff_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)

    latitude = db.Column(db.Float)
    longitude = db.Column(db.Float)
    address = db.Column(db.String(300))

    image_url = db.Column(db.String(500))
    resolution_image_url = db.Column(db.String(500))
    resolution_remarks = db.Column(db.Text)

    status = db.Column(db.String(30), default=STATUS_SUBMITTED, nullable=False, index=True)

    sla_deadline = db.Column(db.DateTime)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False, index=True)
    updated_at = db.Column(
        db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False
    )
    resolved_at = db.Column(db.DateTime)

    citizen = db.relationship("User", foreign_keys=[user_id], back_populates="complaints")
    assigned_staff = db.relationship(
        "User", foreign_keys=[assigned_staff_id], back_populates="assigned_complaints"
    )
    department = db.relationship("Department", back_populates="complaints")
    history = db.relationship(
        "ComplaintHistory",
        back_populates="complaint",
        order_by="ComplaintHistory.created_at",
        cascade="all, delete-orphan",
    )
    assignments = db.relationship(
        "StaffAssignment", back_populates="complaint", cascade="all, delete-orphan"
    )
    feedback = db.relationship(
        "Feedback", back_populates="complaint", uselist=False, cascade="all, delete-orphan"
    )

    __table_args__ = (
        db.Index("ix_complaints_status_department", "status", "department_id"),
    )

    @property
    def is_overdue(self):
        if not self.sla_deadline:
            return False
        if self.status in (STATUS_RESOLVED, STATUS_CLOSED):
            return False
        return datetime.utcnow() > self.sla_deadline

    def to_dict(self, detailed=False):
        data = {
            "id": self.id,
            "complaint_number": self.complaint_number,
            "title": self.title,
            "status": self.status,
            "priority": self.priority,
            "predicted_category": self.predicted_category,
            "final_category": self.final_category,
            "department_id": self.department_id,
            "department_name": self.department.department_name if self.department else None,
            "latitude": self.latitude,
            "longitude": self.longitude,
            "sla_deadline": self.sla_deadline.isoformat() if self.sla_deadline else None,
            "is_overdue": self.is_overdue,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }
        if detailed:
            data.update(
                {
                    "description": self.description,
                    "prediction_confidence": self.prediction_confidence,
                    "latitude": self.latitude,
                    "longitude": self.longitude,
                    "address": self.address,
                    "image_url": self.image_url,
                    "resolution_image_url": self.resolution_image_url,
                    "resolution_remarks": self.resolution_remarks,
                    "resolved_at": self.resolved_at.isoformat() if self.resolved_at else None,
                    "citizen_name": self.citizen.full_name if self.citizen else None,
                    "assigned_staff_name": (
                        self.assigned_staff.full_name if self.assigned_staff else None
                    ),
                    "history": [h.to_dict() for h in self.history],
                    "feedback": self.feedback.to_dict() if self.feedback else None,
                }
            )
        return data

    def to_public_dict(self):
        """Fields safe to show to anyone who knows the tracking number."""
        return {
            "complaint_number": self.complaint_number,
            "title": self.title,
            "status": self.status,
            "final_category": self.final_category or self.predicted_category,
            "department_name": self.department.department_name if self.department else None,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "resolved_at": self.resolved_at.isoformat() if self.resolved_at else None,
            "history": [h.to_public_dict() for h in self.history],
        }

    def __repr__(self):
        return f"<Complaint {self.complaint_number} ({self.status})>"
