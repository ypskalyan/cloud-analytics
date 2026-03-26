from aws_cdk import (
    Stack, Duration,
    aws_lambda as lambda_,
    aws_lambda_event_sources as event_sources,
    aws_iam as iam,
    aws_logs as logs,
)
from constructs import Construct
from .storage_stack import StorageStack


class IngestionStack(Stack):
    def __init__(self, scope: Construct, id: str, storage: StorageStack, **kwargs):
        super().__init__(scope, id, **kwargs)

        # Lambda execution role
        role = iam.Role(
            self, "IngestionRole",
            assumed_by=iam.ServicePrincipal("lambda.amazonaws.com"),
            managed_policies=[
                iam.ManagedPolicy.from_aws_managed_policy_name("service-role/AWSLambdaBasicExecutionRole"),
            ],
        )
        storage.raw_bucket.grant_read(role)
        storage.processed_bucket.grant_write(role)
        storage.table.grant_write_data(role)

        # Ingestion Lambda
        self.ingestion_fn = lambda_.Function(
            self, "IngestionFunction",
            runtime=lambda_.Runtime.PYTHON_3_11,
            handler="lambda_handler.handler",
            code=lambda_.Code.from_asset("../ingestion"),
            role=role,
            timeout=Duration.seconds(300),
            memory_size=512,
            environment={
                "DYNAMODB_TABLE":      storage.table.table_name,
                "S3_PROCESSED_BUCKET": storage.processed_bucket.bucket_name,
                "BATCH_THRESHOLD":     "1000",
            },
            log_retention=logs.RetentionDays.ONE_WEEK,
        )

        # Trigger on any object put under raw/
        self.ingestion_fn.add_event_source(
            event_sources.S3EventSource(
                storage.raw_bucket,
                events=[lambda_.EventType.OBJECT_CREATED],
                filters=[lambda_.NotificationKeyFilter(prefix="raw/")],
            )
        )
