import { KeyRound, RefreshCw } from 'lucide-react';
import { useAppContext } from '../../contexts/AppContext.jsx';

export default function SyncButton() {
  const { auth, backend, sync, requestSync } = useAppContext();
  const running = sync.status === 'running';
  const Icon = auth === 'none' ? KeyRound : RefreshCw;
  let label = auth === 'none' ? 'Connect to synchronize' : 'Sync GitHub repositories';
  if (running) label = 'Synchronizing…';

  return (
    <button
      type="button"
      className="btn btn-primary"
      onClick={requestSync}
      disabled={running || backend === 'unconfigured'}
      aria-busy={running}
    >
      <Icon aria-hidden="true" className={`size-4 ${running ? 'animate-spin' : ''}`} />
      {label}
    </button>
  );
}
