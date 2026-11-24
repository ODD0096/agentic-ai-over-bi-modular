# Dagster for Data operations (owner, 20 Nov 2026: "install Dagster for real"): the backend image (the pipelines'
# own code: auto_ontology.data_ops) with Dagster, its web UI and its Postgres storage added. Built after
# auto-ontology:latest; docker compose runs it twice: the web server (:3070, under /dagster: the app relays it there)
# and the daemon (schedules).
FROM ghcr.io/astral-sh/uv:0.13.7 AS uv
FROM auto-ontology:latest
USER root
COPY --from=uv /uv /usr/local/bin/uv
RUN uv pip install --no-config --python /opt/venv/bin/python --no-cache \
        dagster==1.9.11 dagster-webserver==1.9.11 dagster-graphql==1.9.11 dagster-postgres==0.25.11 \
    && rm /usr/local/bin/uv \
    && mkdir -p /opt/dagster/home && chown -R auto_ontology:auto_ontology /opt/dagster
COPY --chown=auto_ontology:auto_ontology orchestration/ /app/orchestration/
COPY --chown=auto_ontology:auto_ontology orchestration/dagster/dagster.yaml orchestration/dagster/workspace.yaml /opt/dagster/home/
ENV DAGSTER_HOME=/opt/dagster/home PATH=/opt/venv/bin:$PATH PYTHONPATH=/app
USER auto_ontology
WORKDIR /app
ENTRYPOINT ["/usr/bin/tini", "--", "/app/orchestration/dagster/start.sh"]
CMD ["dagster-webserver", "-h", "0.0.0.0", "-p", "3070", "--path-prefix", "/dagster", "-w", "/opt/dagster/home/workspace.yaml"]
