# 탈퇴하면 지워지는 데이터 (KAN-91)

**계정을 삭제하면(`DELETE /me`) 서버에 있는 그 사람 데이터를 모두 바로 지워요.** 친구의 사진과 앨범은 친구에게 남아요. 코드는 [server/app/closing.py](../server/app/closing.py), 확인하는 테스트는 [test_data_deletion.py](../server/tests/test_data_deletion.py)예요.

예: 민지가 탈퇴하면 민지 사진, 답, 닉네임, 캡처, 버킷리스트, 로그인 계정이 지워져요. 우경의 앨범에는 두 사람이 맞다고 한 회고 카드가 우경 사진만으로 남고, 민지가 동의했던 공유 링크는 닫혀요.

## 새 표를 만들 때

1. 아래 「DB 표」에 한 줄을 더해요.
2. `test_data_deletion.py`의 `fill_every_table`에서 새 표에도 데이터를 만들어요.
3. `closing.py`에 지우는 코드를 더해요.

**하나라도 빠뜨리면 `test_data_deletion.py`가 실패해요.** 표 이름은 `app/models.py`에서 저절로 찾아요. 새 저장소(파일 버킷, 바깥 서비스)는 자동으로 찾지 못하니 「DB 밖」에 직접 적어요.

## DB 표

「나가기 규칙」은 [잇기 API 계약](linking-api.md#방-나가기와-계정-삭제-kan-48)을 따라요. 앨범의 마지막 사람이 탈퇴하면 앨범에 딸린 것도 모두 지워요.

| 표 | 담긴 것 | 탈퇴하면 |
| --- | --- | --- |
| `profiles` | 닉네임 | 삭제 |
| `consents` | 약관, 개인정보, 알림 동의 기록 | 삭제 |
| `push_tokens` | 휴대폰 푸시 토큰 | 삭제 |
| `rooms` | 앨범, 초대 코드, 만든 사람 | **친구가 있으면 유지**하고 만든 사람을 친구로 바꿔요. 마지막 사람이면 삭제 |
| `room_members` | 앨범에 들어간 사람 | 내 줄 삭제 |
| `photos` | 앨범에 올린 사진 정보, 촬영 시각 | 내 줄 삭제 |
| `photo_times` | 찍은 시각 목록 | 내 줄 삭제. 분석 뒤면 친구 것도 삭제 |
| `submissions` | 사진 제출 기록 | 내 줄 삭제 |
| `submission_photos` | 제출에 담은 사진 | 내 줄 삭제 |
| `analysis_consents` | 사진 분석 동의 기록 | 내 줄 삭제 |
| `jobs` | 분석 작업 | 분석이 시작된 앨범과 내 캡처의 작업 삭제 |
| `candidates` | 같이 보낸 순간(날짜, 시각 차이) | **두 사람이 맞다고 한 순간만 유지**, 나머지 삭제 |
| `candidate_photos` | 순간에 들어간 사진 | 내 사진 줄 삭제 |
| `candidate_responses` | 공개 여부와 같은 순간 답 | 내 줄 삭제 |
| `share_links` | 회고 공유 링크 | 앨범의 링크 모두 삭제. 친구가 만든 링크도 닫혀요 |
| `share_link_consents` | 공유 동의 | 앨범의 줄 모두 삭제 |
| `room_closures` | 「친구가 나간 앨범」 표시 | 내 줄 삭제. **친구에게는 표시 한 줄이 남아요**(친구 ID, 까닭, 시각. 떠난 사람이 누군지는 없음) |
| `shots` | 캡처에서 읽은 글자, 제목 후보, 관심사 | 삭제 |
| `bucket_items` | 내 버킷리스트 | 삭제 |
| `bucket_item_shots` | 버킷 항목에 붙은 캡처 | 삭제 |
| `bucket_proposals` | 친구와 주고받은 제안 | 보낸 것과 받은 것 모두 삭제 |
| `bucket_proposal_items` | 제안에 담은 항목 | 삭제 |
| `shared_bucket_items` | 두 사람의 우리 버킷리스트 | **친구 화면에서도 함께 삭제** |

## DB 밖

| 곳 | 담긴 것 | 탈퇴하면 |
| --- | --- | --- |
| 사진 저장소(Supabase Storage `photos`, 켜면 Cloudflare R2) | 앨범 사진, 사람 마스크, 분석 전이거나 실패한 캡처 이미지 | DB보다 먼저 삭제. R2를 켜면 두 곳 모두에서 삭제. 못 지우면 503이고 DB도 그대로라 다시 누르면 돼요 |
| Supabase 로그인(`auth.users`) | 이메일, 비밀번호, Apple 식별자 | 맨 마지막에 삭제. 실패하면 503이고 다시 누르면 이 단계만 해요 |
| Apple 로그인 연결 | Apple과 앱의 연결 | 앱이 받은 확인 코드로 끊어요. **확인 창을 닫았거나 서버에 `APPLE_*` 설정이 없으면 끊지 못해요.** 탈퇴는 계속돼요 |
| 분석 워커, API 서버 | 분석 중인 사진 | 메모리에서만 다뤄요. 업로드 중 생긴 임시 파일은 요청이 끝나면 없어져요. 미리보기는 `no-store`라 캐시에 남기지 않아요 |
| 서버 로그(Fly.io) | 방 ID, 작업 ID, 파일을 못 지웠을 때의 경로 | 지우지 않아요. 닉네임, 이메일, 사진, 캡처 글자는 적지 않아요 |
| 이어북, 회고 영상 | | 휴대폰에서만 만들어서 서버에 없어요 |
| 휴대폰의 앱 저장소 | 앨범 목록, 프로필 사진 등 | 탈퇴에 성공하면 앱이 삭제([withdraw.js](../app/src/account/withdraw.js)) |

심사용 가상 친구(`app/demo_reviewer.py`)의 사진은 심사 계정 사진의 사본이에요. 그래서 **심사 계정이 나가거나 탈퇴하면 사본과 앨범도 함께 지워요.**

**남을 수 있는 경우:** 사진을 올리다 DB 기록이 실패하고, 뒤이은 파일 지우기까지 실패하면 DB가 모르는 파일이 남아요. 아래 2번으로 찾아요.

## 배포 서버에서 확인하기

테스트 계정으로만 해요. Supabase SQL Editor에서 실행하고, 모두 읽기만 해요.

1. **탈퇴 전에** 테스트 계정의 사용자 ID를 적어 두고 아래를 실행해요. 0보다 큰 표가 보여야 해요. **탈퇴 뒤에** 다시 실행하면 모두 0이어야 해요.

```sql
with target as (select '여기에-사용자-ID'::text as id)
select t.table_name,
       (xpath('/row/n/text()', query_to_xml(
         format('select count(*) as n from public.%I x where x::text like %L', t.table_name, '%' || target.id || '%'),
         false, true, '')))[1]::text::int as rows_left
from information_schema.tables t, target
where t.table_schema = 'public' and t.table_type = 'BASE TABLE'
union all select 'auth.users', count(*)::int from auth.users, target where auth.users.id::text = target.id
union all select 'storage.objects', count(*)::int from storage.objects, target where name like '%' || target.id || '%'
order by 2 desc, 1;
```

2. DB가 모르는 파일이 없는지 봐요. 0이어야 해요.

```sql
select count(*) from storage.objects o
where o.bucket_id = 'photos' and o.created_at < now() - interval '1 day'
  and not exists (select 1 from public.photos p where o.name in (p.storage_path, p.person_mask_path))
  and not exists (select 1 from public.shots s where s.storage_path = o.name);
```

3. Apple 계정은 `DELETE /me` 응답의 `apple_revoke`가 `revoked`인지, 아이폰 「설정 > Apple 계정 > Apple로 로그인」에서 앱이 사라졌는지 봐요. 서버 설정은 `fly secrets list -a our-year-api`에 `APPLE_*` 네 개가 있는지로 확인해요.

R2를 켰다면 Cloudflare 버킷에서도 사용자 ID로 찾아봐요.

## 처리방침과 비교

[처리방침](../server/app/web/privacy.html)은 아직 바꾸지 않았어요. **아래는 팀이 정할 초안이에요.** 바꾸면 시행 7일 전에 앱과 페이지에 알려야 해요(처리방침 8번).

| 지금 문구 | 실제 동작 | 초안 |
| --- | --- | --- |
| 6번. 짧은 시간만 쓸 수 있는 **서명 주소**로만 보여 줘요 | 서명 주소를 쓰지 않아요. 서버가 볼 수 있는 사람인지 확인하고 보내요 | 사진 파일은 공개 주소가 없어요. 볼 수 있는 사람인지 서버가 확인한 뒤에만 보여 줘요. 회고 공유 링크를 만들면 링크를 가진 사람도 그 카드의 사진을 볼 수 있어요. |
| 3번. **Apple 로그인 연결도 끊어요** | Apple 확인 창을 닫으면 끊지 못해요 | Apple 확인을 마치면 Apple 로그인 연결도 끊어요. 확인하지 않았다면 아이폰 「설정 > Apple 계정 > Apple로 로그인」에서 직접 끊을 수 있어요. |
| 3번. 친구에게 남는 것이 없음 | 확정한 순간의 날짜와 「친구가 나갔어요」 표시는 친구 앨범에 남고, 우리 버킷리스트는 친구에게서도 지워져요 | 친구의 앨범에는 함께 확정한 순간의 날짜와 친구 사진, 친구가 나갔다는 표시만 남아요. 함께 만든 우리 버킷리스트는 친구에게서도 지워져요. |
| 4번. 맡기는 회사에 Cloudflare 없음 | R2를 켜면 사진이 Cloudflare에 저장돼요 | **R2를 켜기 전에** Cloudflare를 표에 더해요. |
