locals {
  # Share the manual topology, image and bootstrap patch, but never inherit its cluster name.
  config = yamldecode(file("${path.module}/../../kind/cluster.yaml"))
  node   = one(local.config.nodes)
  ports  = { for p in local.node.extraPortMappings : tostring(p.containerPort) => p }
  host_ports = var.ingress_ports == null ? {
    http  = local.ports["80"].hostPort
    https = local.ports["443"].hostPort
  } : var.ingress_ports
}

resource "kind_cluster" "lab" {
  name            = var.cluster_name
  node_image      = local.node.image
  wait_for_ready  = true
  kubeconfig_path = abspath("${path.root}/${var.cluster_name}.kubeconfig")

  kind_config {
    kind        = local.config.kind
    api_version = local.config.apiVersion

    node {
      role                   = local.node.role
      kubeadm_config_patches = local.node.kubeadmConfigPatches

      dynamic "extra_port_mappings" {
        for_each = { 80 = local.host_ports.http, 443 = local.host_ports.https }
        content {
          container_port = tonumber(extra_port_mappings.key)
          host_port      = extra_port_mappings.value
          listen_address = "127.0.0.1"
          protocol       = "TCP"
        }
      }
    }
  }

  lifecycle {
    prevent_destroy = true

    precondition {
      condition = (
        local.node.role == "control-plane" &&
        local.node.image == "kindest/node:v1.31.4" &&
        strcontains(join("\n", local.node.kubeadmConfigPatches), "ingress-ready=true") &&
        length(local.ports) == 2 &&
        alltrue([for p in local.ports : p.listenAddress == "127.0.0.1" && p.protocol == "TCP"])
      )
      error_message = "Review the single-node image, ingress label and two TCP loopback mappings before changing kind parity."
    }
  }
}
