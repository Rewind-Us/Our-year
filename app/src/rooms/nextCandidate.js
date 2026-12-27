// 방금 답한 후보 다음에 보여 줄 자리예요. 뒤에서 아직 답하지 않은 후보를 먼저 찾고, 없으면 앞에서 찾아요.
// 모두 답했으면 null이에요(그 자리에 머물러요). 그사이 후보가 목록에서 빠졌으면 처음부터 찾아요.
export function nextCandidateIndex(list, answeredId, isDone) {
  const at = list.findIndex((item) => item.candidate_id === answeredId);
  const open = (item) => item.candidate_id !== answeredId && !isDone(item);
  const after = list.findIndex((item, index) => index > at && open(item));
  const found = after >= 0 ? after : list.findIndex(open);
  return found >= 0 ? found : null;
}
