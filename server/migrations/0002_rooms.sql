-- KAN-26 방 만들기와 초대 코드로 참여하기
-- 0001_profiles_consents.sql을 먼저 실행한 뒤, Supabase 대시보드 > SQL Editor에 붙여 넣고 한 번 실행해요.
-- app/models.py와 모양이 같아야 해요. 한쪽을 바꾸면 다른 쪽도 같이 바꿔요.

-- 방 하나당 한 줄. 초대 코드는 하이픈 없이 대문자 8자로 저장해요(화면에는 K7Q2-MX9P).
create table if not exists public.rooms (
    id          uuid primary key,
    invite_code varchar(8) not null unique check (invite_code ~ '^[A-HJKMNP-Z2-9]{8}$'),
    created_by  uuid not null references public.profiles (user_id) on delete cascade,
    status      varchar(30) not null default 'awaiting_submission',
    capacity    smallint not null check (capacity >= 2),  -- 방을 만들 때의 정원(첫 베타는 2)
    created_at  timestamptz not null default now(),
    constraint rooms_status_check check (status in ('awaiting_submission'))
);

-- 방에 들어간 사람 한 명당 한 줄. seat 1은 만든 사람, 2부터는 들어온 순서예요.
-- (room_id, seat)가 겹치지 않아서, 두 사람이 동시에 같은 자리에 앉으려 해도 한 명만 들어가요.
create table if not exists public.room_members (
    room_id   uuid not null references public.rooms (id) on delete cascade,
    user_id   uuid not null references public.profiles (user_id) on delete cascade,
    seat      smallint not null,
    joined_at timestamptz not null default now(),
    primary key (room_id, user_id),
    constraint room_members_seat_check check (seat >= 1),
    constraint room_members_room_seat_key unique (room_id, seat)
);

-- "내가 들어간 방" 찾기용
create index if not exists room_members_user_idx on public.room_members (user_id);

-- 0001과 같아요. 정책이 없으니 앱이 Supabase로 직접 읽고 쓸 수 없고, 항상 서버를 거쳐요.
alter table public.rooms enable row level security;
alter table public.room_members enable row level security;
