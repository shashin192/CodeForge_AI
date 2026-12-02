import { X } from 'lucide-react';
import { useEffect, useId, useRef } from 'react';

/** Native modal dialog: provides focus containment and Escape to close. */
export default function Modal({ open, title, onClose, children }) {
  const ref = useRef(null);
  const titleId = useId();

  useEffect(() => {
    const dialog = ref.current;
    if (!dialog) return;
    if (open && !dialog.open) dialog.showModal();
    if (!open && dialog.open) dialog.close();
  }, [open]);

  return (
    <dialog
      ref={ref}
      aria-labelledby={titleId}
      className="w-[min(30rem,calc(100vw-2rem))]"
      onCancel={(event) => {
        event.preventDefault();
        onClose();
      }}
      onClick={(event) => {
        if (event.target === ref.current) onClose();
      }}
    >
      {open && (
        <div>
          <div className="panel-header">
            <h2 id={titleId} className="panel-title">
              {title}
            </h2>
            <button type="button" className="btn-icon" onClick={onClose} aria-label="Close dialog">
              <X aria-hidden="true" className="size-4" />
            </button>
          </div>
          <div className="p-4">{children}</div>
        </div>
      )}
    </dialog>
  );
}
