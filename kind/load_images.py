"""Preload the pinned add-ons for the single-node linux/amd64 kind cluster."""

import subprocess
import sys

CLUSTER = "devops-platform"
NODE = f"{CLUSTER}-control-plane"
IMAGES = (
    "registry.k8s.io/ingress-nginx/controller:v1.12.0",
    "registry.k8s.io/ingress-nginx/kube-webhook-certgen:v1.5.0",
    "registry.k8s.io/metrics-server/metrics-server:v0.7.2",
)


def import_amd64():
    # Docker Desktop can export a multi-arch index with only amd64 layers.
    # Keep the index digest, but don't ask ctr to unpack absent ARM layers.
    with subprocess.Popen(["docker", "image", "save", *IMAGES], stdout=subprocess.PIPE) as archive:
        try:
            subprocess.run(
                ["docker", "exec", "-i", NODE, "ctr", "-n", "k8s.io", "images", "import",
                 "--platform", "linux/amd64", "--digests", "-"],
                stdin=archive.stdout, check=True,
            )
        finally:
            archive.stdout.close()
        if archive.wait():
            sys.exit("docker image save failed")


def main():
    nodes = subprocess.check_output(["kind", "get", "nodes", "--name", CLUSTER], text=True)
    if nodes.split() != [NODE]:
        sys.exit(f"Expected only {NODE}. Check kind/cluster.yaml and the Docker context.")
    for image in IMAGES:
        subprocess.run(["docker", "pull", "--platform", "linux/amd64", image], check=True)

    result = subprocess.run(
        ["kind", "load", "docker-image", "--name", CLUSTER, *IMAGES],
        stderr=subprocess.PIPE, text=True,
    )
    missing_digest = "ctr: content digest" in result.stderr and "not found" in result.stderr
    if result.returncode and missing_digest:
        print("Missing multi-platform content. Retrying with linux/amd64 only.", flush=True)
        import_amd64()
    else:
        sys.stderr.write(result.stderr)
        result.check_returncode()

    # The ingress manifest references repo@digest, not just repo:tag.
    # ctr can give the digest an import-<date> name on a fresh node.
    ctr = ["docker", "exec", NODE, "ctr", "-n", "k8s.io", "images"]
    names = subprocess.check_output([*ctr, "ls", "-q"], text=True).splitlines()
    for image in IMAGES:
        digest = subprocess.check_output(
            ["docker", "image", "inspect", "--format", "{{index .RepoDigests 0}}", image],
            text=True,
        ).strip()
        if digest not in names:
            subprocess.run([*ctr, "tag", image, digest], check=True)
        for ref in (image, digest):
            subprocess.run(
                ["docker", "exec", NODE, "crictl", "inspecti", ref],
                stdout=subprocess.DEVNULL, check=True,
            )
        print(f"Loaded {image} ({digest.split('@')[-1]})")


if __name__ == "__main__":
    main()
