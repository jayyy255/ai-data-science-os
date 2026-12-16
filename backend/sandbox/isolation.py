"""Network self-check, run inside the sandbox before it touches any data.

The sandbox must have no network. Docker removes every interface (--network=none); on Kubernetes a
NetworkPolicy drops all traffic, which only works if the cluster's network plugin enforces policies.
A missing policy or a plugin that ignores it would otherwise go unnoticed, so every execution checks
for itself and reports the result in its signed response; the broker refuses answers without proof.
"""
import os
import socket
import threading

TIMEOUT = float(os.getenv('AIDSO_SANDBOX_NETWORK_CHECK_TIMEOUT', '0.5'))


def _targets():
    """Places that answer from any normal pod or container: the Kubernetes API, the DNS server, the internet."""
    targets = []
    host, port = os.environ.get('KUBERNETES_SERVICE_HOST'), os.environ.get('KUBERNETES_SERVICE_PORT', '443')
    if host:
        targets.append((host, int(port)))
    try:
        with open('/etc/resolv.conf', encoding='utf-8') as handle:
            for line in handle:
                parts = line.split()
                if len(parts) >= 2 and parts[0] == 'nameserver':
                    targets.append((parts[1], 53))
                    break
    except OSError:
        pass
    targets.append(('1.1.1.1', 443))
    return targets


def _reachable(address, found):
    try:
        socket.create_connection(address, timeout=TIMEOUT).close()
        found.append(address)
    except ConnectionRefusedError:
        # A refusal is an answer: packets reached a host, so the network is open.
        found.append(address)
    except OSError:
        pass  # unreachable, no route or timed out: what an isolated sandbox sees


def network_blocked():
    """True only if none of the targets can be reached. Checks run in parallel, so this takes about TIMEOUT."""
    found = []
    threads = [threading.Thread(target=_reachable, args=(target, found), daemon=True) for target in _targets()]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(TIMEOUT + 0.5)
    return not found
