import hashlib
import json
import logging
import os

from pathlib import Path
from tempfile import NamedTemporaryFile
from uuid import UUID

from fastapi import HTTPException

logger = logging.getLogger(__name__)



def calculate_sha256(file_path: Path) -> str:
    sha256 = hashlib.sha256()

    with file_path.open("rb") as file:

        while True:
            chunk = file.read(64 * 1024)

            if not chunk:
                break

            sha256.update(chunk)

    return sha256.hexdigest()


def read_json_object(
    path: Path,
    missing_detail: str,
    missing_status: int = 404
) -> dict:

    try:
        with path.open("r", encoding="utf-8") as file:
            data = json.load(file)

        if not isinstance(data, dict):
            raise ValueError("Expected JSON object")

        # Reject non-standard numeric values
        json.dumps(data, allow_nan=False)

    except FileNotFoundError:
        raise HTTPException(
            status_code=missing_status,
            detail=missing_detail
        )

    except (OSError, ValueError, RecursionError):
        logger.exception("Failed to read JSON object")

        raise HTTPException(
            status_code=500,
            detail="Stored JSON is invalid or unreadable"
        )

    return data


def validate_reference_hash(value: str) -> None:

    if (
        not isinstance(value, str)
        or len(value) != 64
        or any(
            char not in "0123456789abcdef"
            for char in value
        )
    ):
        raise HTTPException(
            status_code=500,
            detail="Invalid reference hash"
        )


def check_file_hash(
    path: Path,
    expected_hash: str,
    missing_detail: str
) -> tuple[bool, str]:

    validate_reference_hash(expected_hash)

    try:
        current_hash = calculate_sha256(path)

    except FileNotFoundError:
        raise HTTPException(
            status_code=404,
            detail=missing_detail
        )

    except OSError:
        logger.exception("Failed to calculate file hash")

        raise HTTPException(
            status_code=500,
            detail="Integrity check unavailable"
        )

    matches = current_hash == expected_hash

    return matches, current_hash


def verify_pair(
    file_id: UUID,
    expected_file_hash: str,
    expected_report_hash: str | None,
    *,
    upload_dir: Path,
    report_dir: Path
) -> dict:

    log_path = upload_dir / f"{file_id}.log"
    report_path = report_dir / f"{file_id}.json"

    # Verify original log
    file_matches, current_file_hash = check_file_hash(
        log_path,
        expected_file_hash,
        "Log file not found"
    )

    # Older uploads may not have a report
    report_matches = None
    current_report_hash = None

    if expected_report_hash is not None:

        report_matches, current_report_hash = check_file_hash(
            report_path,
            expected_report_hash,
            "Report file not found"
        )

    # True only if both hashes match
    overall_integrity = file_matches and report_matches

    return {
        "file_id": str(file_id),

        "file_integrity": file_matches,
        "report_integrity": report_matches,
        "overall_integrity": overall_integrity,

        "expected_file_sha256": expected_file_hash,
        "current_file_sha256": current_file_hash,

        "expected_report_sha256": expected_report_hash,
        "current_report_sha256": current_report_hash
    }

def write_json_atomic(path: Path, data: dict) -> None:

    temp_path = None

    try:

        with NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=path.parent,
            prefix=f".{path.name}.",
            suffix=".tmp",
            delete=False
        ) as temp:

            temp_path = Path(temp.name)

            json.dump(
                data,
                temp,
                indent=4,
                ensure_ascii=False,
                allow_nan=False
            )

            temp.flush()
            os.fsync(temp.fileno())

        os.replace(temp_path, path)

    finally:

        if temp_path is not None:

            try:
                temp_path.unlink(missing_ok=True)

            except OSError:
                logger.exception(
                    "Failed to remove temporary metadata"
                )