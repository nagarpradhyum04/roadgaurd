"""Accident SEVERITY classification - prediction interface.

This model classifies how severe an accident that has ALREADY happened is likely to be
(Fatal / Grievous Injury / Minor Injury / No Injury). It does NOT predict whether or when an
accident will occur. RoadGuard Live's live road-risk estimation is a separate module.

Usage:
    from src.predict import predict_severity
    predict_severity({...})
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, Dict, Optional

# Allow `python src/predict.py` as well as `import src.predict`
_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

import joblib  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

import config  # noqa: E402
from src.preprocess import FeatureBuilder, parse_dates, parse_times  # noqa: E402,F401  (FeatureBuilder must be importable to unpickle)

_MODEL = None
_METADATA: Optional[dict] = None


def load_model(path: Optional[Path] = None, force_reload: bool = False):
    """Load (and cache) the saved scikit-learn pipeline."""
    global _MODEL
    if _MODEL is None or force_reload:
        model_path = Path(path) if path else config.MODEL_PATH
        if not model_path.exists():
            raise FileNotFoundError(
                f"Model file not found: {model_path}. Run notebooks/RoadGuard_Model_Training.ipynb first."
            )
        _MODEL = joblib.load(model_path)
    return _MODEL


def get_model_info() -> dict:
    """Return model metadata (version, selected estimator, metrics...). Falls back to config values."""
    global _METADATA
    if _METADATA is None:
        if config.MODEL_METADATA_PATH.exists():
            _METADATA = json.loads(config.MODEL_METADATA_PATH.read_text(encoding="utf-8"))
        else:
            _METADATA = {"model_version": config.MODEL_VERSION}
    return _METADATA


def _is_missing(value: Any) -> bool:
    return value is None or (isinstance(value, float) and np.isnan(value)) or (isinstance(value, str) and value.strip() == "")


def validate_input(input_data: Dict[str, Any]) -> pd.DataFrame:
    """Validate a raw input dict and return a one-row DataFrame in the pipeline's input format."""
    if not isinstance(input_data, dict):
        raise ValueError("input_data must be a dictionary of accident fields.")

    missing = [f for f in config.REQUIRED_INPUT_FIELDS if f not in input_data or _is_missing(input_data[f])]
    if missing:
        raise ValueError(f"Missing required input fields: {missing}")

    row: Dict[str, Any] = {}

    if parse_dates([input_data["Date"]]).isna().any():
        raise ValueError("Date must look like dd/mm/YYYY or YYYY-MM-DD.")
    if parse_times([input_data["Time_of_Accident"]])["hour"].isna().any():
        raise ValueError("Time_of_Accident must look like H:MM or HH:MM (00:00-23:59).")
    row["Date"] = input_data["Date"]
    row["Time_of_Accident"] = input_data["Time_of_Accident"]

    try:
        chainage = float(input_data["Accident_Location_A_Chainage_km"])
    except (TypeError, ValueError):
        raise ValueError("Accident_Location_A_Chainage_km must be a number.") from None
    if not np.isfinite(chainage) or chainage < 0:
        raise ValueError("Accident_Location_A_Chainage_km must be a finite number >= 0.")
    row["Accident_Location_A_Chainage_km"] = chainage

    for field in config.REQUIRED_INPUT_FIELDS:
        if field in row:
            continue
        try:
            value = float(input_data[field])
        except (TypeError, ValueError):
            raise ValueError(f"{field} must be an integer category code.") from None
        if not float(value).is_integer():
            raise ValueError(f"{field} must be an integer category code.")
        row[field] = int(value)

    v2 = input_data.get("Vehicle_Type_Involved_J_V2")
    if _is_missing(v2):
        row["Vehicle_Type_Involved_J_V2"] = np.nan  # no second vehicle recorded
    else:
        try:
            v2f = float(v2)
        except (TypeError, ValueError):
            raise ValueError("Vehicle_Type_Involved_J_V2 must be an integer category code or null.") from None
        if not v2f.is_integer():
            raise ValueError("Vehicle_Type_Involved_J_V2 must be an integer category code or null.")
        row["Vehicle_Type_Involved_J_V2"] = int(v2f)

    return pd.DataFrame([row], columns=config.MODEL_INPUT_COLUMNS)


def predict_severity(input_data: Dict[str, Any]) -> Dict[str, Any]:
    """Predict accident severity for one accident record.

    Parameters
    ----------
    input_data : dict with the keys in ``config.REQUIRED_INPUT_FIELDS`` (plus optionally
        ``Vehicle_Type_Involved_J_V2``). Extra keys (e.g. ``Causes_D``) are ignored.

    Returns
    -------
    dict with ``predicted_severity`` (label), ``probabilities`` (label -> probability, taken from the
    trained estimator's ``predict_proba``) and ``model_version``.
    """
    frame = validate_input(input_data)
    model = load_model()

    proba = model.predict_proba(frame)[0]
    classes = model.classes_  # integer class indices (code - TARGET_OFFSET)
    labels = [config.SEVERITY_LABELS[int(c) + config.TARGET_OFFSET] for c in classes]
    probabilities = {lab: round(float(p), 4) for lab, p in zip(labels, proba)}
    best = int(np.argmax(proba))

    return {
        "predicted_severity": labels[best],
        "probabilities": probabilities,
        "model_version": get_model_info().get("model_version", config.MODEL_VERSION),
    }


if __name__ == "__main__":
    example = {
        "Date": "2023-06-14",
        "Time_of_Accident": "18:30",
        "Accident_Location_A": 2,
        "Accident_Location_A_Chainage_km": 250.4,
        "Accident_Location_A_Chainage_km_RoadSide": 1,
        "Road_Feature_E": 4,
        "Road_Condition_F": 1,
        "Weather_Conditions_H": 1,
        "Vehicle_Type_Involved_J_V1": 5,
        "Vehicle_Type_Involved_J_V2": None,
    }
    print(json.dumps(predict_severity(example), indent=2))
