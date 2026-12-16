# TelcoPulse — Plateforme Data Engineering de détection du churn et du revenu à risque

**Problème business :** repérer les clients d'un opérateur télécom qui sont sur le point de partir, avant leur départ, et chiffrer en dirhams (MAD) le revenu mensuel qu'ils représentent.

> **English Summary:** TelcoPulse is an end-to-end data engineering platform on Google Cloud. It ingests data from a simulated Moroccan telecom operator (FastAPI on Cloud Run) into GCS and BigQuery, then models it with dbt (curated views, an SCD Type 2 customer snapshot and a partitioned star schema). Cloud Composer 3 orchestrates the pipeline, and dbt runs in its own Cloud Run Job. The marts answer four churn questions: revenue at risk by city, churn rate by plan, the impact of a downgrade (via SCD2) and the top complaints before churn. All infrastructure is defined in Terraform, with least-privilege service accounts.

---

## Sommaire

1. [La source de données et pourquoi ce choix](#1-la-source-de-données-et-pourquoi-ce-choix)
2. [Architecture et schéma en étoile](#2-architecture-et-schéma-en-étoile)
3. [Les 4 questions business et leurs réponses](#3-les-4-questions-business-et-leurs-réponses)
4. [Déployer et lancer : du clone au premier run](#4-déployer-et-lancer--du-clone-au-premier-run)
5. [Les limites, honnêtement](#5-les-limites-honnêtement)
6. [Coûts Cloud et FinOps](#6-coûts-cloud-et-finops)
7. [Journal : ce que j'ai appris, phase par phase](#7-journal--ce-que-jai-appris-phase-par-phase)

### Structure du dépôt

```text
telcopulse/
├── config/pipeline.yaml          # Source unique de configuration (projet, région, bucket, datasets)
├── source_api/                   # API FastAPI simulant le SI de l'opérateur (image source-api)
├── collect/                      # Job d'ingestion API -> GCS -> BigQuery raw (image collect)
│   └── schemas/                  # Schémas BigQuery explicites des 4 sources
├── transformation/
│   ├── dbt/                      # Projet dbt (curated, snapshots, marts, analyses, tests) + Dockerfile
│   └── dags/telcopulse_dag.py    # DAG Airflow telcopulse_daily_pipeline
├── terraform/                    # Toute l'infrastructure GCP (IaC)
├── scripts/build_images.ps1      # Build et push des images source-api et collect
├── tests/test_api.py             # Tests de l'API source
└── notebooks/01_exploration.ipynb
```

---

## 1. La source de données et pourquoi ce choix

### Pourquoi des données simulées ?

Aucun opérateur télécom ne publie de données réelles sur ses clients, leurs usages ou leurs plaintes. Deux raisons à cela :

- **Protection des données personnelles** : au Maroc, la loi 09-08 encadre ce type de données sous le contrôle de la **CNDP**, et le **RGPD** s'applique pour les données européennes. Les numéros, les usages et les tickets d'un client sont des données personnelles.
- **Secret commercial** : le taux de churn, le revenu par offre et les motifs de plainte sont des informations stratégiques pour un opérateur.

J'ai donc construit une **source simulée réaliste et déterministe** : la même date et la même graine donnent toujours les mêmes données. Elle se comporte comme un vrai système d'information. Les réponses sont paginées, l'accès passe par une clé API, et environ 1,5 % des lignes sont volontairement sales (doublons, valeurs nulles, montants négatifs) pour que les tests dbt aient de vrais problèmes à attraper.

### Description de la source

| Élément | Détail |
|---|---|
| Service | API **FastAPI** conteneurisée (image `source-api`, service Cloud Run `telcopulse-source-api`) |
| Authentification | En-tête `X-API-Key`, valeur lue depuis Secret Manager (`telcopulse-api-key`) |
| Base comportementale | Les distributions du dataset **IBM Telco Customer Churn** (Kaggle) : ancienneté, contrat, moyen de paiement, montant mensuel, étiquette de churn |
| Géographie | 6 villes marocaines : **Casablanca, Rabat, Marrakech, Fès, Tanger, Agadir** |
| Fenêtre simulée | À partir du `2026-10-01` |

| Endpoint | Contenu |
|---|---|
| `GET /health` | Sonde de santé (sans clé) |
| `GET /plans` | Catalogue des offres (prépayé, postpayé, fibre) en MAD |
| `GET /customers?date=` | L'état de chaque client à la date donnée : offre, prix, statut `active` ou `churned`, `last_changed_at` |
| `GET /usage?date=` | L'usage quotidien (CDR) : minutes voix, SMS, data en Mo, recharges en MAD |
| `GET /tickets?date=` | Les tickets support : catégorie, canal, langue (darija, fr, ar) et texte de la plainte |

Pour ce qui alimente l'historique SCD2 : chaque client reçoit une ville et une offre stables. Environ 35 % des clients changent une fois d'offre pendant la fenêtre. Les clients marqués `Churn = Yes` résilient à une date fixe, après une phase de déclin pendant laquelle leur usage baisse et leurs plaintes augmentent.

> Les fichiers `source_api/data/customers.csv` (Kaggle) et `source_api/data/plans.csv` **ne sont pas versionnés** (`data/` est dans `.gitignore`). Il faut les placer à cet endroit avant de construire l'image `source-api`.

---

## 2. Architecture et schéma en étoile

### Flux de bout en bout

```mermaid
flowchart LR
    API["API Source FastAPI<br/>(Cloud Run : telcopulse-source-api)"]
    SM[("Secret Manager<br/>telcopulse-api-key")]
    COL["Job d'ingestion Cloud Run<br/>(telcopulse-collect)"]
    GCS[("Cloud Storage<br/>telcopulse-landing-bucket<br/>NDJSON brut")]
    RAW[("BigQuery<br/>raw<br/>partitionné par jour")]
    DBT["Job dbt Cloud Run<br/>(telcopulse-dbt · sa-dbt)"]
    CUR[("BigQuery<br/>curated (vues)")]
    SNAP[("BigQuery<br/>snapshots (SCD2)")]
    MARTS[("BigQuery<br/>marts<br/>étoile + analyses Q1–Q4")]

    subgraph ORCH["Cloud Composer 3 / Airflow · DAG telcopulse_daily_pipeline (02:00 Africa/Casablanca)"]
        direction LR
        T1[collect] --> T2[dbt_source_freshness] --> T3[dbt_snapshot] --> T4[dbt_build]
    end

    SM -. clé API .-> API
    SM -. clé API .-> COL
    API -- "HTTP paginé + X-API-Key" --> COL
    COL --> GCS
    COL -- "load job WRITE_TRUNCATE<br/>(partition du jour)" --> RAW
    T1 -. CloudRunExecuteJobOperator .-> COL
    T2 -. CloudRunExecuteJobOperator .-> DBT
    T3 -. CloudRunExecuteJobOperator .-> DBT
    T4 -. CloudRunExecuteJobOperator .-> DBT
    RAW --> DBT
    DBT --> CUR --> SNAP --> MARTS
```

Le job de collecte est **idempotent et paramétré par date** (`--date=YYYY-MM-DD`, que le DAG renseigne avec `{{ ds }}`). Chaque run écrit un fichier `gs://<bucket>/<source>/date=<date>/run_<ts>.ndjson`, puis **remplace la partition du jour** dans `raw.<source>$YYYYMMDD`. On peut donc relancer un même jour sans créer de doublons.

### Décision d'architecture : dbt isolé dans un Cloud Run Job

Au départ, je voulais installer `dbt-bigquery` comme paquet PyPI dans Composer. Cela crée des **conflits de dépendances** avec les contraintes figées de l'image `composer-3-airflow-2.11.1` (`apache-airflow==2.11.1+composer`) : versions incompatibles de `protobuf`, `google-cloud-*`, `agate`, etc. La mise à jour de l'environnement échoue, ou casse Airflow.

J'ai donc choisi de **séparer complètement les deux** :

- dbt tourne dans **sa propre image** (`transformation/dbt/Dockerfile`, `dbt-bigquery>=1.8,<1.10`). Le Cloud Run Job **`telcopulse-dbt`** l'exécute sous un compte de service dédié, **`sa-dbt`**, qui a `bigquery.jobUser`, lecture seule sur `raw` et écriture seulement sur `curated`, `snapshots` et `marts`.
- Airflow ne fait qu'**orchestrer**. Chaque tâche est un `CloudRunExecuteJobOperator` qui remplace seulement les arguments du conteneur (`source freshness`, `snapshot`, `build`). Le compte `sa-composer` a besoin pour cela de `roles/run.developer`, car `run.invoker` ne suffit pas pour exécuter un job avec des *overrides*. Composer n'installe aucun paquet PyPI supplémentaire.

Ce choix apporte trois choses : une image Composer intacte, des versions de dbt indépendantes d'Airflow, et des droits IAM séparés par charge de travail.

### Schéma en étoile (`marts`)

```mermaid
erDiagram
    dim_customer ||--o{ fct_daily_usage : "customer_sk (version SCD2 valide à date_key)"
    dim_plan     ||--o{ fct_daily_usage : "plan_code"
    dim_city     ||--o{ fct_daily_usage : "city_code"
    dim_date     ||--o{ fct_daily_usage : "date_key"

    fct_daily_usage {
        string  customer_sk  FK "clé de clustering"
        string  customer_id
        string  plan_code    FK
        string  city_code    FK
        date    date_key     FK "partition journalière"
        float   voice_minutes
        int     sms_count
        float   data_mb
        float   recharge_mad
        int     nb_tickets
    }
    dim_customer {
        string    customer_sk PK "hash(customer_id, valid_from)"
        string    customer_id
        string    city
        string    contract_type
        string    plan_code
        float     monthly_price_mad
        string    status
        timestamp valid_from
        timestamp valid_to   "9999-12-31 si version ouverte"
        bool      is_current
    }
    dim_plan {
        string plan_code PK
        string plan_name
        float  monthly_price_mad
        int    data_gb
        string plan_type "prepaid / postpaid"
    }
    dim_city {
        string city_code PK
        string city_name
        string region
    }
    dim_date {
        date   date_key PK
        int    year
        int    month
        int    week_of_year
        bool   is_weekend
        bool   is_moroccan_holiday
        string holiday_name
    }
```

- **`fct_daily_usage`** est incrémentale (`insert_overwrite`), **partitionnée par jour sur `date_key`** et **clusterisée par `customer_sk`**. Chaque ligne d'usage est rattachée à la version client valide **ce jour-là** : on joint sur `valid_from <= date_key < valid_to`.
- **`dim_customer`** est une **SCD Type 2** construite à partir du snapshot dbt `snap_customers` (stratégie `timestamp` sur `last_changed_at`, `invalidate_hard_deletes`).
- **Tests** : `unique`, `not_null` et `relationships` dans `models/marts/schema.yml`, plus un test singulier, `assert_one_open_version_per_customer`, qui vérifie qu'un client n'a jamais plus d'une version ouverte à la fois.

---

## 3. Les 4 questions business et leurs réponses

> Résultats calculés sur les vues `marts.q*` à la date d'évaluation **`2026-12-15`** (`vars.run_date` dans `dbt_project.yml`).

### Q1 — Revenu mensuel à risque par ville (`q1_revenue_at_risk_by_city`)

**794 clients actifs** dont l'usage data a chuté de **plus de 30 % sur 2 semaines** représentent **224 256,00 MAD/mois** de revenu à risque.

| Ville | Clients à risque | Revenu à risque (MAD/mois) |
|---|---:|---:|
| Fès | 141 | 41 659,00 |
| Tanger | 145 | 39 405,00 |
| Marrakech | 138 | 38 962,00 |
| Rabat | 126 | 37 074,00 |
| Casablanca | 129 | 35 621,00 |
| Agadir | 115 | 31 535,00 |
| **Total** | **794** | **224 256,00** |

### Q2 — Taux de résiliation par offre (`q2_churn_rate_by_plan`)

| Offre | Libellé | Type | Taux de churn | Résiliés / clients |
|---|---|---|---:|---:|
| `FIB_399` | Fibre 200 Mega | postpaid | **35,47 %** | 1 346 / 3 795 |
| `PRE_99` | Recharge Plus 99 | prepaid | 19,65 % | 89 / 453 |
| `FIB_299` | Fibre 100 Mega | postpaid | 19,38 % | 125 / 645 |
| `POST_149` | Forfait Liberté 149 | postpaid | 16,90 % | 71 / 420 |
| `PRE_49` | Recharge Eco 49 | prepaid | 16,30 % | 74 / 454 |
| `POST_199` | Forfait Max 199 | postpaid | 12,85 % | 164 / 1 276 |

### Q3 — Impact du passage à une offre moins chère (`q3_downgrade_churn_impact`)

Cette question n'a de réponse **que grâce au SCD Type 2**. Il faut comparer chaque version de `dim_customer` à la précédente (avec `LAG` sur `monthly_price_mad`) pour savoir qui a été rétrogradé.

| Segment | Taux de churn | Résiliés / clients |
|---|---:|---:|
| Downgrade (offre moins chère) | **2,27 %** | 11 / 484 |
| Sans downgrade | **28,33 %** | 1 858 / 6 559 |

Les clients passés à une offre moins chère résilient environ 12 fois moins souvent que les autres. Dans ces données, **le downgrade joue le rôle d'un levier de rétention** : proposer une offre moins chère à un client à risque coûte moins cher que de le perdre.

### Q4 — Principaux motifs de plainte avant résiliation (`q4_top_complaint_categories_before_churn`)

Ce sont les tickets ouverts dans les **14 jours** avant la date de résiliation.

| Catégorie | Tickets | Clients distincts |
|---|---:|---:|
| `service_client` | 120 | 102 |
| `reseau` | 119 | 107 |
| `recharge` | 114 | 101 |
| `internet_lent` | 112 | 100 |
| `facture` | 106 | 94 |

---

## 4. Déployer et lancer : du clone au premier run

### Prérequis

- Un projet GCP avec la facturation activée (le dépôt utilise `telcopulse-dev` dans `config/pipeline.yaml`)
- `gcloud` CLI, Terraform `>= 1.5`, Python 3.11
- Les fichiers `customers.csv` (IBM Telco Customer Churn, Kaggle) et `plans.csv` dans `source_api/data/`

> Toute la configuration vient de **`config/pipeline.yaml`** : `project_id`, `region` (`europe-west1`), `landing_bucket` et les datasets `raw`, `curated`, `snapshots` et `marts`. Terraform le lit avec `yamldecode`, le job `collect` l'embarque dans son image et Composer le reçoit à côté du DAG. Pour utiliser un autre projet, modifiez ce fichier et les paramètres par défaut de `scripts/build_images.ps1`.

Les commandes ci-dessous sont écrites pour **PowerShell** (Windows). Les scripts du dépôt sont en `.ps1`.

### Étape 1 — Cloner et s'authentifier

```powershell
git clone <url-du-depot> telcopulse
cd telcopulse

gcloud auth login
gcloud auth application-default login      # identifiants utilisés par Terraform
gcloud config set project telcopulse-dev
```

### Étape 2 — Socle Terraform : APIs, registre Docker et secret vide

Le service Cloud Run ne peut démarrer que si **l'image existe** et que **le secret a une version**. On crée donc d'abord le socle.

```powershell
cd terraform
terraform init
terraform apply `
  -target="google_project_service.apis" `
  -target="google_project_service.phase6_apis" `
  -target="google_artifact_registry_repository.telcopulse" `
  -target="google_secret_manager_secret.api_key"
```

### Étape 3 — Ajouter la clé API dans Secret Manager (étape manuelle)

Terraform crée le secret `telcopulse-api-key` **sans valeur**, pour qu'aucune clé ne se retrouve dans le code ni dans le `.tfstate`. On ajoute la valeur à la main, sans retour à la ligne final :

```powershell
$tmp = Join-Path $env:TEMP "telcopulse-key.txt"
[IO.File]::WriteAllText($tmp, "<votre-cle-api-longue-et-aleatoire>")
gcloud secrets versions add telcopulse-api-key --data-file="$tmp"
Remove-Item $tmp
```

### Étape 4 — Construire et pousser les images Docker (tag `v1`)

Les images vont dans `europe-west1-docker.pkg.dev/telcopulse-dev/telcopulse/` : `source-api:v1`, `collect:v1` et `dbt:v1`.

```powershell
cd ..
# source-api et collect (le script copie config/pipeline.yaml dans l'image collect)
.\scripts\build_images.ps1 -ProjectId telcopulse-dev -Region europe-west1 -Tag v1

# dbt : il faut récupérer les paquets (dbt_utils) avant le build, car dbt_packages/ n'est pas versionné
cd transformation\dbt
pip install "dbt-bigquery>=1.8.0,<1.10.0"
dbt deps
gcloud builds submit . --tag europe-west1-docker.pkg.dev/telcopulse-dev/telcopulse/dbt:v1
cd ..\..
```

### Étape 5 — Déployer toute l'infrastructure, sans Composer

```powershell
cd terraform
terraform apply -var="enable_composer=false"
```

Cette commande crée le bucket landing, les 4 datasets BigQuery, les comptes de service `sa-source-api`, `sa-collect`, `sa-dbt` et `sa-composer` avec leurs rôles minimaux, le service `telcopulse-source-api` et les jobs `telcopulse-collect` et `telcopulse-dbt`.

### Étape 6 — Premier run manuel, sans Composer

```powershell
# Collecte d'une journée (idempotent : on peut relancer sans risque)
gcloud run jobs execute telcopulse-collect --region europe-west1 --args="--date=2026-12-15" --wait

# Transformations dbt (la date traitée vient de vars.run_date ou de la variable DBT_RUN_DATE)
gcloud run jobs execute telcopulse-dbt --region europe-west1 --args="source,freshness" --wait
gcloud run jobs execute telcopulse-dbt --region europe-west1 --args="snapshot" --update-env-vars DBT_RUN_DATE=2026-12-15 --wait
gcloud run jobs execute telcopulse-dbt --region europe-west1 --args="build"    --update-env-vars DBT_RUN_DATE=2026-12-15 --wait
```

> **Historique SCD2 et Q1/Q3.** Pour reconstruire l'historique des versions client et disposer de 2 semaines d'usage, rejouez `collect` puis `snapshot` **jour par jour** depuis `2026-10-01`, en passant chaque fois `DBT_RUN_DATE`, puis lancez un `build` final. Le snapshot capture l'état de `curated.cur_customers`, qui est filtré sur cette date.

### Étape 7 — Activer Composer et lancer le DAG

```powershell
terraform apply -var="enable_composer=true"     # environ 20 à 30 min ; envoie aussi le DAG et pipeline.yaml
terraform output airflow_uri                    # URL de l'interface Airflow

gcloud composer environments run telcopulse-composer --location europe-west1 dags unpause -- telcopulse_daily_pipeline
gcloud composer environments run telcopulse-composer --location europe-west1 dags trigger -- telcopulse_daily_pipeline
```

Le DAG `telcopulse_daily_pipeline` tourne ensuite tous les jours à **02:00 (Africa/Casablanca)** : `collect → dbt_source_freshness → dbt_snapshot → dbt_build`, avec 2 tentatives par tâche et un seul run actif à la fois.

### Hygiène des secrets (vérifiée)

`.gitignore` exclut `.env`, `terraform.tfvars`, `*.tfstate*`, `.terraform/`, `data/` et **tous les `*.json`**, sauf les schémas `collect/schemas/*.json`. Vérification faite sur `git ls-files` : **aucun `.env`, aucune clé JSON de compte de service et aucun `.tfstate` n'est suivi par Git**. Seul `.env.example`, sans aucune valeur réelle, est versionné. L'état Terraform reste local (`terraform/terraform.tfstate`, ignoré par Git).

---

## 5. Les limites, honnêtement

- **Les données sont synthétiques.** Le dataset IBM Telco décrit des clients américains. Je l'utilise seulement comme **proxy comportemental**, et la ville marocaine de chaque client est attribuée au hasard (de façon déterministe). Les chiffres de la section 3 décrivent le simulateur, pas un vrai marché marocain.
- **Le signal de churn est injecté par construction.** Dans le simulateur, les clients qui vont partir voient leur usage baisser et leurs plaintes augmenter avant de résilier. Q1 et Q4 retrouvent donc un signal **que j'ai moi-même programmé**. Cela valide la chaîne technique et la logique SQL, pas un pouvoir prédictif réel.
- **Le résultat de Q3 vient aussi des règles de simulation.** Les changements d'offre ne sont tirés que pour des dates antérieures à la résiliation, et l'offre de destination est tirée au hasard. Le faible churn des clients rétrogradés est donc en partie un effet de construction, pas une preuve causale.
- **Les montants en MAD reposent sur un taux fixe.** Les `Monthly Charges` (USD) sont multipliés par **×10**, puis rattachés à l'offre au prix le plus proche. Ce rattachement concentre beaucoup de clients sur `FIB_399`, ce qui pèse sur Q2.
- **Le DAG ne transmet pas encore la date au job dbt.** `collect` reçoit bien `{{ ds }}`, mais `cur_customers` lit `DBT_RUN_DATE`, sinon la valeur de `vars.run_date` figée dans l'image (`2026-12-15`). Pour une vraie production, il faudrait passer `DBT_RUN_DATE={{ ds }}` dans les *overrides* du DAG.
- **L'API source est publique** (`allUsers` en `run.invoker`) et n'est protégée que par la clé `X-API-Key`. C'est acceptable pour une démo, pas pour de vraies données.
- **Il n'y a ni monitoring ni alerting** (Cloud Monitoring, SLA de fraîcheur) et **pas de CI/CD** : les images et l'infrastructure se déploient à la main.

---

## 6. Coûts Cloud et FinOps

| Service | Modèle de facturation | Coût au repos |
|---|---|---|
| Cloud Run (service API et jobs `collect` / `dbt`) | Serverless, scale-to-zero, facturé à l'exécution | ~0 $ |
| BigQuery | Stockage (très faible ici) et octets scannés ; partitionnement et clustering limitent le scan | ~0 $ |
| Cloud Storage | Stockage ; règle de cycle de vie qui supprime les objets après **90 jours** | ~0 $ |
| Artifact Registry / Secret Manager | Stockage d'images et de secrets | quelques centimes par mois |
| **Cloud Composer 3** | **Facturé à l'heure, même sans aucun DAG en cours** | **~0,35 à 0,50 $/h**, soit environ 8 à 12 $/jour |

Au repos, la plateforme coûte **presque 0 $/jour**, sauf Composer. C'est pour cette raison qu'il est piloté par la variable Terraform `enable_composer` (désactivée par défaut). Pour **éteindre Composer sans toucher aux données** (bucket, datasets BigQuery, jobs et images restent en place) :

```powershell
cd terraform
terraform apply -var="enable_composer=false"
```

Entre-temps, le pipeline peut toujours tourner à la main avec `gcloud run jobs execute` (voir l'étape 6). Pour le rallumer : `terraform apply -var="enable_composer=true"`.

---

## 7. Journal : ce que j'ai appris, phase par phase

**Phase 1 — Cadrage et architecture lakehouse.** Je suis parti de la question business (« combien de MAD risque-t-on de perdre, et où ? ») avant de choisir les outils. J'ai découpé le stockage en couches `raw → curated → snapshots → marts`. J'ai aussi appris à mettre toute la configuration dans un seul fichier (`config/pipeline.yaml`), lu par Terraform, Python et Airflow, pour qu'aucun nom de ressource ne soit codé en dur à deux endroits.

**Phase 2 — Une API source simulée crédible.** Pour qu'une source simulée soit utile, elle doit être **déterministe** (graines dérivées d'un hash), **paginée**, **authentifiée** et **imparfaite**. Les 1,5 % de lignes sales servent à tester la robustesse du pipeline. J'ai aussi conçu les changements d'offre et les dates de churn pour qu'ils produisent un vrai historique SCD2.

**Phase 3 — Ingestion idempotente paramétrée par date.** Pour le job `collect`, j'ai ajouté des retries avec backoff, des schémas BigQuery explicites plutôt que l'autodétection, et des fichiers NDJSON bruts sur GCS pour la traçabilité. Surtout, j'ai remplacé la partition `table$YYYYMMDD` en `WRITE_TRUNCATE`, ce qui permet de rejouer n'importe quel jour sans créer de doublons. J'ai retenu une règle : un job doit prendre une **date en argument**, pas utiliser « aujourd'hui ».

**Phase 4 — Couche curated et SCD Type 2.** Les vues `cur_*` nettoient et typent les données et filtrent les anomalies. Le snapshot `snap_customers` utilise la stratégie `timestamp` sur `last_changed_at`. J'ai compris qu'**un snapshot ne capture que l'état qu'on lui montre** : pour obtenir de l'historique, il faut le lancer à chaque date.

**Phase 5 — Modélisation dimensionnelle et tests dbt.** J'ai construit un schéma en étoile avec un fait journalier partitionné et clusterisé, une jointure *point-in-time* sur la SCD2, et des dimensions date (avec les jours fériés marocains) et ville (avec les régions). Les tests `unique`, `not_null`, `relationships` et le test singulier « une seule version ouverte par client » ont attrapé de vrais bugs. Q3 montre concrètement ce que la SCD2 apporte.

**Phase 6 — IaC Terraform et moindre privilège IAM.** Toute l'infrastructure est déclarée dans Terraform, avec un compte de service par charge de travail. Les droits sont donnés **au niveau de la ressource** quand c'est possible (`objectCreator` sur le bucket, `dataEditor` sur un dataset précis, `secretAccessor` sur un secret précis). Le secret est créé vide par Terraform et rempli à la main, pour que la clé n'apparaisse jamais dans le state ni dans Git.

**Phase 7 — Orchestration : découplage Cloud Run Job et `roles/run.developer`.** Installer dbt dans Composer 3 provoquait des conflits PyPI avec `apache-airflow==2.11.1+composer`. J'ai donc isolé dbt dans le job `telcopulse-dbt`, exécuté par `sa-dbt` et déclenché par `CloudRunExecuteJobOperator`. Un détail IAM m'a coûté du temps : passer des *overrides* (`args`) à un job exige `run.jobs.runWithOverrides`, donc **`roles/run.developer`** pour `sa-composer`. `run.invoker` ne suffit pas.

**Phase 8 — FinOps et documentation.** J'ai identifié le seul poste coûteux au repos, Composer, et je l'ai rendu jetable avec `enable_composer`. Le reste de la plateforme est serverless et scale-to-zero, avec une rétention de 90 jours sur le landing. Enfin, j'ai rédigé cette documentation en restant **honnête sur les limites** : un pipeline bien construit sur des données synthétiques reste une démonstration technique, pas une étude de marché.
