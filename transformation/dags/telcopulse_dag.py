"""DAG Airflow TelcoPulse : collecte quotidienne puis transformations dbt via Cloud Run Jobs."""

from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path

import pendulum
import yaml
from airflow import DAG
from airflow.providers.google.cloud.operators.cloud_run import CloudRunExecuteJobOperator

DAG_DIR = Path(__file__).resolve().parent
CONFIG_PATH = DAG_DIR / "pipeline.yaml"

with open(CONFIG_PATH, encoding="utf-8") as f:
    CONFIG = yaml.safe_load(f)

PROJECT_ID = CONFIG["project_id"]
REGION = CONFIG["region"]
COLLECT_JOB_NAME = CONFIG.get("collect_job_name", "telcopulse-collect")
DBT_JOB_NAME = CONFIG.get("dbt_job_name", "telcopulse-dbt")

CASABLANCA_TZ = pendulum.timezone("Africa/Casablanca")

default_args = {
    "owner": "telcopulse",
    "depends_on_past": False,
    "retries": 2,
    "retry_delay": timedelta(minutes=2),
}

with DAG(
    dag_id="telcopulse_daily_pipeline",
    description="Collecte API -> GCS/BigQuery raw, puis dbt freshness, snapshot et build",
    default_args=default_args,
    start_date=datetime(2026, 12, 1, tzinfo=CASABLANCA_TZ),
    schedule="0 2 * * *",
    catchup=False,
    max_active_runs=1,
    tags=["telcopulse", "production"],
) as dag:
    collect = CloudRunExecuteJobOperator(
        task_id="collect",
        project_id=PROJECT_ID,
        region=REGION,
        job_name=COLLECT_JOB_NAME,
        overrides={
            "container_overrides": [
                {
                    "args": ["--date={{ ds }}"],
                }
            ]
        },
        deferrable=False,
    )

    dbt_source_freshness = CloudRunExecuteJobOperator(
        task_id="dbt_source_freshness",
        project_id=PROJECT_ID,
        region=REGION,
        job_name=DBT_JOB_NAME,
        overrides={
            "container_overrides": [
                {
                    "args": ["source", "freshness"],
                }
            ]
        },
        deferrable=False,
    )

    dbt_snapshot = CloudRunExecuteJobOperator(
        task_id="dbt_snapshot",
        project_id=PROJECT_ID,
        region=REGION,
        job_name=DBT_JOB_NAME,
        overrides={
            "container_overrides": [
                {
                    "args": ["snapshot"],
                }
            ]
        },
        deferrable=False,
    )

    dbt_build = CloudRunExecuteJobOperator(
        task_id="dbt_build",
        project_id=PROJECT_ID,
        region=REGION,
        job_name=DBT_JOB_NAME,
        overrides={
            "container_overrides": [
                {
                    "args": ["build"],
                }
            ]
        },
        deferrable=False,
    )

    collect >> dbt_source_freshness >> dbt_snapshot >> dbt_build