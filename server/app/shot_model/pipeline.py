"""이미지 한 장에서 결과까지. 모델과 OCR은 프로세스에서 한 번만 불러와요."""

from functools import lru_cache
from pathlib import Path
from threading import Lock

from app.shot_model.files import check_files
from app.shot_model.lines import merge_lines, tag_lines
from app.shot_model.model import ShotModel
from app.shot_model.ocr import LineReader, prepare_image
from app.shot_model.result import Prediction, combine

_lock = Lock()


class ShotPipeline:
    def __init__(self, model_dir: Path):
        check_files(model_dir)
        self._model = ShotModel(model_dir)
        self._reader = LineReader()

    def read_lines(self, image: bytes) -> list[dict]:
        return merge_lines(tag_lines(self._reader.read(prepare_image(image))))

    def predict_lines(self, lines: list[dict]) -> Prediction:
        return combine(self._model.predict(lines))

    def __call__(self, image: bytes) -> Prediction:
        return self.predict_lines(self.read_lines(image))


@lru_cache(maxsize=1)
def _load(model_dir: Path) -> ShotPipeline:
    return ShotPipeline(model_dir)


def get_pipeline(model_dir: Path) -> ShotPipeline:
    with _lock:  # 동시에 처음 불러도 한 번만 올려요.
        return _load(model_dir)
