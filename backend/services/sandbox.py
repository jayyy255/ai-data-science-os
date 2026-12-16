"""Trusted execution broker. No cloud/database credentials enter an execution container.

Two interchangeable backends run the same single-use stdin/stdout protocol:
  docker      `docker run -i` on a private Docker host (local development, a single VM).
  kubernetes  `kubectl run -i` creates one short-lived pod per operation (Kubernetes clusters,
              whose nodes run containerd and have no Docker socket to mount).
Select one with AIDSO_SANDBOX_BACKEND (default: docker).
"""
import base64
import hashlib
import hmac
import json
import os
import re
import secrets
import subprocess
import threading
import time
import uuid

OPERATIONS = frozenset({'train', 'predict', 'explain', 'champion', 'profile', 'validate_csv', 'impute', 'transform', 'monitor', 'probe', 'generate_synthetic'})
MAX_INPUT = 72 * 1024 * 1024
MAX_OUTPUT = 96 * 1024 * 1024
MAX_LOG = 256 * 1024
_slots = threading.BoundedSemaphore(max(1, min(4, int(os.getenv('AIDSO_SANDBOX_CONCURRENCY', '1')))))


class SandboxError(RuntimeError):
    pass


def redact(text):
    text = str(text)
    for key, value in os.environ.items():
        if any(word in key for word in ('SECRET', 'TOKEN', 'PASSWORD', 'API_KEY', 'DATABASE_URL', 'AWS_ACCESS_KEY')) and len(value) >= 6:
            text = text.replace(value, '[REDACTED]')
    text = re.sub(r'(?i)(postgres(?:ql)?(?:\+\w+)?://)[^\s]+', r'\1[REDACTED]', text)
    text = re.sub(r'(AIza[\w-]{25,}|AKIA[A-Z0-9]{16}|sk-[\w-]{25,})', '[REDACTED]', text)
    text = re.sub(r'(?i)\b(password|passwd|secret|api[_-]?key|access[_-]?token|authorization)\s*[:=]\s*(?:bearer\s+)?[^\s,;]+', r'\1=[REDACTED]', text)
    return text


def backend():
    name = os.getenv('AIDSO_SANDBOX_BACKEND', 'docker').strip().lower()
    if name not in ('docker', 'kubernetes'):
        raise SandboxError('AIDSO_SANDBOX_BACKEND must be docker or kubernetes')
    return name


def docker_environment():
    # Explicit Docker client allowlist, not a copy of the application environment.
    allowed = ('PATH', 'SystemRoot', 'WINDIR', 'USERPROFILE', 'HOME', 'APPDATA', 'LOCALAPPDATA',
               'TEMP', 'TMP', 'DOCKER_HOST', 'DOCKER_CONTEXT', 'DOCKER_CONFIG', 'DOCKER_TLS_VERIFY', 'DOCKER_CERT_PATH')
    return {key: os.environ[key] for key in allowed if key in os.environ}


def kubectl_environment():
    # In-cluster kubectl needs only the API service host/port (plus the mounted service account
    # token); KUBECONFIG covers a broker running outside the cluster. Nothing else is inherited.
    allowed = ('PATH', 'SystemRoot', 'WINDIR', 'USERPROFILE', 'HOME', 'APPDATA', 'LOCALAPPDATA', 'TEMP', 'TMP',
               'KUBECONFIG', 'KUBERNETES_SERVICE_HOST', 'KUBERNETES_SERVICE_PORT')
    return {key: os.environ[key] for key in allowed if key in os.environ}


def client_environment():
    return kubectl_environment() if backend() == 'kubernetes' else docker_environment()


def _limits():
    memory = int(os.getenv('AIDSO_SANDBOX_MEMORY_MB', '1536'))
    cpu = float(os.getenv('AIDSO_SANDBOX_CPUS', '1'))
    if not 256 <= memory <= 8192 or not .1 <= cpu <= 8:
        raise SandboxError('Invalid sandbox resource limits')
    return os.getenv('AIDSO_SANDBOX_IMAGE', 'aidso-sandbox:local'), memory, cpu


# Same environment for both backends: a scratch HOME and single-threaded numeric libraries.
JOB_ENV = {'HOME': '/work', 'TMPDIR': '/work', 'NUMBA_CACHE_DIR': '/work/numba', 'OMP_NUM_THREADS': '1',
           'OPENBLAS_NUM_THREADS': '1', 'MKL_NUM_THREADS': '1', 'NUMEXPR_NUM_THREADS': '1',
           'LOKY_MAX_CPU_COUNT': '1', 'PYTHONUNBUFFERED': '1', 'PYTHONDONTWRITEBYTECODE': '1'}


def docker_command(name, timeout):
    image, memory, cpu = _limits()
    return ['docker', 'run', '--rm', '--init', '-i', '--pull=never', '--name', name,
            '--network=none', '--read-only', '--user=65532:65532', '--cap-drop=ALL',
            '--security-opt=no-new-privileges:true', '--pids-limit=64', f'--cpus={cpu}',
            f'--memory={memory}m', f'--memory-swap={memory}m',
            '--ulimit=nofile=128:128', '--ulimit=core=0:0', f'--ulimit=cpu={timeout}:{timeout + 1}',
            '--tmpfs=/work:rw,noexec,nosuid,nodev,size=256m,mode=1777',
            '--tmpfs=/tmp:rw,noexec,nosuid,nodev,size=64m,mode=1777',
            *[f'--env={key}={value}' for key, value in JOB_ENV.items()], image]


# The deny-all NetworkPolicy in deploy/k8s selects pods by these labels.
SANDBOX_LABELS = {'app.kubernetes.io/name': 'aidso', 'app.kubernetes.io/component': 'sandbox-job'}


def kubernetes_namespace():
    namespace = os.getenv('AIDSO_SANDBOX_NAMESPACE', '').strip()
    if not namespace:
        try:
            with open('/var/run/secrets/kubernetes.io/serviceaccount/namespace', encoding='utf-8') as handle:
                namespace = handle.read().strip()
        except OSError:
            namespace = 'default'
    if not re.fullmatch(r'[a-z0-9]([-a-z0-9]{0,61}[a-z0-9])?', namespace):
        raise SandboxError('Invalid sandbox namespace')
    return namespace


def pod_start_timeout():
    seconds = int(os.getenv('AIDSO_SANDBOX_POD_START_TIMEOUT', '90'))
    if not 5 <= seconds <= 600:
        raise SandboxError('Invalid sandbox pod start timeout')
    return seconds


def startup_allowance():
    """Seconds a backend may spend before the job starts. Pods are scheduled; containers are not."""
    return pod_start_timeout() if backend() == 'kubernetes' else 0


def kubernetes_pod(timeout):
    """Pod spec with the same boundaries as docker_command.

    Network isolation comes from the NetworkPolicy that selects SANDBOX_LABELS and denies all
    ingress and egress. The pod mounts no service account token, sees no service environment
    variables, and is deleted by the broker after every operation (activeDeadlineSeconds is the
    backstop if the broker dies first).
    """
    image, memory, cpu = _limits()
    pull_policy = os.getenv('AIDSO_SANDBOX_IMAGE_PULL_POLICY', 'IfNotPresent')
    if pull_policy not in ('Always', 'IfNotPresent', 'Never'):
        raise SandboxError('Invalid sandbox image pull policy')
    resources = {'cpu': f'{cpu:g}', 'memory': f'{memory}Mi', 'ephemeral-storage': '64Mi'}
    spec = {
        'restartPolicy': 'Never',
        'activeDeadlineSeconds': timeout + pod_start_timeout(),
        'terminationGracePeriodSeconds': 0,
        'automountServiceAccountToken': False,
        'enableServiceLinks': False,
        'hostNetwork': False, 'hostPID': False, 'hostIPC': False,
        'securityContext': {'runAsNonRoot': True, 'runAsUser': 65532, 'runAsGroup': 65532,
                            'seccompProfile': {'type': 'RuntimeDefault'}},
        'containers': [{
            'name': 'job', 'image': image, 'imagePullPolicy': pull_policy,
            'stdin': True, 'stdinOnce': True, 'tty': False,
            'env': [{'name': key, 'value': value} for key, value in JOB_ENV.items()],
            'resources': {'requests': resources, 'limits': resources},
            'securityContext': {'allowPrivilegeEscalation': False, 'privileged': False,
                                'readOnlyRootFilesystem': True, 'capabilities': {'drop': ['ALL']}},
            'volumeMounts': [{'name': 'work', 'mountPath': '/work'}, {'name': 'tmp', 'mountPath': '/tmp'}],
        }],
        # Memory-backed scratch space, like the Docker backend's tmpfs mounts.
        'volumes': [{'name': 'work', 'emptyDir': {'medium': 'Memory', 'sizeLimit': '256Mi'}},
                    {'name': 'tmp', 'emptyDir': {'medium': 'Memory', 'sizeLimit': '64Mi'}}],
    }
    runtime_class = os.getenv('AIDSO_SANDBOX_RUNTIME_CLASS', '').strip()
    if runtime_class:  # e.g. gvisor or kata, for a stronger boundary than the shared node kernel
        spec['runtimeClassName'] = runtime_class
    return {'apiVersion': 'v1', 'kind': 'Pod', 'metadata': {'labels': pod_labels()}, 'spec': spec}


def pod_labels():
    """SANDBOX_LABELS, plus the training job id when a worker runs one, so the job reaper can remove pods a dead worker left."""
    labels = dict(SANDBOX_LABELS)
    job = os.getenv('AIDSO_SANDBOX_JOB_LABEL', '')
    if job.isdigit():
        labels['aidso.dev/training-job'] = job
    return labels


def kubernetes_command(name, timeout):
    image = _limits()[0]
    labels = ','.join(f'{key}={value}' for key, value in pod_labels().items())
    return ['kubectl', f'--namespace={kubernetes_namespace()}', 'run', name, f'--image={image}',
            '--restart=Never', '--attach', '--stdin', '--quiet', f'--labels={labels}',
            f'--pod-running-timeout={pod_start_timeout()}s', '--override-type=merge',
            '--overrides=' + json.dumps(kubernetes_pod(timeout), separators=(',', ':'))]


def execution_command(name, timeout):
    return kubernetes_command(name, timeout) if backend() == 'kubernetes' else docker_command(name, timeout)


def revoke_command(name):
    if backend() == 'kubernetes':
        return ['kubectl', f'--namespace={kubernetes_namespace()}', 'delete', 'pod', name,
                '--ignore-not-found', '--wait=false', '--grace-period=0', '--force']
    return ['docker', 'rm', '-f', name]


def readiness_command():
    """A cheap check that this broker can start executions (used by the worker's /ready probe)."""
    if backend() == 'kubernetes':
        return ['kubectl', f'--namespace={kubernetes_namespace()}', 'auth', 'can-i', 'create', 'pods/attach']
    return ['docker', 'image', 'inspect', _limits()[0]]


def _execute(command, request, name, timeout):
    env = client_environment()
    try:
        process = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env)
    except OSError as error:
        if backend() == 'kubernetes':
            raise SandboxError('Kubernetes sandbox is unavailable. Install kubectl in the broker image and grant it the sandbox Role.') from error
        raise SandboxError('Docker sandbox is unavailable. Configure a Docker execution host and build Dockerfile.sandbox.') from error
    buffers = [bytearray(), bytearray()]
    exceeded = threading.Event()

    def drain(stream, index, limit):
        while True:
            chunk = stream.read(8192)
            if not chunk:
                break
            if len(buffers[index]) + len(chunk) > limit:
                exceeded.set()
                break
            buffers[index].extend(chunk)

    def feed():
        try:
            process.stdin.write(request)
            process.stdin.close()
        except (OSError, ValueError):
            pass

    threads = [threading.Thread(target=drain, args=(process.stdout, 0, MAX_OUTPUT), daemon=True),
               threading.Thread(target=drain, args=(process.stderr, 1, MAX_LOG), daemon=True),
               threading.Thread(target=feed, daemon=True)]
    for thread in threads:
        thread.start()
    deadline = time.monotonic() + timeout + startup_allowance()
    try:
        while process.poll() is None:
            if exceeded.is_set():
                raise SandboxError('Sandbox exceeded its output/log limit')
            if time.monotonic() > deadline:
                raise SandboxError('Sandbox execution exceeded its wall-clock time limit')
            exceeded.wait(.05)
        for thread in threads:
            thread.join(timeout=2)
        if exceeded.is_set():
            raise SandboxError('Sandbox exceeded its output/log limit')
        if process.returncode:
            # Do not expose host details, credentials, or raw library logs to clients: name the cause only.
            raise SandboxError(failure_cause(process.returncode, bytes(buffers[1]), name))
        return bytes(buffers[0]), bytes(buffers[1])
    finally:
        # A killed CLI does not kill its container or pod: always explicitly revoke the execution.
        try:
            subprocess.run(revoke_command(name), env=env, stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL, timeout=15, check=False)
        except (OSError, subprocess.TimeoutExpired):
            pass
        if process.poll() is None:
            process.kill()
        process.wait(timeout=5)
        for thread in threads:
            thread.join(timeout=2)
        for stream in (process.stdin, process.stdout, process.stderr):
            stream.close()


# What the CLI prints when a pod cannot run, mapped to a cause an operator can act on.
FAILURE_CAUSES = (
    (('errimageneverpull', 'errimagepull', 'imagepullbackoff', 'invalidimagename', 'no such image', 'unable to find image'),
     'The sandbox image is not available on the node. Build or pull the sandbox image (AIDSO_SANDBOX_IMAGE) and retry.'),
    (('forbidden', 'cannot create resource', 'permission denied', 'unauthorized'),
     'The service is not allowed to start sandbox pods. Check the sandbox Role and RoleBinding.'),
    (('insufficient memory', 'insufficient cpu', 'unschedulable', "didn't match", 'timed out waiting for the condition', 'pod-running-timeout'),
     'No node had room to start the sandbox in time (not enough free memory or CPU). Lower AIDSO_SANDBOX_MEMORY_MB or add capacity.'),
    (('oomkilled', 'out of memory', 'exit code 137', 'exit status 137'),
     'The computation ran out of memory inside the sandbox. Use a smaller dataset or raise AIDSO_SANDBOX_MEMORY_MB.'),
    (('deadlineexceeded', 'deadline exceeded'),
     'The sandbox reached its time limit before finishing.'),
    (('not found', 'was deleted', 'terminated', 'connection reset', 'error from server'),
     'The sandbox pod stopped before it answered (it was deleted, evicted or its node failed). Retry the operation.'),
)


# Exceptions raised by bad files rather than by the platform: reported as 400, not 503.
INPUT_ERRORS = ('ValueError', 'TypeError', 'KeyError', 'ParserError', 'EmptyDataError', 'UnicodeDecodeError', 'UnicodeError', 'DtypeWarning')


def failure_cause(returncode, stderr, name=''):
    """A specific, safe reason for a failed execution. The raw CLI output stays in the server log."""
    text = stderr.decode('utf-8', errors='replace').lower()
    if returncode in (137, -9) and 'oomkilled' not in text:
        text += ' exit code 137'
    print(f'Sandbox execution {name} failed with exit code {returncode}: {redact(text)[-600:]}')
    for needles, cause in FAILURE_CAUSES:
        if any(needle in text for needle in needles):
            return cause
    return 'The sandbox failed to start or stopped unexpectedly. Check the sandbox image and the execution host.'


def run_operation(operation, payload=None, files=None, with_audit=False):
    if not _slots.acquire(timeout=5):
        raise SandboxError('Sandbox is busy. Retry after the current operation finishes.')
    try:
        return _run_operation(operation, payload, files, with_audit)
    finally:
        _slots.release()


def _run_operation(operation, payload=None, files=None, with_audit=False):
    if operation not in OPERATIONS:
        raise ValueError('Unsupported sandbox operation')
    files = files or {}
    if sum(len(value) for value in files.values()) > MAX_INPUT:
        raise ValueError('Sandbox input exceeds its size limit')
    if any(not re.fullmatch(r'[a-z0-9_.-]{1,64}', key) for key in files):
        raise ValueError('Invalid sandbox input filename')
    timeout = int(os.getenv('AIDSO_SANDBOX_TRAIN_TIMEOUT', '900') if operation == 'train'
                  else os.getenv('AIDSO_SANDBOX_TIMEOUT', '120'))
    if not 1 <= timeout <= 3600:
        raise SandboxError('Invalid sandbox timeout')
    job_id = uuid.uuid4().hex
    credential = secrets.token_urlsafe(32)
    # A pod may spend part of its window being scheduled; the credential covers that time too.
    expires_at = time.time() + timeout + startup_allowance()
    body = {'job_id': job_id, 'operation': operation, 'payload': payload or {}, 'expires_at': expires_at,
            'files': {key: base64.b64encode(value).decode('ascii') for key, value in files.items()}}
    body_bytes = json.dumps(body, allow_nan=False, separators=(',', ':')).encode()
    digest = hashlib.sha256(body_bytes).hexdigest()
    request = json.dumps({'body': body, 'credential': credential, 'request_digest': digest}).encode()
    if len(request) > MAX_INPUT * 2:
        raise ValueError('Sandbox request exceeds its size limit')
    name = 'aidso-job-' + job_id
    command = execution_command(name, timeout)
    started = time.monotonic()
    raw, logs = _execute(command, request, name, timeout)
    try:
        response = json.loads(raw)
        signature = response.pop('signature')
        expected = hmac.new(credential.encode(), json.dumps(response, sort_keys=True, separators=(',', ':')).encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(signature, expected) or response.get('job_id') != job_id or response.get('request_digest') != digest:
            raise ValueError('Invalid sandbox response binding')
        if time.time() > expires_at:
            raise ValueError('Sandbox credential expired')
    except (ValueError, KeyError, TypeError) as error:
        raise SandboxError('Sandbox returned an invalid or expired response') from error
    # Every execution proves from the inside that it had no network; anything else is refused.
    if response.get('network_blocked') is not True:
        print(f'SECURITY: sandbox execution {job_id} ({operation}) could reach the network or did not check; its result was discarded.')
        raise SandboxError('Sandbox isolation check failed: the sandbox could reach the network, so the computation was refused. '
                           'Check that the sandbox NetworkPolicy exists and the cluster enforces it.')
    # Credential lives only for this invocation and is never persisted or returned.
    safe_log = redact(logs.decode('utf-8', errors='replace').replace(credential, '[REDACTED]'))[-12000:]
    credential = None
    audit = {'execution_id': job_id, 'operation': operation, 'backend': backend(),
             'duration_seconds': round(time.monotonic() - started, 3), 'credential_revoked': True,
             'credential_expires_at': expires_at, 'network': 'none (checked inside the sandbox)', 'read_only_root': True,
             'memory_mb': int(os.getenv('AIDSO_SANDBOX_MEMORY_MB', '1536')),
             'cpus': float(os.getenv('AIDSO_SANDBOX_CPUS', '1')),
             'log_tail': safe_log}
    if not response.get('ok'):
        if response.get('error_type') in INPUT_ERRORS:
            error = ValueError(redact(response.get('error', 'Invalid input'))[:1000])
        else:
            error = SandboxError('Isolated computation failed: ' + redact(response.get('error', 'Execution failed'))[:1000])
        error.audit = audit
        raise error
    result = response['result']
    artifacts = {}
    for key, value in response.get('artifacts', {}).items():
        if not re.fullmatch(r'[a-z0-9_.-]{1,64}', key):
            raise SandboxError('Invalid sandbox artifact name')
        artifacts[key] = base64.b64decode(value, validate=True)
    return (result, artifacts, audit) if with_audit else result
