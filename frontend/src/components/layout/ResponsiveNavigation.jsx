import { X } from 'lucide-react';
import { useEffect, useRef } from 'react';
import { Brand, SidebarContent } from './Sidebar.jsx';

/** Navigation drawer for small screens. */
export default function ResponsiveNavigation({ open, onClose }) {
  const ref = useRef(null);

  useEffect(() => {
    const dialog = ref.current;
    if (open && !dialog.open) dialog.showModal();
    if (!open && dialog.open) dialog.close();
  }, [open]);

  useEffect(() => {
    const query = window.matchMedia('(min-width: 64rem)');
    const closeOnDesktop = (event) => event.matches && onClose();
    query.addEventListener('change', closeOnDesktop);
    return () => query.removeEventListener('change', closeOnDesktop);
  }, [onClose]);

  return (
    <dialog
      ref={ref}
      aria-label="Navigation"
      style={{ margin: 0, height: '100dvh', maxHeight: '100dvh', background: 'var(--color-graphite)', border: 0, borderRadius: 0 }}
      className="w-64"
      onCancel={(event) => {
        event.preventDefault();
        onClose();
      }}
      onClick={(event) => {
        if (event.target === ref.current) onClose();
      }}
    >
      {open && (
        <div className="flex h-full flex-col">
          <div className="flex h-14 items-center justify-between border-b border-graphite-line px-4">
            <Brand />
            <button type="button" onClick={onClose} aria-label="Close navigation" className="text-graphite-text">
              <X aria-hidden="true" className="size-5" />
            </button>
          </div>
          <SidebarContent onNavigate={onClose} />
        </div>
      )}
    </dialog>
  );
}
