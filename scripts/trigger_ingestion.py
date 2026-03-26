"""
AWS Ingestion Trigger
---------------------
Uploads a test batch of synthetic data to S3,
which triggers the Lambda ingestion function automatically.

Usage:
    python scripts/trigger_ingestion.py --mode test
    python scripts/trigger_ingestion.py --mode test --records 500
    python scripts/trigger_ingestion.py --mode file --file path/to/data.json
"""

import argparse
import json
import logging
import os
import uuid
import boto3
from datetime import datetime, timezone, timedelta
from pathlib import Path

import numpy as np

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger(__name__)


def generate_test_batch(n: int = 100) -> list[dict]:
    event_types = ["pageview", "transaction", "api_call", "error"]
    now = datetime.now(timezone.utc)
    return [
        {
            "record_id":  str(uuid.uuid4()),
            "event_type": event_types[i % len(event_types)],
            "timestamp":  (now - timedelta(minutes=i)).isoformat(),
            "value":      round(float(np.random.lognormal(6, 0.8)), 4),
            "source_id":  f"source-{(i % 5) + 1:02d}",
            "ingested_at": now.isoformat(),
            "status":     "raw",
        }
        for i in range(n)
    ]


def upload_to_s3(data: list[dict], bucket: str) -> str:
    s3 = boto3.client("s3")
    key = f"raw/{datetime.now(timezone.utc).strftime('%Y/%m/%d')}/batch-{uuid.uuid4().hex[:8]}.json"
    body = "\n".join(json.dumps(r) for r in data)

    s3.put_object(Bucket=bucket, Key=key, Body=body.encode(), ContentType="application/json")
    logger.info(f"Uploaded {len(data)} records to s3://{bucket}/{key}")
    return key


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode",    choices=["test", "file"], default="test")
    parser.add_argument("--records", type=int, default=100)
    parser.add_argument("--file",    type=str, default=None)
    parser.add_argument("--bucket",  type=str, default=os.environ.get("S3_RAW_BUCKET", ""))
    args = parser.parse_args()

    if not args.bucket:
        raise ValueError("S3_RAW_BUCKET environment variable or --bucket argument required")

    if args.mode == "test":
        data = generate_test_batch(args.records)
    else:
        with open(args.file) as f:
            data = json.load(f)
        if isinstance(data, dict):
            data = [data]

    key = upload_to_s3(data, args.bucket)
    logger.info(f"Trigger complete. Lambda will process s3://{args.bucket}/{key} within seconds.")


if __name__ == "__main__":
    main()
