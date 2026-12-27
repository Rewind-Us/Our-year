"""캡처 모델 추론(KAN-60). 가중치와 OCR 없이 줄 정리, 라벨 연결, 결과 정리를 지어낸 글자로 확인해요.

실제 가중치로 처음부터 끝까지 돌리는 확인은 scripts/check_shot_model.py에 있어요.
"""

import re
import sys
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from typing import get_args

import pytest

from app import shot_analysis
from app.config import Settings
from app.models import ShotActionType
from app.shot_categories import CATALOG
from app.shot_model import files
from app.shot_model.lines import line_features, merge_lines, tag_lines, vision_lines
from app.shot_model.result import (
    ACTIONS,
    CATEGORY_IDS,
    INTERESTS,
    ModelOutput,
    Prediction,
    SlotOutput,
    combine,
)

CAPTURE = shot_analysis.ShotInput(b"image", "image/png", datetime(2026, 12, 10, tzinfo=UTC))


def line(text, y, h=0.02, x=0.1, w=0.5, **extra):
    return {"t": text, "x": x, "y": y, "w": w, "h": h, **extra}


def tagged(text, y, tags=("위",), **box):
    return line(text, y, **box) | {"tags": list(tags)}


# --- 줄 표시 ---


def test_tag_lines_marks_size_place_price_address_and_account():
    found = tag_lines(
        [
            line("별빛가상빵집", 0.10, h=0.04),
            line("star_bakery", 0.20),
            line("서울가상구 별빛로 12", 0.40),
            line("소금빵 3,000원", 0.50),
            line("작은 안내 문구", 0.80, h=0.01),
        ]
    )
    assert [z["tags"] for z in found] == [
        ["큰글씨", "위"],
        ["위", "계정"],
        ["가운데", "주소"],
        ["가운데", "가격"],
        ["작은글씨", "아래"],
    ]


def test_tag_lines_drops_noise_and_buttons_but_uses_buy_button():
    lines = [line("구름 가상 니트", 0.50), line("39,000원", 0.55), line("구매하기", 0.90)]
    assert [(z["t"], z["tags"]) for z in tag_lines(lines)] == [
        ("구름 가상 니트", ["가운데", "가격위"]),
        ("39,000원", ["가운데", "가격"]),
    ]
    noise = ["홈", "12:30", "3일 전", "가", "팔로우"]
    assert tag_lines([line(text, 0.3) for text in noise]) == []
    assert tag_lines([line("blurry", 0.3, c=0.6)]) == []
    assert len(tag_lines([line("clear", 0.3, c=0.9)])) == 1


# --- 아이폰이 읽은 줄(KAN-128) ---


def read(*lines, w=1179, h=2556):
    return [z["t"] for z in vision_lines({"w": w, "h": h, "lines": list(lines)})]


def test_vision_lines_drop_bars_only_on_phone_screens():
    lines = [line("상태바 글자", 0.02), line("별빛 빵집", 0.5), line("탭바 글자", 0.94)]
    assert read(*lines) == ["별빛 빵집"]
    assert read(*lines, w=1000, h=1000) == ["상태바 글자", "별빛 빵집", "탭바 글자"]


def test_vision_lines_measure_small_text_against_all_lines():
    # 높이 중앙값은 버릴 상태바 줄까지 넣어 재요(학습 vision_v2.py와 같아요). 상태바를 빼고 재면 작은 줄이 버려져요.
    bars = [line(f"상태바 {i}번", 0.01, h=0.01) for i in range(3)]
    assert read(*bars, line("별빛 빵집", 0.3, h=0.02), line("작은 안내", 0.5, h=0.01)) == ["별빛 빵집", "작은 안내"]
    assert read(line("별빛 빵집", 0.3), line("소금빵 맛집", 0.4), line("깨알 글씨", 0.5, h=0.011)) == [
        "별빛 빵집",
        "소금빵 맛집",
    ]


def test_vision_lines_sort_skip_blank_and_use_confidence():
    assert read(line("둘째 줄", 0.4), line("  ", 0.1), line("첫째 줄", 0.3)) == ["첫째 줄", "둘째 줄"]
    # Vision 신뢰도는 0.3, 0.5, 1.0으로 와요. 1.0이 아닌 영문 줄은 학습 때도 버렸어요.
    assert read(line("Starlight", 0.3, c=0.5), line("Bakery", 0.4, c=1.0)) == ["Bakery"]
    assert read() == []


# --- 문단 합치기 ---


def test_merge_joins_same_row_pieces_left_to_right():
    merged = merge_lines([tagged("사진전", 0.1, x=0.31, w=0.2), tagged("가상의 빛", 0.1, x=0.1, w=0.2)])
    assert [z["t"] for z in merged] == ["가상의 빛 사진전"]
    assert merged[0]["x"] == 0.1 and merged[0]["w"] == pytest.approx(0.41)


def test_merge_joins_paragraph_and_keeps_tags_once():
    merged = merge_lines([tagged("겨울에 떠나는", 0.10, ("큰글씨", "위")), tagged("가상 여행", 0.13)])
    assert [(z["t"], z["tags"]) for z in merged] == [("겨울에 떠나는 가상 여행", ["큰글씨", "위"])]
    assert merged[0]["h"] == pytest.approx(0.05)


@pytest.mark.parametrize(
    "second",
    [
        tagged("멀리 있는 줄", 0.20),
        tagged("글자가 큰 줄", 0.13, h=0.04),
        tagged("옆으로 밀린 줄", 0.13, x=0.3),
        tagged("9,000원", 0.13, ("위", "가격")),
    ],
)
def test_merge_keeps_unrelated_lines_apart(second):
    assert len(merge_lines([tagged("첫 줄", 0.10), second])) == 2


def test_merge_empty():
    assert merge_lines([]) == []


# --- 위치 숫자 ---


def test_line_features():
    found = line_features([line("가" * 50, 0.1, h=0.04), line("가나", 0.2, h=0.02), line("가", 0.3, h=0.01)])
    assert found[0] == pytest.approx([0.1, 0.1, 0.5, 0.4, 1, 1, 1, 1])
    assert found[1] == pytest.approx([0.1, 0.2, 0.5, 0.2, 0.5, 0, 1, 2 / 40])
    assert found[2] == pytest.approx([0.1, 0.3, 0.5, 0.1, 0.25, 0, 0, 1 / 40])
    assert line_features([]) == []


# --- 라벨과 결과 정리 ---


def test_labels_match_server_contract():
    assert set(CATEGORY_IDS) == set(INTERESTS) - {"아님"}
    labels = {item.category_id: item.label for item in CATALOG.items}
    assert {labels[category_id]: category_id for category_id in CATEGORY_IDS.values()} == CATEGORY_IDS
    assert ACTIONS == get_args(ShotActionType)


def one_hot(names, name, value=1.0):
    return [value if item == name else (1 - value) / (len(names) - 1) for item in names]


def output(target, activity=None, interest="음식", action="EAT"):
    return ModelOutput(
        interests=one_hot(INTERESTS, interest, 0.7),
        actions=one_hot(ACTIONS, action, 0.7),
        target=target,
        activity=activity or SlotOutput([0.1] * (len(target.probs) - 1) + [0.9], target.texts),
    )


@pytest.mark.parametrize("label, category_id", CATEGORY_IDS.items())
def test_combine_maps_interest_by_name(label, category_id):
    found = combine([output(SlotOutput([0.9, 0.1], ["가"]), interest=label)] * 3)
    assert found.category_id == category_id
    assert found.p_skip == pytest.approx(0.05)


def test_combine_averages_and_uses_text_of_most_confident_model():
    slots = [
        SlotOutput([0.5, 0.3, 0.1, 0.0, 0.1], ["a0", "b0", "c0", "d0"]),
        SlotOutput([0.1, 0.8, 0.0, 0.0, 0.1], ["a1", "b1", "c1", "d1"]),
        SlotOutput([0.3, 0.4, 0.2, 0.0, 0.1], ["a2", "b2", "c2", "d2"]),
    ]
    found = combine([output(slot) for slot in slots])
    assert found.target == "b1"
    assert found.title_candidates == ("b1", "a0", "c2")
    assert found.activity is None
    assert found.action_type == "EAT"


def test_combine_keeps_candidates_when_target_is_none():
    found = combine([output(SlotOutput([0.3, 0.2, 0.5], ["후보 하나", "후보 둘"]))] * 3)
    assert found.target is None
    assert found.title_candidates == ("후보 하나", "후보 둘")


def test_combine_without_text_and_skip_score_is_separate_from_category():
    found = combine([output(SlotOutput([1.0], []), interest="아님")] * 3)
    assert (found.target, found.title_candidates, found.activity) == (None, (), None)
    assert found.p_skip == pytest.approx(0.7)
    assert found.category_id in CATEGORY_IDS.values()


def test_cut_line_picks_best_span_inside_text():
    model = pytest.importorskip("app.shot_model.model", exc_type=ImportError)
    np = pytest.importorskip("numpy")
    text = "별빛 가상 빵집"
    positions = [None, None, (0, 0, 2), (0, 3, 5), (0, 6, 8), None]  # CLS, 줄 표시, 글자 셋, SEP
    scores = np.zeros((6, 2), dtype=np.float32)
    scores[1] = 99  # 줄 표시 토큰은 점수가 높아도 쓰지 않아요.
    scores[3, 0] = scores[4, 1] = 5
    assert model.cut_line(text, (1, 5), positions, scores) == "가상 빵집"
    assert model.cut_line(text, (1, 2), positions, scores) == text


# --- 파일 확인과 서버 연결 ---


def test_revisions_are_commit_hashes():
    for revision in (files.MODEL_REVISION, files.BASE_REVISION):
        assert re.fullmatch(r"[0-9a-f]{40}", revision)


def test_check_files_rejects_missing_and_changed(tmp_path):
    with pytest.raises(files.ShotModelNotConfigured, match="없어요"):
        files.check_files(tmp_path)
    for name in files.MODEL_FILES:
        (tmp_path / name).parent.mkdir(exist_ok=True)
        (tmp_path / name).write_bytes(b"other")
    with pytest.raises(files.ShotModelNotConfigured, match="달라요"):
        files.check_files(tmp_path)


def test_empty_model_dir_is_none():
    assert Settings(_env_file=None, shot_model_dir="").shot_model_dir is None
    assert Settings(_env_file=None, linking_model_dir="").linking_model_dir is None
    assert Settings(_env_file=None, shot_model_dir="/models").shot_model_dir == Path("/models")


def use_pipeline(monkeypatch, get_pipeline):
    monkeypatch.setitem(sys.modules, "app.shot_model.pipeline", SimpleNamespace(get_pipeline=get_pipeline))
    settings = Settings(_env_file=None, shot_analyzer="model", shot_model_dir="/models")
    return shot_analysis.get_shot_analyzer(settings)


def test_model_analyzer_returns_server_result(monkeypatch):
    found = Prediction("별빛가상빵집", ("별빛가상빵집", "소금빵"), "빵 맛보기", "EAT", "food", 0.1)
    seen = []
    analyzer = use_pipeline(monkeypatch, lambda model_dir, version: lambda image: seen.append((model_dir, version, image)) or found)
    assert analyzer(CAPTURE) == shot_analysis.ShotResult(
        "별빛가상빵집", "빵 맛보기", "EAT", "food", 0.1, ("별빛가상빵집", "소금빵")
    )
    assert seen == [(Path("/models"), "final-ens-v1", b"image")]


def test_model_analyzer_sends_phone_text_to_vision_path(monkeypatch):
    found = Prediction("별빛가상빵집", (), None, "EAT", "food", 0.1)
    seen = []
    pipeline = SimpleNamespace(predict_vision=lambda ocr: seen.append(ocr) or found)
    analyzer = use_pipeline(monkeypatch, lambda model_dir, version: pipeline)
    ocr = {"w": 1, "h": 2, "lines": [line("별빛가상빵집", 0.3)]}
    assert analyzer(shot_analysis.ShotInput(None, None, CAPTURE.saved_at, ocr)).target == "별빛가상빵집"
    assert seen == [ocr]


def test_model_analyzer_reports_not_configured(monkeypatch):
    def missing(_model_dir, _version):
        raise files.ShotModelNotConfigured("캡처 모델 파일이 없어요: s0/full.pt")

    # 캡처 탓이 아니라서 ShotAnalysisError가 아니에요. 워커는 작업을 줄에 남겨 둬요(KAN-141).
    with pytest.raises(shot_analysis.ShotAnalyzerUnavailable):
        use_pipeline(monkeypatch, missing)(CAPTURE)

    monkeypatch.setitem(sys.modules, "app.shot_model.pipeline", None)  # 모델 패키지가 설치되지 않은 서버
    with pytest.raises(shot_analysis.ShotAnalyzerUnavailable):
        shot_analysis.model_analyzer(CAPTURE, Path("/models"))
    with pytest.raises(shot_analysis.ShotAnalyzerUnavailable):
        shot_analysis.model_analyzer(CAPTURE, None)


def test_model_analyzer_reports_any_load_error_as_unavailable(monkeypatch):
    # 12/12에는 OCR 모델 파일이 빠지고 폴더에 쓸 수 없어서, 모델을 불러오다 PermissionError가 났어요.
    def broken(_model_dir, _version):
        raise PermissionError("rapidocr/models")

    with pytest.raises(shot_analysis.ShotAnalyzerUnavailable):
        use_pipeline(monkeypatch, broken)(CAPTURE)


# --- n2-v1(KAN-124): 버전 선택, 숨김 기준, 한 줄 구간 고르기 ---


def test_hide_threshold_default_follows_model_version():
    assert Settings(_env_file=None).hide_threshold() == 0.38
    assert Settings(_env_file=None, shot_model_version="n2-v1").hide_threshold() == 0.59
    assert Settings(_env_file=None, shot_model_version="n2-v1", shot_hide_threshold=0.5).hide_threshold() == 0.5
    assert Settings(_env_file=None, shot_model_version="n2-v1", shot_hide_threshold="").hide_threshold() == 0.59


def test_model_analyzer_passes_model_version(monkeypatch):
    found = Prediction("별빛가상빵집", (), None, "EAT", "food", 0.1)
    seen = []
    monkeypatch.setitem(
        sys.modules,
        "app.shot_model.pipeline",
        SimpleNamespace(get_pipeline=lambda model_dir, version: seen.append(version) or (lambda image: found)),
    )
    settings = Settings(_env_file=None, shot_analyzer="model", shot_model_dir="/models", shot_model_version="n2-v1")
    shot_analysis.get_shot_analyzer(settings)(CAPTURE)
    assert seen == ["n2-v1"]


def test_n2_manifest_has_five_seeds_under_its_folder():
    revision, model_files, seeds = files.MANIFESTS[files.VERSION_N2]
    assert seeds == tuple(f"n2-v1/s{i}" for i in range(5))
    assert set(model_files) == {f"{seed}/{name}" for seed in seeds for name in ("full.pt", "full_config.json")}
    assert all(re.fullmatch(r"[0-9a-f]{64}", digest) for digest in model_files.values())


class FakeTokenizer:
    """글자 하나가 토큰 하나인 가상 토크나이저."""

    cls_token_id, sep_token_id = 2, 3

    def __call__(self, text, add_special_tokens, return_offsets_mapping):
        return {"input_ids": [10 + ord(c) % 50 for c in text], "offset_mapping": [(i, i + 1) for i in range(len(text))]}


def test_flat_encode_joins_lines_without_separators():
    flat = pytest.importorskip("app.shot_model.flat")
    ids, positions = flat.encode(FakeTokenizer(), [{"t": "가나", "tags": ["위"]}, {"t": "다", "tags": []}])
    prefix = len("위 | ")
    assert ids[0] == 2 and ids[-1] == 3 and ids.count(3) == 1
    assert len(ids) == 1 + prefix + 2 + 1 + 1
    assert [p for p in positions if p] == [(0, 0, 1), (0, 1, 2), (1, 0, 1)]


def test_flat_pick_spans_crosses_lines_and_respects_none():
    flat = pytest.importorskip("app.shot_model.flat")
    lines = [{"t": "별빛"}, {"t": "빵집"}]
    positions = [None, (0, 0, 1), (0, 1, 2), (1, 0, 1), (1, 1, 2), None]
    cands = [0, 1, 2, 3, 4]
    starts, ends = [0.1, 0.6, 0.1, 0.1, 0.1], [0.1, 0.1, 0.1, 0.1, 0.6]
    target, texts = flat.pick_spans(lines, positions, cands, starts, ends)
    assert target == "별빛 빵집" and texts[0] == "별빛 빵집"
    target, texts = flat.pick_spans(lines, positions, cands, [0.9, 0.025] * 2 + [0.05], [0.9] + [0.025] * 4)
    assert target is None and texts


# --- gp2-v1(KAN-130): 숨김 기준, 제목 없으면 숨김, 구간 통째로 고르기 ---


def test_gp2_settings_hide_threshold_and_hide_without_title():
    settings = Settings(_env_file=None, shot_model_version="gp2-v1")
    assert settings.hide_threshold() == 0.77 and settings.hide_without_title()
    assert not Settings(_env_file=None, shot_model_version="n2-v1").hide_without_title()
    assert not Settings(_env_file=None).hide_without_title()


def test_gp2_manifest_has_five_seeds_under_its_folder():
    revision, model_files, seeds = files.MANIFESTS[files.VERSION_GP2]
    assert seeds == tuple(f"gp2-v1/s{i}" for i in range(5))
    assert set(model_files) == {f"{seed}/{name}" for seed in seeds for name in ("full.pt", "full_config.json")}
    assert all(re.fullmatch(r"[0-9a-f]{64}", digest) for digest in model_files.values())
    assert re.fullmatch(r"[0-9a-f]{40}", revision)


def test_gp_choose_keeps_same_target_with_other_action():
    gp = pytest.importorskip("app.shot_model.gp")
    # 구간 0: "별빛빵집"(토큰 1~4), 1: "별빛"(1~2, 0에 포함), 2: "빵집 소금빵"(3~6, 겹치지만 포함 아님), 3: 기준 미만
    texts = ["별빛빵집", "별빛", "빵집 소금빵", "아래 글"]
    ij = ([1, 1, 3, 8], [4, 2, 6, 9])
    mean = [2.0, 1.0, 0.5, gp.GP_MIN_SCORE - 1]
    assert gp.choose(texts, ij, mean, [0, 0, 0, 0], 3) == [0, 2]
    assert gp.choose(texts, ij, mean, [0, 1, 0, 0], 3) == [0, 1, 2]  # 같은 대상이라도 행동이 다르면 둘 다
    assert gp.choose(texts, ij, mean, [0, 1, 0, 0], 1) == [0]
    assert gp.choose(texts, ij, [gp.GP_MIN_SCORE - 1] * 4, [None] * 4, 3) == []


def test_gp_pairs_limit_token_distance():
    gp = pytest.importorskip("app.shot_model.gp")
    starts, ends = gp.pairs([0, 1, 2, 30])
    assert list(zip(starts, ends, strict=True)) == [(1, 1), (1, 2), (2, 2), (3, 3)]


def tiny_gp_model(gp):
    """무작위 가중치의 작은 GPModel(가짜 토크나이저)."""
    import torch
    from transformers import ElectraConfig

    config = ElectraConfig(vocab_size=64, embedding_size=16, hidden_size=16, num_hidden_layers=1,
                           num_attention_heads=2, intermediate_size=32, max_position_embeddings=520)
    torch.manual_seed(0)
    model = gp.GPModel.__new__(gp.GPModel)
    model.version = files.VERSION_GP2
    model._tokenizer = FakeTokenizer()
    model._models = [gp.GPTagger(config).eval(), gp.GPTagger(config).eval()]
    return model


def test_gp_predict_hides_without_candidates_and_handles_empty_and_long_input(monkeypatch):
    gp = pytest.importorskip("app.shot_model.gp")
    model = tiny_gp_model(gp)
    monkeypatch.setattr(gp, "GP_MIN_SCORE", -1e9)  # 모든 구간이 기준을 넘어요.
    found = model.predict([{"t": "별빛가상빵집", "tags": ["위"]}, {"t": "소금빵", "tags": []}])
    assert found.target and found.title_candidates[0] == found.target and len(found.title_candidates) <= 3
    assert found.category_id in CATEGORY_IDS.values() and found.action_type in ACTIONS

    for lines in ([], [{"t": "", "tags": []}]):  # 글자 토큰이 없는 화면: 제목 없음(서버가 숨겨요)
        found = model.predict(lines)
        assert found.target is None and found.title_candidates == () and 0 <= found.p_skip <= 1

    long_lines = [{"t": "가" * 100, "tags": []} for _ in range(10)]  # 512토큰을 넘으면 뒤쪽 줄이 빠져요.
    found = model.predict(long_lines)
    assert found.target is not None and len(found.target) <= gp.GP_MAX

    monkeypatch.setattr(gp, "GP_MIN_SCORE", 1e9)  # 모든 구간이 기준 미만: 제목 없음(서버가 숨겨요)
    found = model.predict([{"t": "별빛가상빵집", "tags": ["위"]}])
    assert found.target is None and found.title_candidates == ()
    assert found.category_id in CATEGORY_IDS.values() and found.action_type in ACTIONS


# --- d5-v1: gp2-v1과 같은 구조, 학습 데이터와 기준값만 달라요 ---


def test_d5_settings_hide_threshold_and_hide_without_title():
    settings = Settings(_env_file=None, shot_model_version="d5-v1")
    assert settings.hide_threshold() == 0.51 and settings.hide_without_title()
    assert Settings(_env_file=None, shot_model_version="gp2-v1").hide_threshold() == 0.77  # 되돌리면 기준도 따라가요.


def test_d5_manifest_has_five_seeds_under_its_folder_and_uses_gp_head():
    revision, model_files, seeds = files.MANIFESTS[files.VERSION_D5]
    assert seeds == tuple(f"d5-v1/s{i}" for i in range(5))
    assert set(model_files) == {f"{seed}/{name}" for seed in seeds for name in ("full.pt", "full_config.json")}
    assert all(re.fullmatch(r"[0-9a-f]{64}", digest) for digest in model_files.values())
    assert re.fullmatch(r"[0-9a-f]{40}", revision)
    assert files.GP_VERSIONS == (files.VERSION_GP2, files.VERSION_D5)
    assert not set(model_files) & set(files.MANIFESTS[files.VERSION_GP2][1])  # gp2-v1 파일과 겹치지 않아요.


def test_d5_uses_its_own_span_score_threshold():
    gp = pytest.importorskip("app.shot_model.gp")
    model = tiny_gp_model(gp)
    assert model.min_score() == gp.GP_MIN_SCORE == -9.82
    model.version = files.VERSION_D5
    assert model.min_score() == gp.D5_MIN_SCORE == -5.66
    texts, ij = ["별빛빵집", "소금빵"], ([1, 3], [2, 4])
    assert gp.choose(texts, ij, [-6.0, -7.0], [0, 0], 3) == [0, 1]  # gp2-v1 기준(-9.82)이면 둘 다
    assert gp.choose(texts, ij, [-6.0, -7.0], [0, 0], 3, gp.D5_MIN_SCORE) == []  # d5-v1 기준(-5.66)이면 없음
