import { api } from './client';

export const uploadPhoto = (roomId, form) => api.post(`/rooms/${roomId}/photos`, form);
export const submitPhotoIds = (roomId, photoIds) =>
  api.post(`/rooms/${roomId}/submit`, { photo_ids: photoIds, consent: true });
export const getAnalysisJob = (jobId, options) => api.get(`/jobs/${jobId}`, options);
