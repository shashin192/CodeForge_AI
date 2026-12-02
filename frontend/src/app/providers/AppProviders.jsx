import { BrowserRouter } from 'react-router-dom';
import { AppProvider } from '../../contexts/AppContext.jsx';

export default function AppProviders({ children }) {
  return (
    <BrowserRouter>
      <AppProvider>{children}</AppProvider>
    </BrowserRouter>
  );
}
