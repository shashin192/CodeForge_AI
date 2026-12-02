import { FolderGit2 } from 'lucide-react';
import { useRepositories } from '../../hooks/useRepositories.js';
import EmptyState from '../common/EmptyState.jsx';
import ErrorState from '../common/ErrorState.jsx';
import LoadingSkeleton from '../common/LoadingSkeleton.jsx';
import SyncButton from './SyncButton.jsx';

/** Handles loading, failure, empty and partial states, then renders children with data. */
export default function RepositoryDataState({ children }) {
  const { repositories, status, error, skipped, reload } = useRepositories();

  if (status === 'loading') return <LoadingSkeleton label="Loading repositories" />;
  if (status === 'idle') {
    return (
      <EmptyState
        icon={FolderGit2}
        title="Repositories not loaded"
        action={
          <>
            <button type="button" className="btn" onClick={reload}>Load repositories</button>
            <SyncButton />
          </>
        }
      >
        Loaded data was cleared from this tab. Connect again or reload the list.
      </EmptyState>
    );
  }
  if (status === 'error') return <ErrorState error={error} onRetry={reload} />;

  return (
    <>
      {error && <div className="p-3"><ErrorState compact error={error} onRetry={reload} /></div>}
      {skipped > 0 && (
        <p role="status" className="border-b border-warning/40 bg-warning-soft px-4 py-2">
          Partial data: {skipped} returned item(s) were not valid records and are not shown.
        </p>
      )}
      {repositories.length === 0 ? (
        <EmptyState icon={FolderGit2} title="No repositories synchronized" action={<SyncButton />}>
          The server returned an empty list. Synchronize your GitHub repositories to populate it.
        </EmptyState>
      ) : (
        children
      )}
    </>
  );
}
