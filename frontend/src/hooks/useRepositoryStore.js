import { useCallback, useEffect, useRef, useState } from 'react';
import { fetchRepositories, syncRepositories } from '../services/api/repositories.api.js';
import { setTokenProvider } from '../services/api/client.js';
import { API_BASE_URL } from '../utils/config.js';

const EMPTY_LIST = { status: 'idle', records: [], skipped: 0, error: null, refreshing: false };
const IDLE_SYNC = { status: 'idle', error: null, httpStatus: null, refreshFailed: false };
const REJECTED = ['unauthorized', 'forbidden'];

/**
 * Owns the connection (token in memory only), the repository list and synchronization.
 * Instantiate once, in AppProvider.
 */
export function useRepositoryStore(listKey) {
  const tokenRef = useRef(null);
  const loadController = useRef(null);
  const syncController = useRef(null);

  const [auth, setAuth] = useState('none'); // none | unverified | accepted | rejected
  const [backend, setBackend] = useState(API_BASE_URL ? 'unknown' : 'unconfigured');
  const [list, setList] = useState(() => ({ ...EMPTY_LIST, status: API_BASE_URL ? 'loading' : 'idle' }));
  const [sync, setSync] = useState(IDLE_SYNC);

  setTokenProvider(() => tokenRef.current);

  const noteFailure = useCallback((error) => {
    if (error.status) setBackend('reachable');
    else if (['network', 'timeout', 'offline'].includes(error.kind)) setBackend('unreachable');
    else if (error.kind === 'shape') setBackend('reachable');
    if (REJECTED.includes(error.kind) && tokenRef.current) setAuth('rejected');
  }, []);

  /** @returns {Promise<boolean>} true when the list was loaded. */
  const load = useCallback(async () => {
    loadController.current?.abort();
    const controller = new AbortController();
    loadController.current = controller;
    setList((previous) => ({
      ...previous,
      status: previous.status === 'success' ? 'success' : 'loading',
      refreshing: true,
      error: null,
    }));

    try {
      const result = await fetchRepositories({ signal: controller.signal, listKey });
      if (controller.signal.aborted) return false;
      setBackend('reachable');
      setList({ status: 'success', ...result, error: null, refreshing: false });
      return true;
    } catch (error) {
      if (controller.signal.aborted) return false;
      noteFailure(error);
      setList((previous) => {
        // Keep previously loaded data on transient failures, never after an auth failure.
        const keep = previous.status === 'success' && !REJECTED.includes(error.kind);
        return keep
          ? { ...previous, error, refreshing: false }
          : { ...EMPTY_LIST, status: 'error', error };
      });
      return false;
    }
  }, [listKey, noteFailure]);

  const synchronise = useCallback(async () => {
    if (syncController.current || !tokenRef.current) return null;
    const controller = new AbortController();
    syncController.current = controller;
    setSync({ ...IDLE_SYNC, status: 'running' });

    try {
      const { status } = await syncRepositories({ signal: controller.signal });
      if (controller.signal.aborted) return null;
      setBackend('reachable');
      setAuth('accepted');
      const refreshed = await load();
      if (controller.signal.aborted) return null;
      const outcome = { status: 'succeeded', error: null, httpStatus: status, refreshFailed: !refreshed };
      setSync(outcome);
      return outcome;
    } catch (error) {
      if (controller.signal.aborted) return null;
      noteFailure(error);
      const outcome = { ...IDLE_SYNC, status: 'failed', error };
      setSync(outcome);
      return outcome;
    } finally {
      if (syncController.current === controller) syncController.current = null;
    }
  }, [load, noteFailure]);

  const reset = useCallback(() => {
    loadController.current?.abort();
    syncController.current?.abort();
    syncController.current = null;
    setList(EMPTY_LIST);
    setSync(IDLE_SYNC);
  }, []);

  const connect = useCallback(
    (token) => {
      reset();
      tokenRef.current = token;
      setAuth('unverified');
      load();
    },
    [load, reset],
  );

  const disconnect = useCallback(() => {
    reset();
    tokenRef.current = null;
    setAuth('none');
  }, [reset]);

  // Initial load, and reload if the configured list property changes.
  useEffect(() => {
    if (API_BASE_URL) load();
    else setList({ ...EMPTY_LIST, status: 'error', error: { kind: 'config', message: 'The API server is not configured. Set VITE_API_BASE_URL and restart the frontend.', details: [] } });
    return () => loadController.current?.abort();
  }, [load]);

  return { auth, backend, list, sync, load, synchronise, connect, disconnect };
}
