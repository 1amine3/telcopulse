resource "google_project_service" "apis" {
  for_each = toset([
    "storage.googleapis.com",
    "bigquery.googleapis.com",
  ])

  project            = local.config.project_id
  service            = each.value
  disable_on_destroy = false
}

resource "google_storage_bucket" "landing" {
  name                        = local.config.landing_bucket
  location                    = local.config.region
  uniform_bucket_level_access = true
  force_destroy               = true

  lifecycle_rule {
    condition {
      age = 90
    }
    action {
      type = "Delete"
    }
  }

  depends_on = [google_project_service.apis]
}

resource "google_bigquery_dataset" "raw" {
  dataset_id  = local.config.datasets.raw
  location    = local.config.region
  description = "Couche brute TelcoPulse (données JSON issues de l'API source)"

  depends_on = [google_project_service.apis]
}