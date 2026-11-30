"""Training rate limit (per client IP) and object-level authorization (IDOR/BOLA) across the API.

Run from backend: python -m unittest tests.test_rate_limit_and_authorization -v
"""
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

Path('tmp').mkdir(exist_ok=True)
test_directory = tempfile.TemporaryDirectory(dir=Path('tmp').resolve())
os.environ['DATABASE_URL'] = 'sqlite:///' + (Path(test_directory.name) / 'authz_test.db').as_posix()
os.environ['LOCAL_STORAGE_DIR'] = str(Path(test_directory.name) / 'artifacts')
os.environ['ENVIRONMENT'] = 'local'
os.environ['AIDSO_MALWARE_SCANNER'] = 'development'
os.environ['AIDSO_LOAD_ENV_FILE'] = '0'
os.environ['AIDSO_AUTO_AGENT'] = '0'
for name in ('MINIO_ENDPOINT', 'REDIS_URL', 'GEMINI_API_KEY', 'AIDSO_TRAINING_RATE_LIMIT', 'AIDSO_TRUSTED_PROXY_HOPS'):
    os.environ.pop(name, None)

import database.connection
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
database.connection.DATABASE_URL = os.environ['DATABASE_URL']
database.connection.engine = create_engine(os.environ['DATABASE_URL'], connect_args={'check_same_thread': False})
database.connection.SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=database.connection.engine)

from fastapi.testclient import TestClient
from starlette.requests import Request
from main import app
from database.connection import SessionLocal, engine
from database.models import AgentRun, ApiKey, KnowledgeCard, ModelVersion, Project, TrainingJob
from database.schema import initialize_database
from services import rate_limit

initialize_database(engine)


def request_from(peer, forwarded=None):
    headers = [(b'x-forwarded-for', forwarded.encode())] if forwarded else []
    return Request({'type': 'http', 'method': 'POST', 'path': '/', 'headers': headers, 'client': (peer, 1234)})


def sign_up(username):
    client = TestClient(app)
    response = client.post('/api/auth/signup', json={'full_name': username, 'username': username,
                                                      'email': f'{username}@example.test', 'password': 'password123'})
    assert response.status_code == 200, response.text
    return client


def add_project(project_id, username):
    with SessionLocal() as db:
        db.add(Project(id=project_id, name=project_id, target_variable='churn', problem_type='classification',
                       username=username, status='Ready'))
        db.add(KnowledgeCard(project_id=project_id, status='Ready', model_path='models/x.pkl'))
        db.commit()


class RateLimitUnitTests(unittest.TestCase):
    def setUp(self):
        rate_limit._memory.clear()

    def test_sliding_window_allows_two_per_minute(self):
        self.assertEqual(rate_limit.check('t', '1.1.1.1', 2, now=1000)[0], True)
        self.assertEqual(rate_limit.check('t', '1.1.1.1', 2, now=1010)[0], True)
        allowed, retry = rate_limit.check('t', '1.1.1.1', 2, now=1020)
        self.assertFalse(allowed)
        self.assertEqual(retry, 40)  # the first request leaves the window at 1060
        self.assertTrue(rate_limit.check('t', '2.2.2.2', 2, now=1020)[0], 'another IP has its own window')
        self.assertTrue(rate_limit.check('t', '1.1.1.1', 2, now=1061)[0], 'the window slides')
        self.assertFalse(rate_limit.check('t', '1.1.1.1', 2, now=1062)[0])

    def test_rejected_requests_do_not_extend_the_wait(self):
        rate_limit.check('t', 'ip', 2, now=0)
        rate_limit.check('t', 'ip', 2, now=1)
        for second in range(2, 59):
            self.assertFalse(rate_limit.check('t', 'ip', 2, now=second)[0])
        self.assertTrue(rate_limit.check('t', 'ip', 2, now=60.5)[0])

    def test_client_ip_trusts_only_configured_proxy_hops(self):
        spoofed = '6.6.6.6, 203.0.113.9, 10.0.0.5'  # client-supplied entry, real client, ingress
        with patch.dict(os.environ, {'AIDSO_TRUSTED_PROXY_HOPS': '0'}):
            self.assertEqual(rate_limit.client_ip(request_from('10.1.1.1', spoofed)), '10.1.1.1')
        with patch.dict(os.environ, {'AIDSO_TRUSTED_PROXY_HOPS': '1'}):
            self.assertEqual(rate_limit.client_ip(request_from('10.1.1.1', spoofed)), '10.0.0.5')
        with patch.dict(os.environ, {'AIDSO_TRUSTED_PROXY_HOPS': '2'}):
            self.assertEqual(rate_limit.client_ip(request_from('10.1.1.1', spoofed)), '203.0.113.9')
            # Fewer entries than trusted hops: the header was not written by our proxies.
            self.assertEqual(rate_limit.client_ip(request_from('10.1.1.1', '6.6.6.6')), '10.1.1.1')

    def test_redis_is_used_when_available_and_outages_fall_back(self):
        redis = MagicMock()
        redis.eval.return_value = [0, '990']
        with patch('services.rate_limit._redis', return_value=redis):
            allowed, retry = rate_limit.check('training', '1.2.3.4', 2, now=1000)
        self.assertFalse(allowed)
        self.assertEqual(retry, 50)
        self.assertEqual(redis.eval.call_args.args[2], 'aidso:ratelimit:training:1.2.3.4')
        redis.eval.side_effect = ConnectionError('down')
        with patch('services.rate_limit._redis', return_value=redis):
            self.assertTrue(rate_limit.check('training', '1.2.3.4', 2, now=1000)[0])


class TrainingEndpointRateLimitTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = sign_up('limit_user')
        for index in range(4):
            add_project(f'limit-project-{index}', 'limit_user')

    def setUp(self):
        rate_limit._memory.clear()
        with SessionLocal() as db:
            db.query(TrainingJob).delete()
            db.commit()

    def test_third_training_request_in_a_minute_is_rejected(self):
        for index in range(2):
            response = self.client.post(f'/api/projects/limit-project-{index}/train')
            self.assertEqual(response.status_code, 200, response.text)
        response = self.client.post('/api/projects/limit-project-2/train')
        self.assertEqual(response.status_code, 429)
        self.assertIn('2 per minute', response.json()['detail'])
        self.assertGreater(int(response.headers['Retry-After']), 0)
        with SessionLocal() as db:
            self.assertEqual(db.query(TrainingJob).count(), 2, 'the rejected request queued nothing')

    def test_agent_runs_share_the_training_budget(self):
        with patch('routers.agent.start_run', side_effect=lambda db, project, user, goal, mode: AgentRun(
                id='run-' + project.id, project_id=project.id, username=user.username, goal=goal, mode=mode, status='queued')), \
             patch('routers.agent.serialize', side_effect=lambda run, detail=True: {'id': run.id}):
            self.assertEqual(self.client.post('/api/projects/limit-project-0/train').status_code, 200)
            self.assertEqual(self.client.post('/api/projects/limit-project-1/agent/runs', json={'goal': 'train it'}).status_code, 200)
            self.assertEqual(self.client.post('/api/projects/limit-project-2/agent/runs', json={'goal': 'train it'}).status_code, 429)

    def test_limit_is_per_client_ip_behind_the_gateway(self):
        with patch.dict(os.environ, {'AIDSO_TRUSTED_PROXY_HOPS': '1'}):
            first = {'X-Forwarded-For': '198.51.100.1'}
            for index in range(2):
                self.assertEqual(self.client.post(f'/api/projects/limit-project-{index}/train', headers=first).status_code, 200)
            self.assertEqual(self.client.post('/api/projects/limit-project-2/train', headers=first).status_code, 429)
            # A client cannot reset its budget by prepending its own X-Forwarded-For entry.
            spoof = {'X-Forwarded-For': '1.2.3.4, 198.51.100.1'}
            self.assertEqual(self.client.post('/api/projects/limit-project-2/train', headers=spoof).status_code, 429)
            self.assertEqual(self.client.post('/api/projects/limit-project-3/train', headers={'X-Forwarded-For': '198.51.100.2'}).status_code, 200)

    def test_project_creation_counts_only_when_it_starts_the_agent(self):
        with patch.dict(os.environ, {'AIDSO_AUTO_AGENT': '1'}):
            for _ in range(2):
                rate_limit.check('training', 'testclient', 2)
            response = self.client.post('/api/projects', data={'name': 'x', 'target_variable': 'y', 'dataset_path': 'nope'})
            self.assertEqual(response.status_code, 429)
            response = self.client.post('/api/projects', data={'name': 'x', 'target_variable': 'y', 'dataset_path': 'nope', 'auto_agent': 'false'})
            self.assertEqual(response.status_code, 400, 'without the agent it is not a training request')

    def test_limit_can_be_disabled(self):
        with patch.dict(os.environ, {'AIDSO_TRAINING_RATE_LIMIT': '0'}):
            for index in range(3):
                self.assertEqual(self.client.post(f'/api/projects/limit-project-{index}/train').status_code, 200)


class ObjectAuthorizationTests(unittest.TestCase):
    """Another signed-in user must not reach any object of the owner's project (BOLA/IDOR)."""

    @classmethod
    def setUpClass(cls):
        cls.owner = sign_up('owner_user')
        cls.intruder = sign_up('intruder_user')
        add_project('owner-project-abc', 'owner_user')
        add_project('ownerless-project-abc', None)
        with SessionLocal() as db:
            db.add(AgentRun(id='owner-run-1', project_id='owner-project-abc', username='owner_user', goal='g', mode='auto', status='completed'))
            db.add(ModelVersion(project_id='owner-project-abc', version=1, model_name='LR', problem_type='classification', metric_name='Weighted F1', artifact_path='models/v1.pkl', registered_by='agent', details_json={}))
            db.add(ApiKey(id=9001, project_id='owner-project-abc', name='k', key_prefix='aidso_', key_hash=ApiKey.hash_key('secret-key')))
            db.commit()

    def setUp(self):
        rate_limit._memory.clear()

    PROJECT = 'owner-project-abc'
    ROUTES = [
        ('get', '/api/projects/{p}'), ('get', '/api/projects/{p}/models'), ('post', '/api/projects/{p}/train'),
        ('get', '/api/projects/{p}/jobs'), ('get', '/api/projects/{p}/download-model'), ('get', '/api/projects/{p}/download-dataset'),
        ('get', '/api/projects/{p}/presigned-download-dataset'), ('get', '/api/projects/{p}/presigned-download-model'),
        ('get', '/api/projects/{p}/download-transformed'), ('get', '/api/projects/{p}/presigned-download-transformed'),
        ('post', '/api/projects/{p}/transform', {'feature_name': 'x', 'transformation': 'Drop Feature'}),
        ('post', '/api/projects/{p}/override', {'feature_name': 'x', 'user_choice': 'Drop Feature'}),
        ('post', '/api/projects/{p}/synthetic/generate', {}), ('get', '/api/projects/{p}/synthetic/download'),
        ('post', '/api/projects/{p}/synthetic/augment', {}),
        ('post', '/api/projects/{p}/chat', {'question': 'hi'}),
        ('post', '/api/projects/{p}/agent/runs', {'goal': 'steal it'}), ('get', '/api/projects/{p}/agent/runs'),
        ('get', '/api/projects/{p}/agent/runs/owner-run-1'), ('post', '/api/projects/{p}/agent/runs/owner-run-1/cancel'),
        ('post', '/api/projects/{p}/agent/runs/owner-run-1/decision', {'approve': True}),
        ('get', '/api/projects/{p}/agent/tools'), ('post', '/api/projects/{p}/agent', {'question': 'hi'}),
        ('post', '/api/projects/{p}/agent/stream', {'question': 'hi'}),
        ('get', '/api/projects/{p}/registry'), ('post', '/api/projects/{p}/registry', {}),
        ('get', '/api/projects/{p}/registry/1/download'),
        ('post', '/api/projects/{p}/champion', {'model_name': 'LR'}), ('post', '/api/projects/{p}/predict', {'rows': [{'x': 1}]}),
        ('get', '/api/projects/{p}/explain/0'), ('get', '/api/projects/{p}/monitor'),
        ('get', '/api/models/{p}/api-keys'), ('post', '/api/models/{p}/api-keys', {'name': 'mine'}),
        ('delete', '/api/models/{p}/api-keys/9001'),
        ('post', '/api/models/{p}/v1/predict', {'rows': [{'x': 1}]}), ('get', '/api/models/{p}/export-serving-bundle'),
    ]

    def call(self, client, route, project):
        method, path, *body = route
        kwargs = {'json': body[0]} if body else {}
        response = getattr(client, method)(path.format(p=project), **kwargs)
        # A route that does not exist also answers 404; that must not count as a refusal.
        self.assertNotEqual(response.status_code == 404 and response.json().get('detail'), 'Not Found', f'{route[:2]} does not exist')
        self.assertNotEqual(response.status_code, 405, f'{route[:2]} has no such method')
        return response

    def test_intruder_is_refused_on_every_project_route(self):
        for route in self.ROUTES:
            with self.subTest(route=route[:2]):
                response = self.call(self.intruder, route, self.PROJECT)
                self.assertIn(response.status_code, (401, 403, 404), f'{route[:2]} returned {response.status_code}: {response.text[:200]}')

    def test_ownerless_projects_are_refused_to_everyone(self):
        for route in [r for r in self.ROUTES if r[1].endswith(('api-keys', 'v1/predict', 'export-serving-bundle', '/{p}'))]:
            with self.subTest(route=route[:2]):
                response = self.call(self.owner, route, 'ownerless-project-abc')
                self.assertIn(response.status_code, (401, 403, 404), f'{route[:2]} returned {response.status_code}')

    def test_intruder_objects_were_not_changed(self):
        for route in self.ROUTES:
            self.call(self.intruder, route, self.PROJECT)
        with SessionLocal() as db:
            self.assertFalse(db.get(ApiKey, 9001).revoked)
            self.assertFalse(db.get(AgentRun, 'owner-run-1').cancel_requested)
            self.assertEqual(db.query(ApiKey).filter_by(project_id=self.PROJECT).count(), 1)
            self.assertEqual(db.query(TrainingJob).filter_by(project_id=self.PROJECT).count(), 0)
            self.assertEqual(db.query(ModelVersion).filter_by(project_id=self.PROJECT).count(), 1)

    def test_api_key_works_only_for_its_own_project(self):
        add_project('intruder-project-abc', 'intruder_user')
        response = TestClient(app).post('/api/models/intruder-project-abc/v1/predict', json={'rows': [{'x': 1}]},
                                        headers={'X-API-Key': 'secret-key'})
        self.assertEqual(response.status_code, 401, response.text)

    def test_intruder_cannot_use_owner_uploads_or_local_files(self):
        response = self.intruder.post('/api/projects', data={'name': 'x', 'target_variable': 'y',
                                                            'dataset_path': 'file:///anything/quarantine/abc.csv', 'auto_agent': 'false'})
        self.assertEqual(response.status_code, 400)
        response = self.intruder.get('/api/projects/download-local-file', params={'filename': 'owner-project-abc_data.csv'})
        self.assertEqual(response.status_code, 404)
        response = self.intruder.get('/api/projects/download-local-file', params={'filename': '../secrets.env'})
        self.assertEqual(response.status_code, 400)

    def test_list_shows_only_own_projects(self):
        ids = {project['id'] for project in self.intruder.get('/api/projects').json()}
        self.assertNotIn(self.PROJECT, ids)
        self.assertNotIn('ownerless-project-abc', ids)


if __name__ == '__main__':
    unittest.main()
