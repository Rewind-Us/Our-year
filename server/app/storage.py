"""사진 파일 저장(Supabase Storage).

DB에는 사진 정보(누가, 어느 방, 촬영 시각, 파일 위치)만 넣고 파일 자체는 Storage 버킷에 넣어요.
버킷은 비공개(private)라서 앱이 Storage 주소로 직접 사진을 볼 수 없어요. 공개 승인 전 친구 사진이
새지 않게, 사진을 보는 길은 서버의 미리보기 API(GET /rooms/{id}/photos/{photo_id}/preview) 하나로만 열어요.

파일 위치: {버킷}/{방 ID}/{사용자 ID}/{사진 ID}.jpg  (원래 파일 이름은 쓰지 않아요)

서버는 서비스 키(SUPABASE_SERVICE_ROLE_KEY)로 Storage API를 불러요. 이 키는 서버 .env에만 둬요.
테스트는 진짜 Storage 대신 MemoryPhotoStorage를 써요.
"""

from functools import lru_cache
from typing import Annotated, Protocol

import httpx
from fastapi import Depends, HTTPException, status

from app.config import Settings, get_settings


# Storage 삭제 API 한 번에 보낼 파일 수(Supabase 한도 1000개)
DELETE_BATCH_SIZE = 1000


class StorageError(Exception):
    """Storage에 연결하지 못했거나 저장이 실패했을 때 내는 오류. 503으로 바뀌어요."""


class PhotoStorage(Protocol):
    def upload(self, path: str, data: bytes, content_type: str) -> None: ...

    def delete(self, path: str) -> None: ...

    def download(self, path: str) -> bytes: ...

    def delete_many(self, paths: list[str]) -> None: ...


class SupabasePhotoStorage:
    def __init__(self, supabase_url: str, service_key: str, bucket: str, timeout: float = 20.0):
        self.base_url = f"{supabase_url.rstrip('/')}/storage/v1/object"
        self.bucket = bucket
        self.headers = {"Authorization": f"Bearer {service_key}", "apikey": service_key}
        self.timeout = timeout

    def upload(self, path: str, data: bytes, content_type: str) -> None:
        try:
            response = httpx.post(
                f"{self.base_url}/{self.bucket}/{path}",
                content=data,
                # x-upsert: false → 같은 위치에 파일이 있으면 덮어쓰지 않고 실패해요(사진 ID가 새것이라 겹칠 일은 없어요).
                headers={**self.headers, "Content-Type": content_type, "x-upsert": "false"},
                timeout=self.timeout,
            )
        except httpx.HTTPError as exc:
            raise StorageError("사진 저장소에 연결하지 못했어요.") from exc
        if response.status_code >= 300:
            raise StorageError(f"사진을 저장하지 못했어요(Storage {response.status_code}).")

    def download(self, path: str) -> bytes:
        try:
            response = httpx.get(f"{self.base_url}/{self.bucket}/{path}", headers=self.headers, timeout=self.timeout)
        except httpx.HTTPError as exc:
            raise StorageError("사진 저장소에 연결하지 못했어요.") from exc
        if response.status_code >= 300:
            raise StorageError(f"사진을 읽지 못했어요(Storage {response.status_code}).")
        return response.content

    def delete(self, path: str) -> None:
        try:
            httpx.request(
                "DELETE",
                f"{self.base_url}/{self.bucket}",
                json={"prefixes": [path]},
                headers=self.headers,
                timeout=self.timeout,
            )
        except httpx.HTTPError as exc:
            raise StorageError("사진 저장소에 연결하지 못했어요.") from exc


    def delete_many(self, paths: list[str]) -> None:
        """여러 파일을 지워요(방 나가기, 계정 삭제). 실패하면 StorageError. 이미 없는 파일은 그냥 넘어가요."""
        for start in range(0, len(paths), DELETE_BATCH_SIZE):
            batch = paths[start : start + DELETE_BATCH_SIZE]
            try:
                response = httpx.request(
                    "DELETE",
                    f"{self.base_url}/{self.bucket}",
                    json={"prefixes": batch},
                    headers=self.headers,
                    timeout=self.timeout,
                )
            except httpx.HTTPError as exc:
                raise StorageError("사진 저장소에 연결하지 못했어요.") from exc
            if response.status_code >= 300:
                raise StorageError(f"사진을 지우지 못했어요(Storage {response.status_code}).")


class MemoryPhotoStorage:
    """테스트용. 파일을 메모리 dict에 넣어요."""

    def __init__(self) -> None:
        self.files: dict[str, tuple[bytes, str]] = {}
        self.fail_delete = False  # True면 delete_many가 실패해요(테스트).

    def upload(self, path: str, data: bytes, content_type: str) -> None:
        if path in self.files:
            raise StorageError("이미 있는 파일이에요.")
        self.files[path] = (data, content_type)

    def delete(self, path: str) -> None:
        self.files.pop(path, None)

    def delete_many(self, paths: list[str]) -> None:
        if self.fail_delete:
            raise StorageError("사진을 지우지 못했어요(테스트).")
        for path in paths:
            self.files.pop(path, None)

    def download(self, path: str) -> bytes:
        if path not in self.files:
            raise StorageError("없는 파일이에요.")
        return self.files[path][0]


@lru_cache
def _cached_storage(supabase_url: str, service_key: str, bucket: str) -> SupabasePhotoStorage:
    return SupabasePhotoStorage(supabase_url, service_key, bucket)


def get_photo_storage(settings: Annotated[Settings, Depends(get_settings)]) -> PhotoStorage:
    """사진 저장소를 빌려줘요. 설정이 비어 있으면 500 대신 503을 보내요."""
    key = settings.supabase_service_role_key.get_secret_value() if settings.supabase_service_role_key else ""
    if not settings.supabase_url or not key:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "code": "storage_not_configured",
                "message": "SUPABASE_URL이나 SUPABASE_SERVICE_ROLE_KEY가 비어 있어 사진을 저장할 수 없어요.",
            },
        )
    return _cached_storage(settings.supabase_url, key, settings.photo_bucket)
