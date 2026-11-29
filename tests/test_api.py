"""Unit and integration tests for API endpoints."""
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from src.api import create_incident, get_form_options, get_incident, get_stats, health, list_incidents, predict_severity_endpoint
from src.database import Base
from src.schemas import IncidentCreate, SeverityRequest

# In-memory SQLite engine for clean test isolation
TEST_DB_URL = "sqlite:///:memory:"
test_engine = create_engine(TEST_DB_URL, connect_args={"check_same_thread": False})
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)


@pytest.fixture(scope="module")
def db_session():
    Base.metadata.create_all(bind=test_engine)
    session = TestingSessionLocal()
    yield session
    session.close()
    Base.metadata.drop_all(bind=test_engine)


@pytest.fixture
def sample_payload():
    return {
        "Date": "2023-06-14",
        "Time_of_Accident": "18:30",
        "Accident_Location_A": 2,
        "Accident_Location_A_Chainage_km": 195.5,
        "Accident_Location_A_Chainage_km_RoadSide": 1,
        "Road_Feature_E": 2,
        "Road_Condition_F": 1,
        "Weather_Conditions_H": 1,
        "Vehicle_Type_Involved_J_V1": 3,
        "Vehicle_Type_Involved_J_V2": 1,
        "notes": "Test incident for pytest verification",
    }


def test_health_check():
    res = health()
    assert res["status"] == "ok"
    assert res["model_loaded"] is True
    assert res["model_version"] == "1.0.0"


def test_get_form_options():
    res = get_form_options()
    assert "road_features" in res
    assert "road_conditions" in res
    assert "weather_conditions" in res
    assert "vehicle_types" in res
    assert len(res["vehicle_types"]) >= 5


def test_predict_endpoint(sample_payload, db_session):
    req = SeverityRequest(**sample_payload)
    res = predict_severity_endpoint(req, db_session)
    assert res["predicted_severity"] in ["Fatal", "Grievous Injury", "Minor Injury", "No Injury"]
    assert "probabilities" in res


def test_incident_lifecycle(sample_payload, db_session):
    # 1. Create incident
    inc_in = IncidentCreate(**sample_payload)
    created = create_incident(inc_in, db_session)
    assert created.id is not None
    assert created.uuid is not None
    assert created.chainage_km == 195.5
    assert created.predicted_severity is not None

    # 2. Get by ID
    fetched = get_incident(created.id, db_session)
    assert fetched.id == created.id
    assert fetched.uuid == created.uuid

    # 3. List incidents
    incidents = list_incidents(db=db_session)
    assert len(incidents) >= 1

    # 4. Filter by chainage
    matching = list_incidents(chainage_min=190.0, chainage_max=200.0, db=db_session)
    assert len(matching) >= 1

    # 5. Stats
    stats = get_stats(db=db_session)
    assert stats.total_incidents >= 1
    assert stats.total_incidents == sum(stats.severity_breakdown.values())


def test_serve_dashboard():
    from src.api import serve_dashboard
    response = serve_dashboard()
    assert response.status_code == 200
    assert "index.html" in str(response.path)
