import { agentExecutionService } from '../../services/api/pending.api.js';
import StatusIndicator from '../common/StatusIndicator.jsx';

export default function AgentStatus() {
  return agentExecutionService.available ? (
    <StatusIndicator tone="success">Execution connected</StatusIndicator>
  ) : (
    <StatusIndicator>Execution integration pending</StatusIndicator>
  );
}
