"""Run from backend: python -m unittest tests/test_serving.py -v."""
import io
import json
import os
import pickle
import tempfile
import unittest
import zipfile
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch, MagicMock

# Every run uses isolated storage and a disposable database.
Path('tmp').mkdir(exist_ok=True)
test_directory = tempfile.TemporaryDirectory(dir=Path('tmp').resolve())
os.environ['DATABASE_URL'] = 'sqlite:///' + (Path(test_directory.name) / 'serving_test.db').as_posix()
os.environ['LOCAL_STORAGE_DIR'] = str(Path(test_directory.name) / 'artifacts')
os.environ['ENVIRONMENT'] = 'local'
os.environ['AIDSO_MALWARE_SCANNER'] = 'development'
os.environ['AIDSO_LOAD_ENV_FILE'] = '0'
os.environ['AIDSO_AUTO_AGENT'] = '0'  # project creation must not start background agent runs in tests
os.environ.pop('MINIO_ENDPOINT', None)
os.environ.pop('REDIS_URL', None)
os.environ.pop('GEMINI_API_KEY', None)

import database.connection
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
database.connection.DATABASE_URL = os.environ['DATABASE_URL']
database.connection.engine = create_engine(os.environ['DATABASE_URL'], connect_args={"check_same_thread": False})
database.connection.SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=database.connection.engine)

from fastapi.testclient import TestClient
from main import app
from database.connection import SessionLocal, engine
from database.models import ApiKey, KnowledgeCard, Project, User
from database.schema import initialize_database
from services.storage.factory import get_storage_provider

initialize_database(engine)


class ServingEndpointsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app)
        cls.other_client = TestClient(app)
        cls.unauth_client = TestClient(app)

        # Signup primary user
        signup_res = cls.client.post('/api/auth/signup', json={
            'full_name': 'Serving Tester',
            'username': 'serving_user',
            'email': 'serving@example.test',
            'password': 'password123'
        })
        assert signup_res.status_code == 200, signup_res.text

        # Signup secondary user
        other_res = cls.other_client.post('/api/auth/signup', json={
            'full_name': 'Other Tester',
            'username': 'other_serving_user',
            'email': 'other_serving@example.test',
            'password': 'password123'
        })
        assert other_res.status_code == 200, other_res.text

        # Create dummy champion model artifact
        cls.mock_model_content = pickle.dumps({"mock_model": True, "weights": [1, 2, 3]})
        storage = get_storage_provider()
        cls.artifact_path = storage.upload_model('test-serving-proj', 'champion', cls.mock_model_content)

        # Insert test project in DB
        with SessionLocal() as db:
            project = Project(
                id='test-serving-proj',
                name='Customer Churn Serving',
                target_variable='Churn',
                problem_type='classification',
                description='Predict customer churn via serving API',
                username='serving_user',
                status='Ready for Deployment'
            )
            card = KnowledgeCard(
                project_id='test-serving-proj',
                best_model='Random Forest',
                model_path=cls.artifact_path,
                top_features=['tenure', 'MonthlyCharges', 'TotalCharges'],
                status='Ready'
            )
            db.add(project)
            db.add(card)
            db.commit()

            # Insert another project without model
            empty_project = Project(
                id='test-empty-proj',
                name='Empty Project',
                target_variable='target',
                problem_type='regression',
                username='serving_user',
                status='Created'
            )
            db.add(empty_project)
            db.commit()

    @classmethod
    def tearDownClass(cls):
        engine.dispose()
        try:
            test_directory.cleanup()
        except Exception:
            pass

    def test_api_key_model_hashing(self):
        raw = "aidso_testkey12345"
        h1 = ApiKey.hash_key(raw)
        h2 = ApiKey.hash_key(raw)
        self.assertEqual(h1, h2)
        self.assertNotEqual(h1, raw)
        self.assertEqual(len(h1), 64)  # SHA-256 hex digest length

    def test_create_and_list_api_keys(self):
        # 1. Unauthenticated creation should fail
        unauth_resp = self.unauth_client.post('/api/models/test-serving-proj/api-keys', json={'name': 'Dev Key'})
        self.assertEqual(unauth_resp.status_code, 401)

        # 2. Other user should not be able to create key for this project
        other_resp = self.other_client.post('/api/models/test-serving-proj/api-keys', json={'name': 'Dev Key'})
        self.assertEqual(other_resp.status_code, 404)

        # 3. Owner creates key
        resp = self.client.post('/api/models/test-serving-proj/api-keys', json={
            'name': 'Production Key',
            'expires_in_days': 30
        })
        self.assertEqual(resp.status_code, 200, resp.text)
        data = resp.json()
        self.assertIn('api_key', data)
        self.assertTrue(data['api_key'].startswith('aidso_'))
        self.assertEqual(data['name'], 'Production Key')
        self.assertIn('...', data['key_prefix'])
        self.assertFalse(data['revoked'])

        # Check DB does NOT contain raw key
        with SessionLocal() as db:
            key_in_db = db.query(ApiKey).filter_by(id=data['id']).first()
            self.assertIsNotNone(key_in_db)
            self.assertNotEqual(key_in_db.key_hash, data['api_key'])
            self.assertEqual(key_in_db.key_hash, ApiKey.hash_key(data['api_key']))

        # 4. List keys
        list_resp = self.client.get('/api/models/test-serving-proj/api-keys')
        self.assertEqual(list_resp.status_code, 200)
        keys = list_resp.json()
        self.assertTrue(len(keys) >= 1)
        # Verify raw key or key_hash is NOT exposed in listing
        for k in keys:
            self.assertNotIn('api_key', k)
            self.assertNotIn('key_hash', k)
            self.assertIn('key_prefix', k)

    def test_revoke_api_key(self):
        # Create a key to revoke
        resp = self.client.post('/api/models/test-serving-proj/api-keys', json={'name': 'To Revoke'})
        self.assertEqual(resp.status_code, 200)
        key_id = resp.json()['id']

        # Revoke via DELETE /api/models/{project_id}/api-keys?key_id=...
        del_resp = self.client.delete(f'/api/models/test-serving-proj/api-keys?key_id={key_id}')
        self.assertEqual(del_resp.status_code, 200, del_resp.text)
        self.assertTrue(del_resp.json()['revoked'])

        # Verify in DB
        with SessionLocal() as db:
            key_in_db = db.query(ApiKey).filter_by(id=key_id).first()
            self.assertTrue(key_in_db.revoked)

        # Create another key to revoke by path parameter
        resp2 = self.client.post('/api/models/test-serving-proj/api-keys', json={'name': 'To Revoke By Path'})
        key_id2 = resp2.json()['id']
        del_resp2 = self.client.delete(f'/api/models/test-serving-proj/api-keys/{key_id2}')
        self.assertEqual(del_resp2.status_code, 200)
        self.assertTrue(del_resp2.json()['revoked'])

    def test_predict_endpoint_authentication_and_execution(self):
        # Create an API key
        resp = self.client.post('/api/models/test-serving-proj/api-keys', json={'name': 'Inference Key'})
        raw_key = resp.json()['api_key']
        key_id = resp.json()['id']

        sample_rows = [{'tenure': 12, 'MonthlyCharges': 55.0, 'TotalCharges': 660.0}]

        # 1. Unauthenticated request should fail with 401
        res = self.unauth_client.post('/api/models/test-serving-proj/v1/predict', json={'rows': sample_rows})
        self.assertEqual(res.status_code, 401)

        # 2. Invalid API key should fail with 401
        res = self.unauth_client.post(
            '/api/models/test-serving-proj/v1/predict',
            headers={'X-API-Key': 'aidso_invalid_key'},
            json={'rows': sample_rows}
        )
        self.assertEqual(res.status_code, 401)

        # 3. Successful inference with X-API-Key header (mocking sandbox run_operation)
        mock_output = {'predictions': [0], 'target': 'Churn', 'probabilities': [[0.85, 0.15]]}
        with patch('routers.serving.run_operation', return_value=mock_output) as mock_op:
            res = self.unauth_client.post(
                '/api/models/test-serving-proj/v1/predict',
                headers={'X-API-Key': raw_key},
                json={'rows': sample_rows}
            )
            self.assertEqual(res.status_code, 200, res.text)
            self.assertEqual(res.json(), mock_output)
            mock_op.assert_called_once()
            call_args = mock_op.call_args[0]
            self.assertEqual(call_args[0], 'predict')
            self.assertEqual(call_args[1]['target'], 'Churn')
            self.assertEqual(call_args[1]['problem_type'], 'classification')
            self.assertEqual(call_args[1]['rows'], sample_rows)
            self.assertEqual(call_args[2]['model.pkl'], self.mock_model_content)

        # Check that last_used_at was updated on the API key
        with SessionLocal() as db:
            k = db.query(ApiKey).filter_by(id=key_id).first()
            self.assertIsNotNone(k.last_used_at)

        # 4. Successful inference with Authorization: Bearer <api_key>
        with patch('routers.serving.run_operation', return_value=mock_output):
            res = self.unauth_client.post(
                '/api/models/test-serving-proj/v1/predict',
                headers={'Authorization': f'Bearer {raw_key}'},
                json={'rows': sample_rows}
            )
            self.assertEqual(res.status_code, 200)
            self.assertEqual(res.json(), mock_output)

        # 5. Revoked key cannot predict
        self.client.delete(f'/api/models/test-serving-proj/api-keys/{key_id}')
        res = self.unauth_client.post(
            '/api/models/test-serving-proj/v1/predict',
            headers={'X-API-Key': raw_key},
            json={'rows': sample_rows}
        )
        self.assertEqual(res.status_code, 401)

    def test_predict_endpoint_validation_and_errors(self):
        # Create key
        resp = self.client.post('/api/models/test-serving-proj/api-keys', json={'name': 'Key'})
        raw_key = resp.json()['api_key']

        # Non-existent project
        res = self.unauth_client.post(
            '/api/models/non-existent-proj/v1/predict',
            headers={'X-API-Key': raw_key},
            json={'rows': [{'a': 1}]}
        )
        self.assertEqual(res.status_code, 404)

        # Project without champion model
        res = self.client.post(
            '/api/models/test-empty-proj/v1/predict',
            json={'rows': [{'a': 1}]}
        )
        self.assertEqual(res.status_code, 409)

        # Empty rows
        res = self.unauth_client.post(
            '/api/models/test-serving-proj/v1/predict',
            headers={'X-API-Key': raw_key},
            json={'rows': []}
        )
        self.assertEqual(res.status_code, 400)

        # Sandbox ValueError handling
        with patch('routers.serving.run_operation', side_effect=ValueError('Missing required column: tenure')):
            res = self.unauth_client.post(
                '/api/models/test-serving-proj/v1/predict',
                headers={'X-API-Key': raw_key},
                json={'rows': [{'invalid': 123}]}
            )
            self.assertEqual(res.status_code, 400)
            self.assertIn('Missing required column', res.json()['detail'])

    def test_export_serving_bundle(self):
        # Create key
        resp = self.client.post('/api/models/test-serving-proj/api-keys', json={'name': 'Export Key'})
        raw_key = resp.json()['api_key']

        # 1. Unauthenticated request should fail
        res = self.unauth_client.get('/api/models/test-serving-proj/export-serving-bundle')
        self.assertEqual(res.status_code, 401)

        # 2. Empty project without model should return 409
        res = self.client.get('/api/models/test-empty-proj/export-serving-bundle')
        self.assertEqual(res.status_code, 409)

        # 3. Successful export with logged-in client
        res = self.client.get('/api/models/test-serving-proj/export-serving-bundle')
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.headers.get('content-type'), 'application/zip')
        self.assertIn('test-serving-proj_serving_bundle.zip', res.headers.get('content-disposition', ''))

        # Inspect Zip Content
        zip_bytes = io.BytesIO(res.content)
        with zipfile.ZipFile(zip_bytes, 'r') as zf:
            file_list = zf.namelist()
            self.assertIn('Dockerfile', file_list)
            self.assertIn('serve.py', file_list)
            self.assertIn('requirements.txt', file_list)
            self.assertIn('model.pkl', file_list)
            self.assertIn('README.md', file_list)

            # Check model.pkl
            extracted_model = zf.read('model.pkl')
            self.assertEqual(extracted_model, self.mock_model_content)

            # Check Dockerfile
            dockerfile = zf.read('Dockerfile').decode('utf-8')
            self.assertIn('FROM python:3.11-slim', dockerfile)
            self.assertIn('EXPOSE 8000', dockerfile)
            self.assertIn('CMD ["uvicorn", "serve:app"', dockerfile)

            # Check requirements.txt
            requirements = zf.read('requirements.txt').decode('utf-8')
            self.assertIn('fastapi', requirements)
            self.assertIn('uvicorn', requirements)
            self.assertIn('scikit-learn', requirements)
            self.assertIn('pandas', requirements)

            # Check serve.py
            serve_code = zf.read('serve.py').decode('utf-8')
            self.assertIn('app = FastAPI(', serve_code)
            self.assertIn('def predict(', serve_code)
            self.assertIn('def health():', serve_code)
            self.assertIn('def metadata():', serve_code)
            self.assertIn('Customer Churn Serving', serve_code)
            self.assertIn('Churn', serve_code)

            # Check README.md
            readme = zf.read('README.md').decode('utf-8')
            self.assertIn('docker build', readme)
            self.assertIn('curl http://localhost:8000/health', readme)
            self.assertIn('curl -X POST http://localhost:8000/predict', readme)

        # 4. Successful export using API Key
        res_key = self.unauth_client.get(
            '/api/models/test-serving-proj/export-serving-bundle',
            headers={'X-API-Key': raw_key}
        )
        self.assertEqual(res_key.status_code, 200)
        self.assertEqual(res_key.headers.get('content-type'), 'application/zip')


if __name__ == '__main__':
    unittest.main()
