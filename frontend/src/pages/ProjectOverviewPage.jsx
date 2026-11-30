import React from 'react';
import { Link } from 'react-router-dom';
import { ArrowRight } from 'lucide-react';
import { useProjectStore } from '../store/useProjectStore';

/*
 * Project overview, after north.cloud: uppercase project name, a ruled stat row in hairline
 * cells, then two columns of ruled rows (champion details, recent milestones) with diamond markers.
 */

function Row({ label, value }) {
  return (
    <div className="np-row flex items-baseline justify-between gap-6 pl-6 pr-1 py-4">
      <span className="font-mono text-[12.5px] text-[var(--muted)]">{label}</span>
      <span className="font-mono text-[13px] text-[var(--ink)] text-right truncate">{value}</span>
    </div>
  );
}

export default function ProjectOverviewPage() {
  const { getActiveProject } = useProjectStore();
  const project = getActiveProject();
  const isCompleted = project.status === 'Ready for Deployment' || project.status === 'Trained';
  const training = project.status === 'Training';
  const timeline = (project.timeline || []).slice(0, 5);

  return (
    <div>
      <section className="pb-10">
        <div className="flex flex-wrap items-center gap-x-4 gap-y-2 np-label">
          <span className="capitalize">{project.problemType || 'AutoML'}</span>
          <span aria-hidden="true">/</span>
          <span>Target: <span className="text-[var(--ink)]">{project.targetVariable || '—'}</span></span>
          <span aria-hidden="true">/</span>
          <span className="inline-flex items-center gap-2">
            <span className={`w-1.5 h-1.5 rotate-45 ${training ? 'bg-[#71c3f7] animate-pulse' : isCompleted ? 'bg-[var(--ink)]' : 'bg-[var(--muted)]'}`} />
            <span className="text-[var(--ink)]">{project.status || 'No status'}</span>
          </span>
        </div>
        <h1 className="display-xl mt-5 !text-[clamp(2.6rem,6vw,6rem)] break-words">{project.name}</h1>
        <div className="mt-8 grid gap-8 md:grid-cols-[1fr_auto] md:items-end">
          <p className="max-w-2xl font-mono text-[13px] leading-relaxed text-[var(--ink-secondary)]">
            {project.description || 'No goal was written for this project yet.'}
          </p>
          <div className="flex flex-wrap gap-2">
            <Link to="/assistant" className="np-pill np-pill--solid !h-11 !px-5">Open the agent<ArrowRight className="w-3.5 h-3.5" /></Link>
            <Link to="/registry" className="np-pill !h-11 !px-5">Model registry</Link>
          </div>
        </div>
      </section>

      <dl className="grid grid-cols-2 lg:grid-cols-4">
        {[
          [project.rowsCount?.toLocaleString() || '—', 'rows'],
          [project.columnsCount || '—', 'columns'],
          [`${project.missingValuesPct || 0}%`, 'missing values'],
          [project.bestModel || 'Pending', 'champion model'],
        ].map(([value, label], index) => (
          <div key={label} className="bp-cell -ml-px -mt-px px-6 py-8 min-w-0">
            <dt className="sr-only">{label}</dt>
            <dd className={`np-num text-[var(--ink)] truncate ${index === 3 ? 'text-[clamp(1.4rem,2.2vw,2.2rem)] normal-case' : 'text-[clamp(2.4rem,4vw,4rem)]'}`}>{value}</dd>
            <dd className="np-label mt-3">{label}</dd>
          </div>
        ))}
      </dl>

      <div className="mt-16 grid gap-16 xl:grid-cols-[minmax(0,1fr)_minmax(0,1.4fr)]">
        <section aria-labelledby="champion-h">
          <h2 id="champion-h" className="display-md !text-[clamp(1.6rem,2.6vw,2.4rem)] mb-6">Champion</h2>
          <div>
            <Row label="Model" value={project.bestModel || 'Not selected'} />
            {project.bestF1 != null && <Row label="Weighted F1" value={project.bestF1.toFixed(4)} />}
            {project.bestAccuracy != null && <Row label="Test accuracy" value={`${(project.bestAccuracy * 100).toFixed(1)}%`} />}
            {project.bestMse != null && <Row label="Validation MSE" value={project.bestMse.toFixed(4)} />}
            <Row label="Class balancing" value={project.balancingMethod || 'Default'} />
            <Row label="Models tested" value={`${project.modelsTestedCount || 0} variants`} />
          </div>
        </section>

        <section aria-labelledby="milestones-h">
          <div className="flex items-end justify-between mb-6">
            <h2 id="milestones-h" className="display-md !text-[clamp(1.6rem,2.6vw,2.4rem)]">Recent<br />milestones</h2>
            <Link to="/timeline" className="np-pill">Full timeline<ArrowRight className="w-3.5 h-3.5" /></Link>
          </div>
          {timeline.length === 0 ? (
            <div className="np-row pl-6 py-6 font-mono text-[13px] text-[var(--muted)]">Nothing recorded yet. The agent writes each step here as it works.</div>
          ) : (
            <ol>
              {timeline.map((event, index) => (
                <li key={index} className="np-row grid grid-cols-[1fr_auto] gap-x-6 gap-y-1 pl-6 pr-1 py-5">
                  <h3 className="np-title text-[20px] text-[var(--ink)]">{event.title}</h3>
                  <span className="font-mono text-[11px] text-[var(--muted)] whitespace-nowrap pt-1.5">{event.time}</span>
                  {event.desc && <p className="col-span-2 font-mono text-[12.5px] leading-relaxed text-[var(--ink-secondary)]">{event.desc}</p>}
                </li>
              ))}
            </ol>
          )}
        </section>
      </div>
    </div>
  );
}
