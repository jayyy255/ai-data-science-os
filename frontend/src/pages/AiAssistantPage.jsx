import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import {
  Activity, ArrowUp, Bot, Check, ChevronDown, CircleAlert, Cpu, Database, Eye,
  LoaderCircle, Lock, ShieldCheck, SlidersHorizontal, Square, Trash2, Trophy, Zap,
} from 'lucide-react';
import { useProjectStore } from '../store/useProjectStore';
import api, { errorMessage, streamAgent } from '../api';
import MarkdownContent from '../components/MarkdownContent';
import AgentRuns from '../components/AgentRuns';

const NO_MESSAGES = [];
const CATEGORY_ICONS = {
  dataset: Database, preprocessing: SlidersHorizontal, training: Cpu, results: Trophy,
  explainability: Eye, monitoring: Activity, action: Zap,
};
const MODE_LABELS = { gemini: 'Gemini planner', local: 'Rule-based planner' };

function suggestionsFor(project, tools) {
  const available = new Set(tools.filter(tool => tool.available).map(tool => tool.name));
  if (!available.has('model_leaderboard')) {
    return [
      'What data quality issues need attention?',
      'Summarize this dataset',
      'What preprocessing will be applied?',
      available.has('propose_training') ? 'Train the models' : 'What is the training status?',
    ];
  }
  return [
    'Why was the champion model selected?',
    `Which features influence ${project.targetVariable} most?`,
    available.has('drift_report') ? 'Is there any drift in production data?' : 'What data quality issues need attention?',
    'Show the best hyperparameter trials',
  ];
}

function formatArgs(args) {
  return Object.entries(args || {})
    .filter(([, value]) => value !== null && value !== '' && (typeof value !== 'object' || Array.isArray(value)))
    .map(([key, value]) => `${key}=${!Array.isArray(value) ? value : value.some(item => item && typeof item === 'object') ? `${value.length} item${value.length === 1 ? '' : 's'}` : value.join(', ')}`).join(' · ');
}

function StepRow({ step, pending }) {
  const failed = step.status === 'error';
  const args = formatArgs(step.args);
  return (
    <li className="agent-step">
      <span className={`agent-step-icon ${pending ? 'is-pending' : failed ? 'is-error' : 'is-ok'}`} aria-hidden="true">
        {pending ? <LoaderCircle className="w-3 h-3 animate-spin" /> : failed ? <CircleAlert className="w-3 h-3" /> : <Check className="w-3 h-3" />}
      </span>
      <div className="min-w-0 flex-1">
        <div className="flex flex-wrap items-baseline gap-x-2 gap-y-0.5">
          <span className="text-[13px] font-semibold text-[var(--ink)]">{step.title}</span>
          {args && <span className="font-mono text-[11px] text-[var(--muted)] break-all">{args}</span>}
          {step.kind === 'sandbox' && <span className="agent-tag">sandbox</span>}
          {!pending && Number.isFinite(step.duration_ms) && <span className="ml-auto font-mono text-[11px] text-[var(--muted)] tabular-nums">{step.duration_ms} ms</span>}
        </div>
        <p className={`text-xs leading-5 ${failed ? 'text-[var(--danger)]' : 'text-[var(--muted)]'}`}>
          {pending ? 'Running…' : step.headline}
        </p>
      </div>
    </li>
  );
}

function ToolTrace({ steps, planned = [], mode, live = false }) {
  const [open, setOpen] = useState(live);
  if (!steps.length && !planned.length) return null;
  const failures = steps.filter(step => step.status === 'error').length;
  const summary = live
    ? `Working — ${steps.length} of ${steps.length + planned.length} tool${steps.length + planned.length === 1 ? '' : 's'} done`
    : `Used ${steps.length} tool${steps.length === 1 ? '' : 's'}${failures ? `, ${failures} failed` : ''}`;
  return (
    <div className="agent-trace">
      <button type="button" className="agent-trace-toggle" aria-expanded={open} onClick={() => setOpen(value => !value)}>
        <span>{summary}</span>
        {mode && <span className="font-normal text-[var(--muted)]">· {MODE_LABELS[mode] || mode}</span>}
        <ChevronDown className={`ml-auto w-3.5 h-3.5 transition-transform ${open ? 'rotate-180' : ''}`} />
      </button>
      {open && (
        <ol className="agent-steps">
          {steps.map((step, index) => <StepRow key={index} step={step} />)}
          {planned.map((step, index) => <StepRow key={`planned-${index}`} step={step} pending />)}
        </ol>
      )}
    </div>
  );
}

function ProposalCard({ proposal, onConfirm, onDismiss }) {
  const status = proposal.status || 'pending';
  return (
    <div className="agent-proposal">
      <div className="flex items-start gap-3">
        <span className="agent-proposal-icon"><Zap className="w-4 h-4" /></span>
        <div className="min-w-0 flex-1">
          <p className="text-[13px] text-[var(--muted)]">Needs your confirmation</p>
          <p className="text-sm font-semibold text-[var(--ink)]">{proposal.title}</p>
          <p className="mt-0.5 text-xs leading-5 text-[var(--muted)]">{proposal.detail}</p>
        </div>
      </div>
      {status === 'pending' && (
        <div className="mt-3 flex flex-wrap gap-2">
          <button type="button" className="btn-taste-primary agent-btn" onClick={onConfirm}>Confirm and run</button>
          <button type="button" className="btn-taste-secondary agent-btn" onClick={onDismiss}>Dismiss</button>
        </div>
      )}
      {status === 'running' && <p className="mt-3 flex items-center gap-2 text-xs text-[var(--muted)]"><LoaderCircle className="w-3.5 h-3.5 animate-spin" />Applying…</p>}
      {status === 'done' && (
        <p className="mt-3 flex flex-wrap items-center gap-2 text-xs text-[var(--success)]">
          <Check className="w-3.5 h-3.5" />{proposal.note}
          {proposal.type === 'train' && <Link to="/training" className="underline underline-offset-2 text-[var(--ink)]">Open Training</Link>}
        </p>
      )}
      {status === 'failed' && (
        <p className="mt-3 flex flex-wrap items-center gap-2 text-xs text-[var(--danger)]">
          <CircleAlert className="w-3.5 h-3.5" />{proposal.note}
          <button type="button" className="underline underline-offset-2 text-[var(--ink)]" onClick={onConfirm}>Try again</button>
        </p>
      )}
      {status === 'dismissed' && <p className="mt-3 text-xs text-[var(--muted)]">Dismissed — nothing was changed.</p>}
    </div>
  );
}

function Toolbox({ catalog, activeTools, error }) {
  const groups = useMemo(() => {
    const byCategory = new Map();
    (catalog?.tools || []).forEach(tool => {
      if (!byCategory.has(tool.category)) byCategory.set(tool.category, { label: tool.category_label, tools: [] });
      byCategory.get(tool.category).tools.push(tool);
    });
    return [...byCategory.entries()];
  }, [catalog]);
  if (error) return <p className="text-xs text-[var(--danger)]">{error}</p>;
  if (!catalog) return <p className="text-xs text-[var(--muted)]">Loading tools…</p>;
  return (
    <div className="space-y-4">
      {groups.map(([category, group]) => {
        const Icon = CATEGORY_ICONS[category] || Database;
        return (
          <section key={category}>
            <h4 className="mb-1 flex items-center gap-1.5 text-[13px] font-semibold text-[var(--muted)]">
              <Icon className="w-3.5 h-3.5" />{group.label}
            </h4>
            <ul>
              {group.tools.map(tool => (
                <li key={tool.name} className={`agent-tool ${tool.available ? '' : 'is-locked'} ${activeTools.has(tool.name) ? 'is-active' : ''}`}
                  title={tool.available ? tool.description : tool.unavailable_reason}>
                  <span className="agent-tool-dot" aria-hidden="true">{!tool.available && <Lock className="w-3 h-3" />}</span>
                  <div className="min-w-0">
                    <p className="text-[13px] leading-5 text-[var(--ink)]">{tool.title}</p>
                    {!tool.available && <p className="text-[11px] leading-4 text-[var(--muted)]">{tool.unavailable_reason}</p>}
                  </div>
                </li>
              ))}
            </ul>
          </section>
        );
      })}
    </div>
  );
}

export default function AiAssistantPage() {
  const project = useProjectStore(state => state.getActiveProject());
  const messages = useProjectStore(state => state.chatHistories[project.id]) || NO_MESSAGES;
  const { addChatMessage, updateChatMessage, clearChatHistory, triggerTraining, applyFeatureTransformation, fetchProjectDetails } = useProjectStore();

  const [input, setInput] = useState('');
  const [live, setLive] = useState(null);
  const [catalog, setCatalog] = useState(null);
  const [catalogError, setCatalogError] = useState('');
  const [toolboxOpen, setToolboxOpen] = useState(false);
  const [searchParams] = useSearchParams();
  const [tab, setTab] = useState(searchParams.get('tab') === 'ask' ? 'ask' : 'run');
  const tabRef = useRef(tab);
  tabRef.current = tab;
  const abortRef = useRef(null);
  const liveRef = useRef(null);
  const scrollRef = useRef(null);
  const inputRef = useRef(null);
  const running = live !== null;
  liveRef.current = live;

  const loadCatalog = useCallback(async (projectId) => {
    if (!projectId) return;
    try {
      const { data } = await api.get(`/projects/${projectId}/agent/tools`, { params: { registry: tabRef.current === 'ask' ? 'chat' : 'run' } });
      setCatalog(data);
      setCatalogError('');
    } catch (err) { setCatalogError(errorMessage(err)); }
  }, []);

  // After a run changes the project, refresh the rest of the app and the tool availability.
  const projectId = project.id;
  const refreshProject = useCallback(() => {
    fetchProjectDetails(projectId).catch(() => {});
    loadCatalog(projectId);
  }, [projectId, fetchProjectDetails, loadCatalog]);

  useEffect(() => {
    setCatalog(null);
    loadCatalog(project.id);
    return () => abortRef.current?.abort();
  }, [project.id, project.status, tab, loadCatalog]);

  useEffect(() => {
    const element = scrollRef.current;
    if (element) element.scrollTop = element.scrollHeight;
  }, [messages, live]);

  useEffect(() => {
    const element = inputRef.current;
    if (!element) return;
    element.style.height = 'auto';
    element.style.height = `${Math.min(element.scrollHeight, 160)}px`;
  }, [input]);

  const send = async (text) => {
    const question = text.trim();
    const projectId = project.id;
    if (!question || running || !projectId) return;
    const history = messages.filter(message => message.text && !message.error).slice(-8)
      .map(message => ({ role: message.sender === 'user' ? 'user' : 'assistant', content: message.text.slice(0, 8000) }));
    addChatMessage(projectId, { sender: 'user', text: question });
    setInput('');
    setLive({ steps: [], planned: [], mode: catalog?.mode });
    const controller = new AbortController();
    abortRef.current = controller;
    try {
      let final = null;
      await streamAgent(projectId, { question, history }, (event) => {
        if (event.type === 'plan') setLive(state => state && { ...state, mode: event.mode, planned: event.tools });
        else if (event.type === 'step') setLive(state => {
          if (!state) return state;
          const index = state.planned.findIndex(item => item.tool === event.step.tool);
          return { ...state, steps: [...state.steps, event.step], planned: state.planned.filter((_, i) => i !== index) };
        });
        else if (event.type === 'final') final = event;
        else if (event.type === 'error') throw new Error(event.detail);
      }, controller.signal);
      if (!final) throw new Error('The agent stopped before answering. Please try again.');
      addChatMessage(projectId, {
        sender: 'ai', text: final.answer, steps: final.steps, mode: final.mode,
        proposals: final.proposals.map(proposal => ({ ...proposal, status: 'pending' })),
      });
    } catch (err) {
      if (err.name === 'AbortError') addChatMessage(projectId, { sender: 'ai', text: 'Stopped before finishing.', steps: liveRef.current?.steps || [], error: true });
      else addChatMessage(projectId, { sender: 'ai', text: err.message || 'The agent request failed.', error: true });
    } finally {
      abortRef.current = null;
      setLive(null);
      loadCatalog(projectId);
    }
  };

  const setProposal = (messageIndex, proposalIndex, patch) => updateChatMessage(project.id, messageIndex, message => ({
    ...message, proposals: message.proposals.map((proposal, i) => i === proposalIndex ? { ...proposal, ...patch } : proposal),
  }));

  const confirmProposal = async (messageIndex, proposalIndex, proposal) => {
    setProposal(messageIndex, proposalIndex, { status: 'running' });
    try {
      let note = 'Applied.';
      if (proposal.type === 'train') {
        await triggerTraining(project.id, proposal.params.imputation_method);
        note = 'Training queued.';
      } else if (proposal.type === 'transform') {
        await applyFeatureTransformation(project.id, proposal.params.feature_name, proposal.params.transformation);
        note = 'Transformation applied. Retrain to refresh the models.';
      } else if (proposal.type === 'champion') {
        await api.post(`/projects/${project.id}/champion`, proposal.params);
        await fetchProjectDetails(project.id);
        note = `${proposal.params.model_name} is now the champion.`;
      } else throw new Error('Unknown action.');
      setProposal(messageIndex, proposalIndex, { status: 'done', note });
    } catch (err) {
      setProposal(messageIndex, proposalIndex, { status: 'failed', note: err.response ? errorMessage(err) : err.message });
    } finally { loadCatalog(project.id); }
  };

  const tools = catalog?.tools || [];
  const availableCount = tools.filter(tool => tool.available).length;
  const activeTools = useMemo(() => new Set((live?.planned || []).map(item => item.tool)), [live]);
  const metric = project.problemType === 'regression' ? project.bestMse : project.bestF1;

  return (
    <>
    <div className="mb-8">
      <span className="genesis-badge-mint"><span className="genesis-beacon"></span>{tab === 'run' ? 'Runs on its own' : 'Answers from project records'}</span>
      <h1 className="text-3xl font-display font-bold text-white tracking-tight">Agent</h1>
      <p className="text-sm text-zinc-400">
        {tab === 'run'
          ? 'Give the agent a goal; it inspects the data, prepares features, trains, verifies and registers a model, and reports each step.'
          : 'Ask about this project. Answers come from its own runs, reports and drift checks; changes come back as cards you confirm.'}
      </p>
    </div>
    <div className="agent-layout">
      <aside className="agent-panel agent-toolbox" aria-label="Agent tools">
        <button type="button" className="flex w-full items-center justify-between gap-3 lg:hidden" aria-expanded={toolboxOpen} aria-controls="agent-toolbox-body" onClick={() => setToolboxOpen(value => !value)}>
          <span className="text-sm font-semibold text-[var(--ink)]">Tools{catalog ? ` · ${availableCount} of ${tools.length} available` : ''}</span>
          <ChevronDown className={`w-4 h-4 text-[var(--muted)] transition-transform ${toolboxOpen ? 'rotate-180' : ''}`} />
        </button>
        <div id="agent-toolbox-body" className={`${toolboxOpen ? 'block pt-4' : 'hidden'} lg:block`}>
          <div className="mb-4 border-b border-[var(--border)] pb-4">
            <p className="truncate text-sm font-semibold text-[var(--ink)]" title={project.name}>{project.name}</p>
            <p className="mt-0.5 text-xs text-[var(--muted)]">
              {project.rowsCount.toLocaleString()} rows · {project.problemType} · {project.status}
            </p>
            <p className="mt-0.5 text-xs text-[var(--muted)]">
              {project.bestModel && project.bestModel !== 'None'
                ? <>Champion <span className="text-[var(--ink)]">{project.bestModel}</span>{metric != null && ` · ${project.problemType === 'regression' ? 'MSE' : 'F1'} ${Math.abs(metric) >= 1000 ? Math.round(metric).toLocaleString() : Number(metric).toFixed(3)}`}</>
                : 'No trained model yet'}
            </p>
          </div>
          <div className="mb-3 hidden items-baseline justify-between lg:flex">
            <h3 className="text-sm font-semibold text-[var(--ink)]">Tools</h3>
            {catalog && <span className="font-mono text-[11px] text-[var(--muted)]">{availableCount}/{tools.length} available</span>}
          </div>
          <Toolbox catalog={catalog} activeTools={activeTools} error={catalogError} />
          <p className="mt-4 flex gap-2 border-t border-[var(--border)] pt-4 text-[11px] leading-4 text-[var(--muted)]">
            <ShieldCheck className="mt-0.5 w-3.5 h-3.5 shrink-0" />
            {tab === 'run'
              ? 'Tools unlock as the project progresses. In Agent mode the actions really run; choose “Ask before changes” to approve each one.'
              : 'Tools unlock as the project progresses. Ask mode only reads project records; changes come back as cards you confirm.'}
          </p>
        </div>
      </aside>

      <section className="agent-panel agent-chat" aria-label="Agent conversation">
        <header className="flex items-center gap-3 border-b border-[var(--border)] px-4 py-3 sm:px-5">
          <span className="agent-avatar"><Bot className="w-4 h-4" /></span>
          <div className="min-w-0 flex-1">
            <h2 className="sr-only">Project agent</h2>
            <div className="run-mode" role="tablist" aria-label="Agent mode">
              <button type="button" role="tab" aria-selected={tab === 'run'} onClick={() => setTab('run')}>Agent</button>
              <button type="button" role="tab" aria-selected={tab === 'ask'} onClick={() => setTab('ask')}>Ask</button>
            </div>
          </div>
          {catalog && (
            <span className="agent-tag" title={catalog.mode === 'gemini' ? 'Gemini chooses the tools and writes the answer' : 'Gemini is not configured, so tools are chosen by built-in rules'}>
              {MODE_LABELS[catalog.mode]}
            </span>
          )}
          {tab === 'ask' && messages.length > 0 && !running && (
            <button type="button" className="agent-icon-btn" aria-label="Clear conversation" title="Clear conversation" onClick={() => clearChatHistory(project.id)}>
              <Trash2 className="w-4 h-4" />
            </button>
          )}
        </header>

        {tab === 'run' ? (
          <AgentRuns project={project} tools={tools} planner={catalog?.mode} onProjectChanged={refreshProject} />
        ) : (<>
        <div ref={scrollRef} className="agent-messages" aria-live="polite">
          {messages.length === 0 && !running && (
            <div className="m-auto w-full max-w-xl py-6 text-center">
              <h3 className="text-xl font-semibold tracking-tight text-[var(--ink)]">Ask about {project.name}</h3>
              <p className="mx-auto mt-2 max-w-md text-sm leading-6 text-[var(--muted)]">
                The agent looks up the dataset profile, preprocessing plan, training runs and drift reports, then answers from what it found.
              </p>
              <div className="mt-6 grid gap-2 text-left sm:grid-cols-2">
                {suggestionsFor(project, tools).map(suggestion => (
                  <button key={suggestion} type="button" className="agent-suggestion" disabled={!catalog} onClick={() => send(suggestion)}>{suggestion}</button>
                ))}
              </div>
            </div>
          )}

          {messages.map((message, index) => message.sender === 'user' ? (
            <div key={index} className="agent-user-bubble">{message.text}</div>
          ) : (
            <article key={index} className="agent-reply">
              <ToolTrace steps={message.steps || []} mode={message.mode} />
              {message.error
                ? <p className="flex items-start gap-2 text-sm text-[var(--danger)]"><CircleAlert className="mt-0.5 w-4 h-4 shrink-0" />{message.text}</p>
                : <MarkdownContent>{message.text}</MarkdownContent>}
              {(message.proposals || []).map((proposal, proposalIndex) => (
                <ProposalCard key={proposalIndex} proposal={proposal}
                  onConfirm={() => confirmProposal(index, proposalIndex, proposal)}
                  onDismiss={() => setProposal(index, proposalIndex, { status: 'dismissed' })} />
              ))}
            </article>
          ))}

          {running && (
            <article className="agent-reply">
              {live.steps.length + live.planned.length > 0
                ? <ToolTrace steps={live.steps} planned={live.planned} mode={live.mode} live />
                : <p className="flex items-center gap-2 text-sm text-[var(--muted)]"><LoaderCircle className="w-4 h-4 animate-spin" />Choosing tools…</p>}
              {live.steps.length > 0 && live.planned.length === 0 && (
                <p className="flex items-center gap-2 text-sm text-[var(--muted)]"><LoaderCircle className="w-4 h-4 animate-spin" />Reading the results…</p>
              )}
            </article>
          )}
        </div>

        <footer className="border-t border-[var(--border)] p-3 sm:p-4">
          {messages.length > 0 && !running && (
            <div className="mb-3 flex gap-2 overflow-x-auto pb-1">
              {suggestionsFor(project, tools).map(suggestion => (
                <button key={suggestion} type="button" className="agent-chip" onClick={() => send(suggestion)}>{suggestion}</button>
              ))}
            </div>
          )}
          <form className="agent-composer" onSubmit={(event) => { event.preventDefault(); send(input); }}>
            <textarea
              ref={inputRef} rows={1} value={input} maxLength={4000}
              onChange={(event) => setInput(event.target.value)}
              onKeyDown={(event) => { if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) { event.preventDefault(); send(input); } }}
              aria-label="Message to the agent"
              placeholder="Ask about the data, models or drift — or ask it to retrain"
            />
            {running ? (
              <button type="button" className="agent-send" aria-label="Stop" title="Stop" onClick={() => abortRef.current?.abort()}>
                <Square className="w-3.5 h-3.5 fill-current" />
              </button>
            ) : (
              <button type="submit" className="agent-send" aria-label="Send message" disabled={!input.trim() || !project.id}>
                <ArrowUp className="w-4 h-4" />
              </button>
            )}
          </form>
        </footer>
        </>)}
      </section>
    </div>
    </>
  );
}
