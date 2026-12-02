import { useId } from 'react';
import { useRepositories } from '../../hooks/useRepositories.js';

/** Chooses the repository context from loaded data. */
export default function RepositorySelector({ label = 'Repository context', showLabel = false }) {
  const { repositories, selected, setSelectedKey } = useRepositories();
  const id = useId();

  return (
    <div className="min-w-0">
      <label htmlFor={id} className={showLabel ? 'label' : 'sr-only'}>
        {label}
      </label>
      <select
        id={id}
        className="field truncate"
        value={selected?.key ?? ''}
        disabled={repositories.length === 0}
        onChange={(event) => setSelectedKey(event.target.value)}
      >
        <option value="">{repositories.length ? 'Select repository' : 'No repositories loaded'}</option>
        {repositories.map((repository) => (
          <option key={repository.key} value={repository.key}>
            {repository.title}
          </option>
        ))}
      </select>
    </div>
  );
}
