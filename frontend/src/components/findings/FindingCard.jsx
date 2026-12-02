import FindingSeverity from './FindingSeverity.jsx';

export default function FindingCard({ finding, active, onSelect }) {
  return (
    <button
      type="button"
      aria-pressed={active}
      onClick={() => onSelect(finding.id)}
      className={`block w-full border-l-2 px-4 py-3 text-left ${active ? 'border-accent bg-accent-soft' : 'border-transparent hover:bg-canvas'}`}
    >
      <span className="flex flex-wrap items-center gap-2">
        <FindingSeverity severity={finding.severity} />
        {finding.category && <span className="text-xs text-muted">{finding.category}</span>}
      </span>
      <span className="mt-1 block font-medium">{finding.title}</span>
      {finding.filePath && (
        <span className="mt-0.5 block font-mono text-xs break-all text-muted">
          {finding.filePath}{finding.line ? `:${finding.line}` : ''}
        </span>
      )}
    </button>
  );
}
