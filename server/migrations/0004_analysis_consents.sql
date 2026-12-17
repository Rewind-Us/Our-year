-- KAN-39 사진 분석 동의 기록
-- 0003을 실행한 뒤, Supabase 대시보드 > SQL Editor에 붙여 넣고 한 번 실행해요. 여러 번 실행해도 괜찮아요.
-- app/models.py와 모양이 같아야 해요. 한쪽을 바꾸면 다른 쪽도 같이 바꿔요.

-- 사진을 제출할 때 받은 분석 동의 한 번당 한 줄. 지우거나 고치지 않고 쌓아요.
-- 다시 고르기로 제출 줄(submissions)이 지워져도 "언제 동의했는지"는 남아요.
create table if not exists public.analysis_consents (
    id        bigint generated always as identity primary key,
    room_id   uuid not null,
    user_id   uuid not null,
    round     integer not null,
    agreed_at timestamptz not null default now(),
    -- 방이나 참여 기록이 지워지면 같이 지워져요.
    constraint analysis_consents_member_fkey foreign key (room_id, user_id)
        references public.room_members (room_id, user_id) on delete cascade
);
create index if not exists analysis_consents_room_user_idx on public.analysis_consents (room_id, user_id);

-- 다른 표와 같아요. 정책이 없으니 앱이 Supabase로 직접 읽고 쓸 수 없고, 항상 서버를 거쳐요.
alter table public.analysis_consents enable row level security;
