
import { apiRequest } from './client.js';
import { parseRepositoryList } from './repositories.adapter.js';

const ROOT = '/api/repositories';

export async function fetchRepositories({ signal, listKey = 'repositories' } = {}) {
  const { data } = await apiRequest({
    method: 'get',
    path: ROOT,
    signal,
  });

  return parseRepositoryList(data, listKey);
}

export async function syncRepositories({ signal } = {}) {
  const { status, data } = await apiRequest({
    method: 'post',
    path: `${ROOT}/sync`,
    signal,
    timeout: 120000,
  });

  return { status, data };
}

export async function refreshRepository(repositoryId, { signal } = {}) {
  const { status, data } = await apiRequest({
    method: 'post',
    path: `${ROOT}/${encodeURIComponent(repositoryId)}/refresh`,
    signal,
    timeout: 180000,
  });

  return { status, data };
}

export async function fetchRepositoryKnowledge(repositoryId, { signal } = {}) {
  const { data } = await apiRequest({
    method: 'get',
    path: `${ROOT}/${encodeURIComponent(repositoryId)}/knowledge`,
    signal,
    timeout: 60000,
  });

  return data;
}

export async function fetchRepositoryMemory(
  repositoryId,
  { knowledgeType, signal } = {}
) {
  const query = knowledgeType
    ? `?knowledge_type=${encodeURIComponent(knowledgeType)}`
    : '';

  const { data } = await apiRequest({
    method: 'get',
    path: `${ROOT}/${encodeURIComponent(repositoryId)}/memory${query}`,
    signal,
  });

  return data;
}

export async function analyzeRepositorySemantics(repositoryId, { signal } = {}) {
  const { data } = await apiRequest({
    method: 'post',
    path: `${ROOT}/${encodeURIComponent(repositoryId)}/analyze`,
    signal,
    timeout: 180000,
  });

  return data;
}

export async function runRepositoryAgentAnalysis(
  repositoryId,
  { snapshotId, userRequest, signal } = {}
) {
  const { data } = await apiRequest({
    method: 'post',
    path: `${ROOT}/${encodeURIComponent(repositoryId)}/agent/analyze`,
    signal,
    timeout: 300000,
    data: {
      snapshot_id: snapshotId,
      user_request: userRequest,
    },
  });

  return data;
}
 