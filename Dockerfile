FROM python:3.11-slim

WORKDIR /app

# Install system utilities
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# Cloud Run injects $PORT at runtime (default 8080)
EXPOSE 8080

# Run Gunicorn with the gevent-websocket worker so Socket.IO's real
# websocket transport works (plain "-k gevent" only supports polling
# and raises RuntimeError on a websocket upgrade attempt).
# Shell form is required so $PORT env var is expanded at runtime
CMD exec gunicorn -k geventwebsocket.gunicorn.workers.GeventWebSocketWorker -w 1 --worker-connections 1000 --timeout 120 -b 0.0.0.0:${PORT:-8080} app:app
