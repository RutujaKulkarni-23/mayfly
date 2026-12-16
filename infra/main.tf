resource "kubernetes_namespace" "ingress_nginx" {
  metadata {
    name = "ingress-nginx"
  }
}

resource "kubernetes_namespace" "argocd" {
  metadata {
    name = "argocd"
  }
}

resource "helm_release" "ingress_nginx" {
  name       = "ingress-nginx"
  repository = "https://kubernetes.github.io/ingress-nginx"
  chart      = "ingress-nginx"
  version    = "4.12.1"
  namespace  = kubernetes_namespace.ingress_nginx.metadata[0].name

  values = [
    yamlencode({
      controller = {
        updateStrategy = {
          type = "RollingUpdate"
          rollingUpdate = {
            maxUnavailable = 1
          }
        }
        hostPort = {
          enabled = true
        }
        service = {
          type = "NodePort"
        }
        nodeSelector = {
          ingress-ready = "true"
        }
        tolerations = [
          {
            key      = "node-role.kubernetes.io/control-plane"
            operator = "Equal"
            effect   = "NoSchedule"
          }
        ]
        watchIngressWithoutClass = true
      }
    })
  ]
}

resource "helm_release" "argocd" {
  name       = "argocd"
  repository = "https://argoproj.github.io/argo-helm"
  chart      = "argo-cd"
  version    = "7.8.2"
  namespace  = kubernetes_namespace.argocd.metadata[0].name
}

resource "kubernetes_secret" "github_token" {
  metadata {
    name      = "mayfly-github-token"
    namespace = kubernetes_namespace.argocd.metadata[0].name
  }

  data = {
    token = var.github_token
  }

  type = "Opaque"
}

resource "kubernetes_manifest" "appproject" {
  depends_on = [helm_release.argocd]
  manifest   = yamldecode(file("${path.module}/../gitops/project.yaml"))
}
