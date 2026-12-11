"""잇기 모델 분석(KAN-44). 분석 워커에서 가짜 분석(find_fake_candidates) 대신 써요.

설정 LINKING_ENGINE으로 골라요.
    fake  (기본) 촬영 시각만 보는 가짜 분석. 모델이 없는 곳(테스트, CI, 노트북, inline 모드)에서 써요.
    model 잇기 모델 v1(MegaLoc + LoRA, app/linking_v1). 분석 워커(ANALYSIS_RUNNER=worker)에서만 써요.

모델 분석 순서 (app/linking_v1/pipeline.py, ml/linking/v1/pipeline.py와 같은 파일):

    1. 각자 사진을 촬영 시각으로 사건으로 나눠요(120분 넘게 비면 끊어요).
    2. 두 사람 사건이 앞뒤 30분 안에서 겹치는 곳만 비교 묶음으로 만들어요. 겹치지 않는 사진은 내려받지도 않아요.
    3. 묶음 안 사진만 Storage에서 받아 특징을 뽑아요(322x322). 사람 마스크가 있으면 같이 받아 사람 조각을 빼요(KAN-45).
    4. 사진마다 전역 벡터가 가장 비슷한 10장만 같은 환경 점수로 정밀 비교해요.
    5. 직접(0.611 초과), 다리(0.631 초과)로 이어진 묶음 중 두 사람 사진이 모두 있는 것 → 후보(same_scene)
       자동으로 안 이어졌지만 서로 1등인 쌍(확인 질문) → 남는 자리에 사진 2장 후보로

후보 순서: 묶음 안 두 사람 사이 가장 높은 점수 순. 고르기는 가짜 분석과 같은 pick_by_month(최대 24, 달마다 1 → 2 → 점수 순).
확인 질문 후보는 자동 연결 후보를 다 고른 뒤 남는 자리에만 넣어요(모델이 자신 없는 짝이라 먼저 보여 주지 않아요).
"""

import io
import logging
import threading
from collections.abc import Callable, Iterable, Iterator, Sequence
from dataclasses import dataclass
from datetime import timedelta
from itertools import combinations
from typing import TYPE_CHECKING, Protocol

import numpy as np
from PIL import Image

from app.config import Settings, get_settings
from app.linking_v1 import pipeline
from app.person_mask import open_person_mask

if TYPE_CHECKING:
    from app.analysis import CandidateDraft, SubmittedPhoto

logger = logging.getLogger(__name__)


class Prepared(Protocol):
    """특징을 뽑은 사진 묶음. glob은 사진별 정규화된 전역 벡터(N x D)."""

    glob: np.ndarray

    def score(self, pairs: list[tuple[int, int]]) -> np.ndarray: ...


# 사진 한 장과 사람 마스크(흑백, 사람=흰색). 마스크가 없으면 None이에요(KAN-45).
ImageWithMask = tuple[Image.Image, Image.Image | None]


class LinkingEngine(Protocol):
    def prepare(self, images: Iterable[ImageWithMask]) -> Prepared:
        """(사진, 사람 마스크)를 하나씩 받아 특징을 뽑아요. 메모리를 아끼려고 다 쓴 사진은 바로 닫아요."""
        ...


@dataclass
class _TorchPrepared:
    patches: object  # torch.Tensor (N, 529, 768)
    masks: object  # torch.Tensor (N, 529) bool
    glob: np.ndarray

    def score(self, pairs: list[tuple[int, int]]) -> np.ndarray:
        from app.linking_v1.model import pair_scores

        return pair_scores(self.patches, self.masks, pairs)


class TorchLinkingEngine:
    """잇기 모델 v1. 워커가 처음 한 번 불러서 메모리에 두고 작업마다 써요(약 1GB).

    불러오기와 전처리는 Hugging Face의 linking_v1.py(load_model, preprocess)를 그대로 써요(app/linking_v1/model.py).
    """

    def __init__(self, device: str = "cpu", threads: int = 0, token: str | None = None):
        import torch

        from app.linking_v1 import model

        if threads > 0:
            torch.set_num_threads(threads)
        self._model = model
        self._torch = torch
        self.v1, self.net = model.load_model(device=device, token=token)

    @classmethod
    def from_loaded(cls, v1, net) -> "TorchLinkingEngine":
        """이미 불러온 linking_v1 모듈과 모델로 만들어요(검증 스크립트가 데모 경로와 같은 모델을 쓰려고)."""
        import torch

        from app.linking_v1 import model

        engine = cls.__new__(cls)
        engine._model, engine._torch, engine.v1, engine.net = model, torch, v1, net
        return engine

    def preprocess(self, image: Image.Image, person_mask: Image.Image | None = None):
        """linking_v1.preprocess 그대로. 마스크 조각(14x14)의 절반 넘게 사람이면 그 조각을 점수에서 빼요."""
        return self.v1.preprocess(image, person_mask=person_mask)

    def prepare(self, images: Iterable[ImageWithMask]) -> Prepared:
        items = []
        for image, mask in images:  # 1280px 사진 120장을 한꺼번에 들고 있지 않게 하나씩 줄여요(약 450MB 아낌).
            items.append(self.preprocess(image, mask))
            image.close()
            if mask is not None:
                mask.close()
        if not items:
            return _TorchPrepared(None, None, np.zeros((0, 1)))
        X = self._torch.stack([x for x, _ in items])
        M = self._torch.stack([m for _, m in items])
        patches, glob = self._model.features(self.net, X)
        return _TorchPrepared(patches, M, glob.numpy())


_engine: LinkingEngine | None = None
_engine_lock = threading.Lock()


def set_linking_engine(engine: LinkingEngine | None) -> None:
    """테스트가 가짜 엔진을 끼울 때 써요."""
    global _engine
    _engine = engine


def get_linking_engine(settings: Settings) -> LinkingEngine:
    """처음 부를 때 모델을 불러요(수십 초). 워커는 시작할 때 미리 불러 둬요(preload)."""
    global _engine
    with _engine_lock:
        if _engine is None:
            token = settings.hf_token.get_secret_value() if settings.hf_token else None
            _engine = TorchLinkingEngine(settings.linking_device, settings.linking_threads, token)
        return _engine


def preload(settings: Settings) -> None:
    """워커 시작 때 모델을 미리 불러요. 가중치를 못 받거나 sha256이 다르면 여기서 멈춰요."""
    if settings.linking_engine == "model":
        logger.info("잇기 모델 v1(약 920MB)을 불러와요. 이미지에 들어 있으면 받지 않고 디스크에서 읽어요.")
        get_linking_engine(settings)
        logger.info("잇기 모델 v1 준비 끝")


# --- 분석 ---

CandidateFinder = Callable[[list["SubmittedPhoto"]], list["CandidateDraft"]]


def minutes(photo: "SubmittedPhoto") -> float | None:
    return photo.captured_at.timestamp() / 60 if photo.captured_at is not None else None


def open_image(data: bytes) -> Image.Image | None:
    try:
        image = Image.open(io.BytesIO(data))
        image.load()
        return image
    except Exception:  # 깨진 파일 한 장 때문에 분석 전체가 실패하지 않게 그 사진만 빼요.
        return None


def find_model_candidates(
    photos: Sequence["SubmittedPhoto"],
    load: Callable[[str], bytes],
    engine: LinkingEngine,
    cfg: dict | None = None,
) -> list["CandidateDraft"]:
    """모델로 후보를 찾아요. load(storage_path) → 사진 바이트. 고르기(pick_by_month)까지 해서 돌려줘요."""
    from app.analysis import EVENT_TIMEZONE, CandidateDraft, pick_by_month

    cfg = cfg or pipeline.load_config()
    pc = cfg["pipeline"]
    timed = [p for p in photos if p.captured_at is not None and p.storage_path]
    users = sorted({p.user_id for p in timed})

    # 1, 2. 두 사람씩(베타는 방에 2명이라 한 번) 시간이 겹치는 비교 묶음을 만들고, 묶음에 든 사진만 모아요.
    pairs_of_users = []
    needed: dict[str, int] = {}
    for first, second in combinations(users, 2):
        group = [p for p in timed if p.user_id in (first, second)]
        items = [pipeline.Photo(p.photo_id, "a" if p.user_id == first else "b", minutes(p)) for p in group]
        pools = pipeline.make_pools(items, pc["event_gap_min"], pc["cross_tolerance_min"])
        if not pools:
            continue
        pairs_of_users.append(group)
        for members in pools.values():
            for index in members:
                needed.setdefault(group[index].photo_id, len(needed))
    if not needed:
        return []

    # 3. 필요한 사진만 하나씩 받아 특징을 뽑아요.
    by_id = {p.photo_id: p for p in timed}
    rows: dict[str, int] = {}

    def images() -> Iterator[ImageWithMask]:
        for photo_id in needed:
            image = open_image(load(by_id[photo_id].storage_path))
            if image is None:
                logger.warning("사진 %s를 열지 못해 분석에서 뺐어요.", photo_id)
                continue
            rows[photo_id] = len(rows)
            yield image, load_mask(photo_id)

    def load_mask(photo_id: str) -> Image.Image | None:
        path = by_id[photo_id].person_mask_path
        if not path:
            return None
        try:
            mask = open_person_mask(load(path))
        except Exception:  # 마스크를 못 받아도 사진은 마스크 없이 분석해요.
            mask = None
        if mask is None:
            logger.warning("사진 %s의 사람 마스크를 읽지 못해 마스크 없이 분석해요.", photo_id)
        return mask

    prepared = engine.prepare(images())
    if not rows:
        return []

    # 4, 5. 사람 쌍마다 pipeline.link로 잇기.
    moments: list[tuple[float, CandidateDraft]] = []
    asks: list[tuple[float, CandidateDraft]] = []
    for group in pairs_of_users:
        group = [p for p in group if p.photo_id in rows]
        items = [pipeline.Photo(p.photo_id, "a" if p.user_id == group[0].user_id else "b", minutes(p)) for p in group]
        owners = [item.owner for item in items]
        if owners.count("a") == 0 or owners.count("b") == 0:
            continue
        index_rows = [rows[p.photo_id] for p in group]
        glob = prepared.glob[index_rows]
        scores: dict[tuple[str, str], float] = {}

        def score_fn(pairs, group=group, index_rows=index_rows, scores=scores):
            values = prepared.score([(index_rows[i], index_rows[j]) for i, j in pairs]) if pairs else np.zeros(0)
            for (i, j), value in zip(pairs, values):
                scores[(group[i].photo_id, group[j].photo_id)] = scores[(group[j].photo_id, group[i].photo_id)] = float(value)
            return values

        result = pipeline.link(items, glob, score_fn, cfg)
        info = {p.photo_id: p for p in group}
        for moment in result.moments:
            ids = moment["photos"]
            cross = [
                scores.get((x, y), -1.0)
                for x, y in combinations(ids, 2)
                if info[x].user_id != info[y].user_id
            ]
            moments.append((max(cross, default=-1.0), _draft(ids, info, "same_scene", CandidateDraft, EVENT_TIMEZONE)))
        for x, y, value in result.ask:
            asks.append((value, _draft([x, y], info, "same_scene", CandidateDraft, EVENT_TIMEZONE)))

    moments.sort(key=lambda item: -item[0])
    asks.sort(key=lambda item: -item[0])
    picked = pick_by_month([draft for _, draft in moments])
    from app.models import MAX_CANDIDATES

    if len(picked) < MAX_CANDIDATES:
        picked += pick_by_month([draft for _, draft in asks], limit=MAX_CANDIDATES - len(picked))
    return picked


def _draft(ids, info, kind, draft_cls, tz):
    ordered = sorted(ids, key=lambda pid: info[pid].captured_at)
    by_user: dict[str, list] = {}
    for pid in ordered:
        by_user.setdefault(info[pid].user_id, []).append(info[pid].captured_at)
    gap = min(
        (abs(a - b) for first, second in combinations(by_user.values(), 2) for a in first for b in second),
        default=timedelta(0),
    )
    return draft_cls(
        photo_ids=ordered,
        event_date=info[ordered[0]].captured_at.astimezone(tz).date(),
        time_gap_minutes=int(gap.total_seconds() // 60),
        match_kind=kind,
    )


def model_finder(settings: Settings | None = None) -> CandidateFinder:
    """LINKING_ENGINE=model일 때 run_analysis가 쓰는 후보 찾기. 사진은 Storage에서 받아요."""
    from app.storage import _cached_storage

    settings = settings or get_settings()
    key = settings.supabase_service_role_key.get_secret_value() if settings.supabase_service_role_key else ""
    if not settings.supabase_url or not key:
        raise RuntimeError("SUPABASE_URL이나 SUPABASE_SERVICE_ROLE_KEY가 비어 있어 워커가 사진을 받을 수 없어요.")
    engine = get_linking_engine(settings)
    storage = _cached_storage(settings.supabase_url, key, settings.photo_bucket)
    return lambda photos: find_model_candidates(photos, storage.download, engine)
