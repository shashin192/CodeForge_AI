import { X } from 'lucide-react';
import { formatValue } from '../../utils/formatters.js';
import EvidenceViewer from './EvidenceViewer.jsx';
import FindingSeverity from './FindingSeverity.jsx';

export default function FindingDetail({ finding, onClose }) {
  const facts = [
    ['Category', finding.category],
    ['Affected file', finding.filePath],
    ['Line', finding.line],
    ['Confidence', finding.confidence],
    ['Agent', finding.agent],
    ['Commit / snapshot', finding.commit],
  ];

  return (
    <article className="space-y-4 p-4">
      <div className="flex items-start justify-between gap-3">
        <div>
          <FindingSeverity severity={finding.severity} />
          <h3 className="mt-1 font-semibold">{finding.title}</h3>
        </div>
        <button type="button" className="btn-icon" onClick={onClose} aria-label="Close finding details">
          <X aria-hidden="true" className="size-4" />
        </button>
      </div>
      <p>{finding.description || 'No description was provided.'}</p>
      <dl className="grid gap-x-4 gap-y-2 sm:grid-cols-2">
        {facts.map(([label, value]) => (
          <div key={label}>
            <dt className="text-xs text-muted">{label}</dt>
            <dd className="break-all">{formatValue(value)}</dd>
          </div>
        ))}
      </dl>
      <div>
        <h4 className="label">Evidence</h4>
        <EvidenceViewer code={finding.evidence} filePath={finding.filePath} startLine={finding.line} />
      </div>
      <div>
        <h4 className="label">Suggested remediation</h4>
        <p className="whitespace-pre-wrap">{finding.remediation || 'No remediation was provided.'}</p>
      </div>
    </article>
  );
}
