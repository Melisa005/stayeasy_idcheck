# service_main.py -> the ID check as its own small web service.
# Local run:  IDCHECK_API_KEY=test123 python -m uvicorn service_main:app --port 8001
import logging
import os
import secrets
import tempfile

from fastapi import Depends, FastAPI, Header, HTTPException

from idcheck.routes_verify import router

# Shows the checker's log line (only: time, result, ID type, failure reason) in the host's logs
logging.basicConfig(level=logging.INFO, format="%(message)s")

# The OCR library writes a short-lived temp file. Keep it in memory (/dev/shm) when the server allows it.
if os.path.isdir("/dev/shm") and os.access("/dev/shm", os.W_OK):
    tempfile.tempdir = "/dev/shm"

API_KEY = os.getenv("IDCHECK_API_KEY")
if not API_KEY:
    raise RuntimeError("Set the IDCHECK_API_KEY environment variable to a long random secret. "
                       "The service refuses to start without it.")


def require_key(x_api_key: str | None = Header(None)):
    if not secrets.compare_digest(x_api_key or "", API_KEY):
        raise HTTPException(status_code=401, detail="Invalid API key")


app = FastAPI(title="Stay Ease ID check service")
app.include_router(router, dependencies=[Depends(require_key)])


@app.get("/health")
def health():
    return {"status": "ok"}



