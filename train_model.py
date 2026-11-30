import argparse
import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score, confusion_matrix, f1_score, precision_score,
    recall_score, roc_auc_score,
)
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline

ROOT = Path(__file__).resolve().parent
COLUMNS = ["title", "company_profile", "description", "requirements", "benefits"]
ARTIFACT = ROOT / "models" / "jobguard.joblib"


def train(csv_path):
    rows = pd.read_csv(csv_path)
    print("Source shape:", rows.shape, "\nMissing values:\n", rows.isna().sum())
    if not rows["fraudulent"].isin([0, 1]).all():
        raise ValueError("Expected binary labels in fraudulent")
    distribution = rows["fraudulent"].value_counts()
    ads = rows[COLUMNS].fillna("").agg(" ".join, axis=1)
    ads = ads.str.lower().str.replace(r"\s+", " ", regex=True).str.strip()
    data = pd.DataFrame({"text": ads, "label": rows["fraudulent"]})
    data = data[data["text"].ne("")]
    # Remove every occurrence of conflicting text before dropping duplicates.
    consistent = data.groupby("text")["label"].transform("nunique").eq(1)
    data = data[consistent].drop_duplicates("text")
    train_text, test_text, train_y, test_y = train_test_split(
        data["text"], data["label"], test_size=0.2, random_state=42,
        stratify=data["label"],
    )
    pipeline = Pipeline([
        ("tfidf", TfidfVectorizer(ngram_range=(1, 2), min_df=2, max_features=80000, sublinear_tf=True)),
        ("classifier", LogisticRegression(class_weight="balanced", max_iter=1000, random_state=42)),
    ])
    pipeline.fit(train_text, train_y)
    predicted = pipeline.predict(test_text)
    probabilities = pipeline.predict_proba(test_text)[:, 1]
    metrics = {
        "accuracy": accuracy_score(test_y, predicted),
        "precision": precision_score(test_y, predicted, zero_division=0),
        "recall": recall_score(test_y, predicted),
        "f1": f1_score(test_y, predicted),
        "roc_auc": roc_auc_score(test_y, probabilities),
    }
    report = {
        "metrics": {key: float(value) for key, value in metrics.items()},
        "matrix": confusion_matrix(test_y, predicted, labels=[0, 1]).tolist(),
        "legitimate": int(distribution.get(0, 0)),
        "fraudulent": int(distribution.get(1, 0)),
        "source_rows": len(rows),
        "train_rows": len(train_y),
        "test_rows": len(test_y),
        "test_fraudulent": int(np.sum(test_y)),
    }
    ARTIFACT.parent.mkdir(exist_ok=True)
    temporary = ARTIFACT.with_suffix(".tmp")
    joblib.dump({"pipeline": pipeline, "report": report}, temporary, compress=3)
    temporary.replace(ARTIFACT)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Train and evaluate JobGuard AI")
    parser.add_argument("--csv", type=Path, default=ROOT / "fake_job_postings.csv")
    train(parser.parse_args().csv)
