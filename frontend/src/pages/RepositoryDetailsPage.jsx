import { ExternalLink, FolderGit2 } from 'lucide-react';
import { useEffect } from 'react';
import { Link, useParams } from 'react-router-dom';
import EmptyState from '../components/common/EmptyState.jsx';
import FeatureUnavailable from '../components/common/FeatureUnavailable.jsx';
import PageHeader from '../components/common/PageHeader.jsx';
import Panel from '../components/common/Panel.jsx';
import RepositoryDataState from '../components/repositories/RepositoryDataState.jsx';
import { useRepositories } from '../hooks/useRepositories.js';
import { FIELD_ROLES } from '../services/api/repositories.adapter.js';
import { formatDateTime, formatValue, humaniseKey } from '../utils/formatters.js';

const PENDING_SECTIONS = [
  ['Language distribution', 'No endpoint provides language statistics.'],
  ['Latest commit', 'No endpoint provides commit information.'],
  ['File structure', 'No endpoint provides a file tree.'],
  ['Repository memory', 'No endpoint reports repository memory status.'],
];

function Details({ repository }) {
  const overview = FIELD_ROLES.filter(({ role }) => repository.fields[role] !== undefined && role !== 'url');

  return (
    <>
      <PageHeader
        title={repository.title}
        description={repository.fields.description}
        actions={
          repository.fields.url && (
            <a href={repository.fields.url} target="_blank" rel="noreferrer" className="btn">
              Open on GitHub <ExternalLink aria-hidden="true" className="size-4" />
            </a>
          )
        }
      />
      <div className="grid items-start gap-5 xl:grid-cols-3">
        <div className="min-w-0 space-y-5 xl:col-span-2">
          <Panel title="Repository overview">
            {overview.length ? (
              <dl className="grid sm:grid-cols-2">
                {overview.map(({ role, label }) => (
                  <div key={role} className="border-b border-line px-4 py-3">
                    <dt className="text-xs text-muted">{label}</dt>
                    <dd className="break-words">
                      {role.endsWith('At') ? formatDateTime(repository.fields[role]) : formatValue(repository.fields[role])}
                    </dd>
                  </div>
                ))}
              </dl>
            ) : (
              <p className="p-4 text-muted">
                No display fields are mapped. <Link to="/settings#field-mapping" className="link">Map fields</Link> or read the metadata below.
              </p>
            )}
          </Panel>
          <Panel title="Metadata returned by the server">
            <dl className="divide-y divide-line">
              {Object.entries(repository.raw).map(([key, value]) => (
                <div key={key} className="grid gap-1 px-4 py-2.5 sm:grid-cols-[14rem_1fr]">
                  <dt className="text-muted">{humaniseKey(key)} <code className="block font-mono text-xs">{key}</code></dt>
                  <dd className="font-mono text-xs break-all">{formatValue(value)}</dd>
                </div>
              ))}
            </dl>
          </Panel>
        </div>
        <div className="space-y-5">
          <Panel title="Analysis entry points">
            <div className="space-y-2 p-4">
              <Link to="/analysis" className="btn w-full">Open analysis workspace</Link>
              <Link to="/findings" className="btn w-full">View findings workspace</Link>
              <Link to="/history" className="btn w-full">View history workspace</Link>
              <p className="text-xs text-muted">Analysis execution is not connected yet.</p>
            </div>
          </Panel>
          {PENDING_SECTIONS.map(([title, reason]) => (
            <Panel key={title} title={title}>
              <FeatureUnavailable title="Awaiting backend integration">{reason}</FeatureUnavailable>
            </Panel>
          ))}
        </div>
      </div>
    </>
  );
}

export default function RepositoryDetailsPage() {
  const { repositoryKey } = useParams();
  const { repositories, status, setSelectedKey } = useRepositories();
  const repository = repositories.find((r) => r.key === repositoryKey);

  useEffect(() => {
    if (repository) setSelectedKey(repository.key);
  }, [repository?.key]); // eslint-disable-line react-hooks/exhaustive-deps

  if (repository) return <Details repository={repository} />;

  const back = <Link to="/repositories" className="btn">Back to repositories</Link>;
  return (
    <>
      <PageHeader title="Repository" actions={status !== 'success' && back} />
      <div className="panel">
        <RepositoryDataState>
          <EmptyState icon={FolderGit2} title="Repository not found" action={back}>
            This record is not in the loaded list. It may have changed since the link was created.
          </EmptyState>
        </RepositoryDataState>
      </div>
    </>
  );
}
