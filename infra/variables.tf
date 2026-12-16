variable "github_token" {
  description = "Read-only GitHub PAT for the Argo CD ApplicationSet pull request generator"
  type        = string
  sensitive   = true
}

variable "base_domain" {
  description = "Wildcard DNS base domain for preview URLs"
  type        = string
  default     = "127-0-0-1.sslip.io"
}

variable "kubeconfig_path" {
  description = "Path to kubeconfig"
  type        = string
  default     = "~/.kube/config"
}

variable "kube_context" {
  description = "Kubeconfig context for the local Kind cluster"
  type        = string
  default     = "kind-mayfly"
}
