.PHONY: help install local docker deploy destroy clean

help:
	@echo ""
	@echo "  Cloud Analytics Platform — Available Commands"
	@echo "  ─────────────────────────────────────────────"
	@echo "  make install     Install all Python + Node dependencies"
	@echo "  make local       Run full pipeline simulation locally (no AWS)"
	@echo "  make api         Start the FastAPI dashboard backend (port 8001)"
	@echo "  make dashboard   Start the React dashboard dev server (port 3000)"
	@echo "  make docker      Build and start everything via Docker Compose"
	@echo "  make deploy      Deploy all AWS infrastructure via CDK"
	@echo "  make destroy     Tear down all AWS infrastructure"
	@echo "  make clean       Remove build artifacts and caches"
	@echo ""

install:
	python -m venv .venv
	. .venv/bin/activate && pip install -r requirements.txt
	cd dashboard && npm install
	cd infrastructure && pip install -r requirements.txt

local:
	. .venv/bin/activate && python scripts/run_local_pipeline.py

local-large:
	. .venv/bin/activate && python scripts/run_local_pipeline.py --records 10000 --anomaly-rate 0.08

api:
	. .venv/bin/activate && uvicorn dashboard.api.main:app --host 0.0.0.0 --port 8001 --reload

dashboard:
	cd dashboard && npm run dev

docker:
	docker compose up --build

docker-down:
	docker compose down

deploy:
	cd infrastructure && cdk deploy --all --require-approval never

destroy:
	cd infrastructure && cdk destroy --all --force

clean:
	find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
	find . -name "*.pyc" -delete 2>/dev/null || true
	rm -rf dashboard/dist dashboard/node_modules/.vite
	rm -rf infrastructure/cdk.out
	rm -rf ml/artifacts
