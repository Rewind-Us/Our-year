# 캡처 API 계약 (저장만 했던 올해, 내년 버킷리스트)

공통 규칙(인증, 오류 모양, 시각, 모르는 값 다루기, 같은 요청 다시 보내기)은 [잇기 API 계약](linking-api.md#공통-규칙)과 같아요. 예시는 [가상 응답](../data/schema/shots-api-examples.json)에 있어요.

한 해 동안 찍은 스크린샷을 올리면 서버가 글자를 읽고(OCR) 관심사 분류로 나눠요. 사용자는 캡처마다 내년에 해 볼지 정하고, 친구와 버킷리스트를 맞춰요.

## 분류 목록을 바꿔도 깨지지 않게

분류 목록과 분류 방식은 아직 정하지 않았어요(2026-12-02).

분류는 고정 목록으로 가지만(비용 절감, 사용자 방향 12/02) 목록 자체는 아직 미정이라, 아래 규칙으로 목록이 바뀌어도 계약은 그대로 써요.

1. **목록은 서버만 알아요.** 프런트는 분류 키, 이름, 순서, 아이콘을 코드에 적지 않고 `GET /shots/categories`로 받아 그려요. PR #24의 `CATEGORIES` 상수는 이 응답으로 바꿔요.
2. **`category_version`으로 바뀜을 알려요.** 목록을 바꾸면 서버가 버전을 올려요. 캡처 응답과 요약 응답에도 버전이 들어 있어서, 프런트가 가진 목록과 버전이 다르면 목록을 다시 받아요.
3. **키는 한 번 쓰면 다른 뜻으로 다시 쓰지 않아요.** 분류를 없애거나 합치면 그 키는 `retired`에 남기고 `merged_into`로 어디로 갔는지 알려요. 프런트에 저장된 옛 키(버킷 항목 등)는 이 표로 바꿔 보여 줘요.
4. **`other`는 항상 있어요.** 어느 분류와도 충분히 닮지 않은 캡처는 `other`예요. 프런트가 모르는 키를 받으면 `other`처럼 보여 줘요.
5. **다시 분류는 서버가 해요.** 버전이 바뀌면 서버가 저장된 캡처를 새 목록으로 다시 나눠요(설명문 임베딩 유사도라 OCR을 다시 하지 않아 가벼워요). 다시 나누는 동안에는 캡처마다 이전 결과가 보이고, 끝난 캡처부터 새 `category_version`이 붙어요.
6. **사용자 결정은 분류와 따로 저장해요.** "내년에 해 볼래요", 버킷 항목, 친구 제안은 캡처 ID에 붙어 있어서 분류가 바뀌어도 그대로예요.

### `GET /shots/categories`

```json
{
  "category_version": 3,
  "items": [
    {"category_id": "food", "label": "음식", "icon_key": "food", "order": 1},
    {"category_id": "travel", "label": "여행", "icon_key": "travel", "order": 2},
    {"category_id": "other", "label": "기타", "icon_key": "other", "order": 99}
  ],
  "retired": [
    {"category_id": "cafe", "merged_into": "food", "retired_in_version": 2}
  ]
}
```

- `icon_key`는 아이콘 이름이에요. 프런트는 아는 이름만 아이콘으로 그리고, 모르면 기본 아이콘을 써요. 이모지나 이미지 주소는 보내지 않아요.
- `ETag`를 보내요. 프런트는 `If-None-Match`로 물어서 바뀌지 않았으면 304를 받아요.
- 분류 설명문(임베딩 기준 문장)과 유사도 기준값은 서버 내부 값이라 응답에 넣지 않아요.

## 최근 캡처부터 먼저 보여 주기

1년치 캡처(약 2,000장)를 모두 읽는 데 서버 한 대 기준 약 10분이 걸려요(2026-12-02 측정, 맥미니 M4, 장당 0.31초). 다 끝날 때까지 기다리게 하지 않고, 최근 캡처를 먼저 처리해서 첫 결과를 30초 안에 보여 줘요. 나머지는 뒤에서 이어서 처리해요.

1. **앱은 최근 캡처부터 올려요.** 사진첩 스크린샷을 `captured_at` 최신순으로 정렬해 첫 배치는 최근 100장, 그다음부터는 200장씩 나눠 `POST /shots/batches`로 보내요.
2. **서버는 배치 안에서도 최신순으로 처리해요.** 처리가 끝난 캡처부터 `GET /shots`와 `GET /shots/summary`에 바로 나타나요. 아직 처리하지 않은 캡처는 목록에 없고 `pending`으로만 세요.
3. **앱은 결과가 1장이라도 생기면 화면을 보여 줘요.** `pending`이 0보다 크면 "최근 ○월까지 봤어요, 나머지는 분석 중이에요"를 띄우고 요약을 5초마다 다시 받아요. 0이 되면 멈춰요. 분류 묶음과 개수는 받을 때마다 늘어나요.
4. **여러 사람이 동시에 올려도 각자의 첫 화면이 먼저예요.** 서버는 사람마다 줄을 따로 두고 50장씩 돌아가며 처리해요. 아직 결과가 하나도 없는 사람의 첫 배치는 다른 사람의 남은 배치보다 먼저 처리해요. 한 사람의 1년치가 서버를 독차지하지 않아요.

| 상황(서버 한 대, 장당 0.31초) | 첫 화면까지 | 1년치 전체 |
| --- | --- | --- |
| 혼자 올릴 때 | 약 30초 | 약 10분 |
| 5명이 동시에 올릴 때 | 약 30초~2분 30초 | 약 50분 |

동시에 올리는 사람이 늘면 전체 완료 시간은 사람 수에 비례해 늘어요. 첫 화면 시간을 지키기 어려워지면 서버를 늘려요(작업 순서 규칙은 그대로).

## 요청과 응답

| 요청 | 보내는 값 | 받는 값 |
| --- | --- | --- |
| `GET /shots/categories` | 없음 | 분류 목록 |
| `POST /shots/batches` | 캡처 여러 장: `client_shot_id`, 축소본(긴 변 960px), `captured_at` | `batch_id`, `job_id`, 장별 접수 결과 |
| `GET /jobs/{job_id}` | 없음 | 작업 응답(`kind: "shots"`, 잇기와 같은 모양) |
| `GET /shots/summary` | 없음 | 전체 수, 분류별 수 |
| `GET /shots` | `category`, `decision`, `cursor`, `limit` | 캡처 목록 |
| `GET /shots/{shot_id}` | 없음 | 캡처 하나 |
| `PATCH /shots/{shot_id}` | `decision` | 캡처 하나 |
| `GET /bucket` | 없음 | 내 버킷리스트 |
| `POST /bucket/items` | `title`, `shot_ids`(선택) | 버킷 항목 |
| `PATCH /bucket/items/{item_id}` | `done`, `title` | 버킷 항목 |
| `DELETE /bucket/items/{item_id}` | 없음 | 204 |
| `GET /bucket/friends` | 없음 | 친구별 요약 |
| `POST /bucket/proposals` | `friend_id`, `item_ids`, `message` | 제안 |
| `POST /bucket/proposals/{proposal_id}/response` | `response` | 제안 |
| `GET /bucket/shared/{friend_id}` | 없음 | 우리 버킷리스트 |
| `PATCH /bucket/shared/{friend_id}/items/{shared_item_id}` | `done` | 우리 버킷 항목 하나 |

### 캡처 올리기 `POST /shots/batches`

- multipart로 여러 장을 한 번에 보내요. 한 요청의 장 수 한도는 서버가 정하고 넘으면 413 `batch_too_large`. 1년치는 여러 배치로 나눠 보내요.
- `client_shot_id`는 기기 사진 ID예요. 같은 값으로 다시 올리면 새로 만들지 않고 기존 `shot_id`를 돌려줘요(`status: "duplicate"`). 실패한 장만 다시 보내면 돼요.
- 서버는 OCR 글자가 거의 같은 캡처(같은 화면을 여러 번 찍은 것)를 하나로 합치고 `saved_count`를 늘려요.
- 분석 동의(`/me` 동의 항목)가 없으면 403 `consent_required`.

```json
{
  "batch_id": "batch-1",
  "job_id": "job-shots-1",
  "items": [
    {"client_shot_id": "A1B2", "shot_id": "shot-1", "status": "accepted"},
    {"client_shot_id": "C3D4", "shot_id": "shot-2", "status": "duplicate"},
    {"client_shot_id": "E5F6", "shot_id": null, "status": "rejected", "error": {"code": "unreadable_image"}}
  ]
}
```

### 요약 `GET /shots/summary`

```json
{
  "category_version": 3,
  "total": 702,
  "analyzed": 690,
  "pending": 12,
  "analyzed_through": "2026-02-03T10:21:00+09:00",
  "categories": [
    {"category_id": "food", "count": 120},
    {"category_id": "other", "count": 210}
  ]
}
```

- `analyzed`, `pending`은 장 수예요. `analyzed_through`는 지금까지 처리한 캡처 중 가장 오래된 `captured_at`이에요. 최신순으로 처리하므로 "이 날짜 이후는 다 봤어요"라는 뜻이고, 처리한 것이 없으면 `null`이에요.
- `categories`에는 캡처가 1장 이상인 분류만, 많은 순서로 와요. 이름과 아이콘은 분류 목록에서 찾아요.
- 분류 목록에 없는 `category_id`가 오면(목록을 다시 받기 전) `other`로 보여 줘요.

### 캡처 목록 `GET /shots?category=food&cursor=...&limit=30`

```json
{
  "category_version": 3,
  "items": [
    {
      "shot_id": "shot-1",
      "category_id": "food",
      "category_version": 3,
      "title": "성수동 빵집",
      "source_app": {"app_id": "naver_map", "label": "네이버 지도"},
      "fields": {"place": "어니언 성수", "kind": "베이커리", "address": "서울 성동구"},
      "saved_at": "2026-04-12T21:03:00+09:00",
      "saved_count": 4,
      "decision": null,
      "friend_also_saved": [{"friend_id": "p-b", "nickname": "지수"}],
      "preview_url": "/shots/shot-1/preview"
    }
  ],
  "next_cursor": "eyJ..."
}
```

- `category`를 빼면 전체, `decision=none`이면 아직 정하지 않은 것만이에요.
- `title`은 서버가 OCR 결과에서 고른 한 줄이에요.
- `fields`는 앱마다 다른 열린 객체예요. 지도 카드는 `place`, `kind`, `address`(주소가 없으면 지역)만 보내요. 프런트는 아는 키만 보여 주고 나머지는 무시해요. 키가 늘어도 계약 변경이 아니에요.
- `source_app.app_id`도 늘어날 수 있는 값이에요. 모르면 `label`만 보여 줘요. 판별하지 못하면 `source_app`이 `null`이에요.
- `friend_also_saved`는 친구가 같은 분류 안에서 비슷한 것을 저장했을 때만 들어가요. 따로 동의는 받지 않아요(2026-12-02 결정). 친구의 캡처 내용은 보내지 않고 친구가 누구인지만 보내요.
- `preview_url`은 축소본을 보관할 때만 있어요. 분석 뒤 이미지를 지우기로 하면 `null`이고 화면은 글자 카드로 보여 줘요.

### 결정 `PATCH /shots/{shot_id}`

```json
{"decision": "next_year"}
```

- `decision`: `next_year`(내년에 해 볼래요), `done`(이미 했어요), `past`(지난 관심), `null`(되돌리기).
- `next_year`로 바꾸면 서버가 버킷 항목을 만들고 응답에 `bucket_item_id`를 넣어요. 다른 값으로 바꾸면 그 캡처에서 만든 버킷 항목을 지워요(친구와 이미 같이 하기로 한 항목이면 지우지 않고 남겨요).

### 내 버킷리스트 `GET /bucket`

```json
{
  "items": [
    {
      "item_id": "b-1",
      "title": "성수동 빵집 투어",
      "category_id": "food",
      "shot_ids": ["shot-1"],
      "saved_count": 4,
      "first_saved_at": "2026-04-12T21:03:00+09:00",
      "done": false,
      "created_at": "2026-12-02T20:00:00+09:00"
    }
  ]
}
```

- 캡처 없이 직접 적은 항목은 `shot_ids`가 빈 목록이고 `category_id`가 `null`이에요.
- `category_id`는 캡처의 현재 분류를 따라가요. 분류가 바뀌면 같이 바뀌어요.
- "문화생활, 5월에 2번 저장" 같은 한 줄 설명은 프런트가 `category_id`, `first_saved_at`, `saved_count`로 만들어요. 서버는 문장을 보내지 않아요.

### 친구별 요약 `GET /bucket/friends`

```json
{
  "items": [
    {
      "friend_id": "p-b",
      "nickname": "지수",
      "agreed_count": 3,
      "waiting_count": 1,
      "incoming_proposal_count": 0,
      "both_saved_count": 2,
      "last_activity": "friend_responded"
    }
  ]
}
```

- 친구는 잇기 방을 같이 만든 사람이에요(첫 베타 기준, 정하지 않은 것 참고).
- `last_activity`: `friend_responded`, `friend_proposed`, `i_proposed`, `null`. 늘어날 수 있는 값이라 모르면 숫자만 보여 줘요.
- "3개 같이 하기로, 지수가 답했어요" 같은 문장은 프런트가 만들어요.

### 같이 하자고 보내기 `POST /bucket/proposals`

```json
{"friend_id": "p-b", "item_ids": ["b-1", "b-2"], "message": "내년에 같이 가자!"}
```

- 내 버킷 항목만 보낼 수 있어요. 친구가 아니면 403 `not_a_friend`.
- 이미 기다리는 중인 같은 항목은 새로 만들지 않아요.

응답과 목록에 쓰는 제안 모양:

```json
{
  "proposal_id": "pr-1",
  "from_user_id": "p-a",
  "to_user_id": "p-b",
  "items": [{"item_id": "b-1", "title": "성수동 빵집 투어"}],
  "message": "내년에 같이 가자!",
  "status": "pending",
  "created_at": "2026-12-02T20:10:00+09:00"
}
```

- `status`: `pending`, `accepted`, `later`.

### 제안에 답하기 `POST /bucket/proposals/{proposal_id}/response`

```json
{"response": "accept"}
```

- `response`: `accept`, `later`. 받은 사람만 답할 수 있어요.
- `accept`이면 제안 항목이 두 사람의 우리 버킷리스트에 들어가요. `later`는 언제든 다시 `accept`로 바꿀 수 있어요.

### 우리 버킷리스트 `GET /bucket/shared/{friend_id}`

```json
{
  "friend_id": "p-b",
  "items": [
    {"shared_item_id": "sh-1", "title": "재즈 페스티벌 가기", "reason": "both_saved", "category_id": "culture", "done_by_me": false, "done_by_friend": true}
  ],
  "waiting": [{"proposal_id": "pr-2", "direction": "outgoing", "titles": ["클라이밍 원데이 클래스"]}],
  "incoming": [{"proposal_id": "pr-3", "titles": ["한강 러닝 같이 하기"], "message": "봄 되면 한강에서 같이 뛰자!"}]
}
```

- `reason`: `both_saved`(둘 다 저장만 해 뒀던 것), `proposed`(한 사람이 제안). 늘어날 수 있는 값이에요.
- "했어요" 표시는 `PATCH /bucket/shared/{friend_id}/items/{shared_item_id}` `{"done": true}`로 내 쪽만 바꿔요.

## 오류

| 상황 | 응답 |
| --- | --- |
| 분석 동의 없음 | 403 `consent_required` |
| 내 캡처나 항목이 아님 | 404 `shot_not_found`, `bucket_item_not_found`(남의 것이 있는지 드러내지 않게 404) |
| 친구가 아님 | 403 `not_a_friend` |
| 모르는 `decision`, `response` 값 | 422 `invalid_value` |
| 한 요청에 너무 많은 장 | 413 `batch_too_large` |

## PR #24 예시 흐름과 맞추기

| `shotsMock.js` | 이 계약 |
| --- | --- |
| `CATEGORIES` 상수(5개, 이모지 아이콘) | `GET /shots/categories` 응답, `icon_key` |
| `cat` | `category_id` |
| `month`, `times` | `saved_at`, `saved_count`(달 표시는 프런트가 계산) |
| `linked` 문장 | 이번 계약에서 뺌(잇기 앨범과 잇기는 다음 단계) |
| 결정 `bucket`, `done`, `pass` | `next_year`, `done`, `past` |
| `FRIENDS[].status` 문장 | `GET /bucket/friends`의 숫자와 `last_activity`로 프런트가 만듦 |
| `agreed[].meta` 문장 | `reason` 코드 |
| 친구를 이름으로 찾기 | `friend_id` |

## 정하지 않은 것

- **분류 목록**: PR #24는 5개(음식, 여행, 공부, 문화생활, 취미), 실험 주제는 10개(맛집과 카페, 여행, 문화, 책, 패션, 잡화, 채용, 개발과 AI, 스포츠, 기타). 어느 쪽이든 이 계약은 그대로예요.
- **분류 방식**: 제안은 분류 설명문 임베딩과의 유사도(LLM 없음), 기준 미만이면 `other`. 임베딩 모델은 "분류 정확도" 기준으로 다시 비교해야 해요(KURE-v1은 정확하지만 2.3GB).
- **이미지 보관**: 분석 뒤 축소본 삭제를 권해요. 지우면 `preview_url`은 `null`이에요.
- **친구 범위**: 잇기 방을 같이 만든 사람만 친구로 볼지, 따로 친구 맺기를 둘지.
- **1년치 올리기**: 배치 한 번의 장 수, 업로드를 앱이 백그라운드로 이어서 할 수 있는지(웹 배포라 탭을 닫으면 멈춤).
