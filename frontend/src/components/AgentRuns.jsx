import React, { useCallback, useEffect, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import { ArrowLeft, ArrowUp, Check, ChevronDown, CircleAlert, CircleSlash, LoaderCircle, Minus, Square, Zap } from 'lucide-react';
import api, { errorMessage } from '../api';
import MarkdownContent from './MarkdownContent';

const ACTIVE = new Set(['queued', 'running', 'waiting_approval']);
const STATUS_LABELS = {
  queued: 'Starting', running: 'Working', waiting_approval: 'Needs your approval',
  completed: 'Completed', failed: 'Could not finish', cancelled: 'Stopped',
};
const PLANNER_LABELS = { gemini: 'Gemini planner', local: 'Rule-based planner' };

function goalPresets(project, tools) {
  const usable = new Set(tools.filter(tool => tool.available).map(tool => tool.name));
  const trained = usable.has('model_leaderboard');
  return [
    trained
      ? { title: 'Audit this project', text: 'Audit this project and tell me what needs attention', note: 'Reads data, models and drift. Changes nothing.' }
      : { title: 'Build the best model', text: `Build the best model to predict ${project.targetVariable}`, note: 'Inspects the data, trains four models, verifies the winner.' },
    trained
      ? { title: 'Try to improve the model', text: 'Try to improve the model', note: 'Retrains with a different setup and keeps the better result.' }
      : { title: 'Audit the dataset', text: 'Audit this dataset and tell me what needs attention', note: 'Reads the data profile. Changes nothing.' },
    { title: 'Retrain from scratch', text: 'Retrain the models from scratch', note: 'Replaces the current models when training completes.' },
  ];
}

function formatArgs(args) {
  return Object.entries(args || {})
    .filter(([, value]) => value !== null && value !== '' && (typeof value !== 'object' || Array.isArray(value)))
    .map(([key, value]) => `${key}=${!Array.isArray(value) ? value : value.some(item => item && typeof item === 'object') ? `${value.length} item${value.length === 1 ? '' : 's'}` : value.join(', ')}`).join(' · ');
}

function when(iso) {
  return iso ? new Date(iso).toLocaleString([], { month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' }) : '';
}

function StatusPill({ status }) {
  const tone = status === 'completed' ? 'is-ok' : status === 'failed' ? 'is-error' : ACTIVE.has(status) ? 'is-live' : '';
  return (
    <span className={`run-status ${tone}`}>
      {ACTIVE.has(status) && status !== 'waiting_approval' && <LoaderCircle className="w-3 h-3 animate-spin" />}
      {STATUS_LABELS[status] || status}
    </span>
  );
}

function RunStep({ step, number }) {
  const [open, setOpen] = useState(false);
  const icons = {
    running: <LoaderCircle className="w-3 h-3 animate-spin" />, ok: <Check className="w-3 h-3" />, error: <CircleAlert className="w-3 h-3" />,
    rejected: <CircleSlash className="w-3 h-3" />, skipped: <Minus className="w-3 h-3" />,
  };
  const tone = { ok: 'is-ok', error: 'is-error', rejected: 'is-error', running: 'is-pending' }[step.status] || '';
  const args = formatArgs(step.args);
  const expandable = step.status === 'ok' && step.markdown;
  const text = step.status === 'running' ? (step.note || 'Running…') : step.headline;
  return (
    <>
      {step.thought && <li className="run-thought">{step.thought}</li>}
      <li className="agent-step">
        <span className={`agent-step-icon ${tone}`} aria-hidden="true">{icons[step.status] || number}</span>
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-baseline gap-x-2 gap-y-0.5">
            <span className="text-[13px] font-semibold text-[var(--ink)]">{step.title}</span>
            {args && <span className="font-mono text-[11px] text-[var(--muted)] break-all">{args}</span>}
            {step.kind === 'action' && <span className="agent-tag is-change">changes project</span>}
            {Number.isFinite(step.duration_ms) && step.status !== 'running' && <span className="ml-auto font-mono text-[11px] text-[var(--muted)] tabular-nums">{step.duration_ms >= 1000 ? `${(step.duration_ms / 1000).toFixed(1)} s` : `${step.duration_ms} ms`}</span>}
          </div>
          <p className={`text-xs leading-5 ${step.status === 'error' || step.status === 'rejected' ? 'text-[var(--danger)]' : 'text-[var(--muted)]'}`}>{text}</p>
          {expandable && (
            <button type="button" className="mt-0.5 flex items-center gap-1 text-[11px] text-[var(--muted)] hover:text-[var(--ink)]" aria-expanded={open} onClick={() => setOpen(value => !value)}>
              {open ? 'Hide details' : 'Show details'}<ChevronDown className={`w-3 h-3 transition-transform ${open ? 'rotate-180' : ''}`} />
            </button>
          )}
          {open && <div className="mt-2"><MarkdownContent>{step.markdown}</MarkdownContent></div>}
        </div>
      </li>
    </>
  );
}

export default function AgentRuns({ project, tools, planner, onProjectChanged }) {
  const [runs, setRuns] = useState([]);
  const [run, setRun] = useState(null);
  const [goal, setGoal] = useState('');
  const [mode, setMode] = useState('auto');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const scrollRef = useRef(null);
  const stepCount = run?.steps?.length || 0;
  const active = run && ACTIVE.has(run.status);

  const loadRuns = useCallback(async (projectId, openActive = false) => {
    try {
      const { data } = await api.get(`/projects/${projectId}/agent/runs`);
      setRuns(data.runs);
      const live = data.runs.find(item => ACTIVE.has(item.status));
      if (openActive && live) setRun(live);
    } catch (err) { setError(errorMessage(err)); }
  }, []);

  useEffect(() => {
    setRun(null); setRuns([]); setError('');
    if (project.id) loadRuns(project.id, true);
  }, [project.id, loadRuns]);

  // Follow a run while it is working; it keeps going on the server if this page is closed.
  useEffect(() => {
    if (!run?.id || !ACTIVE.has(run.status)) return undefined;
    let stopped = false;
    const tick = async () => {
      try {
        const { data } = await api.get(`/projects/${project.id}/agent/runs/${run.id}`);
        if (stopped) return;
        setRun(data);
        if (!ACTIVE.has(data.status)) { loadRuns(project.id); onProjectChanged(); }
      } catch (err) { if (!stopped) setError(errorMessage(err)); }
    };
    tick();
    const timer = setInterval(tick, 1500);
    return () => { stopped = true; clearInterval(timer); };
  }, [run?.id, run?.status, project.id, loadRuns, onProjectChanged]);

  useEffect(() => {
    const element = scrollRef.current;
    if (element && active) element.scrollTop = element.scrollHeight;
  }, [stepCount, active, run?.status]);

  const start = async (text) => {
    const value = text.trim();
    if (value.length < 3 || busy) return;
    setBusy(true); setError('');
    try {
      const { data } = await api.post(`/projects/${project.id}/agent/runs`, { goal: value, mode });
      setGoal('');
      setRun({ ...data, steps: [] });
    } catch (err) { setError(errorMessage(err)); loadRuns(project.id, true); }
    finally { setBusy(false); }
  };

  const open = async (id) => {
    setError('');
    try { setRun((await api.get(`/projects/${project.id}/agent/runs/${id}`)).data); }
    catch (err) { setError(errorMessage(err)); }
  };

  const act = async (path, body) => {
    setBusy(true); setError('');
    try { setRun((await api.post(`/projects/${project.id}/agent/runs/${run.id}/${path}`, body)).data); }
    catch (err) { setError(errorMessage(err)); }
    finally { setBusy(false); }
  };

  if (run) {
    const pending = run.status === 'waiting_approval' ? run.pending : null;
    return (
      <>
        <div ref={scrollRef} className="agent-messages" aria-live="polite">
          <div className="flex items-start gap-3">
            <button type="button" className="agent-icon-btn -ml-1.5" aria-label="Back to goals" title="Back to goals" onClick={() => { setRun(null); loadRuns(project.id); }}>
              <ArrowLeft className="w-4 h-4" />
            </button>
            <div className="min-w-0 flex-1">
              <p className="text-[13px] text-[var(--muted)]">Goal</p>
              <h3 className="text-base font-semibold leading-6 text-[var(--ink)] break-words">{run.goal}</h3>
              <div className="mt-1.5 flex flex-wrap items-center gap-2">
                <StatusPill status={run.status} />
                <span className="agent-tag">{run.mode === 'review' ? 'Asks before changes' : 'Autonomous'}</span>
                {run.planner && <span className="agent-tag">{PLANNER_LABELS[run.planner]}</span>}
                <span className="text-[11px] text-[var(--muted)]">{when(run.created_at)}</span>
              </div>
            </div>
          </div>

          {(run.steps || []).length > 0 && (
            <div className="agent-trace">
              <ol className="agent-steps pt-3">
                {run.steps.map((step, index) => <RunStep key={index} step={step} number={index + 1} />)}
              </ol>
            </div>
          )}
          {active && !pending && stepCount === 0 && <p className="flex items-center gap-2 text-sm text-[var(--muted)]"><LoaderCircle className="w-4 h-4 animate-spin" />Reading the project…</p>}

          {pending && (
            <div className="agent-proposal">
              <div className="flex items-start gap-3">
                <span className="agent-proposal-icon"><Zap className="w-4 h-4" /></span>
                <div className="min-w-0 flex-1">
                  <p className="text-[13px] text-[var(--muted)]">The agent wants to make a change</p>
                  <p className="text-sm font-semibold text-[var(--ink)]">{pending.title}{formatArgs(pending.args) && <span className="ml-2 font-mono text-xs font-normal text-[var(--muted)]">{formatArgs(pending.args)}</span>}</p>
                  <p className="mt-0.5 text-xs leading-5 text-[var(--muted)]">{pending.description}</p>
                </div>
              </div>
              <div className="mt-3 flex flex-wrap gap-2">
                <button type="button" className="btn-taste-primary agent-btn" disabled={busy} onClick={() => act('decision', { approve: true })}>Approve</button>
                <button type="button" className="btn-taste-secondary agent-btn" disabled={busy} onClick={() => act('decision', { approve: false })}>Decline and stop</button>
              </div>
            </div>
          )}

          {run.status === 'failed' && run.error && (
            <p className="flex items-start gap-2 text-sm text-[var(--danger)]"><CircleAlert className="mt-0.5 w-4 h-4 shrink-0" />{run.error}</p>
          )}
          {run.report && (
            <article className="run-report">
              <MarkdownContent>{run.report}</MarkdownContent>
              {run.status === 'completed' && (
                <p className="mt-4 flex flex-wrap gap-x-4 gap-y-1 border-t border-[var(--border)] pt-3 text-xs">
                  <Link to="/training" className="underline underline-offset-2 text-[var(--ink)]">Open Training</Link>
                  <Link to="/explainability" className="underline underline-offset-2 text-[var(--ink)]">Open Explainability</Link>
                  <Link to="/timeline" className="underline underline-offset-2 text-[var(--ink)]">See the audit timeline</Link>
                </p>
              )}
            </article>
          )}
          {error && <p className="text-xs text-[var(--danger)]">{error}</p>}
        </div>
        <footer className="flex items-center justify-between gap-3 border-t border-[var(--border)] p-3 sm:p-4">
          <p className="min-w-0 text-xs leading-5 text-[var(--muted)]">
            {active ? 'The run continues on the server if you leave this page.' : 'Every change the agent made is recorded in the project timeline.'}
          </p>
          {active
            ? <button type="button" className="btn-taste-secondary agent-btn shrink-0" disabled={busy || run.cancel_requested} onClick={() => act('cancel')}><Square className="w-3 h-3 fill-current" />Stop</button>
            : <button type="button" className="btn-taste-primary agent-btn shrink-0" onClick={() => { setRun(null); loadRuns(project.id); }}>New goal</button>}
        </footer>
      </>
    );
  }

  return (
    <>
      <div className="agent-messages">
        <div className="mx-auto w-full max-w-2xl py-4">
          <h3 className="text-xl font-semibold tracking-tight text-[var(--ink)]">Give the agent a goal</h3>
          <p className="mt-2 max-w-xl text-sm leading-6 text-[var(--muted)]">
            It inspects {project.name}, decides what to do, carries it out — including training and preprocessing changes — checks the result and writes up what it found.
          </p>
          <div className="mt-5 grid gap-2 sm:grid-cols-3">
            {goalPresets(project, tools).map(preset => (
              <button key={preset.title} type="button" className="agent-suggestion" disabled={busy} onClick={() => start(preset.text)}>
                <span className="block text-sm font-semibold text-[var(--ink)]">{preset.title}</span>
                <span className="mt-1 block text-xs leading-5 text-[var(--muted)]">{preset.note}</span>
              </button>
            ))}
          </div>
          {error && <p className="mt-4 text-xs text-[var(--danger)]">{error}</p>}

          {runs.length > 0 && (
            <section className="mt-8">
              <h4 className="text-[13px] font-semibold text-[var(--muted)]">Earlier runs</h4>
              <ul className="mt-2 divide-y divide-[var(--border)] border-y border-[var(--border)]">
                {runs.map(item => (
                  <li key={item.id}>
                    <button type="button" className="run-row" onClick={() => open(item.id)}>
                      <span className="min-w-0 flex-1 truncate text-sm text-[var(--ink)]">{item.goal}</span>
                      <span className="hidden shrink-0 text-[11px] text-[var(--muted)] sm:inline">{item.step_count} steps · {when(item.created_at)}</span>
                      <StatusPill status={item.status} />
                    </button>
                  </li>
                ))}
              </ul>
            </section>
          )}
        </div>
      </div>
      <footer className="border-t border-[var(--border)] p-3 sm:p-4">
        <div className="mb-3 flex flex-wrap items-center gap-x-4 gap-y-2">
          <div className="run-mode" role="radiogroup" aria-label="How much the agent may do on its own">
            <button type="button" role="radio" aria-checked={mode === 'auto'} onClick={() => setMode('auto')}>Autonomous</button>
            <button type="button" role="radio" aria-checked={mode === 'review'} onClick={() => setMode('review')}>Ask before changes</button>
          </div>
          <p className="text-xs text-[var(--muted)]">
            {mode === 'auto' ? 'The agent trains and changes preprocessing without asking.' : 'The agent pauses for your approval before each change.'}
            {planner && ` ${PLANNER_LABELS[planner]}.`}
          </p>
        </div>
        <form className="agent-composer" onSubmit={(event) => { event.preventDefault(); start(goal); }}>
          <textarea
            rows={1} value={goal} maxLength={2000}
            onChange={(event) => setGoal(event.target.value)}
            onKeyDown={(event) => { if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) { event.preventDefault(); start(goal); } }}
            aria-label="Goal for the agent"
            placeholder="Describe a goal, e.g. “Apply Standard Scaling to age and retrain with KNN imputation”"
          />
          <button type="submit" className="agent-send" aria-label="Start the run" disabled={goal.trim().length < 3 || busy || !project.id}>
            {busy ? <LoaderCircle className="w-4 h-4 animate-spin" /> : <ArrowUp className="w-4 h-4" />}
          </button>
        </form>
      </footer>
    </>
  );
}
