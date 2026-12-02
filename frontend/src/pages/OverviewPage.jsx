import { Link } from 'react-router-dom';
import { AGENT_ICONS } from '../components/agents/agentIcons.js';
import { BackendStatus, GitHubStatus } from '../components/common/ConnectionStatus.jsx';
import FeatureUnavailable from '../components/common/FeatureUnavailable.jsx';
import PageHeader from '../components/common/PageHeader.jsx';
import Panel from '../components/common/Panel.jsx';
import StatusIndicator from '../components/common/StatusIndicator.jsx';
import { detailPath } from '../components/repositories/repositoryColumns.js';
import RepositoryDataState from '../components/repositories/RepositoryDataState.jsx';
import SyncButton from '../components/repositories/SyncButton.jsx';
import { useAppContext } from '../contexts/AppContext.jsx';
import { useRepositories } from '../hooks/useRepositories.js';
import { AGENTS, FEATURES } from '../utils/constants.js';
import { formatDateTime } from '../utils/formatters.js';
import { queryRepositories } from '../utils/repositoryQuery.js';

function NextStep() {
  const { auth } = useAppContext();
  const { repositories, status } = useRepositories();

  let text = 'Enter your temporary access token to connect GitHub access.';
  if (status === 'error') text = 'Resolve the API problem shown under repositories, then retry.';
  else if (auth === 'rejected') text = 'The server rejected the token. Enter a valid one.';
  else if (repositories.length) text = 'Open a repository to inspect the data the server returned.';
  else if (auth !== 'none') text = 'Synchronize your GitHub repositories to bring them into the workspace.';

  return (
    <div className="panel flex flex-wrap items-center justify-between gap-3 border-l-4 border-l-accent p-4">
      <div>
        <p className="text-xs font-medium text-muted">Next step</p>
        <p className="font-medium">{text}</p>
      </div>
      {repositories.length ? <Link to="/repositories" className="btn btn-primary">View repositories</Link> : <SyncButton />}
    </div>
  );
}

export default function OverviewPage() {
  const { repositories, status } = useRepositories();
  const hasSyncTimes = repositories.some((r) => r.fields.syncedAt !== undefined);
  const recent = (hasSyncTimes
    ? queryRepositories(repositories, { sortKey: 'role:syncedAt', direction: 'desc' })
    : repositories
  ).slice(0, 5);

  return (
    <>
      <PageHeader
        title="Welcome to CodeForge AI"
        description="A repository-aware engineering workspace that connects to your GitHub repositories and is designed to assist through six specialist agents with persistent context."
      />
      <NextStep />

      <dl className="panel grid divide-y divide-line sm:grid-cols-3 sm:divide-x sm:divide-y-0">
        <div className="p-4">
          <dt className="label">Repositories returned</dt>
          <dd className="text-2xl font-semibold tabular-nums">{status === 'success' ? repositories.length : '—'}</dd>
          {status !== 'success' && <dd className="text-xs text-muted">Not loaded</dd>}
        </div>
        <div className="p-4"><dt className="label">GitHub connection</dt><dd><GitHubStatus /></dd></div>
        <div className="p-4"><dt className="label">Backend connection</dt><dd><BackendStatus /></dd></div>
      </dl>

      <div className="grid items-start gap-5 xl:grid-cols-3">
        <Panel
          className="xl:col-span-2"
          title={hasSyncTimes ? 'Recently synchronized repositories' : 'Synchronized repositories'}
          actions={<Link to="/repositories" className="link text-xs">View all</Link>}
        >
          <RepositoryDataState>
            <ul className="divide-y divide-line">
              {recent.map((repository) => (
                <li key={repository.key} className="flex flex-wrap justify-between gap-2 px-4 py-3">
                  <Link to={detailPath(repository)} className="link break-all">{repository.title}</Link>
                  {repository.fields.syncedAt !== undefined && (
                    <span className="text-xs text-muted">{formatDateTime(repository.fields.syncedAt)}</span>
                  )}
                </li>
              ))}
            </ul>
            {!hasSyncTimes && (
              <p className="border-t border-line px-4 py-2 text-xs text-muted">
                Shown in server order. No synchronization timestamp field is mapped.
              </p>
            )}
          </RepositoryDataState>
        </Panel>

        <Panel title="Specialist agents" actions={<Link to="/agents" className="link text-xs">Directory</Link>}>
          <ul className="divide-y divide-line">
            {AGENTS.map((agent) => {
              const Icon = AGENT_ICONS[agent.id];
              return (
                <li key={agent.id}>
                  <Link to={`/agents?agent=${agent.id}`} className="flex items-center gap-2.5 px-4 py-2.5 hover:bg-canvas">
                    <Icon aria-hidden="true" className="size-4 text-accent" />
                    {agent.name}
                  </Link>
                </li>
              );
            })}
          </ul>
        </Panel>
      </div>

      <div className="grid gap-5 md:grid-cols-2">
        <Panel title="Repository activity">
          <FeatureUnavailable title="Not yet connected">No activity endpoint is available, so no timeline is shown.</FeatureUnavailable>
        </Panel>
        <Panel title="Recent analysis">
          <FeatureUnavailable title="Not yet connected">Analysis reports cannot be retrieved yet.</FeatureUnavailable>
        </Panel>
      </div>

      <Panel title="System capabilities in this frontend">
        <ul className="grid gap-px bg-line sm:grid-cols-2">
          {FEATURES.map((feature) => (
            <li key={feature.name} className="flex flex-wrap items-center justify-between gap-2 bg-surface px-4 py-2.5">
              {feature.name}
              <StatusIndicator tone={feature.connected ? 'success' : 'neutral'}>
                {feature.connected ? 'Integrated' : 'Not connected'}
              </StatusIndicator>
            </li>
          ))}
        </ul>
      </Panel>
    </>
  );
}
