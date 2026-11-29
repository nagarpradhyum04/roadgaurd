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


# --------------------------------------------------------------------------- #
# Phase 4: New endpoints — sensor data, risk, alerts, analytics, contact
# --------------------------------------------------------------------------- #
import pandas as pd
from datetime import datetime as _dt, timezone as _tz

# In-memory stores
_sensor_readings: List[Dict[str, Any]] = []
_contact_submissions: List[Dict[str, Any]] = []
_analytics_cache: Optional[Dict[str, Any]] = None

_WEATHER_LABELS = {1: "Clear / Sunny", 2: "Overcast / Cloudy", 3: "Rain / Drizzle",
                   4: "Heavy Rain / Storm", 5: "Fog / Mist / Smoke"}
_ROAD_FEATURE_LABELS = {1: "Straight Road", 2: "Curved Section", 3: "Bridge / Flyover",
                        4: "Intersection / T-Junction", 5: "Culvert / Underpass"}


@app.post("/api/v1/sensor-data")
def post_sensor_data(payload: Dict[str, Any]):
    """Accept ESP32 sensor readings and store in memory."""
    required = ["device_id"]
    for f in required:
        if f not in payload:
            raise HTTPException(status_code=422, detail=f"Missing field: {f}")
    payload.setdefault("timestamp", _dt.now(_tz.utc).isoformat())
    _sensor_readings.append(payload)
    # Keep at most 500
    while len(_sensor_readings) > 500:
        _sensor_readings.pop(0)
    return {"status": "ok", "stored": len(_sensor_readings)}


@app.get("/api/v1/sensor-data/latest")
def get_sensor_latest(limit: int = 20):
    """Return the most recent sensor readings."""
    return _sensor_readings[-limit:]


@app.get("/api/v1/risk/live")
def get_risk_live():
    """Rule-based live risk score from latest sensor data."""
    score = 0
    factors: List[str] = []

    if _sensor_readings:
        latest = _sensor_readings[-1]
        vib = float(latest.get("vibration_level", 0))
        if vib > 7:
            score += 20
            factors.append(f"High vibration ({vib:.1f})")
        if latest.get("impact_detected"):
            score += 40
            factors.append("Impact detected")
        spd = float(latest.get("speed_kmh", 0))
        if spd > 80:
            score += 15
            factors.append(f"High speed ({spd:.0f} km/h)")

    hour = _dt.now().hour
    if hour >= 18 or hour < 6:
        score += 15
        factors.append("Nighttime driving")

    score = min(score, 100)
    if score >= 76:
        level = "Critical"
    elif score >= 51:
        level = "High"
    elif score >= 26:
        level = "Moderate"
    else:
        level = "Low"

    return {
        "risk_score": score,
        "risk_level": level,
        "factors": factors,
        "timestamp": _dt.now(_tz.utc).isoformat(),
    }


@app.get("/api/v1/alerts")
def get_alerts():
    """Alerts from sensor data where impact or high vibration detected."""
    alerts: List[Dict[str, Any]] = []
    for i, r in enumerate(reversed(_sensor_readings[-100:])):
        if r.get("impact_detected") or float(r.get("vibration_level", 0)) > 8.0:
            sev = "critical" if r.get("impact_detected") else "warning"
            alerts.append({
                "id": len(_sensor_readings) - i,
                "type": "impact" if r.get("impact_detected") else "vibration",
                "message": "Impact detected!" if r.get("impact_detected") else f"High vibration: {r.get('vibration_level')}",
                "severity": sev,
                "timestamp": r.get("timestamp", ""),
                "device_id": r.get("device_id", "unknown"),
                "location": {"lat": r.get("latitude", 20.59), "lng": r.get("longitude", 78.96)},
            })
    return alerts[:20]


@app.get("/api/v1/analytics/summary")
def get_analytics_summary():
    """Aggregate stats from cleaned CSV dataset."""
    global _analytics_cache
    if _analytics_cache is not None:
        return _analytics_cache

    csv_path = config.PROCESSED_DATA_PATH
    if not csv_path.exists():
        raise HTTPException(status_code=404, detail="Processed dataset not found.")

    df = pd.read_csv(csv_path)

    severity_dist = df["Severity_Label"].value_counts().to_dict() if "Severity_Label" in df.columns else {}
    hourly_dist = df["Accident_Hour"].value_counts().sort_index().to_dict() if "Accident_Hour" in df.columns else {}
    weather_dist = {}
    if "Weather_Conditions_H" in df.columns:
        for code, cnt in df["Weather_Conditions_H"].value_counts().items():
            weather_dist[_WEATHER_LABELS.get(int(code), f"Code {code}")] = int(cnt)
    yearly = df["Accident_Year"].value_counts().sort_index().to_dict() if "Accident_Year" in df.columns else {}
    road_feat = {}
    if "Road_Feature_E" in df.columns:
        for code, cnt in df["Road_Feature_E"].value_counts().items():
            road_feat[_ROAD_FEATURE_LABELS.get(int(code), f"Code {code}")] = int(cnt)
    monthly = df["Accident_Month"].value_counts().sort_index().to_dict() if "Accident_Month" in df.columns else {}

    _analytics_cache = {
        "total_records": len(df),
        "severity_distribution": severity_dist,
        "hourly_distribution": {str(k): int(v) for k, v in hourly_dist.items()},
        "weather_distribution": weather_dist,
        "yearly_trend": {str(k): int(v) for k, v in yearly.items()},
        "road_feature_distribution": road_feat,
        "monthly_distribution": {str(k): int(v) for k, v in monthly.items()},
    }
    return _analytics_cache


@app.post("/api/v1/contact")
def submit_contact(payload: Dict[str, Any]):
    """Store a contact form submission."""
    name = (payload.get("name") or "").strip()
    email = (payload.get("email") or "").strip()
    message = (payload.get("message") or "").strip()
    if not name:
        raise HTTPException(status_code=422, detail="Name is required.")
    if not email or "@" not in email:
        raise HTTPException(status_code=422, detail="A valid email is required.")
    if not message:
        raise HTTPException(status_code=422, detail="Message is required.")
    _contact_submissions.append({
        "name": name, "email": email, "message": message,
        "timestamp": _dt.now(_tz.utc).isoformat(),
    })
    return {"status": "ok", "message": "Thank you for reaching out! We will get back to you soon."}


@app.get("/api/v1/meta/input-fields")
def get_input_fields():
    """Return model input field definitions for dynamic form building."""
    return {
        "required": [
            {"name": "Date", "type": "date", "description": "Date of the accident (YYYY-MM-DD)"},
            {"name": "Time_of_Accident", "type": "time", "description": "Time of the accident (HH:MM)"},
            {"name": "Accident_Location_A", "type": "integer", "default": 2, "description": "Highway segment code"},
            {"name": "Accident_Location_A_Chainage_km", "type": "float", "min": 0, "step": 0.1, "description": "Highway chainage kilometer marker"},
            {"name": "Accident_Location_A_Chainage_km_RoadSide", "type": "select", "options": [{"code": 1, "label": "Left Side"}, {"code": 2, "label": "Right Side"}], "description": "Side of the road"},
            {"name": "Road_Feature_E", "type": "select", "source": "road_features", "description": "Road feature at accident site"},
            {"name": "Road_Condition_F", "type": "select", "source": "road_conditions", "description": "Road surface condition"},
            {"name": "Weather_Conditions_H", "type": "select", "source": "weather_conditions", "description": "Weather at the time"},
            {"name": "Vehicle_Type_Involved_J_V1", "type": "select", "source": "vehicle_types", "description": "Primary vehicle involved"},
        ],
        "optional": [
            {"name": "Vehicle_Type_Involved_J_V2", "type": "select", "source": "vehicle_types", "description": "Second vehicle involved (if any)", "nullable": True},
        ],
        "severity_labels": config.SEVERITY_LABELS,
    }
