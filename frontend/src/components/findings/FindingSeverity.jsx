const STYLES = {
  critical: 'border-danger bg-danger text-white',
  high: 'border-danger/50 bg-danger-soft text-danger',
  medium: 'border-warning/50 bg-warning-soft text-warning',
  low: 'border-accent/40 bg-accent-soft text-accent',
};

export default function FindingSeverity({ severity }) {
  const value = String(severity ?? '').toLowerCase();
  return (
    <span className={`inline-block rounded-sm border px-1.5 text-xs font-medium capitalize ${STYLES[value] ?? 'border-line-strong bg-subtle'}`}>
      {value || 'Unrated'}
    </span>
  );
}
