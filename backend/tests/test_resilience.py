"""Run from backend: python -m unittest tests/test_resilience.py -v.

Fixes from the fault-injection run: clear errors when infrastructure is down, config checked at
startup, model checksums, CSV export safety, encoding tolerance and specific sandbox failure causes.
"""
import os
import tempfile
import unittest
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError

from services import config, errors, sandbox
from services.csv_safety import safe_csv
from services.preprocessing import read_csv_bytes
from services.storage.errors import IntegrityFailure, StorageObjectMissing, StorageUnavailable


class ConfigTests(unittest.TestCase):
    def test_defaults_are_valid(self):
        self.assertEqual(config.problems({}), [])

    def test_bad_values_are_reported_together(self):
        found = config.problems({'AIDSO_TRAINING_RATE_LIMIT': 'two', 'AIDSO_SANDBOX_MEMORY_MB': '99999', 'AIDSO_SANDBOX_BACKEND': 'podman'})
        self.assertEqual(len(found), 3, found)
        self.assertIn('AIDSO_TRAINING_RATE_LIMIT', found[0])

    def test_stale_window_must_cover_several_heartbeats(self):
        self.assertTrue(config.problems({'AIDSO_JOB_HEARTBEAT_SECONDS': '30', 'AIDSO_JOB_STALE_SECONDS': '45'}))

    def test_startup_refuses_bad_config(self):
        with patch.dict(os.environ, {'AIDSO_TRAINING_RATE_LIMIT': '-1'}), self.assertRaises(SystemExit):
            config.validate_or_exit()


class CsvTests(unittest.TestCase):
    def test_formulas_are_neutralised_and_numbers_kept(self):
        out = safe_csv(b'name,value\n=cmd|calc,-3.5\n+SUM(A1),@x\n"a,b",+1\n').decode()
        self.assertEqual(out, 'name,value\n\'=cmd|calc,-3.5\n\'+SUM(A1),\'@x\n"a,b",+1\n')

    def test_windows_encoded_files_are_read(self):
        frame = read_csv_bytes('city,churn\nMünchen,1\nCaf\xe9,0\n'.encode('cp1252'))
        self.assertEqual(frame['city'].tolist(), ['München', 'Café'])
        self.assertEqual(read_csv_bytes('﻿a,b\n1,2\n'.encode('utf-8')).columns.tolist(), ['a', 'b'])


class StorageTests(unittest.TestCase):
    def setUp(self):
        from services.storage.minio_storage import MinIOStorage
        self.folder = tempfile.mkdtemp()
        with patch.dict(os.environ, {'LOCAL_STORAGE_DIR': self.folder}, clear=False):
            os.environ.pop('MINIO_ENDPOINT', None)
            self.storage = MinIOStorage()

    def test_model_checksum_detects_corruption(self):
        path = self.storage.upload_model('p1', 'xgboost', b'model-bytes')
        self.assertEqual(self.storage.download_file(path), b'model-bytes')
        with open(path[7:], 'wb') as handle:
            handle.write(b'tampered')
        with self.assertRaises(IntegrityFailure):
            self.storage.download_file(path)

    def test_missing_files_are_reported_as_missing(self):
        with self.assertRaises(StorageObjectMissing):
            self.storage.download_file('file://' + os.path.join(self.folder, 'nope.pkl'))

    def test_s3_errors_never_leak_the_endpoint(self):
        from botocore.exceptions import EndpointConnectionError
        from services.storage.s3_storage import S3Storage

        class Down:
            def get_object(self, **_):
                raise EndpointConnectionError(endpoint_url='http://minio:9000/aidso-runs/models/x.pkl')
        storage = S3Storage(client=Down(), bucket='aidso-runs')
        with self.assertRaises(StorageUnavailable) as caught:
            storage.download_file('s3://aidso-runs/models/x.pkl')
        self.assertNotIn('minio', str(caught.exception))


class ErrorHandlerTests(unittest.TestCase):
    def setUp(self):
        app = FastAPI()
        errors.install(app)

        @app.get('/db')
        def db_down():
            raise OperationalError('SELECT 1', {}, Exception('could not connect to server: postgres:5432'))

        @app.get('/storage')
        def storage_down():
            raise StorageUnavailable()

        @app.get('/bug')
        def bug():
            raise KeyError('secret-internal-name')
        self.client = TestClient(app, raise_server_exceptions=False)

    def test_database_outage_is_a_json_503_without_internals(self):
        response = self.client.get('/db')
        self.assertEqual(response.status_code, 503)
        self.assertNotIn('postgres', response.text)
        self.assertEqual(response.json()['request_id'], response.headers['x-request-id'])

    def test_storage_outage_is_a_json_503(self):
        self.assertEqual(self.client.get('/storage').status_code, 503)

    def test_unexpected_errors_are_json_with_a_reference(self):
        response = self.client.get('/bug', headers={'X-Request-ID': 'abcdef123456'})
        self.assertEqual(response.status_code, 500)
        self.assertIn('abcdef123456', response.json()['detail'])
        self.assertNotIn('secret-internal-name', response.text)


class SandboxFailureTests(unittest.TestCase):
    def cause(self, stderr, code=1):
        return sandbox.failure_cause(code, stderr.encode())

    def test_causes_are_specific(self):
        self.assertIn('image', self.cause('Error: pod aidso-job-1 ErrImageNeverPull'))
        self.assertIn('not allowed', self.cause('Error from server (Forbidden): pods is forbidden'))
        self.assertIn('room', self.cause('0/1 nodes are available: 1 Insufficient memory. timed out waiting for the condition'))
        self.assertIn('memory', self.cause('', code=137))
        self.assertIn('stopped before it answered', self.cause('Error from server (NotFound): pods "aidso-job-1" not found'))

    def test_bad_files_are_input_errors(self):
        self.assertIn('ParserError', sandbox.INPUT_ERRORS)
        self.assertIn('UnicodeDecodeError', sandbox.INPUT_ERRORS)


if __name__ == '__main__':
    unittest.main()
