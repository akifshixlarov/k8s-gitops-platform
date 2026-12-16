# Terraform cluster foundation

Phase 5A supports validation and isolated planning only. The existing `devops-platform` cluster remains manual. No Terraform state owns it.

| Owner | Scope |
|---|---|
| `terraform/cluster` | One future kind cluster, including node image, ingress label, port bindings and a dedicated kubeconfig path. |
| Operator between roots (planned) | Verify the target and optionally preload pinned images. |
| `terraform/platform` (planned) | After a healthy API exists, configure platform add-ons, Argo CD and its Application registration. |
| Argo CD | Render `helm/app` from Git and reconcile the application namespace, including PostgreSQL. Never install a second Helm release for this app. |

Separate roots let the cluster plan run without Kubernetes credentials. A future platform root can initialize its Helm and Kubernetes clients with a known API endpoint, explicit context and separate state. Phase 5B and 5C require a migration decision and further approval. There is no platform implementation here.

## Compatibility and limitations

- Use [Terraform 1.17.3](https://releases.hashicorp.com/terraform/1.17.3/) on Windows or Linux AMD64. Follow [HashiCorp's signature and checksum procedure](https://developer.hashicorp.com/terraform/tutorials/cli/verify-archive) before extracting a local binary. Add its directory to the current shell's PATH. CI downloads the official Linux archive and verifies its pinned SHA-256 before extraction.
- [tehcyx/kind 0.13.0](https://github.com/tehcyx/terraform-provider-kind/releases/tag/v0.13.0) publishes both AMD64 packages. Its [Go module](https://github.com/tehcyx/terraform-provider-kind/blob/v0.13.0/go.mod) embeds kind v0.33.0, matching the manual CLI. The embedded [runtime selection](https://github.com/kubernetes-sigs/kind/blob/v0.33.0/pkg/cluster/provider.go) supports Docker. Provisioning requires Docker Desktop in Linux container mode. Windows planning and Linux validation do not demonstrate successful cluster creation.
- The root reads [kind/cluster.yaml](../kind/cluster.yaml) for the topology, `kindest/node:v1.31.4`, kubeadm patch and default ingress ports. The name is intentionally independent. An explicit new name is required, and the two existing names are reserved. HTTP and HTTPS bind only to `127.0.0.1` on 8080 and 8443 by default. The resource checks key parity assumptions. Review any new YAML fields for a matching Terraform translation.
- The [resource implementation](https://github.com/tehcyx/terraform-provider-kind/blob/v0.13.0/kind/resource_cluster.go) registers create, read and delete, with no importer or update handler. The provider waits up to five minutes for node readiness when requested. Configuration changes can replace the entire cluster, including changes to the kubeconfig path. Moving the checkout changes the absolute path. Read refreshes connection data and cannot establish full node configuration parity.
- [Kubernetes 1.31](https://kubernetes.io/releases/1.31/) reached end of life on 11 November 2025. The host's kubectl 1.34 is outside supported skew for 1.31. Use a matching client for future migration work. [Ingress NGINX is retired](https://kubernetes.io/blog/2026/03/30/kubernetes-v1-36-sneak-peek/#ingress-nginx-retirement). Keep this lab isolated. Review both upgrades separately with the owner.

## Validation

From the repository root in PowerShell, Git Bash or Linux, with Terraform on PATH, run the following. These commands require registry access and no running cluster.

```text
terraform version
terraform -chdir=terraform/cluster init -backend=false -input=false -lockfile=readonly
terraform -chdir=terraform fmt -check -recursive
terraform -chdir=terraform/cluster validate
terraform -chdir=terraform/cluster providers
```

Make equivalents are `make tf-init`, `make tf-fmt-check` and `make tf-validate`. The last includes both prerequisites. Native pre-commit hooks perform these checks on the relevant files in CI and locally. Install the pinned CLI before using those hooks.

Keep [the dependency lock](cluster/.terraform.lock.hcl) in Git. For an intentional provider update, review the source and signing identity first. Regenerate both platform checksums with `terraform -chdir=terraform/cluster providers lock -platform=windows_amd64 -platform=linux_amd64` and review the diff.

## Isolated plan

Only use a new name and available ports. Inspect `kind get clusters`, `docker ps -a` and host listeners first. The examples use `phase5a-plan`, 18080 and 18443. Stop on any collision. Use a clean shell without Terraform argument overrides, external data directories or workspaces. Copy only source files and the lock into an empty temporary directory to avoid consulting any current state. Do not save a binary plan.

### PowerShell

```powershell
kind get clusters
docker ps -a --format '{{.Names}} {{.Ports}}'
Get-NetTCPConnection -State Listen | Where-Object LocalPort -in 18080,18443
$work = Join-Path ([IO.Path]::GetTempPath()) ("kind-plan-" + [guid]::NewGuid())
$root = Join-Path $work 'terraform/cluster'
New-Item -ItemType Directory -Path $root, "$work/kind" | Out-Null
Copy-Item kind/cluster.yaml "$work/kind/"
Copy-Item terraform/cluster/*.tf,terraform/cluster/.terraform.lock.hcl $root
terraform "-chdir=$root" init -backend=false -lockfile=readonly -input=false
if ($LASTEXITCODE) { throw "Initialization failed" }
terraform "-chdir=$root" plan -input=false -refresh=false -detailed-exitcode '-var=cluster_name=phase5a-plan' '-var=ingress_ports={http=18080,https=18443}'
$LASTEXITCODE
```

### Git Bash or Linux

```bash
kind get clusters
docker ps -a --format '{{.Names}} {{.Ports}}'
# On Linux inspect ss -ltn. On Windows use the PowerShell listener check above.
(
  set -eu
  work=$(mktemp -d)
  root="$work/terraform/cluster"
  mkdir -p "$root" "$work/kind"
  cp kind/cluster.yaml "$work/kind/"
  cp terraform/cluster/*.tf terraform/cluster/.terraform.lock.hcl "$root/"
  cd "$root"
  terraform init -backend=false -lockfile=readonly -input=false
  code=0
  terraform plan -input=false -refresh=false -detailed-exitcode \
    -var='cluster_name=phase5a-plan' -var='ingress_ports={http=18080,https=18443}' || code=$?
  echo "Plan exit $code"
  test "$code" = 2
)
```

Exit 0 means no changes, 1 means error and 2 means a proposed change. For this empty-state exercise require **one addition, zero changes and zero deletions**. Inspect both loopback mappings, the image, one control plane, and `ingress-ready=true`. Stop here. The plan does not reserve ports, prove readiness or create a cluster.

## State and access

Keep Terraform state on a private, encrypted local disk with user-only permissions and protected backups. The provider stores admin kubeconfig, client certificate and private key in state. Its schema does not flag those fields as sensitive. Keep debug logging off. Do not publish state, plan files, JSON dumps, generated kubeconfig or console output containing credentials. Git ignore rules cover standard paths but cannot protect arbitrary filenames or files already tracked.

Only the path to `<cluster_name>.kubeconfig`, context name, cluster name and ingress ports are outputs. A future creation would use a dedicated file in the cluster root. Provider deletion calls kind by name and attempts context cleanup in both the default and custom kubeconfigs. Protect both before any approved lifecycle change. [prevent_destroy](https://developer.hashicorp.com/terraform/language/meta-arguments/lifecycle#prevent_destroy) blocks Terraform replacement or deletion while the resource guard is present. It cannot stop removal of the configuration, direct kind operations or lost state.

## Preloading design

A future orchestration option named `preload_images` will run after cluster readiness and before platform provisioning. It is not a Terraform variable in Phase 5A. When enabled, obtain the verified cluster name from the cluster output and pass it to the existing [loader](../kind/load_images.py) via `--cluster` or Make's `KIND_CLUSTER`. The default remains `devops-platform`. Confirm the name and Docker context before use. Any failed pull, import or verification must stop the bootstrap. When disabled, nodes need working registry access. No provisioner runs on creation or deletion.

The loader needs Python 3.12 and the project development requirements. The following checks use mocks and do not preload images.

```text
python kind/load_images.py --help
python -m unittest discover -s kind -v
```

## Migration decision

| Option | Feasibility and impact | Approval and rollback |
|---|---|---|
| A. Adopt the current cluster | Unsupported by the selected resource. A matching name is not ownership. Never fabricate state. | Leave the manual cluster in place. |
| B. Rebuild after backup | Preferred on this laptop after a verified restore. Both existing host ports conflict with a second default cluster. A rebuild interrupts the API throughout provisioning, reconciliation and restore. Budget a maintenance window of tens of minutes or longer, subject to a timed rehearsal. | Obtain approval for downtime, removal and a new target name or reviewed change to the name guard. If bootstrap fails, recreate the prior manual topology and pinned versions, then restore the verified database backup. |
| C. Isolated rehearsal | Only with spare resources, different name, ports, kubeconfig and state. No planned production data cutover. Estimate another 1–2 GiB for a similar node and workloads plus transient image and disk overhead. | Requires separate approval for creation and cleanup. Keep the original cluster serving traffic. Roll back by abandoning the rehearsal target. |

The existing Docker bindings were `0.0.0.0:8080` and `0.0.0.0:8443` at audit time. They may be reachable from other interfaces depending on the firewall. Editing YAML cannot change a running container's bindings. Docker had a 5.65 GiB budget shared with another cluster. Avoid a parallel build while memory or disk pressure is high. Never stop unrelated clusters to make space.

Before a rebuild, inventory the PVC, PostgreSQL version, database owners and extensions. The local-path volume resides on the kind node and can be lost with it. Schedule a write freeze and take a PostgreSQL custom-format logical dump outside the cluster and repo. Preserve required roles and grants separately under encryption. Record file size and SHA-256. Verify the checksum and archive listing, then restore into an approved isolated PostgreSQL 16 instance with errors treated as fatal. Compare schema, row counts, representative links and click counts against the frozen source. Time the restore and verify a redirect before approving removal. During recovery, keep writes disabled until data checks, application health, Argo sync and rollback readiness pass. A checksum alone is insufficient.

If provider lifecycle constraints become unacceptable, keep cluster creation with the pinned kind CLI and the existing YAML. A later platform root can still manage add-ons independently. That avoids provider-managed cluster replacement and credential-bearing cluster state, but leaves lifecycle and drift checks with the operator.
