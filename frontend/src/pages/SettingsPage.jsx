import { RefreshCw } from 'lucide-react';
import { useEffect, useState } from 'react';
import { useForm } from 'react-hook-form';
import { useLocation } from 'react-router-dom';
import ConfirmationDialog from '../components/common/ConfirmationDialog.jsx';
import { BackendStatus, GitHubStatus } from '../components/common/ConnectionStatus.jsx';
import PageHeader from '../components/common/PageHeader.jsx';
import Panel from '../components/common/Panel.jsx';
import { useAppContext } from '../contexts/AppContext.jsx';
import { FIELD_ROLES, REPOSITORY_CONTRACT } from '../services/api/repositories.adapter.js';
import { API_BASE_URL_LABEL } from '../utils/config.js';
import { APP_LONG_NAME, APP_NAME, APP_VERSION } from '../utils/constants.js';

function FieldMappingForm() {
  const { contract, saveContract, fieldNames, notify } = useAppContext();
  const [confirming, setConfirming] = useState(false);
  const {
    register,
    handleSubmit,
    reset,
    formState: { errors },
  } = useForm({ defaultValues: contract });

  // Re-apply saved values when the contract or the available options change.
  useEffect(() => reset(contract), [contract, fieldNames.join('|'), reset]); // eslint-disable-line react-hooks/exhaustive-deps

  const save = (values) => {
    const stored = saveContract({ listKey: values.listKey.trim(), fields: { ...contract.fields, ...values.fields } });
    notify(stored ? 'success' : 'warning', stored ? 'Field mapping saved in this browser.' : 'Mapping applied, but this browser would not store it.');
  };

  return (
    <form noValidate onSubmit={handleSubmit(save)} className="space-y-4 p-4">
      <p className="text-muted">
        The response schema is unverified. Match the keys your server actually returns to display roles. This stores key
        names only, never repository data.
      </p>
      <div className="max-w-md">
        <label className="label" htmlFor="list-key">List property (leave blank if the response is an array)</label>
        <input
          id="list-key"
          className="field font-mono"
          {...register('listKey', {
            validate: (value) => !/\s/.test(value.trim()) || 'A property name cannot contain spaces.',
          })}
        />
        {errors.listKey && <p role="alert" className="mt-1 text-xs text-danger">{errors.listKey.message}</p>}
      </div>
      {fieldNames.length === 0 && (
        <p role="status" className="rounded border border-line bg-subtle p-3">
          Field choices appear after at least one repository has been loaded.
        </p>
      )}
      <div className="grid gap-3 sm:grid-cols-2">
        {FIELD_ROLES.map(({ role, label, hint }) => {
          const saved = contract.fields[role];
          const options = [...new Set([...fieldNames, ...(saved ? [saved] : [])])];
          return (
            <div key={role}>
              <label className="label" htmlFor={`map-${role}`}>{label}{hint ? ` · ${hint}` : ''}</label>
              <select id={`map-${role}`} className="field font-mono" disabled={options.length === 0} {...register(`fields.${role}`)}>
                <option value="">Not mapped</option>
                {options.map((key) => <option key={key} value={key}>{key}</option>)}
              </select>
            </div>
          );
        })}
      </div>
      <div className="flex flex-wrap gap-2">
        <button type="submit" className="btn btn-primary">Save mapping</button>
        <button type="button" className="btn" onClick={() => setConfirming(true)}>Reset to project defaults</button>
      </div>
      <ConfirmationDialog
        open={confirming}
        title="Reset field mapping?"
        message="Your mapping in this browser will be replaced with the defaults from the source code."
        confirmLabel="Reset mapping"
        onConfirm={() => saveContract({ listKey: REPOSITORY_CONTRACT.listKey, fields: { ...REPOSITORY_CONTRACT.fields } })}
        onCancel={() => setConfirming(false)}
      />
    </form>
  );
}

export default function SettingsPage() {
  const { auth, backend, list, load, openConnect, disconnect, preferences, updatePreferences } = useAppContext();
  const [confirming, setConfirming] = useState(false);
  const { hash } = useLocation();

  useEffect(() => {
    if (hash) setTimeout(() => document.getElementById(hash.slice(1))?.scrollIntoView(), 0);
  }, [hash]);

  const row = 'grid gap-1 px-4 py-3 sm:grid-cols-[12rem_1fr]';

  return (
    <>
      <PageHeader title="Settings" description="Connection details and preferences for this browser." />
      <Panel title="API server">
        <dl className="divide-y divide-line">
          <div className={row}><dt className="text-muted">Base URL</dt><dd className="font-mono text-xs break-all">{API_BASE_URL_LABEL || 'Not set (VITE_API_BASE_URL)'}</dd></div>
          <div className={row}><dt className="text-muted">Last observed status</dt><dd><BackendStatus /></dd></div>
        </dl>
        <div className="border-t border-line p-4">
          <button type="button" className="btn" onClick={load} disabled={backend === 'unconfigured' || list.refreshing}>
            <RefreshCw aria-hidden="true" className={`size-4 ${list.refreshing ? 'animate-spin' : ''}`} /> Check by loading repositories
          </button>
          {list.error && <p role="alert" className="mt-2 text-danger">{list.error.message}</p>}
        </div>
      </Panel>
      <Panel title="GitHub connection">
        <div className="space-y-3 p-4">
          <GitHubStatus />
          <p className="text-muted">The token is held in memory only. It is never displayed or saved, and reloading removes it.</p>
          <div className="flex flex-wrap gap-2">
            <button type="button" className="btn btn-primary" onClick={openConnect}>{auth === 'none' ? 'Enter access token' : 'Replace token'}</button>
            <button type="button" className="btn" disabled={auth === 'none'} onClick={() => setConfirming(true)}>Disconnect</button>
          </div>
        </div>
      </Panel>
      <Panel title="Preferences">
        <div className="space-y-4 p-4">
          <label className="flex cursor-pointer items-center gap-2">
            <input type="checkbox" checked={preferences.sidebarCollapsed} onChange={(e) => updatePreferences({ sidebarCollapsed: e.target.checked })} />
            Collapse the sidebar on large screens
          </label>
          <div className="max-w-xs">
            <label className="label" htmlFor="default-view">Repository view</label>
            <select id="default-view" className="field" value={preferences.repositoryView} onChange={(e) => updatePreferences({ repositoryView: e.target.value })}>
              <option value="table">Table</option>
              <option value="cards">Cards</option>
            </select>
          </div>
        </div>
      </Panel>
      <div id="field-mapping" className="scroll-mt-28">
        <Panel title="Repository field mapping"><FieldMappingForm /></Panel>
      </div>
      <Panel title="About">
        <dl className="divide-y divide-line">
          <div className={row}><dt className="text-muted">Product</dt><dd>{APP_NAME}: {APP_LONG_NAME}</dd></div>
          <div className={row}><dt className="text-muted">Frontend version</dt><dd>{APP_VERSION}</dd></div>
        </dl>
      </Panel>
      <ConfirmationDialog
        open={confirming}
        title="Disconnect this tab?"
        message="The token and loaded repository data will be cleared from this tab. Nothing is deleted on the server."
        confirmLabel="Disconnect"
        onConfirm={disconnect}
        onCancel={() => setConfirming(false)}
      />
    </>
  );
}
