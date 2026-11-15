import React from 'react';
import { useNavigate, Link } from 'react-router-dom';
import { useProjectStore } from '../store/useProjectStore';
import { Plus, CheckCircle2, ArrowRight, Activity, Cpu, Database, ShieldCheck, Layers } from 'lucide-react';

export default function DashboardPage() {
  const navigate = useNavigate();
  const { projects, setActiveProjectId } = useProjectStore();

  const totalProjects = projects.length;
  const totalModels = projects.reduce((acc, p) => acc + (p.modelsTestedCount || 0), 0);
  const activeJobs = projects.filter(p => p.status === 'Training').length;

  return (
    <div className="space-y-8">
      {/* GenesisFX + Stitch Inspired Hero Showcase */}
      <div className="relative overflow-hidden rounded-3xl bg-gradient-to-b from-brand-dark-card via-brand-dark-surface to-brand-dark-bg border border-brand-primary/25 p-6 sm:p-10 shadow-[0_16px_50px_rgba(0,0,0,0.6)]">
        {/* Ambient Top Glow */}
        <div className="absolute -top-24 left-1/2 -translate-x-1/2 w-96 h-48 bg-brand-primary/15 rounded-full blur-3xl pointer-events-none"></div>

        <div className="relative z-10 max-w-3xl space-y-4">
          <div className="flex flex-wrap items-center gap-2">
            <span className="px-2.5 py-0.5 rounded-full bg-brand-primary/15 border border-brand-primary/30 text-xs font-semibold text-brand-primary font-mono tracking-wide">
              AUTONOMOUS MLOPS TERMINAL // SYS_VER 4.19
            </span>
            <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full bg-brand-dark-card/80 border border-brand-dark-border text-xs text-zinc-300 font-mono">
              <span className="genesis-beacon"></span>
              Cluster us-east-4
            </span>
            <span className="hidden sm:inline-flex px-2.5 py-0.5 rounded-full bg-brand-dark-card/80 border border-brand-dark-border text-xs text-zinc-300 font-mono">
              Latency 0.38ms
            </span>
          </div>

          <h1 className="text-3xl sm:text-5xl font-display font-extrabold text-white tracking-tight leading-tight">
            Automated Data Science <span className="gradient-text-pink-violet">Platform</span>
          </h1>

          <p className="text-sm sm:text-base text-zinc-300 leading-relaxed max-w-2xl">
            Orchestration runtime running at optimal load. Profile distributions, engineer calculated transformations, run isolated Optuna HPO, and deploy containerized models with audited telemetry.
          </p>

          <div className="flex flex-wrap items-center gap-3 pt-2">
            <Link
              to="/create-project"
              className="btn-genesis-primary px-6 py-3 text-sm flex items-center gap-2 cursor-pointer"
            >
              <Plus className="w-4 h-4 text-white" />
              <span>Create Project</span>
            </Link>

            <Link
              to="/settings"
              className="btn-genesis-secondary px-5 py-3 text-sm flex items-center gap-2 cursor-pointer"
            >
              <Activity className="w-4 h-4 text-brand-primary" />
              <span>System Telemetry</span>
            </Link>
          </div>
        </div>

        {/* Decorative GenesisFX Style Blurred Gradient Sphere & Telemetry Indicators */}
        <div className="hidden lg:flex absolute right-10 top-1/2 -translate-y-1/2 items-center gap-6 pointer-events-none">
          <div className="flex flex-col items-center">
            <div className="blurred-sphere w-24 h-24 rounded-full relative group shadow-[0_0_36px_rgba(139,92,246,0.5)]">
              <div className="absolute inset-2 rounded-full border border-white/20"></div>
            </div>
            <span className="text-[10px] font-mono uppercase tracking-widest text-violet-300 mt-2 font-semibold">Mesh Core</span>
          </div>
          <div className="flex items-end gap-1.5 opacity-80">
            <div className="w-2 h-8 rounded-full bg-brand-primary/30"></div>
            <div className="w-2 h-14 rounded-full bg-brand-primary/100"></div>
            <div className="w-2 h-20 rounded-full bg-brand-primary/70"></div>
            <div className="w-2 h-28 rounded-full bg-brand-primary shadow-[0_0_12px_#8b5cf6]"></div>
            <div className="w-2 h-16 rounded-full bg-brand-primary/60"></div>
            <div className="w-2 h-24 rounded-full bg-brand-primary/80"></div>
          </div>
        </div>
      </div>

      {/* GenesisFX Metric Cards Row */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        {/* Card 1: Active Projects */}
        <div className="bg-brand-dark-surface p-5 rounded-2xl border border-brand-dark-border flex flex-col justify-between hover:border-brand-primary/40 transition-all shadow-lg group">
          <div className="flex items-center justify-between">
            <span className="text-xs font-mono uppercase tracking-wider text-zinc-400 font-semibold">Active Workspaces</span>
            <div className="p-2 rounded-xl bg-brand-primary/10 text-brand-primary border border-brand-primary/25 group-hover:scale-110 transition-transform">
              <Layers className="w-4 h-4" />
            </div>
          </div>
          <div className="mt-4">
            <h3 className="text-3xl font-extrabold text-white font-display tracking-tight">{totalProjects}</h3>
            <div className="flex items-center gap-1.5 mt-2 text-xs text-brand-primary font-semibold">
              <span>● Production Ready</span>
            </div>
          </div>
        </div>

        {/* Card 2: Trained Models */}
        <div className="bg-brand-dark-surface p-5 rounded-2xl border border-brand-dark-border flex flex-col justify-between hover:border-brand-primary/40 transition-all shadow-lg group">
          <div className="flex items-center justify-between">
            <span className="text-xs font-mono uppercase tracking-wider text-zinc-400 font-semibold">Trained Models</span>
            <div className="p-2 rounded-xl bg-brand-primary/10 text-brand-primary border border-brand-primary/25 group-hover:scale-110 transition-transform">
              <Cpu className="w-4 h-4" />
            </div>
          </div>
          <div className="mt-4">
            <h3 className="text-3xl font-extrabold text-white font-display tracking-tight">{totalModels}</h3>
            <div className="flex items-center gap-1.5 mt-2 text-xs text-zinc-300 font-medium">
              <span className="px-1.5 py-0.5 rounded bg-white/[0.06] text-[10px] font-mono text-brand-primary">4 Families</span>
              <span className="text-zinc-400">Optuna HPO</span>
            </div>
          </div>
        </div>

        {/* Card 3: Compute Queue */}
        <div className="bg-brand-dark-surface p-5 rounded-2xl border border-brand-dark-border flex flex-col justify-between hover:border-brand-primary/40 transition-all shadow-lg group">
          <div className="flex items-center justify-between">
            <span className="text-xs font-mono uppercase tracking-wider text-zinc-400 font-semibold">Compute Sandbox</span>
            <div className="p-2 rounded-xl bg-brand-primary/10 text-brand-primary border border-brand-primary/25 group-hover:scale-110 transition-transform">
              <Activity className="w-4 h-4" />
            </div>
          </div>
          <div className="mt-4">
            <h3 className="text-2xl font-bold text-white font-display flex items-center gap-2">
              <span className="genesis-beacon"></span>
              {activeJobs > 0 ? `${activeJobs} Active Jobs` : 'Queue Idle'}
            </h3>
            <p className="mt-2 text-xs text-zinc-400 font-mono">
              Docker Isolated • Non-Root
            </p>
          </div>
        </div>

        {/* Card 4: Architecture */}
        <div className="bg-brand-dark-surface p-5 rounded-2xl border border-brand-dark-border flex flex-col justify-between hover:border-brand-primary/40 transition-all shadow-lg group">
          <div className="flex items-center justify-between">
            <span className="text-xs font-mono uppercase tracking-wider text-zinc-400 font-semibold">Security & Storage</span>
            <div className="p-2 rounded-xl bg-brand-primary/10 text-brand-primary border border-brand-primary/25 group-hover:scale-110 transition-transform">
              <ShieldCheck className="w-4 h-4" />
            </div>
          </div>
          <div className="mt-4">
            <h3 className="text-xl font-bold text-white font-display truncate">PostgreSQL & S3</h3>
            <p className="mt-2 text-xs text-brand-primary font-semibold flex items-center gap-1">
              <CheckCircle2 className="w-3.5 h-3.5" />
              <span>Quarantine & ClamAV Active</span>
            </p>
          </div>
        </div>
      </div>

      {/* Projects Grid Section */}
      <div className="space-y-4">
        <div className="flex items-center justify-between">
          <div>
            <h2 className="text-xl font-display font-bold text-white">Active Projects</h2>
            <p className="text-xs text-zinc-400">Select a project to explore datasets, train pipelines, or test inference.</p>
          </div>
          <span className="text-xs font-mono text-brand-primary font-semibold px-2.5 py-1 rounded-full bg-brand-primary/10 border border-brand-primary/25">
            {totalProjects} {totalProjects === 1 ? 'Project' : 'Projects'}
          </span>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {projects.length > 0 ? (
            projects.map((p) => {
              const isCompleted = p.status === 'Ready for Deployment' || p.status === 'Trained';
              const isTraining = p.status === 'Training';

              return (
                <div
                  key={p.id}
                  className="bg-brand-dark-surface border border-brand-dark-border hover:border-brand-primary/40 rounded-2xl p-6 flex flex-col justify-between transition-all group hover:shadow-[0_12px_40px_rgba(0,0,0,0.5)] hover:shadow-[#8b5cf6]/5"
                >
                  <div className="space-y-4">
                    {/* Card Header */}
                    <div className="flex items-start justify-between gap-3">
                      <div>
                        <h3 className="font-dataset-name text-lg text-white group-hover:text-brand-primary transition-colors font-bold">
                          {p.name}
                        </h3>
                        <div className="flex items-center gap-2 mt-1">
                          <span className="text-xs font-mono text-zinc-400">Target: <strong className="text-zinc-200">{p.targetVariable}</strong></span>
                          <span className="text-zinc-600">•</span>
                          <span className="text-[10px] font-mono uppercase px-2 py-0.5 rounded-full bg-white/[0.05] text-zinc-300 border border-white/10 font-semibold">
                            {p.problemType || 'auto'}
                          </span>
                        </div>
                      </div>

                      <span className={`px-2.5 py-1 rounded-full text-xs font-semibold flex items-center gap-1.5 ${
                        isCompleted
                          ? 'bg-brand-primary/10 text-brand-primary border border-brand-primary/30 shadow-[0_0_10px_rgba(139,92,246,0.15)]'
                          : isTraining
                            ? 'bg-amber-500/10 text-amber-400 border border-amber-500/30'
                            : 'bg-zinc-500/10 text-zinc-300 border border-zinc-500/20'
                      }`}>
                        <span className={`w-1.5 h-1.5 rounded-full ${isCompleted ? 'bg-brand-primary' : isTraining ? 'bg-amber-400 animate-pulse' : 'bg-zinc-400'}`}></span>
                        {p.status}
                      </span>
                    </div>

                    {/* Description */}
                    <p className="text-xs sm:text-sm text-zinc-400 leading-relaxed line-clamp-2">
                      {p.description || 'Continuous machine learning workflow with automated preprocessing and model evaluation.'}
                    </p>

                    {/* Summary Specs */}
                    <div className="grid grid-cols-3 gap-2.5 pt-3 border-t border-brand-dark-border/40 text-center font-mono">
                      <div className="bg-brand-dark-card/60 p-2.5 rounded-xl border border-brand-dark-border/40">
                        <span className="text-[10px] text-zinc-400 uppercase font-semibold">Rows</span>
                        <p className="text-sm font-bold text-white mt-0.5">{p.rowsCount?.toLocaleString() || '-'}</p>
                      </div>
                      <div className="bg-brand-dark-card/60 p-2.5 rounded-xl border border-brand-dark-border/40">
                        <span className="text-[10px] text-zinc-400 uppercase font-semibold">Features</span>
                        <p className="text-sm font-bold text-white mt-0.5">{p.columnsCount || '-'}</p>
                      </div>
                      <div className="bg-brand-dark-card/60 p-2.5 rounded-xl border border-brand-dark-border/40">
                        <span className="text-[10px] text-zinc-400 uppercase font-semibold">Champion</span>
                        <p className="text-sm font-bold text-brand-primary mt-0.5 truncate">{p.bestModel || 'Pending'}</p>
                      </div>
                    </div>

                    {/* Model score */}
                    {(p.problemType === 'regression' ? p.bestMse : p.bestF1) != null && (
                      <div className="flex items-center justify-between text-xs bg-brand-primary/10 border border-brand-primary/25 p-3 rounded-xl">
                        <div className="flex items-center gap-1.5 text-brand-primary font-bold">
                          <CheckCircle2 className="w-4 h-4" />
                          <span>{p.problemType === 'regression' ? 'Validation MSE' : 'Validation Weighted F1'}</span>
                        </div>
                        <span className="font-mono font-extrabold text-brand-primary text-sm">
                          {p.problemType === 'regression' ? p.bestMse?.toFixed(4) : p.bestF1?.toFixed(4)}
                        </span>
                      </div>
                    )}
                  </div>

                  {/* Card Actions */}
                  <div className="mt-5 pt-3 border-t border-brand-dark-border/40 flex items-center justify-between">
                    <button
                      onClick={() => {
                        setActiveProjectId(p.id);
                        navigate('/overview');
                      }}
                      className="w-full btn-genesis-secondary py-2.5 px-4 text-xs font-bold flex items-center justify-center gap-2 cursor-pointer group-hover:border-brand-primary/40"
                    >
                      <span>Open Workspace</span>
                      <ArrowRight className="w-3.5 h-3.5 text-brand-primary" />
                    </button>
                  </div>
                </div>
              );
            })
          ) : (
            <div className="col-span-2 bg-brand-dark-surface border border-brand-dark-border border-dashed rounded-3xl p-12 text-center flex flex-col items-center justify-center space-y-4">
              <div className="p-4 rounded-2xl bg-brand-primary/10 border border-brand-primary/25 text-brand-primary">
                <Database className="w-8 h-8" />
              </div>
              <div className="space-y-1.5 max-w-sm">
                <h3 className="text-white font-bold text-base">No active projects</h3>
                <p className="text-xs text-zinc-400 leading-relaxed">
                  Upload a CSV dataset to launch automated profiling, feature engineering, and model tournaments.
                </p>
              </div>
              <Link
                to="/create-project"
                className="btn-genesis-primary px-5 py-2.5 text-xs font-bold flex items-center gap-2 mt-2"
              >
                <Plus className="w-4 h-4 text-white" />
                <span>Initialize First Project</span>
              </Link>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
