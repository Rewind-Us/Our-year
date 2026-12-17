"""캡처 모델 n2-v1(KAN-124): 줄을 고르지 않고 화면 글자를 한 줄로 이어 제목 시작과 끝을 바로 찍어요.

학습 실험 span_flat.py(FLAT=space, LAYOUT=0)와 infer_flat.py의 추론 부분을 옮겼어요.
- 입력: final-ens-v1과 같은 줄(lines.merge_lines)과 줄 표시. 줄 사이에 [SEP]를 넣지 않고 끝에만 넣어요.
- 위치 숫자 8개(lines.line_features)와 줄 고르기 점수(tsel, asel)는 쓰지 않아요.
- 시드 다섯 개의 확률을 평균해요. 구간 점수 = p(시작) x p(끝), 길이 24토큰 미만, 줄을 넘어도 돼요.
  "없음" 점수 = p([CLS] 시작) x p([CLS] 끝). 겹치지 않는 상위 세 구간이 후보예요.
규칙과 숫자를 바꾸면 학습 때 입력과 달라져 정확도가 떨어져요.
"""

from pathlib import Path

import torch
from torch import nn
from transformers import AutoTokenizer, ElectraConfig, ElectraModel

from app.shot_model.files import MANIFESTS, TOKENIZER_DIR, VERSION_N2
from app.shot_model.result import ACTIONS, CATEGORY_IDS, INTERESTS, MAX_CANDIDATES, SKIP, Prediction

LINE_TOKENS = 128
MAX_TOKENS = 512
MAX_SPAN = 24  # 구간의 최대 토큰 수(끝 - 시작 < 24)
# 학습에만 쓴 출력층. 줄 고르기(tsel, asel)도 이 모델의 추론에는 쓰지 않아요.
UNUSED = ("line.", "ner.", "se.", "tsel.", "asel.", "tnone", "anone")


class FlatTagger(nn.Module):
    def __init__(self, config: ElectraConfig):
        super().__init__()
        hidden = config.hidden_size
        self.enc = ElectraModel(config)
        self.skip = nn.Sequential(nn.Dropout(0.1), nn.Linear(hidden, len(INTERESTS)))
        self.act = nn.Linear(hidden, len(ACTIONS))
        self.tspan, self.aspan = nn.Linear(hidden, 2), nn.Linear(hidden, 2)

    def forward(self, ids: torch.Tensor):
        """화면 한 장. (관심 로짓, 행동 로짓, 대상 시작/끝 로짓, 활동 시작/끝 로짓)을 돌려줘요."""
        x = self.enc(input_ids=ids[None], attention_mask=torch.ones_like(ids)[None]).last_hidden_state[0]
        return self.skip(x[0]), self.act(x[0]), self.tspan(x), self.aspan(x)


def encode(tokenizer, lines: list[dict]):
    """줄마다 "표시 | 글자" 토큰을 이어 붙이고 끝에 [SEP]. (토큰, 토큰별 (줄, 글자 시작, 글자 끝))을 돌려줘요."""
    ids, positions = [tokenizer.cls_token_id], [None]
    for index, line in enumerate(lines):
        prefix = " ".join(line["tags"]) + " | " if line.get("tags") else ""
        encoded = tokenizer(prefix + line["t"], add_special_tokens=False, return_offsets_mapping=True)
        tokens = encoded["input_ids"][:LINE_TOKENS]
        offsets = encoded["offset_mapping"][:LINE_TOKENS]
        if len(ids) + len(tokens) + 1 > MAX_TOKENS:
            break
        for start, end in offsets:
            in_text = start >= len(prefix) and end > start
            positions.append((index, start - len(prefix), end - len(prefix)) if in_text else None)
        ids += tokens
    ids.append(tokenizer.sep_token_id)
    positions.append(None)
    return ids, positions


def span_text(lines: list[dict], start: tuple, end: tuple) -> str:
    """토큰 위치 두 개 사이의 글자. 줄을 넘으면 줄 사이를 띄어 써요."""
    if start[0] == end[0]:
        return lines[start[0]]["t"][start[1] : end[2]].strip()
    parts = [lines[start[0]]["t"][start[1] :]]
    parts += [lines[i]["t"] for i in range(start[0] + 1, end[0])]
    parts.append(lines[end[0]]["t"][: end[2]])
    return " ".join(part.strip() for part in parts if part.strip())


def pick_spans(lines: list[dict], positions: list, cands: list[int], starts: list[float], ends: list[float]):
    """(고른 글자 또는 None, 후보 글자들). 후보 0번은 [CLS](없음)예요."""
    scored = []
    for i in range(1, len(cands)):
        for j in range(i, len(cands)):
            if cands[j] - cands[i] >= MAX_SPAN:
                break
            scored.append((starts[i] * ends[j], i, j))
    scored.sort(reverse=True)  # 학습 실험과 같은 정렬(점수가 같으면 뒤쪽 구간 먼저)
    chosen: list[tuple[float, int, int]] = []
    for score, i, j in scored:
        if any(not (j < i2 or i > j2) for _, i2, j2 in chosen):
            continue
        chosen.append((score, i, j))
        if len(chosen) >= MAX_CANDIDATES:
            break
    texts = [span_text(lines, positions[cands[i]], positions[cands[j]]) for _, i, j in chosen]
    none = starts[0] * ends[0]
    if not chosen or none >= chosen[0][0]:
        return None, texts
    return texts[0] or None, texts


def _mean(rows: list[torch.Tensor]) -> list[float]:
    return torch.stack(rows).mean(0).tolist()


class FlatModel:
    def __init__(self, model_dir: Path):
        base = model_dir / TOKENIZER_DIR
        self._tokenizer = AutoTokenizer.from_pretrained(base, local_files_only=True)
        config = ElectraConfig.from_pretrained(base, local_files_only=True)
        seeds = MANIFESTS[VERSION_N2][2]
        self._models = [self._load(model_dir / seed / "full.pt", config) for seed in seeds]

    @staticmethod
    def _load(path: Path, config: ElectraConfig) -> FlatTagger:
        state = torch.load(path, map_location="cpu", weights_only=True)
        model = FlatTagger(config)
        model.load_state_dict({key: value for key, value in state.items() if not key.startswith(UNUSED)})
        return model.eval()

    @torch.inference_mode()
    def predict(self, lines: list[dict]) -> Prediction:
        """합친 줄(lines.merge_lines)을 다섯 모델에 넣고 확률을 평균해요. 512토큰을 넘는 뒤쪽 줄은 빠져요."""
        ids, positions = encode(self._tokenizer, lines)
        cands = [0] + [i for i, position in enumerate(positions) if position]
        index = torch.tensor(cands)
        interests, actions, slots = [], [], {"t": ([], []), "a": ([], [])}
        for model in self._models:
            interest, action, target, activity = model(torch.tensor(ids))
            interests.append(interest.softmax(-1))
            actions.append(action.softmax(-1))
            for key, scores in (("t", target), ("a", activity)):
                slots[key][0].append(scores[index, 0].softmax(-1))
                slots[key][1].append(scores[index, 1].softmax(-1))
        interest = _mean(interests)
        action = _mean(actions)
        target, candidates = pick_spans(lines, positions, cands, _mean(slots["t"][0]), _mean(slots["t"][1]))
        activity, _ = pick_spans(lines, positions, cands, _mean(slots["a"][0]), _mean(slots["a"][1]))
        return Prediction(
            target=target,
            title_candidates=tuple(dict.fromkeys(text for text in candidates if text)),
            activity=activity,
            action_type=ACTIONS[max(range(len(action)), key=action.__getitem__)],
            category_id=CATEGORY_IDS[INTERESTS[max(range(SKIP), key=interest.__getitem__)]],
            p_skip=min(1.0, max(0.0, interest[SKIP])),
        )
