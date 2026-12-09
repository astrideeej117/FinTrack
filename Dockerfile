FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1
WORKDIR /app

RUN groupadd --gid 10001 fintrack && useradd --uid 10001 --gid 10001 --no-create-home fintrack
COPY backend/requirements.txt backend/requirements.txt
RUN python -m pip install -r backend/requirements.txt

COPY backend/*.py backend/
COPY backend/routers/ backend/routers/
COPY backend/database/*.sql backend/database/
COPY frontend/ frontend/
COPY scripts/build_css.py scripts/build_css.py
RUN python scripts/build_css.py && mkdir -p /app/backend/private && chown fintrack:fintrack /app/backend/private && chmod 700 /app/backend/private

USER fintrack
EXPOSE 8001
CMD ["python", "-m", "uvicorn", "backend.main:app", "--host", "0.0.0.0", "--port", "8001", "--workers", "1"]
