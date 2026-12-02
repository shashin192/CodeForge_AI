export default function LoadingSkeleton({ rows = 5, label = 'Loading' }) {
  return (
    <div role="status" className="divide-y divide-line">
      <span className="sr-only">{label}…</span>
      {Array.from({ length: rows }, (_, index) => (
        <div key={index} aria-hidden="true" className="flex animate-pulse items-center gap-4 px-4 py-3">
          <div className="h-3.5 w-1/4 rounded-sm bg-subtle" />
          <div className="h-3.5 w-1/2 rounded-sm bg-subtle" />
          <div className="ml-auto h-3.5 w-16 rounded-sm bg-subtle" />
        </div>
      ))}
    </div>
  );
}
