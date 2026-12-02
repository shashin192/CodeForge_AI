import { ArrowDown, ArrowUp, LayoutGrid, LayoutList, Search } from 'lucide-react';

/** Search, filter, sort and view controls. All values are controlled by the page. */
export default function RepositorySearch({
  query, onQuery,
  languages, language, onLanguage,
  sortOptions, sortKey, onSortKey,
  direction, onDirection,
  view, onView,
}) {
  const DirectionIcon = direction === 'asc' ? ArrowUp : ArrowDown;

  return (
    <div className="flex flex-wrap items-end gap-3 border-b border-line p-3">
      <div className="min-w-48 flex-1">
        <label className="label" htmlFor="repository-search">Search</label>
        <div className="relative">
          <Search aria-hidden="true" className="absolute top-2.5 left-2.5 size-4 text-muted" />
          <input
            id="repository-search"
            type="search"
            className="field pl-8"
            placeholder="Search returned values"
            value={query}
            onChange={(event) => onQuery(event.target.value)}
          />
        </div>
      </div>
      {languages.length > 0 && (
        <div className="w-40">
          <label className="label" htmlFor="repository-language">Language</label>
          <select id="repository-language" className="field" value={language} onChange={(event) => onLanguage(event.target.value)}>
            <option value="">All languages</option>
            {languages.map((name) => <option key={name} value={name}>{name}</option>)}
          </select>
        </div>
      )}
      <div className="w-44">
        <label className="label" htmlFor="repository-sort">Sort by</label>
        <select id="repository-sort" className="field" value={sortKey} onChange={(event) => onSortKey(event.target.value)}>
          <option value="">Server order</option>
          {sortOptions.map((option) => <option key={option.value} value={option.value}>{option.label}</option>)}
        </select>
      </div>
      <button
        type="button"
        className="btn"
        disabled={!sortKey}
        onClick={() => onDirection(direction === 'asc' ? 'desc' : 'asc')}
        aria-label={`Sort direction: ${direction === 'asc' ? 'ascending' : 'descending'}. Reverse`}
      >
        <DirectionIcon aria-hidden="true" className="size-4" />
        {direction === 'asc' ? 'Asc' : 'Desc'}
      </button>
      <div role="group" aria-label="View" className="flex gap-1">
        {[['table', LayoutList], ['cards', LayoutGrid]].map(([name, Icon]) => (
          <button
            key={name}
            type="button"
            className={`btn px-2.5 ${view === name ? 'border-accent bg-accent-soft' : ''}`}
            aria-pressed={view === name}
            aria-label={`${name === 'table' ? 'Table' : 'Card'} view`}
            onClick={() => onView(name)}
          >
            <Icon aria-hidden="true" className="size-4" />
          </button>
        ))}
      </div>
    </div>
  );
}
