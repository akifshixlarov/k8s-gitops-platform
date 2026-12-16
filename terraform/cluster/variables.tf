variable "cluster_name" {
  description = "Explicit name for a new cluster. Both existing manual clusters are reserved."
  type        = string
  nullable    = false

  validation {
    condition = (
      length(var.cluster_name) <= 49 &&
      can(regex("^[a-z0-9]([a-z0-9-]*[a-z0-9])?$", var.cluster_name)) &&
      !contains(["devops-platform", "runtime-security-lab"], var.cluster_name)
    )
    error_message = "Use a new DNS label of up to 49 characters, excluding the two existing cluster names."
  }
}

variable "ingress_ports" {
  description = "Optional host port pair. Defaults to HTTP 8080 and HTTPS 8443 from kind/cluster.yaml."
  type        = object({ http = number, https = number })
  default     = null

  validation {
    condition = var.ingress_ports == null ? true : (
      var.ingress_ports.http != var.ingress_ports.https &&
      alltrue([for port in values(var.ingress_ports) :
        try(port == floor(port) && port >= 1024 && port <= 65535, false)
      ])
    )
    error_message = "Choose two distinct, whole host ports between 1024 and 65535."
  }
}
