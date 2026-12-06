output "landing_bucket_url" {
  value = google_storage_bucket.landing.url
}

output "bigquery_datasets" {
  value = concat(
    [google_bigquery_dataset.raw.dataset_id],
    [for ds in google_bigquery_dataset.dbt_datasets : ds.dataset_id]
  )
}