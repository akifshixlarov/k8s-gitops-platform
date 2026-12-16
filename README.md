# Local Kubernetes CI/CD + GitOps + Monitoring Platform

[![CI](https://github.com/akifshixlarov/k8s-gitops-platform/actions/workflows/ci.yml/badge.svg)](https://github.com/akifshixlarov/k8s-gitops-platform/actions/workflows/ci.yml)

This URL shortener runs on a laptop with Docker Compose or a single-node kind cluster. Flask stores links in PostgreSQL, writes JSON logs to stdout, and exposes Prometheus metrics at `/metrics`.

On pushes to `main` that trigger CI, GitHub Actions runs pre-commit, lint and tests, publishes the image to GHCR, then commits its seven-character tag to the Helm chart. Deployments are manual through Phase 3. Argo CD, Terraform and the monitoring stack are planned.

## Prerequisites

- Docker Desktop running Linux containers on an x86-64 host, Python 3.12, and Git.
- For Kubernetes, install kind, kubectl and Helm. The verified setup used kind v0.33.0, Kubernetes v1.31.4 and Helm v4.3.0.
- GNU Make is optional. The PowerShell commands below run from the repository root.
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
| Preload add-on images | `make load-images` | `python kind/load_images.py` |
| Apply add-ons to an existing cluster | `make addons` | Run step 3 below |
| Deploy chart with a CI tag | `make deploy IMAGE_TAG=e2abf1c` | Run step 4 below |
| Delete cluster and local cluster data | `make cluster-down` | `kind delete cluster --name devops-platform` |

## Phase 3 setup in PowerShell

Use this pinned ingress controller only in an isolated local lab. Kubernetes [retired ingress-nginx](https://kubernetes.io/blog/2026/03/30/kubernetes-v1-36-sneak-peek/#ingress-nginx-retirement) in March 2026. Version v1.12.0 predates the [CVE-2025-1974 fix](https://kubernetes.io/blog/2025/03/24/ingress-nginx-cve-2025-1974/).

**1. Create the cluster.** Skip this step if `kind get clusters` already lists `devops-platform`.

```powershell
kind create cluster --config kind/cluster.yaml
```

**2. Load the controller, admission job and metrics-server images.** The [loader](kind/load_images.py) pulls the three pinned images with Docker and verifies the tags and digests inside the node.

```powershell
python kind/load_images.py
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

**4. Deploy a published image.** The example uses a verified CI tag. For a newer build, use the seven-character tag from the bot's commit on `main`. Leave the bot-managed lines in `helm/app/values.yaml` intact. When your checkout already contains the desired SHA, `make deploy` uses it by default.

```powershell
$tag = 'e2abf1c'
helm lint helm/app
helm template url-shortener helm/app --set-string image.tag=$tag | Out-Null
helm upgrade --install url-shortener ./helm/app --kube-context kind-devops-platform -n app --create-namespace --set-string image.tag=$tag --wait --timeout 180s
```

## Verify the deployment

```powershell
$ctx = 'kind-devops-platform'
kubectl --context $ctx get pods -A
kubectl --context $ctx top pods -n app
kubectl --context $ctx get hpa -n app
```

The controller and metrics-server should show `1/1 Running`. Admission jobs finish as `Completed`. After the first metrics samples, the HPA should show a CPU percentage against its 75% target.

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
- **`terraform_fmt` / `terraform_validate`** — Formats and validates `terraform/` HCL (active from Phase 5; requires `terraform` CLI).
- **`helm-lint`** — Lints `helm/app` when `Chart.yaml` is present (active from Phase 3; requires `helm` CLI).

## Known environment issues

- **Windows port 80.** HTTP.sys occupies port 80 on the development laptop. [kind/cluster.yaml](kind/cluster.yaml) maps host `8080` to node `80` and `8443` to `443`. New clusters bind to `127.0.0.1`. Check older clusters with `docker port devops-platform-control-plane`. A binding to `0.0.0.0` publishes on all IPv4 interfaces. Changing the file leaves existing bindings in place.
- **Registry TLS.** For `x509: certificate signed by unknown authority`, run the checks below. A public issuer alone cannot establish that a proxy intercepted TLS. If Docker pulls succeed and the node fails, rerun `make load-images` then `make addons` (PowerShell steps 2–3). If host pulls fail too, verify the proxy and CA chain with your network administrator. Trust only a verified inspection CA, restart Docker Desktop and retry the pull. Keep registry certificate verification enabled.
- **Missing content digest.** Docker Desktop can retain a multi-platform index while storing only amd64 layers. If kind reports `ctr: content digest ... not found`, the loader streams the images into the node's containerd with `--platform linux/amd64`. A registry certificate change will not resolve an absent image layer.
- **PostgreSQL startup.** The startup probe allows 24 attempts five seconds apart after a ten-second delay. For restarts, capture `kubectl --context kind-devops-platform logs -n app url-shortener-postgres-0 --previous` and `kubectl --context kind-devops-platform describe pod -n app url-shortener-postgres-0` before the pod is replaced.

```powershell
docker pull registry.k8s.io/pause:3.10
'' | openssl s_client -connect registry.k8s.io:443 -servername registry.k8s.io 2>$null | openssl x509 -noout -issuer -subject
docker exec devops-platform-control-plane sh -c 'openssl s_client -connect registry.k8s.io:443 -servername registry.k8s.io </dev/null 2>&1' | Select-String 'issuer=|subject=|Verify return code'
```
