import { AGENT_ICONS } from './agentIcons.js';
import AgentStatus from './AgentStatus.jsx';

export default function AgentCard({ agent, onViewDetails }) {
  const Icon = AGENT_ICONS[agent.id];
  return (
    <article className="panel flex flex-col">
      <div className="flex-1 p-4">
        <div className="flex items-center gap-2.5">
          <span className="flex size-8 items-center justify-center rounded border border-line bg-accent-soft text-accent">
            <Icon aria-hidden="true" className="size-4" />
          </span>
          <h2 className="font-semibold">{agent.name}</h2>
        </div>
        <p className="mt-3 text-muted">{agent.purpose}</p>
        <p className="mt-3 text-xs"><span className="text-muted">Responsibility: </span>{agent.responsibility}</p>
      </div>
      <div className="flex flex-wrap items-center justify-between gap-2 border-t border-line px-4 py-2.5">
        <AgentStatus />
        <button type="button" className="btn" onClick={() => onViewDetails(agent)} aria-label={`View details: ${agent.name}`}>
          View details
        </button>
      </div>
    </article>
  );
}
