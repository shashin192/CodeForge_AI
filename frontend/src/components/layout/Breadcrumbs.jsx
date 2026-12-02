import { ChevronRight } from 'lucide-react';
import { Link, useLocation } from 'react-router-dom';
import { useRepositories } from '../../hooks/useRepositories.js';
import { NAV_ITEMS } from './navigation.js';

export default function Breadcrumbs() {
  const { pathname } = useLocation();
  const { repositories } = useRepositories();
  const [, section = '', child] = pathname.split('/');
  const current = NAV_ITEMS.find((item) => item.to === `/${section}`);
  const crumbs = [{ label: current?.label ?? 'Page not found', to: current?.to }];

  if (current && child) {
    // The router may or may not have decoded the segment; compare both forms.
    const match = repositories.find((r) => r.key === child || encodeURIComponent(r.key) === child);
    crumbs.push({ label: match?.title ?? 'Repository' });
  }

  return (
    <nav aria-label="Breadcrumb" className="min-w-0">
      <ol className="flex min-w-0 items-center gap-1.5">
        {crumbs.map((crumb, index) => {
          const last = index === crumbs.length - 1;
          return (
            <li key={crumb.label} className={`flex items-center gap-1.5 ${last ? 'min-w-0' : ''}`}>
              {index > 0 && <ChevronRight aria-hidden="true" className="size-3.5 shrink-0 text-muted" />}
              {last ? (
                <span aria-current="page" className="truncate font-semibold">
                  {crumb.label}
                </span>
              ) : (
                <Link to={crumb.to} className="text-muted hover:text-ink">
                  {crumb.label}
                </Link>
              )}
            </li>
          );
        })}
      </ol>
    </nav>
  );
}
