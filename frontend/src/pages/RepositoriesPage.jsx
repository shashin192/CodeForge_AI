import { RefreshCw, Search } from 'lucide-react';
import { useState } from 'react';
import { Link } from 'react-router-dom';
import EmptyState from '../components/common/EmptyState.jsx';
import PageHeader from '../components/common/PageHeader.jsx';
import RepositoryCard from '../components/repositories/RepositoryCard.jsx';
import { summaryColumns } from '../components/repositories/repositoryColumns.js';
import RepositoryDataState from '../components/repositories/RepositoryDataState.jsx';
import RepositorySearch from '../components/repositories/RepositorySearch.jsx';
import RepositoryTable from '../components/repositories/RepositoryTable.jsx';
import SyncButton from '../components/repositories/SyncButton.jsx';
import { useAppContext } from '../contexts/AppContext.jsx';
import { useRepositories } from '../hooks/useRepositories.js';
import { FIELD_ROLES } from '../services/api/repositories.adapter.js';
import { humaniseKey, pluralise } from '../utils/formatters.js';
import { queryRepositories } from '../utils/repositoryQuery.js';

const NO_FILTERS = { query: '', language: '', sortKey: '', direction: 'asc' };

export default function RepositoriesPage() {
  const { preferences, updatePreferences } = useAppContext();
  const { repositories, fieldNames, mapping, status, refreshing, sync, reload } = useRepositories();
  const [filters, setFilters] = useState(NO_FILTERS);
  const set = (key) => (value) => setFilters((current) => ({ ...current, [key]: value }));

  const languages = [...new Set(repositories.map((r) => r.fields.language).filter(Boolean).map(String))].sort();
  const mappedRoles = FIELD_ROLES.filter(({ role }) => repositories.some((r) => r.fields[role] !== undefined));
  const usedKeys = new Set(mappedRoles.map(({ role }) => mapping[role]));
  const sortOptions = [
    { value: 'title', label: 'Displayed title' },
    ...mappedRoles.filter(({ role }) => role !== 'url').map(({ role, label }) => ({ value: `role:${role}`, label })),
    ...fieldNames.filter((key) => !usedKeys.has(key)).map((key) => ({ value: `raw:${key}`, label: humaniseKey(key) })),
  ];

  // Ignore selections that no longer exist after a reload or mapping change.
  const language = languages.includes(filters.language) ? filters.language : '';
  const sortKey = sortOptions.some((o) => o.value === filters.sortKey) ? filters.sortKey : '';
  const visible = queryRepositories(repositories, { ...filters, language, sortKey });
  const unmapped = repositories.length > 0 && Object.values(mapping).every((key) => !key);

  return (
    <>
      <PageHeader
        title="Repositories"
        description="Synchronize repositories from GitHub and browse the records stored by the backend."
        actions={
          <>
            <button type="button" className="btn" onClick={reload} disabled={refreshing || sync.status === 'running'}>
              <RefreshCw aria-hidden="true" className={`size-4 ${refreshing ? 'animate-spin' : ''}`} />
              Reload list
            </button>
            <SyncButton />
          </>
        }
      />

      {unmapped && (
        <p className="rounded-md border border-accent/30 bg-accent-soft px-4 py-3">
          Fields are shown as the server named them because the response schema is unverified.{' '}
          <Link to="/settings#field-mapping" className="link">Map fields</Link> to enable names, language filtering and GitHub links.
        </p>
      )}

      <section className="panel" aria-label="Synchronized repositories" aria-busy={refreshing}>
        {status === 'success' && repositories.length > 0 && (
          <RepositorySearch
            query={filters.query} onQuery={set('query')}
            languages={languages} language={language} onLanguage={set('language')}
            sortOptions={sortOptions} sortKey={sortKey} onSortKey={set('sortKey')}
            direction={filters.direction} onDirection={set('direction')}
            view={preferences.repositoryView}
            onView={(repositoryView) => updatePreferences({ repositoryView })}
          />
        )}
        <RepositoryDataState>
          <p role="status" className="px-4 py-2 text-xs text-muted">
            Showing {visible.length} of {pluralise(repositories.length, 'repository', 'repositories')}
          </p>
          {visible.length === 0 ? (
            <EmptyState
              icon={Search}
              title="No matching repositories"
              action={<button type="button" className="btn" onClick={() => setFilters(NO_FILTERS)}>Clear filters</button>}
            >
              Change the search text or language filter.
            </EmptyState>
          ) : preferences.repositoryView === 'cards' ? (
            <div className="grid gap-3 border-t border-line bg-canvas p-3 sm:grid-cols-2 xl:grid-cols-3">
              {visible.map((repository) => (
                <RepositoryCard key={repository.key} repository={repository} columns={summaryColumns(repositories)} />
              ))}
            </div>
          ) : (
            <RepositoryTable repositories={visible} />
          )}
        </RepositoryDataState>
      </section>
    </>
  );
}
