"""이미지 한 장에서 결과까지. 모델과 OCR은 프로세스에서 한 번만 불러와요."""

from functools import lru_cache
from pathlib import Path
from threading import Lock

from app.shot_model.files import GP_VERSIONS, VERSION_N2, VERSION_V1, check_files
from app.shot_model.lines import merge_lines, tag_lines, vision_lines
from app.shot_model.ocr import LineReader, prepare_image
from app.shot_model.result import Prediction, combine

_lock = Lock()


class ShotPipeline:
    def __init__(self, model_dir: Path, version: str = VERSION_V1):
        check_files(model_dir, version)
        self.version = version
        if version in GP_VERSIONS:
            from app.shot_model.gp import GPModel

            self._model = GPModel(model_dir, version)
        elif version == VERSION_N2:
            from app.shot_model.flat import FlatModel

            self._model = FlatModel(model_dir)
        else:
            from app.shot_model.model import ShotModel

            self._model = ShotModel(model_dir)
        self._reader = LineReader()

    def read_lines(self, image: bytes) -> list[dict]:
        return merge_lines(tag_lines(self._reader.read(prepare_image(image))))

    def predict_lines(self, lines: list[dict]) -> Prediction:
        if self.version == VERSION_N2 or self.version in GP_VERSIONS:
            return self._model.predict(lines)  # 다섯 모델 평균까지 FlatModel, GPModel이 해요.
        return combine(self._model.predict(lines))

    def predict_vision(self, ocr: dict) -> Prediction:
        """아이폰이 읽은 글자로 분석해요(KAN-128). 서버 OCR은 거치지 않아요."""
        return self.predict_lines(merge_lines(vision_lines(ocr)))

    def __call__(self, image: bytes) -> Prediction:
        return self.predict_lines(self.read_lines(image))


@lru_cache(maxsize=1)
def _load(model_dir: Path, version: str) -> ShotPipeline:
    return ShotPipeline(model_dir, version)


def get_pipeline(model_dir: Path, version: str = VERSION_V1) -> ShotPipeline:
    with _lock:  # 동시에 처음 불러도 한 번만 올려요.
        return _load(model_dir, version)
