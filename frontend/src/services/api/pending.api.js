/**
 * Integration boundaries for features without a verified backend contract.
 * No requests are sent. To connect one, replace its method with a real call through
 * apiRequest and set `available: true` only after verifying the route and schemas.
 */
import { ApiError, messageFor } from './apiErrors.js';

function pending(methods) {
  const service = { available: false };
  for (const name of methods) {
    service[name] = async () => {
      throw new ApiError('unavailable', messageFor('unavailable'));
    };
  }
  return Object.freeze(service);
}

export const agentExecutionService = pending(['startRun', 'getRunStatus']);
export const chatService = pending(['listSessions', 'getConversation', 'sendMessage']);
export const analysisService = pending(['getReport', 'getScanProgress']);
export const findingsService = pending(['listFindings']);
export const historyService = pending(['listAnalyses', 'compareSnapshots']);
