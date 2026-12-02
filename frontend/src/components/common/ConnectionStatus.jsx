import { useAppContext } from '../../contexts/AppContext.jsx';
import { useOnlineStatus } from '../../hooks/useOnlineStatus.js';
import StatusIndicator from './StatusIndicator.jsx';

const BACKEND = {
  unconfigured: ['danger', 'API not configured'],
  unknown: ['neutral', 'API not checked'],
  reachable: ['success', 'API responded'],
  unreachable: ['danger', 'API unreachable'],
};

const GITHUB = {
  none: ['neutral', 'No token entered'],
  unverified: ['warning', 'Token not verified'],
  accepted: ['success', 'Token accepted by sync'],
  rejected: ['danger', 'Token rejected'],
};

/** Reflects the outcome of the most recent requests; it is not a live health check. */
export function BackendStatus() {
  const { backend } = useAppContext();
  const online = useOnlineStatus();
  const [tone, label] = online ? BACKEND[backend] : ['danger', 'Browser offline'];
  return <StatusIndicator tone={tone}>{label}</StatusIndicator>;
}

export function GitHubStatus() {
  const { auth } = useAppContext();
  const [tone, label] = GITHUB[auth];
  return <StatusIndicator tone={tone}>{label}</StatusIndicator>;
}
