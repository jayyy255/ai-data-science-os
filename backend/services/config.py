"""Check numeric settings once at startup, so a bad value stops the rollout instead of failing requests.

Kubernetes keeps the old pods serving when a new pod exits during startup; a value that only blew up
at request time (the old behaviour for AIDSO_TRAINING_RATE_LIMIT) let a broken release go live.
"""
import os

# name: (type, default, minimum, maximum)
SETTINGS = {
    'AIDSO_TRAINING_RATE_LIMIT': (int, '2', 0, 1000),
    'AIDSO_TRUSTED_PROXY_HOPS': (int, '0', 0, 5),
    'AIDSO_SANDBOX_CONCURRENCY': (int, '1', 1, 4),
    'AIDSO_SANDBOX_MEMORY_MB': (int, '1536', 256, 8192),
    'AIDSO_SANDBOX_CPUS': (float, '1', 0.1, 8),
    'AIDSO_SANDBOX_TIMEOUT': (int, '120', 1, 3600),
    'AIDSO_SANDBOX_TRAIN_TIMEOUT': (int, '900', 1, 3600),
    'AIDSO_SANDBOX_POD_START_TIMEOUT': (int, '90', 5, 600),
    'AIDSO_SANDBOX_NETWORK_CHECK_TIMEOUT': (float, '0.5', 0.1, 10),
    'AIDSO_AGENT_LEASE_SECONDS': (int, '30', 5, 600),
    'AIDSO_AGENT_SWEEP_SECONDS': (float, '15', 0, 3600),
    'AIDSO_AGENT_WORKER_GRACE_SECONDS': (float, '45', 5, 3600),
    'AIDSO_JOB_HEARTBEAT_SECONDS': (float, '15', 1, 600),
    'AIDSO_JOB_STALE_SECONDS': (float, '90', 10, 7200),
    'AIDSO_JOB_MAX_ATTEMPTS': (int, '3', 1, 10),
    'AIDSO_CREATION_STALE_SECONDS': (float, '600', 60, 86400),
}
CHOICES = {
    'AIDSO_SANDBOX_BACKEND': ('docker', 'kubernetes'),
    'AIDSO_SANDBOX_IMAGE_PULL_POLICY': ('Always', 'IfNotPresent', 'Never'),
    'ENVIRONMENT': ('local', 'production', 'staging'),
}
DEFAULT_CHOICES = {'AIDSO_SANDBOX_BACKEND': 'docker', 'AIDSO_SANDBOX_IMAGE_PULL_POLICY': 'IfNotPresent', 'ENVIRONMENT': 'local'}


def problems(env=None):
    env = os.environ if env is None else env
    found = []
    for name, (kind, default, low, high) in SETTINGS.items():
        raw = str(env.get(name, default)).strip()
        try:
            value = kind(raw)
        except ValueError:
            found.append(f'{name}={raw!r} is not {"a whole number" if kind is int else "a number"}')
            continue
        if not low <= value <= high:
            found.append(f'{name}={raw} is outside {low}..{high}')
    for name, allowed in CHOICES.items():
        raw = str(env.get(name, DEFAULT_CHOICES[name])).strip()
        if raw.lower() not in {choice.lower() for choice in allowed}:
            found.append(f'{name}={raw!r} must be one of {", ".join(allowed)}')
    heartbeat = _number(env, 'AIDSO_JOB_HEARTBEAT_SECONDS')
    stale = _number(env, 'AIDSO_JOB_STALE_SECONDS')
    if heartbeat and stale and stale < 3 * heartbeat:
        found.append('AIDSO_JOB_STALE_SECONDS must be at least 3 x AIDSO_JOB_HEARTBEAT_SECONDS, or live jobs get requeued')
    return found


def _number(env, name):
    try:
        return float(env.get(name, SETTINGS[name][1]))
    except ValueError:
        return None


def validate_or_exit():
    found = problems()
    if found:
        raise SystemExit('Invalid configuration, refusing to start:\n  - ' + '\n  - '.join(found))
