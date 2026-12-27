"""잇기 모델 분석 테스트(KAN-44).

진짜 모델(torch, 920MB) 없이 돌아가요. 사진 색으로 점수를 정하는 가짜 엔진(ColorEngine)을 끼워서
"촬영 시각으로 좁힌 뒤 같은 공간만 후보로 낸다"는 흐름과 워커 연결을 확인해요.
모델 계산 자체(점수식)는 tests/test_linking_model.py가 torch가 있을 때만 확인해요.
"""

import io
from datetime import UTC, datetime, timedelta
from pathlib import Path

import numpy as np
import pytest
from PIL import Image
from pydantic import ValidationError
from sqlalchemy import select

from app import linking, worker
from app.analysis import SubmittedPhoto
from app.config import Settings, get_settings
from app.main import app
from app.models import MAX_CANDIDATES, Candidate, CandidatePhoto
from app.storage import MemoryPhotoStorage, get_photo_storage
from tests.test_photos import submit, upload
from tests.test_retry_reselect import read_room

REPO = Path(__file__).resolve().parents[2]
COLORS = {"red": (200, 30, 30), "green": (30, 180, 60), "blue": (40, 60, 200), "gray": (120, 120, 120)}


def jpeg(color: str, size=(64, 48)) -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", size, COLORS[color]).save(buffer, "JPEG")
    return buffer.getvalue()


class ColorPrepared:
    def __init__(self, colors, table):
        self.colors = colors
        self.table = table
        glob = np.array([COLORS[c] for c in colors], dtype=float).reshape(-1, 3)
        self.glob = glob / np.linalg.norm(glob, axis=1, keepdims=True)
        self.scored: list[tuple[int, int]] = []

    def score(self, pairs):
        self.scored += pairs
        return np.array([self.table(self.colors[i], self.colors[j]) for i, j in pairs])


class ColorEngine:
    """사진 가운데 색을 보고 점수를 줘요. 같은 색이면 같은 공간(0.9), 다르면 0.3."""

    def __init__(self, table=None):
        self.table = table or (lambda a, b: 0.9 if a == b else 0.3)
        self.prepared_counts: list[int] = []

    def prepare(self, images, needs_glob=True):
        self.needs_glob = needs_glob
        pairs = list(images)
        images = [image for image, _ in pairs]
        self.masks = [mask for _, mask in pairs]
        names = {value: name for name, value in COLORS.items()}
        colors = []
        for image in images:
            rgb = image.convert("RGB").getpixel((image.width // 2, image.height // 2))
            colors.append(min(names, key=lambda c: sum((x - y) ** 2 for x, y in zip(c, rgb))))
        self.prepared_counts.append(len(images))
        self.last = ColorPrepared([names[c] for c in colors], self.table)
        return self.last


BASE = datetime(2026, 7, 4, 3, 0, tzinfo=UTC)  # 한국 시각 7월 4일 12시


class Album:
    """사진을 메모리에 두고 몇 번 받았는지 세요."""

    def __init__(self):
        self.files: dict[str, bytes] = {}
        self.loads: list[str] = []
        self.photos: list[SubmittedPhoto] = []

    def add(self, photo_id, user, color, minute, data=None):
        path = f"room/{user}/{photo_id}.jpg"
        self.files[path] = data if data is not None else jpeg(color)
        captured = None if minute is None else BASE + timedelta(minutes=minute)
        self.photos.append(SubmittedPhoto(photo_id, user, captured, path))

    def load(self, path):
        self.loads.append(path)
        return self.files[path]


def find(album, engine=None):
    return linking.find_model_candidates(album.photos, album.load, engine or ColorEngine())


# --- 서버 복사본이 ml/linking/v1과 같은지 ---


@pytest.mark.parametrize("name", ["pipeline.py", "router.py", "config.json"])
def test_server_copy_matches_ml(name):
    original = REPO / "ml" / "linking" / "v1" / name
    if not original.exists():
        pytest.skip("ml/ 폴더가 없는 배포 이미지")
    copy = Path(linking.__file__).with_name("linking_v1") / name
    assert copy.read_bytes() == original.read_bytes(), f"ml/linking/v1/{name}을 바꿨으면 server/app/linking_v1/에도 복사해요"


@pytest.mark.parametrize("seed", range(30))
def test_pipeline_decides_like_router(seed):
    """pipeline.link의 잇기(직접, 다리)와 확인 질문이 router.py와 같은지 무작위 점수 행렬로 확인해요.

    모든 쌍을 비교하게(top_k를 크게) 두면 두 코드는 같은 판정을 내야 해요. 서버는 pipeline.link를 쓰고, router.py는 기준이에요.
    """
    from app.linking_v1 import pipeline, router

    rng = np.random.default_rng(seed)
    n = int(rng.integers(3, 9))
    S = rng.uniform(0.3, 0.8, (n, n))
    S = (S + S.T) / 2
    np.fill_diagonal(S, 1.0)
    owners = ["a", "b"] * n
    photos = [pipeline.Photo(str(i), owners[i], 0.0) for i in range(n)]
    cfg = pipeline.load_config()
    cfg["pipeline"]["top_k"] = 100

    result = pipeline.link(photos, np.eye(n), lambda pairs: [S[i, j] for i, j in pairs], cfg)

    routed = router.route(S, cfg)
    expected = sorted(sorted(map(str, g)) for g in router.groups(routed, n) if {owners[i] for i in g} == {"a", "b"})
    assert sorted(sorted(m["photos"]) for m in result.moments) == expected
    label = {i: k for k, g in enumerate(router.groups(routed, n)) for i in g}
    expected_ask = sorted(
        tuple(sorted((str(i), str(j))))
        for (i, j), v in routed.items()
        if v == "ask" and owners[i] != owners[j] and label[i] != label[j]
    )
    assert sorted(tuple(sorted((a, b))) for a, b, _ in result.ask) == expected_ask


@pytest.mark.parametrize("seed", range(10))
def test_global_vectors_do_not_matter_up_to_eleven_photos(seed):
    """KAN-142: 묶음이 top_k + 1 = 11장 이하면 모든 쌍을 비교해서, 전역 벡터를 0으로 넘겨도 결과가 같아요."""
    from app.linking_v1 import pipeline

    rng = np.random.default_rng(seed)
    n = int(rng.integers(2, 12))
    S = rng.uniform(0.3, 0.8, (n, n))
    S = (S + S.T) / 2
    photos = [pipeline.Photo(str(i), "ab"[i % 2], 0.0) for i in range(n)]
    glob = rng.normal(size=(n, 16))
    glob /= np.linalg.norm(glob, axis=1, keepdims=True)

    results = [
        pipeline.link(photos, g, lambda pairs: [S[i, j] for i, j in pairs], pipeline.load_config())
        for g in (glob, np.zeros((n, 1)))
    ]

    assert results[0] == results[1]
    assert results[0].stats["pairs_scored"] == n * (n - 1) // 2


@pytest.mark.parametrize(("per_person", "needs_glob"), [((6, 5), False), ((6, 6), True)])
def test_global_vectors_are_read_only_for_big_pools(per_person, needs_glob):
    """12장부터 비슷한 10장만 추리느라 전역 벡터가 필요해요. 그 전에는 읽지 않아요(KAN-142)."""

    class NoGlob(ColorPrepared):
        glob = property(lambda self: pytest.fail("전역 벡터를 읽었어요"), lambda self, value: None)

    class Engine(ColorEngine):
        def prepare(self, images, needs_glob=True):
            prepared = super().prepare(images, needs_glob)
            return prepared if needs_glob else NoGlob(prepared.colors, prepared.table)

    album, engine = Album(), Engine()
    for user, count in zip(("wookyung", "minji"), per_person):
        for k in range(count):
            album.add(f"{user}{k}", user, "red" if k % 2 else "green", k)

    drafts = find(album, engine)

    assert engine.needs_glob is needs_glob
    assert len(drafts) == 2


# --- 후보 찾기 ---


def test_same_place_same_time_becomes_candidate():
    album = Album()
    album.add("a1", "wookyung", "red", 0)
    album.add("a2", "wookyung", "red", 3)
    album.add("b1", "minji", "red", 5)

    [draft] = find(album)

    assert sorted(draft.photo_ids) == ["a1", "a2", "b1"]
    assert draft.photo_ids[0] == "a1"  # 촬영 시각 순
    assert draft.match_kind == "same_scene"
    assert draft.time_gap_minutes == 2  # a2(3분)와 b1(5분)
    assert draft.event_date.isoformat() == "2026-07-04"


def test_same_time_different_place_is_not_candidate():
    """가짜 분석은 시간만 보고 후보로 냈지만, 모델은 배경이 다르면 내지 않아요."""
    album = Album()
    album.add("a1", "wookyung", "red", 0)
    album.add("b1", "minji", "blue", 2)
    album.add("b2", "minji", "blue", 4)  # 민지 사진 두 장이 서로 더 닮아서 확인 질문 짝도 아니에요.

    assert find(album) == []


def test_same_place_far_apart_in_time_is_not_compared():
    """시간이 겹치지 않으면 같은 색이어도 비교하지 않고, 사진도 내려받지 않아요."""
    album = Album()
    album.add("a1", "wookyung", "red", 0)
    album.add("b1", "minji", "red", 600)  # 10시간 뒤
    album.add("b2", "minji", "red", None)  # 촬영 시각 모름

    assert find(album) == []
    assert album.loads == []


def test_only_photos_in_overlapping_time_are_downloaded():
    album = Album()
    album.add("a1", "wookyung", "red", 0)
    album.add("b1", "minji", "red", 10)
    album.add("a_late", "wookyung", "red", 24 * 60)  # 다음 날, 친구 사진 없음
    engine = ColorEngine()

    [draft] = find(album, engine)

    assert sorted(draft.photo_ids) == ["a1", "b1"]
    assert sorted(album.loads) == ["room/minji/b1.jpg", "room/wookyung/a1.jpg"]
    assert engine.prepared_counts == [2]


def test_one_persons_group_is_not_candidate():
    """한 사람 사진끼리만 이어진 묶음은 후보가 아니에요."""
    album = Album()
    album.add("a1", "wookyung", "red", 0)
    album.add("a2", "wookyung", "red", 1)
    album.add("b1", "minji", "blue", 2)

    assert find(album) == []


def test_two_places_in_one_evening_become_two_candidates():
    album = Album()
    album.add("a1", "wookyung", "red", 0)
    album.add("b1", "minji", "red", 1)
    album.add("a2", "wookyung", "green", 40)
    album.add("b2", "minji", "green", 45)

    drafts = find(album)

    assert sorted(sorted(d.photo_ids) for d in drafts) == [["a1", "b1"], ["a2", "b2"]]


def test_ranked_by_best_score_between_two_people():
    scores = {frozenset(["red"]): 0.95, frozenset(["green"]): 0.7}
    engine = ColorEngine(lambda a, b: scores.get(frozenset([a, b]), 0.2))
    album = Album()
    album.add("g1", "wookyung", "green", 0)
    album.add("g2", "minji", "green", 1)
    album.add("r1", "wookyung", "red", 60)
    album.add("r2", "minji", "red", 61)

    drafts = find(album, engine)

    assert [sorted(d.photo_ids) for d in drafts] == [["r1", "r2"], ["g1", "g2"]]


def test_unsure_pair_comes_after_sure_ones():
    """자동으로 안 이어졌지만 서로 1등인 짝(확인 질문)은 확실한 후보 뒤에 넣어요."""
    table = {frozenset(["red"]): 0.9, frozenset(["green", "blue"]): 0.6}
    engine = ColorEngine(lambda a, b: table.get(frozenset([a, b]), 0.1))
    album = Album()
    album.add("u1", "wookyung", "green", 0)  # 다른 달
    album.add("u2", "minji", "blue", 1)
    album.add("s1", "wookyung", "red", 60 * 24 * 40)
    album.add("s2", "minji", "red", 60 * 24 * 40 + 1)

    drafts = find(album, engine)

    assert [sorted(d.photo_ids) for d in drafts] == [["s1", "s2"], ["u1", "u2"]]


def test_lonely_pair_becomes_unsure_candidate():
    """그 시간에 각자 한 장뿐이면 점수가 낮아도 서로 1등이라 확인 질문 짝이 돼요(라우터 v1 규칙, min_score 0).

    그래서 시간만 겹치고 배경이 다른 사진도 확실한 후보 뒤에 들어갈 수 있어요. PR에서 대흠에게 확인받을 점이에요.
    """
    album = Album()
    album.add("a1", "wookyung", "green", 0)
    album.add("b1", "minji", "blue", 2)

    [draft] = find(album)

    assert sorted(draft.photo_ids) == ["a1", "b1"]


def test_all_unreadable_means_no_candidates():
    album = Album()
    album.add("a1", "wookyung", "red", 0, data=b"broken")
    album.add("b1", "minji", "red", 2, data=b"broken")

    assert find(album) == []


def test_unreadable_photo_is_skipped():
    album = Album()
    album.add("a1", "wookyung", "red", 0)
    album.add("a2", "wookyung", "red", 1, data=b"not a photo")
    album.add("b1", "minji", "red", 2)

    [draft] = find(album)

    assert sorted(draft.photo_ids) == ["a1", "b1"]


def test_at_most_max_candidates():
    album = Album()
    for k in range(MAX_CANDIDATES + 6):
        minute = k * 60 * 24 * 7  # 일주일마다 한 번
        color = ["red", "green", "blue", "gray"][k % 4]
        album.add(f"a{k}", "wookyung", color, minute)
        album.add(f"b{k}", "minji", color, minute + 1)

    assert len(find(album)) == MAX_CANDIDATES


# --- 설정 ---


def test_model_engine_needs_worker():
    with pytest.raises(ValidationError):
        Settings(_env_file=None, linking_engine="model", analysis_runner="inline")
    assert Settings(_env_file=None, linking_engine="model", analysis_runner="worker").linking_engine == "model"
    assert Settings(_env_file=None).linking_engine == "fake"


# --- 워커에 연결 ---


@pytest.fixture
def model_worker(monkeypatch, storage):
    """LINKING_ENGINE=model 워커. 진짜 모델 대신 ColorEngine, 진짜 Storage 대신 테스트 메모리 저장소를 써요."""
    monkeypatch.setenv("ANALYSIS_RUNNER", "worker")
    monkeypatch.setenv("LINKING_ENGINE", "model")
    monkeypatch.setenv("SUPABASE_URL", "https://example.supabase.co")
    monkeypatch.setenv("SUPABASE_SERVICE_ROLE_KEY", "test-key")
    monkeypatch.setenv("R2_BUCKET", "")  # .env에 R2 설정이 있어도 테스트는 메모리 저장소만 써요.
    monkeypatch.setattr("app.storage._cached_storage", lambda *_: storage)
    engine = ColorEngine()
    linking.set_linking_engine(engine)
    get_settings.cache_clear()
    yield get_settings()
    linking.set_linking_engine(None)
    get_settings.cache_clear()


def upload_colors(client, headers, room, items):
    ids = []
    for index, (color, captured_at) in enumerate(items):
        response = upload(client, headers, room, f"IMG_{index:04d}", captured_at, data=jpeg(color, (320, 240)))
        assert response.status_code == 201, response.json()
        ids.append(response.json()["photo_id"])
    return ids


def test_worker_uses_model(client, full_room, wookyung, minji, model_worker, db_sessionmaker):
    mine = upload_colors(
        client,
        wookyung,
        full_room,
        [("red", "2026-07-04T12:00:00+09:00"), ("green", "2026-07-04T19:00:00+09:00"), ("green", "2026-07-04T19:02:00+09:00")],
    )
    theirs = upload_colors(
        client, minji, full_room, [("red", "2026-07-04T12:10:00+09:00"), ("blue", "2026-07-04T19:05:00+09:00")]
    )
    submit(client, wookyung, full_room, mine)
    submit(client, minji, full_room, theirs)

    assert worker.run_once(db_sessionmaker, model_worker) is True

    assert read_room(client, wookyung, full_room)["status"] == "reviewing"
    with db_sessionmaker() as session:
        [candidate] = session.scalars(select(Candidate)).all()
        photos = set(session.scalars(select(CandidatePhoto.photo_id).where(CandidatePhoto.candidate_id == candidate.id)))
    # 저녁 7시는 시간은 가깝지만 배경이 달라서(초록, 파랑) 후보가 아니에요. 가짜 분석이었으면 후보 2개였어요.
    # (우경 초록 사진 두 장이 서로 더 닮아서 확인 질문 짝도 생기지 않아요.)
    assert photos == {mine[0], theirs[0]}
    assert candidate.match_kind == "same_scene"


def test_worker_reads_new_photos_from_r2(
    client, full_room, wookyung, minji, model_worker, storage, db_sessionmaker, monkeypatch
):
    """R2를 켜면 새 사진은 R2에만 있어요. 켜기 전에 올린 사진은 Supabase에 남아 있어요(KAN-146)."""
    [old] = upload_colors(client, wookyung, full_room, [("red", "2026-07-04T12:00:00+09:00")])

    r2 = MemoryPhotoStorage()
    for name in ("R2_ACCOUNT_ID", "R2_ACCESS_KEY_ID", "R2_SECRET_ACCESS_KEY", "R2_BUCKET"):
        monkeypatch.setenv(name, "test")
    monkeypatch.setattr("app.storage._r2", lambda *_: r2)
    get_settings.cache_clear()
    settings = get_settings()
    # API도 진짜 저장소 고르기를 그대로 써요. 진짜 R2와 Supabase만 메모리로 바꿨어요.
    monkeypatch.setitem(app.dependency_overrides, get_photo_storage, lambda: get_photo_storage(settings))
    [new] = upload_colors(client, minji, full_room, [("red", "2026-07-04T12:10:00+09:00")])
    assert len(r2.files) == 1 and len(storage.files) == 1

    submit(client, wookyung, full_room, [old])
    submit(client, minji, full_room, [new])
    assert worker.run_once(db_sessionmaker, settings) is True

    assert read_room(client, wookyung, full_room)["status"] == "reviewing"


def test_worker_model_no_match_means_no_candidates(client, full_room, wookyung, minji, model_worker, db_sessionmaker):
    mine = upload_colors(
        client, wookyung, full_room, [("green", "2026-07-04T19:00:00+09:00"), ("green", "2026-07-04T19:02:00+09:00")]
    )
    theirs = upload_colors(client, minji, full_room, [("blue", "2026-07-04T19:05:00+09:00")])
    submit(client, wookyung, full_room, mine)
    submit(client, minji, full_room, theirs)

    assert worker.run_once(db_sessionmaker, model_worker) is True

    assert read_room(client, wookyung, full_room)["status"] == "no_candidates"


def test_worker_storage_error_fails_job_retryable(
    client, full_room, wookyung, minji, model_worker, storage, db_sessionmaker
):
    mine = upload_colors(client, wookyung, full_room, [("red", "2026-07-04T12:00:00+09:00")])
    theirs = upload_colors(client, minji, full_room, [("red", "2026-07-04T12:05:00+09:00")])
    submit(client, wookyung, full_room, mine)
    job_id = submit(client, minji, full_room, theirs).json()["job_id"]
    storage.files.clear()  # Storage에서 사진을 못 받는 상황

    assert worker.run_once(db_sessionmaker, model_worker) is True

    assert read_room(client, wookyung, full_room)["status"] == "analysis_failed"
    job = client.get(f"/jobs/{job_id}", headers=minji).json()
    assert job["status"] == "failed"


def test_copies_read_config_as_utf8():
    """ml/linking/v1 복사본의 load_config(인코딩 없는 open)도 UTF-8로 읽어요(Windows cp949에서 깨지던 문제)."""
    from app.linking_v1 import pipeline, router

    assert "사건 간격" in pipeline.load_config()["pipeline"]["note"]
    assert router.load_config()["router"]["direct_threshold"] == 0.611
