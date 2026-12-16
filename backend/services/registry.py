"""Model registry: immutable, versioned copies of champion models.

Training overwrites a project's candidate artifacts on every run, so registering
copies the champion's pickle to its own storage key and records how it was made.
"""
from services.storage.errors import IntegrityFailure, StorageObjectMissing
from database.models import DecisionMemory, KnowledgeCard, ModelVersion, TimelineEvent, TrainingJob


class RegistryError(ValueError):
    pass


def latest_version(db, project_id):
    return db.query(ModelVersion).filter_by(project_id=project_id).order_by(ModelVersion.version.desc()).first()


def register_champion(db, project, storage, registered_by='user', note=None):
    card = db.query(KnowledgeCard).filter_by(project_id=project.id).first()
    if not card or not card.model_path or card.best_model in (None, '', 'None'):
        raise RegistryError('Train a model before registering it')
    if project.status == 'Training':
        raise RegistryError('Wait for training to finish before registering a model')
    entry = (card.models_comparison_json or {}).get(card.best_model) or {}
    job = db.query(TrainingJob).filter_by(project_id=project.id, status='completed').order_by(TrainingJob.id.desc()).first()
    previous = latest_version(db, project.id)
    if previous and previous.training_job_id == (job.id if job else None) and previous.model_name == card.best_model:
        raise RegistryError(f'{card.best_model} from training job #{previous.training_job_id} is already registered as version {previous.version}')
    metrics = (job.metrics_json or {}) if job else {}
    decisions = db.query(DecisionMemory).filter_by(project_id=project.id).all()
    version = (previous.version if previous else 0) + 1
    slug = card.best_model.lower().replace(' ', '_')
    try:
        content = storage.download_file(card.model_path)
    except StorageObjectMissing:
        raise RegistryError("The champion's model file is missing from storage; retrain to recreate it")
    except IntegrityFailure:
        raise RegistryError("The champion's model file is corrupted (checksum mismatch); retrain to recreate it")
    path = storage.upload_model(project.id, f'registry_v{version}_{slug}', content)
    record = ModelVersion(
        project_id=project.id, version=version, model_name=card.best_model, problem_type=project.problem_type,
        metric_name='weighted F1' if project.problem_type == 'classification' else 'MSE',
        validation_metric=entry.get('validation_metric'), test_metric=entry.get('metric', card.best_f1 if project.problem_type == 'classification' else card.best_mse),
        artifact_path=path, training_job_id=job.id if job else None, registered_by=registered_by, note=(note or '')[:500] or None,
        details_json={
            'imputation': (metrics.get('imputation') or {}).get('method') or (job.imputation_method if job else None),
            'imputation_screening': (metrics.get('imputation') or {}).get('screening'),
            'family': (metrics.get('model_family') or {}).get('models'),
            'best_params': entry.get('best_params'),
            'environment': metrics.get('environment'),
            'preprocessing': {item.feature_name: (item.user_choice if item.override_active else item.decision) for item in decisions},
        })
    db.add(record)
    db.add(TimelineEvent(project_id=project.id, title='Model Registered',
                         description=f"{card.best_model} registered as version {version}" + (' by the project agent.' if registered_by == 'agent' else '.'),
                         event_type='success'))
    db.commit()
    db.refresh(record)
    return record


def serialize_version(record):
    return {'version': record.version, 'model_name': record.model_name, 'problem_type': record.problem_type,
            'metric_name': record.metric_name, 'validation_metric': record.validation_metric, 'test_metric': record.test_metric,
            'training_job_id': record.training_job_id, 'registered_by': record.registered_by, 'note': record.note,
            'details': record.details_json or {}, 'created_at': record.created_at.isoformat() + 'Z' if record.created_at else None}
