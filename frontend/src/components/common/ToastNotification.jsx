import { CircleAlert, CircleCheck, TriangleAlert, X } from 'lucide-react';
import { useEffect } from 'react';
import { useAppContext } from '../../contexts/AppContext.jsx';

const STYLES = {
  success: [CircleCheck, 'border-success/50 bg-success-soft text-success'],
  warning: [TriangleAlert, 'border-warning/50 bg-warning-soft text-warning'],
  error: [CircleAlert, 'border-danger/50 bg-danger-soft text-danger'],
};

function Toast({ toast, onDismiss }) {
  const [Icon, classes] = STYLES[toast.tone];

  useEffect(() => {
    if (toast.tone !== 'success') return undefined;
    const timer = setTimeout(() => onDismiss(toast.id), 6000);
    return () => clearTimeout(timer);
  }, [toast.id, toast.tone]); // eslint-disable-line react-hooks/exhaustive-deps

  return (
    <div className={`pointer-events-auto flex items-start gap-2 rounded-md border p-3 ${classes}`}>
      <Icon aria-hidden="true" className="mt-0.5 size-4 shrink-0" />
      <p className="flex-1 text-ink">{toast.message}</p>
      <button type="button" onClick={() => onDismiss(toast.id)} aria-label="Dismiss notification">
        <X aria-hidden="true" className="size-4" />
      </button>
    </div>
  );
}

export default function ToastRegion() {
  const { toasts, dismissToast } = useAppContext();
  return (
    <div aria-live="polite" className="pointer-events-none fixed right-4 bottom-4 left-4 z-30 ml-auto max-w-sm space-y-2">
      {toasts.map((toast) => (
        <Toast key={toast.id} toast={toast} onDismiss={dismissToast} />
      ))}
    </div>
  );
}
