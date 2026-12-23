# AI-Based Energy Consumption Forecasting System

Software-based campus electricity consumption analytics and forecasting web application powered by Python, Flask, XGBoost, and SQLite, using the IIIT Delhi electricity consumption dataset.

## Project Scope

- **Dataset:** IIIT Delhi historical daily electricity consumption (`data/iiit_delhi/processed/daily_energy.csv`, 1,560 daily records from `2013-08-10` to `2017-12-30`).
- **Model:** Pre-trained XGBoost regression model (`models/iiit_delhi_model.pkl`) using 23 calendar, lag, and rolling statistical features.
- **Persistence:** SQLite (`database/energy_app.db`) stores user-entered daily consumption readings (`live_energy_history`) and prediction logs (`prediction_logs`) without modifying the original IIIT Delhi CSV.

## Project Structure

```
d:/project x/
├── app.py                      # Flask server & REST API routes
├── requirements.txt            # Python dependencies
├── config/
│   └── colleges.json           # Registered dataset & model configuration (IIIT Delhi)
├── data/
│   └── iiit_delhi/
│       ├── raw/
│       │   └── all_buildings_power.csv
│       └── processed/
│           └── daily_energy.csv
├── database/
│   ├── db.py                   # SQLite schema & CRUD helpers
│   └── energy_app.db           # SQLite persistence database
├── models/
│   └── iiit_delhi_model.pkl    # Trained 23-feature XGBoost model
├── services/
│   ├── data_manager.py         # Read-only CSV loader & SQLite history merger
│   ├── model_manager.py        # Model loading & in-memory caching
│   ├── prediction_service.py   # 23-feature builder & 7-day recursive forecasting
│   └── recommendation_service.py # Baseline comparison & energy-saving advice
├── templates/
│   └── index.html              # Energy analytics dashboard template
└── static/
    ├── css/style.css           # Clean responsive stylesheet
    └── js/main.js              # Dashboard controller & Chart.js rendering
```

## Setup & Running

1. Install dependencies:
   ```bash
   python -m pip install -r requirements.txt
   ```
2. Start the Flask server:
   ```bash
   python app.py
   ```
3. Open `http://127.0.0.1:5000` in your browser.

## REST API Endpoints

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/` | `GET` | Serves the main energy forecasting dashboard |
| `/api/colleges` | `GET` | Returns registered datasets (`iiit_delhi`) |
| `/api/college/<college_id>/details` | `GET` | Returns overview averages, latest entries, and model metrics |
| `/api/college/<college_id>/training-history?range=90d` | `GET` | Returns historical IIIT Delhi daily consumption (`30d`, `90d`, `1y`, `all`) |
| `/api/college/<college_id>/predict` | `POST` | Validates input, saves to SQLite, and returns tomorrow's + 7-day forecast & recommendation |
