from datetime import datetime
from extensions import db


class ComplaintHistory(db.Model):
    __tablename__ = "complaint_history"

    id = db.Column(db.Integer, primary_key=True)
    complaint_id = db.Column(
        db.Integer, db.ForeignKey("complaints.id", ondelete="CASCADE"), nullable=False, index=True
    )
    updated_by = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    old_status = db.Column(db.String(30))
    new_status = db.Column(db.String(30), nullable=False)
    remarks = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    complaint = db.relationship("Complaint", back_populates="history")
    actor = db.relationship("User")

    def to_dict(self):
        return {
            "id": self.id,
            "old_status": self.old_status,
            "new_status": self.new_status,
            "remarks": self.remarks,
            "updated_by": self.actor.full_name if self.actor else "System",
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }

    def to_public_dict(self):
        return {
            "new_status": self.new_status,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }
