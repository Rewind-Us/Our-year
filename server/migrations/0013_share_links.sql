-- KAN-78 회고 공유 링크. 0001~0012 뒤에 실행해요.
create table if not exists public.share_links (
    id         uuid primary key,
    room_id    uuid not null references public.rooms (id) on delete cascade,
    token      varchar(64) not null unique,
    created_by uuid not null references public.profiles (user_id) on delete cascade,
    created_at timestamptz not null default now(),
    expires_at timestamptz not null,
    revoked_at timestamptz
);
create index if not exists share_links_room_idx on public.share_links (room_id);

create table if not exists public.share_link_consents (
    link_id      uuid not null references public.share_links (id) on delete cascade,
    user_id      uuid not null references public.profiles (user_id) on delete cascade,
    consented_at timestamptz not null default now(),
    primary key (link_id, user_id)
);

-- 앱은 API 서버로만 읽고 써요. 바깥에서 Data API로 직접 읽지 못하게 RLS를 켜고 정책은 두지 않아요.
alter table public.share_links enable row level security;
alter table public.share_link_consents enable row level security;
