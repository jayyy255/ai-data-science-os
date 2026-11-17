"""Tool registry for the project agent.

Every tool is scoped to one project the caller already owns. A tool declares
when it is usable (``requires``) from a snapshot of the dataset and of the
results produced so far, so the agent is only ever offered tools that can
succeed for this project. Tools never mutate the project: ``propose_*`` tools
return an action the user must confirm in the UI.
"""
import difflib
import json
import os
import re
import time
from dataclasses import dataclass, field
from typing import Callable, Optional

from pydantic import BaseModel, Field, ValidationError

from database.models import DecisionMemory, KnowledgeCard, TimelineEvent, TrainingJob
from services.assistant_context import safe_context
from services.preprocessing import CHOICES
from services.sandbox import SandboxError, redact, run_operation

IMPUTATION_METHODS = ('Median', 'Mean', 'Mode', 'KNN', 'Auto')   # Auto: the sandbox screens strategies and keeps the best
CATEGORY_LABELS = {
    'dataset': 'Dataset', 'preprocessing': 'Preprocessing', 'training': 'Training',
    'results': 'Results', 'explainability': 'Explainability', 'monitoring': 'Monitoring',
    'action': 'Actions',
}


class ToolError(Exception):
    """A tool could not answer; the message is safe to show to the user."""


# --------------------------------------------------------------------------
# Project snapshot: the dataset and result facts that tool selection depends on
# --------------------------------------------------------------------------
@dataclass(frozen=True)
class Snapshot:
    project_name: str
    target: str
    problem_type: str
    status: str
    rows: int
    columns: int
    missing_pct: float
    has_profile: bool
    has_missing: bool
    is_imbalanced: bool
    text_columns: int
    correlated_columns: int
    feature_names: tuple
    trained_models: tuple
    champion: Optional[str]
    has_importance: bool
    has_hpo: bool
    has_jobs: bool
    training_active: bool
    has_monitoring: bool

    def summary(self):
        """Compact description given to the planner."""
        return {
            'project': self.project_name, 'status': self.status,
            'dataset': {'rows': self.rows, 'columns': self.columns, 'target': self.target,
                        'problem_type': self.problem_type, 'missing_pct': round(self.missing_pct, 2),
                        'has_missing_values': self.has_missing, 'class_imbalance': self.is_imbalanced,
                        'text_columns': self.text_columns, 'column_names': list(self.feature_names[:60])},
            'results': {'trained_models': list(self.trained_models), 'champion': self.champion,
                        'training_in_progress': self.training_active,
                        'feature_importance_available': self.has_importance,
                        'monitoring_report_available': self.has_monitoring},
        }


@dataclass
class AgentContext:
    db: object
    project: object
    card: object
    storage: object
    profile: dict
    jobs: list
    monitoring: Optional[dict]
    snapshot: Snapshot = field(default=None)
    user: object = None                 # set for autonomous runs; action tools act as this user
    should_stop: Callable = lambda: False
    progress: Callable = lambda message: None


def load_monitoring(storage, project_id):
    try:
        name = f'{project_id}_monitoring.json'
        if getattr(storage, 'client_enabled', True):
            path = f's3://{storage.bucket_name}/reports/{name}'
        else:
            path = 'file://' + os.path.abspath(os.path.join(storage.local_fallback_dir, name))
        report = json.loads(storage.download_file(path))
        return report if isinstance(report, dict) else None
    except Exception:
        return None


def _trained(card):
    comparison = (card.models_comparison_json or {}) if card else {}
    return {name: item for name, item in comparison.items() if isinstance(item, dict) and item.get('status') == 'Trained'}


def _champion(card):
    return card.best_model if card and card.model_path and card.best_model not in (None, '', 'None') else None


def _latest_completed(jobs):
    return next((job for job in jobs if job.status == 'completed'), None)


def build_context(db, project, storage):
    card = db.query(KnowledgeCard).filter_by(project_id=project.id).first()
    jobs = db.query(TrainingJob).filter_by(project_id=project.id).order_by(TrainingJob.id.desc()).limit(5).all()
    profile = project.eda_profile_json or {}
    features = profile.get('features') or []
    completed = _latest_completed(jobs)
    monitoring = load_monitoring(storage, project.id)
    context = AgentContext(db=db, project=project, card=card, storage=storage, profile=profile, jobs=jobs, monitoring=monitoring)
    context.snapshot = Snapshot(
        project_name=project.name, target=project.target_variable, problem_type=project.problem_type,
        status=project.status or 'Created',
        rows=profile.get('rows_count') or (card.rows_count if card else 0) or 0,
        columns=profile.get('columns_count') or (card.columns_count if card else 0) or 0,
        missing_pct=float(profile.get('missing_pct') or 0),
        has_profile=bool(features),
        has_missing=any((item.get('missing') or 0) > 0 for item in features),
        is_imbalanced=str(profile.get('is_imbalanced') or 'None') != 'None',
        text_columns=int(profile.get('text_count') or 0),
        correlated_columns=len((profile.get('correlations') or {}).get('columns') or []),
        feature_names=tuple(str(item.get('name')) for item in features),
        trained_models=tuple(_trained(card)),
        champion=_champion(card),
        has_importance=bool(card and card.shap_global_json),
        has_hpo=bool(completed and (completed.metrics_json or {}).get('hpo_trials')),
        has_jobs=bool(jobs),
        training_active=project.status == 'Training' or any(job.status in ('queued', 'running') for job in jobs),
        has_monitoring=monitoring is not None,
    )
    return context


# --------------------------------------------------------------------------
# Argument schemas
# --------------------------------------------------------------------------
class NoArgs(BaseModel):
    pass


class ColumnArgs(BaseModel):
    column: str = Field(description='Exact name of a dataset column.')


class TopArgs(BaseModel):
    top_n: int = Field(default=8, ge=1, le=25, description='How many entries to return.')


class DecisionArgs(BaseModel):
    feature: Optional[str] = Field(default=None, description='Optional column name; omit for every column.')


class TrialArgs(BaseModel):
    model: Optional[str] = Field(default=None, description='Optional model name, for example "XGBoost".')
    top_n: int = Field(default=5, ge=1, le=20, description='How many of the best trials to return.')


class RowArgs(BaseModel):
    row_index: int = Field(ge=0, description='Zero-based row index in the project dataset.')


class TimelineArgs(BaseModel):
    limit: int = Field(default=10, ge=1, le=30, description='How many recent events to return.')


class TrainArgs(BaseModel):
    imputation_method: str = Field(default='Median', description='One of Median, Mean, Mode, KNN.')
    models: Optional[list[str]] = Field(default=None, max_length=5, description="Optional subset of this task's model family (see model_family); omit to train the whole family.")


def _lineup(context, models):
    from services.model_search import resolve_models
    try:
        return resolve_models(context.project.problem_type, models)
    except ValueError as error:
        raise ToolError(str(error))


def _lineup_text(context, lineup):
    from services.model_search import family_names
    if lineup == family_names(context.project.problem_type):
        return f"all {len(lineup)} {context.project.problem_type} models ({', '.join(lineup)})"
    return ', '.join(lineup)


class TransformArgs(BaseModel):
    feature: str = Field(description='Predictor column to transform.')
    transformation: str = Field(description='One of: ' + ', '.join(sorted(CHOICES)) + '.')


class ChampionArgs(BaseModel):
    model_name: str = Field(description='Name of a successfully trained model.')
    reason: str = Field(default='', max_length=500, description='Why this model should serve predictions.')


# --------------------------------------------------------------------------
# Helpers
# --------------------------------------------------------------------------
def _number(value, digits=4):
    if value is None:
        return 'n/a'
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return str(value)
    if isinstance(value, int) or float(value).is_integer() and abs(value) >= 1000:
        return f'{int(value):,}'
    if abs(value) >= 1000:
        return f'{value:,.0f}'
    return f'{value:.{digits}f}'.rstrip('0').rstrip('.') if abs(value) >= 0.0001 or value == 0 else f'{value:.2e}'


STORAGE_URI = re.compile(r'(?:file|s3)://[^\s`|)]+')


def _scrub(value):
    """Redact secrets and internal storage locations from anything a tool returns."""
    if isinstance(value, str):
        return STORAGE_URI.sub('[storage location]', redact(value))
    if isinstance(value, dict):
        return {key: _scrub(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_scrub(item) for item in value]
    return value


def _cell(value, limit=60):
    """Dataset-derived text placed in a Markdown table."""
    return redact(str(value)).replace('|', '\\|').replace('\n', ' ')[:limit]


def _table(headers, rows):
    lines = ['| ' + ' | '.join(headers) + ' |', '|' + '---|' * len(headers)]
    lines += ['| ' + ' | '.join(_cell(value) for value in row) + ' |' for row in rows]
    return '\n'.join(lines)


def resolve_name(name, candidates, kind='column'):
    wanted = str(name or '').strip()
    options = [str(item) for item in candidates]
    for option in options:
        if option == wanted:
            return option
    folded = [option for option in options if option.lower() == wanted.lower()]
    if len(folded) == 1:
        return folded[0]
    close = difflib.get_close_matches(wanted.lower(), [option.lower() for option in options], n=1, cutoff=0.82)
    if close:
        return next(option for option in options if option.lower() == close[0])
    listed = ', '.join(options[:25]) + ('…' if len(options) > 25 else '')
    raise ToolError(f"Unknown {kind} '{wanted[:80]}'. Available: {listed}")


def _metric_name(context):
    return 'weighted F1' if context.project.problem_type == 'classification' else 'MSE'


def _features(context):
    return context.profile.get('features') or []


def _decisions(context):
    return context.db.query(DecisionMemory).filter_by(project_id=context.project.id).all()


def _active(decision):
    return decision.user_choice if decision.override_active and decision.user_choice else decision.decision


# --------------------------------------------------------------------------
# Dataset tools
# --------------------------------------------------------------------------
def dataset_overview(context):
    profile, snap = context.profile, context.snapshot
    types = {'numerical': profile.get('numerical_count', 0), 'categorical': profile.get('categorical_count', 0),
             'datetime': profile.get('datetime_count', 0), 'text': profile.get('text_count', 0)}
    quality = profile.get('quality_health') or {}
    data = {'rows': snap.rows, 'columns': snap.columns, 'target': snap.target, 'problem_type': snap.problem_type,
            'column_types': types, 'missing_pct': round(snap.missing_pct, 2), 'quality': quality,
            'column_names': list(snap.feature_names[:60]), 'project_status': snap.status}
    kinds = ', '.join(f'{count} {kind}' for kind, count in types.items() if count)
    markdown = (f"**{_cell(snap.project_name)}** has **{snap.rows:,} rows × {snap.columns} columns**. "
                f"Target `{_cell(snap.target)}` is a **{snap.problem_type}** task.\n\n"
                f"- Column types: {kinds or 'not profiled'}\n"
                f"- Missing cells: {_number(snap.missing_pct, 2)}%\n"
                + ''.join(f"- {label}: {_cell(quality[key])}\n" for key, label in
                          (('duplicates', 'Duplicates'), ('outliers', 'Outliers'), ('classImbalance', 'Class imbalance')) if key in quality))
    return {'headline': f'{snap.rows:,} rows × {snap.columns} columns, {snap.problem_type} on {snap.target}', 'markdown': markdown, 'data': data}


def column_profile(context, column):
    features = _features(context)
    name = resolve_name(column, [item.get('name') for item in features])
    meta = next(item for item in features if str(item.get('name')) == name)
    distribution = (context.profile.get('distributions') or {}).get(name) or []
    decision = next((item for item in _decisions(context) if item.feature_name == name), None)
    # Profiles created before semantic types were recorded only carry the pandas dtype.
    kind = meta.get('semantic_type') or ('numerical' if any(word in str(meta.get('type')) for word in ('int', 'float')) else 'categorical')
    data = {'column': name, 'dtype': meta.get('type'), 'semantic_type': kind,
            'missing_pct': meta.get('missing'), 'unique_values': meta.get('unique'), 'sample': meta.get('sample'),
            'is_target': name == context.project.target_variable, 'distribution': distribution[:8],
            'transformation': _active(decision) if decision else None}
    markdown = (f"**`{_cell(name)}`** — {kind} (`{meta.get('type')}`), "
                f"{_number(meta.get('missing'), 2)}% missing, {_number(meta.get('unique'))} unique values"
                + (', **target column**' if data['is_target'] else '') + '.\n')
    if decision:
        markdown += f"\nPreprocessing: **{_cell(_active(decision))}**{' (your override)' if decision.override_active else ''}.\n"
    if distribution:
        markdown += '\n' + _table(['Value / bin', 'Rows'], [(item.get('bin'), _number(item.get('count'))) for item in distribution[:8]])
    return {'headline': f"{name}: {kind},{_number(meta.get('missing'), 2)}% missing, {meta.get('unique')} unique", 'markdown': markdown, 'data': data, 'args': {'column': name}}


def data_quality_report(context):
    features, quality = _features(context), context.profile.get('quality_health') or {}
    predictors = [item for item in features if item.get('name') != context.project.target_variable]
    missing = sorted((item for item in features if (item.get('missing') or 0) > 0), key=lambda item: -item['missing'])
    empty = [item['name'] for item in predictors if (item.get('missing') or 0) >= 100]
    constant = [item['name'] for item in predictors if (item.get('unique') or 0) <= 1 and item['name'] not in empty]
    rows = context.snapshot.rows or 1
    high_cardinality = [item['name'] for item in predictors if item.get('semantic_type') == 'categorical'
                        and (item.get('unique') or 0) > max(50, rows * 0.5)]
    issues = []
    if missing:
        issues.append(f"{len(missing)} column(s) contain missing values (worst: `{_cell(missing[0]['name'])}` at {_number(missing[0]['missing'], 2)}%).")
    if empty:
        issues.append('Entirely empty column(s): ' + ', '.join(f'`{_cell(name)}`' for name in empty[:8]) + '.')
    if constant:
        issues.append('Constant column(s) carry no signal: ' + ', '.join(f'`{_cell(name)}`' for name in constant[:8]) + '.')
    if high_cardinality:
        issues.append('High-cardinality categorical column(s): ' + ', '.join(f'`{_cell(name)}`' for name in high_cardinality[:8]) + '.')
    if context.snapshot.is_imbalanced:
        issues.append(f"Target classes are imbalanced: {_cell(quality.get('classImbalance'))}.")
    for key in ('duplicates', 'outliers'):
        if quality.get(key) and not str(quality[key]).startswith(('0 ', 'No ')):
            issues.append(_cell(quality[key]).capitalize() + '.')
    data = {'missing_columns': [{'column': item['name'], 'missing_pct': item['missing']} for item in missing[:15]],
            'empty_columns': empty[:15], 'constant_columns': constant[:15], 'high_cardinality_columns': high_cardinality[:15],
            'quality': quality, 'issues': issues}
    markdown = '**Data quality**\n\n' + ('\n'.join(f'- {issue}' for issue in issues) if issues else 'No data-quality issues were detected in the profile.')
    if missing:
        markdown += '\n\n' + _table(['Column', 'Missing %'], [(item['name'], _number(item['missing'], 2)) for item in missing[:10]])
    return {'headline': f'{len(issues)} data-quality issue(s) found' if issues else 'No data-quality issues detected', 'markdown': markdown, 'data': data}


def correlation_analysis(context, top_n=8):
    matrix = context.profile.get('correlations') or {}
    columns, values = matrix.get('columns') or [], matrix.get('values') or []
    pairs = []
    for left in range(len(columns)):
        for right in range(left + 1, len(columns)):
            try:
                pairs.append({'a': columns[left], 'b': columns[right], 'r': round(float(values[left][right]), 4)})
            except (IndexError, TypeError, ValueError):
                continue
    pairs.sort(key=lambda item: -abs(item['r']))
    target = context.project.target_variable
    with_target = [item for item in pairs if target in (item['a'], item['b'])]
    data = {'columns_compared': columns, 'strongest_pairs': pairs[:top_n], 'with_target': with_target[:top_n],
            'note': 'Pearson correlation over the first 8 numeric columns of the profile.'}
    markdown = '**Strongest linear relationships** (Pearson, first 8 numeric columns)\n\n' + _table(
        ['Column A', 'Column B', 'r'], [(item['a'], item['b'], f"{item['r']:+.3f}") for item in pairs[:top_n]])
    if with_target:
        best = with_target[0]
        other = best['b'] if best['a'] == target else best['a']
        markdown += f"\n\nMost correlated with the target `{_cell(target)}`: `{_cell(other)}` (r = {best['r']:+.3f})."
    top = pairs[0] if pairs else None
    return {'headline': f"Strongest pair: {top['a']} ↔ {top['b']} (r = {top['r']:+.2f})" if top else 'No numeric pairs to compare', 'markdown': markdown, 'data': data}


def class_balance(context):
    classes = context.profile.get('class_distribution') or []
    total = sum(item.get('count', 0) for item in classes) or 1
    rows = [{'class': item.get('name'), 'count': item.get('count', 0), 'share_pct': round(item.get('count', 0) / total * 100, 2)} for item in classes]
    rows.sort(key=lambda item: -item['count'])
    ratio = round(rows[0]['count'] / max(rows[-1]['count'], 1), 2) if rows else None
    imbalanced = bool(rows) and rows[0]['share_pct'] > 70
    data = {'classes': rows[:30], 'majority_to_minority_ratio': ratio, 'imbalanced': imbalanced}
    markdown = (f"**Class balance for `{_cell(context.project.target_variable)}`**\n\n"
                + _table(['Class', 'Rows', 'Share'], [(item['class'], f"{item['count']:,}", f"{item['share_pct']}%") for item in rows[:12]])
                + f"\n\nMajority-to-minority ratio: **{ratio}:1**. "
                + ('The target is **imbalanced**; weighted F1 is the right metric, and synthetic augmentation on the Dataset page can add minority rows.'
                   if imbalanced else 'The classes are reasonably balanced.'))
    return {'headline': f"{len(rows)} classes, ratio {ratio}:1" + (' (imbalanced)' if imbalanced else ''), 'markdown': markdown, 'data': data}


# --------------------------------------------------------------------------
# Preprocessing, training and result tools
# --------------------------------------------------------------------------
def preprocessing_decisions(context, feature=None):
    decisions = _decisions(context)
    if feature:
        name = resolve_name(feature, [item.feature_name for item in decisions])
        decisions = [item for item in decisions if item.feature_name == name]
    rows = [{'feature': item.feature_name, 'transformation': _active(item), 'recommended': item.decision,
             'overridden_by_user': bool(item.override_active), 'reason': item.reason, 'confidence': item.confidence}
            for item in decisions[:40]]
    overrides = sum(row['overridden_by_user'] for row in rows)
    counts = {}
    for row in rows:
        counts[row['transformation']] = counts.get(row['transformation'], 0) + 1
    data = {'decisions': rows, 'total': len(decisions), 'by_transformation': counts}
    markdown = (f"**Preprocessing plan** — {len(decisions)} feature(s), {overrides} user override(s)\n\n"
                + _table(['Feature', 'Transformation', 'Source'],
                         [(row['feature'], row['transformation'], 'Override' if row['overridden_by_user'] else 'Recommended') for row in rows[:15]]))
    if len(rows) == 1:
        markdown += f"\n\nReason: {_cell(rows[0]['reason'], 400)}"
    elif len(decisions) > 15:
        markdown += f"\n\n…and {len(decisions) - 15} more."
    return {'headline': ', '.join(f'{count}× {name}' for name, count in sorted(counts.items(), key=lambda item: -item[1])[:3]) or 'No decisions recorded', 'markdown': markdown, 'data': data}


def model_leaderboard(context):
    classification = context.project.problem_type == 'classification'
    comparison = (context.card.models_comparison_json or {}) if context.card else {}
    rows = []
    for name, item in comparison.items():
        if not isinstance(item, dict):
            continue
        rows.append({'model': name, 'status': item.get('status'), 'validation_score': item.get('validation_metric'),
                     'test_score': item.get('metric'), 'accuracy': item.get('accuracy'), 'hpo_trials': item.get('hpo_trials'),
                     'best_params': item.get('best_params'), 'error': item.get('error'),
                     'is_champion': name == context.snapshot.champion})
    def rank(row):
        score = row['validation_score'] if row['validation_score'] is not None else row['test_score']
        if row['status'] != 'Trained' or score is None:
            return (1, 0)
        return (0, -score if classification else score)
    rows.sort(key=rank)
    completed = _latest_completed(context.jobs)
    selection = (completed.metrics_json or {}).get('model_selection') if completed else None
    metric = _metric_name(context)
    data = {'metric': metric, 'direction': 'higher is better' if classification else 'lower is better',
            'champion': context.snapshot.champion, 'models': rows, 'automatic_selection': selection,
            'selection_job_id': completed.id if completed else None,
            'note': 'Automatic selection uses validation scores; test scores are held out.'}
    markdown = (f"**Model leaderboard** — {metric}, {data['direction']}\n\n"
                + _table(['Model', 'Status', 'Validation', 'Test', 'Trials'],
                         [(('★ ' if row['is_champion'] else '') + row['model'], row['status'], _number(row['validation_score']),
                           _number(row['test_score']), _number(row['hpo_trials'])) for row in rows])
                + f"\n\nChampion: **{_cell(context.snapshot.champion or 'none')}**.")
    if selection and selection.get('reason'):
        markdown += f" Automatic selection (job #{completed.id}): {_cell(selection['reason'], 300)}"
    leader = next((row for row in rows if row['status'] == 'Trained'), None)
    return {'headline': f"Champion {context.snapshot.champion or 'none'}; best validation {metric} {_number(leader['validation_score'] if leader else None)}", 'markdown': markdown, 'data': data}


def _trial_score(trial):
    for key in ('value', 'score', 'f1', 'mse', 'validation_metric', 'metric'):
        if isinstance(trial.get(key), (int, float)) and not isinstance(trial.get(key), bool):
            return key, trial[key]
    for key, value in trial.items():
        if key != 'trial' and isinstance(value, (int, float)) and not isinstance(value, bool):
            return key, value
    return None, None


def hpo_trials(context, model=None, top_n=5):
    completed = _latest_completed(context.jobs)
    trials = [item for item in ((completed.metrics_json or {}).get('hpo_trials') or []) if isinstance(item, dict)]
    per_model, unlabelled = {}, False
    for trial in trials:
        per_model[str(trial.get('model'))] = per_model.get(str(trial.get('model')), 0) + 1
    if model:
        if set(per_model) == {'None'}:
            unlabelled, model = True, None  # older jobs did not record which model a trial belongs to
        else:
            name = resolve_name(model, per_model, kind='model')
            trials = [item for item in trials if str(item.get('model')) == name]
    classification = context.project.problem_type == 'classification'
    scored = [(trial, _trial_score(trial)) for trial in trials]
    scored = [(trial, key, value) for trial, (key, value) in scored if value is not None]
    scored.sort(key=lambda item: -item[2] if classification else item[2])
    best = [{'trial': trial.get('trial'), 'model': trial.get('model'), 'score': value, 'score_key': key, 'params': trial.get('params')}
            for trial, key, value in scored[:top_n]]
    data = {'job_id': completed.id, 'trials_per_model': per_model, 'total_trials': len(trials), 'best_trials': best,
            'direction': 'higher is better' if classification else 'lower is better'}
    markdown = (f"**Hyperparameter search** (job #{completed.id}) — {len(trials)} trial(s)"
                + (f" for {_cell(model)}" if model else '') + '\n\n'
                + _table(['Trial', 'Model', 'Validation score', 'Parameters'],
                         [(item['trial'], item['model'], _number(item['score']),
                           ', '.join(f'{key}={_number(value)}' for key, value in list((item['params'] or {}).items())[:4])) for item in best]))
    if set(per_model) == {'None'}:
        data['note'] = 'This job did not record which model each trial belongs to.'
        markdown = markdown.replace('| None |', '| — |')
        markdown += '\n\n_This older job did not record which model each trial belongs to' + (', so the trials are not filtered by model._' if unlabelled else '._')
    label = f" ({best[0]['model']})" if best and best[0]['model'] else ''
    return {'headline': f"{len(trials)} trials; best {_number(best[0]['score'])}{label}" if best else f'{len(trials)} trials recorded', 'markdown': markdown, 'data': data}


def training_status(context):
    jobs = []
    for job in context.jobs[:3]:
        metrics = job.metrics_json or {}
        jobs.append({'job_id': job.id, 'status': job.status, 'imputation': job.imputation_method,
                     'started_at': job.started_at.isoformat() if job.started_at else None,
                     'completed_at': job.completed_at.isoformat() if job.completed_at else None,
                     'error': metrics.get('error'), 'model_selection': metrics.get('model_selection'),
                     'events': (metrics.get('execution_log') or [])[-6:]})
    latest = jobs[0]
    markdown = f"**Latest training job #{latest['job_id']}** — status **{latest['status']}**, {latest['imputation']} imputation.\n"
    if latest['error']:
        markdown += f"\nError: {_cell(latest['error'], 400)}\n"
    selection = latest['model_selection'] or {}
    if selection.get('reason'):
        markdown += f"\nSelection: {_cell(selection['reason'], 400)}\n"
    if len(jobs) > 1:
        markdown += '\n' + _table(['Job', 'Status', 'Imputation', 'Completed'], [(f"#{job['job_id']}", job['status'], job['imputation'], job['completed_at'] or '—') for job in jobs])
    return {'headline': f"Job #{latest['job_id']} is {latest['status']}", 'markdown': markdown, 'data': {'jobs': jobs, 'project_status': context.snapshot.status}}


def feature_importance(context, top_n=8):
    ranked = [item for item in (context.card.shap_global_json or []) if isinstance(item, dict)]
    ranked.sort(key=lambda item: -abs(item.get('shap') or 0))
    total = sum(abs(item.get('shap') or 0) for item in ranked) or 1
    top = [{'feature': item.get('feature'), 'importance': round(float(item.get('shap') or 0), 6),
            'share_pct': round(abs(item.get('shap') or 0) / total * 100, 1)} for item in ranked[:top_n]]
    method = ranked[0].get('type') if ranked else None
    data = {'model': context.snapshot.champion, 'method': method, 'features': top, 'total_features': len(ranked)}
    markdown = (f"**What drives `{_cell(context.project.target_variable)}`** — {_cell(context.snapshot.champion or 'champion')} ({_cell(method or 'importance')})\n\n"
                + _table(['Feature', 'Importance', 'Share'], [(item['feature'], _number(item['importance']), f"{item['share_pct']}%") for item in top]))
    return {'headline': 'Top drivers: ' + ', '.join(str(item['feature']) for item in top[:3]), 'markdown': markdown, 'data': data}


def explain_prediction(context, row_index):
    if context.snapshot.rows and row_index >= context.snapshot.rows:
        raise ToolError(f'Row {row_index} is outside the dataset (0 to {context.snapshot.rows - 1}).')
    try:
        result = run_operation('explain', {'row_index': row_index, 'target': context.project.target_variable, 'problem_type': context.project.problem_type},
                               {'model.pkl': context.storage.download_file(context.card.model_path),
                                'dataset.csv': context.storage.download_file(context.project.dataset_path)})
    except ValueError as error:
        raise ToolError(str(error)[:300])
    except SandboxError as error:
        raise ToolError(f'The isolated compute sandbox could not run this explanation: {str(error)[:200]}')
    drivers = result.get('drivers') or []
    data = {'row_index': row_index, 'model': context.snapshot.champion, 'prediction': result.get('prediction'),
            'probability': result.get('probability'), 'method': result.get('explanation_method'), 'drivers': drivers}
    markdown = (f"**Row {row_index}** — {_cell(context.snapshot.champion)} predicts **{_cell(result.get('prediction'))}**"
                + (f" (confidence {result['probability']:.1%})" if isinstance(result.get('probability'), float) else '') + '.\n\n'
                + (_table(['Feature', 'Transformed value', 'Impact'], [(item.get('feature'), item.get('value'), item.get('impact')) for item in drivers])
                   if drivers else f"_{_cell(result.get('explanation_method') or 'No local drivers available')}_"))
    return {'headline': f"Row {row_index} → {result.get('prediction')}", 'markdown': markdown, 'data': data}


def drift_report(context):
    report = context.monitoring or {}
    features = sorted((item for item in report.get('features') or [] if isinstance(item, dict)), key=lambda item: -(item.get('psi') or 0))
    drifted = [item for item in features if (item.get('psi') or 0) > 0.2]
    data = {'max_psi': report.get('driftPsi'), 'status': report.get('driftStatus'), 'rows_compared': report.get('rows'),
            'drifted_features': drifted[:15], 'top_features': features[:8], 'threshold': 0.2}
    markdown = (f"**Drift check** — status **{_cell(report.get('driftStatus'))}**, maximum PSI {_number(report.get('driftPsi'))} "
                f"over {_number(report.get('rows'))} rows (alert threshold 0.20).\n\n"
                + _table(['Feature', 'PSI', 'Drifted'], [(item.get('feature'), _number(item.get('psi')), 'yes' if (item.get('psi') or 0) > 0.2 else 'no') for item in features[:8]]))
    return {'headline': f"{report.get('driftStatus')}: max PSI {_number(report.get('driftPsi'))}, {len(drifted)} drifted feature(s)", 'markdown': markdown, 'data': data}


ID_NAME = re.compile(r'(^|[_\s.-])(id|uuid|guid|key|index)$', re.I)


def _skewed(distribution):
    """Rough skew test on the profile's 8-bin histogram: mass piled into one end bin, a thin tail at the other."""
    counts = [item.get('count', 0) for item in distribution or []]
    total = sum(counts)
    if len(counts) < 4 or not total:
        return False
    first, last = counts[0] / total, counts[-1] / total
    return (first >= .45 and last <= .05) or (last >= .45 and first <= .05)


def recommend_plan(context):
    """Per-feature preprocessing recommendations from the dataset profile; only changes from the current plan."""
    features = {str(item.get('name')): item for item in _features(context)}
    distributions = context.profile.get('distributions') or {}
    rows = max(1, context.snapshot.rows)
    changes = []
    for decision in _decisions(context):
        meta = features.get(decision.feature_name)
        if not meta:
            continue
        name, kind = decision.feature_name, meta.get('semantic_type') or ('numerical' if any(word in str(meta.get('type')) for word in ('int', 'float')) else 'categorical')
        missing, unique = meta.get('missing') or 0, meta.get('unique') or 0
        if missing >= 95:
            choice, why = 'Drop Feature', f'{_number(missing, 1)}% of values are missing'
        elif unique <= 1:
            choice, why = 'Drop Feature', 'it has a single value, so it carries no signal'
        elif kind == 'categorical' and rows >= 30 and unique / rows > .9:
            choice, why = 'Drop Feature', 'almost every row has its own value, so it behaves like an identifier'
        elif ID_NAME.search(name) and unique / rows > .9:
            choice, why = 'Drop Feature', 'its name and unique values mark it as an identifier'
        elif kind == 'text':
            choice, why = 'TF-IDF Vectorization', 'it is free text; TF-IDF turns words into numeric features'
        elif kind == 'numerical' and unique > 10 and _skewed(distributions.get(name)):
            choice, why = 'Power Transform', 'its distribution is heavily skewed; a Yeo-Johnson power transform evens it out'
        elif kind == 'numerical':
            choice, why = 'Standard Scaling', ('missing values are filled by the imputation chosen during training, then scaled' if missing else 'scaling keeps linear models and the optimiser well conditioned')
        elif kind == 'datetime':
            choice, why = 'Drop Feature', 'raw timestamps are not used directly by the models'
        else:
            choice, why = 'One-Hot Encoding', f'categorical with {unique} values'
        current = _active(decision)
        if choice != current:
            changes.append({'feature': name, 'from': current, 'transformation': choice, 'reason': why})
    return changes


def recommend_preprocessing(context):
    changes = recommend_plan(context)
    drops = [item for item in changes if item['transformation'] == 'Drop Feature']
    data = {'changes': changes, 'drop_count': len(drops), 'unchanged': len(_decisions(context)) - len(changes)}
    if not changes:
        return {'headline': 'The current preprocessing plan already fits the data', 'markdown': 'No changes recommended: every feature already has a suitable transformation.', 'data': data}
    markdown = (f"**Recommended preprocessing** — {len(changes)} change(s)\n\n"
                + _table(['Feature', 'Now', 'Recommended', 'Why'], [(item['feature'], item['from'], item['transformation'], item['reason']) for item in changes[:20]]))
    return {'headline': f"{len(changes)} change(s) recommended" + (f", {len(drops)} column(s) to drop" if drops else ''), 'markdown': markdown, 'data': data}


def model_family(context):
    from services.model_search import family
    lineup = family(context.project.problem_type)
    completed = _latest_completed(context.jobs)
    used = ((completed.metrics_json or {}).get('model_family') or {}) if completed else {}
    traits = used.get('traits') or {}
    adapted = []
    if traits.get('imbalanced'):
        adapted.append('the target was imbalanced, so class weighting was part of the search')
    if traits.get('target_outliers'):
        adapted.append('the target had outliers, so robust losses were part of the search')
    data = {'task': context.project.problem_type, 'models': lineup, 'last_trained': used.get('models'), 'last_traits': traits or None}
    markdown = (f"**{context.project.problem_type.title()} model family** — {len(lineup)} models chosen for this task\n\n"
                + _table(['Model', 'Type', 'Why it is in the lineup'], [(item['name'], item['summary'], item['strength']) for item in lineup]))
    if used.get('models'):
        markdown += f"\n\nLast training (job #{completed.id}) ran: {', '.join(used['models'])}" + (f"; {'; '.join(adapted)}." if adapted else '.')
    return {'headline': f"{len(lineup)} {context.project.problem_type} models: " + ', '.join(item['name'] for item in lineup),
            'markdown': markdown, 'data': data}


def project_timeline(context, limit=10):
    events = (context.db.query(TimelineEvent).filter_by(project_id=context.project.id)
              .order_by(TimelineEvent.timestamp.desc(), TimelineEvent.id.desc()).limit(limit).all())
    rows = [{'timestamp': event.timestamp.isoformat(timespec='seconds') if event.timestamp else None, 'title': event.title,
             'description': event.description, 'type': event.event_type} for event in events]
    markdown = '**Recent project activity**\n\n' + '\n'.join(f"- `{row['timestamp']}` **{_cell(row['title'])}** — {_cell(row['description'], 200)}" for row in rows)
    return {'headline': f"{len(rows)} recent event(s); latest: {rows[0]['title']}" if rows else 'No events recorded', 'markdown': markdown, 'data': {'events': rows}}


# --------------------------------------------------------------------------
# Action proposals (never executed by the agent)
# --------------------------------------------------------------------------
def _proposal(kind, title, detail, params):
    return {'type': kind, 'title': title, 'detail': detail, 'params': params}


def propose_training(context, imputation_method='Median', models=None):
    method = resolve_name(imputation_method, IMPUTATION_METHODS, kind='imputation method')
    lineup = _lineup(context, models)
    retrain = bool(context.snapshot.trained_models)
    proposal = _proposal('train', ('Retrain' if retrain else 'Train') + f' models with {method} imputation',
                         f'Trains {_lineup_text(context, lineup)} with Optuna search in the sandbox. '
                         + ('Existing results are replaced when it completes.' if retrain else 'This usually takes a few minutes.'),
                         {'imputation_method': method, **({'models': lineup} if models else {})})
    return {'headline': f'Proposed: {proposal["title"]}', 'markdown': f"I prepared a training run of {_lineup_text(context, lineup)} with **{method}** imputation. Confirm it below to start.",
            'data': {'proposal': proposal, 'requires_user_confirmation': True}, 'proposal': proposal}


def propose_transformation(context, feature, transformation):
    decisions = _decisions(context)
    name = resolve_name(feature, [item.feature_name for item in decisions], kind='predictor column')
    choice = resolve_name(transformation, sorted(CHOICES), kind='transformation')
    current = _active(next(item for item in decisions if item.feature_name == name))
    if current == choice:
        raise ToolError(f"'{name}' already uses {choice}.")
    proposal = _proposal('transform', f'Apply {choice} to {name}',
                         f'Currently {current}. Changing a transformation clears trained models, so the project must be retrained.',
                         {'feature_name': name, 'transformation': choice})
    return {'headline': f'Proposed: {proposal["title"]}', 'markdown': f"I prepared a change of `{_cell(name)}` from **{_cell(current)}** to **{choice}**. Confirm it below; trained models will be cleared.",
            'data': {'proposal': proposal, 'requires_user_confirmation': True}, 'proposal': proposal}


def propose_champion(context, model_name, reason=''):
    name = resolve_name(model_name, context.snapshot.trained_models, kind='trained model')
    if name == context.snapshot.champion:
        raise ToolError(f'{name} is already the champion.')
    proposal = _proposal('champion', f'Make {name} the champion',
                         f'Replaces {context.snapshot.champion or "the current model"} for predictions and explanations.',
                         {'model_name': name, 'reason': reason.strip()[:500] or 'Selected through the project agent.'})
    return {'headline': f'Proposed: {proposal["title"]}', 'markdown': f"I prepared a switch of the champion to **{_cell(name)}**. Confirm it below to apply.",
            'data': {'proposal': proposal, 'requires_user_confirmation': True}, 'proposal': proposal}


# --------------------------------------------------------------------------
# Registry
# --------------------------------------------------------------------------
@dataclass(frozen=True)
class ToolSpec:
    name: str
    category: str
    title: str
    description: str
    handler: Callable
    args: type = NoArgs
    requires: Callable = lambda snapshot: None
    keywords: tuple = ()
    kind: str = 'read'  # read | sandbox | proposal | action (changes the project; autonomous runs only)


def _needs_profile(snapshot):
    return None if snapshot.has_profile else 'The dataset profile is not available for this project.'


def _needs_models(snapshot):
    if snapshot.trained_models:
        return None
    return 'Training is still in progress.' if snapshot.training_active else 'No model has been trained yet.'


def _needs_champion(snapshot):
    return None if snapshot.champion else _needs_models(snapshot) or 'No champion model is selected.'


def _idle(snapshot):
    return 'A training job is in progress; wait for it to finish.' if snapshot.training_active else None


TOOLS = (
    ToolSpec('dataset_overview', 'dataset', 'Dataset overview',
             'Size, target, problem type, column types and headline quality metrics of the project dataset.',
             dataset_overview, requires=_needs_profile,
             keywords=('dataset', 'overview', 'summary', 'summarize', 'rows', 'how many', 'shape', 'size', 'describe')),
    ToolSpec('column_profile', 'dataset', 'Column profile',
             'Type, missing rate, cardinality, sample distribution and preprocessing of one column.',
             column_profile, args=ColumnArgs, requires=_needs_profile,
             keywords=('column', 'feature', 'distribution', 'histogram', 'values', 'unique')),
    ToolSpec('data_quality_report', 'dataset', 'Data quality report',
             'Missing values per column, empty or constant columns, duplicates, outliers and imbalance warnings.',
             data_quality_report, requires=_needs_profile,
             keywords=('quality', 'missing', 'null', 'nan', 'duplicate', 'outlier', 'issue', 'problem', 'clean', 'ready', 'attention', 'wrong')),
    ToolSpec('correlation_analysis', 'dataset', 'Correlation analysis',
             'Strongest Pearson correlations between numeric columns, including against the target.',
             correlation_analysis, args=TopArgs,
             requires=lambda s: _needs_profile(s) or (None if s.correlated_columns >= 2 else 'The dataset has fewer than two numeric columns to correlate.'),
             keywords=('correlat', 'relationship', 'related', 'multicollinear', 'linear')),
    ToolSpec('class_balance', 'dataset', 'Class balance',
             'Class counts and imbalance ratio of the classification target.',
             class_balance,
             requires=lambda s: _needs_profile(s) or (None if s.problem_type == 'classification' else 'Class balance only applies to classification; this is a regression project.'),
             keywords=('class', 'balance', 'imbalance', 'imbalanced', 'minority', 'majority', 'skewed target', 'label')),
    ToolSpec('preprocessing_decisions', 'preprocessing', 'Preprocessing plan',
             'The transformation applied to each feature, with the recorded reason and any user overrides.',
             preprocessing_decisions, args=DecisionArgs, requires=_needs_profile,
             keywords=('preprocess', 'transformation', 'transform', 'encoding', 'encode', 'scaling', 'scale', 'imput', 'feature engineering', 'tf-idf', 'one-hot')),
    ToolSpec('training_status', 'training', 'Training status',
             'Status, errors, selection rationale and recent events of the latest training jobs.',
             training_status, requires=lambda s: None if s.has_jobs else 'No training job has been started yet.',
             keywords=('training', 'job', 'status', 'progress', 'fail', 'error', 'log', 'finished', 'running', 'queued')),
    ToolSpec('hpo_trials', 'training', 'HPO trials',
             'Best Optuna hyperparameter trials from the latest completed training job, optionally for one model.',
             hpo_trials, args=TrialArgs,
             requires=lambda s: None if s.has_hpo else _needs_models(s) or 'No hyperparameter trials were recorded.',
             keywords=('hpo', 'hyperparameter', 'trial', 'optuna', 'tuning', 'tuned', 'params', 'parameter')),
    ToolSpec('model_leaderboard', 'results', 'Model leaderboard',
             'Validation and test scores of every candidate model, the champion and why it was selected.',
             model_leaderboard, requires=_needs_models,
             keywords=('model', 'champion', 'best', 'leaderboard', 'compare', 'comparison', 'score', 'f1', 'accuracy', 'mse', 'metric',
                       'performance', 'perform', 'selected', 'winner', 'result')),
    ToolSpec('feature_importance', 'explainability', 'Feature importance',
             'Global importance ranking of features for the champion model.',
             feature_importance, args=TopArgs,
             requires=lambda s: None if s.has_importance else _needs_champion(s) or 'Feature importance has not been computed for the champion.',
             keywords=('importan', 'influence', 'driver', 'drive', 'shap', 'matter', 'impact', 'contribut', 'top feature', 'explain')),
    ToolSpec('explain_prediction', 'explainability', 'Explain a prediction',
             'Runs the champion on one dataset row in the sandbox and returns the prediction with local SHAP drivers.',
             explain_prediction, args=RowArgs, requires=_needs_champion, kind='sandbox',
             keywords=('row', 'prediction', 'predict', 'local', 'individual', 'record', 'sample', 'customer')),
    ToolSpec('drift_report', 'monitoring', 'Drift report',
             'Population Stability Index per feature from the latest monitoring comparison.',
             drift_report, requires=lambda s: None if s.has_monitoring else 'No monitoring dataset has been compared yet. Upload one on the Monitoring & Drift page.',
             keywords=('drift', 'psi', 'monitor', 'production', 'shift', 'stability', 'degrad')),
    ToolSpec('project_timeline', 'results', 'Project timeline',
             'Most recent audited project events.',
             project_timeline, args=TimelineArgs,
             keywords=('timeline', 'history', 'happened', 'audit', 'recent', 'activity', 'event', 'when')),
    ToolSpec('recommend_preprocessing', 'preprocessing', 'Recommend preprocessing',
             'Data-driven preprocessing recommendations per feature (drop empty, constant or identifier columns, power-transform skewed numbers, TF-IDF for text, encode and scale the rest), with reasons.',
             recommend_preprocessing, requires=_needs_profile,
             keywords=('recommend', 'suggest', 'feature engineering', 'should i transform', 'drop', 'skew')),
    ToolSpec('model_family', 'training', 'Model family',
             "The five models used for this project's task (classification or regression), why each is in the lineup, and how the last run adapted them to the data.",
             model_family,
             keywords=('which models', 'what models', 'model family', 'lineup', 'candidates', 'algorithms', 'algorithm', 'models will', 'models are', 'models do you')),
    ToolSpec('propose_training', 'action', 'Propose training',
             'Prepare a training run (optionally with an imputation method) for the user to confirm. Use when the user asks to train or retrain.',
             propose_training, args=TrainArgs, requires=lambda s: _idle(s) or _needs_profile(s), kind='proposal'),
    ToolSpec('propose_transformation', 'action', 'Propose a transformation',
             'Prepare a change of one feature\'s preprocessing transformation for the user to confirm.',
             propose_transformation, args=TransformArgs, requires=lambda s: _idle(s) or _needs_profile(s), kind='proposal'),
    ToolSpec('propose_champion', 'action', 'Propose a champion',
             'Prepare a switch of the champion to another trained model for the user to confirm.',
             propose_champion, args=ChampionArgs,
             requires=lambda s: _idle(s) or (None if len(s.trained_models) >= 2 else 'At least two trained models are needed to switch the champion.'),
             kind='proposal'),
)
TOOLS_BY_NAME = {tool.name: tool for tool in TOOLS}


def select_tools(snapshot, tools=None):
    """Split the registry into tools usable for this dataset/result state and blocked ones with the reason."""
    eligible, blocked = [], {}
    for tool in (tools or TOOLS):
        reason = tool.requires(snapshot)
        if reason:
            blocked[tool.name] = reason
        else:
            eligible.append(tool.name)
    return eligible, blocked


def catalog(snapshot, tools=None):
    tools = tools or TOOLS
    eligible, blocked = select_tools(snapshot, tools)
    return [{'name': tool.name, 'title': tool.title, 'category': tool.category, 'category_label': CATEGORY_LABELS[tool.category],
             'description': tool.description.replace('CHANGES THE PROJECT: ', ''), 'kind': tool.kind, 'available': tool.name in eligible,
             'unavailable_reason': blocked.get(tool.name)} for tool in tools]


def execute_tool(context, name, arguments, eligible, registry=None):
    """Run one tool call. Returns a step record; never raises."""
    started = time.monotonic()
    tool = (registry or TOOLS_BY_NAME).get(name)
    step = {'tool': name, 'title': tool.title if tool else name, 'category': tool.category if tool else 'unknown',
            'kind': tool.kind if tool else 'read', 'args': safe_context(arguments if isinstance(arguments, dict) else {}),
            'status': 'ok', 'headline': '', 'markdown': '', 'data': None}
    try:
        if not tool:
            raise ToolError(f"'{str(name)[:60]}' is not a known tool.")
        if name not in eligible:
            raise ToolError(tool.requires(context.snapshot) or 'This tool is not available for the project right now.')
        try:
            arguments = tool.args(**(arguments if isinstance(arguments, dict) else {})).model_dump()
        except ValidationError as error:
            raise ToolError('Invalid arguments: ' + '; '.join(f"{'.'.join(map(str, item['loc']))}: {item['msg']}" for item in error.errors()[:3]))
        result = tool.handler(context, **arguments)
        step['args'] = safe_context(result.get('args') or {key: value for key, value in arguments.items() if value is not None})
        step['headline'] = _scrub(result['headline'])[:200]
        step['markdown'] = _scrub(result['markdown'])[:6000]
        step['data'] = _scrub(safe_context(result['data']))
        if result.get('proposal'):
            step['proposal'] = safe_context(result['proposal'])
    except ToolError as error:
        step.update(status='error', headline=redact(str(error))[:300])
    except Exception as error:  # A broken record must not take the whole answer down.
        print(f'Agent tool {name} failed: {type(error).__name__}')
        step.update(status='error', headline='The tool failed unexpectedly while reading project records.')
    step['duration_ms'] = int((time.monotonic() - started) * 1000)
    return step
