import { api } from './client';

export const requestAnalysisRetry = (roomId) => api.post(`/rooms/${roomId}/analysis/retry`, {});
export const requestReselect = (roomId) => api.post(`/rooms/${roomId}/reselect`, {});
