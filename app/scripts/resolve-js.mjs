// node 테스트에서 expo 빌드 파일의 확장자 없는 import(./foo)를 ./foo.js로 찾게 해요.
import { register } from 'node:module';

register('data:text/javascript,' + encodeURIComponent(`
export async function resolve(spec, ctx, next) {
  try { return await next(spec, ctx); } catch (error) {
    if (spec.startsWith('.') && !spec.endsWith('.js')) return next(spec + '.js', ctx);
    throw error;
  }
}`));
