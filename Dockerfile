FROM python:3.11-slim

# Install macmon
RUN apt-get update && apt-get install -y \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Note: This Dockerfile is for reference only
# macmon requires Apple Silicon hardware and macOS
# This container would need to run on macOS with Docker Desktop

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY macmon_exporter.py .

EXPOSE 9101

ENV MACMON_EXPORTER_PORT=9101

CMD ["python", "macmon_exporter.py"]