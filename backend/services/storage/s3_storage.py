import os

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

from services.storage import checksum
from services.storage.base import StorageProvider
from services.storage.errors import IntegrityFailure, StorageError, StorageObjectMissing, classify


class S3Storage(StorageProvider):
    """Object storage on S3 (or any S3 API, MinIO included). Errors surface as StorageError, never as raw
    boto3 text, so no endpoint, bucket or key reaches a client."""
    client_enabled = True

    def __init__(self, client=None, bucket=None, signing_client=None):
        self.bucket_name = bucket or os.getenv("S3_BUCKET", "aidso-prod")
        self.client = client or boto3.client(
            "s3",
            aws_access_key_id=os.getenv("AWS_ACCESS_KEY_ID"),
            aws_secret_access_key=os.getenv("AWS_SECRET_ACCESS_KEY"),
            region_name=os.getenv("AWS_REGION", "us-east-1"),
            config=Config(connect_timeout=3, read_timeout=30, retries={'max_attempts': 2}),
        )
        self.upload_signing_client = signing_client or self.client

    # -- primitives -------------------------------------------------------------
    @staticmethod
    def _split(path):
        if not str(path).startswith('s3://'):
            raise StorageObjectMissing('The file reference is not a storage path.')
        bucket, key = path[5:].split('/', 1)
        return bucket, key

    def _put(self, key, content, content_type=None):
        try:
            extra = {'ContentType': content_type} if content_type else {}
            self.client.put_object(Bucket=self.bucket_name, Key=key, Body=content, **extra)
        except (BotoCoreError, ClientError) as error:
            print(f'Storage write failed: {type(error).__name__}')
            raise classify(error) from None
        return f"s3://{self.bucket_name}/{key}"

    def _get(self, bucket, key):
        try:
            return self.client.get_object(Bucket=bucket, Key=key)['Body'].read()
        except (BotoCoreError, ClientError) as error:
            print(f'Storage read failed: {type(error).__name__}')
            raise classify(error) from None

    def check(self):
        """Readiness: can this process reach its bucket?"""
        try:
            self.client.head_bucket(Bucket=self.bucket_name)
        except (BotoCoreError, ClientError) as error:
            raise classify(error) from None

    # -- provider API -----------------------------------------------------------
    def upload_dataset(self, filename: str, content: bytes) -> str:
        return self._put(f"datasets/{filename}", content, 'text/csv')

    def upload_model(self, project_id: str, model_type: str, content: bytes) -> str:
        key = f"models/{project_id}/{model_type}.pkl"
        path = self._put(key, content)
        self._put(key + checksum.SUFFIX, checksum.digest(content).encode(), 'text/plain')
        return path

    def upload_report(self, filename: str, content: bytes) -> str:
        return self._put(f"reports/{filename}", content)

    def upload_shap(self, filename: str, content: bytes) -> str:
        return self._put(f"shap/{filename}", content)

    def download_file(self, path: str) -> bytes:
        bucket, key = self._split(path)
        content = self._get(bucket, key)
        if checksum.is_model(key):
            try:
                expected = self._get(bucket, key + checksum.SUFFIX).decode().strip()
            except StorageObjectMissing:
                expected = None   # written before checksums existed
            if expected and expected != checksum.digest(content):
                print(f'SECURITY: checksum mismatch for model artifact {key}')
                raise IntegrityFailure()
        return content

    def delete_file(self, path: str) -> bool:
        try:
            bucket, key = self._split(path)
            self.client.delete_object(Bucket=bucket, Key=key)
            if checksum.is_model(key):
                self.client.delete_object(Bucket=bucket, Key=key + checksum.SUFFIX)
            return True
        except (BotoCoreError, ClientError, StorageError) as error:
            print(f"Storage delete failed: {type(error).__name__}")
            return False

    def generate_presigned_download_url(self, path: str) -> str:
        bucket, key = self._split(path)
        try:
            self.client.head_object(Bucket=bucket, Key=key)   # a dead link is worse than a clear error now
            return self.client.generate_presigned_url(ClientMethod='get_object', Params={'Bucket': bucket, 'Key': key}, ExpiresIn=3600)
        except (BotoCoreError, ClientError) as error:
            raise classify(error) from None
