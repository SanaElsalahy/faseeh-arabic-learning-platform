# Faseeh backend (FastAPI + LangGraph agents). Used by Zeabur (Dockerfile auto-detected) or locally:
#   docker build -t faseeh-api . && docker run -p 8000:8000 --env-file .env faseeh-api
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 \
    PORT=8000 LEARNER_DB_PATH=/data/faseeh_learners.sqlite3 HF_HOME=/data/hf-cache

# ffmpeg is only needed to decode non-WAV uploads (browser WebM/OGG) for faster-whisper.
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg && rm -rf /var/lib/apt/lists/*

WORKDIR /srv/faseeh
COPY requirements-deploy.txt ./
RUN pip install -r requirements-deploy.txt

COPY app ./app
COPY pyproject.toml README.md ./

# Persistent learner database and Whisper model cache: mount a volume at /data on Zeabur.
RUN mkdir -p /data
VOLUME ["/data"]
EXPOSE 8000
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
