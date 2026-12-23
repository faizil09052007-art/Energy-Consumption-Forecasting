import os
import json
import logging
from datetime import datetime

try:
    from flask import Flask, jsonify, request, render_template  # pyright: ignore[reportMissingImports]
except ImportError:  # pragma: no cover - handled at runtime when Flask is not installed
    class Flask:  # type: ignore[no-redef]
        def __init__(self, *args, **kwargs):
            self.args = args
            self.kwargs = kwargs

        def route(self, *args, **kwargs):
            def decorator(func):
                return func
            return decorator

        def run(self, *args, **kwargs):
            raise RuntimeError("Flask is not installed. Please install the project dependencies.")

    def jsonify(*args, **kwargs):
        raise RuntimeError("Flask is not installed. Please install the project dependencies.")

    class _RequestProxy:
        @staticmethod
        def get_json(*args, **kwargs):
            raise RuntimeError("Flask is not installed. Please install the project dependencies.")

        @property
        def args(self):
            raise RuntimeError("Flask is not installed. Please install the project dependencies.")

    request = _RequestProxy()

    def render_template(*args, **kwargs):
        raise RuntimeError("Flask is not installed. Please install the project dependencies.")

from database.db import init_db
from services.model_manager import model_manager
from services.data_manager import data_manager
from services.prediction_service import prediction_service
from services.recommendation_service import recommendation_service

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s [%(levelname)s] %(name)s: %(message)s')
logger = logging.getLogger(__name__)

app = Flask(__name__, template_folder='templates', static_folder='static')

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CONFIG_PATH = os.path.join(BASE_DIR, 'config', 'colleges.json')


def get_current_date_context():
    """Return the actual server-local calendar date for the live dashboard."""
    now = datetime.now()
    return {
        'date': now.strftime('%Y-%m-%d'),
        'display': now.strftime('%d %b %Y')
    }


# Initialize DB on server start
init_db()

def load_colleges_config():
    if not os.path.exists(CONFIG_PATH):
        raise FileNotFoundError(f"Colleges configuration file not found at: '{CONFIG_PATH}'")
    with open(CONFIG_PATH, 'r') as f:
        return json.load(f)

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/api/colleges', methods=['GET'])
def get_colleges():
    try:
        colleges = load_colleges_config()
        college_list = []
        for cid, info in colleges.items():
            college_list.append({
                "college_id": info["college_id"],
                "college_name": info["college_name"],
                "full_name": info["full_name"],
                "location": info["location"],
                "metrics": info["metrics"]
            })
        return jsonify({"colleges": college_list}), 200
    except Exception as e:
        logger.error(f"Error fetching colleges list: {e}")
        return jsonify({"error": "Failed to load colleges list"}), 500

@app.route('/api/college/<college_id>/details', methods=['GET'])
def get_college_details(college_id):
    try:
        colleges = load_colleges_config()
        if college_id not in colleges:
            return jsonify({"error": f"College '{college_id}' not found in registry."}), 404

        info = colleges[college_id]
        
        # Use the actual current calendar date for the live dashboard.
        today_context = get_current_date_context()
        current_date_str = today_context['date']
        current_date_display = today_context['display']

        # Today's live entry if already submitted
        today_entry = data_manager.get_live_entry_for_date(college_id, current_date_str, db_path=os.path.join(BASE_DIR, 'database', 'energy_app.db'))

        # Live operational history from SQLite
        live_history = data_manager.get_live_history(college_id, limit=90, db_path=os.path.join(BASE_DIR, 'database', 'energy_app.db'))

        # Baseline averages
        averages = data_manager.get_baseline_averages(college_id, info['processed_dataset_path'], base_dir=BASE_DIR, db_path=os.path.join(BASE_DIR, 'database', 'energy_app.db'))

        # Latest historical dataset record
        latest_historical = data_manager.get_latest_historical_record(college_id, info['processed_dataset_path'], base_dir=BASE_DIR)

        return jsonify({
            "college": {
                "college_id": info["college_id"],
                "college_name": info["college_name"],
                "full_name": info["full_name"],
                "location": info["location"]
            },
            "current_date": current_date_str,
            "current_date_display": current_date_display,
            "today_entry": today_entry,
            "live_history": live_history,
            "has_live_history": len(live_history) > 0,
            "latest_historical": latest_historical,
            "metrics": info["metrics"],
            "averages": averages
        }), 200

    except FileNotFoundError as fnf:
        logger.error(f"File not found error: {fnf}")
        return jsonify({"error": f"Model or dataset file for '{college_id}' could not be located."}), 404
    except Exception as e:
        logger.error(f"Error loading college details for '{college_id}': {e}")
        return jsonify({"error": "Failed to load college details"}), 500

@app.route('/api/college/<college_id>/predict', methods=['POST'])
def predict_energy(college_id):
    try:
        colleges = load_colleges_config()
        if college_id not in colleges:
            return jsonify({"error": f"College '{college_id}' not found in registry."}), 404

        college_config = colleges[college_id]

        data = request.get_json()
        if not data:
            return jsonify({"error": "Missing JSON request body."}), 400

        # Input date defaults to the actual current server-local date.
        input_date_str = data.get('date')
        if not input_date_str:
            input_date_str = get_current_date_context()['date']

        today_kwh = data.get('today_kwh')
        if today_kwh is None:
            return jsonify({"error": "Missing required field 'today_kwh'."}), 400

        # Execute prediction and recursive 7-day forecast
        pred_result = prediction_service.predict_and_forecast(
            college_id=college_id,
            input_date_str=input_date_str,
            today_kwh=today_kwh,
            college_config=college_config,
            base_dir=BASE_DIR,
            db_path=os.path.join(BASE_DIR, 'database', 'energy_app.db')
        )

        # Baseline averages
        averages = data_manager.get_baseline_averages(college_id, college_config['processed_dataset_path'], base_dir=BASE_DIR, db_path=os.path.join(BASE_DIR, 'database', 'energy_app.db'))

        # Energy recommendations
        recommendation = recommendation_service.generate_recommendations(
            tomorrow_kwh=pred_result['tomorrow']['prediction_kwh'],
            summary=pred_result['summary'],
            historical_averages=averages
        )

        response_payload = {
            "college": {
                "college_id": college_config["college_id"],
                "college_name": college_config["college_name"],
                "full_name": college_config["full_name"]
            },
            "today": pred_result['today'],
            "tomorrow": pred_result['tomorrow'],
            "forecast": pred_result['forecast'],
            "summary": pred_result['summary'],
            "metrics": college_config["metrics"],
            "recommendation": recommendation
        }

        return jsonify(response_payload), 200

    except FileNotFoundError as fnf:
        logger.error(f"Missing file error for '{college_id}': {fnf}")
        return jsonify({"error": f"Required model or dataset file for '{college_id}' was not found on the server."}), 404
    except ValueError as ve:
        logger.warning(f"Validation error for '{college_id}': {ve}")
        return jsonify({"error": str(ve)}), 400
    except KeyError as ke:
        logger.error(f"Configuration key error: {ke}")
        return jsonify({"error": f"Missing key in configuration: {ke}"}), 422
    except RuntimeError as re:
        logger.error(f"Runtime processing error: {re}")
        return jsonify({"error": str(re)}), 500
    except Exception as e:
        logger.error(f"Unhandled server error during prediction for '{college_id}': {e}")
        return jsonify({"error": "An unexpected error occurred while generating the energy forecast."}), 500

@app.route('/api/college/<college_id>/training-history', methods=['GET'])
def get_training_history(college_id):
    try:
        colleges = load_colleges_config()
        if college_id not in colleges:
            return jsonify({"error": f"College '{college_id}' not found in registry."}), 404

        info = colleges[college_id]
        range_str = request.args.get('range', '90d').lower()

        series = data_manager.get_training_history_series(college_id, info['processed_dataset_path'], range_str=range_str, base_dir=BASE_DIR)
        return jsonify({
            "range": range_str,
            "training_series": series
        }), 200
    except Exception as e:
        logger.error(f"Error loading training history for '{college_id}': {e}")
        return jsonify({"error": "Failed to load training history"}), 500

if __name__ == '__main__':
    # Pre-load all registered models on startup
    try:
        colleges = load_colleges_config()
        for cid, cfg in colleges.items():
            try:
                model_manager.load_model(cid, cfg['model_path'], base_dir=BASE_DIR)
                logger.info(f"Pre-loaded model for '{cid}' successfully on startup.")
            except Exception as me:
                logger.warning(f"Could not pre-load model for '{cid}': {me}")
    except Exception as e:
        logger.warning(f"Startup model pre-loading warning: {e}")

    app.run(host='127.0.0.1', port=5000, debug=True)
