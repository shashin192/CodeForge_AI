import { useId } from 'react';

export default function Panel({ title, actions, children, className = '' }) {
  const headingId = useId();
  return (
    <section className={`panel min-w-0 ${className}`} aria-labelledby={title ? headingId : undefined}>
      {title && (
        <div className="panel-header">
          <h2 id={headingId} className="panel-title">
            {title}
          </h2>
          {actions}
        </div>
      )}
      {children}
    </section>
  );
}
