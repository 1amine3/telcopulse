FROM python:3.11-slim

WORKDIR /app

# Installation de dbt-bigquery sans aucun conflit avec Airflow
RUN pip install --no-cache-dir "dbt-bigquery>=1.8.0,<1.10.0"

# Copie du projet dbt complet (inclut dbt_packages, models, snapshots, tests, profiles.yml)
COPY . /app

ENV DBT_PROFILES_DIR=/app

ENTRYPOINT ["dbt"]
CMD ["build"]