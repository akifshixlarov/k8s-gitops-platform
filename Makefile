.PHONY: up down logs test lint hooks-install hooks-run hooks-update cluster-up cluster-down load-images addons deploy argocd-install argocd-app argocd-ui

KUBECTL := kubectl --context kind-devops-platform
PYTHON ?= python
KIND_CLUSTER ?= devops-platform
TF_CLUSTER := terraform -chdir=terraform/cluster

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
	$(PYTHON) kind/load_images.py --cluster "$(KIND_CLUSTER)"

.PHONY: tf-init tf-fmt-check tf-validate
tf-init:
	$(TF_CLUSTER) init -backend=false -lockfile=readonly -input=false

tf-fmt-check:
	terraform -chdir=terraform fmt -check -recursive

tf-validate: tf-init tf-fmt-check
	$(TF_CLUSTER) validate

argocd-install:
	helm repo add argo https://argoproj.github.io/argo-helm
	helm upgrade --install argocd argo/argo-cd --version 10.20.12 --kube-context kind-devops-platform -n argocd --create-namespace -f argocd/values.yaml --wait --timeout 10m

argocd-app:
	$(KUBECTL) apply -f argocd/application.yaml

argocd-ui:
	$(KUBECTL) -n argocd port-forward --address 127.0.0.1 svc/argocd-server 8081:443

addons:
	$(KUBECTL) apply -f https://raw.githubusercontent.com/kubernetes/ingress-nginx/controller-v1.12.0/deploy/static/provider/kind/deploy.yaml
	$(KUBECTL) rollout status deployment/ingress-nginx-controller -n ingress-nginx --timeout=180s
	$(KUBECTL) wait -n ingress-nginx --for=condition=complete job/ingress-nginx-admission-create job/ingress-nginx-admission-patch --timeout=180s
	$(KUBECTL) apply -k kind/metrics-server
	$(KUBECTL) rollout status deployment/metrics-server -n kube-system --timeout=180s
	$(KUBECTL) wait --for=condition=Available apiservice/v1beta1.metrics.k8s.io --timeout=120s

deploy:
	helm upgrade --install url-shortener ./helm/app --kube-context kind-devops-platform --namespace app --create-namespace $(if $(IMAGE_TAG),--set-string image.tag=$(IMAGE_TAG)) --wait --timeout 180s
