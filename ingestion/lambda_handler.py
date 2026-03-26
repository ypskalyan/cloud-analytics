"""
Lambda Ingestion Handler
------------------------
Triggered by S3 PutObject events when raw data lands in the raw bucket.
Validates schema, normalises field types, writes a clean record to DynamoDB,
and submits an EMR Spark job if the batch size threshold is crossed.

Design note: we use a lightweight validation pass here rather than Glue
because Lambda's cold start is <200ms for this payload size, whereas
Glue job startup adds 10–60s of latency that would break our SLA for
near-real-time dashboard updates.
"""

import json
import os
import logging
import boto3
import uuid
from datetime import datetime, timezone
from typing import Any

logger = logging.getLogger()
logger.setLevel(logging.INFO)

s3 = boto3.client("s3")
dynamodb = boto3.resource("dynamodb")
emr = boto3.client("emr")
sfn = boto3.client("stepfunctions")

TABLE_NAME = os.environ.get("DYNAMODB_TABLE", "analytics-results")
PROCESSED_BUCKET = os.environ.get("S3_PROCESSED_BUCKET", "")
EMR_CLUSTER_ID = os.environ.get("EMR_CLUSTER_ID", "")
STEP_FUNCTIONS_ARN = os.environ.get("STEP_FUNCTIONS_ARN", "")
BATCH_THRESHOLD = int(os.environ.get("BATCH_THRESHOLD", "1000"))

REQUIRED_FIELDS = {"event_type", "timestamp", "value", "source_id"}


def validate_record(record: dict) -> tuple[bool, str]:
    """Return (is_valid, error_message). Validates required fields and types."""
    missing = REQUIRED_FIELDS - set(record.keys())
    if missing:
        return False, f"Missing required fields: {missing}"

    try:
        float(record["value"])
    except (ValueError, TypeError):
        return False, f"Field 'value' must be numeric, got: {record['value']}"

    try:
        datetime.fromisoformat(str(record["timestamp"]))
    except ValueError:
        return False, f"Field 'timestamp' must be ISO 8601, got: {record['timestamp']}"

    return True, ""


def normalise_record(record: dict) -> dict:
    """Standardise types and add ingestion metadata."""
    return {
        "record_id": str(uuid.uuid4()),
        "event_type": str(record["event_type"]).lower().strip(),
        "timestamp": str(record["timestamp"]),
        "value": float(record["value"]),
        "source_id": str(record["source_id"]),
        "metadata": record.get("metadata", {}),
        "ingested_at": datetime.now(timezone.utc).isoformat(),
        "status": "raw",
    }


def write_to_dynamodb(record: dict, table) -> None:
    """Write normalised record with composite key: PK=source_id, SK=timestamp#record_id."""
    table.put_item(
        Item={
            "PK": f"SOURCE#{record['source_id']}",
            "SK": f"TS#{record['timestamp']}#{record['record_id']}",
            "GSI1PK": f"TYPE#{record['event_type']}",
            "GSI1SK": record["timestamp"],
            **record,
        }
    )


def submit_emr_spark_job(s3_input_path: str, s3_output_path: str) -> str:
    """Submit Spark transformation job to existing EMR cluster."""
    script_path = f"s3://{PROCESSED_BUCKET}/scripts/spark_job.py"
    response = emr.add_job_flow_steps(
        JobFlowId=EMR_CLUSTER_ID,
        Steps=[
            {
                "Name": f"spark-transform-{datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S')}",
                "ActionOnFailure": "CONTINUE",
                "HadoopJarStep": {
                    "Jar": "command-runner.jar",
                    "Args": [
                        "spark-submit",
                        "--deploy-mode", "cluster",
                        "--conf", "spark.sql.adaptive.enabled=true",
                        "--conf", "spark.sql.adaptive.coalescePartitions.enabled=true",
                        script_path,
                        "--input", s3_input_path,
                        "--output", s3_output_path,
                    ],
                },
            }
        ],
    )
    step_id = response["StepIds"][0]
    logger.info(f"Submitted EMR step: {step_id}")
    return step_id


def trigger_reporting_pipeline(source_key: str) -> None:
    """Kick off the Step Functions reporting workflow."""
    if not STEP_FUNCTIONS_ARN:
        logger.warning("STEP_FUNCTIONS_ARN not set, skipping pipeline trigger")
        return
    sfn.start_execution(
        stateMachineArn=STEP_FUNCTIONS_ARN,
        name=f"report-{datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:8]}",
        input=json.dumps({"trigger_source": source_key, "triggered_at": datetime.now(timezone.utc).isoformat()}),
    )


def handler(event: dict, context: Any) -> dict:
    """Main Lambda handler. Processes S3 event notifications."""
    table = dynamodb.Table(TABLE_NAME)
    processed = 0
    errors = []

    for s3_record in event.get("Records", []):
        bucket = s3_record["s3"]["bucket"]["name"]
        key = s3_record["s3"]["object"]["key"]
        logger.info(f"Processing s3://{bucket}/{key}")

        try:
            obj = s3.get_object(Bucket=bucket, Key=key)
            raw_content = obj["Body"].read()

            # Support both JSON array and newline-delimited JSON
            try:
                records = json.loads(raw_content)
                if isinstance(records, dict):
                    records = [records]
            except json.JSONDecodeError:
                records = [json.loads(line) for line in raw_content.decode().splitlines() if line.strip()]

            logger.info(f"Loaded {len(records)} records from {key}")

            valid_records = []
            for record in records:
                is_valid, error_msg = validate_record(record)
                if is_valid:
                    valid_records.append(normalise_record(record))
                else:
                    errors.append({"key": key, "error": error_msg, "record": str(record)[:200]})

            # Write valid records to DynamoDB
            with table.batch_writer() as batch:
                for rec in valid_records:
                    write_to_dynamodb(rec, table)
                    processed += 1

            logger.info(f"Wrote {len(valid_records)} records to DynamoDB from {key}")

            # If batch is large enough, trigger EMR Spark job for aggregations
            if len(valid_records) >= BATCH_THRESHOLD and EMR_CLUSTER_ID:
                s3_output = f"s3://{PROCESSED_BUCKET}/processed/{datetime.now(timezone.utc).strftime('%Y/%m/%d')}/"
                submit_emr_spark_job(f"s3://{bucket}/{key}", s3_output)

            # Always kick off the reporting Step Functions workflow
            trigger_reporting_pipeline(key)

        except Exception as e:
            logger.error(f"Failed to process {key}: {e}", exc_info=True)
            errors.append({"key": key, "error": str(e)})

    result = {
        "statusCode": 200,
        "processed": processed,
        "errors": len(errors),
        "error_details": errors[:10],  # cap to avoid oversized response
    }
    logger.info(f"Handler complete: {result}")
    return result
