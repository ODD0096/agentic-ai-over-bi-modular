"""Start the MLflow tracking server for Frontier Finance (docker compose service `mlflow`, built from deploy/mlflow).

Metadata in its own Postgres database (`mlflow`, created here when missing), artifacts in the `mlflow_data` volume,
one MLflow workspace per organisation. The server is not published on a host port: people reach its screens only
through the app (`/mlflow/...`), which pins their own organisation's workspace and keeps MLflow read-only.
"""

import os
import sys
from urllib.parse import quote

import psycopg

user, pw = os.environ["POSTGRES_USER"], os.environ["POSTGRES_PASSWORD"]
host, port = os.environ.get("POSTGRES_HOST", "postgres"), os.environ.get("POSTGRES_PORT", "5432")
db = os.environ.get("MLFLOW_DATABASE", "mlflow")

with psycopg.connect(host=host, port=port, user=user, password=pw, dbname=os.environ["POSTGRES_DATABASE"], autocommit=True) as c:
    if not c.execute("SELECT 1 FROM pg_database WHERE datname=%s", (db,)).fetchone():
        c.execute(f'CREATE DATABASE "{db}"')
        print(f"created database {db}", flush=True)

os.makedirs("/data/mlflow/artifacts", exist_ok=True)
args = [
    sys.executable, "-m", "mlflow", "server",
    "--host", "0.0.0.0", "--port", "5000",
    "--backend-store-uri", f"postgresql+psycopg://{quote(user)}:{quote(pw)}@{host}:{port}/{db}",
    "--artifacts-destination", "/data/mlflow/artifacts", "--serve-artifacts",
    "--enable-workspaces",
    "--static-prefix", "/mlflow",
    # only the backend calls it, by its service name
    "--allowed-hosts", "mlflow,mlflow:5000,localhost,localhost:5000,127.0.0.1:5000",
    "--workers", "2",
]
os.execv(sys.executable, args)
