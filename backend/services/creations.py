"""Background project creation, so no request has to outlive the gateway's timeout.

POST /api/projects with ``Prefer: respond-async`` records a ProjectCreation and returns 202; a
thread validates the upload (in a sandbox pod), profiles it and creates the project, writing its
stage as it goes. The client polls GET /api/projects/creations/{id}. A creation whose thread died
with its process is failed by the recovery sweeper after STALE_SECONDS without progress.
"""
import os
import threading
import uuid
from datetime import datetime, timedelta

from fastapi import HTTPException

from database import connection
from database.models import DatasetUpload, ProjectCreation, User
from services.sandbox import SandboxError, redact

STALE_SECONDS = float(os.getenv('AIDSO_CREATION_STALE_SECONDS', '600'))


def serialize(creation):
    return {'id': creation.id, 'status': creation.status, 'stage': creation.stage, 'error': creation.error,
            'error_kind': creation.error_kind, 'project_id': creation.project_id, 'agent_run': creation.agent_run_json}


def start_creation(db, username, upload_id, options):
    creation = ProjectCreation(id=uuid.uuid4().hex, username=username, upload_id=upload_id, options_json=options, status='queued')
    db.add(creation)
    db.commit()
    threading.Thread(target=run_creation, args=(creation.id,), name=f'create-{creation.id[:8]}', daemon=True).start()
    return serialize(creation)


def creation_status(db, username, creation_id):
    creation = db.query(ProjectCreation).filter_by(id=creation_id, username=username).first()
    return serialize(creation) if creation else None


def _update(creation_id, **fields):
    with connection.SessionLocal() as db:
        db.query(ProjectCreation).filter_by(id=creation_id).update({**fields, 'updated_at': datetime.utcnow()}, synchronize_session=False)
        db.commit()


def run_creation(creation_id):
    from routers.projects import build_project
    from services.agent.runner import serialize as serialize_run
    with connection.SessionLocal() as db:
        creation = db.get(ProjectCreation, creation_id)
        if not creation or creation.status != 'queued':
            return
        _update(creation_id, status='running', stage='validating')
        try:
            user = db.query(User).filter_by(username=creation.username).first()
            record = db.query(DatasetUpload).filter_by(id=creation.upload_id, username=creation.username).first()
            if not user or not record:
                raise HTTPException(400, 'The upload is unknown or expired. Upload the file again.')
            result = build_project(db, user, record, **(creation.options_json or {}),
                                   progress=lambda stage: _update(creation_id, stage=stage))
            run = result.get('agent_run')
            _update(creation_id, status='completed', stage=None, project_id=result['project'].id,
                    agent_run_json=run if isinstance(run, dict) or run is None else serialize_run(run, detail=False))
        except HTTPException as error:
            kind = 'input' if error.status_code < 500 else 'system'
            _update(creation_id, status='failed', error=str(error.detail)[:1000], error_kind=kind)
        except SandboxError as error:
            _update(creation_id, status='failed', error=redact(str(error))[:1000], error_kind='system')
        except Exception as error:
            print(f'Project creation {creation_id[:8]} failed: {type(error).__name__}: {redact(str(error))[:300]}')
            _update(creation_id, status='failed', error='The project could not be created because of a server error. Try again.', error_kind='system')


def reap_stale_creations():
    """Fail creations whose thread died with its process (no progress for STALE_SECONDS)."""
    cutoff = datetime.utcnow() - timedelta(seconds=STALE_SECONDS)
    with connection.SessionLocal() as db:
        count = (db.query(ProjectCreation)
                 .filter(ProjectCreation.status.in_(('queued', 'running')), ProjectCreation.updated_at < cutoff)
                 .update({'status': 'failed', 'error_kind': 'system', 'updated_at': datetime.utcnow(),
                          'error': 'The server restarted while this project was being created. Upload the file again.'},
                         synchronize_session=False))
        db.commit()
    return count
