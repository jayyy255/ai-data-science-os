import React, { useState, useEffect } from 'react';
import api, { errorMessage } from '../api';
import { Server, ShieldCheck, RefreshCw } from 'lucide-react';

export default function SettingsPage() {
  const [system, setSystem] = useState(null);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(true);

  const fetchSystem = () => {
    setLoading(true);
    api.get('/system')
      .then(r => setSystem(r.data))
      .catch(e => setError(errorMessage(e)))
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    fetchSystem();
  }, []);

  return (
    <div className="space-y-8 max-w-4xl pb-12">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <div className="flex items-center gap-3 mb-2">
            <span className="genesis-badge-mint">
              <span className="genesis-beacon"></span>
              Platform Infrastructure & Health
            </span>
          </div>
          <h1 className="text-3xl font-display font-bold text-white tracking-tight">System Status</h1>
          <p className="text-sm text-zinc-400 mt-1">
            Real-time diagnostics, sandbox engine status, and database cluster telemetry.
          </p>
        </div>

        <button
          onClick={fetchSystem}
          disabled={loading}
          className="btn-genesis-secondary px-4 py-2 text-xs font-semibold flex items-center gap-2 self-start cursor-pointer"
        >
          <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} />
          Refresh Diagnostics
        </button>
      </div>

      {error && (
        <div role="alert" className="p-4 rounded-xl bg-red-500/10 border border-red-500/20 text-red-400 text-sm font-medium">
          {error}
        </div>
      )}

      {/* Main Status Container */}
      <div className="bg-brand-dark-surface border border-brand-dark-border rounded-2xl p-6 sm:p-8 space-y-6 shadow-xl">
        <div className="flex items-center justify-between border-b border-brand-dark-border/40 pb-4">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-xl bg-brand-primary/10 border border-brand-primary/25 flex items-center justify-center text-brand-primary">
              <Server className="w-5 h-5" />
            </div>
            <div>
              <h2 className="text-base font-display font-bold text-white">Runtime Subsystems</h2>
              <p className="text-xs text-zinc-400">ADS backend microservices & sandbox executors</p>
            </div>
          </div>

          <div className="flex items-center gap-2">
            <span className="genesis-beacon"></span>
            <span className="text-xs font-mono font-bold text-brand-primary">Operational</span>
          </div>
        </div>

        {system ? (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {Object.entries(system).map(([key, value]) => {
              const isHealthy = value !== null && value !== 'No heartbeat received';
              return (
                <div
                  key={key}
                  className="bg-brand-dark-bg/60 border border-brand-dark-border/60 rounded-xl p-4 flex flex-col justify-between space-y-2"
                >
                  <div className="flex items-center justify-between">
                    <span className="text-xs font-mono text-zinc-400 uppercase tracking-wider">
                      {key.replaceAll('_', ' ')}
                    </span>
                    <span
                      className={`w-2 h-2 rounded-full ${isHealthy ? 'bg-brand-primary shadow-[0_0_6px_#8b5cf6]' : 'bg-amber-400'}`}
                    />
                  </div>
                  <div className="text-sm font-bold font-mono text-zinc-100 truncate">
                    {value ?? 'No heartbeat received'}
                  </div>
                </div>
              );
            })}
          </div>
        ) : (
          <div className="py-12 text-center text-zinc-500 font-mono text-sm flex items-center justify-center gap-3">
            <RefreshCw className="w-4 h-4 animate-spin text-brand-primary" />
            Inspecting subsystem heartbeats...
          </div>
        )}

        {/* Security & Isolation Summary Banner */}
        <div className="p-4 rounded-xl bg-gradient-to-r from-brand-primary/10 to-transparent border border-brand-primary/25 flex items-center gap-3.5">
          <ShieldCheck className="w-6 h-6 text-brand-primary shrink-0" />
          <div className="text-xs space-y-0.5">
            <span className="font-bold text-white block">AST AST/Static-Analysis Isolated Sandbox Active</span>
            <span className="text-zinc-400">Untrusted execution environments strictly quarantined from host storage and sockets.</span>
          </div>
        </div>
      </div>
    </div>
  );
}
