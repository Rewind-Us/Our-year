"""서버 경로 점수가 모델 카드 데모 경로와 같은지 ETH3D 공개 사진으로 확인해요(KAN-44 완료 기준).

모델 카드(Hugging Face Damisoda/our-year-linking-v1)의 "실제 실행 결과"와 같은 ETH3D 사진을 써요.
사진은 ETH3D 사이트에서 받아 저장소 밖(기본 ~/.cache/our-year-eth3d)에 두고, 저장소에는 넣지 않아요.

    cd server
    python -m pip install -r requirements.txt -r requirements-model.txt py7zr
    python -m scripts.linking_verify_eth3d                 # courtyard, electro 사진 4장(받기 약 0.8GB)
    python -m scripts.linking_verify_eth3d --with-facade   # facade 1장 더(받기 1.1GB 더), 모델 카드의 5장 그대로

비교하는 것
    A. 데모 경로   linking_v1.preprocess → patch_features → same_env_scores (모델 카드 사용법 그대로, N x N)
    B. 서버 경로   같은 사진 파일 → 워커 엔진(TorchLinkingEngine.prepare) → pair_scores (쌍마다)
    C. 저장본 경로 서버가 저장하는 1280px 축소본(app/image_resize.shrink_image)을 B와 같이
    D. 모델 카드 표 (소수 셋째 자리, 5장일 때)
    E. 후보 찾기   C의 사진을 두 사람이 같은 시각에 찍었다고 두고 find_model_candidates 전체

통과 기준: A와 B의 차이 0.001 이하(KAN-44 완료 기준). C는 서버가 사진을 다시 저장하며 생기는 차이라 참고로 보여 줘요.
"""

import argparse
import io
import sys
from datetime import UTC, datetime, timedelta
from itertools import combinations
from pathlib import Path

ARCHIVE_URL = "https://www.eth3d.net/data/{scene}_dslr_jpg.7z"
PHOTOS = [
    ("courtyard", "DSC_0286.JPG"),
    ("courtyard", "DSC_0287.JPG"),
    ("electro", "DSC_9257.JPG"),
    ("electro", "DSC_9258.JPG"),
    ("facade", "DSC_0324.JPG"),
]
# 모델 카드 "실제 실행 결과" 점수 행렬(5장, 소수 셋째 자리)
CARD = [
    [1.000, 0.913, 0.457, 0.460, 0.557],
    [0.913, 1.000, 0.447, 0.454, 0.536],
    [0.457, 0.447, 1.000, 0.837, 0.428],
    [0.460, 0.454, 0.837, 1.000, 0.421],
    [0.557, 0.536, 0.428, 0.421, 1.000],
]
LIMIT = 0.001


def download(url: str, target: Path) -> None:
    import httpx

    if target.exists():
        return
    partial = target.with_suffix(".part")
    print(f"받는 중: {url}")
    with httpx.stream("GET", url, follow_redirects=True, timeout=60) as response:
        response.raise_for_status()
        total = int(response.headers.get("content-length", 0))
        done = 0
        with open(partial, "wb") as file:
            for chunk in response.iter_bytes(1 << 20):
                file.write(chunk)
                done += len(chunk)
                if total:
                    print(f"\r  {done / 1e6:7.0f} / {total / 1e6:.0f} MB", end="", flush=True)
    print()
    partial.rename(target)


def extract(archive: Path, name: str, out: Path) -> Path:
    try:
        import py7zr
    except ImportError:
        sys.exit("py7zr가 필요해요: python -m pip install py7zr")
    target = out / name
    if target.exists():
        return target
    with py7zr.SevenZipFile(archive) as z:
        matches = [n for n in z.getnames() if n.replace("\\", "/").endswith("/" + name)]
    if not matches:
        sys.exit(f"{archive.name} 안에서 {name}을 찾지 못했어요.")
    with py7zr.SevenZipFile(archive) as z:
        z.extract(path=out / "_x", targets=[matches[0]])
    (out / "_x" / matches[0]).rename(target)
    return target


def fetch_photos(data_dir: Path, with_facade: bool) -> list[Path]:
    data_dir.mkdir(parents=True, exist_ok=True)
    paths = []
    for scene, name in PHOTOS:
        if scene == "facade" and not with_facade:
            continue
        archive = data_dir / f"{scene}_dslr_jpg.7z"
        download(ARCHIVE_URL.format(scene=scene), archive)
        paths.append(extract(archive, name, data_dir / scene))
    return paths


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--data-dir", type=Path, default=Path.home() / ".cache" / "our-year-eth3d")
    parser.add_argument("--with-facade", action="store_true", help="facade 사진까지 5장(모델 카드와 같은 사진)")
    parser.add_argument("--threads", type=int, default=0)
    args = parser.parse_args()

    import numpy as np
    import torch
    from PIL import Image

    from app.analysis import SubmittedPhoto
    from app.image_resize import shrink_image
    from app.linking import TorchLinkingEngine, find_model_candidates
    from app.linking_v1 import model

    if args.threads > 0:
        torch.set_num_threads(args.threads)
    paths = fetch_photos(args.data_dir, args.with_facade)
    labels = [f"{p.parent.name} {p.stem[4:]}" for p in paths]
    n = len(paths)
    pairs = list(combinations(range(n), 2))

    print("모델 불러오기(Hugging Face, sha256 대조)...")
    v1, net = model.load_model("cpu")
    engine = TorchLinkingEngine.from_loaded(v1, net)

    # A. 데모 경로(모델 카드 사용법)
    items = [v1.preprocess(str(p)) for p in paths]
    X = torch.stack([x for x, _ in items])
    M = torch.stack([m for _, m in items])
    S_demo = v1.same_env_scores(v1.patch_features(net, X), M)

    # B. 서버 경로, 같은 파일
    S_server = engine.prepare((Image.open(p), None) for p in paths).score(pairs)

    # C. 서버 저장본(1280px 축소본)
    stored = {p: shrink_image(p.read_bytes(), "image/jpeg", 1280) for p in paths}
    S_stored = engine.prepare((Image.open(io.BytesIO(stored[p])), None) for p in paths).score(pairs)

    print()
    print(f"{'사진 쌍':<34} {'A 데모':>8} {'B 서버':>8} {'C 저장본':>8}" + (f" {'D 카드':>7}" if n == 5 else ""))
    diff_b, diff_c, diff_card = 0.0, 0.0, 0.0
    for k, (i, j) in enumerate(pairs):
        a, b, c = float(S_demo[i, j]), float(S_server[k]), float(S_stored[k])
        diff_b, diff_c = max(diff_b, abs(a - b)), max(diff_c, abs(a - c))
        line = f"{labels[i] + ' - ' + labels[j]:<34} {a:8.4f} {b:8.4f} {c:8.4f}"
        if n == 5:
            diff_card = max(diff_card, abs(round(a, 3) - CARD[i][j]))
            line += f" {CARD[i][j]:7.3f}"
        print(line)

    # E. 후보 찾기 전체(같은 장면이 각각 한 후보가 되어야 해요)
    base = datetime(2026, 7, 4, 3, 0, tzinfo=UTC)
    photos = [
        SubmittedPhoto(labels[k], "a" if k % 2 == 0 else "b", base + timedelta(minutes=k), str(p))
        for k, p in enumerate(paths)
    ]
    drafts = find_model_candidates(photos, lambda path: stored[Path(path)], engine)

    print()
    print(f"A와 B 최대 차이: {diff_b:.6f}  (기준 {LIMIT} 이하)")
    print(f"A와 C 최대 차이: {diff_c:.6f}  (참고: 서버가 1280px로 다시 저장하며 생기는 차이)")
    if n == 5:
        print(f"모델 카드 표와 차이(셋째 자리): {diff_card:.3f}")
    print("후보:", [d.photo_ids for d in drafts])
    ok = diff_b <= LIMIT and (n != 5 or diff_card <= 0.001)
    print("통과" if ok else "실패")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
