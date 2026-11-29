"""Unit tests for preprocessing and feature engineering."""
import numpy as np
import pandas as pd
import pytest

from src.preprocess import FeatureBuilder, add_time_features, parse_dates, parse_times


def test_parse_dates():
    dates = ["05/01/2013", "2023-06-14", "bad-date"]
    res = parse_dates(dates)
    assert pd.notna(res[0])
    assert pd.notna(res[1])
    assert pd.isna(res[2])
    assert res[0].year == 2013
    assert res[1].year == 2023


def test_parse_times():
    times = ["13:00", "07:30", "25:00", "invalid"]
    df = parse_times(times)
    assert df.loc[0, "hour"] == 13.0
    assert df.loc[0, "minute"] == 0.0
    assert df.loc[1, "hour"] == 7.0
    assert df.loc[1, "minute"] == 30.0
    assert np.isnan(df.loc[2, "hour"])
    assert np.isnan(df.loc[3, "hour"])


def test_add_time_features():
    df = pd.DataFrame(index=[0])
    date = parse_dates(["2023-06-14"])
    hhmm = parse_times(["18:30"])
    out = add_time_features(df, date, hhmm)

    assert out.loc[0, "Accident_Hour"] == 18.0
    assert out.loc[0, "Accident_Minute"] == 30.0
    assert out.loc[0, "Accident_Month"] == 6.0
    assert -1.0 <= out.loc[0, "Hour_Sin"] <= 1.0
    assert -1.0 <= out.loc[0, "Hour_Cos"] <= 1.0


def test_feature_builder():
    builder = FeatureBuilder(use_second_vehicle=True)
    sample = pd.DataFrame([{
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
    }])
    transformed = builder.fit_transform(sample)
    assert len(transformed) == 1
    assert "Day_of_Week" in transformed.columns
    assert "Hour_Sin" in transformed.columns
    assert "Has_Second_Vehicle" in transformed.columns
