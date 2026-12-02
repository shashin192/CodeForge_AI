import { useCallback, useEffect, useState } from 'react';
import { Outlet, useLocation } from 'react-router-dom';
import { useOnlineStatus } from '../../hooks/useOnlineStatus.js';
import { APP_NAME } from '../../utils/constants.js';
import ConnectionDialog from '../common/ConnectionDialog.jsx';
import ToastRegion from '../common/ToastNotification.jsx';
import { NAV_ITEMS } from './navigation.js';
import ResponsiveNavigation from './ResponsiveNavigation.jsx';
import Sidebar from './Sidebar.jsx';
import Topbar from './Topbar.jsx';

export default function AppLayout() {
  const [navigationOpen, setNavigationOpen] = useState(false);
  const closeNavigation = useCallback(() => setNavigationOpen(false), []);
  const { pathname } = useLocation();
  const online = useOnlineStatus();

  useEffect(() => {
    const section = `/${pathname.split('/')[1]}`;
    const label = NAV_ITEMS.find((item) => item.to === section)?.label ?? 'Page not found';
    document.title = `${label} · ${APP_NAME}`;
    closeNavigation();
    window.scrollTo(0, 0);
  }, [pathname, closeNavigation]);

  return (
    <div className="flex min-h-screen">
      <a href="#main" className="btn sr-only focus:not-sr-only focus:fixed focus:top-2 focus:left-2 focus:z-40">
        Skip to content
      </a>
      <Sidebar />
      <ResponsiveNavigation open={navigationOpen} onClose={closeNavigation} />
      <div className="flex min-w-0 flex-1 flex-col">
        <Topbar onOpenNavigation={() => setNavigationOpen(true)} />
        {!online && (
          <p role="status" className="border-b border-warning/40 bg-warning-soft px-4 py-2 lg:px-6">
            Your browser is offline. Data shown may be out of date.
          </p>
        )}
        <main id="main" tabIndex={-1} className="mx-auto w-full max-w-7xl space-y-5 p-4 lg:p-6">
          <Outlet />
        </main>
      </div>
      <ConnectionDialog />
      <ToastRegion />
    </div>
  );
}
