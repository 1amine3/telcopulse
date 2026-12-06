"""API FastAPI simulant le système d'information d'un opérateur télécom marocain."""
from __future__ import annotations

import hashlib
import math
import os
import random
from datetime import date, datetime, time, timedelta, timezone
from functools import lru_cache
from pathlib import Path
from typing import Any

import pandas as pd
from dotenv import load_dotenv
from fastapi import Depends, FastAPI, Header, HTTPException, Query
from source_api.complaint_templates import CITY_NAMES, TEMPLATES


ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = Path(__file__).resolve().parent / "data"
load_dotenv(ROOT / ".env")

API_KEY = os.getenv("API_KEY", "dev-secret-key")
SIMULATION_START = date(2026, 10, 1)
CITIES = list(CITY_NAMES.keys())
CHANNELS = ["app", "call_center", "whatsapp", "agency", "web", "ussd"]
CATEGORIES = list(TEMPLATES.keys())  # ["reseau", "facture", "recharge", "internet_lent", "service_client"]
DIRTY_RATE = 0.015  # 1.5% d'anomalies volontaires pour les tests dbt (Phase 4 & 5)

app = FastAPI(
    title="TelcoPulse Operator Source API",
    description="API déterministe simulant les données clients, offres, CDR et tickets.",
    version="1.0.0",
)


# Sécurité & Utilitaires déterministes

def verify_api_key(x_api_key: str = Header(..., alias="X-API-Key")) -> str:
    if x_api_key != API_KEY:
        raise HTTPException(status_code=401, detail="Invalid or missing X-API-Key")
    return x_api_key

def seeded_rng(*parts: Any) -> random.Random:
    """Crée un générateur aléatoire 100% déterministe à partir des arguments."""
    raw = "|".join(str(p) for p in parts).encode("utf-8")
    digest = hashlib.sha256(raw).hexdigest()
    return random.Random(int(digest[:16], 16))

def paginate(items: list[dict[str, Any]], page: int, page_size: int) -> dict[str, Any]:
    total = len(items)
    start = (page - 1) * page_size
    end = start + page_size
    slice_items = items[start:end]
    return {
        "page": page,
        "page_size": page_size,
        "total": total,
        "has_next": end < total,
        "items": slice_items,
    }

# Chargement initial en mémoire (Customers & Plans)

@lru_cache(maxsize=1)
def load_plans() -> list[dict[str, Any]]:
    df = pd.read_csv(DATA_DIR / "plans.csv")
    return df.to_dict(orient="records")


@lru_cache(maxsize=1)
def load_base_customers() -> list[dict[str, Any]]:
    df = pd.read_csv(DATA_DIR / "customers.csv")
    plans = sorted(load_plans(), key=lambda p: p["monthly_price_mad"])
    base_profiles: list[dict[str, Any]] = []

    for row in df.to_dict(orient="records"):
        cid = str(row["CustomerID"])
        rng = seeded_rng("init", cid)

        # Attribution d'une ville marocaine stable
        city = rng.choice(CITIES)

        # Attribution d'un forfait initial selon Monthly Charges (converti en MAD ~ x10)
        monthly_mad = float(row["Monthly Charges"]) * 10.0
        initial_plan = min(plans, key=lambda p: abs(p["monthly_price_mad"] - monthly_mad))

        # Date de résiliation déterministe sur 60 jours pour les clients Churn = Yes
        is_churner = str(row.get("Churn Label", "No")).strip().lower() == "yes"
        churn_date: date | None = None
        if is_churner:
            offset_days = rng.randint(15, 75)
            churn_date = SIMULATION_START + timedelta(days=offset_days)

        # Éventuel changement d'offre unique dans la fenêtre de simulation (pour le SCD2)
        will_change_plan = rng.random() < 0.35
        plan_change_date: date | None = None
        new_plan = initial_plan
        if will_change_plan:
            change_offset = rng.randint(5, 85)
            candidate_date = SIMULATION_START + timedelta(days=change_offset)
            if churn_date is None or candidate_date < churn_date:
                plan_change_date = candidate_date
                other_plans = [p for p in plans if p["plan_code"] != initial_plan["plan_code"]]
                new_plan = rng.choice(other_plans)

        base_profiles.append(
            {
                "customer_id": cid,
                "gender": row.get("Gender"),
                "senior_citizen": str(row.get("Senior Citizen", "No")).lower() == "yes",
                "tenure_months": int(row.get("Tenure Months", 0)),
                "contract": row.get("Contract", "Month-to-month"),
                "payment_method": row.get("Payment Method", "Electronic check"),
                "city": city,
                "initial_plan": initial_plan,
                "plan_change_date": plan_change_date,
                "new_plan": new_plan,
                "is_churner": is_churner,
                "churn_date": churn_date,
            }
        )

    return base_profiles

def compute_customer_state(profile: dict[str, Any], as_of: date) -> dict[str, Any]:
    """Calcule l'état exact d'un client à une date `as_of` donnée."""
    current_plan = profile["initial_plan"]
    last_changed = SIMULATION_START

    # 1. Changement d'offre survenu avant ou à la date `as_of`
    if profile["plan_change_date"] and as_of >= profile["plan_change_date"]:
        current_plan = profile["new_plan"]
        last_changed = profile["plan_change_date"]

    # 2. Résiliation survenue avant ou à la date `as_of`
    status = "active"
    if profile["churn_date"] and as_of >= profile["churn_date"]:
        status = "churned"
        last_changed = max(last_changed, profile["churn_date"])

    return {
        "customer_id": profile["customer_id"],
        "city": profile["city"],
        "gender": profile["gender"],
        "senior_citizen": profile["senior_citizen"],
        "tenure_months": profile["tenure_months"],
        "contract": profile["contract"],
        "payment_method": profile["payment_method"],
        "plan_code": current_plan["plan_code"],
        "monthly_price_mad": float(current_plan["monthly_price_mad"]),
        "status": status,
        "last_changed_at": datetime.combine(last_changed, time(0, 0), tzinfo=timezone.utc).isoformat(),
    }

# Endpoints REST (avec pagination et authentification)

@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/plans", dependencies=[Depends(verify_api_key)])
def get_plans(
    page: int = Query(1, ge=1),
    page_size: int = Query(100, ge=1, le=1000),
) -> dict[str, Any]:
    return paginate(load_plans(), page, page_size)


@app.get("/customers", dependencies=[Depends(verify_api_key)])
def get_customers(
    as_of: date = Query(..., description="Date d'observation (YYYY-MM-DD)"),
    page: int = Query(1, ge=1),
    page_size: int = Query(500, ge=1, le=2000),
) -> dict[str, Any]:
    profiles = load_base_customers()
    states = [compute_customer_state(p, as_of) for p in profiles]
    return paginate(states, page, page_size)


@app.get("/usage", dependencies=[Depends(verify_api_key)])
def get_usage(
    target_date: date = Query(..., alias="date", description="Date d'usage (YYYY-MM-DD)"),
    page: int = Query(1, ge=1),
    page_size: int = Query(500, ge=1, le=2000),
) -> dict[str, Any]:
    profiles = load_base_customers()
    records: list[dict[str, Any]] = []

    for profile in profiles:
        # Un client déjà résilié n'émet plus de trafic
        if profile["churn_date"] and target_date >= profile["churn_date"]:
            continue

        state = compute_customer_state(profile, target_date)
        rng = seeded_rng("usage", target_date.isoformat(), profile["customer_id"])

        # Facteur de déclin progressif dans les 21 jours précédant le churn
        decline_factor = 1.0
        if profile["churn_date"]:
            days_before_churn = (profile["churn_date"] - target_date).days
            if 0 < days_before_churn <= 21:
                decline_factor = max(0.25, days_before_churn / 21.0)

        voice_minutes = round(rng.uniform(2.0, 45.0) * decline_factor, 2)
        sms_count = int(rng.randint(0, 15) * decline_factor)
        data_mb = round(rng.uniform(50.0, 1800.0) * decline_factor, 2)
        recharge_mad = round(rng.choice([0.0, 0.0, 10.0, 20.0, 50.0]) * decline_factor, 2)

        # Injection contrôlée de 1.5% d'anomalies pour les gardes dbt (Phase 4)
        if rng.random() < DIRTY_RATE:
            if rng.random() < 0.5:
                recharge_mad = -15.0  # Montant négatif à filtrer dans curated
            else:
                data_mb = -100.0

        records.append(
            {
                "cdr_id": f"CDR-{target_date.strftime('%Y%m%d')}-{profile['customer_id']}",
                "customer_id": profile["customer_id"],
                "usage_date": target_date.isoformat(),
                "city": state["city"],
                "voice_minutes": voice_minutes,
                "sms_count": sms_count,
                "data_mb": data_mb,
                "recharge_mad": recharge_mad,
            }
        )

    return paginate(records, page, page_size)


@app.get("/tickets", dependencies=[Depends(verify_api_key)])
def get_tickets(
    target_date: date = Query(..., alias="date", description="Date des tickets (YYYY-MM-DD)"),
    page: int = Query(1, ge=1),
    page_size: int = Query(500, ge=1, le=2000),
) -> dict[str, Any]:
    profiles = load_base_customers()
    records: list[dict[str, Any]] = []

    for profile in profiles:
        if profile["churn_date"] and target_date >= profile["churn_date"]:
            continue

        state = compute_customer_state(profile, target_date)
        rng = seeded_rng("ticket", target_date.isoformat(), profile["customer_id"])

        # Probabilité de plainte plus élevée avant le churn (18% vs 3%)
        complaint_prob = 0.03
        if profile["churn_date"]:
            days_before_churn = (profile["churn_date"] - target_date).days
            if 0 < days_before_churn <= 21:
                complaint_prob = 0.18

        if rng.random() >= complaint_prob:
            continue

        lang = rng.choice(["fr", "darija", "ar"])
        category = rng.choice(CATEGORIES)
        channel = rng.choice(CHANNELS)

        raw_text = rng.choice(TEMPLATES[category][lang])
        localized_city = CITY_NAMES.get(state["city"], {}).get(lang, state["city"])
        montant = rng.choice([10, 20, 50, 100, 200])
        jours = rng.randint(2, 7)
        text = raw_text.format(ville=localized_city, montant=montant, jours=jours)

        created_dt = datetime.combine(
            target_date,
            time(rng.randint(8, 21), rng.randint(0, 59), rng.randint(0, 59)),
            tzinfo=timezone.utc,
        )

        records.append(
            {
                "ticket_id": f"TKT-{target_date.strftime('%Y%m%d')}-{profile['customer_id']}",
                "customer_id": profile["customer_id"],
                "created_at": created_dt.isoformat(),
                "channel": channel,
                "language": lang,
                "category": category,
                "text": text,
            }
        )

    return paginate(records, page, page_size)

    