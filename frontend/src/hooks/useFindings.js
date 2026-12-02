import { findingsService } from '../services/api/pending.api.js';

/**
 * Integration point for findings. Replace the body with a real request once a verified
 * contract exists, returning FindingView objects (see services/api/types.js).
 * @returns {{ status: 'unavailable'|'loading'|'success'|'error', findings: import('../services/api/types.js').FindingView[], error: Error|null, reload: () => void }}
 */
export function useFindings() {
  return {
    status: findingsService.available ? 'success' : 'unavailable',
    findings: [],
    error: null,
    reload: () => {},
  };
}
