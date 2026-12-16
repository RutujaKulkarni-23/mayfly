output "argocd_namespace" {
  value = kubernetes_namespace.argocd.metadata[0].name
}

output "ingress_nginx_namespace" {
  value = kubernetes_namespace.ingress_nginx.metadata[0].name
}

output "base_domain" {
  value = var.base_domain
}
