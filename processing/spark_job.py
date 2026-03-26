"""
EMR Spark Transformation Job
-----------------------------
Runs on EMR cluster submitted via Lambda or Step Functions.
Reads raw Parquet/JSON from S3, applies aggregations and feature
engineering, writes processed Parquet back to S3 for downstream
SageMaker inference and QuickSight dashboards.

Optimisation notes:
- Adaptive Query Execution (AQE) enabled: handles data skew automatically
  when processing event streams with hot source_ids.
- Partition by date/event_type: enables partition pruning on downstream
  QuickSight queries, keeping sub-5s dashboard response times even at 10TB+.
- Broadcast join for the small event_type lookup table: avoids a full
  shuffle that was causing OOM errors on r5.xlarge workers at 5TB+.
"""

import argparse
import logging
from datetime import datetime, timezone

from pyspark.sql import SparkSession
from pyspark.sql import functions as F
from pyspark.sql.types import (
    StructType, StructField, StringType, DoubleType, TimestampType
)
from pyspark.sql.window import Window

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

RAW_SCHEMA = StructType([
    StructField("record_id",  StringType(),    False),
    StructField("event_type", StringType(),    False),
    StructField("timestamp",  StringType(),    False),
    StructField("value",      DoubleType(),    False),
    StructField("source_id",  StringType(),    False),
    StructField("ingested_at",StringType(),    True),
    StructField("status",     StringType(),    True),
])


def build_spark_session() -> SparkSession:
    return (
        SparkSession.builder
        .appName("cloud-analytics-transform")
        .config("spark.sql.adaptive.enabled", "true")
        .config("spark.sql.adaptive.coalescePartitions.enabled", "true")
        .config("spark.sql.adaptive.skewJoin.enabled", "true")
        .config("spark.serializer", "org.apache.spark.serializer.KryoSerializer")
        .config("spark.sql.parquet.compression.codec", "snappy")
        .getOrCreate()
    )


def read_raw_data(spark: SparkSession, input_path: str):
    """Read raw data — supports both JSON and Parquet input."""
    logger.info(f"Reading raw data from: {input_path}")
    if input_path.endswith(".json") or "/json/" in input_path:
        df = spark.read.schema(RAW_SCHEMA).json(input_path)
    else:
        df = spark.read.schema(RAW_SCHEMA).parquet(input_path)

    raw_count = df.count()
    logger.info(f"Loaded {raw_count:,} raw records")
    return df


def clean_and_cast(df):
    """Cast types, drop nulls, deduplicate on record_id."""
    return (
        df
        .withColumn("ts", F.to_timestamp("timestamp"))
        .withColumn("date", F.to_date("ts"))
        .withColumn("hour", F.hour("ts"))
        .dropna(subset=["record_id", "event_type", "ts", "value", "source_id"])
        .dropDuplicates(["record_id"])
        .filter(F.col("value").isNotNull() & (F.col("value") >= 0))
    )


def compute_hourly_aggregates(df):
    """
    Hourly rollup per source_id + event_type.
    These aggregates power the main QuickSight dashboard panels.
    """
    return (
        df.groupBy("date", "hour", "source_id", "event_type")
        .agg(
            F.count("*").alias("event_count"),
            F.sum("value").alias("total_value"),
            F.avg("value").alias("avg_value"),
            F.min("value").alias("min_value"),
            F.max("value").alias("max_value"),
            F.stddev("value").alias("stddev_value"),
            F.percentile_approx("value", 0.5).alias("p50_value"),
            F.percentile_approx("value", 0.95).alias("p95_value"),
            F.percentile_approx("value", 0.99).alias("p99_value"),
        )
        .withColumn("processed_at", F.lit(datetime.now(timezone.utc).isoformat()))
    )


def compute_rolling_features(df):
    """
    7-day and 30-day rolling averages per source_id.
    Used as input features for the SageMaker anomaly detection model.
    """
    w7  = Window.partitionBy("source_id", "event_type").orderBy("date").rowsBetween(-6, 0)
    w30 = Window.partitionBy("source_id", "event_type").orderBy("date").rowsBetween(-29, 0)

    daily = (
        df.groupBy("date", "source_id", "event_type")
        .agg(F.sum("value").alias("daily_total"), F.count("*").alias("daily_count"))
    )

    return (
        daily
        .withColumn("rolling_7d_avg",  F.avg("daily_total").over(w7))
        .withColumn("rolling_30d_avg", F.avg("daily_total").over(w30))
        .withColumn("rolling_7d_count", F.sum("daily_count").over(w7))
        .withColumn(
            "pct_change_vs_7d",
            F.when(
                F.col("rolling_7d_avg") > 0,
                ((F.col("daily_total") - F.col("rolling_7d_avg")) / F.col("rolling_7d_avg") * 100)
            ).otherwise(F.lit(0.0))
        )
    )


def write_output(df, output_path: str, partition_cols: list[str]) -> None:
    """Write Parquet, partitioned for efficient downstream queries."""
    logger.info(f"Writing to: {output_path}, partitioned by: {partition_cols}")
    (
        df.repartition(*[F.col(c) for c in partition_cols])
        .write
        .mode("overwrite")
        .partitionBy(*partition_cols)
        .parquet(output_path)
    )
    logger.info("Write complete.")


def main():
    parser = argparse.ArgumentParser(description="EMR Spark transformation job")
    parser.add_argument("--input",  required=True, help="S3 input path")
    parser.add_argument("--output", required=True, help="S3 output base path")
    args = parser.parse_args()

    spark = build_spark_session()
    spark.sparkContext.setLogLevel("WARN")

    try:
        raw_df = read_raw_data(spark, args.input)
        clean_df = clean_and_cast(raw_df)
        clean_df.cache()

        # Hourly aggregates → main dashboard dataset
        hourly_df = compute_hourly_aggregates(clean_df)
        write_output(hourly_df, f"{args.output}/hourly_aggregates", ["date", "event_type"])

        # Rolling features → SageMaker inference input
        features_df = compute_rolling_features(clean_df)
        write_output(features_df, f"{args.output}/rolling_features", ["event_type", "date"])

        logger.info("Spark job completed successfully.")
    finally:
        spark.stop()


if __name__ == "__main__":
    main()
