// 작업을 최대 limit개씩 동시에 돌리고, 결과는 넣은 순서대로 돌려줘요(KAN-102).
// 하나라도 실패하면 새 작업은 더 시작하지 않고, 이미 돌던 작업이 끝난 뒤 첫 오류를 던져요.
export async function mapLimit(items, limit, run) {
  const results = new Array(items.length);
  let next = 0;
  let failed = null;
  async function lane() {
    while (failed === null && next < items.length) {
      const index = next;
      next += 1;
      try {
        results[index] = await run(items[index], index);
      } catch (error) {
        failed ??= { error };
      }
    }
  }
  await Promise.all(Array.from({ length: Math.max(1, Math.min(limit, items.length)) }, lane));
  if (failed) throw failed.error;
  return results;
}
