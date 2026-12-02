import { CircleAlert, KeyRound, RefreshCw, WifiOff } from 'lucide-react';
import { useAppContext } from '../../contexts/AppContext.jsx';

const TITLES = {
  config: 'API server not configured',
  offline: 'You are offline',
  network: 'API server unreachable',
  timeout: 'Request timed out',
  unauthorized: 'Authorization required',
  forbidden: 'Access refused',
  shape: 'Unrecognised response',
};

/** Human-readable API failure with the next useful action. `compact` renders a banner. */
export default function ErrorState({ error, onRetry, compact = false }) {
  const { openConnect } = useAppContext();
  const needsAuth = error.kind === 'unauthorized' || error.kind === 'forbidden';
  const Icon = needsAuth ? KeyRound : ['offline', 'network'].includes(error.kind) ? WifiOff : CircleAlert;

  return (
    <div
      role="alert"
      className={
        compact
          ? 'flex flex-wrap items-start gap-3 rounded-md border border-danger/40 bg-danger-soft p-3'
          : 'flex flex-col items-center px-4 py-8 text-center'
      }
    >
      <Icon aria-hidden="true" className="size-5 shrink-0 text-danger" />
      <div className={compact ? 'min-w-0 flex-1' : 'mt-2 max-w-lg'}>
        <p className="font-semibold">{TITLES[error.kind] ?? 'Request failed'}</p>
        <p className="text-muted">
          {error.message}
          {error.status ? ` (HTTP ${error.status})` : ''}
        </p>
        {error.details?.length > 0 && (
          <ul className="mt-1 font-mono text-xs break-words text-muted">
            {error.details.map((detail) => (
              <li key={detail}>{detail}</li>
            ))}
          </ul>
        )}
      </div>
      <div className={`flex flex-wrap gap-2 ${compact ? '' : 'mt-3'}`}>
        {needsAuth && (
          <button type="button" className="btn btn-primary" onClick={openConnect}>
            <KeyRound aria-hidden="true" className="size-4" /> Enter access token
          </button>
        )}
        {onRetry && error.kind !== 'config' && (
          <button type="button" className="btn" onClick={onRetry}>
            <RefreshCw aria-hidden="true" className="size-4" /> Retry
          </button>
        )}
      </div>
    </div>
  );
}
