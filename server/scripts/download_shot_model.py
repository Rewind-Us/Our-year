"""캡처 모델(SHOT_MODEL_VERSION, 기본 final-ens-v1)을 SHOT_MODEL_DIR에 받아요(KAN-60, KAN-124).

    cd server
    SHOT_MODEL_DIR=/srv/models/shots-v1 python -m scripts.download_shot_model
    SHOT_MODEL_VERSION=n2-v1 SHOT_MODEL_DIR=/srv/models/shots-v1 python -m scripts.download_shot_model  # n2-v1(약 280MB)
    SHOT_MODEL_VERSION=gp2-v1 SHOT_MODEL_DIR=/srv/models/shots-v1 python -m scripts.download_shot_model  # gp2-v1(약 280MB, KAN-130)
    SHOT_MODEL_VERSION=d5-v1 SHOT_MODEL_DIR=/srv/models/shots-v1 python -m scripts.download_shot_model  # d5-v1(약 280MB, gp2-v1과 같은 구조)

비공개 저장소라 읽기 권한이 있는 HF_TOKEN이나 hf auth login이 필요해요. 커밋 해시로 고정해 받고 sha256을 확인해요(약 170MB).
"""

from huggingface_hub import snapshot_download

from app.config import get_settings
from app.shot_model.files import (
    BASE_REPO,
    BASE_REVISION,
    MANIFESTS,
    MODEL_REPO,
    TOKENIZER_DIR,
    TOKENIZER_FILES,
    check_files,
)


def main() -> None:
    settings = get_settings()
    model_dir = settings.shot_model_dir
    if model_dir is None:
        raise SystemExit("SHOT_MODEL_DIR에 모델을 둘 폴더를 적어 주세요.")
    token = settings.hf_token.get_secret_value() if settings.hf_token else None
    version = settings.shot_model_version
    revision, model_files, _ = MANIFESTS[version]
    snapshot_download(MODEL_REPO, revision=revision, allow_patterns=list(model_files), local_dir=model_dir, token=token or None)
    snapshot_download(
        BASE_REPO, revision=BASE_REVISION, allow_patterns=list(TOKENIZER_FILES), local_dir=model_dir / TOKENIZER_DIR
    )
    check_files(model_dir, version)
    print(f"캡처 모델 {version} 준비 끝: {model_dir}")


if __name__ == "__main__":
    main()
