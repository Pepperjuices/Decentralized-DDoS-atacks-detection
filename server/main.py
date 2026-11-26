from fastapi import FastAPI, UploadFile, HTTPException
from datetime import datetime
from pathlib import Path
from uuid import uuid4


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

UPLOAD_DIR.mkdir(
    mode=0o700,
    parents=True,
    exist_ok=True
)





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
    #Save orig files
    with destination.open("xb") as output:
        output.write(content)
    #U get what u deserve (return everything)
    
    return{
        "orig_filename": original_filename,
        "file_id": file_id,
        "size_bytes": len(content),
        "status":"uploaded",
        "uploaded_at": datetime.now()
    }

@app.get("/api/storage")
def check_vault():
    return{
        "total_files": sum(1 for entry in UPLOAD_DIR.iterdir() if entry.is_file())
    }
