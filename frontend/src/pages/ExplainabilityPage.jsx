import React, { useState, useEffect } from 'react';
import { useProjectStore } from '../store/useProjectStore';
import api, { errorMessage } from '../api';
import { BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer } from 'recharts';
import { Sparkles, Activity, Play, FileText, ArrowRight } from 'lucide-react';

export default function ExplainabilityPage() {
  const project = useProjectStore(state => state.getActiveProject());
  const [row, setRow] = useState('0');
  const [local, setLocal] = useState(null);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);
  const [input, setInput] = useState('');
  const [prediction, setPrediction] = useState(null);

  useEffect(() => {
    setLocal(null);
    setPrediction(null);
    setError('');
    setRow('0');
    if (project?.features) {
      setInput(
        JSON.stringify(
          [
            Object.fromEntries(
              project.features
                .filter(f => f.name !== project.targetVariable)
                .map(f => [
                  f.name,
                  f.type.includes('int') || f.type.includes('float')
                    ? Number.isFinite(Number(f.sample))
                      ? Number(f.sample)
                      : null
                    : f.sample
                ])
            )
          ],
          null,
          2
        )
      );
    }
  }, [project.id, project.features, project.targetVariable]);

  const explainRow = async () => {
    setLoading(true);
    setError('');
    try {
      const { data } = await api.get(`/projects/${project.id}/explain/${row}`);
      setLocal(data);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setLoading(false);
    }
  };

  const predict = async () => {
    setLoading(true);
    setError('');
    try {
      const { data } = await api.post(`/projects/${project.id}/predict`, {
        rows: JSON.parse(input)
      });
      setPrediction(data);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setLoading(false);
    }
  };

  if (!project.modelPath) {
    return (
      <div className="space-y-6 max-w-4xl">
        <div className="flex items-center gap-3">
          <span className="genesis-badge-mint">
            <span className="genesis-beacon"></span>
            Model Explanations
          </span>
        </div>
        <h1 className="text-3xl font-display font-bold text-white tracking-tight">Explainability & Predictions</h1>
        <div className="bg-brand-dark-surface border border-brand-dark-border rounded-2xl p-8 text-center space-y-4">
          <Activity className="w-12 h-12 text-brand-primary mx-auto opacity-70 animate-pulse" />
          <p className="text-zinc-300 text-base">No active model artifact trained yet.</p>
          <p className="text-sm text-zinc-500 max-w-md mx-auto">
            Train a model via the Training Pipeline to inspect global feature importance, calculate SHAP values, and run live real-time inference.
          </p>
        </div>
      </div>
    );
  }

  return (
    <div className="space-y-8 pb-12">
      {/* Header */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div>
          <div className="flex items-center gap-3 mb-2">
            <span className="genesis-badge-mint">
              <span className="genesis-beacon"></span>
              SHAP & Model Interpretability
            </span>
          </div>
          <h1 className="text-3xl font-display font-bold text-white tracking-tight">Explainability & Predictions</h1>
          <p className="text-sm text-zinc-400 mt-1">
            Analyze SHAP feature attribution, investigate individual data decisions, and execute real-time model scoring.
          </p>
        </div>
      </div>

      {error && (
        <div role="alert" className="p-4 rounded-xl bg-red-500/10 border border-red-500/20 text-red-400 text-sm font-medium">
          {error}
        </div>
      )}

      {/* Global Feature Importance */}
      <section className="bg-brand-dark-surface border border-brand-dark-border rounded-2xl p-6 space-y-4 shadow-xl">
        <div className="flex items-center justify-between border-b border-brand-dark-border/40 pb-4">
          <div>
            <h2 className="text-lg font-display font-bold text-white flex items-center gap-2">
              <Sparkles className="w-5 h-5 text-brand-primary" />
              Global Feature Importance
            </h2>
            <p className="text-xs text-zinc-400 mt-0.5">
              {project.shapGlobal?.[0]?.type || 'SHAP feature importance'}. Magnitudes show overall feature influence across the entire dataset.
            </p>
          </div>
          <span className="text-xs font-mono text-zinc-500 hidden sm:inline">Top 12 Features</span>
        </div>

        <div className="overflow-x-auto pt-2" role="region" aria-label="Scrollable feature importance chart" tabIndex={0}>
          <div className="h-80 min-w-[500px]">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={project.shapGlobal?.slice(0, 12) || []} layout="vertical" margin={{ left: 50, right: 30, top: 10, bottom: 10 }}>
                <XAxis type="number" stroke="#607b70" />
                <YAxis type="category" dataKey="feature" width={140} stroke="#829c90" tick={{ fill: '#c1ded3', fontSize: 12 }} />
                <Tooltip
                  contentStyle={{
                    backgroundColor: 'rgba(6, 16, 13, 0.95)',
                    border: '1px solid rgba(139, 92, 246, 0.3)',
                    borderRadius: '12px',
                    color: '#f1f8f5'
                  }}
                />
                <Bar dataKey="shap" fill="#8b5cf6" radius={[0, 6, 6, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </section>

      {/* Explain a Row & Predict Split Grid */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Row Attribution */}
        <section className="bg-brand-dark-surface border border-brand-dark-border rounded-2xl p-6 space-y-5 shadow-xl flex flex-col justify-between">
          <div className="space-y-4">
            <div className="border-b border-brand-dark-border/40 pb-3">
              <h2 className="text-lg font-display font-bold text-white flex items-center gap-2">
                <FileText className="w-5 h-5 text-brand-primary" />
                Explain a Dataset Row
              </h2>
              <p className="text-xs text-zinc-400 mt-1">
                Calculate specific feature contributions and driving factors for any record in the training baseline.
              </p>
            </div>

            <div>
              <label htmlFor="row-index-input" className="block text-xs font-mono font-medium text-zinc-400 mb-2">
                Row Index (0 to {project.rowsCount ? project.rowsCount - 1 : 0})
              </label>
              <div className="flex gap-3">
                <input
                  id="row-index-input"
                  aria-label="Row index"
                  type="number"
                  min="0"
                  max={project.rowsCount ? project.rowsCount - 1 : 0}
                  value={row}
                  onChange={e => setRow(e.target.value)}
                  className="bg-brand-dark-bg/80 border border-brand-dark-border focus:border-brand-primary focus:ring-1 focus:ring-[#8b5cf6] rounded-xl px-4 py-2 text-sm text-zinc-200 outline-none w-32 font-mono"
                />
                <button
                  disabled={loading}
                  onClick={explainRow}
                  className="btn-genesis-primary px-5 py-2 text-xs font-bold flex items-center gap-2 cursor-pointer disabled:opacity-50"
                >
                  <Activity className="w-3.5 h-3.5" />
                  {loading ? 'Calculating...' : 'Explain Row'}
                </button>
              </div>
            </div>

            {local && (
              <div className="mt-4 p-4 rounded-xl bg-brand-dark-bg/60 border border-brand-dark-border/60 space-y-3">
                <div className="flex items-center justify-between border-b border-brand-dark-border/40 pb-2">
                  <span className="text-xs font-mono text-zinc-400">Prediction Outcome:</span>
                  <span className="text-sm font-bold text-brand-primary font-mono">
                    {local.prediction}
                    {local.probability != null && (
                      <span className="text-xs text-zinc-400 ml-1.5">({(local.probability * 100).toFixed(1)}% conf)</span>
                    )}
                  </span>
                </div>
                <div className="text-[11px] font-mono text-zinc-400">
                  Method: <span className="text-zinc-300">{local.explanation_method}</span>
                </div>
                <div className="space-y-2 pt-1 max-h-56 overflow-y-auto">
                  {local.drivers?.map(driver => (
                    <div key={driver.feature} className="flex justify-between items-center text-xs py-1.5 border-b border-brand-dark-border/20 last:border-0 font-mono">
                      <span className="text-zinc-300 truncate max-w-[60%]">{driver.feature} ({String(driver.value)})</span>
                      <span className={`font-bold ${driver.impact >= 0 ? 'text-brand-primary' : 'text-amber-400'}`}>
                        {driver.impact > 0 ? `+${driver.impact}` : driver.impact}
                      </span>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        </section>

        {/* Real-time Predict New Observations */}
        <section className="bg-brand-dark-surface border border-brand-dark-border rounded-2xl p-6 space-y-5 shadow-xl flex flex-col justify-between">
          <div className="space-y-4">
            <div className="border-b border-brand-dark-border/40 pb-3">
              <h2 className="text-lg font-display font-bold text-white flex items-center gap-2">
                <Play className="w-5 h-5 text-brand-primary" />
                Predict New Observations
              </h2>
              <p className="text-xs text-zinc-400 mt-1">
                Supply a JSON array of row objects matching original dataset columns for batch or single inference.
              </p>
            </div>

            <div className="space-y-2">
              <label htmlFor="prediction-json-input" className="block text-xs font-mono font-medium text-zinc-400">Input JSON Record(s)</label>
              <textarea
                id="prediction-json-input"
                aria-label="Prediction rows"
                rows={6}
                value={input}
                onChange={e => setInput(e.target.value)}
                className="w-full bg-brand-dark-bg/90 border border-brand-dark-border focus:border-brand-primary focus:ring-1 focus:ring-[#8b5cf6] rounded-xl p-3 font-mono text-xs text-zinc-200 outline-none leading-relaxed"
              />
            </div>

            <button
              disabled={loading}
              onClick={predict}
              className="btn-genesis-primary px-5 py-2.5 text-xs font-bold flex items-center gap-2 cursor-pointer disabled:opacity-50"
            >
              <ArrowRight className="w-4 h-4" />
              {loading ? 'Evaluating Model...' : 'Run Real-time Prediction'}
            </button>

            {prediction && (
              <div className="mt-4 p-4 rounded-xl bg-brand-dark-bg/80 border border-emerald-500/20">
                <div className="flex items-center justify-between text-xs font-mono text-zinc-400 mb-2">
                  <span>Output Response:</span>
                  <span className="text-brand-primary font-bold">200 OK</span>
                </div>
                <pre className="overflow-x-auto text-xs text-brand-primary font-mono leading-relaxed max-h-48">
                  {JSON.stringify(prediction, null, 2)}
                </pre>
              </div>
            )}
          </div>
        </section>
      </div>
    </div>
  );
}
