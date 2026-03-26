"""
Dashboard API
-------------
FastAPI backend serving the React dashboard.
Queries DynamoDB for metrics and serves the latest S3 report summary.
Deployed as a Lambda function behind API Gateway, or as a container on EC2/ECS.
"""

import os
import json
import logging
from datetime import datetime, timezone, timedelta
from decimal import Decimal
from typing import Optional

import boto3
from boto3.dynamodb.conditions import Key, Attr
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI(title="Cloud Analytics Dashboard API", version="1.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

dynamodb = boto3.resource("dynamodb", region_name=os.environ.get("AWS_REGION", "us-east-1"))
s3 = boto3.client("s3", region_name=os.environ.get("AWS_REGION", "us-east-1"))

TABLE_NAME = os.environ.get("DYNAMODB_TABLE", "analytics-results")
PROCESSED_BUCKET = os.environ.get("S3_PROCESSED_BUCKET", "")


def decimal_default(obj):
    if isinstance(obj, Decimal):
        return float(obj)
    raise TypeError


class MetricPoint(BaseModel):
    timestamp: str
    value: float
    event_type: str
    source_id: str


class PipelineRun(BaseModel):
    run_id: str
    triggered_at: str
    status: str
    anomaly_count: int = 0
    anomaly_rate_pct: float = 0.0


@app.get("/health")
def health():
    return {"status": "ok", "timestamp": datetime.now(timezone.utc).isoformat()}


@app.get("/api/summary")
def get_summary():
    """Fetch the latest pipeline summary written by the report generator."""
    if not PROCESSED_BUCKET:
        return _mock_summary()
    try:
        obj = s3.get_object(Bucket=PROCESSED_BUCKET, Key="reports/latest_summary.json")
        return json.loads(obj["Body"].read())
    except s3.exceptions.NoSuchKey:
        return _mock_summary()
    except Exception as e:
        logger.warning(f"Could not fetch summary from S3: {e}")
        return _mock_summary()


@app.get("/api/pipeline-runs")
def get_pipeline_runs(hours: int = Query(default=24, ge=1, le=168)):
    """Return recent pipeline runs from DynamoDB."""
    try:
        table = dynamodb.Table(TABLE_NAME)
        cutoff = (datetime.now(timezone.utc) - timedelta(hours=hours)).isoformat()
        response = table.scan(
            FilterExpression=Attr("SK").gte(f"TS#{cutoff}") & Attr("PK").begins_with("RUN#"),
            Limit=200,
        )
        items = response.get("Items", [])
        return {"runs": json.loads(json.dumps(items, default=decimal_default)), "count": len(items)}
    except Exception as e:
        logger.warning(f"DynamoDB query failed, returning mock data: {e}")
        return {"runs": _mock_runs(hours), "count": 10}


@app.get("/api/metrics")
def get_metrics(
    event_type: Optional[str] = Query(default=None),
    hours: int = Query(default=24, ge=1, le=720),
):
    """Return time-series metric data for the dashboard charts."""
    try:
        table = dynamodb.Table(TABLE_NAME)
        cutoff = (datetime.now(timezone.utc) - timedelta(hours=hours)).isoformat()
        filter_expr = Attr("SK").gte(f"TS#{cutoff}") & Attr("PK").begins_with("SOURCE#")
        if event_type:
            filter_expr = filter_expr & Attr("event_type").eq(event_type)
        response = table.scan(FilterExpression=filter_expr, Limit=500)
        items = response.get("Items", [])
        return {"metrics": json.loads(json.dumps(items, default=decimal_default)), "count": len(items)}
    except Exception as e:
        logger.warning(f"DynamoDB query failed, returning mock data: {e}")
        return {"metrics": _mock_metrics(hours), "count": 48}


@app.get("/api/anomalies")
def get_anomalies(hours: int = Query(default=24, ge=1, le=168)):
    """Return anomaly detection results from the most recent pipeline runs."""
    try:
        table = dynamodb.Table(TABLE_NAME)
        cutoff = (datetime.now(timezone.utc) - timedelta(hours=hours)).isoformat()
        response = table.scan(
            FilterExpression=(
                Attr("SK").gte(f"TS#{cutoff}") &
                Attr("PK").begins_with("RUN#") &
                Attr("anomaly_count").gt(0)
            ),
            Limit=100,
        )
        items = response.get("Items", [])
        return {"anomalies": json.loads(json.dumps(items, default=decimal_default)), "count": len(items)}
    except Exception as e:
        logger.warning(f"DynamoDB query failed, returning mock anomaly data: {e}")
        return {"anomalies": [], "count": 0}


# ── mock data helpers (used when AWS not connected) ──────────────────────────

def _mock_summary():
    import random
    return {
        "total_runs": random.randint(40, 80),
        "total_anomalies": random.randint(5, 25),
        "avg_anomaly_rate": round(random.uniform(1.5, 4.5), 2),
        "max_anomaly_rate": round(random.uniform(5.0, 12.0), 2),
        "report_generated_at": datetime.now(timezone.utc).isoformat(),
        "_source": "mock",
    }


def _mock_runs(hours: int):
    import random
    runs = []
    now = datetime.now(timezone.utc)
    for i in range(min(hours, 24)):
        ts = (now - timedelta(hours=i)).isoformat()
        runs.append({
            "run_id": f"mock-run-{i:03d}",
            "triggered_at": ts,
            "status": "COMPLETED",
            "anomaly_count": random.randint(0, 10),
            "anomaly_rate_pct": round(random.uniform(0, 8), 2),
        })
    return runs


def _mock_metrics(hours: int):
    import random
    metrics = []
    now = datetime.now(timezone.utc)
    event_types = ["pageview", "transaction", "error", "api_call"]
    for i in range(min(hours * 2, 96)):
        ts = (now - timedelta(hours=i * 0.5)).isoformat()
        metrics.append({
            "timestamp": ts,
            "value": round(random.uniform(100, 10000), 2),
            "event_type": random.choice(event_types),
            "source_id": f"source-{random.randint(1, 5):02d}",
        })
    return metrics


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8001)
