"""Action tools: the things an autonomous run may do to a project.

Unlike the ``propose_*`` tools used by chat, these execute. Each one goes through
the same route function the UI calls, so ownership checks, validation, sandboxing
and timeline auditing are identical to a user clicking the button.
"""
import os
import time
from datetime import datetime, timedelta
from typing import Optional

from fastapi import HTTPException
from pydantic import BaseModel, Field

from database.models import TimelineEvent, TrainingJob, WorkerHeartbeat
from services.agent.tools import (CHOICES, IMPUTATION_METHODS, ChampionArgs, ToolError, ToolSpec, TrainArgs, TransformArgs,
                                  _active, _cell, _decisions, _idle, _lineup, _lineup_text, _metric_name, _needs_profile, _number, resolve_name)
from services.sandbox import SandboxError


class PlanChange(BaseModel):
    feature: str
    transformation: str


class PlanArgs(BaseModel):
    changes: Optional[list[PlanChange]] = Field(default=None, max_length=200, description='Feature changes to apply; omit to apply recommend_preprocessing in full.')


class RegisterArgs(BaseModel):
    note: str = Field(default='', max_length=300, description='Why this version is being registered.')


class WaitArgs(BaseModel):
    timeout_minutes: Optional[int] = Field(default=None, ge=1, le=120, description='Give up after this many minutes (default: the training time limit).')


def _run(function, *args):
    """Call a route function and turn its HTTP errors into tool errors."""
    try:
        return function(*args)
    except HTTPException as error:
        raise ToolError(str(error.detail)[:300])
    except SandboxError as error:
        raise ToolError(f'The isolated compute sandbox is unavailable: {str(error)[:200]}')
    except ValueError as error:
        raise ToolError(str(error)[:300])


def _audit(context, title, description):
    context.db.add(TimelineEvent(project_id=context.project.id, title=title, description=description, event_type='info'))
    context.db.commit()


def apply_transformation(context, feature, transformation):
    from routers.projects import TransformFeaturePayload, transform_feature
    decisions = _decisions(context)
    name = resolve_name(feature, [item.feature_name for item in decisions], kind='predictor column')
    choice = resolve_name(transformation, sorted(CHOICES), kind='transformation')
    before = _active(next(item for item in decisions if item.feature_name == name))
    if before == choice:
        raise ToolError(f"'{name}' already uses {choice}.")
    _run(transform_feature, context.project.id, TransformFeaturePayload(feature_name=name, transformation=choice), context.user, context.db)
    _audit(context, 'Agent Changed Preprocessing', f'The project agent changed {name} from {before} to {choice}.')
    return {'headline': f'{name}: {before} → {choice}', 'data': {'feature': name, 'before': before, 'after': choice, 'trained_models_cleared': True},
            'markdown': f"Changed `{_cell(name)}` from **{_cell(before)}** to **{choice}**. Trained models were cleared, so the project needs retraining."}


def start_training(context, imputation_method='Median', models=None):
    from routers.training import trigger_training
    method = resolve_name(imputation_method, IMPUTATION_METHODS, kind='imputation method')
    lineup = _lineup(context, models)
    result = _run(lambda: trigger_training(context.project.id, method, current_user=context.user, db=context.db, models=lineup if models else None))
    if result.get('status') != 'queued':
        raise ToolError(result.get('message') or 'Training could not be queued.')
    job = context.db.query(TrainingJob).filter_by(project_id=context.project.id).order_by(TrainingJob.id.desc()).first()
    _audit(context, 'Agent Started Training', f'The project agent queued training job #{job.id}: {_lineup_text(context, lineup)}, {method} imputation.')
    return {'headline': f'Training job #{job.id} queued: {len(lineup)} model(s), {method} imputation',
            'data': {'job_id': job.id, 'imputation_method': method, 'models': lineup, 'status': 'queued'},
            'markdown': f"Queued training job **#{job.id}**: {_lineup_text(context, lineup)} with **{method}** imputation and Optuna search."}


def wait_for_training(context, timeout_minutes=None):
    poll = float(os.getenv('AIDSO_AGENT_POLL_SECONDS', '2'))
    limit = timeout_minutes * 60 if timeout_minutes else int(os.getenv('AIDSO_SANDBOX_TRAIN_TIMEOUT', '900')) + 300
    worker_grace = float(os.getenv('AIDSO_AGENT_WORKER_GRACE_SECONDS', '45'))
    job = context.db.query(TrainingJob).filter_by(project_id=context.project.id).order_by(TrainingJob.id.desc()).first()
    if not job:
        raise ToolError('No training job exists to wait for.')
    job_id, started, last_status = job.id, time.monotonic(), None
    while True:
        context.db.expire_all()
        job = context.db.get(TrainingJob, job_id)
        if job.status != last_status:
            last_status = job.status
            context.progress(f'Training job #{job_id} is {job.status}')
        if job.status in ('completed', 'failed'):
            break
        waited = time.monotonic() - started
        if context.should_stop():
            raise ToolError(f'Stopped while training job #{job_id} was {job.status}. The job itself keeps running.')
        if job.status == 'queued' and waited > worker_grace:
            heartbeat = context.db.query(WorkerHeartbeat).order_by(WorkerHeartbeat.timestamp.desc()).first()
            if not heartbeat or heartbeat.timestamp < datetime.utcnow() - timedelta(seconds=max(30, worker_grace)):
                raise ToolError(f'Training job #{job_id} is still queued and the training worker is not running. Start the worker (python worker/worker.py), then run the agent again.')
        if waited > limit:
            raise ToolError(f'Training job #{job_id} was still {job.status} after {int(limit // 60)} minutes.')
        time.sleep(poll)
    metrics = job.metrics_json or {}
    seconds = int((job.completed_at - job.started_at).total_seconds()) if job.completed_at and job.started_at else None
    if job.status == 'failed':
        raise ToolError(f"Training job #{job_id} failed: {str(metrics.get('error') or 'no error was recorded')[:300]}")
    selection = metrics.get('model_selection') or {}
    return {'headline': f"Job #{job_id} completed; champion {metrics.get('best_model')} ({_metric_name(context)} {_number(metrics.get('best_metric'))})",
            'data': {'job_id': job_id, 'status': 'completed', 'duration_seconds': seconds, 'champion': metrics.get('best_model'),
                     'test_metric': metrics.get('best_metric'), 'metric': _metric_name(context), 'model_selection': selection},
            'markdown': (f"Training job **#{job_id}** completed" + (f" in {seconds}s" if seconds is not None else '')
                         + f". Champion: **{_cell(metrics.get('best_model'))}** (test {_metric_name(context)} {_number(metrics.get('best_metric'))})."
                         + (f" {_cell(selection.get('reason'), 300)}" if selection.get('reason') else ''))}


def apply_preprocessing_plan(context, changes=None):
    from database.models import KnowledgeCard
    from services.agent.tools import recommend_plan
    if context.snapshot.training_active:
        raise ToolError('A training job is in progress; wait for it to finish.')
    recommended = {item['feature']: item for item in recommend_plan(context)}
    requested = [{'feature': item['feature'], 'transformation': item['transformation']} for item in (changes or recommended.values())]
    if not requested:
        raise ToolError('There is nothing to change: the preprocessing plan already fits the data.')
    decisions = {item.feature_name: item for item in _decisions(context)}
    applied = []
    for item in requested:
        name = resolve_name(item['feature'], list(decisions), kind='predictor column')
        choice = resolve_name(item['transformation'], sorted(CHOICES), kind='transformation')
        decision = decisions[name]
        before = _active(decision)
        if before == choice:
            continue
        decision.override_active, decision.user_choice = True, choice
        applied.append({'feature': name, 'from': before, 'transformation': choice, 'reason': (recommended.get(name) or {}).get('reason', 'requested')})
    kept = [name for name, decision in decisions.items() if _active(decision) != 'Drop Feature']
    if not kept:
        context.db.rollback()
        raise ToolError('That plan would drop every predictor; keep at least one column.')
    if not applied:
        raise ToolError('Every requested transformation is already in place.')
    context.project.status = 'Preprocessed'
    card = context.db.query(KnowledgeCard).filter_by(project_id=context.project.id).first()
    if card and card.model_path:
        # Same rule as changing a transformation by hand: old models no longer match the features.
        card.status, card.best_model, card.best_f1, card.best_accuracy, card.best_mse = 'Preprocessed', 'None', None, None, None
        card.model_path, card.models_tested_count, card.models_comparison_json = None, 0, {}
        card.top_features, card.shap_global_json, card.shap_local_json = [], [], None
    summary = ', '.join(f"{item['feature']} → {item['transformation']}" for item in applied[:8]) + ('…' if len(applied) > 8 else '')
    _audit(context, 'Agent Applied Preprocessing Plan', f'The project agent changed {len(applied)} feature(s): {summary}')
    drops = [item['feature'] for item in applied if item['transformation'] == 'Drop Feature']
    return {'headline': f"{len(applied)} feature(s) changed" + (f"; dropped {', '.join(drops[:4])}" if drops else ''),
            'data': {'applied': applied, 'kept_features': len(kept)},
            'markdown': '**Preprocessing plan applied**\n\n' + '\n'.join(f"- `{_cell(item['feature'])}`: {_cell(item['from'])} → **{item['transformation']}** — {_cell(item['reason'], 160)}" for item in applied[:25])}


def register_model(context, note=''):
    from services.registry import RegistryError, register_champion
    try:
        record = register_champion(context.db, context.project, context.storage, registered_by='agent', note=note or 'Registered by the project agent after verification.')
    except RegistryError as error:
        raise ToolError(str(error))
    details = record.details_json or {}
    return {'headline': f'{record.model_name} registered as version {record.version}',
            'data': {'version': record.version, 'model': record.model_name, 'validation_metric': record.validation_metric,
                     'test_metric': record.test_metric, 'imputation': details.get('imputation')},
            'markdown': (f"Registered **{_cell(record.model_name)}** as **version {record.version}** "
                         f"(validation {record.metric_name} {_number(record.validation_metric)}, test {_number(record.test_metric)}). "
                         'It stays downloadable from the Model Registry even after later retraining.')}


def select_champion(context, model_name, reason=''):
    from routers.inference import ChampionRequest, select_champion as route
    name = resolve_name(model_name, context.snapshot.trained_models, kind='trained model')
    before = context.snapshot.champion
    if name == before:
        raise ToolError(f'{name} is already the champion.')
    why = (reason or '').strip()[:900] or 'Selected by the project agent.'
    _run(route, context.project.id, ChampionRequest(model_name=name, reason=f'[Project agent] {why}'), context.user, context.db)
    return {'headline': f'Champion: {before} → {name}', 'data': {'before': before, 'after': name, 'reason': why},
            'markdown': f"Switched the champion from **{_cell(before)}** to **{_cell(name)}**. Reason: {_cell(why, 300)}"}


ACTIONS = (
    ToolSpec('apply_preprocessing_plan', 'action', 'Apply preprocessing plan',
             'CHANGES THE PROJECT: applies feature changes in one step (default: everything recommend_preprocessing suggests). Trained models are cleared and must be retrained.',
             apply_preprocessing_plan, args=PlanArgs, requires=lambda s: _idle(s) or _needs_profile(s), kind='action'),
    ToolSpec('register_model', 'action', 'Register the model',
             'CHANGES THE PROJECT: saves the current champion as a new immutable, downloadable version in the model registry. Use after training is verified.',
             register_model, args=RegisterArgs, requires=lambda s: _idle(s) or (None if s.champion else 'No champion model to register yet.'), kind='action'),
    ToolSpec('apply_transformation', 'action', 'Apply a transformation',
             'CHANGES THE PROJECT: sets the preprocessing transformation of one predictor column. Trained models are cleared and must be retrained.',
             apply_transformation, args=TransformArgs, requires=lambda s: _idle(s) or _needs_profile(s), kind='action'),
    ToolSpec('start_training', 'action', 'Start training',
             "CHANGES THE PROJECT: queues training of this task's model family (or a subset of it) with hyperparameter search, replacing existing models when it completes. "
             'Always follow with wait_for_training.',
             start_training, args=TrainArgs, requires=lambda s: _idle(s) or _needs_profile(s), kind='action'),
    ToolSpec('wait_for_training', 'training', 'Wait for training',
             'Blocks until the current training job completes or fails, then returns the champion and its score.',
             wait_for_training, args=WaitArgs, requires=lambda s: None if s.has_jobs else 'No training job has been started yet.'),
    ToolSpec('select_champion', 'action', 'Select the champion',
             'CHANGES THE PROJECT: makes another successfully trained model the champion used for predictions and explanations.',
             select_champion, args=ChampionArgs,
             requires=lambda s: _idle(s) or (None if len(s.trained_models) >= 2 else 'At least two trained models are needed to switch the champion.'),
             kind='action'),
)
