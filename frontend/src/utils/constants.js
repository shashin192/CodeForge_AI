export const APP_NAME = 'CodeForge AI';
export const APP_LONG_NAME = 'Repository-Aware Persistent Multi-Agent Software Engineering Assistant';
export const APP_ACRONYM = 'RAPMM';
export const APP_VERSION = '0.1.0';

/** The six specialist analysis agents. The GitHub Agent is infrastructure and is not listed here. */
export const AGENTS = [
  {
    id: 'bug',
    name: 'Bug Agent',
    purpose: 'Identify potential defects, logic errors, and problematic code paths.',
    responsibility: 'Defect and logic analysis',
  },
  {
    id: 'code-review',
    name: 'Code Review Agent',
    purpose: 'Review code quality, maintainability, and engineering practices.',
    responsibility: 'Quality and maintainability review',
  },
  {
    id: 'sql',
    name: 'SQL Agent',
    purpose: 'Examine SQL queries, database interactions, and query-related risks.',
    responsibility: 'Query and data-access analysis',
  },
  {
    id: 'security',
    name: 'Security Agent',
    purpose: 'Identify security weaknesses and insecure implementation patterns.',
    responsibility: 'Security analysis',
  },
  {
    id: 'documentation',
    name: 'Documentation Agent',
    purpose: 'Assess documentation quality and help explain repository components.',
    responsibility: 'Documentation assessment',
  },
  {
    id: 'test',
    name: 'Test Agent',
    purpose: 'Evaluate tests, identify testing gaps, and verify evidence against the retrieved source code.',
    responsibility: 'Test coverage gaps and evidence verification',
  },
];

export const MEMORY_LAYERS = [
  ['User Memory', 'Context associated with the developer.'],
  ['Session Memory', 'Context scoped to a working session.'],
  ['Conversation Memory', 'Context from conversation exchanges.'],
  ['Repository Memory', 'Context about a connected repository.'],
  ['Agent Memory', 'Context associated with specialist agents.'],
  ['Semantic Memory', 'The retrieval layer, which finds relevant stored context.'],
];

/** What this frontend can really do today. Update only when a contract is implemented and verified. */
export const FEATURES = [
  { name: 'Repository synchronization', connected: true, endpoint: 'POST /api/repositories/sync' },
  { name: 'Repository list', connected: true, endpoint: 'GET /api/repositories' },
  { name: 'Agent execution', connected: false },
  { name: 'Chat and sessions', connected: false },
  { name: 'Conversation retrieval', connected: false },
  { name: 'Repository analysis reports', connected: false },
  { name: 'Findings retrieval', connected: false },
  { name: 'Historical finding comparisons', connected: false },
  { name: 'Agent execution status', connected: false },
  { name: 'Repository scan progress', connected: false },
];

export const SEVERITIES = ['critical', 'high', 'medium', 'low', 'info'];
