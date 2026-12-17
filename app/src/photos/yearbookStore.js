import AsyncStorage from '@react-native-async-storage/async-storage';
import { createYearbookPersistence } from './yearbookPersistence';

export { yearbookKey } from './yearbookPersistence';
export const { loadYearbook, updateYearbook, clearYearbooks } = createYearbookPersistence(AsyncStorage);
