"""
Quick sanity check for the trained model: loads complaint_model.pkl and
runs it against a handful of example complaint texts, printing the
predicted category and confidence for each. Run after train_model.py.
"""

import os
import sys

import joblib

HERE = os.path.dirname(os.path.abspath(__file__))
MODEL_PATH = os.path.join(HERE, "complaint_model.pkl")

SAMPLES = [
    "There is a deep pothole on my street that damaged my car",
    "Garbage has not been collected from our lane in two weeks",
    "A pipe burst and water is flooding the entire road",
    "The drain near the market is blocked and overflowing with sewage",
    "Streetlights on the entire road have been off for a month",
    "Sparking wires are hanging dangerously low near the school",
    "The public toilet near the bus stand is filthy and has no water",
    "Stray cattle on the main road are causing traffic problems",
]


def main():
    if not os.path.exists(MODEL_PATH):
        print(f"No trained model found at {MODEL_PATH}. Run train_model.py first.")
        sys.exit(1)

    model = joblib.load(MODEL_PATH)
    has_proba = hasattr(model, "predict_proba")

    print(f"{'Complaint text':<65} {'Predicted category':<25} Confidence")
    print("-" * 105)
    for text in SAMPLES:
        if has_proba:
            probs = model.predict_proba([text])[0]
            idx = probs.argmax()
            category = model.classes_[idx]
            confidence = f"{probs[idx]:.2%}"
        else:
            category = model.predict([text])[0]
            confidence = "n/a (model has no predict_proba)"
        print(f"{text[:63]:<65} {category:<25} {confidence}")


if __name__ == "__main__":
    main()
