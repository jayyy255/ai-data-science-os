"""Run from backend: python -m unittest tests/test_model_families.py -v.

Trains every task family for real, in-process (the same code the sandbox runs), so it needs no Docker.
"""
import os
import tempfile
import unittest
import warnings
from pathlib import Path

Path('tmp').mkdir(exist_ok=True)
test_directory = tempfile.TemporaryDirectory(dir=Path('tmp').resolve())
os.environ['DATABASE_URL'] = 'sqlite:///' + (Path(test_directory.name) / 'families.db').as_posix()
os.environ['LOCAL_STORAGE_DIR'] = str(Path(test_directory.name) / 'artifacts')
os.environ['ENVIRONMENT'] = 'local'
os.environ['AIDSO_MALWARE_SCANNER'] = 'development'
os.environ['AIDSO_LOAD_ENV_FILE'] = '0'
os.environ['AIDSO_AUTO_AGENT'] = '0'  # project creation must not start background agent runs in tests
os.environ['AIDSO_TRAINING_RATE_LIMIT'] = '0'  # these tests start many trainings; tests/test_rate_limit_and_authorization covers the limit
for name in ('MINIO_ENDPOINT', 'REDIS_URL', 'GEMINI_API_KEY'):
    os.environ.pop(name, None)

import database.connection
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
database.connection.DATABASE_URL = os.environ['DATABASE_URL']
database.connection.engine = create_engine(os.environ['DATABASE_URL'], connect_args={'check_same_thread': False})
database.connection.SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=database.connection.engine)

import numpy as np
import optuna
import pandas as pd
from fastapi.testclient import TestClient
from main import app
from database.connection import SessionLocal, engine
from database.models import KnowledgeCard, Project, TimelineEvent, TrainingJob
from database.schema import initialize_database
from sandbox.operations import ArtifactSink, execute
from sandbox.training import train
from services.model_search import family, family_names, model_factories, resolve_models, Traits

initialize_database(engine)
optuna.logging.set_verbosity(optuna.logging.WARNING)
warnings.filterwarnings('ignore')


def frame(kind, imbalanced=False, outliers=False, rows=240):
    rng = np.random.default_rng(5)
    data = pd.DataFrame({'age': rng.integers(18, 70, rows).astype(float), 'spend': rng.normal(80, 20, rows),
                         'segment': rng.choice(['basic', 'premium'], rows)})
    data.loc[::17, 'age'] = np.nan
    if kind == 'regression':
        data['target'] = data.spend * 2 + rng.normal(0, 4, rows) + (np.where(rng.random(rows) < .04, 300, 0) if outliers else 0)
    else:
        data['target'] = np.where(data.spend > (110 if imbalanced else 82), 'yes', 'no')
    return data


class FamilyRegistryTests(unittest.TestCase):
    def test_each_task_has_its_own_five_model_lineup(self):
        classification, regression = family_names('classification'), family_names('regression')
        self.assertEqual(classification, ['Logistic Regression', 'Random Forest', 'Extra Trees', 'XGBoost', 'LightGBM'])
        self.assertEqual(regression, ['Ridge Regression', 'Random Forest', 'Gradient Boosting', 'XGBoost', 'LightGBM'])
        self.assertTrue(all(item['summary'] and item['strength'] for item in family('regression')))
        with self.assertRaises(ValueError):
            family('time_series')

    def test_subsets_are_validated_against_the_task(self):
        self.assertEqual(resolve_models('regression', None), family_names('regression'))
        self.assertEqual(resolve_models('regression', ['lightgbm', 'Ridge Regression', 'LightGBM']), ['Ridge Regression', 'LightGBM'])
        with self.assertRaisesRegex(ValueError, 'Logistic Regression'):
            resolve_models('regression', ['Logistic Regression'])
        self.assertEqual(list(model_factories(True, Traits(), ['XGBoost'])), ['XGBoost'])

    def test_search_space_adapts_to_the_data(self):
        def params(classification, traits, name):
            study = optuna.create_study()
            study.optimize(lambda trial: (model_factories(classification, traits)[name](trial), 0)[1], n_trials=1)
            return set(study.trials[0].params)
        self.assertNotIn('class_weight', params(True, Traits(imbalanced=False), 'LightGBM'))
        self.assertIn('class_weight', params(True, Traits(imbalanced=True), 'LightGBM'))
        self.assertIn('scale_pos_weight', params(True, Traits(classes=2, imbalanced=True), 'XGBoost'))
        self.assertNotIn('scale_pos_weight', params(True, Traits(classes=3, imbalanced=True), 'XGBoost'))
        self.assertEqual(model_factories(False, Traits())['Gradient Boosting'](optuna.trial.FixedTrial({
            'loss': 'squared_error', 'learning_rate': .1, 'max_leaf_nodes': 16, 'l2_regularization': .01, 'max_iter': 80})).loss, 'squared_error')
        self.assertIn('objective', params(False, Traits(target_outliers=True), 'LightGBM'))


class FamilyTrainingTests(unittest.TestCase):
    def fit(self, data, kind, models=None):
        config = {'target': 'target', 'problem_type': kind, 'imputation_method': 'Median', 'choices': {}}
        if models:
            config['models'] = models
        sink = ArtifactSink()
        return train(data.to_csv(index=False).encode(), config, sink), sink.artifacts

    def test_classification_family_trains_and_serves(self):
        data = frame('classification', imbalanced=True)
        result, artifacts = self.fit(data, 'classification')
        self.assertEqual(result['model_family']['models'], family_names('classification'))
        self.assertEqual(result['model_family']['traits'], {'classes': 2, 'imbalanced': True})
        self.assertEqual({item['status'] for item in result['models_comparison'].values()}, {'Trained'})
        self.assertIn('class_weight', result['models_comparison']['LightGBM']['best_params'])
        payload = {'target': 'target', 'problem_type': 'classification'}
        for name, item in result['models_comparison'].items():   # every family member must work downstream
            model = artifacts[item['artifact_path']]
            prediction = execute('predict', {**payload, 'rows': data.drop(columns=['target']).head(2).to_dict('records')}, {'model.pkl': model})[0]
            self.assertEqual(len(prediction['probabilities']), 2, name)
            self.assertTrue(execute('explain', {**payload, 'row_index': 0}, {'model.pkl': model, 'dataset.csv': data.to_csv(index=False).encode()})[0]['drivers'], name)

    def test_regression_family_and_subset(self):
        data = frame('regression', outliers=True)
        result, artifacts = self.fit(data, 'regression')
        self.assertEqual(list(result['models_comparison']), family_names('regression'))
        self.assertTrue(result['model_family']['traits']['target_outliers'])
        self.assertEqual({item['status'] for item in result['models_comparison'].values()}, {'Trained'})
        ridge = artifacts[result['models_comparison']['Ridge Regression']['artifact_path']]
        self.assertTrue(execute('champion', {'target': 'target', 'problem_type': 'regression'}, {'model.pkl': ridge, 'dataset.csv': data.to_csv(index=False).encode()})[0]['top_features'])
        result, _ = self.fit(data, 'regression', ['Ridge Regression', 'LightGBM'])
        self.assertEqual(list(result['models_comparison']), ['Ridge Regression', 'LightGBM'])
        self.assertIn(result['best_model'], ('Ridge Regression', 'LightGBM'))


class FeatureEngineeringTrainingTests(unittest.TestCase):
    def test_drop_power_transform_and_imputation_screening(self):
        data = frame('regression').assign(customer_id=lambda df: [f'C{i}' for i in range(len(df))], empty=np.nan)
        data['spend'] = np.exp(data['spend'] / 25)   # strongly right-skewed
        config = {'target': 'target', 'problem_type': 'regression', 'imputation_method': 'Auto', 'models': ['Ridge Regression', 'LightGBM'],
                  'choices': {'customer_id': 'Drop Feature', 'empty': 'Drop Feature', 'spend': 'Power Transform', 'age': 'Standard Scaling'}}
        sink = ArtifactSink()
        result = train(data.to_csv(index=False).encode(), config, sink)
        screening = result['imputation']['screening']
        self.assertEqual([item['imputation'] for item in screening], ['Median', 'Mean', 'KNN'])   # age has missing values
        best = min(screening, key=lambda item: item['validation_metric'])['imputation']
        self.assertEqual(result['imputation']['method'], best)
        self.assertIn('imputation_screening', [event['event'] for event in result['execution_log']])
        model = artifacts = sink.artifacts[result['models_comparison'][result['best_model']]['artifact_path']]
        import pickle
        pipeline = pickle.loads(model)
        names = list(pipeline.named_steps['preprocess'].get_feature_names_out())
        self.assertNotIn('customer_id', ' '.join(names))
        self.assertNotIn('empty', names)
        self.assertIn('spend', names)
        prediction = execute('predict', {'target': 'target', 'problem_type': 'regression', 'rows': data.drop(columns=['target']).head(3).to_dict('records')}, {'model.pkl': model})[0]
        self.assertEqual(len(prediction['predictions']), 3)

        without_missing = frame('regression').fillna({'age': 30})
        result = train(without_missing.to_csv(index=False).encode(), {**config, 'choices': {}}, ArtifactSink())
        self.assertEqual([item['imputation'] for item in result['imputation']['screening']], ['Median'])

    def test_numbers_written_as_text_are_read_as_numbers(self):
        # Telco-style export: a numeric column with blank and "?" placeholders arrives as text.
        from services.preprocessing import coerce_numeric_text
        mixed = pd.DataFrame({'charges': ['10.5', ' ', '?', '20'], 'code': ['1', 'x', '2', None], 'empty': ['', ' ', None, '']})
        coerced = coerce_numeric_text(mixed)
        self.assertEqual(str(coerced['charges'].dtype), 'float64')
        self.assertEqual(int(coerced['charges'].isna().sum()), 2)
        self.assertEqual(coerced['code'].dtype, object)    # a real word keeps the column as text
        self.assertEqual(coerced['empty'].dtype, object)   # nothing numeric to go on

        data = frame('regression')
        data['charges'] = data['spend'].round(2).astype(str)
        data.loc[data.index[:5], 'charges'] = ' '
        profile = execute('profile', {'target': 'target'}, {'dataset.csv': data.to_csv(index=False).encode()})[0]
        self.assertIn('charges', profile['correlations']['columns'])   # profiled as numeric, not as a near-unique category
        result, artifacts = FamilyTrainingTests.fit(self, data, 'regression', ['Ridge Regression'])
        self.assertIn('scikit-learn', result['environment'])            # versions the pickle needs travel with the result
        model = artifacts[result['models_comparison']['Ridge Regression']['artifact_path']]
        raw = data.drop(columns=['target']).head(3).to_dict('records')  # raw rows, blanks included
        predictions = execute('predict', {'target': 'target', 'problem_type': 'regression', 'rows': raw}, {'model.pkl': model})[0]
        self.assertEqual(len(predictions['predictions']), 3)
        self.assertTrue(all(np.isfinite(value) for value in predictions['predictions']))

    def test_dropping_every_column_is_rejected(self):
        from services.preprocessing import build_preprocessor
        with self.assertRaisesRegex(ValueError, 'keep at least one'):
            build_preprocessor(pd.DataFrame({'a': [1, 2], 'b': ['x', 'y']}), {'a': 'Drop Feature', 'b': 'Drop Feature'})


class TrainingApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app)
        assert cls.client.post('/api/auth/signup', json={'full_name': 'Family User', 'username': 'family', 'email': 'family@example.test', 'password': 'test-password-123'}).status_code == 200
        with SessionLocal() as db:
            for project_id, kind in (('fam-class', 'classification'), ('fam-reg', 'regression')):
                db.add(Project(id=project_id, name=project_id, target_variable='target', problem_type=kind, status='EDA Phase', username='family', dataset_path='file:///none.csv'))
                db.add(KnowledgeCard(project_id=project_id, status='EDA Phase'))
            db.commit()

    @classmethod
    def tearDownClass(cls):
        cls.client.close()
        engine.dispose()

    def test_models_endpoint_returns_the_task_family(self):
        self.assertEqual([item['name'] for item in self.client.get('/api/projects/fam-reg/models').json()['models']], family_names('regression'))
        self.assertEqual(self.client.get('/api/projects/fam-class/models').json()['task'], 'classification')

    def test_train_accepts_a_subset_and_rejects_other_tasks_models(self):
        response = self.client.post('/api/projects/fam-reg/train', params={'imputation_method': 'Mean', 'models': ['logistic regression']})
        self.assertEqual(response.status_code, 400)
        response = self.client.post('/api/projects/fam-reg/train', params=[('imputation_method', 'Mean'), ('models', 'xgboost'), ('models', 'Ridge Regression')])
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()['models'], ['Ridge Regression', 'XGBoost'])
        with SessionLocal() as db:
            job = db.query(TrainingJob).filter_by(project_id='fam-reg').one()
            self.assertEqual((job.models_json, job.imputation_method), (['Ridge Regression', 'XGBoost'], 'Mean'))
            self.assertEqual(list(db.query(KnowledgeCard).filter_by(project_id='fam-reg').one().models_comparison_json), ['Ridge Regression', 'XGBoost'])
            self.assertIn('Ridge Regression, XGBoost', db.query(TimelineEvent).filter_by(project_id='fam-reg').one().description)

        response = self.client.post('/api/projects/fam-class/train')
        self.assertEqual(response.json()['models'], family_names('classification'))
        with SessionLocal() as db:
            self.assertIsNone(db.query(TrainingJob).filter_by(project_id='fam-class').one().models_json)


if __name__ == '__main__':
    unittest.main()
