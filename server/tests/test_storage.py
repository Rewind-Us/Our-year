"""Supabase Storage에 보내는 요청 모양 테스트. 인터넷 없이 httpx 호출을 가짜로 바꿔 확인해요."""

import httpx
import pytest

from app.storage import StorageError, SupabasePhotoStorage


@pytest.fixture
def storage():
    return SupabasePhotoStorage("https://abcd.supabase.co/", "service-key", "photos")


def test_upload_goes_to_private_bucket_with_service_key(storage, monkeypatch):
    sent = {}

    def fake_post(url, content, headers, timeout):
        sent.update(url=url, content=content, headers=headers)
        return httpx.Response(200)

    monkeypatch.setattr(httpx, "post", fake_post)
    storage.upload("room/user/photo.jpg", b"jpeg", "image/jpeg")

    assert sent["url"] == "https://abcd.supabase.co/storage/v1/object/photos/room/user/photo.jpg"
    assert sent["headers"]["Authorization"] == "Bearer service-key"
    assert sent["headers"]["Content-Type"] == "image/jpeg"
    assert sent["headers"]["x-upsert"] == "false"


def test_upload_failure_is_storage_error(storage, monkeypatch):
    monkeypatch.setattr(httpx, "post", lambda *args, **kwargs: httpx.Response(400))
    with pytest.raises(StorageError):
        storage.upload("room/user/photo.jpg", b"jpeg", "image/jpeg")


def test_network_error_is_storage_error(storage, monkeypatch):
    def offline(*args, **kwargs):
        raise httpx.ConnectError("offline")

    monkeypatch.setattr(httpx, "post", offline)
    with pytest.raises(StorageError):
        storage.upload("room/user/photo.jpg", b"jpeg", "image/jpeg")


def test_delete_failure_is_storage_error(storage, monkeypatch):
    # 파일을 못 지웠는데 지운 것으로 알면 DB만 비워져서 파일이 남아요(KAN-91).
    monkeypatch.setattr(httpx, "request", lambda *args, **kwargs: httpx.Response(500))
    with pytest.raises(StorageError):
        storage.delete("shots/user/shot.png")
    with pytest.raises(StorageError):
        storage.delete_many(["shots/user/shot.png"])
