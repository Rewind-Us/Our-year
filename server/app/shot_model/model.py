"""KoELECTRA-small 캡처 모델(학습 시드 세 개) 불러오기와 예측.

모듈 이름은 full.pt의 키와 같아야 해요. 학습에만 쓴 출력층(line, ner, se)은 불러오지 않아요.
"""

from pathlib import Path

import numpy as np
import torch
from torch import nn
from transformers import AutoTokenizer, ElectraConfig, ElectraModel

from app.shot_model.files import SEEDS, TOKENIZER_DIR
from app.shot_model.lines import line_features
from app.shot_model.result import ACTIONS, INTERESTS, ModelOutput, SlotOutput

LINE_TOKENS = 128
MAX_TOKENS = 512
MAX_SPAN = 24  # 줄 안에서 잘라 내는 글자의 최대 토큰 수
FEATURES = 8
TRAINING_ONLY = ("line.", "ner.", "se.")


class SpanTagger(nn.Module):
    def __init__(self, config: ElectraConfig):
        super().__init__()
        hidden = config.hidden_size
        self.enc = ElectraModel(config)
        self.skip = nn.Sequential(nn.Dropout(0.1), nn.Linear(hidden, len(INTERESTS)))
        self.act = nn.Linear(hidden, len(ACTIONS))
        self.lay = nn.Sequential(nn.Linear(FEATURES, 64), nn.GELU(), nn.Linear(64, hidden))
        self.tsel, self.tspan, self.tnone = nn.Linear(hidden, 1), nn.Linear(hidden, 2), nn.Parameter(torch.zeros(1))
        self.asel, self.aspan, self.anone = nn.Linear(hidden, 1), nn.Linear(hidden, 2), nn.Parameter(torch.zeros(1))

    def forward(self, ids: torch.Tensor, spans: list[tuple[int, int]], features: torch.Tensor):
        """화면 한 장. (관심, 행동, 대상 줄, 대상 자르기, 활동 줄, 활동 자르기) 점수를 돌려줘요."""
        x = self.enc(input_ids=ids[None], attention_mask=torch.ones_like(ids)[None]).last_hidden_state[0]
        lines = torch.stack([x[start:end].mean(0) for start, end in spans]) if spans else x.new_zeros(0, x.size(-1))
        lines = lines + self.lay(features)
        return (
            self.skip(x[0]),
            self.act(x[0]),
            torch.cat([self.tsel(lines).squeeze(-1), self.tnone]),
            self.tspan(x),
            torch.cat([self.asel(lines).squeeze(-1), self.anone]),
            self.aspan(x),
        )


def encode(tokenizer, lines: list[dict]):
    """줄마다 "표시 | 글자" 토큰. (토큰, 줄별 토큰 범위, 토큰별 (줄, 글자 시작, 글자 끝))을 돌려줘요."""
    ids, spans, positions = [tokenizer.cls_token_id], [], [None]
    for index, line in enumerate(lines):
        prefix = " ".join(line["tags"]) + " | " if line["tags"] else ""
        encoded = tokenizer(prefix + line["t"], add_special_tokens=False, return_offsets_mapping=True)
        tokens = encoded["input_ids"][:LINE_TOKENS]
        offsets = encoded["offset_mapping"][:LINE_TOKENS]
        if len(ids) + len(tokens) + 1 > MAX_TOKENS:
            break
        spans.append((len(ids), len(ids) + len(tokens)))
        for start, end in offsets:
            in_text = start >= len(prefix) and end > start
            positions.append((index, start - len(prefix), end - len(prefix)) if in_text else None)
        positions.append(None)
        ids += tokens + [tokenizer.sep_token_id]
    return ids, spans, positions


def cut_line(text: str, span: tuple[int, int], positions: list, scores: np.ndarray) -> str:
    """줄 안에서 시작 점수 + 끝 점수가 가장 높은 구간의 글자. 글자 토큰이 없으면 줄 전체예요."""
    best, found = -np.inf, None
    for i in range(*span):
        if positions[i] is None:
            continue
        for j in range(i, min(span[1], i + MAX_SPAN)):
            if positions[j] is None:
                break
            score = scores[i, 0] + scores[j, 1]
            if score > best:
                best, found = score, (positions[i][1], positions[j][2])
    return text[found[0] : found[1]].strip() if found else text


class ShotModel:
    def __init__(self, model_dir: Path):
        base = model_dir / TOKENIZER_DIR
        self._tokenizer = AutoTokenizer.from_pretrained(base, local_files_only=True)
        config = ElectraConfig.from_pretrained(base, local_files_only=True)
        self._models = [self._load(model_dir / seed / "full.pt", config) for seed in SEEDS]

    @staticmethod
    def _load(path: Path, config: ElectraConfig) -> SpanTagger:
        state = torch.load(path, map_location="cpu", weights_only=True)
        model = SpanTagger(config)
        model.load_state_dict({key: value for key, value in state.items() if not key.startswith(TRAINING_ONLY)})
        return model.eval()

    @torch.inference_mode()
    def predict(self, lines: list[dict]) -> list[ModelOutput]:
        """합친 줄(lines.merge_lines)을 세 모델에 넣어요. 512토큰을 넘는 뒤쪽 줄은 빠져요."""
        ids, spans, positions = encode(self._tokenizer, lines)
        features = torch.tensor(line_features(lines)[: len(spans)], dtype=torch.float32).reshape(-1, FEATURES)

        def slot(select: torch.Tensor, cut: torch.Tensor) -> SlotOutput:
            scores = cut.numpy()
            texts = [cut_line(lines[i]["t"], span, positions, scores) for i, span in enumerate(spans)]
            return SlotOutput(select.softmax(-1).tolist(), texts)

        outputs = []
        for model in self._models:
            interest, action, t_select, t_cut, a_select, a_cut = model(torch.tensor(ids), spans, features)
            outputs.append(
                ModelOutput(
                    interests=interest.softmax(-1).tolist(),
                    actions=action.softmax(-1).tolist(),
                    target=slot(t_select, t_cut),
                    activity=slot(a_select, a_cut),
                )
            )
        return outputs
