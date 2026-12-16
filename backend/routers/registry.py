import io
import re

from services.storage.errors import StorageObjectMissing
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from database.connection import get_db
from database.models import ModelVersion, Project, User
from services.registry import RegistryError, register_champion, serialize_version
from services.security import get_current_user
from services.storage.factory import get_storage_provider

router = APIRouter(prefix='/api/projects', tags=['registry'])


class RegisterRequest(BaseModel):
    note: str | None = Field(default=None, max_length=500)


def owned(db, project_id, user):
    project = db.query(Project).filter_by(id=project_id, username=user.username).first()
    if not project:
        raise HTTPException(status_code=404, detail='Project not found or unauthorized')
    return project


@router.get('/{project_id}/registry')
def list_versions(project_id: str, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    owned(db, project_id, current_user)
    versions = db.query(ModelVersion).filter_by(project_id=project_id).order_by(ModelVersion.version.desc()).all()
    return {'versions': [serialize_version(item) for item in versions]}


@router.post('/{project_id}/registry')
def register(project_id: str, payload: RegisterRequest | None = None, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Register the current champion as a new immutable version."""
    project = owned(db, project_id, current_user)
    try:
        return serialize_version(register_champion(db, project, get_storage_provider(), note=payload.note if payload else None))
    except RegistryError as error:
        raise HTTPException(status_code=409, detail=str(error))


@router.get('/{project_id}/registry/{version}/download')
def download_version(project_id: str, version: int, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    project = owned(db, project_id, current_user)
    record = db.query(ModelVersion).filter_by(project_id=project_id, version=version).first()
    if not record:
        raise HTTPException(status_code=404, detail='Model version not found')
    try:
        content = get_storage_provider().download_file(record.artifact_path)
    except StorageObjectMissing:
        raise HTTPException(status_code=404, detail='The model file for this version is missing from storage')
    # StorageUnavailable (503) and IntegrityFailure (409) propagate: "missing" would mislead when storage is down.
    filename = re.sub(r'[^a-zA-Z0-9_\-.]', '', f"{project.name.replace(' ', '_')}_v{record.version}_{record.model_name.replace(' ', '_')}.pkl")
    return StreamingResponse(io.BytesIO(content), media_type='application/octet-stream',
                             headers={'content-disposition': f'attachment; filename={filename}'})
