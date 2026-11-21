# Builds the ID check service. The Tesseract line is essential: the OCR program must be installed.
FROM python:3.11-slim

RUN apt-get update && apt-get install -y --no-install-recommends tesseract-ocr \
    && rm -rf /var/lib/apt/lists/*

# Stop Tesseract fighting for the CPU; show logs straight away.
# NOTE: do NOT set TMPDIR here. pip would then unpack its downloads (about 100 MB) into /dev/shm,
# which is only 64 MB, and the build fails with "No space left on device".
# (service_main.py moves the OCR temp files into memory at run time instead.)
ENV OMP_THREAD_LIMIT=1 PYTHONUNBUFFERED=1

WORKDIR /srv
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY idcheck ./idcheck
COPY service_main.py .

EXPOSE 8001
# Hosts usually give the port in the PORT variable; 8001 is the default
CMD ["sh", "-c", "uvicorn service_main:app --host 0.0.0.0 --port ${PORT:-8001}"]
