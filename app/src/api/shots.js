import { api } from './client';

export const getShotCategories = () => api.get('/shots/categories');
