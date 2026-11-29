# RoadGuard Live — Highway Safety & Accident Severity Triage Platform

An intelligent highway accident severity classification and incident management platform. RoadGuard analyzes crash scene parameters (location, chainage kilometer marker, road feature, surface condition, weather, and vehicle types involved) to perform real-time medical trauma triage, predict casualty severity, and recommend emergency dispatch protocols.

---

## Key Capabilities

- **Real-Time Crash Triage (ML Engine):** Scikit-learn pipeline transforming raw highway crash data with trigonometric cyclical time features (`Hour_Sin/Cos`, `Month_Sin/Cos`) and predicting casualty severity (`Fatal`, `Grievous Injury`, `Minor Injury`, `No Injury`) with full probability distributions.
- **Incident Registry & Persistence:** SQLite/PostgreSQL persistence using SQLAlchemy ORM to track reported accidents, timestamps, and triage assessments.
- **Highway Blackspot Visualizer:** Linear GIS corridor mapping plotting crash density and severity clusters along national highway chainages.
- **Emergency Dispatch Protocols:** Automated recommendations matching severity tiers (e.g., ALS Trauma Units for Fatal/Grievous vs. BLS/Towing for Minor/No Injury).
- **Interactive Web Dashboard:** Modern, responsive UI with zero external runtime build dependencies.
- **RESTful API Gateway:** FastAPI service with OpenAPI/Swagger documentation, CORS support, and health telemetry.

---

## System Architecture

```
[Highway Patrol / Emergency Dispatcher]
                 │
                 ▼
     [RoadGuard Web Dashboard] (HTTP/REST)
                 │
                 ▼
        [FastAPI Gateway] (src/api.py)
        ├── GET  /health
        ├── POST /api/v1/predict/severity
        ├── POST /api/v1/incidents
        ├── GET  /api/v1/incidents
        └── GET  /api/v1/stats
                 │
     ┌───────────┴───────────┐
     ▼                       ▼
[In-Memory ML Engine]    [Database Engine]
(src/predict.py)         (src/database.py)
 - FeatureBuilder         - SQLite / PostgreSQL
 - Preprocessing Pipe     - incidents table
 - Gradient Boosting      - prediction_logs table
```

---

## Directory Structure

```
roadgaurd/
├── data/
│   ├── raw/
│   │   └── Accidents_data.csv          # Raw highway crash log (8,116 rows)
│   ├── processed/
│   │   └── cleaned_accidents.csv      # Deduplicated & cleaned data (4,051 rows)
│   └── roadguard.db                   # SQLite persistent database
├── frontend/
│   ├── index.html                     # Web dashboard single-page application
│   ├── styles.css                     # Custom animations and styling
│   └── app.js                         # Dynamic UI logic, charts, and API client
├── models/
│   ├── severity_model.joblib          # Serialized scikit-learn pipeline (145 KB)
│   └── model_metadata.json            # Model training metadata & evaluation metrics
├── notebooks/
│   └── RoadGuard_Model_Training.ipynb # 72-cell research notebook (24 models evaluated)
├── reports/
│   ├── figures/                       # Evaluation charts & diagrams
│   └── model_comparison.csv          # Benchmark metrics across all evaluated models
├── src/
│   ├── __init__.py                    # Core package marker
│   ├── config.py                      # Central configuration & paths
│   ├── database.py                    # SQLAlchemy connection & session manager
│   ├── models.py                      # ORM database models (Incident, PredictionAuditLog)
│   ├── schemas.py                     # Pydantic v2 validation models
│   ├── preprocess.py                  # ETL cleaning & FeatureBuilder transformer
│   ├── train.py                       # Headless model training script
│   ├── predict.py                     # Inference validation & probability extraction
│   └── api.py                         # FastAPI routes & static dashboard mount
├── tests/
│   ├── conftest.py                    # Pytest path configuration
│   ├── test_preprocess.py             # Feature engineering tests
│   ├── test_predict.py                # Model inference tests
│   └── test_api.py                    # Endpoint & database integration tests
├── requirements.txt                   # Production dependencies
├── run_app.py                         # Single-command Python launcher
└── run_app.bat                        # Windows 1-click launcher
```

---

## Quick Start Guide

### 1. Prerequisites
- Python 3.12 (or 3.11+)
- Git

### 2. Environment Setup
```bash
# Clone the repository
git clone https://github.com/nagarpradhyum04/roadgaurd.git
cd roadgaurd

# Create and activate virtual environment
python -m venv .venv
source .venv/bin/activate  # On Linux/macOS
.venv\Scripts\activate     # On Windows

# Install dependencies
pip install -r requirements.txt
```

### 3. Launch Application
```bash
# Single-command launcher (auto-verifies database and model)
python run_app.py

# Alternatively, run via Uvicorn directly
uvicorn src.api:app --host 127.0.0.1 --port 8000
```

Once started:
- **Interactive Web Dashboard:** [http://127.0.0.1:8000](http://127.0.0.1:8000)
- **Interactive Swagger API Docs:** [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs)
- **Health Check Endpoint:** [http://127.0.0.1:8000/health](http://127.0.0.1:8000/health)

---

## Model Training & Retraining

To train the pipeline from scratch via the headless CLI:

```bash
# Train Gradient Boosting (Default)
python src/train.py gradient_boosting

# Train Histogram-based Gradient Boosting
python src/train.py hist_gb

# Train Random Forest
python src/train.py random_forest
```

Training automatically saves the fitted pipeline to `models/severity_model.joblib` and writes evaluation metrics to `models/model_metadata.json`.

---

## Running Automated Tests

Run the complete test suite with pytest:

```bash
pytest tests/ -v
```

All 12 unit and integration tests verify:
- Date, time, and cyclical feature extraction
- Model prediction schemas and probability sums
- API health, validation guardrails, and database transactions
- Frontend dashboard delivery

---

## API Reference

### Health Check
`GET /health`
Returns system liveness, model loaded status, and metadata version.

### Quick Severity Triage (Stateless)
`POST /api/v1/predict/severity`
Calculates severity prediction and probability distribution on-the-fly without database persistence.

### Log Highway Incident (Stateful)
`POST /api/v1/incidents`
Evaluates crash severity, saves the incident to the database, and returns the created record with unique ID and timestamp.

### List Historical Incidents
`GET /api/v1/incidents?chainage_min=150&chainage_max=250&severity=Fatal`
Returns paginated incident records with optional spatial and severity filters.

### Safety Dashboard Statistics
`GET /api/v1/stats`
Returns total incident counts, class breakdowns, and top 5 high-risk highway chainage blackspots.
