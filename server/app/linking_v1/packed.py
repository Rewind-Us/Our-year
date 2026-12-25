"""잇기 모델 v1을 빨리 켜지는 모양으로 나눠 두고 불러와요(KAN-142). 분석 워커 이미지에서만 써요.

운영 워커(Fly shared-cpu-2x)는 디스크를 1초에 16MiB까지만 읽어요. 가중치 872MiB를 한 번에 읽으면 그것만 약 55초예요.
그중 536MiB는 요약층의 마지막 선형층(aggregator.linear) 하나이고, 비교할 쌍을 추릴 때(한 묶음이 12장 이상)만 필요해요.
그래서 이미지를 만들 때 파일을 둘로 나눠 두고, 먼저 쓰는 것만 읽고 분석을 시작해요.

    core.safetensors    백본, LoRA, 요약층의 앞부분(약 336MiB). 이것만 읽으면 분석을 시작할 수 있어요.
    global.safetensors  aggregator.linear(약 536MiB). 뒤이어 읽고, 필요한 분석만 기다려요.

값은 그대로예요. float32 원본을 나누기만 하고, pack()이 원래 경로로 불러온 모델과 모든 값과 계산 결과가 같은지 확인해요.
sha256 대조도 이미지를 만들 때 끝내서(linking_v1.load_model), 켜질 때는 다시 하지 않아요.
"""

import importlib.util
import json
import shutil
import threading
from collections.abc import Generator, Iterator
from contextlib import contextmanager
from pathlib import Path
from types import ModuleType

import torch

from app.linking_v1 import model

CORE_FILE = "core.safetensors"
GLOBAL_FILE = "global.safetensors"
GLOBAL_PREFIX = "aggregator.linear."
MODULE_FILE = "linking_v1.py"
BASE_MODULE_FILE = "megaloc_model.py"
CONFIG_FILE = "config.json"


READ_CHUNK = 8 * 1024 * 1024


def _read_in_chunks(path: Path) -> Generator[None, None, dict[str, torch.Tensor]]:
    """safetensors 파일(float32)을 읽어요. READ_CHUNK만큼 읽을 때마다 쉬어 갈 틈을 주고, 끝나면 {이름: 값}을 돌려줘요.

    safetensors의 load_file은 값을 쓸 때 디스크에서 읽어서(mmap) 분석 도중에 멈출 수 있어요. 여기서는 바로 메모리에 읽어요.
    """
    tensors = {}
    with open(path, "rb", buffering=0) as file:
        header_size = int.from_bytes(file.read(8), "little")
        header = json.loads(file.read(header_size))
        header.pop("__metadata__", None)
        for name, info in sorted(header.items(), key=lambda item: item[1]["data_offsets"]):
            if info["dtype"] != "F32":
                raise RuntimeError(f"{path.name}의 {name}이 float32가 아니에요: {info['dtype']}")
            tensor = torch.empty(info["shape"], dtype=torch.float32, device="cpu")
            view = memoryview(tensor.reshape(-1).numpy()).cast("B")
            file.seek(8 + header_size + info["data_offsets"][0])
            done = 0
            while done < len(view):
                count = file.readinto(view[done : done + READ_CHUNK])
                if not count:
                    raise RuntimeError(f"{path.name}이 중간에 끊겼어요.")
                done += count
                yield
            tensors[name] = tensor
    return tensors


def _read(path: Path) -> dict[str, torch.Tensor]:
    reader = _read_in_chunks(path)
    while True:
        try:
            next(reader)
        except StopIteration as end:
            return end.value


class GlobalLayer:
    """나중에 읽는 선형층.

    load() 지금 필요할 때. 남은 부분을 다 읽을 때까지 기다려요. 여러 번 불러도 한 번만 읽어요.
    load_in_background() 미리 읽어 둘 때. 분석이 도는 동안(pause_background)은 쉬어요. 첫 분석은 torch 라이브러리를 디스크에서
        읽으면서 도는데, 같이 읽으면 10장 분석이 9초에서 30초로 늘었어요(디스크를 16MiB/s로 묶고 잼, KAN-142).
    """

    def __init__(self, layer: torch.nn.Module, path: Path, device: str):
        self._layer = layer
        self._device = device
        self._reader = _read_in_chunks(path)
        self._lock = threading.Lock()
        self._loaded = False
        self._resume = threading.Event()
        self._resume.set()

    def _step(self) -> None:
        """한 조각을 읽고, 다 읽었으면 모델에 넣어요. 잠금을 잡고 불러요."""
        try:
            next(self._reader)
        except StopIteration as end:
            state = {name: tensor.to(self._device) for name, tensor in end.value.items()}
            self._layer.load_state_dict(state, assign=True)
            self._layer.requires_grad_(False)
            self._loaded = True

    def load(self) -> None:
        with self._lock:
            while not self._loaded:
                self._step()

    def load_in_background(self) -> None:
        while not self._loaded:
            self._resume.wait()
            with self._lock:
                if not self._loaded:
                    self._step()

    @contextmanager
    def pause_background(self) -> Iterator[None]:
        self._resume.clear()
        try:
            yield
        finally:
            self._resume.set()


def _load_module(name: str, path: Path) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def load_packed(model_dir: Path, device: str = "cpu") -> tuple[ModuleType, torch.nn.Module, GlobalLayer]:
    """(linking_v1 모듈, 모델, 나중에 읽을 층)을 돌려줘요. 돌려줄 때 aggregator.linear는 아직 비어 있어요."""
    with open(model_dir / CONFIG_FILE, encoding="utf-8") as file:
        cfg = json.load(file)
    if cfg != model.load_config():
        raise RuntimeError(f"{model_dir}의 config.json이 server/app/linking_v1/config.json과 달라요. 이미지를 다시 만들어요.")
    v1 = _load_module("linking_v1", model_dir / MODULE_FILE)
    base = _load_module("megaloc_model", model_dir / BASE_MODULE_FILE)
    # meta 장치에서는 모양만 만들어요. 바로 덮어쓸 무작위 초기값(2억 개)을 계산하지 않아요.
    with torch.device("meta"):
        net = base.MegaLoc()
        for block in net.backbone.blocks[-4:]:  # linking_v1.load_model과 같은 자리
            block.attn.qkv = v1.LoRA(block.attn.qkv, cfg["lora"]["rank"], cfg["lora"]["alpha"])
    core = {name: tensor.to(device) for name, tensor in _read(model_dir / CORE_FILE).items()}
    result = net.load_state_dict(core, strict=False, assign=True)
    later = {name for name in net.state_dict() if name.startswith(GLOBAL_PREFIX)}
    if result.unexpected_keys or set(result.missing_keys) != later:
        raise RuntimeError(f"{CORE_FILE}의 층이 모델과 달라요: {result}")
    net.eval().requires_grad_(False)
    return v1, net, GlobalLayer(net.aggregator.linear, model_dir / GLOBAL_FILE, device)


def pack(model_dir: Path, token: str | None = None) -> None:
    """Hugging Face에서 받은 모델을 model_dir에 나눠 저장하고, 원래 모델과 똑같은지 확인해요. 다르면 멈춰요."""
    from huggingface_hub import hf_hub_download
    from safetensors.torch import save_file

    v1, net = model.load_model("cpu", token)  # sha256 대조 포함
    model_dir.mkdir(parents=True, exist_ok=True)
    state = net.state_dict()
    core = {name: tensor.contiguous() for name, tensor in state.items() if not name.startswith(GLOBAL_PREFIX)}
    late = {
        name.removeprefix(GLOBAL_PREFIX): tensor.contiguous()
        for name, tensor in state.items()
        if name.startswith(GLOBAL_PREFIX)
    }
    for name, tensors in ((CORE_FILE, core), (GLOBAL_FILE, late)):
        save_file(tensors, model_dir / name)
        # save_file은 만든 사용자만 읽게(0600) 저장해요. 이미지는 root로 만들고 워커는 다른 사용자로 돌아요.
        (model_dir / name).chmod(0o644)
    for name in (MODULE_FILE, CONFIG_FILE):
        shutil.copyfile(
            hf_hub_download(model.MODEL_REPO, name, revision=model.MODEL_REVISION, token=token), model_dir / name
        )
    shutil.copyfile(
        hf_hub_download(v1.BASE_REPO, BASE_MODULE_FILE, revision=model.BASE_REVISION), model_dir / BASE_MODULE_FILE
    )
    check_same(net, model_dir)


def check_same(net: torch.nn.Module, model_dir: Path) -> None:
    """나눠 저장한 모델이 원래 모델과 값, 계산 결과까지 똑같은지 확인해요."""
    _, packed, global_layer = load_packed(model_dir)
    global_layer.load()
    expected, got = net.state_dict(), packed.state_dict()
    if expected.keys() != got.keys():
        raise RuntimeError(f"나눠 저장한 모델의 층 이름이 달라요: {expected.keys() ^ got.keys()}")
    for name, tensor in expected.items():
        if tensor.dtype != got[name].dtype or not torch.equal(tensor, got[name]):
            raise RuntimeError(f"나눠 저장한 모델의 값이 달라요: {name}")
    X = torch.randn(2, 3, 322, 322, generator=torch.Generator().manual_seed(0))
    for a, b in zip(model.features(net, X), model.features(packed, X), strict=True):
        if not torch.equal(a, b):
            raise RuntimeError("나눠 저장한 모델의 계산 결과가 달라요.")
