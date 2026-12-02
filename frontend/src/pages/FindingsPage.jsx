import { ListChecks, Unplug } from 'lucide-react';
import { useState } from 'react';
import EmptyState from '../components/common/EmptyState.jsx';
import ErrorState from '../components/common/ErrorState.jsx';
import LoadingSkeleton from '../components/common/LoadingSkeleton.jsx';
import PageHeader from '../components/common/PageHeader.jsx';
import FindingCard from '../components/findings/FindingCard.jsx';
import FindingDetail from '../components/findings/FindingDetail.jsx';
import FindingFilters from '../components/findings/FindingFilters.jsx';
import { useFindings } from '../hooks/useFindings.js';
import { filterFindings } from '../utils/findings.js';

const NO_FILTERS = { query: '', severity: '', category: '', sort: 'severity' };

export default function FindingsPage() {
  const { status, findings, error, reload } = useFindings();
  const [filters, setFilters] = useState(NO_FILTERS);
  const [activeId, setActiveId] = useState(null);
  const visible = filterFindings(findings, filters);
  const active = visible.find((finding) => finding.id === activeId);
  const categories = [...new Set(findings.map((f) => f.category).filter(Boolean))].sort();

  let body;
  if (status === 'loading') body = <LoadingSkeleton label="Loading findings" />;
  else if (status === 'error') body = <ErrorState error={error} onRetry={reload} />;
  else if (status === 'unavailable') {
    body = (
      <EmptyState icon={Unplug} title="Findings are not connected">
        No findings endpoint has been verified, so nothing is listed. This says nothing about whether your code has issues.
        Filters become active when findings are returned.
      </EmptyState>
    );
  } else if (visible.length === 0) {
    body = (
      <EmptyState
        icon={ListChecks}
        title={findings.length ? 'No matching findings' : 'No findings returned'}
        action={findings.length > 0 && <button type="button" className="btn" onClick={() => setFilters(NO_FILTERS)}>Clear filters</button>}
      />
    );
  } else {
    body = (
      <div className="grid divide-y divide-line lg:grid-cols-2 lg:divide-x lg:divide-y-0">
        <ul className="divide-y divide-line">
          {visible.map((finding) => (
            <li key={finding.id}>
              <FindingCard finding={finding} active={finding.id === activeId} onSelect={setActiveId} />
            </li>
          ))}
        </ul>
        <div className="min-w-0">
          {active ? <FindingDetail finding={active} onClose={() => setActiveId(null)} /> : <EmptyState title="Select a finding" />}
        </div>
      </div>
    );
  }

  return (
    <>
      <PageHeader title="Findings" description="Evidence-backed findings returned by specialist agents." />
      <section className="panel" aria-label="Findings">
        <FindingFilters filters={filters} onChange={setFilters} categories={categories} disabled={findings.length === 0} />
        {body}
      </section>
    </>
  );
}
