import { ExternalLink } from 'lucide-react';
import { Link } from 'react-router-dom';
import { detailPath } from './repositoryColumns.js';

export default function RepositoryCard({ repository, columns }) {
  return (
    <article className="panel flex min-w-0 flex-col p-4">
      <h3 className="font-semibold break-all">
        <Link to={detailPath(repository)} className="link">{repository.title}</Link>
      </h3>
      {repository.fields.description && <p className="mt-1 line-clamp-3 text-muted">{repository.fields.description}</p>}
      <dl className="mt-3 space-y-1 text-xs">
        {columns.map((column) => (
          <div key={column.id} className="flex justify-between gap-3">
            <dt className="text-muted">{column.label}</dt>
            <dd className="truncate">{column.render(repository)}</dd>
          </div>
        ))}
      </dl>
      {repository.fields.url && (
        <a href={repository.fields.url} target="_blank" rel="noreferrer" className="link mt-3 inline-flex items-center gap-1 text-xs">
          Open on GitHub <ExternalLink aria-hidden="true" className="size-3" />
        </a>
      )}
    </article>
  );
}
