import React, { useState } from 'react';
import { useNavigate, Link } from 'react-router-dom';
import { useProjectStore } from '../store/useProjectStore';
import { AlertCircle, ArrowLeft, ArrowRight, Check, FileSpreadsheet, LoaderCircle, Upload, X } from 'lucide-react';

const STAGES = ['Uploading to private quarantine', 'Validating in the isolated sandbox', 'Profiling the dataset', 'Handing the project to the agent'];
const GOAL_EXAMPLES = [
  'Predict which customers will churn next month so we can contact them first.',
  'Estimate the sale price of a house from its size, location and age.',
  'Flag loan applications that are likely to default.',
];

/** Reads the header row of a CSV locally so the target can be chosen from the real columns. */
async function readColumns(file) {
  const head = await file.slice(0, 64 * 1024).text();
  const line = head.split(/\r?\n/)[0] || '';
  const columns = [];
  let current = '', quoted = false;
  for (const char of line) {
    if (char === '"') quoted = !quoted;
    else if (char === ',' && !quoted) { columns.push(current.trim()); current = ''; }
    else current += char;
  }
  columns.push(current.trim());
  return columns.filter(Boolean).slice(0, 500);
}

export default function CreateProjectPage() {
  const navigate = useNavigate();
  const createProject = useProjectStore((state) => state.createProject);

  const [name, setName] = useState('');
  const [file, setFile] = useState(null);
  const [columns, setColumns] = useState([]);
  const [target, setTarget] = useState('');
  const [goal, setGoal] = useState('');
  const [problemType, setProblemType] = useState('auto');
  const [stage, setStage] = useState(-1);
  const [error, setError] = useState('');
  const [dragging, setDragging] = useState(false);
  const busy = stage >= 0;

  const choose = async (selected) => {
    setError('');
    if (!selected) return;
    if (!selected.name.toLowerCase().endsWith('.csv')) { setError('Choose a CSV file.'); return; }
    if (selected.size === 0 || selected.size > 50 * 1024 * 1024) { setError('The file must be between 1 byte and 50 MB.'); return; }
    setFile(selected);
    const found = await readColumns(selected).catch(() => []);
    setColumns(found);
    if (!name) setName(selected.name.replace(/\.csv$/i, '').replace(/[_-]+/g, ' ').replace(/\b\w/g, letter => letter.toUpperCase()));
    setTarget(current => (found.includes(current) ? current : found[found.length - 1] || ''));
  };

  const submit = async (event) => {
    event.preventDefault();
    if (!file || !target || busy) return;
    setError('');
    setStage(0);
    // The upload request covers quarantine, validation and profiling; advance the visible stage while it runs.
    const timers = [1, 2].map((next, index) => setTimeout(() => setStage(current => (current >= 0 && current < next ? next : current)), 1800 * (index + 1)));
    try {
      await createProject(name, target, goal, file, problemType);
      setStage(3);
      setTimeout(() => navigate('/assistant'), 600);
    } catch (err) {
      setError(err.response?.data?.detail || err.message);
      setStage(-1);
    } finally {
      timers.forEach(clearTimeout);
    }
  };

  return (
    <div className="max-w-5xl mx-auto">
      <Link to="/" className="inline-flex items-center gap-2 font-mono text-[12px] text-[var(--muted)] hover:text-[var(--ink)]">
        <ArrowLeft className="w-3.5 h-3.5" />Projects
      </Link>
      <div className="mt-4 grid gap-8 lg:grid-cols-[1fr_300px]">
        <div>
          <span className="eyebrow">New project</span>
          <h1 className="display-md mt-2">Give the agent<br />a dataset and a goal</h1>
          <p className="mt-4 max-w-xl text-[var(--ink-secondary)]">
            After the upload passes quarantine and validation, the agent prepares the features, trains models for your task, keeps the best combination and registers it for download.
          </p>
        </div>
        <ol className="self-end border-t border-[var(--grid-line)]">
          {STAGES.map((label, index) => {
            const state = stage > index ? 'done' : stage === index ? 'active' : 'idle';
            return (
              <li key={label} className="flex items-center gap-3 py-2.5 border-b border-[var(--grid-line)] font-mono text-[12px]">
                <span className={`w-5 h-5 rounded-full flex items-center justify-center border ${state === 'done' ? 'bg-[var(--accent)] border-transparent text-[var(--accent-ink)]' : state === 'active' ? 'border-[var(--accent)] text-[var(--accent)]' : 'border-[var(--border-hover)] text-[var(--muted)]'}`}>
                  {state === 'done' ? <Check className="w-3 h-3" /> : state === 'active' ? <LoaderCircle className="w-3 h-3 animate-spin" /> : index + 1}
                </span>
                <span className={state === 'idle' ? 'text-[var(--muted)]' : 'text-[var(--ink)]'}>{label}</span>
              </li>
            );
          })}
        </ol>
      </div>

      <form onSubmit={submit} className="mt-10 border border-[var(--grid-line)] rounded-2xl bg-[var(--surface)] divide-y divide-[var(--grid-line)]">
        {error && (
          <div role="alert" className="px-6 py-4 flex items-start gap-2.5 text-sm text-[var(--danger)]">
            <AlertCircle className="w-4 h-4 mt-0.5 shrink-0" /><span>{error}</span>
          </div>
        )}

        <section className="grid md:grid-cols-[220px_1fr] gap-4 p-6">
          <div>
            <h2 className="font-display text-lg font-medium">Dataset</h2>
            <p className="text-xs text-[var(--muted)] mt-1">CSV, up to 50 MB. It stays in private storage.</p>
          </div>
          {!file ? (
            <label
              onDragOver={(event) => { event.preventDefault(); setDragging(true); }}
              onDragLeave={() => setDragging(false)}
              onDrop={(event) => { event.preventDefault(); setDragging(false); choose(event.dataTransfer.files[0]); }}
              className={`flex flex-col items-center justify-center gap-3 rounded-xl border border-dashed px-6 py-10 text-center cursor-pointer transition-colors ${dragging ? 'border-[var(--accent)] bg-[var(--accent-soft)]' : 'border-[var(--border-hover)] hover:border-[var(--ink)]'}`}
            >
              <input type="file" accept=".csv" className="sr-only" id="dataset-upload" onChange={(event) => choose(event.target.files[0])} />
              <Upload className="w-6 h-6 text-[var(--muted)]" />
              <span className="text-sm text-[var(--ink)]">Drop a CSV here or <span className="underline underline-offset-4">browse</span></span>
            </label>
          ) : (
            <div className="flex items-center gap-3 rounded-xl border border-[var(--border-hover)] px-4 py-3">
              <FileSpreadsheet className="w-5 h-5 text-[var(--accent)] shrink-0" />
              <div className="min-w-0 flex-1">
                <p className="text-sm font-medium text-[var(--ink)] truncate">{file.name}</p>
                <p className="font-mono text-[11px] text-[var(--muted)]">{(file.size / (1024 * 1024)).toFixed(2)} MB · {columns.length} columns</p>
              </div>
              {!busy && (
                <button type="button" className="agent-icon-btn" aria-label="Remove file" onClick={() => { setFile(null); setColumns([]); setTarget(''); }}>
                  <X className="w-4 h-4" />
                </button>
              )}
            </div>
          )}
        </section>

        <section className="grid md:grid-cols-[220px_1fr] gap-4 p-6">
          <div>
            <h2 className="font-display text-lg font-medium">Project</h2>
            <p className="text-xs text-[var(--muted)] mt-1">A name, and the column to predict.</p>
          </div>
          <div className="grid sm:grid-cols-2 gap-4">
            <label className="space-y-1.5">
              <span className="text-xs font-medium text-[var(--ink-secondary)]">Project name</span>
              <input id="project-name" value={name} onChange={(event) => setName(event.target.value)} required maxLength={120}
                className="w-full px-3.5 py-2.5 text-sm" placeholder="Customer churn" disabled={busy} />
            </label>
            <label className="space-y-1.5">
              <span className="text-xs font-medium text-[var(--ink-secondary)]">Column to predict</span>
              {columns.length ? (
                <select id="target-variable" value={target} onChange={(event) => setTarget(event.target.value)} required className="w-full px-3 py-2.5 text-sm font-mono" disabled={busy}>
                  {columns.map(column => <option key={column} value={column}>{column}</option>)}
                </select>
              ) : (
                <input id="target-variable" value={target} onChange={(event) => setTarget(event.target.value)} required
                  className="w-full px-3.5 py-2.5 text-sm font-mono" placeholder={file ? 'Type the column name' : 'Choose a dataset first'} disabled={busy || !file} />
              )}
            </label>
          </div>
        </section>

        <section className="grid md:grid-cols-[220px_1fr] gap-4 p-6">
          <div>
            <h2 className="font-display text-lg font-medium">Goal</h2>
            <p className="text-xs text-[var(--muted)] mt-1">What the model is for. The agent uses this to guide its run.</p>
          </div>
          <div className="space-y-2">
            <textarea id="project-goal" value={goal} onChange={(event) => setGoal(event.target.value)} rows={3} maxLength={1500} disabled={busy}
              className="w-full px-3.5 py-2.5 text-sm leading-relaxed" placeholder="e.g. Predict which customers will churn next month so we can contact them first." />
            <div className="flex flex-wrap gap-2">
              {GOAL_EXAMPLES.map(example => (
                <button key={example} type="button" className="agent-chip whitespace-normal text-left" disabled={busy} onClick={() => setGoal(example)}>{example}</button>
              ))}
            </div>
            <details className="pt-2">
              <summary className="cursor-pointer font-mono text-[12px] text-[var(--muted)]">Advanced</summary>
              <label className="mt-3 block space-y-1.5 max-w-sm">
                <span className="text-xs font-medium text-[var(--ink-secondary)]">Problem type</span>
                <select aria-label="Problem type" value={problemType} onChange={(event) => setProblemType(event.target.value)} className="w-full px-3 py-2.5 text-sm" disabled={busy}>
                  <option value="auto">Detect from the target column</option>
                  <option value="classification">Classification (categories)</option>
                  <option value="regression">Regression (numbers)</option>
                </select>
              </label>
            </details>
          </div>
        </section>

        <div className="flex flex-wrap items-center justify-between gap-4 p-6">
          <p className="font-mono text-[12px] text-[var(--muted)] max-w-md">The agent runs on its own. You can follow every step live and stop it at any time.</p>
          <button type="submit" id="project-submit" disabled={!file || !target || !name.trim() || busy} className="btn-taste-primary h-11 px-6 text-sm">
            {busy ? <><LoaderCircle className="w-4 h-4 animate-spin" />Working…</> : <>Create project and start the agent<ArrowRight className="w-4 h-4" /></>}
          </button>
        </div>
      </form>
    </div>
  );
}
