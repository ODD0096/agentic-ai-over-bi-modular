# The MLflow tracking server for Frontier Finance: the official image plus the Postgres driver for its metadata store.
FROM ghcr.io/mlflow/mlflow:v3.18.0
RUN pip install --no-cache-dir "psycopg[binary]==3.2.13"
COPY start.py /opt/mlflow/start.py
ENTRYPOINT ["python", "/opt/mlflow/start.py"]
