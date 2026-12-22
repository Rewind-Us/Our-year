"""Cloudflare R2 저장소와 옮기는 동안 쓰는 Supabase 되읽기(KAN-135)."""

from datetime import datetime, timezone

import httpx
import pytest

from app import storage as storage_module
from app.config import Settings
from app.r2_storage import FallbackPhotoStorage, R2PhotoStorage
from app.storage import MemoryPhotoStorage, StorageError, StorageNotFound, SupabasePhotoStorage

NOW = datetime(2026, 12, 22, 7, 30, tzinfo=timezone.utc)


@pytest.fixture
def calls(monkeypatch):
    sent = []
    replies = []

    def fake(method, url, content=None, headers=None, timeout=None):
        sent.append({"method": method, "url": url, "content": content, "headers": headers})
        return replies.pop(0) if replies else httpx.Response(200, content=b"img")

    monkeypatch.setattr(httpx, "request", fake)
    return sent, replies


def test_signature_matches_s3_signer(calls):
    # 기대값은 botocore의 S3SigV4Auth로 같은 요청을 서명해 얻었어요(12/22). 서명 코드를 바꾸면 깨져요.
    sent, _ = calls
    r2 = R2PhotoStorage("acct123", "AKID", "SECRET/xyz", "our-year-photos")
    r2._request("PUT", "shots/u1/s1.png.compact.jpg", b"hello", "image/jpeg", now=NOW)
    request = sent[0]
    assert request["url"] == "https://acct123.r2.cloudflarestorage.com/our-year-photos/shots/u1/s1.png.compact.jpg"
    assert request["headers"]["authorization"] == (
        "AWS4-HMAC-SHA256 Credential=AKID/20261222/auto/s3/aws4_request, "
        "SignedHeaders=content-type;host;x-amz-content-sha256;x-amz-date, "
        "Signature=ea11be79ca51a77d2a64ef2eb54c47f051247b60f99868ba919ebb1afb728f84"
    )


def test_r2_maps_status_codes(calls):
    _, replies = calls
    r2 = R2PhotoStorage("a", "k", "s", "b")
    replies.append(httpx.Response(404))
    with pytest.raises(StorageNotFound):
        r2.download("x.jpg")
    replies.append(httpx.Response(500))
    with pytest.raises(StorageError):
        r2.upload("x.jpg", b"1", "image/jpeg")
    replies.append(httpx.Response(404))
    r2.delete("gone.jpg")  # 이미 없는 파일은 그냥 넘어가요.


def test_fallback_reads_old_files_from_supabase_and_deletes_both():
    r2, old = MemoryPhotoStorage(), MemoryPhotoStorage()
    old.upload("rooms/old.jpg", b"old", "image/jpeg")
    both = FallbackPhotoStorage(r2, old)
    both.upload("rooms/new.jpg", b"new", "image/jpeg")
    assert "rooms/new.jpg" in r2.files and "rooms/new.jpg" not in old.files
    assert both.download("rooms/new.jpg") == b"new"
    assert both.download("rooms/old.jpg") == b"old"
    with pytest.raises(StorageNotFound):
        both.download("rooms/none.jpg")
    both.delete_many(["rooms/new.jpg", "rooms/old.jpg"])
    assert not r2.files and not old.files


def test_fallback_does_not_hide_r2_outage():
    class Down(MemoryPhotoStorage):
        def download(self, path):
            raise StorageError("연결 안 됨")

    old = MemoryPhotoStorage()
    old.upload("a.jpg", b"old", "image/jpeg")
    with pytest.raises(StorageError):
        FallbackPhotoStorage(Down(), old).download("a.jpg")


def test_storage_uses_r2_only_when_fully_configured():
    base = {"supabase_url": "https://x.supabase.co", "supabase_service_role_key": "k"}
    assert isinstance(storage_module.get_photo_storage(Settings(**base)), SupabasePhotoStorage)
    partial = Settings(**base, r2_account_id="a", r2_access_key_id="k")
    assert isinstance(storage_module.get_photo_storage(partial), SupabasePhotoStorage)
    full = Settings(**base, r2_account_id="a", r2_access_key_id="k", r2_secret_access_key="s", r2_bucket="b")
    chosen = storage_module.get_photo_storage(full)
    assert isinstance(chosen, FallbackPhotoStorage)
    assert isinstance(chosen.primary, R2PhotoStorage) and isinstance(chosen.legacy, SupabasePhotoStorage)


def test_copy_script_copies_once_and_can_delete_old():
    from scripts.copy_storage_to_r2 import copy_all

    r2, old = MemoryPhotoStorage(), MemoryPhotoStorage()
    old.upload("a.jpg", b"a", "image/jpeg")
    old.upload("b.png", b"b", "image/png")
    paths = [("a.jpg", "image/jpeg"), ("b.png", "image/png"), ("gone.jpg", "image/jpeg")]
    assert copy_all(paths, r2, old) == {"copied": 2, "already": 0, "missing": 1, "failed": 0}
    assert r2.files["b.png"] == (b"b", "image/png") and len(old.files) == 2
    assert copy_all(paths, r2, old, delete=True) == {"copied": 0, "already": 2, "missing": 1, "failed": 0}
    assert not old.files


def test_copy_script_lists_every_stored_file(client, full_room, wookyung, minji, storage, db_sessionmaker):
    from scripts.copy_storage_to_r2 import stored_paths
    from tests.test_retry_reselect import both_submit
    from tests.test_shots import upload

    both_submit(client, full_room, wookyung, minji)
    assert upload(client, wookyung).status_code == 201
    with db_sessionmaker() as session:
        listed = {path for path, _type in stored_paths(session)}
    assert listed == set(storage.files)
