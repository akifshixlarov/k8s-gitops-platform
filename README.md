# Local Kubernetes CI/CD + GitOps + Monitoring Platform

[![CI](https://github.com/akifshixlarov/k8s-gitops-platform/actions/workflows/ci.yml/badge.svg)](https://github.com/akifshixlarov/k8s-gitops-platform/actions/workflows/ci.yml)

A zero-cost, locally runnable DevOps portfolio project (`akifshixlarov/k8s-gitops-platform`) featuring a containerized Python Flask URL shortener, GitHub Actions CI, `kind`, Helm, ArgoCD, Terraform, Prometheus, Grafana, and Loki.

> **Note:** This README currently covers **Phases 1–2** (App, Docker, Compose, Tests, CI, Pre-commit) and will be expanded as subsequent phases are completed.

## Phase 1–2: Local Development, Testing & CI

### Prerequisites
- Python 3.12+
- Docker Desktop (must be running for Compose as well as `hadolint-docker` and `actionlint-docker` pre-commit hooks)
- `helm` CLI (needed locally from Phase 3 onward) and `terraform` CLI (needed locally from Phase 5 onward)

### Environment Setup
Copy `.env.example` to `.env` (never commit `.env`):

```powershell
Copy-Item .env.example .env
```

### Commands (Makefile & Windows PowerShell Equivalents)

| Action | `make` (Linux/macOS/WSL) | Windows PowerShell |
|---|---|---|
| Start app + Postgres | `make up` | `docker compose up -d --build` |
| Stop and remove volumes | `make down` | `docker compose down -v` |
| Tail container logs | `make logs` | `docker compose logs -f` |
| Run unit tests | `make test` | `Push-Location app; .\.venv\Scripts\python.exe -m pytest -v; Pop-Location` |
| Run linter | `make lint` | `Push-Location app; .\.venv\Scripts\python.exe -m flake8 src tests; Pop-Location` |
| Install git hooks | `make hooks-install` | `.\app\.venv\Scripts\pre-commit.exe install` |
| Run all hooks | `make hooks-run` | `.\app\.venv\Scripts\pre-commit.exe run --all-files` |
| Update hook versions | `make hooks-update` | `.\app\.venv\Scripts\pre-commit.exe autoupdate` |

### Development Workflow & Pre-commit Hooks

Git hooks are configured in [.pre-commit-config.yaml](.pre-commit-config.yaml) and re-run in GitHub Actions CI (so `--no-verify` cannot bypass them). On Windows, [.gitattributes](.gitattributes) sets `* text=auto eol=lf`, matching `mixed-line-ending --fix=lf` and `end-of-file-fixer` so line endings stay consistent.

- **`trailing-whitespace`** — Strips trailing spaces on modified lines.
- **`end-of-file-fixer`** — Ensures every file ends with a single newline.
- **`check-yaml`** — Validates YAML syntax (supports multi-document manifests; excludes Helm templates).
- **`check-added-large-files`** — Blocks accidentally committing large binaries.
- **`check-merge-conflict`** — Catches unresolved Git conflict markers.
- **`detect-private-key`** — Prevents committing SSH/TLS private keys.
- **`mixed-line-ending`** — Normalizes line endings to LF (`--fix=lf`).
- **`flake8`** — Lints Python source and tests under `app/` using `app/.flake8`.
- **`bandit`** — Scans `app/src/` for common Python security issues using `app/.bandit.yaml`.
- **`gitleaks`** — Scans staged changes for hardcoded secrets and API tokens.
- **`hadolint-docker`** — Lints `app/Dockerfile` for Dockerfile best practices (requires Docker Desktop).
- **`actionlint-docker`** — Validates `.github/workflows/` syntax and expressions (requires Docker Desktop).
- **`terraform_fmt` / `terraform_validate`** — Formats and validates `terraform/` HCL (active from Phase 5; requires `terraform` CLI).
- **`helm-lint`** — Lints `helm/app` when `Chart.yaml` is present (active from Phase 3; requires `helm` CLI).
