/** Runtime configuration. This is the only module that reads Vite environment variables. */
const env = import.meta.env ?? {};

/**
 * Normalises the configured API base URL. "/" means "same origin" (dev proxy or reverse proxy).
 * @param {unknown} value
 * @returns {string} Empty string when not configured.
 */
function normaliseBaseUrl(value) {
  const text = typeof value === 'string' ? value.trim() : '';
  if (!text) return '';
  return text.replace(/\/+$/, '') || '/';
}

export const API_BASE_URL = normaliseBaseUrl(env.VITE_API_BASE_URL);
export const IS_DEV = Boolean(env.DEV);

/** Base URL safe for display: any embedded user:password is removed. */
export const API_BASE_URL_LABEL = API_BASE_URL.replace(/\/\/[^/@]*@/, '//');

/** True when a bearer token would travel over plain HTTP to a non-local host. */
export const IS_INSECURE_REMOTE =
  /^http:\/\//i.test(API_BASE_URL) && !/^http:\/\/(localhost|127\.0\.0\.1|\[::1\])(:|\/|$)/i.test(API_BASE_URL);
