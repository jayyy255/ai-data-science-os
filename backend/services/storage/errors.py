"""Storage failures the API can explain without leaking endpoints, buckets or keys."""


class StorageError(Exception):
    status_code = 503


class StorageUnavailable(StorageError):
    """Object storage could not be reached (down, network, timeout)."""
    status_code = 503

    def __init__(self, message='File storage is unavailable right now. Try again in a moment.'):
        super().__init__(message)


class StorageObjectMissing(StorageError, FileNotFoundError):
    """Storage answered, and the object is not there."""
    status_code = 404

    def __init__(self, message='The file is missing from storage.'):
        super().__init__(message)


class IntegrityFailure(StorageError):
    """The stored bytes do not match the checksum recorded when they were written."""
    status_code = 409

    def __init__(self, message='The stored model file is corrupted (its checksum does not match). Retrain or restore it before use.'):
        super().__init__(message)


def classify(error):
    """Map a boto3/botocore exception to a StorageError."""
    code = str(getattr(error, 'response', {}).get('Error', {}).get('Code', ''))
    if code in ('NoSuchKey', '404', 'NotFound'):
        return StorageObjectMissing()
    if code in ('NoSuchBucket',):
        return StorageUnavailable('File storage is misconfigured: its bucket does not exist.')
    return StorageUnavailable()
