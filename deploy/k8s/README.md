# Kubernetes deployment

The whole stack runs on Kubernetes with [Kustomize](https://kustomize.io/), which is built into `kubectl` (`kubectl apply -k`).

```
deploy/k8s/
  base/                  API, worker, frontend, gateway, Redis, ClamAV, sandbox namespace + RBAC
  overlays/local/        + PostgreSQL and MinIO, development settings (minikube, kind, Docker Desktop)
  overlays/production/   registry images, Ingress, managed PostgreSQL + AWS S3, 2 workers
```

## How the sandbox works on Kubernetes

Locally, the API and worker run each untrusted computation with `docker run`. Kubernetes nodes have no Docker socket (they run containerd), and mounting the node's runtime into a pod would give it control of the node. So with `AIDSO_SANDBOX_BACKEND=kubernetes` the broker (`backend/services/sandbox.py`) runs each operation as its own short-lived pod instead:

1. `kubectl run --attach --stdin` creates a pod in the `aidso-sandbox` namespace and streams the signed request to its stdin.
2. The pod runs the same `aidso-sandbox` image and protocol as Docker: it computes, writes an HMAC-signed response to stdout, and exits.
3. The broker verifies the response and deletes the pod. `activeDeadlineSeconds` deletes it anyway if the broker dies first.

| Docker backend | Kubernetes pod |
| :--- | :--- |
| `--network=none` | NetworkPolicy `sandbox-deny-all`: no ingress or egress (needs a CNI that enforces policies, such as Calico or Cilium) |
| `--read-only`, `--tmpfs /work /tmp` | `readOnlyRootFilesystem`, memory-backed `emptyDir` volumes |
| `--user=65532`, `--cap-drop=ALL`, `no-new-privileges` | `runAsUser: 65532`, `runAsNonRoot`, `capabilities.drop: [ALL]`, `allowPrivilegeEscalation: false`, `RuntimeDefault` seccomp |
| `--memory`, `--cpus` | equal requests and limits |
| wall-clock timeout + `docker rm -f` | the same timeout + `kubectl delete pod`, with `activeDeadlineSeconds` as a backstop |
| no environment from the host | no service account token, no service links, only the fixed job environment |
| `--pids-limit`, `--ulimit` | not available per pod; set the node's `podPidsLimit` if needed |

The `aidso-sandbox` namespace enforces the `restricted` Pod Security Standard, has a ResourceQuota (8 pods, 16 GiB), and holds no Secrets or Services. The broker's service account (`aidso-broker`) can only create, attach to and delete pods in that namespace. Even a compromised API could only start restricted, offline pods there.

For a stronger boundary than the shared node kernel, install gVisor or Kata Containers and set `AIDSO_SANDBOX_RUNTIME_CLASS` (for example `gvisor`) in `aidso-config`.

## Local cluster (minikube)

```powershell
# Calico enforces the sandbox NetworkPolicy; the default minikube network does not.
minikube start -p aidso --driver=docker --cni=calico --memory=5000 --cpus=4

docker build -t aidso-backend:local backend
docker build -f backend/Dockerfile.sandbox -t aidso-sandbox:local backend
docker build -t aidso-frontend:local frontend
minikube -p aidso image load aidso-backend:local aidso-sandbox:local aidso-frontend:local

kubectl apply -k deploy/k8s/overlays/local
kubectl -n aidso rollout status deploy/backend deploy/worker deploy/gateway
kubectl -n aidso port-forward svc/gateway 8081:80
```

Then open `http://localhost:8081`. Uploads go through the gateway to MinIO (`/aidso-runs`), so only the one port-forward is needed. The local overlay uses the development malware scanner instead of ClamAV, which needs about 2 GB of memory.

After changing sandbox or training code, rebuild `aidso-sandbox:local`, load it again, and new pods pick it up. After changing API or worker code, rebuild `aidso-backend:local`, load it, and run `kubectl -n aidso rollout restart deploy/backend deploy/worker`.

Real-cluster sandbox tests (from `backend/`, with `kubectl` pointed at the cluster):

```powershell
$env:AIDSO_TEST_KUBERNETES = '1'; $env:AIDSO_SANDBOX_NAMESPACE = 'aidso-sandbox'
python -m unittest tests.test_sandbox
```

## Production

1. Build and push the three images (`backend`, `frontend`, `sandbox`) to your registry, and set their names in `overlays/production/kustomization.yaml`. The sandbox image is referenced in `AIDSO_SANDBOX_IMAGE`, not a container field, so set it there too.
2. Create the Secret from `overlays/production/secrets.env.example` (the filled-in `secrets.env` is gitignored):
   ```powershell
   kubectl create namespace aidso
   kubectl -n aidso create secret generic aidso-secrets --from-env-file=deploy/k8s/overlays/production/secrets.env
   ```
3. Set your host in `ingress.yaml` and `CORS_ORIGINS`, then `kubectl apply -k deploy/k8s/overlays/production`.

Production uses `ENVIRONMENT=production`, which selects AWS S3 storage and turns off the demo account. Uploads are scanned by the in-cluster ClamAV, which only the API can reach. Scale training by adding worker replicas; each worker runs up to `AIDSO_SANDBOX_CONCURRENCY` sandbox pods at once, within the namespace quota.
