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

# --- Service Account & Cloud Run Job pour dbt (découplé de Composer) ---

resource "google_service_account" "dbt" {
  account_id   = "sa-dbt"
  display_name = "TelcoPulse dbt Cloud Run Job Service Account"
}

resource "google_project_iam_member" "dbt_bq_job_user" {
  project = local.config.project_id
  role    = "roles/bigquery.jobUser"
  member  = "serviceAccount:${google_service_account.dbt.email}"
}

resource "google_bigquery_dataset_iam_member" "dbt_raw_viewer" {
  dataset_id = local.config.datasets.raw
  role       = "roles/bigquery.dataViewer"
  member     = "serviceAccount:${google_service_account.dbt.email}"
}

resource "google_bigquery_dataset_iam_member" "dbt_datasets_editor" {
  for_each = google_bigquery_dataset.dbt_datasets

  dataset_id = each.value.dataset_id
  role       = "roles/bigquery.dataEditor"
  member     = "serviceAccount:${google_service_account.dbt.email}"
}

resource "google_cloud_run_v2_job" "dbt" {
  name                = "telcopulse-dbt"
  location            = local.config.region

  template {
    template {
      service_account = google_service_account.dbt.email
      timeout         = "900s"
      max_retries     = 1

      containers {
        image = "${local.config.region}-docker.pkg.dev/${local.config.project_id}/telcopulse/dbt:${var.image_tag}"

        env {
          name  = "GCP_PROJECT"
          value = local.config.project_id
        }

        resources {
          limits = {
            cpu    = "1"
            memory = "1Gi"
          }
        }
      }
    }
  }

  depends_on = [
    google_project_service.apis,
    google_project_iam_member.dbt_bq_job_user,
    google_bigquery_dataset_iam_member.dbt_raw_viewer,
    google_bigquery_dataset_iam_member.dbt_datasets_editor,
  ]
}

# --- API & Service Agent Cloud Composer 3 ---

resource "google_project_service" "composer_api" {
  service            = "composer.googleapis.com"
  disable_on_destroy = false
}

data "google_project" "current" {}

resource "google_project_iam_member" "composer_service_agent_v2_ext" {
  project    = local.config.project_id
  role       = "roles/composer.ServiceAgentV2Ext"
  member     = "serviceAccount:service-${data.google_project.current.number}@cloudcomposer-accounts.iam.gserviceaccount.com"
  depends_on = [google_project_service.composer_api]
}

# --- Service Account sa-composer (moindre privilège) ---

resource "google_service_account" "composer" {
  account_id   = "sa-composer"
  display_name = "TelcoPulse Cloud Composer Worker Service Account"
}

resource "google_project_iam_member" "composer_worker" {
  project = local.config.project_id
  role    = "roles/composer.worker"
  member  = "serviceAccount:${google_service_account.composer.email}"
}

resource "google_project_iam_member" "composer_bq_job_user" {
  project = local.config.project_id
  role    = "roles/bigquery.jobUser"
  member  = "serviceAccount:${google_service_account.composer.email}"
}

resource "google_project_iam_member" "composer_run_developer" {
  project = local.config.project_id
  role    = "roles/run.developer"
  member  = "serviceAccount:${google_service_account.composer.email}"
}

resource "google_bigquery_dataset_iam_member" "composer_raw_viewer" {
  dataset_id = local.config.datasets.raw
  role       = "roles/bigquery.dataViewer"
  member     = "serviceAccount:${google_service_account.composer.email}"
}

resource "google_bigquery_dataset_iam_member" "composer_dbt_editor" {
  for_each = google_bigquery_dataset.dbt_datasets

  dataset_id = each.value.dataset_id
  role       = "roles/bigquery.dataEditor"
  member     = "serviceAccount:${google_service_account.composer.email}"
}

# --- Environnement Cloud Composer 3 (piloté par enable_composer, sans conflit PyPI) ---

resource "google_composer_environment" "telcopulse" {
  count   = var.enable_composer ? 1 : 0
  name    = "telcopulse-composer"
  region  = local.config.region
  project = local.config.project_id

  config {
    environment_size = "ENVIRONMENT_SIZE_SMALL"

    node_config {
      service_account = google_service_account.composer.email
    }

    software_config {
      image_version = "composer-3-airflow-2.11.1"
    }
  }

  depends_on = [
    google_project_service.composer_api,
    google_project_iam_member.composer_service_agent_v2_ext,
    google_project_iam_member.composer_worker,
    google_project_iam_member.composer_bq_job_user,
    google_project_iam_member.composer_run_developer,
    google_bigquery_dataset_iam_member.composer_raw_viewer,
    google_bigquery_dataset_iam_member.composer_dbt_editor,
  ]
}

# --- Envoi du DAG et de pipeline.yaml dans le bucket Composer ---

locals {
  composer_bucket      = var.enable_composer ? trimprefix(google_composer_environment.telcopulse[0].config[0].dag_gcs_prefix, "gs://") : ""
  composer_bucket_name = var.enable_composer ? split("/", local.composer_bucket)[0] : ""
}

resource "google_storage_bucket_object" "composer_dag" {
  count  = var.enable_composer ? 1 : 0
  name   = "dags/telcopulse_dag.py"
  source = "${path.module}/../transformation/dags/telcopulse_dag.py"
  bucket = local.composer_bucket_name
}

resource "google_storage_bucket_object" "composer_pipeline_yaml" {
  count  = var.enable_composer ? 1 : 0
  name   = "dags/pipeline.yaml"
  source = "${path.module}/../config/pipeline.yaml"
  bucket = local.composer_bucket_name
}