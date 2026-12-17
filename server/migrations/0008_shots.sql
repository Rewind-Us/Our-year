-- KAN-57 캡처와 분석 결과, 사용자 수정. 0001~0007 뒤에 실행해요.
-- 파일은 기존 비공개 사진 버킷의 shots/ 경로에 보관해요.
create table if not exists public.shots (
    id               uuid primary key,
    user_id          uuid not null references public.profiles (user_id) on delete cascade,
    client_shot_id   varchar(200) not null,
    storage_path     varchar(300) not null,
    content_type     varchar(40) not null,
    saved_at         timestamptz not null,
    status           varchar(20) not null default 'queued',
    error_code       varchar(60),
    created_at       timestamptz not null default now(),
    updated_at       timestamptz not null default now(),
    target           text,
    activity         text,
    action_type      varchar(20),
    category_id      varchar(40),
    category_version integer,
    p_skip           double precision,
    model_hidden     boolean not null default false,
    user_title       varchar(200),
    user_activity    varchar(200),
    user_restored    boolean not null default false,
    decision         varchar(20),
    constraint shots_user_client_key unique (user_id, client_shot_id),
    constraint shots_status_check check (status in ('queued', 'analyzing', 'done', 'failed')),
    constraint shots_decision_check check (decision in ('next_year', 'done', 'past')),
    constraint shots_action_type_check check (
        action_type in ('VISIT', 'EAT', 'EXPERIENCE', 'TRAVEL', 'STAY', 'WATCH',
                        'BUY', 'LEARN', 'ACHIEVE', 'APPLY', 'DO', 'OTHER')
    ),
    constraint shots_p_skip_check check (p_skip between 0 and 1)
);

create index if not exists shots_user_saved_idx on public.shots (user_id, saved_at desc, id desc);
alter table public.shots enable row level security;
