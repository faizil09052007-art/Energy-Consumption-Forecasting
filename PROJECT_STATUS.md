# Project Status — AI-Based Energy Consumption Forecasting System

## Overview
Clean, software-only campus energy consumption forecasting application built with Python, Flask, XGBoost, SQLite, and Chart.js.

- **Dataset:** IIIT Delhi historical daily electricity consumption (`data/iiit_delhi/processed/daily_energy.csv`, 1,560 records).
- **Model:** Pre-trained XGBoost regressor (`models/iiit_delhi_model.pkl`, 23 features).
- **Database:** SQLite (`database/energy_app.db`) for user-entered daily readings and prediction history.

## Model Evaluation Metrics (IIIT Delhi)
- **MAE:** `78.66 kWh`
- **RMSE:** `104.99 kWh`
- **R² Score:** `0.8102`
- **MAPE:** `8.30%`
- **Accuracy (100% − MAPE):** `91.70%`

## Dashboard Sections
- **Header:** Project title, campus subtitle, simple navigation, and optional Model Info dialog.
- **Energy Overview:** Latest recorded consumption (with date and source), 7-day average, and 30-day average.
- **Historical Energy Consumption:** Interactive daily chart with `30 Days`, `90 Days`, `1 Year`, and `All Data` filters.
- **Energy Prediction:** Date input, today's consumption input (kWh), validation, and loading state.
- **Prediction Results:** Tomorrow's predicted consumption, 7-day forecast chart, and responsive 7-day table.
- **Energy Recommendation:** `HIGH`, `NORMAL`, or `LOW` status against the 30-day baseline with actionable advice.
