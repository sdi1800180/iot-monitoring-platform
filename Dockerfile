FROM node:22-bookworm-slim AS frontend-build
WORKDIR /app/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim-bookworm AS runtime
ARG INSTALL_ML=false
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /app
COPY requirements.lock ./
RUN pip install --no-cache-dir -r requirements.lock
COPY requirements-ml.lock ./
RUN if [ "$INSTALL_ML" = "true" ]; then pip install --no-cache-dir -r requirements-ml.lock --extra-index-url https://download.pytorch.org/whl/cpu; fi
COPY pyproject.toml ./
COPY backend/ ./backend/
COPY simulators/ ./simulators/
COPY ml/ ./ml/
RUN pip install --no-deps . && useradd --create-home --uid 10001 monitor
COPY --from=frontend-build /app/frontend/dist/ ./frontend/dist/
USER monitor
EXPOSE 8000
CMD ["python", "-m", "uvicorn", "backend.main:app", "--host", "0.0.0.0", "--port", "8000"]
