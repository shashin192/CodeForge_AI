import ErrorBoundary from '../components/common/ErrorBoundary.jsx';
import AppProviders from './providers/AppProviders.jsx';
import AppRouter from './router.jsx';

export default function App() {
  return (
    <ErrorBoundary>
      <AppProviders>
        <AppRouter />
      </AppProviders>
    </ErrorBoundary>
  );
}
