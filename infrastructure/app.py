#!/usr/bin/env python3
"""
CDK App Entry Point
Deploys all stacks to AWS.

Usage:
    cdk bootstrap
    cdk deploy --all
    cdk destroy --all   # tear down
"""

import aws_cdk as cdk
from stacks.storage_stack    import StorageStack
from stacks.ingestion_stack  import IngestionStack
from stacks.processing_stack import ProcessingStack
from stacks.ml_stack         import MLStack
from stacks.dashboard_stack  import DashboardStack

app = cdk.App()

env = cdk.Environment(
    account=app.node.try_get_context("account") or "YOUR_ACCOUNT_ID",
    region=app.node.try_get_context("region")  or "us-east-1",
)

storage    = StorageStack(app,    "CloudAnalyticsStorage",    env=env)
ingestion  = IngestionStack(app,  "CloudAnalyticsIngestion",  storage=storage, env=env)
processing = ProcessingStack(app, "CloudAnalyticsProcessing", storage=storage, env=env)
ml         = MLStack(app,         "CloudAnalyticsML",          storage=storage, env=env)
dashboard  = DashboardStack(app,  "CloudAnalyticsDashboard",  storage=storage, env=env)

app.synth()
