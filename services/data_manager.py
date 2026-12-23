import os
import pandas as pd
import numpy as np
from datetime import datetime, timedelta
from database.db import get_live_energy_history, get_live_entry_for_date

class DataManager:
    _instance = None
    _csv_cache = {}

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super(DataManager, cls).__new__(cls)
        return cls._instance

    def load_training_csv(self, college_id, processed_rel_path, base_dir=None):
        """
        Loads the read-only training reference CSV dataset for a college.
        Caches in memory to prevent repeated disk reads.
        """
        if college_id in self._csv_cache:
            return self._csv_cache[college_id].copy()

        if base_dir is None:
            base_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))

        abs_path = os.path.join(base_dir, processed_rel_path) if not os.path.isabs(processed_rel_path) else processed_rel_path

        if not os.path.exists(abs_path):
            raise FileNotFoundError(f"Training reference dataset not found at: '{abs_path}' for college '{college_id}'")

        df = pd.read_csv(abs_path)
        if 'Energy_kWh' not in df.columns and 'daily_energy_kwh' in df.columns:
            df['Energy_kWh'] = df['daily_energy_kwh']

        if 'date' not in df.columns or 'Energy_kWh' not in df.columns:
            raise ValueError(f"CSV at '{abs_path}' must contain 'date' and 'Energy_kWh' (or 'daily_energy_kwh') columns.")

        df['date'] = pd.to_datetime(df['date']).dt.strftime('%Y-%m-%d')
        df['Energy_kWh'] = pd.to_numeric(df['Energy_kWh'], errors='coerce')
        df = df.dropna(subset=['date', 'Energy_kWh'])
        df = df.sort_values('date').reset_index(drop=True)

        self._csv_cache[college_id] = df
        return df.copy()

    def get_live_history(self, college_id, limit=None, db_path=None):
        """
        Retrieves real live operational energy entries from SQLite.
        """
        return get_live_energy_history(college_id, limit=limit, db_path=db_path)

    def get_live_entry_for_date(self, college_id, date_str, db_path=None):
        """
        Retrieves live energy entry for a specific date if user submitted it.
        """
        return get_live_entry_for_date(college_id, date_str, db_path=db_path)

    def get_hybrid_series_for_prediction(self, college_id, processed_rel_path, target_date, base_dir=None, db_path=None):
        """
        Builds a prediction-ready history series that keeps live operational data separate from
        the training/reference dataset. Real SQLite values are preferred; missing historic lag
        context is backfilled with the read-only training CSV only as an internal bootstrap aid.
        The user never sees this reference fill as live current-date operational history.
        """
        target_dt = pd.Timestamp(target_date)
        
        # Load reference training data
        df_ref = self.load_training_csv(college_id, processed_rel_path, base_dir=base_dir)
        ref_values = df_ref['Energy_kWh'].values
        ref_dict = dict(zip(pd.to_datetime(df_ref['date']), df_ref['Energy_kWh']))
        
        # Query real live operational data from SQLite
        live_entries = get_live_energy_history(college_id, db_path=db_path)
        live_dict = {}
        if live_entries:
            for entry in live_entries:
                try:
                    dt_key = pd.Timestamp(entry['date'])
                    live_dict[dt_key] = float(entry['energy_kwh'])
                except Exception:
                    pass

        # We construct a dictionary of dates for at least 45 days prior to target_dt
        combined_dict = {}
        
        for lag in range(1, 45):
            past_dt = target_dt - pd.Timedelta(days=lag)
            
            if past_dt in live_dict:
                # Real live operational value
                combined_dict[past_dt] = live_dict[past_dt]
            elif past_dt in ref_dict:
                # Exact date match from reference training dataset
                combined_dict[past_dt] = float(ref_dict[past_dt])
            else:
                # Controlled bootstrap lookup from reference data (tail offset or seasonal index)
                ref_idx = max(0, len(ref_values) - lag)
                combined_dict[past_dt] = float(ref_values[ref_idx])

        # Convert to sorted pandas Series
        series = pd.Series(combined_dict).sort_index()
        return series

    def get_baseline_averages(self, college_id, processed_rel_path, base_dir=None, db_path=None):
        """
        Calculates recent 7-day and 30-day baseline averages for recommendations.
        Uses live data if available, combined with reference data for initial period.
        """
        target_date = datetime.now().strftime('%Y-%m-%d')
        series = self.get_hybrid_series_for_prediction(college_id, processed_rel_path, target_date, base_dir=base_dir, db_path=db_path)
        
        avg_7 = float(series.tail(7).mean())
        avg_30 = float(series.tail(30).mean())

        return {
            'average_7': round(avg_7, 2),
            'average_30': round(avg_30, 2)
        }

    def get_training_history_series(self, college_id, processed_rel_path, range_str='90d', base_dir=None):
        """
        Returns reference training data records for optional training analytics view.
        """
        df = self.load_training_csv(college_id, processed_rel_path, base_dir=base_dir)

        if range_str == '30d':
            df = df.tail(30)
        elif range_str == '90d':
            df = df.tail(90)
        elif range_str == '1y':
            df = df.tail(365)
        elif range_str == 'all':
            pass
        else:
            df = df.tail(90)

        return df.to_dict(orient='records')

    def get_latest_historical_record(self, college_id, processed_rel_path, base_dir=None):
        """
        Returns the most recent record from the read-only historical dataset.
        """
        df = self.load_training_csv(college_id, processed_rel_path, base_dir=base_dir)
        if df.empty:
            return None
        last_row = df.iloc[-1]
        return {
            'date': str(last_row['date']),
            'energy_kwh': round(float(last_row['Energy_kWh']), 2),
            'source': 'historical'
        }

# Singleton export
data_manager = DataManager()
