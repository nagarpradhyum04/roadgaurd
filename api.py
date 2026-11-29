"""FastAPI service for the RoadGuard accident SEVERITY classification model.

Run from the project root:
    uvicorn src.api:app --reload

This service classifies the severity of an accident that has already occurred. It does not predict
whether or when an accident will occur.
"""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Dict, Optional

_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from fastapi import FastAPI, HTTPException  # noqa: E402
from pydantic import BaseModel, ConfigDict, Field  # noqa: E402

import config  # noqa: E402
from src.predict import get_model_info, load_model, predict_severity  # noqa: E402

app = FastAPI(
    title="RoadGuard Live - Accident Severity API",
    description="Classifies the severity of a recorded accident (Fatal / Grievous Injury / Minor Injury / No Injury). "
                "Not an accident-occurrence predictor.",
    version=config.MODEL_VERSION,
)


class SeverityRequest(BaseModel):
    """Raw accident fields (same coding as the original dataset)."""
    model_config = ConfigDict(extra="ignore")  # e.g. Causes_D is ignored on purpose

    Date: str = Field(..., examples=["2023-06-14"], description="dd/mm/YYYY or YYYY-MM-DD")
    Time_of_Accident: str = Field(..., examples=["18:30"], description="H:MM or HH:MM")
    Accident_Location_A: int = Field(..., examples=[2])
    Accident_Location_A_Chainage_km: float = Field(..., ge=0, examples=[250.4])
    Accident_Location_A_Chainage_km_RoadSide: int = Field(..., examples=[1])
    Road_Feature_E: int = Field(..., examples=[4])
    Road_Condition_F: int = Field(..., examples=[1])
    Weather_Conditions_H: int = Field(..., examples=[1])
    Vehicle_Type_Involved_J_V1: int = Field(..., examples=[5])
    Vehicle_Type_Involved_J_V2: Optional[int] = Field(None, examples=[None], description="null = no second vehicle recorded")


class SeverityResponse(BaseModel):
    predicted_severity: str
    probabilities: Dict[str, float]
    model_version: str


@app.get("/health")
def health():
    """Liveness check; also reports whether the saved model can be loaded."""
    try:
        load_model()
        loaded, error = True, None
    except Exception as exc:  # missing/corrupt model file
        loaded, error = False, str(exc)
    info = get_model_info()
    return {
        "status": "ok" if loaded else "model_unavailable",
        "model_loaded": loaded,
        "model_version": info.get("model_version", config.MODEL_VERSION),
        "task": "accident severity classification",
        "meets_adequacy_criteria": info.get("meets_adequacy_criteria"),
        "warning": info.get("warning"),
        "error": error,
    }


@app.post("/predict/severity", response_model=SeverityResponse)
def predict_severity_endpoint(request: SeverityRequest):
    try:
        return predict_severity(request.model_dump())
    except FileNotFoundError as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
