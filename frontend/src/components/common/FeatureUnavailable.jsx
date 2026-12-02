import { Unplug } from 'lucide-react';

export default function FeatureUnavailable({ title = 'Backend integration pending', children }) {
  return (
    <div className="flex items-start gap-3 p-4">
      <Unplug aria-hidden="true" className="mt-0.5 size-4 shrink-0 text-muted" />
      <div>
        <p className="font-medium">{title}</p>
        <p className="mt-0.5 text-muted">{children ?? 'No verified backend endpoint provides this yet.'}</p>
      </div>
    </div>
  );
}
