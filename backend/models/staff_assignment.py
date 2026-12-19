from datetime import datetime
from extensions import db


class StaffAssignment(db.Model):
    __tablename__ = "staff_assignments"

    id = db.Column(db.Integer, primary_key=True)
    complaint_id = db.Column(
        db.Integer, db.ForeignKey("complaints.id", ondelete="CASCADE"), nullable=False, index=True
    )
    staff_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    department_id = db.Column(db.Integer, db.ForeignKey("departments.id"), nullable=False)
    assigned_by = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    assigned_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    complaint = db.relationship("Complaint", back_populates="assignments")
    staff = db.relationship("User", foreign_keys=[staff_id])
    department = db.relationship("Department")
    assigner = db.relationship("User", foreign_keys=[assigned_by])

    def to_dict(self):
        return {
            "id": self.id,
            "complaint_id": self.complaint_id,
            "staff_id": self.staff_id,
            "staff_name": self.staff.full_name if self.staff else None,
            "department_id": self.department_id,
            "department_name": self.department.department_name if self.department else None,
            "assigned_by": self.assigner.full_name if self.assigner else None,
            "assigned_at": self.assigned_at.isoformat() if self.assigned_at else None,
        }
