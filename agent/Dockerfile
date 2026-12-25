# RetailPulse Agent: one container running the FastAPI app.
#   docker build -t retailpulse-agent agent
#   docker run -p 8000:8000 --env-file agent/.env retailpulse-agent
FROM python:3.12-slim

# No .pyc files in the image; logs appear immediately instead of being buffered.
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=8000 \
    FASTEMBED_CACHE_PATH=/app/.models

WORKDIR /app

# Dependencies first: this layer is reused from cache when only the code changes, so rebuilds are fast.
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app

# Download the embedding model into the image now, so the first policy question isn't slow after each deploy.
RUN python -c "from app.embeddings import _model; _model()"

# Run as a normal user, not root: if the app were ever broken into, the attacker can't change the system.
RUN useradd --create-home agent && chown -R agent /app
USER agent

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s \
  CMD python -c "import os, urllib.request; urllib.request.urlopen(f'http://localhost:{os.environ[\"PORT\"]}/health')"
# sh -c so ${PORT} is read at start: Render sets its own port.
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT}"]
