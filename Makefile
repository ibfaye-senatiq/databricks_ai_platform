.PHONY: install lint format test validate doctor tf-fmt tf-validate dab-validate

install:
	uv pip install -e ".[dev]"

lint:
	ruff check src tests bundles

format:
	ruff format src tests bundles

test:
	pytest tests/unit -v

validate:
	ai-platform validate --root .

doctor:
	ai-platform doctor --env dev

tf-fmt:
	terraform -chdir=infra/terraform fmt -check -recursive

tf-validate:
	terraform -chdir=infra/terraform init -backend=false
	terraform -chdir=infra/terraform validate

dab-validate:
	cd bundles/foundation_smoke && databricks bundle validate -t dev
	cd bundles/ml_reference && databricks bundle validate -t dev
	cd bundles/genai_rag_reference && databricks bundle validate -t dev
	cd bundles/promotion_and_serving && databricks bundle validate -t dev
