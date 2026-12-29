# syntax=docker/dockerfile:1

FROM node:22-slim AS frontend-build
WORKDIR /app/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --silent
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1
WORKDIR /app
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY backend ./backend
COPY scripts ./scripts
COPY index.py ./
COPY pyproject.toml ./
COPY --from=frontend-build /app/frontend/dist ./frontend/dist

# Reseed the synthetic vault/runtime baseline on each container start so the
# demo is reproducible.
RUN mkdir -p backend/data/runtime
EXPOSE 8000
CMD ["sh", "-c", "python scripts/seed_data.py && python -m uvicorn app.main:app --app-dir backend --host 0.0.0.0 --port 8000"]
