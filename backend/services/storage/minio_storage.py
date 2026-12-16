import os
from urllib.parse import quote

import boto3
from botocore.client import Config
from botocore.exceptions import BotoCoreError, ClientError

from services.storage import checksum
from services.storage.errors import IntegrityFailure, StorageObjectMissing, classify
from services.storage.s3_storage import S3Storage


class MinIOStorage(S3Storage):
    """MinIO when MINIO_ENDPOINT is set; otherwise a local folder for development and tests.

    With an endpoint configured there is no silent fallback: if MinIO is down, reads and writes fail
    with StorageUnavailable (503) instead of landing on one pod's disk, where they would be lost.
    """

    def __init__(self):
        self.bucket_name = "aidso-runs"
        self.local_fallback_dir = os.getenv('LOCAL_STORAGE_DIR', './tmp/minio_fallback')
        os.makedirs(self.local_fallback_dir, exist_ok=True)
        endpoint = os.getenv("MINIO_ENDPOINT")
        if not endpoint:
            self.client_enabled, self.client, self.s3 = False, None, None
            return
        access_key = os.getenv("MINIO_ACCESS_KEY", "admin")
        secret_key = os.getenv("MINIO_SECRET_KEY", "password123")
        client = boto3.client('s3', endpoint_url=f"http://{endpoint}", aws_access_key_id=access_key, aws_secret_access_key=secret_key,
                              config=Config(signature_version='s3v4', connect_timeout=2, read_timeout=30, retries={'max_attempts': 1}),
                              region_name='us-east-1')
        signing = boto3.client('s3', endpoint_url=os.getenv('MINIO_PUBLIC_ENDPOINT', f'http://{endpoint}'),
                               aws_access_key_id=access_key, aws_secret_access_key=secret_key,
                               config=Config(signature_version='s3v4'), region_name='us-east-1')
        super().__init__(client=client, bucket=self.bucket_name, signing_client=signing)
        self.s3 = client
        self.client_enabled = True
        try:
            self.check()
        except Exception as error:   # MinIO may start after us; readiness keeps traffic away until it is up
            print(f"MinIO not reachable yet ({type(error).__name__}); requests will fail with 503 until it is")

    def check(self):
        if not self.client_enabled:
            return
        try:
            self.client.head_bucket(Bucket=self.bucket_name)
        except ClientError as error:
            if str(error.response.get('Error', {}).get('Code')) in ('404', 'NoSuchBucket'):
                self.client.create_bucket(Bucket=self.bucket_name)
                return
            raise classify(error) from None
        except BotoCoreError as error:
            raise classify(error) from None

    # -- local folder mode ------------------------------------------------------
    def _local_write(self, name, content):
        filepath = os.path.join(self.local_fallback_dir, name)
        with open(filepath, 'wb') as handle:
            handle.write(content)
        return f"file://{os.path.abspath(filepath)}"

    @staticmethod
    def _local_read(filepath):
        try:
            with open(filepath, 'rb') as handle:
                return handle.read()
        except FileNotFoundError:
            raise StorageObjectMissing() from None

    def upload_dataset(self, filename, content):
        return super().upload_dataset(filename, content) if self.client_enabled else self._local_write(filename, content)

    def upload_model(self, project_id, model_type, content):
        if self.client_enabled:
            return super().upload_model(project_id, model_type, content)
        path = self._local_write(f"{project_id}_{model_type}.pkl", content)
        self._local_write(f"{project_id}_{model_type}.pkl{checksum.SUFFIX}", checksum.digest(content).encode())
        return path

    def upload_report(self, filename, content):
        return super().upload_report(filename, content) if self.client_enabled else self._local_write(filename, content)

    def upload_shap(self, filename, content):
        return super().upload_shap(filename, content) if self.client_enabled else self._local_write(filename, content)

    def download_file(self, path):
        if str(path).startswith('s3://'):
            return super().download_file(path)
        filepath = path[7:] if path.startswith('file://') else path
        content = self._local_read(filepath)
        if checksum.is_model(filepath) and os.path.exists(filepath + checksum.SUFFIX):
            if self._local_read(filepath + checksum.SUFFIX).decode().strip() != checksum.digest(content):
                print(f'SECURITY: checksum mismatch for model artifact {os.path.basename(filepath)}')
                raise IntegrityFailure()
        return content

    def delete_file(self, path):
        if str(path).startswith('s3://'):
            return super().delete_file(path)
        filepath = path[7:] if path.startswith('file://') else path
        removed = False
        for candidate in (filepath, filepath + checksum.SUFFIX):
            if os.path.exists(candidate):
                os.remove(candidate)
                removed = True
        return removed

    def generate_presigned_download_url(self, path):
        if str(path).startswith('s3://') and self.client_enabled:
            return super().generate_presigned_download_url(path)
        if str(path).startswith('file://'):
            return f"/api/projects/download-local-file?filename={quote(os.path.basename(path))}"
        raise StorageObjectMissing()
