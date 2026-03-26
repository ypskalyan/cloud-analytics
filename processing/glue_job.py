"""
AWS Glue ETL Job
----------------
Crawls processed Parquet files written by the Spark job,
updates the Glue Data Catalogue, and refreshes the QuickSight dataset.
Runs on a schedule via CloudWatch Events (every 6 hours).
"""

import sys
import logging
import boto3
from awsglue.transforms import *
from awsglue.utils import getResolvedOptions
from pyspark.context import SparkContext
from awsglue.context import GlueContext
from awsglue.job import Job
from awsglue.dynamicframe import DynamicFrame

logger = logging.getLogger()
logger.setLevel(logging.INFO)

args = getResolvedOptions(sys.argv, [
    "JOB_NAME",
    "S3_PROCESSED_BUCKET",
    "GLUE_DATABASE",
    "QUICKSIGHT_DATASET_ID",
    "AWS_ACCOUNT_ID",
])

sc = SparkContext()
glueContext = GlueContext(sc)
spark = glueContext.spark_session
job = Job(glueContext)
job.init(args["JOB_NAME"], args)


def read_processed_data(path: str) -> DynamicFrame:
    """Read processed Parquet from S3 into Glue DynamicFrame."""
    logger.info(f"Reading processed data from {path}")
    return glueContext.create_dynamic_frame.from_options(
        format_options={},
        connection_type="s3",
        format="parquet",
        connection_options={"paths": [path], "recurse": True},
        transformation_ctx="read_processed",
    )


def apply_transformations(dyf: DynamicFrame) -> DynamicFrame:
    """Resolve choice types and drop nulls before cataloguing."""
    dyf = ResolveChoice.apply(dyf, choice="make_cols", transformation_ctx="resolve_choice")
    dyf = DropNullFields.apply(dyf, transformation_ctx="drop_nulls")
    return dyf


def write_to_catalogue(dyf: DynamicFrame, database: str, table: str) -> None:
    """Write DynamicFrame back to S3 and update Glue catalogue."""
    glueContext.write_dynamic_frame.from_catalog(
        frame=dyf,
        database=database,
        table_name=table,
        transformation_ctx=f"write_{table}",
    )
    logger.info(f"Updated Glue catalogue: {database}.{table}")


def refresh_quicksight(dataset_id: str, account_id: str) -> None:
    """Trigger a QuickSight SPICE dataset refresh after catalogue update."""
    qs = boto3.client("quicksight")
    try:
        response = qs.create_ingestion(
            DataSetId=dataset_id,
            IngestionId=f"glue-refresh-{args['JOB_NAME']}",
            AwsAccountId=account_id,
        )
        logger.info(f"QuickSight ingestion triggered: {response['IngestionId']}, status: {response['IngestionStatus']}")
    except qs.exceptions.ResourceExistsException:
        logger.info("QuickSight ingestion already in progress, skipping duplicate trigger.")
    except Exception as e:
        logger.warning(f"QuickSight refresh failed (non-fatal): {e}")


# Main ETL flow
processed_path = f"s3://{args['S3_PROCESSED_BUCKET']}/processed/"

hourly_dyf = read_processed_data(f"{processed_path}hourly_aggregates/")
hourly_clean = apply_transformations(hourly_dyf)
write_to_catalogue(hourly_clean, args["GLUE_DATABASE"], "hourly_aggregates")

features_dyf = read_processed_data(f"{processed_path}rolling_features/")
features_clean = apply_transformations(features_dyf)
write_to_catalogue(features_clean, args["GLUE_DATABASE"], "rolling_features")

refresh_quicksight(args["QUICKSIGHT_DATASET_ID"], args["AWS_ACCOUNT_ID"])

job.commit()
logger.info("Glue ETL job complete.")
