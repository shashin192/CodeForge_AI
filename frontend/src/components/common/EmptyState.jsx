import { Inbox } from 'lucide-react';

export default function EmptyState({ icon: Icon = Inbox, title, children, action }) {
  return (
    <div className="flex flex-col items-center px-4 py-8 text-center">
      <Icon aria-hidden="true" className="size-6 text-muted" />
      <p className="mt-2 font-semibold">{title}</p>
      {children && <div className="mt-1 max-w-md text-muted">{children}</div>}
      {action && <div className="mt-3 flex flex-wrap justify-center gap-2">{action}</div>}
    </div>
  );
}
