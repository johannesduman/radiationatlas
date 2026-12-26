# Backend-Image für RadiationAtlas
# Basis: python:3.13-slim.
# psycopg[binary] bringt sein eigenes libpq mit — keine apt-Geos-Abhängigkeiten nötig,
# da räumliche Operationen (ST_DWithin, ST_ClusterDBSCAN) serverseitig in PostGIS laufen.
FROM python:3.13-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Nur Laufzeit-Code ins Image — keine Tests, keine Fixtures.
COPY app ./app
COPY migrations ./migrations
COPY alembic.ini ./alembic.ini

EXPOSE 8000

# --proxy-headers + --forwarded-allow-ips=* damit uvicorn das X-Forwarded-*
# von Caddy vertraut (Proto/Host/Client-IP korrekt).
CMD ["uvicorn", "app.main:app", \
     "--host", "0.0.0.0", "--port", "8000", \
     "--proxy-headers", "--forwarded-allow-ips=*", "--no-access-log"]
