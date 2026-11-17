import React, { useEffect, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import { ArrowLeft, ArrowRight } from 'lucide-react';
import ThemeToggle from '../components/ThemeToggle';
import Halftone from '../components/Halftone';
import { useReveal } from '../components/useReveal';

/*
 * Public landing page. Structure and motion after north.cloud (big grotesk display,
 * halftone art, mono labels, hairline blueprint cells, pinned steps); warmth after
 * sereinwealth.com (serif italic accents, a floating frosted pill nav, soft tinted sections,
 * words that light up on scroll, a panel that widens as it scrolls in, a card rail with
 * a progress line). Colour: gradients between #2C6CBC and #71C3F7 with glass panels.
 * One way in: every button goes to the login page, which offers sign in or create account.
 */

const STAGES = [
  { title: 'Upload', body: 'Your CSV goes to a private quarantine. Type checks and validation run in an isolated sandbox before anything is stored or read by the agent.' },
  { title: 'Prepare', body: 'The agent profiles every column, then drops empty, constant and identifier-like fields, evens out skewed numbers, vectorises free text and encodes categories.' },
  { title: 'Train', body: 'Five models chosen for the task, classification or regression, are tuned with Bayesian search. Imputation strategies are screened first and the best one is kept.' },
  { title: 'Register', body: 'The verified champion is saved as an immutable version with its preprocessing, parameters and scores, ready to download as a pickle file.' },
  { title: 'Ask', body: 'Question any project in plain language. Answers come from the project’s own records: data profile, training runs, selection evidence and drift checks.' },
];

// One texture per layer, top to bottom (north's stacked slabs each carry their own surface).
const SLAB_TEXTURES = ['topo', 'lines', 'grid', 'dots', 'stars'];

const FEATURES = [
  { shape: 'ring', title: 'Models chosen for the task', body: 'Classification and regression each get their own five-model lineup. Imbalanced targets add class weighting; outlier-heavy targets add robust losses.' },
  { shape: 'ellipse', title: 'Every step on the record', body: 'Each decision the agent makes, from a dropped column to a champion switch, is written to the project timeline with its reason.' },
  { shape: 'star', title: 'Isolated by default', body: 'Training, profiling and inference run in single-use containers with no network, a read-only filesystem and no access to your credentials.' },
  { shape: 'sphere', title: 'One file to take away', body: 'Every registered version keeps its preprocessing and model together, so the pickle you download predicts on raw rows.' },
  { shape: 'terrain', title: 'Answers from your records', body: 'Ask why a model won or which columns matter. Replies cite the project’s own runs, reports and drift checks.' },
];

const COMPARISON = {
  agent: ['Columns profiled and prepared automatically', 'Imputation strategies screened on validation data', 'Five task-specific models tuned per run', 'Champion verified, registered and downloadable', 'Full audit trail of every decision'],
  manual: ['Hand-written cleaning scripts per dataset', 'One imputation guess, rarely revisited', 'A single favourite model, tuned by feel', 'Pickles passed around without provenance', 'Decisions remembered, not recorded'],
};

/** Scrolls to a section on this page (plain "#id" links would be read as routes by the HashRouter). */
function goTo(id) {
  return (event) => {
    event.preventDefault();
    document.getElementById(id)?.scrollIntoView({ behavior: 'smooth', block: 'start' });
  };
}

function SectionLink({ to, className, children }) {
  return <a href={`#/landing`} onClick={goTo(to)} className={className}>{children}</a>;
}

/** Scroll progress (0..1) of an element through the viewport, from its top entering to its bottom leaving. */
function useScrollProgress(ref, { start = 1, end = 0 } = {}) {
  const [progress, setProgress] = useState(0);
  useEffect(() => {
    const element = ref.current;
    if (!element) return undefined;
    let frame = 0;
    const update = () => {
      frame = 0;
      const box = element.getBoundingClientRect();
      const from = window.innerHeight * start;
      const to = window.innerHeight * end - box.height;
      const value = (from - box.top) / Math.max(1, from - to);
      setProgress(Math.min(1, Math.max(0, value)));
    };
    const onScroll = () => { if (!frame) frame = requestAnimationFrame(update); };
    update();
    window.addEventListener('scroll', onScroll, { passive: true });
    window.addEventListener('resize', onScroll);
    return () => { window.removeEventListener('scroll', onScroll); window.removeEventListener('resize', onScroll); cancelAnimationFrame(frame); };
  }, [ref, start, end]);
  return progress;
}

function Header() {
  // Over the light sections the glass turns pale and the text dark, so the nav stays readable.
  const [overLight, setOverLight] = useState(false);
  useEffect(() => {
    let frame = 0;
    const check = () => {
      frame = 0;
      const y = 44;
      setOverLight([...document.querySelectorAll('.section-steel, .section-cream')].some((el) => {
        const box = el.getBoundingClientRect();
        return box.top <= y && box.bottom >= y;
      }));
    };
    const onScroll = () => { if (!frame) frame = requestAnimationFrame(check); };
    check();
    window.addEventListener('scroll', onScroll, { passive: true });
    return () => { window.removeEventListener('scroll', onScroll); cancelAnimationFrame(frame); };
  }, []);
  return (
    <header className="fixed top-4 inset-x-0 z-50 flex justify-center px-4">
      <div className={`nav-pill ${overLight ? 'nav-pill--light' : ''}`}>
        <Link to="/" className="flex items-baseline gap-2" aria-label="ADS home">
          <span className="font-display text-[20px] font-semibold tracking-tight text-[var(--ink)]">ADS</span>
          <span className="hidden lg:inline font-serif italic text-[17px] text-[var(--muted)]">automated data science</span>
        </Link>
        <nav className="hidden md:flex items-center gap-6 font-mono text-[12px] text-[var(--ink-secondary)]" aria-label="Sections">
          <SectionLink to="pipeline" className="hover:text-[var(--ink)]">Pipeline</SectionLink>
          <SectionLink to="capabilities" className="hover:text-[var(--ink)]">Capabilities</SectionLink>
          <SectionLink to="compare" className="hover:text-[var(--ink)]">Why an agent</SectionLink>
        </nav>
        <div className="flex items-center gap-2">
          <ThemeToggle />
          <Link to="/login" className="btn-solid btn-solid--sm">Sign in</Link>
        </div>
      </div>
    </header>
  );
}

function Hero() {
  return (
    <section className="relative min-h-[100svh] pt-[96px] overflow-hidden">
      <Halftone variant="lines" color="--muted" spacing={7} className="absolute inset-0 w-full h-full opacity-50" />
      <div className="absolute inset-0 bg-gradient-to-b from-transparent via-transparent to-[var(--bg)] pointer-events-none" />
      <div className="relative max-w-[1400px] mx-auto px-4 sm:px-6 lg:px-10 pt-10 pb-10 flex flex-col min-h-[calc(100svh-96px)]">
        <p className="eyebrow line-in" style={{ animationDelay: '40ms' }}>Autonomous machine learning for tabular data</p>
        <h1 className="display-xl mt-6">
          <span className="block overflow-hidden"><span className="block line-in" style={{ animationDelay: '120ms' }}>The autonomous</span></span>
          <span className="block overflow-hidden pl-[10vw]"><span className="block line-in" style={{ animationDelay: '220ms' }}><span className="serif-accent">data science</span></span></span>
          <span className="block overflow-hidden"><span className="block line-in" style={{ animationDelay: '320ms' }}>Agent</span></span>
        </h1>
        <div className="mt-auto pt-10 grid gap-8 md:grid-cols-[1fr_minmax(0,380px)] md:items-end">
          <div className="flex flex-wrap items-center gap-3 line-in" style={{ animationDelay: '560ms' }}>
            <Link to="/login" className="btn-solid">Get started <ArrowRight className="w-4 h-4" /></Link>
            <SectionLink to="pipeline" className="btn-track">See how it works</SectionLink>
          </div>
          <p className="glass rounded-[20px] p-6 text-[16px] leading-relaxed text-[var(--ink-secondary)] line-in" style={{ animationDelay: '660ms' }}>
            Upload a CSV and describe your goal. The agent prepares the data, trains models built for your task, keeps the best combination and hands you a registered model to download.
          </p>
        </div>
      </div>
    </section>
  );
}

const STATEMENT = [
  ['Imagine'], ['an'], ['analyst'], ['who'], ['quietly'], ['takes'], ['care'], ['of'], ['the'],
  ['cleaning,', true], ['the', true], ['tuning', true], ['and'], ['the'], ['paperwork,', true],
  ['so'], ['you'], ['can'], ['focus'], ['on'], ['the'], ['question.'],
];

function Statement() {
  const ref = useRef(null);
  const progress = useScrollProgress(ref, { start: 0.85, end: 0.55 });
  const lit = Math.round(progress * STATEMENT.length);
  return (
    <section className="section-cream relative">
      <div className="max-w-[1400px] mx-auto px-4 sm:px-6 lg:px-10">
        <div className="bp-cell border-t-0 px-6 sm:px-10 py-24 sm:py-32">
          <p className="eyebrow mb-10">You bring the goal</p>
          <h2 ref={ref} className="word-light serif-display text-[clamp(2.4rem,5.4vw,5.4rem)] max-w-[15ch]" aria-label={STATEMENT.map(([word]) => word).join(' ')}>
            {STATEMENT.map(([word, accent], index) => (
              <React.Fragment key={index}>
                <span aria-hidden="true" className={`${accent ? 'serif-accent' : ''} ${index < lit ? 'is-lit' : ''}`}>{word}</span>{' '}
              </React.Fragment>
            ))}
          </h2>
        </div>
      </div>
    </section>
  );
}

function ScaleCard() {
  const ref = useRef(null);
  const progress = useScrollProgress(ref, { start: 1, end: 0.35 });
  return (
    <section className="section-cream pb-24">
      <div ref={ref} className="scale-card relative h-[78vh] min-h-[520px] text-white" style={{ '--p': progress, background: 'var(--grad)' }}>
        <Halftone variant="terrain" color="#ffffff" spacing={7} className="absolute inset-0 w-full h-full opacity-50" label="Dot-matrix landscape" />
        <div className="absolute inset-x-0 bottom-0 p-8 sm:p-12 grid md:grid-cols-[1fr_minmax(0,380px)] gap-6 items-end">
          <p className="font-display font-semibold uppercase tracking-[-0.04em] leading-[0.9] text-[clamp(2.2rem,5vw,5rem)]">
            We do the<br /><span className="font-serif italic normal-case font-normal">data science</span>
          </p>
          <p className="rounded-[20px] p-6 font-mono text-[13px] leading-relaxed text-white border border-white/30 bg-white/10 backdrop-blur-xl shadow-[inset_0_1px_0_rgba(255,255,255,.3)]">
            The agent reads the dataset profile, quality issues and target balance before it touches anything. Every action after that is chosen from what it found, not from a fixed script.
          </p>
        </div>
      </div>
    </section>
  );
}

function Capabilities() {
  const ref = useReveal();
  const bars = Array.from({ length: 64 }, (_, index) => 18 + Math.round(Math.abs(Math.sin(index * 0.77) * 46 + Math.cos(index * 0.31) * 22)));
  return (
    <section ref={ref} id="capabilities">
      <div className="max-w-[1400px] mx-auto px-4 sm:px-6 lg:px-10">
        <div className="grid md:grid-cols-2">
          <div className="bp-cell p-6 sm:p-10">
            <p className="eyebrow">Capabilities</p>
            <h2 className="display-md mt-6 reveal">Built for<br /><span className="serif-accent">results</span></h2>
            <p className="mt-6 text-lg max-w-md text-[var(--ink-secondary)] reveal reveal-delay-1">From a raw CSV to a registered model, with the evidence for every decision kept alongside it.</p>
            <svg viewBox="0 0 320 90" className="mt-10 w-full h-24 reveal reveal-delay-2" role="img" aria-label="Hyperparameter trial scores">
              <defs><linearGradient id="bars-grad" x1="0" x2="1"><stop offset="0" stopColor="#2c6cbc" /><stop offset="1" stopColor="#71c3f7" /></linearGradient></defs>
              {bars.map((height, index) => <rect key={index} x={index * 5} y={90 - height} width="1.6" height={height} fill="url(#bars-grad)" opacity={0.45 + (index % 7) / 14} />)}
            </svg>
          </div>
          <dl className="bp-cell grid grid-cols-2">
            {[
              ['5', 'models tuned per task'], ['25', 'search trials per run'],
              ['0', 'network access during training'], ['1', 'file to download: your model'],
            ].map(([value, label], index) => (
              <div key={label} className={`p-6 sm:p-10 flex flex-col justify-between reveal reveal-delay-${index % 3} ${index < 2 ? 'border-b' : ''} ${index % 2 === 0 ? 'border-r' : ''} border-[var(--grid-line)]`}>
                <dt className="sr-only">{label}</dt>
                <dd className="font-display text-6xl sm:text-7xl font-semibold tracking-[-0.05em] grad-text w-fit">{value}</dd>
                <dd className="mt-6 font-mono text-[12px] text-[var(--muted)]">{label}</dd>
              </div>
            ))}
          </dl>
        </div>
      </div>
    </section>
  );
}

function Pipeline() {
  const sectionRef = useRef(null);
  const [active, setActive] = useState(0);
  const [pinned, setPinned] = useState(true);

  useEffect(() => {
    const section = sectionRef.current;
    const desktop = window.matchMedia('(min-width: 1024px)');
    const onScroll = () => {
      if (!desktop.matches) return;
      const box = section.getBoundingClientRect();
      const travel = box.height - window.innerHeight;
      if (travel <= 0) return;
      const progress = Math.min(0.999, Math.max(0, -box.top / travel));
      setActive(Math.floor(progress * STAGES.length));
    };
    const onMedia = () => setPinned(desktop.matches);
    onMedia();
    window.addEventListener('scroll', onScroll, { passive: true });
    desktop.addEventListener('change', onMedia);
    return () => { window.removeEventListener('scroll', onScroll); desktop.removeEventListener('change', onMedia); };
  }, []);

  return (
    <section id="pipeline" ref={sectionRef} className="section-steel mt-24" style={{ height: pinned ? `${STAGES.length * 70 + 30}vh` : 'auto' }}>
      <div className={`${pinned ? 'sticky top-0 h-screen pt-[88px]' : 'py-16'} max-w-[1400px] mx-auto px-4 sm:px-6 lg:px-10 flex flex-col`}>
        <div className="grid md:grid-cols-2 gap-6 items-end pb-8">
          <h2 className="display-md">From upload<br />to model</h2>
          <p className="font-mono text-[14px] leading-relaxed text-[var(--ink-secondary)] max-w-md">One goal in, one registered model out. The agent decides the steps in between.</p>
        </div>
        <div className="grid lg:grid-cols-2 gap-10 flex-1 min-h-0 items-center">
          <div className="hidden lg:block" aria-hidden="true">
            <div className="slab-stack">
              {STAGES.map((stage, index) => (
                <div key={stage.title} className={`slab slab--${SLAB_TEXTURES[index]} ${index === active ? 'is-active' : ''}`}
                  style={{ top: `${index * 13}%`, zIndex: STAGES.length - index, transform: `translateX(-50%) rotateX(58deg) rotateZ(-45deg) translateZ(${index === active ? 34 : 0}px)` }} />
              ))}
            </div>
          </div>
          <ol className="self-stretch flex flex-col justify-center">
            {STAGES.map((stage, index) => {
              const open = index === active;
              return (
                <li key={stage.title} className="np-row">
                  <button type="button" className="w-full flex items-center justify-between gap-4 pl-6 pr-2 py-5 text-left" aria-expanded={open} onClick={() => setActive(index)}>
                    <span className="np-title text-[26px]">{stage.title}</span>
                    <span className="font-mono text-[18px] leading-none">{open ? '−' : '+'}</span>
                  </button>
                  <div className={`grid transition-[grid-template-rows] duration-500 ${open ? 'grid-rows-[1fr]' : 'grid-rows-[0fr]'}`}>
                    <p className="overflow-hidden pl-6 pr-10 font-mono text-[13px] leading-relaxed text-[var(--ink-secondary)] max-w-xl"><span className="block pb-6">{stage.body}</span></p>
                  </div>
                </li>
              );
            })}
          </ol>
        </div>
      </div>
    </section>
  );
}

function Features() {
  const railRef = useRef(null);
  const [state, setState] = useState({ progress: 0, start: true, end: false });
  const onScroll = () => {
    const rail = railRef.current;
    const max = rail.scrollWidth - rail.clientWidth;
    const left = rail.scrollLeft;
    setState({ progress: max > 0 ? left / max : 1, start: left <= 2, end: left >= max - 2 });
  };
  useEffect(() => { onScroll(); }, []);
  const move = (direction) => {
    const rail = railRef.current;
    const card = rail.firstElementChild;
    rail.scrollBy({ left: direction * (card ? card.getBoundingClientRect().width + 20 : 360), behavior: 'smooth' });
  };
  return (
    <section className="relative py-24 overflow-hidden">
      <div className="orb orb--a w-[40vw] h-[40vw] -left-[10vw] top-[20%]" />
      <div className="orb orb--b w-[30vw] h-[30vw] right-0 bottom-0" style={{ animationDelay: '-8s' }} />
      <div className="relative max-w-[1400px] mx-auto px-4 sm:px-6 lg:px-10">
        <div className="flex flex-wrap items-end justify-between gap-6 mb-10">
          <h2 className="display-md">What the agent<br /><span className="serif-accent">takes care of</span></h2>
          <div className="flex gap-2">
            <button type="button" className="rail-btn" onClick={() => move(-1)} disabled={state.start} aria-label="Previous"><ArrowLeft className="w-4 h-4" /></button>
            <button type="button" className="rail-btn" onClick={() => move(1)} disabled={state.end} aria-label="Next"><ArrowRight className="w-4 h-4" /></button>
          </div>
        </div>
        <div ref={railRef} className="rail" onScroll={onScroll}>
          {FEATURES.map((feature, index) => (
            <article key={feature.title} className="group glass rounded-[24px] p-8 flex flex-col min-h-[420px] transition-transform duration-500 hover:-translate-y-1">
              <div className="flex items-start justify-between">
                <span className="font-mono text-[12px] text-[var(--muted)]">0{index + 1}</span>
                <Halftone variant={feature.shape} color="#71c3f7" spacing={6} className="w-36 h-36 -mr-2 -mt-2 transition-transform duration-700 group-hover:scale-105" />
              </div>
              <h3 className="mt-auto font-display text-[28px] leading-[1.05] font-medium tracking-[-0.02em]">{feature.title}</h3>
              <p className="mt-4 text-[15px] leading-relaxed text-[var(--ink-secondary)]">{feature.body}</p>
            </article>
          ))}
        </div>
        <div className="rail-progress mt-8"><span style={{ width: `${20 + state.progress * 80}%` }} /></div>
      </div>
    </section>
  );
}

function Compare() {
  const ref = useReveal();
  const [mode, setMode] = useState('agent');
  return (
    <section ref={ref} id="compare" className="max-w-[1400px] mx-auto px-4 sm:px-6 lg:px-10">
      <div className="grid lg:grid-cols-2">
        <div className="bp-cell p-6 sm:p-10">
          <h2 className="display-md reveal">Data science<br />used to be<br /><span className="serif-accent">manual</span></h2>
        </div>
        <div className="bp-cell p-6 sm:p-10">
          <div className="inline-flex p-1 rounded-full border border-[var(--border-hover)]" role="tablist" aria-label="Compare">
            {[['agent', 'With the agent'], ['manual', 'By hand']].map(([key, label]) => (
              <button key={key} type="button" role="tab" aria-selected={mode === key} onClick={() => setMode(key)}
                className={`px-4 h-9 rounded-full font-mono text-[12px] transition-colors ${mode === key ? 'bg-[var(--ink)] text-[var(--bg)]' : 'text-[var(--ink-secondary)]'}`}>
                {label}
              </button>
            ))}
          </div>
          <ul className="mt-8" key={mode}>
            {COMPARISON[mode].map((item, index) => (
              <li key={item} className="flex items-center gap-4 py-4 border-b border-[var(--grid-line)] line-in" style={{ '--from': '20px', animationDelay: `${index * 70}ms` }}>
                <span className={`w-2 h-2 rounded-full shrink-0 ${mode === 'agent' ? 'bg-[var(--accent)]' : 'bg-[var(--muted)]'}`} />
                <span className="text-lg text-[var(--ink)]">{item}</span>
              </li>
            ))}
          </ul>
        </div>
      </div>
    </section>
  );
}

function Closing() {
  return (
    <section className="relative py-32 text-center px-4 overflow-hidden">
      <div className="orb orb--a w-[36vw] h-[36vw] left-[10%] top-0" />
      <div className="orb orb--b w-[30vw] h-[30vw] right-[12%] bottom-0" style={{ animationDelay: '-5s' }} />
      <h2 className="relative serif-display text-[clamp(2.8rem,6vw,6rem)] max-w-[16ch] mx-auto">Bring a CSV and a goal. <span className="serif-accent">Leave with a model.</span></h2>
      <div className="relative mt-10 flex justify-center">
        <Link to="/login" className="btn-solid">Get started <ArrowRight className="w-4 h-4" /></Link>
      </div>
    </section>
  );
}

function Footer() {
  return (
    <footer className="section-accent">
      <div className="max-w-[1400px] mx-auto px-4 sm:px-6 lg:px-10">
        <div className="grid sm:grid-cols-2 lg:grid-cols-4">
          {[
            ['Platform', [['Pipeline', '#pipeline'], ['Capabilities', '#capabilities'], ['Why an agent', '#compare']]],
            ['Pipeline', [['Upload & quarantine', '#pipeline'], ['Preparation', '#pipeline'], ['Training', '#pipeline']]],
            ['Models', [['Classification', '#capabilities'], ['Regression', '#capabilities'], ['Registry', '#pipeline']]],
            ['Security', [['Isolated sandbox', '#capabilities'], ['Private quarantine', '#pipeline'], ['Audit timeline', '#capabilities']]],
          ].map(([title, links]) => (
            <div key={title} className="bp-cell border-t-0 p-6 sm:p-8">
              <h3 className="font-serif italic text-2xl">{title}</h3>
              <ul className="mt-4 space-y-1.5 font-mono text-[12px]">
                {links.map(([label, href]) => <li key={label}><SectionLink to={href.slice(1)} className="hover:underline underline-offset-4">{label}</SectionLink></li>)}
              </ul>
            </div>
          ))}
        </div>
        <div className="bp-cell border-t-0 px-6 sm:px-8 py-10 overflow-hidden">
          <p className="font-display font-semibold tracking-[-0.06em] leading-[0.8] text-[clamp(6rem,24vw,22rem)]" aria-hidden="true">ADS</p>
        </div>
        <div className="bp-cell border-t-0 px-6 sm:px-8 py-5 flex flex-wrap justify-between gap-3 font-mono text-[12px]">
          <span>© {new Date().getFullYear()} ADS — Automated Data Science</span>
          <span>Autonomous tabular machine learning</span>
        </div>
      </div>
    </footer>
  );
}

export default function LandingPage() {
  return (
    <div className="min-h-screen bg-[var(--bg)] text-[var(--ink)] overflow-x-clip">
      <a href="#/landing" onClick={goTo('main')} className="sr-only focus:not-sr-only focus:fixed focus:top-3 focus:left-3 focus:z-[60] focus:p-3 focus:bg-[var(--accent)] focus:text-[var(--accent-ink)] focus:rounded-md">Skip to content</a>
      <Header />
      <main id="main">
        <Hero />
        <Statement />
        <ScaleCard />
        <Capabilities />
        <Pipeline />
        <Features />
        <Compare />
        <Closing />
      </main>
      <Footer />
    </div>
  );
}
