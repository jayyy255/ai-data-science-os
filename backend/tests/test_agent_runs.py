"""Run from backend: python -m unittest tests/test_agent_runs.py -v. Needs neither Docker, a worker nor a Gemini key.

Autonomous runs are exercised end to end; the training worker and the sandbox are simulated.
"""
import json
import os
import threading
import time
import unittest
from datetime import datetime
from unittest.mock import patch

from tests import test_agent as base  # isolated database, storage and seed data

os.environ['AIDSO_AGENT_POLL_SECONDS'] = '0.01'
os.environ['AIDSO_TRAINING_RATE_LIMIT'] = '0'  # these tests start many trainings; tests/test_rate_limit_and_authorization covers the limit

from langchain_core.messages import AIMessage
from database.connection import SessionLocal, engine
from database.models import AgentRun, DecisionMemory, KnowledgeCard, ModelVersion, Project, TimelineEvent, TrainingJob, User
from services.agent import runner
from services.agent.runner import execute_run, parse_goal, start_run
from services.storage.factory import get_storage_provider


def finish_training(validation=0.93, test=0.9, fail=None):
    """Stand in for the training worker: complete (or fail) every queued job."""
    storage = get_storage_provider()
    with SessionLocal() as db:
        for job in db.query(TrainingJob).filter(TrainingJob.status.in_(['queued', 'running'])).all():
            project = db.get(Project, job.project_id)
            card = db.query(KnowledgeCard).filter_by(project_id=job.project_id).first()
            job.started_at = job.completed_at = datetime.utcnow()
            if fail:
                job.status, job.metrics_json, project.status = 'failed', {'error': fail}, 'Failed'
                continue
            job.status = 'completed'
            job.metrics_json = {'best_model': 'XGBoost', 'best_metric': test,
                                'model_selection': {'selected_model': 'XGBoost', 'basis': 'validation', 'reason': 'Selected XGBoost by highest validation weighted F1'},
                                'hpo_trials': [{'trial': 1, 'model': 'XGBoost', 'params': {'eta': 0.1}, 'value': validation}]}
            project.status = 'Ready for Deployment'
            xgb, rf = (storage.upload_model(job.project_id, name, b'model-' + name.encode()) for name in ('xgboost', 'random_forest'))
            card.best_model, card.model_path, card.best_f1 = 'XGBoost', xgb, test
            card.models_comparison_json = {'XGBoost': {'status': 'Trained', 'metric': test, 'validation_metric': validation, 'hpo_trials': 1, 'artifact_path': xgb},
                                           'Random Forest': {'status': 'Trained', 'metric': test - 0.05, 'validation_metric': validation - 0.05, 'hpo_trials': 1, 'artifact_path': rf}}
            card.shap_global_json = [{'feature': 'spend', 'shap': 0.6, 'type': 'Native feature importance'}, {'feature': 'age', 'shap': 0.3, 'type': 'Native feature importance'}]
        db.commit()


class AgentRunTests(unittest.TestCase):
    counter = 0

    @classmethod
    def setUpClass(cls):
        cls.storage = get_storage_provider()
        with SessionLocal() as db:
            for username in ('runner', 'outsider'):
                if not db.query(User).filter_by(username=username).first():
                    db.add(User(full_name='Run User', username=username, email=username + '@example.test', password_hash='x'))
            db.commit()

    @classmethod
    def tearDownClass(cls):
        engine.dispose()

    def project(self, **options):
        AgentRunTests.counter += 1
        project_id = f'run{AgentRunTests.counter}'
        base.seed(project_id, 'runner', **options)
        return project_id

    def run_goal(self, project_id, goal, mode='auto', llm=None, worker=finish_training):
        with SessionLocal() as db, patch.object(runner, '_spawn'):
            run_id = start_run(db, db.get(Project, project_id), db.query(User).filter_by(username='runner').first(), goal, mode).id
        with patch('services.agent.actions.time.sleep', side_effect=lambda seconds: worker and worker()):
            execute_run(run_id, llm=llm, storage=self.storage)
        return self.load(run_id)

    def load(self, run_id):
        with SessionLocal() as db:
            return runner.serialize(db.get(AgentRun, run_id))

    def tools(self, run):
        return [(step['tool'], step['status']) for step in run['steps']]

    def test_goal_parsing_uses_project_names(self):
        with SessionLocal() as db:
            snapshot = base.build_context(db, db.get(Project, 'trained') or self._seed_shared(db), self.storage).snapshot
        self.assertEqual(parse_goal('Audit this project', snapshot)['intent'], 'audit')
        self.assertEqual(parse_goal('Try to improve the model', snapshot)['intent'], 'improve')
        plan = parse_goal('Retrain with Mean imputation and apply Discretize Binning to spend', snapshot)
        self.assertEqual((plan['intent'], plan['method'], plan['retrain'], plan['transformation']), ('build', 'Mean', True, ('spend', 'Discretize Binning')))
        self.assertEqual(parse_goal('Make XGBoost the champion', snapshot)['champion'], 'XGBoost')
        self.assertIsNone(parse_goal('Which model is the champion?', snapshot)['champion'])

    def _seed_shared(self, db):
        base.seed('trained', 'runner', trained=True)
        return db.get(Project, 'trained')

    def test_build_goal_inspects_trains_waits_and_verifies(self):
        project_id = self.project()
        run = self.run_goal(project_id, 'Build the best model for this dataset')
        self.assertEqual(run['status'], 'completed', run)
        self.assertEqual(run['planner'], 'local')
        self.assertEqual(self.tools(run), [
            ('dataset_overview', 'ok'), ('data_quality_report', 'ok'), ('class_balance', 'ok'),
            ('preprocessing_decisions', 'ok'), ('correlation_analysis', 'ok'), ('model_family', 'ok'),
            ('apply_preprocessing_plan', 'ok'), ('start_training', 'ok'), ('wait_for_training', 'ok'),
            ('model_leaderboard', 'ok'), ('feature_importance', 'ok'), ('hpo_trials', 'ok'), ('register_model', 'ok')])
        # Feature engineering from the profile: age (7% missing) is scaled after imputation instead of left raw.
        plan = next(step for step in run['steps'] if step['tool'] == 'apply_preprocessing_plan')
        self.assertEqual(plan['args']['changes'], [{'feature': 'age', 'transformation': 'Standard Scaling'}])
        # The dataset has missing values, so the sandbox screens imputation strategies ('Auto').
        start = next(step for step in run['steps'] if step['tool'] == 'start_training')
        self.assertEqual(start['args'], {'imputation_method': 'Auto'})
        self.assertIn('missing values', start['thought'])
        self.assertIn('version 1', run['report'])
        self.assertIn('**XGBoost**', run['report'])
        self.assertIn('## What I did', run['report'])
        self.assertIn('imbalanced', run['report'])
        self.assertNotIn('file://', json.dumps(run))
        with SessionLocal() as db:
            job = db.query(TrainingJob).filter_by(project_id=project_id).one()
            self.assertEqual((job.status, job.imputation_method), ('completed', 'Auto'))
            self.assertTrue(db.query(TimelineEvent).filter_by(project_id=project_id, title='Agent Started Training').count())
            version = db.query(ModelVersion).filter_by(project_id=project_id).one()
            self.assertEqual((version.version, version.model_name, version.registered_by, version.training_job_id), (1, 'XGBoost', 'agent', job.id))
            self.assertEqual(version.details_json['preprocessing']['age'], 'Standard Scaling')
            self.assertEqual(self.storage.download_file(version.artifact_path), b'model-xgboost')

    def test_audit_goal_changes_nothing(self):
        project_id = self.project(trained=True)
        run = self.run_goal(project_id, 'Audit this project and tell me what needs attention')
        self.assertEqual(run['status'], 'completed', run)
        self.assertFalse([step for step in run['steps'] if step['kind'] == 'action'])
        self.assertIn(('model_leaderboard', 'ok'), self.tools(run))
        self.assertIn('already had trained models', run['report'])
        with SessionLocal() as db:
            self.assertEqual(db.query(TrainingJob).filter_by(project_id=project_id).count(), 1)

    def test_existing_models_are_verified_not_retrained_unless_asked(self):
        project_id = self.project(trained=True)
        run = self.run_goal(project_id, 'Get me a deployable model')
        self.assertNotIn('start_training', [step['tool'] for step in run['steps']])
        run = self.run_goal(project_id, 'Retrain with Mean imputation')
        self.assertEqual(next(step for step in run['steps'] if step['tool'] == 'start_training')['args'], {'imputation_method': 'Mean'})
        self.assertEqual(run['status'], 'completed')

    def test_missing_worker_is_diagnosed_and_reported(self):
        project_id = self.project()
        with patch.dict(os.environ, {'AIDSO_AGENT_WORKER_GRACE_SECONDS': '0'}):
            run = self.run_goal(project_id, 'Train a model', worker=None)
        self.assertEqual(run['status'], 'failed')
        self.assertEqual(self.tools(run)[-3:], [('start_training', 'ok'), ('wait_for_training', 'error'), ('training_status', 'ok')])
        self.assertIn('no training worker picked it up', run['error'])
        self.assertIn('python worker/worker.py', run['report'])

    def test_failed_training_is_read_from_the_job_log(self):
        project_id = self.project()
        run = self.run_goal(project_id, 'Train a model', worker=lambda: finish_training(fail='LightGBM ran out of memory'))
        self.assertEqual(run['status'], 'failed')
        self.assertIn('ran out of memory', run['error'])
        self.assertEqual(self.tools(run)[-1], ('training_status', 'ok'))

    def test_improve_goal_restores_the_baseline_when_the_attempt_is_worse(self):
        project_id = self.project(trained=True)   # baseline: Random Forest, validation 0.91, Median imputation
        scores = iter([0.80, 0.91])
        run = self.run_goal(project_id, 'Try to improve the model', worker=lambda: finish_training(validation=next(scores)))
        self.assertEqual(run['status'], 'completed', run)
        starts = [step for step in run['steps'] if step['tool'] == 'start_training']
        self.assertEqual([step['args']['imputation_method'] for step in starts], ['Auto', 'Median'])
        plans = [step for step in run['steps'] if step['tool'] == 'apply_preprocessing_plan']
        self.assertEqual([step['args']['changes'] for step in plans],
                         [[{'feature': 'age', 'transformation': 'Standard Scaling'}], [{'feature': 'age', 'transformation': 'Impute Median'}]])
        self.assertIn('scored worse', plans[1]['thought'])
        self.assertIn('restore', run['report'])
        with SessionLocal() as db:   # the restored configuration is the original one
            decision = db.query(DecisionMemory).filter_by(project_id=project_id, feature_name='age').one()
            self.assertEqual(decision.user_choice, 'Impute Median')

        project_id = self.project(trained=True)
        run = self.run_goal(project_id, 'Try to improve the model', worker=lambda: finish_training(validation=0.97))
        self.assertEqual(len([step for step in run['steps'] if step['tool'] == 'start_training']), 1)
        self.assertIn('beats the starting point', run['report'])

    def test_requested_transformation_and_champion_go_through_the_real_routes(self):
        project_id = self.project(trained=True)
        self.storage.upload_dataset(f'{project_id}.csv', b'age,spend,segment,churn\n1,2,a,no\n3,4,b,yes\n')
        with SessionLocal() as db:
            db.get(Project, project_id).dataset_path = 'file://' + os.path.abspath(os.path.join(self.storage.local_fallback_dir, f'{project_id}.csv'))
            db.commit()
        sandbox = lambda operation, payload=None, files=None, with_audit=False: ({'before': 0.1, 'after': 0.2}, {'dataset.csv': b'x'}, {})
        with patch('routers.projects.run_operation', side_effect=sandbox) as transform:
            run = self.run_goal(project_id, 'Apply Discretize Binning to spend and retrain')
        self.assertEqual(run['status'], 'completed', run)
        self.assertEqual(transform.call_args.args[0], 'transform')
        order = [step['tool'] for step in run['steps']]
        self.assertLess(order.index('apply_transformation'), order.index('start_training'))
        with SessionLocal() as db:
            decision = db.query(DecisionMemory).filter_by(project_id=project_id, feature_name='spend').first()
            self.assertEqual((decision.override_active, decision.user_choice), (True, 'Discretize Binning'))

        with SessionLocal() as db:   # champion artifacts must exist for the route to read them
            card = db.query(KnowledgeCard).filter_by(project_id=project_id).first()
            path = self.storage.upload_dataset(f'{project_id}_rf.pkl', b'model')
            card.models_comparison_json = {name: {**item, 'artifact_path': path} for name, item in card.models_comparison_json.items()}
            db.commit()
        with patch('routers.inference.run_operation', return_value={'shap_global': [], 'top_features': []}):
            run = self.run_goal(project_id, 'Make Random Forest the champion')
        self.assertIn(('select_champion', 'ok'), self.tools(run))
        with SessionLocal() as db:
            self.assertEqual(db.query(KnowledgeCard).filter_by(project_id=project_id).first().best_model, 'Random Forest')
            self.assertIn('[Project agent]', db.query(TimelineEvent).filter_by(project_id=project_id, title='Champion Model Selected').first().description)

    def background(self, project_id, goal, mode):
        with SessionLocal() as db, patch.object(runner, '_spawn'):
            run_id = start_run(db, db.get(Project, project_id), db.query(User).filter_by(username='runner').first(), goal, mode).id

        def work():
            with patch('services.agent.actions.time.sleep', side_effect=lambda seconds: finish_training()):
                execute_run(run_id, llm=None, storage=self.storage)
        thread = threading.Thread(target=work)
        thread.start()
        return run_id, thread

    def wait_for(self, run_id, status):
        deadline = time.monotonic() + 20
        while time.monotonic() < deadline:
            run = self.load(run_id)
            if run['status'] == status:
                return run
            time.sleep(0.05)
        self.fail(f"run never reached {status}: {self.load(run_id)['status']}")

    def decide(self, run_id, decision):
        with SessionLocal() as db:
            db.get(AgentRun, run_id).decision = decision
            db.commit()

    def test_review_mode_waits_for_approval_before_changing_the_project(self):
        project_id = self.project()
        run_id, thread = self.background(project_id, 'Build a model', 'review')
        run = self.wait_for(run_id, 'waiting_approval')
        self.assertEqual(run['pending']['tool'], 'apply_preprocessing_plan')
        self.assertEqual(run['steps'][-1]['status'], 'running')
        with SessionLocal() as db:   # nothing happened yet
            self.assertFalse(db.query(DecisionMemory).filter_by(project_id=project_id, feature_name='age').one().override_active)
        approved = []
        while True:   # approve each change as it comes: plan, training, registration
            run = self.load(run_id)
            if run['status'] == 'waiting_approval' and run['pending']['tool'] not in approved[-1:]:
                approved.append(run['pending']['tool'])
                self.assertTrue(run['pending']['description'])
                self.decide(run_id, 'approve')
            if not thread.is_alive():
                break
            time.sleep(0.05)
        thread.join(30)
        self.assertEqual(approved, ['apply_preprocessing_plan', 'start_training', 'register_model'])
        run = self.load(run_id)
        self.assertEqual(run['status'], 'completed', run)
        self.assertIsNone(run['pending'])
        self.assertIn(('wait_for_training', 'ok'), self.tools(run))

        project_id = self.project()
        run_id, thread = self.background(project_id, 'Build a model', 'review')
        self.wait_for(run_id, 'waiting_approval')
        self.decide(run_id, 'reject')
        thread.join(30)
        run = self.load(run_id)
        self.assertEqual(run['status'], 'cancelled')
        self.assertEqual(self.tools(run)[-1], ('apply_preprocessing_plan', 'rejected'))
        self.assertIn('You declined', run['report'])
        with SessionLocal() as db:
            self.assertEqual(db.query(TrainingJob).filter_by(project_id=project_id).count(), 0)

    def test_cancel_stops_a_run_that_is_waiting_on_training(self):
        project_id = self.project()
        with SessionLocal() as db, patch.object(runner, '_spawn'):
            run_id = start_run(db, db.get(Project, project_id), db.query(User).filter_by(username='runner').first(), 'Train a model').id

        def cancel(seconds):
            with SessionLocal() as db:
                db.get(AgentRun, run_id).cancel_requested = True
                db.commit()
        with patch('services.agent.actions.time.sleep', side_effect=cancel):
            execute_run(run_id, llm=None, storage=self.storage)
        run = self.load(run_id)
        self.assertEqual(run['status'], 'cancelled')
        self.assertEqual(self.tools(run)[-1], ('wait_for_training', 'error'))

    def test_model_driven_run_acts_then_reports(self):
        project_id = self.project()
        model = base.ScriptedModel([
            AIMessage(content='Checking the data first.', tool_calls=[base.call('dataset_overview')]),
            AIMessage(content='Training now.', tool_calls=[base.call('start_training', imputation_method='Median'), base.call('wait_for_training')]),
            AIMessage(content='', tool_calls=[base.call('model_leaderboard')]),
            AIMessage(content='## Outcome\nXGBoost is the champion.'),
        ])
        run = self.run_goal(project_id, 'Build a model', llm=model)
        self.assertEqual((run['status'], run['planner']), ('completed', 'gemini'))
        # wait_for_training was not usable when the turn began; it became usable after start_training ran.
        self.assertNotIn('wait_for_training', model.offered[0])
        self.assertIn('start_training', model.offered[0])
        self.assertNotIn('propose_training', model.offered[0])
        self.assertEqual(self.tools(run), [('dataset_overview', 'ok'), ('start_training', 'ok'), ('wait_for_training', 'ok'), ('model_leaderboard', 'ok')])
        self.assertEqual(run['steps'][1]['thought'], 'Training now.')
        self.assertEqual(run['report'], '## Outcome\nXGBoost is the champion.')
        self.assertIn('not a chatbot', model.seen[0][0].content)

    def test_goal_can_restrict_training_to_part_of_the_family(self):
        with SessionLocal() as db:
            snapshot = base.build_context(db, db.get(Project, self.project()), self.storage).snapshot
        self.assertEqual(parse_goal('Train only XGBoost and LightGBM', snapshot)['models'], ['XGBoost', 'LightGBM'])
        self.assertEqual(parse_goal('Try just the linear model', snapshot)['models'], ['Logistic Regression'])
        self.assertEqual(parse_goal('Retrain using only the boosted models', snapshot)['models'], ['XGBoost', 'LightGBM'])
        self.assertIsNone(parse_goal('Build the best model', snapshot)['models'])
        self.assertIsNone(parse_goal('Make XGBoost the champion', snapshot)['models'])

        project_id = self.project(trained=True)
        run = self.run_goal(project_id, 'Retrain using only the tree-based models', worker=lambda: finish_training(validation=0.88))
        self.assertEqual(run['status'], 'completed', run)
        start = next(step for step in run['steps'] if step['tool'] == 'start_training')
        self.assertEqual(start['args']['models'], ['Random Forest', 'Extra Trees'])
        self.assertIn('previous champion', run['report'])   # baseline validation 0.91 beat this run's 0.88
        self.assertIn('only Random Forest, Extra Trees', start['thought'])
        with SessionLocal() as db:
            job = db.query(TrainingJob).filter_by(project_id=project_id).order_by(TrainingJob.id.desc()).first()
            self.assertEqual(job.models_json, ['Random Forest', 'Extra Trees'])

        project_id = self.project(problem_type='regression')
        run = self.run_goal(project_id, 'Build a model')
        family = next(step for step in run['steps'] if step['tool'] == 'model_family')
        self.assertIn('Ridge Regression', family['headline'])
        self.assertNotIn('Logistic', family['headline'])
        with SessionLocal() as db:
            self.assertIsNone(db.query(TrainingJob).filter_by(project_id=project_id).one().models_json)   # whole family

    def test_preprocessing_recommendations_follow_the_data(self):
        from services.agent.tools import recommend_plan
        project_id = self.project()
        with SessionLocal() as db:
            project = db.get(Project, project_id)
            profile = dict(project.eda_profile_json)
            profile['features'] = profile['features'] + [
                {'name': 'customer_id', 'type': 'object', 'semantic_type': 'categorical', 'missing': 0, 'unique': 200},
                {'name': 'blank', 'type': 'float64', 'semantic_type': 'numerical', 'missing': 100, 'unique': 0},
                {'name': 'country', 'type': 'object', 'semantic_type': 'categorical', 'missing': 0, 'unique': 1},
                {'name': 'income', 'type': 'float64', 'semantic_type': 'numerical', 'missing': 0, 'unique': 180},
                {'name': 'review', 'type': 'object', 'semantic_type': 'text', 'missing': 0, 'unique': 199}]
            profile['distributions'] = {**profile['distributions'], 'income': [{'bin': str(i), 'count': count} for i, count in enumerate([140, 30, 12, 8, 5, 3, 1, 1])]}
            project.eda_profile_json = profile
            for name in ('customer_id', 'blank', 'country', 'income', 'review'):
                db.add(DecisionMemory(project_id=project_id, feature_name=name, decision='Standard Scaling' if name in ('blank', 'income') else 'One-Hot Encoding', reason='default', confidence=.9))
            db.commit()
            plan = {item['feature']: item['transformation'] for item in recommend_plan(base.build_context(db, db.get(Project, project_id), self.storage))}
        self.assertEqual(plan, {'age': 'Standard Scaling', 'customer_id': 'Drop Feature', 'blank': 'Drop Feature', 'country': 'Drop Feature',
                                'income': 'Power Transform', 'review': 'TF-IDF Vectorization'})

    def test_registry_api_lists_registers_and_downloads_versions(self):
        from fastapi.testclient import TestClient
        from main import app
        client, other = TestClient(app), TestClient(app)
        for session, username in ((client, 'regowner'), (other, 'regother')):
            self.assertEqual(session.post('/api/auth/signup', json={'full_name': 'Registry User', 'username': username, 'email': username + '@example.test', 'password': 'test-password-123'}).status_code, 200)
        base.seed('regproject', 'regowner', trained=True)
        with SessionLocal() as db:   # give the champion a real artifact
            card = db.query(KnowledgeCard).filter_by(project_id='regproject').one()
            card.model_path = self.storage.upload_model('regproject', 'random_forest', b'champion-bytes')
            db.commit()
            job = db.query(TrainingJob).filter_by(project_id='regproject').order_by(TrainingJob.id.desc()).first()
            job.metrics_json = {**(job.metrics_json or {}), 'environment': {'python': '3.12.0', 'scikit-learn': '1.9.1', 'xgboost': '3.2.0'}}
            db.commit()
        self.assertEqual(client.get('/api/projects/regproject/registry').json(), {'versions': []})
        first = client.post('/api/projects/regproject/registry', json={'note': 'first release'})
        self.assertEqual(first.status_code, 200, first.text)
        self.assertEqual(first.json()['details']['environment']['xgboost'], '3.2.0')   # library versions kept with the version
        self.assertEqual((first.json()['version'], first.json()['model_name'], first.json()['registered_by']), (1, 'Random Forest', 'user'))
        self.assertEqual(client.post('/api/projects/regproject/registry').status_code, 409)   # same job and model: nothing new to register
        download = client.get('/api/projects/regproject/registry/1/download')
        self.assertEqual((download.status_code, download.content), (200, b'champion-bytes'))
        self.assertIn('_v1_Random_Forest.pkl', download.headers['content-disposition'])
        with SessionLocal() as db:   # retraining overwrites the candidate file; the registered copy must not change
            self.storage.upload_model('regproject', 'random_forest', b'retrained-bytes')
        self.assertEqual(client.get('/api/projects/regproject/registry/1/download').content, b'champion-bytes')
        self.assertEqual(other.get('/api/projects/regproject/registry').status_code, 404)
        self.assertEqual(other.get('/api/projects/regproject/registry/1/download').status_code, 404)
        self.assertEqual(client.get('/api/projects/regproject/registry/9/download').status_code, 404)
        client.close(); other.close()

    def test_new_project_is_handed_to_the_agent_after_validation(self):
        from fastapi.testclient import TestClient
        from main import app
        client = TestClient(app)
        self.assertEqual(client.post('/api/auth/signup', json={'full_name': 'New User', 'username': 'newproject', 'email': 'newproject@example.test', 'password': 'test-password-123'}).status_code, 200)
        profile = {**base.PROFILE}
        with patch('routers.projects.validate_upload', return_value=('file:///approved/data.csv', profile)) as validated, \
             patch.dict(os.environ, {'AIDSO_AUTO_AGENT': '1'}), patch.object(runner, '_spawn') as spawn:
            response = client.post('/api/projects', data={'name': 'Churn', 'target_variable': 'churn', 'goal': 'Reduce churn among premium customers'},
                                   files={'file': ('data.csv', b'age,spend,segment,churn\n1,2,a,no\n', 'text/csv')})
        self.assertEqual(response.status_code, 200, response.text)
        validated.assert_called_once()          # the agent only starts after quarantine and validation passed
        body = response.json()
        spawn.assert_called_once_with(body['agent_run']['id'])
        self.assertEqual(body['agent_run']['goal'], 'Build the best model to predict churn. Project goal: Reduce churn among premium customers')
        self.assertEqual(body['project']['description'], 'Reduce churn among premium customers')
        with SessionLocal() as db:
            snapshot = base.build_context(db, db.get(Project, body['project']['id']), self.storage).snapshot
        self.assertEqual(parse_goal(body['agent_run']['goal'], snapshot)['intent'], 'build')   # 'reduce churn' must not read as an audit or improve goal
        with patch('routers.projects.validate_upload', return_value=('file:///approved/other.csv', profile)), patch.object(runner, '_spawn') as spawn:
            response = client.post('/api/projects', data={'name': 'Manual', 'target_variable': 'churn', 'auto_agent': 'false'},
                                   files={'file': ('data.csv', b'age,spend,segment,churn\n1,2,a,no\n', 'text/csv')})
        self.assertIsNone(response.json()['agent_run'])
        spawn.assert_not_called()
        client.close()

    def test_async_creation_returns_202_and_reports_progress(self):
        from fastapi import HTTPException
        from fastapi.testclient import TestClient
        from main import app
        client = TestClient(app)
        self.assertEqual(client.post('/api/auth/signup', json={'full_name': 'Async User', 'username': 'asyncmaker', 'email': 'asyncmaker@example.test', 'password': 'test-password-123'}).status_code, 200)

        def poll(location):
            for _ in range(200):
                body = client.get(location).json()
                if body['status'] in ('completed', 'failed'):
                    return body
                time.sleep(0.05)
            self.fail('the creation never finished')
        upload = {'file': ('data.csv', b'age,spend,segment,churn\n1,2,a,no\n', 'text/csv')}
        with patch('routers.projects.validate_upload', return_value=('file:///approved/data.csv', {**base.PROFILE})),              patch.dict(os.environ, {'AIDSO_AUTO_AGENT': '1'}), patch.object(runner, '_spawn'):
            response = client.post('/api/projects', data={'name': 'Async churn', 'target_variable': 'churn'}, files=upload, headers={'Prefer': 'respond-async'})
            self.assertEqual(response.status_code, 202, response.text)
            self.assertEqual(response.headers['location'], f"/api/projects/creations/{response.json()['id']}")
            done = poll(response.headers['location'])
        self.assertEqual(done['status'], 'completed', done)
        self.assertTrue(client.get(f"/api/projects/{done['project_id']}").status_code == 200)
        self.assertEqual(done['agent_run']['status'], 'queued')

        with patch('routers.projects.validate_upload', side_effect=HTTPException(400, 'Target column churn is missing')):
            response = client.post('/api/projects', data={'name': 'Broken', 'target_variable': 'churn', 'auto_agent': 'false'}, files=upload, headers={'Prefer': 'respond-async'})
            failed = poll(response.headers['location'])
        self.assertEqual((failed['status'], failed['error_kind'], failed['error']), ('failed', 'input', 'Target column churn is missing'))
        outsider = TestClient(app)
        outsider.post('/api/auth/signup', json={'full_name': 'Other', 'username': 'asyncother', 'email': 'asyncother@example.test', 'password': 'test-password-123'})
        self.assertEqual(outsider.get(response.headers['location']).status_code, 404)
        client.close(); outsider.close()

    def test_api_starts_lists_and_guards_runs(self):
        from fastapi.testclient import TestClient
        from main import app
        client, other = TestClient(app), TestClient(app)
        for session, username in ((client, 'apirunner'), (other, 'apiother')):
            self.assertEqual(session.post('/api/auth/signup', json={'full_name': 'Api User', 'username': username, 'email': username + '@example.test', 'password': 'test-password-123'}).status_code, 200)
        base.seed('apiproject', 'apirunner', trained=True)
        with patch.object(runner, '_spawn') as spawn:
            response = client.post('/api/projects/apiproject/agent/runs', json={'goal': 'Audit this project', 'mode': 'review'})
            self.assertEqual(response.status_code, 200, response.text)
            run = response.json()
            spawn.assert_called_once_with(run['id'])
            self.assertEqual((run['status'], run['mode']), ('queued', 'review'))
            self.assertEqual(client.post('/api/projects/apiproject/agent/runs', json={'goal': 'Another goal'}).status_code, 409)
        self.assertEqual(other.post('/api/projects/apiproject/agent/runs', json={'goal': 'Audit this project'}).status_code, 404)
        self.assertEqual(other.get(f"/api/projects/apiproject/agent/runs/{run['id']}").status_code, 404)
        self.assertEqual(other.post(f"/api/projects/apiproject/agent/runs/{run['id']}/cancel").status_code, 404)
        self.assertEqual(client.post(f"/api/projects/apiproject/agent/runs/{run['id']}/decision", json={'approve': True}).status_code, 409)
        self.assertEqual(client.get('/api/projects/apiproject/agent/runs').json()['runs'][0]['id'], run['id'])
        self.assertEqual(client.post(f"/api/projects/apiproject/agent/runs/{run['id']}/cancel").status_code, 200)
        with patch.object(runner, '_spawn') as spawn:
            runner.recover_interrupted_runs()   # a cancelled run nobody is driving is closed, not resumed
        spawn.assert_not_called()
        detail = client.get(f"/api/projects/apiproject/agent/runs/{run['id']}").json()
        self.assertEqual(detail['status'], 'cancelled')
        client.close(); other.close()


class Crash(BaseException):
    """Stands in for the API process dying: nothing in the run catches it."""


class AgentResumeTests(unittest.TestCase):
    """A run whose process dies is resumed from its checkpoint without repeating side effects."""
    counter = 0

    @classmethod
    def setUpClass(cls):
        cls.storage = get_storage_provider()
        with SessionLocal() as db:
            if not db.query(User).filter_by(username='runner').first():
                db.add(User(full_name='Run User', username='runner', email='runner@example.test', password_hash='x'))
                db.commit()

    def project(self):
        AgentResumeTests.counter += 1
        project_id = f'resume{AgentResumeTests.counter}'
        base.seed(project_id, 'runner')
        return project_id

    def load(self, run_id):
        with SessionLocal() as db:
            return runner.serialize(db.get(AgentRun, run_id))

    def start(self, project_id, goal='Build the best model to predict churn'):
        with SessionLocal() as db, patch.object(runner, '_spawn'):
            return start_run(db, db.get(Project, project_id), db.query(User).filter_by(username='runner').first(), goal).id

    def expire_lease(self, run_id):
        with SessionLocal() as db:
            db.get(AgentRun, run_id).lease_until = datetime(2000, 1, 1)
            db.commit()

    def jobs(self, project_id):
        with SessionLocal() as db:
            return db.query(TrainingJob).filter_by(project_id=project_id).count()

    def test_run_resumes_after_dying_while_waiting_for_training(self):
        project_id = self.project()
        run_id = self.start(project_id)

        def die(seconds):
            if seconds == float(os.environ['AIDSO_AGENT_POLL_SECONDS']):   # time.sleep is global: only die in the wait loop
                raise Crash()
        with patch('services.agent.actions.time.sleep', side_effect=die), self.assertRaises(Crash):
            execute_run(run_id, llm=None, storage=self.storage)
        crashed = self.load(run_id)
        self.assertEqual(crashed['status'], 'running')
        self.assertEqual(self.jobs(project_id), 1)
        self.assertIsNone(runner.claim(run_id), 'a live lease must not be taken over')

        self.expire_lease(run_id)
        with patch('services.agent.actions.time.sleep', side_effect=lambda seconds: finish_training()):
            execute_run(run_id, llm=None, storage=self.storage)
        run = self.load(run_id)
        self.assertEqual(run['status'], 'completed', run['error'])
        self.assertEqual(self.jobs(project_id), 1, 'the resumed run must wait on the job it queued, not queue another')
        tools = [step['tool'] for step in run['steps']]
        self.assertEqual(tools.count('start_training'), 1)
        self.assertEqual(tools.count('wait_for_training'), 1)
        self.assertEqual(len({step['call_id'] for step in run['steps']}), len(run['steps']))
        with SessionLocal() as db:
            row = db.get(AgentRun, run_id)
            self.assertEqual((row.resumes, row.owner), (1, None))
            self.assertEqual(db.query(ModelVersion).filter_by(project_id=project_id).count(), 1)

    def test_interrupted_training_request_reuses_its_job(self):
        from routers import training
        project_id = self.project()
        run_id = self.start(project_id)
        real = training.queue_training

        def queue_then_die(*args, **kwargs):
            real(*args, **kwargs)
            raise Crash()     # the job row is committed, the step's result is not
        with patch.object(training, 'queue_training', side_effect=queue_then_die), self.assertRaises(Crash):
            execute_run(run_id, llm=None, storage=self.storage)
        self.assertEqual(self.jobs(project_id), 1)
        self.expire_lease(run_id)
        with patch('services.agent.actions.time.sleep', side_effect=lambda seconds: finish_training()):
            execute_run(run_id, llm=None, storage=self.storage)
        run = self.load(run_id)
        self.assertEqual(run['status'], 'completed', run['error'])
        self.assertEqual(self.jobs(project_id), 1, 'repeating the step with its request key must reuse the queued job')
        with SessionLocal() as db:
            self.assertEqual(db.query(TimelineEvent).filter_by(project_id=project_id, title='Agent Started Training').count(), 1)

    def test_sweeper_resumes_orphans_and_gives_up_after_three_interruptions(self):
        project_id = self.project()
        run_id = self.start(project_id)
        with SessionLocal() as db:
            run = db.get(AgentRun, run_id)
            run.status, run.owner, run.lease_until = 'running', 'dead-host:1:abc', datetime(2000, 1, 1)
            db.commit()
        with patch.object(runner, '_spawn') as spawn:
            self.assertIn(run_id, runner.recover_interrupted_runs())
        spawn.assert_any_call(run_id)
        with SessionLocal() as db:
            db.get(AgentRun, run_id).resumes = runner.MAX_RESUMES
            db.commit()
        with patch.object(runner, '_spawn'):
            self.assertNotIn(run_id, runner.recover_interrupted_runs())
        run = self.load(run_id)
        self.assertEqual(run['status'], 'failed')
        self.assertIn('interrupted 4 times', run['error'])

    def test_a_process_that_lost_its_lease_stops_without_writing(self):
        project_id = self.project()
        run_id = self.start(project_id)
        owner, _ = runner.claim(run_id)
        lease = runner.Lease(run_id, owner)
        with SessionLocal() as db:
            db.get(AgentRun, run_id).owner = 'someone-else'
            db.commit()
        self.assertFalse(lease.renew_once())
        recorder = runner.Recorder(run_id, lease)
        self.assertTrue(recorder.cancelled())
        with self.assertRaises(runner.LeaseLost):
            recorder.guard()
        recorder.update(status='failed')          # ignored: the run is not ours any more
        self.assertNotEqual(self.load(run_id)['status'], 'failed')


if __name__ == '__main__':
    unittest.main()
