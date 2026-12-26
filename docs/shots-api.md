# 캡처 API 계약 (저장만 했던 올해, 내년 버킷리스트)

공통 규칙(인증, 오류 모양, 시각, 모르는 값 다루기, 같은 요청 다시 보내기)은 [잇기 API 계약](linking-api.md#공통-규칙)과 같아요. 예시는 [가상 응답](../data/schema/shots-api-examples.json)에 있어요.

한 해 동안 찍은 스크린샷의 글자를 아이폰이 읽어서 올리면 서버가 관심사 분류로 나눠요(KAN-128). 글자 읽기 모듈이 없는 옛 앱(1.1.0까지)은 이미지를 올리고 서버가 글자를 읽어요(OCR). 사용자는 캡처마다 내년에 해 볼지 정하고, 친구와 버킷리스트를 맞춰요.

## 분류 목록을 바꿔도 깨지지 않게

분류 목록은 버전 2(음식, 여행, 공부, 문화생활, 취미, 쇼핑, 기타)예요(2026-12-10). 분류는 캡처 모델이 직접 골라요.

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

## 캡처 저장과 조회 (KAN-57, KAN-58)

앱은 최근 캡처부터 한 장씩 올려요. 서버는 접수한 캡처와 `shot_analysis` 작업을 함께 저장하고, 목록에서 캡처 상태를 바로 보여 줘요. 진행 상황은 `GET /shots`나 `GET /shots/{shot_id}`에서 확인해요. 분석 요약(`GET /shots/summary`)은 추후 계약을 확정해요.

| 요청 | 보내는 값 | 받는 값 |
| --- | --- | --- |
| `GET /shots/categories` | 없음 | 분류 목록, 변경이 없으면 304 |
| `POST /shots` | multipart `client_shot_id`, `file`, `consent`, 선택 `captured_at` | 신규 201, 재전송 200, 캡처 하나 |
| `POST /shots/text` | JSON `client_shot_id`, `ocr`, `consent`, 선택 `captured_at` | 신규 201, 재전송 200, 캡처 하나 |
| `GET /shots` | `category`, `decision`, `include_hidden`, `hidden_only`, `cursor`, `limit` | 200, 캡처 목록 |
| `GET /shots/{shot_id}` | 없음 | 200, 캡처 하나 |
| `GET /shots/{shot_id}/preview` | 없음 | 200, 캡처 이미지(글자만 올린 캡처는 404) |
| `PATCH /shots/{shot_id}` | `user_title`, `user_activity`, `user_restored`, `decision` | 200, 수정한 캡처 |
| `DELETE /shots/{shot_id}` | 없음 | 204 |
| `POST /shots/{shot_id}/analysis/retry` | 글자만 올린 캡처는 `ocr`, 이미지 캡처는 없음 | 200, 대기 상태의 캡처 |

### 글자만 올리기 `POST /shots/text` (KAN-128)

아이폰이 Apple Vision으로 캡처의 글자를 읽고, 이미지는 휴대폰에 둔 채 글자만 보내요(2026-12-23 대흠 결정).

```json
{
  "client_shot_id": "sample-a1",
  "captured_at": "2026-04-12T12:03:00Z",
  "consent": true,
  "ocr": {
    "w": 1179,
    "h": 2556,
    "lines": [
      {"t": "별빛 빵집", "x": 0.0712345678, "y": 0.2134567891, "w": 0.3123456789, "h": 0.0234567891, "c": 1.0}
    ]
  }
}
```

- `client_shot_id`, `captured_at`, `consent`, 사용자당 한도, 같은 ID의 재전송은 `POST /shots`와 같아요. 이미지로 올린 캡처와 같은 ID를 보내면 그 캡처를 그대로 돌려줘요.
- `w`, `h`는 캡처의 픽셀 크기(1~100,000)예요. 세로로 긴 화면에서 상태바와 탭바 자리를 버릴 때 써요.
- `lines`는 읽은 줄이고 최대 1,000줄이에요. 글자가 없는 캡처는 빈 목록을 보내요. `t`는 1,000자까지예요. `x`, `y`, `w`, `h`는 화면 크기로 나눈 상자이고 원점은 왼쪽 위예요. `c`는 Vision 신뢰도(0~1)예요.
- **좌표는 반올림하지 않고, `c`는 빼지 않아요.** 반올림하면 문단 합치기 결과가 달라지고, `c`가 없으면 흐릿한 영문 줄을 버리지 못해서 모델 입력이 학습 때와 달라져요.
- Vision 설정은 학습 데이터를 만들 때와 같아요. revision 3, `accurate`, 언어 `ko-KR`, `en-US` 순서, 언어 교정 켬, 언어 자동 감지 끔, 최소 글자 높이 0, 원본 해상도, 줄마다 1등 후보예요(`app/modules/shot-ocr/ios/ShotTextReader.swift`).
- **서버는 분석이 끝나면 `ocr`을 지워요.** 성공, 실패, 시간 초과 모두 같아요. 남는 글자는 `target`, `title_candidates`(최대 3개), `activity`와 사용자가 적은 제목, 활동뿐이에요. 응답에는 `ocr`을 넣지 않아요.
- 이미지가 없어서 `preview_url`은 `null`이에요. 앱은 `client_shot_id`(사진첩 ID)로 휴대폰 사진첩의 원본을 보여 줘요. 사진을 지웠거나 다른 휴대폰이면 이미지를 볼 수 없다고 안내해요.

### 이미지로 올리기 `POST /shots`

옛 앱(1.1.0까지)이 써요. 새 앱은 글자만 올려요.


- `client_shot_id`는 기기 사진 ID(1~200자)예요. 같은 사용자가 같은 ID를 다시 보내면 처음의 캡처 ID, 파일, 저장 시각을 유지하고 현재 캡처를 돌려줘요. 이미지로 올린 캡처(1.1.0 앱)도 분석이 끝나면 서버가 이미지를 지우고 `preview_url`을 null로 바꿔요(KAN-140, `SHOT_KEEP_IMAGE`가 false일 때). 앱은 `client_shot_id`로 휴대폰 사진첩에서 그림을 찾아요. 분석에 실패한 캡처는 이미지를 그대로 둬서 다시 분석할 수 있어요. 사용자당 한도 `SHOT_UPLOAD_LIMIT`(기본 2,000장, 운영은 홍보 기간 베타 동안 1,000장, KAN-144)에 도달해도 같은 ID의 재전송은 200이에요. 새 ID는 422 `shot_count_out_of_range`로 응답해요.
- `file`에는 캡처 한 장(JPEG, PNG, WebP, HEIC)을 담아요. 작은 글씨의 OCR 정확도를 위해 서버는 긴 변을 캡처 전용 `SHOT_MAX_EDGE`(기본 3000px)까지 줄여요. 아이폰 캡처는 이 크기 안이라 줄이지 않아요(KAN-120, 업로드 속도). 이미 이 크기 이하면 축소 없이 보관해요. 파일 용량 검사와 EXIF 제거는 잇기 사진과 같은 방식을 쓰고, 파일은 비공개 Storage에 넣어요. 계정을 삭제할 때 캡처와 저장 파일도 함께 지워요.
- `captured_at`은 파일을 찍거나 기기에 저장한 시각이에요. 시간대가 있는 ISO 8601을 보내요. 생략하면 접수 시각을 써요. 응답에는 UTC로 바꾼 `saved_at`이 들어가요.
- 처음 올릴 때는 `/me`에서 현재 이용약관과 개인정보 처리에 동의하고, 이 요청에 `consent=true`를 담아요.

### 캡처 응답

- `status`는 `queued`(대기), `analyzing`(분석 중), `done`(완료), `failed`(실패)예요. 분석 실패 코드는 `error_code`에 담아요. 그 외에는 `null`이에요.
- 모델 결과는 `target`, `activity`, `action_type`, `category_id`, `p_skip`, `model_hidden`이에요. 결과가 아직 없거나 모델이 판별하지 못한 값은 `null`이에요. 미분석 캡처의 `model_hidden`은 `false`예요. `category_version`에는 분류에 쓴 목록의 버전이 들어가고, 미분석 캡처는 현재 목록의 버전을 써요.
- `action_type`은 `VISIT`, `EAT`, `EXPERIENCE`, `TRAVEL`, `STAY`, `WATCH`, `BUY`, `LEARN`, `ACHIEVE`, `APPLY`, `DO`, `OTHER` 또는 `null`이에요.
- `title_candidates`는 모델이 고른 제목 후보예요. 점수순으로 최대 3개이고, `target`이 있으면 맨 앞이에요. 미분석이거나 후보가 없으면 빈 목록이에요. 앱은 후보를 보여 주고, 사용자가 고르면 `PATCH`의 `user_title`로 저장해요(KAN-59). 다시 분석해도 고른 제목은 유지돼요.
- `display_title`은 `user_title`, `target`, `activity` 순으로 비어 있지 않은 첫 값이에요. 모두 비었으면 `null`이고 앱이 직접 입력을 안내해요. 사용자 활동은 `user_activity`로 따로 내려요.
- 모델 결과를 저장할 때 `p_skip >= SHOT_HIDE_THRESHOLD`이면 `model_hidden=true`예요. 기본 기준은 모델 버전마다 달라요(final-ens-v1 0.38, n2-v1 0.59, gp2-v1 0.77, d5-v1 0.51). gp2-v1과 d5-v1은 제목 구간을 못 찾은 캡처도 숨겨요(KAN-130, KAN-145).  점수가 기준과 같아도 숨겨요. 최종 `hidden`은 `model_hidden`이 참이고 `user_restored`가 거짓일 때만 참이에요.
- `preview_url`은 서버 경로예요. 글자만 올린 캡처는 `null`이에요. 소유자가 인증 토큰을 넣어 호출하면 이미지를 받아요. 이미지 응답의 캐시 정책은 `private, no-store`예요.

### 목록 `GET /shots`

- 기본값으로 숨긴 캡처를 빼요. `include_hidden=true`는 전체, `hidden_only=true`는 현재 숨긴 캡처만 보여 줘요. 두 값을 모두 켜면 숨긴 캡처만 보여 줘요. 소유자는 숨긴 캡처도 상세와 미리보기를 바로 열 수 있어요.
- `category`는 분류 키예요. `decision`으로 결정을 좁힐 수 있고, `decision=none`이면 아직 정하지 않은 캡처가 나와요.
- `saved_at` 최신순으로 보여 줘요. 같은 시각은 `shot_id` 내림차순이에요. `limit` 기본값은 30이고 1~100을 받을 수 있어요. 다음 페이지는 같은 필터에 응답의 `next_cursor`를 보내요. 마지막이면 `next_cursor`가 `null`이에요.
- 목록 응답은 `category_version`, `items`, `next_cursor`를 담아요. [가상 응답](../data/schema/shots-api-examples.json)에서 전체 모양을 볼 수 있어요.

### 수정과 재시도

- `PATCH`는 보낸 필드만 바꿔요. `user_title`과 `user_activity`는 앞뒤 공백을 지운 뒤 각각 200자까지 받아요. 빈 문자열이나 `null`을 보내면 지워요.
- `user_restored=true`로 모델이 숨긴 캡처를 복구해요. `false`를 보내면 모델의 숨김 결과를 다시 따라요.
- `DELETE /shots/{shot_id}`는 캡처, 분석 작업과 결과, 서버에 남은 이미지를 지워요(KAN-144). 내 캡처가 아니면 404 `shot_not_found`, 이미지를 못 지우면 503 `storage_unavailable`이고 캡처는 남아요. 캡처로 만든 버킷 항목은 남고, 한도에서 한 장이 비어요. 서버는 지운 ID를 기억하지 않아서, 앱이 `client_shot_id`를 휴대폰에 기억해 두고 다시 올리지 않아요.
- `decision`은 `next_year`(내년에 해 볼래요), `done`(이미 했어요), `past`(지난 관심), `null`(되돌리기)이에요. 버킷 항목을 만들거나 지우는 연결은 버킷 API 구현 때 추가해요.
- 재시도는 `failed`에서만 받아요. 글자만 올린 캡처는 서버에 글자가 남아 있지 않아서 `{"ocr": ...}`을 다시 보내요. 없으면 422 `shot_text_required`예요. 이미지로 올린 캡처는 `ocr`을 보내지 않아요. `status`를 `queued`로 돌리고 `error_code`를 비워요. 다른 상태면 409예요. 분석 결과를 다시 저장해도 사용자 제목, 활동, 복구, 결정은 유지돼요.

### 분석 작업 (KAN-58)

| 캡처 상태 | 작업 상태 | 화면에 표시할 정보 |
| --- | --- | --- |
| `queued` | `queued` | 업로드 또는 재시도를 접수했어요. |
| `analyzing` | `processing` | 워커가 캡처를 가져가 분석하고 있어요. |
| `done` | `succeeded` | 분석을 마쳤어요. 제목과 활동을 둘 다 못 찾은 경우에도 상태는 `done`이에요. |
| `failed` | `failed` | `error_code`를 확인하고 재시도하거나 직접 입력할 수 있어요. |

- 새 캡처나 재시도마다 작업을 한 건 만들어요. 같은 `client_shot_id`의 재전송은 기존 캡처를 돌려주고 작업을 추가하지 않아요. 기본값 `ANALYSIS_RUNNER=inline`에서는 응답을 보낸 뒤 같은 프로세스가 작업을 가져가요. `worker`에서는 서버가 접수하고 별도 워커가 처리해요.
- 워커는 사용자마다 가장 최근에 저장한 캡처를 먼저 골라요. 사용자 간에는 마지막으로 작업을 시작한 시각이 오래된 순서로 기회를 줘요. 처음인 사용자는 대기하기 시작한 시각을 써요. 한 장을 작업 단위로 두면 먼저 끝난 결과부터 보여 주고, 실패한 캡처만 다시 처리할 수 있어요.
- 캡처는 줄에서 `SHOT_QUEUE_TIMEOUT_SECONDS`(기본 7일)까지 기다려요(KAN-141). 넘으면 `failed`와 `analysis_timeout`으로 바꾸고 기다리던 글자도 지워요. 잇기의 대기 제한(1시간)과는 따로 재요.
- 캡처 탓이 아닌 실패는 서버가 저절로 다시 줄에 세워요(KAN-141, `worker`일 때). 분석이 `ANALYSIS_TIMEOUT_SECONDS`(기본 10분) 안에 끝나지 않은 것(워커가 꺼짐)과 Storage가 끊긴 것이에요. 앱에는 다시 `queued`로 보여요. 작업은 캡처마다 최대 3건이고, 그래도 안 되면 `analysis_timeout`이나 `storage_unavailable`로 실패해요. 사용자가 누른 재시도도 이 수에 들어가요. 한 번 실패한 캡처는 같은 사용자의 새 캡처 뒤에 분석해요.
- 멈춘 작업은 새 작업을 가져가기 전과 캡처를 조회하거나 재시도할 때 확인해요. 다시 줄에 세우거나 실패로 바꾼 작업이 뒤늦게 낸 결과는 버려요.
- 기본값 `SHOT_ANALYZER=mock`은 같은 이미지 바이트에서 같은 가상 문구와 점수를 만들어요. Storage에서 파일을 못 읽으면 조금 기다렸다 두 번 더 받아 보고, 파일이 없으면 바로 `storage_unavailable`, 분석기 실행에 실패하면 `analysis_error`예요.
- `SHOT_ANALYZER=model`은 캡처 모델(`SHOT_MODEL_VERSION`, 기본 final-ens-v1)로 글자를 읽고 결과를 만들어요(KAN-60, KAN-124). final-ens-v1은 모델이 고른 줄이 `target`, 확률이 높은 줄 최대 3개가 `title_candidates`예요. n2-v1은 줄을 고르지 않고 화면 글자에서 제목 구간을 바로 찍어서, 확률이 높은 겹치지 않는 구간 최대 3개가 후보예요. gp2-v1은 구간마다 점수를 매겨 기준(-9.82)을 넘는 1등 구간이 `target`, 서로 다른 글자 상위 3개가 후보예요. 관심사와 행동도 그 구간에서 골라요. 모델이 제목 없음을 고르면 `target`은 `null`이고 후보는 그대로 보내요(gp2-v1은 이때 숨겨요). 보여 주는 캡처에서 n2-v1, final-ens-v1이 제목 없음을 고르면 1등 후보를 제목으로 써요. 관심사는 음식, 여행, 문화생활, 공부, 취미, 쇼핑 중 하나이고 `other`는 내지 않아요. 관심 없는 화면일 확률은 `p_skip`이에요. 모델을 불러오지 못하면(모델 폴더 `SHOT_MODEL_DIR`이나 패키지가 없음, 파일이 고정한 버전과 다름, OCR 모델을 못 받음) 워커는 캡처를 실패로 바꾸지 않고 줄에 남겨 둬요. 1분마다 다시 해 보고 그동안 잇기는 계속해요(KAN-141). `inline`에서는 `shot_model_not_configured`로 실패해요.

### KAN-57에서 바뀐 계약

- 업로드마다 캡처의 상태를 저장하고 한 장만 골라 재전송할 수 있도록 배치 접수와 배치 응답을 한 장씩 받는 `POST /shots`로 바꿨어요. OCR 글자 중복 합치기, `saved_count`, 소스 앱이나 친구의 저장 정보는 후속 계약에서 다뤄요.
- 목록과 상세는 장별 대기, 분석 실패, 수동 입력을 모두 보여 줄 수 있도록 상태와 모델 결과, 사용자 입력을 따로 내려요. 화면에서 쓰는 기존 OCR `title`은 우선순위가 적용된 `display_title`로 바꿨어요.
- 현재 `/me`에는 캡처 분석 전용 동의 항목이 없어요. 잇기 사진 제출처럼 분석 동의는 캡처 업로드에서 직접 받아요.
- 캡처 입력값의 오류는 서버 공통 `validation_error`를 써요. 커서는 `invalid_cursor`로 구분해요.

## 버킷리스트 요청과 응답 (KAN-53)

| 요청 | 보내는 값 | 받는 값 |
| --- | --- | --- |
| `GET /bucket` | 없음 | 내 버킷리스트 |
| `POST /bucket/items` | `title`, `shot_ids`(선택) | 버킷 항목 |
| `PATCH /bucket/items/{item_id}` | `done`, `title` | 버킷 항목 |
| `DELETE /bucket/items/{item_id}` | 없음 | 204 |
| `GET /bucket/friends` | 없음 | 친구별 요약 |
| `POST /bucket/proposals` | `friend_id`, `item_ids`, `message` | 제안 |
| `POST /bucket/proposals/{proposal_id}/response` | `response` | 제안 |
| `GET /bucket/shared/{friend_id}` | 없음 | 우리 버킷리스트 |
| `PATCH /bucket/shared/{friend_id}/items/{shared_item_id}` | `done` | 우리 버킷 항목 하나 |

- `POST /bucket/items`의 `title`은 앞뒤 공백을 지운 뒤 1~200자예요. `shot_ids`는 내 캡처만 50장까지 받아요. 캡처 한 장은 항목 하나에만 붙어서, 이미 붙은 캡처를 다시 넣으면 409 `shot_in_bucket`이에요. 캡처에서 항목을 만들면 그 캡처의 `decision`이 `next_year`가 돼요. 항목을 지워도 캡처와 결정은 그대로예요.
- 항목은 한 사람당 500개까지예요(422 `bucket_item_limit`). 목록은 만든 순서예요.
- 항목을 지우면 기다리는 제안에서도 빠지고, 담긴 게 없어진 제안은 같이 지워요. 이미 우리 버킷리스트에 들어간 것은 남아요.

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

- 친구는 잇기 방을 같이 만든 사람이에요(첫 베타 기준, 정하지 않은 것 참고). 방이 닫히면 친구가 아니라서 그 사람과의 우리 버킷리스트도 403이에요.
- 닉네임순이에요. `agreed_count`는 우리 버킷리스트 항목 수, `waiting_count`는 내가 보내고 기다리는(`pending`, `later`) 항목 수, `incoming_proposal_count`는 친구가 보내고 내가 아직 받지 않은 제안 수예요.
- 둘 다 저장한 것(`both_saved`)은 두 사람의 버킷 항목 제목을 띄어쓰기, 문장부호, 대소문자를 빼고 비교해서 찾아요. 이 요약이나 우리 버킷리스트를 열 때 우리 버킷리스트에 넣어요.
- `last_activity`: `friend_responded`, `friend_proposed`, `i_proposed`, `null`. 늘어날 수 있는 값이라 모르면 숫자만 보여 줘요.
- "3개 같이 하기로, 지수가 답했어요" 같은 문장은 프런트가 만들어요.

### 같이 하자고 보내기 `POST /bucket/proposals`

```json
{"friend_id": "p-b", "item_ids": ["b-1", "b-2"], "message": "내년에 같이 가자!"}
```

- 내 버킷 항목만 보낼 수 있어요(아니면 404 `bucket_item_not_found`). 친구가 아니면 403 `not_a_friend`. `item_ids`는 1~50개, `message`는 200자까지예요.
- 이미 기다리는 중(`pending`, `later`)이거나 우리 버킷리스트에 같은 제목이 있는 항목은 빼고 새 제안을 만들어 201로 돌려줘요. 뺄 것만 남으면 그 항목이 들어 있는 기다리는 제안을 200으로 돌려주고, 모두 이미 우리 버킷리스트에 있으면 409 `already_shared`예요.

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

- `response`: `accept`, `later`. 받은 사람만 답할 수 있어요(보낸 사람은 403 `not_proposal_recipient`, 그 밖의 사람은 404 `bucket_proposal_not_found`). 이미 `accepted`인 제안에 `later`를 보내면 409 `invalid_proposal_state`예요.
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
- "했어요" 표시는 `PATCH /bucket/shared/{friend_id}/items/{shared_item_id}` `{"done": true}`로 내 쪽만 바꿔요. 없는 항목은 404 `shared_bucket_item_not_found`예요.
- 우리 버킷리스트 항목은 들어간 때의 제목과 분류를 복사해 둬요. 같은 제목은 한 번만 들어가요. `waiting`과 `incoming`에는 `pending`과 `later` 제안이 모두 들어가요.
- 계정을 지우면 내 항목, 내가 보내고 받은 제안, 나와의 우리 버킷리스트를 모두 지워요.

## 오류

| 상황 | 응답 |
| --- | --- |
| 로그인 토큰이 없거나 유효하지 않음 | 401 `unauthorized` |
| 업로드에 필요한 약관 또는 캡처 분석 동의 없음 | 403 `consent_required` |
| 내 것이 아니거나 없는 캡처 | 404 `shot_not_found` |
| 글자만 올린 캡처의 미리보기 | 404 `shot_image_not_found` |
| 글자만 올린 캡처를 `ocr` 없이 재시도 | 422 `shot_text_required` |
| 실패 상태가 아닌 캡처 재시도 | 409 `invalid_shot_state` |
| 사진 용량 한도 초과(`PHOTO_MAX_BYTES`, 기본 5MB) | 413 `photo_too_large` |
| 파일 형식을 지원하지 않거나 파일이 손상됨 | 422 `unsupported_image` |
| 사용자당 캡처 업로드 한도에 도달한 상태에서 새 ID를 올림 | 422 `shot_count_out_of_range` |
| 캡처 입력값 오류 또는 잘못된 목록 커서 | 422 `validation_error` 또는 `invalid_cursor` |
| DB 설정 없음 | 503 `db_not_configured` |
| Storage 설정 없음 또는 저장하고 읽는 중 실패 | 503 `storage_not_configured` 또는 `storage_unavailable` |
| 내 것이 아니거나 없는 버킷 항목 | 404 `bucket_item_not_found` |
| 이미 버킷 항목에 붙은 캡처로 항목 만들기 | 409 `shot_in_bucket` |
| 버킷 항목 한도(500개) 도달 | 422 `bucket_item_limit` |
| 친구가 아님 | 403 `not_a_friend` |
| 모두 이미 우리 버킷리스트에 있는 항목만 제안 | 409 `already_shared` |
| 없는 제안, 내가 보낸 제안에 답하기 | 404 `bucket_proposal_not_found`, 403 `not_proposal_recipient` |
| 이미 같이 하기로 한 제안을 나중으로 바꾸기 | 409 `invalid_proposal_state` |
| 모르는 버킷 제안 `response` 값 | 422 `invalid_value` |
| 없는 우리 버킷 항목 | 404 `shared_bucket_item_not_found` |

## PR #24 예시 흐름과 맞추기

| `shotsMock.js` | 이 계약 |
| --- | --- |
| `CATEGORIES` 상수(5개, 이모지 아이콘) | `GET /shots/categories` 응답, `icon_key` |
| `cat` | `category_id` |
| `month` | `saved_at`(달 표시는 프런트가 계산) |
| `title` | `display_title` |
| `linked` 문장 | 이번 계약에서 뺌(잇기 앨범과 잇기는 다음 단계) |
| 결정 `bucket`, `done`, `pass` | `next_year`, `done`, `past` |
| `FRIENDS[].status` 문장 | `GET /bucket/friends`의 숫자와 `last_activity`로 프런트가 만듦 |
| `agreed[].meta` 문장 | `reason` 코드 |
| 친구를 이름으로 찾기 | `friend_id` |

## 정하지 않은 것

- **분류 목록**: 지금은 버전 2로 음식, 여행, 공부, 문화생활, 취미, 쇼핑, 기타예요. 캡처 모델(final-ens-v1)이 쇼핑을 따로 고르는데 서버 목록에 없어서 12/10에 더했어요. 바뀌어도 이 계약은 그대로예요.
- **분류 방식**: 제안은 분류 설명문 임베딩과의 유사도(LLM 없음), 기준 미만이면 `other`. 임베딩 모델은 "분류 정확도" 기준으로 다시 비교해야 해요(KURE-v1은 정확하지만 2.3GB).
- **옛 앱이 올린 이미지**: 글자만 올리기 전에 올라온 캡처 이미지는 서버에 그대로 있어요. 지우면 `preview_url`은 `null`이 되고 앱은 사진첩 원본을 보여 줘요.
- **친구 범위**: 첫 베타는 잇기 방을 같이 만든 사람만 친구로 봐요(KAN-53). 따로 친구 맺기를 둘지는 정하지 않았어요.
- **제안 알림**: 제안을 보내거나 받아 줄 때 푸시는 아직 보내지 않아요.
- **1년치 올리기**: 여러 장을 올릴 때 앱에서 동시에 보낼 장 수와 백그라운드 업로드 정책.
