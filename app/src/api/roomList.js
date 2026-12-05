import { api } from './client';

export const listRooms = () => api.get('/rooms');
