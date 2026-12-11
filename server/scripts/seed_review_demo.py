"""App Store 심사용 계정과 회고까지 끝난 데모 앨범을 만들어요 (KAN-85).

심사관은 휴대폰 한 대로 봐요. 이 스크립트는
  1. 심사 계정(A)과 가상 친구 계정(B)을 Supabase에 만들고(이메일 확인된 상태), 동의와 닉네임을 넣어요.
  2. A의 앨범을 하나 만들어 review_demo_photos의 사진(사람 얼굴 없는 사진만)을 올리고 제출해요. 서버 데모 모드(app/demo_reviewer.py)가 B 사진을 붙여요.
  3. 분석이 끝나면 모든 후보를 공개하고 「맞아요」해서 회고 카드까지 만들어요.
심사관이 탈퇴를 눌러 계정이 지워졌으면 다시 실행하면 돼요(--fresh는 A 계정을 지우고 새로 만들어요).

먼저 API 서버에 데모 모드를 켜야 해요(처음 한 번 실행하면 두 user_id를 알려 줘요).
    fly secrets set DEMO_REVIEWER_USER_IDS=<A id> DEMO_FRIEND_USER_ID=<B id>

실행(server 폴더에서, .env에 SUPABASE_URL, SUPABASE_ANON_KEY, SUPABASE_SERVICE_ROLE_KEY가 있어야 해요)
    python -m scripts.seed_review_demo --api https://our-year-api.fly.dev \\
        --reviewer-email review@... --reviewer-password ... --friend-email friend@... --friend-password ...
"""

import argparse
import sys
import time
from pathlib import Path

import httpx

from app.config import get_settings
from app.me import CURRENT_POLICY_VERSION

PHOTO_DIR = Path(__file__).parent / "review_demo_photos"
# 사진마다 촬영 시각. 달이 다르게 퍼져 있어야 회고와 이어북이 그럴듯해 보여요.
CAPTURED_AT = [
    "2026-03-14T18:20:00+09:00",
    "2026-10-27T16:10:00+09:00",
    "2026-12-06T10:15:00+09:00",
]


def fail(message: str) -> None:
    print(f"실패: {message}", file=sys.stderr)
    sys.exit(1)


class Supabase:
    def __init__(self) -> None:
        settings = get_settings()
        if not (settings.supabase_url and settings.supabase_anon_key and settings.supabase_service_role_key):
            fail("server/.env에 SUPABASE_URL, SUPABASE_ANON_KEY, SUPABASE_SERVICE_ROLE_KEY가 필요해요.")
        self.url = settings.supabase_url.rstrip("/")
        self.anon = settings.supabase_anon_key.get_secret_value()
        service = settings.supabase_service_role_key.get_secret_value()
        self.admin = httpx.Client(
            base_url=f"{self.url}/auth/v1/admin", headers={"apikey": service, "Authorization": f"Bearer {service}"}, timeout=30
        )

    def find_user(self, email: str) -> str | None:
        for page in range(1, 20):
            users = self.admin.get("/users", params={"page": page, "per_page": 200}).raise_for_status().json()["users"]
            for user in users:
                if (user.get("email") or "").lower() == email.lower():
                    return user["id"]
            if len(users) < 200:
                return None
        return None

    def ensure_user(self, email: str, password: str) -> str:
        user_id = self.find_user(email)
        if user_id:
            self.admin.put(f"/users/{user_id}", json={"password": password, "email_confirm": True}).raise_for_status()
            return user_id
        created = self.admin.post("/users", json={"email": email, "password": password, "email_confirm": True})
        return created.raise_for_status().json()["id"]

    def sign_in(self, email: str, password: str) -> str:
        response = httpx.post(
            f"{self.url}/auth/v1/token",
            params={"grant_type": "password"},
            headers={"apikey": self.anon},
            json={"email": email, "password": password},
            timeout=30,
        )
        return response.raise_for_status().json()["access_token"]


def api_client(base: str, token: str) -> httpx.Client:
    return httpx.Client(base_url=base.rstrip("/"), headers={"Authorization": f"Bearer {token}"}, timeout=120)


def onboard(api: httpx.Client, nickname: str) -> None:
    items = [{"type": kind, "policy_version": CURRENT_POLICY_VERSION, "agreed": True} for kind in ("terms", "privacy")]
    api.post("/me/consents", json={"items": items}).raise_for_status()
    api.patch("/me", json={"nickname": nickname}).raise_for_status()


def check(response: httpx.Response) -> dict:
    if response.status_code >= 400:
        fail(f"{response.request.method} {response.request.url.path} → {response.status_code} {response.text[:300]}")
    return response.json() if response.content else {}


def make_recap_room(api: httpx.Client, wait_seconds: int) -> str:
    room = check(api.post("/rooms"))
    if len(room["members"]) != 2:
        fail("가상 친구가 들어오지 않았어요. API에 DEMO_REVIEWER_USER_IDS, DEMO_FRIEND_USER_ID를 넣었는지 확인해 주세요.")
    room_id = room["id"]
    photos = sorted(PHOTO_DIR.glob("*.jpg"))
    if not photos:
        fail(f"{PHOTO_DIR}에 사진이 없어요.")
    ids = []
    for index, path in enumerate(photos):
        uploaded = check(
            api.post(
                f"/rooms/{room_id}/photos",
                data={"client_photo_id": f"review-{path.stem}", "captured_at": CAPTURED_AT[index % len(CAPTURED_AT)]},
                files={"file": (path.name, path.read_bytes(), "image/jpeg")},
            )
        )
        ids.append(uploaded["photo_id"])
    check(api.post(f"/rooms/{room_id}/submit", json={"photo_ids": ids, "consent": True}))
    print(f"사진 {len(ids)}장 제출, 분석 기다리는 중(워커가 꺼져 있으면 1~2분)...")

    deadline = time.monotonic() + wait_seconds
    while True:
        status = check(api.get(f"/rooms/{room_id}"))["status"]
        if status in ("reviewing", "recap_ready"):
            break
        if status in ("no_candidates", "analysis_failed") or time.monotonic() > deadline:
            fail(f"분석이 {status} 상태로 끝났어요(방 {room_id}).")
        time.sleep(5)

    items = check(api.get(f"/rooms/{room_id}/candidates"))["items"]
    check(api.put(f"/rooms/{room_id}/visibility", json={"items": [{"candidate_id": i["candidate_id"], "approved": True} for i in items]}))
    for item in items:
        check(api.put(f"/rooms/{room_id}/candidates/{item['candidate_id']}/confirmation", json={"decision": "same_moment"}))
    recap = check(api.get(f"/rooms/{room_id}/recap"))
    print(f"회고 카드 {len(recap['items'])}장 준비됨(방 {room_id}).")
    return room_id


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--api", required=True, help="API 서버 주소")
    parser.add_argument("--reviewer-email", required=True)
    parser.add_argument("--reviewer-password", required=True)
    parser.add_argument("--friend-email", required=True)
    parser.add_argument("--friend-password", required=True)
    parser.add_argument("--fresh", action="store_true", help="심사 계정을 지우고 새로 만들어요")
    parser.add_argument("--accounts-only", action="store_true", help="계정만 만들고 앨범은 만들지 않아요")
    parser.add_argument("--wait", type=int, default=600, help="분석을 기다릴 최대 초")
    args = parser.parse_args()

    supabase = Supabase()
    if args.fresh and (old := supabase.find_user(args.reviewer_email)):
        token = supabase.sign_in(args.reviewer_email, args.reviewer_password)
        check(api_client(args.api, token).request("DELETE", "/me", json={}))
        print(f"예전 심사 계정 {old}을 지웠어요.")

    reviewer_id = supabase.ensure_user(args.reviewer_email, args.reviewer_password)
    friend_id = supabase.ensure_user(args.friend_email, args.friend_password)
    reviewer = api_client(args.api, supabase.sign_in(args.reviewer_email, args.reviewer_password))
    friend = api_client(args.api, supabase.sign_in(args.friend_email, args.friend_password))
    onboard(friend, "하루")
    onboard(reviewer, "심사")
    print(f"심사 계정 {reviewer_id}\n가상 친구 {friend_id}")
    print(f"API 설정: DEMO_REVIEWER_USER_IDS={reviewer_id} DEMO_FRIEND_USER_ID={friend_id}")
    if not args.accounts_only:
        make_recap_room(reviewer, args.wait)


if __name__ == "__main__":
    main()
