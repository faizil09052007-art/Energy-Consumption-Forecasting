import os
import joblib
import pickle
import logging

logger = logging.getLogger(__name__)

class ModelManager:
    _instance = None
    _model_cache = {}

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super(ModelManager, cls).__new__(cls)
        return cls._instance

    def load_model(self, college_id, model_rel_path, base_dir=None):
        """
        Loads and caches the trained model and feature list for a college.
        """
        if college_id in self._model_cache:
            return self._model_cache[college_id]

        if base_dir is None:
            base_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))

        abs_model_path = os.path.join(base_dir, model_rel_path) if not os.path.isabs(model_rel_path) else model_rel_path

        if not os.path.exists(abs_model_path):
            raise FileNotFoundError(f"Model file not found at path: '{abs_model_path}' for college '{college_id}'")

        try:
            # Detect model format based on extension
            if abs_model_path.endswith('.json') or abs_model_path.endswith('.ubj'):
                import xgboost as xgb
                model = xgb.XGBRegressor()
                model.load_model(abs_model_path)
                features = getattr(model, 'feature_names_in_', None)
                if features is None or len(features) == 0:
                    features = model.get_booster().feature_names
            else:
                # Try joblib first, fallback to pickle
                try:
                    obj = joblib.load(abs_model_path)
                except Exception:
                    with open(abs_model_path, 'rb') as f:
                        obj = pickle.load(f)

                if isinstance(obj, dict):
                    model = obj.get('model')
                    features = obj.get('features') or obj.get('feature_names')
                else:
                    model = obj
                    features = getattr(model, 'feature_names_in_', None)

            if model is None:
                raise ValueError(f"Could not extract model object from '{abs_model_path}'")

            if features is not None:
                try:
                    features = list(features)
                except Exception:
                    pass

            if features is None or len(features) == 0:
                if hasattr(model, 'feature_names_in_'):
                    features = list(model.feature_names_in_)
                elif hasattr(model, 'get_booster'):
                    features = list(model.get_booster().feature_names or [])

            if features is None or len(features) == 0:
                raise ValueError(f"Could not extract feature list from model at '{abs_model_path}'")

            # Convert features to list of strings
            features = [str(f) for f in features]

            cache_entry = {
                'model': model,
                'features': features,
                'feature_count': len(features)
            }

            self._model_cache[college_id] = cache_entry
            logger.info(f"Successfully loaded and cached model for '{college_id}' with {len(features)} features.")
            return cache_entry

        except Exception as e:
            logger.error(f"Error loading model for college '{college_id}': {e}")
            raise RuntimeError(f"Failed to load or validate model for '{college_id}': {str(e)}")

    def get_model(self, college_id):
        if college_id in self._model_cache:
            return self._model_cache[college_id]['model']
        raise KeyError(f"Model for college '{college_id}' is not loaded.")

    def get_features(self, college_id):
        if college_id in self._model_cache:
            return self._model_cache[college_id]['features']
        raise KeyError(f"Features for college '{college_id}' are not loaded.")

# Singleton export
model_manager = ModelManager()
