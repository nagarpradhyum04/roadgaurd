"""Data cleaning and feature engineering for RoadGuard accident-severity classification.

Two parts:
1. ``clean_raw_data``   - reproducible, logged cleaning of the raw CSV.
2. ``FeatureBuilder`` + ``build_model_pipeline`` - the sklearn feature pipeline that is
   saved inside the final model, so inference uses exactly the same preprocessing as
   training (and is fitted on training data only).
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.base import BaseEstimator, TransformerMixin
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

import config

# --------------------------------------------------------------------------- #
# Column groups used by the model
# --------------------------------------------------------------------------- #
CAT_BASE = [
    "Day_of_Week",
    "Accident_Location_A",
    "Accident_Location_A_Chainage_km_RoadSide",
    "Road_Feature_E",
    "Road_Condition_F",
    "Weather_Conditions_H",
    "Vehicle_Type_Involved_J_V1",
]
CAT_V2 = ["Vehicle_Type_Involved_J_V2", "Has_Second_Vehicle"]
NUM_COLS = ["Accident_Location_A_Chainage_km", "Hour_Sin", "Hour_Cos", "Month_Sin", "Month_Cos"]


# --------------------------------------------------------------------------- #
# Parsing helpers (shared by cleaning and inference)
# --------------------------------------------------------------------------- #
def parse_dates(values) -> pd.Series:
    """Parse dates given as ``dd/mm/YYYY`` (raw data) or ISO ``YYYY-MM-DD`` / timestamps."""
    s = pd.Series(values).astype("string").str.strip().str.slice(0, 10)
    iso = pd.to_datetime(s, format="%Y-%m-%d", errors="coerce")
    dmy = pd.to_datetime(s, format="%d/%m/%Y", errors="coerce")
    return iso.fillna(dmy)


def parse_times(values) -> pd.DataFrame:
    """Parse ``H:MM`` / ``HH:MM`` into numeric hour and minute columns (NaN if invalid)."""
    s = pd.Series(values).astype("string").str.strip()
    parts = s.str.extract(r"^(\d{1,2}):(\d{2})")
    hour = pd.to_numeric(parts[0], errors="coerce").astype("float64")
    minute = pd.to_numeric(parts[1], errors="coerce").astype("float64")
    bad = (hour < 0) | (hour > 23) | (minute < 0) | (minute > 59)
    hour = hour.mask(bad)
    minute = minute.mask(bad)
    return pd.DataFrame({"hour": hour.to_numpy(), "minute": minute.to_numpy()})


def add_time_features(df: pd.DataFrame, date: pd.Series, hhmm: pd.DataFrame) -> pd.DataFrame:
    """Add calendar + cyclical time features (single source of truth for train and inference)."""
    out = df.copy()
    out["Accident_Hour"] = hhmm["hour"].to_numpy()
    out["Accident_Minute"] = hhmm["minute"].to_numpy()
    out["Accident_Month"] = date.dt.month.to_numpy()
    out["Accident_Year"] = date.dt.year.to_numpy()
    out["Hour_Sin"] = np.sin(2 * np.pi * out["Accident_Hour"] / 24)
    out["Hour_Cos"] = np.cos(2 * np.pi * out["Accident_Hour"] / 24)
    out["Month_Sin"] = np.sin(2 * np.pi * (out["Accident_Month"] - 1) / 12)
    out["Month_Cos"] = np.cos(2 * np.pi * (out["Accident_Month"] - 1) / 12)
    return out


def _codes_to_str(series, missing_label: str) -> pd.Series:
    """Coded categorical values -> clean strings ('3', not 3.0) so they are one-hot encoded."""
    num = pd.to_numeric(pd.Series(series).reset_index(drop=True), errors="coerce")
    out = num.round().astype("Int64").astype("string").fillna(missing_label)
    return out.astype(object)


# --------------------------------------------------------------------------- #
# 1. Cleaning
# --------------------------------------------------------------------------- #
def clean_raw_data(raw: pd.DataFrame):
    """Clean the raw accident table. Returns ``(clean_df, log_df)``.

    Every decision is recorded in ``log_df`` (step, rows affected, decision, rationale).
    """
    log = []
    df = raw.copy()

    def note(step, affected, decision, why):
        log.append({"step": step, "rows_affected": int(affected), "rows_remaining": len(df),
                    "decision": decision, "rationale": why})

    required = ["Date", "Day_of_Week", "Time_of_Accident", config.TARGET_COLUMN, "Causes_D",
                "Vehicle_Type_Involved_J_V2"] + config.REQUIRED_INPUT_FIELDS[2:]
    missing_cols = [c for c in required if c not in df.columns]
    if missing_cols:
        raise ValueError(f"Raw data is missing expected columns: {missing_cols}")

    note("0 load", 0, "Loaded raw data", f"{len(df)} rows x {df.shape[1]} columns")

    # 1. exact duplicates -------------------------------------------------------
    n_dup = int(df.duplicated().sum())
    df = df.drop_duplicates(keep="first").reset_index(drop=True)
    note("1 duplicates", n_dup, "Dropped exact duplicate rows (kept first)",
         "The file is one block of rows appended to itself (row i == row i+N for ~99.9% of rows), "
         "i.e. a collection/merge artefact, not repeated accidents. Keeping both copies would leak "
         "identical records across train/test and inflate scores.")

    # 2. dates / times ----------------------------------------------------------
    date = parse_dates(df["Date"])
    hhmm = parse_times(df["Time_of_Accident"])
    bad = (date.isna() | hhmm["hour"].isna().set_axis(date.index)).to_numpy()
    n_bad = int(bad.sum())
    df = df[~bad].reset_index(drop=True)
    date = date[~bad].reset_index(drop=True)
    hhmm = hhmm[~bad].reset_index(drop=True)
    note("2 parse date/time", n_bad, "Parsed Date (dd/mm/YYYY) and Time (H:MM); dropped unparseable",
         "Dates must be valid for chronological splitting.")

    # 3. weekday consistency ----------------------------------------------------
    # Recorded Day_of_Week equals (weekday + 1) with Monday=1 in 2013-18 but Sunday=1 in 2022-23
    # (offset 0 vs 1). Offsets other than 0/1 mean Date and Day_of_Week contradict each other.
    offset = ((df["Day_of_Week"] - (date.dt.dayofweek + 1)) % 7).to_numpy()
    inconsistent = ~np.isin(offset, [0, 1])
    n_inc = int(inconsistent.sum())
    df = df[~inconsistent].reset_index(drop=True)
    date = date[~inconsistent].reset_index(drop=True)
    hhmm = hhmm[~inconsistent].reset_index(drop=True)
    offset = offset[~inconsistent]
    note("3 invalid records", n_inc,
         "Dropped rows whose Date contradicts the recorded weekday under both conventions",
         "Such rows have an unreliable date (e.g. a 2003 date inside a 2013-2023 dataset). They cannot be "
         "repaired with certainty, so they are removed rather than guessed.")

    # 4. other validity checks --------------------------------------------------
    invalid = (~df[config.TARGET_COLUMN].isin(list(config.SEVERITY_LABELS.keys()))
               | df["Accident_Location_A_Chainage_km"].isna()
               | (df["Accident_Location_A_Chainage_km"] < 0)).to_numpy()
    n_inv = int(invalid.sum())
    df = df[~invalid].reset_index(drop=True)
    date = date[~invalid].reset_index(drop=True)
    hhmm = hhmm[~invalid].reset_index(drop=True)
    offset = offset[~invalid]
    note("4 value checks", n_inv, "Checked severity in {1..4} and chainage >= 0",
         "Dropped invalid values (none were found).")

    # 5. Day_of_Week from the date ---------------------------------------------
    df["Day_of_Week_Recorded"] = df["Day_of_Week"]
    df["Day_of_Week"] = (date.dt.dayofweek + 1).to_numpy()  # Monday=1 ... Sunday=7
    note("5 weekday", int((offset != 0).sum()),
         "Replaced Day_of_Week with the weekday derived from Date (Mon=1..Sun=7); kept the original as "
         "Day_of_Week_Recorded",
         "The recorded weekday uses a different convention in 2022-23 than in 2013-18. Using it raw would "
         "silently change the feature's meaning between the train and test periods.")

    # 6. second vehicle ----------------------------------------------------------
    df["Has_Second_Vehicle"] = df["Vehicle_Type_Involved_J_V2"].notna().astype(int)
    n_v2_missing = int(df["Vehicle_Type_Involved_J_V2"].isna().sum())
    df["Vehicle_Type_Involved_J_V2"] = df["Vehicle_Type_Involved_J_V2"].astype("Int64")
    note("6 second vehicle", n_v2_missing,
         "Kept Vehicle_Type_Involved_J_V2 (blank = none recorded) and added a Has_Second_Vehicle flag",
         "Missingness most plausibly means a single-vehicle accident, so it carries information. The model "
         "encodes it as its own 'None' category; models are compared with and without this feature.")

    # 7. categorical types -------------------------------------------------------
    for c in ["Accident_Location_A", "Accident_Location_A_Chainage_km_RoadSide", "Causes_D", "Road_Feature_E",
              "Road_Condition_F", "Weather_Conditions_H", "Vehicle_Type_Involved_J_V1", config.TARGET_COLUMN,
              "Day_of_Week", "Day_of_Week_Recorded"]:
        df[c] = df[c].astype(int)
    note("7 dtypes", 0, "Coded columns stored as integers and treated as categorical (one-hot) by the model",
         "Codes such as weather 1..12 have no numeric order; Accident_Location_A_Chainage_km stays numeric.")

    # 8. time features -----------------------------------------------------------
    df = add_time_features(df, date, hhmm)
    df["Date"] = date.dt.strftime("%Y-%m-%d").to_numpy()
    df["Time_of_Accident"] = [f"{int(h):02d}:{int(m):02d}" for h, m in zip(hhmm["hour"], hhmm["minute"])]
    df["Severity_Label"] = df[config.TARGET_COLUMN].map(config.SEVERITY_LABELS)
    for c in ["Accident_Hour", "Accident_Minute", "Accident_Month", "Accident_Year"]:
        df[c] = df[c].astype(int)
    note("8 time features", len(df), "Added Accident_Hour/Minute/Month/Year and Hour/Month sin-cos",
         "Cyclical encoding keeps 23:00 close to 00:00 and December close to January.")

    # 9. order -------------------------------------------------------------------
    df = df.sort_values(["Date", "Time_of_Accident"], kind="stable").reset_index(drop=True)
    note("9 sort", 0, "Sorted chronologically (Date, then Time)",
         "Required for chronological splitting and time-aware CV.")

    cols = ["Date", "Time_of_Accident", "Day_of_Week", "Day_of_Week_Recorded", "Accident_Hour", "Accident_Minute",
            "Accident_Month", "Accident_Year", "Hour_Sin", "Hour_Cos", "Month_Sin", "Month_Cos",
            "Accident_Location_A", "Accident_Location_A_Chainage_km", "Accident_Location_A_Chainage_km_RoadSide",
            "Road_Feature_E", "Road_Condition_F", "Weather_Conditions_H", "Vehicle_Type_Involved_J_V1",
            "Vehicle_Type_Involved_J_V2", "Has_Second_Vehicle", "Causes_D", config.TARGET_COLUMN, "Severity_Label"]
    return df[cols], pd.DataFrame(log)


# --------------------------------------------------------------------------- #
# 2. Feature pipeline (saved inside the model)
# --------------------------------------------------------------------------- #
class FeatureBuilder(BaseEstimator, TransformerMixin):
    """Turn raw accident fields into model features.

    Input: DataFrame with the raw columns in ``config.REQUIRED_INPUT_FIELDS`` (and optionally the
    second vehicle). Output: DataFrame with ``CAT_BASE`` (strings), ``NUM_COLS`` and, if
    ``use_second_vehicle``, ``CAT_V2``. Stateless - nothing is learned from the data.
    """

    def __init__(self, use_second_vehicle: bool = True):
        self.use_second_vehicle = use_second_vehicle

    def fit(self, X, y=None):
        return self

    def get_feature_names(self):
        return CAT_BASE + NUM_COLS + (CAT_V2 if self.use_second_vehicle else [])

    def transform(self, X):
        X = pd.DataFrame(X).reset_index(drop=True)
        missing = [c for c in config.REQUIRED_INPUT_FIELDS if c not in X.columns]
        if missing:
            raise ValueError(f"Missing required input fields: {missing}")

        date = parse_dates(X["Date"])
        hhmm = parse_times(X["Time_of_Accident"])
        if date.isna().any() or hhmm["hour"].isna().any():
            raise ValueError("Invalid Date or Time_of_Accident value "
                             "(expected dd/mm/YYYY or YYYY-MM-DD and HH:MM).")

        out = add_time_features(pd.DataFrame(index=X.index), date, hhmm)
        out["Day_of_Week"] = _codes_to_str(date.dt.dayofweek + 1, "missing")
        for c in CAT_BASE[1:]:
            out[c] = _codes_to_str(X[c], "missing")
        out["Accident_Location_A_Chainage_km"] = pd.to_numeric(X["Accident_Location_A_Chainage_km"], errors="coerce")
        if self.use_second_vehicle:
            v2 = X["Vehicle_Type_Involved_J_V2"] if "Vehicle_Type_Involved_J_V2" in X.columns else pd.Series(np.nan, index=X.index)
            out["Vehicle_Type_Involved_J_V2"] = _codes_to_str(v2, "None")
            out["Has_Second_Vehicle"] = (out["Vehicle_Type_Involved_J_V2"] != "None").astype(int).astype(str).astype(object)
        return out[self.get_feature_names()]


def build_preprocessor(use_second_vehicle: bool = True) -> ColumnTransformer:
    """Imputation + one-hot encoding for categoricals, imputation + scaling for numerics."""
    cat_cols = CAT_BASE + (CAT_V2 if use_second_vehicle else [])
    cat_pipe = Pipeline([
        ("impute", SimpleImputer(strategy="constant", fill_value="missing")),
        ("onehot", OneHotEncoder(handle_unknown="infrequent_if_exist", min_frequency=10, sparse_output=False)),
    ])
    num_pipe = Pipeline([("impute", SimpleImputer(strategy="median")), ("scale", StandardScaler())])
    return ColumnTransformer([("cat", cat_pipe, cat_cols), ("num", num_pipe, NUM_COLS)], remainder="drop")


def build_model_pipeline(estimator, use_second_vehicle: bool = True) -> Pipeline:
    """Complete pipeline: raw fields -> features -> preprocessing -> estimator."""
    return Pipeline([
        ("features", FeatureBuilder(use_second_vehicle=use_second_vehicle)),
        ("preprocess", build_preprocessor(use_second_vehicle)),
        ("clf", estimator),
    ])
