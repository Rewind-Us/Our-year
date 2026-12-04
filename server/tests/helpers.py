"""여러 테스트 파일이 같이 쓰는 도우미 함수."""

from tests.test_me import consent_body, login_as

JUNHO = "5e6f7a8b-9c0d-4e1f-a2b3-c4d5e6f7a8b9"


def onboard(client, user_id: str, nickname: str) -> dict[str, str]:
    """동의하고 닉네임을 정한 사용자의 헤더를 돌려줘요."""
    headers = login_as(user_id)
    assert client.post("/me/consents", headers=headers, json=consent_body()).status_code == 201
    assert client.patch("/me", headers=headers, json={"nickname": nickname}).status_code == 200
    return headers


def join(client, headers, room, code=None):
    return client.post(
        f"/rooms/{room['id']}/join",
        headers=headers,
        json={"invite_code": code or room["invite_code"]},
    )
