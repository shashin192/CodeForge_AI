import { createContext, useCallback, useContext, useMemo, useRef, useState } from 'react';
import { useRepositoryStore } from '../hooks/useRepositoryStore.js';
import {
  collectFieldNames,
  REPOSITORY_CONTRACT,
  toRepositoryViews,
} from '../services/api/repositories.adapter.js';
import { readPreference, writePreference } from '../utils/storage.js';
import { pluralise } from '../utils/formatters.js';

const AppContext = createContext(null);

const DEFAULT_PREFERENCES = { sidebarCollapsed: false, repositoryView: 'table' };

function initialContract() {
  const saved = readPreference('contract', {});
  return {
    listKey: typeof saved?.listKey === 'string' ? saved.listKey : REPOSITORY_CONTRACT.listKey,
    fields: { ...REPOSITORY_CONTRACT.fields, ...(saved?.fields ?? {}) },
  };
}

export function AppProvider({ children }) {
  const [contract, setContract] = useState(initialContract);
  const [preferences, setPreferences] = useState(() => ({
    ...DEFAULT_PREFERENCES,
    ...readPreference('preferences', {}),
  }));
  const [selectedKey, setSelectedKey] = useState('');
  const [connectOpen, setConnectOpen] = useState(false);
  const [toasts, setToasts] = useState([]);
  const toastId = useRef(0);

  const store = useRepositoryStore(contract.listKey);
  const { records } = store.list;

  const repositories = useMemo(() => toRepositoryViews(records, contract.fields), [records, contract.fields]);
  const fieldNames = useMemo(() => collectFieldNames(records), [records]);

  const dismissToast = useCallback((id) => {
    setToasts((current) => current.filter((toast) => toast.id !== id));
  }, []);

  const notify = useCallback((tone, message) => {
    toastId.current += 1;
    const id = toastId.current;
    setToasts((current) => [...current.slice(-2), { id, tone, message }]);
  }, []);

  const saveContract = useCallback((next) => {
    setContract(next);
    return writePreference('contract', next);
  }, []);

  const updatePreferences = useCallback((patch) => {
    setPreferences((current) => {
      const next = { ...current, ...patch };
      writePreference('preferences', next);
      return next;
    });
  }, []);

  const { synchronise, auth } = store;

  /** Starts a sync, or asks for a token first. Reports only what the server confirmed. */
  const requestSync = useCallback(async () => {
    if (auth === 'none') {
      setConnectOpen(true);
      return;
    }
    const outcome = await synchronise();
    if (!outcome) return;
    if (outcome.status === 'failed') {
      notify('error', `Synchronization failed. ${outcome.error.message}`);
    } else if (outcome.refreshFailed) {
      notify('warning', `Sync request succeeded (HTTP ${outcome.httpStatus}), but the list could not be reloaded.`);
    } else if (outcome.httpStatus === 202) {
      notify('success', 'The server accepted the sync request (HTTP 202). It may still be processing.');
    } else {
      notify('success', `The server confirmed synchronization (HTTP ${outcome.httpStatus}). List reloaded.`);
    }
  }, [auth, synchronise, notify]);

  const disconnect = useCallback(() => {
    store.disconnect();
    setSelectedKey('');
    notify('success', `Token and ${pluralise(records.length, 'loaded record')} cleared from this tab.`);
  }, [store.disconnect, records.length, notify]);

  const connect = useCallback(
    (token) => {
      setSelectedKey('');
      store.connect(token);
      setConnectOpen(false);
    },
    [store.connect],
  );

  const value = {
    ...store,
    connect,
    disconnect,
    requestSync,
    repositories,
    fieldNames,
    mapping: contract.fields,
    contract,
    saveContract,
    preferences,
    updatePreferences,
    selectedKey,
    setSelectedKey,
    connectOpen,
    openConnect: () => setConnectOpen(true),
    closeConnect: () => setConnectOpen(false),
    toasts,
    notify,
    dismissToast,
  };

  return <AppContext.Provider value={value}>{children}</AppContext.Provider>;
}

export function useAppContext() {
  const context = useContext(AppContext);
  if (!context) throw new Error('useAppContext must be used inside AppProvider');
  return context;
}
