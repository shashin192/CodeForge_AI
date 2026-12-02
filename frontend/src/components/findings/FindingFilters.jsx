import { SEVERITIES } from '../../utils/constants.js';

export default function FindingFilters({ filters, onChange, categories, disabled }) {
  const set = (key) => (event) => onChange({ ...filters, [key]: event.target.value });
  const selects = [
    ['severity', 'Severity', [['', 'All severities'], ...SEVERITIES.map((s) => [s, s[0].toUpperCase() + s.slice(1)])]],
    ['category', 'Category', [['', 'All categories'], ...categories.map((c) => [c, c])]],
    ['sort', 'Sort by', [['severity', 'Severity'], ['title', 'Title'], ['file', 'File']]],
  ];

  return (
    <div className="flex flex-wrap gap-3 border-b border-line p-3">
      <div className="min-w-48 flex-1">
        <label className="label" htmlFor="finding-search">Search findings</label>
        <input id="finding-search" type="search" className="field" placeholder="Title, file or description" value={filters.query} onChange={set('query')} disabled={disabled} />
      </div>
      {selects.map(([key, label, options]) => (
        <div key={key} className="w-40">
          <label className="label" htmlFor={`finding-${key}`}>{label}</label>
          <select id={`finding-${key}`} className="field" value={filters[key]} onChange={set(key)} disabled={disabled}>
            {options.map(([value, text]) => <option key={value} value={value}>{text}</option>)}
          </select>
        </div>
      ))}
    </div>
  );
}
