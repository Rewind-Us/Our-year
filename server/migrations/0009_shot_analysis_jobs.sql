-- KAN-58 캡처 한 장마다 분석 작업을 저장해요. 0008 뒤에 실행해요.
alter table public.jobs
    add column if not exists shot_id uuid references public.shots (id) on delete cascade,
    alter column room_id drop not null,
    alter column round drop not null,
    drop constraint if exists jobs_kind_check,
    drop constraint if exists jobs_subject_check;

alter table public.jobs
    add constraint jobs_kind_check check (kind in ('linking', 'shots', 'shot_analysis')),
    add constraint jobs_subject_check check (
        (kind = 'shot_analysis' and shot_id is not null and room_id is null and round is null)
        or (kind <> 'shot_analysis' and shot_id is null and room_id is not null and round is not null)
    );

create index if not exists jobs_shot_idx on public.jobs (shot_id);
create unique index if not exists jobs_active_shot_idx on public.jobs (shot_id)
    where status in ('queued', 'processing') and shot_id is not null;

-- KAN-57에서 대기 상태로 저장한 캡처도 작업을 만들어 처리해요.
-- 대기 시간은 작업을 처음 만든 시각부터 재요.
insert into public.jobs (id, kind, shot_id, status, progress_done, progress_total)
select gen_random_uuid(), 'shot_analysis', shots.id, 'queued', 0, 1
from public.shots
where shots.status = 'queued'
  and not exists (select 1 from public.jobs where jobs.shot_id = shots.id)
on conflict do nothing;
