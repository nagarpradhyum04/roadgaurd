"""Pydantic request and response schemas for RoadGuard APIs."""
from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, ConfigDict, Field


class IncidentCreate(BaseModel):
    """Payload to log a new accident and automatically calculate severity."""
    model_config = ConfigDict(extra="ignore")

    Date: str = Field(..., examples=["2023-06-14"], description="YYYY-MM-DD or dd/mm/YYYY")
    Time_of_Accident: str = Field(..., examples=["18:30"], description="HH:MM")
    Accident_Location_A: int = Field(2, examples=[2], description="Highway segment code")
    Accident_Location_A_Chainage_km: float = Field(..., ge=0, examples=[250.4], description="Highway chainage km marker")
    Accident_Location_A_Chainage_km_RoadSide: int = Field(1, examples=[1], description="Roadside direction (1 or 2)")
    Road_Feature_E: int = Field(1, examples=[4], description="Road feature category code")
    Road_Condition_F: int = Field(1, examples=[1], description="Road surface condition code")
    Weather_Conditions_H: int = Field(1, examples=[1], description="Weather condition code")
    Vehicle_Type_Involved_J_V1: int = Field(..., examples=[5], description="Primary vehicle type code")
    Vehicle_Type_Involved_J_V2: Optional[int] = Field(None, examples=[None], description="Second vehicle type code (null if single vehicle)")
    notes: Optional[str] = Field(None, description="Dispatcher or officer notes")


class IncidentResponse(BaseModel):
    """Response returned when an incident is created or fetched."""
    id: int
    uuid: str
    created_at: datetime
    accident_date: str
    time_of_accident: str
    location_code: int
    chainage_km: float
    road_side: int
    road_feature: int
    road_condition: int
    weather_condition: int
    vehicle_type_1: int
    vehicle_type_2: Optional[int]
    predicted_severity: str
    probabilities: Dict[str, float]
    model_version: str
    status: str
    notes: Optional[str] = None


class SeverityRequest(BaseModel):
    """Raw accident fields for on-the-fly severity calculation."""
    model_config = ConfigDict(extra="ignore")

    Date: str = Field(..., examples=["2023-06-14"], description="dd/mm/YYYY or YYYY-MM-DD")
    Time_of_Accident: str = Field(..., examples=["18:30"], description="H:MM or HH:MM")
    Accident_Location_A: int = Field(2, examples=[2])
    Accident_Location_A_Chainage_km: float = Field(..., ge=0, examples=[250.4])
    Accident_Location_A_Chainage_km_RoadSide: int = Field(1, examples=[1])
    Road_Feature_E: int = Field(1, examples=[4])
    Road_Condition_F: int = Field(1, examples=[1])
    Weather_Conditions_H: int = Field(1, examples=[1])
    Vehicle_Type_Involved_J_V1: int = Field(..., examples=[5])
    Vehicle_Type_Involved_J_V2: Optional[int] = Field(None, examples=[None], description="null = no second vehicle recorded")


class SeverityResponse(BaseModel):
    predicted_severity: str
    probabilities: Dict[str, float]
    model_version: str


class IncidentStatsResponse(BaseModel):
    total_incidents: int
    severity_breakdown: Dict[str, int]
    high_risk_chainages: List[Dict[str, Any]]
    recent_incidents: List[IncidentResponse]
