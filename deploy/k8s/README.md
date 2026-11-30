# Kubernetes deployment

The whole stack runs on Kubernetes with [Kustomize](https://kustomize.io/), which is built into `kubectl` (`kubectl apply -k`).

```
deploy/k8s/
  base/                  API, worker, frontend, gateway, Redis, ClamAV, sandbox namespace + RBAC
  overlays/local/        + PostgreSQL and MinIO, development settings (minikube, kind, Docker Desktop)
  overlays/production/   registry images, Ingress, managed PostgreSQL + AWS S3
  components/autoscaled-workers/   0-50 workers started as jobs arrive (KEDA); used by both overlays
```

Both overlays need [KEDA](https://keda.sh) 2.12 or later in the cluster (see "Workers on demand").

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

## Workers on demand (0 to 50)

Training workers are not always on. The `autoscaled-workers` component replaces the worker Deployment with a KEDA `ScaledJob`:

- Every 5 seconds KEDA counts `training_jobs` with status `queued`, using the app's `DATABASE_URL`.
- For each queued job without a worker already starting, it creates a Kubernetes Job. At most 50 run at once, and none run while the queue is empty.
- Each Job runs `python worker/worker.py --once`. It claims one job (with the same atomic compare-and-set as the always-on worker), trains it in a sandbox pod, saves the result and exits.
- Because every worker exits after its own job, scaling down never interrupts training.

Install KEDA first: the official release manifest (`kubectl apply --server-side -f https://github.com/kedacore/keda/releases/download/v2.17.3/keda-2.17.3.yaml`) or its Helm chart. Change the ceiling with `maxReplicaCount` in `components/autoscaled-workers/scaledjob.yaml`, and keep the `aidso-sandbox` ResourceQuota (64 pods, 100 GiB) above it.

Capacity notes:
- 50 parallel trainings need about 50 x `AIDSO_SANDBOX_MEMORY_MB` (75 GiB at the default 1536) plus about 20 GiB for the workers themselves. Without that much spare capacity, use a cluster autoscaler; the production overlay allows sandbox pods 300 s to be scheduled.
- Each worker holds one or two database connections, so the database must allow about 100 of them.
- Starting from zero takes a few seconds, so the agent waits up to 240 s (`AIDSO_AGENT_WORKER_GRACE_SECONDS`) for a worker before reporting that none picked up its job.

Without KEDA, remove the `components:` entry from the overlay. The base's always-on worker Deployment comes back, and you scale it with `replicas`.

## Rate limiting

Requests that start training share a budget of `AIDSO_TRAINING_RATE_LIMIT` per client IP per minute (default 2, `0` turns it off). These are `POST /train`, `POST /agent/runs`, and project creation when it starts the agent. A request over the limit gets `429` with `Retry-After`.

- Counts live in Redis, so every API replica shares them.
- `AIDSO_TRUSTED_PROXY_HOPS` says how many proxies you control in front of the API: 1 for the gateway (base), 2 for the Ingress plus the gateway (production). The API reads the client from that many places from the right of `X-Forwarded-For`, so entries a client adds itself are ignored.

## Local cluster (minikube)

```powershell
# Calico enforces the sandbox NetworkPolicy; the default minikube network does not.
minikube start -p aidso --driver=docker --cni=calico --memory=5000 --cpus=4

docker build -t aidso-backend:local backend
docker build -f backend/Dockerfile.sandbox -t aidso-sandbox:local backend
docker build -t aidso-frontend:local frontend
minikube -p aidso image load aidso-backend:local aidso-sandbox:local aidso-frontend:local
kubectl apply --server-side -f https://github.com/kedacore/keda/releases/download/v2.17.3/keda-2.17.3.yaml
kubectl -n keda wait --for=condition=Available deploy --all --timeout=300s

kubectl apply -k deploy/k8s/overlays/local
kubectl -n aidso rollout status deploy/backend deploy/gateway
kubectl -n aidso port-forward svc/gateway 8081:80
```

Then open `http://localhost:8081`. Uploads go through the gateway to MinIO (`/aidso-runs`), so only the one port-forward is needed. The local overlay uses the development malware scanner instead of ClamAV, which needs about 2 GB of memory.

To rebuild after code changes, build straight into the cluster. `minikube image load` silently keeps an existing image with the same tag, so the old code would keep running:

```powershell
minikube -p aidso image build -t aidso-sandbox:local -f Dockerfile.sandbox backend   # sandbox or training code
minikube -p aidso image build -t aidso-backend:local backend                         # API or worker code
kubectl -n aidso rollout restart deploy/backend
```

New sandbox and worker pods use the new image by themselves.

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
4. Browsers upload datasets straight to S3 with a presigned POST, so give the bucket a CORS rule for your host (template: `deploy/s3-cors.example.json`) and the quarantine lifecycle rule (`deploy/s3-quarantine-lifecycle.json`).

This S3 path was verified on the local cluster in production mode against a real bucket: presigned upload, sandboxed training on autoscaled workers, champion and registered versions stored under `models/<project>/`, and model download.

Production uses `ENVIRONMENT=production`, which selects AWS S3 storage and turns off the demo account. Uploads are scanned by the in-cluster ClamAV, which only the API can reach. Training scales by itself, from 0 to 50 workers (see Workers on demand).
