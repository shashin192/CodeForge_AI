/**
 * Repository response adapter.
 *
 * CONTRACT STATUS: UNVERIFIED. The FastAPI models / openapi.json were not available,
 * so no response field names are assumed. Records are displayed with whatever keys the
 * server returns. Once you have verified the schema, either fill in REPOSITORY_CONTRACT
 * below (for everyone) or map fields in Settings (for one browser).
 * Run `npm run contract` to print the real schema.
 */
import { safeHttpUrl } from '../../utils/formatters.js';
import { ApiError, messageFor } from './apiErrors.js';

export const FIELD_ROLES = [
  { role: 'id', label: 'Unique identifier', hint: 'Keeps detail links stable' },
  { role: 'name', label: 'Repository name' },
  { role: 'fullName', label: 'Full name' },
  { role: 'description', label: 'Description' },
  { role: 'language', label: 'Primary language', hint: 'Enables the language filter' },
  { role: 'visibility', label: 'Visibility' },
  { role: 'defaultBranch', label: 'Default branch' },
  { role: 'updatedAt', label: 'Last updated' },
  { role: 'syncedAt', label: 'Last synchronized' },
  { role: 'url', label: 'GitHub URL' },
];


export const REPOSITORY_CONTRACT = Object.freeze({
  listKey: 'repositories',

  fields: Object.freeze({
    id: 'id',
    name: 'name',
    fullName: 'full_name',
    description: 'description',
    language: 'language',
    visibility: 'is_private',
    defaultBranch: 'default_branch',
    updatedAt: 'last_pushed_at',
    syncedAt: 'metadata_synced_at',
    url: 'html_url',
  }),
});

const CREDENTIAL_KEY = /token|secret|password|passwd|authorization|credential|api_?key|private_?key/i;
const isPlainObject = (value) => value !== null && typeof value === 'object' && !Array.isArray(value);

/** Recursively drops credential-like keys so they can never reach the UI. */
function stripCredentials(value) {
  if (Array.isArray(value)) return value.map(stripCredentials);
  if (!isPlainObject(value)) return value;
  return Object.fromEntries(
    Object.entries(value)
      .filter(([key]) => !CREDENTIAL_KEY.test(key))
      .map(([key, child]) => [key, stripCredentials(child)]),
  );
}

/**
 * Validates the GET /api/repositories body.
 * @param {unknown} payload
 * @param {string} [listKey]
 * @returns {{ records: Record<string, unknown>[], skipped: number }}
 */
export function parseRepositoryList(payload, listKey = '') {
  const list = listKey && isPlainObject(payload) ? payload[listKey] : payload;

  if (!Array.isArray(list)) {
    let detail = `Received ${payload === null ? 'null' : typeof payload} instead of a list.`;
    if (isPlainObject(payload)) {
      const keys = Object.keys(payload).slice(0, 10).join(', ') || '(none)';
      detail = `Received an object with properties: ${keys}. Set the list property in Settings.`;
    }
    throw new ApiError('shape', messageFor('shape'), { details: [detail] });
  }

  const records = list.filter((item) => isPlainObject(item) && Object.keys(item).length > 0);
  if (list.length > 0 && records.length === 0) {
    throw new ApiError('shape', messageFor('shape'), { details: ['No list item is a non-empty object.'] });
  }
  return { records: records.map(stripCredentials), skipped: list.length - records.length };
}

/** Every key present in any record, in first-seen order. */
export function collectFieldNames(records) {
  return [...new Set(records.flatMap((record) => Object.keys(record)))];
}

/** Small non-cryptographic hash (FNV-1a) used only when no identifier field is mapped. */
function hashText(text) {
  let hash = 0x811c9dc5;
  for (let i = 0; i < text.length; i += 1) {
    hash ^= text.charCodeAt(i);
    hash = Math.imul(hash, 0x01000193);
  }
  return (hash >>> 0).toString(36);
}

const isScalar = (value) => ['string', 'number'].includes(typeof value) && value !== '';

/**
 * @param {Record<string, unknown>[]} records
 * @param {Record<string, string>} mapping role -> response key
 * @returns {import('./types.js').RepositoryView[]}
 */
export function toRepositoryViews(records, mapping) {
  const seen = new Map();

  return records.map((record, index) => {
    const fields = {};
    for (const { role } of FIELD_ROLES) {
      const key = mapping[role];
      if (!key || !Object.hasOwn(record, key)) continue;
      const value = record[key];
      if (value === null || value === '' || typeof value === 'object') continue;
      if (role === 'url') {
        const url = safeHttpUrl(value);
        if (url) fields.url = url;
      } else if (role === 'visibility' && typeof value === 'boolean' && /private/i.test(key)) {
        fields.visibility = value ? 'Private' : 'Public';
      } else {
        fields[role] = value;
      }
    }

    const firstText = Object.values(record).find((value) => typeof value === 'string' && value.trim());
    const title = String(fields.fullName ?? fields.name ?? firstText ?? `Record ${index + 1}`);

    const base = isScalar(fields.id) ? String(fields.id) : `r-${hashText(JSON.stringify(record))}`;
    const count = seen.get(base) ?? 0;
    seen.set(base, count + 1);

    return { key: count ? `${base}~${count}` : base, title, raw: record, fields };
  });
}
