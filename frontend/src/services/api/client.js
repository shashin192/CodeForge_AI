import axios from 'axios';
import { API_BASE_URL, IS_DEV } from '../../utils/config.js';
import { ApiError, messageFor, toApiError } from './apiErrors.js';

const http = axios.create({ headers: { Accept: 'application/json' } });

let tokenProvider = () => null;

/** The token stays in application memory; the client only asks for it when sending a request. */
export function setTokenProvider(provider) {
  tokenProvider = provider;
}

/**
 * The single path for all HTTP traffic.
 * @param {{ method: 'get'|'post', path: string, data?: unknown, signal?: AbortSignal, timeout?: number }} options
 * @returns {Promise<{ status: number, data: unknown }>}
 */
export async function apiRequest({ method, path, data, signal, timeout = 30000 }) {
  if (!API_BASE_URL) throw new ApiError('config', messageFor('config'));

  const token = tokenProvider();
  try {
    const response = await http.request({
      baseURL: API_BASE_URL,
      url: path,
      method,
      data,
      signal,
      timeout,
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    });
    return { status: response.status, data: response.data };
  } catch (error) {
    const apiError = toApiError(error, token, navigator.onLine);
    // Log only method, path and classification. Never log headers, bodies or the raw error.
    if (IS_DEV && apiError.kind !== 'cancelled') {
      console.warn(`[api] ${method.toUpperCase()} ${path}: ${apiError.kind} ${apiError.status ?? ''}`);
    }
    throw apiError;
  }
}
