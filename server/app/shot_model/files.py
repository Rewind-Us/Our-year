"""SHOT_MODEL_DIR에 있어야 하는 파일과 고정 버전. torch 없이 불러올 수 있어요.

    SHOT_MODEL_DIR/
    ├── s0/full.pt, s0/full_config.json    학습 시드 0 (s1, s2도 같아요)
    └── tokenizer/config.json, tokenizer_config.json, vocab.txt
"""

from hashlib import sha256
from pathlib import Path

# 비공개 모델 저장소. 받으려면 읽기 권한이 있는 HF_TOKEN이 필요해요.
MODEL_REPO = "Damisoda/our-year-shots-v1"
MODEL_REVISION = "75a2eda790e838efa2a2f6ae025867b3c12adc87"
# 토크나이저와 인코더 구조(공개 저장소). 사전학습 가중치는 full.pt 안에 있어서 받지 않아요.
BASE_REPO = "monologg/koelectra-small-v3-discriminator"
BASE_REVISION = "7488f8db0f208beff4a1f3f9bb3ed04650a89ed7"

SEEDS = ("s0", "s1", "s2")
TOKENIZER_DIR = "tokenizer"

MODEL_FILES = {
    "s0/full.pt": "19637eddd3792872c860bebcf9876576de2e761fc221024d771036c8ac3429b3",
    "s0/full_config.json": "2c3d411e2f2b44c29a736d6372e151fb8437aae1ea64ac64978a18c6cd2bf8c4",
    "s1/full.pt": "6c60aa2233b8b1e8c3f1f0489a42c9857cf653f94366a3c0aad0ce94c8689c0c",
    "s1/full_config.json": "581ff65dbac2c1558206897a0eaebed33709a441472b5e72ab23e5dbc82c0b25",
    "s2/full.pt": "1416bd786fb6176157c6cfcd5e99a4472a369a7e9e43910a011ff657d28b8f8d",
    "s2/full_config.json": "2d84f92119e017d3a973bb9d05bb0fcaaf021e6d394107954630bf16dfd59fb1",
}
TOKENIZER_FILES = {
    "config.json": "f243c4994815a04b20a084cd2ec24cc78326842d56a4923a8c6751ca0ea40c25",
    "tokenizer_config.json": "cd074f01387ed507bc657bebc91c9653874194ba612ceecffe72e6d5c631988c",
    "vocab.txt": "9f50b0a44b0272dcf78bfd7a52a0815588f69918bb87ec60b21ca235c5aa0eb4",
}


class ShotModelNotConfigured(Exception):
    """SHOT_MODEL_DIR이 비었거나 파일이 없거나 고정한 버전과 달라요."""


def check_files(model_dir: Path) -> None:
    """필요한 파일이 모두 있고 sha256이 같은지 확인해요."""
    expected = MODEL_FILES | {f"{TOKENIZER_DIR}/{name}": digest for name, digest in TOKENIZER_FILES.items()}
    for name, digest in expected.items():
        path = model_dir / name
        if not path.is_file():
            raise ShotModelNotConfigured(f"캡처 모델 파일이 없어요: {name}")
        if sha256(path.read_bytes()).hexdigest() != digest:
            raise ShotModelNotConfigured(f"캡처 모델 파일이 고정한 버전과 달라요: {name}")
