import { KeyRound, PanelLeftClose, PanelLeftOpen } from 'lucide-react';
import { NavLink } from 'react-router-dom';
import { useAppContext } from '../../contexts/AppContext.jsx';
import { APP_NAME } from '../../utils/constants.js';
import { NAV_ITEMS } from './navigation.js';

export function Brand({ collapsed = false }) {
  return (
    <div className="flex min-w-0 items-center gap-2.5">
      <img src="/favicon.svg" alt="" className="size-8 shrink-0 rounded border border-graphite-line" />
      <div className={collapsed ? 'sr-only' : 'min-w-0'}>
        <p className="font-semibold text-white">{APP_NAME}</p>
        <p className="truncate text-xs text-graphite-text">Repository intelligence</p>
      </div>
    </div>
  );
}

/** Navigation content shared by the desktop sidebar and the mobile drawer. */
export function SidebarContent({ collapsed = false, onNavigate }) {
  const { auth, openConnect } = useAppContext();
  const account = auth === 'none' ? 'Not connected' : 'Token in memory';

  return (
    <>
      <nav aria-label="Main" className="flex-1 overflow-y-auto p-2">
        <ul className="space-y-0.5">
          {NAV_ITEMS.map(({ to, label, icon: Icon }) => (
            <li key={to}>
              <NavLink
                to={to}
                end={to === '/'}
                onClick={onNavigate}
                title={collapsed ? label : undefined}
                className={({ isActive }) =>
                  `flex h-9 items-center gap-3 rounded border-l-2 px-3 font-medium transition-colors ${
                    isActive
                      ? 'border-[#8fb4d0] bg-graphite-hover text-white'
                      : 'border-transparent text-graphite-text hover:bg-graphite-hover hover:text-white'
                  } ${collapsed ? 'justify-center px-0' : ''}`
                }
              >
                <Icon aria-hidden="true" className="size-4 shrink-0" />
                <span className={collapsed ? 'sr-only' : ''}>{label}</span>
              </NavLink>
            </li>
          ))}
        </ul>
      </nav>
      <div className="border-t border-graphite-line p-2">
        <button
          type="button"
          onClick={() => {
            onNavigate?.();
            openConnect();
          }}
          title={`${account}. ${auth === 'none' ? 'Connect' : 'Replace token'}`}
          className={`flex w-full items-center gap-3 rounded p-2 text-left text-graphite-text hover:bg-graphite-hover hover:text-white ${collapsed ? 'justify-center' : ''}`}
        >
          <KeyRound aria-hidden="true" className="size-4 shrink-0" />
          <span className={collapsed ? 'sr-only' : ''}>
            <span className="block text-xs font-medium text-white">{account}</span>
            <span className="block text-xs">{auth === 'none' ? 'Connect GitHub access' : 'Replace token'}</span>
          </span>
        </button>
      </div>
    </>
  );
}

export default function Sidebar() {
  const { preferences, updatePreferences } = useAppContext();
  const collapsed = preferences.sidebarCollapsed;
  const ToggleIcon = collapsed ? PanelLeftOpen : PanelLeftClose;

  return (
    <aside
      className={`sticky top-0 hidden h-screen shrink-0 flex-col bg-graphite lg:flex ${collapsed ? 'w-16' : 'w-60'}`}
    >
      <div className="flex h-14 items-center border-b border-graphite-line px-4">
        <Brand collapsed={collapsed} />
      </div>
      <SidebarContent collapsed={collapsed} />
      <button
        type="button"
        onClick={() => updatePreferences({ sidebarCollapsed: !collapsed })}
        aria-expanded={!collapsed}
        aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
        className="flex h-10 items-center justify-center gap-2 border-t border-graphite-line text-xs text-graphite-text hover:bg-graphite-hover hover:text-white"
      >
        <ToggleIcon aria-hidden="true" className="size-4" />
        {!collapsed && 'Collapse'}
      </button>
    </aside>
  );
}
