# 잇기 API 계약

친구 두 명이 각자 고른 사진에서 같이 보낸 순간을 찾아 회고에 담아요. 필드 이름은 서버, DB, AI 워커와 같은 snake_case를 써요(2026-12-01 결정). 이 문서의 상태 이름, 값, 경로가 기준이고, 프런트의 예시 흐름(mock)과 서버 구현은 이 문서에 맞춰요.

## 공통 규칙

- **인증**: 초대 미리보기를 빼면 모든 요청에 Supabase 로그인 토큰(`Authorization: Bearer`)을 보내요. 별도 참여 세션은 두지 않아요.
- **오류 모양**: `{"detail": {"code": "...", "message": "..."}}`. 화면 분기는 `code`로만 하고 `message`는 그대로 보여 줘도 되는 안내 문구예요. 입력 검사 오류는 422 `validation_error`이고, 틀린 칸을 `fields`(예: `["body.file"]`)로 더 알려 줘요. 없는 주소는 404 `not_found`예요.
- **시각**: 시간대가 포함된 ISO 8601(`2026-12-14T10:20:00+09:00`). 촬영 시각을 알 수 없으면 `null`이에요.
- **ID**: 모든 ID는 문자열이에요. 프런트는 ID의 모양(uuid 여부, 접두어)에 기대지 않아요.
- **모르는 값 다루기**: 상태 값(enum)은 뒤에 새 값이 더해질 수 있어요. 프런트는 모르는 값을 받으면 오류로 멈추지 말고 "잠시 후 다시 확인" 안내와 다시 조회를 보여 줘요. 응답에 모르는 필드가 있으면 무시해요.
- **같은 요청 다시 보내기**: 제출, 공개 승인, 확인은 같은 값을 다시 보내도 결과가 한 번 보낸 것과 같아요. 네트워크 오류 뒤에는 그대로 다시 보내면 돼요.

## 상태

### 방 상태 `room.status`

| 값 | 뜻 | 다음 상태 |
| --- | --- | --- |
| `awaiting_submission` | 친구를 기다리거나, 한 명 이상이 아직 사진을 내지 않음 | `analyzing` |
| `analyzing` | 두 사람 모두 제출, 분석 작업 진행 중 | `reviewing`, `no_candidates`, `analysis_failed` |
| `reviewing` | 후보가 나왔고 공개 승인이나 같은 순간 확인이 남음 | `recap_ready`, `no_candidates` |
| `recap_ready` | 모든 후보의 결과가 정해졌고 회고에 담긴 순간이 1개 이상 | `no_candidates`, `reviewing`(공개를 거두거나 다시 공개) |
| `no_candidates` | 분석 결과 후보가 없거나, 모든 후보가 제외됨 | `awaiting_submission`(다시 고르기), `recap_ready`, `reviewing`(다시 공개) |

공개를 거두거나 다시 공개하면 서버가 후보 결과로 방 상태를 다시 계산해요(KAN-41). 다시 공개한 후보에 같은 순간 확인이 남아 있으면 방은 `reviewing`으로 돌아가요.
| `analysis_failed` | 분석 작업 실패 | `analyzing`(다시 시도), `awaiting_submission`(다시 고르기) |

친구가 아직 들어오지 않은 상태는 따로 두지 않고 `members` 수와 `capacity`로 판단해요.

### 내 제출 상태 `members[].submission_status`

`pending`(아직 안 냄), `submitted`(냄).

### 후보 상태 `candidates.items[].candidate_status`

| 값 | 뜻 |
| --- | --- |
| `awaiting_visibility` | 두 사람 중 누군가 아직 공개 승인을 하지 않음 |
| `awaiting_confirmation` | 두 사람 모두 공개했고, 같은 순간 확인이 남음 |
| `confirmed` | 두 사람 모두 `same_moment`. 회고에 들어감 |
| `excluded` | 한 사람 이상이 공개를 거절했거나(거두었거나) `different_moment`를 고름. 회고에서 빠짐 |

`excluded`인 후보는 `exclusion_reason`(`not_shared`, `different_moment`)을 함께 보내요.

**공개를 거절한 후보는 친구에게 없는 것처럼 보여요(2026-12-02 결정).** 내가 공개를 거절하거나 거둔 후보는 친구의 후보 목록과 회고에서 아예 빠지고, 후보 수에도 세지 않아요. 친구는 그런 후보가 있었다는 것도 알 수 없어요. 나에게는 `viewer_visibility: declined`, `exclusion_reason: not_shared`로 남아서 "공개한 사진 관리"에서 다시 공개할 수 있어요. 다시 공개하면 친구 목록에 다시 나타나요.

### 공개와 확인 값

| 필드 | 값 |
| --- | --- |
| `viewer_visibility`, `partner_visibility` | `pending`, `approved`, `declined` |
| `viewer_confirmation`, `partner_confirmation` | `pending`, `same_moment`, `different_moment` |

## 화면과 상태

새로 접속하거나 새로고침하면 `GET /rooms/{id}`로 방을 조회하고, 아래 표로 이어서 볼 화면을 정해요.

| 화면 | 판단 기준 | 가능한 행동 |
| --- | --- | --- |
| 친구 초대 | `members` 수가 `capacity`보다 적음 | 초대 링크 보내기 |
| 사진 선택 | `awaiting_submission`, 내 `submission_status: pending` | 사진 올리고 제출하기 |
| 친구 제출 대기 | `awaiting_submission`, 내 상태 `submitted` | 상태 다시 조회 |
| 분석 중 | `analyzing` | `GET /jobs/{job_id}`로 진행 조회 |
| 내 사진 공개 | `reviewing`, 내 `viewer_visibility: pending`인 후보가 있음 | 후보별 공개 여부 저장 |
| 같은 순간 확인 | `reviewing`, `awaiting_confirmation`이면서 내 `viewer_confirmation: pending`인 후보가 있음 | `same_moment` 또는 `different_moment` |
| 친구 확인 대기 | `reviewing`, 내가 할 일은 없고 친구 응답이 남음 | 후보 다시 조회 |
| 공동 회고 | `recap_ready` | `GET /rooms/{id}/recap` |
| 후보 없음 | `no_candidates` | 다시 고르기 |
| 분석 실패 | `analysis_failed` | 다시 시도, 다시 고르기 |
| 방 닫힘 | 410 `room_closed`(친구가 나갔거나 계정을 지움) | "이 방은 더 이상 볼 수 없어요"를 짧게 보여 주고, 기억한 방을 목록에서 조용히 빼고 홈으로 |

"내가 확인을 다 했는지"는 서버에 따로 저장하지 않고 후보 목록에서 계산해요. 내가 볼 수 있는 후보 가운데 `viewer_confirmation: pending`이 없으면 내 확인은 끝난 거예요.

## 요청과 응답

| 요청 | 보내는 값 | 받는 값 |
| --- | --- | --- |
| `POST /rooms` | 없음 | 방 응답 |
| `GET /invites/{invite_code}` | 없음(로그인 전에도 가능) | `room_id`, `owner_nickname`, `member_count`, `capacity`, `is_full` |
| `POST /rooms/{room_id}/join` | `invite_code` | 방 응답 |
| `GET /rooms/{room_id}` | 없음 | 방 응답 |
| `GET /rooms/{room_id}/photo-times` | 없음 | `status`, `minutes`(KAN-143) |
| `PUT /rooms/{room_id}/photo-times` | `minutes`, `consent` | `status`, `minutes`(KAN-143) |
| `POST /rooms/{room_id}/photos` | 사진 한 장: `client_photo_id`, 축소본 파일, `captured_at`, `person_mask`(선택, KAN-45) | `photo_id`, `client_photo_id`, `person_mask` |
| `POST /rooms/{room_id}/submit` | `photo_ids`, `consent` | 방 응답(두 번째 제출 뒤에는 `job_id` 포함) |
| `GET /jobs/{job_id}` | 없음 | 작업 응답 |
| `GET /rooms/{room_id}/candidates` | 없음 | 후보 목록 |
| `PUT /rooms/{room_id}/visibility` | `items: [{candidate_id, approved}]` | 후보 목록 |
| `PUT /rooms/{room_id}/candidates/{candidate_id}/confirmation` | `decision` | 후보 하나 |
| `POST /rooms/{room_id}/analysis/retry` | 없음 | 방 응답 |
| `POST /rooms/{room_id}/reselect` | 없음 | 방 응답 |
| `GET /rooms/{room_id}/recap` | 없음 | 회고 |
| `GET /rooms/{room_id}/photos/{photo_id}/preview` | 선택 `width` | 미리보기 이미지 |
| `POST /rooms/{room_id}/leave` | 없음 | `room_id`, `closed`(KAN-48, 12/10 규칙 변경) |
| `DELETE /me/photos` | 없음 | `deleted_photos`, `rooms`(KAN-52, 내 사진만 지우고 앨범에 남음) |
| `DELETE /me` | `apple_authorization_code`(Apple 가입자만, 선택) | `deleted`, `closed_rooms`, `apple_revoke`(KAN-48) |
| `POST /me/push-tokens` | `token`, `platform` | `token`, `platform`, `registered`(KAN-48) |
| `DELETE /me/push-tokens` | `token` | `token`, `platform`, `registered: false`(KAN-48) |

방 만들기, 초대, 참여는 이미 구현된 [server/README.md](../server/README.md#방과-초대-approomspy)가 기준이에요. 아래는 그 뒤의 요청이에요.

### 방 응답

```json
{
  "id": "room-demo",
  "status": "reviewing",
  "invite_code": "K7Q2-MX9P",
  "capacity": 2,
  "viewer_id": "p-a",
  "round": 1,
  "job_id": "job-demo",
  "members": [
    {"user_id": "p-a", "nickname": "하루", "is_me": true, "submission_status": "submitted"},
    {"user_id": "p-b", "nickname": "지수", "is_me": false, "submission_status": "submitted"}
  ]
}
```

- `job_id`는 이번 회차의 분석 작업이에요. 두 번째 제출 전에는 `null`이에요.
- `round`는 다시 고르기를 할 때마다 1씩 늘어요. 프런트가 화면에 저장해 둔 값(선택한 사진 등)이 지난 회차 것인지 구분할 때 써요.

### 찍은 시각 맞추기 (KAN-143)

사진을 고르기 전에 두 사람의 찍은 시각만 맞춰, 친구도 사진을 찍던 때의 **내 시각**을 돌려줘요. 앱은 그 시각의 사진을 골라 두고, 사진은 제출할 때 올려요.

```json
PUT /rooms/{room_id}/photo-times   {"minutes": [29630520, 29630531], "consent": true}
→ {"status": "waiting", "minutes": []}        친구를 기다려요
→ {"status": "ready", "minutes": [29630520]}   맞춰 봤어요. 먼저 낼 순서예요
```

- `minutes`는 1970년부터 센 분(epoch 분)이에요. 올해 카메라로 찍은 사진의 시각만, 20,000개까지 보내요. 사진 ID, 위치, 파일 이름은 보내지 않아요.
- `status`는 `not_sent`(내가 아직 안 보냄), `waiting`, `ready`예요. 기다리는 동안은 `GET`으로 다시 물어봐요. `ready`인데 `minutes`가 비어 있으면 겹친 때가 없는 거예요.
- 두 사람 시각이 30분 안이면 겹친 것으로 봐요. 분석이 비교하는 간격과 같아요. 돌려주는 시각은 120개까지예요.
- **친구의 시각, 사진 수, 시각 차이는 응답에 없어요.** 목록을 바꿔 보내며 친구 시각을 알아내지 못하게, 바뀐 목록은 방마다 10번까지만 받아요. 그 뒤에는 200이지만 마지막에 받은 목록으로 답해요.
- 친구가 이미 제출했으면 친구가 보낸 목록 대신 **제출한 사진의 촬영 시각**과 맞춰요. 그래서 시각을 보내지 않는 1.1.0 앱의 친구와도 돼요.
- 처음 보낼 때 친구에게 푸시가 한 번 가요. 친구가 아직이면 `photo_times_waiting`, 친구가 기다리고 있었으면 `photo_times_ready`예요.
- 앨범 나가기, 올린 사진 모두 삭제, 계정 삭제에서 지우고, `recap_ready`가 되면 두 사람 것을 모두 지워요.
- 오류: `consent`가 `true`가 아니면 422 `photo_times_consent_required`, 이미 제출했으면 409 `already_submitted`, 사진을 고르는 때가 아니면 409 `invalid_room_state`, 친구가 나간 방은 409 `partner_left`예요.

### 사진 올리기와 제출

1. 분석 동의를 받은 뒤 사진마다 `POST /rooms/{room_id}/photos`(multipart)로 축소본을 올려요. `client_photo_id`는 기기 사진 ID처럼 프런트가 정한 값이에요. 같은 `client_photo_id`로 다시 올리면 새로 만들지 않고 기존 `photo_id`를 돌려줘요. 그래서 실패한 파일만 다시 올리면 돼요.
2. 모두 올리면 `POST /rooms/{room_id}/submit`에 `{"photo_ids": [...], "consent": true}`를 보내요. `consent`는 사진 분석 동의이고, 서버가 언제 동의했는지 기록해요(2026-12-04 결정). 같은 목록을 다시 보내면 기존 제출과 `job_id`를 그대로 돌려줘요. 이미 제출한 뒤 다른 목록을 보내면 409 `already_submitted`예요.
3. 두 번째 제출이 끝나면 서버가 분석 작업을 한 번만 만들어요. 두 제출이 거의 동시에 와도 작업은 하나예요.

사진 수 한도(2026-12-05 결정, KAN-42): **한 사람이 한 방에 제출은 60장, 올리기는 120장까지예요.** (처음 12/4에는 20장, 60장이었어요.) 올리기 한도가 넉넉해서 올린 뒤 다른 사진으로 바꿔 골라도 돼요. 제출에 넣지 않은 사진은 분석에 쓰지 않아요. 두 값은 서버 설정(`PHOTO_LIMIT`, `PHOTO_UPLOAD_LIMIT`)이에요.

분석 대상 기간(2026-12-05 결정, KAN-42): **한국 시각으로 2026년 1월 1일~12월 31일에 찍은 사진만 분석해요.** 기간 밖 사진과 촬영 시각이 없는 사진도 올리고 제출할 수는 있지만 후보에 들어가지 않아요. 서버 설정은 `TARGET_YEAR`(기본 2026)이고, 앱도 같은 해 사진만 보여 줘요.

사진 크기: 서버는 받은 사진의 긴 변을 1280px까지 줄여 저장해요(`PHOTO_MAX_EDGE`, KAN-42). 잇기 모델 입력과 같은 크기예요. 앱은 계속 축소본(5MB 이하)을 보내면 돼요.

사람 마스크(2026-12-07, KAN-45): **사진과 함께 `person_mask` 파일을 보내면, 분석할 때 사람 부분을 빼고 배경끼리만 비교해요.** 잇기 모델 v1의 기준값이 사람을 뺀 점수로 맞춰져 있어서, 마스크가 있어야 모델이 검증된 방식대로 동작해요. 예를 들어 같은 친구가 크게 나온 두 사진은 장소가 달라도 사람 부분이 닮아 점수가 오를 수 있는데, 마스크가 있으면 이걸 막아요. 보내지 않아도 올리기와 분석은 그대로 돼요.

- 형식: 흑백 PNG, **사람은 흰색, 배경은 검은색**이에요. 회색은 절반(127)을 넘으면 사람으로 봐요. 아이폰은 Vision 사람 분할 결과를 그대로 저장하면 돼요(KAN-46).
- 방향과 비율: **화면에 보이는(세운) 사진과 같은 방향, 같은 가로세로 비율**이어야 해요. 크기는 사진보다 작아도 돼요(예: 4032x3024 사진에 512x384 마스크). 비율이 2% 넘게 다르면 받지 않아요(예: 가로 사진에 세로 마스크).
- 크기: 1MB까지(`PERSON_MASK_MAX_BYTES`). 서버는 긴 변 1280px, 1비트 PNG로 줄여 사진 옆(`{사진 ID}.mask.png`, 비공개 버킷)에 저장하고, 방을 나가거나 계정을 지우면 사진과 같이 지워요.
- 응답의 `person_mask`는 마스크를 저장했는지(`true`/`false`)예요. 같은 `client_photo_id`로 다시 올리면 처음 올릴 때 결과를 그대로 돌려줘요. 처음에 마스크 없이 올렸다면 다시 보내도 `false`예요.
- 마스크에 문제가 있으면 **사진도 저장하지 않아요.** 앱은 마스크를 빼고 다시 올리거나 고친 마스크로 다시 올리면 돼요.

| 오류 | 응답 |
| --- | --- |
| 방 참여자가 아님 | 403 `not_room_member` |
| 내 사진이 아니거나 이 방 사진이 아닌 `photo_id` | 422 `invalid_photo` |
| 사진 0장, 또는 한도 초과(제출 60장, 올리기 120장) | 422 `photo_count_out_of_range` |
| 같은 `photo_id`가 두 번 들어 있음 | 422 `invalid_photo` |
| 분석 동의(`consent: true`)가 없음 | 422 `analysis_consent_required` |
| 사진이 아닌 파일(JPEG, PNG, WebP, HEIC만 받음) | 422 `unsupported_image` |
| 사진 한 장이 너무 큼(기본 5MB) | 413 `photo_too_large` |
| 사람 마스크가 PNG가 아니거나 읽을 수 없음 | 422 `invalid_person_mask` |
| 사람 마스크와 사진의 가로세로 비율이 다름 | 422 `person_mask_ratio_mismatch` |
| 사람 마스크가 너무 큼(1MB, 또는 4000만 화소 넘음) | 413 `person_mask_too_large` |
| 이미 제출한 뒤 다른 목록 제출, 제출한 뒤 사진 올리기 | 409 `already_submitted` |
| 지금 상태에서 할 수 없는 요청(예: 분석 중 제출) | 409 `invalid_room_state` |
| 서버 사진 저장소 설정이 없거나 연결 실패 | 503 `storage_not_configured`, `storage_unavailable` |

### 작업 응답 `GET /jobs/{job_id}`

```json
{"job_id": "job-demo", "kind": "linking", "status": "processing", "progress": {"done": 12, "total": 40}, "error": null}
```

- `status`: `queued`, `processing`, `succeeded`, `failed`.
- `progress`는 없을 수도 있어요(`null`). 있으면 진행 막대에 써요.
- 실패하면 `error: {"code": "...", "retryable": true}`. `retryable`이 `false`이면 다시 시도 대신 다시 고르기를 보여 줘요.
- **분석이 시작된 뒤 10분(서버 설정 `ANALYSIS_TIMEOUT_SECONDS`) 넘게 끝나지 않거나, 시작도 못 하고 1시간(`ANALYSIS_QUEUE_TIMEOUT_SECONDS`) 넘게 기다리면 서버가 작업을 `failed`(`error.code: "analysis_timeout"`, `retryable: true`)로, 방을 `analysis_failed`로 바꿔요(KAN-41, KAN-43).** 분석 워커가 도중에 꺼져도 방이 "분석 중"에 멈추지 않게 하려는 거예요. 줄이 길 때는 작업이 `queued`로 오래 남을 수 있지만 그 시간은 10분에 들어가지 않아요. 방이나 작업을 조회할 때, 다시 시도나 다시 고르기를 누를 때 확인하니 앱은 하던 대로 조회하면 돼요.
- 같은 경로를 캡처 분석 작업(`kind: "shots"`)도 함께 써요.
- 없는 작업은 404 `job_not_found`, 작업이 속한 방의 참여자가 아니면 403 `not_room_member`예요.

### 후보 목록 `GET /rooms/{room_id}/candidates`

```json
{
  "room_id": "room-demo",
  "round": 1,
  "items": [
    {
      "candidate_id": "cand-1",
      "candidate_status": "awaiting_visibility",
      "event_date": "2026-12-14",
      "match": {"kind": "same_scene", "time_gap_minutes": 1},
      "viewer_owned_photos": [
        {"photo_id": "photo-a-03", "captured_at": "2026-12-14T10:20:00+09:00", "preview_url": "/rooms/room-demo/photos/photo-a-03/preview"}
      ],
      "photos": [],
      "viewer_visibility": "pending",
      "partner_visibility": "approved",
      "viewer_confirmation": "pending",
      "partner_confirmation": "pending",
      "exclusion_reason": null
    }
  ]
}
```

- **공개 전에는 친구 사진이 없어요.** `viewer_owned_photos`에는 내 사진만 들어가고 `photos`는 빈 목록이에요. 친구의 사진 ID, 미리보기 경로, 촬영 시각은 응답에 넣지 않아요.
- 두 사람이 모두 `approved`가 되면 `photos`에 두 사람의 사진이 `user_id`와 함께 들어가요. 미리보기 이미지 접근도 같은 기준으로 확인해요.
- `partner_visibility`는 `approved`와 `pending`만 와요. 친구가 공개를 거절하거나 거둔 후보는 내 목록에 아예 들어오지 않아요.
- `match`는 화면 문구용 보조 정보예요. `kind`는 서버가 늘릴 수 있는 값이라 프런트는 아는 값만 문구로 바꾸고, 모르는 값이면 문구를 생략해요. 첫 값은 `same_scene`(같은 장면), `photo_of_each_other`(서로 찍어 준 사진), `together_in_photo`(함께 나온 사진)이에요. 지금 분석이 구분하지 못하면 `match`는 `null`이에요.
- 후보는 `event_date`가 최근인 것부터 와요.
- **후보는 한 회차에 최대 24개예요(2026-12-05 결정, KAN-42).** 한 해가 고루 나오도록 달마다 가장 좋은 후보 1개 → 달마다 두 번째 후보 1개 → 남는 자리는 달과 상관없이 좋은 순서로 골라요. 화면은 후보가 1개부터 24개까지 올 수 있다고 보고 만들어요.

### 공개 승인 `PUT /rooms/{room_id}/visibility`

```json
{"items": [{"candidate_id": "cand-1", "approved": true}, {"candidate_id": "cand-2", "approved": false}]}
```

- 공개 승인 화면에서 한 번에 저장해요. 목록에 없는 후보는 바꾸지 않아요.
- 후보마다 내 사진이 들어간 공개 여부예요. 같은 사진이 다른 후보에도 들어 있어도 후보별로 따로 정해요.
- "공개한 사진 관리"에서 승인을 거둘 수도 있어요(`approved: false`). 확인이 끝난 `confirmed` 후보도 거둘 수 있어요(2026-12-02 결정). 거두면 그 후보는 친구의 후보 목록과 두 사람의 회고에서 빠지고, 미리보기 접근도 바로 막혀요. 회고에 남은 순간이 없으면 방은 `no_candidates`가 돼요.
- 다시 공개하면 후보는 공개 승인 전 단계부터 이어져요. 두 사람이 이미 `same_moment`로 답했던 후보면 답은 그대로라 바로 `confirmed`로 돌아가요.
- 응답은 갱신된 후보 목록 전체예요.
- 분석이 끝나기 전(`awaiting_submission`, `analyzing`, `analysis_failed`)에는 409 `invalid_room_state`, 목록의 후보가 없거나 나에게 보이지 않으면 404 `candidate_not_found`, 같은 후보에 서로 다른 값이 있으면 422 `validation_error`예요.

### 같은 순간 확인 `PUT /rooms/{room_id}/candidates/{candidate_id}/confirmation`

```json
{"decision": "same_moment"}
```

- `decision`: `same_moment`, `different_moment`.
- 후보가 `awaiting_confirmation`일 때만 받아요. 다른 상태면 409 `invalid_candidate_state`. 다만 내가 `different_moment`로 답해 `excluded`가 된 후보는 친구가 답하기 전까지 내 답을 바꿀 수 있어요.
- 내 답은 바꿀 수 있어요. 친구가 답하기 전까지는 마지막 값이 기준이고, 두 사람의 답이 모두 정해진 뒤에는 409 `confirmation_closed`. 같은 답을 다시 보내면 그대로 200이에요.
- 없는 후보나 친구가 공개를 거둬 나에게 보이지 않는 후보는 404 `candidate_not_found`예요.
- 한 사람이라도 `different_moment`이면 그 후보는 `excluded`(`different_moment`)예요.
- 모든 후보가 `confirmed` 또는 `excluded`가 되면 방 상태가 바뀌어요. `confirmed`가 1개 이상이면 `recap_ready`, 없으면 `no_candidates`.

### 다시 시도와 다시 고르기

- `POST /rooms/{room_id}/analysis/retry`: `analysis_failed`에서만 받아요. 같은 사진으로 새 작업을 만들고 방은 `analyzing`이 돼요. 새 `job_id`가 방 응답에 들어가요. 이미 `analyzing`이면 돌고 있는 작업을 그대로 돌려주고, 다른 상태는 409 `invalid_room_state`예요(KAN-41).
- `POST /rooms/{room_id}/reselect`: 누른 사람만 다시 골라요(2026-12-02 결정). `no_candidates`, `analysis_failed`, 그리고 분석 전 `awaiting_submission`에서 내가 이미 제출한 경우에 받아요.
  - 누른 사람의 `submission_status`만 `pending`으로 돌아가고, 친구의 제출(사진 목록)은 그대로 남아요. 방은 `awaiting_submission`이 되고 `round`가 1 늘어요.
  - 친구 화면은 "친구 제출 대기"와 같아요(내 상태 `submitted`, 친구 `pending`).
  - 다시 고른 사람이 제출하면 새 사진과 친구의 기존 사진으로 새 분석 작업을 만들어요. 지난 회차의 후보와 답은 쓰지 않아요.
  - 이미 다시 고르는 중(방 `awaiting_submission`, 내 상태 `pending`)에 또 보내면 `round`를 올리지 않고 방 응답을 그대로 돌려줘요. 받지 않는 상태는 409 `invalid_room_state`예요(KAN-41).

### 회고 `GET /rooms/{room_id}/recap`

```json
{
  "room_id": "room-demo",
  "round": 1,
  "items": [
    {
      "candidate_id": "cand-1",
      "event_date": "2026-12-14",
      "match": {"kind": "same_scene", "time_gap_minutes": 1},
      "photos": [
        {"user_id": "p-a", "photo_id": "photo-a-03", "captured_at": "2026-12-14T10:20:00+09:00", "preview_url": "/rooms/room-demo/photos/photo-a-03/preview"},
        {"user_id": "p-b", "photo_id": "photo-b-07", "captured_at": "2026-12-14T10:21:00+09:00", "preview_url": "/rooms/room-demo/photos/photo-b-07/preview"}
      ]
    }
  ]
}
```

`recap_ready`가 아니면 409 `recap_not_ready`예요. `items`는 `confirmed` 후보만 담아요.

### 미리보기 `GET /rooms/{room_id}/photos/{photo_id}/preview`

- 이미지 파일 자체를 돌려줘요(`Content-Type`은 올린 형식). 내 사진이거나, 두 사람이 모두 공개한 이번 회차 후보의 사진만 받을 수 있어요. 나머지는 사진이 있는지 알 수 없게 404 `photo_not_found`예요.
- `width`(64~1024)를 붙이면 긴 변을 그 크기로 줄여 보내요(KAN-144). 앱은 홈 표지에 240, 앨범과 회고 카드에 480을 쓰고, 후보 확인과 저장, 공유에는 붙이지 않아요. 볼 수 있는 사람은 `width`가 없을 때와 같아요.
- 서버는 사진을 받을 때 EXIF, XMP 같은 숨은 정보(GPS 위치 포함)를 지우고 저장해서, 친구에게 나가는 파일에는 위치가 없어요(KAN-41).
- `Cache-Control: private, no-store`라서 공개를 거두면 바로 볼 수 없어요. 앱은 로그인 토큰을 붙여 불러야 해요.

### 방 나가기와 계정 삭제 (KAN-48)

**나간 사람의 사진(Storage 파일 포함), 제출, 답만 지우고 앨범(방)은 남은 사람에게 그대로 남아요**(2026-12-10 대흠 결정. 12/5의 "한 명이 나가면 방 전체 삭제"를 바꿨어요). 남은 사람도 나갈 수 있고, 마지막 사람이 나가면 방이 통째로 지워져요. 되돌릴 수 없어서 앱은 누르기 전에 확인 창을 보여 줘요.

- `POST /rooms/{room_id}/leave` → 200 `{"room_id": "...", "closed": false}`. `closed`는 마지막 사람이 나가 방이 지워졌을 때만 `true`예요. 방 밖의 사람(이미 나간 사람 포함)은 403 `not_room_member`, 없는 방은 404 `room_not_found`.
- 남은 사람에게 `friend_left` 푸시를 보내요(아래 표).
- **분석 전(첫 회차에서 사진 고르는 중)** 에 나갔으면 자리만 비어요. 같은 초대 코드로 다른 친구가 들어올 수 있어요.
- **분석이 시작된 뒤** 나갔으면, 두 사람이 모두 「맞아요」한 회고 카드만 남기고(남은 사람 사진만, `photos`에 내 사진만 있음) 끝나지 않은 후보와 분석 작업은 지워요. 방 상태는 `recap_ready`(남은 카드 있음) 또는 `no_candidates`이고, 방 응답의 **`partner_left`가 `true`** 예요. 이 방은 보기만 할 수 있어요. 사진 올리기, 제출, 공개·확인 답, 다시 분석, 다시 고르기는 409 `partner_left`이고, 새 사람도 들어올 수 없어요(409 `room_full`).
- 방장이 나가면 남은 사람이 방장이 돼요(초대 미리보기의 `owner_nickname`).
- 410 `room_closed`는 12/10 전에 닫힌 방에만 남아 있어요. 앱은 404와 같이 "이 방은 더 이상 볼 수 없어요"로 보고 목록에서 빼요.

- `DELETE /me/photos` → 200 `{"deleted_photos": 12, "rooms": 2}`. 내 정보 「올린 사진 모두 삭제」예요(KAN-52, 12/10 대흠 결정). **내가 모든 앨범에 올린 사진(Storage 포함), 제출, 분석 동의만 지우고 나는 앨범에 그대로 남아요.** 친구 사진과 제출은 그대로이고, 친구에게 푸시는 안 가요. 캡처(저장만 했던 올해)는 지우지 않아요.
  - 두 사람이 모두 「맞아요」한 이번 회차 회고 카드는 친구 사진만으로 남고 방은 `recap_ready`예요.
  - 남는 카드가 없으면 끝나지 않은 후보와 분석 작업을 지우고 방이 `awaiting_submission`(사진 고르기)으로 돌아가요. 분석이 시작된 뒤였으면 `round`가 1 늘어요(다시 고르기와 같아요). 친구의 기존 제출로 다시 분석할 수 있어요.
  - 친구가 이미 나간 방(`partner_left: true`)은 보기만 할 수 있어서 `no_candidates`가 돼요.
  - 파일을 못 지우면 503 `storage_unavailable`이고 아무것도 안 지워져요. 다시 부르면 지울 게 없어 `{"deleted_photos": 0, "rooms": 0}`이에요.

- `DELETE /me` → 200 `{"deleted": true, "closed_rooms": 1, "apple_revoke": "revoked"}`. 내가 들어간 방마다 위처럼 나가고(`closed_rooms`는 나간 방 수), 닉네임, 약관 동의 기록, 푸시 토큰, Supabase 로그인 계정을 지워요. 친구에게는 `friend_left` 푸시가 가요.
- Apple로 가입한 사람은 앱이 삭제 직전에 Apple 로그인을 한 번 더 해서 받은 `authorizationCode`를 `{"apple_authorization_code": "..."}`로 보내요. 서버가 Apple 로그인 연결을 끊어요(애플 심사 기준). `apple_revoke`는 `revoked`, `not_apple_user`, `no_code`, `not_configured`, `failed` 중 하나이고, Apple이 실패해도 계정은 지워져요.
- 사진 파일을 지우지 못하면 503 `storage_unavailable`이고 아무것도 지워지지 않아요. 로그인 계정만 못 지우면 503 `account_delete_failed`이고, 다시 부르면 남은 단계만 해요. 앱은 둘 다 "잠시 후 다시 시도"를 보여 줘요.
- 계정 삭제가 성공하면 앱은 로그아웃(`supabase.auth.signOut()`)하고 휴대폰에 기억한 방 목록도 지워요.

### 푸시 알림 (KAN-48)

앱은 알림 권한을 받은 뒤 `Notifications.getExpoPushTokenAsync({projectId})`로 받은 토큰(`ExponentPushToken[...]`)을 `POST /me/push-tokens`로 보내요. 로그인할 때마다 보내도 괜찮아요. 로그아웃이나 알림 끄기 때는 `DELETE /me/push-tokens`. Expo 토큰 모양이 아니면 422 `invalid_push_token`이에요.

알림의 `data`는 `{"type": "...", "room_id": "..."}`이에요. 앱은 알림을 누르면 `room_id` 방을 `GET /rooms/{id}`로 다시 불러 화면을 정해요.

| `type` | 보내는 때 | 받는 사람 |
| --- | --- | --- |
| `friend_submitted` | 친구가 사진을 제출함 | 방의 다른 사람 |
| `photo_times_waiting` | 친구가 먼저 찍은 시각을 보내고 기다려요(KAN-143) | 방의 다른 사람 |
| `photo_times_ready` | 두 사람 시각을 맞춰 봤어요(KAN-143) | 먼저 보내고 기다리던 사람 |
| `analysis_finished` | 분석이 끝남(후보 있음, 없음, 실패 모두. 분석이 시간 제한을 넘겨 실패로 바뀐 때도) | 방의 모든 사람 |
| `friend_reviewed` | 친구가 공개 여부와 같은 순간 확인을 모두 마침 | 방의 다른 사람 |
| `recap_ready` | 마지막 답으로 회고 카드가 준비됨 | 방의 다른 사람(마지막으로 답한 사람 말고) |
| `friend_left` | 친구가 앨범을 나가거나 계정을 지움(12/10 결정) | 남은 사람 |

## 가상 응답

[가상 응답](../data/schema/linking-api-examples.json)의 각 항목이 화면 한 상태를 재현해요. 모든 응답은 `p-a`(하루) 기준이에요. 친구 대기, 사진 선택, 분석 중, 공개 승인, 내가 공개를 거절한 후보(`declined_by_viewer`, 같은 순간 친구 목록은 비어 있음), 같은 순간 확인, 회고, 후보 없음, 분석 실패, 다시 고르기 뒤(`after_reselect`)가 있어요.

## 정하지 않은 것

- 원본과 축소본 보관 기간, 삭제 시점(제안: 회고 확정 뒤에도 축소본은 방이 있는 동안만, 원본은 서버에 올리지 않음). 방을 나가거나 계정을 지우면 바로 지워지는 것은 정했어요(KAN-48).
- `match.kind`를 분석이 실제로 구분할 수 있는지(못 하면 `null`로 두고 화면 문구를 하나로).
