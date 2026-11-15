import { downloadFile } from '../api';
import React, { useState } from 'react';
import { useProjectStore } from '../store/useProjectStore';
import { Save, Sparkles, AlertTriangle, Check, ArrowRight, Download, TrendingUp, Loader2, FileText } from 'lucide-react';
import SyntheticDataControl from '../components/SyntheticDataControl';

export default function FeatureEngineeringPage() {
  const { getActiveProject, triggerTraining, applyFeatureTransformation } = useProjectStore();
  const project = getActiveProject();

  const [saving, setSaving] = useState(false);
  const [success, setSuccess] = useState(false);
  const [downloadingTransformed, setDownloadingTransformed] = useState(false);
  const [showSynthetic, setShowSynthetic] = useState(false);

  // Local state overrides selection
  const [overrides, setOverrides] = useState({});
  const [applying, setApplying] = useState({});

  const handleOverrideSelect = (feature, choice) => {
    setOverrides(prev => ({ ...prev, [feature]: choice }));
  };

  const handleApplyTransformation = async (feature) => {
    const choice = overrides[feature];
    if (!choice) return;

    setApplying(prev => ({ ...prev, [feature]: true }));
    try {
      await applyFeatureTransformation(project.id, feature, choice);
    } catch (err) {
      console.error(err);
      alert("Failed to apply transformation: " + (err.response?.data?.detail || err.message));
    } finally {
      setApplying(prev => ({ ...prev, [feature]: false }));
    }
  };

  const handleDownloadTransformed = async () => {
    setDownloadingTransformed(true);
    try { await downloadFile(`/projects/${project.id}/download-transformed`, `${project.id}_transformed_dataset.csv`); }
    catch (err) { alert(err.message); }
    finally { setDownloadingTransformed(false); }
  };

  const handleSave = async () => {
    setSaving(true); setSuccess(false);
    try {
      for (const [feature, choice] of Object.entries(overrides)) await applyFeatureTransformation(project.id, feature, choice);
      await triggerTraining(project.id);
      setSuccess(true);
    } catch (err) { alert(err.response?.data?.detail || err.message); }
    finally { setSaving(false); }
  };

  // Helper to detect NLP/text features
  const isNlpFeature = (featureName, dec) => {
    const featObj = project.features?.find(f => f.name === featureName);
    const sem = String(featObj?.semantic_type || '').toLowerCase();
    const typ = String(featObj?.type || '').toLowerCase();
    const decStr = String(dec?.decision || '').toLowerCase();
    const reasonStr = String(dec?.reason || '').toLowerCase();
    const choiceStr = String(dec?.userChoice || '').toLowerCase();

    return sem === 'text' || sem === 'nlp' || typ === 'text' || typ.includes('string') ||
           decStr.includes('tfidf') || decStr.includes('text') ||
           reasonStr.includes('text') || reasonStr.includes('nlp') ||
           choiceStr.includes('tfidf');
  };

  // Check if any feature has a transformed state
  const hasTransformedFeatures = project.featureEngineeringDecisions?.some(d => d.overrideActive || d.comparisonMetrics);

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div>
          <h1 className="text-3xl font-display font-bold text-white tracking-tight">Feature Engineering</h1>
          <p className="text-sm text-zinc-400">Manage automated transformations, NLP text pipelines, and commit custom overrides.</p>
        </div>

        <div className="flex flex-wrap items-center gap-3">
          <button
            type="button"
            onClick={() => setShowSynthetic(prev => !prev)}
            className="flex items-center gap-1.5 bg-brand-primary/10 hover:bg-brand-primary/20 border border-brand-primary/40 px-4 py-2 rounded-xl text-sm font-bold text-brand-primary transition-all cursor-pointer shadow-sm"
          >
            <Sparkles className="w-4 h-4 text-brand-primary" />
            {showSynthetic ? 'Hide Synthetic Studio' : 'Generate Synthetic Data'}
          </button>

          {hasTransformedFeatures && (
            <button
              onClick={handleDownloadTransformed}
              disabled={downloadingTransformed}
              className="flex items-center gap-1.5 bg-zinc-800 hover:bg-zinc-700 border border-zinc-700 px-4 py-2 rounded-xl text-sm font-bold text-zinc-200 transition-all cursor-pointer"
            >
              {downloadingTransformed ? (
                <>
                  <Loader2 className="w-4 h-4 animate-spin text-zinc-400" />
                  Downloading...
                </>
              ) : (
                <>
                  <Download className="w-4 h-4 text-brand-primary" />
                  Download Transformed CSV
                </>
              )}
            </button>
          )}

          <button
            onClick={handleSave}
            disabled={saving}
            className="flex items-center gap-1.5 bg-brand-primary hover:bg-brand-primary-hover px-4 py-2 rounded-xl text-sm font-bold text-white transition-all cursor-pointer shadow-lg shadow-brand-primary/20"
          >
            {saving ? 'Saving...' : success ? 'Saved!' : 'Save & Train'}
            {success ? <Check className="w-4 h-4" /> : <Save className="w-4 h-4" />}
          </button>
        </div>
      </div>

      {/* Synthetic Data Generation Studio (collapsible/toggleable) */}
      {showSynthetic && (
        <div className="animate-fade-in">
          <SyntheticDataControl onClose={() => setShowSynthetic(false)} />
        </div>
      )}

      {/* Summary Stat */}
      <div className="bg-brand-dark-surface border border-brand-dark-border rounded-xl p-4 flex flex-col md:flex-row justify-between gap-4">
        <div className="flex items-center gap-2 text-sm text-zinc-400">
          <Sparkles className="w-4.5 h-4.5 text-brand-primary shrink-0" />
          <span>Recommendations use missing values, text analysis, and column types. Review them for your modeling goal.</span>
        </div>
        <div className="text-xs font-mono text-zinc-500 self-end md:self-center">
          Decisions and training results are saved in the project database.
        </div>
      </div>

      {/* Recommendations Cards Grid */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        {project.featureEngineeringDecisions?.map((dec, idx) => {
          const currentChoice = overrides[dec.feature] !== undefined ? overrides[dec.feature] : (dec.overrideActive ? (dec.userChoice || '') : 'recommended');
          const isPendingApply = overrides[dec.feature] !== undefined && overrides[dec.feature] !== (dec.overrideActive ? dec.userChoice : 'recommended');
          const metrics = dec.comparisonMetrics;
          const isNlp = isNlpFeature(dec.feature, dec);

          return (
            <div
              key={idx}
              className={`bg-brand-dark-surface border rounded-xl p-5 flex flex-col justify-between transition-all ${
                dec.overrideActive
                  ? 'border-amber-500/30 shadow-md shadow-amber-500/2'
                  : isNlp
                    ? 'border-brand-primary/30'
                    : 'border-brand-dark-border'
              }`}
            >
              <div className="space-y-3">
                <div className="flex items-start justify-between">
                  <div>
                    <div className="flex items-center gap-2">
                      <span className="text-[10px] font-mono uppercase text-zinc-500">Feature Variable</span>
                      {isNlp && (
                        <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-bold bg-brand-primary/10 text-brand-primary border border-brand-primary/30">
                          <FileText className="w-3 h-3 text-brand-primary" />
                          Text / NLP
                        </span>
                      )}
                    </div>
                    <h3 className="font-semibold text-zinc-200 font-mono text-base">{dec.feature}</h3>
                  </div>
                  <span className={`text-xs font-semibold px-2 py-0.5 rounded-full ${
                    dec.overrideActive
                      ? 'bg-amber-500/10 text-amber-400 border border-amber-500/20'
                      : 'bg-emerald-500/10 text-emerald-400 border border-emerald-500/20'
                  }`}>
                    {dec.overrideActive ? 'User Override Active' : 'Rule-based recommendation'}
                  </span>
                </div>

                <div className="space-y-1">
                  <span className="text-[10px] font-mono text-zinc-500 uppercase">Recommended Action</span>
                  <p className="text-sm font-semibold text-brand-primary">{dec.decision}</p>
                </div>

                <div className="space-y-1">
                  <span className="text-[10px] font-mono text-zinc-500 uppercase">Reasoning Basis</span>
                  <p className="text-xs text-zinc-400 leading-relaxed">{dec.reason}</p>
                </div>

                {/* NLP Strategy Indicator Callout */}
                {isNlp && (
                  <div className="p-3 rounded-lg bg-violet-950/30 border border-brand-primary/25 space-y-1.5">
                    <div className="flex items-center justify-between">
                      <span className="text-[10px] font-mono uppercase text-brand-primary font-bold flex items-center gap-1.5">
                        <Sparkles className="w-3 h-3 text-brand-primary" />
                        Text Strategy Indicator
                      </span>
                      <span className="text-[10px] font-mono text-white bg-violet-500/20 border border-brand-primary/30 px-1.5 py-0.5 rounded">
                        TF-IDF & NLP
                      </span>
                    </div>
                    <p className="text-xs text-zinc-300 leading-normal">
                      Extracts token n-grams (1-2), applies sublinear term frequency scaling, and handles missing text tokens automatically.
                    </p>
                  </div>
                )}
              </div>

              {/* Evaluation Comparison Panel */}
              {metrics && (
                <div className="mt-4 p-3 bg-zinc-900/50 border border-zinc-800 rounded-lg space-y-2">
                  <span className="text-[10px] font-mono text-zinc-500 uppercase block">Transformation Impact Analysis</span>
                  <div className="grid grid-cols-2 gap-2 text-xs">
                    <div className="space-y-1">
                      <span className="text-zinc-500">Absolute Target Correlation</span>
                      <div className="flex items-center gap-1 text-zinc-300 font-mono">
                        <span>{metrics.before_corr}</span>
                        <ArrowRight className="w-3 h-3 text-zinc-500" />
                        <span className={metrics.better ? 'text-emerald-400 font-bold' : 'text-zinc-300'}>{metrics.after_corr}</span>
                      </div>
                    </div>
                    <div className="space-y-1">
                      <span className="text-zinc-500">Missing Values</span>
                      <div className="flex items-center gap-1 text-zinc-300 font-mono">
                        <span>{metrics.before_missing}</span>
                        <ArrowRight className="w-3 h-3 text-zinc-500" />
                        <span className={metrics.after_missing < metrics.before_missing ? 'text-emerald-400 font-bold' : 'text-zinc-300'}>{metrics.after_missing}</span>
                      </div>
                    </div>
                  </div>

                  <div className="flex items-center justify-between pt-1 border-t border-zinc-800/60 mt-1">
                    <div className="flex items-center gap-1">
                      <TrendingUp className={`w-3.5 h-3.5 ${metrics.better ? 'text-emerald-400' : 'text-zinc-500'}`} />
                      <span className={`text-[10px] font-semibold ${metrics.better ? 'text-emerald-400' : 'text-zinc-500'}`}>
                        {metrics.improvement > 0 ? `Improvement: +${metrics.improvement}` : metrics.improvement === 0 ? 'No correlation change' : `Change: ${metrics.improvement}`}
                      </span>
                    </div>
                    {metrics.better ? (
                      <span className="text-[10px] bg-emerald-500/10 text-emerald-400 border border-emerald-500/20 px-1.5 py-0.5 rounded font-bold">
                        Applied
                      </span>
                    ) : (
                      <span className="text-[10px] bg-zinc-800 text-zinc-400 px-1.5 py-0.5 rounded">
                        Applied
                      </span>
                    )}
                  </div>
                </div>
              )}

              {/* Form Controls / Dropdowns for user choice overrides */}
              <div className="mt-5 pt-3 border-t border-brand-dark-border/40 space-y-3">
                <div className="flex flex-col gap-3">
                  <div className="flex items-center justify-between">
                    <span className="text-xs text-zinc-500 font-mono">Transformation Strategy:</span>
                    {isNlp && (
                      <span className="text-[10px] font-mono text-brand-primary">TF-IDF Recommended</span>
                    )}
                  </div>
                  <div className="flex min-w-0 items-center gap-2 w-full">
                    <select
                      aria-label={`Transformation for ${dec.feature}`}
                      value={currentChoice}
                      onChange={(e) => handleOverrideSelect(dec.feature, e.target.value)}
                      className="min-w-0 bg-brand-dark-bg border border-brand-dark-border hover:border-brand-dark-border rounded-lg text-xs font-semibold text-zinc-300 py-1.5 px-2.5 outline-none cursor-pointer flex-1"
                    >
                      <option value="recommended">Apply Recommended</option>
                      {isNlp ? (
                        <>
                          <option value="TF-IDF Vectorization">TF-IDF Vectorization</option>
                          <option value="Text Feature Extraction">Text Feature Extraction</option>
                          <option value="Keep Raw">Keep Raw</option>
                          <option value="One-Hot Encoding">One-Hot Encoding</option>
                        </>
                      ) : (
                        <>
                          <option value="Impute Median">Median Imputation</option>
                          <option value="Impute Mean">Mean Imputation</option>
                          <option value="One-Hot Encoding">One-Hot Encoding</option>
                          <option value="Standard Scaling">Standard Scaling</option>
                          <option value="Keep Raw">Keep Raw</option>
                          <option value="Discretize Binning">Discretize / Binning</option>
                          <option value="TF-IDF Vectorization">TF-IDF Vectorization</option>
                        </>
                      )}
                    </select>

                    <button
                      onClick={() => handleApplyTransformation(dec.feature)}
                      disabled={applying[dec.feature] || !isPendingApply}
                      className={`px-3 py-1.5 rounded-lg text-xs font-bold transition-all cursor-pointer flex items-center gap-1 ${
                        isPendingApply
                          ? 'bg-brand-primary hover:bg-brand-primary-hover text-white'
                          : 'bg-zinc-800 text-zinc-500 border border-zinc-700/50 cursor-not-allowed'
                      }`}
                    >
                      {applying[dec.feature] ? (
                        <>
                          <Loader2 className="w-3 h-3 animate-spin" />
                          Applying...
                        </>
                      ) : (
                        'Apply'
                      )}
                    </button>
                  </div>
                </div>

                {dec.overrideActive && (
                  <div className="flex items-center gap-1.5 bg-amber-500/5 border border-amber-500/10 p-2 rounded-lg text-[10px] text-amber-400 font-medium">
                    <AlertTriangle className="w-3.5 h-3.5" />
                    <span>User overrode pipeline transformation parameter. This will be stored in Project Memory.</span>
                  </div>
                )}
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
