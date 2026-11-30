import React, { useCallback, useEffect, useState } from 'react';
import { Bot, Download, LoaderCircle, Plus } from 'lucide-react';
import api, { downloadFile, errorMessage } from '../api';

function score(value) {
  if (value == null) return '—';
  return Math.abs(value) >= 1000 ? Math.round(value).toLocaleString() : Number(value).toFixed(4);
}

/** Immutable model versions: registered by the agent after a verified run, or by the user. */
// Library versions the pickle was trained with. Loading it with different versions (XGBoost in
// particular) can silently change its predictions, so the registry shows them beside the download.
const LIBRARY_ORDER = ['scikit-learn', 'xgboost', 'lightgbm', 'pandas', 'numpy', 'scipy'];

function pipCommand(environment) {
  return 'pip install ' + LIBRARY_ORDER.filter(name => environment[name]).map(name => `${name}==${environment[name]}`).join(' ');
}

function Requirements({ environment }) {
  const [copied, setCopied] = React.useState(false);
  if (!environment) {
    return <p className="text-[11.5px] text-[var(--muted)]">Library versions were not recorded for this version (registered before version tracking). Retrain and register to get them.</p>;
  }
  const command = pipCommand(environment);
  const copy = async () => {
    try { await navigator.clipboard.writeText(command); setCopied(true); setTimeout(() => setCopied(false), 1600); } catch { setCopied(false); }
  };
  return (
    <div className="flex flex-wrap items-center gap-x-3 gap-y-1.5 text-[11.5px] text-[var(--muted)]">
      <span>Load with Python {environment.python}:</span>
      <code className="font-mono text-[var(--ink-secondary)] break-all">{command}</code>
      <button type="button" className="underline underline-offset-4 hover:text-[var(--ink)]" onClick={copy}>{copied ? 'Copied' : 'Copy'}</button>
    </div>
  );
}

export default function RegisteredVersions({ project }) {
  const [versions, setVersions] = useState([]);
  const [busy, setBusy] = useState('');
  const [error, setError] = useState('');

  const load = useCallback(async () => {
    if (!project.id) return;
    try { setVersions((await api.get(`/projects/${project.id}/registry`)).data.versions); }
    catch (err) { setError(errorMessage(err)); }
  }, [project.id]);

  useEffect(() => { load(); }, [load, project.bestModel, project.status]);

  const register = async () => {
    setBusy('register'); setError('');
    try { await api.post(`/projects/${project.id}/registry`, {}); await load(); }
    catch (err) { setError(errorMessage(err)); }
    finally { setBusy(''); }
  };

  const download = async (item) => {
    setBusy(`v${item.version}`); setError('');
    try { await downloadFile(`/projects/${project.id}/registry/${item.version}/download`, `${project.name.replace(/\W+/g, '_')}_v${item.version}_${item.model_name.replace(/\W+/g, '_')}.pkl`); }
    catch (err) { setError(errorMessage(err)); }
    finally { setBusy(''); }
  };

  return (
    <section className="rounded-2xl border border-[var(--grid-line)] bg-[var(--surface)]" aria-labelledby="versions-heading">
      <div className="flex flex-wrap items-end justify-between gap-3 p-5 border-b border-[var(--grid-line)]">
        <div>
          <h2 id="versions-heading" className="font-display text-xl font-medium text-[var(--ink)]">Registered versions</h2>
          <p className="text-xs text-[var(--muted)] mt-1">Each version is a frozen copy of a champion with how it was made. It stays downloadable after later retraining.</p>
        </div>
        <button type="button" className="btn-ghost-pill" onClick={register} disabled={!project.modelPath || project.status === 'Training' || busy === 'register'}
          title={project.modelPath ? 'Register the current champion as a new version' : 'Train a model first'}>
          {busy === 'register' ? <LoaderCircle className="w-3.5 h-3.5 animate-spin" /> : <Plus className="w-3.5 h-3.5" />}Register current champion
        </button>
      </div>
      {error && <p role="alert" className="px-5 pt-4 text-xs text-[var(--danger)]">{error}</p>}
      {versions.length === 0 ? (
        <p className="p-5 text-sm text-[var(--muted)]">No versions yet. The agent registers the champion at the end of a successful build run.</p>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="text-left eyebrow">
                <th className="px-5 py-3 font-normal">Version</th><th className="px-5 py-3 font-normal">Model</th>
                <th className="px-5 py-3 font-normal">Validation</th><th className="px-5 py-3 font-normal">Test</th>
                <th className="px-5 py-3 font-normal">How it was made</th><th className="px-5 py-3 font-normal">Registered</th><th className="px-5 py-3" />
              </tr>
            </thead>
            <tbody>
              {versions.map(item => {
                const dropped = Object.values(item.details.preprocessing || {}).filter(choice => choice === 'Drop Feature').length;
                return (
                  <React.Fragment key={item.version}>
                  <tr className="border-t border-[var(--grid-line)]">
                    <td className="px-5 py-3 font-mono text-[var(--ink)]">v{item.version}</td>
                    <td className="px-5 py-3 text-[var(--ink)] whitespace-nowrap">{item.model_name}</td>
                    <td className="px-5 py-3 font-mono tabular-nums">{score(item.validation_metric)}</td>
                    <td className="px-5 py-3 font-mono tabular-nums">{score(item.test_metric)}</td>
                    <td className="px-5 py-3 text-xs text-[var(--muted)]">
                      {item.details.imputation ? `${item.details.imputation} imputation` : ''}{dropped ? ` · ${dropped} column(s) dropped` : ''}{item.training_job_id ? ` · job #${item.training_job_id}` : ''}
                    </td>
                    <td className="px-5 py-3 text-xs text-[var(--muted)] whitespace-nowrap">
                      {item.registered_by === 'agent' && <Bot className="inline w-3.5 h-3.5 mr-1 -mt-0.5" />}
                      {item.registered_by === 'agent' ? 'Agent' : 'You'} · {item.created_at ? new Date(item.created_at).toLocaleDateString() : ''}
                    </td>
                    <td className="px-5 py-3 text-right">
                      <button type="button" className="btn-ghost-pill" onClick={() => download(item)} disabled={busy === `v${item.version}`}>
                        {busy === `v${item.version}` ? <LoaderCircle className="w-3.5 h-3.5 animate-spin" /> : <Download className="w-3.5 h-3.5" />}.pkl
                      </button>
                    </td>
                  </tr>
                  <tr>
                    <td />
                    <td colSpan={6} className="px-5 pb-3 -mt-1"><Requirements environment={item.details.environment} /></td>
                  </tr>
                  </React.Fragment>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
