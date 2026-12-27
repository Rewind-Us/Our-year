"""배포 설정 파일(KAN-47)이 서로, 그리고 코드 설정과 맞는지 확인해요.

실제 배포(Fly.io)는 여기서 하지 않아요. 파일을 고치다 값이 어긋나는 것만 막아요.
예: requirements-model.txt의 torch만 올리고 Dockerfile.worker는 그대로 두는 실수.
"""

import re
import tomllib
from pathlib import Path

from app.config import Settings

SERVER = Path(__file__).resolve().parents[1]


def _toml(name: str) -> dict:
    with open(SERVER / name, "rb") as file:
        return tomllib.load(file)


def _pins(text: str) -> dict[str, str]:
    return dict(re.findall(r"^([A-Za-z0-9_.\-]+)==([^\s#]+)", text, flags=re.M))


def _memory_mb(value: str) -> int:
    number, unit = re.fullmatch(r"(\d+)(mb|gb)", value.lower()).groups()
    return int(number) * (1024 if unit == "gb" else 1)


def test_worker_dockerfile_torch_matches_requirements_model():
    model_pins = _pins((SERVER / "requirements-model.txt").read_text(encoding="utf-8"))
    dockerfile = (SERVER / "Dockerfile.worker").read_text(encoding="utf-8")
    docker_pins = dict(re.findall(r"\b(torch|torchvision)==([^\s]+)", dockerfile))

    assert docker_pins == {"torch": model_pins["torch"], "torchvision": model_pins["torchvision"]}
    assert "download.pytorch.org/whl/cpu" in dockerfile  # CPU용 torch(작은 이미지)


def test_worker_dockerfile_prefetches_model_and_runs_worker():
    dockerfile = (SERVER / "Dockerfile.worker").read_text(encoding="utf-8")

    assert "python -m scripts.pack_linking_model" in dockerfile
    assert 'CMD ["python", "-m", "app.worker"]' in dockerfile
    assert "USER worker" in dockerfile


def test_fly_worker_has_no_public_port_and_enough_memory():
    worker = _toml("fly.worker.toml")

    assert worker["primary_region"] == "nrt"
    assert worker["build"]["dockerfile"] == "Dockerfile.worker"
    assert "http_service" not in worker and "services" not in worker
    assert _memory_mb(worker["vm"][0]["memory"]) >= 4096
    # 하던 분석을 끝낼 시간을 줘요.
    assert worker["kill_signal"] == "SIGTERM" and worker["kill_timeout"] >= 60


def test_fly_worker_env_is_valid_settings():
    env = _toml("fly.worker.toml")["env"]

    settings = Settings(_env_file=None, **{key.lower(): value for key, value in env.items()})
    assert settings.analysis_runner == "worker"
    assert settings.linking_engine == "model"
    cpus = int(re.search(r"(\d+)x$", _toml("fly.worker.toml")["vm"][0]["size"]).group(1))
    assert settings.linking_threads == cpus
    # 줄이 비면 스스로 끝나고, 끝난 기계는 다시 켜지지 않아요(오류일 때만).
    assert settings.worker_idle_exit_seconds > 0
    assert _toml("fly.worker.toml")["restart"][0]["policy"] == "on-failure"


def test_fly_api_uses_https_and_hands_analysis_to_worker():
    api = _toml("fly.toml")

    assert api["primary_region"] == "nrt"
    assert api["build"]["dockerfile"] == "Dockerfile"
    http = api["http_service"]
    assert http["internal_port"] == 8000 and http["force_https"] is True
    # 필요할 때만 켜기(12/8 결정, 12/22 0원 운영 KAN-135): 요청이 없으면 멈추고 요청이 오면 켜져요.
    assert http["auto_stop_machines"] == "stop" and http["auto_start_machines"] is True
    assert http["min_machines_running"] == 0
    assert http["checks"][0]["path"] == "/health"

    settings = Settings(_env_file=None, **{key.lower(): value for key, value in api["env"].items()})
    assert settings.analysis_runner == "worker"
    assert settings.linking_engine == "fake"  # 모델은 API 서버에 올리지 않아요.
    # 작업을 넣을 때 켜는 워커 앱 이름이 워커 설정 파일의 앱과 같아요.
    assert settings.fly_worker_app == _toml("fly.worker.toml")["app"]


def test_worker_does_not_download_model_at_start():
    dockerfile = (SERVER / "Dockerfile.worker").read_text(encoding="utf-8")

    # 모델은 이미지 만들 때 받고(3단계), 그 뒤로는 오프라인이에요.
    assert dockerfile.index("scripts.pack_linking_model") < dockerfile.index("ENV HF_HUB_OFFLINE=1")
    # 나눠 저장한 모델을 켜질 때도 써요. 비어 있으면 지운 원본을 찾다가 멈춰요(KAN-142).
    assert dockerfile.index("ENV LINKING_MODEL_DIR=") < dockerfile.index("python -m scripts.pack_linking_model")


def test_model_revision_is_pinned_to_commit_hash():
    # torch 없이도 돌게 파일을 읽어 확인해요. 브랜치 이름(main)이면 올라온 내용이 바뀔 수 있어요.
    source = (SERVER / "app" / "linking_v1" / "model.py").read_text(encoding="utf-8")
    for name in ("MODEL_REVISION", "BASE_REVISION"):
        assert re.search(rf'^{name} = "[0-9a-f]{{40}}"$', source, flags=re.M), name


def test_worker_runs_real_shot_model():
    """KAN-103: 운영 워커가 가짜 캡처 결과(mock)를 내지 않게 해요."""
    env = _toml("fly.worker.toml")["env"]
    assert env["SHOT_ANALYZER"] == "model"
    dockerfile = (SERVER / "Dockerfile.worker").read_text(encoding="utf-8")
    assert f"SHOT_MODEL_DIR={env['SHOT_MODEL_DIR']}" in dockerfile
    assert "--mount=type=secret,id=HF_TOKEN" in dockerfile
    assert "scripts.download_shot_model" in dockerfile


def test_api_image_has_operator_scripts():
    # 운영에서 fly ssh로 돌리는 스크립트는 API 이미지에 들어 있어야 해요(KAN-141).
    dockerfile = (SERVER / "Dockerfile").read_text(encoding="utf-8")
    for name in ("copy_storage_to_r2.py", "drop_shot_images.py", "retry_failed_shots.py"):
        assert f"scripts/{name}" in dockerfile
