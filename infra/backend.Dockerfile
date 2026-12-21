FROM python:3.14-slim
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends libgl1 libglib2.0-0 libgomp1 && rm -rf /var/lib/apt/lists/*
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY apps/api apps/api
COPY workers workers
COPY packages packages
COPY fixtures fixtures
COPY migrations migrations
COPY tests tests
COPY alembic.ini .
RUN mkdir -p /app/.local && chown 65532:65532 /app/.local
USER 65532
