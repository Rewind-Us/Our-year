import { api } from './client';

export const uploadPhoto = (roomId, form) => api.post(`/rooms/${roomId}/photos`, form);
export const submitPhotoIds = (roomId, photoIds) =>
  api.post(`/rooms/${roomId}/submit`, { photo_ids: photoIds, consent: true });
// 찍은 시각(epoch 분)만 보내고 친구와 겹친 내 시각을 받아요(KAN-143). { status: 'not_sent' | 'waiting' | 'ready', minutes }
export const getPhotoTimes = (roomId, options) => api.get(`/rooms/${roomId}/photo-times`, options);
export const sendPhotoTimes = (roomId, minutes) => api.put(`/rooms/${roomId}/photo-times`, { minutes, consent: true });
export const getAnalysisJob = (jobId, options) => api.get(`/jobs/${jobId}`, options);

export const getCandidates = (roomId, options) => api.get(`/rooms/${roomId}/candidates`, options);
export const getRecap = (roomId, options) => api.get(`/rooms/${roomId}/recap`, options);
export const updateVisibility = (roomId, items) => api.put(`/rooms/${roomId}/visibility`, { items });
export const updateConfirmation = (roomId, candidateId, decision) =>
  api.put(`/rooms/${roomId}/candidates/${candidateId}/confirmation`, { decision });
