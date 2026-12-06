resource "google_bigquery_dataset" "dbt_datasets" {
  for_each = toset([
    local.config.datasets.curated,
    local.config.datasets.snapshots,
    local.config.datasets.marts,
  ])

  dataset_id  = each.value
  location    = local.config.region
  description = "Dataset BigQuery TelcoPulse : ${each.value}"

  depends_on = [google_project_service.apis]
}