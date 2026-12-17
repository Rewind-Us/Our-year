-- KAN-53 내년 버킷리스트, 친구 제안, 우리 버킷리스트. 0001~0010 뒤에 실행해요.
create table if not exists public.bucket_items (
    id         uuid primary key,
    user_id    uuid not null references public.profiles (user_id) on delete cascade,
    title      varchar(200) not null,
    done       boolean not null default false,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);
create index if not exists bucket_items_user_idx on public.bucket_items (user_id, created_at);

-- 캡처 한 장은 버킷 항목 하나에만 붙어요.
create table if not exists public.bucket_item_shots (
    item_id uuid not null references public.bucket_items (id) on delete cascade,
    shot_id uuid not null references public.shots (id) on delete cascade,
    primary key (item_id, shot_id),
    constraint bucket_item_shots_shot_key unique (shot_id)
);

create table if not exists public.bucket_proposals (
    id           uuid primary key,
    from_user_id uuid not null references public.profiles (user_id) on delete cascade,
    to_user_id   uuid not null references public.profiles (user_id) on delete cascade,
    message      varchar(200),
    status       varchar(20) not null default 'pending',
    created_at   timestamptz not null default now(),
    responded_at timestamptz,
    constraint bucket_proposals_status_check check (status in ('pending', 'accepted', 'later'))
);
create index if not exists bucket_proposals_from_idx on public.bucket_proposals (from_user_id, to_user_id);
create index if not exists bucket_proposals_to_idx on public.bucket_proposals (to_user_id, from_user_id);

create table if not exists public.bucket_proposal_items (
    proposal_id uuid not null references public.bucket_proposals (id) on delete cascade,
    item_id     uuid not null references public.bucket_items (id) on delete cascade,
    primary key (proposal_id, item_id)
);

-- 두 사람의 우리 버킷리스트. ID가 작은 사람이 user_a예요. 제목과 분류는 들어갈 때 복사해 둬요.
create table if not exists public.shared_bucket_items (
    id          uuid primary key,
    user_a      uuid not null references public.profiles (user_id) on delete cascade,
    user_b      uuid not null references public.profiles (user_id) on delete cascade,
    source_key  varchar(260) not null,
    title       varchar(200) not null,
    category_id varchar(40),
    reason      varchar(20) not null,
    done_by_a   boolean not null default false,
    done_by_b   boolean not null default false,
    created_at  timestamptz not null default now(),
    constraint shared_bucket_items_pair_check check (user_a < user_b),
    constraint shared_bucket_items_reason_check check (reason in ('both_saved', 'proposed')),
    constraint shared_bucket_items_source_key unique (user_a, user_b, source_key)
);

alter table public.bucket_items enable row level security;
alter table public.bucket_item_shots enable row level security;
alter table public.bucket_proposals enable row level security;
alter table public.bucket_proposal_items enable row level security;
alter table public.shared_bucket_items enable row level security;
