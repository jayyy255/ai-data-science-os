from dotenv import load_dotenv
load_dotenv()

import uvicorn
import os
from fastapi import FastAPI, Depends
from fastapi.middleware.cors import CORSMiddleware

from database.connection import engine, get_db
from database.models import WorkerHeartbeat
from routers.projects import router as projects_router
from routers.training import router as training_router
from routers.chat import router as chat_router
from routers.agent import router as agent_router
from routers.registry import router as registry_router
from routers.auth import router as auth_router
from routers.inference import router as inference_router
from routers.serving import router as serving_router

from database.schema import initialize_database
from sqlalchemy import text
from services.security import get_current_user
from services.config import validate_or_exit
validate_or_exit()   # bad numbers stop the rollout here, not on the first request
initialize_database(engine)

from services.agent.runner import recover_interrupted_runs, start_recovery_sweeper
recover_interrupted_runs()

with engine.connect() as conn:
    # Seed dummy user: dummy_user / dummy@aidso.ai / password123
    try:
        if os.getenv('ENVIRONMENT', 'local') != 'local':
            raise RuntimeError('Demo account seeding disabled in production')
        cursor = conn.execute(text("SELECT username FROM users WHERE username = 'dummy_user';")).fetchone()
        if not cursor:
            import bcrypt
            hashed = bcrypt.hashpw("password123".encode('utf-8'), bcrypt.gensalt()).decode('utf-8')
            conn.execute(text(
                "INSERT INTO users (full_name, username, email, password_hash) "
                "VALUES ('Demo Dummy Account', 'dummy_user', 'dummy@aidso.ai', :pw_hash);"
            ), {"pw_hash": hashed})
            conn.commit()
            print("Seeded 'dummy_user' account successfully.")
    except Exception as e:
        print(f"Database dummy user seeding exception: {e}")

app = FastAPI(title="AIDSO Backend API", version="1.0.0")


@app.on_event('startup')
def _resume_orphaned_agent_runs():
    # Runs whose API process died are resumed by whichever replica notices first.
    start_recovery_sweeper()

from services.security import ScannerUnavailable
from services.sandbox import SandboxError
from fastapi.responses import JSONResponse

@app.exception_handler(ScannerUnavailable)
@app.exception_handler(SandboxError)
async def sandbox_unavailable(request, error):
    return JSONResponse(status_code=503, content={'detail': str(error)})

from services import errors as api_errors
api_errors.install(app)


@app.get('/api/health')
def health():
    """Liveness: the process answers. Deliberately checks nothing else, so an outage elsewhere does not restart every pod."""
    return {"status": "ok"}


@app.get('/api/ready')
def ready():
    """Readiness: can this pod serve? The database is required; storage being down degrades but does not unready."""
    checks, status = {}, 200
    try:
        with engine.connect() as connection:
            connection.execute(text('SELECT 1'))
        checks['database'] = 'ok'
    except Exception as error:
        checks['database'], status = f'unavailable ({type(error).__name__})', 503
    try:
        from services.storage.factory import get_storage_provider
        provider = get_storage_provider()
        if hasattr(provider, 'check'):
            provider.check()
        checks['storage'] = 'ok'
    except Exception as error:
        checks['storage'] = f'unavailable ({type(error).__name__})'
    return JSONResponse(status_code=status, content={'status': 'ok' if status == 200 else 'unavailable', **checks})

# CORS setup
app.add_middleware(
    CORSMiddleware,
    allow_origins=[origin.strip() for origin in os.getenv('CORS_ORIGINS', 'http://localhost:5173,http://127.0.0.1:5173,http://localhost:8081,http://127.0.0.1:8081').split(',') if origin.strip()],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include Routers
app.include_router(projects_router)
app.include_router(training_router)
app.include_router(chat_router)
app.include_router(agent_router)
app.include_router(registry_router)
app.include_router(auth_router)
app.include_router(inference_router)
app.include_router(serving_router)
# Storage diagnostics are not exposed as a public data endpoint.

@app.get('/api/system')
def system_status(user=Depends(get_current_user), db=Depends(get_db)):
    from services.storage.factory import get_storage_provider
    from services.gemini import GeminiService
    storage = get_storage_provider()
    heartbeat = db.query(WorkerHeartbeat).order_by(WorkerHeartbeat.timestamp.desc()).first()
    return {
        'database': engine.dialect.name,
        'storage': 'AWS S3' if os.getenv('ENVIRONMENT', 'local') != 'local' else 'MinIO' if storage.client_enabled else 'Local filesystem',
        'gemini': 'Configured' if GeminiService().client_enabled else 'Not configured (local summaries available)',
        'worker_last_seen': heartbeat.timestamp.isoformat() + 'Z' if heartbeat else None,
        'queue': 'Database task queue',
        'upload_approval': 'Private quarantine and isolated CSV validation; malware scanning temporarily skipped' if os.getenv('AIDSO_MALWARE_SCANNER', 'clamav') == 'bypass' else 'Private quarantine, malware checks and isolated CSV validation required',
        'malware_scanner_mode': os.getenv('AIDSO_MALWARE_SCANNER', 'clamav'),
        'execution_backend': 'Docker sandbox (required; no unsandboxed fallback)',
        'sandbox_image': os.getenv('AIDSO_SANDBOX_IMAGE', 'aidso-sandbox:local'),
    }

if __name__ == '__main__':
    uvicorn.run('main:app', host='0.0.0.0', port=int(os.getenv('PORT', '8000')), reload=True)
