import { Link } from 'react-router-dom';
import EmptyState from '../components/common/EmptyState.jsx';
import PageHeader from '../components/common/PageHeader.jsx';

export default function NotFoundPage() {
  return (
    <>
      <PageHeader title="Page not found" />
      <div className="panel">
        <EmptyState title="There is nothing at this address" action={<Link to="/" className="btn btn-primary">Go to overview</Link>} />
      </div>
    </>
  );
}
