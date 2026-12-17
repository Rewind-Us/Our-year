-- KAN-43 분석 워커가 줄에서 작업을 가져갈 때 쓰는 인덱스
-- 0001~0005를 먼저 실행한 뒤, Supabase 대시보드 > SQL Editor에 붙여 넣고 한 번 실행해요. 여러 번 실행해도 괜찮아요.
-- app/models.py와 모양이 같아야 해요. 한쪽을 바꾸면 다른 쪽도 같이 바꿔요.
--
-- 워커는 "기다리는(queued) 작업 중 가장 오래된 것"을 자주 찾아요(app/analysis.py claim_next_job).
-- 끝난 작업이 쌓여도 기다리는 줄만 보도록 queued 줄만 담는 부분 인덱스를 둬요.
-- jobs.kind(linking, shots)는 0003에 이미 있어요. 새 칸은 없어요.
create index if not exists jobs_queued_idx on public.jobs (kind, created_at) where status = 'queued';
