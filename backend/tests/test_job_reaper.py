"""Run from backend: python -m unittest tests/test_job_reaper.py -v. Jobs whose worker died are requeued, then failed."""
import unittest
from datetime import datetime, timedelta
from unittest.mock import patch

from tests import test_agent as base  # isolated database and seed data

from database.connection import SessionLocal, engine
from database.models import Project, TimelineEvent, TrainingJob, User
from services import jobs, sandbox


class JobReaperTests(unittest.TestCase):
    counter = 0

    @classmethod
    def setUpClass(cls):
        with SessionLocal() as db:
            if not db.query(User).filter_by(username='reaper').first():
                db.add(User(full_name='Reaper', username='reaper', email='reaper@example.test', password_hash='x'))
                db.commit()

    @classmethod
    def tearDownClass(cls):
        engine.dispose()

    def running_job(self, beat_age, attempts=0):
        JobReaperTests.counter += 1
        project_id = f'reap{JobReaperTests.counter}'
        base.seed(project_id, 'reaper')
        old = datetime.utcnow() - timedelta(seconds=beat_age)
        with SessionLocal() as db:
            job = TrainingJob(project_id=project_id, model_type='Classification family HPO (Median)', status='running', imputation_method='Median', started_at=old, heartbeat_at=old, attempts=attempts)
            db.add(job)
            db.commit()
            return project_id, job.id

    def job(self, job_id):
        with SessionLocal() as db:
            job = db.get(TrainingJob, job_id)
            db.expunge(job)
            return job

    def test_live_jobs_are_left_alone(self):
        _, job_id = self.running_job(beat_age=5)
        self.assertNotIn(job_id, jobs.reap_stale_jobs())
        self.assertEqual(self.job(job_id).status, 'running')

    def test_dead_worker_job_is_requeued_with_its_sandbox_pods_removed(self):
        project_id, job_id = self.running_job(beat_age=jobs.STALE_SECONDS + 30)
        with patch.object(jobs, '_delete_sandbox_pods') as delete:
            self.assertEqual(jobs.reap_stale_jobs()[job_id], 'queued')
        delete.assert_called_once_with(job_id)
        job = self.job(job_id)
        self.assertEqual((job.status, job.attempts, job.started_at, job.heartbeat_at), ('queued', 1, None, None))
        with SessionLocal() as db:
            self.assertTrue(db.query(TimelineEvent).filter_by(project_id=project_id, title='Training Requeued').first())

    def test_job_is_failed_with_a_reason_after_the_last_attempt(self):
        project_id, job_id = self.running_job(beat_age=jobs.STALE_SECONDS + 30, attempts=jobs.MAX_ATTEMPTS - 1)
        with patch.object(jobs, '_delete_sandbox_pods'):
            self.assertEqual(jobs.reap_stale_jobs()[job_id], 'failed')
        job = self.job(job_id)
        self.assertEqual(job.status, 'failed')
        self.assertIn('stopped unexpectedly 3 times', job.metrics_json['error'])
        with SessionLocal() as db:
            self.assertEqual(db.get(Project, project_id).status, 'Failed')

    def test_heartbeat_keeps_a_job_alive(self):
        _, job_id = self.running_job(beat_age=jobs.STALE_SECONDS + 30)
        jobs.JobHeartbeat(job_id).beat()
        self.assertNotIn(job_id, jobs.reap_stale_jobs())

    def test_sandbox_pods_carry_the_job_label_while_a_job_runs(self):
        self.assertNotIn(jobs.JOB_LABEL, sandbox.pod_labels())
        with patch.object(jobs.JobHeartbeat, '_beat'), jobs.JobHeartbeat(42):
            self.assertEqual(sandbox.pod_labels()[jobs.JOB_LABEL], '42')
        self.assertNotIn(jobs.JOB_LABEL, sandbox.pod_labels())


if __name__ == '__main__':
    unittest.main()
