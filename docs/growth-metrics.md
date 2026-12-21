# 홍보 기간 지표와 몰림 점검

홍보 기간(2026-12-22~2027-01-11)에 Supabase SQL Editor에서 하루 한 번 돌리는 SQL이에요. 앱에 분석 SDK를 넣지 않고 서버 DB만 읽어요. 그래서 개인정보 라벨과 심사는 바뀌지 않아요.

- 날짜는 한국 시각으로 잘라요.
- 탈퇴한 사람의 기록은 DB에서 지워져서 세지 않아요.
- 채널별 설치 수는 App Store Connect의 앱 분석에서 캠페인 링크(`ct=`)별로 봐요.

## 1. 하루 점검 (몰림)

결과를 보고 [배포 안내](deploy.md#워커-늘리기와-연말-몰림-대비)의 기준대로 워커를 늘리거나 항상 켜기로 바꿔요.

```sql
select
  (select count(*) from profiles where created_at > now() - interval '1 day') as 오늘_가입,
  (select count(*) from profiles where created_at > now() - interval '1 hour') as 한시간_가입,
  count(*) filter (where kind = 'linking' and status = 'queued') as 잇기_대기,
  count(*) filter (where kind = 'shots' and status = 'queued') as 캡처_대기,
  max(now() - created_at) filter (where kind = 'linking' and status = 'queued') as 잇기_최장_대기,
  max(now() - created_at) filter (where kind = 'shots' and status = 'queued') as 캡처_최장_대기,
  count(*) filter (where status = 'failed' and error_code = 'analysis_timeout'
                   and finished_at > now() - interval '1 day') as 오늘_시간초과
from jobs;
```

| 이럴 때 | 뜻 |
| --- | --- |
| `한시간_가입`이 30 가까이 | 이메일 가입 확인 메일이 Supabase 발송 한도(Authentication > Rate Limits)에 걸려요. Apple 로그인은 상관없어요 |
| `잇기_최장_대기`가 10분 넘음 | 워커를 늘려요. 1시간을 넘으면 그 방은 분석 실패가 돼요 |
| `캡처_최장_대기`가 몇 시간 | 캡처는 늦어도 실패하지 않지만, 사용자가 결과를 못 봐요. 잇기는 캡처보다 먼저 처리해요 |
| `오늘_시간초과`가 0보다 큼 | 실패한 방은 앱에서 다시 시도할 수 있어요. 워커 수를 먼저 늘려요 |

## 2. 저장 공간

Supabase 무료 플랜은 저장 공간이 1GB예요. 플랜 한도의 80%를 넘으면 플랜이나 캡처 한도를 다시 정해요.

```sql
select bucket_id,
       count(*) as 파일_수,
       round(sum((metadata->>'size')::bigint) / 1e9, 2) as gb
from storage.objects
group by bucket_id
order by gb desc;
```

## 3. 가입부터 공유까지 (날짜별)

가입한 날마다 그날 가입한 사람이 어디까지 갔는지 봐요. 홍보 글을 올린 날과 비교해요.

```sql
with u as (
  select user_id, (created_at at time zone 'Asia/Seoul')::date as 가입일 from profiles
),
made as (select distinct created_by as user_id from rooms),
joined as (  -- 내가 만든 방에 친구가 들어옴
  select distinct r.created_by as user_id
  from rooms r join room_members m on m.room_id = r.id and m.user_id <> r.created_by
),
invited as (  -- 친구 초대로 들어온 사람
  select distinct m.user_id
  from room_members m join rooms r on r.id = m.room_id and r.created_by <> m.user_id
),
submitted as (select distinct user_id from submissions),
recap as (
  select distinct m.user_id
  from room_members m join rooms r on r.id = m.room_id
  where r.status = 'recap_ready'
),
shared as (select distinct created_by as user_id from share_links),
captured as (select distinct user_id from shots)
select u.가입일,
       count(*) as 가입,
       count(*) filter (where u.user_id in (select user_id from invited)) as 초대로_가입,
       count(*) filter (where u.user_id in (select user_id from made)) as 방_만듦,
       count(*) filter (where u.user_id in (select user_id from joined)) as 친구_들어옴,
       count(*) filter (where u.user_id in (select user_id from submitted)) as 사진_제출,
       count(*) filter (where u.user_id in (select user_id from recap)) as 회고_받음,
       count(*) filter (where u.user_id in (select user_id from shared)) as 공유_링크,
       count(*) filter (where u.user_id in (select user_id from captured)) as 캡처_올림
from u
where u.가입일 >= date '2026-12-15'
group by u.가입일
order by u.가입일;
```

- `초대로_가입 / 가입`이 높을수록 친구 초대가 새 사용자를 데려오고 있어요.
- `친구_들어옴 / 방_만듦`이 낮으면 초대 링크를 받은 친구가 설치에서 멈춰요. 초대 페이지와 안드로이드 친구 비율을 먼저 봐요.
- `회고_받음 / 사진_제출`이 낮으면 분석 대기나 후보 없음이 원인이에요. 1번 점검의 대기 시간을 같이 봐요.
