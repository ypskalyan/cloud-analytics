"""
Dashboard Stack — API Gateway + Lambda serving the React frontend
"""
from aws_cdk import (
    Stack, Duration,
    aws_lambda as lambda_,
    aws_apigateway as apigw,
    aws_iam as iam,
    aws_logs as logs,
)
from constructs import Construct
from .storage_stack import StorageStack


class DashboardStack(Stack):
    def __init__(self, scope: Construct, id: str, storage: StorageStack, **kwargs):
        super().__init__(scope, id, **kwargs)

        role = iam.Role(
            self, "DashboardAPIRole",
            assumed_by=iam.ServicePrincipal("lambda.amazonaws.com"),
            managed_policies=[
                iam.ManagedPolicy.from_aws_managed_policy_name("service-role/AWSLambdaBasicExecutionRole"),
            ],
        )
        storage.table.grant_read_data(role)
        storage.processed_bucket.grant_read(role)

        api_fn = lambda_.Function(
            self, "DashboardAPIFunction",
            runtime=lambda_.Runtime.PYTHON_3_11,
            handler="main.handler",
            code=lambda_.Code.from_asset("../dashboard/api"),
            role=role,
            timeout=Duration.seconds(30),
            memory_size=256,
            environment={
                "DYNAMODB_TABLE":      storage.table.table_name,
                "S3_PROCESSED_BUCKET": storage.processed_bucket.bucket_name,
            },
            log_retention=logs.RetentionDays.ONE_WEEK,
        )

        # API Gateway REST API with CORS
        self.api = apigw.RestApi(
            self, "DashboardAPI",
            rest_api_name="cloud-analytics-dashboard-api",
            default_cors_preflight_options=apigw.CorsOptions(
                allow_origins=apigw.Cors.ALL_ORIGINS,
                allow_methods=apigw.Cors.ALL_METHODS,
            ),
        )

        integration = apigw.LambdaIntegration(api_fn, proxy=True)
        proxy = self.api.root.add_resource("{proxy+}")
        proxy.add_method("ANY", integration)
        self.api.root.add_method("ANY", integration)
