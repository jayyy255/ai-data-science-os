import React, { useState } from 'react';
import { useNavigate, Link } from 'react-router-dom';
import { useProjectStore } from '../store/useProjectStore';
import { ArrowLeft, Upload, FileCode, CheckCircle2, RefreshCw, AlertCircle, Sparkles, ShieldCheck } from 'lucide-react';

export default function CreateProjectPage() {
  const navigate = useNavigate();
  const createProject = useProjectStore((state) => state.createProject);

  const [projectName, setProjectName] = useState('');
  const [targetVariable, setTargetVariable] = useState('');
  const [description, setDescription] = useState('');
  const [problemType, setProblemType] = useState('auto');
  const [file, setFile] = useState(null);
  const [uploading, setUploading] = useState(false);
  const [completed, setCompleted] = useState(false);

  const handleFileChange = (e) => {
    const selectedFile = e.target.files[0];
    if (selectedFile) {
      setFile(selectedFile);
      setCompleted(true);
    }
  };

  const [error, setError] = useState('');
  const handleSubmit = async (e) => {
    e.preventDefault();
    if (!file) return;
    setUploading(true); setError('');
    try {
      await createProject(projectName, targetVariable, description, file, problemType);
      navigate('/overview');
    } catch (err) { setError(err.response?.data?.detail || err.message); }
    finally { setUploading(false); }
  };

  return (
    <div className="max-w-3xl mx-auto space-y-6">
      {/* Header */}
      <div className="flex items-center gap-3.5">
        <Link 
          to="/"
          className="p-2.5 btn-genesis-secondary rounded-full cursor-pointer"
          title="Back to Dashboard"
        >
          <ArrowLeft className="w-4 h-4 text-brand-primary" />
        </Link>
        <div>
          <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-brand-primary/10 border border-brand-primary/25 text-[11px] font-semibold text-brand-primary mb-1">
            <span className="genesis-beacon"></span>
            <span>Workspace Provisioning</span>
          </div>
          <h1 className="text-2xl sm:text-3xl font-display font-extrabold text-white tracking-tight">
            Initialize New AI Project
          </h1>
          <p className="text-xs sm:text-sm text-zinc-400">
            Upload your dataset for private quarantine, automated ClamAV scanning, and isolated profiling.
          </p>
        </div>
      </div>

      {/* Main Form Card */}
      <form onSubmit={handleSubmit} className="bg-brand-dark-surface border border-brand-dark-border rounded-3xl p-6 sm:p-8 space-y-6 shadow-[0_20px_60px_rgba(0,0,0,0.6)]">
        {error && (
          <div role="alert" className="p-3.5 rounded-2xl border border-red-500/30 bg-red-950/20 text-red-300 text-sm flex items-center gap-2.5">
            <AlertCircle className="w-4 h-4 text-red-400 flex-shrink-0" />
            <span>{error}</span>
          </div>
        )}

        {/* Project Details */}
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <div className="space-y-1.5">
            <label htmlFor="project-name" className="text-xs font-semibold text-zinc-300">Project Name</label>
            <input
              type="text"
              id="project-name"
              value={projectName}
              onChange={(e) => setProjectName(e.target.value)}
              className="w-full bg-brand-dark-surface border border-white/10 focus:border-brand-primary focus:ring-2 focus:ring-[#8b5cf6]/20 outline-none py-2.5 px-4 rounded-xl text-sm font-medium transition-all"
              placeholder="e.g. Customer Churn Prediction"
              required
            />
          </div>

          <div className="space-y-1.5">
            <label htmlFor="target-variable" className="text-xs font-semibold text-zinc-300">Target Variable Column</label>
            <input
              type="text"
              id="target-variable"
              value={targetVariable}
              onChange={(e) => setTargetVariable(e.target.value)}
              className="w-full bg-brand-dark-surface border border-white/10 focus:border-brand-primary focus:ring-2 focus:ring-[#8b5cf6]/20 outline-none py-2.5 px-4 rounded-xl text-sm font-mono font-medium transition-all"
              placeholder="e.g. churned"
              required
            />
          </div>
        </div>

        {/* Problem Type Selector */}
        <div className="space-y-1.5">
          <label className="text-xs font-semibold text-zinc-300">Problem Type</label>
          <select 
            aria-label="Problem type" 
            value={problemType} 
            onChange={event => setProblemType(event.target.value)} 
            className="w-full bg-brand-dark-surface border border-white/10 focus:border-brand-primary focus:ring-2 focus:ring-[#8b5cf6]/20 rounded-xl p-3 text-sm text-zinc-200 outline-none"
          >
            <option value="auto">Automated Detection (Infer from target column distribution)</option>
            <option value="classification">Classification (Predict discrete category / classes)</option>
            <option value="regression">Regression (Predict continuous numeric quantity)</option>
          </select>
        </div>

        {/* Business Goal Description */}
        <div className="space-y-1.5">
          <label htmlFor="project-description" className="text-xs font-semibold text-zinc-300">Business Objective / Description</label>
          <textarea
            value={description}
            id="project-description"
            onChange={(e) => setDescription(e.target.value)}
            rows={3}
            className="w-full bg-brand-dark-surface border border-white/10 focus:border-brand-primary focus:ring-2 focus:ring-[#8b5cf6]/20 outline-none py-2.5 px-4 rounded-xl text-sm font-medium transition-all leading-relaxed"
            placeholder="Describe the target business goals and evaluation criteria..."
          />
        </div>

        {/* File Drag & Drop Zone */}
        <div className="space-y-2">
          <label className="text-xs font-semibold text-zinc-300">Dataset Upload (CSV)</label>
          <div className="border-2 border-dashed border-brand-primary/25 hover:border-brand-primary/60 rounded-2xl p-8 flex flex-col items-center justify-center text-center bg-brand-dark-surface/50 relative transition-all group">
            <input
              type="file"
              id="dataset-upload"
              accept=".csv"
              onChange={handleFileChange}
              className="absolute inset-0 w-full h-full opacity-0 cursor-pointer"
              disabled={uploading}
            />
            
            {!file ? (
              <div className="space-y-3">
                <div className="p-3.5 rounded-2xl bg-brand-primary/10 border border-brand-primary/25 text-brand-primary inline-block shadow-[0_0_15px_rgba(139,92,246,0.2)] group-hover:scale-110 transition-transform">
                  <Upload className="w-7 h-7" />
                </div>
                <div>
                  <p className="text-sm font-bold text-white">Drag & drop your CSV file here, or click to browse</p>
                  <p className="text-xs text-zinc-400 mt-1">Direct signed upload • ClamAV stream scanned • Max 50 MB</p>
                </div>
              </div>
            ) : (
              <div className="w-full space-y-4">
                <div className="flex items-center gap-3.5 bg-brand-dark-surface p-3.5 rounded-2xl border border-brand-primary/30 text-left">
                  <div className="p-2.5 rounded-xl bg-brand-primary/10 text-brand-primary border border-brand-primary/25">
                    <FileCode className="w-5 h-5" />
                  </div>
                  <div className="flex-1 min-w-0">
                    <p className="text-sm font-bold text-white truncate">{file.name}</p>
                    <p className="text-xs text-brand-primary font-mono">{(file.size / (1024 * 1024)).toFixed(2)} MB</p>
                  </div>
                  
                  {uploading && (
                    <RefreshCw className="w-5 h-5 text-brand-primary animate-spin" />
                  )}
                  {completed && !uploading && (
                    <CheckCircle2 className="w-5 h-5 text-brand-primary" />
                  )}
                </div>

                {uploading && (
                  <p role="status" className="text-xs text-brand-primary font-semibold flex items-center justify-center gap-2">
                    <RefreshCw className="w-3.5 h-3.5 animate-spin" />
                    <span>Uploading through quarantine and profiling in sandbox...</span>
                  </p>
                )}

                {completed && !uploading && (
                  <p className="text-xs text-brand-primary font-semibold flex items-center justify-center gap-1.5">
                    <CheckCircle2 className="w-4 h-4" />
                    <span>Dataset selected. Click 'Initialize Project' to proceed.</span>
                  </p>
                )}
              </div>
            )}
          </div>
        </div>

        {/* Action Controls */}
        <div className="flex flex-col sm:flex-row items-stretch sm:items-center gap-4 justify-between pt-4 border-t border-brand-dark-border/40">
          <div className="flex items-center gap-2 text-xs text-zinc-400 font-mono">
            <ShieldCheck className="w-4 h-4 text-brand-primary" />
            <span>Zero-trust isolated container execution.</span>
          </div>

          <div className="flex items-center gap-3">
            <Link
              to="/"
              className="btn-genesis-secondary px-5 py-2.5 text-xs font-bold cursor-pointer"
            >
              Cancel
            </Link>
            <button
              type="submit"
              id="project-submit"
              disabled={!file || uploading}
              className={`
                btn-genesis-primary px-6 py-2.5 text-xs font-bold flex items-center gap-2 cursor-pointer
                ${(!file || uploading) ? 'opacity-50 cursor-not-allowed shadow-none' : ''}
              `}
            >
              {uploading ? (
                <>
                  <RefreshCw className="w-3.5 h-3.5 animate-spin text-white" />
                  <span>Processing...</span>
                </>
              ) : (
                <>
                  <Sparkles className="w-3.5 h-3.5 text-white" />
                  <span>Initialize Project</span>
                </>
              )}
            </button>
          </div>
        </div>
      </form>
    </div>
  );
}
