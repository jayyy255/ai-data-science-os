from services.csv_safety import safe_csv
from services.errors import failure
from fastapi import APIRouter, Depends, HTTPException, Request, UploadFile, File, Form
from fastapi.responses import JSONResponse, StreamingResponse
from starlette.concurrency import run_in_threadpool
import io
import os
import re
from sqlalchemy.orm import Session
from pydantic import BaseModel

from database.connection import get_db
from database.models import Project, DecisionMemory, TimelineEvent, KnowledgeCard, User, TrainingJob
from services.dataset import DatasetService
from services.gemini import GeminiService
from services.storage.factory import get_storage_provider
from services.sandbox import run_operation, SandboxError
from services.cache import RedisCacheService
from services.rate_limit import enforce_training_limit
from services.security import get_current_user
from services.uploads import reserve, owned_upload, stage, validate_upload, MAX_BYTES
from services.model_search import family_names

router = APIRouter(prefix="/api/projects", tags=["projects"])

gemini = GeminiService()
storage = get_storage_provider()
cache = RedisCacheService()

class DecisionOverride(BaseModel):
    feature_name: str
    user_choice: str

class PresignedUrlRequest(BaseModel):
    filename: str

class GenerateSyntheticPayload(BaseModel):
    method: str = "distribution"
    n_samples: int = 100
    count: int = None
    target: str = None
    k_neighbors: int = 5
    random_state: int = 42

class AugmentSyntheticPayload(BaseModel):
    method: str = "distribution"
    n_samples: int = 100
    count: int = None
    target: str = None
    k_neighbors: int = 5
    random_state: int = 42

@router.post("/presigned-upload-url")
def get_presigned_upload_url(payload: PresignedUrlRequest, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _, response = reserve(storage, db, current_user.username, payload.filename)
    return response


@router.post("/upload-local")
async def upload_local_file(filename: str, file: UploadFile = File(...), current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    record = owned_upload(db, current_user.username, upload_id=filename)
    content = await file.read(MAX_BYTES + 1)
    await run_in_threadpool(stage, storage, record, content)
    return {"status": "quarantined", "s3_path": record.path}


@router.get("/download-local-file")
def download_local_file(filename: str, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if os.path.basename(filename) != filename:
        raise HTTPException(status_code=400, detail='Invalid filename')
    owned = db.query(Project).filter(Project.username == current_user.username).all()
    if not any(filename == os.path.basename(p.dataset_path or '') or filename.startswith(p.id + '_') or filename.startswith('imputed_' + os.path.basename(p.dataset_path or '').removesuffix('.csv')) for p in owned):
        raise HTTPException(status_code=404, detail='File not found')
    try:
        filepath = os.path.join(storage.local_fallback_dir, filename)
        if not os.path.exists(filepath):
            raise HTTPException(status_code=404, detail="Local file not found")
        with open(filepath, 'rb') as f:
            data = f.read()
        return StreamingResponse(
            io.BytesIO(data),
            media_type="application/octet-stream",
            headers={"content-disposition": f"attachment; filename={filename}"}
        )
    except (HTTPException, SandboxError):
        raise
    except Exception as e:
        raise failure(e, "The request failed")

@router.get("/{project_id}/presigned-download-dataset")
def get_presigned_download_dataset(project_id: str, imputation_method: str = None, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    project = db.query(Project).filter(Project.id == project_id, Project.username == current_user.username).first()
    if not project or not project.dataset_path:
        raise HTTPException(status_code=404, detail="Dataset not found or unauthorized")
    try:
        path = project.dataset_path
        if imputation_method:
            raw_bytes = storage.download_file(project.dataset_path)
            _, exported, _ = run_operation('impute', {'target': project.target_variable, 'method': imputation_method}, {'dataset.csv': raw_bytes}, with_audit=True)
            imputed_bytes = exported['dataset.csv']

            base_filename = os.path.basename(project.dataset_path).replace(".csv", "")
            imputed_filename = f"imputed_{base_filename}_{imputation_method.lower()}.csv"
            
            path = storage.upload_dataset(imputed_filename, imputed_bytes)
            
        signed_url = storage.generate_presigned_download_url(path)
        return {"url": signed_url}
    except (HTTPException, SandboxError):
        raise
    except Exception as e:
        raise failure(e, "Failed to generate presigned download URL")

def selected_model_path(card, model_name=None):
    if not model_name:
        return card.model_path
    candidate = (card.models_comparison_json or {}).get(model_name)
    if not candidate or candidate.get('status') != 'Trained' or not candidate.get('artifact_path'):
        raise HTTPException(status_code=404, detail='Trained model artifact not found')
    return candidate['artifact_path']

@router.get("/{project_id}/presigned-download-model")
def get_presigned_download_model(project_id: str, model_name: str = None, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    project = db.query(Project).filter(Project.id == project_id, Project.username == current_user.username).first()
    card = db.query(KnowledgeCard).filter(KnowledgeCard.project_id == project_id).first()
    if not project or not card or not card.model_path:
        raise HTTPException(status_code=404, detail="Model binary not found for this project")
    
    path = selected_model_path(card, model_name)

    try:
        signed_url = storage.generate_presigned_download_url(path)
        return {"url": signed_url}
    except (HTTPException, SandboxError):
        raise
    except Exception as e:
        raise failure(e, "Failed to generate presigned download URL")

@router.post("")
async def create_project(
    request: Request,
    name: str = Form(...),
    target_variable: str = Form(...),
    description: str = Form(''),
    problem_type: str = Form('auto'),
    goal: str = Form(''),
    auto_agent: bool = Form(True),
    dataset_path: str = Form(None),
    file: UploadFile = File(None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Create a project from an upload.

    Validation runs in a sandbox pod and profiling may call Gemini, which can take longer than a
    gateway allows for one request. Clients that send ``Prefer: respond-async`` get 202 at once with
    a creation id to poll (GET /api/projects/creations/{id}); others wait for the full result.
    """
    if auto_agent and os.getenv('AIDSO_AUTO_AGENT', '1') != '0':
        # The project hands straight to the agent, which trains: it counts as a training request.
        enforce_training_limit(request)
    if not name.strip():
        raise HTTPException(status_code=400, detail='Project name is required')
    if file:
        content = await file.read(MAX_BYTES + 1)
        if not content or len(content) > MAX_BYTES:
            raise HTTPException(400, 'Dataset must contain between 1 byte and 50MB')
        record, _ = reserve(storage, db, current_user.username, file.filename)
        await run_in_threadpool(stage, storage, record, content)
    elif dataset_path:
        record = owned_upload(db, current_user.username, path=dataset_path)
    else:
        raise HTTPException(400, 'Either file upload or dataset_path is required')
    options = dict(name=name, target_variable=target_variable, description=description, problem_type=problem_type, goal=goal, auto_agent=auto_agent)
    if 'respond-async' in request.headers.get('prefer', '').lower():
        from services.creations import start_creation
        creation = start_creation(db, current_user.username, record.id, options)
        return JSONResponse(status_code=202, content=creation, headers={'Location': f"/api/projects/creations/{creation['id']}"})
    return await run_in_threadpool(build_project, db, current_user, record, **options)


@router.get("/creations/{creation_id}")
def get_creation(creation_id: str, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    from services.creations import creation_status
    found = creation_status(db, current_user.username, creation_id)
    if not found:
        raise HTTPException(404, 'Project creation not found')
    return found


def build_project(db, current_user, record, name, target_variable, description='', problem_type='auto', goal='', auto_agent=True,
                  progress=lambda stage: None):
    """Validate the upload, profile it and create the project (and its agent run). Raises HTTPException on bad input."""
    filename = record.filename
    progress('validating')
    try:
        s3_path, profile = validate_upload(storage, db, record, target_variable, problem_type)
    except ValueError as error:
        raise HTTPException(400, str(error))
    progress('profiling')

    # Gemini AI Project Understanding Agent
    understanding = gemini.understand_project(name, description or goal, target_variable)
    understanding['problem_type'] = profile['problem_type']
    understanding['target_variable'] = target_variable
    understanding['recommended_metrics'] = ['rmse', 'mae', 'r2'] if profile['problem_type'] == 'regression' else ['f1_score', 'accuracy']
    
    # Generate the Gemini dataset summary analysis
    eda_summary = gemini.analyze_eda_profile(name, profile)
    
    import uuid
    project_id = re.sub(r'[^a-z0-9]+', '-', name.lower()).strip('-') or 'project'
    project_id += '-' + uuid.uuid4().hex[:10]
    db_project = Project(
        id=project_id,
        name=name,
        target_variable=target_variable,
        problem_type=understanding.get("problem_type", "classification"),
        description=description or goal,
        status="EDA Phase",
        dataset_path=s3_path,
        username=current_user.username,
        eda_profile_json=profile,
        eda_analysis=eda_summary
    )
    db.add(db_project)
    
    # Log Timeline events
    db.add(TimelineEvent(
        project_id=project_id,
        title="Dataset Uploaded",
        description=f"Raw dataset file {filename} saved successfully to storage: {s3_path}",
        event_type="success"
    ))
    
    db.add(TimelineEvent(
        project_id=project_id,
        title="Project Understood",
        description=f"Dataset task identified as {understanding.get('problem_type')} targeting '{target_variable}'. Suggested metrics: {', '.join(understanding.get('recommended_metrics', []))}",
        event_type="info"
    ))

    # Initialize Knowledge Card
    db_card = KnowledgeCard(
        project_id=project_id,
        best_model="None",
        rows_count=profile["rows_count"],
        columns_count=profile["columns_count"],
        missing_values_pct=profile["missing_pct"],
        balancing_method="None",
        models_tested_count=0,
        numerical_count=profile["numerical_count"],
        categorical_count=profile["categorical_count"],
        quality_health_json=profile["quality_health"],
        models_comparison_json={name: {'status': 'Idle', 'metric': None} for name in family_names(profile['problem_type'])},
        status="EDA Phase"
    )
    db.add(db_card)

    # Initialize Feature Engineering Decisions
    for feat in profile["features"]:
        feat_name = feat["name"]
        if feat_name == target_variable:
            continue
        
        missing_pct = feat["missing"]
        feat_type = feat["type"]
        unique_val = feat["unique"]
        
        semantic_type = feat.get("semantic_type", "")
        if semantic_type == "text":
            rec_decision = "TF-IDF Vectorization"
            rec_reason = f"Feature '{feat_name}' is unstructured text. TF-IDF vectorization extracts n-gram term frequencies for downstream estimators."
            confidence = 0.92
        elif missing_pct > 0:
            rec_decision = "Impute Median"
            rec_reason = f"Feature '{feat_name}' has {missing_pct}% missing values. Imputation is required to preserve data matrix integrity."
            confidence = 0.95
        elif "int" in feat_type or "float" in feat_type:
            rec_decision = "Standard Scaling"
            rec_reason = f"Standard scaling normalization is recommended for numeric variable of type {feat_type} to speed up optimizer convergence."
            confidence = 0.90
        else:
            rec_decision = "One-Hot Encoding"
            rec_reason = f"Encode categorical feature '{feat_name}' with {unique_val} unique labels to feed numerical representation to estimators."
            confidence = 0.88
            
        db_decision = DecisionMemory(
            project_id=project_id,
            feature_name=feat_name,
            decision=rec_decision,
            reason=rec_reason,
            confidence=confidence,
            override_active=False,
            user_choice=None
        )
        db.add(db_decision)
        
    progress('saving')
    db.commit()
    db.refresh(db_project)
    
    # Cache EDA profile in Redis Cache
    cache.set_cached_eda(project_id, profile)

    # The upload has passed quarantine and sandboxed validation: hand the project to the agent.
    agent_run = None
    progress('agent')
    if auto_agent and os.getenv('AIDSO_AUTO_AGENT', '1') != '0':
        from services.agent.runner import RunConflict, serialize, start_run
        stated = (goal or description or '').strip()
        run_goal = f"Build the best model to predict {target_variable}." + (f" Project goal: {stated[:1500]}" if stated else '')
        try:
            agent_run = serialize(start_run(db, db_project, current_user, run_goal, 'auto'), detail=False)
        except RunConflict:
            agent_run = None
        db.refresh(db_project)  # starting the run committed the session, which expired the project's attributes

    return {
        "project": db_project,
        "s3_path": s3_path,
        "understanding": understanding,
        "agent_run": agent_run,
    }

@router.get("")
def list_projects(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    query = db.query(Project).filter(Project.username == current_user.username)
    return query.all()

@router.get("/{project_id}")
def get_project(project_id: str, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    project = db.query(Project).filter(
        Project.id == project_id,
        Project.username == current_user.username
    ).first()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found or unauthorized")
    
    # Fetch cached EDA profile from Redis with DB fallback
    cached_eda = cache.get_cached_eda(project_id)
    if not cached_eda:
        cached_eda = project.eda_profile_json
        
    eda_analysis = project.eda_analysis
    if not eda_analysis and cached_eda:
        try:
            eda_analysis = gemini.analyze_eda_profile(project.name, cached_eda)
            project.eda_analysis = eda_analysis
            db.commit()
        except Exception:
            pass
    
    decisions = db.query(DecisionMemory).filter(DecisionMemory.project_id == project_id).all()
    timeline = db.query(TimelineEvent).filter(TimelineEvent.project_id == project_id).order_by(TimelineEvent.timestamp.desc()).all()
    card = db.query(KnowledgeCard).filter(KnowledgeCard.project_id == project_id).first()
    
    return {
        "project": project,
        "decisions": decisions,
        "timeline": timeline,
        "knowledge_card": card,
        "cached_eda": cached_eda,
        "eda_analysis": eda_analysis,
        "hpo_trials": (db.query(TrainingJob).filter(TrainingJob.project_id == project_id, TrainingJob.status == 'completed').order_by(TrainingJob.id.desc()).first().metrics_json or {}).get('hpo_trials', []) if db.query(TrainingJob).filter(TrainingJob.project_id == project_id, TrainingJob.status == 'completed').first() else []
    }

@router.post("/{project_id}/override")
def apply_override(project_id: str, payload: DecisionOverride, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    project = db.query(Project).filter(
        Project.id == project_id,
        Project.username == current_user.username
    ).first()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found or unauthorized")
    return transform_feature(project_id, TransformFeaturePayload(feature_name=payload.feature_name, transformation=payload.user_choice), current_user, db)

@router.get("/{project_id}/download-model")
def download_model(project_id: str, model_name: str = None, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    project = db.query(Project).filter(
        Project.id == project_id,
        Project.username == current_user.username
    ).first()
    card = db.query(KnowledgeCard).filter(KnowledgeCard.project_id == project_id).first()
    if not project or not card or not card.model_path:
        raise HTTPException(status_code=404, detail="Model binary not found or unauthorized")
        
    try:
        path = selected_model_path(card, model_name)

        model_bytes = storage.download_file(path)
        
        # Parse dataset name from project.dataset_path
        dataset_name = "dataset"
        if project.dataset_path:
            dataset_name = os.path.basename(project.dataset_path).replace(".csv", "")
        
        # Format filename: {project_name}_{dataset_name}_{model_name}.pkl
        proj_slug = re.sub(r'\s+', '_', project.name)
        m_name_slug = re.sub(r'\s+', '_', model_name or card.best_model or "champion")
        filename = f"{proj_slug}_{dataset_name}_{m_name_slug}.pkl"
        
        # Safe characters for HTTP header
        filename = re.sub(r'[^a-zA-Z0-9_\-\.]', '', filename)
        
        return StreamingResponse(
            io.BytesIO(model_bytes),
            media_type="application/octet-stream",
            headers={"content-disposition": f"attachment; filename={filename}"}
        )
    except (HTTPException, SandboxError):
        raise
    except Exception as e:
        raise failure(e, "Failed to retrieve model binary")


@router.get("/{project_id}/download-dataset")
def download_dataset(project_id: str, imputation_method: str = "Median", current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    import pandas as pd
    project = db.query(Project).filter(
        Project.id == project_id,
        Project.username == current_user.username
    ).first()
    if not project or not project.dataset_path:
        raise HTTPException(status_code=404, detail="Dataset not found or unauthorized")
        
    try:
        # Load raw dataset from S3/MinIO
        file_bytes = storage.download_file(project.dataset_path)
        _, exported, _ = run_operation('impute', {'target': project.target_variable, 'method': imputation_method}, {'dataset.csv': file_bytes}, with_audit=True)
        csv_bytes = exported['dataset.csv']

        filename = f"{project_id}_imputed_{imputation_method.lower()}.csv"
        return StreamingResponse(
            io.BytesIO(safe_csv(csv_bytes)),
            media_type="text/csv",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'}
        )
    except (HTTPException, SandboxError):
        raise
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise failure(e, "Failed to process and download dataset")


class TransformFeaturePayload(BaseModel):
    feature_name: str
    transformation: str


@router.post("/{project_id}/transform")
def transform_feature(project_id: str, payload: TransformFeaturePayload, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    project = db.query(Project).filter(
        Project.id == project_id,
        Project.username == current_user.username
    ).first()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found or unauthorized")
        
    if db.query(TrainingJob).filter(TrainingJob.project_id == project_id, TrainingJob.status.in_(['queued', 'running'])).first():
        raise HTTPException(status_code=409, detail='Wait for training to finish before changing transformations')
    from services.preprocessing import CHOICES
    feature = payload.feature_name
    if feature == project.target_variable:
        raise HTTPException(status_code=400, detail='Choose a predictor column, not the target')
    records = db.query(DecisionMemory).filter(DecisionMemory.project_id == project_id).all()
    dec = next((d for d in records if d.feature_name == feature), None)
    if not dec: raise HTTPException(status_code=400, detail='Unknown feature')
    choice = dec.decision if payload.transformation == 'recommended' else payload.transformation
    if choice not in CHOICES: raise HTTPException(status_code=400, detail='Unsupported transformation')
    choices = {d.feature_name: (d.user_choice if d.override_active else d.decision) for d in records}
    choices[feature] = choice
    try:
        comparison, exported, _ = run_operation('transform', {'feature': feature, 'target': project.target_variable, 'choices': choices}, {'dataset.csv': storage.download_file(project.dataset_path)}, with_audit=True)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))
    storage.upload_dataset(f'{project_id}_transformed.csv', exported['dataset.csv'])
    dec.override_active = payload.transformation != 'recommended'
    dec.user_choice = choice if dec.override_active else None
    dec.comparison_metrics_json = comparison
    project.status = 'Preprocessed'
    card = db.query(KnowledgeCard).filter_by(project_id=project_id).first()
    if card:
        card.status = 'Preprocessed'
        card.best_model = 'None'
        card.best_f1 = None
        card.best_accuracy = None
        card.best_mse = None
        card.model_path = None
        card.models_tested_count = 0
        card.models_comparison_json = {}
        card.top_features = []
        card.shap_global_json = []
        card.shap_local_json = None
    db.add(TimelineEvent(project_id=project_id, title='Feature Transformed', description=f"Applied {choice} to {feature}; preprocessing will be fitted on training rows only.", event_type='success'))
    db.commit()
    return {'status': 'success', 'metrics': comparison}


@router.get("/{project_id}/presigned-download-transformed")
def get_presigned_download_transformed(project_id: str, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    project = db.query(Project).filter(
        Project.id == project_id,
        Project.username == current_user.username
    ).first()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found or unauthorized")
    try:
        filename = f"{project_id}_transformed.csv"
        if getattr(storage, "client_enabled", True):
            path = f"s3://{storage.bucket_name}/datasets/{filename}"
        else:
            path = f"file://{os.path.abspath(os.path.join(storage.local_fallback_dir, filename))}"
            
        signed_url = storage.generate_presigned_download_url(path)
        return {"url": signed_url}
    except (HTTPException, SandboxError):
        raise
    except Exception as e:
        raise failure(e, "Failed to generate presigned download URL")


@router.get("/{project_id}/download-transformed")
def download_transformed_dataset(project_id: str, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    project = db.query(Project).filter(
        Project.id == project_id,
        Project.username == current_user.username
    ).first()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found or unauthorized")
    try:
        filename = f"{project_id}_transformed.csv"
        if getattr(storage, "client_enabled", True):
            path = f"s3://{storage.bucket_name}/datasets/{filename}"
        else:
            path = f"file://{os.path.abspath(os.path.join(storage.local_fallback_dir, filename))}"
            
        file_bytes = storage.download_file(path)
        return StreamingResponse(
            io.BytesIO(safe_csv(file_bytes)),
            media_type="text/csv",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'}
        )
    except Exception as e:
        # Fallback to download original dataset if transformed doesn't exist
        try:
            file_bytes = storage.download_file(project.dataset_path)
            orig_filename = os.path.basename(project.dataset_path)
            return StreamingResponse(
                io.BytesIO(safe_csv(file_bytes)),
                media_type="text/csv",
                headers={"Content-Disposition": f'attachment; filename="{orig_filename}"'}
            )
        except Exception:
            raise failure(e, "Failed to download transformed dataset")


@router.post("/{project_id}/synthetic/generate")
def generate_synthetic_data(
    project_id: str,
    payload: GenerateSyntheticPayload = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    project = db.query(Project).filter(
        Project.id == project_id,
        Project.username == current_user.username
    ).first()
    if not project or not project.dataset_path:
        raise HTTPException(status_code=404, detail="Dataset not found or unauthorized")

    payload = payload or GenerateSyntheticPayload()
    method = (payload.method or "distribution").strip().lower()
    count = payload.count or payload.n_samples or 100
    target_col = payload.target or project.target_variable

    try:
        raw_bytes = storage.download_file(project.dataset_path)
        operation_payload = {
            'method': method,
            'n_samples': count,
            'target': target_col,
            'k_neighbors': payload.k_neighbors or 5,
            'random_state': payload.random_state or 42,
        }
        result, exported, _ = run_operation('generate_synthetic', operation_payload, {'dataset.csv': raw_bytes}, with_audit=True)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except (HTTPException, SandboxError):
        raise
    except Exception as e:
        raise failure(e, "Synthetic data generation failed")

    filename = f"{project_id}_synthetic.csv"
    path = storage.upload_dataset(filename, exported['synthetic.csv'])
    signed_url = storage.generate_presigned_download_url(path)

    preview_rows = result.get('preview_rows', [])
    columns = result.get('columns', [])
    summary = result.get('summary', {})
    synth_count = result.get('synthetic_count', len(preview_rows))

    return {
        "status": "success",
        "method": method,
        "synthetic_count": synth_count,
        "preview_rows": preview_rows,
        "rows": preview_rows,
        "columns": columns,
        "summary": summary,
        "download_url": signed_url,
        "filename": filename
    }


@router.get("/{project_id}/synthetic/download")
def download_synthetic_dataset(
    project_id: str,
    method: str = "distribution",
    n_samples: int = 100,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    project = db.query(Project).filter(
        Project.id == project_id,
        Project.username == current_user.username
    ).first()
    if not project or not project.dataset_path:
        raise HTTPException(status_code=404, detail="Dataset not found or unauthorized")

    filename = f"{project_id}_synthetic.csv"
    try:
        if getattr(storage, "client_enabled", True):
            path = f"s3://{storage.bucket_name}/datasets/{filename}"
        else:
            path = f"file://{os.path.abspath(os.path.join(storage.local_fallback_dir, filename))}"
        try:
            file_bytes = storage.download_file(path)
        except Exception:
            raw_bytes = storage.download_file(project.dataset_path)
            result, exported, _ = run_operation(
                'generate_synthetic',
                {'method': method, 'n_samples': int(n_samples), 'target': project.target_variable},
                {'dataset.csv': raw_bytes},
                with_audit=True
            )
            file_bytes = exported['synthetic.csv']
            storage.upload_dataset(filename, file_bytes)

        return StreamingResponse(
            io.BytesIO(safe_csv(file_bytes)),
            media_type="text/csv",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'}
        )
    except Exception as e:
        raise failure(e, "Failed to download synthetic dataset")


@router.post("/{project_id}/synthetic/augment")
def augment_project_dataset(
    project_id: str,
    payload: AugmentSyntheticPayload = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    project = db.query(Project).filter(
        Project.id == project_id,
        Project.username == current_user.username
    ).first()
    if not project or not project.dataset_path:
        raise HTTPException(status_code=404, detail="Dataset not found or unauthorized")

    if db.query(TrainingJob).filter(TrainingJob.project_id == project_id, TrainingJob.status.in_(['queued', 'running'])).first():
        raise HTTPException(status_code=409, detail='Wait for training to finish before augmenting dataset')

    payload = payload or AugmentSyntheticPayload()
    method = (payload.method or "distribution").strip().lower()
    count = payload.count or payload.n_samples or 100
    target_col = payload.target or project.target_variable

    try:
        import pandas as pd
        from services.synthetic import augment_dataset
        raw_bytes = storage.download_file(project.dataset_path)
        original_df = pd.read_csv(io.BytesIO(raw_bytes))
        orig_len = len(original_df)

        operation_payload = {
            'method': method,
            'n_samples': count,
            'target': target_col,
            'k_neighbors': payload.k_neighbors or 5,
            'random_state': payload.random_state or 42,
        }
        result, exported, _ = run_operation('generate_synthetic', operation_payload, {'dataset.csv': raw_bytes}, with_audit=True)
        synthetic_df = pd.read_csv(io.BytesIO(exported['synthetic.csv']))
        synth_len = len(synthetic_df)

        augmented_df = augment_dataset(original_df, synthetic_df)
        augmented_bytes = augmented_df.to_csv(index=False).encode('utf-8')

        augmented_filename = f"{project_id}_augmented.csv"
        new_path = storage.upload_dataset(augmented_filename, augmented_bytes)

        project.dataset_path = new_path
        project.status = 'Augmented'

        card = db.query(KnowledgeCard).filter_by(project_id=project_id).first()
        if card:
            card.rows_count = len(augmented_df)
            card.balancing_method = method

        if hasattr(cache, 'delete_cached_eda'):
            cache.delete_cached_eda(project_id)
        elif hasattr(cache, 'delete'):
            cache.delete(f"eda:{project_id}")

        db.add(TimelineEvent(
            project_id=project_id,
            title='Dataset Augmented',
            description=f"Augmented dataset with {synth_len} synthetic samples using {method}. Total rows: {len(augmented_df)}.",
            event_type='success'
        ))
        db.commit()

        return {
            "status": "success",
            "augmented_count": synth_len,
            "original_rows": orig_len,
            "total_rows": len(augmented_df),
            "dataset_path": new_path,
            "message": f"Successfully augmented dataset with {synth_len} synthetic samples."
        }
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except (HTTPException, SandboxError):
        raise
    except Exception as e:
        raise failure(e, "Failed to augment dataset")


