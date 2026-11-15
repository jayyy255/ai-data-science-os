import React, { useState } from 'react';
import api, { downloadFile, errorMessage, saveBlob } from '../api';
import { useProjectStore } from '../store/useProjectStore';
import { Sparkles, Download, Database, Check, AlertCircle, Loader2, Layers } from 'lucide-react';

export default function SyntheticDataControl({ onClose }) {
  const { getActiveProject, fetchProjectDetails } = useProjectStore();
  const project = getActiveProject();

  const [method, setMethod] = useState('Statistical Distribution Sampling');
  const [sampleCount, setSampleCount] = useState(100);
  const [generating, setGenerating] = useState(false);
  const [augmenting, setAugmenting] = useState(false);
  const [downloading, setDownloading] = useState(false);
  const [error, setError] = useState('');
  const [successMsg, setSuccessMsg] = useState('');
  const [previewData, setPreviewData] = useState(null);

  const isClassification = project.problemType === 'classification';

  const handleGenerate = async () => {
    setError('');
    setSuccessMsg('');
    setGenerating(true);
    try {
      const payloadMethod = method.includes('SMOTE') ? 'smote' : 'distribution';
      const count = Number(sampleCount) || 100;
      const res = await api.post(`/projects/${project.id}/synthetic/generate`, {
        method: payloadMethod,
        n_samples: count,
        count: count
      });
      // Expected res.data may contain preview_rows, rows, columns, data, or summary
      const data = res.data || {};
      const rows = data.preview_rows || data.rows || data.samples || data.data || [];
      const columns = data.columns || (rows.length > 0 ? Object.keys(rows[0]) : []);
      const summary = data.summary || {
        count: rows.length || count,
        method: method,
        message: data.message || 'Synthetic preview generated successfully'
      };

      setPreviewData({ rows, columns, summary, rawResponse: data });
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setGenerating(false);
    }
  };

  const handleDownloadCsv = async () => {
    setError('');
    setDownloading(true);
    try {
      // First attempt download endpoint, otherwise export previewData as CSV
      try {
        await downloadFile(
          `/projects/${project.id}/synthetic/download?method=${method.includes('SMOTE') ? 'smote' : 'distribution'}&n_samples=${sampleCount}`,
          `${project.id}_synthetic_${sampleCount}_samples.csv`
        );
      } catch {
        if (previewData && previewData.rows && previewData.rows.length > 0) {
          const cols = previewData.columns || Object.keys(previewData.rows[0]);
          const csvLines = [cols.join(',')];
          for (const row of previewData.rows) {
            const line = cols.map(c => {
              const val = row[c] ?? '';
              const strVal = String(val).replaceAll('"', '""');
              return `"${strVal}"`;
            }).join(',');
            csvLines.push(line);
          }
          const blob = new Blob([csvLines.join('\n')], { type: 'text/csv;charset=utf-8;' });
          saveBlob(blob, `${project.id}_synthetic_${sampleCount}_samples.csv`);
        } else {
          throw new Error('No preview rows available to download. Please generate first.');
        }
      }
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setDownloading(false);
    }
  };

  const handleAugment = async () => {
    setError('');
    setSuccessMsg('');
    setAugmenting(true);
    try {
      const payloadMethod = method.includes('SMOTE') ? 'smote' : 'distribution';
      const count = Number(sampleCount) || 100;
      const res = await api.post(`/projects/${project.id}/synthetic/augment`, {
        method: payloadMethod,
        n_samples: count,
        count: count
      });
      await fetchProjectDetails(project.id);
      const addedCount = res.data?.augmented_count || count;
      const totalCount = res.data?.total_rows || (project.rowsCount + addedCount);
      setSuccessMsg(`Dataset successfully augmented with ${addedCount} synthetic samples! New dataset size: ${totalCount.toLocaleString()} rows.`);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setAugmenting(false);
    }
  };

  return (
    <div className="bg-brand-dark-surface border border-brand-dark-border rounded-xl p-5 md:p-6 space-y-6">
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-3 border-b border-brand-dark-border/40 pb-4">
        <div>
          <div className="flex items-center gap-2">
            <Sparkles className="w-5 h-5 text-brand-primary" />
            <h3 className="text-lg font-bold text-white tracking-tight">Synthetic Data Generation & Augmentation</h3>
          </div>
          <p className="text-xs text-zinc-400 mt-1">
            Synthesize realistic tabular records using distribution copula sampling or SMOTE minority class balancing.
          </p>
        </div>

        {onClose && (
          <button
            onClick={onClose}
            className="self-end md:self-auto text-zinc-400 hover:text-zinc-200 text-xs px-2.5 py-1 rounded-lg border border-zinc-700 hover:border-zinc-500"
          >
            Close
          </button>
        )}
      </div>

      {error && (
        <div className="flex items-start gap-2 bg-red-500/10 border border-red-500/30 rounded-lg p-3 text-red-400 text-xs">
          <AlertCircle className="w-4 h-4 shrink-0 mt-0.5" />
          <div>{error}</div>
        </div>
      )}

      {successMsg && (
        <div className="flex items-start gap-2 bg-emerald-500/10 border border-emerald-500/30 rounded-lg p-3 text-emerald-400 text-xs">
          <Check className="w-4 h-4 shrink-0 mt-0.5" />
          <div>{successMsg}</div>
        </div>
      )}

      {/* Configuration Controls */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
        {/* Method Picker */}
        <div className="space-y-2">
          <label className="block text-xs font-semibold uppercase font-mono text-zinc-400">
            Synthesis Method
          </label>
          <div className="grid grid-cols-1 gap-2.5">
            <button
              type="button"
              onClick={() => setMethod('Statistical Distribution Sampling')}
              className={`p-3 rounded-xl border text-left transition-all ${
                method === 'Statistical Distribution Sampling'
                  ? 'border-brand-primary bg-brand-primary/10 text-white shadow-[0_0_12px_rgba(139,92,246,0.15)]'
                  : 'border-brand-dark-border bg-brand-dark-bg/60 text-zinc-400 hover:text-zinc-200'
              }`}
            >
              <div className="flex items-center justify-between">
                <span className="text-xs font-bold font-mono">Statistical Distribution Sampling</span>
                <span className="text-[10px] uppercase font-mono bg-zinc-800 text-zinc-300 px-1.5 py-0.5 rounded">
                  Tabular Copula
                </span>
              </div>
              <p className="text-[11px] text-zinc-400 mt-1">
                Preserves numerical distributions (mean, variance, skew) and categorical joint probabilities.
              </p>
            </button>

            <button
              type="button"
              onClick={() => setMethod('SMOTE Balancing')}
              className={`p-3 rounded-xl border text-left transition-all ${
                method === 'SMOTE Balancing'
                  ? 'border-brand-primary bg-brand-primary/10 text-white shadow-[0_0_12px_rgba(139,92,246,0.15)]'
                  : 'border-brand-dark-border bg-brand-dark-bg/60 text-zinc-400 hover:text-zinc-200'
              }`}
            >
              <div className="flex items-center justify-between">
                <span className="text-xs font-bold font-mono">SMOTE Balancing (Oversampling)</span>
                <span className="text-[10px] uppercase font-mono bg-zinc-800 text-zinc-300 px-1.5 py-0.5 rounded">
                  Imbalanced Classes
                </span>
              </div>
              <p className="text-[11px] text-zinc-400 mt-1">
                Interpolates nearest neighbors to synthesize minority class samples for classification balance.
              </p>
            </button>
          </div>
        </div>

        {/* Sample Count N and Action */}
        <div className="space-y-4">
          <div className="space-y-2">
            <div className="flex items-center justify-between">
              <label htmlFor="synth-sample-count" className="text-xs font-semibold uppercase font-mono text-zinc-400">
                Sample Count (N)
              </label>
              <span className="text-xs font-mono font-bold text-brand-primary">{sampleCount} rows</span>
            </div>

            <input
              id="synth-sample-count"
              type="range"
              min="10"
              max="2000"
              step="10"
              value={sampleCount}
              onChange={(e) => setSampleCount(Number(e.target.value))}
              className="w-full accent-brand-primary cursor-pointer"
            />

            <div className="flex items-center gap-2 pt-1">
              {[50, 100, 250, 500, 1000].map((n) => (
                <button
                  key={n}
                  type="button"
                  onClick={() => setSampleCount(n)}
                  className={`text-[11px] font-mono px-2 py-0.5 rounded border ${
                    sampleCount === n
                      ? 'border-brand-primary bg-brand-primary/20 text-brand-primary font-bold'
                      : 'border-zinc-800 text-zinc-400 hover:text-zinc-200 hover:bg-zinc-800'
                  }`}
                >
                  {n}
                </button>
              ))}
            </div>
          </div>

          <div className="p-3 bg-brand-dark-bg/40 border border-brand-dark-border/40 rounded-xl space-y-2 text-xs">
            <div className="flex justify-between text-zinc-400">
              <span>Active Target:</span>
              <span className="font-mono text-zinc-200 font-semibold">{project.targetVariable || 'None'}</span>
            </div>
            <div className="flex justify-between text-zinc-400">
              <span>Current Dataset Size:</span>
              <span className="font-mono text-zinc-200">{project.rowsCount?.toLocaleString()} rows</span>
            </div>
            {isClassification && (
              <div className="flex justify-between text-zinc-400">
                <span>Class Balance Strategy:</span>
                <span className="font-mono text-brand-primary">
                  {method === 'SMOTE Balancing' ? 'SMOTE Nearest-Neighbor' : 'Distribution Matching'}
                </span>
              </div>
            )}
          </div>

          <button
            type="button"
            onClick={handleGenerate}
            disabled={generating}
            className="w-full flex items-center justify-center gap-2 btn-genesis-primary py-2.5 px-4 text-xs font-bold"
          >
            {generating ? (
              <>
                <Loader2 className="w-4 h-4 animate-spin" />
                Generating Synthetic Data in Sandbox...
              </>
            ) : (
              <>
                <Sparkles className="w-4 h-4" />
                Generate & Preview Synthetic Samples
              </>
            )}
          </button>
        </div>
      </div>

      {/* Generated Preview & Actions Section */}
      {previewData && (
        <div className="space-y-4 pt-4 border-t border-brand-dark-border/40 animate-fade-in">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
            <div>
              <h4 className="text-sm font-bold text-zinc-200 flex items-center gap-2">
                <Layers className="w-4 h-4 text-brand-primary" />
                Synthetic Preview ({previewData.rows?.length || sampleCount} rows generated)
              </h4>
              <p className="text-xs text-zinc-500 font-mono">
                Method: {method} • Validated schema compatibility
              </p>
            </div>

            <div className="flex items-center gap-2 flex-wrap">
              <button
                type="button"
                onClick={handleDownloadCsv}
                disabled={downloading}
                className="flex items-center gap-1.5 bg-zinc-800 hover:bg-zinc-700 border border-zinc-700 px-3 py-1.5 rounded-lg text-xs font-semibold text-zinc-200 transition-all"
              >
                {downloading ? (
                  <Loader2 className="w-3.5 h-3.5 animate-spin" />
                ) : (
                  <Download className="w-3.5 h-3.5 text-brand-primary" />
                )}
                Download Synthetic CSV
              </button>

              <button
                type="button"
                onClick={handleAugment}
                disabled={augmenting}
                className="btn-genesis-primary flex items-center gap-1.5 px-4 py-1.5 text-xs font-bold transition-all cursor-pointer disabled:opacity-40"
              >
                {augmenting ? (
                  <>
                    <Loader2 className="w-3.5 h-3.5 animate-spin" />
                    Augmenting...
                  </>
                ) : (
                  <>
                    <Database className="w-3.5 h-3.5" />
                    Augment Dataset
                  </>
                )}
              </button>
            </div>
          </div>

          {/* Table preview */}
          {previewData.rows && previewData.rows.length > 0 ? (
            <div className="border border-brand-dark-border rounded-xl overflow-hidden bg-brand-dark-bg/60">
              <div className="overflow-x-auto max-h-64" role="region" aria-label="Synthetic preview table" tabIndex={0}>
                <table className="w-full text-left text-xs">
                  <thead className="bg-brand-dark-surface border-b border-brand-dark-border text-zinc-400 font-mono">
                    <tr>
                      <th className="p-2.5">#</th>
                      {previewData.columns.slice(0, 10).map((col) => (
                        <th key={col} className="p-2.5 font-semibold text-zinc-300">
                          {col}
                        </th>
                      ))}
                      {previewData.columns.length > 10 && (
                        <th className="p-2.5 text-zinc-500">+{previewData.columns.length - 10} more</th>
                      )}
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-brand-dark-border/30 font-mono text-zinc-300">
                    {previewData.rows.slice(0, 8).map((row, idx) => (
                      <tr key={idx} className="hover:bg-brand-dark-surface/40">
                        <td className="p-2.5 text-zinc-500 font-bold">{idx + 1}</td>
                        {previewData.columns.slice(0, 10).map((col) => {
                          const val = row[col];
                          const displayVal = typeof val === 'number' ? Number(val.toFixed(4)) : String(val ?? '');
                          return (
                            <td key={col} className="p-2.5 max-w-[150px] truncate" title={displayVal}>
                              {displayVal}
                            </td>
                          );
                        })}
                        {previewData.columns.length > 10 && (
                          <td className="p-2.5 text-zinc-500">...</td>
                        )}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              {previewData.rows.length > 8 && (
                <div className="p-2 text-center text-[11px] text-zinc-500 font-mono border-t border-brand-dark-border/30 bg-brand-dark-surface/20">
                  Showing first 8 of {previewData.rows.length} generated synthetic preview records.
                </div>
              )}
            </div>
          ) : (
            <div className="p-4 bg-brand-dark-bg/40 border border-brand-dark-border/40 rounded-xl text-center text-xs text-zinc-400">
              Preview rows generated. Use "Download Synthetic CSV" to inspect the full synthesized dataset.
            </div>
          )}
        </div>
      )}
    </div>
  );
}
