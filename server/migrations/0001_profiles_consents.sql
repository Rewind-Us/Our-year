-- KAN-25 약관 동의와 닉네임 테이블
-- Supabase 대시보드 > SQL Editor에 붙여 넣고 한 번 실행해요.
-- app/models.py와 모양이 같아야 해요. 한쪽을 바꾸면 다른 쪽도 같이 바꿔요.

-- 사용자 한 명당 한 줄. user_id는 Supabase Auth 사용자 ID예요.
-- Supabase에서 계정을 지우면 프로필과 동의 기록도 같이 지워져요(on delete cascade).
create table if not exists public.profiles (
    user_id    uuid primary key references auth.users (id) on delete cascade,
    nickname   varchar(20) check (nickname is null or char_length(btrim(nickname)) between 1 and 20),
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);

-- 동의할 때마다 한 줄씩 쌓여요. 같은 종류는 id가 가장 큰 줄이 지금 상태예요.
create table if not exists public.consents (
    id             bigint generated always as identity primary key,
    user_id        uuid not null references public.profiles (user_id) on delete cascade,
    type           varchar(20) not null,
    policy_version varchar(40) not null,
    agreed         boolean not null,
    decided_at     timestamptz not null default now(),
    constraint consents_type_check check (type in ('terms', 'privacy', 'push'))
);

create index if not exists consents_user_type_idx on public.consents (user_id, type, id);

-- 앱이 Supabase 공개 키(anon key)로 이 테이블을 직접 읽고 쓰지 못하게 막아요.
-- 정책(policy)을 하나도 만들지 않으면 앱에서 오는 요청은 모두 거절돼요.
-- 우리 서버는 DATABASE_URL(postgres 계정)로 붙기 때문에 영향이 없어요.
alter table public.profiles enable row level security;
alter table public.consents enable row level security;
