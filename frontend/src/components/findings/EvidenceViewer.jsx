/** Renders source evidence as text with line numbers. Content is never interpreted as HTML. */
export default function EvidenceViewer({ code, filePath, startLine }) {
  if (!code) return <p className="text-muted">No source evidence was provided.</p>;
  const lines = String(code).replace(/\n$/, '').split('\n');
  const first = Number.isInteger(startLine) ? startLine : 1;

  return (
    <figure className="overflow-hidden rounded border border-line">
      <figcaption className="border-b border-line bg-subtle px-3 py-1.5 font-mono text-xs break-all">
        {filePath ?? 'Evidence snippet'}
      </figcaption>
      <pre tabIndex={0} className="overflow-x-auto bg-graphite py-2 font-mono text-xs leading-5 text-[#dde3e9]">
        {lines.map((line, index) => (
          <div key={index} className="flex px-3">
            <span aria-hidden="true" className="w-10 shrink-0 pr-3 text-right text-graphite-text select-none">{first + index}</span>
            <code>{line || ' '}</code>
          </div>
        ))}
      </pre>
    </figure>
  );
}
