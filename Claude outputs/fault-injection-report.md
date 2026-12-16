# Fault-injection report: AIDSO on Kubernetes

**Date:** 2026-12-04. **Cluster:** local minikube `aidso` (Calico, KEDA 2.17.3), local overlay, branch `feat/autonomous-agent-and-redesign` @ 48cb94b.
**Method:** each fault was injected on purpose while a test client went through the gateway (`localhost:8081`), the same path a browser uses. The client signed up, uploaded, created projects, ran the agent, trained, predicted and downloaded. After each fault I recorded what the user would see, what Kubernetes did, and how the system recovered. I restored everything afterwards and checked it with a clean end-to-end run (agent completed in 28 s, F1 0.80).

Raw log: `scratchpad/chaos/observations.jsonl` (one JSON line per experiment).

## Summary

| # | Fault injected | System reaction | Verdict |
|---|---|---|---|
| 1 | Cold restart of the node | Backend exited once (255), Kubernetes restarted it, all healthy | ✅ Self-healed |
| 2 | PostgreSQL down | `/api/health` still said **ok**; every DB route a bare `500`; first request after recovery `500` | ⚠️ Recovers, but invisible and unfriendly |
| 3 | Redis down | Everything worked; rate limit and cache fell back in-process; run 44 s vs 28 s | ✅ Graceful |
| 4 | Object storage (MinIO) down | Presign still issued, upload `502`, create `500`, download leaks internal URL, registry says "missing" (`404`) | ⚠️ Recovers, poor errors, info leak |
| 5 | Malformed / hostile uploads (14 cases) | Most rejected clearly; some raw S3 XML, wrong status codes, formula cells accepted | ⚠️ Mostly good |
| 6 | Worker pod killed mid-training | Job stuck `running` until another job's worker cleaned it up; agent said "no error was recorded"; sandbox pod orphaned | ❌ Weakest area |
| 7 | Sandbox pod killed mid-training | Job failed in ~96 s, agent reported it, but with a misleading "failed to start / resource limits" message | ⚠️ Correct outcome, wrong message |
| 8 | API pod force-killed during an agent run | API back in 12 s; run marked failed ("server restarted"); training kept going and finished with no agent to register it | ⚠️ Safe, work orphaned |
| 9 | Corrupted model file (4 kinds) | predict/explain `503` with raw unpickle error; download served the corrupt bytes | ⚠️ Contained, no integrity check |
| 10 | Training code bug (KeyError injected in sandbox image) | Job failed in 16 s; agent report quoted the error | ✅ Good |
| 11 | Tampered sandbox prints a forged response | Rejected by HMAC check: `503 Sandbox returned an invalid or expired response` | ✅ Security control works |
| 12 | Sandbox image missing from the node | `ErrImageNeverPull`; gateway gave `504` at 60 s while the API waited 90 s | ⚠️ Timeout mismatch |
| 13 | Sandbox memory larger than the node (7000 MB) | Pod `Pending` (Insufficient memory) → same `504` at 60 s | ⚠️ Same mismatch |
| 14 | Invalid config value (memory 99999) | Rejected by code validation before any pod starts | ✅ Good |
| 15 | Invalid `AIDSO_TRAINING_RATE_LIMIT` (`-1`, `two`) | API started fine; every training request `500`; other routes fine | ⚠️ Fails late, not at startup |
| 16 | Broker RBAC RoleBinding deleted | Uploads/analysis `503` in 0.5 s, generic "failed to start" message; works again as soon as restored | ✅ Fails closed |
| 17 | Sandbox NetworkPolicy deleted | **Sandbox had network** (`network_blocked: False`) and the app kept running untrusted code | ❌ Silent security regression |
| 18 | KEDA operator scaled to 0 | Agent waited the 240 s grace, then a clear message; when KEDA came back the queued job trained anyway, after the agent had given up | ⚠️ Clear, but work orphaned |
| 19 | Single API replica restarted for a config change | Brief window of raw nginx `502` even after health said 200 | ⚠️ Downtime on each deploy |

**Overall:** the security boundaries held: HMAC, RBAC failing closed, owner checks, the malware scanner, and the PNG and size checks. Nothing crashed permanently, and every component recovered without manual repair once the fault was removed. The weak spots are (a) **work tracking when a process dies** (stuck or orphaned jobs), (b) **observability**: health checks that don't check dependencies and nothing that notices a missing NetworkPolicy, and (c) **error quality**: bare 500s, raw library or S3 messages, internal URLs.

## Details

### 1. Cold restart
The backend exited once with code 255 after the node restart (its dependencies weren't up yet). Kubernetes restarted it and every pod became Ready. No action was needed.

### 2. Database outage (`postgres` scaled to 0)
- `/api/health` → `200 {"status":"ok"}` during the whole outage. The liveness and readiness probes don't touch the DB, so Kubernetes and any load balancer still sent traffic to a pod that couldn't serve.
- get project, list projects, login and train → `500 Internal Server Error` (plain text, no JSON detail).
- After Postgres came back, the first request was a `500` and the following ones `200`. The stale pooled connection is only discarded after it fails, because the engine has no `pool_pre_ping`.
- No pod restarts. The worker jobs were unaffected because none were running.

### 3. Redis outage
Everything still worked: signup, cached EDA, agent chat, rate-limited train, a full agent run (44 s vs a 28 s baseline). The logs show `Rate limit falling back to in-process counts` and Redis GET/SET errors. **Caveat:** with more than one API replica, the in-process fallback means each replica counts on its own, so the per-IP limit becomes the limit times the number of replicas during an outage.

### 4. Object storage outage (`minio` scaled to 0)
| Action | Response |
|---|---|
| Presigned upload URL | `200`, still issued |
| Browser upload to storage | nginx `502 Bad Gateway` (HTML) |
| Create project | `500` bare |
| Download champion model | `500` with `Could not connect to the endpoint URL: "http://minio:9000/aidso-runs/models/..."` (**internal host and bucket leaked**) |
| Download registered v1 | `404 The model file for this version is missing from storage` (**misleading**: the file exists, storage is down) |
| Train | accepted (`queued`), then the job failed with the same internal URL in its error |

Everything recovered as soon as MinIO returned.

### 5. Malformed and hostile uploads (agent off)
| Input | Result |
|---|---|
| Empty file | `400` **raw S3 XML** `EntityTooSmall`, bucket name shown |
| Header only / one row / missing target / constant target | `400` clear messages (~9 s each, the sandbox does the analysis) |
| PNG renamed `.csv` | `400 Detected PNG Image binary signature` |
| EICAR test string | `400 Dataset rejected by malware scanner` |
| `.txt` extension | `400` |
| Formula cells (`=cmd\|...`, `+SUM(...)`) | **accepted**: CSV-injection risk when the data is exported and opened in Excel |
| Ragged rows | `503` "Isolated computation failed: Error tokenizing data..." (user error reported as a server error) |
| latin-1 text | `503` "'utf-8' codec can't decode..." (non-UTF-8 files unsupported, wrong status) |
| `../../etc/passwd.csv` | sanitized to `passwd.csv` under a random key ✅ |
| 5,000 columns | `400` column-limit message ✅ |
| 49.4 MiB | `400` row limit (100k) ✅ |
| 50.3 MiB | `400` **raw S3 XML** `EntityTooLarge`, bucket name shown |

### 6. Worker pod killed mid-training (KEDA worker)
- The worker pod was killed while its sandbox train pod ran. The Kubernetes Job showed `Failed 0/1` and was **not retried**.
- The DB job stayed `running`, and the agent stayed `running` and kept waiting, for 5+ minutes.
- It was only cleaned up when **another** training request started a new worker, whose startup stale-job cleanup marked it failed (8 s later, with the threshold lowered to 2 min for the test). In production the threshold is 45 min, and **cleanup only happens when another job arrives**. On a quiet system the job and agent run stay "running" indefinitely.
- The cleanup sets no error, so the agent reported `Training job #15 failed: no error was recorded`.
- The killed worker's sandbox pod was left in the namespace (`Completed`, never deleted). Two more such pods from earlier days were also present. Completed pods don't use quota, but they pile up.

### 7. Sandbox pod force-deleted mid-training
The worker noticed, failed the job in ~96 s, and the agent reported it with the execution log. The message was `Sandbox failed to start or exceeded its resource limits. Check the execution host and sandbox image.`, the same message used for RBAC errors and OOM. That misleads anyone debugging.

### 8. API pod force-killed during an agent run
- The API was back in 12 s. On startup, `recover_interrupted_runs` marked the run failed: "The server restarted while this run was in progress." This is correct and clear.
- The training job (#19) it had queued kept going and **completed**, but no agent was left to register the model or write the report. The same happened in experiment 18 (job #18). Result: models trained with nobody told, and a project whose last agent run says "failed" while it has a fresh champion.

### 9. Corrupted model artifact
I replaced the champion `.pkl` in MinIO with random bytes, a truncated pickle, a pickle of a dict, and an empty object:
- predict and explain → `503 Isolated computation failed: invalid load key / pickle data was truncated / 'dict' object has no attribute 'named_steps' / Ran out of input`. Unpickling ran inside the sandbox, so even a malicious pickle stays contained. ✅
- download → `200` with the corrupt bytes (4096, 108335, 31 and 0 bytes). No checksum is stored or verified.
- After restoring, explain worked again. Side note: predict then asked for `customerID`, so the model expects the ID column as an input.

### 10. Bug injected into the training code
Built `aidso-sandbox:broken`, which raises `KeyError('injected_bug_feature_matrix')` in the train branch. The job failed in 16 s, and the agent's report and failed step quoted `'injected_bug_feature_matrix'`. ✅

### 11. Forged sandbox response
Built `aidso-sandbox:garbage`, which ignores the request and prints `{"ok": true, "result": {"hacked": 1}, "signature": "forged"}`. The broker rejected it: `503 Sandbox returned an invalid or expired response`. ✅

### 12–13. Sandbox can't start (missing image / too much memory)
- Missing image: pod `ErrImageNeverPull`. Memory 7000 MB: pod `Pending`, `0/1 nodes are available: Insufficient memory`.
- In both cases the user got an **nginx `504 Gateway Time-out` (HTML) at 60 s**. The gateway uses nginx's default 60 s `proxy_read_timeout`, while the API waits up to `AIDSO_SANDBOX_POD_START_TIMEOUT` = 90 s, so the API's clear error never reaches the user.
- The pods were deleted afterwards (broker delete and `activeDeadlineSeconds`). Nothing leaked.

### 14–15. Invalid configuration
- `AIDSO_SANDBOX_MEMORY_MB=99999` is rejected by `_limits()` ("Invalid sandbox resource limits"). ✅
- `AIDSO_TRAINING_RATE_LIMIT=-1` or `two`: the API started and reported healthy, then every training request returned `500` (ValueError at request time). It should fail at startup, so the rollout stops on the bad config.

### 16. Broker RBAC removed
Creating the RoleBinding back fixed it immediately, with no restart. Until then, uploads and analysis failed fast (`503`, 0.5 s) with the generic "failed to start" message. Fails closed ✅. The message hides the real cause (`Forbidden`).

### 17. NetworkPolicy removed (negative control)
The probe went `network_blocked: True` → **`False`** → `True` after restore. With the policy gone, the app kept running untrusted computations in sandboxes with network access, and an upload still succeeded with `200`. Nothing warned. This also happens with any CNI that doesn't enforce policies (minikube's default network, for example).

### 18. KEDA down
The agent waited exactly the 240 s grace, then said: *"Training job #18 is still queued and the training worker is not running. Start the worker (python worker/worker.py), then run the agent again."* That's clear, but the hint is wrong on Kubernetes (there it's KEDA or the ScaledJob). When KEDA came back, the job left the queue within 26 s and trained (see 8: orphaned).

### 19. Rolling restart with one replica
Right after a config-change rollout, a request got nginx `502` even though `/api/health` had just returned 200 (the old pod's endpoint was going away). With one backend replica and no PodDisruptionBudget, every deploy has a short outage.

## Recommended fixes (by priority)

1. **Fail closed on lost sandbox isolation (17).** Before running untrusted code, the broker or a periodic check should run `probe` and refuse if `network_blocked` is false. Expose it in a readiness check too.
2. **Reliable job lifecycle (6, 8, 18).**
   - Add a worker heartbeat per job (`training_jobs.heartbeat_at`) and a reaper that runs on a schedule (a CronJob or the API's startup or periodic task), not only when another worker starts.
   - Always write an error when reaping ("worker stopped unexpectedly").
   - Delete the sandbox pod when reaping (label it with the job id).
   - When an agent run fails or is cancelled, cancel its queued job, or let the agent re-attach to a running job after an API restart.
3. **Health checks that mean something (2).** Make readiness check the DB (`SELECT 1`) and storage. Keep liveness cheap. Add `pool_pre_ping=True` to the engine.
4. **Align timeouts (12–13).** Make the long operations async (return 202 and poll), or set the gateway's `proxy_read_timeout` above the sandbox start plus run time for those routes.
5. **Error hygiene (2, 4, 5, 7, 16).**
   - Add a global handler that returns JSON `{"detail": ...}` with a request id instead of bare 500s.
   - Map storage outages to `503 Storage unavailable`, and never include endpoint URLs or bucket names.
   - Translate S3 XML errors (`EntityTooSmall/TooLarge`) into friendly 400s in the upload flow.
   - Return `400` (not `503`) for CSV parse and encoding errors, and try `latin-1`/`cp1252` when UTF-8 fails.
   - Split the sandbox error into "could not start (image, permission, scheduling)", "killed / out of memory" and "timed out".
6. **Validate config at startup (15).** Parse `AIDSO_TRAINING_RATE_LIMIT`, `TRUSTED_PROXY_HOPS` and the sandbox settings on import, and crash on bad values so Kubernetes keeps the old pods.
7. **Model integrity (9).** Store a SHA-256 with each model and registry version, and verify it on download and before predict.
8. **CSV injection (5).** Escape leading `= + - @` (tab or `'` prefix) when exporting datasets. Optionally flag them on upload.
9. **Availability (19).** Run 2 backend replicas, add a PodDisruptionBudget, and set the presign endpoint to fail when storage is unreachable.
10. **Docs and messages.** The agent's "start the worker" hint should mention KEDA on Kubernetes. Note in the README that the Redis fallback multiplies the rate limit by the number of replicas.

## Cluster state after testing
- Restored with `kubectl apply -k deploy/k8s/overlays/local` plus a backend restart: rate limit `2`, stale threshold `45` min, sandbox image `aidso-sandbox:local`, memory `1536`.
- RoleBinding, NetworkPolicy and KEDA are in place. No sandbox pods are left.
- The test images `aidso-sandbox:broken` and `aidso-sandbox:garbage` are still in the minikube node (harmless; `minikube -p aidso image rm` removes them).
- Test projects created by `chaos_*` users remain in the local database.
- The corrupted model was restored from a backup and verified (explain `200`).
- No code was changed and nothing was committed.

## Fixes applied and re-verified (2026-12-04)

Rebuilt images, redeployed to the local cluster and re-ran the failed experiments.

| # | Finding | Fix | Re-run result |
|---|---|---|---|
| 17 | NetworkPolicy deleted → sandbox had network | Sandbox checks its own network before running; broker refuses signed answers without `network_blocked: true` | Creation refused in 4 s with an isolation message; works again after the policy is restored |
| 8 | API pod killed → run failed, training orphaned | LangGraph checkpoints in the DB (written synchronously), 30 s run leases, per-call side-effect log, request keys on training and registration | Surviving replica resumed at `wait_for_training`; run completed with **1** training job and **1** registered version (`resumes=1`) |
| 6 | Worker killed → job stuck, sandbox pod orphaned | 15 s job heartbeat, reaper (every API replica, every 15 s) requeues after 90 s, fails after 3 attempts; sandbox pods labelled with the job id and deleted | Requeued after 80 s, orphaned sandbox pod deleted, retry completed; timeline shows "Training Requeued" |
| 12–13 | Gateway 504 at 60 s | Gateway timeouts 240 s; project creation is async (`Prefer: respond-async` → 202 + polling with real stages) | Creation returns 202 at once; client polls `/api/projects/creations/{id}` |
| 2 | DB down: health "ok", bare 500s, first request after recovery 500 | `/api/ready` checks the DB (readiness probe); JSON 503 with request id; `pool_pre_ping` | `/api/projects` → JSON 503; ready → 503; first request after recovery → 200 |
| 4 | Storage down: presign issued, internal URL leaked, "missing" 404 | Typed storage errors (unavailable 503 / missing 404 / corrupted 409), no silent local fallback, presign checks the bucket | Presign 503, download 503, no hostnames or buckets; ready stays 200 with `storage: unavailable` |
| 5 | Ragged rows / latin-1 → 503 | Parser and decoding errors are input errors (400); CSV read tries UTF-8, cp1252, latin-1 | latin-1 file accepted; ragged rows → `error_kind: input` with the parser message |
| 5 | Formula cells exported as-is | CSV exports prefix `= + - @` text cells with `'` (numbers untouched) | Unit-tested |
| 7 | One generic sandbox failure message | Causes named: image missing, RBAC, no capacity, OOM, deadline, pod stopped | Unit-tested |
| 9 | Corrupt model served/used | SHA-256 sidecar on every model upload, verified on every download (409 on mismatch) | Unit-tested |
| 15 | Bad rate-limit config → 500 at request time | All numeric/choice settings validated at startup; process exits with every problem listed | Unit-tested |
| 19 | One replica → 502 on rollout | 2 replicas, surge-only rollout, PDB, 10 s preStop; migrations serialised with a Postgres advisory lock (two replicas raced on `CREATE TABLE` at first) | Rollouts complete with 0 restarts |

Not addressed: during a Redis outage each replica rate-limits on its own (limit × replicas). When the DB is down for more than 30 s, both backend pods become unready and the gateway answers 502 instead of the JSON 503.
