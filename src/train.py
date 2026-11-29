"""Headless model training script for RoadGuard accident severity classification.

Loads the cleaned accident dataset, constructs the scikit-learn pipeline,
evaluates on train and test periods, and serializes the trained model and
metadata to models/severity_model.joblib and models/model_metadata.json.
"""
from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

# Ensure project root is in sys.path
_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import GradientBoostingClassifier, HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.metrics import accuracy_score, balanced_accuracy_score, classification_report, f1_score

from src import config
from src.preprocess import build_model_pipeline, clean_raw_data


def train_model(algorithm: str = "gradient_boosting", save_artifacts: bool = True):
    print("=" * 60)
    print("RoadGuard — Model Training Pipeline")
    print("=" * 60)

    # 1. Load dataset
    if config.PROCESSED_DATA_PATH.exists():
        print(f"[1/5] Loading processed data: {config.PROCESSED_DATA_PATH}")
        df = pd.read_csv(config.PROCESSED_DATA_PATH)
    elif config.RAW_DATA_PATH.exists():
        print(f"[1/5] Processing raw data: {config.RAW_DATA_PATH}")
        raw = pd.read_csv(config.RAW_DATA_PATH)
        df, _ = clean_raw_data(raw)
        config.PROCESSED_DATA_PATH.parent.mkdir(parents=True, exist_ok=True)
        df.to_csv(config.PROCESSED_DATA_PATH, index=False)
    else:
        raise FileNotFoundError(f"Neither processed data ({config.PROCESSED_DATA_PATH}) nor raw data ({config.RAW_DATA_PATH}) exists.")

    print(f"      Total records: {len(df)}")

    # 2. Split train and test (chronological split as defined in config)
    train_df = df[df["Date"] < config.TEST_START_DATE].reset_index(drop=True)
    test_df = df[df["Date"] >= config.TEST_START_DATE].reset_index(drop=True)

    X_train = train_df[config.MODEL_INPUT_COLUMNS]
    y_train = train_df[config.TARGET_COLUMN] - config.TARGET_OFFSET

    X_test = test_df[config.MODEL_INPUT_COLUMNS]
    y_test = test_df[config.TARGET_COLUMN] - config.TARGET_OFFSET

    print(f"[2/5] Train records: {len(train_df)} ({train_df['Date'].min()} to {train_df['Date'].max()})")
    print(f"      Test records : {len(test_df)} ({test_df['Date'].min()} to {test_df['Date'].max()})")

    # 3. Select estimator
    print(f"[3/5] Initializing pipeline with algorithm: {algorithm}")
    if algorithm == "hist_gb":
        clf = HistGradientBoostingClassifier(class_weight="balanced", random_state=config.RANDOM_STATE)
    elif algorithm == "random_forest":
        clf = RandomForestClassifier(n_estimators=200, class_weight="balanced", random_state=config.RANDOM_STATE, n_jobs=1)
    else:
        # Default GradientBoosting as identified in the notebook investigation
        clf = GradientBoostingClassifier(random_state=config.RANDOM_STATE, n_estimators=100)

    pipeline = build_model_pipeline(clf, use_second_vehicle=True)

    # 4. Train pipeline
    print("[4/5] Fitting pipeline...")
    pipeline.fit(X_train, y_train)

    train_pred = pipeline.predict(X_train)
    test_pred = pipeline.predict(X_test)

    train_acc = accuracy_score(y_train, train_pred)
    test_acc = accuracy_score(y_test, test_pred)
    test_f1_macro = f1_score(y_test, test_pred, average="macro", zero_division=0)
    test_bal_acc = balanced_accuracy_score(y_test, test_pred)

    print(f"      Train Accuracy : {train_acc:.4f}")
    print(f"      Test Accuracy  : {test_acc:.4f}")
    print(f"      Test Macro F1  : {test_f1_macro:.4f}")
    print(f"      Test Balanced  : {test_bal_acc:.4f}")

    # 5. Save artifacts
    if save_artifacts:
        config.MODEL_PATH.parent.mkdir(parents=True, exist_ok=True)
        print(f"[5/5] Saving model to {config.MODEL_PATH}")
        joblib.dump(pipeline, config.MODEL_PATH, compress=3)

        metadata = {
            "model_version": config.MODEL_VERSION,
            "task": "accident severity classification",
            "algorithm": algorithm,
            "estimator": clf.__class__.__name__,
            "trained_at_utc": datetime.now(timezone.utc).isoformat(),
            "n_train": len(train_df),
            "n_test": len(test_df),
            "train_period": [str(train_df["Date"].min()), str(train_df["Date"].max())],
            "test_period": [str(test_df["Date"].min()), str(test_df["Date"].max())],
            "metrics": {
                "train_accuracy": round(float(train_acc), 4),
                "test_accuracy": round(float(test_acc), 4),
                "test_f1_macro": round(float(test_f1_macro), 4),
                "test_balanced_accuracy": round(float(test_bal_acc), 4),
            },
            "classes": config.SEVERITY_LABELS,
            "required_input_fields": config.REQUIRED_INPUT_FIELDS,
            "optional_input_fields": config.OPTIONAL_INPUT_FIELDS,
            "meets_adequacy_criteria": False,
            "warning": "Model trained for triage assistance; generalisation on temporal shift has wide confidence intervals.",
        }

        config.MODEL_METADATA_PATH.write_text(json.dumps(metadata, indent=2), encoding="utf-8")
        print(f"      Saving metadata to {config.MODEL_METADATA_PATH}")

    print("=" * 60)
    print("Training Complete!")
    print("=" * 60)
    return pipeline


if __name__ == "__main__":
    algo = sys.argv[1] if len(sys.argv) > 1 else "gradient_boosting"
    train_model(algorithm=algo)
