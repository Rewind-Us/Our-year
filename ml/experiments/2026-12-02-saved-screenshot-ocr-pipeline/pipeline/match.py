#!/usr/bin/env python3
"""두 사람의 그룹 중심을 비교해 비슷한 버킷 후보를 찾는다.

group.py가 만든 groups.json과 embeddings.npy를 사람별로 받는다.
그룹 중심(멤버 임베딩의 평균, L2 정규화)끼리 코사인 유사도를 계산하고,
--threshold 이상인 짝을 유사도 내림차순 JSONL로 출력한다.

사용 예:
    python3 match.py a/groups.json a/embeddings.npy \
        b/groups.json b/embeddings.npy --threshold 0.8
"""

import argparse
import json
import sys
from typing import Any

import numpy as np


def load_groups(path: str) -> list[dict[str, Any]]:
    with open(path, "r", encoding="utf-8") as handle:
        data = json.load(handle)

    if isinstance(data, list):
        groups = data
    elif isinstance(data, dict):
        groups = data.get("groups", [])
    else:
        raise ValueError(f"{path}: groups.json 형식이 아닙니다.")

    if not isinstance(groups, list):
        raise ValueError(f"{path}: groups가 배열이 아닙니다.")

    for group in groups:
        if not isinstance(group, dict):
            raise ValueError(f"{path}: 그룹 항목이 객체가 아닙니다.")
        if "indices" not in group:
            raise ValueError(
                f"{path}: 그룹 {group.get('id', '?')}에 indices가 없습니다. "
                "group.py로 다시 만들어 주세요."
            )

    return groups


def load_embeddings(path: str) -> np.ndarray:
    vectors = np.load(path)
    if vectors.ndim == 1:
        vectors = vectors.reshape(1, -1) if vectors.size else vectors.reshape(0, 0)
    return np.asarray(vectors, dtype=np.float32)


def group_centroid(vectors: np.ndarray, group: dict[str, Any]) -> np.ndarray:
    indices = np.asarray(group["indices"], dtype=int)
    if indices.size == 0:
        raise ValueError(f"그룹 {group.get('id', '?')}에 멤버가 없습니다.")
    if np.any(indices < 0) or np.any(indices >= vectors.shape[0]):
        raise ValueError(
            f"그룹 {group.get('id', '?')}의 indices가 임베딩 범위를 벗어났습니다."
        )

    centroid = vectors[indices].mean(axis=0)
    norm = np.linalg.norm(centroid)
    return centroid / norm if norm > 0 else centroid


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="두 사람의 그룹 중심을 코사인 유사도로 비교한다."
    )
    parser.add_argument("a_groups", help="첫 번째 사람의 groups.json")
    parser.add_argument("a_embeddings", help="첫 번째 사람의 embeddings.npy")
    parser.add_argument("b_groups", help="두 번째 사람의 groups.json")
    parser.add_argument("b_embeddings", help="두 번째 사람의 embeddings.npy")
    parser.add_argument(
        "--threshold",
        type=float,
        default=0.8,
        help="코사인 유사도 임계값 (기본: 0.8)",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()

    if not -1.0 <= args.threshold <= 1.0:
        raise SystemExit("--threshold는 -1과 1 사이여야 합니다.")

    a_groups = load_groups(args.a_groups)
    b_groups = load_groups(args.b_groups)
    a_vectors = load_embeddings(args.a_embeddings)
    b_vectors = load_embeddings(args.b_embeddings)

    if not a_groups or not b_groups:
        print("비교할 그룹이 없습니다.", file=sys.stderr)
        return

    if a_vectors.shape[1] != b_vectors.shape[1]:
        raise SystemExit(
            "두 임베딩의 차원이 다릅니다: "
            f"{a_vectors.shape[1]} vs {b_vectors.shape[1]}"
        )

    a_centroids = [group_centroid(a_vectors, group) for group in a_groups]
    b_centroids = [group_centroid(b_vectors, group) for group in b_groups]

    pairs: list[dict[str, Any]] = []
    for index_a, group_a in enumerate(a_groups):
        for index_b, group_b in enumerate(b_groups):
            similarity = float(np.dot(a_centroids[index_a], b_centroids[index_b]))
            similarity = max(-1.0, min(1.0, similarity))
            if similarity < args.threshold:
                continue

            pairs.append(
                {
                    "similarity": round(similarity, 4),
                    "a": {
                        "group_id": group_a.get("id", f"a{index_a + 1}"),
                        "files": group_a.get("files", []),
                        "text": group_a.get("representative_text", ""),
                        "size": group_a.get("size", len(group_a["indices"])),
                    },
                    "b": {
                        "group_id": group_b.get("id", f"b{index_b + 1}"),
                        "files": group_b.get("files", []),
                        "text": group_b.get("representative_text", ""),
                        "size": group_b.get("size", len(group_b["indices"])),
                    },
                }
            )

    pairs.sort(
        key=lambda pair: (
            -pair["similarity"],
            pair["a"]["group_id"],
            pair["b"]["group_id"],
        )
    )

    for pair in pairs:
        print(json.dumps(pair, ensure_ascii=False))

    print(
        f"{len(pairs)}개 짝 (threshold={args.threshold})",
        file=sys.stderr,
    )


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, EOFError) as exc:
        print(f"오류: {exc}", file=sys.stderr)
        raise SystemExit(1)
