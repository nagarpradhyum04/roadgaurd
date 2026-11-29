"""Unit tests for ML model inference interface."""
import pytest
from src.predict import predict_severity, validate_input


@pytest.fixture
def valid_accident_payload():
    return {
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


def test_validate_input_valid(valid_accident_payload):
    df = validate_input(valid_accident_payload)
    assert len(df) == 1
    assert df.loc[0, "Accident_Location_A_Chainage_km"] == 250.4


def test_validate_input_missing_field(valid_accident_payload):
    del valid_accident_payload["Accident_Location_A_Chainage_km"]
    with pytest.raises(ValueError, match="Missing required input fields"):
        validate_input(valid_accident_payload)


def test_predict_severity_output(valid_accident_payload):
    res = predict_severity(valid_accident_payload)
    assert "predicted_severity" in res
    assert "probabilities" in res
    assert "model_version" in res
    assert res["predicted_severity"] in ["Fatal", "Grievous Injury", "Minor Injury", "No Injury"]

    probs = res["probabilities"]
    assert len(probs) == 4
    total_prob = sum(probs.values())
    assert 0.99 <= total_prob <= 1.01
