"""
Image upload handling.

If CLOUDINARY_URL is configured, images are uploaded to Cloudinary and
the service stores/returns the resulting secure URL. Otherwise, images
are saved to disk under UPLOAD_FOLDER and served via a local /uploads/
route -- fine for development, but a real deployment should set
CLOUDINARY_URL (or another object-storage URL) so images are not lost
on redeploy and are not stored as binary blobs in Postgres.
"""

import os
import uuid

from flask import current_app
from werkzeug.utils import secure_filename

from utils.helpers import allowed_file


class UploadError(Exception):
    pass


def _cloudinary_configured():
    return bool(current_app.config.get("CLOUDINARY_URL"))


def save_complaint_image(file_storage, subfolder="complaints"):
    """
    file_storage: a werkzeug FileStorage from request.files.
    Returns the public URL (string) to store in image_url / resolution_image_url.
    Raises UploadError on invalid file type.
    """
    if file_storage is None or file_storage.filename == "":
        return None

    filename = secure_filename(file_storage.filename)
    if not allowed_file(filename, current_app.config["ALLOWED_IMAGE_EXTENSIONS"]):
        raise UploadError(
            "Unsupported file type. Allowed: "
            + ", ".join(sorted(current_app.config["ALLOWED_IMAGE_EXTENSIONS"]))
        )

    unique_name = f"{uuid.uuid4().hex}_{filename}"

    if _cloudinary_configured():
        try:
            import cloudinary.uploader  # imported lazily so it's an optional dependency

            result = cloudinary.uploader.upload(
                file_storage, public_id=unique_name, folder=f"smart-complaints/{subfolder}"
            )
            return result.get("secure_url")
        except Exception as exc:  # noqa: BLE001
            raise UploadError(f"Cloudinary upload failed: {exc}") from exc

    # Local disk fallback
    target_dir = os.path.join(current_app.config["UPLOAD_FOLDER"], subfolder)
    os.makedirs(target_dir, exist_ok=True)
    file_path = os.path.join(target_dir, unique_name)
    file_storage.save(file_path)
    return f"/uploads/{subfolder}/{unique_name}"
