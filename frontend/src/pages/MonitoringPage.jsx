import React, { useState, useEffect } from 'react';
import { useProjectStore } from '../store/useProjectStore';
import api, { errorMessage } from '../api';
import { ShieldAlert, CheckCircle2, AlertTriangle, UploadCloud, RefreshCw, BarChart2 } from 'lucide-react';

export default function MonitoringPage() {
  const { getActiveProject, triggerTraining } = useProjectStore();
  const project = getActiveProject();
  const [result, setResult] = useState(null);
  const [file, setFile] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    setResult(null);
    setFile(null);
    setError('');
    let alive = true;
    api.get(`/projects/${project.id}/monitor`)
      .then(r => {
        if (alive) setResult(r.data);
      })
      .catch(e => {
        if (alive) setError(errorMessage(e));
      });
    return () => {
      alive = false;
    };
  }, [project.id]);

  const compare = async () => {
    setBusy(true);
    setError('');
    try {
      const form = new FormData();
      form.append('file', file);
      const { data } = await api.post(`/projects/${project.id}/monitor`, form);
      setResult(data);
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      setBusy(false);
    }
  };

  const retrain = async () => {
    setBusy(true);
    try {
      await triggerTraining(project.id);
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-8 pb-12">
      {/* Header */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div>
          <div className="flex items-center gap-3 mb-2">
            <span className="genesis-badge-mint">
              <span className="genesis-beacon"></span>
              Live Drift Detection & PSI Monitor
            </span>
          </div>
          <h1 className="text-3xl font-display font-bold text-white tracking-tight">Model Monitoring & Drift</h1>
          <p className="text-sm text-zinc-400 mt-1">
            Compare production observations against the baseline training distribution via Population Stability Index (PSI).
          </p>
        </div>
      </div>

      {error && (
        <div role="alert" className="p-4 rounded-xl bg-red-500/10 border border-red-500/20 text-red-400 text-sm font-medium">
          {error}
        </div>
      )}

      {/* Upload Monitor Dataset Section */}
      <section className="bg-brand-dark-surface border border-brand-dark-border rounded-2xl p-6 space-y-5 shadow-xl">
        <div className="border-b border-brand-dark-border/40 pb-3">
          <h2 className="text-lg font-display font-bold text-white flex items-center gap-2">
            <UploadCloud className="w-5 h-5 text-brand-primary" />
            Upload Monitoring Dataset
          </h2>
          <p className="text-xs text-zinc-400 mt-1">
            Upload fresh CSV data collected from production to evaluate feature distribution stability and concept drift.
          </p>
        </div>

        <div className="space-y-4">
          <div className="border-2 border-dashed border-brand-dark-border hover:border-brand-primary/50 transition-colors rounded-2xl p-6 text-center bg-brand-dark-bg/40">
            <input
              id="monitoring-file-input"
              aria-label="Monitoring dataset"
              type="file"
              accept=".csv"
              onChange={e => setFile(e.target.files?.[0] || null)}
              className="hidden"
            />
            <label htmlFor="monitoring-file-input" className="cursor-pointer flex flex-col items-center gap-2">
              <UploadCloud className="w-8 h-8 text-brand-primary opacity-80" />
              <span className="text-sm font-semibold text-zinc-200">
                {file ? file.name : 'Click to select or drop production CSV'}
              </span>
              <span className="text-xs font-mono text-zinc-500">
                {file ? `${(file.size / 1024).toFixed(1)} KB selected` : 'Accepts .csv with matching feature schema'}
              </span>
            </label>
          </div>

          <div className="flex items-center gap-3">
            <button
              disabled={!file || busy}
              onClick={compare}
              className="btn-genesis-primary px-6 py-2.5 text-xs font-bold flex items-center gap-2 cursor-pointer disabled:opacity-40"
            >
              <BarChart2 className="w-4 h-4" />
              {busy ? 'Calculating PSI Drift...' : 'Compare Against Baseline'}
            </button>
            {file && (
              <button
                type="button"
                onClick={() => setFile(null)}
                className="text-xs text-zinc-400 hover:text-zinc-200 font-mono underline"
              >
                Clear
              </button>
            )}
          </div>
        </div>
      </section>

      {/* Results View */}
      {result ? (
        <section className="bg-brand-dark-surface border border-brand-dark-border rounded-2xl p-6 space-y-6 shadow-xl">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 border-b border-brand-dark-border/40 pb-4">
            <div>
              <div className="flex items-center gap-2.5">
                {result.driftPsi > 0.2 ? (
                  <AlertTriangle className="w-5 h-5 text-amber-400 animate-pulse" />
                ) : (
                  <CheckCircle2 className="w-5 h-5 text-brand-primary" />
                )}
                <h2 className="text-lg font-display font-bold text-white">{result.driftStatus}</h2>
              </div>
              <p className="text-xs text-zinc-400 mt-1">
                Threshold: 0.20 · {result.rows} records scored against baseline
              </p>
            </div>

            <div className="flex items-center gap-3">
              <div className="bg-brand-dark-bg/80 border border-brand-dark-border px-4 py-2 rounded-xl text-right">
                <span className="text-[10px] font-mono text-zinc-500 block uppercase">Max Feature PSI</span>
                <span className={`text-base font-bold font-mono ${result.driftPsi > 0.2 ? 'text-amber-400' : 'text-brand-primary'}`}>
                  {result.driftPsi.toFixed(4)}
                </span>
              </div>

              {result.driftPsi > 0.2 && (
                <button
                  disabled={busy || project.status === 'Training'}
                  onClick={retrain}
                  className="btn-genesis-primary px-5 py-2.5 text-xs font-bold flex items-center gap-2 cursor-pointer"
                >
                  <RefreshCw className="w-4 h-4" />
                  Retrain Model
                </button>
              )}
            </div>
          </div>

          <div className="overflow-x-auto" role="region" aria-label="Scrollable drift results" tabIndex={0}>
            <table className="w-full min-w-[500px] text-left text-xs">
              <thead className="bg-brand-dark-bg/60 border-b border-brand-dark-border text-zinc-400 font-mono">
                <tr>
                  <th className="py-3 px-4">Feature Name</th>
                  <th className="py-3 px-4">PSI Value</th>
                  <th className="py-3 px-4">Stability Assessment</th>
                  <th className="py-3 px-4">Distribution Health</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-brand-dark-border/30 text-zinc-300 font-mono">
                {result.features.map(f => {
                  const hasDrift = f.psi > 0.2;
                  return (
                    <tr key={f.feature} className="hover:bg-brand-dark-bg/20 transition-colors">
                      <td className="py-3.5 px-4 font-semibold text-zinc-200">{f.feature}</td>
                      <td className="py-3.5 px-4 font-bold text-zinc-100">{f.psi.toFixed(4)}</td>
                      <td className="py-3.5 px-4">
                        <span
                          className={`inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full font-sans font-semibold text-[11px] ${
                            hasDrift
                              ? 'bg-amber-500/10 text-amber-400 border border-amber-500/20'
                              : 'bg-emerald-500/10 text-brand-primary border border-emerald-500/20'
                          }`}
                        >
                          <span className={`w-1.5 h-1.5 rounded-full ${hasDrift ? 'bg-amber-400' : 'bg-brand-primary'}`}></span>
                          {hasDrift ? 'Drift detected' : 'Stable distribution'}
                        </span>
                      </td>
                      <td className="py-3.5 px-4">
                        <div className="w-32 bg-brand-dark-bg/90 h-1.5 rounded-full overflow-hidden border border-brand-dark-border/40">
                          <div
                            className={`h-full ${hasDrift ? 'bg-amber-400' : 'bg-brand-primary'}`}
                            style={{ width: `${Math.min(100, (f.psi / 0.4) * 100)}%` }}
                          />
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>

          <p className="text-xs text-zinc-500 font-mono leading-relaxed pt-2">
            Population Stability Index (PSI) measures shift in feature distributions between the original training set and new production stream. Values &lt; 0.1 indicate no change; 0.1–0.2 indicates moderate shift; &gt; 0.2 indicates significant drift requiring retraining.
          </p>
        </section>
      ) : (
        <div className="bg-brand-dark-surface border border-brand-dark-border rounded-2xl p-8 text-center space-y-3">
          <ShieldAlert className="w-10 h-10 text-zinc-600 mx-auto" />
          <p className="text-zinc-300 font-medium">No active monitoring data loaded.</p>
          <p className="text-xs text-zinc-500 max-w-sm mx-auto">
            Upload a CSV containing the original predictor columns to benchmark feature drift over time.
          </p>
        </div>
      )}
    </div>
  );
}
