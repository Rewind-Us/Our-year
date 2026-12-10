import { api } from './client';

// 내년 버킷리스트 API (docs/shots-api.md 「버킷리스트 요청과 응답」, KAN-53)
const id = (value) => encodeURIComponent(value);

export const getBucket = (options) => api.get('/bucket', options);
export const createBucketItem = (body, options) => api.post('/bucket/items', body, options);
export const updateBucketItem = (itemId, patch, options) => api.patch(`/bucket/items/${id(itemId)}`, patch, options);
export const deleteBucketItem = (itemId, options) => api.delete(`/bucket/items/${id(itemId)}`, undefined, options);
export const getBucketFriends = (options) => api.get('/bucket/friends', options);
export const proposeBucket = (body, options) => api.post('/bucket/proposals', body, options);
export const answerProposal = (proposalId, response, options) =>
  api.post(`/bucket/proposals/${id(proposalId)}/response`, { response }, options);
export const getSharedBucket = (friendId, options) => api.get(`/bucket/shared/${id(friendId)}`, options);
export const markSharedDone = (friendId, sharedItemId, done, options) =>
  api.patch(`/bucket/shared/${id(friendId)}/items/${id(sharedItemId)}`, { done }, options);
