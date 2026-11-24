#!/bin/sh
# Create Dagster's database on the platform's Postgres if it is missing, then start what the container runs.
set -e
python - <<'PY'
import os, psycopg
dsn = (f"host={os.environ['POSTGRES_HOST']} port={os.environ.get('POSTGRES_PORT', '5432')} "
       f"user={os.environ['POSTGRES_USER']} password={os.environ.get('POSTGRES_PASSWORD', '')} dbname=postgres")
with psycopg.connect(dsn, autocommit=True) as c:
    if not c.execute("SELECT 1 FROM pg_database WHERE datname = 'dagster'").fetchone():
        c.execute("CREATE DATABASE dagster")
PY
exec "$@"
