-- KAN-59 캡처마다 모델이 고른 제목 후보(최대 3개, 점수순)를 저장해요. 0008 뒤에 실행해요. 여러 번 실행해도 괜찮아요.
-- 앱은 이 후보 중 하나를 골라 user_title로 저장해요. 아직 분석하지 않은 캡처는 빈 목록이에요.
alter table public.shots add column if not exists title_candidates jsonb not null default '[]'::jsonb;
