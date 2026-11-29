# TelcoPulse

Pipeline de data engineering pour un opérateur télécom marocain fictif : ingestion de données clients, d'usage quotidien (CDR) et de plaintes, transformation avec dbt sur BigQuery, puis prédiction du churn.

Stack : Python, Google Cloud Storage, BigQuery, dbt.

## Installation

```powershell
python -m venv .venv
.\.venv\Scripts\activate
pip install -r requirements.txt
python -m ipykernel install --user --name telcopulse --display-name "telcopulse (.venv)"
```

Copier `.env.example` vers `.env` et renseigner `GCP_PROJECT`, `GCP_REGION` et `RAW_BUCKET`.

## Données

Le dossier `data/` n'est pas versionné. Trois sources sont reliées par le même `customer_id`.

| Source | Fichier | Origine |
|---|---|---|
| Clients | `data/sample/customers.csv` | IBM Telco Customer Churn (Kaggle) |
| Usage quotidien | `data/raw/cdr_YYYY-MM-DD.csv` | Généré |
| Plaintes | `data/raw/tickets_YYYY-MM-DD.csv` | Généré |

### 1. Base clients

Télécharger **Telco Customer Churn (IBM)** sur Kaggle et l'enregistrer sous `data/sample/customers.csv`. La version utilisée est la version IBM complète, avec 33 colonnes (`CustomerID`, `Churn Label`, `Churn Value`, `CLTV`…).

### 2. Générer l'usage et les plaintes

```powershell
# un seul jour
python ingestion/generator.py --date 2026-10-01

# toute la fenêtre de simulation
python ingestion/generator.py --start 2026-10-01 --end 2026-12-31
```

Les fichiers sont écrits dans `data/raw/` (modifiable avec `--out`). Le générateur est déterministe : la même date produit toujours les mêmes fichiers.

**`cdr_YYYY-MM-DD.csv`** : une ligne par client actif et par jour.

| Colonne | Description |
|---|---|
| `cdr_id` | Identifiant de la ligne |
| `customer_id` | Clé vers `customers.csv` |
| `usage_date` | Date d'usage |
| `city` | Casablanca, Rabat, Fès, Marrakech, Tanger ou Agadir (fixe par client) |
| `voice_minutes` | Minutes d'appel |
| `sms_count` | Nombre de SMS |
| `data_mb` | Data consommée en Mo |
| `recharge_mad` | Montant rechargé en MAD (0 si aucune recharge) |

**`tickets_YYYY-MM-DD.csv`** : environ 150 à 300 plaintes par jour.

| Colonne | Description |
|---|---|
| `ticket_id` | Identifiant du ticket |
| `customer_id` | Clé vers `customers.csv` |
| `created_at` | Date et heure de la plainte |
| `channel` | `app`, `call_center`, `agence`, `whatsapp`, `email`, `reseaux_sociaux` |
| `language` | `darija`, `fr` ou `ar` |
| `category` | `reseau`, `facture`, `recharge`, `internet_lent`, `service_client` |
| `text` | Texte de la plainte |

Les textes sont tirés parmi 77 phrases modèles en darija (écriture latine et arabe), français et arabe standard, définies dans `ingestion/complaint_templates.py`.

### Comportement simulé

- **Churn** : chaque client avec `Churn Label = Yes` quitte l'opérateur à une date fixe, entre 35 et 90 jours après le 1er octobre 2026. Pendant les 6 semaines qui précèdent, son usage baisse jusqu'à 25 % de son niveau normal, ses jours sans activité deviennent plus fréquents et sa probabilité de plainte passe de 3,5 % à 15 % par jour. Après son départ, il n'apparaît plus dans les fichiers.
- **Profil d'usage** : il dépend des services du client. Un client sans ligne téléphonique n'a ni minutes ni SMS, et un client fibre consomme plus de data qu'un client DSL. Le week-end est un peu plus chargé.
- **Données sales** : environ 1,5 % des lignes sont volontairement corrompues pour être détectées par les tests dbt.
  - CDR : doublons, valeurs nulles (`customer_id`, `city`, `voice_minutes`, `data_mb`) et montants négatifs.
  - Tickets : doublons et valeurs nulles (`customer_id`, `text`, `channel`).

## Hypothèses et limites

- La base clients IBM décrit des clients **californiens**, avec des montants en dollars. Elle sert de proxy comportemental : contrat, ancienneté, services et facturation ne dépendent pas du pays.
- La géographie américaine (`Country`, `State`, `City`, `Zip Code`, `Lat Long`, `Latitude`, `Longitude`) est remplacée par une ville marocaine attribuée à chaque client. Ces colonnes sont exclues en staging.
- Les montants de facturation (`Monthly Charges`, `Total Charges`) sont convertis au taux fixe de **1 USD = 10 MAD**. C'est une hypothèse, pas un taux réel.
- Le signal de churn dans les CDR et les plaintes est construit par le générateur. Les performances du modèle mesurent donc sa capacité à retrouver ce signal, pas un comportement réel.

## Observations sur la base clients

Détail dans `notebooks/01_exploration.ipynb`.

- 7 043 clients, `CustomerID` unique.
- Taux de churn : **26,5 %**.
- `Total Charges` est lu comme du texte : 11 valeurs sont des chaînes vides, toutes pour des clients avec `Tenure Months = 0` (pas encore facturés). À convertir en numérique et remplacer par 0 en staging.
- `Churn Reason` n'est renseigné que pour les clients partis (5 174 valeurs vides, ce qui est normal).
- Le churn varie fortement selon le profil :

| Critère | Taux de churn |
|---|---|
| Contrat mensuel / 1 an / 2 ans | 42,7 % / 11,3 % / 2,8 % |
| Fibre / DSL / sans internet | 41,9 % / 19,0 % / 7,4 % |
| Paiement par chèque électronique | 45,3 % (15 à 19 % pour les autres modes) |
| Senior / non senior | 41,7 % / 23,6 % |

- **Fuites de cible** : `Churn Score`, `Churn Reason`, `Churn Value` et `CLTV` sont dérivées du churn et doivent être exclues des features du modèle.

## Tests

```powershell
python -m pytest tests
```

Les tests vérifient les colonnes produites par le générateur, l'absence de `customer_id` inconnus et le nombre de lignes attendu.

## Structure

```
data/sample/     base clients (non versionnée)
data/raw/        fichiers générés (non versionnés)
dbt/             modèles dbt
infra/           ressources GCP
ingestion/       générateur et phrases modèles
notebooks/       exploration
scripts/         scripts utilitaires
tests/           tests du générateur
```
