from .parser import parse_log_file
from .features import extract_features
from .config import THRESHOLD, WINDOW_SECONDS

def detect_anomalies(features, threshold):

    result = features.copy()

    result["is_anomaly"] = (
        result["request_count"] > threshold
    )

    return result


def generate_report(result, total_requests):

    anomalies = []

    for _, row in result.iterrows():

        if not row["is_anomaly"]:
            continue

        anomaly = {
            "start": row["window_start"].strftime(
                "%Y-%m-%dT%H:%M:%SZ"
            ),

            "end": row["window_end"].strftime(
                "%Y-%m-%dT%H:%M:%SZ"
            ),

            "request_count": int(
                row["request_count"]
            ),

            "reason": "abnormal_request_rate"
        }

        anomalies.append(anomaly)

    report = {
        "model": "statistical_v1",

        "total_requests": int(total_requests),

        "suspicious": bool(anomalies),

        "anomalies": anomalies
    }

    return report



def analyze_log(file_path: str) -> dict:

    df, invalid_lines = parse_log_file(file_path)

    features = extract_features(
        df,
        window_seconds=WINDOW_SECONDS
    )

    result = detect_anomalies(
        features,
        THRESHOLD
    )

    report = generate_report(
        result,
        len(df)
    )

    return report
