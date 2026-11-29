"""SQLAlchemy ORM models for RoadGuard persistence."""
from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from sqlalchemy import Column, DateTime, Float, Integer, String, Text
from src.database import Base


def generate_uuid() -> str:
    return str(uuid.uuid4())


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class Incident(Base):
    """Recorded highway accident incident."""
    __tablename__ = "incidents"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    uuid = Column(String(36), unique=True, index=True, default=generate_uuid)
    created_at = Column(DateTime, default=utc_now)

    # Core accident attributes matching dataset/model inputs
    accident_date = Column(String(10), nullable=False)        # YYYY-MM-DD
    time_of_accident = Column(String(5), nullable=False)      # HH:MM
    location_code = Column(Integer, nullable=False)           # Location A code
    chainage_km = Column(Float, nullable=False, index=True)   # Kilometer marker
    road_side = Column(Integer, nullable=False)               # Road side direction code
    road_feature = Column(Integer, nullable=False)            # Feature E code
    road_condition = Column(Integer, nullable=False)          # Condition F code
    weather_condition = Column(Integer, nullable=False)       # Weather H code
    vehicle_type_1 = Column(Integer, nullable=False)          # Primary vehicle J_V1
    vehicle_type_2 = Column(Integer, nullable=True)           # Optional second vehicle J_V2

    # Model inference results
    predicted_severity = Column(String(50), nullable=False)
    probabilities_json = Column(Text, nullable=False)
    model_version = Column(String(20), default="1.0.0")

    # Workflow & metadata
    status = Column(String(30), default="reported")           # reported, dispatched, resolved
    notes = Column(Text, nullable=True)

    @property
    def probabilities(self) -> dict:
        try:
            return json.loads(self.probabilities_json)
        except Exception:
            return {}


class PredictionAuditLog(Base):
    """Audit log of raw prediction API requests."""
    __tablename__ = "prediction_logs"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    timestamp = Column(DateTime, default=utc_now)
    input_payload = Column(Text, nullable=False)
    predicted_severity = Column(String(50), nullable=False)
    latency_ms = Column(Float, nullable=True)
