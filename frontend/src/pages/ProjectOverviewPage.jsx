import React from 'react';
import { useProjectStore } from '../store/useProjectStore';
import { ChevronRight, Clock, Server, ArrowRight, CheckCircle2 } from 'lucide-react';
import { Link } from 'react-router-dom';

export default function ProjectOverviewPage() {
  const { getActiveProject } = useProjectStore();
  const project = getActiveProject();

  const isCompleted = project.status === 'Ready for Deployment' || project.status === 'Trained';

  return (
    <div className="space-y-6">
      {/* Header Banner */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 bg-brand-dark-surface p-6 sm:p-7 rounded-3xl border border-brand-dark-border shadow-[0_12px_40px_rgba(0,0,0,0.5)]">
        <div>
          <div className="flex items-center gap-2 mb-2 flex-wrap">
            <span className="text-[11px] uppercase font-mono tracking-widest text-brand-primary bg-brand-primary/10 border border-brand-primary/30 px-2.5 py-0.5 rounded-full font-bold">
              {project.problemType || 'AutoML'}
            </span>
            <span className="text-xs text-zinc-400 font-mono">Target Variable:</span>
            <span className="text-xs font-mono font-bold text-white bg-[#05110d] border border-brand-primary/25 px-2 py-0.5 rounded-full">
              {project.targetVariable}
            </span>
          </div>
          <h1 className="font-dataset-name text-2xl sm:text-3xl text-white font-extrabold tracking-tight">
            {project.name}
          </h1>
        </div>

        <span className={`self-start md:self-auto px-4 py-1.5 rounded-full text-xs font-semibold flex items-center gap-2 ${
          isCompleted
            ? 'bg-brand-primary/10 text-brand-primary border border-brand-primary/30 shadow-[0_0_15px_rgba(139,92,246,0.18)]'
            : 'bg-amber-500/10 text-amber-400 border border-amber-500/30'
        }`}>
          <span className={`w-2 h-2 rounded-full ${isCompleted ? 'bg-brand-primary shadow-[0_0_6px_#8b5cf6]' : 'bg-amber-400 animate-pulse'}`}></span>
          <span>Status: {project.status}</span>
        </span>
      </div>

      {/* Description */}
      <div className="bg-brand-dark-surface p-5 sm:p-6 rounded-2xl border border-brand-dark-border space-y-2">
        <h3 className="text-xs font-mono uppercase tracking-wider text-brand-primary font-bold">Business Objective & Context</h3>
        <p className="text-zinc-300 text-sm leading-relaxed max-w-4xl">
          {project.description || 'Continuous machine learning workflow with automated preprocessing, hyperparameter optimization, and verified model explanations.'}
        </p>
      </div>

      {project.bestMse != null && (
        <div className="p-3.5 bg-brand-primary/10 border border-brand-primary/25 rounded-2xl text-xs font-mono font-bold text-brand-primary flex items-center gap-2">
          <CheckCircle2 className="w-4 h-4 text-brand-primary" />
          <span>Validation Mean Squared Error: {project.bestMse.toFixed(4)}</span>
        </div>
      )}

      {/* Statistics Cards Grid */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4 font-mono">
        <div className="bg-brand-dark-surface p-5 rounded-2xl border border-brand-dark-border text-center hover:border-brand-primary/30 transition-all">
          <p className="text-[11px] text-zinc-400 uppercase font-semibold">Dataset Rows</p>
          <h4 className="text-2xl font-extrabold text-white mt-1.5">{project.rowsCount?.toLocaleString() || '-'}</h4>
        </div>
        <div className="bg-brand-dark-surface p-5 rounded-2xl border border-brand-dark-border text-center hover:border-brand-primary/30 transition-all">
          <p className="text-[11px] text-zinc-400 uppercase font-semibold">Columns Count</p>
          <h4 className="text-2xl font-extrabold text-white mt-1.5">{project.columnsCount || '-'}</h4>
        </div>
        <div className="bg-brand-dark-surface p-5 rounded-2xl border border-brand-dark-border text-center hover:border-brand-primary/30 transition-all">
          <p className="text-[11px] text-zinc-400 uppercase font-semibold">Missing Values</p>
          <h4 className="text-2xl font-extrabold text-amber-400 mt-1.5">{project.missingValuesPct || 0}%</h4>
        </div>
        <div className="bg-brand-dark-surface p-5 rounded-2xl border border-brand-dark-border text-center hover:border-brand-primary/30 transition-all">
          <p className="text-[11px] text-zinc-400 uppercase font-semibold">Champion Model</p>
          <h4 className="text-xl font-extrabold text-brand-primary mt-1.5 truncate">{project.bestModel || 'Pending'}</h4>
        </div>
      </div>

      {/* Two Columns: Quick Model Info & Timeline */}
      <div className="grid grid-cols-1 xl:grid-cols-3 gap-6">

        {/* Model state */}
        <div className="xl:col-span-1 space-y-4">
          <div className="bg-brand-dark-surface border border-brand-dark-border rounded-2xl p-5 sm:p-6 space-y-4">
            <h3 className="text-sm font-bold text-white border-b border-brand-dark-border/40 pb-3 flex items-center gap-2">
              <Server className="w-4 h-4 text-brand-primary" />
              <span>Deployment & Champion Specs</span>
            </h3>

            <div className="space-y-3.5 text-sm">
              <div className="flex justify-between items-center">
                <span className="text-zinc-400 text-xs">Champion Model</span>
                <span className="font-bold text-brand-primary font-mono text-sm">{project.bestModel || 'Not Selected'}</span>
              </div>
              {project.bestF1 != null && (
                <div className="flex justify-between items-center">
                  <span className="text-zinc-400 text-xs">Weighted F1 Score</span>
                  <span className="font-extrabold text-brand-primary font-mono text-sm">{project.bestF1.toFixed(4)}</span>
                </div>
              )}
              {project.bestAccuracy != null && (
                <div className="flex justify-between items-center">
                  <span className="text-zinc-400 text-xs">Test Accuracy</span>
                  <span className="font-semibold text-white font-mono text-sm">{(project.bestAccuracy * 100).toFixed(1)}%</span>
                </div>
              )}
              <div className="flex justify-between items-center">
                <span className="text-zinc-400 text-xs">Class Balancing</span>
                <span className="text-zinc-200 font-mono text-xs">{project.balancingMethod || 'Default'}</span>
              </div>
              <div className="flex justify-between items-center">
                <span className="text-zinc-400 text-xs">Models Tested</span>
                <span className="text-zinc-200 font-mono text-xs">{project.modelsTestedCount || 0} variants</span>
              </div>
            </div>

            <div className="pt-3 border-t border-brand-dark-border/40">
              <Link
                to="/registry"
                className="w-full btn-genesis-primary py-2.5 px-4 text-xs font-bold flex items-center justify-center gap-2"
              >
                <span>Model Registry & Serving API</span>
                <ArrowRight className="w-3.5 h-3.5 text-white" />
              </Link>
            </div>
          </div>
        </div>

        {/* Milestone timeline */}
        <div className="xl:col-span-2 space-y-4">
          <div className="bg-brand-dark-surface border border-brand-dark-border rounded-2xl p-5 sm:p-6 space-y-4">
            <div className="flex items-center justify-between border-b border-brand-dark-border/40 pb-3">
              <h3 className="text-sm font-bold text-white flex items-center gap-2">
                <Clock className="w-4 h-4 text-brand-primary" />
                <span>Recent Audit Milestones</span>
              </h3>
              <Link to="/timeline" className="text-xs text-brand-primary hover:underline flex items-center gap-0.5 font-semibold">
                Full timeline
                <ChevronRight className="w-3.5 h-3.5" />
              </Link>
            </div>

            <div className="space-y-4 relative before:absolute before:inset-y-1 before:left-3.5 before:w-0.5 before:bg-brand-primary/20 pl-1">
              {(project.timeline || []).slice(0, 4).map((evt, i) => (
                <div key={i} className="flex gap-4 relative group">
                  <div className="w-7 h-7 rounded-full bg-brand-dark-surface border border-brand-primary/30 flex items-center justify-center text-xs font-bold z-10 shadow-[0_0_8px_rgba(139,92,246,0.2)]">
                    <span className={`w-2 h-2 rounded-full ${
                      evt.type === 'success' ? 'bg-brand-primary' : evt.type === 'warning' ? 'bg-amber-400' : 'bg-brand-primary'
                    }`} />
                  </div>
                  <div className="flex-1 min-w-0">
                    <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-1 sm:gap-2">
                      <h4 className="text-sm font-semibold text-white">{evt.title}</h4>
                      <span className="text-[10px] font-mono text-zinc-400 whitespace-nowrap">{evt.time}</span>
                    </div>
                    <p className="text-xs text-zinc-400 mt-0.5 leading-relaxed">{evt.desc}</p>
                  </div>
                </div>
              ))}
            </div>
          </div>
        </div>

      </div>
    </div>
  );
}
