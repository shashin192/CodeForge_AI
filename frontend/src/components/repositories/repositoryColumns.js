import { formatDateTime, formatValue, humaniseKey } from '../../utils/formatters.js';

const SUMMARY_ROLES = [
  ['language', 'Language'],
  ['visibility', 'Visibility'],
  ['defaultBranch', 'Default branch'],
  ['updatedAt', 'Updated'],
  ['syncedAt', 'Synchronized'],
];

/**
 * Mapped fields when available; otherwise the first returned keys, shown as received.
 * @param {import('../../services/api/types.js').RepositoryView[]} repositories
 * @returns {{ id: string, label: string, render: (repository: object) => string }[]}
 */
export function summaryColumns(repositories) {
  const mapped = SUMMARY_ROLES.filter(([role]) => repositories.some((r) => r.fields[role] !== undefined));
  if (mapped.length) {
    return mapped.map(([role, label]) => ({
      id: role,
      label,
      render: (r) => (role.endsWith('At') ? formatDateTime(r.fields[role]) : formatValue(r.fields[role])),
    }));
  }
  const keys = [...new Set(repositories.flatMap((r) => Object.keys(r.raw)))].filter(
    (key) => !repositories.every((r) => r.raw[key] === r.title),
  );
  return keys.slice(0, 4).map((key) => ({
    id: key,
    label: humaniseKey(key),
    render: (r) => formatValue(r.raw[key]),
  }));
}

export const detailPath = (repository) => `/repositories/${encodeURIComponent(repository.key)}`;
