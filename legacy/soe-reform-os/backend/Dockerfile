# Supply a locally prepared image containing the pinned runtime packages.
# No network downloads or dependency installation occur in this Dockerfile.
ARG SOE_BACKEND_BASE=soe-python-deps:3.12-offline
FROM ${SOE_BACKEND_BASE}
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 SOE_STORAGE_ROOT=/data SOE_DATABASE_URL=sqlite:////data/soe.db
COPY backend/app /app/backend/app
COPY backend/seed.py backend/seed_phase2.py backend/seed_auth.py backend/seed_tenants.py /app/backend/
RUN python -c "import fastapi, sqlalchemy, uvicorn, docx, openpyxl" && mkdir -p /data && chown -R 10001:10001 /app /data
USER 10001:10001
EXPOSE 8000
# Single worker required for the built-in SQLite backup/restore request gate.
CMD ["python", "-m", "uvicorn", "backend.app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
