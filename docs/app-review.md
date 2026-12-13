# App Store 심사 준비 (KAN-85, KAN-97)

## 심사용 계정

- 심사 계정(A)과 가상 친구(B)는 `server/scripts/seed_review_demo.py`로 만들어요. 비밀번호는 저장소에 적지 않아요.
- API 서버에 `DEMO_REVIEWER_USER_IDS=<A id>`, `DEMO_FRIEND_USER_ID=<B id>`를 넣어야 가상 친구가 움직여요(`server/app/demo_reviewer.py`). 이 두 계정 말고는 아무 영향이 없어요.
- 제출 직전에 `--fresh`로 다시 실행해요. 심사관이 탈퇴를 눌러 보면 계정이 지워지기 때문이에요.
- 데모 사진은 `server/scripts/review_demo_photos`(사람 얼굴 없는 사진 3장)예요. 팀이 찍은 사진으로 바꾸면 더 좋아요.

## App Review Information의 Notes (영어로 붙여 넣어요)

```
Thank you for reviewing "올해 우리는" (Our Year).

Sign in with the demo account above (email + password, "이메일로 로그인").

The core feature ("잇기") compares photos that two friends each picked and finds moments
they spent at the same place. Because it needs two people, the demo account is paired with
an automatic demo friend:

1. The album that is already on the home screen has finished analysis. Open it to see the
   recap cards, then tap the share button to save a card, share to Instagram Stories,
   or create a share link.
2. To try the full flow yourself: tap "+" to create a new album, pick 3 or more photos
   from 2026 and submit. The demo friend joins and submits automatically, analysis takes
   about 1-2 minutes. Then approve the photos and confirm the moments to get recap cards.
3. "이어북" (yearbook) is built on the device from your photo library and is never uploaded.
4. "저장만 했던 올해" analyzes screenshots you upload and suggests a bucket list.

Sharing and safety (Guideline 1.2): there is no public feed. Photos are shared only inside a
private album with one friend who joined with an invite code, and only photos the user approved
("공개해요") are shown to that friend. To report a friend, open the album, tap "···" >
"친구 신고하기"; this emails rewindus.team@gmail.com and we act within 24 hours. To block a friend,
tap "앨범에서 나가기": the user's photos are deleted and the two users can no longer see each
other's content. Share links show only recap cards both people agreed to and can be turned off.

Account deletion: 내 정보 (My info) > 회원 탈퇴. It deletes all server data and revokes
Sign in with Apple.

Privacy policy: https://our-year-api.fly.dev/privacy
Contact: rewindus.team@gmail.com
```

## 제출 직전 점검

- [ ] API에 마이그레이션 0013 반영, 데모 계정 다시 만들기(`--fresh`)
- [ ] 새 TestFlight 빌드로 심사 계정 로그인부터 회고, 공유 링크까지 한 번
- [ ] Supabase 이메일 확인 켜기(데모 계정은 스크립트가 확인된 상태로 만들어요)
