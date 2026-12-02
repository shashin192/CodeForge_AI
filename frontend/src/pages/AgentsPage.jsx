import { useSearchParams } from 'react-router-dom';
import AgentCard from '../components/agents/AgentCard.jsx';
import AgentStatus from '../components/agents/AgentStatus.jsx';
import Modal from '../components/common/Modal.jsx';
import PageHeader from '../components/common/PageHeader.jsx';
import { AGENTS } from '../utils/constants.js';

export default function AgentsPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const active = AGENTS.find((agent) => agent.id === searchParams.get('agent'));

  return (
    <>
      <PageHeader
        title="AI Agents"
        description="Six specialist agents coordinated by a supervisor. Repository access and source retrieval are handled by the GitHub Agent, which is infrastructure rather than an analysis specialist."
      />
      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
        {AGENTS.map((agent) => (
          <AgentCard key={agent.id} agent={agent} onViewDetails={({ id }) => setSearchParams({ agent: id })} />
        ))}
      </div>
      <Modal open={Boolean(active)} title={active?.name} onClose={() => setSearchParams({}, { replace: true })}>
        {active && (
          <div className="space-y-3">
            <p>{active.purpose}</p>
            <dl>
              <dt className="label">Responsibility</dt>
              <dd>{active.responsibility}</dd>
            </dl>
            <AgentStatus />
            <p className="text-muted">Running this agent requires an execution endpoint with a verified request and response contract.</p>
            <button type="button" className="btn btn-primary w-full" disabled>
              Execution integration pending
            </button>
          </div>
        )}
      </Modal>
    </>
  );
}
