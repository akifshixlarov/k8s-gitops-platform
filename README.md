# Local Kubernetes CI/CD + GitOps + Monitoring Platform

[![CI](https://github.com/akifshixlarov/k8s-gitops-platform/actions/workflows/ci.yml/badge.svg)](https://github.com/akifshixlarov/k8s-gitops-platform/actions/workflows/ci.yml)

This URL shortener runs on a laptop with Docker Compose or a single-node kind cluster. Flask stores links in PostgreSQL, writes JSON logs to stdout, and exposes Prometheus metrics at `/metrics`.

On pushes to `main` that trigger CI, GitHub Actions runs pre-commit, lint and tests, publishes the image to GHCR, then commits its seven-character tag to the Helm chart. Argo CD watches `helm/app` on `main` and reconciles the cluster.

**Phase 5A is plan-only.** The [Terraform guide](terraform/README.md) covers the cluster root, isolated validation and migration risks. The existing kind cluster remains manually provisioned. There is no Terraform platform root yet.

```mermaid
flowchart LR
  A[App commit] --> B[GitHub Actions]
  B -->|Publish SHA tag| C[GHCR]
  B -->|Bot updates image.tag| D[main / helm/app]
  E[Chart change] --> D
  D -->|Poll| F[Argo CD]
  F -->|Render Helm and sync| G[app namespace]
  C -->|Pull image| G
  G -->|Detect drift| F
```

## Prerequisites

- Docker Desktop running Linux containers on an x86-64 host, Python 3.12, and Git.
- For Kubernetes, install kind, kubectl and Helm. The verified setup used kind v0.33.0, Kubernetes v1.31.4 and Helm v4.3.0.
- GNU Make is optional. The PowerShell commands below run from the repository root.
- Install Terraform 1.17.3 for the infrastructure checks. Run `make tf-validate` or use the [PowerShell and Bash commands](terraform/README.md#validation).
- On an 8 GB laptop, stop Compose with `docker compose stop` before starting kind if memory is tight.

## Local setup

```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
python -m venv app/.venv
.\app\.venv\Scripts\python.exe -m pip install -r app/requirements-dev.txt
```

Use the sample credentials only for disposable local data. Keep `.env` and the virtual environment out of Git. Activate the virtual environment before running Python tools through Make.

| Action | Make | PowerShell |
|---|---|---|
| Start app and database | `make up` | `docker compose up -d --build` |
| Stop and delete Compose data | `make down` | `docker compose down -v` |
| Tail logs | `make logs` | `docker compose logs -f` |
| Test | `make test` | `Push-Location app; .\.venv\Scripts\python.exe -m pytest -v; Pop-Location` |
| Lint | `make lint` | `Push-Location app; .\.venv\Scripts\python.exe -m flake8 src tests; Pop-Location` |
| Install hooks | `make hooks-install` | `.\app\.venv\Scripts\pre-commit.exe install` |
| Run hooks | `make hooks-run` | `.\app\.venv\Scripts\pre-commit.exe run --all-files` |
| Update hooks | `make hooks-update` | `.\app\.venv\Scripts\pre-commit.exe autoupdate` |
| Create cluster, preload images and install add-ons | `make cluster-up` | Run steps 1–3 below |
| Preload pinned images | `make load-images` | `.\app\.venv\Scripts\python.exe kind/load_images.py` |
| Apply add-ons to an existing cluster | `make addons` | Run step 3 below |
| Deploy manually before GitOps only | `make deploy IMAGE_TAG=e2abf1c` | Run step 4 below |
| Install Argo CD | `make argocd-install` | See Phase 4, step 1 |
| Register the app | `make argocd-app` | See Phase 4, step 2 |
| Open a local HTTPS tunnel | `make argocd-ui` | See Phase 4, step 3 |
| Delete cluster and local cluster data | `make cluster-down` | `kind delete cluster --name devops-platform` |

## Phase 3 setup in PowerShell

Use this pinned ingress controller only in an isolated local lab. Kubernetes [retired ingress-nginx](https://kubernetes.io/blog/2026/03/30/kubernetes-v1-36-sneak-peek/#ingress-nginx-retirement) in March 2026. Version v1.12.0 predates the [CVE-2025-1974 fix](https://kubernetes.io/blog/2025/03/24/ingress-nginx-cve-2025-1974/).

**1. Create the cluster.** Skip this step if `kind get clusters` already lists `devops-platform`.

```powershell
kind create cluster --config kind/cluster.yaml
```

**2. Preload images.** The [loader](kind/load_images.py) reads the Argo CD, Redis and current app tags from their values files. It loads these alongside the ingress controller, admission job and metrics-server. The Python environment needs PyYAML from the development requirements.

```powershell
.\app\.venv\Scripts\python.exe kind/load_images.py
```

**3. Install the add-ons.** Wait for admission setup before installing the app Ingress. The [kind overlay](kind/metrics-server/kustomization.yaml) adds `--kubelet-insecure-tls` once to metrics-server v0.7.2. This local exception applies to kubelet scraping only.

```powershell
$ctx = 'kind-devops-platform'
kubectl --context $ctx apply -f https://raw.githubusercontent.com/kubernetes/ingress-nginx/controller-v1.12.0/deploy/static/provider/kind/deploy.yaml
kubectl --context $ctx rollout status deployment/ingress-nginx-controller -n ingress-nginx --timeout=180s
kubectl --context $ctx wait -n ingress-nginx --for=condition=complete job/ingress-nginx-admission-create job/ingress-nginx-admission-patch --timeout=180s
kubectl --context $ctx apply -k kind/metrics-server
kubectl --context $ctx rollout status deployment/metrics-server -n kube-system --timeout=180s
kubectl --context $ctx wait --for=condition=Available apiservice/v1beta1.metrics.k8s.io --timeout=120s
```

**4. Optional manual deployment.** Skip directly to Phase 4 for GitOps. This example uses a verified CI tag. Leave the bot-managed lines in `helm/app/values.yaml` intact.

```powershell
$tag = 'e2abf1c'
helm lint helm/app
helm template url-shortener helm/app --set-string image.tag=$tag | Out-Null
helm upgrade --install url-shortener ./helm/app --kube-context kind-devops-platform -n app --create-namespace --set-string image.tag=$tag --wait --timeout 180s
```

## Phase 4 · GitOps with Argo CD

**1. Install the controller.** Start with the cluster and add-ons from Phase 3. On an existing cluster, rerun the loader after pulling the latest bot commit. The [chart values](argocd/values.yaml) disable Dex and notifications and set the ApplicationSet controller to zero replicas. The four persistent workloads request 110m CPU and 288 MiB of memory in total.

```powershell
$ctx = 'kind-devops-platform'
helm repo add argo https://argoproj.github.io/argo-helm
.\app\.venv\Scripts\python.exe kind/load_images.py
helm upgrade --install argocd argo/argo-cd --version 10.20.12 --kube-context $ctx -n argocd --create-namespace -f argocd/values.yaml --wait --timeout 10m
kubectl --context $ctx get pods -n argocd
```

**2. Transfer ownership once.** Check the release list. Only remove the manual test release if it exists. This interrupts service until Argo CD syncs. Keep the PostgreSQL claim. On a fresh cluster, skip the uninstall.

```powershell
helm --kube-context $ctx list -n app
# Only for the manual Phase 3 release
helm --kube-context $ctx uninstall url-shortener -n app --wait --timeout 5m
kubectl --context $ctx apply -f argocd/application.yaml
kubectl --context $ctx get application -n argocd -w
```

Wait for `Synced` and `Healthy`. Argo CD renders the public repository's chart, creates the namespace, prunes removed resources and repairs drift. The Deployment omits `spec.replicas` when autoscaling is enabled, leaving replica control to the HPA. Avoid running `make deploy` once Argo CD owns the app.

**3. Open the UI.** Keep the following command running and visit [https://127.0.0.1:8081](https://127.0.0.1:8081). The local server uses a self-signed certificate. Port 8080 remains available for the URL shortener.

```powershell
kubectl --context kind-devops-platform -n argocd port-forward --address 127.0.0.1 svc/argocd-server 8081:443
```

Sign in as `admin`. Run this in a private PowerShell window to retrieve the initial password. Keep it out of Git, logs and screenshots. Change it after first login.

```powershell
$encoded = kubectl --context kind-devops-platform -n argocd get secret argocd-initial-admin-secret -o jsonpath='{.data.password}'
[Text.Encoding]::UTF8.GetString([Convert]::FromBase64String($encoded))
Remove-Variable encoded
```

### Check reconciliation

Argo CD polls approximately every 60–70 seconds. Chart-only pushes skip the image workflow. A change to `autoscaling.targetCPUUtilizationPercentage` should appear in the HPA after sync. For application changes, compare the seven-character build SHA with the running image after the bot commits. New application tags are pulled from public GHCR on rollout.

```powershell
$ctx = 'kind-devops-platform'
kubectl --context $ctx -n argocd get application url-shortener -o jsonpath='{.status.sync.revision}'
kubectl --context $ctx -n app get hpa
kubectl --context $ctx -n app get pods -l app.kubernetes.io/component=api -o jsonpath='{.items[*].spec.containers[*].image}'
kubectl --context $ctx -n app get configmap url-shortener-config -o jsonpath='{.metadata.uid}'
# Optional drift test in this local lab. The running app already has its environment.
kubectl --context $ctx -n app delete configmap url-shortener-config
kubectl --context $ctx -n app wait --for=create configmap/url-shortener-config --timeout=120s
kubectl --context $ctx -n app get configmap url-shortener-config -o jsonpath='{.metadata.uid}'
```

A new ConfigMap UID and a healthy, synced Application show that Argo CD recreated the object.

## Verify the deployment

```powershell
$ctx = 'kind-devops-platform'
kubectl --context $ctx get pods -A
kubectl --context $ctx top pods -n app
kubectl --context $ctx get hpa -n app
```

The controller and metrics-server should show `1/1 Running`. Admission jobs finish as `Completed`. After the first metrics samples, the HPA should show a CPU percentage against its 70% target.

Run the following through ingress. For Compose, change the port to `5000` or your configured host port.

```powershell
$base = 'http://localhost:8080'
curl.exe -fsS "$base/health"
$link = Invoke-RestMethod -Method Post -Uri "$base/api/v1/urls" -ContentType 'application/json' -Body '{"url":"https://example.org/phase3"}'
$link.short_url
curl.exe -sS -D - -o NUL "$base/$($link.short_code)"
curl.exe -fsS "$base/metrics" | Select-String '^http_requests_total'
```

Expect `"database":"up"`, a new short URL and `302 FOUND` with `Location: https://example.org/phase3`. Redirect metrics use the route template `/<short_code>`. Gunicorn runs two workers, each with its own counters, so successive scrapes can show different samples.

## Development workflow and pre-commit hooks

Git hooks are configured in [.pre-commit-config.yaml](.pre-commit-config.yaml) and re-run in GitHub Actions CI. On Windows, [.gitattributes](.gitattributes) sets `* text=auto eol=lf`, matching `mixed-line-ending --fix=lf` and `end-of-file-fixer` so line endings stay consistent.

- **`trailing-whitespace`** — Strips trailing spaces on modified lines.
- **`end-of-file-fixer`** — Ensures every file ends with a single newline.
- **`check-yaml`** — Validates YAML syntax (supports multi-document manifests; excludes Helm templates).
- **`check-added-large-files`** — Blocks accidentally committing large binaries.
- **`check-merge-conflict`** — Catches unresolved Git conflict markers.
- **`detect-private-key`** — Prevents committing SSH/TLS private keys.
- **`mixed-line-ending`** — Normalizes line endings to LF (`--fix=lf`).
- **`flake8`** — Lints Python source and tests under `app/` using `app/.flake8`.
- **`bandit`** — Scans `app/src/` for common Python security issues using `app/.bandit.yaml`.
- **`gitleaks`** — Scans the working tree for hardcoded secrets and API tokens.
- **`hadolint-docker`** — Lints `app/Dockerfile` for Dockerfile best practices (requires Docker Desktop).
- **`actionlint-docker`** — Validates `.github/workflows/` syntax and expressions (requires Docker Desktop).
- **`terraform_fmt`, `terraform_init`, `terraform_validate`** — Check recursive formatting, initialize the cluster root with the backend disabled and a read-only lock file, then validate without a cluster.
- **`helm-lint`** — Lints `helm/app` when `Chart.yaml` is present (active from Phase 3; requires `helm` CLI).

## Known environment issues

- **Windows port 80.** HTTP.sys occupies port 80 on the development laptop. [kind/cluster.yaml](kind/cluster.yaml) maps host `8080` to node `80` and `8443` to `443`. New clusters bind to `127.0.0.1`. Check older clusters with `docker port devops-platform-control-plane`. A binding to `0.0.0.0` publishes on all IPv4 interfaces. Changing the file leaves existing bindings in place.
- **Missing content digest.** Docker Desktop can retain a multi-platform index while storing only amd64 layers. If kind reports `ctr: content digest ... not found`, the loader streams the images into the node's containerd with `--platform linux/amd64`. A registry certificate change will not resolve an absent image layer.
- **PostgreSQL startup.** The startup probe allows 24 attempts five seconds apart after a ten-second delay. For restarts, capture `kubectl --context kind-devops-platform logs -n app url-shortener-postgres-0 --previous` and `kubectl --context kind-devops-platform describe pod -n app url-shortener-postgres-0` before the pod is replaced.

### Registry TLS errors on a specific network

On 16 December 2026, containerd inside kind failed to pull images from `registry.k8s.io` with `x509: certificate signed by unknown authority`. The failure was specific to the previous internet connection and cleared after switching networks. We did not capture the certificate issuer during the failure, so the root cause remains unconfirmed. TLS interception or network filtering could explain the behavior.

**If it happens again**, capture the issuer and subject on the affected network before switching connections. Run this in Git Bash or Linux, then repeat it on a working network and compare the results.

```bash
openssl s_client -connect registry.k8s.io:443 -servername registry.k8s.io </dev/null 2>/dev/null | openssl x509 -noout -issuer -subject
```

If the issuer is a local proxy or antivirus product instead of a well-known public certificate authority (CA), that suggests TLS interception. An unfamiliar issuer name alone does not prove it.

In PowerShell, compare the host certificate with the one the kind node sees and test the Docker pull.

```powershell
'' | openssl s_client -connect registry.k8s.io:443 -servername registry.k8s.io 2>$null | openssl x509 -noout -issuer -subject
docker exec devops-platform-control-plane sh -c 'openssl s_client -connect registry.k8s.io:443 -servername registry.k8s.io </dev/null 2>&1' | Select-String 'issuer=|subject=|Verify return code'
docker pull registry.k8s.io/pause:3.10
```

**Workarounds**

- Switch to another network or a phone hotspot and retry the pull.
- Check whether a VPN or antivirus HTTPS scanning changes the certificate issuer. Keep registry TLS verification enabled.
- If Docker on the host can pull images but the kind node cannot, run `make load-images` followed by `make addons` (Phase 3 PowerShell steps 2–3). The loader imports the pinned images into kind and verifies their tags and digests. If the host pull also fails, switch networks first.
- Terraform support for `preload_images` is planned for Phase 5. Until then, use the Makefile or PowerShell workflow.
