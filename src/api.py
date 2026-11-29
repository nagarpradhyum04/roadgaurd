"""FastAPI service for RoadGuard — Accident Severity Triage & Highway Incident Management."""
from __future__ import annotations

import json
import sys
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Dict, List, Optional

_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from fastapi import Depends, FastAPI, HTTPException, Query, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import func
from sqlalchemy.orm import Session

from src import config
from src.database import get_db, init_db
from src.models import Incident, PredictionAuditLog
from src.predict import get_model_info, load_model, predict_severity
from src.schemas import IncidentCreate, IncidentResponse, IncidentStatsResponse, SeverityRequest, SeverityResponse


# Ensure tables exist on startup
init_db()

app = FastAPI(
    title="RoadGuard Live — Accident Severity & Incident Management API",
    description="Provides real-time accident severity classification, highway incident persistence, and blackspot analytics.",
    version=config.MODEL_VERSION,
)

# Enable CORS for web frontends
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

FRONTEND_DIR = config.PROJECT_ROOT / "frontend"
if FRONTEND_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")

    @app.get("/", include_in_schema=False)
    def serve_dashboard():
        """Serve the RoadGuard web dashboard."""
        return FileResponse(FRONTEND_DIR / "index.html")


# --------------------------------------------------------------------------- #
# Liveness & Model Status
# --------------------------------------------------------------------------- #
@app.get("/health")
def health():
    """Liveness check; reports model readiness and system configuration."""
    try:
        load_model()
        loaded, error = True, None
    except Exception as exc:
        loaded, error = False, str(exc)
    info = get_model_info()
    return {
        "status": "ok" if loaded else "model_unavailable",
        "model_loaded": loaded,
        "model_version": info.get("model_version", config.MODEL_VERSION),
        "task": "accident severity classification",
        "meets_adequacy_criteria": info.get("meets_adequacy_criteria", False),
        "warning": info.get("warning"),
        "error": error,
    }


# --------------------------------------------------------------------------- #
# Direct Severity Prediction (Stateless)
# --------------------------------------------------------------------------- #
@app.post("/predict/severity", response_model=SeverityResponse)
@app.post("/api/v1/predict/severity", response_model=SeverityResponse)
def predict_severity_endpoint(request: SeverityRequest, db: Session = Depends(get_db)):
    start_time = time.time()
    try:
        payload = request.model_dump()
        result = predict_severity(payload)
        latency = (time.time() - start_time) * 1000

        # Log prediction to audit table
        audit = PredictionAuditLog(
            input_payload=json.dumps(payload),
            predicted_severity=result["predicted_severity"],
            latency_ms=round(latency, 2),
        )
        db.add(audit)
        db.commit()

        return result
    except FileNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc))


# --------------------------------------------------------------------------- #
# Incident Management & Persistence (Stateful)
# --------------------------------------------------------------------------- #
@app.post("/api/v1/incidents", response_model=IncidentResponse, status_code=status.HTTP_201_CREATED)
def create_incident(incident_in: IncidentCreate, db: Session = Depends(get_db)):
    """Log a new highway incident, auto-calculate severity via ML, and persist to database."""
    payload = incident_in.model_dump(exclude={"notes"})
    try:
        prediction = predict_severity(payload)
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=f"Severity prediction failed: {exc}")

    incident = Incident(
        accident_date=str(incident_in.Date)[:10],
        time_of_accident=str(incident_in.Time_of_Accident)[:5],
        location_code=incident_in.Accident_Location_A,
        chainage_km=float(incident_in.Accident_Location_A_Chainage_km),
        road_side=incident_in.Accident_Location_A_Chainage_km_RoadSide,
        road_feature=incident_in.Road_Feature_E,
        road_condition=incident_in.Road_Condition_F,
        weather_condition=incident_in.Weather_Conditions_H,
        vehicle_type_1=incident_in.Vehicle_Type_Involved_J_V1,
        vehicle_type_2=incident_in.Vehicle_Type_Involved_J_V2,
        predicted_severity=prediction["predicted_severity"],
        probabilities_json=json.dumps(prediction["probabilities"]),
        model_version=prediction.get("model_version", config.MODEL_VERSION),
        status="reported",
        notes=incident_in.notes,
    )
    db.add(incident)
    db.commit()
    db.refresh(incident)

    return IncidentResponse(
        id=incident.id,
        uuid=incident.uuid,
        created_at=incident.created_at,
        accident_date=incident.accident_date,
        time_of_accident=incident.time_of_accident,
        location_code=incident.location_code,
        chainage_km=incident.chainage_km,
        road_side=incident.road_side,
        road_feature=incident.road_feature,
        road_condition=incident.road_condition,
        weather_condition=incident.weather_condition,
        vehicle_type_1=incident.vehicle_type_1,
        vehicle_type_2=incident.vehicle_type_2,
        predicted_severity=incident.predicted_severity,
        probabilities=incident.probabilities,
        model_version=incident.model_version,
        status=incident.status,
        notes=incident.notes,
    )


@app.get("/api/v1/incidents", response_model=List[IncidentResponse])
def list_incidents(
    limit: int = 50,
    offset: int = 0,
    chainage_min: Optional[float] = None,
    chainage_max: Optional[float] = None,
    severity: Optional[str] = None,
    db: Session = Depends(get_db),
):
    """Retrieve historical highway incidents with optional spatial and severity filters."""
    query = db.query(Incident)
    if chainage_min is not None:
        query = query.filter(Incident.chainage_km >= chainage_min)
    if chainage_max is not None:
        query = query.filter(Incident.chainage_km <= chainage_max)
    if severity:
        query = query.filter(Incident.predicted_severity == severity)

    incidents = query.order_by(Incident.id.desc()).offset(offset).limit(limit).all()

    return [
        IncidentResponse(
            id=inc.id,
            uuid=inc.uuid,
            created_at=inc.created_at,
            accident_date=inc.accident_date,
            time_of_accident=inc.time_of_accident,
            location_code=inc.location_code,
            chainage_km=inc.chainage_km,
            road_side=inc.road_side,
            road_feature=inc.road_feature,
            road_condition=inc.road_condition,
            weather_condition=inc.weather_condition,
            vehicle_type_1=inc.vehicle_type_1,
            vehicle_type_2=inc.vehicle_type_2,
            predicted_severity=inc.predicted_severity,
            probabilities=inc.probabilities,
            model_version=inc.model_version,
            status=inc.status,
            notes=inc.notes,
        )
        for inc in incidents
    ]


@app.get("/api/v1/incidents/{incident_id}", response_model=IncidentResponse)
def get_incident(incident_id: int, db: Session = Depends(get_db)):
    """Fetch details of a single incident by ID."""
    inc = db.query(Incident).filter(Incident.id == incident_id).first()
    if not inc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Incident not found")
    return IncidentResponse(
        id=inc.id,
        uuid=inc.uuid,
        created_at=inc.created_at,
        accident_date=inc.accident_date,
        time_of_accident=inc.time_of_accident,
        location_code=inc.location_code,
        chainage_km=inc.chainage_km,
        road_side=inc.road_side,
        road_feature=inc.road_feature,
        road_condition=inc.road_condition,
        weather_condition=inc.weather_condition,
        vehicle_type_1=inc.vehicle_type_1,
        vehicle_type_2=inc.vehicle_type_2,
        predicted_severity=inc.predicted_severity,
        probabilities=inc.probabilities,
        model_version=inc.model_version,
        status=inc.status,
        notes=inc.notes,
    )


@app.get("/api/v1/stats", response_model=IncidentStatsResponse)
def get_stats(db: Session = Depends(get_db)):
    """Aggregate statistics for highway safety dashboards and blackspot detection."""
    total = db.query(Incident).count()

    # Severity distribution
    severity_counts = (
        db.query(Incident.predicted_severity, func.count(Incident.id))
        .group_by(Incident.predicted_severity)
        .all()
    )
    breakdown = {sev: count for sev, count in severity_counts}

    # High risk chainages (top 5 km segments with most incidents)
    chainage_groups = (
        db.query(
            func.round(Incident.chainage_km, 0).label("chainage_km_bin"),
            func.count(Incident.id).label("crash_count"),
        )
        .group_by("chainage_km_bin")
        .order_by(func.count(Incident.id).desc())
        .limit(5)
        .all()
    )
    blackspots = [{"chainage_km": float(cg[0] or 0), "count": int(cg[1])} for cg in chainage_groups]

    recent = db.query(Incident).order_by(Incident.id.desc()).limit(10).all()
    recent_responses = [
        IncidentResponse(
            id=inc.id,
            uuid=inc.uuid,
            created_at=inc.created_at,
            accident_date=inc.accident_date,
            time_of_accident=inc.time_of_accident,
            location_code=inc.location_code,
            chainage_km=inc.chainage_km,
            road_side=inc.road_side,
            road_feature=inc.road_feature,
            road_condition=inc.road_condition,
            weather_condition=inc.weather_condition,
            vehicle_type_1=inc.vehicle_type_1,
            vehicle_type_2=inc.vehicle_type_2,
            predicted_severity=inc.predicted_severity,
            probabilities=inc.probabilities,
            model_version=inc.model_version,
            status=inc.status,
            notes=inc.notes,
        )
        for inc in recent
    ]

    return IncidentStatsResponse(
        total_incidents=total,
        severity_breakdown=breakdown,
        high_risk_chainages=blackspots,
        recent_incidents=recent_responses,
    )


@app.get("/api/v1/meta/options")
def get_form_options():
    """Human-readable options for dropdown menus in frontend consoles."""
    return {
        "road_features": [
            {"code": 1, "label": "Straight Road"},
            {"code": 2, "label": "Curved Section"},
            {"code": 3, "label": "Bridge / Flyover"},
            {"code": 4, "label": "Intersection / T-Junction"},
            {"code": 5, "label": "Culvert / Underpass"},
        ],
        "road_conditions": [
            {"code": 1, "label": "Dry / Normal"},
            {"code": 2, "label": "Wet / Slippery"},
            {"code": 3, "label": "Potholed / Damaged"},
            {"code": 4, "label": "Under Construction"},
            {"code": 5, "label": "Flooded / Waterlogged"},
        ],
        "weather_conditions": [
            {"code": 1, "label": "Clear / Sunny"},
            {"code": 2, "label": "Overcast / Cloudy"},
            {"code": 3, "label": "Rain / Drizzle"},
            {"code": 4, "label": "Heavy Rain / Storm"},
            {"code": 5, "label": "Fog / Mist / Smoke"},
        ],
        "vehicle_types": [
            {"code": 1, "label": "Two Wheeler (Motorcycle/Scooter)"},
            {"code": 2, "label": "Auto Rickshaw / Three Wheeler"},
            {"code": 3, "label": "Car / SUV / Taxi"},
            {"code": 4, "label": "Light Commercial Vehicle (LCV / Van)"},
            {"code": 5, "label": "Heavy Bus"},
            {"code": 6, "label": "Heavy Truck / Trailer"},
            {"code": 7, "label": "Agricultural Tractor / Construction"},
        ],
    }
