from fastapi import FastAPI, HTTPException, Request
from starlette.datastructures import UploadFile
from starlette.concurrency import run_in_threadpool
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4, UUID
import json
import logging
import os
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse

from server.audit_service import (
    register_audit_for_mode,
    get_mock_reference,
    get_real_reference
)
from server.upload_limits import UploadBodyLimit

from server.storage import (
    calculate_sha256,
    read_json_object,
    validate_reference_hash,
    verify_pair as verify_stored_pair,
    write_json_atomic
)

logger = logging.getLogger(__name__)



app = FastAPI(title="DDoS Log Audit")

app.add_middleware(
    UploadBodyLimit,
    max_bytes=11 * 1024 * 1024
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

if BLOCKCHAIN_MODE not in {"mock", "off", "real"}:
    raise RuntimeError("Invalid BLOCKCHAIN_MODE")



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

def verify_pair(
    file_id: UUID,
    expected_file_hash: str,
    expected_report_hash: str | None
) -> dict:

    return verify_stored_pair(
        file_id,
        expected_file_hash,
        expected_report_hash,
        upload_dir=UPLOAD_DIR,
        report_dir=REPORT_DIR
    )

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
def get_info():
    return {
        "project": "DDoS Log Audit",
        "version": "0.1.0",
        "component": "backend",
        "ai_mode": AI_MODE,
        "blockchain_mode": BLOCKCHAIN_MODE
    }

def process_upload(file: UploadFile):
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
            "mock_audit": None,

            "audit_status": "off" if BLOCKCHAIN_MODE == "off" else "pending",
            "audit_id": None,
            "transaction_hash": None,
            "block_number": None,
            "audit_network": None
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

    if BLOCKCHAIN_MODE == "mock":

        try:

            updated_metadata = {
                **metadata,
                "mock_audit": register_audit_for_mode(
                    BLOCKCHAIN_MODE,
                    file_hash,
                    report_hash
                )
            }

            write_json_atomic(
                metadata_path,
                updated_metadata
            )

        except Exception:

            logger.exception(
                "Unable to save audit result for %s",
                file_id
            )

            raise HTTPException(
                status_code=500,
                detail={
                    "message": "Local upload saved; audit update unavailable",
                    "file_id": file_id
                }
            )

        metadata = updated_metadata

    elif BLOCKCHAIN_MODE == "real":
        def remember_transaction(tx_hash, identity):
            # Persist the signed transaction ID BEFORE submission. A timeout
            # or crash must not lead to an automatic duplicate transaction.
            pending = {
                **metadata,
                "transaction_hash": tx_hash,
                "audit_network": identity,
                "audit_status": "pending",
            }
            write_json_atomic(metadata_path, pending)
            metadata.update(pending)

        result = register_audit_for_mode(
            "real", file_hash, report_hash, on_prepared=remember_transaction
        )
        updated_metadata = {
            **metadata,
            "audit_status": result["status"],
            "audit_id": result.get("audit_id"),
            "transaction_hash": result.get("transaction_hash") or metadata["transaction_hash"],
            "block_number": result.get("block_number"),
            "audit_network": result.get("audit_network") or metadata["audit_network"],
        }
        try:
            write_json_atomic(metadata_path, updated_metadata)
        except Exception:
            logger.exception("Unable to save Besu result for %s", file_id)
            raise HTTPException(
                500,
                detail={
                    "message": "Local upload saved; audit update unavailable",
                    "file_id": file_id,
                },
            )
        metadata = updated_metadata

    return {
        "status": "uploaded",
        **metadata,
        "report": report
    }


@app.post(
    "/api/upload",
    status_code=201,
    openapi_extra={
        "requestBody": {
            "required": True,
            "content": {
                "multipart/form-data": {
                    "schema": {
                        "type": "object",
                        "properties": {
                            "file": {
                                "type": "string",
                                "format": "binary"
                            }
                        },
                        "required": ["file"]
                    }
                }
            }
        }
    }
)
async def upload_log(request: Request):

    content_type = request.headers.get(
        "content-type",
        ""
    ).split(";", 1)[0].strip().lower()

    if content_type != "multipart/form-data":
        raise HTTPException(
            status_code=422,
            detail="Expected multipart/form-data"
        )

    async with request.form(
        max_files=1,
        max_fields=0
    ) as form:

        file = form.get("file")

        if len(form) != 1 or not isinstance(file, UploadFile):
            raise HTTPException(
                status_code=422,
                detail="Exactly one file is required"
            )

        return await run_in_threadpool(
            process_upload,
            file
        )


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

    if BLOCKCHAIN_MODE == "off":
        raise HTTPException(
            status_code=503,
            detail="Audit registry is unavailable"
        )

    metadata = load_metadata(file_id)

    if BLOCKCHAIN_MODE == "real":
        record = get_real_reference(metadata)
        file_hash = record.get("file_hash")
        report_hash = record.get("report_hash")
        validate_reference_hash(file_hash)
        validate_reference_hash(report_hash)
        result = verify_pair(file_id, file_hash, report_hash)
        return {
            **result,
            "verification_source": "besu_registry",
            "blockchain_mode": "real",
            "audit_status": "confirmed",
            "audit_id": record["audit_id"],
            "transaction_hash": record["transaction_hash"],
            "block_number": record["block_number"],
            "audit_network": record["audit_network"],
            "blockchain_verified": result["overall_integrity"] is True,
        }

    audit_id, record, session_id = get_mock_reference(metadata)

    expected_file_hash = record.get("file_hash")
    expected_report_hash = record.get("report_hash")

    validate_reference_hash(expected_file_hash)
    validate_reference_hash(expected_report_hash)

    result = verify_pair(
        file_id,
        expected_file_hash,
        expected_report_hash
    )

    return {
        **result,
        "verification_source": "mock_registry",
        "blockchain_mode": "mock",
        "mock_audit_id": audit_id,
        "mock_session_id": session_id,
        "blockchain_verified": False
    }
