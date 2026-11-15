import React from 'react';
import { Link } from 'react-router-dom';
import ThemeToggle from '../components/ThemeToggle';
import { useProjectStore } from '../store/useProjectStore';
import { 
  BrainCircuit, ArrowRight, Zap, Shield, Cpu, Activity, 
  Terminal, Sparkles, CheckCircle2, RefreshCw, BarChart2, 
  Layers, Lock, Database
} from 'lucide-react';

export default function LandingPage() {
  const currentUser = useProjectStore((state) => state.currentUser);

  return (
    <div className="min-h-screen font-body antialiased">
      {/* Fixed Sticky Header */}
      <header className="fixed top-0 w-full z-50 bg-brand-dark-surface/85 backdrop-blur-xl border-b border-brand-dark-border/40 shadow-sm">
        <div className="h-16 max-w-7xl mx-auto px-6 lg:px-12 flex items-center justify-between">
          {/* Logo */}
          <Link to="/" className="flex items-center gap-3 group">
            <div className="w-9 h-9 rounded-xl bg-primary text-white flex items-center justify-center font-display font-black text-sm tracking-tight shadow-md group-hover:scale-105 transition-transform">
              ADS
            </div>
            <div className="flex flex-col">
              <span className="font-display font-bold text-base tracking-tight text-white leading-tight">
                Automated Data Science
              </span>
              <span className="text-[10px] font-mono uppercase text-zinc-400 tracking-wider">
                Platform v4.19
              </span>
            </div>
          </Link>

          {/* Navigation Links */}
          <nav className="hidden md:flex items-center gap-8 text-sm font-medium">
            <a href="#platform" className="text-primary font-semibold">Platform</a>
            <a href="#console-preview" className="text-zinc-400 hover:text-white transition-colors">Engines &amp; Console</a>
            <a href="#benchmarks" className="text-zinc-400 hover:text-white transition-colors">Benchmarks</a>
            <a href="#architecture" className="text-zinc-400 hover:text-white transition-colors">Architecture</a>
          </nav>

          {/* Right Controls */}
          <div className="flex items-center gap-3">
            <ThemeToggle />

            {currentUser ? (
              <Link
                to="/"
                className="btn-genesis-primary px-5 py-2 text-xs font-bold inline-flex items-center gap-1.5"
              >
                <span>Open Console</span>
                <ArrowRight className="w-3.5 h-3.5 text-white" />
              </Link>
            ) : (
              <>
                <Link
                  to="/login"
                  className="hidden sm:inline-flex text-xs font-medium text-zinc-300 hover:text-white px-3 py-1.5 transition-colors"
                >
                  Sign In
                </Link>
                <Link
                  to="/login"
                  className="btn-genesis-primary px-5 py-2 text-xs font-bold inline-flex items-center gap-1.5"
                >
                  <span>Launch Engine</span>
                  <Zap className="w-3.5 h-3.5 text-white" />
                </Link>
              </>
            )}
          </div>
        </div>
      </header>

      {/* Main Landing Content */}
      <main className="w-full pt-16" id="platform">
        {/* Top Ambient Glow Field */}
        <div className="relative w-full overflow-hidden">
          <div className="absolute -top-40 left-1/2 -translate-x-1/2 w-[850px] h-[450px] bg-gradient-to-tr from-secondary/20 via-primary/25 to-transparent blur-3xl pointer-events-none rounded-full"></div>

          {/* Section 1: Hero Stage */}
          <section className="relative max-w-7xl mx-auto px-6 lg:px-12 pt-12 pb-20">
            <div className="flex flex-col items-center text-center max-w-4xl mx-auto mb-14">
              {/* Telemetry Status Pill */}
              <div className="inline-flex items-center gap-2 px-3.5 py-1.5 rounded-full bg-brand-dark-surface border border-brand-dark-border shadow-sm mb-6">
                <span className="w-2 h-2 rounded-full bg-primary animate-pulse"></span>
                <span className="font-code-sm text-code-sm text-primary uppercase font-medium tracking-wide">
                  Kernel Runtime v4.19 • Real-Time Synthetic Pipeline
                </span>
                <span className="font-label-sm text-label-sm px-1.5 py-0.5 rounded bg-primary/10 text-primary font-mono font-bold">
                  H100 SXM5
                </span>
              </div>

              {/* Hero Headline */}
              <h1 className="font-headline-xl text-4xl sm:text-6xl tracking-tight text-white font-extrabold mb-6 leading-tight">
                Intelligence <span className="bg-gradient-to-r from-primary via-primary-container to-secondary-container bg-clip-text text-transparent">Reimagined</span>
              </h1>

              {/* Hero Subtitle */}
              <p className="font-body-lg text-base sm:text-lg text-zinc-300 max-w-3xl leading-relaxed">
                Raw Compute. Zero-Drift Latency From 0.4ms. Deep, unfiltered autonomous feature generation, automated tabular architectures, and hyper-scalable distributed cluster training powered by a unified data science ecosystem.
              </p>

              {/* CTA Action Hub */}
              <div className="flex flex-wrap items-center justify-center gap-4 mt-8">
                <Link
                  to={currentUser ? "/" : "/login"}
                  className="btn-genesis-primary px-7 py-3 rounded-xl text-sm font-bold flex items-center gap-2 shadow-lg"
                >
                  <span>Launch Engine</span>
                  <Zap className="w-4 h-4 text-white" />
                </Link>

                <a
                  href="#console-preview"
                  className="btn-genesis-secondary px-6 py-3 rounded-xl text-sm font-bold flex items-center gap-2"
                >
                  <Terminal className="w-4 h-4 text-primary" />
                  <span>Explore Console</span>
                </a>
              </div>
            </div>

            {/* Interactive Vector Canvas & Floating Telemetry Badges */}
            <div className="relative w-full max-w-6xl mx-auto rounded-2xl bg-brand-dark-surface border border-brand-dark-border shadow-2xl p-6 lg:p-8 overflow-hidden">
              {/* Floating Telemetry Metrics Grid */}
              <div className="grid grid-cols-2 lg:grid-cols-4 gap-3.5 mb-6 relative z-10 font-mono">
                <div className="bg-brand-dark-card/80 p-3.5 rounded-xl border border-brand-dark-border/40 flex items-center gap-3">
                  <div className="w-9 h-9 rounded-lg bg-primary/15 flex items-center justify-center text-primary shrink-0">
                    <Activity className="w-4 h-4" />
                  </div>
                  <div className="min-w-0">
                    <div className="text-[10px] uppercase text-zinc-400 font-semibold">Sub-ms Latency</div>
                    <div className="font-display text-base font-bold text-white tracking-tight">0.38ms</div>
                  </div>
                </div>

                <div className="bg-brand-dark-card/80 p-3.5 rounded-xl border border-brand-dark-border/40 flex items-center gap-3">
                  <div className="w-9 h-9 rounded-lg bg-secondary/15 flex items-center justify-center text-secondary shrink-0">
                    <Shield className="w-4 h-4" />
                  </div>
                  <div className="min-w-0">
                    <div className="text-[10px] uppercase text-zinc-400 font-semibold">Auto Drift Shield</div>
                    <div className="font-display text-base font-bold text-white tracking-tight">Zero Divergence</div>
                  </div>
                </div>

                <div className="bg-brand-dark-card/80 p-3.5 rounded-xl border border-brand-dark-border/40 flex items-center gap-3">
                  <div className="w-9 h-9 rounded-lg bg-primary/15 flex items-center justify-center text-primary shrink-0">
                    <BarChart2 className="w-4 h-4" />
                  </div>
                  <div className="min-w-0">
                    <div className="text-[10px] uppercase text-zinc-400 font-semibold">Daily Inferences</div>
                    <div className="font-display text-base font-bold text-white tracking-tight">
                      48.2M <span className="text-xs text-secondary-container font-normal">+18.4%</span>
                    </div>
                  </div>
                </div>

                <div className="bg-brand-dark-card/80 p-3.5 rounded-xl border border-brand-dark-border/40 flex items-center gap-3">
                  <div className="w-9 h-9 rounded-lg bg-primary/15 flex items-center justify-center text-primary shrink-0">
                    <Cpu className="w-4 h-4" />
                  </div>
                  <div className="min-w-0">
                    <div className="text-[10px] uppercase text-zinc-400 font-semibold">Active Clusters</div>
                    <div className="font-display text-base font-bold text-white tracking-tight">
                      1,420 <span className="text-xs text-zinc-400 font-normal">H100/A100</span>
                    </div>
                  </div>
                </div>
              </div>

              {/* Neural Topology Vector Canvas */}
              <div className="relative w-full h-80 lg:h-[360px] bg-brand-dark-bg/60 rounded-xl flex items-center justify-center overflow-hidden border border-brand-dark-border/30">
                <svg className="w-full h-full max-w-4xl relative z-10" viewBox="0 0 1000 360">
                  <defs>
                    <linearGradient id="stitchGrad" x1="0%" x2="100%" y1="0%" y2="100%">
                      <stop offset="0%" stopColor="#0053a0" />
                      <stop offset="50%" stopColor="#2c6cbc" />
                      <stop offset="100%" stopColor="#5bb8fe" />
                    </linearGradient>
                  </defs>

                  {/* Synapse Connectors */}
                  <g opacity="0.35" stroke="#2c6cbc" strokeWidth="1.5">
                    <line x1="120" y1="80" x2="340" y2="60" />
                    <line x1="120" y1="80" x2="340" y2="130" />
                    <line x1="120" y1="80" x2="340" y2="200" />
                    <line x1="120" y1="180" x2="340" y2="60" />
                    <line x1="120" y1="180" x2="340" y2="130" />
                    <line x1="120" y1="180" x2="340" y2="200" />
                    <line x1="120" y1="180" x2="340" y2="270" />
                    <line x1="120" y1="280" x2="340" y2="130" />
                    <line x1="120" y1="280" x2="340" y2="200" />
                    <line x1="120" y1="280" x2="340" y2="270" />

                    <line x1="340" y1="60" x2="580" y2="90" stroke="#00749d" strokeWidth="2" opacity="0.6" />
                    <line x1="340" y1="130" x2="580" y2="90" />
                    <line x1="340" y1="130" x2="580" y2="175" stroke="#5bb8fe" strokeWidth="2" />
                    <line x1="340" y1="200" x2="580" y2="175" stroke="#2c6cbc" strokeWidth="2.2" />
                    <line x1="340" y1="200" x2="580" y2="260" />
                    <line x1="340" y1="270" x2="580" y2="260" />

                    <line x1="580" y1="90" x2="760" y2="110" />
                    <line x1="580" y1="90" x2="760" y2="220" />
                    <line x1="580" y1="175" x2="760" y2="110" stroke="#0053a0" strokeWidth="2" />
                    <line x1="580" y1="175" x2="760" y2="220" stroke="#5bb8fe" strokeWidth="2" />
                    <line x1="580" y1="260" x2="760" y2="220" />

                    <line x1="760" y1="110" x2="900" y2="165" stroke="#0053a0" strokeWidth="2.5" />
                    <line x1="760" y1="220" x2="900" y2="165" stroke="#0053a0" strokeWidth="2.5" />
                  </g>

                  {/* Signal Pulses */}
                  <circle cx="230" cy="70" r="4" fill="#5bb8fe">
                    <animate attributeName="cx" dur="2.4s" repeatCount="indefinite" values="120;340" />
                    <animate attributeName="cy" dur="2.4s" repeatCount="indefinite" values="80;60" />
                    <animate attributeName="opacity" dur="2.4s" repeatCount="indefinite" values="0;1;0" />
                  </circle>
                  <circle cx="460" cy="152" r="4" fill="#0053a0">
                    <animate attributeName="cx" dur="1.8s" repeatCount="indefinite" values="340;580" />
                    <animate attributeName="cy" dur="1.8s" repeatCount="indefinite" values="130;175" />
                    <animate attributeName="opacity" dur="1.8s" repeatCount="indefinite" values="0;1;0" />
                  </circle>
                  <circle cx="670" cy="142" r="4" fill="#5bb8fe">
                    <animate attributeName="cx" dur="2s" repeatCount="indefinite" values="580;760" />
                    <animate attributeName="cy" dur="2s" repeatCount="indefinite" values="175;110" />
                    <animate attributeName="opacity" dur="2s" repeatCount="indefinite" values="0;1;0" />
                  </circle>

                  {/* Nodes */}
                  <g id="input-layer">
                    <circle cx="120" cy="80" r="16" fill="#131d38" stroke="#2c6cbc" strokeWidth="3" />
                    <circle cx="120" cy="80" r="5" fill="#5bb8fe" />
                    <circle cx="120" cy="180" r="18" fill="#131d38" stroke="#0053a0" strokeWidth="3" />
                    <circle cx="120" cy="180" r="6" fill="#2c6cbc" />
                    <circle cx="120" cy="280" r="16" fill="#131d38" stroke="#2c6cbc" strokeWidth="3" />
                    <circle cx="120" cy="280" r="5" fill="#5bb8fe" />
                    <text x="120" y="320" textAnchor="middle" className="font-mono text-[11px] fill-zinc-400">INPUT_TABULAR</text>
                  </g>

                  <g id="hidden-layer-1">
                    <circle cx="340" cy="60" r="13" fill="#131d38" stroke="#5bb8fe" strokeWidth="2.5" />
                    <circle cx="340" cy="130" r="16" fill="#131d38" stroke="#2c6cbc" strokeWidth="3" />
                    <circle cx="340" cy="200" r="16" fill="#131d38" stroke="#2c6cbc" strokeWidth="3" />
                    <circle cx="340" cy="270" r="13" fill="#131d38" stroke="#5bb8fe" strokeWidth="2.5" />
                    <text x="340" y="320" textAnchor="middle" className="font-mono text-[11px] fill-zinc-400">AUTOGEN_DIM(1489)</text>
                  </g>

                  <g id="hidden-layer-2">
                    <circle cx="580" cy="90" r="15" fill="#131d38" stroke="#2c6cbc" strokeWidth="3" />
                    <circle cx="580" cy="175" r="22" fill="#131d38" stroke="#0053a0" strokeWidth="4" />
                    <circle cx="580" cy="175" r="9" fill="url(#stitchGrad)" />
                    <circle cx="580" cy="260" r="15" fill="#131d38" stroke="#2c6cbc" strokeWidth="3" />
                    <text x="580" y="320" textAnchor="middle" className="font-mono text-[11px] fill-zinc-400">ZERO_DRIFT_REG</text>
                  </g>

                  <g id="decoder-layer">
                    <circle cx="760" cy="110" r="17" fill="#131d38" stroke="#0053a0" strokeWidth="3.5" />
                    <circle cx="760" cy="220" r="17" fill="#131d38" stroke="#5bb8fe" strokeWidth="3.5" />
                    <text x="760" y="320" textAnchor="middle" className="font-mono text-[11px] fill-zinc-400">SHAP_DECODE</text>
                  </g>

                  <g id="output-layer">
                    <circle cx="900" cy="165" r="24" fill="#131d38" stroke="#0053a0" strokeWidth="4" />
                    <circle cx="900" cy="165" r="11" fill="#0053a0" />
                    <text x="900" y="170" textAnchor="middle" className="font-mono text-[12px] font-bold fill-white">•</text>
                    <text x="900" y="320" textAnchor="middle" className="font-mono text-[11px] font-bold fill-[#5bb8fe]">p(TARGET)</text>
                  </g>
                </svg>

                {/* Badge Readout */}
                <div className="absolute bottom-3 right-4 bg-brand-dark-surface/90 backdrop-blur-md px-3 py-1.5 rounded-lg shadow-sm border border-brand-dark-border flex items-center gap-2">
                  <span className="w-1.5 h-1.5 rounded-full bg-secondary-container"></span>
                  <span className="font-mono text-xs text-zinc-300">Topology: Auto-Pruning Multi-Head MLP • Synapses 18.4M</span>
                </div>
              </div>
            </div>
          </section>
        </div>

        {/* Section 2: Precision Model Pipeline Console */}
        <section className="max-w-7xl mx-auto px-6 lg:px-12 py-16 w-full" id="console-preview">
          <div className="flex flex-col md:flex-row md:items-end justify-between gap-4 mb-8">
            <div>
              <div className="text-xs font-mono font-semibold uppercase tracking-wider text-primary mb-1">
                Interactive Telemetry Terminal
              </div>
              <h2 className="text-2xl sm:text-4xl font-display font-bold text-white tracking-tight">
                Precision Model Pipeline Console
              </h2>
            </div>
            <div className="flex items-center gap-2 font-mono text-xs text-zinc-400">
              <span className="w-2.5 h-2.5 rounded-full bg-secondary-container animate-pulse"></span>
              <span>Auto-Tuning Cluster Live: Worker-Node 07 to 12</span>
            </div>
          </div>

          <div className="w-full bg-brand-dark-surface rounded-2xl border border-brand-dark-border shadow-2xl overflow-hidden">
            {/* Top Bar */}
            <div className="bg-brand-dark-card/90 px-5 py-3.5 flex flex-wrap items-center justify-between gap-4 border-b border-brand-dark-border/40">
              <div className="flex items-center gap-3">
                <div className="flex items-center gap-1.5">
                  <span className="w-3 h-3 rounded-full bg-red-500/80"></span>
                  <span className="w-3 h-3 rounded-full bg-amber-500/80"></span>
                  <span className="w-3 h-3 rounded-full bg-emerald-500/80"></span>
                </div>
                <div className="h-4 w-px bg-white/10 mx-1"></div>
                <div className="flex items-center gap-2 font-mono text-xs font-semibold text-white">
                  <Terminal className="w-4 h-4 text-primary" />
                  <span>pipeline-run: production-xgboost-v3.2</span>
                </div>
                <span className="px-2 py-0.5 rounded text-[10px] font-mono bg-primary/15 text-primary font-bold">
                  GPU-PARALLEL
                </span>
              </div>

              <div className="flex items-center gap-4 text-zinc-400 font-mono text-xs">
                <span>RUN_ID: <strong className="text-white">#ads-9982-f4</strong></span>
                <span>UPTIME: <strong className="text-white">00:42:19.41</strong></span>
              </div>
            </div>

            {/* Core Telemetry Strip */}
            <div className="grid grid-cols-2 lg:grid-cols-4 gap-4 p-6 bg-brand-dark-bg/40 font-mono">
              <div className="bg-brand-dark-card/60 p-4 rounded-xl border border-brand-dark-border/40">
                <div className="text-[10px] uppercase text-zinc-400 font-semibold tracking-wider">Validation ROC-AUC</div>
                <div className="font-display text-2xl font-bold text-primary mt-1">0.9842</div>
                <div className="text-[11px] text-zinc-400 mt-1">Target ≥ 0.9750 [Achieved]</div>
              </div>

              <div className="bg-brand-dark-card/60 p-4 rounded-xl border border-brand-dark-border/40">
                <div className="text-[10px] uppercase text-zinc-400 font-semibold tracking-wider">Processed Samples</div>
                <div className="font-display text-2xl font-bold text-white mt-1">42.6M</div>
                <div className="text-[11px] text-zinc-400 mt-1">Stream rate: 1.2M rows/sec</div>
              </div>

              <div className="bg-brand-dark-card/60 p-4 rounded-xl border border-brand-dark-border/40">
                <div className="text-[10px] uppercase text-zinc-400 font-semibold tracking-wider">Synthesized Features</div>
                <div className="font-display text-2xl font-bold text-white mt-1">1,489 cols</div>
                <div className="text-[11px] text-secondary mt-1">Zero Multicollinearity Filtered</div>
              </div>

              <div className="bg-brand-dark-card/60 p-4 rounded-xl border border-brand-dark-border/40">
                <div className="text-[10px] uppercase text-zinc-400 font-semibold tracking-wider">Validation Loss</div>
                <div className="font-display text-2xl font-bold text-secondary-container mt-1">0.00341</div>
                <div className="text-[11px] text-zinc-400 mt-1">Normalized log-loss</div>
              </div>
            </div>

            {/* Split Workspace */}
            <div className="grid grid-cols-1 lg:grid-cols-12 gap-0 border-t border-brand-dark-border/40">
              {/* Curve chart */}
              <div className="lg:col-span-7 p-6 bg-brand-dark-surface">
                <div className="flex items-center justify-between mb-4 text-xs font-mono">
                  <span className="font-semibold text-white">Gradient Descent Convergence</span>
                  <div className="flex items-center gap-4 text-zinc-400">
                    <span className="flex items-center gap-1.5"><span className="w-2.5 h-2.5 rounded-full bg-primary"></span> Train</span>
                    <span className="flex items-center gap-1.5"><span className="w-2.5 h-2.5 rounded-full bg-secondary-container"></span> Valid</span>
                  </div>
                </div>

                <div className="w-full h-56 bg-brand-dark-bg/60 rounded-xl p-3 flex items-center justify-center border border-brand-dark-border/30">
                  <svg className="w-full h-full" viewBox="0 0 540 200">
                    <path d="M 40 30 Q 120 140, 200 155 T 360 165 T 520 168" fill="none" stroke="#0053a0" strokeWidth="3" />
                    <path d="M 40 45 Q 130 135, 220 152 T 380 162 T 520 167" fill="none" stroke="#5bb8fe" strokeDasharray="3 3" strokeWidth="2" />
                    <circle cx="500" cy="167" r="4" fill="#0053a0" />
                    <text x="495" y="152" textAnchor="end" className="font-mono text-[10px] fill-primary font-bold">Epoch 412 (Optimal)</text>
                  </svg>
                </div>
              </div>

              {/* Live daemon event stream */}
              <div className="lg:col-span-5 p-6 bg-brand-dark-bg/80 border-t lg:border-t-0 lg:border-l border-brand-dark-border/40 font-mono text-xs">
                <div className="flex items-center justify-between mb-3 text-zinc-400 uppercase text-[10px] font-bold">
                  <span>Live Daemon Event Stream</span>
                  <span className="text-secondary">stdout • tail -f</span>
                </div>
                <div className="space-y-2 text-zinc-300">
                  <div className="p-2 rounded bg-brand-dark-surface/60 border border-brand-dark-border/30">
                    <span className="text-zinc-500">[14:02:18.01]</span> <span className="text-primary font-bold">INFO</span> FeatureEng: Ingested 128 parquet shards from lakehouse.
                  </div>
                  <div className="p-2 rounded bg-brand-dark-surface/60 border border-brand-dark-border/30">
                    <span className="text-zinc-500">[14:02:18.44]</span> <span className="text-primary font-bold">INFO</span> AutoSynthesizer: Built 1,489 non-linear interaction tokens.
                  </div>
                  <div className="p-2 rounded bg-brand-dark-surface/60 border border-brand-dark-border/30">
                    <span className="text-zinc-500">[14:02:19.12]</span> <span className="text-secondary font-bold">STATUS</span> GPU Allocator: 8x H100 initialized; TensorFloat-32 enabled.
                  </div>
                  <div className="p-2 rounded bg-brand-dark-surface/60 border border-brand-dark-border/30">
                    <span className="text-zinc-500">[14:02:19.89]</span> <span className="text-secondary font-bold">OPTIM</span> HyperBand: Parameter fold converged with ROC-AUC 0.9842.
                  </div>
                </div>
              </div>
            </div>
          </div>
        </section>

        {/* Section 3: Benchmark Numbers */}
        <section className="w-full bg-brand-dark-surface/50 border-y border-brand-dark-border/30 py-20" id="benchmarks">
          <div className="max-w-7xl mx-auto px-6 lg:px-12 text-center">
            <span className="text-xs font-mono uppercase tracking-widest text-primary font-semibold">
              Unmatched Benchmark Metrics
            </span>
            <h2 className="text-3xl sm:text-5xl font-display font-extrabold text-white tracking-tight mt-2 mb-4">
              Our Numbers Speak for Themselves
            </h2>
            <p className="text-zinc-400 max-w-2xl mx-auto text-sm sm:text-base mb-14">
              Empirically validated high-throughput orchestration engineered for multi-petabyte machine learning enterprises.
            </p>

            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-6 text-left">
              <div className="bg-brand-dark-surface p-8 rounded-2xl border border-brand-dark-border shadow-lg">
                <div className="font-display text-4xl font-extrabold text-white mb-2">500K+</div>
                <h3 className="font-display font-bold text-base text-zinc-200 mb-2">Automated Pipelines</h3>
                <p className="text-xs text-zinc-400 leading-relaxed">
                  Synthesized, validated, and continuously pruned end-to-end without engineer intervention.
                </p>
              </div>

              <div className="bg-brand-dark-surface p-8 rounded-2xl border border-brand-dark-border shadow-lg">
                <div className="font-display text-4xl font-extrabold text-white mb-2">$1.2B+</div>
                <h3 className="font-display font-bold text-base text-zinc-200 mb-2">Model-Driven Value</h3>
                <p className="text-xs text-zinc-400 leading-relaxed">
                  Generated through fraud reduction, real-time algorithmic bidding, and supply optimization.
                </p>
              </div>

              <div className="bg-brand-dark-surface p-8 rounded-2xl border border-brand-dark-border shadow-lg">
                <div className="font-display text-4xl font-extrabold text-white mb-2">40+</div>
                <h3 className="font-display font-bold text-base text-zinc-200 mb-2">Pre-built ML Engines</h3>
                <p className="text-xs text-zinc-400 leading-relaxed">
                  Calibrated for deep tabular, time-series forecasting, neural ranking, and graph learning.
                </p>
              </div>

              <div className="bg-brand-dark-surface p-8 rounded-2xl border border-brand-dark-border shadow-lg">
                <div className="font-display text-4xl font-extrabold text-white mb-2">10x</div>
                <h3 className="font-display font-bold text-base text-zinc-200 mb-2">Deployment Acceleration</h3>
                <p className="text-xs text-zinc-400 leading-relaxed">
                  From raw data ingress to sub-millisecond production inference microservice in minutes.
                </p>
              </div>
            </div>
          </div>
        </section>

        {/* Section 4: Core Architecture Protocol */}
        <section className="max-w-7xl mx-auto px-6 lg:px-12 py-24 w-full" id="architecture">
          <div className="text-center max-w-3xl mx-auto mb-14">
            <span className="text-xs font-mono uppercase tracking-widest text-primary font-semibold">
              Algorithmic Foundation
            </span>
            <h2 className="text-3xl sm:text-5xl font-display font-extrabold text-white tracking-tight mt-2 mb-4">
              Core Architecture Protocol
            </h2>
            <p className="text-zinc-400 text-sm sm:text-base leading-relaxed">
              Clinical compute separation combining high-throughput tabular orchestration with deterministic model governance.
            </p>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-8">
            <div className="bg-brand-dark-surface p-8 rounded-2xl border border-brand-dark-border shadow-xl">
              <div className="flex items-center justify-between mb-4">
                <div className="w-10 h-10 rounded-xl bg-primary/15 text-primary flex items-center justify-center">
                  <Database className="w-5 h-5" />
                </div>
                <span className="text-[10px] font-mono px-2.5 py-1 rounded-full bg-primary/10 text-primary font-bold">
                  DRIFT-SHIELD
                </span>
              </div>
              <h3 className="font-display font-bold text-lg text-white mb-2">
                Automated Dataset Intelligence &amp; Drift Detection
              </h3>
              <p className="text-xs text-zinc-400 leading-relaxed">
                Continuous Kolmogorov-Smirnov and Population Stability Index (PSI) testing at wire-speed. Detect distribution shift across billions of incoming feature rows before performance degradation impacts downstream actuation.
              </p>
            </div>

            <div className="bg-brand-dark-surface p-8 rounded-2xl border border-brand-dark-border shadow-xl">
              <div className="flex items-center justify-between mb-4">
                <div className="w-10 h-10 rounded-xl bg-secondary/15 text-secondary flex items-center justify-center">
                  <Sparkles className="w-5 h-5" />
                </div>
                <span className="text-[10px] font-mono px-2.5 py-1 rounded-full bg-secondary/10 text-secondary font-bold">
                  EXPLAIN-CORE
                </span>
              </div>
              <h3 className="font-display font-bold text-lg text-white mb-2">
                SHAP &amp; LIME Native Explainability Engine
              </h3>
              <p className="text-xs text-zinc-400 leading-relaxed">
                TreeSHAP optimizations executed via custom GPU kernel routines. Uncover exact feature attributions for any complex decision tree or deep tabular layer in sub-milliseconds without model approximation penalties.
              </p>
            </div>

            <div className="bg-brand-dark-surface p-8 rounded-2xl border border-brand-dark-border shadow-xl">
              <div className="flex items-center justify-between mb-4">
                <div className="w-10 h-10 rounded-xl bg-primary/15 text-primary flex items-center justify-center">
                  <Cpu className="w-5 h-5" />
                </div>
                <span className="text-[10px] font-mono px-2.5 py-1 rounded-full bg-primary/10 text-primary font-bold">
                  HYPERBAND-OPT
                </span>
              </div>
              <h3 className="font-display font-bold text-lg text-white mb-2">
                Distributed Hyperparameter Optimization
              </h3>
              <p className="text-xs text-zinc-400 leading-relaxed">
                Asynchronous Successive Halving (ASHA) and Optuna tournament algorithms dynamically allocate compute to promising model configurations while aggressively pruning sub-optimal candidate trials.
              </p>
            </div>

            <div className="bg-brand-dark-surface p-8 rounded-2xl border border-brand-dark-border shadow-xl">
              <div className="flex items-center justify-between mb-4">
                <div className="w-10 h-10 rounded-xl bg-emerald-500/15 text-emerald-400 flex items-center justify-center">
                  <Lock className="w-5 h-5" />
                </div>
                <span className="text-[10px] font-mono px-2.5 py-1 rounded-full bg-emerald-500/10 text-emerald-400 font-bold">
                  ZERO-TRUST
                </span>
              </div>
              <h3 className="font-display font-bold text-lg text-white mb-2">
                Zero-Trust Isolated Container Runtime
              </h3>
              <p className="text-xs text-zinc-400 leading-relaxed">
                Hardened sandbox execution isolates user-submitted Python transformations with strict memory and CPU quotas, read-only root filesystems, and automated ClamAV quarantine pipelines.
              </p>
            </div>
          </div>
        </section>
      </main>

      {/* Footer */}
      <footer className="w-full bg-brand-dark-card border-t border-brand-dark-border/40 py-12">
        <div className="max-w-7xl mx-auto px-6 lg:px-12 flex flex-col sm:flex-row items-center justify-between gap-6 text-xs text-zinc-400 font-mono">
          <div className="flex items-center gap-3">
            <div className="w-7 h-7 rounded-lg bg-primary text-white flex items-center justify-center font-bold text-xs">
              ADS
            </div>
            <span>ADS Platform // Autonomous AI Operating System v4.19</span>
          </div>
          <div className="flex items-center gap-6">
            <Link to="/login" className="hover:text-white transition-colors">Console Login</Link>
            <a href="#platform" className="hover:text-white transition-colors">Back to Top ↑</a>
          </div>
        </div>
      </footer>
    </div>
  );
}
