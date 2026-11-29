"""Central configuration for the RoadGuard ML module (accident severity classification).

All paths are relative to the project root (the folder that contains this file),
so the project runs unchanged on any machine.
"""
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent

# ---- Paths -----------------------------------------------------------------
RAW_DATA_PATH = PROJECT_ROOT / "data" / "raw" / "Accidents_data.csv"
PROCESSED_DATA_PATH = PROJECT_ROOT / "data" / "processed" / "cleaned_accidents.csv"
MODEL_PATH = PROJECT_ROOT / "models" / "severity_model.joblib"
MODEL_METADATA_PATH = PROJECT_ROOT / "models" / "model_metadata.json"
REPORTS_DIR = PROJECT_ROOT / "reports"
FIGURES_DIR = REPORTS_DIR / "figures"
MODEL_COMPARISON_PATH = REPORTS_DIR / "model_comparison.csv"
EVALUATION_REPORT_PATH = REPORTS_DIR / "evaluation_report.md"

# ---- Reproducibility -------------------------------------------------------
RANDOM_STATE = 42

# ---- Target ----------------------------------------------------------------
TARGET_COLUMN = "Accident_Severity_C"
# Dataset codes -> readable labels (mapping supplied by the project owner;
# the CSV ships without a codebook, so the semantics cannot be verified from data).
SEVERITY_LABELS = {1: "Fatal", 2: "Grievous Injury", 3: "Minor Injury", 4: "No Injury"}
# Models are trained on target = code - 1 (0..3) so every library (incl. XGBoost) works.
TARGET_OFFSET = 1

# ---- Chronological split / CV ---------------------------------------------
# Train on accidents before this date, test on accidents from this date on.
# (The data has no records in 2019-2021, so this is also the natural break.)
TEST_START_DATE = "2022-01-01"
N_CV_SPLITS = 5

# ---- Model inputs ----------------------------------------------------------
# Raw columns the saved pipeline expects (the pipeline derives everything else).
REQUIRED_INPUT_FIELDS = [
    "Date",                                      # dd/mm/YYYY or YYYY-MM-DD
    "Time_of_Accident",                          # H:MM or HH:MM
    "Accident_Location_A",
    "Accident_Location_A_Chainage_km",
    "Accident_Location_A_Chainage_km_RoadSide",
    "Road_Feature_E",
    "Road_Condition_F",
    "Weather_Conditions_H",
    "Vehicle_Type_Involved_J_V1",
]
OPTIONAL_INPUT_FIELDS = ["Vehicle_Type_Involved_J_V2"]  # None / missing = no second vehicle recorded
MODEL_INPUT_COLUMNS = REQUIRED_INPUT_FIELDS + OPTIONAL_INPUT_FIELDS

# Columns deliberately NOT used as model inputs
EXCLUDED_FROM_MODEL = {
    "Causes_D": "Cause is typically established after the accident (possible leakage).",
    "Accident_Year": "Test years (2022-23) lie outside the training range; trees cannot extrapolate.",
    "Accident_Minute": "Minutes are heavily rounded (about 11% of records fall on :00) - mostly noise.",
    "Day_of_Week_Recorded": "Recorded code changes convention between 2013-18 and 2022-23; derived from Date instead.",
}

MODEL_VERSION = "1.0.0"
