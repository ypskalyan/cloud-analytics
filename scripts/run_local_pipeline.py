"""
Local Pipeline Simulation
--------------------------
Runs the complete analytics pipeline locally without any AWS services.
Generates synthetic data, runs the Spark-equivalent transformations using
pandas (since pyspark requires a JVM install for local dev), trains the
anomaly detection model, runs inference, and starts the dashboard API.

Usage:
    python scripts/run_local_pipeline.py
    python scripts/run_local_pipeline.py --records 5000 --anomaly-rate 0.08
"""

import argparse
import json
import logging
import os
import sys
import uuid
import tempfile
import shutil
from datetime import datetime, timezone, timedelta
from pathlib import Path

import numpy as np
import pandas as pd
from faker import Faker

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger(__name__)
fake = Faker()

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))


# ── Step 1: Generate synthetic raw event data ─────────────────────────────

def generate_raw_events(n_records: int, anomaly_rate: float) -> list[dict]:
    logger.info(f"Generating {n_records:,} synthetic events (anomaly rate: {anomaly_rate:.0%})")
    event_types = ["pageview", "transaction", "api_call", "error", "login"]
    source_ids  = [f"source-{i:02d}" for i in range(1, 11)]

    records = []
    now = datetime.now(timezone.utc)

    for i in range(n_records):
        is_anomaly = np.random.random() < anomaly_rate
        base_value = np.random.lognormal(mean=6.0, sigma=0.8)
        value = base_value * np.random.uniform(8, 15) if is_anomaly else base_value

        ts = now - timedelta(
            hours=np.random.uniform(0, 72),
            minutes=np.random.uniform(0, 60),
        )

        records.append({
            "record_id":  str(uuid.uuid4()),
            "event_type": np.random.choice(event_types),
            "timestamp":  ts.isoformat(),
            "value":      round(float(value), 4),
            "source_id":  np.random.choice(source_ids),
            "ingested_at": now.isoformat(),
            "status":     "raw",
            "_is_anomaly": is_anomaly,   # ground truth, not in production data
        })

    logger.info(f"Generated {n_records:,} records "
                f"({sum(1 for r in records if r['_is_anomaly'])} anomalies)")
    return records


# ── Step 2: Simulate Lambda ingestion validation ──────────────────────────

def simulate_ingestion(records: list[dict]) -> pd.DataFrame:
    logger.info("Simulating Lambda ingestion validation...")
    valid, invalid = [], []
    required = {"record_id", "event_type", "timestamp", "value", "source_id"}

    for rec in records:
        if required.issubset(rec.keys()) and rec["value"] >= 0:
            valid.append({k: v for k, v in rec.items() if not k.startswith("_")})
        else:
            invalid.append(rec)

    logger.info(f"Ingestion: {len(valid):,} valid, {len(invalid)} rejected")
    return pd.DataFrame(valid)


# ── Step 3: Simulate Spark transformation (pandas locally) ────────────────

def simulate_spark_transforms(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    logger.info("Simulating Spark transformations (pandas mode)...")

    df = df.copy()
    df["ts"]   = pd.to_datetime(df["timestamp"], utc=True, errors="coerce")
    df["date"] = df["ts"].dt.date
    df["hour"] = df["ts"].dt.hour
    df = df.dropna(subset=["ts", "value"]).drop_duplicates("record_id")

    # Hourly aggregates
    hourly = (
        df.groupby(["date", "hour", "source_id", "event_type"])
        .agg(
            event_count=("value", "count"),
            total_value=("value", "sum"),
            avg_value=("value", "mean"),
            min_value=("value", "min"),
            max_value=("value", "max"),
            p95_value=("value", lambda x: x.quantile(0.95)),
        )
        .reset_index()
        .round(4)
    )
    logger.info(f"Hourly aggregates: {len(hourly):,} rows")

    # Rolling features (7-day and 30-day)
    daily = (
        df.groupby(["date", "source_id", "event_type"])
        .agg(daily_total=("value", "sum"), daily_count=("value", "count"))
        .reset_index()
        .sort_values("date")
    )

    for src in daily["source_id"].unique():
        mask = daily["source_id"] == src
        daily.loc[mask, "rolling_7d_avg"]  = daily.loc[mask, "daily_total"].rolling(7,  min_periods=1).mean()
        daily.loc[mask, "rolling_30d_avg"] = daily.loc[mask, "daily_total"].rolling(30, min_periods=1).mean()

    daily["pct_change_vs_7d"] = (
        (daily["daily_total"] - daily["rolling_7d_avg"]) / daily["rolling_7d_avg"].replace(0, np.nan) * 100
    ).fillna(0).round(4)

    logger.info(f"Rolling features: {len(daily):,} rows")
    return hourly, daily


# ── Step 4: Train anomaly detection model ────────────────────────────────

def train_model(features_df: pd.DataFrame):
    logger.info("Training IsolationForest anomaly detection model...")
    import joblib
    from sklearn.ensemble import IsolationForest
    from sklearn.preprocessing import StandardScaler
    from sklearn.pipeline import Pipeline

    feature_cols = [c for c in [
        "daily_total", "daily_count", "rolling_7d_avg", "rolling_30d_avg", "pct_change_vs_7d"
    ] if c in features_df.columns]

    X = features_df[feature_cols].fillna(features_df[feature_cols].median()).values

    model = Pipeline([
        ("scaler", StandardScaler()),
        ("clf",    IsolationForest(n_estimators=100, contamination=0.05, random_state=42, n_jobs=-1)),
    ])
    model.fit(X)

    preds  = model.predict(X)
    scores = model.decision_function(X)
    n_anom = int((preds == -1).sum())

    logger.info(f"Model trained: {n_anom} anomalies detected "
                f"({n_anom / len(X) * 100:.1f}% of {len(X):,} samples)")

    model_dir = ROOT / "ml" / "artifacts"
    model_dir.mkdir(parents=True, exist_ok=True)
    joblib.dump(model, model_dir / "model.joblib")

    with open(model_dir / "feature_cols.json", "w") as f:
        json.dump({
            "feature_cols": feature_cols,
            "metrics": {
                "total_samples": len(X),
                "anomalies_detected": n_anom,
                "anomaly_rate_pct": round(n_anom / len(X) * 100, 2),
                "mean_score": round(float(scores.mean()), 4),
            }
        }, f, indent=2)

    logger.info(f"Model saved to {model_dir}/model.joblib")
    return model, feature_cols, preds, scores


# ── Step 5: Simulate Step Functions reporting ─────────────────────────────

def simulate_reporting(hourly: pd.DataFrame, anomaly_count: int, anomaly_rate: float):
    logger.info("Simulating Step Functions reporting pipeline...")

    summary = {
        "total_runs": 1,
        "total_events_processed": len(hourly),
        "total_anomalies": anomaly_count,
        "avg_anomaly_rate": round(anomaly_rate, 2),
        "max_anomaly_rate": round(anomaly_rate, 2),
        "report_generated_at": datetime.now(timezone.utc).isoformat(),
        "_source": "local_simulation",
    }

    reports_dir = ROOT / "dashboard" / "api" / "mock_data"
    reports_dir.mkdir(parents=True, exist_ok=True)

    with open(reports_dir / "latest_summary.json", "w") as f:
        json.dump(summary, f, indent=2)

    logger.info(f"Summary report written to {reports_dir}/latest_summary.json")
    return summary


# ── Step 6: Print results ─────────────────────────────────────────────────

def print_results(hourly: pd.DataFrame, features: pd.DataFrame, summary: dict):
    print("\n" + "="*60)
    print("  LOCAL PIPELINE SIMULATION — RESULTS")
    print("="*60)
    print(f"  Hourly aggregate rows : {len(hourly):,}")
    print(f"  Rolling feature rows  : {len(features):,}")
    print(f"  Anomalies detected    : {summary['total_anomalies']}")
    print(f"  Anomaly rate          : {summary['avg_anomaly_rate']}%")
    print(f"  Report written to     : dashboard/api/mock_data/latest_summary.json")
    print("="*60)
    print("\nTo start the dashboard:")
    print("  cd dashboard && npm install && npm run dev")
    print("\nTo start the API:")
    print("  uvicorn dashboard.api.main:app --port 8001 --reload")
    print("")


# ── Main ──────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="Run the cloud analytics pipeline locally")
    parser.add_argument("--records",      type=int,   default=2000,  help="Number of synthetic records to generate")
    parser.add_argument("--anomaly-rate", type=float, default=0.05,  help="Fraction of records that are anomalies (0.0–1.0)")
    args = parser.parse_args()

    logger.info("=== Cloud Analytics Local Pipeline Starting ===")

    raw_records  = generate_raw_events(args.records, args.anomaly_rate)
    ingested_df  = simulate_ingestion(raw_records)
    hourly_df, features_df = simulate_spark_transforms(ingested_df)
    model, feature_cols, preds, scores = train_model(features_df)

    n_anom = int((preds == -1).sum())
    anom_rate = round(n_anom / max(len(preds), 1) * 100, 2)

    summary = simulate_reporting(hourly_df, n_anom, anom_rate)
    print_results(hourly_df, features_df, summary)

    logger.info("=== Pipeline Complete ===")


if __name__ == "__main__":
    main()
