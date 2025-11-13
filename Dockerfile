FROM python:3.11-slim

# Utilities for optional disk throughput enrichment (iostat)
RUN apt-get update && apt-get install -y --no-install-recommends \
    sysstat ca-certificates \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY macmon_exporter.py .

EXPOSE 9101

# Runtime env (override via compose/env as needed)
ENV MACMON_EXPORTER_HOST=0.0.0.0 \
    MACMON_EXPORTER_PORT=9101 \
    MACMON_INPUT_SOURCE=macmon \
    MACMON_SAMPLE_INTERVAL=15

CMD ["python", "macmon_exporter.py"]
