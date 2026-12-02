/** Normalised API errors. Messages are safe to show in the UI. */
export class ApiError extends Error {
  /**
   * @param {string} kind
   * @param {string} message
   * @param {{ status?: number, details?: string[] }} [extra]
   */
  constructor(kind, message, { status, details = [] } = {}) {
    super(message);
    this.name = 'ApiError';
    this.kind = kind;
    this.status = status;
    this.details = details;
  }
}

const MESSAGES = {
  config: 'The API server is not configured. Set VITE_API_BASE_URL and restart the frontend.',
  offline: 'Your browser is offline. Reconnect to the network and try again.',
  network:
    'Could not reach the API server. Check that it is running, the base URL is correct, and CORS allows this origin.',
  timeout: 'The API server did not respond in time.',
  unauthorized: 'The server did not accept the credentials. Connect with a valid access token.',
  forbidden: 'The server refused this request. Check the permissions of your access token.',
  not_found: 'The server could not find this endpoint. Check the API base URL.',
  validation: 'The server rejected the request as invalid.',
  server: 'The API server reported an internal error. Check the backend logs.',
  http: 'The API request failed.',
  shape: 'The server responded in a format this frontend does not recognise.',
  cancelled: 'The request was cancelled.',
  unavailable: 'This feature has no backend integration yet.',
};

export const messageFor = (kind) => MESSAGES[kind] ?? MESSAGES.http;

/** Removes anything that looks like a credential, then truncates. */
export function redact(text, token) {
  let output = String(text);
  if (token) output = output.split(token).join('[redacted]');
  return output
    .replace(/\b(gh[pousr]_[A-Za-z0-9]+|github_pat_[A-Za-z0-9_]+)/g, '[redacted]')
    .replace(/Bearer\s+[^\s"',]+/gi, 'Bearer [redacted]')
    .slice(0, 300);
}

/**
 * Reads FastAPI's conventional `detail` field when present. Submitted input values are ignored.
 * @returns {string[]}
 */
export function extractDetails(body, token) {
  const detail = body && typeof body === 'object' ? body.detail : undefined;
  if (typeof detail === 'string') return [redact(detail, token)];
  if (!Array.isArray(detail)) return [];
  return detail
    .filter((item) => item && typeof item.msg === 'string')
    .slice(0, 5)
    .map((item) => {
      const where = Array.isArray(item.loc) ? `${item.loc.join('.')}: ` : '';
      return redact(`${where}${item.msg}`, token);
    });
}

function kindForStatus(status) {
  if (status === 401) return 'unauthorized';
  if (status === 403) return 'forbidden';
  if (status === 404) return 'not_found';
  if (status === 422) return 'validation';
  if (status >= 500) return 'server';
  return 'http';
}

/**
 * Converts an Axios error into an ApiError without retaining the request (which holds the token).
 * @returns {ApiError}
 */
export function toApiError(error, token, isOnline = true) {
  if (error instanceof ApiError) return error;
  if (error?.code === 'ERR_CANCELED') return new ApiError('cancelled', messageFor('cancelled'));

  const response = error?.response;
  if (response) {
    const kind = kindForStatus(response.status);
    return new ApiError(kind, messageFor(kind), {
      status: response.status,
      details: extractDetails(response.data, token),
    });
  }

  let kind = 'network';
  if (error?.code === 'ECONNABORTED' || error?.code === 'ETIMEDOUT') kind = 'timeout';
  else if (!isOnline) kind = 'offline';
  return new ApiError(kind, messageFor(kind));
}
