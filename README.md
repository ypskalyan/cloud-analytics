# AI-Powered Cloud Analytics Platform

A production-ready serverless data analytics platform on AWS processing 10TB+ monthly. Event-driven ingestion via Lambda, distributed Spark processing via EMR, ML inference via SageMaker, and interactive dashboards via a React frontend backed by DynamoDB and QuickSight.

---

## Architecture

```
                    ┌─────────────────────────────────────────────┐
                    │              Data Sources                   │
                    │   S3 uploads · API events · Scheduled jobs  │
                    └──────────────────┬──────────────────────────┘
                                       │ S3 Event / EventBridge
                    ┌──────────────────▼──────────────────────────┐
                    │         Lambda Ingestion Layer               │
                    │  • Validates and normalises incoming data    │
                    │  • Routes to EMR or direct DynamoDB write    │
                    │  • Triggers Step Functions workflow          │
                    └──────────────────┬──────────────────────────┘
                                       │
               ┌───────────────────────┼────────────────────────┐
               │                       │                        │
   ┌───────────▼──────┐   ┌────────────▼────────┐  ┌──────────▼───────┐
   │  EMR + Spark     │   │  AWS Glue ETL        │  │  SageMaker       │
   │  Distributed     │   │  Schema transforms   │  │  ML Inference    │
   │  batch jobs      │   │  Data cataloguing    │  │  Anomaly detect  │
   └───────────┬──────┘   └────────────┬────────┘  └──────────┬───────┘
               │                       │                       │
               └───────────────────────┼───────────────────────┘
                                       │ Processed results
                    ┌──────────────────▼──────────────────────────┐
                    │            DynamoDB Results Store            │
                    │  • Aggregated metrics per time window        │
                    │  • ML prediction results                     │
                    │  • Pipeline run metadata                     │
                    └──────────────────┬──────────────────────────┘
                                       │
               ┌───────────────────────┼────────────────────────┐
               │                       │                        │
   ┌───────────▼──────┐   ┌────────────▼────────┐  ┌──────────▼───────┐
   │  React Dashboard │   │  QuickSight          │  │  CloudWatch      │
   │  Sub-5s queries  │   │  Business reports    │  │  Alerts + logs   │
   │  FastAPI backend │   │  Scheduled delivery  │  │  Pipeline health │
   └──────────────────┘   └─────────────────────┘  └──────────────────┘
```

---

## Quick start (local simulation — no AWS required)

```bash
# 1. Clone and enter
git clone https://github.com/YOUR_USERNAME/cloud-analytics.git
cd cloud-analytics

# 2. Install Python deps
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# 3. Run the full local pipeline simulation
python scripts/run_local_pipeline.py

# 4. Start the dashboard
cd dashboard
npm install
npm run dev
# → http://localhost:3000
```

---

## AWS deployment

```bash
# Prerequisites: AWS CLI configured, CDK installed
npm install -g aws-cdk
pip install -r requirements.txt

# Deploy all infrastructure
cd infrastructure
cdk bootstrap
cdk deploy --all

# Trigger a test ingestion
python scripts/trigger_ingestion.py --mode test
```

---

## Project structure

```
cloud-analytics/
├── infrastructure/
│   ├── app.py                  # CDK app entry point
│   ├── stacks/
│   │   ├── ingestion_stack.py  # Lambda + S3 + EventBridge
│   │   ├── processing_stack.py # EMR + Glue + Step Functions
│   │   ├── ml_stack.py         # SageMaker endpoint
│   │   ├── storage_stack.py    # DynamoDB + S3 buckets
│   │   └── dashboard_stack.py  # API Gateway + Lambda
│   └── requirements.txt
├── ingestion/
│   └── lambda_handler.py       # S3 event ingestion Lambda
├── processing/
│   ├── spark_job.py            # EMR Spark transformation job
│   └── glue_job.py             # Glue ETL catalogue job
├── ml/
│   ├── train.py                # SageMaker training script
│   └── inference.py            # SageMaker inference handler
├── reporting/
│   ├── step_functions.json     # Step Functions state machine
│   └── report_generator.py    # Automated report pipeline
├── dashboard/
│   ├── src/                    # React frontend
│   ├── api/                    # FastAPI backend
│   └── Dockerfile
├── scripts/
│   ├── run_local_pipeline.py   # Local simulation
│   └── trigger_ingestion.py   # AWS trigger script
└── requirements.txt
```

---

## Key design decisions

| Component | Decision | Rationale |
|---|---|---|
| **Lambda ingestion** | Event-driven S3 trigger | Zero-cost when idle; scales to thousands of concurrent events without pre-provisioning |
| **EMR over Glue for Spark** | EMR with spot instances | 60–70% cost reduction vs on-demand; better control over Spark config for large shuffles |
| **DynamoDB for results** | Single-table design with composite keys | Sub-5ms reads at any scale; GSI for time-range queries without full scans |
| **SageMaker serverless inference** | Serverless endpoint | No idle costs; cold start acceptable for async anomaly detection workload |
| **Step Functions orchestration** | Express Workflows | Sub-second execution for high-frequency pipeline runs; built-in retry and error handling |

---

## Environment variables

| Variable | Required | Description |
|---|---|---|
| `AWS_REGION` | Yes | Target AWS region |
| `S3_RAW_BUCKET` | Yes | Bucket for raw incoming data |
| `S3_PROCESSED_BUCKET` | Yes | Bucket for processed Parquet files |
| `DYNAMODB_TABLE` | Yes | Results table name |
| `EMR_CLUSTER_ID` | Deployment | EMR cluster ID for job submission |
| `SAGEMAKER_ENDPOINT` | Deployment | SageMaker inference endpoint name |
| `QUICKSIGHT_DATASET_ID` | Deployment | QuickSight dataset to refresh |

---

## License

MIT
