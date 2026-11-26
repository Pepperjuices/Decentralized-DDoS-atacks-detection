from fastapi import FastAPI, UploadFile, HTTPException
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4, UUID
import hashlib
import json
import logging

logger = logging.getLogger(__name__)



app = FastAPI(
    title="DDoS Log Audit",
    max_body_size=11 * 1024 * 1024,
    form_limits={
        "max_files": 1,
        "max_fields": 0
    }
)

BASE_DIR = Path(__file__).resolve().parent.parent
UPLOAD_DIR = BASE_DIR / "data" / "uploads"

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



def calculate_sha256(file_path: Path) -> str:
    sha256 = hashlib.sha256()

    with file_path.open("rb") as file:

        while True:
            chunk = file.read(64 * 1024)

            if not chunk:
                break

            sha256.update(chunk)

    return sha256.hexdigest()


@app.get("/")
def health_check():
    return {"status": "Server is running"}

@app.get("/api/info")
def whata_dog_doin():
    return {"project": "DDoS Log Audit",
            "version": "0.1.0",
            "component": "backend"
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
    #Safe name gen
    destination = UPLOAD_DIR / f"{file_id}.log"
    metadata_path = METADATA_DIR / f"{file_id}.json"

    log_created = False
    metadata_created = False


    try:
        # Сохраняем оригинальный файл
        with destination.open("xb") as output:
            log_created = True
            output.write(content)

        # Вычисляем SHA-256 сохранённого файла
        file_hash = calculate_sha256(destination)

        # Формируем метаданные
        metadata = {
            "file_id": file_id,
            "original_filename": original_filename,
            "file_sha256": file_hash,
            "report_sha256": None,
            "size_bytes": len(content),
            "uploaded_at": datetime.now(timezone.utc).isoformat(),
            "audit_status": "pending",
            "audit_id": None,
            "transaction_hash": None,
            "block_number": None
        }

        # Сохраняем метаданные на диск
        with metadata_path.open("x", encoding="utf-8") as output:
            metadata_created = True
            json.dump(
                metadata,
                output,
                indent=4,
                ensure_ascii=False
            )

    except OSError:
        logger.exception("Failed to save upload")

        # Удаляем только файлы, созданные этим запросом
        for path, created in (
            (destination, log_created),
            (metadata_path, metadata_created)
        ):
            if created:
                try:
                    path.unlink(missing_ok=True)
                except OSError:
                    logger.exception("Failed to clean up upload")

        raise HTTPException(
            status_code=500,
            detail="Failed to save upload"
        )

    return {
        "status": "uploaded",
        **metadata
    }

@app.get("/api/storage")
def check_vault():
    return{
        "total_files": sum(1 for entry in UPLOAD_DIR.iterdir() if entry.is_file())
    }

@app.get("/api/verify-local/{file_id}")
def verify_local(file_id: UUID):

    log_path = UPLOAD_DIR / f"{file_id}.log"
    metadata_path = METADATA_DIR / f"{file_id}.json"

    if not log_path.is_file():
        raise HTTPException(
            status_code=404,
            detail="Cannot find ur log, mfka"
        )

    if not metadata_path.is_file():
        raise HTTPException(
            status_code=409,
            detail="Local ref hash is missing"
        )

    try:
        with metadata_path.open("r", encoding="utf-8") as file:
            metadata = json.load(file)
        # Проверяем структуру метаданных
        if not isinstance(metadata, dict):
            raise ValueError("Invalid metadata")

        if metadata.get("file_id") != str(file_id):
            raise ValueError("Metadata ID mismatch")

        expected_hash = metadata.get("file_sha256")

        if (
            not isinstance(expected_hash, str)
            or len(expected_hash) != 64
            or any(
                char not in "0123456789abcdef"
                for char in expected_hash
            )
        ):
            raise ValueError("Invalid reference hash")

        # Вычисляем текущий хеш
        current_hash = calculate_sha256(log_path)

    except (OSError, ValueError):
        logger.exception("Local integrity check failed")

        raise HTTPException(
            status_code=500,
            detail="Local integrity check unavailable"
        )

    # Сравниваем хеши
    matches = current_hash == expected_hash

    return {
        "file_id": str(file_id),
        "verification_source": "local_metadata",
        "matches_local_hash": matches,
        "expected_sha256": expected_hash,
        "current_sha256": current_hash,
        "blockchain_verified": False
    }
        