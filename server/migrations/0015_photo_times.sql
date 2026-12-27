-- KAN-143 잇기 사진을 골라 줄 때 두 사람이 찍은 시각을 맞춰 보는 표예요. 0014 뒤에 실행해요. 여러 번 실행해도 괜찮아요.
-- app/models.py와 모양이 같아야 해요. 한쪽을 바꾸면 다른 쪽도 같이 바꿔요.

-- 한 사람이 한 방에 한 줄. 사진 없이 찍은 시각(1970년부터 센 분)만 있어요. 회고 카드가 나오면 서버가 지워요.
create table if not exists public.photo_times (
    room_id    uuid not null,
    user_id    uuid not null,
    minutes    jsonb not null,
    -- 시각 목록이 바뀐 횟수. 목록을 바꿔 가며 친구 시각을 알아내지 못하게 세어요.
    changes    integer not null default 1,
    -- 시각을 서버로 보내는 데 처음 동의한 때
    agreed_at  timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    primary key (room_id, user_id),
    -- 방이나 참여 기록이 지워지면 같이 지워져요.
    constraint photo_times_member_fkey foreign key (room_id, user_id)
        references public.room_members (room_id, user_id) on delete cascade
);

-- 다른 표와 같아요. 정책이 없으니 앱이 Supabase로 직접 읽고 쓸 수 없고, 항상 서버를 거쳐요.
alter table public.photo_times enable row level security;
