# App Store 심사 준비 (KAN-85, KAN-97)

## 심사용 계정

- 심사 계정(A)과 가상 친구(B)는 `server/scripts/seed_review_demo.py`로 만들어요. 비밀번호는 저장소에 적지 않아요.
- API 서버에 `DEMO_REVIEWER_USER_IDS=<A id>`, `DEMO_FRIEND_USER_ID=<B id>`를 넣어야 가상 친구가 움직여요(`server/app/demo_reviewer.py`). 이 두 계정 말고는 아무 영향이 없어요.
- 제출 직전에 `--fresh`로 다시 실행해요. 심사관이 탈퇴를 눌러 보면 계정이 지워지기 때문이에요.
- 데모 사진은 `server/scripts/review_demo_photos`(사람 얼굴 없는 사진 3장)예요. 팀이 찍은 사진으로 바꾸면 더 좋아요.

## App Review Information의 Notes (영어로 붙여 넣어요)

```
Thank you for reviewing "올해 우리는" (Our Year).

SIGN IN
Use the demo account above: enter the email and password on the login screen and tap "로그인" (Log in).

WHAT TO TRY
The core feature ("잇기", Linking) compares the photos two friends each picked and finds the moments they spent at the same place. Because it needs two people, the demo account is paired with an automatic demo friend.

1. Finished album: the album already on the home screen has been analyzed. Open it to see the recap cards. Tap the share button to save a card, share it to Instagram Stories, or create a share link.
2. Full flow: tap "+" on the home screen, create a new album, pick 3 or more photos taken in 2026, and submit. The demo friend joins and submits automatically, and analysis takes about 1 to 2 minutes. Then choose which photos to show your friend (tap a photo to switch it between shown and "비공개", private) and confirm the moments to get recap cards.
3. Yearbook ("이어북 만들기" in an album): built on the device from the photo library. These photos are never uploaded.
4. Screenshots ("저장만 했던 올해"): after the user agrees in a dialog, this year's screenshots are uploaded, grouped by interest, and turned into a bucket list for next year.

USER CONTENT AND SAFETY (Guideline 1.2)
- There is no public feed. Photos are shared only inside a private album with one friend who joined with an invite code, and the friend sees only the photos the user chose to show.
- Report: open the album, tap the "···" (album options) button, then "친구 신고하기" (Report friend). This sends an email to rewindus.team@gmail.com, and we respond within 24 hours.
- Block: in the same menu, tap "앨범에서 나가기" (Leave album). The user's photos are deleted, and the two users can no longer see each other's content.
- Share links show only the recap cards both people agreed to, and can be turned off at any time ("공유 링크 끄기").

ACCOUNT DELETION
"내 정보" (My info) > "회원 탈퇴" (Delete account). This deletes all of the user's data on our server and revokes Sign in with Apple.

Privacy policy: https://our-year-api.fly.dev/privacy
Support: https://our-year-api.fly.dev/support
Contact: rewindus.team@gmail.com
```

## 스토어 소개글과 키워드 (12/13 ASC에 저장한 그대로)

키워드: `연말,회고,연말결산,한해정리,추억,공유앨범,사진정리,이어북,캡처정리,버킷리스트,위시리스트,우정,친구,여행기록`

소개글(서식 없는 텍스트):

```
우리의 올해는, 서로의 사진첩에 남아 있어요.

함께 걸었던 거리, 우연히 찾아간 맛집, 별일 없이 웃었던 하루.
같은 시간을 보냈지만 우리는 저마다 다른 장면을 간직하고 있어요.

올해 우리는은 서로의 사진첩에 흩어진 추억을 발견하고, 함께 보낸 한 해를 이어 주는 연말 회고 앱이에요.

잇기 — 따로 담았던 순간을 하나로

친구와 함께 앨범을 만들고 올해의 사진을 골라 보세요. 서로 다른 사진첩에 담긴 같은 순간의 추억을 찾아 이어 드려요. 두 사람이 함께 고른 순간은 우리만의 회고 카드가 돼요.

이어북 — 열두 달, 한 권의 이야기

한 달에 한 장씩, 나의 올해를 돌아보세요.
평범했던 일상부터 오래 기억하고 싶은 순간까지, 열두 달의 기억을 한 권에 담아요. 친구와 발견한 추억으로 이어북을 다시 채울 수도 있어요.

저장만 했던 올해 — 내년에는 우리, 해 볼까?

언젠가 가 보고 싶었던 곳, 꼭 해 보고 싶었던 일, 마음에 들어 캡처해 둔 것들.

사진첩 속에 잠들어 있던 관심사를 발견하고, 내년에 이루고 싶은 버킷리스트로 정리해 보세요.

나누기 — 오래 간직하고 싶은 우리의 올해

완성된 회고 카드와 이어북을 사진이나 영상으로 간직해 보세요. 인스타그램 스토리나 공유 링크를 통해 소중한 사람들과 추억을 나눌 수도 있어요.

소중한 추억이니까, 안전하게

- 친구에게 보여 줄 사진은 내가 직접 선택해요.
- 사진의 위치 정보(GPS)는 읽지 않고, 올릴 때 지워요.
- 이어북은 내 휴대폰 안에서만 만들어요.
- 공유 링크에는 두 사람이 모두 동의한 카드만 담겨요.
- 공유 링크는 언제든 닫을 수 있으며, 30일 후 자동으로 만료돼요.
- 앨범을 나가거나 탈퇴하면 해당 기록이 삭제돼요.
- 불편한 일이 생기면 앨범 메뉴에서 신고할 수 있어요.

올해 우리가 함께한 순간들.
그리고 내년에 함께할 새로운 이야기.

올해 우리는.
```

## 제출 직전 점검

- [ ] API에 마이그레이션 0013 반영, 데모 계정 다시 만들기(`--fresh`)
- [ ] 새 TestFlight 빌드로 심사 계정 로그인부터 회고, 공유 링크까지 한 번
- [ ] Supabase 이메일 확인 켜기(데모 계정은 스크립트가 확인된 상태로 만들어요)
