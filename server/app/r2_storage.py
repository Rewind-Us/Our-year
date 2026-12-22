"""Cloudflare R2 사진 저장소(KAN-135).

Supabase 무료 플랜 저장 공간(1GB)과 전송량(5GB)이 금방 차서, 0원으로 버티려고 사진 파일을 R2(무료 10GB, 전송량 무료)에 둬요.
R2는 S3와 같은 API라 서명(AWS Signature V4)만 직접 만들어 httpx로 불러요. 새 라이브러리는 넣지 않아요.

    R2_ACCOUNT_ID, R2_ACCESS_KEY_ID, R2_SECRET_ACCESS_KEY, R2_BUCKET   (fly secrets로 넣어요)

넷이 모두 있으면 새 파일은 R2에 올리고, 읽을 때 R2에 없으면 예전 Supabase Storage에서 읽어요(FallbackPhotoStorage).
지울 때는 두 곳 모두에서 지워요. 그래서 옮기는 동안에도, 옛 파일을 다 옮기기 전에도 앱은 그대로 돌아요.
옛 파일은 scripts/copy_storage_to_r2.py로 옮겨요. 버킷은 공개하지 않아요(사진은 서버 미리보기 API로만 봐요).
"""

import hashlib
import hmac
from datetime import datetime, timezone
from urllib.parse import quote

import httpx

from app.storage import PhotoStorage, StorageError, StorageNotFound

REGION = "auto"
SERVICE = "s3"


def _sign(key: bytes, message: str) -> bytes:
    return hmac.new(key, message.encode(), hashlib.sha256).digest()


class R2PhotoStorage:
    def __init__(self, account_id: str, access_key_id: str, secret_access_key: str, bucket: str, timeout: float = 20.0):
        self.host = f"{account_id}.r2.cloudflarestorage.com"
        self.bucket = bucket
        self.access_key_id = access_key_id
        self.secret_access_key = secret_access_key
        self.timeout = timeout

    def _request(self, method: str, path: str, data: bytes = b"", content_type: str | None = None,
                 now: datetime | None = None) -> httpx.Response:
        now = now or datetime.now(timezone.utc)
        amz_date = now.strftime("%Y%m%dT%H%M%SZ")
        day = amz_date[:8]
        uri = "/" + quote(f"{self.bucket}/{path}", safe="/-_.~")
        payload_hash = hashlib.sha256(data).hexdigest()
        headers = {"host": self.host, "x-amz-content-sha256": payload_hash, "x-amz-date": amz_date}
        if content_type:
            headers["content-type"] = content_type
        signed = ";".join(sorted(headers))
        canonical = "\n".join([
            method, uri, "",
            "".join(f"{name}:{headers[name]}\n" for name in sorted(headers)),
            signed, payload_hash,
        ])
        scope = f"{day}/{REGION}/{SERVICE}/aws4_request"
        to_sign = "\n".join(["AWS4-HMAC-SHA256", amz_date, scope, hashlib.sha256(canonical.encode()).hexdigest()])
        key = _sign(_sign(_sign(_sign(f"AWS4{self.secret_access_key}".encode(), day), REGION), SERVICE), "aws4_request")
        signature = hmac.new(key, to_sign.encode(), hashlib.sha256).hexdigest()
        headers["authorization"] = (
            f"AWS4-HMAC-SHA256 Credential={self.access_key_id}/{scope}, SignedHeaders={signed}, Signature={signature}"
        )
        try:
            return httpx.request(method, f"https://{self.host}{uri}", content=data or None, headers=headers,
                                 timeout=self.timeout)
        except httpx.HTTPError as exc:
            raise StorageError("사진 저장소에 연결하지 못했어요.") from exc

    def upload(self, path: str, data: bytes, content_type: str) -> None:
        response = self._request("PUT", path, data, content_type)
        if response.status_code >= 300:
            raise StorageError(f"사진을 저장하지 못했어요(R2 {response.status_code}).")

    def download(self, path: str) -> bytes:
        response = self._request("GET", path)
        if response.status_code == 404:
            raise StorageNotFound("없는 파일이에요.")
        if response.status_code >= 300:
            raise StorageError(f"사진을 읽지 못했어요(R2 {response.status_code}).")
        return response.content

    def delete(self, path: str) -> None:
        response = self._request("DELETE", path)
        if response.status_code >= 300 and response.status_code != 404:
            raise StorageError(f"사진을 지우지 못했어요(R2 {response.status_code}).")

    def delete_many(self, paths: list[str]) -> None:
        # R2는 DELETE가 무료 작업이에요. 여러 개 지우기(XML)는 쓰지 않고 하나씩 지워요.
        for path in paths:
            self.delete(path)


class FallbackPhotoStorage:
    """새 파일은 primary(R2)에, 읽기는 primary에 없으면 legacy(Supabase)에서, 지우기는 둘 다에서 해요."""

    def __init__(self, primary: PhotoStorage, legacy: PhotoStorage):
        self.primary = primary
        self.legacy = legacy

    def upload(self, path: str, data: bytes, content_type: str) -> None:
        self.primary.upload(path, data, content_type)

    def download(self, path: str) -> bytes:
        try:
            return self.primary.download(path)
        except StorageNotFound:
            return self.legacy.download(path)

    def delete(self, path: str) -> None:
        self.primary.delete(path)
        self.legacy.delete(path)

    def delete_many(self, paths: list[str]) -> None:
        self.primary.delete_many(paths)
        self.legacy.delete_many(paths)
