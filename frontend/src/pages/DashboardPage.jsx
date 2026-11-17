import React, { useEffect, useState } from 'react';
import { useNavigate, Link } from 'react-router-dom';
import { useProjectStore } from '../store/useProjectStore';
import api, { downloadFile, errorMessage } from '../api';
import { ArrowRight, Download, LoaderCircle } from 'lucide-react';

/*
 * Projects home, after north.cloud: a large uppercase headline with a right-set second line,
 * a stat row of big numbers in hairline cells, and the projects as ruled rows with diamond markers.
 */

const ACTIVE = new Set(['queued', 'running', 'waiting_approval']);

function formatMetric(project) {
  const value = project.problemType === 'regression' ? project.bestMse : project.bestF1;
  if (value == null) return null;
  const label = project.problemType === 'regression' ? 'MSE' : 'F1';
  return `${label} ${Math.abs(value) >= 1000 ? Math.round(value).toLocaleString() : Number(value).toFixed(3)}`;
}

function agentLabel(run) {
  if (!run) return null;
  if (run.status === 'waiting_approval') return 'Needs your approval';
  if (ACTIVE.has(run.status)) return 'Working';
  return { completed: 'Finished', failed: 'Could not finish', cancelled: 'Stopped' }[run.status] || run.status;
}

export default function DashboardPage() {
  const navigate = useNavigate();
  const { projects, setActiveProjectId, currentUser } = useProjectStore();
  const [runs, setRuns] = useState({});
  const [downloading, setDownloading] = useState('');
  const [error, setError] = useState('');

  // Latest agent run per project, refreshed while any run is still working.
  useEffect(() => {
    if (!projects.length) return undefined;
    let stopped = false;
    const load = async () => {
      const entries = await Promise.all(projects.map(project => api.get(`/projects/${project.id}/agent/runs`)
        .then(({ data }) => [project.id, data.runs[0] || null]).catch(() => [project.id, null])));
      if (!stopped) setRuns(Object.fromEntries(entries));
      return entries.some(([, run]) => run && ACTIVE.has(run.status));
    };
    let timer;
    const tick = async () => { if (await load() && !stopped) timer = setTimeout(tick, 4000); };
    tick();
    return () => { stopped = true; clearTimeout(timer); };
  }, [projects.length]); // eslint-disable-line react-hooks/exhaustive-deps

  const open = (project, path) => { setActiveProjectId(project.id); navigate(path); };
  const download = async (project) => {
    setDownloading(project.id); setError('');
    try { await downloadFile(`/projects/${project.id}/download-model`, `${project.name.replace(/\W+/g, '_')}_${project.bestModel.replace(/\W+/g, '_')}.pkl`); }
    catch (err) { setError(errorMessage(err)); }
    finally { setDownloading(''); }
  };

  const trained = projects.filter(project => project.modelPath).length;
  const working = Object.values(runs).filter(run => run && ACTIVE.has(run.status)).length;
  const name = currentUser?.fullName || currentUser?.username;

  return (
    <div>
      <section className="pb-10">
        <p className="np-label">{name ? `Signed in as ${name}` : 'Projects'}</p>
        <h1 className="display-xl mt-5 !text-[clamp(3rem,7vw,7rem)]">Your<br />projects</h1>
        <div className="mt-6 grid gap-8 md:grid-cols-[auto_1fr] md:items-end">
          <div className="max-w-sm">
            <p className="font-mono text-[13px] leading-relaxed text-[var(--ink-secondary)]">Open a project, ask the agent about it, or download its model. A new project starts the agent automatically.</p>
            <Link to="/create-project" className="np-pill np-pill--solid mt-5 !h-11 !px-5">+ New project</Link>
          </div>
          <p className="display-lg text-right text-[var(--muted)]">From CSV<br />to model.</p>
        </div>
      </section>

      <dl className="grid grid-cols-3">
        {[[projects.length, 'projects'], [trained, 'with a trained model'], [working, 'agent runs in progress']].map(([value, label]) => (
          <div key={label} className="bp-cell -ml-px first:ml-0 px-6 py-8">
            <dt className="sr-only">{label}</dt>
            <dd className="np-num text-[clamp(2.6rem,4.5vw,4.5rem)] text-[var(--ink)]">{value}</dd>
            <dd className="np-label mt-3">{label}</dd>
          </div>
        ))}
      </dl>

      {error && <p role="alert" className="mt-6 text-sm text-[var(--danger)]">{error}</p>}

      {projects.length === 0 ? (
        <div className="mt-16 np-row pl-6 py-12">
          <h2 className="np-title text-[28px]">No projects yet</h2>
          <p className="mt-2 font-mono text-[13px] text-[var(--muted)]">Upload a CSV and describe your goal; the agent takes it from there.</p>
          <Link to="/create-project" className="np-pill np-pill--solid mt-6">+ Create your first project</Link>
        </div>
      ) : (
        <section className="mt-16" aria-labelledby="list-h">
          <div className="flex items-end justify-between mb-6">
            <h2 id="list-h" className="display-md !text-[clamp(1.8rem,3vw,2.6rem)]">All projects</h2>
            <span className="np-label">{projects.length} total</span>
          </div>
          <div className="hidden lg:grid grid-cols-[48px_minmax(0,2.2fr)_minmax(0,1.1fr)_minmax(0,1.2fr)_minmax(0,1fr)_auto] gap-6 pl-6 pb-3 np-label">
            <span>#</span><span>Project</span><span>Task · target</span><span>Champion</span><span>Agent</span><span className="w-[250px]" />
          </div>
          <ol>
            {projects.map((project, index) => {
              const run = runs[project.id];
              const metric = formatMetric(project);
              const live = run && ACTIVE.has(run.status);
              return (
                <li key={project.id} className="np-row group grid lg:grid-cols-[48px_minmax(0,2.2fr)_minmax(0,1.1fr)_minmax(0,1.2fr)_minmax(0,1fr)_auto] gap-x-6 gap-y-3 items-center pl-6 pr-2 py-6 transition-colors hover:bg-[var(--surface-subtle)]">
                  <span className="font-mono text-[12px] text-[var(--muted)]">{String(index + 1).padStart(2, '0')}</span>
                  <button type="button" onClick={() => open(project, '/overview')} className="text-left min-w-0">
                    <span className="np-title block text-[24px] leading-tight text-[var(--ink)] truncate group-hover:text-[#71c3f7] transition-colors">{project.name}</span>
                    {project.description && <span className="mt-1 block font-mono text-[12px] text-[var(--muted)] truncate">{project.description}</span>}
                  </button>
                  <div className="min-w-0 font-mono text-[12.5px]">
                    <p className="text-[var(--ink)] capitalize">{project.problemType || '—'}</p>
                    <p className="text-[var(--muted)] truncate">{project.targetVariable}{project.rowsCount ? ` · ${project.rowsCount.toLocaleString()} rows` : ''}</p>
                  </div>
                  <div className="min-w-0 font-mono text-[12.5px]">
                    <p className="text-[var(--ink)] truncate">{project.modelPath ? project.bestModel : 'Not trained yet'}</p>
                    {metric && project.modelPath && <p className="text-[var(--muted)]">{metric}</p>}
                  </div>
                  <div className="min-w-0 font-mono text-[12.5px]">
                    {run ? (
                      <button type="button" onClick={() => open(project, '/assistant')} className="flex items-center gap-2 text-left text-[var(--ink)] hover:underline underline-offset-4">
                        <span className={`w-1.5 h-1.5 rotate-45 shrink-0 ${live ? 'bg-[#71c3f7] animate-pulse' : run.status === 'completed' ? 'bg-[var(--ink)]' : 'bg-[var(--muted)]'}`} />
                        <span className="truncate">{agentLabel(run)}</span>
                      </button>
                    ) : <p className="text-[var(--muted)]">No runs yet</p>}
                  </div>
                  <div className="flex gap-2 lg:w-[250px] lg:justify-end">
                    <button type="button" className="np-pill" onClick={() => open(project, '/overview')}>Open<ArrowRight className="w-3.5 h-3.5" /></button>
                    <button type="button" className="np-pill" onClick={() => open(project, '/assistant?tab=ask')}>Ask</button>
                    <button type="button" className="np-pill !px-3" disabled={!project.modelPath || downloading === project.id || live}
                      aria-label="Download the champion model"
                      title={!project.modelPath ? 'Train a model first' : live ? 'Wait for the agent to finish' : 'Download the champion model (.pkl)'} onClick={() => download(project)}>
                      {downloading === project.id ? <LoaderCircle className="w-3.5 h-3.5 animate-spin" /> : <Download className="w-3.5 h-3.5" />}
                    </button>
                  </div>
                </li>
              );
            })}
          </ol>
        </section>
      )}
    </div>
  );
}
