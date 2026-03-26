from aws_cdk import (
    Stack, RemovalPolicy, Duration,
    aws_s3 as s3,
    aws_dynamodb as dynamodb,
)
from constructs import Construct


class StorageStack(Stack):
    def __init__(self, scope: Construct, id: str, **kwargs):
        super().__init__(scope, id, **kwargs)

        # Raw data landing bucket — S3 event notifications trigger Lambda
        self.raw_bucket = s3.Bucket(
            self, "RawBucket",
            bucket_name=f"cloud-analytics-raw-{self.account}",
            versioned=False,
            lifecycle_rules=[
                s3.LifecycleRule(
                    id="expire-raw-after-30-days",
                    expiration=Duration.days(30),
                    prefix="raw/",
                )
            ],
            removal_policy=RemovalPolicy.DESTROY,
            auto_delete_objects=True,
        )

        # Processed Parquet output bucket
        self.processed_bucket = s3.Bucket(
            self, "ProcessedBucket",
            bucket_name=f"cloud-analytics-processed-{self.account}",
            lifecycle_rules=[
                s3.LifecycleRule(
                    id="transition-to-ia",
                    transitions=[
                        s3.Transition(
                            storage_class=s3.StorageClass.INFREQUENT_ACCESS,
                            transition_after=Duration.days(90),
                        )
                    ],
                )
            ],
            removal_policy=RemovalPolicy.DESTROY,
            auto_delete_objects=True,
        )

        # Single-table DynamoDB design
        # PK=SOURCE#<source_id> / SK=TS#<timestamp>#<record_id>  → raw records
        # PK=RUN#<run_id>       / SK=TS#<triggered_at>           → pipeline runs
        # GSI1: GSI1PK=TYPE#<event_type> / GSI1SK=<timestamp>    → type queries
        self.table = dynamodb.Table(
            self, "ResultsTable",
            table_name="analytics-results",
            partition_key=dynamodb.Attribute(name="PK", type=dynamodb.AttributeType.STRING),
            sort_key=dynamodb.Attribute(name="SK",      type=dynamodb.AttributeType.STRING),
            billing_mode=dynamodb.BillingMode.PAY_PER_REQUEST,
            removal_policy=RemovalPolicy.DESTROY,
            point_in_time_recovery=True,
        )

        self.table.add_global_secondary_index(
            index_name="GSI1",
            partition_key=dynamodb.Attribute(name="GSI1PK", type=dynamodb.AttributeType.STRING),
            sort_key=dynamodb.Attribute(name="GSI1SK",      type=dynamodb.AttributeType.STRING),
        )
