"""잇기 모델 v1 계산 테스트(KAN-44). torch가 설치된 곳(분석 워커, requirements-model.txt)에서만 돌아요.

가중치를 받지 않고 무작위 특징과 가짜 linking_v1 모듈로 확인해요.
진짜 가중치는 scripts/linking_verify_eth3d.py(ETH3D 사진, 점수)와 scripts/linking_benchmark.py(시간)로 확인해요.
"""

import pytest

try:
    import torch
except (ImportError, OSError) as exc:
    # torch가 없거나(ImportError), Windows 스마트 앱 컨트롤이 torch DLL을 막으면(OSError, WinError 4551) 건너뛰어요.
    pytest.skip(f"torch를 불러올 수 없어요: {exc}", allow_module_level=True)

from app.linking_v1 import model  # noqa: E402


def same_env_scores(P, M):
    """Hugging Face linking_v1.py의 N x N 계산 그대로(비교 기준)."""
    S = torch.einsum("ipd,jqd->ijpq", P, P)
    S = S.masked_fill(M[None, :, None, :], -2).masked_fill(M[:, None, :, None], -2)
    va, vb = (~M).float(), (~M).float()
    ab = (S.max(3).values * va[:, None]).sum(2) / va.sum(1)[:, None].clamp(min=1)
    ba = (S.max(2).values.clamp(min=-1) * vb[None]).sum(2) / vb.sum(1)[None].clamp(min=1)
    return (0.5 * (ab + ba)).numpy()


def test_pair_scores_match_full_matrix():
    torch.manual_seed(0)
    n = 5
    P = torch.nn.functional.normalize(torch.randn(n, 529, 32), dim=2)
    M = torch.rand(n, 529) < 0.3  # 사람 조각
    M[4] = True  # 전부 사람인 사진도 오류 없이
    pairs = [(i, j) for i in range(n) for j in range(n) if i != j]

    full = same_env_scores(P, M)
    got = model.pair_scores(P, M, pairs, batch=3)

    for (i, j), value in zip(pairs, got):
        assert value == pytest.approx(float(full[i, j]), abs=1e-5)


def test_pair_scores_empty():
    assert len(model.pair_scores(torch.zeros(1, 529, 8), torch.zeros(1, 529, dtype=torch.bool), [])) == 0


class FakeV1:
    """Hugging Face linking_v1.py 대신. load_model이 받은 인자를 기록해요."""

    BASE_REV = model.BASE_REVISION

    def __init__(self, cfg):
        self.cfg = cfg
        self.calls = []

    def load_model(self, device=None, revision=None, token=None):
        self.calls.append((device, revision, token))
        return torch.nn.Linear(1, 1), self.cfg


def test_load_model_uses_hf_linking_v1_at_pinned_revision(monkeypatch):
    fake = FakeV1(model.load_config())
    monkeypatch.setattr(model, "load_linking_v1", lambda token=None: fake)

    v1, net = model.load_model("cpu", token="t")

    assert v1 is fake
    assert fake.calls == [("cpu", model.MODEL_REVISION, "t")]


def test_load_model_stops_when_hf_config_differs(monkeypatch):
    cfg = model.load_config()
    cfg["router"]["direct_threshold"] = 0.5
    monkeypatch.setattr(model, "load_linking_v1", lambda token=None: FakeV1(cfg))

    with pytest.raises(RuntimeError, match="config.json"):
        model.load_model()


def test_load_model_stops_when_base_revision_differs(monkeypatch):
    fake = FakeV1(model.load_config())
    fake.BASE_REV = "other"
    monkeypatch.setattr(model, "load_linking_v1", lambda token=None: fake)

    with pytest.raises(RuntimeError, match="기반 모델"):
        model.load_model()


def test_features_runs_backbone_once():
    calls = []

    class Backbone(torch.nn.Module):
        def __init__(self):
            super().__init__()
            self.w = torch.nn.Parameter(torch.ones(1))

        def forward(self, X):
            calls.append(len(X))
            return torch.randn(len(X), 768, 23, 23), torch.randn(len(X), 768)

    class Net(torch.nn.Module):
        def __init__(self):
            super().__init__()
            self.backbone = Backbone()
            self.aggregator = torch.nn.Module()
            self.aggregator.agg = lambda inputs: inputs[1][:, :16]
            self.aggregator.linear = lambda x: x * 3

    patches, glob = model.features(Net(), torch.zeros(5, 3, 322, 322), batch=2)

    assert calls == [2, 2, 1]
    assert patches.shape == (5, 529, 768)
    assert torch.allclose(patches.norm(dim=2), torch.ones(5, 529))
    assert torch.allclose(glob.norm(dim=1), torch.ones(5))


def test_hf_linking_v1_reads_text_as_utf8(monkeypatch, tmp_path):
    """linking_v1.py 안의 open(인코딩 없음)이 Windows 한국어(cp949)에서도 config.json을 UTF-8로 읽어요."""
    code = tmp_path / "linking_v1.py"
    code.write_text("import json\ndef read(path):\n    return json.load(open(path))\n", encoding="utf-8")
    config = tmp_path / "config.json"
    config.write_text('{"note": "사건 간격"}', encoding="utf-8")
    monkeypatch.setattr("huggingface_hub.hf_hub_download", lambda *a, **k: str(code))

    v1 = model.load_linking_v1()

    assert v1.read(config) == {"note": "사건 간격"}


# --- 사람 마스크(KAN-45) ---

SIZE, PATCH, G = 322, 14, 23
MEAN = torch.tensor([0.485, 0.456, 0.406]).view(3, 1, 1)
STD = torch.tensor([0.229, 0.224, 0.225]).view(3, 1, 1)


def hf_preprocess(path_or_image, person_mask=None):
    """Hugging Face linking_v1.preprocess(커밋 a62f8b2) 그대로 옮겼어요. 서버가 넘긴 마스크가 어떻게 쓰이는지 확인해요."""
    import numpy as np
    from PIL import Image, ImageOps

    im = path_or_image if isinstance(path_or_image, Image.Image) else Image.open(path_or_image)
    im = ImageOps.exif_transpose(im).convert("RGB")
    im.thumbnail((1280, 1280), Image.LANCZOS)
    x = torch.from_numpy(np.asarray(im.resize((SIZE, SIZE), Image.BICUBIC), dtype=np.float32) / 255).permute(2, 0, 1)
    if person_mask is None:
        pm = np.zeros((G, G), bool)
    else:
        mk = (np.asarray(person_mask.convert("L").resize((SIZE, SIZE), Image.NEAREST)) > 127).astype(np.float32)
        pm = mk.reshape(G, PATCH, G, PATCH).mean((1, 3)) > 0.5
    return (x - MEAN) / STD, torch.from_numpy(pm).flatten()


class ColorNet(torch.nn.Module):
    """패치 특징 = 14x14 조각의 평균 색. 같은 색 조각끼리 점수가 1이에요."""

    def __init__(self):
        super().__init__()
        self.w = torch.nn.Parameter(torch.ones(1))
        self.aggregator = torch.nn.Module()
        self.aggregator.agg = lambda inputs: inputs[1][:, :3]
        self.aggregator.linear = torch.nn.Identity()

    def backbone(self, X):
        pooled = torch.nn.functional.avg_pool2d(X, PATCH)  # (N, 3, 23, 23)
        pf = torch.cat([pooled, torch.zeros(len(X), 765, G, G)], dim=1)
        return pf, pf.mean((2, 3))


def test_person_patches_are_left_out_of_score():
    """같은 친구(회색)가 왼쪽에 크게 나온 두 사진, 배경은 빨강과 파랑(다른 가게).

    마스크가 없으면 회색 조각끼리 같아서 점수가 올라요. 마스크를 넘기면 사람 조각을 빼고 배경끼리만 비교해서 낮아요.
    """
    from PIL import Image, ImageDraw

    from app.linking import TorchLinkingEngine

    person = (0, 0, 11 * PATCH - 1, SIZE - 1)  # 왼쪽 11칸(23칸 중)

    def photo(background):
        image = Image.new("RGB", (SIZE, SIZE), background)
        ImageDraw.Draw(image).rectangle(person, fill=(120, 120, 120))
        return image

    def mask():
        image = Image.new("L", (SIZE, SIZE), 0)
        ImageDraw.Draw(image).rectangle(person, fill=255)
        return image

    v1 = type("V1", (), {"preprocess": staticmethod(hf_preprocess)})
    engine = TorchLinkingEngine.from_loaded(v1, ColorNet())

    plain = engine.prepare([(photo((200, 30, 30)), None), (photo((40, 60, 200)), None)])
    masked = engine.prepare([(photo((200, 30, 30)), mask()), (photo((40, 60, 200)), mask())])

    assert plain.masks.sum().item() == 0
    assert masked.masks.sum(dim=1).tolist() == [11 * G, 11 * G]  # 사람 조각 253개씩 빠져요.
    without_mask = float(plain.score([(0, 1)])[0])
    with_mask = float(masked.score([(0, 1)])[0])
    assert without_mask > 0.5  # 마스크가 없으면 회색 조각끼리 같아서 점수가 높아요(약 0.55).
    assert with_mask < 0  # 빨강과 파랑 배경만 남아 전혀 안 비슷해요(약 -0.44).
