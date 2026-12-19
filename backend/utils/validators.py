import re

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
PHONE_RE = re.compile(r"^[0-9+\-\s()]{7,20}$")


def is_valid_email(email: str) -> bool:
    return bool(email) and bool(EMAIL_RE.match(email.strip()))


def is_valid_phone(phone: str) -> bool:
    if not phone:
        return True  # phone is optional in several forms
    return bool(PHONE_RE.match(phone.strip()))


def is_strong_password(password: str) -> bool:
    """At least 8 chars, one letter and one digit -- a reasonable floor
    without being so strict it locks real users out."""
    if not password or len(password) < 8:
        return False
    return bool(re.search(r"[A-Za-z]", password)) and bool(re.search(r"\d", password))


def require_fields(data: dict, fields: list):
    """Return a list of missing/empty required field names."""
    missing = []
    for f in fields:
        value = data.get(f)
        if value is None or (isinstance(value, str) and not value.strip()):
            missing.append(f)
    return missing
