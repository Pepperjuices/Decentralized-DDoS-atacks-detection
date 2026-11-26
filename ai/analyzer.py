
from .parser import parse_log_file
from .features import extract_features

from .ml_detector import (
    load_model,
    detect_ml_anomalies
)


def generate_report(result, total_requests, model_name):

    anomalies = []

    for _, row in result.iterrows():

        if not row["is_anomaly"]:
            continue

        anomalies.append({

            "start": row["window_start"].strftime(
                "%Y-%m-%dT%H:%M:%SZ"
            ),

            "end": row["window_end"].strftime(
                "%Y-%m-%dT%H:%M:%SZ"
            ),

            "request_count": int(
                row["request_count"]
            ),

            "reason": "isolation_forest_anomaly"
        })

    return {
        "model": model_name,
        "total_requests": int(total_requests),
        "suspicious": bool(anomalies),
        "anomalies": anomalies
    }


def analyze_log(file_path: str, mode=None) -> dict:

    _, metadata = load_model()

    if mode is None:
        mode = metadata["default_mode"]

    df, invalid_lines = parse_log_file(file_path)

    features = extract_features(
        df,
        window_seconds=metadata["window_seconds"]
    )

    result = detect_ml_anomalies(
        features,
        mode=mode
    )

    return generate_report(
        result,
        len(df),
        f'{metadata["model"]}_{mode}'
    )
