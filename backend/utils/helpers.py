import random
import string
from datetime import datetime

from extensions import db
from models import AuditLog


def generate_complaint_number() -> str:
    """
    Format: SCM-YYYYMMDD-XXXX (XXXX = random alphanumeric).
    Uniqueness against the database is verified by the caller (routes),
    which retries on the rare collision.
    """
    date_part = datetime.utcnow().strftime("%Y%m%d")
    rand_part = "".join(random.choices(string.ascii_uppercase + string.digits, k=4))
    return f"SCM-{date_part}-{rand_part}"


def allowed_file(filename: str, allowed_extensions: set) -> bool:
    return (
        "." in filename and filename.rsplit(".", 1)[1].lower() in allowed_extensions
    )


def log_action(user_id, action, entity_type, entity_id=None, commit=True):
    entry = AuditLog(
        user_id=user_id, action=action, entity_type=entity_type, entity_id=entity_id
    )
    db.session.add(entry)
    if commit:
        db.session.commit()
    return entry


def paginate_query(query, page, per_page, max_per_page=100):
    page = max(1, page)
    per_page = min(max(1, per_page), max_per_page)
    pagination = query.paginate(page=page, per_page=per_page, error_out=False)
    return pagination
