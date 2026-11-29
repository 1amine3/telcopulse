"""Générateur quotidien de CDR et de tickets de plaintes pour TelcoPulse.

Pour une date donnée, produit :
    cdr_YYYY-MM-DD.csv      une ligne par client actif (usage du jour)
    tickets_YYYY-MM-DD.csv  quelques centaines de plaintes

Hypothèses (à reprendre dans le README) :
- La base clients (IBM Telco, USA) sert de proxy comportemental. Chaque client
  reçoit une ville marocaine fixe ; les montants générés sont en MAD.
- Chaque churner (Churn Label = Yes) quitte l'opérateur à une date fixe
  comprise dans la fenêtre de simulation. Pendant les CHURN_RAMP_DAYS jours qui
  précèdent, son usage baisse et ses plaintes augmentent ; après son départ il
  n'apparaît plus dans les fichiers.
- Environ DIRTY_RATE des lignes sont volontairement sales (doublons, nulls,
  montants négatifs) pour être attrapées par les tests dbt.

Le résultat est déterministe : même date + même seed => mêmes fichiers.

Usage :
    python ingestion/generator.py --date 2026-10-01
    python ingestion/generator.py --start 2026-10-01 --end 2026-12-31
"""

from __future__ import annotations

import argparse
import hashlib
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

from complaint_templates import CITY_NAMES, TEMPLATES

ROOT = Path(__file__).resolve().parents[1]
CUSTOMERS_PATH = ROOT / "data" / "sample" / "customers.csv"
DEFAULT_OUT_DIR = ROOT / "data" / "raw"

SEED = 42
SIM_START = date(2026, 10, 1)       # début de la fenêtre de simulation
CHURN_MIN_OFFSET = 35               # un churner part au plus tôt à SIM_START + 35 j
CHURN_MAX_OFFSET = 90               # ... et au plus tard à SIM_START + 90 j
CHURN_RAMP_DAYS = 42                # durée du déclin avant le départ (6 semaines)
DIRTY_RATE = 0.015                  # 1,5 % de lignes sales

CITIES = list(CITY_NAMES)
CITY_WEIGHTS = [0.35, 0.15, 0.12, 0.13, 0.13, 0.12]
RECHARGE_AMOUNTS = np.array([10, 20, 30, 50, 100, 200])
RECHARGE_WEIGHTS = np.array([0.20, 0.30, 0.10, 0.25, 0.10, 0.05])
CHANNELS = ["app", "call_center", "agence", "whatsapp", "email", "reseaux_sociaux"]
CHANNEL_WEIGHTS = [0.30, 0.30, 0.10, 0.15, 0.05, 0.10]
LANGUAGES = ["darija", "fr", "ar"]
LANGUAGE_WEIGHTS = [0.50, 0.30, 0.20]
CATEGORIES = list(TEMPLATES)
CATEGORY_WEIGHTS_STABLE = [0.25, 0.15, 0.20, 0.25, 0.15]
CATEGORY_WEIGHTS_CHURNER = [0.25, 0.25, 0.10, 0.15, 0.25]

BASE_TICKET_PROB = 0.035            # probabilité quotidienne de plainte d'un client stable
CHURNER_TICKET_PROB_MAX = 0.15      # probabilité juste avant le départ


def stable_hash(text: str, salt: str = "") -> int:
    return int(hashlib.md5(f"{salt}{text}".encode()).hexdigest()[:12], 16)


def load_profiles(path: Path = CUSTOMERS_PATH) -> pd.DataFrame:
    """Profil fixe de chaque client : ville, niveaux d'usage, date de départ."""
    raw = pd.read_csv(path)
    df = raw[["CustomerID", "Phone Service", "Internet Service", "Monthly Charges", "Churn Label"]].copy()
    df = df.rename(columns={"CustomerID": "customer_id"}).sort_values("customer_id").reset_index(drop=True)

    rng = np.random.default_rng(SEED)
    n = len(df)
    df["city"] = rng.choice(CITIES, size=n, p=CITY_WEIGHTS)

    has_phone = (df["Phone Service"] == "Yes").to_numpy()
    internet = df["Internet Service"].to_numpy()
    data_level = np.select([internet == "Fiber optic", internet == "DSL"], [2500.0, 1200.0], default=80.0)

    df["base_voice"] = np.where(has_phone, rng.lognormal(np.log(45), 0.5, n), 0.0)
    df["base_sms"] = np.where(has_phone, rng.lognormal(np.log(8), 0.6, n), 0.0)
    df["base_data"] = data_level * rng.lognormal(0, 0.4, n)
    # Plus la facture est élevée, plus le client recharge souvent.
    df["recharge_prob"] = np.clip(df["Monthly Charges"] / 600, 0.03, 0.25)

    is_churner = (df["Churn Label"] == "Yes").to_numpy()
    offsets = np.array([
        CHURN_MIN_OFFSET + stable_hash(cid, "churn") % (CHURN_MAX_OFFSET - CHURN_MIN_OFFSET + 1)
        for cid in df["customer_id"]
    ])
    churn_dates = pd.to_datetime(SIM_START) + pd.to_timedelta(offsets, unit="D")
    df["churn_date"] = pd.Series(churn_dates).where(is_churner)
    df["is_churner"] = is_churner
    return df


def churn_decline(profiles: pd.DataFrame, day: date) -> tuple[np.ndarray, np.ndarray]:
    """Renvoie (clients encore actifs, avancement 0→1 du déclin avant le départ)."""
    days_left = (profiles["churn_date"] - pd.Timestamp(day)).dt.days.to_numpy()
    churner = profiles["is_churner"].to_numpy()
    active = ~churner | (days_left > 0)
    progress = np.where(churner, np.clip(1 - days_left / CHURN_RAMP_DAYS, 0, 1), 0.0)
    return active, np.nan_to_num(progress)


def make_cdr(profiles: pd.DataFrame, day: date, rng: np.random.Generator) -> pd.DataFrame:
    active, progress = churn_decline(profiles, day)
    p = profiles[active].reset_index(drop=True)
    prog = progress[active]
    n = len(p)

    # Usage multiplié par 1.0 (normal) jusqu'à 0.25 (veille du départ).
    usage_factor = 1 - 0.75 * prog
    weekend = 1.15 if day.weekday() >= 5 else 1.0
    # Les jours sans aucune activité deviennent plus fréquents avant le départ.
    silent = rng.random(n) < (0.03 + 0.35 * prog)

    voice = rng.gamma(2.0, p["base_voice"] / 2.0) * usage_factor * weekend
    sms = rng.poisson(p["base_sms"] * usage_factor)
    data = rng.gamma(2.0, p["base_data"] / 2.0) * usage_factor * weekend
    recharges = rng.random(n) < p["recharge_prob"] * usage_factor
    amount = np.where(recharges, rng.choice(RECHARGE_AMOUNTS, n, p=RECHARGE_WEIGHTS), 0)

    cdr = pd.DataFrame({
        "cdr_id": [f"CDR-{day:%Y%m%d}-{i:05d}" for i in range(n)],
        "customer_id": p["customer_id"],
        "usage_date": day.isoformat(),
        "city": p["city"],
        "voice_minutes": np.where(silent, 0, voice).round(2),
        "sms_count": np.where(silent, 0, sms),
        "data_mb": np.where(silent, 0, data).round(2),
        "recharge_mad": np.where(silent, 0, amount).astype(float),
    })
    return inject_dirty_cdr(cdr, rng)


def inject_dirty_cdr(cdr: pd.DataFrame, rng: np.random.Generator) -> pd.DataFrame:
    """~DIRTY_RATE de lignes sales, réparties en trois types à parts égales."""
    n_each = max(1, round(len(cdr) * DIRTY_RATE / 3))
    cdr = cdr.copy()
    idx = rng.choice(len(cdr), size=2 * n_each, replace=False)
    null_idx, neg_idx = idx[:n_each], idx[n_each:]

    null_cols = rng.choice(["customer_id", "voice_minutes", "data_mb", "city"], size=n_each)
    for i, col in zip(null_idx, null_cols):
        cdr.loc[i, col] = None

    neg_cols = rng.choice(["recharge_mad", "data_mb", "voice_minutes"], size=n_each)
    for i, col in zip(neg_idx, neg_cols):
        value = cdr.loc[i, col]
        cdr.loc[i, col] = -abs(value) if pd.notna(value) and value != 0 else -float(rng.choice(RECHARGE_AMOUNTS))

    dups = cdr.sample(n=n_each, random_state=rng.integers(1 << 31))
    return pd.concat([cdr, dups]).sample(frac=1, random_state=rng.integers(1 << 31)).reset_index(drop=True)


def fill_template(template: str, lang: str, city: str, rng: np.random.Generator) -> str:
    return template.format(
        ville=CITY_NAMES[city][lang],
        montant=int(rng.choice(RECHARGE_AMOUNTS)),
        jours=int(rng.integers(2, 8)),
    )


def make_tickets(profiles: pd.DataFrame, day: date, rng: np.random.Generator) -> pd.DataFrame:
    active, progress = churn_decline(profiles, day)
    prob = BASE_TICKET_PROB + (CHURNER_TICKET_PROB_MAX - BASE_TICKET_PROB) * progress
    complains = active & (rng.random(len(profiles)) < prob)
    p = profiles[complains].reset_index(drop=True)
    churner_soon = progress[complains] > 0

    rows = []
    for i, row in p.iterrows():
        weights = CATEGORY_WEIGHTS_CHURNER if churner_soon[i] else CATEGORY_WEIGHTS_STABLE
        category = rng.choice(CATEGORIES, p=weights)
        lang = rng.choice(LANGUAGES, p=LANGUAGE_WEIGHTS)
        template = rng.choice(TEMPLATES[category][lang])
        seconds = int(rng.integers(7 * 3600, 23 * 3600))
        rows.append({
            "ticket_id": f"TCK-{day:%Y%m%d}-{i:04d}",
            "customer_id": row["customer_id"],
            "created_at": f"{day.isoformat()} {seconds // 3600:02d}:{seconds // 60 % 60:02d}:{seconds % 60:02d}",
            "channel": rng.choice(CHANNELS, p=CHANNEL_WEIGHTS),
            "language": lang,
            "category": category,
            "text": fill_template(template, lang, row["city"], rng),
        })

    tickets = pd.DataFrame(rows, columns=["ticket_id", "customer_id", "created_at", "channel", "language", "category", "text"])
    return inject_dirty_tickets(tickets, rng)


def inject_dirty_tickets(tickets: pd.DataFrame, rng: np.random.Generator) -> pd.DataFrame:
    """Doublons et valeurs nulles (pas de montant dans les tickets)."""
    if tickets.empty:
        return tickets
    n_each = max(1, round(len(tickets) * DIRTY_RATE / 2))
    tickets = tickets.copy()
    null_idx = rng.choice(len(tickets), size=n_each, replace=False)
    null_cols = rng.choice(["customer_id", "text", "channel"], size=n_each)
    for i, col in zip(null_idx, null_cols):
        tickets.loc[i, col] = None
    dups = tickets.sample(n=n_each, random_state=rng.integers(1 << 31))
    return pd.concat([tickets, dups]).sample(frac=1, random_state=rng.integers(1 << 31)).reset_index(drop=True)


def generate_day(profiles: pd.DataFrame, day: date, out_dir: Path) -> tuple[int, int]:
    rng = np.random.default_rng([SEED, day.toordinal()])
    cdr = make_cdr(profiles, day, rng)
    tickets = make_tickets(profiles, day, rng)
    out_dir.mkdir(parents=True, exist_ok=True)
    cdr.to_csv(out_dir / f"cdr_{day.isoformat()}.csv", index=False)
    tickets.to_csv(out_dir / f"tickets_{day.isoformat()}.csv", index=False, encoding="utf-8")
    return len(cdr), len(tickets)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Génère les CDR et tickets TelcoPulse.")
    parser.add_argument("--date", type=date.fromisoformat, help="un seul jour (YYYY-MM-DD)")
    parser.add_argument("--start", type=date.fromisoformat, help="premier jour d'une plage")
    parser.add_argument("--end", type=date.fromisoformat, help="dernier jour d'une plage (inclus)")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT_DIR, help="dossier de sortie")
    args = parser.parse_args()
    if bool(args.date) == bool(args.start or args.end):
        parser.error("donne soit --date, soit --start et --end")
    if args.start and not args.end or args.end and not args.start:
        parser.error("--start et --end vont ensemble")
    return args


def main() -> None:
    args = parse_args()
    days = [args.date] if args.date else [
        args.start + timedelta(days=i) for i in range((args.end - args.start).days + 1)
    ]
    profiles = load_profiles()
    for day in days:
        n_cdr, n_tickets = generate_day(profiles, day, args.out)
        print(f"{day}  cdr={n_cdr:>5}  tickets={n_tickets:>4}  -> {args.out}")


if __name__ == "__main__":
    main()
