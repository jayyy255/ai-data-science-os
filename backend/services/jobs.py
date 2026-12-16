"""Training job liveness: worker heartbeats and the reaper that requeues jobs whose worker died.

A worker renews ``heartbeat_at`` on its running job every HEARTBEAT_SECONDS. When a worker is killed
(crash, OOM, eviction, node loss) the heartbeat stops; once it is older than STALE_SECONDS the reaper,
which runs on every API replica, puts the job back in the queue so another worker (or a new KEDA pod)
picks it up. After MAX_ATTEMPTS interrupted attempts the job is failed with a readable error instead
of looping. The dead worker's sandbox pods are deleted too: they carry the job id as a label.
"""
import os
import subprocess
import threading
from datetime import datetime, timedelta

from database import connection
from database.models import KnowledgeCard, Project, TimelineEvent, TrainingJob

HEARTBEAT_SECONDS = float(os.getenv('AIDSO_JOB_HEARTBEAT_SECONDS', '15'))
STALE_SECONDS = float(os.getenv('AIDSO_JOB_STALE_SECONDS', '90'))
MAX_ATTEMPTS = int(os.getenv('AIDSO_JOB_MAX_ATTEMPTS', '3'))
JOB_LABEL = 'aidso.dev/training-job'


class JobHeartbeat:
    """Renews a running job's heartbeat from a background thread while the worker trains."""

    def __init__(self, job_id, interval=HEARTBEAT_SECONDS):
        self.job_id, self.interval = job_id, interval
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._beat, name=f'job-heartbeat-{job_id}', daemon=True)

    def __enter__(self):
        os.environ['AIDSO_SANDBOX_JOB_LABEL'] = str(self.job_id)   # sandbox pods started for this job carry its id
        self._thread.start()
        return self

    def __exit__(self, *exc):
        self._stop.set()
        os.environ.pop('AIDSO_SANDBOX_JOB_LABEL', None)
        return False

    def beat(self):
        with connection.SessionLocal() as db:
            db.query(TrainingJob).filter(TrainingJob.id == self.job_id, TrainingJob.status == 'running') \
                .update({'heartbeat_at': datetime.utcnow()}, synchronize_session=False)
            db.commit()

    def _beat(self):
        while not self._stop.wait(self.interval):
            try:
                self.beat()
            except Exception as error:   # a missed beat is fine; STALE_SECONDS allows several
                print(f'Job {self.job_id}: heartbeat failed: {type(error).__name__}')


def _delete_sandbox_pods(job_id):
    """Best effort: remove sandbox pods a dead worker left behind (activeDeadlineSeconds is the backstop)."""
    from services.sandbox import backend, client_environment, kubernetes_namespace
    try:
        if backend() != 'kubernetes':
            return
        subprocess.run(['kubectl', f'--namespace={kubernetes_namespace()}', 'delete', 'pods', '-l', f'{JOB_LABEL}={int(job_id)}',
                        '--ignore-not-found', '--wait=false', '--grace-period=0', '--force'],
                       env=client_environment(), capture_output=True, timeout=20, check=False)
    except Exception as error:
        print(f'Job {job_id}: could not delete orphaned sandbox pods: {type(error).__name__}')


def reap_stale_jobs(now=None):
    """Requeue or fail running jobs whose worker stopped sending heartbeats. Returns {job id: action}."""
    now = now or datetime.utcnow()
    cutoff = now - timedelta(seconds=STALE_SECONDS)
    actions = {}
    with connection.SessionLocal() as db:
        stale = db.query(TrainingJob).filter(TrainingJob.status == 'running').all()
        for job in stale:
            last = job.heartbeat_at or job.started_at
            if last is None or last >= cutoff:
                continue
            attempt = (job.attempts or 0) + 1
            same = (TrainingJob.id == job.id, TrainingJob.status == 'running',
                    (TrainingJob.heartbeat_at == job.heartbeat_at) if job.heartbeat_at else TrainingJob.heartbeat_at.is_(None))
            if attempt < MAX_ATTEMPTS:
                change = {'status': 'queued', 'started_at': None, 'heartbeat_at': None, 'attempts': attempt}
                event = ('Training Requeued', f'The worker running training job #{job.id} stopped responding. '
                         f'The job was put back in the queue (attempt {attempt + 1} of {MAX_ATTEMPTS}).', 'warning')
            else:
                error = (f'The training worker stopped unexpectedly {attempt} times (killed, out of memory or evicted), '
                         'so the job was not retried again. Check the worker logs and its memory limit, then retrain.')
                change = {'status': 'failed', 'completed_at': now, 'attempts': attempt,
                          'metrics_json': {**(job.metrics_json or {}), 'error': error}}
                event = ('Model Training Failed', error, 'error')
            # Compare-and-set: when several API replicas notice the same job, only one acts.
            if not db.query(TrainingJob).filter(*same).update(change, synchronize_session=False):
                continue
            project = db.get(Project, job.project_id)
            if project and change['status'] == 'failed':
                project.status = 'Failed'
                card = db.query(KnowledgeCard).filter_by(project_id=job.project_id).first()
                if card:
                    card.status = 'Failed'
            elif project:
                project.status = 'Training'
            db.add(TimelineEvent(project_id=job.project_id, title=event[0], description=event[1], event_type=event[2]))
            db.commit()
            actions[job.id] = change['status']
            print(f'Job {job.id}: worker heartbeat stale since {last.isoformat()}Z; {"requeued" if change["status"] == "queued" else "failed"}')
            _delete_sandbox_pods(job.id)
    return actions
