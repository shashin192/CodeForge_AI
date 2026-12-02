
import { useEffect, useState } from 'react';
import PageHeader from '../components/common/PageHeader.jsx';
import Panel from '../components/common/Panel.jsx';
import RepositorySelector from '../components/repositories/RepositorySelector.jsx';
import { useRepositories } from '../hooks/useRepositories.js';

import {
  refreshRepository,
  fetchRepositoryKnowledge,
  fetchRepositoryMemory,
  analyzeRepositorySemantics,
  runRepositoryAgentAnalysis,
} from '../services/api/repositories.api.js';

function formatValue(value) {
  if (value === null || value === undefined) return 'No data returned.';
  if (typeof value === 'string') return value;
  return JSON.stringify(value, null, 2);
}

function ErrorMessage({ error }) {
  if (!error) return null;

  return (
    <div
      role="alert"
      className="rounded-md border border-red-300 bg-red-50 p-3 text-sm text-red-800"
    >
      <p className="font-semibold">
        {error.message || 'An unexpected error occurred.'}
      </p>

      {error.status && (
        <p className="mt-1">HTTP status: {error.status}</p>
      )}

      {error.details?.map((detail, index) => (
        <p key={index} className="mt-1">{detail}</p>
      ))}
    </div>
  );
}

function ResultBlock({ title, value }) {
  return (
    <Panel title={title}>
      <div className="p-4">
        <pre className="max-h-[32rem] overflow-auto whitespace-pre-wrap break-words rounded-md bg-canvas p-3 text-xs">
          {formatValue(value)}
        </pre>
      </div>
    </Panel>
  );
}

export default function AnalysisPage() {
  const { selected } = useRepositories();

  const repositoryId =
    selected?.fields?.id ?? selected?.raw?.id ?? null;

  const [snapshot, setSnapshot] = useState(null);
  const [knowledge, setKnowledge] = useState(null);
  const [memory, setMemory] = useState(null);
  const [semanticResult, setSemanticResult] = useState(null);
  const [agentResult, setAgentResult] = useState(null);

  const [userRequest, setUserRequest] = useState('');

  const [busy, setBusy] = useState('');
  const [error, setError] = useState(null);
  const [notice, setNotice] = useState('');

  useEffect(() => {
    setSnapshot(null);
    setKnowledge(null);
    setMemory(null);
    setSemanticResult(null);
    setAgentResult(null);
    setError(null);
    setNotice('');
  }, [repositoryId]);

  async function handleRefresh() {
    if (!repositoryId) return;

    setBusy('refresh');
    setError(null);
    setNotice('');
    setSnapshot(null);
    setKnowledge(null);
    setMemory(null);
    setSemanticResult(null);
    setAgentResult(null);

    try {
      const refreshResult = await refreshRepository(repositoryId);

      // Refresh can reuse an existing snapshot without returning its ID.
      // Therefore, always retrieve the knowledge endpoint afterwards.
      const knowledgeResult =
        await fetchRepositoryKnowledge(repositoryId);

      if (!knowledgeResult?.success || !knowledgeResult?.snapshot?.id) {
        throw new Error(
          'The backend did not return a valid repository snapshot.'
        );
      }

      setSnapshot(knowledgeResult.snapshot);
      setKnowledge(knowledgeResult);

      setNotice(
        refreshResult?.refreshed === false
          ? 'Repository is already up to date. Existing snapshot loaded.'
          : 'Repository refreshed and snapshot loaded successfully.'
      );
    } catch (err) {
      setError(err);
    } finally {
      setBusy('');
    }
  }

  async function handleSemanticAnalysis() {
    if (!repositoryId || !snapshot?.id) return;

    setBusy('semantic');
    setError(null);
    setNotice('');

    try {
      const result = await analyzeRepositorySemantics(repositoryId);

      setSemanticResult(result);
      setNotice('Semantic analysis completed.');
    } catch (err) {
      setError(err);
    } finally {
      setBusy('');
    }
  }

  async function handleMemory() {
    if (!repositoryId || !snapshot?.id) return;

    setBusy('memory');
    setError(null);
    setNotice('');

    try {
      const result = await fetchRepositoryMemory(repositoryId);

      setMemory(result);
      setNotice('Repository memory retrieved successfully.');
    } catch (err) {
      setError(err);
    } finally {
      setBusy('');
    }
  }

  async function handleAgentExecution(event) {
    event.preventDefault();

    if (!repositoryId || !snapshot?.id) {
      setError(new Error('Refresh the repository and load a snapshot first.'));
      return;
    }

    const request = userRequest.trim();

    if (request.length < 5 || request.length > 2000) {
      setError(
        new Error('Your task must contain between 5 and 2000 characters.')
      );
      return;
    }

    setBusy('agent');
    setError(null);
    setNotice('');
    setAgentResult(null);

    try {
      const result = await runRepositoryAgentAnalysis(repositoryId, {
        snapshotId: snapshot.id,
        userRequest: request,
      });

      setAgentResult(result);

      setNotice(
        result?.workflow?.status
          ? `Supervisor workflow status: ${result.workflow.status}`
          : 'Supervisor returned a response.'
      );
    } catch (err) {
      setError(err);
    } finally {
      setBusy('');
    }
  }

  const isBusy = Boolean(busy);
  const canUseSnapshot = Boolean(repositoryId && snapshot?.id);

  return (
    <div className="space-y-5">
      <PageHeader
        title="Analysis workspace"
        description="Refresh repository knowledge and execute CodeForge AI's LangGraph Supervisor."
      />

      <div className="grid items-start gap-5 xl:grid-cols-[22rem_1fr]">
        <Panel title="Configuration">
          <div className="space-y-4 p-4">
            <RepositorySelector
              label="Selected repository"
              showLabel
            />

            <div className="rounded-md border border-line p-3">
              <p className="text-sm font-medium">Repository snapshot</p>

              {snapshot ? (
                <div className="mt-2 space-y-2 text-xs">
                  <p>
                    <span className="font-medium">Snapshot ID:</span>
                    <br />
                    <span className="break-all">{snapshot.id}</span>
                  </p>

                  <p>
                    <span className="font-medium">Commit SHA:</span>
                    <br />
                    <span className="break-all">{snapshot.commit_sha}</span>
                  </p>

                  <p>
                    <span className="font-medium">Branch:</span>{' '}
                    {snapshot.branch_name || 'Not reported'}
                  </p>

                  <p>
                    <span className="font-medium">Files:</span>{' '}
                    {snapshot.total_files ?? 'Not reported'}
                  </p>
                </div>
              ) : (
                <p className="mt-2 text-xs text-muted">
                  No snapshot loaded. Refresh the selected repository.
                </p>
              )}
            </div>

            <button
              type="button"
              className="btn btn-primary w-full"
              disabled={!repositoryId || isBusy}
              onClick={handleRefresh}
            >
              {busy === 'refresh'
                ? 'Refreshing repository...'
                : 'Refresh and load snapshot'}
            </button>

            <button
              type="button"
              className="btn btn-secondary w-full"
              disabled={!canUseSnapshot || isBusy}
              onClick={handleSemanticAnalysis}
            >
              {busy === 'semantic'
                ? 'Running semantic analysis...'
                : 'Run semantic analysis'}
            </button>

            <button
              type="button"
              className="btn btn-secondary w-full"
              disabled={!canUseSnapshot || isBusy}
              onClick={handleMemory}
            >
              {busy === 'memory'
                ? 'Loading memory...'
                : 'Retrieve repository memory'}
            </button>
          </div>
        </Panel>

        <div className="min-w-0 space-y-5">
          <Panel title="Supervisor task">
            <form onSubmit={handleAgentExecution} className="space-y-3 p-4">
              <div>
                <label className="label" htmlFor="user-request">
                  Describe what you want CodeForge AI to investigate
                </label>

                <textarea
                  id="user-request"
                  className="field min-h-32 w-full"
                  value={userRequest}
                  onChange={(event) => setUserRequest(event.target.value)}
                  placeholder="Example: Identify security vulnerabilities, inspect authentication logic, and explain the evidence with relevant file paths."
                  minLength={5}
                  maxLength={2000}
                  required
                  disabled={isBusy}
                />

                <p className="mt-1 text-xs text-muted">
                  {userRequest.length}/2000 characters. Minimum 5 characters.
                </p>
              </div>

              <p className="text-xs text-muted">
                The LangGraph Supervisor chooses the appropriate specialist
                agent based on your request. The frontend does not manually
                select the agent.
              </p>

              <button
                type="submit"
                className="btn btn-primary w-full"
                disabled={!canUseSnapshot || isBusy || userRequest.trim().length < 5}
              >
                {busy === 'agent'
                  ? 'Supervisor is analyzing...'
                  : 'Execute Supervisor analysis'}
              </button>
            </form>
          </Panel>

          {error && <ErrorMessage error={error} />}

          {notice && (
            <div
              role="status"
              className="rounded-md border border-line bg-canvas p-3 text-sm"
            >
              {notice}
            </div>
          )}

          {knowledge && (
            <Panel title="Repository knowledge and freshness">
              <div className="space-y-3 p-4">
                <p className="text-sm">
                  Snapshot freshness:{' '}
                  <strong>
                    {knowledge.freshness?.is_fresh
                      ? 'Up to date'
                      : 'Refresh recommended'}
                  </strong>
                </p>

                <p className="text-xs text-muted break-all">
                  Latest known commit:{' '}
                  {knowledge.freshness?.latest_known_commit || 'Not available'}
                </p>

                <p className="text-xs text-muted">
                  Files analyzed: {knowledge.scan?.files_analyzed ?? 0}
                  {' · '}
                  Files skipped: {knowledge.scan?.files_skipped ?? 0}
                </p>
              </div>
            </Panel>
          )}

          {semanticResult && (
            <ResultBlock
              title="Semantic analysis results"
              value={semanticResult}
            />
          )}

          {memory && (
            <ResultBlock
              title="Repository memory"
              value={memory}
            />
          )}

          {agentResult && (
            <>
              <Panel title="Supervisor execution state">
                <div className="space-y-2 p-4 text-sm">
                  <p>
                    <strong>Status:</strong>{' '}
                    {agentResult.workflow?.status || 'Not reported'}
                  </p>

                  <p>
                    <strong>Selected specialist:</strong>{' '}
                    {agentResult.workflow?.selected_agent || 'Not reported'}
                  </p>

                  <p>
                    <strong>Routing reason:</strong>{' '}
                    {agentResult.workflow?.routing_reason || 'Not reported'}
                  </p>

                  {agentResult.workflow?.error && (
                    <p className="text-red-700">
                      {agentResult.workflow.error}
                    </p>
                  )}

                  {agentResult.clarification_question && (
                    <div className="rounded-md border border-line p-3">
                      <strong>Clarification required</strong>
                      <p className="mt-1">
                        {agentResult.clarification_question}
                      </p>
                    </div>
                  )}
                </div>
              </Panel>

              <ResultBlock
                title="Specialist agent result"
                value={agentResult.agent_result}
              />

              <ResultBlock
                title="Complete workflow response"
                value={agentResult}
              />
            </>
          )}
        </div>
      </div>
    </div>
  );
}
