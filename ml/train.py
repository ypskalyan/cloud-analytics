"""
SageMaker Training Script
--------------------------
Trains an Isolation Forest anomaly detection model on rolling
feature data produced by the Spark job.

Saved to S3 as a joblib artifact, then deployed to a SageMaker
Serverless Inference endpoint. Serverless chosen over real-time
because the anomaly detection call is async and a ~200ms cold start
is acceptable — eliminates ~$180/month in idle endpoint costs.

Input features (from rolling_features Parquet):
  - daily_total
  - daily_count
  - rolling_7d_avg
  - rolling_30d_avg
  - pct_change_vs_7d

Anomaly threshold: contamination=0.05 (flag top 5% as anomalies).
Tuned against labelled historical data; adjust per business SLA.
"""

import os
import json
import logging
import argparse

import numpy as np
import pandas as pd
import joblib
from sklearn.ensemble import IsolationForest
from sklearn.preprocessing import StandardScaler
from sklearn.pipeline import Pipeline
from sklearn.metrics import classification_report

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

FEATURE_COLS = [
    "daily_total",
    "daily_count",
    "rolling_7d_avg",
    "rolling_30d_avg",
    "pct_change_vs_7d",
]


def load_training_data(data_dir: str) -> pd.DataFrame:
    """Load all Parquet files from the SageMaker input channel."""
    import glob
    files = glob.glob(os.path.join(data_dir, "**/*.parquet"), recursive=True)
    if not files:
        files = glob.glob(os.path.join(data_dir, "*.parquet"))

    if not files:
        raise FileNotFoundError(f"No Parquet files found in {data_dir}")

    logger.info(f"Loading {len(files)} Parquet files...")
    dfs = [pd.read_parquet(f) for f in files]
    df = pd.concat(dfs, ignore_index=True)
    logger.info(f"Loaded {len(df):,} rows, {df.shape[1]} columns")
    return df


def preprocess(df: pd.DataFrame) -> np.ndarray:
    """Select features, fill NaNs (median imputation), return array."""
    available = [c for c in FEATURE_COLS if c in df.columns]
    if len(available) < len(FEATURE_COLS):
        missing = set(FEATURE_COLS) - set(available)
        logger.warning(f"Missing feature columns: {missing}. Training with available: {available}")

    X = df[available].copy()
    X = X.fillna(X.median())
    return X.values, available


def build_model(contamination: float = 0.05, n_estimators: int = 100) -> Pipeline:
    """Isolation Forest wrapped in a StandardScaler pipeline."""
    return Pipeline([
        ("scaler", StandardScaler()),
        ("clf", IsolationForest(
            n_estimators=n_estimators,
            contamination=contamination,
            random_state=42,
            n_jobs=-1,
        ))
    ])


def evaluate(model: Pipeline, X: np.ndarray) -> dict:
    """Compute basic stats — IsolationForest is unsupervised, so no ground truth labels."""
    scores = model.decision_function(X)
    preds = model.predict(X)   # 1=normal, -1=anomaly
    n_anomalies = int((preds == -1).sum())
    return {
        "total_samples": len(X),
        "anomalies_detected": n_anomalies,
        "anomaly_rate_pct": round(n_anomalies / len(X) * 100, 2),
        "mean_anomaly_score": round(float(scores.mean()), 4),
        "min_anomaly_score": round(float(scores.min()), 4),
    }


def train(args):
    logger.info("=== SageMaker Training Start ===")
    logger.info(f"Hyperparameters: contamination={args.contamination}, n_estimators={args.n_estimators}")

    df = load_training_data(args.train)
    X, feature_cols = preprocess(df)
    logger.info(f"Training on {X.shape[0]:,} samples with {X.shape[1]} features: {feature_cols}")

    model = build_model(contamination=args.contamination, n_estimators=args.n_estimators)
    model.fit(X)
    logger.info("Model training complete.")

    metrics = evaluate(model, X)
    logger.info(f"Evaluation: {metrics}")

    # SageMaker expects model artifact at /opt/ml/model/
    model_path = os.path.join(args.model_dir, "model.joblib")
    joblib.dump(model, model_path)
    logger.info(f"Model saved to {model_path}")

    # Save feature column order for inference
    meta_path = os.path.join(args.model_dir, "feature_cols.json")
    with open(meta_path, "w") as f:
        json.dump({"feature_cols": feature_cols, "metrics": metrics}, f, indent=2)

    logger.info("=== SageMaker Training Complete ===")
    return metrics


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--contamination", type=float, default=0.05)
    parser.add_argument("--n_estimators",  type=int,   default=100)
    # SageMaker injects these environment variables automatically
    parser.add_argument("--model-dir",     default=os.environ.get("SM_MODEL_DIR", "/opt/ml/model"))
    parser.add_argument("--train",         default=os.environ.get("SM_CHANNEL_TRAIN", "/opt/ml/input/data/train"))
    args = parser.parse_args()
    train(args)
