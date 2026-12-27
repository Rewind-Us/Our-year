"""잇기 모델 v1(MegaLoc + LoRA) 불러오기와 점수 계산. 분석 워커에서만 써요(KAN-44).

불러오기와 전처리는 Hugging Face Damisoda/our-year-linking-v1의 linking_v1.py를 그대로 받아 써요(MIT).
linking_v1.load_model이 기반 MegaLoc(gberton/MegaLoc 커밋 a0f34722)과 LoRA를 받고 sha256을 config.json과 대조해요.
받는 곳은 커밋 해시로 고정했어요(MODEL_REVISION). 가중치는 저장소에 넣지 않고 캐시(HF_HOME, 기본 ~/.cache/huggingface)에 둬요.

서버에서 쓰기 좋게 계산 두 가지만 이 파일에 더했어요.

- patch_features, global_vectors: 백본을 한 번만 돌려 패치 특징(= linking_v1.patch_features)과 전역 벡터(MegaLoc 요약층)를 같이 얻어요.
  전역 벡터는 pipeline.py가 정밀 비교할 쌍(사진마다 비슷한 10장)을 고를 때 써요. 대량 처리 실험(stress_feats.py)과 같은 방식이에요.
- pair_scores: N x N 전체 대신 pipeline.py가 고른 쌍만 계산해요. 계산식은 linking_v1.same_env_scores와 같아요.
  무작위 특징은 tests/test_linking_model.py, 진짜 가중치와 ETH3D 사진은 scripts/linking_verify_eth3d.py가 같은지 확인해요.

torch, torchvision, safetensors, huggingface_hub가 필요해요(server/requirements-model.txt). API 서버는 이 파일을 불러오지 않아요.
"""

import importlib.util
import json
from pathlib import Path
from types import ModuleType

import numpy as np
import torch
import torch.nn.functional as F

from app.linking_v1 import utf8_open

MODEL_REPO = "Damisoda/our-year-linking-v1"
# 2026-12-05 확인한 Hugging Face 커밋. 모델을 바꾸면 이 값과 linking_v1/config.json을 같이 바꿔요.
MODEL_REVISION = "a62f8b2fa2f1967fee96c3623f75bfedad263595"
# linking_v1.py 안에 고정된 기반 모델 커밋. 다른 값이면 불러오기를 멈춰요.
BASE_REVISION = "a0f34722c4297ff787e022433799250180860af7"

CONFIG_PATH = Path(__file__).with_name("config.json")


def load_config() -> dict:
    with open(CONFIG_PATH, encoding="utf-8") as file:
        return json.load(file)


def load_linking_v1(token: str | None = None) -> ModuleType:
    """Hugging Face에서 linking_v1.py(고정 커밋)를 받아 모듈로 불러와요."""
    from huggingface_hub import hf_hub_download

    path = hf_hub_download(MODEL_REPO, "linking_v1.py", revision=MODEL_REVISION, token=token)
    spec = importlib.util.spec_from_file_location("linking_v1", path)
    module = importlib.util.module_from_spec(spec)
    module.open = utf8_open  # linking_v1.py가 config.json(한글 포함)을 인코딩 없이 열어서, Windows(cp949)에서도 UTF-8로 읽게 해요.
    spec.loader.exec_module(module)
    return module


def load_model(device: str = "cpu", token: str | None = None) -> tuple[ModuleType, torch.nn.Module]:
    """linking_v1.load_model로 모델을 불러와요(sha256 대조 포함). (linking_v1 모듈, 모델)을 돌려줘요.

    받은 config.json이 서버 복사본(app/linking_v1/config.json)과 다르면 멈춰요. 기준값이 서로 달라지는 걸 막아요.
    """
    v1 = load_linking_v1(token)
    if getattr(v1, "BASE_REV", None) != BASE_REVISION:
        raise RuntimeError(f"linking_v1.py의 기반 모델 커밋이 달라요: {getattr(v1, 'BASE_REV', None)}")
    net, cfg = v1.load_model(device=device, revision=MODEL_REVISION, token=token)
    if cfg != load_config():
        raise RuntimeError("Hugging Face의 config.json이 server/app/linking_v1/config.json과 달라요.")
    return v1, net


@torch.no_grad()
def patch_features(
    net: torch.nn.Module, X: torch.Tensor, batch: int = 16
) -> tuple[torch.Tensor, list[torch.Tensor]]:
    """(N,3,322,322) → 정규화된 패치 특징 (N,529,768), 전역 벡터를 만들 요약(batch장씩). 백본은 한 번만 돌려요.

    요약층의 마지막 선형층(aggregator.linear, 가중치의 61%)은 아직 쓰지 않아요. 워커가 그 층을 나중에 읽어요(packed.py).
    """
    device = next(net.parameters()).device
    patches, summaries = [], []
    for start in range(0, len(X), batch):
        pf, cls = net.backbone(X[start : start + batch].to(device))
        summaries.append(net.aggregator.agg((pf, cls)))
        patches.append(F.normalize(pf.flatten(2).transpose(1, 2), dim=2).cpu())
    return torch.cat(patches), summaries


@torch.no_grad()
def global_vectors(net: torch.nn.Module, summaries: list[torch.Tensor]) -> torch.Tensor:
    """patch_features의 요약 → 정규화된 전역 벡터 (N,D). 나눠 계산해도 net.aggregator를 한 번에 돌린 값과 같아요."""
    return torch.cat([F.normalize(net.aggregator.linear(summary), dim=1).cpu() for summary in summaries])


def features(net: torch.nn.Module, X: torch.Tensor, batch: int = 16) -> tuple[torch.Tensor, torch.Tensor]:
    """(N,3,322,322) → 정규화된 패치 특징 (N,529,768), 정규화된 전역 벡터 (N,D)."""
    patches, summaries = patch_features(net, X, batch)
    return patches, global_vectors(net, summaries)


@torch.no_grad()
def pair_scores(P: torch.Tensor, M: torch.Tensor, pairs: list[tuple[int, int]], batch: int = 64) -> np.ndarray:
    """고른 쌍만 같은 환경 점수(사람 조각을 뺀 양방향 chamfer 평균)를 계산해요. linking_v1.same_env_scores와 같은 값이에요."""
    out = []
    for start in range(0, len(pairs), batch):
        chunk = pairs[start : start + batch]
        ia = torch.tensor([i for i, _ in chunk])
        ib = torch.tensor([j for _, j in chunk])
        A, B, ma, mb = P[ia], P[ib], M[ia], M[ib]
        S = torch.bmm(A, B.transpose(1, 2))  # (k, 529, 529)
        S = S.masked_fill(mb[:, None, :], -2).masked_fill(ma[:, :, None], -2)
        va, vb = (~ma).float(), (~mb).float()
        ab = (S.max(2).values * va).sum(1) / va.sum(1).clamp(min=1)
        ba = (S.max(1).values.clamp(min=-1) * vb).sum(1) / vb.sum(1).clamp(min=1)
        out.append(0.5 * (ab + ba))
    return torch.cat(out).numpy() if out else np.zeros(0)
