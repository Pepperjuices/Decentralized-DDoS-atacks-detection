from fastapi import FastAPI

app = FastAPI(title="DDoS Log Audit")

@app.get("/")
def health_check():
    return {"status": "Server is running"}