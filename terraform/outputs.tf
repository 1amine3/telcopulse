output "landing_bucket_url" {
  value = google_storage_bucket.landing.url
}

output "bigquery_datasets" {
  value = concat(
    [google_bigquery_dataset.raw.dataset_id],
    [for ds in google_bigquery_dataset.dbt_datasets : ds.dataset_id]
  )
}

output "airflow_uri" {
  description = "URL de l'interface web Airflow (vide si enable_composer = false)"
  value       = var.enable_composer ? google_composer_environment.telcopulse[0].config[0].airflow_uri : null
}