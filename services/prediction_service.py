import pandas as pd
import numpy as np
from datetime import datetime, timedelta
from database.db import upsert_live_energy, log_prediction
from services.model_manager import model_manager
from services.data_manager import data_manager

class PredictionService:
    _instance = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super(PredictionService, cls).__new__(cls)
        return cls._instance

    def _build_feature_vector(self, target_date, history_series, expected_features):
        """
        Builds the exact 23-feature vector expected by the IIIT Delhi XGBoost model for target_date.
        history_series is a pandas Series indexed by datetime (pd.Timestamp) with Energy_kWh values up to target_date - 1 day.
        """
        target_date = pd.Timestamp(target_date)

        # Values strictly prior to target_date
        past_series = history_series[history_series.index < target_date].sort_index()

        min_required_days = 30 if ('lag_30' in expected_features or 'avg_30' in expected_features) else 7
        if len(past_series) == 0:
            raise ValueError(f"No historical context available prior to {target_date.strftime('%Y-%m-%d')}.")

        if len(past_series) < min_required_days and len(past_series) < 1:
            raise ValueError(f"Insufficient historical context for feature generation. Need at least {min_required_days} days prior to {target_date.strftime('%Y-%m-%d')}, found {len(past_series)} days.")

        # Extract specific lags relative to target_date
        def get_lag(n):
            lag_date = target_date - pd.Timedelta(days=n)
            if lag_date in past_series.index:
                return float(past_series.loc[lag_date])
            # Positional offset fallback from tail
            if len(past_series) >= n:
                return float(past_series.iloc[-n])
            if len(past_series) > 0:
                return float(past_series.iloc[0])
            raise ValueError(f"Missing lag {n} value for date {target_date.strftime('%Y-%m-%d')}")

        lag_1 = get_lag(1)
        lag_2 = get_lag(2)
        lag_3 = get_lag(3)
        lag_7 = get_lag(7)
        lag_14 = get_lag(14)
        lag_21 = get_lag(21)
        lag_30 = get_lag(30)

        # Rolling statistics on recent n days prior to target_date
        tail_3 = past_series.tail(3)
        tail_7 = past_series.tail(7)
        tail_14 = past_series.tail(14)
        tail_30 = past_series.tail(30)

        avg_3 = float(tail_3.mean()) if len(tail_3) > 0 else lag_1
        avg_7 = float(tail_7.mean()) if len(tail_7) > 0 else lag_1
        avg_14 = float(tail_14.mean()) if len(tail_14) > 0 else avg_7
        avg_30 = float(tail_30.mean()) if len(tail_30) > 0 else avg_7

        rolling_mean_7 = avg_7  # Past 7-day rolling average

        std_7 = float(tail_7.std()) if len(tail_7) > 1 else 0.0
        if np.isnan(std_7):
            std_7 = 0.0
        min_7 = float(tail_7.min()) if len(tail_7) > 0 else lag_1
        max_7 = float(tail_7.max()) if len(tail_7) > 0 else lag_1

        # Date & Calendar features for current date
        day = int(target_date.day)
        month = int(target_date.month)
        year = int(target_date.year)
        day_of_week = int(target_date.dayofweek)
        is_weekend = int(1 if day_of_week >= 5 else 0)

        # Cyclical transformations
        dow_sin = float(np.sin(2 * np.pi * day_of_week / 7.0))
        dow_cos = float(np.cos(2 * np.pi * day_of_week / 7.0))
        month_sin = float(np.sin(2 * np.pi * month / 12.0))
        month_cos = float(np.cos(2 * np.pi * month / 12.0))

        # Feature mapping dictionary
        feature_dict = {
            'day': day,
            'month': month,
            'year': year,
            'day_of_week': day_of_week,
            'is_weekend': is_weekend,
            'lag_1': lag_1,
            'lag_2': lag_2,
            'lag_3': lag_3,
            'lag_7': lag_7,
            'lag_14': lag_14,
            'lag_21': lag_21,
            'lag_30': lag_30,
            'avg_3': avg_3,
            'avg_7': avg_7,
            'avg_14': avg_14,
            'avg_30': avg_30,
            'std_7': std_7,
            'min_7': min_7,
            'max_7': max_7,
            'dow_sin': dow_sin,
            'dow_cos': dow_cos,
            'month_sin': month_sin,
            'month_cos': month_cos
        }

        # Check for unexpected missing features
        missing = [col for col in expected_features if col not in feature_dict]
        if missing:
            raise ValueError(f"Incompatible features: Model expects {missing} which cannot be derived from historical context.")

        # Build DataFrame maintaining exact model feature order
        row = [feature_dict[col] for col in expected_features]
        df_row = pd.DataFrame([row], columns=expected_features)

        # Ensure correct dtypes matching model training schema
        int_cols = {'day', 'month', 'year', 'day_of_week', 'is_weekend'}
        for col in expected_features:
            if col in int_cols:
                df_row[col] = df_row[col].astype(int)
            else:
                df_row[col] = df_row[col].astype(float)

        return df_row

    def predict_and_forecast(self, college_id, input_date_str, today_kwh, college_config, base_dir=None, db_path=None):
        """
        1. Validates today_kwh.
        2. Upserts today_kwh into SQLite live_energy_history under the actual current date.
        3. Constructs hybrid history series for target prediction.
        4. Predicts tomorrow's consumption and recursively forecasts next 7 days.
        5. Logs prediction and returns structured JSON response.
        """
        # Validation
        try:
            today_kwh = float(today_kwh)
        except (ValueError, TypeError):
            raise ValueError("Today's energy consumption must be a valid numeric value.")

        if np.isnan(today_kwh) or np.isinf(today_kwh):
            raise ValueError("Today's energy consumption cannot be NaN or infinity.")

        if today_kwh < 0:
            raise ValueError("Today's energy consumption cannot be negative.")

        if not input_date_str:
            input_date_str = datetime.now().strftime('%Y-%m-%d')

        try:
            input_date = datetime.strptime(input_date_str, '%Y-%m-%d')
        except ValueError:
            raise ValueError("Input date must be in 'YYYY-MM-DD' format.")

        # Load Model & Features
        model_entry = model_manager.load_model(college_id, college_config['model_path'], base_dir=base_dir)
        model = model_entry['model']
        expected_features = model_entry['features']

        # Save today's input into SQLite live_energy_history
        upsert_live_energy(college_id, input_date_str, today_kwh, source='manual', db_path=db_path)

        # Get Hybrid Series for Feature Generation
        history_series = data_manager.get_hybrid_series_for_prediction(
            college_id=college_id,
            processed_rel_path=college_config['processed_dataset_path'],
            target_date=input_date_str,
            base_dir=base_dir,
            db_path=db_path
        )

        temp_history = history_series.copy()
        temp_history[pd.Timestamp(input_date)] = today_kwh

        forecast_items = []
        tomorrow_pred = None

        for step in range(1, 8):
            target_date = input_date + timedelta(days=step)
            df_feature = self._build_feature_vector(
                target_date, temp_history, expected_features
            )

            # Point prediction
            raw_pred = model.predict(df_feature)[0]
            pred_kwh = max(0.0, float(raw_pred))

            if step == 1:
                tomorrow_pred = pred_kwh

            pred_date_str = target_date.strftime('%Y-%m-%d')
            day_name = target_date.strftime('%A')

            round_decimals = 4 if pred_kwh < 1.0 else 2
            forecast_items.append({
                'date': pred_date_str,
                'day': day_name,
                'prediction_kwh': round(pred_kwh, round_decimals)
            })

            # Append prediction to temp_history for subsequent step lags
            temp_history[pd.Timestamp(target_date)] = pred_kwh

        # Summary calculations
        round_decimals = 4 if (tomorrow_pred is not None and tomorrow_pred < 1.0) else 2
        forecast_values = [item['prediction_kwh'] for item in forecast_items]
        weekly_total = round(sum(forecast_values), round_decimals)
        weekly_average = round(float(np.mean(forecast_values)), round_decimals)

        peak_item = max(forecast_items, key=lambda x: x['prediction_kwh'])
        lowest_item = min(forecast_items, key=lambda x: x['prediction_kwh'])

        summary = {
            'weekly_total': weekly_total,
            'weekly_average': weekly_average,
            'peak_day': f"{peak_item['day']} ({peak_item['date']})",
            'peak_value': peak_item['prediction_kwh'],
            'lowest_day': f"{lowest_item['day']} ({lowest_item['date']})",
            'lowest_value': lowest_item['prediction_kwh']
        }

        # Internal Prediction Log
        log_prediction(college_id, input_date_str, today_kwh, tomorrow_pred, weekly_total, db_path=db_path)

        tomorrow_date_str = (input_date + timedelta(days=1)).strftime('%Y-%m-%d')
        tomorrow_day_name = (input_date + timedelta(days=1)).strftime('%A')

        return {
            'today': {
                'date': input_date_str,
                'day': input_date.strftime('%A'),
                'energy_kwh': round(today_kwh, round_decimals)
            },
            'tomorrow': {
                'date': tomorrow_date_str,
                'day': tomorrow_day_name,
                'prediction_kwh': round(tomorrow_pred, round_decimals)
            },
            'forecast': forecast_items,
            'summary': summary
        }

# Singleton export
prediction_service = PredictionService()
