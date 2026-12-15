# 11 — Environment and DevOps

**Version:** 1.0
**Last updated:** 2026-12-15
**Depends on:** 04 (architecture), 07 (structure), 10 (when each step happens)
**Feeds:** 12 (test environment)

> **Installation steps are separated from implementation steps.** Sections 2–7 are things you
> install once. Sections 8 onwards are things you build and operate. Day 0 in document 10
> covers only the installation half.

---

# Part A — Installation

## 1. Target environment

| Layer | Choice | Note |
| --- | --- | --- |
| Host OS | Windows 10/11 | |
| Development OS | Ubuntu on WSL2 | **All work happens here** |
| Container runtime | Docker Desktop, WSL2 backend | |
| Cluster | Kind, single node | |
| Editor | Antigravity on the Windows side, editing the WSL filesystem | |

**The single most important rule:** the repository lives in the **Linux** filesystem
(`~/src/mayfly`), never under `/mnt/c`. Cross-filesystem work causes slow file watching, wrong
file permissions on scripts, and line-ending corruption in YAML — all of which present as
tool bugs rather than environment problems and can lose half a day.

---

## 2. WSL2

```bash
# PowerShell as Administrator, on the Windows side
wsl --install -d Ubuntu
wsl --set-default-version 2
wsl -l -v        # Ubuntu must show VERSION 2
```

Reboot if prompted. Then, inside Ubuntu:

```bash
sudo apt update && sudo apt upgrade -y
sudo apt install -y curl git make build-essential python3 python3-pip python3-venv
```

Optional but worth it — `~/.wslconfig` on the Windows side caps WSL's memory so Docker does
not starve the host:

```ini
[wsl2]
memory=6GB
processors=4
```

Six gigabytes is the working minimum for Kind plus Argo CD plus ingress-nginx plus two or
three previews. Below 4GB, assumption EA3 fails and concurrency cannot be demonstrated.

---

## 3. Docker Desktop

Install on Windows, then in Settings:

- **General** → Use the WSL 2 based engine
- **Resources → WSL Integration** → enable for the Ubuntu distribution

Verify **inside WSL**, not in PowerShell:

```bash
docker version
docker run --rm hello-world
```

If `docker` is not found inside WSL, the integration toggle was missed. This is the most
common day-0 failure.

---

## 4. Command-line tools

All inside WSL.

```bash
# kubectl
curl -LO "https://dl.k8s.io/release/$(curl -L -s https://dl.k8s.io/release/stable.txt)/bin/linux/amd64/kubectl"
sudo install -o root -g root -m 0755 kubectl /usr/local/bin/kubectl

# kind
curl -Lo ./kind https://kind.sigs.k8s.io/dl/latest/kind-linux-amd64
chmod +x ./kind && sudo mv ./kind /usr/local/bin/kind

# helm
curl https://raw.githubusercontent.com/helm/helm/main/scripts/get-helm-3 | bash

# terraform — install per HashiCorp's apt repository instructions

# verify
kubectl version --client && kind version && helm version && terraform version
```

---

## 5. Python

```bash
cd ~/src/mayfly
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt -r requirements-dev.txt
```

The virtual environment is gitignored. `requirements.txt` pins versions — an unpinned
dependency means the image built today and the image built next week are different software
under the same commit SHA, which breaks the traceability guarantee in NFR-06.

---

## 6. Git configuration

```bash
git config --global user.name  "Your Name"
git config --global user.email "you@example.com"
git config --global init.defaultBranch main
git config --global core.autocrlf false     # critical: CRLF corrupts YAML and shell scripts
```

`core.autocrlf false` matters on Windows. A chart template with CRLF line endings fails to
parse in ways the error message does not explain.

---

## 7. GitHub repository configuration

| Setting | Value | Why |
| --- | --- | --- |
| Visibility | **Public** | Free GHCR and Actions minutes (assumption EA2); Argo CD reads manifests without a credential |
| Default branch | `main` | |
| Label | `preview`, created manually | The one control a developer has |
| Actions permissions | Read and write | Needed for `packages: write` and `pull-requests: write` |
| Branch protection | Not in the MVP | Would block the solo workflow for no benefit |

**Secrets and tokens**

| Name | Where it lives | Scope | Used by |
| --- | --- | --- | --- |
| `GITHUB_TOKEN` | Supplied automatically per run | `contents: read`, `packages: write`, `pull-requests: write` | The pipeline |
| Read-only PAT | Kubernetes secret `mayfly-github-token` in `argocd` | Pull request read only | The generator |

The PAT is passed to Terraform as `TF_VAR_github_token` in the shell environment. It is never
written to `terraform.tfvars`, and `terraform.tfvars` is gitignored regardless.

**Workflow permissions block** — the least privilege that works:

```yaml
permissions:
  contents: read
  packages: write
  pull-requests: write
```

---

# Part B — Implementation and operation

## 8. The local development loop

Fastest first. Do not reach for Kubernetes to test application logic.

| Loop | Command | Seconds | Use for |
| --- | --- | --- | --- |
| Unit | `pytest -q` | 2 | Logic |
| Compose | `docker compose up` | 15 | App plus database together |
| Chart render | `helm template ./charts/api` | 1 | Template correctness — **no cluster needed** |
| Kind install | `helm upgrade --install …` | 60 | Kubernetes behaviour |
| Full GitOps | push, wait for reconcile | 120+ | End-to-end only |

**`helm template` before every `helm install`.** It catches most template errors in one second
instead of after a two-minute sync, and it is the same command used to debug an Argo CD
`ComparisonError`.

---

## 9. Cluster configuration

`kind-config.yaml`:

```yaml
kind: Cluster
apiVersion: kind.x-k8s.io/v1alpha4
nodes:
  - role: control-plane
    kubeadmConfigPatches:
      - |
        kind: InitConfiguration
        nodeRegistration:
          kubeletExtraArgs:
            node-labels: "ingress-ready=true"
    extraPortMappings:
      - containerPort: 80
        hostPort: 80
        protocol: TCP
      - containerPort: 443
        hostPort: 443
        protocol: TCP
```

The `ingress-ready=true` label is what ingress-nginx's Kind deployment selects on. Without the
port mappings, the ingress controller runs and nothing can reach it from the browser — a
failure that looks like a routing problem and is not.

---

## 10. Platform bootstrap

```bash
make cluster      # kind create cluster --name mayfly --config kind-config.yaml
export TF_VAR_github_token=ghp_...
make bootstrap    # terraform -chdir=infra init && apply
make gitops       # kubectl apply -f gitops/project.yaml -f gitops/applicationset.yaml
```

Terraform installs, using local providers only and creating no cloud resources: the `argocd`
namespace, the Argo CD Helm release, the ingress-nginx Helm release with Kind values, the
`previews` AppProject, and the generator's token secret.

Accessing the Argo CD UI:

```bash
kubectl -n argocd get secret argocd-initial-admin-secret \
  -o jsonpath='{.data.password}' | base64 -d; echo
kubectl -n argocd port-forward svc/argocd-server 8080:443
```

The UI is never exposed through ingress. Port-forward is sufficient for one operator and
avoids publishing an administrative interface on the same path as the previews.

---

## 11. CI/CD workflow

Two workflows, deliberately separate.

| Workflow | Trigger | Steps | Blocking |
| --- | --- | --- | --- |
| `ci.yaml` | `pull_request`, `push` | checkout → install → pytest → build (tag `github.sha`) → Trivy → push to GHCR → upsert PR comment | Yes |
| `iac.yaml` | paths `infra/**`, `charts/**` | `helm lint` → `helm template` → `checkov -d infra/` | Yes |

Separating them means a chart-only change does not rebuild the image, and an application
change does not run policy scans. On a free runner, that is a meaningful saving over a week.

**Trivy configuration**

```bash
trivy image --severity CRITICAL,HIGH --exit-code 1 --ignore-unfixed <image>
```

`--ignore-unfixed` is a deliberate choice: a critical vulnerability with no available patch
blocks all work indefinitely, which in practice causes people to disable the gate entirely. A
gate that is never bypassed because it never fires on the unfixable is a gate that survives.
The decision belongs in the README, because an interviewer will ask whether it weakens the
control — and the honest answer is that it trades completeness for a control that stays on.

---

## 12. Container security

| Practice | Implementation | Reason |
| --- | --- | --- |
| Multi-stage build | Build dependencies excluded from the final image | Smaller attack surface |
| Non-root user | `USER appuser` before `CMD` | A container escape starts unprivileged |
| Pinned base image | By digest, not by floating tag | Same commit means the same image |
| No secrets in layers | `DATABASE_URL` from the environment only | A secret in a layer is in the registry forever |
| `.dockerignore` | Excludes `.git`, `.venv`, `.env`, `tests` | Prevents accidental inclusion |
| Scan before push | Trivy between build and push | An unpublished image cannot be pulled |

**Not implemented in the MVP:** image signing, admission verification of provenance, a
read-only root filesystem, and dropped Linux capabilities. The last two are roughly twenty
minutes of chart work and are the cheapest security improvements available in week two.

---

## 13. Resource management

| Control | Value | Scope |
| --- | --- | --- |
| WSL memory cap | 6GB | Host |
| ResourceQuota | 500m/512Mi requests, 1 CPU/1Gi limits, 6 pods | Per preview namespace |
| LimitRange | 50m/128Mi default requests | Per container |
| Concurrency ceiling | ~6 previews | Cluster, by convention only |

Checking headroom:

```bash
kubectl top nodes                    # needs metrics-server; phase 2
kubectl describe node | grep -A 6 "Allocated resources"
kubectl get ns | grep '^pr-' | wc -l
```

`kubectl describe node` works without metrics-server and is the MVP's answer to "how full is
the cluster?"

---

## 14. Troubleshooting guide

Ordered by how often each is likely to occur in the first week.

| Symptom | Most likely cause | First command |
| --- | --- | --- |
| `docker: command not found` in WSL | Docker Desktop WSL integration not enabled | Docker Desktop → Resources → WSL Integration |
| `ImagePullBackOff` on Kind with a local image | Image not loaded into the node | `kind load docker-image <img> --name mayfly` |
| `ImagePullBackOff` in a preview | Build has not published that SHA yet | Wait; `kubectl describe pod` to confirm the tag |
| Browser cannot reach the hostname | Missing `extraPortMappings`, or ingress-nginx not ready | `kubectl get pods -n ingress-nginx` |
| Hostname does not resolve | Corporate DNS blocking `nip.io` (EA5) | `nslookup pr-1.127.0.0.1.nip.io` |
| 404 from ingress, not the app | Host in the Ingress object differs from the URL | `kubectl get ingress -n pr-N -o yaml` |
| 502 from ingress | App pod not ready — usually the database | `kubectl get pods -n pr-N` |
| No namespace appears after labelling | Polling interval, or the label filter | Check `requeueAfterSeconds`; `kubectl logs -n argocd deploy/argocd-applicationset-controller` |
| Application exists but will not sync | `CreateNamespace=true` missing | `kubectl get application preview-pr-N -n argocd -o yaml` |
| Pods `Pending` in a preview | Quota, or node out of resources | `kubectl describe quota -n pr-N`; then describe the node |
| Pod rejected after adding LimitRange | Default requests exceed the quota | Read the event **on the ReplicaSet**, not the Deployment |
| Workflow cannot push to GHCR | `packages: write` missing from `permissions:` | The workflow file |
| Argo CD cannot read the repository | Repository private, or URL wrong | Argo CD UI → Settings → Repositories |
| YAML parse errors on Windows-edited files | CRLF line endings | `git config --global core.autocrlf false` |
| Everything is slow | WSL memory cap too low | `~/.wslconfig` |

**General rule:** `kubectl describe` before `kubectl logs`. A pod that never started has no
logs, and describe shows the scheduling and image-pull events that explain why.

---

## 15. Routine operations

| Task | Command |
| --- | --- |
| List previews | `kubectl get ns \| grep '^pr-'` |
| Inspect one | `kubectl get all -n pr-42` |
| Its URL | `./scripts/preview-url.sh 42` |
| Force a reconcile | `kubectl annotate application preview-pr-42 -n argocd argocd.argoproj.io/refresh=hard --overwrite` |
| Find orphans | `python scripts/orphans.py` |
| Delete orphans | `python scripts/orphans.py --delete` |
| Full rebuild | `make reset && make up` |

`make reset && make up` is the acceptance test for NFR-05 and should be run at least once
before the MVP is called finished.
