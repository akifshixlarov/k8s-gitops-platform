.PHONY: up down logs test lint hooks-install hooks-run hooks-update cluster-up cluster-down load-images addons deploy

KUBECTL := kubectl --context kind-devops-platform
PYTHON ?= python

up:
	docker compose up -d --build

down:
	docker compose down -v

logs:
	docker compose logs -f

test:
	cd app && pytest -v

lint:
	cd app && flake8 src tests

hooks-install:
	pre-commit install

hooks-run:
	pre-commit run --all-files

hooks-update:
	pre-commit autoupdate

cluster-up:
	kind create cluster --config kind/cluster.yaml
	$(MAKE) load-images
	$(MAKE) addons

cluster-down:
	kind delete cluster --name devops-platform

load-images:
	$(PYTHON) kind/load_images.py

addons:
	$(KUBECTL) apply -f https://raw.githubusercontent.com/kubernetes/ingress-nginx/controller-v1.12.0/deploy/static/provider/kind/deploy.yaml
	$(KUBECTL) rollout status deployment/ingress-nginx-controller -n ingress-nginx --timeout=180s
	$(KUBECTL) wait -n ingress-nginx --for=condition=complete job/ingress-nginx-admission-create job/ingress-nginx-admission-patch --timeout=180s
	$(KUBECTL) apply -k kind/metrics-server
	$(KUBECTL) rollout status deployment/metrics-server -n kube-system --timeout=180s
	$(KUBECTL) wait --for=condition=Available apiservice/v1beta1.metrics.k8s.io --timeout=120s

deploy:
	helm upgrade --install url-shortener ./helm/app --kube-context kind-devops-platform --namespace app --create-namespace $(if $(IMAGE_TAG),--set-string image.tag=$(IMAGE_TAG)) --wait --timeout 180s
