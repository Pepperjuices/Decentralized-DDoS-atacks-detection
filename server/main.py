from fastapi import FastAPI, UploadFile, HTTPException
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4, UUID
import hashlib
import json
import logging
import os
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse

logger = logging.getLogger(__name__)



app = FastAPI(
    title="DDoS Log Audit",
    max_body_size=11 * 1024 * 1024,
    form_limits={
        "max_files": 1,
        "max_fields": 0
    }
)

STATIC_DIR = Path(__file__).resolve().parent / "static"

app.mount(
    "/static",
    StaticFiles(directory=STATIC_DIR),
    name="static"
)

BASE_DIR = Path(__file__).resolve().parent.parent
UPLOAD_DIR = BASE_DIR / "data" / "uploads"
REPORT_DIR = BASE_DIR / "data" / "reports"

MAX_FILE_SIZE = 10*1024*1024

METADATA_DIR = BASE_DIR / "data" / "metadata"

METADATA_DIR.mkdir(
    mode=0o700,
    parents=True,
    exist_ok=True
)

UPLOAD_DIR.mkdir(
    mode=0o700,
    parents=True,
    exist_ok=True
)

REPORT_DIR.mkdir(
    mode=0o700,
    parents=True,
    exist_ok=True
)

###AI SETUP

AI_MODE = os.getenv("AI_MODE", "mock")

if AI_MODE == "mock":
    from server.mock_analyzer import analyze_log

elif AI_MODE == "real":
    from ai.analyzer import analyze_log

else:
    raise RuntimeError("Invalid AI_MODE")

###BLOCKCHAIN SETUP

BLOCKCHAIN_MODE = os.getenv(
    "BLOCKCHAIN_MODE",
    "off"
)

if BLOCKCHAIN_MODE == "mock":

    from server.mock_blockchain import (
        register_audit,
        get_audit,
        MOCK_SESSION_ID
    )

elif BLOCKCHAIN_MODE == "off":

    pass

else:

    raise RuntimeError(
        "Invalid BLOCKCHAIN_MODE"
    )



def calculate_sha256(file_path: Path) -> str:
    sha256 = hashlib.sha256()

    with file_path.open("rb") as file:

        while True:
            chunk = file.read(64 * 1024)

            if not chunk:
                break

            sha256.update(chunk)

    return sha256.hexdigest()

def validate_report(report: dict) -> None:

    if not isinstance(report, dict):
        raise ValueError("Report must be a dictionary")

    if not isinstance(report.get("model"), str):
        raise ValueError("Invalid model field")

    if not report["model"].strip():
        raise ValueError("Empty model field")

    total_requests = report.get("total_requests")

    if type(total_requests) is not int or total_requests < 0:
        raise ValueError("Invalid total_requests field")

    if not isinstance(report.get("suspicious"), bool):
        raise ValueError("Invalid suspicious field")

    anomalies = report.get("anomalies")

    if not isinstance(anomalies, list):
        raise ValueError("Invalid anomalies field")

    for anomaly in anomalies:

        if not isinstance(anomaly, dict):
            raise ValueError("Invalid anomaly")

        for field in ("start", "end", "reason"):
            if not isinstance(anomaly.get(field), str):
                raise ValueError(f"Invalid anomaly field: {field}")

        count = anomaly.get("request_count")

        if type(count) is not int or count < 0:
            raise ValueError("Invalid request_count")

def register_mock_audit(
    file_hash: str,
    report_hash: str
) -> dict | None:

    if BLOCKCHAIN_MODE == "off":
        return None

    try:

        result = register_audit(
            file_hash,
            report_hash
        )

        return {
            "status": "simulated_success",
            "session_id": MOCK_SESSION_ID,
            **result
        }

    except Exception:

        logger.exception(
            "Mock blockchain registration failed"
        )

        return {
            "status": "simulated_failed",
            "session_id": MOCK_SESSION_ID,
            "audit_id": None,
            "transaction_hash": None,
            "block_number": None
        }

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

def load_metadata(
    file_id: UUID,
    missing_status: int = 404
) -> dict:

    metadata_path = METADATA_DIR / f"{file_id}.json"

    metadata = read_json_object(
        metadata_path,
        "Metadata not found",
        missing_status=missing_status
    )

    if metadata.get("file_id") != str(file_id):
        raise HTTPException(
            status_code=500,
            detail="Metadata ID mismatch"
        )

    return metadata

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
    expected_report_hash: str | None
) -> dict:

    log_path = UPLOAD_DIR / f"{file_id}.log"
    report_path = REPORT_DIR / f"{file_id}.json"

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



@app.get("/")
def health_check():
    return {"status": "Server is running"}

@app.get("/ui", include_in_schema=False)
def web_interface():
    return FileResponse(
        STATIC_DIR / "index.html",
        media_type="text/html"
    )

@app.get("/api/info")
def whata_dog_doin():
    return {"project": "DDoS Log Audit",
            "version": "0.1.0",
            "component": "backend",
            "ai_mode": "real",
            "blockchain_mode": "mock"
            }

@app.post("/api/upload", status_code=201)
def upload_log(file: UploadFile):
    #Исходное имя (любимое мое, твое имечко)
    original_filename = file.filename or ""
    #Проверяем РАСШИРЕНИЕ ТЕРРИТОРИИ
    if Path(original_filename).suffix.lower() != ".log":
        raise HTTPException(
            status_code=400,
            detail="!!!Only .log files are allowed!!!"
        )
    #Скока байт в файлике
    content = file.file.read(MAX_FILE_SIZE + 1)
    #Проверяем размерчик
    if len(content) > MAX_FILE_SIZE:
        raise HTTPException(
            status_code=413,
            detail="UGH, file is too heavy"
        )
    #А вдруг пустой, проверим
    if not content.strip():
        raise HTTPException(
            status_code=400,
            detail="Why u try to upload EMPTY file, muffinhead?"
        )
    #Базовая проверка содержимого
    try:
        content.decode("utf-8")
    except UnicodeDecodeError:
        raise HTTPException(
            status_code=400,
            detail="UTF-8 text, please"
        )

    if b"\x00" in content:
        raise HTTPException(
            status_code=400,
            detail="Invalid log content (any error that i didnt handle ;3)"
        )

    #Генерим идентификатор
    

    file_id = str(uuid4())

    destination = UPLOAD_DIR / f"{file_id}.log"
    report_path = REPORT_DIR / f"{file_id}.json"
    metadata_path = METADATA_DIR / f"{file_id}.json"

    uploaded_at = datetime.now(timezone.utc).isoformat()

    created_paths = []

    try:
        # 1. Save original log
        with destination.open("xb") as output:
            created_paths.append(destination)
            output.write(content)

        # 2. Calculate original file hash
        file_hash = calculate_sha256(destination)

        # 3. Call AI analyzer
        report = analyze_log(str(destination))

        # 4. Validate report structure
        validate_report(report)

        if (report["model"] == "mock") != (AI_MODE == "mock"):
            raise ValueError("Analyzer mode mismatch")

        # 5. Check that analyzer did not modify the log
        if calculate_sha256(destination) != file_hash:
            raise ValueError("Analyzer modified original log")

        # 6. Save JSON report
        with report_path.open("x", encoding="utf-8") as output:
            created_paths.append(report_path)

            json.dump(
                report,
                output,
                indent=4,
                ensure_ascii=False,
                allow_nan=False
            )

        # 7. Calculate report hash
        report_hash = calculate_sha256(report_path)

        # Test blockchain registration
        mock_audit = register_mock_audit(
            file_hash,
            report_hash
        )

        # 8. Create metadata
        metadata = {
            "file_id": file_id,
            "original_filename": original_filename,
            "file_sha256": file_hash,
            "report_sha256": report_hash,
            "size_bytes": len(content),
            "uploaded_at": uploaded_at,
            "analysis_mode": AI_MODE,

            "blockchain_mode": BLOCKCHAIN_MODE,
            "mock_audit": mock_audit,

            "audit_status": "pending",
            "audit_id": None,
            "transaction_hash": None,
            "block_number": None
        }

        # 9. Save metadata
        with metadata_path.open("x", encoding="utf-8") as output:
            created_paths.append(metadata_path)

            json.dump(
                metadata,
                output,
                indent=4,
                ensure_ascii=False,
                allow_nan=False
            )

    except Exception:
        logger.exception("Upload processing failed")

        # Roll back files created by this request
        for path in reversed(created_paths):
            try:
                path.unlink(missing_ok=True)
            except OSError:
                logger.exception("Failed to clean up file")

        raise HTTPException(
            status_code=500,
            detail="Upload processing failed"
        )

    return {
        "status": "uploaded",
        **metadata,
        "report": report
    }

@app.get("/api/storage")
def check_vault():
    return{
        "total_files": sum(1 for entry in UPLOAD_DIR.iterdir() if entry.is_file())
    }


@app.get("/api/verify-local/{file_id}")
def verify_local(file_id: UUID):
    log_path = UPLOAD_DIR / f"{file_id}.log"

    if not log_path.is_file():
        raise HTTPException(
            status_code=404,
            detail="Log file not found"
        )

    metadata = load_metadata(
        file_id,
        missing_status=409
    )

    result = verify_pair(
        file_id,
        metadata.get("file_sha256"),
        metadata.get("report_sha256")
    )

    return {
        **result,

        "verification_source": "local_metadata",

        # Preserve previous API fields
        "matches_local_hash": result["file_integrity"],
        "matches_report_hash": result["report_integrity"],

        "expected_sha256": result["expected_file_sha256"],
        "current_sha256": result["current_file_sha256"],

        "blockchain_verified": False
    }

@app.get("/api/metadata/{file_id}")
def get_metadata(file_id: UUID):

    return load_metadata(file_id)

@app.get("/api/report/{file_id}")
def get_report(file_id: UUID):

    report_path = REPORT_DIR / f"{file_id}.json"

    report = read_json_object(
        report_path,
        "Report not found"
    )

    try:
        validate_report(report)

    except ValueError:
        logger.exception("Invalid stored report")

        raise HTTPException(
            status_code=500,
            detail="Stored report is invalid"
        )

    return report


@app.get("/api/verify/{file_id}")
def verify_audit(file_id: UUID):

    # 1. Check blockchain mode
    if BLOCKCHAIN_MODE != "mock":
        raise HTTPException(
            status_code=503,
            detail="Audit registry is unavailable"
        )

    # 2. Load metadata
    metadata = load_metadata(file_id)

    mock_audit = metadata.get("mock_audit")

    # 3. Check registration
    if (
        metadata.get("blockchain_mode") != "mock"
        or not isinstance(mock_audit, dict)
        or mock_audit.get("status") != "simulated_success"
    ):
        raise HTTPException(
            status_code=409,
            detail="No successful mock audit registration"
        )

    # 4. Validate mock session
    if mock_audit.get("session_id") != MOCK_SESSION_ID:
        raise HTTPException(
            status_code=409,
            detail="Mock audit belongs to another session"
        )

    # 5. Validate audit ID
    audit_id = mock_audit.get("audit_id")

    if type(audit_id) is not int or audit_id < 1:
        raise HTTPException(
            status_code=500,
            detail="Invalid mock audit ID"
        )

    # 6. Retrieve reference hashes
    try:
        record = get_audit(audit_id)

    except KeyError:
        raise HTTPException(
            status_code=409,
            detail="Mock audit record not found"
        )

    except Exception:
        logger.exception("Audit registry read failed")

        raise HTTPException(
            status_code=503,
            detail="Audit registry is unavailable"
        )

    # 7. Validate registry response
    if not isinstance(record, dict):
        raise HTTPException(
            status_code=500,
            detail="Invalid audit record"
        )

    expected_file_hash = record.get("file_hash")
    expected_report_hash = record.get("report_hash")

    validate_reference_hash(expected_file_hash)
    validate_reference_hash(expected_report_hash)

    # 8. Verify local files against registry
    result = verify_pair(
        file_id,
        expected_file_hash,
        expected_report_hash
    )

    # 9. Return explicitly simulated verification
    return {
        **result,
        "verification_source": "mock_registry",
        "blockchain_mode": "mock",
        "mock_audit_id": audit_id,
        "mock_session_id": MOCK_SESSION_ID,
        "blockchain_verified": False
    }
