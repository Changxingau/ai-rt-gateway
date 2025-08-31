# Simplified single-stage build for Matcher service
FROM python:3.11-slim

WORKDIR /app

# Install system dependencies in one layer
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    && rm -rf /var/lib/apt/lists/* \
    && apt-get clean

# Copy requirements and install Python dependencies
COPY pyproject.toml ./
RUN pip install --no-cache-dir -e . && \
    pip cache purge

# Copy application code
COPY app/ ./app/

# Create non-root user
RUN addgroup --gid 1001 --system python && \
    adduser --no-create-home --shell /bin/false --disabled-password --uid 1001 --system --group python

# Change ownership
RUN chown -R python:python /app
USER python

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=3s --start-period=10s --retries=3 \
  CMD curl -f http://localhost:8000/healthz || exit 1

# Default to running the FastAPI health server
# The worker will be started as a background task
CMD ["python", "-m", "app.main"]