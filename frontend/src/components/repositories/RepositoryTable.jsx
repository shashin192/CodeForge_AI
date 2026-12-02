import { Link } from 'react-router-dom';
import { detailPath, summaryColumns } from './repositoryColumns.js';

export default function RepositoryTable({ repositories }) {
  const columns = summaryColumns(repositories);

  return (
    <div className="overflow-x-auto" role="region" aria-label="Repository table" tabIndex={0}>
      <table className="w-full text-left">
        <thead className="bg-subtle text-xs text-muted">
          <tr>
            <th scope="col" className="px-4 py-2 font-medium">Repository</th>
            {columns.map((column) => (
              <th key={column.id} scope="col" className="px-4 py-2 font-medium whitespace-nowrap">{column.label}</th>
            ))}
          </tr>
        </thead>
        <tbody className="divide-y divide-line">
          {repositories.map((repository) => (
            <tr key={repository.key} className="hover:bg-canvas">
              <th scope="row" className="max-w-sm min-w-56 px-4 py-3 font-normal">
                <Link to={detailPath(repository)} className="link break-all">{repository.title}</Link>
                {repository.fields.description && (
                  <p className="line-clamp-2 text-xs text-muted">{repository.fields.description}</p>
                )}
              </th>
              {columns.map((column) => (
                <td key={column.id} className="max-w-52 truncate px-4 py-3" title={column.render(repository)}>
                  {column.render(repository)}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
