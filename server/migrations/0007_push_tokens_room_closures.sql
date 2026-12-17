-- KAN-48 푸시 토큰과 방 닫힘 기록
-- 0001~0006을 먼저 실행한 뒤, Supabase 대시보드 > SQL Editor에 붙여 넣고 한 번 실행해요.
-- 여러 번 실행해도 괜찮아요. 0006(KAN-43 분석 워커)과 상관없는 표라 둘 중 무엇을 먼저 실행해도 돼요.
-- app/models.py와 모양이 같아야 해요. 한쪽을 바꾸면 다른 쪽도 같이 바꿔요.

-- 1. 휴대폰 한 대의 푸시 토큰(Expo push token)당 한 줄.
--    같은 휴대폰에서 다른 계정으로 로그인하면 줄의 주인(user_id)만 바뀌어요. 계정을 지우면 같이 지워져요.
create table if not exists public.push_tokens (
    token      varchar(200) primary key,
    user_id    uuid not null references public.profiles (user_id) on delete cascade,
    platform   varchar(10) not null,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    constraint push_tokens_platform_check check (platform in ('ios', 'android'))
);
create index if not exists push_tokens_user_idx on public.push_tokens (user_id);

-- 2. 친구가 나가거나 계정을 지워 방이 닫혔을 때, 남은 사람 한 명당 한 줄.
--    방과 사진은 모두 지우고 "친구가 떠나서 닫혔다"는 사실만 남겨요. 떠난 사람이 누군지는 적지 않아요.
--    방 줄은 이미 지워져서 rooms를 가리키지 않아요(외래 키 없음).
create table if not exists public.room_closures (
    room_id   uuid not null,
    user_id   uuid not null references public.profiles (user_id) on delete cascade,
    reason    varchar(20) not null,
    closed_at timestamptz not null default now(),
    primary key (room_id, user_id),
    constraint room_closures_reason_check check (reason in ('left', 'account_deleted'))
);
create index if not exists room_closures_user_idx on public.room_closures (user_id);

-- 3. 다른 표와 같아요. 정책이 없으니 앱이 Supabase로 직접 읽고 쓸 수 없고, 항상 서버를 거쳐요.
alter table public.push_tokens enable row level security;
alter table public.room_closures enable row level security;

-- 참고: rooms.created_by의 on delete cascade(0002)는 그대로 둬요.
-- 서버는 계정을 지우기 전에 그 사람이 들어간 방을 모두 닫아서(app/closing.py), cascade가 혼자 방을 지우는 일은 없어요.
