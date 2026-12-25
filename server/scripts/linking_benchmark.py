"""잇기 모델 분석 시간 재기(KAN-44).

두 사람이 사진을 N장씩 낸 방 하나를 분석하는 데 걸리는 시간을 재요. 사진은 무늬를 그린 가짜 사진(긴 변 1280px JPEG)이라
개인 사진이 필요 없어요. 분석 제한 시간(ANALYSIS_TIMEOUT_SECONDS, 기본 600초)이 넉넉한지 볼 때 써요.

    cd server
    python -m scripts.linking_benchmark                 # 진짜 모델(처음엔 Hugging Face에서 약 920MB 받기), 60장 x 2명
    python -m scripts.linking_benchmark --photos 120 --threads 2

    # 가중치를 받을 수 없는 곳: 같은 구조의 무작위 가중치로 시간만 재요(계산량은 진짜 모델과 같아요).
    python -m scripts.linking_benchmark --random-weights 경로/megaloc_model.py

시간 배치(--spread)
    day   (기본) 두 사람 사진이 모두 같은 날 저녁에 몰린 최악의 경우. 모든 사진을 받고 특징을 뽑아요.
    year  한 해에 고루 퍼지고 절반만 시간이 겹치는 경우.
"""

import argparse
import importlib.util
import io
import random
import time
from datetime import UTC, datetime, timedelta

from PIL import Image, ImageDraw

from app import linking
from app.analysis import SubmittedPhoto


def fake_photo(seed: int) -> bytes:
    rng = random.Random(seed)
    image = Image.new("RGB", (1280, 960), tuple(rng.randrange(256) for _ in range(3)))
    draw = ImageDraw.Draw(image)
    for _ in range(40):
        x, y = rng.randrange(1280), rng.randrange(960)
        draw.rectangle((x, y, x + rng.randrange(40, 400), y + rng.randrange(40, 300)), fill=tuple(rng.randrange(256) for _ in range(3)))
    buffer = io.BytesIO()
    image.save(buffer, "JPEG", quality=85)
    return buffer.getvalue()


def make_album(per_person: int, spread: str):
    base = datetime(2026, 7, 4, 10, 0, tzinfo=UTC)
    files, photos = {}, []
    for user in ("a", "b"):
        for k in range(per_person):
            if spread == "day":
                captured = base + timedelta(minutes=k * 3 + (1 if user == "b" else 0))
            else:
                shift = 0 if (user == "a" or k % 2 == 0) else 600  # 친구 사진 절반은 10시간 어긋남
                captured = base + timedelta(days=k * 300 // per_person, minutes=shift)
            path = f"{user}/{k}.jpg"
            files[path] = fake_photo(hash((user, k)) & 0xFFFF)
            photos.append(SubmittedPhoto(f"{user}{k}", user, captured, path))
    return files, photos


class RandomEngine(linking.TorchLinkingEngine):
    """같은 구조(MegaLoc + LoRA 4블록), 무작위 가중치. Hugging Face에 못 갈 때 시간만 잴 때 써요."""

    def __init__(self, megaloc_code: str, threads: int):
        import numpy as np
        import torch
        from PIL import ImageOps

        from app.linking_v1 import model

        if threads > 0:
            torch.set_num_threads(threads)
        spec = importlib.util.spec_from_file_location("megaloc_model", megaloc_code)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        net = module.MegaLoc().eval().requires_grad_(False)

        class LoRA(torch.nn.Module):  # linking_v1.py의 LoRA와 같은 모양(rank 8)
            def __init__(self, base):
                super().__init__()
                self.base = base
                self.a = torch.nn.Linear(base.in_features, 8, bias=False)
                self.b = torch.nn.Linear(8, base.out_features, bias=False)

            def forward(self, x):
                return self.base(x) + 2.0 * self.b(self.a(x))

        for block in net.backbone.blocks[-4:]:
            block.attn.qkv = LoRA(block.attn.qkv)
        mean = torch.tensor([0.485, 0.456, 0.406]).view(3, 1, 1)
        std = torch.tensor([0.229, 0.224, 0.225]).view(3, 1, 1)

        def preprocess(image, person_mask=None):  # linking_v1.preprocess와 같은 순서(마스크 없음)
            image = ImageOps.exif_transpose(image).convert("RGB")
            image.thumbnail((1280, 1280), Image.LANCZOS)
            x = torch.from_numpy(np.asarray(image.resize((322, 322), Image.BICUBIC), dtype=np.float32) / 255)
            return (x.permute(2, 0, 1) - mean) / std, torch.zeros(529, dtype=torch.bool)

        self._model, self._torch, self.net = model, torch, net
        self.v1 = type("V1", (), {"preprocess": staticmethod(preprocess)})


class TimedEngine:
    def __init__(self, engine):
        self.engine = engine
        self.seconds = 0.0
        self.images = 0

    def prepare(self, images, needs_glob=True):
        start = time.perf_counter()
        prepared = self.engine.prepare(images, needs_glob)
        self.seconds += time.perf_counter() - start
        self.images += len(prepared.patches)
        return TimedPrepared(prepared)


class TimedPrepared:
    def __init__(self, prepared):
        self.prepared = prepared
        self.seconds = 0.0
        self.pairs = 0
        TimedPrepared.last = self

    @property
    def glob(self):
        return self.prepared.glob

    def score(self, pairs):
        start = time.perf_counter()
        values = self.prepared.score(pairs)
        self.seconds += time.perf_counter() - start
        self.pairs += len(pairs)
        return values


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--photos", type=int, default=60, help="한 사람이 낸 사진 수(기본 60)")
    parser.add_argument("--spread", choices=["day", "year"], default="day")
    parser.add_argument("--threads", type=int, default=0, help="CPU 스레드 수(0이면 torch 기본값)")
    parser.add_argument("--random-weights", metavar="megaloc_model.py", help="가중치 없이 같은 구조로 시간만 재기")
    args = parser.parse_args()

    import torch

    start = time.perf_counter()
    if args.random_weights:
        engine = RandomEngine(args.random_weights, args.threads)
    else:
        engine = linking.TorchLinkingEngine("cpu", args.threads)
    load_seconds = time.perf_counter() - start

    files, photos = make_album(args.photos, args.spread)
    timed = TimedEngine(engine)
    start = time.perf_counter()
    drafts = linking.find_model_candidates(photos, files.__getitem__, timed)
    total = time.perf_counter() - start
    scored = getattr(TimedPrepared, "last", None)

    print(f"torch {torch.__version__}, 스레드 {torch.get_num_threads()}, 가중치 {'무작위' if args.random_weights else '진짜 v1'}")
    print(f"모델 불러오기          {load_seconds:6.1f}초 (워커 시작 때 한 번)")
    print(f"사진 {args.photos}장 x 2명, 배치 {args.spread}")
    print(f"  사진 열기+특징 뽑기  {timed.seconds:6.1f}초 ({timed.images}장, 장당 {timed.seconds / max(timed.images, 1) * 1000:.0f}ms)")
    if scored:
        print(f"  같은 환경 점수       {scored.seconds:6.1f}초 ({scored.pairs}쌍)")
    print(f"  분석 전체            {total:6.1f}초, 후보 {len(drafts)}개")


if __name__ == "__main__":
    main()
