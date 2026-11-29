import sys
from datetime import date
from pathlib import Path

import pandas as pd
import pytest

# Permet d'importer generator.py et complaint_templates.py depuis la racine du projet
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "ingestion"))

from generator import CUSTOMERS_PATH, DIRTY_RATE, SIM_START, generate_day, load_profiles


@pytest.fixture(scope="module")
def profiles():
    """Charge les profils clients une seule fois pour tous les tests."""
    return load_profiles(CUSTOMERS_PATH)


@pytest.fixture
def generated_day(tmp_path, profiles):
    """Génère les fichiers CDR et tickets pour le premier jour de simulation."""
    test_day = SIM_START  # 2026-10-01 : tous les clients sont encore actifs
    generate_day(profiles, test_day, tmp_path)

    df_cdr = pd.read_csv(tmp_path / f"cdr_{test_day.isoformat()}.csv")
    df_tickets = pd.read_csv(tmp_path / f"tickets_{test_day.isoformat()}.csv")
    return profiles, df_cdr, df_tickets


# ---------------------------------------------------------
# TEST 1 : Vérifier les colonnes exactes des deux fichiers
# ---------------------------------------------------------
def test_output_columns(generated_day):
    _, df_cdr, df_tickets = generated_day

    expected_cdr_cols = [
        "cdr_id",
        "customer_id",
        "usage_date",
        "city",
        "voice_minutes",
        "sms_count",
        "data_mb",
        "recharge_mad",
    ]
    expected_tickets_cols = [
        "ticket_id",
        "customer_id",
        "created_at",
        "channel",
        "language",
        "category",
        "text",
    ]

    assert list(df_cdr.columns) == expected_cdr_cols
    assert list(df_tickets.columns) == expected_tickets_cols


# ---------------------------------------------------------
# TEST 2 : Aucun customer_id inconnu (hors nulls sales volontaires)
# ---------------------------------------------------------
def test_no_unknown_customer_ids(generated_day):
    profiles, df_cdr, df_tickets = generated_day
    valid_ids = set(profiles["customer_id"])

    # On exclut les NaN injectés volontairement par inject_dirty_*
    cdr_ids = set(df_cdr["customer_id"].dropna())
    ticket_ids = set(df_tickets["customer_id"].dropna())

    assert cdr_ids.issubset(valid_ids), f"IDs inconnus dans CDR : {cdr_ids - valid_ids}"
    assert ticket_ids.issubset(valid_ids), f"IDs inconnus dans Tickets : {ticket_ids - valid_ids}"


# ---------------------------------------------------------
# TEST 3 : Vérifier le nombre de lignes attendu
# ---------------------------------------------------------
def test_expected_row_counts(generated_day):
    profiles, df_cdr, df_tickets = generated_day
    n_active = len(profiles)

    # À SIM_START (avant CHURN_MIN_OFFSET = 35j), tous les clients sont actifs
    # + 1/3 de DIRTY_RATE ajoutés en doublons dans inject_dirty_cdr
    expected_dups = max(1, round(n_active * DIRTY_RATE / 3))
    assert len(df_cdr) == n_active + expected_dups

    # Tickets : ~3,5 % des 7 043 clients (~245 tickets/jour), on vérifie une plage réaliste
    assert 150 <= len(df_tickets) <= 500