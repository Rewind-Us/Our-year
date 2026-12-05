"""Run the two pinned NIMA LiteRT models on local images."""

from __future__ import annotations

import argparse
import hashlib
from pathlib import Path
import shutil
import tempfile
from urllib.request import urlopen


REPOSITORY = "litert-community/NIMA-LiteRT"
REVISION = "5e27e756cf38d2e738ee0c7c5d6f1c43f2073038"
MODEL_DIR = Path(__file__).with_name("models")
WEIGHTS = {
    "technical": ("nima_technical_fp16.tflite", "34fe245d9b6ae14f48cc1b0e276b93d18b905083dafe24f502e862dd8b81f0fa"),
    "aesthetic": ("nima_aesthetic_fp16.tflite", "a5051a0fcced735682735e3e0fd58ee54c83ed664282a003f52235b3dbcb9320"),
}


def matches(path: Path, expected: str) -> bool:
    if not path.is_file():
        return False
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest() == expected


def download_models(directory: Path) -> None:
    """Download fixed, verified weights once. Existing valid files can be reused."""
    directory.mkdir(parents=True, exist_ok=True)
    for filename, digest in WEIGHTS.values():
        destination = directory / filename
        if matches(destination, digest):
            continue
        url = f"https://huggingface.co/{REPOSITORY}/resolve/{REVISION}/{filename}"
        with tempfile.TemporaryDirectory(dir=directory) as temporary:
            downloaded = Path(temporary) / filename
            with urlopen(url, timeout=45) as response, downloaded.open("wb") as out:
                shutil.copyfileobj(response, out)
            if not matches(downloaded, digest):
                raise ValueError(f"NIMA 가중치의 체크섬이 일치하지 않아요: {filename}")
            downloaded.replace(destination)


class Nima:
    def __init__(self, directory: Path = MODEL_DIR):
        self.directory = directory
        self.models = None

    def _load(self) -> None:
        from ai_edge_litert.interpreter import Interpreter

        models = {}
        for name, (filename, digest) in WEIGHTS.items():
            path = self.directory / filename
            if not matches(path, digest):
                raise ValueError(f"가중치가 없거나 손상됐어요: {path.name}. python -m ml.picking.nima 를 실행해 주세요.")
            interpreter = Interpreter(model_path=str(path), num_threads=2)
            interpreter.allocate_tensors()
            models[name] = (interpreter, interpreter.get_input_details()[0]["index"],
                            interpreter.get_output_details()[0]["index"])
        self.models = models

    def score(self, rgb) -> tuple[float, float]:
        import numpy as np
        from PIL import Image

        if self.models is None:
            self._load()
        image = rgb.resize((224, 224), Image.Resampling.BILINEAR)
        pixels = (np.asarray(image, dtype=np.float32) / np.float32(127.5) - 1)[None]
        scores = []
        for name in ("technical", "aesthetic"):
            interpreter, input_index, output_index = self.models[name]
            interpreter.set_tensor(input_index, pixels)
            interpreter.invoke()
            probabilities = interpreter.get_tensor(output_index).reshape(-1)
            if (probabilities.shape != (10,) or not np.isfinite(probabilities).all()
                    or (probabilities < 0).any() or not np.isclose(probabilities.sum(), 1, atol=0.01)):
                raise ValueError(f"NIMA {name} 모델이 올바르지 않은 점수를 반환했어요.")
            probabilities = probabilities.astype(np.float64)
            scores.append(float(np.dot(probabilities, np.arange(1, 11)) / probabilities.sum()))
        return scores[0], scores[1]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Hugging Face에서 Year Book NIMA 가중치 두 개를 받아요.")
    parser.add_argument("--model-dir", type=Path, default=MODEL_DIR)
    args = parser.parse_args()
    try:
        download_models(args.model_dir)
    except (OSError, ValueError) as exc:
        parser.exit(1, f"모델 설치 실패: {exc}\n")
    print(f"NIMA 가중치 2개 검증 완료: {args.model_dir}")
