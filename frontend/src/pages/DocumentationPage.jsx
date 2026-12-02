import PageHeader from '../components/common/PageHeader.jsx';
import Panel from '../components/common/Panel.jsx';
import StatusIndicator from '../components/common/StatusIndicator.jsx';
import { AGENTS, APP_ACRONYM, APP_LONG_NAME, FEATURES, MEMORY_LAYERS } from '../utils/constants.js';

const SECTIONS = [
  ['about', 'What it does'],
  ['agents', 'Agent architecture'],
  ['memory', 'Repository-aware memory'],
  ['evidence', 'Evidence-based analysis'],
  ['github', 'GitHub integration'],
  ['availability', 'Feature availability'],
];

function Section({ id, title, children }) {
  return (
    <div id={id} className="scroll-mt-28">
      <Panel title={title}>
        <div className="max-w-3xl space-y-3 p-4 leading-6">{children}</div>
      </Panel>
    </div>
  );
}

export default function DocumentationPage() {
  return (
    <>
      <PageHeader title="Documentation" description={`CodeForge AI: ${APP_LONG_NAME} (${APP_ACRONYM}).`} />
      <nav aria-label="On this page">
        <ul className="flex flex-wrap gap-x-4 gap-y-1">
          {SECTIONS.map(([id, label]) => <li key={id}><a className="link" href={`#${id}`}>{label}</a></li>)}
        </ul>
      </nav>
      <p className="text-muted">
        Architecture descriptions below summarise the project design. Only the features marked “Integrated” can be used
        from this frontend.
      </p>

      <Section id="about" title="What it does">
        <p>CodeForge AI is a software engineering workspace intended to connect to your GitHub repositories and give repository-aware assistance through specialist agents with persistent context.</p>
      </Section>
      <Section id="agents" title="Agent architecture">
        <p>The backend design uses a LangGraph supervisor (Python, FastAPI) to coordinate six specialists, with the NVIDIA Nemotron model.</p>
        <ul className="list-disc space-y-1 pl-5">
          {AGENTS.map((agent) => <li key={agent.id}><strong>{agent.name}:</strong> {agent.purpose}</li>)}
        </ul>
        <p>The GitHub Agent provides repository access and source retrieval. It is infrastructure, not a seventh specialist.</p>
      </Section>
      <Section id="memory" title="Repository-aware memory">
        <p>The design describes the following memory layers. They are logical layers, not necessarily separate databases.</p>
        <dl className="divide-y divide-line">
          {MEMORY_LAYERS.map(([name, text]) => (
            <div key={name} className="grid gap-1 py-2 sm:grid-cols-[12rem_1fr]"><dt className="font-medium">{name}</dt><dd className="text-muted">{text}</dd></div>
          ))}
        </dl>
        <p>Embeddings use all-MiniLM-L6-v2 (384 dimensions) with PostgreSQL and pgvector. Repository parsing uses Tree-sitter.</p>
      </Section>
      <Section id="evidence" title="Evidence-based analysis">
        <p>Findings are meant to point to retrieved source code: affected file, line, snippet, confidence and the commit analysed. The Test Agent is responsible for verifying evidence against the source.</p>
        <p>Historical comparison is conservative: a finding that is not detected again is not automatically resolved.</p>
      </Section>
      <Section id="github" title="GitHub integration">
        <p>This frontend calls two endpoints: one synchronizes the repositories of the authenticated user, and one lists synchronized repositories. It sends a temporary bearer token held only in this tab’s memory.</p>
        <p>The frontend never calls GitHub directly. A GitHub link appears only when a returned field is mapped as the repository URL.</p>
      </Section>
      <Section id="availability" title="Feature availability">
        <ul className="divide-y divide-line">
          {FEATURES.map((feature) => (
            <li key={feature.name} className="flex flex-wrap justify-between gap-2 py-2">
              <span>{feature.name}{feature.endpoint && <code className="ml-2 font-mono text-xs text-muted">{feature.endpoint}</code>}</span>
              <StatusIndicator tone={feature.connected ? 'success' : 'neutral'}>{feature.connected ? 'Integrated' : 'Not connected'}</StatusIndicator>
            </li>
          ))}
        </ul>
      </Section>
    </>
  );
}
