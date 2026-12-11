# 회고 공유 링크 API (KAN-78)

앱 없는 친구도 링크로 회고 카드를 볼 수 있어요. 방의 두 사람이 모두 동의해야 링크가 열려요. 구현은 `server/app/share.py`예요.

## 앱 API (로그인 필요, 방 참여자만)

| 요청 | 하는 일 |
| --- | --- |
| `GET /rooms/{room_id}/share-links` | 지금 링크. 없으면 `{"link": null}` |
| `POST /rooms/{room_id}/share-links` | 링크 만들기(201). 이미 있으면 새로 만들지 않고 내 동의를 더해 그 링크를 돌려줘요(200) |
| `PUT /rooms/{room_id}/share-links/{link_id}/consent` | 친구가 만든 링크에 동의 |
| `DELETE /rooms/{room_id}/share-links/{link_id}` | 링크 끄기(204). 누구든 끌 수 있고 되돌릴 수 없어요 |

링크 응답

```json
{
  "link_id": "uuid",
  "url": "https://our-year-api.fly.dev/s/<43자 토큰>",
  "link_status": "pending_consent",
  "expires_at": "2027-01-10T00:00:00Z",
  "created_by_me": true,
  "viewer_consented": true,
  "partner_consented": false
}
```

- `link_status`: `pending_consent`(동의 기다림), `active`(열림), `revoked`, `expired`. GET은 끄거나 만료된 링크를 돌려주지 않아요.
- 회고가 준비된 방(`recap_ready`)에서만 만들고 동의할 수 있어요. 아니면 409 `recap_not_ready`. 친구가 나간 방은 409 `partner_left`.
- 닫힌 링크에 동의하면 409 `share_link_closed`.
- 링크는 만든 뒤 30일(`SHARE_LINK_DAYS`)이 지나면 닫혀요.

## 푸시

- `share_requested`: 친구가 링크를 만들었어요. 앱은 공유 시트(Export)를 열어 동의를 받아요.
- `share_ready`: 모두 동의해서 링크가 열렸어요.

## 웹페이지 (로그인 없음)

- `GET /s/{token}`: 두 사람 닉네임, 연도, 두 사람이 모두 「맞아요」한 순간의 사진 쌍, 앱 설치 버튼. OG 태그로 카카오톡 미리보기가 나와요. `noindex`.
- `GET /s/{token}/photos/{photo_id}`: 페이지의 사진. `Cache-Control: private, no-store`라 링크를 끄면 바로 볼 수 없어요.
- 동의 전, 끈 뒤, 만료, 없는 토큰, 회고 카드가 없을 때는 모두 같은 404 페이지예요.
- 없는 토큰을 1분에 30번 넘게 부르면 그 IP는 잠깐 429예요. 접근 로그에서 토큰은 `***`로 가려요.

## 지우기

방을 나가거나 계정을 지우면 그 방의 링크와 동의 기록을 지워요(`server/app/closing.py`). 방이 지워지면 DB cascade로도 지워져요.
