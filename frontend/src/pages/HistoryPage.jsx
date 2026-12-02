import { useState } from 'react';
import FeatureUnavailable from '../components/common/FeatureUnavailable.jsx';
import PageHeader from '../components/common/PageHeader.jsx';

const VIEWS = [
  ['analyses', 'Previous analyses', 'Past analysis runs for the selected repository.'],
  ['compare', 'Commit comparison', 'Differences between the analysis results of two commits.'],
  ['new', 'Newly detected', 'Findings present in a later scan that were not recorded earlier.'],
  ['missing', 'Not detected later', 'Earlier findings that a later scan did not report. This does not show they were fixed.'],
  ['resolved', 'Verified resolved', 'Only findings whose resolution has been explicitly verified.'],
  ['unverified', 'Unverified historical', 'Earlier findings whose current state has not been confirmed.'],
];

export default function HistoryPage() {
  const [view, setView] = useState('analyses');
  const [, label, description] = VIEWS.find(([id]) => id === view);

  return (
    <>
      <PageHeader title="History" description="Compare analyses over time, using a conservative model of what changed." />
      <p className="rounded-md border border-warning/40 bg-warning-soft px-4 py-3">
        A finding that is missing from a later scan is not treated as resolved. Resolution requires verification.
      </p>
      <section className="panel" aria-label="Analysis history">
        <div role="group" aria-label="History view" className="flex flex-wrap gap-1 border-b border-line p-2">
          {VIEWS.map(([id, name]) => (
            <button
              key={id}
              type="button"
              aria-pressed={view === id}
              onClick={() => setView(id)}
              className={`rounded px-3 py-1.5 font-medium ${view === id ? 'bg-accent-soft text-accent' : 'text-muted hover:bg-subtle hover:text-ink'}`}
            >
              {name}
            </button>
          ))}
        </div>
        <div className="p-4 pb-0">
          <h2 className="font-semibold">{label}</h2>
          <p className="text-muted">{description}</p>
        </div>
        <FeatureUnavailable>No history endpoint has been verified, so there is no historical data to show.</FeatureUnavailable>
      </section>
    </>
  );
}
