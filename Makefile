.PHONY: help install test lint fmt up down e2e tf-fmt tf-validate

help:  ## list targets
	@grep -E '^[a-z-]+:.*##' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  %-12s %s\n", $$1, $$2}'

install:  ## dev install of every Python component
	pip install -e libs/loki_common -e "services/api[dev,aws]" -e "services/worker[dev]"

test:  ## unit tests
	cd libs/loki_common && python -m pytest -q
	cd services/api && python -m pytest -q
	cd services/worker && python -m pytest -q

lint:  ## ruff lint + format check
	ruff check . && ruff format --check .

fmt:  ## auto-format
	ruff check --fix . && ruff format .

up:  ## run the full stack locally
	@test -f .env || (echo "TICKET_SECRET=$$(openssl rand -hex 32)" > .env)
	docker compose up -d --build --wait

down:
	docker compose down -v

e2e: up  ## stack + end-to-end smoke test
	python tools/smoke.py

tf-fmt:
	terraform fmt -recursive infra/terraform

tf-validate:  ## validate every module without touching a backend
	@for d in infra/terraform/modules/* infra/terraform/envs/*; do \
	  terraform -chdir=$$d init -backend=false -input=false >/dev/null && terraform -chdir=$$d validate || exit 1; done
