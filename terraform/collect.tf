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

locals {
  artifact_repo_id = "telcopulse"
  registry_base    = "${local.config.region}-docker.pkg.dev/${local.config.project_id}/${local.artifact_repo_id}"
  api_image        = "${local.registry_base}/source-api:${var.image_tag}"
  collect_image    = "${local.registry_base}/collect:${var.image_tag}"
  api_secret_id    = "telcopulse-api-key"
}

# ---------------------------------------------------------------------------
# 2. APIs supplémentaires + Artifact Registry
# ---------------------------------------------------------------------------
resource "google_project_service" "phase6_apis" {
  for_each = toset([
    "run.googleapis.com",
    "artifactregistry.googleapis.com",
    "cloudbuild.googleapis.com",
    "secretmanager.googleapis.com",
    "iam.googleapis.com",
  ])

  project            = local.config.project_id
  service            = each.value
  disable_on_destroy = false
}

resource "google_artifact_registry_repository" "telcopulse" {
  location      = local.config.region
  repository_id = local.artifact_repo_id
  description   = "Dépôt Docker TelcoPulse (source_api et collect)"
  format        = "DOCKER"

  depends_on = [google_project_service.phase6_apis["artifactregistry.googleapis.com"]]
}

# ---------------------------------------------------------------------------
# 4. Secret Manager (secret vide créé par Terraform ; valeur ajoutée à la main)
# ---------------------------------------------------------------------------
resource "google_secret_manager_secret" "api_key" {
  secret_id = local.api_secret_id

  replication {
    auto {}
  }

  depends_on = [google_project_service.phase6_apis["secretmanager.googleapis.com"]]
}

# ---------------------------------------------------------------------------
# 5. Service Accounts & Droits minimaux
# ---------------------------------------------------------------------------
resource "google_service_account" "sa_source_api" {
  account_id   = "sa-source-api"
  display_name = "Service Account - TelcoPulse Source API"
}

resource "google_service_account" "sa_collect" {
  account_id   = "sa-collect"
  display_name = "Service Account - TelcoPulse Collect Job"
}

# sa-source-api : lecture du secret uniquement
resource "google_secret_manager_secret_iam_member" "sa_source_api_secret_reader" {
  project   = local.config.project_id
  secret_id = google_secret_manager_secret.api_key.secret_id
  role      = "roles/secretmanager.secretAccessor"
  member    = "serviceAccount:${google_service_account.sa_source_api.email}"
}

# sa-collect : écriture dans le bucket landing uniquement
resource "google_storage_bucket_iam_member" "sa_collect_landing_writer" {
  bucket = google_storage_bucket.landing.name
  role   = "roles/storage.objectCreator"
  member = "serviceAccount:${google_service_account.sa_collect.email}"
}

# sa-collect : dataEditor sur le dataset raw
resource "google_bigquery_dataset_iam_member" "sa_collect_raw_data_editor" {
  project    = local.config.project_id
  dataset_id = google_bigquery_dataset.raw.dataset_id
  role       = "roles/bigquery.dataEditor"
  member     = "serviceAccount:${google_service_account.sa_collect.email}"
}

# sa-collect : bigquery.jobUser sur le projet
resource "google_project_iam_member" "sa_collect_bq_job_user" {
  project = local.config.project_id
  role    = "roles/bigquery.jobUser"
  member  = "serviceAccount:${google_service_account.sa_collect.email}"
}

# sa-collect : lecture du secret
resource "google_secret_manager_secret_iam_member" "sa_collect_secret_reader" {
  project   = local.config.project_id
  secret_id = google_secret_manager_secret.api_key.secret_id
  role      = "roles/secretmanager.secretAccessor"
  member    = "serviceAccount:${google_service_account.sa_collect.email}"
}

# ---------------------------------------------------------------------------
# 6. Cloud Run Service (API) & Cloud Run Job (collect)
# ---------------------------------------------------------------------------
resource "google_cloud_run_v2_service" "source_api" {
  name     = "telcopulse-source-api"
  location = local.config.region
  ingress  = "INGRESS_TRAFFIC_ALL"

  template {
    service_account = google_service_account.sa_source_api.email

    containers {
      image = local.api_image

      ports {
        container_port = 8080
      }

      env {
        name = "API_KEY"
        value_source {
          secret_key_ref {
            secret  = google_secret_manager_secret.api_key.secret_id
            version = "latest"
          }
        }
      }
    }
  }

  depends_on = [
    google_project_service.phase6_apis["run.googleapis.com"],
    google_artifact_registry_repository.telcopulse,
    google_secret_manager_secret_iam_member.sa_source_api_secret_reader,
  ]
}

resource "google_cloud_run_v2_job" "collect" {
  name     = "telcopulse-collect"
  location = local.config.region

  template {
    template {
      service_account = google_service_account.sa_collect.email
      max_retries     = 0

      containers {
        image = local.collect_image

        env {
          name  = "SOURCE_API_URL"
          value = google_cloud_run_v2_service.source_api.uri
        }

        env {
          name = "API_KEY"
          value_source {
            secret_key_ref {
              secret  = google_secret_manager_secret.api_key.secret_id
              version = "latest"
            }
          }
        }

        # Noms issus de config/pipeline.yaml via local.config
        env {
          name  = "PROJECT_ID"
          value = local.config.project_id
        }

        env {
          name  = "REGION"
          value = local.config.region
        }

        env {
          name  = "LANDING_BUCKET"
          value = google_storage_bucket.landing.name
        }

        env {
          name  = "RAW_DATASET"
          value = google_bigquery_dataset.raw.dataset_id
        }
      }
    }
  }

  depends_on = [
    google_project_service.phase6_apis["run.googleapis.com"],
    google_artifact_registry_repository.telcopulse,
    google_cloud_run_v2_service.source_api,
    google_secret_manager_secret_iam_member.sa_collect_secret_reader,
    google_storage_bucket_iam_member.sa_collect_landing_writer,
    google_bigquery_dataset_iam_member.sa_collect_raw_data_editor,
    google_project_iam_member.sa_collect_bq_job_user,
  ]
}


resource "google_cloud_run_v2_service_iam_member" "source_api_public_invoker" {
  project  = local.config.project_id
  location = local.config.region
  name     = google_cloud_run_v2_service.source_api.name
  role     = "roles/run.invoker"
  member   = "allUsers"
}