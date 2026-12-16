"""Preload the pinned add-ons for the single-node linux/amd64 kind cluster."""

import argparse
import subprocess
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
ADDONS = (
    "registry.k8s.io/ingress-nginx/controller:v1.12.0",
    "registry.k8s.io/ingress-nginx/kube-webhook-certgen:v1.5.0",
    "registry.k8s.io/metrics-server/metrics-server:v0.7.2",
)


def images():
    app = yaml.safe_load((ROOT / "helm/app/values.yaml").read_text(encoding="utf-8"))
    argo = yaml.safe_load((ROOT / "argocd/values.yaml").read_text(encoding="utf-8"))
    yield from ADDONS
    for image in (argo["global"]["image"], argo["redis"]["image"], app["image"]):
        if not image["tag"] or image["tag"] == "latest":
            sys.exit(f"Expected a pinned image tag for {image['repository']}")
        yield f"{image['repository']}:{image['tag']}"


def import_amd64(refs, node):
    # Docker Desktop can export a multi-arch index with only amd64 layers.
    # Keep the index digest, but don't ask ctr to unpack absent ARM layers.
    with subprocess.Popen(["docker", "image", "save", *refs], stdout=subprocess.PIPE) as archive:
        try:
            subprocess.run(
                ["docker", "exec", "-i", node, "ctr", "-n", "k8s.io", "images", "import",
                 "--platform", "linux/amd64", "--digests", "-"],
                stdin=archive.stdout, check=True,
            )
        finally:
            archive.stdout.close()
        if archive.wait():
            sys.exit("docker image save failed")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cluster", default="devops-platform", help="Target kind cluster name")
    cluster = parser.parse_args(argv).cluster
    if not cluster or cluster.startswith("-"):
        parser.error("Expected a non-empty cluster name without a leading dash")
    node = f"{cluster}-control-plane"
    nodes = subprocess.check_output(["kind", "get", "nodes", "--name", cluster], text=True)
    if nodes.split() != [node]:
        sys.exit(f"Expected only {node}. Check kind/cluster.yaml and the Docker context.")
    refs = list(images())
    for image in refs:
        subprocess.run(["docker", "pull", "--platform", "linux/amd64", image], check=True)

    # Skip the costly all-platform import on Docker Desktop's containerd store.
    driver = subprocess.check_output(["docker", "info", "--format", "{{json .DriverStatus}}"])
    if b"containerd.snapshotter" in driver:
        import_amd64(refs, node)
    else:
        subprocess.run(["kind", "load", "docker-image", "--name", cluster, *refs], check=True)

    # The ingress manifest references repo@digest, not just repo:tag.
    # ctr can give the digest an import-<date> name on a fresh node.
    ctr = ["docker", "exec", node, "ctr", "-n", "k8s.io", "images"]
    names = subprocess.check_output([*ctr, "ls", "-q"], text=True).splitlines()
    for image in refs:
        digest = subprocess.check_output(
            ["docker", "image", "inspect", "--format", "{{index .RepoDigests 0}}", image],
            text=True,
        ).strip()
        if digest not in names:
            subprocess.run([*ctr, "tag", image, digest], check=True)
        for ref in (image, digest):
            subprocess.run(
                ["docker", "exec", node, "crictl", "inspecti", ref],
                stdout=subprocess.DEVNULL, check=True,
            )
        print(f"Loaded {image} ({digest.split('@')[-1]})")


if __name__ == "__main__":
    main()
