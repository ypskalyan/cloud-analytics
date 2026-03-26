"""
ML Stack — SageMaker serverless inference endpoint
"""
from aws_cdk import (
    Stack, Duration,
    aws_sagemaker as sagemaker,
    aws_iam as iam,
    aws_s3_assets as s3_assets,
)
from constructs import Construct
from .storage_stack import StorageStack


class MLStack(Stack):
    def __init__(self, scope: Construct, id: str, storage: StorageStack, **kwargs):
        super().__init__(scope, id, **kwargs)

        sagemaker_role = iam.Role(
            self, "SageMakerRole",
            assumed_by=iam.ServicePrincipal("sagemaker.amazonaws.com"),
            managed_policies=[
                iam.ManagedPolicy.from_aws_managed_policy_name("AmazonSageMakerFullAccess"),
            ],
        )
        storage.processed_bucket.grant_read(sagemaker_role)

        # Serverless inference config — no idle cost, ~200ms cold start acceptable
        # for async anomaly detection workload
        self.endpoint_config = sagemaker.CfnEndpointConfig(
            self, "AnomalyEndpointConfig",
            endpoint_config_name="cloud-analytics-anomaly-detector",
            production_variants=[
                sagemaker.CfnEndpointConfig.ProductionVariantProperty(
                    variant_name="AllTraffic",
                    model_name="cloud-analytics-anomaly-model",   # created by training job
                    serverless_config=sagemaker.CfnEndpointConfig.ServerlessConfigProperty(
                        max_concurrency=10,
                        memory_size_in_mb=2048,
                    ),
                )
            ],
        )

        self.endpoint = sagemaker.CfnEndpoint(
            self, "AnomalyEndpoint",
            endpoint_name="cloud-analytics-anomaly-detector",
            endpoint_config_name=self.endpoint_config.endpoint_config_name,
        )
        self.endpoint.add_dependency(self.endpoint_config)
