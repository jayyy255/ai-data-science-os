from typing import Annotated, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from database.connection import get_db
from database.models import Project, TimelineEvent, KnowledgeCard, TrainingJob, User
from services.model_search import family, resolve_models
from services.rate_limit import training_rate_limit
from services.security import get_current_user

router = APIRouter(prefix="/api/projects", tags=["training"])


def owned(db, project_id, user, lock=False):
    query = db.query(Project).filter(Project.id == project_id, Project.username == user.username)
    project = (query.with_for_update() if lock else query).first()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found or unauthorized")
    return project


@router.get("/{project_id}/models")
def model_family(project_id: str, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """The model lineup used for this project's task."""
    project = owned(db, project_id, current_user)
    return {'task': project.problem_type, 'models': family(project.problem_type)}


@router.post("/{project_id}/train")
def trigger_training(project_id: str, imputation_method: str = "Median",
                     current_user: User = Depends(get_current_user), db: Session = Depends(get_db),
                     models: Annotated[Optional[list[str]], Query(description="Subset of the task's model family; omit for all of it")] = None,
                     _rate_limited: None = Depends(training_rate_limit)):
    return queue_training(project_id, imputation_method, current_user, db, models)


def queue_training(project_id: str, imputation_method: str, current_user: User, db: Session,
                   models: Optional[list[str]] = None, request_key: Optional[str] = None):
    """Queue one training job. ``request_key`` makes a retried agent step reuse the job it already queued."""
    if imputation_method not in {'Median', 'Mean', 'Mode', 'KNN', 'Auto'}:
        raise HTTPException(status_code=400, detail='Unsupported imputation method')
    project = owned(db, project_id, current_user, lock=True)
    try:
        lineup = resolve_models(project.problem_type, models)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))
    subset = lineup if models else None

    if request_key:
        earlier = db.query(TrainingJob).filter(TrainingJob.project_id == project_id, TrainingJob.request_key == request_key).first()
        if earlier:
            return {"status": "queued", "message": "This step already queued its training job.", "models": lineup, "job_id": earlier.id, "reused": True}

    # Check if there is already a queued or running job for this project
    existing_job = db.query(TrainingJob).filter(
        TrainingJob.project_id == project_id,
        TrainingJob.status.in_(["queued", "running"])
    ).first()

    if existing_job:
        return {"status": existing_job.status, "message": f"Training job is already {existing_job.status}."}

    project.status = "Training"
    card = db.query(KnowledgeCard).filter_by(project_id=project_id).first()
    if card:
        card.status = 'Training'
        card.models_comparison_json = {name: {'status': 'Idle', 'metric': None} for name in lineup}
    described = 'all ' + str(len(lineup)) + f' {project.problem_type} models' if not subset else ', '.join(lineup)
    db.add(TimelineEvent(
        project_id=project_id,
        title="Model Training Queued",
        description=f"Training job registered in the database task queue: {described}, " + ("imputation chosen by screening." if imputation_method == 'Auto' else f"'{imputation_method}' imputation."),
        event_type="info"
    ))

    new_job = TrainingJob(
        project_id=project_id,
        status="queued",
        model_type=f"{project.problem_type.title()} family HPO ({imputation_method})",
        imputation_method=imputation_method,
        models_json=subset,
        request_key=request_key,
    )
    db.add(new_job)
    db.commit()

    return {"status": "queued", "message": "Training job registered in database task queue.", "models": lineup, "job_id": new_job.id}


@router.get("/{project_id}/jobs")
def list_training_jobs(project_id: str, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    owned(db, project_id, current_user)
    jobs = db.query(TrainingJob).filter(TrainingJob.project_id == project_id).order_by(TrainingJob.created_at.desc()).all()
    return {"jobs": jobs}
