-- KAN-41 후보, 공개 승인, 같은 순간 확인
-- 0001~0004를 먼저 실행한 뒤, Supabase 대시보드 > SQL Editor에 붙여 넣고 한 번 실행해요. 여러 번 실행해도 괜찮아요.
-- app/models.py와 모양이 같아야 해요. 한쪽을 바꾸면 다른 쪽도 같이 바꿔요.

-- 1. 분석이 찾은 "같이 보낸 순간" 후보 하나당 한 줄. 회차마다 최대 3개예요.
create table if not exists public.candidates (
    id               uuid primary key,
    room_id          uuid not null references public.rooms (id) on delete cascade,
    round            integer not null,
    job_id           uuid references public.jobs (id) on delete set null,
    event_date       date not null,          -- 순간이 있었던 날(한국 시각)
    match_kind       varchar(40),            -- same_scene 등. 분석이 구분하지 못하면 null
    time_gap_minutes integer,                -- 두 사람 사진의 촬영 시각 차이 중 가장 작은 값(분)
    created_at       timestamptz not null default now()
);
create index if not exists candidates_room_round_idx on public.candidates (room_id, round);

-- 2. 후보에 들어간 사진 한 장당 한 줄. 사진이 지워지면 같이 지워져요.
create table if not exists public.candidate_photos (
    candidate_id uuid not null references public.candidates (id) on delete cascade,
    photo_id     uuid not null references public.photos (id) on delete cascade,
    primary key (candidate_id, photo_id)
);

-- 3. 후보마다 참여자 한 명당 한 줄. 공개 여부와 같은 순간 답이에요.
--    후보 상태(awaiting_visibility, confirmed 등)는 저장하지 않고 이 두 칸에서 서버가 계산해요.
create table if not exists public.candidate_responses (
    candidate_id uuid not null references public.candidates (id) on delete cascade,
    user_id      uuid not null,
    room_id      uuid not null,
    visibility   varchar(20) not null default 'pending',
    confirmation varchar(20) not null default 'pending',
    updated_at   timestamptz not null default now(),
    primary key (candidate_id, user_id),
    constraint candidate_responses_visibility_check check (visibility in ('pending', 'approved', 'declined')),
    constraint candidate_responses_confirmation_check
        check (confirmation in ('pending', 'same_moment', 'different_moment')),
    -- 방 참여자만 답할 수 있어요. 참여 기록이 지워지면 같이 지워져요.
    constraint candidate_responses_member_fkey foreign key (room_id, user_id)
        references public.room_members (room_id, user_id) on delete cascade
);

-- 4. 다른 표와 같아요. 정책이 없으니 앱이 Supabase로 직접 읽고 쓸 수 없고, 항상 서버를 거쳐요.
alter table public.candidates enable row level security;
alter table public.candidate_photos enable row level security;
alter table public.candidate_responses enable row level security;
