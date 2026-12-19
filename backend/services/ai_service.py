"""
AI complaint classification service.

Loads the TF-IDF + Multinomial Naive Bayes pipeline trained by
ml/train_model.py. If no trained model file exists, this service makes
that explicit (is_model_loaded() == False) rather than silently
fabricating predictions -- per the project's AI requirements, we never
pretend to have a trained model if the dataset/model is missing.
"""

import os
import joblib

from flask import current_app
from models.department import CATEGORY_DEPARTMENT_MAP

_model = None
_model_load_attempted = False
_model_load_error = None


def _load_model():
    global _model, _model_load_attempted, _model_load_error
    if _model_load_attempted:
        return
    _model_load_attempted = True
    model_path = current_app.config["AI_MODEL_PATH"]
    try:
        if os.path.exists(model_path):
            _model = joblib.load(model_path)
        else:
            _model_load_error = f"Model file not found at {model_path}"
    except Exception as exc:  # noqa: BLE001
        _model_load_error = str(exc)


def is_model_loaded() -> bool:
    _load_model()
    return _model is not None


def model_status() -> dict:
    _load_model()
    return {
        "loaded": _model is not None,
        "model_path": current_app.config["AI_MODEL_PATH"],
        "error": _model_load_error,
    }


def classify_complaint(text: str) -> dict:
    """
    Returns a dict:
      {
        "category": str or None,
        "confidence": float (0..1),
        "department_name": str or None,
        "needs_review": bool,
        "model_loaded": bool,
      }

    needs_review is True whenever the model is missing OR the top
    prediction's confidence is below AI_CONFIDENCE_THRESHOLD -- such
    complaints must never be auto-assigned to a department.
    """
    _load_model()
    threshold = current_app.config.get("AI_CONFIDENCE_THRESHOLD", 0.55)

    if _model is None:
        return {
            "category": None,
            "confidence": 0.0,
            "department_name": None,
            "needs_review": True,
            "model_loaded": False,
            "message": _model_load_error or "AI model not loaded.",
        }

    probs = _model.predict_proba([text])[0]
    classes = _model.classes_
    best_idx = probs.argmax()
    category = classes[best_idx]
    confidence = float(probs[best_idx])
    needs_review = confidence < threshold

    return {
        "category": category,
        "confidence": round(confidence, 4),
        "department_name": None if needs_review else CATEGORY_DEPARTMENT_MAP.get(category),
        "needs_review": needs_review,
        "model_loaded": True,
    }
