# FAYA Sales Agent — backend image
# Python 3.12 slim + Playwright Chromium (for authorized-browser connectors).
FROM python:3.12-slim AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

# System deps: build tools for psycopg2, fonts/libs for Playwright Chromium.
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential curl \
    && rm -rf /var/lib/apt/lists/*

# Python dependencies (includes playwright + psycopg2-binary on py3.12)
COPY requirements.txt .
RUN pip install --upgrade pip && pip install -r requirements.txt

# Install only the Chromium browser + its OS dependencies (keeps image smaller than all browsers)
RUN playwright install --with-deps chromium

# Application code
COPY . .

# Normalize line endings (repo may be checked out on Windows) and make entrypoint executable
RUN sed -i 's/\r$//' /app/docker-entrypoint.sh && chmod +x /app/docker-entrypoint.sh

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=3 \
    CMD curl -fsS http://localhost:8000/health || exit 1

ENTRYPOINT ["/app/docker-entrypoint.sh"]
