"""나눠 저장한 잇기 모델 테스트(KAN-142). torch가 설치된 곳에서만 돌아요.

진짜 가중치는 받지 않고, 층 이름과 모양만 닮은 작은 모델로 확인해요.
진짜 가중치는 워커 이미지를 만들 때 scripts/pack_linking_model.py가 원본과 비교해요.
"""

import threading
from types import SimpleNamespace

import pytest

try:
    import torch
except (ImportError, OSError) as exc:
    pytest.skip(f"torch를 불러올 수 없어요: {exc}", allow_module_level=True)
pytest.importorskip("safetensors")

from PIL import Image  # noqa: E402

from app import linking  # noqa: E402
from app.linking_v1 import model, packed  # noqa: E402

MEGALOC = """
import torch


class Block(torch.nn.Module):
    def __init__(self):
        super().__init__()
        self.attn = torch.nn.Module()
        self.attn.qkv = torch.nn.Linear(4, 4)


class Backbone(torch.nn.Module):
    def __init__(self):
        super().__init__()
        self.proj = torch.nn.Conv2d(3, 4, 14, 14)
        self.blocks = torch.nn.ModuleList([Block() for _ in range(5)])

    def forward(self, x):
        x = self.proj(x)
        for block in self.blocks:
            x = x + block.attn.qkv(x.movedim(1, 3)).movedim(3, 1)
        return x, x.mean((2, 3))


class Agg(torch.nn.Module):
    def __init__(self):
        super().__init__()
        self.dust_bin = torch.nn.Parameter(torch.tensor(1.0))
        self.score = torch.nn.Linear(4, 6)

    def forward(self, x):
        return self.score(x[1]) * self.dust_bin


class MegaLoc(torch.nn.Module):
    def __init__(self):
        super().__init__()
        self.backbone = Backbone()
        self.aggregator = torch.nn.Module()
        self.aggregator.agg = Agg()
        self.aggregator.linear = torch.nn.Linear(6, 5)
"""

LINKING_V1 = """
import numpy as np
import torch

BASE_REPO = "gberton/MegaLoc"


class LoRA(torch.nn.Module):
    def __init__(self, base, rank=8, alpha=16):
        super().__init__()
        self.base, self.scale = base, alpha / rank
        self.a = torch.nn.Linear(base.in_features, rank, bias=False)
        self.b = torch.nn.Linear(rank, base.out_features, bias=False)

    def forward(self, x):
        return self.base(x) + self.scale * self.b(self.a(x))


def preprocess(image, person_mask=None):
    x = torch.from_numpy(np.asarray(image.convert("RGB").resize((322, 322)), dtype=np.float32) / 255)
    return x.permute(2, 0, 1), torch.zeros(529, dtype=torch.bool)
"""


@pytest.fixture
def original(tmp_path, monkeypatch):
    """Hugging Face에서 받아 한 번에 불러온 모델 대신이에요."""
    source = tmp_path / "hub"
    source.mkdir()
    (source / packed.BASE_MODULE_FILE).write_text(MEGALOC, encoding="utf-8")
    (source / packed.MODULE_FILE).write_text(LINKING_V1, encoding="utf-8")
    (source / packed.CONFIG_FILE).write_bytes(model.CONFIG_PATH.read_bytes())
    v1 = packed._load_module("linking_v1", source / packed.MODULE_FILE)
    torch.manual_seed(0)
    net = packed._load_module("megaloc_model", source / packed.BASE_MODULE_FILE).MegaLoc()
    for block in net.backbone.blocks[-4:]:
        block.attn.qkv = v1.LoRA(block.attn.qkv)
    net.eval().requires_grad_(False)
    monkeypatch.setattr(model, "load_model", lambda device="cpu", token=None: (v1, net))
    monkeypatch.setattr("huggingface_hub.hf_hub_download", lambda repo, name, **kwargs: str(source / name))
    return net


@pytest.fixture
def model_dir(original, tmp_path):
    packed.pack(tmp_path / "packed")
    return tmp_path / "packed"


def test_packed_model_equals_original_after_reading_the_rest(original, model_dir):
    _, net, layer = packed.load_packed(model_dir)
    assert net.aggregator.linear.weight.is_meta  # 뒤이어 읽을 층은 아직 비어 있어요.
    X = torch.randn(3, 3, 322, 322)
    assert torch.equal(model.patch_features(net, X)[0], model.patch_features(original, X)[0])

    layer.load()

    assert original.state_dict().keys() == net.state_dict().keys()
    assert all(torch.equal(a, net.state_dict()[k]) for k, a in original.state_dict().items())
    assert all(torch.equal(a, b) for a, b in zip(model.features(original, X), model.features(net, X)))
    assert not any(p.requires_grad for p in net.parameters())


def test_worker_user_can_read_the_files(model_dir):
    """safetensors는 만든 사용자만 읽게 저장해요. 이미지는 root가 만들고 워커는 다른 사용자라 모두 읽을 수 있어야 해요."""
    import sys

    if sys.platform == "win32":
        pytest.skip("Windows에는 이 권한이 없어요")
    assert all(path.stat().st_mode & 0o044 == 0o044 for path in model_dir.iterdir() if path.is_file())


def test_pack_stops_when_a_value_differs(original, model_dir):
    with torch.no_grad():
        original.aggregator.linear.bias[0] += 1e-6
    with pytest.raises(RuntimeError, match="aggregator.linear.bias"):
        packed.check_same(original, model_dir)


def test_load_stops_when_config_or_layers_differ(model_dir, monkeypatch):
    from safetensors.torch import load_file, save_file

    state = load_file(model_dir / packed.CORE_FILE)
    state.pop("backbone.proj.bias")
    save_file(state, model_dir / packed.CORE_FILE)
    with pytest.raises(RuntimeError, match="층이 모델과"):
        packed.load_packed(model_dir)

    monkeypatch.setattr(model, "load_config", lambda: {"name": "other"})
    with pytest.raises(RuntimeError, match="config.json"):
        packed.load_packed(model_dir)


def test_cut_file_stops_loading(model_dir):
    path = model_dir / packed.GLOBAL_FILE
    path.write_bytes(path.read_bytes()[:-4])
    _, _, layer = packed.load_packed(model_dir)
    with pytest.raises(RuntimeError, match="끊겼어요"):
        layer.load()


def test_background_reading_rests_during_analysis(model_dir, monkeypatch):
    monkeypatch.setattr(packed, "READ_CHUNK", 8)
    _, net, layer = packed.load_packed(model_dir)
    with layer.pause_background():
        thread = threading.Thread(target=layer.load_in_background, daemon=True)
        thread.start()
        thread.join(0.3)
        assert thread.is_alive() and net.aggregator.linear.weight.is_meta
    thread.join(5)
    assert not thread.is_alive() and not net.aggregator.linear.weight.is_meta


def test_analysis_that_needs_the_layer_does_not_wait_for_background(model_dir):
    _, net, layer = packed.load_packed(model_dir)
    with layer.pause_background():
        layer.load()  # 뒤에서 읽기를 멈춰 둔 동안에도 필요하면 바로 읽어요.
    assert not net.aggregator.linear.weight.is_meta
    layer.load_in_background()


def test_engine_reads_the_layer_only_when_glob_is_used(original, model_dir):
    engine = linking.TorchLinkingEngine(model_dir=model_dir)
    images = [Image.new("RGB", (64, 48), c) for c in ("red", "green", "blue")]

    prepared = engine.prepare([(image.copy(), None) for image in images], needs_glob=False)
    prepared.score([(0, 1), (1, 2)])
    assert engine.net.aggregator.linear.weight.is_meta

    expected = linking.TorchLinkingEngine.from_loaded(engine.v1, original).prepare([(i.copy(), None) for i in images])
    assert (prepared.glob == expected.glob).all()
    assert (prepared.score([(0, 1), (1, 2)]) == expected.score([(0, 1), (1, 2)])).all()


def test_preload_opens_the_engine_before_reading_the_rest(monkeypatch):
    """앞부분만 읽으면 get_linking_engine 잠금을 풀어서, 기다리던 분석이 나머지를 읽는 동안 시작돼요."""
    reading, finish = threading.Event(), threading.Event()

    class SlowEngine:
        def __init__(self, *args):
            pass

        def finish_loading(self):
            reading.set()
            finish.wait(5)

    monkeypatch.setattr(linking, "_engine", None)
    monkeypatch.setattr(linking, "TorchLinkingEngine", SlowEngine)
    settings = SimpleNamespace(
        linking_engine="model", linking_device="cpu", linking_threads=0, hf_token=None, linking_model_dir=None
    )
    thread = threading.Thread(target=linking.preload, args=(settings,), daemon=True)
    thread.start()
    assert reading.wait(5)
    assert linking._engine_lock.acquire(timeout=1)
    linking._engine_lock.release()
    assert isinstance(linking.get_linking_engine(settings), SlowEngine)
    finish.set()
    thread.join(5)
