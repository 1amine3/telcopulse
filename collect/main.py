"""Job de collecte TelcoPulse : API paginée -> GCS (NDJSON) -> BigQuery raw (idempotent)."""

from __future__ import annotations

import argparse
import io
import json
import logging
import os
import time
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

import requests
import yaml
from dotenv import load_dotenv
from google.cloud import bigquery, storage

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
logger = logging.getLogger(__name__)

ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = ROOT / "config" / "pipeline.yaml"
SCHEMAS_DIR = Path(__file__).resolve().parent / "schemas"


def load_config() -> dict[str, Any]:
    with open(CONFIG_PATH, encoding="utf-8") as f:
        return yaml.safe_load(f)


def load_bq_schema(source: str) -> list[bigquery.SchemaField]:
    with open(SCHEMAS_DIR / f"{source}.json", encoding="utf-8") as f:
        fields = json.load(f)
    return [bigquery.SchemaField.from_api_repr(field) for field in fields]


def fetch_with_retry(
    session: requests.Session,
    url: str,
    params: dict[str, Any],
    max_retries: int = 3,
    backoff_seconds: float = 1.5,
) -> dict[str, Any]:
    """Appelle l'API avec gestion des erreurs réseau et tentatives successives."""
    for attempt in range(1, max_retries + 1):
        try:
            response = session.get(url, params=params, timeout=30)
            response.raise_for_status()
            return response.json()
        except requests.RequestException as exc:
            if attempt == max_retries:
                raise RuntimeError(f"Échec définitif après {max_retries} tentatives sur {url}: {exc}") from exc
            wait_time = backoff_seconds * attempt
            logger.warning(
                "Erreur réseau sur %s (tentative %d/%d) : %s. Nouvel essai dans %.1fs...",
                url,
                attempt,
                max_retries,
                exc,
                wait_time,
            )
            time.sleep(wait_time)
    return {}


def fetch_all_pages(
    session: requests.Session,
    base_url: str,
    source: str,
    target_date: date,
) -> list[dict[str, Any]]:
    """Parcourt toutes les pages d'un endpoint et rassemble les enregistrements."""
    url = f"{base_url.rstrip('/')}/{source}"
    page = 1
    page_size = 1000
    all_items: list[dict[str, Any]] = []

    while True:
        params: dict[str, Any] = {"page": page, "page_size": page_size}
        if source == "customers":
            params["as_of"] = target_date.isoformat()
        elif source in ("usage", "tickets"):
            params["date"] = target_date.isoformat()

        payload = fetch_with_retry(session, url, params)
        items = payload.get("items", [])
        all_items.extend(items)

        if not payload.get("has_next", False):
            break
        page += 1

    return all_items


def upload_ndjson_to_gcs(
    gcs_client: storage.Client,
    bucket_name: str,
    source: str,
    target_date: date,
    run_ts: str,
    items: list[dict[str, Any]],
) -> str:
    """Écrit la réponse brute en NDJSON dans GCS et retourne son URI gs://."""
    blob_path = f"{source}/date={target_date.isoformat()}/run_{run_ts}.ndjson"
    ndjson_content = "\n".join(json.dumps(row, ensure_ascii=False) for row in items) + "\n"

    bucket = gcs_client.bucket(bucket_name)
    blob = bucket.blob(blob_path)
    blob.upload_from_string(ndjson_content, content_type="application/x-ndjson")

    return f"gs://{bucket_name}/{blob_path}"


def load_ndjson_to_bq(
    bq_client: bigquery.Client,
    project_id: str,
    dataset_id: str,
    source: str,
    target_date: date,
    items: list[dict[str, Any]],
    gcs_uri: str,
    ingested_at: str,
) -> None:
    """Charge les enregistrements dans BigQuery raw (partition du jour remplacée)."""
    partition_suffix = target_date.strftime("%Y%m%d")
    table_id = f"{project_id}.{dataset_id}.{source}${partition_suffix}"
    schema = load_bq_schema(source)

    enriched_rows = [
        {
            **row,
            "event_date": target_date.isoformat(),
            "_ingested_at": ingested_at,
            "_source_file": gcs_uri,
        }
        for row in items
    ]
    ndjson_stream = io.BytesIO(
        ("\n".join(json.dumps(r, ensure_ascii=False) for r in enriched_rows) + "\n").encode("utf-8")
    )

    job_config = bigquery.LoadJobConfig(
        source_format=bigquery.SourceFormat.NEWLINE_DELIMITED_JSON,
        schema=schema,
        write_disposition=bigquery.WriteDisposition.WRITE_TRUNCATE,
        time_partitioning=bigquery.TimePartitioning(
            type_=bigquery.TimePartitioningType.DAY,
            field="event_date",
        ),
    )

    job = bq_client.load_table_from_file(ndjson_stream, table_id, job_config=job_config)
    job.result()


def collect_for_date(target_date: date) -> None:
    load_dotenv(ROOT / ".env")
    config = load_config()

    project_id = os.getenv("GCP_PROJECT", config["project_id"])
    bucket_name = os.getenv("LANDING_BUCKET", config["landing_bucket"])
    raw_dataset = config["datasets"]["raw"]
    sources: list[str] = config["sources"]

    api_url = os.getenv("SOURCE_API_URL", "http://127.0.0.1:8000")
    api_key = os.getenv("API_KEY", "dev-secret-key")

    session = requests.Session()
    session.headers.update({"X-API-Key": api_key})

    gcs_client = storage.Client(project=project_id)
    bq_client = bigquery.Client(project=project_id)

    now_utc = datetime.now(timezone.utc)
    run_ts = now_utc.strftime("%Y%m%dT%H%M%S")
    ingested_at = now_utc.isoformat()

    logger.info("=== Démarrage de la collecte pour %s ===", target_date.isoformat())

    for source in sources:
        t0 = time.perf_counter()
        items = fetch_all_pages(session, api_url, source, target_date)
        gcs_uri = upload_ndjson_to_gcs(gcs_client, bucket_name, source, target_date, run_ts, items)
        load_ndjson_to_bq(
            bq_client,
            project_id,
            raw_dataset,
            source,
            target_date,
            items,
            gcs_uri,
            ingested_at,
        )
        elapsed = time.perf_counter() - t0
        logger.info(
            "Source=%-10s | Lignes=%5d | Fichier=%s | Durée=%.2fs",
            source,
            len(items),
            gcs_uri,
            elapsed,
        )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Collecte quotidienne TelcoPulse.")
    parser.add_argument("--date", type=date.fromisoformat, required=True, help="Date cible (YYYY-MM-DD)")
    return parser.parse_args()


if __name__ == "__main__":
    args = parse_args()
    collect_for_date(args.date)