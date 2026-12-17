"""글자 상자 찾기(det) 모델도 LineReader를 만들 때 미리 올리는지 확인해요(12/12 운영 워커 캡처 분석 전부 실패)."""

import pytest

pytest.importorskip("rapidocr")

from app.shot_model import ocr  # noqa: E402


def test_line_reader_loads_det_and_rec_at_init(monkeypatch):
    loaded = []

    class FakeEngine:
        def __init__(self, params):
            self.params = params

        def _load_det_model(self):
            loaded.append("det")

        def _load_rec_model(self):
            loaded.append("rec")
            return object()

    monkeypatch.setattr(ocr, "RapidOCR", FakeEngine)
    ocr.LineReader()
    assert loaded == ["det", "rec"]
