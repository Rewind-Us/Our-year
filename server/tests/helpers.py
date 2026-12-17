"""여러 테스트 파일이 같이 쓰는 도우미 함수."""

import struct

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


# --- 가짜 사진 바이트 ---
# 진짜 사진이 아니라 파일 구조(덩어리 순서와 길이)만 맞춘 바이트예요. 서버가 EXIF를 지우려고 구조를 읽어서,
# 앞부분만 사진 모양인 바이트는 받지 않아요(app/image_meta.py).


def jpeg_segment(marker: int, payload: bytes) -> bytes:
    return bytes((0xFF, marker)) + struct.pack(">H", len(payload) + 2) + payload


JFIF = jpeg_segment(0xE0, b"JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00")
SOS = jpeg_segment(0xDA, b"\x01\x01\x00\x00\x3f\x00")
FAKE_JPEG = b"\xff\xd8" + JFIF + SOS + b"0" * 100 + b"\xff\xd9"


def png_chunk(kind: bytes, payload: bytes) -> bytes:
    return struct.pack(">I", len(payload)) + kind + payload + b"\x00\x00\x00\x00"  # CRC는 확인하지 않아요.


FAKE_PNG = (
    b"\x89PNG\r\n\x1a\n"
    + png_chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0))
    + png_chunk(b"IDAT", b"0" * 20)
    + png_chunk(b"IEND", b"")
)
