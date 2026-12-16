output "cluster_name" {
  description = "Name for the post-provisioning image loader."
  value       = kind_cluster.lab.name
}

output "context_name" {
  description = "Context to select explicitly in a future platform root."
  value       = kind_cluster.lab.context_name
}

output "kubeconfig_path" {
  description = "Local path only. The file contains administrator credentials."
  value       = kind_cluster.lab.kubeconfig_path
}

output "ingress_ports" {
  description = "Loopback HTTP and HTTPS host ports."
  value       = local.host_ports
}
