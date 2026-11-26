
def analyze_log(file_path: str) -> dict:
    """
    Temporary analyzer for backend integration testing.
    Does not perform real DDoS detection.
    """

    return {
        "model": "mock",
        "total_requests": 0,
        "suspicious": False,
        "anomalies": []
    }
