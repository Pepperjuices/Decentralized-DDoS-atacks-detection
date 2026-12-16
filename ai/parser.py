import re
import pandas as pd
from pathlib import Path
from datetime import datetime, timezone

LOG_PATTERN = re.compile('^(?P<ip>\\S+) \\S+ \\S+ \\[(?P<timestamp>[^\\]]+)\\] "(?P<method>\\S+) (?P<path>\\S+) HTTP/[\\d.]+" (?P<status>\\d{3}) (?P<bytes>\\d+) "[^"]*" "[^"]*"$')

def parse_log_line(line):

    match = LOG_PATTERN.fullmatch(line.strip())

    if match is None:
        return None

    data = match.groupdict()

    try:
        data["timestamp"] = datetime.strptime(
            data["timestamp"],
            "%d/%b/%Y:%H:%M:%S %z"
        ).astimezone(timezone.utc)

        data["status"] = int(data["status"])
        data["bytes"] = int(data["bytes"])

    except ValueError:
        return None

    return data


def parse_log_file(file_path):

    file_path = Path(file_path)

    if not file_path.is_file():
        raise FileNotFoundError(file_path)

    if file_path.stat().st_size > 10 * 1024 * 1024:
        raise ValueError("File exceeds 10 MB")

    records = []
    invalid_lines = 0

    with file_path.open("r", encoding="utf-8") as file:

        for line in file:

            record = parse_log_line(line)

            if record is None:
                invalid_lines += 1
            else:
                records.append(record)

    if not records:
        raise ValueError("No valid log records")

    df = pd.DataFrame(records)

    df = df.sort_values("timestamp")
    df = df.reset_index(drop=True)

    return df, invalid_lines
