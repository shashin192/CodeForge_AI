import { Bug, Database, FileText, FlaskConical, GitPullRequest, ShieldCheck } from 'lucide-react';

export const AGENT_ICONS = {
  bug: Bug,
  'code-review': GitPullRequest,
  sql: Database,
  security: ShieldCheck,
  documentation: FileText,
  test: FlaskConical,
};
