-- KAN-39 사진 올리기와 제출, 분석 작업
-- 0001, 0002를 먼저 실행한 뒤, Supabase 대시보드 > SQL Editor에 붙여 넣고 한 번 실행해요. 여러 번 실행해도 괜찮아요.
-- app/models.py와 모양이 같아야 해요. 한쪽을 바꾸면 다른 쪽도 같이 바꿔요.

-- 1. 방 상태를 계약(docs/linking-api.md)의 6개로 넓혀요. 0002는 awaiting_submission 하나만 허용했어요.
alter table public.rooms drop constraint if exists rooms_status_check;
alter table public.rooms add constraint rooms_status_check check (status in (
    'awaiting_submission', 'analyzing', 'reviewing', 'recap_ready', 'no_candidates', 'analysis_failed'
));

-- 2. 방에 회차(round)와 이번 회차 분석 작업(job_id)을 더해요. 기존 방은 round 1, job_id 없음.
alter table public.rooms add column if not exists round integer not null default 1;
alter table public.rooms drop constraint if exists rooms_round_check;
alter table public.rooms add constraint rooms_round_check check (round >= 1);
alter table public.rooms add column if not exists job_id uuid;

-- 3. 올린 사진 한 장당 한 줄. 파일은 Storage 버킷 photos에 있고 여기엔 위치만 적어요. 위치 정보(GPS)는 받지 않아요.
create table if not exists public.photos (
    id              uuid primary key,
    room_id         uuid not null,
    user_id         uuid not null,
    client_photo_id varchar(200) not null,   -- 앱이 정한 이름표(기기 사진 ID 등)
    storage_path    varchar(300) not null,   -- {방 ID}/{사용자 ID}/{사진 ID}.jpg
    content_type    varchar(40) not null,
    size_bytes      integer not null,
    captured_at     timestamptz,             -- 촬영 시각, 모르면 null
    created_at      timestamptz not null default now(),
    constraint photos_size_check check (size_bytes > 0),
    -- 같은 사진을 다시 올려도 한 줄만 생겨요.
    constraint photos_room_user_client_key unique (room_id, user_id, client_photo_id),
    -- 방 참여자만 사진을 가질 수 있어요. 방이나 참여 기록이 지워지면 사진 줄도 지워져요(Storage 파일은 따로 지워야 해요).
    constraint photos_member_fkey foreign key (room_id, user_id)
        references public.room_members (room_id, user_id) on delete cascade
);

-- 4. 제출 한 번당 한 줄. 줄이 있으면 members[].submission_status가 submitted예요.
create table if not exists public.submissions (
    room_id      uuid not null,
    user_id      uuid not null,
    round        integer not null,
    submitted_at timestamptz not null default now(),
    primary key (room_id, user_id),
    constraint submissions_member_fkey foreign key (room_id, user_id)
        references public.room_members (room_id, user_id) on delete cascade
);

-- 5. 제출에 들어간 사진 한 장당 한 줄.
create table if not exists public.submission_photos (
    room_id  uuid not null,
    user_id  uuid not null,
    photo_id uuid not null references public.photos (id) on delete cascade,
    primary key (room_id, user_id, photo_id),
    constraint submission_photos_submission_fkey foreign key (room_id, user_id)
        references public.submissions (room_id, user_id) on delete cascade
);

-- 6. 분석 작업 하나당 한 줄. 두 사람이 모두 제출하면 회차마다 하나 생겨요.
create table if not exists public.jobs (
    id              uuid primary key,
    room_id         uuid not null references public.rooms (id) on delete cascade,
    round           integer not null,
    kind            varchar(20) not null default 'linking',
    status          varchar(20) not null default 'queued',
    progress_done   integer,
    progress_total  integer,
    error_code      varchar(60),
    error_retryable boolean,
    created_at      timestamptz not null default now(),
    started_at      timestamptz,
    finished_at     timestamptz,
    constraint jobs_kind_check check (kind in ('linking', 'shots')),
    constraint jobs_status_check check (status in ('queued', 'processing', 'succeeded', 'failed'))
);
create index if not exists jobs_room_idx on public.jobs (room_id);

-- rooms.job_id → jobs.id (jobs 표를 만든 뒤에 연결해요)
alter table public.rooms drop constraint if exists rooms_job_id_fkey;
alter table public.rooms add constraint rooms_job_id_fkey
    foreign key (job_id) references public.jobs (id) on delete set null;

-- 7. 0001, 0002와 같아요. 정책이 없으니 앱이 Supabase로 직접 읽고 쓸 수 없고, 항상 서버를 거쳐요.
alter table public.photos enable row level security;
alter table public.submissions enable row level security;
alter table public.submission_photos enable row level security;
alter table public.jobs enable row level security;

-- 8. 사진 파일을 넣을 비공개 버킷. public = false라서 주소를 알아도 로그인 없이 볼 수 없어요.
--    Storage 정책(storage.objects)도 만들지 않아서, 앱은 Storage에 직접 올리거나 읽지 못하고 서버(서비스 키)만 다뤄요.
insert into storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
values ('photos', 'photos', false, 5242880, array['image/jpeg', 'image/png', 'image/webp', 'image/heic'])
on conflict (id) do nothing;
