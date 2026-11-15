import React, { useState, useEffect, useCallback, useMemo } from 'react';
import { useProjectStore } from '../store/useProjectStore';
import api, { downloadFile, errorMessage } from '../api';
import {
  Key,
  Copy,
  Check,
  Terminal,
  Download,
  Play,
  Trash2,
  AlertCircle,
  CheckCircle2,
  Server,
  Loader2,
  Cpu,
  Layers
} from 'lucide-react';

export default function ModelRegistryPage() {
  const { getActiveProject, fetchProjectDetails } = useProjectStore();
  const project = getActiveProject();

  const [activeTab, setActiveTab] = useState('registry'); // 'registry' | 'serving'
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [selectionReason, setSelectionReason] = useState('');

  // Serving & API Keys state
  const [apiKeys, setApiKeys] = useState([]);
  const [loadingKeys, setLoadingKeys] = useState(false);
  const [keysError, setKeysError] = useState('');
  const [newKeyName, setNewKeyName] = useState('Production Key');
  const [generatingKey, setGeneratingKey] = useState(false);
  const [newlyCreatedKey, setNewlyCreatedKey] = useState(null);
  const [copiedKey, setCopiedKey] = useState(false);

  // Standalone Docker Serving Package state
  const [downloadingBundle, setDownloadingBundle] = useState(false);
  const [bundleError, setBundleError] = useState('');
  const [bundleSuccess, setBundleSuccess] = useState(false);

  // Code Snippet state
  const [snippetTab, setSnippetTab] = useState('curl'); // 'curl' | 'python' | 'js'
  const [copiedSnippet, setCopiedSnippet] = useState(false);
  const [copiedUrl, setCopiedUrl] = useState(false);

  // Test Query state
  const [testPayload, setTestPayload] = useState('');
  const [testApiKey, setTestApiKey] = useState('');
  const [testingInference, setTestingInference] = useState(false);
  const [testResponse, setTestResponse] = useState(null);
  const [testError, setTestError] = useState('');
  const [testLatency, setTestLatency] = useState(null);

  // Auto-refresh training details
  useEffect(() => {
    if (project.status !== 'Training') return;
    const interval = setInterval(() => fetchProjectDetails(project.id).catch(() => {}), 3000);
    return () => clearInterval(interval);
  }, [project.id, project.status, fetchProjectDetails]);

  // Fetch API keys
  const fetchApiKeys = useCallback(async () => {
    if (!project.id) return;
    setLoadingKeys(true);
    setKeysError('');
    try {
      const res = await api.get(`/models/${project.id}/api-keys`);
      setApiKeys(Array.isArray(res.data) ? res.data : []);
    } catch (err) {
      setKeysError(errorMessage(err));
    } finally {
      setLoadingKeys(false);
    }
  }, [project.id]);

  useEffect(() => {
    if (activeTab === 'serving') {
      fetchApiKeys();
    }
  }, [activeTab, fetchApiKeys]);

  // Build sample features payload
  const sampleRow = useMemo(() => {
    const row = {};
    const feats = project.features || [];
    feats.forEach((f) => {
      if (f.name === project.targetVariable) return;
      const typ = String(f.type || '').toLowerCase();
      if (typ.includes('int')) {
        row[f.name] = Number(f.sample) || 25;
      } else if (typ.includes('float')) {
        row[f.name] = Number(f.sample) || 1.5;
      } else {
        row[f.name] = f.sample || 'sample_value';
      }
    });
    // Fallback if no features array
    if (Object.keys(row).length === 0) {
      row['feature_1'] = 42;
      row['feature_2'] = 'example';
    }
    return row;
  }, [project.features, project.targetVariable]);

  // Initialize test query payload
  useEffect(() => {
    if (!testPayload) {
      setTestPayload(JSON.stringify({ rows: [sampleRow] }, null, 2));
    }
  }, [sampleRow, testPayload]);

  // Registry table actions
  const download = async (name) => {
    setBusy(true);
    setError('');
    try {
      await downloadFile(
        `/projects/${project.id}/download-model?model_name=${encodeURIComponent(name)}`,
        `${project.id}_${name.replaceAll(' ', '_')}.pkl`
      );
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      setBusy(false);
    }
  };

  const champion = async (name) => {
    setBusy(true);
    setError('');
    try {
      await api.post(`/projects/${project.id}/champion`, {
        model_name: name,
        reason: selectionReason.trim() || null
      });
      await fetchProjectDetails(project.id);
      setSelectionReason('');
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      setBusy(false);
    }
  };

  // Generate API key
  const handleGenerateKey = async (e) => {
    e.preventDefault();
    if (!newKeyName.trim()) return;
    setGeneratingKey(true);
    setKeysError('');
    try {
      const res = await api.post(`/models/${project.id}/api-keys`, {
        name: newKeyName.trim()
      });
      setNewlyCreatedKey(res.data);
      if (res.data?.api_key) {
        setTestApiKey(res.data.api_key);
      }
      setNewKeyName('Production Key');
      await fetchApiKeys();
    } catch (err) {
      setKeysError(errorMessage(err));
    } finally {
      setGeneratingKey(false);
    }
  };

  // Revoke API key
  const handleRevokeKey = async (keyId) => {
    if (!window.confirm('Are you sure you want to revoke this API key? Active requests using this key will be denied.')) {
      return;
    }
    try {
      await api.delete(`/models/${project.id}/api-keys/${keyId}`);
      await fetchApiKeys();
    } catch (err) {
      setKeysError(errorMessage(err));
    }
  };

  // Download standalone Docker serving package
  const handleDownloadServingBundle = async () => {
    setDownloadingBundle(true);
    setBundleError('');
    setBundleSuccess(false);
    try {
      await downloadFile(
        `/models/${project.id}/export-serving-bundle`,
        `${project.id}_docker_serving.zip`
      );
      setBundleSuccess(true);
      setTimeout(() => setBundleSuccess(false), 5000);
    } catch (err) {
      setBundleError(errorMessage(err));
    } finally {
      setDownloadingBundle(false);
    }
  };

  // Copy helper
  const copyToClipboard = (text, type) => {
    navigator.clipboard.writeText(text);
    if (type === 'key') {
      setCopiedKey(true);
      setTimeout(() => setCopiedKey(false), 2000);
    } else if (type === 'url') {
      setCopiedUrl(true);
      setTimeout(() => setCopiedUrl(false), 2000);
    } else if (type === 'snippet') {
      setCopiedSnippet(true);
      setTimeout(() => setCopiedSnippet(false), 2000);
    }
  };

  // Test inference query
  const handleRunTestQuery = async () => {
    setTestingInference(true);
    setTestError('');
    setTestResponse(null);
    setTestLatency(null);
    const start = performance.now();
    try {
      let parsed;
      try {
        parsed = JSON.parse(testPayload);
      } catch {
        throw new Error('Invalid JSON format in test query payload');
      }

      const headers = {};
      if (testApiKey.trim()) {
        headers['X-API-Key'] = testApiKey.trim();
      }

      const res = await api.post(`/models/${project.id}/v1/predict`, parsed, { headers });
      const elapsed = Math.round(performance.now() - start);
      setTestLatency(elapsed);
      setTestResponse(res.data);
    } catch (err) {
      const elapsed = Math.round(performance.now() - start);
      setTestLatency(elapsed);
      setTestError(errorMessage(err));
    } finally {
      setTestingInference(false);
    }
  };

  const endpointUrl = typeof window !== 'undefined'
    ? `${window.location.origin}/api/models/${project.id}/v1/predict`
    : `/api/models/${project.id}/v1/predict`;

  const activeKeyForSnippet = newlyCreatedKey?.api_key || testApiKey || 'YOUR_API_KEY';

  const curlSnippet = `curl -X POST "${endpointUrl}" \\
  -H "Content-Type: application/json" \\
  -H "X-API-Key: ${activeKeyForSnippet}" \\
  -d '${JSON.stringify({ rows: [sampleRow] }, null, 2)}'`;

  const pythonSnippet = `import requests

url = "${endpointUrl}"
headers = {
    "Content-Type": "application/json",
    "X-API-Key": "${activeKeyForSnippet}"
}
payload = {
    "rows": [
        ${JSON.stringify(sampleRow, null, 8).trim()}
    ]
}

response = requests.post(url, json=payload, headers=headers)
print(response.status_code)
print(response.json())`;

  const jsSnippet = `const response = await fetch("${endpointUrl}", {
  method: "POST",
  headers: {
    "Content-Type": "application/json",
    "X-API-Key": "${activeKeyForSnippet}"
  },
  body: JSON.stringify({
    rows: [
      ${JSON.stringify(sampleRow, null, 6).trim()}
    ]
  })
});

const data = await response.json();
console.log(data);`;

  const models = Object.entries(project.modelsComparison || {});
  const hasChampion = project.bestModel && project.bestModel !== 'None';

  return (
    <div className="space-y-6">
      {/* Page Header */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div>
          <h1 className="text-3xl font-display font-bold text-white tracking-tight">Model Registry & Serving</h1>
          <p className="text-sm text-zinc-400">
            Compare trained pipelines, promote champion models, and manage live REST inference endpoints.
          </p>
        </div>

        {hasChampion && (
          <div className="flex items-center gap-2 bg-emerald-500/10 border border-emerald-500/20 px-3.5 py-1.5 rounded-xl text-xs font-mono">
            <span className="w-2 h-2 rounded-full bg-emerald-400 animate-pulse"></span>
            <span className="text-zinc-400">Champion:</span>
            <span className="font-bold text-emerald-400">{project.bestModel}</span>
          </div>
        )}
      </div>

      {error && (
        <div className="flex items-start gap-2 bg-red-500/10 border border-red-500/30 rounded-xl p-3 text-red-400 text-xs">
          <AlertCircle className="w-4 h-4 shrink-0 mt-0.5" />
          <span>{error}</span>
        </div>
      )}

      {/* Primary Tab Navigation */}
      <div className="flex flex-wrap border-b border-brand-dark-border/40 gap-2 sm:gap-6">
        <button
          onClick={() => setActiveTab('registry')}
          className={`pb-2.5 text-sm font-semibold transition-all cursor-pointer flex items-center gap-2 ${
            activeTab === 'registry'
              ? 'border-b-2 border-brand-primary text-brand-primary'
              : 'text-zinc-500 hover:text-zinc-300'
          }`}
        >
          <Layers className="w-4 h-4" />
          Models & Leaderboard
        </button>
        <button
          onClick={() => setActiveTab('serving')}
          className={`pb-2.5 text-sm font-semibold transition-all cursor-pointer flex items-center gap-2 ${
            activeTab === 'serving'
              ? 'border-b-2 border-brand-primary text-brand-primary'
              : 'text-zinc-500 hover:text-zinc-300'
          }`}
        >
          <Server className="w-4 h-4 text-brand-primary" />
          Model API & Deployment
        </button>
      </div>

      {/* TAB 1: MODEL REGISTRY & LEADERBOARD */}
      {activeTab === 'registry' && (
        <div className="space-y-6 animate-fade-in">
          <label className="block text-sm text-zinc-300">
            Reason for changing champion (optional)
            <input
              className="block w-full mt-2 p-3 rounded-xl border border-brand-dark-border bg-brand-dark-bg/60 text-zinc-100 placeholder:text-zinc-600 focus:outline-none"
              value={selectionReason}
              onChange={(e) => setSelectionReason(e.target.value)}
              maxLength={1000}
              disabled={busy}
              placeholder="For example, prefer a smaller model for faster predictions or higher recall"
            />
            <span className="block mt-2 text-xs text-zinc-400">
              Saved in the project timeline so the assistant can explain your choice.
            </span>
          </label>

          <section
            className="p-6 bg-brand-dark-surface border border-brand-dark-border rounded-xl overflow-x-auto shadow-xl"
            role="region"
            aria-label="Scrollable model registry"
            tabIndex={0}
          >
            {models.length ? (
              <table className="w-full min-w-[720px] text-left text-sm [&_th]:px-3 [&_td]:px-3 [&_th]:whitespace-nowrap [&_td]:whitespace-nowrap">
                <thead>
                  <tr className="border-b border-brand-dark-border text-zinc-400 font-mono text-xs uppercase">
                    <th className="py-3">Algorithm</th>
                    <th>Status</th>
                    <th>{project.problemType === 'classification' ? 'Test F1 (weighted)' : 'Test MSE'}</th>
                    {project.problemType === 'classification' && <th>Test Accuracy</th>}
                    <th>Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-brand-dark-border/40 text-zinc-300">
                  {models.map(([name, model]) => (
                    <tr key={name} className="hover:bg-brand-dark-bg/20">
                      <td className="py-4 font-semibold font-mono flex items-center gap-2">
                        <span>{name}</span>
                        {project.bestModel === name && (
                          <span className="text-[10px] bg-emerald-500/15 text-emerald-400 border border-emerald-500/30 px-2 py-0.5 rounded-full font-bold uppercase tracking-wider">
                            Champion
                          </span>
                        )}
                      </td>
                      <td title={model.error}>
                        <span className={`text-xs px-2 py-0.5 rounded font-mono ${
                          model.status === 'Trained'
                            ? 'text-emerald-400 bg-emerald-500/10'
                            : model.status === 'Failed'
                              ? 'text-red-400 bg-red-500/10'
                              : 'text-amber-400 bg-amber-500/10'
                        }`}>
                          {model.status}
                        </span>
                      </td>
                      <td className="font-mono text-zinc-200">{model.metric?.toFixed(4) ?? 'Pending'}</td>
                      {project.problemType === 'classification' && (
                        <td className="font-mono">{model.accuracy != null ? `${(model.accuracy * 100).toFixed(1)}%` : 'N/A'}</td>
                      )}
                      <td>
                        <div className="flex gap-2">
                          <button
                            disabled={busy || model.status !== 'Trained'}
                            onClick={() => download(name)}
                            className="bg-zinc-800 hover:bg-zinc-700 disabled:opacity-40 text-zinc-200 px-3 py-1.5 rounded-lg text-xs font-semibold transition-all"
                          >
                            Download {name}
                          </button>
                          {project.bestModel !== name && (
                            <button
                              disabled={busy || model.status !== 'Trained' || project.status === 'Training'}
                              onClick={() => champion(name)}
                              className="btn-genesis-primary disabled:opacity-40 px-3 py-1.5 rounded-lg text-xs font-semibold transition-all shadow-md shadow-brand-primary/20"
                            >
                              Set Champion
                            </button>
                          )}
                        </div>
                        {model.error && <p className="text-red-400 text-xs mt-2">{model.error}</p>}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            ) : (
              <div className="text-center py-12 text-zinc-400 space-y-2">
                <Cpu className="w-8 h-8 mx-auto text-zinc-600" />
                <p>No models trained yet. Run model training to populate the registry.</p>
              </div>
            )}
          </section>
        </div>
      )}

      {/* TAB 2: MODEL API & DEPLOYMENT */}
      {activeTab === 'serving' && (
        <div className="space-y-6 animate-fade-in">
          {/* Champion Model & Docker Serving Bundle Card */}
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
            {/* Model Serving Status */}
            <div className="bg-brand-dark-surface border border-brand-dark-border rounded-xl p-5 space-y-4">
              <div className="flex items-center gap-2">
                <Server className="w-5 h-5 text-brand-primary" />
                <h3 className="text-sm font-bold text-zinc-200 uppercase font-mono">Inference Service Status</h3>
              </div>

              {hasChampion ? (
                <div className="space-y-3">
                  <div className="p-3 bg-brand-dark-bg/60 border border-brand-dark-border/40 rounded-xl space-y-2 text-xs">
                    <div className="flex justify-between items-center">
                      <span className="text-zinc-500 font-mono">Champion Model</span>
                      <span className="font-mono font-bold text-emerald-400">{project.bestModel}</span>
                    </div>
                    <div className="flex justify-between items-center">
                      <span className="text-zinc-500 font-mono">Task Type</span>
                      <span className="font-mono text-zinc-300 capitalize">{project.problemType || 'Auto'}</span>
                    </div>
                    <div className="flex justify-between items-center">
                      <span className="text-zinc-500 font-mono">Target Variable</span>
                      <span className="font-mono text-brand-primary font-semibold">{project.targetVariable || 'N/A'}</span>
                    </div>
                    <div className="flex justify-between items-center">
                      <span className="text-zinc-500 font-mono">Service State</span>
                      <span className="inline-flex items-center gap-1.5 font-mono text-emerald-400 font-bold">
                        <span className="w-1.5 h-1.5 rounded-full bg-emerald-400 animate-pulse"></span>
                        Serving Ready
                      </span>
                    </div>
                  </div>
                  <p className="text-[11px] text-zinc-400 leading-normal">
                    Requests to <code>/v1/predict</code> will automatically run prediction against this champion model.
                  </p>
                </div>
              ) : (
                <div className="p-4 bg-amber-500/10 border border-amber-500/20 rounded-xl text-xs text-amber-300 space-y-2">
                  <div className="flex items-center gap-1.5 font-bold">
                    <AlertCircle className="w-4 h-4 shrink-0" />
                    <span>No Champion Model Selected</span>
                  </div>
                  <p className="text-[11px] text-zinc-400">
                    Train and designate a champion model in the Models tab before sending live inference queries.
                  </p>
                </div>
              )}
            </div>

            {/* Standalone Docker Serving Package Download */}
            <div className="bg-brand-dark-surface border border-brand-dark-border rounded-xl p-5 space-y-4 lg:col-span-2 flex flex-col justify-between">
              <div>
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-2">
                    <Download className="w-5 h-5 text-brand-primary" />
                    <h3 className="text-sm font-bold text-zinc-200 uppercase font-mono">
                      Standalone Docker Serving Package
                    </h3>
                  </div>
                  <span className="text-[10px] font-mono bg-violet-500/20 text-brand-primary border border-violet-500/30 px-2 py-0.5 rounded-full font-bold">
                    FastAPI + Docker
                  </span>
                </div>
                <p className="text-xs text-zinc-400 mt-2 leading-relaxed">
                  Export a 100% self-contained deployment bundle containing the serialized champion model (<code>model.pkl</code>),
                  a standalone production FastAPI server (<code>serve.py</code>), <code>Dockerfile</code>, <code>requirements.txt</code>,
                  and a complete <code>README.md</code> with curl examples.
                </p>
              </div>

              {bundleError && (
                <div className="text-xs text-red-400 bg-red-500/10 border border-red-500/30 rounded-lg p-2.5">
                  {bundleError}
                </div>
              )}

              {bundleSuccess && (
                <div className="text-xs text-emerald-400 bg-emerald-500/10 border border-emerald-500/30 rounded-lg p-2.5 flex items-center gap-1.5">
                  <CheckCircle2 className="w-4 h-4 shrink-0" />
                  <span>Docker serving package downloaded successfully!</span>
                </div>
              )}

              <div className="flex items-center justify-between gap-4 pt-3 border-t border-brand-dark-border/40">
                <span className="text-[11px] text-zinc-500 font-mono">
                  Target: Linux AMD64 / Python 3.11 Slim
                </span>
                <button
                  type="button"
                  onClick={handleDownloadServingBundle}
                  disabled={downloadingBundle || !hasChampion}
                  className="flex items-center gap-2 btn-genesis-primary disabled:opacity-40 px-4 py-2 rounded-xl text-xs font-bold transition-all shadow-md shadow-brand-primary/20"
                >
                  {downloadingBundle ? (
                    <>
                      <Loader2 className="w-3.5 h-3.5 animate-spin" />
                      Bundling Zip Package...
                    </>
                  ) : (
                    <>
                      <Download className="w-3.5 h-3.5" />
                      Download Docker Serving Package (.zip)
                    </>
                  )}
                </button>
              </div>
            </div>
          </div>

          {/* Newly Generated API Key Alert Banner */}
          {newlyCreatedKey && (
            <div className="bg-emerald-950/40 border border-emerald-500/40 rounded-xl p-5 space-y-3 animate-fade-in">
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-2">
                  <CheckCircle2 className="w-5 h-5 text-emerald-400" />
                  <h4 className="text-sm font-bold text-white">New API Key Created: {newlyCreatedKey.name}</h4>
                </div>
                <button
                  onClick={() => setNewlyCreatedKey(null)}
                  className="text-xs text-zinc-400 hover:text-zinc-200"
                >
                  Dismiss
                </button>
              </div>
              <p className="text-xs text-emerald-200/80">
                Make sure to copy this key now. For security purposes, this secret key cannot be displayed again.
              </p>
              <div className="flex items-center gap-2 bg-brand-dark-bg p-3 rounded-lg border border-brand-dark-border">
                <code className="text-xs font-mono text-emerald-300 break-all flex-1">
                  {newlyCreatedKey.api_key}
                </code>
                <button
                  onClick={() => copyToClipboard(newlyCreatedKey.api_key, 'key')}
                  className="flex items-center gap-1.5 bg-emerald-600 hover:bg-emerald-500 text-white px-3 py-1.5 rounded-lg text-xs font-semibold shrink-0"
                >
                  {copiedKey ? <Check className="w-3.5 h-3.5" /> : <Copy className="w-3.5 h-3.5" />}
                  {copiedKey ? 'Copied' : 'Copy Key'}
                </button>
              </div>
            </div>
          )}

          {/* API Key Management Section */}
          <div className="bg-brand-dark-surface border border-brand-dark-border rounded-xl p-5 md:p-6 space-y-5">
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 border-b border-brand-dark-border/40 pb-4">
              <div>
                <div className="flex items-center gap-2">
                  <Key className="w-5 h-5 text-brand-primary" />
                  <h3 className="text-base font-bold text-white">API Keys Management</h3>
                </div>
                <p className="text-xs text-zinc-400 mt-1">
                  Authenticate REST inference calls using <code>X-API-Key: aidso_...</code> or Bearer tokens.
                </p>
              </div>

              {/* Create API Key Form */}
              <form onSubmit={handleGenerateKey} className="flex items-center gap-2">
                <input
                  type="text"
                  placeholder="API Key Name (e.g. Production)"
                  value={newKeyName}
                  onChange={(e) => setNewKeyName(e.target.value)}
                  className="bg-brand-dark-bg border border-brand-dark-border rounded-xl px-3 py-1.5 text-xs text-zinc-200 focus:outline-none focus:border-brand-primary"
                  maxLength={50}
                />
                <button
                  type="submit"
                  disabled={generatingKey || !newKeyName.trim()}
                  className="flex items-center gap-1.5 btn-genesis-primary disabled:opacity-40 px-3.5 py-1.5 rounded-xl text-xs font-bold transition-all shadow-sm"
                >
                  {generatingKey ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Key className="w-3.5 h-3.5" />}
                  Generate Key
                </button>
              </form>
            </div>

            {keysError && (
              <div className="text-xs text-red-400 bg-red-500/10 border border-red-500/30 rounded-lg p-2.5">
                {keysError}
              </div>
            )}

            {/* Keys Table */}
            {loadingKeys ? (
              <div className="flex items-center justify-center py-8 text-zinc-400 text-xs gap-2">
                <Loader2 className="w-4 h-4 animate-spin text-brand-primary" />
                Loading API keys...
              </div>
            ) : apiKeys.length > 0 ? (
              <div className="overflow-x-auto border border-brand-dark-border/40 rounded-xl" role="region" aria-label="API keys table" tabIndex={0}>
                <table className="w-full text-left text-xs">
                  <thead className="bg-brand-dark-bg/60 border-b border-brand-dark-border/40 text-zinc-400 font-mono">
                    <tr>
                      <th className="p-3">Name</th>
                      <th className="p-3">Prefix</th>
                      <th className="p-3">Created</th>
                      <th className="p-3">Last Used</th>
                      <th className="p-3">Status</th>
                      <th className="p-3 text-right">Actions</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-brand-dark-border/30 text-zinc-300">
                    {apiKeys.map((k) => (
                      <tr key={k.id} className="hover:bg-brand-dark-bg/20">
                        <td className="p-3 font-semibold font-mono text-zinc-200">{k.name}</td>
                        <td className="p-3 font-mono text-zinc-400">{k.key_prefix}</td>
                        <td className="p-3 font-mono text-zinc-400">
                          {k.created_at ? new Date(k.created_at).toLocaleDateString() : 'N/A'}
                        </td>
                        <td className="p-3 font-mono text-zinc-400">
                          {k.last_used_at ? new Date(k.last_used_at).toLocaleDateString() : 'Never'}
                        </td>
                        <td className="p-3">
                          <span className={`px-2 py-0.5 rounded text-[10px] font-bold uppercase font-mono ${
                            k.revoked
                              ? 'bg-red-500/10 text-red-400 border border-red-500/20'
                              : 'bg-emerald-500/10 text-emerald-400 border border-emerald-500/20'
                          }`}>
                            {k.revoked ? 'Revoked' : 'Active'}
                          </span>
                        </td>
                        <td className="p-3 text-right">
                          {!k.revoked && (
                            <button
                              onClick={() => handleRevokeKey(k.id)}
                              className="text-zinc-500 hover:text-red-400 p-1 rounded transition-colors"
                              title="Revoke key"
                            >
                              <Trash2 className="w-4 h-4" />
                            </button>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <div className="text-center py-6 text-zinc-500 text-xs font-mono">
                No API keys generated yet. Click "Generate Key" above to create an authentication credential.
              </div>
            )}
          </div>

          {/* Live Endpoint & Code Snippets */}
          <div className="bg-brand-dark-surface border border-brand-dark-border rounded-xl p-5 md:p-6 space-y-4">
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
              <div>
                <div className="flex items-center gap-2">
                  <Terminal className="w-5 h-5 text-brand-primary" />
                  <h3 className="text-base font-bold text-white">Live Inference Endpoint & Code Snippets</h3>
                </div>
                <p className="text-xs text-zinc-400 mt-1">
                  Send authenticated HTTP POST payloads to obtain instant inference predictions.
                </p>
              </div>

              {/* Endpoint URL Pill */}
              <div className="flex items-center gap-2 bg-brand-dark-bg border border-brand-dark-border px-3 py-1.5 rounded-xl">
                <span className="text-[10px] font-bold font-mono uppercase bg-emerald-500/15 text-emerald-400 px-1.5 py-0.5 rounded">
                  POST
                </span>
                <span className="text-xs font-mono text-zinc-300 truncate max-w-xs">{endpointUrl}</span>
                <button
                  onClick={() => copyToClipboard(endpointUrl, 'url')}
                  className="text-zinc-400 hover:text-zinc-200 transition-colors"
                  title="Copy Endpoint URL"
                >
                  {copiedUrl ? <Check className="w-3.5 h-3.5 text-emerald-400" /> : <Copy className="w-3.5 h-3.5" />}
                </button>
              </div>
            </div>

            {/* Snippet Tabs */}
            <div className="flex items-center justify-between border-b border-brand-dark-border/40 pt-2">
              <div className="flex gap-2">
                <button
                  type="button"
                  onClick={() => setSnippetTab('curl')}
                  className={`px-3 py-1.5 text-xs font-mono font-semibold transition-all cursor-pointer ${
                    snippetTab === 'curl'
                      ? 'border-b-2 border-brand-primary text-brand-primary font-bold'
                      : 'text-zinc-500 hover:text-zinc-300'
                  }`}
                >
                  cURL
                </button>
                <button
                  type="button"
                  onClick={() => setSnippetTab('python')}
                  className={`px-3 py-1.5 text-xs font-mono font-semibold transition-all cursor-pointer ${
                    snippetTab === 'python'
                      ? 'border-b-2 border-brand-primary text-brand-primary font-bold'
                      : 'text-zinc-500 hover:text-zinc-300'
                  }`}
                >
                  Python
                </button>
                <button
                  type="button"
                  onClick={() => setSnippetTab('js')}
                  className={`px-3 py-1.5 text-xs font-mono font-semibold transition-all cursor-pointer ${
                    snippetTab === 'js'
                      ? 'border-b-2 border-brand-primary text-brand-primary font-bold'
                      : 'text-zinc-500 hover:text-zinc-300'
                  }`}
                >
                  JavaScript
                </button>
              </div>

              <button
                type="button"
                onClick={() => {
                  const snippet = snippetTab === 'curl' ? curlSnippet : snippetTab === 'python' ? pythonSnippet : jsSnippet;
                  copyToClipboard(snippet, 'snippet');
                }}
                className="flex items-center gap-1.5 text-xs text-zinc-400 hover:text-zinc-200 pb-1.5 transition-colors"
              >
                {copiedSnippet ? <Check className="w-3.5 h-3.5 text-emerald-400" /> : <Copy className="w-3.5 h-3.5" />}
                <span>{copiedSnippet ? 'Copied Snippet' : 'Copy Code'}</span>
              </button>
            </div>

            {/* Code Box */}
            <pre className="p-4 bg-brand-dark-bg/80 border border-brand-dark-border rounded-xl font-mono text-xs text-zinc-300 overflow-x-auto">
              <code>{snippetTab === 'curl' ? curlSnippet : snippetTab === 'python' ? pythonSnippet : jsSnippet}</code>
            </pre>
          </div>

          {/* Interactive Test Query Console */}
          <div className="bg-brand-dark-surface border border-brand-dark-border rounded-xl p-5 md:p-6 space-y-4">
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
              <div>
                <div className="flex items-center gap-2">
                  <Play className="w-5 h-5 text-brand-primary" />
                  <h3 className="text-base font-bold text-white">Interactive Test Query Console</h3>
                </div>
                <p className="text-xs text-zinc-400 mt-1">
                  Send a sample JSON test payload directly to the live inference endpoint.
                </p>
              </div>

              <div className="flex items-center gap-3">
                <input
                  type="password"
                  placeholder="X-API-Key (optional if logged in)"
                  value={testApiKey}
                  onChange={(e) => setTestApiKey(e.target.value)}
                  className="bg-brand-dark-bg border border-brand-dark-border rounded-xl px-3 py-1.5 text-xs text-zinc-200 placeholder:text-zinc-600 focus:outline-none focus:border-brand-primary w-56 font-mono"
                />
                <button
                  type="button"
                  onClick={handleRunTestQuery}
                  disabled={testingInference || !hasChampion}
                  className="flex items-center gap-1.5 btn-genesis-primary disabled:opacity-40 px-4 py-1.5 rounded-xl text-xs font-bold transition-all shadow-md shadow-brand-primary/20 shrink-0"
                >
                  {testingInference ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Play className="w-3.5 h-3.5" />}
                  Send Query
                </button>
              </div>
            </div>

            <div className="grid grid-cols-1 lg:grid-cols-2 gap-4 pt-2">
              {/* Payload Editor */}
              <div className="space-y-1.5">
                <div className="flex items-center justify-between text-xs text-zinc-400 font-mono">
                  <span>Request Body (JSON)</span>
                  <button
                    onClick={() => setTestPayload(JSON.stringify({ rows: [sampleRow] }, null, 2))}
                    className="text-brand-primary hover:text-brand-primary text-[11px]"
                  >
                    Reset Sample
                  </button>
                </div>
                <textarea
                  value={testPayload}
                  onChange={(e) => setTestPayload(e.target.value)}
                  rows={9}
                  className="w-full bg-brand-dark-bg border border-brand-dark-border rounded-xl p-3 font-mono text-xs text-zinc-200 focus:outline-none focus:border-brand-primary"
                  spellCheck={false}
                />
              </div>

              {/* Response Viewer */}
              <div className="space-y-1.5">
                <div className="flex items-center justify-between text-xs text-zinc-400 font-mono">
                  <span>Response Output</span>
                  {testLatency != null && (
                    <span className="text-[11px] text-zinc-400">
                      Latency: <strong className="text-emerald-400">{testLatency}ms</strong>
                    </span>
                  )}
                </div>

                <div className="h-[188px] bg-brand-dark-bg border border-brand-dark-border rounded-xl p-3 font-mono text-xs overflow-y-auto">
                  {testingInference ? (
                    <div className="flex items-center justify-center h-full text-zinc-400 gap-2">
                      <Loader2 className="w-4 h-4 animate-spin text-brand-primary" />
                      Executing sandbox inference...
                    </div>
                  ) : testError ? (
                    <div className="text-red-400 space-y-1">
                      <div className="font-bold flex items-center gap-1">
                        <AlertCircle className="w-3.5 h-3.5" />
                        Inference Failed
                      </div>
                      <p className="text-[11px]">{testError}</p>
                    </div>
                  ) : testResponse ? (
                    <pre className="text-emerald-300 whitespace-pre-wrap">
                      {JSON.stringify(testResponse, null, 2)}
                    </pre>
                  ) : (
                    <div className="flex items-center justify-center h-full text-zinc-600 text-[11px] italic">
                      Click "Send Query" to see live model output.
                    </div>
                  )}
                </div>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
