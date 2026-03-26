from aws_cdk import (
    Stack, Duration,
    aws_glue as glue,
    aws_stepfunctions as sfn,
    aws_stepfunctions_tasks as tasks,
    aws_iam as iam,
    aws_events as events,
    aws_events_targets as targets,
)
from constructs import Construct
import json
from pathlib import Path
from .storage_stack import StorageStack


class ProcessingStack(Stack):
    def __init__(self, scope: Construct, id: str, storage: StorageStack, **kwargs):
        super().__init__(scope, id, **kwargs)

        # Glue execution role
        glue_role = iam.Role(
            self, "GlueRole",
            assumed_by=iam.ServicePrincipal("glue.amazonaws.com"),
            managed_policies=[
                iam.ManagedPolicy.from_aws_managed_policy_name("service-role/AWSGlueServiceRole"),
            ],
        )
        storage.raw_bucket.grant_read_write(glue_role)
        storage.processed_bucket.grant_read_write(glue_role)

        # Glue database (data catalogue)
        self.glue_db = glue.CfnDatabase(
            self, "GlueDatabase",
            catalog_id=self.account,
            database_input=glue.CfnDatabase.DatabaseInputProperty(
                name="cloud_analytics",
                description="Cloud Analytics processed data catalogue",
            ),
        )

        # Upload Glue script to processed bucket on deploy
        # (in real usage: aws s3 cp processing/glue_job.py s3://bucket/scripts/)
        self.glue_job = glue.CfnJob(
            self, "GlueETLJob",
            name="cloud-analytics-etl",
            role=glue_role.role_arn,
            command=glue.CfnJob.JobCommandProperty(
                name="glueetl",
                script_location=f"s3://{storage.processed_bucket.bucket_name}/scripts/glue_job.py",
                python_version="3",
            ),
            default_arguments={
                "--S3_PROCESSED_BUCKET":  storage.processed_bucket.bucket_name,
                "--GLUE_DATABASE":        "cloud_analytics",
                "--QUICKSIGHT_DATASET_ID": "REPLACE_WITH_QUICKSIGHT_DATASET_ID",
                "--AWS_ACCOUNT_ID":        self.account,
                "--enable-glue-datacatalog": "true",
                "--job-language":           "python",
            },
            glue_version="4.0",
            worker_type="G.1X",
            number_of_workers=5,
            timeout=60,
        )

        # Step Functions state machine
        state_machine_def = Path(__file__).parent.parent.parent / "reporting" / "step_functions.json"
        with open(state_machine_def) as f:
            definition = f.read()

        sfn_role = iam.Role(
            self, "StepFunctionsRole",
            assumed_by=iam.ServicePrincipal("states.amazonaws.com"),
        )
        storage.table.grant_write_data(sfn_role)

        self.state_machine = sfn.CfnStateMachine(
            self, "AnalyticsPipeline",
            state_machine_name="cloud-analytics-pipeline",
            role_arn=sfn_role.role_arn,
            definition_string=definition.replace(
                "${GlueJobName}", "cloud-analytics-etl"
            ).replace(
                "${DynamoDBTable}", storage.table.table_name
            ).replace(
                "${AlertSNSTopicArn}", f"arn:aws:sns:{self.region}:{self.account}:analytics-alerts"
            ).replace(
                "${InferenceLambdaArn}", f"arn:aws:lambda:{self.region}:{self.account}:function:analytics-inference"
            ).replace(
                "${ReportLambdaArn}", f"arn:aws:lambda:{self.region}:{self.account}:function:analytics-report"
            ),
        )

        # Schedule Glue ETL every 6 hours via EventBridge
        events.Rule(
            self, "GlueSchedule",
            schedule=events.Schedule.rate(Duration.hours(6)),
            targets=[
                targets.SfnStateMachine(
                    sfn.StateMachine.from_state_machine_arn(
                        self, "ImportedSFN", self.state_machine.attr_arn
                    )
                )
            ],
        )
