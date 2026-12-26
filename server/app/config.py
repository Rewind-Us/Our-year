"""서버 설정.

값은 환경 변수나 server/.env 파일에서 읽어요. 항목 목록은 .env.example에 있어요.
로그인 토큰 확인은 SUPABASE_URL(필수)과 SUPABASE_JWT_SECRET(예전 방식 프로젝트만)을 써요.
"""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

SERVER_DIR = Path(__file__).resolve().parent.parent


# 캡처 모델 버전별 숨김 기준 기본값(KAN-57, KAN-124). 모델마다 신규 캡처 150장에서 맞춘 값이에요.
DEFAULT_HIDE_THRESHOLDS = {"final-ens-v1": 0.38, "n2-v1": 0.59, "gp2-v1": 0.77, "d5-v1": 0.51}
# 이 버전들은 모델이 제목을 못 찾으면(구간 점수가 기준 미만) 캡처를 숨겨요(KAN-130).
HIDE_WITHOUT_TITLE_VERSIONS = frozenset({"gp2-v1", "d5-v1"})


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=SERVER_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: str = "local"
    # 서버 오류 자동 알림(KAN-86, app/monitoring.py). Sentry 프로젝트의 DSN이에요. 비어 있으면 꺼져요.
    sentry_dsn: SecretStr | None = None

    # 비어 있어도 서버는 켜져요. DB와 Supabase를 쓰는 기능에서 값이 필요해요.
    database_url: SecretStr | None = None
    # DB 연결 풀(KAN-107). 기본값은 SQLAlchemy 기본과 같아요(5 + 10).
    # Supabase 풀러의 연결 한도를 넘지 않게, 머신 수 x (size + overflow) + 워커 연결이 한도 안인지 보고 바꿔요.
    db_pool_size: int = Field(default=5, ge=1, le=50)
    db_max_overflow: int = Field(default=10, ge=0, le=50)
    # 풀이 다 찼을 때 기다리는 최대 초. 넘으면 500 대신 503(server_busy)으로 답해요.
    db_pool_timeout: float = Field(default=10, gt=0, le=60)
    supabase_url: str | None = None
    # 키는 SecretStr로 감싸서 로그나 오류 메시지에 그대로 찍히지 않게 해요.
    supabase_anon_key: SecretStr | None = None
    supabase_service_role_key: SecretStr | None = None
    # 예전(HS256) 서명 방식 프로젝트에서만 채워요. 새 방식은 비워 두면 공개 키(JWKS)로 확인해요.
    supabase_jwt_secret: SecretStr | None = None

    # 새로 만드는 방의 정원. 첫 베타는 나와 친구 2명이에요. 늘리려면 .env에 ROOM_CAPACITY=4처럼 적어요.
    # 이미 만든 방은 만들 때의 정원(rooms.capacity)을 그대로 써요.
    room_capacity: int = Field(default=2, ge=2, le=20)

    # 한 사람이 한 방에 제출할 수 있는 사진 수 한도. 달마다 순간이 나오도록 20장에서 60장으로 늘렸어요(KAN-42).
    photo_limit: int = Field(default=60, ge=1, le=500)
    # 한 사람이 한 방에 올릴 수 있는 사진 수 한도. 제출 한도보다 넉넉해서, 올린 뒤 다른 사진으로 바꿔 골라도 돼요.
    photo_upload_limit: int = Field(default=120, ge=1, le=2000)
    # 사진을 저장할 때 긴 변을 이 크기(px)까지 줄여요. 잇기 모델 입력(긴 변 1280px)과 같아요. 0이면 줄이지 않아요.
    photo_max_edge: int = Field(default=1280, ge=0, le=10000)
    # 사진 한 장(축소본)의 최대 크기. 앱이 줄여서 보내니 넉넉히 5MB예요.
    photo_max_bytes: int = Field(default=5 * 1024 * 1024, ge=1024)
    # 사람 마스크(흑백 PNG, KAN-45) 한 장의 최대 크기. 흑백이라 보통 수십 KB예요.
    person_mask_max_bytes: int = Field(default=1024 * 1024, ge=1024)
    # 사진을 넣는 Supabase Storage 버킷 이름. 비공개(private) 버킷이어야 해요(migrations/0003).
    photo_bucket: str = "photos"
    # Cloudflare R2(KAN-135). 넷이 모두 있으면 새 사진과 캡처는 R2에 올리고, R2에 없는 옛 파일은 Supabase에서 읽어요.
    # 무료 10GB, 전송량 무료라 Supabase 무료 플랜(1GB, 전송 5GB) 대신 써요. 키는 fly secrets로만 넣어요.
    r2_account_id: str | None = None
    r2_access_key_id: str | None = None
    r2_secret_access_key: SecretStr | None = None
    r2_bucket: str | None = None

    # OCR에서 작은 글자가 뭉개지지 않도록 캡처는 사진보다 큰 해상도로 보관해요. 0이면 줄이지 않아요.
    shot_max_edge: int = Field(default=3000, ge=0, le=10000)  # 아이폰 캡처(세로 최대 2868px)는 줄이지 않아요(KAN-120).
    # 한 사용자가 보관할 수 있는 캡처 수. 같은 캡처를 다시 보내는 요청은 세지 않아요.
    shot_upload_limit: int = Field(default=2000, ge=1)
    # 분석이 끝난 캡처 이미지를 남길지(KAN-140). 기본은 남기지 않아요: 분석 뒤 지우고 앱은 휴대폰 사진첩에서 그림을 봐요.
    # 12/23 대흠 결정. 처음엔 1600px JPEG로 줄여 보관했지만(KAN-135) 무료 저장 공간 1GB 안에서 버티려고 지워요.
    shot_keep_image: bool = False
    # 캡처 분석 방법(KAN-60).
    #   mock:  이미지 바이트로 고르는 가상 결과. 모델 없이 돌아요.
    #   model: 캡처 모델(SHOT_MODEL_VERSION). 분석 워커에서 써요. requirements-model.txt와 SHOT_MODEL_DIR이 필요해요.
    shot_analyzer: Literal["mock", "model"] = "mock"
    # 캡처 모델 버전(KAN-124, KAN-130). final-ens-v1: 줄 고르기 모델 세 개. n2-v1: 한 줄 입력 모델 다섯 개.
    # gp2-v1: n2-v1과 같은 입력에 제목 구간을 통째로 점수 매기는 머리, 다섯 개. 제목을 못 찾으면 숨겨요.
    # d5-v1: gp2-v1과 같은 구조, 학습 데이터에 새 사이트 웹 화면을 더함. 제목을 못 찾으면 숨겨요.
    shot_model_version: Literal["final-ens-v1", "n2-v1", "gp2-v1", "d5-v1"] = "final-ens-v1"
    # 캡처 모델 파일을 둔 폴더. scripts/download_shot_model.py가 채워요.
    shot_model_dir: Path | None = None
    # 모델이 캡처를 숨기는 기준. 점수가 기준과 같아도 숨겨요(KAN-57).
    # 비우면 모델 버전의 기본값이에요(final-ens-v1 0.38, n2-v1 0.59, gp2-v1 0.77, d5-v1 0.51). 기준은 모델마다 검증 캡처에서 맞췄어요.
    shot_hide_threshold: float | None = Field(default=None, ge=0, le=1)

    # 분석할 사진의 연도(한국 시각 기준 1월 1일~12월 31일). 이 해 밖에서 찍은 사진은 분석에서 빼요.
    # 올해 우리는 한 해 회고라서 2026년 베타는 2026으로 고정해요(KAN-42).
    target_year: int = Field(default=2026, ge=2000, le=2100)

    # 회고 공유 링크(KAN-78, app/share.py). 링크가 열려 있는 기간(일)과, 링크 주소 앞부분.
    # PUBLIC_BASE_URL이 비어 있으면 요청이 들어온 주소(https://our-year-api.fly.dev)를 써요.
    share_link_days: int = Field(default=30, ge=1, le=365)
    public_base_url: str | None = None
    # 공유 페이지의 「앱으로 만들기」 버튼이 여는 주소.
    app_store_url: str = "https://apps.apple.com/kr/app/id6845486393"
    # 초대 링크(KAN-90)를 앱으로 여는 연결 파일에 들어가는 Apple 팀 ID. 비어 있으면 연결 파일은 404예요.
    apple_team_id: str | None = None

    # App Store 심사용 가상 친구(KAN-85, app/demo_reviewer.py). 비어 있으면 꺼져요. 일반 사용자 ID는 절대 넣지 않아요.
    demo_reviewer_user_ids: str | None = None
    demo_friend_user_id: str | None = None

    # 잇기 분석 방법(KAN-44).
    #   fake:  촬영 시각만 보는 가짜 분석. 모델 없이 돌아서 테스트, CI, 로컬 개발, inline 모드에서 써요.
    #   model: 잇기 모델 v1(MegaLoc + LoRA). 분석 워커에서만 써요(ANALYSIS_RUNNER=worker 필요).
    #          torch 등 server/requirements-model.txt가 필요하고, 처음 켤 때 Hugging Face에서 약 920MB를 받아요.
    linking_engine: Literal["fake", "model"] = "fake"
    # 모델을 돌릴 장치. 배포 서버는 cpu예요. 맥은 mps, NVIDIA GPU는 cuda도 돼요.
    linking_device: str = "cpu"
    # 모델이 쓸 CPU 스레드 수. 0이면 torch 기본값(코어 수)이에요.
    linking_threads: int = Field(default=0, ge=0, le=256)
    # 나눠 저장한 잇기 모델 폴더(scripts/pack_linking_model.py, KAN-142). 워커 이미지에서 써요.
    # 비워 두면 Hugging Face에서 받은 원본(HF_HOME 캐시)을 한 번에 불러와요.
    linking_model_dir: Path | None = None
    # Hugging Face 토큰. 잇기 모델은 공개라 비워 둬도 돼요. 캡처 모델(비공개)을 받을 때 필요해요.
    hf_token: SecretStr | None = None

    def hide_threshold(self) -> float:
        """숨김 기준. SHOT_HIDE_THRESHOLD가 있으면 그 값, 없으면 모델 버전의 기본값이에요."""
        if self.shot_hide_threshold is not None:
            return self.shot_hide_threshold
        return DEFAULT_HIDE_THRESHOLDS[self.shot_model_version]

    def hide_without_title(self) -> bool:
        """모델이 제목을 못 찾은 캡처를 숨기는지(gp2-v1, d5-v1). 아니면 1등 후보를 제목으로 써요."""
        return self.shot_model_version in HIDE_WITHOUT_TITLE_VERSIONS

    @field_validator("shot_hide_threshold", mode="before")
    @classmethod
    def _empty_threshold_is_none(cls, value):
        # .env의 "SHOT_HIDE_THRESHOLD="(빈 값)은 버전 기본값을 써요.
        return None if isinstance(value, str) and not value.strip() else value

    @field_validator("shot_model_dir", "linking_model_dir", mode="before")
    @classmethod
    def _empty_dir_is_none(cls, value):
        # .env의 "SHOT_MODEL_DIR=", "LINKING_MODEL_DIR="(빈 값)이 현재 폴더로 읽히지 않게 해요.
        return None if isinstance(value, str) and not value.strip() else value

    @model_validator(mode="after")
    def _model_only_in_worker(self):
        # 모델(메모리 약 1GB, 사진 120장에 수십 초)이 API 서버에 올라가면 다른 요청까지 느려져요.
        if self.linking_engine == "model" and self.analysis_runner != "worker":
            raise ValueError("LINKING_ENGINE=model은 ANALYSIS_RUNNER=worker일 때만 쓸 수 있어요.")
        return self

    # 분석을 어디서 돌릴지(KAN-43).
    #   inline: API 서버가 응답을 보낸 뒤 같은 프로세스에서 바로 돌려요. 워커를 배포하기 전까지의 기본값이에요.
    #   worker: API 서버는 작업(jobs)만 만들고, 따로 띄운 분석 워커(python -m app.worker)가 가져가 처리해요.
    #           워커를 배포하면(KAN-47) 운영 .env를 worker로 바꿔요. 모델(KAN-44)을 붙인 뒤에는 worker로만 운영해요.
    analysis_runner: Literal["worker", "inline"] = "inline"
    # 분석이 시작된 뒤 이 시간(초) 넘게 끝나지 않으면 멈춘 것으로 보고 실패로 바꿔요. 기본 10분.
    # 워커가 분석 도중 꺼지면 작업이 영원히 "분석 중"으로 남는 걸 막아요(app/analysis.py expire_stale_analysis).
    analysis_timeout_seconds: int = Field(default=600, ge=30, le=86400)
    # 작업이 시작도 못 하고 줄에서 이 시간(초) 넘게 기다리면 실패로 바꿔요. 기본 1시간.
    # 연말에 방이 몰려 줄이 길어져도 기다리는 동안은 실패하지 않게 분석 시간과 따로 재요. 워커가 아예 꺼져 있을 때를 대비한 상한이에요.
    analysis_queue_timeout_seconds: int = Field(default=3600, ge=60, le=7 * 86400)
    # 캡처가 줄에서 기다릴 수 있는 시간(초). 기본 7일이에요(KAN-141).
    # 한 사람이 300장을 올리면 공유 CPU 워커 3대로도 1시간을 넘길 수 있고, 워커를 못 켠 채 하루가 지나기도 해요.
    # 기다린 것만으로 실패하지 않게 잇기와 따로 재요. 넘으면 실패로 바꾸고, 기다리던 글자(KAN-128)도 지워요.
    shot_queue_timeout_seconds: int = Field(default=7 * 86400, ge=60, le=30 * 86400)
    # 워커가 할 일이 없을 때 다음 작업을 확인하기까지 쉬는 시간(초)
    worker_poll_seconds: float = Field(default=2.0, gt=0, le=60)
    # 줄이 이 시간(초) 동안 비어 있으면 워커가 스스로 끝나요. 0이면 끝나지 않아요(기본, 항상 켜 두기).
    # 운영(Fly.io, KAN-47)은 300으로 두고, API 서버가 작업을 넣을 때 워커를 다시 켜요(app/worker_wake.py).
    worker_idle_exit_seconds: int = Field(default=0, ge=0, le=86400)
    # 꺼진 워커를 켤 Fly 앱 이름과 토큰(fly tokens create deploy -a 워커앱). 둘 다 있어야 켜요. API 서버에만 넣어요.
    fly_worker_app: str | None = None
    fly_api_token: SecretStr | None = None

    # --- 푸시 알림 (KAN-48) ---
    # expo: Expo 푸시 서비스로 보내요(앱이 expo-notifications로 받은 ExponentPushToken). off: 보내지 않고 로그만 남겨요.
    push_provider: Literal["expo", "off"] = "expo"
    # Expo 대시보드 > Access tokens에서 만든 토큰. "Enhanced push security"를 켰을 때만 필요해요. 비워 둬도 보내져요.
    expo_access_token: SecretStr | None = None

    # --- Apple 로그인 연결 끊기 (KAN-48, 계정 삭제 때) ---
    # 넷 다 채워야 연결 끊기(토큰 취소)를 해요. 하나라도 비면 건너뛰고 로그만 남겨요(계정 삭제는 그대로 진행).
    # APPLE_CLIENT_ID: 앱 번들 ID(예: com.rewindus.ouryear). APPLE_TEAM_ID: 애플 개발자 팀 ID(10자).
    # APPLE_KEY_ID와 APPLE_PRIVATE_KEY: Sign in with Apple을 켠 키(.p8)의 ID와 파일 내용. 줄바꿈은 \n으로 적어도 돼요.
    apple_client_id: str | None = None
    apple_team_id: str | None = None
    apple_key_id: str | None = None
    apple_private_key: SecretStr | None = None


@lru_cache
def get_settings() -> Settings:
    return Settings()
