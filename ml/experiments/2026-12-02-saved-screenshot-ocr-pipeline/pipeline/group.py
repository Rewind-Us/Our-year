#!/usr/bin/env python3
"""clean.jsonl을 임베딩하고 문장 단위로 묶는다.

맥미니 서버에서 실행한다. 모델은 intfloat/multilingual-e5-small을 사용하며,
문서에는 E5 규칙에 맞춰 "query: " 접두어를 붙인다.

사용 예:
    python3 group.py clean.jsonl --threshold 0.25
"""

import argparse
import json
import sys
from typing import Any

import numpy as np
from sentence_transformers import SentenceTransformer
from sklearn.cluster import AgglomerativeClustering


def load_clean(path: str) -> tuple[list[dict[str, Any]], int]:
    """clean.jsonl에서 skip이 아닌 항목만 읽는다."""
    items: list[dict[str, Any]] = []
    skipped = 0

    with open(path, "r", encoding="utf-8") as handle:
        for line_no, line in enumerate(handle, 1):
            line = line.strip()
            if not line:
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError as exc:
                print(
                    f"경고: {path}:{line_no} JSON 파싱 실패 ({exc})",
                    file=sys.stderr,
                )
                continue

            if not isinstance(row, dict):
                print(
                    f"경고: {path}:{line_no} JSON 객체가 아니어서 건너뜁니다.",
                    file=sys.stderr,
                )
                continue

            if row.get("skip"):
                skipped += 1
                continue

            text = str(row.get("text") or "").strip()
            if not text:
                skipped += 1
                continue

            chunks = [str(c).strip() for c in (row.get("chunks") or []) if str(c).strip()]
            items.append(
                {
                    "file": str(row.get("file") or f"line{line_no}"),
                    "text": text,
                    "chunks": chunks or [text],
                }
            )

    return items, skipped


def embed_texts(
    docs: list[list[str]], model_name: str, batch_size: int
) -> np.ndarray:
    """화면마다 조각(chunks)을 임베딩하고 평균해 정규화한다.

    글자 수로 자르지 않으므로 모델 입력 한도를 넘는 화면은 여러 조각으로 들어온다.
    "query: " 접두어는 E5 계열 모델에만 붙인다.
    """
    model = SentenceTransformer(model_name)
    prefix = "query: " if "e5" in model_name.lower() else ""
    flat = [prefix + chunk for chunks in docs for chunk in chunks]
    owner = [i for i, chunks in enumerate(docs) for _ in chunks]
    vectors = model.encode(
        flat,
        batch_size=batch_size,
        normalize_embeddings=True,
        convert_to_numpy=True,
        show_progress_bar=False,
    )
    out = np.zeros((len(docs), vectors.shape[1]), dtype=np.float32)
    np.add.at(out, np.asarray(owner), vectors)
    out /= np.linalg.norm(out, axis=1, keepdims=True).clip(min=1e-12)
    return out


def cluster_vectors(vectors: np.ndarray, threshold: float) -> np.ndarray:
    """코사인 거리 기준 AgglomerativeClustering 레이블을 반환한다."""
    count = vectors.shape[0]
    if count == 0:
        return np.empty(0, dtype=int)
    if count == 1:
        return np.zeros(1, dtype=int)

    clusterer = AgglomerativeClustering(
        n_clusters=None,
        distance_threshold=threshold,
        metric="cosine",
        linkage="average",
    )
    return clusterer.fit_predict(vectors)


def build_groups(
    items: list[dict[str, Any]], vectors: np.ndarray, labels: np.ndarray
) -> list[dict[str, Any]]:
    """레이블별로 파일, 대표 텍스트, 크기, 임베딩 인덱스를 만든다."""
    groups: list[dict[str, Any]] = []

    for label in sorted({int(value) for value in labels}):
        indices = np.where(labels == label)[0]
        if indices.size == 0:
            continue

        centroid = vectors[indices].mean(axis=0)
        norm = np.linalg.norm(centroid)
        if norm > 0:
            centroid = centroid / norm

        similarities = vectors[indices] @ centroid
        representative_index = int(indices[int(np.argmax(similarities))])

        groups.append(
            {
                "id": "",
                "files": [items[int(index)]["file"] for index in indices],
                "representative_text": items[representative_index]["text"],
                "size": int(indices.size),
                "indices": [int(index) for index in indices],
            }
        )

    # 큰 그룹부터, 같은 크기면 입력 순서대로.
    groups.sort(key=lambda group: (-group["size"], group["indices"][0]))
    for number, group in enumerate(groups, 1):
        group["id"] = f"g{number}"

    return groups


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="clean.jsonl을 임베딩하고 코사인 거리로 그룹핑한다."
    )
    parser.add_argument("input", help="preprocess.js가 만든 clean.jsonl")
    parser.add_argument(
        "--output",
        default="groups.json",
        help="그룹 결과 JSON 경로 (기본: groups.json)",
    )
    parser.add_argument(
        "--embeddings",
        default="embeddings.npy",
        help="임베딩 npy 경로 (기본: embeddings.npy)",
    )
    parser.add_argument(
        "--threshold",
        type=float,
        default=0.25,
        help="코사인 거리 임계값. 작을수록 엄격하게 묶는다 (기본: 0.25)",
    )
    parser.add_argument(
        "--model",
        default="intfloat/multilingual-e5-small",
        help="sentence-transformers 모델 이름",
    )
    parser.add_argument(
        "--batch-size",
        type=int,
        default=32,
        help="임베딩 배치 크기 (기본: 32)",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()

    if args.threshold < 0:
        raise SystemExit("--threshold는 0 이상이어야 합니다.")
    if args.batch_size < 1:
        raise SystemExit("--batch-size는 1 이상이어야 합니다.")

    items, skipped = load_clean(args.input)

    if items:
        vectors = embed_texts(
            [item["chunks"] for item in items],
            model_name=args.model,
            batch_size=args.batch_size,
        )
    else:
        vectors = np.zeros((0, 0), dtype=np.float32)

    np.save(args.embeddings, vectors)

    labels = cluster_vectors(vectors, args.threshold)
    groups = build_groups(items, vectors, labels)

    payload = {
        "model": args.model,
        "threshold": args.threshold,
        "count": len(groups),
        "groups": groups,
    }

    with open(args.output, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, ensure_ascii=False, indent=2)
        handle.write("\n")

    print(
        f"{len(items)}개 문서(스킵 {skipped}개) -> {len(groups)}개 그룹 "
        f"(threshold={args.threshold})",
        file=sys.stderr,
    )
    print(f"그룹: {args.output} / 임베딩: {args.embeddings}", file=sys.stderr)


if __name__ == "__main__":
    main()
