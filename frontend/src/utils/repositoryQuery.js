const isBlank = (value) => value === undefined || value === null || value === '';

/** Reads a sort value. Sort keys are "role:<role>", "raw:<response key>" or "title". */
function sortValue(repository, sortKey) {
  if (sortKey === 'title') return repository.title;
  const [source, key] = [sortKey.slice(0, sortKey.indexOf(':')), sortKey.slice(sortKey.indexOf(':') + 1)];
  return source === 'role' ? repository.fields[key] : repository.raw[key];
}

/**
 * Pure search, language filter and sort over loaded repositories. Blank values sort last.
 */
export function queryRepositories(repositories, { query = '', language = '', sortKey = '', direction = 'asc' }) {
  const needle = query.trim().toLowerCase();
  const result = repositories.filter((repository) => {
    if (language && String(repository.fields.language) !== language) return false;
    if (!needle) return true;
    return [repository.title, ...Object.values(repository.raw)].some(
      (value) => !isBlank(value) && String(typeof value === 'object' ? JSON.stringify(value) : value).toLowerCase().includes(needle),
    );
  });
  if (!sortKey) return result;

  const factor = direction === 'desc' ? -1 : 1;
  return result.sort((a, b) => {
    const left = sortValue(a, sortKey);
    const right = sortValue(b, sortKey);
    if (isBlank(left) || isBlank(right)) return Number(isBlank(left)) - Number(isBlank(right));
    if (typeof left === 'number' && typeof right === 'number') return (left - right) * factor;
    return String(left).localeCompare(String(right), undefined, { numeric: true, sensitivity: 'base' }) * factor;
  });
}
