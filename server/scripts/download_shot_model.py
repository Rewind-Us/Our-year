"""캡처 모델 final-ens-v1을 SHOT_MODEL_DIR에 받아요(KAN-60).

    cd server
    SHOT_MODEL_DIR=/srv/models/shots-v1 python -m scripts.download_shot_model

비공개 저장소라 읽기 권한이 있는 HF_TOKEN이나 hf auth login이 필요해요. 커밋 해시로 고정해 받고 sha256을 확인해요(약 170MB).
"""

from huggingface_hub import snapshot_download

from app.config import get_settings
from app.shot_model.files import (
    BASE_REPO,
    BASE_REVISION,
    MODEL_FILES,
    MODEL_REPO,
    MODEL_REVISION,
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
    snapshot_download(
        MODEL_REPO, revision=MODEL_REVISION, allow_patterns=list(MODEL_FILES), local_dir=model_dir, token=token or None
    )
    snapshot_download(
        BASE_REPO, revision=BASE_REVISION, allow_patterns=list(TOKENIZER_FILES), local_dir=model_dir / TOKENIZER_DIR
    )
    check_files(model_dir)
    print(f"캡처 모델 준비 끝: {model_dir}")


if __name__ == "__main__":
    main()
