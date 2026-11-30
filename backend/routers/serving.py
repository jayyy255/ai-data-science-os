import io
import json
import os
import secrets
import zipfile
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Union

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Response, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from database.connection import get_db
from database.models import ApiKey, KnowledgeCard, Project, User, UserSession
from services.sandbox import run_operation
from services.security import get_current_user, get_optional_current_user
from services.storage.factory import get_storage_provider

router = APIRouter(prefix="/api/models", tags=["serving"])


class CreateApiKeyRequest(BaseModel):
    name: Optional[str] = "Default"
    expires_in_days: Optional[int] = None


class RevokeApiKeyRequest(BaseModel):
    key_id: Optional[int] = None


class PredictPayload(BaseModel):
    rows: Optional[List[Dict[str, Any]]] = None
    instances: Optional[List[Dict[str, Any]]] = None


def get_owned_project(project_id: str, user: User, db: Session) -> Project:
    project = db.query(Project).filter_by(id=project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    # Fail closed: a project without an owner belongs to nobody, not to everybody.
    if not project.username or project.username != user.username:
        raise HTTPException(status_code=404, detail="Project not found")
    return project


def authenticate_predict_request(
    project_id: str,
    db: Session = Depends(get_db),
    x_api_key: Optional[str] = Header(None, alias="X-API-Key"),
    authorization: Optional[str] = Header(None),
    optional_user: Optional[User] = Depends(get_optional_current_user),
) -> Project:
    project = db.query(Project).filter_by(id=project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    # 1. Check X-API-Key header
    if x_api_key:
        hashed = ApiKey.hash_key(x_api_key)
        key_record = (
            db.query(ApiKey)
            .filter_by(project_id=project_id, key_hash=hashed, revoked=False)
            .first()
        )
        if not key_record:
            raise HTTPException(status_code=401, detail="Invalid or revoked API key")
        if key_record.expires_at and key_record.expires_at < datetime.utcnow():
            raise HTTPException(status_code=401, detail="API key has expired")
        key_record.last_used_at = datetime.utcnow()
        db.commit()
        return project

    # 2. Check Authorization Bearer header
    if authorization and authorization.startswith("Bearer "):
        token = authorization.split(" ", 1)[1].strip()
        # Check if Bearer token is an API key
        hashed = ApiKey.hash_key(token)
        key_record = (
            db.query(ApiKey)
            .filter_by(project_id=project_id, key_hash=hashed, revoked=False)
            .first()
        )
        if key_record:
            if key_record.expires_at and key_record.expires_at < datetime.utcnow():
                raise HTTPException(status_code=401, detail="API key has expired")
            key_record.last_used_at = datetime.utcnow()
            db.commit()
            return project

        # Check if Bearer token is a valid UserSession
        session = (
            db.query(UserSession)
            .filter(
                UserSession.refresh_token == token,
                UserSession.expires_at > datetime.utcnow(),
            )
            .first()
        )
        if session:
            if not project.username or project.username != session.username:
                raise HTTPException(status_code=403, detail="Unauthorized access to this project")
            return project

        raise HTTPException(status_code=401, detail="Invalid or expired Bearer token")

    # 3. Check session cookie via optional_user
    if optional_user:
        if not project.username or project.username != optional_user.username:
            raise HTTPException(status_code=403, detail="Unauthorized access to this project")
        return project

    raise HTTPException(
        status_code=401,
        detail="Authentication required via X-API-Key or Bearer token",
    )


# ==============================================================================
# API Key Management
# ==============================================================================


@router.get("/{project_id}/api-keys")
def list_api_keys(
    project_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    get_owned_project(project_id, user, db)
    keys = (
        db.query(ApiKey)
        .filter_by(project_id=project_id)
        .order_by(ApiKey.created_at.desc())
        .all()
    )
    return [
        {
            "id": k.id,
            "project_id": k.project_id,
            "name": k.name,
            "key_prefix": k.key_prefix,
            "created_at": k.created_at.isoformat() if k.created_at else None,
            "expires_at": k.expires_at.isoformat() if k.expires_at else None,
            "revoked": k.revoked,
            "last_used_at": k.last_used_at.isoformat() if k.last_used_at else None,
        }
        for k in keys
    ]


@router.post("/{project_id}/api-keys")
def create_api_key(
    project_id: str,
    payload: Optional[CreateApiKeyRequest] = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    get_owned_project(project_id, user, db)
    key_name = payload.name if (payload and payload.name) else "Default"
    expires_at = None
    if payload and payload.expires_in_days:
        expires_at = datetime.utcnow() + timedelta(days=payload.expires_in_days)

    raw_token = secrets.token_urlsafe(32)
    raw_key = f"aidso_{raw_token}"
    key_prefix = raw_key[:10] + "..." + raw_key[-4:]
    key_hash = ApiKey.hash_key(raw_key)

    api_key_obj = ApiKey(
        project_id=project_id,
        name=key_name,
        key_hash=key_hash,
        key_prefix=key_prefix,
        created_at=datetime.utcnow(),
        expires_at=expires_at,
        revoked=False,
    )
    db.add(api_key_obj)
    db.commit()
    db.refresh(api_key_obj)

    return {
        "id": api_key_obj.id,
        "project_id": api_key_obj.project_id,
        "name": api_key_obj.name,
        "key_prefix": api_key_obj.key_prefix,
        "api_key": raw_key,  # Raw plaintext returned ONLY once upon creation
        "created_at": api_key_obj.created_at.isoformat() if api_key_obj.created_at else None,
        "expires_at": api_key_obj.expires_at.isoformat() if api_key_obj.expires_at else None,
        "revoked": api_key_obj.revoked,
    }


@router.delete("/{project_id}/api-keys")
def revoke_api_key(
    project_id: str,
    key_id: Optional[int] = Query(None),
    payload: Optional[RevokeApiKeyRequest] = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    get_owned_project(project_id, user, db)
    target_id = key_id or (payload.key_id if payload else None)
    if not target_id:
        raise HTTPException(status_code=400, detail="Must provide key_id to revoke")

    key_record = db.query(ApiKey).filter_by(id=target_id, project_id=project_id).first()
    if not key_record:
        raise HTTPException(status_code=404, detail="API key not found")

    key_record.revoked = True
    db.commit()
    return {
        "status": "success",
        "message": f"API key '{key_record.name}' revoked successfully",
        "key_id": key_record.id,
        "revoked": True,
    }


@router.delete("/{project_id}/api-keys/{key_id}")
def revoke_api_key_by_path(
    project_id: str,
    key_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    get_owned_project(project_id, user, db)
    key_record = db.query(ApiKey).filter_by(id=key_id, project_id=project_id).first()
    if not key_record:
        raise HTTPException(status_code=404, detail="API key not found")

    key_record.revoked = True
    db.commit()
    return {
        "status": "success",
        "message": f"API key '{key_record.name}' revoked successfully",
        "key_id": key_record.id,
        "revoked": True,
    }


# ==============================================================================
# Authenticated Inference Endpoint
# ==============================================================================


@router.post("/{project_id}/v1/predict")
def predict_v1(
    project_id: str,
    payload: Union[PredictPayload, List[Dict[str, Any]]],
    project: Project = Depends(authenticate_predict_request),
    db: Session = Depends(get_db),
):
    card = db.query(KnowledgeCard).filter_by(project_id=project_id).first()
    if not card or not card.model_path:
        raise HTTPException(
            status_code=409,
            detail="No trained champion model available for this project",
        )

    # Extract rows from either list of dicts, or PredictPayload with rows or instances
    if isinstance(payload, list):
        rows = payload
    elif isinstance(payload, PredictPayload):
        rows = payload.rows or payload.instances
    elif isinstance(payload, dict):
        rows = payload.get("rows") or payload.get("instances")
    else:
        rows = None

    if not rows or not isinstance(rows, list) or not (1 <= len(rows) <= 1000):
        raise HTTPException(
            status_code=400,
            detail="Provide between 1 and 1000 rows in 'rows' or 'instances'",
        )

    storage = get_storage_provider()
    try:
        model_bytes = storage.download_file(card.model_path)
        return run_operation(
            "predict",
            {
                "rows": rows,
                "target": project.target_variable,
                "problem_type": project.problem_type,
            },
            {"model.pkl": model_bytes},
        )
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))


# ==============================================================================
# Serving Bundle Export
# ==============================================================================


@router.get("/{project_id}/export-serving-bundle")
def export_serving_bundle(
    project_id: str,
    project: Project = Depends(authenticate_predict_request),
    db: Session = Depends(get_db),
):
    card = db.query(KnowledgeCard).filter_by(project_id=project_id).first()
    if not card or not card.model_path:
        raise HTTPException(
            status_code=409,
            detail="No champion model artifact available for export",
        )

    storage = get_storage_provider()
    try:
        model_bytes = storage.download_file(card.model_path)
    except Exception as e:
        raise HTTPException(
            status_code=500, detail=f"Failed to retrieve model artifact: {str(e)}"
        )

    # 1. Dockerfile
    dockerfile_content = f"""FROM python:3.11-slim

WORKDIR /app

# Install system dependencies if required
RUN apt-get update && apt-get install -y --no-install-recommends \\
    build-essential \\
    && rm -rf /var/lib/apt/lists/*

# Install python dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy service and model files
COPY model.pkl .
COPY serve.py .
COPY README.md .

EXPOSE 8000

ENV PYTHONUNBUFFERED=1

CMD ["uvicorn", "serve:app", "--host", "0.0.0.0", "--port", "8000"]
"""

    # 2. requirements.txt
    requirements_content = """fastapi>=0.100.0
uvicorn>=0.23.0
scikit-learn>=1.3.0
pandas>=2.0.0
numpy>=1.24.0
pydantic>=2.0.0
"""

    # 3. serve.py
    best_model_name = card.best_model or "Champion Model"
    target_var = project.target_variable
    prob_type = project.problem_type
    proj_name = project.name.replace('"', '\\"')

    serve_py_content = f'''"""
Standalone FastAPI Serving Service for AIDSO Model.
Project: {proj_name} ({project_id})
Target: {target_var}
Problem Type: {prob_type}
Model: {best_model_name}
"""
import os
import sys
import types
import pickle
import numpy as np
import pandas as pd
from typing import List, Dict, Any, Optional
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
import sklearn.impute

# Support custom unpickling for AIDSO transformers
class KNNImputerPreservingNames(sklearn.impute.KNNImputer):
    def get_feature_names_out(self, input_features=None):
        if self.keep_empty_features and not self.add_indicator:
            names = input_features if input_features is not None else getattr(self, 'feature_names_in_', [f'x{{i}}' for i in range(self.n_features_in_)])
            if len(names) != self.n_features_in_:
                raise ValueError('Input feature names do not match fitted columns')
            return np.asarray(names, dtype=object)
        return super().get_feature_names_out(input_features)

if 'services' not in sys.modules:
    services_mod = types.ModuleType('services')
    sys.modules['services'] = services_mod
    preprocessing_mod = types.ModuleType('services.preprocessing')
    preprocessing_mod.KNNImputerPreservingNames = KNNImputerPreservingNames
    sys.modules['services.preprocessing'] = preprocessing_mod

def clean_frame(frame: pd.DataFrame) -> pd.DataFrame:
    frame = frame.copy().replace([np.inf, -np.inf], np.nan)
    for column in frame.select_dtypes(exclude=np.number):
        frame[column] = frame[column].map(lambda value: str(value) if pd.notna(value) else np.nan)
    return frame

app = FastAPI(
    title="{proj_name} - Model Serving API",
    description="Standalone model inference microservice generated by AIDSO",
    version="1.0.0"
)

MODEL_PATH = os.getenv("MODEL_PATH", "model.pkl")
TARGET_VARIABLE = "{target_var}"
PROBLEM_TYPE = "{prob_type}"

model = None
feature_names = []

@app.on_event("startup")
def load_model():
    global model, feature_names
    if not os.path.exists(MODEL_PATH):
        raise RuntimeError(f"Model file not found at {{MODEL_PATH}}")
    with open(MODEL_PATH, "rb") as f:
        model = pickle.load(f)
    try:
        if hasattr(model, 'named_steps') and 'preprocess' in model.named_steps:
            feature_names = model.named_steps['preprocess'].feature_names_in_.tolist()
        elif hasattr(model, 'feature_names_in_'):
            feature_names = model.feature_names_in_.tolist()
    except Exception:
        feature_names = []

class PredictRequest(BaseModel):
    rows: List[Dict[str, Any]]

@app.get("/health")
def health():
    return {{
        "status": "healthy",
        "model_loaded": model is not None,
        "project_id": "{project_id}",
        "champion_model": "{best_model_name}",
        "problem_type": PROBLEM_TYPE,
        "target": TARGET_VARIABLE
    }}

@app.get("/metadata")
def metadata():
    return {{
        "project_id": "{project_id}",
        "project_name": "{proj_name}",
        "target_variable": TARGET_VARIABLE,
        "problem_type": PROBLEM_TYPE,
        "champion_model": "{best_model_name}",
        "expected_features": feature_names,
    }}

@app.post("/predict")
def predict(payload: PredictRequest):
    if model is None:
        raise HTTPException(status_code=503, detail="Model is not loaded")
    if not (1 <= len(payload.rows) <= 1000):
        raise HTTPException(status_code=400, detail="Provide between 1 and 1000 rows")

    frame = pd.DataFrame(payload.rows)
    if feature_names:
        missing = set(feature_names) - set(frame.columns)
        if missing:
            raise HTTPException(status_code=400, detail=f"Missing columns: {{', '.join(sorted(missing))}}")
        frame = frame[feature_names]

    try:
        cleaned = clean_frame(frame)
        predictions = model.predict(cleaned).tolist()
        result = {{
            "predictions": predictions,
            "target": TARGET_VARIABLE
        }}
        if PROBLEM_TYPE == "classification" and hasattr(model, "predict_proba"):
            result["probabilities"] = model.predict_proba(cleaned).tolist()
            if hasattr(model, "classes_"):
                result["classes"] = model.classes_.tolist()
            elif hasattr(model, "named_steps") and hasattr(model.named_steps.get('model'), "classes_"):
                result["classes"] = model.named_steps['model'].classes_.tolist()
        return result
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("serve:app", host="0.0.0.0", port=int(os.getenv("PORT", "8000")), reload=True)
'''

    # 4. README.md
    sample_features = card.top_features[:4] if (card.top_features and len(card.top_features) > 0) else ["feature_1", "feature_2"]
    sample_row = {feat: 0.0 for feat in sample_features}
    sample_payload_str = json.dumps({"rows": [sample_row]}, indent=2)

    readme_content = f"""# Standalone Model Serving: {project.name}

Production-ready model serving package exported from AIDSO for project `{project_id}`.

- **Champion Model**: {best_model_name}
- **Problem Type**: {prob_type}
- **Target Variable**: {target_var}

---

## Files in this Bundle
- `model.pkl`: Serialized model pipeline.
- `serve.py`: Production FastAPI microservice.
- `Dockerfile`: Container image configuration.
- `requirements.txt`: Python dependencies.
- `README.md`: This guide.

---

## 1. Run with Docker (Recommended)

### Build the Image
```bash
docker build -t aidso-{project_id}-serving:latest .
```

### Run the Container
```bash
docker run -d --name {project_id}-service -p 8000:8000 aidso-{project_id}-serving:latest
```

The service will be listening on `http://localhost:8000`.

---

## 2. Run Locally

```bash
# Create and activate a virtual environment
python -m venv venv
# Linux / macOS:
source venv/bin/activate
# Windows:
.\\venv\\Scripts\\activate

# Install dependencies
pip install -r requirements.txt

# Start FastAPI server
uvicorn serve:app --host 0.0.0.0 --port 8000 --reload
```

---

## 3. Endpoints & cURL Examples

### Health Check
```bash
curl http://localhost:8000/health
```

### Model Metadata & Schema
```bash
curl http://localhost:8000/metadata
```

### Prediction Inference
```bash
curl -X POST http://localhost:8000/predict \\
  -H "Content-Type: application/json" \\
  -d '{sample_payload_str}'
```

Response format:
```json
{{
  "predictions": [...],
  "target": "{target_var}"
}}
```
"""

    # Assemble ZIP in-memory
    zip_buffer = io.BytesIO()
    with zipfile.ZipFile(zip_buffer, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("Dockerfile", dockerfile_content)
        zf.writestr("serve.py", serve_py_content)
        zf.writestr("requirements.txt", requirements_content)
        zf.writestr("model.pkl", model_bytes)
        zf.writestr("README.md", readme_content)

    zip_bytes = zip_buffer.getvalue()
    filename = f"{project_id}_serving_bundle.zip"

    return Response(
        content=zip_bytes,
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
