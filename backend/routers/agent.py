import json
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

import database.connection as connection
from database.connection import get_db
from database.models import AgentRun, Project, User
from services.agent.graph import run_agent, stream_agent, tool_catalog
from services.agent.runner import ACTIVE, RunConflict, serialize, start_run
from services.rate_limit import training_rate_limit
from services.security import get_current_user

router = APIRouter(prefix='/api/projects', tags=['agent'])


class AgentTurn(BaseModel):
    role: Literal['user', 'assistant']
    content: str = Field(max_length=8000)


class AgentQuery(BaseModel):
    question: str = Field(min_length=1, max_length=4000)
    history: list[AgentTurn] = Field(default_factory=list, max_length=12)


def owned_project(db, project_id, user):
    project = db.query(Project).filter(Project.id == project_id, Project.username == user.username).first()
    if not project:
        raise HTTPException(status_code=404, detail='Project not found or unauthorized')
    return project


def _question(payload):
    question = payload.question.strip()
    if not question:
        raise HTTPException(status_code=400, detail='Question is required')
    return question, [turn.model_dump() for turn in payload.history]


class RunRequest(BaseModel):
    goal: str = Field(min_length=3, max_length=2000)
    mode: Literal['auto', 'review'] = 'auto'


class RunDecision(BaseModel):
    approve: bool


def owned_run(db, project_id, run_id, user):
    owned_project(db, project_id, user)
    run = db.query(AgentRun).filter(AgentRun.id == run_id, AgentRun.project_id == project_id).first()
    if not run:
        raise HTTPException(status_code=404, detail='Agent run not found')
    return run


@router.post('/{project_id}/agent/runs')
def create_run(project_id: str, payload: RunRequest, current_user: User = Depends(get_current_user), db: Session = Depends(get_db),
               _rate_limited: None = Depends(training_rate_limit)):
    """Give the agent a goal. It works on it in the background; poll the run to follow it."""
    project = owned_project(db, project_id, current_user)
    goal = payload.goal.strip()
    if len(goal) < 3:
        raise HTTPException(status_code=400, detail='Describe the goal for the agent')
    try:
        return serialize(start_run(db, project, current_user, goal, payload.mode))
    except RunConflict as error:
        raise HTTPException(status_code=409, detail=str(error))


@router.get('/{project_id}/agent/runs')
def list_runs(project_id: str, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    owned_project(db, project_id, current_user)
    runs = db.query(AgentRun).filter(AgentRun.project_id == project_id).order_by(AgentRun.created_at.desc()).limit(15).all()
    return {'runs': [serialize(run, detail=False) for run in runs]}


@router.get('/{project_id}/agent/runs/{run_id}')
def get_run(project_id: str, run_id: str, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return serialize(owned_run(db, project_id, run_id, current_user))


@router.post('/{project_id}/agent/runs/{run_id}/decision')
def decide_run(project_id: str, run_id: str, payload: RunDecision, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Approve or decline the change a review-mode run is waiting on."""
    run = owned_run(db, project_id, run_id, current_user)
    if run.status != 'waiting_approval' or not run.pending_json:
        raise HTTPException(status_code=409, detail='This run is not waiting for a decision')
    run.decision = 'approve' if payload.approve else 'reject'
    db.commit()
    return serialize(run)


@router.post('/{project_id}/agent/runs/{run_id}/cancel')
def cancel_run(project_id: str, run_id: str, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    run = owned_run(db, project_id, run_id, current_user)
    if run.status not in ACTIVE:
        raise HTTPException(status_code=409, detail='This run has already finished')
    run.cancel_requested = True
    db.commit()
    return serialize(run)


@router.get('/{project_id}/agent/tools')
def agent_tools(project_id: str, registry: Literal['chat', 'run'] = 'chat', current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Tools the agent can use for this project right now, and why the others are unavailable."""
    return tool_catalog(db, owned_project(db, project_id, current_user), registry=registry)


@router.post('/{project_id}/agent')
def agent(project_id: str, payload: AgentQuery, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    question, history = _question(payload)
    return run_agent(db, owned_project(db, project_id, current_user), question, history)


@router.post('/{project_id}/agent/stream')
def agent_stream(project_id: str, payload: AgentQuery, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Same agent as ``/agent``, as newline-delimited JSON events so the UI can show tool calls live."""
    question, history = _question(payload)
    owned_project(db, project_id, current_user)
    username = current_user.username

    def events():
        # The request-scoped session may close before the stream is consumed.
        with connection.SessionLocal() as session:
            try:
                project = session.query(Project).filter(Project.id == project_id, Project.username == username).first()
                if not project:
                    raise LookupError('Project not found')
                for event in stream_agent(session, project, question, history):
                    yield json.dumps(event, default=str) + '\n'
            except Exception as error:
                print(f'Agent stream failed: {type(error).__name__}')
                yield json.dumps({'type': 'error', 'detail': 'The agent could not complete this request.'}) + '\n'

    return StreamingResponse(events(), media_type='application/x-ndjson',
                             headers={'Cache-Control': 'no-cache', 'X-Accel-Buffering': 'no'})
