"""
SageMaker Inference Handler
----------------------------
Deployed as a SageMaker Serverless Inference endpoint.
Accepts JSON payload, returns anomaly prediction and score.

SageMaker looks for model_fn, input_fn, predict_fn, output_fn.
"""

import os
import json
import logging
import numpy as np
import joblib

logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)

FEATURE_COLS = [
    "daily_total",
    "daily_count",
    "rolling_7d_avg",
    "rolling_30d_avg",
    "pct_change_vs_7d",
]


def model_fn(model_dir: str):
    """Load model artifact from the model directory."""
    model_path = os.path.join(model_dir, "model.joblib")
    logger.info(f"Loading model from {model_path}")
    model = joblib.load(model_path)

    meta_path = os.path.join(model_dir, "feature_cols.json")
    feature_cols = FEATURE_COLS
    if os.path.exists(meta_path):
        with open(meta_path) as f:
            meta = json.load(f)
            feature_cols = meta.get("feature_cols", FEATURE_COLS)

    return {"model": model, "feature_cols": feature_cols}


def input_fn(request_body: str, request_content_type: str) -> np.ndarray:
    """Parse incoming JSON request into a numpy array."""
    if request_content_type != "application/json":
        raise ValueError(f"Unsupported content type: {request_content_type}")

    data = json.loads(request_body)

    # Accept either a single record dict or a list of records
    if isinstance(data, dict):
        data = [data]

    rows = []
    for record in data:
        row = [float(record.get(col, 0.0)) for col in FEATURE_COLS]
        rows.append(row)

    return np.array(rows, dtype=np.float32)


def predict_fn(input_data: np.ndarray, model_artifacts: dict) -> dict:
    """Run inference. Returns predictions and anomaly scores."""
    model = model_artifacts["model"]

    predictions = model.predict(input_data)     # 1=normal, -1=anomaly
    scores = model.decision_function(input_data) # higher = more normal

    results = []
    for pred, score in zip(predictions, scores):
        results.append({
            "is_anomaly": bool(pred == -1),
            "anomaly_score": round(float(score), 6),
            "label": "ANOMALY" if pred == -1 else "NORMAL",
        })

    return {"predictions": results}


def output_fn(prediction: dict, accept: str) -> tuple[str, str]:
    """Serialise prediction output."""
    return json.dumps(prediction), "application/json"
