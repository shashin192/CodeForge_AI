import { useAppContext } from '../contexts/AppContext.jsx';

/** Repository data and actions for presentation components. */
export function useRepositories() {
  const { repositories, fieldNames, mapping, list, sync, load, requestSync, selectedKey, setSelectedKey } =
    useAppContext();

  return {
    repositories,
    fieldNames,
    mapping,
    status: list.status,
    error: list.error,
    skipped: list.skipped,
    refreshing: list.refreshing,
    sync,
    reload: load,
    requestSync,
    selected: repositories.find((repository) => repository.key === selectedKey) ?? null,
    selectedKey,
    setSelectedKey,
  };
}
