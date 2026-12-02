import { SEVERITIES } from './constants.js';

const rank = (finding) => {
  const index = SEVERITIES.indexOf(String(finding.severity ?? '').toLowerCase());
  return index === -1 ? SEVERITIES.length : index;
};

/** Pure filtering and sorting for findings view models. */
export function filterFindings(findings, { query, severity, category, sort }) {
  const needle = query.trim().toLowerCase();
  const result = findings.filter(
    (f) =>
      (!severity || String(f.severity ?? '').toLowerCase() === severity) &&
      (!category || f.category === category) &&
      (!needle || [f.title, f.filePath, f.description].some((v) => String(v ?? '').toLowerCase().includes(needle))),
  );
  return result.sort((a, b) => {
    if (sort === 'title') return String(a.title).localeCompare(String(b.title));
    if (sort === 'file') return String(a.filePath ?? '').localeCompare(String(b.filePath ?? ''));
    return rank(a) - rank(b);
  });
}
