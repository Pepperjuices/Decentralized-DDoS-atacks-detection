import pandas as pd

def extract_features(df, window_seconds=10):

    df = df.copy()

    df["window_start"] = (
        df["timestamp"].dt.floor(
            f"{window_seconds}s"
        )
    )

    records = []

    for window_start, group in df.groupby("window_start"):

        request_count = len(group)

        features = {
            "window_start": window_start,

            "window_end": window_start + pd.Timedelta(
                seconds=window_seconds
            ),

            "request_count": request_count,

            "requests_per_second":
                request_count / window_seconds,

            "unique_ips":
                group["ip"].nunique(),

            "max_requests_per_ip":
                group["ip"].value_counts().max(),

            "error_rate":
                group["status"].between(400, 599).mean(),

            "unique_urls":
                group["path"].nunique()
        }

        records.append(features)

    return pd.DataFrame(records)
