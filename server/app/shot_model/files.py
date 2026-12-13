"""SHOT_MODEL_DIR에 있어야 하는 파일과 고정 버전. torch 없이 불러올 수 있어요.

모델 버전은 SHOT_MODEL_VERSION으로 골라요(KAN-124). 두 버전이 한 폴더에 같이 있어도 돼요.

    SHOT_MODEL_DIR/
    ├── s0/full.pt, s0/full_config.json          final-ens-v1 학습 시드 0 (s1, s2도 같아요)
    ├── n2-v1/s0/full.pt, s0/full_config.json    n2-v1 학습 시드 0 (s1~s4도 같아요)
    ├── gp2-v1/s0/full.pt, s0/full_config.json   gp2-v1 학습 시드 0 (s1~s4도 같아요, KAN-130)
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

VERSION_V1 = "final-ens-v1"
VERSION_N2 = "n2-v1"
VERSION_GP2 = "gp2-v1"
VERSIONS = (VERSION_V1, VERSION_N2, VERSION_GP2)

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
# n2-v1(KAN-124): 한 줄 입력 모델, 학습 시드 다섯 개. 저장소의 n2-v1/ 폴더에 있어요.
N2_DIR = "n2-v1"
N2_REVISION = "99d99cf1c45379ce744e7cf55c26be889f2bff9c"
N2_SEEDS = tuple(f"{N2_DIR}/s{i}" for i in range(5))
N2_FILES = {
    "n2-v1/s0/full.pt": "7ef3a61079c130e76a85b30fe42d8cb29498e8454d40e4649e75599f27ee594e",
    "n2-v1/s0/full_config.json": "4e1bf910759c8f976b9cd4eeb0381c07b238487583c288f2a6faaaad380e5fc3",
    "n2-v1/s1/full.pt": "a46438a5f50151b671cf81f145c15e857d8102d0ac082e296ebe144e1aaa3bb2",
    "n2-v1/s1/full_config.json": "07fa79d5d6cab96a4730a1911bea83027d443f1e34aff2ec4182eb259a56c988",
    "n2-v1/s2/full.pt": "dd25bed41214688bdbc47e1fad19944b92fedd1dd407a8910b8c71f49b6999ad",
    "n2-v1/s2/full_config.json": "e49b751c4a587ba6e131e786484a2fd8e57481a7a2aa0314403270ee8b6fc907",
    "n2-v1/s3/full.pt": "5d937432b4c104b993e5200a906f35c99d217bd502fccc8e2e955bd7fa09191a",
    "n2-v1/s3/full_config.json": "038fa16518920fae3f85df18292b778f249c4ca4a0f55e28a639d79395ed869d",
    "n2-v1/s4/full.pt": "ed3a4c680ad3994db38801444bd8a70a8f311f05d8119edd0c7030d0b258ed8b",
    "n2-v1/s4/full_config.json": "057fcb4073bad473456d37818bccd9cef3a8e4e73d59e0d67d7d8be236d5d525",
}
# gp2-v1(KAN-130): 한 줄 입력 + 구간 통째로 점수 매기는 제목 머리(GlobalPointer), 학습 시드 다섯 개. 저장소의 gp2-v1/ 폴더에 있어요.
GP2_DIR = "gp2-v1"
GP2_REVISION = "6cd04c40ad94e0867f475f6ed58df77d65b5564b"
GP2_SEEDS = tuple(f"{GP2_DIR}/s{i}" for i in range(5))
GP2_FILES = {
    "gp2-v1/s0/full.pt": "eb26da7102f679334e7468f127cd1b8564975f685603d66f0a204610ab4653da",
    "gp2-v1/s0/full_config.json": "110091b4e6c3ca7cbcecd103a2639eb18676c76873ff220fdc0409d9b01b92dd",
    "gp2-v1/s1/full.pt": "a358f23cea79e823ad4a4450e18fd0e8197270ec2140dca3b9ad29cdfabfa150",
    "gp2-v1/s1/full_config.json": "49bec0869c07848b78823e71de047d894fbe25cbdd2823f9a3c089bd4036621e",
    "gp2-v1/s2/full.pt": "d9f7d1b4da91a112cc1e1c2bb30f883907550dcfb7200bb5961bcbfbc11be135",
    "gp2-v1/s2/full_config.json": "896d000558f61ef28a88f3d3ed300dbb587402358da55ec3e5e7bcaabe37ad1a",
    "gp2-v1/s3/full.pt": "1080b52e09a2239c4b1783d28ce2c98ddf7d313456cbba8eacfd0307e79ee9e0",
    "gp2-v1/s3/full_config.json": "e74a8909545043b91a8802a1e066f2d7e73e1f93e03472979d88468373d33bf0",
    "gp2-v1/s4/full.pt": "5dd9ff324994bf4a3e30a9d60cce0a75c5ab402acf9da1588c05b371b2051e99",
    "gp2-v1/s4/full_config.json": "a56bfe406d2ae455bb5df5e077a823149a5d5158f304e2494adc02a9785b1c22",
}
# 버전마다 (저장소 커밋, 받을 파일, 시드 폴더)
MANIFESTS = {
    VERSION_V1: (MODEL_REVISION, MODEL_FILES, SEEDS),
    VERSION_N2: (N2_REVISION, N2_FILES, N2_SEEDS),
    VERSION_GP2: (GP2_REVISION, GP2_FILES, GP2_SEEDS),
}
TOKENIZER_FILES = {
    "config.json": "f243c4994815a04b20a084cd2ec24cc78326842d56a4923a8c6751ca0ea40c25",
    "tokenizer_config.json": "cd074f01387ed507bc657bebc91c9653874194ba612ceecffe72e6d5c631988c",
    "vocab.txt": "9f50b0a44b0272dcf78bfd7a52a0815588f69918bb87ec60b21ca235c5aa0eb4",
}


class ShotModelNotConfigured(Exception):
    """SHOT_MODEL_DIR이 비었거나 파일이 없거나 고정한 버전과 달라요."""


def check_files(model_dir: Path, version: str = VERSION_V1) -> None:
    """필요한 파일이 모두 있고 sha256이 같은지 확인해요."""
    expected = MANIFESTS[version][1] | {f"{TOKENIZER_DIR}/{name}": digest for name, digest in TOKENIZER_FILES.items()}
    for name, digest in expected.items():
        path = model_dir / name
        if not path.is_file():
            raise ShotModelNotConfigured(f"캡처 모델 파일이 없어요: {name}")
        if sha256(path.read_bytes()).hexdigest() != digest:
            raise ShotModelNotConfigured(f"캡처 모델 파일이 고정한 버전과 달라요: {name}")
