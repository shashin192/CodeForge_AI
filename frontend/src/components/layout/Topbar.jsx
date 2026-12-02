import { ChevronDown, CircleUser, Menu } from 'lucide-react';
import { useEffect, useRef, useState } from 'react';
import { Link, useLocation } from 'react-router-dom';
import { useAppContext } from '../../contexts/AppContext.jsx';
import ConfirmationDialog from '../common/ConfirmationDialog.jsx';
import { BackendStatus, GitHubStatus } from '../common/ConnectionStatus.jsx';
import RepositorySelector from '../repositories/RepositorySelector.jsx';
import Breadcrumbs from './Breadcrumbs.jsx';

const CONTEXT_ROUTES = ['/analysis', '/findings', '/history'];

function ConnectionMenu() {
  const { auth, openConnect, disconnect } = useAppContext();
  const [open, setOpen] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const ref = useRef(null);

  useEffect(() => {
    if (!open) return undefined;
    const close = (event) => {
      if (event.type === 'keydown' ? event.key === 'Escape' : !ref.current.contains(event.target)) setOpen(false);
    };
    document.addEventListener('pointerdown', close);
    document.addEventListener('keydown', close);
    return () => {
      document.removeEventListener('pointerdown', close);
      document.removeEventListener('keydown', close);
    };
  }, [open]);

  const item = 'block w-full rounded px-3 py-2 text-left hover:bg-subtle';

  return (
    <div ref={ref} className="relative">
      <button type="button" className="btn px-2" aria-expanded={open} aria-label="Connection menu" onClick={() => setOpen(!open)}>
        <CircleUser aria-hidden="true" className="size-4" />
        <ChevronDown aria-hidden="true" className="size-3.5" />
      </button>
      {open && (
        <div className="panel absolute right-0 z-20 mt-1 w-64 p-1">
          <div className="space-y-1 border-b border-line px-3 py-2">
            <p className="text-xs text-muted">No user profile is provided by the connected endpoints.</p>
            <div><BackendStatus /></div>
            <div><GitHubStatus /></div>
          </div>
          <button type="button" className={item} onClick={() => { setOpen(false); openConnect(); }}>
            {auth === 'none' ? 'Enter access token' : 'Replace access token'}
          </button>
          <Link to="/settings" className={item} onClick={() => setOpen(false)}>
            Settings
          </Link>
          <button
            type="button"
            className={`${item} text-danger disabled:cursor-not-allowed disabled:text-muted`}
            disabled={auth === 'none'}
            onClick={() => { setOpen(false); setConfirming(true); }}
          >
            Disconnect
          </button>
        </div>
      )}
      <ConfirmationDialog
        open={confirming}
        title="Disconnect this tab?"
        message="The token and loaded repository data will be cleared from this tab. Nothing is deleted on the server."
        confirmLabel="Disconnect"
        onConfirm={disconnect}
        onCancel={() => setConfirming(false)}
      />
    </div>
  );
}

export default function Topbar({ onOpenNavigation }) {
  const { pathname } = useLocation();
  const showContext = CONTEXT_ROUTES.includes(pathname);

  return (
    <header className="sticky top-0 z-10 border-b border-line bg-surface">
      <div className="flex h-14 items-center gap-3 px-4 lg:px-6">
        <button type="button" className="btn-icon lg:hidden" onClick={onOpenNavigation} aria-label="Open navigation">
          <Menu aria-hidden="true" className="size-5" />
        </button>
        <div className="min-w-0 flex-1">
          <Breadcrumbs />
        </div>
        {showContext && (
          <div className="hidden w-60 md:block">
            <RepositorySelector />
          </div>
        )}
        <div className="hidden items-center gap-4 xl:flex">
          <BackendStatus />
          <GitHubStatus />
        </div>
        <ConnectionMenu />
      </div>
      <div className="flex flex-wrap gap-x-4 gap-y-1 border-t border-line px-4 py-1.5 xl:hidden">
        <BackendStatus />
        <GitHubStatus />
      </div>
      {showContext && (
        <div className="border-t border-line px-4 py-2 md:hidden">
          <RepositorySelector />
        </div>
      )}
    </header>
  );
}
