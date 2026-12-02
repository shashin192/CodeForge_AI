const TONES = {
  neutral: 'bg-line-strong',
  success: 'bg-success',
  warning: 'bg-warning',
  danger: 'bg-danger',
};

/** A dot plus text, so status never relies on colour alone. */
export default function StatusIndicator({ tone = 'neutral', children }) {
  return (
    <span className="inline-flex items-center gap-1.5 text-xs font-medium whitespace-nowrap">
      <span aria-hidden="true" className={`size-2 rounded-full ${TONES[tone]}`} />
      {children}
    </span>
  );
}
