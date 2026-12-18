"""Read-only Kubernetes client for Mayfly preview environments."""

import re
from dataclasses import dataclass
from datetime import datetime, timezone

from kubernetes import client, config
from kubernetes.client.rest import ApiException

PR_NS_PATTERN = re.compile(r"^pr-(\d+)$")
ARGOCD_NAMESPACE = "argocd"


@dataclass(frozen=True)
class K8sEnvironment:
    namespace: str
    pr_number: int
    created_at: datetime | None
    age: str
    pods_ready: int
    pods_total: int
    sync_status: str | None
    health_status: str | None
    quota_summary: str | None
    preview_url: str | None
    commit: str | None


def load_kube_client() -> client.ApiClient:
    """Load in-cluster config when running in a pod, otherwise local kubeconfig."""
    try:
        config.load_incluster_config()
    except config.ConfigException:
        config.load_kube_config()
    return client.ApiClient()


def format_age(created_at: datetime | None, now: datetime | None = None) -> str:
    """Format a namespace creationTimestamp into a compact age string."""
    if created_at is None:
        return "unknown"
    if now is None:
        now = datetime.now(timezone.utc)
    seconds = max(0, int((now - created_at).total_seconds()))
    days, rem = divmod(seconds, 86400)
    hours, rem = divmod(rem, 3600)
    minutes, _ = divmod(rem, 60)
    if days > 0:
        return f"{days}d{hours}h"
    if hours > 0:
        return f"{hours}h{minutes}m"
    return f"{minutes}m"


def _is_pod_ready(pod: client.V1Pod) -> bool:
    conditions = (pod.status.conditions or []) if pod.status else []
    return any(c.type == "Ready" and c.status == "True" for c in conditions)


def _extract_commit_from_pods(pods: list[client.V1Pod]) -> str | None:
    """Extract the short commit SHA from the preview app container image tag."""
    for pod in pods:
        if not pod.spec:
            continue
        for container in pod.spec.containers or []:
            image = container.image or ""
            if "mayfly-api:" in image or (
                ":" in image and not image.startswith("postgres:")
            ):
                tag = image.rsplit(":", 1)[-1]
                if tag and tag != "latest":
                    return tag[:7]
    return None


def _format_quota(quotas: list[client.V1ResourceQuota]) -> str | None:
    if not quotas:
        return None
    status = quotas[0].status
    if not status or not status.used or not status.hard:
        return None
    parts: list[str] = []
    for label, key in (
        ("mem", "requests.memory"),
        ("cpu", "requests.cpu"),
        ("pods", "pods"),
    ):
        if key in status.used and key in status.hard:
            parts.append(f"{label} {status.used[key]}/{status.hard[key]}")
    return ", ".join(parts) if parts else None


def _extract_preview_url(ingresses: list[client.V1Ingress]) -> str | None:
    for ing in ingresses:
        if not ing.spec or not ing.spec.rules:
            continue
        has_tls = bool(ing.spec.tls)
        scheme = "https" if has_tls else "http"
        for rule in ing.spec.rules:
            if rule.host:
                return f"{scheme}://{rule.host}"
    return None


def _list_argocd_apps(api_client: client.ApiClient) -> dict[str, tuple[str | None, str | None]]:
    """Return a mapping of Argo CD Application name -> (sync_status, health_status)."""
    custom = client.CustomObjectsApi(api_client)
    try:
        resp = custom.list_namespaced_custom_object(
            group="argoproj.io",
            version="v1alpha1",
            namespace=ARGOCD_NAMESPACE,
            plural="applications",
        )
    except ApiException as exc:
        if exc.status == 404:
            return {}
        raise

    apps: dict[str, tuple[str | None, str | None]] = {}
    for item in resp.get("items", []):
        name = item.get("metadata", {}).get("name")
        if not name:
            continue
        status = item.get("status", {})
        sync_status = status.get("sync", {}).get("status")
        health_status = status.get("health", {}).get("status")
        apps[name] = (sync_status, health_status)
    return apps


def list_k8s_environments(api_client: client.ApiClient | None = None) -> list[K8sEnvironment]:
    """Query live Kubernetes state for all pr-* preview namespaces."""
    if api_client is None:
        api_client = load_kube_client()

    v1 = client.CoreV1Api(api_client)
    net_v1 = client.NetworkingV1Api(api_client)
    argocd_apps = _list_argocd_apps(api_client)
    namespaces = v1.list_namespace()

    envs: list[K8sEnvironment] = []
    for item in namespaces.items:
        name = item.metadata.name or ""
        match = PR_NS_PATTERN.match(name)
        if not match:
            continue
        pr_number = int(match.group(1))
        created_at = item.metadata.creation_timestamp

        pods = v1.list_namespaced_pod(name).items
        pods_total = len(pods)
        pods_ready = sum(1 for p in pods if _is_pod_ready(p))

        quotas = v1.list_namespaced_resource_quota(name).items
        ingresses = net_v1.list_namespaced_ingress(name).items

        app_name = f"preview-{name}"
        sync_status, health_status = argocd_apps.get(app_name, (None, None))

        envs.append(
            K8sEnvironment(
                namespace=name,
                pr_number=pr_number,
                created_at=created_at,
                age=format_age(created_at),
                pods_ready=pods_ready,
                pods_total=pods_total,
                sync_status=sync_status,
                health_status=health_status,
                quota_summary=_format_quota(quotas),
                preview_url=_extract_preview_url(ingresses),
                commit=_extract_commit_from_pods(pods),
            )
        )

    return sorted(envs, key=lambda env: env.pr_number)


if __name__ == "__main__":
    environments = list_k8s_environments()
    if not environments:
        print("No pr-* namespaces found.")
    else:
        for env in environments:
            sync_health = f"{env.sync_status or '?'} / {env.health_status or '?'}"
            print(
                f"{env.namespace}\t"
                f"age={env.age}\t"
                f"pods={env.pods_ready}/{env.pods_total}\t"
                f"argo={sync_health}\t"
                f"quota={env.quota_summary or '-'}\t"
                f"url={env.preview_url or '-'}\t"
                f"commit={env.commit or '-'}"
            )
