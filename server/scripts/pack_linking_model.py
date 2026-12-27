"""잇기 모델 v1을 받아 빨리 켜지는 모양으로 LINKING_MODEL_DIR에 나눠 저장해요(KAN-142). 워커 이미지를 만들 때 써요.

    cd server
    LINKING_MODEL_DIR=/srv/models/linking-v1 python -m scripts.pack_linking_model

Hugging Face에서 약 920MB를 받아 sha256을 확인하고, 나눠 저장한 뒤 원래 모델과 값과 계산 결과가 같은지 확인해요.
하나라도 다르면 오류로 끝나서 이미지가 만들어지지 않아요. 까닭은 app/linking_v1/packed.py에 있어요.
"""

from app.config import get_settings
from app.linking_v1.packed import pack


def main() -> None:
    settings = get_settings()
    if settings.linking_model_dir is None:
        raise SystemExit("LINKING_MODEL_DIR에 모델을 둘 폴더를 적어 주세요.")
    pack(settings.linking_model_dir, settings.hf_token.get_secret_value() if settings.hf_token else None)
    print(f"잇기 모델 v1 준비 끝: {settings.linking_model_dir}")


if __name__ == "__main__":
    main()
