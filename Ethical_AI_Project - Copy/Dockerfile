# AI maintenance service: ai_module (participant 2) + model (participant 1) behind FastAPI.
# Separate image because scikit-learn 1.7.2 (model) differs from the shortage ml-service (1.5.2).
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app

COPY requirements-service.txt ./
RUN pip install --no-cache-dir -r requirements-service.txt

RUN groupadd --system app && useradd --system --gid app --home /app app
COPY --chown=app:app ai_module/ ./ai_module/
COPY --chown=app:app api/ ./api/
COPY --chown=app:app models/ ./models/
USER app

EXPOSE 8000
CMD ["uvicorn", "api.main:app", "--host", "0.0.0.0", "--port", "8000"]
