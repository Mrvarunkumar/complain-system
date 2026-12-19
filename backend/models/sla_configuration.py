from extensions import db


class SLAConfiguration(db.Model):
    __tablename__ = "sla_configurations"

    id = db.Column(db.Integer, primary_key=True)
    category = db.Column(db.String(60), nullable=False)
    priority = db.Column(db.String(20), nullable=False)
    resolution_hours = db.Column(db.Integer, nullable=False)
    is_active = db.Column(db.Boolean, default=True, nullable=False)

    __table_args__ = (
        db.UniqueConstraint("category", "priority", name="uq_sla_category_priority"),
    )

    def to_dict(self):
        return {
            "id": self.id,
            "category": self.category,
            "priority": self.priority,
            "resolution_hours": self.resolution_hours,
            "is_active": self.is_active,
        }
