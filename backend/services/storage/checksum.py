"""SHA-256 sidecars for model artifacts: written on upload, verified on every download."""
import hashlib

SUFFIX = '.sha256'


def digest(content):
    return hashlib.sha256(content).hexdigest()


def is_model(path):
    return str(path).endswith('.pkl')
