<div align="center">

# 📡 TelcoPulse

### Plateforme Data Engineering de détection du churn et du revenu à risque

**Repérer les clients télécom sur le départ avant qu'ils ne partent, et chiffrer en dirhams ce que leur départ coûterait.**

![Google Cloud](https://img.shields.io/badge/Google_Cloud-4285F4?style=for-the-badge&logo=googlecloud&logoColor=white)
![BigQuery](https://img.shields.io/badge/BigQuery-669DF6?style=for-the-badge&logo=googlebigquery&logoColor=white)
![dbt](https://img.shields.io/badge/dbt-FF694B?style=for-the-badge&logo=dbt&logoColor=white)
![Apache Airflow](https://img.shields.io/badge/Airflow_(Composer_3)-017CEE?style=for-the-badge&logo=apacheairflow&logoColor=white)
![Terraform](https://img.shields.io/badge/Terraform-7B42BC?style=for-the-badge&logo=terraform&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=for-the-badge&logo=fastapi&logoColor=white)
![Docker](https://img.shields.io/badge/Cloud_Run-2496ED?style=for-the-badge&logo=docker&logoColor=white)
![Python](https://img.shields.io/badge/Python_3.11-3776AB?style=for-the-badge&logo=python&logoColor=white)

[Le problème](#-le-problème) · [Résultats](#-en-un-coup-dœil) · [Architecture](#%EF%B8%8F-architecture) · [Questions business](#-les-4-questions-business) · [Déployer](#-déployer-du-clone-au-premier-run) · [Limites](#%EF%B8%8F-les-limites-honnêtement) · [FinOps](#-coûts-cloud--finops) · [Journal](#-journal--ce-que-jai-appris)

</div>

> **🇬🇧 English Summary:** TelcoPulse is an end-to-end data platform on Google Cloud. It detects telecom customers who are about to churn and puts a figure, in Moroccan dirhams, on the monthly revenue at risk. A simulated Moroccan operator (FastAPI on Cloud Run) feeds an idempotent ingestion job that writes to GCS and BigQuery. dbt then builds curated views, an **SCD Type 2** customer history and a **partitioned star schema**. **Cloud Composer 3** orchestrates the pipeline, and dbt runs in its own Cloud Run Job. All infrastructure is defined in **Terraform**, with least-privilege service accounts. At rest, everything except Composer costs ~$0/day.

---

## 🎯 Le problème

Un opérateur télécom perd une partie de ses clients chaque mois. En général, on s'en aperçoit **trop tard**, au moment de la résiliation. Pourtant, les signaux sont souvent là plusieurs semaines avant : l'usage data baisse, les plaintes au service client augmentent, le client change d'offre.

TelcoPulse transforme ces signaux faibles en **réponses actionnables pour les équipes business** :

| Question du métier | Ce que la plateforme répond |
|---|---|
| 💰 *Combien d'argent risque-t-on de perdre, et où ?* | Le revenu mensuel à risque **par ville**, en MAD |
| 📦 *Quelles offres perdent le plus de clients ?* | Le taux de résiliation **par offre** |
| 🔁 *Proposer une offre moins chère aide-t-il à retenir un client ?* | L'effet d'un downgrade sur le churn, rendu mesurable grâce à **l'historique SCD2** |
| 🗣️ *De quoi se plaignent les clients juste avant de partir ?* | Les **motifs de plainte** dans les 14 jours avant la résiliation |

---

## 📊 En un coup d'œil

> Résultats au **15 décembre 2026**, sur environ 7 000 clients simulés répartis dans 6 villes marocaines.

<table>
<tr>
<td align="center" width="25%"><h2>224 256 MAD</h2>de revenu mensuel à risque<br/><sub>794 clients actifs dont l'usage data a chuté de plus de 30 %</sub></td>
<td align="center" width="25%"><h2>35,5 %</h2>de churn sur la Fibre 200 Mega<br/><sub>l'offre la plus exposée, contre 12,9 % pour Forfait Max 199</sub></td>
<td align="center" width="25%"><h2>× 12</h2>moins de churn après un downgrade<br/><sub>2,27 % contre 28,33 % : un vrai levier de rétention</sub></td>
<td align="center" width="25%"><h2>~0 $/jour</h2>au repos, hors Composer<br/><sub>stack serverless et scale-to-zero</sub></td>
</tr>
</table>

### ✨ Points forts techniques

- **Ingestion idempotente** : un job paramétré par date qui remplace la partition du jour (`WRITE_TRUNCATE` sur `table$YYYYMMDD`). On peut rejouer n'importe quel jour sans créer de doublons.
- **Historique client SCD Type 2** avec les snapshots dbt, et une **jointure point-in-time** dans la table de faits.
- **Schéma en étoile** : la table de faits est partitionnée par jour et clusterisée par client.
- **Tests de qualité** dbt (`unique`, `not_null`, `relationships`, plus un test métier) sur des données **volontairement sales**.
- **Architecture découplée** : dbt tourne dans son propre Cloud Run Job, ce qui évite les conflits PyPI avec Airflow.
- **Infrastructure as Code** : 100 % Terraform, un compte de service par charge de travail, droits IAM donnés au niveau de la ressource.
- **Configuration centralisée** dans un seul fichier, `config/pipeline.yaml`, lu par Terraform, Python et Airflow.
- **FinOps** : Composer s'allume et s'éteint avec une seule variable Terraform.

---

## 🗄️ La source de données

### Pourquoi des données simulées ?

Aucun opérateur ne publie de données réelles sur ses clients, et pour de bonnes raisons :

- 🔒 **Protection des données personnelles** : la loi 09-08, contrôlée par la **CNDP** au Maroc, et le **RGPD** en Europe. Les numéros, les usages et les plaintes sont des données personnelles.
- 🏢 **Secret commercial** : le churn, le revenu par offre et les motifs de plainte sont des informations stratégiques.

J'ai donc construit une **source simulée réaliste, déterministe et imparfaite**, qui se comporte comme le vrai système d'information d'un opérateur. Les réponses sont paginées, l'accès passe par une clé API, et environ **1,5 % des lignes sont volontairement sales** (doublons, valeurs nulles, montants négatifs), pour que les tests dbt aient de vrais problèmes à attraper.

### L'API source

Une API **FastAPI** conteneurisée (service Cloud Run `telcopulse-source-api`) simule un opérateur marocain présent dans **6 villes** : Casablanca, Rabat, Marrakech, Fès, Tanger et Agadir. Elle reprend les distributions du dataset **IBM Telco Customer Churn** (Kaggle), auxquelles j'ai ajouté les usages quotidiens et les tickets support.

| Endpoint | Contenu |
|---|---|
| `GET /health` | Sonde de santé (sans clé) |
| `GET /plans` | Catalogue des offres (prépayé, postpayé, fibre) en MAD |
| `GET /customers?date=` | L'état de chaque client à la date donnée : offre, prix, statut, `last_changed_at` |
| `GET /usage?date=` | L'usage quotidien (CDR) : voix, SMS, data, recharges en MAD |
| `GET /tickets?date=` | Les tickets support : catégorie, canal, langue (darija, fr, ar) et texte de la plainte |

Les données sont conçues pour alimenter l'historique SCD2. Environ 35 % des clients changent une fois d'offre pendant la simulation. Ceux qui vont résilier traversent d'abord une **phase de déclin** : leur usage baisse et leurs plaintes augmentent.

---

## 🏗️ Architecture

```mermaid
flowchart LR
    API["🌐 API Source FastAPI<br/>Cloud Run · telcopulse-source-api"]
    SM[("🔑 Secret Manager<br/>telcopulse-api-key")]
    COL["⚙️ Job d'ingestion<br/>Cloud Run · telcopulse-collect"]
    GCS[("🪣 Cloud Storage<br/>landing bucket · NDJSON")]
    RAW[("🥉 BigQuery raw<br/>partitionné par jour")]
    DBT["🛠️ Job dbt<br/>Cloud Run · telcopulse-dbt · sa-dbt"]
    CUR[("🥈 curated<br/>vues nettoyées")]
    SNAP[("🕓 snapshots<br/>SCD Type 2")]
    MARTS[("🥇 marts<br/>étoile + analyses Q1–Q4")]

    subgraph ORCH["🗓️ Cloud Composer 3 · DAG telcopulse_daily_pipeline · 02:00 Africa/Casablanca"]
        direction LR
        T1[collect] --> T2[dbt_source_freshness] --> T3[dbt_snapshot] --> T4[dbt_build]
    end

    SM -. clé .-> API
    SM -. clé .-> COL
    API -- "HTTP paginé + X-API-Key" --> COL
    COL --> GCS
    COL -- "WRITE_TRUNCATE<br/>partition du jour" --> RAW
    T1 -. CloudRunExecuteJobOperator .-> COL
    T2 -. CloudRunExecuteJobOperator .-> DBT
    T3 -. CloudRunExecuteJobOperator .-> DBT
    T4 -. CloudRunExecuteJobOperator .-> DBT
    RAW --> DBT
    DBT --> CUR --> SNAP --> MARTS
```

| Couche | Rôle | Technologie |
|---|---|---|
| **Source** | Simule le système d'information de l'opérateur | FastAPI, Cloud Run, Secret Manager |
| **Ingestion** | Collecte paginée avec retries, archive brute, chargement idempotent | Python, Cloud Run Job, GCS, BigQuery |
| **Transformation** | Nettoyage, historisation SCD2, modélisation en étoile, tests | dbt-bigquery dans un Cloud Run Job |
| **Orchestration** | Planification quotidienne et dépendances entre tâches | Cloud Composer 3 (Airflow 2.11) |
| **Infrastructure** | Ressources, IAM, secrets, environnements | Terraform |

### 💡 Décision d'architecture : dbt isolé dans un Cloud Run Job

> **Problème rencontré :** installer `dbt-bigquery` comme paquet PyPI dans Composer 3 crée des **conflits de dépendances** avec les versions figées de `apache-airflow==2.11.1+composer` (`protobuf`, `google-cloud-*`, `agate`…). La mise à jour de l'environnement échoue, ou casse Airflow.
>
> **Solution :** dbt tourne dans **sa propre image Docker**, exécutée par le Cloud Run Job **`telcopulse-dbt`** sous un compte de service dédié, **`sa-dbt`**. Airflow ne fait qu'**orchestrer**, avec `CloudRunExecuteJobOperator`, en changeant seulement les arguments du conteneur (`source freshness`, `snapshot`, `build`).
>
> **Résultat :** l'image Composer reste intacte, les versions de dbt ne dépendent plus d'Airflow, et chaque charge de travail a ses propres droits IAM. Il faut seulement donner à `sa-composer` le rôle `roles/run.developer`, car `run.invoker` ne permet pas de passer des *overrides* à un job.

### ⭐ Schéma en étoile (`marts`)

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

- **`fct_daily_usage`** est incrémentale (`insert_overwrite`), **partitionnée par jour sur `date_key`** et **clusterisée par `customer_sk`**. Chaque ligne d'usage est rattachée à la version du client **valide ce jour-là** : on joint sur `valid_from <= date_key < valid_to`.
- **`dim_customer`** est une SCD Type 2 construite à partir du snapshot `snap_customers` (stratégie `timestamp` sur `last_changed_at`).
- **`dim_date`** contient les **jours fériés marocains**. **`dim_city`** rattache chaque ville à sa **région administrative**.
- **Tests de qualité** : `unique`, `not_null` et `relationships`, plus un test métier, `assert_one_open_version_per_customer`, qui vérifie qu'un client n'a jamais plus d'une version ouverte à la fois.

---

## 💼 Les 4 questions business

> Chaque question correspond à une vue dbt dans `marts`. Résultats au **`2026-12-15`**.

### Q1 — Combien de revenu est à risque, par ville ? · `q1_revenue_at_risk_by_city`

On compte les clients actifs dont l'usage data a **chuté de plus de 30 % entre deux semaines consécutives**. Ils sont **794**, et ils représentent **224 256,00 MAD/mois**.

| Ville | Clients à risque | Revenu à risque (MAD/mois) |
|---|---:|---:|
| 🥇 Fès | 141 | **41 659,00** |
| Tanger | 145 | 39 405,00 |
| Marrakech | 138 | 38 962,00 |
| Rabat | 126 | 37 074,00 |
| Casablanca | 129 | 35 621,00 |
| Agadir | 115 | 31 535,00 |
| **Total** | **794** | **224 256,00** |

> 👉 **À retenir :** le risque est réparti sur toutes les villes. **Fès** arrive en tête en valeur et **Tanger** en nombre de clients. Ce sont les deux villes où une campagne de rétention rapporterait le plus.

### Q2 — Quelles offres perdent le plus de clients ? · `q2_churn_rate_by_plan`

| Offre | Libellé | Type | Taux de churn | Résiliés / clients |
|---|---|---|---:|---:|
| `FIB_399` | Fibre 200 Mega | postpaid | 🔴 **35,47 %** | 1 346 / 3 795 |
| `PRE_99` | Recharge Plus 99 | prepaid | 19,65 % | 89 / 453 |
| `FIB_299` | Fibre 100 Mega | postpaid | 19,38 % | 125 / 645 |
| `POST_149` | Forfait Liberté 149 | postpaid | 16,90 % | 71 / 420 |
| `PRE_49` | Recharge Eco 49 | prepaid | 16,30 % | 74 / 454 |
| `POST_199` | Forfait Max 199 | postpaid | 🟢 12,85 % | 164 / 1 276 |

> 👉 **À retenir :** l'offre la plus chère, Fibre 200 Mega, perd plus d'un client sur trois. C'est aussi elle qui pèse le plus lourd en revenu perdu.

### Q3 — Proposer une offre moins chère aide-t-il à retenir un client ? · `q3_downgrade_churn_impact`

Seul **l'historique SCD Type 2** permet de répondre. Il faut comparer chaque version de `dim_customer` à la précédente (avec `LAG` sur le prix) pour savoir quels clients ont été rétrogradés.

| Segment | Taux de churn | Résiliés / clients |
|---|---:|---:|
| Downgrade (offre moins chère) | 🟢 **2,27 %** | 11 / 484 |
| Sans downgrade | 🔴 **28,33 %** | 1 858 / 6 559 |

> 👉 **À retenir :** les clients passés à une offre moins chère résilient **environ 12 fois moins**. Proposer une offre plus adaptée à un client à risque coûte moins cher que de le perdre.

### Q4 — De quoi se plaignent les clients juste avant de partir ? · `q4_top_complaint_categories_before_churn`

Ce sont les tickets ouverts dans les **14 jours** avant la résiliation.

| Catégorie | Tickets | Clients distincts |
|---|---:|---:|
| `service_client` | 120 | 102 |
| `reseau` | 119 | 107 |
| `recharge` | 114 | 101 |
| `internet_lent` | 112 | 100 |
| `facture` | 106 | 94 |

> 👉 **À retenir :** aucun motif ne domine. Le **service client** et le **réseau** arrivent en tête, à quasi-égalité. Une plainte, quelle qu'elle soit, est donc un signal d'alerte à traiter en priorité.

---

## 🚀 Déployer, du clone au premier run

<details open>
<summary><b>Prérequis</b></summary>

- Un projet GCP avec la facturation activée (le dépôt utilise `telcopulse-dev`)
- `gcloud` CLI, Terraform `>= 1.5`, Python 3.11
- `customers.csv` (IBM Telco Customer Churn, Kaggle) et `plans.csv` dans `source_api/data/` (non versionnés)

Toute la configuration vient de **`config/pipeline.yaml`** : `project_id`, `region`, `landing_bucket` et les datasets. Pour utiliser un autre projet, modifiez ce fichier et les paramètres par défaut de `scripts/build_images.ps1`. Les commandes ci-dessous sont écrites pour PowerShell.

</details>

**1. Cloner et s'authentifier**

```powershell
git clone <url-du-depot> telcopulse
cd telcopulse
gcloud auth login
gcloud auth application-default login
gcloud config set project telcopulse-dev
```

**2. Créer le socle Terraform (APIs, registre Docker, secret vide)**

Le service Cloud Run ne peut démarrer que si l'image existe et que le secret a une version. On commence donc par le socle :

```powershell
cd terraform
terraform init
terraform apply `
  -target="google_project_service.apis" `
  -target="google_project_service.phase6_apis" `
  -target="google_artifact_registry_repository.telcopulse" `
  -target="google_secret_manager_secret.api_key"
```

**3. Ajouter la clé API dans Secret Manager (étape manuelle)**

Terraform crée le secret **sans valeur**, pour que la clé n'apparaisse jamais dans le code ni dans le `.tfstate`.

```powershell
$tmp = Join-Path $env:TEMP "telcopulse-key.txt"
[IO.File]::WriteAllText($tmp, "<votre-cle-api-longue-et-aleatoire>")
gcloud secrets versions add telcopulse-api-key --data-file="$tmp"
Remove-Item $tmp
```

**4. Construire et pousser les images Docker (`source-api`, `collect`, `dbt`, tag `v1`)**

```powershell
cd ..
.\scripts\build_images.ps1 -ProjectId telcopulse-dev -Region europe-west1 -Tag v1

cd transformation\dbt
pip install "dbt-bigquery>=1.8.0,<1.10.0"
dbt deps     # dbt_packages/ n'est pas versionné
gcloud builds submit . --tag europe-west1-docker.pkg.dev/telcopulse-dev/telcopulse/dbt:v1
cd ..\..
```

**5. Déployer toute l'infrastructure, sans Composer**

```powershell
cd terraform
terraform apply -var="enable_composer=false"
```

Cette commande crée le bucket, les 4 datasets, les comptes de service `sa-source-api`, `sa-collect`, `sa-dbt` et `sa-composer`, l'API et les deux jobs.

**6. Lancer un premier run à la main**

```powershell
gcloud run jobs execute telcopulse-collect --region europe-west1 --args="--date=2026-12-15" --wait
gcloud run jobs execute telcopulse-dbt --region europe-west1 --args="source,freshness" --wait
gcloud run jobs execute telcopulse-dbt --region europe-west1 --args="snapshot" --update-env-vars DBT_RUN_DATE=2026-12-15 --wait
gcloud run jobs execute telcopulse-dbt --region europe-west1 --args="build"    --update-env-vars DBT_RUN_DATE=2026-12-15 --wait
```

> 💡 **Pour avoir l'historique SCD2 et 2 semaines d'usage :** rejouez `collect` puis `snapshot` **jour par jour** depuis `2026-10-01`, en passant chaque fois `DBT_RUN_DATE`, puis lancez un `build` final.

**7. Activer Composer et lancer le DAG**

```powershell
terraform apply -var="enable_composer=true"    # environ 20 à 30 min ; envoie aussi le DAG et pipeline.yaml
terraform output airflow_uri

gcloud composer environments run telcopulse-composer --location europe-west1 dags unpause -- telcopulse_daily_pipeline
gcloud composer environments run telcopulse-composer --location europe-west1 dags trigger -- telcopulse_daily_pipeline
```

Le DAG tourne ensuite chaque jour à **02:00 (Africa/Casablanca)** : `collect → dbt_source_freshness → dbt_snapshot → dbt_build`, avec 2 tentatives par tâche et un seul run actif à la fois.

> 🔐 **Hygiène des secrets (vérifiée) :** `.gitignore` exclut `.env`, `terraform.tfvars`, `*.tfstate*`, `.terraform/`, `data/` et tous les `*.json`, sauf `collect/schemas/*.json`. **Aucun `.env`, aucune clé JSON et aucun `.tfstate` n'est suivi par Git.**

<details>
<summary><b>📁 Structure du dépôt</b></summary>

```text
telcopulse/
├── config/pipeline.yaml          # Source unique de configuration
├── source_api/                   # API FastAPI simulant l'opérateur (image source-api)
├── collect/                      # Ingestion API -> GCS -> BigQuery raw (image collect)
│   └── schemas/                  # Schémas BigQuery explicites
├── transformation/
│   ├── dbt/                      # curated, snapshots, marts, analyses, tests + Dockerfile
│   └── dags/telcopulse_dag.py    # DAG telcopulse_daily_pipeline
├── terraform/                    # Infrastructure GCP (IaC)
├── scripts/build_images.ps1      # Build et push des images source-api et collect
├── tests/test_api.py             # Tests de l'API source
└── notebooks/01_exploration.ipynb
```

</details>

---

## ⚖️ Les limites, honnêtement

- **Les données sont synthétiques.** Le dataset IBM Telco décrit des clients américains. Je l'utilise comme **proxy comportemental**, et la ville marocaine de chaque client est attribuée de façon déterministe. Les chiffres décrivent le simulateur, pas un vrai marché.
- **Le signal de churn est injecté par construction.** Dans le simulateur, l'usage des futurs churners baisse et leurs plaintes augmentent avant leur départ. Q1 et Q4 retrouvent donc un signal que j'ai moi-même programmé. Ils valident la chaîne technique et la logique SQL, pas un pouvoir prédictif réel.
- **Q3 est en partie un effet de construction.** Les changements d'offre ne sont tirés qu'avant la date de résiliation. Le résultat n'est donc pas une preuve causale.
- **Les montants en MAD reposent sur un taux fixe.** Les `Monthly Charges` (USD) sont multipliés par **×10**, puis rattachés à l'offre au prix le plus proche. Ce rattachement concentre beaucoup de clients sur `FIB_399`, ce qui pèse sur Q2.
- **Le DAG ne transmet pas encore la date à dbt.** dbt utilise `DBT_RUN_DATE`, sinon `vars.run_date` (`2026-12-15`). Prochaine étape : passer `DBT_RUN_DATE={{ ds }}` dans les *overrides* du DAG.
- **L'API source est publique** (`allUsers` en `run.invoker`) et n'est protégée que par la clé `X-API-Key`. C'est acceptable pour une démo, pas pour de vraies données.
- **Il n'y a ni monitoring, ni alerting, ni CI/CD.** Les déploiements sont manuels.

---

## 💸 Coûts Cloud & FinOps

| Service | Modèle de facturation | Coût au repos |
|---|---|---|
| Cloud Run (API, jobs `collect` et `dbt`) | Serverless, scale-to-zero | ~0 $ |
| BigQuery | Stockage et octets scannés, limités par le partitionnement et le clustering | ~0 $ |
| Cloud Storage | Stockage, avec suppression automatique après **90 jours** | ~0 $ |
| Artifact Registry / Secret Manager | Stockage | quelques centimes par mois |
| **Cloud Composer 3** | **Facturé à l'heure, même inactif** | **~0,35 à 0,50 $/h**, soit environ 8 à 12 $/jour |

Composer est le seul poste coûteux. Il est piloté par la variable `enable_composer` (désactivée par défaut). Pour **l'éteindre sans toucher aux données** :

```powershell
cd terraform
terraform apply -var="enable_composer=false"
```

Le bucket, les datasets, les jobs et les images restent en place, et le pipeline peut toujours tourner à la main avec `gcloud run jobs execute`.

---

## 📓 Journal : ce que j'ai appris

| Phase | Thème | Ce que j'en retiens |
|---|---|---|
| **1** | Cadrage et architecture lakehouse | Partir de la question business (« combien de MAD, et où ? ») avant les outils. Découper en couches `raw → curated → snapshots → marts`. Mettre toute la configuration dans un seul fichier, lu par Terraform, Python et Airflow. |
| **2** | API source simulée | Une source simulée n'est utile que si elle est **déterministe**, **paginée**, **authentifiée** et **imparfaite**. Ses changements d'offre et ses dates de churn sont conçus pour produire un vrai historique SCD2. |
| **3** | Ingestion idempotente | Retries avec backoff, schémas explicites plutôt qu'autodétection, archive NDJSON brute, et `WRITE_TRUNCATE` sur la partition du jour. Un job prend une **date en argument**, jamais « aujourd'hui ». |
| **4** | Curated et SCD Type 2 | Un snapshot ne capture que l'état qu'on lui montre : pour avoir de l'historique, il faut le lancer **à chaque date**. |
| **5** | Modélisation dimensionnelle et tests | Fait partitionné et clusterisé, jointure point-in-time sur la SCD2. Les tests dbt ont attrapé de vrais bugs. Q3 montre concrètement ce que la SCD2 apporte. |
| **6** | Terraform et moindre privilège | Un compte de service par charge de travail, des droits donnés **au niveau de la ressource**, et un secret créé vide puis rempli à la main pour que la clé n'apparaisse jamais dans le state. |
| **7** | Orchestration découplée | dbt dans Composer provoquait des conflits PyPI, d'où un Cloud Run Job dédié déclenché par `CloudRunExecuteJobOperator`. Passer des *overrides* exige **`roles/run.developer`** : `run.invoker` ne suffit pas. |
| **8** | FinOps et documentation | J'ai repéré le seul poste coûteux au repos et je l'ai rendu jetable avec `enable_composer`. J'ai aussi documenté honnêtement les limites : sur des données synthétiques, le projet reste une démonstration technique, pas une étude de marché. |

---

<div align="center">

**TelcoPulse** · Projet Data Engineering · Google Cloud · dbt · Airflow · Terraform

</div>
