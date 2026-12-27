# Backend image for RadiationAtlas
# Base: python:3.13-slim.
# psycopg[binary] ships its own libpq — no apt Geos dependencies needed,
# since spatial operations (ST_DWithin, ST_ClusterDBSCAN) run server-side in PostGIS.
FROM python:3.13-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Only runtime code in the image — no tests, no fixtures.
COPY app ./app
COPY migrations ./migrations
COPY alembic.ini ./alembic.ini

EXPOSE 8000

# --proxy-headers + --forwarded-allow-ips=* so that uvicorn trusts the X-Forwarded-*
# from Caddy (proto/host/client IP correct).
CMD ["uvicorn", "app.main:app", \
     "--host", "0.0.0.0", "--port", "8000", \
     "--proxy-headers", "--forwarded-allow-ips=*", "--no-access-log"]
