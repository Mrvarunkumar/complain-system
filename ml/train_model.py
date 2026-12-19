"""
Train the complaint-category classifier.

IMPORTANT: dataset.csv shipped in this repo is a small, clearly-labeled
DEMONSTRATION dataset (10 examples per category) meant to prove the full
pipeline end-to-end. It is NOT real complaint data and a model trained on
it should not be trusted for a real deployment -- replace dataset.csv
with your city's actual historical complaint text (the more real
examples per category, the better) before relying on predictions in
production. The AI service already refuses to auto-assign a department
when the model's confidence is below AI_CONFIDENCE_THRESHOLD, which is
exactly the safety net this kind of small demo dataset needs.

Usage:
    python train_model.py
Outputs:
    complaint_model.pkl   -- the trained sklearn Pipeline (TF-IDF + model)
    metrics.json          -- accuracy / precision / recall / F1 on a held-out split
"""

import json
import os
import re
import sys

import joblib
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.model_selection import train_test_split
from sklearn.naive_bayes import MultinomialNB
from sklearn.svm import LinearSVC
from sklearn.pipeline import Pipeline
from sklearn.metrics import accuracy_score, precision_recall_fscore_support, classification_report

HERE = os.path.dirname(os.path.abspath(__file__))
DATASET_PATH = os.path.join(HERE, "dataset.csv")
MODEL_PATH = os.path.join(HERE, "complaint_model.pkl")
METRICS_PATH = os.path.join(HERE, "metrics.json")


def clean_text(text: str) -> str:
    text = text.lower()
    text = re.sub(r"[^a-z0-9\s]", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def load_dataset() -> pd.DataFrame:
    if not os.path.exists(DATASET_PATH):
        print(f"ERROR: dataset not found at {DATASET_PATH}. Cannot train without labeled data.")
        sys.exit(1)
    df = pd.read_csv(DATASET_PATH)
    if not {"text", "category"}.issubset(df.columns):
        print("ERROR: dataset.csv must have 'text' and 'category' columns.")
        sys.exit(1)
    df = df.dropna(subset=["text", "category"])
    df["clean_text"] = df["text"].astype(str).apply(clean_text)
    return df


def build_pipeline(classifier_name: str) -> Pipeline:
    vectorizer = TfidfVectorizer(
        ngram_range=(1, 2),
        min_df=1,
        max_df=0.9,
        sublinear_tf=True,
    )
    if classifier_name == "svm":
        clf = LinearSVC()
    else:
        clf = MultinomialNB()
    return Pipeline([("tfidf", vectorizer), ("clf", clf)])


def main():
    df = load_dataset()
    print(f"Loaded {len(df)} labeled complaints across {df['category'].nunique()} categories.")

    X = df["clean_text"]
    y = df["category"]

    # Small dataset -> small test split, but still held out and never trained on.
    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.2, random_state=42, stratify=y
    )

    results = {}
    for name in ("naive_bayes", "svm"):
        pipeline = build_pipeline(name)
        pipeline.fit(X_train, y_train)
        preds = pipeline.predict(X_test)
        acc = accuracy_score(y_test, preds)
        precision, recall, f1, _ = precision_recall_fscore_support(
            y_test, preds, average="weighted", zero_division=0
        )
        results[name] = {
            "accuracy": round(acc, 4),
            "precision": round(precision, 4),
            "recall": round(recall, 4),
            "f1_score": round(f1, 4),
        }
        print(f"\n--- {name} ---")
        print(classification_report(y_test, preds, zero_division=0))

    # Per the spec: compare Naive Bayes with Linear SVM, then ship the
    # better (or, on a tie, the probabilistic) model -- MultinomialNB
    # exposes predict_proba, which the AI service needs for a confidence
    # score and the "needs_review" safety threshold, so prefer it unless
    # SVM is meaningfully better.
    chosen = "naive_bayes"
    if results["svm"]["f1_score"] > results["naive_bayes"]["f1_score"] + 0.05:
        chosen = "svm"
        print(
            "\nNote: LinearSVC scored notably higher than MultinomialNB, but was "
            "NOT selected because it has no predict_proba for confidence scoring. "
            "Consider CalibratedClassifierCV(LinearSVC()) if you need both."
        )

    print(f"\nSelected model: {chosen}")

    # Retrain the chosen model on the FULL dataset before shipping it,
    # so production predictions benefit from every labeled example.
    final_pipeline = build_pipeline(chosen)
    final_pipeline.fit(X, y)

    joblib.dump(final_pipeline, MODEL_PATH)
    print(f"Saved trained model to {MODEL_PATH}")

    with open(METRICS_PATH, "w") as f:
        json.dump(
            {
                "dataset_size": len(df),
                "categories": sorted(df["category"].unique().tolist()),
                "held_out_test_size": len(X_test),
                "results": results,
                "selected_model": chosen,
                "note": "Trained on a small demo dataset shipped with this project. "
                "Replace ml/dataset.csv with real historical complaint data before "
                "relying on this in production.",
            },
            f,
            indent=2,
        )
    print(f"Saved metrics to {METRICS_PATH}")


if __name__ == "__main__":
    main()
