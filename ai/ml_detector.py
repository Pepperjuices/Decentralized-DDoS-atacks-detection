
import json
import joblib
import sklearn

from pathlib import Path
from functools import lru_cache


MODEL_DIR = (
    Path(__file__).resolve().parent
    / "models"
    / "v3"
)


@lru_cache(maxsize=1)
def load_model():

    metadata = json.loads(
        (MODEL_DIR / "metadata.json").read_text(
            encoding="utf-8"
        )
    )

    if metadata["sklearn_version"] != sklearn.__version__:
        raise RuntimeError(
            "Incompatible scikit-learn version"
        )

    model = joblib.load(
        MODEL_DIR / "isolation_forest.joblib"
    )

    if list(model.feature_names_in_) != metadata["features"]:
        raise ValueError("Model features mismatch")

    return model, metadata


def detect_ml_anomalies(features, mode=None):

    model, metadata = load_model()

    if mode is None:
        mode = metadata["default_mode"]

    if mode not in metadata["thresholds"]:
        raise ValueError(f"Unknown detection mode: {mode}")

    threshold = metadata["thresholds"][mode]

    result = features.copy()

    X = result[metadata["features"]]

    result["anomaly_score"] = (
        -model.decision_function(X)
    )

    result["is_anomaly"] = (
        result["anomaly_score"] > threshold
    )

    return result
