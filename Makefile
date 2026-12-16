.PHONY: dev test cluster bootstrap gitops up lint previews orphans reset

dev:
	docker compose up

test:
	.venv/bin/pytest -q

cluster:
	kind create cluster --name mayfly --config kind-config.yaml

bootstrap:
	terraform -chdir=infra init && terraform -chdir=infra apply

gitops:
	kubectl apply -f gitops/project.yaml -f gitops/application.yaml -f gitops/applicationset.yaml

up: cluster bootstrap gitops

lint:
	helm lint ./charts/api
	helm template api ./charts/api > /dev/null
	helm template api ./charts/api -f charts/api/values.yaml -f charts/api/values-preview.yaml --set preview.prNumber=42 > /dev/null

previews:
	kubectl get ns | grep '^pr-' || true

orphans:
	python3 scripts/orphans.py

reset:
	kind delete cluster --name mayfly
